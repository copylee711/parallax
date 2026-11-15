"""从样例议题的全部格子里分层抽标注集（04 §5.2）：判官一致高置信 / 一致低置信 / 不一致 各约三分之一。

用法：
  python training/sample_annotation.py training/data/cells.jsonl --n 200
输出：
  training/data/annotation.csv      给标注员：不含任何模型输出。两人各填 annotator_a / annotator_b（支持 / 反对 / 未涉及）
  training/data/annotation_key.jsonl 对照答案：判官原始判断与合议结果，评测时用，标注员不要看
  training/data/holdout_topics.txt   这些议题整体排除出训练集
"""
from __future__ import annotations

import argparse
import csv
import random
from collections import Counter
from pathlib import Path

from common import cell_id, read_jsonl, write_jsonl

BUCKETS = ("agree_high", "agree_low", "disagree")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cells", help="export-training --all-cells 导出的 cells.jsonl（只含样例议题）")
    ap.add_argument("--n", type=int, default=200)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(Path(__file__).parent / "data"))
    args = ap.parse_args()

    cells = read_jsonl(args.cells)
    rng = random.Random(args.seed)
    by_bucket = {b: [c for c in cells if c["bucket"] == b] for b in BUCKETS}
    # "未涉及"占多数，每个桶内再按（题型, 合议标签）轮流取：避免标注集几乎全是"未涉及"，
    # 也让每个题型（规格 06 的透镜）都有差不多的条数，评测能分题型报分。旧导出没有 lens 的记为 debate
    picked: list[dict] = []
    quota = {b: args.n // 3 + (1 if i < args.n % 3 else 0) for i, b in enumerate(BUCKETS)}
    for b in BUCKETS:
        pool = by_bucket[b]
        rng.shuffle(pool)
        groups: dict[str, list[dict]] = {}
        for c in pool:
            groups.setdefault((c.get("lens", "debate"), c["consensus"]), []).append(c)
        order = sorted(groups)
        take: list[dict] = []
        while len(take) < quota[b] and any(groups.values()):
            for lab in order:
                if groups[lab] and len(take) < quota[b]:
                    take.append(groups[lab].pop())
        picked += take
    rng.shuffle(picked)

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "annotation.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "question", "proposition", "text", "annotator_a", "annotator_b", "adjudicated", "note"])
        for c in picked:
            w.writerow([cell_id(c), c["question"], c["proposition"], c["text"], "", "", "", ""])
    write_jsonl(out / "annotation_key.jsonl",
                ({"id": cell_id(c), **{k: c[k] for k in ("bucket", "consensus", "consensus_conf", "judges")}, "lens": c.get("lens", "debate")} for c in picked))
    topics = sorted({c["topic_id"] for c in cells})
    (out / "holdout_topics.txt").write_text("\n".join(topics) + "\n", encoding="utf-8")
    print(f"抽了 {len(picked)} 条（来自 {len(topics)} 个议题）",
          dict(Counter(c["bucket"] for c in picked)), dict(Counter(c["consensus"] for c in picked)))
    print("按题型", dict(Counter(c.get("lens", "debate") for c in picked)))
    for b in BUCKETS:
        if len(by_bucket[b]) < quota[b]:
            print(f"注意：{b} 只有 {len(by_bucket[b])} 条，不够 {quota[b]}")


if __name__ == "__main__":
    main()
