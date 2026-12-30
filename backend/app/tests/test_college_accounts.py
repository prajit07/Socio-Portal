"""Account care for college users (reset, switch off, transfer, forced password change),
the college profile that feeds matching, and attempts to get around the rules."""
import pytest

from app.core.config import settings
from app.models.problem import Problem
from app.models.routing import Notification, RoutingLog
from app.services import university_matching
from app.tests.test_college_signup import as_user, college, verified_head


def make_faculty(world, head, uni_id, email="prof@rmkcet.ac.in"):
    made = head("POST", f"/universities/{uni_id}/faculty", 201, json={"name": "Prof", "email": email, "department": "CSE"}).json()
    from app.models.user import User
    world.db.query(User).filter_by(email=email).update({"is_email_verified": True})
    world.db.commit()
    return made


def password_login(world, email, password, expect):
    return world.guest()("POST", "/auth/login", expect, data={"username": email, "password": password})


# --- P1 leftovers --------------------------------------------------------------

def test_new_accounts_must_change_their_one_time_password(world):
    uni, head = verified_head(world)
    made = make_faculty(world, head, uni)
    token = password_login(world, "prof@rmkcet.ac.in", made["password"], 200).json()["access_token"]
    auth = {"Authorization": f"Bearer {token}"}
    assert world.client.get("/api/v1/auth/me", headers=auth).json()["must_change_password"] is True
    world.client.post("/api/v1/auth/change-password", headers=auth, json={"current_password": "wrong", "new_password": "BrandNewPass1"}).status_code == 400
    r = world.client.post("/api/v1/auth/change-password", headers=auth, json={"current_password": "wrong-pass-1", "new_password": "BrandNewPass1"})
    assert r.status_code == 400
    ok = world.client.post("/api/v1/auth/change-password", headers=auth, json={"current_password": made["password"], "new_password": "BrandNewPass1"})
    assert ok.status_code == 200
    assert world.client.get("/api/v1/auth/me", headers=auth).json()["must_change_password"] is False
    password_login(world, "prof@rmkcet.ac.in", "BrandNewPass1", 200)


def test_head_resets_a_faculty_password_and_it_must_be_changed_again(world):
    uni, head = verified_head(world)
    made = make_faculty(world, head, uni)
    new = head("POST", f"/universities/{uni}/faculty/{made['user_id']}/reset-password", 200).json()
    password_login(world, "prof@rmkcet.ac.in", made["password"], 401)
    token = password_login(world, "prof@rmkcet.ac.in", new["password"], 200).json()["access_token"]
    assert world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["must_change_password"] is True


def test_switching_faculty_off_blocks_sign_in_and_existing_tokens(world):
    uni, head = verified_head(world)
    made = make_faculty(world, head, uni)
    token = password_login(world, "prof@rmkcet.ac.in", made["password"], 200).json()["access_token"]
    head("PATCH", f"/universities/{uni}/faculty/{made['user_id']}", 200, json={"active": False})
    password_login(world, "prof@rmkcet.ac.in", made["password"], 403)
    assert world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 403
    assert head("GET", f"/universities/{uni}/faculty", 200).json()[0]["active"] is False
    head("PATCH", f"/universities/{uni}/faculty/{made['user_id']}", 200, json={"active": True})
    password_login(world, "prof@rmkcet.ac.in", made["password"], 200)


def test_students_can_be_handed_to_another_faculty_member(world):
    uni, head = verified_head(world)
    f1, f2 = world.user("faculty", "f1", uni), world.user("faculty", "f2", uni)
    f1("POST", f"/universities/{uni}/students", 201, json={"name": "Arun", "email": "arun@example.com", "department": "CSE", "roll_number": "1"})
    head("POST", f"/universities/{uni}/faculty/{f1.id}/transfer-students", 200, json={"to_user_id": f2.id})
    assert [s["name"] for s in f2("GET", f"/universities/{uni}/students", 200).json()] == ["Arun"]
    assert f1("GET", f"/universities/{uni}/students", 200).json() == []
    head("POST", f"/universities/{uni}/faculty/{f1.id}/transfer-students", 422, json={"to_user_id": f1.id})
    head("POST", f"/universities/{uni}/faculty/{f1.id}/transfer-students", 422, json={"to_user_id": "usr_nobody"})


