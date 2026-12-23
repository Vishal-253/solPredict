# Solar tracking and weather monitoring prototype

Audit and prepare the supplied datasets, train measured-power and irradiance models, generate single-axis physics sweeps, and compare motor-aware tracking policies in chronological replay. See [progress.md](progress.md) for verified runs and remaining field work.

## Setup and run

From the project directory with Python 3.12 on Linux:

```bash
python3.12 -m venv .venv-py312
source .venv-py312/bin/activate
python -m pip install -r requirements-ml.txt
python -m pip install -e .
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=2
python -m solar_ml.cli audit --data-dir ./dataset
python -m solar_ml.cli prepare --data-dir ./dataset
python -m unittest discover -s tests -v
python -m solar_ml.cli eda
python -m solar_ml.cli train-measured
python -m solar_ml.cli train-forecast
python -m solar_ml.cli simulate
python -m solar_ml.cli train-power
python -m solar_ml.cli replay
```

The existing workspace environment is `.venv-py312`. It imports the versions in the pinned requirements. Run with `PYTHONPATH=src .venv-py312/bin/python` if using it without an editable installation.

Use `--config path/to/config.json` to override the defaults. The forecast training cap of 150,000 valid samples per component and horizon selects evenly across the training block. Set `forecast_train_cap` to `null` for every eligible training row. Validation and test use all eligible rows. Model selection uses validation RMSE. Calibration dates are reserved for subsequent uncertainty work.

## Data and outputs

| Table | Time and target | Notes |
| --- | --- | --- |
| Orientation | Ordinal hour and native measured label | Long format with a dedicated target and incidence-angle cosine for each panel. Panel tilt is documented. PV-1 has a documented fixed azimuth. Raw output units remain ambiguous. |
| Kaggle plants | Unresolved local time and native DC label | Model each plant separately. Join generation to weather by site and local timestamp. Inverters and weather sensors retain distinct identifiers. |
| Folsom | UTC at one-minute cadence and observed GHI, DNI, DHI in W/m² | Exact minute features and targets preserve gaps. All components require valid input history. |
| Open-Meteo | UTC hour ending and modeled GHI, DNI, DHI in W/m² | Grid weather at the exported coordinates. Wind is converted to m/s. The proposed sweep uses midpoint geometry for the preceding-hour irradiance. |

- `reports/data_audit.md`, `manifest.json`, `data_quality.json`, `eda.md` and `splits.json` document the source fields, quality checks and time blocks.
- `reports/figures/` contains EDA and held-out prediction plots. Per-model scores and timestamped predictions are in `reports/`.
- `artifacts/processed/` contains gzip CSV tables. `artifacts/models/` contains models and feature metadata.
- `solar_ml.forecasting.forecast(history, artifact_dir, horizons)` loads saved models and returns point forecasts for configured horizons. Pass a pandas table with sorted UTC-aware `timestamp_utc` and the three irradiance columns. Supply at least 16 consecutive minutes of valid history through the issuance time.

The Folsom model uses trailing irradiance, cyclical time, and nonnegative outputs. The daylight metrics use pvlib apparent solar zenith. The Folsom comparison includes smart persistence using clear-sky irradiance, and forecasts are zeroed below the horizon. The component forecasts are fitted independently. The forecast reports calibrated intervals by component, horizon and current irradiance regime. The nine forecast models and the measured models are separate from the PVWatts tracker sweep.

The simulation settings describe a hypothetical isolated tracker with no row shading or height-dependent losses. The default 100 W rating, north–south axis, ±60° limits, albedo and temperature coefficient are simulation parameters. The code uses isotropic transposition, Faiman temperature with 10 m wind as a proxy, and PVWatts DC. Geometry uses a single midpoint per hourly interval. Refer to the pvlib tracking documentation for its angle convention. [pvlib 0.13.1 tracking](https://pvlib-python.readthedocs.io/en/v0.13.1/_modules/pvlib/tracking.html)

## Tracker benchmark and replay

After running the physics sweep with pvlib, run the surrogate benchmark and replay:

```bash
python -m solar_ml.cli train-power
python -m solar_ml.cli replay
```

The power model uses computable candidate-plane features from the Open-Meteo simulation. The tracker policies run on held-out Folsom minutes at a different site. The default replay samples twelve UTC days across each held-out block. Set `replay_day_cap` to `null` for all available days. The power training default keeps every third weather timestamp and all its angles. Set `power_sweep_timestamp_stride` to 1 to retain all sweeps.

Replay reevaluates the regular policies every 15 minutes and the robust policy every 15 or 30 minutes. Every policy shares the same covered windows and starts at zero rotation. Forecasts use 5-, 10-, and 15-minute endpoint values for rectangular integration. Realized energy integrates later one-minute physics estimates. Windows with missing crucial observations are excluded for all policies. The simulator uses constant Folsom temperature and wind, zero elevation for the geometry calculation, instantaneous moves, and no auxiliary load. The Folsom site coordinates use the documented approximate sensor location. [Folsom measurement site description](https://escholarship.org/content/qt0tq176zz/qt0tq176zz_noSplash_0ef07f3cd8f2eda3f8cc8a8483dcc87c.pdf#page=64)

The paired calibration uses the largest overestimated difference between any two candidate angles per issuance. A stored quantile reduces the proposed gain and the robust policy holds outside the calibrated GHI range or when the forecast falls back. This quantile describes the simulated calibration period and has no field coverage guarantee. Move cost is startup Wh plus Wh per degree, with sensitivity runs at half and double the configured costs. The fixed, astronomical, and ML max-power comparator policies still incur motor energy whenever they move. An unnecessary move means the realized incremental generation over its window failed to repay the move cost.

For a machine with no PyPI access, supply a Python 3.12-compatible wheel directory including transitive dependencies and install with:

```bash
python -m pip install --no-index --find-links /path/to/wheels -r requirements-ml.txt
```

For inference from the verified local environment, use `PYTHONPATH=src .venv-py312/bin/python`. The callable `solar_ml.controller.recommend` accepts a timestamped observation table, runtime settings, issuance time, and current angle. It produces the recommendation and a candidate score table. To enable robust moves, pass the paired calibration record from the replay manifest as `PairedEnergyCalibration(**manifest["calibration"])`. The default holds when calibration is unavailable. In this benchmark the radar adapter reports data availability and contributes no model features.
