"""Officers create the officer profiles below them, and the lowest offices keep their staff roster.

  - An officer with MANAGE_OFFICERS may create, switch off and reset officers posted to offices BELOW their own
    (never their own office, a parent or a sibling). The new officer gets the starting permissions for that
    level, limited to what the creator holds there: nobody can hand out more than they have.
  - An officer with MANAGE_EMPLOYEES (the lowest office: a TNEB section, a village or town panchayat) keeps a roster
    of field staff typed for the department: sweepers, water managers, linemen, and so on. Staff are not logins.

Everything goes through access_policy, so scope is checked in SQL like the complaint screens.
"""
import re
import secrets
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import hash_password
from app.models.engagement import AuditLog
from app.models.enums import RoleEnum
from app.models.gov_org import (
    EMPLOYEE_TYPES, DepartmentOffice, GovernmentDepartment, Officer, OfficeEmployee, OfficerAccessGrant,
)
from app.models.user import User
from app.services import access_policy
from app.api.v1.officer import require_officer

router = APIRouter(prefix="/officer", tags=["officer-team"])
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ALWAYS_GRANTABLE = {"MANAGE_EMPLOYEES"}  # a roster, not authority over complaints or people


def _audit(db: Session, user: User, action: str, entity_id: Optional[str] = None) -> None:
    db.add(AuditLog(user_id=user.id, action=action, entity_type="officer", entity_id=entity_id))


def _roots(user: User, permission: str):
    return access_policy.granted_root_offices(user.id, permission)


def _below(user: User):
    """Offices strictly under the creator's own: scope minus the roots themselves."""
    return select(DepartmentOffice.id).where(
        DepartmentOffice.id.in_(access_policy.scope_office_ids(user.id, "MANAGE_OFFICERS")),
        DepartmentOffice.id.not_in(_roots(user, "MANAGE_OFFICERS")),
    )


def _need(db: Session, user: User, permission: str) -> None:
    if not access_policy.scope_has(db, user, permission):
        raise HTTPException(status_code=403, detail=f"{permission.replace('_', ' ').title()} permission required")


