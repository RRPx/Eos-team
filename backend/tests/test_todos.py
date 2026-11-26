
from dataclasses import dataclass
from datetime import date, datetime, timezone

import pytest

from app.rules.rounding import round_half_up
from app.rules.todos import (
    completed_in_due_week,
    is_overdue,
    week_end_exclusive,
    weekly_completion,
)
from decimal import Decimal


NOW = datetime(
    2026, 11, 11, 15, 0,
    tzinfo=timezone.utc,
)

WEEK = date(2026, 11, 2)


@dataclass
class FakeTodo:
    due_date: date
    done_at: datetime | None = None


def utc(value: str) -> datetime:
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def test_week_boundary_is_chicago_midnight():
    assert week_end_exclusive(WEEK) == utc(
        "2026-11-09T06:00:00Z"
    )


def test_spring_dst_week_boundary():
    assert week_end_exclusive(
        date(2026, 3, 2)
    ) == utc("2026-03-09T05:00:00Z")


def test_t28_completed_on_time():
    todo = FakeTodo(
        due_date=date(2026, 11, 6),
        done_at=utc("2026-11-09T05:59:00Z"),
    )

    assert completed_in_due_week(todo) is True


def test_t29_completed_late():
    todo = FakeTodo(
        due_date=date(2026, 11, 8),
        done_at=utc("2026-11-09T06:01:00Z"),
    )

    assert completed_in_due_week(todo) is False


def test_exact_boundary_is_late():
    todo = FakeTodo(
        due_date=date(2026, 11, 8),
        done_at=utc("2026-11-09T06:00:00Z"),
    )

    assert completed_in_due_week(todo) is False


def test_due_today_is_not_overdue():
    todo = FakeTodo(date(2026, 11, 11))
    assert is_overdue(todo, NOW) is False


def test_unfinished_past_due_is_overdue():
    todo = FakeTodo(date(2026, 11, 10))
    assert is_overdue(todo, NOW) is True


def test_completed_late_is_not_currently_overdue():
    todo = FakeTodo(
        due_date=date(2026, 11, 8),
        done_at=utc("2026-11-09T06:01:00Z"),
    )

    assert is_overdue(todo, NOW) is False
    assert completed_in_due_week(todo) is False


def test_no_todos_due_returns_none():
    assert weekly_completion([], WEEK) is None


def test_exact_90_percent_meets_target():
    todos = [
        FakeTodo(
            due_date=date(2026, 11, 6),
            done_at=utc("2026-11-06T15:00:00Z"),
        )
        for _ in range(9)
    ]

    todos.append(
        FakeTodo(due_date=date(2026, 11, 8))
    )

    assert weekly_completion(todos, WEEK) == {
        "due": 10,
        "done": 9,
        "rate_percent": 90,
        "meets_target": True,
    }


def test_below_90_percent_fails():
    todos = [
        FakeTodo(
            due_date=date(2026, 11, 6),
            done_at=utc("2026-11-06T15:00:00Z"),
        )
        for _ in range(8)
    ]

    todos.append(
        FakeTodo(due_date=date(2026, 11, 8))
    )

    result = weekly_completion(todos, WEEK)

    assert result["rate_percent"] == 89
    assert result["meets_target"] is False


def test_round_half_up():
    assert round_half_up(Decimal("12.5")) == 13
    assert round_half_up(Decimal("8.25"), 1) == Decimal("8.3")


def test_other_weeks_excluded():
    todos = [
        FakeTodo(
            due_date=date(2026, 11, 6),
            done_at=utc("2026-11-06T15:00:00Z"),
        ),
        FakeTodo(due_date=date(2026, 11, 11)),
    ]

    assert weekly_completion(todos, WEEK)["due"] == 1


def test_invalid_week_start_rejected():
    with pytest.raises(ValueError):
        weekly_completion([], date(2026, 11, 3))


def test_naive_completion_timestamp_rejected():
    todo = FakeTodo(
        due_date=date(2026, 11, 6),
        done_at=datetime(2026, 11, 6, 15, 0),
    )

    with pytest.raises(ValueError):
        completed_in_due_week(todo)
