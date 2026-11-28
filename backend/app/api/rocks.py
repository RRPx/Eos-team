
from datetime import date
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import (
    DbSession,
    ReadableTeam,
)
from app.models import Milestone, Rock
from app.rules.clock import app_now
from app.services.team_rules import calculate_team_rules


router = APIRouter(
    prefix="/api/teams/{team_id}",
    tags=["Rocks"],
)

COMPANY_TIMEZONE = ZoneInfo("America/Chicago")


# ============================================================
# Response schemas
# ============================================================

class MilestoneResponse(BaseModel):
    id: str
    title: str
    due_date: date
    done: bool


class RockResponse(BaseModel):
    id: str
    title: str
    owner_id: str
    quarter: str
    seeded_status: str
    status: str
    progress_percent: int
    milestones: list[MilestoneResponse]


class RocksResponse(BaseModel):
    team_id: str
    quarter: str
    rocks: list[RockResponse]


# ============================================================
# Current quarter
# ============================================================

def current_quarter(now) -> str:
    """
    Calendar quarter in the company's time zone.

    APP_NOW is an aware UTC datetime.
    """
    local_date = now.astimezone(
        COMPANY_TIMEZONE
    ).date()

    quarter_number = (
        (local_date.month - 1) // 3
    ) + 1

    return (
        f"{local_date.year}-Q{quarter_number}"
    )


# ============================================================
# GET /api/teams/{team_id}/rocks
# ============================================================

@router.get(
    "/rocks",
    response_model=RocksResponse,
)
def get_team_rocks(
    team: ReadableTeam,
    db: DbSession,
):
    now = app_now()
    quarter = current_quarter(now)

    # 1. Fetch only this team's current-quarter Rocks.
    rocks = db.scalars(
        select(Rock)
        .where(
            Rock.team_id == team.id,
            Rock.quarter == quarter,
        )
        .order_by(Rock.id)
    ).all()

    if not rocks:
        return RocksResponse(
            team_id=team.id,
            quarter=quarter,
            rocks=[],
        )

    rock_ids = [rock.id for rock in rocks]

    # 2. Fetch all Milestones in one query.
    milestones = db.scalars(
        select(Milestone)
        .where(
            Milestone.rock_id.in_(rock_ids)
        )
        .order_by(
            Milestone.due_date,
            Milestone.id,
        )
    ).all()

    milestones_by_rock = {
        rock_id: [] for rock_id in rock_ids
    }

    for milestone in milestones:
        milestones_by_rock[
            milestone.rock_id
        ].append(milestone)

    # 3. Use the existing verified business rules.
    team_rules = calculate_team_rules(
        db,
        team.id,
        now,
    )

    rock_summaries = team_rules["rocks"]

    # 4. Build the API response.
    result = []

    for rock in rocks:
        summary = rock_summaries[rock.id]

        result.append(
            RockResponse(
                id=rock.id,
                title=rock.title,
                owner_id=rock.owner_id,
                quarter=rock.quarter,
                seeded_status=rock.status,
                status=summary["status"],
                progress_percent=summary[
                    "progress_percent"
                ],
                milestones=[
                    MilestoneResponse(
                        id=milestone.id,
                        title=milestone.title,
                        due_date=milestone.due_date,
                        done=milestone.done,
                    )
                    for milestone
                    in milestones_by_rock[rock.id]
                ],
            )
        )

    return RocksResponse(
        team_id=team.id,
        quarter=quarter,
        rocks=result,
    )
