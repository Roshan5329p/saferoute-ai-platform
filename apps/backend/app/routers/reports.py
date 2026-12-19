"""Community hazard reporting with idempotent offline sync & duplicate detection."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import get_current_user, get_optional_user
from app.db.models import HazardReport, RoadSegment, User
from app.db.session import get_db

router = APIRouter(prefix="/reports", tags=["reports"])

VALID_CATEGORIES = (
    "pothole|damaged_road|loose_gravel|waterlogging|flooding|oil_spill|"
    "fallen_tree|obstruction|poor_lighting|dangerous_curve|speed_breaker|other"
)


def _haversine_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(min(1.0, a)))


class HazardReportCreate(BaseModel):
    category: str = Field(..., pattern=f"^({VALID_CATEGORIES})$")
    lat: float = Field(..., ge=-90, le=90)
    lon: float = Field(..., ge=-180, le=180)
    severity_hint: str = Field(default="medium", pattern="^(low|medium|high)$")
    description: str = Field(default="", max_length=1000)
    photo_url: str | None = Field(default=None, max_length=500)
    client_report_uuid: str | None = Field(default=None, max_length=64)


def _out(r: HazardReport, reporter_name: str | None = None) -> dict[str, Any]:
    return {
        "id": r.id,
        "client_report_uuid": r.client_report_uuid,
        "reporter_id": r.reporter_id,
        "reporter_name": reporter_name,
        "segment_id": r.segment_id,
        "lat": r.lat,
        "lon": r.lon,
        "category": r.category,
        "severity_hint": r.severity_hint,
        "description": r.description,
        "photo_url": r.photo_url,
        "status": r.status,
        "is_verified": r.status == "verified",
        "duplicate_of_id": r.duplicate_of_id,
        "reported_at": r.reported_at.isoformat() if r.reported_at else None,
        "expires_at": r.expires_at.isoformat() if r.expires_at else None,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_report(
    body: HazardReportCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    # Idempotency check for offline sync queue retries
    if body.client_report_uuid:
        existing = (
            db.query(HazardReport)
            .filter(HazardReport.client_report_uuid == body.client_report_uuid)
            .first()
        )
        if existing is not None:
            return {
                **_out(existing, current_user.full_name),
                "idempotent_replay": True,
                "duplicate_warning": existing.duplicate_of_id is not None,
            }

    # Snap to nearest road segment within 500 m
    nearest_seg_id: str | None = None
    best_dist = 500.0
    for seg in db.query(RoadSegment).all():
        d = _haversine_m(body.lat, body.lon, seg.centroid_lat, seg.centroid_lon)
        if d < best_dist:
            best_dist = d
            nearest_seg_id = seg.id

    # Spatial duplicate detection: same category within 150 m in last 48 h
    cutoff = datetime.now(timezone.utc) - timedelta(hours=48)
    recent_same = (
        db.query(HazardReport)
        .filter(
            HazardReport.category == body.category,
            HazardReport.status.in_(["pending", "verified"]),
            HazardReport.reported_at >= cutoff,
        )
        .all()
    )
    dup_candidate_id: str | None = None
    for cand in recent_same:
        if _haversine_m(body.lat, body.lon, cand.lat, cand.lon) <= 150.0:
            dup_candidate_id = cand.id
            break

    now = datetime.now(timezone.utc)
    kwargs: dict[str, Any] = {
        "reporter_id": current_user.id,
        "segment_id": nearest_seg_id,
        "geom": {"type": "Point", "coordinates": [body.lon, body.lat]},
        "lat": round(body.lat, 6),
        "lon": round(body.lon, 6),
        "category": body.category,
        "severity_hint": body.severity_hint,
        "description": body.description.strip(),
        "photo_url": body.photo_url,
        "status": "pending",  # ALWAYS pending until authority verifies!
        "duplicate_of_id": dup_candidate_id,
        "reported_at": now,
        "expires_at": now + timedelta(days=7),
    }
    if body.client_report_uuid:
        kwargs["client_report_uuid"] = body.client_report_uuid

    report = HazardReport(**kwargs)
    db.add(report)
    db.commit()
    db.refresh(report)
    return {
        **_out(report, current_user.full_name),
        "idempotent_replay": False,
        "duplicate_warning": dup_candidate_id is not None,
        "safety_reminder": "Always submit hazard reports only when safely stopped.",
    }


@router.get("")
def list_reports(
    status_filter: str | None = Query(default=None, alias="status"),
    mine: bool = Query(default=False),
    bbox: str | None = Query(default=None),
    current_user: User | None = Depends(get_optional_user),
    db: Session = Depends(get_db),
) -> list[dict[str, Any]]:
    q = db.query(HazardReport)
    if mine:
        if current_user is None:
            raise HTTPException(status_code=401, detail="Login required to view personal reports.")
        q = q.filter(HazardReport.reporter_id == current_user.id)
    if status_filter:
        q = q.filter(HazardReport.status == status_filter)
    if bbox:
        try:
            min_lon, min_lat, max_lon, max_lat = [float(x) for x in bbox.split(",")]
            q = q.filter(
                HazardReport.lon >= min_lon,
                HazardReport.lon <= max_lon,
                HazardReport.lat >= min_lat,
                HazardReport.lat <= max_lat,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid bbox.") from exc

    rows = q.order_by(HazardReport.reported_at.desc()).limit(200).all()
    user_map = {u.id: u.full_name for u in db.query(User).all()}
    return [_out(r, user_map.get(r.reporter_id)) for r in rows]


@router.get("/{report_id}")
def get_report(report_id: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    r = db.query(HazardReport).filter(HazardReport.id == report_id).first()
    if r is None:
        raise HTTPException(status_code=404, detail="Report not found.")
    u = db.query(User).filter(User.id == r.reporter_id).first()
    return _out(r, u.full_name if u else None)
