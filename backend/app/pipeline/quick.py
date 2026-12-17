"""快答（规格 07、02 §Q、01 §6）：检索知乎与全网 → 流式生成带引用的回答 → 校验组件 → 后补立场条。

对外只有 QuickRunner.run(question)：异步产出 (事件类型, 数据)，API 把它包成 SSE。
同一问题 24 小时内重放已存结果，不再消耗额度。
"""
from __future__ import annotations

import asyncio
import json
import re
import secrets
import time
from typing import AsyncIterator

from ..clients.llm import LLMClient, LLMError, extract_json
from ..db import Database
from ..sensitive import check as sensitive_check
from .retrieve import norm_title, topic_id_for
from .route import DEFAULT, LENSES, _ask_llm
from .widgets import MAX_WIDGETS, Checker, check_widget

REUSE_SECONDS = 86400
ZHIHU_MAX, WEB_MAX = 14, 4
SOURCE_TEXT = 400
DEEP_LENSES = {"debate", "review", "pick", "guide"}
DEEP_MIN_SOURCES = 6
BLOCKED = "这个话题暂不支持。"

# 核心词检索式：去掉疑问词与语气词，留下名词性的部分（不走大模型，省掉一次 4 秒左右的调用）
QUESTION_WORDS = re.compile(r"(为什么|为何|如何评价|如何看待|怎么看|怎么样|怎么|如何|怎样|是不是|有没有|能不能|会不会|"
                            r"应不应该|值不值得|是否|有什么|有哪些|哪些|哪个|什么|吗|呢|吧|啊|？|\?|，|,)")


def core_query(question: str) -> str:
    q = QUESTION_WORDS.sub(" ", question)
    q = re.sub(r"[《》\"'“”‘’]", "", re.sub(r"\s+", " ", q)).strip()
    return q if len(q.replace(" ", "")) >= 2 else ""

ANSWER_SYSTEM = """你是 Parallax 的快答助手，只依据下面的来源表回答用户的问题。

规则：
1. 只用来源表里的信息，不用自己的知识补充事实。只有当和问题相关的来源少于 4 条时，才说"知乎上讨论不多"。
2. 先用一句话直接给出核心结论，再按维度分 3–5 段展开（每段 100–200 字），讲清具体论据、适用条件或不同人群的真实体验；有分歧时写出各方观点和大致人数感（"多数""少数"），不写具体百分比。
3. 每个论断后标来源，写作 [s3]，可以连标 [s2][s5]。只能用来源表里有的编号。正文里称呼来源时说"有回答""有答主""有网页报道"，不要说"来源"。
4. 可以插入可视化组件，每个组件独占一行，一律写作 ::widget{{JSON}}（前缀固定是 ::widget，种类写在 JSON 的 kind 字段里；JSON 必须合法，键名和字符串都用英文双引号），例如 ::widget{{"kind":"stance_bar","claim":"年轻人不必急着买房"}}。最多 3 个，放在它支撑的那段之后。同一回答里组件种类不要重复，按内容挑最贴切的：来源里有关键数字 → metric 或 chart；问原理、原因 → flow；问怎么做 → steps；讲变化 → timeline；问推荐 → ranking；有两派 → stance_bar 或 compare_cards；quote_wall 只在没有更合适的组件时才用。可用组件（字段必须照写）：
   - 有明显两派：{{"kind":"stance_bar","claim":"一句能表态赞同或反对的陈述句，不是问句"}} 或 {{"kind":"compare_cards","left":{{"title":"","points":["≤4条"],"sources":["s1"]}},"right":{{…同上}}}}
   - 问题本身在问好处与坏处、值不值时才用利弊：{{"kind":"pros_cons","pros":[{{"text":"","sources":["s1"]}}],"cons":[…同上]}}
   - 怎么做：{{"kind":"steps","items":[{{"title":"","text":"","sources":["s1"]}}]}}
   - 推荐什么：{{"kind":"ranking","items":[{{"name":"具体名称"}}]}}
   - 时间变化：{{"kind":"timeline","items":[{{"label":"年份或阶段","text":"","sources":["s1"]}}]}}
   - 求证：{{"kind":"evidence_table","rows":[{{"claim":"","verdict":"属实|不实|存疑|部分属实","sources":["s1"]}}]}}
   - 原理或因果：{{"kind":"flow","nodes":[{{"id":"a","label":""}}],"edges":[{{"from":"a","to":"b","label":""}}],"sources":["s1"]}}
   - 代表性原话：{{"kind":"quote_wall","items":[{{"source":"s1","note":"这条代表什么看法"}}]}}
   - 来源里有可比的数字才用：{{"kind":"chart","type":"bar|line","title":"","unit":"","points":[{{"label":"","value":"原样抄写的数字","source":"s1"}}]}}、{{"kind":"table","columns":[""],"rows":[{{"label":"","cells":[""],"sources":["s1"]}}]}}、{{"kind":"metric","value":"","label":"","source":"s1"}}
   组件里的数字必须原样出现在所引来源里，否则会被删掉。不确定就不要放组件。
5. 不写 HTML，不写代码块，不写标题。

来源表：
{sources}"""

