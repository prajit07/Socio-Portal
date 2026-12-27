"""Progress of every team working on a problem.

Worked out from the team's proposals and collaborations, so it cannot drift from
them. A person who posts a solution without a team counts as a team of one.

Who sees what: government and admins see all teams, a team sees itself, faculty
and institute admins also see their institute's teams, a company sees the teams
it collaborates with, and the citizen who posted the problem sees the stages
without names. Everyone who sees the problem sees how many teams there are.
"""
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models.collaboration import Collaboration
from app.models.enums import RoleEnum
from app.models.org import University
from app.models.problem import Problem, Solution
from app.models.team import Team
from app.models.user import User
from app.services.visibility import collaboration_filter, solution_filter, team_insider_filter

# In order. A team's stage is the furthest one it has reached.
STAGES = (
    "formed", "rejected", "draft", "submitted", "under_review", "accepted", "forwarded",
    "interested", "funding", "prototype", "pilot", "implementation", "impact_logged",
)
_RANK = {stage: rank for rank, stage in enumerate(STAGES)}


def team_counts(db: Session, problem_ids: list[str]) -> dict[str, int]:
    """How many teams, including people working alone, are on each problem."""
    if not problem_ids:
        return {}
    counts = dict.fromkeys(problem_ids, 0)
    teams = (
        db.query(Team.problem_id, func.count(Team.id))
        .filter(Team.problem_id.in_(problem_ids))
        .group_by(Team.problem_id)
    )
    alone = (
        db.query(Solution.problem_id, func.count(func.distinct(Solution.author_id)))
        .filter(Solution.problem_id.in_(problem_ids), Solution.team_id.is_(None))
        .group_by(Solution.problem_id)
    )
    for query in (teams, alone):
        for problem_id, count in query:
            counts[problem_id] += count
    return counts


def _furthest(solutions, collaborations) -> dict:
    """The furthest stage over these (id, title, status) proposals."""
    best = {"stage": "formed", "proposal_id": None, "proposal_title": None}
    for solution_id, title, status in solutions:
        for stage in (status.value, *collaborations.get(solution_id, ())):
            if _RANK.get(stage, 0) > _RANK[best["stage"]]:
                best = {"stage": stage, "proposal_id": solution_id, "proposal_title": title}
    return best


def _collect(db: Session, team_condition, solution_condition, collaboration_condition=None) -> list[dict]:
    teams = (
        db.query(Team.id, Team.name, University.name)
        .outerjoin(University, University.id == Team.university_id)
        .filter(team_condition)
        .order_by(Team.created_at, Team.id)
        .all()
    )
    solutions = (
        db.query(Solution.id, Solution.title, Solution.status, Solution.team_id, Solution.author_id, User.name)
        .outerjoin(User, User.id == Solution.author_id)
        .filter(or_(Solution.team_id.in_([t[0] for t in teams]), solution_condition))
        .order_by(Solution.created_at, Solution.id)
        .all()
    )
    query = db.query(Collaboration.proposal_id, Collaboration.stage).filter(
        Collaboration.proposal_id.in_([s[0] for s in solutions])
    )
    if collaboration_condition is not None:
        query = query.filter(collaboration_condition)
    collaborations: dict[str, list[str]] = {}
    for proposal_id, stage in query:
        collaborations.setdefault(proposal_id, []).append(stage)

    by_team: dict[str, list] = {}
    alone: dict[str, tuple[str, list]] = {}
    for solution_id, title, status, team_id, author_id, author_name in solutions:
        if team_id:
            by_team.setdefault(team_id, []).append((solution_id, title, status))
        else:
            alone.setdefault(author_id, (author_name, []))[1].append((solution_id, title, status))
    rows = [
        {"team_id": tid, "name": name, "institute": institute, **_furthest(by_team.get(tid, []), collaborations)}
        for tid, name, institute in teams
    ]
    rows += [
        {"team_id": None, "name": name, "institute": None, **_furthest(items, collaborations)}
        for name, items in alone.values()
    ]
    return rows


def problem_progress(db: Session, problem: Problem, user: User) -> dict:
    """Team count plus the team details this user may see."""
    on_problem = Team.problem_id == problem.id
    alone = (Solution.problem_id == problem.id) & Solution.team_id.is_(None)
    if user.role in (RoleEnum.GOVERNMENT, RoleEnum.ADMIN, RoleEnum.CITIZEN):
        teams = _collect(db, on_problem, alone)
    elif user.role == RoleEnum.INDUSTRY:
        own = collaboration_filter(user)
        partners = db.query(Collaboration.proposal_id).filter(own)
        partner_teams = db.query(Solution.team_id).filter(Solution.id.in_(partners))
        teams = _collect(
            db, on_problem & Team.id.in_(partner_teams), alone & Solution.id.in_(partners), own
        )
    else:
        teams = _collect(db, on_problem & team_insider_filter(user), alone & solution_filter(user))
    if user.role == RoleEnum.GOVERNMENT:
        # Government sees that a draft exists, but not its content.
        for row in teams:
            if row["stage"] == "draft":
                row["proposal_id"] = row["proposal_title"] = None
    if user.role == RoleEnum.CITIZEN:
        teams = [{"stage": row["stage"]} for row in teams]
    return {"team_count": team_counts(db, [problem.id])[problem.id], "teams": teams}


def team_stage(db: Session, team_id: str) -> str:
    return _collect(db, Team.id == team_id, Solution.id.is_(None))[0]["stage"]
