"""Test isolation: a throwaway SQLite file and no external services.

Set before any test module imports the app. DATABASE_URL is overwritten, not
defaulted, because the fixtures drop every table: a real URL left in the shell
must never reach them. To test on Postgres, set TEST_DATABASE_URL to a local
throwaway database, for example:
    postgresql+psycopg://postgres:test@127.0.0.1:55439/apptest?sslmode=disable
That database needs the pgvector extension: CREATE EXTENSION vector;
"""
import os
import tempfile
from urllib.parse import urlsplit

_db_path = os.path.join(tempfile.gettempdir(), f"socio_test_{os.getpid()}.db")

_test_url = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_db_path}"
if urlsplit(_test_url).hostname not in (None, "localhost", "127.0.0.1"):
    raise RuntimeError("TEST_DATABASE_URL must be local: the tests drop every table.")

from app.core.config import Settings, settings  # noqa: E402

# Drop the developer's own settings: some editors copy .env into the terminal.
for _key in Settings.model_fields:
    os.environ.pop(_key, None)

os.environ.update({
    "DATABASE_URL": _test_url,
    "JWT_SECRET": "test-secret-please-change-1234567890",
    "ENVIRONMENT": "development",
    "DEV_BYPASS_AUTH": "false",
    "STORAGE_BACKEND": "local",
    "LORA_PROVIDER": "off",
    "EMAIL_VERIFICATION_REQUIRED": "false",
})
for _key in (
    "OPENROUTER_API_KEY", "CLOUDFLARE_ACCOUNT_ID", "CLOUDFLARE_AI_API_KEY", "MODAL_ENDPOINT",
    "RESEND_API_KEY", "GMAIL_CLIENT_ID", "GMAIL_CLIENT_SECRET", "GMAIL_REFRESH_TOKEN",
    "GMAIL_SENDER", "EMAIL_USER", "EMAIL_PASS",
):
    os.environ[_key] = ""
# Read the settings again from the lines above only, without any .env file.
settings.__init__(_env_file=None)


def pytest_sessionfinish(session, exitstatus):
    try:
        os.remove(_db_path)
    except OSError:
        pass


import pytest  # noqa: E402  (after the environment is set)


@pytest.fixture(autouse=True)
def _fresh_rate_limits():
    from app.core import rate_limit

    rate_limit.reset()
    from app.api.v1 import insights

    insights.reset_cache()
    yield


@pytest.fixture(autouse=True)
def _temporary_uploads(tmp_path, monkeypatch):
    from app.services import storage_service
    monkeypatch.setattr(storage_service, "UPLOAD_DIR", str(tmp_path))


@pytest.fixture(autouse=True)
def later(monkeypatch):
    """Collects delayed calls as (seconds, run) instead of really waiting."""
    from app.services import pipeline
    calls = []
    monkeypatch.setattr(
        pipeline, "_call_later", lambda seconds, function, *args: calls.append((seconds, lambda: function(*args)))
    )
    return calls


@pytest.fixture()
def world():
    """A fresh database with an API client. See helpers.World."""
    from fastapi.testclient import TestClient

    from app.core.database import Base, get_db
    from app.main import app
    from app.tests.helpers import Session, World, engine

    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)

    def override():
        session = Session()
        try:
            yield session
        finally:
            session.close()

    previous = app.dependency_overrides.get(get_db)
    app.dependency_overrides[get_db] = override
    db = Session()
    # No `with`: skipping the lifespan leaves out the Neon/pgvector startup step.
    yield World(TestClient(app), db)
    db.close()
    if previous:
        app.dependency_overrides[get_db] = previous
    else:
        app.dependency_overrides.pop(get_db, None)
    Base.metadata.drop_all(engine)


@pytest.fixture()
def decider(monkeypatch):
    """Fake OpenRouter Decisions API. Set `reply` to change the next answers."""
    import httpx

    from app.services import route_classifier

    class Decider:
        def __init__(self):
            self.requests = []
            self.choose("innovation", 0.95)

        def choose(self, choice, confidence):
            self.reply = lambda: httpx.Response(200, json={
                "model": settings.ROUTE_MODEL,
                "answers": {"route": {
                    "type": "choice",
                    "choice": choice,
                    "confidence": confidence,
                    "probabilities": {choice: confidence},
                }},
                "usage": {"input_tokens": 1, "output_tokens": 0},
            })

        def respond(self, status, body):
            self.reply = lambda: httpx.Response(status, json=body)

        def fail(self, error):
            def reply():
                raise error
            self.reply = reply

        def post(self, url, headers=None, json=None, timeout=None):
            self.requests.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
            response = self.reply()
            response.request = httpx.Request("POST", url)
            return response

    fake = Decider()
    monkeypatch.setattr(settings, "OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(route_classifier.httpx, "post", fake.post)
    return fake


@pytest.fixture(autouse=True)
def _no_address_lookups(monkeypatch):
    """Routing looks a pinless address up on OpenStreetMap when nothing matches; never over the network in tests."""
    from app.services import geocoding_service

    monkeypatch.setattr(geocoding_service, "geocode", lambda *a, **k: None)
