"""Create an admin account, or promote an existing account to admin.

Run from the backend folder:
    python -m scripts.create_admin --email you@example.com --name "Your Name"
    python -m scripts.create_admin --email you@example.com --promote

The password is typed at a hidden prompt, so it never appears in the shell
history. The target database is shown and must be confirmed before any write.
"""
import argparse
import getpass
import sys

import app.models  # noqa: F401  (register every model)
from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.engagement import AuditLog
from app.models.enums import RoleEnum
from app.models.user import User
from scripts._common import confirm, describe_database

MIN_PASSWORD_LENGTH = 12


def find_user(db: Session, email: str) -> User | None:
    return db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()


def create_admin(db: Session, email: str, name: str, password: str) -> User:
    email = email.strip().lower()
    try:
        TypeAdapter(EmailStr).validate_python(email)
    except ValidationError:
        raise ValueError("That is not a valid email address.")
    if not name.strip():
        raise ValueError("A name is required.")
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"The password needs at least {MIN_PASSWORD_LENGTH} characters.")
    if find_user(db, email):
        raise ValueError("An account with this email already exists. Use --promote to make it an admin.")
    user = User(
        name=name.strip(),
        email=email,
        password_hash=hash_password(password),
        role=RoleEnum.ADMIN,
        is_email_verified=True,
        is_approved=True,
    )
    db.add(user)
    db.flush()
    db.add(AuditLog(user_id=user.id, action="cli_create_admin", entity_type="user", entity_id=user.id))
    db.commit()
    return user


def promote_admin(db: Session, email: str) -> User:
    user = find_user(db, email)
    if not user:
        raise ValueError("No account with this email.")
    user.role = RoleEnum.ADMIN
    user.is_approved = True
    db.add(AuditLog(user_id=user.id, action="cli_promote_admin", entity_type="user", entity_id=user.id))
    db.commit()
    return user


def main() -> int:
    parser = argparse.ArgumentParser(description="Create or promote an admin account.")
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", default="")
    parser.add_argument("--promote", action="store_true", help="make an existing account an admin")
    args = parser.parse_args()

    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        if args.promote:
            user = find_user(db, args.email)
            if not user:
                raise ValueError("No account with this email.")
            if not confirm(f"Make {user.name} <{user.email}> (now {user.role.value}) an admin?"):
                print("Nothing changed.")
                return 1
            user = promote_admin(db, args.email)
        else:
            password = getpass.getpass("New password: ")
            if password != getpass.getpass("Repeat password: "):
                raise ValueError("The passwords do not match.")
            if not confirm(f"Create admin {args.email}?"):
                print("Nothing changed.")
                return 1
            user = create_admin(db, args.email, args.name, password)
        print(f"Done. {user.email} is an approved admin ({user.id}).")
        return 0
    except ValueError as exc:
        print(f"Error: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
