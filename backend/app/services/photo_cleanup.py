"""Remove evidence photos once a problem is resolved, to save storage.

Only the image files go. The evidence row stays (marked removed), and the problem, its
assignment history, remarks and statuses are untouched. A problem qualifies when its office
assignment has been RESOLVED or CLOSED for longer than the reopen window (the reporter can say
"not fixed" until then), or, without an office assignment, when the problem itself has been
IMPLEMENTED or CLOSED for that long. A reopened complaint has no resolved_at, so it never qualifies.
"""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, exists, or_, select
from sqlalchemy.orm import Session

from app.models.enums import EvidenceTypeEnum, ProblemStatusEnum
from app.models.evidence import Evidence
from app.models.gov_org import ComplaintAssignment
from app.models.problem import Problem
from app.services.storage_service import delete_file

logger = logging.getLogger("photo_cleanup")

KEEP_DAYS = 7  # same as the reporter's reopen window
BATCH = 200
REMOVED_NOTE = "photo removed after the problem was resolved"


def _due(now: datetime):
    cutoff = now - timedelta(days=KEEP_DAYS)
    finished_assignment = exists().where(
        ComplaintAssignment.problem_id == Problem.id,
        ComplaintAssignment.status.in_(("RESOLVED", "CLOSED")),
        ComplaintAssignment.resolved_at.is_not(None),
        ComplaintAssignment.resolved_at < cutoff,
    )
    any_assignment = exists().where(ComplaintAssignment.problem_id == Problem.id)
    finished_problem = and_(
        ~any_assignment,
        Problem.status.in_((ProblemStatusEnum.IMPLEMENTED, ProblemStatusEnum.CLOSED)),
        Problem.updated_at < cutoff,
    )
    return or_(finished_assignment, finished_problem)


def remove_resolved_photos(db: Session, now: datetime | None = None) -> int:
    """Delete due photo files; returns how many photos were removed. Commits."""
    from app.services import grievance_routing as gr

    now = now or datetime.now(timezone.utc)
    rows = db.execute(
        select(Evidence, Problem)
        .join(Problem, Problem.id == Evidence.problem_id)
        .where(Evidence.type == EvidenceTypeEnum.IMAGE, Evidence.file_url.is_not(None), _due(now))
        .limit(BATCH)
    ).all()
    removed: dict[str, int] = {}
    for ev, problem in rows:
        url = ev.file_url
        try:
            delete_file(url)
        except Exception:
            logger.exception("could not delete %s; will try again later", url)
            continue
        ev.file_url = None
        ev.meta = f"{REMOVED_NOTE} on {now:%Y-%m-%d}"
        problem.evidence_urls = [u for u in (problem.evidence_urls or []) if u != url]
        removed[problem.id] = removed.get(problem.id, 0) + 1
    for problem_id, n in removed.items():
        a = db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem_id)).scalar_one_or_none()
        if a is not None:
            gr.log_event(db, a, "photos_removed", note=f"{n} photo(s) removed {KEEP_DAYS} days after the problem was resolved")
    db.commit()
    total = sum(removed.values())
    if total:
        logger.info("removed %d photo(s) from %d resolved problem(s)", total, len(removed))
    return total
