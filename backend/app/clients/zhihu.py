"""知乎开放平台客户端。

约束（均为实测）：
- 同一密钥并发请求会被静默限流：返回 Code=0 但 Items 为空。所以每个密钥一条顺序队列，请求间隔 ≥ 0.6 秒。
- Code=30001 可能是短时限流，也可能是当日额度耗尽；先查额度接口区分（额度接口不消耗额度）。
- 多个密钥（每个队员一个）轮转使用，分别计数。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any, Awaitable, Callable

import httpx

from ..config import Settings, key_id
from ..db import Database, beijing_day

API_SEARCH = "zhihu_search"
API_GLOBAL = "global_search"
API_HOT = "hot_list"
API_ZHIDA = "zhida_openai"
ZHIDA_DAILY_CAP = 150   # 全站每天新调用直答的上限（规格 07 §6）


class ZhihuError(Exception):
    def __init__(self, code: Any, message: str):
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class QuotaExhausted(ZhihuError):
    pass


@dataclass
class _Key:
    secret: str
    id: str
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    last: float = float("-inf")  # 首个请求不等待
    dead_day: dict[str, str] = field(default_factory=dict)  # api -> 北京日期，当天不再使用
    invalid: bool = False

    def usable(self, api: str) -> bool:
        return not self.invalid and self.dead_day.get(api) != beijing_day()


def cache_key(service: str, params: dict) -> str:
    return hashlib.sha256((service + "|" + json.dumps(params, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()


class ZhihuClient:
    def __init__(self, settings: Settings, db: Database, *, transport: httpx.AsyncBaseTransport | None = None,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
                 clock: Callable[[], float] = time.monotonic):
        if not settings.zhihu_secrets:
            raise ValueError("no ZHIHU_ACCESS_SECRET configured")
        self.settings = settings
        self.db = db
        self.keys = [_Key(s, key_id(s)) for s in settings.zhihu_secrets]
        self._sleep = sleep
        self._clock = clock
        self._http = httpx.AsyncClient(base_url=settings.zhihu_base, timeout=30, transport=transport,
                                       headers={"User-Agent": settings.user_agent})
        self._quota_cache: tuple[float, list[dict]] | None = None

    async def aclose(self) -> None:
        await self._http.aclose()

    # ------------------------------------------------------------------ 基础请求
    def _headers(self, key: _Key) -> dict[str, str]:
        return {"Authorization": "Bearer " + key.secret, "X-Request-Timestamp": str(int(time.time())),
                "Content-Type": "application/json"}

    async def _raw_get(self, key: _Key, path: str, params: dict) -> dict:
        """在该密钥的队列里发一个请求，保证间隔。"""
        async with key.lock:
            wait = self.settings.zhihu_interval - (self._clock() - key.last)
            if wait > 0:
                await self._sleep(wait)
            t0 = time.monotonic()
            try:
                resp = await self._http.get(path, params=params, headers=self._headers(key))
            finally:
                key.last = self._clock()
            latency = int((time.monotonic() - t0) * 1000)
        try:
            body = resp.json()
        except ValueError:
            body = {"Code": f"HTTP{resp.status_code}", "Message": resp.text[:200]}
        body.setdefault("_latency_ms", latency)
        if resp.status_code != 200 and "Code" not in body:
            body["Code"] = f"HTTP{resp.status_code}"
        return body

    def _pick(self, api: str, exclude: set[str]) -> _Key | None:
        candidates = [k for k in self.keys if k.usable(api) and k.id not in exclude]
        if not candidates:
            return None
        return min(candidates, key=lambda k: self.db.quota_used(k.id, api))

    async def _remaining(self, key: _Key, api: str) -> int | None:
        body = await self._raw_get(key, "/api/v1/quota", {"APIIDs": api})
        for item in (body.get("Data") or []):
            if item.get("APIID") == api:
                return int(item.get("RemainingQuota", 0))
        return None

    async def _call(self, api: str, path: str, params: dict, *, topic_id: str | None = None,
                    retry_empty: bool = False) -> dict:
        """按密钥轮转调用；处理限流、额度耗尽与空结果重试。返回 Data。"""
        tried: set[str] = set()
        backoffs = 0
        empty_retried = False
        while True:
            key = self._pick(api, tried)
            if key is None:
                raise QuotaExhausted(30001, "今日知乎接口额度已用完")
            body = await self._raw_get(key, path, params)
            code = body.get("Code")
            ok = code == 0
            self.db.log_call(service="zhihu", purpose=api, model=key.id, ok=ok, status=str(code),
                             latency_ms=int(body.get("_latency_ms", 0)), topic_id=topic_id)
            if ok:
                self.db.quota_add(key.id, api)
                data = body.get("Data") or {}
                items = data.get("Items") if isinstance(data, dict) else None
                if retry_empty and not items and not empty_retried and not data.get("EmptyReason"):
                    empty_retried = True
                    await self._sleep(2.0)
                    continue
                return data
            if code == 30001:
                remaining = await self._remaining(key, api)
                if remaining is not None and remaining <= 0:
                    key.dead_day[api] = beijing_day()
                    tried.add(key.id)
                    continue
                backoffs += 1
                if backoffs > 3:
                    raise ZhihuError(code, "知乎接口持续限流")
                await self._sleep(2.0 * backoffs)
                continue
            if code in (20001, "HTTP401", "HTTP403"):
                key.invalid = True
                tried.add(key.id)
                continue
            if code == 30002:
                key.dead_day[api] = beijing_day()
                tried.add(key.id)
                continue
            raise ZhihuError(code, str(body.get("Message", "")))

    # ------------------------------------------------------------------ 业务接口
    async def search(self, query: str, *, count: int = 10, sort_by: str | None = None, ttl: int = 86400,
                     topic_id: str | None = None) -> list[dict]:
        items, _ = await self.search_meta(query, count=count, sort_by=sort_by, ttl=ttl, topic_id=topic_id)
        return items

    async def search_meta(self, query: str, *, count: int = 10, sort_by: str | None = None, ttl: int = 86400,
                          topic_id: str | None = None) -> tuple[list[dict], bool]:
        """返回 (结果, 是否命中缓存)。命中缓存不消耗额度，也不计入检索预算。"""
        params: dict[str, Any] = {"Query": query, "Count": count}
        if sort_by:
            params["SortBy"] = sort_by
        ck = cache_key(API_SEARCH, params)
        cached = self.db.cache_get(ck)
        if cached is not None:
            self.db.log_call(service="zhihu", purpose=API_SEARCH, ok=True, status="cache", cache_hit=True,
                             topic_id=topic_id)
            return cached, True
        data = await self._call(API_SEARCH, "/api/v1/content/zhihu_search", params, topic_id=topic_id,
                                retry_empty=True)
        items = data.get("Items") or []
        self.db.cache_put(ck, items, ttl if items else min(ttl, 3600))
        return items, False

    async def global_search(self, query: str, *, count: int = 10, filter: str | None = None,
                            search_db: str | None = None, ttl: int = 86400,
                            topic_id: str | None = None) -> list[dict]:
        params: dict[str, Any] = {"Query": query, "Count": count}
        if filter:
            params["Filter"] = filter
        if search_db:
            params["SearchDB"] = search_db
        ck = cache_key(API_GLOBAL, params)
        cached = self.db.cache_get(ck)
        if cached is not None:
            return cached
        data = await self._call(API_GLOBAL, "/api/v1/content/global_search", params, topic_id=topic_id,
                                retry_empty=True)
        items = data.get("Items") or []
        self.db.cache_put(ck, items, ttl if items else min(ttl, 3600))
        return items

    def zhida_used_today(self) -> int:
        return sum(self.db.quota_used(k.id, API_ZHIDA) for k in self.keys)

    async def zhida(self, question: str, *, model: str = "zhida-fast-1p5", topic_id: str | None = None) -> str:
        """知乎直答（规格 07 §6 对照直答）：非流式，返回回答正文。不排进搜索队列，直答与搜索是两种额度。"""
        if self.zhida_used_today() >= ZHIDA_DAILY_CAP:
            raise QuotaExhausted(30001, "今天的直答对照次数用完了")
        tried: set[str] = set()
        while True:
            key = self._pick(API_ZHIDA, tried)
            if key is None:
                raise QuotaExhausted(30001, "今天的直答对照次数用完了")
            t0 = time.monotonic()
            try:
                resp = await self._http.post("/v1/chat/completions", headers=self._headers(key), timeout=90,
                                             json={"model": model, "stream": False,
                                                   "messages": [{"role": "user", "content": question}]})
                body = resp.json()
            except (httpx.HTTPError, ValueError) as e:
                self.db.log_call(service="zhihu", purpose=API_ZHIDA, model=key.id, ok=False, status="net",
                                 latency_ms=int((time.monotonic() - t0) * 1000), topic_id=topic_id)
                raise ZhihuError("net", f"直答请求失败：{type(e).__name__}") from e
            latency = int((time.monotonic() - t0) * 1000)
            err = body.get("error") if isinstance(body, dict) else None
            content = ""
            if not err and resp.status_code == 200:
                choices = body.get("choices") or []
                content = ((choices[0] if choices else {}).get("message") or {}).get("content") or ""
            ok = bool(content)
            self.db.log_call(service="zhihu", purpose=API_ZHIDA, model=key.id, ok=ok,
                             status=str(resp.status_code if not err else err.get("code")), latency_ms=latency,
                             topic_id=topic_id)
            if ok:
                self.db.quota_add(key.id, API_ZHIDA)
                return content.strip()
            if resp.status_code in (401, 403, 429) or (err and "quota" in str(err.get("code", ""))):
                key.dead_day[API_ZHIDA] = beijing_day()
                tried.add(key.id)
                continue
            raise ZhihuError(str(resp.status_code), str((err or {}).get("message") or "直答没有返回内容"))

    async def hot_list(self, limit: int = 30) -> list[dict]:
        params = {"Limit": limit}
        ck = cache_key(API_HOT, {**params, "day": beijing_day(), "hour": int(time.time() // 3600)})
        cached = self.db.cache_get(ck)
        if cached is not None:
            return cached
        data = await self._call(API_HOT, "/api/v1/content/hot_list", params)
        items = data.get("Items") or []
        self.db.cache_put(ck, items, 3600)
        return items

    async def quota(self, max_age: float = 300.0) -> list[dict]:
        """每个密钥的官方额度。查询本身不消耗额度；结果缓存 max_age 秒。"""
        now = time.monotonic()
        if self._quota_cache and now - self._quota_cache[0] < max_age:
            return self._quota_cache[1]
        out = []
        for k in self.keys:
            body = await self._raw_get(k, "/api/v1/quota", {})
            out.append({"key": k.id, "ok": body.get("Code") == 0, "items": body.get("Data") or []})
        self._quota_cache = (now, out)
        return out
