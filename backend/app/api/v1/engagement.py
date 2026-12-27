from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.enums import RoleEnum
from app.models.user import User
from app.models.engagement import Comment, Upvote
from app.services.privacy import text_for
from app.services.visibility import (
    get_visible_collaboration,
    get_visible_problem,
    get_visible_solution,
)

router = APIRouter(prefix="/engagement", tags=["engagement"])

_VISIBLE_ENTITY = {
    "problem": get_visible_problem,
    "solution": get_visible_solution,
    "collaboration": get_visible_collaboration,
}


def _require_visible(db: Session, user: User, entity_type: str, entity_id: str):
    lookup = _VISIBLE_ENTITY.get(entity_type)
    if lookup is None:
        raise HTTPException(status_code=422, detail="Unknown entity type")
    lookup(db, user, entity_id)


class CommentIn(BaseModel):
    entity_type: str
    entity_id: str
    content: str


@router.post("/comments", response_model=dict, status_code=status.HTTP_201_CREATED)
def create_comment(payload: CommentIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_visible(db, current_user, payload.entity_type, payload.entity_id)
    c = Comment(
        entity_type=payload.entity_type,
        entity_id=payload.entity_id,
        user_id=current_user.id,
        content=payload.content,
    )
    db.add(c)
    db.commit()
    return {"ok": True, "id": c.id}


@router.get("/comments", response_model=list[dict])
def list_comments(entity_type: str, entity_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _require_visible(db, current_user, entity_type, entity_id)
    rows = (
        db.query(Comment, User.name, User.role)
        .join(User, User.id == Comment.user_id)
        .filter(Comment.entity_type == entity_type, Comment.entity_id == entity_id)
        .order_by(Comment.created_at.asc())
        .all()
    )

    def shown(text, role):
        return text_for(current_user, text) if role == RoleEnum.CITIZEN else text

    return [
        {
            "id": c.id,
            "user_id": c.user_id,
            "name": shown(name, role),
            "content": shown(c.content, role),
            "created_at": c.created_at,
        }
        for c, name, role in rows
    ]


class UpvoteIn(BaseModel):
    problem_id: str


@router.post("/upvotes", response_model=dict)
def toggle_upvote(payload: UpvoteIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_visible_problem(db, current_user, payload.problem_id)
    existing = (
        db.query(Upvote)
        .filter(Upvote.problem_id == payload.problem_id, Upvote.user_id == current_user.id)
        .first()
    )
    if existing:
        db.delete(existing)
        db.commit()
        upvoted = False
    else:
        db.add(Upvote(problem_id=payload.problem_id, user_id=current_user.id))
        db.commit()
        upvoted = True
    count = db.query(func.count(Upvote.id)).filter(Upvote.problem_id == payload.problem_id).scalar() or 0
    return {"upvoted": upvoted, "count": count}


@router.get("/upvotes", response_model=dict)
def upvote_count(problem_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    get_visible_problem(db, current_user, problem_id)
    count = db.query(func.count(Upvote.id)).filter(Upvote.problem_id == problem_id).scalar() or 0
    mine = (
        db.query(Upvote)
        .filter(Upvote.problem_id == problem_id, Upvote.user_id == current_user.id)
        .first()
    )
    return {"count": count, "upvoted": bool(mine)}
