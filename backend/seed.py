"""Idempotent fictional demo data. Run from repository root: backend/.venv/bin/python -m backend.seed"""
from datetime import date, timedelta
from backend.seed_phase2 import seed_phase2
from sqlalchemy import select
from sqlalchemy.orm import Session
from backend.app.database import Base, make_engine
from backend.app.models import Company, Project
from backend.app.schemas import CompanyInput, ShareholderInput, ProjectInput, MilestoneInput, UpdateInput, RiskInput
from backend.app.routers.companies import create_company
from backend.app.routers.projects import create_project, add_update
from backend.app.routers.milestones import create_milestone
from backend.app.routers.risks import create_risk


def seed(engine):
    from backend.app.migrations import migrate
    from backend.seed_auth import seed_users
    migrate(engine)
    today = date.today()
    names = ["北方城投集团", "北方城建投资", "北方交通发展", "北方城市服务", "北方园区运营", "北方绿色能源", "北方资产管理", "北方旧城开发"]
    ids = []
    with Session(engine, expire_on_commit=False) as db:
        db.info["tenant_id"] = 1
        for i, name in enumerate(names):
            code = f"DEMO{i + 1:014d}"
            existing = db.scalar(select(Company).where(Company.credit_code == code))
            if existing:
                ids.append(existing.id)
                continue
            parent_index = 0 if i < 6 else (1 if i == 6 else 3)
            data = CompanyInput(name=name + "有限公司（虚构演示）", short_name=name,
                credit_code=code, level=1 if i == 0 else (2 if i < 6 else 3),
                company_type="国有独资" if i < 6 else "国有控股",
                registered_capital=100000 if i == 0 else 10000 + i * 1000,
                paid_capital=80000 if i == 0 else 8000,
                parent_id=None if i == 0 else ids[parent_index],
                business="虚构演示：城市基础设施建设与公共服务", survival_status="存续",
                business_status="正常", property_status="已登记",
                shareholders=[ShareholderInput(name="虚构出资人（演示）" if i == 0 else names[parent_index] + "（虚构演示）", ratio=100)])
            ids.append(create_company(data, db)["id"])
        specs = [
            ("旧城开发公司法人主体压减", 7, "法人主体压减", "进行中", 45, "林知远", "改革发展部"),
            ("园区运营股权无偿划转", 4, "股权无偿划转", "延期", -12, "陈清禾", "产权管理部"),
            ("城市服务组织机构优化", 3, "组织机构优化", "已完成", -5, "周明川", "人力资源部"),
            ("绿色能源主责主业调整", 5, "主责主业调整", "未启动", 70, "许若宁", "战略规划部"),
            ("城建与资产板块重组整合", 1, "重组整合", "进行中", 90, "沈景行", "改革发展部"),
            ("交通发展企业治理完善", 2, "企业治理完善", "进行中", 60, "苏望舒", "董事会办公室"),
        ]
        for index, (name, ci, kind, status, days, owner, department) in enumerate(specs):
            name += "（虚构演示）"
            if db.scalar(select(Project.id).where(Project.name == name, Project.company_id == ids[ci])):
                continue
            end = today + timedelta(days=days)
            start = min(date(today.year, 1, 1), end - timedelta(days=60))
            project = create_project(ProjectInput(name=name, company_id=ids[ci], project_type=kind,
                goal="完成方案论证、内部决策与登记手续，形成改革闭环（虚构演示）。",
                department=department, owner=owner, start_date=start, planned_end_date=end, status=status,
                prerequisites="完成资产与人员情况核查", issues="", next_steps="按里程碑推动专项工作"), db)
            pid = project["id"]
            node_names = ["完成清产核资", "形成压减实施方案", "完成内部决策", "办理注销登记", "完成档案移交"] if index == 0 else ["形成实施方案", "完成决策与执行", "验收归档"]
            owners = ["林知远", "陈清禾", "周明川", "许若宁", "沈景行"]
            for j, node_name in enumerate(node_names):
                completed = status == "已完成" or (status != "未启动" and j == 0)
                planned = today + timedelta(days=(j * 10 - 10) if days >= 0 else days - (len(node_names) - j) * 5)
                create_milestone(MilestoneInput(project_id=pid, name=node_name, weight=20 if index == 0 else None,
                    owner=owners[j], planned_end_date=planned,
                    status="已完成" if completed else "未启动",
                    actual_end_date=today - timedelta(days=14) if completed else None), db)
            if status != "未启动":
                add_update(pid, UpdateInput(progress="已组织专项工作组，完成基础材料梳理（虚构演示）。", issues="部分历史资料待补齐", next_steps="协调相关单位补充资料", author=owner), db)
                add_update(pid, UpdateInput(progress="召开阶段推进会议，明确各责任人工作节点（虚构演示）。", issues="评估材料尚待复核" if index == 1 else "暂无新增问题", next_steps="跟踪下一节点办理进展", author=owner), db)
            if index == 1:
                create_risk(RiskInput(project_id=pid, description="评估资料复核滞后，已影响股权划转计划（虚构演示）。", level="高", mitigation="产权管理部牵头补齐资料，每周跟踪复核进度。"), db)
            elif index == 0:
                create_risk(RiskInput(project_id=pid, description="历史档案交接可能影响注销进度（虚构演示）。", level="中", mitigation="提前建立档案清单，指定专人对接。"), db)
        seed_phase2(db)
        seed_users(db, ids[0])
    from backend.seed_tenants import seed_south
    seed_south(engine)
    return {"companies": len(names), "projects": len(specs)}

if __name__ == "__main__":
    engine = make_engine()
    result = seed(engine)
    print(f"虚构演示数据已就绪：{result}；重复执行不覆盖已存在记录。")
    engine.dispose()
