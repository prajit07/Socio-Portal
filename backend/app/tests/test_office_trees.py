"""Municipal corporations, the district safety net and forwarding from the district office."""
from sqlalchemy import select

from app.models.gov_org import ComplaintAssignment, DepartmentOffice, GovernmentDepartment
from app.models.jurisdiction import District
from app.models.problem import Problem
from app.services import geocoding_service, grievance_routing as gr
from app.services.office_trees import CORPORATION_DEPT, DISTRICT_DEPT, build
from app.tests.test_panchayat_scope import Local
from app.tests.test_whatsapp import bot_secret, report  # noqa: F401  (bot_secret: autouse fixture)

CHENNAI_OSM = {"display_name": "Villivakkam, Chennai, Tamil Nadu",
               "address": {"suburb": "Villivakkam", "city": "Chennai", "state_district": "Chennai", "state": "Tamil Nadu"}}


def _setup(world):
    local = Local(world)
    chennai = District(state_id=local.tn.id, name="Chennai", code="chennai", number_in_state=9)
    world.db.add(chennai)
    world.db.commit()
    result = build(world.db.connection())
    world.db.commit()
    local.d["Chennai"] = chennai
    return local, result


def _office(world, dept_code, level, name=None, district=None):
    q = (select(DepartmentOffice).join(GovernmentDepartment, GovernmentDepartment.id == DepartmentOffice.department_id)
         .where(GovernmentDepartment.code == dept_code, DepartmentOffice.level == level))
    if name:
        q = q.where(DepartmentOffice.name == name)
    if district:
        q = q.where(DepartmentOffice.district_id == district.id)
    return world.db.execute(q).scalars().first()


def _route(world, problem_id, category="water_sanitation"):
    world.db.expire_all()
    p = world.db.get(Problem, problem_id)
    p.ai_category = category
    a = gr.route_problem(world.db, p, force=True)
    world.db.commit()
    return a


def test_build_makes_corporations_zones_and_collectorates_once(world):
    local, first = _setup(world)
    chennai = _office(world, CORPORATION_DEPT, "corporation", "Chennai")
    assert chennai is not None and chennai.district_id == local.d["Chennai"].id
    zones = world.db.execute(select(DepartmentOffice).where(DepartmentOffice.parent_id == chennai.id)).scalars().all()
    assert len(zones) == 15 and "Anna Nagar" in {z.name for z in zones}
    for name in ("Tiruvallur", "Sivaganga", "Idukki", "Chennai"):
        assert _office(world, DISTRICT_DEPT, "district", district=local.d[name]) is not None
    assert all(o.verification_status == "unverified" for o in world.db.query(DepartmentOffice).filter(
        DepartmentOffice.source == "curated:urban_bodies"))
    again = build(world.db.connection())
    assert again["district_offices_added"] == 0 and again["corporation_offices_added"] == 0


def test_villivakkam_pin_goes_to_chennai_corporation(world, monkeypatch):
    _setup(world)
    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: CHENNAI_OSM)
    r = report(world, title="Pothole in Villivakkam market", latitude=13.108, longitude=80.205, address="Villivakkam market",
               description="A deep pothole near the market entrance is causing accidents every day.")
    a = _route(world, r.json()["id"])
    assert world.db.get(DepartmentOffice, a.office_id).name == "Chennai"
    assert world.db.get(GovernmentDepartment, a.department_id).code == CORPORATION_DEPT


def test_typed_only_address_is_found_on_the_map_then_routed(world, monkeypatch):
    _setup(world)
    looked = []
    monkeypatch.setattr(geocoding_service, "geocode", lambda q: looked.append(q) or (13.108, 80.205))
    monkeypatch.setattr(gr, "reverse_osm", lambda lat, lng, *a, **k: CHENNAI_OSM if lat is not None else None)
    r = report(world, title="Pothole in Villivakkam market", latitude=None, longitude=None, address="Villivakkam market",
               description="A deep pothole near the market entrance is causing accidents every day.")
    a = _route(world, r.json()["id"])
    assert looked and world.db.get(DepartmentOffice, a.office_id).name == "Chennai"
    assert world.db.get(Problem, r.json()["id"]).latitude == 13.108


