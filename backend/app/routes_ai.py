import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from .ai_router import run_completion
from .deps import get_db, get_root
from .ids import new_id
from .models import AiAudit, Training
from .present import training_out
from .schemas import AiRunIn, DraftAiIn, TrainingIn, TrainingPatch
from .services import load_draft_body, require_case, require_draft, selected_materials, touch, write_audit
from .timeutil import now_local
from .today_brief import training_home
from .usage_log import log_usage
from .vocab import TRAINING_STATUS, TRAINING_TYPE

router = APIRouter()


def _ai_response(result, extra: dict | None = None):
    body = {
        "ok": result.ok,
        "blocked": result.blocked,
        "reason": result.reason,
        "message": result.message,
        "endpoint_id": result.endpoint_id,
        "kind": result.kind,
        "model": result.model,
    }
    if extra:
        body.update(extra)
    status = 200 if result.ok else (403 if result.blocked else 502)
    return JSONResponse(status_code=status, content=body)


@router.get("/api/training")
def list_training(q: str = "", db: Session = Depends(get_db)):
    return training_home(db, query=q)


@router.post("/api/cases/{case_id}/training")
def create_training(case_id: str, payload: TrainingIn, db: Session = Depends(get_db)):
    case = require_case(db, case_id)
    if payload.type not in TRAINING_TYPE:
        raise HTTPException(status_code=400, detail="研修只有追问、预演、复盘。")
    if payload.status not in TRAINING_STATUS:
        raise HTTPException(status_code=400, detail="研修状态不对。")
    if payload.draft_id:
        draft = require_draft(db, payload.draft_id)
        if draft.case_id != case.id:
            raise HTTPException(status_code=400, detail="这篇稿不在这条案件里。")
    now = now_local()
    row = Training(
        id=new_id("t"),
        case_id=case.id,
        type=payload.type,
        status=payload.status,
        draft_id=payload.draft_id,
        version_id=None,
        prompt_ref="",
        prompt_snapshot="",
        input_text=payload.input[:8000],
        output_text=payload.output[:20000],
        takeaway=payload.takeaway[:1000],
        created_at=now,
        completed_at=now if payload.status == "done" else None,
        model_endpoint_id="",
        model_name="",
    )
    db.add(row)
    if payload.status == "done":
        log_usage(db, "training_completed", case.id, payload.draft_id or "")
    touch(case)
    db.flush()
    return training_out(row, case.title)


@router.patch("/api/training/{training_id}")
def patch_training(training_id: str, payload: TrainingPatch, db: Session = Depends(get_db)):
    row = db.get(Training, training_id)
    if row is None:
        raise HTTPException(status_code=404, detail="没有这条研修记录。")
    case = require_case(db, row.case_id)
    was_done = row.status == "done"
    if payload.input is not None:
        row.input_text = payload.input[:8000]
    if payload.output is not None:
        row.output_text = payload.output[:20000]
    if payload.takeaway is not None:
        row.takeaway = payload.takeaway[:1000]
    if payload.status is not None:
        if payload.status not in TRAINING_STATUS:
            raise HTTPException(status_code=400, detail="研修状态不对。")
        row.status = payload.status
        if payload.status == "done":
            row.completed_at = row.completed_at or now_local()
        else:
            row.completed_at = None
    if row.status == "done" and not was_done:
        log_usage(db, "training_completed", case.id, row.draft_id or "")
    touch(case)
    db.flush()
    return training_out(row, case.title)


@router.delete("/api/training/{training_id}")
def delete_training(training_id: str, db: Session = Depends(get_db)):
    row = db.get(Training, training_id)
    if row is None:
        raise HTTPException(status_code=404, detail="没有这条研修记录。")
    case = require_case(db, row.case_id)
    db.delete(row)
    touch(case)
    return {"ok": True}


def _run(db: Session, root, case, payload, purpose: str, draft_id: str | None):
    draft = None
    draft_text = ""
    if draft_id:
        draft = require_draft(db, draft_id)
        if draft.case_id != case.id:
            raise HTTPException(status_code=400, detail="这篇稿不在这条案件里。")
        draft_text = load_draft_body(root, draft)
    materials = selected_materials(root, db, case, payload.material_ids)
    result = run_completion(
        root=root,
        case=case,
        materials=materials,
        draft_text=draft_text,
        user_input=payload.input[:8000],
        purpose=purpose,
        use_cloud=payload.use_cloud,
        cloud_confirmed=payload.cloud_confirmed,
        endpoint_id=payload.endpoint_id,
    )
    confirmed = now_local() if payload.use_cloud and payload.cloud_confirmed else ""
    write_audit(db, purpose=purpose, case_id=case.id, result=result, cloud_confirmed_at=confirmed)
    return result, draft


@router.post("/api/cases/{case_id}/training/run")
def run_training(case_id: str, payload: AiRunIn, db: Session = Depends(get_db), root=Depends(get_root)):
    case = require_case(db, case_id)
    if payload.purpose not in ("ask", "rehearse", "review"):
        raise HTTPException(status_code=400, detail="这里只能追问、预演或复盘。")
    result, draft = _run(db, root, case, payload, payload.purpose, payload.draft_id)
    if not result.ok:
        return _ai_response(result)
    row = Training(
        id=new_id("t"),
        case_id=case.id,
        type=payload.purpose,
        status="open",
        draft_id=draft.id if draft else None,
        version_id=None,
        prompt_ref=result.prompt_ref,
        prompt_snapshot=result.prompt_snapshot,
        input_text=payload.input[:8000],
        output_text=result.text,
        takeaway="",
        created_at=now_local(),
        completed_at=None,
        model_endpoint_id=result.endpoint_id,
        model_name=result.model,
    )
    db.add(row)
    touch(case)
    db.flush()
    return _ai_response(result, {"training": training_out(row, case.title)})


@router.post("/api/drafts/{draft_id}/ai")
def draft_ai(draft_id: str, payload: DraftAiIn, db: Session = Depends(get_db), root=Depends(get_root)):
    draft = require_draft(db, draft_id)
    case = require_case(db, draft.case_id)
    result, _draft = _run(db, root, case, payload, "draft", draft.id)
    if not result.ok:
        return _ai_response(result)
    return _ai_response(result, {"suggestion": result.text})


@router.get("/api/ai/audit")
def list_audit(limit: int = 20, db: Session = Depends(get_db)):
    limit = max(1, min(limit, 50))
    rows = db.query(AiAudit).order_by(AiAudit.created_at.desc()).limit(limit).all()
    return [
        {
            "id": row.id,
            "created_at": row.created_at,
            "purpose": row.purpose,
            "case_id": row.case_id,
            "material_ids": json.loads(row.material_ids or "[]"),
            "effective_sensitivity": row.effective_sensitivity,
            "intended_endpoint_id": row.intended_endpoint_id,
            "intended_kind": row.intended_kind,
            "actual_endpoint_id": row.actual_endpoint_id,
            "actual_kind": row.actual_kind,
            "blocked": bool(row.blocked),
            "block_reason": row.block_reason,
            "success": bool(row.success),
            "char_count": row.char_count,
            "cloud_confirmed_at": row.cloud_confirmed_at,
        }
        for row in rows
    ]
