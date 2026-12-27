"""Review admin, government, university admin and faculty accounts.

Public sign-up used to accept any role, so these accounts need a human check.
Run from the backend folder:
    python -m scripts.review_accounts                          # list only
    python -m scripts.review_accounts --approve a@example.com  # allow login (one or more emails)
    python -m scripts.review_accounts --revoke b@example.com   # block login

Listing never changes anything. Unapproved accounts cannot log in.
"""
import argparse
import sys

import app.models  # noqa: F401  (register every model)
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.engagement import AuditLog
from app.models.org import University, UniversityMember
from app.models.user import User
from app.services.accounts import NEEDS_APPROVAL, find_user_by_email
from scripts._common import confirm, describe_database

def privileged_accounts(db: Session) -> list[User]:
    return db.query(User).filter(User.role.in_(NEEDS_APPROVAL)).order_by(User.role, User.created_at).all()


def institutes(db: Session, users: list[User]) -> dict[str, str]:
    """Institute names by user id, so a reviewer can check who somebody claims to be."""
    names: dict[str, list[str]] = {}
    rows = (
        db.query(UniversityMember.user_id, University.name)
        .join(University, University.id == UniversityMember.university_id)
        .filter(UniversityMember.user_id.in_([u.id for u in users]))
        .order_by(University.name)
    )
    for user_id, name in rows:
        names.setdefault(user_id, []).append(name)
    return {user_id: ", ".join(values) for user_id, values in names.items()}


def set_approval(db: Session, email: str, approved: bool) -> User:
    user = find_user_by_email(db, email)
    if not user or user.role not in NEEDS_APPROVAL:
        raise ValueError(f"No account that needs approval has the email {email}.")
    user.is_approved = approved
    db.add(AuditLog(
        user_id=user.id,
        action="cli_approve" if approved else "cli_revoke",
        entity_type="user",
        entity_id=user.id,
    ))
    db.commit()
    return user


def main() -> int:
    parser = argparse.ArgumentParser(description="List, approve or revoke accounts that need approval.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--approve", metavar="EMAIL", nargs="+")
    group.add_argument("--revoke", metavar="EMAIL", nargs="+")
    args = parser.parse_args()

    print(f"Database: {describe_database()}\n")
    db = SessionLocal()
    try:
        emails = args.approve or args.revoke
        if emails:
            approved = bool(args.approve)
            if not confirm(f"{'Approve' if approved else 'Revoke'} {', '.join(emails)}?"):
                print("Nothing changed.")
                return 1
            for email in emails:
                user = set_approval(db, email, approved)
                print(f"{user.email} is {'approved' if approved else 'blocked'}.")
            return 0

        users = privileged_accounts(db)
        institute_of = institutes(db, users)
        print(f"{'ROLE':<18}{'APPROVED':<10}{'VERIFIED':<10}{'CREATED':<12}{'ID':<15}NAME <EMAIL> [INSTITUTE]")
        for u in users:
            created = u.created_at.strftime("%Y-%m-%d") if u.created_at else "-"
            print(
                f"{u.role.value:<18}{'yes' if u.is_approved else 'NO':<10}"
                f"{'yes' if u.is_email_verified else 'no':<10}{created:<12}{u.id:<15}{u.name} <{u.email}>"
                f"{' [' + institute_of[u.id] + ']' if u.id in institute_of else ''}"
            )
        waiting = sum(not u.is_approved for u in users)
        print(f"\n{len(users)} accounts, {waiting} waiting for approval.")
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
