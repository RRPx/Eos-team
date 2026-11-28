
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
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
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models import Issue, Todo
from app.rules.clock import app_now


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

TEAM = "team_lead"


@pytest.fixture
def environment():
    """
    Independent DB connections, real commits.

    A unique temporary Issue is created and
    removed without touching seeded records.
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
    )

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    issue_id = f"issue_test_{uuid4().hex}"

    with SessionFactory.begin() as db:
        db.add(
            Issue(
                id=issue_id,
                team_id=TEAM,
                title="Priority integrity test",
                owner_id="u2",
                priority=3,
                created_at=app_now(),
                solved_at=None,
                resolution_note=None,
                source_measurable_id=None,
                source_week_start=None,
            )
        )

    def override_get_db():
        with SessionFactory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        yield SessionFactory, issue_id
    finally:
        app.dependency_overrides.clear()

        with SessionFactory.begin() as db:
            db.execute(
                delete(Todo).where(
                    Todo.source_issue_id == issue_id
                )
            )
            db.execute(
                delete(Issue).where(
                    Issue.id == issue_id
                )
            )

        engine.dispose()


def authenticate(client, user_id="u2"):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200, response.text

    response = client.get("/api/auth/csrf")
    assert response.status_code == 200, response.text

    return {
        "X-CSRF-Token": response.json()["csrf_token"]
    }


def priority_url(issue_id):
    return (
        f"/api/teams/{TEAM}"
        f"/issues/{issue_id}/priority"
    )


def solve_url(issue_id):
    return (
        f"/api/teams/{TEAM}"
        f"/issues/{issue_id}/solve"
    )


def read_issue(SessionFactory, issue_id):
    with SessionFactory() as db:
        return db.get(Issue, issue_id)


# ============================================================
# Atomic priority updates
# ============================================================

def test_priority_update_succeeds(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client)

        response = client.patch(
            priority_url(issue_id),
            json={"priority": 5},
            headers=headers,
        )

    assert response.status_code == 200, response.text
    assert response.json()["priority"] == 5
    assert read_issue(factory, issue_id).priority == 5


def test_priority_can_be_cleared(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client)

        response = client.patch(
            priority_url(issue_id),
            json={"priority": None},
            headers=headers,
        )

    assert response.status_code == 200
    assert read_issue(factory, issue_id).priority is None


def test_solved_issue_cannot_be_reprioritized(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client)

        solved = client.post(
            solve_url(issue_id),
            json={"note": "Resolved"},
            headers=headers,
        )
        assert solved.status_code == 200

        response = client.patch(
            priority_url(issue_id),
            json={"priority": 5},
            headers=headers,
        )

    assert response.status_code == 409

    saved = read_issue(factory, issue_id)
    assert saved.priority == 3
    assert saved.resolution_note == "Resolved"


def test_priority_and_solve_race(environment):
    factory, issue_id = environment
    barrier = Barrier(2)

    def update_priority():
        with TestClient(app) as client:
            headers = authenticate(client, "u2")
            barrier.wait(timeout=10)

            return client.patch(
                priority_url(issue_id),
                json={"priority": 5},
                headers=headers,
            )

    def solve():
        with TestClient(app) as client:
            headers = authenticate(client, "u3")
            barrier.wait(timeout=10)

            return client.post(
                solve_url(issue_id),
                json={"note": "Resolved concurrently"},
                headers=headers,
            )

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(update_priority)
        second = executor.submit(solve)

        priority_response = first.result(timeout=20)
        solve_response = second.result(timeout=20)

    # Solving succeeds regardless of which request wins.
    assert solve_response.status_code == 200, (
        solve_response.text
    )

    # Priority wins before solving, or loses with 409.
    assert priority_response.status_code in {200, 409}, (
        priority_response.text
    )

    saved = read_issue(factory, issue_id)

    assert saved.solved_at is not None
    assert saved.resolution_note == "Resolved concurrently"

    if priority_response.status_code == 200:
        assert saved.priority == 5
    else:
        assert saved.priority == 3


# ============================================================
# Authorization and CSRF
# ============================================================

def test_observer_cannot_change_priority(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client, "u5")

        response = client.patch(
            priority_url(issue_id),
            json={"priority": 5},
            headers=headers,
        )

    assert response.status_code == 403
    assert read_issue(factory, issue_id).priority == 3


def test_member_cannot_change_other_team_issue(environment):
    factory, _ = environment

    with TestClient(app) as client:
        headers = authenticate(client, "u2")

        # i9 belongs to Operations, not Leadership.
        response = client.patch(
            priority_url("i9"),
            json={"priority": 5},
            headers=headers,
        )

    assert response.status_code == 404
    assert read_issue(factory, "i9").priority == 2


def test_missing_csrf_rejected(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        authenticate(client)

        response = client.patch(
            priority_url(issue_id),
            json={"priority": 5},
        )

    assert response.status_code == 403
    assert read_issue(factory, issue_id).priority == 3


def test_invalid_priority_rejected(environment):
    factory, issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client)

        for value in [0, 6, -1]:
            response = client.patch(
                priority_url(issue_id),
                json={"priority": value},
                headers=headers,
            )

            assert response.status_code == 422

    assert read_issue(factory, issue_id).priority == 3


def test_nonexistent_issue_returns_404(environment):
    _, _issue_id = environment

    with TestClient(app) as client:
        headers = authenticate(client)

        response = client.patch(
            priority_url("issue_does_not_exist"),
            json={"priority": 5},
            headers=headers,
        )

    assert response.status_code == 404


# ============================================================
# Database constraints
# These bypass FastAPI validation intentionally.
# ============================================================

def test_database_rejects_invalid_issue_priority(environment):
    factory, _ = environment

    with factory() as db:
        issue = Issue(
            id=f"bad_{uuid4().hex}",
            team_id=TEAM,
            title="Invalid priority",
            owner_id="u2",
            priority=6,
            created_at=app_now(),
            solved_at=None,
            resolution_note=None,
            source_measurable_id=None,
            source_week_start=None,
        )

        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(issue)
                db.flush()

        db.rollback()


def test_database_rejects_blank_issue_title(environment):
    factory, _ = environment

    with factory() as db:
        issue = Issue(
            id=f"bad_{uuid4().hex}",
            team_id=TEAM,
            title="   ",
            owner_id="u2",
            priority=3,
            created_at=app_now(),
            solved_at=None,
            resolution_note=None,
            source_measurable_id=None,
            source_week_start=None,
        )

        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(issue)
                db.flush()

        db.rollback()


def test_database_rejects_incomplete_issue_source(environment):
    factory, _ = environment

    with factory() as db:
        issue = Issue(
            id=f"bad_{uuid4().hex}",
            team_id=TEAM,
            title="Invalid source pairing",
            owner_id="u2",
            priority=3,
            created_at=app_now(),
            solved_at=None,
            resolution_note=None,
            source_measurable_id="m1",
            source_week_start=None,
        )

        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(issue)
                db.flush()

        db.rollback()


def test_database_rejects_cross_team_todo_source(environment):
    factory, _ = environment

    # i9 belongs to Operations. This new To-Do
    # claims to belong to Leadership.
    with factory() as db:
        todo = Todo(
            id=f"bad_{uuid4().hex}",
            team_id="team_lead",
            title="Invalid cross-team link",
            owner_id="u2",
            due_date=date(2026, 11, 18),
            done_at=None,
            created_at=app_now(),
            source_issue_id="i9",
            created_in_meeting_id=None,
        )

        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(todo)
                db.flush()

        db.rollback()


def test_database_rejects_blank_todo_title(environment):
    factory, _ = environment

    with factory() as db:
        todo = Todo(
            id=f"bad_{uuid4().hex}",
            team_id=TEAM,
            title="   ",
            owner_id="u2",
            due_date=date(2026, 11, 18),
            done_at=None,
            created_at=app_now(),
            source_issue_id=None,
            created_in_meeting_id=None,
        )

        with pytest.raises(IntegrityError):
            with db.begin_nested():
                db.add(todo)
                db.flush()

        db.rollback()
