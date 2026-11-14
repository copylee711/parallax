import numpy as np

from app.pipeline.analyze import AnswerMeta, analyze, bigram_jaccard, camp_axis, dedupe_redundant, silhouette

PROPS = ["p1", "p2", "p3", "p4", "p5"]


def two_camps(n_left=15, n_right=15):
    """左派支持 p2 反对 p3，右派相反；两派都支持 p1（共识）；p4 只有少数人提；p5 没人提。"""
    labels, meta = {}, {}
    for i in range(n_left):
        labels[f"L{i}"] = {"p1": "support", "p2": "support", "p3": "oppose", "p4": "support" if i < 2 else "none"}
        meta[f"L{i}"] = AnswerMeta(f"L{i}", authority=i % 4, votes=i * 10)
    for i in range(n_right):
        labels[f"R{i}"] = {"p1": "support", "p2": "oppose", "p3": "support", "p4": "none"}
        meta[f"R{i}"] = AnswerMeta(f"R{i}", authority=1, votes=i)
    return list(labels), labels, meta


def test_two_camps_consensus_and_crux():
    ids, labels, meta = two_camps()
    a = analyze(ids, PROPS, labels, meta=meta)
    assert a.sample_ok and a.camp_strength == "clear"
    assert [c["id"] for c in a.camps] == ["c1", "c2"]
    assert {c["size"] for c in a.camps} == {15}
    # 同一派的回答落在同一阵营
    assert len({a.answer_camp[f"L{i}"] for i in range(15)}) == 1
    assert a.answer_camp["L0"] != a.answer_camp["R0"]
    # 阵营轴：c1 在左
    c1 = [x for k, x in a.answer_x.items() if a.answer_camp[k] == "c1"]
    c2 = [x for k, x in a.answer_x.items() if a.answer_camp[k] == "c2"]
    assert max(c1) < min(c2)
    assert a.consensus == ["p1"]
    assert [c["proposition"] for c in a.cruxes] == ["p2"]     # p3 与 p2 立场完全反向，算同一个分歧
    assert a.props["p2"]["divisiveness"] == 2.0
    # p4 只有一个阵营里 2 人表态：不参与桥接与分歧
    assert a.props["p4"]["bridging"] is None and a.props["p4"]["divisiveness"] is None
    assert a.props["p5"]["stated_by"] == 0
    assert a.controversy == 0.667  # 前 3 个分歧分 (2, 2, 0) 的均值 / 2


def test_support_rate_uses_stated_as_denominator():
    ids, labels, meta = two_camps()
    # 左派一半人没提 p1：支持率仍按表态者算，应为 1.0
    for i in range(0, 15, 2):
        labels[f"L{i}"]["p1"] = "none"
    a = analyze(ids, PROPS, labels, meta=meta)
    left = next(c["id"] for c in a.camps if a.answer_camp["L1"] == c["id"])
    assert a.props["p1"]["by_camp"][left]["support"] == 1.0
    assert a.props["p1"]["by_camp"][left]["stated"] == 7
    assert "p1" in a.consensus


def test_crux_sides_pick_matching_stance_ranked_by_authority():
    ids, labels, meta = two_camps()
    a = analyze(ids, PROPS, labels, meta=meta)
    crux = next(c for c in a.cruxes if c["proposition"] == "p2")
    sides = {s["stance"]: s for s in crux["sides"]}
    assert set(sides) == {"support", "oppose"}
    assert all(x.startswith("L") for x in sides["support"]["answers"])
    assert len(sides["support"]["answers"]) == 3
    assert meta[sides["support"]["answers"][0]].authority == 3


def test_small_sample_has_no_camps():
    ids, labels, meta = two_camps(5, 5)
    a = analyze(ids, PROPS, labels, meta=meta)
    assert not a.sample_ok and a.camps == [] and a.consensus == [] and a.cruxes == []
    assert all(v is None for v in a.answer_x.values())
    assert a.notices and "样本不足" in a.notices[0]
    assert a.props["p2"]["support"] == 5 and a.props["p2"]["oppose"] == 5


def test_uniform_opinions_have_no_clear_camps():
    labels = {f"a{i}": {p: "support" for p in PROPS[:3]} for i in range(30)}
    a = analyze(list(labels), PROPS, labels)
    assert a.camps == [] and a.camp_strength == "none"


def test_answers_with_too_few_stances_are_not_placed():
    ids, labels, meta = two_camps()
    labels["Z"] = {"p1": "support"}
    a = analyze(ids + ["Z"], PROPS, labels, meta=meta)
    assert a.answer_camp["Z"] is None and a.answer_x["Z"] is None


def test_silhouette_and_axis_basics():
    X = np.array([[0, 0], [0, 0.1], [5, 5], [5, 5.1]])
    lab = np.array([0, 0, 1, 1])
    assert silhouette(X, lab) > 0.9
    xs = camp_axis(X, np.array([[0, 0.05], [5, 5.05]]))
    assert xs.min() == 0 and xs.max() == 1 and xs[0] < xs[2]


def test_negated_duplicate_crux_is_dropped():
    ids, labels, meta = two_camps()
    for k in ids:  # p5 恰好是 p2 的否定
        labels[k]["p5"] = "oppose" if labels[k]["p2"] == "support" else "support"
    a = analyze(ids, PROPS, labels, meta=meta)
    cr = [c["proposition"] for c in a.cruxes]
    assert "p2" in cr and "p5" not in cr and "p3" not in cr   # p3 与 p2 也完全反向


def test_dedupe_keeps_unrelated():
    S = np.array([[1, 1], [1, -1], [-1, 1], [-1, -1], [1, 1], [-1, -1]], dtype=float)
    assert dedupe_redundant(["a", "b"], ["a", "b"], S) == ["a", "b"]


def test_correlated_but_different_cruxes_are_kept_when_texts_differ():
    ids, labels, meta = two_camps()
    texts = {"p1": "共识", "p2": "有经济能力的年轻人应尽早买房", "p3": "中国房价未来更可能下跌", "p4": "x", "p5": "y"}
    a = analyze(ids, PROPS, labels, meta=meta, texts=texts)
    assert {c["proposition"] for c in a.cruxes} == {"p2", "p3"}
    texts["p3"] = "有经济能力的年轻人不应尽早买房"
    a = analyze(ids, PROPS, labels, meta=meta, texts=texts)
    assert [c["proposition"] for c in a.cruxes] == ["p2"]


def test_bigram_jaccard():
    assert bigram_jaccard("程序员35岁危机是行业普遍现象", "程序员35岁危机并不普遍存在") > 0.3
    assert bigram_jaccard("有经济能力的年轻人应尽早买房", "中国房价未来更可能下跌或长期下行") == 0


def test_curation_apply_and_pick():
    from app.pipeline.curate import apply_curation
    cons, crux = apply_curation(["a", "b", "c"], ["x", "y", "z", "w"],
                                {"groups": [["x3", "x1"], ["x2"], ["bogus"], "notalist"], "trivial": ["c2", "c9"]})
    assert cons == ["a", "c"]
    assert crux == ["x", "y", "w"]                 # z 与 x 同组，留排序靠前的 x
    ids, labels, meta = two_camps()
    a = analyze(ids, PROPS, labels, meta=meta, pick_consensus=[], pick_cruxes=["p2", "p1", "nope"])
    assert a.consensus == [] and [c["proposition"] for c in a.cruxes] == ["p2"]   # 只接受候选里的
    assert a.consensus_candidates == ["p1"] and a.crux_candidates == ["p2"]
