"""Additive phase-two tables; existing phase-one columns are unchanged."""
from datetime import date, datetime
from sqlalchemy import ForeignKey, JSON, Text, Numeric
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .database import Base
from .tenancy import TenantOwned
from .models import utcnow

class StructureVersion(TenantOwned, Base):
    __tablename__ = 'structure_versions'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    kind: Mapped[str]
    baseline_date: Mapped[date]
    description: Mapped[str] = mapped_column(Text)
    entries: Mapped[list['StructureEntry']] = relationship(cascade='all, delete-orphan', lazy='selectin')

class StructureEntry(TenantOwned, Base):
    __tablename__ = 'structure_holdings'
    id: Mapped[int] = mapped_column(primary_key=True)
    version_id: Mapped[int] = mapped_column(ForeignKey('structure_versions.id', ondelete='CASCADE'))
    # Snapshot identity, deliberately no FK to live companies: history survives deletion/renaming.
    company_id: Mapped[int]
    company_name: Mapped[str]
    parent_id: Mapped[int | None]
    shareholders: Mapped[list] = mapped_column(JSON)

class WorkflowTemplate(TenantOwned, Base):
    __tablename__ = 'workflow_templates'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str]
    project_type: Mapped[str]
    description: Mapped[str] = mapped_column(Text)
    nodes: Mapped[list['TemplateNode']] = relationship(cascade='all, delete-orphan', lazy='selectin', order_by='TemplateNode.position')

class TemplateNode(TenantOwned, Base):
    __tablename__ = 'template_nodes'
    id: Mapped[int] = mapped_column(primary_key=True)
    template_id: Mapped[int] = mapped_column(ForeignKey('workflow_templates.id', ondelete='CASCADE'))
    name: Mapped[str]
    position: Mapped[int]
    description: Mapped[str] = mapped_column(Text)
    prerequisites: Mapped[str] = mapped_column(Text)
    materials: Mapped[str] = mapped_column(Text)
    suggested_days: Mapped[int]

class ProjectNode(TenantOwned, Base):
    __tablename__ = 'project_nodes'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey('projects.id', ondelete='CASCADE'))
    template_name: Mapped[str]
    name: Mapped[str]
    position: Mapped[int]
    description: Mapped[str] = mapped_column(Text)
    prerequisites: Mapped[str] = mapped_column(Text)
    materials: Mapped[str] = mapped_column(Text)
    suggested_days: Mapped[int]
    status: Mapped[str]
    planned_end_date: Mapped[date | None]
    actual_end_date: Mapped[date | None]
    notes: Mapped[str] = mapped_column(Text)
    files: Mapped[list['ProofFile']] = relationship(cascade='all, delete-orphan', lazy='selectin')

class ProofFile(TenantOwned, Base):
    __tablename__ = 'proof_files'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    node_id: Mapped[int] = mapped_column(ForeignKey('project_nodes.id', ondelete='CASCADE'))
    original_name: Mapped[str]
    storage_name: Mapped[str]
    content_type: Mapped[str]
    size: Mapped[int]
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

class KpiScheme(TenantOwned, Base):
    __tablename__ = 'kpi_schemes'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int]
    name: Mapped[str]
    version_note: Mapped[str] = mapped_column(Text)
    indicators: Mapped[list['KpiIndicator']] = relationship(cascade='all, delete-orphan', lazy='selectin')

class KpiIndicator(TenantOwned, Base):
    __tablename__ = 'kpi_indicators'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    scheme_id: Mapped[int] = mapped_column(ForeignKey('kpi_schemes.id', ondelete='CASCADE'))
    name: Mapped[str]
    definition: Mapped[str] = mapped_column(Text)
    category: Mapped[str]
    company_id: Mapped[int] = mapped_column(ForeignKey('companies.id', ondelete='RESTRICT'))
    target: Mapped[float | None]
    actual: Mapped[float | None]
    unit: Mapped[str]
    weight: Mapped[float] = mapped_column(Numeric(10, 4))
    data_scope: Mapped[str] = mapped_column(Text)
    calculation_rule: Mapped[str] = mapped_column(Text)
    warning_threshold: Mapped[float | None]
    updated_date: Mapped[date | None]
    rating: Mapped[str | None]
    rating_notes: Mapped[str] = mapped_column(Text)

class ReportRecord(TenantOwned, Base):
    __tablename__ = 'report_records'
    __table_args__ = {'sqlite_autoincrement': True}
    id: Mapped[int] = mapped_column(primary_key=True)
    report_type: Mapped[str]
    period_start: Mapped[date]
    period_end: Mapped[date]
    project_ids: Mapped[list] = mapped_column(JSON)
    snapshot: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    title: Mapped[str]
    storage_name: Mapped[str]
