import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from lyrics import resolve_lines  # noqa: E402
from metadata import DIVIDER, build_metadata  # noqa: E402

CATALOG = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}


def meta(lang, name="", short=False):
    entry = CATALOG[lang]
    return build_metadata(entry, name, resolve_lines(entry, name), short=short)


class MetadataTest(unittest.TestCase):
    def test_titles_fit_and_lead_with_native_song(self):
        for lang in CATALOG:
            for short in (False, True):
                for name in ("", "Ana"):
                    m = meta(lang, name, short)
                    self.assertLessEqual(len(m["title"]), 100, (lang, m["title"]))
                    self.assertNotIn("{NAME}", m["title"] + m["description"])
                    if short:
                        self.assertIn("#Shorts", m["title"] + m["description"])
        self.assertTrue(meta("zh-CN")["title"].startswith("祝你生日快乐 · Happy Birthday in Chinese"))

    def test_description_native_first_then_english(self):
        d = meta("es-AR")["description"]
        self.assertTrue(d.startswith("¡Feliz cumple!"))
        self.assertLess(d.index("Que los cumplas feliz,"), d.index(DIVIDER))
        self.assertIn("English translation:\nMay you have a happy one,", d)
        self.assertIn("altered or synthetic", d)
        self.assertNotIn(DIVIDER, meta("en-US")["description"])

    def test_tags_within_youtube_limit(self):
        for lang in CATALOG:
            tags = meta(lang, "Ana")["tags"]
            cost = sum(len(t) + (2 if " " in t else 0) + 1 for t in tags)
            self.assertLessEqual(cost, 500, lang)
            self.assertEqual(len(tags), len({t.lower() for t in tags}), lang)
        self.assertIn("happy birthday in chinese", meta("zh-CN")["tags"])

    def test_localization_and_language(self):
        m = meta("ja-JP")
        self.assertEqual(m["default_language"], "ja")
        self.assertIn("en", m["localizations"])
        self.assertFalse(m["localizations"]["en"]["description"].startswith("お誕生日"))
        self.assertEqual(meta("en-US")["localizations"], {})

    def test_mananitas_generic_has_full_lyrics(self):
        lines = resolve_lines(CATALOG["es-MX"], "")
        self.assertEqual(len(lines), 8)
        self.assertEqual(lines[3]["native"], "te las cantamos a ti.")
        self.assertTrue(all(line["translation"] for line in lines))


if __name__ == "__main__":
    unittest.main()


class NamedVersionsTest(unittest.TestCase):
    def test_every_singing_language_has_popular_names(self):
        for lang, entry in CATALOG.items():
            if entry.get("gemini_singing", {}).get("enabled") and lang != "zh-HK":  # zh-HK: no name data yet
                names = entry.get("popular_names", [])
                self.assertGreaterEqual(len(names), 4, lang)
                self.assertEqual({n["gender"] for n in names}, {"f", "m"}, lang)
                self.assertEqual(len({n["native"] for n in names}), len(names), lang)

    def test_gendered_lines_and_romanized_name(self):
        el = resolve_lines(CATALOG["el-GR"], "Μαρία")
        self.assertIn("Μαρία", el[0]["native"])
        self.assertIn("Maria", el[0]["romanized"])
        self.assertTrue(el[1]["native"].startswith("μεγάλη"))
        self.assertTrue(resolve_lines(CATALOG["el-GR"], "Γιώργο")[1]["native"].startswith("μεγάλος"))
        self.assertIn("chère Emma", resolve_lines(CATALOG["fr-CA"], "Emma")[2]["native"])

    def test_named_metadata_uses_romanized_name(self):
        m = meta("ja-JP", "陽葵")
        self.assertTrue(m["title"].startswith("Happy Birthday Himari · "))
        self.assertIn("陽葵", m["title"])
        self.assertIn("happy birthday himari", [t.lower() for t in m["tags"]])
        d = meta("es-AR", "Valentina")["description"]
        self.assertTrue(d.startswith("🎂 Que los cumplas Valentina"))
        uk = meta("uk-UA", "Олено")  # sung in the vocative, titled with the romanized nominative
        self.assertTrue(uk["title"].startswith("Happy Birthday Olena · "))
