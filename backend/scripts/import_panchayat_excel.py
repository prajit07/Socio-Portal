"""Build the Panchayat Raj and Town Panchayat office trees for Tamil Nadu from the Excel files in data/.

Only names and codes are read. Two departments, each a tree down from the Chief Minister:

  PANCHAYAT       cm -> secretariat -> state -> district -> block -> village
  TOWN_PANCHAYAT  cm -> secretariat -> state -> district -> town_panchayat

District offices exist for all Tamil Nadu districts (from the districts table); blocks and
villages come from "Panchayat Village Boundary.xlsx" and town panchayats from "Town Panchayat.xlsx"
(only rows typed Town Panchayat; reserved forests and village rows in that file are skipped).
Also tags the Tiruvallur TNEB offices with their district so a district login can be scoped.

Run from the backend folder:
    python -m scripts.import_panchayat_excel            # dry run
    python -m scripts.import_panchayat_excel --apply
Safe to run again. Rerun when the complete (not 500-row) exports arrive.
"""
import argparse
import sys
from collections import Counter

from sqlalchemy import select, update
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.models.gov_org import ComplaintAssignment, DepartmentOffice, GovernmentDepartment
from app.models.jurisdiction import District, StateUT
from app.services.location_matching import name_score, normalize_name
from scripts._common import confirm, describe_database
from scripts.import_tneb_excel import clean_name, code, read_rows

STATE_NAME = "Tamil Nadu"
DEPTS = {
    "PANCHAYAT": ("Rural Development & Panchayat Raj", "Commissioner of Rural Development & Panchayat Raj"),
    "TOWN_PANCHAYAT": ("Town Panchayats (Municipal Administration)", "Director of Town Panchayats"),
}


class Builder:
    def __init__(self, db: Session, dept: GovernmentDepartment):
        self.db, self.dept = db, dept
        self.by_path = {o.path_key: o for o in db.execute(
            select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id)).scalars()}
        self.added = Counter()

    def ensure(self, level, cd, name, parent, district_id=None):
        path = f"{parent.path_key}/{cd}" if parent else f"{self.dept.code}/{cd}"
        o = self.by_path.get(path)
        if o is None:
            o = DepartmentOffice(
                department_id=self.dept.id, parent_id=parent.id if parent else None, level=level, code=cd, name=name,
                name_key=normalize_name(name) or cd.lower(), path_key=path, source="tngis_excel:panchayat",
                district_id=district_id,
            )
            self.db.add(o)
            self.db.flush()
            self.by_path[path] = o
            self.added[level] += 1
        elif o.district_id is None and district_id:
            o.district_id = district_id
        return o


def get_dept(db, code_) -> GovernmentDepartment:
    d = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == code_)).scalar_one_or_none()
    if d is None:
        d = GovernmentDepartment(code=code_, name=DEPTS[code_][0], description="Dev seed hierarchy built from TNGIS name lists", is_dev_seed=True)
        db.add(d)
        db.flush()
    return d


def match_district(name, districts: list[District]):
    best = max(((name_score(name, d.name), d) for d in districts), key=lambda x: x[0], default=(0, None))
    return best[1] if best[0] >= 0.88 else None


def top_of_tree(b: Builder, state: StateUT):
    cm = b.ensure("cm", "TN-CM", "Chief Minister's Office, Tamil Nadu", None)
    sec = b.ensure("secretariat", "TN-SEC", f"Secretary, {DEPTS[b.dept.code][0]}", cm)
    st = b.ensure("state", "TN-ST", DEPTS[b.dept.code][1], sec)
    return st


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        state = db.execute(select(StateUT).where(StateUT.name == STATE_NAME)).scalar_one()
        districts = list(db.execute(select(District).where(District.state_id == state.id)).scalars())
        unmatched = Counter()

        # ---- rural tree
        rural = Builder(db, get_dept(db, "PANCHAYAT"))
        st = top_of_tree(rural, state)
        dist_off = {d.id: rural.ensure("district", code(d.code) or d.name.upper(), d.name, st, d.id) for d in districts}
        blocks = {}
        for r in read_rows("Panchayat Village Boundary.xlsx"):
            d = match_district(clean_name(r["DISTRICT_NAME"]), districts)
            if d is None:
                unmatched[clean_name(r["DISTRICT_NAME"])] += 1
                continue
            bk = (d.id, code(r["BLOCK_LGD_CODE"]))
            if bk not in blocks:
                blocks[bk] = rural.ensure("block", bk[1], clean_name(r["BLOCK_NAME"]), dist_off[d.id], d.id)
            rural.ensure("village", code(r["VILLAGE_LGD_CODE"]), clean_name(r["VILLAGE_NAME"]), blocks[bk], d.id)

        # ---- urban tree
        urban = Builder(db, get_dept(db, "TOWN_PANCHAYAT"))
        st_u = top_of_tree(urban, state)
        dist_u = {d.id: urban.ensure("district", code(d.code) or d.name.upper(), d.name, st_u, d.id) for d in districts}
        for r in read_rows("Town Panchayat.xlsx"):
            if r.get("TYPE1") != "Town Panchayat":
                continue
            d = match_district(clean_name(r["DIST_NAME"]), districts)
            if d is None:
                unmatched[clean_name(r["DIST_NAME"])] += 1
                continue
            cd = code(r.get("CEN_VILL_C") or r.get("CENSUS_COD"))
            name = clean_name(r.get("NAME") or r.get("P_NAME_RD")).replace("(TP)", "").strip()
            urban.ensure("town_panchayat", cd, name, dist_u[d.id], d.id)

        # ---- tag the Tiruvallur TNEB offices (the two pilot divisions) and the complaints already routed there
        tv = match_district("Tiruvallur", districts)
        tagged = 0
        elec = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == "ELECTRICITY")).scalar_one_or_none()
        if elec and tv:
            offices = db.execute(select(DepartmentOffice).where(DepartmentOffice.department_id == elec.id)).scalars().all()
            by_id = {o.id: o for o in offices}
            for o in offices:
                node = o
                while node is not None and not (node.level == "division" and node.code in ("PONN", "4104")):
                    node = by_id.get(node.parent_id)
                if node is not None and o.district_id is None:
                    o.district_id = tv.id
                    tagged += 1
            db.flush()
            for a in db.execute(select(ComplaintAssignment).where(ComplaintAssignment.district_id.is_(None),
                                                                  ComplaintAssignment.office_id.is_not(None))).scalars():
                off = by_id.get(a.office_id) or db.get(DepartmentOffice, a.office_id)
                if off is not None and off.district_id:
                    a.district_id = off.district_id

        print("Rural added:", dict(rural.added))
        print("Urban added:", dict(urban.added))
        print(f"TNEB offices tagged with Tiruvallur: {tagged}")
        if unmatched:
            print("Districts that matched nothing (skipped):", dict(unmatched))
        if not args.apply:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Save these offices to the database above?"):
            db.rollback()
            return 1
        db.commit()
        print("Saved.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
