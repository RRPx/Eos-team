
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import (
    and_,
    create_engine,
    delete,
    or_,
    select,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models import Issue, Score, Todo
from app.rules.clock import app_now
from app.services.rules_report import generate_rules_report


# ============================================================
# Configuration
# ============================================================

TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

TEAM_ID = "team_lead"
MEASURABLE_ID = "m1"
WEEK = date(2026, 11, 9)

MAKE_ISSUE_URL = (
    "/api/teams/team_lead"
    "/measurables/m1/scores/2026-11-09"
    "/make-issue"
)

SCORE_URL = (
    "/api/teams/team_lead"
    "/measurables/m1/scores/2026-11-09"
)

ISSUES_URL = "/api/teams/team_lead/issues"

CLIENT_COUNT = 8


# ============================================================
# Shared helpers
# ============================================================

def login(client, user_id="u2"):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )

    assert response.status_code == 200, response.text

    csrf_response = client.get("/api/auth/csrf")

    assert csrf_response.status_code == 200, csrf_response.text

    return {
        "X-CSRF-Token": csrf_response.json()["csrf_token"]
    }


def get_report(SessionFactory):
    with SessionFactory() as db:
        return generate_rules_report(
            db,
            app_now(),
        )


def find_linked_issues(SessionFactory):
    with SessionFactory() as db:
        return db.scalars(
            select(Issue).where(
                Issue.source_measurable_id == MEASURABLE_ID,
                Issue.source_week_start == WEEK,
            )
        ).all()


def create_manual_issue(client, headers, title):
    response = client.post(
        ISSUES_URL,
        json={
            "title": title,
            "priority": 5,
        },
        headers=headers,
    )

    assert response.status_code == 201, response.text

    return response.json()["id"]


# ============================================================
# Isolated test environment
# ============================================================

@pytest.fixture
def environment():
    """
    Uses assessment_test only.

    Each request receives an independent Session.
    Temporary records are removed after the test.

    This fixture is for real-commit integration tests.
    It must not run concurrently with database-reset
    scripts or another process using this same test cell.
    """

    url = make_url(TEST_DATABASE_URL)

    assert url.database == "assessment_test", "Refusing non-test database"
    assert (url.host, url.port) in {
        ("localhost", 5434),
        ("127.0.0.1", 5434),
        ("db_test", 5432),
    }, "Refusing unexpected PostgreSQL host/port"

    engine = create_engine(
        TEST_DATABASE_URL,
        connect_args={"connect_timeout": 5},
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=5,
    )

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    marker = f"Stress integrity {uuid4().hex}"

    # Verify the expected assessment clock.
    assert app_now().isoformat().startswith(
        "2026-11-11T15:00:00"
    ), (
        "Set APP_NOW=2026-11-11T15:00:00Z "
        "before running these tests."
    )

    # Verify the seed is clean before modifying it.
    with SessionFactory() as db:
        existing_score = db.get(
            Score,
            (MEASURABLE_ID, WEEK),
        )

        existing_issue = db.scalar(
            select(Issue.id).where(
                Issue.source_measurable_id == MEASURABLE_ID,
                Issue.source_week_start == WEEK,
            )
        )

        assert existing_score is None, (
            "Expected m1 Nov 9 Score to be absent. "
            "Restore assessment_test to its original seed."
        )

        assert existing_issue is None, (
            "Unexpected linked Issue for m1 Nov 9. "
            "Restore the isolated test database."
        )

    # Prepare one off-track Score.
    with SessionFactory.begin() as db:
        db.add(
            Score(
                measurable_id=MEASURABLE_ID,
                week_start=WEEK,
                value=0,
            )
        )

    def override_get_db():
        with SessionFactory() as db:
            yield db

    previous_overrides = dict(
        app.dependency_overrides
    )

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield {
            "factory": SessionFactory,
            "marker": marker,
        }

    finally:
        # Restore any dependency overrides that existed
        # before this fixture was installed.
        app.dependency_overrides.clear()
        app.dependency_overrides.update(
            previous_overrides
        )

        try:
            with SessionFactory.begin() as db:
                # Gather only Issues created for
                # this test's source cell or marker.
                issue_ids = list(
                    db.scalars(
                        select(Issue.id).where(
                            or_(
                                and_(
                                    Issue.source_measurable_id
                                    == MEASURABLE_ID,
                                    Issue.source_week_start
                                    == WEEK,
                                ),
                                Issue.title == marker,
                            )
                        )
                    )
                )

                if issue_ids:
                    db.execute(
                        delete(Todo).where(
                            Todo.source_issue_id.in_(
                                issue_ids
                            )
                        )
                    )

                    db.execute(
                        delete(Issue).where(
                            Issue.id.in_(issue_ids)
                        )
                    )

                db.execute(
                    delete(Score).where(
                        Score.measurable_id
                        == MEASURABLE_ID,
                        Score.week_start == WEEK,
                    )
                )

        finally:
            engine.dispose()


