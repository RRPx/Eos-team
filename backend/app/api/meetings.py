
"""
Level 10 Meeting REST API.

Business timestamps use APP_NOW.
Live section timers use a separately persisted UTC anchor.

Existing meeting authorization, CSRF protection, concurrency
rules, ratings, and historical snapshots are preserved.
"""

from datetime import datetime
from typing import Annotated
from uuid import uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status,
)
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.csrf import require_csrf
from app.api.dependencies import (
    CurrentUser,
    DbSession,
    ReadableTeam,
    WritableTeam,
)
from app.models import (
    Meeting,
    MeetingAttendee,
    MeetingRating,
    MeetingSnapshot,
    Issue,
    Team,
)
from app.rules.clock import app_now
from app.rules.meeting_timer import (
    SECTION_DURATIONS,
    live_now,
    section_timer,
)
from app.rules.meetings import meeting_rating_average
from app.services.meeting_summaries import (
    build_meeting_summary,
)


router = APIRouter(
    prefix="/api/teams/{team_id}/meetings",
    tags=["Meetings"],
)

CsrfRequired = Annotated[
    None,
    Depends(require_csrf),
]

SECTIONS = ("scorecard", "ids", "conclude")


class CurrentIssueInput(BaseModel):
    issue_id: str | None = Field(default=None, max_length=50)

    model_config = {"extra": "forbid"}


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=10)

    model_config = {"extra": "forbid"}


# ============================================================
# Database helpers
# ============================================================

def get_meeting_or_404(
    db: Session,
    team_id: str,
    meeting_id: str,
    *,
    lock: bool = False,
) -> Meeting:
    query = select(Meeting).where(
        Meeting.id == meeting_id,
        Meeting.team_id == team_id,
    )

    if lock:
        query = query.with_for_update()

    meeting = db.scalar(query)

    if meeting is None:
        raise HTTPException(
            status_code=404,
            detail="Meeting not found in this team",
        )

    return meeting


def get_active_meeting_for_team(
    db: Session,
    team_id: str,
) -> Meeting | None:
    return db.scalar(
        select(Meeting).where(
            Meeting.team_id == team_id,
            Meeting.ended_at.is_(None),
        )
    )


def require_active(meeting: Meeting) -> None:
    if meeting.ended_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Meeting has already ended",
        )


def require_facilitator(
    meeting: Meeting,
    user_id: str,
) -> None:
    if meeting.facilitator_id != user_id:
        raise HTTPException(
            status_code=403,
            detail=(
                "Only the facilitator can control "
                "this meeting"
            ),
        )


# ============================================================
# Live timer
# ============================================================

def get_timer_state(meeting: Meeting) -> dict:
    """
    Calculate timer data from the persisted live anchor.

    Existing seeded meetings and meetings created before
    this migration may have no live anchor.

    Never interpret their fixed APP_NOW timestamps as
    real-world elapsed time.
    """

    anchor = meeting.live_section_started_at

    if anchor is None:
        duration = SECTION_DURATIONS[meeting.section]

        return {
            "server_now": live_now(),
            "live_section_started_at": None,
            "section_duration_seconds": duration,
            "section_elapsed_seconds": 0,
            "section_remaining_seconds": duration,
            "is_overtime": False,
            "timer_initialized": False,
        }

    timer = section_timer(
        section=meeting.section,
        started_at=anchor,
        now=live_now(),
    )

    return {
        **timer,
        "live_section_started_at": anchor,
        "timer_initialized": True,
    }


# ============================================================
# Meeting response
# ============================================================

