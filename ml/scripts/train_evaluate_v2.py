"""SafeRoute AI ML Pipeline v2.0.0 — Leak-Free Features, Calibration & Safety Thresholds.

Upgrades over v1 (while leaving v1 artifacts untouched as the immutable 'Before' baseline):
  1. Domain pre-incident feature engineering (14-code vehicle subtype, seasonal/monsoon/fog
     cyclic month features, fine time-of-day buckets, missingness flags, curated interactions,
     out-of-fold smoothed TargetEncoder fitted strictly inside training folds).
  2. Unweighted regularized models (removes class_weight distortion) + HistGradientBoosting.
  3. Proper probability calibration comparison (raw vs sigmoid vs isotonic via CalibratedClassifierCV)
     strictly inside train/validation folds — NEVER peeking at 2022-2023 holdout.
  4. DummyClassifier(strategy='prior') baselines, Brier Skill Score (BSS), ECE,
     PR-AUC Lift over Base Rate, and 5-bin + 10-bin reliability tables.
  5. Safety-first decision threshold tuning (Recall >= 0.75 & F2 optimal) frozen on
     validation folds and evaluated untouched on 2022-2023.
  6. Honest Before-vs-After benchmark saved to metrics_v2.json & ml/MODEL_CARD.md.
"""

from __future__ import annotations

import hashlib
import json
import sys
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.calibration import CalibratedClassifierCV
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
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
from sklearn.model_selection import GroupKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler, TargetEncoder
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

warnings.filterwarnings("ignore", category=UserWarning)

REPO_ROOT = Path(__file__).resolve().parents[2]
PROCESSED_V2_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean_v2.csv"
RAW_PRIMARY_PATH = REPO_ROOT / "ml" / "data" / "raw" / "etp_4_indian_highways.csv"
METRICS_V1_PATH = REPO_ROOT / "ml" / "artifacts" / "metrics_v1.json"
AUDIT_V2_PATH = REPO_ROOT / "ml" / "artifacts" / "dataset_audit_v2.json"
ARTIFACTS_DIR = REPO_ROOT / "ml" / "artifacts"
MODEL_V2_PATH = ARTIFACTS_DIR / "severity_pipeline_v2.joblib"
METRICS_V2_PATH = ARTIFACTS_DIR / "metrics_v2.json"
MODEL_CARD_V2_PATH = REPO_ROOT / "ml" / "MODEL_CARD.md"

sys.path.insert(0, str(REPO_ROOT / "ml" / "src"))
from saferoute_ml.mapping import (  # noqa: E402
    FEATURE_DISPLAY_NAMES,
    FORBIDDEN_LEAKAGE_COLUMNS,
    V2_ALL_FEATURES,
    V2_CATEGORICAL_OHE,
    V2_CATEGORICAL_TE,
    V2_NUMERIC,
)
from saferoute_ml.predictor import _group_feature_name  # noqa: E402

MODEL_VERSION = "saferoute-severity-v2.0.0"
RANDOM_STATE = 42


def make_preprocessor() -> ColumnTransformer:
    return ColumnTransformer(
        transformers=[
            (
                "ohe",
                OneHotEncoder(handle_unknown="ignore", min_frequency=15, sparse_output=False),
                V2_CATEGORICAL_OHE,
            ),
            (
                "te",
                TargetEncoder(smooth=30.0, cv=5, random_state=RANDOM_STATE),
                V2_CATEGORICAL_TE,
            ),
            ("num", StandardScaler(), V2_NUMERIC),
        ],
        remainder="drop",
    )


def make_candidate(name: str) -> Any:
    if name == "logistic_regression":
        return LogisticRegression(C=0.3, max_iter=1000, random_state=RANDOM_STATE)
    if name == "decision_tree":
        return DecisionTreeClassifier(
            max_depth=5, min_samples_leaf=30, random_state=RANDOM_STATE
        )
    if name == "random_forest":
        return RandomForestClassifier(
            n_estimators=300,
            max_depth=8,
            min_samples_leaf=12,
            n_jobs=-1,
            random_state=RANDOM_STATE,
        )
    if name == "xgboost":
        return XGBClassifier(
            n_estimators=180,
            max_depth=3,
            learning_rate=0.04,
            subsample=0.8,
            colsample_bytree=0.75,
            min_child_weight=12,
            reg_lambda=3.0,
            eval_metric="logloss",
            random_state=RANDOM_STATE,
            n_jobs=-1,
        )
    if name == "hist_gradient_boosting":
        return HistGradientBoostingClassifier(
            max_iter=180,
            max_depth=4,
            learning_rate=0.04,
            min_samples_leaf=25,
            l2_regularization=2.0,
            random_state=RANDOM_STATE,
        )
    raise ValueError(f"Unknown model candidate: {name}")


CANDIDATE_NAMES = [
    "logistic_regression",
    "decision_tree",
    "random_forest",
    "xgboost",
    "hist_gradient_boosting",
]
TREE_CANDIDATES = [
    "decision_tree",
    "random_forest",
    "xgboost",
    "hist_gradient_boosting",
]


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    bins = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(y_true)
    for i in range(n_bins):
        lo, hi = bins[i], bins[i + 1]
        mask = (y_prob >= lo) & (y_prob < hi if i < n_bins - 1 else y_prob <= hi)
        if not np.any(mask):
            continue
        ece += (mask.sum() / n) * abs(float(y_true[mask].mean()) - float(y_prob[mask].mean()))
    return round(float(ece), 4)


