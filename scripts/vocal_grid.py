"""Align a free-tempo AI vocal to the score's beat grid, and polish its sound.

Gemini sings each lyric line well but drifts in tempo between lines, so a band with
drums cannot follow it. Here every sung line is time-stretched (pitch preserved) into
its exact slot on the score's grid; then the backing can be a real arrangement at a
fixed tempo. Also: a studio vocal chain (EQ, compression, de-essing) plus a synthetic
convolution reverb, which removes most of the dry "robotic" TTS character.
"""

from __future__ import annotations

import math
import subprocess
import wave
from functools import lru_cache
from pathlib import Path

MIN_RATIO, MAX_RATIO = 0.6, 1.6  # stretch limits (target / sung duration)
FILL = 0.9  # share of a line's slot the sung phrase should occupy (rest = breath)


def group_segments(segments: list[tuple[float, float]], weights: list[float]):
    """Partition voiced segments into len(weights) contiguous lines (DP).

    Cost: squared log-ratio between each group's share of the voiced time span and
    the line's share of the beats. Returns None when there are fewer segments than lines.
    """
    n, m = len(weights), len(segments)
    if n == 0 or m < n:
        return None
    total_w = sum(weights)
    span = segments[-1][1] - segments[0][0]
    inf = float("inf")
    cost = [[inf] * (m + 1) for _ in range(n + 1)]
    back = [[0] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(1, n + 1):
        expect = span * weights[i - 1] / total_w
        for j in range(i, m - (n - i) + 1):
            for k in range(i - 1, j):
                if cost[i - 1][k] == inf:
                    continue
                dur = segments[j - 1][1] - segments[k][0]
                c = cost[i - 1][k] + math.log(max(dur, 1e-3) / expect) ** 2
                if c < cost[i][j]:
                    cost[i][j], back[i][j] = c, k
    groups, j = [], m
    for i in range(n, 0, -1):
        k = back[i][j]
        groups.append((segments[k][0], segments[j - 1][1]))
        j = k
    return list(reversed(groups))


def band_bpm(score_bpm: float, total_beats: float, sung_span: float) -> float:
    """Tempo for the band: halfway (geometric) between the score and the singer, so the
    vocal is stretched as little as possible while the song keeps its character."""
    singer = total_beats * 60.0 * FILL / max(sung_span, 1e-3)
    bpm = math.sqrt(score_bpm * singer)
    return max(score_bpm * 0.85, min(score_bpm * 1.35, bpm))


def stretch_ratio(sung: float, slot: float) -> float:
    """Tempo factor for ffmpeg (>1 = faster) so the phrase fills FILL of its slot."""
    target = slot * FILL
    r = target / max(sung, 1e-3)
    r = min(MAX_RATIO, max(MIN_RATIO, r))
    return 1.0 / r


@lru_cache(maxsize=1)
def _has_rubberband() -> bool:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    return " rubberband " in out


def _tempo_filter(factor: float) -> str:
    if _has_rubberband():
        return f"rubberband=tempo={factor:.5f}:pitchq=quality:transients=smooth:formant=preserved"
    return f"atempo={factor:.5f}"


def quantize_vocal(song: Path, groups, slots: list[float], out_wav: Path) -> None:
    """Write out_wav: line i stretched into a slot of slots[i] seconds, back to back."""
    parts = []
    for i, ((s, e), slot) in enumerate(zip(groups, slots)):
        f = stretch_ratio(e - s, slot)
        parts.append(
            f"[0:a]atrim=start={max(0.0, s - 0.04):.3f}:end={e + 0.08:.3f},asetpts=PTS-STARTPTS,"
            f"{_tempo_filter(f)},afade=t=in:d=0.02,apad=whole_dur={slot:.4f},atrim=end={slot:.4f}[p{i}]"
        )
    concat = "".join(f"[p{i}]" for i in range(len(groups))) + f"concat=n={len(groups)}:v=0:a=1[out]"
    graph = ";".join(parts) + ";" + concat
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(song), "-filter_complex", graph,
                    "-map", "[out]", "-ac", "1", "-ar", "44100", str(out_wav)], check=True)


def write_reverb_ir(path: Path, seconds: float = 2.4, decay: float = 0.55, sr: int = 44100) -> None:
    """Synthetic stereo hall impulse response: pre-delay + exponentially decaying,
    progressively darker noise (deterministic, so renders are reproducible)."""
    import numpy as np

    rng = np.random.default_rng(7)
    n = int(seconds * sr)
    t = np.arange(n) / sr
    pre = int(0.022 * sr)
    chans = []
    for _ in range(2):
        noise = rng.standard_normal(n) * np.exp(-t / decay)
        out, y, a0 = np.empty(n), 0.0, 0.55
        for i in range(n):  # one-pole low-pass that closes over time (air absorption)
            a = a0 * math.exp(-t[i] * 1.6)
            y += a * (noise[i] - y)
            out[i] = y
        out = np.concatenate([np.zeros(pre), out])[:n]
        chans.append(out)
    data = np.stack(chans, axis=1)
    data /= np.max(np.abs(data)) + 1e-9
    pcm = (data * 32000 * 0.5).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# Studio chain for a 24 kHz TTS vocal: cut rumble and boxiness, add presence and
# a little air, tame sibilance, even out dynamics.
VOCAL_CHAIN = (
    "highpass=f=95,equalizer=f=320:t=q:w=1.2:g=-3,equalizer=f=2800:t=q:w=1.0:g=2.5,"
    "equalizer=f=7500:t=q:w=1.5:g=1.5,deesser=i=0.35,"
    "acompressor=threshold=0.12:ratio=3:attack=8:release=160:makeup=1.6"
)
