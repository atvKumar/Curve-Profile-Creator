"""G2 construction-grid checks. Run with ordinary Python; no Blender needed."""
import importlib.util
import math
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location(
    "construction_snap", Path(__file__).resolve().parents[1] / "construction_snap.py")
snap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(snap)


class GridTests(unittest.TestCase):
    def test_positive_negative(self):
        for x, expected in ((0.002, 0), (0.003, 0.005),
                            (-0.002, 0), (-0.003, -0.005)):
            self.assertAlmostEqual(snap.round_increment(x, 0.005), expected)

    def test_half_ties(self):
        self.assertEqual(snap.round_increment(0.125, 0.25), 0.25)
        self.assertEqual(snap.round_increment(-0.125, 0.25), -0.25)

    def test_offset_plane(self):
        p = snap.snap_xy((1.007, -2.006, 9), (1, -2, 3), 0.005)
        for actual, expected in zip(p, (1.005, -2.005, 3)):
            self.assertAlmostEqual(actual, expected)

    def test_invalid(self):
        for spacing in (0, -1, math.inf, math.nan):
            with self.assertRaises(ValueError):
                snap.round_increment(0.1, spacing)


if __name__ == "__main__":
    unittest.main()
