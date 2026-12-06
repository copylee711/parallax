"""你站哪边（03 §6）：纯逻辑，不调模型。"""
from app.pipeline import quiz


def result():
    ans = lambda i, camp, st, votes=1, auth=0: {"id": i, "camp": camp, "stances": st, "votes": votes, "authority": auth,
                                                "excerpt": "摘录" + i, "author": "作者" + i, "url": "u" + i}
    return {
        "camps": [{"id": "A", "label": "甲派"}, {"id": "B", "label": "乙派"}],
        "propositions": [{"id": "p1", "support": 3, "oppose": 2}, {"id": "p2", "support": 1, "oppose": 1},
                         {"id": "p3", "support": 9, "oppose": 0}, {"id": "p4", "support": 0, "oppose": 0}],
        "cruxes": [{"proposition": "p1"}],
        "answers": [ans("a1", "A", {"p1": 1, "p2": 1}), ans("a2", "A", {"p1": 1}),
                    ans("b1", "B", {"p1": -1, "p2": -1}, votes=5), ans("b2", "B", {"p1": -1}, votes=50),
                    ans("b3", "B", {"p2": 1}, votes=500), ans("x", None, {})],
    }


def test_questions_take_cruxes_then_fill_by_stated_count():
    assert quiz.questions(result()) == ["p1", "p3", "p2"]  # p4 没人表态，不出


def test_score_picks_closest_camp_and_far_side_reading():
    out = quiz.score(result(), {"p1": "support", "p2": "support", "p3": "unsure"})
    assert out["camp"] == "A"
    closeness = {c["id"]: c["closeness"] for c in out["camps"]}
    assert closeness["A"] == 1.0 and closeness["B"] == round((0 + 0 + 1) / 3, 3)
    assert out["compared"] == 5 and set(out["agreeing"]) == {"a1", "a2", "b3"} and out["agree_with"] == 0.6
    # 另一面：先挑在你答的命题上与你反向最多的（b1 反了两条），再按赞同
    assert [a["id"] for a in out["read_next"]] == ["b1", "b2"]
    assert "stances" not in out["read_next"][0]


def test_clean_drops_bad_values():
    assert quiz.clean({"p1": "support", "p2": "maybe", "p3": "unsure"}) == {"p1": "support", "p3": "unsure"}
    assert quiz.clean("x") == {}
