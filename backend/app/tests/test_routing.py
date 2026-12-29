"""Audience routing: who posted a problem, where it goes and who can see it."""
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.models.enums import ProblemStatusEnum
from app.models.problem import Problem
from app.models.routing import Notification
from app.services import pipeline
from app.services.privacy import remove_contact_details
from scripts.route_existing_problems import route_existing

UNIVERSITY = ("student", "faculty", "university_admin")
EVERYONE = (*UNIVERSITY, "industry", "government", "citizen")


def viewers(world):
    return {role: world.user(role, f"viewer_{role}") for role in EVERYONE}


def who_sees(world, users, problem_id):
    """Roles that see the problem, checking list, search filters and detail agree."""
    seen = set()
    for role, api in users.items():
        listed = problem_id in api.problem_ids()
        filtered = api("GET", "/problems", 200, params={"submitter_id": world.problem(problem_id).submitter_id})
        assert listed == (problem_id in {p["id"] for p in filtered.json()})
        assert api("GET", f"/problems/{problem_id}").status_code == (200 if listed else 404)
        if listed:
            seen.add(role)
    return seen


# --- Citizen problems: the AI chooses ---------------------------------------

@pytest.mark.parametrize("choice,confidence,route,audience", [
    ("innovation", 0.95, "innovation", {*UNIVERSITY, "government"}),
    ("innovation", 0.70, "innovation", {*UNIVERSITY, "government"}),
    ("government_only", 0.90, "government_only", {"government"}),
    ("government_only", 0.69, "needs_review", {"government"}),
])
def test_citizen_problem_goes_to_the_chosen_audience(world, decider, choice, confidence, route, audience):
    decider.choose(choice, confidence)
    citizen = world.user("citizen")
    pid = world.post(citizen)
    problem = world.problem(pid)
    assert (problem.source, problem.route, problem.route_set_by) == ("citizen", route, "ai")
    assert problem.route_confidence == confidence
    assert problem.status == ProblemStatusEnum.OPEN
    assert who_sees(world, viewers(world), pid) == audience
    assert pid in citizen.problem_ids()


def waiting(api):
    return [p["id"] for p in api("GET", "/problems", 200, params={"needs_route": True}).json()]


FAILURES = {
    "timeout": lambda d: d.fail(httpx.ReadTimeout("slow")),
    "offline": lambda d: d.fail(httpx.ConnectError("down")),
    "server error": lambda d: d.respond(500, {}),
    "refusal": lambda d: d.respond(200, {"answers": {"route": {"type": "refusal"}}}),
    "unknown option": lambda d: d.choose("someone_else", 0.99),
    "bad confidence": lambda d: d.choose("innovation", 7),
    "wrong shape": lambda d: d.respond(200, []),
}


@pytest.mark.parametrize("name", FAILURES)
def test_ai_failure_sends_the_problem_to_review(world, decider, name):
    FAILURES[name](decider)
    gov, student = world.user("government"), world.user("student")
    pid = world.post(world.user("citizen"))
    problem = world.problem(pid)
    assert (problem.route, problem.route_confidence) == ("needs_review", None)
    assert problem.status == ProblemStatusEnum.OPEN
    assert waiting(gov) == [pid]
    assert waiting(student) == []
    assert "Choose a route" in gov("GET", "/notifications", 200).json()[0]["message"]


# --- The AI is busy (429): ask again in the background ------------------------

def busy(decider):
    decider.respond(429, {"error": {"code": 429, "message": "slow down"}})


def messages(api):
    return [n["message"] for n in api("GET", "/notifications", 200).json()]


def test_busy_ai_is_asked_again_with_longer_waits(world, decider, later):
    busy(decider)
    gov, student = world.user("government"), world.user("student")
    pid = world.post(world.user("citizen"))  # returns without waiting
    assert (len(decider.requests), len(later)) == (1, 1)
    assert waiting(gov) == [pid]  # safe in Route review if the server stops now
    assert messages(gov) == []

    waits = []
    while later:
        seconds, run = later.pop()
        waits.append(seconds)
        if len(waits) == 3:
            decider.choose("innovation", 0.9)
        run()
    assert waits == sorted(set(waits)) and len(waits) == 3
    assert len(decider.requests) == 4
    assert (world.problem(pid).route, world.problem(pid).route_set_by) == ("innovation", "ai")
    assert pid in student.problem_ids()
    assert waiting(gov) == []
    assert ["New problem routed" in m for m in messages(gov)] == [True]


