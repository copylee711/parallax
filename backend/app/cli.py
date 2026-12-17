"""命令行：python -m app.cli status | topics | report | retrieve "议题" | analyze "议题" | hot | export-training | negate-props | sensitive "话题" | judge-smoke"""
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


async def _negate(s: Services, inputs: list[str], out: str | None) -> None:
    from .training_export import negate_propositions

    seen, rows = set(), []
    for path in inputs:
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            key = (r["topic_id"], r["proposition"])
            if key not in seen:
                seen.add(key)
                rows.append({"topic_id": r["topic_id"], "question": r.get("question"), "proposition": r["proposition"]})
    res = await negate_propositions(s.llm, rows)
    dest = Path(out or REPO_DIR / "training" / "data" / "negations.jsonl")
    dest.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in res), encoding="utf-8")
    print(f"命题 {len(rows)} 条，写出反向 {len(res)} 条 → {dest}")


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


async def _route(s: Services, questions: list[str], hot: bool, out: str | None) -> None:
    """路由实测：给几道题或当前热榜分类，打印两路结果。--out 把结果写成 JSONL（供人工标注评测，不进仓库）。"""
    from .hot import clean_title
    from .pipeline.route import route

    if hot:
        questions = [clean_title(it.get("Title", "")) for it in await s.zhihu.hot_list(30)]
    rows = []
    for q in questions:
        r = await route(q, llm=s.llm, judges=s.judges)
        rows.append({"question": q, **r.to_json()})
        flag = "?" if r.low else " "
        print(f"{r.name}{flag} {r.confidence:.2f}  {json.dumps(r.by, ensure_ascii=False):<44} {q}")
    if out:
        with open(out, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")


async def _route_backfill(s: Services) -> None:
    """给已完成、还没有路由结果的议题补上 route（只改 result_json，不重跑分析）。"""
    from .pipeline.route import route

    rows = s.db.query("SELECT id, question, result_json FROM topics WHERE status='done' AND result_json IS NOT NULL")
    for r in rows:
        result = json.loads(r["result_json"])
        if result.get("route"):
            continue
        rt = await route(r["question"], llm=s.llm, judges=s.judges, topic_id=r["id"])
        result.update(lens="debate", route={**rt.to_json(), "applied": "debate"})
        s.db.execute("UPDATE topics SET result_json=? WHERE id=?", (json.dumps(result, ensure_ascii=False), r["id"]))
        print(f"{rt.name}{'?' if rt.low else ' '} {r['question']}")


async def _judge_smoke(s: Services) -> None:
    props = {"p1": "新能源汽车将成为主流", "p2": "燃油车会在十年内被淘汰"}
    cells = await s.judges.judge("新能源车才是未来，燃油车会被淘汰，这只是时间问题。", props)
    for pid, c in cells.items():
        print(pid, c.label, c.confidence, c.raw)
    res = await s.llm.chat("只回答两个字：你好", purpose="smoke", max_tokens=20, cache=False)
    print("llm:", res.provider, res.model, repr(res.text), f"{res.latency_ms}ms")


async def _timecheck(s: Services, topic_id: str, out: str | None) -> None:
    from .pipeline.timecheck import store_draft, time_check
    res = await time_check(s.db, s.zhihu, s.llm, topic_id)
    if "skipped" in res:
        print("跳过：", res["skipped"])
        return
    store_draft(s.db, topic_id, res["predictions"])
    path = Path(out) if out else Path(s.settings.db_path).parent / f"timecheck-{topic_id}.json"
    path.write_text(json.dumps({"topic_id": topic_id, **res}, ensure_ascii=False, indent=2), encoding="utf-8")
    for p in res["predictions"]:
        print(f"{p['id']} [{p['verdict']}] {p['made_in']} · {p['backers']} 个回答 · {p['claim']}")
        print("    ", p["note"])
        for e in p["evidence"]:
            print("     ", e["host"], e["title"][:40], e["url"])
    print("草稿 →", path, "（核对、修改后用 timecheck-publish 发布）")


def _accounts_cmd(args) -> None:
    """账户相关命令只碰本地数据库，不装配外部客户端。"""
    from .accounts import Accounts, tier_of
    from .db import Database

    acc = Accounts(Database(load_settings().db_path))
    day = lambda ts: time.strftime("%Y-%m-%d", time.gmtime(ts + 8 * 3600)) if ts else "-"  # noqa: E731
    if args.cmd == "invite":
        code = acc.create_invite(args.note, args.uses, args.days, args.valid)
        print(f"{code}  （{args.note}，{args.uses} 人可用，特权 {args.days} 天，{args.valid} 天内有效）")
        print(f"激活链接：https://parallax.copylee.cn/activate?code={code}")
    elif args.cmd == "invites":
        for r in acc.invites():
            print(f"{r['note']}	{r['used']}/{r['max_uses']}	特权 {r['grant_days']} 天	有效至 {day(r['expires_at'])}")
    elif args.cmd == "users":
        for u in acc.users():
            print(f"{u['id']}	{u['name']}	{'知乎' if u['zhihu'] else '邮箱'}	{tier_of(u)}"
                  f"	特权至 {day(u['privileged_until'])}	最近 {day(u['last_seen'])}")
    elif args.cmd == "privilege":
        until = acc.grant(args.user_id, args.days)
        print(f"特权到 {day(until)}" if until else "已撤销特权")


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="parallax")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("topics", help="列出全部议题：topic_id、状态、来源、问题")
    p = sub.add_parser("report", help="调参报告：各议题的阵营、共识、分歧与耗时")
    p.add_argument("--topics", default="", help="逗号分隔的 topic_id，默认全部已完成的议题")
    p = sub.add_parser("retrieve")
    p.add_argument("topic")
    p.add_argument("--max-answers", type=int, default=80)
    sub.add_parser("judge-smoke")
    p = sub.add_parser("route", help="问题路由实测（规格 06 §3）")
    p.add_argument("questions", nargs="*")
    p.add_argument("--hot", action="store_true", help="对当前热榜前 30 分类")
    p.add_argument("--out", default=None)
    sub.add_parser("route-backfill", help="给已完成的议题补路由结果")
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
    p = sub.add_parser("negate-props", help="给训练命题写反向命题（v2 数据增广）")
    p.add_argument("inputs", nargs="+", help="train.jsonl / val.jsonl 等")
    p.add_argument("--out", default=None, help="默认 training/data/negations.jsonl")
    p = sub.add_parser("sensitive")
    p.add_argument("text")
    p = sub.add_parser("timecheck", help="时间检验（02 §H）：生成草稿 JSON 供人工核对，不改结果")
    p.add_argument("topic_id")
    p.add_argument("--out", default=None, help="默认 <数据库目录>/timecheck-<topic_id>.json")
    p = sub.add_parser("timecheck-publish", help="把人工核对过的时间检验草稿写进结果，议题标为精选")
    p.add_argument("draft", help="timecheck 生成并核对过的 JSON 文件")
    p = sub.add_parser("quick-repair", help="把已保存快答正文里没被识别的组件行重新解析成组件")
    p.add_argument("ids", nargs="*", help="快答 id；不填则检查全部已完成的快答")
    p = sub.add_parser("invite", help="生成特权激活码（01 §7.4），只显示一次")
    p.add_argument("--note", default="特权", help="备注，如 评委、队员")
    p.add_argument("--uses", type=int, default=10, help="可用人数")
    p.add_argument("--days", type=int, default=30, help="激活后特权天数")
    p.add_argument("--valid", type=int, default=14, help="激活码有效天数")
    sub.add_parser("invites", help="列出激活码用量")
    sub.add_parser("users", help="列出登录过的账户")
    p = sub.add_parser("privilege", help="直接授予或撤销特权")
    p.add_argument("user_id")
    p.add_argument("--days", type=int, default=30, help="0 为撤销")
    args = ap.parse_args(argv)
    if args.cmd in ("invite", "invites", "users", "privilege"):
        _accounts_cmd(args)
        return

    async def run() -> None:
        s = Services.create(load_settings())
        try:
            if args.cmd == "status":
                await _status(s)
            elif args.cmd == "report":
                from .tuning import print_report
                print_report(s.db, [t for t in args.topics.split(",") if t.strip()] or None)
            elif args.cmd == "topics":
                from .training_export import lens_map
                lenses = lens_map(s.db)
                for r in s.db.query("SELECT id, status, source, question FROM topics ORDER BY created_at"):
                    print(f"{r['id']}  {r['status']:<8}{r['source']:<8}{lenses.get(r['id'], '-'):<11}{r['question']}")
            elif args.cmd == "retrieve":
                await _retrieve(s, args.topic, args.max_answers)
            elif args.cmd == "route-backfill":
                await _route_backfill(s)
            elif args.cmd == "route":
                await _route(s, args.questions, args.hot, args.out)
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
            elif args.cmd == "negate-props":
                await _negate(s, args.inputs, args.out)
            elif args.cmd == "sensitive":
                await _sensitive(s, args.text)
            elif args.cmd == "timecheck":
                await _timecheck(s, args.topic_id, args.out)
            elif args.cmd == "timecheck-publish":
                from .pipeline.timecheck import publish
                draft = json.loads(Path(args.draft).read_text(encoding="utf-8"))
                print("已发布", publish(s.db, draft["topic_id"], draft["predictions"]), "条预测 →", draft["topic_id"])
            elif args.cmd == "quick-repair":
                from .pipeline.quick import QuickRunner
                runner = QuickRunner(s)
                ids = args.ids or [r["id"] for r in s.db.query("SELECT id FROM quick_answers WHERE status='done'"
                                                                " AND (body LIKE '%::%' OR body LIKE '%{\"kind\"%')")]
                for qid in ids:
                    res = await runner.repair(qid)
                    if res:
                        print(qid, "去掉", res["removed"], "行，补回组件", res["added"])
        finally:
            await s.aclose()

    asyncio.run(run())


if __name__ == "__main__":
    main()
