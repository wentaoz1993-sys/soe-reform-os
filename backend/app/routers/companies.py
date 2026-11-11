from fastapi import APIRouter, HTTPException
from sqlalchemy import select, or_
from ..models import Company, Shareholder, Project
from ..schemas import CompanyInput
from ..services import DB, require, record, audit, update_fields, company_view, project_view, validate_company

router = APIRouter(prefix="/api/companies", tags=["企业档案"])

@router.get("")
def list_companies(db: DB, search: str = "", level: int | None = None):
    stmt = select(Company)
    if search:
        stmt = stmt.where(or_(Company.name.contains(search, autoescape=True), Company.short_name.contains(search, autoescape=True), Company.credit_code.contains(search, autoescape=True)))
    if level is not None:
        stmt = stmt.where(Company.level == level)
    return [company_view(c) for c in db.scalars(stmt.order_by(Company.level, Company.id))]

@router.post("", status_code=201)
def create_company(data: CompanyInput, db: DB):
    validate_company(db, data)
    obj = Company(**data.model_dump(exclude={"shareholders"}))
    obj.shareholders = [Shareholder(**s.model_dump()) for s in data.shareholders]
    db.add(obj)
    db.flush()
    audit(db, obj, action="新建")
    for s in obj.shareholders:
        audit(db, s, action="新建")
    db.commit()
    return company_view(obj)

@router.get("/{id}")
def get_company(id: int, db: DB):
    obj = require(db, Company, id)
    projects = db.scalars(select(Project).where(Project.company_id == id)).all()
    return {**company_view(obj), "projects": [project_view(p) for p in projects]}

@router.put("/{id}")
def edit_company(id: int, data: CompanyInput, db: DB):
    obj = require(db, Company, id)
    validate_company(db, data, id)
    before = record(obj)
    old_shares = [{"name": s.name, "ratio": float(s.ratio)} for s in obj.shareholders]
    new_shares = [{"name": s.name, "ratio": float(s.ratio)} for s in data.shareholders]
    update_fields(obj, data.model_dump(exclude={"shareholders"}))
    if old_shares != new_shares:
        for s in obj.shareholders:
            audit(db, s, record(s), action="删除")
        obj.shareholders = [Shareholder(**s.model_dump()) for s in data.shareholders]
        db.flush()
        for s in obj.shareholders:
            audit(db, s, action="新建")
    audit(db, obj, before)
    db.commit()
    return company_view(obj)

@router.delete("/{id}", status_code=204)
def delete_company(id: int, db: DB):
    obj = require(db, Company, id)
    if db.scalar(select(Company.id).where(Company.parent_id == id)) or db.scalar(select(Project.id).where(Project.company_id == id)):
        raise HTTPException(409, "企业仍有关联项目或下属企业，请先调整关联关系")
    for s in obj.shareholders:
        audit(db, s, record(s), action="删除")
    audit(db, obj, record(obj), action="删除")
    db.delete(obj)
    db.commit()
