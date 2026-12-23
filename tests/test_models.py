import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from solar_ml.models import Ridge, load_model, predict, save_model


class ModelTests(unittest.TestCase):
    def test_ridge_round_trip(self):
        x = np.array([[1., 1.], [2., 1.], [3., 1.]])
        y = np.array([10., 20., 30.])
        model = Ridge.fit(x, y, 0)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "regression.json"
            save_model(path, model, {"features": ["varies", "constant"]})
            loaded, metadata = load_model(path)
            np.testing.assert_allclose(predict(loaded, x), y)
            self.assertEqual(metadata["features"], ["varies", "constant"])
