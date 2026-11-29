from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from .deps import get_db, get_root
from .docx_export import build_docx
from .ids import new_id
from .markdown_doc import markdown_export, prepare_document
from .models import Case, Draft, ExportRecord, Version
from .paths import pack_relative
from .present import draft_meta, export_out, version_out
from .schemas import AdoptIn, DraftCreate, DraftSave, ExportIn, RestoreIn, VersionIn
from .services import (
    clear_draft_links,
    load_draft_body,
    remember_draft,
    require_case,
    require_draft,
    restore_version,
    save_draft_file,
    snapshot_version,
    touch,
)
from .timeutil import now_local
from .usage_log import log_usage
from .vocab import DOC_KIND

router = APIRouter()


def _detail(root: Path, db: Session, draft: Draft) -> dict:
    case = db.get(Case, draft.case_id)
    data = draft_meta(draft)
    data["body"] = load_draft_body(root, draft)
    data["case_title"] = case.title if case else ""
    data["versions"] = [version_out(item) for item in sorted(draft.versions, key=lambda row: row.created_at, reverse=True)]
    data["exports"] = [export_out(item) for item in sorted(draft.exports, key=lambda row: row.created_at, reverse=True)]
    return data


@router.post("/api/cases/{case_id}/drafts")
def create_draft(case_id: str, payload: DraftCreate, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    case = require_case(db, case_id)
    if payload.doc_kind not in DOC_KIND:
        raise HTTPException(status_code=400, detail="文种不对。")
    draft_id = new_id("d")
    now = now_local()
    draft = Draft(
        id=draft_id,
        case_id=case.id,
        title=(payload.title or case.title).strip()[:200] or "未命名文稿",
        doc_kind=payload.doc_kind,
        recipient="",
        signer="",
        sign_date="",
        body_path=f"cases/{case.id}/drafts/{draft_id}.md",
        created_at=now,
        updated_at=now,
    )
    db.add(draft)
    db.flush()
    save_draft_file(root, draft, "")
    remember_draft(root, case, draft)
    touch(case)
    db.flush()
    return _detail(root, db, draft)


@router.get("/api/drafts/{draft_id}")
def get_draft(draft_id: str, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    remember_draft(root, case, draft)
    return _detail(root, db, draft)


@router.put("/api/drafts/{draft_id}")
def save_draft(draft_id: str, payload: DraftSave, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="文稿要有标题。")
        draft.title = title[:200]
    if payload.doc_kind is not None:
        if payload.doc_kind not in DOC_KIND:
            raise HTTPException(status_code=400, detail="文种不对。")
        draft.doc_kind = payload.doc_kind
    if payload.recipient is not None:
        draft.recipient = payload.recipient.strip()[:200]
    if payload.signer is not None:
        draft.signer = payload.signer.strip()[:200]
    if payload.sign_date is not None:
        draft.sign_date = payload.sign_date.strip()[:40]
    body = load_draft_body(root, draft) if payload.body is None else payload.body
    if len(body) > 200_000:
        raise HTTPException(status_code=400, detail="正文太长。")
    draft.updated_at = now_local()
    save_draft_file(root, draft, body)
    remember_draft(root, case, draft)
    touch(case)
    db.flush()
    return _detail(root, db, draft)


@router.post("/api/drafts/{draft_id}/versions")
def keep_version(draft_id: str, payload: VersionIn, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    version = snapshot_version(root, db, draft, payload.label or "留版本", payload.note)
    touch(case)
    db.flush()
    return version_out(version)


@router.post("/api/drafts/{draft_id}/restore")
def post_restore(draft_id: str, payload: RestoreIn, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    version = db.get(Version, payload.version_id)
    if version is None or version.draft_id != draft.id:
        raise HTTPException(status_code=404, detail="没有这一版。")
    restore_version(root, db, draft, version)
    remember_draft(root, case, draft)
    touch(case)
    db.flush()
    return _detail(root, db, draft)


@router.post("/api/drafts/{draft_id}/adopt")
def adopt(draft_id: str, payload: AdoptIn, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    if len(payload.text) > 200_000:
        raise HTTPException(status_code=400, detail="正文太长。")
    snapshot_version(root, db, draft, "采纳改写前")
    draft.updated_at = now_local()
    save_draft_file(root, draft, payload.text)
    remember_draft(root, case, draft)
    touch(case)
    db.flush()
    return _detail(root, db, draft)


@router.post("/api/drafts/{draft_id}/export")
def export_draft(draft_id: str, payload: ExportIn, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    if payload.format not in ("docx", "md"):
        raise HTTPException(status_code=400, detail="只能导出 Word 或 Markdown。")
    body = load_draft_body(root, draft)
    document = prepare_document(
        title=draft.title,
        recipient=draft.recipient,
        signer=draft.signer,
        sign_date=draft.sign_date,
        body=body,
    )
    folder = root / "exports" / case.id
    folder.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    font_check = "skipped"
    suffix = new_id("x")
    if payload.format == "docx":
        target = folder / f"{draft.id}-{suffix}.docx"
        font_check, warnings = build_docx(target, document)
    else:
        target = folder / f"{draft.id}-{suffix}.md"
        target.write_text(markdown_export(document), encoding="utf-8")
    relative = pack_relative(root, target)
    record = ExportRecord(
        id=new_id("e"),
        draft_id=draft.id,
        format=payload.format,
        output_path=relative,
        created_at=now_local(),
    )
    db.add(record)
    log_usage(db, "export_done", case.id, draft.id)
    touch(case)
    db.flush()
    return {"format": payload.format, "path": relative, "warnings": warnings, "font_check": font_check}


@router.delete("/api/drafts/{draft_id}")
def delete_draft(draft_id: str, db: Session = Depends(get_db), root: Path = Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    clear_draft_links(root, db, draft)
    folder = root / "cases" / case.id / "drafts"
    file = folder / f"{draft.id}.md"
    versions = folder / draft.id / "versions"
    db.delete(draft)
    touch(case)
    db.flush()
    if file.is_file():
        file.unlink()
    if versions.is_dir():
        import shutil

        shutil.rmtree(versions, ignore_errors=True)
    return {"ok": True}
