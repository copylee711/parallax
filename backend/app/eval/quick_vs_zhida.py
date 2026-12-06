"""快答评测（规格 07 §8）：20 道不同类型的题，Parallax 快答与知乎直答（zhida-fast-1p5）对比。

量三件事：
- 可追溯：快答每段是否带出处、引用了多少条来源；直答 API 返回的正文里有没有可点的出处。
- 组件：每道题插了几个、哪几种、被校验丢掉几个。
- 质量：两个第三方决策模型（jev、pplx-decider，不是生成快答的模型）盲评，各评两次、交换 A/B 顺序抵消位置偏好。
  盲评只看正文文字：去掉快答的 [s3] 编号和组件、直答的 Markdown 记号，两边都截到 1500 字。

会真实调用知乎搜索、全网搜索、直答与大模型。用法：python -m app.eval.quick_vs_zhida
结果：docs/eval/quick-vs-zhida.json（原始输出）与 docs/eval/quick-vs-zhida.md（汇总）。
"""
from __future__ import annotations

import asyncio
import json
import re
import statistics
import time
from pathlib import Path

from ..config import load_settings
from ..pipeline.quick import QuickRunner
from ..services import Services

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "docs" / "eval" / "quick-vs-zhida.json"
OUT = ROOT / "docs" / "eval" / "quick-vs-zhida.md"

QUESTIONS = [
    ("debate", "年轻人该不该躺平"), ("debate", "大学生该不该考公"), ("debate", "AI 会让程序员失业吗"),
    ("debate", "孩子该不该学奥数"),
    ("review", "iPhone 17 值得买吗"), ("review", "小米 SU7 开起来怎么样"), ("review", "霸王茶姬好喝吗"),
    ("pick", "2000 元左右的降噪耳机推荐哪款"), ("pick", "新手入门买什么相机"), ("pick", "适合学生的轻薄本推荐"),
    ("guide", "如何开始健身减脂"), ("guide", "第一次去日本自由行怎么规划"), ("guide", "怎么备考雅思"),
    ("explain", "为什么天空是蓝色的"), ("explain", "隔夜菜会致癌吗"), ("explain", "量子纠缠能超光速传递信息吗"),
    ("cause", "为什么现在年轻人不爱结婚"), ("cause", "为什么国产动画电影这几年崛起了"),
    ("experience", "在大厂工作是什么体验"), ("experience", "一个人在大城市生活是什么体验"),
]
CLIP = 1500
INSTRUCTION = ("比较两个回答对同一个问题的质量。看：是否直接回答了问题；论断是否具体、可信、不自相矛盾；"
               "有没有明显的事实错误、空话套话或答非所问。只看内容质量，不要因为更长就判更好。")
CRITERIA = {"A": "回答 A 明显更好", "B": "回答 B 明显更好", "tie": "两者差不多"}


def plain_quick(body: str) -> str:
    return re.sub(r"\s*\[s\d+\]", "", body).strip()[:CLIP]


def plain_zhida(text: str) -> str:
    text = re.sub(r"\*\*|__|^#{1,6}\s*", "", text, flags=re.M)
    text = re.sub(r"\[\^?\d+\]|【\d+】", "", text)
    return text.strip()[:CLIP]


async def run_quick(runner: QuickRunner, q: str) -> dict:
    t0 = time.monotonic()
    first = None
    out = {"body": "", "widgets": [], "sources": [], "dropped": [], "error": None}
    async for kind, data in runner.run(q):
        if kind == "delta" and first is None:
            first = time.monotonic() - t0
        if kind == "delta":
            out["body"] += data["text"]
        elif kind == "widget":
            out["widgets"].append(data)
        elif kind == "sources":
            out["sources"] = data["items"]
        elif kind == "route":
            out["route"] = data.get("lens")
        elif kind == "done":
            out["id"], out["dropped"] = data.get("id"), data.get("dropped") or []
        elif kind == "error":
            out["error"] = data.get("message")
    out["first_s"] = round(first, 1) if first else None
    out["total_s"] = round(time.monotonic() - t0, 1)
    return out