def test_faculty_reset_and_switch_off_only_their_own_students(world):
    uni, head = verified_head(world)
    f1, f2 = world.user("faculty", "f1", uni), world.user("faculty", "f2", uni)
    s = f1("POST", f"/universities/{uni}/students", 201, json={"name": "Arun", "email": "arun@example.com", "department": "CSE", "roll_number": "1"}).json()
    f2("POST", f"/universities/{uni}/students/{s['user_id']}/reset-password", 404)
    f2("PATCH", f"/universities/{uni}/students/{s['user_id']}", 404, json={"active": False})
    new = f1("POST", f"/universities/{uni}/students/{s['user_id']}/reset-password", 200).json()
    password_login(world, "arun@example.com", new["password"], 200)
    f1("PATCH", f"/universities/{uni}/students/{s['user_id']}", 200, json={"active": False})
    password_login(world, "arun@example.com", new["password"], 403)
    head("PATCH", f"/universities/{uni}/students/{s['user_id']}", 200, json={"active": True})


# --- P2: Tamil Nadu defaults, college profile, matching -------------------------

def test_registry_starts_with_the_default_state(world):
    from app.models.org import University
    college(world, "Chennai College")
    world.db.add(University(name="Pune College", state="Maharashtra", source="dce"))
    world.db.commit()
    g = world.guest()
    assert [c["name"] for c in g("GET", "/universities/registry", 200).json()] == ["Chennai College"]
    assert {c["name"] for c in g("GET", "/universities/registry", 200, params={"state": "all"}).json()} == {"Chennai College", "Pune College"}
    assert [c["name"] for c in g("GET", "/universities/registry", 200, params={"state": "Maharashtra"}).json()] == ["Pune College"]
    meta = g("GET", "/universities/registry/meta", 200).json()
    assert meta["default_state"] == settings.DEFAULT_STATE and {s["state"] for s in meta["states"]} == {"Tamil Nadu", "Maharashtra"}
    assert g("GET", "/universities/registry/districts", 200).json() == ["Tiruvallur"]


def test_head_describes_the_college_and_its_affiliation(world):
    uni, head = verified_head(world)
    anna = college(world, "Anna University", domains=("annauniv.edu",))
    out = head("PUT", f"/universities/{uni}/profile", 200, json={
        "parent_id": anna, "departments": [{"name": "Civil Engineering", "research_areas": ["water supply", "structures"]},
                                            {"name": "civil engineering"}, {"name": "CSE", "research_areas": []}]}).json()
    assert out["parent"]["name"] == "Anna University"
    assert [d["name"] for d in out["departments"]] == ["Civil Engineering", "CSE"]
    head("PUT", f"/universities/{uni}/profile", 422, json={"parent_id": "uni_missing"})
    head("PUT", f"/universities/{uni}/profile", 422, json={"parent_id": uni})
    world.user("faculty", "f", uni)("PUT", f"/universities/{uni}/profile", 403, json={"departments": []})


def _water_problem(world, address="Market Road, Tiruvallur"):
    pid = world.post(world.user("citizen", "reporter"))
    world.set(pid, ai_category="Water & Sanitation", route="innovation", address=address)
    return world.problem(pid)


def test_problems_are_matched_to_colleges_by_department_and_expertise(world):
    civil, head = verified_head(world)
    head("PUT", f"/universities/{civil}/profile", 200, json={"departments": [{"name": "Civil Engineering", "research_areas": ["water supply"]}]})
    other = college(world, "Arts Only College", domains=("arts.ac.in",))
    from app.models.org import University
    world.db.query(University).filter_by(id=other).update({"verified": True})
    world.db.commit()
    world.user("university_admin", "artshead", other)
    p = _water_problem(world)
    ranked = university_matching.rank(world.db, p)
    assert [m.university.id for m in ranked] == [civil]
    assert "Civil Engineering" in ranked[0].reasons[0] and "same district" in ranked[0].reasons
    gov = world.user("government", "gov")
    assert [m["id"] for m in gov("GET", "/universities/matches", 200, params={"problem_id": p.id}).json()] == [civil]
    head("GET", "/universities/matches", 403, params={"problem_id": p.id})


def test_routing_tells_matched_colleges_only_and_everyone_when_nobody_matches(world):
    from app.services import routing_engine

    civil, head = verified_head(world)
    other = college(world, "Arts Only College", domains=("arts.ac.in",))
    other_head = world.user("university_admin", "artshead", other)
    p = _water_problem(world)

    def notified():
        world.db.query(Notification).delete()
        world.db.query(RoutingLog).delete()
        world.db.commit()
        routing_engine.route_problem(world.db, world.problem(p.id))
        world.db.commit()
        return {n.user_id for n in world.db.query(Notification).all()}

    everyone = notified()
    assert {head.id, other_head.id} <= everyone  # nobody has described themselves: as before
    head("PUT", f"/universities/{civil}/profile", 200, json={"departments": [{"name": "Civil Engineering", "research_areas": ["water supply"]}]})
    after = notified()
    assert head.id in after and other_head.id not in after
    reason = world.db.query(RoutingLog).filter_by(routed_to_id=head.id).one().reason
    assert "Civil Engineering" in reason


