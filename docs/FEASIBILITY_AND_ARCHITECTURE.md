# SafeRoute AI — Technical Feasibility, Architecture & Cloudflare Deployment Plan

**Hackathon:** IIT Madras Road Safety Hackathon  
**Selected Theme:** Safer Speeds on Rural Roads and Highways  
**Document Date:** December 2026  

---

## 1. Verified Datasets & Honest Suitability Assessment

| Dataset | Source / DOI | License | Geographic Coverage & Precision | Records & Period | ML Suitability |
|---|---|---|---|---|---|
| **Selected Indian Highways Accident Dataset** (`ETP_4_New_Data_Accidents.csv`) | NHAI concessionaires via Zenodo (`10.5281/zenodo.16946653`) | CC-BY-4.0 | 4 NHAI corridors: Chengapally–Walayar (TN, NH-544), Pune–Solapur (MH, NH-9/65), Barwa-Adda–Panagarh (JH/WB, NH-2/19), Nagpur Region (MH). Linear chainage (`km` + side), no WGS84 GPS. | **8,116 raw rows → 4,053 exact unique rows** (2013–2023; anomalous `2003` row dropped). | **PRIMARY ML DATASET** — Conditional highway crash severity classification (IRC:53-2012 coded). |
| **Indian Highways Case Study Dataset** (`Accdataset_hk_PS_BAEL_Combined.csv`) | NHAI & IL&FS via Zenodo (`10.5281/zenodo.7773156`) | CC-BY-4.0 | Pune–Solapur & Barwa-Adda–Panagarh subset. Linear chainage. | 3,253 unique rows (2013–2019; 1 date typo `2103`). | **CODEBOOK VERIFICATION** — Empirically proves `1=Fatal`, `2=Grievous`, `3=Minor`, `4=Non-Injury` via casualty columns. Never merged blindly with primary dataset. |
| **Tamil Nadu District Police Summary** (`updated_dataset.csv`) | Open mirror / TN police records (`data.gov.in` / GitHub) | MIT / GODL-India | 43 Tamil Nadu police districts (centroids only). | 43 aggregate rows (2020–2021). | **NOT for segment-level ML.** Macro epidemiological context only. |
| **MoRTH iRAD / eDAR** | `parivahan.gov.in` / MoRTH (co-developed with IIT Madras) | Restricted | National GPS blackspots. | Live restricted DB. | Unavailable openly; PostGIS schema designed to be iRAD-compatible for future ingest. |

### Critical Data-Integrity Finding
`ETP_4_New_Data_Accidents.csv` contains ~2× accidental duplicate rows (8,116 raw rows → 4,053 exact unique rows). Training without deduplication would leak ~99% of test records into training. Deterministic deduplication is enforced prior to all CV splits.

---

## 2. Verified External HTTPS APIs

| Capability | Provider | Endpoint | Verification | Notes |
|---|---|---|---|---|
| Vector Map Tiles | OpenFreeMap (OSM) | `https://tiles.openfreemap.org/styles/liberty` | HTTP 200 | Free, zero API key, ODbL attribution |
| Routing (Primary) | OpenRouteService | `https://api.openrouteservice.org/v2/directions/{profile}/geojson` | HTTPS | Free tier (~2k req/day), supports `driving-car` and `driving-hgv`; proxied server-side |
| Routing (Dev Fallback) | OSRM | `https://router.project-osrm.org/route/v1/driving/...` | HTTP 200 | Public demo for dev fallback only; clearly flagged in API metadata |
| Geocoding | Photon (Komoot) | `https://photon.komoot.io/api/` | HTTP 200 | Free HTTPS, zero key, OSM-backed |
| Live Weather | Open-Meteo | `https://api.open-meteo.com/v1/forecast` | HTTP 200 | Free non-commercial, zero key, India coverage |
| Live Traffic Flow | TomTom Traffic API | `https://api.tomtom.com/traffic/services/4/flowSegmentData/...` | HTTPS | Freemium key proxied server-side; returns explicit `unavailable` when unconfigured |
| OSM Road Geometry | Geofabrik / batch Overpass | Offline preprocessing via GeoPandas/Shapely/OSMnx | Note: public Overpass timed out | Never queried live on user requests; pre-loaded into PostGIS |

---

## 3. ML Prediction Target & Scientific Boundaries

- **Target:** Conditional High-Severity Highway Crash Classification (`Fatal` or `Grievous Injury` = `1`, vs `Minor` or `Non-Injury` = `0`), calibrated to well-behaved probabilities with conservative `low` / `medium` / `high` risk thresholds (plus `unknown` for insufficient input data).
- **Pre-Incident Features Only:** `area_type`, `road_feature`, `road_condition`, `weather_condition`, `vehicle_category`, `hour_sin`, `hour_cos`, `is_night_or_twilight`, `day_of_week`, `is_weekend`.
- **Excluded (Leakage Prevention):** `Causes_D`, `Vehicle_Type_Involved_J_V2`, `Accident_Location_A_Chainage_km`, `Accident_Location_A_Chainage_km_RoadSide`, `Date`, and all casualty counts.
- **Validation Protocols:** Both 5-fold Spatial Chainage-Block `GroupKFold` AND strict Temporal Holdout (`<= 2018` train, `>= 2022` test).
- **Explainability:** `shap.TreeExplainer` aggregated back to human-readable input features.
- **Limitations:** Conditional severity ≠ future crash probability (no AADT exposure denominator). Predictions outside NHAI highway classes trigger a `domain_shift_warning`. Missing inputs return `unknown` / `insufficient_data`, never Low Risk.

---

## 4. Planned PostGIS Schema, FastAPI Contract & Cloudflare Pages Guarantees

- **Database:** PostgreSQL + PostGIS (SRID 4326, GiST indexes, Argon2id hashes) covering `users`, `admin_roles`, `vehicles`, `road_segments`, `ml_model_versions`, `risk_assessments`, `hazard_reports`, `verification_records`, `routes`, `route_segments`, `user_journeys`, `weather_observations`, `notification_history`, and `audit_logs`.
- **Backend:** FastAPI (`apps/backend`) hosted externally over HTTPS (Render or Railway) with `CORSMiddleware` allowing `allow_origin_regex=r"^https://.*\.pages\.dev$"`.
- **Web (`apps/web` on Cloudflare Pages):** Self-contained React + Vite + TypeScript SPA/PWA (`Root directory: apps/web`, `Build command: npm ci && npm run build`, `Output: dist`, `NODE_VERSION=20`). No `public/404.html`, no wildcard self-looping `_redirects`, all assets `< 20 MiB`, `import.meta.env.VITE_*` only, `vite-plugin-pwa` + `Dexie.js`.
- **Mobile (`apps/mobile`):** Expo + React Native + TypeScript + Expo Router, `@maplibre/maplibre-react-native` / native maps, `expo-location` + `expo-task-manager`, `expo-speech` cooldown voice alerts, `expo-sqlite` offline cache/queue.
