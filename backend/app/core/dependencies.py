import logging

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models.enums import RoleEnum
from app.models.user import User

logger = logging.getLogger("auth")

APPROVAL_PENDING_DETAIL = "Your account is waiting for admin approval."

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login", auto_error=False)

# DEV BYPASS: when no DEV_BYPASS_EMAIL is given, act as the first user found in
# this order (most privileged existing role wins).
_DEV_BYPASS_ROLE_ORDER = (
    RoleEnum.ADMIN,
    RoleEnum.GOVERNMENT,
    RoleEnum.UNIVERSITY_ADMIN,
    RoleEnum.FACULTY,
    RoleEnum.INDUSTRY,
    RoleEnum.CITIZEN,
    RoleEnum.STUDENT,
)


def _resolve_dev_bypass_user(db: Session) -> User:
    """Return the account every request is treated as while DEV_BYPASS_AUTH is on."""
    email = (settings.DEV_BYPASS_EMAIL or "").strip().lower()
    if email:
        user = db.query(User).filter(func.lower(User.email) == email).first()
        if not user:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"DEV_BYPASS_AUTH is on but DEV_BYPASS_EMAIL '{email}' "
                    "does not match any registered user."
                ),
            )
        return user
    for role in _DEV_BYPASS_ROLE_ORDER:
        user = db.query(User).filter(User.role == role, User.is_approved.is_(True)).first()
        if user:
            return user
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="DEV_BYPASS_AUTH is on but no users exist yet. Register a user first.",
    )


def get_optional_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    """Return the current user if a valid Bearer token is supplied, else None.

    Used by public endpoints (problem map / explorer) so guests can browse
    public problems without logging in.
    """
    if settings.dev_bypass_active:
        return _resolve_dev_bypass_user(db)
    if not token:
        return None
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            return None
    except ValueError:
        return None
    user = db.get(User, user_id)
    return user if user and user.is_approved else None


def get_current_user(
    token: str | None = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    creds_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    # DEV ONLY: no token required. Ignored when ENVIRONMENT=production.
    if settings.dev_bypass_active:
        return _resolve_dev_bypass_user(db)
    if not token:
        raise creds_exc
    try:
        payload = decode_token(token)
        user_id = payload.get("sub")
        if not user_id:
            raise creds_exc
    except ValueError:
        raise creds_exc

    user = db.get(User, user_id)
    if not user:
        raise creds_exc
    # Checked on every request so revoking approval also ends live sessions.
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=APPROVAL_PENDING_DETAIL)
    return user


def require_role(*allowed_roles: str):
    """Factory: returns a dependency that 403s when user.role not in allowed_roles."""

    allowed = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role.value not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role.value}' is not permitted for this resource.",
            )
        return current_user

    return _checker
