"""EDA, exact deduplication, IRC:53-2012 verification, and cleaning pipeline.

Outputs:
    - ml/data/processed/nhai_clean.csv
    - ml/artifacts/eda_report.json
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
RAW_PRIMARY = REPO_ROOT / "ml" / "data" / "raw" / "etp_4_indian_highways.csv"
RAW_CODEBOOK = REPO_ROOT / "ml" / "data" / "raw" / "nhai_ps_bael_combined.csv"
PROCESSED_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean.csv"
PROCESSED_V2_PATH = REPO_ROOT / "ml" / "data" / "processed" / "nhai_clean_v2.csv"
EDA_REPORT_PATH = REPO_ROOT / "ml" / "artifacts" / "eda_report.json"

sys.path.insert(0, str(REPO_ROOT / "ml" / "src"))
from saferoute_ml.mapping import (  # noqa: E402
    AREA_TYPE_RAW,
    FORBIDDEN_LEAKAGE_COLUMNS,
    PRE_INCIDENT_CATEGORICAL,
    PRE_INCIDENT_NUMERIC,
    ROAD_CONDITION_RAW,
    ROAD_FEATURE_RAW,
    SEVERITY_LABELS,
    V2_ALL_FEATURES,
    VEHICLE_RAW,
    VEHICLE_SUBTYPE_RAW,
    WEATHER_RAW,
    build_feature_row,
)


def verify_codebook_severity() -> dict:
    """Empirically verify Accident_Severity_C against explicit casualty counts."""
    df = pd.read_csv(RAW_CODEBOOK, dtype=str).fillna("")
    summary = {}
    for code in ["1", "2", "3", "4"]:
        sub = df[df["Accident_Severity_C"].str.strip() == code]

        def nonzero(col: str) -> int:
            return int(
                sub[col]
                .str.strip()
                .replace("", "0")
                .astype(float)
                .gt(0)
                .sum()
            )

        summary[code] = {
            "label": SEVERITY_LABELS[int(code)],
            "total_rows": int(len(sub)),
            "has_fatal_casualty": nonzero("Number_of_Casualties_Fatel"),
            "has_grievous_casualty": nonzero("Number_of_Casualties_GrievousInjury"),
            "has_minor_casualty": nonzero("Number_of_Casualties_MinorInjury"),
            "has_not_injured": nonzero("Number_of_Casualties_NotInjured"),
        }
    return summary


def infer_corridor_group(year: int, chainage_km: float) -> str:
    """Infer NHAI corridor ONLY for spatial block CV grouping (never a model feature)."""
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


def parse_hour(time_str: str) -> int | None:
    s = str(time_str).strip()
    if ":" not in s:
        return None
    parts = s.split(":")
    try:
        h = int(parts[0])
    except ValueError:
        return None
    if 0 <= h <= 23:
        return h
    return None


def main() -> int:
    codebook_check = verify_codebook_severity()

    raw_df = pd.read_csv(RAW_PRIMARY, dtype=str).fillna("")
    raw_rows = int(len(raw_df))

    # Strip whitespace across all columns
    for col in raw_df.columns:
        raw_df[col] = raw_df[col].str.strip()

    # Exact deduplication (critical data-integrity step!)
    dedup_df = raw_df.drop_duplicates().copy()
    unique_rows = int(len(dedup_df))
    duplicates_removed = raw_rows - unique_rows

    # Parse dates & drop anomalous years (e.g., typo 2003)
    parsed_dates = pd.to_datetime(dedup_df["Date"], dayfirst=True, errors="coerce")
    dedup_df["parsed_date"] = parsed_dates
    dedup_df["year"] = parsed_dates.dt.year
    anomalous_date_mask = dedup_df["year"].isna() | (dedup_df["year"] < 2013) | (dedup_df["year"] > 2024)
    anomalous_dates_dropped = int(anomalous_date_mask.sum())
    anomalous_date_examples = dedup_df.loc[anomalous_date_mask, "Date"].tolist()
    df = dedup_df.loc[~anomalous_date_mask].copy()
    df["year"] = df["year"].astype(int)

    # Parse hours & cyclic encodings
    df["hour"] = df["Time_of_Accident"].apply(parse_hour)
    bad_hours = int(df["hour"].isna().sum())
    df = df.loc[df["hour"].notna()].copy()
    df["hour"] = df["hour"].astype(int)
    df["hour_sin"] = np.sin(2.0 * math.pi * df["hour"] / 24.0)
    df["hour_cos"] = np.cos(2.0 * math.pi * df["hour"] / 24.0)
    df["is_night_or_twilight"] = ((df["hour"] >= 18) | (df["hour"] < 6)).astype(int)

    df["day_of_week"] = df["Day_of_Week"].astype(int)
    df["is_weekend"] = df["day_of_week"].isin([1, 7]).astype(int)

    # Spatial block ID (strictly for GroupKFold CV — NEVER a model feature)
    df["chainage_km"] = pd.to_numeric(df["Accident_Location_A_Chainage_km"], errors="coerce")
    bad_chainage = int(df["chainage_km"].isna().sum())
    df["chainage_km"] = df["chainage_km"].fillna(-1.0)
    df["corridor_group"] = [
        infer_corridor_group(int(y), float(ch))
        for y, ch in zip(df["year"], df["chainage_km"], strict=True)
    ]
    df["spatial_block_id"] = [
        f"{cg}_km{int(max(ch, 0) // 10) * 10}"
        for cg, ch in zip(df["corridor_group"], df["chainage_km"], strict=True)
    ]

    # Map canonical pre-incident features using verified PMC12686657 tbl0003 codebook
    df["area_type"] = df["Accident_Location_A"].map(AREA_TYPE_RAW).fillna("unknown")
    df["road_feature"] = df["Road_Feature_E"].map(ROAD_FEATURE_RAW).fillna("unknown")
    df["road_condition"] = df["Road_Condition_F"].map(ROAD_CONDITION_RAW).fillna("unknown")
    df["weather_condition"] = df["Weather_Conditions_H"].map(WEATHER_RAW).fillna("unknown")
    df["vehicle_category"] = df["Vehicle_Type_Involved_J_V1"].map(VEHICLE_RAW).fillna("unknown")
    df["vehicle_subtype"] = df["Vehicle_Type_Involved_J_V1"].map(VEHICLE_SUBTYPE_RAW).fillna("unknown")
    df["month"] = df["parsed_date"].dt.month.astype(int)

    # Targets
    df["severity_code"] = df["Accident_Severity_C"].astype(int)
    df["is_high_severity"] = df["severity_code"].isin([1, 2]).astype(int)
    df["severity_3class"] = df["severity_code"].map({1: 2, 2: 2, 3: 1, 4: 0}).astype(int)

    # Safety assertion: ensure zero forbidden leakage columns enter modeling feature lists
    feature_cols = PRE_INCIDENT_CATEGORICAL + PRE_INCIDENT_NUMERIC
    overlap = (set(feature_cols) | set(V2_ALL_FEATURES)) & FORBIDDEN_LEAKAGE_COLUMNS
    assert not overlap, f"LEAKAGE DETECTED in feature list: {overlap}"

    # Export clean processed CSV (v1 kept intact for before/after reproducibility)
    keep_cols = (
        ["year", "hour", "corridor_group", "spatial_block_id"]
        + feature_cols
        + ["severity_code", "is_high_severity", "severity_3class"]
    )
    out_df = df[keep_cols].reset_index(drop=True)
    PROCESSED_PATH.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(PROCESSED_PATH, index=False)

    # Export v2 processed CSV using the exact shared train-serve feature builder
    v2_rows = [
        build_feature_row(
            area_type=str(r.area_type),
            road_feature=str(r.road_feature),
            road_condition=str(r.road_condition),
            weather_condition=str(r.weather_condition),
            vehicle_category=str(r.vehicle_category),
            vehicle_subtype=str(r.vehicle_subtype),
            hour=int(r.hour),
            day_of_week=int(r.day_of_week),
            month=int(r.month),
        )
        for r in df.itertuples(index=False)
    ]
    v2_feat_df = pd.DataFrame(v2_rows, columns=V2_ALL_FEATURES)
    v2_out_df = pd.concat(
        [
            df[["year", "month", "hour", "corridor_group", "spatial_block_id"]].reset_index(drop=True),
            v2_feat_df.reset_index(drop=True),
            df[["severity_code", "is_high_severity", "severity_3class"]].reset_index(drop=True),
        ],
        axis=1,
    )
    v2_out_df.to_csv(PROCESSED_V2_PATH, index=False)

    # Build EDA summary report
    sev_dist = {
        SEVERITY_LABELS[int(k)]: int(v)
        for k, v in out_df["severity_code"].value_counts().sort_index().items()
    }
    high_sev_by_feature = {}
    for col in PRE_INCIDENT_CATEGORICAL + ["is_night_or_twilight", "is_weekend"]:
        grp = out_df.groupby(col)["is_high_severity"].agg(["count", "mean"])
        high_sev_by_feature[col] = {
            str(idx): {
                "count": int(row["count"]),
                "high_severity_rate": round(float(row["mean"]), 4),
            }
            for idx, row in grp.sort_values("count", ascending=False).iterrows()
        }

    year_counts = {str(k): int(v) for k, v in out_df["year"].value_counts().sort_index().items()}
    corridor_counts = {
        str(k): int(v) for k, v in out_df["corridor_group"].value_counts().items()
    }

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "primary_dataset_doi": "10.5281/zenodo.16946653",
        "codebook_reference": "PMCID: PMC12686657 Table tbl0003 + Zenodo 7773156 casualty check",
        "row_audit": {
            "raw_rows": raw_rows,
            "unique_rows_after_dedup": unique_rows,
            "exact_duplicates_removed": duplicates_removed,
            "anomalous_dates_dropped": anomalous_dates_dropped,
            "anomalous_date_examples": anomalous_date_examples,
            "invalid_hours_dropped": bad_hours,
            "missing_chainage_count": bad_chainage,
            "final_clean_rows": int(len(out_df)),
            "unique_spatial_blocks_10km": int(out_df["spatial_block_id"].nunique()),
        },
        "target_distribution": {
            "by_irc_severity": sev_dist,
            "binary_high_severity_count": int(out_df["is_high_severity"].sum()),
            "binary_high_severity_rate": round(float(out_df["is_high_severity"].mean()), 4),
        },
        "year_distribution": year_counts,
        "corridor_distribution": corridor_counts,
        "codebook_severity_verification_7773156": codebook_check,
        "high_severity_rates_by_feature": high_sev_by_feature,
        "modeling_features_pre_incident_only": feature_cols,
        "excluded_leakage_columns": sorted(
            [
                "Causes_D",
                "Vehicle_Type_Involved_J_V2",
                "Accident_Location_A_Chainage_km",
                "Accident_Location_A_Chainage_km_RoadSide",
                "Date",
            ]
        ),
    }

    EDA_REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    EDA_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(
        f"EDA complete: {raw_rows} raw -> {unique_rows} unique "
        f"({duplicates_removed} exact duplicates removed) -> {len(out_df)} final clean rows"
    )
    print(f"High-severity rate (Fatal + Grievous): {out_df['is_high_severity'].mean():.4f}")
    print(f"Spatial blocks (10 km): {out_df['spatial_block_id'].nunique()}")
    print(f"Saved -> {PROCESSED_PATH}")
    print(f"Saved -> {PROCESSED_V2_PATH} ({len(v2_out_df)} rows, {len(V2_ALL_FEATURES)} v2 features)")
    print(f"Saved -> {EDA_REPORT_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
