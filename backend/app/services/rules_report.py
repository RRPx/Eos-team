
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Team, Meeting
from app.services.team_rules import calculate_team_rules
from app.services.meeting_summaries import get_meeting_summary


def generate_rules_report(
    db: Session,
    now: datetime,
) -> dict:
    """
    Generate the complete assessment Rules Report.

    All business calculations are delegated to the
    existing shared rule services.

    This function does not modify the database.
    """

    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("APP_NOW must be timezone-aware")

    now_utc = now.astimezone(timezone.utc)

    # The README expects an ISO 8601 UTC timestamp.
    now_string = now_utc.isoformat().replace("+00:00", "Z")

    teams = db.scalars(
        select(Team).order_by(Team.id)
    ).all()

    report = {
        "now": now_string,
        "teams": {},
    }

    for team in teams:
        # Reuse our existing team calculations.
        team_data = calculate_team_rules(
            db=db,
            team_id=team.id,
            now=now_utc,
        )

        # Retrieve ended meetings for this team.
        ended_meetings = db.scalars(
            select(Meeting)
            .where(
                Meeting.team_id == team.id,
                Meeting.ended_at.is_not(None),
            )
            .order_by(Meeting.id)
        ).all()

        meeting_results = {}

        for meeting in ended_meetings:
            meeting_results[meeting.id] = (
                get_meeting_summary(db, meeting.id)
            )

        # Match the README structure exactly.
        report["teams"][team.id] = {
            "measurable_status": team_data[
                "measurable_status"
            ],
            "todo_completion": team_data[
                "todo_completion"
            ],
            "overdue_todos": team_data[
                "overdue_todos"
            ],
            "rocks": team_data["rocks"],
            "issue_order": team_data["issue_order"],
            "meetings": meeting_results,
        }

    return report
