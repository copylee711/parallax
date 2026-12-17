"""追问（规格 02 §I、01 §3 / §5）：在一张已画好的星图上继续问。

以该议题的分析结果和回答为主要参考，可结合常识给分析和建议；具体事实必须出自回答并标引用。不调用外部检索。
引用与组件统一用快答的写法（01 §6.3）：议题里的回答编成来源表 s1…sN，正文里写 [s3]。
立场条例外：模型只给命题 id，数字由后端从双判官合议的结果里取。
"""
from __future__ import annotations

import json
import re
from typing import AsyncIterator

from ..clients.llm import LLMError
from .quick import LineSplitter, clean_citations, parse_widget_line
from .quick import source_table as quick_source_table
from .widgets import Checker, check_widget

MAX_SOURCES = 36
SOURCE_TEXT = 220
MAX_WIDGETS = 2
MAX_HISTORY = 4          # 带上最近几轮问答
HISTORY_CHARS = 600
MESSAGE_MAX = 200
# 追问里允许的组件：不收图表与数字类（这些数字由星图本身给出）
ALLOWED = {"stance_bar", "compare_cards", "timeline", "quote_wall", "evidence_table", "steps", "pros_cons", "table"}
VERDICT_TEXT = {"came_true": "应验", "failed": "落空", "partly": "部分应验", "pending": "未到期", "undetermined": "证据不足"}

SYSTEM = """你是 Parallax 的追问助手。用户正在看一张星图：它把知乎上关于一个问题的回答整理成了命题、阵营、共识和分歧。
下面的「星图数据」和「回答表」是你的主要参考。像一个读完了这些回答、又有常识的朋友那样回答用户，直接、具体、有自己的判断。

规则：
1. 优先用图里的内容：各方怎么看、凭什么、有多少人这么说。用户问建议、怎么选、怎么理解时，结合这些回答和常识给出你的分析和建议，可以说清"如果你是……就……"。
2. 具体的数字、事件、某位答主说了什么，只能来自回答表，并在论断后标编号，写作 [s3]，可以连标 [s2][s5]，不要写成"见 s3"。图外的一般经验可以说，但不标编号，并在句中点明是一般经验（如"一般来说""从常识看"），不要编造数据。
3. 先用一句话直接回答，再展开 1–3 段，每段不超过 120 字。说到人数时用星图数据里的数字，不要自己估算百分比。
4. 正文里不要出现命题编号（p4 这种），直接说命题的内容；称呼回答时说"有答主""有回答"。
5. 需要时可以插入组件。组件必须独占一行，并且必须以 ::widget 开头，写作 ::widget{{JSON}}，最多 2 个：
   - 某条命题各方怎么表态：::widget{{"kind":"stance_bar","proposition":"命题编号，如 p4"}}（数字由系统填，你不要给）
   - 两方对照：::widget{{"kind":"compare_cards","left":{{"title":"","points":["≤4条"],"sources":["s1"]}},"right":{{…同上}}}}
   - 代表性原话：::widget{{"kind":"quote_wall","items":[{{"source":"s1","note":"这条代表什么看法"}}]}}
   - 观点随时间的变化：::widget{{"kind":"timeline","items":[{{"label":"年份","text":"","sources":["s1"]}}]}}
   - 利弊：::widget{{"kind":"pros_cons","pros":[{{"text":"","sources":["s1"]}}],"cons":[…同上]}}
   不确定就不要放组件。
6. 不写 HTML，不写代码块，不写标题。

星图数据：
{context}

回答表：
{sources}"""


