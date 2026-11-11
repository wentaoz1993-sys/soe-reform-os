import csv
from datetime import datetime, timezone
from io import StringIO
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import select, func
from ..models import OperationLog
from ..services import DB, record
router = APIRouter(prefix='/api/audit', tags=['操作审计'])

def filtered(db, start, end, object_type, actor, action):
    def utc(value):
        return value.replace(tzinfo=timezone.utc).astimezone(timezone.utc).replace(tzinfo=None) if value and value.tzinfo is None else value.astimezone(timezone.utc).replace(tzinfo=None) if value else None
    start, end = utc(start), utc(end)
    if start and end and start > end:
        raise HTTPException(422,'开始时间不能晚于结束时间')
    stmt = select(OperationLog).where(OperationLog.tenant_id == db.info['tenant_id'])
    if start: stmt=stmt.where(OperationLog.created_at>=start)
    if end: stmt=stmt.where(OperationLog.created_at<=end)
    if object_type: stmt=stmt.where(OperationLog.object_type==object_type)
    if actor: stmt=stmt.where(OperationLog.actor_name.contains(actor,autoescape=True))
    if action: stmt=stmt.where(OperationLog.action==action)
    return stmt

@router.get('')
def listing(db: DB, start: datetime | None=None, end: datetime | None=None, object_type: str='', actor: str='', action: str='', page: int=Query(1,ge=1),page_size: int=Query(25,ge=1,le=100)):
    stmt=filtered(db,start,end,object_type,actor,action)
    count=db.scalar(select(func.count()).select_from(stmt.subquery()))
    rows=db.scalars(stmt.order_by(OperationLog.id.desc()).offset((page-1)*page_size).limit(page_size)).all()
    return {'total':count,'page':page,'page_size':page_size,'items':[record(r) for r in rows]}

@router.get('/csv')
def export(db: DB, start: datetime | None=None, end: datetime | None=None, object_type: str='', actor: str='', action: str=''):
    rows=db.scalars(filtered(db,start,end,object_type,actor,action).order_by(OperationLog.id.desc()))
    out=StringIO();writer=csv.writer(out)
    writer.writerow(['时间','操作人','对象','对象ID','操作','字段','旧值','新值'])
    def safe(v):
        s='' if v is None else str(v)
        return "'"+s if s.lstrip().startswith(('=','+','-','@')) or s.startswith(('\t','\r','\n')) else s
    for r in rows:
        writer.writerow([safe(v) for v in [r.created_at.isoformat(),r.actor_name,r.object_type,r.object_id,r.action,r.field,r.old_value,r.new_value]])
    return Response('\ufeff'+out.getvalue(),media_type='text/csv; charset=utf-8',headers={'Content-Disposition':'attachment; filename="operation-logs.csv"'})
