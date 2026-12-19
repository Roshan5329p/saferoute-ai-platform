"""Real HTTPS routing integration (OpenRouteService primary + OSRM dev fallback).

Matches real road polylines against DB road_segments and active hazards, preserving
PEAK segment risk so a dangerous curve or blackspot is NEVER hidden in a route average.
"""

from __future__ import annotations

import logging
import math
from datetime import datetime, timezone
from typing import Any

import httpx
from shapely.geometry import LineString, shape
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import HazardReport, RoadSegment
from app.services.context_clients import fetch_traffic, fetch_weather
from app.services.risk_engine import RISK_RANK, assess_segment

logger = logging.getLogger(__name__)


def _fetch_ors_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    vehicle: str,
    api_key: str,
) -> list[dict[str, Any]]:
    profile = "driving-hgv" if vehicle == "heavy_vehicle" else "driving-car"
    url = f"https://api.openrouteservice.org/v2/directions/{profile}/geojson"
    body = {
        "coordinates": [[origin_lon, origin_lat], [dest_lon, dest_lat]],
        "alternative_routes": {"target_count": 3, "share_factor": 0.6},
    }
    headers = {"Authorization": api_key, "Content-Type": "application/json"}
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(url, json=body, headers=headers)
        resp.raise_for_status()
        data = resp.json()

    routes = []
    for feat in data.get("features", []):
        props = feat.get("properties", {}).get("summary", {})
        geom = feat.get("geometry", {})
        routes.append(
            {
                "provider": "openrouteservice",
                "distance_m": float(props.get("distance", 0.0)),
                "duration_s": float(props.get("duration", 0.0)),
                "geometry": geom,
            }
        )
    return routes


