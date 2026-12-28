"""Build (or top up) the municipal corporation and district collectorate office trees.
The deploy migration d4f6a8c0e2b3 runs this once; run it again after editing app/data/urban_bodies.py.

    python -m scripts.build_office_trees            # dry run
    python -m scripts.build_office_trees --apply
"""
import argparse
import sys

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.services.office_trees import build
from scripts._common import describe_database


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        print(build(db.connection()))
        if args.apply:
            db.commit()
            print("Saved.")
        else:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
