
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import (
    CurrentUser,
    DbSession,
    ReadableTeam,
)
from app.models import Team, TeamMembership
from app.rules.clock import app_now
from app.services.team_rules import calculate_team_rules

from fastapi import Depends

from app.api.dependencies import WritableTeam
from app.api.csrf import require_csrf


router = APIRouter(prefix="/api/teams", tags=["Teams"])


class TeamResponse(BaseModel):
    id: str
    name: str

    model_config = {"from_attributes": True}


@router.get("", response_model=list[TeamResponse])
def list_accessible_teams(
    db: DbSession,
    user: CurrentUser,
):
    query = select(Team).where(
        Team.company_id == user.company_id
    )

    if user.role != "admin":
        query = query.join(
            TeamMembership,
            TeamMembership.team_id == Team.id,
        ).where(
            TeamMembership.user_id == user.id
        )

    return db.scalars(
        query.order_by(Team.name)
    ).all()


@router.get("/{team_id}", response_model=TeamResponse)
def get_team(team: ReadableTeam):
    return team


@router.get("/{team_id}/rules")
def get_team_rules(
    team: ReadableTeam,
    db: DbSession,
):
    return calculate_team_rules(
        db=db,
        team_id=team.id,
        now=app_now(),
    )

@router.post("/{team_id}/write-check")
def check_team_write_permission(
    team: WritableTeam,
    _: Annotated[None, Depends(require_csrf)],
):
    """
    Temporary security-verification endpoint.

    Does not modify any database records.
    """
    return {
        "authorized": True,
        "team_id": team.id,
    }