"""Turn a place the citizen mentioned, or the one OpenStreetMap finds for the
pin, into a department office.

Only names are used. Every office and place comes from the imported lists, and
a match is reported with the text that caused it, so an admin can check it.

  1. names   <- typed address words + OpenStreetMap address fields
  2. places  <- names looked up in the `places` list (gives a district/block code)
  3. rules   <- verified admin rules first, then live name matches on offices
  4. result  <- the deepest office that all matches agree on, or "review"

If several offices match, the answer is their lowest common ancestor (for
example PONNERI EAST and PONNERI WEST both resolve to the Ponneri division).
Matches that disagree on the division route to review instead of guessing.
"""
import re
import threading
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Optional

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.gov_org import DepartmentOffice, GovernmentDepartment, OfficeLocationRule, Place

# Words that describe the kind of area or a part of it, not which place it is.
_NOISE = {
    "DISTRICT", "TALUK", "TALUKA", "MUNICIPALITY", "CORPORATION", "TOWN", "PANCHAYAT", "TP", "UNION",
    "BLOCK", "VILLAGE", "URBAN", "RURAL", "EAST", "WEST", "NORTH", "SOUTH", "CENTRAL", "CONS", "TOWNSHIP",
    "OPERATION", "O", "M", "I", "II", "III", "IV", "V", "VI", "TAMIL", "NADU", "INDIA", "OFFICE", "SECTION",
    "SUBDIVISION", "DIVISION", "CIRCLE", "REGION", "METRO", "ROAD", "STREET", "NAGAR", "COLONY", "AREA",
}
_VOWELLESS_PAIRS = (
    ("TH", "T"), ("DH", "D"), ("KH", "K"), ("GH", "G"), ("PH", "P"), ("BH", "B"), ("SH", "S"),
    ("OO", "U"), ("EE", "I"), ("AA", "A"), ("OU", "U"), ("W", "V"), ("Z", "L"), ("Y", "I"),
)
AUTO_MIN_SCORE = 0.88  # a name counts as the same place at or above this
LEVEL_ORDER = ("region", "circle", "division", "subdivision", "section")


def normalize_name(text: Optional[str]) -> str:
    """Upper-case letters only, brackets and kind-of-area words removed."""
    if not text:
        return ""
    t = re.sub(r"\(.*?\)", " ", str(text).upper())
    t = re.sub(r"[^A-Z ]+", " ", t)
    words = [w for w in t.split() if w not in _NOISE]
    return " ".join(words)


def skeleton(text: str) -> str:
    """Spelling-tolerant key: THIRUVALLUR and TIRUVALLUR, GUMMIDIPOONDI and
    GUMMIDIPUNDI end up close together."""
    t = normalize_name(text).replace(" ", "")
    for a, b in _VOWELLESS_PAIRS:
        t = t.replace(a, b)
    t = re.sub(r"(.)\1+", r"\1", t)  # collapse doubled letters
    return t


def name_score(a: str, b: str) -> float:
    ka, kb = normalize_name(a), normalize_name(b)
    if not ka or not kb:
        return 0.0
    if ka == kb:
        return 1.0
    sa, sb = skeleton(a), skeleton(b)
    if sa and sa == sb:
        return 0.95
    return max(SequenceMatcher(None, ka, kb).ratio(), SequenceMatcher(None, sa, sb).ratio() * 0.97)


# ---- names from the citizen and from OpenStreetMap ---------------------------------

# OpenStreetMap address fields that name a locality, most specific first.
_OSM_LOCAL_FIELDS = ("hamlet", "neighbourhood", "suburb", "quarter", "village", "town", "city_district", "city", "municipality")
_OSM_BROAD_FIELDS = ("county",)  # taluk
_OSM_DISTRICT_FIELDS = ("state_district",)
_PLACE_LEVELS = ("village", "town_panchayat")
_BROAD_LEVELS = ("region", "circle", "state", "district", "cm", "secretariat")  # big areas, never a place name


@dataclass
class Candidate:
    text: str
    source: str  # typed | osm_local | osm_taluk
    weight: float  # how far a matching name is trusted


