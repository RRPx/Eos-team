
from collections import defaultdict

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import (
    Rock,
    Milestone,
    Issue,
    Meeting,
    MeetingRating,
)
from app.rules.clock import app_now
from app.rules.rocks import rock_summary
from app.rules.issues import issue_order_ids
from app.rules.meetings import meeting_rating_average


def main():
    now = app_now()

    with SessionLocal() as db:
        rocks = db.scalars(
            select(Rock).order_by(Rock.id)
        ).all()

        milestones = db.scalars(
            select(Milestone)
        ).all()

        issues = db.scalars(
            select(Issue)
        ).all()

        meetings = db.scalars(
            select(Meeting)
            .where(Meeting.ended_at.is_not(None))
            .order_by(Meeting.id)
        ).all()

        ratings = db.scalars(
            select(MeetingRating)
        ).all()

        # Group Milestones by Rock ID.
        milestones_by_rock = defaultdict(list)

        for milestone in milestones:
            milestones_by_rock[milestone.rock_id].append(
                milestone
            )

        # Calculate every Rock.
        rock_results = {}

        for rock in rocks:
            rock_results[rock.id] = rock_summary(
                rock,
                milestones_by_rock[rock.id],
                now,
            )

        print("ROCK RESULTS")
        for rock_id, result in rock_results.items():
            print(rock_id, result)

        expected_rocks = {
            "r1": ("on_track", 33),
            "r2": ("off_track", 13),
            "r3": ("complete", 100),
            "r4": ("off_track", 0),
            "r5": ("on_track", 0),
            "r6": ("on_track", 0),
            "r7": ("on_track", 0),
        }

        assert set(rock_results) == set(expected_rocks)

        for rock_id, (status, progress) in expected_rocks.items():
            assert rock_results[rock_id] == {
                "status": status,
                "progress_percent": progress,
            }

        # Calculate Issue ordering per team.
        print("\nISSUE ORDER")

        issue_results = {}

        for team_id in [
            "team_lead",
            "team_sales",
            "team_ops",
        ]:
            team_issues = [
                issue for issue in issues
                if issue.team_id == team_id
            ]

            ordered_ids = issue_order_ids(team_issues)
            issue_results[team_id] = ordered_ids

            print(team_id, ordered_ids)

        assert issue_results == {
            "team_lead": ["i2", "i1", "i5", "i3", "i4"],
            "team_sales": ["i8"],
            "team_ops": ["i9"],
        }

        # Group submitted ratings by meeting.
        ratings_by_meeting = defaultdict(list)

        for rating in ratings:
            ratings_by_meeting[rating.meeting_id].append(
                rating.rating
            )

        print("\nMEETING RATINGS")

        meeting_results = {}

        for meeting in meetings:
            average = meeting_rating_average(
                ratings_by_meeting[meeting.id]
            )

            meeting_results[meeting.id] = average

            print(meeting.id, average)

        assert meeting_results == {
            "mt1": 8.0,
            "mt2": 8.3,
        }

    print("\nAll Step 4C seeded checks passed!")


if __name__ == "__main__":
    main()
