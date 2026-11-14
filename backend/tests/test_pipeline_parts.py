import json

from app.clients.judges import Cell
from app.pipeline.analyze import analyze
from app.pipeline.claims import Claim, parse_claims
from app.pipeline.compose import build_result, chao1, coverage
from app.pipeline.propositions import Normalized, Proposition, _parse, finalize, store_propositions, vote_types
from app.pipeline.retrieve import Retrieval, RetrievedAnswer
from app.pipeline.stance import store_stances
from app.sensitive import keyword_hit
from app.training_export import agreed, iter_cells, iter_samples


def test_parse_claims_is_tolerant():
    out = [{"claim": "考研能提升竞争力", "type": "fact"}, {"claim": "", "type": "fact"}, "裸字符串主张",
           {"claim": "x" * 80, "type": "奇怪类型"}, 3, {"claim": "a"}, {"claim": "b"}]
    cs = parse_claims("c1", out)
    assert len(cs) == 4
    assert cs[0] == Claim("c1", "考研能提升竞争力", "fact")
    assert cs[1].type == "value"            # 字符串默认 value
    assert len(cs[2].text) == 40 and cs[2].type == "value"
    assert parse_claims("c1", {"not": "a list"}) == []


def test_parse_and_finalize_propositions():
    out = {"propositions": [
        {"id": "x", "text": "A", "type": "fact", "members": [1, 2, 2, 99, "bad"]},
        {"text": "B", "type": "nope", "members": [3, 4, 5]},
        {"text": "", "members": [1]},
    ], "dropped_singletons": "4", "dropped_pairs": -1}
    n = finalize(_parse(out, n_claims=5))
    assert [p.text for p in n.propositions] == ["B", "A"]      # 按归入主张数降序
    assert [p.id for p in n.propositions] == ["p1", "p2"]
    assert n.propositions[1].members == [0, 1]                  # 编号从 1 开始、去重、越界丢弃
    assert n.propositions[0].type == "value"
    assert (n.dropped_singletons, n.dropped_pairs) == (4, 0)


def test_finalize_caps_at_18():
    props = [Proposition("", f"t{i}", "fact", list(range(i))) for i in range(25)]
    n = finalize(Normalized(props))
    assert len(n.propositions) == 18 and n.propositions[0].text == "t24"


def test_chao1():
    assert chao1(0, 3) == 0
    assert chao1(4, 2) == 4          # 16 / 4
    assert chao1(3, 0) == 3          # 3*2/2
    assert chao1(30, 1) == 10        # 截到 10


def _answer(cid, arrival, band_ts=1_700_000_000, votes=1):
    return RetrievedAnswer(cid, "answer", "t", f"https://z/{cid}", "作者", "", 2, votes, 0, band_ts,
                           [f"摘要{cid}" * 30], arrival)


def test_coverage_counts_new_propositions_per_round():
    answers = {"a": _answer("a", 0), "b": _answer("b", 1), "c": _answer("c", 1)}
    rounds = [{"arm": "q0|recent", "returned": 10, "new": 1, "cached": False},
              {"arm": "q1|recent", "returned": 10, "new": 2, "cached": True}]
    claims = [Claim("a", "x", "fact"), Claim("b", "y", "fact"), Claim("c", "z", "fact")]
    norm = Normalized([Proposition("p1", "P1", "fact", [0, 1]), Proposition("p2", "P2", "fact", [2])], 2, 1)
    cov = coverage(Retrieval(["q"], answers, rounds, stop_reason="stalled"), claims, norm)
    assert [r["new_propositions"] for r in cov["rounds"]] == [1, 1]
    assert cov["discovered"] == 2 and cov["estimated_unseen"] == 2 and cov["saturated"]
    assert cov["searches_used"] == 1


