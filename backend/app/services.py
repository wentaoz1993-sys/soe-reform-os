"""Small helpers shared by the HTTP routes."""

from __future__ import annotations

import json
import shutil
from datetime import date
from pathlib import Path

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .ai_router import AiResult
from .draft_files import read_markdown, write_markdown
from .ids import new_id
from .models import AiAudit, Case, Draft, Item, Material, Version
from .vocab import DOC_KIND
from .paths import pack_relative, resolve_in_pack
from .settings_store import load_settings, set_last_draft
from .timeutil import now_local
from .usage_log import log_usage


def clean_date(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError("日期要用 YYYY-MM-DD。") from exc
    return text


def touch(case: Case) -> None:
    case.updated_at = now_local()


def require_case(db: Session, case_id: str) -> Case:
    case = db.get(Case, case_id)
    if case is None:
        raise HTTPException(status_code=404, detail="没有这条案件。")
    return case


def require_draft(db: Session, draft_id: str) -> Draft:
    draft = db.get(Draft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="没有这篇稿。")
    return draft


def draft_meta_dict(draft: Draft) -> dict:
    return {
        "title": draft.title,
        "doc_kind": draft.doc_kind,
        "recipient": draft.recipient or "",
        "signer": draft.signer or "",
        "sign_date": draft.sign_date or "",
    }


def load_draft_body(root: Path, draft: Draft) -> str:
    try:
        path = resolve_in_pack(root, draft.body_path)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail="稿件路径坏了，没有用绝对路径去找。") from exc
    _meta, body = read_markdown(path)
    return body


def save_draft_file(root: Path, draft: Draft, body: str) -> None:
    try:
        path = resolve_in_pack(root, draft.body_path)
    except ValueError as exc:
        raise HTTPException(status_code=500, detail="稿件路径坏了。") from exc
    write_markdown(path, draft_meta_dict(draft), body)


def remember_draft(root: Path, case: Case, draft: Draft) -> None:
    case.current_draft_id = draft.id
    set_last_draft(root, draft.id)


def snapshot_version(root: Path, db: Session, draft: Draft, label: str, note: str = "") -> Version:
    body = load_draft_body(root, draft)
    version_id = new_id("v")
    relative = f"cases/{draft.case_id}/drafts/{draft.id}/versions/{version_id}.md"
    path = root / relative
    write_markdown(path, draft_meta_dict(draft), body)
    stored = pack_relative(root, path)
    version = Version(
        id=version_id,
        draft_id=draft.id,
        label=(label or "留版本")[:80],
        note=(note or "")[:300],
        snapshot_path=stored,
        created_at=now_local(),
    )
    db.add(version)
    log_usage(db, "version_kept", draft.case_id, draft.id)
    return version


def restore_version(root: Path, db: Session, draft: Draft, version: Version) -> str:
    snapshot_version(root, db, draft, "恢复前")
    try:
        path = resolve_in_pack(root, version.snapshot_path)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="版本路径不是数据根内的相对路径。") from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="这一版的文件不在了。")
    meta, body = read_markdown(path)
    if meta.get("title"):
        draft.title = meta["title"][:200]
    if meta.get("doc_kind") in DOC_KIND:
        draft.doc_kind = meta["doc_kind"]
    draft.recipient = meta.get("recipient", draft.recipient) or ""
    draft.signer = meta.get("signer", draft.signer) or ""
    draft.sign_date = meta.get("sign_date", draft.sign_date) or ""
    draft.updated_at = now_local()
    save_draft_file(root, draft, body)
    return body


def selected_materials(root: Path, db: Session, case: Case, material_ids: list[str]) -> list[tuple[Material, Path | None]]:
    chosen = []
    for material_id in material_ids:
        material = db.get(Material, material_id)
        if material is None or material.case_id != case.id:
            raise HTTPException(status_code=404, detail="有附件不在这条案件里。")
        try:
            path = resolve_in_pack(root, material.stored_path)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="附件路径不是相对路径。") from exc
        chosen.append((material, path if path.is_file() else None))
    return chosen


def write_audit(db: Session, *, purpose: str, case_id: str, result: AiResult, cloud_confirmed_at: str = "") -> None:
    attempted = bool(result.called)
    db.add(
        AiAudit(
            id=new_id("a"),
            created_at=now_local(),
            purpose=purpose,
            case_id=case_id,
            material_ids=json.dumps(result.material_ids, ensure_ascii=False),
            effective_sensitivity=result.effective,
            intended_endpoint_id=result.endpoint_id,
            intended_kind=result.kind,
            actual_endpoint_id=result.endpoint_id if attempted else "",
            actual_kind=result.kind if attempted else "",
            blocked=1 if result.blocked else 0,
            block_reason=result.reason if result.blocked else "",
            success=1 if result.ok else 0,
            char_count=len(result.text) if result.ok else 0,
            cloud_confirmed_at=cloud_confirmed_at,
        )
    )


def remove_case_files(root: Path, case_id: str) -> None:
    shutil.rmtree(root / "cases" / case_id, ignore_errors=True)
    shutil.rmtree(root / "exports" / case_id, ignore_errors=True)


def clear_draft_links(root: Path, db: Session, draft: Draft) -> None:
    db.query(Item).filter(Item.draft_id == draft.id).update({Item.draft_id: None})
    case = db.get(Case, draft.case_id)
    if case and case.current_draft_id == draft.id:
        case.current_draft_id = None
    if load_settings(root).get("last_draft_id") == draft.id:
        set_last_draft(root, None)
