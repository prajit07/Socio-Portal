"""End-to-end AI pipeline for a problem (plan.txt §3 & §8).

Submitted problem
  -> AI validation / categorization + priority (ai_categorization)
  -> duplicate detection (duplicate_detection)
  -> audience route, citizen problems only (route_classifier)
  -> routing engine (routing_engine)

The first run opens the problem, sets its route and notifies people. Later runs
(a new voice note, "Re-run AI") refresh the category, tags and priority only:
they never change the status, and never a route that has been decided.

If the AI refuses a new problem with 429 (too many requests), the problem opens
in Route review and the AI is asked again in the background, waiting longer each
time. Government is only notified once there is an answer or no try is left.
"""
import logging
import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.problem import Problem
from app.models.tag import Tag, ProblemTag
from app.models.enums import (
    NotificationTypeEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum,
)
from app.models.routing import Notification
from app.models.classification_feedback import ClassificationFeedback
from app.core.config import settings
from app.services import ai_categorization, duplicate_detection, route_classifier, routing_engine
from app.services.privacy import has_contact_details
from app.services.duplicate_detection import generate_embedding, _PGVECTOR_AVAILABLE
from app.services import whatsapp_notify

logger = logging.getLogger("pipeline")


def _apply_ai_route(db: Session, problem: Problem) -> tuple[bool, bool]:
    """Ask the AI for a route and save it. Returns (route saved, AI was rate limited)."""
    decision = route_classifier.classify_route(problem.title, problem.description, problem.ai_category)
    if problem.route and not decision.answered:
        return False, decision.rate_limited
    # The conditional update means a person who chose a route while the AI was
    # thinking always wins.
    changed = (
        db.query(Problem)
        .filter(Problem.id == problem.id, Problem.route_set_by.is_distinct_from("manual"))
        .update(
            {
                Problem.route: decision.route.value,
                Problem.route_confidence: decision.confidence,
                Problem.route_set_by: "ai",
                Problem.route_updated_at: datetime.now(timezone.utc),
            },
            synchronize_session=False,
        )
    )
    db.refresh(problem, ["route", "route_confidence", "route_set_by", "route_updated_at"])
    return bool(changed), decision.rate_limited


def _open_problem(db: Session, problem: Problem, status: ProblemStatusEnum) -> bool:
    """Leave pending_validation exactly once, even if two runs overlap."""
    opened = (
        db.query(Problem)
        .filter(Problem.id == problem.id, Problem.status == ProblemStatusEnum.PENDING_VALIDATION)
        .update({Problem.status: status}, synchronize_session=False)
    )
    db.refresh(problem, ["status"])
    if opened:
        whatsapp_notify.mark(db, problem)  # bulk UPDATE skips the ORM listener
    return bool(opened)


def open_after_failure(db: Session, problem: Problem) -> None:
    """The analysis crashed: still open the problem, and let government route it."""
    if problem.source == ProblemSourceEnum.CITIZEN.value and problem.route is None:
        problem.route = ProblemRouteEnum.NEEDS_REVIEW.value
        problem.route_set_by = "ai"
        problem.route_updated_at = datetime.now(timezone.utc)
        db.flush()
    if _open_problem(db, problem, ProblemStatusEnum.OPEN):
        routing_engine.route_problem(db, problem)
    db.commit()


def _call_later(seconds: float, function, *args) -> None:
    """Run a function later without holding a server worker while waiting."""
    timer = threading.Timer(seconds, function, args)
    timer.daemon = True  # never delays a shutdown
    timer.start()


def _retry_route_later(problem_id: str, tries_done: int = 0) -> None:
    _call_later(route_classifier.RETRY_WAITS[tries_done], _retry_route, problem_id, tries_done + 1)


def _retry_route(problem_id: str, tries_done: int) -> None:
    """Ask the AI again about a problem it was too busy for. Never raises."""
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        problem = db.get(Problem, problem_id)
        if (
            problem is None
            or problem.deleted_at is not None
            or problem.route != ProblemRouteEnum.NEEDS_REVIEW.value
            or problem.route_set_by != "ai"
        ):
            return  # deleted, or somebody already chose a route
        saved, rate_limited = _apply_ai_route(db, problem)
        if rate_limited and tries_done < len(route_classifier.RETRY_WAITS):
            db.rollback()
            _retry_route_later(problem_id, tries_done)
            return
        if saved or problem.route_set_by == "ai":
            routing_engine.route_problem(db, problem)
        db.commit()
    except Exception:
        logger.exception("could not retry the route of %s", problem_id)
        db.rollback()
    finally:
        db.close()