def build_meeting_state(
    db: Session,
    meeting: Meeting,
    user_id: str,
) -> dict:
    attendees = db.scalars(
        select(MeetingAttendee)
        .where(
            MeetingAttendee.meeting_id == meeting.id,
        )
        .order_by(MeetingAttendee.user_id)
    ).all()

    ratings = db.scalars(
        select(MeetingRating)
        .where(
            MeetingRating.meeting_id == meeting.id,
        )
        .order_by(MeetingRating.user_id)
    ).all()

    snapshot = None

    if meeting.ended_at is not None:
        snapshot = db.get(
            MeetingSnapshot,
            meeting.id,
        )

    timer = get_timer_state(meeting)

    return {
        "id": meeting.id,
        "team_id": meeting.team_id,
        "facilitator_id": meeting.facilitator_id,
        "section": meeting.section,
        "current_issue_id": meeting.current_issue_id,
        "started_at": meeting.started_at,
        "section_started_at": meeting.section_started_at,
        "ended_at": meeting.ended_at,
        **timer,
        "attendees": [
            {
                "user_id": attendee.user_id,
                "joined_at": attendee.joined_at,
            }
            for attendee in attendees
        ],
        "ratings": [
            {
                "user_id": rating.user_id,
                "rating": rating.rating,
            }
            for rating in ratings
        ],
        "rating_average": meeting_rating_average(
            rating.rating
            for rating in ratings
        ),
        "can_facilitate": (
            meeting.ended_at is None
            and meeting.facilitator_id == user_id
        ),
        "summary": (
            snapshot.summary
            if snapshot is not None
            else None
        ),
    }


# ============================================================
# GET: active meeting
# ============================================================

@router.get("/active")
def get_active_meeting(
    team: ReadableTeam,
    user: CurrentUser,
    db: DbSession,
):
    meeting = get_active_meeting_for_team(
        db,
        team.id,
    )

    if meeting is None:
        return None

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# GET: completed meeting history (team-scoped)
# ============================================================

@router.get("/history")
def list_completed_meetings(
    team: ReadableTeam,
    user: CurrentUser,
    db: DbSession,
    limit: int = 50,
):
    """Return up to 100 completed meetings for this team.

    This is deliberately read-only. Historical snapshots are
    returned as persisted, never recalculated or modified.
    The secondary sort guarantees a stable order when fixed
    assessment timestamps are equal.
    """
    if not 1 <= limit <= 100:
        raise HTTPException(
            status_code=422,
            detail="limit must be between 1 and 100",
        )

    meetings = db.scalars(
        select(Meeting)
        .where(
            Meeting.team_id == team.id,
            Meeting.ended_at.is_not(None),
        )
        .order_by(Meeting.ended_at.desc(), Meeting.id.desc())
        .limit(limit)
    ).all()

    return [
        build_meeting_state(db, meeting, user.id)
        for meeting in meetings
    ]


# ============================================================
# GET: specific meeting
# ============================================================

@router.get("/{meeting_id}")
def get_meeting(
    team: ReadableTeam,
    meeting_id: str,
    user: CurrentUser,
    db: DbSession,
):
    meeting = get_meeting_or_404(
        db,
        team.id,
        meeting_id,
    )

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# POST: start meeting
# ============================================================

@router.post(
    "/start",
    status_code=status.HTTP_201_CREATED,
)
def start_meeting(
    team: WritableTeam,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    # Serialize concurrent meeting starts for this team.
    db.execute(
        select(Team)
        .where(Team.id == team.id)
        .with_for_update()
    ).scalar_one()

    existing = get_active_meeting_for_team(
        db,
        team.id,
    )

    if existing is not None:
        raise HTTPException(
            status_code=409,
            detail=(
                "An active meeting already exists "
                "for this team"
            ),
        )

    business_now = app_now()
    timer_now = live_now()

    meeting = Meeting(
        id=f"meeting_{uuid4().hex}",
        team_id=team.id,
        facilitator_id=user.id,
        section="scorecard",
        started_at=business_now,
        section_started_at=business_now,
        live_section_started_at=timer_now,
        ended_at=None,
    )

    db.add(meeting)

    db.add(
        MeetingAttendee(
            meeting_id=meeting.id,
            user_id=user.id,
            joined_at=business_now,
        )
    )

    try:
        db.commit()
    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail=(
                "An active meeting already exists "
                "for this team"
            ),
        ) from None

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# POST: join meeting
# ============================================================

