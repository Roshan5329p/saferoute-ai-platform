"""SafeRoute AI — Shared FastAPI Entrypoint."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from sqlalchemy import inspect, text

from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.db.models import RoadSegment
from app.db.session import Base, SessionLocal, engine
from app.routers import admin, auth, context, ml, navigation, reports, routes, segments, vehicles
from app.services.ml_service import ml_service

logger = logging.getLogger(__name__)
settings = get_settings()
limiter = Limiter(key_func=get_remote_address, default_limits=["120/minute"])


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    logger.info("Starting %s v%s", settings.APP_NAME, settings.APP_VERSION)
    if not settings.is_postgres or not inspect(engine).has_table("road_segments"):
        Base.metadata.create_all(bind=engine)
    ml_service.load()
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Shared AI-powered road safety intelligence, risk-aware routing, "
        "hazard moderation, and mobile navigation API for SafeRoute AI."
    ),
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=r"^https://.*\.pages\.dev$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health_check() -> dict:
    db_ok = False
    segment_count = 0
    postgis_active = False
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
        segment_count = db.query(RoadSegment).count()
        if settings.is_postgres:
            res = db.execute(text("SELECT PostGIS_Version()")).scalar()
            postgis_active = bool(res)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Health DB check error: %s", exc)
    finally:
        db.close()

    return {
        "status": "ok" if db_ok else "degraded",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": "postgresql+postgis" if settings.is_postgres else "sqlite_local_dev",
        "database_connected": db_ok,
        "postgis_active": postgis_active,
        "road_segments_loaded": segment_count,
        "ml_model_loaded": ml_service.predictor is not None,
        "ml_model_version": ml_service.predictor.model_version if ml_service.predictor else None,
        "external_providers": {
            "weather": "open-meteo (https, zero-key)",
            "routing": "openrouteservice" if settings.ORS_API_KEY else "osrm_public_demo_fallback",
            "traffic": "tomtom" if settings.TOMTOM_API_KEY else "unavailable (no TOMTOM_API_KEY)",
            "geocoding": "photon_osm",
        },
    }


app.include_router(auth.router)
app.include_router(vehicles.router)
app.include_router(segments.router)
app.include_router(routes.router)
app.include_router(ml.router)
app.include_router(navigation.router)
app.include_router(reports.router)
app.include_router(context.router)
app.include_router(admin.router)
