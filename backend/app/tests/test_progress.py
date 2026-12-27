"""Problem status rules, many teams per problem, and proposal permissions."""
import pytest

from app.models.enums import ProblemStatusEnum


@pytest.fixture()
def two_teams(world, decider):
    """Two institutes, each with a student-led team on the same innovation problem."""
    world.citizen = world.user("citizen")
    world.pid = world.post(world.citizen)
    world.gov, world.admin = world.user("government"), world.user("admin")
    for key in "ab":
        institute = world.institute(f"Institute {key}")
        student = world.user("student", f"student_{key}", institute)
        faculty = world.user("faculty", f"faculty_{key}", institute)
        team = student("POST", "/teams", 201, json={"problem_id": world.pid, "name": f"Team {key}"}).json()["id"]
        proposal = student("POST", "/proposals", 201, json={
            "team_id": team, "problem_id": world.pid, "title": f"Idea {key}", "description": "secret plan",
        }).json()["id"]
        setattr(world, key, type("Side", (), dict(student=student, faculty=faculty, team=team, proposal=proposal)))
    return world


def company(world, name):
    api = world.user("industry", name)
    api.industry = api("POST", "/industries", 201, json={"name": name}).json()["id"]
    return api


def collaborate(api, proposal):
    return api("POST", "/collaborations", 201, json={"proposal_id": proposal, "industry_id": api.industry}).json()["id"]


def progress(api, pid):
    return api("GET", f"/problems/{pid}/progress", 200).json()


# --- Problem status ----------------------------------------------------------

def test_government_only_moves_through_processing_to_completed(world, decider):
    decider.choose("government_only", 0.9)
    citizen, gov = world.user("citizen"), world.user("government")
    pid = world.post(citizen)
    url = f"/problems/{pid}"
    gov("PATCH", url, 409, json={"status": "implemented"})  # not before processing
    gov("PATCH", url, 409, json={"status": "closed"})
    assert gov("PATCH", url, 200, json={"status": "in_review"}).json()["allowed_statuses"] == ["implemented", "open"]
    gov("PATCH", url, 200, json={"status": "implemented"})
    detail = citizen("GET", url, 200).json()
    assert (detail["status"], detail["allowed_statuses"]) == ("implemented", [])


@pytest.mark.parametrize("by_government", [False, True])
def test_other_problems_stay_open_until_closed(world, decider, by_government):
    gov, admin = world.user("government"), world.user("admin")
    pid = world.post(gov if by_government else world.user("citizen"))
    student = world.user("student", institute=world.institute())
    gov("PATCH", f"/problems/{pid}", 409, json={"status": "in_review"})
    student("POST", "/teams", 201, json={"problem_id": pid, "name": "In time"})
    gov("PATCH", f"/problems/{pid}", 200, json={"status": "closed"})
    student("POST", "/teams", 409, json={"problem_id": pid, "name": "Too late"})
    student("POST", f"/problems/{pid}/solutions", 409, json={"title": "T", "description": "D"})
    admin("PATCH", f"/problems/{pid}", 200, json={"status": "open"})
    student("POST", "/teams", 201, json={"problem_id": pid, "name": "Reopened"})


def test_nobody_else_can_change_the_status(world, decider):
    citizen = world.user("citizen")
    pid = world.post(citizen)
    for api in (citizen, world.user("faculty"), world.user("university_admin")):
        api("PATCH", f"/problems/{pid}", 403, json={"status": "closed"})
    world.user("student")("PATCH", f"/problems/{pid}", 403, json={"status": "closed"})
    citizen("PATCH", f"/problems/{pid}", 403, json={"ai_priority": "critical"})
    citizen("PATCH", f"/problems/{pid}", 200, json={"title": "Clearer title"})
    assert world.problem(pid).status == ProblemStatusEnum.OPEN
    assert world.problem(pid).title == "Clearer title"


def test_admin_status_endpoint_refuses_unknown_values(world, decider):
    pid = world.post(world.user("citizen"))
    admin = world.user("admin")
    for status in ("under_review", "in_progress", "nonsense"):
        admin("POST", f"/admin/problems/{pid}/status", 422, json={"status": status})
    admin("POST", f"/admin/problems/{pid}/status", 200, json={"status": "rejected"})


def test_rerouting_a_processing_problem_reopens_it(world, decider):
    decider.choose("government_only", 0.9)
    pid = world.post(world.user("citizen"))
    gov = world.user("government")
    gov("PATCH", f"/problems/{pid}", 200, json={"status": "in_review"})
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "innovation"})
    assert world.problem(pid).status == ProblemStatusEnum.OPEN


