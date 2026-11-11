from datetime import date, timedelta
from sqlalchemy import select, func
from backend.tests.client import TestClient, authenticate
from backend.app.main import create_app
from backend.app.models import Company, Project, Milestone, OperationLog
from backend.seed import seed


def company(name="测试集团", code="DEMO00000000000101", **kwargs):
    return dict(name=name, short_name=name, credit_code=code, level=1,
                company_type="国有独资", registered_capital=10000, paid_capital=8000,
                shareholders=[{"name": "虚构出资人", "ratio": 100}], **kwargs)

def project(cid, **kwargs):
    data = dict(name="法人主体压减验收项目", company_id=cid, project_type="法人主体压减",
                goal="压减一个法人主体", department="改革部", owner="张一", start_date=str(date.today().replace(month=1, day=1)),
                planned_end_date=str(date.today() + timedelta(days=30)), status="未启动")
    data.update(kwargs)
    return data

def milestone(pid, name="核查", **kwargs):
    data = dict(project_id=pid, name=name, owner="李二", planned_end_date=str(date.today()+timedelta(days=5)), status="未启动")
    data.update(kwargs)
    return data

def post(client, url, data):
    response = client.post(url, json=data)
    assert response.status_code == 201, response.text
    return response.json()


def test_full_acceptance_and_disk_restart(client, app):
    group = post(client, "/api/companies", company())
    child_data = company("测试子企业", "DEMO00000000000102", parent_id=group["id"])
    child_data["level"] = 2
    child = post(client, "/api/companies", child_data)
    child2 = {**child_data, "name": "测试孙企业", "short_name": "测试孙企业", "credit_code": "DEMO00000000000103", "level": 3, "parent_id": child["id"]}
    post(client, "/api/companies", child2)
    data = project(child["id"])
    p = post(client, "/api/projects", data)
    pid = p["id"]
    first_data = milestone(pid, weight=20, owner="王一")
    second_data = milestone(pid, "登记", weight=80, owner="王二")
    m1 = post(client, "/api/milestones", first_data)
    m2 = post(client, "/api/milestones", second_data)
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 0
    assert client.put(f"/api/milestones/{m1['id']}", json={**first_data, "status": "已完成"}).status_code == 200
    detail = client.get(f"/api/projects/{pid}").json()
    assert detail["progress"] == 20
    assert {m["owner"] for m in detail["milestones"]} == {"王一", "王二"}
    assert next(m for m in detail["milestones"] if m["id"] == m1["id"])["actual_end_date"] == str(date.today())
    data["status"] = "进行中"
    assert client.put(f"/api/projects/{pid}", json=data).status_code == 200
    dash = client.get("/api/dashboard").json()
    assert dash["total_projects"] == 1 and dash["total_companies"] == 3
    assert dash["status_counts"]["进行中"] == 1 and dash["status_counts"]["未启动"] == 0
    for i in range(2):
        post(client, f"/api/projects/{pid}/updates", {"progress": f"进展{i}", "issues": f"问题{i}", "next_steps": f"措施{i}", "author": "验收人"})
    updates = client.get(f"/api/projects/{pid}/updates").json()
    assert [u["progress"] for u in updates] == ["进展1", "进展0"]
    data.update(start_date=str(date.today()-timedelta(days=60)), planned_end_date=str(date.today()-timedelta(days=1)))
    assert client.put(f"/api/projects/{pid}", json=data).status_code == 200
    risk = post(client, "/api/risks", {"project_id": pid, "description": "验收资料延迟", "level": "高", "mitigation": "专人协调"})
    dash = client.get("/api/dashboard").json()
    assert [p["id"] for p in dash["overdue_projects"]] == [pid]
    assert dash["high_risks"][0]["id"] == risk["id"]
    logs = client.get(f"/api/projects/{pid}/logs").json()
    assert any(l["field"] == "status" and l["old_value"] == '"未启动"' and l["new_value"] == '"进行中"' for l in logs)
    assert client.put(f"/api/milestones/{m2['id']}", json={**second_data, "status": "已完成"}).status_code == 200
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 100
    data.update(status="已完成")
    client.put(f"/api/projects/{pid}", json=data)
    assert client.get("/api/dashboard").json()["overdue_count"] == 0
    assert client.get("/api/dashboard", params={"year": date.fromisoformat(data["start_date"]).year}).json()["status_counts"]["已完成"] == 1
    # Dispose all connections, then construct a new application against the same physical file.
    url = str(app.state.engine.url)
    app.state.engine.dispose()
    with TestClient(create_app(url)) as restarted:
        authenticate(restarted)
        restored = restarted.get(f"/api/projects/{pid}").json()
        assert restored["progress"] == 100 and len(restored["updates"]) == 2
        assert len(restarted.get("/api/companies").json()) == 3
    with open(app.state.engine.url.database, "rb") as f:
        assert f.read(16) == b"SQLite format 3\x00"


