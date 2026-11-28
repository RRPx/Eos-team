
"""
Server-authoritative Level 10 Meeting timer.

The assessment's APP_NOW is a fixed business clock.
Live meeting timers use a separate advancing UTC clock.

Timer timestamps must be persisted by the Meeting
backend so refreshes and reconnects recover elapsed time.
"""

from datetime import datetime, timezone
from math import floor


SECTION_DURATIONS = {
    "scorecard": 5 * 60,
    "ids": 60 * 60,
    "conclude": 10 * 60,
}


def live_now() -> datetime:
    """Return the actual current UTC instant."""
    return datetime.now(timezone.utc)


def require_aware(value: datetime) -> datetime:
    """Normalize a timezone-aware timestamp to UTC."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(
            "Meeting timer timestamps must be timezone-aware"
        )

    return value.astimezone(timezone.utc)


def section_timer(
    *,
    section: str,
    started_at: datetime,
    now: datetime | None = None,
) -> dict:
    """
    Calculate the timer from a persisted section start.

    Remaining seconds may be negative: sections continue
    running when they exceed their planned duration.
    """

    if section not in SECTION_DURATIONS:
        raise ValueError(
            f"Unknown meeting section: {section}"
        )

    start = require_aware(started_at)
    current = require_aware(
        now if now is not None else live_now()
    )

    duration = SECTION_DURATIONS[section]

    elapsed = max(
        0,
        floor((current - start).total_seconds()),
    )

    remaining = duration - elapsed

    return {
        "section_duration_seconds": duration,
        "section_elapsed_seconds": elapsed,
        "section_remaining_seconds": remaining,
        "is_overtime": remaining < 0,
        "server_now": current,
    }
