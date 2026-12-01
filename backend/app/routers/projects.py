from datetime import date, datetime, timedelta, timezone
from fastapi import APIRouter, HTTPException, Query
from sqlalchemy import select, or_
from ..models import Company, Project, ProjectUpdate, OperationLog
from ..schemas import ProjectInput, UpdateInput, ProjectType, Status
from ..services import DB, require, record, audit, update_fields, project_view

router = APIRouter(prefix="/api/projects", tags=["改革项目"])

@router.get("")
def list_projects(db: DB, status: Status | None = None, project_type: ProjectType | None = None, company_id: int | None = None, search: str = "", date_from: date | None = None, date_to: date | None = None, overdue_only: bool = False, progress_min: float = Query(0, ge=0, le=100), progress_max: float = Query(100, ge=0, le=100)):
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "日期范围结束不能早于开始")
    if progress_min > progress_max:
        raise HTTPException(422, "进度区间下限不能大于上限")
    stmt = select(Project)
    if status:
        stmt = stmt.where(Project.status == status)
    if project_type:
        stmt = stmt.where(Project.project_type == project_type)
    if company_id is not None:
        stmt = stmt.where(Project.company_id == company_id)
    if search:
        stmt = stmt.where(or_(*(field.contains(search, autoescape=True) for field in (Project.name, Project.owner, Project.department, Project.goal))))
    if date_from:
        stmt = stmt.where(Project.planned_end_date >= date_from)
    if date_to:
        stmt = stmt.where(Project.start_date <= date_to)
    values = [project_view(p) for p in db.scalars(stmt.order_by(Project.planned_end_date, Project.id))]
    return [p for p in values if progress_min <= p["progress"] <= progress_max and (not overdue_only or p["is_overdue"])]

@router.post("", status_code=201)
def create_project(data: ProjectInput, db: DB):
    require(db, Company, data.company_id)
    if (db.info.get("user") or {}).get("role") == "业务经办" and data.status != "未启动":
        raise HTTPException(403, "经办新项目须为未启动，后续状态请提交审批")
    obj = Project(**data.model_dump())
    db.add(obj)
    db.flush()
    audit(db, obj, action="新建", project_id=obj.id)
    db.commit()
    return project_view(obj)

@router.get("/weekly/updates")
def weekly_updates(start: datetime, end: datetime, db: DB):
    if start.utcoffset() is None or end.utcoffset() is None:
        raise HTTPException(422, "时间范围需包含时区")
    if end < start or end - start > timedelta(days=8):
        raise HTTPException(422, "仅支持周报时间范围")
    lower = start.astimezone(timezone.utc).replace(tzinfo=None)
    upper = end.astimezone(timezone.utc).replace(tzinfo=None)
    stmt = (select(ProjectUpdate, Project.name)
            .join(Project, Project.id == ProjectUpdate.project_id)
            .where(ProjectUpdate.created_at.between(lower, upper))
            .order_by(Project.id, ProjectUpdate.created_at, ProjectUpdate.id))
    user = db.info["user"]
    if user["role"] == "业务经办":
        stmt = stmt.where(Project.company_id == user["company_id"])
    return [dict(record(update), project_name=name) for update, name in db.execute(stmt)]

@router.get("/{id}")
def get_project(id: int, db: DB):
    obj = require(db, Project, id)
    logs = db.scalars(select(OperationLog).where(OperationLog.project_id == id).order_by(OperationLog.created_at.desc(), OperationLog.id.desc())).all()
    return {**project_view(obj),
        "milestones": [record(m) for m in sorted(obj.milestones, key=lambda m: (m.planned_end_date, m.id))],
        "updates": [record(u) for u in sorted(obj.updates, key=lambda u: (u.created_at, u.id), reverse=True)],
        "risks": [record(r) for r in obj.risks], "logs": [record(log) for log in logs]}

@router.put("/{id}")
def edit_project(id: int, data: ProjectInput, db: DB):
    obj = require(db, Project, id)
    require(db, Company, data.company_id)
    if (db.info.get("user") or {}).get("role") == "业务经办" and data.status != obj.status:
        raise HTTPException(403, "项目状态变更请通过审批申请提交")
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before, project_id=id)
    db.commit()
    db.refresh(obj)
    return project_view(obj)

@router.delete("/{id}", status_code=204)
def delete_project(id: int, db: DB):
    obj = require(db, Project, id)
    for child in [*obj.milestones, *obj.risks, *obj.updates, *obj.workflow_nodes]:
        audit(db, child, record(child), action="删除", project_id=id)
    audit(db, obj, record(obj), action="删除", project_id=id)
    db.delete(obj)
    db.commit()

@router.get("/{id}/updates")
def list_updates(id: int, db: DB):
    require(db, Project, id)
    return [record(u) for u in db.scalars(select(ProjectUpdate).where(ProjectUpdate.project_id == id).order_by(ProjectUpdate.created_at.desc(), ProjectUpdate.id.desc()))]

@router.post("/{id}/updates", status_code=201)
def add_update(id: int, data: UpdateInput, db: DB):
    obj = require(db, Project, id)
    before = record(obj)
    # A quick note may omit both fields. Explicit blanks still clear the summary.
    if 'issues' in data.model_fields_set:
        obj.issues = data.issues
    if 'next_steps' in data.model_fields_set:
        obj.next_steps = data.next_steps
    update = ProjectUpdate(project_id=id, **data.model_dump())
    db.add(update)
    db.flush()
    audit(db, obj, before, project_id=id)
    audit(db, update, action="新建", project_id=id)
    db.commit()
    return record(update)

@router.get("/{id}/logs")
def list_logs(id: int, db: DB):
    # Deletion audit remains queryable after the project is removed.
    return [record(log) for log in db.scalars(select(OperationLog).where(OperationLog.project_id == id).order_by(OperationLog.created_at.desc(), OperationLog.id.desc()))]
