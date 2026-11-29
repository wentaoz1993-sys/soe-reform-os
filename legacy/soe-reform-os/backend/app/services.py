import json
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated
from fastapi import HTTPException, Request, Depends
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session
from .models import Company, Project, OperationLog

def get_db(request: Request):
    with request.app.state.session_factory() as session:
        session.info["user"] = getattr(request.state, "user", None)
        if session.info["user"]:
            session.info["tenant_id"] = session.info["user"]["tenant_id"]
        session.info["writing"] = request.method not in ("GET", "HEAD", "OPTIONS")
        yield session

DB = Annotated[Session, Depends(get_db)]

def require(db, model, id):
    obj = db.get(model, id)
    if obj is None or (hasattr(obj, "tenant_id") and db.info.get("tenant_id") is not None and obj.tenant_id != db.info["tenant_id"]):
        raise HTTPException(404, "记录不存在或已删除")
    return obj

def encode(value):
    if isinstance(value, datetime):
        return value.replace(tzinfo=timezone.utc).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value

def record(obj):
    return {c.key: encode(getattr(obj, c.key)) for c in inspect(type(obj)).columns}

def audit(db, obj, before=None, action="修改", project_id=None):
    after = record(obj) if action != "删除" else {}
    before = before or {}
    for key in sorted(before.keys() | after.keys()):
        old, new = before.get(key), after.get(key)
        if old != new:
            db.add(OperationLog(object_type=obj.__tablename__, object_id=obj.id,
                project_id=project_id, action=action, field=key,
                actor_id=(db.info.get("user") or {}).get("id"), actor_name=(db.info.get("user") or {}).get("name", "本地种子/历史未认证"),
                old_value=json.dumps(old, ensure_ascii=False) if old is not None else None,
                new_value=json.dumps(new, ensure_ascii=False) if new is not None else None))

def update_fields(obj, values):
    for key, value in values.items():
        setattr(obj, key, value)

def company_view(obj):
    result = record(obj)
    result["shareholders"] = [record(s) for s in obj.shareholders]
    result["shareholder_total"] = float(sum(s.ratio for s in obj.shareholders))
    result["shareholder_notice"] = "持股比例合计不足100%，可补充登记" if result["shareholder_total"] < 100 else "持股比例合计100%"
    return result

def project_view(obj):
    weights = [m.weight if m.weight is not None else 1 for m in obj.milestones]
    total = sum(weights)
    completed = sum(w for m, w in zip(obj.milestones, weights) if m.status == "已完成")
    calculated = round(completed / total * 100, 2) if total else 0
    return {**record(obj), "company_name": obj.company.short_name,
            "calculated_progress": calculated,
            "progress": obj.manual_progress if obj.manual_progress is not None else calculated,
            "progress_source": "人工校核" if obj.manual_progress is not None else "里程碑",
            "is_overdue": obj.planned_end_date < date.today() and obj.status != "已完成",
            "workflow_total": len(obj.workflow_nodes),
            "workflow_completed": sum(n.status == "已完成" for n in obj.workflow_nodes),
            "workflow_progress": round(sum(n.status == "已完成" for n in obj.workflow_nodes) / len(obj.workflow_nodes) * 100, 2) if obj.workflow_nodes else 0,
            "milestone_count": len(obj.milestones),
            "completed_milestones": sum(m.status == "已完成" for m in obj.milestones)}

def validate_company(db, data, current_id=None):
    duplicate = db.scalar(select(Company).where(Company.credit_code == data.credit_code, Company.id != (current_id or -1)))
    if duplicate:
        raise HTTPException(409, "统一社会信用代码已存在")
    seen = {current_id} if current_id else set()
    parent_id = data.parent_id
    while parent_id:
        if parent_id in seen:
            raise HTTPException(422, "父级企业不能为自身或下属企业（禁止循环层级）")
        seen.add(parent_id)
        parent = require(db, Company, parent_id)
        if parent_id == data.parent_id and parent.level >= data.level:
            raise HTTPException(422, "子企业层级必须大于父级企业层级")
        parent_id = parent.parent_id
    if current_id:
        children = db.scalars(select(Company).where(Company.parent_id == current_id)).all()
        if any(child.level <= data.level for child in children):
            raise HTTPException(422, "企业层级必须小于直属下属企业层级")