def quick_metrics(r: dict) -> dict:
    paras = [p.strip() for p in r["body"].split("\n") if p.strip() and not p.strip().startswith("::widget")]
    cited = [p for p in paras if re.search(r"\[s\d+\]", p)]
    ids = set(re.findall(r"\[(s\d+)\]", r["body"]))
    by_id = {s["id"]: s for s in r["sources"]}
    return {"paras": len(paras), "cited_paras": len(cited), "cited_sources": len(ids),
            "cited_zhihu": sum(1 for i in ids if by_id.get(i, {}).get("kind") == "zhihu"),
            "cited_web": sum(1 for i in ids if by_id.get(i, {}).get("kind") == "web"),
            "widgets": [w["kind"] for w in r["widgets"]], "dropped": r["dropped"], "chars": len(r["body"])}


def zhida_metrics(text: str) -> dict:
    return {"chars": len(text), "links": len(re.findall(r"https?://", text)),
            "markers": len(re.findall(r"\[\^?\d+\]|【\d+】", text))}


async def judge_pair(judges, q: str, a: str, b: str) -> list[dict]:
    """每个第三方判官评两次：快答在 A、直答在 B；再交换。返回每票（以快答视角写 win/lose/tie）。"""
    votes = []
    for j in judges:
        for quick_first in (True, False):
            x, y = (a, b) if quick_first else (b, a)
            state = f"问题：{q}\n\n回答 A：\n{x}\n\n回答 B：\n{y}"
            r = await j.choice(state, INSTRUCTION, CRITERIA, purpose="eval_quick")
            if not r:
                votes.append({"judge": j.name, "quick_first": quick_first, "vote": None})
                continue
            pick = r[0]
            vote = "tie" if pick == "tie" else ("win" if (pick == "A") == quick_first else "lose")
            votes.append({"judge": j.name, "quick_first": quick_first, "vote": vote, "confidence": r[1]})
    return votes


async def main() -> None:
    s = Services.create(load_settings())
    runner = QuickRunner(s)
    judges = [j for j in s.judges.judges if j.name != "llm"] if s.judges else []
    rows = json.loads(RAW.read_text(encoding="utf-8")) if RAW.exists() else []
    done = {r["question"] for r in rows}
    try:
        for lens, q in QUESTIONS:
            if q in done:
                continue
            print("…", q, flush=True)
            quick = await run_quick(runner, q)
            t0 = time.monotonic()
            try:
                zd = await s.zhihu.zhida(q)
                zd_err = None
            except Exception as e:  # noqa: BLE001  评测里记下失败原因即可
                zd, zd_err = "", str(e)
            zd_s = round(time.monotonic() - t0, 1)
            votes = await judge_pair(judges, q, plain_quick(quick["body"]), plain_zhida(zd)) if quick["body"] and zd else []
            rows.append({"lens": lens, "question": q, "quick": {**quick, "metrics": quick_metrics(quick)},
                         "zhida": {"content": zd, "error": zd_err, "total_s": zd_s, "metrics": zhida_metrics(zd)},
                         "votes": votes})
            RAW.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        await s.aclose()
    report(rows)


