import unittest

import numpy as np
import pandas as pd

from solar_ml.optimizer import Motor, Policy
from solar_ml.replay import Case, calibrate, replay
from solar_ml.simulation import Geometry


class ReplayTests(unittest.TestCase):
    def test_deterministic_energy_and_no_future_decision_input(self):
        conditions = dict(ghi=500., ghi_change=0., hours=np.array([.25]),
                          physics_persistence=np.array([[10., 30., 20.]]),
                          ml_current=np.array([[10., 30., 20.]]), ml_forecast=np.array([[10., 10., 30.]]),
                          astronomical_angle=10.)
        times = pd.date_range("2024-01-01", periods=12, freq="15min", tz="UTC")
        cases = [Case(time=t, realized_gross_wh=np.array([2.5, 7.5, 5.]), **conditions) for t in times]
        calibration = calibrate(cases[:10], 10., .9)
        settings = (Geometry(0, 180, -10, 10, 10, 1), Motor(.01, .05),
                    Policy(.05, 1., 5., 1., 10., 15, 30, 40.), calibration)
        first, _ = replay(cases[10:], *settings)
        case = Case(time=times[10], realized_gross_wh=np.array([24., 1., 0.]), **conditions)
        second, _ = replay([case, cases[11]], *settings)
        self.assertEqual(first.angle_deg.tolist(), second.angle_deg.tolist())
        self.assertEqual(first.groupby("policy").size().nunique(), 1)
        np.testing.assert_allclose(first.gross_wh - first.motor_wh, first.net_wh)
        chosen = first[first.policy == "ml_forecast_net"].iloc[0]
        self.assertEqual(chosen.angle_deg, 10.)
        self.assertAlmostEqual(chosen.motor_wh, .15)
        self.assertAlmostEqual(chosen.net_wh, 4.85)
        self.assertEqual(first[first.policy == "ml_forecast_robust"].move.sum(), 0)
