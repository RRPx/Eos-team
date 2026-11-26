
from datetime import date, datetime, timezone
from app.core.config import settings

from app.rules.clock import (
    app_now,
    company_now,
    current_week_start,
    last_closed_week_start,
    scorecard_weeks,
)


def test_app_now_uses_configured_clock():
    expected = settings.app_now.astimezone(timezone.utc)

    assert app_now() == expected
    assert app_now().tzinfo == timezone.utc


def test_default_current_week():
    now = app_now()

    assert current_week_start(now) == date(2026, 11, 9)
    assert last_closed_week_start(now) == date(2026, 11, 2)


def test_scorecard_has_exactly_13_weeks():
    weeks = scorecard_weeks(app_now())

    assert len(weeks) == 13
    assert weeks[0] == date(2026, 8, 17)
    assert weeks[-1] == date(2026, 11, 9)

    assert len(set(weeks)) == 13
    assert all(day.weekday() == 0 for day in weeks)


def test_chicago_week_boundary():
    before = datetime.fromisoformat(
        "2026-11-09T05:59:00+00:00"
    )
    after = datetime.fromisoformat(
        "2026-11-09T06:01:00+00:00"
    )

    assert current_week_start(before) == date(2026, 11, 2)
    assert current_week_start(after) == date(2026, 11, 9)



def test_daylight_saving_time():
    before = datetime.fromisoformat(
        "2026-11-01T06:59:00+00:00"
    )

    after = datetime.fromisoformat(
        "2026-11-01T07:01:00+00:00"
    )

    before_chicago = company_now(before)
    after_chicago = company_now(after)

    assert before_chicago.utcoffset().total_seconds() == -5 * 3600
    assert after_chicago.utcoffset().total_seconds() == -6 * 3600

    assert before_chicago.hour == 1
    assert before_chicago.minute == 59

    assert after_chicago.hour == 1
    assert after_chicago.minute == 1

