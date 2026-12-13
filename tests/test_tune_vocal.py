import sys
import unittest
from pathlib import Path

try:
    import numpy as np
except ImportError:  # the lightweight validate job has no numpy
    np = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

if np is not None:
    from tune_vocal import HOP, line_notes, note_deviations, target_contour  # noqa: E402


@unittest.skipIf(np is None, "numpy not installed")
class TuneVocalTests(unittest.TestCase):
    NOTES = [(64, 1.0), (64, 1.0), (64, 2.0), (67, 1.0), (60, 1.0), (62, 2.0)]

    def test_line_notes(self):
        self.assertEqual(line_notes(self.NOTES, 4.0, 8.0), [(67, 0.0, 1.0), (60, 1.0, 1.0), (62, 2.0, 2.0)])

    def test_target_contour_scales_to_length(self):
        ln = line_notes(self.NOTES, 0.0, 4.0)
        target, idx, starts = target_contour(ln, 0.5, 4.0)  # 4 beats at 0.5 s, stretched to 4 s
        self.assertEqual(len(target), int(round(4.0 / HOP)))
        self.assertEqual(idx[-1], 2)
        self.assertAlmostEqual(starts[1], 1.0)

    def test_deviation_is_octave_invariant(self):
        ln = line_notes(self.NOTES, 0.0, 4.0)
        target, idx, _ = target_contour(ln, 0.5, 2.0)
        sung = target + 12 + 1.0  # an octave up and one semitone sharp
        voiced = np.ones(len(sung), bool)
        tpos = np.arange(len(sung), dtype=float)
        devs = note_deviations(sung, voiced, tpos, idx, target)
        self.assertTrue(all(abs(d - 1.0) < 1e-6 for d in devs.values()))


if __name__ == "__main__":
    unittest.main()
