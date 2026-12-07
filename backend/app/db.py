"""SQLite 存储。表结构与 docs/design/01-数据契约与接口.md §2 一致。"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
  id TEXT PRIMARY KEY, question TEXT NOT NULL, norm_title TEXT NOT NULL,
  status TEXT NOT NULL, source TEXT NOT NULL, created_at INTEGER NOT NULL, finished_at INTEGER,
  result_json TEXT, error TEXT, pipeline_version TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_topics_norm ON topics(norm_title, created_at);

CREATE TABLE IF NOT EXISTS answers (
  topic_id TEXT NOT NULL, content_id TEXT NOT NULL, type TEXT, title TEXT, url TEXT,
  author TEXT, badge TEXT, authority INTEGER, votes INTEGER, comments INTEGER,
  created_at INTEGER, texts_json TEXT NOT NULL, band TEXT, camp TEXT, relevant INTEGER DEFAULT 1,
  PRIMARY KEY (topic_id, content_id)
);

CREATE TABLE IF NOT EXISTS claims (
  id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id TEXT NOT NULL, content_id TEXT NOT NULL,
  text TEXT NOT NULL, type TEXT, proposition_id TEXT
);

CREATE TABLE IF NOT EXISTS propositions (
  topic_id TEXT NOT NULL, id TEXT NOT NULL, text TEXT NOT NULL, type TEXT,
  bridging REAL, divisiveness REAL, stats_json TEXT,
  PRIMARY KEY (topic_id, id)
);

CREATE TABLE IF NOT EXISTS stances (
  topic_id TEXT NOT NULL, content_id TEXT NOT NULL, proposition_id TEXT NOT NULL,
  label TEXT NOT NULL, confidence REAL, judges_json TEXT,
  PRIMARY KEY (topic_id, content_id, proposition_id)
);

CREATE TABLE IF NOT EXISTS predictions (
  topic_id TEXT NOT NULL, id TEXT NOT NULL, proposition_id TEXT, claim TEXT, made_in TEXT,
  verdict TEXT, note TEXT, evidence_json TEXT, PRIMARY KEY (topic_id, id)
);

CREATE TABLE IF NOT EXISTS events (
  topic_id TEXT NOT NULL, seq INTEGER NOT NULL, type TEXT NOT NULL, payload_json TEXT NOT NULL,
  created_at INTEGER NOT NULL, PRIMARY KEY (topic_id, seq)
);

CREATE TABLE IF NOT EXISTS http_cache (
  key TEXT PRIMARY KEY, response_json TEXT NOT NULL, created_at INTEGER NOT NULL, ttl INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS call_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id TEXT, service TEXT, purpose TEXT, model TEXT,
  ok INTEGER, status TEXT, latency_ms INTEGER, tokens_in INTEGER, tokens_out INTEGER,
  cache_hit INTEGER, created_at INTEGER
);

CREATE TABLE IF NOT EXISTS quota_daily (
  day TEXT NOT NULL, key_id TEXT NOT NULL, api TEXT NOT NULL, used INTEGER NOT NULL,
  PRIMARY KEY (day, key_id, api)
);

CREATE TABLE IF NOT EXISTS quick_answers (
  id TEXT PRIMARY KEY, question TEXT NOT NULL, norm_title TEXT NOT NULL,
  route_json TEXT, sources_json TEXT NOT NULL, body TEXT, widgets_json TEXT, deep_json TEXT,
  status TEXT NOT NULL, created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_quick_norm ON quick_answers(norm_title, created_at);

CREATE TABLE IF NOT EXISTS quiz_results (
  id INTEGER PRIMARY KEY AUTOINCREMENT, topic_id TEXT, session TEXT, answers_json TEXT,
  camp TEXT, created_at INTEGER
);
-- 账户（规格 01 §7）
CREATE TABLE IF NOT EXISTS users (
  id TEXT PRIMARY KEY, name TEXT NOT NULL, avatar TEXT, zhihu INTEGER NOT NULL DEFAULT 0,
  privileged_until INTEGER, privilege_note TEXT, created_at INTEGER NOT NULL, last_seen INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
  token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS login_flows (
  state_hash TEXT PRIMARY KEY, verifier TEXT NOT NULL, next TEXT NOT NULL, expires_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS invites (
  code_hash TEXT PRIMARY KEY, note TEXT NOT NULL, max_uses INTEGER NOT NULL, used INTEGER NOT NULL DEFAULT 0,
  grant_days INTEGER NOT NULL, expires_at INTEGER NOT NULL, created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS redemptions (
  code_hash TEXT NOT NULL, user_id TEXT NOT NULL, created_at INTEGER NOT NULL, PRIMARY KEY (code_hash, user_id)
);
"""


