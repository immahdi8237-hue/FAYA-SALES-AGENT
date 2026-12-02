"""FAYA Sales Agent — FastAPI application entrypoint.

Startup: create tables (dev) / verify schema, seed defaults, start the persistent scheduler.
Shutdown: stop the scheduler cleanly.

All API routes are mounted under /api. The root exposes a small JSON banner and /health a
liveness probe used by Docker and the frontend.
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("faya.main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.db.base import SessionLocal, init_db
    from app.db.seed import seed
    from app.scheduler.scheduler import shutdown_scheduler, start_scheduler

    init_db()
    db = SessionLocal()
    try:
        seed(db)
    finally:
        db.close()
    log.info("database initialized and seeded")

    if settings.scheduler_enabled:
        try:
            start_scheduler()
        except Exception:
            log.exception("scheduler failed to start; continuing without background jobs")
    yield
    shutdown_scheduler()
    log.info("shutdown complete")


app = FastAPI(
    title="FAYA Sales Agent API",
    description="پلتفرم خودکار فروش و تولید سرنخ فایاتک — API",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

_origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from app.api.router import api_router  # noqa: E402

app.include_router(api_router, prefix="/api")


@app.get("/health", tags=["system"])
def health() -> dict:
    return {"status": "ok", "app": settings.app_name, "environment": settings.environment}


@app.get("/", tags=["system"])
def root() -> dict:
    return {
        "app": settings.app_name,
        "brand_fa": "فایاتک",
        "version": "1.0.0",
        "docs": "/api/docs",
        "health": "/health",
    }
