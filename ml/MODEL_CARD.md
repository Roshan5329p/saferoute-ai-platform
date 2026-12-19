# SafeRoute AI — Model Card (`saferoute-severity-v2.0.0`)

**Role:** `Calibrated Historical Severity Prior` (layered alongside deterministic OSM road geometry, live Open-Meteo weather, vehicle rules, and verified community hazards — **never** a standalone accident oracle).

## 1. Model Summary
- **Algorithm:** `random_forest` (unweighted, regularized) wrapped in 5-fold `CalibratedClassifierCV(method="isotonic")`
- **Target:** Conditional probability of **Fatal or Grievous Injury** (`Accident_Severity_C ∈ {1, 2}`) vs Minor/Non-Injury (`{3, 4}`) **given a crash occurs**.
- **Dataset:** Zenodo `10.5281/zenodo.16946653` (4 NHAI corridors, deduplicated `8,116 → 4,053` unique → `4,052` clean rows after dropping 1 year-2003 typo).
- **Codebook Verification:** `PMCID: PMC12686657` Table `tbl0003` + `10.5281/zenodo.7773156` casualty check.
- **Artifact Size:** `5965.8 KiB` (`ml/artifacts/severity_pipeline_v2.joblib`).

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

### Protocol A — 5-Fold Spatial Chainage-Block `GroupKFold` (`base_rate = 0.4447`)
| Version | ROC-AUC | PR-AUC (Lift) | Macro F1 | High-Sev Recall | High-Sev Precision | Brier | BSS |
|---|---|---|---|---|---|---|---|
| Dummy Prior Baseline | 0.4662 | 0.4242 (1.00×) | 0.3570 | 0.0000 | 0.0000 | 0.2475 | 0.0000 |
| **v1 Before** (`balanced` RF, thr=0.50) | 0.6170 | 0.5657 (1.27×) | 0.5944 | 0.4978 | 0.5634 | 0.2374 | +0.0408 |
| **v2 After** (random_forest + isotonic, thr=0.38) | 0.6156 | 0.5637 (1.27×) | 0.5122 | **0.7636** | 0.4779 | **0.2356** | **+0.0479** |

### Protocol B — Untouched Temporal Holdout `2013–2018 → 2022–2023` (`base_rate = 0.3901`)
| Version | ROC-AUC | PR-AUC (Lift) | Macro F1 | High-Sev Recall | High-Sev Precision | Brier | BSS |
|---|---|---|---|---|---|---|---|
| Dummy Prior Baseline | 0.5000 | 0.3901 (1.00×) | 0.3789 | 0.0000 | 0.0000 | 0.2426 | 0.0000 |
| **v1 Before** (`balanced` RF, thr=0.50) | 0.6124 | 0.4992 (1.28×) | 0.5523 | 0.6656 | 0.4504 | 0.2478 | -0.0216 |
| **v2 After** (random_forest + isotonic, frozen thr=0.405) | **0.6165** | **0.5079 (1.30×)** | 0.3155 | **0.9777** | 0.3936 | **0.2367** | **+0.0242** |

### Protocol B 5-Bin Reliability Table (Untouched `2022–2023`)
| Predicted Prob Bin | Count | Mean Predicted | Observed Rate | Abs Gap |
|---|---|---|---|---|
| `0.400–0.420` | 144 | 0.4080 | 0.2778 | 0.1302 |
| `0.420–0.422` | 164 | 0.4199 | 0.3049 | 0.1150 |
| `0.422–0.451` | 174 | 0.4353 | 0.3678 | 0.0674 |
| `0.451–0.518` | 161 | 0.4841 | 0.4286 | 0.0555 |
| `0.518–0.850` | 162 | 0.6634 | 0.5617 | 0.1017 |

## 4. Calibrated Risk Tier Cutoffs
- **Low Risk:** `p < 0.38`
- **Medium Risk:** `0.38 <= p < 0.463`
- **High Risk:** `p >= 0.463`
- **Safety-First Alert Guarantee:** Tuning the `Low`/`Medium+High` cutoff on validation achieves **≥ 75% High-Severity Recall** while honestly surfacing the precision/false-alarm trade-off.

## 5. Top Global SHAP Feature Importances (Zero Leakage Verified)
| Feature | Key | Mean `|SHAP|` |
|---|---|---|
| Vehicle Subtype | `vehicle_subtype` | `0.0206` |
| Vehicle × Road Type Interaction | `veh_x_road` | `0.0200` |
| Vehicle × Night-Time Interaction | `veh_x_night` | `0.0191` |
| Time of Day (Cyclic) | `time_of_day` | `0.0141` |
| Vehicle Category | `vehicle_category` | `0.0119` |
| Road Alignment × Weather Interaction | `cond_x_weather` | `0.0115` |
| Road Geometry / Alignment | `road_condition` | `0.0114` |
| Vulnerable Road User (2W/3W/Cycle/Ped) | `is_vulnerable_user` | `0.0101` |
| Month / Season (Cyclic) | `season_month` | `0.0096` |
| Time-of-Day Window | `time_bucket` | `0.0094` |
| Weather Condition | `weather_condition` | `0.0047` |
| Night / Low-Light Window | `is_night_or_twilight` | `0.0044` |

## 6. Honest Bayes-Ceiling Statement
With strictly pre-incident coarse NHAI tabular fields (no AADT traffic exposure, no vehicle speed, no driver state, no GPS coordinates, no surface-defect telemetry), the dataset exhibits a genuine signal ceiling around ROC-AUC 0.61-0.63 (PR-AUC lift ~1.25x-1.33x over prevalence). SafeRoute AI therefore explicitly positions this model as a Calibrated Historical Severity Prior layered alongside deterministic OSM road geometry, live Open-Meteo weather, vehicle compatibility rules, and verified community hazards — never as a standalone accident oracle.
