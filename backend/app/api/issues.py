
from datetime import date, datetime
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from pydantic import (
    BaseModel,
    Field,
    field_validator,
)
from sqlalchemy import select, update

from app.api.csrf import require_csrf
from app.api.dependencies import (
    CurrentUser,
    DbSession,
    ReadableTeam,
    WritableTeam,
)
from app.models import Issue, Meeting
from app.rules.clock import app_now
from app.rules.issues import ordered_unsolved_issues


router = APIRouter(
    prefix="/api/teams/{team_id}/issues",
    tags=["Issues"],
)

CsrfRequired = Annotated[None, Depends(require_csrf)]


# ============================================================
# Schemas
# ============================================================

class CreateIssueRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    priority: int | None = Field(
        default=None,
        ge=1,
        le=5,
    )

    model_config = {"extra": "forbid"}

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value


class UpdatePriorityRequest(BaseModel):
    priority: int | None = Field(
        ...,
        ge=1,
        le=5,
    )

    model_config = {"extra": "forbid"}


class SolveIssueRequest(BaseModel):
    note: str = Field(min_length=1)

    model_config = {"extra": "forbid"}

    @field_validator("note")
    @classmethod
    def clean_note(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError(
                "Resolution note cannot be blank"
            )
        return value


class IssueResponse(BaseModel):
    id: str
    team_id: str
    title: str
    owner_id: str
    priority: int | None
    created_at: datetime
    solved_at: datetime | None
    resolution_note: str | None
    source_measurable_id: str | None
    source_week_start: date | None

    model_config = {"from_attributes": True}


# ============================================================
# Helpers
# ============================================================

def find_team_issue(db, team_id: str, issue_id: str):
    issue = db.get(Issue, issue_id)

    if issue is None or issue.team_id != team_id:
        raise HTTPException(
            status_code=404,
            detail="Issue not found in this team",
        )
    return issue


def raise_missing_or_solved(db, team_id, issue_id):
    """
    Distinguish inaccessible/nonexistent Issues
    from Issues that are already solved.
    """
    exists = db.scalar(
        select(Issue.id).where(
            Issue.id == issue_id,
            Issue.team_id == team_id,
        )
    )

    if exists is None:
        raise HTTPException(
            status_code=404,
            detail="Issue not found in this team",
        )

    raise HTTPException(
        status_code=409,
        detail="Issue is already solved",
    )


# ============================================================
# GET /issues
# ============================================================

@router.get(
    "",
    response_model=list[IssueResponse],
)
def list_issues(
    team: ReadableTeam,
    db: DbSession,
    solved: bool = Query(default=False),
):
    issues = db.scalars(
        select(Issue).where(
            Issue.team_id == team.id,
            (
                Issue.solved_at.is_not(None)
                if solved
                else Issue.solved_at.is_(None)
            ),
        )
    ).all()

    if solved:
        return sorted(
            issues,
            key=lambda issue: (
                issue.solved_at,
                issue.id,
            ),
            reverse=True,
        )

    return ordered_unsolved_issues(issues)


# ============================================================
# POST /issues
# ============================================================

@router.post(
    "",
    response_model=IssueResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_issue(
    team: WritableTeam,
    user: CurrentUser,
    db: DbSession,
    payload: CreateIssueRequest,
    _: CsrfRequired,
):
    issue = Issue(
        id=f"issue_{uuid4().hex}",
        team_id=team.id,
        title=payload.title,
        owner_id=user.id,
        priority=payload.priority,
        created_at=app_now(),
        solved_at=None,
        resolution_note=None,
        source_measurable_id=None,
        source_week_start=None,
    )

    try:
        db.add(issue)
        db.commit()
        db.refresh(issue)
    except Exception:
        db.rollback()
        raise

    return issue


# ============================================================
# PATCH /issues/{issue_id}/priority
# Atomic conditional update
# ============================================================

@router.patch(
    "/{issue_id}/priority",
    response_model=IssueResponse,
)
def change_issue_priority(
    team: WritableTeam,
    issue_id: str,
    payload: UpdatePriorityRequest,
    db: DbSession,
    _: CsrfRequired,
):
    """
    Update the priority only while unsolved.

    Prevent a concurrent solve from being followed
    by an unauthorized state transition.
    """
    # Lock the team's active meeting before solving. Ending a meeting
    # locks that same row, ensuring summary capture and issue solving
    # cannot race past each other. This works despite fixed APP_NOW.
    active_meeting = db.scalar(
        select(Meeting)
        .where(
            Meeting.team_id == team.id,
            Meeting.ended_at.is_(None),
        )
        .with_for_update()
    )

    statement = (
        update(Issue)
        .where(
            Issue.id == issue_id,
            Issue.team_id == team.id,
            Issue.solved_at.is_(None),
        )
        .values(priority=payload.priority)
        .returning(Issue.id)
    )

    try:
        updated_id = db.execute(
            statement
        ).scalar_one_or_none()

        if updated_id is None:
            raise_missing_or_solved(
                db,
                team.id,
                issue_id,
            )

        db.commit()

        return db.get(Issue, updated_id)

    except Exception:
        db.rollback()
        raise


# ============================================================
# POST /issues/{issue_id}/solve
# Atomic conditional update
# ============================================================

@router.post(
    "/{issue_id}/solve",
    response_model=IssueResponse,
)
def solve_issue(
    team: WritableTeam,
    issue_id: str,
    payload: SolveIssueRequest,
    db: DbSession,
    _: CsrfRequired,
):
    """
    Only one concurrent request can solve an Issue.

    The winning resolution note and timestamp
    cannot be overwritten by another solver.
    """
    # Lock the team's active meeting before solving. Ending a meeting
    # locks that same row, ensuring summary capture and issue solving
    # cannot race past each other. This works despite fixed APP_NOW.
    active_meeting = db.scalar(
        select(Meeting)
        .where(
            Meeting.team_id == team.id,
            Meeting.ended_at.is_(None),
        )
        .with_for_update()
    )

    statement = (
        update(Issue)
        .where(
            Issue.id == issue_id,
            Issue.team_id == team.id,
            Issue.solved_at.is_(None),
        )
        .values(
            solved_at=app_now(),
            resolution_note=payload.note,
            solved_in_meeting_id=(
                active_meeting.id if active_meeting is not None else None
            ),
        )
        .returning(Issue.id)
    )

    try:
        updated_id = db.execute(
            statement
        ).scalar_one_or_none()

        if updated_id is None:
            raise_missing_or_solved(
                db,
                team.id,
                issue_id,
            )

        db.commit()

        return db.get(Issue, updated_id)

    except Exception:
        db.rollback()
        raise
