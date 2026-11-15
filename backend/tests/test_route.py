import json

import httpx

from app.clients.judges import JudgePanel
from app.clients.llm import LLMError
from app.pipeline.route import DEFAULT, LENSES, combine, route, user_route


def test_combine_agree_disagree_single_none():
    r = combine(("guide", 0.7), ("guide", 0.9))
    assert (r.lens, r.confidence, r.low) == ("guide", 0.9, False)
    r = combine(("pick", 0.9), ("review", 0.8))           # 不一致：取大模型的，标低置信
    assert (r.lens, r.low) == ("pick", True) and r.confidence <= 0.5
    assert r.by == {"llm": ["pick", 0.9], "judge": ["review", 0.8]}
    assert combine(None, ("explain", 0.8)).lens == "explain"
    assert combine(("cause", 0.4), None).low                 # 只有一路且置信偏低
    r = combine(None, None)
    assert (r.lens, r.low, r.source) == (DEFAULT, True, "fallback")


def test_user_route_and_json():
    r = user_route("guide")
    assert r.source == "user" and r.to_json()["name"] == "攻略"
    assert user_route("nope").lens == DEFAULT


class FakeLLM:
    def __init__(self, out=None, fail=False):
        self.out, self.fail, self.prompts = out, fail, []

    async def chat_json(self, prompt, **kw):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("down")
        return self.out


async def test_route_asks_both_and_judge_uses_criteria_dict(settings, db, fake_sleep):
    seen = []

    def handler(request: httpx.Request):
        body = json.loads(request.content)
        seen.append(body)
        return httpx.Response(200, json={"answers": {"q": {"type": "choice", "choice": "guide", "confidence": 0.8}}})

    panel = JudgePanel.from_settings(settings, db, transport=httpx.MockTransport(handler), sleep=fake_sleep)
    llm = FakeLLM({"lens": "guide", "confidence": 0.95})
    r = await route("新手如何学习 Python", llm=llm, judges=panel)
    assert (r.lens, r.low) == ("guide", False)
    q = seen[0]["questions"]["q"]
    assert q["type"] == "choice" and isinstance(q["criteria"], dict) and set(q["criteria"]) == set(LENSES)
    assert "新手如何学习 Python" in llm.prompts[0]
    await panel.aclose()


async def test_route_survives_failures(settings, db, fake_sleep):
    def handler(request: httpx.Request):
        return httpx.Response(451, json={})

    panel = JudgePanel.from_settings(settings, db, transport=httpx.MockTransport(handler), sleep=fake_sleep)
    r = await route("随便问问", llm=FakeLLM(fail=True), judges=panel)
    assert r.lens == DEFAULT and r.source == "fallback"
    r = await route("随便问问", llm=FakeLLM({"lens": "bogus"}), judges=panel)
    assert r.source == "fallback"
    await panel.aclose()
