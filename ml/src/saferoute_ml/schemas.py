"""Pydantic v2 input/output schemas for SafeRoute AI ML inference (v1 & v2 compatible)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from saferoute_ml.mapping import (
    AreaType,
    RoadCondition,
    RoadFeature,
    VehicleCategory,
    VehicleSubtype,
    WeatherCondition,
)

RiskCategory = Literal["low", "medium", "high", "unknown"]
ConfidenceLevel = Literal["high", "medium", "low", "insufficient"]


class RoadSegmentMLInput(BaseModel):
    """Pre-incident road, weather, vehicle, and temporal inputs only."""

    area_type: AreaType = Field(
        default="unknown", description="Urban built-up area vs rural highway."
    )
    road_feature: RoadFeature = Field(
        default="unknown", description="IRC:53 Section E lane / median configuration."
    )
    road_condition: RoadCondition = Field(
        default="unknown", description="IRC:53 Section F horizontal/vertical road alignment."
    )
    weather_condition: WeatherCondition = Field(
        default="unknown", description="Canonical weather condition from live API or observation."
    )
    vehicle_category: VehicleCategory = Field(
        ..., description="Selected vehicle class (two_wheeler, car, heavy_vehicle, other_vru, unknown)."
    )
    hour: int = Field(..., ge=0, le=23, description="Local hour of day (0-23).")
    day_of_week: int = Field(
        ..., ge=1, le=7, description="IRC:53 day of week (1=Sunday ... 7=Saturday)."
    )
    month: int | None = Field(
        default=None,
        ge=1,
        le=12,
        description="Optional calendar month (1-12) for seasonal monsoon/fog features.",
    )
    vehicle_subtype: VehicleSubtype | None = Field(
        default=None,
        description="Optional granular PMC12686657 vehicle subtype (auto-derived if omitted).",
    )
    highway_class: str | None = Field(
        default=None,
        description="Optional OpenStreetMap highway tag used strictly for domain-shift flagging.",
    )


class ShapContribution(BaseModel):
    """Single aggregated SHAP contribution tied directly to model inputs."""

    feature: str
    display_name: str
    raw_value: str
    shap_value: float
    direction: Literal["increases_severity_risk", "decreases_severity_risk"]
    explanation: str


class MLSeverityPrediction(BaseModel):
    """Structured inference result returned by FastAPI and displayed in web/mobile."""

    model_version: str
    predicted_at: str
    prediction_role: str = Field(
        default="calibrated_historical_severity_prior",
        description="Explicit scientific role so UI never frames ML output as a standalone accident oracle.",
    )
    insufficient_data: bool
    domain_shift_warning: bool
    domain_shift_reason: str | None = None
    risk_category: RiskCategory
    ml_severity_probability: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Calibrated conditional probability of Fatal/Grievous outcome IF a crash occurs.",
    )
    confidence_level: ConfidenceLevel
    shap_explanations: list[ShapContribution] = Field(default_factory=list)
    thresholds_used: dict[str, float] | None = None
    limitations_note: str
