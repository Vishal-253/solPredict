# AI/ML Integrated Solar Tracking and Weather Monitoring Using IoT
## Implementation instructions for the coding agent

**Status:** Planning complete; implementation has not started. The student has downloaded the first four recommended public datasets into the project's `/dataset` folder. Campus X-band Doppler radar data and prototype solar panel measurements are not yet available because the institution is on vacation and the hardware has not been assembled.

**Your assignment:** Build the complete working, reusable Python AI/ML prototype from the provided datasets. Inspect the actual files first, write all relevant code, train and evaluate the models, implement the angle/energy optimizer, test the integrated pipeline, and document how to run and adapt it. Do not merely describe the implementation or return pseudocode. Do not invent results, data columns, campus coordinates, or hardware specifications.

---

## 1. Project background and objectives

The academic project is titled **AI/ML Integrated Solar Tracking and Weather Monitoring System Using IoT**. The student's responsibility is the AI/ML integration. The eventual system will receive environmental and electrical sensor data from an IoT device (proposed ESP32), predict photovoltaic power output under different orientations and decide where, when, and whether to move the solar panel.

The project was originally described as dual-axis but only one independently controllable rotation (called the X-axis) was described. Treat the current prototype as single-axis until the mechanical team confirms otherwise. Parameterize axis tilt, axis azimuth, rotation limits, step size, and angle sign convention; do not assume that an X-axis label establishes the geographical direction. Design for later dual-axis extension, but do not implement unsupported hardware controls.

### Primary objective

Maximize **net generated energy**, not simply light intensity or instantaneous power. Account for the direct and diffuse components of sunlight, solar geometry, weather changes, motor expenditure, and prediction uncertainty. Avoid unnecessary motion while maintaining or improving energy yield.

### Intended research contribution

A weather-adaptive, uncertainty-aware, motor-energy-aware tracker with short-term irradiance forecasting, adaptable tracking intervals, and eventual campus X-band radar integration and hardware-specific model recalibration.

Research question: Does incorporating short-term weather forecasts and uncertainty into net-energy-aware control improve energy yield or reduce unnecessary motor movements compared with conventional single-axis tracking and ordinary ML-based tracking?

Do not claim that IoT, ML, adaptive tracking, radar forecasting, or energy-aware optimization are individually unprecedented. A literature review and measured comparative experiments are required to establish specific novelty. The present stage is a generic proof of concept, not proof of improved physical efficiency.

### Development strategy agreed with the professor

1. Build generic ML models using public datasets while the campus is closed.
2. Build and validate the software and simulated control loop using these models.
3. After vacation, obtain campus radar and weather data plus measured power at different panel angles.
4. Adapt the data adapters, calibrate the physical model, retrain the ML models, measure motor consumption, and test on hardware.
5. Compare conventional and proposed methods under comparable weather conditions.

The earlier interactive HTML demonstration was an illustrative equation-based concept, not a trained ML model. If it is available in the repository, use it only as conceptual UI reference. Do not present its numbers as experimental data.

---

## 2. Data locations and mandatory initial audit

The user says the four downloaded datasets are in `/dataset`. Check the literal absolute path first and also check `dataset/` relative to the repository root (the user may be referring to the project directory). Provide a configurable `--data-dir` option, resolve paths with pathlib, and report which folder was used. Read existing repository instructions and preserve unrelated files. Never overwrite raw data.

Recursively enumerate files, including nested directories and ZIP archives (extract safely into a derived-data directory, never over originals). Recognize CSV, XLSX, JSON, and README/metadata files. Inspect sheet names and actual headers, dtypes, sample rows, date formats, timestamp semantics, missing values, duplicates, units, geographic coordinates, power ratings, sampling intervals, and quality flags. Do not assume filename or column spellings below are exact. Use explicit mappings in the dataset adapters, not fragile guessed mappings.

Write an inventory and audit report to `reports/data_audit.md` and a machine-readable manifest (file paths, source, observed fields, units, row counts, timestamp bounds, cadence, quality issues and exclusions). Record source citations/DOIs and license metadata. If a necessary file or field is unavailable, clearly report it and implement the supported subset without fabricating a replacement. No redownloading is necessary unless the user explicitly requests it.

### 2.1 PV Generation Dataset with Orientation Diversity (Zenodo)

Source: https://zenodo.org/records/19245713
DOI: 10.5281/zenodo.19245713
Paper: https://peerj.com/articles/cs-4068/

Expected files: `PV_Data.xlsx`, `Readme.txt`. Published description: about 7,080 hourly observations, five 300 W monocrystalline panels, multiple tilt and azimuth configurations (28 tested in associated paper).

