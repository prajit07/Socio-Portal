"""Faculty approval, team member search, and lists that used to crash."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.security import hash_password
from app.models.engagement import AuditLog
from app.models.org import UniversityMember
from app.models.user import User
from scripts.review_accounts import institutes, privileged_accounts

PASSWORD = "TestPass12345"


def sign_up(world, role, email, expect=201, **extra):
    body = {"name": "Someone", "email": email, "password": PASSWORD, "role": role, **extra}
    return world.guest()("POST", "/auth/register", expect, json=body).json()


def log_in(world, email, expect):
    return world.guest()("POST", "/auth/login", expect, data={"username": email, "password": PASSWORD})


# --- Approval ----------------------------------------------------------------

def test_university_admin_waits_for_a_site_admin(world):
    account = sign_up(world, "university_admin", "head@example.com")
    assert account["is_approved"] is False
    log_in(world, "head@example.com", 403)
    other_head = world.user("university_admin", "other", world.institute())
    other_head("PATCH", f"/admin/users/{account['id']}", 403, json={"is_approved": True})
    world.user("admin")("PATCH", f"/admin/users/{account['id']}", 200, json={"is_approved": True})
    log_in(world, "head@example.com", 200)


def test_faculty_are_approved_by_their_own_institute(world):
    home, away = world.institute("Home"), world.institute("Away")
    head, rival = world.user("university_admin", "head", home), world.user("university_admin", "rival", away)
    fid = sign_up(world, "faculty", "prof@example.com", university_id=home)["id"]
    log_in(world, "prof@example.com", 403)

    waiting = [m for m in head("GET", f"/universities/{home}/members", 200).json() if not m["is_approved"]]
    assert [(m["user_id"], m["member_role"]) for m in waiting] == [(fid, "faculty_mentor")]

    rival("POST", f"/universities/{home}/faculty/{fid}/approve", 403)
    rival("POST", f"/universities/{away}/faculty/{fid}/approve", 404)
    # Adding the person to a second institute must not let its admin approve them.
    rival("POST", f"/universities/{away}/members", 201, json={"user_id": fid, "member_role": "faculty_mentor"})
    rival("POST", f"/universities/{away}/faculty/{fid}/approve", 403)
    log_in(world, "prof@example.com", 403)
    world.db.query(UniversityMember).filter_by(university_id=away, user_id=fid).delete()
    world.db.commit()

    world.user("student", "student", home)("POST", f"/universities/{home}/faculty/{fid}/approve", 403)
    world.user("faculty", "colleague", home)("POST", f"/universities/{home}/faculty/{fid}/approve", 403)
    head("POST", f"/universities/{home}/faculty/{fid}/approve", 200)
    log_in(world, "prof@example.com", 200)
    assert world.db.query(AuditLog).filter_by(action="approve_faculty", entity_id=fid).count() == 1


def test_unapproved_university_admin_cannot_approve(world):
    home = world.institute()
    head = world.user("university_admin", "head", home)
    world.set_user(head, is_approved=False)
    fid = sign_up(world, "faculty", "prof@example.com", university_id=home)["id"]
    head("POST", f"/universities/{home}/faculty/{fid}/approve", 403)


def test_site_admin_can_approve_faculty_and_only_faculty_use_this_route(world):
    home = world.institute()
    fid = sign_up(world, "faculty", "prof@example.com", university_id=home)["id"]
    world.user("admin")("POST", f"/universities/{home}/faculty/{fid}/approve", 200)
    log_in(world, "prof@example.com", 200)
    deputy = world.user("university_admin", "deputy", home)
    world.set_user(deputy, is_approved=False)
    head = world.user("university_admin", "head", home)
    head("POST", f"/universities/{home}/faculty/{deputy.id}/approve", 404)


def test_faculty_have_to_name_a_real_institute(world):
    sign_up(world, "faculty", "prof@example.com", expect=422)
    sign_up(world, "faculty", "prof@example.com", expect=404, university_id="uni_missing")
    assert world.db.query(User).count() == 0


def test_faculty_cannot_link_themselves_into_another_institute(world):
    home, away = world.institute("Home"), world.institute("Away")
    settled, new = world.user("faculty", "settled", home), world.user("faculty", "new")
    settled("POST", f"/universities/{away}/self-link", 403, json={})
    # Older accounts without an institute may choose one, then wait again.
    new("POST", f"/universities/{away}/self-link", 200, json={})
    new("GET", "/auth/me", 403)
    world.user("university_admin", "head", away)("POST", f"/universities/{away}/faculty/{new.id}/approve", 200)
    new("GET", "/auth/me", 200)
    student = world.user("student", "student", home)
    student("POST", f"/universities/{away}/self-link", 200, json={})
    student("GET", "/auth/me", 200)


def test_other_sign_ups_do_not_wait(world):
    for role in ("citizen", "student", "industry"):
        assert sign_up(world, role, f"{role}@example.com")["is_approved"] is True
        log_in(world, f"{role}@example.com", 200)


def test_review_lists_faculty_and_university_admins_with_their_institute(world):
    home = world.institute("Home")
    people = {role: world.user(role, institute=home) for role in ("faculty", "university_admin", "student")}
    people |= {role: world.user(role) for role in ("admin", "government", "citizen", "industry")}
    listed = privileged_accounts(world.db)
    assert {u.role.value for u in listed} == {"faculty", "university_admin", "admin", "government"}
    assert institutes(world.db, listed) == {people["faculty"].id: "Home", people["university_admin"].id: "Home"}


# --- Emails ------------------------------------------------------------------

def test_login_ignores_the_case_of_the_email(world):
    assert sign_up(world, "citizen", "Asha.Rao@Example.com")["email"] == "asha.rao@example.com"
    for typed in ("asha.rao@example.com", "ASHA.RAO@EXAMPLE.COM", " Asha.Rao@example.com "):
        log_in(world, typed, 200)
    sign_up(world, "citizen", "ASHA.rao@example.com", expect=409)


def test_older_accounts_with_capital_letters_can_log_in(world):
    old = world.user("citizen")
    world.set_user(old, email="Ravi@Example.com", password_hash=hash_password(PASSWORD))
    for typed in ("Ravi@Example.com", "ravi@example.com"):
        log_in(world, typed, 200)
    sign_up(world, "citizen", "ravi@example.com", expect=409)


def test_two_old_accounts_that_differ_by_case_stay_separate(world):
    upper, lower = world.user("citizen", "one"), world.user("citizen", "two")
    world.set_user(upper, email="Sam@example.com", password_hash=hash_password(PASSWORD))
    world.set_user(lower, email="sam@example.com", password_hash=hash_password("AnotherPass123"))
    token = log_in(world, "Sam@example.com", 200).json()["access_token"]
    me = world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["id"] == upper.id
    log_in(world, "sam@example.com", 401)


def test_user_search_never_shows_emails(world):
    home = world.institute("Home")
    student = world.user("student", "asha", home)
    world.user("faculty", "ashok", home)
    pending = world.user("faculty", "ashwin", home)
    world.set_user(pending, is_approved=False)
    found = student("GET", "/users/search", 200, params={"q": "ash"})
    assert [(p["name"], p["institute"]) for p in found.json()] == [("asha", "Home"), ("ashok", "Home")]
    assert "@" not in found.text and "email" not in found.json()[0]
    # A full address still finds its owner; part of one, or a wildcard, does not.
    exact = student("GET", "/users/search", 200, params={"q": "Ashok@Example.com"})
    assert [p["name"] for p in exact.json()] == ["ashok"] and "@" not in exact.text
    for guess in ("ashok@", "example.com", "%%", "__"):
        assert student("GET", "/users/search", 200, params={"q": guess}).json() == []


def test_team_invite_needs_the_whole_email(world, decider):
    lead = world.user("student", "lead", world.institute())
    mate = world.user("student", "mate")
    pid = world.post(world.user("citizen"))
    team = lead("POST", "/teams", 201, json={"problem_id": pid, "name": "T"}).json()["id"]
    lead("POST", f"/teams/{team}/members", 404, json={"email": "m%"})
    lead("POST", f"/teams/{team}/members", 201, json={"email": "MATE@example.com"})
    assert mate("GET", f"/teams/{team}", 200).json()["id"] == team


# --- Requests that used to fail with a server error --------------------------

def test_comments_can_be_listed(world, decider):
    citizen = world.user("citizen")
    pid = world.post(citizen)
    citizen("POST", "/engagement/comments", 201, json={"entity_type": "problem", "entity_id": pid, "content": "Hi"})
    rows = citizen("GET", "/engagement/comments", 200, params={"entity_type": "problem", "entity_id": pid}).json()
    assert [(c["name"], c["content"]) for c in rows] == [("citizen", "Hi")]


def test_university_members_can_be_listed(world):
    home = world.institute()
    head = world.user("university_admin", "head", home)
    student = world.user("student", "student", home)
    rows = {m["name"]: m for m in head("GET", f"/universities/{home}/members", 200).json()}
    assert rows["student"]["email"] == "student@example.com"
    assert (rows["student"]["role"], rows["head"]["member_role"]) == ("student", "admin")
    student("GET", f"/universities/{home}/members", 403)


@pytest.mark.parametrize("priority", ["low", None])
def test_first_classification_feedback_is_counted(world, decider, priority):
    citizen = world.user("citizen")
    pid = world.post(citizen)
    world.set(pid, ai_category="Education", ai_priority=priority and priority.upper())
    category = {"corrected_category_id": "education", "corrected_category_name": "Education"}
    body = {"problem_id": pid, "corrected_priority": priority, **category}
    first = citizen("POST", "/classification/feedback", 201, json=body).json()
    assert first["is_correction"] is False
    citizen("POST", "/classification/feedback", 201, json={**body, "corrected_priority": "high"})
    metric = world.user("admin")("GET", "/classification/metrics", 200).json()[0]
    assert metric["total_predictions"] == 2
    assert metric["correct_predictions"] + metric["user_corrections"] == 2


# --- Production --------------------------------------------------------------

@pytest.mark.parametrize("variables, starts", [
    ({"ENVIRONMENT": "production", "DEV_BYPASS_AUTH": "true"}, False),
    ({"VERCEL_ENV": "production", "DEV_BYPASS_AUTH": "true"}, False),
    ({"RENDER": "true", "DEV_BYPASS_AUTH": "true"}, False),
    ({"ENVIRONMENT": "production", "DEV_BYPASS_AUTH": "false"}, True),
    ({"ENVIRONMENT": "development", "DEV_BYPASS_AUTH": "true"}, True),
])
def test_app_refuses_to_start_in_production_with_the_login_bypass(variables, starts):
    result = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=Path(__file__).resolve().parents[2],
        env={**os.environ, **variables},
        capture_output=True,
        text=True,
    )
    assert (result.returncode == 0) is starts, result.stderr
    if not starts:
        assert "DEV_BYPASS_AUTH must be false in production" in result.stderr
