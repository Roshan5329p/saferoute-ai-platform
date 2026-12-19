# SafeRoute AI — Cloudflare Pages & External Backend Deployment Guide

This guide documents the exact production deployment steps so pushing to GitHub builds **`apps/web`** cleanly on **Cloudflare Pages** on the very first deploy and every subsequent push.

## Live Production Endpoints

| Component | Platform | URL / Identifier |
|---|---|---|
| **Web SPA/PWA** | Cloudflare Pages (`saferoute-ai-platform`) | https://saferoute-ai-platform.pages.dev |
| **Backend API** | Railway (`saferoute-ai-platform-api`) | https://saferoute-ai-platform-api-production.up.railway.app |
| **Database** | Supabase PostgreSQL + PostGIS (`ap-south-1`) | Project ref `mewvgbnbyhxstpmwpfeb` (RLS enabled; least-privilege `saferoute_app` role) |

---

## 1. Cloudflare Pages Settings (`apps/web`)

Connect your GitHub repository in **Cloudflare Dashboard → Workers & Pages → Create → Pages → Connect to Git**, and configure:

| Setting | Exact Value |
|---|---|
| **Framework preset** | `React (Vite)` |
| **Root directory** | `apps/web` |
| **Build command** | `npm ci && npm run build` |
| **Build output directory** | `dist` |

### Environment Variables (Cloudflare Pages → Settings → Environment variables)

| Variable | Example / Value | Notes |
|---|---|---|
| `NODE_VERSION` | `20` | Also pinned in `apps/web/.nvmrc` |
| `VITE_API_BASE_URL` | `https://saferoute-api.onrender.com` | **HTTPS only**, no trailing slash. Must point to your deployed FastAPI backend. |
| `VITE_MAP_STYLE_URL` | `https://tiles.openfreemap.org/styles/liberty` | Optional override; defaults to free zero-key OpenFreeMap HTTPS tiles. |

> **Security Rule:** NEVER place database URLs, JWT secrets, `ORS_API_KEY`, or `TOMTOM_API_KEY` in `VITE_*` variables — Vite bundles them into public client JS. Keep all private keys strictly on `apps/backend`.

### Built-In SPA Routing Guarantees
- **NO `apps/web/public/404.html`:** Cloudflare Pages automatically runs in SPA mode and serves `index.html` (`HTTP 200`) for deep routes (`/dashboard`, `/routes`, `/segments/SEG_104`, `/admin`) on hard refresh.
- **NO wildcard `/* /index.html 200` `_redirects` rule:** Avoids Cloudflare's self-referencing redirect-loop error.
- **Security & Cache Headers (`apps/web/public/_headers`):** `no-cache` on `/index.html`, `/sw.js`, `/registerSW.js`, `/manifest.webmanifest`; `immutable` 1-year cache on `/assets/*`; strict `X-Content-Type-Options`, `Referrer-Policy`, and `Permissions-Policy`.
- **25 MiB File Limit:** Zero datasets or ML models in `apps/web/public/`. Largest chunk in `dist/` is `maplibre-gl` (`~1.03 MiB`).

---

## 2. External FastAPI + PostGIS Deployment (`apps/backend`)

Cloudflare Pages hosts static web assets and JS/TS Workers — not Python/PostGIS. Host the shared backend externally over HTTPS:

### Database: Supabase PostgreSQL + PostGIS (Provisioned)
A dedicated Supabase project is already provisioned, migrated, and seeded with all 14 normalized tables, PostGIS `geometry(LINESTRING, 4326)` / `geometry(POINT, 4326)` columns, GiST spatial indexes, RLS enabled (no public `anon` table access — FastAPI connects via privileged Postgres role), and 101 OSM Tamil Nadu road segments:

| Field | Value |
|---|---|
| **Project name** | `saferoute-ai` |
| **Project ref / ID** | `mewvgbnbyhxstpmwpfeb` |
| **Region** | `ap-south-1` (Mumbai) |
| **Project URL** | `https://mewvgbnbyhxstpmwpfeb.supabase.co` |
| **Migration** | `initial_saferoute_postgis_schema` (PostGIS enabled in `public`) |

To connect `apps/backend` (locally or on Render/Railway):
1. Use your **Session pooler** URI for `saferoute-ai` (IPv4-compatible, recommended for Render/Railway/local dev) with your URL-encoded database password (never commit it!):
   ```text
   DATABASE_URL=postgresql+psycopg://postgres.mewvgbnbyhxstpmwpfeb:<YOUR-URL-ENCODED-DB-PASSWORD>@aws-1-ap-south-1.pooler.supabase.com:5432/postgres?sslmode=require
   ```
   *(Backend `Settings` automatically normalizes `postgres://` / `postgresql://` to `postgresql+psycopg://` and appends `sslmode=require` for Supabase hosts; `alembic/env.py` safely escapes `%` in URL-encoded passwords.)*
2. To re-run migrations or seeds on a fresh database from `apps/backend`:
   ```bash
   alembic upgrade head
   python scripts/seed_db.py
   ```

### API: Render or Railway
- **Root directory:** repo root (so `ml/` is accessible) OR Dockerfile packaging `apps/backend` + `ml/artifacts` + `ml/src`.
- **Start command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Required env vars:** (see `apps/backend/.env.example`)
  - `DATABASE_URL` (`postgresql+psycopg://...?sslmode=require`)
  - `JWT_SECRET_KEY` (32+ random chars)
  - `PROD_WEB_ORIGIN` (`https://<your-project>.pages.dev`)
  - `ORS_API_KEY` (optional — enables OpenRouteService primary routing)
  - `TOMTOM_API_KEY` (optional — enables live TomTom traffic flow; returns explicit `unavailable` when unset)
- **CORS:** Already allows `PROD_WEB_ORIGIN`, local Vite dev ports, AND all Cloudflare Pages preview URLs via `allow_origin_regex=r"^https://.*\.pages\.dev$"`.

---

## 3. Mandatory Pre-Push Verification Gate (`apps/web`)

Run inside `apps/web/` before pushing:

```bash
npm run typecheck
npm run lint
npm run build
npm run preview
```

Verify:
1. `tsc --noEmit` exits with `0` errors.
2. `eslint .` exits with `0` errors.
3. `dist/sw.js` and `dist/manifest.webmanifest` are generated cleanly.
4. No `404.html` exists in `public/` or `dist/`.
5. Every file in `dist/` is strictly `< 20 MiB`.
6. Hard refreshes on `/dashboard`, `/routes`, and `/admin` return HTTP `200`.

---

## 4. Android Mobile Build (`apps/mobile`)

Real Android device testing for background GPS (`expo-location` + `expo-task-manager`), notifications, and `expo-speech` requires an Expo Development Build (APK) rather than Expo Go alone:

```bash
cd apps/mobile
npm install
npx eas build --platform android --profile development
```
Set `EXPO_PUBLIC_API_BASE_URL` to your deployed HTTPS FastAPI backend URL before building.