@dataclass
class LocationNames:
    candidates: list[Candidate] = field(default_factory=list)
    district_hint: Optional[str] = None
    state_hint: Optional[str] = None
    osm_display: Optional[str] = None


def names_from_typed(text: Optional[str]) -> list[Candidate]:
    if not text:
        return []
    parts = [p.strip() for p in re.split(r"[,;\n]+", text) if p.strip()]
    # Both whole parts and single words, so "Ponneri Cuddalore Road" still offers "Ponneri".
    out = [Candidate(p, "typed", 1.0) for p in parts]
    for p in parts:
        out += [Candidate(w, "typed", 0.97) for w in re.findall(r"[A-Za-z]{4,}", p) if w.upper() not in _NOISE]
    return out


def names_from_osm(address: dict) -> LocationNames:
    ln = LocationNames()
    for f in _OSM_LOCAL_FIELDS:
        if address.get(f):
            ln.candidates.append(Candidate(address[f], "osm_local", 1.0))
    for f in _OSM_BROAD_FIELDS:
        if address.get(f):
            ln.candidates.append(Candidate(address[f], "osm_taluk", 0.9))
    for f in _OSM_DISTRICT_FIELDS:
        if address.get(f):
            ln.district_hint = address[f]
    ln.state_hint = address.get("state")
    return ln


_osm_lock = threading.Lock()
_osm_last = 0.0
_osm_cache: dict[tuple[float, float], dict] = {}


def reverse_osm(latitude: float, longitude: float) -> Optional[dict]:
    """OpenStreetMap address fields for a point, or None when it is unreachable.

    One request per second at most (the public server's rule), and repeated
    points are answered from memory.
    """
    global _osm_last
    key = (round(latitude, 4), round(longitude, 4))
    if key in _osm_cache:
        return _osm_cache[key]
    with _osm_lock:
        wait = 1.1 - (time.monotonic() - _osm_last)
        if wait > 0:
            time.sleep(wait)
        _osm_last = time.monotonic()
    try:
        r = httpx.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": latitude, "lon": longitude, "format": "jsonv2", "addressdetails": 1, "zoom": 16},
            headers={"User-Agent": "SocioConnect/1.0", "Accept-Language": "en"},
            timeout=8.0,
        )
        r.raise_for_status()
        data = r.json()
    except Exception:
        return None
    _osm_cache[key] = data
    return data


# ---- matching ----------------------------------------------------------------------

@dataclass
class Evidence:
    candidate: str
    source: str
    matched: str  # office or place name it matched
    level: str
    score: float


@dataclass
class RouteResult:
    office: Optional[DepartmentOffice]
    status: str  # matched | ambiguous | unmatched
    method: str  # verified_rule | proposed_rule | name_match | none
    confidence: float
    evidence: list[Evidence] = field(default_factory=list)
    place: Optional[Place] = None
    reason: str = ""
    support: int = 0  # how many different typed / map names point at this office or its line of the tree


def _ancestors(office: DepartmentOffice, by_id: dict) -> list[DepartmentOffice]:
    chain = [office]
    while chain[-1].parent_id and chain[-1].parent_id in by_id:
        chain.append(by_id[chain[-1].parent_id])
    return chain  # office first, root last


def lowest_common_ancestor(offices: list[DepartmentOffice], by_id: dict) -> Optional[DepartmentOffice]:
    chains = [_ancestors(o, by_id) for o in offices]
    if not chains:
        return None
    common = set(o.id for o in chains[0])
    for c in chains[1:]:
        common &= set(o.id for o in c)
    for o in chains[0]:  # deepest first
        if o.id in common:
            return o
    return None


def find_place(db: Session, names: list[Candidate], district_hint: Optional[str]) -> Optional[Place]:
    """Name -> place code (census / LGD). Used to attach a code to what was found."""
    best, best_score = None, 0.0
    dkey = normalize_name(district_hint) if district_hint else None
    for cand in names:
        key = normalize_name(cand.text)
        if len(key) < 3:
            continue
        rows = db.execute(select(Place).where(Place.name_key == key)).scalars().all()
        for p in rows:
            score = 1.0
            if dkey and p.district_key and name_score(dkey, p.district_key) < 0.9:
                score -= 0.2  # same name in another district: weaker
            if score > best_score:
                best, best_score = p, score
    return best


