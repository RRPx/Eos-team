
import json
from datetime import datetime, timezone

from app.db.session import SessionLocal
from app.services.rules_report import generate_rules_report


DEFAULT_NOW = datetime(
    2026, 11, 11, 15, 0,
    tzinfo=timezone.utc,
)


def build_report(now=DEFAULT_NOW):
    with SessionLocal() as db:
        return generate_rules_report(db, now)


def test_report_top_level_structure():
    report = build_report()

    assert set(report) == {"now", "teams"}
    assert report["now"] == "2026-11-11T15:00:00Z"

    assert set(report["teams"]) == {
        "team_lead",
        "team_sales",
        "team_ops",
    }


def test_every_team_has_required_fields():
    report = build_report()

    expected_fields = {
        "measurable_status",
        "todo_completion",
        "overdue_todos",
        "rocks",
        "issue_order",
        "meetings",
    }

    for team in report["teams"].values():
        assert set(team) == expected_fields


def test_all_13_weeks_present():
    report = build_report()

    expected_measurables = {
        "team_lead": {"m1", "m2", "m3", "m4", "m5"},
        "team_sales": {"m6"},
        "team_ops": {"m7"},
    }

    for team_id, team in report["teams"].items():
        assert set(team["measurable_status"]) == (
            expected_measurables[team_id]
        )

        completion = team["todo_completion"]
        weeks = list(completion)

        assert len(weeks) == 13
        assert weeks[0] == "2026-08-17"
        assert weeks[-1] == "2026-11-09"

        for statuses in team["measurable_status"].values():
            assert list(statuses) == weeks


def test_default_leadership_values():
    report = build_report()
    lead = report["teams"]["team_lead"]

    assert lead["todo_completion"]["2026-11-02"] == {
        "due": 10,
        "done": 9,
        "rate_percent": 90,
        "meets_target": True,
    }

    assert lead["overdue_todos"] == ["t12", "t31"]

    assert lead["rocks"]["r1"] == {
        "status": "on_track",
        "progress_percent": 33,
    }

    assert lead["rocks"]["r2"] == {
        "status": "off_track",
        "progress_percent": 13,
    }

    assert lead["issue_order"] == [
        "i2", "i1", "i5", "i3", "i4"
    ]


def test_ended_meeting_summaries():
    report = build_report()

    meetings = report["teams"]["team_lead"]["meetings"]

    assert set(meetings) == {"mt1", "mt2"}

    assert meetings["mt1"]["scorecard_week"] == (
        "2026-10-19"
    )
    assert meetings["mt1"]["issues_solved"] == ["i7"]
    assert meetings["mt1"]["todos_created"] == ["t20"]
    assert meetings["mt1"]["rating"] == 8.0

    assert meetings["mt2"]["scorecard_week"] == (
        "2026-10-26"
    )
    assert meetings["mt2"]["issues_solved"] == ["i6"]
    assert meetings["mt2"]["todos_created"] == ["t30"]
    assert meetings["mt2"]["rating"] == 8.3

    assert report["teams"]["team_sales"]["meetings"] == {}
    assert report["teams"]["team_ops"]["meetings"] == {}


def test_report_changes_with_app_now():
    before = build_report(DEFAULT_NOW)

    after = build_report(
        datetime(
            2026, 11, 12, 15, 0,
            tzinfo=timezone.utc,
        )
    )

    lead_before = before["teams"]["team_lead"]
    lead_after = after["teams"]["team_lead"]

    assert lead_before["rocks"]["r1"]["status"] == (
        "on_track"
    )

    assert lead_after["rocks"]["r1"]["status"] == (
        "off_track"
    )

    assert lead_after["overdue_todos"] == [
        "t12", "t30", "t31"
    ]

    # Previously ended meetings remain unchanged.
    assert lead_before["meetings"] == lead_after["meetings"]


def test_report_is_json_serializable():
    report = build_report()

    encoded = json.dumps(
        report,
        allow_nan=False,
    )

    decoded = json.loads(encoded)

    assert decoded == report


def test_null_completion_and_string_sorting():
    report = build_report()

    for team in report["teams"].values():
        assert any(
            value is None
            for value in team["todo_completion"].values()
        )

        assert team["overdue_todos"] == sorted(
            team["overdue_todos"]
        )

        for meeting in team["meetings"].values():
            for field in (
                "issues_solved",
                "todos_created",
                "attendee_ids",
            ):
                assert meeting[field] == sorted(
                    meeting[field]
                )
