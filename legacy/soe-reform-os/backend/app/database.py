from pathlib import Path
import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase

DEFAULT_DB = Path(__file__).resolve().parents[1] / 'data' / 'soe.db'

class Base(DeclarativeBase):
    pass

def make_engine(url=None):
    url = url or os.getenv('SOE_DATABASE_URL')
    if not url:
        DEFAULT_DB.parent.mkdir(parents=True, exist_ok=True)
        url = f'sqlite:///{DEFAULT_DB}'
    is_sqlite = url.startswith('sqlite:') or url.startswith('sqlite+')
    if is_sqlite:
        from sqlalchemy.engine import make_url
        database = make_url(url).database
        if database and database != ':memory:':
            Path(database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, **({'connect_args': {'check_same_thread':False,'timeout':20}} if is_sqlite else {'pool_pre_ping':True}))
    if is_sqlite:
        @event.listens_for(engine, 'connect')
        def sqlite_settings(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine
