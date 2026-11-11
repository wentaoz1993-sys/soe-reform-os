from copy import deepcopy
from decimal import Decimal
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from ..models import Company
from ..phase2_models import StructureVersion, StructureEntry
from ..phase2_schemas import VersionInput, CopyInput, EntriesInput
from ..services import DB, require, record, audit

router = APIRouter(prefix='/api/structure-versions', tags=['股权结构版本'])
def version_view(obj):
    entries = []
    for e in obj.entries:
        total = sum((Decimal(str(s['ratio'])) for s in e.shareholders), Decimal(0))
        entries.append({**record(e), 'shareholder_total': float(total),
                        'notice': '持股比例合计不足100%，可补充登记' if total < 100 else ''})
    return {**record(obj), 'entries': entries}
@router.get('')
def listing(db: DB):
    return [version_view(v) for v in db.scalars(select(StructureVersion).order_by(StructureVersion.id.desc()))]
@router.post('', status_code=201)
def create(data: VersionInput, db: DB):
    obj = StructureVersion(**data.model_dump())
    obj.entries = [StructureEntry(company_id=c.id, company_name=c.name, parent_id=c.parent_id,
        shareholders=[{'name': s.name, 'ratio': str(s.ratio)} for s in c.shareholders]) for c in db.scalars(select(Company))]
    db.add(obj)
    db.flush()
    audit(db, obj, action='新建')
    for entry in obj.entries:
        audit(db, entry, action='新建')
    db.commit()
    return version_view(obj)
@router.get('/compare')
def compare(left_id: int, right_id: int, db: DB):
    left = require(db, StructureVersion, left_id)
    right = require(db, StructureVersion, right_id)
    a = {e.company_id: e for e in left.entries}
    b = {e.company_id: e for e in right.entries}
    differences = []
    def diff(cid, name, kind, field, old, new):
        differences.append(dict(company_id=cid, company_name=name, kind=kind, field=field, old=old, new=new))
    for cid in sorted(a.keys() | b.keys()):
        x, y = a.get(cid), b.get(cid)
        if x is None or y is None:
            e = x or y
            diff(cid, e.company_name, '新增' if x is None else '删除', '企业', record(x) if x else None, record(y) if y else None)
            continue
        if x.parent_id != y.parent_id:
            diff(cid, y.company_name, '父级变化', 'parent_id', x.parent_id, y.parent_id)
        if x.company_name != y.company_name:
            diff(cid, y.company_name, '名称变化', 'company_name', x.company_name, y.company_name)
        sx, sy = {s['name']: s['ratio'] for s in x.shareholders}, {s['name']: s['ratio'] for s in y.shareholders}
        for name in sorted(sx.keys() | sy.keys()):
            old, new = sx.get(name), sy.get(name)
            if old is None or new is None:
                diff(cid, y.company_name, '新增' if old is None else '删除', name, old, new)
            elif float(old) != float(new):
                diff(cid, y.company_name, '比例变化', name, float(old), float(new))
    return {'left_id': left_id, 'right_id': right_id, 'differences': differences}
@router.get('/{id}')
def detail(id: int, db: DB):
    return version_view(require(db, StructureVersion, id))
@router.post('/{id}/copy', status_code=201)
def copy(id: int, data: CopyInput, db: DB):
    source = require(db, StructureVersion, id)
    if source.kind != '现状':
        raise HTTPException(422, '请从现状版本复制拟调整版本')
    obj = StructureVersion(name=data.name, kind='拟调整', baseline_date=source.baseline_date, description=source.description)
    obj.entries = [StructureEntry(company_id=e.company_id, company_name=e.company_name, parent_id=e.parent_id,
        shareholders=deepcopy(e.shareholders)) for e in source.entries]
    db.add(obj)
    db.flush()
    audit(db, obj, action='复制')
    for e in obj.entries:
        audit(db, e, action='新建')
    db.commit()
    return version_view(obj)
@router.put('/{id}/entries')
def edit(id: int, data: EntriesInput, db: DB):
    obj = require(db, StructureVersion, id)
    if obj.kind != '拟调整':
        raise HTTPException(409, '现状快照只读，请复制为拟调整版本后编辑')
    before = {e.company_id: e for e in obj.entries}
    for e in data.entries:
        if e.company_id not in before:
            require(db, Company, e.company_id)
    for e in obj.entries:
        audit(db, e, record(e), action='删除')
    obj.entries = [StructureEntry(**e.model_dump(mode='json')) for e in data.entries]
    db.flush()
    for e in obj.entries:
        audit(db, e, action='新建')
    db.commit()
    return version_view(obj)
@router.delete('/{id}', status_code=204)
def delete(id: int, db: DB):
    obj = require(db, StructureVersion, id)
    audit(db, obj, record(obj), action='删除')
    db.delete(obj)
    db.commit()
