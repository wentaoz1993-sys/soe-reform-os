"""履职台 HTTP 服务。文档页关闭，避免浏览器去拉外部 CDN。"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse

from .paths import read_pointer
from .routes_ai import router as ai_router
from .routes_cases import router as case_router
from .routes_drafts import router as draft_router
from .routes_setup import bind_root, router as setup_router

DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"
FALLBACK_HTML = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>履职台</title>
<body style="font-family:sans-serif;background:#f3f1ec;color:#1d1c1a;padding:48px;line-height:1.7">
<h1>履职台</h1>
<p>界面还没有构建。在 frontend 目录执行 <code>npm install</code> 和 <code>npm run build</code>，然后重新打开。</p>
<p>开发时可以另开 <code>npm run dev</code>，由它把 /api 代理到这个服务。</p>
</body></html>"""


def resolve_data_root(explicit: Path | str | None = None) -> Path | None:
    if explicit:
        return Path(explicit).expanduser().resolve()
    env = os.environ.get("LVZHI_DATA_ROOT")
    if env:
        return Path(env).expanduser().resolve()
    pointer = read_pointer()
    if pointer and Path(pointer).expanduser().exists():
        return Path(pointer).expanduser().resolve()
    return None


def create_app(data_root: Path | str | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        engine = getattr(app.state, "engine", None)
        if engine is not None:
            engine.dispose()

    app = FastAPI(title="履职台", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.state.engine = None
    app.state.Session = None
    app.state.data_root = None
    app.state.configured = False
    root = resolve_data_root(data_root)
    if root is not None:
        bind_root(app, root)

    app.include_router(setup_router)
    app.include_router(case_router)
    app.include_router(draft_router)
    app.include_router(ai_router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_request: Request, exc: RequestValidationError):
        parts = []
        for err in exc.errors():
            loc = ".".join(str(item) for item in err.get("loc", []) if item != "body")
            message = str(err.get("msg") or "格式不对")
            parts.append(f"{loc}: {message}" if loc else message)
        return JSONResponse(status_code=422, content={"detail": "；".join(parts) or "请求格式不对"})

    @app.get("/api/health")
    def health():
        return {"status": "ok", "product": "lvzhi-tai", "configured": bool(app.state.configured)}

    @app.get("/", include_in_schema=False)
    def index():
        return _spa("")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str):
        return _spa(full_path)

    return app


def _spa(full_path: str):
    if full_path.startswith("api"):
        return JSONResponse(status_code=404, content={"detail": "没有这个接口。"})
    if DIST.is_dir():
        index = DIST / "index.html"
        candidate = (DIST / full_path).resolve() if full_path else index
        try:
            candidate.relative_to(DIST.resolve())
        except ValueError:
            candidate = index
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        if index.is_file():
            return FileResponse(index)
    return HTMLResponse(FALLBACK_HTML)


app = create_app()
