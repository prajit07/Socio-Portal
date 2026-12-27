"""Keep citizens' phone numbers and email addresses private.

The API never sends a citizen's phone or email fields to government. These
helpers also remove contact details typed into free text. Only the answer
changes: the database keeps what the citizen wrote, and the citizen still sees it.
"""
import re
from typing import Optional

from app.models.enums import ProblemSourceEnum, RoleEnum

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\w)\+?\d(?:[\s().-]?\d){8,14}(?!\w)")

PROBLEM_TEXT = ("title", "description", "evidence_text", "address", "deletion_reason")


def remove_contact_details(text: Optional[str]) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", text or ""))


def has_contact_details(tag: str) -> bool:
    spaced = tag.replace("_", " ")  # tag ids use _ for spaces
    return remove_contact_details(spaced) != spaced


def text_for(viewer, text: Optional[str]) -> Optional[str]:
    """Text written by a citizen, as this viewer may see it."""
    if text and viewer.role == RoleEnum.GOVERNMENT:
        return remove_contact_details(text)
    return text


def hide_contacts(viewer, problem_out):
    """Clean a serialized problem in place. Government's own posts stay as written."""
    if problem_out.source == ProblemSourceEnum.CITIZEN:
        for field in PROBLEM_TEXT:
            if getattr(problem_out, field, None):
                setattr(problem_out, field, text_for(viewer, getattr(problem_out, field)))
        if viewer.role == RoleEnum.GOVERNMENT:
            for field in ("tags", "ai_tags"):
                tags = getattr(problem_out, field) or []
                setattr(problem_out, field, [tag for tag in tags if not has_contact_details(tag)])
    return problem_out
