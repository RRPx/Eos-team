
from datetime import date
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Response,
    status,
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.csrf import require_csrf
from app.api.dependencies import (
    CurrentUser,
    DbSession,
    WritableTeam,
)
from app.api.issues import IssueResponse
from app.models import Issue, Measurable, Score
from app.rules.clock import app_now, scorecard_weeks
from app.rules.measurables import measurable_status


router = APIRouter(
    prefix="/api/teams/{team_id}/measurables",
    tags=["Scorecard"],
)

CsrfRequired = Annotated[None, Depends(require_csrf)]


def find_unsolved_linked_issue(
    db,
    measurable_id: str,
    week_start: date,
) -> Issue | None:
    return db.scalar(
        select(Issue).where(
            Issue.source_measurable_id == measurable_id,
            Issue.source_week_start == week_start,
            Issue.solved_at.is_(None),
        )
    )


@router.post(
    "/{measurable_id}/scores/{week_start}/make-issue",
    response_model=IssueResponse,
)
def make_scorecard_issue(
    team: WritableTeam,
    measurable_id: str,
    week_start: date,
    response: Response,
    db: DbSession,
    user: CurrentUser,
    _: CsrfRequired,
):
    now = app_now()

    # 1. Verify the Measurable belongs to this team.
    measurable = db.get(Measurable, measurable_id)

    if measurable is None or measurable.team_id != team.id:
        raise HTTPException(
            status_code=404,
            detail="Measurable not found in this team",
        )

    # 2. Restrict actions to the visible Scorecard weeks.
    if week_start not in set(scorecard_weeks(now)):
        raise HTTPException(
            status_code=422,
            detail="Week is outside the 13-week Scorecard",
        )

    # 3. Reuse an existing unsolved Issue.
    existing = find_unsolved_linked_issue(
        db,
        measurable_id,
        week_start,
    )

    if existing is not None:
        return existing

    # 4. Check the actual Scorecard status.
    score_value = db.scalar(
        select(Score.value).where(
            Score.measurable_id == measurable_id,
            Score.week_start == week_start,
        )
    )

    calculated_status = measurable_status(
        score=score_value,
        goal=measurable.goal,
        week_start=week_start,
        now=now,
    )

    if calculated_status != "off_track":
        raise HTTPException(
            status_code=409,
            detail=(
                "Only an off-track Scorecard cell "
                "can create an Issue"
            ),
        )

    # 5. Construct a meaningful title.
    title = (
        f"{measurable.name}, "
        f"week of {week_start:%b} {week_start.day}"
    )

    issue_id = f"issue_{uuid4().hex}"

    # 6. Let PostgreSQL resolve simultaneous inserts.
    statement = (
        insert(Issue)
        .values(
            id=issue_id,
            team_id=team.id,
            title=title,
            owner_id=user.id,
            priority=None,
            created_at=now,
            solved_at=None,
            resolution_note=None,
            source_measurable_id=measurable_id,
            source_week_start=week_start,
        )
        .on_conflict_do_nothing()
        .returning(Issue.id)
    )

    try:
        inserted_id = db.execute(statement).scalar_one_or_none()

        if inserted_id is not None:
            # This request created the Issue.
            db.commit()

            created = db.get(Issue, inserted_id)

            response.status_code = (
                status.HTTP_201_CREATED
            )

            return created

        # Another request inserted the same linked Issue.
        # With PostgreSQL READ COMMITTED isolation,
        # this new SELECT can see the committed winner.
        existing = find_unsolved_linked_issue(
            db,
            measurable_id,
            week_start,
        )

        if existing is None:
            raise RuntimeError(
                "Issue conflict occurred but no "
                "matching unsolved Issue was found"
            )

        db.commit()

        response.status_code = status.HTTP_200_OK
        return existing

    except Exception:
        db.rollback()
        raise
