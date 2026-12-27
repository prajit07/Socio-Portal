import secrets
import string
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import hash_password
from app.models.user import User
from app.models.org import University, UniversityMember
from app.models.engagement import AuditLog
from app.models.enums import RoleEnum
from app.schemas.org import UniversityCreate, UniversityOut, UniversityMemberCreate, StudentBulkAdd, UniversitySuggest
from app.services.accounts import find_user_by_email
from app.services.notification_service import create_notification


router = APIRouter(prefix="/universities", tags=["universities"])


def _gen_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "Sc@" + "".join(secrets.choice(alphabet) for _ in range(8))


@router.post("", response_model=UniversityOut, status_code=status.HTTP_201_CREATED)
def create_university(
    payload: UniversityCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role.value not in ("admin", "university_admin"):
        raise HTTPException(status_code=403, detail="Only admin or university_admin can create institutes")
    uni = University(**payload.model_dump())
    db.add(uni)
    db.flush()
    # Link the creator as an admin member of this institute.
    db.add(
        UniversityMember(
            university_id=uni.id,
            user_id=current_user.id,
            member_role="admin",
        )
    )
    db.commit()
    db.refresh(uni)
    return uni


@router.get("", response_model=list[UniversityOut])
def list_universities(
    search: Optional[str] = None,
    limit: int = 100,
    db: Session = Depends(get_db),
):
    q = db.query(University)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            University.name.ilike(like)
            | University.state.ilike(like)
            | University.district.ilike(like)
        )
    return q.order_by(University.name).limit(limit).all()


@router.get("/options", response_model=list[dict])
def list_options(
    search: Optional[str] = None,
    limit: int = 50000,
    db: Session = Depends(get_db),
):
    """Lightweight id+name directory for client-side autocomplete (fetched once)."""
    q = db.query(University.id, University.name)
    if search:
        q = q.filter(University.name.ilike(f"%{search.strip()}%"))
    return [{"id": uid, "name": nm} for uid, nm in q.order_by(University.name).limit(limit).all()]


@router.post("/suggest", response_model=UniversityOut, status_code=status.HTTP_201_CREATED)
def suggest_university(payload: UniversitySuggest, db: Session = Depends(get_db)):
    """Public: let a student add an institution missing from the directory."""
    name = (payload.name or "").strip()
    if not name:
        raise HTTPException(status_code=400, detail="Institution name required")
    existing = db.query(University).filter(University.name.ilike(name)).first()
    if existing:
        return existing
    uni = University(name=name, state=payload.state, verified=False)
    db.add(uni)
    db.commit()
    db.refresh(uni)
    return uni


