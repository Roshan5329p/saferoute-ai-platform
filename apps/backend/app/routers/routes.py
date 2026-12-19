"""Maps, geocoding, and risk-aware route planning endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_optional_user
from app.db.models import RouteRecord, User
from app.db.session import get_db
from app.services.context_clients import TN_LOCAL_LANDMARKS, geocode_places
from app.services.routing_client import plan_and_compare_routes

router = APIRouter(prefix="/routes", tags=["routes"])


class RoutePlanRequest(BaseModel):
    origin_lat: float = Field(..., ge=-90, le=90)
    origin_lon: float = Field(..., ge=-180, le=180)
    dest_lat: float = Field(..., ge=-90, le=90)
    dest_lon: float = Field(..., ge=-180, le=180)
    origin_label: str = Field(default="Origin", max_length=200)
    dest_label: str = Field(default="Destination", max_length=200)
    vehicle_category: str = Field(default="two_wheeler", pattern="^(two_wheeler|car|heavy_vehicle)$")


@router.get("/geocode")
def geocode(q: str = Query(..., min_length=1, max_length=120), limit: int = Query(default=6, ge=1, le=12)) -> dict:
    return geocode_places(q, limit=limit)


@router.get("/presets")
def get_route_presets() -> dict:
    return {
        "landmarks": TN_LOCAL_LANDMARKS,
        "corridor_presets": [
            {
                "id": "iitm_mahabalipuram",
                "label": "IIT Madras → Mahabalipuram (ECR / OMR)",
                "origin": {"label": "IIT Madras, Chennai", "lat": 12.9915, "lon": 80.2337},
                "destination": {"label": "Mahabalipuram (Mamallapuram)", "lat": 12.6208, "lon": 80.1945},
            },
            {
                "id": "guindy_chengalpattu",
                "label": "Guindy → Chengalpattu (GST Road NH-32)",
                "origin": {"label": "Guindy, Chennai", "lat": 13.0067, "lon": 80.2206},
                "destination": {"label": "Chengalpattu Junction (NH-32)", "lat": 12.6819, "lon": 79.9765},
            },
            {
                "id": "chengapally_walayar",
                "label": "Chengapally → Walayar (NH-544 Study Corridor)",
                "origin": {"label": "Chengapally (NH-544)", "lat": 11.1270, "lon": 77.4540},
                "destination": {"label": "Walayar Checkpost (NH-544)", "lat": 10.8380, "lon": 76.8470},
            },
        ],
    }


@router.post("/plan")
def plan_routes(
    body: RoutePlanRequest,
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> dict:
    try:
        result = plan_and_compare_routes(
            db,
            origin_lat=body.origin_lat,
            origin_lon=body.origin_lon,
            dest_lat=body.dest_lat,
            dest_lon=body.dest_lon,
            vehicle_category=body.vehicle_category,
        )
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=502, detail=f"Routing provider error: {exc}") from exc

    # Persist primary route history snapshot when routes exist
    if result.get("routes"):
        primary = result["routes"][0]
        rec = RouteRecord(
            user_id=current_user.id if current_user else None,
            origin_label=body.origin_label,
            dest_label=body.dest_label,
            origin_geom={"type": "Point", "coordinates": [body.origin_lon, body.origin_lat]},
            dest_geom={"type": "Point", "coordinates": [body.dest_lon, body.dest_lat]},
            vehicle_category=body.vehicle_category,
            provider=primary["provider"],
            distance_m=primary["distance_m"],
            duration_s=primary["duration_s"],
            high_risk_m=primary["breakdown_m"]["high"],
            unknown_data_m=primary["breakdown_m"]["unknown"],
            summary_json={"route_count": len(result["routes"]), "peak_segment_risk": primary["peak_segment_risk"]},
        )
        db.add(rec)
        db.commit()
        result["saved_route_id"] = rec.id

    result["origin_label"] = body.origin_label
    result["dest_label"] = body.dest_label
    return result


@router.get("/history")
def route_history(
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[dict]:
    if current_user is None:
        return []
    rows = (
        db.query(RouteRecord)
        .filter(RouteRecord.user_id == current_user.id)
        .order_by(RouteRecord.created_at.desc())
        .limit(20)
        .all()
    )
    return [
        {
            "id": r.id,
            "origin_label": r.origin_label,
            "dest_label": r.dest_label,
            "vehicle_category": r.vehicle_category,
            "distance_km": round(r.distance_m / 1000.0, 2),
            "duration_min": round(r.duration_s / 60.0, 1),
            "high_risk_m": r.high_risk_m,
            "unknown_data_m": r.unknown_data_m,
            "provider": r.provider,
            "created_at": r.created_at.isoformat() if r.created_at else None,
        }
        for r in rows
    ]
