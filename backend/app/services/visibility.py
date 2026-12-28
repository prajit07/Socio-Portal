"""Who can see which problems, teams, proposals and collaborations.

Every endpoint uses these filters, so the rules live in one place:

  students, faculty, university admins: innovation problems + government posts for students
  industry: government posts for industry
  government: every problem, except citizen problems still being analysed; district / state
              logins only the complaints located in their own district / state
  citizens: their own problems
  guests: nothing

Things a user cannot see return 404, so their existence is not revealed.
"""
from fastapi import HTTPException
from sqlalchemy import and_, false, or_, select
from sqlalchemy.orm import Session

from app.models.collaboration import Collaboration
from app.models.enums import (
    ProblemAudienceEnum,
    ProblemRouteEnum,
    ProblemSourceEnum,
    ProblemStatusEnum,
    RoleEnum,
    SolutionStatusEnum,
)
from app.models.org import Industry, UniversityMember
from app.models.problem import Problem, Solution
from app.models.team import Team, TeamMember
from app.models.user import User
from app.services.access_policy import complaint_scope, is_officer_account
from app.services.jurisdiction import scope_for

UNIVERSITY_ROLES = (RoleEnum.STUDENT, RoleEnum.FACULTY, RoleEnum.UNIVERSITY_ADMIN)

# Not ready for, or not open to, people who solve problems.
HIDDEN_FROM_SOLVERS = (
    ProblemStatusEnum.PENDING_VALIDATION,
    ProblemStatusEnum.DUPLICATE,
    ProblemStatusEnum.REJECTED,
)
# Approved by the institute. Industry sees nothing earlier, and the text is final.
APPROVED_PROPOSAL_STATUSES = (
    SolutionStatusEnum.ACCEPTED,
    SolutionStatusEnum.FORWARDED,
)

_FROM_CITIZEN = Problem.source == ProblemSourceEnum.CITIZEN.value
_FROM_GOVERNMENT = Problem.source == ProblemSourceEnum.GOVERNMENT.value


def _government_post_for(audience: ProblemAudienceEnum):
    return and_(
        _FROM_GOVERNMENT,
        Problem.audience.in_([audience.value, ProblemAudienceEnum.BOTH.value]),
    )


def government_problems(user: User | None = None):
    """Problems government can see. Also used for the government analytics.

    A district / state login (no officer record) sees citizen complaints only from its own area;
    government posts stay visible to every government account."""
    base = and_(
        Problem.deleted_at.is_(None),
        or_(
            _FROM_GOVERNMENT,
            Problem.route.is_not(None),
            Problem.status != ProblemStatusEnum.PENDING_VALIDATION,
        ),
    )
    scope = scope_for(user)
    return base if scope is None else and_(base, or_(_FROM_GOVERNMENT, scope))


def problem_filter(user: User | None):
    if user is None:
        return false()
    if user.role == RoleEnum.GOVERNMENT:
        # Accounts with an officer record see only complaints assigned inside their office tree.
        # Other government accounts (district / state logins) keep the wider view for now.
        return or_(
            and_(~is_officer_account(user), government_problems(user)),
            and_(is_officer_account(user), complaint_scope(user, "VIEW_COMPLAINT")),
        )
    if user.role == RoleEnum.CITIZEN:
        return and_(Problem.deleted_at.is_(None), Problem.submitter_id == user.id)
    ready = and_(Problem.deleted_at.is_(None), Problem.status.not_in(HIDDEN_FROM_SOLVERS))
    if user.role in UNIVERSITY_ROLES:
        innovation = and_(_FROM_CITIZEN, Problem.route == ProblemRouteEnum.INNOVATION.value)
        return and_(ready, or_(innovation, _government_post_for(ProblemAudienceEnum.STUDENTS)))
    if user.role == RoleEnum.INDUSTRY:
        return and_(ready, _government_post_for(ProblemAudienceEnum.INDUSTRY))
    return false()


def get_visible_problem(db: Session, user: User | None, problem_id: str) -> Problem:
    problem = db.query(Problem).filter(Problem.id == problem_id, problem_filter(user)).first()
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem


# ---------------------------------------------------------------------------
# Teams
# ---------------------------------------------------------------------------
def _own_team_ids(user: User):
    member_of = select(TeamMember.team_id).where(TeamMember.user_id == user.id)
    return select(Team.id).where(or_(Team.created_by == user.id, Team.id.in_(member_of)))


def _reviewed_institute_ids(user: User):
    """Institutes whose teams this user may review: faculty and institute admins."""
    ids = select(UniversityMember.university_id).where(UniversityMember.user_id == user.id)
    if user.role == RoleEnum.UNIVERSITY_ADMIN:
        return ids.where(UniversityMember.member_role == "admin")
    if user.role == RoleEnum.FACULTY:
        return ids
    return ids.where(false())


