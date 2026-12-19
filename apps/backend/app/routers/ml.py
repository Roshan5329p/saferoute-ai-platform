"""ML inference and model transparency router."""

from __future__ import annotations

from fastapi import APIRouter
from saferoute_ml.schemas import MLSeverityPrediction, RoadSegmentMLInput

from app.services.ml_service import ml_service

router = APIRouter(prefix="/ml", tags=["ml"])


@router.post("/predict-severity", response_model=MLSeverityPrediction)
def predict_severity(inp: RoadSegmentMLInput) -> MLSeverityPrediction:
    return ml_service.predict(inp)


@router.get("/model-info")
def get_model_info() -> dict:
    return ml_service.model_info()
