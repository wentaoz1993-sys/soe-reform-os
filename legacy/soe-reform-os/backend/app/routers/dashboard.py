from datetime import date, timedelta, datetime, timezone
from fastapi import APIRouter, Query
from sqlalchemy import select
from ..models import Company, Project
from ..schemas import PROJECT_TYPES, PROJECT_STATUSES
from ..services import DB, project_view, record

router = APIRouter(prefix="/api/dashboard", tags=["领导驾驶舱"])

@router.get("")
def dashboard(db: DB, year: int | None = Query(None, ge=1900, le=9999)):
    today = date.today()
    year = year or today.year
    all_projects = db.scalars(select(Project).order_by(Project.id)).all()
    projects = [p for p in all_projects if p.start_date.year == year]
    companies = db.scalars(select(Company).order_by(Company.level, Company.id)).all()
    status_counts = {s: sum(p.status == s for p in projects) for s in PROJECT_STATUSES}
    by_company = []
    for c in companies:
        owned = [p for p in projects if p.company_id == c.id]
        done = sum(p.status == "已完成" for p in owned)
        by_company.append({"id": c.id, "name": c.short_name, "total": len(owned), "completed": done,
            "completion_rate": round(done / len(owned) * 100, 1) if owned else 0,
            "projects": [project_view(p) for p in owned]})
    overdue = [project_view(p) for p in all_projects if p.planned_end_date < today and p.status != "已完成"]
    upcoming = [{**record(m), "project_name": p.name} for p in all_projects if p.status != "已完成"
                for m in p.milestones if m.status != "已完成" and today <= m.planned_end_date <= today + timedelta(days=30)]
    high_risks = [{**record(r), "project_name": p.name} for p in all_projects for r in p.risks if r.level == "高" and r.status == "开放"]
    return {"year": year, "as_of": datetime.now(timezone.utc).isoformat(),
        "scope": "年度任务按开始日期所属年度统计；企业总数和风险、逾期、近期节点覆盖全部年度。",
        "total_projects": len(projects), "status_counts": status_counts,
        "total_companies": len(companies),
        "completion_rate": round(status_counts["已完成"] / len(projects) * 100, 1) if projects else 0,
        "type_distribution": [{"name": t, "value": sum(p.project_type == t for p in projects)} for t in PROJECT_TYPES],
        "company_completion": by_company,
        "upcoming_milestones": sorted(upcoming, key=lambda m: (m["planned_end_date"], m["id"])),
        "overdue_projects": sorted(overdue, key=lambda p: p["planned_end_date"]),
        "high_risks": high_risks,
        "overdue_count": len(overdue), "high_risk_count": len(high_risks)}
