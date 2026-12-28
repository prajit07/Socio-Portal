"""WhatsApp bot endpoints: signed requests only, one citizen account per number."""
import hashlib
import hmac
import json
import time

import pytest

from app.core.config import settings
from app.models.evidence import Evidence
from app.models.problem import Problem
from app.models.user import User

SECRET = "test-whatsapp-bot-secret-0123456789abcdef"
PHONE = "919876543210"
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 100
REPORT = {
    "phone": PHONE,
    "name": "Ravi",
    "title": "Overflowing drain near school",
    "description": "Sewage water flows onto the road every morning near the government school gate.",
    "latitude": 13.08,
    "longitude": 80.27,
}


@pytest.fixture(autouse=True)
def bot_secret(monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_BOT_SECRET", SECRET)


def signed(world, method, path, body=b"", secret=SECRET, timestamp=None, **kwargs):
    timestamp = str(timestamp or int(time.time()))
    target = "/api/v1" + path
    mac = hmac.new(secret.encode(), f"{timestamp}.{method}.{target}.".encode() + body, hashlib.sha256)
    headers = {"X-Bot-Timestamp": timestamp, "X-Bot-Signature": "sha256=" + mac.hexdigest()}
    return world.client.request(method, target, content=body, headers={**headers, **kwargs.pop("headers", {})}, **kwargs)


def report(world, **changes):
    return signed(world, "POST", "/whatsapp/problems", json.dumps({**REPORT, **changes}).encode(),
                  headers={"Content-Type": "application/json"})


def test_report_creates_problem_for_new_citizen(world):
    r = report(world)
    assert r.status_code == 201, r.text
    problem = world.db.get(Problem, r.json()["id"])
    user = world.db.get(User, problem.submitter_id)
    assert user.role.value == "citizen"
    assert user.phone == "+" + PHONE
    assert user.name == "Ravi"
    assert problem.source == "citizen"
    assert (problem.latitude, problem.longitude) == (13.08, 80.27)


def test_same_number_reuses_account(world):
    first = report(world).json()["id"]
    second = report(world, title="Second issue here").json()["id"]
    a, b = world.db.get(Problem, first), world.db.get(Problem, second)
    assert a.submitter_id == b.submitter_id


def test_not_linked_to_existing_account_with_same_phone(world):
    other = world.user("citizen", name="someone")
    world.set_user(other, phone="+" + PHONE)
    problem = world.db.get(Problem, report(world).json()["id"])
    assert problem.submitter_id != other.id


@pytest.mark.parametrize("change", [
    {"secret": "wrong-secret-wrong-secret-wrong-secret"},
    {"timestamp": int(time.time()) - 3600},
])
def test_bad_or_old_signature_refused(world, change):
    body = json.dumps(REPORT).encode()
    r = signed(world, "POST", "/whatsapp/problems", body, headers={"Content-Type": "application/json"}, **change)
    assert r.status_code == 401
    assert world.db.query(Problem).count() == 0


def test_unsigned_refused(world):
    r = world.client.post("/api/v1/whatsapp/problems", json=REPORT)
    assert r.status_code == 401


def test_off_without_secret(world, monkeypatch):
    monkeypatch.setattr(settings, "WHATSAPP_BOT_SECRET", "")
    assert report(world).status_code == 404


def test_invalid_report_rejected(world):
    assert report(world, description="short").status_code == 422
    assert report(world, phone="12").status_code == 422


def test_photo_attached_and_limited(world):
    pid = report(world).json()["id"]
    path = f"/whatsapp/problems/{pid}/photos?phone={PHONE}"
    for n in (1, 2, 3):
        r = signed(world, "POST", path, JPEG, headers={"Content-Type": "image/jpeg"})
        assert r.status_code == 201, r.text
        assert r.json() == {"photos": n}
    assert signed(world, "POST", path, JPEG).status_code == 409
    world.db.expire_all()
    assert len(world.db.get(Problem, pid).evidence_urls) == 3
    assert world.db.query(Evidence).filter(Evidence.problem_id == pid).count() == 3


def test_photo_must_be_image(world):
    pid = report(world).json()["id"]
    r = signed(world, "POST", f"/whatsapp/problems/{pid}/photos?phone={PHONE}", b"<script>alert(1)</script>")
    assert r.status_code == 415


def test_photo_only_for_own_problem(world):
    pid = report(world).json()["id"]
    report(world, phone="919999999999")
    r = signed(world, "POST", f"/whatsapp/problems/{pid}/photos?phone=919999999999", JPEG)
    assert r.status_code == 404


def test_signature_covers_query(world):
    """Changing the phone in the URL after signing must fail."""
    pid = report(world).json()["id"]
    timestamp = str(int(time.time()))
    target = f"/api/v1/whatsapp/problems/{pid}/photos?phone={PHONE}"
    mac = hmac.new(SECRET.encode(), f"{timestamp}.POST.{target}.".encode() + JPEG, hashlib.sha256).hexdigest()
    r = world.client.post(
        target.replace(PHONE, "919999999999"), content=JPEG,
        headers={"X-Bot-Timestamp": timestamp, "X-Bot-Signature": "sha256=" + mac},
    )
    assert r.status_code == 401


def test_list_own_problems(world):
    report(world)
    report(world, phone="919999999999", title="Someone else")
    rows = signed(world, "GET", f"/whatsapp/problems?phone={PHONE}").json()
    assert [p["title"] for p in rows] == [REPORT["title"]]
    assert signed(world, "GET", "/whatsapp/problems?phone=911111111111").json() == []


# ---------- status changes pushed to the bot ----------

@pytest.fixture()
def pushed(monkeypatch):
    """Payloads the backend would push to the bot, sent at once instead of on a thread."""
    from app.services import whatsapp_notify

    sent = []

    class NowThread:
        def __init__(self, target, args, daemon):
            self.run = lambda: target(*args)

        def start(self):
            self.run()

    monkeypatch.setattr(whatsapp_notify.threading, "Thread", NowThread)
    monkeypatch.setattr(whatsapp_notify, "push", lambda payload: sent.append(payload) or True)
    return sent


def _whatsapp_problem(world, pushed):
    problem_id = report(world).json()["id"]
    world.db.expire_all()
    pushed.clear()  # whatever the analysis did on creation
    return world.db.get(Problem, problem_id)


def test_status_change_pushed_to_reporter(world, pushed):
    from app.models.enums import ProblemStatusEnum

    problem = _whatsapp_problem(world, pushed)
    problem.status = ProblemStatusEnum.IN_REVIEW
    world.db.commit()
    assert pushed == [{"phone": PHONE, "problem_id": problem.id, "title": problem.title, "status": "in_review"}]


def test_other_changes_not_pushed(world, pushed):
    problem = _whatsapp_problem(world, pushed)
    problem.title = "A new title for the drain"
    world.db.commit()
    assert pushed == []


def test_website_accounts_not_pushed(world, pushed):
    from app.models.enums import ProblemStatusEnum

    problem = _whatsapp_problem(world, pushed)
    world.db.get(User, problem.submitter_id).email = "ravi@example.com"
    world.db.commit()
    problem.status = ProblemStatusEnum.IN_REVIEW
    world.db.commit()
    assert pushed == []


def test_rolled_back_change_not_pushed(world, pushed):
    from app.models.enums import ProblemStatusEnum

    problem = _whatsapp_problem(world, pushed)
    problem.status = ProblemStatusEnum.CLOSED
    world.db.flush()
    world.db.rollback()
    world.db.commit()
    assert pushed == []


def test_no_push_without_secret(world, pushed, monkeypatch):
    from app.models.enums import ProblemStatusEnum

    problem = _whatsapp_problem(world, pushed)
    monkeypatch.setattr(settings, "WHATSAPP_BOT_SECRET", "")
    problem.status = ProblemStatusEnum.IN_REVIEW
    world.db.commit()
    assert pushed == []


def test_push_is_signed(monkeypatch):
    import httpx

    from app.services import whatsapp_notify

    seen = {}

    def fake_post(url, content, headers, timeout):
        seen.update(url=url, body=content, headers=headers)
        return httpx.Response(200)

    monkeypatch.setattr(whatsapp_notify.httpx, "post", fake_post)
    payload = {"phone": PHONE, "problem_id": "prob_x", "title": "Drain", "status": "open"}
    assert whatsapp_notify.push(payload)
    assert seen["url"] == settings.WHATSAPP_BOT_URL.rstrip("/") + "/notify"
    assert json.loads(seen["body"]) == payload
    ts = seen["headers"]["X-Bot-Timestamp"]
    mac = hmac.new(SECRET.encode(), f"{ts}.POST./notify.".encode() + seen["body"], hashlib.sha256).hexdigest()
    assert seen["headers"]["X-Bot-Signature"] == "sha256=" + mac


def test_analysis_opening_report_is_pushed(world, pushed):
    problem_id = report(world).json()["id"]
    world.db.expire_all()
    status = world.db.get(Problem, problem_id).status.value
    assert status != "pending_validation"  # the analysis ran and opened it
    assert pushed and pushed[-1]["problem_id"] == problem_id and pushed[-1]["status"] == status


# ---- WhatsApp reports reach the local panchayat office -------------------------------


@pytest.fixture(autouse=True)
def _no_map_lookups(monkeypatch):
    """Reports without a pin look their address up on OpenStreetMap; never over the network in tests."""
    from app.services import geocoding_service

    monkeypatch.setattr(geocoding_service, "geocode", lambda *a, **k: None)


def test_shared_pin_routes_to_the_panchayat_there(world, monkeypatch):
    """The reporter shares a location and types only a landmark: the pin decides the panchayat."""
    from sqlalchemy import select

    from app.models.gov_org import ComplaintAssignment, DepartmentOffice
    from app.services import grievance_routing as gr
    from app.tests.test_panchayat_scope import Local

    seen = []
    monkeypatch.setattr(gr, "reverse_osm", lambda lat, lng, *a, **k: seen.append((lat, lng)) or {
        "display_name": "Aravayal, Devakottai, Sivaganga, Tamil Nadu",
        "address": {"village": "Aravayal", "county": "Devakottai", "state_district": "Sivaganga", "state": "Tamil Nadu"}})
    local = Local(world)
    local._off(local.rural, "block", "DVK", "DEVAKOTTAI", local.o["Sivaganga"], local.d["Sivaganga"])
    local._off(local.rural, "village", "ARV", "ARAVAYAL", local.o["DVK"], local.d["Sivaganga"])
    world.db.commit()
    r = report(world, title="Broken street light", latitude=9.981, longitude=78.812,
               description="The street light near the bus stop has not worked for two weeks.", address="Near the bus stop")
    assert r.status_code == 201, r.text
    world.db.expire_all()
    problem = world.db.get(Problem, r.json()["id"])
    assert (problem.latitude, problem.longitude) == (9.981, 78.812)  # the map points at the shared spot
    problem.ai_category = "water_sanitation"
    gr.route_problem(world.db, problem, force=True)
    world.db.commit()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem.id)).scalar_one()
    assert (9.981, 78.812) in seen
    assert a.office_id, (a.status, a.evidence)
    assert world.db.get(DepartmentOffice, a.office_id).code == "ARV"


