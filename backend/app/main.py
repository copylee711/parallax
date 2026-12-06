"""FastAPI 入口。接口契约见 docs/design/01-数据契约与接口.md §3–§4。"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import hot as hotmod
from .config import REPO_DIR, load_settings
from .orchestrator import Orchestrator
from .pipeline import followup
from .pipeline.quick import QuickRunner
from .pipeline.route import LENSES
from .sensitive import check as sensitive_check
from .sensitive import keyword_hit
from .services import Services

log = logging.getLogger("parallax")

PLACEHOLDER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Parallax</title>
<body style="font-family:system-ui,sans-serif;max-width:34rem;margin:18vh auto;padding:0 1rem;color:#2b2b2b;line-height:1.7">
<h1 style="font-weight:600">Parallax</h1>
<p>把知乎上的一场争论，画成一张看得见共识与分歧的地图。</p>
<p style="color:#888">正在建设中。</p></body></html>"""

QUESTION_MIN, QUESTION_MAX = 2, 60
QUICK_MAX = 100
QUICK_PER_DAY, QUICK_PER_MINUTE = 30, 6
ASK_PER_DAY, ASK_PER_MINUTE = 40, 6
PER_IP_DAY, PER_IP_MINUTE = 5, 1
PAGE = 20
STATUS_CODE = {"bad_request": 400, "not_found": 404, "rate_limited": 429, "quota_exhausted": 503,
               "upstream_failed": 503, "internal": 500}

BLOCKED = "这个话题暂不支持。"


class ApiError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class RateLimiter:
    """匿名访客每 IP 每天 5 次、每分钟 1 次新分析（只在真正入队时计数）。"""

    def __init__(self, per_day: int = PER_IP_DAY, per_minute: int = PER_IP_MINUTE):
        self.per_day, self.per_minute = per_day, per_minute
        self.hits: dict[str, deque] = defaultdict(deque)

    def check(self, ip: str, now: float | None = None) -> str | None:
        now = time.time() if now is None else now
        q = self.hits[ip]
        while q and now - q[0] > 86400:
            q.popleft()
        if len(q) >= self.per_day:
            return "今天的分析次数用完了，明天再来，或者先看看已经画好的议题。"
        if q and now - q[-1] < 60 / self.per_minute:
            return "提交得太快了，等一分钟再试。"
        return None

    def record(self, ip: str, now: float | None = None) -> None:
        self.hits[ip].append(time.time() if now is None else now)


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = Services.create(load_settings())
    orch = Orchestrator(services)
    orch.recover()
    app.state.services = services
    app.state.orch = orch
    app.state.limiter = RateLimiter()
    app.state.quick = QuickRunner(services)
    app.state.quick_limiter = RateLimiter(QUICK_PER_DAY, QUICK_PER_MINUTE)
    app.state.ask_limiter = RateLimiter(ASK_PER_DAY, ASK_PER_MINUTE)
    bg = None
    hours = (os.environ.get("PARALLAX_HOT_HOURS") or os.environ.get("CHENGLING_HOT_HOURS") or "").strip()  # 例如 "8,20"：北京时间这些整点预计算热榜
    if hours:
        bg = asyncio.create_task(hotmod.daily_loop(orch, tuple(int(h) for h in hours.split(",") if h.strip())))
    try:
        yield
    finally:
        if bg:
            bg.cancel()
        await orch.aclose()
        await services.aclose()


