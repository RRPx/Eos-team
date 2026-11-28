
import hmac

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from app.api.dependencies import CurrentUser
from app.core.security import (
    COOKIE_NAME,
    create_csrf_token,
)


router = APIRouter(
    prefix="/api/auth",
    tags=["Authentication"],
)

# Development origins only.
# Production origins will be configurable later.
ALLOWED_ORIGINS = {
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:8000",
    "http://127.0.0.1:8000",
}


@router.get("/csrf")
def get_csrf_token(
    request: Request,
    user: CurrentUser,
):
    session_token = request.cookies.get(COOKIE_NAME)

    return {
        "csrf_token": create_csrf_token(
            session_token
        )
    }


def require_csrf(request: Request) -> None:
    """
    Validate browser Origin (when present) and
    a CSRF token bound to the session.
    """
    origin = request.headers.get("origin")

    if origin is not None and origin not in ALLOWED_ORIGINS:
        raise HTTPException(
            status_code=403,
            detail="Untrusted request origin",
        )

    session_token = request.cookies.get(COOKIE_NAME)
    supplied_token = request.headers.get("X-CSRF-Token")

    if not session_token or not supplied_token:
        raise HTTPException(
            status_code=403,
            detail="CSRF token required",
        )

    expected_token = create_csrf_token(
        session_token
    )

    if not hmac.compare_digest(
        supplied_token,
        expected_token,
    ):
        raise HTTPException(
            status_code=403,
            detail="Invalid CSRF token",
        )
