from app.pipeline.claims import Claim
from app.pipeline.guide import (analyze_guide, guide_candidates, normalize_guide, one_liner, order_route, parse_guide,
                                relations)
from app.pipeline.retrieve import RetrievedAnswer

from .test_answer import FakeLLM


def test_parse_guide_items_positions_and_links():
    out = {"items": [{"kind": "step", "name": "学语法", "claim": "先学基础语法"},
                     {"kind": "resource", "name": "官方文档", "claim": "推荐看官方文档"},
                     {"kind": "bogus", "name": "x", "claim": "y"}],
           "links": [{"from": "学语法", "to": "官方文档", "type": "需要"},
                     {"from": "学语法", "to": "不存在", "type": "先后"}]}
    cs = parse_guide("a", out)
    assert [(c.aspect, c.polarity) for c in cs] == [("step|学语法", "0"), ("resource|官方文档", "1"), ("link", "需要")]
    assert cs[2].text == "学语法→官方文档"
    assert parse_guide("a", {"items": [], "links": []}) == []


def claims_fixture():
    """5 个回答都按"语法 → 项目"的顺序写；其中 3 个明确说"先语法后项目"；2 个推荐某本书；2 个提醒别囤教程。"""
    cs = []
    for k in range(5):
        cid = f"r{k}"
        cs.append(Claim(cid, "先学语法", "value", "step|学语法", "0"))
        cs.append(Claim(cid, "做小项目", "value", "step|做项目", "1"))
        if k < 3:
            cs.append(Claim(cid, "学语法→做项目", "value", "link", "先后"))
        if k < 2:
            cs.append(Claim(cid, "读这本书", "value", "resource|某书", "2"))
            cs.append(Claim(cid, "别囤教程", "value", "pitfall|囤教程", "3"))
    return cs


def node_llm(cs):
    idx = lambda aspect: [i for i, c in enumerate(cs) if c.aspect == aspect]  # noqa: E731
    return FakeLLM({"nodes": [
        {"name": "做项目", "kind": "step", "statement": "新手应该尽早做小项目", "members": idx("step|做项目")},
        {"name": "学语法", "kind": "step", "statement": "新手应该先学基础语法", "members": idx("step|学语法")},
        {"name": "某书", "kind": "resource", "statement": "推荐用某书来学", "members": idx("resource|某书")},
        {"name": "囤教程", "kind": "pitfall", "statement": "应当避免囤教程", "members": idx("pitfall|囤教程")},
        {"name": "单成员", "kind": "step", "statement": "x", "members": [0]},
    ]})


async def test_normalize_guide_nodes_and_claim_map():
    cs = claims_fixture()
    nodes = await normalize_guide("新手如何学 Python", cs, node_llm(cs))
    assert [nodes.meta[p.id]["name"] for p in nodes.norm.propositions] == ["做项目", "学语法", "某书", "囤教程"]
    assert nodes.claim_node[0] == "n2" and nodes.claim_node[1] == "n1"     # 第 0 条是"学语法"
    assert "link" not in str(node_llm(cs).out)                             # 关系不进归并


async def test_relations_route_and_ads():
    cs = claims_fixture()
    nodes = await normalize_guide("q", cs, node_llm(cs))
    ids = [f"r{k}" for k in range(5)]
    edges, votes = relations(nodes, cs, set(ids))
    assert len(edges[("n2", "n1", "先后")]) == 3
    assert votes[("n2", "n1")] == 3 + 5 * 0.5 and votes.get(("n1", "n2"), 0) == 0
    assert order_route(["n1", "n2"], votes, {"n1": 5, "n2": 5}) == ["n2", "n1"]     # 语法排在项目前面

    labels = {c: {"n1": "support", "n2": "support", "n3": "support" if c in ("r0", "r1") else "none",
                  "n4": "support" if c in ("r0", "r1") else "none"} for c in ids}
    conf = {c: {"n1": 0.9, "n2": 0.95, "n3": 0.8, "n4": 0.8} for c in ids}
    answers = {c: RetrievedAnswer(c, "answer", "", "", "", "", 0, 10 - i, 0, 0) for i, c in enumerate(ids)}
    ga = analyze_guide(nodes, cs, ids, labels, conf, answers, ads={"r1"})
    assert ga.route == ["n2", "n1"]
    assert ga.props["n3"]["support"] == 1 and ga.props["n3"]["ad_support"] == 1   # 带货回答不计入资源推荐
    assert ga.supplies == [] and ga.reefs == ["n4"]
    assert any(e["route"] and e["from"] == "n2" for e in ga.edges)
    assert ga.main_node["r0"] == "n2"
    kinds = [c["kind"] for c in guide_candidates(ga, nodes)]
    assert kinds[:2] == ["route", "pitfall"]
    assert one_liner(ga).startswith("主航道 学语法 → 做项目")
    assert any("带货" in n for n in ga.notices)