# ============================================================
# Test 1: Eight simultaneous Make it an Issue requests
# ============================================================

def test_eight_simultaneous_make_issue_requests(environment):
    SessionFactory = environment["factory"]

    barrier = Barrier(CLIENT_COUNT)

    def worker(index):
        # Every worker has its own TestClient,
        # cookie session and database Session.
        with TestClient(app) as client:
            user_id = "u2" if index % 2 == 0 else "u3"

            headers = login(client, user_id)

            barrier.wait(timeout=15)

            response = client.post(
                MAKE_ISSUE_URL,
                headers=headers,
            )

            return response.status_code, response.json()

    with ThreadPoolExecutor(
        max_workers=CLIENT_COUNT
    ) as executor:
        futures = [
            executor.submit(worker, index)
            for index in range(CLIENT_COUNT)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    statuses = sorted(
        result[0] for result in results
    )

    assert statuses == (
        [200] * (CLIENT_COUNT - 1) + [201]
    ), results

    issue_ids = {
        result[1]["id"]
        for result in results
    }

    assert len(issue_ids) == 1

    issues = find_linked_issues(SessionFactory)

    assert len(issues) == 1
    assert issues[0].id in issue_ids
    assert issues[0].solved_at is None


# ============================================================
# Test 2: Eight simultaneous Issue-solving requests
# ============================================================

def test_eight_simultaneous_solves(environment):
    SessionFactory = environment["factory"]
    marker = environment["marker"]

    with TestClient(app) as client:
        headers = login(client)
        issue_id = create_manual_issue(
            client,
            headers,
            marker,
        )

    barrier = Barrier(CLIENT_COUNT)

    def worker(index):
        with TestClient(app) as client:
            user_id = "u2" if index % 2 == 0 else "u3"

            headers = login(client, user_id)

            barrier.wait(timeout=15)

            note = f"Resolution from client {index}"

            response = client.post(
                f"{ISSUES_URL}/{issue_id}/solve",
                json={"note": note},
                headers=headers,
            )

            return response.status_code, response.json()

    with ThreadPoolExecutor(
        max_workers=CLIENT_COUNT
    ) as executor:
        futures = [
            executor.submit(worker, index)
            for index in range(CLIENT_COUNT)
        ]

        results = [
            future.result(timeout=30)
            for future in futures
        ]

    statuses = sorted(
        result[0] for result in results
    )

    assert statuses == (
        [200] + [409] * (CLIENT_COUNT - 1)
    ), results

    winners = [
        body
        for code, body in results
        if code == 200
    ]

    assert len(winners) == 1

    with SessionFactory() as db:
        saved = db.get(Issue, issue_id)

        assert saved.solved_at is not None
        assert saved.resolution_note == (
            winners[0]["resolution_note"]
        )


# ============================================================
# Test 3: Rules Report updates after mutations
# ============================================================

def test_rules_report_tracks_mutations_and_keeps_history(
    environment,
):
    SessionFactory = environment["factory"]
    marker = environment["marker"]

    baseline = get_report(SessionFactory)

    leadership_before = baseline["teams"][TEAM_ID]

    # The test setup created a score of zero.
    assert (
        leadership_before["measurable_status"]
        [MEASURABLE_ID][WEEK.isoformat()]
        == "off_track"
    )

    # Historical meeting data must remain unchanged.
    historical_before = leadership_before["meetings"].copy()

    # Last closed week's completion calculation.
    completion_before = leadership_before[
        "todo_completion"
    ].copy()

    with TestClient(app) as client:
        headers = login(client)

        # ------------------------------------------------
        # A. Update Score to on-track
        # ------------------------------------------------
        updated_score = client.put(
            SCORE_URL,
            json={"value": "11"},
            headers=headers,
        )

        assert updated_score.status_code == 200, (
            updated_score.text
        )
        assert updated_score.json()["status"] == "on_track"

        report = get_report(SessionFactory)

        assert (
            report["teams"][TEAM_ID]
            ["measurable_status"]
            [MEASURABLE_ID][WEEK.isoformat()]
            == "on_track"
        )

        # ------------------------------------------------
        # B. Restore off-track Score
        # ------------------------------------------------
        restored_score = client.put(
            SCORE_URL,
            json={"value": "0"},
            headers=headers,
        )

        assert restored_score.status_code == 200

        # ------------------------------------------------
        # C. Create Issue with priority 5
        # ------------------------------------------------
        issue_id = create_manual_issue(
            client,
            headers,
            marker,
        )

        report = get_report(SessionFactory)

        issue_order = (
            report["teams"][TEAM_ID]["issue_order"]
        )

        assert issue_id in issue_order

        # ------------------------------------------------
        # D. Create linked To-Do
        # ------------------------------------------------
        created_todo = client.post(
            f"{ISSUES_URL}/{issue_id}/todos",
            json={
                "title": "Stress test follow-up",
                "owner_id": "u2",
            },
            headers=headers,
        )

        assert created_todo.status_code == 201, (
            created_todo.text
        )

        todo_id = created_todo.json()["id"]

        assert created_todo.json()["due_date"] == (
            "2026-11-18"
        )

        # ------------------------------------------------
        # E. Complete and undo To-Do
        # ------------------------------------------------
        completed = client.patch(
            "/api/teams/team_lead"
            f"/todos/{todo_id}/completion",
            json={"done": True},
            headers=headers,
        )

        assert completed.status_code == 200
        assert completed.json()["done_at"] is not None

        undone = client.patch(
            "/api/teams/team_lead"
            f"/todos/{todo_id}/completion",
            json={"done": False},
            headers=headers,
        )

        assert undone.status_code == 200
        assert undone.json()["done_at"] is None

        # This new To-Do is due next week,
        # so it must not be overdue today.
        report = get_report(SessionFactory)

        assert todo_id not in (
            report["teams"][TEAM_ID]["overdue_todos"]
        )

        # ------------------------------------------------
        # F. Solve Issue and verify Issue order
        # ------------------------------------------------
        solved = client.post(
            f"{ISSUES_URL}/{issue_id}/solve",
            json={
                "note": "Regression test completed"
            },
            headers=headers,
        )

        assert solved.status_code == 200

    final_report = get_report(SessionFactory)

    leadership_after = final_report["teams"][TEAM_ID]

    assert issue_id not in (
        leadership_after["issue_order"]
    )

    # It was completed and undone, so the
    # database must store no completion timestamp.
    with SessionFactory() as db:
        saved_todo = db.get(Todo, todo_id)

        assert saved_todo is not None
        assert saved_todo.done_at is None

    # New mutations must not rewrite ended meetings.
    assert (
        leadership_after["meetings"]
        == historical_before
    )

    # A new To-Do due Nov 18 must not change
    # completion rates for earlier weeks.
    for week, value in completion_before.items():
        assert (
            leadership_after["todo_completion"][week]
            == value
        )


# ============================================================
# Test 4: Existing seeded Issue remains unchanged
# ============================================================

def test_existing_seed_issue_is_unchanged(environment):
    SessionFactory = environment["factory"]

    with SessionFactory() as db:
        seeded = db.get(Issue, "i5")

        assert seeded is not None
        assert seeded.team_id == "team_lead"
        assert seeded.source_measurable_id == "m1"
        assert seeded.source_week_start == date(
            2026, 11, 2
        )
        assert seeded.solved_at is None
