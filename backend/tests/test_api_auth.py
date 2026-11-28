
from fastapi.testclient import TestClient

from app.main import app


def switch(client: TestClient, user_id: str):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200
    return response


def test_unauthenticated_user_cannot_read_teams():
    with TestClient(app) as client:
        response = client.get("/api/teams")

        assert response.status_code == 401


def test_seeded_user_switcher():
    with TestClient(app) as client:
        switch(client, "u2")

        response = client.get("/api/auth/me")

        assert response.status_code == 200
        assert response.json()["id"] == "u2"
        assert response.json()["role"] == "team_member"


def test_team_member_sees_only_own_teams():
    with TestClient(app) as client:
        switch(client, "u2")

        response = client.get("/api/teams")

        assert response.status_code == 200

        team_ids = {
            team["id"]
            for team in response.json()
        }

        assert team_ids == {"team_lead", "team_sales"}


def test_team_member_cannot_read_other_team():
    with TestClient(app) as client:
        switch(client, "u2")

        response = client.get(
            "/api/teams/team_ops/rules"
        )

        assert response.status_code == 403


def test_admin_can_read_all_teams():
    with TestClient(app) as client:
        switch(client, "u1")

        response = client.get("/api/teams")

        assert response.status_code == 200

        assert {
            team["id"]
            for team in response.json()
        } == {
            "team_lead",
            "team_sales",
            "team_ops",
        }

        response = client.get(
            "/api/teams/team_ops/rules"
        )

        assert response.status_code == 200


def test_observer_can_read_own_team():
    with TestClient(app) as client:
        switch(client, "u5")

        response = client.get(
            "/api/teams/team_lead/rules"
        )

        assert response.status_code == 200
        assert "measurable_status" in response.json()


def test_invalid_session_cookie_is_rejected():
    with TestClient(app) as client:
        client.cookies.set(
            "team_os_session",
            "tampered-session-value",
        )

        response = client.get("/api/auth/me")

        assert response.status_code == 401


def test_logout_clears_session():
    with TestClient(app) as client:
        switch(client, "u2")

        assert client.get(
            "/api/auth/me"
        ).status_code == 200

        response = client.post("/api/auth/logout")

        assert response.status_code == 200

        assert client.get(
            "/api/auth/me"
        ).status_code == 401
