import json
from pathlib import Path
import unittest

import pandas as pd

from solar_ml.controller import recommend


class ControllerTests(unittest.TestCase):
    def test_future_rows_are_excluded_and_stale_state_is_held(self):
        config = json.loads(Path("config/default.json").read_text())
        issue = pd.Timestamp("2016-10-01T20:00:00Z")
        frame = pd.DataFrame({"timestamp_utc": [issue - pd.Timedelta(minutes=5), issue + pd.Timedelta(minutes=1)],
                              "ghi_wm2": [500., 999.], "dni_wm2": [400., 999.], "dhi_wm2": [100., 999.]})
        result, provenance = recommend(frame, config, issued_at=issue, current_deg=2.5)
        self.assertEqual(result.reason, "stale_or_future_observation")
        self.assertEqual(result.recommended_deg, 2.5)
        self.assertFalse(provenance["radar_available"])
