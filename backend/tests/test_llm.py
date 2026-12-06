import json

import httpx
import pytest

from app.clients.llm import LLMClient, LLMError, extract_json


def reply(text, finish="stop"):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}, "finish_reason": finish}],
                                     "usage": {"prompt_tokens": 10, "completion_tokens": 3}})


def transport(routes, seen):
    def handler(request: httpx.Request):
        seen.append((request.url.host, json.loads(request.content), dict(request.headers)))
        r = routes[request.url.host]
        return r.pop(0) if isinstance(r, list) else r
    return httpx.MockTransport(handler)


async def test_primary_success_disables_thinking_and_sends_session(settings, db):
    seen = []
    c = LLMClient(settings, db, transport=transport({"oc.test": reply("你好")}, seen))
    res = await c.chat("hi", purpose="t", session="s-1")
    assert res.text == "你好" and res.provider == "opencode-go"
    host, body, headers = seen[0]
    assert body["thinking"] == {"type": "disabled"} and body["model"] == "m1"
    assert headers["x-opencode-session"] == "s-1" and headers["user-agent"].startswith("parallax/")
    await c.aclose()


async def test_falls_back_on_rate_limit_and_cools_down_on_payment(settings, db):
    seen = []
    c = LLMClient(settings, db, transport=transport({
        "oc.test": [httpx.Response(429, text="slow down"), httpx.Response(402, text="pay")],
        "ds.test": [reply("备用一"), reply("备用二"), reply("备用三")],
    }, seen))
    assert (await c.chat("a", purpose="t", cache=False)).provider == "deepseek"
    # 429 之后主供应商短暂冷却，第二次直接走备用
    assert c.active_provider() == "deepseek"
    assert (await c.chat("b", purpose="t", cache=False)).provider == "deepseek"
    assert [h for h, _, _ in seen].count("oc.test") == 1
    # 短冷却过去后再试主供应商；402 则长冷却，第三次直接走备用
    c._cooldown["opencode-go"] = 0
    assert (await c.chat("c", purpose="t", cache=False)).provider == "deepseek"
    assert [h for h, _, _ in seen].count("oc.test") == 2
    assert "x-opencode-session" not in seen[-1][2]
    assert c.active_provider() == "deepseek"
    await c.aclose()


async def test_empty_content_falls_back(settings, db):
    seen = []
    c = LLMClient(settings, db, transport=transport({
        "oc.test": reply("", finish="length"), "ds.test": reply("ok")}, seen))
    assert (await c.chat("x", purpose="t")).text == "ok"
    await c.aclose()


async def test_all_fail_raises(settings, db):
    c = LLMClient(settings, db, transport=transport({
        "oc.test": httpx.Response(500), "ds.test": httpx.Response(503)}, []))
    with pytest.raises(LLMError):
        await c.chat("x", purpose="t")
    await c.aclose()


async def test_cache_hit_skips_network(settings, db):
    seen = []
    c = LLMClient(settings, db, transport=transport({"oc.test": [reply("一次")]}, seen))
    await c.chat("same", purpose="t")
    res = await c.chat("same", purpose="t")
    assert res.cached and res.text == "一次" and len(seen) == 1
    await c.aclose()


async def test_chat_json_retries_without_cache(settings, db):
    seen = []
    c = LLMClient(settings, db, transport=transport({"oc.test": [reply("不是 JSON"), reply('["a","b"]')]}, seen))
    assert await c.chat_json("q", purpose="t") == ["a", "b"]
    await c.aclose()


@pytest.mark.parametrize("text,expected", [
    ('["a", "b"]', ["a", "b"]),
    ('```json\n{"x": 1}\n```', {"x": 1}),
    ('好的，结果如下：\n[{"claim": "c"}]\n以上。', [{"claim": "c"}]),
    ("没有 JSON", None),
    ("", None),
])
def test_extract_json(text, expected):
    assert extract_json(text) == expected
