"""Seed SafeRoute AI database with ML model version, OSM segments, demo accounts, and initial reports."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db.models import (  # noqa: E402
    AdminRole,
    HazardReport,
    MLModelVersion,
    RoadSegment,
    User,
    Vehicle,
    VerificationRecord,
)
from app.db.session import Base, SessionLocal, engine  # noqa: E402


def seed_all() -> None:
    settings = get_settings()
    from sqlalchemy import inspect, text

    if settings.is_postgres:
        with engine.begin() as conn:
            has_postgis = conn.execute(
                text("SELECT 1 FROM pg_extension WHERE extname = 'postgis'")
            ).scalar()
            if not has_postgis:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
    if not settings.is_postgres or not inspect(engine).has_table("road_segments"):
        Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        # 1. Register active ML model version from real metrics_v2.json
        metrics_path = Path(settings.ML_METRICS_PATH)
        if metrics_path.exists():
            m2 = json.loads(metrics_path.read_text(encoding="utf-8"))
            mv = db.query(MLModelVersion).filter_by(version=m2["model_version"]).first()
            if mv is None:
                db.add(
                    MLModelVersion(
                        version=m2["model_version"],
                        algorithm=m2["selected_algorithm"],
                        calibration_method=m2.get("calibration_method"),
                        prediction_role=m2.get("prediction_role", "calibrated_historical_severity_prior"),
                        dataset_doi=m2["dataset"]["doi"],
                        train_rows=m2["dataset"]["clean_rows"],
                        holdout_metrics=m2["before_vs_after"],
                        feature_schema=m2.get("thresholds", {}),
                        is_active=True,
                        trained_at=m2["trained_at"],
                    )
                )
                db.commit()

        # 2. Load real OSM road segments
        corridors_path = Path(settings.OSM_CORRIDORS_PATH)
        if corridors_path.exists():
            data = json.loads(corridors_path.read_text(encoding="utf-8"))
            added = 0
            for seg in data["segments"]:
                existing = db.query(RoadSegment).filter_by(id=seg["id"]).first()
                if existing is None:
                    db.add(RoadSegment(**seg))
                    added += 1
            db.commit()
            print(f"Road segments seeded: {added} added ({len(data['segments'])} in source)")

        # 3. Demo accounts (only when SEED_DEMO_ACCOUNTS=true)
        admin_user = None
        demo_user = None
        if settings.SEED_DEMO_ACCOUNTS:
            demo_user = db.query(User).filter_by(email="user@saferoute.ai").first()
            if demo_user is None:
                demo_user = User(
                    email="user@saferoute.ai",
                    password_hash=hash_password("SafeRouteUser123!"),
                    full_name="Arjun Kumar (Demo Rider)",
                    role="user",
                    is_active=True,
                )
                db.add(demo_user)
                db.flush()
                db.add(
                    Vehicle(
                        user_id=demo_user.id,
                        category="two_wheeler",
                        label="Royal Enfield Hunter 350",
                        is_default=True,
                    )
                )
                db.add(
                    Vehicle(
                        user_id=demo_user.id,
                        category="car",
                        label="Hyundai i20",
                        is_default=False,
                    )
                )

            admin_user = db.query(User).filter_by(email="admin@saferoute.ai").first()
            if admin_user is None:
                admin_user = User(
                    email="admin@saferoute.ai",
                    password_hash=hash_password("SafeRouteAdmin123!"),
                    full_name="Priya Raman (TN Road Safety Authority)",
                    role="admin",
                    is_active=True,
                )
                db.add(admin_user)
                db.flush()
                db.add(
                    AdminRole(
                        user_id=admin_user.id,
                        jurisdiction="Tamil Nadu Highways & Chennai Corridor",
                        permissions={"verify_reports": True, "manage_corridors": True, "view_ml_monitor": True},
                    )
                )
            db.commit()

        # 4. Seed representative demo community hazard reports (clearly marked status!)
        if demo_user and admin_user and db.query(HazardReport).count() == 0:
            now = datetime.now(timezone.utc)
            segs = {s.corridor_tag: s for s in db.query(RoadSegment).all()}
            omr = db.query(RoadSegment).filter(RoadSegment.corridor_tag == "chennai_omr").first()
            ecr = db.query(RoadSegment).filter(RoadSegment.corridor_tag == "chennai_ecr").first()
            nh32 = db.query(RoadSegment).filter(RoadSegment.corridor_tag == "chennai_nh32").first()
            nh544 = db.query(RoadSegment).filter(RoadSegment.corridor_tag == "tn_nh544_chengapally_walayar").first()

            samples = [
                {
                    "client_report_uuid": "seed-hazard-omr-001",
                    "seg": omr,
                    "category": "pothole",
                    "severity_hint": "high",
                    "description": "Deep cluster of potholes on left lane near IT corridor merge; hazardous for two-wheelers.",
                    "status": "verified",
                    "hours_ago": 6,
                },
                {
                    "client_report_uuid": "seed-hazard-ecr-001",
                    "seg": ecr,
                    "category": "poor_lighting",
                    "severity_hint": "medium",
                    "description": "Streetlights inactive along coastal curve stretch after dusk.",
                    "status": "verified",
                    "hours_ago": 14,
                },
                {
                    "client_report_uuid": "seed-hazard-ecr-002",
                    "seg": ecr,
                    "category": "loose_gravel",
                    "severity_hint": "medium",
                    "description": "Loose sand and gravel washed onto shoulder edge (unverified community report).",
                    "status": "pending",
                    "hours_ago": 2,
                },
                {
                    "client_report_uuid": "seed-hazard-nh32-001",
                    "seg": nh32,
                    "category": "waterlogging",
                    "severity_hint": "high",
                    "description": "Standing water on service-road entry following rain shower.",
                    "status": "pending",
                    "hours_ago": 3,
                },
                {
                    "client_report_uuid": "seed-hazard-nh544-001",
                    "seg": nh544,
                    "category": "dangerous_curve",
                    "severity_hint": "high",
                    "description": "Unmarked sharp deceleration zone near Walayar Ghat approach.",
                    "status": "verified",
                    "hours_ago": 18,
                },
            ]
            for s in samples:
                seg = s["seg"] or next(iter(segs.values()), None)
                if seg is None:
                    continue
                rep = HazardReport(
                    reporter_id=demo_user.id,
                    segment_id=seg.id,
                    geom={"type": "Point", "coordinates": [seg.centroid_lon, seg.centroid_lat]},
                    lat=seg.centroid_lat,
                    lon=seg.centroid_lon,
                    category=s["category"],
                    severity_hint=s["severity_hint"],
                    description=s["description"],
                    status=s["status"],
                    client_report_uuid=s["client_report_uuid"],
                    reported_at=now - timedelta(hours=s["hours_ago"]),
                    expires_at=now + timedelta(days=7),
                )
                db.add(rep)
                db.flush()
                if s["status"] == "verified":
                    db.add(
                        VerificationRecord(
                            report_id=rep.id,
                            reviewer_id=admin_user.id,
                            action="verify",
                            notes="Verified for demo baseline corridor monitoring.",
                        )
                    )
            db.commit()
            print(f"Seeded {len(samples)} initial hazard reports (mix of verified & pending).")

        print("Database seed complete.")
    finally:
        db.close()


if __name__ == "__main__":
    seed_all()