def _attach_to_original(db: Session, problem: Problem) -> None:
    from sqlalchemy import select

    from app.models.gov_org import ComplaintAssignment
    from app.services.grievance_routing import log_event

    a = db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem.ai_duplicate_of)).scalar_one_or_none()
    if a is not None:
        log_event(db, a, "duplicate_reported", note="Reported again by another citizen (same place, same issue)")


def _assign_to_office(db: Session, problem_id: str) -> None:
    """Send a citizen problem to the responsible government office. Failure here never undoes the analysis."""
    from app.services.grievance_routing import route_problem

    try:
        problem = db.get(Problem, problem_id)
        if problem is not None and problem.status == ProblemStatusEnum.DUPLICATE and problem.ai_duplicate_of:
            # The same problem is already with an office: tell that office it was reported again
            # instead of opening a second complaint.
            _attach_to_original(db, problem)
            db.commit()
        elif problem is not None:
            route_problem(db, problem)
            db.commit()
    except Exception:
        logger.exception("could not assign %s to an office", problem_id)
        db.rollback()


def analyze_new_problem(problem_id: str) -> None:
    """Background task for a new problem. Uses its own session and never raises."""
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        problem = db.get(Problem, problem_id)
        if problem is None:
            return
        try:
            analyzed_text = problem.evidence_text
            retry = run_analysis(db, problem, retry_later=True)["route_retry"]
            if problem.evidence_text != analyzed_text:
                # A voice note arrived meanwhile; the upload left it to us.
                run_analysis(db, problem)
            if retry:
                _retry_route_later(problem_id)
            _assign_to_office(db, problem_id)
        except Exception:
            logger.exception("analysis failed for %s", problem_id)
            db.rollback()
            open_after_failure(db, db.get(Problem, problem_id))
    except Exception:
        logger.exception("could not open %s after a failed analysis", problem_id)
        db.rollback()
    finally:
        db.close()


def _log_lora_shadow(db: Session, problem: Problem, result: dict):
    """Phase 2 shadow mode: record baseline-vs-LoRA disagreement for cutover metrics.
    Guarded: never breaks the pipeline. Uses submitter as the feedback author.
    Idempotent: prior shadow rows for this problem are replaced on re-analysis,
    mirroring the ProblemTag/RoutingLog cleanup in run_analysis."""
    try:
        shadow = (result or {}).get("_lora_shadow") or {}
        if not (settings.lora_enabled and shadow.get("lora_available")):
            return
        db.query(ClassificationFeedback).filter(
            ClassificationFeedback.problem_id == problem.id,
            ClassificationFeedback.notes.startswith("lora-shadow"),
        ).delete()
        tag_ids = [t["id"] for t in (result.get("tags") or [])
                   if isinstance(t, dict) and t.get("id")]
        db.add(ClassificationFeedback(
            problem_id=problem.id,
            ai_category_id=result.get("category_id"),
            ai_category_name=result.get("category_name"),
            ai_tags=tag_ids,
            ai_priority=result.get("priority").value if result.get("priority") else None,
            corrected_category_id=shadow.get("lora") or result.get("category_id"),
            corrected_category_name=shadow.get("lora") or result.get("category_name"),
            user_id=problem.submitter_id,
            is_correction=not shadow.get("agree", True),
            notes=f"lora-shadow agree={shadow.get('agree')} label10={shadow.get('label10')} "
                  f"lossy={shadow.get('lossy_map')} baseline={shadow.get('baseline')}",
        ))
        db.flush()
    except Exception:
        pass


