"""Validate the Christmas song catalog: required keys, unique ids, public-domain only, lyrics present."""

import json
import sys
from pathlib import Path

REQUIRED_KEYS = {
    "id",
    "language",
    "country",
    "rtl",
    "song_title",
    "english_title",
    "copyright_status",
    "credits",
    "melody_id",
    "lyrics_lines",
    "youtube",
    "gemini_singing",
}


def validate_catalog(path_str: str) -> int:
    data = json.loads(Path(path_str).read_text(encoding="utf-8"))
    if not isinstance(data, list) or not data:
        print("ERROR: Catalog must be a non-empty JSON array.")
        return 1

    errors = 0
    seen_ids = set()
    for idx, entry in enumerate(data):
        entry_id = entry.get("id", f"index-{idx}")
        missing = REQUIRED_KEYS - set(entry.keys())
        if missing:
            print(f"[{entry_id}] Missing keys: {sorted(missing)}")
            errors += 1
        if entry_id in seen_ids:
            print(f"[{entry_id}] Duplicate id")
            errors += 1
        seen_ids.add(entry_id)

        if entry.get("gemini_singing", {}).get("enabled") and entry.get("copyright_status") != "public_domain":
            print(f"[{entry_id}] only public_domain songs may be enabled (got {entry.get('copyright_status')})")
            errors += 1
        lines = entry.get("lyrics_lines", [])
        english = entry.get("youtube", {}).get("hl", "").startswith("en")
        if not lines or any(not line.get("native") or not (line.get("translation") or english) for line in lines):
            print(f"[{entry_id}] every lyric line needs native text and an English translation")
            errors += 1

    if errors == 0:
        print(f"OK: {len(data)} entries validated cleanly.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(validate_catalog(sys.argv[1] if len(sys.argv) > 1 else "data/languages.json"))
