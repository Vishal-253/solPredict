"""Security, edge-case validation, and degraded-artifact startup tests."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.settings import Settings


def test_degraded_startup_with_empty_dirs(tmp_path: Path):
    cfg_path = tmp_path / "default.json"
    cfg_path.write_text(json.dumps({"artifacts": "artifacts", "reports": "reports"}))
    empty_settings = Settings(
        project_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        reports_dir=tmp_path / "reports",
        config_path=cfg_path,
        cache_dir=tmp_path / "cache",
        allowed_origins=("http://localhost:5173",),
    )
    app = create_app(empty_settings)
    with TestClient(app) as tc:
        r = tc.get("/api/health")
        assert r.status_code == 200
        assert r.json()["data"]["status"] == "degraded"
        assert r.json()["data"]["capabilities"]["reports"] is False
        assert r.json()["data"]["capabilities"]["datasets"] is False
        assert r.json()["data"]["capabilities"]["irradiance_inference"] is False

        # Missing report artifact -> 503 with structured error
        rm = tc.get("/api/metrics?family=forecast")
        assert rm.status_code == 503
        assert rm.json()["error"]["code"] == "missing_artifact"


def test_corrupt_artifact_returns_503(tmp_path: Path):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "forecast_metrics.csv").write_text("not,a,valid\ncsv")
    (reports / "replay_manifest.json").write_text("{corrupt json")
    cfg_path = tmp_path / "default.json"
    cfg_path.write_text(json.dumps({"artifacts": "artifacts", "reports": "reports"}))
    s = Settings(
        project_root=tmp_path,
        artifacts_dir=tmp_path / "artifacts",
        reports_dir=reports,
        config_path=cfg_path,
        cache_dir=tmp_path / "cache",
        allowed_origins=("http://localhost:5173",),
    )
    with TestClient(create_app(s)) as tc:
        r = tc.get("/api/simulation/comparison")
        assert r.status_code == 503


def test_path_traversal_and_bad_inputs(client):
    assert client.get("/api/datasets/..%2F..%2Fetc%2Fpasswd").status_code in (404, 422)
    assert client.get("/api/power/results?model_id=../../config/default").status_code == 404
    assert client.get("/api/datasets/folsom/records?cursor=not_a_valid_cursor").status_code == 422
    assert client.get("/api/datasets/folsom/records?columns=ghi_wm2,__secret__").status_code == 422

    # Extra fields rejected on POST
    bad_extra = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T19:00:00Z",
            "current_deg": 0.0,
            "mode": "robust",
            "unexpected": 123,
        },
    )
    assert bad_extra.status_code == 422

    # Out-of-bounds angle rejected
    bad_angle = client.post(
        "/api/optimize",
        json={"issued_at": "2016-09-14T19:00:00Z", "current_deg": 75.0, "mode": "robust"},
    )
    assert bad_angle.status_code == 422

    # Future last_move rejected
    future_lm = client.post(
        "/api/optimize",
        json={
            "issued_at": "2016-09-14T19:00:00Z",
            "current_deg": 0.0,
            "last_move": "2016-09-14T19:05:00Z",
            "mode": "robust",
        },
    )
    assert future_lm.status_code == 422

    # Stale timestamp (no data within 2 min) -> safe hold 200
    stale = client.post(
        "/api/optimize",
        json={"issued_at": "2020-01-01T00:00:00Z", "current_deg": 0.0, "mode": "robust"},
    )
    assert stale.status_code == 200
    assert stale.json()["data"]["decision"]["reason"] == "stale_or_future_observation"
    assert stale.json()["data"]["candidates"] == []

    # Cadence gap in irradiance prediction -> 422
    hist = [
        {
            "timestamp_utc": f"2016-09-14T18:{m:02d}:00Z",
            "ghi_wm2": 500.0,
            "dni_wm2": 600.0,
            "dhi_wm2": 100.0,
        }
        for m in range(16)
    ]
    hist[5]["timestamp_utc"] = "2016-09-14T18:20:00Z"  # break order/cadence
    bad_cadence = client.post(
        "/api/predict/irradiance",
        json={"issued_at": hist[-1]["timestamp_utc"], "horizons_minutes": [5], "history": hist},
    )
    assert bad_cadence.status_code == 422

    # Duplicate horizons -> 422
    valid_hist = [
        {
            "timestamp_utc": f"2016-09-14T18:{m:02d}:00Z",
            "ghi_wm2": 500.0,
            "dni_wm2": 600.0,
            "dhi_wm2": 100.0,
        }
        for m in range(16)
    ]
    dup_h = client.post(
        "/api/predict/irradiance",
        json={"issued_at": valid_hist[-1]["timestamp_utc"], "horizons_minutes": [5, 5], "history": valid_hist},
    )
    assert dup_h.status_code == 422

    # Invalid UTC timestamp without offset -> 422
    no_tz = client.get("/api/weather/history?dataset=folsom&start=2016-09-14T00:00:00&end=2016-09-14T01:00:00")
    assert no_tz.status_code == 422
