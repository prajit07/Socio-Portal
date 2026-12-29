"""Problem status rules. Only government moves a problem.

government_only:  open -> in_review ("Processing") -> implemented ("Completed")
everything else:  stays open to new teams until someone sets it to closed

Teams, proposals and collaborations never change the problem's status; their
progress is tracked per team in team_progress.py.
"""
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.engagement import AuditLog
from app.models.enums import (
    NotificationTypeEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum as S,
    RoleEnum,
)
from app.models.problem import Problem
from app.models.user import User
from app.services.notification_service import create_notification

NOT_ACCEPTING_TEAMS = (S.PENDING_VALIDATION, S.DUPLICATE, S.REJECTED, S.IMPLEMENTED, S.CLOSED)


def is_government_only(problem: Problem) -> bool:
    return problem.route == ProblemRouteEnum.GOVERNMENT_ONLY.value


def allowed_statuses(problem: Problem, user: User) -> list[S]:
    """The statuses this user may move the problem to now."""
    if user.role != RoleEnum.GOVERNMENT:
        return []
    if problem.status == S.PENDING_VALIDATION:
        return []  # the analysis opens it
    if problem.status in (S.DUPLICATE, S.REJECTED):
        return [S.OPEN]  # the duplicate check can be wrong
    if is_government_only(problem):
        return {
            S.OPEN: [S.IN_REVIEW],
            S.IN_REVIEW: [S.IMPLEMENTED, S.OPEN],
            S.IMPLEMENTED: [S.IN_REVIEW],
        }.get(problem.status, [S.OPEN, S.IN_REVIEW])  # older problems with another status
    if problem.source == ProblemSourceEnum.CITIZEN.value and problem.route != ProblemRouteEnum.INNOVATION.value:
        return []  # somebody has to choose a route first
    return [S.OPEN] if problem.status == S.CLOSED else [S.CLOSED]


def change_status(db: Session, problem: Problem, user: User, new_status: S) -> None:
    """Move the problem and tell its poster. The caller commits."""
    if user.role != RoleEnum.GOVERNMENT:
        raise HTTPException(status_code=403, detail="Only government can change the status")
    if new_status == problem.status:
        return
    if new_status not in allowed_statuses(problem, user):
        raise HTTPException(
            status_code=409,
            detail=f"This problem cannot move from {problem.status.value} to {new_status.value}",
        )
    was_duplicate = problem.status == S.DUPLICATE
    problem.status = new_status
    if was_duplicate and new_status == S.OPEN and problem.source == ProblemSourceEnum.CITIZEN.value:
        from app.services.grievance_routing import route_problem as assign_to_office

        problem.ai_duplicate_check, problem.ai_duplicate_of = False, None
        assign_to_office(db, problem)  # it never got its own complaint
    db.add(AuditLog(user_id=user.id, action="set_status", entity_type="problem", entity_id=problem.id))
    if problem.submitter_id and problem.submitter_id != user.id:
        create_notification(
            db,
            user_id=problem.submitter_id,
            message=f"The status of your problem '{problem.title}' has changed.",
            notif_type=NotificationTypeEnum.STATUS_UPDATED,
            reference_id=problem.id,
        )


def require_accepting_teams(problem: Problem) -> None:
    unrouted = problem.source == ProblemSourceEnum.CITIZEN.value and (
        problem.route != ProblemRouteEnum.INNOVATION.value
    )
    if unrouted or problem.status in NOT_ACCEPTING_TEAMS:
        raise HTTPException(status_code=409, detail="This problem is not open to new teams")
