from datetime import datetime, timezone
from uuid import uuid4
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import FileResponse, Response
from io import BytesIO
from openpyxl import Workbook
from sqlalchemy import select
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from ..models import Project, Company
from ..phase2_models import ReportRecord, KpiScheme
from ..phase2_schemas import ReportInput
from ..services import DB, require, record, project_view, audit
from ..file_storage import safe_path
from ..report_layout import set_page_setup
from ..local_summary import summarize, LABEL
from .workflows import workflow_view
from .kpis import scheme_view
router = APIRouter(prefix='/api/reports', tags=['改革报告'])
HEADINGS = ['一、总体进展', '二、重点任务完成情况', '三、存在问题', '四、下一步工作安排', '五、需要协调解决的事项']
def report_view(obj, detail=True):
    return {k: v for k, v in record(obj).items() if k != 'storage_name' and (detail or k != 'snapshot')}
def build_snapshot(data, db):
    projects = [require(db, Project, id) for id in data.project_ids]
    user = db.info.get('user')
    if user and user['role'] == '业务经办' and any(p.company_id != user['company_id'] for p in projects):
        raise HTTPException(403, '经办仅能生成本单位项目报告')
    start, end = data.period_start, data.period_end
    snap_projects, achievements, issues, next_steps, coordination = [], [], [], [], []
    for p in projects:
        updates = [record(u) for u in p.updates if start <= u.created_at.date() <= end]
        milestones = [record(m) for m in p.milestones if m.status == '已完成' and m.actual_end_date and start <= m.actual_end_date <= end]
        workflow = workflow_view(db, p.id)
        finished_nodes = [n for n in workflow['nodes'] if n['status'] == '已完成' and n['actual_end_date'] and str(start) <= n['actual_end_date'] <= str(end)]
        risks = [record(r) for r in p.risks if r.status == '开放']
        pv = project_view(p)
        snap_projects.append({**pv, 'period_updates': updates, 'period_completed_milestones': milestones,
            'workflow': workflow, 'open_risks': risks})
        accomplishments = [f"已完成里程碑：{m['name']}（{m['actual_end_date']}）" for m in milestones]
        accomplishments += [f"已完成专项节点：{n['name']}（{n['actual_end_date']}）" for n in finished_nodes]
        accomplishments += [f"{u['created_at'][:10]}进展记录：{u['progress']}" for u in updates]
        achievements.append(f"{p.name}：" + ('；'.join(accomplishments) or '待补充（周期内无完成节点或进展记录）'))
        issues.append(f"{p.name}：项目问题：{p.issues or '待补充'}；开放风险：" + ('；'.join(r['description'] for r in risks) or '待补充（无开放风险记录）'))
        next_steps.append(f"{p.name}：{p.next_steps or '待补充'}")
        for r in risks:
            if r['level'] == '高':
                coordination.append(f"{p.name}：高等级开放风险：{r['description']}；应对措施：{r['mitigation'] or '待补充'}")
        if pv['is_overdue']:
            coordination.append(f'{p.name}：项目逾期，计划完成日期{p.planned_end_date}；协调安排待补充')
    overview = [f'纳入项目{len(projects)}项；生成时已完成{sum(p.status == "已完成" for p in projects)}项，逾期{sum(p["is_overdue"] for p in snap_projects)}项。']
    overview += [f"{p['name']}：当前状态{p['status']}；里程碑进度{p['calculated_progress']}%；展示进度{p['progress']}%（{p['progress_source']}）；专项办理{p['workflow']['completed']}/{p['workflow']['total']}（{p['workflow']['progress']}%）。" for p in snap_projects]
    sections = [dict(title=title, paragraphs=lines or ['待补充']) for title, lines in zip(HEADINGS, [overview, achievements, issues, next_steps, coordination])]
    schemes = []
    if data.report_type == '目标责任考核进展表':
        selected = [require(db, KpiScheme, data.scheme_id)] if data.scheme_id else db.scalars(select(KpiScheme).where(KpiScheme.year == end.year)).all()
        schemes = [scheme_view(s) for s in selected]
        for scheme in schemes:
            for i in scheme['indicators']:
                i['company_name'] = require(db, Company, i['company_id']).name
    return {'scope_note': '总体状态、问题、措施、风险及考核指标为生成时数据库快照；重点任务取所选周期内的进展与已完成节点。项目状态无实际完成日期，不认定为本期成果。考核方案为独立范围，未选方案时纳入周期结束年度全部方案。',
            'period_start': str(start), 'period_end': str(end), 'projects': snap_projects, 'sections': sections, 'kpi_schemes': schemes}
KPI_HEADERS = ['指标', '责任单位', '类别', '目标', '实际', '单位', '完成率/等级', '权重']
def indicator_row(i):
    values = [i['name'], i['company_name'], i['category'], i['target'], i['actual'], i['unit'],
              i['rating'] if i['category'] == '定性' else i['completion_label'], f"{i['weight']}%"]
    return ['待补充' if v is None or v == '' else str(v) for v in values]

