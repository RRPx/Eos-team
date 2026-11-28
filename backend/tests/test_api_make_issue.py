
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from threading import Barrier

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import (
    create_engine,
    delete,
    func,
    select,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

from app.db.session import get_db
from app.main import app
from app.models import Issue, Score


DATABASE_URL = (
    os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+psycopg://assessment:assessment@localhost:5434/assessment_test",
    )
)

TEAM_ID = "team_lead"
MEASURABLE_ID = "m1"
WEEK = date(2026, 11, 9)

MAKE_URL = (
    "/api/teams/team_lead"
    "/measurables/m1/scores/2026-11-09"
    "/make-issue"
)


def login(client, user_id):
    response = client.post(
        "/api/auth/switch",
        json={"user_id": user_id},
    )
    assert response.status_code == 200, response.text

    csrf = client.get("/api/auth/csrf")
    assert csrf.status_code == 200, csrf.text

    return {
        "X-CSRF-Token": csrf.json()["csrf_token"],
    }


def linked_issues(session):
    return session.scalars(
        select(Issue).where(
            Issue.source_measurable_id == MEASURABLE_ID,
            Issue.source_week_start == WEEK,
        )
    ).all()


@pytest.fixture
def environment():
    """
    Real independent DB connections for concurrency tests.

    Only operates on assessment_test (port 5434).
    Cleans up temporary rows after each test.
    """

    url = make_url(DATABASE_URL)
    assert url.database == "assessment_test", "Refusing non-test database"
    assert (url.host, url.port) in {
        ("localhost", 5434),
        ("127.0.0.1", 5434),
        ("db_test", 5432),
    }, "Refusing unexpected PostgreSQL host/port"

    engine = create_engine(
        DATABASE_URL,
        connect_args={"connect_timeout": 5},
        pool_pre_ping=True,
    )

    SessionFactory = sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    # Verify that this specific seed cell is untouched.
    with SessionFactory() as db:
        original_score = db.scalar(
            select(Score.value).where(
                Score.measurable_id == MEASURABLE_ID,
                Score.week_start == WEEK,
            )
        )

        existing_issues = linked_issues(db)

        assert original_score is None, (
            "Expected unmodified test seed: m1 Nov 9 "
            "should have no Score"
        )

        assert not existing_issues, (
            "Test database already contains linked "
            "Issues for m1 Nov 9. Reset the isolated "
            "test database before running this test."
        )

        # Create an off-track current-week Score.
        db.add(
            Score(
                measurable_id=MEASURABLE_ID,
                week_start=WEEK,
                value=0,
            )
        )
        db.commit()

    def override_get_db():
        with SessionFactory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as blake:
            with TestClient(app) as casey:
                blake_headers = login(blake, "u2")
                casey_headers = login(casey, "u3")

                yield (
                    blake,
                    blake_headers,
                    casey,
                    casey_headers,
                    SessionFactory,
                )

    finally:
        app.dependency_overrides.clear()

        # Remove only Issues created for our test cell.
        # Do not delete seeded Issues such as i5.
        with SessionFactory.begin() as db:
            db.execute(
                delete(Issue).where(
                    Issue.source_measurable_id
                    == MEASURABLE_ID,
                    Issue.source_week_start == WEEK,
                )
            )

            db.execute(
                delete(Score).where(
                    Score.measurable_id == MEASURABLE_ID,
                    Score.week_start == WEEK,
                )
            )

        engine.dispose()


def test_creates_issue_for_offtrack_score(environment):
    blake, headers, _, _, SessionFactory = environment

    response = blake.post(
        MAKE_URL,
        headers=headers,
    )

    assert response.status_code == 201, response.text

    issue = response.json()

    assert issue["team_id"] == TEAM_ID
    assert issue["owner_id"] == "u2"
    assert issue["source_measurable_id"] == MEASURABLE_ID
    assert issue["source_week_start"] == "2026-11-09"
    assert issue["solved_at"] is None

    with SessionFactory() as db:
        assert len(linked_issues(db)) == 1


