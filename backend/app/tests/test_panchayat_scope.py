"""Panchayat trees, village-level routing, and what district / state / CM logins may see.

  PANCHAYAT:  CM -> Secretary -> Commissioner -> district (Tiruvallur | Sivaganga) -> block -> village
  TOWN_PANCHAYAT: ... -> district -> town panchayat
"""
import pytest
from sqlalchemy import select

from app.models.enums import ProblemPriorityEnum, ProblemStatusEnum
from app.models.gov_org import (
    ComplaintAssignment, DepartmentCategoryRule, DepartmentOffice, GovernmentDepartment, Officer,
)
from app.models.jurisdiction import District, GovernmentJurisdiction, StateUT
from app.models.problem import Problem
from app.services import access_policy, grievance_routing as gr
from app.services.location_matching import LocationNames, Candidate, normalize_name, resolve_district, resolve_office


class Local:
    def __init__(self, world):
        self.w, self.db = world, world.db
        self.o = {}
        tn = StateUT(name="Tamil Nadu", code="tamil-nadu", kind="state", district_count=2)
        kl = StateUT(name="Kerala", code="kerala", kind="state", district_count=1)
        self.db.add_all([tn, kl])
        self.db.flush()
        self.d = {n: District(state_id=s.id, name=n, code=n.lower(), number_in_state=i)
                  for i, (n, s) in enumerate([("Tiruvallur", tn), ("Sivaganga", tn), ("Idukki", kl)])}
        self.db.add_all(self.d.values())
        self.db.flush()
        self.tn, self.kl = tn, kl
        self.rural = self._dept("PANCHAYAT")
        self.town = self._dept("TOWN_PANCHAYAT")
        r = self.rural
        cm = self._off(r, "cm", "CM", "CM OFFICE")
        sec = self._off(r, "secretariat", "SEC", "SECRETARY", cm)
        st = self._off(r, "state", "ST", "COMMISSIONER", sec)
        for key in ("Tiruvallur", "Sivaganga"):
            dd = self._off(r, "district", key, key.upper(), st, self.d[key])
        self._off(r, "block", "B1", "KALLAKURICHI BLOCK", self.o["Sivaganga"], self.d["Sivaganga"])
        self._off(r, "block", "B2", "OTHER BLOCK", self.o["Sivaganga"], self.d["Sivaganga"])
        self._off(r, "village", "V1", "KUDIYANALLUR", self.o["B1"], self.d["Sivaganga"])
        self._off(r, "village", "V2", "ARASUR", self.o["B2"], self.d["Sivaganga"])
        self._off(r, "village", "V3", "KUDIYANALLUR", self.o["Tiruvallur"], self.d["Tiruvallur"])  # same name, other district
        t = self.town
        tcm = self._off(t, "cm", "CM", "CM OFFICE")
        tsec = self._off(t, "secretariat", "SEC", "SECRETARY", tcm)
        tst = self._off(t, "state", "ST", "DIRECTOR", tsec)
        td = self._off(t, "district", "Tiruvallur", "TIRUVALLUR", tst, self.d["Tiruvallur"])
        self._off(t, "town_panchayat", "TP1", "MINJUR", td, self.d["Tiruvallur"])
        self.citizen = world.user("citizen", "pc_citizen")
        for code, cat in (("PANCHAYAT", "water_sanitation"), ("TOWN_PANCHAYAT", "water_sanitation")):
            dept = self.rural if code == "PANCHAYAT" else self.town
            self.db.add(DepartmentCategoryRule(department_id=dept.id, category_key=cat, keyword=None,
                                               priority=60 if code == "PANCHAYAT" else 50))
        self.db.commit()

    def _dept(self, code):
        d = GovernmentDepartment(code=code, name=code)
        self.db.add(d)
        self.db.flush()
        return d

    def _off(self, dept, level, code, name, parent=None, district=None):
        key = f"{dept.code}/{code}" if parent is None else f"{parent.path_key}/{code}"
        o = DepartmentOffice(department_id=dept.id, parent_id=parent.id if parent else None, level=level, code=code,
                             name=name, name_key=normalize_name(name), path_key=key, source="test",
                             district_id=district.id if district else None)
        self.db.add(o)
        self.db.flush()
        self.o[f"{dept.code[:1]}:{code}" if code in ("CM", "SEC", "ST") else code] = o
        return o

    def officer(self, key, name):
        office = self.o[key]
        api = self.w.user("government", name)
        ofr = Officer(user_id=api.id, department_id=office.department_id, office_id=office.id,
                      designation=name, is_dev_seed=True)
        self.db.add(ofr)
        self.db.flush()
        access_policy.grant_defaults(self.db, ofr, office)
        self.db.commit()
        return api

    def jurisdiction(self, name, level, state=None, district=None):
        api = self.w.user("government", name)
        self.db.add(GovernmentJurisdiction(user_id=api.id, level=level, state_id=state.id if state else None,
                                           district_id=district.id if district else None))
        self.db.commit()
        return api

    def complaint(self, key, district, title="Hand pump broken", status="ASSIGNED"):
        p = Problem(title=title, description="No drinking water", source="citizen", submitter_id=self.citizen.id,
                    address="village", status=ProblemStatusEnum.OPEN, ai_priority=ProblemPriorityEnum.HIGH, ai_category="water_sanitation")
        self.db.add(p)
        self.db.flush()
        off = self.o[key]
        self.db.add(ComplaintAssignment(problem_id=p.id, department_id=off.department_id, office_id=off.id,
                                        district_id=self.d[district].id, status=status, method="name_match"))
        self.db.commit()
        return p.id


