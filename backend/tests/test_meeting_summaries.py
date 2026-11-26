
from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Meeting, MeetingSnapshot
from app.services.meeting_summaries import (
    build_meeting_summary,
    get_meeting_summary,
)


EXPECTED_MT1 = {
    "scorecard_week": "2026-10-19",
    "measurable_status": {
        "m1": "on_track",
        "m2": "on_track",
        "m3": "on_track",
        "m4": "on_track",
        "m5": "off_track",
    },
    "issues_solved": ["i7"],
    "todos_created": ["t20"],
    "attendee_ids": ["u1", "u2", "u3", "u4", "u5"],
    "rating": 8.0,
}


EXPECTED_MT2 = {
    "scorecard_week": "2026-10-26",
    "measurable_status": {
        "m1": "off_track",
        "m2": "on_track",
        "m3": "on_track",
        "m4": "off_track",
        "m5": "on_track",
    },
    "issues_solved": ["i6"],
    "todos_created": ["t30"],
    "attendee_ids": ["u1", "u2", "u3", "u4", "u5"],
    "rating": 8.3,
}


def test_reconstruct_seeded_mt1():
    with SessionLocal() as db:
        meeting = db.get(Meeting, "mt1")
        summary = build_meeting_summary(db, meeting)

    assert summary == EXPECTED_MT1


def test_reconstruct_seeded_mt2():
    with SessionLocal() as db:
        meeting = db.get(Meeting, "mt2")
        summary = build_meeting_summary(db, meeting)

    assert summary == EXPECTED_MT2


def test_historical_snapshots_are_persisted():
    with SessionLocal() as db:
        snapshots = db.scalars(
            select(MeetingSnapshot)
        ).all()

    assert {s.meeting_id for s in snapshots} == {
        "mt1",
        "mt2",
    }


def test_mt1_snapshot_matches_expected():
    with SessionLocal() as db:
        summary = get_meeting_summary(db, "mt1")

    assert summary == EXPECTED_MT1


def test_mt2_snapshot_matches_expected():
    with SessionLocal() as db:
        summary = get_meeting_summary(db, "mt2")

    assert summary == EXPECTED_MT2


def test_snapshot_shape_matches_readme():
    required_fields = {
        "scorecard_week",
        "measurable_status",
        "issues_solved",
        "todos_created",
        "attendee_ids",
        "rating",
    }

    with SessionLocal() as db:
        for meeting_id in ["mt1", "mt2"]:
            summary = get_meeting_summary(db, meeting_id)

            assert set(summary.keys()) == required_fields

            for field in [
                "issues_solved",
                "todos_created",
                "attendee_ids",
            ]:
                assert summary[field] == sorted(summary[field])


def test_no_snapshot_for_unknown_meeting():
    import pytest

    with SessionLocal() as db:
        with pytest.raises(
            ValueError,
            match="Unknown meeting",
        ):
            get_meeting_summary(db, "missing_meeting")