Expected variables include day of year, cosine of day, hour, cosine of hour, air temperature, dew point, wind speed, pressure, weather condition, solar radiation, and per-panel solar incidence-angle cosine and measured power/energy. The dataset is valuable because it has actual orientation-sensitive outputs. Confirm from the README/paper whether the labels represent W or hourly Wh, whether radiation is horizontal or tilted, and the timestamps/orientation schedule and rating. Do not silently infer missing year or panel angles. If interval energy is confirmed, convert to mean interval power using actual interval duration; preserve original label and units.

Processing:
- Read actual workbook sheets; reshape wide per-panel columns into long format, one row per timestamp/observation and panel/configuration.
- Pair each panel's incidence-angle cosine with its own target, not another panel's power.
- Keep panel/configuration identifiers for auditing, grouping and optional generalization tests.
- Preserve explicit tilt/azimuth only if verified in data or documentation.
- Use cos(AOI) as a physically meaningful orientation descriptor. Do not treat it as tracker angle; multiple orientations can yield the same incidence angle.
- Train a measured-data orientation-aware regression benchmark. Test whether a compatible feature subset permits use as a generic predictor. If the radiation definition or orientation metadata differs from the simulated pipeline, keep this model separate and explain why.
- Use per-unit power (measured power / documented panel rating) where meaningful; if the rating or units cannot be verified, retain the original target and flag it.

### 2.2 Folsom Solar Forecasting Dataset (Zenodo)

Source: https://zenodo.org/records/2826939
DOI: 10.5281/zenodo.2826939

Expected file: `Folsom_irradiance.csv` (published size about 76.5 MB); optional `Folsom_satellite.csv`, `Folsom_sky_image_features.csv`, weather/NAM files. Do not assume the optional files were downloaded. Main dataset contains California ground irradiance observations from 2014–2016 at one-minute resolution. Inspect the actual irradiance file and documentation for GHI, DNI, DHI, time format, quality flags and weather fields. Make sure that timestamp joins use documented time zones and acquisition/availability times.

This is the primary dataset for **Model A: short-term solar irradiance forecasting**. The one-minute data supports 5-, 10-, and 15-minute forecasts; do not train these horizons by interpolating hourly data. Optional satellite and sky-image numerical features can be used later if their availability times and overlap are verified. Do not require large raw image archives or build a CNN for the initial baseline.

### 2.3 Kaggle Solar Power Generation Data (Ani Kannal)

Source: https://www.kaggle.com/datasets/anikannal/solar-power-generation-data

Expected four files:
- Plant_1_Generation_Data.csv
- Plant_1_Weather_Sensor_Data.csv
- Plant_2_Generation_Data.csv
- Plant_2_Weather_Sensor_Data.csv

Two Indian solar plants; 34 days; 15-minute records. Generation is at inverter level; weather sensors are plant-level. Expected generation schema: DATE_TIME, PLANT_ID, SOURCE_KEY, DC_POWER, AC_POWER, DAILY_YIELD, TOTAL_YIELD. Weather schema: DATE_TIME, PLANT_ID, SOURCE_KEY, AMBIENT_TEMPERATURE, MODULE_TEMPERATURE, IRRADIATION.

Processing:
- Parse the actual date formats (day-first vs ISO may differ between files), resolve time zone from documentation or mark it unknown; retain the original value.
- Handle weather and generation source identifiers separately: inverter SOURCE_KEY is not the weather sensor key.
- Aggregate or resolve duplicate weather readings with a documented rule; ensure one matching weather row per plant and timestamp, then merge on PLANT_ID and DATE_TIME. Validate many-to-one cardinality; report unmatched rows.
- Retain inverter-level samples or aggregate DC_POWER/AC_POWER to plant level consistently. Do not double-count generation. Group shared timestamps during splitting.
- Verify power and radiation units from documentation; don't blindly multiply by 1000 or assume irradiance is GHI.
- Use DC_POWER as the main regression target, optional AC_POWER benchmark. Exclude simultaneous AC_POWER, DC_POWER (when target), DAILY_YIELD, TOTAL_YIELD and target-derived features when training a transferable power model.
- Train a standalone **measured-data baseline** using irradiance and temperature. Per-unit power only if nameplate rating is documented. Do not invent panel angle columns, treat IRRADIATION as candidate-angle irradiance, or use this dataset to claim an optimum rotation. It is not sufficient for tracking optimization.

### 2.4 Open-Meteo historical weather data

