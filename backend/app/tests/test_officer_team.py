"""Officers create the profiles below them; the lowest office keeps a typed staff roster."""
from sqlalchemy import select

from app.models.gov_org import OfficerAccessGrant, Officer
from app.tests.test_panchayat_scope import Local, local  # noqa: F401  (fixture)


def grants_of(db, officer_id):
    return {g.permission for g in db.execute(select(OfficerAccessGrant).where(OfficerAccessGrant.officer_id == officer_id)).scalars()}


def test_block_officer_creates_a_village_officer_who_can_log_in(local, world):
    bdo = local.officer("B1", "bdo1")
    r = bdo("POST", "/officer/team/officers", 201, json={
        "office_id": local.o["V1"].id, "name": "Meena Devi", "email": "meena.v1@example.com", "designation": "Village Panchayat President"}).json()
    assert r["temp_password"] and r["office"]["level"] == "village" and r["permissions_granted"] > 0
    login = world.client.post("/api/v1/auth/login", data={"username": "meena.v1@example.com", "password": r["temp_password"]})
    assert login.status_code == 200
    me = world.client.get("/api/v1/officer/me", headers={"Authorization": f"Bearer {login.json()['access_token']}"}).json()
    assert me["office"]["code"] == "V1" and "MANAGE_EMPLOYEES" in me["permissions"]


def test_only_offices_below_may_be_filled(local):
    bdo = local.officer("B1", "bdo1")
    body = {"name": "Some One", "email": "x@example.com", "designation": "Officer"}
    bdo("POST", "/officer/team/officers", 404, json={**body, "office_id": local.o["B1"].id})  # own office
    bdo("POST", "/officer/team/officers", 404, json={**body, "office_id": local.o["B2"].id})  # sibling block
    bdo("POST", "/officer/team/officers", 404, json={**body, "office_id": local.o["V2"].id})  # village of the sibling block
    bdo("POST", "/officer/team/officers", 404, json={**body, "office_id": local.o["Sivaganga"].id})  # the parent district


def test_lowest_officer_cannot_create_officers(local):
    village = local.officer("V1", "pres1")
    village("POST", "/officer/team/officers", 403, json={"office_id": local.o["V1"].id, "name": "Aa Bb", "email": "a@example.com", "designation": "Officer"})
    village("GET", "/officer/team/officers", 403)


def test_nobody_can_hand_out_more_than_they_hold(local):
    bdo = local.officer("B1", "bdo1")
    me = local.db.execute(select(Officer).where(Officer.office_id == local.o["B1"].id)).scalar_one()
    local.db.query(OfficerAccessGrant).filter_by(officer_id=me.id, permission="UPDATE_COMPLAINT_STATUS").delete()
    local.db.commit()
    r = bdo("POST", "/officer/team/officers", 201, json={
        "office_id": local.o["V1"].id, "name": "Raja Kumar", "email": "raja@example.com", "designation": "Panchayat Secretary"}).json()
    got = grants_of(local.db, r["id"])
    assert "UPDATE_COMPLAINT_STATUS" not in got and "VIEW_COMPLAINT" in got


def test_duplicate_email_and_bad_email(local):
    bdo = local.officer("B1", "bdo1")
    body = {"office_id": local.o["V1"].id, "name": "Ab Cd", "designation": "Officer"}
    bdo("POST", "/officer/team/officers", 422, json={**body, "email": "not-an-email"})
    bdo("POST", "/officer/team/officers", 201, json={**body, "email": "dup@example.com"})
    bdo("POST", "/officer/team/officers", 409, json={**body, "email": "dup@example.com"})


def test_deactivated_officer_is_locked_out(local, world):
    bdo = local.officer("B1", "bdo1")
    r = bdo("POST", "/officer/team/officers", 201, json={
        "office_id": local.o["V1"].id, "name": "Latha R", "email": "latha@example.com", "designation": "President"}).json()
    token = world.client.post("/api/v1/auth/login", data={"username": "latha@example.com", "password": r["temp_password"]}).json()["access_token"]
    H = {"Authorization": f"Bearer {token}"}
    assert world.client.get("/api/v1/officer/me", headers=H).status_code == 200
    bdo("PATCH", f"/officer/team/officers/{r['id']}", 200, json={"active": False})
    assert world.client.get("/api/v1/officer/me", headers=H).status_code == 403
    pw = bdo("POST", f"/officer/team/officers/{r['id']}/reset-password", 200).json()["temp_password"]
    assert pw and pw != r["temp_password"]