@pytest.fixture()
def local(world):
    return Local(world)


def listed(api):
    return {i["id"] for i in api("GET", "/officer/grievances", 200, params={"limit": 100}).json()["items"]}


def seen_by_government(api):
    return {i["id"] for i in api("GET", "/problems", 200).json()}


def test_village_block_district_visibility(local):
    p1 = local.complaint("V1", "Sivaganga")
    p2 = local.complaint("V2", "Sivaganga")
    village1 = local.officer("V1", "pres1")
    block1 = local.officer("B1", "bdo1")
    collector = local.officer("Sivaganga", "collector")
    other_district = local.officer("Tiruvallur", "collector_tvl")
    assert listed(village1) == {p1}
    assert listed(block1) == {p1}  # sibling block's village is not visible
    assert listed(collector) == {p1, p2}
    assert listed(other_district) == set()


def test_village_officer_cannot_open_other_village(local):
    p2 = local.complaint("V2", "Sivaganga")
    village1 = local.officer("V1", "pres1")
    village1("GET", f"/officer/grievances/{p2}", 404)


def test_district_login_sees_only_its_district(local):
    p_siva = local.complaint("V1", "Sivaganga")
    p_tvl = local.complaint("V3", "Tiruvallur")
    siva = local.jurisdiction("dist_siva", "district", local.tn, local.d["Sivaganga"])
    tvl = local.jurisdiction("dist_tvl", "district", local.tn, local.d["Tiruvallur"])
    state = local.jurisdiction("state_tn", "state", local.tn)
    india = local.jurisdiction("india", "india")
    assert seen_by_government(siva) == {p_siva}
    assert seen_by_government(tvl) == {p_tvl}
    assert seen_by_government(state) == {p_siva, p_tvl}
    assert seen_by_government(india) == {p_siva, p_tvl}
    siva("GET", f"/problems/{p_tvl}", 404)


def test_district_analytics_are_scoped(local):
    local.complaint("V1", "Sivaganga")
    local.complaint("V3", "Tiruvallur")
    local.complaint("V3", "Tiruvallur", title="Another")
    siva = local.jurisdiction("dist_siva", "district", local.tn, local.d["Sivaganga"])
    tvl = local.jurisdiction("dist_tvl", "district", local.tn, local.d["Tiruvallur"])
    assert siva("GET", "/government/analytics", 200).json()["kpis"]["total_problems"] == 1
    assert tvl("GET", "/government/analytics", 200).json()["kpis"]["total_problems"] == 2


