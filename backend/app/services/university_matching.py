"""Which colleges should hear about a problem?

A problem is matched to colleges by what they can do: their departments, the research areas of those
departments and their faculty's specialisations, with a small bonus for being close. Every match comes
with the reason, so a reviewer can see why a college was chosen.

Colleges that have not described themselves yet score nothing. When no college scores, the caller falls back
to telling every college, as before.
"""
from dataclasses import dataclass, field
from typing import Optional

from sqlalchemy.orm import Session

from app.models.org import University, UniversityDepartment, UniversityMember

# Problem category (taxonomy id) -> words that show a department or specialisation is relevant.
DISCIPLINES: dict[str, tuple[str, ...]] = {
    "water_sanitation": ("civil", "environmental", "water", "chemical", "sanitation", "hydrology", "public health"),
    "waste_management": ("environmental", "chemical", "civil", "waste", "biotechnology", "recycling"),
    "health": ("medical", "biomedical", "nursing", "pharmacy", "public health", "biotechnology", "health", "medicine"),
    "education": ("education", "pedagogy", "teaching", "learning", "computer science", "information technology"),
    "transportation": ("civil", "transport", "automobile", "mechanical", "traffic", "logistics"),
    "energy_environment": ("electrical", "electronics", "energy", "environmental", "mechanical", "renewable", "solar", "power"),
    "agriculture": ("agricultur", "horticulture", "food", "biotechnology", "veterinary", "crop", "soil", "dairy"),
    "housing_urban": ("civil", "architecture", "planning", "urban", "construction", "geoinformatics"),
    "digital_governance": ("computer", "information technology", "software", "data", "artificial intelligence", "cyber", "web"),
    "livelihood": ("management", "mba", "commerce", "entrepreneur", "rural", "economics", "social work", "design"),
    "disaster": ("civil", "geology", "geo", "environmental", "disaster", "remote sensing", "earth"),
    "public_safety": ("computer", "cyber", "electronics", "security", "forensic", "criminology", "information technology"),
}


@dataclass
class Match:
    university: University
    score: float
    reasons: list[str] = field(default_factory=list)


def _hits(text: str, words: tuple[str, ...]) -> list[str]:
    t = (text or "").lower()
    return [w for w in words if w in t]


def rank(db: Session, problem, limit: int = 10, category_id: Optional[str] = None) -> list[Match]:
    from app.services.grievance_routing import category_key

    cat = category_id or category_key(problem.ai_category)
    words = DISCIPLINES.get(cat or "", ())
    # Words the problem itself uses also count, so "irrigation pump failure" can match a mechanical department.
    if not words:
        return []
    deps = {}
    for d in db.query(UniversityDepartment).all():
        deps.setdefault(d.university_id, []).append(d)
    experts: dict[str, list[str]] = {}
    for uid, exp in db.query(UniversityMember.university_id, UniversityMember.expertise).filter(
        UniversityMember.member_role == "faculty_mentor", UniversityMember.expertise.isnot(None)
    ).all():
        experts.setdefault(uid, []).extend(exp or [])
    unis = {u.id: u for u in db.query(University).filter(University.id.in_(set(deps) | set(experts))).all()}
    place = (problem.address or "").lower()
    out: list[Match] = []
    for uid, u in unis.items():
        if not u.verified:
            continue
        score, reasons = 0.0, []
        for d in deps.get(uid, []):
            h = _hits(d.name, words)
            ha = _hits(" ".join(d.research_areas or []), words)
            if h or ha:
                score += 2.0 * len(h) + 1.0 * len(ha)
                reasons.append(f"{d.name}" + (f" ({', '.join((d.research_areas or [])[:3])})" if ha else ""))
        ex = [e for e in experts.get(uid, []) if _hits(e, words)]
        if ex:
            score += 0.5 * len(ex)
            reasons.append(f"{len(ex)} faculty specialisation{'s' if len(ex) > 1 else ''}")
        if score <= 0:
            continue
        if u.district and u.district.lower() in place:
            score += 1.0
            reasons.append("same district")
        out.append(Match(u, score, reasons))
    out.sort(key=lambda m: -m.score)
    return out[:limit]


def recipients(db: Session, problem, limit: int = 10) -> dict[str, str]:
    """user id of the head of each matched college -> the reason it was matched."""
    result: dict[str, str] = {}
    for m in rank(db, problem, limit):
        head = m.university.head_user_id
        if not head:
            admin = db.query(UniversityMember.user_id).filter_by(university_id=m.university.id, member_role="admin").first()
            head = admin[0] if admin else None
        if head:
            result[head] = (f"{m.university.name}: " + "; ".join(m.reasons))[:250]
    return result
