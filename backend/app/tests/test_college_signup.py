"""College heads, faculty and students: who can create whom, and how a fake college is kept out."""
import pytest

from app.core.config import settings
from app.models.org import University
from app.models.user import User
from app.services import institution_verify as iv

PW = "TestPass12345"


@pytest.fixture(autouse=True)
def mail_ok(monkeypatch):
    monkeypatch.setattr(iv, "domain_can_receive_mail", lambda d: True)


def college(world, name="RMK College of Engineering and Technology", domains=("rmkcet.ac.in",), **kw):
    u = University(name=name, state="Tamil Nadu", district="Tiruvallur", source="dce", domains=list(domains) or None, **kw)
    world.db.add(u)
    world.db.commit()
    return u.id


def head_signup(world, uni_id, email, expect=201):
    body = {"name": "Dr Head", "email": email, "password": PW, "role": "university_admin", "institution_id": uni_id}
    return world.guest()("POST", "/auth/register", expect, json=body)


def verify_mail(world, email):
    g = world.guest()
    code = g("POST", "/auth/request-otp", 200, json={"email": email, "purpose": "register"}).json()["dev_code"]
    return g("POST", "/auth/verify-otp", 200, json={"email": email, "code": code, "purpose": "register"}).json()


def otp_login(world, email):
    g = world.guest()
    code = g("POST", "/auth/login/request-code", 200, json={"email": email, "password": PW}).json()["dev_code"]
    token = g("POST", "/auth/login/verify", 200, json={"email": email, "code": code}).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def as_user(world, email):
    from app.tests.helpers import Api
    return Api(world.client, world.db.query(User).filter_by(email=email).one())


def verified_head(world, uni_id=None, email="head@rmkcet.ac.in"):
    uni_id = uni_id or college(world)
    head_signup(world, uni_id, email)
    verify_mail(world, email)
    return uni_id, as_user(world, email)


# --- the college head ----------------------------------------------------------

def test_head_signup_with_the_colleges_own_domain_is_verified_after_the_code(world):
    uni_id = college(world)
    head_signup(world, uni_id, "head@rmkcet.ac.in")
    # Password-only sign in is refused until the mailbox has been proved.
    world.guest()("POST", "/auth/login", 403, data={"username": "head@rmkcet.ac.in", "password": PW})
    out = verify_mail(world, "head@rmkcet.ac.in")
    assert out["college"]["status"] == "verified"
    uni = world.db.query(University).get(uni_id)
    world.db.refresh(uni)
    assert uni.verified and uni.head_user_id
    world.guest()("POST", "/auth/login", 200, data={"username": "head@rmkcet.ac.in", "password": PW})


@pytest.mark.parametrize("email", ["head@gmail.com", "head@yahoo.in", "head@othercollege.ac.in", "head@rmkcet.com"])
def test_head_cannot_use_a_personal_or_other_domain(world, email):
    head_signup(world, college(world), email, expect=422)
    assert world.db.query(User).count() == 0


def test_head_must_pick_a_real_registry_college(world):
    head_signup(world, "uni_missing", "head@rmkcet.ac.in", expect=422)
    fake = University(name="RMK CET", source="suggested")
    world.db.add(fake)
    world.db.commit()
    head_signup(world, fake.id, "head@rmkcet.ac.in", expect=422)


def test_a_college_has_one_head(world):
    uni_id, _ = verified_head(world)
    head_signup(world, uni_id, "second@rmkcet.ac.in", expect=409)


def test_unknown_domain_college_goes_to_review_and_cannot_add_faculty_until_approved(world, monkeypatch):
    uni_id = college(world, "Kongu Engineering College", domains=())
    head_signup(world, uni_id, "head@gmail.com", expect=422)
    head_signup(world, uni_id, "head@kongu.edu", expect=201)
    assert verify_mail(world, "head@kongu.edu")["college"]["status"] == "pending_review"
    head = as_user(world, "head@kongu.edu")
    head("POST", f"/universities/{uni_id}/faculty", 403, json={"name": "F", "email": "f@kongu.edu", "department": "CSE"})
    reviewer = world.user("government", "reviewer")
    monkeypatch.setattr(settings, "PLATFORM_REVIEWER_EMAILS", "reviewer@example.com")
    assert [c["id"] for c in reviewer("GET", "/universities/review/pending", 200).json()] == [uni_id]
    head("GET", "/universities/review/pending", 403)
    reviewer("POST", f"/universities/{uni_id}/review", 200, json={"approve": True})
    head("POST", f"/universities/{uni_id}/faculty", 201, json={"name": "F", "email": "f@kongu.edu", "department": "CSE"})


def test_unknown_domain_that_does_not_look_like_the_college_is_refused(world):
    uni_id = college(world, "Kongu Engineering College", domains=())
    head_signup(world, uni_id, "head@zzzcorp.ac.in", expect=422)
    head_signup(world, uni_id, "head@kongu.com", expect=422)  # not an education domain


def test_domain_check_unit():
    assert iv.name_resembles_domain("RMK College of Engineering and Technology", "rmkcet.ac.in")
    assert iv.name_resembles_domain("PSG College of Technology", "psgtech.edu")
    assert iv.name_resembles_domain("Velammal Engineering College", "velammal.edu.in")
    assert not iv.name_resembles_domain("Madurai Kamaraj University", "annauniv.edu")
    assert iv.domain_of("A@B.Com ") == "b.com"


