"""Give a route to citizen problems posted before audience routing existed.

Until a problem has a route, only government and the citizen who posted it see it.
Run from the backend folder:
    python -m scripts.route_existing_problems            # dry run, saves nothing
    python -m scripts.route_existing_problems --no-ai    # dry run, no API calls
    python -m scripts.route_existing_problems --apply    # save the routes
    python -m scripts.route_existing_problems --all      # also the problems below

- Only fills in empty routes. Status, dates and existing routes never change.
- Problems that already have a team or a proposal become `innovation` without
  asking the AI, so nobody loses access to work in progress.
- The rest are classified, and unsure answers go to `needs_review`. The dry run
  also asks the AI (title, description and category only) to show real results.
- Waits and asks again when the AI is busy (429).
- Stops after 3 failed AI calls in a row and leaves the rest without a route,
  so it can be run again later.
- Sends no notifications.
- --all also retries problems the AI was unsure about, and routes and opens
  problems whose analysis never finished. Routes chosen by a person are kept.
"""
import argparse
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone

import app.models  # noqa: F401  (register every model)
from sqlalchemy import and_, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.enums import ProblemRouteEnum, ProblemSourceEnum, ProblemStatusEnum
from app.models.problem import Problem, Solution
from app.models.team import Team
from app.services import route_classifier
from scripts._common import confirm, describe_database

MAX_FAILURES_IN_A_ROW = 3
ANALYSIS_TIME = timedelta(hours=1)  # newer pending problems may still be running

NO_ROUTE = Problem.route.is_(None)
AI_UNSURE = and_(Problem.route == ProblemRouteEnum.NEEDS_REVIEW.value, Problem.route_set_by == "ai")


def _save(db: Session, problem_id: str, route: str, confidence: float | None) -> None:
    db.query(Problem).filter(Problem.id == problem_id, or_(NO_ROUTE, AI_UNSURE)).update(
        {
            Problem.route: route,
            Problem.route_confidence: confidence,
            Problem.route_set_by: "ai",
            Problem.route_updated_at: datetime.now(timezone.utc),
            Problem.updated_at: Problem.updated_at,  # keep the original date
        },
        synchronize_session=False,
    )
    # Only reached for pending problems with --all.
    db.query(Problem).filter(
        Problem.id == problem_id, Problem.status == ProblemStatusEnum.PENDING_VALIDATION
    ).update(
        {Problem.status: ProblemStatusEnum.OPEN, Problem.updated_at: Problem.updated_at},
        synchronize_session=False,
    )
    db.commit()


def _ask_ai(title: str, description: str, category: str | None) -> route_classifier.RouteDecision:
    decision = route_classifier.classify_route(title, description, category)
    for wait in route_classifier.RETRY_WAITS:
        if not decision.rate_limited:
            break
        print(f"The AI is busy. Trying again in {wait} seconds.")
        time.sleep(wait)
        decision = route_classifier.classify_route(title, description, category)
    return decision


def route_existing(
    db: Session,
    apply: bool = False,
    use_ai: bool = True,
    limit: int | None = None,
    delay: float = 0.0,
    everything: bool = False,
) -> Counter:
    """Route unrouted citizen problems. Returns how many got each result."""
    ready = Problem.status != ProblemStatusEnum.PENDING_VALIDATION
    if everything:
        ready = or_(ready, Problem.created_at < datetime.now(timezone.utc) - ANALYSIS_TIME)
    query = (
        db.query(Problem.id, Problem.title, Problem.description, Problem.ai_category, Problem.status)
        .filter(
            Problem.source == ProblemSourceEnum.CITIZEN.value,
            or_(NO_ROUTE, AI_UNSURE) if everything else NO_ROUTE,
            Problem.deleted_at.is_(None),
            ready,
        )
        .order_by(Problem.created_at)
    )
    rows = query.limit(limit).all() if limit else query.all()
    has_work = {pid for (pid,) in db.query(Team.problem_id).distinct()}
    has_work |= {pid for (pid,) in db.query(Solution.problem_id).distinct()}
    db.rollback()  # hold no transaction open during the API calls

    results: Counter = Counter()
    failures = 0
    for index, row in enumerate(rows):
        confidence = None
        if row.id in has_work:
            route, reason = ProblemRouteEnum.INNOVATION.value, "already has a team or proposal"
        elif not use_ai:
            results["would ask the AI"] += 1
            continue
        else:
            decision = _ask_ai(row.title, row.description, row.ai_category)
            if not decision.answered:
                failures += 1
                results["AI failed, left without a route"] += 1
                if failures >= MAX_FAILURES_IN_A_ROW:
                    results["not tried"] = len(rows) - index - 1
                    print(f"Stopped: {failures} AI calls failed in a row.")
                    break
                continue
            failures = 0
            route, confidence = decision.route.value, decision.confidence
            reason = f"AI confidence {confidence:.2f}"
            time.sleep(delay)
        print(f"{row.id}  {row.status.value:<19} -> {route:<16} {reason:<32} {row.title[:50]}")
        results[route] += 1
        if apply:
            _save(db, row.id, route, confidence)
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Route problems posted before audience routing existed.")
    parser.add_argument("--apply", action="store_true", help="save the routes (default: dry run)")
    parser.add_argument("--no-ai", action="store_true", help="dry run without calling the AI")
    parser.add_argument("--all", action="store_true", help="also retry unsure and unfinished problems")
    parser.add_argument("--limit", type=int, help="only look at the oldest N problems")
    parser.add_argument("--delay", type=float, default=3.0, help="seconds between AI calls (default 3)")
    args = parser.parse_args()
    if args.apply and args.no_ai:
        parser.error("--no-ai is only for dry runs")

    print(f"Database: {describe_database()}")
    print("APPLY: routes will be saved" if args.apply else "DRY RUN: nothing will be saved")
    if not args.no_ai and not settings.OPENROUTER_API_KEY.strip():
        print("OPENROUTER_API_KEY is not set. Set it, or use --no-ai.")
        return 1
    if args.apply and not confirm("Save routes to this database?"):
        print("Nothing changed.")
        return 1
    db = SessionLocal()
    try:
        results = route_existing(
            db, apply=args.apply, use_ai=not args.no_ai, limit=args.limit, delay=args.delay,
            everything=args.all,
        )
    finally:
        db.close()
    print("\nSummary")
    for name, count in results.most_common():
        print(f"  {name}: {count}")
    if not results:
        print("  No problems need a route.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