def test_whatsapp_report_from_aravayal_goes_to_its_panchayat(world, monkeypatch):
    from sqlalchemy import select

    from app.models.gov_org import ComplaintAssignment, DepartmentOffice
    from app.services import grievance_routing as gr
    from app.tests.test_panchayat_scope import Local

    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: None)  # no network in tests
    local = Local(world)
    local._off(local.rural, "block", "DVK", "DEVAKOTTAI", local.o["Sivaganga"], local.d["Sivaganga"])
    local._off(local.rural, "village", "ARV", "ARAVAYAL", local.o["DVK"], local.d["Sivaganga"])
    world.db.commit()
    president = local.officer("ARV", "aravayal_president")
    other_village = local.officer("V2", "arasur_president")

    r = report(world, title="No drinking water for a week", latitude=None, longitude=None,
               description="The hand pump and the overhead tank have not supplied water for a week.",
               address="Aravayal, Devakottai, Sivaganga, Near the temple")
    assert r.status_code == 201, r.text
    world.db.expire_all()
    problem = world.db.get(Problem, r.json()["id"])
    problem.ai_category = "water_sanitation"  # the AI's answer is not what this test is about
    gr.route_problem(world.db, problem, force=True)
    world.db.commit()

    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == problem.id)).scalar_one()
    assert world.db.get(DepartmentOffice, a.office_id).code == "ARV"
    assert problem.id in {i["id"] for i in president("GET", "/officer/grievances", 200).json()["items"]}
    assert problem.id not in {i["id"] for i in other_village("GET", "/officer/grievances", 200).json()["items"]}


