import json

import httpx
import pytest

from app.clients.judges import UNCERTAIN, JudgePanel, Verdict, combine


V = Verdict


@pytest.mark.parametrize("a,b,expected", [
    # 标签相同，且都 ≥ 0.8：采纳，取较小置信度
    (V("support", 0.95), V("support", 0.85), ("support", 0.85, False)),
    # 标签相同，有一个 < 0.8：采纳但标记低置信
    (V("oppose", 0.9), V("oppose", 0.5), ("oppose", 0.5, True)),
    # 标签不同，一方 none 且另一方 < 0.6：记为 none
    (V("none", 0.9), V("support", 0.55), ("none", 0.55, True)),
    (V("oppose", 0.4), V("none", 0.7), ("none", 0.4, True)),
    # 其他分歧：uncertain
    (V("support", 0.9), V("oppose", 0.9), (UNCERTAIN, 0.0, True)),
    (V("none", 0.9), V("support", 0.7), (UNCERTAIN, 0.0, True)),
    # 只有一个判官
    (V("support", 0.85), None, ("support", 0.85, False)),
    (None, V("support", 0.6), (UNCERTAIN, 0.6, True)),
    (None, None, (UNCERTAIN, 0.0, True)),
])
def test_combine(a, b, expected):
    assert combine(a, b) == expected


def _decider_transport(answers_by_host, seen):
    def handler(request: httpx.Request):
        body = json.loads(request.content)
        seen.append((request.url.host, body, dict(request.headers)))
        table = answers_by_host[request.url.host]
        if table == "fail":
            return httpx.Response(503, json={"error": "x"})
        answers = {pid: {"type": "choice", "choice": table[pid][0], "confidence": table[pid][1]}
                   for pid in body["questions"] if pid in table}
        return httpx.Response(200, json={"model": body["model"], "answers": answers})
    return httpx.MockTransport(handler)


async def test_panel_request_shape_and_consensus(settings, db, fake_sleep):
    seen = []
    transport = _decider_transport({
        "jev.test": {"p1": ("support", 0.97), "p2": ("none", 0.9)},
        "or.test": {"p1": ("support", 0.91), "p2": ("oppose", 0.95)},
    }, seen)
    panel = JudgePanel.from_settings(settings, db, transport=transport, sleep=fake_sleep)
    cells = await panel.judge("回答正文", {"p1": "命题一", "p2": "命题二"})
    assert cells["p1"].label == "support" and cells["p1"].confidence == 0.91
    assert cells["p2"].label == UNCERTAIN
    assert cells["p1"].raw == {"jev": ["support", 0.97], "pplx": ["support", 0.91]}
    host, body, headers = seen[0]
    q = body["questions"]["p1"]
    assert q["type"] == "choice" and set(q["criteria"]) == {"support", "oppose", "none"}
    assert headers["user-agent"].startswith("parallax/")
    await panel.aclose()


async def test_panel_batches_of_twelve(settings, db, fake_sleep):
    seen = []
    props = {f"p{i}": f"命题{i}" for i in range(20)}
    table = {pid: ("none", 0.9) for pid in props}
    panel = JudgePanel.from_settings(settings, db, transport=_decider_transport(
        {"jev.test": table, "or.test": table}, seen), sleep=fake_sleep)
    cells = await panel.judge("x", props)
    assert len(cells) == 20 and all(c.label == "none" for c in cells.values())
    sizes = sorted(len(b["questions"]) for h, b, _ in seen if h == "jev.test")
    assert sizes == [8, 12]
    await panel.aclose()


async def test_failing_judge_falls_back_to_single(settings, db, fake_sleep):
    seen = []
    panel = JudgePanel.from_settings(settings, db, transport=_decider_transport({
        "jev.test": "fail",
        "or.test": {"p1": ("oppose", 0.92), "p2": ("support", 0.7)},
    }, seen), sleep=fake_sleep)
    cells = await panel.judge("x", {"p1": "a", "p2": "b"})
    assert cells["p1"].label == "oppose"        # 单判官高置信：采纳
    assert cells["p2"].label == UNCERTAIN       # 单判官低置信：不确定
    assert fake_sleep.calls                      # 失败的判官做了退避重试
    await panel.aclose()


async def test_unavailable_judge_is_disabled_without_retry(settings, db, fake_sleep):
    seen = []

    def handler(request: httpx.Request):
        seen.append(request.url.host)
        if request.url.host == "jev.test":
            return httpx.Response(451, json={"error": {"message": "Upstream request failed: Endpoint is unavailable."}})
        body = json.loads(request.content)
        return httpx.Response(200, json={"answers": {p: {"choice": "support", "confidence": 0.9} for p in body["questions"]}})

    panel = JudgePanel.from_settings(settings, db, transport=httpx.MockTransport(handler), sleep=fake_sleep)
    await panel.judge("x", {"p1": "a"})
    assert seen.count("jev.test") == 1 and not fake_sleep.calls   # 451 不重试
    assert panel.available() == ["pplx"]
    await panel.judge("y", {"p1": "a"})
    assert seen.count("jev.test") == 1                             # 停用期间不再请求
    await panel.aclose()