app = FastAPI(title="Parallax", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def ok(data) -> dict:
    return {"ok": True, "data": data}


@app.exception_handler(ApiError)
async def api_error(_: Request, e: ApiError):
    return JSONResponse(status_code=STATUS_CODE.get(e.code, 400),
                        content={"ok": False, "error": {"code": e.code, "message": e.message}})


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/api/status")
async def status(request: Request):
    s: Services = request.app.state.services
    try:
        return ok(await s.status())
    except Exception:  # noqa: BLE001 — 状态接口不能因为上游失败而报 500
        return JSONResponse(status_code=200, content=ok({"accepting": False, "error": "status_unavailable"}))


@app.post("/api/topics")
async def create_topic(request: Request):
    app_ = request.app
    s: Services = app_.state.services
    orch: Orchestrator = app_.state.orch
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    question = " ".join(str((body or {}).get("question") or "").split())
    if not QUESTION_MIN <= len(question) <= QUESTION_MAX:
        raise ApiError("bad_request", f"问题长度要在 {QUESTION_MIN} 到 {QUESTION_MAX} 个字之间。")
    if keyword_hit(question):
        raise ApiError("bad_request", BLOCKED)
    reuse = orch.find_reusable(question)
    if reuse:
        return ok(reuse)
    ip = request.client.host if request.client else "unknown"
    limited = app_.state.limiter.check(ip)
    if limited:
        raise ApiError("rate_limited", limited)
    st = await s.status()
    if not st.get("accepting"):
        raise ApiError("quota_exhausted", "今天的分析额度用完了，先看看这些已经画好的。")
    app_.state.limiter.record(ip)
    async def precheck():
        # 模型审核要几秒（判官 451 时还要换一个），放进后台任务，提交接口立刻返回
        return None if (await sensitive_check(question, s.judges)).allowed else BLOCKED

    lens = (body or {}).get("lens")
    lens = lens if lens in LENSES else None
    return ok(orch.submit(question, source="user", precheck=precheck, lens=lens))


@app.post("/api/quick")
async def quick(request: Request):
    """快答（规格 07、01 §6）：直接返回 SSE。同一问题 24 小时内重放已存结果，不计次数。"""
    app_ = request.app
    runner: QuickRunner = app_.state.quick
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    question = " ".join(str((body or {}).get("question") or "").split())
    if not QUESTION_MIN <= len(question) <= QUICK_MAX:
        raise ApiError("bad_request", f"问题长度要在 {QUESTION_MIN} 到 {QUICK_MAX} 个字之间。")
    if keyword_hit(question):
        raise ApiError("bad_request", BLOCKED)
    if not runner.find_cached(question):
        ip = request.client.host if request.client else "unknown"
        limited = app_.state.quick_limiter.check(ip)
        if limited:
            raise ApiError("rate_limited", limited.replace("分析", "快答"))
        app_.state.quick_limiter.record(ip)

    async def gen():
        seq = 0
        async for kind, data in runner.run(question):
            seq += 1
            yield f"id: {seq}\nevent: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/quick/{qid}")
async def quick_get(qid: str, request: Request):
    saved = request.app.state.quick.load(qid)
    if not saved:
        raise ApiError("not_found", "没有找到这次快答。")
    return ok(saved)


def _topic_row(orch: Orchestrator, topic_id: str):
    row = orch.db.one("SELECT id, question, status, source, created_at, result_json, error FROM topics WHERE id=?",
                      (topic_id,))
    if not row:
        raise ApiError("not_found", "没有找到这个议题。")
    return row


@app.get("/api/topics/{topic_id}")
async def get_topic(topic_id: str, request: Request):
    row = _topic_row(request.app.state.orch, topic_id)
    if row["status"] == "done" and row["result_json"]:
        return ok(json.loads(row["result_json"]))
    if row["status"] == "running" and row["result_json"]:
        # 主图草稿（partial 之后）：阵营名、分歧论证还没补上
        return ok({**json.loads(row["result_json"]), "status": "running", "partial": True})
    data = {"id": row["id"], "question": row["question"], "status": row["status"]}
    if row["error"]:
        try:
            data["error"] = json.loads(row["error"])
        except json.JSONDecodeError:
            data["error"] = {"code": "internal", "message": row["error"]}
    return ok(data)


@app.get("/api/topics/{topic_id}/stream")
async def stream_topic(topic_id: str, request: Request, cursor: int = 0):
    orch: Orchestrator = request.app.state.orch
    _topic_row(orch, topic_id)
    last = request.headers.get("last-event-id")
    if last and last.isdigit():
        cursor = max(cursor, int(last))

    async def gen():
        async for ev in orch.stream(topic_id, cursor):
            if await request.is_disconnected():
                return
            if ev is None:
                yield ": keepalive\n\n"
                continue
            yield f"id: {ev['seq']}\nevent: {ev['type']}\ndata: {json.dumps(ev['data'], ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/topics/{topic_id}/answers")
