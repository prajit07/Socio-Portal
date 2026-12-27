from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.problem import Solution
from app.models.routing import Notification
from app.models.team import Team
from app.models.user import User
from app.schemas.extra import NotificationOut
from app.services.privacy import text_for

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _links(db: Session, notifications: list[Notification]) -> dict[str, str]:
    """The page each reference opens. A reference is a proposal, team or problem id."""
    ids = {n.reference_id for n in notifications if n.reference_id}
    links = {ref: f"/problems/{ref}" for ref in ids}
    for solution_id, problem_id in db.query(Solution.id, Solution.problem_id).filter(Solution.id.in_(ids)):
        links[solution_id] = f"/problems/{problem_id}/solutions/{solution_id}"
    for (team_id,) in db.query(Team.id).filter(Team.id.in_(ids)):
        links[team_id] = f"/university/teams/{team_id}"
    return links


def _out(notification: Notification, user: User, link: str | None = None) -> NotificationOut:
    # Messages quote problem titles, which citizens write.
    return NotificationOut.model_validate(notification).model_copy(
        update={"message": text_for(user, notification.message), "link": link}
    )


@router.get("", response_model=list[NotificationOut])
def list_notifications(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    rows = (
        db.query(Notification)
        .filter(Notification.user_id == current_user.id)
        .order_by(Notification.created_at.desc())
        .all()
    )
    links = _links(db, rows)
    return [_out(n, current_user, links.get(n.reference_id)) for n in rows]


@router.post("/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    n = db.query(Notification).filter(Notification.id == notification_id).first()
    if not n or n.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    db.refresh(n)
    return _out(n, current_user)


@router.post("/read-all", status_code=status.HTTP_200_OK)
def mark_all_read(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    db.query(Notification).filter(
        Notification.user_id == current_user.id, Notification.is_read.is_(False)
    ).update({Notification.is_read: True})
    db.commit()
    return {"ok": True}
