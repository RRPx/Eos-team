
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Iterable, Protocol

from app.rules.clock import COMPANY_TZ, company_today
from app.rules.rounding import round_half_up


class TodoLike(Protocol):
    """Fields needed from a To-Do, ORM object or test fixture."""

    due_date: date
    done_at: datetime | None


def week_end_exclusive(week_start: date) -> datetime:
    """Return the next Monday midnight, expressed in UTC."""
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")

    next_monday = week_start + timedelta(days=7)

    local_boundary = datetime.combine(
        next_monday,
        time.min,
        tzinfo=COMPANY_TZ,
    )

    return local_boundary.astimezone(timezone.utc)


def is_overdue(todo: TodoLike, now: datetime) -> bool:
    """An unfinished To-Do is overdue after its due date."""
    return (
        todo.done_at is None
        and todo.due_date < company_today(now)
    )


def completed_in_due_week(todo: TodoLike) -> bool:
    """
    A To-Do counts as completed on time when its
    completion instant is before the next Monday midnight.
    """
    if todo.done_at is None:
        return False

    if (
        todo.done_at.tzinfo is None
        or todo.done_at.utcoffset() is None
    ):
        raise ValueError("done_at must be timezone-aware")

    due_week_start = (
        todo.due_date
        - timedelta(days=todo.due_date.weekday())
    )

    return (
        todo.done_at
        < week_end_exclusive(due_week_start)
    )


def weekly_completion(
    todos: Iterable[TodoLike],
    week_start: date,
) -> dict | None:
    """Calculate completion for To-Dos due in one week."""
    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")

    week_end_date = week_start + timedelta(days=7)

    due_todos = [
        todo
        for todo in todos
        if week_start <= todo.due_date < week_end_date
    ]

    due = len(due_todos)

    if due == 0:
        return None

    done = sum(
        completed_in_due_week(todo)
        for todo in due_todos
    )

    exact_percent = Decimal(done) * 100 / Decimal(due)

    rate_percent = int(round_half_up(exact_percent))

    return {
        "due": due,
        "done": done,
        "rate_percent": rate_percent,
        "meets_target": done * 10 >= due * 9,
    }
