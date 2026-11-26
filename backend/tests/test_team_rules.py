
from datetime import date, datetime, timezone

import pytest

from app.db.session import SessionLocal
from app.services.team_rules import calculate_team_rules


def utc(value: str) -> datetime:
    return datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )


@pytest.fixture
def db():
    """Read-only session against the seeded test database."""
    with SessionLocal() as session:
        yield session


def test_default_clock_all_three_teams(db):
    now = utc("2026-11-11T15:00:00Z")

    expected_measurables = {
        "team_lead": {"m1", "m2", "m3", "m4", "m5"},
        "team_sales": {"m6"},
        "team_ops": {"m7"},
    }

    for team_id, expected_ids in expected_measurables.items():
        result = calculate_team_rules(db, team_id, now)

        assert set(result["measurable_status"]) == (
            expected_ids
        )

        assert len(result["todo_completion"]) == 13

        for statuses in result["measurable_status"].values():
            assert len(statuses) == 13
            assert "2026-08-17" in statuses
            assert "2026-11-09" in statuses


def test_rock_status_changes_with_clock(db):
    before = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-11T15:00:00Z"),
    )

    after = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-12T15:00:00Z"),
    )

    assert before["rocks"]["r1"] == {
        "status": "on_track",
        "progress_percent": 33,
    }

    assert after["rocks"]["r1"] == {
        "status": "off_track",
        "progress_percent": 33,
    }


def test_overdue_changes_with_clock(db):
    before = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-11T15:00:00Z"),
    )

    after = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-12T15:00:00Z"),
    )

    assert before["overdue_todos"] == ["t12", "t31"]

    assert after["overdue_todos"] == [
        "t12", "t30", "t31"
    ]


def test_scorecard_window_moves_with_clock(db):
    result = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-18T15:00:00Z"),
    )

    statuses = result["measurable_status"]["m1"]

    weeks = list(statuses)

    assert len(weeks) == 13
    assert weeks[0] == "2026-08-24"
    assert weeks[-1] == "2026-11-16"

    # Nov 9 is now a closed week, without an m1 score.
    assert statuses["2026-11-09"] == "off_track"

    # Nov 16 is the current week, without an m1 score.
    assert statuses["2026-11-16"] == "pending"


def test_chicago_midnight_changes_overdue(db):
    # Before Monday midnight in Chicago.
    before = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-09T05:59:00Z"),
    )

    # After Monday midnight in Chicago.
    after = calculate_team_rules(
        db,
        "team_lead",
        utc("2026-11-09T06:01:00Z"),
    )

    assert "t31" not in before["overdue_todos"]
    assert "t31" not in after["overdue_todos"]

    # t31 is due Nov 10, so it must not yet be overdue.
    assert "t12" in before["overdue_todos"]
    assert "t12" in after["overdue_todos"]


def test_unknown_team_rejected(db):
    with pytest.raises(ValueError, match="Unknown team"):
        calculate_team_rules(
            db,
            "team_nonexistent",
            utc("2026-11-11T15:00:00Z"),
        )
