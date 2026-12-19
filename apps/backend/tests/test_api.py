"""Comprehensive pytest suite for SafeRoute AI FastAPI backend."""

from __future__ import annotations

import uuid

from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, email: str, password: str) -> str:
    r = client.post("/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["access_token"]


def test_health_and_cloudflare_cors() -> None:
    with TestClient(app) as client:
        origin = "https://pr-42.saferoute-ai.pages.dev"
        r = client.get("/health", headers={"Origin": origin})
        assert r.status_code == 200
        assert r.headers.get("access-control-allow-origin") == origin
        data = r.json()
        assert data["status"] == "ok"
        assert data["ml_model_loaded"] is True
        assert data["ml_model_version"] == "saferoute-severity-v2.0.0"
        assert data["road_segments_loaded"] >= 90


def test_auth_rbac_and_admin_guard() -> None:
    with TestClient(app) as client:
        # Unauthenticated admin call rejected
        assert client.get("/admin/reports").status_code == 401

        # Regular demo user rejected from admin endpoints
        user_tok = _login(client, "user@saferoute.ai", "SafeRouteUser123!")
        r_forbid = client.get("/admin/reports", headers={"Authorization": f"Bearer {user_tok}"})
        assert r_forbid.status_code == 403

        # Admin user allowed
        admin_tok = _login(client, "admin@saferoute.ai", "SafeRouteAdmin123!")
        r_ok = client.get("/admin/reports", headers={"Authorization": f"Bearer {admin_tok}"})
        assert r_ok.status_code == 200
        assert "counts_by_status" in r_ok.json()


def test_segments_geojson_unknown_gate_and_profile() -> None:
    with TestClient(app) as client:
        r = client.get("/segments?vehicle=two_wheeler&include_live_weather=false")
        assert r.status_code == 200
        fc = r.json()
        assert fc["type"] == "FeatureCollection"
        assert fc["count"] >= 90

        # Check sparse rural link surfaces as unknown/insufficient data (never low risk)
        sparse = [f for f in fc["features"] if f["properties"]["corridor_tag"] == "chennai_rural_link"]
        assert len(sparse) > 0
        assert any(f["properties"]["risk_category"] == "unknown" for f in sparse)

        seg_id = fc["features"][0]["id"]
        prof = client.get(f"/segments/{seg_id}?vehicle=heavy_vehicle")
        assert prof.status_code == 200
        p = prof.json()
        assert "ml_prediction" in p
        assert p["ml_prediction"]["prediction_role"] == "calibrated_historical_severity_prior"
        assert "rule_adjustments" in p
        assert "verified_hazards" in p
        assert "unverified_reports" in p
        assert p["speed_advisory"]["is_statutory_limit"] is False


def test_ml_inference_and_honest_traffic_unavailable() -> None:
    with TestClient(app) as client:
        r_ml = client.post(
            "/ml/predict-severity",
            json={
                "area_type": "rural_highway",
                "road_feature": "four_plus_divided",
                "road_condition": "sharp_curve",
                "weather_condition": "rain_light",
                "vehicle_category": "two_wheeler",
                "hour": 21,
                "day_of_week": 6,
                "month": 7,
                "highway_class": "trunk",
            },
        )
        assert r_ml.status_code == 200
        pred = r_ml.json()
        assert 0.0 <= pred["ml_severity_probability"] <= 1.0
        assert len(pred["shap_explanations"]) > 0

        r_info = client.get("/ml/model-info")
        assert r_info.status_code == 200
        assert r_info.json()["model_version"] == "saferoute-severity-v2.0.0"

        # Without TOMTOM_API_KEY, traffic must honestly report unavailable
        r_traf = client.get("/context/traffic?lat=12.99&lon=80.23")
        assert r_traf.status_code == 200
        assert r_traf.json()["status"] == "unavailable"


def test_offline_idempotent_report_duplicate_and_admin_review() -> None:
    with TestClient(app) as client:
        user_tok = _login(client, "user@saferoute.ai", "SafeRouteUser123!")
        admin_tok = _login(client, "admin@saferoute.ai", "SafeRouteAdmin123!")

        client_uuid = f"test-sync-{uuid.uuid4()}"
        payload = {
            "category": "oil_spill",
            "lat": 12.9501,
            "lon": 80.2401,
            "severity_hint": "high",
            "description": "Test oil spill near curve (safe stop test).",
            "client_report_uuid": client_uuid,
        }
        r1 = client.post("/reports", json=payload, headers={"Authorization": f"Bearer {user_tok}"})
        assert r1.status_code == 201
        d1 = r1.json()
        assert d1["status"] == "pending"
        assert d1["is_verified"] is False
        assert d1["idempotent_replay"] is False

        # Replaying same client_report_uuid is idempotent
        r2 = client.post("/reports", json=payload, headers={"Authorization": f"Bearer {user_tok}"})
        assert r2.status_code == 201
        assert r2.json()["idempotent_replay"] is True
        assert r2.json()["id"] == d1["id"]

        # Nearby same-category report triggers duplicate warning
        r_dup = client.post(
            "/reports",
            json={**payload, "lat": 12.9502, "client_report_uuid": f"test-dup-{uuid.uuid4()}"},
            headers={"Authorization": f"Bearer {user_tok}"},
        )
        assert r_dup.status_code == 201
        assert r_dup.json()["duplicate_warning"] is True

        # Admin verifies the report
        r_rev = client.post(
            f"/admin/reports/{d1['id']}/review",
            json={"action": "verify", "notes": "Confirmed via pytest."},
            headers={"Authorization": f"Bearer {admin_tok}"},
        )
        assert r_rev.status_code == 200
        assert r_rev.json()["new_status"] == "verified"

        # Analytics endpoints respond cleanly
        assert client.get("/admin/analytics/hotspots", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200
        assert client.get("/admin/analytics/coverage-and-ml", headers={"Authorization": f"Bearer {admin_tok}"}).status_code == 200


def test_navigation_journey_and_route_planning() -> None:
    with TestClient(app) as client:
        user_tok = _login(client, "user@saferoute.ai", "SafeRouteUser123!")
        r_j = client.post(
            "/navigation/journeys/start",
            json={"vehicle_category": "two_wheeler"},
            headers={"Authorization": f"Bearer {user_tok}"},
        )
        assert r_j.status_code == 200
        jid = r_j.json()["journey_id"]

        r_tel = client.post(
            f"/navigation/journeys/{jid}/telemetry",
            json={"lat": 12.9822, "lon": 80.2610, "speed_kph": 42.0},
            headers={"Authorization": f"Bearer {user_tok}"},
        )
        assert r_tel.status_code == 200
        assert "alerts" in r_tel.json()

        r_done = client.post(
            f"/navigation/journeys/{jid}/complete",
            json={"distance_traveled_m": 4200.0, "avg_speed_kph": 38.0},
            headers={"Authorization": f"Bearer {user_tok}"},
        )
        assert r_done.status_code == 200
        assert r_done.json()["distance_km"] == 4.2

        # Live route planning via real HTTPS routing
        r_plan = client.post(
            "/routes/plan",
            json={
                "origin_lat": 12.9915,
                "origin_lon": 80.2337,
                "dest_lat": 12.7871,
                "dest_lon": 80.2275,
                "origin_label": "IIT Madras",
                "dest_label": "Kelambakkam",
                "vehicle_category": "two_wheeler",
            },
        )
        assert r_plan.status_code == 200
        plan = r_plan.json()
        assert len(plan["routes"]) >= 1
        assert plan["routes"][0]["distance_km"] > 10
        assert "peak_segment_risk" in plan["routes"][0]
        assert "100% safe" in plan["safety_wording_note"].lower()
