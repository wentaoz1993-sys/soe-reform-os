"""Request-scoped ORM tenant filtering, including eager/lazy relationship loads."""
from fastapi import HTTPException
from sqlalchemy import event, select
from sqlalchemy.orm import Session, with_loader_criteria, Mapped, mapped_column
from .database import Base

class Tenant(Base):
    __tablename__ = 'tenants'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(unique=True)

class TenantOwned:
    # Logical FK maintained by trusted migrations and request context, same for upgraded SQLite.
    tenant_id: Mapped[int] = mapped_column(default=1, server_default='1', index=True)

@event.listens_for(Session, 'do_orm_execute')
def tenant_queries(state):
    tenant_id = state.session.info.get('tenant_id')
    if tenant_id is not None and state.is_select:
        state.statement = state.statement.options(with_loader_criteria(TenantOwned, lambda cls: cls.tenant_id == tenant_id, include_aliases=True))

@event.listens_for(Session, 'before_flush')
def tenant_writes(db, context, instances):
    tenant_id = db.info.get('tenant_id')
    if tenant_id is None:
        return  # trusted local maintenance/seed session, never a business request
    for obj in db.new:
        if isinstance(obj, TenantOwned):
            if obj.tenant_id is not None and obj.tenant_id != tenant_id:
                raise HTTPException(403, '禁止跨租户写入')
            obj.tenant_id = tenant_id
    for obj in list(db.dirty) + list(db.deleted):
        if isinstance(obj, TenantOwned) and obj.tenant_id != tenant_id:
            raise HTTPException(404, '记录不存在')
