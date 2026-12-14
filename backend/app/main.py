"""FastAPI 入口。接口契约见 docs/design/01-数据契约与接口.md §3–§4。"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from pathlib import Path
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import hot as hotmod
from .accounts import FLOW_COOKIE, FLOW_TTL, SESSION_COOKIE, SESSION_DAYS, TIERS, Accounts, InviteError, tier_of
from .accounts import safe_next
from .clients.copylee import CopyleeSSO, SSOError
from .clients.zhihu import ZHIDA_DAILY_CAP, QuotaExhausted, ZhihuError
from .config import REPO_DIR, load_settings
from .orchestrator import Orchestrator
from .pipeline import followup
from .pipeline import quiz as quizmod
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
STATUS_CODE = {"bad_request": 400, "unauthorized": 401, "not_found": 404, "rate_limited": 429, "quota_exhausted": 503,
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

    def used(self, key: str, now: float | None = None) -> int:
        now = time.time() if now is None else now
        q = self.hits[key]
        while q and now - q[0] > 86400:
            q.popleft()
        return len(q)

    def check(self, ip: str, now: float | None = None, per_day: int | None = None) -> str | None:
        """ip 是计数键：访客为 IP，登录用户为 u:账户 ID（01 §7.3）；per_day 按档位传入。"""
        now = time.time() if now is None else now
        q = self.hits[ip]
        while q and now - q[0] > 86400:
            q.popleft()
        if len(q) >= (per_day or self.per_day):
            return "今天的分析次数用完了，明天再来，或者先看看已经画好的议题。"
        if self.per_minute <= 1:
            if q and now - q[-1] < 60:
                wait = max(1, int(60 - (now - q[-1])))
                return "提交得太快了，等一分钟再试。" if wait >= 55 else f"提交得太快了，等 {wait} 秒再试。"
        else:
            recent = [t for t in q if now - t < 60]
            if len(recent) >= self.per_minute:
                wait = max(1, int(60 - (now - recent[0])))
                return f"提交得太快了，等 {wait} 秒再试。"
        return None

    def record(self, ip: str, now: float | None = None) -> None:
        self.hits[ip].append(time.time() if now is None else now)


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = Services.create(load_settings())
    orch = Orchestrator(services)
    deploying = Path(services.db.path).parent / ".deploying"
    if os.environ.get("PARALLAX_SKIP_RECOVER") != "1" and not deploying.exists():
        orch.recover()
    app.state.services = services
    app.state.orch = orch
    app.state.limiter = RateLimiter()
    app.state.quick = QuickRunner(services)
    app.state.quick_limiter = RateLimiter(QUICK_PER_DAY, QUICK_PER_MINUTE)
    app.state.ask_limiter = RateLimiter(ASK_PER_DAY, ASK_PER_MINUTE)
    app.state.accounts = Accounts(services.db)
    sso_secret = os.environ.get("PARALLAX_SSO_SECRET", "").strip()
    app.state.sso = CopyleeSSO(os.environ.get("PARALLAX_SSO_URL", "https://copylee.cn"), sso_secret,
                               services.db) if sso_secret else None
    bg = None
    hours = (os.environ.get("PARALLAX_HOT_HOURS") or os.environ.get("CHENGLING_HOT_HOURS") or "").strip()  # 例如 "8,20"：北京时间这些整点预计算热榜
    if hours:
        bg = asyncio.create_task(hotmod.daily_loop(orch, tuple(int(h) for h in hours.split(",") if h.strip())))
    try:
        yield
    finally:
        if bg:
            bg.cancel()
        if app.state.sso:
            await app.state.sso.aclose()
        await orch.aclose()
        await services.aclose()


app = FastAPI(title="Parallax", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def ok(data) -> dict:
    return {"ok": True, "data": data}


# ---------------------------------------------------------------- 账户与分级额度（01 §7）

LOGIN_HINT = "登录后每天可以多用一些。"


def current_user(request: Request) -> dict | None:
    accts: Accounts | None = getattr(request.app.state, "accounts", None)
    return accts.user_for(request.cookies.get(SESSION_COOKIE)) if accts else None


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def take_quota(request: Request, kind: str, limiter: RateLimiter, noun: str) -> None:
    """按身份计数：访客按 IP，登录用户按账户；超限时抛 rate_limited。"""
    user = current_user(request)
    tier = tier_of(user)
    key = f"u:{user['id']}" if user else client_ip(request)
    limited = limiter.check(key, per_day=TIERS[tier][kind])
    if limited:
        msg = limited.replace("分析", noun)
        if tier == "guest" and "用完" in msg:
            msg += LOGIN_HINT
        raise ApiError("rate_limited", msg)
    limiter.record(key)


def check_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin:
        return
    allowed = {os.environ.get("PARALLAX_PUBLIC_URL", "https://parallax.copylee.cn").rstrip("/"),
               "http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:5174", f"{request.url.scheme}://{request.url.netloc}"}
    if origin.rstrip("/") not in allowed:
        raise ApiError("bad_request", "请求来源不对。")


def secure_cookies() -> bool:
    return os.environ.get("PARALLAX_PUBLIC_URL", "https://parallax.copylee.cn").startswith("https://")


def set_session(response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, max_age=SESSION_DAYS * 86400, httponly=True,
                        secure=secure_cookies(), samesite="lax", path="/")


def with_error(path: str, message: str) -> str:
    from urllib.parse import quote
    return path + ("&" if "?" in path else "?") + "login_error=" + quote(message)


@app.exception_handler(ApiError)
async def api_error(_: Request, e: ApiError):
    return JSONResponse(status_code=STATUS_CODE.get(e.code, 400),
                        content={"ok": False, "error": {"code": e.code, "message": e.message}})


@app.get("/healthz")
async def healthz(request: Request):
    orch = getattr(request.app.state, "orch", None)
    return {"ok": True, "active": len(orch._tasks) if orch else 0}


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
    user = current_user(request)
    key = f"u:{user['id']}" if user else client_ip(request)
    limited = app_.state.limiter.check(key, per_day=TIERS[tier_of(user)]["deep"])
    if limited:
        raise ApiError("rate_limited", limited + (LOGIN_HINT if not user and "用完" in limited else ""))
    st = await s.status()
    if not st.get("accepting"):
        raise ApiError("quota_exhausted", "今天的分析额度用完了，先看看这些已经画好的。")
    app_.state.limiter.record(key)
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
        take_quota(request, "quick", app_.state.quick_limiter, "快答")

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


@app.post("/api/quick/{qid}/ask")
async def ask_quick(qid: str, request: Request):
    """快答追问（规格 07 §5、01 §3）：只依据这次快答的来源表作答，事件流同深研追问，计入追问额度。"""
    app_ = request.app
    saved = app_.state.quick.load(qid)
    if not saved:
        raise ApiError("not_found", "没有找到这次快答，或者它还没写完。")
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
    take_quota(request, "ask", app_.state.ask_limiter, "追问")

    async def gen():
        seq = 0
        async for kind, data in followup.ask_quick(app_.state.services, saved, message, body.get("history")):
            seq += 1
            yield f"id: {seq}\nevent: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/quick/{qid}/zhida")
async def quick_zhida(qid: str, request: Request):
    """对照直答（规格 07 §6）：知乎直答对同一问题的原样回答。结果存 30 天，再看不计次数。"""
    app_ = request.app
    saved = app_.state.quick.load(qid)
    if not saved:
        raise ApiError("not_found", "没有找到这次快答，或者它还没写完。")
    db = app_.state.orch.db
    ck = "zhida:" + qid
    cached = db.cache_get(ck)
    if cached:
        return ok({**cached, "cached": True})
    zhihu = app_.state.services.zhihu
    if not zhihu:
        raise ApiError("upstream_failed", "知乎直答暂时不可用。")
    if zhihu.zhida_used_today() >= ZHIDA_DAILY_CAP:
        raise ApiError("quota_exhausted", "今天的直答对照次数用完了，明天再来。")
    take_quota(request, "ask", app_.state.ask_limiter, "直答对照")
    try:
        content = await zhihu.zhida(saved["question"], topic_id=qid)
    except QuotaExhausted:
        raise ApiError("quota_exhausted", "今天的直答对照次数用完了，明天再来。")
    except ZhihuError:
        raise ApiError("upstream_failed", "知乎直答暂时没有响应，稍后再试。")
    data = {"content": content, "model": "zhida-fast-1p5"}
    db.cache_put(ck, data, 30 * 86400)
    return ok({**data, "cached": False})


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
    take_quota(request, "ask", app_.state.ask_limiter, "追问")
    result = json.loads(row["result_json"])

    async def gen():
        seq = 0
        async for kind, data in followup.ask(app_.state.services, topic_id, result, message, body.get("history")):
            seq += 1
            yield f"id: {seq}\nevent: {kind}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"

    return StreamingResponse(gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/topics/{topic_id}/quiz")
async def quiz_topic(topic_id: str, request: Request):
    """你站哪边（03 §6）：只用已算好的结果比对，不调模型。只记题目、作答和落点，不记账号与 IP。"""
    orch: Orchestrator = request.app.state.orch
    row = _topic_row(orch, topic_id)
    if row["status"] != "done" or not row["result_json"]:
        raise ApiError("not_found", "这个议题还没有分析完。")
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    result = json.loads(row["result_json"])
    known = {p["id"] for p in result.get("propositions") or []}
    picks = {k: v for k, v in quizmod.clean((body or {}).get("answers")).items() if k in known}
    if not quizmod.MIN_ITEMS <= len(picks) <= quizmod.MAX_ITEMS or all(v == "unsure" for v in picks.values()):
        raise ApiError("bad_request", "至少对两条说法作答，并且至少表一次态。")
    out = quizmod.score(result, picks)
    orch.db.execute("INSERT INTO quiz_results(topic_id, session, answers_json, camp, created_at) VALUES (?,?,?,?,?)",
                    (topic_id, None, json.dumps(picks, ensure_ascii=False), out["camp"], int(time.time())))
    return ok(out)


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


# ---------------------------------------------------------------- 登录（01 §7.1–7.2）

@app.get("/auth/login", include_in_schema=False)
async def auth_login(request: Request, provider: str = "zhihu", next: str = "/"):
    sso: CopyleeSSO | None = getattr(request.app.state, "sso", None)
    dest = safe_next(next)
    if not sso or provider != "zhihu":
        return RedirectResponse(with_error(dest, "登录暂时不可用。"), status_code=302)
    state, challenge = request.app.state.accounts.start_flow(dest)
    r = RedirectResponse(sso.authorize_url(state, challenge, provider), status_code=302,
                         headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    r.set_cookie(FLOW_COOKIE, state, max_age=FLOW_TTL, httponly=True, secure=secure_cookies(),
                 samesite="lax", path="/auth")
    return r


@app.get("/auth/link", include_in_schema=False)
async def auth_link(request: Request, next: str = "/"):
    """已登录的账户绑定知乎（01 §7.5）：取绑定票据后跳去知乎授权，回来走 /auth/callback。"""
    sso: CopyleeSSO | None = getattr(request.app.state, "sso", None)
    dest = safe_next(next)
    user = current_user(request)
    if not sso or not user:
        return RedirectResponse(with_error(dest, "请先登录再绑定知乎。" if sso else "登录暂时不可用。"), status_code=302)
    state, challenge = request.app.state.accounts.start_flow(dest)
    try:
        url = await sso.link(user["id"], state, challenge)
    except SSOError as e:
        return RedirectResponse(with_error(dest, e.message), status_code=302)
    r = RedirectResponse(url, status_code=302, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})
    r.set_cookie(FLOW_COOKIE, state, max_age=FLOW_TTL, httponly=True, secure=secure_cookies(),
                 samesite="lax", path="/auth")
    return r


SSO_ERRORS = {"login_required": "登录没有完成，请再试一次。", "zhihu_unavailable": "知乎登录暂时不可用。"}


@app.get("/auth/callback", include_in_schema=False)
async def auth_callback(request: Request, state: str = "", code: str = "", error: str = "", message: str = ""):
    accts: Accounts = request.app.state.accounts
    cookie_state = request.cookies.get(FLOW_COOKIE, "")
    flow = accts.finish_flow(state) if state and cookie_state == state else None
    if not flow:
        r = RedirectResponse(with_error("/", "登录已过期，请重新登录。"), status_code=302)
        r.delete_cookie(FLOW_COOKIE, path="/auth")
        return r
    dest = flow["next"]
    if error or not code:
        msg = message[:120] if error == "zhihu_failed" and message else SSO_ERRORS.get(error, "登录没有完成，请再试一次。")
        r = RedirectResponse(with_error(dest, msg), status_code=302)
    else:
        try:
            got = await getattr(request.app.state, "sso").exchange(code, flow["verifier"])
            user = accts.upsert_user(got["user"])
            if got.get("merged_from"):
                accts.merge(str(got["merged_from"]), user["id"])
        except SSOError as e:
            r = RedirectResponse(with_error(dest, e.message), status_code=302)
        else:
            r = RedirectResponse(dest, status_code=302, headers={"Cache-Control": "no-store"})
            set_session(r, accts.create_session(user["id"]))
    r.delete_cookie(FLOW_COOKIE, path="/auth")
    return r


@app.post("/api/auth/password")
async def auth_password(request: Request):
    check_origin(request)
    sso: CopyleeSSO | None = getattr(request.app.state, "sso", None)
    if not sso:
        raise ApiError("upstream_failed", "登录暂时不可用。")
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    email = str((body or {}).get("email") or "").strip()[:254]
    password = str((body or {}).get("password") or "")[:128]
    otp = str((body or {}).get("otp") or "").strip()[:80]
    if not email or not password:
        raise ApiError("bad_request", "请填写邮箱和密码。")
    try:
        info = await sso.password(email, password, otp, client_ip(request))
    except SSOError as e:
        raise ApiError("rate_limited" if e.status == 429 else
                       "upstream_failed" if e.status >= 500 else "bad_request", e.message)
    accts: Accounts = request.app.state.accounts
    user = accts.upsert_user(info)
    r = JSONResponse(ok({"user": Accounts.public(user)}))
    set_session(r, accts.create_session(user["id"]))
    return r


@app.post("/api/auth/logout")
async def auth_logout(request: Request):
    check_origin(request)
    request.app.state.accounts.logout(request.cookies.get(SESSION_COOKIE))
    r = JSONResponse(ok({}))
    r.delete_cookie(SESSION_COOKIE, path="/")
    return r


@app.get("/api/me")
async def me(request: Request):
    user = current_user(request)
    tier = tier_of(user)
    key = f"u:{user['id']}" if user else client_ip(request)
    st = request.app.state
    used = {"deep": st.limiter.used(key), "quick": st.quick_limiter.used(key), "ask": st.ask_limiter.used(key)}
    return JSONResponse(ok({"user": Accounts.public(user), "tier": tier, "limits": TIERS[tier], "used": used,
                            "login": bool(getattr(st, "sso", None))}),
                        headers={"Cache-Control": "no-store"})


@app.post("/api/activate")
async def activate(request: Request):
    check_origin(request)
    user = current_user(request)
    if not user:
        raise ApiError("unauthorized", "请先登录。")
    try:
        body = await request.json()
    except (ValueError, json.JSONDecodeError):
        raise ApiError("bad_request", "请求格式不对。")
    try:
        got = request.app.state.accounts.redeem(user["id"], str((body or {}).get("code") or ""))
    except InviteError as e:
        raise ApiError("bad_request", str(e))
    return ok(got)


DIST = REPO_DIR / "frontend" / "dist"
if (DIST / "index.html").is_file():
    from fastapi.responses import FileResponse

    if (DIST / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):
        """前端是单页应用：/t/{id} 等路由都返回 index.html；dist 里真实存在的文件照常返回。"""
        if path.startswith("api/") or path.startswith("auth/"):
            raise ApiError("not_found", "没有这个接口。")
        f = (DIST / path).resolve()
        if path and f.is_file() and DIST.resolve() in f.parents:
            return FileResponse(f)
        # 独立静态页（如 /pitch 决赛讲解页）：目录下有 index.html 就返回它
        if path and f.is_dir() and DIST.resolve() in f.parents and (f / "index.html").is_file():
            return FileResponse(f / "index.html", headers={"Cache-Control": "no-cache"})
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
else:
    @app.get("/", response_class=HTMLResponse)
    async def index():
        return PLACEHOLDER
