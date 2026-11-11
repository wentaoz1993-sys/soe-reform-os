"""Idempotent additive migration of the known phase 1/2 SQLite schema."""
from sqlalchemy import inspect, text
from .database import Base
from . import auth_models, approval_models

def migrate(engine):
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        if 'is_platform_admin' not in {c['name'] for c in inspect(conn).get_columns('users')}:
            conn.execute(text('ALTER TABLE users ADD COLUMN is_platform_admin BOOLEAN NOT NULL DEFAULT FALSE'))
        columns = {c['name'] for c in inspect(conn).get_columns('operation_logs')}
        for name, sql_type in [('actor_id', 'INTEGER'), ('actor_name', "VARCHAR DEFAULT '历史未认证' NOT NULL")]:
            if name not in columns:
                conn.execute(text(f'ALTER TABLE operation_logs ADD COLUMN {name} {sql_type}'))

        for table in Base.metadata.sorted_tables:
            if 'tenant_id' not in table.c or table.name == 'users':
                continue
            columns = {c['name'] for c in inspect(conn).get_columns(table.name)}
            if 'tenant_id' not in columns:
                conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN tenant_id INTEGER NOT NULL DEFAULT 1'))
                conn.execute(text(f'CREATE INDEX IF NOT EXISTS "ix_{table.name}_tenant_id" ON "{table.name}" (tenant_id)'))
        if not conn.execute(text('SELECT id FROM tenants WHERE id=1')).first():
            conn.execute(text("INSERT INTO tenants (id, name) VALUES (1, '北方城投集团（虚构演示）')"))

        if engine.dialect.name == 'postgresql':
            conn.execute(text("SELECT setval(pg_get_serial_sequence('tenants','id'), (SELECT MAX(id) FROM tenants))"))
