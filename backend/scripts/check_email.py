"""Check which way sign-in codes are sent, and optionally send one real test code.

    python scripts/check_email.py                      # show what is configured, send nothing
    python scripts/check_email.py you@example.com      # also send a test code to that address
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services import otp_service  # noqa: E402


def main() -> int:
    channels = [("Resend", settings.resend_configured), ("Gmail API", settings.gmail_configured),
                ("SMTP", bool(settings.EMAIL_USER and settings.EMAIL_PASS))]
    for name, on in channels:
        print(f"{name:10} {'configured' if on else 'not set'}")
    print(f"Environment: {settings.ENVIRONMENT}   production mode: {settings.is_production}")
    print(f"Reviewers: {', '.join(sorted(settings.reviewer_emails)) or 'NONE (colleges needing review will wait)'}")
    if not settings.email_configured:
        print("\nNo sender is set up. Codes are shown on screen in development and NOT available in production.")
    if len(sys.argv) > 1:
        ok = otp_service._send_email(sys.argv[1], "123456", "test")
        print("\nTest code sent." if ok else "\nSending FAILED. See the log lines above.")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
