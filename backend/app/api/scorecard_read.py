
from datetime import date
from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import (
    DbSession,
    ReadableTeam,
)
from app.models import (
    Issue,
    Measurable,
    Score,
)
from app.rules.clock import (
    app_now,
    scorecard_weeks,
)
from app.services.team_rules import (
    calculate_team_rules,
)


router = APIRouter(
    prefix="/api/teams/{team_id}",
    tags=["Scorecard"],
)


# ============================================================
# Response schemas
# ============================================================

class ScorecardCellResponse(BaseModel):
    week_start: date
    value: str | None
    status: str
    issue_id: str | None


class MeasurableResponse(BaseModel):
    id: str
    name: str
    owner_id: str
    unit: str
    goal: dict[str, Any]
    cells: list[ScorecardCellResponse]


class ScorecardResponse(BaseModel):
    team_id: str
    weeks: list[date]
    measurables: list[MeasurableResponse]


# ============================================================
# Read Scorecard
# ============================================================

@router.get(
    "/scorecard",
    response_model=ScorecardResponse,
)
def get_scorecard(
    team: ReadableTeam,
    db: DbSession,
):
    """
    Return the complete 13-week Scorecard.

    Uses calculate_team_rules() as the single
    source of truth for Measurable statuses.

    All database rows are fetched in batches.
    """

    now = app_now()

    weeks = sorted(scorecard_weeks(now))
    week_set = set(weeks)

    # 1. Query this team's Measurables.
    measurables = db.scalars(
        select(Measurable)
        .where(Measurable.team_id == team.id)
        .order_by(Measurable.id)
    ).all()

    measurable_ids = [
        measurable.id
        for measurable in measurables
    ]

    if not measurable_ids:
        return ScorecardResponse(
            team_id=team.id,
            weeks=weeks,
            measurables=[],
        )

    # 2. Fetch all Scores in one database query.
    scores = db.scalars(
        select(Score).where(
            Score.measurable_id.in_(measurable_ids),
            Score.week_start.in_(weeks),
        )
    ).all()

    score_lookup = {
        (score.measurable_id, score.week_start):
            score.value
        for score in scores
    }

    # 3. Fetch unsolved linked Issues in one query.
    issues = db.scalars(
        select(Issue).where(
            Issue.source_measurable_id.in_(
                measurable_ids
            ),
            Issue.source_week_start.in_(weeks),
            Issue.solved_at.is_(None),
        )
    ).all()

    issue_lookup = {
        (
            issue.source_measurable_id,
            issue.source_week_start,
        ): issue.id
        for issue in issues
    }

    # 4. Reuse the existing verified rules service.
    team_rules = calculate_team_rules(
        db,
        team.id,
        now,
    )

    status_lookup = team_rules[
        "measurable_status"
    ]

    # 5. Assemble the frontend-friendly response.
    result = []

    for measurable in measurables:
        weekly_statuses = status_lookup[
            measurable.id
        ]

        cells = []

        for week in weeks:
            value = score_lookup.get(
                (measurable.id, week)
            )

            cells.append(
                ScorecardCellResponse(
                    week_start=week,
                    value=(
                        str(value)
                        if value is not None
                        else None
                    ),
                    status=weekly_statuses[
                        week.isoformat()
                    ],
                    issue_id=issue_lookup.get(
                        (measurable.id, week)
                    ),
                )
            )

        result.append(
            MeasurableResponse(
                id=measurable.id,
                name=measurable.name,
                owner_id=measurable.owner_id,
                unit=measurable.unit,
                goal=measurable.goal,
                cells=cells,
            )
        )

    return ScorecardResponse(
        team_id=team.id,
        weeks=weeks,
        measurables=result,
    )