# --- Two teams on one problem ------------------------------------------------

def test_one_teams_work_never_changes_the_problem_or_the_other_team(two_teams):
    w = two_teams
    acme = company(w, "acme")
    w.a.student("POST", f"/proposals/{w.a.proposal}/submit", 200)
    assert w.problem(w.pid).status == ProblemStatusEnum.OPEN
    w.a.faculty("POST", f"/proposals/{w.a.proposal}/approve", 200)
    w.a.faculty("POST", f"/proposals/{w.a.proposal}/forward", 200, json={"industry_id": acme.industry})
    collaboration = collaborate(acme, w.a.proposal)
    for stage in ("prototype", "pilot", "implementation", "impact_logged"):
        acme("PATCH", f"/collaborations/{collaboration}", 200, json={"stage": stage})
        assert w.problem(w.pid).status == ProblemStatusEnum.OPEN

    seen = {t["name"]: t["stage"] for t in progress(w.gov, w.pid)["teams"]}
    assert seen == {"Team a": "impact_logged", "Team b": "draft"}
    w.b.student("POST", f"/proposals/{w.b.proposal}/submit", 200)  # b can carry on


def test_each_viewer_gets_the_right_progress(two_teams):
    w = two_teams
    mine = progress(w.a.student, w.pid)
    assert mine["team_count"] == 2
    assert [t["name"] for t in mine["teams"]] == ["Team a"]
    assert [t["name"] for t in progress(w.b.faculty, w.pid)["teams"]] == ["Team b"]
    assert progress(w.user("student", "outsider"), w.pid) == {"team_count": 2, "teams": []}
    assert progress(w.citizen, w.pid) == {"team_count": 2, "teams": [{"stage": "draft"}, {"stage": "draft"}]}
    government = progress(w.gov, w.pid)["teams"]
    assert sorted(t["name"] for t in government) == ["Team a", "Team b"]
    assert all(t["proposal_title"] is None for t in government)  # drafts stay private
    assert w.gov("GET", "/problems", 200).json()[0]["team_count"] == 2


def test_person_without_a_team_counts_once(world, decider):
    pid = world.post(world.user("citizen"))
    student = world.user("student")
    for title in ("First", "Second"):
        student("POST", f"/problems/{pid}/solutions", 201, json={"title": title, "description": "D"})
    result = progress(student, pid)
    assert result["team_count"] == 1
    assert [t["name"] for t in result["teams"]] == ["student"]


# --- Team and proposal privacy -----------------------------------------------

def test_team_pages_are_private_and_hide_emails(two_teams):
    w = two_teams
    url = f"/teams/{w.a.team}"
    for insider in (w.a.student, w.a.faculty, w.admin):
        assert insider("GET", url, 200).json()["members"][0]["email"] == "student_a@example.com"
    outside_view = w.gov("GET", url, 200)
    assert outside_view.json()["members"][0]["name"] == "student_a"
    assert "@example.com" not in outside_view.text
    for outsider in (w.b.student, w.b.faculty, w.citizen, company(w, "acme")):
        outsider("GET", url, 404)
        assert w.a.team not in outsider("GET", "/teams", 200).text

    # A company sees the team behind an approved proposal, still without emails.
    zeta = company(w, "zeta")
    w.a.student("POST", f"/proposals/{w.a.proposal}/submit", 200)
    zeta("GET", url, 404)
    w.a.faculty("POST", f"/proposals/{w.a.proposal}/approve", 200)
    company_view = zeta("GET", url, 200)
    assert "@example.com" not in company_view.text
    # Government loses access when the problem leaves its view.
    w.admin("PATCH", f"/problems/{w.pid}/route", 200, json={"route": "needs_review"})
    w.gov("GET", url, 404)


def test_proposals_are_private_to_the_right_people(two_teams):
    w = two_teams
    urls = (f"/proposals/{w.a.proposal}", f"/problems/{w.pid}/solutions/{w.a.proposal}")
    acme = company(w, "acme")
    for url in urls:
        for reader in (w.a.student, w.a.faculty, w.admin):
            reader("GET", url, 200)
        for outsider in (w.b.student, w.b.faculty, w.citizen, w.gov, acme):  # still a draft
            outsider("GET", url, 404)
    w.b.student("PATCH", urls[0], 404, json={"title": "Hijacked"})
    w.b.student("POST", f"{urls[0]}/submit", 404)
    assert [p["id"] for p in w.b.student("GET", f"/problems/{w.pid}/solutions", 200).json()] == [w.b.proposal]
    assert [p["id"] for p in w.a.student("GET", "/proposals", 200).json()] == [w.a.proposal]

    w.a.student("POST", f"{urls[0]}/submit", 200)
    w.gov("GET", urls[0], 200)
    w.gov("PATCH", urls[1], 403, json={"title": "Edited"})


