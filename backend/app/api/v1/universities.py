import secrets
import string
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import hash_password
from app.models.user import User
from app.models.org import University, UniversityDepartment, UniversityMember
from app.models.enums import RoleEnum
from app.core.config import settings
from app.models.engagement import AuditLog
from app.schemas.org import FacultyCreate, StudentBulkAdd, StudentCreate, UniversityCreate, UniversityMemberCreate, UniversityOut, UniversitySuggest
from app.core.rate_limit import limit as _limit
from app.services import institution_verify, university_matching
from app.services.accounts import find_user_by_email
from app.services.notification_service import create_notification


router = APIRouter(prefix="/universities", tags=["universities"])


class EmailCheckIn(BaseModel):
    institution_id: str
    email: str


class ActiveIn(BaseModel):
    active: bool


class TransferIn(BaseModel):
    to_user_id: str


class DepartmentIn(BaseModel):
    name: str
    research_areas: list[str] = []


class ProfileIn(BaseModel):
    parent_id: Optional[str] = None  # "" clears it
    departments: Optional[list[DepartmentIn]] = None


class ExpertiseIn(BaseModel):
    expertise: list[str]


@router.post("/registry/check-email", response_model=dict, dependencies=[Depends(_limit("check-email", 30))])
def check_email(payload: EmailCheckIn, db: Session = Depends(get_db)):
    """Tell the sign-up form, before it submits, whether this e-mail can belong to that college."""
    uni = db.get(University, payload.institution_id)
    if not uni or uni.source == "suggested":
        raise HTTPException(status_code=404, detail="College not found")
    r = institution_verify.assess(uni, payload.email)
    return {"level": r.level, "reasons": r.reasons, "domain": r.domain}



def _gen_password() -> str:
    alphabet = string.ascii_letters + string.digits
    return "Sc@" + "".join(secrets.choice(alphabet) for _ in range(8))


@router.post("", response_model=UniversityOut, status_code=status.HTTP_201_CREATED)
def create_university(payload: UniversityCreate, current_user: User = Depends(get_current_user)):
    raise HTTPException(status_code=403, detail="Colleges come from the registry. Sign up as a college head and choose yours.")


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


def _temp_password_for(db: Session, user: User) -> str:
    password = _gen_password()
    user.password_hash = hash_password(password)
    user.must_change_password = True
    return password


