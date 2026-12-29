"""Send a citizen problem to the right office and officer, and move it along afterwards.

The AI only supplies a category. This module decides the rest from stored,
checked records: department rules, the office tree and the officer list. It
never accepts an office, officer or email from the AI or from the client.

Every change is written to the assignment history with who did it. Callers
commit; nothing here commits.
"""
import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.enums import NotificationTypeEnum, ProblemPriorityEnum
from app.models.gov_org import (
    ComplaintAssignment, ComplaintAssignmentHistory, DepartmentCategoryRule, DepartmentOffice,
    GovernmentDepartment, Officer,
)
from app.models.problem import Problem
from app.models.user import User
from app.services import access_policy
from app.services.access_policy import officer_is_current
from app.services.location_matching import (
    LocationNames, names_from_osm, names_from_typed, resolve_district, resolve_office, reverse_osm,
)
from app.services.notification_service import _send_email_async, create_notification

logger = logging.getLogger("grievance_routing")

OPEN_STATUSES = ("ASSIGNED", "ACCEPTED", "IN_PROGRESS", "REASSIGNED", "ESCALATED")
LOCAL_BODY_DEPTS = ("PANCHAYAT", "TOWN_PANCHAYAT", "MUNICIPAL_CORPORATION")  # the rural tree wins a tie
DISTRICT_DEPT = "DISTRICT_ADMIN"  # the safety net: see _district_fallback
PENDING_STATUSES = ("PENDING_DEPARTMENT_REVIEW", "PENDING_LOCATION", "PENDING_OFFICE_MAPPING", "PENDING_OFFICER_MAPPING")
FINISHED_STATUSES = ("RESOLVED", "CLOSED")
_SLA = {
    ProblemPriorityEnum.CRITICAL: "SLA_HOURS_CRITICAL", ProblemPriorityEnum.HIGH: "SLA_HOURS_HIGH",
    ProblemPriorityEnum.MEDIUM: "SLA_HOURS_MEDIUM", ProblemPriorityEnum.LOW: "SLA_HOURS_LOW",
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def sla_deadline(problem: Problem, start: datetime) -> datetime:
    attr = _SLA.get(problem.ai_priority, "SLA_HOURS_MEDIUM")
    return start + timedelta(hours=getattr(settings, attr))


def log_event(db: Session, a: ComplaintAssignment, event: str, *, actor: Optional[User] = None, note: Optional[str] = None,
              from_office: Optional[str] = None, to_office: Optional[str] = None, from_officer: Optional[str] = None,
              to_officer: Optional[str] = None, from_status: Optional[str] = None, to_status: Optional[str] = None) -> None:
    db.add(ComplaintAssignmentHistory(
        assignment_id=a.id, problem_id=a.problem_id, event=event, actor_user_id=actor.id if actor else None, note=note,
        from_office_id=from_office, to_office_id=to_office, from_officer_id=from_officer, to_officer_id=to_officer,
        from_status=from_status, to_status=to_status,
    ))


# ---- choosing the department, office and officer --------------------------------------

_TAXONOMY_IDS: dict[str, str] = {}


def _taxonomy_ids() -> dict[str, str]:
    """slug of a category's id or display name -> its taxonomy id ('Agriculture & Rural' -> 'agriculture')."""
    if not _TAXONOMY_IDS:
        import json
        from pathlib import Path

        try:
            data = json.loads((Path(__file__).resolve().parents[1] / "ml" / "taxonomy.json").read_text(encoding="utf-8"))
            for c in data.get("categories", []):
                _TAXONOMY_IDS[_slug(c["id"])] = c["id"]
                _TAXONOMY_IDS[_slug(c["name"])] = c["id"]
        except (OSError, ValueError, KeyError):
            _TAXONOMY_IDS["_"] = "_"  # unreadable: fall back to plain slugs, and do not retry every call
    return _TAXONOMY_IDS


def _slug(text: Optional[str]) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")


def category_key(category: Optional[str]) -> str:
    """The taxonomy id for an AI category, which is stored either as the id or as the display name."""
    slug = _slug(category)
    return _taxonomy_ids().get(slug, slug)


def choose_department(db: Session, problem: Problem) -> Optional[GovernmentDepartment]:
    """Highest-priority active rule whose category (and keyword, if any) fits the problem."""
    text = " ".join(filter(None, [problem.title, problem.description, problem.evidence_text])).lower()
    rules = db.execute(
        select(DepartmentCategoryRule).where(
            DepartmentCategoryRule.active.is_(True), DepartmentCategoryRule.category_key == category_key(problem.ai_category)
        ).order_by(DepartmentCategoryRule.priority.desc())
    ).scalars().all()
    for r in rules:
        if r.keyword is None or r.keyword in text:
            dept = db.get(GovernmentDepartment, r.department_id)
            if dept is not None and dept.active:
                return dept
    return None


def primary_officer(db: Session, office_id: str) -> Optional[Officer]:
    """The longest-serving current officer posted to the office. Never an inactive one."""
    return db.execute(
        select(Officer).where(Officer.office_id == office_id, officer_is_current()).order_by(Officer.created_at, Officer.id)
    ).scalars().first()


def _location_names(problem: Problem) -> LocationNames:
    """Typed address plus OpenStreetMap for the pin."""
    names = LocationNames(candidates=names_from_typed(problem.address))
    if problem.latitude is not None and problem.longitude is not None:
        data = reverse_osm(problem.latitude, problem.longitude)
        if data and data.get("address"):
            osm = names_from_osm(data["address"])
            names.candidates += osm.candidates
            names.district_hint = osm.district_hint
            names.state_hint = osm.state_hint
            names.osm_display = data.get("display_name")
    return names


def typed_district(db: Session, names: LocationNames) -> Optional[str]:
    """A district the citizen typed by name ("..., Sivaganga"), if any."""
    for cand in names.candidates:
        if cand.source == "typed":
            d = resolve_district(db, cand.text, names.state_hint, strict=True)
            if d:
                return d
    return None


def repair_misplaced(db: Session, limit: int = 20) -> int:
    """Complaints placed by a typed-address lookup that landed outside the district the citizen typed
    (made before that check existed) and that nobody has accepted yet: drop the point and route again."""
    rows = db.execute(
        select(ComplaintAssignment).where(ComplaintAssignment.status.in_(("ASSIGNED", "PENDING_OFFICER_MAPPING")),
                                          ComplaintAssignment.accepted_at.is_(None)).limit(500)
    ).scalars().all()
    from app.services.map_point import locate

    fixed = 0
    for a in rows:
        if fixed >= limit:
            break
        problem = db.get(Problem, a.problem_id)
        if problem is None or not (problem.address or "").strip():
            continue
        typed = typed_district(db, LocationNames(candidates=names_from_typed(problem.address)))
        if not typed or a.district_id == typed:
            continue
        if (a.evidence or {}).get("located_from") != "typed address":
            # The point may also have come from the hourly map fill-in. Only a point that the address
            # lookup gives again (within ~100 m) is ours to drop; a pin the citizen shared is never touched.
            if problem.latitude is None:
                continue
            again = locate(problem.address)
            if not again or abs(again[0] - problem.latitude) > 0.001 or abs(again[1] - problem.longitude) > 0.001:
                continue
        old_office = a.office_id
        problem.latitude = problem.longitude = None
        a.status, a.office_id, a.officer_id = "PENDING_OFFICE_MAPPING", None, None
        log_event(db, a, "rerouted", from_office=old_office, to_status=a.status,
                  note="the map point was outside the district the citizen typed; routed again")
        db.flush()
        route_problem(db, problem, force=True)
        fixed += 1
    return fixed


def _match(db: Session, dept: Optional[GovernmentDepartment], names: LocationNames):
    """(status, dept, office, officer, method, confidence, evidence) for the department and location names."""
    if dept is None:
        return "PENDING_DEPARTMENT_REVIEW", None, None, None, "none", 0.0, {}
    if not names.candidates:
        return ("PENDING_LOCATION", dept, None, None, "none", 0.0,
                {"reason": "no usable location text; the location service may be unreachable"})
    res = resolve_office(db, dept.code, names)
    if dept.code in LOCAL_BODY_DEPTS:
        # A village panchayat, a town panchayat or a city corporation: look in every local-body tree and keep
        # the strongest match (more of the names agreeing with it, then the higher score; earlier trees win a tie).
        for other in LOCAL_BODY_DEPTS:
            if other == dept.code:
                continue
            alt_dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == other)).scalar_one_or_none()
            alt = resolve_office(db, other, names) if alt_dept is not None and alt_dept.active else None
            if alt is not None and alt.status == "matched" and (
                res.status != "matched" or (alt.support, alt.confidence) > (res.support, res.confidence)
            ):
                dept, res = alt_dept, alt
    evidence = {
        "reason": res.reason, "osm": names.osm_display,
        "matches": [{"text": e.candidate, "source": e.source, "office": e.matched, "level": e.level, "score": e.score}
                    for e in res.evidence],
    }
    if res.status == "matched" and res.office is not None:
        officer = primary_officer(db, res.office.id)
        return ("ASSIGNED" if officer else "PENDING_OFFICER_MAPPING", dept, res.office, officer, res.method,
                res.confidence, evidence)
    return "PENDING_OFFICE_MAPPING", dept, None, None, res.method, res.confidence, evidence


