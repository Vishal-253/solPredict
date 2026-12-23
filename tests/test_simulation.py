from importlib.util import find_spec
import unittest

import numpy as np
import pandas as pd

from solar_ml.simulation import Geometry, sweep


class GeometryTests(unittest.TestCase):
    def test_limits_and_current_position(self):
        bounds = Geometry(0, 180, -60, 55, 8, 1)
        result = bounds.candidates(1.5)
        self.assertEqual(result[0], -60)
        self.assertEqual(result[-1], 55)
        self.assertIn(1.5, result)
        with self.assertRaisesRegex(ValueError, "outside"):
            bounds.candidates(60)

    @unittest.skipUnless(find_spec("pvlib"), "pvlib dependency unavailable")
    def test_night_day_geometry_and_power_units(self):
        weather = pd.DataFrame(dict(
            timestamp_utc=pd.to_datetime(["2025-06-15 00:00Z", "2025-06-15 12:00Z"]),
            ghi_wm2=[0., 900.], dni_wm2=[0., 800.], dhi_wm2=[0., 150.], ambient_temp_c=20.,
            wind_speed_ms=2., interval_minutes=60, latitude_deg=0., longitude_deg=0., elevation_m=0.,
        ))
        panel = dict(rated_power_w=100, gamma_pdc=-.004, albedo=.2)
        geometry = Geometry(0, 180, -60, 60, 10, 1)
        frame = sweep(weather, geometry, panel)
        np.testing.assert_allclose(frame.loc[frame.solar_zenith_deg >= 90, "power_w"], 0)
        self.assertAlmostEqual(frame.query("tracker_angle_deg == 0").surface_tilt_deg.iloc[0], 0)
        self.assertGreater(frame.power_w.max(), 0)
        np.testing.assert_allclose(frame.power_w / 100, frame.power_pu)
