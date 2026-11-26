
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest

from app.rules.measurables import (
    measurable_status,
    meets_goal,
)


NOW = datetime(
    2026, 11, 11, 15, 0,
    tzinfo=timezone.utc,
)

CURRENT = date(2026, 11, 9)
CLOSED = date(2026, 11, 2)


@pytest.mark.parametrize(
    "score,goal,expected",
    [
        (
            Decimal("10"),
            {"type": "at_least", "value": 10},
            True,
        ),
        (
            Decimal("9"),
            {"type": "at_least", "value": 10},
            False,
        ),
        (
            Decimal("3.0"),
            {"type": "at_most", "value": 3.0},
            True,
        ),
        (
            Decimal("3.1"),
            {"type": "at_most", "value": 3.0},
            False,
        ),
        (
            Decimal("2"),
            {"type": "between", "min": 2, "max": 4},
            True,
        ),
        (
            Decimal("4"),
            {"type": "between", "min": 2, "max": 4},
            True,
        ),
        (
            Decimal("4.1"),
            {"type": "between", "min": 2, "max": 4},
            False,
        ),
        (
            Decimal("1"),
            {"type": "exactly", "value": 1},
            True,
        ),
        (
            Decimal("1.01"),
            {"type": "exactly", "value": 1},
            False,
        ),
    ],
)
def test_goal_boundaries(score, goal, expected):
    assert meets_goal(score, goal) is expected


def test_closed_week_missing_score_is_off_track():
    assert measurable_status(
        score=None,
        goal={"type": "at_least", "value": 10},
        week_start=CLOSED,
        now=NOW,
    ) == "off_track"


def test_current_week_missing_score_is_pending():
    assert measurable_status(
        score=None,
        goal={"type": "at_least", "value": 10},
        week_start=CURRENT,
        now=NOW,
    ) == "pending"


def test_current_week_with_score_is_evaluated():
    assert measurable_status(
        score=Decimal("12"),
        goal={"type": "at_least", "value": 10},
        week_start=CURRENT,
        now=NOW,
    ) == "on_track"


def test_seeded_m1_november_2():
    assert measurable_status(
        score=Decimal("8"),
        goal={"type": "at_least", "value": 10},
        week_start=CLOSED,
        now=NOW,
    ) == "off_track"


def test_seeded_m2_at_boundary():
    assert measurable_status(
        score=Decimal("3.0"),
        goal={"type": "at_most", "value": 3.0},
        week_start=CLOSED,
        now=NOW,
    ) == "on_track"


def test_future_week_rejected():
    with pytest.raises(ValueError):
        measurable_status(
            score=None,
            goal={"type": "at_least", "value": 10},
            week_start=date(2026, 11, 16),
            now=NOW,
        )


def test_unsupported_goal_rejected():
    with pytest.raises(ValueError):
        meets_goal(
            Decimal("10"),
            {"type": "unknown", "value": 10},
        )
