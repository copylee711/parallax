"""一次完整分析：路由（规格 06 §3）→ A 检索 → B 抽主张（与检索流水式衔接）→ C 规范命题 → D 立场 → E 阵营 → 组装。

阶段 G（事实核查）与 H（时间检验）在 M2/M3 接入；接入前结果里 check 为 null、predictions 为空。
"""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Awaitable, Callable

from ..clients.llm import LLMError
from ..clients.zhihu import QuotaExhausted, ZhihuError
from ..services import Services
from .analyze import AnswerMeta, analyze
from .answer import answer_card, compose_card
from .compose import build_guide_result, build_pick_result, build_review_result
from .guide import analyze_guide, detect_ads, guide_candidates, normalize_guide
from .pick import analyze_pick, normalize_options, pick_candidates
from .review import analyze_review, normalize_aspects, review_candidates
from .claims import ClaimExtractor, store_claims
from .compose import build_result, dumps, excerpt, name_and_argue
from .curate import curate
from .propositions import MIN_PROPS, claims_in_order, normalize, store_propositions
from .retrieve import RetrievedAnswer, retrieve, rewrite_queries
from .route import Route, route, user_route
from .stance import judge_matrix, store_stances

Emit = Callable[[str, dict], Awaitable[None]]
# 已接入流水线的透镜；路由到其他透镜的题目先按争鸣画，路由结果照样记下（规格 06 §8）
IMPLEMENTED = ("debate", "review", "guide", "pick")
MIN_RELEVANT = 8           # 相关回答太少就不画图
BACKFILL_ARMS = 6          # 命题太少时回补的检索臂数（02 §C）
ANSWER_EVENTS_PER_ROUND = 6  # 回答卡片事件节流

STAGE_LABEL = {
    "rewrite": "正在想该怎么搜", "retrieve": "正在知乎检索", "claims": "正在读每个回答的观点",
    "propositions": "正在归纳命题", "stance": "两位判官正在判断立场", "camps": "正在划分阵营",
    "compose": "正在画图",
}


class PipelineError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


