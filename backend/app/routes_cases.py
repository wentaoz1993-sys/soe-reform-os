import json
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import or_
from sqlalchemy.orm import Session

from .deps import get_db, get_root
from .ids import new_id
from .importer import import_from_paths, save_upload
from .models import Case, Item, Material, Training
from .paths import is_within, resolve_in_pack
from .present import case_brief, case_full, item_out, material_out, training_out
from .schemas import CaseCreate, CasePatch, ImportIn, ItemIn, ItemPatch, MaterialPatch, UsageIn
from .services import clean_date, remove_case_files, require_case, touch
from .settings_store import load_settings, set_last_draft
from .timeutil import now_local
from .today_brief import build_today
from .usage_log import log_usage, usage_summary
from .vocab import CASE_STATUS, CLIENT_USAGE_TYPES, ITEM_STATUS, MATERIAL_KIND, SENSITIVITY, SENSITIVITY_REASON

router = APIRouter()


def _clean_tags(tags: list[str]) -> str:
    from .present import dump_tags

    return dump_tags(tags)


@router.get("/api/today")
def today(db: Session = Depends(get_db)):
    return build_today(db)


@router.get("/api/usage/summary")
def get_usage(db: Session = Depends(get_db)):
    return usage_summary(db)


@router.post("/api/usage")
def post_usage(payload: UsageIn, db: Session = Depends(get_db)):
    if payload.type not in CLIENT_USAGE_TYPES:
        raise HTTPException(status_code=400, detail="这条使用记录由应用自己写。")
    log_usage(db, payload.type, payload.case_id, payload.draft_id)
    return {"ok": True}


@router.get("/api/search")
def search(q: str = "", db: Session = Depends(get_db)):
    text = q.strip()
    if not text:
        return {"cases": [], "drafts": [], "items": []}
    safe = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    like = f"%{safe}%"
    cases = db.query(Case).filter(Case.title.like(like, escape="\\")).order_by(Case.updated_at.desc()).limit(20).all()
    from .models import Draft

    drafts = db.query(Draft).filter(Draft.title.like(like, escape="\\")).order_by(Draft.updated_at.desc()).limit(20).all()
    items = (
        db.query(Item)
        .filter(Item.title.like(like, escape="\\"), Item.status == "open")
        .order_by(Item.updated_at.desc())
        .limit(20)
        .all()
    )
    return {
        "cases": [case_brief(case) for case in cases],
        "drafts": [
            {"id": draft.id, "title": draft.title, "case_id": draft.case_id}
            for draft in drafts
        ],
        "items": [item_out(item) for item in items],
    }


@router.get("/api/cases")
def list_cases(q: str = "", status: str = "", tag: str = "", db: Session = Depends(get_db)):
    query = db.query(Case)
    if status:
        if status not in CASE_STATUS:
            raise HTTPException(status_code=400, detail="案件状态不对。")
        query = query.filter(Case.status == status)
    if q.strip():
        safe = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        like = f"%{safe}%"
        query = query.filter(or_(Case.title.like(like, escape="\\"), Case.facts.like(like, escape="\\")))
    rows = query.order_by(Case.updated_at.desc()).all()
    if tag.strip():
        rows = [case for case in rows if tag.strip() in json.loads(case.tags or "[]")]
    return [case_brief(case) for case in rows]


@router.post("/api/cases")
def create_case(payload: CaseCreate, db: Session = Depends(get_db)):
    if payload.sensitivity not in SENSITIVITY:
        raise HTTPException(status_code=400, detail="要选择敏感、非敏感，或稍后标明。")
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="案件要有标题。")
    now = now_local()
    case = Case(
        id=new_id("c"),
        title=title[:200],
        status="active",
        due_at=None,
        sensitivity=payload.sensitivity,
        sensitivity_reason=None,
        facts="",
        judgment="",
        current_draft_id=None,
        tags="[]",
        created_at=now,
        updated_at=now,
        closed_at=None,
    )
    db.add(case)
    db.flush()
    return case_full(case)


