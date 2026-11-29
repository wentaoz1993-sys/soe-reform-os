from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Case(Base):
    __tablename__ = "cases"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active")
    due_at: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sensitivity: Mapped[str] = mapped_column(String(20), default="unset")
    sensitivity_reason: Mapped[str | None] = mapped_column(String(20), nullable=True)
    facts: Mapped[str] = mapped_column(Text, default="")
    judgment: Mapped[str] = mapped_column(Text, default="")
    current_draft_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    tags: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))
    closed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)

    items: Mapped[list["Item"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    drafts: Mapped[list["Draft"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    materials: Mapped[list["Material"]] = relationship(back_populates="case", cascade="all, delete-orphan")
    training: Mapped[list["Training"]] = relationship(back_populates="case", cascade="all, delete-orphan")


class Item(Base):
    __tablename__ = "items"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[str | None] = mapped_column(String(10), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    draft_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))

    case: Mapped[Case] = relationship(back_populates="items")


class Draft(Base):
    __tablename__ = "drafts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200))
    doc_kind: Mapped[str] = mapped_column(String(20), default="other")
    recipient: Mapped[str] = mapped_column(String(200), default="")
    signer: Mapped[str] = mapped_column(String(200), default="")
    sign_date: Mapped[str] = mapped_column(String(40), default="")
    body_path: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[str] = mapped_column(String(32))
    updated_at: Mapped[str] = mapped_column(String(32))

    case: Mapped[Case] = relationship(back_populates="drafts")
    versions: Mapped[list["Version"]] = relationship(back_populates="draft", cascade="all, delete-orphan")
    exports: Mapped[list["ExportRecord"]] = relationship(back_populates="draft", cascade="all, delete-orphan")


class Version(Base):
    __tablename__ = "versions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"))
    label: Mapped[str] = mapped_column(String(80), default="")
    note: Mapped[str] = mapped_column(String(300), default="")
    snapshot_path: Mapped[str] = mapped_column(String(300))
    created_at: Mapped[str] = mapped_column(String(32))

    draft: Mapped[Draft] = relationship(back_populates="versions")


class Material(Base):
    __tablename__ = "materials"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    filename: Mapped[str] = mapped_column(String(300))
    stored_path: Mapped[str] = mapped_column(String(400))
    source_path: Mapped[str] = mapped_column(Text, default="")
    kind: Mapped[str] = mapped_column(String(20), default="other")
    sensitivity_override: Mapped[str | None] = mapped_column(String(20), nullable=True)
    added_at: Mapped[str] = mapped_column(String(32))

    case: Mapped[Case] = relationship(back_populates="materials")


class Training(Base):
    __tablename__ = "training"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    case_id: Mapped[str] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    type: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20), default="open")
    draft_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    version_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    prompt_ref: Mapped[str] = mapped_column(String(200), default="")
    prompt_snapshot: Mapped[str] = mapped_column(Text, default="")
    input_text: Mapped[str] = mapped_column(Text, default="")
    output_text: Mapped[str] = mapped_column(Text, default="")
    takeaway: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String(32))
    completed_at: Mapped[str | None] = mapped_column(String(32), nullable=True)
    model_endpoint_id: Mapped[str] = mapped_column(String(80), default="")
    model_name: Mapped[str] = mapped_column(String(120), default="")

    case: Mapped[Case] = relationship(back_populates="training")


class ExportRecord(Base):
    __tablename__ = "exports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    draft_id: Mapped[str] = mapped_column(ForeignKey("drafts.id", ondelete="CASCADE"))
    format: Mapped[str] = mapped_column(String(10))
    output_path: Mapped[str] = mapped_column(String(400))
    created_at: Mapped[str] = mapped_column(String(32))

    draft: Mapped[Draft] = relationship(back_populates="exports")


class UsageEvent(Base):
    __tablename__ = "usage_events"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    type: Mapped[str] = mapped_column(String(40))
    case_id: Mapped[str] = mapped_column(String(32), default="")
    draft_id: Mapped[str] = mapped_column(String(32), default="")
    created_at: Mapped[str] = mapped_column(String(32))


class AiAudit(Base):
    __tablename__ = "ai_audit"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    created_at: Mapped[str] = mapped_column(String(32))
    purpose: Mapped[str] = mapped_column(String(20))
    case_id: Mapped[str] = mapped_column(String(32), default="")
    material_ids: Mapped[str] = mapped_column(Text, default="[]")
    effective_sensitivity: Mapped[str] = mapped_column(String(20), default="")
    intended_endpoint_id: Mapped[str] = mapped_column(String(80), default="")
    intended_kind: Mapped[str] = mapped_column(String(20), default="")
    actual_endpoint_id: Mapped[str] = mapped_column(String(80), default="")
    actual_kind: Mapped[str] = mapped_column(String(20), default="")
    blocked: Mapped[int] = mapped_column(default=0)
    block_reason: Mapped[str] = mapped_column(String(40), default="")
    success: Mapped[int] = mapped_column(default=0)
    char_count: Mapped[int] = mapped_column(default=0)
    cloud_confirmed_at: Mapped[str] = mapped_column(String(32), default="")
