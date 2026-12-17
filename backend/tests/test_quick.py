import json

import httpx

from app.clients.llm import LLMClient
from app.pipeline.quick import LineSplitter, QuickRunner, build_sources, clean_citations
from app.pipeline.widgets import Checker, check_widget


def zh(cid, text, title="标题", votes=10, author="答主"):
    return {"ContentID": cid, "ContentText": text, "Title": title, "Url": f"https://zhihu.com/a/{cid}",
            "AuthorName": author, "VoteUpCount": votes, "CreateTime": 1700000000}


SOURCES = build_sources(
    [[zh("1", "索尼 XM5 降噪最好，售价 2399 元"), zh("2", "Bose QC 佩戴舒服，XM5 也不错")],
     [zh("3", "AirPods Pro 适合苹果用户"), zh("2", "重复")]],
    [{"ContentID": "w1", "Title": "评测 <em>耳机</em>", "ContentText": "XM5 续航 30 小时", "Url": "https://www.ex.com/x",
      "EditTime": 1700000000}])


def test_build_sources_dedup_interleave_and_ids():
    assert [s["id"] for s in SOURCES] == ["s1", "s2", "s3", "s4"]
    assert [s["cid"] for s in SOURCES] == ["1", "3", "2", "w1"]
    assert SOURCES[3]["kind"] == "web" and SOURCES[3]["site"] == "ex.com" and "<em>" not in SOURCES[3]["title"]


def test_line_splitter_streams_text_and_holds_widget_lines():
    sp = LineSplitter()
    out = []
    for piece in ["结论先", "说。[s1]\n::wid", 'get{"kind":', '"x"}\n第二', "段"]:
        out += sp.feed(piece)
    out += sp.flush()
    assert out[0] == ("text", "结论先")                 # 行首确定是正文就立刻放出
    assert ("widget", '::widget{"kind":"x"}') in out
    assert "".join(t for k, t in out if k == "text") == "结论先说。[s1]\n第二段"


def test_line_splitter_text_that_starts_with_colon():
    sp = LineSplitter()
    out = sp.feed("::注意\n") + sp.flush()
    assert out == [("text", "::注意\n")]


def test_numbers_must_appear_in_cited_sources():
    c = Checker(SOURCES, "2000元左右的耳机")
    ok = check_widget({"kind": "metric", "value": "2399 元", "label": "XM5 售价", "source": "s1"}, c)
    assert ok and ok["source"] == "s1"
    assert check_widget({"kind": "metric", "value": "1999 元", "label": "XM5 售价", "source": "s1"}, c) is None
    # 问题本身里的数字可以用
    assert check_widget({"kind": "pros_cons", "pros": [{"text": "2000元内降噪最好", "sources": ["s1"]}],
                         "cons": [{"text": "贵", "sources": ["s2"]}]}, c)


def test_ranking_counts_mentions_and_quote_wall_fills_from_sources():
    c = Checker(SOURCES, "耳机推荐")
    r = check_widget({"kind": "ranking", "items": [{"name": "XM5"}, {"name": "Bose"}, {"name": "不存在"}]}, c)
    assert [(i["name"], i["count"]) for i in r["items"]] == [("XM5", 2), ("Bose", 1)]   # 只数知乎来源
    q = check_widget({"kind": "quote_wall", "items": [{"source": "s3", "note": "苹果用户"}, {"source": "s4"},
                                                     {"source": "s9"}]}, c)
    assert [i["source"] for i in q["items"]] == ["s3"] and q["items"][0]["author"] == "答主"


def test_chart_needs_three_valid_points_and_unknown_kind_dropped():
    c = Checker(SOURCES, "q")
    pts = [{"label": "XM5", "value": "2399", "source": "s1"}, {"label": "续航", "value": "30", "source": "s4"},
           {"label": "编的", "value": "999", "source": "s2"}]
    assert check_widget({"kind": "chart", "type": "bar", "points": pts}, c) is None
    assert check_widget({"kind": "html", "code": "<b>"}, c) is None


