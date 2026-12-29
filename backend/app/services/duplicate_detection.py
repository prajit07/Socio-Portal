"""Duplicate detection — plan.txt §8.4.

Two reports are the same problem only when they describe the same issue AND sit in the same place.
The words alone are never enough once both reports carry a map pin: the same "broken handpump" in
two villages is two problems, and different words about one drain at one spot are one.

Primary path: pgvector cosine-similarity search using problem embeddings.
Falls back to Jaccard token overlap when pgvector is unavailable or embeddings
have not been generated.

Embedding generation:
  - Uses Cloudflare Workers AI `@cf/baai/bge-small-en-v1.5` (384-dim) when configured.
  - Falls back to a simple TF-IDF-inspired vector when LLM is unavailable.
"""
import hashlib
import json
import math
import os
import re
import struct
from typing import Optional

from sqlalchemy import and_, or_

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.problem import Problem
from app.models.enums import ProblemStatusEnum

THRESHOLD = 0.6
EMBEDDING_DIM = 384
_STOPWORDS = frozenset(
    "the and for are was were has have had been being not but with from that this these those there their they them "
    "our your you its all any can will would should could near over under into onto out off per very more most some "
    "such than then also just only too has does did who whom which what when where why how about after before again "
    "since still every each both few other another one two three please need needs".split()
)

# Check pgvector availability at import time
try:
    from pgvector.sqlalchemy import Vector
    from sqlalchemy import text
    _PGVECTOR_AVAILABLE = True
except ImportError:
    _PGVECTOR_AVAILABLE = False


# ---------------------------------------------------------------------------
# Token helpers
# ---------------------------------------------------------------------------
def _tokens(text: str) -> set:
    return set(re.findall(r"[a-z0-9]+", (text or "").lower()))


def _token_overlap(a: str, b: str) -> float:
    """Jaccard similarity (fallback when no embeddings)."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


# ---------------------------------------------------------------------------
# Embedding generation
# ---------------------------------------------------------------------------
def _cloudflare_embed(text: str) -> Optional[list[float]]:
    """Generate embedding via Cloudflare Workers AI."""
    if not settings.ai_enabled:
        return None
    try:
        from app.services.cloudflare_ai import _post
        result = _post(
            "@cf/baai/bge-small-en-v1.5",
            {"input": text},
            timeout=12,
        )
        if result and "data" in result and len(result["data"]) > 0:
            return result["data"][0].get("embedding")
        if result and "embedding" in result:
            return result["embedding"]
    except Exception:
        pass
    return None


def _heuristic_embed(text: str) -> list[float]:
    """Deterministic TF-IDF-inspired 384-dim vector as fallback.
    Uses token hashing into fixed buckets with log-frequency weighting."""
    # Skip filler words and hash the whole word: sharing "the", "and" or a 4-letter prefix
    # must not make two unrelated complaints look alike when Cloudflare is unavailable.
    tokens = {t for t in _tokens(text) if t not in _STOPWORDS and len(t) > 2}
    vec = [0.0] * EMBEDDING_DIM
    for tok in tokens:
        h = int.from_bytes(hashlib.md5(tok.encode()).digest()[:4], "big")
        idx = h % EMBEDDING_DIM
        # Simple log-frequency weighting
        vec[idx] += 1.0 + math.log(1 + len(tok))
    # L2 normalize
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def generate_embedding(text: str) -> list[float]:
    """Return a 384-dim embedding for the given text."""
    emb = _cloudflare_embed(text)
    if emb and len(emb) == EMBEDDING_DIM:
        return emb
    return _heuristic_embed(text)


# ---------------------------------------------------------------------------
# Place + issue rules
# ---------------------------------------------------------------------------
SAME_SPOT_M = 150     # GPS error and "opposite side of the road" still count as the same spot
SAME_AREA_M = 500     # beyond this, two pins are two places whatever the words say

# Minimum text similarity for each case. Embeddings (cosine) are generous, token overlap (Jaccard) is not.
_NEEDS = {
    "cosine": {"spot_same_issue": 0.60, "spot_other": 0.78, "area_same_issue": 0.75, "area_other": 0.85, "unplaced": THRESHOLD},
    "jaccard": {"spot_same_issue": 0.15, "spot_other": 0.35, "area_same_issue": 0.45, "area_other": 0.60, "unplaced": THRESHOLD},
}
# Statuses of a problem that is still being dealt with. A solved or rejected one is not a "same problem".
ACTIVE = (
    ProblemStatusEnum.OPEN, ProblemStatusEnum.VALIDATED, ProblemStatusEnum.IN_REVIEW,
    ProblemStatusEnum.PROPOSAL_SUBMITTED, ProblemStatusEnum.IN_COLLABORATION,
    ProblemStatusEnum.PROTOTYPE, ProblemStatusEnum.PILOT,
)


def distance_m(lat1, lon1, lat2, lon2) -> float:
    """Great-circle distance in metres."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = math.sin((p2 - p1) / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lon2 - lon1) / 2) ** 2
    return 6371000.0 * 2 * math.asin(math.sqrt(a))


def _norm_address(a: Optional[str]) -> str:
    return " ".join(sorted(_tokens(a) - _STOPWORDS))


def _category(c: Optional[str]) -> str:
    return (c or "").strip().lower()


