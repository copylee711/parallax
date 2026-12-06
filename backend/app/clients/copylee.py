"""主站 copylee.cn 的一方登录（规格 01 §7.1）。

账户在主站；Parallax 只用授权码换回账户信息、或替自己的登录框核验邮箱密码。
请求都带应用密钥 X-Parallax-Client-Secret；密码、授权码、令牌一律不写日志。
"""
from __future__ import annotations

import time
from urllib.parse import urlencode

import httpx

from ..db import Database


class SSOError(Exception):
    """status 是主站返回的 HTTP 状态；message 是能直接给用户看的中文。"""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


class CopyleeSSO:
    def __init__(self, base: str, secret: str, db: Database | None = None,
                 transport: httpx.AsyncBaseTransport | None = None):
        if len(secret) < 32:
            raise ValueError("PARALLAX_SSO_SECRET 至少 32 位")
        self.base, self.db = base.rstrip("/"), db
        self.http = httpx.AsyncClient(timeout=15, follow_redirects=False, transport=transport,
                                      headers={"X-Parallax-Client-Secret": secret,
                                               "User-Agent": "Parallax/1.0"})

    def authorize_url(self, state: str, challenge: str, provider: str = "zhihu") -> str:
        return self.base + "/api/parallax/authorize?" + urlencode(
            {"state": state, "code_challenge": challenge, "provider": provider})

    async def _post(self, path: str, purpose: str, body: dict, need: str = "user") -> dict:
        """返回主站响应的 JSON；need 是响应里必须有的字段。"""
        t0 = time.monotonic()
        status = "error"
        try:
            r = await self.http.post(self.base + path, json=body)
            status = str(r.status_code)
            if r.status_code == 200:
                data = r.json() or {}
                got = data.get(need)
                if not got or (need == "user" and (not isinstance(got, dict) or not got.get("id"))):
                    raise SSOError(502, "账户服务返回的数据不完整，请重试。")
                return data
            try:
                detail = r.json().get("detail")
            except ValueError:
                detail = None
            raise SSOError(r.status_code, detail if isinstance(detail, str) else "账户服务请求失败，请重试。")
        except httpx.HTTPError:
            raise SSOError(503, "账户服务暂时连不上，请稍后再试。") from None
        finally:
            if self.db:
                self.db.log_call(service="copylee", purpose=purpose, ok=status == "200", status=status,
                                 latency_ms=int((time.monotonic() - t0) * 1000))

    async def exchange(self, code: str, verifier: str) -> dict:
        """返回 {user, merged_from}；merged_from 是绑定知乎时并进来的旧账户 ID（01 §7.5）。"""
        return await self._post("/api/parallax/exchange", "sso_exchange", {"code": code, "verifier": verifier})

    async def password(self, email: str, password: str, otp: str, ip: str) -> dict:
        return (await self._post("/api/parallax/password", "sso_password",
                                 {"email": email, "password": password, "otp": otp, "ip": ip}))["user"]

    async def link(self, user_id: str, state: str, challenge: str) -> str:
        """为当前账户取一张绑定知乎的票据，返回浏览器要去的知乎授权发起地址。"""
        url = (await self._post("/api/parallax/link", "sso_link",
                                {"user_id": user_id, "state": state, "code_challenge": challenge}, "url"))["url"]
        if not isinstance(url, str) or not url.startswith(self.base + "/"):
            raise SSOError(502, "账户服务返回的数据不完整，请重试。")
        return url

    async def aclose(self) -> None:
        await self.http.aclose()