async def run_pipeline(topic_id: str, question: str, *, source: str, services: Services, emit: Emit,
                       created_at: int | None = None, lens: str | None = None) -> dict:
    s = services
    if not (s.zhihu and s.llm and s.judges):
        raise PipelineError("upstream_failed", "分析服务暂时不可用，请稍后再试。")
    created_at = created_at or int(time.time())
    session = str(uuid.uuid4())

    async def stage(name: str, state: str) -> None:
        await emit("stage", {"stage": name, "state": state, "label": STAGE_LABEL[name]})

    try:
        # 路由与改写检索式同属"想想怎么搜"这一步
        await stage("rewrite", "start")
        rt: Route = user_route(lens) if lens else await route(question, llm=s.llm, judges=s.judges, topic_id=topic_id)
        applied = rt.lens if rt.lens in IMPLEMENTED else "debate"
        await emit("route", {**rt.to_json(), "applied": applied})
        queries = await rewrite_queries(question, s.llm, topic_id, lens=applied)
        await stage("rewrite", "done")

        # A2–A3 检索，同时把新回答交给抽主张
        async def on_claims(done: int, total: int, count: int) -> None:
            await emit("claims", {"done": done, "total": total, "claim_count": count})

        extractor = ClaimExtractor(question, s.llm, topic_id=topic_id, session=session,
                                   concurrency=s.settings.llm_concurrency, on_progress=on_claims, lens=applied)

        async def on_new(fresh: list[RetrievedAnswer]) -> None:
            for a in fresh:
                extractor.submit(a.content_id, a.text)
            for a in sorted(fresh, key=lambda a: -a.votes)[:ANSWER_EVENTS_PER_ROUND]:
                await emit("answer", {"id": a.content_id, "author": a.author, "badge": a.badge, "votes": a.votes,
                                      "year": time.gmtime(a.created_at + 8 * 3600).tm_year if a.created_at else None,
                                      "excerpt": excerpt(a, 80), "band": a.band})

        await stage("retrieve", "start")
        await stage("claims", "start")
        retrieval = await retrieve(question, zhihu=s.zhihu, llm=s.llm, db=s.db, topic_id=topic_id, queries=queries,
                                   emit=emit, on_new=on_new)
        await stage("retrieve", "done")

        # B 抽主张收尾
        results = await extractor.wait()
        store_claims(s.db, topic_id, results)
        await stage("claims", "done")
        relevant = [cid for cid in retrieval.answers if results.get(cid)]
        if len(relevant) < MIN_RELEVANT:
            raise PipelineError("too_few", "知乎上关于这个问题的讨论太少，画不出地图。换个更常见的问法试试？")

        # C 规范命题（口碑透镜：归成方面；归不出来就退回争鸣，用同一批主张重新归并）
        await stage("propositions", "start")
        claims = claims_in_order(results)
        asp = None
        gnodes = None
        opts = None
        if applied == "review":
            asp = await normalize_aspects(question, claims, s.llm, topic_id=topic_id, session=session)
        elif applied == "guide":
            gnodes = await normalize_guide(question, claims, s.llm, topic_id=topic_id, session=session)
        elif applied == "pick":
            opts = await normalize_options(question, claims, s.llm, topic_id=topic_id, session=session)
        if applied in ("review", "guide", "pick") and asp is None and gnodes is None and opts is None:
            applied = "debate"
            await emit("route", {**rt.to_json(), "applied": applied})
        special = asp.norm if asp else gnodes.norm if gnodes else opts.norm if opts else None
        norm = special or await normalize(question, claims, s.llm, topic_id=topic_id, session=session)
        if special is None and len(norm.propositions) < MIN_PROPS:
            # 02 §C：命题太少，回到检索再跑 6 个臂，对新回答抽主张，重做归并。只回补一次。
            await stage("propositions", "done")
            await stage("retrieve", "start")
            retrieval = await retrieve(question, zhihu=s.zhihu, llm=s.llm, db=s.db, topic_id=topic_id, emit=emit,
                                       on_new=on_new, resume=retrieval, extra_arms=BACKFILL_ARMS)
            await stage("retrieve", "done")
            results = await extractor.wait()
            store_claims(s.db, topic_id, results)
            relevant = [cid for cid in retrieval.answers if results.get(cid)]
            await stage("propositions", "start")
            claims = claims_in_order(results)
            norm = await normalize(question, claims, s.llm, topic_id=topic_id, session=session)
        if len(norm.propositions) < 3:
            raise PipelineError("too_few", "回答里的观点太分散，归纳不出可以比较的命题。")
        store_propositions(s.db, topic_id, claims, norm)
        await emit("propositions", {"items": [{"id": p.id, "text": p.text, "type": p.type} for p in norm.propositions]})
        await stage("propositions", "done")

        # D 立场矩阵
        await stage("stance", "start")

        async def on_stance(done: int, total: int) -> None:
            await emit("stance", {"done": done, "total": total})

        texts = {cid: retrieval.answers[cid].text for cid in relevant}
        matrix = await judge_matrix(texts, norm.propositions, s.judges, topic_id=topic_id, on_progress=on_stance)
        store_stances(s.db, topic_id, matrix)
        await stage("stance", "done")
        labels = {cid: {pid: c.label for pid, c in cells.items()} for cid, cells in matrix.items()}
        conf = {cid: {pid: c.confidence for pid, c in cells.items()} for cid, cells in matrix.items()}
        decided = sum(1 for cells in matrix.values() for c in cells.values() if c.label != "uncertain")
        if decided == 0:
            raise PipelineError("upstream_failed", "立场判官暂时没有响应，请稍后再试。")

        if opts is not None:
            return await finish_pick(topic_id=topic_id, question=question, source=source, created_at=created_at,
                                     retrieval=retrieval, relevant=relevant, claims=claims, opts=opts, labels=labels,
                                     conf=conf, rt=rt, services=s, emit=emit, stage=stage, session=session)
        if gnodes is not None:
            return await finish_guide(topic_id=topic_id, question=question, source=source, created_at=created_at,
                                      retrieval=retrieval, relevant=relevant, claims=claims, nodes=gnodes, labels=labels,
                                      conf=conf, rt=rt, services=s, emit=emit, stage=stage, session=session)
        if asp is not None:
            return await finish_review(topic_id=topic_id, question=question, source=source, created_at=created_at,
                                       retrieval=retrieval, relevant=relevant, claims=claims, asp=asp, labels=labels,
                                       conf=conf, rt=rt, services=s, emit=emit, stage=stage, session=session)

        # E 阵营、共识、分歧
        await stage("camps", "start")
        meta = {cid: AnswerMeta(cid, retrieval.answers[cid].authority, retrieval.answers[cid].votes) for cid in relevant}
        prop_ids = [p.id for p in norm.propositions]
        texts_by_id = {p.id: p.text for p in norm.propositions}
        analysis = analyze(relevant, prop_ids, labels, conf, meta, texts_by_id)
        # 02 §E.8b 精选：合并重复分歧、剔除万金油共识；失败则沿用不精选的结果
        picked = await curate(question, analysis.consensus_candidates, analysis.crux_candidates, texts_by_id, s.llm,
                              topic_id=topic_id, session=session)
        if picked:
            analysis = analyze(relevant, prop_ids, labels, conf, meta, texts_by_id,
                               pick_consensus=picked[0], pick_cruxes=picked[1])
        for cid, camp in analysis.answer_camp.items():
            s.db.execute("UPDATE answers SET camp=? WHERE topic_id=? AND content_id=?", (camp, topic_id, cid))
        for pid, st in analysis.props.items():
            s.db.execute("UPDATE propositions SET bridging=?, divisiveness=?, stats_json=? WHERE topic_id=? AND id=?",
                         (st["bridging"], st["divisiveness"], json.dumps(st, ensure_ascii=False), topic_id, pid))
        await emit("camps", {"camps": analysis.camps, "sample_ok": analysis.sample_ok})
        await stage("camps", "done")

        # 主图先出（02 §L）：分歧先用命题原文作标题，命名与论证随后补上
        common = dict(topic_id=topic_id, question=question, source=source, created_at=created_at,
                      retrieval=retrieval, relevant=relevant, claims=claims, norm=norm, labels=labels, analysis=analysis)
        draft = build_result(finished_at=int(time.time()), naming={}, **common)
        draft.update(lens="debate", route={**rt.to_json(), "applied": "debate"})
        # 草稿整份存库，前端收到 partial 后用 GET /api/topics/{id} 取来画主图（status 仍是 running）
        s.db.execute("UPDATE topics SET result_json=? WHERE id=?", (dumps(draft), topic_id))
        await emit("partial", {"consensus": draft["consensus"], "cruxes": draft["cruxes"]})

        # E1 命名与论证 + 组装
        await stage("compose", "start")
        prop_text = {p.id: p.text for p in norm.propositions}
        # 命名论证与答案卡互不依赖，一起跑
        naming, card = await asyncio.gather(
            name_and_argue(question, analysis, prop_text, retrieval.answers, s.llm, topic_id=topic_id, session=session),
            answer_card(question, analysis, prop_text, labels, retrieval.answers, relevant, s.llm,
                        topic_id=topic_id, session=session))
        result = build_result(finished_at=int(time.time()), naming=naming, **common)
        result.update(answer_card=card, lens="debate", route={**rt.to_json(), "applied": "debate"})
        await stage("compose", "done")
        return result
    except QuotaExhausted as e:
        raise PipelineError("quota_exhausted", "今天的知乎检索额度用完了，明天再来，或者先看看已经画好的议题。") from e
    except ZhihuError as e:
        raise PipelineError("upstream_failed", "知乎检索暂时不可用，请稍后再试。") from e
    except LLMError as e:
        raise PipelineError("upstream_failed", "分析用的大模型暂时不可用，请稍后再试。") from e


