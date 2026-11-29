"""Local XLSX templates and independently validated row imports."""
from datetime import date, datetime
from io import BytesIO
from zipfile import ZipFile, BadZipFile
from itertools import islice
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import Response
from openpyxl import Workbook, load_workbook
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from ..models import Company, OperationLog
from ..phase2_models import KpiScheme
from ..schemas import CompanyInput, ProjectInput, PROJECT_TYPES, PROJECT_STATUSES
from ..phase2_schemas import IndicatorInput
from ..services import DB
from .companies import create_company
from .projects import create_project
from .kpis import create_indicator

router = APIRouter(prefix='/api/imports', tags=['Excel导入'])
SPECS = {
 'companies': (
  ['企业全称','简称','信用代码','层级','企业类型','注册资本','实缴资本','父级企业全称','主责主业','存续状态','工商状态','产权登记状态'],
  ['虚构导入示例企业','虚构导入示例','DEMOIMPORT00000001',1,'国有独资',100,100,'','虚构示例','存续','正常','已登记']),
 'projects': (
  ['项目名称','所属企业全称','改革类型','工作目标','责任部门','责任人','开始日期','计划完成日期','项目状态','存在问题','下一步措施'],
  ['虚构导入示例项目','请替换为本租户企业全称','组织机构优化','虚构示例目标','虚构改革部','虚构经办人','2026-01-01','2026-12-31','未启动','','']),
 'indicators': (
  ['方案名称','年度','指标名称','责任企业全称','类别','目标值','实际值','单位','权重','预警阈值','更新日期','人工等级','评定说明'],
  ['请替换为本租户方案名称',2026,'虚构导入示例指标','请替换为本租户企业全称','定量',100,50,'项',10,80,'2026-01-01','',''])}

async def read_upload(request, limit=20*1024*1024):
    chunks, size = [], 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise HTTPException(413, '文件超过允许大小')
        chunks.append(chunk)
    if not size:
        raise HTTPException(422, '文件为空')
    return b''.join(chunks)

def check_kind(kind):
    if kind not in SPECS:
        raise HTTPException(404, '导入类型不存在')