def test_equal_mixed_weights_and_manual_override(client):
    c = post(client, "/api/companies", company())
    data = project(c["id"])
    p = post(client, "/api/projects", data)
    pid = p["id"]
    post(client, "/api/milestones", milestone(pid, status="已完成"))
    m = post(client, "/api/milestones", milestone(pid, "登记"))
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 50
    client.put(f"/api/milestones/{m['id']}", json=milestone(pid, "登记", weight=3))
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 25
    result = client.put(f"/api/projects/{pid}", json={**data, "manual_progress": 0}).json()
    assert result["progress"] == 0 and result["calculated_progress"] == 25 and result["progress_source"] == "人工校核"
    assert client.put(f"/api/projects/{pid}", json={**data, "manual_progress": None}).json()["progress"] == 25
    client.delete(f"/api/milestones/{m['id']}")
    assert client.get(f"/api/projects/{pid}").json()["progress"] == 100


def test_company_validation_hierarchy_and_deletion(client):
    bad = company()
    bad["shareholders"] = [{"name": "甲", "ratio": 60}, {"name": "乙", "ratio": 40.0001}]
    response = client.post("/api/companies", json=bad)
    assert response.status_code == 422 and "100%" in response.text
    assert client.get("/api/companies").json() == []
    good = company()
    good["shareholders"] = [{"name": "甲", "ratio": 60}]
    c = post(client, "/api/companies", good)
    assert "不足100%" in c["shareholder_notice"]
    assert client.post("/api/companies", json=good).status_code == 409
    assert client.post("/api/companies", json={**good, "credit_code": "INVALID"}).status_code == 422
    assert client.put(f"/api/companies/{c['id']}", json={**good, "parent_id": c["id"]}).status_code == 422
    child_data = {**company("子公司", "DEMO00000000000102"), "parent_id": c["id"], "level": 2}
    child = post(client, "/api/companies", child_data)
    assert client.put(f"/api/companies/{c['id']}", json={**good, "parent_id": child["id"], "level": 3}).status_code == 422
    assert client.delete(f"/api/companies/{c['id']}").status_code == 409
    p = post(client, "/api/projects", project(child["id"]))
    assert client.delete(f"/api/companies/{child['id']}").status_code == 409
    assert client.delete(f"/api/projects/{p['id']}").status_code == 204
    assert client.delete(f"/api/companies/{child['id']}").status_code == 204
    assert client.delete(f"/api/companies/{c['id']}").status_code == 204


