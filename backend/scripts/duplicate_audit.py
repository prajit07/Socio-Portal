"""Look through existing complaints for ones that are the same problem at the same place.

Read-only: it prints a report and changes nothing. A person decides what to do with each pair.

    python scripts/duplicate_audit.py            # all open citizen complaints
    python scripts/duplicate_audit.py --limit 200
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import SessionLocal  # noqa: E402
from app.models.enums import ProblemStatusEnum  # noqa: E402
from app.models.problem import Problem  # noqa: E402
from app.services.duplicate_detection import find_duplicates  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1000)
    args = ap.parse_args()
    seen, pairs = set(), []
    with SessionLocal() as db:
        rows = (db.query(Problem).filter(Problem.deleted_at.is_(None), Problem.source == "citizen",
                                         Problem.status.notin_([ProblemStatusEnum.DUPLICATE, ProblemStatusEnum.REJECTED]))
                .order_by(Problem.created_at.asc()).limit(args.limit).all())
        by_id = {p.id: p for p in rows}
        for p in rows:
            for m in find_duplicates(db, p):
                other = by_id.get(m["problem_id"])
                if other is None or other.created_at >= p.created_at:
                    continue  # only a newer report can be the duplicate of an older one
                key = (p.id, other.id)
                if key not in seen:
                    seen.add(key)
                    pairs.append((p, other, m))
                break
    print(f"Checked {len(rows)} complaints, found {len(pairs)} likely duplicates.\n")
    for p, o, m in pairs:
        print(f"{p.id} \"{p.title[:60]}\"\n   looks like older {o.id} \"{o.title[:60]}\" "
              f"({m.get('reason')}, {m.get('distance_m', '?')} m, similarity {m['similarity']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
