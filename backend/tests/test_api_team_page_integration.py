
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

TEAM_ID = "team_lead"
BASE_URL = f"/api/teams/{TEAM_ID}"


# ============================================================
# Fixture
# ============================================================

@pytest.fixture
def client():
    """
    Read-only integration tests using assessment_test.

    Does not modify the seed database.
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

    def override_get_db():
        with SessionFactory() as db:
            yield db

    previous_overrides = dict(
        app.dependency_overrides
    )

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as api:
            yield api
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(
            previous_overrides
        )
        engine.dispose()


def login(api, user_id):
    response = api.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200, response.text


def get_json(api, path):
    response = api.get(path)

    assert response.status_code == 200, (
        f"{path}: {response.status_code} "
        f"{response.text}"
    )

    return response.json()


# ============================================================
# Authentication / permissions
# ============================================================

def test_anonymous_cannot_read_context(client):
    response = client.get(
        f"{BASE_URL}/context"
    )

    assert response.status_code == 401


def test_team_member_can_read_context(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    assert context["team_id"] == TEAM_ID
    assert context["can_write"] is True


def test_observer_can_read_but_not_write(client):
    login(client, "u5")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    assert context["can_write"] is False

    # A member can appear in the directory
    # without being eligible to own To-Dos.
    observer = next(
        member
        for member in context["users"]
        if member["id"] == "u5"
    )

    assert observer["role"] == "observer"
    assert observer["can_own"] is False

    assert "u5" not in {
        owner["id"]
        for owner in context["eligible_owners"]
    }


def test_team_member_cannot_read_other_team(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_ops/context"
    )

    assert response.status_code == 403


def test_admin_can_read_any_team(client):
    login(client, "u1")

    context = get_json(
        client,
        "/api/teams/team_ops/context",
    )

    assert context["team_id"] == "team_ops"
    assert context["can_write"] is True


# ============================================================
# Ownership eligibility
# ============================================================

def test_eligible_owner_list(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    owner_ids = {
        member["id"]
        for member in context["eligible_owners"]
    }

    # Admin plus Leadership Team Members.
    assert owner_ids == {
        "u1", "u2", "u3", "u4"
    }

    assert "u5" not in owner_ids
    assert "u8" not in owner_ids


# ============================================================
# Weekly summary
# ============================================================

def test_last_closed_week_completion(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    summary = context["summary"]

    assert summary["current_week_start"] == (
        "2026-11-09"
    )

    assert summary["last_closed_week_start"] == (
        "2026-11-02"
    )

    completion = summary["todo_completion"]

    assert completion is not None
    assert completion["due"] == 10
    assert completion["done"] == 9
    assert completion["rate_percent"] == 90
    assert completion["meets_target"] is True


# ============================================================
# Cross-endpoint consistency
# ============================================================

def test_context_matches_team_rules(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    rules = get_json(
        client,
        f"{BASE_URL}/rules",
    )

    summary = context["summary"]

    assert summary["overdue_todo_ids"] == (
        rules["overdue_todos"]
    )

    assert summary["issue_order"] == (
        rules["issue_order"]
    )


def test_issue_listing_matches_rule_order(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    issues = get_json(
        client,
        f"{BASE_URL}/issues",
    )

    issue_ids = [
        issue["id"] for issue in issues
    ]

    assert issue_ids == (
        context["summary"]["issue_order"]
    )


def test_all_team_page_sections_load(client):
    login(client, "u2")

    context = get_json(
        client,
        f"{BASE_URL}/context",
    )

    scorecard = get_json(
        client,
        f"{BASE_URL}/scorecard",
    )

    rocks = get_json(
        client,
        f"{BASE_URL}/rocks",
    )

    issues = get_json(
        client,
        f"{BASE_URL}/issues",
    )

    todos = get_json(
        client,
        f"{BASE_URL}/todos",
    )

    assert context["team_id"] == TEAM_ID
    assert scorecard["team_id"] == TEAM_ID
    assert rocks["team_id"] == TEAM_ID

    assert len(scorecard["weeks"]) == 13
    assert len(scorecard["measurables"]) == 5
    assert len(rocks["rocks"]) == 5

    assert isinstance(issues, list)
    assert isinstance(todos, list)

    # Every Scorecard owner should be known
    # to the Team Page.
    known_user_ids = {
        member["id"]
        for member in context["users"]
    }

    for measurable in scorecard["measurables"]:
        assert measurable["owner_id"] in known_user_ids

    for rock in rocks["rocks"]:
        assert rock["owner_id"] in known_user_ids
