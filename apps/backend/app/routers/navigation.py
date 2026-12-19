"""Active navigation journey tracking & prioritized hazard alert telemetry."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.models import HazardReport, NotificationHistory, RoadSegment, User, UserJourney
from app.db.session import get_db
from app.services.context_clients import fetch_weather
from app.services.risk_engine import assess_segment

router = APIRouter(prefix="/navigation", tags=["navigation"])


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


class StartJourneyRequest(BaseModel):
    vehicle_category: str = Field(default="two_wheeler", pattern="^(two_wheeler|car|heavy_vehicle)$")
    route_id: str | None = None


class TelemetryRequest(BaseModel):
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    speed_kph: float | None = Field(default=None, ge=0, le=220)


class CompleteJourneyRequest(BaseModel):
    distance_traveled_m: float = Field(default=0.0, ge=0)
    avg_speed_kph: float | None = Field(default=None, ge=0, le=220)


@router.post("/journeys/start")
def start_journey(
    body: StartJourneyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    j = UserJourney(
        user_id=current_user.id,
        route_id=body.route_id,
        vehicle_category=body.vehicle_category,
    )
    db.add(j)
    db.commit()
    db.refresh(j)
    return {
        "journey_id": j.id,
        "vehicle_category": j.vehicle_category,
        "started_at": j.started_at.isoformat() if j.started_at else None,
    }


@router.post("/journeys/{journey_id}/telemetry")
def send_telemetry(
    journey_id: str,
    body: TelemetryRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    j = (
        db.query(UserJourney)
        .filter(UserJourney.id == journey_id, UserJourney.user_id == current_user.id)
        .first()
    )
    if j is None:
        raise HTTPException(status_code=404, detail="Journey not found.")

    # Match nearest road segment within 600 m
    nearest_seg: RoadSegment | None = None
    nearest_dist = 600.0
    for seg in db.query(RoadSegment).all():
        d = _haversine_m(body.lat, body.lon, seg.centroid_lat, seg.centroid_lon)
        if d < nearest_dist:
            nearest_dist = d
            nearest_seg = seg

    # Find nearby active hazards within 800 m
    alerts: list[dict[str, Any]] = []
    for h in db.query(HazardReport).filter(HazardReport.status.in_(["verified", "pending"])).all():
        d = _haversine_m(body.lat, body.lon, h.lat, h.lon)
        if d <= 800.0:
            priority = 1 if h.status == "verified" and h.severity_hint == "high" else 2 if h.status == "verified" else 3
            prefix = "Verified" if h.status == "verified" else "Unverified community report:"
            voice_text = (
                f"Caution. {prefix} {h.category.replace('_', ' ')} "
                f"approximately {int(round(d, -1))} meters ahead."
            )
            alerts.append(
                {
                    "id": h.id,
                    "priority": priority,
                    "alert_type": f"hazard_{h.category}",
                    "distance_m": round(d, 1),
                    "verified": h.status == "verified",
                    "severity": h.severity_hint,
                    "voice_message": voice_text,
                    "cooldown_key": f"haz_{h.id}",
                }
            )

    speed_advisory = None
    segment_risk = "unknown"
    if nearest_seg is not None:
        weather = fetch_weather(body.lat, body.lon)
        haz_list = db.query(HazardReport).filter(HazardReport.segment_id == nearest_seg.id).all()
        assessment = assess_segment(nearest_seg, j.vehicle_category, haz_list, weather=weather)
        segment_risk = assessment["final_risk_category"]
        speed_advisory = assessment["speed_advisory"]
        if segment_risk == "high" and not alerts:
            alerts.append(
                {
                    "id": f"seg_{nearest_seg.id}",
                    "priority": 2,
                    "alert_type": "high_risk_segment",
                    "distance_m": round(nearest_dist, 1),
                    "verified": True,
                    "severity": "high",
                    "voice_message": f"Entering higher-risk stretch on {nearest_seg.road_name}. Please slow down.",
                    "cooldown_key": f"seg_{nearest_seg.id}",
                }
            )

    alerts.sort(key=lambda a: (a["priority"], a["distance_m"]))
    if alerts:
        top = alerts[0]
        j.alerts_triggered_count += 1
        db.add(
            NotificationHistory(
                user_id=current_user.id,
                journey_id=j.id,
                segment_id=nearest_seg.id if nearest_seg else None,
                alert_type=top["alert_type"],
                message=top["voice_message"],
            )
        )
        db.commit()

    return {
        "journey_id": j.id,
        "matched_segment_id": nearest_seg.id if nearest_seg else None,
        "matched_road_name": nearest_seg.road_name if nearest_seg else None,
        "segment_risk": segment_risk,
        "speed_advisory": speed_advisory,
        "alerts": alerts[:3],
        "current_speed_kph": body.speed_kph,
    }


@router.post("/journeys/{journey_id}/complete")
def complete_journey(
    journey_id: str,
    body: CompleteJourneyRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    j = (
        db.query(UserJourney)
        .filter(UserJourney.id == journey_id, UserJourney.user_id == current_user.id)
        .first()
    )
    if j is None:
        raise HTTPException(status_code=404, detail="Journey not found.")
    j.ended_at = datetime.now(timezone.utc)
    j.distance_traveled_m = body.distance_traveled_m
    j.avg_speed_kph = body.avg_speed_kph
    j.summary_json = {
        "distance_km": round(body.distance_traveled_m / 1000.0, 2),
        "alerts_triggered": j.alerts_triggered_count,
    }
    db.commit()
    return {
        "journey_id": j.id,
        "vehicle_category": j.vehicle_category,
        "started_at": j.started_at.isoformat() if j.started_at else None,
        "ended_at": j.ended_at.isoformat() if j.ended_at else None,
        "distance_km": round(j.distance_traveled_m / 1000.0, 2),
        "alerts_triggered_count": j.alerts_triggered_count,
        "avg_speed_kph": j.avg_speed_kph,
    }


@router.get("/journeys")
def list_journeys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    rows = (
        db.query(UserJourney)
        .filter(UserJourney.user_id == current_user.id)
        .order_by(UserJourney.started_at.desc())
        .limit(25)
        .all()
    )
    return [
        {
            "id": j.id,
            "vehicle_category": j.vehicle_category,
            "started_at": j.started_at.isoformat() if j.started_at else None,
            "ended_at": j.ended_at.isoformat() if j.ended_at else None,
            "distance_km": round(j.distance_traveled_m / 1000.0, 2),
            "alerts_triggered_count": j.alerts_triggered_count,
            "avg_speed_kph": j.avg_speed_kph,
        }
        for j in rows
    ]
