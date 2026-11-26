
from dataclasses import dataclass
from datetime import date, datetime, timezone

import pytest

from app.rules.rocks import (
    rock_status,
    rock_progress,
    rock_summary,
)


NOW = datetime(
    2026, 11, 11, 15, 0,
    tzinfo=timezone.utc,
)


@dataclass
class FakeRock:
    status: str


@dataclass
class FakeMilestone:
    due_date: date
    done: bool = False


def test_milestone_due_today_is_not_overdue():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 11, 11), False)
    ]

    assert rock_status(rock, milestones, NOW) == "on_track"


def test_unfinished_past_due_milestone():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 11, 10), False)
    ]

    assert rock_status(rock, milestones, NOW) == "off_track"


def test_completed_past_due_milestone():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 11, 10), True)
    ]

    assert rock_status(rock, milestones, NOW) == "on_track"


def test_seeded_off_track_status():
    assert rock_status(
        FakeRock("off_track"), [], NOW
    ) == "off_track"


def test_complete_status_has_precedence():
    rock = FakeRock("complete")
    milestones = [
        FakeMilestone(date(2026, 11, 1), False)
    ]

    assert rock_status(rock, milestones, NOW) == "complete"


def test_no_milestones_on_track():
    rock = FakeRock("on_track")

    assert rock_status(rock, [], NOW) == "on_track"
    assert rock_progress(rock, []) == 0


def test_no_milestones_complete():
    rock = FakeRock("complete")

    assert rock_progress(rock, []) == 100


def test_progress_one_of_three():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 10, 15), True),
        FakeMilestone(date(2026, 11, 11), False),
        FakeMilestone(date(2026, 12, 1), False),
    ]

    assert rock_progress(rock, milestones) == 33


def test_progress_half_up_at_12_point_5():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 10, 10), True),
    ] + [
        FakeMilestone(date(2026, 12, 20), False)
        for _ in range(7)
    ]

    assert rock_progress(rock, milestones) == 13


def test_summary_shape():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 11, 10), False)
    ]

    assert rock_summary(rock, milestones, NOW) == {
        "status": "off_track",
        "progress_percent": 0,
    }


def test_status_changes_with_app_now():
    rock = FakeRock("on_track")
    milestones = [
        FakeMilestone(date(2026, 11, 11), False)
    ]

    tomorrow = datetime(
        2026, 11, 12, 15, 0,
        tzinfo=timezone.utc,
    )

    assert rock_status(rock, milestones, NOW) == "on_track"
    assert rock_status(rock, milestones, tomorrow) == "off_track"


def test_invalid_seeded_status_rejected():
    with pytest.raises(ValueError):
        rock_status(FakeRock("unknown"), [], NOW)


def test_r1_status_across_app_now_dates():
    rock = FakeRock("on_track")

    milestones = [
        FakeMilestone(date(2026, 10, 15), True),
        FakeMilestone(date(2026, 11, 11), False),
        FakeMilestone(date(2026, 12, 1), False),
    ]

    nov_11 = datetime(
        2026, 11, 11, 15, 0,
        tzinfo=timezone.utc,
    )

    nov_12 = datetime(
        2026, 11, 12, 15, 0,
        tzinfo=timezone.utc,
    )

    assert rock_summary(rock, milestones, nov_11) == {
        "status": "on_track",
        "progress_percent": 33,
    }

    assert rock_summary(rock, milestones, nov_12) == {
        "status": "off_track",
        "progress_percent": 33,
    }