def test_collector_sees_officers_below_but_not_sibling_districts(local):
    collector = local.officer("Sivaganga", "collector")
    local.officer("V1", "pres1")
    other = local.officer("Tiruvallur", "collector_tvl")
    emails = {o["email"] for o in collector("GET", "/officer/team/officers", 200).json()["items"]}
    assert "off_pres1@example.com" in emails or "pres1@example.com" in emails
    assert not {o["email"] for o in other("GET", "/officer/team/officers", 200).json()["items"]} & emails


def test_village_roster_is_typed_and_private_to_the_office(local):
    v1, v2 = local.officer("V1", "pres1"), local.officer("V2", "pres2")
    types = v1("GET", "/officer/employee-types", 200).json()["types"]
    assert "Sweeper" in types and "Water Manager" in types and "Garbage Collector" in types and "Lineman" not in types
    e = v1("POST", "/officer/employees", 201, json={"name": "Murugan", "employee_type": "Sweeper", "phone": "9000000001"}).json()
    v1("POST", "/officer/employees", 422, json={"name": "Wrong Type", "employee_type": "Lineman"})
    assert [i["name"] for i in v1("GET", "/officer/employees", 200).json()["items"]] == ["Murugan"]
    assert v2("GET", "/officer/employees", 200).json()["items"] == []
    v2("PATCH", f"/officer/employees/{e['id']}", 404, json={"active": False})
    v1("PATCH", f"/officer/employees/{e['id']}", 200, json={"active": False})
    assert v1("GET", "/officer/employees", 200).json()["items"] == []


def test_higher_officer_reads_but_cannot_write_the_roster(local):
    v1, bdo = local.officer("V1", "pres1"), local.officer("B1", "bdo1")
    v1("POST", "/officer/employees", 201, json={"name": "Selvi", "employee_type": "Garbage Collector"})
    assert bdo("GET", "/officer/employees", 200).json()["total"] == 1
    bdo("POST", "/officer/employees", 403, json={"office_id": local.o["V1"].id, "name": "No Way", "employee_type": "Sweeper"})


def test_assign_field_staff_to_a_complaint(local):
    p = local.complaint("V1", "Sivaganga")
    v1, v2, bdo = local.officer("V1", "pres1"), local.officer("V2", "pres2"), local.officer("B1", "bdo1")
    sweeper = v1("POST", "/officer/employees", 201, json={"name": "Murugan", "employee_type": "Sweeper"}).json()["id"]
    other = v2("POST", "/officer/employees", 201, json={"name": "Elsewhere", "employee_type": "Sweeper"}).json()["id"]
    options = v1("GET", f"/officer/grievances/{p}/staff-options", 200).json()
    assert [o["name"] for o in options["items"]] == ["Murugan"]
    v1("POST", f"/officer/grievances/{p}/assign-staff", 422, json={"employee_id": other})  # another village's staff
    v1("POST", f"/officer/grievances/{p}/assign-staff", 200, json={"employee_id": sweeper, "note": "Clear the drain"})
    detail = v1("GET", f"/officer/grievances/{p}", 200).json()
    assert detail["assigned_staff"]["name"] == "Murugan"
    assert any(h["event"] == "staff_assigned" for h in detail["history"])
    assert v1("GET", "/officer/employees", 200).json()["items"][0]["open_complaints"] == 1
    # the block officer may send the village's staff too
    bdo("POST", f"/officer/grievances/{p}/assign-staff", 200, json={"employee_id": sweeper})
    v1("POST", f"/officer/grievances/{p}/assign-staff", 200, json={"employee_id": None})
    assert v1("GET", f"/officer/grievances/{p}", 200).json()["assigned_staff"] is None
    v2("POST", f"/officer/grievances/{p}/assign-staff", 404, json={"employee_id": other})  # not their complaint


def test_staff_assignment_is_cleared_when_the_complaint_moves(local):
    p = local.complaint("V1", "Sivaganga")
    v1, bdo = local.officer("V1", "pres1"), local.officer("B1", "bdo1")
    e = v1("POST", "/officer/employees", 201, json={"name": "Selvi", "employee_type": "Water Manager"}).json()["id"]
    v1("POST", f"/officer/grievances/{p}/assign-staff", 200, json={"employee_id": e})
    v1("POST", f"/officer/grievances/{p}/escalate", 200, json={"note": "needs the block"})
    assert bdo("GET", f"/officer/grievances/{p}", 200).json()["assigned_staff"] is None
