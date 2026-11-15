from app.clients.llm import LLMError
from app.pipeline.claims import Claim, parse_review
from app.pipeline.retrieve import RetrievedAnswer
from app.pipeline.review import OVERALL_ID, analyze_review, normalize_aspects, one_liner, review_candidates

from .test_answer import FakeLLM


def test_parse_review_keeps_aspects_and_overall():
    out = {"overall": "positive", "claims": [{"aspect": "剧本", "claim": "剧本节奏紧凑", "polarity": "+"},
                                            {"aspect": "", "claim": "没方面的丢掉", "polarity": "+"},
                                            {"aspect": "配音", "claim": "配音出戏", "polarity": "?"}]}
    cs = parse_review("a1", out)
    assert [(c.aspect, c.polarity) for c in cs] == [("剧本", "+"), ("配音", ""), ("整体", "+")]
    assert parse_review("a1", {"overall": "none", "claims": []}) == []      # 与议题无关
    assert parse_review("a1", ["not a dict"]) == []


def claims_fixture():
    cs = []
    for i in range(4):
        cs.append(Claim(f"x{i}", "剧本好", "value", "剧本", "+"))
        cs.append(Claim(f"x{i}", "画面好", "value", "画面", "+"))
    cs.append(Claim("x9", "整体评价正面", "value", "整体", "+"))
    return cs


async def test_normalize_aspects_filters_and_adds_overall():
    llm = FakeLLM({"subject": "《哪吒2》", "aspects": [
        {"name": "剧本", "statement": "《哪吒2》的剧本出色", "members": [0, 2, 4, 6]},
        {"name": "画面", "statement": "《哪吒2》的画面出色", "members": [1, 3, 5]},
        {"name": "剧本", "statement": "重名的丢掉", "members": [0, 1, 2]},
        {"name": "配乐", "statement": "成员不足的丢掉", "members": [1]},
    ]})
    asp = await normalize_aspects("如何评价哪吒2", claims_fixture(), llm)
    assert asp.subject == "《哪吒2》"
    assert [p.id for p in asp.norm.propositions] == [OVERALL_ID, "a1", "a2"]
    assert asp.norm.propositions[0].text == "《哪吒2》整体表现出色" and asp.norm.propositions[0].members == [8]
    assert asp.names == {"a0": "整体", "a1": "剧本", "a2": "画面"}
    assert "整体评价正面" not in llm.prompts[0]          # 整体态度不进方面归并


async def test_normalize_aspects_none_when_too_few_or_failing():
    one = FakeLLM({"subject": "x", "aspects": [{"name": "剧本", "statement": "x 的剧本出色", "members": [0, 2, 4]}]})
    assert await normalize_aspects("q", claims_fixture(), one) is None
    assert await normalize_aspects("q", claims_fixture(), FakeLLM(fail=True)) is None


async def review_setup():
    asp = await normalize_aspects("q", claims_fixture(), FakeLLM({"subject": "《X》", "aspects": [
        {"name": "剧本", "statement": "《X》的剧本出色", "members": [0, 2, 4]},
        {"name": "画面", "statement": "《X》的画面出色", "members": [1, 3, 5]}]}))
    labels, conf, answers = {}, {}, {}
    # 20 个回答：整体 15 夸 5 骂；画面 18 夸 2 骂；剧本 6 夸 6 骂（两极）；早年的都夸，近一年的有骂
    for i in range(20):
        cid = f"r{i}"
        labels[cid] = {"a0": "support" if i < 15 else "oppose", "a2": "support" if i < 18 else "oppose",
                       "a1": ("support" if i % 2 else "oppose") if i < 12 else "none"}
        conf[cid] = {"a0": 0.9, "a1": 0.95 if i < 12 else 0.5, "a2": 0.85}
        ts = 1420070400 if i < 10 else 1767225600   # 2015 年 / 2026 年
        answers[cid] = RetrievedAnswer(cid, "answer", "", "", "", "", 0, 100 - i, 0, ts)
    return asp, labels, conf, answers


async def test_analyze_review_rates_polarized_bands_and_main_aspect():
    asp, labels, conf, answers = await review_setup()
    ra = analyze_review(asp, list(labels), labels, conf, answers)
    assert ra.temperature == 0.75
    by_name = {a["name"]: a for a in ra.aspects}
    assert by_name["画面"]["rate"] == 0.9 and not by_name["画面"]["polarized"]
    assert by_name["剧本"]["rate"] == 0.5 and by_name["剧本"]["polarized"]
    assert by_name["画面"]["praise"][0] == "r0" and by_name["画面"]["criticism"] == ["r18", "r19"]
    assert [b["rate"] for b in ra.by_band] == [1.0, 0.5]                  # 口碑漂移：早年 100%，近一年 50%
    assert ra.main_aspect["r0"] == "a1" and ra.main_aspect["r15"] == "a2"   # 取置信度最高的那个方面
    assert ra.controversy == 0.5


async def test_candidates_and_one_liner():
    asp, labels, conf, answers = await review_setup()
    ra = analyze_review(asp, list(labels), labels, conf, answers)
    texts = {p.id: p.text for p in asp.norm.propositions}
    kinds = [(c["kind"], c["id"]) for c in review_candidates(ra, texts)]
    assert kinds == [("overall", "a0"), ("praise", "a2"), ("criticism", "a1")]
    assert one_liner(ra) == "整体好评 75%；最受称赞的是画面；槽点集中在剧本。"
