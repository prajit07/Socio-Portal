"""Problem reports from the WhatsApp bot.

Only the bot can call these: every request carries
  X-Bot-Timestamp: unix seconds
  X-Bot-Signature: sha256=<hex HMAC-SHA256(WHATSAPP_BOT_SECRET, "<timestamp>.<METHOD>.<path?query>.<body>")>
Requests older than five minutes are refused, so a captured request cannot be replayed later.
Without WHATSAPP_BOT_SECRET every endpoint answers 404.

Each WhatsApp number gets its own citizen account. It is never linked to an
existing account by phone, because profile phone numbers are not verified.
"""
import logging
import hashlib
import hmac
import secrets
import time
from typing import List, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import hash_password
from app.models.enums import EvidenceTypeEnum, ProblemSourceEnum, ProblemStatusEnum, RoleEnum
from app.models.evidence import Evidence
from app.models.problem import Problem
from app.models.user import User
from app.services.pipeline import analyze_new_problem
from app.services.storage_service import save_file

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])

MAX_SKEW_SECONDS = 300
MAX_PHOTO_BYTES = 12 * 1024 * 1024  # full-size photos sent as a WhatsApp document (GPS kept)
MAX_PHOTOS = 3
ACCOUNT_DOMAIN = "whatsapp.invalid"  # reserved TLD: never a real mailbox


async def verified_body(request: Request) -> bytes:
    """Return the raw body after checking the bot's signature."""
    secret = settings.WHATSAPP_BOT_SECRET.strip()
    if len(secret) < 32:
        raise HTTPException(status_code=404, detail="Not found")

    timestamp = request.headers.get("x-bot-timestamp", "")
    signature = request.headers.get("x-bot-signature", "")
    if not timestamp.isdigit() or abs(time.time() - int(timestamp)) > MAX_SKEW_SECONDS:
        raise HTTPException(status_code=401, detail="Bad signature")

    body = await request.body()
    target = request.url.path + (f"?{request.url.query}" if request.url.query else "")
    signed = f"{timestamp}.{request.method}.{target}.".encode() + body
    expected = "sha256=" + hmac.new(secret.encode(), signed, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        raise HTTPException(status_code=401, detail="Bad signature")
    return body


def _digits(phone: str) -> str:
    digits = "".join(c for c in phone if c.isdigit())
    if not 8 <= len(digits) <= 15:
        raise HTTPException(status_code=422, detail="Invalid phone number")
    return digits


def _account(db: Session, phone: str, name: Optional[str] = None, create: bool = True) -> Optional[User]:
    """The citizen account for this WhatsApp number, created on first report."""
    digits = _digits(phone)
    email = f"wa-{digits}@{ACCOUNT_DOMAIN}"
    user = db.query(User).filter(User.email == email).first()
    if user or not create:
        return user
    user = User(
        name=(name or "").strip()[:120] or f"WhatsApp user ***{digits[-4:]}",
        email=email,
        # Random and never shown: these accounts cannot log in with a password.
        password_hash=hash_password(secrets.token_urlsafe(32)),
        role=RoleEnum.CITIZEN,
        phone=f"+{digits}",
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # the same number reported twice at once
        db.rollback()
        return db.query(User).filter(User.email == email).one()
    db.refresh(user)
    return user


class WhatsAppProblemIn(BaseModel):
    phone: str = Field(min_length=8, max_length=20)
    name: Optional[str] = Field(default=None, max_length=120)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=5000)
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    address: Optional[str] = Field(default=None, max_length=500)

    @field_validator("title", "description", "address", "name")
    @classmethod
    def strip(cls, value):
        return value.strip() if isinstance(value, str) else value


class WhatsAppProblemOut(BaseModel):
    id: str
    title: str
    status: ProblemStatusEnum


@router.post("/problems", response_model=WhatsAppProblemOut, status_code=status.HTTP_201_CREATED)
def create_problem(
    background_tasks: BackgroundTasks,
    body: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """Submit a citizen problem on behalf of a WhatsApp number."""
    try:
        data = WhatsAppProblemIn.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_url=False, include_input=False))

    user = _account(db, data.phone, data.name)
    problem = Problem(
        title=data.title,
        description=data.description,
        latitude=data.latitude,
        longitude=data.longitude,
        address=data.address,
        source=ProblemSourceEnum.CITIZEN.value,
        submitter_id=user.id,
        status=ProblemStatusEnum.PENDING_VALIDATION,
    )
    db.add(problem)
    db.commit()
    db.refresh(problem)

    background_tasks.add_task(analyze_new_problem, problem.id)  # routes it: by the shared pin, else the typed address
    if problem.latitude is None and problem.address:
        from app.services.map_point import place_later

        # Afterwards, so only a real pin ever steers the routing; this point is just for the map.
        background_tasks.add_task(place_later, problem.id)
    return WhatsAppProblemOut(id=problem.id, title=problem.title, status=problem.status)


