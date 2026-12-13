"""Pick the sung take whose pitch contour best follows the catalog melody.

For every assets/songs/<id>/<slug>.takeN.opus group, compare each take's pYIN contour
with the score in midi_builder.MELODIES (key- and tempo-invariant DTW on semitones),
keep the best as <slug>.opus and delete the other takes.
"""
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path

import librosa
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from accompaniment import note_to_midi  # noqa: E402
from midi_builder import MELODIES  # noqa: E402

POINTS = 240


def score_contour(melody_id: str) -> np.ndarray | None:
    spec = MELODIES.get(melody_id)
    if not spec:
        return None
    notes = [(note_to_midi(n), float(d)) for n, d in spec["notes"] if n != "R"]
    total = sum(d for _, d in notes)
    grid = np.linspace(0, total, POINTS, endpoint=False)
    starts = np.cumsum([0.0] + [d for _, d in notes[:-1]])
    idx = np.searchsorted(starts, grid, side="right") - 1
    return np.array([notes[i][0] for i in idx], dtype=float)


def sung_contour(path: Path) -> np.ndarray:
    y, sr = librosa.load(str(path), sr=16000, mono=True)
    f0, voiced, _ = librosa.pyin(y, fmin=110, fmax=1000, sr=sr, frame_length=1024)
    midi = librosa.hz_to_midi(f0[voiced & ~np.isnan(f0)])
    if len(midi) < 20:
        return np.zeros(POINTS)
    return np.interp(np.linspace(0, len(midi) - 1, POINTS), np.arange(len(midi)), midi)


def distance(a: np.ndarray, b: np.ndarray) -> float:
    a = a - np.median(a)
    b = b - np.median(b)
    best = float("inf")
    for shift in (-12, 0, 12):
        cost, _ = librosa.sequence.dtw(X=a[None, :], Y=(b + shift)[None, :], metric="cityblock",
                                       global_constraints=True, band_rad=0.15)
        best = min(best, float(cost[-1, -1]) / POINTS)
    return best


def main() -> int:
    catalog = {e["id"]: e for e in json.loads((ROOT / "data" / "languages.json").read_text(encoding="utf-8"))}
    groups = defaultdict(list)
    for take in sorted((ROOT / "assets" / "songs").glob("*/*.take*.opus")):
        slug = re.sub(r"\.take\d+$", "", take.stem)
        groups[(take.parent, slug)].append(take)
    for (folder, slug), takes in groups.items():
        ref = score_contour(catalog.get(folder.name, {}).get("melody_id", ""))
        scored = []
        for t in takes:
            d = distance(sung_contour(t), ref) if ref is not None else 0.0
            scored.append((d, t))
            print(f"[takes] {folder.name}/{t.name}: {d:.2f} semitones avg deviation")
        best = min(scored, key=lambda x: x[0])[1]
        target = folder / f"{slug}.opus"
        target.unlink(missing_ok=True)
        best.rename(target)
        keep = os.environ.get("KEEP_ALTS", "false").lower() == "true"
        alt = 2
        for _, t in sorted(scored, key=lambda x: x[0]):
            if not t.exists():
                continue
            if keep:  # the renderer picks the best take per lyric line
                t.rename(folder / f"{slug}.alt{alt}.opus")
                alt += 1
            else:
                t.unlink(missing_ok=True)
        print(f"[takes] {folder.name}/{slug}: kept {best.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