Source: https://open-meteo.com/en/docs/historical-weather-api

Expected downloaded CSV or JSON (filename and coordinates unknown). Relevant source fields: time, temperature_2m, relative_humidity_2m, shortwave_radiation (GHI), direct_normal_irradiance (DNI), diffuse_radiation (DHI), cloud_cover, precipitation, rain, wind_speed_10m, wind_direction_10m, surface_pressure. Some fields may be missing. Open-Meteo exports may have metadata headers and units in column names; parse them explicitly. Determine coordinates and timezone from file metadata or user configuration. Never invent precise campus coordinates. Document averaging period/end-of-interval convention. GHI/DNI/DHI are typically modeled regional irradiance estimates, not local ground measurements.

Use this as the main regional weather input for physics-based simulation at alternative tracker angles, and optionally for hourly forecasting experiments. Prefer actual downloaded coverage over assumed dates. Convert wind units correctly (e.g. km/h to m/s if necessary). If DNI/DHI are unavailable, use a documented pvlib decomposition approach with GHI and solar geometry, flag the values as estimated, and assess limitations; otherwise report that simulation requirements are unmet. Do not manufacture measured minute-scale data from hourly values.

### 2.5 Radar data — future, not currently downloaded

Do not block current implementation waiting for radar. No real radar features can be claimed until compatible radar data exists. Design a pluggable optional adapter and support a no-radar mode as the default.

Previously identified sources, for reference:
- Campus X-band station (eventual primary source): request timestamped scans, reflectivity dBZ, radial Doppler velocity m/s, rain rate if derived, spectrum width, azimuth/elevation/range, site coordinates/altitude, quality flags, attenuation-corrected data and dual-pol ZDR/KDP/PhiDP/RhoHV when supported.
- NASA NOAA X-band NOXP IPHEx: https://doi.org/10.5067/GPMGV/IPHEX/NOXP/DATA101 (NetCDF-3, 2014 campaign; suitable for radar-parser development).
- ARM X-SAPR and radiation/meteorology: https://adc.arm.gov/discovery/ (potential collocated observations; confirm overlap before use).
- NOAA NEXRAD: https://www.ncei.noaa.gov/nexradinv/ (S-band, not equivalent to campus X-band).
- NASA POWER: https://power.larc.nasa.gov/data-access-viewer/ (alternative hourly weather source).
- DuraMAT single-axis BEST field: https://datahub.duramat.org/dataset/best-field-data (optional validation; inspect available angle fields).

Radar can detect precipitation and motion of scatterers, but not all ordinary non-precipitating clouds, and it does not directly measure irradiance. X-band signals can attenuate during rain. Do not concatenate unrelated weather/radar/power datasets on matching dates alone. Real joint training requires co-located time-aligned inputs and targets.

---

## 3. Target system architecture

```mermaid
flowchart TD
    A[Local weather / radiation observations] --> B[Data adapters and quality control]
    R[Future optional X-band Doppler radar] -.-> B
    B --> C[Model A: short-term irradiance forecasting]
    C --> D[Future GHI DNI DHI trajectories]
    S[Time location solar geometry and safe candidate angles] --> E[Model B: angle-aware power prediction]
    D --> E
    B --> E
    E --> F[Uncertainty estimation]
    M[Motor energy model and safety constraints] --> G[Net energy optimization]
    F --> G
    G --> H{Worth moving?}
    H -->|Yes| I[Recommended safe angle]
    H -->|No| J[Hold current angle]
    I --> K[Simulated actuator now / ESP32 later]
    J --> K
    K --> L[Measured or simulated feedback]
    L -.-> B
```

Separate training pipelines from runtime inference. The runtime must use only data available at decision time. For the current prototype implement an offline replay simulator and a callable inference interface; no physical motor control. Later, a FastAPI HTTP service or MQTT bridge can expose the same decision function.

---

## 4. Repository structure and dependencies

Use a readable Python project (suggest Python 3.11/3.12, with compatible dependencies), not only notebooks. Follow existing project conventions if present. Suggested layout:

```text
project/
  dataset/                    # raw downloaded files, read-only
  instruction.md
  README.md
  requirements.txt
  config/
    default.yaml
  src/solar_ml/
    __init__.py
    config.py
    data/
      audit.py
      orientation.py
      folsom.py
      kaggle.py
      open_meteo.py
      radar.py
      schema.py
    features.py
    simulation.py
    splitting.py
    forecasting.py
    power.py
    uncertainty.py
    optimizer.py
    controller.py
    replay.py
    evaluation.py
    cli.py
  notebooks/                  # optional EDA and student-friendly walkthroughs
  tests/
  artifacts/
    models/
    processed/
  reports/
    figures/
```

