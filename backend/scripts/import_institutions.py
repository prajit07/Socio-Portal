"""Load the college registry (public data in data/institutions) into `universities`.

    python scripts/import_institutions.py                 # Tamil Nadu DCE list + Hipo India universities
    python scripts/import_institutions.py --csv f.csv --source aishe   # more data, columns: name,state,district,type,aishe_code,domains,website

Safe to run again: a college that is already there (same name and district) is updated, not added twice.
Colleges are only registry entries; nobody is "head" of one until they sign up and prove their e-mail.
"""
import argparse
import csv
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text  # noqa: E402

from app.core.database import SessionLocal  # noqa: E402
from app.models.org import University  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data" / "institutions"
TN = "Tamil Nadu"
TN_DISTRICTS = {d.lower() for d in (
    "Ariyalur Chengalpattu Chennai Coimbatore Cuddalore Dharmapuri Dindigul Erode Kallakurichi Kancheepuram Kanchipuram Karur Krishnagiri "
    "Madurai Mayiladuthurai Nagapattinam Kanyakumari Namakkal Perambalur Pudukkottai Ramanathapuram Ranipet Salem Sivaganga Tenkasi "
    "Thanjavur Theni Thiruvallur Thiruvarur Thoothukudi Tiruchirappalli Tirunelveli Tirupathur Tiruppur Tiruvannamalai Vellore "
    "Villupuram Virudhunagar Nilgiris Trichy Tuticorin Thirunelveli Tiruvarur Thiruvannamalai Tirupattur"
).split()}


def key(name: str, district: str = "") -> str:
    n = re.sub(r"[^a-z0-9]+", "", (name or "").lower())
    return f"{n[:120]}|{re.sub(r'[^a-z]+', '', (district or '').lower())}"


def clean(name: str) -> str:
    name = re.sub(r"\s+", " ", name or "").strip()
    name = re.sub(r"\s*,\s*,+", ",", name)
    name = re.sub(r"\.\s*,", ",", name)
    return name[:200]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv")
    ap.add_argument("--source", default="manual")
    args = ap.parse_args()
    db = SessionLocal()
    try:
        existing = {}
        for u in db.execute(select(University)).scalars():
            existing.setdefault(key(u.name, u.district or ""), u)
            existing.setdefault(key(u.name), u)
        added = updated = 0

        def upsert(name, state, district, typ, source, code=None, domains=None, website=None):
            nonlocal added, updated
            name = clean(name)
            if not name:
                return
            u = existing.get(key(name, district or ""))
            if u is None:
                by_name = existing.get(key(name))
                # The same name in another district is another college.
                if by_name is not None and (not by_name.district or not district or by_name.district.lower() == district.lower()):
                    u = by_name
            doms = [d.strip().lower() for d in (domains or []) if d.strip()]
            if u is None:
                u = University(name=name, state=state or None, district=district or None, source=source, institution_type=typ or None,
                               aishe_code=code or None, domains=doms or None, website=website or None, verification_status="unclaimed")
                db.add(u)
                existing[key(name, district or "")] = u
                added += 1
            else:
                u.state = u.state or state or None
                u.district = u.district or district or None
                u.institution_type = u.institution_type or typ or None
                u.aishe_code = u.aishe_code or code or None
                u.website = u.website or website or None
                if doms:
                    u.domains = sorted(set(u.domains or []) | set(doms))
                u.source = u.source or source
                updated += 1

        if args.csv:
            with open(args.csv, encoding="utf-8-sig", newline="") as f:
                for r in csv.DictReader(f):
                    upsert(r.get("name"), r.get("state"), r.get("district"), r.get("type"), args.source,
                           r.get("aishe_code"), (r.get("domains") or "").split(";"), r.get("website"))
        else:
            with open(DATA / "hipo_india_universities.csv", encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    upsert(r["name"], r["state"], "", "University / College", "hipo", None, r["domains"].split(";"), r["website"])
            with open(DATA / "tn_dce_colleges.csv", encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    upsert(r["name"], TN, r["district"], r["type"], "dce")
        db.flush()
        # Older rows have a district but no state: name Tamil Nadu where the district only exists there.
        tagged = 0
        for u in db.execute(select(University).where(University.state.is_(None), University.district.is_not(None))).scalars():
            if (u.district or "").strip().lower() in TN_DISTRICTS:
                u.state, tagged = TN, tagged + 1
        # Names typed in by students through the old "add my college" box: not registry entries.
        hidden = db.execute(text(
            "UPDATE universities SET source = 'suggested' WHERE source IS NULL AND district IS NULL AND address IS NULL "
            "AND state IS NULL AND verification_status = 'unclaimed'"
        )).rowcount
        db.commit()
        print({"added": added, "updated": updated, "state_set_from_district": tagged, "student_typed_rows_hidden": hidden})
    finally:
        db.close()


if __name__ == "__main__":
    main()
