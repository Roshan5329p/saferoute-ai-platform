# SafeRoute AI

**Predict the Risk. Navigate Safer. Protect Every Journey.**

AI-Powered Multi-Vehicle Risk-Aware Navigation and Road Safety Intelligence Platform built for the **IIT Madras Road Safety Hackathon** (*Theme: Safer Speeds on Rural Roads and Highways*).

## Monorepo Architecture (Strictly Isolated)

There is intentionally **no root `package.json` workspace** so connecting this repository to **Cloudflare Pages** (`Root directory: apps/web`) builds `apps/web` cleanly in seconds without pulling in Python, PostGIS, or React Native dependencies.

```text
saferoute-ai/
├── apps/
│   ├── web/            # React + Vite + TypeScript SPA/PWA -> Cloudflare Pages
│   ├── mobile/         # React Native + Expo + Expo Router -> Android/iOS
│   └── backend/        # Python FastAPI + PostGIS + ML Inference -> Render/Railway
├── ml/                 # Reproducible data pipeline, EDA, calibration, SHAP, artifacts
├── docs/               # Feasibility report & CLOUDFLARE_DEPLOYMENT.md
└── README.md
```

## Phase Completion Status

- [x] **Phase 1** — Research, Feasibility & Architecture ([docs/FEASIBILITY_AND_ARCHITECTURE.md](docs/FEASIBILITY_AND_ARCHITECTURE.md))
- [x] **Phase 2 (v2.0.0 Upgraded)** — Deduplicated NHAI pipeline, PSI shift audit, domain features, isotonic calibration, safety-first threshold tuning, SHAP ([ml/MODEL_CARD.md](ml/MODEL_CARD.md))
- [x] **Phase 3** — Shared FastAPI backend, 14-table PostGIS/SQLite schema + Alembic migration, Argon2id JWT auth, RBAC, `*.pages.dev` CORS
- [x] **Phase 4** — 101 real OSM Tamil Nadu road segments (OMR, ECR, NH-32, NH-544 Chengapally–Walayar, sparse rural link), 5-layer risk engine, real HTTPS routing & peak-risk comparator
- [x] **Phase 5** — Desktop React + Vite + Tailwind + MapLibre GL JS + Recharts + `vite-plugin-pwa` + `Dexie.js` offline queue (passed Cloudflare Pages Pre-Push Gate)
- [x] **Phase 6** — RBAC Authority Dashboard (`/admin`: moderation queue, hotspots, coverage & ML monitor)
- [x] **Phase 7** — Expo Router React Native Android-first mobile app (`apps/mobile`) with SQLite offline cache, `expo-speech` cooldown voice alerts, and background GPS task setup
- [x] **Phase 8** — [docs/CLOUDFLARE_DEPLOYMENT.md](docs/CLOUDFLARE_DEPLOYMENT.md), end-to-end backend + SPA smoke verification

## Demo Accounts (Seeded Locally via `apps/backend/scripts/seed_db.py`)

| Role | Email | Password |
|---|---|---|
| Rider / Driver | `user@saferoute.ai` | `SafeRouteUser123!` |
| Road Safety Authority (Admin) | `admin@saferoute.ai` | `SafeRouteAdmin123!` |

## Local Quick Start

```powershell
# 1. Backend API (http://127.0.0.1:8000)
apps\backend\.venv\Scripts\python.exe apps\backend\scripts\seed_db.py
apps\backend\.venv\Scripts\uvicorn.exe app.main:app --app-dir apps\backend --port 8000

# 2. Web App (http://127.0.0.1:5173)
cd apps/web
npm.cmd run dev
```

## Verification Commands

```powershell
ml\.venv\Scripts\pytest.exe ml\tests -v
apps\backend\.venv\Scripts\pytest.exe apps\backend\tests -v
cd apps/web; npm.cmd run typecheck; npm.cmd run lint; npm.cmd run build
cd apps/mobile; npx.cmd tsc --noEmit
```

## Transparent Scientific & Runtime Limitations

- **ML Role:** `Calibrated Historical Severity Prior` (`ROC-AUC ≈ 0.616`, `BSS > 0` on both spatial CV & untouched 2022–2023 temporal holdout). Predicts *conditional Fatal/Grievous severity if a crash occurs* — NOT crash probability (no AADT exposure denominator).
- **Live Traffic:** Returns explicit `status: "unavailable"` when `TOMTOM_API_KEY` is unset (never fabricated).
- **Unknown Roads:** Sparse segments (`chennai_rural_link`) explicitly display `Unknown / Insufficient Data` (Grey), never Low Risk.
- **Physical Android Device:** `apps/mobile` is statically verified via `tsc --noEmit` on Windows; background GPS, foreground service notifications, and `expo-speech` require installing an EAS development APK on a physical Android device for live hardware testing.
