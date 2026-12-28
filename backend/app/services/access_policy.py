"""Who may see and act on a grievance: roles plus the office tree (RBAC + hierarchical ABAC).

One rule, kept in one place:
  an officer holds permissions at offices; each permission covers that office
  and everything below it, never a parent or a sibling.

Grants carry effective dates, and the officer account must be active, so a
transfer, a lapsed delegation or a switched-off account removes access at once.
Everything here is plain SQL conditions, so lists, counts, searches and single
lookups all use the same rule and none can leak a number or a record.
"""
import uuid
from datetime import date
from typing import Optional

from sqlalchemy import and_, exists, false, or_, select
from sqlalchemy.orm import Session, aliased

from app.models.enums import RoleEnum
from app.models.gov_org import (
    ComplaintAssignment, DepartmentOffice, Officer, OfficerAccessGrant, PERMISSIONS,
)
from app.models.user import User

# Starting permissions by office level. They are only a starting point: each is
# stored per officer as grants, so an admin can add or remove any of them.
DEFAULT_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "section": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT",
        "MANAGE_EMPLOYEES",
    ),
    "subdivision": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT",
        "MANAGE_OFFICERS",
    ),
    "division": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT",
        "REASSIGN_COMPLAINT", "CLOSE_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    "circle": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ADD_OFFICIAL_REMARK", "ESCALATE_COMPLAINT",
        "ASSIGN_COMPLAINT", "REASSIGN_COMPLAINT", "CLOSE_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    "region": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ADD_OFFICIAL_REMARK", "REASSIGN_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    # Panchayat Raj / Town Panchayat trees
    "village": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT",
        "MANAGE_EMPLOYEES",
    ),
    "town_panchayat": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT", "CLOSE_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_EMPLOYEES",
    ),
    # Municipal corporation tree: the corporation runs the city; a zone office handles its own area.
    "corporation": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT",
        "REASSIGN_COMPLAINT", "CLOSE_COMPLAINT", "VIEW_ANALYTICS", "MANAGE_EMPLOYEES", "MANAGE_OFFICERS",
    ),
    "zone": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT",
        "MANAGE_EMPLOYEES",
    ),
    "block": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ACCEPT_COMPLAINT", "UPDATE_COMPLAINT_STATUS",
        "ADD_OFFICIAL_REMARK", "UPLOAD_RESOLUTION_EVIDENCE", "ESCALATE_COMPLAINT", "ASSIGN_COMPLAINT",
        "REASSIGN_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    "district": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ADD_OFFICIAL_REMARK", "ESCALATE_COMPLAINT",
        "ASSIGN_COMPLAINT", "REASSIGN_COMPLAINT", "CLOSE_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    "state": (
        "VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS", "ADD_OFFICIAL_REMARK", "REASSIGN_COMPLAINT", "VIEW_ANALYTICS",
        "MANAGE_OFFICERS",
    ),
    "secretariat": ("VIEW_COMPLAINT", "VIEW_ANALYTICS"),
    # The Chief Minister sees counts and trends only: no complaint list, no citizen data.
    "cm": ("VIEW_ANALYTICS",),
}
assert all(p in PERMISSIONS for perms in DEFAULT_PERMISSIONS.values() for p in perms)


def _in_window(from_col, to_col, today: date):
    return and_(or_(from_col.is_(None), from_col <= today), or_(to_col.is_(None), to_col >= today))


def officer_is_current(today: Optional[date] = None):
    """SQL condition on Officer: account on and inside its own dates."""
    today = today or date.today()
    return and_(Officer.active.is_(True), _in_window(Officer.effective_from, Officer.effective_to, today))


def granted_root_offices(user_id: str, permission: str, today: Optional[date] = None):
    """Offices where this user holds the permission today."""
    today = today or date.today()
    return (
        select(OfficerAccessGrant.office_id)
        .join(Officer, Officer.id == OfficerAccessGrant.officer_id)
        .join(DepartmentOffice, DepartmentOffice.id == OfficerAccessGrant.office_id)
        .where(
            Officer.user_id == user_id,
            officer_is_current(today),
            DepartmentOffice.active.is_(True),
            OfficerAccessGrant.permission == permission,
            _in_window(OfficerAccessGrant.effective_from, OfficerAccessGrant.effective_to, today),
        )
    )


def scope_office_ids(user_id: str, permission: str, today: Optional[date] = None):
    """Every office the user may act on for this permission: the roots and all below them."""
    roots = granted_root_offices(user_id, permission, today)
    tree = (
        select(DepartmentOffice.id.label("id"))
        .where(DepartmentOffice.id.in_(roots))
        .cte(name="scope_" + uuid.uuid4().hex[:8], recursive=True)
    )
    parent = aliased(tree)
    child = aliased(DepartmentOffice)
    tree = tree.union_all(select(child.id).where(child.parent_id == parent.c.id))
    return select(tree.c.id)


