from sqlalchemy import func
from sqlalchemy.orm import Session

from .ids import new_id
from .models import UsageEvent
from .timeutil import now_local
from .vocab import USAGE_TYPES


def log_usage(db: Session, event_type: str, case_id: str = "", draft_id: str = "") -> None:
    if event_type not in USAGE_TYPES:
        raise ValueError("未知的使用记录类型")
    db.add(
        UsageEvent(
            id=new_id("u"),
            type=event_type,
            case_id=case_id or "",
            draft_id=draft_id or "",
            created_at=now_local(),
        )
    )


def usage_summary(db: Session) -> dict:
    rows = db.query(UsageEvent.type, func.count(UsageEvent.id)).group_by(UsageEvent.type).all()
    counts = {key: 0 for key in USAGE_TYPES}
    for event_type, count in rows:
        counts[event_type] = int(count)
    return counts
