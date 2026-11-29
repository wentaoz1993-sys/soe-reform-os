from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from ..models import Risk, Project
from ..schemas import RiskInput
from ..services import DB, require, record, audit, update_fields

router = APIRouter(prefix="/api/risks", tags=["风险管理"])

@router.get("")
def list_risks(db: DB, project_id: int | None = None):
    stmt = select(Risk)
    if project_id is not None:
        stmt = stmt.where(Risk.project_id == project_id)
    return [record(r) for r in db.scalars(stmt.order_by(Risk.id.desc()))]

@router.post("", status_code=201)
def create_risk(data: RiskInput, db: DB):
    require(db, Project, data.project_id)
    obj = Risk(**data.model_dump())
    db.add(obj)
    db.flush()
    audit(db, obj, action="新建", project_id=obj.project_id)
    db.commit()
    return record(obj)

@router.put("/{id}")
def edit_risk(id: int, data: RiskInput, db: DB):
    obj = require(db, Risk, id)
    if obj.project_id != data.project_id:
        raise HTTPException(422, "风险不可移动至其他项目")
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before, project_id=obj.project_id)
    db.commit()
    return record(obj)

@router.delete("/{id}", status_code=204)
def delete_risk(id: int, db: DB):
    obj = require(db, Risk, id)
    audit(db, obj, record(obj), action="删除", project_id=obj.project_id)
    db.delete(obj)
    db.commit()
