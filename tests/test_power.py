import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from solar_ml.models import Ridge
from solar_ml.power import FEATURES, fit, predict_pu


class PowerTests(unittest.TestCase):
    def test_grouped_benchmark_and_night_mask(self):
        rows = []
        for t in pd.date_range("2024-01-01", periods=8, tz="UTC"):
            for angle, poa in [(-10, 200), (0, 600), (10, 300)]:
                row = dict.fromkeys(FEATURES, 0.)
                row.update(timestamp_utc=t, poa_wm2=poa, tracker_angle_deg=angle, power_pu=poa / 1000)
                rows.append(row)
        frame = pd.DataFrame(rows)
        with patch("solar_ml.power.candidates", side_effect=lambda x, y, _: [("ridge", Ridge.fit(x, y, 0))]):
            name, model, scores, heldout = fit(frame, {"split_fractions": [.25] * 4})
        self.assertEqual(name, "ridge")
        self.assertEqual(len(heldout), 6)
        self.assertAlmostEqual(scores[-1]["mean_angular_regret_pu"], 0)
        np.testing.assert_allclose(predict_pu(frame.assign(solar_zenith_deg=91), model), 0.)