class OfficeIndex:
    """A department's offices loaded once. Pass it to resolve_office when many
    locations are matched in a row (bulk scripts), so the tree is read once."""

    def __init__(self, db: Session, department_code: str):
        self.dept = db.execute(
            select(GovernmentDepartment).where(
                GovernmentDepartment.code == department_code, GovernmentDepartment.active.is_(True)
            )
        ).scalar_one_or_none()
        self.offices: list[DepartmentOffice] = []
        if self.dept is not None:
            self.offices = list(db.execute(
                select(DepartmentOffice).where(
                    DepartmentOffice.department_id == self.dept.id, DepartmentOffice.active.is_(True)
                )
            ).scalars())
        self.by_id = {o.id: o for o in self.offices}
        # Locality names only: circle and region names are big areas, never a place.
        self.local = [o for o in self.offices if o.level not in _BROAD_LEVELS]
        self.district_of = {o.id: o.district_id for o in self.offices}
        self.skel = {o.id: skeleton(o.name) for o in self.local}


_district_cache: list = []


def resolve_district(db: Session, district_hint: Optional[str], state_hint: Optional[str] = None, *, strict: bool = False) -> Optional[str]:
    """District id for the district / state names OpenStreetMap gave, or None when unsure.
    strict=True is for free text: it must be an exact district name, so a village that merely sounds like one is not taken."""
    if not district_hint:
        return None
    from app.models.jurisdiction import District, StateUT

    rows = db.execute(select(District, StateUT).join(StateUT, StateUT.id == District.state_id)).all()
    if state_hint:
        in_state = [(d, st) for d, st in rows if name_score(state_hint, st.name) >= 0.9]
        rows = in_state or rows
    best = max(((name_score(district_hint, d.name), d.id) for d, _ in rows), default=(0.0, None))
    return best[1] if best[0] >= (0.99 if strict else AUTO_MIN_SCORE) else None