def test_filters_edit_risks_and_audit(client):
    c = post(client, "/api/companies", company())
    p = post(client, "/api/projects", project(c["id"]))
    pid = p["id"]
    assert len(client.get("/api/companies", params={"search": "集团", "level": 1}).json()) == 1
    assert client.get("/api/companies", params={"level": 2}).json() == []
    assert len(client.get("/api/projects", params={"company_id": c["id"], "project_type": "法人主体压减", "status": "未启动"}).json()) == 1
    assert client.get("/api/projects", params={"status": "已完成"}).json() == []
    assert client.get(f"/api/companies/{c['id']}").json()["projects"][0]["id"] == pid
    risk_data = {"project_id": pid, "description": "资料不足", "level": "高", "mitigation": "补充"}
    risk = post(client, "/api/risks", risk_data)
    assert client.get("/api/dashboard").json()["high_risk_count"] == 1
    assert client.put(f"/api/risks/{risk['id']}", json={**risk_data, "status": "已关闭"}).status_code == 200
    assert client.get("/api/dashboard").json()["high_risk_count"] == 0
    assert client.delete(f"/api/risks/{risk['id']}").status_code == 204
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert any(l["action"] == "删除" for l in client.get(f"/api/projects/{pid}/logs").json())
    assert client.get(f"/api/projects/{pid}").status_code == 404
    assert client.get("/api/dashboard").json()["total_projects"] == 0


def test_invalid_inputs_and_missing_relations(client):
    assert client.post("/api/projects", json=project(999)).status_code == 404
    c = post(client, "/api/companies", company())
    assert client.post("/api/projects", json=project(c["id"], planned_end_date="2000-01-01")).status_code == 422
    assert client.post("/api/projects", json=project(c["id"], status="完成啦")).status_code == 422
    assert client.post("/api/projects", json=project(c["id"], manual_progress=101)).status_code == 422
    p = post(client, "/api/projects", project(c["id"]))
    assert client.post("/api/milestones", json=milestone(p["id"], weight=0)).status_code == 422
    assert client.post("/api/milestones", json=milestone(p["id"], actual_end_date=str(date.today()))).status_code == 422
    assert client.post("/api/milestones", json=milestone(p["id"], status="已完成", actual_end_date=str(date.today()+timedelta(days=1)))).status_code == 422
    assert client.post(f"/api/projects/{p['id']}/updates", json={"progress": "  ", "author": "张三"}).status_code == 422
    assert client.get("/api/dashboard?year=10000").status_code == 422


def test_dashboard_empty_year_scope_and_upcoming(client):
    dash = client.get("/api/dashboard").json()
    assert dash["total_projects"] == 0 and dash["completion_rate"] == 0 and dash["total_companies"] == 0
    c = post(client, "/api/companies", company())
    p = post(client, "/api/projects", project(c["id"], start_date="2000-01-01", planned_end_date="2000-12-31"))
    post(client, "/api/milestones", milestone(p["id"]))
    dash = client.get("/api/dashboard").json()
    assert dash["total_projects"] == 0 and dash["overdue_count"] == 1
    assert len(dash["upcoming_milestones"]) == 1
    assert client.get("/api/dashboard?year=2000").json()["total_projects"] == 1


def test_seed_is_idempotent_and_contains_demo_scenarios(client, app):
    seed(app.state.engine)
    before = client.get("/api/dashboard").json()
    with app.state.session_factory() as db:
        log_count = db.scalar(select(func.count()).select_from(OperationLog))
    seed(app.state.engine)
    after = client.get("/api/dashboard").json()
    assert before["total_companies"] == after["total_companies"] == 8
    assert len(client.get("/api/projects").json()) == 6
    assert after["overdue_count"] == 1 and after["high_risk_count"] == 1
    p = client.get("/api/projects", params={"project_type": "法人主体压减"}).json()[0]
    detail = client.get(f"/api/projects/{p['id']}").json()
    assert len(detail["milestones"]) == 5 and len(detail["updates"]) == 2
    assert len({m["owner"] for m in detail["milestones"]}) == 5
    with app.state.session_factory() as db:
        assert db.scalar(select(func.count()).select_from(OperationLog)) == log_count


