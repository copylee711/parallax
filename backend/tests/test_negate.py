import asyncio

from app.training_export import negate_propositions


class FakeLLM:
    def __init__(self):
        self.calls = 0

    async def chat_json(self, prompt, **kw):
        self.calls += 1
        assert "读博" in prompt
        return {"1": "读博不值得", "2": None, "3": "读博能提升能力"}


def test_negate_skips_null_and_unchanged():
    rows = [{"topic_id": "t1", "question": "读博值得吗", "proposition": p}
            for p in ("读博值得", "需要四年", "读博能提升能力")]
    llm = FakeLLM()
    out = asyncio.run(negate_propositions(llm, rows))
    assert llm.calls == 1
    assert out == [{"topic_id": "t1", "proposition": "读博值得", "negation": "读博不值得"}]