async def finish_review(*, topic_id, question, source, created_at, retrieval, relevant, claims, asp, labels, conf, rt,
                        services: Services, emit: Emit, stage, session) -> dict:
    """口碑透镜的 E 段与组装（规格 06 §4.2、02 §R）：各方面好评率、两极方面、口碑温度与漂移、答案卡。"""
    s = services
    await stage("camps", "start")
    ra = analyze_review(asp, relevant, labels, conf, retrieval.answers)
    for pid, st in ra.props.items():
        s.db.execute("UPDATE propositions SET stats_json=? WHERE topic_id=? AND id=?",
                     (json.dumps(st, ensure_ascii=False), topic_id, pid))
    await emit("camps", {"camps": [], "sample_ok": len(relevant) >= 20})
    await stage("camps", "done")
    common = dict(topic_id=topic_id, question=question, source=source, created_at=created_at, retrieval=retrieval,
                  relevant=relevant, claims=claims, asp=asp, labels=labels, ra=ra)
    route_json = {**rt.to_json(), "applied": "review"}
    draft = build_review_result(finished_at=int(time.time()), card=[], **common)
    draft["route"] = route_json
    s.db.execute("UPDATE topics SET result_json=? WHERE id=?", (dumps(draft), topic_id))
    await emit("partial", {"consensus": [], "cruxes": []})

    await stage("compose", "start")
    prop_text = {p.id: p.text for p in asp.norm.propositions}
    card = await compose_card(question, review_candidates(ra, prop_text), ra.props, labels, retrieval.answers, relevant,
                              s.llm, topic_id=topic_id, session=session)
    result = build_review_result(finished_at=int(time.time()), card=card, **common)
    result["route"] = route_json
    await stage("compose", "done")
    return result