def is_same_problem(similarity: float, *, method: str, metres: Optional[float], same_address: bool, same_category: bool) -> Optional[str]:
    """The reason two reports are one problem, or None. `metres` is None when either has no map pin."""
    need = _NEEDS[method]
    if metres is not None:
        if metres > SAME_AREA_M:
            return None
        if metres <= SAME_SPOT_M:
            ok = similarity >= need["spot_same_issue" if same_category else "spot_other"]
            return "same place and same issue" if ok else None
        ok = similarity >= need["area_same_issue" if same_category else "area_other"]
        return "nearby and the same issue" if ok else None
    # No pin on one of them: the typed address is all we have.
    if same_address and similarity >= need["spot_same_issue" if same_category else "area_same_issue"]:
        return "same address and same issue"
    return "same issue described" if similarity >= need["unplaced"] else None


def _pgvector_candidates(db: Session, embedding: list[float], problem: Problem, threshold: float) -> list[dict]:
    """Use pgvector <=> (cosine distance) to find similar problems, then keep the ones that are in the same place."""
    if not _PGVECTOR_AVAILABLE:
        return []
    try:
        floor = 1.0 - 0.9  # cheap pre-cut; the place rules decide
        rows = (
            db.query(
                Problem.id, Problem.title, Problem.address, Problem.latitude, Problem.longitude, Problem.ai_category,
                text("embedding <=> :emb ::vector AS distance").bindparams(emb=json.dumps(embedding)),
            )
            .filter(Problem.id != problem.id)
            .filter(Problem.embedding.isnot(None))
            .filter(Problem.deleted_at.is_(None))
            .filter(Problem.status.in_(ACTIVE))
            .filter(text("embedding <=> :emb2 ::vector < :cutoff").bindparams(emb2=json.dumps(embedding), cutoff=1.0 - min(threshold, 0.55)))
            .order_by(text("embedding <=> :emb3 ::vector").bindparams(emb3=json.dumps(embedding)))
            .limit(50)
            .all()
        )
    except Exception:
        return []  # the pgvector column may not exist yet
    out = []
    for pid, title, address, lat, lon, cat, dist in rows:
        sim = 1.0 - (float(dist) if dist is not None else 1.0)
        reason = _judge(problem, sim, "cosine", address, lat, lon, cat)
        if reason:
            out.append({"problem_id": pid, "title": title, "address": address, "similarity": round(sim, 4),
                        "method": "pgvector_cosine", "reason": reason, **_dist(problem, lat, lon)})
    return out


def _dist(problem: Problem, lat, lon) -> dict:
    if None in (problem.latitude, problem.longitude, lat, lon):
        return {}
    return {"distance_m": round(distance_m(problem.latitude, problem.longitude, lat, lon))}


def _judge(problem: Problem, sim: float, method: str, address, lat, lon, category) -> Optional[str]:
    pinned = None not in (problem.latitude, problem.longitude, lat, lon)
    metres = distance_m(problem.latitude, problem.longitude, lat, lon) if pinned else None
    same_addr = bool(_norm_address(problem.address)) and _norm_address(problem.address) == _norm_address(address)
    same_cat = bool(_category(problem.ai_category)) and _category(problem.ai_category) == _category(category)
    return is_same_problem(sim, method=method, metres=metres, same_address=same_addr, same_category=same_cat)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def find_duplicates(db: Session, problem: Problem, threshold: float = THRESHOLD) -> list[dict]:
    """Likely duplicates of `problem`, best first: {problem_id, title, similarity, method, reason, distance_m}.

    Only problems still being handled count, and only ones in the same place (see `is_same_problem`).
    Pinned reports are compared by distance; reports without a pin by their typed address.
    """
    text_content = f"{problem.title} {problem.description} {problem.evidence_text or ''}"

    # --- Path 1: pgvector embedding search ---
    pgvector_results = _pgvector_candidates(db, generate_embedding(text_content), problem, threshold)
    if pgvector_results:
        return pgvector_results

    # --- Path 2: token overlap, on a bounded set of candidates ---
    q = (
        db.query(Problem.id, Problem.title, Problem.description, Problem.address, Problem.latitude, Problem.longitude, Problem.ai_category)
        .filter(Problem.status.in_(ACTIVE), Problem.id != problem.id, Problem.deleted_at.is_(None))
    )
    if problem.latitude is not None and problem.longitude is not None:
        # About SAME_AREA_M each way. Unpinned candidates stay in: they are judged by address.
        dlat = SAME_AREA_M / 111_000.0
        dlon = dlat / max(math.cos(math.radians(problem.latitude)), 0.2)
        q = q.filter(or_(
            Problem.latitude.is_(None), Problem.longitude.is_(None),
            and_(Problem.latitude.between(problem.latitude - dlat, problem.latitude + dlat),
                 Problem.longitude.between(problem.longitude - dlon, problem.longitude + dlon)),
        ))
    results = []
    for cid, title, desc, addr, lat, lon, cat in q.order_by(Problem.created_at.desc()).limit(500).all():
        sim = _token_overlap(text_content, f"{title} {desc}")
        reason = _judge(problem, sim, "jaccard", addr, lat, lon, cat)
        if reason:
            results.append({"problem_id": cid, "title": title, "address": addr, "similarity": round(sim, 4),
                            "method": "jaccard_token", "reason": reason, **_dist(problem, lat, lon)})
    results.sort(key=lambda x: (x.get("distance_m", 10**9) > SAME_SPOT_M, -x["similarity"]))
    return results