Use numpy, pandas, scikit-learn, xgboost, pvlib, scipy, matplotlib/seaborn, joblib, openpyxl, PyYAML, pytest and pyarrow (Parquet) where appropriate. Radar readers (xarray, netCDF4, xradar, wradlib/Py-ART) and FastAPI/Streamlit are optional extras, not mandatory for current training. Work with the installed environment; document and pin compatible versions without inventing installations. Use CPU-friendly configurations, deterministic seeds, configurable parallelism, efficient vectorized calculations and chunking/Parquet for large datasets. Avoid unnecessary GPU/cloud dependencies and network calls. Include `.gitignore` for raw data, large outputs, environments and credentials. Do not put credentials in code.

## 5. Preprocessing and shared feature schema

Build independent parsers and a canonical schema with units and provenance. Do not force every public dataset to contain all features. Keep optional fields missing and make model-specific feature contracts explicit.

| Canonical feature | Type/unit | Notes |
|---|---|---|
| timestamp_utc | timezone-aware datetime | Convert only after timezone is verified |
| dataset_id, site_id, panel_id, config_id | string | Grouping and provenance, not automatic model inputs |
| latitude_deg, longitude_deg | degrees | Verified file metadata or config |
| ghi_wm2, dni_wm2, dhi_wm2 | W/m² | Fixed/reference irradiance; preserve measured vs modeled flags |
| ambient_temp_c, panel_temp_c | °C | Panel temperature at candidate angle must be predicted/estimated, not leaked |
| humidity_pct, wind_speed_ms, wind_direction_deg | %, m/s, degrees | Optional |
| cloud_cover_pct, rain_mm, pressure_hpa | %, mm/interval, hPa | Optional |
| solar_azimuth_deg, solar_zenith_deg | degrees | Compute with pvlib from site and time |
| tracker_angle_deg | degrees | Signed rotation about configured axis |
| surface_tilt_deg, surface_azimuth_deg | degrees | Derived using tracker geometry |
| cos_aoi | unitless | Cosine of solar angle of incidence |
| poa_wm2 | W/m² | Computed candidate-plane irradiance; not measured future output |
| rated_power_w | W | Documented hardware rating or explicit simulation parameter |
| power_w | W | Measured or simulated mean DC power |
| power_pu | unitless | power_w/rated_power_w when valid |
| simulated, source, quality_flag | boolean/string | Traceability |
| forecast_horizon_min | minutes | For forecast/training outputs |

Steps:
1. Standardize names, numeric types and units; retain original columns or raw references. Audit missingness and duplicates rather than automatically deleting all incomplete rows.
2. Use timestamp-aware resampling only when meaningful; distinguish instantaneous measurements, interval averages and cumulative energy. Do not fabricate precision. Preserve gaps.
3. Filter impossible physical readings, sensor fill values and invalid quality flags. Keep legitimate zeros at night. For forecasting/tracking, evaluate daylight separately and enforce physical nighttime behaviour. Audit all clipped/removed rows. Check irradiance closure GHI ≈ DNI*cos(zenith)+DHI with a reasonable tolerance for measurement timing and noise; flag inconsistent records.
4. Causal lagged/rolling features only: never use centered rolling windows or backfill from future values. Limit forward filling, retain missingness/data-age flags and reject long gaps. Drop training rows missing essential targets.
5. Compute solar geometry using pvlib only with verified location and time. Encode cyclical time/angle features with sin/cos as appropriate. Use transformations fit only on training data, via sklearn Pipelines/ColumnTransformer where applicable. Handle categorical features with unknown-safe encoding. RF/XGBoost do not require scaling; scale only models that need it.
6. Separate data by purpose and source. Fit on chronological training blocks, validation and test (suggest 70/15/15, adjust/report if data is sparse). Keep all rows sharing a timestamp/sweep together. At split boundaries purge samples whose future labels cross into the next split; no leakage via rolling window, target, scaling, hyperparameter search or duplicate rows. Preserve historical context for causal features only. Use rolling/blocked time-series validation and never tune on the final test set. Consider leave-one-panel/configuration/site-out tests when possible.
7. Save processed tables, manifest, data quality summary and schema; never train on output tables that accidentally include target columns as inputs.

---

## 6. Model A: Short-term irradiance nowcasting

