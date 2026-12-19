"""Leakage-safe model benchmarking, probability calibration, SHAP & artifact export.

Benchmarks 4 models on BOTH:
  1. 5-fold Spatial Chainage-Block GroupKFold (no shared 10 km block across train/val)
  2. Strict Temporal Holdout (train year <= 2018, test year >= 2022)

Also evaluates a companion 3-class severity model (No Injury / Minor / Fatal-Grievous)
to document the trade-off transparently in metrics_v1.json.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import GroupKFold
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean.csv"
RAW_PRIMARY_PATH = REPO_ROOT / "ml" / "data" / "raw" / "etp_4_indian_highways.csv"
ARTIFACTS_DIR = REPO_ROOT / "ml" / "artifacts"
MODEL_ARTIFACT_PATH = ARTIFACTS_DIR / "severity_pipeline_v1.joblib"
METRICS_PATH = ARTIFACTS_DIR / "metrics_v1.json"
MODEL_CARD_PATH = ARTIFACTS_DIR / "model_card_v1.md"

sys.path.insert(0, str(REPO_ROOT / "ml" / "src"))
from saferoute_ml.mapping import (  # noqa: E402
    FEATURE_DISPLAY_NAMES,
    FORBIDDEN_LEAKAGE_COLUMNS,
    PRE_INCIDENT_CATEGORICAL,
    PRE_INCIDENT_NUMERIC,
)
from saferoute_ml.predictor import _extract_positive_shap_row, _group_feature_name  # noqa: E402

MODEL_VERSION = "saferoute-severity-v1.0.0"
RANDOM_STATE = 42


def make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), PRE_INCIDENT_CATEGORICAL),
            ("num", StandardScaler(), PRE_INCIDENT_NUMERIC),
        ],
        remainder="drop",
    )


def build_candidates(scale_pos_weight: float) -> dict[str, Any]:
    return {
        "logistic_regression": LogisticRegression(
            C=0.5, max_iter=1000, class_weight="balanced", random_state=RANDOM_STATE
        ),
        "decision_tree": DecisionTreeClassifier(
            max_depth=6, min_samples_leaf=25, class_weight="balanced", random_state=RANDOM_STATE
        ),
        "random_forest": RandomForestClassifier(
            n_estimators=300,
            max_depth=10,
            min_samples_leaf=10,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=RANDOM_STATE,
        ),
        "xgboost": XGBClassifier(
            n_estimators=180,
            max_depth=4,
            learning_rate=0.05,
            subsample=0.85,
            colsample_bytree=0.85,
            min_child_weight=8,
            reg_lambda=2.0,
            scale_pos_weight=scale_pos_weight,
            eval_metric="logloss",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        ),
    }


def binary_metrics(y_true: np.ndarray, y_prob: np.ndarray, threshold: float = 0.5) -> dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    return {
        "threshold": round(float(threshold), 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_high_severity": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall_high_severity": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_high_severity": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(float(average_precision_score(y_true, y_prob)), 4),
        "brier_score": round(float(brier_score_loss(y_true, y_prob)), 4),
        "confusion_matrix_labels": ["minor_or_non_injury", "fatal_or_grievous"],
        "confusion_matrix": cm.tolist(),
    }


def fit_platt_calibrator(oof_probs: np.ndarray, y_true: np.ndarray) -> LogisticRegression:
    eps = 1e-6
    clipped = np.clip(oof_probs, eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped)).reshape(-1, 1)
    cal = LogisticRegression(C=1.0, max_iter=500, random_state=RANDOM_STATE)
    cal.fit(logits, y_true)
    return cal


def apply_calibrator(cal: LogisticRegression, probs: np.ndarray) -> np.ndarray:
    eps = 1e-6
    clipped = np.clip(probs, eps, 1.0 - eps)
    logits = np.log(clipped / (1.0 - clipped)).reshape(-1, 1)
    return cal.predict_proba(logits)[:, 1]


def choose_risk_thresholds(y_true: np.ndarray, cal_probs: np.ndarray) -> dict[str, float]:
    """Select conservative Low/Medium/High thresholds on out-of-fold calibrated probs.

    Targets:
      - low_threshold: at least ~0.75 recall for Fatal/Grievous caught as Medium+High
      - high_threshold: upper-risk tier (~70th percentile of risk distribution)
    """
    pos_probs = np.sort(cal_probs[y_true == 1])
    low_thr = float(np.quantile(pos_probs, 0.25))  # catches >=75% of high-severity cases as Med+High
    high_thr = float(np.quantile(cal_probs, 0.72))
    low_thr = round(max(0.25, min(low_thr, 0.45)), 3)
    high_thr = round(max(low_thr + 0.08, min(high_thr, 0.70)), 3)
    return {"low_threshold": low_thr, "high_threshold": high_thr}


def evaluate_3class_companion(df: pd.DataFrame, feature_cols: list[str]) -> dict[str, Any]:
    """Companion 3-class check (0=No Injury, 1=Minor, 2=Fatal/Grievous) on Spatial CV."""
    X = df[feature_cols]
    y = df["severity_3class"].to_numpy()
    groups = df["spatial_block_id"].to_numpy()
    gkf = GroupKFold(n_splits=5)
    oof_pred = np.zeros(len(df), dtype=int)
    oof_prob = np.zeros((len(df), 3), dtype=float)
    for tr_idx, va_idx in gkf.split(X, y, groups):
        pre = make_preprocessor()
        X_tr = pre.fit_transform(X.iloc[tr_idx])
        X_va = pre.transform(X.iloc[va_idx])
        clf = RandomForestClassifier(
            n_estimators=250,
            max_depth=10,
            min_samples_leaf=10,
            class_weight="balanced_subsample",
            n_jobs=-1,
            random_state=RANDOM_STATE,
        )
        clf.fit(X_tr, y[tr_idx])
        probs = clf.predict_proba(X_va)
        oof_prob[va_idx] = probs
        oof_pred[va_idx] = np.argmax(probs, axis=1)

    recalls = recall_score(y, oof_pred, average=None, labels=[0, 1, 2], zero_division=0)
    return {
        "model": "random_forest_3class",
        "protocol": "5-fold_spatial_group_kfold",
        "accuracy": round(float(accuracy_score(y, oof_pred)), 4),
        "macro_f1": round(float(f1_score(y, oof_pred, average="macro", zero_division=0)), 4),
        "roc_auc_ovr_macro": round(
            float(roc_auc_score(y, oof_prob, multi_class="ovr", average="macro")), 4
        ),
        "per_class_recall": {
            "no_injury": round(float(recalls[0]), 4),
            "minor_injury": round(float(recalls[1]), 4),
            "fatal_or_grievous": round(float(recalls[2]), 4),
        },
        "confusion_matrix_labels": ["no_injury", "minor_injury", "fatal_or_grievous"],
        "confusion_matrix": confusion_matrix(y, oof_pred, labels=[0, 1, 2]).tolist(),
    }


def main() -> int:
    df = pd.read_csv(PROCESSED_PATH)
    feature_cols = PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC
    assert not (set(feature_cols) & FORBIDDEN_LEAKAGE_COLUMNS), "Leakage detected!"

    X = df[feature_cols]
    y = df["is_high_severity"].to_numpy(dtype=int)
    groups = df["spatial_block_id"].to_numpy()
    years = df["year"].to_numpy(dtype=int)

    pos_count = int(y.sum())
    neg_count = int(len(y) - pos_count)
    scale_pos_weight = neg_count / max(pos_count, 1)

    # ── Protocol A: 5-fold Spatial Chainage-Block GroupKFold ──────────────────
    gkf = GroupKFold(n_splits=5)
    spatial_results: dict[str, dict[str, Any]] = {}
    oof_probs_by_model: dict[str, np.ndarray] = {}

    for name in build_candidates(scale_pos_weight):
        oof_probs = np.zeros(len(df), dtype=float)
        for tr_idx, va_idx in gkf.split(X, y, groups):
            # Guarantee zero shared spatial blocks
            assert len(set(groups[tr_idx]) & set(groups[va_idx])) == 0
            pre = make_preprocessor()
            X_tr = pre.fit_transform(X.iloc[tr_idx])
            X_va = pre.transform(X.iloc[va_idx])
            model = build_candidates(scale_pos_weight)[name]
            model.fit(X_tr, y[tr_idx])
            oof_probs[va_idx] = model.predict_proba(X_va)[:, 1]
        oof_probs_by_model[name] = oof_probs
        spatial_results[name] = binary_metrics(y, oof_probs, threshold=0.5)
        print(
            f"[Spatial CV] {name:>20s} | ROC-AUC={spatial_results[name]['roc_auc']:.4f} "
            f"| Macro-F1={spatial_results[name]['macro_f1']:.4f} "
            f"| HighSev Recall={spatial_results[name]['recall_high_severity']:.4f} "
            f"| Brier={spatial_results[name]['brier_score']:.4f}"
        )

    # ── Protocol B: Strict Temporal Holdout (<= 2018 train -> >= 2022 test) ───
    tr_mask = years <= 2018
    te_mask = years >= 2022
    assert len(set(years[tr_mask]) & set(years[te_mask])) == 0

    temporal_results: dict[str, dict[str, Any]] = {}
    temporal_split_info = {
        "train_years": sorted(int(v) for v in set(years[tr_mask])),
        "test_years": sorted(int(v) for v in set(years[te_mask])),
        "train_rows": int(tr_mask.sum()),
        "test_rows": int(te_mask.sum()),
        "train_high_severity_rate": round(float(y[tr_mask].mean()), 4),
        "test_high_severity_rate": round(float(y[te_mask].mean()), 4),
    }

    tr_scale_pos = float((y[tr_mask] == 0).sum()) / max(float((y[tr_mask] == 1).sum()), 1.0)
    pre_temp = make_preprocessor()
    X_tr_t = pre_temp.fit_transform(X.iloc[tr_mask])
    X_te_t = pre_temp.transform(X.iloc[te_mask])
    for name in build_candidates(tr_scale_pos):
        model = build_candidates(tr_scale_pos)[name]
        model.fit(X_tr_t, y[tr_mask])
        probs_t = model.predict_proba(X_te_t)[:, 1]
        temporal_results[name] = binary_metrics(y[te_mask], probs_t, threshold=0.5)
        print(
            f"[Temporal]   {name:>20s} | ROC-AUC={temporal_results[name]['roc_auc']:.4f} "
            f"| Macro-F1={temporal_results[name]['macro_f1']:.4f} "
            f"| HighSev Recall={temporal_results[name]['recall_high_severity']:.4f} "
            f"| Brier={temporal_results[name]['brier_score']:.4f}"
        )

    # Companion 3-class evaluation
    companion_3class = evaluate_3class_companion(df, feature_cols)
    print(
        f"[3-Class CV] random_forest_3class | Macro-F1={companion_3class['macro_f1']:.4f} "
        f"| ROC-AUC(OvR)={companion_3class['roc_auc_ovr_macro']:.4f}"
    )

    # Objective selection among TreeExplainer-compatible models (decision_tree, random_forest, xgboost)
    tree_candidates = ["xgboost", "random_forest", "decision_tree"]
    best_name = max(
        tree_candidates,
        key=lambda n: (
            0.6 * spatial_results[n]["roc_auc"]
            + 0.4 * temporal_results[n]["roc_auc"]
        ),
    )
    print(f"\nSelected production tree model (SHAP TreeExplainer compatible): {best_name}")

    # Out-of-fold Platt calibration on selected model
    selected_oof_raw = oof_probs_by_model[best_name]
    calibrator = fit_platt_calibrator(selected_oof_raw, y)
    selected_oof_cal = apply_calibrator(calibrator, selected_oof_raw)
    thresholds = choose_risk_thresholds(y, selected_oof_cal)

    cal_metrics_at_low = binary_metrics(y, selected_oof_cal, threshold=thresholds["low_threshold"])
    cal_metrics_at_high = binary_metrics(y, selected_oof_cal, threshold=thresholds["high_threshold"])

    # Fit final preprocessor + selected estimator on full cleaned dataset
    final_preprocessor = make_preprocessor()
    X_all = final_preprocessor.fit_transform(X)
    final_estimator = build_candidates(scale_pos_weight)[best_name]
    final_estimator.fit(X_all, y)

    # Global SHAP feature importance aggregated back to logical input features
    explainer = shap.TreeExplainer(final_estimator)
    sample_idx = np.random.default_rng(RANDOM_STATE).choice(
        len(X_all), size=min(800, len(X_all)), replace=False
    )
    raw_sv = explainer.shap_values(X_all[sample_idx])
    if isinstance(raw_sv, list):
        sv_mat = np.asarray(raw_sv[1], dtype=float)
    else:
        sv_mat = np.asarray(raw_sv, dtype=float)
        if sv_mat.ndim == 3:
            sv_mat = sv_mat[:, :, 1]

    enc_names = list(final_preprocessor.get_feature_names_out())
    grouped_abs: dict[str, np.ndarray] = {}
    for j, col_name in enumerate(enc_names):
        grp = _group_feature_name(col_name)
        if grp not in grouped_abs:
            grouped_abs[grp] = np.zeros(sv_mat.shape[0], dtype=float)
        grouped_abs[grp] += sv_mat[:, j]

    global_shap = [
        {
            "feature": grp,
            "display_name": FEATURE_DISPLAY_NAMES.get(
                grp, "Time of Day (Cyclic)" if grp == "time_of_day" else grp
            ),
            "mean_abs_shap": round(float(np.mean(np.abs(vals))), 4),
        }
        for grp, vals in grouped_abs.items()
    ]
    global_shap.sort(key=lambda d: d["mean_abs_shap"], reverse=True)

    # Check raw dataset SHA-256
    raw_sha = hashlib.sha256(RAW_PRIMARY_PATH.read_bytes()).hexdigest()

    # Save versioned artifact bundle
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "model_version": MODEL_VERSION,
        "algorithm": best_name,
        "preprocessor": final_preprocessor,
        "estimator": final_estimator,
        "calibrator": calibrator,
        "thresholds": thresholds,
        "categorical_features": PRE_INCIDENT_CATEGORICAL,
        "numeric_features": PRE_INCIDENT_NUMERIC,
        "dataset_doi": "10.5281/zenodo.16946653",
        "dataset_sha256": raw_sha,
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
    joblib.dump(bundle, MODEL_ARTIFACT_PATH, compress=3)
    artifact_bytes = MODEL_ARTIFACT_PATH.stat().st_size

    metrics_payload = {
        "model_version": MODEL_VERSION,
        "selected_algorithm": best_name,
        "trained_at": bundle["trained_at"],
        "dataset": {
            "doi": "10.5281/zenodo.16946653",
            "raw_sha256": raw_sha,
            "clean_rows": int(len(df)),
            "high_severity_positive_count": pos_count,
            "minor_or_non_injury_count": neg_count,
            "high_severity_base_rate": round(float(y.mean()), 4),
            "unique_spatial_blocks_10km": int(df["spatial_block_id"].nunique()),
        },
        "validation_protocols": {
            "spatial_group_kfold_5fold": spatial_results,
            "temporal_holdout": {
                "split_info": temporal_split_info,
                "models": temporal_results,
            },
        },
        "calibration_and_thresholds": {
            "method": "out_of_fold_platt_scaling",
            "uncalibrated_oof_brier": round(float(brier_score_loss(y, selected_oof_raw)), 4),
            "calibrated_oof_brier": round(float(brier_score_loss(y, selected_oof_cal)), 4),
            "thresholds": thresholds,
            "alert_tier_med_plus_high_at_low_threshold": cal_metrics_at_low,
            "alert_tier_high_only_at_high_threshold": cal_metrics_at_high,
            "oof_risk_band_distribution": {
                "low": int((selected_oof_cal < thresholds["low_threshold"]).sum()),
                "medium": int(
                    (
                        (selected_oof_cal >= thresholds["low_threshold"])
                        & (selected_oof_cal < thresholds["high_threshold"])
                    ).sum()
                ),
                "high": int((selected_oof_cal >= thresholds["high_threshold"]).sum()),
            },
        },
        "companion_3class_spatial_cv": companion_3class,
        "global_shap_importance": global_shap,
        "artifact_path": str(MODEL_ARTIFACT_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifact_bytes": int(artifact_bytes),
        "scientific_limitations": [
            "Estimates conditional injury severity (Fatal/Grievous vs Minor/Non-Injury) IF a crash occurs — NOT crash probability (no AADT exposure denominator).",
            "Post-crash variables (Causes_D, Vehicle_Type_Involved_J_V2, casualty counts, chainage markers) were strictly excluded to prevent target leakage.",
            "Original Zenodo CSV contained 8,116 raw rows with only 4,053 exact unique rows; deduplicated prior to splitting (plus 1 anomalous year-2003 row dropped).",
            "Moderate ROC-AUC reflects genuine pre-incident uncertainty when human error, exact speed, and traffic density are unobserved.",
            "Trained on 4 NHAI corridors; non-highway rural/tertiary/residential roads receive a domain_shift_warning.",
        ],
    }
    METRICS_PATH.write_text(json.dumps(metrics_payload, indent=2), encoding="utf-8")

    # Write concise Model Card
    top_shap_lines = "\n".join(
        f"| {row['display_name']} | `{row['feature']}` | `{row['mean_abs_shap']:.4f}` |"
        for row in global_shap
    )
    spatial_rows = "\n".join(
        f"| `{m}` | {r['roc_auc']:.4f} | {r['pr_auc']:.4f} | {r['macro_f1']:.4f} | {r['recall_high_severity']:.4f} | {r['brier_score']:.4f} |"
        for m, r in spatial_results.items()
    )
    temp_rows = "\n".join(
        f"| `{m}` | {r['roc_auc']:.4f} | {r['pr_auc']:.4f} | {r['macro_f1']:.4f} | {r['recall_high_severity']:.4f} | {r['brier_score']:.4f} |"
        for m, r in temporal_results.items()
    )
    card = f"""# Model Card — {MODEL_VERSION}

