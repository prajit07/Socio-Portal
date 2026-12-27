from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.models.problem import Problem
from app.models.routing import Notification
from app.models.engagement import AuditLog
from app.models.enums import (
    NotificationTypeEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum,
    RoleEnum,
)
from app.models.org import Industry
from app.schemas.auth import UserOut

router = APIRouter(prefix="/admin", tags=["admin"])


class UserUpdate(BaseModel):
    role: Optional[str] = None
    is_email_verified: Optional[bool] = None
    is_approved: Optional[bool] = None


class StatusUpdate(BaseModel):
    status: ProblemStatusEnum  # anything else is refused with a 422


class BroadcastIn(BaseModel):
    message: str
    role: Optional[str] = None  # if set, only that role; else all users


def _admin_only(current_user: User):
    if current_user.role.value != "admin":
        raise HTTPException(status_code=403, detail="Admin access only")


@router.get("/users", response_model=list[UserOut])
def list_users(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    return db.query(User).order_by(User.created_at.desc()).all()


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, payload: UserUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    u = db.get(User, user_id)
    if not u:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role:
        try:
            u.role = RoleEnum(payload.role)
        except ValueError:
            raise HTTPException(status_code=422, detail="Unknown role")
        # An admin choosing the role is the approval.
        u.is_approved = True
    if payload.is_approved is not None:
        if u.id == current_user.id and not payload.is_approved:
            raise HTTPException(status_code=400, detail="You cannot remove your own approval")
        u.is_approved = payload.is_approved
    if payload.is_email_verified is not None:
        u.is_email_verified = payload.is_email_verified
    db.add(AuditLog(user_id=current_user.id, action="update_user", entity_type="user", entity_id=u.id))
    db.commit()
    db.refresh(u)
    return u


@router.get("/moderation", response_model=list[dict])
def moderation_queue(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    rows = (
        db.query(Problem)
        .filter(Problem.status.in_([ProblemStatusEnum.PENDING_VALIDATION, ProblemStatusEnum.DUPLICATE, ProblemStatusEnum.REJECTED]))
        .order_by(Problem.created_at.desc())
        .all()
    )
    return [
        {"id": p.id, "title": p.title, "status": p.status.value, "ai_category": p.ai_category, "ai_duplicate_of": p.ai_duplicate_of}
        for p in rows
    ]


@router.get("/route-review", response_model=list[dict])
def route_review_queue(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Citizen problems waiting for an admin to choose a route."""
    _admin_only(current_user)
    rows = (
        db.query(Problem)
        .filter(
            Problem.deleted_at.is_(None),
            Problem.source == ProblemSourceEnum.CITIZEN.value,
            Problem.status != ProblemStatusEnum.PENDING_VALIDATION,
            or_(Problem.route.is_(None), Problem.route == ProblemRouteEnum.NEEDS_REVIEW.value),
        )
        .order_by(Problem.created_at.desc())
        .limit(500)
        .all()
    )
    return [
        {
            "id": p.id,
            "title": p.title,
            "description": p.description,
            "status": p.status.value,
            "ai_category": p.ai_category,
            "route": p.route,
            "route_confidence": p.route_confidence,
        }
        for p in rows
    ]


class IndustryOwnerIn(BaseModel):
    user_id: Optional[str] = None  # null removes the owner


@router.get("/industries", response_model=list[dict])
def list_industry_owners(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    rows = (
        db.query(Industry, User.name, User.email)
        .outerjoin(User, User.id == Industry.created_by)
        .order_by(Industry.name)
        .all()
    )
    return [
        {
            "id": industry.id,
            "name": industry.name,
            "verified": industry.verified,
            "owner_id": industry.created_by,
            "owner_name": owner_name,
            "owner_email": owner_email,
        }
        for industry, owner_name, owner_email in rows
    ]


@router.put("/industries/{industry_id}/owner", response_model=dict)
def set_industry_owner(
    industry_id: str,
    payload: IndustryOwnerIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Assign a company profile to an industry account. The owner controls its collaborations."""
    _admin_only(current_user)
    industry = db.get(Industry, industry_id)
    if not industry:
        raise HTTPException(status_code=404, detail="Industry not found")
    if payload.user_id is not None:
        owner = db.get(User, payload.user_id)
        if not owner or owner.role != RoleEnum.INDUSTRY:
            raise HTTPException(status_code=422, detail="The owner must be an industry account")
    industry.created_by = payload.user_id
    db.add(AuditLog(user_id=current_user.id, action="set_industry_owner", entity_type="industry", entity_id=industry_id))
    db.commit()
    return {"id": industry.id, "owner_id": industry.created_by}


@router.post("/problems/{problem_id}/status", response_model=dict)
def set_status(problem_id: str, payload: StatusUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    p = db.get(Problem, problem_id)
    if not p:
        raise HTTPException(status_code=404, detail="Problem not found")
    p.status = payload.status
    db.add(AuditLog(user_id=current_user.id, action="set_status", entity_type="problem", entity_id=p.id))
    db.commit()
    return {"ok": True, "status": p.status.value}


@router.get("/ai-config", response_model=dict)
def ai_config(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    from app.core.config import settings
    return {
        "ai_enabled": settings.ai_enabled,
        "duplicate_threshold": settings.DUPLICATE_THRESHOLD,
        "email_configured": settings.email_configured,
    }


@router.post("/notifications/broadcast", status_code=status.HTTP_201_CREATED)
def broadcast(payload: BroadcastIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _admin_only(current_user)
    q = db.query(User)
    if payload.role:
        q = q.filter(User.role == RoleEnum(payload.role))
    users = q.all()
    for u in users:
        db.add(Notification(user_id=u.id, type=NotificationTypeEnum.GENERIC, message=payload.message))
    db.add(AuditLog(user_id=current_user.id, action="broadcast", entity_type="notification"))
    db.commit()
    return {"ok": True, "recipients": len(users)}