def resolve_office(
    db: Session,
    department_code: str,
    names: LocationNames,
    *,
    min_score: float = AUTO_MIN_SCORE,
    index: Optional[OfficeIndex] = None,
    bulk: bool = False,
) -> RouteResult:
    """bulk=True skips the place lookup and the verified-rule check (two queries per call);
    used by the script that proposes rules, which already knows the place."""
    index = index or OfficeIndex(db, department_code)
    dept = index.dept
    if dept is None:
        return RouteResult(None, "unmatched", "none", 0.0, reason=f"unknown department {department_code}")
    by_id = index.by_id
    place = None if bulk else find_place(db, names.candidates, names.district_hint)

    # 1. Rules an admin verified win over everything else.
    keys = {normalize_name(c.text) for c in names.candidates} - {""}
    if keys and not bulk:
        rules = db.execute(
            select(OfficeLocationRule).where(
                OfficeLocationRule.department_id == dept.id,
                OfficeLocationRule.match_key.in_(keys),
                OfficeLocationRule.status == "verified",
            )
        ).scalars().all()
        targets = [by_id[r.office_id] for r in rules if r.office_id in by_id]
        if targets:
            lca = lowest_common_ancestor(targets, by_id)
            if lca is not None:
                ev = [Evidence(r.match_key, "rule", by_id[r.office_id].name, by_id[r.office_id].level, 1.0)
                      for r in rules if r.office_id in by_id]
                return RouteResult(lca, "matched", "verified_rule", 1.0, ev, place, "verified rule")

    # 2. Name match against the office tree (section / subdivision / division names).
    hits: list[tuple[DepartmentOffice, Evidence]] = []
    for cand in names.candidates:
        cskel = skeleton(cand.text)
        if not cskel:
            continue
        for o in index.local:
            if index.skel[o.id][:1] != cskel[:1]:
                continue  # different first sound: cannot be the same name
            s = name_score(cand.text, o.name)
            s *= cand.weight
            if s >= min_score:
                hits.append((o, Evidence(cand.text, cand.source, o.name, o.level, round(s, 3))))
    if hits:
        # The same village name exists in many districts. The district OpenStreetMap named, or one the citizen
        # typed, decides which one; a name that exists only in other districts is no match at all.
        want = resolve_district(db, names.district_hint, names.state_hint)
        if want is None:
            for cand in names.candidates:
                if cand.source == "typed" and cand.weight >= 1.0:
                    want = resolve_district(db, cand.text, names.state_hint, strict=True)
                    if want:
                        break
        if want:
            inside = [(o, e) for o, e in hits if index.district_of.get(o.id) in (want, None)]
            if not inside:
                return RouteResult(None, "unmatched", "none", 0.0, [], place,
                                   "the names matched only places in other districts")
            hits = inside
    if not hits:
        return RouteResult(None, "unmatched", "none", 0.0, [], place, "no office name matches the location")

    # Keep only the strongest candidate text(s) so one weak word cannot spoil the result.
    top = max(e.score for _, e in hits)
    strong = [(o, e) for o, e in hits if e.score >= top - 0.03]
    matched_offices = list({o.id: o for o, _ in strong}.values())
    lca = lowest_common_ancestor(matched_offices, by_id)
    evidence = [e for _, e in strong]
    # "Okkur, Sivaganga" names a village and its own block: they lie on one line of the tree, and the
    # village is what the citizen meant. (Other trees keep the wider office, as before.)
    deepest_hit = max(matched_offices, key=lambda o: len(_ancestors(o, by_id)))
    if deepest_hit.level in _PLACE_LEVELS and all(
        o.id == deepest_hit.id or o.id in {a.id for a in _ancestors(deepest_hit, by_id)} for o in matched_offices
    ):
        lca = deepest_hit
    if lca is None or lca.level in _BROAD_LEVELS:
        # "Aravayal, Devakottai, Sivaganga" matches a village, its block and an unrelated block of the same name:
        # the most specific names are the ones the citizen meant, so try those alone before giving up.
        def depth(o):
            n = 0
            while o is not None and o.parent_id:
                o, n = by_id.get(o.parent_id), n + 1
            return n

        # An exact name beats a loose word of the address ("pudur" must not drag "Kunnathur" off its village).
        exact = {o.id for o, e in strong if e.score >= top - 1e-9}
        pool = [o for o in matched_offices if o.id in exact] or matched_offices
        deepest = max(depth(o) for o in pool)
        narrow = [o for o in pool if depth(o) == deepest]
        lca = lowest_common_ancestor(narrow, by_id) if deepest >= 4 else None  # only for the deep panchayat trees
        if lca is not None and lca.level not in _BROAD_LEVELS:
            evidence = [e for o, e in strong if o.id in {x.id for x in narrow}]
    if lca is None or lca.level in _BROAD_LEVELS:
        return RouteResult(None, "ambiguous", "name_match", top, evidence, place,
                           "matches are spread over different divisions")
    line = {lca.id} | {a.id for a in _ancestors(lca, by_id)}
    support = len({e.candidate for o, e in strong if o.id in line or lca.id in {a.id for a in _ancestors(o, by_id)}})
    return RouteResult(lca, "matched", "name_match", round(top, 3), evidence, place, "", support)


def resolve_from_coordinates(
    db: Session,
    department_code: str,
    latitude: Optional[float],
    longitude: Optional[float],
    typed_address: Optional[str] = None,
) -> RouteResult:
    """Full path: typed text + OpenStreetMap for the pin -> office."""
    names = LocationNames(candidates=names_from_typed(typed_address))
    if latitude is not None and longitude is not None:
        data = reverse_osm(latitude, longitude)
        if data and data.get("address"):
            osm = names_from_osm(data["address"])
            names.candidates += osm.candidates
            names.district_hint = osm.district_hint
            names.state_hint = osm.state_hint
            names.osm_display = data.get("display_name")
    return resolve_office(db, department_code, names)
