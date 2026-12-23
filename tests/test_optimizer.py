import unittest
from datetime import datetime, timedelta, timezone

import numpy as np

from solar_ml.data.radar import NoRadar
from solar_ml.optimizer import Motor, Policy, choose
from solar_ml.simulation import Geometry
from solar_ml.uncertainty import PairedEnergyCalibration


class ControlTests(unittest.TestCase):
    now = datetime(2025, 1, 1, 12, tzinfo=timezone.utc)

    def decision(self, **overrides):
        params = dict(issued_at=self.now, observation_time=self.now, ghi=500., ghi_change=10.,
                      current=0., last_move=None, geometry=Geometry(0, 180, -10, 20, 10, 1),
                      motor=Motor(.01, .02), policy=Policy(.1, 1., 20., 5., 20., 5, 15, 40.),
                      hours=[.25], power=[[15., 10., 11., 15.4]])
        return choose(**(params | overrides))

    def test_move_prefers_smaller_rotation_on_ties(self):
        result = self.decision()
        self.assertTrue(result.move)
        self.assertEqual(result.recommended_deg, -10.)
        self.assertAlmostEqual(result.summary()["selected_net_wh"], 3.63)
        self.assertAlmostEqual(result.summary()["stay_net_wh"], 2.5)

    def test_hold_safety_and_motor(self):
        self.assertEqual(self.decision(power=[[1., 10., 1., 1.]]).reason, "insufficient_gain")
        self.assertFalse(self.decision(motor=Motor(10, 1)).move)
        self.assertEqual(self.decision(ghi=0).reason, "low_light")
        self.assertEqual(self.decision(last_move=self.now).reason, "cooldown")
        self.assertEqual(self.decision(observation_time=self.now - timedelta(minutes=6)).reason,
                         "stale_or_future_observation")
        self.assertEqual(self.decision(power=[[np.nan] * 4]).reason, "invalid_inputs")
        self.assertEqual(self.decision(penalty_wh=None, require_uncertainty=True).reason, "unavailable_uncertainty")
        self.assertEqual(self.decision(ghi_change=60).reevaluate_minutes, 5)
        with self.assertRaisesRegex(ValueError, "outside"):
            self.decision(current=30)

    def test_calibration_and_missing_radar(self):
        calibration = PairedEnergyCalibration.fit(np.arange(19) / 10, np.arange(19) + 50, .9)
        self.assertAlmostEqual(calibration.penalty(55), 1.7)
        self.assertIsNone(calibration.penalty(20))
        self.assertFalse(NoRadar().latest(self.now).available)
