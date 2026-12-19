"""Road segment safety intelligence endpoints (GeoJSON FeatureCollection + full segment profile)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.db.models import HazardReport, RoadSegment
from app.db.session import get_db
from app.services.context_clients import fetch_traffic, fetch_weather
from app.services.risk_engine import assess_segment

router = APIRouter(prefix="/segments", tags=["segments"])


@router.get("")
def list_segments_geojson(
    bbox: str | None = Query(default=None, description="minLon,minLat,maxLon,maxLat"),
    corridor: str | None = Query(default=None),
    vehicle: str = Query(default="two_wheeler", pattern="^(two_wheeler|car|heavy_vehicle)$"),
    include_live_weather: bool = Query(default=True),
    limit: int | None = Query(default=None, ge=1, le=500),
    db: Session = Depends(get_db),
) -> dict:
    q = db.query(RoadSegment)
    if corridor:
        q = q.filter(RoadSegment.corridor_tag == corridor)
    if bbox:
        try:
            min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox.split(",")]
            q = q.filter(
                RoadSegment.centroid_lon >= min_lon,
                RoadSegment.centroid_lon <= max_lon,
                RoadSegment.centroid_lat >= min_lat,
                RoadSegment.centroid_lat <= max_lat,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid bbox format.") from exc

    if limit is not None:
        q = q.limit(limit)
    segments = q.all()
    if not segments:
        return {"type": "FeatureCollection", "features": [], "vehicle_category": vehicle}

    # Fetch weather once per corridor region for fast interactive map loads
    weather_by_corridor: dict[str, dict] = {}
    if include_live_weather:
        for seg in segments:
            if seg.corridor_tag not in weather_by_corridor:
                weather_by_corridor[seg.corridor_tag] = fetch_weather(seg.centroid_lat, seg.centroid_lon)

    hazards = (
        db.query(HazardReport)
        .filter(HazardReport.status.in_(["verified", "pending"]))
        .all()
    )
    haz_by_seg: dict[str, list[HazardReport]] = {}
    for h in hazards:
        if h.segment_id:
            haz_by_seg.setdefault(h.segment_id, []).append(h)

    features = []
    for seg in segments:
        weather = weather_by_corridor.get(seg.corridor_tag, {"status": "unavailable"})
        a = assess_segment(
            seg,
            vehicle_category=vehicle,
            hazards=haz_by_seg.get(seg.id, []),
            weather=weather,
            include_shap=False,
        )
        features.append(
            {
                "type": "Feature",
                "id": seg.id,
                "geometry": seg.geom,
                "properties": {
                    "segment_id": seg.id,
                    "road_name": seg.road_name,
                    "corridor_tag": seg.corridor_tag,
                    "highway_class": seg.highway_class,
                    "length_m": seg.length_m,
                    "risk_category": a["final_risk_category"],
                    "composite_risk_score": a["composite_risk_score"],
                    "ml_severity_prob": a["ml_prediction"]["ml_severity_probability"],
                    "confidence_level": a["confidence_level"],
                    "data_completeness_score": a["data_completeness_score"],
                    "vehicle_suitable": a["vehicle_suitable"],
                    "verified_hazard_count": len(a["verified_hazards"]),
                    "unverified_report_count": len(a["unverified_reports"]),
                    "curvature_deg_per_100m": seg.curvature_deg_per_100m,
                    "centroid_lat": seg.centroid_lat,
                    "centroid_lon": seg.centroid_lon,
                },
            }
        )

    return {
        "type": "FeatureCollection",
        "vehicle_category": vehicle,
        "count": len(features),
        "features": features,
    }


@router.get("/{segment_id}")
def get_segment_profile(
    segment_id: str,
    vehicle: str = Query(default="two_wheeler", pattern="^(two_wheeler|car|heavy_vehicle)$"),
    db: Session = Depends(get_db),
) -> dict:
    seg = db.query(RoadSegment).filter(RoadSegment.id == segment_id).first()
    if seg is None:
        raise HTTPException(status_code=404, detail=f"Road segment '{segment_id}' not found.")

    hazards = (
        db.query(HazardReport)
        .filter(
            HazardReport.segment_id == segment_id,
            HazardReport.status.in_(["verified", "pending"]),
        )
        .order_by(HazardReport.reported_at.desc())
        .all()
    )
    weather = fetch_weather(seg.centroid_lat, seg.centroid_lon)
    traffic = fetch_traffic(seg.centroid_lat, seg.centroid_lon)
    profile = assess_segment(seg, vehicle_category=vehicle, hazards=hazards, weather=weather, traffic=traffic)
    profile["geometry"] = seg.geom
    return profile
