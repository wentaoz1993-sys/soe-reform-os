from copy import deepcopy
from datetime import date, timedelta
from io import BytesIO
import json
from docx import Document
import pytest
from sqlalchemy import select
from backend.tests.test_acceptance import company, project, milestone, post
from backend.app.phase2_models import ProofFile, ReportRecord
from backend.app.phase2_schemas import DISCLAIMER
from backend.app.routers.reports import HEADINGS
from backend.app.file_storage import MAX_FILE_SIZE
from backend.seed import seed


def setup_project(client, **kwargs):
    c = post(client, '/api/companies', company())
    return post(client, '/api/projects', project(c['id'], **kwargs))

def template_data(**kwargs):
    values = dict(name='虚构股权划转工作清单', project_type='股权无偿划转', description='虚构示例', nodes=[
        dict(name='内部决策', position=1, prerequisites='核实权限', materials='方案、会议记录', suggested_days=1),
        dict(name='产权登记变更', position=2, materials='登记材料', suggested_days=2)])
    return {**values, **kwargs}

def setup_workflow(client):
    p = setup_project(client, project_type='股权无偿划转')
    t = post(client, '/api/workflow-templates', template_data())
    w = post(client, f"/api/projects/{p['id']}/workflow", dict(template_id=t['id'], start_date=str(date.today()-timedelta(days=10))))
    return p, t, w

def entry_data(version):
    return {'entries': [{k: e[k] for k in ('company_id', 'company_name', 'parent_id', 'shareholders')} for e in version['entries']]}

def test_structure_snapshot_copy_compare_and_atomic_validation(client):
    group = post(client, '/api/companies', company())
    child = post(client, '/api/companies', {**company('虚构子企业', 'DEMO00000000000102'), 'level': 2, 'parent_id': group['id']})
    v = post(client, '/api/structure-versions', dict(name='现状', baseline_date=str(date.today())))
    copy = post(client, f"/api/structure-versions/{v['id']}/copy", {'name': '拟调整'})
    body = entry_data(copy)
    body['entries'][1]['shareholders'] = [{'name': '虚构出资人', 'ratio': 75}, {'name': '虚构新股东', 'ratio': 20}]
    body['entries'][1]['parent_id'] = None
    response = client.put(f"/api/structure-versions/{copy['id']}/entries", json=body)
    assert response.status_code == 200, response.text
    assert '不足100%' in response.json()['entries'][1]['notice']
    diff = client.get('/api/structure-versions/compare', params={'left_id': v['id'], 'right_id': copy['id']}).json()['differences']
    assert {d['kind'] for d in diff} == {'新增', '比例变化', '父级变化'}
    change = next(d for d in diff if d['kind'] == '比例变化')
    assert (change['old'], change['new']) == (100, 75)
    assert client.get(f"/api/structure-versions/{v['id']}").json()['entries'][1]['parent_id'] == group['id']
    assert client.get(f"/api/companies/{child['id']}").json()['shareholder_total'] == 100
    bad = deepcopy(body)
    bad['entries'][1]['shareholders'][0]['ratio'] = 81
    assert client.put(f"/api/structure-versions/{copy['id']}/entries", json=bad).status_code == 422
    assert client.get(f"/api/structure-versions/{copy['id']}").json()['entries'][1]['shareholder_total'] == 95
    bad = deepcopy(body)
    bad['entries'][0]['parent_id'] = child['id']
    bad['entries'][1]['parent_id'] = group['id']
    assert client.put(f"/api/structure-versions/{copy['id']}/entries", json=bad).status_code == 422
    assert client.put(f"/api/structure-versions/{v['id']}/entries", json=body).status_code == 409
    assert client.delete(f"/api/companies/{child['id']}").status_code == 204
    assert len(client.get(f"/api/structure-versions/{v['id']}").json()['entries']) == 2
    reduced = {'entries': [body['entries'][0]]}
    assert client.put(f"/api/structure-versions/{copy['id']}/entries", json=reduced).status_code == 200
    assert client.get('/api/structure-versions/compare', params={'left_id': v['id'], 'right_id': copy['id']}).json()['differences'][0]['kind'] == '删除'
    assert client.delete(f"/api/structure-versions/{copy['id']}").status_code == 204
    assert client.get(f"/api/structure-versions/{copy['id']}").status_code == 404


