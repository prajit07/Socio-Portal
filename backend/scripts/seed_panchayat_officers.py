"""Create FAKE officer logins for the panchayat trees of the pilot districts, for development only.

Every village / town panchayat, every block and the district of each pilot district gets one officer,
plus the state head, the secretary and the Chief Minister (analytics only). All records are flagged
is_dev_seed and unverified, use made-up addresses (dev.<level>.<code>@socio-dev.example.com) and random
passwords written to backend/dev_panchayat_accounts.csv (ignored by git). Nobody here is a real officer.

    python -m scripts.seed_panchayat_officers            # dry run
    python -m scripts.seed_panchayat_officers --apply
(remove everything fake with: python -m scripts.seed_dev_officers --remove)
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
from app.models.gov_org import DepartmentCategoryRule, DepartmentOffice, GovernmentDepartment, Officer
from app.models.jurisdiction import District, StateUT
from app.models.user import User
from app.services.access_policy import grant_defaults
from scripts._common import confirm, describe_database

PILOT_DISTRICTS = ("Tiruvallur", "Sivagangai")
EMAIL_DOMAIN = "socio-dev.example.com"
OUT_CSV = os.path.join(os.path.dirname(__file__), "..", "dev_panchayat_accounts.csv")
DESIGNATION = {
    "village": "Village Panchayat President", "block": "Block Development Officer", "district": "District Collector",
    "town_panchayat": "Town Panchayat Executive Officer", "state": None, "secretariat": "Secretary", "cm": "Chief Minister",
}
# Citizen-complaint categories handled by local bodies (street lights stay with the electricity board).
CATEGORIES = ("water_sanitation", "waste_management", "agriculture", "livelihood", "housing_urban", "transportation", "public_safety")
PRIORITY = {"PANCHAYAT": 60, "TOWN_PANCHAYAT": 50}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        from scripts.import_panchayat_excel import match_district

        depts = {c: db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == c)).scalar_one_or_none()
                 for c in PRIORITY}
        if not all(depts.values()):
            print("Run scripts.import_panchayat_excel --apply first.")
            return 1
        tn_state = db.execute(select(StateUT).where(StateUT.name == "Tamil Nadu")).scalar_one()
        tn = list(db.execute(select(District).where(District.state_id == tn_state.id)).scalars())
        pilot = {d.id for n in PILOT_DISTRICTS if (d := match_district(n, tn))}
        print("Pilot districts:", sorted(d.name for d in tn if d.id in pilot))

        rules_added = 0
        for code_, dept in depts.items():
            for cat in CATEGORIES:
                if not db.execute(select(DepartmentCategoryRule).where(
                        DepartmentCategoryRule.department_id == dept.id, DepartmentCategoryRule.category_key == cat)).first():
                    db.add(DepartmentCategoryRule(department_id=dept.id, category_key=cat, keyword=None, priority=PRIORITY[code_]))
                    rules_added += 1

        have = set(db.execute(select(User.email)).scalars())
        plan, cm_roots = [], []
        for code_, dept in depts.items():
            offices = db.execute(select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id)).scalars().all()
            for o in offices:
                if o.level == "cm":
                    cm_roots.append(o)
                    if code_ == "TOWN_PANCHAYAT":
                        continue  # one CM login; it also holds the second department's root as an extra grant
                elif o.level not in ("secretariat", "state") and o.district_id not in pilot:
                    continue
                email = f"dev.{code_[:2].lower()}.{o.level}.{o.code}@{EMAIL_DOMAIN}".lower()
                if email not in have:
                    plan.append((code_, dept, o, email))
        print(f"Dev officers to create: {len(plan)} | category rules to add: {rules_added}")
        if not args.apply:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Create these FAKE officers in the database above?"):
            db.rollback()
            return 1
        new_file = not os.path.exists(OUT_CSV)
        f = open(OUT_CSV, "a", newline="", encoding="utf-8")
        w = csv.writer(f)
        if new_file:
            w.writerow(["department", "level", "code", "office", "designation", "email", "password"])
        db.commit()  # the category rules
        for i, (code_, dept, o, email) in enumerate(plan, 1):
            designation = DESIGNATION.get(o.level) or o.name
            password = secrets.token_urlsafe(9)
            user = User(name=f"DEV {designation} - {o.name}", email=email, password_hash=hash_password(password),
                        role=RoleEnum.GOVERNMENT, is_email_verified=True)
            db.add(user)
            db.flush()
            ofr = Officer(user_id=user.id, department_id=dept.id, office_id=o.id, designation=designation,
                          official_email=email, is_dev_seed=True)
            db.add(ofr)
            db.flush()
            grant_defaults(db, ofr, o)
            if o.level == "cm":
                for other in cm_roots:
                    if other.id != o.id:
                        grant_defaults(db, ofr, other, kind="addl_charge")
            w.writerow([code_, o.level, o.code, o.name, designation, email, password])
            if i % 40 == 0:  # small commits: a dropped connection loses little, and the CSV matches the database
                db.commit()
                f.flush()
        db.commit()
        f.close()
        print(f"Saved {len(plan)} officers. Logins are in {os.path.abspath(OUT_CSV)} (not tracked by git).")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
