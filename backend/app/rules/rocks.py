
from datetime import date, datetime
from decimal import Decimal
from typing import Iterable, Protocol

from app.rules.clock import company_today
from app.rules.rounding import round_half_up


class RockLike(Protocol):
    status: str


class MilestoneLike(Protocol):
    due_date: date
    done: bool


def rock_status(
    rock: RockLike,
    milestones: Iterable[MilestoneLike],
    now: datetime,
) -> str:
    """Calculate Rock status using seeded status and milestones."""

    milestones = list(milestones)
    today = company_today(now)

    if rock.status == "complete":
        return "complete"

    if rock.status == "off_track":
        return "off_track"

    if rock.status != "on_track":
        raise ValueError(f"Invalid Rock status: {rock.status}")

    has_overdue_milestone = any(
        not milestone.done
        and milestone.due_date < today
        for milestone in milestones
    )

    if has_overdue_milestone:
        return "off_track"

    return "on_track"


def rock_progress(
    rock: RockLike,
    milestones: Iterable[MilestoneLike],
) -> int:
    """Calculate completed Milestones as a whole percentage."""

    milestones = list(milestones)
    total = len(milestones)

    if total == 0:
        return 100 if rock.status == "complete" else 0

    completed = sum(
        1 for milestone in milestones if milestone.done
    )

    exact_percentage = (
        Decimal(completed) * Decimal(100) / Decimal(total)
    )

    return int(round_half_up(exact_percentage))


def rock_summary(
    rock: RockLike,
    milestones: Iterable[MilestoneLike],
    now: datetime,
) -> dict:
    """Shared structure for API responses and Rules Report."""

    milestones = list(milestones)

    return {
        "status": rock_status(rock, milestones, now),
        "progress_percent": rock_progress(rock, milestones),
    }
