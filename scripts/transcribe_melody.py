"""Transcribe a cached sung track into a MELODIES entry (note names + beats).

Used when no trusted public-domain score exists: the backing then follows exactly
what the vocal sings. Usage: python scripts/transcribe_melody.py <lang_id> [slug]
Prints a Python dict ready for midi_builder.MELODIES plus per-line beat counts.
"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
NAMES = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def midi_name(m: int) -> str:
    return f"{NAMES[m % 12]}{m // 12 - 1}"


def notes_from_f0(f0, voiced, hop_s, min_len=0.09):
    midi = np.where(voiced, np.round(librosa.hz_to_midi(np.nan_to_num(f0, nan=1.0))), -1).astype(int)
    notes, start, cur = [], 0, midi[0]
    for i in range(1, len(midi) + 1):
        if i == len(midi) or midi[i] != cur:
            if cur >= 0:
                notes.append([cur, start * hop_s, i * hop_s])
            if i < len(midi):
                start, cur = i, midi[i]
    # drop blips: merge short notes into the previous note if adjacent
    clean = []
    for n in notes:
        if n[2] - n[1] < min_len and clean and n[1] - clean[-1][2] < 0.05:
            clean[-1][2] = n[2]
        elif n[2] - n[1] >= min_len:
            if clean and clean[-1][0] == n[0] and n[1] - clean[-1][2] < 0.06:
                clean[-1][2] = n[2]
            else:
                clean.append(n)
    return clean


def quantize(notes):
    iois = [b[1] - a[1] for a, b in zip(notes, notes[1:])] + [notes[-1][2] - notes[-1][1]]
    best = None
    for beat in np.arange(0.30, 1.0, 0.005):
        q = [max(0.5, round(x / beat * 2) / 2) for x in iois]
        err = sum(abs(x / beat - y) for x, y in zip(iois, q))
        if best is None or err < best[0]:
            best = (err, beat, q)
    return best[1], best[2]


def main():
    lang = sys.argv[1]
    slug = sys.argv[2] if len(sys.argv) > 2 else "generic"
    base = ROOT / "assets" / "songs" / lang / slug
    src = next(p for p in (base.with_suffix(".opus"), base.with_suffix(".wav")) if p.exists())
    with tempfile.TemporaryDirectory() as td:
        wav = Path(td) / "v.wav"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1", "-ar", "22050", str(wav)], check=True)
        y, sr = librosa.load(str(wav), sr=22050)
    hop = 256
    f0, voiced, _ = librosa.pyin(y, sr=sr, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C6"), hop_length=hop)
    notes = notes_from_f0(f0, voiced, hop / sr)
    beat, q = quantize(notes)
    # phrase breaks = gaps > 0.35 s
    lines, cur = [], 0.0
    for i, n in enumerate(notes):
        cur += q[i]
        if i == len(notes) - 1 or notes[i + 1][1] - n[2] > 0.35:
            lines.append(cur)
            cur = 0.0
    entry = {"bpm": round(60 / beat), "notes": [(midi_name(n[0]), d) for n, d in zip(notes, q)]}
    print(json.dumps({"lang": lang, "source": str(src.relative_to(ROOT)), "line_beats": lines,
                      "total_beats": sum(q), "entry": entry}, ensure_ascii=False))
    for (m, s, e), d in zip(notes, q):
        print(f"{s:7.2f}-{e:6.2f}  {midi_name(m):4s} {d}")


if __name__ == "__main__":
    main()