def test_ai_that_stays_busy_ends_in_route_review(world, decider, later):
    busy(decider)
    gov = world.user("government")
    pid = world.post(world.user("citizen"))
    while later:
        later.pop()[1]()
    assert len(decider.requests) == 4
    assert waiting(gov) == [pid]
    assert ["Choose a route" in m for m in messages(gov)] == [True]


def test_retry_keeps_a_route_chosen_meanwhile(world, decider, later):
    busy(decider)
    gov = world.user("government")
    pid = world.post(world.user("citizen"))
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "government_only"})
    decider.choose("innovation", 0.99)
    later.pop()[1]()
    assert later == []
    assert len(decider.requests) == 1
    assert (world.problem(pid).route, world.problem(pid).route_set_by) == ("government_only", "manual")


def test_running_the_ai_again_by_hand_does_not_wait(world, decider, later):
    decider.fail(httpx.ReadTimeout("slow"))
    citizen = world.user("citizen")
    pid = world.post(citizen)
    busy(decider)
    citizen("POST", f"/ai/analyze/{pid}", 200)
    assert later == []
    assert world.problem(pid).route == "needs_review"


def test_missing_key_means_review_and_no_request(world, decider, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "")
    assert world.problem(world.post(world.user("citizen"))).route == "needs_review"
    assert decider.requests == []


def test_crash_in_the_analysis_still_opens_the_problem(world, decider, monkeypatch):
    def crash(*args, **kwargs):
        raise RuntimeError("model file missing")
    monkeypatch.setattr(pipeline.ai_categorization, "categorize", crash)
    problem = world.problem(world.post(world.user("citizen")))
    assert (problem.status, problem.route) == (ProblemStatusEnum.OPEN, "needs_review")


def test_request_matches_the_decisions_api_and_has_no_personal_data(world, decider):
    citizen = world.user("citizen", "Asha")
    citizen("POST", "/problems", 201, json={
        "title": "Water pump", "description": "Call 98765 43210 or asha@home.in. 25 homes, since 2024.",
        "address": "12 Secret Street", "evidence_text": "private voice note",
    })
    request = decider.requests[0]
    assert request["url"] == "https://openrouter.ai/api/v1/decisions"
    assert request["headers"] == {"Authorization": "Bearer test-key"}
    body = request["json"]
    assert set(body) == {"model", "state", "questions"}
    assert body["model"] == "perplexity/pplx-decider-v1.3:free"
    question = body["questions"]["route"]
    assert question["type"] == "choice"
    assert set(question["criteria"]) == {"innovation", "government_only"}
    sent = str(body)
    for private in ("98765", "asha", "Asha", "Secret Street", "voice note", citizen.id):
        assert private not in sent
    assert "25 homes, since 2024" in sent


def test_contact_details_are_removed_but_numbers_stay():
    assert remove_contact_details("+91 98765-43210, a.b@c.co.in") == "[phone], [email]"
    assert remove_contact_details("Ward 12, 1500 people, 2024-2025") == "Ward 12, 1500 people, 2024-2025"


