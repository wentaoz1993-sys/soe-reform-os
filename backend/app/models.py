from datetime import date, datetime, timezone
from sqlalchemy import String, Text, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base
from .tenancy import TenantOwned

def utcnow():
    return datetime.now(timezone.utc)

class Company(TenantOwned, Base):
    __tablename__ = "companies"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    short_name: Mapped[str] = mapped_column(String(100))
    credit_code: Mapped[str] = mapped_column(String(18), unique=True)
    level: Mapped[int]
    company_type: Mapped[str]
    registered_capital: Mapped[float] = mapped_column(Numeric(18, 2))
    paid_capital: Mapped[float] = mapped_column(Numeric(18, 2))
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    business: Mapped[str] = mapped_column(Text)
    survival_status: Mapped[str]
    business_status: Mapped[str]
    property_status: Mapped[str]
    shareholders: Mapped[list["Shareholder"]] = relationship(cascade="all, delete-orphan", lazy="selectin")

class Shareholder(TenantOwned, Base):
    __tablename__ = "shareholders"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="CASCADE"))
    name: Mapped[str]
    ratio: Mapped[float] = mapped_column(Numeric(7, 4))

class Project(TenantOwned, Base):
    __tablename__ = "projects"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id", ondelete="RESTRICT"))
    project_type: Mapped[str]
    goal: Mapped[str] = mapped_column(Text)
    department: Mapped[str]
    owner: Mapped[str]
    start_date: Mapped[date]
    planned_end_date: Mapped[date]
    status: Mapped[str]
    prerequisites: Mapped[str] = mapped_column(Text)
    issues: Mapped[str] = mapped_column(Text)
    next_steps: Mapped[str] = mapped_column(Text)
    manual_progress: Mapped[float | None]
    company: Mapped[Company] = relationship(lazy="joined")
    milestones: Mapped[list["Milestone"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    updates: Mapped[list["ProjectUpdate"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    workflow_nodes: Mapped[list["ProjectNode"]] = relationship(cascade="all, delete-orphan", lazy="selectin")
    risks: Mapped[list["Risk"]] = relationship(cascade="all, delete-orphan", lazy="selectin")

class Milestone(TenantOwned, Base):
    __tablename__ = "milestones"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    name: Mapped[str]
    weight: Mapped[float | None]
    owner: Mapped[str]
    planned_end_date: Mapped[date]
    actual_end_date: Mapped[date | None]
    status: Mapped[str]

class ProjectUpdate(TenantOwned, Base):
    __tablename__ = "project_updates"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    progress: Mapped[str] = mapped_column(Text)
    issues: Mapped[str] = mapped_column(Text)
    next_steps: Mapped[str] = mapped_column(Text)
    author: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

class Risk(TenantOwned, Base):
    __tablename__ = "risks"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"))
    description: Mapped[str] = mapped_column(Text)
    level: Mapped[str]
    mitigation: Mapped[str] = mapped_column(Text)
    status: Mapped[str]

class OperationLog(TenantOwned, Base):
    __tablename__ = "operation_logs"
    __table_args__ = {"sqlite_autoincrement": True}
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    object_type: Mapped[str]
    object_id: Mapped[int]
    project_id: Mapped[int | None]  # retain audit records even after deletion
    actor_id: Mapped[int | None]
    actor_name: Mapped[str] = mapped_column(default="历史未认证")
    action: Mapped[str]
    field: Mapped[str]
    old_value: Mapped[str | None] = mapped_column(Text)
    new_value: Mapped[str | None] = mapped_column(Text)
