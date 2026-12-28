"""Tell the WhatsApp bot when a problem reported on WhatsApp changes status.

The bot then messages only the person who reported it. Only problems whose
submitter is a WhatsApp account (wa-<digits>@whatsapp.invalid) are sent, and the
bot checks again that this number really sent that report before messaging.

Any status change is caught: a listener notes problems whose status changed in
a flush, and after the transaction commits each one is POSTed to the bot's
/notify endpoint on a background thread, signed like the bot's own requests:
  X-Bot-Signature: sha256=HMAC(WHATSAPP_BOT_SECRET, "<timestamp>.POST./notify.<body>")
Bulk UPDATE queries skip ORM events, so code that uses them calls mark() itself.
A failed push is not retried here; the bot's hourly check catches it.

Two events from the government side are pushed too (from the assignment history):
  staff_assigned -> {"kind": "job"} to the field staff member's phone, with the work to do
  resolved       -> {"kind": "resolved"} to the WhatsApp reporter, who answers Fixed / Not fixed
"""
import hashlib
import hmac
import json
import logging
import threading
import time

import httpx
from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.problem import Problem
from app.models.user import User

logger = logging.getLogger("whatsapp_notify")

ACCOUNT_DOMAIN = "whatsapp.invalid"
_CHANGED = "wa_status_changed"  # session.info: ids whose status changed in this flush
_EVENTS = "wa_assignment_events"  # session.info: (event, assignment id) added in this flush
PUSHED_EVENTS = ("staff_assigned", "resolved")
_PENDING = "wa_status_push"  # session.info: id -> payload, sent after commit


def _enabled() -> bool:
    return len(settings.WHATSAPP_BOT_SECRET.strip()) >= 32 and bool(settings.WHATSAPP_BOT_URL)


def _phone_of(email: str | None) -> str | None:
    if not email or not email.endswith("@" + ACCOUNT_DOMAIN) or not email.startswith("wa-"):
        return None
    digits = email[3 : -len(ACCOUNT_DOMAIN) - 1]
    return digits if digits.isdigit() and 8 <= len(digits) <= 15 else None


def staff_phone(raw: str | None) -> str | None:
    """Digits with country code; a bare 10-digit number is taken as Indian."""
    digits = "".join(c for c in (raw or "") if c.isdigit()).lstrip("0")
    if len(digits) == 10:
        digits = "91" + digits
    return digits if 11 <= len(digits) <= 15 else None


def _place(problem: Problem) -> str:
    return (problem.address or "").strip()[:300]


def mark_event(db: Session, event_name: str, assignment_id: str) -> None:
    """Queue the WhatsApp message for one assignment event (sent after commit)."""
    from app.models.gov_org import ComplaintAssignment, DepartmentOffice, OfficeEmployee

    if not _enabled() or event_name not in PUSHED_EVENTS:
        return
    a = db.get(ComplaintAssignment, assignment_id)
    problem = db.get(Problem, a.problem_id) if a else None
    if problem is None:
        return
    office = db.get(DepartmentOffice, a.office_id) if a.office_id else None
    office_name = office.name.title() if office else ""
    pending = db.info.setdefault(_PENDING, {})
    if event_name == "staff_assigned":
        emp = db.get(OfficeEmployee, a.assigned_employee_id) if a.assigned_employee_id else None
        phone = staff_phone(emp.phone if emp else None)
        if not phone:
            return
        pending[f"job:{problem.id}"] = {
            "kind": "job", "phone": phone, "problem_id": problem.id, "title": problem.title,
            "description": (problem.description or "")[:500], "place": _place(problem),
            "latitude": problem.latitude, "longitude": problem.longitude,
            "office": office_name, "staff_name": emp.name[:60],
        }
    else:
        submitter = db.get(User, problem.submitter_id)
        phone = _phone_of(submitter.email if submitter else None)
        if phone:
            pending[f"resolved:{problem.id}"] = {
                "kind": "resolved", "phone": phone, "problem_id": problem.id, "title": problem.title, "office": office_name,
            }


def mark(db: Session, problem: Problem) -> None:
    """Queue a push for this problem's current status (sent after commit)."""
    if not _enabled():
        return
    submitter = db.get(User, problem.submitter_id)
    phone = _phone_of(submitter.email if submitter else None)
    if not phone:
        return
    status = problem.status.value if hasattr(problem.status, "value") else str(problem.status)
    db.info.setdefault(_PENDING, {})[problem.id] = {
        "phone": phone,
        "problem_id": problem.id,
        "title": problem.title,
        "status": status,
    }


@event.listens_for(Session, "after_flush")
def _note_changes(session: Session, _ctx) -> None:
    if not _enabled():
        return
    from app.models.gov_org import ComplaintAssignmentHistory

    for obj in session.dirty:
        if isinstance(obj, Problem) and inspect(obj).attrs.status.history.has_changes():
            session.info.setdefault(_CHANGED, set()).add(obj.id)
    for obj in session.new:
        if isinstance(obj, ComplaintAssignmentHistory) and obj.event in PUSHED_EVENTS:
            session.info.setdefault(_EVENTS, []).append((obj.event, obj.assignment_id))


@event.listens_for(Session, "after_flush_postexec")
def _resolve(session: Session, _ctx) -> None:
    ids = session.info.pop(_CHANGED, None)
    for problem_id in ids or ():
        problem = session.get(Problem, problem_id)
        if problem is not None:
            mark(session, problem)
    for event_name, assignment_id in session.info.pop(_EVENTS, None) or ():
        mark_event(session, event_name, assignment_id)


@event.listens_for(Session, "after_commit")
def _send(session: Session) -> None:
    pending = session.info.pop(_PENDING, None)
    if pending:
        threading.Thread(target=_push_all, args=(list(pending.values()),), daemon=True).start()


@event.listens_for(Session, "after_soft_rollback")
def _forget(session: Session, _previous) -> None:
    session.info.pop(_CHANGED, None)
    session.info.pop(_EVENTS, None)
    session.info.pop(_PENDING, None)


def _push_all(payloads: list[dict]) -> None:
    for payload in payloads:
        push(payload)


def push(payload: dict) -> bool:
    body = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode()
    ts = str(int(time.time()))
    signed = f"{ts}.POST./notify.".encode() + body
    signature = "sha256=" + hmac.new(settings.WHATSAPP_BOT_SECRET.strip().encode(), signed, hashlib.sha256).hexdigest()
    try:
        r = httpx.post(
            settings.WHATSAPP_BOT_URL.rstrip("/") + "/notify",
            content=body,
            headers={"Content-Type": "application/json", "X-Bot-Timestamp": ts, "X-Bot-Signature": signature},
            timeout=10,
        )
        logger.info("whatsapp push %s -> %s: %s", payload["problem_id"], payload.get("status") or payload.get("kind"), r.status_code)
        return r.status_code < 300
    except httpx.HTTPError as exc:
        logger.warning("whatsapp push %s failed: %s", payload["problem_id"], exc)
        return False