@router.post("/{meeting_id}/join")
def join_meeting(
    team: ReadableTeam,
    meeting_id: str,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    meeting = get_meeting_or_404(
        db,
        team.id,
        meeting_id,
        lock=True,
    )

    require_active(meeting)

    existing = db.get(
        MeetingAttendee,
        (meeting.id, user.id),
    )

    if existing is None:
        db.add(
            MeetingAttendee(
                meeting_id=meeting.id,
                user_id=user.id,
                joined_at=app_now(),
            )
        )

        db.commit()

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# POST: advance meeting section
# ============================================================

@router.post("/{meeting_id}/advance")
def advance_meeting(
    team: WritableTeam,
    meeting_id: str,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    meeting = get_meeting_or_404(
        db,
        team.id,
        meeting_id,
        lock=True,
    )

    require_active(meeting)
    require_facilitator(meeting, user.id)

    current_index = SECTIONS.index(
        meeting.section
    )

    if current_index == len(SECTIONS) - 1:
        raise HTTPException(
            status_code=409,
            detail=(
                "Conclude is the final section. "
                "End the meeting instead."
            ),
        )

    meeting.section = SECTIONS[
        current_index + 1
    ]

    # Stop focusing an Issue when the meeting leaves IDS.
    if meeting.section == "conclude":
        meeting.current_issue_id = None

    # Preserve the deterministic assessment timestamp.
    meeting.section_started_at = app_now()

    # Start a fresh, real-time timer for the new section.
    meeting.live_section_started_at = live_now()

    db.commit()

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# PUT: facilitator selects currently discussed Issue
# ============================================================

@router.put("/{meeting_id}/current-issue")
def set_current_issue(
    team: WritableTeam,
    meeting_id: str,
    payload: CurrentIssueInput,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    meeting = get_meeting_or_404(
        db, team.id, meeting_id, lock=True
    )
    require_active(meeting)
    require_facilitator(meeting, user.id)

    if meeting.section != "ids":
        raise HTTPException(
            status_code=409,
            detail="Shared Issue focus is only available during IDS",
        )

    if payload.issue_id is not None:
        issue = db.scalar(
            select(Issue).where(
                Issue.id == payload.issue_id,
                Issue.team_id == team.id,
            )
        )
        if issue is None:
            raise HTTPException(
                status_code=404,
                detail="Issue not found in this team",
            )

    meeting.current_issue_id = payload.issue_id
    db.commit()
    return build_meeting_state(db, meeting, user.id)


# ============================================================
# PUT: submit or update meeting rating
# ============================================================

@router.put("/{meeting_id}/rating")
def rate_meeting(
    team: WritableTeam,
    meeting_id: str,
    payload: RatingInput,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    meeting = get_meeting_or_404(
        db,
        team.id,
        meeting_id,
        lock=True,
    )

    require_active(meeting)

    if meeting.section != "conclude":
        raise HTTPException(
            status_code=409,
            detail=(
                "Ratings are only available "
                "during Conclude"
            ),
        )

    attendee = db.get(
        MeetingAttendee,
        (meeting.id, user.id),
    )

    if attendee is None:
        raise HTTPException(
            status_code=403,
            detail="Join the meeting before rating",
        )

    rating = db.get(
        MeetingRating,
        (meeting.id, user.id),
    )

    if rating is None:
        rating = MeetingRating(
            meeting_id=meeting.id,
            user_id=user.id,
            rating=payload.rating,
        )

        db.add(rating)
    else:
        rating.rating = payload.rating

    db.commit()

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )


# ============================================================
# POST: end meeting and capture history
# ============================================================

@router.post("/{meeting_id}/end")
def end_meeting(
    team: WritableTeam,
    meeting_id: str,
    user: CurrentUser,
    db: DbSession,
    _: CsrfRequired,
):
    meeting = get_meeting_or_404(
        db,
        team.id,
        meeting_id,
        lock=True,
    )

    require_active(meeting)
    require_facilitator(meeting, user.id)

    business_now = app_now()

    meeting.ended_at = business_now

    # The snapshot service uses business timestamps.
    # Do not substitute the real-time clock here.
    db.flush()

    summary = build_meeting_summary(
        db,
        meeting,
    )

    db.add(
        MeetingSnapshot(
            meeting_id=meeting.id,
            captured_at=business_now,
            summary=summary,
        )
    )

    db.commit()

    return build_meeting_state(
        db,
        meeting,
        user.id,
    )
