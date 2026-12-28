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
