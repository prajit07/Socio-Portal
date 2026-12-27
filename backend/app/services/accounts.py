"""Account lookup shared by sign-up, login and team invites."""
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.user import User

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
