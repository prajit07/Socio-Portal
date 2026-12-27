"""Rules shared by sign-up, login, team invites and the account scripts."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.enums import RoleEnum
from app.models.user import User

# These roles can see or decide other people's work, so a person approves each
# account before it can log in.
NEEDS_APPROVAL = (
    RoleEnum.ADMIN,
    RoleEnum.GOVERNMENT,
    RoleEnum.UNIVERSITY_ADMIN,
    RoleEnum.FACULTY,
)


def find_user_by_email(db: Session, email: str) -> User | None:
    """Look an account up without regard to upper or lower case.

    Older accounts were stored as typed, so two may differ only by case. The
    exact spelling wins then, and the oldest account after that.
    """
    email = email.strip()
    return (
        db.query(User)
        .filter(func.lower(User.email) == email.lower())
        .order_by((User.email == email).desc(), User.created_at)
        .first()
    )
