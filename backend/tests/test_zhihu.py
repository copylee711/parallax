import httpx
import pytest

from app.clients.zhihu import QuotaExhausted, ZhihuClient, cache_key
from app.config import key_id


def item(cid, ctype="Answer"):
    return {"ContentID": cid, "ContentType": ctype, "ContentText": f"text {cid}", "Title": "t", "Url": "u"}


class Upstream:
    """按顺序返回预设响应的假知乎接口。"""

    def __init__(self, script):
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request):
        self.requests.append(request)
        path = request.url.path
        if path.endswith("/quota"):
            remaining = self.quota.get(request.headers["authorization"].split()[-1], 100)
            return httpx.Response(200, json={"Code": 0, "Data": [
                {"APIID": "zhihu_search", "TotalQuota": 5000, "TotalUsed": 0, "RemainingQuota": remaining}]})
        return self.script.pop(0)

    quota: dict = {}


def ok(items):
    return httpx.Response(200, json={"Code": 0, "Message": "success", "Data": {"Items": items, "HasMore": False}})


def client(settings, db, upstream, fake_sleep):
    return ZhihuClient(settings, db, transport=httpx.MockTransport(upstream), sleep=fake_sleep)


async def test_search_headers_params_and_cache(settings, db, fake_sleep):
    up = Upstream([ok([item("1"), item("2")])])
    c = client(settings, db, up, fake_sleep)
    items = await c.search("考研", sort_by="CreateTime:none:(1,2)")
    assert [i["ContentID"] for i in items] == ["1", "2"]
    req = up.requests[0]
    assert req.headers["authorization"].startswith("Bearer secret-")
    assert req.headers["x-request-timestamp"].isdigit()
    assert req.url.params["Query"] == "考研" and req.url.params["SortBy"] == "CreateTime:none:(1,2)"
    again, cached = await c.search_meta("考研", sort_by="CreateTime:none:(1,2)")
    assert cached and again == items and len(up.requests) == 1
    await c.aclose()


async def test_empty_result_is_retried_once(settings, db, fake_sleep):
    up = Upstream([ok([]), ok([item("9")])])
    c = client(settings, db, up, fake_sleep)
    items = await c.search("x")
    assert [i["ContentID"] for i in items] == ["9"]
    assert 2.0 in fake_sleep.calls
    await c.aclose()


async def test_keys_rotate_and_count_quota(settings, db, fake_sleep):
    up = Upstream([ok([item(str(i))]) for i in range(4)])
    c = client(settings, db, up, fake_sleep)
    for i in range(4):
        await c.search(f"q{i}")
    used = [db.quota_used(key_id(s), "zhihu_search") for s in settings.zhihu_secrets]
    assert used == [2, 2]
    await c.aclose()


async def test_requests_on_same_key_are_spaced(settings, db, fake_sleep):
    one_key = settings.__class__(**{**settings.__dict__, "zhihu_secrets": ("only",)})
    up = Upstream([ok([item("1")]), ok([item("2")])])
    clock = iter([0.0, 0.0, 0.1, 0.1]).__next__  # 第二个请求距上次 0.1 秒
    c = ZhihuClient(one_key, db, transport=httpx.MockTransport(up), sleep=fake_sleep, clock=clock)
    await c.search("a")
    await c.search("b")
    assert fake_sleep.calls == [pytest.approx(0.5)]  # 首个请求不等；第二个补足 0.6 秒间隔
    await c.aclose()


async def test_quota_exhausted_switches_key_then_raises(settings, db, fake_sleep):
    limited = httpx.Response(200, json={"Code": 30001, "Message": "limit"})
    up = Upstream([limited, ok([item("1")]), httpx.Response(200, json={"Code": 30001, "Message": "limit"})])
    Upstream.quota = {"secret-a": 0, "secret-b": 0}
    c = client(settings, db, up, fake_sleep)
    try:
        # 第一个密钥额度为 0 → 切到第二个密钥成功
        items = await c.search("a")
        assert [i["ContentID"] for i in items] == ["1"]
        # 第二个密钥也耗尽 → 抛出额度耗尽
        with pytest.raises(QuotaExhausted):
            await c.search("b")
    finally:
        Upstream.quota = {}
        await c.aclose()


async def test_rate_limit_backs_off_when_quota_remains(settings, db, fake_sleep):
    up = Upstream([httpx.Response(200, json={"Code": 30001, "Message": "limit"}), ok([item("1")])])
    c = client(settings, db, up, fake_sleep)
    items = await c.search("a")
    assert items and 2.0 in fake_sleep.calls
    await c.aclose()


def test_cache_key_is_order_independent():
    assert cache_key("s", {"a": 1, "b": 2}) == cache_key("s", {"b": 2, "a": 1})
    assert cache_key("s", {"a": 1}) != cache_key("t", {"a": 1})


async def test_zhida_posts_chat_completion_and_counts_quota(settings, db, fake_sleep):
    up = Upstream([httpx.Response(429, json={"error": {"code": "rate_limit", "message": "x"}}),
                   httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": " 直答的回答 "}}]})])
    c = client(settings, db, up, fake_sleep)
    assert await c.zhida("咖啡伤胃吗") == "直答的回答"
    req = up.requests[-1]
    assert req.method == "POST" and req.url.path == "/v1/chat/completions"
    import json as _json
    body = _json.loads(req.content)
    assert body["model"] == "zhida-fast-1p5" and body["messages"] == [{"role": "user", "content": "咖啡伤胃吗"}]
    # 第一个密钥 429 后当天停用，换第二个；只有成功的那次计数
    assert up.requests[0].headers["authorization"] != req.headers["authorization"]
    assert c.zhida_used_today() == 1


async def test_zhida_daily_cap(settings, db, fake_sleep, monkeypatch):
    import app.clients.zhihu as z
    monkeypatch.setattr(z, "ZHIDA_DAILY_CAP", 0)
    c = client(settings, db, Upstream([]), fake_sleep)
    with pytest.raises(QuotaExhausted):
        await c.zhida("x")