async def finish_guide(*, topic_id, question, source, created_at, retrieval, relevant, claims, nodes, labels, conf, rt,
                       services: Services, emit: Emit, stage, session) -> dict:
    """攻略透镜的 E 段与组装（规格 06 §4.3、02 §S）：软广识别、节点统计、关系连线、主航道、答案卡。"""
    s = services
    await stage("camps", "start")
    ads = await detect_ads({cid: retrieval.answers[cid].text for cid in relevant}, s.judges)
    ga = analyze_guide(nodes, claims, relevant, labels, conf, retrieval.answers, ads)
    for pid, st in ga.props.items():
        s.db.execute("UPDATE propositions SET stats_json=? WHERE topic_id=? AND id=?",
                     (json.dumps(st, ensure_ascii=False), topic_id, pid))
    await emit("camps", {"camps": [], "sample_ok": len(relevant) >= 20})
    await stage("camps", "done")
    common = dict(topic_id=topic_id, question=question, source=source, created_at=created_at, retrieval=retrieval,
                  relevant=relevant, claims=claims, nodes=nodes, labels=labels, ga=ga)
    route_json = {**rt.to_json(), "applied": "guide"}
    draft = build_guide_result(finished_at=int(time.time()), card=[], **common)
    draft["route"] = route_json
    s.db.execute("UPDATE topics SET result_json=? WHERE id=?", (dumps(draft), topic_id))
    await emit("partial", {"consensus": [], "cruxes": []})

    await stage("compose", "start")
    card = await compose_card(question, guide_candidates(ga, nodes), ga.props, labels, retrieval.answers, relevant,
                              s.llm, topic_id=topic_id, session=session)
    result = build_guide_result(finished_at=int(time.time()), card=card, **common)
    result["route"] = route_json
    await stage("compose", "done")
    return result


async def finish_pick(*, topic_id, question, source, created_at, retrieval, relevant, claims, opts, labels, conf, rt,
                      services: Services, emit: Emit, stage, session) -> dict:
    """推荐透镜的 E 段与组装（规格 06 §4.4、02 §P）：软广识别、推荐榜、争议与劝退、条件、答案卡。"""
    s = services
    await stage("camps", "start")
    ads = await detect_ads({cid: retrieval.answers[cid].text for cid in relevant}, s.judges)
    pa = analyze_pick(opts, claims, relevant, labels, conf, retrieval.answers, ads)
    for pid, st in pa.props.items():
        s.db.execute("UPDATE propositions SET stats_json=? WHERE topic_id=? AND id=?",
                     (json.dumps(st, ensure_ascii=False), topic_id, pid))
    await emit("camps", {"camps": [], "sample_ok": len(relevant) >= 20})
    await stage("camps", "done")
    common = dict(topic_id=topic_id, question=question, source=source, created_at=created_at, retrieval=retrieval,
                  relevant=relevant, claims=claims, opts=opts, labels=labels, pa=pa)
    route_json = {**rt.to_json(), "applied": "pick"}
    draft = build_pick_result(finished_at=int(time.time()), card=[], **common)
    draft["route"] = route_json
    s.db.execute("UPDATE topics SET result_json=? WHERE id=?", (dumps(draft), topic_id))
    await emit("partial", {"consensus": [], "cruxes": []})

    await stage("compose", "start")
    card = await compose_card(question, pick_candidates(pa), pa.props, labels, retrieval.answers, relevant,
                              s.llm, topic_id=topic_id, session=session)
    result = build_pick_result(finished_at=int(time.time()), card=card, **common)
    result["route"] = route_json
    await stage("compose", "done")
    return result