STANCE_PROMPT = """说法：{claim}
下面是几条知乎回答的摘要。逐条判断它对这个说法的态度：support（赞同）、oppose（反对）、none（没表态或无关）。
{items}
只输出 JSON 对象，键是编号，值是 support / oppose / none。"""

DEEP_REASON = {
    "debate": "{n} 条回答，看看它们怎么分成几派、各自凭什么",
    "review": "{n} 条回答，看看好评和槽点各落在哪",
    "pick": "{n} 条回答，看看被推荐最多的是哪几个、哪些像带货",
    "guide": "{n} 条回答，看看多数人走的是哪条路线",
}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"</?em>", "", text or "")).strip()


def _site(url: str) -> str:
    m = re.match(r"https?://([^/]+)", url or "")
    return re.sub(r"^www\.", "", m.group(1)) if m else ""


def build_sources(zhihu_lists: list[list[dict]], web: list[dict]) -> list[dict]:
    """多次知乎检索结果交错去重（保持各检索式的排序），再接全网结果。"""
    out, seen = [], set()
    for rank in range(max((len(l) for l in zhihu_lists), default=0)):
        for lst in zhihu_lists:
            if rank < len(lst) and len([s for s in out if s["kind"] == "zhihu"]) < ZHIHU_MAX:
                it = lst[rank]
                cid = str(it.get("ContentID"))
                if cid in seen or not it.get("ContentText"):
                    continue
                seen.add(cid)
                out.append({"kind": "zhihu", "cid": cid, "title": _clean(it.get("Title")), "url": it.get("Url") or "",
                            "author": it.get("AuthorName") or "", "badge": it.get("AuthorBadgeText") or "",
                            "votes": int(it.get("VoteUpCount") or 0),
                            "created_at": int(it.get("CreateTime") or it.get("EditTime") or 0),
                            "text": _clean(it.get("ContentText"))[:SOURCE_TEXT]})
    n_web = 0
    for it in web:
        url = it.get("Url") or ""
        key = _site(url) + _clean(it.get("Title"))
        if n_web >= WEB_MAX or key in seen or not it.get("ContentText"):
            continue
        seen.add(key)
        n_web += 1
        out.append({"kind": "web", "cid": str(it.get("ContentID")), "title": _clean(it.get("Title")), "url": url,
                    "author": it.get("AuthorName") or "", "badge": "", "votes": 0,
                    "created_at": int(it.get("EditTime") or 0), "site": _site(url),
                    "text": _clean(it.get("ContentText"))[:SOURCE_TEXT]})
    for i, s in enumerate(out, 1):
        s["id"] = f"s{i}"
    return out


def source_table(sources: list[dict]) -> str:
    lines = []
    for s in sources:
        year = time.strftime("%Y", time.gmtime(s["created_at"])) if s["created_at"] else "?"
        who = f"知乎 · {s['author'] or '匿名'} · {s['votes']} 赞" if s["kind"] == "zhihu" else f"网页 · {s.get('site', '')}"
        lines.append(f"[{s['id']}] {who} · {year}\n标题：{s['title']}\n摘要：{s['text']}")
    return "\n\n".join(lines)


WIDGET_LINE = re.compile(r"::\s*([A-Za-z_][A-Za-z0-9_]*)\s*")
BARE_JSON = '{"kind"'


def classify_line(head: str) -> str:
    """判断一行（可能还没写完）是不是组件行：widget / text / wait（还看不出来）。
    组件行有三种写法：::widget{…}（规范）、::stance_bar{…}（模型把种类写进前缀）、{"kind":…}（漏写前缀）。
    "::注意" 这种冒号后面不是英文单词加花括号的，仍是正文。"""
    if head.startswith(BARE_JSON):
        return "widget"
    if BARE_JSON.startswith(head):
        return "wait"
    if head == ":":
        return "wait"
    if not head.startswith("::"):
        return "text"
    m = re.match(r"::\s*([A-Za-z_][A-Za-z0-9_]*)?(\s*)", head)
    if m.end() == len(head):
        return "wait"   # 还在写冒号后的单词
    return "widget" if m.group(1) and head[m.end()] == "{" else "text"


