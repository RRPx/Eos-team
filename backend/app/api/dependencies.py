
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import (
    COOKIE_NAME,
    verify_session_token,
)
from app.db.session import get_db
from app.models import Team, TeamMembership, User


DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    request: Request,
    db: DbSession,
) -> User:
    token = request.cookies.get(COOKIE_NAME)

    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    user_id = verify_session_token(token)

    if user_id is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    user = db.get(User, user_id)

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session user not found",
        )

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_team_access(
    team_id: str,
    db: DbSession,
    user: CurrentUser,
) -> Team:
    team = db.get(Team, team_id)

    if team is None:
        raise HTTPException(
            status_code=404,
            detail="Team not found",
        )

    # Users cannot cross company boundaries.
    if team.company_id != user.company_id:
        raise HTTPException(
            status_code=403,
            detail="Team access denied",
        )

    # Admins have company-wide access.
    if user.role == "admin":
        return team

    membership = db.scalar(
        select(TeamMembership).where(
            TeamMembership.team_id == team_id,
            TeamMembership.user_id == user.id,
        )
    )

    if membership is None:
        raise HTTPException(
            status_code=403,
            detail="Team access denied",
        )

    return team


def require_team_write(
    team: Annotated[Team, Depends(require_team_access)],
    user: CurrentUser,
) -> Team:
    if user.role not in ("admin", "team_member"):
        raise HTTPException(
            status_code=403,
            detail="Write permission required",
        )

    return team


ReadableTeam = Annotated[
    Team,
    Depends(require_team_access),
]

WritableTeam = Annotated[
    Team,
    Depends(require_team_write),
]
