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
HOME_ITEMS = 12      # 首页热榜至少展示这么多条：当天不够就用前几天的补上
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
        # 早上已经画过的题晚上会直接复用，不占名额，这样晚上那一轮能补上新的题
        if len([p for p in picked if "skipped" not in p and not p.get("cached")]) >= limit:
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
    """首页热榜：最近一天（北京时间）预计算完成的议题；不足 HOME_ITEMS 条时用前几天的补上（每条标出日期）。"""
    rows = orch.db.query("SELECT id, question, result_json, created_at FROM topics"
                         " WHERE source='hot' AND status='done' ORDER BY created_at DESC LIMIT 80")
    items, date, seen = [], None, set()
    for r in rows:
        meta = orch.db.cache_get(f"hot_meta:{r['id']}") or {}
        d = meta.get("day") or day or beijing_day()
        if date is None:
            date = d
        if d != date and len(items) >= HOME_ITEMS:
            break
        if r["question"] in seen:
            continue
        seen.add(r["question"])
        result = json.loads(r["result_json"])
        items.append({"topic_id": r["id"], "question": r["question"], "summary": result.get("summary"),
                      "route": result.get("route"), "day": d,
                      "thumbnail": meta.get("thumbnail", "")})
    # 重跑过的旧题会排到前面：标题日期取这批里最新的一天，当天的排在前面
    if items:
        date = max(i["day"] for i in items)
        items.sort(key=lambda i: i["day"], reverse=True)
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

