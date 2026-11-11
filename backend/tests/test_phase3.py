from io import BytesIO
from openpyxl import load_workbook
from docx import Document
from backend.tests.test_acceptance import post
from backend.tests.test_phase2 import setup_project


def test_xlsx_matches_docx_snapshot(client):
    p = setup_project(client)
    scheme = post(client, '/api/kpi-schemes', dict(name='虚构考核方案', year=2026))
    i = post(client, '/api/kpi-indicators', dict(scheme_id=scheme['id'], company_id=p['company_id'], name='虚构利润', category='定量', target=0, actual=50, weight=30))
    r = post(client, '/api/reports', dict(report_type='目标责任考核进展表', period_start='2026-01-01', period_end='2026-12-31', project_ids=[p['id']], scheme_id=scheme['id']))
    doc = Document(BytesIO(client.get(f"/api/reports/{r['id']}/download").content))
    response = client.get(f"/api/reports/{r['id']}/xlsx")
    assert response.status_code == 200
    rows = list(load_workbook(BytesIO(response.content)).active.values)
    row = next(row for row in rows if row[0] == '虚构利润')
    assert list(row) == [c.text for c in doc.tables[0].rows[1].cells]
    assert '待补充' in row and '50.0' in row
    client.delete(f"/api/kpi-indicators/{i['id']}")
    assert list(load_workbook(BytesIO(client.get(f"/api/reports/{r['id']}/xlsx").content)).active.values) == rows


def login_as(client, username):
    r = client.post('/api/auth/login', json={'username': username, 'password': 'demo1234'})
    assert r.status_code == 200, r.text
    return r.json()


def test_login_roles_unit_scope_and_audit(client, app):
    from backend.tests.test_acceptance import company, project
    from backend.app.auth_models import User, LoginSession
    from backend.app.models import OperationLog
    from sqlalchemy import select
    p = setup_project(client)
    other = post(client, '/api/companies', company('虚构其他单位', 'DEMO00000000000456'))
    with app.state.session_factory() as db:
        u = db.scalar(select(User).where(User.username == 'operator'))
        u.company_id = p['company_id']
        db.commit()
        assert u.password_hash.startswith('pbkdf2_sha256$') and 'demo1234' not in u.password_hash
    assert client.post('/api/auth/logout').status_code == 204
    assert client.post('/api/companies', json=company()).status_code == 401
    assert client.get('/api/projects').status_code == 401
    assert client.post('/api/auth/login', json={'username':'admin','password':'wrong'}).status_code == 401
    login_as(client, 'viewer')
    assert client.post('/api/projects', json=project(p['company_id'])).status_code == 403
    assert client.get('/api/projects').status_code == 200
    login_as(client, 'leader')
    assert client.delete(f"/api/projects/{p['id']}").status_code == 403
    post(client, '/api/reports', dict(report_type='改革工作月报', period_start='2026-01-01', period_end='2026-12-31', project_ids=[p['id']]))
    login_as(client, 'operator')
    post(client, '/api/projects', project(p['company_id'], name='虚构经办项目'))
    assert client.post('/api/projects', json=project(other['id'])).status_code == 403
    assert client.delete(f"/api/companies/{other['id']}").status_code == 403
    login_as(client, 'admin')
    assert client.delete(f"/api/companies/{other['id']}").status_code == 204
    with app.state.session_factory() as db:
        logs = db.scalars(select(OperationLog)).all()
        assert {'登录成功', '登录失败'} <= {l.action for l in logs}
        assert any(l.actor_name == '演示经办（虚构）' and l.action == '新建' for l in logs)
        assert all(len(s.token_hash) == 64 for s in db.scalars(select(LoginSession)))


