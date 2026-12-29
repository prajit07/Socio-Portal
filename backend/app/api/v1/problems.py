from datetime import datetime, timezone
from typing import Optional, List

from pydantic import BaseModel
from fastapi import APIRouter, Depends, HTTPException, status, Query, BackgroundTasks
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.engagement import AuditLog
from app.models.enums import (
    ProblemAudienceEnum,
    ProblemPriorityEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum,
    RoleEnum,
    SolutionStatusEnum,
)
from app.models.org import Industry, University
from app.models.problem import Problem, Solution
from app.models.team import Team
from app.models.user import User
from app.schemas.problem import (
    ProblemCreate,
    ProblemUpdate,
    ProblemOut,
    ProblemListOut,
    ProblemDelete,
    ProblemProgressOut,
    ProblemRouteUpdate,
    ProblemStatsOut,
    SolutionCreate,
    SolutionUpdate,
    SolutionOut,
    SolutionListOut,
    SubmitterOut,
)
from app.services import routing_engine
from app.services.access_policy import officer_may_see_citizen
from app.services.pipeline import analyze_new_problem
from app.services.privacy import hide_contacts, text_for
from app.services.problem_status import (
    allowed_statuses,
    change_status,
    is_government_only,
    require_accepting_teams,
)
from app.services.team_progress import problem_progress, team_counts
from app.services.visibility import (
    HIDDEN_FROM_SOLVERS,
    can_edit_solution,
    can_review_solution,
    get_visible_problem,
    get_visible_solution,
    problem_filter,
    require_editable,
    solution_filter,
)

router = APIRouter(prefix="/problems", tags=["problems"])


def _problem_out(db: Session, problem: Problem, user: User) -> ProblemOut:
    """Serialize a problem, hiding what this viewer may not know."""
    out = ProblemOut.model_validate(problem)
    out.submitter = None
    if user.role == RoleEnum.GOVERNMENT:
        submitter = db.get(User, problem.submitter_id) if problem.submitter_id else None
        if submitter is not None and not officer_may_see_citizen(db, user, problem.id):
            submitter = None
        if submitter is not None:
            out.submitter = SubmitterOut.model_validate(submitter)
            out.submitter.name = text_for(user, submitter.name)
    else:
        out.route_confidence = None
        out.route_set_by = None
    if out.ai_duplicate_of and not (
        db.query(Problem.id).filter(Problem.id == out.ai_duplicate_of, problem_filter(user)).first()
    ):
        out.ai_duplicate_of = None
    out.team_count = team_counts(db, [problem.id])[problem.id]
    out.allowed_statuses = allowed_statuses(problem, user)
    return hide_contacts(user, out)


# ==================== Problem Endpoints ====================

