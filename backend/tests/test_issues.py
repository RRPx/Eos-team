
from dataclasses import dataclass
from datetime import datetime, timezone

import pytest

from app.rules.issues import (
    issue_order_ids,
    ordered_unsolved_issues,
)


@dataclass
class FakeIssue:
    id: str
    priority: int | None
    created_at: datetime
    solved_at: datetime | None = None


def utc(value: str) -> datetime:
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


def test_priority_descending():
    issues = [
        FakeIssue("i1", 1, utc("2026-10-01T15:00:00Z")),
        FakeIssue("i2", 5, utc("2026-10-02T15:00:00Z")),
        FakeIssue("i3", 3, utc("2026-10-03T15:00:00Z")),
    ]

    assert issue_order_ids(issues) == ["i2", "i3", "i1"]


def test_oldest_first_with_same_priority():
    issues = [
        FakeIssue("new", 5, utc("2026-10-20T15:00:00Z")),
        FakeIssue("old", 5, utc("2026-10-14T15:00:00Z")),
    ]

    assert issue_order_ids(issues) == ["old", "new"]


def test_no_priority_comes_last():
    issues = [
        FakeIssue("none", None, utc("2026-09-01T15:00:00Z")),
        FakeIssue("low", 1, utc("2026-10-01T15:00:00Z")),
    ]

    assert issue_order_ids(issues) == ["low", "none"]


def test_solved_issues_are_excluded():
    issues = [
        FakeIssue(
            "solved",
            5,
            utc("2026-10-01T15:00:00Z"),
            utc("2026-10-02T15:00:00Z"),
        ),
        FakeIssue("open", 2, utc("2026-10-03T15:00:00Z")),
    ]

    assert issue_order_ids(issues) == ["open"]


def test_equal_timestamp_uses_id_tiebreaker():
    created = utc("2026-10-01T15:00:00Z")

    issues = [
        FakeIssue("i20", 3, created),
        FakeIssue("i10", 3, created),
    ]

    assert issue_order_ids(issues) == ["i10", "i20"]


def test_empty_issue_list():
    assert ordered_unsolved_issues([]) == []


def test_invalid_priority_rejected():
    issues = [
        FakeIssue("bad", 6, utc("2026-10-01T15:00:00Z"))
    ]

    with pytest.raises(ValueError):
        issue_order_ids(issues)


def test_naive_timestamp_rejected():
    issues = [
        FakeIssue("bad", 5, datetime(2026, 10, 1))
    ]

    with pytest.raises(ValueError):
        issue_order_ids(issues)