def test_password_change_expiry_disable_and_csrf(client, app):
    from datetime import datetime, timedelta
    from sqlalchemy import select
    from backend.app.auth_models import User, LoginSession
    assert client.post('/api/companies', json={}, headers={'Origin':'https://evil.invalid'}).status_code == 403
    assert client.post('/api/auth/password', json={'old_password':'bad','new_password':'changed123'}).status_code == 403
    assert client.post('/api/auth/password', json={'old_password':'demo1234','new_password':'changed123'}).status_code == 204
    assert client.get('/api/auth/me').status_code == 401
    assert client.post('/api/auth/login', json={'username':'admin','password':'demo1234'}).status_code == 401
    assert client.post('/api/auth/login', json={'username':'admin','password':'changed123'}).status_code == 200
    with app.state.session_factory() as db:
        for s in db.scalars(select(LoginSession)):
            s.expires_at = datetime.now()-timedelta(days=1)
        db.commit()
    assert client.get('/api/auth/me').status_code == 401
    login_as(client, 'viewer')
    with app.state.session_factory() as db:
        db.scalar(select(User).where(User.username == 'viewer')).enabled = False
        db.commit()
    assert client.get('/api/auth/me').status_code == 401


def test_tenant_isolation_lists_details_files_and_foreign_keys(client, app):
    from backend.seed import seed
    from backend.tests.test_acceptance import project
    seed(app.state.engine)
    a_companies = client.get('/api/companies').json()
    a_projects = client.get('/api/projects').json()
    a_reports = client.get('/api/reports').json()
    a_scheme = client.get('/api/kpi-schemes').json()[0]
    a_structure = client.get('/api/structure-versions').json()[0]
    a_template = client.get('/api/workflow-templates').json()[0]
    login_as(client, 'admin_south')
    companies = client.get('/api/companies').json()
    projects = client.get('/api/projects').json()
    assert len(companies) == 3 and len(projects) == 1
    assert not ({c['id'] for c in companies} & {c['id'] for c in a_companies})
    assert not ({p['id'] for p in projects} & {p['id'] for p in a_projects})
    assert client.get('/api/reports').json() == []
    assert client.get('/api/kpi-schemes').json() == []
    assert client.get('/api/structure-versions').json() == []
    assert client.get('/api/workflow-templates').json() == []
    assert client.get('/api/dashboard').json()['total_companies'] == 3
    for path in [f"/companies/{a_companies[0]['id']}", f"/projects/{a_projects[0]['id']}", f"/reports/{a_reports[0]['id']}", f"/reports/{a_reports[0]['id']}/download", f"/reports/{a_reports[0]['id']}/xlsx", f"/structure-versions/{a_structure['id']}"]:
        assert client.get('/api'+path).status_code == 404, path
    assert client.get(f"/api/projects/{a_projects[0]['id']}/logs").json() == []
    assert client.post('/api/projects', json=project(a_companies[0]['id'])).status_code == 404
    assert client.delete(f"/api/projects/{a_projects[0]['id']}").status_code == 404
    assert client.post(f"/api/projects/{projects[0]['id']}/workflow", json={'template_id':a_template['id'],'start_date':'2026-01-01'}).status_code == 404
    assert client.post('/api/kpi-indicators', json=dict(scheme_id=a_scheme['id'],company_id=companies[0]['id'],name='越权指标',category='定量',weight=100)).status_code == 404
    r = post(client, '/api/reports', dict(report_type='目标责任考核进展表',period_start='2026-01-01',period_end='2026-12-31',project_ids=[projects[0]['id']]))
    assert r['tenant_id'] == companies[0]['tenant_id'] and r['snapshot']['kpi_schemes'] == []
    login_as(client, 'admin')
    assert client.get(f"/api/reports/{r['id']}").status_code == 404
    assert client.get('/api/dashboard').json()['total_companies'] == 8


