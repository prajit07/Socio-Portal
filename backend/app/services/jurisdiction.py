"""What a district / state / India government login may see.

These accounts have no officer record. Their GovernmentJurisdiction row says
where they work, and a complaint belongs to a district through its assignment
(district found from the pin or the typed address). Officer accounts are scoped
by the office tree instead (access_policy) and never come through here.
"""
from typing import Optional

from sqlalchemy import and_, select, true
from sqlalchemy.orm import Session

from app.models.gov_org import ComplaintAssignment
from app.models.jurisdiction import District, GovernmentJurisdiction
from app.models.user import User


def get_jurisdiction(db: Session, user: Optional[User]) -> Optional[GovernmentJurisdiction]:
    if user is None:
        return None
    return db.execute(select(GovernmentJurisdiction).where(GovernmentJurisdiction.user_id == user.id)).scalar_one_or_none()


def district_ids_for(j: GovernmentJurisdiction):
    """SQL list of the district ids this jurisdiction covers, or None for all of India."""
    if j.level == "district" and j.district_id:
        return select(District.id).where(District.id == j.district_id)
    if j.level == "state" and j.state_id:
        return select(District.id).where(District.state_id == j.state_id)
    if j.level == "india":
        return None
    return select(District.id).where(District.id == "__none__")  # malformed row: sees nothing


def problem_scope(j: GovernmentJurisdiction):
    """SQL condition on Problem: complaints located inside the jurisdiction."""
    from app.models.problem import Problem

    ids = district_ids_for(j)
    if ids is None:
        return true()
    return Problem.id.in_(select(ComplaintAssignment.problem_id).where(ComplaintAssignment.district_id.in_(ids)))


def scope_key(db: Session, user: User) -> str:
    """Cache key part: accounts with the same reach share cached figures."""
    j = get_jurisdiction(db, user)
    return "all" if j is None else f"{j.level}:{j.state_id}:{j.district_id}"


def scope_for(user: Optional[User]):
    """SQL condition on Problem for a district / state / India login, or None when no limit applies
    (accounts without a jurisdiction row keep the wide view they had before)."""
    from sqlalchemy.orm import object_session

    db = object_session(user) if user is not None else None
    if db is None:
        return None
    j = get_jurisdiction(db, user)
    return None if j is None else problem_scope(j)
