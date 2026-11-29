"""Demo credentials live only in this explicit seed module, never login logic."""
from sqlalchemy import select
from .app.auth import hash_password, ADMIN, LEADER, OPERATOR, VIEWER
from .app.auth_models import User

def seed_users(db, company_id=None, tenant_id=1, suffix=''):
    for username, name, role in [('admin', '演示管理员', ADMIN), ('leader', '演示领导', LEADER), ('operator', '演示经办', OPERATOR), ('viewer', '演示只读', VIEWER)]:
        username += suffix
        if not db.scalar(select(User).where(User.username == username)):
            db.add(User(username=username, name=name+'（虚构）', role=role, tenant_id=tenant_id,
                        company_id=company_id if role == OPERATOR else None,
                        password_hash=hash_password('demo1234'), enabled=True, is_platform_admin=(username == 'admin' and tenant_id == 1)))
    db.commit()