def test_additive_tenant_upgrade_keeps_legacy_data(tmp_path):
    import sqlite3
    from backend.app.main import create_app
    from backend.tests.client import TestClient, authenticate
    dbfile = tmp_path/'legacy.db'
    # Real pre-tenant table, not generated from current models.
    with sqlite3.connect(dbfile) as conn:
        conn.execute('CREATE TABLE companies (id INTEGER PRIMARY KEY AUTOINCREMENT, name VARCHAR NOT NULL, short_name VARCHAR NOT NULL, credit_code VARCHAR UNIQUE NOT NULL, level INTEGER NOT NULL, company_type VARCHAR NOT NULL, registered_capital NUMERIC NOT NULL, paid_capital NUMERIC NOT NULL, parent_id INTEGER, business TEXT NOT NULL, survival_status VARCHAR NOT NULL, business_status VARCHAR NOT NULL, property_status VARCHAR NOT NULL)')
        conn.execute("INSERT INTO companies VALUES (41, '原有虚构企业', '原有企业', 'DEMO00000000000041', 1, '国有独资', 123, 100, NULL, '', '存续', '正常', '已登记')")
    for _ in range(2):
        with TestClient(create_app(f'sqlite:///{dbfile}')) as c:
            authenticate(c)
            rows = c.get('/api/companies').json()
            assert len(rows) == 1 and rows[0]['id'] == 41 and rows[0]['registered_capital'] == 123 and rows[0]['tenant_id'] == 1


def workbook_bytes(kind, rows, header=None):
    from openpyxl import Workbook
    from backend.app.routers.imports import SPECS
    wb = Workbook(); ws = wb.active
    ws.append(header if header is not None else SPECS[kind][0])
    for row in rows:
        ws.append(row)
    data = BytesIO(); wb.save(data)
    return data.getvalue()


def test_excel_all_types_valid_mixed_and_bad_header(client):
    from backend.app.routers.imports import SPECS
    # The downloaded template is a real workbook with explicitly fictional examples.
    for kind in SPECS:
        r = client.get(f'/api/imports/{kind}/template')
        wb = load_workbook(BytesIO(r.content))
        assert list(next(wb.active.values)) == SPECS[kind][0]
        assert '虚构' in str(list(wb.active.values)[1])
    row = SPECS['companies'][1]
    r = client.post('/api/imports/companies',content=workbook_bytes('companies',[row]))
    assert r.status_code == 200 and r.json()['success'] == 1 and r.json()['failed'] == 0
    companies = client.get('/api/companies').json()
    assert len(companies) == 1 and companies[0]['name'] == row[0]
    bad = [*row];bad[0]='不应导入';bad[2]='BAD'
    valid = [*row];valid[0]='虚构第二企业';valid[2]='DEMOIMPORT00000002'
    r = client.post('/api/imports/companies',content=workbook_bytes('companies',[bad,valid])).json()
    assert r['success'] == r['failed'] == 1 and r['errors'][0]['row'] == 2
    assert len(client.get('/api/companies').json()) == 2
    r = client.post('/api/imports/companies',content=workbook_bytes('companies',[valid],['错误表头']))
    assert r.status_code == 422 and '表头' in r.json()['detail']
    assert len(client.get('/api/companies').json()) == 2
    project = [*SPECS['projects'][1]];project[1]=row[0]
    bad_project = [*project];bad_project[6]='not-a-date'
    r = client.post('/api/imports/projects',content=workbook_bytes('projects',[project,bad_project])).json()
    assert r['success'] == r['failed'] == 1 and len(client.get('/api/projects').json()) == 1
    scheme = post(client,'/api/kpi-schemes',dict(name='虚构导入方案',year=2026))
    indicator = [*SPECS['indicators'][1]];indicator[0]=scheme['name'];indicator[3]=row[0]
    bad_indicator = [*indicator];bad_indicator[4]='未知枚举'
    r = client.post('/api/imports/indicators',content=workbook_bytes('indicators',[indicator,bad_indicator])).json()
    assert r['success'] == r['failed'] == 1
    assert client.get('/api/kpi-schemes').json()[0]['indicators'][0]['completion_rate'] == 50


def test_excel_foreign_key_formula_and_permissions(client, app):
    from backend.seed import seed
    from backend.app.routers.imports import SPECS
    seed(app.state.engine)
    a_name = client.get('/api/companies').json()[0]['name']
    login_as(client, 'admin_south')
    row = [*SPECS['projects'][1]];row[1]=a_name
    r = client.post('/api/imports/projects',content=workbook_bytes('projects',[row])).json()
    assert r['failed'] == 1 and '匹配0条' in r['errors'][0]['reason']
    row = [*SPECS['companies'][1]];row[0]='=1+1'
    r = client.post('/api/imports/companies',content=workbook_bytes('companies',[row])).json()
    assert r['failed'] == 1 and '公式' in r['errors'][0]['reason']
    login_as(client, 'viewer_south')
    assert client.post('/api/imports/companies',content=workbook_bytes('companies',[])).status_code == 403


