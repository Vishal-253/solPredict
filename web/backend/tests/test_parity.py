"""Parity tests: cached web adapters vs direct solar_ml core calls."""
from __future__ import annotations

import json
import math

import pandas as pd

from app.schemas.requests import OptimizeRequest
from app.services import AppServices
from app.services.forecast_service import cached_forecast_df
from app.services.optimize_service import optimize_tracking
from solar_ml.controller import recommend
from solar_ml.forecasting import forecast as core_forecast
from solar_ml.uncertainty import PairedEnergyCalibration


def test_forecast_cached_matches_core_exactly(settings):
    svc = AppServices.create(settings)
    issued = pd.Timestamp("2016-09-14T19:00:00Z")
    history = svc.datasets.folsom_history_until(issued, count=16)
    horizons = [5, 10, 15]

    direct = core_forecast(history, settings.models_dir, horizons)
    cached, used_models = cached_forecast_df(svc, history, horizons)

    assert len(used_models) == 9
    assert list(direct.columns) == list(cached.columns)
    assert len(direct) == len(cached) == 3
    for i in range(3):
        assert direct.iloc[i]["timestamp_utc"] == cached.iloc[i]["timestamp_utc"]
        for col in ("ghi_wm2", "dni_wm2", "dhi_wm2", "ghi_wm2_lower", "ghi_wm2_upper", "dni_wm2_lower", "dni_wm2_upper", "dhi_wm2_lower", "dhi_wm2_upper"):
            a = direct.iloc[i][col]
            b = cached.iloc[i][col]
            if a is None or pd.isna(a):
                assert b is None or pd.isna(b)
            else:
                assert math.isclose(float(a), float(b), rel_tol=1e-9, abs_tol=1e-9)


def test_forecast_night_masking_parity(settings):
    svc = AppServices.create(settings)
    issued = pd.Timestamp("2016-09-14T06:00:00Z")
    history = svc.datasets.folsom_history_until(issued, count=16)
    direct = core_forecast(history, settings.models_dir, [5, 10, 15])
    cached, _ = cached_forecast_df(svc, history, [5, 10, 15])
    for i in range(3):
        for col in ("ghi_wm2", "dni_wm2", "dhi_wm2", "ghi_wm2_lower", "ghi_wm2_upper"):
            assert float(direct.iloc[i][col]) == 0.0
            assert float(cached.iloc[i][col]) == 0.0


def test_optimize_cached_matches_controller_recommend_parity(settings):
    svc = AppServices.create(settings)
    manifest = json.loads((settings.reports_dir / "replay_manifest.json").read_text())
    calibration = PairedEnergyCalibration(**manifest["calibration"])
    ml_settings = settings.runtime_ml_settings()

    for ts_str, angle in (("2016-09-14T19:00:00Z", 0.0), ("2016-09-14T22:00:00Z", -20.0), ("2016-09-14T06:00:00Z", 0.0)):
        issued = pd.Timestamp(ts_str)
        history = svc.datasets.folsom_history_until(issued, count=16)
        direct_dec, direct_prov = recommend(
            history,
            ml_settings,
            issued_at=issued,
            current_deg=angle,
            calibration=calibration,
        )
        cached_res, _ = optimize_tracking(
            svc,
            OptimizeRequest(issued_at=ts_str, current_deg=angle, mode="robust"),
        )
        assert cached_res["decision"]["move"] == direct_dec.move
        assert cached_res["decision"]["reason"] == direct_dec.reason
        assert math.isclose(cached_res["decision"]["recommended_deg"], direct_dec.recommended_deg, abs_tol=1e-9)
        assert cached_res["decision"]["reevaluate_minutes"] == direct_dec.reevaluate_minutes
        assert cached_res["provenance"] == direct_prov
        assert len(cached_res["candidates"]) == len(direct_dec.candidates)
        if len(direct_dec.candidates):
            direct_rows = direct_dec.candidates.reset_index().to_dict(orient="records")
            for a, b in zip(direct_rows, cached_res["candidates"]):
                for k in a:
                    assert math.isclose(float(a[k]), float(b[k]), rel_tol=1e-9, abs_tol=1e-9)
