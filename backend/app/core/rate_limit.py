"""A small per-address request limit for the endpoints people could hammer (sign-in, codes, sign-up).

In memory, per server process: it stops a script guessing passwords or codes from one address; behind several
servers each keeps its own count, so put a real limit at the proxy as well when you scale out.
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[tuple[str, str], deque] = defaultdict(deque)
_lock = threading.Lock()


def reset() -> None:
    with _lock:
        _hits.clear()


def limit(name: str, per_minute: int):
    """Dependency: allow `per_minute` calls of `name` from one address, then answer 429."""

    def _check(request: Request) -> None:
        ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
              or (request.client.host if request.client else "unknown"))
        now = time.monotonic()
        with _lock:
            q = _hits[(name, ip)]
            while q and now - q[0] > 60:
                q.popleft()
            if len(q) >= per_minute:
                retry = int(60 - (now - q[0])) + 1
                raise HTTPException(status_code=429, detail=f"Too many tries. Wait {retry}s and try again.", headers={"Retry-After": str(retry)})
            q.append(now)

    return _check
