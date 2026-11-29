"""Today is a query over open items and case deadlines, not a stored board."""

from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Case, Item, Training
from .present import case_brief, training_out
from .timeutil import add_days, today_local

RECENT_DAYS = 14


def _recent_or_open(records: list[Training], kind: str, today: str) -> bool:
    cutoff = add_days(today, -RECENT_DAYS)
    for row in records:
        if row.type != kind:
            continue
        if row.status == "open":
            return True
        if row.status == "done" and (row.completed_at or "")[:10] >= cutoff:
            return True
    return False


def suggestions(case: Case, records: list[Training], today: str) -> list[str]:
    found: list[str] = []
    if case.status in ("active", "pending"):
        if not _recent_or_open(records, "ask", today):
            found.append("ask")
        if not _recent_or_open(records, "rehearse", today):
            found.append("rehearse")
    if case.status == "closed" and not any(row.type == "review" for row in records):
        found.append("review")
    return found


def _row(kind: str, row_id: str, title: str, due_at: str | None, case: Case, draft_id: str | None, suggest: list[str]) -> dict:
    return {
        "kind": kind,
        "id": row_id,
        "title": title,
        "due_at": due_at,
        "case_id": case.id,
        "case_title": case.title,
        "case_status": case.status,
        "draft_id": draft_id,
        "suggest": suggest,
    }


def build_today(db: Session, today: str | None = None) -> dict:
    today = today or today_local()
    horizon = add_days(today, 7)
    cases = db.query(Case).all()
    training = db.query(Training).all()
    by_case: dict[str, list[Training]] = {}
    for row in training:
        by_case.setdefault(row.case_id, []).append(row)

    groups = {"overdue": [], "today": [], "upcoming": [], "unscheduled": []}

    def place(due_at: str | None) -> str | None:
        if not due_at:
            return "unscheduled"
        if due_at < today:
            return "overdue"
        if due_at == today:
            return "today"
        if today < due_at <= horizon:
            return "upcoming"
        return None

    for case in cases:
        records = by_case.get(case.id, [])
        suggest = suggestions(case, records, today)
        items = db.query(Item).filter(Item.case_id == case.id).all()
        open_items = [item for item in items if item.status == "open"]
        dated = [item for item in open_items if item.due_at]
        if case.due_at and not dated and case.status in ("active", "pending"):
            bucket = place(case.due_at)
            if bucket and bucket != "unscheduled":
                groups[bucket].append(
                    _row("case_due", case.id, "本案期限", case.due_at, case, case.current_draft_id, suggest)
                )
        for item in open_items:
            bucket = place(item.due_at)
            if bucket is None:
                continue
            groups[bucket].append(
                _row("item", item.id, item.title, item.due_at, case, item.draft_id or case.current_draft_id, suggest)
            )

    for name in groups:
        groups[name].sort(key=lambda row: (row["due_at"] or "9999-99-99", row["title"]))

    return {"date": today, **groups}


def training_home(db: Session, today: str | None = None, query: str = "") -> dict:
    today = today or today_local()
    cases = db.query(Case).order_by(Case.updated_at.desc()).all()
    records = db.query(Training).all()
    by_case: dict[str, list[Training]] = {}
    titles = {case.id: case.title for case in cases}
    for row in records:
        by_case.setdefault(row.case_id, []).append(row)
    ask, rehearse, review = [], [], []
    for case in cases:
        rows = by_case.get(case.id, [])
        if case.status in ("active", "pending"):
            if not _recent_or_open(rows, "ask", today):
                ask.append(case_brief(case))
            if not _recent_or_open(rows, "rehearse", today):
                rehearse.append(case_brief(case))
        if case.status == "closed" and not any(row.type == "review" for row in rows):
            review.append(case_brief(case))
    needle = query.strip()
    done = []
    for row in records:
        if row.status != "done":
            continue
        title = titles.get(row.case_id, "")
        haystack = " ".join([title, row.takeaway or "", row.input_text or ""])
        if needle and needle not in haystack:
            continue
        done.append(training_out(row, title))
    done.sort(key=lambda item: item["completed_at"] or "", reverse=True)
    return {"ask": ask, "rehearse": rehearse, "review": review, "done": done}
