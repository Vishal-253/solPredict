# Dataset audit

Raw directory: /home/roodie/Projects/solPredict/dataset

| File | Rows | Time bounds | Cadence | Duplicate rows | Duplicate keys | Gaps |
| --- | ---: | --- | --- | ---: | ---: | ---: |
| Folsom_irradiance.csv | 1552320 | 2014-01-02 08:00:00+00:00 → 2016-12-31 07:59:00+00:00 | 0 days 00:01:00 | 0 | 0 | 5 |
| PV_Data.xlsx | 7080 | 0 days 01:00:00 → 295 days 00:00:00 | 0 days 01:00:00 | 0 | 0 | 0 |
| Plant_1_Generation_Data.csv | 68778 | 2020-05-15 00:00:00 → 2020-06-17 23:45:00 | 0 days 00:15:00 | 0 | 0 | 9 |
| Plant_1_Weather_Sensor_Data.csv | 3182 | 2020-05-15 00:00:00 → 2020-06-17 23:45:00 | 0 days 00:15:00 | 0 | 0 | 8 |
| Plant_2_Generation_Data.csv | 67698 | 2020-05-15 00:00:00 → 2020-06-17 23:45:00 | 0 days 00:15:00 | 0 | 0 | 5 |
| Plant_2_Weather_Sensor_Data.csv | 3259 | 2020-05-15 00:00:00 → 2020-06-17 23:45:00 | 0 days 00:15:00 | 0 | 0 | 5 |
| open-meteo-27.38N88.39E1919m.csv | 83952 | 2017-05-26 00:00:00 → 2026-12-22 23:00:00 | 0 days 01:00:00 | 0 | 0 | 0 |

Orientation bounds are ordinal hour offsets. Kaggle bounds use unresolved local clock labels.

The manifest records actual fields, dtypes, samples, numeric ranges and missingness.

## orientation

Radiation W/m² with field plane unresolved; W versus Wh target unresolved; 300 W panels documented in associated paper. License metadata: CC BY 4.0. [Publisher](https://doi.org/10.5281/zenodo.19245713)

## folsom

UTC; GHI, DNI and DHI in W/m²; publisher quality-controlled, no CSV flag column. License metadata: CC BY (registry). [Publisher](https://doi.org/10.5281/zenodo.2826939)

## kaggle

Native power and irradiation scales retained; zone, coordinates and rating unverified. License metadata: Publisher metadata lists copyright-authors. [Publisher](https://www.kaggle.com/datasets/anikannal/solar-power-generation-data)

## open_meteo

Regional modeled fields; irradiance W/m² averaged over preceding hour; source wind km/h. License metadata: CC BY 4.0. [Publisher](https://open-meteo.com/en/docs/historical-weather-api)

The orientation workbook has headerless DATA and a DATA DESCRIPTION sheet. The year, timezone, and row-aligned azimuth schedule are unavailable. The paper gives fixed panel tilts of 30°, 60°, 45°, 30°, and 15°, a fixed 180° azimuth for PV-1, and the study site at 38.029947°N, 32.505357°E. The paper reports errors in Wh, while the release describes W or Wh. The field labeled Dewpoint is excluded from modeling pending reconciliation with its observed range. [Associated paper](https://peerj.com/articles/cs-4068/)

Open-Meteo coordinates identify an exported grid location. There are no campus records, standalone README, auxiliary Folsom inputs, or prototype hardware measurements in this folder.
