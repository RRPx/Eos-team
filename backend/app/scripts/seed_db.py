
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy.dialects.postgresql import insert

from app.db.session import engine
from app.models import (
    Company,
    Team,
    User,
    TeamMembership,
    Measurable,
    Score,
    Rock,
    Milestone,
    Issue,
    Todo,
    Meeting,
    MeetingAttendee,
    MeetingRating,
)


SEED_PATH = (
    Path(__file__).resolve().parents[3]
    / "seed"
    / "seed.json"
)


def parse_datetime(value: str | None):
    """Convert an ISO timestamp into an aware UTC datetime."""
    if value is None:
        return None

    parsed = datetime.fromisoformat(
        value.replace("Z", "+00:00")
    )

    if parsed.tzinfo is None:
        raise ValueError(f"Timestamp lacks timezone: {value}")

    return parsed.astimezone(timezone.utc)


def parse_date(value: str):
    """Parse a company-local calendar date."""
    return date.fromisoformat(value)



def insert_missing(connection, model, rows):
    """Insert missing seed records and count actual inserts."""
    if not rows:
        return 0

    table = model.__table__

    primary_keys = [
        column.name
        for column in table.primary_key.columns
    ]

    statement = (
        insert(table)
        .values(rows)
        .on_conflict_do_nothing(
            index_elements=primary_keys
        )
        .returning(*table.primary_key.columns)
    )

    result = connection.execute(statement)

    return len(result.fetchall())



def seed_database():
    with SEED_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    counts = {}

    # A single transaction: all inserts succeed or none do.
    with engine.begin() as connection:

        def load(model, rows):
            count = insert_missing(connection, model, rows)
            counts[model.__tablename__] = count

        # 1. Company
        load(Company, [data["company"]])

        # 2. Teams and users
        load(
            Team,
            [
                {**team, "company_id": data["company"]["id"]}
                for team in data["teams"]
            ],
        )

        load(
            User,
            [
                {**user, "company_id": data["company"]["id"]}
                for user in data["users"]
            ],
        )

        # 3. Memberships and metrics
        load(TeamMembership, data["memberships"])

        load(Measurable, data["measurables"])

        load(
            Score,
            [
                {
                    "measurable_id": row["measurable_id"],
                    "week_start": parse_date(row["week_start"]),
                    "value": Decimal(str(row["value"])),
                }
                for row in data["scores"]
            ],
        )

        # 4. Rocks and milestones
        load(Rock, data["rocks"])

        load(
            Milestone,
            [
                {
                    **row,
                    "due_date": parse_date(row["due_date"]),
                }
                for row in data["milestones"]
            ],
        )

        # 5. Historical meetings
        load(
            Meeting,
            [
                {
                    "id": row["id"],
                    "team_id": row["team_id"],
                    "facilitator_id": row["facilitator_id"],
                    "section": "conclude",
                    "started_at": parse_datetime(
                        row["started_at"]
                    ),
                    "section_started_at": parse_datetime(
                        row["started_at"]
                    ),
                    "ended_at": parse_datetime(
                        row["ended_at"]
                    ),
                }
                for row in data["meetings"]
            ],
        )

        # 6. Meeting attendees
        load(
            MeetingAttendee,
            [
                {
                    "meeting_id": meeting["id"],
                    "user_id": user_id,
                    "joined_at": None,
                }
                for meeting in data["meetings"]
                for user_id in meeting["attendee_ids"]
            ],
        )

        # 7. Meeting ratings
        load(
            MeetingRating,
            [
                {
                    "meeting_id": meeting["id"],
                    "user_id": rating["user_id"],
                    "rating": rating["rating"],
                }
                for meeting in data["meetings"]
                for rating in meeting["ratings"]
            ],
        )

        # 8. Issues
        load(
            Issue,
            [
                {
                    "id": row["id"],
                    "team_id": row["team_id"],
                    "title": row["title"],
                    "owner_id": row["owner_id"],
                    "priority": row["priority"],
                    "created_at": parse_datetime(
                        row["created_at"]
                    ),
                    "solved_at": parse_datetime(
                        row["solved_at"]
                    ),
                    "resolution_note": row["resolution_note"],
                    "source_measurable_id": (
                        row["source"]["measurable_id"]
                        if row["source"] else None
                    ),
                    "source_week_start": (
                        parse_date(row["source"]["week_start"])
                        if row["source"] else None
                    ),
                }
                for row in data["issues"]
            ],
        )

        # 9. To-Dos
        load(
            Todo,
            [
                {
                    "id": row["id"],
                    "team_id": row["team_id"],
                    "title": row["title"],
                    "owner_id": row["owner_id"],
                    "due_date": parse_date(
                        row["due_date"]
                    ),
                    "done_at": parse_datetime(
                        row["done_at"]
                    ),
                    "created_at": parse_datetime(
                        row["created_at"]
                    ),
                    "source_issue_id": row["source_issue_id"],
                    "created_in_meeting_id": None,
                }
                for row in data["todos"]
            ],
        )

    print("Seed transaction completed successfully.")
    print()

    for table_name, count in counts.items():
        print(f"{table_name:24} +{count}")

    print()
    print(f"Total inserted: {sum(counts.values())}")


if __name__ == "__main__":
    seed_database()
