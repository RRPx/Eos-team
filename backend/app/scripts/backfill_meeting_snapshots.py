
import json

from sqlalchemy import select

from app.db.session import SessionLocal
from app.models import Meeting, MeetingSnapshot
from app.rules.clock import app_now
from app.services.meeting_summaries import (
    build_meeting_summary,
)


def main():
    inserted = 0
    skipped = 0

    with SessionLocal.begin() as db:
        ended_meetings = db.scalars(
            select(Meeting)
            .where(Meeting.ended_at.is_not(None))
            .order_by(Meeting.id)
        ).all()

        for meeting in ended_meetings:
            existing = db.get(
                MeetingSnapshot,
                meeting.id,
            )

            if existing is not None:
                print(f"{meeting.id}: existing snapshot")
                skipped += 1
                continue

            summary = build_meeting_summary(
                db,
                meeting,
            )

            db.add(
                MeetingSnapshot(
                    meeting_id=meeting.id,
                    captured_at=app_now(),
                    summary=summary,
                )
            )

            print(f"\n{meeting.id}:")
            print(json.dumps(summary, indent=2))

            inserted += 1

    print()
    print(f"Snapshots inserted: {inserted}")
    print(f"Snapshots skipped: {skipped}")


if __name__ == "__main__":
    main()
