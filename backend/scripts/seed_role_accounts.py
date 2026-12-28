"""FAKE dev logins for the non-government roles: a university admin, faculty, students and two industries.

All use @socio-dev.example.com addresses and random passwords written to backend/dev_role_accounts.csv (git-ignored).
The institute and companies are marked '(dev seed)'. Safe to re-run: existing emails are skipped.

    python -m scripts.seed_role_accounts            # dry run
    python -m scripts.seed_role_accounts --apply
"""
import argparse
import csv
import os
import secrets
import sys

from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import RoleEnum
from app.models.org import Industry, University, UniversityMember
from app.models.user import User
from scripts._common import confirm, describe_database

D = "socio-dev.example.com"
OUT = os.path.join(os.path.dirname(__file__), "..", "dev_role_accounts.csv")
UNI = "RMK College of Engineering and Technology (dev seed)"
PEOPLE = [  # name, email, role, member_role, department
    ("Dr. Lakshmi Narayanan", f"dev.uniadmin@{D}", "university_admin", "admin", "Administration"),
    ("Prof. Suresh Babu", f"dev.faculty1@{D}", "faculty", "faculty_mentor", "Civil Engineering"),
    ("Prof. Anitha Raj", f"dev.faculty2@{D}", "faculty", "faculty_mentor", "Computer Science"),
    ("Arjun Krishnan", f"dev.student1@{D}", "student", "student", "Computer Science"),
    ("Divya Prakash", f"dev.student2@{D}", "student", "student", "Civil Engineering"),
    ("Harish Kumar", f"dev.student3@{D}", "student", "student", "Electrical Engineering"),
]
INDUSTRIES = [  # name, email, type, domains
    ("GreenGrid Solutions (dev seed)", f"dev.industry1@{D}", "startup", ["Energy & Environment", "Water & Sanitation"]),
    ("Navjeevan CSR Foundation (dev seed)", f"dev.industry2@{D}", "csr", ["Health & Healthcare", "Education"]),
]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        have = set(db.execute(select(User.email)).scalars())
        uni = db.execute(select(University).where(University.name == UNI)).scalar_one_or_none()
        rows, new_users = [], []
        if uni is None:
            uni = University(name=UNI, district="Tiruvallur", state="Tamil Nadu", verified=True)
            db.add(uni)
            db.flush()
        for name, email, role, member_role, dept in PEOPLE:
            if email in have:
                continue
            pw = secrets.token_urlsafe(9)
            u = User(name=name, email=email, password_hash=hash_password(pw), role=RoleEnum(role), is_email_verified=True)
            db.add(u)
            db.flush()
            db.add(UniversityMember(university_id=uni.id, user_id=u.id, member_role=member_role, department=dept,
                                    roll_number=f"DEV{len(rows) + 1:03d}" if role == "student" else None))
            rows.append((role, name, email, pw))
        for name, email, typ, tags in INDUSTRIES:
            if email in have:
                continue
            pw = secrets.token_urlsafe(9)
            u = User(name=name.replace(" (dev seed)", ""), email=email, password_hash=hash_password(pw), role=RoleEnum.INDUSTRY, is_email_verified=True)
            db.add(u)
            db.flush()
            db.add(Industry(name=name, type=typ, domain_tags=tags, district="Chennai", state="Tamil Nadu", verified=True, created_by=u.id))
            rows.append(("industry", name, email, pw))
        print(f"Accounts to create: {len(rows)}")
        if not args.apply:
            db.rollback()
            print("Dry run. Add --apply.")
            return 0
        if not confirm("Create these FAKE accounts?"):
            db.rollback()
            return 1
        db.commit()
        new_file = not os.path.exists(OUT)
        with open(OUT, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["role", "name", "email", "password"])
            w.writerows(rows)
        print(f"Saved. Logins are in {os.path.abspath(OUT)} (not tracked by git).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
