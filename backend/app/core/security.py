
from itsdangerous import (
    BadSignature,
    SignatureExpired,
    URLSafeTimedSerializer,
)

from app.core.config import settings
import hashlib
import hmac


COOKIE_NAME = "team_os_session"
SESSION_MAX_AGE = 60 * 60 * 24  # 24 hours


def get_signer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(
        settings.demo_session_secret,
        salt="team-os-demo-session-v1",
    )


def create_session_token(user_id: str) -> str:
    return get_signer().dumps({"user_id": user_id})


def verify_session_token(token: str) -> str | None:
    try:
        payload = get_signer().loads(
            token,
            max_age=SESSION_MAX_AGE,
        )
    except (BadSignature, SignatureExpired):
        return None

    if not isinstance(payload, dict):
        return None

    user_id = payload.get("user_id")

    if not isinstance(user_id, str) or not user_id:
        return None

    return user_id

def create_csrf_token(session_token: str) -> str:
    """
    Derive a session-bound CSRF token.

    The token is tied to the signed session cookie.
    Changing sessions invalidates the old token.
    """
    return hmac.new(
        key=settings.demo_session_secret.encode("utf-8"),
        msg=("csrf-v1:" + session_token).encode("utf-8"),
        digestmod=hashlib.sha256,
    ).hexdigest()