def test_a_reviewer_cannot_approve_their_own_college(world, monkeypatch):
    from app.models.org import University
    uni = college(world, "Kongu Engineering College", domains=())
    from app.tests.test_college_signup import head_signup, verify_mail
    head_signup(world, uni, "head@kongu.edu")
    verify_mail(world, "head@kongu.edu")
    monkeypatch.setattr(settings, "PLATFORM_REVIEWER_EMAILS", "head@kongu.edu")
    me = as_user(world, "head@kongu.edu")
    assert me("GET", "/auth/me", 200).json()["is_reviewer"] is True
    me("POST", f"/universities/{uni}/review", 403, json={"approve": True})


# --- P3: attempts to get around the rules --------------------------------------

def test_a_head_cannot_manage_another_college(world):
    mine, head = verified_head(world)
    theirs = college(world, "Other College", domains=("other.ac.in",))
    for method, path, body in [
        ("POST", f"/universities/{theirs}/faculty", {"name": "X", "email": "x@other.ac.in", "department": "CSE"}),
        ("GET", f"/universities/{theirs}/faculty", None),
        ("PUT", f"/universities/{theirs}/profile", {"departments": []}),
        ("POST", f"/universities/{theirs}/students", {"name": "X", "email": "x@example.com", "department": "C", "roll_number": "1"}),
    ]:
        head(method, path, 403, **({"json": body} if body is not None else {}))


def test_students_and_faculty_cannot_escalate(world):
    uni, head = verified_head(world)
    faculty, student = world.user("faculty", "f", uni), world.user("student", "s", uni)
    other = world.user("student", "s2", uni)
    for who in (faculty, student):
        who("POST", f"/universities/{uni}/faculty", 403, json={"name": "X", "email": "x@rmkcet.ac.in", "department": "C"})
        who("PATCH", f"/universities/{uni}/faculty/{faculty.id}", 403, json={"active": False})
        who("POST", f"/universities/{uni}/faculty/{faculty.id}/reset-password", 403)
        who("GET", "/universities/review/pending", 403)
    student("POST", f"/universities/{uni}/students/{other.id}/reset-password", 403)
    student("GET", f"/universities/{uni}/students", 403)
    faculty("PUT", f"/universities/{uni}/my-expertise", 200, json={"expertise": ["water"]})
    student("PUT", f"/universities/{uni}/my-expertise", 403, json={"expertise": ["water"]})


def test_nobody_can_register_into_a_role_they_should_not_have(world):
    g = world.guest()
    for role in ("government", "faculty", "student", "admin"):
        g("POST", "/auth/register", 403, json={"name": "X", "email": f"{role}@example.com", "password": "TestPass12345", "role": role})
    g("POST", "/auth/register", 422, json={"name": "X", "email": "head@rmkcet.ac.in", "password": "TestPass12345", "role": "university_admin"})  # no college chosen
    assert world.db.query(__import__("app.models.user", fromlist=["User"]).User).count() == 0
    g("POST", "/auth/change-password", 401, json={"current_password": "a", "new_password": "BrandNewPass1"})


def test_codes_are_never_returned_in_production_even_without_a_mail_sender(world, monkeypatch):
    g = world.guest()
    body = {"email": "someone@rmkcet.ac.in", "purpose": "verify"}
    monkeypatch.setattr(settings, "RESEND_API_KEY", "")
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    assert g("POST", "/auth/request-otp", 200, json=body).json()["dev_code"]  # local dev: shown on screen
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    body["email"] = "other@rmkcet.ac.in"
    assert g("POST", "/auth/request-otp", 200, json=body).json()["dev_code"] is None


# --- hardening ------------------------------------------------------------------

def test_sign_in_attempts_are_limited_per_address(world):
    g = world.guest()
    statuses = [g("POST", "/auth/login", None, data={"username": "nobody@example.com", "password": "x"}).status_code for _ in range(22)]
    assert statuses[:20] == [404] * 20 and statuses[20:] == [429, 429]


def test_the_shared_seed_password_must_be_changed_in_production(world, monkeypatch):
    gov = world.user("government", "gov")
    from app.core.security import hash_password
    from app.models.user import User
    world.db.query(User).filter_by(id=gov.id).update({"password_hash": hash_password(settings.SEED_SHARED_PASSWORD)})
    world.db.commit()
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    token = password_login(world, "gov@example.com", settings.SEED_SHARED_PASSWORD, 200).json()["access_token"]
    assert world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["must_change_password"] is True


