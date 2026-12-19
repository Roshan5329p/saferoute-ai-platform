"""Production ML inference service loaded once at FastAPI startup.

Supports both v1 and v2 SafeRoute AI model bundles cleanly. Serves calibrated
conditional Fatal/Grievous highway crash severity probabilities as a
Calibrated Historical Severity Prior alongside live per-row SHAP explanations.
Enforces an explicit insufficient-data gate so missing inputs NEVER collapse to Low Risk.
"""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap

from saferoute_ml.mapping import (
    FEATURE_DISPLAY_NAMES,
    NHAI_IN_DOMAIN_HIGHWAY_CLASSES,
    PRE_INCIDENT_CATEGORICAL,
    PRE_INCIDENT_NUMERIC,
    V2_ALL_FEATURES,
    V2_CATEGORICAL_OHE,
    V2_CATEGORICAL_TE,
    build_feature_row,
    compute_time_bucket,
    default_subtype_for_category,
)
from saferoute_ml.schemas import (
    MLSeverityPrediction,
    RoadSegmentMLInput,
    ShapContribution,
)

DEFAULT_LIMITATIONS_NOTE = (
    "Calibrated Historical Severity Prior: estimates conditional injury severity "
    "(Fatal/Grievous vs Minor/Non-Injury) IF a crash occurs under these pre-incident conditions — "
    "NOT crash probability (no traffic-volume/AADT exposure denominator). Must be layered alongside "
    "deterministic OSM road-geometry risk, live weather, and verified community hazards."
)

DEFAULT_ARTIFACT_FILENAME = "severity_pipeline_v2.joblib"
DEFAULT_METRICS_FILENAME = "metrics_v2.json"


def _extract_positive_shap_row(raw_shap: Any) -> np.ndarray:
    """Normalize SHAP TreeExplainer outputs across binary XGB/HGB/RF/DT versions."""
    if isinstance(raw_shap, list):
        arr = np.asarray(raw_shap[1], dtype=float)
    else:
        arr = np.asarray(raw_shap, dtype=float)
        if arr.ndim == 3:
            arr = arr[:, :, 1]
    return arr[0]


def _group_feature_name(encoded_name: str) -> str:
    """Map ColumnTransformer output column back to its raw logical feature name."""
    name = encoded_name
    if name.startswith("cat__") or name.startswith("ohe__"):
        raw = name[5:]
        for col in sorted(set(PRE_INCIDENT_CATEGORICAL + V2_CATEGORICAL_OHE), key=len, reverse=True):
            if raw.startswith(col + "_"):
                return col
        return raw
    if name.startswith("te__"):
        raw = name[4:]
        for col in sorted(V2_CATEGORICAL_TE, key=len, reverse=True):
            if raw == col or raw.startswith(col + "_"):
                return col
        return raw
    if name.startswith("num__"):
        raw = name[5:]
        if raw in {"hour_sin", "hour_cos"}:
            return "time_of_day"
        if raw in {"month_sin", "month_cos"}:
            return "season_month"
        return raw
    return name


