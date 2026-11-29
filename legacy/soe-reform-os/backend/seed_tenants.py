"""Second fictional group; no changes to existing demo records."""
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from .app.tenancy import Tenant
from .app.models import Company, Project
from .app.schemas import CompanyInput, ProjectInput
from .app.routers.companies import create_company
from .app.routers.projects import create_project
from .seed_auth import seed_users

def seed_south(engine):
    with Session(engine, expire_on_commit=False) as db:
        tenant = db.scalar(select(Tenant).where(Tenant.name == '南方水务集团（虚构演示）'))
        if not tenant:
            tenant = Tenant(name='南方水务集团（虚构演示）')
            db.add(tenant)
            db.commit()
        db.info['tenant_id'] = tenant.id
        ids = []
        for i, name in enumerate(['南方水务集团', '南方供水公司', '南方污水处理公司']):
            code = f'DEMOS{i+1:013d}'
            c = db.scalar(select(Company).where(Company.credit_code == code))
            if not c:
                row = create_company(CompanyInput(name=name+'（虚构演示）', short_name=name, credit_code=code,
                    level=1 if i == 0 else 2, parent_id=ids[0] if i else None,
                    company_type='国有独资', registered_capital=1000, paid_capital=1000, business='虚构水务服务'), db)
                ids.append(row['id'])
            else:
                ids.append(c.id)
        if not db.scalar(select(Project).where(Project.name == '供水管理优化（虚构演示）')):
            create_project(ProjectInput(name='供水管理优化（虚构演示）', company_id=ids[1], project_type='组织机构优化',
                goal='虚构供水服务管理优化', department='改革部', owner='虚构负责人', start_date=date(2026,1,1), planned_end_date=date(2026,12,31)), db)
        seed_users(db, ids[1], tenant.id, '_south')
