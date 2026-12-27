from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import logging

from app.core.database import get_db
from app.core.dependencies import APPROVAL_PENDING_DETAIL, get_current_user
from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.models.enums import RoleEnum
from app.models.user import User
from app.models.org import Industry, University, UniversityMember
from app.models.problem import Problem, Solution
from app.models.team import Team, TeamMember
from app.models.org import UniversityMember
from app.models.engagement import Comment, Upvote, CitizenProfile, AuditLog
from app.models.routing import RoutingLog, Notification
from app.models.evidence import Evidence
from app.schemas.auth import RegisterIn, TokenOut, UserOut, UserUpdate, PasswordReset
from app.services import otp_service
from app.services.accounts import NEEDS_APPROVAL, find_user_by_email

logger = logging.getLogger("auth")

router = APIRouter(prefix="/auth", tags=["auth"])


class OtpRequest(BaseModel):
    email: EmailStr
    purpose: str = "verify"  # register | verify | login


class OtpVerify(BaseModel):
    email: EmailStr
    code: str
    purpose: str = "verify"


class LoginCodeRequest(BaseModel):
    email: EmailStr
    password: str


class LoginVerify(BaseModel):
    email: EmailStr
    code: str


def _issue_otp_background(db: Session, background_tasks: BackgroundTasks, email: str, purpose: str):
    """Fast OTP path: cooldown check + DB row commit, email sent in background.

    Before: request_otp() did Resend(20s) -> Gmail(20s) -> SMTP(20s) inline,
    blocking login/register for up to 60s. Now returns in ~10ms.
    """
    email = email.strip().lower()
    wait = otp_service.check_cooldown(db, email, purpose)
    if wait > 0:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"OTP already sent. Retry in {wait}s.",
            headers={"Retry-After": str(wait)},
        )
    code = otp_service.create_otp_row(db, email, purpose)
    background_tasks.add_task(otp_service.send_otp_email, email, code, purpose)
    # Opportunistic cleanup keeps otp table small (fast indexed lookups).
    try:
        otp_service.prune_expired(db)
    except Exception:
        pass
    # Only surface the plaintext code when NO email sender is configured (pure
    # local dev). In production the code is delivered by email and must never
    # be exposed in the API response — leaking it would defeat the whole OTP.
    return code if not settings.email_configured else None


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    # Admins are created with `python -m scripts.create_admin`, never publicly.
    if payload.role == RoleEnum.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin accounts cannot be registered here"
        )
    email = payload.email.strip().lower()
    if find_user_by_email(db, email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    # Faculty are approved per institute, so they have to name one.
    if payload.role == RoleEnum.FACULTY and not payload.university_id:
        raise HTTPException(status_code=422, detail="Choose your institute")
    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        phone=payload.phone,
        is_approved=payload.role not in NEEDS_APPROVAL,
    )
    db.add(user)
    # Single flush (not commit) so user + member insert commit atomically.
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )

    # Students and faculty get a member record (department, and roll number for
    # students) so the institute can identify them.
    if payload.role in (RoleEnum.STUDENT, RoleEnum.FACULTY) and payload.university_id:
        uni = db.get(University, payload.university_id)
        if not uni:
            db.rollback()
            raise HTTPException(status_code=404, detail="University not found")
        db.add(
            UniversityMember(
                university_id=payload.university_id,
                user_id=user.id,
                member_role="student" if payload.role == RoleEnum.STUDENT else "faculty_mentor",
                department=payload.department,
                roll_number=payload.roll_number if payload.role == RoleEnum.STUDENT else None,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )
    db.refresh(user)
    return user


def _require_approved(user: User):
    if not user.is_approved:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=APPROVAL_PENDING_DETAIL)


@router.post("/login", response_model=TokenOut)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = find_user_by_email(db, form.username)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this email. Please register first.",
        )
    if not verify_password(form.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials"
        )
    if settings.EMAIL_VERIFICATION_REQUIRED and not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email not verified. Please verify your email address to continue.",
        )
    _require_approved(user)
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return TokenOut(access_token=token)