def test_second_click_returns_existing_issue(environment):
    blake, bh, casey, ch, SessionFactory = environment

    first = blake.post(MAKE_URL, headers=bh)
    second = casey.post(MAKE_URL, headers=ch)

    assert first.status_code == 201
    assert second.status_code == 200

    assert first.json()["id"] == second.json()["id"]

    # The creator remains the owner.
    assert second.json()["owner_id"] == "u2"

    with SessionFactory() as db:
        assert len(linked_issues(db)) == 1


def test_simultaneous_requests_create_only_one_issue(
    environment,
):
    blake, bh, casey, ch, SessionFactory = environment

    barrier = Barrier(2)

    def send_request(client, headers):
        # Both worker threads reach the starting line.
        barrier.wait(timeout=10)

        return client.post(
            MAKE_URL,
            headers=headers,
        )

    with ThreadPoolExecutor(max_workers=2) as executor:
        a = executor.submit(send_request, blake, bh)
        b = executor.submit(send_request, casey, ch)

        response_a = a.result(timeout=20)
        response_b = b.result(timeout=20)

    assert sorted([
        response_a.status_code,
        response_b.status_code,
    ]) == [200, 201], (
        response_a.text,
        response_b.text,
    )

    id_a = response_a.json()["id"]
    id_b = response_b.json()["id"]

    assert id_a == id_b

    with SessionFactory() as db:
        issues = linked_issues(db)

        unsolved = [
            issue for issue in issues
            if issue.solved_at is None
        ]

        assert len(unsolved) == 1
        assert unsolved[0].id == id_a


def test_ontrack_cell_cannot_create_issue(environment):
    blake, headers, _, _, SessionFactory = environment

    # m1 goal is at least 10.
    with SessionFactory.begin() as db:
        score = db.get(Score, (MEASURABLE_ID, WEEK))
        score.value = 11

    response = blake.post(
        MAKE_URL,
        headers=headers,
    )

    assert response.status_code == 409

    with SessionFactory() as db:
        assert not linked_issues(db)


def test_observer_cannot_make_issue(environment):
    blake, _, _, _, SessionFactory = environment

    observer_headers = login(blake, "u5")

    response = blake.post(
        MAKE_URL,
        headers=observer_headers,
    )

    assert response.status_code == 403

    with SessionFactory() as db:
        assert not linked_issues(db)


def test_solved_issue_allows_new_unsolved_issue(environment):
    blake, headers, _, _, SessionFactory = environment

    first = blake.post(MAKE_URL, headers=headers)
    assert first.status_code == 201

    issue_id = first.json()["id"]

    solved = blake.post(
        f"/api/teams/team_lead/issues/{issue_id}/solve",
        json={"note": "Reviewed and closed"},
        headers=headers,
    )

    assert solved.status_code == 200, solved.text

    second = blake.post(MAKE_URL, headers=headers)

    assert second.status_code == 201, second.text
    assert second.json()["id"] != issue_id

    with SessionFactory() as db:
        issues = linked_issues(db)

        assert len(issues) == 2
        assert sum(
            issue.solved_at is None
            for issue in issues
        ) == 1


def test_missing_csrf_is_rejected(environment):
    blake, _, _, _, SessionFactory = environment

    response = blake.post(MAKE_URL)

    assert response.status_code == 403

    with SessionFactory() as db:
        assert not linked_issues(db)


def test_wrong_team_measurable_is_rejected(environment):
    blake, headers, _, _, _ = environment

    response = blake.post(
        "/api/teams/team_lead"
        "/measurables/m7/scores/2026-11-09"
        "/make-issue",
        headers=headers,
    )

    assert response.status_code == 404


def test_existing_seed_issue_is_reused(environment):
    blake, headers, _, _, _ = environment

    # i5 already references m1, week Nov 2.
    response = blake.post(
        "/api/teams/team_lead"
        "/measurables/m1/scores/2026-11-02"
        "/make-issue",
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == "i5"
