"""Create FAKE officer logins for the municipal corporation and district collectorate offices, for
development only (same rules as seed_panchayat_officers: is_dev_seed, unverified, made-up addresses
dev.<level>.<code>@socio-dev.example.com, random passwords written to backend/dev_city_district_accounts.csv,
which git ignores). Nobody here is a real officer. Needs the offices first (the deploy migration builds them;
or run `python -m scripts.build_office_trees --apply`).

    python -m scripts.seed_city_district_officers                       # dry run, Tamil Nadu
    python -m scripts.seed_city_district_officers --state "Kerala" --apply
    python -m scripts.seed_city_district_officers --all-states --apply
    python -m scripts.seed_city_district_officers --reset-password dev.mun.corporation.chennai@socio-dev.example.com
        (a FAKE dev login whose password was lost: sets a new random one, written to the CSV only)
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
from app.models.gov_org import DepartmentOffice, GovernmentDepartment, Officer
from app.models.jurisdiction import District, StateUT
from app.models.user import User
from app.services.access_policy import grant_defaults
from app.services.office_trees import CORPORATION_DEPT, DISTRICT_DEPT
from scripts._common import confirm, describe_database

EMAIL_DOMAIN = "socio-dev.example.com"
OUT_CSV = os.path.join(os.path.dirname(__file__), "..", "dev_city_district_accounts.csv")
DESIGNATION = {"corporation": "Corporation Commissioner", "zone": "Zonal Officer", "district": "District Collector",
               "state": "State Head"}


def reset_password(db, email: str) -> int:
    """Only dev logins this script makes (dev.mun.* / dev.dis.* on the fake domain, flagged is_dev_seed)."""
    if not (email.endswith("@" + EMAIL_DOMAIN) and email.startswith(("dev.mun.", "dev.dis."))):
        print("Only the FAKE dev logins this script creates can be reset here.")
        return 1
    user = db.execute(select(User).where(User.email == email)).scalar_one_or_none()
    officer = db.execute(select(Officer).where(Officer.user_id == user.id)).scalar_one_or_none() if user else None
    if user is None or officer is None or not officer.is_dev_seed:
        print("No such dev officer login.")
        return 1
    if not confirm(f"Set a new password for the FAKE login {email}?"):
        return 1
    password = secrets.token_urlsafe(9)
    user.password_hash = hash_password(password)
    db.commit()
    office = db.get(DepartmentOffice, officer.office_id)
    new_file = not os.path.exists(OUT_CSV)
    with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        if new_file:
            w.writerow(["department", "level", "code", "office", "designation", "email", "password"])
        w.writerow(["(reset)", office.level if office else "", office.code if office else "", office.name if office else "",
                    officer.designation, email, password])
    print(f"New password saved in {os.path.abspath(OUT_CSV)} (not shown here).")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="Tamil Nadu")
    ap.add_argument("--all-states", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--reset-password", metavar="EMAIL", help="new password for one FAKE dev login made by this script")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        if args.reset_password:
            return reset_password(db, args.reset_password.strip().lower())
        states = db.execute(select(StateUT)).scalars().all()
        wanted = {s.id for s in states if args.all_states or s.name.lower() == args.state.lower()}
        if not wanted:
            print(f"No state called {args.state!r}.")
            return 1
        districts = {d.id for d in db.execute(select(District).where(District.state_id.in_(wanted))).scalars()}
        names = {s.id: s.name for s in states}
        have = set(db.execute(select(User.email)).scalars())
        plan = []
        for code_ in (CORPORATION_DEPT, DISTRICT_DEPT):
            dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == code_)).scalar_one_or_none()
            if dept is None:
                print(f"{code_} offices are missing: run the migrations first.")
                return 1
            for o in db.execute(select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id)).scalars():
                if o.level == "state":
                    if not any(n.lower() in o.name.lower() for sid, n in names.items() if sid in wanted):
                        continue
                elif o.district_id not in districts:
                    continue
                email = f"dev.{code_[:3].lower()}.{o.level}.{o.code}@{EMAIL_DOMAIN}".lower()
                if email not in have:
                    plan.append((code_, dept, o, email))
        print(f"Dev officers to create: {len(plan)}")
        if not args.apply:
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Create these FAKE officers in the database above?"):
            return 1
        new_file = not os.path.exists(OUT_CSV)
        with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new_file:
                w.writerow(["department", "level", "code", "office", "designation", "email", "password"])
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
                w.writerow([code_, o.level, o.code, o.name, designation, email, password])
                if i % 40 == 0:
                    db.commit()
                    f.flush()
            db.commit()
        print(f"Saved {len(plan)} officers. Logins are in {os.path.abspath(OUT_CSV)} (not tracked by git).")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
