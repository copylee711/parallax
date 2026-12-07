import asyncio

import httpx
import pytest

from app.main import RateLimiter, app
from app.orchestrator import Orchestrator
from app.pipeline.run import PipelineError


class FakeServices:
    def __init__(self, db, accepting=True):
        self.db = db
        self.judges = None
        self.accepting = accepting

    async def status(self):
        return {"accepting": self.accepting}


def fake_result(tid, question):
    return {"id": tid, "question": question, "status": "done", "summary": {"answer_count": 2},
            "answers": [
                {"id": "a1", "authority": 1, "votes": 5, "stances": {"p1": 1}},
                {"id": "a2", "authority": 3, "votes": 1, "stances": {"p1": -1, "p2": 1}},
                {"id": "a3", "authority": 2, "votes": 9, "stances": {}},
            ], "timeline": {"bands": [], "predictions": []}}


def make_runner(gate: asyncio.Event | None = None, fail: PipelineError | None = None):
    async def runner(tid, question, *, source, services, emit, created_at):
        await emit("stage", {"stage": "retrieve", "state": "start", "label": "检索"})
        if gate:
            await gate.wait()
        if fail:
            raise fail
        await emit("stage", {"stage": "retrieve", "state": "done", "label": "检索"})
        return fake_result(tid, question)
    return runner


@pytest.fixture
def client_factory(db):
    def make(runner, accepting=True):
        services = FakeServices(db, accepting)
        orch = Orchestrator(services, runner=runner)
        app.state.services, app.state.orch, app.state.limiter = services, orch, RateLimiter()
        c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t")
        return c, orch

    return make


async def test_submit_run_and_fetch(client_factory):
    c, orch = client_factory(make_runner())
    r = await c.post("/api/topics", json={"question": "考研 还是 工作？"})
    body = r.json()
    assert r.status_code == 200 and body["ok"] and body["data"]["cached"] is False
    tid = body["data"]["topic_id"]
    await orch.wait(tid)
    got = (await c.get(f"/api/topics/{tid}")).json()["data"]
    assert got["status"] == "done" and got["summary"]["answer_count"] == 2
    # 24 小时内同一议题复用，不计入限流
    again = (await c.post("/api/topics", json={"question": "考研还是工作"})).json()["data"]
    assert again == {"topic_id": tid, "status": "done", "cached": True}


async def test_stream_replays_from_cursor(client_factory):
    c, orch = client_factory(make_runner())
    tid = (await c.post("/api/topics", json={"question": "议题甲"})).json()["data"]["topic_id"]
    await orch.wait(tid)
    text = (await c.get(f"/api/topics/{tid}/stream")).text
    assert "event: stage" in text and text.strip().endswith('data: {"topic_id": "%s"}' % tid)
    ids = [int(line[4:]) for line in text.splitlines() if line.startswith("id: ")]
    assert ids == [1, 2, 3]
    tail = (await c.get(f"/api/topics/{tid}/stream?cursor=2")).text
    assert [l for l in tail.splitlines() if l.startswith("id: ")] == ["id: 3"]


async def test_stream_waits_for_live_events(client_factory):
    gate = asyncio.Event()
    c, orch = client_factory(make_runner(gate))
    tid = (await c.post("/api/topics", json={"question": "议题乙"})).json()["data"]["topic_id"]

    async def release():
        await asyncio.sleep(0.05)
        gate.set()

    asyncio.create_task(release())
    text = (await asyncio.wait_for(c.get(f"/api/topics/{tid}/stream"), 5)).text
    assert "event: done" in text


async def test_failure_is_reported(client_factory):
    c, orch = client_factory(make_runner(fail=PipelineError("too_few", "讨论太少")))
    tid = (await c.post("/api/topics", json={"question": "冷门议题"})).json()["data"]["topic_id"]
    await orch.wait(tid)
    got = (await c.get(f"/api/topics/{tid}")).json()["data"]
    assert got["status"] == "failed" and got["error"] == {"code": "too_few", "message": "讨论太少"}
    text = (await c.get(f"/api/topics/{tid}/stream")).text
    assert "event: error" in text and '"fatal": true' in text
    # 失败的议题可以重新提交
    again = (await c.post("/api/topics", json={"question": "冷门议题"})).json()
    assert again["ok"] is False and again["error"]["code"] == "rate_limited"  # 同 IP 一分钟内第二次


