
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.core.config import settings


COMPANY_TZ = ZoneInfo("America/Chicago")


def app_now() -> datetime:
    """Return the configured, timezone-aware UTC clock."""
    now = settings.app_now

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("APP_NOW must include a timezone")

    return now.astimezone(timezone.utc)


def company_now(now: datetime) -> datetime:
    """Convert an instant to the company timezone."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Expected timezone-aware datetime")

    return now.astimezone(COMPANY_TZ)


def company_today(now: datetime) -> date:
    return company_now(now).date()


def week_start_for_date(day: date) -> date:
    """Return the Monday of the provided calendar week."""
    return day - timedelta(days=day.weekday())


def current_week_start(now: datetime) -> date:
    return week_start_for_date(company_today(now))


def last_closed_week_start(now: datetime) -> date:
    return current_week_start(now) - timedelta(weeks=1)


def scorecard_weeks(now: datetime) -> list[date]:
    """Return 13 Mondays, oldest to newest."""
    current = current_week_start(now)

    return [
        current - timedelta(weeks=offset)
        for offset in range(12, -1, -1)
    ]


def is_closed_week(week_start: date, now: datetime) -> bool:
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")

    return week_start < current_week_start(now)