def test_places_walk_district_block_village(world):
    from app.tests.test_panchayat_scope import Local

    local = Local(world)
    get = lambda q="": signed(world, "GET", "/whatsapp/places" + q).json()
    assert {d["title"] for d in get()["districts"]} == {"Sivaganga", "Tiruvallur"}
    siva = local.d["Sivaganga"].id
    blocks = get(f"?district={siva}")["blocks"]
    assert {b["title"] for b in blocks} == {"Kallakurichi Block", "Other Block"}
    assert get(f"?district={local.d['Tiruvallur'].id}")["towns"] == [{"id": local.o["TP1"].id, "title": "Minjur"}]
    b1 = next(b["id"] for b in blocks if b["title"] == "Kallakurichi Block")
    assert get(f"?block={b1}")["villages"] == [{"id": local.o["V1"].id, "title": "Kudiyanallur"}]


def test_places_need_signature(world):
    assert world.client.get("/api/v1/whatsapp/places").status_code == 401


# ---- field staff on WhatsApp, and the reporter's "was it fixed?" ---------------------

STAFF = "919123400000"


@pytest.fixture()
def job(world, pushed, monkeypatch):
    """A WhatsApp report assigned to the Kudiyanallur (V1) panchayat, its president, and a sweeper with a phone."""
    from app.models.gov_org import ComplaintAssignment, OfficeEmployee, Officer
    from app.services import grievance_routing as gr
    from app.tests.test_panchayat_scope import Local

    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: None)
    local = Local(world)
    president = local.officer("V1", "pres1")
    officer = world.db.query(Officer).filter(Officer.user_id == president.id).one()
    problem_id = report(world, latitude=None, longitude=None, address="Kudiyanallur").json()["id"]
    world.db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem_id).delete()
    world.db.add(ComplaintAssignment(problem_id=problem_id, department_id=local.rural.id, office_id=local.o["V1"].id,
                                     officer_id=officer.id, district_id=local.d["Sivaganga"].id, status="ASSIGNED"))
    sweeper = OfficeEmployee(office_id=local.o["V1"].id, department_id=local.rural.id, name="Murugan",
                             employee_type="Sweeper", phone="+91 91234 00000")
    world.db.add(sweeper)
    world.db.get(Problem, problem_id).ai_category = "health"  # a category with no geo-photo rule (see _roads_job)
    world.db.commit()
    pushed.clear()

    class Job:
        pass

    j = Job()
    j.id, j.president, j.sweeper_id, j.local = problem_id, president, sweeper.id, local
    return j


