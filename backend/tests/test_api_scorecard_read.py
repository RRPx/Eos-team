
import os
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


@pytest.fixture
def client():
    """
    Read-only tests against the isolated database.

    No database mutations are performed.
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

    SessionFactory = sessionmaker(bind=engine)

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


def login(client, user_id):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )

    assert response.status_code == 200, response.text


def get_cell(measurable, week_start):
    return next(
        cell
        for cell in measurable["cells"]
        if cell["week_start"] == week_start
    )


def test_anonymous_cannot_read_scorecard(client):
    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 401


def test_team_member_can_read_own_scorecard(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 200, response.text

    data = response.json()

    assert data["team_id"] == "team_lead"
    assert len(data["weeks"]) == 13
    assert len(data["measurables"]) == 5

    for measurable in data["measurables"]:
        assert len(measurable["cells"]) == 13


def test_scorecard_weeks_are_mondays(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 200

    from datetime import date

    weeks = [
        date.fromisoformat(value)
        for value in response.json()["weeks"]
    ]

    assert len(weeks) == 13
    assert weeks == sorted(weeks)
    assert all(day.weekday() == 0 for day in weeks)

    # Assessment default clock: Nov 11, 2026.
    assert weeks[-1].isoformat() == "2026-11-09"


def test_seeded_offtrack_score_has_existing_issue(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 200

    measurable = next(
        measurable
        for measurable in response.json()["measurables"]
        if measurable["id"] == "m1"
    )

    cell = get_cell(
        measurable,
        "2026-11-02",
    )

    assert cell["status"] == "off_track"
    assert cell["issue_id"] == "i5"
    assert cell["value"] is not None


def test_missing_current_week_score_is_pending(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 200

    measurable = next(
        measurable
        for measurable in response.json()["measurables"]
        if measurable["id"] == "m1"
    )

    cell = get_cell(
        measurable,
        "2026-11-09",
    )

    assert cell["value"] is None
    assert cell["status"] == "pending"
    assert cell["issue_id"] is None


def test_team_member_cannot_read_other_team(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_ops/scorecard"
    )

    assert response.status_code == 403


def test_observer_can_read_own_team(client):
    login(client, "u5")

    response = client.get(
        "/api/teams/team_lead/scorecard"
    )

    assert response.status_code == 200


def test_admin_can_read_any_team(client):
    login(client, "u1")

    response = client.get(
        "/api/teams/team_ops/scorecard"
    )

    assert response.status_code == 200

    data = response.json()

    assert data["team_id"] == "team_ops"
    assert len(data["measurables"]) == 1
    assert data["measurables"][0]["id"] == "m7"


def test_unknown_team_rejected(client):
    login(client, "u1")

    response = client.get(
        "/api/teams/team_nonexistent/scorecard"
    )

    assert response.status_code == 404
