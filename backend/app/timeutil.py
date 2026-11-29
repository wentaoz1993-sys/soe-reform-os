from datetime import date, datetime, timedelta


def now_local() -> str:
    return datetime.now().replace(microsecond=0).isoformat()


def today_local() -> str:
    """Calendar date on the computer running the app. 'Today' follows this clock."""
    return date.today().isoformat()


def add_days(iso_day: str, days: int) -> str:
    return (date.fromisoformat(iso_day) + timedelta(days=days)).isoformat()
