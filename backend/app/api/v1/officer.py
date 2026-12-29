"""The officer portal API: complaints assigned to an officer's office tree, and the actions on them.

Every query goes through services/access_policy.py, so an officer sees their own
offices and the ones below them and nothing else. A complaint outside that area
answers 404, the same as one that does not exist. Citizens' names and contact
details are never part of the answer unless the officer holds VIEW_CITIZEN_PRIVATE_DATA.
"""
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.engagement import AuditLog
from app.models.evidence import Evidence
from app.models.gov_org import (
    GovernmentDepartment,
    ComplaintAssignment, ComplaintAssignmentHistory, DepartmentOffice, Officer,
)
from app.models.jurisdiction import District
from app.models.enums import ProblemStatusEnum
from app.models.problem import Problem
from app.models.user import User
from app.services import access_policy, grievance_routing as gr
from app.services.privacy import text_for

router = APIRouter(prefix="/officer", tags=["officer"])


def require_officer(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> User:
    """Only an officer whose account is active today, inside their dates."""
    if access_policy.active_officer(db, user) is None:
        raise HTTPException(status_code=403, detail="Officer access required")
    return user


def _audit(db: Session, user: User, action: str, problem_id: Optional[str] = None) -> None:
    db.add(AuditLog(user_id=user.id, action=action, entity_type="problem" if problem_id else None, entity_id=problem_id))


def _overdue(a: ComplaintAssignment, now: datetime) -> bool:
    due = a.sla_due_at
    if due is not None and due.tzinfo is None:  # SQLite hands back naive times; they are UTC
        due = due.replace(tzinfo=timezone.utc)
    return bool(due and a.status in gr.OPEN_STATUSES and due < now)


def _office_out(o: Optional[DepartmentOffice]) -> Optional[dict]:
    return {"id": o.id, "name": o.name, "level": o.level, "code": o.code} if o else None


def _row(p: Problem, a: ComplaintAssignment, o: Optional[DepartmentOffice], user: User, now: datetime) -> dict:
    return {
        "id": p.id, "title": text_for(user, p.title), "status": a.status,
        "priority": p.ai_priority.value if p.ai_priority else None, "category": p.ai_category,
        "address": text_for(user, p.address), "latitude": p.latitude, "longitude": p.longitude,
        "office": _office_out(o), "assigned_at": a.assigned_at, "sla_due_at": a.sla_due_at,
        "overdue": _overdue(a, now), "created_at": p.created_at,
    }


def _geo_of(meta) -> Optional[dict]:
    """Where a geo-verified field staff photo was taken (stored as JSON in evidence.meta)."""
    import json

    try:
        geo = json.loads(meta).get("geo") if meta and str(meta).startswith("{") else None
    except (ValueError, AttributeError):
        return None
    return geo if isinstance(geo, dict) else None


def work_done_at(db: Session, problem_ids: list) -> dict:
    """problem id -> when field staff last reported the work done on WhatsApp, if nobody sent
    staff again or reopened it since. The officer still checks and resolves."""
    if not problem_ids:
        return {}
    H = ComplaintAssignmentHistory
    latest = dict(db.execute(select(H.problem_id, func.max(H.created_at)).where(
        H.problem_id.in_(problem_ids), H.event == "staff_done").group_by(H.problem_id)).all())
    reset = dict(db.execute(select(H.problem_id, func.max(H.created_at)).where(
        H.problem_id.in_(list(latest)), H.event.in_(("staff_assigned", "reopened"))).group_by(H.problem_id)).all())
    return {pid: t for pid, t in latest.items() if pid not in reset or t >= reset[pid]}


def _scoped_assignments(user: User):
    """Assignment rows (with their problem and office) the officer may see."""
    return (
        select(ComplaintAssignment, Problem, DepartmentOffice)
        .join(Problem, Problem.id == ComplaintAssignment.problem_id)
        .outerjoin(DepartmentOffice, DepartmentOffice.id == ComplaintAssignment.office_id)
        .where(
            Problem.deleted_at.is_(None),
            ComplaintAssignment.office_id.in_(access_policy.scope_office_ids(user.id, "VIEW_COMPLAINT")),
        )
    )


@router.get("/me")
def me(db: Session = Depends(get_db), user: User = Depends(require_officer)):
    officer = access_policy.active_officer(db, user)
    office = db.get(DepartmentOffice, officer.office_id)
    return {
        "id": officer.id, "name": user.name, "designation": officer.designation, "office": _office_out(office),
        "permissions": sorted(access_policy.permissions_at(db, user, officer.office_id)),
        "verification_status": officer.verification_status,
    }


@router.get("/grievances")
def list_grievances(
    status: Optional[str] = None,
    overdue: bool = False,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_officer),
):
    now = datetime.now(timezone.utc)
    q = _scoped_assignments(user)
    if status:
        wanted = [x.strip() for x in status.upper().split(",") if x.strip()]  # "ASSIGNED,ESCALATED" works too
        q = q.where(ComplaintAssignment.status.in_(wanted))
    if overdue:
        q = q.where(ComplaintAssignment.sla_due_at < now, ComplaintAssignment.status.in_(gr.OPEN_STATUSES))
    total = db.execute(select(func.count()).select_from(q.subquery())).scalar_one()
    rows = db.execute(q.order_by(ComplaintAssignment.sla_due_at.asc().nulls_last(), Problem.created_at.desc())
                      .offset(skip).limit(limit)).all()
    done = work_done_at(db, [p.id for a, p, o in rows if a.status in gr.OPEN_STATUSES])
    return {"total": total, "items": [{**_row(p, a, o, user, now), "work_done_at": done.get(p.id)} for a, p, o in rows]}


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(require_officer)):
    """Counts over the officer's own scope only. Nothing outside it is counted."""
    now = datetime.now(timezone.utc)
    sub = _scoped_assignments(user).with_only_columns(ComplaintAssignment.status, Problem.ai_priority, ComplaintAssignment.sla_due_at).subquery()
    by_status = dict(db.execute(select(sub.c.status, func.count()).group_by(sub.c.status)).all())
    by_priority = {
        (k.value if hasattr(k, "value") else k or "unknown"): n
        for k, n in db.execute(select(sub.c.ai_priority, func.count()).group_by(sub.c.ai_priority)).all()
    }
    open_overdue = db.execute(
        select(func.count()).select_from(sub).where(sub.c.sla_due_at < now, sub.c.status.in_(gr.OPEN_STATUSES))
    ).scalar_one()
    return {"by_status": by_status, "by_priority": by_priority, "overdue": open_overdue, "total": sum(by_status.values())}