def _image_extension(content: bytes) -> Optional[str]:
    """Recognise the image from its first bytes, not from what the sender claims."""
    if content[:3] == b"\xff\xd8\xff":
        return ".jpg"
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return ".png"
    if content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    return None


@router.post("/problems/{problem_id}/photos", status_code=status.HTTP_201_CREATED)
def add_photo(
    problem_id: str,
    phone: str = Query(...),
    body: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """Attach one photo (raw JPEG, PNG or WebP bytes) to a problem this number reported."""
    user = _account(db, phone, create=False)
    problem = db.get(Problem, problem_id)
    if user is None or problem is None or problem.submitter_id != user.id or problem.deleted_at:
        raise HTTPException(status_code=404, detail="Problem not found")
    if len(body) > MAX_PHOTO_BYTES:
        raise HTTPException(status_code=413, detail="Photo too large")
    extension = _image_extension(body)
    if extension is None:
        raise HTTPException(status_code=415, detail="Only JPEG, PNG or WebP photos")

    count = (
        db.query(Evidence)
        .filter(Evidence.problem_id == problem_id, Evidence.uploaded_by_id == user.id)
        .count()
    )
    if count >= MAX_PHOTOS:
        raise HTTPException(status_code=409, detail="Photo limit reached")

    file_url = save_file(body, f"whatsapp{extension}")
    db.add(Evidence(problem_id=problem_id, type=EvidenceTypeEnum.IMAGE, file_url=file_url, uploaded_by_id=user.id))
    # The problem page lists evidence_urls; assign a new list so the JSON change is saved.
    problem.evidence_urls = [*(problem.evidence_urls or []), file_url]
    db.commit()
    return {"photos": count + 1}


class WhatsAppProblemSummary(BaseModel):
    id: str
    title: str
    status: ProblemStatusEnum
    ai_category: Optional[str] = None
    office: Optional[str] = None  # the government office handling it, e.g. "Aravayal"
    handling: Optional[str] = None  # the office's own status: ASSIGNED, IN_PROGRESS, RESOLVED, PENDING_...
    latitude: Optional[float] = None  # the map point: the reporter's pin, or found from the typed address
    longitude: Optional[float] = None


@router.get("/problems", response_model=List[WhatsAppProblemSummary])
def list_problems(
    phone: str = Query(...),
    _: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """The latest problems this WhatsApp number reported."""
    user = _account(db, phone, create=False)
    if user is None:
        return []
    problems = (
        db.query(Problem)
        .filter(Problem.submitter_id == user.id, Problem.deleted_at.is_(None))
        .order_by(Problem.created_at.desc())
        .limit(5)
        .all()
    )
    from app.models.gov_org import ComplaintAssignment, DepartmentOffice

    found = {
        a.problem_id: (a, o) for a, o in db.query(ComplaintAssignment, DepartmentOffice)
        .outerjoin(DepartmentOffice, DepartmentOffice.id == ComplaintAssignment.office_id)
        .filter(ComplaintAssignment.problem_id.in_([p.id for p in problems]))
    } if problems else {}
    out = []
    for p in problems:
        row = WhatsAppProblemSummary.model_validate(p, from_attributes=True)
        a, o = found.get(p.id, (None, None))
        if a is not None:
            row.handling = a.status
            row.office = o.name.title() if o else None
        out.append(row)
    return out


# ---- places for the WhatsApp report form ----------------------------------------------
# The form offers district -> block or town panchayat -> village panchayat, taken from the
# panchayat office trees, so the place a citizen picks always names a real office.

MAX_PLACES = 200  # a WhatsApp dropdown holds at most 200 options


class PlaceOut(BaseModel):
    id: str
    title: str


class PlacesOut(BaseModel):
    districts: List[PlaceOut] = []
    blocks: List[PlaceOut] = []
    towns: List[PlaceOut] = []
    villages: List[PlaceOut] = []


@router.get("/places", response_model=PlacesOut)
def list_places(
    district: Optional[str] = Query(default=None, max_length=20),
    block: Optional[str] = Query(default=None, max_length=20),
    _: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """No filter: districts. district=<id>: its blocks and town panchayats. block=<office id>: its villages."""
    from app.models.gov_org import DepartmentOffice, GovernmentDepartment
    from app.models.jurisdiction import District

    def offices(dept_code: str, level: str, **where):
        q = (
            db.query(DepartmentOffice)
            .join(GovernmentDepartment, GovernmentDepartment.id == DepartmentOffice.department_id)
            .filter(GovernmentDepartment.code == dept_code, DepartmentOffice.level == level,
                    DepartmentOffice.active.is_(True))
        )
        for column, value in where.items():
            q = q.filter(getattr(DepartmentOffice, column) == value)
        return [PlaceOut(id=o.id, title=o.name.title()[:80])
                for o in q.order_by(DepartmentOffice.name).limit(MAX_PLACES)]

    if block:
        return PlacesOut(villages=offices("PANCHAYAT", "village", parent_id=block))
    if district:
        towns = offices("MUNICIPAL_CORPORATION", "corporation", district_id=district) + \
            offices("TOWN_PANCHAYAT", "town_panchayat", district_id=district)  # cities first
        return PlacesOut(blocks=offices("PANCHAYAT", "block", district_id=district), towns=towns[:MAX_PLACES])
    def district_ids(dept_codes, levels):
        return {
            o.district_id for o in db.query(DepartmentOffice.district_id)
            .join(GovernmentDepartment, GovernmentDepartment.id == DepartmentOffice.department_id)
            .filter(GovernmentDepartment.code.in_(dept_codes), DepartmentOffice.level.in_(levels),
                    DepartmentOffice.active.is_(True), DepartmentOffice.district_id.is_not(None))
            .distinct()
        }

    ids = district_ids(("PANCHAYAT", "TOWN_PANCHAYAT"), ("block", "town_panchayat"))
    # Cities too (Chennai has no panchayat), but only in the states the panchayat lists cover:
    # a WhatsApp list holds at most 200 districts.
    states = {d.state_id for d in db.query(District.state_id).filter(District.id.in_(ids))} if ids else set()
    cities = district_ids(("MUNICIPAL_CORPORATION",), ("corporation",))
    if cities and states:
        ids |= {d.id for d in db.query(District.id).filter(District.id.in_(cities), District.state_id.in_(states))}
    rows = db.query(District).filter(District.id.in_(ids)).order_by(District.name).limit(MAX_PLACES).all() if ids else []
    return PlacesOut(districts=[PlaceOut(id=d.id, title=d.name[:80]) for d in rows])


# ---- field staff and the reporter's "was it fixed?" answer ----------------------------

REOPEN_DAYS = 7  # a reporter can say "not fixed" up to a week after the office resolved it


def _staff_assignment(db: Session, problem_id: str, phone: str):
    """The open assignment of this problem whose field staff member has this phone number."""
    from app.models.gov_org import ComplaintAssignment, OfficeEmployee
    from app.services import grievance_routing as gr
    from app.services.whatsapp_notify import staff_phone

    digits = _digits(phone)
    a = db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem_id).first()
    emp = db.get(OfficeEmployee, a.assigned_employee_id) if a and a.assigned_employee_id else None
    if emp is None or not emp.active or staff_phone(emp.phone) != digits:
        raise HTTPException(status_code=404, detail="No such job for this number")
    if a.status in gr.FINISHED_STATUSES:
        raise HTTPException(status_code=409, detail="This complaint is already resolved or closed")
    return a, emp


def _tell_officer(db: Session, a, message: str) -> None:
    from app.models.enums import NotificationTypeEnum
    from app.models.gov_org import Officer
    from app.services.notification_service import create_notification

    officer = db.get(Officer, a.officer_id) if a.officer_id else None
    if officer is not None:
        create_notification(db, officer.user_id, message, NotificationTypeEnum.STATUS_UPDATED, a.problem_id)


def geo_required(problem: Problem) -> bool:
    """Does field staff's "work done" photo for this complaint have to prove where it was taken?"""
    from app.services.grievance_routing import category_key

    wanted = {c.strip().lower() for c in settings.GEO_PHOTO_CATEGORIES.split(",") if c.strip()}
    return "*" in wanted or category_key(problem.ai_category) in wanted


def distance_m(lat1: float, lng1: float, lat2: float, lng2: float) -> int:
    import math

    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2
    return round(6_371_000 * 2 * math.asin(math.sqrt(a)))


@router.get("/jobs/{problem_id}")
def staff_job(problem_id: str, phone: str = Query(...), _: bytes = Depends(verified_body), db: Session = Depends(get_db)):
    """What the bot needs before asking for the "work done" photo."""
    _staff_assignment(db, problem_id, phone)
    problem = db.get(Problem, problem_id)
    return {"id": problem_id, "title": problem.title, "geo_required": geo_required(problem),
            "max_meters": settings.GEO_PHOTO_MAX_METERS}


@router.post("/jobs/{problem_id}/done")
def staff_done(
    problem_id: str,
    phone: str = Query(...),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lng: Optional[float] = Query(default=None, ge=-180, le=180),
    geo: Optional[str] = Query(default=None, pattern="^(location|exif)$"),  # where lat/lng came from
    body: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """The field staff member says the work is done, with a photo (raw JPEG / PNG / WebP) that is optional
    unless the category needs a geo-verified photo (photo + where it was taken). The officer still resolves
    the complaint: this only records the report and tells them."""
    import json

    from app.services import grievance_routing as gr

    a, emp = _staff_assignment(db, problem_id, phone)
    problem = db.get(Problem, problem_id)
    located = lat is not None and lng is not None and geo is not None
    if geo_required(problem) and not (body and located):
        raise HTTPException(status_code=422, detail={"code": "geo_needed",
                                                     "message": "A photo with the place it was taken is needed"})
    far = None
    if located and problem.latitude is not None and problem.longitude is not None:
        far = distance_m(lat, lng, problem.latitude, problem.longitude)
        if far > settings.GEO_PHOTO_MAX_METERS:
            raise HTTPException(status_code=422, detail={"code": "too_far", "distance_m": far,
                                                         "max_m": settings.GEO_PHOTO_MAX_METERS})
    photo = None
    if body:
        if len(body) > MAX_PHOTO_BYTES:
            raise HTTPException(status_code=413, detail="Photo too large")
        extension = _image_extension(body)
        if extension is None:
            raise HTTPException(status_code=415, detail="Only JPEG, PNG or WebP photos")
        photo = save_file(body, f"staff{extension}")
        meta = json.dumps({"geo": {"lat": round(lat, 6), "lng": round(lng, 6), "source": geo, "distance_m": far}}) if located else None
        db.add(Evidence(problem_id=problem_id, type=EvidenceTypeEnum.IMAGE, file_url=photo, uploaded_by_id=None, meta=meta))
        problem.evidence_urls = [*(problem.evidence_urls or []), photo]
    where = ""
    if located and photo:
        where = " with a geo-verified photo" + (f" ({far} m from the complaint)" if far is not None else "")
    elif photo:
        where = " with a photo"
    gr.log_event(db, a, "staff_done", note=f"{emp.name} ({emp.employee_type}) reported the work done on WhatsApp{where}")
    _tell_officer(db, a, f"Field staff {emp.name} reported work done: {problem.title}")
    db.commit()
    return {"ok": True, "photo": bool(photo), "distance_m": far}


@router.post("/problems/{problem_id}/feedback")
def reporter_feedback(
    problem_id: str,
    phone: str = Query(...),
    fixed: bool = Query(...),
    _: bytes = Depends(verified_body),
    db: Session = Depends(get_db),
):
    """The reporter's answer after the office resolved their complaint. "Not fixed" reopens it."""
    from datetime import datetime, timedelta, timezone

    from app.models.gov_org import ComplaintAssignment
    from app.services import grievance_routing as gr

    user = _account(db, phone, create=False)
    problem = db.get(Problem, problem_id)
    if user is None or problem is None or problem.submitter_id != user.id or problem.deleted_at:
        raise HTTPException(status_code=404, detail="Problem not found")
    a = db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem_id).first()
    if a is None or a.status not in gr.FINISHED_STATUSES or a.resolved_at is None:
        raise HTTPException(status_code=409, detail="This complaint is not resolved")
    resolved_at = a.resolved_at if a.resolved_at.tzinfo else a.resolved_at.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - resolved_at > timedelta(days=REOPEN_DAYS):
        raise HTTPException(status_code=409, detail="Too late to reopen")

    if fixed:
        gr.log_event(db, a, "citizen_confirmed", note="The reporter confirmed on WhatsApp that it is fixed")
        _tell_officer(db, a, f"Reporter confirmed it is fixed: {problem.title}")
        db.commit()
        return {"status": a.status}
    old = a.status
    a.status, a.resolved_at, a.closed_at = "IN_PROGRESS", None, None
    gr.log_event(db, a, "reopened", from_status=old, to_status=a.status,
                 note="The reporter said on WhatsApp that it is NOT fixed")
    _tell_officer(db, a, f"Reopened, the reporter says it is not fixed: {problem.title}")
    db.commit()
    return {"status": a.status}


@router.post("/maintenance/photo-cleanup")
def photo_cleanup(_: bytes = Depends(verified_body), db: Session = Depends(get_db)):
    """Called by the bot's hourly timer: remove photos of problems resolved over a week ago."""
    from app.services.photo_cleanup import remove_resolved_photos

    return {"removed": remove_resolved_photos(db)}


@router.post("/maintenance/escalate-overdue")
def escalate_overdue(_: bytes = Depends(verified_body), db: Session = Depends(get_db)):
    """Called by the bot's hourly timer: move complaints past their deadline up one office."""
    from app.services import grievance_routing as gr

    return {"escalated": gr.auto_escalate_overdue(db)}


@router.post("/maintenance/map-points")
def map_points(_: bytes = Depends(verified_body), db: Session = Depends(get_db)):
    """Called by the bot's hourly timer: put a few reports without a location pin on the map."""
    from app.services.map_point import fill_missing

    return {"placed": fill_missing(db)}


@router.post("/maintenance/reroute-pending")
def reroute_pending(_: bytes = Depends(verified_body), db: Session = Depends(get_db)):
    """Called by the bot's hourly timer: try again to route a few complaints that no office took,
    now that the corporation and district offices exist (each may look its address up on the map)."""
    from sqlalchemy import func, select

    from app.models.gov_org import ComplaintAssignment
    from app.models.problem import Problem
    from app.services import grievance_routing as gr
    from app.services.office_trees import ensure_built

    built = ensure_built(db)
    if built:
        logging.getLogger("whatsapp").info("built office trees: %s", built)
    rows = db.execute(
        select(ComplaintAssignment.problem_id).where(
            ComplaintAssignment.office_id.is_(None),
            ComplaintAssignment.status.in_(("PENDING_DEPARTMENT_REVIEW", "PENDING_LOCATION", "PENDING_OFFICE_MAPPING")),
        ).order_by(func.random()).limit(5)
    ).scalars().all()
    moved = 0
    for pid in rows:
        p = db.get(Problem, pid)
        if p is None:
            continue
        a = gr.route_problem(db, p, force=True)
        db.commit()
        moved += bool(a is not None and a.office_id)
    repaired = gr.repair_misplaced(db)
    db.commit()
    adopted = gr.adopt_waiting(db)
    db.commit()
    return {"tried": len(rows), "routed": moved, "adopted": adopted, "repaired": repaired, **({"built": built} if built else {})}
