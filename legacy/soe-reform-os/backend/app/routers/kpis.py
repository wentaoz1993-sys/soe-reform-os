from decimal import Decimal
from fastapi import APIRouter, HTTPException
from sqlalchemy import select
from ..models import Company
from ..phase2_models import KpiScheme, KpiIndicator
from ..phase2_schemas import SchemeInput, IndicatorInput
from ..services import DB, require, record, audit, update_fields
router = APIRouter(prefix='/api', tags=['目标责任考核'])
def indicator_view(obj):
    rate = obj.actual / obj.target * 100 if obj.category == '定量' and obj.target not in (None, 0) and obj.actual is not None else None
    return {**record(obj), 'completion_rate': round(rate, 2) if rate is not None else None,
            'completion_label': '不适用（人工评定）' if obj.category == '定性' else ('待补充' if rate is None else f'{round(rate, 2)}%'),
            'gap': round(obj.actual - obj.target, 4) if obj.category == '定量' and obj.actual is not None and obj.target is not None else None,
            'is_warning': rate is not None and obj.warning_threshold is not None and rate < obj.warning_threshold}
def scheme_view(obj):
    total = sum((Decimal(str(i.weight)) for i in obj.indicators), Decimal(0))
    return {**record(obj), 'indicators': [indicator_view(i) for i in obj.indicators], 'weight_total': float(total),
            'weight_notice': '' if total == 100 else f'权重合计为{float(total):g}%，不等于100%，请核实',
            'notice': '系统不生成正式考核得分'}
@router.get('/kpi-schemes')
def list_schemes(db: DB, year: int | None = None):
    stmt = select(KpiScheme).order_by(KpiScheme.year.desc(), KpiScheme.id.desc())
    if year is not None:
        stmt = stmt.where(KpiScheme.year == year)
    return [scheme_view(s) for s in db.scalars(stmt)]
@router.post('/kpi-schemes', status_code=201)
def create_scheme(data: SchemeInput, db: DB):
    obj = KpiScheme(**data.model_dump())
    db.add(obj)
    db.flush()
    audit(db, obj, action='新建')
    db.commit()
    return scheme_view(obj)
@router.put('/kpi-schemes/{id}')
def edit_scheme(id: int, data: SchemeInput, db: DB):
    obj = require(db, KpiScheme, id)
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before)
    db.commit()
    return scheme_view(obj)
@router.delete('/kpi-schemes/{id}', status_code=204)
def delete_scheme(id: int, db: DB):
    obj = require(db, KpiScheme, id)
    audit(db, obj, record(obj), action='删除')
    db.delete(obj)
    db.commit()
@router.post('/kpi-indicators', status_code=201)
def create_indicator(data: IndicatorInput, db: DB):
    require(db, KpiScheme, data.scheme_id)
    require(db, Company, data.company_id)
    obj = KpiIndicator(**data.model_dump())
    db.add(obj)
    db.flush()
    audit(db, obj, action='新建')
    db.commit()
    return indicator_view(obj)
@router.put('/kpi-indicators/{id}')
def edit_indicator(id: int, data: IndicatorInput, db: DB):
    obj = require(db, KpiIndicator, id)
    if obj.scheme_id != data.scheme_id:
        raise HTTPException(422, '不能跨考核方案移动指标')
    require(db, Company, data.company_id)
    before = record(obj)
    update_fields(obj, data.model_dump())
    audit(db, obj, before)
    db.commit()
    return indicator_view(obj)
@router.delete('/kpi-indicators/{id}', status_code=204)
def delete_indicator(id: int, db: DB):
    obj = require(db, KpiIndicator, id)
    audit(db, obj, record(obj), action='删除')
    db.delete(obj)
    db.commit()