def xlsx_bytes(obj):
    wb = Workbook()
    ws = wb.active
    ws.title = '考核进展表'
    ws.append([obj.title])
    ws.append([f'{obj.period_start} 至 {obj.period_end}'])
    ws.append(['系统不生成正式考核得分'])
    for scheme in obj.snapshot['kpi_schemes']:
        ws.append([f"{scheme['year']}年度 {scheme['name']}", scheme['weight_notice'] or '权重合计100%'])
        ws.append(KPI_HEADERS)
        for i in scheme['indicators']:
            ws.append(indicator_row(i))
            if i['category'] == '定性':
                ws.append([f"{i['name']}人工评定说明", i['rating_notes'] or '待补充'])
        if not scheme['indicators']:
            ws.append(['待补充'])
    if not obj.snapshot['kpi_schemes']:
        ws.append(['待补充（无匹配考核方案）'])
    # All exported text is literal, including user-entered leading '='.
    for row in ws:
        for cell in row:
            if isinstance(cell.value, str):
                cell.data_type = 's'
    for col in 'ABCDEFGH':
        ws.column_dimensions[col].width = 24
    if obj.snapshot.get('local_summary'):
        summary = wb.create_sheet('本地摘要')
        for line in [LABEL, '人工编辑后的初稿' if obj.snapshot['local_summary']['edited'] else '未经人工编辑的初稿', obj.snapshot['local_summary']['text']]:
            summary.append([line])
            summary.cell(summary.max_row, 1).data_type = 's'
        summary.column_dimensions['A'].width = 100
    out = BytesIO()
    wb.save(out)
    return out.getvalue()

def write_docx(obj, path):
    doc = Document()
    set_page_setup(doc, 'report')
    style = doc.styles['Normal']
    style.font.name = '仿宋_GB2312'
    style.font.size = Pt(16)
    style.paragraph_format.line_spacing = Pt(28)
    style.element.rPr.rFonts.set(qn('w:eastAsia'), '仿宋_GB2312')
    doc.add_heading(obj.title, 0)
    doc.add_paragraph(f'报告类型：{obj.report_type}｜周期：{obj.period_start} 至 {obj.period_end}')
    doc.add_paragraph(obj.snapshot['scope_note'])
    summary = obj.snapshot.get('local_summary')
    if summary:
        doc.add_heading('本地智能摘要初稿', 1)
        doc.add_paragraph(LABEL)
        doc.add_paragraph('此段经人工编辑；原始模板摘要保存在快照中。' if summary['edited'] else '规则模板初稿，需人工核实。')
        for line in summary['text'].splitlines():
            doc.add_paragraph(line)
    for section in obj.snapshot['sections']:
        doc.add_heading(section['title'], 1)
        for paragraph in section['paragraphs']:
            doc.add_paragraph(paragraph)
    if obj.report_type == '目标责任考核进展表':
        doc.add_heading('附表：目标责任考核指标进展', 1)
        doc.add_paragraph('系统不生成正式考核得分；完成率=实际值/目标值，目标为0或缺失时待补充。')
        if not obj.snapshot['kpi_schemes']:
            doc.add_paragraph('待补充（无匹配考核方案）')
        for scheme in obj.snapshot['kpi_schemes']:
            doc.add_paragraph(f"{scheme['year']}年度 {scheme['name']}；{scheme['weight_notice'] or '权重合计100%'}")
            table = doc.add_table(rows=1, cols=8)
            table.style = 'Table Grid'
            for c, title in zip(table.rows[0].cells, KPI_HEADERS):
                c.text = title
            for i in scheme['indicators']:
                for c, value in zip(table.add_row().cells, indicator_row(i)):
                    c.text = value
                if i['category'] == '定性':
                    doc.add_paragraph(f"{i['name']}人工评定说明：{i['rating_notes'] or '待补充'}")
    doc.add_paragraph(f"生成时间：{obj.created_at.strftime('%Y-%m-%d %H:%M:%S')} UTC\n国企改革智能驾驶舱 · 数据台账汇总")
    doc.save(path)
@router.get('')
def listing(db: DB):
    return [report_view(r, False) for r in db.scalars(select(ReportRecord).order_by(ReportRecord.id.desc()))]
@router.post('', status_code=201)
def generate(data: ReportInput, request: Request, db: DB):
    return generate_report(data, db, request.app.state.report_dir)

def generate_report(data, db, root):
    snapshot = build_snapshot(data, db)
    snapshot['local_summary'] = summarize(snapshot)
    if data.draft_text is not None:
        snapshot['local_summary']['text'] = data.draft_text
        snapshot['local_summary']['edited'] = data.draft_text != snapshot['local_summary']['original_text']
    name = f'{uuid4().hex}.docx'
    root.mkdir(parents=True, exist_ok=True)
    path = safe_path(root, name)
    obj = ReportRecord(report_type=data.report_type, period_start=data.period_start, period_end=data.period_end,
        project_ids=data.project_ids, snapshot=snapshot, created_at=datetime.now(timezone.utc),
        title=data.title or f'{data.report_type}（{data.period_start}—{data.period_end}）', storage_name=name)
    try:
        write_docx(obj, path)
        db.add(obj)
        db.flush()
        audit(db, obj, action='生成报告')
        db.commit()
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return report_view(obj)
@router.post('/draft')
def draft(data: ReportInput, db: DB):
    return summarize(build_snapshot(data, db))

@router.get('/{id}')
def detail(id: int, db: DB):
    return report_view(require(db, ReportRecord, id))
@router.get('/{id}/download')
def download(id: int, request: Request, db: DB):
    obj = require(db, ReportRecord, id)
    path = safe_path(request.app.state.report_dir, obj.storage_name)
    if not path.is_file():
        raise HTTPException(404, '报告文件不存在')
    return FileResponse(path, filename=f'改革报告-{id}.docx', media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document')

@router.get('/{id}/xlsx')
def download_xlsx(id: int, db: DB):
    obj = require(db, ReportRecord, id)
    if obj.report_type != '目标责任考核进展表':
        raise HTTPException(422, '仅考核进展表支持 XLSX')
    return Response(xlsx_bytes(obj), media_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                    headers={'Content-Disposition': f'attachment; filename="kpi-report-{id}.xlsx"'})