def _district_fallback(db: Session, district_id: Optional[str], state_hint: Optional[str]) -> Optional[DepartmentOffice]:
    """The collectorate of the district (else of the state) for a complaint no local office matched,
    so it is never left unseen. Its officer forwards it to the right office."""
    dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == DISTRICT_DEPT,
                                                         GovernmentDepartment.active.is_(True))).scalar_one_or_none()
    if dept is None:
        return None
    base = select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id, DepartmentOffice.active.is_(True))
    if district_id:
        o = db.execute(base.where(DepartmentOffice.level == "district", DepartmentOffice.district_id == district_id)).scalars().first()
        if o is not None:
            return o
    if state_hint:
        from app.services.location_matching import name_score

        tops = db.execute(base.where(DepartmentOffice.level == "state")).scalars().all()
        best = max(((name_score(state_hint, o.name.replace(" State Administration", "")), o) for o in tops),
                   key=lambda x: x[0], default=(0, None))
        if best[0] >= 0.88:
            return best[1]
    return None


def route_problem(db: Session, problem: Problem, *, force: bool = False) -> Optional[ComplaintAssignment]:
    """Create the assignment for a citizen problem. Safe to run twice: the second run changes nothing."""
    if problem.source != "citizen":
        return None
    existing = db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem.id)).scalar_one_or_none()
    if existing is not None and not force:
        return existing
    if existing is not None and existing.status not in PENDING_STATUSES:
        return existing  # already with an officer: only people move it from there

    dept = choose_department(db, problem)
    office = officer = None
    evidence: dict = {}
    method, confidence = "none", 0.0
    names = _location_names(problem)
    status, dept, office, officer, method, confidence, evidence = _match(db, dept, names)
    if office is None and problem.latitude is None and (problem.address or "").strip():
        # No pin and the typed words matched no office ("pothole in Villivakkam market"): find the
        # typed place on the map and let OpenStreetMap name its city and district, then try again.
        # A point outside the district the citizen typed is a different place with the same name
        # ("Kuppam Colony, near Sivaganga" is not the Kuppam Colony in Chennai), so it is not used.
        from app.services.map_point import locate

        point = locate(problem.address)
        if point:
            problem.latitude, problem.longitude = point
            found = _location_names(problem)
            typed = typed_district(db, names)
            if typed and resolve_district(db, found.district_hint, found.state_hint) != typed:
                problem.latitude = problem.longitude = None
            else:
                names = found
                status, dept, office, officer, method, confidence, evidence = _match(db, choose_department(db, problem), names)
                evidence["located_from"] = "typed address"
    district_id = resolve_district(db, names.district_hint, names.state_hint)
    if office is None:
        if district_id is None:
            for cand in names.candidates:
                if cand.source == "typed":
                    district_id = resolve_district(db, cand.text, names.state_hint, strict=True)
                    if district_id:
                        break
        fb = _district_fallback(db, district_id, names.state_hint)
        if fb is not None:
            dept, office = db.get(GovernmentDepartment, fb.department_id), fb
            officer = primary_officer(db, office.id)
            evidence = {**evidence, "fallback_from": status,
                        "reason": "no local office matched the location; sent to the district office to forward"}
            method, confidence = "district_fallback", 0.0
            status = "ASSIGNED" if officer else "PENDING_OFFICER_MAPPING"
    if office is not None:
        district_id = office.district_id or district_id

    now = _now()
    a = existing or ComplaintAssignment(problem_id=problem.id, status=status)
    a.department_id = dept.id if dept else None
    a.district_id = district_id
    a.office_id = office.id if office else None
    a.officer_id = officer.id if officer else None
    a.status, a.method, a.confidence, a.evidence = status, method, confidence, evidence
    if office is not None:
        a.assigned_at, a.sla_due_at = now, sla_deadline(problem, now)
    if existing is None:
        db.add(a)
        try:
            db.flush()
        except IntegrityError:  # another worker created it first
            db.rollback()
            return db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem.id)).scalar_one()
    log_event(db, a, "assigned" if office else "review_queued", to_office=a.office_id, to_officer=a.officer_id,
              to_status=status, note=evidence.get("reason") or None)
    if officer is not None:
        _notify_assignment(db, problem, a, officer, office)
    return a