**Goal:** Predict irradiance at future 5, 10, and 15 minute horizons from recent one-minute Folsom observations. GHI is the minimum output; also train DNI and DHI when available, since direct/diffuse split is important for angle optimization. Train direct horizon-specific models (one target per horizon/component) or a well-documented multi-output alternative. Forecast cadence should match real available observations.

Feature examples: current GHI/DNI/DHI, lags 1/2/5/10/15/30 min, rolling means/std and slopes over trailing windows, solar elevation, time of day cyclical encodings, day of year, clear-sky irradiance and clear-sky index (guard near zero), other weather/sky features only if available in real-time. Do not use future observations or actual future cloud cover/irradiance as inputs. Form labels by time-based shift (t+h), checking exact timestamp continuity; do not blindly shift rows across missing minutes.

Train and compare:
- Persistence (current irradiance held constant).
- Smart persistence (hold current clear-sky index and multiply by future clear-sky radiation, if valid).
- Linear Regression or Ridge (baseline).
- RandomForestRegressor.
- XGBRegressor.
- Optional quantile models or ensembles after baselines work; no deep learning required.

Use MAE, RMSE, R², bias, forecast skill versus persistence, daylight performance and horizon-specific performance. Quantify cloudy/ramp-event errors if enough data. Report true observations and predictions on held-out days. Enforce nonnegative output, night zeros, and reconcile components to physical constraints cautiously. If only GHI is available, document the physical decomposition/fallback and uncertainty instead of reporting imaginary DNI/DHI predictions. Where possible use observed weather and time-aligned radiation for validation; optional regional hourly model is a separate task, not a replacement for minute forecasting.

Produce saved forecast artifacts containing feature schema, cadence, horizons, source, unit metadata, preprocessing, and training/calibration date ranges. The forecast interface returns a timestamped trajectory with irradiance components and optional uncertainty bounds.

## 7. Model B: Angle-dependent power prediction

**Goal:** Given environmental conditions and a mechanically feasible candidate angle, predict its power. Evaluate all angles computationally *before* commanding motion. No physical hardware is yet available.

### 7.1 Physics-based synthetic angle sweeps (required)

Generate a labeled synthetic dataset using downloaded weather data (Open-Meteo and/or a manageable Folsom subset with documented assumptions). Use pvlib, not arbitrary random equations or invented labels.
- Configure representative nominal DC rating (e.g., 100 W **simulation-only default**, not actual panel specification), temperature coefficient, albedo, axis tilt/azimuth, angle range (example -60° to +60°), angular step (example 5°), and appropriate module temperature model. Include clear documentation of assumed inputs. Select physically feasible range later from hardware.
- For each valid weather timestamp, expand to candidate tracker rotations including current position (during control). Use `pvlib.tracking.calc_surface_orientation` or equivalent to transform rotation to panel tilt and azimuth. Compute solar position and `cos_aoi`, then `pvlib.irradiance.get_total_irradiance` with GHI/DNI/DHI and orientation. Apply a documented incidence-angle modifier if using effective rather than global POA, plus temperature model and `pvlib.pvsystem.pvwatts_dc` for DC power. Handle negative POA, below-horizon periods, NaNs, and night zeros; include ground and diffuse terms. Ensure per-unit labels and nominal power are consistent.
- Simulate varied conditions across seasons and cloud regimes without inventing measurements. Prefer vectorized sweeps and configurable sampling to control memory. Do not add arbitrary noise to claim real-world measurements; optional stress-test noise must be clearly labeled.
- Include height/axis/geometry assumptions, timestamp, source, simulated flag, calculation parameters and all candidate angles. Split by original timestamp/day before model fitting, never by expanded random rows. Do not let the model see simulated target-derived features other than legitimately computable physical predictors.
- Keep pvlib as a physics baseline. A model trained solely on pvlib-generated labels is a surrogate of those equations, not proof of real-world ML advantage. Use simulation to validate plumbing and investigate strategies, then use measured data to test applicability.

### 7.2 Measured orientation-aware benchmark (required)

Train the separate Orientation Diversity model (Section 2.1). Compare non-orientation baseline with orientation features (cos AOI and verified tilt/azimuth, if available). Use compatible feature mappings and physically meaningful normalized targets where verified. Report whether the orientation feature adds predictive value on held-out data. This model is not automatically interchangeable with the simulation-trained tracker predictor. Optionally implement a measured residual correction to pvlib only when inputs and targets are genuinely compatible. Do not concatenate synthetic and measured inputs with different meanings under the same name. If feasible, evaluate transfer from synthetic to measured orientation records with valid orientation/radiation/rating metadata, otherwise explicitly document why it cannot be done now.

### 7.3 Train and compare power models

