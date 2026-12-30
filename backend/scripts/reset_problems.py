"""Remove every problem (and everything that hangs off it: solutions, teams, evidence, routing, assignments...).

  python -m scripts.reset_problems            # dry run: shows what would go
  python -m scripts.reset_problems --apply    # saves a JSON backup to backend/backups/, then deletes

Users, colleges, offices and officers are not touched. The backup holds every deleted row.
"""
import argparse
import json
from datetime import date, datetime
from pathlib import Path

from sqlalchemy import delete, select, text

import app.models  # noqa: F401
from app.core.database import Base, SessionLocal
from scripts._common import describe_database


def children(table):
    """(child table, fk column) pairs that point at `table`, found from the declared foreign keys."""
    out = []
    for t in Base.metadata.tables.values():
        for fk in t.foreign_keys:
            if fk.column.table is table and t is not table:
                out.append((t, fk.parent))
    return out


def collect(db, table, ids, plan, depth=0):
    """Fill plan[table.name] with the primary keys to remove, children first."""
    pk = list(table.primary_key.columns)[0]
    if not ids:
        return
    plan.setdefault(table.name, (table, pk, set()))[2].update(ids)
    for child, col in children(table):
        cpk = list(child.primary_key.columns)[0]
        rows = [r[0] for r in db.execute(select(cpk).where(col.in_(list(ids)))).all()]
        if rows and depth < 6:
            collect(db, child, set(rows), plan, depth + 1)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    db = SessionLocal()
    try:
        problems = Base.metadata.tables["problems"]
        ids = {r[0] for r in db.execute(select(problems.c.id)).all()}
        plan = {}
        collect(db, problems, ids, plan)
        # Comments and audit rows point at problems by plain id, not a foreign key.
        for name in ("comments",):
            t = Base.metadata.tables.get(name)
            if t is not None and "entity_id" in t.c:
                rows = {r[0] for r in db.execute(select(t.c.id).where(t.c.entity_id.in_(list(ids)))).all()}
                if rows:
                    plan[name] = (t, t.c.id, rows)
        print(f"Database: {describe_database()}")
        for name, (_, _, rows) in plan.items():
            print(f"  {name}: {len(rows)}")
        if not args.apply:
            print("Dry run. Add --apply to back up and delete.")
            return 0

        backup = Path(__file__).resolve().parents[1] / "backups"
        backup.mkdir(exist_ok=True)
        dump = {}
        for name, (t, pk, rows) in plan.items():
            res = db.execute(select(t).where(pk.in_(list(rows)))).mappings().all()
            dump[name] = [{k: (v.isoformat() if isinstance(v, (date, datetime)) else (v.value if hasattr(v, "value") else v)) for k, v in r.items()} for r in res]
        path = backup / f"problems_{datetime.now():%Y%m%d_%H%M%S}.json"
        path.write_text(json.dumps(dump, default=str, indent=1), encoding="utf-8")
        print("Backup written:", path)

        # Children before parents: the plan is built parent-first, so go backwards and repeat until nothing blocks.
        for name, (t, pk, rows) in reversed(list(plan.items())):
            db.execute(delete(t).where(pk.in_(list(rows))))
        db.commit()
        print("Deleted.", db.execute(text("select count(*) from problems")).scalar(), "problems left.")
    finally:
        db.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
