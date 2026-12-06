"""账户、登录、分级额度与激活码（01 §7）。主站用假对象，不打真实接口。"""
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.accounts import TIERS, Accounts, InviteError, normalize_code, safe_next, tier_of
from app.clients.copylee import CopyleeSSO, SSOError
from app.main import RateLimiter, app


class FakeSSO:
    def __init__(self):
        self.exchanged = []
        self.merged_from = None
        self.linked = []
        self.user = {"id": "u-zhihu", "name": "知乎答主", "avatar": "https://picx.zhimg.com/a.jpg", "zhihu": True}

    def authorize_url(self, state, challenge, provider="zhihu"):
        return f"https://copylee.test/api/parallax/authorize?state={state}&code_challenge={challenge}&provider={provider}"

    async def exchange(self, code, verifier):
        self.exchanged.append((code, verifier))
        if code == "bad":
            raise SSOError(400, "授权码已失效")
        return {"user": dict(self.user), "merged_from": self.merged_from}

    async def link(self, user_id, state, challenge):
        self.linked.append(user_id)
        return f"https://copylee.test/api/account/zhihu/start?link=t&s={state}"

    async def password(self, email, password, otp, ip):
        if password != "right-password":
            raise SSOError(401, "邮箱或密码错误")
        return {"id": "u-mail", "name": "邮箱用户", "avatar": "", "zhihu": False}


@pytest.fixture
def web(db, monkeypatch):
    monkeypatch.setenv("PARALLAX_PUBLIC_URL", "http://t")
    sso = FakeSSO()
    app.state.accounts = Accounts(db)
    app.state.sso = sso
    app.state.limiter = RateLimiter()
    app.state.quick_limiter = RateLimiter(30, 6)
    app.state.ask_limiter = RateLimiter(40, 6)
    c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
    return c, sso, app.state.accounts


async def zhihu_login(c, next_path="/t/t_1"):
    r = await c.get("/auth/login", params={"provider": "zhihu", "next": next_path})
    assert r.status_code == 302
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    return state, await c.get("/auth/callback", params={"state": state, "code": "good-code-" + "x" * 20})


def test_safe_next_and_code_format():
    assert safe_next("/t/x?y=1") == "/t/x?y=1"
    assert safe_next("//evil.com") == "/" and safe_next("https://evil.com") == "/" and safe_next(None) == "/"
    assert normalize_code("px-abcd-efgh") == "PX-ABCD-EFGH" == normalize_code("abcdefgh")
    assert normalize_code("PXAB-CDEF") == "PX-PXAB-CDEF" and normalize_code("abc") == ""


async def test_zhihu_login_sets_session_and_me(web):
    c, sso, _ = web
    _, r = await zhihu_login(c)
    assert r.status_code == 302 and r.headers["location"] == "/t/t_1"
    me = (await c.get("/api/me")).json()["data"]
    assert me["user"]["name"] == "知乎答主" and me["user"]["zhihu"] is True
    assert me["tier"] == "user" and me["limits"] == TIERS["user"]
    # 授权码和 PKCE 校验串一起交给主站
    assert len(sso.exchanged) == 1 and len(sso.exchanged[0][1]) >= 43
    await c.post("/api/auth/logout")
    assert (await c.get("/api/me")).json()["data"]["user"] is None


async def test_callback_needs_matching_browser_cookie(web):
    c, sso, _ = web
    r = await c.get("/auth/login", params={"next": "/"})
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    c.cookies.clear()
    r = await c.get("/auth/callback", params={"state": state, "code": "good"})
    assert "login_error" in r.headers["location"] and sso.exchanged == []


async def test_flow_is_single_use_and_errors_come_back(web):
    c, sso, _ = web
    state, first = await zhihu_login(c)
    replay = await c.get("/auth/callback", params={"state": state, "code": "good"})
    assert "login_error" in replay.headers["location"] and len(sso.exchanged) == 1
    r = await c.get("/auth/login", params={"next": "/q/1"})
    state = parse_qs(urlsplit(r.headers["location"]).query)["state"][0]
    r = await c.get("/auth/callback", params={"state": state, "error": "zhihu_failed", "message": "取消了授权"})
    loc = r.headers["location"]
    assert loc.startswith("/q/1?login_error=") and "%E5%8F%96%E6%B6%88" in loc


async def test_password_login(web):
    c, _, _ = web
    bad = await c.post("/api/auth/password", json={"email": "a@b.c", "password": "nope"})
    assert bad.status_code == 400 and bad.json()["error"]["message"] == "邮箱或密码错误"
    r = await c.post("/api/auth/password", json={"email": "a@b.c", "password": "right-password"})
    assert r.json()["data"]["user"]["name"] == "邮箱用户"
    assert (await c.get("/api/me")).json()["data"]["user"]["zhihu"] is False
    other = await c.post("/api/auth/logout", headers={"Origin": "https://evil.example"})
    assert other.status_code == 400