def report(rows: list[dict]) -> None:
    ok = [r for r in rows if r["quick"]["body"] and r["zhida"]["content"]]
    qm = [r["quick"]["metrics"] for r in ok]
    zm = [r["zhida"]["metrics"] for r in ok]
    votes = [v for r in ok for v in r["votes"] if v["vote"]]
    count = lambda k: sum(v["vote"] == k for v in votes)
    per_judge = {}
    for v in votes:
        per_judge.setdefault(v["judge"], []).append(v["vote"])
    med = lambda xs: statistics.median(xs) if xs else 0
    widget_kinds = sorted({k for m in qm for k in m["widgets"]})
    L = ["# 快答评测：Parallax 快答 vs 知乎直答（20 题）", "",
         "由 `python -m app.eval.quick_vs_zhida` 生成；每道题的原始输出在 `quick-vs-zhida.json`。", "",
         "**方法**：20 道题覆盖七种问题类型（争鸣 4、口碑 3、推荐 3、攻略 3、解惑 3、成因 2、经历 2）。同一时间分别调用 Parallax 快答（现场检索知乎与全网、流式生成）"
         "和知乎直答开放接口 `zhida-fast-1p5`（非流式）。质量由两个第三方决策模型盲评（jev、pplx-decider，都不是生成快答的模型），"
         "每个判官评两次并交换 A/B 位置；盲评只看正文文字，去掉了快答的来源编号与组件、直答的 Markdown 记号，两边都截到 1500 字。"
         "这只是自动评测，判官也可能偏好某种文风，结论仅供参考。", "",
         f"有效题数：{len(ok)}/{len(rows)}。", "",
         "## 可追溯与组件", "",
         "| 指标 | Parallax 快答 | 知乎直答（API 返回正文） |", "|---|---|---|",
         f"| 带出处的段落 | {sum(m['cited_paras'] for m in qm)}/{sum(m['paras'] for m in qm)}"
         f"（{sum(m['cited_paras'] for m in qm) / max(1, sum(m['paras'] for m in qm)):.0%}） | — |",
         f"| 每题引用的来源（中位数） | {med([m['cited_sources'] for m in qm])} 条（知乎 {med([m['cited_zhihu'] for m in qm])}、网页 {med([m['cited_web'] for m in qm])}） | "
         f"正文含链接的题 {sum(1 for m in zm if m['links'])} 道、含编号标注的题 {sum(1 for m in zm if m['markers'])} 道 |",
         f"| 可视化组件 | {sum(len(m['widgets']) for m in qm)} 个，{sum(1 for m in qm if m['widgets'])} 道题有；种类：{'、'.join(widget_kinds) or '无'} | 无（纯文字） |",
         f"| 被校验丢掉的组件 | {sum(len(m['dropped']) for m in qm)} 个 | — |",
         f"| 正文字数（中位数） | {med([m['chars'] for m in qm])} | {med([m['chars'] for m in zm])} |",
         f"| 首字时间（中位数） | {med([r['quick']['first_s'] for r in ok if r['quick']['first_s']])} 秒 | 非流式 |",
         f"| 完整回答用时（中位数） | {med([r['quick']['total_s'] for r in ok])} 秒 | {med([r['zhida']['total_s'] for r in ok])} 秒 |", "",
         "## 盲评", "",
         f"共 {len(votes)} 票（以快答的视角）：胜 {count('win')}、平 {count('tie')}、负 {count('lose')}。", ""]
    for name, vs in per_judge.items():
        L.append(f"- {name}：胜 {vs.count('win')}、平 {vs.count('tie')}、负 {vs.count('lose')}")
    L += ["", "## 逐题", "", "| 类型 | 问题 | 快答出处段落 | 组件 | 快答用时 | 直答用时 | 盲评（胜/平/负） |", "|---|---|---|---|---|---|---|"]
    for r in rows:
        m = r["quick"]["metrics"]
        vs = [v["vote"] for v in r["votes"] if v["vote"]]
        L.append(f"| {r['lens']} | {r['question']} | {m['cited_paras']}/{m['paras']} | {'、'.join(m['widgets']) or '—'} | "
                 f"{r['quick']['total_s']} 秒 | {r['zhida']['total_s']} 秒 | "
                 f"{vs.count('win')}/{vs.count('tie')}/{vs.count('lose')}{'（' + (r['zhida']['error'] or r['quick']['error'] or '') + '）' if (r['zhida']['error'] or r['quick']['error']) else ''} |")
    OUT.write_text("\n".join(L) + "\n", encoding="utf-8")
    print("->", OUT)


if __name__ == "__main__":
    asyncio.run(main())