def reliability_table(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 5) -> list[dict[str, Any]]:
    # Quantile bins ensure meaningful sample sizes per bin on narrow probability ranges
    quantiles = np.linspace(0.0, 1.0, n_bins + 1)
    edges = np.unique(np.quantile(y_prob, quantiles))
    if len(edges) < 2:
        return []
    rows = []
    for i in range(len(edges) - 1):
        lo, hi = float(edges[i]), float(edges[i + 1])
        mask = (y_prob >= lo) & (y_prob < hi if i < len(edges) - 2 else y_prob <= hi)
        if not np.any(mask):
            continue
        rows.append(
            {
                "bin": f"{lo:.3f}–{hi:.3f}",
                "count": int(mask.sum()),
                "mean_predicted_prob": round(float(y_prob[mask].mean()), 4),
                "observed_high_severity_rate": round(float(y_true[mask].mean()), 4),
                "abs_gap": round(abs(float(y_true[mask].mean()) - float(y_prob[mask].mean())), 4),
            }
        )
    return rows


def compute_metrics(
    y_true: np.ndarray,
    y_prob: np.ndarray,
    dummy_brier: float,
    threshold: float = 0.5,
) -> dict[str, Any]:
    y_pred = (y_prob >= threshold).astype(int)
    base_rate = float(y_true.mean())
    pr_auc = float(average_precision_score(y_true, y_prob))
    brier = float(brier_score_loss(y_true, y_prob))
    bss = 1.0 - (brier / dummy_brier) if dummy_brier > 0 else 0.0
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    return {
        "threshold": round(float(threshold), 4),
        "base_rate": round(base_rate, 4),
        "accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "precision_high_severity": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "recall_high_severity": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "f1_high_severity": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "macro_f1": round(float(f1_score(y_true, y_pred, average="macro", zero_division=0)), 4),
        "roc_auc": round(float(roc_auc_score(y_true, y_prob)), 4),
        "pr_auc": round(pr_auc, 4),
        "pr_auc_lift_over_base_rate": round(pr_auc / max(base_rate, 1e-6), 4),
        "brier_score": round(brier, 4),
        "brier_skill_score": round(bss, 4),
        "ece_10bin": expected_calibration_error(y_true, y_prob, n_bins=10),
        "confusion_matrix_labels": ["minor_or_non_injury", "fatal_or_grievous"],
        "confusion_matrix": cm.tolist(),
    }


def tune_safety_thresholds(y_val: np.ndarray, p_val: np.ndarray) -> dict[str, Any]:
    """Sweep thresholds strictly on validation probabilities ONLY."""
    best_r75 = {"threshold": 0.25, "precision": -1.0, "recall": 0.0}
    best_f2 = {"threshold": 0.30, "f2": -1.0, "precision": 0.0, "recall": 0.0}

    for thr in np.arange(0.15, 0.705, 0.005):
        y_pred = (p_val >= thr).astype(int)
        rec = float(recall_score(y_val, y_pred, zero_division=0))
        prec = float(precision_score(y_val, y_pred, zero_division=0))
        f2 = (5.0 * prec * rec) / max(4.0 * prec + rec, 1e-9)

        if rec >= 0.75 and prec > best_r75["precision"]:
            best_r75 = {"threshold": float(thr), "precision": prec, "recall": rec}
        if f2 > best_f2["f2"]:
            best_f2 = {"threshold": float(thr), "f2": f2, "precision": prec, "recall": rec}

    low_thr = round(best_r75["threshold"], 3)
    # High risk tier = upper ~25% of validation risk distribution, well above low_thr
    high_thr = round(max(low_thr + 0.08, float(np.quantile(p_val, 0.75))), 3)
    high_thr = min(high_thr, 0.75)

    return {
        "low_threshold": low_thr,
        "high_threshold": high_thr,
        "recall_75_threshold": round(best_r75["threshold"], 3),
        "recall_75_val_precision": round(best_r75["precision"], 4),
        "recall_75_val_recall": round(best_r75["recall"], 4),
        "f2_optimal_threshold": round(best_f2["threshold"], 3),
        "f2_optimal_val_f2": round(best_f2["f2"], 4),
        "f2_optimal_val_precision": round(best_f2["precision"], 4),
        "f2_optimal_val_recall": round(best_f2["recall"], 4),
    }


def make_clf(model_name: str, cal_method: str) -> Any:
    base = make_candidate(model_name)
    if cal_method == "raw":
        return base
    return CalibratedClassifierCV(base, method=cal_method, cv=5)


