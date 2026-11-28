
import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import (
    create_engine,
    delete,
    select,
)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models import Issue
from app.rules.clock import app_now


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

TEAM_ID = "team_lead"


# ============================================================
# Fixture: independent database sessions
# ============================================================

@pytest.fixture
def environment():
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
    )

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    issue_id = f"issue_test_{uuid4().hex}"

    # Set up only our temporary test Issue.
    with SessionFactory.begin() as db:
        issue = Issue(
            id=issue_id,
            team_id=TEAM_ID,
            title="Atomic solve concurrency test",
            owner_id="u2",
            priority=3,
            created_at=app_now(),
            solved_at=None,
            resolution_note=None,
            source_measurable_id=None,
            source_week_start=None,
        )

        db.add(issue)

    def override_get_db():
        with SessionFactory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield SessionFactory, issue_id
    finally:
        # Do not delete any original seeded records.
        app.dependency_overrides.clear()

        with SessionFactory.begin() as db:
            db.execute(
                delete(Issue).where(
                    Issue.id == issue_id
                )
            )

        engine.dispose()


# ============================================================
# Helpers
# ============================================================

def authenticate(client, user_id):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )

    assert response.status_code == 200, response.text

    csrf_response = client.get("/api/auth/csrf")

    assert csrf_response.status_code == 200

    return {
        "X-CSRF-Token": (
            csrf_response.json()["csrf_token"]
        ),
    }


def solve_url(issue_id):
    return (
        f"/api/teams/{TEAM_ID}"
        f"/issues/{issue_id}/solve"
    )


def stored_resolution(SessionFactory, issue_id):
    with SessionFactory() as db:
        return db.execute(
            select(
                Issue.solved_at,
                Issue.resolution_note,
            ).where(
                Issue.id == issue_id
            )
        ).one()


# ============================================================
# Test 1: Normal solve
# ============================================================

def test_first_solve_succeeds(environment):
    SessionFactory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client, "u2")

        response = client.post(
            solve_url(issue_id),
            json={"note": "Resolved by Blake"},
            headers=headers,
        )

    assert response.status_code == 200, response.text

    body = response.json()

    assert body["id"] == issue_id
    assert body["resolution_note"] == "Resolved by Blake"
    assert body["solved_at"] is not None

    solved_at, note = stored_resolution(
        SessionFactory,
        issue_id,
    )

    assert solved_at is not None
    assert note == "Resolved by Blake"


# ============================================================
# Test 2: Second solve is rejected
# ============================================================

def test_repeated_solve_preserves_original(environment):
    SessionFactory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client, "u2")

        first = client.post(
            solve_url(issue_id),
            json={"note": "First resolution"},
            headers=headers,
        )

        assert first.status_code == 200

        original_time, original_note = stored_resolution(
            SessionFactory,
            issue_id,
        )

        second = client.post(
            solve_url(issue_id),
            json={"note": "Attempted overwrite"},
            headers=headers,
        )

    assert second.status_code == 409

    saved_time, saved_note = stored_resolution(
        SessionFactory,
        issue_id,
    )

    assert saved_time == original_time
    assert saved_note == original_note
    assert saved_note == "First resolution"


# ============================================================
# Test 3: Real simultaneous requests
# ============================================================

def test_simultaneous_solves_allow_only_one_winner(
    environment,
):
    SessionFactory, issue_id = environment

    barrier = Barrier(2)

    def attempt_solve(user_id, note):
        # Each worker creates its own HTTP client
        # and authenticated session.
        with TestClient(app) as client:
            headers = authenticate(client, user_id)

            # Both workers reach this point before
            # either sends the solve request.
            barrier.wait(timeout=10)

            response = client.post(
                solve_url(issue_id),
                json={"note": note},
                headers=headers,
            )

            return response

    with ThreadPoolExecutor(max_workers=2) as executor:
        task_a = executor.submit(
            attempt_solve,
            "u2",
            "Resolution from Blake",
        )

        task_b = executor.submit(
            attempt_solve,
            "u3",
            "Resolution from Casey",
        )

        response_a = task_a.result(timeout=20)
        response_b = task_b.result(timeout=20)

    # Exactly one request is allowed to succeed.
    assert sorted([
        response_a.status_code,
        response_b.status_code,
    ]) == [200, 409], (
        response_a.text,
        response_b.text,
    )

    winning_response = (
        response_a
        if response_a.status_code == 200
        else response_b
    )

    saved_time, saved_note = stored_resolution(
        SessionFactory,
        issue_id,
    )

    assert saved_time is not None
    assert saved_note in {
        "Resolution from Blake",
        "Resolution from Casey",
    }

    # The winning response must match
    # the actual stored resolution.
    assert (
        winning_response.json()["resolution_note"]
        == saved_note
    )


# ============================================================
# Test 4: Cross-team Issue protection
# ============================================================

def test_cross_team_issue_cannot_be_solved(environment):
    SessionFactory, _ = environment

    # i9 is a seeded Operations Issue.
    # u2 belongs to Leadership and Sales.
    with TestClient(app) as client:
        headers = authenticate(client, "u2")

        response = client.post(
            "/api/teams/team_lead/issues/i9/solve",
            json={"note": "Unauthorized"},
            headers=headers,
        )

    assert response.status_code == 404

    # Verify the real Operations Issue was untouched.
    with SessionFactory() as db:
        saved = db.get(Issue, "i9")

        assert saved is not None
        assert saved.solved_at is None


# ============================================================
# Test 5: Observer cannot solve
# ============================================================

def test_observer_cannot_solve(environment):
    SessionFactory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client, "u5")

        response = client.post(
            solve_url(issue_id),
            json={"note": "Unauthorized"},
            headers=headers,
        )

    assert response.status_code == 403

    solved_at, note = stored_resolution(
        SessionFactory,
        issue_id,
    )

    assert solved_at is None
    assert note is None


# ============================================================
# Test 6: Missing CSRF
# ============================================================

def test_missing_csrf_rejected(environment):
    SessionFactory, issue_id = environment

    with TestClient(app) as client:
        authenticate(client, "u2")

        response = client.post(
            solve_url(issue_id),
            json={"note": "No CSRF header"},
        )

    assert response.status_code == 403

    solved_at, note = stored_resolution(
        SessionFactory,
        issue_id,
    )

    assert solved_at is None
    assert note is None
