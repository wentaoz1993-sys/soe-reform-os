"""Fictional, idempotent phase-two examples; never resets existing records."""
from datetime import date, timedelta
from pathlib import Path
from sqlalchemy import select
from backend.app.models import Company, Project
from backend.app.phase2_models import StructureVersion, WorkflowTemplate, KpiScheme, ProjectNode, ReportRecord
from backend.app.phase2_schemas import VersionInput, TemplateInput, SchemeInput, IndicatorInput, ApplyInput, NodeInput, CopyInput, EntriesInput, ReportInput
from backend.app.routers.structures import create as create_version, copy as copy_version, edit as edit_entries
from backend.app.routers.workflows import create_template, apply_template, edit_node
from backend.app.routers.kpis import create_scheme, create_indicator
from backend.app.routers.reports import generate_report

SPECS = [
    ('企业注销', '法人主体压减', ['内部决策', '清算与资产核查', '债权人通知及公告', '主管部门事项核实', '税务办理', '工商注销办理', '产权登记注销', '档案归集']),
    ('吸收合并', '企业吸收合并', ['内部决策', '审计评估', '主管部门审批', '债权人通知及公告', '税务办理', '工商办理', '产权登记变更', '档案归集']),
    ('股权无偿划转', '股权无偿划转', ['内部决策', '审计及评估事项核实', '主管部门审批', '划转协议及交接', '税务事项核实', '工商办理', '产权登记变更', '档案归集']),
    ('注册资本减资', '注册资本减资', ['内部决策', '财务及债务核查', '主管部门审批事项核实', '债权人通知及公告', '税务事项核实', '工商办理', '产权登记变更', '档案归集']),
]
def seed_phase2(db):
    companies = db.scalars(select(Company).where(Company.credit_code.like('DEMO%')).order_by(Company.id)).all()
    if not companies:
        return
    if not db.scalar(select(StructureVersion.id).where(StructureVersion.name == '集团现状（虚构演示）')):
        create_version(VersionInput(name='集团现状（虚构演示）', baseline_date=date.today(), description='从虚构演示企业档案采集的独立快照'), db)
    for name, kind, nodes in SPECS:
        title = name + '（虚构通用模板）'
        template = db.scalar(select(WorkflowTemplate).where(WorkflowTemplate.name == title))
        if not template:
            created = create_template(TemplateInput(name=title, project_type=kind,
                description='虚构通用工作清单，节点及顺序需经个案核实，不代表法定必经步骤。',
                nodes=[dict(name=n, position=j+1, description=f'{n}工作记录（虚构示例）',
                    prerequisites='核实适用条件及前序材料；本提示不自动阻断节点推进。',
                    materials='相关方案、工作记录及证明材料清单（按个案补充）', suggested_days=7) for j,n in enumerate(nodes)]), db)
            template = db.get(WorkflowTemplate, created['id'])
        if kind == '股权无偿划转':
            p = db.scalar(select(Project).where(Project.project_type == kind, Project.name.like('%虚构演示%')))
            if p and not db.scalar(select(ProjectNode.id).where(ProjectNode.project_id == p.id)):
                workflow = apply_template(p.id, ApplyInput(template_id=template.id, start_date=date.today()-timedelta(days=25)), db)
                first = workflow['nodes'][0]
                edit_node(first['id'], NodeInput(status='已完成', planned_end_date=first['planned_end_date'], notes='虚构演示节点办理记录'), db)
    name = '2026年度改革目标责任方案（虚构演示）'
    if not db.scalar(select(KpiScheme.id).where(KpiScheme.name == name)):
        scheme = create_scheme(SchemeInput(year=2026, name=name, version_note='演示v1；全部数值虚构，仅示范管理口径'), db)
        specs = [('营业收入', 10000, 8200, '万元', 25, 90), ('利润总额', 1000, 950, '万元', 20, 80),
                 ('法人压减完成情况', 5, 3, '户', 20, 80), ('重点任务完成数', 10, 9, '项', 15, 80),
                 ('产权登记补全数', None, None, '户', 10, 80), ('改革工作质量', None, None, '', 10, None)]
        for j, (title, target, actual, unit, weight, threshold) in enumerate(specs):
            create_indicator(IndicatorInput(scheme_id=scheme['id'], name=title, definition='虚构演示目标责任指标',
                category='定性' if j==5 else '定量', company_id=companies[0].id, target=target, actual=actual,
                unit=unit, weight=weight, data_scope='2026年度虚构演示台账', calculation_rule='人工评定等级' if j==5 else '实际值 / 目标值 × 100%',
                warning_threshold=threshold, updated_date=date.today(), rating='良' if j==5 else None,
                rating_notes='演示人工评定，具体依据待补充' if j==5 else ''), db)

    proposed_name = '股权划转拟调整（虚构演示）'
    if not db.scalar(select(StructureVersion.id).where(StructureVersion.name == proposed_name)):
        current = db.scalar(select(StructureVersion).where(StructureVersion.name == '集团现状（虚构演示）'))
        draft = copy_version(current.id, CopyInput(name=proposed_name), db)
        entries = [{k:e[k] for k in ('company_id','company_name','parent_id','shareholders')} for e in draft['entries']]
        candidate = next((e for e in entries if e['parent_id'] is not None), None)
        if candidate and candidate['shareholders']:
            candidate['shareholders'] = [{'name':candidate['shareholders'][0]['name'], 'ratio':80}, {'name':'虚构新增出资人（演示）', 'ratio':20}]
            edit_entries(draft['id'], EntriesInput(entries=entries), db)
    report_title = '改革工作月报（虚构演示种子快照）'
    if not db.scalar(select(ReportRecord.id).where(ReportRecord.title == report_title)):
        ids = list(db.scalars(select(Project.id).where(Project.name.like('%虚构演示%'))))
        if ids:
            from backend.app.file_storage import storage_root_for
            root = storage_root_for(db.get_bind()) / 'reports'
            generate_report(ReportInput(report_type='改革工作月报', period_start=date.today().replace(day=1),
                period_end=date.today(), project_ids=ids, title=report_title), db, root)
