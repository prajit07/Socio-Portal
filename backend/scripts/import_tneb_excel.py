"""Load the TNEB office names and the place names from the Excel files in data/.

Only names and codes are used: the five TNEB levels (region, circle, division,
subdivision, section) and the town panchayat / panchayat village lists. Nothing
else in the workbooks is read, and nothing here is marked verified.

Run from the backend folder:
    python -m scripts.import_tneb_excel            # dry run, saves nothing
    python -m scripts.import_tneb_excel --apply    # save to the database in .env

Safe to run again: records are matched on their code path and only added or
refreshed. Subdivisions or divisions that appear only inside a lower-level
file are created as stubs (source says so) so no section is left without a parent.
Needs the full exports, so rerun it when the 500-row downloads are replaced.
"""
import argparse
import os
import re
import sys
from collections import Counter

import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401
from app.core.database import SessionLocal
from app.models.gov_org import DepartmentOffice, GovernmentDepartment, Place
from app.models.jurisdiction import District, StateUT
from app.services.location_matching import normalize_name
from scripts._common import confirm, describe_database

DATA_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data")
DEPT_CODE = "ELECTRICITY"


def read_rows(filename: str) -> list[dict]:
    """The exports have a title row, then the header row, then data."""
    ws = openpyxl.load_workbook(os.path.join(DATA_DIR, filename), read_only=True, data_only=True).worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h).strip() if h is not None else "" for h in rows[1]]
    return [dict(zip(header, r)) for r in rows[2:] if any(c not in (None, "") for c in r)]


def code(v) -> str:
    """Codes arrive as text or numbers (PONN, 4104, 0404): compare them as upper-case text."""
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip().upper()


def clean_name(v) -> str:
    return re.sub(r"\s+", " ", str(v or "")).strip()


class Tree:
    def __init__(self, db: Session, dept: GovernmentDepartment):
        self.db, self.dept = db, dept
        self.by_path: dict[str, DepartmentOffice] = {
            o.path_key: o for o in db.execute(select(DepartmentOffice).where(DepartmentOffice.department_id == dept.id)).scalars()
        }
        self.added = Counter()
        self.stubs = Counter()

    def ensure(self, level: str, cd: str, name: str, parent, source: str) -> DepartmentOffice:
        path = f"{parent.path_key}/{cd}" if parent else f"{self.dept.code}/{cd}"
        o = self.by_path.get(path)
        if o is None:
            o = DepartmentOffice(
                department_id=self.dept.id, parent_id=parent.id if parent else None, level=level, code=cd,
                name=name or cd, name_key=normalize_name(name) or normalize_name(cd) or cd.lower(),
                path_key=path, source=source,
            )
            self.db.add(o)
            self.db.flush()
            self.by_path[path] = o
            self.added[level] += 1
            if "stub" in source:
                self.stubs[level] += 1
        elif name and o.name == o.code and name != o.code:  # a stub that now has a real name
            o.name, o.name_key = name, normalize_name(name) or o.name_key
        return o


def import_tneb(db: Session, dept: GovernmentDepartment) -> Tree:
    tree = Tree(db, dept)
    src = lambda f: f"tngis_excel:{f}"  # noqa: E731

    regions = {}
    for r in read_rows("TNEB Region Boundary.xlsx"):
        cd = code(r["REGION_ID"])
        regions[cd] = tree.ensure("region", cd, clean_name(r["REGION_NAME"]), None, src("TNEB Region Boundary"))

    circles = {}  # circle code -> office; the circle file is the authority on circle names

    def circle(circle_code, circle_name, region_code, region_name, source):
        cc = code(circle_code)
        if cc in circles:
            return circles[cc]
        rc = code(region_code)
        region = regions.get(rc) or tree.ensure("region", rc, clean_name(region_name), None, source + " (stub)")
        regions[rc] = region
        circles[cc] = tree.ensure("circle", cc, clean_name(circle_name), region, source)
        return circles[cc]

    for r in read_rows("TNEB Circle Boundary.xlsx"):
        circle(r["CIRCLE_CODE"], r["CIRCLE_NAME"], r["REGION_ID"], r["REGION_NAME"], src("TNEB Circle Boundary"))

    divisions = {}

    def division(div_code, div_name, circle_code, circle_name, region_code, region_name, source):
        dc = code(div_code)
        if dc in divisions:
            return divisions[dc]
        parent = circle(circle_code, circle_name, region_code, region_name, source + " (stub)")
        divisions[dc] = tree.ensure("division", dc, clean_name(div_name), parent, source)
        return divisions[dc]

    for r in read_rows("TNEB Division Boundary.xlsx"):
        division(r["DIVISION_CODE"], r["DIVISION_NAME"], r["CIRCLE_CODE"], r["CIRCLE_NAME"], r["REGION_ID"], r["REGION_NAME"],
                 src("TNEB Division Boundary"))

    subdivisions = {}

    def subdivision(sub_code, sub_name, div_code, div_name, circle_code, circle_name, region_code, region_name, source):
        sc = code(sub_code)
        if sc in subdivisions:
            return subdivisions[sc]
        parent = division(div_code, div_name, circle_code, circle_name, region_code, region_name, source + " (stub)")
        subdivisions[sc] = tree.ensure("subdivision", sc, clean_name(sub_name), parent, source)
        return subdivisions[sc]

    for r in read_rows("TNEB Subdivision Boundary.xlsx"):
        subdivision(r["SUBDIVISION_CODE"], r["SUBDIVISION_NAME"], r["DIVISION_CODE"], r["DIVISION_NAME"], r["CIRCLE_CODE"],
                    r["CIRCLE_NAME"], r["REGION_ID"], r["REGION_NAME"], src("TNEB Subdivision Boundary"))

    for r in read_rows("TNEB Section Boundary.xlsx"):
        parent = subdivision(
            r["SUBDIVISION_CODE"], r["SUBDIVISION_NAME"], r["DIVISION_CODE"], r["DIVISION_NAME"], r["CIRCLE_CODE"],
            r["CIRCLE_NAME"], r["REGION_CODE"], r["REGION_NAME"], src("TNEB Section Boundary"),
        )
        tree.ensure("section", code(r["SECTION_CODE"]), clean_name(r["SECTION_NAME"]), parent, src("TNEB Section Boundary"))
    return tree