@router.get("/mine", response_model=list[UniversityOut])
def my_universities(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Institutes where the current user is an admin member (HEI portal scoping)."""
    return (
        db.query(University)
        .join(UniversityMember, UniversityMember.university_id == University.id)
        .filter(
            UniversityMember.user_id == current_user.id,
            UniversityMember.member_role == "admin",
        )
        .order_by(University.name)
        .all()
    )


@router.get("/member-of", response_model=list[dict])
def my_memberships(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Institutes the current user belongs to in any member role
    (admin, student, faculty_mentor) — used to scope team formation."""
    rows = (
        db.query(University, UniversityMember.member_role)
        .join(UniversityMember, UniversityMember.university_id == University.id)
        .filter(UniversityMember.user_id == current_user.id)
        .order_by(University.name)
        .all()
    )
    return [
        {**UniversityOut.model_validate(u).model_dump(mode="json"), "member_role": role}
        for u, role in rows
    ]


class SelfLinkIn(BaseModel):
    department: Optional[str] = None
    roll_number: Optional[str] = None


@router.post("/{university_id}/self-link", response_model=dict)
def self_link_institute(
    university_id: str,
    payload: SelfLinkIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Let a student/faculty member link themselves to an institute without
    waiting for the SPOC to add them. The institute still verifies its roster
    (the member row is visible to the institute admin), but team formation is
    unblocked immediately.

    Membership lets faculty review an institute's proposals. So faculty can only
    do this if they have no institute yet, and then wait for approval again."""
    if current_user.role.value not in ("student", "faculty"):
        raise HTTPException(status_code=403, detail="Only students and faculty can link themselves to an institute")
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    existing = (
        db.query(UniversityMember)
        .filter(UniversityMember.university_id == university_id, UniversityMember.user_id == current_user.id)
        .first()
    )
    if existing:
        return {"ok": True, "already_member": True, "member_role": existing.member_role}
    if current_user.role == RoleEnum.FACULTY:
        if db.query(UniversityMember.id).filter(UniversityMember.user_id == current_user.id).first():
            raise HTTPException(status_code=403, detail="Ask the admin of that institute to add you")
        current_user.is_approved = False
    member = UniversityMember(
        university_id=university_id,
        user_id=current_user.id,
        member_role="faculty_mentor" if current_user.role.value == "faculty" else "student",
        department=payload.department,
        roll_number=payload.roll_number,
    )
    db.add(member)
    create_notification(
        db,
        user_id=current_user.id,
        message=f"You are now linked to {uni.name}.",
    )
    db.commit()
    return {"ok": True, "already_member": False, "member_role": member.member_role}


@router.get("/{university_id}", response_model=UniversityOut)
def get_university(university_id: str, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    return uni


def _require_uni_admin(db: Session, university_id: str, user: User) -> University:
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    if user.role.value == "admin":
        return uni
    member = (
        db.query(UniversityMember)
        .filter_by(university_id=university_id, user_id=user.id, member_role="admin")
        .first()
    )
    if not member:
        raise HTTPException(status_code=403, detail="Only the institute admin can manage its students")
    return uni


@router.post("/{university_id}/members", response_model=dict, status_code=status.HTTP_201_CREATED)
def add_member(
    university_id: str,
    payload: UniversityMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role.value not in ("admin", "university_admin"):
        raise HTTPException(status_code=403, detail="Not permitted")
    _require_uni_admin(db, university_id, current_user)
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    member = UniversityMember(
        university_id=university_id,
        user_id=payload.user_id,
        member_role=payload.member_role,
        department=payload.department,
        roll_number=payload.roll_number,
    )
    db.add(member)
    db.commit()
    return {"ok": True, "id": member.id}


@router.post("/{university_id}/faculty/{user_id}/approve", response_model=dict)
def approve_faculty(
    university_id: str,
    user_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Let a faculty member of this institute log in."""
    _require_uni_admin(db, university_id, current_user)
    if current_user.role not in (RoleEnum.ADMIN, RoleEnum.UNIVERSITY_ADMIN):
        raise HTTPException(status_code=403, detail="Only the institute admin can approve faculty")
    faculty = (
        db.query(User)
        .join(UniversityMember, UniversityMember.user_id == User.id)
        .filter(User.id == user_id, User.role == RoleEnum.FACULTY, UniversityMember.university_id == university_id)
        .first()
    )
    if not faculty:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    if current_user.role != RoleEnum.ADMIN:
        # Approval opens every institute the person belongs to, so it is not
        # enough to run just one of them.
        mine = select(UniversityMember.university_id).where(
            UniversityMember.user_id == current_user.id, UniversityMember.member_role == "admin"
        )
        elsewhere = db.query(UniversityMember.id).filter(
            UniversityMember.user_id == faculty.id, UniversityMember.university_id.not_in(mine)
        )
        if elsewhere.first():
            raise HTTPException(
                status_code=403, detail="This person also belongs to another institute. Ask a site admin to approve them."
            )
    if not faculty.is_approved:
        faculty.is_approved = True
        db.add(AuditLog(user_id=current_user.id, action="approve_faculty", entity_type="user", entity_id=faculty.id))
        db.commit()
    return {"ok": True}


@router.get("/{university_id}/members", response_model=list[dict])
def list_members(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_uni_admin(db, university_id, current_user)
    rows = (
        db.query(UniversityMember, User)
        .join(User, User.id == UniversityMember.user_id)
        .filter(UniversityMember.university_id == university_id)
        .all()
    )
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "member_role": m.member_role,
            "department": m.department,
            "roll_number": m.roll_number,
            "name": u.name,
            "email": u.email,
            "role": u.role.value,
            "is_email_verified": u.is_email_verified,
            "is_approved": u.is_approved,
        }
        for m, u in rows
    ]


@router.get("/{university_id}/students", response_model=list[dict])
def list_students(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """List students of an institute with their department & roll number for clear identification."""
    _require_uni_admin(db, university_id, current_user)
    rows = (
        db.query(UniversityMember, User.name, User.email, User.is_email_verified)
        .join(User, User.id == UniversityMember.user_id)
        .filter(UniversityMember.university_id == university_id, UniversityMember.member_role == "student")
        .all()
    )
    return [
        {
            "id": m.id,
            "user_id": m.user_id,
            "department": m.department,
            "roll_number": m.roll_number,
            "name": name,
            "email": email,
            "is_email_verified": is_email_verified,
        }
        for m, name, email, is_email_verified in rows
    ]


@router.post("/{university_id}/students/bulk", response_model=list[dict], status_code=status.HTTP_201_CREATED)
def bulk_add_students(
    university_id: str,
    payload: StudentBulkAdd,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """HEI portal: create student accounts in bulk from a list.

    Each student gets a User (role=student, pre-verified) linked to this institute
    with their department and roll number so the HEI can identify them. A password is
    generated when not supplied (dev convenience — in production, email it instead).
    """
    _require_uni_admin(db, university_id, current_user)
    results = []
    for item in payload.students:
        if find_user_by_email(db, item.email):
            results.append({"email": item.email, "status": "skipped", "reason": "email already registered"})
            continue
        password = item.password or _gen_password()
        student = User(
            name=item.name,
            email=item.email.strip().lower(),
            password_hash=hash_password(password),
            role=RoleEnum.STUDENT,
            is_email_verified=True,
        )
        db.add(student)
        db.flush()
        db.add(
            UniversityMember(
                university_id=university_id,
                user_id=student.id,
                member_role="student",
                department=item.department,
                roll_number=item.roll_number,
            )
        )
        results.append(
            {"email": item.email, "user_id": student.id, "status": "created", "password": password}
        )
    db.commit()
    return results