def test_clean_citations():
    assert clean_citations("对[s1]不对[s9]。", {"s1"}) == "对[s1]不对。"


class FakeLLM:
    def __init__(self, stream):
        self.stream = stream

    async def chat_json(self, prompt, *, purpose, **kw):
        if purpose == "route":
            return {"lens": "pick", "confidence": 0.9}
        if purpose == "quick_stance":
            return {"s1": "support", "s2": "oppose", "s3": "none"}
        raise AssertionError(purpose)

    async def chat_stream(self, messages, **kw):
        assert "[s1]" in messages[0]["content"]
        for p in self.stream:
            yield p


class FakeZhihu:
    def __init__(self):
        self.calls = []

    async def search(self, q, **kw):
        self.calls.append(q)
        return [zh("1", "索尼 XM5 降噪最好"), zh("2", "Bose 舒服"), zh("3", "AirPods 适合苹果"),
                zh("4", "XM5 贵"), zh("5", "Bose 一般"), zh("6", "XM5 推荐")]

    async def global_search(self, q, **kw):
        self.calls.append("web:" + q)
        return []


class Svc:
    def __init__(self, db, llm):
        self.db, self.llm, self.zhihu, self.judges = db, llm, FakeZhihu(), None


async def collect(runner, q):
    return [ev async for ev in runner.run(q)]


async def test_quick_run_streams_widgets_and_replays(db):
    stream = ["XM5 最多人推荐[s1]，", "也有人嫌贵[s4][s99]。\n", '::widget{"kind":"stance_bar","claim":"XM5 值得买"}\n',
              '::widget{"kind":"html"}\n', "其次是 Bose[s2]。"]
    runner = QuickRunner(Svc(db, FakeLLM(stream)))
    evs = await collect(runner, "2000元降噪耳机推荐")
    kinds = [k for k, _ in evs]
    assert kinds[:2] == ["meta", "sources"] and kinds.index("route") > kinds.index("widget")
    assert kinds.count("widget") == 1 and "widget_update" in kinds and kinds[-2:] == ["deep", "done"]
    w = next(d for k, d in evs if k == "widget")
    assert w["id"] == "w1" and w["pending"] and w["after"] == 1
    upd = next(d for k, d in evs if k == "widget_update")
    assert upd["counts"] == {"support": 1, "oppose": 1, "none": 4} and upd["low"]
    deep = next(d for k, d in evs if k == "deep")
    assert deep["suggest"] and "6 条回答" in deep["reason"]
    assert runner.s.zhihu.calls == ["2000元降噪耳机推荐", "web:2000元降噪耳机推荐"]

    saved = runner.load(next(d for k, d in evs if k == "done")["id"])
    assert "[s99]" not in saved["body"] and "::widget" not in saved["body"]
    assert saved["widgets"][0]["counts"]["support"] == 1

    again = await collect(runner, "2000元 降噪耳机推荐")          # 同一问题（规范化后）24 小时内重放
    assert again[0][1]["cached"] and len(runner.s.zhihu.calls) == 2
    assert [k for k, _ in again].count("widget") == 1


async def test_quick_no_sources_fails(db):
    class Empty(FakeZhihu):
        async def search(self, q, **kw):
            return []
    svc = Svc(db, FakeLLM([]))
    svc.zhihu = Empty()
    evs = await collect(QuickRunner(svc), "冷门问题")
    assert evs[-1][0] == "error" and evs[-1][1]["code"] == "no_sources"


def sse(*pieces):
    body = "".join("data: " + json.dumps({"choices": [{"delta": {"content": p}}]}, ensure_ascii=False) + "\n\n"
                   for p in pieces) + "data: [DONE]\n\n"
    return body.encode()


async def test_chat_stream_falls_back_before_first_token(settings, db):
    hosts = []

    def handler(req):
        hosts.append(req.url.host)
        assert json.loads(req.content)["stream"] is True
        if req.url.host == "oc.test":
            return httpx.Response(503, text="busy")
        return httpx.Response(200, content=sse("你", "好"), headers={"content-type": "text/event-stream"})

    c = LLMClient(settings, db, transport=httpx.MockTransport(handler))
    out = [p async for p in c.chat_stream("hi", purpose="t")]
    assert out == ["你", "好"] and hosts == ["oc.test", "ds.test"]


