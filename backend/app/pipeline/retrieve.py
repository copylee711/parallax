"""阶段 A：检索。检索式 × 时间片，顺序调度，去重合并，落库。见 docs/design/02-流水线与提示词.md §A。"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from ..clients.llm import LLMClient, LLMError
from ..clients.zhihu import ZhihuClient
from ..db import Database
from ..timebands import BANDS, band_of

MAX_ANSWERS = 80
MAX_SEARCHES = 30
STALL_WINDOW = 4
STALL_NEW = 3
TEXT_LIMIT = 1600
KEEP_TYPES = {"Answer", "Article"}

REWRITE_PROMPT = """议题：{topic}
为在知乎检索这个议题下的多元观点，给出 5 个检索式：
- 2 个贴近原问题的不同问法
{slanted}
- 1 个只含 2–3 个核心名词的短检索式
每个不超过 16 个字，不要加引号或标点。只输出 JSON 数组。"""
# 两条"偏向"检索式按透镜换说法（规格 06 §5）：争鸣要正反两方，口碑要好评和槽点
SLANTED = {
    "debate": "- 1 个偏向正方立场的常见说法\n- 1 个偏向反方立场的常见说法",
    "guide": "- 1 个偏向经验总结的说法（如“XX 心得”“XX 路线”）\n- 1 个偏向避坑的说法（如“XX 踩过的坑”“XX 不要做什么”）",
    "pick": "- 1 个偏向推荐的说法（如“XX 值得买吗”“XX 推荐”）\n- 1 个偏向劝退、踩坑的说法（如“XX 不推荐”“XX 踩坑”）",
    "review": "- 1 个偏向好评的常见说法（如“XX 好在哪”）\n- 1 个偏向差评、槽点的常见说法（如“XX 有哪些缺点”）",
}

Emit = Callable[[str, dict], Awaitable[None]]


def norm_title(question: str) -> str:
    return re.sub(r"[\s\W_]+", "", question).lower()


def topic_id_for(question: str) -> str:
    return "t_" + hashlib.sha256(norm_title(question).encode()).hexdigest()[:10]


@dataclass
class Arm:
    query_idx: int
    query: str
    band: str

    @property
    def name(self) -> str:
        return f"q{self.query_idx}|{self.band}"


@dataclass
class RetrievedAnswer:
    content_id: str
    type: str
    title: str
    url: str
    author: str
    badge: str
    authority: int
    votes: int
    comments: int
    created_at: int
    texts: list[str] = field(default_factory=list)
    arrival: int = 0  # 第几轮检索首次带回（饱和度曲线用）

    @property
    def text(self) -> str:
        return "\n".join(self.texts)[:TEXT_LIMIT]

    @property
    def band(self) -> str | None:
        return band_of(self.created_at)


@dataclass
class Retrieval:
    queries: list[str]
    answers: dict[str, RetrievedAnswer]
    rounds: list[dict]
    stop_reason: str = "exhausted"  # max_answers | max_searches | stalled | exhausted

    @property
    def saturated(self) -> bool:
        return self.stop_reason == "stalled"

    @property
    def searches_used(self) -> int:
        return sum(1 for r in self.rounds if not r.get("cached"))


def plan_arms(queries: list[str]) -> list[Arm]:
    """固定顺序：原问题的全部时间片 → 其余检索式的 recent → 其余检索式按时间片轮转。"""
    arms = [Arm(0, queries[0], b.label) for b in BANDS]
    arms += [Arm(i, q, "recent") for i, q in enumerate(queries) if i > 0]
    for b in BANDS:
        if b.label == "recent":
            continue
        arms += [Arm(i, q, b.label) for i, q in enumerate(queries) if i > 0]
    return arms


async def rewrite_queries(topic: str, llm: LLMClient, topic_id: str | None = None, lens: str = "debate") -> list[str]:
    queries = [topic.strip()]
    try:
        out = await llm.chat_json(REWRITE_PROMPT.format(topic=topic, slanted=SLANTED.get(lens, SLANTED["debate"])), purpose="rewrite", max_tokens=300,
                                  timeout=30, topic_id=topic_id)
    except LLMError:
        out = []
    for q in out if isinstance(out, list) else []:
        q = re.sub(r"[\"'“”‘’《》]", "", str(q)).strip()
        if q and q not in queries and len(q) <= 30:
            queries.append(q)
    return queries[:6]


def _to_answer(item: dict) -> RetrievedAnswer:
    return RetrievedAnswer(
        content_id=str(item.get("ContentID")), type=str(item.get("ContentType", "")).lower(),
        title=item.get("Title") or "", url=item.get("Url") or "", author=item.get("AuthorName") or "",
        badge=item.get("AuthorBadgeText") or "", authority=int(item.get("AuthorityLevel") or 0),
        votes=int(item.get("VoteUpCount") or 0), comments=int(item.get("CommentCount") or 0),
        created_at=int(item.get("CreateTime") or item.get("EditTime") or 0),
        texts=[item.get("ContentText") or ""],
    )


OnNew = Callable[[list[RetrievedAnswer]], Awaitable[None]]


async def retrieve(topic: str, *, zhihu: ZhihuClient, llm: LLMClient, db: Database, topic_id: str | None = None,
                   queries: list[str] | None = None, max_answers: int = MAX_ANSWERS,
                   max_searches: int = MAX_SEARCHES, emit: Emit | None = None,
                   on_new: OnNew | None = None, resume: Retrieval | None = None,
                   extra_arms: int = 0) -> Retrieval:
    """on_new：每个臂结束后收到本轮新增的回答，用于与抽主张流水式衔接。

    resume + extra_arms：回补检索（02 §C）。接着上次的结果，跳过已跑过的臂再跑最多 extra_arms 个；
    此时不看回答数上限与停滞条件，搜索预算放宽 extra_arms 次。
    """
    topic_id = topic_id or topic_id_for(topic)
    if resume is not None:
        queries = resume.queries
        answers = dict(resume.answers)
        rounds = list(resume.rounds)
        max_searches += extra_arms
    else:
        queries = queries or await rewrite_queries(topic, llm, topic_id)
        answers, rounds = {}, []
    done_arms = {r["arm"] for r in rounds}
    stop_reason = "exhausted"
    ran = 0
    for arm in plan_arms(queries):
        if arm.name in done_arms:
            continue
        if resume is not None and ran >= extra_arms:
            stop_reason = resume.stop_reason
            break
        if sum(1 for r in rounds if not r["cached"]) >= max_searches:
            stop_reason = "max_searches"
            break
        if resume is None:
            if len(answers) >= max_answers:
                stop_reason = "max_answers"
                break
            recent_new = [r["new"] for r in rounds[-STALL_WINDOW:]]
            if len(rounds) >= 6 and len(recent_new) == STALL_WINDOW and sum(recent_new) <= STALL_NEW:
                stop_reason = "stalled"
                break
        ran += 1
        band = next(b for b in BANDS if b.label == arm.band)
        ttl = 86400 if band.label == "recent" else 30 * 86400
        items, cached = await zhihu.search_meta(arm.query, count=10, sort_by=band.sort_by, ttl=ttl,
                                                topic_id=topic_id)
        new = 0
        fresh: list[RetrievedAnswer] = []
        for it in items:
            if it.get("ContentType") not in KEEP_TYPES:
                continue
            cid = str(it.get("ContentID"))
            text = it.get("ContentText") or ""
            if cid not in answers:
                answers[cid] = _to_answer(it)
                answers[cid].arrival = len(rounds)
                fresh.append(answers[cid])
                new += 1
            elif text and text not in answers[cid].texts:
                answers[cid].texts.append(text)
        rounds.append({"arm": arm.name, "query": arm.query, "returned": len(items), "new": new, "cached": cached})
        if emit:
            await emit("search", {"arm": arm.name, "query": arm.query, "returned": len(items), "new": new,
                                  "total_answers": len(answers)})
        if on_new and fresh:
            await on_new(fresh)
    _store(db, topic_id, answers)
    return Retrieval(queries=queries, answers=answers, rounds=rounds, stop_reason=stop_reason)


def _store(db: Database, topic_id: str, answers: dict[str, RetrievedAnswer]) -> None:
    for a in answers.values():
        db.execute(
            "INSERT OR REPLACE INTO answers(topic_id, content_id, type, title, url, author, badge, authority, votes,"
            " comments, created_at, texts_json, band) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (topic_id, a.content_id, a.type, a.title, a.url, a.author, a.badge, a.authority, a.votes, a.comments,
             a.created_at, json.dumps(a.texts, ensure_ascii=False), a.band),
        )