## Overview
- **Algorithm:** `{best_name}` (with out-of-fold Platt probability calibration)
- **Prediction Target:** Conditional probability of **Fatal or Grievous Injury** (`Accident_Severity_C ∈ {{1, 2}}`) vs Minor/Non-Injury (`{{3, 4}}`) **given a crash occurs**.
- **Training Data:** Zenodo `10.5281/zenodo.16946653` (NHAI corridors: Pune–Solapur NH-9, Barwa-Adda–Panagarh NH-2, Chengapally–Walayar TN, Nagpur MH). **8,116 raw → 4,053 exact unique → {len(df)} final clean rows** (1 year-2003 typo dropped).
- **Codebook Verification:** `PMCID: PMC12686657` Table `tbl0003` + `10.5281/zenodo.7773156` casualty columns.
- **Artifact Size:** `{artifact_bytes / 1024:.1f} KiB`

## Honest Out-of-Sample Validation

### Protocol A — 5-Fold Spatial Chainage-Block `GroupKFold` ({df['spatial_block_id'].nunique()} blocks)
| Model | ROC-AUC | PR-AUC | Macro F1 | High-Sev Recall | Brier |
|---|---|---|---|---|---|
{spatial_rows}

### Protocol B — Strict Temporal Holdout (Train {temporal_split_info['train_years']} n={temporal_split_info['train_rows']} → Test {temporal_split_info['test_years']} n={temporal_split_info['test_rows']})
| Model | ROC-AUC | PR-AUC | Macro F1 | High-Sev Recall | Brier |
|---|---|---|---|---|---|
{temp_rows}

