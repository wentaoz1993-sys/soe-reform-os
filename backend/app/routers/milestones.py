from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from ..models import Milestone, Project
from ..schemas import MilestoneInput
from ..services import DB, require, record, audit, update_fields

router = APIRouter(prefix="/api/milestones", tags=["里程碑"])

@router.get("")
def list_milestones(db: DB, project_id: int):
    require(db, Project, project_id)
    return [record(m) for m in db.scalars(select(Milestone).where(Milestone.project_id == project_id).order_by(Milestone.planned_end_date, Milestone.id))]

@router.post("", status_code=201)
def create_milestone(data: MilestoneInput, db: DB):
    require(db, Project, data.project_id)
    obj = Milestone(**data.model_dump())
    db.add(obj)
    db.flush()
    audit(db, obj, action="新建", project_id=obj.project_id)
    db.commit()
    return record(obj)

@router.put("/{id}")
def edit_milestone(id: int, data: MilestoneInput, db: DB):
    obj = require(db, Milestone, id)
    if obj.project_id != data.project_id:
        raise HTTPException(422, "里程碑不可移动至其他项目")
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before, project_id=obj.project_id)
    db.commit()
    return record(obj)

@router.delete("/{id}", status_code=204)
def delete_milestone(id: int, db: DB):
    obj = require(db, Milestone, id)
    audit(db, obj, record(obj), action="删除", project_id=obj.project_id)
    db.delete(obj)
    db.commit()
