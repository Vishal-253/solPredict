import unittest

import numpy as np
import pandas as pd

from solar_ml.data.loaders import IRRADIANCE
from solar_ml.forecasting import CLOCK, features, minute_grid, smart_persistence, targets


class ForecastTests(unittest.TestCase):
    def test_smart_persistence_guards_low_clear_sky(self):
        predictions = smart_persistence(np.array([100., 10., 200.]), np.array([200., 0., 50.]),
                                        np.array([300., 7., 100.]))
        np.testing.assert_allclose(predictions, [150., 10., 150.])
    def test_no_future_features_or_gap_targets(self):
        frame = pd.DataFrame({name: np.arange(50., dtype="float32") for name in IRRADIANCE})
        frame[CLOCK] = pd.date_range("2020-01-01", periods=len(frame), freq="min", tz="UTC")
        frame = frame.drop(22)
        grid = minute_grid(frame)
        x = features(grid)
        self.assertEqual(x.ghi_wm2_lag_5.iloc[20], 15.)
        self.assertEqual(x.ghi_trailing_5.iloc[20], 18.)
        self.assertTrue(x.iloc[23].isna().all())
        blocks = pd.Series(np.where(np.arange(len(grid)) < 44, "train", "test"), index=grid.index)
        y = targets(grid, blocks, 5)
        self.assertEqual(y.ghi_wm2.iloc[15], 20.)
        self.assertTrue(np.isnan(y.ghi_wm2.iloc[20]))
        self.assertTrue(np.isnan(y.ghi_wm2.iloc[40]))
