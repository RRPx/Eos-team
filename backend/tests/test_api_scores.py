
import os
from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, func
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.main import app
from app.models import Score


TEST_DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

SCORE_URL = (
    "/api/teams/team_lead"
    "/measurables/m1/scores/2026-11-02"
)


@pytest.fixture
def client():
    # Never run destructive mutation tests
    # against the development database.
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
        with TestClient(app) as test_client:
            yield test_client, connection
    finally:
        app.dependency_overrides.clear()

        outer_transaction.rollback()
        connection.close()
        engine.dispose()


def authenticate(client, user_id="u2"):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200

    response = client.get("/api/auth/csrf")
    assert response.status_code == 200

    return {
        "X-CSRF-Token": response.json()["csrf_token"],
    }


def save_score(client, value, headers=None, url=SCORE_URL):
    return client.put(
        url,
        json={"value": value},
        headers=headers or {},
    )


def test_update_existing_score(client):
    api, connection = client
    headers = authenticate(api)

    response = save_score(api, "10", headers)

    assert response.status_code == 200
    assert response.json() == {
        "measurable_id": "m1",
        "week_start": "2026-11-02",
        "value": "10.0000",
        "status": "on_track",
    }

    value = connection.scalar(
        select(Score.value).where(
            Score.measurable_id == "m1",
            Score.week_start == date(2026, 11, 2),
        )
    )

    assert value == 10


def test_last_save_wins(client):
    api, connection = client
    headers = authenticate(api)

    first = save_score(api, "10", headers)
    second = save_score(api, "12", headers)

    assert first.status_code == 200
    assert second.status_code == 200

    saved = connection.scalar(
        select(Score.value).where(
            Score.measurable_id == "m1",
            Score.week_start == date(2026, 11, 2),
        )
    )

    assert saved == 12


def test_no_duplicate_score_rows(client):
    api, connection = client
    headers = authenticate(api)

    for value in ("8", "10", "12"):
        response = save_score(api, value, headers)
        assert response.status_code == 200

    count = connection.scalar(
        select(func.count())
        .select_from(Score)
        .where(
            Score.measurable_id == "m1",
            Score.week_start == date(2026, 11, 2),
        )
    )

    assert count == 1


def test_insert_missing_current_week_score(client):
    api, connection = client
    headers = authenticate(api)

    url = (
        "/api/teams/team_lead"
        "/measurables/m1/scores/2026-11-09"
    )

    response = save_score(api, "11", headers, url)

    assert response.status_code == 200
    assert response.json()["status"] == "on_track"

    saved = connection.scalar(
        select(Score.value).where(
            Score.measurable_id == "m1",
            Score.week_start == date(2026, 11, 9),
        )
    )

    assert saved == 11


def test_observer_cannot_edit_scores(client):
    api, _ = client
    headers = authenticate(api, "u5")

    response = save_score(api, "10", headers)

    assert response.status_code == 403


def test_member_cannot_edit_other_team(client):
    api, _ = client
    headers = authenticate(api, "u2")

    url = (
        "/api/teams/team_ops"
        "/measurables/m7/scores/2026-11-02"
    )

    response = save_score(api, "10", headers, url)

    assert response.status_code == 403


def test_wrong_team_measurable_rejected(client):
    api, _ = client
    headers = authenticate(api, "u1")

    url = (
        "/api/teams/team_lead"
        "/measurables/m7/scores/2026-11-02"
    )

    response = save_score(api, "10", headers, url)

    assert response.status_code == 404


@pytest.mark.parametrize(
    "value",
    [
        "not-a-number",
        "Infinity",
        "1.12345",
        "10000000000",
    ],
)
def test_invalid_score_values_rejected(client, value):
    api, _ = client
    headers = authenticate(api)

    response = save_score(api, value, headers)

    assert response.status_code == 422


@pytest.mark.parametrize(
    "week_start",
    [
        "2026-11-03",  # Tuesday
        "2026-08-10",  # Outside 13-week window
        "2026-11-16",  # Future week
    ],
)
def test_invalid_week_rejected(client, week_start):
    api, _ = client
    headers = authenticate(api)

    url = (
        "/api/teams/team_lead"
        f"/measurables/m1/scores/{week_start}"
    )

    response = save_score(api, "10", headers, url)

    assert response.status_code == 422


def test_missing_csrf_rejected(client):
    api, _ = client
    authenticate(api)

    response = save_score(api, "10")

    assert response.status_code == 403


def test_untrusted_origin_rejected(client):
    api, _ = client
    headers = authenticate(api)

    headers["Origin"] = "https://evil.example"

    response = save_score(api, "10", headers)

    assert response.status_code == 403


def test_admin_can_edit_team_scores(client):
    api, _ = client
    headers = authenticate(api, "u1")

    response = save_score(api, "10", headers)

    assert response.status_code == 200