def adopt_waiting(db: Session, limit: int = 50) -> int:
    """Complaints that reached an office before it had an officer login: give them to the office's
    officer now that there is one, so the officer can accept them. Returns how many moved."""
    # Logins made at the city levels before those levels had default permissions get them now
    # (grant_defaults skips what an officer already holds).
    for officer, office in db.execute(
        select(Officer, DepartmentOffice).join(DepartmentOffice, DepartmentOffice.id == Officer.office_id)
        .where(DepartmentOffice.level.in_(("corporation", "zone")))
    ).all():
        access_policy.grant_defaults(db, officer, office)
    db.flush()
    waiting = db.execute(
        select(ComplaintAssignment).where(ComplaintAssignment.status == "PENDING_OFFICER_MAPPING",
                                          ComplaintAssignment.office_id.is_not(None)).limit(limit)
    ).scalars().all()
    moved = 0
    for a in waiting:
        officer = primary_officer(db, a.office_id)
        if officer is None:
            continue
        a.officer_id, a.status = officer.id, "ASSIGNED"
        log_event(db, a, "officer_found", to_office=a.office_id, to_officer=officer.id,
                  from_status="PENDING_OFFICER_MAPPING", to_status="ASSIGNED", note="the office now has an officer login")
        problem, office = db.get(Problem, a.problem_id), db.get(DepartmentOffice, a.office_id)
        if problem is not None and office is not None:
            _notify_assignment(db, problem, a, officer, office)
        moved += 1
    return moved