def test_excel_rejects_corrupt_and_empty_upload(client):
    assert client.post('/api/imports/projects',content=b'not xlsx').status_code == 422
    assert client.post('/api/imports/projects',content=b'').status_code == 422
    assert client.get('/api/projects').json() == []


def test_approval_submit_accept_reject_and_permissions(client, app):
    from sqlalchemy import select
    from backend.app.auth_models import User
    from backend.tests.test_acceptance import project
    p = setup_project(client)
    with app.state.session_factory() as db:
        db.scalar(select(User).where(User.username=='operator')).company_id=p['company_id'];db.commit()
    login_as(client,'operator')
    a = post(client,'/api/approvals',dict(project_id=p['id'],to_status='已完成',request_note='虚构验收申请'))
    assert client.get(f"/api/projects/{p['id']}").json()['status'] == p['status']
    assert client.put(f"/api/projects/{p['id']}",json=project(p['company_id'],status='已完成')).status_code == 403
    assert client.post('/api/projects',json=project(p['company_id'],status='已完成')).status_code == 403
    assert client.post(f"/api/approvals/{a['id']}/decision",json={'decision':'已通过','opinion':'越权审批'}).status_code == 403
    assert client.post('/api/approvals',json=dict(project_id=p['id'],to_status='延期')).status_code == 409
    login_as(client,'leader')
    response = client.post(f"/api/approvals/{a['id']}/decision",json={'decision':'已通过','opinion':'同意虚构申请'})
    assert response.status_code == 200 and response.json()['approver_name']=='演示领导（虚构）'
    assert client.get(f"/api/projects/{p['id']}").json()['status']=='已完成'
    assert client.post(f"/api/approvals/{a['id']}/decision",json={'decision':'已驳回','opinion':'重复处理'}).status_code == 409
    login_as(client,'operator')
    b = post(client,'/api/approvals',dict(project_id=p['id'],to_status='延期'))
    login_as(client,'admin')
    assert client.post(f"/api/approvals/{b['id']}/decision",json={'decision':'已驳回','opinion':'缺少依据'}).status_code == 200
    assert client.get(f"/api/projects/{p['id']}").json()['status']=='已完成'
    history=client.get(f"/api/approvals?project_id={p['id']}").json()
    assert len(history)==2 and history[0]['opinion']=='缺少依据'


def test_approval_stale_status_and_cross_tenant(client, app):
    from backend.seed import seed
    from backend.tests.test_acceptance import project
    seed(app.state.engine)
    p=client.get('/api/projects').json()[0]
    target='已完成' if p['status']!='已完成' else '延期'
    a=post(client,'/api/approvals',dict(project_id=p['id'],to_status=target))
    login_as(client,'admin_south')
    assert client.get('/api/approvals').json()==[]
    assert client.post(f"/api/approvals/{a['id']}/decision",json={'decision':'已通过','opinion':'越权'}).status_code==404
    login_as(client,'admin')
    changed='进行中' if p['status']!='进行中' else '未启动'
    assert client.put(f"/api/projects/{p['id']}",json=project(p['company_id'],status=changed)).status_code==200
    assert client.post(f"/api/approvals/{a['id']}/decision",json={'decision':'已通过','opinion':'旧申请'}).status_code==409
    assert client.get('/api/approvals').json()[0]['status']=='待审批'
    assert client.get(f"/api/projects/{p['id']}").json()['status']==changed


