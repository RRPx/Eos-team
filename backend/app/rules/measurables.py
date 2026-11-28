
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from app.rules.clock import current_week_start


MeasurableStatus = Literal[
    "on_track",
    "off_track",
    "pending",
]


def meets_goal(
    score: Decimal,
    goal: dict[str, Any],
) -> bool:
    """Evaluate a score against its seeded goal."""

    goal_type = goal["type"]

    if goal_type == "at_least":
        return score >= Decimal(str(goal["value"]))

    if goal_type == "at_most":
        return score <= Decimal(str(goal["value"]))

    if goal_type == "between":
        minimum = Decimal(str(goal["min"]))
        maximum = Decimal(str(goal["max"]))

        return minimum <= score <= maximum

    if goal_type == "exactly":
        return score == Decimal(str(goal["value"]))

    raise ValueError(f"Unsupported goal type: {goal_type}")


def measurable_status(
    score: Decimal | None,
    goal: dict[str, Any],
    week_start: date,
    now,
) -> MeasurableStatus:
    """Calculate the status of a Measurable for a week."""

    current_week = current_week_start(now)

    if week_start.weekday() != 0:
        raise ValueError("week_start must be a Monday")

    if week_start > current_week:
        raise ValueError("Cannot evaluate a future week")

    if score is None:
        if week_start == current_week:
            return "pending"

        return "off_track"

    if meets_goal(Decimal(str(score)), goal):
        return "on_track"

    return "off_track"