def _notify_assignment(db: Session, problem: Problem, a: ComplaintAssignment, officer: Officer, office: DepartmentOffice,
                       subject_prefix: str = "New Citizen Grievance Assigned") -> None:
    """In-app notice, plus an email to a verified address. No citizen contact details are included."""
    create_notification(db, officer.user_id, f"{subject_prefix}: {problem.title}", NotificationTypeEnum.PROBLEM_ROUTED, problem.id)
    if not officer.official_email or officer.is_dev_seed or officer.verification_status != "verified":
        return  # fake or unverified addresses never get real mail
    base = (settings.PUBLIC_BASE_URL or "").rstrip("/")
    due = a.sla_due_at.strftime("%d %b %Y %H:%M UTC") if a.sla_due_at else "not set"
    body = (
        f"Complaint ID: {problem.id}\nCategory: {problem.ai_category or '-'}\nPriority: "
        f"{problem.ai_priority.value if problem.ai_priority else '-'}\nSummary: {problem.title}\n"
        f"Assigned office: {office.name} ({office.level})\nAction deadline: {due}\n\n"
        f"Open it securely: {base}/officer/grievances/{problem.id}\n"
    )
    _send_email_async(officer.official_email, f"{subject_prefix} – {problem.id}", body)


# ---- officer actions ---------------------------------------------------------------------

def load_visible(db: Session, user: User, problem_id: str) -> ComplaintAssignment:
    """The assignment of a complaint the user may see. Anything else is a plain 404."""
    a = db.execute(
        select(ComplaintAssignment).where(
            ComplaintAssignment.problem_id == problem_id,
            ComplaintAssignment.office_id.in_(access_policy.scope_office_ids(user.id, "VIEW_COMPLAINT")),
        )
    ).scalar_one_or_none()
    if a is None:
        raise HTTPException(status_code=404, detail="Complaint not found")
    return a


def _need(db: Session, user: User, permission: str, a: ComplaintAssignment) -> None:
    if not access_policy.can(db, user, permission, a.office_id):
        raise HTTPException(status_code=403, detail="You do not have permission for this action on this complaint")