def test_audit_filters_pagination_csv_and_tenant(client, app):
    from backend.seed import seed
    from backend.app.models import OperationLog
    seed(app.state.engine)
    p=client.get('/api/projects').json()[0]
    rows=client.get('/api/audit',params={'object_type':'projects','actor':'种子','action':'新建','page_size':2}).json()
    assert rows['total']>2 and len(rows['items'])==2
    assert all(l['object_type']=='projects' and l['action']=='新建' for l in rows['items'])
    second=client.get('/api/audit',params={'object_type':'projects','actor':'种子','action':'新建','page_size':2,'page':2}).json()
    assert {l['id'] for l in rows['items']}.isdisjoint(l['id'] for l in second['items'])
    assert client.get('/api/audit?start=2099-01-01T00:00:00').json()['total']==0
    assert client.get('/api/audit?start=2026-02-01T00:00:00&end=2026-01-01T00:00:00').status_code==422
    with app.state.session_factory() as db:
        db.add(OperationLog(tenant_id=1,object_type='test',object_id=0,project_id=None,action='测试',field='x',old_value=None,new_value='=1+1',actor_name='=2+2'))
        db.commit()
    csv=client.get('/api/audit/csv?object_type=test').content.decode('utf-8-sig')
    assert "'=1+1" in csv and "'=2+2" in csv
    login_as(client,'admin_south')
    assert client.get('/api/audit?object_type=test').json()['total']==0
    assert '=1+1' not in client.get('/api/audit/csv').text


def test_backup_restore_real_database_files_and_safety(client, app, tmp_path):
    import json, sqlite3
    from zipfile import ZipFile
    from backend.tests.test_phase2 import setup_workflow
    from backend.tests.test_acceptance import company, project
    p,t,w=setup_workflow(client)
    doc=Document();doc.add_paragraph('虚构完成证明');out=BytesIO();doc.save(out)
    proof=client.post(f"/api/project-nodes/{w['nodes'][0]['id']}/files?filename=proof.docx",content=out.getvalue()).json()
    report=post(client,'/api/reports',dict(report_type='改革工作月报',period_start='2026-01-01',period_end='2026-12-31',project_ids=[p['id']]))
    report_bytes=client.get(f"/api/reports/{report['id']}/download").content
    created=post(client,'/api/backups',{})
    package=client.get(created['download_url']).content
    with ZipFile(BytesIO(package)) as z:
        assert {'manifest.json','database.sqlite'} <= set(z.namelist())
        assert any(n.startswith('uploads/') for n in z.namelist()) and any(n.startswith('reports/') for n in z.namelist())
        assert json.loads(z.read('manifest.json'))['scope']=='全部租户整实例'
    later=post(client,'/api/companies',company('虚构备份后新增','DEMO00000000000999'))
    assert client.put(f"/api/projects/{p['id']}",json=project(p['company_id'],name='不应留在恢复结果')).status_code==200
    (app.state.upload_dir/'later.txt').write_text('恢复后应删除')
    restored=client.post('/api/backups/restore',content=package)
    assert restored.status_code==200,restored.text
    assert restored.json()['restored'] is True
    assert client.get('/api/projects').status_code==401
    login_as(client,'admin')
    assert client.get(f"/api/companies/{later['id']}").status_code==404
    assert client.get(f"/api/projects/{p['id']}").json()['name']==p['name']
    assert client.get(f"/api/proof-files/{proof['id']}/download").content==out.getvalue()
    assert client.get(f"/api/reports/{report['id']}/download").content==report_bytes
    assert not (app.state.upload_dir/'later.txt').exists()
    safety=client.get(f"/api/backups/{restored.json()['safety_backup']}/download")
    assert safety.status_code==200
    with ZipFile(BytesIO(safety.content)) as z:
        assert z.read('uploads/later.txt').decode()=='恢复后应删除'
        saved=tmp_path/'safety.db';saved.write_bytes(z.read('database.sqlite'))
    with sqlite3.connect(saved) as db:
        assert db.execute('SELECT name FROM companies WHERE id=?',(later['id'],)).fetchone()[0]=='虚构备份后新增'