def _assignment(world, problem_id):
    from app.models.gov_org import ComplaintAssignment

    world.db.expire_all()
    return world.db.query(ComplaintAssignment).filter(ComplaintAssignment.problem_id == problem_id).one()


def _events(world, problem_id):
    from app.models.gov_org import ComplaintAssignmentHistory

    world.db.expire_all()
    return [h.event for h in world.db.query(ComplaintAssignmentHistory)
            .filter(ComplaintAssignmentHistory.problem_id == problem_id).order_by(ComplaintAssignmentHistory.created_at)]


def test_assigning_staff_sends_the_job_to_their_whatsapp(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    [sent] = pushed
    assert sent["kind"] == "job" and sent["phone"] == STAFF and sent["problem_id"] == job.id
    assert sent["office"] == "Kudiyanallur" and sent["staff_name"] == "Murugan" and sent["place"] == "Kudiyanallur"
    assert PHONE not in json.dumps(sent)  # the reporter's number never goes to the staff member


def test_staff_without_phone_gets_nothing(world, pushed, job):
    from app.models.gov_org import OfficeEmployee

    world.db.get(OfficeEmployee, job.sweeper_id).phone = None
    world.db.commit()
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert pushed == []


def test_staff_reports_done_with_photo(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    path = f"/whatsapp/jobs/{job.id}/done?phone="
    assert signed(world, "POST", path + "919999999999", JPEG).status_code == 404  # not their job
    r = signed(world, "POST", path + STAFF, JPEG, headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 200, r.text
    assert r.json() == {"ok": True, "photo": True, "distance_m": None}
    assert "staff_done" in _events(world, job.id)
    assert len(world.db.get(Problem, job.id).evidence_urls) == 1
    assert _assignment(world, job.id).status == "ASSIGNED"  # the officer still decides
    notes = job.president("GET", "/notifications", 200).json()
    assert any("Murugan" in n["message"] for n in notes)


def test_staff_done_without_photo_and_refused_after_resolve(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}").json() == {"ok": True, "photo": False, "distance_m": None}
    job.president("POST", f"/officer/grievances/{job.id}/accept", 200)
    job.president("POST", f"/officer/grievances/{job.id}/resolve", 200, json={"note": "Cleaned"})
    assert signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}").status_code == 409


def test_resolving_asks_the_reporter_and_not_fixed_reopens(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/accept", 200)
    pushed.clear()
    job.president("POST", f"/officer/grievances/{job.id}/resolve", 200, json={"note": "Cleaned"})
    [sent] = [p for p in pushed if p.get("kind") == "resolved"]
    assert sent == {"kind": "resolved", "phone": PHONE, "problem_id": job.id, "title": REPORT["title"], "office": "Kudiyanallur"}

    feedback = f"/whatsapp/problems/{job.id}/feedback?phone={PHONE}&fixed=false"
    assert signed(world, "POST", f"/whatsapp/problems/{job.id}/feedback?phone=919999999999&fixed=false").status_code == 404
    r = signed(world, "POST", feedback)
    assert r.status_code == 200 and r.json() == {"status": "IN_PROGRESS"}
    a = _assignment(world, job.id)
    assert a.status == "IN_PROGRESS" and a.resolved_at is None
    assert _events(world, job.id)[-1] == "reopened"
    assert signed(world, "POST", feedback).status_code == 409  # not resolved any more
    assert any("not fixed" in n["message"] for n in job.president("GET", "/notifications", 200).json())


def test_fixed_is_recorded_and_too_late_refused(world, pushed, job):
    from datetime import datetime, timedelta, timezone

    job.president("POST", f"/officer/grievances/{job.id}/accept", 200)
    job.president("POST", f"/officer/grievances/{job.id}/resolve", 200, json={"note": "Cleaned"})
    r = signed(world, "POST", f"/whatsapp/problems/{job.id}/feedback?phone={PHONE}&fixed=true")
    assert r.status_code == 200 and r.json() == {"status": "RESOLVED"}
    assert _events(world, job.id)[-1] == "citizen_confirmed"
    a = _assignment(world, job.id)
    a.resolved_at = datetime.now(timezone.utc) - timedelta(days=8)
    world.db.commit()
    assert signed(world, "POST", f"/whatsapp/problems/{job.id}/feedback?phone={PHONE}&fixed=false").status_code == 409


# ---- photos are removed a week after the problem is resolved; everything else stays ----


def _resolved_with_photos(world, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert signed(world, "POST", f"/whatsapp/problems/{job.id}/photos?phone={PHONE}", JPEG).status_code == 201
    assert signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}", JPEG).status_code == 200
    job.president("POST", f"/officer/grievances/{job.id}/accept", 200)
    job.president("POST", f"/officer/grievances/{job.id}/resolve", 200, json={"note": "Cleaned"})


def test_photos_removed_a_week_after_resolve_history_kept(world, pushed, job, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app.services import photo_cleanup

    deleted = []
    monkeypatch.setattr(photo_cleanup, "delete_file", lambda url: deleted.append(url) or True)
    _resolved_with_photos(world, job)
    detail = job.president("GET", f"/officer/grievances/{job.id}", 200).json()
    assert sorted(e["from"] for e in detail["evidence"]) == ["reporter", "staff"]
    before = _events(world, job.id)

    assert photo_cleanup.remove_resolved_photos(world.db, datetime.now(timezone.utc) + timedelta(days=6)) == 0
    assert photo_cleanup.remove_resolved_photos(world.db, datetime.now(timezone.utc) + timedelta(days=8)) == 2
    assert len(deleted) == 2
    world.db.expire_all()
    assert world.db.get(Problem, job.id).evidence_urls == []
    assert _events(world, job.id) == before + ["photos_removed"]  # nothing else changed
    assert _assignment(world, job.id).status == "RESOLVED"
    detail = job.president("GET", f"/officer/grievances/{job.id}", 200).json()
    assert len(detail["evidence"]) == 2 and all(e["removed"] and e["file_url"] is None for e in detail["evidence"])
    assert photo_cleanup.remove_resolved_photos(world.db, datetime.now(timezone.utc) + timedelta(days=9)) == 0  # once only


def test_reopened_or_open_problems_keep_photos(world, pushed, job, monkeypatch):
    from datetime import datetime, timedelta, timezone

    from app.services import photo_cleanup

    monkeypatch.setattr(photo_cleanup, "delete_file", lambda url: True)
    _resolved_with_photos(world, job)
    assert signed(world, "POST", f"/whatsapp/problems/{job.id}/feedback?phone={PHONE}&fixed=false").status_code == 200
    assert photo_cleanup.remove_resolved_photos(world.db, datetime.now(timezone.utc) + timedelta(days=30)) == 0


def test_cleanup_endpoint_is_signed(world):
    assert world.client.post("/api/v1/whatsapp/maintenance/photo-cleanup").status_code == 401
    assert signed(world, "POST", "/whatsapp/maintenance/photo-cleanup").json() == {"removed": 0}


def test_delete_file_stays_inside_uploads(tmp_path, monkeypatch):
    from app.services import storage_service

    monkeypatch.setattr(storage_service, "UPLOAD_DIR", str(tmp_path))
    (tmp_path / "a.jpg").write_bytes(b"x")
    outside = tmp_path.parent / "keep.txt"
    outside.write_text("keep")
    assert storage_service.delete_file("/uploads/a.jpg") and not (tmp_path / "a.jpg").exists()
    storage_service.delete_file("/uploads/../keep.txt")
    assert outside.exists()
    assert storage_service.delete_file("https://elsewhere.example.com/x.jpg") is False


# ---- evidence storage in the bot's free file store ----------------------------------


def test_storage_choice(monkeypatch):
    from app.services import storage_service as ss

    monkeypatch.setattr(type(settings), "is_production", property(lambda self: True))
    monkeypatch.setattr(settings, "WHATSAPP_BOT_URL", "https://bot.test")
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    assert ss._use_worker()  # Render's disk does not keep files
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "s3")
    monkeypatch.setattr(settings, "S3_BUCKET", "b")
    monkeypatch.setattr(settings, "S3_ACCESS_KEY", "k")
    monkeypatch.setattr(settings, "S3_SECRET_KEY", "s")
    monkeypatch.setattr(settings, "S3_PUBLIC_BASE_URL", "")
    assert ss._use_worker()  # a bucket without a public address cannot show the photos
    monkeypatch.setattr(settings, "S3_PUBLIC_BASE_URL", "https://cdn.test")
    assert not ss._use_worker()
    monkeypatch.setattr(type(settings), "is_production", property(lambda self: False))
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "local")
    assert not ss._use_worker()  # local development keeps files on disk


def test_worker_store_save_and_delete(monkeypatch):
    from app.services import storage_service as ss

    calls = []

    class Resp:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    def fake_post(url, content, timeout, headers):
        calls.append((url, headers["Content-Type"], content))
        ts = headers["X-Bot-Timestamp"]
        path = url[len("https://bot.test"):]
        want = "sha256=" + hmac.new(SECRET.encode(), f"{ts}.POST.{path}.".encode() + content, hashlib.sha256).hexdigest()
        assert headers["X-Bot-Signature"] == want
        return Resp({"url": "https://bot.test/files/" + "a" * 32 + ".jpg"} if path == "/files" else {"deleted": True})

    import httpx

    monkeypatch.setattr(httpx, "post", fake_post)
    monkeypatch.setattr(settings, "WHATSAPP_BOT_URL", "https://bot.test")
    monkeypatch.setattr(settings, "STORAGE_BACKEND", "worker")
    url = ss.save_file(JPEG, "whatsapp.jpg")
    assert url == "https://bot.test/files/" + "a" * 32 + ".jpg"
    assert calls[0][:2] == ("https://bot.test/files", "image/jpeg") and calls[0][2] == JPEG
    assert ss.delete_file(url)
    assert calls[1][0] == "https://bot.test/files/delete" and json.loads(calls[1][2]) == {"key": "a" * 32 + ".jpg"}


def test_my_reports_show_the_office(world, pushed, job):
    rows = signed(world, "GET", f"/whatsapp/problems?phone={PHONE}").json()
    mine = next(r for r in rows if r["id"] == job.id)
    assert mine["office"] == "Kudiyanallur" and mine["handling"] == "ASSIGNED"
    assert "latitude" in mine and "longitude" in mine


def test_officer_sees_work_done_until_staff_sent_again(world, pushed, job):
    get = lambda: job.president("GET", f"/officer/grievances/{job.id}", 200).json()["work_done_at"]
    listed = lambda: next(i for i in job.president("GET", "/officer/grievances", 200).json()["items"] if i["id"] == job.id)["work_done_at"]
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert get() is None
    signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}")
    assert get() and listed()
    from datetime import timedelta

    from app.models.gov_org import ComplaintAssignmentHistory as H

    for h in world.db.query(H).filter(H.problem_id == job.id, H.event == "staff_done"):
        h.created_at = h.created_at - timedelta(minutes=1)  # the report came in a while ago
    world.db.commit()
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": None})
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert get() is None  # sent again: waiting for a new "work done"


# ---- reports without a location pin still get a map point from the typed address ----


def test_map_point_from_typed_address(monkeypatch):
    from app.services import geocoding_service, map_point

    asked = []

    def fake(q):
        asked.append(q)
        return (9.98, 78.81) if q.startswith("Aravayal, Devakottai") and "temple" not in q else None

    monkeypatch.setattr(geocoding_service, "geocode", fake)
    p = Problem(title="t", description="d", address="Aravayal, Devakottai, Sivaganga, Near the temple")
    assert map_point.place_problem(None, p, pause=0)
    assert (p.latitude, p.longitude) == (9.98, 78.81)
    assert asked[0].startswith("Aravayal, Devakottai, Sivaganga, Near the temple")  # most exact first
    pinned = Problem(title="t", description="d", address="x", latitude=1.0, longitude=2.0)
    assert not map_point.place_problem(None, pinned, pause=0)  # a shared pin is never replaced


def test_map_points_endpoint_is_signed(world, monkeypatch):
    from app.services import map_point

    monkeypatch.setattr(map_point, "locate", lambda address, pause=1.0: None)
    assert world.client.post("/api/v1/whatsapp/maintenance/map-points").status_code == 401
    assert signed(world, "POST", "/whatsapp/maintenance/map-points").json() == {"placed": 0}


# ---- geo-verified "work done" photos (rule C) ----------------------------------------


def _roads_job(world, job, lat=9.98, lng=78.81):
    p = world.db.get(Problem, job.id)
    p.ai_category, p.latitude, p.longitude = "transportation", lat, lng
    world.db.commit()
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})