@router.patch("/{university_id}/faculty/{user_id}", response_model=dict)
def switch_faculty(university_id: str, user_id: str, payload: ActiveIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Switch a faculty member off (they cannot sign in) or back on. Their students stay."""
    uni = _require_uni_admin(db, university_id, current_user)
    m = db.query(UniversityMember).filter_by(university_id=uni.id, user_id=user_id, member_role="faculty_mentor").first()
    user = db.get(User, user_id) if m else None
    if not user:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    user.is_active = payload.active
    _log(db, current_user, "faculty_switched_on" if payload.active else "faculty_switched_off", uni, user_id)
    db.commit()
    return {"user_id": user_id, "active": user.is_active}


@router.post("/{university_id}/faculty/{user_id}/reset-password", response_model=dict)
def reset_faculty_password(university_id: str, user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    uni = _require_uni_admin(db, university_id, current_user)
    m = db.query(UniversityMember).filter_by(university_id=uni.id, user_id=user_id, member_role="faculty_mentor").first()
    user = db.get(User, user_id) if m else None
    if not user:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    password = _temp_password_for(db, user)
    _log(db, current_user, "faculty_password_reset", uni, user_id)
    db.commit()
    return {"user_id": user_id, "email": user.email, "password": password}


@router.post("/{university_id}/faculty/{user_id}/transfer-students", response_model=dict)
def transfer_students(university_id: str, user_id: str, payload: TransferIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Hand the students a faculty member added over to another faculty member (or to the head)."""
    uni = _require_uni_admin(db, university_id, current_user)
    ok_target = payload.to_user_id == current_user.id or db.query(UniversityMember.id).filter_by(
        university_id=uni.id, user_id=payload.to_user_id, member_role="faculty_mentor").first()
    if not ok_target or payload.to_user_id == user_id:
        raise HTTPException(status_code=422, detail="Choose another faculty member of this college")
    moved = db.query(UniversityMember).filter_by(university_id=uni.id, member_role="student", added_by=user_id).update({"added_by": payload.to_user_id})
    _log(db, current_user, "students_transferred", uni, user_id)
    db.commit()
    return {"moved": moved}


def _student_actor(db: Session, university_id: str, student_id: str, user: User):
    """The student's membership if this user is the head, or the faculty member who added them."""
    uni, only = _students_scope(db, university_id, user)
    m = db.query(UniversityMember).filter_by(university_id=university_id, user_id=student_id, member_role="student").first()
    if not m or (only and m.added_by != only):
        raise HTTPException(status_code=404, detail="Student not found")
    return uni, m


@router.post("/{university_id}/students/{user_id}/reset-password", response_model=dict)
def reset_student_password(university_id: str, user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    uni, _ = _student_actor(db, university_id, user_id, current_user)
    user = db.get(User, user_id)
    password = _temp_password_for(db, user)
    _log(db, current_user, "student_password_reset", uni, user_id)
    db.commit()
    return {"user_id": user_id, "email": user.email, "password": password}


@router.patch("/{university_id}/students/{user_id}", response_model=dict)
def switch_student(university_id: str, user_id: str, payload: ActiveIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    uni, _ = _student_actor(db, university_id, user_id, current_user)
    user = db.get(User, user_id)
    user.is_active = payload.active
    _log(db, current_user, "student_switched_on" if payload.active else "student_switched_off", uni, user_id)
    db.commit()
    return {"user_id": user_id, "active": user.is_active}


# ---------------------------------------------------------------------------
# College profile: affiliating university, departments, research areas, faculty expertise
# ---------------------------------------------------------------------------
def _profile_out(db: Session, uni: University) -> dict:
    parent = db.get(University, uni.parent_id) if uni.parent_id else None
    return {
        "id": uni.id, "name": uni.name, "state": uni.state, "district": uni.district, "verified": uni.verified,
        "parent": {"id": parent.id, "name": parent.name} if parent else None,
        "departments": [{"id": d.id, "name": d.name, "research_areas": d.research_areas or []}
                        for d in sorted(uni.departments, key=lambda d: d.name.lower())],
    }


@router.get("/{university_id}/profile", response_model=dict)
def get_profile(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    return _profile_out(db, uni)


@router.put("/{university_id}/profile", response_model=dict)
def set_profile(university_id: str, payload: ProfileIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The college head says which university the college is affiliated to and what its departments work on."""
    uni = _require_uni_admin(db, university_id, current_user)
    if payload.parent_id is not None:
        if payload.parent_id == "":
            uni.parent_id = None
        else:
            parent = db.get(University, payload.parent_id)
            if not parent or parent.id == uni.id or parent.source == "suggested":
                raise HTTPException(status_code=422, detail="Choose the affiliating university from the registry")
            uni.parent_id = parent.id
    if payload.departments is not None:
        seen = set()
        db.query(UniversityDepartment).filter_by(university_id=uni.id).delete()
        for d in payload.departments[:40]:
            name = d.name.strip()
            if not name or name.lower() in seen:
                continue
            seen.add(name.lower())
            areas = [a.strip() for a in d.research_areas if a.strip()][:15]
            db.add(UniversityDepartment(university_id=uni.id, name=name[:120], research_areas=areas))
    _log(db, current_user, "college_profile_updated", uni)
    db.commit()
    db.refresh(uni)
    return _profile_out(db, uni)


@router.put("/{university_id}/my-expertise", response_model=dict)
def set_expertise(university_id: str, payload: ExpertiseIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """A faculty member lists their own specialisations."""
    m = _faculty_member(db, university_id, current_user)
    if not m:
        raise HTTPException(status_code=403, detail="Only faculty of this college can do this")
    m.expertise = [e.strip() for e in payload.expertise if e.strip()][:20]
    db.commit()
    return {"expertise": m.expertise}


@router.get("/matches", response_model=list[dict])
def matches_for_problem(problem_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Which colleges fit a problem, and why. For government and platform reviewers."""
    from app.models.problem import Problem

    if current_user.role != RoleEnum.GOVERNMENT and not current_user.is_reviewer:
        raise HTTPException(status_code=403, detail="Not permitted")
    p = db.get(Problem, problem_id)
    if not p:
        raise HTTPException(status_code=404, detail="Problem not found")
    return [{"id": m.university.id, "name": m.university.name, "district": m.university.district, "score": m.score, "reasons": m.reasons}
            for m in university_matching.rank(db, p)]


@router.get("/registry", response_model=list[dict])
def registry(q: str = "", state: str = "", district: str = "", kind: str = "", limit: int = 25, db: Session = Depends(get_db)):
    """Search the college registry for the sign-up form. state='all' searches the whole country."""
    qry = db.query(University).filter(
        University.source.is_distinct_from("suggested"), University.verification_status != "rejected"
    )
    state = state or settings.DEFAULT_STATE
    if state.lower() != "all":
        qry = qry.filter(University.state.ilike(state))
    if kind == "university":
        qry = qry.filter(University.name.ilike("%universit%"))
    if district:
        qry = qry.filter(University.district.ilike(district))
    if q.strip():
        for word in q.strip().split()[:5]:
            qry = qry.filter(University.name.ilike(f"%{word}%"))
    rows = qry.order_by(University.name).limit(max(1, min(limit, 50))).all()
    return [{"id": u.id, "name": u.name, "district": u.district, "state": u.state, "type": u.institution_type,
             "domains": u.domains or [], "claimed": bool(u.head_user_id) or u.verification_status in ("verified", "legacy")} for u in rows]


@router.post("/suggest", response_model=UniversityOut, status_code=status.HTTP_201_CREATED)
def suggest_university(payload: UniversitySuggest):
    raise HTTPException(status_code=403, detail="Colleges cannot be added by hand. Choose yours from the registry.")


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
        db.query(University, UniversityMember.member_role, UniversityMember.expertise)
        .join(UniversityMember, UniversityMember.university_id == University.id)
        .filter(UniversityMember.user_id == current_user.id)
        .order_by(University.name)
        .all()
    )
    return [
        {**UniversityOut.model_validate(u).model_dump(mode="json"), "member_role": role, "expertise": exp or []}
        for u, role, exp in rows
    ]


class SelfLinkIn(BaseModel):
    department: Optional[str] = None
    roll_number: Optional[str] = None


@router.post("/{university_id}/self-link", response_model=dict)
def self_link_institute(university_id: str, payload: SelfLinkIn, current_user: User = Depends(get_current_user)):
    raise HTTPException(status_code=403, detail="Your college head adds faculty, and faculty add students. Ask them to create your account.")


@router.get("/{university_id}", response_model=UniversityOut)
def get_university(university_id: str, db: Session = Depends(get_db)):
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    return uni


def _require_uni_admin(db: Session, university_id: str, user: User, *, verified: bool = True) -> University:
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    member = (
        db.query(UniversityMember)
        .filter_by(university_id=university_id, user_id=user.id, member_role="admin")
        .first()
    )
    if not member:
        raise HTTPException(status_code=403, detail="Only the college head can do this")
    if verified and not uni.verified:
        raise HTTPException(status_code=403, detail="Your college is waiting to be verified by the platform reviewers. You can add faculty once it is approved.")
    return uni


def _faculty_member(db: Session, university_id: str, user: User) -> Optional[UniversityMember]:
    return db.query(UniversityMember).filter_by(university_id=university_id, user_id=user.id, member_role="faculty_mentor").first()


def _log(db: Session, user: User, action: str, uni: University, target: Optional[str] = None) -> None:
    db.add(AuditLog(user_id=user.id, action=action, entity_type="university", entity_id=target or uni.id))


@router.post("/{university_id}/members", response_model=dict, status_code=status.HTTP_201_CREATED)
def add_member(
    university_id: str,
    payload: UniversityMemberCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if current_user.role.value != "university_admin":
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


@router.get("/{university_id}/members", response_model=list[dict])
def list_members(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_uni_admin(db, university_id, current_user, verified=False)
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
        }
        for m, u in rows
    ]


def _students_scope(db: Session, university_id: str, user: User):
    """(university, only_added_by or None). Heads see every student, faculty only the ones they created."""
    uni = db.get(University, university_id)
    if not uni:
        raise HTTPException(status_code=404, detail="University not found")
    if db.query(UniversityMember.id).filter_by(university_id=university_id, user_id=user.id, member_role="admin").first():
        return uni, None
    if user.role == RoleEnum.FACULTY and _faculty_member(db, university_id, user):
        return uni, user.id
    raise HTTPException(status_code=403, detail="Only the college head and its faculty can see students")


@router.get("/{university_id}/students", response_model=list[dict])
def list_students(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Students of an institute with department and roll number. Faculty see only the students they added."""
    _, only = _students_scope(db, university_id, current_user)
    q = (
        db.query(UniversityMember, User.name, User.email, User.is_email_verified, User.is_active)
        .join(User, User.id == UniversityMember.user_id)
        .filter(UniversityMember.university_id == university_id, UniversityMember.member_role == "student")
    )
    if only:
        q = q.filter(UniversityMember.added_by == only)
    return [
        {"id": m.id, "user_id": m.user_id, "department": m.department, "roll_number": m.roll_number,
         "name": name, "email": email, "is_email_verified": verified, "added_by": m.added_by, "active": active}
        for m, name, email, verified, active in q.order_by(User.name).all()
    ]


def _create_student(db: Session, uni: University, creator: User, item) -> dict:
    email = item.email.strip().lower()
    if "@" not in email or "." not in email.rpartition("@")[2]:
        return {"email": item.email, "status": "skipped", "reason": "not a valid e-mail address"}
    if find_user_by_email(db, email):
        return {"email": item.email, "status": "skipped", "reason": "email already registered"}
    password = getattr(item, "password", None) or _gen_password()
    student = User(name=item.name.strip(), email=email, password_hash=hash_password(password), role=RoleEnum.STUDENT,
                   phone=getattr(item, "phone", None), is_email_verified=True, must_change_password=True)  # the faculty member vouches for the student
    db.add(student)
    db.flush()
    db.add(UniversityMember(university_id=uni.id, user_id=student.id, member_role="student",
                            department=item.department, roll_number=item.roll_number, added_by=creator.id))
    _log(db, creator, "student_created", uni, student.id)
    return {"email": email, "user_id": student.id, "status": "created", "password": password}


def _student_creator(db: Session, university_id: str, user: User) -> University:
    uni, _ = _students_scope(db, university_id, user)
    if not uni.verified:
        raise HTTPException(status_code=403, detail="Your college is waiting to be verified by the platform reviewers.")
    return uni


@router.post("/{university_id}/students", response_model=dict, status_code=status.HTTP_201_CREATED)
def add_student(university_id: str, payload: StudentCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """A faculty member (or the college head) creates one student account."""
    uni = _student_creator(db, university_id, current_user)
    out = _create_student(db, uni, current_user, payload)
    if out["status"] != "created":
        raise HTTPException(status_code=409, detail=out["reason"])
    db.commit()
    return out


@router.post("/{university_id}/students/bulk", response_model=list[dict], status_code=status.HTTP_201_CREATED)
def bulk_add_students(university_id: str, payload: StudentBulkAdd, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Create many student accounts. Each gets a one-time password that is shown once."""
    uni = _student_creator(db, university_id, current_user)
    results = [_create_student(db, uni, current_user, item) for item in payload.students]
    db.commit()
    return results


# ---------------------------------------------------------------------------
# Faculty: created by the college head, with an e-mail on the college's own domain
# ---------------------------------------------------------------------------
def _college_domains(db: Session, uni: University, head: User) -> list[str]:
    return list(uni.domains or []) or [institution_verify.domain_of(head.email)]


@router.get("/{university_id}/faculty", response_model=list[dict])
def list_faculty(university_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_uni_admin(db, university_id, current_user, verified=False)
    rows = (
        db.query(UniversityMember, User)
        .join(User, User.id == UniversityMember.user_id)
        .filter(UniversityMember.university_id == university_id, UniversityMember.member_role == "faculty_mentor")
        .order_by(User.name).all()
    )
    counts = dict(
        db.query(UniversityMember.added_by, func.count()).filter(
            UniversityMember.university_id == university_id, UniversityMember.member_role == "student"
        ).group_by(UniversityMember.added_by).all()
    )
    return [{"id": m.id, "user_id": u.id, "name": u.name, "email": u.email, "department": m.department,
             "is_email_verified": u.is_email_verified, "active": u.is_active, "expertise": m.expertise or [],
             "students": counts.get(u.id, 0)} for m, u in rows]


@router.post("/{university_id}/faculty", response_model=dict, status_code=status.HTTP_201_CREATED)
def add_faculty(university_id: str, payload: FacultyCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The college head creates a faculty account. The address must be on the college's own domain, and the
    faculty member proves it by entering the code sent there the first time they sign in."""
    uni = _require_uni_admin(db, university_id, current_user)
    email = payload.email.strip().lower()
    domain = institution_verify.domain_of(email)
    allowed = _college_domains(db, uni, current_user)
    if not any(institution_verify._same_or_sub(domain, d) for d in allowed):
        raise HTTPException(status_code=422, detail=f"Faculty must use the college e-mail ({', '.join('@' + d for d in allowed)}).")
    if find_user_by_email(db, email):
        raise HTTPException(status_code=409, detail="That e-mail already has an account")
    password = _gen_password()
    user = User(name=payload.name.strip(), email=email, password_hash=hash_password(password), role=RoleEnum.FACULTY,
                phone=payload.phone, is_email_verified=False, must_change_password=True)
    db.add(user)
    db.flush()
    db.add(UniversityMember(university_id=uni.id, user_id=user.id, member_role="faculty_mentor",
                            department=payload.department, added_by=current_user.id))
    _log(db, current_user, "faculty_created", uni, user.id)
    db.commit()
    return {"user_id": user.id, "email": email, "name": user.name, "department": payload.department, "password": password}


@router.delete("/{university_id}/faculty/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_faculty(university_id: str, user_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Take a faculty member's access away: they leave the college and their password stops working."""
    uni = _require_uni_admin(db, university_id, current_user)
    m = db.query(UniversityMember).filter_by(university_id=uni.id, user_id=user_id, member_role="faculty_mentor").first()
    if not m:
        raise HTTPException(status_code=404, detail="Faculty member not found")
    user = db.get(User, user_id)
    if user:
        user.password_hash = hash_password(secrets.token_urlsafe(24))
    db.delete(m)
    _log(db, current_user, "faculty_removed", uni, user_id)
    db.commit()


# ---------------------------------------------------------------------------
# Registry search (public) and reviewer queue
# ---------------------------------------------------------------------------
@router.get("/registry/meta", response_model=dict)
def registry_meta(db: Session = Depends(get_db)):
    """The state the search starts with, and the states that have colleges."""
    rows = db.query(University.state, func.count()).filter(
        University.state.isnot(None), University.source.is_distinct_from("suggested")).group_by(University.state).order_by(University.state).all()
    return {"default_state": settings.DEFAULT_STATE, "states": [{"state": s, "colleges": n} for s, n in rows]}


@router.get("/registry/districts", response_model=list[str])
def registry_districts(state: str = "", db: Session = Depends(get_db)):
    state = state or settings.DEFAULT_STATE
    q = db.query(University.district).filter(University.district.isnot(None), University.source.is_distinct_from("suggested"))
    if state.lower() != "all":
        q = q.filter(University.state.ilike(state))
    return sorted({d.title() for (d,) in q.distinct().all() if d})


def _require_reviewer(user: User) -> None:
    if user.email.lower() not in settings.reviewer_emails:
        raise HTTPException(status_code=403, detail="Only platform reviewers can do this")


@router.get("/review/pending", response_model=list[dict])
def pending_reviews(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_reviewer(current_user)
    rows = db.query(University, User).join(User, User.id == University.head_user_id).filter(University.verification_status == "pending_review").all()
    return [{"id": u.id, "name": u.name, "district": u.district, "state": u.state, "website": u.website,
             "head_name": h.name, "head_email": h.email, "domain": institution_verify.domain_of(h.email)} for u, h in rows]


class ReviewIn(BaseModel):
    approve: bool
    note: Optional[str] = None


@router.post("/{university_id}/review", response_model=dict)
def review_college(university_id: str, payload: ReviewIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_reviewer(current_user)
    uni = db.get(University, university_id)
    if not uni or uni.verification_status != "pending_review":
        raise HTTPException(status_code=404, detail="No pending review for this college")
    head = db.get(User, uni.head_user_id)
    if head.id == current_user.id:
        raise HTTPException(status_code=403, detail="You cannot approve your own college")
    if payload.approve:
        uni.verification_status, uni.verified = "verified", True
        uni.domains = sorted(set(uni.domains or []) | {institution_verify.domain_of(head.email)})
    else:
        uni.verification_status, uni.verified, uni.head_user_id = "unclaimed", False, None
        db.query(UniversityMember).filter_by(university_id=uni.id, user_id=head.id, member_role="admin").delete()
    _log(db, current_user, "college_approved" if payload.approve else "college_declined", uni)
    create_notification(db, user_id=head.id, message=(f"{uni.name} has been verified. You can now add faculty." if payload.approve
                        else f"{uni.name} could not be verified. {payload.note or ''}".strip()))
    db.commit()
    return {"id": uni.id, "status": uni.verification_status}