def test_government_never_sees_contact_details_of_citizens(world, decider):
    decider.choose("innovation", 0.9)
    citizen, gov = world.user("citizen", "Asha"), world.user("government")
    world.set_user(citizen, phone="+919876543210")
    text = "call 98765 43210 or asha@home.in"
    details = {
        "title": f"Pump {text}", "description": f"Dry well, {text}. 25 homes since 2024",
        "address": f"Ward 12, {text}", "tags": ["water", "98765 43210"],
    }
    pid, twin = (citizen("POST", "/problems", 201, json=details).json()["id"] for _ in range(2))
    citizen("POST", f"/problems/{pid}/evidence", 201,
            files={"file": ("note.webm", b"audio")}, data={"type": "audio", "transcript": f"Hello, {text}"})
    citizen("POST", "/engagement/comments", 201,
            json={"entity_type": "problem", "entity_id": pid, "content": f"Any news? {text}"})
    note = gov("GET", "/notifications", 200).json()[0]["id"]

    answers = [
        gov("GET", "/problems", 200),
        gov("GET", "/problems", 200, params={"submitter_id": citizen.id}),
        gov("GET", f"/problems/{pid}", 200),
        gov("GET", f"/problems/{pid}/progress", 200),
        gov("GET", f"/problems/{pid}/evidence", 200),
        gov("GET", "/engagement/comments", 200, params={"entity_type": "problem", "entity_id": pid}),
        gov("GET", "/notifications", 200),
        gov("POST", f"/notifications/{note}/read", 200),
        gov("GET", "/government/analytics", 200),
        gov("GET", "/tags", 200),
        gov("POST", f"/ai/analyze/{twin}", 200),
        gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "government_only"}),
    ]
    for answer in answers:
        for private in ("98765", "43210", "asha@", "example.com"):
            assert private not in answer.text, f"{private} in {answer.request.url}"
    assert answers[10].json()["duplicates"]
    shown = answers[2].json()
    assert shown["description"] == "Dry well, call [phone] or [email]. 25 homes since 2024"
    assert shown["submitter"]["name"] == "Asha"
    assert shown["tags"] == ["water"]

    # Nothing is lost: the citizen and the database keep the original.
    assert citizen("GET", f"/problems/{pid}", 200).json()["description"] == details["description"]
    assert world.problem(pid).title == details["title"]


def test_government_posts_keep_their_own_contact_details(world, decider):
    gov = world.user("government")
    pid = world.post(gov, address="Helpline 98765 43210")
    assert gov("GET", f"/problems/{pid}", 200).json()["address"] == "Helpline 98765 43210"


# --- Government posts: government chooses -----------------------------------

@pytest.mark.parametrize("sent,saved,audience", [
    ({"audience": "students"}, "students", {*UNIVERSITY, "government"}),
    ({"audience": "industry"}, "industry", {"industry", "government"}),
    ({"audience": "both"}, "both", {*UNIVERSITY, "industry", "government"}),
    ({}, "both", {*UNIVERSITY, "industry", "government"}),
])
def test_government_post_goes_to_the_tagged_groups(world, decider, sent, saved, audience):
    pid = world.post(world.user("government"), **sent)
    problem = world.problem(pid)
    assert (problem.source, problem.audience, problem.route) == ("government", saved, None)
    assert problem.status == ProblemStatusEnum.OPEN
    assert problem.ai_category
    assert decider.requests == []
    assert who_sees(world, viewers(world), pid) == audience


def test_only_citizens_and_government_post(world, decider):
    body = {"title": "T", "description": "D"}
    for role in (*UNIVERSITY, "industry"):
        world.user(role)("POST", "/problems", 403, json=body)
    world.user("citizen")("POST", "/problems", 422, json={**body, "audience": "industry"})


# --- Guests and other endpoints ---------------------------------------------

def test_guests_get_totals_only(world, decider):
    pid = world.post(world.user("citizen"))
    guest = world.guest()
    guest("GET", "/problems", 401)
    guest("GET", f"/problems/{pid}", 401)
    stats = guest("GET", "/problems/stats", 200).json()
    assert stats["total_problems"] == 1
    assert all(isinstance(value, int) for value in stats.values())


def test_related_endpoints_follow_visibility(world, decider):
    decider.choose("government_only", 0.9)
    pid = world.post(world.user("citizen"))
    student = world.user("student", institute=world.institute())
    student("GET", f"/problems/{pid}/evidence", 404)
    student("POST", f"/problems/{pid}/evidence", 404, files={"file": ("a.txt", b"x")})
    student("GET", f"/problems/{pid}/solutions", 404)
    student("POST", f"/problems/{pid}/solutions", 404, json={"title": "T", "description": "D"})
    student("POST", "/teams", 404, json={"problem_id": pid, "name": "Team"})
    student("GET", "/engagement/comments", 404, params={"entity_type": "problem", "entity_id": pid})
    student("POST", "/engagement/comments", 404, json={"entity_type": "problem", "entity_id": pid, "content": "x"})
    student("GET", "/engagement/upvotes", 404, params={"problem_id": pid})
    student("POST", "/engagement/upvotes", 404, json={"problem_id": pid})
    student("GET", f"/classification/feedback/{pid}", 404)
    world.user("faculty")("POST", f"/ai/analyze/{pid}", 404)