@router.get("/api/cases/{case_id}")
def get_case(case_id: str, db: Session = Depends(get_db)):
    case = require_case(db, case_id)
    data = case_full(case)
    data["items"] = [item_out(item) for item in sorted(case.items, key=lambda row: (row.due_at is None, row.due_at or "", row.created_at))]
    data["drafts"] = [
        {
            "id": draft.id,
            "title": draft.title,
            "doc_kind": draft.doc_kind,
            "updated_at": draft.updated_at,
        }
        for draft in sorted(case.drafts, key=lambda row: row.updated_at, reverse=True)
    ]
    data["materials"] = [
        material_out(item, case.sensitivity)
        for item in sorted(case.materials, key=lambda row: row.added_at, reverse=True)
    ]
    data["training"] = [
        training_out(item, case.title)
        for item in sorted(case.training, key=lambda row: row.created_at, reverse=True)
    ]
    return data


@router.patch("/api/cases/{case_id}")
def patch_case(case_id: str, payload: CasePatch, db: Session = Depends(get_db)):
    case = require_case(db, case_id)
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="案件要有标题。")
        case.title = title[:200]
    if payload.status is not None:
        if payload.status not in CASE_STATUS:
            raise HTTPException(status_code=400, detail="案件状态不对。")
        case.status = payload.status
        case.closed_at = now_local() if payload.status == "closed" else None
    if payload.due_at is not None:
        try:
            case.due_at = clean_date(payload.due_at)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.sensitivity is not None:
        if payload.sensitivity not in SENSITIVITY:
            raise HTTPException(status_code=400, detail="敏感标记不对。")
        case.sensitivity = payload.sensitivity
    if payload.clear_reason:
        case.sensitivity_reason = None
    elif payload.sensitivity_reason is not None:
        if payload.sensitivity_reason not in SENSITIVITY_REASON:
            raise HTTPException(status_code=400, detail="敏感原因不对。")
        case.sensitivity_reason = payload.sensitivity_reason
    if payload.facts is not None:
        if len(payload.facts) > 100_000:
            raise HTTPException(status_code=400, detail="事实太长。")
        case.facts = payload.facts
    if payload.judgment is not None:
        if len(payload.judgment) > 20_000:
            raise HTTPException(status_code=400, detail="判断笔记太长。")
        case.judgment = payload.judgment
    if payload.tags is not None:
        case.tags = _clean_tags(payload.tags)
    touch(case)
    db.flush()
    return case_full(case)


@router.delete("/api/cases/{case_id}")
def delete_case(case_id: str, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    case = require_case(db, case_id)
    draft_ids = [draft.id for draft in case.drafts]
    if load_settings(root).get("last_draft_id") in draft_ids:
        set_last_draft(root, None)
    db.delete(case)
    db.flush()
    remove_case_files(root, case_id)
    return {"ok": True}


@router.post("/api/cases/{case_id}/items")
def create_item(case_id: str, payload: ItemIn, db: Session = Depends(get_db)):
    case = require_case(db, case_id)
    try:
        due = clean_date(payload.due_at)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.draft_id and not any(draft.id == payload.draft_id for draft in case.drafts):
        raise HTTPException(status_code=400, detail="这篇稿不在这条案件里。")
    now = now_local()
    item = Item(
        id=new_id("i"),
        case_id=case.id,
        title=payload.title.strip()[:200],
        due_at=due,
        status="open",
        draft_id=payload.draft_id,
        created_at=now,
        updated_at=now,
    )
    if not item.title:
        raise HTTPException(status_code=400, detail="事项要有标题。")
    db.add(item)
    touch(case)
    db.flush()
    return item_out(item)


@router.patch("/api/items/{item_id}")
def patch_item(item_id: str, payload: ItemPatch, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这条事项。")
    case = require_case(db, item.case_id)
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="事项要有标题。")
        item.title = title[:200]
    if payload.due_at is not None:
        try:
            item.due_at = clean_date(payload.due_at)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
    if payload.status is not None:
        if payload.status not in ITEM_STATUS:
            raise HTTPException(status_code=400, detail="事项状态不对。")
        item.status = payload.status
    if payload.clear_draft:
        item.draft_id = None
    elif payload.draft_id is not None:
        if payload.draft_id and not any(draft.id == payload.draft_id for draft in case.drafts):
            raise HTTPException(status_code=400, detail="这篇稿不在这条案件里。")
        item.draft_id = payload.draft_id or None
    item.updated_at = now_local()
    touch(case)
    db.flush()
    return item_out(item)


@router.delete("/api/items/{item_id}")
def delete_item(item_id: str, db: Session = Depends(get_db)):
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="没有这条事项。")
    case = require_case(db, item.case_id)
    db.delete(item)
    touch(case)
    return {"ok": True}