def test_workflow_progress_is_independent_and_template_snapshot_retained(client):
    p, t, w = setup_workflow(client)
    assert DISCLAIMER in t['description']
    assert w['total'] == 2 and w['progress'] == 0
    assert all(n['is_overdue'] for n in w['nodes'])
    n = w['nodes'][0]
    result = client.put(f"/api/project-nodes/{n['id']}", json=dict(status='已完成', planned_end_date=n['planned_end_date'], notes='虚构完成记录'))
    assert result.status_code == 200 and result.json()['actual_end_date'] == str(date.today())
    assert not result.json()['is_overdue']
    details = client.get(f"/api/projects/{p['id']}").json()
    assert details['workflow_progress'] == 50 and details['progress'] == 0
    assert client.post(f"/api/projects/{p['id']}/workflow", json={'template_id': t['id'], 'start_date': str(date.today())}).status_code == 409
    updated = template_data(name='修订版', nodes=[dict(name='新节点', position=1, suggested_days=2)])
    assert client.put(f"/api/workflow-templates/{t['id']}", json=updated).status_code == 200
    assert client.delete(f"/api/workflow-templates/{t['id']}").status_code == 204
    saved = client.get(f"/api/projects/{p['id']}/workflow").json()
    assert saved['total'] == 2 and saved['nodes'][0]['name'] == '内部决策'
    assert saved['nodes'][0]['materials'] == '方案、会议记录'
    assert client.put(f"/api/project-nodes/{n['id']}", json={'status': '已完成', 'actual_end_date': str(date.today()+timedelta(days=1))}).status_code == 422
    assert client.put(f"/api/project-nodes/{n['id']}", json={'status': '办理中', 'actual_end_date': str(date.today())}).status_code == 422
    assert client.put(f"/api/project-nodes/{n['id']}", json={'status': '办理中'}).status_code == 200
    assert client.get(f"/api/projects/{p['id']}").json()['workflow_progress'] == 0
    assert any(l['object_type'] == 'project_nodes' for l in client.get(f"/api/projects/{p['id']}/logs").json())


def test_template_validation_and_type_mismatch(client):
    p = setup_project(client)
    t = post(client, '/api/workflow-templates', template_data())
    assert client.post(f"/api/projects/{p['id']}/workflow", json={'template_id': t['id'], 'start_date': str(date.today())}).status_code == 422
    assert client.post('/api/workflow-templates', json=template_data(nodes=[])).status_code == 422
    nodes = template_data()['nodes']
    nodes[1]['position'] = 1
    assert client.post('/api/workflow-templates', json=template_data(nodes=nodes)).status_code == 422


def test_proof_upload_download_metadata_and_cleanup_on_project_delete(client, app):
    p, _, w = setup_workflow(client)
    node = w['nodes'][0]
    stream = BytesIO()
    document = Document()
    document.add_paragraph('虚构完成证明')
    document.save(stream)
    content = stream.getvalue()
    response = client.post(f"/api/project-nodes/{node['id']}/files", params={'filename': '完成证明.docx'}, content=content)
    assert response.status_code == 201, response.text
    metadata = response.json()
    assert metadata['size'] == len(content) and 'storage_name' not in metadata
    download = client.get(f"/api/proof-files/{metadata['id']}/download")
    assert download.content == content and 'attachment;' in download.headers['content-disposition']
    assert Document(BytesIO(download.content)).paragraphs[0].text == '虚构完成证明'
    assert client.get(f"/api/projects/{p['id']}/workflow").json()['nodes'][0]['files'][0]['id'] == metadata['id']
    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert client.get(f"/api/proof-files/{metadata['id']}/download").status_code == 404


@pytest.mark.parametrize('filename', ['evil.exe', '../proof.pdf', '..\\proof.pdf', '/tmp/proof.pdf', '%2e%2e%2fproof.pdf', '%252e%252e%252fproof.pdf', 'C:\\proof.pdf', 'bad\x00.pdf'])
def test_proof_rejects_illegal_names_and_paths(client, app, filename):
    _, _, w = setup_workflow(client)
    response = client.post(f"/api/project-nodes/{w['nodes'][0]['id']}/files", params={'filename': filename}, content=b'%PDF-1.4\nproof')
    assert response.status_code == 422
    assert not list(app.state.upload_dir.glob('*'))


