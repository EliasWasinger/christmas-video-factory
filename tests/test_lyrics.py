import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from lyrics import map_segments_to_lines, resolve_lines, song_slug

CATALOG = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}


class SongSlugTests(unittest.TestCase):
    def test_generic_when_empty(self):
        self.assertEqual(song_slug("  "), "generic")

    def test_latin_names_are_ascii_slugs(self):
        self.assertEqual(song_slug("José María"), "jose-maria")

    def test_non_latin_names_are_deterministic(self):
        self.assertEqual(song_slug("王芳"), song_slug("王芳"))
        self.assertTrue(song_slug("王芳").startswith("u"))


class ResolveLinesTests(unittest.TestCase):
    def test_generic_lines_have_no_placeholder(self):
        for entry in CATALOG.values():
            for line in resolve_lines(entry, ""):
                self.assertNotIn("{NAME}", line["native"], entry["id"])
                self.assertNotIn("{NAME}", line["romanized"], entry["id"])

    def test_named_lines_include_name(self):
        lines = resolve_lines(CATALOG["en-US"], "Ana")
        self.assertIn("Ana", lines[2]["native"])

    def test_generic_override_is_used(self):
        self.assertEqual(resolve_lines(CATALOG["en-US"], "")[2]["native"], "Happy birthday, dear friend,")

    def test_singing_entries_define_generic_name_lines(self):
        for entry in CATALOG.values():
            if not entry.get("gemini_singing", {}).get("enabled"):
                continue
            for line in entry["lyrics_lines"]:
                if "{NAME}" in line["native"]:
                    self.assertTrue(line.get("generic_native"), f"{entry['id']} needs generic_native")


class MapSegmentsTests(unittest.TestCase):
    def test_uses_detected_segments_when_counts_match(self):
        segs = [(1.0, 2.0), (2.5, 3.5), (4.0, 5.0), (5.5, 7.0)]
        self.assertEqual(map_segments_to_lines(segs, [1, 1, 1, 1]), segs)

    def test_falls_back_to_proportional_split(self):
        spans = map_segments_to_lines([(1.0, 9.0)], [1, 1, 2])
        self.assertEqual(spans, [(1.0, 3.0), (3.0, 5.0), (5.0, 9.0)])

    def test_raises_without_voice(self):
        with self.assertRaises(ValueError):
            map_segments_to_lines([], [1, 1])


if __name__ == "__main__":
    unittest.main()