async def test_activation_via_api(web):
    c, _, acc = web
    code = acc.create_invite("评委", uses=1, days=30, valid_days=7)
    assert (await c.post("/api/activate", json={"code": code})).status_code == 401
    await zhihu_login(c)
    r = await c.post("/api/activate", json={"code": code.lower()})
    assert r.status_code == 200 and r.json()["data"]["note"] == "评委"
    me = (await c.get("/api/me")).json()["data"]
    assert me["tier"] == "privileged" and me["limits"] == TIERS["privileged"] and me["user"]["privileged"]
    again = await c.post("/api/activate", json={"code": code})
    assert "用过" in again.json()["error"]["message"]


def test_invite_rules(db):
    acc = Accounts(db)
    for uid in ("a", "b"):
        acc.upsert_user({"id": uid, "name": uid})
    code = acc.create_invite("队员", uses=1, days=10, valid_days=1)
    got = acc.redeem("a", code)
    assert got["privileged_until"] > time.time() + 9 * 86400
    with pytest.raises(InviteError, match="用完"):
        acc.redeem("b", code)
    # 特权叠加：从原到期时间往后延
    code2 = acc.create_invite("加时", uses=5, days=10, valid_days=1)
    assert acc.redeem("a", code2)["privileged_until"] >= got["privileged_until"] + 10 * 86400 - 1
    expired = acc.create_invite("过期", uses=5, days=1, valid_days=1)
    db.execute("UPDATE invites SET expires_at=1")
    with pytest.raises(InviteError, match="过期"):
        acc.redeem("b", expired)
    with pytest.raises(InviteError, match="没有"):
        acc.redeem("b", "PX-AAAA-AAAA")
    assert tier_of(acc.get_user("a")) == "privileged" and tier_of(acc.get_user("b")) == "user"
    acc.grant("b", 0)
    assert tier_of(None) == "guest"


async def test_quota_by_tier(web, db):
    c, _, acc = web
    app.state.limiter = RateLimiter(per_day=5, per_minute=10**9)
    limiter = app.state.limiter
    for _ in range(TIERS["guest"]["deep"]):
        limiter.record("127.0.0.1")
    # 访客用完会提示登录
    from app.main import take_quota
    req = type("R", (), {"app": app, "cookies": {}, "client": type("C", (), {"host": "127.0.0.1"})()})()
    from app.main import ApiError
    with pytest.raises(ApiError) as e:
        take_quota(req, "deep", limiter, "分析")
    assert "登录后" in e.value.message
    # 登录用户按账户计，上限 10
    acc.upsert_user({"id": "u1", "name": "x"})
    token = acc.create_session("u1")
    req.cookies = {"parallax_session": token}
    for _ in range(TIERS["user"]["deep"]):
        take_quota(req, "deep", limiter, "分析")
    with pytest.raises(ApiError) as e:
        take_quota(req, "deep", limiter, "分析")
    assert "登录后" not in e.value.message


async def test_sso_client_maps_errors(db):
    def handler(request: httpx.Request):
        assert request.headers["x-parallax-client-secret"] == "s" * 32
        if request.url.path.endswith("/exchange"):
            return httpx.Response(200, json={"user": {"id": "u", "name": "n"}})
        return httpx.Response(429, json={"detail": "登录失败次数过多，请 15 分钟后再试"})

    sso = CopyleeSSO("https://copylee.test", "s" * 32, db, transport=httpx.MockTransport(handler))
    assert (await sso.exchange("c" * 20, "v" * 43))["user"]["id"] == "u"
    with pytest.raises(SSOError) as e:
        await sso.password("a@b.c", "p", "", "1.1.1.1")
    assert e.value.status == 429 and "15 分钟" in e.value.message
    assert db.one("SELECT COUNT(*) n FROM call_log WHERE service='copylee'")["n"] == 2
    await sso.aclose()


async def test_link_zhihu_merges_old_account(web):
    c, sso, accts = web
    # 先用知乎登录过一次（自动建的账户），兑换过激活码
    await zhihu_login(c)
    code = accts.create_invite("评委", 5, 30, 14)
    assert (await c.post("/api/activate", json={"code": code})).status_code == 200
    await c.post("/api/auth/logout")
    # 用邮箱登录原账户，再绑定知乎
    r = await c.post("/api/auth/password", json={"email": "a@b.c", "password": "right-password"})
    assert r.json()["data"]["user"]["id"] == "u-mail"
    r = await c.get("/auth/link", params={"next": "/about"})
    assert r.status_code == 302 and r.headers["location"].startswith("https://copylee.test/") and sso.linked == ["u-mail"]
    state = parse_qs(urlsplit(r.headers["location"]).query)["s"][0]
    sso.user = {"id": "u-mail", "name": "邮箱用户", "avatar": "", "zhihu": True}
    sso.merged_from = "u-zhihu"
    r = await c.get("/auth/callback", params={"state": state, "code": "good-code-" + "y" * 20})
    assert r.headers["location"] == "/about"
    me = (await c.get("/api/me")).json()["data"]
    assert me["user"]["id"] == "u-mail" and me["user"]["zhihu"] is True and me["tier"] == "privileged"
    assert accts.get_user("u-zhihu") is None
    # 激活记录跟过来了：同一个码不能再用
    assert (await c.post("/api/activate", json={"code": code})).json()["error"]["message"] == "你已经用过这个激活码了。"


async def test_link_needs_login(web):
    c, sso, _ = web
    r = await c.get("/auth/link")
    assert "login_error" in r.headers["location"] and sso.linked == []
