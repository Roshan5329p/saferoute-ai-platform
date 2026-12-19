"""Singleton ML inference loader (loads SeverityPredictor once at startup)."""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any

from saferoute_ml.predictor import SeverityPredictor
from saferoute_ml.schemas import MLSeverityPrediction, RoadSegmentMLInput

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class MLService:
    def __init__(self) -> None:
        self.predictor: SeverityPredictor | None = None
        self.tn_macro_context: dict[str, Any] = {}

    def load(self) -> None:
        settings = get_settings()
        art = Path(settings.ML_ARTIFACT_PATH)
        metrics = Path(settings.ML_METRICS_PATH)
        if art.exists():
            self.predictor = SeverityPredictor(
                artifact_path=art,
                metrics_path=metrics if metrics.exists() else None,
            )
            logger.info("Loaded ML predictor %s from %s", self.predictor.model_version, art)
        else:
            logger.warning("ML artifact not found at %s", art)

        macro_path = Path(settings.TN_MACRO_CONTEXT_PATH)
        if macro_path.exists():
            self.tn_macro_context = json.loads(macro_path.read_text(encoding="utf-8"))

    def predict(self, inp: RoadSegmentMLInput, include_shap: bool = True) -> MLSeverityPrediction:
        if self.predictor is None:
            self.load()
        assert self.predictor is not None, "ML predictor failed to load."
        return self.predictor.predict(inp, include_shap=include_shap)

    def model_info(self) -> dict[str, Any]:
        if self.predictor is None:
            self.load()
        assert self.predictor is not None
        info = self.predictor.get_model_info()
        info["tn_macro_context"] = self.tn_macro_context
        return info


ml_service = MLService()
