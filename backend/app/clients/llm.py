"""大模型客户端：OpenAI 兼容接口的供应商链。

- 主用 OpenCode Go（deepseek-v4.1-flash），备用 DeepSeek 官方（deepseek-flash）。
- 遇到 401/402/403/408/429/5xx、超时、连接失败或空正文，切到下一个供应商。鉴权与欠费类错误会让该供应商冷却 10 分钟。
- OpenCode 必须带 x-opencode-session 与自定义 User-Agent。
- 默认关闭思考（"thinking": {"type": "disabled"}），否则思考会吃光输出额度。两个供应商都接受这个写法（实测）。
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass
from typing import Any

import httpx

from ..config import Provider, Settings
from ..db import Database

FALLBACK_STATUS = {401, 402, 403, 404, 408, 409, 429, 500, 502, 503, 504, 529}
COOLDOWN_STATUS = {401, 402, 403}
# 限流：短暂冷却，期间直接走下一个供应商，不必每次先撞一次 429
RATE_LIMIT_COOLDOWN = 120


class LLMError(Exception):
    pass


@dataclass
class LLMResult:
    text: str
    provider: str
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    cached: bool = False


def extract_json(text: str) -> Any | None:
    """取出回复里最外层的 JSON 数组或对象。容忍代码块围栏与前后多余文字。"""
    if not text:
        return None
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        return json.loads(text)
    except ValueError:
        pass
    starts = [i for i in (text.find("["), text.find("{")) if i >= 0]
    if not starts:
        return None
    start = min(starts)
    closer = "]" if text[start] == "[" else "}"
    end = text.rfind(closer)
    if end <= start:
        return None
    try:
        return json.loads(text[start:end + 1])
    except ValueError:
        return None


class LLMClient:
    def __init__(self, settings: Settings, db: Database, *, transport: httpx.AsyncBaseTransport | None = None):
        if not settings.providers:
            raise ValueError("no LLM provider configured")
        self.settings = settings
        self.db = db
        self.providers = list(settings.providers)
        self._clients: dict[str, httpx.AsyncClient] = {}
        for p in self.providers:
            kwargs: dict[str, Any] = {"timeout": 60, "transport": transport}
            if p.proxy and transport is None:
                kwargs["proxy"] = p.proxy
            self._clients[p.name] = httpx.AsyncClient(**kwargs)
        self._cooldown: dict[str, float] = {}
        self._sem = asyncio.Semaphore(settings.llm_concurrency)
        self.default_session = str(uuid.uuid4())

    async def aclose(self) -> None:
        for c in self._clients.values():
            await c.aclose()

    def active_provider(self) -> str | None:
        now = time.monotonic()
        for p in self.providers:
            if self._cooldown.get(p.name, 0) <= now:
                return p.name
        return None

    def _body(self, p: Provider, messages: list[dict], max_tokens: int, temperature: float, thinking: bool) -> dict:
        body = {"model": p.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        if not thinking:
            body["thinking"] = {"type": "disabled"}
        return body

    def _headers(self, p: Provider, session: str) -> dict[str, str]:
        h = {"Authorization": "Bearer " + p.api_key, "Content-Type": "application/json",
             "User-Agent": self.settings.user_agent}
        if p.session_header:
            h[p.session_header] = session
        return h

    async def chat(self, messages: list[dict] | str, *, purpose: str, max_tokens: int = 1500,
                   temperature: float = 0.2, thinking: bool = False, timeout: float = 60,
                   session: str | None = None, topic_id: str | None = None, cache: bool = True) -> LLMResult:
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        ck = None
        if cache and not thinking:
            ck = "llm|" + hashlib.sha256(json.dumps(
                [messages, max_tokens, temperature, purpose], ensure_ascii=False, sort_keys=True).encode()).hexdigest()
            hit = self.db.cache_get(ck)
            if hit is not None:
                return LLMResult(**hit, cached=True)
        errors: list[str] = []
        async with self._sem:
            for p in self.providers:
                if self._cooldown.get(p.name, 0) > time.monotonic():
                    errors.append(f"{p.name}: cooling down")
                    continue
                t0 = time.monotonic()
                status = "ok"
                try:
                    resp = await self._clients[p.name].post(
                        p.base_url.rstrip("/") + "/chat/completions",
                        json=self._body(p, messages, max_tokens, temperature, thinking),
                        headers=self._headers(p, session or self.default_session), timeout=timeout)
                    latency = int((time.monotonic() - t0) * 1000)
                    if resp.status_code != 200:
                        status = f"HTTP{resp.status_code}"
                        if resp.status_code in COOLDOWN_STATUS:
                            self._cooldown[p.name] = time.monotonic() + 600
                        elif resp.status_code == 429:
                            self._cooldown[p.name] = time.monotonic() + RATE_LIMIT_COOLDOWN
                        self.db.log_call(service="llm", purpose=purpose, model=f"{p.name}/{p.model}", ok=False,
                                         status=status, latency_ms=latency, topic_id=topic_id)
                        errors.append(f"{p.name}: {status} {resp.text[:120]}")
                        if resp.status_code in FALLBACK_STATUS:
                            continue
                        raise LLMError("; ".join(errors))
                    data = resp.json()
                    choice = (data.get("choices") or [{}])[0]
                    text = ((choice.get("message") or {}).get("content") or "").strip()
                    usage = data.get("usage") or {}
                    if not text:
                        status = f"empty({choice.get('finish_reason')})"
                        self.db.log_call(service="llm", purpose=purpose, model=f"{p.name}/{p.model}", ok=False,
                                         status=status, latency_ms=latency, topic_id=topic_id)
                        errors.append(f"{p.name}: {status}")
                        continue
                    result = LLMResult(text=text, provider=p.name, model=p.model,
                                       tokens_in=int(usage.get("prompt_tokens", 0)),
                                       tokens_out=int(usage.get("completion_tokens", 0)), latency_ms=latency)
                    self.db.log_call(service="llm", purpose=purpose, model=f"{p.name}/{p.model}", ok=True,
                                     status=status, latency_ms=latency, tokens_in=result.tokens_in,
                                     tokens_out=result.tokens_out, topic_id=topic_id)
                    if ck:
                        self.db.cache_put(ck, {k: v for k, v in result.__dict__.items() if k != "cached"}, 86400)
                    return result
                except (httpx.TimeoutException, httpx.TransportError) as e:
                    latency = int((time.monotonic() - t0) * 1000)
                    self.db.log_call(service="llm", purpose=purpose, model=f"{p.name}/{p.model}", ok=False,
                                     status=type(e).__name__, latency_ms=latency, topic_id=topic_id)
                    errors.append(f"{p.name}: {type(e).__name__}")
                    continue
        raise LLMError("all providers failed: " + "; ".join(errors))

    async def chat_stream(self, messages: list[dict] | str, *, purpose: str, max_tokens: int = 1500,
                          temperature: float = 0.3, first_token_timeout: float = 15, total_timeout: float = 90,
                          session: str | None = None, topic_id: str | None = None):
        """流式对话，逐段产出正文文本。首个片段到达之前失败可以切下一个供应商；之后出错就抛 LLMError。"""
        if isinstance(messages, str):
            messages = [{"role": "user", "content": messages}]
        errors: list[str] = []
        for p in self.providers:
            if self._cooldown.get(p.name, 0) > time.monotonic():
                errors.append(f"{p.name}: cooling down")
                continue
            body = {**self._body(p, messages, max_tokens, temperature, False), "stream": True}
            t0 = time.monotonic()
            started, n_out, status = False, 0, "ok"
            try:
                async with self._sem:
                    req = self._clients[p.name].build_request(
                        "POST", p.base_url.rstrip("/") + "/chat/completions", json=body,
                        headers=self._headers(p, session or self.default_session),
                        timeout=httpx.Timeout(total_timeout, connect=10, read=first_token_timeout))
                    resp = await self._clients[p.name].send(req, stream=True)
                    try:
                        if resp.status_code != 200:
                            status = f"HTTP{resp.status_code}"
                            await resp.aread()
                            if resp.status_code in COOLDOWN_STATUS:
                                self._cooldown[p.name] = time.monotonic() + 600
                            elif resp.status_code == 429:
                                self._cooldown[p.name] = time.monotonic() + RATE_LIMIT_COOLDOWN
                            errors.append(f"{p.name}: {status}")
                            if resp.status_code in FALLBACK_STATUS:
                                continue
                            raise LLMError("; ".join(errors))
                        async for line in resp.aiter_lines():
                            if time.monotonic() - t0 > total_timeout:
                                raise LLMError(f"{p.name}: stream exceeded {total_timeout}s")
                            if not line.startswith("data:"):
                                continue
                            payload = line[5:].strip()
                            if payload == "[DONE]":
                                break
                            try:
                                chunk = json.loads(payload)
                            except ValueError:
                                continue
                            choice = (chunk.get("choices") or [{}])[0]
                            piece = ((choice.get("delta") or {}).get("content")) or ""
                            if piece:
                                started = True
                                n_out += len(piece)
                                yield piece
                    finally:
                        await resp.aclose()
                if not started:
                    status = "empty"
                    errors.append(f"{p.name}: empty")
                    continue
                return
            except (httpx.TimeoutException, httpx.TransportError) as e:
                status = type(e).__name__
                errors.append(f"{p.name}: {status}")
                if started:
                    raise LLMError("; ".join(errors)) from e
                continue
            finally:
                self.db.log_call(service="llm", purpose=purpose, model=f"{p.name}/{p.model}",
                                 ok=status == "ok" and started, status=status,
                                 latency_ms=int((time.monotonic() - t0) * 1000), tokens_out=n_out // 2,
                                 topic_id=topic_id)
        raise LLMError("all providers failed: " + "; ".join(errors))

    async def chat_json(self, messages: list[dict] | str, *, purpose: str, retries: int = 1, **kw) -> Any:
        """要求输出 JSON 的调用：解析失败重试（重试时不走缓存）。"""
        for attempt in range(retries + 1):
            res = await self.chat(messages, purpose=purpose, cache=(attempt == 0), **kw)
            parsed = extract_json(res.text)
            if parsed is not None:
                return parsed
        raise LLMError(f"{purpose}: model output is not valid JSON")
