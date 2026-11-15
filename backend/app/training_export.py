"""训练数据导出（02 §D3）。

- 训练集：只取两个判官标签相同、且置信度都 ≥ 0.8 的格子。每行 {topic_id, question, answer_id, text, proposition, label}。
- 全部格子（--all-cells，给标注集抽样与评测用）：每行再加 {proposition_id, consensus, consensus_conf, judges, bucket}，
  bucket 为 agree_high / agree_low / disagree，对应 04 §5.2 的三类分层。
每行都带 lens：该议题的题型透镜（规格 06，取结果里的 route.lens，没有路由结果的记 debate），供按题型统计与
分题型评测。各题型的条目都写成陈述句，与命题是同一种输入格式，所以不同题型的数据可以混在一起训练。
文件含知乎原文摘要，只放在本地 training/data/（已加入 .gitignore），不进仓库。
"""
from __future__ import annotations

import json
from pathlib import Path

from .db import Database

HIGH = 0.8
TEXT_LIMIT = 1600


def agreed(judges_json: str | None) -> str | None:
    """两个判官一致且都高置信时返回该标签，否则 None。"""
    try:
        raw = (json.loads(judges_json or "{}") or {}).get("raw") or {}
    except json.JSONDecodeError:
        return None
    votes = [v for v in raw.values() if isinstance(v, list) and len(v) == 2]
    if len(votes) < 2:
        return None
    labels = {v[0] for v in votes}
    if len(labels) != 1 or any(float(v[1]) < HIGH for v in votes):
        return None
    return labels.pop()


def bucket(judges_json: str | None) -> str:
    try:
        raw = (json.loads(judges_json or "{}") or {}).get("raw") or {}
    except json.JSONDecodeError:
        raw = {}
    votes = [v for v in raw.values() if isinstance(v, list) and len(v) == 2]
    if len(votes) < 2 or len({v[0] for v in votes}) > 1:
        return "disagree"
    return "agree_high" if all(float(v[1]) >= HIGH for v in votes) else "agree_low"


def lens_map(db: Database) -> dict[str, str]:
    out = {}
    for r in db.query("SELECT id, result_json FROM topics WHERE result_json IS NOT NULL"):
        try:
            route = (json.loads(r["result_json"]) or {}).get("route") or {}
        except json.JSONDecodeError:
            route = {}
        out[r["id"]] = route.get("lens") or "debate"
    return out


def _rows(db: Database, topic_ids: list[str] | None = None):
    where, params = "", ()
    if topic_ids:
        where = " WHERE s.topic_id IN (%s)" % ",".join("?" * len(topic_ids))
        params = tuple(topic_ids)
    return db.query(
        "SELECT s.topic_id, s.content_id, s.proposition_id, s.label, s.confidence, s.judges_json, p.text AS prop,"
        " a.texts_json, t.question"
        " FROM stances s JOIN propositions p ON p.topic_id=s.topic_id AND p.id=s.proposition_id"
        " JOIN answers a ON a.topic_id=s.topic_id AND a.content_id=s.content_id"
        " LEFT JOIN topics t ON t.id=s.topic_id" + where, params)


def iter_cells(db: Database, topic_ids: list[str] | None = None):
    lenses = lens_map(db)
    for r in _rows(db, topic_ids):
        raw = (json.loads(r["judges_json"] or "{}") or {}).get("raw") or {}
        yield {"topic_id": r["topic_id"], "lens": lenses.get(r["topic_id"], "debate"), "question": r["question"], "answer_id": r["content_id"],
               "text": "\n".join(json.loads(r["texts_json"]))[:TEXT_LIMIT], "proposition_id": r["proposition_id"],
               "proposition": r["prop"], "consensus": r["label"], "consensus_conf": r["confidence"],
               "judges": raw, "bucket": bucket(r["judges_json"])}


def export_cells(db: Database, out: Path, topic_ids: list[str] | None = None) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with out.open("w", encoding="utf-8") as f:
        for c in iter_cells(db, topic_ids):
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
            counts[c["bucket"]] = counts.get(c["bucket"], 0) + 1
    return counts


def iter_samples(db: Database):
    lenses = lens_map(db)
    rows = db.query(
        "SELECT s.topic_id, s.content_id, s.proposition_id, s.judges_json, p.text AS prop, a.texts_json, t.question"
        " FROM stances s JOIN propositions p ON p.topic_id=s.topic_id AND p.id=s.proposition_id"
        " JOIN answers a ON a.topic_id=s.topic_id AND a.content_id=s.content_id"
        " LEFT JOIN topics t ON t.id=s.topic_id")
    for r in rows:
        label = agreed(r["judges_json"])
        if label is None:
            continue
        text = "\n".join(json.loads(r["texts_json"]))[:TEXT_LIMIT]
        yield {"topic_id": r["topic_id"], "lens": lenses.get(r["topic_id"], "debate"), "question": r["question"],
               "answer_id": r["content_id"], "text": text, "proposition": r["prop"], "label": label}


def export(db: Database, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with out.open("w", encoding="utf-8") as f:
        for s in iter_samples(db):
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
            counts[s["label"]] = counts.get(s["label"], 0) + 1
    return counts