async def test_validation_sensitive_and_quota(client_factory):
    c, _ = client_factory(make_runner(), accepting=False)
    r = await c.post("/api/topics", json={"question": "x"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "bad_request"
    r = await c.post("/api/topics", json={"question": "怎么看台独"})
    assert r.status_code == 400 and r.json()["error"]["message"] == "这个话题暂不支持。"
    r = await c.post("/api/topics", json={"question": "正常的议题"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "quota_exhausted"
    assert (await c.get("/api/topics/t_nope")).status_code == 404


async def test_model_sensitive_check_runs_in_background(client_factory):
    class Judges:
        async def noul(self, text, question, *, purpose):
            await asyncio.sleep(0.05)
            return 0.9 if "敏感" in text else 0.1

    c, orch = client_factory(make_runner())
    orch.s.judges = Judges()
    r = await c.post("/api/topics", json={"question": "一个敏感话题"})
    assert r.status_code == 200 and r.json()["data"]["status"] == "queued"   # 不等模型审核
    tid = r.json()["data"]["topic_id"]
    await orch.wait(tid)
    got = (await c.get(f"/api/topics/{tid}")).json()["data"]
    assert got["status"] == "failed" and got["error"] == {"code": "blocked", "message": "这个话题暂不支持。"}


async def test_answers_filter_by_proposition_and_stance(client_factory):
    c, orch = client_factory(make_runner())
    tid = (await c.post("/api/topics", json={"question": "议题丙"})).json()["data"]["topic_id"]
    await orch.wait(tid)
    all_ = (await c.get(f"/api/topics/{tid}/answers")).json()["data"]
    assert all_["total"] == 3 and "stances" not in all_["items"][0]
    p1 = (await c.get(f"/api/topics/{tid}/answers?proposition=p1")).json()["data"]
    assert [a["id"] for a in p1["items"]] == ["a2", "a1"]        # 置信度相同时按权威度
    sup = (await c.get(f"/api/topics/{tid}/answers?proposition=p1&stance=support")).json()["data"]
    assert [a["id"] for a in sup["items"]] == ["a1"]


def test_rate_limiter():
    rl = RateLimiter(per_day=2, per_minute=1)
    assert rl.check("ip", now=0) is None
    rl.record("ip", now=0)
    assert rl.check("ip", now=30)
    assert rl.check("ip", now=61) is None
    rl.record("ip", now=61)
    assert "用完" in rl.check("ip", now=200)
    assert rl.check("ip", now=86400 + 62) is None
    # 滑动窗口：per_minute > 1 时允许短时间连续操作，仅在 60 秒内超过上限才拦截
    burst = RateLimiter(per_day=40, per_minute=3)
    for t in (0, 2, 4):
        assert burst.check("u", now=t) is None
        burst.record("u", now=t)
    assert burst.check("u", now=5) and "55 秒" in burst.check("u", now=5)
    assert burst.check("u", now=61) is None


async def test_recover_marks_interrupted(db):
    db.execute("INSERT INTO topics(id, question, norm_title, status, source, created_at, pipeline_version)"
               " VALUES ('t1','q','q','running','user',1,'m1.0')")
    Orchestrator(FakeServices(db)).recover()
    assert db.one("SELECT status FROM topics WHERE id='t1'")["status"] == "failed"


async def test_draft_is_served_while_running(client_factory):
    """partial 之后草稿已存库：运行中也能取到可画图的结果，并标明 partial。"""
    gate = asyncio.Event()

    async def runner(tid, question, *, source, services, emit, created_at):
        services.db.execute("UPDATE topics SET result_json=? WHERE id=?",
                            ('{"id": "%s", "status": "done", "propositions": []}' % tid, tid))
        await emit("partial", {"consensus": [], "cruxes": []})
        await gate.wait()
        return fake_result(tid, question)

    c, orch = client_factory(runner)
    tid = (await c.post("/api/topics", json={"question": "议题丙"})).json()["data"]["topic_id"]
    for _ in range(50):
        got = (await c.get(f"/api/topics/{tid}")).json()["data"]
        if got.get("partial"):
            break
        await asyncio.sleep(0.01)
    assert got["status"] == "running" and got["partial"] is True and got["propositions"] == []
    gate.set()
    await orch.wait(tid)
    done = (await c.get(f"/api/topics/{tid}")).json()["data"]
    assert done["status"] == "done" and "partial" not in done


async def test_quiz_scores_and_records_without_identity(client_factory, db):
    async def runner(tid, question, *, source, services, emit, created_at):
        r = fake_result(tid, question)
        r["camps"] = [{"id": "A", "label": "甲"}, {"id": "B", "label": "乙"}]
        r["propositions"] = [{"id": "p1", "text": "x", "support": 1, "oppose": 1}, {"id": "p2", "text": "y", "support": 1}]
        r["answers"][0].update(camp="A", excerpt="e1")
        r["answers"][1].update(camp="B", excerpt="e2")
        return r

    c, orch = client_factory(runner)
    tid = (await c.post("/api/topics", json={"question": "议题测验"})).json()["data"]["topic_id"]
    await orch.wait(tid)
    bad = await c.post(f"/api/topics/{tid}/quiz", json={"answers": {"p1": "unsure", "p2": "unsure"}})
    assert bad.status_code == 400
    r = (await c.post(f"/api/topics/{tid}/quiz", json={"answers": {"p1": "support", "p2": "oppose", "p9": "support"}})).json()
    assert r["ok"] and r["data"]["camp"] == "A" and r["data"]["agreeing"] == ["a1"]
    assert [a["id"] for a in r["data"]["read_next"]] == ["a2"]
    row = db.one("SELECT session, answers_json, camp FROM quiz_results WHERE topic_id=?", (tid,))
    assert row["session"] is None and row["camp"] == "A" and "p9" not in row["answers_json"]