class FakeLLM:
    def __init__(self, out=None, fail=False):
        self.out, self.fail, self.calls = out or {}, fail, []

    async def chat_json(self, prompt, **kw):
        from app.clients.llm import LLMError
        self.calls.append((prompt, kw))
        if self.fail:
            raise LLMError("down")
        return self.out


async def test_llm_judge_parses_and_filters():
    from app.clients.judges import LLMJudge
    llm = FakeLLM({"p1": {"label": "oppose", "confidence": 0.93}, "p2": {"label": "maybe", "confidence": 1},
                   "p3": {"label": "none", "confidence": "x"}, "p4": {"label": "support", "confidence": 7}})
    out = await LLMJudge(llm).judge("回答", {"p1": "甲", "p2": "乙", "p3": "丙", "p4": "丁"})
    assert out == {"p1": Verdict("oppose", 0.93), "p4": Verdict("support", 1.0)}
    prompt, kw = llm.calls[0]
    assert "p1：甲\np2：乙" in prompt and "<回答摘要>\n回答\n" in prompt and kw["purpose"] == "stance_llm"


async def test_llm_judge_steps_in_when_decider_unavailable(settings, db, fake_sleep):
    def handler(request: httpx.Request):
        if request.url.host == "jev.test":
            return httpx.Response(451, json={"error": {"message": "Endpoint is unavailable."}})
        body = json.loads(request.content)
        return httpx.Response(200, json={"answers": {p: {"choice": "support", "confidence": 0.9} for p in body["questions"]}})

    llm = FakeLLM({"p1": {"label": "support", "confidence": 0.95}})
    panel = JudgePanel.from_settings(settings, db, llm=llm, transport=httpx.MockTransport(handler), sleep=fake_sleep)
    assert panel.available() == ["jev", "pplx"]          # 都可用时大模型不上场
    first = await panel.judge("x", {"p1": "a"})
    assert first["p1"].raw == {"pplx": ["support", 0.9], "llm": ["support", 0.95]}   # jev 当场失效，llm 立刻补判
    second = await panel.judge("y", {"p1": "a"})
    assert panel.available() == ["pplx", "llm"]
    assert second["p1"].label == "support" and second["p1"].raw == {"pplx": ["support", 0.9], "llm": ["support", 0.95]}
    await panel.aclose()


class _FakePrefilter:
    """02 §D0：模拟小模型，接走给定命题的"未涉及"格子"""
    name = "stance-v3"

    def __init__(self, take):
        self.take = take

    async def prefilter(self, state, props, topic_id=None):
        from app.clients.judges import Cell
        return {pid: Cell("none", 0.99, False, {self.name: ["none", 0.99]}) for pid in props if pid in self.take}


async def test_prefilter_takes_confident_none_and_judges_the_rest(settings, db, fake_sleep):
    seen = []
    transport = _decider_transport({
        "jev.test": {"p2": ("support", 0.95)},
        "or.test": {"p2": ("support", 0.9)},
    }, seen)
    panel = JudgePanel.from_settings(settings, db, transport=transport, sleep=fake_sleep)
    panel.prefilter = _FakePrefilter({"p1"})
    cells = await panel.judge("回答正文", {"p1": "命题一", "p2": "命题二"})
    assert list(cells) == ["p1", "p2"]
    assert cells["p1"].label == "none" and cells["p1"].raw == {"stance-v3": ["none", 0.99]}
    assert cells["p2"].label == "support"
    # 判官只收到没被接走的命题
    assert all(set(body["questions"]) == {"p2"} for _, body, _ in seen)
    await panel.aclose()


async def test_prefilter_taking_everything_skips_judges(settings, db, fake_sleep):
    seen = []
    transport = _decider_transport({"jev.test": {}, "or.test": {}}, seen)
    panel = JudgePanel.from_settings(settings, db, transport=transport, sleep=fake_sleep)
    panel.prefilter = _FakePrefilter({"p1", "p2"})
    cells = await panel.judge("回答正文", {"p1": "命题一", "p2": "命题二"})
    assert {c.label for c in cells.values()} == {"none"}
    assert seen == []
    await panel.aclose()


def test_model_only_cells_never_become_training_samples():
    """小模型单独判出的格子只有一个来源，导出训练集时必须被排除（不自己教自己）"""
    from app.training_export import agreed
    assert agreed(json.dumps({"raw": {"stance-v3": ["none", 0.99]}, "low": False})) is None
