"""追问（02 §I）与时间检验（02 §H）的纯逻辑测试，不打真实接口。"""
import asyncio
import json
from types import SimpleNamespace

from app.pipeline import followup
from app.pipeline.timecheck import made_in_label, parse_merge, parse_verdict, period_end, publish
from app.db import Database


def result_fixture():
    answers = [
        {"id": "a1", "title": "Q", "url": "https://zhihu.com/a1", "author": "甲", "votes": 900, "authority": 2,
         "created_at": 1500000000, "excerpt": "共享单车会全部倒闭", "camp": "A", "stances": {"p1": 1}},
        {"id": "a2", "title": "Q", "url": "https://zhihu.com/a2", "author": "乙", "votes": 10, "authority": 0,
         "created_at": 1600000000, "excerpt": "会剩下两三家", "camp": "B", "stances": {"p1": -1}},
        {"id": "a3", "title": "Q", "url": "https://zhihu.com/a3", "author": "丙", "votes": 5, "authority": 0,
         "created_at": 1600000000, "excerpt": "", "camp": "B", "stances": {}},
    ]
    return {
        "id": "t_x", "question": "共享单车还能活多久", "summary": {"answer_count": 3, "one_liner": "会活，但只剩几家"},
        "camps": [{"id": "A", "label": "悲观派", "size": 1}, {"id": "B", "label": "乐观派", "size": 2}],
        "propositions": [{"id": "p1", "text": "共享单车会全部倒闭", "type": "prediction", "stated_by": 2, "support": 1,
                          "oppose": 1, "by_camp": {"A": {"stated": 1, "support": 1.0, "oppose": 0.0}}}],
        "consensus": [], "cruxes": [{"proposition": "p1", "question": "会不会全倒", "sides": [
            {"camp": "A", "stance": "support", "argument": "烧钱"}]}],
        "timeline": {"bands": [], "predictions": [{"made_in": "2017", "claim": "会全部倒闭", "verdict": "failed",
                                                   "note": "美团单车仍在运营[e1]"}]},
        "answers": answers,
    }


def test_pick_sources_skips_empty_and_numbers_in_order():
    src = followup.pick_sources(result_fixture())
    assert [s["cid"] for s in src] == ["a1", "a2"]
    assert [s["id"] for s in src] == ["s1", "s2"]


def test_context_mentions_camps_crux_and_timecheck():
    ctx = followup.build_context(result_fixture())
    assert "悲观派（1 条回答）" in ctx and "分歧 p1" in ctx and "落空" in ctx and "悲观派支持 100%" in ctx


def test_stance_widget_uses_judged_numbers_not_model_numbers():
    r = result_fixture()
    src = followup.pick_sources(r)
    w = followup.stance_widget({"kind": "stance_bar", "proposition": "p1", "counts": {"support": 99}}, r, src)
    assert w["counts"] == {"support": 1, "oppose": 1, "none": 1}
    assert w["items"] == {"support": ["s1"], "oppose": ["s2"]}
    assert w["judged_by"] == "judges"
    assert followup.stance_widget({"kind": "stance_bar", "proposition": "p9"}, r, src) is None


def test_history_drops_widgets_and_bad_roles():
    h = followup.clean_history([{"role": "system", "content": "x"}, {"role": "user", "content": "问"},
                                {"role": "assistant", "content": "答[s1]\n::widget{\"kind\":\"x\"}"}])
    assert h == [{"role": "user", "content": "问"}, {"role": "assistant", "content": "答[s1]"}]


class FakeLLM:
    def __init__(self, pieces):
        self.pieces = pieces
        self.messages = None

    async def chat_stream(self, messages, **kw):
        self.messages = messages
        for p in self.pieces:
            yield p


def test_ask_streams_text_and_filters_widgets():
    llm = FakeLLM(["多数回答认为不会全倒 [s1][s9]。\n", "::widget{\"kind\":\"stance_bar\",\"proposition\":\"p1\"}\n",
                   "::widget{\"kind\":\"chart\",\"points\":[]}\n", "就这样。"])

    async def run():
        return [ev async for ev in followup.ask(SimpleNamespace(llm=llm), "t_x", result_fixture(), "会倒吗", [])]

    evs = asyncio.run(run())
    kinds = [k for k, _ in evs]
    assert kinds[0] == "sources" and kinds[-1] == "done"
    widgets = [d for k, d in evs if k == "widget"]
    assert len(widgets) == 1 and widgets[0]["kind"] == "stance_bar" and widgets[0]["after"] == 1
    assert evs[-1][1]["cited"] == ["s1"]
    assert "回答表" in llm.messages[0]["content"] and llm.messages[-1] == {"role": "user", "content": "会倒吗"}


# ---------------------------------------------------------------- 时间检验

CLAIMS = [{"content_id": "a1", "text": "两年内会倒闭", "year": 2017, "proposition_id": "p1", "author": "甲", "url": ""},
          {"content_id": "a2", "text": "最后只剩两家", "year": 2018, "proposition_id": "p1", "author": "乙", "url": ""}]


def test_parse_merge_keeps_valid_items_only():
    out = [{"claim": "共享单车会全部倒闭", "items": [1, 2, 7, "x"], "queries": ["共享单车 现状", "美团单车"]},
           {"claim": "没有检索式", "items": [1], "queries": []}, "bad"]
    preds = parse_merge(out, CLAIMS)
    assert len(preds) == 1 and [b["content_id"] for b in preds[0]["backers"]] == ["a1", "a2"]


