import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from accompaniment import (  # noqa: E402
    beat_to_sec_map, best_transposition, detect_key, harmonize, note_to_midi, pc_histogram, plan_backing,
)
from midi_builder import MELODIES  # noqa: E402

HB = [(note_to_midi(n), d) for n, d in MELODIES["happy_birthday_classic"]["notes"]]


class AccompanimentTest(unittest.TestCase):
    def test_note_names(self):
        self.assertEqual(note_to_midi("C4"), 60)
        self.assertEqual(note_to_midi("F#4"), 66)
        self.assertEqual(note_to_midi("Bb4"), 70)

    def test_transposition_found(self):
        sung = pc_histogram([(m + 3, d) for m, d in HB])  # singer three semitones higher
        self.assertEqual(best_transposition(pc_histogram(HB), sung), 3)

    def test_key_and_cadence(self):
        tonic, mode = detect_key(pc_histogram(HB))
        self.assertEqual((tonic, mode), (0, "major"))
        chords = harmonize(HB, tonic, mode, bar=3, pickup=1)
        self.assertEqual(chords[-1][2], 0)  # ends on the tonic
        self.assertAlmostEqual(chords[-1][1], sum(d for _, d in HB))
        self.assertIn(chords[1][2], (0, 7))  # "Happy birthday to you": I or V

    def test_beat_map_per_line(self):
        f = beat_to_sec_map([(0, 6), (6, 12)], [(1.0, 4.0), (5.0, 9.0)], 12)
        self.assertAlmostEqual(f(0), 1.0)
        self.assertAlmostEqual(f(6), 4.0)
        self.assertAlmostEqual(f(9), 7.0)

    def test_plan_known_and_unknown_melody(self):
        sung = pc_histogram(HB)
        spans = [(0.5, 3.0), (3.5, 6.0), (6.5, 9.5), (10.0, 13.0)]
        lead, ev, note = plan_backing({"melody_id": "happy_birthday_classic"}, sung, spans, 4)
        self.assertGreater(lead, 3)
        self.assertTrue(ev["melody"] and ev["pad"] and ev["bass"])
        self.assertTrue(all(t0 >= lead for t0, *_ in ev["keys"]))
        lead2, ev2, note2 = plan_backing({"melody_id": "na_ziseis_traditional"}, sung, spans, 4)
        self.assertIn("no score", note2)
        self.assertTrue(ev2["pad"])


if __name__ == "__main__":
    unittest.main()