Train Linear Regression/Ridge, DecisionTreeRegressor (optional baseline), RandomForestRegressor and XGBRegressor on appropriate dataset-specific features. Compare with physics model predictions and orientation-independent baseline where meaningful. Power predictions use weather, geometry, candidate angle, POA estimates, temperature (ambient or estimated cell temperature), rating (or normalize), optional wind etc. Do not use target-angle measured voltage/current, power, energy yield, or future conditions when predicting at decision time. If optional features are available only in the training dataset, keep a separate model or train using the shared deployment feature subset. A current P=V×I observation is useful for feedback but not a substitute for unobserved candidate-angle power.

Primary model selection: validation RMSE/MAE, operational feature availability, angular ranking and inference cost. Evaluate held-out test MAE, RMSE, R², bias, relative/normalized error, worst errors, and angular decision metrics where actual/simulated alternative-angle targets exist. Model selection is not predetermined: report the best measured and simulation models separately. Save fitted pipelines (joblib or XGBoost format) plus metadata. Include comparison of RF and XGBoost in reports.

---

## 8. Prediction uncertainty and robust control

For the MVP, establish honest uncertainty estimates on a chronologically separate calibration set (apart from training/validation selection and final test). Start with residual quantiles, preferably stratified by irradiance regime/forecast horizon; optionally train quantile regressors or RF ensemble proxies. Tree-to-tree spread alone is not a calibrated confidence interval. Evaluate interval coverage and width on the held-out test set. Distinguish uncertainty in forecasts and in power predictions. For integrated replay, calibrate uncertainty using end-to-end forecasted inputs, not perfect future weather. Simulation-calibrated intervals are not real-world guarantees.

A useful decision statistic is incremental energy relative to staying put. Estimate uncertainty of the difference, ideally using paired errors or shared weather scenarios; predictions for different candidate angles are correlated. A conservative fallback can use the candidate lower bound and the stay upper bound, labeled as such. If uncertainty is unavailable or outside calibrated domain, flag low confidence and use a safe hold/conventional fallback rather than pretending confidence is high. A configurable uncertainty penalty is acceptable for early simulations but clearly label it as heuristic unless validated.

## 9. Net energy optimization and adaptive controller

For constant estimated power over a holding interval H hours, use:
```
E_net(angle) = predicted_power_w(angle) * H - motor_energy_wh(current, angle)
```
For future forecasts use a time integral/discrete sum, incorporating future solar geometry at each time while evaluating a fixed candidate angle for that horizon:
```
E_net(angle) = sum(predicted_power_w(angle, t_i) * dt_i_hours) - motor_energy_wh(current, angle)
gain(angle) = E_net(angle) - E_net(current)
risk_adjusted_gain = gain(angle) - uncertainty_penalty_wh(angle)
```
Select feasible angle having the largest risk-adjusted gain. Include current angle even if not on the sampling grid. Move only if gain exceeds configured positive margin, minimum rotation and safety checks. With ties prefer hold or least movement. Predict future power using Model A forecasts (or causal persistence fallback) and Model B. Motor travel time, generation during travel, and holding power/auxiliary consumption should be modeled when known; state simplifications in simulation.

Motor cost is initially configurable, not measured (e.g., Wh/degree × absolute displacement plus startup cost for a move, zero incremental cost for hold when appropriate). Later use measured motor voltage, current and time:
```
motor_energy_wh = integral(V_motor * I_motor * dt_seconds) / 3600
```
Include low-light/nighttime inhibit, hysteresis, minimum angular change, minimum gain, cooldown, limit validation, stale/missing observation detection, safe angle configuration and wind safety override only when hardware's safe policy is known. For future safety overrides, emergency stow supersedes economic optimization; actual hardware limit switches and watchdog must remain independent of ML. Never send actuation commands in this prototype.

Adaptive reevaluation: independently schedule inference and movement. Evaluate more often for significant irradiance changes, less often for stable weather, and hold when predicted gains are uncertain/too small; use configurable minimum/maximum reevaluation periods and do not move on every reevaluation. At coarse weather cadence, do not make up new observations.

Decision output: decision timestamp, previous/current/recommended safe angle, move boolean, expected power at current and recommended angles, expected gross and net energy Wh for both, motor cost Wh, risk-adjusted gain, uncertainty/quality flags, decision reason, reevaluation interval and model/source versions. Include a candidate-angle score table for debugging/demo.

---

## 10. Offline integration, experiments and metrics