async def topic_answers(topic_id: str, request: Request, proposition: str | None = None, stance: str | None = None,
                        offset: int = 0):
    orch: Orchestrator = request.app.state.orch
    row = _topic_row(orch, topic_id)
    if not row["result_json"]:
        raise ApiError("not_found", "这个议题还没有分析完。")
    answers = json.loads(row["result_json"])["answers"]
    if stance and stance not in ("support", "oppose"):
        raise ApiError("bad_request", "stance 只能是 support 或 oppose。")
    conf = {}
    if proposition:
        want = {"support": 1, "oppose": -1}.get(stance or "")
        answers = [a for a in answers if proposition in a.get("stances", {})
                   and (want is None or a["stances"][proposition] == want)]
        for r in orch.db.query("SELECT content_id, label, confidence FROM stances WHERE topic_id=? AND proposition_id=?",
                               (topic_id, proposition)):
            conf[r["content_id"]] = (r["label"], r["confidence"])
        answers.sort(key=lambda a: (-(conf.get(a["id"], ("", 0))[1] or 0), -a.get("authority", 0), -a.get("votes", 0)))
    offset = max(0, offset)
    items = []
    for a in answers[offset: offset + PAGE]:
        item = {k: v for k, v in a.items() if k != "stances"}
        if proposition:
            item["stance"], item["confidence"] = conf.get(a["id"], (None, None))
        items.append(item)
    return ok({"items": items, "total": len(answers)})


@app.post("/api/topics/{topic_id}/ask")
async def ask_topic(topic_id: str, request: Request):
    """追问（02 §I）：直接返回 SSE，只依据该议题的结果作答。每 IP 每天 40 次、每 10 秒 1 次。"""
    app_ = request.app
    row = _topic_row(app_.state.orch, topic_id)
    if row["status"] != "done" or not row["result_json"]:
        raise ApiError("not_found", "这个议题还没有分析完。")
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    message = " ".join(str((body or {}).get("message") or "").split())
    if not QUESTION_MIN <= len(message) <= followup.MESSAGE_MAX:
        raise ApiError("bad_request", f"追问长度要在 {QUESTION_MIN} 到 {followup.MESSAGE_MAX} 个字之间。")
    if keyword_hit(message):
        raise ApiError("bad_request", BLOCKED)
    if not app_.state.services.llm:
        raise ApiError("upstream_failed", "模型暂时不可用，稍后再试。")
    ip = request.client.host if request.client else "unknown"
    limited = app_.state.ask_limiter.check(ip)
    if limited:
        raise ApiError("rate_limited", limited.replace("分析", "追问"))
    app_.state.ask_limiter.record(ip)
    result = json.loads(row["result_json"])

    async def gen():
        seq = 0
        async for kind, data in followup.ask(app_.state.services, topic_id, result, message, body.get("history")):
            seq += 1
            yield f"id: {seq}\nevent: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/hot")
async def hot(request: Request):
    return ok(hotmod.hot_topics(request.app.state.orch))


@app.get("/api/curated")
async def curated(request: Request):
    orch: Orchestrator = request.app.state.orch
    items = []
    for r in orch.db.query("SELECT id, question, result_json FROM topics WHERE source='curated' AND status='done'"
                           " ORDER BY created_at DESC"):
        result = json.loads(r["result_json"])
        preds = (result.get("timeline") or {}).get("predictions") or []
        # 卡片上露出一条翻牌结果：优先已有定论的
        head = next((p for p in preds if p.get("verdict") in ("came_true", "failed", "partly")), None)
        items.append({"topic_id": r["id"], "question": r["question"], "summary": result.get("summary"),
                      "route": result.get("route"), "thumbnail": "", "has_timeline": bool(preds),
                      "headline": {k: head.get(k) for k in ("made_in", "claim", "verdict", "backers")} if head else None})
    return ok({"items": items})


DIST = REPO_DIR / "frontend" / "dist"
if (DIST / "index.html").is_file():
    from fastapi.responses import FileResponse

    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        """前端是单页应用：/t/{id} 等路由都返回 index.html；dist 里真实存在的文件照常返回。"""
        if path.startswith("api/"):
            raise ApiError("not_found", "没有这个接口。")
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
else:
    @app.get("/", response_class=HTMLResponse)
    async def index():
        return PLACEHOLDER