def test_period_label_and_end():
    assert made_in_label([2017, 2018]) == "2017–2018" and made_in_label([2019]) == "2019"
    assert period_end([2017, 2018]) == 1546272000   # 北京时间 2019-01-01


EVID = [{"id": "e1", "title": "t", "url": "https://a.com/1", "host": "a.com", "published_at": 1700000000, "text": ""},
        {"id": "e2", "title": "t", "url": "https://b.com/2", "host": "b.com", "published_at": 1400000000, "text": ""}]


def test_verdict_hard_rules():
    ok = parse_verdict({"verdict": "failed", "note": "仍在运营[e1]", "used": ["e1"]}, EVID, 1546272000)
    assert ok["verdict"] == "failed" and ok["evidence"][0]["url"] == "https://a.com/1"
    assert parse_verdict({"verdict": "came_true", "used": []}, EVID, 1546272000)["verdict"] == "undetermined"
    # 引了预测之前的证据
    assert parse_verdict({"verdict": "came_true", "used": ["e2"]}, EVID, 1546272000)["verdict"] == "undetermined"
    assert parse_verdict({"verdict": "maybe", "used": ["1"]}, EVID, 1546272000)["verdict"] == "undetermined"
    assert parse_verdict({"verdict": "pending", "used": []}, EVID, 1546272000)["verdict"] == "pending"


def test_publish_writes_public_fields_and_marks_curated(tmp_path):
    db = Database(tmp_path / "t.db")
    db.execute("INSERT INTO topics(id, question, norm_title, status, source, created_at, result_json, pipeline_version)"
               " VALUES ('t1','q','q','done','user',0,?,'v')", (json.dumps({"timeline": {"bands": []}}),))
    n = publish(db, "t1", [{"id": "f1", "proposition": "p1", "claim": "c", "made_in": "2017", "backers": 2,
                            "verdict": "came_true", "note": "n", "evidence": [], "answers": ["a1"],
                            "queries": ["x"], "candidates": []}])
    row = db.one("SELECT source, result_json FROM topics WHERE id='t1'")
    pred = json.loads(row["result_json"])["timeline"]["predictions"][0]
    assert n == 1 and row["source"] == "curated"
    assert pred["verdict"] == "undetermined" and "queries" not in pred


def test_bare_json_widget_line_is_not_leaked_as_text():
    from app.pipeline.quick import LineSplitter, parse_widget_line
    sp = LineSplitter()
    out = sp.feed('正文一段。\n{"kind":"compare_cards","left":{}}\n') + sp.flush()
    assert out[0] == ("text", "正文一段。\n")
    assert out[1][0] == "widget" and parse_widget_line(out[1][1])["kind"] == "compare_cards"
    # 普通以 { 开头但不是组件的行照常是正文
    sp = LineSplitter()
    assert sp.feed("{不是组件}\n") == [("text", "{不是组件}\n")]


def test_ask_quick_uses_saved_sources_and_drops_stance_and_dup_kinds():
    saved = {"id": "q_x", "question": "咖啡伤胃吗", "body": "多数回答认为空腹喝才伤胃 [s1]。\n::widget{\"kind\":\"metric\"}",
             "sources": [{"id": "s1", "kind": "zhihu", "title": "咖啡", "url": "https://zhihu.com/a1", "author": "甲",
                          "badge": "", "votes": 30, "created_at": 1600000000, "text": "空腹喝咖啡会刺激胃酸"},
                         {"id": "s2", "kind": "web", "title": "报道", "url": "https://example.com/x", "author": "",
                          "badge": "", "votes": 0, "created_at": 0, "site": "example.com", "text": "每天 400 毫克以内"}]}
    llm = FakeLLM(["饭后喝一般没事 [s1][s7]。\n",
                   "::widget{\"kind\":\"stance_bar\",\"claim\":\"咖啡伤胃\"}\n",
                   "::widget{\"kind\":\"quote_wall\",\"items\":[{\"source\":\"s1\",\"note\":\"空腹\"}]}\n",
                   "::widget{\"kind\":\"quote_wall\",\"items\":[{\"source\":\"s2\",\"note\":\"剂量\"}]}\n", "完。"])

    async def run():
        return [ev async for ev in followup.ask_quick(SimpleNamespace(llm=llm), saved, "那饭后呢",
                                                      [{"role": "user", "content": "伤胃吗"}])]

    evs = asyncio.run(run())
    assert evs[0] == ("sources", {"items": saved["sources"]}) and evs[-1][0] == "done"
    widgets = [d for k, d in evs if k == "widget"]
    assert [w["kind"] for w in widgets] == ["quote_wall"]
    assert evs[-1][1]["cited"] == ["s1"]
    system = llm.messages[0]["content"]
    body_part = system.split("快答原文（问题：咖啡伤胃吗）：")[1].split("来源表：\n[s1]")[0]
    assert "空腹喝才伤胃" in body_part and "::widget" not in body_part
    assert "网页 · example.com" in system and llm.messages[1]["role"] == "user" and llm.messages[-1]["content"] == "那饭后呢"
