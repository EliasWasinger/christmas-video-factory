import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lyrics import resolve_lines  # noqa: E402
from metadata import DIVIDER, build_metadata  # noqa: E402
from validate_catalog import validate_catalog  # noqa: E402

CATALOG = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}


def meta(lang, variant="", short=False):
    entry = CATALOG[lang]
    return build_metadata(entry, variant, resolve_lines(entry, variant), short)


class ChristmasMetadataTest(unittest.TestCase):
    def test_catalog_is_valid_and_public_domain(self):
        self.assertEqual(validate_catalog(str(ROOT / "data" / "languages.json")), 0)

    def test_titles_fit_and_lead_with_native_song(self):
        for lang, entry in CATALOG.items():
            for variant in ("", "festive"):
                for short in (False, True):
                    m = meta(lang, variant, short)
                    self.assertLessEqual(len(m["title"]), 100, lang)
                    self.assertTrue(m["title"].startswith(entry["song_title"].split("(")[0].strip()), m["title"])
                    if short:
                        self.assertTrue(m["title"].endswith("#Shorts"), m["title"])

    def test_variants_have_distinct_titles(self):
        self.assertNotEqual(meta("de-DE")["title"], meta("de-DE", "festive")["title"])
        self.assertIn("Festive", meta("de-DE", "festive")["title"])

    def test_description_native_first_then_english(self):
        d = meta("it-IT")["description"]
        self.assertTrue(d.startswith("Tu scendi dalle stelle"))
        self.assertIn(DIVIDER, d)
        self.assertLess(d.index("Testo"), d.index("English translation"))
        self.assertIn("Credits:", d)

    def test_english_has_no_translation_block(self):
        d = meta("en-US")["description"]
        self.assertNotIn(DIVIDER, d)

    def test_tags_within_youtube_limit(self):
        for lang in CATALOG:
            tags = meta(lang, "festive", True)["tags"]
            self.assertLessEqual(sum(len(t) + 3 for t in tags), 500, lang)
            self.assertEqual(len({t.lower() for t in tags}), len(tags), lang)

    def test_localization_and_playlist(self):
        m = meta("pl-PL")
        self.assertEqual(m["default_language"], "pl")
        self.assertIn("God Is Born", m["localizations"]["en"]["title"])
        self.assertTrue(m["playlist_title"].startswith("Christmas Songs in"))
        self.assertEqual(meta("en-US")["localizations"], {})


if __name__ == "__main__":
    unittest.main()