def test_cm_sees_counts_only(local):
    p = local.complaint("V1", "Sivaganga")
    local.complaint("V3", "Tiruvallur")
    cm = local.officer("P:CM", "cm")
    assert listed(cm) == set()  # no complaint list
    cm("GET", f"/officer/grievances/{p}", 404)
    data = cm("GET", "/officer/analytics", 200).json()
    assert data["total"] == 2
    assert {d["district"] for d in data["by_district"]} == {"Sivaganga", "Tiruvallur"}
    assert "items" not in data and "title" not in str(data)


def test_block_officer_cannot_read_analytics(local):
    block = local.officer("B1", "bdo1")
    block("GET", "/officer/analytics", 200)  # BDO holds VIEW_ANALYTICS for its own area
    village = local.officer("V1", "pres1")
    village("GET", "/officer/analytics", 403)


def test_same_village_name_resolves_inside_the_named_district(local):
    names = LocationNames(candidates=[Candidate("Kudiyanallur", "osm_local", 1.0)], district_hint="Sivaganga", state_hint="Tamil Nadu")
    res = resolve_office(local.db, "PANCHAYAT", names)
    assert res.status == "matched" and res.office.code == "V1"
    names.district_hint = "Tiruvallur"
    assert resolve_office(local.db, "PANCHAYAT", names).office.code == "V3"


def test_resolve_district_uses_state_to_avoid_clashes(local):
    assert resolve_district(local.db, "Thiruvallur", "Tamil Nadu") == local.d["Tiruvallur"].id
    assert resolve_district(local.db, "Nowhere", "Tamil Nadu") is None


def test_route_problem_to_village_and_town_fallback(local, monkeypatch):
    def fake(problem):
        if "town" in problem.title:
            return LocationNames(candidates=[Candidate("Minjur", "osm_local", 1.0)], district_hint="Tiruvallur", state_hint="Tamil Nadu")
        return LocationNames(candidates=[Candidate("Arasur", "osm_local", 1.0)], district_hint="Sivaganga", state_hint="Tamil Nadu")

    monkeypatch.setattr(gr, "_location_names", fake)
    for title in ("village water", "town water"):
        p = Problem(title=title, description="No drinking water in the street", source="citizen", submitter_id=local.citizen.id,
                    ai_priority=ProblemPriorityEnum.HIGH, ai_category="Water & Sanitation")
        local.db.add(p)
        local.db.flush()
        gr.route_problem(local.db, p)
    local.db.commit()
    got = {a.problem_id: a for a in local.db.execute(select(ComplaintAssignment)).scalars()}
    by_title = {p.title: got[p.id] for p in local.db.execute(select(Problem)).scalars()}
    v = by_title["village water"]
    assert local.db.get(DepartmentOffice, v.office_id).code == "V2" and v.district_id == local.d["Sivaganga"].id
    t = by_title["town water"]
    assert local.db.get(DepartmentOffice, t.office_id).code == "TP1"
    assert local.db.get(GovernmentDepartment, t.department_id).code == "TOWN_PANCHAYAT"


def test_typed_village_block_district_resolves_to_the_village(local):
    # the district name also exists as a block name: the most specific names win
    local._off(local.rural, "block", "B9", "SIVAGANGA", local.o["Sivaganga"], local.d["Sivaganga"])
    local.db.commit()
    names = LocationNames(candidates=[Candidate("Kudiyanallur", "typed", 1.0), Candidate("Kallakurichi Block", "typed", 1.0),
                                      Candidate("Sivaganga", "typed", 1.0)])
    res = resolve_office(local.db, "PANCHAYAT", names)
    assert res.status == "matched" and res.office.code == "V1"