def _not_finished(a: ComplaintAssignment) -> None:
    if a.status in FINISHED_STATUSES:
        raise HTTPException(status_code=409, detail="This complaint is already resolved or closed")


def _actor_officer(db: Session, user: User) -> Optional[Officer]:
    return access_policy.active_officer(db, user)


def _touch_first_response(a: ComplaintAssignment) -> None:
    if a.first_response_at is None:
        a.first_response_at = _now()


def accept(db: Session, user: User, problem_id: str) -> ComplaintAssignment:
    a = load_visible(db, user, problem_id)
    _need(db, user, "ACCEPT_COMPLAINT", a)
    _not_finished(a)
    if a.status in ("ACCEPTED", "IN_PROGRESS"):
        return a  # asking twice changes nothing
    old = a.status
    a.status, a.accepted_at = "ACCEPTED", _now()
    me = _actor_officer(db, user)
    old_officer, a.officer_id = a.officer_id, me.id if me else a.officer_id
    _touch_first_response(a)
    log_event(db, a, "accepted", actor=user, from_status=old, to_status=a.status, from_officer=old_officer, to_officer=a.officer_id)
    return a


def set_status(db: Session, user: User, problem_id: str, new_status: str, note: Optional[str]) -> ComplaintAssignment:
    if new_status != "IN_PROGRESS":
        raise HTTPException(status_code=422, detail="Only IN_PROGRESS can be set here; use resolve or close")
    a = load_visible(db, user, problem_id)
    _need(db, user, "UPDATE_COMPLAINT_STATUS", a)
    _not_finished(a)
    if a.status not in ("ACCEPTED", "IN_PROGRESS"):
        raise HTTPException(status_code=409, detail="Accept the complaint first")
    old, a.status = a.status, "IN_PROGRESS"
    _touch_first_response(a)
    log_event(db, a, "status", actor=user, from_status=old, to_status=a.status, note=note)
    return a


def add_remark(db: Session, user: User, problem_id: str, note: str) -> ComplaintAssignment:
    a = load_visible(db, user, problem_id)
    _need(db, user, "ADD_OFFICIAL_REMARK", a)
    if a.status == "CLOSED":
        raise HTTPException(status_code=409, detail="This complaint is closed")
    _touch_first_response(a)
    log_event(db, a, "remark", actor=user, note=note)
    return a


def resolve(db: Session, user: User, problem_id: str, note: str) -> ComplaintAssignment:
    a = load_visible(db, user, problem_id)
    _need(db, user, "UPDATE_COMPLAINT_STATUS", a)
    _not_finished(a)
    if a.status not in ("ACCEPTED", "IN_PROGRESS"):
        raise HTTPException(status_code=409, detail="Accept the complaint before resolving it")
    old, a.status, a.resolved_at = a.status, "RESOLVED", _now()
    _touch_first_response(a)
    log_event(db, a, "resolved", actor=user, from_status=old, to_status=a.status, note=note)
    return a


def close(db: Session, user: User, problem_id: str, note: Optional[str]) -> ComplaintAssignment:
    a = load_visible(db, user, problem_id)
    _need(db, user, "CLOSE_COMPLAINT", a)
    if a.status != "RESOLVED":
        raise HTTPException(status_code=409, detail="Only a resolved complaint can be closed")
    a.status, a.closed_at = "CLOSED", _now()
    log_event(db, a, "closed", actor=user, from_status="RESOLVED", to_status="CLOSED", note=note)
    return a


def _move(db: Session, a: ComplaintAssignment, target: DepartmentOffice, status_if_officer: str, event: str,
          actor: User, note: Optional[str]) -> None:
    problem = db.get(Problem, a.problem_id)
    old_office, old_officer, old_status = a.office_id, a.officer_id, a.status
    officer = primary_officer(db, target.id)
    a.office_id, a.officer_id = target.id, officer.id if officer else None
    a.assigned_employee_id = None  # the staff member belongs to the old office
    a.status = status_if_officer if officer else "PENDING_OFFICER_MAPPING"
    a.accepted_at = None
    a.assigned_at = _now()
    log_event(db, a, event, actor=actor, note=note, from_office=old_office, to_office=target.id,
              from_officer=old_officer, to_officer=a.officer_id, from_status=old_status, to_status=a.status)
    if officer is not None and problem is not None:
        _notify_assignment(db, problem, a, officer, target,
                           "Grievance Reassigned" if event == "reassigned" else "Grievance Escalated")


