"""Tell the right people about a problem, based on who posted it and its route.

  innovation       -> university admins + government
  government_only  -> government
  needs_review     -> admins, who choose the route
  government post  -> university admins and/or industry, by audience

Who can *see* a problem is decided in visibility.py; this only notifies.
"""
from sqlalchemy.orm import Session

from app.models.enums import (
    NotificationTypeEnum,
    ProblemAudienceEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum,
    RoleEnum,
    RoutingTypeEnum,
)
from app.models.routing import Notification, RoutingLog
from app.models.user import User

MAX_RECIPIENTS_PER_ROLE = 2000


def _recipients(db: Session, role: RoleEnum):
    return (
        db.query(User.id, User.domain_tags)
        .filter(User.role == role, User.is_approved.is_(True))
        .limit(MAX_RECIPIENTS_PER_ROLE)
        .all()
    )


def _audience_roles(problem) -> list[RoleEnum]:
    if problem.source == ProblemSourceEnum.GOVERNMENT.value:
        both = problem.audience == ProblemAudienceEnum.BOTH.value
        roles = []
        if both or problem.audience == ProblemAudienceEnum.STUDENTS.value:
            roles.append(RoleEnum.UNIVERSITY_ADMIN)
        if both or problem.audience == ProblemAudienceEnum.INDUSTRY.value:
            roles.append(RoleEnum.INDUSTRY)
        return roles
    return {
        ProblemRouteEnum.INNOVATION.value: [RoleEnum.UNIVERSITY_ADMIN, RoleEnum.GOVERNMENT],
        ProblemRouteEnum.GOVERNMENT_ONLY.value: [RoleEnum.GOVERNMENT],
        ProblemRouteEnum.NEEDS_REVIEW.value: [RoleEnum.ADMIN],
    }.get(problem.route, [])


def route_problem(db: Session, problem) -> int:
    """Notify the problem's audience. Returns the number of people notified."""
    db.query(RoutingLog).filter(RoutingLog.problem_id == problem.id).delete()
    if problem.status in (ProblemStatusEnum.DUPLICATE, ProblemStatusEnum.REJECTED):
        return 0

    message = f"New problem routed to you: '{problem.title}'"
    if problem.route == ProblemRouteEnum.NEEDS_REVIEW.value:
        message = f"Choose a route for this problem: '{problem.title}'"
    # Routing logs only have types for universities and industry.
    log_types = {
        RoleEnum.UNIVERSITY_ADMIN: RoutingTypeEnum.UNIVERSITY,
        RoleEnum.INDUSTRY: RoutingTypeEnum.INDUSTRY,
    }
    ai_tags = set(problem.ai_tags or [])
    notified = 0
    for role in _audience_roles(problem):
        for user_id, domain_tags in _recipients(db, role):
            # Industry is only notified about its own domains, if it set any.
            if role == RoleEnum.INDUSTRY and domain_tags and not set(domain_tags) & ai_tags:
                continue
            if role in log_types:
                db.add(RoutingLog(
                    problem_id=problem.id,
                    routed_to_type=log_types[role],
                    routed_to_id=user_id,
                    reason=f"{problem.source}: {problem.audience or problem.route}",
                ))
            db.add(Notification(
                user_id=user_id,
                type=NotificationTypeEnum.PROBLEM_ROUTED,
                message=message,
                reference_id=problem.id,
            ))
            notified += 1
    db.flush()
    return notified