def test_build_result_matches_contract():
    answers = {f"L{i}": _answer(f"L{i}", 0) for i in range(12)} | {f"R{i}": _answer(f"R{i}", 1) for i in range(12)}
    labels = {k: {"p1": "support", "p2": "support" if k[0] == "L" else "oppose",
                  "p3": "oppose" if k[0] == "L" else "support"} for k in answers}
    ids = list(answers)
    analysis = analyze(ids, ["p1", "p2", "p3"], labels)
    claims = [Claim(k, "c", "fact") for k in ids]
    norm = Normalized([Proposition("p1", "共识命题", "fact", [0]), Proposition("p2", "分歧命题", "value", [1]),
                       Proposition("p3", "另一分歧", "fact", [13])])
    naming = {"camps": {"c1": "左边", "c2": "右边"}, "one_liner": "一句话",
              "cruxes": [{"proposition": "p2", "question": "分歧吗？", "sides": {"c1": "因为甲", "c2": "因为乙"}}]}
    r = build_result(topic_id="t_x", question="问题", source="user", created_at=1, finished_at=2,
                     retrieval=Retrieval(["q"], answers, [{"arm": "a", "returned": 10, "new": 10, "cached": False}],
                                         stop_reason="max_answers"),
                     relevant=ids, claims=claims, norm=norm, labels=labels, analysis=analysis, naming=naming)
    assert r["summary"]["answer_count"] == 24 and r["summary"]["one_liner"] == "一句话"
    assert {c["label"] for c in r["camps"]} == {"左边", "右边"}
    assert r["consensus"] == ["p1"]
    crux = next(c for c in r["cruxes"] if c["proposition"] == "p2")
    assert crux["question"] == "分歧吗？" and crux["kind"] == "value" and crux["check"] is None
    assert {s["argument"] for s in crux["sides"]} == {"因为甲", "因为乙"}
    assert [c["proposition"] for c in r["cruxes"]] == ["p2"]   # p3 是 p2 的否定，去重
    a0 = next(a for a in r["answers"] if a["id"] == "L0")
    assert a0["stances"] == {"p1": 1, "p2": 1, "p3": -1} and a0["x"] is not None
    assert len(a0["excerpt"]) <= 160
    assert any("上限" in n for n in r["notices"])
    json.dumps(r, ensure_ascii=False)


def test_build_result_without_naming_has_fallback_labels():
    answers = {f"L{i}": _answer(f"L{i}", 0) for i in range(12)} | {f"R{i}": _answer(f"R{i}", 0) for i in range(12)}
    labels = {k: {"p1": "support" if k[0] == "L" else "oppose", "p2": "support", "p3": "oppose" if k[0] == "L" else "support"}
              for k in answers}
    analysis = analyze(list(answers), ["p1", "p2", "p3"], labels)
    norm = Normalized([Proposition(p, p, "fact", []) for p in ("p1", "p2", "p3")])
    r = build_result(topic_id="t", question="q", source="hot", created_at=1, finished_at=2,
                     retrieval=Retrieval(["q"], answers, [], stop_reason="stalled"), relevant=list(answers),
                     claims=[], norm=norm, labels=labels, analysis=analysis, naming={})
    assert [c["label"] for c in r["camps"]] == ["第一方", "第二方"]
    assert r["cruxes"][0]["question"] == r["cruxes"][0]["proposition"]   # 模型没给疑问句时用命题原文兜底


def test_keyword_filter():
    assert keyword_hit("如何看待 台独 势力") == "台独"
    assert keyword_hit("程序员35岁危机是真的吗") is None


def test_training_export_only_takes_confident_agreement(db):
    db.execute("INSERT INTO topics(id, question, norm_title, status, source, created_at, pipeline_version)"
               " VALUES ('t','问题','问题','done','user',1,'m1')")
    for cid in ("a", "b", "c"):
        db.execute("INSERT INTO answers(topic_id, content_id, texts_json) VALUES ('t',?,?)", (cid, json.dumps(["文本" + cid])))
    db.execute("INSERT INTO propositions(topic_id, id, text) VALUES ('t','p1','命题')")
    store_stances(db, "t", {
        "a": {"p1": Cell("support", 0.9, False, {"jev": ["support", 0.95], "pplx": ["support", 0.9]})},
        "b": {"p1": Cell("support", 0.7, True, {"jev": ["support", 0.95], "pplx": ["support", 0.7]})},
        "c": {"p1": Cell("uncertain", 0.0, True, {"jev": ["support", 0.95], "pplx": ["oppose", 0.9]})},
    })
    samples = list(iter_samples(db))
    assert [(s["answer_id"], s["label"], s["proposition"]) for s in samples] == [("a", "support", "命题")]
    assert agreed(json.dumps({"raw": {"jev": ["none", 0.9]}})) is None   # 只有一个判官不算
    cells = {c["answer_id"]: c for c in iter_cells(db)}
    assert {k: c["bucket"] for k, c in cells.items()} == {"a": "agree_high", "b": "agree_low", "c": "disagree"}
    assert cells["c"]["judges"] == {"jev": ["support", 0.95], "pplx": ["oppose", 0.9]} and cells["c"]["consensus"] == "uncertain"
    assert list(iter_cells(db, ["other"])) == []