def test_check_email_endpoint_for_the_form(world):
    uni_id = college(world)
    ok = world.guest()("POST", "/universities/registry/check-email", 200, json={"institution_id": uni_id, "email": "x@rmkcet.ac.in"}).json()
    bad = world.guest()("POST", "/universities/registry/check-email", 200, json={"institution_id": uni_id, "email": "x@gmail.com"}).json()
    assert ok["level"] == "verified" and bad["level"] == "rejected"


def test_registry_search_hides_student_typed_names(world):
    college(world)
    junk = University(name="RMK CET junk", source="suggested", state="Tamil Nadu")
    world.db.add(junk)
    world.db.commit()
    names = [c["name"] for c in world.guest()("GET", "/universities/registry", 200, params={"q": "rmk"}).json()]
    assert names == ["RMK College of Engineering and Technology"]


# --- faculty and students ------------------------------------------------------

def test_head_creates_faculty_on_the_college_domain_who_prove_the_mailbox_on_first_login(world):
    uni_id, head = verified_head(world)
    body = {"name": "Prof Asha", "department": "CSE"}
    head("POST", f"/universities/{uni_id}/faculty", 422, json={**body, "email": "asha@gmail.com"})
    head("POST", f"/universities/{uni_id}/faculty", 422, json={**body, "email": "asha@other.ac.in"})
    created = head("POST", f"/universities/{uni_id}/faculty", 201, json={**body, "email": "asha@rmkcet.ac.in"}).json()
    head("POST", f"/universities/{uni_id}/faculty", 409, json={**body, "email": "asha@rmkcet.ac.in"})
    global PW
    old, PW = PW, created["password"]
    try:
        world.guest()("POST", "/auth/login", 403, data={"username": "asha@rmkcet.ac.in", "password": PW})
        headers = otp_login(world, "asha@rmkcet.ac.in")
    finally:
        PW = old
    me = world.client.get("/api/v1/auth/me", headers=headers).json()
    assert me["role"] == "faculty" and me["is_email_verified"]
    assert [f["email"] for f in head("GET", f"/universities/{uni_id}/faculty", 200).json()] == ["asha@rmkcet.ac.in"]


def test_only_the_head_can_create_faculty(world):
    uni_id, _ = verified_head(world)
    faculty = world.user("faculty", "prof", uni_id)
    student = world.user("student", "stu", uni_id)
    citizen = world.user("citizen", "cit")
    for who in (faculty, student, citizen):
        who("POST", f"/universities/{uni_id}/faculty", 403, json={"name": "X", "email": "x@rmkcet.ac.in", "department": "CSE"})


def test_faculty_create_students_and_see_only_their_own(world):
    uni_id, head = verified_head(world)
    f1 = world.user("faculty", "f1", uni_id)
    f2 = world.user("faculty", "f2", uni_id)
    s = {"department": "CSE", "roll_number": "21CS001"}
    made = f1("POST", f"/universities/{uni_id}/students", 201, json={"name": "Arun", "email": "arun@example.com", **s}).json()
    f2("POST", f"/universities/{uni_id}/students", 201, json={"name": "Divya", "email": "divya@example.com", "department": "IT", "roll_number": "21IT009"})
    f1("POST", f"/universities/{uni_id}/students", 409, json={"name": "Arun", "email": "arun@example.com", **s})
    assert [x["name"] for x in f1("GET", f"/universities/{uni_id}/students", 200).json()] == ["Arun"]
    assert [x["name"] for x in f2("GET", f"/universities/{uni_id}/students", 200).json()] == ["Divya"]
    assert {x["name"] for x in head("GET", f"/universities/{uni_id}/students", 200).json()} == {"Arun", "Divya"}
    # the student can sign in with the one-time password and cannot create anyone
    r = world.guest()("POST", "/auth/login", 200, data={"username": "arun@example.com", "password": made["password"]})
    world.user("student", "stu", uni_id)("POST", f"/universities/{uni_id}/students", 403, json={"name": "Z", "email": "z@example.com", **s})


def test_faculty_of_another_college_cannot_add_students_here(world):
    uni_id, _ = verified_head(world)
    other = college(world, "Other College", domains=("other.ac.in",))
    outsider = world.user("faculty", "out", other)
    outsider("POST", f"/universities/{uni_id}/students", 403, json={"name": "A", "email": "a@example.com", "department": "X", "roll_number": "1"})
    outsider("GET", f"/universities/{uni_id}/students", 403)


def test_students_cannot_be_added_before_the_college_is_verified(world):
    uni = college(world, "Kongu Engineering College", domains=())
    head_signup(world, uni, "head@kongu.edu")
    verify_mail(world, "head@kongu.edu")
    f = world.user("faculty", "prof", uni)
    f("POST", f"/universities/{uni}/students", 403, json={"name": "A", "email": "a@example.com", "department": "X", "roll_number": "1"})


def test_removed_faculty_lose_access(world):
    uni_id, head = verified_head(world)
    made = head("POST", f"/universities/{uni_id}/faculty", 201, json={"name": "P", "email": "p@rmkcet.ac.in", "department": "CSE"}).json()
    head("DELETE", f"/universities/{uni_id}/faculty/{made['user_id']}", 204)
    world.guest()("POST", "/auth/login/request-code", 401, json={"email": "p@rmkcet.ac.in", "password": made["password"]})
    assert head("GET", f"/universities/{uni_id}/faculty", 200).json() == []


def test_old_side_doors_are_closed(world):
    uni = world.institute()
    uadmin = world.user("university_admin", "ua", uni)
    uadmin("POST", "/universities", 403, json={"name": "My Fake College"})
    world.guest()("POST", "/universities/suggest", 403, json={"name": "My Fake College"})
    world.user("student", "stu")("POST", f"/universities/{uni}/self-link", 403, json={})