def beijing_day(ts: float | None = None) -> str:
    """知乎额度按北京时间 00:00 重置。"""
    return time.strftime("%Y-%m-%d", time.gmtime((ts if ts is not None else time.time()) + 8 * 3600))


class Database:
    """单连接 + 写锁。调用都很短，直接同步执行。"""

    def __init__(self, path: Path | str):
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, timeout=15.0, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.Lock()
        with self.lock:
            if self.path != ":memory:":
                self.conn.execute("PRAGMA journal_mode=WAL")
                self.conn.execute("PRAGMA busy_timeout=10000")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self.conn.executescript(SCHEMA)

    def execute(self, sql: str, params: tuple | dict = ()) -> sqlite3.Cursor:
        with self.lock:
            return self.conn.execute(sql, params)

    def query(self, sql: str, params: tuple | dict = ()) -> list[sqlite3.Row]:
        with self.lock:
            return self.conn.execute(sql, params).fetchall()

    def one(self, sql: str, params: tuple | dict = ()) -> sqlite3.Row | None:
        with self.lock:
            return self.conn.execute(sql, params).fetchone()

    # ---- 缓存 ----
    def cache_get(self, key: str, now: float | None = None) -> Any | None:
        row = self.one("SELECT response_json, created_at, ttl FROM http_cache WHERE key=?", (key,))
        if not row:
            return None
        if (now if now is not None else time.time()) - row["created_at"] > row["ttl"]:
            return None
        return json.loads(row["response_json"])

    def cache_put(self, key: str, value: Any, ttl: int) -> None:
        self.execute(
            "INSERT OR REPLACE INTO http_cache(key, response_json, created_at, ttl) VALUES (?,?,?,?)",
            (key, json.dumps(value, ensure_ascii=False), int(time.time()), int(ttl)),
        )

    # ---- 调用日志 ----
    def log_call(self, *, service: str, purpose: str = "", model: str = "", ok: bool, status: str = "",
                 latency_ms: int = 0, tokens_in: int = 0, tokens_out: int = 0, cache_hit: bool = False,
                 topic_id: str | None = None) -> None:
        self.execute(
            "INSERT INTO call_log(topic_id, service, purpose, model, ok, status, latency_ms, tokens_in, tokens_out,"
            " cache_hit, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (topic_id, service, purpose, model, int(ok), status, latency_ms, tokens_in, tokens_out,
             int(cache_hit), int(time.time())),
        )

    # ---- 本地额度计数 ----
    def quota_add(self, key: str, api: str, n: int = 1, day: str | None = None) -> None:
        self.execute(
            "INSERT INTO quota_daily(day, key_id, api, used) VALUES (?,?,?,?)"
            " ON CONFLICT(day, key_id, api) DO UPDATE SET used = used + excluded.used",
            (day or beijing_day(), key, api, n),
        )

    def quota_used(self, key: str, api: str, day: str | None = None) -> int:
        row = self.one("SELECT used FROM quota_daily WHERE day=? AND key_id=? AND api=?",
                       (day or beijing_day(), key, api))
        return int(row["used"]) if row else 0
