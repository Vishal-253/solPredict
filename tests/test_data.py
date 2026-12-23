import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import pandas as pd

from solar_ml.data.audit import inventory
from solar_ml.data.loaders import load_folsom, load_kaggle, load_open_meteo, load_orientation

RAW = Path("dataset")


@unittest.skipUnless((RAW / "PV_Data.xlsx").exists(), "project data unavailable")
class ActualDataTests(unittest.TestCase):
    def test_orientation_pairing(self):
        frame = load_orientation(RAW / "PV_Data.xlsx")
        self.assertEqual(len(frame), 35400)
        self.assertTrue(frame.groupby("ordinal_hour").size().eq(5).all())
        self.assertEqual(frame.query("workbook_row == 9 and panel_id == 'PV-3'").power_native.item(), 14)
        self.assertNotIn("timestamp_utc", frame)

    def test_plant_join(self):
        frame, audit = load_kaggle(RAW / "Plant_1_Generation_Data.csv", RAW / "Plant_1_Weather_Sensor_Data.csv")
        self.assertEqual(len(frame), audit["generation_rows"])
        self.assertFalse(frame.duplicated(["site_id", "timestamp_local", "inverter_id"]).any())
        matched = frame.dropna(subset=["weather_sensor_ids"])
        self.assertTrue(matched.inverter_id.ne(matched.weather_sensor_ids).all())

    def test_weather_time_and_units(self):
        frame = load_open_meteo(next(RAW.glob("open-meteo*.csv")))
        self.assertEqual(frame.timestamp_utc.iloc[0], pd.Timestamp("2017-05-26T00:00:00Z"))
        self.assertAlmostEqual(frame.wind_speed_ms.iloc[0], 2.5 / 3.6)
        self.assertEqual(frame.latitude_deg.iloc[0], 27.38137)
        self.assertEqual(frame.interval_minutes.iloc[0], 60)

    def test_folsom_quality(self):
        frame = load_folsom(RAW / "Folsom_irradiance.csv")
        self.assertEqual(str(frame.timestamp_utc.dt.tz), "UTC")
        self.assertEqual(frame.dhi_wm2.isna().sum(), 618)


class ArchiveTests(unittest.TestCase):
    def test_reject_path_traversal(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            raw = root / "dataset"
            raw.mkdir()
            with ZipFile(raw / "bad.zip", "w") as archive:
                archive.writestr("../escaped.csv", "unsafe")
            with self.assertRaisesRegex(ValueError, "Unsafe archive"):
                list(inventory(raw, root / "extracted"))
