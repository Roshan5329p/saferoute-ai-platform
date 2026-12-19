"""Live HTTPS proxies for Weather (Open-Meteo), Traffic (TomTom), and Geocoding (Photon).

Never fabricates live weather or live traffic. Returns explicit status='unavailable'
when an API key is missing or an upstream provider is unreachable.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timezone
from typing import Any

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)

# In-memory TTL caches (keyed by rounded lat/lon grid) to be polite to public APIs
_weather_cache: dict[tuple[float, float], tuple[float, dict[str, Any]]] = {}
_WEATHER_TTL_S = 900.0  # 15 minutes

_traffic_cache: dict[tuple[float, float], tuple[float, dict[str, Any]]] = {}
_TRAFFIC_TTL_S = 180.0  # 3 minutes

TN_LOCAL_LANDMARKS = [
    {"label": "IIT Madras, Chennai", "lat": 12.9915, "lon": 80.2337, "city": "Chennai", "state": "Tamil Nadu"},
    {"label": "Mahabalipuram (Mamallapuram)", "lat": 12.6208, "lon": 80.1945, "city": "Chengalpattu", "state": "Tamil Nadu"},
    {"label": "Kelambakkam (OMR)", "lat": 12.7871, "lon": 80.2275, "city": "Chengalpattu", "state": "Tamil Nadu"},
    {"label": "Chengalpattu Junction (NH-32)", "lat": 12.6819, "lon": 79.9765, "city": "Chengalpattu", "state": "Tamil Nadu"},
    {"label": "Guindy, Chennai", "lat": 13.0067, "lon": 80.2206, "city": "Chennai", "state": "Tamil Nadu"},
    {"label": "Thiruvanmiyur (ECR Start)", "lat": 12.9822, "lon": 80.2610, "city": "Chennai", "state": "Tamil Nadu"},
    {"label": "Tambaram, Chennai", "lat": 12.9249, "lon": 80.1000, "city": "Chennai", "state": "Tamil Nadu"},
    {"label": "Chengapally (NH-544)", "lat": 11.1270, "lon": 77.4540, "city": "Tiruppur", "state": "Tamil Nadu"},
    {"label": "Coimbatore Junction", "lat": 11.0168, "lon": 76.9558, "city": "Coimbatore", "state": "Tamil Nadu"},
    {"label": "Walayar Checkpost (NH-544)", "lat": 10.8380, "lon": 76.8470, "city": "Coimbatore / Palakkad", "state": "Tamil Nadu"},
    {"label": "Kovalam Beach Road", "lat": 12.7890, "lon": 80.2500, "city": "Chengalpattu", "state": "Tamil Nadu"},
    {"label": "Marina Beach, Chennai", "lat": 13.0500, "lon": 80.2824, "city": "Chennai", "state": "Tamil Nadu"},
    {"label": "Chennai Central Railway Station", "lat": 13.0827, "lon": 80.2707, "city": "Chennai", "state": "Tamil Nadu"},
]


def fetch_weather(lat: float, lon: float) -> dict[str, Any]:
    key = (round(lat, 2), round(lon, 2))
    now_mono = time.monotonic()
    cached = _weather_cache.get(key)
    if cached and (now_mono - cached[0]) < _WEATHER_TTL_S:
        return {**cached[1], "cached": True}

    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat:.4f}&longitude={lon:.4f}"
        "&current=temperature_2m,rain,precipitation,weather_code,visibility,wind_speed_10m,is_day"
        "&timezone=Asia%2FKolkata"
    )
    try:
        with httpx.Client(timeout=8.0, headers={"User-Agent": "SafeRouteAI/1.0"}) as client:
            resp = client.get(url)
            resp.raise_for_status()
            cur = resp.json().get("current", {})
        payload = {
            "status": "available",
            "provider": "open-meteo",
            "cached": False,
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "temp_c": cur.get("temperature_2m"),
            "rain_mm": cur.get("rain", cur.get("precipitation")),
            "visibility_m": cur.get("visibility"),
            "wind_kph": cur.get("wind_speed_10m"),
            "weather_code": cur.get("weather_code"),
            "is_day": bool(cur["is_day"]) if cur.get("is_day") is not None else None,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
        }
        _weather_cache[key] = (now_mono, payload)
        return payload
    except Exception as exc:  # noqa: BLE001
        logger.warning("Open-Meteo weather fetch failed: %s", exc)
        return {
            "status": "unavailable",
            "provider": "open-meteo",
            "cached": False,
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "temp_c": None,
            "rain_mm": None,
            "visibility_m": None,
            "wind_kph": None,
            "weather_code": None,
            "is_day": None,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "reason": "Live weather feed temporarily unreachable.",
        }


def fetch_traffic(lat: float, lon: float) -> dict[str, Any]:
    settings = get_settings()
    if not settings.TOMTOM_API_KEY:
        return {
            "status": "unavailable",
            "provider": "tomtom",
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "current_speed_kph": None,
            "free_flow_speed_kph": None,
            "congestion_ratio": None,
            "confidence": None,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "reason": (
                "TOMTOM_API_KEY not configured on backend. SafeRoute AI does NOT fabricate live traffic data."
            ),
        }

    key = (round(lat, 3), round(lon, 3))
    now_mono = time.monotonic()
    cached = _traffic_cache.get(key)
    if cached and (now_mono - cached[0]) < _TRAFFIC_TTL_S:
        return {**cached[1], "cached": True}

    url = (
        f"https://api.tomtom.com/traffic/services/4/flowSegmentData/absolute/10/json"
        f"?point={lat:.5f},{lon:.5f}&key={settings.TOMTOM_API_KEY}"
    )
    try:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(url)
            resp.raise_for_status()
            fsd = resp.json().get("flowSegmentData", {})
        cur_spd = fsd.get("currentSpeed")
        free_spd = fsd.get("freeFlowSpeed")
        ratio = round(cur_spd / free_spd, 2) if (cur_spd is not None and free_spd) else None
        payload = {
            "status": "available",
            "provider": "tomtom",
            "cached": False,
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "current_speed_kph": cur_spd,
            "free_flow_speed_kph": free_spd,
            "congestion_ratio": ratio,
            "confidence": fsd.get("confidence"),
            "road_closure": fsd.get("roadClosure"),
            "observed_at": datetime.now(timezone.utc).isoformat(),
        }
        _traffic_cache[key] = (now_mono, payload)
        return payload
    except Exception as exc:  # noqa: BLE001
        logger.warning("TomTom traffic fetch failed: %s", exc)
        return {
            "status": "unavailable",
            "provider": "tomtom",
            "lat": round(lat, 4),
            "lon": round(lon, 4),
            "current_speed_kph": None,
            "free_flow_speed_kph": None,
            "congestion_ratio": None,
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "reason": "TomTom live traffic API unreachable or quota exceeded.",
        }


def geocode_places(query: str, limit: int = 6) -> dict[str, Any]:
    q = query.strip()
    if len(q) < 2:
        return {"provider": "local_tn_presets", "results": TN_LOCAL_LANDMARKS[:limit]}

    # Check live Photon HTTPS geocoder biased near Tamil Nadu (12.5, 79.8)
    url = f"https://photon.komoot.io/api/?q={httpx.QueryParams({'q': q})['q']}&lat=12.5&lon=79.8&limit={limit}"
    try:
        with httpx.Client(
            timeout=7.0,
            headers={"User-Agent": "SafeRouteAI-Geocoder/1.0"},
        ) as client:
            resp = client.get(
                "https://photon.komoot.io/api/",
                params={"q": q, "lat": 12.5, "lon": 79.8, "limit": limit},
            )
            resp.raise_for_status()
            feats = resp.json().get("features", [])
        results = []
        for f in feats:
            props = f.get("properties", {})
            coords = f.get("geometry", {}).get("coordinates", [])
            if len(coords) != 2:
                continue
            parts = [props.get("name"), props.get("city") or props.get("county"), props.get("state")]
            label = ", ".join(str(p) for p in parts if p)
            results.append(
                {
                    "label": label or q,
                    "lat": round(float(coords[1]), 6),
                    "lon": round(float(coords[0]), 6),
                    "city": props.get("city") or props.get("county") or "",
                    "state": props.get("state") or "",
                }
            )
        if results:
            return {"provider": "photon_osm", "results": results}
    except Exception as exc:  # noqa: BLE001
        logger.warning("Photon geocode failed, checking TN local landmarks: %s", exc)

    ql = q.lower()
    matched = [lm for lm in TN_LOCAL_LANDMARKS if ql in lm["label"].lower() or ql in lm["city"].lower()]
    return {
        "provider": "local_tn_fallback",
        "results": matched[:limit],
        "note": "Live geocoder unavailable; showing verified Tamil Nadu reference landmarks." if not matched else "Matched local Tamil Nadu landmarks.",
    }