# --- overdue escalation and the reporter's confirm / reopen --------------------
from app.tests.test_officer_access import grid  # noqa: E402,F401  (fixture)


def test_overdue_complaints_move_up_one_office_at_a_time(grid):
    from datetime import timedelta
    from app.models.gov_org import ComplaintAssignment, ComplaintAssignmentHistory
    from app.services import grievance_routing as gr

    pid = grid.complaint("PONN4A")
    a = grid.db.query(ComplaintAssignment).filter_by(problem_id=pid).one()
    a.sla_due_at = gr._now() - timedelta(hours=1)
    grid.db.commit()
    assert gr.auto_escalate_overdue(grid.db) == 1
    grid.db.refresh(a)
    assert a.office_id == grid.o["PONN4"].id
    assert a.sla_due_at is not None and grid.db.query(ComplaintAssignmentHistory).filter_by(problem_id=pid, event="escalated").count() == 1
    assert gr.auto_escalate_overdue(grid.db) == 0  # new deadline: not again straight away
    other = grid.complaint("PONN4A", title="Streetlight out")
    assert gr.auto_escalate_overdue(grid.db) == 0  # not overdue


def test_reporter_confirms_or_reopens_a_resolved_complaint(grid):
    from app.models.gov_org import ComplaintAssignment
    from app.services import grievance_routing as gr
    from app.tests.test_college_signup import as_user

    pid = grid.complaint("PONN4A")
    a = grid.db.query(ComplaintAssignment).filter_by(problem_id=pid).one()
    reporter = as_user(grid.w, "grid_citizen@example.com")
    reporter("POST", f"/problems/{pid}/feedback", 409, json={"fixed": True})  # not resolved yet
    a.status, a.resolved_at = "RESOLVED", gr._now()
    grid.db.commit()
    reporter("POST", f"/problems/{pid}/feedback", 200, json={"fixed": True})
    reporter("POST", f"/problems/{pid}/feedback", 200, json={"fixed": False})
    grid.db.refresh(a)
    assert a.status == "IN_PROGRESS" and a.resolved_at is None
    reporter("POST", f"/problems/{pid}/feedback", 409, json={"fixed": True})  # reopened, not resolved again
    grid.w.user("citizen", "stranger")("POST", f"/problems/{pid}/feedback", 404, json={"fixed": True})


def test_feedback_state_is_only_true_for_the_reporter_of_a_resolved_complaint(grid):
    from app.models.gov_org import ComplaintAssignment
    from app.services import grievance_routing as gr
    from app.tests.test_college_signup import as_user

    pid = grid.complaint("PONN4A")
    reporter = as_user(grid.w, "grid_citizen@example.com")
    assert reporter("GET", f"/problems/{pid}/feedback", 200).json() == {"can": False}
    a = grid.db.query(ComplaintAssignment).filter_by(problem_id=pid).one()
    a.status, a.resolved_at = "RESOLVED", gr._now()
    grid.db.commit()
    assert reporter("GET", f"/problems/{pid}/feedback", 200).json() == {"can": True}
    assert grid.w.user("citizen", "other")("GET", f"/problems/{pid}/feedback", 200).json() == {"can": False}


# --- industry expertise domains: typed-in entries are kept and offered to others -----

def test_typed_in_expertise_domains_are_tidied_stored_and_offered(world):
    ind = world.user("industry", "maker")
    made = ind("POST", "/industries", 201, json={"name": "Acme", "type": "startup",
                                                  "domain_tags": ["Water & Sanitation", "  Solar  Microgrids ", "solar microgrids", "", "Water & Sanitation"]}).json()
    assert made["domain_tags"] == ["Water & Sanitation", "Solar Microgrids"]
    ind("PATCH", f"/industries/{made['id']}", 200, json={"domain_tags": ["Solar Microgrids", "Biogas"]})
    other = world.user("industry", "other")
    other("POST", "/industries", 201, json={"name": "Beta", "type": "ngo", "domain_tags": ["Biogas"]})
    options = world.guest()("GET", "/industries/domains", 200).json()  # open: the sign-up form needs it
    assert options[0] == "Biogas" and "Solar Microgrids" in options
    assert len(ind("POST", "/industries", 201, json={"name": "Many", "type": "ngo", "domain_tags": [f"d{i}" for i in range(40)]}).json()["domain_tags"]) == 20
