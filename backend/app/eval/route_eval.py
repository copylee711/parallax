"""路由评测（规格 06 §3 第 5 条）：80 条线上题目，比对线上路由结果与标注。

数据：docs/eval/route-80.json。题目从线上数据库里有路由记录的去重题目中按固定种子（20261206）随机抽 80 条；
predicted 是这道题当时线上路由的真实输出（大模型 + 判官双路），不是重跑。
标注由开发时的 AI 助手（Claude）只看题目、按 route.py 里七个透镜的书面定义逐条给出：gold 是首选，
also_ok 是题目本身两可时也算对的次选。用法：python -m app.eval.route_eval
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from ..pipeline.route import LENSES

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "docs" / "eval" / "route-80.json"
OUT = ROOT / "docs" / "eval" / "route.md"


def main() -> None:
    rows = json.loads(DATA.read_text(encoding="utf-8"))
    n = len(rows)
    strict = sum(r["predicted"] == r["gold"] for r in rows)
    lenient = sum(r["predicted"] == r["gold"] or r["predicted"] in r["also_ok"] for r in rows)
    lows = [r for r in rows if r.get("low")]
    highs = [r for r in rows if not r.get("low")]
    acc = lambda rs: sum(r["predicted"] == r["gold"] or r["predicted"] in r["also_ok"] for r in rs) / len(rs) if rs else 0
    agree = [r for r in rows if (r.get("by") or {}).get("llm") and (r.get("by") or {}).get("judge")
             and r["by"]["llm"][0] == r["by"]["judge"][0]]
    gold_count = Counter(r["gold"] for r in rows)
    per = []
    for lens, (name, _) in LENSES.items():
        g = [r for r in rows if r["gold"] == lens]
        p = [r for r in rows if r["predicted"] == lens]
        tp = sum(r["predicted"] == lens for r in g)
        per.append((lens, name, len(g), len(p), tp))
    confusion = Counter((r["gold"], r["predicted"]) for r in rows if r["predicted"] != r["gold"])
    wrong = [r for r in rows if not (r["predicted"] == r["gold"] or r["predicted"] in r["also_ok"])]

    L = ["# 路由评测（80 题）", "",
         "由 `python -m app.eval.route_eval` 生成。题目、标签与线上路由结果在 `route-80.json`。", "",
         "**方法**：从线上数据库里有路由记录的 348 道去重题目（热榜预计算 + 用户提交）中按固定种子随机抽 80 道。"
         "「预测」是这道题当时线上路由的真实输出（大模型与判官双路），不是为评测重跑的。"
         "「标签」由开发时的 AI 助手（Claude）只看题目、按 `pipeline/route.py` 中七个透镜的书面定义给出，不是人工标注；"
         "有的题本身两可（例如「为什么人类不长尾巴」既是科普也是追问原因），这类题额外记一个也算对的次选。", "",
         "| 指标 | 数值 |", "|---|---|",
         f"| 严格准确率（只认首选标签） | {strict}/{n} = {strict / n:.0%} |",
         f"| 宽松准确率（首选或次选） | {lenient}/{n} = {lenient / n:.0%} |",
         f"| 置信度正常的题（{len(highs)} 道）宽松准确率 | {acc(highs):.0%} |",
         f"| 标为低置信的题（{len(lows)} 道）宽松准确率 | {acc(lows):.0%} |",
         f"| 大模型与判官两路一致的题 | {len(agree)}/{n}，其中宽松准确率 {acc(agree):.0%} |", "",
         "## 各透镜", "", "| 透镜 | 标签里有几道 | 预测为它的 | 标签是它且预测对 | 召回 | 精确 |", "|---|---|---|---|---|---|"]
    for lens, name, g, p, tp in per:
        L.append(f"| {name}（{lens}） | {g} | {p} | {tp} | {tp / g:.0%} | {tp / p:.0%} |" if g and p else
                 f"| {name}（{lens}） | {g} | {p} | {tp} | {'—' if not g else f'{tp / g:.0%}'} | {'—' if not p else f'{tp / p:.0%}'} |")
    L += ["", "## 最常见的混淆（标签 → 预测，只计首选不符的）", ""]
    for (g, p), c in confusion.most_common(8):
        L.append(f"- {LENSES[g][0]} → {LENSES[p][0]}：{c} 道")
    L += ["", f"## 宽松口径下也算错的 {len(wrong)} 道", "", "| 题目 | 标签 | 预测 | 置信度 |", "|---|---|---|---|"]
    for r in wrong:
        L.append(f"| {r['question'][:46]} | {LENSES[r['gold']][0]} | {LENSES[r['predicted']][0]} | {r.get('confidence')} |")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"strict {strict}/{n} lenient {lenient}/{n} -> {OUT}")


if __name__ == "__main__":
    main()
