"""Name matching from a place to a department office. Uses a tiny made-up tree."""
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base
import app.models  # noqa: F401
from app.models.gov_org import DepartmentOffice, GovernmentDepartment, OfficeLocationRule
from app.services.location_matching import (
    Candidate, LocationNames, name_score, names_from_osm, names_from_typed, normalize_name, resolve_office,
    skeleton,
)


def test_normalize_drops_area_words_and_brackets():
    assert normalize_name("Nangavaram (TP)") == "NANGAVARAM"
    assert normalize_name("Ponneri Taluk") == "PONNERI"
    assert normalize_name("EAST/TIRUVALLUR") == "TIRUVALLUR"
    assert normalize_name("") == ""


@pytest.mark.parametrize("a,b", [
    ("Thiruvallur", "Tiruvallur"),
    ("Gummidipoondi", "Gummidipundi"),
    ("Kancheepuram", "Kanchipuram"),
])
def test_spelling_variants_match(a, b):
    assert name_score(a, b) >= 0.88


def test_different_places_do_not_match():
    assert name_score("Ponneri", "Panjetty") < 0.88
    assert name_score("Tiruvallur", "Tirunelveli") < 0.88


def test_osm_fields_become_candidates():
    ln = names_from_osm({"suburb": "Chinnakavanam", "town": "Ponneri", "county": "Ponneri", "state_district": "Thiruvallur"})
    assert [c.source for c in ln.candidates] == ["osm_local", "osm_local", "osm_taluk"]
    assert ln.district_hint == "Thiruvallur"


def test_typed_address_gives_whole_parts_and_words():
    texts = [c.text for c in names_from_typed("12 Main Road, Panjetty Ponneri")]
    assert "Panjetty Ponneri" in texts and "Panjetty" in texts and "Ponneri" in texts


@pytest.fixture()
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    dept = GovernmentDepartment(code="ELECTRICITY", name="Electricity")
    session.add(dept)
    session.flush()

    def office(level, code, name, parent=None):
        path = f"{parent.path_key}/{code}" if parent else f"E/{code}"
        o = DepartmentOffice(department_id=dept.id, parent_id=parent.id if parent else None, level=level, code=code,
                             name=name, name_key=normalize_name(name) or code, path_key=path, source="test")
        session.add(o)
        session.flush()
        return o

    region = office("region", "01", "CHENNAI NORTH")
    circle = office("circle", "0404", "NORTH", region)
    ponneri = office("division", "PONN", "PONNERI", circle)
    office("subdivision", "PONN1", "PONNERI EAST", ponneri)
    office("subdivision", "PONN2", "PONNERI WEST", ponneri)
    office("subdivision", "PONN4", "GUMMIDIPOONDI", ponneri)
    tvl_circle = office("circle", "0410", "KANCHIPURAM", region)
    tvl = office("division", "4104", "TIRUVALLUR", tvl_circle)
    office("subdivision", "41041", "EAST/TIRUVALLUR", tvl)
    session.commit()
    yield session
    session.close()


def test_one_matching_subdivision_is_chosen(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Gummidipoondi", "osm_local", 1.0)]))
    assert r.status == "matched" and r.office.code == "PONN4"


def test_east_and_west_resolve_to_their_division(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Ponneri", "osm_local", 1.0)]))
    assert r.status == "matched" and r.office.level == "division" and r.office.code == "PONN"


def test_sibling_division_is_not_chosen(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Tiruvallur", "osm_local", 1.0)]))
    assert r.office.code == "4104"  # not PONN


def test_spread_over_divisions_goes_to_review(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Ponneri", "typed", 1.0), Candidate("Tiruvallur", "typed", 1.0)]))
    assert r.status == "ambiguous" and r.office is None


def test_unknown_place_goes_to_review(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Madurai", "osm_local", 1.0)]))
    assert r.status == "unmatched" and r.office is None


def test_circle_and_region_names_are_never_a_locality(db):
    r = resolve_office(db, "ELECTRICITY", LocationNames([Candidate("Kanchipuram", "osm_local", 1.0)]))
    assert r.office is None


def test_verified_rule_wins_and_proposed_rule_is_ignored(db):
    dept = db.query(GovernmentDepartment).one()
    east = db.query(DepartmentOffice).filter_by(code="PONN1").one()
    rule = OfficeLocationRule(department_id=dept.id, office_id=east.id, match_key="CHINNAKAVANAM", status="proposed")
    db.add(rule)
    db.commit()
    names = LocationNames([Candidate("Chinnakavanam", "osm_local", 1.0)])
    assert resolve_office(db, "ELECTRICITY", names).office is None  # proposed only: not used
    rule.status = "verified"
    db.commit()
    r = resolve_office(db, "ELECTRICITY", names)
    assert r.method == "verified_rule" and r.office.code == "PONN1"


def test_unknown_department_is_reported(db):
    r = resolve_office(db, "WATER", LocationNames([Candidate("Ponneri", "typed", 1.0)]))
    assert r.status == "unmatched"