@router.post("", response_model=ProblemOut, status_code=status.HTTP_201_CREATED)
def create_problem(
    problem_in: ProblemCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a problem. The AI routes citizen problems; government picks an audience."""
    if current_user.role not in (RoleEnum.CITIZEN, RoleEnum.GOVERNMENT):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only citizens and government can submit problems"
        )
    by_government = current_user.role == RoleEnum.GOVERNMENT
    if problem_in.audience is not None and not by_government:
        raise HTTPException(status_code=422, detail="Only government can choose an audience")

    data = problem_in.model_dump(exclude={"audience"})
    if by_government:
        data["source"] = ProblemSourceEnum.GOVERNMENT.value
        data["audience"] = (problem_in.audience or ProblemAudienceEnum.BOTH).value
        data["route_set_by"] = "manual"
        data["route_updated_at"] = datetime.now(timezone.utc)
    else:
        data["source"] = ProblemSourceEnum.CITIZEN.value

    problem = Problem(
        **data,
        submitter_id=current_user.id,
        status=ProblemStatusEnum.PENDING_VALIDATION,
    )
    db.add(problem)
    db.commit()
    db.refresh(problem)

    # The AI pipeline takes seconds, so it must not block the POST.
    background_tasks.add_task(analyze_new_problem, problem.id)
    return _problem_out(db, problem, current_user)


@router.get("", response_model=List[ProblemListOut])
def list_problems(
    status: Optional[ProblemStatusEnum] = None,
    ai_category: Optional[str] = None,
    ai_priority: Optional[ProblemPriorityEnum] = None,
    source: Optional[ProblemSourceEnum] = None,
    route: Optional[ProblemRouteEnum] = None,
    needs_route: bool = Query(False, description="Only citizen problems nobody has routed yet"),
    submitter_id: Optional[str] = None,
    assigned_to_id: Optional[str] = None,
    mine_only: bool = Query(False, description="Only return problems I posted"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=500),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the problems this user may see (rules: services/visibility.py)."""
    from sqlalchemy.orm import defer

    query = db.query(Problem).filter(problem_filter(current_user))
    # Don't pull the 384-dim pgvector per row for list views.
    if hasattr(Problem, "embedding") and Problem.embedding is not None:
        try:
            query = query.options(defer(Problem.embedding))
        except Exception:
            pass

    if mine_only:
        query = query.filter(Problem.submitter_id == current_user.id)
    if status:
        query = query.filter(Problem.status == status)
    if ai_category:
        query = query.filter(Problem.ai_category == ai_category)
    if ai_priority:
        query = query.filter(Problem.ai_priority == ai_priority)
    if source:
        query = query.filter(Problem.source == source.value)
    if route:
        query = query.filter(Problem.route == route.value)
    if needs_route:
        query = query.filter(
            Problem.source == ProblemSourceEnum.CITIZEN.value,
            Problem.status.not_in(HIDDEN_FROM_SOLVERS),
            or_(Problem.route.is_(None), Problem.route == ProblemRouteEnum.NEEDS_REVIEW.value),
        )
    if submitter_id:
        query = query.filter(Problem.submitter_id == submitter_id)
    if assigned_to_id:
        query = query.filter(Problem.assigned_to_id == assigned_to_id)

    problems = query.order_by(Problem.created_at.desc()).offset(skip).limit(limit).all()
    counts = team_counts(db, [p.id for p in problems])
    for problem in problems:
        problem.team_count = counts[problem.id]
    return [hide_contacts(current_user, ProblemListOut.model_validate(p)) for p in problems]


@router.get("/stats", response_model=ProblemStatsOut)
def problem_stats(db: Session = Depends(get_db)):
    """Public totals for the landing page. Counts only, no problem details."""
    def count(column, *conditions):
        return db.query(func.count(column)).filter(*conditions).scalar() or 0

    visible = Problem.deleted_at.is_(None)
    resolved = Problem.status.in_([ProblemStatusEnum.IMPLEMENTED, ProblemStatusEnum.CLOSED])
    return ProblemStatsOut(
        total_problems=count(Problem.id, visible),
        resolved_problems=count(Problem.id, visible, resolved),
        teams=count(Team.id),
        universities=count(University.id),
        industries=count(Industry.id),
    )


@router.get("/{problem_id}", response_model=ProblemOut)
def get_problem(
    problem_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a problem this user may see."""
    return _problem_out(db, get_visible_problem(db, current_user, problem_id), current_user)


@router.get("/{problem_id}/progress", response_model=ProblemProgressOut)
def get_progress(
    problem_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """How many teams are working on a problem, and the progress this user may see."""
    return problem_progress(db, get_visible_problem(db, current_user, problem_id), current_user)


@router.patch("/{problem_id}", response_model=ProblemOut)
def update_problem(
    problem_id: str,
    problem_in: ProblemUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a problem. The poster can edit what they wrote; staff can also correct
    the AI fields; only government can change the status."""
    problem = get_visible_problem(db, current_user, problem_id)

    # Check permissions
    can_update = (
        problem.submitter_id == current_user.id or
        current_user.role in [RoleEnum.GOVERNMENT, RoleEnum.UNIVERSITY_ADMIN, RoleEnum.FACULTY]
    )
    if not can_update:
        raise HTTPException(status_code=403, detail="Not authorized to update this problem")

    update_data = problem_in.model_dump(exclude_unset=True)
    staff_fields = {"assigned_to_id"} | {field for field in update_data if field.startswith("ai_")}
    if current_user.role == RoleEnum.CITIZEN and staff_fields & set(update_data):
        raise HTTPException(status_code=403, detail="Not authorized to change these fields")
    new_status = update_data.pop("status", None)
    if new_status is not None:
        change_status(db, problem, current_user, new_status)
    for field, value in update_data.items():
        setattr(problem, field, value)

    db.commit()
    db.refresh(problem)
    return _problem_out(db, problem, current_user)


class FeedbackIn(BaseModel):
    fixed: bool


@router.get("/{problem_id}/feedback", response_model=dict)
def feedback_state(problem_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """Can the reporter still say whether the office's fix worked?"""
    from datetime import timedelta
    from app.models.gov_org import ComplaintAssignment
    from app.services import grievance_routing as gr

    problem = db.get(Problem, problem_id)
    if problem is None or problem.deleted_at or problem.submitter_id != current_user.id:
        return {"can": False}
    a = db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem_id).first()
    ok = bool(a and a.status in gr.FINISHED_STATUSES and a.resolved_at and gr._now() - (a.resolved_at if a.resolved_at.tzinfo else a.resolved_at.replace(tzinfo=gr._now().tzinfo)) <= timedelta(days=7))
    return {"can": ok}


@router.post("/{problem_id}/feedback", response_model=dict)
def citizen_feedback(problem_id: str, payload: FeedbackIn, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    """The reporter confirms a resolved complaint is fixed, or reopens it for the office."""
    from app.services import grievance_routing as gr

    problem = db.get(Problem, problem_id)
    if problem is None or problem.deleted_at or problem.submitter_id != current_user.id:
        raise HTTPException(status_code=404, detail="Problem not found")
    a = gr.citizen_feedback(db, problem, payload.fixed)
    db.commit()
    return {"status": a.status}


@router.patch("/{problem_id}/route", response_model=ProblemOut)
def update_route(
    problem_id: str,
    payload: ProblemRouteUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Government chooses or corrects who a problem goes to."""
    if current_user.role != RoleEnum.GOVERNMENT:
        raise HTTPException(status_code=403, detail="Only government can change the route")
    problem = get_visible_problem(db, current_user, problem_id)

    if problem.source == ProblemSourceEnum.GOVERNMENT.value:
        if payload.audience is None or payload.route is not None:
            raise HTTPException(status_code=422, detail="Government posts have an audience, not a route")
        changed = problem.audience != payload.audience.value
        problem.audience = payload.audience.value
    else:
        if payload.route is None or payload.audience is not None:
            raise HTTPException(status_code=422, detail="Citizen problems have a route, not an audience")
        changed = problem.route != payload.route.value
        # "Processing" only exists for government_only, so other routes reopen.
        if changed and is_government_only(problem) and problem.status == ProblemStatusEnum.IN_REVIEW:
            problem.status = ProblemStatusEnum.OPEN
        problem.route = payload.route.value
    problem.route_set_by = "manual"
    problem.route_updated_at = datetime.now(timezone.utc)
    db.add(AuditLog(user_id=current_user.id, action="set_route", entity_type="problem", entity_id=problem.id))
    db.flush()
    # A problem still being analysed notifies people when it opens.
    if changed and problem.status != ProblemStatusEnum.PENDING_VALIDATION:
        routing_engine.route_problem(db, problem)
    db.commit()
    db.refresh(problem)
    return _problem_out(db, problem, current_user)


@router.delete("/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_problem(
    problem_id: str,
    payload: ProblemDelete,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Soft-delete a problem. Only the submitter can remove it, with a reason.

    We soft-delete (record deleted_at + reason) rather than hard-deleting so that
    linked solutions / teams / comments are preserved and the removal is auditable.
    """
    problem = get_visible_problem(db, current_user, problem_id)
    if problem.submitter_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not authorized to delete this problem")

    problem.deleted_at = datetime.now(timezone.utc)
    problem.deletion_reason = payload.reason
    problem.deleted_by_id = current_user.id
    db.commit()


# ==================== Solution Endpoints ====================

@router.post("/{problem_id}/solutions", response_model=SolutionOut, status_code=status.HTTP_201_CREATED)
def create_solution(
    problem_id: str,
    solution_in: SolutionCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Submit a solution to a problem. Students and faculty can submit; companies cannot yet."""
    problem = get_visible_problem(db, current_user, problem_id)

    # Check if user can submit solution
    solver_roles = [RoleEnum.STUDENT, RoleEnum.FACULTY, RoleEnum.UNIVERSITY_ADMIN]
    if current_user.role not in solver_roles:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only students and faculty can submit solutions"
        )
    require_accepting_teams(problem)
    
    solution = Solution(
        **solution_in.model_dump(),
        problem_id=problem_id,
        author_id=current_user.id,
        status=SolutionStatusEnum.DRAFT,
    )
    db.add(solution)
    db.commit()
    db.refresh(solution)
    return solution


@router.get("/{problem_id}/solutions", response_model=List[SolutionListOut])
def list_solutions(
    problem_id: str,
    status: Optional[SolutionStatusEnum] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List the solutions to a problem that this user may see."""
    get_visible_problem(db, current_user, problem_id)

    query = db.query(Solution).filter(Solution.problem_id == problem_id, solution_filter(current_user))
    
    if status:
        query = query.filter(Solution.status == status)
    
    solutions = query.order_by(Solution.created_at.desc()).offset(skip).limit(limit).all()
    return solutions


@router.get("/{problem_id}/solutions/{solution_id}", response_model=SolutionOut)
def get_solution(
    problem_id: str,
    solution_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a specific solution."""
    solution = get_visible_solution(db, current_user, solution_id)
    if solution.problem_id != problem_id:
        raise HTTPException(status_code=404, detail="Proposal not found")
    
    return solution


def _change_solution_status(db: Session, solution: Solution, new: SolutionStatusEnum, user: User) -> None:
    """The team submits or withdraws. Only a reviewer who is not the author decides."""
    current = solution.status
    team_moves = {
        SolutionStatusEnum.DRAFT: [SolutionStatusEnum.SUBMITTED],
        SolutionStatusEnum.REJECTED: [SolutionStatusEnum.SUBMITTED],
        SolutionStatusEnum.SUBMITTED: [SolutionStatusEnum.DRAFT],
    }
    decisions = (SolutionStatusEnum.UNDER_REVIEW, SolutionStatusEnum.ACCEPTED, SolutionStatusEnum.REJECTED)
    if new in team_moves.get(current, []):
        solution.status = new
        return
    if new not in decisions or not can_review_solution(db, user, solution):
        raise HTTPException(status_code=403, detail="You cannot set this proposal status")
    if current == SolutionStatusEnum.FORWARDED:
        raise HTTPException(status_code=409, detail="This proposal was already forwarded")
    solution.status = new
    accepted = new == SolutionStatusEnum.ACCEPTED
    solution.approved_by = user.id if accepted else None
    solution.approved_at = datetime.now(timezone.utc) if accepted else None


@router.patch("/{problem_id}/solutions/{solution_id}", response_model=SolutionOut)
def update_solution(
    problem_id: str,
    solution_id: str,
    solution_in: SolutionUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update a solution: its author, their team or their institute's reviewers."""
    solution = get_visible_solution(db, current_user, solution_id)
    if solution.problem_id != problem_id:
        raise HTTPException(status_code=404, detail="Proposal not found")

    if not can_edit_solution(db, current_user, solution):
        raise HTTPException(status_code=403, detail="Not authorized to update this solution")

    update_data = solution_in.model_dump(exclude_unset=True)
    new_status = update_data.pop("status", None)
    # The form sends every field back, so only real changes count as an edit.
    changes = {k: v for k, v in update_data.items() if v != getattr(solution, k)}
    if changes:
        require_editable(solution)
    if new_status is not None and new_status != solution.status:
        _change_solution_status(db, solution, new_status, current_user)
    for field, value in changes.items():
        setattr(solution, field, value)

    db.commit()
    db.refresh(solution)
    return solution
