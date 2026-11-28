
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select

from app.api.dependencies import (
    CurrentUser,
    DbSession,
)
from app.core.config import settings
from app.core.security import (
    COOKIE_NAME,
    SESSION_MAX_AGE,
    create_session_token,
)
from app.models import User


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


class UserResponse(BaseModel):
    id: str
    name: str
    email: str
    role: str

    model_config = {"from_attributes": True}


class SwitchUserRequest(BaseModel):
    user_id: str


@router.get("/users", response_model=list[UserResponse])
def list_demo_users(db: DbSession):
    if settings.app_env != "development":
        raise HTTPException(status_code=404)

    return db.scalars(
        select(User).order_by(User.id)
    ).all()


@router.post("/switch", response_model=UserResponse)
def switch_user(
    data: SwitchUserRequest,
    response: Response,
    db: DbSession,
):
    if settings.app_env != "development":
        raise HTTPException(status_code=404)

    user = db.get(User, data.user_id)

    if user is None:
        raise HTTPException(
            status_code=404,
            detail="Unknown seeded user",
        )

    response.set_cookie(
        key=COOKIE_NAME,
        value=create_session_token(user.id),
        max_age=SESSION_MAX_AGE,
        httponly=True,
        secure=False,  # Local HTTP development only
        samesite="lax",
        path="/",
    )

    return user


@router.get("/me", response_model=UserResponse)
def get_me(user: CurrentUser):
    return user


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(
        key=COOKIE_NAME,
        path="/",
        samesite="lax",
    )
    return {"status": "logged_out"}
