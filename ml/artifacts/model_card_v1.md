# Model Card — saferoute-severity-v1.0.0

## Overview
- **Algorithm:** `random_forest` (with out-of-fold Platt probability calibration)
- **Prediction Target:** Conditional probability of **Fatal or Grievous Injury** (`Accident_Severity_C ∈ {1, 2}`) vs Minor/Non-Injury (`{3, 4}`) **given a crash occurs**.
- **Training Data:** Zenodo `10.5281/zenodo.16946653` (NHAI corridors: Pune–Solapur NH-9, Barwa-Adda–Panagarh NH-2, Chengapally–Walayar TN, Nagpur MH). **8,116 raw → 4,053 exact unique → 4052 final clean rows** (1 year-2003 typo dropped).
- **Codebook Verification:** `PMCID: PMC12686657` Table `tbl0003` + `10.5281/zenodo.7773156` casualty columns.
- **Artifact Size:** `1578.7 KiB`

## Honest Out-of-Sample Validation

### Protocol A — 5-Fold Spatial Chainage-Block `GroupKFold` (85 blocks)
| Model | ROC-AUC | PR-AUC | Macro F1 | High-Sev Recall | Brier |
|---|---|---|---|---|---|
| `logistic_regression` | 0.6134 | 0.5586 | 0.5871 | 0.5350 | 0.2401 |
| `decision_tree` | 0.6003 | 0.5520 | 0.5743 | 0.4817 | 0.2427 |
| `random_forest` | 0.6170 | 0.5657 | 0.5944 | 0.4978 | 0.2374 |
| `xgboost` | 0.6079 | 0.5524 | 0.5795 | 0.5305 | 0.2415 |

### Protocol B — Strict Temporal Holdout (Train [2013, 2014, 2015, 2016, 2017, 2018] n=3247 → Test [2022, 2023] n=805)
| Model | ROC-AUC | PR-AUC | Macro F1 | High-Sev Recall | Brier |
|---|---|---|---|---|---|
| `logistic_regression` | 0.5951 | 0.4772 | 0.5487 | 0.6688 | 0.2538 |
| `decision_tree` | 0.6056 | 0.4833 | 0.5660 | 0.6242 | 0.2498 |
| `random_forest` | 0.6124 | 0.4992 | 0.5523 | 0.6656 | 0.2478 |
| `xgboost` | 0.6103 | 0.4949 | 0.5609 | 0.6720 | 0.2492 |

### Calibrated Risk Thresholds (Out-of-Fold)
- **Low Risk:** `< 0.379`
- **Medium Risk:** `0.379 – 0.495`
- **High Risk:** `≥ 0.495`
- **Brier Score:** `0.2374` (raw) → `0.2349` (Platt calibrated)
- **High-Severity Recall (Medium + High alert tier):** `0.7486`

## Global SHAP Importance (Aggregated by Input Feature)
| Feature | Key | Mean `|SHAP|` |
|---|---|---|
| Vehicle Category | `vehicle_category` | `0.0599` |
| Time of Day (Cyclic) | `time_of_day` | `0.0252` |
| Road Geometry / Alignment | `road_condition` | `0.0216` |
| Weather Condition | `weather_condition` | `0.0100` |
| Night / Low-Light Window | `is_night_or_twilight` | `0.0095` |
| Day of Week | `day_of_week` | `0.0070` |
| Area Type (Urban vs Rural Highway) | `area_type` | `0.0061` |
| Road Cross-Section / Lane Configuration | `road_feature` | `0.0034` |
| Weekend Travel | `is_weekend` | `0.0014` |

## Scientific Limitations
- Conditional severity ≠ future crash probability (no traffic-volume/AADT exposure data).
- Excluding post-crash leakage (`Causes_D`, `Vehicle_Type_Involved_J_V2`, casualty counts, chainage markers) yields realistic, honest moderate ROC-AUC instead of inflated ~0.95+ leaked scores.
- Segments outside NHAI highway classes (`motorway`/`trunk`/`primary`) emit `domain_shift_warning=true`.
- Missing ≥ 2 of (`road_feature`, `road_condition`, `weather_condition`) emits `risk_category="unknown"` and `insufficient_data=true` (never Low Risk).
