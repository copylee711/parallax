"""账户、会话、分级额度与特权激活码（规格 01 §7）。

账户本身在主站 copylee.cn（clients/copylee.py）；这里只存 Parallax 用到的：昵称头像、会话、特权到期时间。
会话令牌、激活码、登录 state 在库里都只存 sha256。
"""
from __future__ import annotations

import base64
import hashlib
import secrets
import time

from .db import Database

SESSION_COOKIE = "parallax_session"
FLOW_COOKIE = "parallax_flow"
SESSION_DAYS = 30
FLOW_TTL = 600

# 每天的次数上限（01 §3）；频率限制各档相同，由 RateLimiter 自带
TIERS = {
    "guest": {"deep": 5, "quick": 30, "ask": 40},
    "user": {"deep": 10, "quick": 60, "ask": 80},
    "privileged": {"deep": 50, "quick": 300, "ask": 300},
}
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # 去掉易混的 I O 0 1


class InviteError(ValueError):
    pass


def digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def safe_next(value: str | None) -> str:
    """登录后只回站内路径，防开放跳转。"""
    v = (value or "").strip()
    if not v.startswith("/") or v.startswith("//") or "\\" in v or len(v) > 512 or any(ord(c) < 32 for c in v):
        return "/"
    return v


def normalize_code(code: str) -> str:
    raw = "".join(ch for ch in (code or "").upper() if ch.isalnum())
    if len(raw) == 10 and raw.startswith("PX"):
        raw = raw[2:]
    return f"PX-{raw[:4]}-{raw[4:]}" if len(raw) == 8 else ""


def tier_of(user: dict | None, now: float | None = None) -> str:
    if not user:
        return "guest"
    until = user.get("privileged_until") or 0
    return "privileged" if until > (now if now is not None else time.time()) else "user"


