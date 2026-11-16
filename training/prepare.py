"""把导出的训练样本按议题切成 train / val，并排除标注集议题（防泄漏，见 04 §3）。

用法：
  python training/prepare.py training/data/stance.jsonl --holdout training/data/holdout_topics.txt
输出 training/data/train.jsonl、val.jsonl，打印各类数量。
"""
from __future__ import annotations

import argparse
import random
from collections import Counter
from pathlib import Path

from common import LABELS, read_jsonl, write_jsonl


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", help="一个或多个 stance.jsonl（可来自不同时间的导出，会去重）")
    ap.add_argument("--holdout", help="标注集议题清单，每行一个 topic_id；这些议题的所有样本都不进训练")
    ap.add_argument("--val-ratio", type=float, default=0.1, help="按议题抽出做验证集的比例")
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--max-none", type=int, default=0,
                    help="训练集里'未涉及'最多保留多少条（随机抽，0 = 不限）；只动训练集，验证集保持真实分布")
    ap.add_argument("--suffix", default="", help="输出文件名后缀，如 _v3 → train_v3.jsonl、val_v3.jsonl")
    ap.add_argument("--out", default=str(Path(__file__).parent / "data"))
    args = ap.parse_args()

    holdout = set()
    if args.holdout:
        holdout = {l.strip() for l in Path(args.holdout).read_text(encoding="utf-8").splitlines() if l.strip()}

    seen, rows = set(), []
    for path in args.inputs:
        for r in read_jsonl(path):
            key = (r["topic_id"], r["answer_id"], r["proposition"])
            if key in seen or r["label"] not in LABELS or r["topic_id"] in holdout:
                continue
            seen.add(key)
            rows.append(r)

    topics = sorted({r["topic_id"] for r in rows})
    random.Random(args.seed).shuffle(topics)
    n_val = max(1, round(len(topics) * args.val_ratio)) if len(topics) > 1 else 0
    val_topics = set(topics[:n_val])
    train = [r for r in rows if r["topic_id"] not in val_topics]
    val = [r for r in rows if r["topic_id"] in val_topics]
    if args.max_none:
        nones = [r for r in train if r["label"] == "none"]
        if len(nones) > args.max_none:
            keep = {id(r) for r in random.Random(args.seed).sample(nones, args.max_none)}
            train = [r for r in train if r["label"] != "none" or id(r) in keep]
    out = Path(args.out)
    write_jsonl(out / f"train{args.suffix}.jsonl", train)
    write_jsonl(out / f"val{args.suffix}.jsonl", val)
    print(f"议题 {len(topics)} 个（验证 {len(val_topics)} 个，排除标注集 {len(holdout)} 个）")
    print("train", len(train), dict(Counter(r["label"] for r in train)))
    print("val  ", len(val), dict(Counter(r["label"] for r in val)))
    # 题型透镜（规格 06）：旧导出没有 lens 字段的记为 debate
    print("按题型（样本数）", dict(Counter(r.get("lens", "debate") for r in rows)))
    print("按题型（议题数）", dict(Counter({r["topic_id"]: r.get("lens", "debate") for r in rows}.values())))


if __name__ == "__main__":
    main()
