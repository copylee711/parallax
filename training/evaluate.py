"""在人工标注集上评测：标注员一致率、各判官（jev / pplx / llm）、合议规则、自训小模型。

用法：
  python training/evaluate.py training/data/annotation.csv training/data/annotation_key.jsonl \
      [--pred training/runs/v1/annotation_pred.jsonl]
金标：adjudicated 有值就用它；否则两位标注员一致时用一致的标签；都没有的行跳过。
标签可以填中文（支持 / 反对 / 未涉及）或英文（support / oppose / none）。
达标线（04 §3）：小模型宏 F1 ≥ 合议规则宏 F1 × 0.9。
"""
from __future__ import annotations

import argparse
import csv
import json

from common import LABELS, ZH_LABEL, cohen_kappa, macro_f1, read_jsonl


def norm(v: str) -> str | None:
    v = (v or "").strip()
    v = ZH_LABEL.get(v, v).lower()
    return v if v in LABELS else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("annotation")
    ap.add_argument("key")
    ap.add_argument("--pred", help="predict.py 的输出，每行 {id, label, probs}")
    args = ap.parse_args()

    with open(args.annotation, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    key = {r["id"]: r for r in read_jsonl(args.key)}
    pred = {r["id"]: r["label"] for r in read_jsonl(args.pred)} if args.pred else {}

    both = [(norm(r["annotator_a"]), norm(r["annotator_b"])) for r in rows]
    both = [(a, b) for a, b in both if a and b]
    report = {}
    if both:
        a, b = zip(*both)
        report["annotators"] = {"n": len(both), "raw_agreement": round(sum(x == y for x, y in both) / len(both), 4),
                                "kappa": cohen_kappa(list(a), list(b))}

    gold_rows = []
    for r in rows:
        g = norm(r["adjudicated"])
        if not g:
            a, b = norm(r["annotator_a"]), norm(r["annotator_b"])
            g = a if a and a == b else None
        if g and r["id"] in key:
            gold_rows.append((r["id"], g))
    if not gold_rows:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        print("还没有可用的金标。")
        return
    ids, gold = zip(*gold_rows)
    # 每个判官单独评（jev / pplx / llm，以数据里实际出现的为准）；某条没有该判官的判断时记为 missing（算错），
    # 并单独报告每个判官覆盖了多少条
    names = sorted({n for i in ids for n in key[i]["judges"]})
    systems = {n: [((key[i]["judges"].get(n) or [None])[0]) or "missing" for i in ids] for n in names}
    report["judge_coverage"] = {n: round(sum(1 for i in ids if n in key[i]["judges"]) / len(ids), 4) for n in names}
    # 合议结果为 uncertain 的格子在线上不展示；这里按"答错"计，同时单独报告覆盖率
    systems["consensus"] = [key[i]["consensus"] for i in ids]
    if pred:
        systems["small_model"] = [pred.get(i, "missing") for i in ids]
    report["n_gold"] = len(ids)
    report["systems"] = {name: macro_f1(list(gold), p) for name, p in systems.items()}
    decided = [(g, p) for g, p in zip(gold, systems["consensus"]) if p != "uncertain"]
    report["consensus_coverage"] = round(len(decided) / len(ids), 4)
    if decided:
        report["consensus_on_decided"] = macro_f1([g for g, _ in decided], [p for _, p in decided])
    # 分题型（规格 06 的透镜）：每个题型单独报各系统的宏 F1；样本少于 20 条的题型只报数量
    by_lens: dict[str, list[int]] = {}
    for k, i in enumerate(ids):
        by_lens.setdefault(key[i].get("lens", "debate"), []).append(k)
    if len(by_lens) > 1:
        report["by_lens"] = {
            lens: ({"n": len(ks)} if len(ks) < 20 else
                   {"n": len(ks), **{name: macro_f1([gold[k] for k in ks], [p[k] for k in ks])["macro_f1"]
                                     for name, p in systems.items()}})
            for lens, ks in sorted(by_lens.items())}
    if pred:
        base = report["systems"]["consensus"]["macro_f1"]
        mine = report["systems"]["small_model"]["macro_f1"]
        report["passes_bar"] = mine >= 0.9 * base
        report["bar"] = round(0.9 * base, 4)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
