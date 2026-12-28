"""Who may see and act on a grievance: office tree, dates, permissions and routing.

The tree below is made up for the tests (real TNEB codes, fake people):

  ELECTRICITY
   Region R1
    Circle NORTH ── Division PONN ── Subdivision PONN1 (Ponneri East)
                                  └─ Subdivision PONN4 (Gummidipoondi) ── Section PONN4A
    Circle KANCH ── Division 4104 ── Subdivision 41041
  WATER (another department)
   Region W1 ── Division WD1
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.models.enums import ProblemPriorityEnum
from app.models.gov_org import (
    ComplaintAssignment, ComplaintAssignmentHistory, DepartmentCategoryRule, DepartmentOffice, GovernmentDepartment,
    Officer,
)
from app.models.problem import Problem
from app.models.routing import Notification
from app.services import access_policy, grievance_routing, location_matching
from app.services.location_matching import normalize_name

TODAY = date.today()


class Grid:
    def __init__(self, world):
        self.w, self.db = world, world.db
        self.dept = self._dept("ELECTRICITY")
        self.water = self._dept("WATER")
        self.o = {}
        self._tree()
        self.officers = {}
        self.citizen = world.user("citizen", "grid_citizen")

    def _dept(self, code):
        d = GovernmentDepartment(code=code, name=code.title())
        self.db.add(d)
        self.db.flush()
        return d

    def _office(self, dept, level, code, name, parent=None):
        path = f"{parent.path_key}/{code}" if parent else f"{dept.code}/{code}"
        off = DepartmentOffice(department_id=dept.id, parent_id=parent.id if parent else None, level=level, code=code,
                               name=name, name_key=normalize_name(name) or code.lower(), path_key=path, source="test")
        self.db.add(off)
        self.db.flush()
        self.o[code] = off
        return off

    def _tree(self):
        e, o = self.dept, self._office
        r1 = o(e, "region", "R1", "REGION ONE")
        north = o(e, "circle", "NORTH", "NORTH CIRCLE", r1)
        ponn = o(e, "division", "PONN", "PONNERI", north)
        o(e, "subdivision", "PONN1", "PONNERI EAST", ponn)
        gum = o(e, "subdivision", "PONN4", "GUMMIDIPOONDI", ponn)
        o(e, "section", "PONN4A", "GUMMIDIPOONDI TOWN", gum)
        kanch = o(e, "circle", "KANCH", "KANCHIPURAM CIRCLE", r1)
        tvl = o(e, "division", "4104", "TIRUVALLUR", kanch)
        o(e, "subdivision", "41041", "EAST TIRUVALLUR", tvl)
        w1 = o(self.water, "region", "W1", "WATER REGION")
        o(self.water, "division", "WD1", "WATER DIVISION", w1)
        self.db.commit()

    def officer(self, code, **fields):
        """A logged-in officer posted at office `code`, with the starting permissions for that level."""
        office = self.o[code]
        api = self.w.user("government", f"off_{code}")
        officer = Officer(user_id=api.id, department_id=office.department_id, office_id=office.id,
                          designation=f"officer {code}", is_dev_seed=True, **fields)
        self.db.add(officer)
        self.db.flush()
        access_policy.grant_defaults(self.db, officer, office)
        self.db.commit()
        self.officers[code] = officer
        return api

    def complaint(self, code, title="No power in our street", status="ASSIGNED", priority=ProblemPriorityEnum.HIGH):
        """A citizen problem already assigned to office `code`."""
        p = Problem(title=title, description="Street has had no electricity for hours", source="citizen",
                    submitter_id=self.citizen.id, address="Main road, Ponneri", ai_priority=priority,
                    ai_category="energy_environment")
        self.db.add(p)
        self.db.flush()
        office = self.o[code]
        a = ComplaintAssignment(problem_id=p.id, department_id=office.department_id, office_id=office.id, status=status,
                                method="name_match", confidence=1.0, assigned_at=grievance_routing._now(),
                                sla_due_at=grievance_routing._now() + timedelta(hours=24))
        self.db.add(a)
        self.db.commit()
        return p.id


@pytest.fixture()
def grid(world):
    return Grid(world)


def listed(api):
    return {i["id"] for i in api("GET", "/officer/grievances", 200, params={"limit": 100}).json()["items"]}


# --- who sees what -------------------------------------------------------------------------

def test_ponneri_ee_sees_ponneri_and_not_tiruvallur(grid):
    ponn, tvl = grid.complaint("PONN"), grid.complaint("4104")
    ee = grid.officer("PONN")
    assert listed(ee) == {ponn}
    ee("GET", f"/officer/grievances/{ponn}", 200)
    ee("GET", f"/officer/grievances/{tvl}", 404)  # same answer as a complaint that does not exist


def test_ee_sees_everything_below_the_division(grid):
    east, gum, section = grid.complaint("PONN1"), grid.complaint("PONN4"), grid.complaint("PONN4A")
    assert listed(grid.officer("PONN")) == {east, gum, section}


def test_sibling_subdivisions_do_not_see_each_other(grid):
    east, gum = grid.complaint("PONN1"), grid.complaint("PONN4")
    assert listed(grid.officer("PONN1")) == {east}
    assert listed(grid.officer("PONN4")) == {gum}


def test_supervisor_sees_descendants_but_not_the_other_circle(grid):
    ponn, tvl = grid.complaint("PONN"), grid.complaint("4104")
    assert listed(grid.officer("NORTH")) == {ponn}
    assert listed(grid.officer("KANCH")) == {tvl}
    assert listed(grid.officer("R1")) == {ponn, tvl}  # the region covers both circles


def test_lower_officer_does_not_inherit_the_parent_level(grid):
    division_level = grid.complaint("PONN")
    aee = grid.officer("PONN1")
    assert division_level not in listed(aee)
    aee("GET", f"/officer/grievances/{division_level}", 404)


def test_other_department_officers_see_nothing(grid):
    grid.complaint("PONN")
    assert listed(grid.officer("WD1")) == set()


def test_officer_apis_need_a_login(grid, world):
    grid.complaint("PONN")
    guest = world.guest()
    for path in ("/officer/grievances", "/officer/dashboard", "/officer/me"):
        assert guest("GET", path).status_code == 401
    assert guest("POST", "/officer/grievances/x/accept").status_code == 401


def test_a_non_officer_is_refused(grid, world):
    assert world.user("citizen", "just_a_citizen")("GET", "/officer/grievances").status_code == 403
    assert world.user("government", "district_login")("GET", "/officer/grievances").status_code == 403


def test_inactive_officer_is_locked_out_everywhere(grid, world):
    pid = grid.complaint("PONN")
    ee = grid.officer("PONN")
    ee("GET", "/officer/grievances", 200)
    grid.officers["PONN"].active = False
    grid.db.commit()
    assert ee("GET", "/officer/grievances").status_code == 403
    assert ee("GET", f"/problems/{pid}").status_code == 404  # the general API closes too
    assert pid not in ee.problem_ids()


# --- time: transfers and delegation ----------------------------------------------------------

def test_transfer_removes_the_old_area_on_the_date(grid):
    ponn, tvl = grid.complaint("PONN"), grid.complaint("4104")
    ee = grid.officer("PONN")
    assert listed(ee) == {ponn}
    access_policy.transfer_officer(grid.db, grid.officers["PONN"], grid.o["4104"], TODAY)
    grid.db.commit()
    assert listed(ee) == {tvl}


def test_future_transfer_changes_nothing_yet(grid):
    ponn = grid.complaint("PONN")
    ee = grid.officer("PONN")
    access_policy.transfer_officer(grid.db, grid.officers["PONN"], grid.o["4104"], TODAY + timedelta(days=10))
    grid.db.commit()
    assert listed(ee) == {ponn}


def test_delegated_access_only_works_in_its_period(grid):
    tvl = grid.complaint("4104")
    aee = grid.officer("PONN1")
    officer = grid.officers["PONN1"]
    delegate = lambda start, end: access_policy.delegate(  # noqa: E731
        grid.db, officer, grid.o["4104"], ["VIEW_COMPLAINT", "VIEW_COMPLAINT_DETAILS"],
        effective_from=start, effective_to=end, granted_by=None, reason="leave cover")
    delegate(TODAY - timedelta(days=9), TODAY - timedelta(days=2))  # over
    delegate(TODAY + timedelta(days=2), TODAY + timedelta(days=9))  # not started
    grid.db.commit()
    assert tvl not in listed(aee)
    delegate(TODAY - timedelta(days=1), TODAY + timedelta(days=1))  # running now
    grid.db.commit()
    assert tvl in listed(aee)


# --- IDOR, attachments, dashboards, privacy ---------------------------------------------------

def test_the_general_problem_api_cannot_be_used_to_get_around_it(grid):
    ponn, tvl = grid.complaint("PONN"), grid.complaint("4104")
    ee = grid.officer("PONN")
    assert ee("GET", f"/problems/{tvl}").status_code == 404
    assert ee("GET", f"/problems/{ponn}").status_code == 200
    assert ee.problem_ids() == {ponn}
    assert ee("PATCH", f"/problems/{tvl}", json={"title": "changed by outsider"}).status_code == 404
    assert grid.w.problem(tvl).title == "No power in our street"


def test_attachments_follow_the_complaint(grid):
    tvl = grid.complaint("4104")
    ee = grid.officer("PONN")
    assert ee("GET", "/evidence", params={"problem_id": tvl}).status_code in (404, 405, 422)
    assert ee("GET", f"/problems/{tvl}/evidence").status_code == 404
    assert ee("GET", f"/problems/{tvl}/solutions").status_code == 404


def test_dashboard_counts_only_the_officers_own_area(grid):
    for _ in range(2):
        grid.complaint("PONN")
    for _ in range(5):
        grid.complaint("4104")
    body = grid.officer("PONN")("GET", "/officer/dashboard", 200).json()
    assert body["total"] == 2 and body["by_status"] == {"ASSIGNED": 2}
    assert grid.officer("KANCH")("GET", "/officer/dashboard", 200).json()["total"] == 5


def test_officers_cannot_use_the_all_complaints_analytics(grid):
    ee = grid.officer("PONN")
    for path in ("/government/analytics", "/government/leaderboards", "/government/impact-reports"):
        assert ee("GET", path).status_code == 403


def test_citizen_identity_is_hidden_without_the_permission(grid):
    pid = grid.complaint("PONN")
    ee = grid.officer("PONN")
    assert "citizen" not in ee("GET", f"/officer/grievances/{pid}", 200).json()
    assert ee("GET", f"/problems/{pid}", 200).json()["submitter"] is None
    access_policy.delegate(grid.db, grid.officers["PONN"], grid.o["PONN"], ["VIEW_CITIZEN_PRIVATE_DATA"],
                           effective_from=TODAY, effective_to=TODAY, granted_by=None, reason="test")
    grid.db.commit()
    body = ee("GET", f"/officer/grievances/{pid}", 200).json()
    assert set(body["citizen"]) == {"name"}  # never email or phone


def test_government_broadcasts_skip_officers(grid, world):
    ee = grid.officer("PONN")
    district = world.user("government", "district_login")
    world.post(grid.citizen)
    grid.db.expire_all()
    assert grid.db.query(Notification).filter(Notification.user_id == ee.id).count() == 0


# --- actions and permissions ------------------------------------------------------------------

def test_ae_can_accept_but_not_reassign(grid):
    pid = grid.complaint("PONN4A")
    ae = grid.officer("PONN4A")
    ae("POST", f"/officer/grievances/{pid}/accept", 200)
    r = ae("POST", f"/officer/grievances/{pid}/reassign", json={"office_id": grid.o["PONN4"].id})
    assert r.status_code == 403
    assert grid.w.db.get(ComplaintAssignment, grid.db.execute(select(ComplaintAssignment.id)).scalar()).status == "ACCEPTED"


def test_full_work_flow_is_recorded(grid):
    pid = grid.complaint("PONN1")
    aee = grid.officer("PONN1")
    aee("POST", f"/officer/grievances/{pid}/accept", 200)
    aee("POST", f"/officer/grievances/{pid}/status", 200, json={"status": "in_progress"})
    aee("POST", f"/officer/grievances/{pid}/remarks", 200, json={"note": "Crew sent to the transformer"})
    aee("POST", f"/officer/grievances/{pid}/resolve", 200, json={"note": "Fuse replaced"})
    assert aee("POST", f"/officer/grievances/{pid}/close", json={}).status_code == 403  # an AEE cannot close
    grid.officer("PONN")("POST", f"/officer/grievances/{pid}/close", 200, json={})
    events = [h.event for h in grid.db.execute(
        select(ComplaintAssignmentHistory).where(ComplaintAssignmentHistory.problem_id == pid)
        .order_by(ComplaintAssignmentHistory.created_at)).scalars()]
    assert events == ["accepted", "status", "remark", "resolved", "closed"]
    a = grid.db.execute(select(ComplaintAssignment).where(ComplaintAssignment.problem_id == pid)).scalar_one()
    assert a.accepted_at and a.first_response_at and a.resolved_at and a.closed_at


def test_cannot_resolve_before_accepting_or_act_twice_after(grid):
    pid = grid.complaint("PONN1")
    aee = grid.officer("PONN1")
    assert aee("POST", f"/officer/grievances/{pid}/resolve", json={"note": "done"}).status_code == 409
    aee("POST", f"/officer/grievances/{pid}/accept", 200)
    aee("POST", f"/officer/grievances/{pid}/accept", 200)  # asking twice is harmless
    assert grid.db.query(ComplaintAssignmentHistory).filter_by(problem_id=pid, event="accepted").count() == 1


def test_denied_attempts_are_logged(grid):
    from app.models.engagement import AuditLog

    tvl = grid.complaint("4104")
    ee = grid.officer("PONN")
    ee("GET", f"/officer/grievances/{tvl}", 404)
    ee("POST", f"/officer/grievances/{tvl}/accept", 404)
    actions = [a.action for a in grid.db.query(AuditLog).filter(AuditLog.user_id == ee.id)]
    assert actions == ["officer.denied_view", "officer.denied_accept"]


def test_reassigning_down_keeps_the_officer_and_escalating_up_moves_visibility(grid):
    pid = grid.complaint("PONN")
    ee, se = grid.officer("PONN"), grid.officer("NORTH")
    aee = grid.officer("PONN1")
    ee("POST", f"/officer/grievances/{pid}/reassign", 200, json={"office_id": grid.o["PONN1"].id})
    assert pid in listed(aee) and pid in listed(ee) and pid in listed(se)
    # the AEE escalates it: it goes to the division again, and the AEE no longer sees it
    aee("POST", f"/officer/grievances/{pid}/escalate", 200, json={})
    assert pid not in listed(aee) and pid in listed(ee)
    ee("POST", f"/officer/grievances/{pid}/escalate", 200, json={"note": "needs the circle"})
    assert pid not in listed(ee) and pid in listed(se)  # a parent still sees it, the lower office no longer does


def test_reassign_outside_your_area_or_department_is_refused(grid):
    pid = grid.complaint("PONN")
    ee = grid.officer("PONN")
    assert ee("POST", f"/officer/grievances/{pid}/reassign", json={"office_id": grid.o["4104"].id}).status_code == 403
    assert ee("POST", f"/officer/grievances/{pid}/reassign", json={"office_id": grid.o["WD1"].id}).status_code == 422
    top = grid.officer("R1")
    assert top("POST", f"/officer/grievances/{pid}/escalate", json={}).status_code == 403  # no ESCALATE_COMPLAINT


# --- routing: what the system decides on its own -------------------------------------------------

def problem(grid, **fields):
    p = Problem(title="Power cut", description="No electricity in the whole street", source="citizen", submitter_id=grid.citizen.id,
                ai_category="energy_environment", ai_priority=ProblemPriorityEnum.HIGH, **fields)
    grid.db.add(p)
    grid.db.add(DepartmentCategoryRule(department_id=grid.dept.id, category_key="energy_environment", keyword="electric"))
    grid.db.commit()
    return p


@pytest.fixture()
def no_osm(monkeypatch):
    monkeypatch.setattr(grievance_routing, "reverse_osm", lambda *a, **k: None)


def test_routing_assigns_to_the_matching_office_and_its_officer(grid, no_osm):
    grid.officer("PONN4")
    p = problem(grid, address="Gummidipoondi")
    a = grievance_routing.route_problem(grid.db, p)
    grid.db.commit()
    assert (a.status, a.office_id, a.officer_id) == ("ASSIGNED", grid.o["PONN4"].id, grid.officers["PONN4"].id)
    assert a.sla_due_at is not None and a.method == "name_match"


def test_routing_twice_changes_nothing_and_sends_one_notice(grid, no_osm):
    ofr = grid.officer("PONN4")
    p = problem(grid, address="Gummidipoondi")
    for _ in range(3):
        grievance_routing.route_problem(grid.db, p)
        grid.db.commit()
    assert grid.db.query(ComplaintAssignment).filter_by(problem_id=p.id).count() == 1
    assert grid.db.query(ComplaintAssignmentHistory).filter_by(problem_id=p.id).count() == 1
    assert grid.db.query(Notification).filter(Notification.user_id == ofr.id).count() == 1


def test_unmapped_location_waits_for_review_and_nobody_sees_it(grid, no_osm):
    ee = grid.officer("PONN")
    p = problem(grid, address="Somewhere unknown, Madurai")
    a = grievance_routing.route_problem(grid.db, p)
    grid.db.commit()
    assert a.status == "PENDING_OFFICE_MAPPING" and a.office_id is None
    assert listed(ee) == set()


def test_no_location_text_is_pending_location(grid, no_osm):
    a = grievance_routing.route_problem(grid.db, problem(grid))
    assert a.status == "PENDING_LOCATION"


def test_a_category_nobody_handles_goes_to_department_review(grid, no_osm):
    p = problem(grid, address="Gummidipoondi")
    p.ai_category = "education"
    grid.db.commit()
    a = grievance_routing.route_problem(grid.db, p)
    assert a.status == "PENDING_DEPARTMENT_REVIEW" and a.department_id is None and a.office_id is None


def test_office_without_an_officer_is_visible_to_supervisors_not_lost(grid, no_osm):
    se = grid.officer("NORTH")
    p = problem(grid, address="Gummidipoondi")
    a = grievance_routing.route_problem(grid.db, p)
    grid.db.commit()
    assert a.status == "PENDING_OFFICER_MAPPING" and a.officer_id is None
    assert p.id in listed(se)


def test_an_inactive_officer_never_gets_the_complaint(grid, no_osm):
    grid.officer("PONN4")
    grid.officers["PONN4"].active = False
    grid.db.commit()
    a = grievance_routing.route_problem(grid.db, problem(grid, address="Gummidipoondi"))
    assert a.officer_id is None and a.status == "PENDING_OFFICER_MAPPING"


def test_a_client_cannot_choose_the_office_or_officer(grid, world, no_osm):
    body = {"title": "Power cut", "description": "No electricity in the whole street", "address": "Gummidipoondi",
            "office_id": grid.o["4104"].id, "officer_id": "x", "department_id": grid.water.id}
    pid = grid.citizen("POST", "/problems", 201, json=body).json()["id"]
    assert grid.db.query(ComplaintAssignment).filter_by(problem_id=pid, office_id=grid.o["4104"].id).count() == 0


def test_category_stored_as_display_name_still_routes(grid, no_osm):
    p = problem(grid, address="Gummidipoondi")
    p.ai_category = "Energy & Environment"  # the pipeline stores the display name
    grid.db.commit()
    assert grievance_routing.route_problem(grid.db, p).office_id == grid.o["PONN4"].id


def test_closed_complaint_takes_no_more_remarks(grid):
    pid = grid.complaint("PONN1", status="CLOSED")
    assert grid.officer("PONN1")("POST", f"/officer/grievances/{pid}/remarks", json={"note": "late note"}).status_code == 409
