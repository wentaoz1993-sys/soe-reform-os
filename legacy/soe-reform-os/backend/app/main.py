from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from .database import Base, make_engine
from .routers import companies, projects, milestones, dashboard, risks, structures, workflows, kpis, reports, imports, approvals, audit, backups
from .file_storage import storage_root_for
from pathlib import Path
import os
from . import auth
from .migrations import migrate

def create_app(database_url=None, storage_root=None):
    engine = make_engine(database_url)
    @asynccontextmanager
    async def lifespan(app):
        migrate(engine)
        yield
        engine.dispose()

    app = FastAPI(title="国企改革智能驾驶舱 SOE Reform OS", version="3.0.0", lifespan=lifespan, docs_url=None, redoc_url=None)
    root = Path(storage_root) if storage_root else storage_root_for(engine)
    app.state.secure_cookies = os.getenv("SOE_SECURE_COOKIES", "0") == "1"
    app.middleware("http")(auth.guard)
    app.include_router(auth.router)
    app.add_middleware(backups.LocalRequestGate)
    app.state.backup_dir = root / "backups"
    app.state.upload_dir = root / "uploads"
    app.state.report_dir = root / "reports"
    app.state.engine = engine
    app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
    for module in (companies, projects, milestones, dashboard, risks, structures, workflows, kpis, reports, imports, approvals, audit, backups):
        app.include_router(module.router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        messages = [f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": "；".join(messages)})

    @app.exception_handler(IntegrityError)
    async def integrity_error(request: Request, exc: IntegrityError):
        return JSONResponse(status_code=409, content={"detail": "数据唯一性或关联约束冲突，请刷新后重试"})

    @app.get("/api/health")
    def health():
        return {"status": "ok"}
    return app

app = create_app()