def test_government_analytics_count_problems_in_review(world, decider):
    from app.api.v1 import government
    government._aggregate_cache.clear()
    citizen, gov = world.user("citizen"), world.user("government")
    world.post(citizen)
    decider.choose("innovation", 0.1)
    world.post(citizen)
    assert gov("GET", "/government/analytics", 200).json()["kpis"]["total_problems"] == 2
    government._aggregate_cache.clear()


# --- Changing a route --------------------------------------------------------

def test_government_chooses_and_corrects_a_route(world, decider):
    decider.choose("innovation", 0.2)
    pid = world.post(world.user("citizen"))
    gov, student = world.user("government"), world.user("student")
    assert pid not in student.problem_ids()
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "innovation"})
    assert pid in student.problem_ids()
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "government_only"})
    assert pid not in student.problem_ids()
    assert world.problem(pid).route_set_by == "manual"
    assert waiting(gov) == []


def test_only_government_changes_routes(world, decider):
    citizen = world.user("citizen")
    pid = world.post(citizen)
    for api in (citizen, world.user("student"), world.user("faculty"), world.user("university_admin")):
        api("PATCH", f"/problems/{pid}/route", 403, json={"route": "government_only"})


def test_route_and_audience_are_not_mixed_up(world, decider):
    gov = world.user("government")
    citizen_post, gov_post = world.post(world.user("citizen")), world.post(gov)
    gov("PATCH", f"/problems/{citizen_post}/route", 422, json={"audience": "industry"})
    gov("PATCH", f"/problems/{gov_post}/route", 422, json={"route": "innovation"})
    gov("PATCH", f"/problems/{gov_post}/route", 200, json={"audience": "industry"})
    assert world.problem(gov_post).audience == "industry"


def test_audience_is_notified_once(world, decider):
    unis, gov = world.user("university_admin"), world.user("government")
    industry = world.user("industry")
    citizen = world.user("citizen")
    pid = world.post(citizen)
    citizen("POST", f"/ai/analyze/{pid}", 200)

    def routed(api):
        return world.db.query(Notification).filter(
            Notification.user_id == api.id, Notification.reference_id == pid
        ).count()
    assert (routed(unis), routed(gov), routed(industry)) == (1, 1, 0)


# --- Re-running the AI -------------------------------------------------------

@pytest.mark.parametrize("trigger", ["analyze", "voice note"])
@pytest.mark.parametrize("status", ["IN_REVIEW", "IMPLEMENTED", "CLOSED", "DUPLICATE"])
def test_rerun_keeps_status_and_manual_route(world, decider, trigger, status):
    citizen, gov = world.user("citizen"), world.user("government")
    pid = world.post(citizen)
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "government_only"})
    world.set(pid, status=ProblemStatusEnum[status])
    decider.choose("innovation", 0.99)
    if trigger == "analyze":
        citizen("POST", f"/ai/analyze/{pid}", 200)
    else:
        citizen("POST", f"/problems/{pid}/evidence", 201,
                files={"file": ("note.webm", b"audio")}, data={"type": "audio", "transcript": "more details"})
        assert world.problem(pid).evidence_text == "more details"
    problem = world.problem(pid)
    assert problem.status == ProblemStatusEnum[status]
    assert (problem.route, problem.route_set_by) == ("government_only", "manual")


def test_manual_needs_review_is_kept_but_ai_needs_review_is_retried(world, decider):
    decider.fail(httpx.ReadTimeout("slow"))
    citizen, gov = world.user("citizen"), world.user("government")
    pid = world.post(citizen)
    decider.choose("innovation", 0.9)
    citizen("POST", f"/ai/analyze/{pid}", 200)
    assert world.problem(pid).route == "innovation"
    gov("PATCH", f"/problems/{pid}/route", 200, json={"route": "needs_review"})
    citizen("POST", f"/ai/analyze/{pid}", 200)
    assert world.problem(pid).route == "needs_review"


def test_person_choosing_during_the_ai_call_wins(world, decider):
    citizen = world.user("citizen")
    answer = decider.reply

    def reply():
        world.db.query(Problem).update({Problem.route: "government_only", Problem.route_set_by: "manual"})
        world.db.commit()
        return answer()
    decider.reply = reply
    problem = world.problem(world.post(citizen))
    assert (problem.route, problem.route_set_by) == ("government_only", "manual")


# --- Duplicates --------------------------------------------------------------

