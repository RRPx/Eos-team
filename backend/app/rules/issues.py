
from datetime import datetime, timezone
from typing import Iterable, Protocol, TypeVar


class IssueLike(Protocol):
    id: str
    priority: int | None
    created_at: datetime
    solved_at: datetime | None


T = TypeVar("T", bound=IssueLike)


def issue_sort_key(issue: IssueLike):
    """Sort high priority first, then oldest first."""

    if issue.priority is not None:
        if not 1 <= issue.priority <= 5:
            raise ValueError("Priority must be between 1 and 5")

    if (
        issue.created_at.tzinfo is None
        or issue.created_at.utcoffset() is None
    ):
        raise ValueError("Issue created_at must be timezone-aware")

    priority_key = (
        -issue.priority
        if issue.priority is not None
        else 0
    )

    return (
        priority_key,
        issue.created_at.astimezone(timezone.utc),
        issue.id,
    )


def ordered_unsolved_issues(
    issues: Iterable[T],
) -> list[T]:
    """Return only unsolved Issues in business-rule order."""

    unsolved = [
        issue
        for issue in issues
        if issue.solved_at is None
    ]

    return sorted(unsolved, key=issue_sort_key)


def issue_order_ids(
    issues: Iterable[IssueLike],
) -> list[str]:
    """Return ordered IDs for the Rules Report."""

    return [
        issue.id
        for issue in ordered_unsolved_issues(issues)
    ]