def test_companies_see_a_proposal_only_after_approval(two_teams):
    w = two_teams
    acme = company(w, "acme")
    url = f"/proposals/{w.a.proposal}"
    lists = ("/proposals", f"/industries/{acme.industry}/proposals")
    interest = {"proposal_id": w.a.proposal, "industry_id": acme.industry}
    w.a.student("POST", f"{url}/submit", 200)
    acme("GET", url, 404)
    acme("GET", f"/problems/{w.pid}/solutions/{w.a.proposal}", 404)
    acme("POST", "/collaborations", 404, json=interest)
    for path in lists:
        assert acme("GET", path, 200).json() == []

    w.a.faculty("POST", f"{url}/approve", 200)
    acme("GET", url, 200)
    acme("PATCH", url, 403, json={"title": "Edited"})
    acme("POST", "/collaborations", 201, json=interest)
    for path in lists:
        assert [p["id"] for p in acme("GET", path, 200).json()] == [w.a.proposal]


def test_accepted_proposals_cannot_be_edited(two_teams):
    w = two_teams
    urls = (f"/proposals/{w.a.proposal}", f"/problems/{w.pid}/solutions/{w.a.proposal}")
    w.a.student("POST", f"{urls[0]}/submit", 200)
    w.a.student("PATCH", urls[0], 200, json={"title": "Last change"})
    w.a.faculty("POST", f"{urls[0]}/approve", 200)
    for url in urls:
        for editor in (w.a.student, w.a.faculty, w.admin):
            editor("PATCH", url, 409, json={"description": "Changed later"})
    # A reviewer can still withdraw the approval, even though the form sends the text back.
    unchanged = {"title": "Last change", "description": "secret plan"}
    w.a.faculty("PATCH", urls[1], 200, json={**unchanged, "status": "under_review"})
    w.a.student("PATCH", urls[0], 200, json={"title": "Changed on request"})
    w.a.faculty("POST", f"{urls[0]}/approve", 200)
    w.a.faculty("POST", f"{urls[0]}/forward", 200, json={})
    for url in urls:
        w.a.student("PATCH", url, 409, json={"title": "Too late"})


def test_forwarding_a_submitted_proposal_records_the_approval(two_teams):
    w = two_teams
    url = f"/proposals/{w.a.proposal}"
    w.a.student("POST", f"{url}/submit", 200)
    assert w.a.faculty("POST", f"{url}/forward", 200, json={}).json()["approved_by"] == w.a.faculty.id


def test_notifications_open_the_right_page(two_teams):
    w = two_teams
    url = f"/proposals/{w.a.proposal}"
    w.a.student("POST", f"/teams/{w.a.team}/members", 201, json={"user_id": w.b.student.id})
    w.a.student("POST", f"{url}/submit", 200)
    w.a.faculty("POST", f"{url}/approve", 200)
    page = f"/problems/{w.pid}/solutions/{w.a.proposal}"
    assert [n["link"] for n in w.a.student("GET", "/notifications", 200).json()] == [page]
    w.a.student("GET", page, 200)  # the page loads the same path from the API
    assert w.b.student("GET", "/notifications", 200).json()[0]["link"] == f"/university/teams/{w.a.team}"
    w.gov("PATCH", f"/problems/{w.pid}/route", 200, json={"route": "innovation"})
    official = w.user("government", "official")
    pid = w.post(w.citizen)
    w.admin("PATCH", f"/problems/{pid}/route", 200, json={"route": "government_only"})
    assert {n["link"] for n in official("GET", "/notifications", 200).json()} >= {f"/problems/{pid}"}


def test_forwarded_proposal_is_only_for_that_company(two_teams):
    w = two_teams
    acme, rival = company(w, "acme"), company(w, "rival")
    w.a.student("POST", f"/proposals/{w.a.proposal}/submit", 200)
    w.a.faculty("POST", f"/proposals/{w.a.proposal}/forward", 200, json={"industry_id": acme.industry})
    acme("GET", f"/proposals/{w.a.proposal}", 200)
    rival("GET", f"/proposals/{w.a.proposal}", 404)
    rival("POST", "/collaborations", 404, json={"proposal_id": w.a.proposal, "industry_id": rival.industry})