def test_proof_rejects_oversize_empty_and_mismatched_content(client, app):
    _, _, w = setup_workflow(client)
    url = f"/api/project-nodes/{w['nodes'][0]['id']}/files?filename=proof.pdf"
    assert client.post(url, content=b'x' * (MAX_FILE_SIZE+1)).status_code == 413
    # A streaming body has no Content-Length, exercising the incremental size guard.
    assert client.post(url, content=iter([b'%PDF-', b'x' * MAX_FILE_SIZE])).status_code == 413
    assert client.post(url, content=b'').status_code == 422
    assert client.post(url, content=b'not a PDF').status_code == 422
    assert not list(app.state.upload_dir.glob('*'))
    content = b'%PDF-1.4\n' + b' ' * (MAX_FILE_SIZE-9)
    assert len(content) == MAX_FILE_SIZE
    assert client.post(url, content=content).status_code == 201


def test_download_rejects_tampered_storage_paths(client, app, tmp_path):
    _, _, w = setup_workflow(client)
    response = client.post(f"/api/project-nodes/{w['nodes'][0]['id']}/files?filename=proof.pdf", content=b'%PDF-1.4\nproof')
    assert response.status_code == 201
    file_id = response.json()['id']
    with app.state.session_factory() as db:
        db.get(ProofFile, file_id).storage_name = '../acceptance.db'
        db.commit()
    assert client.get(f'/api/proof-files/{file_id}/download').status_code == 422
    with app.state.session_factory() as db:
        db.get(ProofFile, file_id).storage_name = 'escape.pdf'
        db.commit()
    (app.state.upload_dir/'escape.pdf').symlink_to(tmp_path/'acceptance.db')
    assert client.get(f'/api/proof-files/{file_id}/download').status_code == 422


def test_kpi_calculation_missing_zero_qualitative_and_weight_notices(client):
    c = post(client, '/api/companies', company())
    s = post(client, '/api/kpi-schemes', dict(name='虚构年度考核', year=2026))
    base = dict(scheme_id=s['id'], company_id=c['id'], name='营业收入', category='定量', target=100, actual=75, weight=25, warning_threshold=80)
    i = post(client, '/api/kpi-indicators', base)
    assert i['completion_rate'] == 75 and i['gap'] == -25 and i['is_warning']
    for target in (None, 0):
        result = client.put(f"/api/kpi-indicators/{i['id']}", json={**base, 'target': target}).json()
        assert result['completion_rate'] is None and result['completion_label'] == '待补充' and not result['is_warning']
    missing = client.put(f"/api/kpi-indicators/{i['id']}", json={**base, 'actual': None}).json()
    assert missing['completion_rate'] is None
    exact = client.put(f"/api/kpi-indicators/{i['id']}", json={**base, 'actual': 80}).json()
    assert exact['completion_rate'] == 80 and not exact['is_warning']
    qualitative = dict(scheme_id=s['id'], company_id=c['id'], name='改革质量', category='定性', weight=75, rating='良', rating_notes='人工评定示例')
    q = post(client, '/api/kpi-indicators', qualitative)
    assert q['completion_rate'] is None and q['gap'] is None and not q['is_warning']
    assert not any('score' in k for k in q)
    assert client.post('/api/kpi-indicators', json={**qualitative, 'actual': 90}).status_code == 422
    assert client.post('/api/kpi-indicators', json={**qualitative, 'rating': '90分'}).status_code == 422
    scheme = client.get('/api/kpi-schemes?year=2026').json()[0]
    assert scheme['weight_total'] == 100 and not scheme['weight_notice']
    assert scheme['notice'] == '系统不生成正式考核得分'
    assert client.delete(f"/api/kpi-indicators/{q['id']}").status_code == 204
    assert '不等于100%' in client.get('/api/kpi-schemes').json()[0]['weight_notice']
    assert client.get('/api/kpi-schemes?year=2025').json() == []
    assert client.put(f"/api/kpi-schemes/{s['id']}", json={'year': 2026, 'name': '修订方案', 'version_note': 'v2'}).status_code == 200
    assert client.delete(f"/api/kpi-schemes/{s['id']}").status_code == 204
    assert client.get('/api/kpi-schemes').json() == []