Implement a replay engine for chronological held-out weather data. At each simulated decision point, give the controller only readings at or before that time. Use forecast trajectories rather than actual future weather for decisions. Independently compute realized simulation power using the later observed/modelled weather and physics simulator. Distinguish perfect-information oracle (reference only) from deployable controller. Evaluate common site, times, starting state, panel rating, geometry, motor assumptions and safety constraints across all methods. Include night/rest behaviour consistently, use explicit interval durations, account for missing intervals, and do not mix weather sequences from unrelated sites.

Compare:
1. Fixed panel (document orientation).
2. Conventional astronomical single-axis tracker (pvlib singleaxis, appropriate configured geometry and actuation schedule); LDR method can be examined after hardware data or explicitly labeled approximate simulation.
3. Physics-based net-energy optimizer with persistence (strong non-ML baseline).
4. ML power predictor, max-power angle search using current weather; compare with net-energy-aware variant.
5. ML power predictor + irradiance forecast + net energy optimization.
6. Same with uncertainty and adaptive tracking frequency (ablation).
7. Optional perfect-information oracle for upper reference, clearly labeled not deployable.

Use actual weather inputs for all simulated policies; if data cadence is hourly, evaluate hourly decisions separately and use minute Folsom for short horizon replay with explicitly documented site/temperature assumptions. Avoid train/test overlap across datasets used in replay, or label experiments as in-sample demonstrations. Track gross generation Wh, motor energy Wh, net Wh, number of movements, total angular travel, unnecessary movements (define using realized benefit), gain relative to comparator, forecast and inference latency, and daily distributions. Report percentage improvement only when denominator positive. Use paired daily comparisons; optional day-block bootstrap confidence intervals if sufficient days. Include sensitivity to assumed motor cost, forecast errors and control thresholds. Show cases where ML does not outperform simple models. Simulation results are not measured savings.

Outputs include:
- Data audit and feature/source table.
- EDA: irradiance/time series, weather vs power scatter, orientation/angle vs power, missingness, daytime distributions.
- Model comparison tables (per horizon and dataset) and actual vs predicted plots, residuals, feature importance with limitations, uncertainty coverage.
- Optimizer plots: candidate angle vs predicted power and net energy, selected angle vs time, cumulative gross and net energy, daily policy comparison, motor movements.
- `reports/metrics.csv` or separate JSON/CSV metrics and replay decision logs; report train/validation/test intervals, sample counts and units.
- `reports/results.md` interprets observed results truthfully and documents limitations and any skipped tests/data.
- Saved models and inference configuration. Optional simple Streamlit/Matplotlib demo showing changing weather, angle and predicted net energy only after core implementation works.

---

## 11. Future campus adaptation (implement interfaces now; real training later)

Future IoT data schema: timestamp UTC, experiment/sweep ID, site/panel ID, actual angle, voltage V, current A, power W (= V*I under a consistent electrical load or MPPT), ambient and panel temperature, reference GHI/DNI/DHI where available, humidity/wind/rain, motor voltage/current/runtime/energy, tracking mode, quality flags. Record calibration details, panel rating/nameplate, axis orientation and mechanical limits. Use a fixed reference irradiance sensor independent of panel orientation.

Collect short angle sweeps under comparable weather, retaining all candidates and timestamps; allow readings to stabilize and record actual angle with encoder/calibration. Randomize or alternate sweep order where safe, repeat across daytime/weather conditions, and use reference irradiance to account for sunlight variations during sweeps. Avoid unsafe movement, strong winds or exceeding hardware limits. Choose actual cadence/range based on mechanical and sensor specifications. Suggested initial collection goal 2–4 weeks across diverse conditions; this is not a proven minimum.

Future radar adapter: read NetCDF/CfRadial/ODIM or facility-native measurements with documented reader. Preserve sweep time, radar coordinates, azimuth/elevation/range and gate quality. Apply quality control, georeference grids around campus, aggregate local/5/10/20 km reflectivity statistics and valid coverage, precipitation area fraction, nearest rain-cell distance, rainfall estimates, changes over trailing scans, motion vectors from successive scans, projected approach/ETA where valid, data age and coverage flags. Radial velocity alone is not rain-cell translation speed. Distinguish missing radar coverage from no precipitation. Align actual radar availability timestamps and local ground observations with tolerance; use only scans available before forecast issuance. Train a separate radar-augmented forecast variant; ablate against no-radar model with identical splits. A stub with explicit unavailable status is sufficient now; no fake radar records.

