"""Normalized 14-table SafeRoute AI database schema (PostGIS SRID 4326 + SQLite GeoJSON fallback)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _uuid() -> str:
    return str(uuid.uuid4())


class DualGeometry(TypeDecorator):
    """Stores native PostGIS Geometry(SRID 4326) on Postgres and GeoJSON text on SQLite."""

    impl = Text
    cache_ok = True

    def __init__(self, geometry_type: str = "GEOMETRY", srid: int = 4326) -> None:
        super().__init__()
        self.geometry_type = geometry_type
        self.srid = srid

    def load_dialect_impl(self, dialect):  # type: ignore[no-untyped-def]
        if dialect.name == "postgresql":
            from geoalchemy2 import Geometry

            return dialect.type_descriptor(
                Geometry(geometry_type=self.geometry_type, srid=self.srid, spatial_index=False)
            )
        return dialect.type_descriptor(Text())

    def process_bind_param(self, value: Any, dialect):  # type: ignore[no-untyped-def]
        if value is None:
            return None
        if dialect.name == "postgresql":
            if isinstance(value, dict):
                from shapely.geometry import shape

                return f"SRID={self.srid};{shape(value).wkt}"
            return value
        if isinstance(value, dict):
            return json.dumps(value)
        return str(value)

    def process_result_value(self, value: Any, dialect):  # type: ignore[no-untyped-def]
        if value is None:
            return None
        if dialect.name == "postgresql":
            try:
                from geoalchemy2.shape import to_shape
                from shapely.geometry import mapping

                return mapping(to_shape(value))
            except Exception:  # noqa: BLE001
                return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return value
        return value


class User(Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="user", index=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class AdminRole(Base):
    __tablename__ = "admin_roles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    jurisdiction: Mapped[str] = mapped_column(String(120), default="Tamil Nadu", nullable=False)
    permissions: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    granted_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    granted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False)  # two_wheeler | car | heavy_vehicle
    label: Mapped[str] = mapped_column(String(100), nullable=False)
    height_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    weight_tons: Mapped[float | None] = mapped_column(Float, nullable=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RoadSegment(Base):
    __tablename__ = "road_segments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    osm_way_id: Mapped[str | None] = mapped_column(String(64), index=True, nullable=True)
    geom: Mapped[dict[str, Any]] = mapped_column(DualGeometry("LINESTRING", 4326), nullable=False)
    road_name: Mapped[str] = mapped_column(String(200), nullable=False)
    corridor_tag: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    highway_class: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    is_urban: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    is_divided: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    surface: Mapped[str | None] = mapped_column(String(64), nullable=True)
    width_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    lanes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    maxspeed_kph: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_bridge: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_lit: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    hgv_restricted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    length_m: Mapped[float] = mapped_column(Float, nullable=False)
    curvature_deg_per_100m: Mapped[float | None] = mapped_column(Float, nullable=True)
    min_curve_radius_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    junction_density_per_km: Mapped[float | None] = mapped_column(Float, nullable=True)
    historical_crash_context: Mapped[str | None] = mapped_column(Text, nullable=True)
    data_completeness_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    centroid_lat: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    centroid_lon: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    source: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, onupdate=_utcnow)


class MLModelVersion(Base):
    __tablename__ = "ml_model_versions"

    version: Mapped[str] = mapped_column(String(64), primary_key=True)
    algorithm: Mapped[str] = mapped_column(String(64), nullable=False)
    calibration_method: Mapped[str | None] = mapped_column(String(64), nullable=True)
    prediction_role: Mapped[str] = mapped_column(String(80), default="calibrated_historical_severity_prior")
    dataset_doi: Mapped[str] = mapped_column(String(120), nullable=False)
    train_rows: Mapped[int] = mapped_column(Integer, nullable=False)
    holdout_metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    feature_schema: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    trained_at: Mapped[str] = mapped_column(String(64), nullable=False)


class WeatherObservation(Base):
    __tablename__ = "weather_observations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    grid_geom: Mapped[dict[str, Any]] = mapped_column(DualGeometry("POINT", 4326), nullable=False)
    lat: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    lon: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(48), default="open-meteo", nullable=False)
    temp_c: Mapped[float | None] = mapped_column(Float, nullable=True)
    rain_mm: Mapped[float | None] = mapped_column(Float, nullable=True)
    visibility_m: Mapped[float | None] = mapped_column(Float, nullable=True)
    wind_kph: Mapped[float | None] = mapped_column(Float, nullable=True)
    weather_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_day: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    __table_args__ = (
        Index("idx_risk_seg_veh_time", "segment_id", "vehicle_category", "assessed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    segment_id: Mapped[str] = mapped_column(ForeignKey("road_segments.id", ondelete="CASCADE"))
    vehicle_category: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str | None] = mapped_column(ForeignKey("ml_model_versions.version"), nullable=True)
    ml_severity_prob: Mapped[float | None] = mapped_column(Float, nullable=True)
    ml_risk_class: Mapped[str] = mapped_column(String(24), nullable=False)
    shap_explanations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    rule_adjustments: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    final_risk_category: Mapped[str] = mapped_column(String(24), nullable=False)
    confidence_level: Mapped[str] = mapped_column(String(24), nullable=False)
    weather_obs_id: Mapped[str | None] = mapped_column(ForeignKey("weather_observations.id"), nullable=True)
    assessed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class HazardReport(Base):
    __tablename__ = "hazard_reports"
    __table_args__ = (
        Index("idx_hazard_status_time", "status", "reported_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    reporter_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    segment_id: Mapped[str | None] = mapped_column(ForeignKey("road_segments.id"), index=True, nullable=True)
    geom: Mapped[dict[str, Any]] = mapped_column(DualGeometry("POINT", 4326), nullable=False)
    lat: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    lon: Mapped[float] = mapped_column(Float, index=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    severity_hint: Mapped[str] = mapped_column(String(24), default="medium", nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    photo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)  # pending|verified|rejected|resolved|expired
    duplicate_of_id: Mapped[str | None] = mapped_column(ForeignKey("hazard_reports.id"), nullable=True)
    client_report_uuid: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=_uuid)
    reported_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class VerificationRecord(Base):
    __tablename__ = "verification_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    report_id: Mapped[str] = mapped_column(ForeignKey("hazard_reports.id", ondelete="CASCADE"), index=True)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("users.id"), nullable=False)
    action: Mapped[str] = mapped_column(String(32), nullable=False)  # verify|reject|merge|resolve
    notes: Mapped[str] = mapped_column(Text, default="", nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RouteRecord(Base):
    __tablename__ = "routes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), index=True, nullable=True)
    origin_label: Mapped[str] = mapped_column(String(200), default="Origin", nullable=False)
    dest_label: Mapped[str] = mapped_column(String(200), default="Destination", nullable=False)
    origin_geom: Mapped[dict[str, Any]] = mapped_column(DualGeometry("POINT", 4326), nullable=False)
    dest_geom: Mapped[dict[str, Any]] = mapped_column(DualGeometry("POINT", 4326), nullable=False)
    vehicle_category: Mapped[str] = mapped_column(String(32), nullable=False)
    provider: Mapped[str] = mapped_column(String(48), nullable=False)
    distance_m: Mapped[float] = mapped_column(Float, nullable=False)
    duration_s: Mapped[float] = mapped_column(Float, nullable=False)
    high_risk_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    unknown_data_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class RouteSegment(Base):
    __tablename__ = "route_segments"
    __table_args__ = (UniqueConstraint("route_id", "seq_order", name="uq_route_seq"),)

    route_id: Mapped[str] = mapped_column(ForeignKey("routes.id", ondelete="CASCADE"), primary_key=True)
    seq_order: Mapped[int] = mapped_column(Integer, primary_key=True)
    segment_id: Mapped[str] = mapped_column(ForeignKey("road_segments.id"), nullable=False)
    segment_length_m: Mapped[float] = mapped_column(Float, nullable=False)
    risk_snapshot_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class UserJourney(Base):
    __tablename__ = "user_journeys"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    route_id: Mapped[str | None] = mapped_column(ForeignKey("routes.id"), nullable=True)
    vehicle_category: Mapped[str] = mapped_column(String(32), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    distance_traveled_m: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    alerts_triggered_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    avg_speed_kph: Mapped[float | None] = mapped_column(Float, nullable=True)
    summary_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class NotificationHistory(Base):
    __tablename__ = "notification_history"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    journey_id: Mapped[str | None] = mapped_column(ForeignKey("user_journeys.id"), index=True, nullable=True)
    segment_id: Mapped[str | None] = mapped_column(ForeignKey("road_segments.id"), nullable=True)
    hazard_id: Mapped[str | None] = mapped_column(ForeignKey("hazard_reports.id"), nullable=True)
    alert_type: Mapped[str] = mapped_column(String(48), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    triggered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), index=True, nullable=False)
    resource_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    resource_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow)
