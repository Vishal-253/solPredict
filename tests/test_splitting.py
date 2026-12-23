import unittest

import pandas as pd

from solar_ml.splitting import horizon_mask, split_labels


class SplitTests(unittest.TestCase):
    def test_complete_groups(self):
        groups = pd.Series([0, 0, 1, 1, 2, 2, 3, 3])
        self.assertEqual(split_labels(groups, [.25] * 4).tolist(),
                         ["train"] * 2 + ["validation"] * 2 + ["calibration"] * 2 + ["test"] * 2)

    def test_horizon_purges_boundary_and_missing_timestamp(self):
        times = pd.Series(pd.to_datetime(["2020-01-01 00:00", "2020-01-01 00:05",
                                         "2020-01-01 00:10"], utc=True))
        labels = pd.Series(["train", "train", "validation"])
        self.assertEqual(horizon_mask(times, labels, 5).tolist(), [True, False, False])