@router.get("/analytics")
def analytics(db: Session = Depends(get_db), user: User = Depends(require_officer)):
    """Counts and trends only, over every office the user holds VIEW_ANALYTICS for (the Chief Minister's view).
    No titles, addresses, citizen details or single complaints are returned."""
    if not access_policy.scope_has(db, user, "VIEW_ANALYTICS"):
        raise HTTPException(status_code=403, detail="Analytics permission required")
    now = datetime.now(timezone.utc)
    scope = ComplaintAssignment.office_id.in_(access_policy.scope_office_ids(user.id, "VIEW_ANALYTICS"))
    base = select(ComplaintAssignment.status, ComplaintAssignment.sla_due_at, ComplaintAssignment.district_id,
                  ComplaintAssignment.created_at, Problem.ai_category, Problem.ai_priority).join(
        Problem, Problem.id == ComplaintAssignment.problem_id).where(scope)
    rows = db.execute(base).all()
    names = {d.id: d.name for d in db.execute(select(District)).scalars()}
    by_status, by_district, by_category, by_priority, by_month = {}, {}, {}, {}, {}
    overdue = 0
    for status, due, district_id, created, category, priority in rows:
        by_status[status] = by_status.get(status, 0) + 1
        d = names.get(district_id, "Unknown")
        slot = by_district.setdefault(d, {"district": d, "total": 0, "resolved": 0, "overdue": 0})
        slot["total"] += 1
        slot["resolved"] += status in gr.FINISHED_STATUSES
        if due is not None and due.tzinfo is None:
            due = due.replace(tzinfo=timezone.utc)
        late = bool(due and status in gr.OPEN_STATUSES and due < now)
        slot["overdue"] += late
        overdue += late
        by_category[category or "Uncategorised"] = by_category.get(category or "Uncategorised", 0) + 1
        k = priority.value if hasattr(priority, "value") else (priority or "unknown")
        by_priority[k] = by_priority.get(k, 0) + 1
        if created is not None:
            m = created.strftime("%Y-%m")
            by_month[m] = by_month.get(m, 0) + 1
    total = len(rows)
    finished = sum(n for k, n in by_status.items() if k in gr.FINISHED_STATUSES)
    return {
        "total": total, "overdue": overdue, "resolution_rate": round(finished / total * 100, 1) if total else 0,
        "by_status": by_status, "by_priority": by_priority, "by_category": by_category,
        "by_district": sorted(by_district.values(), key=lambda x: -x["total"]),
        "monthly": [{"month": m, "count": n} for m, n in sorted(by_month.items())],
    }


