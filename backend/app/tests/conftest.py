"""Test isolation: a throwaway SQLite file and no external services.

Set before any test module imports the app. DATABASE_URL is overwritten, not
defaulted, because the fixtures drop every table: a real URL left in the shell
must never reach them.
"""
import os
import tempfile

_db_path = os.path.join(tempfile.gettempdir(), f"socio_test_{os.getpid()}.db")

os.environ.update({
    "DATABASE_URL": f"sqlite:///{_db_path}",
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


def pytest_sessionfinish(session, exitstatus):
    try:
        os.remove(_db_path)
    except OSError:
        pass