def test_cannot_use_another_team_or_add_outsiders(two_teams):
    w = two_teams
    body = {"team_id": w.a.team, "problem_id": w.pid, "title": "T", "description": "D"}
    w.b.student("POST", "/proposals", 404, json=body)
    w.b.student("POST", f"/teams/{w.a.team}/members", 404, json={"user_id": w.b.student.id})
    w.a.student("POST", f"/teams/{w.a.team}/members", 422, json={"user_id": w.citizen.id})
    w.a.student("POST", f"/teams/{w.a.team}/members", 201, json={"user_id": w.b.student.id})
    w.b.student("GET", f"/teams/{w.a.team}", 200)


# --- Approval ----------------------------------------------------------------

def test_author_cannot_accept_their_own_solution(two_teams):
    w = two_teams
    url = f"/problems/{w.pid}/solutions/{w.a.proposal}"
    w.a.student("PATCH", url, 200, json={"status": "submitted"})
    for status in ("accepted", "forwarded", "under_review"):
        w.a.student("PATCH", url, 403, json={"status": status})
    w.a.student("POST", f"/proposals/{w.a.proposal}/approve", 403)
    w.b.faculty("POST", f"/proposals/{w.a.proposal}/approve", 404)  # another institute
    w.gov("PATCH", url, 403, json={"status": "accepted"})
    accepted = w.a.faculty("PATCH", url, 200, json={"status": "accepted"}).json()
    assert accepted["approved_by"] == w.a.faculty.id


@pytest.mark.parametrize("role", ["faculty", "university_admin", "admin"])
def test_reviewer_roles_cannot_accept_their_own_solution_either(world, decider, role):
    pid = world.post(world.user("citizen"))
    author = world.user(role, institute=world.institute())
    sid = author("POST", f"/problems/{pid}/solutions", 201, json={"title": "T", "description": "D"}).json()["id"]
    author("PATCH", f"/problems/{pid}/solutions/{sid}", 200, json={"status": "submitted"})
    author("PATCH", f"/problems/{pid}/solutions/{sid}", 403, json={"status": "accepted"})
    author("POST", f"/proposals/{sid}/approve", 403)
    author("POST", f"/proposals/{sid}/forward", 403, json={})


# --- Industry ----------------------------------------------------------------

def test_companies_cannot_submit_solutions(world, decider):
    pid = world.post(world.user("government"), audience="industry")
    acme = company(world, "acme")
    acme("GET", f"/problems/{pid}", 200)
    acme("POST", f"/problems/{pid}/solutions", 403, json={"title": "T", "description": "D"})
    acme("POST", "/teams", 403, json={"problem_id": pid, "name": "T"})
    acme("POST", "/proposals", 403, json={"team_id": "x", "problem_id": pid, "title": "T", "description": "D"})


def test_collaborations_belong_to_the_company_and_the_team(two_teams):
    w = two_teams
    acme, rival = company(w, "acme"), company(w, "rival")
    w.a.student("POST", f"/proposals/{w.a.proposal}/submit", 200)
    w.a.faculty("POST", f"/proposals/{w.a.proposal}/approve", 200)
    rival("POST", "/collaborations", 403, json={"proposal_id": w.a.proposal, "industry_id": acme.industry})
    url = f"/collaborations/{collaborate(acme, w.a.proposal)}"
    for outsider in (rival, w.b.student):
        outsider("GET", url, 404)
        outsider("PATCH", url, 404, json={"stage": "impact_logged"})
        outsider("POST", f"{url}/impact", 404, json={"beneficiaries_count": 9})
        outsider("POST", f"{url}/milestones", 404, json={"title": "M"})
        assert outsider("GET", "/collaborations", 200).json() == []
    w.a.student("POST", f"{url}/milestones", 201, json={"title": "Prototype"})
    w.a.student("PATCH", url, 403, json={"stage": "pilot"})
    w.a.student("POST", f"{url}/impact", 403, json={"beneficiaries_count": 9})
    w.gov("GET", url, 200)
    w.gov("POST", f"{url}/milestones", 403, json={"title": "M"})
    acme("POST", f"{url}/impact", 201, json={"beneficiaries_count": 9})
    # Another company learns nothing about this partnership.
    assert progress(w.a.student, w.pid)["teams"][0]["stage"] == "interested"
    assert rival("GET", f"/teams/{w.a.team}", 200).json()["stage"] is None