class LineSplitter:
    """把流式文本分成"正文片段"和"组件行"。组件行独占一行，写法见 classify_line。
    行首可能是组件时先压住，直到能判断；确定是正文就立刻放出，保证打字机效果。"""

    PREFIX = "::widget"

    def __init__(self):
        self.buf = ""
        self.line_is_text = False   # 当前行已确定是正文（行首字符已放出）

    def feed(self, piece: str) -> list[tuple[str, str]]:
        out: list[tuple[str, str]] = []
        self.buf += piece
        while self.buf:
            if self.line_is_text:
                nl = self.buf.find("\n")
                if nl < 0:
                    out.append(("text", self.buf))
                    self.buf = ""
                    break
                out.append(("text", self.buf[:nl + 1]))
                self.buf = self.buf[nl + 1:]
                self.line_is_text = False
                continue
            stripped = self.buf.lstrip(" ")
            if not stripped:
                break
            nl = stripped.find("\n")
            verdict = classify_line(stripped if nl < 0 else stripped[:nl])
            if verdict == "wait" and nl < 0:
                break  # 还看不出是不是组件
            if verdict == "widget":
                nl = self.buf.find("\n")
                if nl < 0:
                    break  # 组件行没写完
                out.append(("widget", self.buf[:nl].strip()))
                self.buf = self.buf[nl + 1:]
                continue
            self.line_is_text = True
        return out

    def flush(self) -> list[tuple[str, str]]:
        rest, self.buf = self.buf, ""
        if not rest:
            return []
        if not self.line_is_text and classify_line(rest.strip()) == "widget":
            return [("widget", rest.strip())]
        return [("text", rest)]


def _repair_json(text: str) -> str:
    """修模型常见的 JSON 笔误：中文弯引号、键名漏引号（{claim": / "edges:[ / value:"…"）。只在严格解析失败后用。"""
    text = text.translate(str.maketrans({"“": '"', "”": '"', "＂": '"'}))
    return re.sub(r'([{,]\s*)"?([A-Za-z_][A-Za-z0-9_]*)"?\s*:', r'\1"\2":', text)


def parse_widget_line(line: str) -> dict | None:
    body = line.strip()
    name = None
    m = WIDGET_LINE.match(body)
    if m:
        name, body = m.group(1), body[m.end():]
    obj = extract_json(body)
    if not isinstance(obj, dict):
        obj = extract_json(_repair_json(body))
    if not isinstance(obj, dict):
        return None
    if name and name != "widget" and not obj.get("kind"):
        obj = {"kind": name, **obj}
    return obj


def clean_citations(text: str, valid: set[str]) -> str:
    return re.sub(r"\[(s\d+)\]", lambda m: m.group(0) if m.group(1) in valid else "", text)


def deep_hint(lens: str, sources: list[dict], db: Database, question: str) -> dict:
    tid = topic_id_for(question)
    row = db.one("SELECT id FROM topics WHERE id=? AND status='done'", (tid,))
    n = sum(1 for s in sources if s["kind"] == "zhihu")
    if row:
        return {"suggest": True, "lens": lens, "topic_id": row["id"], "reason": "这道题已经画好了星图"}
    if lens in DEEP_LENSES and n >= DEEP_MIN_SOURCES:
        return {"suggest": True, "lens": lens, "reason": DEEP_REASON[lens].format(n=n)}
    return {"suggest": False, "lens": lens}


