"""调参报告（04 §2 M1 第 7 项）：逐个议题汇总阵营、共识、分歧与耗时，方便横向比较阈值是否合适。

用法：python -m app.cli report [--topics t_a,t_b]
轮廓系数结果里没有存，用库里的立场数据离线重算（阶段 E 是确定性的）。
"""
from __future__ import annotations

import json

from .db import Database
from .pipeline.analyze import analyze


def topic_report(db: Database, tid: str) -> dict | None:
    row = db.one("SELECT question, result_json FROM topics WHERE id=? AND status='done'", (tid,))
    if not row or not row["result_json"]:
        return None
    r = json.loads(row["result_json"])
    texts = {p["id"]: p["text"] for p in r["propositions"]}
    labels: dict[str, dict[str, str]] = {}
    for s in db.query("SELECT content_id, proposition_id, label FROM stances WHERE topic_id=?", (tid,)):
        labels.setdefault(s["content_id"], {})[s["proposition_id"]] = s["label"]
    a = analyze(list(labels), list(texts), labels, texts=texts)
    effective = sum(1 for v in a.answer_camp.values() if v)
    stages = {}
    for e in db.query("SELECT type, payload_json, created_at FROM events WHERE topic_id=? AND type IN ('stage','partial','done')"
                      " ORDER BY seq", (tid,)):
        d = json.loads(e["payload_json"])
        key = f"{d['stage']}_{d['state']}" if e["type"] == "stage" else e["type"]
        stages.setdefault(key, e["created_at"])
    t0 = stages.get("rewrite_start")
    props = {p["id"]: p for p in r["propositions"]}
    return {
        "question": row["question"], "answers": r["summary"]["answer_count"], "effective": effective,
        "silhouette": a.silhouette, "strength": r.get("camp_strength"),
        "camps": [(c["label"], c["size"]) for c in r["camps"]],
        "consensus": [(texts[p], props[p]["stated_by"], props[p]["bridging"]) for p in r["consensus"]],
        "cruxes": [(texts[c["proposition"]], props[c["proposition"]]["stated_by"], props[c["proposition"]]["divisiveness"])
                   for c in r["cruxes"]],
        "near_consensus": sorted(((texts[p["id"]], p["stated_by"], p["bridging"]) for p in r["propositions"]
                                  if p["bridging"] is not None and 0.45 <= p["bridging"] < 0.6), key=lambda x: -x[2]),
        "types": {t: sum(1 for p in r["propositions"] if p["type"] == t) for t in ("fact", "value", "definition", "prediction")},
        "not_on_map": sum(1 for p in r["propositions"] if p["stated_by"] < 5),
        "partial_s": (stages["partial"] - t0) if t0 and "partial" in stages else None,
        "total_s": (stages["done"] - t0) if t0 and "done" in stages else None,
        "unseen": r["coverage"]["estimated_unseen"], "saturated": r["coverage"]["saturated"],
    }


def print_report(db: Database, topic_ids: list[str] | None = None) -> None:
    ids = topic_ids or [r["id"] for r in db.query("SELECT id FROM topics WHERE status='done' ORDER BY created_at")]
    rows = [x for x in (topic_report(db, t) for t in ids) if x]
    print(f"{'议题':<24}{'回答':>5}{'有效':>5}{'轮廓':>7}  {'阵营':<26}{'共识':>4}{'分歧':>4}{'不上图':>6}{'主图秒':>7}{'全程秒':>7}")
    for x in rows:
        camps = " / ".join(f"{l}{n}" for l, n in x["camps"]) or "（无阵营）"
        print(f"{x['question'][:22]:<24}{x['answers']:>5}{x['effective']:>5}{str(x['silhouette']):>7}  {camps[:24]:<26}"
              f"{len(x['consensus']):>4}{len(x['cruxes']):>4}{x['not_on_map']:>6}{str(x['partial_s']):>7}{str(x['total_s']):>7}")
    for x in rows:
        print(f"\n== {x['question']}  类型 {x['types']}  未见估计 {x['unseen']}  饱和 {x['saturated']}")
        for t, n, b in x["consensus"]:
            print(f"  共识  表态{n:>3} 桥接{b:>6}  {t}")
        for t, n, b in x["near_consensus"]:
            print(f"  差一点 表态{n:>3} 桥接{b:>6}  {t}")
        for t, n, d in x["cruxes"]:
            print(f"  分歧  表态{n:>3} 分歧{d:>6}  {t}")
