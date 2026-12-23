# Progress

| Stage | Status |
| --- | --- |
| 1. Initial audit | Read the project instructions, inventoried seven input files from all four dataset families, and recorded source metadata, fields, bounds, cadence, and quality. Raw data was read only. |
| 2. Environment and preprocessing | Verified the pinned dependencies in .venv-py312, including SciPy, scikit-learn, CPU XGBoost, pvlib, and joblib. Wrote five source-specific gzip CSV tables. Four Plant 1 inverter records are unmatched and 618 Folsom DHI values remain missing. |
| 3. EDA and splits | Generated EDA and grouped chronological train, validation, calibration and test blocks. Forecast labels crossing a boundary are purged. |
| 4. Measured power | Compared Ridge, Random Forest and XGBoost on both Kaggle plants and the normalized orientation workbook. Saved and scored the selected pipelines. |
| 5. Nowcasting | Trained 5-, 10- and 15-minute models for GHI, DNI and DHI and compared persistence and smart persistence. Saved point models, interval calibration, physical night masks, daylight and ramp metrics, and held-out predictions. |
| 6. Physics and power | Generated 2,098,800 PVWatts sweep rows from Open-Meteo. Verified night zeros, finite power, and W/per-unit consistency. Fit and compared synthetic power surrogates, then verified the best model on 70,000 held-out candidate rows. |
| 7. Controller | Added the motor model, safe limits, cooldown, significance threshold, stale-reading holds, paired energy calibration, adaptive scheduling, and default no-radar adapter. |
| 8. Replay | Compared seven policies on 1,087 valid held-out windows sampled across 12 UTC days. Verified common windows, safe angles, and gross-minus-motor accounting. Saved sensitivity runs, candidate scores, daily comparisons, plots, and replay logs. |
| 9. Verification and handoff | All 18 tests passed. Forecast and calibrated-controller inference smoke checks passed with saved models. README records installation, reproducible commands, and how to run the complete date ranges. |

## Implementation decisions

- Kaggle plants are modeled separately because absolute scales and clock-zone conventions are unresolved. The orientation model preserves native outputs because workbook label units remain ambiguous. Tilt and the fixed PV-1 azimuth come from the study.
- Simulation uses 25 single-axis angles, midpoint geometry for hourly Open-Meteo irradiance, isotropic transposition, Faiman temperature, and PVWatts DC. Measured and synthetic models are trained separately.
- The forecast training cap is 150,000 rows per fit. The power benchmark retains every third weather timestamp with all of its angles. Replay uses 12 representative UTC days per calibration and test block. Full options are documented.
- Recovered an initial replay failure in manifest generation and reran the stages in the verified environment. The final replay produced its manifest and all configured outputs.

## Open issues and future work

- Gather co-located campus weather, radar, angle sweeps, and motor current and voltage before fitting a campus-specific model or evaluating real energy gain.
- Measure motor travel and holding costs and validate geometry and mechanical limits. The current costs, panel parameters, and Folsom thermal inputs are simulation assumptions.
- Forecast components are independently fitted. Source irradiance closure diagnostics and nominal/empirical interval coverage are reported.
- The robust controller reduced movement but lost net energy in the sampled replay. Site transfer and broader replay coverage need additional evaluation before changing operating policy.
