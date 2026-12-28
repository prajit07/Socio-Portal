"""Office trees that cover the whole country, built from app/data/urban_bodies.py and the districts table.

  MUNICIPAL_CORPORATION  state -> corporation (city) -> zone        cities run by a municipal corporation
  DISTRICT_ADMIN         state -> district collectorate              the safety net: a complaint no local
                                                                     office matches goes to its district,
                                                                     whose officer forwards it

Uses plain table definitions (not the ORM models) so the deploy migration that runs it keeps working
when the models change later. Safe to run again: offices are found by path_key and never duplicated.
"""
import secrets
import string

import sqlalchemy as sa

from app.services.location_matching import name_score, normalize_name

CORPORATION_DEPT = "MUNICIPAL_CORPORATION"
DISTRICT_DEPT = "DISTRICT_ADMIN"
SOURCE = "curated:urban_bodies"
DEPTS = {
    CORPORATION_DEPT: ("Municipal Corporations (Urban Local Bodies)", "City corporations and their zone offices"),
    DISTRICT_DEPT: ("District Administration (Collectorate)",
                    "Receives complaints no local office matched, and forwards them to the right office"),
}

departments = sa.table(
    "government_departments", sa.column("id"), sa.column("code"), sa.column("name"), sa.column("description"),
    sa.column("active"), sa.column("verification_status"), sa.column("is_dev_seed"),
)
offices = sa.table(
    "department_offices", sa.column("id"), sa.column("department_id"), sa.column("parent_id"), sa.column("level"),
    sa.column("code"), sa.column("name"), sa.column("name_key"), sa.column("path_key"), sa.column("source"),
    sa.column("verification_status"), sa.column("active"), sa.column("district_id"), sa.column("is_dev_seed"),
)
states = sa.table("states_uts", sa.column("id"), sa.column("name"), sa.column("code"))
districts = sa.table("districts", sa.column("id"), sa.column("name"), sa.column("state_id"), sa.column("code"))


def _rand(prefix: str) -> str:
    return f"{prefix}_" + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(10))


def _code(text: str) -> str:
    return "".join(ch if ch.isalnum() else "-" for ch in text.upper()).strip("-")[:40]


class _Tree:
    def __init__(self, conn, dept_code: str):
        self.conn = conn
        row = conn.execute(sa.select(departments.c.id).where(departments.c.code == dept_code)).first()
        if row is None:
            self.dept_id = _rand("dept")
            name, desc = DEPTS[dept_code]
            conn.execute(departments.insert().values(id=self.dept_id, code=dept_code, name=name, description=desc,
                                                     active=True, verification_status="unverified", is_dev_seed=False))
        else:
            self.dept_id = row.id
        self.dept_code = dept_code
        self.ids = dict(conn.execute(sa.select(offices.c.path_key, offices.c.id)
                                     .where(offices.c.department_id == self.dept_id)).all())
        self.added = 0

    def ensure(self, level: str, code: str, name: str, parent_path: str | None, district_id=None) -> str:
        path = f"{parent_path or self.dept_code}/{code}"
        if path not in self.ids:
            oid = _rand("off")
            self.conn.execute(offices.insert().values(
                id=oid, department_id=self.dept_id, parent_id=self.ids.get(parent_path) if parent_path else None,
                level=level, code=code, name=name, name_key=normalize_name(name) or code.lower(), path_key=path,
                source=SOURCE, verification_status="unverified", active=True, district_id=district_id, is_dev_seed=False,
            ))
            self.ids[path] = oid
            self.added += 1
        return path


def _district_id(name, rows):
    if not name:
        return None
    best = max(((name_score(name, r.name), r.id) for r in rows), default=(0, None))
    return best[1] if best[0] >= 0.85 else None


def build(conn) -> dict:
    """Create the missing offices; returns how many were added per department and any unknown names."""
    from app.data.urban_bodies import CORPORATIONS

    st_rows = conn.execute(sa.select(states.c.id, states.c.name, states.c.code)).all()
    by_state = {s.id: [] for s in st_rows}
    for d in conn.execute(sa.select(districts.c.id, districts.c.name, districts.c.state_id, districts.c.code)).all():
        by_state.setdefault(d.state_id, []).append(d)

    collect = _Tree(conn, DISTRICT_DEPT)
    for s in st_rows:
        sp = collect.ensure("state", _code(s.code or s.name), f"{s.name} State Administration", None)
        for d in by_state.get(s.id, []):
            collect.ensure("district", _code(d.code or d.name), f"{d.name} District Collectorate", sp, d.id)

    corp = _Tree(conn, CORPORATION_DEPT)
    unknown = []
    names = {s.name.lower(): s for s in st_rows}
    for state_name, cities in CORPORATIONS.items():
        s = names.get(state_name.lower())
        if s is None:
            unknown.append(state_name)
            continue
        sp = corp.ensure("state", _code(s.code or s.name), f"{s.name} Urban Development", None)
        for entry in cities:
            city, district = entry[0], entry[1]
            zones = entry[2] if len(entry) > 2 else ()
            did = _district_id(district, by_state.get(s.id, []))
            if district and did is None:
                unknown.append(f"{state_name}/{district}")
            cp = corp.ensure("corporation", _code(city), city, sp, did)
            for i, z in enumerate(zones, 1):
                corp.ensure("zone", f"Z{i:02d}", z, cp, did)
    return {"district_offices_added": collect.added, "corporation_offices_added": corp.added, "unknown": unknown}



def ensure_built(db) -> dict | None:
    """Add whatever offices are missing. Render's free plan does not run the deploy migration, so the
    hourly maintenance call does this; once built it only reads (two small queries) and adds nothing."""
    result = build(db.connection())
    if result["district_offices_added"] or result["corporation_offices_added"]:
        db.commit()
        return result
    db.rollback()
    return None
