from app.clients.llm import LLMError
from app.pipeline.analyze import analyze
from app.pipeline.answer import answer_card, candidates
from app.pipeline.retrieve import RetrievedAnswer

from .test_analyze import PROPS, two_camps

TEXT = {"p1": "学历是入场券", "p2": "读研回报确定", "p3": "读研回报不确定", "p4": "导师很重要", "p5": "无"}


class FakeLLM:
    def __init__(self, out=None, fail=False):
        self.out, self.fail, self.prompts = out, fail, []

    async def chat_json(self, prompt, **kw):
        self.prompts.append(prompt)
        if self.fail:
            raise LLMError("down")
        return self.out


def setup():
    ids, labels, meta = two_camps()
    a = analyze(ids, PROPS, labels, meta=meta)
    answers = {cid: RetrievedAnswer(cid, "answer", "", "", "", "", 0, m.votes, 0, 0) for cid, m in meta.items()}
    return ids, labels, a, answers


def test_candidates_order_consensus_then_crux():
    _, _, a, _ = setup()
    assert [(c["id"], c["kind"]) for c in candidates(a, TEXT)] == [("p1", "consensus"), ("p2", "crux")]


async def test_sentences_bound_to_candidates_with_counts_and_sources():
    ids, labels, a, answers = setup()
    llm = FakeLLM([{"text": "大家都认学历是入场券", "basis": "p1"},
                   {"text": "编出来的一句", "basis": "p9"},          # 依据不在候选里：丢掉
                   {"text": "重复依据", "basis": "p1"},              # 同一依据只留一句
                   {"text": "分歧在读研回报", "basis": "p2"}])
    card = await answer_card("考研还是工作", a, TEXT, labels, answers, ids, llm)
    assert [s["basis"] for s in card] == ["p1", "p2"]
    assert card[0]["stated"] == 30 and card[0]["support"] == 30
    assert card[0]["answers"][0] == "L14"                      # 认同者里赞同最多的
    srcs = card[1]["answers"]                                 # 分歧：两边都有
    assert any(s.startswith("L") for s in srcs) and any(s.startswith("R") for s in srcs)
    assert "p1｜学历是入场券" in llm.prompts[0]


async def test_falls_back_to_template_when_model_fails():
    ids, labels, a, answers = setup()
    card = await answer_card("考研还是工作", a, TEXT, labels, answers, ids, FakeLLM(fail=True))
    assert [s["basis"] for s in card] == ["p1", "p2"]
    assert card[0]["text"] == "多数回答都认同：学历是入场券。"
