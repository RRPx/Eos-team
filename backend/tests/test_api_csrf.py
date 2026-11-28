
from fastapi.testclient import TestClient

from app.main import app


def login(client, user_id):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200


def get_csrf(client):
    response = client.get("/api/auth/csrf")
    assert response.status_code == 200
    return response.json()["csrf_token"]


def write_check(client, team_id, token=None, origin=None):
    headers = {}

    if token is not None:
        headers["X-CSRF-Token"] = token

    if origin is not None:
        headers["Origin"] = origin

    return client.post(
        f"/api/teams/{team_id}/write-check",
        headers=headers,
    )


def test_csrf_endpoint_requires_login():
    with TestClient(app) as client:
        response = client.get("/api/auth/csrf")
        assert response.status_code == 401


def test_valid_team_member_can_write():
    with TestClient(app) as client:
        login(client, "u2")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_lead",
            token,
        )

        assert response.status_code == 200
        assert response.json()["authorized"] is True


def test_missing_csrf_rejected():
    with TestClient(app) as client:
        login(client, "u2")

        response = write_check(
            client,
            "team_lead",
        )

        assert response.status_code == 403


def test_invalid_csrf_rejected():
    with TestClient(app) as client:
        login(client, "u2")

        response = write_check(
            client,
            "team_lead",
            "invalid-token",
        )

        assert response.status_code == 403


def test_observer_cannot_write_with_valid_csrf():
    with TestClient(app) as client:
        login(client, "u5")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_lead",
            token,
        )

        assert response.status_code == 403


def test_team_member_cannot_write_other_team():
    with TestClient(app) as client:
        login(client, "u2")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_ops",
            token,
        )

        assert response.status_code == 403


def test_admin_can_write_other_team():
    with TestClient(app) as client:
        login(client, "u1")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_ops",
            token,
        )

        assert response.status_code == 200


def test_untrusted_origin_rejected():
    with TestClient(app) as client:
        login(client, "u2")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_lead",
            token,
            "https://untrusted.example",
        )

        assert response.status_code == 403


def test_token_from_previous_session_rejected():
    with TestClient(app) as client:
        login(client, "u2")
        old_token = get_csrf(client)

        login(client, "u1")

        response = write_check(
            client,
            "team_lead",
            old_token,
        )

        assert response.status_code == 403


def test_no_session_cannot_write():
    with TestClient(app) as client:
        response = write_check(
            client,
            "team_lead",
            "invalid-token",
        )

        assert response.status_code == 401


def test_trusted_origin_accepted():
    with TestClient(app) as client:
        login(client, "u2")
        token = get_csrf(client)

        response = write_check(
            client,
            "team_lead",
            token,
            "http://localhost:3000",
        )

        assert response.status_code == 200