def test_backup_permission_corruption_traversal_and_hash(client, app):
    from zipfile import ZipFile, ZIP_DEFLATED
    from backend.seed import seed
    seed(app.state.engine)
    login_as(client,'admin_south')
    assert client.post('/api/backups').status_code==403
    assert client.post('/api/backups/restore',content=b'bad').status_code==403
    login_as(client,'viewer')
    assert client.post('/api/backups/restore',content=b'bad').status_code==403
    login_as(client,'admin')
    backup=post(client,'/api/backups',{})
    package=client.get(backup['download_url']).content
    for mode in ['path','hash']:
        out=BytesIO()
        with ZipFile(BytesIO(package)) as src,ZipFile(out,'w',ZIP_DEFLATED) as dst:
            for name in src.namelist():
                data=src.read(name)
                if mode=='hash' and name=='database.sqlite':data+=b'corruption'
                dst.writestr(name,data)
            if mode=='path':dst.writestr('../escape','bad')
        assert client.post('/api/backups/restore',content=out.getvalue()).status_code==422
    assert client.post('/api/backups/restore',content=b'bad').status_code==422
    assert client.get('/api/dashboard').json()['total_companies']==8
    assert not list(app.state.backup_dir.glob('safety-*.zip'))


def test_restore_rolls_back_files_on_replace_failure(client, app, monkeypatch):
    import os
    import pytest
    from backend.tests.test_acceptance import company
    p=setup_project(client)
    created=post(client,'/api/backups',{})
    data=client.get(created['download_url']).content
    later=post(client,'/api/companies',company('虚构回滚保留企业','DEMO00000000000888'))
    real_replace=os.replace
    def fail_once(src,dest):
        if str(src).endswith('/reports') and dest==app.state.report_dir:
            raise OSError('测试恢复中断')
        return real_replace(src,dest)
    monkeypatch.setattr(os,'replace',fail_once)
    with pytest.raises(OSError,match='测试恢复中断'):
        client.post('/api/backups/restore',content=data)
    assert client.get(f"/api/companies/{later['id']}").json()['name']==later['name']
    assert client.get(f"/api/projects/{p['id']}").status_code==200
    assert len(list(app.state.backup_dir.glob('safety-*.zip')))==1


def test_local_summary_real_data_editing_and_snapshot(client):
    from datetime import date,timedelta
    p=setup_project(client,start_date='2020-01-01',planned_end_date=str(date.today()-timedelta(days=1)),next_steps='核对虚构资产登记清单')
    post(client,'/api/risks',dict(project_id=p['id'],description='真实台账中的虚构风险记录',level='高',mitigation='安排资料复核'))
    body=dict(report_type='改革工作月报',period_start='2026-01-01',period_end='2026-12-31',project_ids=[p['id']])
    response=client.post('/api/reports/draft',json=body)
    assert response.status_code==200,response.text
    draft=response.json()
    assert '本地模板生成，非 AI 服务' in draft['text']
    assert '本次纳入1个项目' in draft['text'] and '当前已完成0个' in draft['text']
    assert '真实台账中的虚构风险记录' in draft['text'] and '核对虚构资产登记清单' in draft['text']
    assert p['name'] in draft['text'] and p['planned_end_date'] in draft['text']
    assert client.get('/api/reports').json()==[]
    edited=draft['text']+'\n人工补充：请核实材料。'
    r=post(client,'/api/reports',{**body,'draft_text':edited})
    summary=r['snapshot']['local_summary']
    assert summary['original_text']==draft['text'] and summary['text']==edited and summary['edited']
    doc=Document(BytesIO(client.get(f"/api/reports/{r['id']}/download").content))
    text='\n'.join(p.text for p in doc.paragraphs)
    assert '本地模板生成，非 AI 服务' in text and '人工补充：请核实材料。' in text
    assert client.delete(f"/api/projects/{p['id']}").status_code==204
    assert client.get(f"/api/reports/{r['id']}").json()['snapshot']['local_summary']==summary