def _office_below(db: Session, user: User, office_id: str) -> DepartmentOffice:
    _need(db, user, "MANAGE_OFFICERS")
    row = db.execute(select(DepartmentOffice).where(DepartmentOffice.id == office_id, DepartmentOffice.id.in_(_below(user)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Office not found")
    return row


def _officer_below(db: Session, user: User, officer_id: str) -> Officer:
    _need(db, user, "MANAGE_OFFICERS")
    row = db.execute(select(Officer).where(Officer.id == officer_id, Officer.office_id.in_(_below(user)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Officer not found")
    return row


def _officer_out(db: Session, o: Officer, u: User, office: DepartmentOffice) -> dict:
    return {
        "id": o.id, "name": u.name, "email": u.email, "designation": o.designation, "active": o.active,
        "office": {"id": office.id, "name": office.name, "level": office.level, "code": office.code},
        "verification_status": o.verification_status, "is_dev_seed": o.is_dev_seed, "created_at": o.created_at,
    }


# ---- overview --------------------------------------------------------------------------------

@router.get("/team/summary")
def summary(db: Session = Depends(get_db), user: User = Depends(require_officer)):
    """What this officer can manage: counts per level below them."""
    _need(db, user, "MANAGE_OFFICERS")
    below = _below(user)
    levels = dict(db.execute(select(DepartmentOffice.level, func.count()).where(DepartmentOffice.id.in_(below)).group_by(DepartmentOffice.level)).all())
    officers = dict(db.execute(
        select(DepartmentOffice.level, func.count(Officer.id)).join(Officer, Officer.office_id == DepartmentOffice.id)
        .where(DepartmentOffice.id.in_(below), Officer.active.is_(True)).group_by(DepartmentOffice.level)
    ).all())
    staff = dict(db.execute(
        select(DepartmentOffice.level, func.count(OfficeEmployee.id)).join(OfficeEmployee, OfficeEmployee.office_id == DepartmentOffice.id)
        .where(DepartmentOffice.id.in_(below), OfficeEmployee.active.is_(True)).group_by(DepartmentOffice.level)
    ).all())
    return {"levels": [{"level": l, "offices": n, "officers": officers.get(l, 0), "employees": staff.get(l, 0)} for l, n in levels.items()]}


@router.get("/team/offices")
def offices(
    q: Optional[str] = None, level: Optional[str] = None, parent_id: Optional[str] = None, only_vacant: bool = False,
    skip: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db), user: User = Depends(require_officer),
):
    _need(db, user, "MANAGE_OFFICERS")
    cond = [DepartmentOffice.id.in_(_below(user)), DepartmentOffice.active.is_(True)]
    if q:
        cond.append(or_(DepartmentOffice.name.ilike(f"%{q}%"), DepartmentOffice.code.ilike(f"%{q}%")))
    if level:
        cond.append(DepartmentOffice.level == level)
    if parent_id:
        cond.append(DepartmentOffice.parent_id == parent_id)
    if only_vacant:
        cond.append(~DepartmentOffice.id.in_(select(Officer.office_id).where(Officer.active.is_(True))))
    total = db.execute(select(func.count()).select_from(DepartmentOffice).where(*cond)).scalar_one()
    rows = db.execute(select(DepartmentOffice).where(*cond).order_by(DepartmentOffice.level, DepartmentOffice.name).offset(skip).limit(limit)).scalars().all()
    ids = [o.id for o in rows]
    nofr = dict(db.execute(select(Officer.office_id, func.count()).where(Officer.office_id.in_(ids), Officer.active.is_(True)).group_by(Officer.office_id)).all()) if ids else {}
    nemp = dict(db.execute(select(OfficeEmployee.office_id, func.count()).where(OfficeEmployee.office_id.in_(ids), OfficeEmployee.active.is_(True)).group_by(OfficeEmployee.office_id)).all()) if ids else {}
    nkid = dict(db.execute(select(DepartmentOffice.parent_id, func.count()).where(DepartmentOffice.parent_id.in_(ids)).group_by(DepartmentOffice.parent_id)).all()) if ids else {}
    return {"total": total, "items": [
        {"id": o.id, "name": o.name, "level": o.level, "code": o.code, "parent_id": o.parent_id,
         "officers": nofr.get(o.id, 0), "employees": nemp.get(o.id, 0), "children": nkid.get(o.id, 0)}
        for o in rows]}


@router.get("/team/officers")
def officers(
    office_id: Optional[str] = None, q: Optional[str] = None, include_inactive: bool = True,
    skip: int = Query(0, ge=0), limit: int = Query(30, ge=1, le=100),
    db: Session = Depends(get_db), user: User = Depends(require_officer),
):
    _need(db, user, "MANAGE_OFFICERS")
    cond = [Officer.office_id.in_(_below(user))]
    if office_id:
        cond.append(Officer.office_id == office_id)
    if not include_inactive:
        cond.append(Officer.active.is_(True))
    if q:
        cond.append(or_(User.name.ilike(f"%{q}%"), User.email.ilike(f"%{q}%"), Officer.designation.ilike(f"%{q}%")))
    base = select(Officer, User, DepartmentOffice).join(User, User.id == Officer.user_id).join(DepartmentOffice, DepartmentOffice.id == Officer.office_id).where(*cond)
    total = db.execute(select(func.count()).select_from(base.subquery())).scalar_one()
    rows = db.execute(base.order_by(DepartmentOffice.level, DepartmentOffice.name).offset(skip).limit(limit)).all()
    return {"total": total, "items": [_officer_out(db, o, u, off) for o, u, off in rows]}


class NewOfficer(BaseModel):
    office_id: str
    name: str = Field(min_length=2, max_length=120)
    email: str = Field(max_length=255)
    designation: str = Field(min_length=2, max_length=120)
    password: Optional[str] = Field(default=None, min_length=8, max_length=72)


@router.post("/team/officers", status_code=201)
def create_officer(body: NewOfficer, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    office = _office_below(db, user, body.office_id)
    email = body.email.strip().lower()
    if not EMAIL_RE.match(email):
        raise HTTPException(status_code=422, detail="Enter a valid email address")
    if db.execute(select(User.id).where(User.email == email)).first():
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    password = body.password or secrets.token_urlsafe(9)
    new_user = User(name=body.name.strip(), email=email, password_hash=hash_password(password), role=RoleEnum.GOVERNMENT, is_email_verified=True)
    db.add(new_user)
    db.flush()
    officer = Officer(user_id=new_user.id, department_id=office.department_id, office_id=office.id, designation=body.designation.strip(),
                      official_email=email, effective_from=date.today())
    db.add(officer)
    db.flush()
    # Starting permissions for the level, but never more than the creator holds here.
    allowed = access_policy.permissions_at(db, user, office.id) | ALWAYS_GRANTABLE
    given = 0
    for p in access_policy.DEFAULT_PERMISSIONS.get(office.level, ()):
        if p in allowed:
            db.add(OfficerAccessGrant(officer_id=officer.id, office_id=office.id, permission=p, kind="posting", granted_by=user.id))
            given += 1
    _audit(db, user, "officer.created", officer.id)
    db.commit()
    out = _officer_out(db, officer, new_user, office)
    out.update({"temp_password": password, "permissions_granted": given,
                "note": "Share this password securely. It is shown only once."})
    return out


class OfficerPatch(BaseModel):
    active: Optional[bool] = None
    designation: Optional[str] = Field(default=None, min_length=2, max_length=120)
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)


@router.patch("/team/officers/{officer_id}")
def update_officer(officer_id: str, body: OfficerPatch, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    o = _officer_below(db, user, officer_id)
    u = db.get(User, o.user_id)
    if body.active is not None:
        o.active = body.active
    if body.designation:
        o.designation = body.designation.strip()
    if body.name:
        u.name = body.name.strip()
    _audit(db, user, "officer.updated", o.id)
    db.commit()
    return _officer_out(db, o, u, db.get(DepartmentOffice, o.office_id))


@router.post("/team/officers/{officer_id}/reset-password")
def reset_password(officer_id: str, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    o = _officer_below(db, user, officer_id)
    u = db.get(User, o.user_id)
    password = secrets.token_urlsafe(9)
    u.password_hash = hash_password(password)
    _audit(db, user, "officer.password_reset", o.id)
    db.commit()
    return {"temp_password": password, "note": "Share this password securely. It is shown only once."}


# ---- employees (the roster at the lowest office) ----------------------------------------------

def _employee_scope(user: User):
    return access_policy.scope_office_ids(user.id, "MANAGE_EMPLOYEES")


def _view_scope(user: User):
    return select(DepartmentOffice.id).where(or_(
        DepartmentOffice.id.in_(_employee_scope(user)),
        DepartmentOffice.id.in_(access_policy.scope_office_ids(user.id, "MANAGE_OFFICERS")),
    ))


def _types_for(db: Session, department_id: str) -> tuple[str, ...]:
    d = db.get(GovernmentDepartment, department_id)
    return EMPLOYEE_TYPES.get(d.code if d else "", ("Office Assistant", "Other"))


@router.get("/employee-types")
def employee_types(db: Session = Depends(get_db), user: User = Depends(require_officer)):
    officer = access_policy.active_officer(db, user)
    return {"types": list(_types_for(db, officer.department_id))}


def _employee_out(e: OfficeEmployee, office: Optional[DepartmentOffice] = None) -> dict:
    return {"id": e.id, "name": e.name, "type": e.employee_type, "employee_code": e.employee_code, "phone": e.phone,
            "notes": e.notes, "active": e.active, "created_at": e.created_at, "office_id": e.office_id,
            "office": {"id": office.id, "name": office.name, "level": office.level} if office else None}


@router.get("/employees")
def list_employees(
    office_id: Optional[str] = None, type: Optional[str] = None, q: Optional[str] = None, include_inactive: bool = False,
    skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db), user: User = Depends(require_officer),
):
    if not (access_policy.scope_has(db, user, "MANAGE_EMPLOYEES") or access_policy.scope_has(db, user, "MANAGE_OFFICERS")):
        raise HTTPException(status_code=403, detail="Not allowed to view staff")
    cond = [OfficeEmployee.office_id.in_(_view_scope(user))]
    if office_id:
        cond.append(OfficeEmployee.office_id == office_id)
    if type:
        cond.append(OfficeEmployee.employee_type == type)
    if not include_inactive:
        cond.append(OfficeEmployee.active.is_(True))
    if q:
        cond.append(or_(OfficeEmployee.name.ilike(f"%{q}%"), OfficeEmployee.employee_code.ilike(f"%{q}%")))
    total = db.execute(select(func.count()).select_from(OfficeEmployee).where(*cond)).scalar_one()
    by_type = dict(db.execute(select(OfficeEmployee.employee_type, func.count()).where(*cond).group_by(OfficeEmployee.employee_type)).all())
    rows = db.execute(select(OfficeEmployee, DepartmentOffice).join(DepartmentOffice, DepartmentOffice.id == OfficeEmployee.office_id)
                      .where(*cond).order_by(OfficeEmployee.created_at.desc()).offset(skip).limit(limit)).all()
    from app.models.gov_org import ComplaintAssignment
    from app.services.grievance_routing import OPEN_STATUSES

    ids = [e.id for e, _ in rows]
    busy = dict(db.execute(select(ComplaintAssignment.assigned_employee_id, func.count()).where(
        ComplaintAssignment.assigned_employee_id.in_(ids), ComplaintAssignment.status.in_(OPEN_STATUSES)
    ).group_by(ComplaintAssignment.assigned_employee_id)).all()) if ids else {}
    return {"total": total, "by_type": by_type, "items": [{**_employee_out(e, o), "open_complaints": busy.get(e.id, 0)} for e, o in rows]}


class NewEmployee(BaseModel):
    office_id: Optional[str] = None  # defaults to the officer's own office
    name: str = Field(min_length=2, max_length=120)
    employee_type: str = Field(max_length=40)
    employee_code: Optional[str] = Field(default=None, max_length=40)
    phone: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=300)


def _employee_office(db: Session, user: User, office_id: Optional[str]) -> DepartmentOffice:
    if not access_policy.scope_has(db, user, "MANAGE_EMPLOYEES"):
        raise HTTPException(status_code=403, detail="Only the lowest office keeps a staff roster")
    if office_id is None:
        office_id = access_policy.active_officer(db, user).office_id
    row = db.execute(select(DepartmentOffice).where(DepartmentOffice.id == office_id, DepartmentOffice.id.in_(_employee_scope(user)))).scalar_one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail="Office not found")
    return row


@router.post("/employees", status_code=201)
def create_employee(body: NewEmployee, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    office = _employee_office(db, user, body.office_id)
    if body.employee_type not in _types_for(db, office.department_id):
        raise HTTPException(status_code=422, detail="This type of staff does not exist in your department")
    e = OfficeEmployee(office_id=office.id, department_id=office.department_id, name=body.name.strip(), employee_type=body.employee_type,
                       employee_code=(body.employee_code or None), phone=(body.phone or None), notes=(body.notes or None), created_by=user.id)
    db.add(e)
    _audit(db, user, "employee.created")
    db.commit()
    return _employee_out(e, office)


class EmployeePatch(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120)
    employee_type: Optional[str] = Field(default=None, max_length=40)
    employee_code: Optional[str] = Field(default=None, max_length=40)
    phone: Optional[str] = Field(default=None, max_length=32)
    notes: Optional[str] = Field(default=None, max_length=300)
    active: Optional[bool] = None


@router.patch("/employees/{employee_id}")
def update_employee(employee_id: str, body: EmployeePatch, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    e = db.execute(select(OfficeEmployee).where(OfficeEmployee.id == employee_id, OfficeEmployee.office_id.in_(_employee_scope(user)))).scalar_one_or_none()
    if e is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    data = body.model_dump(exclude_unset=True)
    if "employee_type" in data and data["employee_type"] not in _types_for(db, e.department_id):
        raise HTTPException(status_code=422, detail="This type of staff does not exist in your department")
    for k, v in data.items():
        setattr(e, k, v)
    _audit(db, user, "employee.updated")
    db.commit()
    return _employee_out(e, db.get(DepartmentOffice, e.office_id))