@router.get('/{kind}/template')
def template(kind: str):
    check_kind(kind)
    wb = Workbook()
    ws = wb.active
    ws.title = '导入数据'
    ws.append(SPECS[kind][0]); ws.append(SPECS[kind][1])
    ws.freeze_panes = 'A2'
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 24
    info = wb.create_sheet('填写说明')
    for line in ['所有示例均为虚构；请替换或删除示例行。请勿修改首行表头。',
        '外键按本租户企业全称精确匹配；指标方案按名称和年度匹配；同名多条时拒绝。',
        '日期使用YYYY-MM-DD或Excel日期；禁止公式；空白行跳过；最多5000行。',
        '企业必填：全称、简称、信用代码、层级、企业类型、注册/实缴资本。企业类型：国有独资/国有全资/国有控股/国有参股/其他。',
        '存续状态：存续/注销/吊销/其他；工商状态：正常/异常/办理中/其他；产权登记：已登记/未登记/办理中。',
        '项目除存在问题、下一步措施外全部必填。改革类型：'+ '/'.join(PROJECT_TYPES),
        '项目状态：'+ '/'.join(PROJECT_STATUSES),
        '指标必填：方案名称、年度、指标名称、责任企业全称、类别、权重。类别：定量/定性；人工等级：优/良/中/差。',
        '合法行立即入库，失败行不入库；再次上传不自动覆盖旧记录（重复企业代码会拒绝）。']:
        info.append([line])
    out = BytesIO(); wb.save(out)
    return Response(out.getvalue(), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', headers={'Content-Disposition':f'attachment; filename="{kind}-template.xlsx"'})

def match(db, model, name, **extra):
    if not name:
        raise ValueError('关联名称必填')
    stmt = select(model).where(model.name == str(name).strip())
    for key, value in extra.items():
        stmt = stmt.where(getattr(model, key) == value)
    rows = db.scalars(stmt).all()
    if len(rows) != 1:
        raise ValueError(f'名称“{name}”匹配{len(rows)}条，请核对本租户名称及年度')
    return rows[0].id

def enum(value, choices, default=None):
    value = value or default
    if value not in choices:
        raise ValueError(f'枚举值“{value}”不合法，可选：'+ '/'.join(choices))
    return value

def excel_date(value):
    return value.date() if isinstance(value, datetime) else value

def import_row(kind, v, db):
    if kind == 'companies':
        obj = CompanyInput(name=v[0],short_name=v[1],credit_code=v[2],level=v[3],
            company_type=enum(v[4],['国有独资','国有全资','国有控股','国有参股','其他']),registered_capital=v[5],paid_capital=v[6],
            parent_id=match(db,Company,v[7]) if v[7] else None,business=v[8] or '',
            survival_status=enum(v[9],['存续','注销','吊销','其他'],'存续'),business_status=enum(v[10],['正常','异常','办理中','其他'],'正常'),
            property_status=enum(v[11],['已登记','未登记','办理中'],'已登记'))
        return create_company(obj, db)
    if kind == 'projects':
        obj = ProjectInput(name=v[0],company_id=match(db,Company,v[1]),project_type=v[2],goal=v[3],department=v[4],owner=v[5],
            start_date=excel_date(v[6]),planned_end_date=excel_date(v[7]),status=v[8],issues=v[9] or '',next_steps=v[10] or '')
        return create_project(obj,db)
    obj = IndicatorInput(scheme_id=match(db,KpiScheme,v[0],year=v[1]),name=v[2],company_id=match(db,Company,v[3]),category=v[4],
        target=v[5],actual=v[6],unit=v[7] or '',weight=v[8],warning_threshold=v[9],updated_date=excel_date(v[10]),rating=v[11],rating_notes=v[12] or '')
    return create_indicator(obj,db)

def import_log(db, kind, message):
    user = db.info['user']
    db.add(OperationLog(object_type='imports',object_id=0,project_id=None,action='批量导入',field=kind,old_value=None,new_value=message,actor_id=user['id'],actor_name=user['name']))
    db.commit()

@router.post('/{kind}')
async def upload(kind: str, request: Request, db: DB):
    check_kind(kind)
    if kind == 'companies' and db.info['user']['role'] != '系统管理员':
        raise HTTPException(403, '企业档案批量新建仅管理员可用')
    wb = None
    try:
        content = await read_upload(request)
        with ZipFile(BytesIO(content)) as archive:
            if len(archive.infolist()) > 1000 or sum(i.file_size for i in archive.infolist()) > 50*1024*1024:
                raise ValueError('工作簿解压体积过大')
        wb = load_workbook(BytesIO(content), read_only=True, data_only=False)
        ws = wb.worksheets[0]
        if ws.max_row and ws.max_row > 5001 or ws.max_column and ws.max_column > len(SPECS[kind][0]):
            raise ValueError('超过5000行或包含多余列')
        rows = ws.iter_rows()
        header = [c.value for c in next(rows)]
        if header != SPECS[kind][0]:
            raise ValueError('表头错误；请使用对应模板且勿改变列顺序')
        rows = list(islice(rows, 5001))
        if len(rows) > 5000:
            raise ValueError('超过5000行')
    except HTTPException as exc:
        import_log(db,kind,'整表拒绝：'+str(exc.detail))
        raise
    except Exception as exc:
        import_log(db,kind,'整表拒绝：'+str(exc))
        raise HTTPException(422,'无法导入：'+str(exc))
    finally:
        if wb is not None:
            wb.close()
    result = {'success':0,'failed':0,'errors':[],'imported':[]}
    try:
        for rownum, cells in enumerate(rows, start=2):
            if rownum > 5001:
                raise HTTPException(422,'超过5000行')
            values = [c.value.strip() if isinstance(c.value,str) else c.value for c in cells]
            if all(v is None or v == '' for v in values):
                continue
            try:
                if any(c.data_type == 'f' for c in cells):
                    raise ValueError('不接受Excel公式，请粘贴为值')
                values = [None if v == '' else v for v in values]
                saved = import_row(kind, values, db)
                result['success'] += 1
                result['imported'].append({'row':rownum,'id':saved['id']})
            except (ValidationError, ValueError, HTTPException, IntegrityError) as exc:
                db.rollback()
                result['failed'] += 1
                error = exc.detail if isinstance(exc,HTTPException) else '唯一性或关联冲突' if isinstance(exc,IntegrityError) else str(exc)
                result['errors'].append({'row':rownum,'reason':error})
                import_log(db,kind,f'第{rownum}行失败：{error}')
    finally:
        wb.close()
    import_log(db,kind,f"成功{result['success']}行；失败{result['failed']}行")
    return result