def test_government_can_reopen_a_wrong_duplicate(world, decider):
    citizen, gov = world.user("citizen"), world.user("government")
    pid = world.post(citizen)
    world.set(pid, status=ProblemStatusEnum.DUPLICATE)
    assert gov("GET", f"/problems/{pid}", 200).json()["allowed_statuses"] == ["open"]
    gov("PATCH", f"/problems/{pid}", 200, json={"status": "open"})
    assert pid in world.user("student").problem_ids()


def test_old_problems_without_a_route_wait_for_government(world, decider):
    gov, pid = world.user("government"), world.post(world.user("citizen"))
    world.set(pid, route=None)
    assert waiting(gov) == [pid]
    world.set(pid, status=ProblemStatusEnum.PENDING_VALIDATION)
    assert waiting(gov) == [] and pid not in gov.problem_ids()


def test_deleted_problems_are_not_duplicates(world, decider):
    citizen = world.user("citizen")
    body = {"title": "Leaking dam gate", "description": "Water escapes through the northern gate all night"}
    first = citizen("POST", "/problems", 201, json=body).json()["id"]
    second = citizen("POST", "/problems", 201, json=body).json()["id"]
    assert world.problem(second).status == ProblemStatusEnum.DUPLICATE
    for pid in (first, second):
        citizen("DELETE", f"/problems/{pid}", 204, json={"reason": "mistake"})
    third = citizen("POST", "/problems", 201, json=body).json()["id"]
    assert world.problem(third).status == ProblemStatusEnum.OPEN


def test_duplicate_does_not_reveal_someone_elses_problem(world, decider):
    body = {"title": "Leaking dam gate", "description": "Water escapes through the northern gate all night"}
    world.user("citizen", "first")("POST", "/problems", 201, json=body)
    other = world.user("citizen", "second")
    pid = other("POST", "/problems", 201, json=body).json()["id"]
    detail = other("GET", f"/problems/{pid}", 200).json()
    assert detail["status"] == "duplicate"
    assert detail["ai_duplicate_of"] is None
    assert other("POST", f"/ai/analyze/{pid}", 200).json()["duplicates"] == []


# --- Industry profiles -------------------------------------------------------

def test_company_profiles_belong_to_their_owner(world, decider):
    acme, rival = world.user("industry", "acme"), world.user("industry", "rival")
    iid = acme("POST", "/industries", 201, json={"name": "Acme"}).json()["id"]
    assert [i["id"] for i in acme("GET", "/industries/mine", 200).json()] == [iid]
    rival("PATCH", f"/industries/{iid}", 403, json={"name": "Mine"})
    rival("GET", f"/industries/{iid}/proposals", 403)
    acme("PATCH", f"/industries/{iid}", 403, json={"verified": True})
    acme("PATCH", f"/industries/{iid}", 200, json={"name": "Acme Ltd"})


# --- Script for existing problems -------------------------------------------

def test_existing_problems_script(world, decider):
    citizen = world.user("citizen")
    plain, with_work, routed = world.post(citizen), world.post(citizen), world.post(citizen)
    student = world.user("student")
    student("POST", f"/problems/{with_work}/solutions", 201, json={"title": "T", "description": "D"})
    for pid in (plain, with_work):
        world.set(pid, route=None, route_set_by=None, status=ProblemStatusEnum.PILOT)
    before = world.problem(plain).updated_at
    decider.requests.clear()
    decider.choose("government_only", 0.9)

    expected = {"government_only": 1, "innovation": 1}
    assert route_existing(world.db) == expected  # dry run
    assert world.problem(plain).route is None
    assert route_existing(world.db, apply=True) == expected
    assert (world.problem(plain).route, world.problem(with_work).route) == ("government_only", "innovation")
    assert world.problem(routed).route == "innovation"
    assert world.problem(plain).status == ProblemStatusEnum.PILOT
    assert world.problem(plain).updated_at == before
    assert len(decider.requests) == 2  # only the plain problem, once per run