def team_insider_filter(user: User):
    """Teams whose full details, including member emails, this user may see."""
    if user.role not in UNIVERSITY_ROLES:
        return false()
    return or_(Team.id.in_(_own_team_ids(user)), Team.university_id.in_(_reviewed_institute_ids(user)))


def team_filter(user: User):
    if user.role == RoleEnum.GOVERNMENT:
        return Team.problem_id.in_(select(Problem.id).where(problem_filter(user)))
    if user.role == RoleEnum.INDUSTRY:
        return Team.id.in_(select(Solution.team_id).where(solution_filter(user)))
    return team_insider_filter(user)


def get_visible_team(db: Session, user: User, team_id: str) -> Team:
    team = db.query(Team).filter(Team.id == team_id, team_filter(user)).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    return team


def is_team_insider(db: Session, user: User, team_id: str) -> bool:
    return db.query(Team.id).filter(Team.id == team_id, team_insider_filter(user)).first() is not None


# ---------------------------------------------------------------------------
# Proposals (stored as solutions)
# ---------------------------------------------------------------------------
def owned_industry_ids(user: User):
    return select(Industry.id).where(Industry.created_by == user.id)


def _reviewed_solutions(user: User):
    """Proposals from institutes this user reviews, with or without a team."""
    institutes = _reviewed_institute_ids(user)
    teams = select(Team.id).where(Team.university_id.in_(institutes))
    authors = select(UniversityMember.user_id).where(UniversityMember.university_id.in_(institutes))
    return or_(
        Solution.team_id.in_(teams),
        and_(Solution.team_id.is_(None), Solution.author_id.in_(authors)),
    )


def solution_filter(user: User):
    if user.role == RoleEnum.GOVERNMENT:
        # Drafts are private to the team; government still sees the team's progress.
        return and_(
            Solution.status != SolutionStatusEnum.DRAFT,
            Solution.problem_id.in_(select(Problem.id).where(problem_filter(user))),
        )
    if user.role == RoleEnum.INDUSTRY:
        return and_(
            Solution.status.in_(APPROVED_PROPOSAL_STATUSES),
            or_(
                Solution.forwarded_to_industry_id.is_(None),
                Solution.forwarded_to_industry_id.in_(owned_industry_ids(user)),
            ),
        )
    if user.role in UNIVERSITY_ROLES:
        return or_(
            Solution.author_id == user.id,
            Solution.team_id.in_(_own_team_ids(user)),
            _reviewed_solutions(user),
        )
    return false()


def get_visible_solution(db: Session, user: User, solution_id: str) -> Solution:
    solution = db.query(Solution).filter(Solution.id == solution_id, solution_filter(user)).first()
    if not solution:
        raise HTTPException(status_code=404, detail="Proposal not found")
    return solution


def can_edit_solution(db: Session, user: User, solution: Solution) -> bool:
    """The author, their team, and their institute's reviewers."""
    if solution.author_id == user.id:
        return True
    if user.role not in UNIVERSITY_ROLES:
        return False
    return db.query(Solution.id).filter(Solution.id == solution.id, solution_filter(user)).first() is not None


def require_editable(solution: Solution) -> None:
    if solution.status in APPROVED_PROPOSAL_STATUSES:
        raise HTTPException(status_code=409, detail="This proposal was accepted and can no longer be edited.")


def can_review_solution(db: Session, user: User, solution: Solution) -> bool:
    """Approve, reject or forward. Nobody reviews a proposal they wrote."""
    if solution.author_id == user.id:
        return False
    if user.role not in (RoleEnum.FACULTY, RoleEnum.UNIVERSITY_ADMIN):
        return False
    reviewed = or_(Solution.team_id.in_(_own_team_ids(user)), _reviewed_solutions(user))
    return db.query(Solution.id).filter(Solution.id == solution.id, reviewed).first() is not None


# ---------------------------------------------------------------------------
# Collaborations
# ---------------------------------------------------------------------------
def collaboration_filter(user: User):
    if user.role == RoleEnum.INDUSTRY:
        return Collaboration.industry_id.in_(owned_industry_ids(user))
    if user.role == RoleEnum.CITIZEN:
        own = select(Solution.id).join(Problem, Problem.id == Solution.problem_id).where(problem_filter(user))
        return Collaboration.proposal_id.in_(own)
    return Collaboration.proposal_id.in_(select(Solution.id).where(solution_filter(user)))


def get_visible_collaboration(db: Session, user: User, collaboration_id: str) -> Collaboration:
    collaboration = (
        db.query(Collaboration)
        .filter(Collaboration.id == collaboration_id, collaboration_filter(user))
        .first()
    )
    if not collaboration:
        raise HTTPException(status_code=404, detail="Collaboration not found")
    return collaboration


def owns_industry(db: Session, user: User, industry_id: str) -> bool:
    if user.role != RoleEnum.INDUSTRY:
        return False
    industry = db.get(Industry, industry_id)
    return bool(industry and industry.created_by == user.id)
