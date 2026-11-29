import json

from .models import Case, Draft, ExportRecord, Item, Material, Training, Version
from .vocab import (
    CASE_STATUS,
    DOC_KIND,
    ITEM_STATUS,
    MATERIAL_KIND,
    SENSITIVITY,
    SENSITIVITY_REASON,
    TRAINING_STATUS,
    TRAINING_TYPE,
)


def parse_tags(raw: str | None) -> list[str]:
    try:
        data = json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    tags = []
    for item in data:
        text = str(item).strip()
        if text and text not in tags:
            tags.append(text[:16])
    return tags[:8]


def dump_tags(tags: list[str]) -> str:
    return json.dumps(parse_tags(json.dumps(tags, ensure_ascii=False)), ensure_ascii=False)


def case_brief(case: Case) -> dict:
    return {
        "id": case.id,
        "title": case.title,
        "status": case.status,
        "status_label": CASE_STATUS.get(case.status, case.status),
        "due_at": case.due_at,
        "sensitivity": case.sensitivity,
        "sensitivity_label": SENSITIVITY.get(case.sensitivity, case.sensitivity),
        "current_draft_id": case.current_draft_id,
        "tags": parse_tags(case.tags),
        "updated_at": case.updated_at,
    }


def case_full(case: Case) -> dict:
    data = case_brief(case)
    data.update(
        {
            "sensitivity_reason": case.sensitivity_reason,
            "sensitivity_reason_label": SENSITIVITY_REASON.get(case.sensitivity_reason or "", ""),
            "facts": case.facts or "",
            "judgment": case.judgment or "",
            "created_at": case.created_at,
            "closed_at": case.closed_at,
        }
    )
    return data


def item_out(item: Item) -> dict:
    return {
        "id": item.id,
        "case_id": item.case_id,
        "title": item.title,
        "due_at": item.due_at,
        "status": item.status,
        "status_label": ITEM_STATUS.get(item.status, item.status),
        "draft_id": item.draft_id,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


def draft_meta(draft: Draft) -> dict:
    return {
        "id": draft.id,
        "case_id": draft.case_id,
        "title": draft.title,
        "doc_kind": draft.doc_kind,
        "doc_kind_label": DOC_KIND.get(draft.doc_kind, draft.doc_kind),
        "recipient": draft.recipient or "",
        "signer": draft.signer or "",
        "sign_date": draft.sign_date or "",
        "body_path": draft.body_path,
        "created_at": draft.created_at,
        "updated_at": draft.updated_at,
    }


def version_out(version: Version) -> dict:
    return {
        "id": version.id,
        "draft_id": version.draft_id,
        "label": version.label or "",
        "note": version.note or "",
        "snapshot_path": version.snapshot_path,
        "created_at": version.created_at,
    }


def material_out(material: Material, case_sensitivity: str) -> dict:
    override = material.sensitivity_override
    effective = override if override in ("sensitive", "non_sensitive") else case_sensitivity
    return {
        "id": material.id,
        "case_id": material.case_id,
        "filename": material.filename,
        "stored_path": material.stored_path,
        "source_path": material.source_path or "",
        "kind": material.kind,
        "kind_label": MATERIAL_KIND.get(material.kind, material.kind),
        "sensitivity_override": override,
        "effective_sensitivity": effective,
        "effective_sensitivity_label": SENSITIVITY.get(effective, effective),
        "added_at": material.added_at,
    }


def training_out(row: Training, case_title: str = "") -> dict:
    return {
        "id": row.id,
        "case_id": row.case_id,
        "case_title": case_title,
        "type": row.type,
        "type_label": TRAINING_TYPE.get(row.type, row.type),
        "status": row.status,
        "status_label": TRAINING_STATUS.get(row.status, row.status),
        "draft_id": row.draft_id,
        "version_id": row.version_id,
        "prompt_ref": row.prompt_ref or "",
        "input": row.input_text or "",
        "output": row.output_text or "",
        "takeaway": row.takeaway or "",
        "created_at": row.created_at,
        "completed_at": row.completed_at,
        "model_endpoint_id": row.model_endpoint_id or "",
        "model_name": row.model_name or "",
    }


def export_out(row: ExportRecord) -> dict:
    return {
        "id": row.id,
        "draft_id": row.draft_id,
        "format": row.format,
        "path": row.output_path,
        "created_at": row.created_at,
    }
