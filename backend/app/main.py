"""FastAPI 入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import REPO_DIR, load_settings
from .services import Services

PLACEHOLDER = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>横看成岭</title>
<body style="font-family:system-ui,sans-serif;max-width:34rem;margin:18vh auto;padding:0 1rem;color:#2b2b2b;line-height:1.7">
<h1 style="font-weight:600">横看成岭</h1>
<p>把知乎上的一场争论，画成一张看得见共识与分歧的地图。</p>
<p style="color:#888">正在建设中。</p></body></html>"""


@asynccontextmanager
async def lifespan(app: FastAPI):
    services = Services.create(load_settings())
    app.state.services = services
    try:
        yield
    finally:
        await services.aclose()


app = FastAPI(title="横看成岭", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)


def ok(data) -> dict:
    return {"ok": True, "data": data}


@app.get("/healthz")
async def healthz():
    return {"ok": True}


@app.get("/api/status")
async def status():
    s: Services = app.state.services
    try:
        return ok(await s.status())
    except Exception:  # noqa: BLE001 — 状态接口不能因为上游失败而报 500
        return JSONResponse(status_code=200, content=ok({"accepting": False, "error": "status_unavailable"}))


DIST = REPO_DIR / "frontend" / "dist"
if (DIST / "index.html").is_file():
    app.mount("/", StaticFiles(directory=DIST, html=True), name="frontend")
else:
    @app.get("/", response_class=HTMLResponse)
    async def index():
        return PLACEHOLDER