@router.post("/api/cases/{case_id}/materials/import")
def import_materials(case_id: str, payload: ImportIn, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    case = require_case(db, case_id)
    if payload.kind not in MATERIAL_KIND:
        raise HTTPException(status_code=400, detail="材料类型不对。")
    try:
        result = import_from_paths(root, db, case, payload.paths, payload.kind)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if result["added"]:
        touch(case)
    db.flush()
    return {
        "added": [material_out(item, case.sensitivity) for item in result["added"]],
        "skipped": result["skipped"],
    }


@router.post("/api/cases/{case_id}/materials/upload")
async def upload_materials(
    case_id: str,
    kind: str = Form("other"),
    files: list[UploadFile] = File(...),
    db: Session = Depends(get_db),
    root: Path = Depends(get_root),
):
    case = require_case(db, case_id)
    if kind not in MATERIAL_KIND:
        raise HTTPException(status_code=400, detail="材料类型不对。")
    added = []
    for upload in files:
        content = await upload.read()
        try:
            row = save_upload(root, db, case, upload.filename or "file", content, kind)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        added.append(row)
    if added:
        touch(case)
    db.flush()
    return {"added": [material_out(item, case.sensitivity) for item in added]}


@router.patch("/api/materials/{material_id}")
def patch_material(material_id: str, payload: MaterialPatch, db: Session = Depends(get_db)):
    material = db.get(Material, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="没有这份材料。")
    case = require_case(db, material.case_id)
    if payload.kind is not None:
        if payload.kind not in MATERIAL_KIND:
            raise HTTPException(status_code=400, detail="材料类型不对。")
        material.kind = payload.kind
    if payload.clear_override:
        material.sensitivity_override = None
    elif payload.sensitivity_override is not None:
        if payload.sensitivity_override not in ("sensitive", "non_sensitive"):
            raise HTTPException(status_code=400, detail="材料敏感标记只能是敏感或非敏感。")
        material.sensitivity_override = payload.sensitivity_override
    touch(case)
    db.flush()
    return material_out(material, case.sensitivity)


@router.delete("/api/materials/{material_id}")
def delete_material(material_id: str, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    material = db.get(Material, material_id)
    if material is None:
        raise HTTPException(status_code=404, detail="没有这份材料。")
    case = require_case(db, material.case_id)
    try:
        path = resolve_in_pack(root, material.stored_path)
    except ValueError:
        path = None
    db.delete(material)
    touch(case)
    db.flush()
    if path and path.is_file() and is_within(root, path):
        path.unlink()
        parent = path.parent
        if parent.is_dir() and not any(parent.iterdir()):
            parent.rmdir()
    return {"ok": True}


@router.get("/api/browse")
def browse(path: str, root: Path = Depends(get_root)):
    bases = []
    for raw in load_settings(root)["import_roots"]:
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            bases.append(candidate.resolve())
    if not bases:
        raise HTTPException(status_code=400, detail="还没有登记导入目录。")
    target = Path(path).expanduser()
    if not target.exists():
        raise HTTPException(status_code=404, detail="没有这个文件夹。")
    resolved = target.resolve()
    if not any(resolved == base or is_within(base, resolved) for base in bases):
        raise HTTPException(status_code=400, detail="只能浏览已登记的导入目录。")
    if not resolved.is_dir():
        raise HTTPException(status_code=400, detail="这不是文件夹。")
    entries = []
    for child in sorted(resolved.iterdir(), key=lambda item: (not item.is_dir(), item.name.lower())):
        if child.name.startswith(".") or child.is_symlink():
            continue
        entries.append(
            {
                "name": child.name,
                "type": "dir" if child.is_dir() else "file",
                "path": str(child.resolve()),
            }
        )
        if len(entries) >= 400:
            break
    parent = None
    if any(resolved != base and is_within(base, resolved) for base in bases):
        parent = str(resolved.parent)
    return {"path": str(resolved), "parent": parent, "entries": entries}


@router.get("/api/files")
def read_pack_file(path: str, root: Path = Depends(get_root)):
    if not (path.startswith("cases/") or path.startswith("exports/")):
        raise HTTPException(status_code=400, detail="只能打开案件或导出目录里的文件。")
    try:
        full = resolve_in_pack(root, path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not full.is_file():
        raise HTTPException(status_code=404, detail="文件不在了。")
    return FileResponse(full, filename=full.name)
