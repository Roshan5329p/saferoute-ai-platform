"""Automated verification tests for SafeRoute AI ML pipeline (v1 baseline + v2 upgrade)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import joblib
import pandas as pd
import pytest
from pydantic import ValidationError

from saferoute_ml.mapping import (
    FORBIDDEN_LEAKAGE_COLUMNS,
    PRE_INCIDENT_CATEGORICAL,
    PRE_INCIDENT_NUMERIC,
    V2_ALL_FEATURES,
    map_open_meteo_to_weather,
    map_osm_to_ml_features,
)
from saferoute_ml.predictor import SeverityPredictor
from saferoute_ml.schemas import RoadSegmentMLInput

REPO_ROOT = Path(__file__).resolve().parents[2]
MANIFEST_PATH = REPO_ROOT / "ml" / "data" / "raw" / "manifest.json"
CLEAN_V1_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean.csv"
CLEAN_V2_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean_v2.csv"
EDA_PATH = REPO_ROOT / "ml" / "artifacts" / "eda_report.json"
AUDIT_V2_PATH = REPO_ROOT / "ml" / "artifacts" / "dataset_audit_v2.json"
ARTIFACT_V1_PATH = REPO_ROOT / "ml" / "artifacts" / "severity_pipeline_v1.joblib"
ARTIFACT_V2_PATH = REPO_ROOT / "ml" / "artifacts" / "severity_pipeline_v2.joblib"
METRICS_V1_PATH = REPO_ROOT / "ml" / "artifacts" / "metrics_v1.json"
METRICS_V2_PATH = REPO_ROOT / "ml" / "artifacts" / "metrics_v2.json"
MODEL_CARD_PATH = REPO_ROOT / "ml" / "MODEL_CARD.md"


def test_raw_manifest_and_deduplication_verified() -> None:
    assert MANIFEST_PATH.exists()
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    ids = {d["id"] for d in manifest["datasets"]}
    assert "nhai_etp4_primary" in ids
    assert "nhai_ps_bael_codebook" in ids
    for d in manifest["datasets"]:
        assert len(d["sha256"]) == 64
        assert d["bytes"] > 0

    eda = json.loads(EDA_PATH.read_text(encoding="utf-8"))
    audit = eda["row_audit"]
    assert audit["raw_rows"] == 8116
    assert audit["unique_rows_after_dedup"] == 4053
    assert audit["exact_duplicates_removed"] == 4063
    assert audit["final_clean_rows"] == 4052


def test_dataset_shift_audit_explains_missing_years_and_drift() -> None:
    assert AUDIT_V2_PATH.exists()
    audit = json.loads(AUDIT_V2_PATH.read_text(encoding="utf-8"))
    assert audit["missing_years_explanation"]["missing_years"] == [2019, 2020, 2021]
    assert audit["missing_years_explanation"]["is_filtering_bug"] is False

    psi = audit["temporal_shift_psi_2013_2018_vs_2022_2023"]
    assert psi["Road_Feature_E"]["psi"] > 1.0
    assert psi["Road_Condition_F"]["psi"] > 1.0
    assert psi["Weather_Conditions_H"]["psi"] > 1.0
    assert psi["month"]["psi"] > 0.5


def test_zero_leakage_columns_in_v1_and_v2() -> None:
    assert not (set(PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC) & FORBIDDEN_LEAKAGE_COLUMNS)
    assert not (set(V2_ALL_FEATURES) & FORBIDDEN_LEAKAGE_COLUMNS)

    for path in (CLEAN_V1_PATH, CLEAN_V2_PATH):
        df = pd.read_csv(path)
        for col in ["Causes_D", "Vehicle_Type_Involved_J_V2", "Accident_Location_A_Chainage_km"]:
            assert col not in df.columns

    for art_path in (ARTIFACT_V1_PATH, ARTIFACT_V2_PATH):
        bundle = joblib.load(art_path)
        enc_names = list(bundle["preprocessor"].get_feature_names_out())
        for forbidden in ["causes_d", "chainage", "casualties", "j_v2", "severity"]:
            assert all(forbidden not in n.lower() for n in enc_names)


def test_v2_calibration_beats_dummy_and_improves_safety_recall() -> None:
    assert METRICS_V1_PATH.exists()
    assert METRICS_V2_PATH.exists()
    assert MODEL_CARD_PATH.exists()
    assert ARTIFACT_V2_PATH.stat().st_size < 20 * 1024 * 1024

    m2 = json.loads(METRICS_V2_PATH.read_text(encoding="utf-8"))
    ba = m2["before_vs_after"]

    for key in ("protocol_a_spatial_cv", "protocol_b_temporal_holdout"):
        after = ba[key]["v2_after"]
        dummy = ba[key]["dummy_prior"]
        assert 0.0 <= after["roc_auc"] <= 1.0
        assert 0.0 <= after["pr_auc"] <= 1.0
        assert after["pr_auc_lift"] >= 1.0
        assert after["brier_score"] < dummy["brier_score"]
        assert after["brier_skill_score"] > 0.0
        assert after["recall_high_severity"] >= 0.65

    # Reliability tables must be populated and bounded
    for rel_key in ("protocol_a_5bin", "protocol_b_5bin"):
        rows = m2["reliability_tables"][rel_key]
        assert len(rows) >= 3
        for row in rows:
            assert 0.0 <= row["mean_predicted_prob"] <= 1.0
            assert 0.0 <= row["observed_high_severity_rate"] <= 1.0

    # Safety-first recall check on Protocol A
    assert ba["protocol_a_spatial_cv"]["v2_after"]["recall_high_severity"] >= 0.70


def test_v2_predictor_backward_compat_shap_and_bounds() -> None:
    predictor = SeverityPredictor(ARTIFACT_V2_PATH)
    assert predictor.schema_version == 2

    # Backward-compatible call (NO month, NO vehicle_subtype)
    compat_inp = RoadSegmentMLInput(
        area_type="rural_highway",
        road_feature="four_plus_divided",
        road_condition="sharp_curve",
        weather_condition="rain_light",
        vehicle_category="two_wheeler",
        hour=21,
        day_of_week=6,
        highway_class="trunk",
    )
    p1 = predictor.predict(compat_inp)
    p2 = predictor.predict(compat_inp)

    assert p1.prediction_role == "calibrated_historical_severity_prior"
    assert not p1.insufficient_data
    assert not p1.domain_shift_warning
    assert p1.ml_severity_probability is not None
    assert 0.0 <= p1.ml_severity_probability <= 1.0
    assert p1.ml_severity_probability == p2.ml_severity_probability
    assert p1.risk_category in {"low", "medium", "high"}
    assert len(p1.shap_explanations) > 0
    for exp in p1.shap_explanations:
        assert not math.isnan(exp.shap_value)
        assert exp.explanation

    # Full v2 call WITH month and granular vehicle_subtype
    full_inp = RoadSegmentMLInput(
        area_type="urban",
        road_feature="two_lane",
        road_condition="slight_curve",
        weather_condition="fog_mist",
        vehicle_category="other_vru",
        vehicle_subtype="pedestrian",
        hour=22,
        day_of_week=7,
        month=12,
        highway_class="primary",
    )
    p_full = predictor.predict(full_inp)
    assert p_full.ml_severity_probability is not None
    assert 0.0 <= p_full.ml_severity_probability <= 1.0


def test_v1_predictor_still_loads_cleanly() -> None:
    p_v1 = SeverityPredictor(ARTIFACT_V1_PATH)
    assert p_v1.schema_version == 1
    out = p_v1.predict(
        RoadSegmentMLInput(
            area_type="rural_highway",
            road_feature="four_plus_divided",
            road_condition="straight",
            weather_condition="clear",
            vehicle_category="car",
            hour=10,
            day_of_week=2,
        )
    )
    assert out.ml_severity_probability is not None
    assert 0.0 <= out.ml_severity_probability <= 1.0


def test_insufficient_data_domain_shift_and_schema_validation() -> None:
    predictor = SeverityPredictor(ARTIFACT_V2_PATH)
    unknown_inp = RoadSegmentMLInput(
        area_type="rural_highway",
        road_feature="unknown",
        road_condition="unknown",
        weather_condition="unknown",
        vehicle_category="car",
        hour=12,
        day_of_week=3,
    )
    pred = predictor.predict(unknown_inp)
    assert pred.insufficient_data is True
    assert pred.risk_category == "unknown"
    assert pred.ml_severity_probability is None
    assert pred.confidence_level == "insufficient"
    assert pred.shap_explanations == []

    rural_inp = RoadSegmentMLInput(
        area_type="rural_highway",
        road_feature="single_lane",
        road_condition="sharp_curve",
        weather_condition="fog_mist",
        vehicle_category="two_wheeler",
        hour=5,
        day_of_week=1,
        highway_class="unclassified",
    )
    pred_rural = predictor.predict(rural_inp)
    assert pred_rural.domain_shift_warning is True
    assert pred_rural.domain_shift_reason is not None
    assert pred_rural.confidence_level == "low"

    with pytest.raises(ValidationError):
        RoadSegmentMLInput(vehicle_category="two_wheeler", hour=25, day_of_week=3)

    with pytest.raises(ValidationError):
        RoadSegmentMLInput(vehicle_category="two_wheeler", hour=12, day_of_week=3, month=13)


def test_osm_and_open_meteo_mappers() -> None:
    osm = map_osm_to_ml_features(
        highway_class="trunk",
        lanes=4,
        is_divided=True,
        curvature_deg_per_100m=40.0,
        is_urban=False,
    )
    assert osm == {
        "area_type": "rural_highway",
        "road_feature": "four_plus_divided",
        "road_condition": "sharp_curve",
    }

    missing_osm = map_osm_to_ml_features(highway_class="tertiary")
    assert missing_osm["road_feature"] == "unknown"
    assert missing_osm["road_condition"] == "unknown"

    assert map_open_meteo_to_weather(weather_code=65, rain_mm=8.0) == "rain_heavy"
    assert map_open_meteo_to_weather(weather_code=45, visibility_m=400) == "fog_mist"
    assert map_open_meteo_to_weather(weather_code=0, temp_c=31.0) == "clear"
    assert map_open_meteo_to_weather(weather_code=None) == "unknown"
