
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.csrf import require_csrf
from app.api.dependencies import (
    DbSession,
    WritableTeam,
)
from app.models import Measurable, Score
from app.rules.clock import app_now, scorecard_weeks
from app.rules.measurables import measurable_status


router = APIRouter(
    prefix="/api/teams/{team_id}/measurables",
    tags=["Scorecard"],
)


class ScoreUpdateRequest(BaseModel):
    value: Decimal = Field(
        ...,
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    )

    model_config = {
        "extra": "forbid",
    }


class ScoreResponse(BaseModel):
    measurable_id: str
    week_start: date
    value: Decimal
    status: str


@router.put(
    "/{measurable_id}/scores/{week_start}",
    response_model=ScoreResponse,
)
def update_score(
    team: WritableTeam,
    measurable_id: str,
    week_start: date,
    payload: ScoreUpdateRequest,
    db: DbSession,
    _: Annotated[None, Depends(require_csrf)],
):
    """
    Insert or update one weekly Score.

    PostgreSQL enforces uniqueness through the
    composite primary key:
    (measurable_id, week_start).
    """

    now = app_now()

    # 1. Verify that the Measurable belongs
    #    to the already-authorized team.
    measurable = db.get(Measurable, measurable_id)

    if (
        measurable is None
        or measurable.team_id != team.id
    ):
        raise HTTPException(
            status_code=404,
            detail="Measurable not found in this team",
        )

    # 2. Accept only weeks in the visible
    #    13-week Scorecard window.
    allowed_weeks = set(scorecard_weeks(now))

    if week_start not in allowed_weeks:
        raise HTTPException(
            status_code=422,
            detail=(
                "week_start must be a Monday "
                "within the current 13-week Scorecard"
            ),
        )

    # 3. PostgreSQL UPSERT.
    stmt = insert(Score).values(
        measurable_id=measurable_id,
        week_start=week_start,
        value=payload.value,
    )

    stmt = stmt.on_conflict_do_update(
        index_elements=[
            Score.measurable_id,
            Score.week_start,
        ],
        set_={
            "value": stmt.excluded.value,
        },
    ).returning(Score.value)


    try:
        saved_value = db.execute(stmt).scalar_one()

        status = measurable_status(
            score=saved_value,
            goal=measurable.goal,
            week_start=week_start,
            now=now,
        )

        db.commit()

    except Exception:
        db.rollback()
        raise


    return ScoreResponse(
        measurable_id=measurable_id,
        week_start=week_start,
        value=saved_value,
        status=status,
    )
