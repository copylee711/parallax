"""训练数据导出（02 §D3）：只取两个判官标签相同、且置信度都 ≥ 0.8 的格子。

输出 JSONL，每行一个样本：{topic_id, question, answer_id, text, proposition, label}。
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


def iter_samples(db: Database):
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
        yield {"topic_id": r["topic_id"], "question": r["question"], "answer_id": r["content_id"],
               "text": text, "proposition": r["prop"], "label": label}


def export(db: Database, out: Path) -> dict:
    out.parent.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}
    with out.open("w", encoding="utf-8") as f:
        for s in iter_samples(db):
            f.write(json.dumps(s, ensure_ascii=False) + "\n")
            counts[s["label"]] = counts.get(s["label"], 0) + 1
    return counts
