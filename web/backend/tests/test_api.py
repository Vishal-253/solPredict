"""Endpoint contract and real-data reconciliation tests."""
from __future__ import annotations

import math

import pytest


def test_health_ready_and_honest_flags(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["data"]["status"] == "ready"
    assert body["data"]["radar_available"] is False
    assert body["data"]["hardware_available"] is False
    assert all(body["data"]["capabilities"].values())
    assert body["meta"]["origin"] == "system"


def test_overview_matches_manifest_and_metrics(client):
    r = client.get("/api/overview")
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["coverage"]["windows"] == 1087
    assert math.isclose(data["coverage"]["hours_evaluated"], 271.75)
    by_policy = {row["policy"]: row for row in data["replay"]}
    assert set(by_policy.keys()) == {
        "fixed",
        "astronomical",
        "physics_persistence",
        "ml_current_max",
        "ml_current_net",
        "ml_forecast_net",
        "ml_forecast_robust",
    }
    assert math.isclose(by_policy["astronomical"]["net_wh"], 4533.492617639752, rel_tol=1e-6)
    assert math.isclose(by_policy["ml_forecast_net"]["net_wh"], 4568.519743013213, rel_tol=1e-6)
    assert math.isclose(by_policy["ml_forecast_robust"]["net_wh"], 4327.497123086297, rel_tol=1e-6)
    assert data["power_test"]["model"] == "random_forest"
    assert data["power_test"]["samples"] == 70000
    assert math.isclose(data["power_test"]["rmse"], 0.00042646392118755465, rel_tol=1e-6)


def test_datasets_no_root_leak_and_pagination(client):
    r = client.get("/api/datasets")
    assert r.status_code == 200
    raw_text = r.text
    assert "/home/roodie" not in raw_text
    ds_ids = {d["id"] for d in r.json()["data"]}
    assert ds_ids == {"folsom", "open_meteo", "kaggle_1", "kaggle_2", "orientation"}

    r404 = client.get("/api/datasets/nonexistent")
    assert r404.status_code == 404
    assert "error" in r404.json()

    # Orientation ordinal pagination
    p1 = client.get("/api/datasets/orientation/records?start=1&end=5&panel_id=PV-1&limit=2")
    assert p1.status_code == 200
    d1 = p1.json()["data"]
    assert d1["returned"] == 2
    assert d1["next_cursor"] is not None
    p2 = client.get(
        "/api/datasets/orientation/records",
        params={"start": 1, "end": 5, "panel_id": "PV-1", "limit": 2, "cursor": d1["next_cursor"]},
    )
    assert p2.status_code == 200
    assert p2.json()["data"]["rows"][0]["ordinal_hour"] == 3

    # Kaggle rejects timezone offsets
    bad_tz = client.get("/api/datasets/kaggle_1/records?start=2020-05-15T00:00:00Z")
    assert bad_tz.status_code == 422

    # Folsom rejects panel_id
    bad_filter = client.get("/api/datasets/folsom/records?panel_id=PV-1")
    assert bad_filter.status_code == 422


def test_models_metadata_only(client):
    r = client.get("/api/models")
    assert r.status_code == 200
    models = r.json()["data"]
    assert len(models) == 17
    for m in models:
        assert "parameters" not in m
        assert "coefficients" not in m
        assert m["available"] is True


def test_metrics_families_and_validation(client):
    for fam in ("measured", "forecast", "forecast_intervals", "power", "power_importance"):
        r = client.get("/api/metrics", params={"family": fam})
        assert r.status_code == 200
        assert len(r.json()["data"]["rows"]) > 0

    assert client.get("/api/metrics?family=invalid").status_code == 422
    assert client.get("/api/metrics?family=power&split=test_daylight").status_code == 422
    assert client.get("/api/metrics?family=power_importance&model=xgboost").status_code == 422


def test_weather_history_native_and_bucketed(client):
    r = client.get(
        "/api/weather/history",
        params={
            "dataset": "folsom",
            "start": "2016-09-14T18:00:00Z",
            "end": "2016-09-14T19:00:00Z",
            "bucket": "native",
        },
    )
    assert r.status_code == 200
    assert len(r.json()["data"]["series"]) == 3
    assert len(r.json()["data"]["series"][0]["points"]) == 60

    # Oversized native Folsom window -> 422
    big = client.get(
        "/api/weather/history",
        params={
            "dataset": "folsom",
            "start": "2016-09-14T00:00:00Z",
            "end": "2016-09-17T00:00:00Z",
            "bucket": "native",
        },
    )
    assert big.status_code == 422

    # Open-Meteo bucketed with precipitation sum & wind direction circular mean
    om = client.get(
        "/api/weather/history",
        params={
            "dataset": "open_meteo",
            "start": "2026-01-07T00:00:00Z",
            "end": "2026-01-10T00:00:00Z",
            "bucket": "1d",
            "fields": "ghi_wm2,precipitation_mm,wind_direction_deg",
        },
    )
    assert om.status_code == 200
    assert om.json()["meta"]["origin"] == "modeled_history"
    assert len(om.json()["data"]["series"][0]["points"]) == 3

    # Folsom rejects ambient_temp_c
    assert client.get("/api/weather/history?dataset=folsom&fields=ambient_temp_c").status_code == 422


def test_forecast_results_and_inference(client):
    r = client.get(
        "/api/forecast/results",
        params={
            "target": "ghi_wm2",
            "horizon_minutes": 5,
            "start": "2016-09-14T18:00:00Z",
            "end": "2016-09-14T18:30:00Z",
            "limit": 10,
        },
    )
    assert r.status_code == 200
    assert r.json()["data"]["returned"] == 10

    # Fetch 16 consecutive Folsom rows for inference
    hist_r = client.get(
        "/api/datasets/folsom/records",
        params={
            "start": "2016-09-14T18:00:00Z",
            "end": "2016-09-14T18:16:00Z",
            "limit": 20,
        },
    )
    hist = [
        {
            "timestamp_utc": row["timestamp_utc"],
            "ghi_wm2": row["ghi_wm2"],
            "dni_wm2": row["dni_wm2"],
            "dhi_wm2": row["dhi_wm2"],
        }
        for row in hist_r.json()["data"]["rows"]
    ]
    assert len(hist) == 16
    pred = client.post(
        "/api/predict/irradiance",
        json={
            "issued_at": hist[-1]["timestamp_utc"],
            "horizons_minutes": [5, 10, 15],
            "history": hist,
        },
    )
    assert pred.status_code == 200
    pts = pred.json()["data"]["points"]
    assert len(pts) == 3
    assert set(pts[0]["bounds"].keys()) == {"ghi_wm2", "dni_wm2", "dhi_wm2"}


def test_power_results_and_inference(client):
    rm = client.get("/api/power/results?model_id=orientation_angle_and_tilt&limit=10")
    assert rm.status_code == 200
    assert rm.json()["data"]["units"] == "native"
    assert rm.json()["data"]["time_basis"] == "ordinal_hour"

    rs = client.get("/api/power/results?model_id=power_open_meteo&angle_deg=0&limit=10")
    assert rs.status_code == 200
    assert rs.json()["data"]["units"] == "per_unit"

    # Measured inference
    pm = client.post(
        "/api/predict/power",
        json={
            "mode": "measured",
            "model_id": "orientation_angle_and_tilt",
            "features": {
                "radiation_wm2": 600.0,
                "ambient_temp_c": 22.0,
                "cos_aoi": 0.85,
                "surface_tilt_deg": 30.0,
            },
        },
    )
    assert pm.status_code == 200
    assert pm.json()["data"]["units"] == "native"
    assert pm.json()["data"]["value"] >= 0

    # Invalid cos_aoi rejected
    bad = client.post(
        "/api/predict/power",
        json={
            "mode": "measured",
            "model_id": "orientation_angle_and_tilt",
            "features": {
                "radiation_wm2": 600.0,
                "ambient_temp_c": 22.0,
                "cos_aoi": 1.5,
                "surface_tilt_deg": 30.0,
            },
        },
    )
    assert bad.status_code == 422

    # Surrogate inference
    ps = client.post(
        "/api/predict/power",
        json={
            "mode": "surrogate",
            "site_id": "folsom_sim",
            "timestamp_utc": "2016-09-14T19:00:00Z",
            "irradiance": {"ghi_wm2": 700.0, "dni_wm2": 750.0, "dhi_wm2": 100.0},
            "current_deg": 0.0,
        },
    )
    assert ps.status_code == 200
    assert len(ps.json()["data"]["points"]) == 25
    assert ps.json()["data"]["rated_power_w"] == 100.0

    # Open-Meteo surrogate requires explicit weather
    missing_w = client.post(
        "/api/predict/power",
        json={
            "mode": "surrogate",
            "site_id": "open_meteo_grid",
            "timestamp_utc": "2026-01-07T06:00:00Z",
            "irradiance": {"ghi_wm2": 400.0, "dni_wm2": 500.0, "dhi_wm2": 80.0},
        },
    )
    assert missing_w.status_code == 422


def test_simulation_endpoints_and_energy_reconciliation(client):
    comp = client.get("/api/simulation/comparison?motor_multiplier=1")
    assert comp.status_code == 200
    summary = comp.json()["data"]["summary"]
    for row in summary:
        assert math.isclose(row["net_wh"], row["gross_wh"] - row["motor_wh"], abs_tol=1e-6)

    # Daily sums match replay_metrics totals
    daily_r = client.get("/api/simulation/results?view=daily&limit=500")
    assert daily_r.status_code == 200
    totals: dict[str, float] = {}
    for row in daily_r.json()["data"]["page"]["rows"]:
        totals[row["policy"]] = totals.get(row["policy"], 0.0) + row["net_wh"]
    for row in summary:
        assert math.isclose(totals[row["policy"]], row["net_wh"], abs_tol=1e-4)

    # Astronomical ranking scores suppressed in decisions log
    dec_r = client.get("/api/simulation/results?view=decisions&policy=astronomical&limit=10")
    assert dec_r.status_code == 200
    for row in dec_r.json()["data"]["page"]["rows"]:
        assert row.get("stay_net_wh") is None
        assert row.get("selected_net_wh") is None

    # candidate_example rejects time/policy filters
    assert client.get("/api/simulation/results?view=candidate_example&policy=fixed").status_code == 422
    assert client.get("/api/simulation/results?view=paired_daily&policy=fixed").status_code == 422


def test_optimize_robust_and_uncalibrated_and_night_hold(client):
    # Daylight robust recommendation
    r = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T19:00:00Z",
            "current_deg": 0.0,
            "mode": "robust",
        },
    )
    assert r.status_code == 200
    body = r.json()["data"]
    assert body["provenance"]["radar_available"] is False
    assert body["provenance"]["radar_used"] is False
    assert body["provenance"]["uncertainty_calibrated"] is True
    assert len(body["candidates"]) == 25
    assert len(body["geometry"]["orientations"]) == 25

    # Nighttime safe hold: robust mode checks calibration domain [21.24, 1135.0] before low_light
    night = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T06:00:00Z",
            "current_deg": 0.0,
            "mode": "robust",
        },
    )
    assert night.status_code == 200
    assert night.json()["data"]["decision"]["move"] is False
    assert night.json()["data"]["decision"]["reason"] == "unavailable_uncertainty"

    # Nighttime in uncalibrated_demo mode explicitly triggers low_light
    night_demo = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T06:00:00Z",
            "current_deg": 0.0,
            "mode": "uncalibrated_demo",
        },
    )
    assert night_demo.status_code == 200
    assert night_demo.json()["data"]["decision"]["move"] is False
    assert night_demo.json()["data"]["decision"]["reason"] == "low_light"

    # Off-grid angle in robust mode -> safe hold with unavailable_uncertainty
    off_grid = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T19:00:00Z",
            "current_deg": 2.5,
            "mode": "robust",
        },
    )
    assert off_grid.status_code == 200
    assert off_grid.json()["data"]["decision"]["move"] is False
    assert off_grid.json()["data"]["decision"]["reason"] == "unavailable_uncertainty"
    assert off_grid.json()["data"]["provenance"]["uncertainty_calibrated"] is False

    # Uncalibrated demo mode explicitly labeled
    demo = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T19:00:00Z",
            "current_deg": 0.0,
            "mode": "uncalibrated_demo",
        },
    )
    assert demo.status_code == 200
    assert demo.json()["data"]["provenance"]["uncertainty_calibrated"] is False
