from datetime import datetime, timezone
from typing import Literal
from pydantic import Field
from fastapi import APIRouter, HTTPException
from sqlalchemy import select, update
from ..approval_models import Approval
from ..models import Project
from ..schemas import Input, Status
from ..services import DB, require, record, audit
from ..auth import ADMIN, LEADER, OPERATOR
router = APIRouter(prefix='/api/approvals', tags=['项目状态审批'])
class Submit(Input):
    project_id: int
    to_status: Status
    request_note: str = Field(default='',max_length=4000)
class Decision(Input):
    decision: Literal['已通过','已驳回']
    opinion: str = Field(min_length=1,max_length=4000)

@router.get('')
def listing(db: DB, project_id: int | None = None, status: Literal['待审批','已通过','已驳回'] | None = None):
    stmt = select(Approval)
    if project_id is not None:
        require(db,Project,project_id)
        stmt = stmt.where(Approval.project_id == project_id)
    if status:
        stmt = stmt.where(Approval.status == status)
    return [record(a) for a in db.scalars(stmt.order_by(Approval.id.desc()))]

@router.post('',status_code=201)
def submit(data: Submit, db: DB):
    user = db.info['user']
    if user['role'] not in (ADMIN, OPERATOR):
        raise HTTPException(403,'仅经办或管理员可提交申请')
    p = require(db,Project,data.project_id)
    if data.to_status == p.status:
        raise HTTPException(422,'申请状态与当前状态相同')
    if db.scalar(select(Approval.id).where(Approval.project_id == p.id, Approval.status == '待审批')):
        raise HTTPException(409,'该项目已有待审批申请')
    obj = Approval(project_id=p.id,project_name=p.name,applicant_id=user['id'],applicant_name=user['name'],from_status=p.status,
        to_status=data.to_status,request_note=data.request_note,status='待审批')
    db.add(obj); db.flush(); audit(db,obj,action='提交审批',project_id=p.id);db.commit()
    return record(obj)

@router.post('/{id}/decision')
def decide(id: int, data: Decision, db: DB):
    user = db.info['user']
    if user['role'] not in (ADMIN,LEADER):
        raise HTTPException(403,'仅领导或管理员可审批')
    obj = require(db,Approval,id)
    if obj.status != '待审批':
        raise HTTPException(409,'申请已处理')
    before = record(obj)
    # Atomic claim prevents two approvers from both applying a decision.
    result = db.execute(update(Approval).where(Approval.id==id,Approval.tenant_id==user['tenant_id'],Approval.status=='待审批')
        .values(status=data.decision,approver_id=user['id'],approver_name=user['name'],opinion=data.opinion,decided_at=datetime.now(timezone.utc)))
    if result.rowcount != 1:
        raise HTTPException(409,'申请已被其他人处理')
    p = require(db,Project,obj.project_id)
    if data.decision == '已通过':
        if p.status != obj.from_status:
            raise HTTPException(409,'项目状态已变化，请驳回后重新申请')
        old = record(p);p.status=obj.to_status;audit(db,p,old,action='审批生效',project_id=p.id)
    db.refresh(obj);audit(db,obj,before,action='审批决定',project_id=p.id);db.commit()
    return record(obj)