def test_job_info_says_when_a_geo_photo_is_needed(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert signed(world, "GET", f"/whatsapp/jobs/{job.id}?phone={STAFF}").json()["geo_required"] is False
    _roads_job(world, job)
    info = signed(world, "GET", f"/whatsapp/jobs/{job.id}?phone={STAFF}").json()
    assert info["geo_required"] is True and info["max_meters"] == 1000
    assert signed(world, "GET", f"/whatsapp/jobs/{job.id}?phone=919000000000").status_code == 404


def test_roads_job_needs_photo_and_place(world, pushed, job):
    _roads_job(world, job)
    r = signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}")
    assert r.status_code == 422 and r.json()["detail"]["code"] == "geo_needed"  # no skipping
    r = signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}", JPEG)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "geo_needed"  # photo without a place
    r = signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}&lat=10.10&lng=78.81&geo=location", JPEG)
    assert r.status_code == 422 and r.json()["detail"]["code"] == "too_far" and r.json()["detail"]["distance_m"] > 10000
    assert "staff_done" not in _events(world, job.id)

    r = signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}&lat=9.981&lng=78.811&geo=exif", JPEG)
    assert r.status_code == 200 and 0 < r.json()["distance_m"] < 200
    ev = job.president("GET", f"/officer/grievances/{job.id}", 200).json()["evidence"]
    staff = next(e for e in ev if e["from"] == "staff")
    assert staff["geo"]["source"] == "exif" and staff["geo"]["distance_m"] == r.json()["distance_m"]


def test_other_jobs_keep_the_optional_photo(world, pushed, job):
    job.president("POST", f"/officer/grievances/{job.id}/assign-staff", 200, json={"employee_id": job.sweeper_id})
    assert signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}").status_code == 200  # skip still fine


def test_complaint_without_a_map_point_accepts_any_place(world, pushed, job):
    _roads_job(world, job, lat=None, lng=None)
    r = signed(world, "POST", f"/whatsapp/jobs/{job.id}/done?phone={STAFF}&lat=13.0&lng=80.2&geo=location", JPEG)
    assert r.status_code == 200 and r.json()["distance_m"] is None