def _fetch_osrm_routes(
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
) -> list[dict[str, Any]]:
    url = (
        f"https://router.project-osrm.org/route/v1/driving/"
        f"{origin_lon:.6f},{origin_lat:.6f};{dest_lon:.6f},{dest_lat:.6f}"
        "?overview=full&geometries=geojson&alternatives=true&steps=false"
    )
    with httpx.Client(timeout=15.0, headers={"User-Agent": "SafeRouteAI/1.0"}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        data = resp.json()

    routes = []
    for r in data.get("routes", [])[:3]:
        routes.append(
            {
                "provider": "osrm_public_demo_fallback",
                "distance_m": float(r.get("distance", 0.0)),
                "duration_s": float(r.get("duration", 0.0)),
                "geometry": r["geometry"],
            }
        )
    return routes


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


def plan_and_compare_routes(
    db: Session,
    *,
    origin_lat: float,
    origin_lon: float,
    dest_lat: float,
    dest_lon: float,
    vehicle_category: str,
) -> dict[str, Any]:
    settings = get_settings()
    raw_routes: list[dict[str, Any]] = []
    provider_note = ""

    if settings.ORS_API_KEY:
        try:
            raw_routes = _fetch_ors_routes(
                origin_lat, origin_lon, dest_lat, dest_lon, vehicle_category, settings.ORS_API_KEY
            )
            provider_note = "Routed via OpenRouteService HTTPS API."
        except Exception as exc:  # noqa: BLE001
            logger.warning("ORS routing failed, falling back to OSRM: %s", exc)

    if not raw_routes:
        raw_routes = _fetch_osrm_routes(origin_lat, origin_lon, dest_lat, dest_lon)
        provider_note = (
            "Routed via OSRM public demo HTTPS fallback (dev/hackathon). Configure ORS_API_KEY for production SLA."
        )

    if not raw_routes:
        return {"routes": [], "provider_note": "No feasible driving routes returned by routing engine."}

    # Fetch live midpoint weather & traffic once per plan request
    mid_lat = (origin_lat + dest_lat) / 2.0
    mid_lon = (origin_lon + dest_lon) / 2.0
    weather = fetch_weather(mid_lat, mid_lon)
    traffic = fetch_traffic(mid_lat, mid_lon)

    # Load candidate segments & active hazards inside expanded route bbox
    all_segs = db.query(RoadSegment).all()
    all_hazards = (
        db.query(HazardReport)
        .filter(HazardReport.status.in_(["verified", "pending"]))
        .all()
    )
    hazards_by_seg: dict[str, list[HazardReport]] = {}
    for h in all_hazards:
        if h.segment_id:
            hazards_by_seg.setdefault(h.segment_id, []).append(h)

    analyzed_routes: list[dict[str, Any]] = []
    for idx, rr in enumerate(raw_routes):
        route_line = shape(rr["geometry"])
        assert isinstance(route_line, LineString)
        # Buffer ~0.0012 deg (~130 m) in WGS84 for fast segment overlap matching
        minx, miny, maxx, maxy = route_line.bounds
        pad = 0.003
        route_buf = route_line.buffer(0.0012)

        matched_assessments = []
        high_m = med_m = low_m = unk_m = 0.0
        verified_haz_count = 0
        unverified_haz_count = 0
        vehicle_suitable = True
        prohibition_reasons: list[str] = []
        peak_rank = 0
        peak_risk_label = "unknown"
        hotspots: list[dict[str, Any]] = []

        for seg in all_segs:
            if not (miny - pad <= seg.centroid_lat <= maxy + pad and minx - pad <= seg.centroid_lon <= maxx + pad):
                continue
            seg_geom = shape(seg.geom)
            if not route_buf.intersects(seg_geom):
                continue
            seg_haz = hazards_by_seg.get(seg.id, [])
            assessment = assess_segment(
                seg,
                vehicle_category=vehicle_category,
                hazards=seg_haz,
                weather=weather,
                traffic=traffic,
            )
            matched_assessments.append(assessment)
            rc = assessment["final_risk_category"]
            if rc == "high":
                high_m += seg.length_m
                hotspots.append(
                    {
                        "segment_id": seg.id,
                        "road_name": seg.road_name,
                        "risk_category": rc,
                        "score": assessment["composite_risk_score"],
                        "length_m": seg.length_m,
                        "lat": seg.centroid_lat,
                        "lon": seg.centroid_lon,
                        "reason": (
                            assessment["rule_adjustments"][0]["reason"]
                            if assessment["rule_adjustments"]
                            else "Elevated ML severity prior"
                        ),
                    }
                )
            elif rc == "medium":
                med_m += seg.length_m
            elif rc == "low":
                low_m += seg.length_m
            else:
                unk_m += seg.length_m

            if RISK_RANK.get(rc, 0) > peak_rank:
                peak_rank = RISK_RANK[rc]
                peak_risk_label = rc

            verified_haz_count += len(assessment["verified_hazards"])
            unverified_haz_count += len(assessment["unverified_reports"])
            if not assessment["vehicle_suitable"]:
                vehicle_suitable = False
                if assessment["prohibition_reason"]:
                    prohibition_reasons.append(f"{seg.road_name}: {assessment['prohibition_reason']}")

        total_dist_m = max(rr["distance_m"], 1.0)
        matched_m = high_m + med_m + low_m + unk_m
        # Unmatched stretch beyond curated corridor DB MUST be counted explicitly as unknown!
        unmatched_m = max(0.0, total_dist_m - matched_m)
        effective_unk_m = unk_m + unmatched_m

        # Sort hotspots worst-first (never hide a short dangerous curve!)
        hotspots.sort(key=lambda h: (h.get("score") or 0.0), reverse=True)

        # Compute exposure score strictly for route ranking (lower = lower estimated risk)
        exposure_index = (high_m * 3.0 + med_m * 1.3 + unk_m * 0.8 + unmatched_m * 0.5) / total_dist_m
        if not vehicle_suitable:
            exposure_index += 5.0

        confidence_pct = round(min(100.0, ((high_m + med_m + low_m) / total_dist_m) * 100.0), 1)

        analyzed_routes.append(
            {
                "route_index": idx,
                "label": f"Route {idx + 1}",
                "provider": rr["provider"],
                "distance_m": round(rr["distance_m"], 1),
                "distance_km": round(rr["distance_m"] / 1000.0, 2),
                "duration_s": round(rr["duration_s"], 1),
                "duration_min": round(rr["duration_s"] / 60.0, 1),
                "geometry": rr["geometry"],
                "vehicle_category": vehicle_category,
                "vehicle_suitable": vehicle_suitable,
                "prohibition_reasons": prohibition_reasons[:3],
                "peak_segment_risk": peak_risk_label if matched_assessments else "unknown",
                "exposure_index": round(exposure_index, 3),
                "matched_segment_count": len(matched_assessments),
                "breakdown_m": {
                    "low": round(low_m, 1),
                    "medium": round(med_m, 1),
                    "high": round(high_m, 1),
                    "unknown": round(effective_unk_m, 1),
                },
                "data_coverage_pct": confidence_pct,
                "unknown_coverage_pct": round(100.0 - confidence_pct, 1),
                "verified_hazard_count": verified_haz_count,
                "unverified_report_count": unverified_haz_count,
                "critical_hotspots": hotspots[:5],
                "badge": "",
            }
        )

    # Assign responsible transparent labels (never "100% safe"!)
    fastest_idx = min(range(len(analyzed_routes)), key=lambda i: analyzed_routes[i]["duration_s"])
    suitable_indices = [i for i, r in enumerate(analyzed_routes) if r["vehicle_suitable"]]
    if suitable_indices:
        safer_idx = min(suitable_indices, key=lambda i: analyzed_routes[i]["exposure_index"])
    else:
        safer_idx = None

    for i, r in enumerate(analyzed_routes):
        if not r["vehicle_suitable"]:
            r["badge"] = "Unsuitable for Vehicle"
        elif i == safer_idx and i == fastest_idx:
            r["badge"] = "Fastest & Lower Estimated Risk"
        elif i == safer_idx:
            r["badge"] = "Lower Estimated Risk"
        elif i == fastest_idx:
            r["badge"] = "Fastest"
        else:
            r["badge"] = "Alternative"

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "vehicle_category": vehicle_category,
        "provider_note": provider_note,
        "weather_context": weather,
        "traffic_context": traffic,
        "safety_wording_note": (
            "Comparative assessments describe lower/higher estimated risk based on available segment data. "
            "No route is guaranteed 100% safe."
        ),
        "routes": analyzed_routes,
    }
