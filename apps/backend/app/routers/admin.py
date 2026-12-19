"""RBAC-protected Authority / Administration Dashboard router."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.security import require_admin_or_authority
from app.db.models import (
    AuditLog,
    HazardReport,
    MLModelVersion,
    RoadSegment,
    User,
    VerificationRecord,
)
from app.db.session import get_db
from app.services.ml_service import ml_service

router = APIRouter(prefix="/admin", tags=["admin"])


class ReviewReportRequest(BaseModel):
    action: str = Field(..., pattern="^(verify|reject|merge|resolve)$")
    notes: str = Field(default="", max_length=500)
    merge_into_report_id: str | None = None


@router.get("/reports")
def list_admin_reports(
    status_filter: str | None = Query(default=None, alias="status"),
    _admin: User = Depends(require_admin_or_authority),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    q = db.query(HazardReport)
    if status_filter:
        q = q.filter(HazardReport.status == status_filter)
    rows = q.order_by(HazardReport.reported_at.desc()).all()
    users = {u.id: u.full_name for u in db.query(User).all()}
    seg_names = {s.id: s.road_name for s in db.query(RoadSegment).all()}

    counts = Counter(r.status for r in db.query(HazardReport).all())
    items = [
        {
            "id": r.id,
            "segment_id": r.segment_id,
            "road_name": seg_names.get(r.segment_id or "", "Unmatched road"),
            "reporter_name": users.get(r.reporter_id, "Unknown"),
            "category": r.category,
            "severity_hint": r.severity_hint,
            "description": r.description,
            "status": r.status,
            "lat": r.lat,
            "lon": r.lon,
            "duplicate_of_id": r.duplicate_of_id,
            "reported_at": r.reported_at.isoformat() if r.reported_at else None,
        }
        for r in rows
    ]
    return {
        "counts_by_status": {
            "pending": counts.get("pending", 0),
            "verified": counts.get("verified", 0),
            "rejected": counts.get("rejected", 0),
            "resolved": counts.get("resolved", 0),
            "expired": counts.get("expired", 0),
        },
        "reports": items,
    }


@router.post("/reports/{report_id}/review")
def review_report(
    report_id: str,
    body: ReviewReportRequest,
    admin: User = Depends(require_admin_or_authority),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    report = db.query(HazardReport).filter(HazardReport.id == report_id).first()
    if report is None:
        raise HTTPException(status_code=404, detail="Report not found.")

    action_to_status = {
        "verify": "verified",
        "reject": "rejected",
        "merge": "rejected",
        "resolve": "resolved",
    }
    prev_status = report.status
    report.status = action_to_status[body.action]
    if body.action == "merge":
        if not body.merge_into_report_id:
            raise HTTPException(status_code=400, detail="merge_into_report_id required for merge action.")
        target = db.query(HazardReport).filter(HazardReport.id == body.merge_into_report_id).first()
        if target is None:
            raise HTTPException(status_code=404, detail="Merge target report not found.")
        report.duplicate_of_id = target.id

    db.add(
        VerificationRecord(
            report_id=report.id,
            reviewer_id=admin.id,
            action=body.action,
            notes=body.notes.strip(),
        )
    )
    db.add(
        AuditLog(
            actor_id=admin.id,
            action=f"report_{body.action}",
            resource_type="hazard_report",
            resource_id=report.id,
            payload={
                "previous_status": prev_status,
                "new_status": report.status,
                "notes": body.notes.strip(),
                "merge_into": body.merge_into_report_id,
            },
        )
    )
    db.commit()
    db.refresh(report)
    return {
        "id": report.id,
        "previous_status": prev_status,
        "new_status": report.status,
        "action": body.action,
        "reviewed_by": admin.full_name,
        "reviewed_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/analytics/hotspots")
def analytics_hotspots(
    _admin: User = Depends(require_admin_or_authority),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    reports = db.query(HazardReport).all()
    segments = {s.id: s for s in db.query(RoadSegment).all()}

    by_seg = Counter(r.segment_id for r in reports if r.segment_id)
    top_segments = []
    for seg_id, cnt in by_seg.most_common(10):
        seg = segments.get(seg_id)
        if not seg:
            continue
        seg_reps = [r for r in reports if r.segment_id == seg_id]
        top_segments.append(
            {
                "segment_id": seg.id,
                "road_name": seg.road_name,
                "corridor_tag": seg.corridor_tag,
                "total_reports": cnt,
                "verified_count": sum(1 for r in seg_reps if r.status == "verified"),
                "pending_count": sum(1 for r in seg_reps if r.status == "pending"),
                "lat": seg.centroid_lat,
                "lon": seg.centroid_lon,
            }
        )

    by_corridor_segs = Counter(s.corridor_tag for s in segments.values())
    by_corridor_reps = Counter(
        segments[r.segment_id].corridor_tag
        for r in reports
        if r.segment_id and r.segment_id in segments
    )
    corridors = [
        {
            "corridor_tag": tag,
            "segment_count": count,
            "report_count": by_corridor_reps.get(tag, 0),
        }
        for tag, count in sorted(by_corridor_segs.items())
    ]

    category_breakdown = dict(Counter(r.category for r in reports))
    return {
        "top_reported_segments": top_segments,
        "corridor_summary": corridors,
        "category_breakdown": category_breakdown,
        "tn_macro_context": ml_service.tn_macro_context,
    }


@router.get("/analytics/coverage-and-ml")
def analytics_coverage_and_ml(
    _admin: User = Depends(require_admin_or_authority),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    segments = db.query(RoadSegment).all()
    total = max(len(segments), 1)
    completeness_buckets = {
        "high_ge_075": sum(1 for s in segments if s.data_completeness_score >= 0.75),
        "medium_035_074": sum(1 for s in segments if 0.35 <= s.data_completeness_score < 0.75),
        "insufficient_lt_035": sum(1 for s in segments if s.data_completeness_score < 0.35),
    }
    missing_counts = {
        "missing_maxspeed_kph": sum(1 for s in segments if s.maxspeed_kph is None),
        "missing_lighting": sum(1 for s in segments if s.is_lit is None),
        "missing_surface": sum(1 for s in segments if s.surface is None),
        "missing_lanes": sum(1 for s in segments if s.lanes is None),
    }
    now = datetime.now(timezone.utc)
    reports = db.query(HazardReport).all()
    fresh_24h = sum(
        1
        for r in reports
        if r.reported_at
        and (now - (r.reported_at if r.reported_at.tzinfo else r.reported_at.replace(tzinfo=timezone.utc))).total_seconds()
        <= 86400
    )

    model_versions = [
        {
            "version": mv.version,
            "algorithm": mv.algorithm,
            "calibration_method": mv.calibration_method,
            "prediction_role": mv.prediction_role,
            "train_rows": mv.train_rows,
            "is_active": mv.is_active,
            "trained_at": mv.trained_at,
        }
        for mv in db.query(MLModelVersion).all()
    ]

    return {
        "total_segments": len(segments),
        "avg_data_completeness": round(sum(s.data_completeness_score for s in segments) / total, 3),
        "completeness_buckets": completeness_buckets,
        "missing_attribute_counts": missing_counts,
        "report_freshness": {
            "total_reports": len(reports),
            "last_24h": fresh_24h,
            "pending_backlog": sum(1 for r in reports if r.status == "pending"),
        },
        "registered_ml_models": model_versions,
        "active_ml_info": ml_service.model_info(),
    }
