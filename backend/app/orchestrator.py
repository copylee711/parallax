"""编排器：每个议题一个后台任务；事件写入 events 表并唤醒订阅者，SSE 可按 seq 续传。见 01 §4。"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import defaultdict
from typing import AsyncIterator

from .pipeline.compose import dumps
from .pipeline.retrieve import norm_title, topic_id_for
from .pipeline.run import PipelineError, run_pipeline
from .services import Services

log = logging.getLogger("parallax.orchestrator")

PIPELINE_VERSION = "m1.0"
REUSE_SECONDS = 24 * 3600
MAX_PARALLEL = 2
KEEPALIVE_SECONDS = 15
TERMINAL = {"done", "error"}


class Orchestrator:
    def __init__(self, services: Services, *, max_parallel: int = MAX_PARALLEL, runner=run_pipeline):
        self.s = services
        self.db = services.db
        self._runner = runner
        self._slots = asyncio.Semaphore(max_parallel)
        self._tasks: dict[str, asyncio.Task] = {}
        self._cond: dict[str, asyncio.Condition] = defaultdict(asyncio.Condition)
        self._seq: dict[str, int] = {}
        self._ver: dict[str, int] = defaultdict(int)  # 每发一个事件加 1，订阅者据此判断是否需要等待

    # ---- 启动与关闭 ----
    def recover(self) -> None:
        """进程重启时，把没跑完的议题标为失败，用户重新提交即可重跑。"""
        self.db.execute("UPDATE topics SET status='failed', error='服务重启，分析被中断，请重新提交。'"
                        " WHERE status IN ('queued','running')")

    async def aclose(self) -> None:
        for t in self._tasks.values():
            t.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    # ---- 提交 ----
    def find_reusable(self, question: str) -> dict | None:
        tid = topic_id_for(question)
        row = self.db.one("SELECT id, status, created_at, pipeline_version FROM topics WHERE id=?", (tid,))
        if not row:
            return None
        if row["status"] in ("queued", "running"):
            return {"topic_id": tid, "status": row["status"], "cached": True}
        if (row["status"] == "done" and row["pipeline_version"] == PIPELINE_VERSION
                and time.time() - row["created_at"] < REUSE_SECONDS):
            return {"topic_id": tid, "status": "done", "cached": True}
        return None

    def submit(self, question: str, source: str = "user", *, force: bool = False, precheck=None,
               lens: str | None = None) -> dict:
        """force=True 时跳过 24 小时复用（命令行调参用；正在跑的议题仍然复用）。

        lens：用户指定的透镜（规格 06 §3），不给就自动路由。
        precheck：可选的异步检查，返回 None 放行，返回一句话则以 blocked 失败。放在后台任务里做，
        让提交接口立刻返回、页面马上进入"分析中"（模型审核要几秒，判官 451 时还要再换一个）。"""
        reuse = self.find_reusable(question)
        if reuse and (not force or reuse["status"] in ("queued", "running")):
            return reuse
        tid = topic_id_for(question)
        now = int(time.time())
        # 旧结果或失败的结果：清掉中间数据，重新分析
        for table in ("answers", "claims", "propositions", "stances", "events"):
            self.db.execute(f"DELETE FROM {table} WHERE topic_id=?", (tid,))
        self.db.execute(
            "INSERT OR REPLACE INTO topics(id, question, norm_title, status, source, created_at, finished_at,"
            " result_json, error, pipeline_version) VALUES (?,?,?,?,?,?,NULL,NULL,NULL,?)",
            (tid, question, norm_title(question), "queued", source, now, PIPELINE_VERSION))
        self._seq[tid] = 0
        self._tasks[tid] = asyncio.create_task(self._run(tid, question, source, now, precheck, lens))
        return {"topic_id": tid, "status": "queued", "cached": False}

    async def wait(self, topic_id: str) -> None:
        task = self._tasks.get(topic_id)
        if task:
            await asyncio.shield(task)

    async def _run(self, tid: str, question: str, source: str, created_at: int, precheck=None,
                   lens: str | None = None) -> None:
        try:
            if precheck:
                reason = await precheck()
                if reason:
                    await self._fail(tid, "blocked", reason)
                    return
            async with self._slots:
                self.db.execute("UPDATE topics SET status='running' WHERE id=?", (tid,))
                extra = {"lens": lens} if lens else {}
                result = await self._runner(tid, question, source=source, services=self.s,
                                            emit=lambda t, d: self.emit(tid, t, d), created_at=created_at, **extra)
            self.db.execute("UPDATE topics SET status='done', finished_at=?, result_json=?, error=NULL WHERE id=?",
                            (int(time.time()), dumps(result), tid))
            await self.emit(tid, "done", {"topic_id": tid})
        except PipelineError as e:
            # 界面只给友好文案，底层原因（哪个供应商、什么状态码）写进日志，方便排查
            log.warning("analysis %s failed: %s: %s", tid, e.code, e.__cause__ or e.message)
            await self._fail(tid, e.code, e.message)
        except asyncio.CancelledError:
            self.db.execute("UPDATE topics SET status='failed', error='分析被中断' WHERE id=?", (tid,))
            raise
        except Exception:  # noqa: BLE001 — 任何意外都要落成失败状态并通知前端
            log.exception("analysis %s crashed", tid)
            await self._fail(tid, "internal", "分析过程出了点问题，请稍后再试。")
        finally:
            self._tasks.pop(tid, None)

    async def _fail(self, tid: str, code: str, message: str) -> None:
        self.db.execute("UPDATE topics SET status='failed', finished_at=?, error=? WHERE id=?",
                        (int(time.time()), json.dumps({"code": code, "message": message}, ensure_ascii=False), tid))
        await self.emit(tid, "error", {"code": code, "message": message, "fatal": True})

    # ---- 事件 ----
    async def emit(self, tid: str, type_: str, payload: dict) -> None:
        if tid not in self._seq:
            row = self.db.one("SELECT MAX(seq) AS m FROM events WHERE topic_id=?", (tid,))
            self._seq[tid] = int(row["m"] or 0) if row else 0
        self._seq[tid] += 1
        self.db.execute("INSERT INTO events(topic_id, seq, type, payload_json, created_at) VALUES (?,?,?,?,?)",
                        (tid, self._seq[tid], type_, json.dumps(payload, ensure_ascii=False), int(time.time())))
        self._ver[tid] += 1
        cond = self._cond[tid]
        async with cond:
            cond.notify_all()

    def events_after(self, tid: str, cursor: int) -> list[dict]:
        rows = self.db.query("SELECT seq, type, payload_json FROM events WHERE topic_id=? AND seq>? ORDER BY seq",
                             (tid, cursor))
        return [{"seq": r["seq"], "type": r["type"], "data": json.loads(r["payload_json"])} for r in rows]

    async def stream(self, tid: str, cursor: int = 0) -> AsyncIterator[dict | None]:
        """依次产出事件；None 表示保活。遇到 done 或致命 error 结束。"""
        while True:
            ver = self._ver[tid]
            events = self.events_after(tid, cursor)
            for ev in events:
                cursor = ev["seq"]
                yield ev
                if ev["type"] == "done" or (ev["type"] == "error" and ev["data"].get("fatal")):
                    return
            row = self.db.one("SELECT status FROM topics WHERE id=?", (tid,))
            if not row or (row["status"] in ("done", "failed") and tid not in self._tasks and not events):
                return
            cond = self._cond[tid]
            try:
                async with cond:
                    if self._ver[tid] == ver:  # 查询之后没有新事件才等待，避免漏掉
                        await asyncio.wait_for(cond.wait(), KEEPALIVE_SECONDS)
            except asyncio.TimeoutError:
                yield None