def _format_raw_value(group_key: str, inp: RoadSegmentMLInput) -> str:
    subtype = inp.vehicle_subtype or default_subtype_for_category(inp.vehicle_category)
    is_night = inp.hour >= 18 or inp.hour < 6
    month_names = {
        1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
        7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
    }
    if group_key == "area_type":
        return inp.area_type.replace("_", " ").title()
    if group_key == "road_feature":
        return inp.road_feature.replace("_", " ").title()
    if group_key == "road_condition":
        return inp.road_condition.replace("_", " ").title()
    if group_key == "weather_condition":
        return inp.weather_condition.replace("_", " ").title()
    if group_key == "vehicle_category":
        return inp.vehicle_category.replace("_", " ").title()
    if group_key == "vehicle_subtype":
        return subtype.replace("_", " ").title()
    if group_key == "veh_x_road":
        return f"{inp.vehicle_category.replace('_', ' ').title()} on {inp.road_feature.replace('_', ' ').title()}"
    if group_key == "veh_x_night":
        light = "Night" if is_night else "Day"
        return f"{inp.vehicle_category.replace('_', ' ').title()} ({light})"
    if group_key == "cond_x_weather":
        return f"{inp.road_condition.replace('_', ' ').title()} + {inp.weather_condition.replace('_', ' ').title()}"
    if group_key == "time_bucket":
        return compute_time_bucket(inp.hour).replace("_", " ").title()
    if group_key == "time_of_day":
        return f"{inp.hour:02d}:00"
    if group_key == "season_month":
        return month_names.get(inp.month, "Not provided") if inp.month else "Not provided"
    if group_key == "month_missing_flag":
        return "Month unavailable" if inp.month is None else "Month known"
    if group_key == "is_night_or_twilight":
        return "Night/Twilight (18:00–05:59)" if is_night else "Daytime (06:00–17:59)"
    if group_key == "is_late_night":
        return "Yes (22:00–04:59)" if (inp.hour >= 22 or inp.hour <= 4) else "No"
    if group_key == "is_rush_hour":
        return "Yes" if (7 <= inp.hour <= 10 or 17 <= inp.hour <= 20) else "No"
    if group_key == "day_of_week":
        names = {1: "Sun", 2: "Mon", 3: "Tue", 4: "Wed", 5: "Thu", 6: "Fri", 7: "Sat"}
        return names.get(inp.day_of_week, str(inp.day_of_week))
    if group_key == "is_weekend":
        return "Weekend" if inp.day_of_week in {1, 7} else "Weekday"
    if group_key == "is_monsoon":
        if inp.month is None:
            return "Unknown"
        return "Monsoon (Jun–Sep)" if inp.month in {6, 7, 8, 9} else "Non-monsoon"
    if group_key == "is_winter_fog_season":
        if inp.month is None:
            return "Unknown"
        return "Winter fog window (Nov–Jan)" if inp.month in {11, 12, 1} else "Outside winter window"
    if group_key == "vehicle_unknown_flag":
        return "Unknown vehicle" if subtype == "unknown" else "Known vehicle"
    if group_key == "weather_adverse_flag":
        return "Clear/Cloudy/Unknown" if inp.weather_condition in {"clear", "cloudy", "unknown"} else "Adverse"
    if group_key == "is_vulnerable_user":
        return "Yes" if subtype in {"two_wheeler", "three_wheeler", "cycle", "pedestrian"} else "No"
    return "n/a"


