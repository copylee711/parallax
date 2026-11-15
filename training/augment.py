"""v2 数据增广：用反向命题补"反对"样本（规格 04 §3）。

v1 的训练集里"反对"只占 3.5%，模型几乎不会判反对，常把反对判成支持。backend 的
`python -m app.cli negate-props` 让大模型给每条命题 P 写一条反向命题 ¬P（存 negations.jsonl），
本脚本据此按逻辑推出新样本，不需要新的人工或判官标注：

- 回答支持 P → 该回答反对 ¬P（合成"反对"）
- 回答未涉及 P → 也未涉及 ¬P（合成"未涉及"，数量与合成反对相同；防止模型学成"句子里有'不'就是反对"）
- 回答反对 P 不推"支持 ¬P"：大模型写的 ¬P 有时是反面（"更有利"→"更不利"）而不是严格否定，
  反对"更有利"不等于支持"更不利"，这条推理不成立。

用法：
  python training/augment.py --neg training/data/negations.jsonl
输出 training/data/train_v2.jsonl、val_v2.jsonl。合成行带 "synthetic": "negation"，train.py 会另报只含真实样本的验证指标。
"""
from __future__ import annotations

import argparse
import random
from collections import Counter
from pathlib import Path

from common import read_jsonl, write_jsonl

DATA = Path(__file__).parent / "data"


def augment(rows: list[dict], neg: dict[tuple[str, str], str], rng: random.Random) -> list[dict]:
    opp, none = [], []
    for r in rows:
        n = neg.get((r["topic_id"], r["proposition"]))
        if not n or r.get("synthetic"):
            continue
        if r["label"] == "support":
            opp.append({**r, "proposition": n, "label": "oppose", "synthetic": "negation"})
        elif r["label"] == "none":
            none.append({**r, "proposition": n, "label": "none", "synthetic": "negation"})
    none = rng.sample(none, min(len(none), len(opp)))
    out = rows + opp + none
    rng.shuffle(out)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--neg", default=str(DATA / "negations.jsonl"))
    ap.add_argument("--train", default=str(DATA / "train.jsonl"))
    ap.add_argument("--val", default=str(DATA / "val.jsonl"))
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    neg = {(r["topic_id"], r["proposition"]): r["negation"] for r in read_jsonl(args.neg)}
    rng = random.Random(args.seed)
    for src, name in ((args.train, "train_v2.jsonl"), (args.val, "val_v2.jsonl")):
        rows = augment(read_jsonl(src), neg, rng)
        write_jsonl(DATA / name, rows)
        syn = Counter(r["label"] for r in rows if r.get("synthetic"))
        print(name, len(rows), dict(Counter(r["label"] for r in rows)), "其中合成", dict(syn))


if __name__ == "__main__":
    main()