Adaptation strategy:
- Map campus observations to canonical schema, verify units, sensors, time zones, geography and feature availability.
- Recalibrate pvlib with real panel rating, temperature behavior, electrical load and geometry. Measure motor move/hold energy.
- Retrain Random Forest/XGBoost on measured campus data (possibly combined with compatible normalized public/synthetic data or physics residual correction), rather than claiming standard neural-network fine-tuning. Hold out complete later days/sweeps; monitor domain shift and prediction errors; recalibrate uncertainty. Periodic retraining, not automatic online learning, is the initial approach.
- Prove value via matched/side-by-side or carefully alternating fixed, conventional, ML-only and radar/uncertainty-aware tests, using actual net energy and motor measurements. Document the uncertainty, not just point differences.
- Hardware integration via ESP32 -> MQTT/HTTP -> Python backend -> safe angle recommendation -> independent motor controller -> feedback. An optional `POST /recommend` API can wrap the inference function, with validated input and clear fallback/error messages. No cloud deployment or physical motor authorization is required now.

---

## 12. Implementation order and required agent behaviour

Execute in this order; make progress with available data instead of stopping over a missing optional field. Keep code modular, understandable for a student and suitable for a viva.

1. Inspect repository and datasets. Write the audit, identify data mapping/units and blockers.
2. Establish config, environment/dependencies, unit-aware loaders, processed schemas and tests.
3. Run EDA and chronological split creation.
4. Train measured Kaggle baseline and measured orientation benchmark; compare candidates.
5. Train Folsom irradiance forecast (5/10/15 minutes), persistence comparisons and forecast evaluation.
6. Generate Open-Meteo angle-sweep simulation, train angle-aware power model and compare physics baseline.
7. Implement uncertainty estimation, motor model and optimizer. Add default no-radar interface and fallback.
8. Connect forecast -> power -> optimizer -> offline replay. Run fair baselines and ablations.
9. Save all models/results, run tests and provide README with exact setup and reproducible CLI commands. If resource limits make full training infeasible, run a documented smoke/representative subset and provide full-run config/commands; never imply the full run was performed.
10. Provide a concise handoff with files created, run results, verified metrics vs assumptions, unresolved issues and next actions. Optional dashboard/API only after completing the core.

Suggested CLI targets (implement actual commands or clearly equivalent documented ones; don't list commands that don't exist):
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m solar_ml.cli audit --data-dir ./dataset --config config/default.yaml
python -m solar_ml.cli prepare --data-dir ./dataset --config config/default.yaml
python -m solar_ml.cli train --config config/default.yaml
python -m solar_ml.cli evaluate --config config/default.yaml
python -m solar_ml.cli replay --config config/default.yaml
pytest -q
```
If using src layout, add a pyproject.toml and editable install command (`pip install -e .`) or document an equivalent import setup. Support configurable data/output paths, seed, horizons, model sizes and quick vs full runs. Write run metadata and handle absent/malformed inputs with useful messages.

### Minimum acceptance tests

- Load actual discovered datasets or report exact issues; no invented mappings.
- Kaggle join cardinality is correct; reshaped orientation panel targets properly paired.
- Correct time zones (known/explicitly unresolved), intervals, units; no target leakage or overlapping future labels across splits.
- Correct calculated angle geometry, POA/power at night, per-unit conversions and energy units; candidate sweep includes both angular limits and current feasible position.
- Forecast lag/horizon alignment across gaps, no future inputs to replay.
- Optimizer holds for negative gain, moves for sufficiently positive gain, respects limits/threshold/cooldown, prefers smaller movement on ties, and safely handles stale or invalid input. Verify high motor cost changes an otherwise beneficial movement decision.
- Forecast/power predictions and saved artifacts can be loaded and invoked consistently. Optional missing radar does not break inference.
- A small deterministic end-to-end smoke replay produces observable decisions and energy accounting with finite numbers.
- A held-out evaluation produces genuine metrics, comparison figures and reproducible logs. Clearly label measured, modeled-weather, simulated and hypothetical results.

## 13. Definition of done for this vacation stage

Deliver a working generic ML prototype with two core ML tasks (irradiance forecasting and orientation-aware power regression), measured-data baselines, a physics-generated candidate-angle dataset, reproducible optimizer and replay, tests, saved trained artifacts and readable documentation. The generic system should operate without campus radar or physical solar hardware and support later substitution of their data and specifications.

Do not claim a final field-validated AI-based solar tracker. The final hardware-specific calibration, radar-assisted forecasting and real-world energy gain remain future tasks. Accuracy in classification terms (e.g., F1) is not appropriate for these regression targets; report regression and energy metrics instead. Every assumption, unit conversion, incomplete data source and limitation must be explicit.
