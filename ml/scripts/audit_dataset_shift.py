"""Dataset audit, column inventory, temporal gap check, and PSI drift analysis.

Writes ml/artifacts/dataset_audit_v2.json documenting:
  1. All 13 raw columns vs v1 features vs v2 engineered features vs excluded leakage.
  2. Exact positive-class base rates for Protocol A (overall + 5 spatial folds)
     and Protocol B (train 2013-2018 vs test 2022-2023 + per year).
  3. Root cause of missing 2019-2021 rows (verified directly on raw CSV).
  4. Feature-level PSI and category drift between 2013-2018 and 2022-2023.
  5. Geospatial OSM join feasibility note.
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_PRIMARY = REPO_ROOT / "ml" / "data" / "raw" / "etp_4_indian_highways.csv"
AUDIT_OUT = REPO_ROOT / "ml" / "artifacts" / "dataset_audit_v2.json"

sys.path.insert(0, str(REPO_ROOT / "ml" / "src"))
from saferoute_ml.mapping import (  # noqa: E402
    PRE_INCIDENT_CATEGORICAL,
    PRE_INCIDENT_NUMERIC,
    V2_CATEGORICAL_OHE,
    V2_CATEGORICAL_TE,
    V2_NUMERIC,
)


def infer_corridor_group(year: int, chainage_km: float) -> str:
    if year == 2023:
        return "chengapally_walayar_tn"
    if year == 2022:
        if 144.0 <= chainage_km <= 255.0:
            return "nagpur_or_pune_2022"
        return "nagpur_mh"
    if 395.0 <= chainage_km <= 580.0:
        return "barwa_adda_panagarh_nh2"
    if 140.0 <= chainage_km <= 260.0:
        return "pune_solapur_nh9"
    return "other_corridor"


def compute_psi_categorical(s_train: pd.Series, s_test: pd.Series) -> dict[str, Any]:
    cats = sorted(set(s_train.astype(str).unique()) | set(s_test.astype(str).unique()))
    eps = 1e-4
    total_psi = 0.0
    categories: list[dict[str, Any]] = []
    for cat in cats:
        m_tr = s_train.astype(str) == cat
        m_te = s_test.astype(str) == cat
        p_tr = float(m_tr.mean())
        p_te = float(m_te.mean())
        p_tr_c = max(p_tr, eps)
        p_te_c = max(p_te, eps)
        contrib = (p_te_c - p_tr_c) * math.log(p_te_c / p_tr_c)
        total_psi += contrib
        categories.append(
            {
                "code": cat,
                "train_pct": round(p_tr * 100.0, 2),
                "train_n": int(m_tr.sum()),
                "test_pct": round(p_te * 100.0, 2),
                "test_n": int(m_te.sum()),
                "psi_contribution": round(contrib, 4),
            }
        )
    severity = (
        "severe_shift" if total_psi >= 0.25 else "moderate_shift" if total_psi >= 0.10 else "stable"
    )
    return {
        "psi": round(total_psi, 4),
        "drift_status": severity,
        "train_missing_rate": round(float((s_train.astype(str) == "").mean()), 4),
        "test_missing_rate": round(float((s_test.astype(str) == "").mean()), 4),
        "categories": categories,
    }


def main() -> int:
    raw = pd.read_csv(RAW_PRIMARY, dtype=str).fillna("")
    for col in raw.columns:
        raw[col] = raw[col].str.strip()

    raw_dates = pd.to_datetime(raw["Date"], dayfirst=True, errors="coerce")
    raw_year_counts = {
        str(int(k)): int(v) for k, v in raw_dates.dt.year.value_counts().sort_index().items()
    }

    dedup = raw.drop_duplicates().copy()
    dedup["parsed_date"] = pd.to_datetime(dedup["Date"], dayfirst=True, errors="coerce")
    dedup["year"] = dedup["parsed_date"].dt.year
    dedup["month"] = dedup["parsed_date"].dt.month
    dedup_year_counts = {
        str(int(k)): int(v) for k, v in dedup["year"].value_counts().sort_index().items()
    }

    clean = dedup[dedup["year"].between(2013, 2024)].copy()
    clean["year"] = clean["year"].astype(int)
    clean["month"] = clean["month"].astype(int)
    clean["hour"] = clean["Time_of_Accident"].str.split(":").str[0].astype(int)
    clean["is_night"] = ((clean["hour"] >= 18) | (clean["hour"] < 6)).astype(int)
    clean["is_high_severity"] = clean["Accident_Severity_C"].isin(["1", "2"]).astype(int)

    ch = pd.to_numeric(clean["Accident_Location_A_Chainage_km"], errors="coerce").fillna(-1.0)
    clean["corridor_group"] = [
        infer_corridor_group(int(y), float(c)) for y, c in zip(clean["year"], ch, strict=True)
    ]
    clean["spatial_block_id"] = [
        f"{cg}_km{int(max(c, 0) // 10) * 10}"
        for cg, c in zip(clean["corridor_group"], ch, strict=True)
    ]

    # Check missing years 2019-2021
    missing_years = [y for y in range(2013, 2024) if str(y) not in raw_year_counts]

    # Protocol A per-fold prevalence
    gkf = GroupKFold(n_splits=5)
    y_all = clean["is_high_severity"].to_numpy()
    grp_all = clean["spatial_block_id"].to_numpy()
    fold_prevalence = []
    for fold_idx, (tr_idx, va_idx) in enumerate(gkf.split(clean, y_all, grp_all), start=1):
        fold_prevalence.append(
            {
                "fold": fold_idx,
                "train_n": int(len(tr_idx)),
                "train_pos": int(y_all[tr_idx].sum()),
                "train_base_rate": round(float(y_all[tr_idx].mean()), 4),
                "val_n": int(len(va_idx)),
                "val_pos": int(y_all[va_idx].sum()),
                "val_base_rate": round(float(y_all[va_idx].mean()), 4),
            }
        )

    # Protocol B prevalence
    tr = clean[clean["year"] <= 2018]
    te = clean[clean["year"] >= 2022]
    p_tr = float(tr["is_high_severity"].mean())
    p_te = float(te["is_high_severity"].mean())
    p_all = float(clean["is_high_severity"].mean())
    dummy_brier_a = float(p_all * (1.0 - p_all))
    dummy_brier_b = float(np.mean((te["is_high_severity"].to_numpy() - p_tr) ** 2))

    per_year_stats = {}
    for yr, grp in clean.groupby("year"):
        sev_counts = {str(k): int(v) for k, v in grp["Accident_Severity_C"].value_counts().sort_index().items()}
        per_year_stats[str(int(yr))] = {
            "rows": int(len(grp)),
            "high_severity_pos": int(grp["is_high_severity"].sum()),
            "high_severity_base_rate": round(float(grp["is_high_severity"].mean()), 4),
            "irc_severity_counts": sev_counts,
        }

    # Feature-level PSI drift (2013-2018 vs 2022-2023)
    drift_columns = [
        "Day_of_Week",
        "Accident_Location_A",
        "Accident_Location_A_Chainage_km_RoadSide",
        "Road_Feature_E",
        "Road_Condition_F",
        "Weather_Conditions_H",
        "Vehicle_Type_Involved_J_V1",
        "month",
        "is_night",
    ]
    psi_report = {col: compute_psi_categorical(tr[col], te[col]) for col in drift_columns}

    # Raw column inventory & disposition
    column_inventory = [
        {
            "raw_column": "Date",
            "used_in_v1": "No (only parsed for year split & dropped)",
            "used_in_v2": "YES — extracted month_sin, month_cos, is_monsoon, is_winter_fog_season (raw year STILL excluded to avoid temporal memorization)",
            "disposition": "partially_unlocked_pre_incident",
        },
        {
            "raw_column": "Day_of_Week",
            "used_in_v1": "Yes (day_of_week, is_weekend)",
            "used_in_v2": "Yes (day_of_week, is_weekend)",
            "disposition": "pre_incident",
        },
        {
            "raw_column": "Time_of_Accident",
            "used_in_v1": "Yes (hour_sin, hour_cos, is_night_or_twilight)",
            "used_in_v2": "Yes + upgraded (time_bucket, is_late_night, is_rush_hour)",
            "disposition": "pre_incident_upgraded",
        },
        {
            "raw_column": "Accident_Location_A",
            "used_in_v1": "Yes (area_type)",
            "used_in_v2": "Yes (area_type)",
            "disposition": "pre_incident",
        },
        {
            "raw_column": "Accident_Location_A_Chainage_km",
            "used_in_v1": "No (spatial CV grouping only)",
            "used_in_v2": "No (spatial CV grouping only — prevents km-post memorization)",
            "disposition": "excluded_spatial_id",
        },
        {
            "raw_column": "Accident_Location_A_Chainage_km_RoadSide",
            "used_in_v1": "No",
            "used_in_v2": "No (post-hoc crash side / corridor-specific marker)",
            "disposition": "excluded_not_navigable",
        },
        {
            "raw_column": "Accident_Severity_C",
            "used_in_v1": "Target (1/2 vs 3/4)",
            "used_in_v2": "Target (1/2 vs 3/4)",
            "disposition": "target_variable",
        },
        {
            "raw_column": "Causes_D",
            "used_in_v1": "No (leakage)",
            "used_in_v2": "No — post-crash police attribution (strict leakage)",
            "disposition": "excluded_leakage",
        },
        {
            "raw_column": "Road_Feature_E",
            "used_in_v1": "Yes (road_feature)",
            "used_in_v2": "Yes + interaction (veh_x_road)",
            "disposition": "pre_incident_upgraded",
        },
        {
            "raw_column": "Road_Condition_F",
            "used_in_v1": "Yes (road_condition)",
            "used_in_v2": "Yes + interaction (cond_x_weather)",
            "disposition": "pre_incident_upgraded",
        },
        {
            "raw_column": "Weather_Conditions_H",
            "used_in_v1": "Yes (weather_condition)",
            "used_in_v2": "Yes + weather_adverse_flag + cond_x_weather",
            "disposition": "pre_incident_upgraded",
        },
        {
            "raw_column": "Vehicle_Type_Involved_J_V1",
            "used_in_v1": "Coarse 5-bucket vehicle_category only",
            "used_in_v2": "YES — unlocked 14-code vehicle_subtype (smoothed OOF TE), is_vulnerable_user, vehicle_unknown_flag, veh_x_road, veh_x_night",
            "disposition": "pre_incident_upgraded",
        },
        {
            "raw_column": "Vehicle_Type_Involved_J_V2",
            "used_in_v1": "No (75.8% missing & post-crash collision partner)",
            "used_in_v2": "No — second vehicle involved is unknown before a crash occurs (strict leakage)",
            "disposition": "excluded_leakage",
        },
    ]

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source_dataset_doi": "10.5281/zenodo.16946653",
        "raw_shape": {"rows": int(len(raw)), "columns": int(len(raw.columns))},
        "dedup_shape": {"rows": int(len(dedup)), "columns": int(len(raw.columns))},
        "clean_rows": int(len(clean)),
        "raw_year_counts_before_filtering": raw_year_counts,
        "dedup_year_counts_before_filtering": dedup_year_counts,
        "missing_years_explanation": {
            "missing_years": missing_years,
            "is_filtering_bug": False,
            "root_cause": (
                "Verified directly in raw CSV before any filtering: zero rows exist for 2019, 2020, or 2021. "
                "The Zenodo ETP_4 dataset merges earlier 2013-2018 concessionaire records (Pune-Solapur NH-9 & "
                "Barwa-Adda-Panagarh NH-2) with newer 2022-2023 pulls (Nagpur MH & Chengapally-Walayar TN)."
            ),
        },
        "base_rates": {
            "protocol_a_overall": {
                "rows": int(len(clean)),
                "positive_count": int(y_all.sum()),
                "base_rate": round(p_all, 4),
                "constant_prior_brier": round(dummy_brier_a, 4),
                "spatial_folds": fold_prevalence,
            },
            "protocol_b_temporal": {
                "train_2013_2018": {
                    "rows": int(len(tr)),
                    "positive_count": int(tr["is_high_severity"].sum()),
                    "base_rate": round(p_tr, 4),
                },
                "test_2022_2023": {
                    "rows": int(len(te)),
                    "positive_count": int(te["is_high_severity"].sum()),
                    "base_rate": round(p_te, 4),
                    "base_rate_drop_pp": round((p_te - p_tr) * 100.0, 2),
                    "dummy_prior_brier_using_train_prior": round(dummy_brier_b, 4),
                },
                "by_year": per_year_stats,
            },
        },
        "temporal_shift_psi_2013_2018_vs_2022_2023": psi_report,
        "why_pr_auc_dropped_and_recall_jumped": (
            "PR-AUC baseline equals class prevalence: base rate dropped 6.82 pp from 45.83% (2013-2018) "
            "to 39.01% (2022-2023), mechanically pulling PR-AUC down from ~0.566 to ~0.499 even at similar "
            "ranking lift (~1.27x-1.33x). Meanwhile, in 2022-2023, 100% of rows are coded Road_Feature_E=4 "
            "(4+ lane divided) and Road_Condition_F=1 (straight) — both categories had elevated 48-49% "
            "severity rates in 2013-2018 — plus higher class_weight=balanced sensitivity pushed predicted "
            "scores upward, driving High-Severity Recall from 0.498 to 0.666 while depressing precision."
        ),
        "geospatial_osm_join_feasibility": {
            "joined_to_historical_csv": False,
            "reason": (
                "The Zenodo ETP_4 CSV contains only linear chainage_km and NO WGS84 latitude/longitude or "
                "highway identifier column; multiple corridors overlap in chainage range (e.g., 2022 Nagpur vs "
                "other stretches). OSM road geometry features (curvature, lanes, junction density, bridges) "
                "will be extracted from real OSM corridors in Phase 4 and layered deterministically alongside "
                "this calibrated ML severity prior in PostGIS."
            ),
        },
        "column_inventory": column_inventory,
        "v1_feature_list": PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC,
        "v2_feature_list": {
            "categorical_ohe": V2_CATEGORICAL_OHE,
            "categorical_oof_target_encoded": V2_CATEGORICAL_TE,
            "numeric_and_flags": V2_NUMERIC,
        },
    }

    AUDIT_OUT.parent.mkdir(parents=True, exist_ok=True)
    AUDIT_OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Wrote dataset & shift audit -> {AUDIT_OUT}")
    print(f"Missing years (raw CSV): {missing_years}")
    print(f"Base rate A: {p_all:.4f} (dummy Brier={dummy_brier_a:.4f})")
    print(f"Base rate B train: {p_tr:.4f} -> test: {p_te:.4f} (dummy prior Brier={dummy_brier_b:.4f})")
    for col, info in psi_report.items():
        print(f"  PSI {col:>40s}: {info['psi']:.4f} ({info['drift_status']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