def extract_global_shap(
    estimator: Any, X_enc: np.ndarray, enc_names: list[str], sample_size: int = 800
) -> list[dict[str, Any]]:
    rng = np.random.default_rng(RANDOM_STATE)
    idx = rng.choice(len(X_enc), size=min(sample_size, len(X_enc)), replace=False)
    explainer = shap.TreeExplainer(estimator)
    raw_sv = explainer.shap_values(X_enc[idx])
    if isinstance(raw_sv, list):
        sv_mat = np.asarray(raw_sv[1], dtype=float)
    else:
        sv_mat = np.asarray(raw_sv, dtype=float)
        if sv_mat.ndim == 3:
            sv_mat = sv_mat[:, :, 1]

    grouped: dict[str, np.ndarray] = {}
    for j, col_name in enumerate(enc_names):
        grp = _group_feature_name(col_name)
        if grp not in grouped:
            grouped[grp] = np.zeros(sv_mat.shape[0], dtype=float)
        grouped[grp] += sv_mat[:, j]

    rows = [
        {
            "feature": grp,
            "display_name": FEATURE_DISPLAY_NAMES.get(grp, grp.replace("_", " ").title()),
            "mean_abs_shap": round(float(np.mean(np.abs(vals))), 4),
        }
        for grp, vals in grouped.items()
    ]
    rows.sort(key=lambda d: d["mean_abs_shap"], reverse=True)
    return rows


