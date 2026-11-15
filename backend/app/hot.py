"""热榜预计算：取知乎热榜，过滤敏感与不适合做立场地图的话题，逐个排队分析（source=hot）。"""
from __future__ import annotations

import asyncio
import json
import logging
import re
import time

from .db import beijing_day
from .orchestrator import Orchestrator
from .sensitive import check

log = logging.getLogger("chengling.hot")
DEFAULT_LIMIT = 6
MAX_QUESTION_LEN = 60


def clean_title(title: str) -> str:
    t = re.sub(r"\s+", " ", title or "").strip()
    return t[:MAX_QUESTION_LEN]


async def precompute(orch: Orchestrator, *, limit: int = DEFAULT_LIMIT, wait: bool = True) -> list[dict]:
    """返回本次处理的条目：{question, topic_id, status | skipped}。"""
    s = orch.s
    if not s.zhihu:
        return []
    items = await s.zhihu.hot_list(30)
    picked: list[dict] = []
    for it in items:
        if len([p for p in picked if "skipped" not in p]) >= limit:
            break
        q = clean_title(it.get("Title", ""))
        if len(q) < 4:
            continue
        verdict = await check(q, s.judges, hot=True)
        if not verdict.allowed:
            picked.append({"question": q, "skipped": verdict.reason})
            continue
        res = orch.submit(q, source="hot")
        s.db.execute("UPDATE topics SET source='hot' WHERE id=?", (res["topic_id"],))
        # 记录热榜缩略图，首页卡片用
        s.db.cache_put(f"hot_meta:{res['topic_id']}", {"thumbnail": it.get("ThumbnailUrl") or "",
                                                       "day": beijing_day(), "url": it.get("Url") or ""}, 7 * 86400)
        picked.append({"question": q, **res})
        if wait:
            await orch.wait(res["topic_id"])
    log.info("hot precompute: %s", picked)
    return picked


def hot_topics(orch: Orchestrator, day: str | None = None) -> dict:
    """首页热榜：当天（北京时间）预计算完成的议题；当天没有就用最近一天的。"""
    rows = orch.db.query("SELECT id, question, result_json, created_at FROM topics"
                         " WHERE source='hot' AND status='done' ORDER BY created_at DESC LIMIT 60")
    items, date = [], None
    for r in rows:
        meta = orch.db.cache_get(f"hot_meta:{r['id']}") or {}
        d = meta.get("day") or day or beijing_day()
        if date is None:
            date = d
        if d != date:
            break
        result = json.loads(r["result_json"])
        items.append({"topic_id": r["id"], "question": r["question"], "summary": result.get("summary"),
                      "route": result.get("route"),
                      "thumbnail": meta.get("thumbnail", "")})
    return {"date": date, "items": items}


async def daily_loop(orch: Orchestrator, hours: tuple[int, ...], limit: int = DEFAULT_LIMIT) -> None:
    """按北京时间整点（如 8 点、20 点）跑预计算。用环境变量开启，见 main.py。"""
    done_marks: set[str] = set()
    while True:
        bj = time.gmtime(time.time() + 8 * 3600)
        mark = f"{beijing_day()}-{bj.tm_hour}"
        if bj.tm_hour in hours and mark not in done_marks:
            done_marks.add(mark)
            try:
                await precompute(orch, limit=limit)
            except Exception:  # noqa: BLE001
                log.exception("hot precompute failed")
        await asyncio.sleep(60)

