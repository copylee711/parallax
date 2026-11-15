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


# ---- 反向命题（v2 数据增广，规格 04 §3）----
# 判官标出的"反对"只占训练集 3.5%，v1 模型几乎学不会，常把反对判成支持（只学到了"相关"）。
# 办法：让大模型给每条命题写一条直接矛盾的反向命题 ¬P。回答支持 P 即反对 ¬P，反对 P 即支持 ¬P，
# 未涉及 P 也未涉及 ¬P。标签由逻辑推出，不需要新的人工或判官标注。
NEGATE_PROMPT = """下面是围绕知乎问题「{question}」整理出的若干命题。请给每条写出它的反向命题。

要求：
1. 反向命题必须与原命题直接矛盾：原命题成立时它不成立，原命题不成立时它成立。
2. 保持同样的对象、范围和话题，不引入原命题没有的新信息、新条件或新对象。
3. 用自然的中文反面说法（如"值得"→"不值得"、"比 B 好"→"不如 B"、"会提升"→"不会提升"），不要只在句首加"并非""不是说"。
4. 长度与原命题相近，仍是一句陈述句。
5. 如果某条写不出清晰的反向（例如只是步骤或无对立面的事实描述），该条输出 null。

命题：
{items}

只输出 JSON 对象，键是命题编号（字符串），值是反向命题或 null。"""


def _batches(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i:i + size]


async def negate_propositions(llm, rows: list[dict], batch: int = 15) -> list[dict]:
    """rows: [{topic_id, question, proposition}]（已去重）。返回 [{topic_id, proposition, negation}]，写不出的跳过。"""
    import asyncio

    by_topic: dict[str, list[dict]] = {}
    for r in rows:
        by_topic.setdefault(r["topic_id"], []).append(r)

    async def one(group: list[dict]) -> list[dict]:
        items = "\n".join(f"{i + 1}. {g['proposition']}" for i, g in enumerate(group))
        prompt = NEGATE_PROMPT.format(question=group[0].get("question") or "", items=items)
        try:
            out = await llm.chat_json(prompt, purpose="negate", max_tokens=1600, temperature=0.2,
                                      topic_id=group[0]["topic_id"])
        except Exception as e:  # 单批失败不影响其余批次
            print("negate failed", group[0]["topic_id"], type(e).__name__, str(e)[:120])
            return []
        res = []
        for i, g in enumerate(group):
            neg = out.get(str(i + 1)) if isinstance(out, dict) else None
            if isinstance(neg, str) and neg.strip() and neg.strip() != g["proposition"]:
                res.append({"topic_id": g["topic_id"], "proposition": g["proposition"], "negation": neg.strip()})
        return res

    groups = [b for g in by_topic.values() for b in _batches(g, batch)]
    done = await asyncio.gather(*(one(g) for g in groups))
    return [x for d in done for x in d]