def test_advanced_filters_overlap_progress_and_overdue(client):
    p = setup_project(client, start_date='2026-01-01', planned_end_date='2026-02-01', manual_progress=35)
    cid = p['company_id']
    post(client, '/api/projects', project(cid, name='虚构新项目', start_date='2026-03-01', planned_end_date='2026-12-01', manual_progress=75))
    matching = dict(search='验收', date_from='2026-02-01', date_to='2026-03-01', overdue_only=True, progress_min=35, progress_max=35)
    assert [row['id'] for row in client.get('/api/projects', params=matching).json()] == [p['id']]
    assert client.get('/api/projects', params={**matching, 'date_from': '2026-02-02'}).json() == []
    assert client.get('/api/projects?progress_min=80&progress_max=20').status_code == 422
    assert client.get('/api/projects?date_from=2026-02-01&date_to=2026-01-01').status_code == 422
    assert client.get('/api/projects?progress_max=101').status_code == 422
    # Existing API provides the dates consumed by Gantt; no synthetic schedule data.
    m = post(client, '/api/milestones', milestone(p['id']))
    assert client.get(f"/api/milestones?project_id={p['id']}").json()[0]['planned_end_date'] == m['planned_end_date']


def test_report_docx_five_sections_real_data_period_scope_and_immutable_snapshot(client, app):
    today = date.today()
    p = setup_project(client, start_date='2020-01-01', planned_end_date=str(today-timedelta(days=1)), issues='虚构资料缺口', next_steps='核对材料清单')
    post(client, '/api/milestones', milestone(p['id'], name='本期核查', status='已完成', actual_end_date=str(today)))
    post(client, '/api/milestones', milestone(p['id'], name='历史登记', status='已完成', actual_end_date=str(today-timedelta(days=60))))
    post(client, '/api/risks', dict(project_id=p['id'], description='虚构高等级风险', level='高', mitigation='组织资料核实'))
    outside = post(client, '/api/projects', project(p['company_id'], name='不在范围的虚构项目'))
    data = dict(report_type='改革工作月报', period_start=str(today.replace(day=1)), period_end=str(today), project_ids=[p['id']])
    r = post(client, '/api/reports', data)
    assert r['project_ids'] == [p['id']] and 'snapshot' in r and 'storage_name' not in r
    sections = r['snapshot']['sections']
    assert [s['title'] for s in sections] == HEADINGS
    text = '\n'.join('\n'.join(s['paragraphs']) for s in sections)
    assert '本期核查' in text and '历史登记' not in text and outside['name'] not in text
    assert '虚构资料缺口' in text and '核对材料清单' in text and '虚构高等级风险' in text and '逾期' in text
    download = client.get(f"/api/reports/{r['id']}/download")
    assert download.status_code == 200
    doc = Document(BytesIO(download.content))
    paragraphs = '\n'.join(p.text for p in doc.paragraphs)
    assert all(h in paragraphs for h in HEADINGS)
    assert '生成时间' in paragraphs and '虚构资料缺口' in paragraphs
    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert client.get(f"/api/reports/{r['id']}").json()['snapshot'] == r['snapshot']
    assert client.get(f"/api/reports/{r['id']}/download").content == download.content
    with app.state.session_factory() as db:
        assert db.get(ReportRecord, r['id']).snapshot['sections'] == sections
    listing = client.get('/api/reports').json()
    assert len(listing) == 1 and 'snapshot' not in listing[0]


def test_report_missing_data_kpi_table_validation_and_safe_download(client, app):
    p = setup_project(client)
    scheme = post(client, '/api/kpi-schemes', dict(name='虚构方案', year=2026))
    post(client, '/api/kpi-indicators', dict(scheme_id=scheme['id'], company_id=p['company_id'], name='虚构利润', category='定量', target=0, actual=50, weight=30))
    data = dict(report_type='目标责任考核进展表', period_start='2026-01-01', period_end='2026-12-31', project_ids=[p['id']], scheme_id=scheme['id'])
    r = post(client, '/api/reports', data)
    doc = Document(BytesIO(client.get(f"/api/reports/{r['id']}/download").content))
    assert doc.tables and '虚构利润' in doc.tables[0].rows[1].cells[0].text
    assert doc.tables[0].rows[1].cells[6].text == '待补充'
    paragraphs = '\n'.join(p.text for p in doc.paragraphs)
    assert '待补充' in paragraphs and '系统不生成正式考核得分' in paragraphs and '不等于100%' in paragraphs
    assert client.post('/api/reports', json={**data, 'period_end': '2025-01-01'}).status_code == 422
    assert client.post('/api/reports', json={**data, 'project_ids': [99999]}).status_code == 404
    assert client.post('/api/reports', json={**data, 'project_ids': []}).status_code == 422
    assert len(client.get('/api/reports').json()) == 1
    with app.state.session_factory() as db:
        db.get(ReportRecord, r['id']).storage_name = '../acceptance.db'
        db.commit()
    assert client.get(f"/api/reports/{r['id']}/download").status_code == 422