class SeverityPredictor:
    """Thread-safe read-only wrapper around the versioned SafeRoute AI artifact (v1 or v2)."""

    def __init__(
        self,
        artifact_path: Path | str | None = None,
        metrics_path: Path | str | None = None,
    ) -> None:
        if artifact_path is None:
            artifacts_dir = Path(__file__).resolve().parents[2] / "artifacts"
            v2_candidate = artifacts_dir / DEFAULT_ARTIFACT_FILENAME
            v1_candidate = artifacts_dir / "severity_pipeline_v1.joblib"
            artifact_path = v2_candidate if v2_candidate.exists() else v1_candidate

        self.artifact_path = Path(artifact_path)
        bundle = joblib.load(self.artifact_path)

        self.schema_version: int = int(bundle.get("schema_version", 1))
        self.model_version: str = bundle["model_version"]
        self.algorithm: str = bundle["algorithm"]
        self.preprocessor = bundle["preprocessor"]
        self.calibrated_model = bundle.get("calibrated_model")
        self.estimator = bundle["estimator"]
        self.calibrator = bundle.get("calibrator")
        self.thresholds: dict[str, float] = bundle["thresholds"]
        self.feature_columns: list[str] = list(
            bundle.get(
                "feature_columns",
                V2_ALL_FEATURES if self.schema_version >= 2 else (PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC),
            )
        )
        self.encoded_feature_names: list[str] = list(self.preprocessor.get_feature_names_out())
        self.explainer = shap.TreeExplainer(self.estimator)
        self._pred_cache: dict[tuple[Any, ...], tuple[float, str, str, list[ShapContribution]]] = {}

        if metrics_path is None:
            preferred = (
                DEFAULT_METRICS_FILENAME if self.schema_version >= 2 else "metrics_v1.json"
            )
            candidate = self.artifact_path.parent / preferred
            metrics_path = candidate if candidate.exists() else None
        self.metrics_data: dict[str, Any] = (
            json.loads(Path(metrics_path).read_text(encoding="utf-8"))
            if metrics_path and Path(metrics_path).exists()
            else {}
        )

    def _build_dataframe(self, inp: RoadSegmentMLInput) -> pd.DataFrame:
        if self.schema_version >= 2:
            row = build_feature_row(
                area_type=inp.area_type,
                road_feature=inp.road_feature,
                road_condition=inp.road_condition,
                weather_condition=inp.weather_condition,
                vehicle_category=inp.vehicle_category,
                vehicle_subtype=inp.vehicle_subtype,
                hour=inp.hour,
                day_of_week=inp.day_of_week,
                month=inp.month,
            )
            return pd.DataFrame([row], columns=self.feature_columns)

        hour_rad = 2.0 * math.pi * (inp.hour / 24.0)
        row = {
            "area_type": inp.area_type,
            "road_feature": inp.road_feature,
            "road_condition": inp.road_condition,
            "weather_condition": inp.weather_condition,
            "vehicle_category": inp.vehicle_category,
            "hour_sin": math.sin(hour_rad),
            "hour_cos": math.cos(hour_rad),
            "is_night_or_twilight": 1 if (inp.hour >= 18 or inp.hour < 6) else 0,
            "day_of_week": inp.day_of_week,
            "is_weekend": 1 if inp.day_of_week in {1, 7} else 0,
        }
        return pd.DataFrame([row], columns=PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC)

    def _predict_calibrated_probability(self, X_enc: np.ndarray) -> float:
        if self.calibrated_model is not None:
            p = float(self.calibrated_model.predict_proba(X_enc)[0, 1])
            return float(np.clip(p, 0.0, 1.0))

        raw_prob = float(self.estimator.predict_proba(X_enc)[0, 1])
        eps = 1e-6
        p = float(np.clip(raw_prob, eps, 1.0 - eps))
        if self.calibrator is None:
            return p
        logit = np.array([[math.log(p / (1.0 - p))]])
        return float(np.clip(self.calibrator.predict_proba(logit)[0, 1], 0.0, 1.0))

    def predict(self, inp: RoadSegmentMLInput, include_shap: bool = True) -> MLSeverityPrediction:
        ts = datetime.now(timezone.utc).isoformat()

        domain_shift_warning = False
        domain_shift_reason: str | None = None
        if inp.highway_class and inp.highway_class.lower() not in NHAI_IN_DOMAIN_HIGHWAY_CLASSES:
            domain_shift_warning = True
            domain_shift_reason = (
                f"OSM road class '{inp.highway_class}' is outside the NHAI highway corridors "
                "used to train this model (motorway/trunk/primary). Treat ML output as a coarse prior."
            )

        unknown_core = sum(
            1
            for val in (inp.road_feature, inp.road_condition, inp.weather_condition)
            if val == "unknown"
        )
        if unknown_core >= 2:
            return MLSeverityPrediction(
                model_version=self.model_version,
                predicted_at=ts,
                prediction_role="calibrated_historical_severity_prior",
                insufficient_data=True,
                domain_shift_warning=domain_shift_warning,
                domain_shift_reason=domain_shift_reason,
                risk_category="unknown",
                ml_severity_probability=None,
                confidence_level="insufficient",
                shap_explanations=[],
                thresholds_used=None,
                limitations_note=DEFAULT_LIMITATIONS_NOTE,
            )

        cache_key = (
            inp.area_type,
            inp.road_feature,
            inp.road_condition,
            inp.weather_condition,
            inp.vehicle_category,
            inp.vehicle_subtype,
            inp.hour,
            inp.day_of_week,
            inp.month,
            inp.highway_class,
            include_shap,
        )
        cached = self._pred_cache.get(cache_key)
        if cached is not None:
            cal_prob, risk_category, confidence_level, explanations = cached
            return MLSeverityPrediction(
                model_version=self.model_version,
                predicted_at=ts,
                prediction_role="calibrated_historical_severity_prior",
                insufficient_data=False,
                domain_shift_warning=domain_shift_warning,
                domain_shift_reason=domain_shift_reason,
                risk_category=risk_category,
                ml_severity_probability=cal_prob,
                confidence_level=confidence_level,
                shap_explanations=explanations,
                thresholds_used=self.thresholds,
                limitations_note=DEFAULT_LIMITATIONS_NOTE,
            )

        df = self._build_dataframe(inp)
        X_enc = self.preprocessor.transform(df)
        cal_prob = round(self._predict_calibrated_probability(X_enc), 4)

        low_thr = float(self.thresholds["low_threshold"])
        high_thr = float(self.thresholds["high_threshold"])
        if cal_prob >= high_thr:
            risk_category = "high"
        elif cal_prob >= low_thr:
            risk_category = "medium"
        else:
            risk_category = "low"

        if domain_shift_warning:
            confidence_level = "low"
        elif unknown_core == 1 or inp.area_type == "unknown" or inp.vehicle_category == "unknown":
            confidence_level = "medium"
        else:
            confidence_level = "high"

        explanations: list[ShapContribution] = []
        if include_shap:
            shap_row = _extract_positive_shap_row(self.explainer.shap_values(X_enc))
            grouped: dict[str, float] = {}
            for feat_name, s_val in zip(self.encoded_feature_names, shap_row, strict=True):
                grp = _group_feature_name(feat_name)
                grouped[grp] = grouped.get(grp, 0.0) + float(s_val)

            for grp, val in sorted(grouped.items(), key=lambda kv: abs(kv[1]), reverse=True)[:5]:
                if abs(val) < 1e-4:
                    continue
                disp = FEATURE_DISPLAY_NAMES.get(grp, grp.replace("_", " ").title())
                raw_val = _format_raw_value(grp, inp)
                direction = (
                    "increases_severity_risk" if val > 0 else "decreases_severity_risk"
                )
                verb = "raises" if val > 0 else "lowers"
                explanations.append(
                    ShapContribution(
                        feature=grp,
                        display_name=disp,
                        raw_value=raw_val,
                        shap_value=round(val, 4),
                        direction=direction,
                        explanation=(
                            f"{disp} ({raw_val}) {verb} predicted Fatal/Grievous severity odds "
                            f"(SHAP {val:+.3f})."
                        ),
                    )
                )

        if len(self._pred_cache) >= 512:
            self._pred_cache.clear()
        self._pred_cache[cache_key] = (cal_prob, risk_category, confidence_level, explanations)

        return MLSeverityPrediction(
            model_version=self.model_version,
            predicted_at=ts,
            prediction_role="calibrated_historical_severity_prior",
            insufficient_data=False,
            domain_shift_warning=domain_shift_warning,
            domain_shift_reason=domain_shift_reason,
            risk_category=risk_category,
            ml_severity_probability=cal_prob,
            confidence_level=confidence_level,
            shap_explanations=explanations,
            thresholds_used=self.thresholds,
            limitations_note=DEFAULT_LIMITATIONS_NOTE,
        )

    def get_model_info(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "schema_version": self.schema_version,
            "prediction_role": "calibrated_historical_severity_prior",
            "algorithm": self.algorithm,
            "thresholds": self.thresholds,
            "feature_columns": self.feature_columns,
            "metrics_summary": self.metrics_data,
        }