class Accounts:
    def __init__(self, db: Database):
        self.db = db

    # ---- 登录发起与回调 ----
    def start_flow(self, next_path: str) -> tuple[str, str]:
        """返回 (state, PKCE challenge)；校验串留在服务端。"""
        now = int(time.time())
        state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        self.db.execute("DELETE FROM login_flows WHERE expires_at<=?", (now,))
        self.db.execute("INSERT INTO login_flows(state_hash, verifier, next, expires_at) VALUES (?,?,?,?)",
                        (digest(state), verifier, safe_next(next_path), now + FLOW_TTL))
        return state, challenge

    def finish_flow(self, state: str) -> dict | None:
        """一次性取出登录发起记录；过期或不存在返回 None。"""
        if not state:
            return None
        with self.db.lock:
            row = self.db.conn.execute("SELECT verifier, next, expires_at FROM login_flows WHERE state_hash=?",
                                       (digest(state),)).fetchone()
            self.db.conn.execute("DELETE FROM login_flows WHERE state_hash=?", (digest(state),))
        if not row or row["expires_at"] <= time.time():
            return None
        return {"verifier": row["verifier"], "next": row["next"]}

    # ---- 账户与会话 ----
    def upsert_user(self, u: dict) -> dict:
        now = int(time.time())
        self.db.execute(
            "INSERT INTO users(id, name, avatar, zhihu, created_at, last_seen) VALUES (?,?,?,?,?,?)"
            " ON CONFLICT(id) DO UPDATE SET name=excluded.name, avatar=excluded.avatar, zhihu=excluded.zhihu,"
            " last_seen=excluded.last_seen",
            (str(u["id"]), str(u.get("name") or "用户")[:40], str(u.get("avatar") or "")[:500],
             int(bool(u.get("zhihu"))), now, now))
        return self.get_user(str(u["id"]))

    def get_user(self, user_id: str) -> dict | None:
        row = self.db.one("SELECT * FROM users WHERE id=?", (user_id,))
        return dict(row) if row else None

    def create_session(self, user_id: str) -> str:
        now = int(time.time())
        token = secrets.token_urlsafe(48)
        self.db.execute("DELETE FROM sessions WHERE expires_at<=?", (now,))
        self.db.execute("INSERT INTO sessions(token_hash, user_id, expires_at) VALUES (?,?,?)",
                        (digest(token), user_id, now + SESSION_DAYS * 86400))
        return token

    def user_for(self, token: str | None) -> dict | None:
        if not token or len(token) > 128:
            return None
        row = self.db.one("SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id"
                          " WHERE s.token_hash=? AND s.expires_at>?", (digest(token), int(time.time())))
        return dict(row) if row else None

    def merge(self, old_id: str, into_id: str) -> None:
        """把旧账户并进 into_id（01 §7.5）：特权取较晚到期，激活记录改名下，旧账户与会话删掉。"""
        if not old_id or old_id == into_id:
            return
        with self.db.lock:
            c = self.db.conn
            old = c.execute("SELECT privileged_until, privilege_note FROM users WHERE id=?", (old_id,)).fetchone()
            cur = c.execute("SELECT privileged_until FROM users WHERE id=?", (into_id,)).fetchone()
            if not cur:
                return
            c.execute("BEGIN IMMEDIATE")
            try:
                if old and (old["privileged_until"] or 0) > (cur["privileged_until"] or 0):
                    c.execute("UPDATE users SET privileged_until=?, privilege_note=? WHERE id=?",
                              (old["privileged_until"], old["privilege_note"], into_id))
                c.execute("UPDATE OR IGNORE redemptions SET user_id=? WHERE user_id=?", (into_id, old_id))
                c.execute("DELETE FROM redemptions WHERE user_id=?", (old_id,))
                c.execute("DELETE FROM sessions WHERE user_id=?", (old_id,))
                c.execute("DELETE FROM users WHERE id=?", (old_id,))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise

    def logout(self, token: str | None) -> None:
        if token:
            self.db.execute("DELETE FROM sessions WHERE token_hash=?", (digest(token),))

    @staticmethod
    def public(user: dict | None) -> dict | None:
        if not user:
            return None
        privileged = tier_of(user) == "privileged"
        return {"id": user["id"], "name": user["name"], "avatar": user.get("avatar") or "",
                "zhihu": bool(user.get("zhihu")), "privileged": privileged,
                "privileged_until": user.get("privileged_until") if privileged else None}

    # ---- 特权 ----
    def create_invite(self, note: str, uses: int, days: int, valid_days: int) -> str:
        if not 1 <= uses <= 1000 or not 1 <= days <= 365 or not 1 <= valid_days <= 365:
            raise ValueError("人数 1–1000，特权天数与有效天数 1–365")
        body = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        code = f"PX-{body[:4]}-{body[4:]}"
        now = int(time.time())
        self.db.execute("INSERT INTO invites(code_hash, note, max_uses, used, grant_days, expires_at, created_at)"
                        " VALUES (?,?,?,0,?,?,?)",
                        (digest(code), note.strip()[:40] or "特权", uses, days, now + valid_days * 86400, now))
        return code

    def redeem(self, user_id: str, code: str) -> dict:
        norm = normalize_code(code)
        if not norm:
            raise InviteError("激活码的格式不对，应该像 PX-ABCD-EFGH。")
        h, now = digest(norm), int(time.time())
        with self.db.lock:
            c = self.db.conn
            inv = c.execute("SELECT * FROM invites WHERE code_hash=?", (h,)).fetchone()
            if not inv:
                raise InviteError("没有这个激活码。")
            if inv["expires_at"] <= now:
                raise InviteError("这个激活码已经过期了。")
            if c.execute("SELECT 1 FROM redemptions WHERE code_hash=? AND user_id=?", (h, user_id)).fetchone():
                raise InviteError("你已经用过这个激活码了。")
            if inv["used"] >= inv["max_uses"]:
                raise InviteError("这个激活码的名额已经用完了。")
            user = c.execute("SELECT privileged_until FROM users WHERE id=?", (user_id,)).fetchone()
            if not user:
                raise InviteError("请先登录。")
            until = max(user["privileged_until"] or 0, now) + inv["grant_days"] * 86400
            c.execute("BEGIN IMMEDIATE")
            try:
                c.execute("UPDATE invites SET used=used+1 WHERE code_hash=?", (h,))
                c.execute("INSERT INTO redemptions(code_hash, user_id, created_at) VALUES (?,?,?)", (h, user_id, now))
                c.execute("UPDATE users SET privileged_until=?, privilege_note=? WHERE id=?",
                          (until, inv["note"], user_id))
                c.execute("COMMIT")
            except Exception:
                c.execute("ROLLBACK")
                raise
        return {"privileged_until": until, "note": inv["note"]}

    def grant(self, user_id: str, days: int) -> int | None:
        if not self.get_user(user_id):
            raise ValueError("没有这个账户")
        until = int(time.time()) + days * 86400 if days > 0 else None
        self.db.execute("UPDATE users SET privileged_until=?, privilege_note=? WHERE id=?",
                        (until, "管理员授予" if until else None, user_id))
        return until

    def invites(self) -> list[dict]:
        return [dict(r) for r in self.db.query(
            "SELECT note, max_uses, used, grant_days, expires_at, created_at FROM invites ORDER BY created_at DESC")]

    def users(self) -> list[dict]:
        return [dict(r) for r in self.db.query("SELECT * FROM users ORDER BY last_seen DESC")]
