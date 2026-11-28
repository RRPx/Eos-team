
from datetime import date
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import or_, select

from app.api.dependencies import (
    CurrentUser,
    DbSession,
    ReadableTeam,
)
from app.models import TeamMembership, User
from app.rules.clock import (
    app_now,
    current_week_start,
    last_closed_week_start,
)
from app.services.team_rules import calculate_team_rules


router = APIRouter(
    prefix="/api/teams/{team_id}",
    tags=["Team Context"],
)


# ============================================================
# Response schemas
# ============================================================

class TeamUserResponse(BaseModel):
    id: str
    name: str
    role: str
    is_team_member: bool
    can_own: bool


class TeamSummaryResponse(BaseModel):
    current_week_start: date
    last_closed_week_start: date

    todo_completion: dict[str, Any] | None
    overdue_todo_ids: list[str]
    issue_order: list[str]


class TeamContextResponse(BaseModel):
    team_id: str
    can_write: bool

    users: list[TeamUserResponse]
    eligible_owners: list[TeamUserResponse]

    summary: TeamSummaryResponse


# ============================================================
# GET /api/teams/{team_id}/context
# ============================================================

@router.get(
    "/context",
    response_model=TeamContextResponse,
)
def get_team_context(
    team: ReadableTeam,
    user: CurrentUser,
    db: DbSession,
):
    """
    Return metadata needed by the Team Page.

    The server determines:
      - who can write
      - who may own a new To-Do
      - the last closed week's completion
      - overdue To-Do IDs
      - current unsolved Issue order
    """

    now = app_now()

    # --------------------------------------------------------
    # 1. Load explicit team memberships
    # --------------------------------------------------------

    membership_ids = set(
        db.scalars(
            select(TeamMembership.user_id).where(
                TeamMembership.team_id == team.id
            )
        ).all()
    )

    # Include:
    #   - company Admins, even without explicit membership
    #   - users who belong to this team
    #
    # Do not expose members of unrelated teams.
    team_users = db.scalars(
        select(User)
        .where(
            User.company_id == team.company_id,
            or_(
                User.role == "admin",
                User.id.in_(membership_ids),
            ),
        )
        .order_by(User.name, User.id)
    ).all()

    # --------------------------------------------------------
    # 2. Determine ownership eligibility
    # --------------------------------------------------------

    users = []

    for member in team_users:
        is_member = member.id in membership_ids

        can_own = (
            member.role == "admin"
            or (
                member.role == "team_member"
                and is_member
            )
        )

        users.append(
            TeamUserResponse(
                id=member.id,
                name=member.name,
                role=member.role,
                is_team_member=is_member,
                can_own=can_own,
            )
        )

    eligible_owners = [
        member
        for member in users
        if member.can_own
    ]

    # --------------------------------------------------------
    # 3. Reuse verified Team Rules
    # --------------------------------------------------------

    rules = calculate_team_rules(
        db,
        team.id,
        now,
    )

    current_week = current_week_start(now)
    last_closed_week = last_closed_week_start(now)

    last_closed_key = last_closed_week.isoformat()

    completion = rules["todo_completion"].get(
        last_closed_key
    )

    # --------------------------------------------------------
    # 4. Return frontend-ready metadata
    # --------------------------------------------------------

    return TeamContextResponse(
        team_id=team.id,
        can_write=user.role in {
            "admin",
            "team_member",
        },
        users=users,
        eligible_owners=eligible_owners,
        summary=TeamSummaryResponse(
            current_week_start=current_week,
            last_closed_week_start=last_closed_week,
            todo_completion=completion,
            overdue_todo_ids=rules[
                "overdue_todos"
            ],
            issue_order=rules["issue_order"],
        ),
    )