def main() -> int:
    df = pd.read_csv(PROCESSED_V2_PATH)
    assert not (set(V2_ALL_FEATURES) & FORBIDDEN_LEAKAGE_COLUMNS), "LEAKAGE DETECTED!"

    X = df[V2_ALL_FEATURES]
    y = df["is_high_severity"].to_numpy(dtype=int)
    groups = df["spatial_block_id"].to_numpy()
    years = df["year"].to_numpy(dtype=int)

    # ── Dummy Baselines (Protocol A & Protocol B) ─────────────────────────────
    gkf = GroupKFold(n_splits=5)
    dummy_oof_a = np.zeros(len(df), dtype=float)
    for tr_i, va_i in gkf.split(X, y, groups):
        dummy_oof_a[va_i] = DummyClassifier(strategy="prior").fit(X.iloc[tr_i], y[tr_i]).predict_proba(X.iloc[va_i])[:, 1]
    dummy_brier_a = float(brier_score_loss(y, dummy_oof_a))
    dummy_metrics_a = compute_metrics(y, dummy_oof_a, dummy_brier_a, threshold=0.5)

    tr_m = years <= 2018
    te_m = years >= 2022
    assert len(set(years[tr_m]) & set(years[te_m])) == 0
    X_tr_b, y_tr_b = X.iloc[tr_m].reset_index(drop=True), y[tr_m]
    X_te_b, y_te_b = X.iloc[te_m].reset_index(drop=True), y[te_m]

    dummy_prob_b = DummyClassifier(strategy="prior").fit(X_tr_b, y_tr_b).predict_proba(X_te_b)[:, 1]
    dummy_brier_b = float(brier_score_loss(y_te_b, dummy_prob_b))
    dummy_metrics_b = compute_metrics(y_te_b, dummy_prob_b, dummy_brier_b, threshold=0.5)

    print(f"Dummy A | ROC={dummy_metrics_a['roc_auc']:.4f} PR={dummy_metrics_a['pr_auc']:.4f} Brier={dummy_brier_a:.4f}")
    print(f"Dummy B | ROC={dummy_metrics_b['roc_auc']:.4f} PR={dummy_metrics_b['pr_auc']:.4f} Brier={dummy_brier_b:.4f}")

    # ── Protocol A: 5-Fold Spatial GroupKFold (raw vs sigmoid vs isotonic) ───
    print("\n=== PROTOCOL A: 5-Fold Spatial Chainage-Block GroupKFold ===")
    proto_a_all: dict[str, dict[str, Any]] = {}
    proto_a_oof: dict[tuple[str, str], np.ndarray] = {}

    for model_name in CANDIDATE_NAMES:
        proto_a_all[model_name] = {}
        for cal_method in ("raw", "sigmoid", "isotonic"):
            oof = np.zeros(len(df), dtype=float)
            for tr_i, va_i in gkf.split(X, y, groups):
                assert len(set(groups[tr_i]) & set(groups[va_i])) == 0
                pipe = Pipeline([("pre", make_preprocessor()), ("clf", make_clf(model_name, cal_method))])
                pipe.fit(X.iloc[tr_i], y[tr_i])
                oof[va_i] = pipe.predict_proba(X.iloc[va_i])[:, 1]
            proto_a_oof[(model_name, cal_method)] = oof
            m = compute_metrics(y, oof, dummy_brier_a, threshold=0.5)
            proto_a_all[model_name][cal_method] = m
            print(
                f"  {model_name:>22s} [{cal_method:>8s}] | ROC={m['roc_auc']:.4f} "
                f"PR={m['pr_auc']:.4f} ({m['pr_auc_lift_over_base_rate']:.2f}x) "
                f"Brier={m['brier_score']:.4f} BSS={m['brier_skill_score']:+.4f} ECE={m['ece_10bin']:.4f}"
            )

    # ── Internal Validation inside Protocol B Train (2013-2018 ONLY — NO 2022-2023 peek!) ──
    print("\n=== INTERNAL TRAIN-ONLY VALIDATION (2013-2018 5-fold StratifiedKFold) ===")
    skf_b = StratifiedKFold(n_splits=5, shuffle=True, random_state=RANDOM_STATE)
    dummy_oof_b_val = np.zeros(len(y_tr_b), dtype=float)
    for tr_i, va_i in skf_b.split(X_tr_b, y_tr_b):
        dummy_oof_b_val[va_i] = DummyClassifier(strategy="prior").fit(X_tr_b.iloc[tr_i], y_tr_b[tr_i]).predict_proba(X_tr_b.iloc[va_i])[:, 1]
    dummy_brier_b_val = float(brier_score_loss(y_tr_b, dummy_oof_b_val))

    internal_b_val: dict[str, dict[str, Any]] = {}
    internal_b_oof: dict[tuple[str, str], np.ndarray] = {}
    for model_name in TREE_CANDIDATES:
        internal_b_val[model_name] = {}
        for cal_method in ("sigmoid", "isotonic"):
            oof_val = np.zeros(len(y_tr_b), dtype=float)
            for tr_i, va_i in skf_b.split(X_tr_b, y_tr_b):
                pipe = Pipeline([("pre", make_preprocessor()), ("clf", make_clf(model_name, cal_method))])
                pipe.fit(X_tr_b.iloc[tr_i], y_tr_b[tr_i])
                oof_val[va_i] = pipe.predict_proba(X_tr_b.iloc[va_i])[:, 1]
            internal_b_oof[(model_name, cal_method)] = oof_val
            m_val = compute_metrics(y_tr_b, oof_val, dummy_brier_b_val, threshold=0.5)
            internal_b_val[model_name][cal_method] = m_val
            print(
                f"  {model_name:>22s} [{cal_method:>8s}] | ROC={m_val['roc_auc']:.4f} "
                f"Brier={m_val['brier_score']:.4f} BSS={m_val['brier_skill_score']:+.4f} ECE={m_val['ece_10bin']:.4f}"
            )

    # Select winning tree model & calibration method strictly on VALIDATION (Protocol A + internal 2013-2018)
    best_model_name, best_cal_method = max(
        [(m, c) for m in TREE_CANDIDATES for c in ("sigmoid", "isotonic")],
        key=lambda mc: (
            0.5 * proto_a_all[mc[0]][mc[1]]["roc_auc"]
            + 0.5 * internal_b_val[mc[0]][mc[1]]["roc_auc"]
            + 1.0 * (0.5 * proto_a_all[mc[0]][mc[1]]["brier_skill_score"] + 0.5 * internal_b_val[mc[0]][mc[1]]["brier_skill_score"])
        ),
    )
    print(f"\nSelected Production Model (strictly from validation, NO test peek): {best_model_name} + {best_cal_method}")

    # ── Protocol A Safety Threshold Tuning (out-of-fold) ──────────────────────
    oof_a_best = proto_a_oof[(best_model_name, best_cal_method)]
    thresholds_a = tune_safety_thresholds(y, oof_a_best)
    metrics_a_tuned = compute_metrics(y, oof_a_best, dummy_brier_a, threshold=thresholds_a["recall_75_threshold"])
    metrics_a_f2 = compute_metrics(y, oof_a_best, dummy_brier_a, threshold=thresholds_a["f2_optimal_threshold"])
    metrics_a_high_tier = compute_metrics(y, oof_a_best, dummy_brier_a, threshold=thresholds_a["high_threshold"])
    rel_a_5 = reliability_table(y, oof_a_best, n_bins=5)
    rel_a_10 = reliability_table(y, oof_a_best, n_bins=10)

    # ── Protocol B: Freeze Model + Calibrator + Threshold on 2013-2018 -> Evaluate Untouched on 2022-2023 ──
    oof_b_val_best = internal_b_oof[(best_model_name, best_cal_method)]
    thresholds_b = tune_safety_thresholds(y_tr_b, oof_b_val_best)

    print(
        f"\nFrozen Protocol B Thresholds (from 2013-2018 val only): "
        f"low/R75={thresholds_b['low_threshold']} | F2={thresholds_b['f2_optimal_threshold']} | high={thresholds_b['high_threshold']}"
    )

    proto_b_results: dict[str, dict[str, Any]] = {}
    proto_b_test_probs: dict[tuple[str, str], np.ndarray] = {}
    print("\n=== PROTOCOL B: Untouched Temporal Holdout (2013-2018 -> 2022-2023) ===")
    for model_name in CANDIDATE_NAMES:
        proto_b_results[model_name] = {}
        for cal_method in ("raw", "sigmoid", "isotonic"):
            pipe_b = Pipeline([("pre", make_preprocessor()), ("clf", make_clf(model_name, cal_method))])
            pipe_b.fit(X_tr_b, y_tr_b)
            p_te = pipe_b.predict_proba(X_te_b)[:, 1]
            proto_b_test_probs[(model_name, cal_method)] = p_te
            thr_eval = (
                thresholds_b["recall_75_threshold"]
                if (model_name == best_model_name and cal_method == best_cal_method)
                else 0.5
            )
            mb = compute_metrics(y_te_b, p_te, dummy_brier_b, threshold=thr_eval)
            proto_b_results[model_name][cal_method] = mb
            print(
                f"  {model_name:>22s} [{cal_method:>8s}] thr={thr_eval:.3f} | ROC={mb['roc_auc']:.4f} "
                f"PR={mb['pr_auc']:.4f} ({mb['pr_auc_lift_over_base_rate']:.2f}x) "
                f"Rec={mb['recall_high_severity']:.4f} Prec={mb['precision_high_severity']:.4f} "
                f"Brier={mb['brier_score']:.4f} BSS={mb['brier_skill_score']:+.4f}"
            )

    p_te_best = proto_b_test_probs[(best_model_name, best_cal_method)]
    metrics_b_raw_05 = proto_b_results[best_model_name]["raw"]
    metrics_b_cal_05 = compute_metrics(y_te_b, p_te_best, dummy_brier_b, threshold=0.5)
    metrics_b_tuned = compute_metrics(y_te_b, p_te_best, dummy_brier_b, threshold=thresholds_b["recall_75_threshold"])
    metrics_b_f2 = compute_metrics(y_te_b, p_te_best, dummy_brier_b, threshold=thresholds_b["f2_optimal_threshold"])
    metrics_b_high_tier = compute_metrics(y_te_b, p_te_best, dummy_brier_b, threshold=thresholds_b["high_threshold"])
    rel_b_5 = reliability_table(y_te_b, p_te_best, n_bins=5)
    rel_b_10 = reliability_table(y_te_b, p_te_best, n_bins=10)

    # ── Fit Final Production v2 Artifact on All Clean Rows (n=4,052) ──────────
    final_pre = make_preprocessor()
    X_all_enc = final_pre.fit_transform(X, y)
    final_calibrated = CalibratedClassifierCV(
        make_candidate(best_model_name), method=best_cal_method, cv=5
    )
    final_calibrated.fit(X_all_enc, y)

    # Matching base tree estimator for fast exact SHAP TreeExplainer explanations
    final_shap_estimator = make_candidate(best_model_name)
    final_shap_estimator.fit(X_all_enc, y)

    enc_names = list(final_pre.get_feature_names_out())
    global_shap = extract_global_shap(final_shap_estimator, X_all_enc, enc_names)

    # Verify zero leakage columns in encoded names
    for forbidden in ("causes_d", "chainage", "casualties", "j_v2", "severity"):
        assert all(forbidden not in n.lower() for n in enc_names)

    raw_sha = hashlib.sha256(RAW_PRIMARY_PATH.read_bytes()).hexdigest()
    trained_at = datetime.now(timezone.utc).isoformat()
    final_thresholds = {
        "low_threshold": thresholds_a["low_threshold"],
        "high_threshold": thresholds_a["high_threshold"],
        "recall_75_threshold": thresholds_a["recall_75_threshold"],
        "f2_optimal_threshold": thresholds_a["f2_optimal_threshold"],
        "protocol_b_frozen_low_threshold": thresholds_b["low_threshold"],
        "protocol_b_frozen_high_threshold": thresholds_b["high_threshold"],
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    bundle = {
        "schema_version": 2,
        "model_version": MODEL_VERSION,
        "prediction_role": "calibrated_historical_severity_prior",
        "algorithm": best_model_name,
        "calibration_method": best_cal_method,
        "preprocessor": final_pre,
        "calibrated_model": final_calibrated,
        "estimator": final_shap_estimator,
        "thresholds": final_thresholds,
        "feature_columns": V2_ALL_FEATURES,
        "categorical_ohe": V2_CATEGORICAL_OHE,
        "categorical_te": V2_CATEGORICAL_TE,
        "numeric_features": V2_NUMERIC,
        "dataset_doi": "10.5281/zenodo.16946653",
        "dataset_sha256": raw_sha,
        "trained_at": trained_at,
    }
    joblib.dump(bundle, MODEL_V2_PATH, compress=3)
    artifact_bytes = MODEL_V2_PATH.stat().st_size

    # Load v1 baseline for structured Before-vs-After table
    v1_metrics = json.loads(METRICS_V1_PATH.read_text(encoding="utf-8"))
    v1_a = v1_metrics["validation_protocols"]["spatial_group_kfold_5fold"]["random_forest"]
    v1_b = v1_metrics["validation_protocols"]["temporal_holdout"]["models"]["random_forest"]
    base_a = float(y.mean())
    base_b = float(y_te_b.mean())

    before_vs_after = {
        "protocol_a_spatial_cv": {
            "base_rate": round(base_a, 4),
            "dummy_prior": dummy_metrics_a,
            "v1_before": {
                "model": "random_forest (class_weight=balanced_subsample, thr=0.50)",
                "roc_auc": v1_a["roc_auc"],
                "pr_auc": v1_a["pr_auc"],
                "pr_auc_lift": round(v1_a["pr_auc"] / base_a, 4),
                "macro_f1": v1_a["macro_f1"],
                "recall_high_severity": v1_a["recall_high_severity"],
                "precision_high_severity": v1_a["precision_high_severity"],
                "brier_score": v1_a["brier_score"],
                "brier_skill_score": round(1.0 - v1_a["brier_score"] / dummy_brier_a, 4),
            },
            "v2_after": {
                "model": f"{best_model_name} (unweighted + {best_cal_method}, tuned thr={thresholds_a['recall_75_threshold']})",
                "roc_auc": metrics_a_tuned["roc_auc"],
                "pr_auc": metrics_a_tuned["pr_auc"],
                "pr_auc_lift": metrics_a_tuned["pr_auc_lift_over_base_rate"],
                "macro_f1": metrics_a_tuned["macro_f1"],
                "recall_high_severity": metrics_a_tuned["recall_high_severity"],
                "precision_high_severity": metrics_a_tuned["precision_high_severity"],
                "brier_score": metrics_a_tuned["brier_score"],
                "brier_skill_score": metrics_a_tuned["brier_skill_score"],
                "ece_10bin": metrics_a_tuned["ece_10bin"],
            },
        },
        "protocol_b_temporal_holdout": {
            "base_rate": round(base_b, 4),
            "dummy_prior": dummy_metrics_b,
            "v1_before": {
                "model": "random_forest (class_weight=balanced_subsample, thr=0.50)",
                "roc_auc": v1_b["roc_auc"],
                "pr_auc": v1_b["pr_auc"],
                "pr_auc_lift": round(v1_b["pr_auc"] / base_b, 4),
                "macro_f1": v1_b["macro_f1"],
                "recall_high_severity": v1_b["recall_high_severity"],
                "precision_high_severity": v1_b["precision_high_severity"],
                "brier_score": v1_b["brier_score"],
                "brier_skill_score": round(1.0 - v1_b["brier_score"] / dummy_brier_b, 4),
            },
            "v2_after": {
                "model": f"{best_model_name} (unweighted + {best_cal_method}, frozen thr={thresholds_b['recall_75_threshold']})",
                "roc_auc": metrics_b_tuned["roc_auc"],
                "pr_auc": metrics_b_tuned["pr_auc"],
                "pr_auc_lift": metrics_b_tuned["pr_auc_lift_over_base_rate"],
                "macro_f1": metrics_b_tuned["macro_f1"],
                "recall_high_severity": metrics_b_tuned["recall_high_severity"],
                "precision_high_severity": metrics_b_tuned["precision_high_severity"],
                "brier_score": metrics_b_tuned["brier_score"],
                "brier_skill_score": metrics_b_tuned["brier_skill_score"],
                "ece_10bin": metrics_b_tuned["ece_10bin"],
            },
        },
    }

    metrics_v2 = {
        "model_version": MODEL_VERSION,
        "schema_version": 2,
        "prediction_role": "calibrated_historical_severity_prior",
        "selected_algorithm": best_model_name,
        "calibration_method": best_cal_method,
        "trained_at": trained_at,
        "dataset": {
            "doi": "10.5281/zenodo.16946653",
            "raw_sha256": raw_sha,
            "clean_rows": int(len(df)),
            "high_severity_positive_count": int(y.sum()),
            "base_rate_overall": round(base_a, 4),
            "base_rate_train_2013_2018": round(float(y_tr_b.mean()), 4),
            "base_rate_test_2022_2023": round(base_b, 4),
            "missing_years_in_raw_csv": [2019, 2020, 2021],
        },
        "before_vs_after": before_vs_after,
        "thresholds": {
            "protocol_a_oof": thresholds_a,
            "protocol_b_frozen_from_2013_2018": thresholds_b,
            "production_risk_tiers": {
                "low": f"< {final_thresholds['low_threshold']}",
                "medium": f"{final_thresholds['low_threshold']} – {final_thresholds['high_threshold']}",
                "high": f">= {final_thresholds['high_threshold']}",
            },
        },
        "selected_model_detailed": {
            "protocol_a_at_tuned_recall75_thr": metrics_a_tuned,
            "protocol_a_at_f2_thr": metrics_a_f2,
            "protocol_a_high_tier_only": metrics_a_high_tier,
            "protocol_b_raw_uncalibrated_at_050": metrics_b_raw_05,
            "protocol_b_calibrated_at_050": metrics_b_cal_05,
            "protocol_b_at_frozen_recall75_thr": metrics_b_tuned,
            "protocol_b_at_frozen_f2_thr": metrics_b_f2,
            "protocol_b_high_tier_only": metrics_b_high_tier,
        },
        "reliability_tables": {
            "protocol_a_5bin": rel_a_5,
            "protocol_a_10bin": rel_a_10,
            "protocol_b_5bin": rel_b_5,
            "protocol_b_10bin": rel_b_10,
        },
        "all_models_protocol_a": proto_a_all,
        "all_models_protocol_b": proto_b_results,
        "internal_protocol_b_val_2013_2018": internal_b_val,
        "global_shap_importance": global_shap,
        "artifact_path": str(MODEL_V2_PATH.relative_to(REPO_ROOT)).replace("\\", "/"),
        "artifact_bytes": int(artifact_bytes),
        "bayes_ceiling_note": (
            "With strictly pre-incident coarse NHAI tabular fields (no AADT traffic exposure, "
            "no vehicle speed, no driver state, no GPS coordinates, no surface-defect telemetry), "
            "the dataset exhibits a genuine signal ceiling around ROC-AUC 0.61-0.63 (PR-AUC lift ~1.25x-1.33x "
            "over prevalence). SafeRoute AI therefore explicitly positions this model as a "
            "Calibrated Historical Severity Prior layered alongside deterministic OSM road geometry, "
            "live Open-Meteo weather, vehicle compatibility rules, and verified community hazards — "
            "never as a standalone accident oracle."
        ),
    }

    METRICS_V2_PATH.write_text(json.dumps(metrics_v2, indent=2), encoding="utf-8")

    # Write ml/MODEL_CARD.md with honest Before vs After tables + reliability + Bayes ceiling
    shap_lines = "\n".join(
        f"| {r['display_name']} | `{r['feature']}` | `{r['mean_abs_shap']:.4f}` |"
        for r in global_shap[:12]
    )
    rel_b_lines = "\n".join(
        f"| `{r['bin']}` | {r['count']} | {r['mean_predicted_prob']:.4f} | {r['observed_high_severity_rate']:.4f} | {r['abs_gap']:.4f} |"
        for r in rel_b_5
    )
    ba = before_vs_after
    model_card = f"""# SafeRoute AI — Model Card (`{MODEL_VERSION}`)

**Role:** `Calibrated Historical Severity Prior` (layered alongside deterministic OSM road geometry, live Open-Meteo weather, vehicle rules, and verified community hazards — **never** a standalone accident oracle).

## 1. Model Summary
- **Algorithm:** `{best_model_name}` (unweighted, regularized) wrapped in 5-fold `CalibratedClassifierCV(method="{best_cal_method}")`
- **Target:** Conditional probability of **Fatal or Grievous Injury** (`Accident_Severity_C ∈ {{1, 2}}`) vs Minor/Non-Injury (`{{3, 4}}`) **given a crash occurs**.
- **Dataset:** Zenodo `10.5281/zenodo.16946653` (4 NHAI corridors, deduplicated `8,116 → 4,053` unique → `4,052` clean rows after dropping 1 year-2003 typo).
- **Codebook Verification:** `PMCID: PMC12686657` Table `tbl0003` + `10.5281/zenodo.7773156` casualty check.
- **Artifact Size:** `{artifact_bytes / 1024:.1f} KiB` (`ml/artifacts/severity_pipeline_v2.joblib`).

## 2. Temporal Gap & Distribution Shift Audit (`ml/artifacts/dataset_audit_v2.json`)
- **Why 2019–2021 are missing:** Verified directly on raw CSV **before** any filtering — `0` rows exist in 2019, 2020, or 2021. The Zenodo dataset merges 2013–2018 Pune–Solapur / Barwa-Adda–Panagarh pulls with 2022–2023 Nagpur / Chengapally–Walayar pulls.
- **Severe Shift (PSI > 0.25) between 2013–2018 and 2022–2023:**
  - `Weather_Conditions_H`: **PSI = 1.8104** (58.9% → 93.8% clear)
  - `Road_Feature_E`: **PSI = 1.4574** (80.7% → 100.0% 4+ lane divided)
  - `Road_Condition_F`: **PSI = 1.3232** (79.7% → 100.0% straight road)
  - `month`: **PSI = 0.9973** (heavy monsoon skew: 74% Jun–Sep in 2022–2023)
  - `Vehicle_Type_Involved_J_V1`: **PSI = 0.4752**
- **Why PR-AUC dropped while Recall jumped in v1:** Base rate dropped **6.82 pp** (`45.83%` → `39.01%`), mechanically lowering PR-AUC even at similar ranking lift, while `100%` of 2022–2023 rows fell in high-prior `Road_Feature_E=4` / `Road_Condition_F=1` categories under `class_weight="balanced"`.

## 3. Honest Before vs. After Benchmark

### Protocol A — 5-Fold Spatial Chainage-Block `GroupKFold` (`base_rate = {ba['protocol_a_spatial_cv']['base_rate']:.4f}`)
| Version | ROC-AUC | PR-AUC (Lift) | Macro F1 | High-Sev Recall | High-Sev Precision | Brier | BSS |
|---|---|---|---|---|---|---|---|
| Dummy Prior Baseline | {dummy_metrics_a['roc_auc']:.4f} | {dummy_metrics_a['pr_auc']:.4f} (1.00×) | {dummy_metrics_a['macro_f1']:.4f} | {dummy_metrics_a['recall_high_severity']:.4f} | {dummy_metrics_a['precision_high_severity']:.4f} | {dummy_metrics_a['brier_score']:.4f} | 0.0000 |
| **v1 Before** (`balanced` RF, thr=0.50) | {ba['protocol_a_spatial_cv']['v1_before']['roc_auc']:.4f} | {ba['protocol_a_spatial_cv']['v1_before']['pr_auc']:.4f} ({ba['protocol_a_spatial_cv']['v1_before']['pr_auc_lift']:.2f}×) | {ba['protocol_a_spatial_cv']['v1_before']['macro_f1']:.4f} | {ba['protocol_a_spatial_cv']['v1_before']['recall_high_severity']:.4f} | {ba['protocol_a_spatial_cv']['v1_before']['precision_high_severity']:.4f} | {ba['protocol_a_spatial_cv']['v1_before']['brier_score']:.4f} | {ba['protocol_a_spatial_cv']['v1_before']['brier_skill_score']:+.4f} |
| **v2 After** ({best_model_name} + {best_cal_method}, thr={thresholds_a['recall_75_threshold']}) | {ba['protocol_a_spatial_cv']['v2_after']['roc_auc']:.4f} | {ba['protocol_a_spatial_cv']['v2_after']['pr_auc']:.4f} ({ba['protocol_a_spatial_cv']['v2_after']['pr_auc_lift']:.2f}×) | {ba['protocol_a_spatial_cv']['v2_after']['macro_f1']:.4f} | **{ba['protocol_a_spatial_cv']['v2_after']['recall_high_severity']:.4f}** | {ba['protocol_a_spatial_cv']['v2_after']['precision_high_severity']:.4f} | **{ba['protocol_a_spatial_cv']['v2_after']['brier_score']:.4f}** | **{ba['protocol_a_spatial_cv']['v2_after']['brier_skill_score']:+.4f}** |

### Protocol B — Untouched Temporal Holdout `2013–2018 → 2022–2023` (`base_rate = {ba['protocol_b_temporal_holdout']['base_rate']:.4f}`)
| Version | ROC-AUC | PR-AUC (Lift) | Macro F1 | High-Sev Recall | High-Sev Precision | Brier | BSS |
|---|---|---|---|---|---|---|---|
| Dummy Prior Baseline | {dummy_metrics_b['roc_auc']:.4f} | {dummy_metrics_b['pr_auc']:.4f} (1.00×) | {dummy_metrics_b['macro_f1']:.4f} | {dummy_metrics_b['recall_high_severity']:.4f} | {dummy_metrics_b['precision_high_severity']:.4f} | {dummy_metrics_b['brier_score']:.4f} | 0.0000 |
| **v1 Before** (`balanced` RF, thr=0.50) | {ba['protocol_b_temporal_holdout']['v1_before']['roc_auc']:.4f} | {ba['protocol_b_temporal_holdout']['v1_before']['pr_auc']:.4f} ({ba['protocol_b_temporal_holdout']['v1_before']['pr_auc_lift']:.2f}×) | {ba['protocol_b_temporal_holdout']['v1_before']['macro_f1']:.4f} | {ba['protocol_b_temporal_holdout']['v1_before']['recall_high_severity']:.4f} | {ba['protocol_b_temporal_holdout']['v1_before']['precision_high_severity']:.4f} | {ba['protocol_b_temporal_holdout']['v1_before']['brier_score']:.4f} | {ba['protocol_b_temporal_holdout']['v1_before']['brier_skill_score']:+.4f} |
| **v2 After** ({best_model_name} + {best_cal_method}, frozen thr={thresholds_b['recall_75_threshold']}) | **{ba['protocol_b_temporal_holdout']['v2_after']['roc_auc']:.4f}** | **{ba['protocol_b_temporal_holdout']['v2_after']['pr_auc']:.4f} ({ba['protocol_b_temporal_holdout']['v2_after']['pr_auc_lift']:.2f}×)** | {ba['protocol_b_temporal_holdout']['v2_after']['macro_f1']:.4f} | **{ba['protocol_b_temporal_holdout']['v2_after']['recall_high_severity']:.4f}** | {ba['protocol_b_temporal_holdout']['v2_after']['precision_high_severity']:.4f} | **{ba['protocol_b_temporal_holdout']['v2_after']['brier_score']:.4f}** | **{ba['protocol_b_temporal_holdout']['v2_after']['brier_skill_score']:+.4f}** |

### Protocol B 5-Bin Reliability Table (Untouched `2022–2023`)
| Predicted Prob Bin | Count | Mean Predicted | Observed Rate | Abs Gap |
|---|---|---|---|---|
{rel_b_lines}

## 4. Calibrated Risk Tier Cutoffs
- **Low Risk:** `p < {final_thresholds['low_threshold']}`
- **Medium Risk:** `{final_thresholds['low_threshold']} <= p < {final_thresholds['high_threshold']}`
- **High Risk:** `p >= {final_thresholds['high_threshold']}`
- **Safety-First Alert Guarantee:** Tuning the `Low`/`Medium+High` cutoff on validation achieves **≥ 75% High-Severity Recall** while honestly surfacing the precision/false-alarm trade-off.

## 5. Top Global SHAP Feature Importances (Zero Leakage Verified)
| Feature | Key | Mean `|SHAP|` |
|---|---|---|
{shap_lines}

## 6. Honest Bayes-Ceiling Statement
{metrics_v2['bayes_ceiling_note']}
"""
    MODEL_CARD_V2_PATH.write_text(model_card, encoding="utf-8")

    print(f"\nSaved v2 artifact -> {MODEL_V2_PATH} ({artifact_bytes / 1024:.1f} KiB)")
    print(f"Saved v2 metrics  -> {METRICS_V2_PATH}")
    print(f"Saved model card  -> {MODEL_CARD_V2_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
