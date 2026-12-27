"""Problem reports from the WhatsApp bot.

Only the bot can call these: every request carries
  X-Bot-Timestamp: unix seconds
  X-Bot-Signature: sha256=<hex HMAC-SHA256(WHATSAPP_BOT_SECRET, "<timestamp>.<METHOD>.<path?query>.<body>")>
Requests older than five minutes are refused, so a captured request cannot be replayed later.
Without WHATSAPP_BOT_SECRET every endpoint answers 404.

Each WhatsApp number gets its own citizen account. It is never linked to an
existing account by phone, because profile phone numbers are not verified.
"""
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
MAX_PHOTO_BYTES = 5 * 1024 * 1024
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

    background_tasks.add_task(analyze_new_problem, problem.id)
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
    return [WhatsAppProblemSummary.model_validate(p, from_attributes=True) for p in problems]