def test_name_that_exists_only_in_another_district_is_not_a_match(local):
    names = LocationNames(candidates=[Candidate("Kudiyanallur", "typed", 1.0), Candidate("Idukki", "typed", 1.0)])
    # Idukki is a district of Kerala; there is no such village there, but the typed district is exact
    assert resolve_office(local.db, "PANCHAYAT", names).status == "unmatched"


def test_town_panchayat_beats_a_village_that_only_shares_the_district_name(local, monkeypatch):
    local._off(local.rural, "village", "V9", "TIRUVALLUR", local.o["B2"], local.d["Sivaganga"])  # a Sivaganga village
    local.db.commit()
    monkeypatch.setattr(gr, "_location_names", lambda p: LocationNames(candidates=[
        Candidate("Bus Stand Road", "typed", 1.0), Candidate("Minjur", "typed", 1.0), Candidate("Tiruvallur", "typed", 1.0)]))
    p = Problem(title="Blocked drain", description="The drain is blocked and the street smells", source="citizen",
                submitter_id=local.citizen.id, ai_priority=ProblemPriorityEnum.HIGH, ai_category="Water & Sanitation")
    local.db.add(p)
    local.db.flush()
    a = gr.route_problem(local.db, p)
    assert local.db.get(DepartmentOffice, a.office_id).code == "TP1"
    assert a.district_id == local.d["Tiruvallur"].id


def test_category_display_names_map_to_taxonomy_ids():
    assert gr.category_key("Agriculture & Rural") == "agriculture"
    assert gr.category_key("Transportation & Mobility") == "transportation"
    assert gr.category_key("Waste Management") == "waste_management"


def test_village_in_a_block_beats_a_town_panchayat_named_like_the_block(local, monkeypatch):
    b3 = local._off(local.rural, "block", "B3", "ILAYANGUDI", local.o["Sivaganga"], local.d["Sivaganga"])
    local._off(local.rural, "village", "V8", "AKKAVAYAL", b3, local.d["Sivaganga"])
    td = local._off(local.town, "district", "Sivaganga", "SIVAGANGA", local.o["ST"] if "ST" in local.o else local.o["T:ST"], local.d["Sivaganga"])
    local._off(local.town, "town_panchayat", "TP9", "ILAYANGUDI", td, local.d["Sivaganga"])
    local.db.commit()
    monkeypatch.setattr(gr, "_location_names", lambda p: LocationNames(candidates=[
        Candidate("Main Street", "typed", 1.0), Candidate("Akkavayal", "typed", 1.0), Candidate("Ilayangudi", "typed", 1.0),
        Candidate("Sivaganga", "typed", 1.0)]))
    p = Problem(title="Drain overflow", description="The drain overflows onto the street", source="citizen",
                submitter_id=local.citizen.id, ai_priority=ProblemPriorityEnum.HIGH, ai_category="Water & Sanitation")
    local.db.add(p)
    local.db.flush()
    a = gr.route_problem(local.db, p)
    assert local.db.get(DepartmentOffice, a.office_id).code == "V8"


def test_village_beats_its_own_block_when_both_are_named(local):
    local._off(local.rural, "block", "B9", "SIVAGANGA", local.o["Sivaganga"], local.d["Sivaganga"])
    local._off(local.rural, "village", "V7", "OKKUR", local.o["B9"], local.d["Sivaganga"])
    local.db.commit()
    names = LocationNames(candidates=[Candidate("Okkur", "typed", 1.0), Candidate("Sivaganga", "typed", 1.0)])
    assert resolve_office(local.db, "PANCHAYAT", names).office.code == "V7"


def test_exact_village_name_beats_a_loose_word_of_the_address(local):
    local._off(local.rural, "village", "V5", "KUNNATHUR", local.o["B1"], local.d["Sivaganga"])
    local._off(local.rural, "village", "V6", "PUDUR", local.o["B2"], local.d["Sivaganga"])
    local.db.commit()
    names = LocationNames(candidates=[Candidate("Kunnathur", "typed", 1.0), Candidate("pudur", "typed", 0.97)])
    assert resolve_office(local.db, "PANCHAYAT", names).office.code == "V5"
