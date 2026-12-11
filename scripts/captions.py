"""Build SRT subtitle files from lyric timings (original language + English translation)."""

from __future__ import annotations

from pathlib import Path


def _ts(seconds: float) -> str:
    ms = max(0, int(round(seconds * 1000)))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def build_srt(lyrics: list[dict], fields: list[str]) -> str:
    """One cue per lyric line; each requested field that has text becomes a line of the cue."""
    cues = []
    for line in lyrics:
        text_lines = [line[f].strip() for f in fields if line.get(f, "").strip()]
        if not text_lines:
            continue
        cues.append(f"{len(cues) + 1}\n{_ts(line['start'])} --> {_ts(line['end'])}\n" + "\n".join(text_lines) + "\n")
    return "\n".join(cues)


def write_caption_files(entry: dict, lyrics: list[dict], work_dir: Path) -> list[dict]:
    """Write captions and return [{path, language, name}] for upload.

    - Original language track: native text, plus romanization when present (pinyin, rōmaji...).
    - English track: only when the entry provides translations.
    """
    tracks = []
    native = build_srt(lyrics, ["native", "romanized"])
    if native:
        path = work_dir / f"captions_{entry['id']}.srt"
        path.write_text(native, encoding="utf-8")
        tracks.append({"path": str(path), "language": entry["id"], "name": entry["language"]})
    if any(line.get("translation") for line in lyrics):
        english = build_srt(lyrics, ["translation"])
        path = work_dir / "captions_en.srt"
        path.write_text(english, encoding="utf-8")
        tracks.append({"path": str(path), "language": "en", "name": "English (translation)"})
    return tracks
