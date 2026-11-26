
from collections import defaultdict

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Meeting, MeetingRating
from app.rules.meetings import meeting_rating_average


def test_seeded_ended_meeting_ratings():
    with SessionLocal() as db:
        meetings = db.scalars(
            select(Meeting)
            .where(Meeting.ended_at.is_not(None))
        ).all()

        ratings = db.scalars(
            select(MeetingRating)
        ).all()

    by_meeting = defaultdict(list)

    for rating in ratings:
        by_meeting[rating.meeting_id].append(
            rating.rating
        )

    results = {
        meeting.id: meeting_rating_average(
            by_meeting[meeting.id]
        )
        for meeting in meetings
    }

    assert results == {
        "mt1": 8.0,
        "mt2": 8.3,
    }
