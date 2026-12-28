"""Propose place -> office rules by matching imported place names to office names.

Each place (town panchayat / panchayat village) whose name matches TNEB office
names gets a rule with status "proposed". Proposed rules are only a worklist:
routing uses a rule only after an admin marks it "verified". Ambiguous places
(matches in different divisions) get no rule.

Run from the backend folder:
    python -m scripts.propose_location_rules            # dry run
    python -m scripts.propose_location_rules --apply
"""
import argparse
import sys
from collections import Counter

from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.models.gov_org import GovernmentDepartment, OfficeLocationRule, Place
from app.services.location_matching import Candidate, LocationNames, OfficeIndex, resolve_office
from scripts._common import confirm, describe_database


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == "ELECTRICITY")).scalar_one()
        index = OfficeIndex(db, dept.code)
        have = {(r.office_id, r.match_key) for r in db.execute(select(OfficeLocationRule)).scalars()}
        tally = Counter()
        for p in db.execute(select(Place)).scalars():
            res = resolve_office(db, dept.code, LocationNames([Candidate(p.name, "typed", 1.0)], p.district_name), index=index, bulk=True)
            if res.status != "matched" or res.office is None:
                tally[res.status] += 1
                continue
            if (res.office.id, p.name_key) in have:
                tally["already"] += 1
                continue
            db.add(OfficeLocationRule(
                department_id=dept.id, office_id=res.office.id, place_id=p.id, match_key=p.name_key,
                match_method="name", confidence=res.confidence, status="proposed", created_by="auto",
                note=f"{p.kind} {p.code} -> {res.office.level} {res.office.code}",
            ))
            have.add((res.office.id, p.name_key))
            tally["proposed"] += 1
        print(dict(tally))
        if not args.apply:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Save these proposed rules?"):
            db.rollback()
            return 1
        db.commit()
        print("Saved.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