class QuickRunner:
    def __init__(self, services):
        self.s = services
        self.db: Database = services.db

    # ---------------------------------------------------------------- 复用
    def find_cached(self, question: str) -> dict | None:
        row = self.db.one("SELECT * FROM quick_answers WHERE norm_title=? AND status='done' AND created_at>?"
                          " ORDER BY created_at DESC LIMIT 1", (norm_title(question), int(time.time()) - REUSE_SECONDS))
        return self.load(row["id"]) if row else None

    def load(self, qid: str) -> dict | None:
        row = self.db.one("SELECT * FROM quick_answers WHERE id=?", (qid,))
        if not row or row["status"] != "done":
            return None
        return {"id": row["id"], "question": row["question"], "route": json.loads(row["route_json"] or "{}"),
                "sources": json.loads(row["sources_json"]), "body": row["body"] or "",
                "widgets": json.loads(row["widgets_json"] or "[]"), "deep": json.loads(row["deep_json"] or "{}")}

    async def replay(self, saved: dict) -> AsyncIterator[tuple[str, dict]]:
        yield "meta", {"id": saved["id"], "question": saved["question"], "cached": True}
        yield "route", saved["route"]
        yield "sources", {"items": saved["sources"]}
        paras = saved["body"].split("\n")
        widgets = list(saved["widgets"])
        count = 0
        for p in paras:
            yield "delta", {"text": p + "\n"}
            if p.strip():
                count += 1
            while widgets and widgets[0].get("after", 0) <= count:
                yield "widget", widgets.pop(0)
        for w in widgets:
            yield "widget", w
        yield "deep", saved["deep"]
        yield "done", {"id": saved["id"]}

    async def repair(self, qid: str) -> dict | None:
        """修一条已保存的快答：正文里没被识别的组件行（旧解析器漏掉的写法）重新解析成组件，从正文里拿掉。
        没有要修的返回 None；否则返回 {"added": [...], "removed": 行数}。"""
        saved = self.load(qid)
        if not saved:
            return None
        lines = saved["body"].split("\n")
        checker = Checker(saved["sources"], saved["question"])
        widgets = [dict(w) for w in saved["widgets"]]
        kept: list[str] = []
        remap = {0: 0}          # 旧段落数 → 新段落数（组件行原来被算作段落）
        old_n = new_n = removed = 0
        added: list[dict] = []
        for line in lines:
            if line.strip() and classify_line(line.strip()) == "widget":
                removed += 1
                old_n += 1
                remap[old_n] = new_n
                raw = parse_widget_line(line)
                kind_ = (raw or {}).get("kind")
                if len(widgets) + len(added) >= MAX_WIDGETS or any(x["kind"] == kind_ for x in widgets + added):
                    continue
                w = check_widget(raw, checker)
                if w:
                    added.append({"after": new_n, **w})
                continue
            kept.append(line)
            if line.strip():
                old_n += 1
                new_n += 1
                remap[old_n] = new_n
        if not removed:
            return None
        for w in widgets:
            w["after"] = remap.get(w.get("after", 0), new_n)
        n = max([int(str(w.get("id", "w0"))[1:] or 0) for w in widgets] + [0])
        for i, w in enumerate(added, n + 1):
            w["id"] = f"w{i}"
            if w["kind"] == "stance_bar":
                w.update(await self.judge_stance(w["claim"], saved["sources"], qid))
        merged = sorted(widgets + [{"id": w.pop("id"), **w} for w in added], key=lambda w: w.get("after", 0))
        body = re.sub(r"\n{3,}", "\n\n", "\n".join(kept)).strip()
        self.db.execute("UPDATE quick_answers SET body=?, widgets_json=? WHERE id=?",
                        (body, json.dumps(merged, ensure_ascii=False), qid))
        return {"added": [w["kind"] for w in added], "removed": removed}

    # ---------------------------------------------------------------- 各步
    async def route(self, question: str, qid: str) -> dict:
        """只用大模型一路（判官太慢）。在后台跑，不挡检索与生成，结尾给深研建议用。"""
        r = None
        if self.s.llm:
            r = await _ask_llm(question, self.s.llm, qid)
        lens, conf = r if r else (DEFAULT, 0.0)
        return {"lens": lens, "name": LENSES[lens][0], "confidence": round(conf, 3), "low": conf < 0.55}

    async def search(self, question: str, qid: str) -> list[dict]:
        """原问题、核心词各一次知乎搜索，加一次全网搜索，同时发出（客户端按密钥排队）。"""
        z = self.s.zhihu
        queries = [question]
        core = core_query(question)
        if core and core != question:
            queries.append(core)

        async def safe(coro):
            try:
                return await coro
            except Exception:  # noqa: BLE001 — 单个检索失败不影响其余
                return []

        *lists, web_items = await asyncio.gather(
            *(safe(z.search(q, count=10, topic_id=qid)) for q in queries),
            safe(z.global_search(question, count=6, topic_id=qid)))
        return build_sources(lists, web_items)

    async def judge_stance(self, claim: str, sources: list[dict], qid: str) -> dict:
        zh = [s for s in sources if s["kind"] == "zhihu"]
        items = "\n".join(f"[{s['id']}] {s['text'][:240]}" for s in zh)
        try:
            out = await self.s.llm.chat_json(STANCE_PROMPT.format(claim=claim, items=items), purpose="quick_stance",
                                             max_tokens=600, timeout=30, retries=0, topic_id=qid)
        except LLMError:
            out = None
        labels = {s["id"]: (out or {}).get(s["id"]) for s in zh} if isinstance(out, dict) else {}
        counts = {k: sum(1 for v in labels.values() if v == k) for k in ("support", "oppose")}
        counts["none"] = len(zh) - counts["support"] - counts["oppose"]
        return {"pending": False, "counts": counts, "judged_by": "llm", "low": True, "failed": not labels,
                "sparse": counts["support"] + counts["oppose"] < 4,
                "items": {k: [sid for sid, v in labels.items() if v == k] for k in ("support", "oppose")}}

    # ---------------------------------------------------------------- 主流程
    async def run(self, question: str) -> AsyncIterator[tuple[str, dict]]:
        saved = self.find_cached(question)
        if saved:
            async for ev in self.replay(saved):
                yield ev
            return
        qid = "qa_" + secrets.token_hex(6)
        now = int(time.time())
        self.db.execute("INSERT INTO quick_answers(id, question, norm_title, sources_json, status, created_at)"
                        " VALUES (?,?,?,?,?,?)", (qid, question, norm_title(question), "[]", "running", now))
        yield "meta", {"id": qid, "question": question, "cached": False}
        try:
            precheck = asyncio.create_task(sensitive_check(question, self.s.judges))
            route_job = asyncio.create_task(self.route(question, qid))
            sources = await self.search(question, qid)
            if not (await precheck).allowed:
                raise _Fail("blocked", BLOCKED)
            yield "sources", {"items": sources}
            if not sources:
                raise _Fail("no_sources", "知乎上没找到相关讨论，换个问法试试？")

            checker = Checker(sources, question)
            valid = {s["id"] for s in sources}
            messages = [{"role": "system", "content": ANSWER_SYSTEM.format(sources=source_table(sources))},
                        {"role": "user", "content": question}]
            splitter = LineSplitter()
            body_parts: list[str] = []
            widgets: list[dict] = []
            stance_jobs: list[tuple[dict, asyncio.Task]] = []
            paras = 0
            dropped: list[str] = []   # 被丢弃组件的 kind，便于调提示词

            def handle(kind: str, text: str):
                nonlocal paras
                if kind == "text":
                    body_parts.append(text)
                    if text.endswith("\n"):
                        paras = sum(1 for l in "".join(body_parts).split("\n") if l.strip())
                    return "delta", {"text": text}
                raw = parse_widget_line(text)
                kind_ = str((raw or {}).get("kind") or "?")
                if len(widgets) >= MAX_WIDGETS:
                    dropped.append(kind_ + ":over")
                    return None
                if any(x["kind"] == kind_ for x in widgets):   # 同一回答里同种组件只留第一个（规格 07 §3）
                    dropped.append(kind_ + ":dup")
                    return None
                w = check_widget(raw, checker)
                if not w:
                    dropped.append(kind_)
                    return None
                w = {"id": f"w{len(widgets) + 1}", "after": paras, **w}
                widgets.append(w)
                if w["kind"] == "stance_bar":
                    stance_jobs.append((w, asyncio.create_task(self.judge_stance(w["claim"], sources, qid))))
                return "widget", dict(w)

            async for piece in self.s.llm.chat_stream(messages, purpose="quick_answer", max_tokens=2200,
                                                      first_token_timeout=15, topic_id=qid):
                for kind, text in splitter.feed(piece):
                    ev = handle(kind, text)
                    if ev:
                        yield ev
            for kind, text in splitter.flush():
                ev = handle(kind, text)
                if ev:
                    yield ev

            for w, job in stance_jobs:
                upd = await job
                w.update(upd)
                yield "widget_update", {"id": w["id"], **upd}

            route = await route_job
            yield "route", route
            deep = deep_hint(route["lens"], sources, self.db, question)
            yield "deep", deep
            body = re.sub(r"\n{3,}", "\n\n", clean_citations("".join(body_parts).strip(), valid))
            self.db.execute("UPDATE quick_answers SET route_json=?, sources_json=?, body=?, widgets_json=?,"
                            " deep_json=?, status='done' WHERE id=?",
                            (json.dumps(route, ensure_ascii=False), json.dumps(sources, ensure_ascii=False), body,
                             json.dumps(widgets, ensure_ascii=False), json.dumps(deep, ensure_ascii=False), qid))
            yield "done", {"id": qid, "dropped": dropped}
        except _Fail as e:
            self.db.execute("UPDATE quick_answers SET status='failed' WHERE id=?", (qid,))
            yield "error", {"code": e.code, "message": e.message, "fatal": True}
        except LLMError:
            self.db.execute("UPDATE quick_answers SET status='failed' WHERE id=?", (qid,))
            yield "error", {"code": "upstream_failed", "message": "模型暂时不可用，稍后再试。", "fatal": True}


class _Fail(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message