def test_local_summary_permission_missing_and_top_risks(client):
    p=setup_project(client)
    for i in range(7):post(client,'/api/risks',dict(project_id=p['id'],description=f'虚构风险{i}',level='高' if i==6 else '低'))
    body=dict(report_type='改革工作月报',period_start='2026-01-01',period_end='2026-12-31',project_ids=[p['id']])
    login_as(client,'leader')
    d=client.post('/api/reports/draft',json=body).json()
    assert '1. '+p['name']+'｜高风险：虚构风险6' in d['text']
    assert '虚构风险5' not in d['text'] and '待补充' in d['text']
    r=post(client,'/api/reports',body)
    assert not r['snapshot']['local_summary']['edited']
    login_as(client,'viewer')
    assert client.post('/api/reports/draft',json=body).status_code==403


def test_environment_database_and_storage_configuration(tmp_path,monkeypatch):
    from backend.app.main import create_app
    from backend.tests.client import TestClient,authenticate
    from backend.tests.test_acceptance import company
    dbfile=tmp_path/'configured'/'data.db'
    root=tmp_path/'files'
    monkeypatch.setenv('SOE_DATABASE_URL',f'sqlite:///{dbfile}')
    monkeypatch.setenv('SOE_STORAGE_ROOT',str(root))
    monkeypatch.setenv('SOE_SECURE_COOKIES','1')
    app=create_app()
    assert app.state.engine.url.database==str(dbfile)
    assert app.state.upload_dir==root/'uploads' and app.state.report_dir==root/'reports'
    with TestClient(app,base_url='https://testserver') as c:
        authenticate(c)
        assert c.cookies.get('soe_session')
        assert post(c,'/api/companies',company())['tenant_id']==1
    assert dbfile.is_file()
    explicit=create_app(f'sqlite:///{tmp_path / "explicit.db"}',tmp_path/'explicit-files')
    assert explicit.state.report_dir==tmp_path/'explicit-files'/'reports'
    explicit.state.engine.dispose()


def test_deployment_files_static_and_postgres_ddl():
    import json
    from pathlib import Path
    from sqlalchemy.schema import CreateTable,CreateIndex
    from sqlalchemy.dialects import postgresql
    from backend.app.database import Base
    root=Path(__file__).resolve().parents[2]
    config=json.loads((root/'docker-compose.yml').read_text())
    assert set(config['services'])=={'backend','frontend','postgres'}
    assert config['services']['postgres']['profiles']==['postgres']
    assert 'soe-data:/data' in config['services']['backend']['volumes']
    assert '"--workers", "1"' in (root/'backend/Dockerfile').read_text()
    assert 'try_files $uri $uri/ /index.html' in (root/'deploy/nginx.conf').read_text()
    for table in Base.metadata.sorted_tables:
        assert 'CREATE TABLE' in str(CreateTable(table).compile(dialect=postgresql.dialect()))
        for index in table.indexes:
            assert 'CREATE' in str(CreateIndex(index).compile(dialect=postgresql.dialect()))


def test_operator_can_edit_own_child_company_but_not_take_over_other_unit(client,app):
    from sqlalchemy import select
    from backend.app.auth_models import User
    from backend.tests.test_acceptance import company, project
    group=post(client,'/api/companies',company())
    child_data={**company('虚构子企业','DEMO00000000000777'),'level':2,'parent_id':group['id']}
    child=post(client,'/api/companies',child_data)
    other=post(client,'/api/projects',project(group['id']))
    with app.state.session_factory() as db:
        db.scalar(select(User).where(User.username=='operator')).company_id=child['id'];db.commit()
    login_as(client,'operator')
    assert client.put(f"/api/companies/{child['id']}",json={**child_data,'business':'虚构主业更新'}).status_code==200
    assert client.put(f"/api/projects/{other['id']}",json=project(child['id'])).status_code==403
    assert client.post('/api/approvals',json=dict(project_id=other['id'],to_status='已完成')).status_code==403
    assert client.post('/api/reports/draft',json=dict(report_type='改革工作月报',period_start='2026-01-01',period_end='2026-12-31',project_ids=[other['id']])).status_code==403
    login_as(client,'admin')
    assert client.get(f"/api/projects/{other['id']}").json()['company_id']==group['id']


def test_audit_accepts_mixed_timezone_filters(client):
    assert client.get('/api/audit',params={'start':'2026-01-01T00:00:00','end':'2026-01-02T00:00:00+08:00'}).status_code==200
