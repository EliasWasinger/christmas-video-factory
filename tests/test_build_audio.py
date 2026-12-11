import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from build_audio import _escape_ssml_text


class EscapeSsmlTextTests(unittest.TestCase):
    def test_escapes_xml_markup_characters(self):
        self.assertEqual(_escape_ssml_text("Ana & <Beto>"), "Ana &amp; &lt;Beto&gt;")

    def test_preserves_unicode_and_quotes_in_text(self):
        self.assertEqual(_escape_ssml_text('Ana "día"'), 'Ana "día"')


if __name__ == "__main__":
    unittest.main()
