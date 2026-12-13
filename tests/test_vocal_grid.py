import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from accompaniment import plan_band  # noqa: E402
from vocal_grid import FILL, band_bpm, group_segments, stretch_ratio  # noqa: E402

CATALOG = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}


class GroupSegmentsTests(unittest.TestCase):
    def test_breaths_inside_lines_are_merged(self):
        # 3 lines of equal length; line 2 has a breath in the middle
        segs = [(0.0, 3.8), (4.2, 6.0), (6.2, 8.0), (8.4, 12.2)]
        self.assertEqual(group_segments(segs, [4, 4, 4]), [(0.0, 3.8), (4.2, 8.0), (8.4, 12.2)])

    def test_too_few_segments(self):
        self.assertIsNone(group_segments([(0.0, 5.0)], [4, 4]))

    def test_one_to_one(self):
        segs = [(0.0, 1.0), (1.5, 3.0)]
        self.assertEqual(group_segments(segs, [2, 3]), segs)


class StretchTests(unittest.TestCase):
    def test_fills_slot(self):
        self.assertAlmostEqual(1.0 / stretch_ratio(4.0, 5.0) * 4.0, 5.0 * FILL, places=6)

    def test_clamped(self):
        self.assertAlmostEqual(stretch_ratio(1.0, 100.0), 1 / 1.6)
        self.assertAlmostEqual(stretch_ratio(100.0, 1.0), 1 / 0.6)


class BandBpmTests(unittest.TestCase):
    def test_between_score_and_singer(self):
        bpm = band_bpm(116, 128, 39.6)  # Gemini sang Jingle Bells much faster
        self.assertGreater(bpm, 116)
        self.assertLessEqual(bpm, 116 * 1.35)


class PlanBandTests(unittest.TestCase):
    def test_jingle_bells_band(self):
        entry = CATALOG["en-US"]
        hist = [0.0] * 12
        for pc in (7, 11, 2, 0, 4, 9):  # G major
            hist[pc] = 10.0
        lead, ev, note, programs, line_secs, score = plan_band(entry, hist, len(entry["lyrics_lines"]))
        self.assertIn("festive", note)
        self.assertIn("major", note)
        self.assertGreater(len(ev["drums"]), 100)
        self.assertEqual(len(line_secs), len(entry["lyrics_lines"]))
        self.assertGreater(lead, 4.0)
        self.assertIn(9, [ch for ch, _ in programs.values()])


if __name__ == "__main__":
    unittest.main()