def scope_has(db: Session, user: User, permission: str) -> bool:
    """Does the user hold this permission anywhere today?"""
    return db.execute(granted_root_offices(user.id, permission).limit(1)).first() is not None


def is_officer_account(user: User):
    """SQL condition: this user has an officer record (active or not)."""
    return exists().where(Officer.user_id == user.id)


def complaint_scope(user: User, permission: str = "VIEW_COMPLAINT"):
    """SQL condition on Problem: complaints currently assigned inside the user's scope."""
    from app.models.problem import Problem  # local import: the models import this module's package

    return Problem.id.in_(
        select(ComplaintAssignment.problem_id).where(
            ComplaintAssignment.office_id.in_(scope_office_ids(user.id, permission))
        )
    )


def active_officer(db: Session, user: Optional[User]) -> Optional[Officer]:
    """The user's officer record if the account may use the officer portal today."""
    if user is None or user.role != RoleEnum.GOVERNMENT:
        return None
    return db.execute(
        select(Officer).where(Officer.user_id == user.id, officer_is_current())
    ).scalar_one_or_none()


def has_officer_record(db: Session, user: Optional[User]) -> bool:
    if user is None:
        return False
    return db.execute(select(Officer.id).where(Officer.user_id == user.id)).first() is not None


def can(db: Session, user: User, permission: str, office_id: Optional[str]) -> bool:
    """May this user use `permission` on something owned by `office_id`?"""
    if office_id is None or user.role != RoleEnum.GOVERNMENT:
        return False
    row = db.execute(
        select(DepartmentOffice.id).where(
            DepartmentOffice.id == office_id,
            DepartmentOffice.id.in_(scope_office_ids(user.id, permission)),
        )
    ).first()
    return row is not None


def permissions_at(db: Session, user: User, office_id: str) -> set[str]:
    """Everything the user may do on a complaint owned by this office."""
    return {p for p in PERMISSIONS if can(db, user, p, office_id)}


def grant_defaults(db: Session, officer: Officer, office: DepartmentOffice, *, kind: str = "posting",
                   granted_by: Optional[str] = None, effective_from: Optional[date] = None) -> int:
    """Give an officer the starting permissions for their office level (skips ones they already hold)."""
    have = {
        g.permission for g in db.execute(
            select(OfficerAccessGrant).where(
                OfficerAccessGrant.officer_id == officer.id, OfficerAccessGrant.office_id == office.id,
                OfficerAccessGrant.kind == kind, OfficerAccessGrant.effective_to.is_(None),
            )
        ).scalars()
    }
    added = 0
    for p in DEFAULT_PERMISSIONS.get(office.level, ()):
        if p not in have:
            db.add(OfficerAccessGrant(
                officer_id=officer.id, office_id=office.id, permission=p, kind=kind,
                granted_by=granted_by, effective_from=effective_from,
            ))
            added += 1
    return added


def transfer_officer(db: Session, officer: Officer, new_office: DepartmentOffice, on: date,
                     granted_by: Optional[str] = None) -> None:
    """End the old posting the day before `on` and start the new one on `on`."""
    from datetime import timedelta

    for g in db.execute(
        select(OfficerAccessGrant).where(
            OfficerAccessGrant.officer_id == officer.id, OfficerAccessGrant.kind == "posting",
            or_(OfficerAccessGrant.effective_to.is_(None), OfficerAccessGrant.effective_to >= on),
        )
    ).scalars():
        g.effective_to = on - timedelta(days=1)
    officer.office_id = new_office.id
    db.flush()
    grant_defaults(db, officer, new_office, granted_by=granted_by, effective_from=on)


def delegate(db: Session, officer: Officer, office: DepartmentOffice, permissions: list[str], *,
             effective_from: date, effective_to: date, granted_by: Optional[str], reason: str,
             kind: str = "delegation") -> None:
    """Extra access for a limited period (leave cover, additional charge)."""
    for p in permissions:
        if p not in PERMISSIONS:
            raise ValueError(f"unknown permission {p}")
        db.add(OfficerAccessGrant(
            officer_id=officer.id, office_id=office.id, permission=p, kind=kind,
            effective_from=effective_from, effective_to=effective_to, granted_by=granted_by, reason=reason,
        ))


def officer_may_see_citizen(db: Session, user: User, problem_id: str) -> bool:
    """The citizen's name and contact. Government logins without an officer record keep today's view;
    an officer needs VIEW_CITIZEN_PRIVATE_DATA at the office that holds the complaint."""
    if not has_officer_record(db, user):
        return True
    office_id = db.execute(
        select(ComplaintAssignment.office_id).where(ComplaintAssignment.problem_id == problem_id)
    ).scalar_one_or_none()
    return can(db, user, "VIEW_CITIZEN_PRIVATE_DATA", office_id)
