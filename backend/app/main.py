import asyncio
import logging
import sys
from pathlib import Path
from contextlib import asynccontextmanager

# Ensure backend directory is in sys.path so 'app.*' imports work from anywhere
backend_dir = Path(__file__).resolve().parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import ensure_pgvector

# At import, not in the lifespan: serverless hosts may never run the lifespan.
settings.require_safe_for_production()

async def _escalation_loop():
    """Every so often, move complaints past their deadline up to the parent office."""
    from app.core.database import SessionLocal
    from app.services import grievance_routing as gr

    def once():
        with SessionLocal() as db:
            return gr.auto_escalate_overdue(db)

    while True:
        await asyncio.sleep(settings.AUTO_ESCALATE_MINUTES * 60)
        try:
            await asyncio.to_thread(once)
        except Exception:  # noqa: BLE001 - never let the timer die
            logging.getLogger("escalation").exception("auto-escalation failed")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: enable pgvector if available
    ensure_pgvector()
    task = asyncio.create_task(_escalation_loop()) if settings.AUTO_ESCALATE_MINUTES > 0 else None
    yield
    if task:
        task.cancel()

app = FastAPI(title="Socio Connect", version="0.1.0", lifespan=lifespan)

# CORS configuration - properly handles deployment scenarios
cors_origins = settings.cors_origins_list
# Allow every origin when CORS_ORIGINS=* (dev) or when no explicit origins are set.
# With allow_credentials=True, "*" must be handled via origin regex so Starlette
# echoes the caller's Origin instead of returning a literal "*" (which browsers
# reject for credentialed requests).
allow_all_origins = not cors_origins or "*" in cors_origins

cors_kwargs = dict(
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["*"],
)
if allow_all_origins:
    app.add_middleware(CORSMiddleware, allow_origin_regex=".*", **cors_kwargs)
else:
    app.add_middleware(CORSMiddleware, allow_origins=cors_origins, **cors_kwargs)

# Serve uploaded evidence media (local backend only — S3 files are served
# straight from the bucket / CDN via their public file_url).
if not settings.storage_is_s3:
    import os
    UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "uploads")
    try:
        os.makedirs(UPLOAD_DIR, exist_ok=True)
        app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
    except Exception:
        # On read-only/serverless filesystems (e.g. Vercel) we can't guarantee a
        # writable uploads dir; skip mounting so the API still boots.
        pass


@app.get("/health", tags=["meta"])
def health():
    return {"status": "ok"}


app.include_router(api_router, prefix="/api/v1")
