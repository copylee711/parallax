"""命令行：python -m app.cli status | topics | report | retrieve "议题" | analyze "议题" | hot | export-training | sensitive "话题" | judge-smoke"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

from .config import REPO_DIR, load_settings
from .pipeline.retrieve import retrieve, topic_id_for
from .services import Services


async def _analyze(s: Services, topic: str, source: str, force: bool = False) -> None:
    from .orchestrator import Orchestrator

    orch = Orchestrator(s)
    t0 = time.monotonic()
    inner = orch.emit

    async def emit(tid: str, kind: str, data: dict) -> None:
        await inner(tid, kind, data)
        dt = f"{time.monotonic() - t0:6.1f}s"
        if kind == "stage":
            print(f"{dt} [{data['stage']}] {data['state']}")
        elif kind == "search":
            print(f"{dt}   检索 {data['arm']:<14} 返回 {data['returned']:>2} 新增 {data['new']:>2} 累计 {data['total_answers']}")
        elif kind in ("claims", "stance") and data["done"] == data["total"]:
            print(f"{dt}   {kind} {data['done']}/{data['total']}")
        elif kind == "propositions":
            for it in data["items"]:
                print(f"{dt}   {it['id']:<4}{it['type']:<11}{it['text']}")
        elif kind == "error":
            print(f"{dt} 失败：{data}")

    orch.emit = emit  # type: ignore[method-assign]
    res = orch.submit(topic, source=source, force=force)
    print("提交：", res)
    await orch.wait(res["topic_id"])
    row = s.db.one("SELECT status, result_json, error FROM topics WHERE id=?", (res["topic_id"],))
    print(f"状态 {row['status']}，用时 {time.monotonic() - t0:.1f} 秒")
    if row["result_json"]:
        r = json.loads(row["result_json"])
        text = {p["id"]: p["text"] for p in r["propositions"]}
        print("摘要：", json.dumps(r["summary"], ensure_ascii=False))
        print("阵营：", [(c["id"], c["label"], c["size"]) for c in r["camps"]], "强度", r["camp_strength"])
        print("共识：", [text[p] for p in r["consensus"]])
        for c in r["cruxes"]:
            print("分歧：", c["question"], [(x["camp"], x["stance"], x["argument"]) for x in c["sides"]])
        for p in r["propositions"]:
            print(f"  {p['id']:<4} 表态 {p['stated_by']:>2} 桥接 {p['bridging']} 分歧 {p['divisiveness']}  {p['text']}")
        print("提示：", r["notices"], "覆盖：", {k: v for k, v in r["coverage"].items() if k != "rounds"})
    elif row["error"]:
        print("错误：", row["error"])


async def _hot(s: Services, limit: int) -> None:
    from .hot import precompute
    from .orchestrator import Orchestrator

    for item in await precompute(Orchestrator(s), limit=limit):
        print(item)


async def _sensitive(s: Services, text: str) -> None:
    from .sensitive import check

    print(await check(text, s.judges), await check(text, s.judges, hot=True))


async def _status(s: Services) -> None:
    print(json.dumps(await s.status(), ensure_ascii=False, indent=2))


async def _retrieve(s: Services, topic: str, max_answers: int) -> None:
    async def emit(kind: str, data: dict) -> None:
        print(f"  [{kind}] {data['arm']:<14} 返回 {data['returned']:>2}  新增 {data['new']:>2}  累计 {data['total_answers']}")

    t0 = time.monotonic()
    r = await retrieve(topic, zhihu=s.zhihu, llm=s.llm, db=s.db, max_answers=max_answers, emit=emit)
    bands: dict[str, int] = {}
    for a in r.answers.values():
        bands[a.band or "unknown"] = bands.get(a.band or "unknown", 0) + 1
    print(f"议题 {topic}  topic_id={topic_id_for(topic)}")
    print("检索式:", r.queries)
    print(f"去重回答 {len(r.answers)}，实际搜索 {r.searches_used} 次，用时 {time.monotonic() - t0:.1f} 秒")
    print("各时间片回答数:", dict(sorted(bands.items())))


async def _judge_smoke(s: Services) -> None:
    props = {"p1": "新能源汽车将成为主流", "p2": "燃油车会在十年内被淘汰"}
    cells = await s.judges.judge("新能源车才是未来，燃油车会被淘汰，这只是时间问题。", props)
    for pid, c in cells.items():
        print(pid, c.label, c.confidence, c.raw)
    res = await s.llm.chat("只回答两个字：你好", purpose="smoke", max_tokens=20, cache=False)
    print("llm:", res.provider, res.model, repr(res.text), f"{res.latency_ms}ms")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="chengling")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("topics", help="列出全部议题：topic_id、状态、来源、问题")
    p = sub.add_parser("report", help="调参报告：各议题的阵营、共识、分歧与耗时")
    p.add_argument("--topics", default="", help="逗号分隔的 topic_id，默认全部已完成的议题")
    p = sub.add_parser("retrieve")
    p.add_argument("topic")
    p.add_argument("--max-answers", type=int, default=80)
    sub.add_parser("judge-smoke")
    p = sub.add_parser("analyze")
    p.add_argument("topic")
    p.add_argument("--source", default="user", choices=["user", "hot", "curated"])
    p.add_argument("--fresh", action="store_true", help="不复用 24 小时内的结果")
    p = sub.add_parser("hot")
    p.add_argument("--limit", type=int, default=6)
    p = sub.add_parser("export-training")
    p.add_argument("--out", default=None, help="默认 training/data/stance.jsonl，--all-cells 时为 cells.jsonl")
    p.add_argument("--all-cells", action="store_true", help="导出全部格子（含判官原始判断），供抽标注集与评测")
    p.add_argument("--topics", default="", help="只导出这些议题，逗号分隔的 topic_id")
    p = sub.add_parser("sensitive")
    p.add_argument("text")
    args = ap.parse_args(argv)

    async def run() -> None:
        s = Services.create(load_settings())
        try:
            if args.cmd == "status":
                await _status(s)
            elif args.cmd == "report":
                from .tuning import print_report
                print_report(s.db, [t for t in args.topics.split(",") if t.strip()] or None)
            elif args.cmd == "topics":
                for r in s.db.query("SELECT id, status, source, question FROM topics ORDER BY created_at"):
                    print(f"{r['id']}  {r['status']:<8}{r['source']:<8}{r['question']}")
            elif args.cmd == "retrieve":
                await _retrieve(s, args.topic, args.max_answers)
            elif args.cmd == "judge-smoke":
                await _judge_smoke(s)
            elif args.cmd == "analyze":
                await _analyze(s, args.topic, args.source, args.fresh)
            elif args.cmd == "hot":
                await _hot(s, args.limit)
            elif args.cmd == "export-training":
                from .training_export import export, export_cells
                topics = [t for t in args.topics.split(",") if t.strip()]
                if args.all_cells:
                    out = Path(args.out or REPO_DIR / "training" / "data" / "cells.jsonl")
                    print(export_cells(s.db, out, topics or None), "→", out)
                else:
                    out = Path(args.out or REPO_DIR / "training" / "data" / "stance.jsonl")
                    print(export(s.db, out), "→", out)
            elif args.cmd == "sensitive":
                await _sensitive(s, args.text)
        finally:
            await s.aclose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