def office_subtree_ids(office_id: str):
    """SQL list of an office and every office below it."""
    import uuid

    from sqlalchemy.orm import aliased

    tree = select(DepartmentOffice.id.label("id")).where(DepartmentOffice.id == office_id).cte(name="sub_" + uuid.uuid4().hex[:8], recursive=True)
    child, parent = aliased(DepartmentOffice), aliased(tree)
    tree = tree.union_all(select(child.id).where(child.parent_id == parent.c.id))
    return select(tree.c.id)


def eligible_staff(db: Session, a: ComplaintAssignment) -> list:
    """Active staff of the complaint's office and of the offices below it."""
    from app.models.gov_org import OfficeEmployee

    return db.execute(
        select(OfficeEmployee).where(OfficeEmployee.active.is_(True), OfficeEmployee.office_id.in_(office_subtree_ids(a.office_id)))
        .order_by(OfficeEmployee.employee_type, OfficeEmployee.name)
    ).scalars().all()


def assign_staff(db: Session, user: User, problem_id: str, employee_id: Optional[str], note: Optional[str]) -> ComplaintAssignment:
    """Send a field staff member to the complaint (or take them off it with employee_id None)."""
    from app.models.gov_org import OfficeEmployee

    a = load_visible(db, user, problem_id)
    _need(db, user, "UPDATE_COMPLAINT_STATUS", a)
    _not_finished(a)
    if a.status in PENDING_STATUSES:
        raise HTTPException(status_code=409, detail="This complaint is not with an office yet")
    if employee_id is None:
        if a.assigned_employee_id:
            old = db.get(OfficeEmployee, a.assigned_employee_id)
            a.assigned_employee_id = None
            log_event(db, a, "staff_removed", actor=user, note=f"{old.name} ({old.employee_type}) taken off" if old else note)
        return a
    emp = db.get(OfficeEmployee, employee_id)
    if emp is None or not emp.active or emp.id not in {e.id for e in eligible_staff(db, a)}:
        raise HTTPException(status_code=422, detail="That staff member cannot be sent to this complaint")
    if a.assigned_employee_id == emp.id:
        return a
    a.assigned_employee_id = emp.id
    _touch_first_response(a)
    log_event(db, a, "staff_assigned", actor=user, note=f"{emp.name} ({emp.employee_type})" + (f": {note}" if note else ""))
    return a


def reassign(db: Session, user: User, problem_id: str, target_office_id: str, note: Optional[str]) -> ComplaintAssignment:
    """Move a complaint to another office of the same department that the actor may reassign into."""
    a = load_visible(db, user, problem_id)
    _need(db, user, "REASSIGN_COMPLAINT", a)
    _not_finished(a)
    target = db.get(DepartmentOffice, target_office_id)
    if target is None or not target.active or target.department_id != a.department_id:
        raise HTTPException(status_code=422, detail="That office cannot take this complaint")
    if target.id == a.office_id:
        return a
    if not access_policy.can(db, user, "REASSIGN_COMPLAINT", target.id):
        raise HTTPException(status_code=403, detail="You can only reassign within your own area")
    _move(db, a, target, "REASSIGNED", "reassigned", user, note)
    return a


FORWARD_LEVELS = ("village", "block", "town_panchayat", "corporation", "zone")


def _forward_source(db: Session, user: User, problem_id: str) -> ComplaintAssignment:
    a = load_visible(db, user, problem_id)
    dept = db.get(GovernmentDepartment, a.department_id) if a.department_id else None
    if dept is None or dept.code != DISTRICT_DEPT:
        raise HTTPException(status_code=409, detail="Only complaints at a district office can be forwarded")
    _need(db, user, "REASSIGN_COMPLAINT", a)
    _not_finished(a)
    return a


def forward_options(db: Session, user: User, problem_id: str) -> list[dict]:
    """Local offices (panchayats, town panchayats, corporations and zones) in the complaint's district."""
    a = _forward_source(db, user, problem_id)
    if not a.district_id:
        return []
    rows = db.execute(
        select(DepartmentOffice, GovernmentDepartment)
        .join(GovernmentDepartment, GovernmentDepartment.id == DepartmentOffice.department_id)
        .where(GovernmentDepartment.code.in_(LOCAL_BODY_DEPTS), GovernmentDepartment.active.is_(True),
               DepartmentOffice.active.is_(True), DepartmentOffice.level.in_(FORWARD_LEVELS),
               DepartmentOffice.district_id == a.district_id)
        .order_by(DepartmentOffice.level, DepartmentOffice.name).limit(1000)
    ).all()
    return [{"id": o.id, "name": o.name.title(), "level": o.level, "department": d.name} for o, d in rows]


