"""Live Weather & Traffic context proxies (honest availability reporting)."""

from __future__ import annotations

from fastapi import APIRouter, Query

from app.services.context_clients import fetch_traffic, fetch_weather

router = APIRouter(prefix="/context", tags=["context"])


@router.get("/weather")
def get_weather(
    lat: float = Query(default=12.9915, ge=-90, le=90),
    lon: float = Query(default=80.2337, ge=-180, le=180),
) -> dict:
    return fetch_weather(lat, lon)


@router.get("/traffic")
def get_traffic(
    lat: float = Query(default=12.9915, ge=-90, le=90),
    lon: float = Query(default=80.2337, ge=-180, le=180),
) -> dict:
    return fetch_traffic(lat, lon)
