"""命令行：python -m app.cli status | retrieve "议题" | judge-smoke"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time

from .config import load_settings
from .pipeline.retrieve import retrieve, topic_id_for
from .services import Services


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
    p = sub.add_parser("retrieve")
    p.add_argument("topic")
    p.add_argument("--max-answers", type=int, default=80)
    sub.add_parser("judge-smoke")
    args = ap.parse_args(argv)

    async def run() -> None:
        s = Services.create(load_settings())
        try:
            if args.cmd == "status":
                await _status(s)
            elif args.cmd == "retrieve":
                await _retrieve(s, args.topic, args.max_answers)
            elif args.cmd == "judge-smoke":
                await _judge_smoke(s)
        finally:
            await s.aclose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
