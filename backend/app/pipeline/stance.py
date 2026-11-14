"""阶段 D：立场矩阵（回答 × 命题），双判官合议。见 docs/design/02-流水线与提示词.md §D。"""
from __future__ import annotations

import asyncio
import json

from ..clients.judges import Cell, JudgePanel
from ..db import Database
from .propositions import Proposition

# 判官客户端内部已按判官限制并发；这里再限制同时在途的回答数，避免一次排上几百个请求
ANSWER_CONCURRENCY = 16  # 02 §L：6 时大模型判官成为瓶颈


async def judge_matrix(texts: dict[str, str], props: list[Proposition], panel: JudgePanel, *,
                       topic_id: str | None = None, on_progress=None) -> dict[str, dict[str, Cell]]:
    """texts: content_id -> 回答文本。返回 content_id -> {proposition_id -> Cell}。"""
    pmap = {p.id: p.text for p in props}
    sem = asyncio.Semaphore(ANSWER_CONCURRENCY)
    matrix: dict[str, dict[str, Cell]] = {}

    async def one(cid: str, text: str) -> None:
        async with sem:
            matrix[cid] = await panel.judge(text, pmap, topic_id)
        if on_progress:
            await on_progress(len(matrix), len(texts))

    await asyncio.gather(*(one(cid, t) for cid, t in texts.items()))
    return matrix


def store_stances(db: Database, topic_id: str, matrix: dict[str, dict[str, Cell]]) -> None:
    db.execute("DELETE FROM stances WHERE topic_id=?", (topic_id,))
    for cid, cells in matrix.items():
        for pid, cell in cells.items():
            db.execute(
                "INSERT INTO stances(topic_id, content_id, proposition_id, label, confidence, judges_json)"
                " VALUES (?,?,?,?,?,?)",
                (topic_id, cid, pid, cell.label, cell.confidence,
                 json.dumps({"raw": cell.raw, "low": cell.low_confidence}, ensure_ascii=False)),
            )
