"""Shared helpers for the command-line scripts."""
from sqlalchemy.engine import make_url

from app.core.config import settings


def describe_database() -> str:
    """Database host and name, without the password."""
    url = make_url(settings.DATABASE_URL)
    return f"{url.host or 'local file'}/{url.database}"


def confirm(question: str) -> bool:
    return input(f"{question} Type 'yes' to continue: ").strip().lower() == "yes"
