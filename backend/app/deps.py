from pathlib import Path

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session


def get_db(request: Request):
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    db: Session = request.app.state.Session()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_root(request: Request) -> Path:
    if not request.app.state.configured:
        raise HTTPException(status_code=409, detail="还没有数据根。")
    return request.app.state.data_root
