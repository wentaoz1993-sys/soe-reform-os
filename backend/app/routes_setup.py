import os
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request

from .models import Case, Draft
from .pack import init_data_root
from .paths import inside_repo, read_pointer, write_pointer
from .schemas import (
    ApproveIn,
    CloudIn,
    EndpointIn,
    ImportRootIn,
    ProbeIn,
    SecretIn,
    SetupIn,
)
from .settings_store import (
    SettingsError,
    add_import_root,
    approve_endpoint,
    delete_endpoint,
    load_settings,
    public_endpoint,
    public_settings,
    remove_import_root,
    set_cloud_enabled,
    set_endpoint_secret,
    set_last_draft,
    upsert_endpoint,
)
from .ai_router import probe_endpoint
from .timeutil import now_local

router = APIRouter()


def setup_status(app) -> dict:
    pointer = read_pointer()
    missing = bool(pointer) and not Path(pointer).expanduser().exists() and not app.state.configured
    return {
        "configured": bool(app.state.configured),
        "data_root": str(app.state.data_root) if app.state.configured else None,
        "env_root": os.environ.get("LVZHI_DATA_ROOT") or None,
        "pointer_missing": missing,
        "suggestion": str(Path.home() / "履职台"),
        "product": "lvzhi-tai",
    }


def bind_root(app, root: Path, *, write_pointer_file: bool = False) -> None:
    resolved = Path(root).expanduser().resolve()
    if inside_repo(resolved):
        raise ValueError("数据根不能放在代码仓库里面。请换到仓库以外的目录，避免把案件提交到公开仓库。")
    init_data_root(resolved)
    from .db import create_schema, make_engine, make_session_factory

    engine = make_engine(resolved / "lvzhi.sqlite")
    create_schema(engine)
    previous = getattr(app.state, "engine", None)
    if previous is not None:
        previous.dispose()
    app.state.engine = engine
    app.state.Session = make_session_factory(engine)
    app.state.data_root = resolved
    app.state.configured = True
    if write_pointer_file:
        write_pointer(resolved)


def _bootstrap(request: Request) -> dict:
    status = setup_status(request.app)
    if not request.app.state.configured:
        return status
    root = request.app.state.data_root
    settings = load_settings(root)
    last = None
    draft_id = settings.get("last_draft_id")
    if draft_id:
        db = request.app.state.Session()
        try:
            draft = db.get(Draft, draft_id)
            if draft is None:
                set_last_draft(root, None)
            else:
                case = db.get(Case, draft.case_id)
                last = {
                    "id": draft.id,
                    "title": draft.title,
                    "case_id": draft.case_id,
                    "case_title": case.title if case else "",
                }
        finally:
            db.close()
    local = next((item for item in settings["endpoints"] if item["kind"] == "local" and item["enabled"]), None)
    status.update(
        {
            "cloud_enabled": settings["cloud_enabled"],
            "last_draft": last,
            "local_endpoint": public_endpoint(root, local) if local else None,
        }
    )
    return status


@router.get("/api/setup/status")
def get_setup_status(request: Request):
    return setup_status(request.app)


@router.get("/api/bootstrap")
def bootstrap(request: Request):
    return _bootstrap(request)


@router.post("/api/setup")
def setup(payload: SetupIn, request: Request):
    if request.app.state.configured:
        raise HTTPException(status_code=409, detail="数据根已经设好。换电脑时复制整个数据文件夹，再用 LVZHI_DATA_ROOT 指向新位置后重启。")
    try:
        bind_root(request.app, Path(payload.path), write_pointer_file=True)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _bootstrap(request)


@router.get("/api/settings")
def get_settings(request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    return public_settings(request.app.state.data_root)


@router.put("/api/settings/cloud")
def put_cloud(payload: CloudIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    return set_cloud_enabled(request.app.state.data_root, payload.enabled)


@router.post("/api/settings/endpoints")
def post_endpoint(payload: EndpointIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        return upsert_endpoint(request.app.state.data_root, payload.model_dump(exclude_unset=True))
    except (SettingsError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/api/settings/endpoints/{endpoint_id}")
def patch_endpoint(endpoint_id: str, payload: EndpointIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        return upsert_endpoint(request.app.state.data_root, payload.model_dump(exclude_unset=True), endpoint_id)
    except (SettingsError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/settings/endpoints/{endpoint_id}/approve")
def post_approve(endpoint_id: str, payload: ApproveIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        return approve_endpoint(request.app.state.data_root, endpoint_id, payload.note, now_local())
    except SettingsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/api/settings/endpoints/{endpoint_id}")
def remove_endpoint(endpoint_id: str, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        delete_endpoint(request.app.state.data_root, endpoint_id)
    except SettingsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True}


@router.put("/api/settings/endpoints/{endpoint_id}/secret")
def put_secret(endpoint_id: str, payload: SecretIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        return set_endpoint_secret(request.app.state.data_root, endpoint_id, payload.api_key.strip())
    except SettingsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/api/import-roots")
def post_import_root(payload: ImportRootIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    try:
        return add_import_root(request.app.state.data_root, payload.path)
    except SettingsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/api/import-roots")
def delete_import_root(payload: ImportRootIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    return remove_import_root(request.app.state.data_root, payload.path)


@router.post("/api/ai/probe")
def post_probe(payload: ProbeIn, request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    result = probe_endpoint(request.app.state.data_root, payload.endpoint_id)
    status = 200 if result.ok else (403 if result.blocked else 502)
    from fastapi.responses import JSONResponse

    return JSONResponse(
        status_code=status,
        content={"ok": result.ok, "blocked": result.blocked, "reason": result.reason, "message": result.message},
    )
