from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.enums import RoleEnum
from app.models.org import University, UniversityMember
from app.models.user import User

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/search", response_model=list[dict])
def search_users(
    q: str,
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Find students and faculty to invite to a team, by name or full email address.

    Emails are never returned, and part of an address matches nothing: otherwise
    an address could be guessed letter by letter. The institute tells people with
    the same name apart.
    """
    if current_user.role.value not in ("student", "faculty", "university_admin", "admin"):
        raise HTTPException(status_code=403, detail="Only university members can search collaborators")
    q = q.strip()
    if len(q) < 2:
        raise HTTPException(status_code=400, detail="Search query must be at least 2 characters")
    rows = (
        db.query(User)
        .filter(
            User.role.in_([RoleEnum.STUDENT, RoleEnum.FACULTY]),
            User.is_approved.is_(True),
            User.name.icontains(q, autoescape=True) | (func.lower(User.email) == q.lower()),
        )
        .order_by(User.name)
        .limit(limit)
        .all()
    )
    institutes: dict[str, str] = {}
    memberships = (
        db.query(UniversityMember.user_id, University.name)
        .join(University, University.id == UniversityMember.university_id)
        .filter(UniversityMember.user_id.in_([u.id for u in rows]))
        .order_by(University.name)
    )
    for user_id, name in memberships:
        institutes.setdefault(user_id, name)
    return [
        {
            "id": u.id,
            "name": u.name,
            "institute": institutes.get(u.id),
            "role": u.role.value,
            "is_email_verified": u.is_email_verified,
        }
        for u in rows
    ]