def forward(db: Session, user: User, problem_id: str, target_office_id: str, note: Optional[str]) -> ComplaintAssignment:
    """A district office sends a complaint no local office matched to the right local office in its district."""
    a = _forward_source(db, user, problem_id)
    target = db.get(DepartmentOffice, target_office_id)
    dept = db.get(GovernmentDepartment, target.department_id) if target else None
    if (target is None or not target.active or dept is None or dept.code not in LOCAL_BODY_DEPTS
            or target.level not in FORWARD_LEVELS or not a.district_id or target.district_id != a.district_id):
        raise HTTPException(status_code=422, detail="Choose a local office in this district")
    a.department_id = dept.id
    _move(db, a, target, "REASSIGNED", "forwarded", user, note)
    return a


def escalate(db: Session, user: User, problem_id: str, note: Optional[str]) -> ComplaintAssignment:
    """Send a complaint to the parent office, using the department's own tree."""
    a = load_visible(db, user, problem_id)
    _need(db, user, "ESCALATE_COMPLAINT", a)
    _not_finished(a)
    office = db.get(DepartmentOffice, a.office_id)
    parent = db.get(DepartmentOffice, office.parent_id) if office and office.parent_id else None
    if parent is None:
        raise HTTPException(status_code=409, detail="This office is at the top of its department; nowhere to escalate")
    _move(db, a, parent, "ESCALATED", "escalated", user, note)
    return a


def auto_escalate_overdue(db: Session, limit: int = 100) -> int:
    """Send complaints whose deadline has passed to the parent office. Each gets a fresh deadline,
    so it moves up one level at a time, not all the way at once."""
    now = _now()
    rows = db.query(ComplaintAssignment).filter(
        ComplaintAssignment.status.in_(OPEN_STATUSES), ComplaintAssignment.sla_due_at.isnot(None),
        ComplaintAssignment.sla_due_at < now).limit(limit).all()
    moved = 0
    for a in rows:
        office = db.get(DepartmentOffice, a.office_id)
        parent = db.get(DepartmentOffice, office.parent_id) if office and office.parent_id else None
        problem = db.get(Problem, a.problem_id)
        if parent is None or problem is None:
            a.sla_due_at = None  # top of the tree: nothing above to escalate to
            continue
        _move(db, a, parent, "ESCALATED", "escalated", None, f"Not resolved within the deadline at {office.name}")
        a.sla_due_at = sla_deadline(problem, now)
        moved += 1
    db.commit()
    return moved


def citizen_feedback(db: Session, problem: Problem, fixed: bool) -> ComplaintAssignment:
    """The person who reported a resolved complaint says whether it is really fixed. "Not fixed" reopens it."""
    from app.services import notification_service

    a = db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem.id).first()
    if a is None or a.status not in FINISHED_STATUSES or a.resolved_at is None:
        raise HTTPException(status_code=409, detail="This complaint is not resolved")
    resolved = a.resolved_at if a.resolved_at.tzinfo else a.resolved_at.replace(tzinfo=timezone.utc)
    if _now() - resolved > timedelta(days=7):
        raise HTTPException(status_code=409, detail="Too late to reopen")
    old = a.status
    if fixed:
        log_event(db, a, "citizen_confirmed", note="The reporter confirmed it is fixed")
        msg = f"Reporter confirmed it is fixed: {problem.title}"
    else:
        a.status, a.resolved_at, a.closed_at = "IN_PROGRESS", None, None
        a.sla_due_at = sla_deadline(problem, _now())
        log_event(db, a, "reopened", from_status=old, to_status=a.status, note="The reporter says it is NOT fixed")
        msg = f"Reopened, the reporter says it is not fixed: {problem.title}"
    officer = db.get(Officer, a.officer_id) if a.officer_id else None
    if officer is not None:
        from app.models.enums import NotificationTypeEnum

        notification_service.create_notification(db, officer.user_id, msg, NotificationTypeEnum.STATUS_UPDATED, a.problem_id)
    return a
