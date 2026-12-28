"""Create FAKE officer logins for the Tiruvallur pilot offices, for development only.

Every record is flagged is_dev_seed and unverified, uses a made-up address
(dev.<level>.<code>@socio-dev.example.com) and has a random password that is
written to backend/dev_officer_accounts.csv (ignored by git). Nobody here is a
real officer, and no email goes to a real mailbox.

Run from the backend folder:
    python -m scripts.seed_dev_officers            # dry run
    python -m scripts.seed_dev_officers --apply    # create them in the database in .env
    python -m scripts.seed_dev_officers --remove   # delete everything this script made
"""
import argparse
import csv
import os
import secrets
import sys

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import RoleEnum
from app.models.gov_org import DepartmentCategoryRule, DepartmentOffice, GovernmentDepartment, Officer
from app.services.access_policy import grant_defaults
from app.models.user import User
from scripts._common import confirm, describe_database

DESIGNATION = {
    "region": "Chief Engineer",
    "circle": "Superintending Engineer",
    "division": "Executive Engineer",
    "subdivision": "Assistant Executive Engineer",
    "section": "Assistant Engineer",
}
# Pilot: the two divisions in Tiruvallur district, with their circles and regions.
PILOT_DIVISIONS = ("PONN", "4104")
EMAIL_DOMAIN = "socio-dev.example.com"
OUT_CSV = os.path.join(os.path.dirname(__file__), "..", "dev_officer_accounts.csv")


def pilot_offices(db: Session, dept: GovernmentDepartment) -> list[DepartmentOffice]:
    offices = db.execute(select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id)).scalars().all()
    by_id = {o.id: o for o in offices}
    keep: dict[str, DepartmentOffice] = {}
    for o in offices:
        if o.level == "division" and o.code in PILOT_DIVISIONS:
            node = o
            while node is not None:  # the division and every office above it
                keep[node.id] = node
                node = by_id.get(node.parent_id)
    for o in offices:  # everything below the pilot divisions
        node = o
        while node is not None:
            if node.id in keep and node.level in ("division",):
                keep[o.id] = o
                break
            node = by_id.get(node.parent_id)
    return sorted(keep.values(), key=lambda o: (list(DESIGNATION).index(o.level), o.path_key))


# Problems the AI files under this category and that mention one of these words go to electricity.
ELECTRICITY_CATEGORY = "energy_environment"
ELECTRICITY_WORDS = (
    "electric", "power cut", "power outage", "no power", "transformer", "tneb", "tangedco", "tnpdcl",
    "voltage", "eb office", "electricity", "outage", "wire", "pole",
)


def _ensure_grants(db: Session, dept: GovernmentDepartment) -> int:
    """Give every existing dev officer the starting permissions of their office level."""
    added = 0
    for ofr in db.execute(select(Officer).where(Officer.department_id == dept.id, Officer.is_dev_seed.is_(True))).scalars():
        office = db.get(DepartmentOffice, ofr.office_id)
        added += grant_defaults(db, ofr, office)
    return added


def _ensure_category_rules(db: Session, dept: GovernmentDepartment) -> int:
    have = {r.keyword for r in db.execute(
        select(DepartmentCategoryRule).where(DepartmentCategoryRule.department_id == dept.id,
                                             DepartmentCategoryRule.category_key == ELECTRICITY_CATEGORY)
    ).scalars()}
    added = 0
    for word in ELECTRICITY_WORDS:
        if word not in have:
            db.add(DepartmentCategoryRule(department_id=dept.id, category_key=ELECTRICITY_CATEGORY, keyword=word, priority=100))
            added += 1
    return added


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args()

    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == "ELECTRICITY")).scalar_one_or_none()
        if dept is None:
            print("Run scripts.import_tneb_excel first.")
            return 1

        if args.remove:
            officers = db.execute(select(Officer).where(Officer.is_dev_seed.is_(True))).scalars().all()
            print(f"Would delete {len(officers)} dev officers and their logins.")
            if not confirm("Delete them?"):
                return 1
            for ofr in officers:
                user = db.get(User, ofr.user_id)
                db.delete(ofr)
                db.flush()
                if user:
                    db.delete(user)
            db.commit()
            print("Deleted.")
            return 0

        rows, created = [], 0
        granted = _ensure_grants(db, dept)
        rules_added = _ensure_category_rules(db, dept)
        for o in pilot_offices(db, dept):
            email = f"dev.{o.level}.{o.code}@{EMAIL_DOMAIN}".lower()
            if db.execute(select(User).where(User.email == email)).scalar_one_or_none():
                continue
            password = secrets.token_urlsafe(9)
            user = User(
                name=f"DEV {DESIGNATION[o.level]} - {o.name}", email=email, password_hash=hash_password(password),
                role=RoleEnum.GOVERNMENT, is_email_verified=True,
            )
            db.add(user)
            db.flush()
            officer = Officer(
                user_id=user.id, department_id=dept.id, office_id=o.id, designation=DESIGNATION[o.level],
                official_email=email, is_dev_seed=True,
            )
            db.add(officer)
            db.flush()
            grant_defaults(db, officer, o)
            rows.append((o.level, o.code, o.name, DESIGNATION[o.level], email, password))
            created += 1
        print(f"Dev officers to create: {created} | starting permissions to add to existing ones: {granted} | department rules to add: {rules_added}")
        if not args.apply:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Create these FAKE officers in the database above?"):
            db.rollback()
            return 1
        db.commit()
        new_file = not os.path.exists(OUT_CSV)
        with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["level", "code", "office", "designation", "email", "password"])
            w.writerows(rows)
        print(f"Saved. Logins are in {os.path.abspath(OUT_CSV)} (not tracked by git).")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
