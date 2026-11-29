from datetime import datetime
from sqlalchemy import Index, text
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base
from .tenancy import TenantOwned
from .models import utcnow

class Approval(TenantOwned, Base):
    __tablename__ = 'approvals'
    __table_args__ = (
        Index('uq_pending_project_approval', 'project_id', unique=True,
              sqlite_where=text("status = '待审批'"), postgresql_where=text("status = '待审批'")),
        {'sqlite_autoincrement': True})
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int]  # retained after project deletion for audit
    project_name: Mapped[str]
    object_type: Mapped[str] = mapped_column(default='项目状态变更')
    applicant_id: Mapped[int]
    applicant_name: Mapped[str]
    approver_id: Mapped[int | None]
    approver_name: Mapped[str | None]
    from_status: Mapped[str]
    to_status: Mapped[str]
    status: Mapped[str] = mapped_column(default='待审批')
    request_note: Mapped[str]
    opinion: Mapped[str] = mapped_column(default='')
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    decided_at: Mapped[datetime | None]
