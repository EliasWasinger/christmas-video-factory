"""Shared lyric helpers: resolve generic vs. named lyric lines and map sung audio to lines."""

from __future__ import annotations

import re
import unicodedata

GENERIC_SLUG = "generic"


def song_slug(name: str) -> str:
    """File-safe slug for a cached sung track ("generic" when no name is given)."""
    if not name.strip():
        return GENERIC_SLUG
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")
    if not slug:
        # Non-Latin names (e.g. 王芳): fall back to code points so the slug stays deterministic.
        slug = "u" + "-".join(f"{ord(c):x}" for c in name.strip())
    return slug


def name_info(entry: dict, name: str) -> dict:
    """Romanized form and gender of a name from the entry's popular_names (falls back to the name itself)."""
    for item in entry.get("popular_names", []):
        if item["native"] == name:
            return {"native": name, "romanized": item.get("romanized") or name, "gender": item.get("gender", "")}
    return {"native": name, "romanized": name, "gender": ""}


def resolve_lines(entry: dict, name: str) -> list[dict]:
    """Return lyric lines with {NAME} filled in, or the generic variant when name is empty."""
    resolved = []
    info = name_info(entry, name) if name.strip() else None
    female = bool(info and info["gender"] == "f")
    for line in entry["lyrics_lines"]:
        if info:
            native_tpl = line.get("native_female") if female and line.get("native_female") else line["native"]
            roman_tpl = line.get("romanized_female") if female and line.get("romanized_female") else line.get("romanized", "")
            native = native_tpl.replace("{NAME}", info["native"])
            romanized = roman_tpl.replace("{NAME}", info["romanized"])
        else:
            native = line.get("generic_native") or _strip_name(line["native"])
            romanized = line.get("generic_romanized") or _strip_name(line.get("romanized", ""))
        resolved.append({
            "native": native,
            "romanized": romanized,
            "translation": line.get("translation", ""),
            "beats": line.get("beats", 6),
        })
    return resolved


def _strip_name(text: str) -> str:
    text = text.replace("{NAME}", "")
    text = re.sub(r"\s+([,.!?，。！、])", r"\1", text)
    text = re.sub(r"([,，、])\s*([,，、.!?。！])", r"\2", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def map_segments_to_lines(segments: list[tuple[float, float]], weights: list[float]) -> list[tuple[float, float]]:
    """Assign one (start, end) span per lyric line.

    segments: voiced spans detected in the sung audio, in order.
    weights: relative length of each line (e.g. character or beat count).
    If the detector found exactly one span per line, use them; otherwise split the
    overall voiced range proportionally to the weights.
    """
    n = len(weights)
    if n == 0:
        return []
    if len(segments) == n:
        return [(round(s, 3), round(e, 3)) for s, e in segments]
    if not segments:
        raise ValueError("No voiced audio detected")
    start, end = segments[0][0], segments[-1][1]
    total = sum(weights) or n
    spans, cursor = [], start
    for w in weights:
        dur = (end - start) * (w / total)
        spans.append((round(cursor, 3), round(cursor + dur, 3)))
        cursor += dur
    return spans