@router.get("/grievances/{problem_id}")
def get_grievance(problem_id: str, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    try:
        a = gr.load_visible(db, user, problem_id)
    except HTTPException:
        _audit(db, user, "officer.denied_view", problem_id)
        db.commit()
        raise
    p = db.get(Problem, problem_id)
    o = db.get(DepartmentOffice, a.office_id)
    now = datetime.now(timezone.utc)
    perms = access_policy.permissions_at(db, user, a.office_id)
    out = _row(p, a, o, user, now)
    also = db.execute(select(func.count()).select_from(Problem).where(
        Problem.ai_duplicate_of == a.problem_id, Problem.status == ProblemStatusEnum.DUPLICATE, Problem.deleted_at.is_(None))).scalar_one()
    staff = None
    if a.assigned_employee_id:
        from app.models.gov_org import OfficeEmployee
        e = db.get(OfficeEmployee, a.assigned_employee_id)
        staff = {"id": e.id, "name": e.name, "type": e.employee_type, "phone": e.phone} if e else None
    out["work_done_at"] = work_done_at(db, [p.id]).get(p.id) if a.status in gr.OPEN_STATUSES else None
    dept = db.get(GovernmentDepartment, a.department_id) if a.department_id else None
    out["can_forward"] = bool(dept and dept.code == gr.DISTRICT_DEPT and "REASSIGN_COMPLAINT" in perms
                              and a.status not in gr.FINISHED_STATUSES)
    out["fallback_reason"] = (a.evidence or {}).get("reason") if a.method == "district_fallback" else None
    out.update({"also_reported": also, "assigned_staff": staff, "permissions": sorted(perms), "routing": {"method": a.method, "confidence": a.confidence, "evidence": a.evidence}})
    if "VIEW_COMPLAINT_DETAILS" in perms:
        out["description"] = text_for(user, p.description)
        out["ai"] = {"category": p.ai_category, "priority": out["priority"], "tags": p.ai_tags}
        out["evidence"] = [
            {"id": e.id, "type": e.type.value, "file_url": e.file_url, "transcript": text_for(user, e.transcript),
             "removed": e.file_url is None and str(e.meta or "").startswith("photo removed"),
             "geo": _geo_of(e.meta),
             # Field staff photos (WhatsApp "work done") have no uploader; the reporter's have their account.
             "from": "staff" if e.uploaded_by_id is None else ("reporter" if e.uploaded_by_id == p.submitter_id else "official"),
             "created_at": e.created_at.isoformat() if e.created_at else None}
            for e in db.execute(select(Evidence).where(Evidence.problem_id == problem_id)).scalars()
        ]
        hist = db.execute(
            select(ComplaintAssignmentHistory).where(ComplaintAssignmentHistory.problem_id == problem_id)
            .order_by(ComplaintAssignmentHistory.created_at)
        ).scalars().all()
        office_ids = {x for h in hist for x in (h.from_office_id, h.to_office_id) if x}
        names = dict(db.execute(select(DepartmentOffice.id, DepartmentOffice.name).where(DepartmentOffice.id.in_(office_ids))).all()) if office_ids else {}
        out["history"] = [
            {"event": h.event, "at": h.created_at, "from_status": h.from_status, "to_status": h.to_status,
             "from_office": names.get(h.from_office_id), "to_office": names.get(h.to_office_id), "note": h.note}
            for h in hist
        ]
    if "VIEW_CITIZEN_PRIVATE_DATA" in perms:
        s = db.get(User, p.submitter_id)
        out["citizen"] = {"name": s.name} if s else None  # never email or phone
    _audit(db, user, "officer.view", problem_id)
    db.commit()
    return out


class Note(BaseModel):
    note: Optional[str] = Field(default=None, max_length=2000)


class RequiredNote(BaseModel):
    note: str = Field(min_length=3, max_length=2000)


class StatusIn(BaseModel):
    status: str
    note: Optional[str] = Field(default=None, max_length=2000)


class ReassignIn(BaseModel):
    office_id: str
    note: Optional[str] = Field(default=None, max_length=2000)


def _act(db: Session, user: User, name: str, problem_id: str, fn):
    """Run an action, record it, and keep a record of refusals too."""
    try:
        a = fn()
    except HTTPException:
        _audit(db, user, f"officer.denied_{name}", problem_id)
        db.commit()
        raise
    _audit(db, user, f"officer.{name}", problem_id)
    db.commit()
    return {"id": problem_id, "status": a.status, "office_id": a.office_id}


@router.post("/grievances/{problem_id}/accept")
def accept(problem_id: str, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "accept", problem_id, lambda: gr.accept(db, user, problem_id))


@router.post("/grievances/{problem_id}/remarks")
def remark(problem_id: str, body: RequiredNote, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "remark", problem_id, lambda: gr.add_remark(db, user, problem_id, body.note))


@router.post("/grievances/{problem_id}/status")
def status(problem_id: str, body: StatusIn, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "status", problem_id, lambda: gr.set_status(db, user, problem_id, body.status.upper(), body.note))


@router.post("/grievances/{problem_id}/resolve")
def resolve(problem_id: str, body: RequiredNote, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "resolve", problem_id, lambda: gr.resolve(db, user, problem_id, body.note))


@router.post("/grievances/{problem_id}/close")
def close(problem_id: str, body: Note, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "close", problem_id, lambda: gr.close(db, user, problem_id, body.note))


@router.post("/grievances/{problem_id}/reassign")
def reassign(problem_id: str, body: ReassignIn, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "reassign", problem_id, lambda: gr.reassign(db, user, problem_id, body.office_id, body.note))


@router.get("/grievances/{problem_id}/forward-options")
def forward_options(problem_id: str, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return {"items": gr.forward_options(db, user, problem_id)}


@router.post("/grievances/{problem_id}/forward")
def forward(problem_id: str, body: ReassignIn, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "forward", problem_id, lambda: gr.forward(db, user, problem_id, body.office_id, body.note))


class StaffIn(BaseModel):
    employee_id: Optional[str] = None  # none takes the current staff member off
    note: Optional[str] = Field(default=None, max_length=500)


@router.post("/grievances/{problem_id}/assign-staff")
def assign_staff(problem_id: str, body: StaffIn, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "assign_staff", problem_id, lambda: gr.assign_staff(db, user, problem_id, body.employee_id, body.note))


@router.get("/grievances/{problem_id}/staff-options")
def staff_options(problem_id: str, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    """Staff who can be sent to this complaint: the office's own roster and the rosters below it."""
    a = gr.load_visible(db, user, problem_id)
    open_by = dict(db.execute(
        select(ComplaintAssignment.assigned_employee_id, func.count()).where(
            ComplaintAssignment.assigned_employee_id.is_not(None), ComplaintAssignment.status.in_(gr.OPEN_STATUSES)
        ).group_by(ComplaintAssignment.assigned_employee_id)
    ).all())
    offices = {o.id: o for o in db.execute(select(DepartmentOffice).where(DepartmentOffice.id.in_(gr.office_subtree_ids(a.office_id)))).scalars()}
    return {"current": a.assigned_employee_id, "items": [
        {"id": e.id, "name": e.name, "type": e.employee_type, "office": offices[e.office_id].name if e.office_id in offices else None,
         "open_complaints": open_by.get(e.id, 0)} for e in gr.eligible_staff(db, a)]}


@router.post("/grievances/{problem_id}/escalate")
def escalate(problem_id: str, body: Note, db: Session = Depends(get_db), user: User = Depends(require_officer)):
    return _act(db, user, "escalate", problem_id, lambda: gr.escalate(db, user, problem_id, body.note))