def pick_sources(result: dict) -> list[dict]:
    """议题回答编成来源表：先保证每个阵营都有代表，再按权威与赞同数补满。"""
    answers = [a for a in result.get("answers") or [] if a.get("excerpt")]
    ranked = sorted(answers, key=lambda a: (-(a.get("authority") or 0), -(a.get("votes") or 0)))
    chosen: list[dict] = []
    camps = [c["id"] for c in result.get("camps") or []]
    for camp in camps:
        chosen += [a for a in ranked if a.get("camp") == camp][:6]
    for a in ranked:
        if len(chosen) >= MAX_SOURCES:
            break
        if a not in chosen:
            chosen.append(a)
    out = []
    for i, a in enumerate(chosen[:MAX_SOURCES], 1):
        out.append({"id": f"s{i}", "kind": "zhihu", "cid": a["id"], "title": a.get("title") or "", "url": a.get("url") or "",
                    "author": a.get("author") or "", "badge": a.get("badge") or "", "votes": int(a.get("votes") or 0),
                    "created_at": int(a.get("created_at") or 0), "camp": a.get("camp"),
                    "text": re.sub(r"\s+", " ", a["excerpt"])[:SOURCE_TEXT]})
    return out


def build_context(result: dict) -> str:
    camp_label = {c["id"]: c.get("label") or c["id"] for c in result.get("camps") or []}
    lines = [f"问题：{result.get('question')}"]
    s = result.get("summary") or {}
    if s.get("one_liner"):
        lines.append(f"一句话结论：{s['one_liner']}")
    lines.append(f"分析了 {s.get('answer_count', len(result.get('answers') or []))} 条回答。")
    if camp_label:
        lines.append("阵营：" + "；".join(f"{c.get('label')}（{c.get('size')} 条回答）" for c in result.get("camps") or []))
    lines.append("命题（编号 / 类型 / 表态数：支持-反对 / 各阵营支持率）：")
    for p in result.get("propositions") or []:
        by_camp = p.get("by_camp") or {}
        camp_part = "，".join(f"{camp_label.get(c, c)}支持 {round((v.get('support') or 0) * 100)}%"
                             for c, v in by_camp.items() if isinstance(v, dict) and v.get("stated"))
        lines.append(f"- {p['id']} [{p.get('type', '')}] {p['text']}（{p.get('support', 0)}-{p.get('oppose', 0)}"
                     f"{'；' + camp_part if camp_part else ''}）")
    text = {p["id"]: p["text"] for p in result.get("propositions") or []}
    if result.get("consensus"):
        lines.append("共识：" + "；".join(f"{pid} {text.get(pid, '')}" for pid in result["consensus"]))
    for c in result.get("cruxes") or []:
        sides = "；".join(f"{camp_label.get(x.get('camp'), x.get('camp'))}{'支持' if x.get('stance') == 'support' else '反对'}"
                         f"{'：' + x['argument'] if x.get('argument') else ''}" for x in c.get("sides") or [])
        lines.append(f"分歧 {c['proposition']}：{c.get('question')}（{sides}）")
    for f in (result.get("timeline") or {}).get("predictions") or []:
        lines.append(f"时间检验：{f.get('made_in')} 年的预测「{f.get('claim')}」——{VERDICT_TEXT.get(f.get('verdict'), '')}。"
                     f"{f.get('note') or ''}")
    for item in result.get("answer_card") or []:
        if isinstance(item, dict) and item.get("text"):
            lines.append(f"答案卡：{item['text']}")
    return "\n".join(lines)


def source_table(sources: list[dict]) -> str:
    import time
    out = []
    for s in sources:
        year = time.gmtime(s["created_at"] + 8 * 3600).tm_year if s["created_at"] else "?"
        out.append(f"[{s['id']}] {s['author'] or '匿名'} · {s['votes']} 赞 · {year}：{s['text']}")
    return "\n".join(out)


