"""Platform and AI figures: who may see them, and that the numbers add up."""
from app.core.config import settings
from app.tests.test_officer_access import grid  # noqa: F401  (fixture)
from app.tests.test_college_signup import as_user, college


def test_only_district_government_and_reviewers_see_the_figures(world, monkeypatch):
    for who in ("citizen", "student", "faculty", "university_admin", "industry"):
        api = world.user(who, who)
        api("GET", "/insights/platform", 403)
        api("GET", "/insights/ai", 403)
    world.guest()("GET", "/insights/platform", 401)
    world.user("government", "gov")("GET", "/insights/platform", 200)
    monkeypatch.setattr(settings, "PLATFORM_REVIEWER_EMAILS", "citizen@example.com")
    as_user(world, "citizen@example.com")("GET", "/insights/ai", 200)


def test_officers_do_not_get_the_platform_wide_figures(grid):
    officer = grid.officer("PONN")
    officer("GET", "/insights/platform", 403)


def test_platform_numbers_add_up(grid):
    from datetime import timedelta
    from app.models.gov_org import ComplaintAssignment
    from app.services import grievance_routing as gr

    p1, p2, p3 = grid.complaint("PONN4A"), grid.complaint("PONN4A", title="Streetlight out"), grid.complaint("PONN1", title="Pothole")
    a = grid.db.query(ComplaintAssignment).filter_by(problem_id=p1).one()
    a.status, a.assigned_at, a.resolved_at = "RESOLVED", gr._now() - timedelta(hours=10), gr._now()
    b = grid.db.query(ComplaintAssignment).filter_by(problem_id=p2).one()
    b.sla_due_at = gr._now() - timedelta(hours=1)
    grid.db.commit()
    college(grid.w, "Chennai College")
    got = grid.w.user("government", "district")("GET", "/insights/platform", 200).json()
    assert got["problems"]["total"] == 3 and got["problems"]["by_source"] == {"citizen": 3}
    assert got["complaints"]["assigned"] == 3 and got["complaints"]["resolved"] == 1 and got["complaints"]["overdue"] == 1
    assert got["complaints"]["median_hours_to_resolve"] == 10.0 and got["complaints"]["resolved_share"] == 33.3
    assert sum(w["problems"] for w in got["problems"]["weekly"]) == 3 and len(got["problems"]["weekly"]) == 12
    assert got["colleges"]["in_registry"] == 1 and got["colleges"]["in_default_state"] == 1
    assert got["users"]["citizen"] >= 1


def test_ai_figures_report_models_accuracy_and_corrections(grid):
    from app.models.classification_feedback import ClassificationFeedback

    pid = grid.complaint("PONN4A")
    grid.db.add(ClassificationFeedback(problem_id=pid, ai_category_id="water_sanitation", corrected_category_id="energy_environment",
                                       corrected_category_name="Energy", user_id=grid.citizen.id, is_correction=True))
    grid.db.commit()
    district = grid.w.user("government", "district")
    first = district("GET", "/insights/ai", 200).json()
    assert first["category"]["benchmark_pending"] in (True, False)
    import time
    from app.services import classifier_eval
    for _ in range(100):  # the scores are measured in the background
        if not classifier_eval._running:
            break
        time.sleep(0.2)
    got = district("GET", "/insights/ai", 200).json()
    names = {m["name"] for m in got["models"]}
    assert {"Category classifier (local)", "Office routing", "Duplicate detection", "College matching"} <= names
    assert got["category"]["corrections"] == 1 and got["category"]["classified"] == 1
    assert got["category"]["estimated_accuracy"] == 0.0
    assert got["category"]["common_mistakes"] == [{"ai": "water_sanitation", "should_be": "energy_environment", "times": 1}]
    bench = got["category"]["benchmark_offline"]
    assert bench["cases"] >= 50 and 0 < bench["accuracy"] <= 100
    assert got["office_routing"]["complaints"] == 1
