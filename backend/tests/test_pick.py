from app.pipeline.answer import TEMPLATE, sources
from app.pipeline.claims import EXTRACTORS, Claim
from app.pipeline.pick import analyze_pick, normalize_options, one_liner, parse_pick, pick_candidates
from app.pipeline.retrieve import RetrievedAnswer

from .test_answer import FakeLLM

NOW = 1_800_000_000
YEAR = 365 * 86400


def test_parse_pick_verdicts_conditions_and_dedup():
    out = {"items": [{"name": "索尼 XM5", "verdict": "推荐", "claim": "降噪最好", "condition": "通勤"},
                     {"name": "索尼 XM5", "verdict": "劝退", "claim": "重复", "condition": ""},
                     {"name": "某杂牌", "verdict": "劝退", "claim": "容易坏", "condition": ""},
                     {"name": "x", "verdict": "随便", "claim": "y"}]}
    cs = parse_pick("a", out)
    assert [(c.aspect, c.polarity) for c in cs] == [("option|索尼 XM5", "推荐|通勤"), ("option|某杂牌", "劝退|")]
    assert parse_pick("a", []) == []
    assert "pick" in EXTRACTORS


def claims_fixture():
    """A 被 6 个回答推荐（其中 r0 像带货）；B 被 4 个推荐 4 个劝退；C 被 3 个劝退；D 只有旧回答推荐。"""
    cs = []
    for k in range(6):
        cs.append(Claim(f"r{k}", "降噪好", "value", "option|A", "推荐|通勤"))
    for k in range(8):
        cs.append(Claim(f"r{k}", "音质一般", "value", "option|B", ("推荐|" if k < 4 else "劝退|")))
    for k in range(3):
        cs.append(Claim(f"r{k + 6}", "容易坏", "value", "option|C", "劝退|"))
    for k in range(3):
        cs.append(Claim(f"old{k}", "当年神机", "value", "option|D", "推荐|学生党"))
    return cs


def option_llm(cs):
    idx = lambda name: [i for i, c in enumerate(cs) if c.aspect == f"option|{name}"]  # noqa: E731
    return FakeLLM({"options": [
        {"name": "A", "statement": "推荐选择 A", "conditions": ["通勤", "通勤"], "members": idx("A")},
        {"name": "B", "statement": "推荐选择 B", "conditions": [], "members": idx("B")},
        {"name": "C", "statement": "推荐选择 C", "conditions": [], "members": idx("C")},
        {"name": "D", "statement": "推荐选择 D", "conditions": ["学生党"], "members": idx("D")},
        {"name": "单个", "statement": "x", "conditions": [], "members": [0]},
    ]})


async def test_normalize_options_merges_and_drops_singletons():
    cs = claims_fixture()
    opts = await normalize_options("降噪耳机怎么选", cs, option_llm(cs))
    # 按成员数排序：B 有 8 条提及，A 有 6 条
    assert [opts.meta[p.id]["name"] for p in opts.norm.propositions] == ["B", "A", "C", "D"]
    assert opts.meta["o2"]["conditions"] == ["通勤"]
    assert opts.claim_option[0] == "o2"


async def test_normalize_options_too_few_returns_none():
    cs = [Claim("a", "x", "value", "option|A", "推荐|"), Claim("b", "x", "value", "option|A", "推荐|")]
    llm = FakeLLM({"options": [{"name": "A", "statement": "推荐选择 A", "members": [0, 1]}]})
    assert await normalize_options("q", cs, llm) is None


async def test_analyze_pick_ranking_dispute_discourage_ads_and_stale():
    cs = claims_fixture()
    opts = await normalize_options("q", cs, option_llm(cs))
    relevant = [f"r{k}" for k in range(9)] + [f"old{k}" for k in range(3)]
    answers = {c: RetrievedAnswer(content_id=c, type="answer", title="", url="", author="", badge="", authority=0,
                                  votes=10, comments=0, created_at=NOW - (4 * YEAR if c.startswith("old") else 30 * 86400),
                                  texts=[]) for c in relevant}
    labels: dict[str, dict[str, str]] = {c: {} for c in relevant}
    a, b = "o2", "o1"      # B 提及更多，排在前面
    for k in range(6):
        labels[f"r{k}"][a] = "support"
    for k in range(8):
        labels[f"r{k}"][b] = "support" if k < 4 else "oppose"
    for k in range(3):
        labels[f"r{k + 6}"]["o3"] = "oppose"
        labels[f"old{k}"]["o4"] = "support"
    conf = {c: {o: 0.9 for o in labels[c]} for c in relevant}
    pa = analyze_pick(opts, cs, relevant, labels, conf, answers, {"r0"}, now=NOW)
    assert pa.props[a]["support"] == 5 and pa.props[a]["ad_support"] == 1     # 带货回答的推荐不计数
    assert pa.ranking[0] == a
    assert pa.disputed == [b]                                                    # 3 推荐（r0 不计）对 4 劝退
    assert pa.discouraged == ["o3"]
    assert pa.props["o4"]["stale"] and not pa.props[a]["stale"]
    assert pa.radar["ad_recommenders"] == 1 and pa.radar["ad_cells"] == 2
    assert {c["label"] for c in pa.conditions} == {"通勤", "学生党"}
    opts.perishable = False                                                         # 书、电影之类不会过时
    assert not analyze_pick(opts, cs, relevant, labels, conf, answers, {"r0"}, now=NOW).props["o4"]["stale"]
    roles = {o["id"]: o["role"] for o in pa.options}
    assert roles[a] == "top" and roles[b] == "disputed" and roles["o3"] == "discouraged"
    kinds = [c["kind"] for c in pick_candidates(pa)]
    assert kinds[0] == "top" and "split" in kinds and "discourage" in kinds
    assert all(k in TEMPLATE for k in kinds)
    assert sources("o3", "discourage", labels, answers, relevant)[0].startswith("r")
    assert "像带货" in one_liner(pa)
