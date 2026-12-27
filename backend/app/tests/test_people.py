"""Sign-up, team member search, and lists that used to crash."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

from app.core.security import hash_password
from app.models.user import User

PASSWORD = "TestPass12345"


def sign_up(world, role, email, expect=201, **extra):
    body = {"name": "Someone", "email": email, "password": PASSWORD, "role": role, **extra}
    return world.guest()("POST", "/auth/register", expect, json=body).json()


def log_in(world, email, expect):
    return world.guest()("POST", "/auth/login", expect, data={"username": email, "password": PASSWORD})


# --- Sign-up -----------------------------------------------------------------

@pytest.mark.parametrize("role", ["citizen", "student", "faculty", "university_admin", "industry", "government"])
def test_every_sign_up_can_log_in_straight_away(world, role):
    extra = {"university_id": world.institute()} if role == "faculty" else {}
    assert "is_approved" not in sign_up(world, role, "new@example.com", **extra)
    token = log_in(world, "new@example.com", 200).json()["access_token"]
    me = world.client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me.json()["role"] == role


def test_admin_accounts_are_gone(world):
    sign_up(world, "admin", "root@example.com", expect=403)
    old = world.user("admin", "old")  # created before the role was removed
    world.set_user(old, password_hash=hash_password(PASSWORD))
    log_in(world, "old@example.com", 403)
    old("GET", "/auth/me", 401)
    old("GET", "/problems", 401)
    world.user("government")("GET", "/admin/users", 404)


def test_faculty_have_to_name_a_real_institute(world):
    sign_up(world, "faculty", "prof@example.com", expect=422)
    sign_up(world, "faculty", "prof@example.com", expect=404, university_id="uni_missing")
    assert world.db.query(User).count() == 0


def test_faculty_cannot_link_themselves_into_another_institute(world):
    home, away = world.institute("Home"), world.institute("Away")
    settled, new = world.user("faculty", "settled", home), world.user("faculty", "new")
    settled("POST", f"/universities/{away}/self-link", 403, json={})
    # Older accounts without an institute may choose one.
    new("POST", f"/universities/{away}/self-link", 200, json={})
    new("GET", "/auth/me", 200)
    student = world.user("student", "student", home)
    student("POST", f"/universities/{away}/self-link", 200, json={})
    student("GET", "/auth/me", 200)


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
    metric = world.user("government")("GET", "/classification/metrics", 200).json()[0]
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
