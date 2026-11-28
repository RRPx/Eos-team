
from datetime import date, datetime, timedelta
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.api.csrf import require_csrf
from app.api.dependencies import (
    DbSession,
    ReadableTeam,
    WritableTeam,
)
from app.models import (
    Issue,
    Meeting,
    TeamMembership,
    Todo,
    User,
)
from app.rules.clock import app_now, company_today
from app.rules.todos import is_overdue


router = APIRouter(
    prefix="/api/teams/{team_id}",
    tags=["To-Dos"],
)

CsrfRequired = Annotated[None, Depends(require_csrf)]


class CreateTodoRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    owner_id: str = Field(min_length=1, max_length=50)

    model_config = {"extra": "forbid"}

    @field_validator("title")
    @classmethod
    def clean_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Title cannot be blank")
        return value


class TodoCompletionRequest(BaseModel):
    done: bool

    model_config = {"extra": "forbid"}


class TodoResponse(BaseModel):
    id: str
    team_id: str
    title: str
    owner_id: str
    due_date: date
    done_at: datetime | None
    created_at: datetime
    source_issue_id: str | None
    created_in_meeting_id: str | None
    overdue: bool


def todo_response(todo: Todo, now: datetime) -> dict:
    return {
        "id": todo.id,
        "team_id": todo.team_id,
        "title": todo.title,
        "owner_id": todo.owner_id,
        "due_date": todo.due_date,
        "done_at": todo.done_at,
        "created_at": todo.created_at,
        "source_issue_id": todo.source_issue_id,
        "created_in_meeting_id": todo.created_in_meeting_id,
        "overdue": is_overdue(todo, now),
    }


def ensure_eligible_owner(
    db,
    team,
    owner_id: str,
):
    owner = db.get(User, owner_id)

    if owner is None:
        raise HTTPException(
            status_code=422,
            detail="Unknown To-Do owner",
        )

    if owner.company_id != team.company_id:
        raise HTTPException(
            status_code=422,
            detail="Owner belongs to another company",
        )

    if owner.role == "observer":
        raise HTTPException(
            status_code=422,
            detail="Observers cannot own To-Dos",
        )

    if owner.role == "admin":
        return owner

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team.id,
            TeamMembership.user_id == owner.id,
        )
    )

    if membership is None:
        raise HTTPException(
            status_code=422,
            detail="Owner must belong to the team",
        )

    return owner


@router.get(
    "/todos",
    response_model=list[TodoResponse],
)
def list_todos(
    team: ReadableTeam,
    db: DbSession,
):
    todos = db.scalars(
        select(Todo)
        .where(Todo.team_id == team.id)
        .order_by(Todo.due_date, Todo.id)
    ).all()

    now = app_now()

    return [
        todo_response(todo, now)
        for todo in todos
    ]


@router.post(
    "/issues/{issue_id}/todos",
    response_model=TodoResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_todo_from_issue(
    team: WritableTeam,
    issue_id: str,
    payload: CreateTodoRequest,
    db: DbSession,
    _: CsrfRequired,
):
    issue = db.get(Issue, issue_id)

    if issue is None or issue.team_id != team.id:
        raise HTTPException(
            status_code=404,
            detail="Issue not found in this team",
        )

    ensure_eligible_owner(
        db, team, payload.owner_id
    )

    # Share the same meeting row lock used by meeting end and issue solve.
    # Meeting membership is captured at creation time, not reconstructed
    # from the assessment's fixed business clock.
    active_meeting = db.scalar(
        select(Meeting)
        .where(
            Meeting.team_id == team.id,
            Meeting.ended_at.is_(None),
        )
        .with_for_update()
    )

    now = app_now()

    # Seven calendar days in company time.
    due_date = company_today(now) + timedelta(days=7)

    todo = Todo(
        id=f"todo_{uuid4().hex}",
        team_id=team.id,
        title=payload.title,
        owner_id=payload.owner_id,
        due_date=due_date,
        done_at=None,
        created_at=now,
        source_issue_id=issue.id,
        created_in_meeting_id=(
            active_meeting.id if active_meeting is not None else None
        ),
    )

    try:
        db.add(todo)
        db.commit()
        db.refresh(todo)
    except Exception:
        db.rollback()
        raise

    return todo_response(todo, now)


@router.patch(
    "/todos/{todo_id}/completion",
    response_model=TodoResponse,
)
def set_todo_completion(
    team: WritableTeam,
    todo_id: str,
    payload: TodoCompletionRequest,
    db: DbSession,
    _: CsrfRequired,
):
    todo = db.get(Todo, todo_id)

    if todo is None or todo.team_id != team.id:
        raise HTTPException(
            status_code=404,
            detail="To-Do not found in this team",
        )

    now = app_now()

    try:
        if payload.done:
            # Preserve the original completion time
            # if the To-Do is already complete.
            if todo.done_at is None:
                todo.done_at = now
        else:
            todo.done_at = None

        db.commit()
        db.refresh(todo)
    except Exception:
        db.rollback()
        raise

    return todo_response(todo, now)