def run_analysis(db: Session, problem: Problem, retry_later: bool = False) -> dict:
    """Analyse a problem. With retry_later, the caller retries a rate-limited route
    when "route_retry" is true, and that retry notifies the audience."""
    first_run = problem.status == ProblemStatusEnum.PENDING_VALIDATION

    # Idempotent: clear prior AI-derived rows for this problem
    db.query(ProblemTag).filter(ProblemTag.problem_id == problem.id).delete()
    db.flush()

    result = ai_categorization.categorize(
        problem.title, problem.description, problem.evidence_text, problem.tags
    )
    # A phone number typed as a tag must not join the shared list of tags.
    result["tags"] = [t for t in result["tags"] if not has_contact_details(t["name"])]
    _log_lora_shadow(db, problem, result)

    problem.ai_category = result["category_name"]
    problem.ai_tags = [t["id"] for t in result["tags"]]
    problem.ai_priority = result["priority"]

    # Generate and store embedding for pgvector duplicate detection
    if _PGVECTOR_AVAILABLE:
        try:
            text_content = f"{problem.title} {problem.description} {problem.evidence_text or ''}"
            embedding = generate_embedding(text_content)
            problem.embedding = embedding
        except Exception:
            pass  # Non-critical: duplicate detection falls back to Jaccard

    # Deduplicate by tag ID — keep highest confidence for each tag.
    # The AI model can return the same tag_id more than once (e.g. from
    # overlapping keyword lists), which would violate the uq_problem_tag
    # unique constraint on (problem_id, tag_id).
    seen_tag_ids: dict[str, dict] = {}
    for t in result["tags"]:
        tid = t["id"]
        if tid not in seen_tag_ids or (t.get("confidence") or 0) > (seen_tag_ids[tid].get("confidence") or 0):
            seen_tag_ids[tid] = t

    # Persist AI tags with confidence — batched lookup (was N queries in a loop).
    inserted_tag_ids = set()
    tag_ids = [t["id"] for t in seen_tag_ids.values()]
    tag_names = [t["name"] for t in seen_tag_ids.values()]
    existing_by_id = {t.id: t for t in db.query(Tag).filter(Tag.id.in_(tag_ids)).all()} if tag_ids else {}
    existing_by_name = {t.name: t for t in db.query(Tag).filter(Tag.name.in_(tag_names)).all()} if tag_names else {}
    for t in seen_tag_ids.values():
        tag = existing_by_id.get(t["id"]) or existing_by_name.get(t["name"])
        if not tag:
            tag = Tag(id=t["id"], name=t["name"])
            db.add(tag)
            db.flush()
            existing_by_id[tag.id] = tag
            
        if tag.id not in inserted_tag_ids:
            db.add(ProblemTag(problem_id=problem.id, tag_id=tag.id, confidence=t.get("confidence")))
            inserted_tag_ids.add(tag.id)

    # Duplicate detection
    dups = duplicate_detection.find_duplicates(db, problem)
    problem.ai_duplicate_check = bool(dups)
    problem.ai_duplicate_of = dups[0]["problem_id"] if dups else None
    # Commit so no row lock is held during the network call below.
    db.commit()

    # Audience route: citizen problems only. Government chose its own audience.
    route_changed = rate_limited = False
    if problem.source == ProblemSourceEnum.CITIZEN.value:
        waiting_for_review = (
            problem.route == ProblemRouteEnum.NEEDS_REVIEW.value and problem.route_set_by == "ai"
        )
        if (first_run and problem.route is None) or waiting_for_review:
            route_changed, rate_limited = _apply_ai_route(db, problem)

    # A government post is deliberate, so it is flagged but never hidden.
    is_duplicate = bool(dups) and problem.source == ProblemSourceEnum.CITIZEN.value
    opened = _open_problem(
        db, problem, ProblemStatusEnum.DUPLICATE if is_duplicate else ProblemStatusEnum.OPEN
    )
    if opened and is_duplicate:
        # No title: the reporter may not be allowed to see the other problem.
        db.add(
            Notification(
                user_id=problem.submitter_id,
                type=NotificationTypeEnum.DUPLICATE_FLAGGED,
                message=f"Your problem '{problem.title}' may be a duplicate of one already reported.",
                reference_id=problem.id,
            )
        )

    routed = 0
    route_retry = retry_later and rate_limited and problem.route_set_by == "ai"
    if (opened and not route_retry) or (route_changed and problem.route != ProblemRouteEnum.NEEDS_REVIEW.value):
        routed = routing_engine.route_problem(db, problem)
    db.commit()
    db.refresh(problem)

    return {
        "problem_id": problem.id,
        "category_id": result["category_id"],
        "category_name": result["category_name"],
        "tags": result["tags"],
        "priority": result["priority"].value,
        "duplicates": dups,
        "routed_count": routed,
        "route_retry": route_retry,
        "status": problem.status.value,
    }