### Calibrated Risk Thresholds (Out-of-Fold)
- **Low Risk:** `< {thresholds['low_threshold']}`
- **Medium Risk:** `{thresholds['low_threshold']} – {thresholds['high_threshold']}`
- **High Risk:** `≥ {thresholds['high_threshold']}`
- **Brier Score:** `{brier_score_loss(y, selected_oof_raw):.4f}` (raw) → `{brier_score_loss(y, selected_oof_cal):.4f}` (Platt calibrated)
- **High-Severity Recall (Medium + High alert tier):** `{cal_metrics_at_low['recall_high_severity']:.4f}`

## Global SHAP Importance (Aggregated by Input Feature)
| Feature | Key | Mean `|SHAP|` |
|---|---|---|
{top_shap_lines}

## Scientific Limitations
- Conditional severity ≠ future crash probability (no traffic-volume/AADT exposure data).
- Excluding post-crash leakage (`Causes_D`, `Vehicle_Type_Involved_J_V2`, casualty counts, chainage markers) yields realistic, honest moderate ROC-AUC instead of inflated ~0.95+ leaked scores.
- Segments outside NHAI highway classes (`motorway`/`trunk`/`primary`) emit `domain_shift_warning=true`.
- Missing ≥ 2 of (`road_feature`, `road_condition`, `weather_condition`) emits `risk_category="unknown"` and `insufficient_data=true` (never Low Risk).
"""
    MODEL_CARD_PATH.write_text(card, encoding="utf-8")

    print(f"\nSaved artifact -> {MODEL_ARTIFACT_PATH} ({artifact_bytes / 1024:.1f} KiB)")
    print(f"Saved metrics  -> {METRICS_PATH}")
    print(f"Saved card     -> {MODEL_CARD_PATH}")
    print(f"Risk thresholds: {thresholds} | Calibrated Brier: {brier_score_loss(y, selected_oof_cal):.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
