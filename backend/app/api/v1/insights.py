"""Platform and AI figures for the people who run the platform.

Who sees them: district-level government accounts (not individual officers, who have their own dashboard)
and platform reviewers. The figures cover everything, so they are not for anyone else.
"""
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.classification_feedback import ClassificationFeedback
from app.models.enums import ProblemStatusEnum, RoleEnum
from app.models.gov_org import ComplaintAssignment, ComplaintAssignmentHistory
from app.models.org import University, UniversityDepartment, UniversityMember
from app.models.problem import Problem, Solution
from app.models.routing import RoutingLog
from app.models.team import Team
from app.models.user import User
from app.services import classifier_eval, grievance_routing as gr
from app.services.access_policy import has_officer_record

router = APIRouter(prefix="/insights", tags=["insights"])

_cache: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()
TTL = 120


def reset_cache() -> None:
    with _lock:
        _cache.clear()


def _allowed(db: Session, user: User) -> None:
    if user.is_reviewer:
        return
    if user.role == RoleEnum.GOVERNMENT and not has_officer_record(db, user):
        return
    raise HTTPException(status_code=403, detail="These figures are for district government accounts and platform reviewers")


def _cached(key: str, producer) -> dict:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(key)
        if hit and hit[0] > now:
            return hit[1]
    value = producer()
    with _lock:
        _cache[key] = (now + TTL, value)
    return value


def _utc(d):
    return d if d is None or d.tzinfo else d.replace(tzinfo=timezone.utc)


def _counts(rows) -> dict:
    return {str(k.value if hasattr(k, "value") else k or "none"): n for k, n in rows}


def _pct(a: int, b: int):
    return round(100 * a / b, 1) if b else None


