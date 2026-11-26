
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.rules.clock import scorecard_weeks


BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_DIR = BACKEND_DIR.parent

REPORT_PATH = PROJECT_DIR / "rules_report.json"

TEST_DATABASE_URL = (
    "postgresql+psycopg://assessment:assessment"
    "@localhost:5434/assessment_test"
)

DEFAULT_NOW = "2026-11-11T15:00:00Z"


def verify_safe_database():
    """Refuse to reset anything except our test database."""
    url = make_url(TEST_DATABASE_URL)

    assert url.drivername == "postgresql+psycopg"
    assert url.host == "localhost"
    assert url.port == 5434
    assert url.database == "assessment_test"
    assert url.username == "assessment"


def run_command(args, env, capture=False):
    """Run a command and fail immediately on error."""
    result = subprocess.run(
        [sys.executable, *args],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )

    if not capture:
        if result.stdout:
            print(result.stdout, end="")
        if result.stderr:
            print(result.stderr, end="", file=sys.stderr)

    return result.stdout


def reset_test_database():
    """Remove and recreate only the test database schema."""
    verify_safe_database()

    print("Resetting isolated assessment_test schema...")

    engine = create_engine(TEST_DATABASE_URL)

    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "DROP SCHEMA public CASCADE"
            )
            connection.exec_driver_sql(
                "CREATE SCHEMA public"
            )
    finally:
        engine.dispose()


def verify_snapshot_protection():
    """PostgreSQL must reject updates to historical snapshots."""
    engine = create_engine(TEST_DATABASE_URL)

    try:
        with engine.connect() as connection:
            transaction = connection.begin()

            try:
                connection.exec_driver_sql(
                    """
                    UPDATE meeting_snapshots
                    SET summary = summary
                    WHERE meeting_id = 'mt1'
                    """
                )
            except DBAPIError as exc:
                transaction.rollback()

                assert (
                    "Meeting snapshots cannot be modified or deleted"
                    in str(exc)
                ), f"Unexpected database error: {exc}"
    finally:
        engine.dispose()


def generate_report(env, clock):
    """Execute the real report CLI with a supplied clock."""
    report_env = env.copy()
    report_env["APP_NOW"] = clock

    output = run_command(
        ["-m", "app.scripts.rules_report"],
        report_env,
        capture=True,
    )

    # Fails if the CLI prints anything other than JSON.
    report = json.loads(output)

    return report, output


def validate_report(report, clock):
    """Check the README schema and required invariants."""
    assert set(report) == {"now", "teams"}
    assert report["now"] == clock

    expected_measurables = {
        "team_lead": {"m1", "m2", "m3", "m4", "m5"},
        "team_sales": {"m6"},
        "team_ops": {"m7"},
    }

    assert set(report["teams"]) == set(
        expected_measurables
    )

    now = datetime.fromisoformat(
        clock.replace("Z", "+00:00")
    )

    weeks = [
        week.isoformat()
        for week in scorecard_weeks(now)
    ]

    required_team_fields = {
        "measurable_status",
        "todo_completion",
        "overdue_todos",
        "rocks",
        "issue_order",
        "meetings",
    }

    valid_statuses = {
        "on_track",
        "off_track",
        "pending",
    }

    for team_id, team in report["teams"].items():
        assert set(team) == required_team_fields

        assert set(team["measurable_status"]) == (
            expected_measurables[team_id]
        )

        for statuses in team["measurable_status"].values():
            assert list(statuses) == weeks
            assert set(statuses.values()) <= valid_statuses

        assert list(team["todo_completion"]) == weeks

        for completion in team["todo_completion"].values():
            if completion is None:
                continue

            assert set(completion) == {
                "due",
                "done",
                "rate_percent",
                "meets_target",
            }

            assert completion["due"] > 0
            assert 0 <= completion["done"] <= completion["due"]

            assert completion["meets_target"] == (
                completion["done"] * 10
                >= completion["due"] * 9
            )

        assert team["overdue_todos"] == sorted(
            team["overdue_todos"]
        )

        for rock in team["rocks"].values():
            assert set(rock) == {
                "status",
                "progress_percent",
            }
            assert rock["status"] in {
                "on_track",
                "off_track",
                "complete",
            }
            assert 0 <= rock["progress_percent"] <= 100

        for summary in team["meetings"].values():
            assert set(summary) == {
                "scorecard_week",
                "measurable_status",
                "issues_solved",
                "todos_created",
                "attendee_ids",
                "rating",
            }

            for field in (
                "issues_solved",
                "todos_created",
                "attendee_ids",
            ):
                assert summary[field] == sorted(
                    summary[field]
                )

            assert summary["rating"] is None or (
                1 <= summary["rating"] <= 10
            )


def main():
    verify_safe_database()

    env = os.environ.copy()

    env["DATABASE_URL"] = TEST_DATABASE_URL
    env["APP_NOW"] = DEFAULT_NOW

    # 1. Fresh isolated database.
    reset_test_database()

    # 2. Migrations.
    print("\nApplying migrations...")
    run_command(
        ["-m", "alembic", "upgrade", "head"],
        env,
    )

    # 3. Seed original data.
    print("\nLoading original seed data...")
    run_command(
        ["-m", "app.scripts.seed_db"],
        env,
    )

    # 4. Backfill historical meetings.
    print("\nCreating historical snapshots...")
    run_command(
        ["-m", "app.scripts.backfill_meeting_snapshots"],
        env,
    )

    # 5. Verify snapshot immutability.
    print("\nVerifying snapshot protection...")
    verify_snapshot_protection()

    # 6. Default report.
    print("\nGenerating baseline Rules Report...")
    baseline, baseline_json = generate_report(
        env, DEFAULT_NOW
    )

    validate_report(baseline, DEFAULT_NOW)

    lead = baseline["teams"]["team_lead"]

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

    assert lead["issue_order"] == [
        "i2", "i1", "i5", "i3", "i4"
    ]

    assert set(lead["meetings"]) == {"mt1", "mt2"}
    assert lead["meetings"]["mt1"]["rating"] == 8.0
    assert lead["meetings"]["mt2"]["rating"] == 8.3

    # 7. Alternative clocks.
    for clock in (
        "2026-11-12T15:00:00Z",
        "2026-11-18T15:00:00Z",
    ):
        print(f"\nTesting APP_NOW={clock}")

        alternative, _ = generate_report(env, clock)
        validate_report(alternative, clock)

        alt_lead = alternative["teams"]["team_lead"]

        assert alt_lead["rocks"]["r1"]["status"] == (
            "off_track"
        )

        assert alt_lead["meetings"] == lead["meetings"]

        if clock == "2026-11-12T15:00:00Z":
            assert alt_lead["overdue_todos"] == [
                "t12", "t30", "t31"
            ]

        if clock == "2026-11-18T15:00:00Z":
            statuses = alt_lead["measurable_status"]["m1"]

            assert statuses["2026-11-09"] == "off_track"
            assert statuses["2026-11-16"] == "pending"

    # 8. Check that all existing automated tests pass.
    print("\nRunning the complete Pytest suite...")
    run_command(
        ["-m", "pytest", "tests", "-q"],
        env,
    )

    # 9. Save only verified output.
    REPORT_PATH.write_text(
        baseline_json,
        encoding="utf-8",
    )

    print("\nAll Rules Report checks passed!")
    print(f"Generated: {REPORT_PATH}")


if __name__ == "__main__":
    main()