def test_unmatched_goes_to_the_district_office_who_forwards_it(world, monkeypatch):
    local, _ = _setup(world)
    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: None)
    collector_office = _office(world, DISTRICT_DEPT, "district", district=local.d["Sivaganga"])
    local.o["COLL"] = collector_office
    collector = local.officer("COLL", "sivaganga_collector")
    r = report(world, title="No water in the street", latitude=None, longitude=None, address="Nowhereville, Sivaganga",
               description="There has been no water in the street taps for five days now.")
    a = _route(world, r.json()["id"])
    assert a.office_id == collector_office.id and a.method == "district_fallback" and a.status == "ASSIGNED"

    pid = r.json()["id"]
    detail = collector("GET", f"/officer/grievances/{pid}", 200).json()
    assert detail["can_forward"] and "no local office matched" in detail["fallback_reason"]
    opts = collector("GET", f"/officer/grievances/{pid}/forward-options", 200).json()["items"]
    names = {o["name"] for o in opts}
    assert {"Kudiyanallur", "Arasur"} <= names and "Minjur" not in names  # only this district's offices
    collector("POST", f"/officer/grievances/{pid}/forward", 422, json={"office_id": local.o["TP1"].id})  # other district
    collector("POST", f"/officer/grievances/{pid}/forward", 200, json={"office_id": local.o["V2"].id, "note": "Arasur area"})
    world.db.expire_all()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == pid)).scalar_one()
    assert a.office_id == local.o["V2"].id and world.db.get(GovernmentDepartment, a.department_id).code == "PANCHAYAT"
    collector("POST", f"/officer/grievances/{pid}/forward", 404, json={"office_id": local.o["V1"].id})  # no longer theirs


def test_panchayat_complaints_cannot_be_forwarded(world, monkeypatch):
    local, _ = _setup(world)
    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: None)
    president = local.officer("V1", "pres")
    r = report(world, title="No water in the street", latitude=None, longitude=None, address="Kudiyanallur, Sivaganga",
               description="There has been no water in the street taps for five days now.")
    a = _route(world, r.json()["id"])
    assert a.office_id == local.o["V1"].id
    assert president("GET", f"/officer/grievances/{a.problem_id}", 200).json()["can_forward"] is False
    president("POST", f"/officer/grievances/{a.problem_id}/forward", 409, json={"office_id": local.o["V2"].id})


def test_hourly_reroute_picks_up_stuck_complaints(world, monkeypatch):
    from app.tests.test_whatsapp import signed

    local = Local(world)
    chennai = District(state_id=local.tn.id, name="Chennai", code="chennai", number_in_state=9)
    world.db.add(chennai)
    world.db.commit()
    monkeypatch.setattr(gr, "reverse_osm", lambda *a, **k: CHENNAI_OSM)
    r = report(world, title="Pothole in Villivakkam market", latitude=13.108, longitude=80.205, address="Villivakkam market",
               description="A deep pothole near the market entrance is causing accidents every day.")
    a = _route(world, r.json()["id"])
    assert a.office_id is None and a.status == "PENDING_OFFICE_MAPPING"  # before the new offices exist
    out = signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()  # builds the trees itself
    assert (out["tried"], out["routed"]) == (1, 1) and out["built"]["corporation_offices_added"] > 0
    assert "built" not in signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()  # only once
    world.db.expire_all()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == r.json()["id"])).scalar_one()
    assert a.status == "PENDING_OFFICER_MAPPING"  # Chennai has no login yet

    # A login for Chennai Corporation is made later: the hourly call hands the complaint to it.
    local.o["CHN"] = world.db.get(DepartmentOffice, a.office_id)
    commissioner = local.officer("CHN", "chennai_commissioner")
    from app.models.gov_org import OfficerAccessGrant

    world.db.query(OfficerAccessGrant).delete()  # as if made before the corporation level had permissions
    world.db.commit()
    out = signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()
    assert out["adopted"] == 1
    world.db.expire_all()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == r.json()["id"])).scalar_one()
    assert a.status == "ASSIGNED" and a.officer_id
    commissioner("POST", f"/officer/grievances/{a.problem_id}/accept", 200)
    world.db.expire_all()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == r.json()["id"])).scalar_one()
    assert world.db.get(DepartmentOffice, a.office_id).name == "Chennai"