@router.post("/request-otp")
def request_otp(payload: OtpRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    logger.info("request-otp email=%s purpose=%s", payload.email, payload.purpose)
    email = payload.email.strip().lower()
    dev_code = _issue_otp_background(db, background_tasks, email, payload.purpose)
    return {"detail": "otp_sent", "channel": "email", "dev_code": dev_code}


@router.post("/verify-otp")
def verify_otp(payload: OtpVerify, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    ok = otp_service.verify_otp(db, email, payload.code, payload.purpose)
    if not ok:
        logger.warning("verify-otp FAILED email=%s purpose=%s", payload.email, payload.purpose)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired code")
    user = find_user_by_email(db, payload.email)
    if user and payload.purpose in ("register", "verify"):
        user.is_email_verified = True
        db.commit()
    logger.info("verify-otp OK email=%s purpose=%s", payload.email, payload.purpose)
    return {"detail": "verified", "email_verified": True}


@router.post("/login/request-code")
def login_request_code(payload: LoginCodeRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Step 1 of OTP-gated login: verify credentials, then email a login code."""
    email = payload.email.strip().lower()
    user = find_user_by_email(db, payload.email)
    if not user:
        logger.warning("login/request-code FAILED (unknown email) email=%s", payload.email)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No account found with this email. Please register first.",
        )
    if not verify_password(payload.password, user.password_hash):
        logger.warning("login/request-code FAILED (bad credentials) email=%s", payload.email)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    dev_code = _issue_otp_background(db, background_tasks, email, "login")
    logger.info("login/request-code OK email=%s", payload.email)
    return {"detail": "otp_sent", "channel": "email", "dev_code": dev_code}


@router.post("/login/verify", response_model=TokenOut)
def login_verify(payload: LoginVerify, db: Session = Depends(get_db)):
    """Step 2 of OTP-gated login: verify the code, then issue the JWT."""
    email = payload.email.strip().lower()
    ok = otp_service.verify_otp(db, email, payload.code, "login")
    if not ok:
        logger.warning("login/verify FAILED email=%s", payload.email)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired code")
    user = find_user_by_email(db, payload.email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    if not user.is_email_verified:
        user.is_email_verified = True
        db.commit()
    _require_approved(user)
    token = create_access_token(subject=str(user.id), role=user.role.value)
    logger.info("login/verify OK email=%s role=%s", payload.email, user.role.value)
    return TokenOut(access_token=token)


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserOut)
def update_me(
    payload: UserUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update the authenticated user's own profile (name, phone)."""
    if payload.name is not None:
        current_user.name = payload.name
    if payload.phone is not None:
        current_user.phone = payload.phone
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/reset-password")
def reset_password(payload: PasswordReset, db: Session = Depends(get_db)):
    """Reset a password after OTP verification (purpose='reset').

    Works for both forgotten-password flows and in-app "change password":
    the caller first requests an OTP via /auth/request-otp?purpose=reset, then
    submits it here together with the new password.
    """
    ok = otp_service.verify_otp(db, payload.email.strip().lower(), payload.code, "reset")
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired code"
        )
    user = find_user_by_email(db, payload.email)
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.password_hash = hash_password(payload.new_password)
    user.is_email_verified = True
    db.commit()
    return {"detail": "password_reset"}


@router.delete("/me", status_code=status.HTTP_200_OK)
def delete_my_account(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete the authenticated user's own account (self-service, all roles).

    Removes the user's personal records and orphans the problems / solutions /
    teams they own (their ownership FKs are nullable) rather than cascading a
    destructive delete across the whole related graph.
    """
    uid = current_user.id

    # Strict child rows that reference the user (delete them).
    db.query(Comment).filter(Comment.user_id == uid).delete()
    db.query(Upvote).filter(Upvote.user_id == uid).delete()
    db.query(CitizenProfile).filter(CitizenProfile.user_id == uid).delete()
    db.query(UniversityMember).filter(UniversityMember.user_id == uid).delete()
    db.query(TeamMember).filter(TeamMember.user_id == uid).delete()
    db.query(Notification).filter(Notification.user_id == uid).delete()
    db.query(RoutingLog).filter(RoutingLog.routed_to_id == uid).delete()
    db.query(AuditLog).filter(AuditLog.user_id == uid).delete()
    db.query(Evidence).filter(Evidence.uploaded_by_id == uid).delete()

    # Orphan owned content (keep the data, drop the link to this user).
    db.query(Problem).filter(Problem.submitter_id == uid).update({Problem.submitter_id: None})
    db.query(Solution).filter(Solution.author_id == uid).update({Solution.author_id: None})
    db.query(Industry).filter(Industry.created_by == uid).update({Industry.created_by: None})
    db.query(Team).filter(Team.created_by == uid).update({Team.created_by: None})

    db.delete(current_user)
    db.commit()
    return {"detail": "Account deleted"}
