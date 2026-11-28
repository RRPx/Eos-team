
import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.api.rocks import current_quarter
from app.db.session import get_db
from app.main import app


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

ROCKS_URL = "/api/teams/team_lead/rocks"


# ============================================================
# Fixture
# ============================================================

@pytest.fixture
def client():
    """
    Read-only API tests against assessment_test.

    The original seeded database is never modified.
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

    previous_overrides = dict(app.dependency_overrides)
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


def find_rock(rocks, rock_id):
    return next(
        rock for rock in rocks
        if rock["id"] == rock_id
    )


# ============================================================
# Authentication and access
# ============================================================

def test_anonymous_cannot_read_rocks(client):
    response = client.get(ROCKS_URL)

    assert response.status_code == 401


def test_team_member_can_read_own_rocks(client):
    login(client, "u2")

    response = client.get(ROCKS_URL)

    assert response.status_code == 200, response.text

    payload = response.json()

    assert payload["team_id"] == "team_lead"
    assert payload["quarter"] == "2026-Q4"

    rocks = payload["rocks"]

    assert len(rocks) == 5

    assert {
        rock["id"] for rock in rocks
    } == {"r1", "r2", "r3", "r4", "r5"}


def test_observer_can_read_own_team(client):
    login(client, "u5")

    response = client.get(ROCKS_URL)

    assert response.status_code == 200


def test_member_cannot_read_other_team(client):
    login(client, "u2")

    response = client.get(
        "/api/teams/team_ops/rocks"
    )

    assert response.status_code == 403


def test_admin_can_read_other_team(client):
    login(client, "u1")

    response = client.get(
        "/api/teams/team_ops/rocks"
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["quarter"] == "2026-Q4"
    assert len(payload["rocks"]) == 1
    assert payload["rocks"][0]["id"] == "r7"


def test_unknown_team_returns_404(client):
    login(client, "u1")

    response = client.get(
        "/api/teams/team_missing/rocks"
    )

    assert response.status_code == 404


# ============================================================
# Rock calculations and Milestones
# ============================================================

def test_r1_milestones_and_progress(client):
    login(client, "u2")

    payload = client.get(ROCKS_URL).json()

    rock = find_rock(payload["rocks"], "r1")

    assert rock["title"] == "Launch partner portal"
    assert rock["owner_id"] == "u2"
    assert rock["seeded_status"] == "on_track"
    assert rock["status"] == "on_track"
    assert rock["progress_percent"] == 33

    milestones = rock["milestones"]

    assert len(milestones) == 3
    assert [m["id"] for m in milestones] == [
        "ms1",
        "ms2",
        "ms3",
    ]

    assert milestones[0]["done"] is True
    assert milestones[1]["done"] is False

    assert milestones[1]["due_date"] == (
        "2026-11-11"
    )


def test_overdue_milestone_makes_r2_offtrack(client):
    login(client, "u2")

    payload = client.get(ROCKS_URL).json()

    rock = find_rock(payload["rocks"], "r2")

    assert rock["seeded_status"] == "on_track"
    assert rock["status"] == "off_track"
    assert rock["progress_percent"] == 13
    assert len(rock["milestones"]) == 8


def test_complete_rock_without_milestones(client):
    login(client, "u2")

    payload = client.get(ROCKS_URL).json()

    rock = find_rock(payload["rocks"], "r3")

    assert rock["seeded_status"] == "complete"
    assert rock["status"] == "complete"
    assert rock["progress_percent"] == 100
    assert rock["milestones"] == []


def test_seeded_offtrack_rock_stays_offtrack(client):
    login(client, "u2")

    payload = client.get(ROCKS_URL).json()

    rock = find_rock(payload["rocks"], "r4")

    assert rock["seeded_status"] == "off_track"
    assert rock["status"] == "off_track"
    assert rock["progress_percent"] == 0


def test_milestones_belong_to_correct_rocks(client):
    login(client, "u2")

    payload = client.get(ROCKS_URL).json()

    milestone_ids = {
        rock["id"]: {
            milestone["id"]
            for milestone in rock["milestones"]
        }
        for rock in payload["rocks"]
    }

    assert milestone_ids["r1"] == {
        "ms1", "ms2", "ms3"
    }

    assert milestone_ids["r2"] == {
        "ms4", "ms5", "ms6", "ms7",
        "ms8", "ms9", "ms10", "ms11",
    }

    assert milestone_ids["r3"] == set()
    assert milestone_ids["r4"] == set()
    assert milestone_ids["r5"] == set()


# ============================================================
# Timezone and quarter boundaries
# ============================================================

def test_quarter_uses_chicago_date():
    # 2027 UTC, but still Dec 31 in Chicago.
    now = datetime(
        2027, 1, 1, 2, 0,
        tzinfo=timezone.utc,
    )

    assert current_quarter(now) == "2026-Q4"


def test_quarter_switches_at_chicago_midnight():
    # Jan 1, 2027 at 00:00 Chicago = 06:00 UTC.
    before = datetime(
        2027, 1, 1, 5, 59, 59,
        tzinfo=timezone.utc,
    )

    after = datetime(
        2027, 1, 1, 6, 0,
        tzinfo=timezone.utc,
    )

    assert current_quarter(before) == "2026-Q4"
    assert current_quarter(after) == "2027-Q1"