def test_phase2_seed_idempotent_and_fictional(client, app):
    seed(app.state.engine)
    paths = ['/api/structure-versions', '/api/workflow-templates', '/api/kpi-schemes', '/api/reports']
    before = [client.get(p).json() for p in paths]
    seed(app.state.engine)
    assert before == [client.get(p).json() for p in paths]
    templates = before[1]
    assert len(templates) == 4 and all(6 <= len(t['nodes']) <= 8 for t in templates)
    assert all(DISCLAIMER in t['description'] and '虚构' in t['name'] for t in templates)
    scheme = before[2][0]
    assert scheme['year'] == 2026 and len(scheme['indicators']) == 6
    assert any(i['is_warning'] for i in scheme['indicators'])
    assert any(i['category'] == '定性' for i in scheme['indicators'])
    p = client.get('/api/projects?project_type=股权无偿划转').json()[0]
    assert p['workflow_progress'] == 12.5
    assert any(n['is_overdue'] for n in client.get(f"/api/projects/{p['id']}/workflow").json()['nodes'])
    report = client.get(f"/api/reports/{before[3][0]['id']}").json()
    snap_project = next(item for item in report['snapshot']['projects'] if item['id'] == p['id'])
    assert snap_project['workflow_progress'] == snap_project['workflow']['progress'] == 12.5


def test_kpi_rejects_overflow_without_corrupting_scheme(client):
    p = setup_project(client)
    scheme = post(client, '/api/kpi-schemes', dict(name='数值边界', year=2026))
    base = dict(scheme_id=scheme['id'], company_id=p['company_id'], name='边界指标', category='定量', target=1e-300, actual=1e300, weight=100)
    assert client.post('/api/kpi-indicators', json=base).status_code == 422
    assert client.post('/api/kpi-indicators', json={**base, 'target': -1e308, 'actual': 1e308}).status_code == 422
    assert client.get('/api/kpi-schemes').json()[0]['indicators'] == []


@pytest.mark.parametrize('kind', ['改革工作周报', '专项改革进展报告', '领导汇报摘要'])
def test_other_report_types_preserve_five_sections(client, kind):
    p = setup_project(client)
    r = post(client, '/api/reports', dict(report_type=kind, period_start=str(date.today()), period_end=str(date.today()), project_ids=[p['id']]))
    doc = Document(BytesIO(client.get(f"/api/reports/{r['id']}/download").content))
    text = '\n'.join(p.text for p in doc.paragraphs)
    assert kind in text and all(h in text for h in HEADINGS) and '待补充' in text


def test_additive_upgrade_from_phase1_database_and_phase2_restart(tmp_path):
    from backend.app.database import Base, make_engine
    from backend.app.main import create_app
    from backend.app.schemas import CompanyInput, ProjectInput
    from backend.tests.client import TestClient, authenticate
    url = f"sqlite:///{tmp_path / 'phase1.db'}"
    engine = make_engine(url)
    old_tables = {'companies', 'shareholders', 'projects', 'milestones', 'project_updates', 'risks', 'operation_logs'}
    for table in Base.metadata.sorted_tables:
        if table.name in old_tables:
            table.create(engine)
    with engine.begin() as conn:
        conn.execute(Base.metadata.tables['companies'].insert().values(id=1, **CompanyInput(**company()).model_dump(exclude={'shareholders'})))
        conn.execute(Base.metadata.tables['projects'].insert().values(id=1, **ProjectInput(**project(1)).model_dump()))
    engine.dispose()
    with TestClient(create_app(url)) as upgraded:
        authenticate(upgraded)
        assert upgraded.get('/api/projects/1').json()['name'] == project(1)['name']
        assert len(upgraded.get('/api/companies').json()) == 1
        v = post(upgraded, '/api/structure-versions', dict(name='升级留存快照', baseline_date=str(date.today())))
        r = post(upgraded, '/api/reports', dict(report_type='改革工作月报', period_start=str(date.today()), period_end=str(date.today()), project_ids=[1]))
    with TestClient(create_app(url)) as restarted:
        authenticate(restarted)
        assert restarted.get(f"/api/structure-versions/{v['id']}").json()['entries'][0]['company_name'] == company()['name']
        assert restarted.get(f"/api/reports/{r['id']}").json()['snapshot'] == r['snapshot']
        assert restarted.get(f"/api/reports/{r['id']}/download").status_code == 200
