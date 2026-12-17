import os
import tempfile
import unittest
from unittest.mock import patch

import calibration
from calibration import FloorCalibrator
from lidar_service import BlobTracker, LidarTracker, find_blobs, is_background_free


class LidarTrackingTests(unittest.TestCase):
    def test_find_blobs_groups_feet_and_discards_isolated_returns(self):
        points = [
            (0, 1000),
            (25, 1010),
            (45, 995),
            (700, 1500),
            (725, 1510),
            (5000, 5000),
        ]

        blobs = find_blobs(points)

        self.assertEqual(len(blobs), 2)
        self.assertAlmostEqual(blobs[0][0], 70 / 3)
        self.assertAlmostEqual(blobs[1][0], 712.5)

    def test_tracker_confirms_and_smooths_a_stable_track(self):
        tracker = BlobTracker()
        tracker.update([(0, 1000, 30)], 1.0)
        self.assertEqual(tracker.confirmed(), [])

        tracker.update([(10, 1000, 40)], 1.1)

        confirmed = tracker.confirmed()
        self.assertEqual(len(confirmed), 1)
        self.assertEqual(confirmed[0]["id"], 1)
        self.assertAlmostEqual(confirmed[0]["x"], 5.5)

    def test_background_filter_keeps_nearer_foot_returns(self):
        background = {12: 2400.0}

        self.assertFalse(is_background_free(12, 2400.0, background))
        self.assertFalse(is_background_free(12, 2300.0, background))
        self.assertTrue(is_background_free(12, 2200.0, background))
        self.assertTrue(is_background_free(13, 2400.0, background))

    def test_background_capture_uses_medians_and_persists(self):
        class CalibratorStub:
            background = {}

            def set_background(self, value):
                self.background = value

        tracker = LidarTracker(CalibratorStub())
        tracker.background_capture_frames = 2
        tracker.background_capture = []
        tracker.capture_background_frame([(12, 2000.0), (13, 900.0)])
        tracker.capture_background_frame([(12, 2200.0), (13, 1100.0)])

        self.assertEqual(tracker.calibrator.background, {"12": 2100.0, "13": 1000.0})
        self.assertEqual(tracker.background, {12: 2100.0, 13: 1000.0})
        self.assertFalse(tracker.background_status()["capturing"])

    def test_calibration_background_round_trips(self):
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "calibration.json")
            with patch.object(calibration, "CALIB_FILE", path):
                calibrator = FloorCalibrator()
                calibrator.set_background({"12": 2100.0})
                loaded = FloorCalibrator()

        self.assertEqual(loaded.background, {"12": 2100.0})

if __name__ == "__main__":
    unittest.main()