def stance_widget(raw: dict, result: dict, sources: list[dict]) -> dict | None:
    """立场条：模型只给命题 id，统计取双判官合议后的结果。"""
    pid = str(raw.get("proposition") or "").strip()
    prop = next((p for p in result.get("propositions") or [] if p["id"] == pid), None)
    if not prop or not prop.get("stated_by"):
        return None
    total = (result.get("summary") or {}).get("answer_count") or len(result.get("answers") or [])
    by_cid = {s["cid"]: s["id"] for s in sources}
    items = {"support": [], "oppose": []}
    for a in result.get("answers") or []:
        v = (a.get("stances") or {}).get(pid)
        if a["id"] in by_cid and v in (1, -1):
            items["support" if v == 1 else "oppose"].append(by_cid[a["id"]])
    sup, opp = int(prop.get("support") or 0), int(prop.get("oppose") or 0)
    return {"kind": "stance_bar", "claim": prop["text"][:50], "proposition": pid, "pending": False,
            "counts": {"support": sup, "oppose": opp, "none": max(0, total - sup - opp)},
            "items": items, "judged_by": "judges", "low": False, "sparse": sup + opp < 4}


def clean_history(history) -> list[dict]:
    out = []
    for h in history if isinstance(history, list) else []:
        if not isinstance(h, dict) or h.get("role") not in ("user", "assistant"):
            continue
        text = re.sub(r"(?m)^\s*::widget.*$", "", str(h.get("content") or "")).strip()[:HISTORY_CHARS]
        if text:
            out.append({"role": h["role"], "content": text})
    return out[-MAX_HISTORY * 2:]


QUICK_ALLOWED = {"compare_cards", "pros_cons", "steps", "timeline", "ranking", "table", "chart", "flow", "quote_wall",
                 "metric", "evidence_table"}
QUICK_BODY_CHARS = 1500

QUICK_SYSTEM = """你是 Parallax 的快答追问助手。用户刚读完一篇快答（下面的「快答原文」），它是依据「来源表」里的知乎回答和网页写的。用户现在接着问。
像一个读完了这些来源、又有常识的朋友那样回答，直接、具体、有自己的判断。

规则：
1. 优先用来源表里的内容。用户问建议、怎么选、怎么理解时，可以结合常识给出分析和建议，说清"如果你是……就……"。
2. 具体的数字、事件、某位答主说了什么，只能来自来源表，并在论断后标编号，写作 [s3]，可以连标 [s2][s5]。图外的一般经验可以说，但不标编号，并在句中点明是一般经验，不要编造数据。来源里确实没有相关内容时直接说"这次找到的来源里没有提到"。
3. 先用一句话直接回答，再展开 1–3 段，每段不超过 120 字。不要重复快答原文已经说过的话。
4. 称呼来源时说"有回答""有答主""有网页报道"，不要说"来源"。
5. 需要时可以插入组件，组件必须独占一行，一律写作 ::widget{{JSON}}（前缀固定是 ::widget，种类写在 kind 字段里，JSON 必须合法、全用英文双引号），最多 2 个，种类不要重复，按内容挑最贴切的：
   - 两方对照：{{"kind":"compare_cards","left":{{"title":"","points":["≤4条"],"sources":["s1"]}},"right":{{…同上}}}}
   - 利弊：{{"kind":"pros_cons","pros":[{{"text":"","sources":["s1"]}}],"cons":[…同上]}}
   - 怎么做：{{"kind":"steps","items":[{{"title":"","text":"","sources":["s1"]}}]}}
   - 推荐什么：{{"kind":"ranking","items":[{{"name":"具体名称"}}]}}
   - 时间变化：{{"kind":"timeline","items":[{{"label":"年份或阶段","text":"","sources":["s1"]}}]}}
   - 求证：{{"kind":"evidence_table","rows":[{{"claim":"","verdict":"属实|不实|存疑|部分属实","sources":["s1"]}}]}}
   - 原理或因果：{{"kind":"flow","nodes":[{{"id":"a","label":""}}],"edges":[{{"from":"a","to":"b","label":""}}],"sources":["s1"]}}
   - 代表性原话：{{"kind":"quote_wall","items":[{{"source":"s1","note":"这条代表什么看法"}}]}}
   - 来源里有可比的数字才用：{{"kind":"chart","type":"bar|line","title":"","unit":"","points":[{{"label":"","value":"原样抄写的数字","source":"s1"}}]}}、{{"kind":"metric","value":"","label":"","source":"s1"}}
   组件里的数字必须原样出现在所引来源里，否则会被删掉。不确定就不要放组件。
6. 不写 HTML，不写代码块，不写标题。

快答原文（问题：{question}）：
{body}

来源表：
{sources}"""


