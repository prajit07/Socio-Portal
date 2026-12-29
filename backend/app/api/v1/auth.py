from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
import logging

from app.core.database import get_db
from app.core.dependencies import get_current_user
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
from app.schemas.auth import PasswordChange, RegisterIn, TokenOut, UserOut, UserUpdate, PasswordReset
from app.services import institution_verify, otp_service
from app.services.accounts import find_user_by_email

logger = logging.getLogger("auth")

from app.core.rate_limit import limit as _limit  # noqa: E402

from app.core.rate_limit import limit as _limit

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
    # Never in production, even when no sender is set up: that would let anyone "prove" any mailbox.
    return code if not settings.email_configured and not settings.is_production else None


# Only these can sign themselves up. Faculty are created by a college head, students by faculty,
# and government accounts by the administrators who run the platform.
PUBLIC_ROLES = (RoleEnum.CITIZEN, RoleEnum.UNIVERSITY_ADMIN, RoleEnum.INDUSTRY)
NEEDS_VERIFIED_EMAIL = (RoleEnum.UNIVERSITY_ADMIN, RoleEnum.FACULTY)


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED, dependencies=[Depends(_limit('register', 10))])
def register(payload: RegisterIn, db: Session = Depends(get_db)):
    if payload.role == RoleEnum.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin accounts are no longer available"
        )
    if payload.role not in PUBLIC_ROLES:
        who = {RoleEnum.FACULTY: "your college head", RoleEnum.STUDENT: "your faculty"}.get(payload.role, "the platform administrators")
        raise HTTPException(status_code=403, detail=f"{payload.role.value.title()} accounts cannot be created here. They are created by {who}.")
    email = payload.email.strip().lower()
    if find_user_by_email(db, email):
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

    uni = None
    if payload.role == RoleEnum.UNIVERSITY_ADMIN:
        # A college head must name a real college from the registry and use its official e-mail.
        inst_id = payload.institution_id or payload.university_id
        uni = db.get(University, inst_id) if inst_id else None
        if uni is None or uni.source == "suggested" or uni.verification_status == "rejected":
            raise HTTPException(status_code=422, detail="Choose your college from the list. If it is missing, contact the platform administrators.")
        if uni.head_user_id or uni.verification_status in ("verified", "legacy"):
            raise HTTPException(status_code=409, detail="This college already has a head. Ask them to add you, or contact the platform administrators.")
        result = institution_verify.assess(uni, email)
        if result.level == "rejected":
            raise HTTPException(status_code=422, detail=" ".join(result.reasons))

    user = User(
        name=payload.name,
        email=email,
        password_hash=hash_password(payload.password),
        role=payload.role,
        phone=payload.phone,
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
    if uni is not None:
        # The college is only theirs once the code sent to that address has been entered (see claim_college).
        db.add(UniversityMember(university_id=uni.id, user_id=user.id, member_role="admin", department=payload.department))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
        )
    db.refresh(user)
    return user


def claim_college(db: Session, user: User) -> dict | None:
    """After a college head proves the mailbox: make them head of the college, or queue it for review.

    Returns None when the user is not a pending college head."""
    if user.role != RoleEnum.UNIVERSITY_ADMIN or not user.is_email_verified:
        return None
    uni = (
        db.query(University)
        .join(UniversityMember, UniversityMember.university_id == University.id)
        .filter(UniversityMember.user_id == user.id, UniversityMember.member_role == "admin")
        .filter(University.head_user_id.is_(None), University.verification_status.in_(("unclaimed", "pending_review")))
        .first()
    )
    if uni is None:
        return None
    result = institution_verify.assess(uni, user.email)
    if result.level == "rejected":
        return {"status": "rejected", "detail": " ".join(result.reasons)}
    uni.head_user_id = user.id
    if result.level == "verified":
        uni.verification_status, uni.verified = "verified", True
    else:
        uni.verification_status, uni.verified = "pending_review", False
    db.add(AuditLog(user_id=user.id, action=f"college_claim_{result.level}", entity_type="university", entity_id=uni.id))
    db.commit()
    return {"status": uni.verification_status, "college": uni.name, "detail": " ".join(result.reasons)}


def _refuse_inactive(user: User):
    if not user.is_active:
        raise HTTPException(status_code=403, detail="This account has been switched off. Contact your college head.")


def _refuse_admin(user: User):
    if user.role == RoleEnum.ADMIN:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Admin accounts are no longer available"
        )


@router.post("/login", response_model=TokenOut, dependencies=[Depends(_limit('login', 20))])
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
    _refuse_admin(user)
    _refuse_inactive(user)
    if user.role in NEEDS_VERIFIED_EMAIL and not user.is_email_verified:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="email_not_verified: sign in with the code sent to your official college e-mail.",
        )
    if settings.is_production and form.password == settings.SEED_SHARED_PASSWORD and not user.must_change_password:
        user.must_change_password = True  # the shared seed password must not stay in use
        db.commit()
    token = create_access_token(subject=str(user.id), role=user.role.value)
    return TokenOut(access_token=token)


@router.post("/request-otp", dependencies=[Depends(_limit('otp', 8))])
def request_otp(payload: OtpRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    logger.info("request-otp email=%s purpose=%s", payload.email, payload.purpose)
    email = payload.email.strip().lower()
    dev_code = _issue_otp_background(db, background_tasks, email, payload.purpose)
    return {"detail": "otp_sent", "channel": "email", "dev_code": dev_code}


@router.post("/verify-otp", dependencies=[Depends(_limit('verify', 15))])
def verify_otp(payload: OtpVerify, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    ok = otp_service.verify_otp(db, email, payload.code, payload.purpose)
    if not ok:
        logger.warning("verify-otp FAILED email=%s purpose=%s", payload.email, payload.purpose)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired code")
    user = find_user_by_email(db, payload.email)
    college = None
    if user and payload.purpose in ("register", "verify"):
        user.is_email_verified = True
        db.commit()
        college = claim_college(db, user)
    logger.info("verify-otp OK email=%s purpose=%s", payload.email, payload.purpose)
    return {"detail": "verified", "email_verified": True, "college": college}


@router.post("/login/request-code", dependencies=[Depends(_limit('otp', 8))])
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
    _refuse_inactive(user)
    dev_code = _issue_otp_background(db, background_tasks, email, "login")
    logger.info("login/request-code OK email=%s", payload.email)
    return {"detail": "otp_sent", "channel": "email", "dev_code": dev_code}


@router.post("/login/verify", response_model=TokenOut, dependencies=[Depends(_limit('verify', 15))])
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
        claim_college(db, user)
    _refuse_admin(user)
    _refuse_inactive(user)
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


@router.post("/change-password")
def change_password(payload: PasswordChange, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Replace the current password (required after a one-time password)."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=400, detail="The current password is not right")
    if payload.new_password == payload.current_password:
        raise HTTPException(status_code=422, detail="Choose a different password")
    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    db.commit()
    return {"detail": "password_changed"}


@router.post("/reset-password", dependencies=[Depends(_limit('reset', 10))])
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