def import_places(db: Session) -> Counter:
    """Town panchayat and panchayat village names, each with its government code."""
    tn = db.execute(select(StateUT).where(StateUT.name == "Tamil Nadu")).scalar_one_or_none()
    districts = []
    if tn:
        districts = db.execute(select(District).where(District.state_id == tn.id)).scalars().all()
    dist_by_key = {normalize_name(d.name): d.id for d in districts}
    # Spellings the lists use that differ from the district master.
    dist_by_key.update({"KANCHEEPURAM": dist_by_key.get("KANCHIPURAM"), "TIRUVALLUR": dist_by_key.get("THIRUVALLUR") or dist_by_key.get("TIRUVALLUR")})

    existing = {(p.kind, p.code): p for p in db.execute(select(Place)).scalars()}
    added = Counter()

    def add(kind, cd, code_type, name, block, district, source):
        cd = code(cd)
        if not cd or not name or (kind, cd) in existing:
            return
        dkey = normalize_name(district)
        p = Place(
            kind=kind, code=cd, code_type=code_type, name=clean_name(name), name_key=normalize_name(name),
            block_name=clean_name(block) or None, district_name=clean_name(district) or None,
            district_key=dkey or None, district_id=dist_by_key.get(dkey), source=source,
        )
        if not p.name_key:
            return
        db.add(p)
        existing[(kind, cd)] = p
        added[kind] += 1

    for r in read_rows("Town Panchayat.xlsx"):
        add("town_panchayat", r.get("CENSUS_COD") or r.get("CEN_VILL_C"), "census", r.get("NAME") or r.get("P_NAME_RD"),
            r.get("B_NAME"), r.get("DIST_NAME"), "tngis_excel:Town Panchayat")
    for r in read_rows("Panchayat Village Boundary.xlsx"):
        add("panchayat_village", r.get("VILLAGE_LGD_CODE"), "lgd", r.get("VILLAGE_NAME"), r.get("BLOCK_NAME"),
            r.get("DISTRICT_NAME"), "tngis_excel:Panchayat Village Boundary")
    return added


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="save to the database (default is a dry run)")
    args = ap.parse_args()

    print(f"Database: {describe_database()}")
    db = SessionLocal()
    try:
        dept = db.execute(select(GovernmentDepartment).where(GovernmentDepartment.code == DEPT_CODE)).scalar_one_or_none()
        if dept is None:
            dept = GovernmentDepartment(
                code=DEPT_CODE, name="Electricity Distribution (TNEB / TNPDCL)",
                description="Office tree imported from TNGIS TNEB boundary lists. Operating organisation to be confirmed.",
            )
            db.add(dept)
            db.flush()
        tree = import_tneb(db, dept)
        places = import_places(db)
        print("Offices to add:", dict(tree.added), "| of which stubs:", dict(tree.stubs))
        print("Places to add: ", dict(places))
        if not args.apply:
            db.rollback()
            print("Dry run: nothing saved. Add --apply to save.")
            return 0
        if not confirm("Save these records to the database above?"):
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