def test_company_edits_are_atomic_and_logged(client, app):
    original = company()
    c = post(client, "/api/companies", original)
    changed = {**original, "short_name": "改革后集团", "registered_capital": 12000,
               "shareholders": [{"name": "新股东甲", "ratio": 70}, {"name": "新股东乙", "ratio": 30}]}
    response = client.put(f"/api/companies/{c['id']}", json=changed)
    assert response.status_code == 200
    assert response.json()["shareholder_total"] == 100
    assert response.json()["short_name"] == "改革后集团"
    invalid = {**changed, "short_name": "不应保存", "shareholders": [{"name": "甲", "ratio": 100}, {"name": "乙", "ratio": 1}]}
    assert client.put(f"/api/companies/{c['id']}", json=invalid).status_code == 422
    assert client.get(f"/api/companies/{c['id']}").json()["short_name"] == "改革后集团"
    with app.state.session_factory() as db:
        logs = db.scalars(select(OperationLog)).all()
        assert any(l.object_type == "companies" and l.field == "short_name" and l.old_value == '"测试集团"' and l.new_value == '"改革后集团"' for l in logs)
        assert any(l.object_type == "shareholders" and l.action == "删除" and l.field == "name" and l.old_value == '"虚构出资人"' for l in logs)
        assert any(l.object_type == "shareholders" and l.action == "新建" and l.field == "name" and l.new_value == '"新股东甲"' for l in logs)


def test_project_reassignment_and_child_audit_retention(client):
    c1 = post(client, "/api/companies", company())
    c2 = post(client, "/api/companies", company("新责任企业", "DEMO00000000000102"))
    data = project(c1["id"])
    p = post(client, "/api/projects", data)
    pid = p["id"]
    m = post(client, "/api/milestones", milestone(pid))
    risk_data = {"project_id": pid, "description": "需要协调", "level": "中"}
    risk = post(client, "/api/risks", risk_data)
    other = post(client, "/api/projects", project(c1["id"], name="另一项目"))
    assert client.put(f"/api/milestones/{m['id']}", json=milestone(other["id"])).status_code == 422
    assert client.put(f"/api/risks/{risk['id']}", json={**risk_data, "project_id": other["id"]}).status_code == 422
    changed = client.put(f"/api/projects/{pid}", json={**data, "company_id": c2["id"], "project_type": "企业吸收合并"})
    assert changed.status_code == 200 and changed.json()["company_name"] == "新责任企业"
    dash = client.get("/api/dashboard").json()
    assert next(x for x in dash["type_distribution"] if x["name"] == "企业吸收合并")["value"] == 1
    assert next(x for x in dash["company_completion"] if x["id"] == c2["id"])["total"] == 1
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get("/api/risks", params={"project_id": pid}).json() == []
    logs = client.get(f"/api/projects/{pid}/logs").json()
    assert {"projects", "milestones", "risks"}.issubset({l["object_type"] for l in logs if l["action"] == "删除"})


def test_persistence_across_process_restart(tmp_path):
    import subprocess
    import sys
    url = f"sqlite:///{tmp_path / 'restart.db'}"
    script = '''
import sys
from backend.app.main import create_app
from backend.tests.client import TestClient, authenticate
from backend.tests.test_acceptance import company, project
with TestClient(create_app(sys.argv[1])) as client:
    authenticate(client)
    if sys.argv[2] == 'write':
        response = client.post('/api/companies', json=company())
        assert response.status_code == 201, response.text
        response = client.post('/api/projects', json=project(response.json()['id']))
        assert response.status_code == 201, response.text
    else:
        projects = client.get('/api/projects').json()
        assert len(projects) == 1 and projects[0]['name'] == '法人主体压减验收项目'
        assert client.get('/api/dashboard').json()['total_projects'] == 1
print('OK')
'''
    for mode in ["write", "read"]:
        result = subprocess.run([sys.executable, "-c", script, url, mode], capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
        assert "OK" in result.stdout


def test_deleted_object_ids_are_not_reused_for_audit(client):
    c = post(client, "/api/companies", company())
    old = post(client, "/api/projects", project(c["id"]))
    post(client, "/api/milestones", milestone(old["id"]))
    assert client.delete(f"/api/projects/{old['id']}").status_code == 204
    new = post(client, "/api/projects", project(c["id"], name="新的改革项目"))
    assert new["id"] != old["id"]
    assert not any(l["action"] == "删除" for l in client.get(f"/api/projects/{new['id']}/logs").json())
    assert any(l["action"] == "删除" for l in client.get(f"/api/projects/{old['id']}/logs").json())
