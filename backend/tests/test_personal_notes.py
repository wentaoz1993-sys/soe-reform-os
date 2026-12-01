from datetime import datetime, timedelta, timezone

from backend.app.tenancy import Tenant
from backend.seed_auth import seed_users
from backend.tests.test_acceptance import post
from backend.tests.test_phase2 import setup_project
from backend.tests.test_phase3 import login_as


def test_quick_notes_and_weekly_window(client, app):
    project = setup_project(client)
    path = f"/api/projects/{project['id']}"
    post(client, path + '/updates', dict(progress='上次沟通', issues='待批', next_steps='联系经办', author='测试'))
    note = post(client, path + '/updates', dict(progress='已联系', author='测试'))
    detail = client.get(path).json()
    assert (detail['issues'], detail['next_steps']) == ('待批', '联系经办')

    stamp = datetime.fromisoformat(note['created_at']).astimezone(timezone(timedelta(hours=8)))
    def read(start, end):
        return client.get('/api/projects/weekly/updates', params={'start': start.isoformat(), 'end': end.isoformat()})

    rows = read(stamp, stamp).json()
    assert any(row['id'] == note['id'] and row['project_name'] == project['name'] for row in rows)
    assert read(stamp + timedelta(seconds=1), stamp + timedelta(seconds=2)).json() == []
    assert read(stamp, stamp - timedelta(seconds=1)).status_code == 422
    assert read(stamp, stamp + timedelta(days=10)).status_code == 422
    with app.state.session_factory() as db:
        tenant = Tenant(name='周报隔离测试')
        db.add(tenant)
        db.flush()
        seed_users(db, tenant_id=tenant.id, suffix='_south')
    login_as(client, 'admin_south')
    assert read(stamp, stamp).json() == []
