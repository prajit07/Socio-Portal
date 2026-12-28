"""Give existing dev officers any starting permission added since they were created (e.g. MANAGE_OFFICERS).

    python -m scripts.backfill_grants            # dry run
    python -m scripts.backfill_grants --apply
Only officers flagged is_dev_seed are touched; real officers' grants are an admin's decision.
"""
import argparse
import sys

from sqlalchemy import select

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.models.gov_org import DepartmentOffice, Officer
from app.services.access_policy import grant_defaults
from scripts._common import confirm, describe_database


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        added = 0
        offices = {o.id: o for o in db.execute(select(DepartmentOffice)).scalars()}
        for i, ofr in enumerate(db.execute(select(Officer).where(Officer.is_dev_seed.is_(True))).scalars(), 1):
            added += grant_defaults(db, ofr, offices[ofr.office_id])
            if args.apply and i % 100 == 0:
                db.commit()
        print(f"Grants to add: {added}")
        if not args.apply:
            db.rollback()
            print("Dry run. Add --apply.")
            return 0
        if not confirm("Save?"):
            db.rollback()
            return 1
        db.commit()
        print("Saved.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
