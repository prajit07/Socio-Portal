"""Review admin and government accounts.

Public sign-up used to accept any role, so these accounts need a human check.
Run from the backend folder:
    python -m scripts.review_accounts                          # list only
    python -m scripts.review_accounts --approve a@example.com  # allow login
    python -m scripts.review_accounts --revoke b@example.com   # block login

Listing never changes anything. Unapproved accounts cannot log in.
"""
import argparse
import sys

import app.models  # noqa: F401  (register every model)
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.engagement import AuditLog
from app.models.enums import RoleEnum
from app.models.user import User
from scripts._common import confirm, describe_database

PRIVILEGED = (RoleEnum.ADMIN, RoleEnum.GOVERNMENT)


def privileged_accounts(db: Session) -> list[User]:
    return db.query(User).filter(User.role.in_(PRIVILEGED)).order_by(User.role, User.created_at).all()


def set_approval(db: Session, email: str, approved: bool) -> User:
    user = db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()
    if not user or user.role not in PRIVILEGED:
        raise ValueError(f"No admin or government account with the email {email}.")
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
    parser = argparse.ArgumentParser(description="List, approve or revoke admin and government accounts.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--approve", metavar="EMAIL")
    group.add_argument("--revoke", metavar="EMAIL")
    args = parser.parse_args()

    print(f"Database: {describe_database()}\n")
    db = SessionLocal()
    try:
        email = args.approve or args.revoke
        if email:
            approved = bool(args.approve)
            if not confirm(f"{'Approve' if approved else 'Revoke'} {email}?"):
                print("Nothing changed.")
                return 1
            user = set_approval(db, email, approved)
            print(f"Done. {user.email} is {'approved' if approved else 'blocked'}.")
            return 0

        users = privileged_accounts(db)
        print(f"{'ROLE':<12}{'APPROVED':<10}{'VERIFIED':<10}{'CREATED':<12}{'ID':<15}NAME <EMAIL>")
        for u in users:
            created = u.created_at.strftime("%Y-%m-%d") if u.created_at else "-"
            print(
                f"{u.role.value:<12}{'yes' if u.is_approved else 'NO':<10}"
                f"{'yes' if u.is_email_verified else 'no':<10}{created:<12}{u.id:<15}{u.name} <{u.email}>"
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