def test_core_query():
    from app.pipeline.quick import core_query
    assert core_query("为什么天空是蓝色的？") == "天空是蓝色的"
    assert core_query("如何评价电影《哪吒之魔童闹海》") == "电影哪吒之魔童闹海"
    assert core_query("吗？") == ""


def test_stance_bar_claim_must_be_statement():
    c = Checker(SOURCES, "q")
    assert check_widget({"kind": "stance_bar", "claim": "XM5 值得买"}, c)
    assert check_widget({"kind": "stance_bar", "claim": "35岁危机是年龄问题，还是竞争力问题"}, c) is None
    assert check_widget({"kind": "stance_bar", "claim": "XM5 值得买吗？"}, c) is None


# 线上实录的几种不规范组件写法（2026-12 约四分之一的快答里出现过）
BAD_LINES = [
    ('::stance_bar{claim":"年轻人不必执着于买房，租房同样可以是理性选择"}', "stance_bar"),
    ('::metric{value:"400 多人",label:"35岁+程序员互助群规模",source:"s8"}', "metric"),
    ('::flow{nodes:[{"id":"a","label":"降本增效"},{"id":"b","label":"重新算账"}],"edges:[{"from":"a","to":"b","label":"开始算账"}],"sources:["s3"]}', "flow"),
    ('::stance_bar{“claim”:“现在很多年轻人只是喜欢露营的拍照打卡形式”}', "stance_bar"),
    ('::widget{"kind":"metric","value":"1","label":"x","source":"s1"}', "metric"),
]


def test_parse_widget_line_tolerates_kind_prefix_and_broken_json():
    from app.pipeline.quick import parse_widget_line
    for line, kind in BAD_LINES:
        obj = parse_widget_line(line)
        assert obj and obj["kind"] == kind, line
    assert parse_widget_line(BAD_LINES[2][0])["edges"][0]["to"] == "b"


def test_line_splitter_catches_kind_prefixed_widget_lines():
    sp = LineSplitter()
    out = []
    for piece in ["正文一段。\n::sta", "nce_bar{claim", '":"买房不是必需"}\n', "::注意这不是组件\n", "::\n"]:
        out += sp.feed(piece)
    out += sp.flush()
    assert out[0] == ("text", "正文一段。\n")
    assert out[1] == ("widget", '::stance_bar{claim":"买房不是必需"}')
    assert "".join(t for k, t in out if k == "text") == "正文一段。\n::注意这不是组件\n::\n"


async def test_repair_moves_raw_widget_lines_out_of_saved_body(tmp_path):
    import json as _json
    from app.db import Database

    db = Database(str(tmp_path / "t.db"))
    body = "结论 [s1]。\n\n第二段 [s2]。\n" + '::metric{value:"2399 元",label:"XM5 售价",source:"s1"}' + "\n\n第三段。"
    db.execute("INSERT INTO quick_answers(id, question, norm_title, sources_json, status, created_at, body,"
               " widgets_json, route_json, deep_json) VALUES (?,?,?,?,?,?,?,?,?,?)",
               ("qa_t", "耳机", "耳机", _json.dumps(SOURCES, ensure_ascii=False), "done", 1, body,
                _json.dumps([{"id": "w1", "after": 4, "kind": "quote_wall", "items": []}]), "{}", "{}"))

    class S:
        pass
    s = S()
    s.db = db
    res = await QuickRunner(s).repair("qa_t")
    assert res == {"added": ["metric"], "removed": 1}
    saved = QuickRunner(s).load("qa_t")
    assert "::" not in saved["body"] and saved["body"].count("\n\n") == 2
    kinds = [(w["kind"], w["after"], w["id"]) for w in saved["widgets"]]
    assert kinds == [("metric", 2, "w2"), ("quote_wall", 3, "w1")]
    assert await QuickRunner(s).repair("qa_t") is None
