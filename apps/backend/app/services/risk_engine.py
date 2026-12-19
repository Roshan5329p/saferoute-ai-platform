"""Multi-layer Road Segment Safety Intelligence Engine.

Clearly distinguishes all 5 layers in every response:
  1. ML Calibrated Historical Severity Prior (saferoute_ml.SeverityPredictor + SHAP)
  2. Deterministic OSM Road Geometry Metrics (curvature, radius, junctions, width, lighting)
  3. Vehicle-Specific Rule Adjustments (explicitly rule_based — NOT separate ML models)
  4. Community Hazards: strictly separates Verified Hazards vs Unverified Pending Reports
  5. Unknown / Insufficient Data Gate (NEVER marks missing data as Low Risk)
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from saferoute_ml.mapping import map_open_meteo_to_weather, map_osm_to_ml_features
from saferoute_ml.schemas import RoadSegmentMLInput

from app.db.models import HazardReport, RoadSegment
from app.services.ml_service import ml_service

IST = ZoneInfo("Asia/Kolkata")

TWO_WHEELER_SENSITIVE_HAZARDS = {
    "pothole",
    "loose_gravel",
    "oil_spill",
    "sand",
    "uneven_edge",
    "speed_breaker",
    "waterlogging",
    "damaged_road",
}
CAR_SENSITIVE_HAZARDS = {"flooding", "waterlogging", "fallen_tree", "obstruction", "dangerous_curve", "pothole"}
HEAVY_SENSITIVE_HAZARDS = {"narrow_bridge", "obstruction", "fallen_tree", "flooding", "dangerous_curve", "damaged_road"}

RISK_RANK = {"unknown": 0, "low": 1, "medium": 2, "high": 3}


def _irc_day_of_week(dt: datetime) -> int:
    # Python weekday(): Mon=0..Sun=6 -> IRC:53: 1=Sun, 2=Mon..7=Sat
    return ((dt.weekday() + 1) % 7) + 1


def _compute_speed_advisory(
    segment: RoadSegment,
    vehicle: str,
    weather_cat: str,
    verified_hazards: list[HazardReport],
) -> dict[str, Any]:
    """Return a cautious non-statutory speed advisory when supported by real factors."""
    factors: list[str] = []
    advisory_kph: int | None = None

    def lower_to(target: int, reason: str) -> None:
        nonlocal advisory_kph
        factors.append(reason)
        if advisory_kph is None or target < advisory_kph:
            advisory_kph = target

    if segment.min_curve_radius_m is not None:
        if segment.min_curve_radius_m < 80:
            lower_to(35 if vehicle != "heavy_vehicle" else 25, f"Tight curve radius (~{segment.min_curve_radius_m:.0f} m)")
        elif segment.min_curve_radius_m < 180:
            lower_to(50 if vehicle != "heavy_vehicle" else 40, f"Moderate curve radius (~{segment.min_curve_radius_m:.0f} m)")

    if segment.curvature_deg_per_100m is not None and segment.curvature_deg_per_100m >= 35:
        lower_to(40 if vehicle != "heavy_vehicle" else 30, f"Sharp curvature ({segment.curvature_deg_per_100m:.1f}°/100m)")

    if weather_cat == "rain_heavy":
        lower_to(45 if vehicle != "heavy_vehicle" else 40, "Heavy rain reduces traction & braking distance")
    elif weather_cat in {"fog_mist"}:
        lower_to(40, "Fog/low visibility")
    elif weather_cat == "rain_light":
        lower_to(60 if vehicle != "heavy_vehicle" else 50, "Wet road surface (light rain)")

    high_haz = [h for h in verified_hazards if h.severity_hint == "high"]
    if high_haz:
        lower_to(30 if vehicle == "two_wheeler" else 40, f"{len(high_haz)} verified high-severity hazard(s) on segment")
    elif verified_hazards:
        lower_to(45, f"{len(verified_hazards)} verified hazard(s) reported on segment")

    if advisory_kph is None:
        return {
            "recommended_max_kph": None,
            "is_statutory_limit": False,
            "disclaimer": "Advisory only — never a statutory speed limit. Observe posted IRC/NHAI road signs.",
            "factors": ["No specific curve, severe-weather, or verified-hazard advisory triggered."],
        }

    return {
        "recommended_max_kph": advisory_kph,
        "is_statutory_limit": False,
        "disclaimer": "Cautious safety advisory only — NOT a legal/statutory speed limit. Always follow posted signs.",
        "factors": factors,
    }


def assess_segment(
    segment: RoadSegment,
    vehicle_category: str,
    hazards: list[HazardReport],
    weather: dict[str, Any] | None = None,
    traffic: dict[str, Any] | None = None,
    now_local: datetime | None = None,
    include_shap: bool = True,
) -> dict[str, Any]:
    now_ist = now_local or datetime.now(IST)
    weather_data = weather or {"status": "unavailable"}
    traffic_data = traffic or {"status": "unavailable"}

    # Separate verified hazards from unverified community reports (CRITICAL safety distinction)
    verified_hazards = [h for h in hazards if h.status == "verified"]
    unverified_reports = [h for h in hazards if h.status == "pending"]

    # Map real weather to ML category
    weather_cat = (
        map_open_meteo_to_weather(
            weather_code=weather_data.get("weather_code"),
            rain_mm=weather_data.get("rain_mm"),
            visibility_m=weather_data.get("visibility_m"),
            wind_kph=weather_data.get("wind_kph"),
            temp_c=weather_data.get("temp_c"),
        )
        if weather_data.get("status") == "available"
        else "unknown"
    )

    # Map real OSM geometry to ML features
    osm_mapped = map_osm_to_ml_features(
        highway_class=segment.highway_class,
        lanes=segment.lanes,
        is_divided=segment.is_divided,
        curvature_deg_per_100m=segment.curvature_deg_per_100m,
        is_urban=segment.is_urban,
    )

    # Layer 1: ML Calibrated Historical Severity Prior
    ml_inp = RoadSegmentMLInput(
        area_type=osm_mapped["area_type"],  # type: ignore[arg-type]
        road_feature=osm_mapped["road_feature"],  # type: ignore[arg-type]
        road_condition=osm_mapped["road_condition"],  # type: ignore[arg-type]
        weather_condition=weather_cat,
        vehicle_category=vehicle_category,  # type: ignore[arg-type]
        hour=now_ist.hour,
        day_of_week=_irc_day_of_week(now_ist),
        month=now_ist.month,
        highway_class=segment.highway_class,
    )
    ml_pred = ml_service.predict(ml_inp, include_shap=include_shap)

    # Layer 2 & 3: Transparent Rule-Based Vehicle & Context Adjustments
    rule_adjustments: list[dict[str, Any]] = []
    score_delta = 0.0
    vehicle_suitable = True
    prohibition_reason: str | None = None

    is_night = now_ist.hour >= 18 or now_ist.hour < 6

    if segment.curvature_deg_per_100m is not None and segment.curvature_deg_per_100m >= 35.0:
        d = 0.14 if vehicle_category == "two_wheeler" else 0.12 if vehicle_category == "heavy_vehicle" else 0.08
        score_delta += d
        rule_adjustments.append(
            {"rule": "sharp_curve_geometry", "source": "rule_based_osm_geometry", "impact": round(d, 3), "reason": f"Sharp horizontal curvature ({segment.curvature_deg_per_100m:.1f}°/100m)."}
        )
    elif segment.curvature_deg_per_100m is not None and segment.curvature_deg_per_100m >= 18.0:
        d = 0.05
        score_delta += d
        rule_adjustments.append(
            {"rule": "moderate_curve_geometry", "source": "rule_based_osm_geometry", "impact": round(d, 3), "reason": f"Curved stretch ({segment.curvature_deg_per_100m:.1f}°/100m)."}
        )

    if segment.junction_density_per_km is not None and segment.junction_density_per_km >= 3.0:
        d = 0.06
        score_delta += d
        rule_adjustments.append(
            {"rule": "high_junction_density", "source": "rule_based_osm_geometry", "impact": round(d, 3), "reason": f"Frequent turnings/junctions ({segment.junction_density_per_km:.1f}/km)."}
        )

    if is_night and segment.is_lit is False:
        d = 0.09 if vehicle_category == "two_wheeler" else 0.05
        score_delta += d
        rule_adjustments.append(
            {"rule": "unlit_night_stretch", "source": "rule_based_context", "impact": round(d, 3), "reason": "Unlit road during night hours reduces hazard visibility."}
        )

    if weather_cat in {"rain_heavy", "fog_mist"}:
        d = 0.12 if vehicle_category == "two_wheeler" else 0.09
        score_delta += d
        rule_adjustments.append(
            {"rule": "severe_weather_adjustment", "source": "rule_based_live_weather", "impact": round(d, 3), "reason": f"Active {weather_cat.replace('_', ' ')} increases braking distance & skidding risk."}
        )
    elif weather_cat == "rain_light":
        d = 0.07 if vehicle_category == "two_wheeler" else 0.04
        score_delta += d
        rule_adjustments.append(
            {"rule": "wet_surface_adjustment", "source": "rule_based_live_weather", "impact": round(d, 3), "reason": "Wet road surface reduces tire grip."}
        )

    if vehicle_category == "heavy_vehicle":
        if segment.hgv_restricted or (segment.width_m is not None and segment.width_m < 6.0):
            vehicle_suitable = False
            prohibition_reason = "Restricted/narrow stretch unsuitable for Heavy Vehicles (buses/trucks)."
            score_delta += 0.25
            rule_adjustments.append(
                {"rule": "hgv_restriction_violation", "source": "rule_based_vehicle_compat", "impact": 0.25, "reason": prohibition_reason}
            )

    # Layer 4: Verified Hazards (only verified hazards adjust score!)
    for h in verified_hazards:
        sev_base = 0.16 if h.severity_hint == "high" else 0.09 if h.severity_hint == "medium" else 0.04
        if vehicle_category == "two_wheeler" and h.category in TWO_WHEELER_SENSITIVE_HAZARDS:
            sev_base += 0.06
        elif vehicle_category == "car" and h.category in CAR_SENSITIVE_HAZARDS:
            sev_base += 0.03
        elif vehicle_category == "heavy_vehicle" and h.category in HEAVY_SENSITIVE_HAZARDS:
            sev_base += 0.05
        score_delta += sev_base
        rule_adjustments.append(
            {
                "rule": f"verified_hazard_{h.category}",
                "source": "verified_community_hazard",
                "impact": round(sev_base, 3),
                "reason": f"Verified {h.category.replace('_', ' ')} ({h.severity_hint} severity).",
            }
        )

    # Unknown / Insufficient Data Gate — NEVER classify unknown roads as Low Risk!
    if segment.data_completeness_score < 0.35 and ml_pred.insufficient_data and not verified_hazards:
        final_risk = "unknown"
        final_confidence = "insufficient"
        composite_score: float | None = None
    else:
        base_prior = ml_pred.ml_severity_probability if ml_pred.ml_severity_probability is not None else 0.44
        composite_score = round(min(0.98, max(0.05, base_prior + score_delta)), 4)

        low_thr = float((ml_pred.thresholds_used or {}).get("low_threshold", 0.38))
        high_thr = float((ml_pred.thresholds_used or {}).get("high_threshold", 0.463))

        if not vehicle_suitable or composite_score >= high_thr + 0.06 or (len(verified_hazards) > 0 and any(h.severity_hint == "high" for h in verified_hazards)):
            final_risk = "high"
        elif composite_score >= low_thr + 0.02 or score_delta >= 0.06:
            final_risk = "medium"
        else:
            final_risk = "low"

        if segment.data_completeness_score < 0.5 or ml_pred.domain_shift_warning or ml_pred.insufficient_data:
            final_confidence = "low"
        elif weather_data.get("status") != "available" or segment.is_lit is None:
            final_confidence = "medium"
        else:
            final_confidence = "high"

    precautions: list[str] = []
    if final_risk == "unknown":
        precautions.append("Limited road data coverage — proceed defensively and obey posted signage.")
    if vehicle_category == "two_wheeler" and (weather_cat in {"rain_light", "rain_heavy"} or any(h.category in {"pothole", "loose_gravel", "oil_spill", "waterlogging"} for h in verified_hazards)):
        precautions.append("Reduce lean angle and maintain longer stopping distance; watch for loose/wet patches.")
    if not vehicle_suitable:
        precautions.append("Avoid this segment in a Heavy Vehicle; use designated divided highway corridor.")
    if is_night and segment.is_lit is not True:
        precautions.append("Poor/unverified lighting — use appropriate beam and anticipate unlit obstacles/VRUs.")
    if unverified_reports:
        precautions.append(f"{len(unverified_reports)} unverified community report(s) pending authority review nearby.")
    if not precautions:
        precautions.append("Maintain defensive spacing and watch for unexpected rural/highway crossings.")

    speed_advisory = _compute_speed_advisory(segment, vehicle_category, weather_cat, verified_hazards)

    def _serialize_hazard(h: HazardReport) -> dict[str, Any]:
        return {
            "id": h.id,
            "category": h.category,
            "severity_hint": h.severity_hint,
            "description": h.description,
            "status": h.status,
            "lat": h.lat,
            "lon": h.lon,
            "reported_at": h.reported_at.isoformat() if h.reported_at else None,
            "is_verified": h.status == "verified",
        }

    return {
        "segment_id": segment.id,
        "road_name": segment.road_name,
        "corridor_tag": segment.corridor_tag,
        "highway_class": segment.highway_class,
        "vehicle_category": vehicle_category,
        "vehicle_suitable": vehicle_suitable,
        "prohibition_reason": prohibition_reason,
        "final_risk_category": final_risk,
        "composite_risk_score": composite_score,
        "confidence_level": final_confidence,
        "data_completeness_score": segment.data_completeness_score,
        "geometry_metrics": {
            "length_m": segment.length_m,
            "lanes": segment.lanes,
            "width_m": segment.width_m,
            "surface": segment.surface,
            "is_divided": segment.is_divided,
            "is_bridge": segment.is_bridge,
            "is_lit": segment.is_lit,
            "maxspeed_kph": segment.maxspeed_kph,
            "hgv_restricted": segment.hgv_restricted,
            "curvature_deg_per_100m": segment.curvature_deg_per_100m,
            "min_curve_radius_m": segment.min_curve_radius_m,
            "junction_density_per_km": segment.junction_density_per_km,
            "historical_crash_context": segment.historical_crash_context,
        },
        "ml_prediction": ml_pred.model_dump(),
        "rule_adjustments": rule_adjustments,
        "verified_hazards": [_serialize_hazard(h) for h in verified_hazards],
        "unverified_reports": [_serialize_hazard(h) for h in unverified_reports],
        "weather_context": weather_data,
        "traffic_context": traffic_data,
        "speed_advisory": speed_advisory,
        "precautions": precautions,
        "sources": {
            "geometry": segment.source,
            "ml_prior": f"{ml_pred.model_version} (10.5281/zenodo.16946653)",
            "weather": weather_data.get("provider"),
            "traffic": traffic_data.get("provider"),
        },
        "last_updated": datetime.now(timezone.utc).isoformat(),
    }