# ---------------------------------------------------------------------------
@router.get("/platform", response_model=dict)
def platform(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _allowed(db, current_user)
    return _cached("platform", lambda: _platform(db))


def _platform(db: Session) -> dict:
    now = datetime.now(timezone.utc)
    live = Problem.deleted_at.is_(None)

    users = _counts(db.query(User.role, func.count()).group_by(User.role).all())
    unis = db.query(University)
    colleges = {
        "in_registry": unis.filter(University.source.is_distinct_from("suggested")).count(),
        "in_default_state": unis.filter(University.state.ilike(settings.DEFAULT_STATE), University.source.is_distinct_from("suggested")).count(),
        "claimed": unis.filter(University.head_user_id.isnot(None)).count(),
        "verified": unis.filter(University.verified.is_(True), University.head_user_id.isnot(None)).count(),  # with a head: the registry itself is pre-marked
        "waiting_for_review": unis.filter(University.verification_status == "pending_review").count(),
        "with_departments": db.query(func.count(func.distinct(UniversityDepartment.university_id))).scalar() or 0,
        "faculty": db.query(UniversityMember).filter(UniversityMember.member_role == "faculty_mentor").count(),
        "students": db.query(UniversityMember).filter(UniversityMember.member_role == "student").count(),
    }

    by_status = _counts(db.query(Problem.status, func.count()).filter(live).group_by(Problem.status).all())
    by_route = _counts(db.query(Problem.route, func.count()).filter(live).group_by(Problem.route).all())
    by_source = _counts(db.query(Problem.source, func.count()).filter(live).group_by(Problem.source).all())
    by_category = _counts(db.query(Problem.ai_category, func.count()).filter(live).group_by(Problem.ai_category).all())
    total = sum(by_status.values())
    pinned = db.query(Problem).filter(live, Problem.latitude.isnot(None)).count()

    since = now - timedelta(days=84)
    weekly = Counter()
    for (c,) in db.query(Problem.created_at).filter(live, Problem.created_at >= since).all():
        c = _utc(c)
        weekly[(now - c).days // 7] += 1
    weeks = [{"weeks_ago": w, "problems": weekly.get(w, 0)} for w in range(11, -1, -1)]

    assigns = db.query(ComplaintAssignment).all()
    open_a = [a for a in assigns if a.status in gr.OPEN_STATUSES]
    overdue = [a for a in open_a if a.sla_due_at and _utc(a.sla_due_at) < now]
    done = [a for a in assigns if a.status in gr.FINISHED_STATUSES]
    hours = sorted((_utc(a.resolved_at) - _utc(a.assigned_at)).total_seconds() / 3600 for a in done if a.resolved_at and a.assigned_at)
    events = Counter(e for (e,) in db.query(ComplaintAssignmentHistory.event).all())
    complaints = {
        "assigned": len(assigns), "open": len(open_a), "overdue": len(overdue), "resolved": len(done),
        "resolved_share": _pct(len(done), len(assigns)),
        "median_hours_to_resolve": round(hours[len(hours) // 2], 1) if hours else None,
        "by_status": dict(Counter(a.status for a in assigns)),
        "escalated": events.get("escalated", 0), "reassigned": events.get("reassigned", 0) + events.get("forwarded", 0),
        "reopened_by_citizens": events.get("reopened", 0), "confirmed_by_citizens": events.get("citizen_confirmed", 0),
        "duplicates_flagged": by_status.get(ProblemStatusEnum.DUPLICATE.value, 0),
        "duplicate_reports_attached": events.get("duplicate_reported", 0),
    }

    collab = {
        "teams": db.query(Team).count(), "proposals": db.query(Solution).count(),
        "colleges_notified": db.query(func.count(func.distinct(RoutingLog.routed_to_id))).scalar() or 0,
        "routing_notifications": db.query(RoutingLog).count(),
    }
    return {
        "generated_at": now.isoformat(), "users": users, "colleges": colleges, "default_state": settings.DEFAULT_STATE,
        "problems": {"total": total, "by_status": by_status, "by_route": by_route, "by_source": by_source,
                     "by_category": by_category, "pinned_on_map": pinned, "pinned_share": _pct(pinned, total), "weekly": weeks},
        "complaints": complaints, "collaboration": collab,
    }


# ---------------------------------------------------------------------------
@router.get("/ai", response_model=dict)
def ai(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    _allowed(db, current_user)
    out = _cached("ai", lambda: _ai(db))
    if out["category"]["benchmark_pending"]:
        with _lock:
            _cache.pop("ai", None)  # try again soon, once the scores are in
    return out


def _ai(db: Session) -> dict:
    from app.services import local_classifier

    live = Problem.deleted_at.is_(None)
    classified = db.query(Problem).filter(live, Problem.ai_category.isnot(None)).count()
    fb = db.query(ClassificationFeedback)
    corrections = fb.filter(ClassificationFeedback.is_correction.is_(True)).count()
    confirmations = fb.filter(ClassificationFeedback.is_correction.is_(False)).count()
    wrong_pairs = Counter((a or "?", b) for a, b in db.query(
        ClassificationFeedback.ai_category_id, ClassificationFeedback.corrected_category_id).filter(ClassificationFeedback.is_correction.is_(True)).all())
    prio = fb.filter(ClassificationFeedback.corrected_priority.isnot(None), ClassificationFeedback.ai_priority.isnot(None)).all()
    priority_changed = sum(1 for f in prio if f.ai_priority != f.corrected_priority)

    ai_route = db.query(Problem).filter(live, Problem.route_set_by == "ai").count()
    manual_route = db.query(Problem).filter(live, Problem.route_set_by == "manual").count()

    assigns = db.query(ComplaintAssignment).all()
    methods = defaultdict(lambda: {"count": 0, "confidence_sum": 0.0})
    for a in assigns:
        m = methods[a.method or "none"]
        m["count"] += 1
        m["confidence_sum"] += a.confidence or 0.0
    ev = Counter(e for (e,) in db.query(ComplaintAssignmentHistory.event).filter(
        ComplaintAssignmentHistory.event.in_(("reassigned", "forwarded"))).all())
    moved = sum(ev.values())
    unmapped = sum(1 for a in assigns if a.status == "PENDING_OFFICER_MAPPING")
    dup_flagged = db.query(Problem).filter(live, Problem.status == ProblemStatusEnum.DUPLICATE).count()
    dup_attached = db.query(ComplaintAssignmentHistory).filter(ComplaintAssignmentHistory.event == "duplicate_reported").count()

    def bench(offline: bool):
        r = classifier_eval.peek(offline)
        if r is None:
            return None  # still being measured
        return {"accuracy": round(100 * r["accuracy"], 1), "cases": r["total"],
                "per_category": {k: {"right": ok, "of": n} for k, (ok, n) in sorted(r["per_category"].items())},
                "mistakes": [{"wanted": w, "got": g, "text": t} for w, g, t in r["wrong"][:12]]}

    lc = local_classifier.status()
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "models": [
            {"name": "Category classifier (local)", "role": "Sorts a report into one of 12 categories", "on": lc["loaded"],
             "detail": f"scikit-learn model, {lc['categories']} categories; defers below {settings.LOCAL_MIN_CONFIDENCE:.0%} confidence"},
            {"name": "Online model (Cloudflare)", "role": "Second opinion when the local model is unsure; embeddings for duplicates",
             "on": settings.ai_enabled, "detail": "Used only when configured" },
            {"name": "LoRA classifier", "role": "Fine-tuned model", "on": settings.lora_enabled,
             "detail": "Shadow mode: logged only" if settings.LORA_SHADOW_MODE else "Live"},
            {"name": "Word rules", "role": "Last fallback: keywords, priority and tags", "on": True, "detail": "Always available"},
            {"name": "Office routing", "role": "Finds the responsible government office from the place and issue", "on": True,
             "detail": "Name and place-code matching, with a confidence score"},
            {"name": "Duplicate detection", "role": "Same problem at the same place", "on": True,
             "detail": "Distance and wording together; pgvector when the database has it"},
            {"name": "College matching", "role": "Which colleges hear about a problem", "on": True,
             "detail": "Departments, research areas, faculty specialisations, district"},
        ],
        "category": {
            "classified": classified, "corrections": corrections, "confirmations": confirmations,
            "estimated_accuracy": round(100 * (1 - corrections / classified), 1) if classified else None,
            "note": "Estimated from corrections people made. Problems nobody checked count as right, so this is the best case.",
            "common_mistakes": [{"ai": a, "should_be": b, "times": n} for (a, b), n in wrong_pairs.most_common(6)],
            "priority_changed": priority_changed, "priority_checked": len(prio),
            "benchmark": bench(False), "benchmark_offline": bench(True),
            "benchmark_pending": not (classifier_eval._cache.get(False) and classifier_eval._cache.get(True)),
        },
        "route": {"by_ai": ai_route, "changed_by_person": manual_route,
                  "changed_share": _pct(manual_route, ai_route + manual_route)},
        "office_routing": {
            "complaints": len(assigns), "no_office_found": unmapped,
            "moved_after_assignment": moved, "moved_share": _pct(moved, len(assigns)),
            "methods": [{"method": k, "count": v["count"], "avg_confidence": round(v["confidence_sum"] / v["count"], 2)} for k, v in sorted(methods.items())],
        },
        "duplicates": {"flagged": dup_flagged, "reports_attached_to_originals": dup_attached,
                       "note": "How often a flagged duplicate was wrong is not recorded yet: nothing tells us when a person reopens one."},
    }
