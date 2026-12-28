"""Put reports without a shared location on the map, from their typed address.

WhatsApp reporters may skip the location pin; their address is "village, town, block, district,
landmark". We look it up on OpenStreetMap (Nominatim), from the most exact form to the least:
the landmark is dropped first, then the village if it is unknown, so the point is at worst the
middle of the block or district, never a wrong state. Points we work out are not marked as exact.
"""
import logging
import time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.problem import Problem
from app.services import geocoding_service

logger = logging.getLogger("map_point")
BATCH = 5  # Nominatim asks for at most one lookup a second


def _tries(address: str) -> list[str]:
    parts = [p.strip() for p in (address or "").split(",") if p.strip()]
    out = []
    for start, end in ((0, len(parts)), (0, len(parts) - 1), (1, len(parts)), (1, len(parts) - 1), (2, len(parts) - 1)):
        q = ", ".join(parts[start:end])
        if q and q not in out:
            out.append(q)
    return out


def locate(address: str, pause: float = 1.0):
    for i, q in enumerate(_tries(address)):
        if i:
            time.sleep(pause)
        found = geocoding_service.geocode(q + ", Tamil Nadu" if "tamil nadu" not in q.lower() else q)
        if found:
            return found
    return None


def place_problem(db: Session, problem: Problem, pause: float = 1.0) -> bool:
    if problem.latitude is not None or not (problem.address or "").strip():
        return False
    found = locate(problem.address, pause)
    if not found:
        return False
    if db is not None and not _in_typed_district(db, problem, found):
        return False  # a same-named place in another district: better no pin than a wrong one
    problem.latitude, problem.longitude = found
    return True


def _in_typed_district(db: Session, problem: Problem, point) -> bool:
    from app.services import grievance_routing as gr
    from app.services.location_matching import LocationNames, names_from_osm, names_from_typed, resolve_district

    typed = gr.typed_district(db, LocationNames(candidates=names_from_typed(problem.address)))
    if not typed:
        return True
    data = gr.reverse_osm(*point)
    if not data or not data.get("address"):
        return False
    osm = names_from_osm(data["address"])
    return resolve_district(db, osm.district_hint, osm.state_hint) == typed


def fill_missing(db: Session, pause: float = 1.0) -> int:
    rows = db.execute(
        select(Problem).where(Problem.latitude.is_(None), Problem.address.is_not(None), Problem.deleted_at.is_(None))
        .order_by(func.random()).limit(BATCH)  # a report that cannot be found never blocks the rest
    ).scalars().all()
    n = 0
    for p in rows:
        try:
            n += place_problem(db, p, pause)
        except Exception:
            logger.exception("could not place %s on the map", p.id)
        time.sleep(pause)
    db.commit()
    return n


def place_later(problem_id: str) -> None:
    """Background task after a WhatsApp report without a pin."""
    from app.core.database import SessionLocal

    db = SessionLocal()
    try:
        p = db.get(Problem, problem_id)
        if p is not None and place_problem(db, p):
            db.commit()
    except Exception:
        logger.exception("could not place %s on the map", problem_id)
    finally:
        db.close()
