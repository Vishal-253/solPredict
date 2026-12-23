# Held-out results

## Measured PV output

| Dataset | Features | Selected model | Samples | RMSE | MAE |
| --- | --- | --- | ---: | ---: | ---: |
| kaggle_1 | ambient | xgboost | 8,404 | 625.19 | 200.28 |
| kaggle_1 | module | xgboost | 8,404 | 624.51 | 198.26 |
| kaggle_2 | ambient | xgboost | 8,448 | 167.27 | 65.59 |
| kaggle_2 | module | random_forest | 8,448 | 168.29 | 63.28 |
| orientation | weather | ridge_100 | 3,600 | 26.73 | 15.18 |
| orientation | angle | xgboost | 3,600 | 19.98 | 10.67 |
| orientation | angle_and_tilt | xgboost | 3,600 | 19.13 | 10.17 |

Errors use native source output units. Plants were fitted separately. The orientation test covers ordinal hours 6361–7080. Adding incidence-angle cosine and verified fixed panel tilt reduced test RMSE by 28.4% relative to the weather-only benchmark. Simultaneous module temperature is available to the Kaggle sensor benchmark, with no evidence it is available for prospective candidate angles. Geometry and irradiance metadata remain insufficient for direct transfer from the angle-sweep model to measured panels.

## Folsom short-horizon forecasts

| Horizon | Selected GHI | GHI persistence | GHI smart persistence | Selected DNI | Selected DHI | Test samples per target |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 5 min | 32.16 | 36.32 | 35.75 | 63.69 | 10.77 | 155,995 |
| 10 min | 36.75 | 44.01 | 42.16 | 74.17 | 14.98 | 155,990 |
| 15 min | 39.24 | 49.17 | 45.59 | 80.64 | 17.59 | 155,985 |

RMSE is in W/m². Folsom test cases span September 14 to December 31, 2016 UTC. Each fit used 150,000 samples evenly spaced across the eligible training block. The test uses all eligible cases. GHI XGBoost cut RMSE by 11.5%, 16.5%, and 20.2% against persistence at 5, 10, and 15 minutes. Smart persistence performed particularly poorly for DHI, where a componentwise clear-sky ratio is a weak proxy for changing cloud conditions. See the score tables for daylight, ramp events, bias, R², and interval coverage by horizon, component, and current GHI regime.
Nominal 90% forecast intervals had actual coverage ranging from 60.0% to 94.3% across component, horizon and current irradiance regimes. The Folsom closure diagnostic flagged 5 of 1,551,702 complete records at the configured threshold. The training set retains these records as source measurements.

## Open-Meteo angle sweeps and power surrogate

The sweep used 83,952 modeled weather hours and 25 candidate rotations per hour, producing 2,098,800 rows. The midpoint closure check flagged no weather hours at the configured threshold. Night power was zero and the reported per-unit power agreed with watts divided by the assumed 100 W rating.

At a stride of three complete sweeps, the selected Random Forest achieved 0.000426 per-unit RMSE on 70,000 held-out candidate rows, equivalent to about 0.043 W at the assumed rating. Mean angle-selection regret was 0.000007 per unit. The 90% sweep-max residual calibration yielded 98.8% marginal power interval coverage. Computed POA and cell temperature are direct physical inputs used to produce the same PVWatts labels, so these accuracy scores measure approximation to the simulator. The PVWatts reference exactly reproduces its labels by construction. Feature importance is descriptive and does not establish causal influence.

## Held-out policy replay

The replay selected 12 UTC days across the calibration block and 12 across the test block. The common test replay contains 1,087 valid 15-minute windows (271.75 covered hours). The 100 W module and the tracker geometry, motor cost and stationary consumption assumptions are simulation settings. Folsom irradiance is measured. Realized power is simulated with constant assumed ambient temperature and wind, and the power surrogate was trained on a different weather site.

| Policy | Net Wh | Moves | Moves that failed to repay their cost |
| --- | ---: | ---: | ---: |
| Fixed horizontal | 3,460.13 | 0 | 0 |
| Astronomical | 4,533.49 | 254 | 113 |
| Physics plus persistence and net optimization | 4,556.71 | 99 | 6 |
| ML current-weather max power | 4,556.31 | 224 | 77 |
| ML current-weather net optimization | 4,545.26 | 104 | 7 |
| ML forecast and net optimization | 4,568.52 | 96 | 6 |
| ML forecast with paired uncertainty and adaptive reevaluation | 4,327.50 | 35 | 3 |

The forecast net policy gained 35.03 Wh (+0.77%) relative to astronomical tracking and 11.81 Wh (+0.26%) relative to physics with persistence. The robust variant made 61 fewer moves than its forecast-only counterpart and gave up 241.02 Wh of net generation. Paired energy error coverage was 87.2% on 439 eligible cases against a nominal 90%, with a 1.46 Wh penalty from 638 calibration cases. The results show a movement-versus-energy tradeoff under these assumptions. They offer no measured field-savings estimate.

The forecast net policy stayed ahead of the physics persistence comparator in the half-cost and double-cost reruns. Varying the movement margin from half to double of its default produced 109 versus 80 movements in the forecast net policy. Scaling the forecasted power by 0.8 and 1.2 produced 87 and 104 movements. The paired daily, sensitivity, decision and candidate logs accompany the aggregate results.

## Verification and limits

All 18 tests passed with the installed dependencies. Real-data checks verified sweep size, night zeros, per-unit conversion, sweep grouping, common replay windows, safe angle bounds, finite outputs, and gross-minus-motor energy accounting. A separate callable-controller smoke test loaded the trained models and replay calibration and returned 25 candidate scores with a finite decision. The replay tests a configured representative subset of days. The README explains how to select every eligible day.

Real campus coordinates, compatible radar measurements, a calibrated tracker geometry, measured motor consumption, and actual candidate-angle PV observations remain future inputs. The public measured data does not establish hardware-specific tracking gains.
