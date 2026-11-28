
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import app
from app.models import Issue, Todo


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

ISSUES_URL = "/api/teams/team_lead/issues"
TODOS_URL = "/api/teams/team_lead/todos"


# ============================================================
# Fixtures
# ============================================================

@pytest.fixture
def client():
    """
    Use the isolated assessment_test database.

    API commits happen inside SAVEPOINTs.
    The outer transaction rolls back after each test.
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
    )

    connection = engine.connect()
    outer_transaction = connection.begin()

    def override_get_db():
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        ) as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as api:
            yield api, connection
    finally:
        app.dependency_overrides.clear()
        outer_transaction.rollback()
        connection.close()
        engine.dispose()


# ============================================================
# Helpers
# ============================================================

def authenticate(api, user_id="u2"):
    response = api.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200

    response = api.get("/api/auth/csrf")
    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.json()["csrf_token"],
    }


def create_issue(api, headers, title="Test Issue"):
    return api.post(
        ISSUES_URL,
        json={
            "title": title,
            "priority": 3,
        },
        headers=headers,
    )


def get_issue_column(connection, issue_id, column):
    """
    Query one Issue column using a SQLAlchemy Connection.

    Connection does not support ORM .get().
    """
    return connection.scalar(
        select(column).where(
            Issue.id == issue_id
        )
    )


def get_todo_column(connection, todo_id, column):
    """Query one To-Do column using a Connection."""
    return connection.scalar(
        select(column).where(
            Todo.id == todo_id
        )
    )


# ============================================================
# Issue creation
# ============================================================

def test_create_issue_uses_current_user_as_owner(client):
    api, connection = client
    headers = authenticate(api)

    response = create_issue(api, headers)

    assert response.status_code == 201, response.text

    issue = response.json()

    assert issue["title"] == "Test Issue"
    assert issue["owner_id"] == "u2"
    assert issue["priority"] == 3
    assert issue["solved_at"] is None

    saved_owner = get_issue_column(
        connection,
        issue["id"],
        Issue.owner_id,
    )

    assert saved_owner == "u2"


def test_blank_issue_title_rejected(client):
    api, _ = client
    headers = authenticate(api)

    response = create_issue(
        api,
        headers,
        "   ",
    )

    assert response.status_code == 422


@pytest.mark.parametrize(
    "priority",
    [0, 6, -1],
)
def test_invalid_issue_priority_rejected(client, priority):
    api, _ = client
    headers = authenticate(api)

    response = api.post(
        ISSUES_URL,
        json={
            "title": "Invalid priority",
            "priority": priority,
        },
        headers=headers,
    )

    assert response.status_code == 422


# ============================================================
# Issue priority
# ============================================================

def test_issue_priority_can_be_changed_and_cleared(client):
    api, connection = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.patch(
        f"{ISSUES_URL}/{issue_id}/priority",
        json={"priority": 5},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["priority"] == 5

    saved_priority = get_issue_column(
        connection,
        issue_id,
        Issue.priority,
    )

    assert saved_priority == 5

    response = api.patch(
        f"{ISSUES_URL}/{issue_id}/priority",
        json={"priority": None},
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["priority"] is None

    saved_priority = get_issue_column(
        connection,
        issue_id,
        Issue.priority,
    )

    assert saved_priority is None


# ============================================================
# Issue solving
# ============================================================

def test_solve_issue_requires_note(client):
    api, _ = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.post(
        f"{ISSUES_URL}/{issue_id}/solve",
        json={"note": "   "},
        headers=headers,
    )

    assert response.status_code == 422


def test_solve_issue_and_prevent_repeat(client):
    api, connection = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.post(
        f"{ISSUES_URL}/{issue_id}/solve",
        json={
            "note": "Resolved with a follow-up",
        },
        headers=headers,
    )

    assert response.status_code == 200, response.text

    assert response.json()["resolution_note"] == (
        "Resolved with a follow-up"
    )
    assert response.json()["solved_at"] is not None

    saved_time = get_issue_column(
        connection,
        issue_id,
        Issue.solved_at,
    )

    assert saved_time is not None

    repeated = api.post(
        f"{ISSUES_URL}/{issue_id}/solve",
        json={"note": "Overwrite attempted"},
        headers=headers,
    )

    assert repeated.status_code == 409

    current_time = get_issue_column(
        connection,
        issue_id,
        Issue.solved_at,
    )

    assert current_time == saved_time

    saved_note = get_issue_column(
        connection,
        issue_id,
        Issue.resolution_note,
    )

    assert saved_note == "Resolved with a follow-up"


def test_cannot_solve_issue_from_another_team(client):
    api, _ = client
    headers = authenticate(api, "u2")

    # i9 belongs to Operations.
    # u2 is authorized for Leadership, not Operations.
    response = api.post(
        f"{ISSUES_URL}/i9/solve",
        json={"note": "Unauthorized attempt"},
        headers=headers,
    )

    assert response.status_code == 404


# ============================================================
# Issue listing
# ============================================================

def test_issue_lists_split_open_and_solved(client):
    api, _ = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    open_issues = api.get(ISSUES_URL)

    assert open_issues.status_code == 200

    assert issue_id in {
        item["id"]
        for item in open_issues.json()
    }

    solved = api.post(
        f"{ISSUES_URL}/{issue_id}/solve",
        json={"note": "Completed"},
        headers=headers,
    )

    assert solved.status_code == 200

    open_ids = {
        item["id"]
        for item in api.get(ISSUES_URL).json()
    }

    solved_ids = {
        item["id"]
        for item in api.get(
            ISSUES_URL,
            params={"solved": "true"},
        ).json()
    }

    assert issue_id not in open_ids
    assert issue_id in solved_ids


# ============================================================
# To-Do creation
# ============================================================

def test_create_linked_todo_due_in_seven_days(client):
    api, connection = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.post(
        f"{ISSUES_URL}/{issue_id}/todos",
        json={
            "title": "Follow up with client",
            "owner_id": "u2",
        },
        headers=headers,
    )

    assert response.status_code == 201, response.text

    todo = response.json()

    assert todo["source_issue_id"] == issue_id
    assert todo["owner_id"] == "u2"
    assert todo["due_date"] == "2026-11-18"
    assert todo["done_at"] is None
    assert todo["overdue"] is False

    saved_id = get_todo_column(
        connection,
        todo["id"],
        Todo.id,
    )

    assert saved_id == todo["id"]


def test_observer_cannot_own_todo(client):
    api, _ = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.post(
        f"{ISSUES_URL}/{issue_id}/todos",
        json={
            "title": "Invalid assignment",
            "owner_id": "u5",
        },
        headers=headers,
    )

    assert response.status_code == 422


def test_other_team_member_cannot_own_todo(client):
    api, _ = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    response = api.post(
        f"{ISSUES_URL}/{issue_id}/todos",
        json={
            "title": "Wrong team owner",
            "owner_id": "u8",
        },
        headers=headers,
    )

    assert response.status_code == 422


# ============================================================
# To-Do completion and undo
# ============================================================

def test_complete_and_undo_todo(client):
    api, connection = client
    headers = authenticate(api)

    created = create_issue(api, headers)
    assert created.status_code == 201

    issue_id = created.json()["id"]

    created_todo = api.post(
        f"{ISSUES_URL}/{issue_id}/todos",
        json={
            "title": "Action item",
            "owner_id": "u2",
        },
        headers=headers,
    )

    assert created_todo.status_code == 201

    todo = created_todo.json()
    todo_id = todo["id"]

    url = f"{TODOS_URL}/{todo_id}/completion"

    # Complete for the first time.
    completed = api.patch(
        url,
        json={"done": True},
        headers=headers,
    )

    assert completed.status_code == 200
    assert completed.json()["done_at"] is not None

    original_time = get_todo_column(
        connection,
        todo_id,
        Todo.done_at,
    )

    assert original_time is not None

    # Repeated completion must preserve the timestamp.
    again = api.patch(
        url,
        json={"done": True},
        headers=headers,
    )

    assert again.status_code == 200

    current_time = get_todo_column(
        connection,
        todo_id,
        Todo.done_at,
    )

    assert current_time == original_time

    # Undo completion.
    undone = api.patch(
        url,
        json={"done": False},
        headers=headers,
    )

    assert undone.status_code == 200
    assert undone.json()["done_at"] is None

    stored_time = get_todo_column(
        connection,
        todo_id,
        Todo.done_at,
    )

    assert stored_time is None


# ============================================================
# Authorization and CSRF
# ============================================================

def test_observer_cannot_mutate_issues(client):
    api, _ = client
    headers = authenticate(api, "u5")

    response = create_issue(api, headers)

    assert response.status_code == 403


def test_member_cannot_create_issue_in_other_team(client):
    api, _ = client
    headers = authenticate(api, "u2")

    response = api.post(
        "/api/teams/team_ops/issues",
        json={"title": "Unauthorized"},
        headers=headers,
    )

    assert response.status_code == 403


def test_missing_csrf_rejected(client):
    api, _ = client

    authenticate(api)

    response = api.post(
        ISSUES_URL,
        json={"title": "No CSRF"},
    )

    assert response.status_code == 403


def test_observer_can_read_team_issues_and_todos(client):
    api, _ = client
    authenticate(api, "u5")

    issues_response = api.get(ISSUES_URL)
    todos_response = api.get(TODOS_URL)

    assert issues_response.status_code == 200
    assert todos_response.status_code == 200