async def _stream(services, messages: list[dict], sources: list[dict], checker: Checker, allowed: set[str],
                  build, topic_id: str) -> AsyncIterator[tuple[str, dict]]:
    """追问的公共部分：流式取文字，逐行校验组件，最后发 done。build(raw) 返回校验后的组件或 None。"""
    valid = {s["id"] for s in sources}
    splitter = LineSplitter()
    body: list[str] = []
    widgets: list[dict] = []
    paras = 0

    def handle(kind: str, text: str):
        nonlocal paras
        if kind == "text":
            body.append(text)
            if text.endswith("\n"):
                paras = sum(1 for l in "".join(body).split("\n") if l.strip())
            return "delta", {"text": text}
        raw = parse_widget_line(text)
        if (not raw or raw.get("kind") not in allowed or len(widgets) >= MAX_WIDGETS
                or any(x["kind"] == raw["kind"] for x in widgets)):
            return None
        w = build(raw)
        if not w:
            return None
        w = {"id": f"w{len(widgets) + 1}", "after": paras, **w}
        widgets.append(w)
        return "widget", w

    try:
        async for piece in services.llm.chat_stream(messages, purpose="followup", max_tokens=1500,
                                                    first_token_timeout=20, topic_id=topic_id):
            for kind, text in splitter.feed(piece):
                ev = handle(kind, text)
                if ev:
                    yield ev
        for kind, text in splitter.flush():
            ev = handle(kind, text)
            if ev:
                yield ev
    except LLMError:
        yield "error", {"code": "upstream_failed", "message": "模型暂时不可用，稍后再试。", "fatal": True}
        return
    text = clean_citations("".join(body).strip(), valid)
    yield "done", {"cited": sorted(set(re.findall(r"\[(s\d+)\]", text)), key=lambda x: int(x[1:]))}


async def ask(services, topic_id: str, result: dict, message: str, history=None) -> AsyncIterator[tuple[str, dict]]:
    """深研追问。产出 (事件类型, 数据)：sources → delta / widget … → done；失败发 error。"""
    sources = pick_sources(result)
    yield "sources", {"items": sources}
    checker = Checker(sources, result.get("question") or "")
    messages = [{"role": "system", "content": SYSTEM.format(context=build_context(result),
                                                           sources=source_table(sources))},
                *clean_history(history), {"role": "user", "content": message}]

    def build(raw: dict):
        return stance_widget(raw, result, sources) if raw["kind"] == "stance_bar" else check_widget(raw, checker)

    async for ev in _stream(services, messages, sources, checker, ALLOWED, build, topic_id):
        yield ev


async def ask_quick(services, saved: dict, message: str, history=None) -> AsyncIterator[tuple[str, dict]]:
    """快答追问（规格 07 §5）：只依据这次快答的来源表作答，不再检索。事件同 ask。"""
    sources = saved.get("sources") or []
    yield "sources", {"items": sources}
    question = saved.get("question") or ""
    checker = Checker(sources, question)
    body = re.sub(r"(?m)^\s*::widget.*$", "", saved.get("body") or "").strip()[:QUICK_BODY_CHARS]
    messages = [{"role": "system", "content": QUICK_SYSTEM.format(question=question, body=body,
                                                                 sources=quick_source_table(sources))},
                *clean_history(history), {"role": "user", "content": message}]
    async for ev in _stream(services, messages, sources, checker, QUICK_ALLOWED,
                            lambda raw: check_widget(raw, checker), saved.get("id") or ""):
        yield ev


def dumps(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False)