def test_store_propositions_links_claims(db):
    for i, cid in enumerate(["a", "a", "b"]):
        db.execute("INSERT INTO claims(topic_id, content_id, text) VALUES ('t',?,?)", (cid, f"c{i}"))
    claims = [Claim("a", "c0", "fact"), Claim("a", "c1", "fact"), Claim("b", "c2", "fact")]
    store_propositions(db, "t", claims, Normalized([Proposition("p1", "P", "fact", [0, 2])]))
    rows = db.query("SELECT text, proposition_id FROM claims ORDER BY id")
    assert [(r["text"], r["proposition_id"]) for r in rows] == [("c0", "p1"), ("c1", None), ("c2", "p1")]


def test_vote_types_uses_member_majority():
    claims = [Claim("a", "x", "fact"), Claim("a", "y", "fact"), Claim("b", "z", "value"), Claim("c", "w", "prediction")]
    norm = Normalized([Proposition("p1", "A", "value", [0, 1, 2]),      # fact 过半
                       Proposition("p2", "B", "value", [2, 3]),         # 平票，保留模型类型
                       Proposition("p3", "C", "definition", [3])])     # 成员太少
    vote_types(norm, claims)
    assert [p.type for p in norm.propositions] == ["fact", "value", "definition"]


def test_salvage_truncated_output():
    from app.pipeline.propositions import salvage
    text = ('{"propositions": [{"id": "p1", "text": "甲", "type": "fact", "members": [1, 2]}, '
            '{"id": "p2", "text": "乙", "type": "value", "members": [3]}, {"id": "p3", "text": "丙", "members": [4, 5, 6, 7, 8')
    assert [p["text"] for p in salvage(text)["propositions"]] == ["甲", "乙"]


class _Res:
    def __init__(self, text):
        self.text = text


class ScriptedLLM:
    def __init__(self, texts):
        self.texts, self.calls = list(texts), []

    async def chat(self, prompt, **kw):
        self.calls.append(kw)
        return _Res(self.texts.pop(0))


def _props_json(n, truncated=False):
    items = ", ".join(f'{{"id": "p{i}", "text": "命题{i}", "type": "fact", "members": [{i}]}}' for i in range(1, n + 1))
    return '{"propositions": [' + items + (', {"id": "x", "text": "截断' if truncated else '], "dropped_singletons": 1}')


async def test_normalize_salvages_then_retries_hotter():
    from app.pipeline.propositions import normalize
    claims = [Claim("a", f"c{i}", "fact") for i in range(20)]
    # 第一次：截断，只抢救出 5 条（不够 8）→ 第二次高温重试拿到 12 条
    llm = ScriptedLLM([_props_json(5, truncated=True), _props_json(12)])
    norm = await normalize("议题", claims, llm)
    assert len(norm.propositions) == 12
    assert [c["temperature"] for c in llm.calls] == [0.2, 0.6] and llm.calls[1]["cache"] is False
    # 截断但抢救出 ≥ 8 条：不再重试
    llm = ScriptedLLM([_props_json(9, truncated=True)])
    assert len((await normalize("议题", claims, llm)).propositions) == 9 and len(llm.calls) == 1


async def test_normalize_fails_when_nothing_usable():
    import pytest as _pytest
    from app.clients.llm import LLMError
    from app.pipeline.propositions import normalize
    llm = ScriptedLLM(["胡言乱语", '{"propositions": [{"text": "唯一一条"'])
    with _pytest.raises(LLMError):
        await normalize("议题", [Claim("a", "c", "fact")], llm)