def test_existing_problems_script_can_include_unsure_and_unfinished(world, decider):
    citizen = world.user("citizen")
    unsure, manual, stuck, running = (world.post(citizen) for _ in range(4))
    pending = {"route": None, "route_set_by": None, "status": ProblemStatusEnum.PENDING_VALIDATION}
    world.set(unsure, route="needs_review")
    world.set(manual, route="needs_review", route_set_by="manual")
    world.set(stuck, **pending, created_at=datetime.now(timezone.utc) - timedelta(days=2))
    world.set(running, **pending)
    decider.choose("government_only", 0.9)

    assert route_existing(world.db, apply=True) == {}
    assert route_existing(world.db, apply=True, everything=True) == {"government_only": 2}
    assert [world.problem(p).route for p in (unsure, manual, stuck, running)] == [
        "government_only", "needs_review", "government_only", None,
    ]
    assert world.problem(stuck).status == ProblemStatusEnum.OPEN
    assert world.problem(running).status == ProblemStatusEnum.PENDING_VALIDATION


def test_existing_problems_script_waits_when_the_ai_is_busy(world, decider, monkeypatch):
    pid = world.post(world.user("citizen"))
    world.set(pid, route=None, route_set_by=None)
    slept = []

    def sleep(seconds):
        slept.append(seconds)
        if len(slept) == 2:
            decider.choose("government_only", 0.9)
    monkeypatch.setattr("scripts.route_existing_problems.time.sleep", sleep)
    busy(decider)
    assert route_existing(world.db, apply=True) == {"government_only": 1}
    assert slept[:2] == [5, 15]


def test_existing_problems_script_stops_when_the_ai_is_down(world, decider):
    citizen = world.user("citizen")
    pids = [world.post(citizen) for _ in range(5)]
    for pid in pids:
        world.set(pid, route=None, route_set_by=None)
    decider.requests.clear()
    decider.fail(httpx.ConnectError("down"))
    route_existing(world.db, apply=True)
    assert len(decider.requests) == 3
    assert all(world.problem(pid).route is None for pid in pids)


# --- Same problem, same place ---------------------------------------------------

def _drain(lat, lon, words="Sewage drain overflowing onto the road beside the market"):
    return {"title": "Open drain overflowing", "description": words, "latitude": lat, "longitude": lon, "address": "Market Road"}


def test_same_issue_at_the_same_spot_is_a_duplicate(world, decider):
    first = world.user("citizen", "a")("POST", "/problems", 201, json=_drain(13.1400, 80.1000)).json()["id"]
    other = world.user("citizen", "b")
    # a few metres away, different wording
    second = other("POST", "/problems", 201, json=_drain(13.14004, 80.10003, "Drain water and sewage flooding the road near the market")).json()["id"]
    assert world.problem(first).status == ProblemStatusEnum.OPEN
    assert world.problem(second).status == ProblemStatusEnum.DUPLICATE


def test_same_words_in_another_village_are_not_a_duplicate(world, decider):
    world.user("citizen", "a")("POST", "/problems", 201, json=_drain(13.1400, 80.1000))
    far = world.user("citizen", "b")("POST", "/problems", 201, json=_drain(13.2000, 80.1800)).json()["id"]  # ~10 km away
    assert world.problem(far).status == ProblemStatusEnum.OPEN


def test_find_duplicates_uses_distance_and_category():
    from app.services.duplicate_detection import distance_m, is_same_problem

    assert 100 < distance_m(13.14, 80.10, 13.141, 80.10) < 120
    ok = dict(method="jaccard", same_address=False, same_category=True)
    assert is_same_problem(0.2, metres=40, **ok)
    assert is_same_problem(0.2, metres=300, **ok) is None      # nearby needs stronger wording
    assert is_same_problem(0.9, metres=900, **ok) is None      # a different place, whatever the words
    assert is_same_problem(0.2, metres=40, method="jaccard", same_address=False, same_category=False) is None
    assert is_same_problem(0.7, metres=None, method="jaccard", same_address=False, same_category=False)  # no pins: words only


def test_a_duplicate_is_attached_to_the_original_not_given_its_own_complaint(world, decider):
    from app.models.gov_org import ComplaintAssignment, ComplaintAssignmentHistory

    first = world.user("citizen", "a")("POST", "/problems", 201, json=_drain(13.1400, 80.1000)).json()["id"]
    second = world.user("citizen", "b")("POST", "/problems", 201, json=_drain(13.14003, 80.10002)).json()["id"]
    assert world.problem(second).ai_duplicate_of == first
    from app.services.pipeline import _assign_to_office
    _assign_to_office(world.db, second)
    assert world.db.query(ComplaintAssignment).filter_by(problem_id=second).count() == 0