KUPPAM = dict(title="Public toilet in disrepair in an unlisted hamlet near Sivaganga", latitude=None, longitude=None,
              address="Kuppam Colony, near Sivaganga",
              description="The community toilet in our small hamlet has no water and broken doors.")
CHENNAI_KUPPAM_OSM = {"display_name": "Kuppam Colony, Taramani, Chennai, Tamil Nadu",
                      "address": {"suburb": "Kuppam Colony", "city": "Chennai", "state_district": "Chennai", "state": "Tamil Nadu"}}


def test_same_named_place_in_another_district_is_not_used(world, monkeypatch):
    local, _ = _setup(world)
    monkeypatch.setattr(geocoding_service, "geocode", lambda q: (12.9695, 80.2602))  # the Kuppam Colony in Chennai
    monkeypatch.setattr(gr, "reverse_osm", lambda lat, lng, *a, **k: CHENNAI_KUPPAM_OSM if lat is not None else None)
    r = report(world, **KUPPAM)
    a = _route(world, r.json()["id"])
    office = world.db.get(DepartmentOffice, a.office_id)
    assert office.level == "district" and office.district_id == local.d["Sivaganga"].id  # the Sivaganga district office
    assert world.db.get(Problem, r.json()["id"]).latitude is None  # no wrong pin on the map


def test_misplaced_complaints_are_repaired(world, monkeypatch):
    from app.tests.test_whatsapp import signed

    local, _ = _setup(world)
    monkeypatch.setattr(gr, "reverse_osm", lambda lat, lng, *a, **k: CHENNAI_KUPPAM_OSM if lat is not None else None)
    r = report(world, **KUPPAM)
    pid = r.json()["id"]
    _route(world, pid)
    # As the earlier version left it: sent to Chennai Corporation from the Chennai point.
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == pid)).scalar_one()
    chennai = _office(world, CORPORATION_DEPT, "corporation", "Chennai")
    p = world.db.get(Problem, pid)
    p.latitude, p.longitude = 12.9695, 80.2602
    a.office_id, a.district_id, a.status = chennai.id, local.d["Chennai"].id, "PENDING_OFFICER_MAPPING"
    a.department_id, a.evidence = chennai.department_id, {"located_from": "typed address"}
    world.db.commit()

    assert signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()["repaired"] == 1
    world.db.expire_all()
    a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == pid)).scalar_one()
    assert world.db.get(DepartmentOffice, a.office_id).district_id == local.d["Sivaganga"].id
    assert world.db.get(Problem, pid).latitude is None
    assert signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()["repaired"] == 0  # once


def test_wrong_pin_from_map_fill_in_is_repaired_but_shared_pins_are_kept(world, monkeypatch):
    from app.tests.test_whatsapp import signed

    local, _ = _setup(world)
    monkeypatch.setattr(geocoding_service, "geocode", lambda q: (12.9695, 80.2602))  # Kuppam Colony, Chennai
    monkeypatch.setattr(gr, "reverse_osm", lambda lat, lng, *a, **k: CHENNAI_KUPPAM_OSM if lat is not None else None)
    chennai = _office(world, CORPORATION_DEPT, "corporation", "Chennai")
    ids = []
    for point in ((12.9695, 80.2602), (13.11, 80.21)):  # the fill-in's wrong pin / a pin the citizen shared
        r = report(world, **KUPPAM)
        pid = r.json()["id"]
        _route(world, pid)
        p = world.db.get(Problem, pid)
        p.latitude, p.longitude = point
        a = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == pid)).scalar_one()
        a.office_id, a.district_id, a.status = chennai.id, local.d["Chennai"].id, "ASSIGNED"
        a.department_id, a.evidence = chennai.department_id, {"reason": "matched by the pin"}
        world.db.commit()
        ids.append(pid)
    assert signed(world, "POST", "/whatsapp/maintenance/reroute-pending").json()["repaired"] == 1
    world.db.expire_all()
    fixed = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == ids[0])).scalar_one()
    kept = world.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == ids[1])).scalar_one()
    assert world.db.get(DepartmentOffice, fixed.office_id).district_id == local.d["Sivaganga"].id
    assert kept.office_id == chennai.id and world.db.get(Problem, ids[1]).latitude == 13.11
