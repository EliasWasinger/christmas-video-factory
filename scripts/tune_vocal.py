"""Gentle, Melodyne-style correction of an AI-sung line towards the score.

Gemini improvises the tune (about 2 semitones average deviation) and its own syllable
rhythm. For every lyric line we:
  1. track the sung pitch (Praat, 10 ms),
  2. DTW-align the sung contour to the line's score notes laid out on the target grid,
  3. move each sung note part of the way to the score pitch (median per note, so the
     vibrato and expression inside the note survive) and warp the timing part of the
     way to the score rhythm,
  4. resynthesise with PSOLA (Praat overlap-add), which keeps the formants.
Partial correction (not 100%) keeps it human; hard auto-tune sounds robotic.
"""

from __future__ import annotations

import math

import numpy as np

HOP = 0.01
PITCH_FLOOR, PITCH_CEIL = 75.0, 900.0
PITCH_AMOUNT = 0.8   # share of each note's deviation that is corrected
TIME_AMOUNT = 0.7    # share of the score rhythm imposed (rest: the singer's own timing)
DEADBAND = 0.2       # semitones; smaller deviations are left untouched


def hz_to_midi(f):
    return 69.0 + 12.0 * np.log2(np.maximum(f, 1e-6) / 440.0)


def midi_to_hz(m):
    return 440.0 * 2.0 ** ((m - 69.0) / 12.0)


def line_notes(notes: list[tuple[int, float]], b0: float, b1: float) -> list[tuple[int, float, float]]:
    """(midi, start_beat_from_line_start, beats) for score notes starting in [b0, b1)."""
    out, c = [], 0.0
    for m, d in notes:
        if b0 - 1e-6 <= c < b1 - 1e-6:
            out.append((m, c - b0, d))
        c += d
    return out


def target_contour(lnotes, spb: float, length: float):
    """Per-frame score pitch and note index over the target timeline of `length` seconds."""
    total_beats = sum(d for _, _, d in lnotes) or 1.0
    scale = length / (total_beats * spb)
    starts = np.array([s * spb * scale for _, s, _ in lnotes])
    n = max(1, int(round(length / HOP)))
    t = np.arange(n) * HOP
    idx = np.clip(np.searchsorted(starts, t, side="right") - 1, 0, len(lnotes) - 1)
    return np.array([lnotes[i][0] for i in idx], dtype=float), idx, starts


def align(sung: np.ndarray, voiced: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Target-frame position for every sung frame (DTW on semitones, octave-normalised)."""
    import librosa

    s = sung.copy()
    if voiced.any():
        off = 12.0 * round((np.median(s[voiced]) - np.median(target)) / 12.0)
        target = target + off
    cost = np.minimum(np.abs(s[:, None] - target[None, :]), 7.0)
    cost[~voiced, :] = 1.0
    _, wp = librosa.sequence.dtw(C=cost, global_constraints=True, band_rad=0.3)
    wp = wp[::-1]
    pos = np.zeros(len(s))
    for i in range(len(s)):
        js = wp[wp[:, 0] == i, 1]
        pos[i] = js.mean() if len(js) else (pos[i - 1] if i else 0.0)
    k = 5
    pos = np.convolve(np.pad(pos, (k, k), mode="edge"), np.ones(2 * k + 1) / (2 * k + 1), mode="valid")
    return np.maximum.accumulate(pos)


def note_deviations(sung, voiced, tpos, idx, target):
    """Median deviation (semitones) of the sung frames from their score note, per note."""
    devs = {}
    if not voiced.any():
        return devs
    off = 12.0 * round((np.median(sung[voiced]) - np.median(target)) / 12.0)
    frame_note = idx[np.clip(np.round(tpos).astype(int), 0, len(idx) - 1)]
    for n in np.unique(frame_note[voiced]):
        sel = voiced & (frame_note == n)
        score = target[np.argmax(idx == n)] + off
        devs[int(n)] = float(np.median(sung[sel] - score))
    return devs


def tune_line(sound, lnotes, spb: float, length: float):
    """Correct one sung line (parselmouth.Sound). Returns (Sound, mean |deviation| before)."""
    import parselmouth
    from parselmouth.praat import call

    pitch = sound.to_pitch_ac(time_step=HOP, pitch_floor=PITCH_FLOOR, pitch_ceiling=PITCH_CEIL)
    f0 = pitch.selected_array["frequency"]
    times = pitch.xs()
    voiced = f0 > 0
    sung = np.where(voiced, hz_to_midi(np.where(voiced, f0, 440.0)), 0.0)
    target, idx, _ = target_contour(lnotes, spb, length)
    tpos = align(sung, voiced, target)
    devs = note_deviations(sung, voiced, tpos, idx, target)
    before = float(np.mean([abs(d) for d in devs.values()])) if devs else 9.0

    manip = call(sound, "To Manipulation", HOP, PITCH_FLOOR, PITCH_CEIL)
    pt = call("Create PitchTier", "tuned", sound.xmin, sound.xmax)
    frame_note = idx[np.clip(np.round(tpos).astype(int), 0, len(idx) - 1)]
    for i in np.flatnonzero(voiced):
        d = devs.get(int(frame_note[i]), 0.0)
        corr = PITCH_AMOUNT * d if abs(d) > DEADBAND else 0.0
        call(pt, "Add point", float(times[i]), float(midi_to_hz(sung[i] - corr)))
    call([manip, pt], "Replace pitch tier")

    # timing: blend the singer's (linear) timeline with the DTW score timeline
    n = len(times)
    lin = np.linspace(0.0, length, n)
    tt = (1.0 - TIME_AMOUNT) * lin + TIME_AMOUNT * (tpos * HOP)
    dt = call("Create DurationTier", "warp", sound.xmin, sound.xmax)
    step = 5
    for i in range(0, max(1, n - step), step):
        ds = times[min(n - 1, i + step)] - times[i]
        if ds <= 0:
            continue
        slope = (tt[min(n - 1, i + step)] - tt[i]) / ds
        call(dt, "Add point", float((times[i] + times[min(n - 1, i + step)]) / 2), float(min(3.0, max(0.33, slope))))
    call([manip, dt], "Replace duration tier")
    out = call(manip, "Get resynthesis (overlap-add)")
    return out, before


def measure(sound, lnotes, spb: float, length: float) -> float:
    """Mean |deviation| (semitones) of a sung line from its score notes."""
    pitch = sound.to_pitch_ac(time_step=HOP, pitch_floor=PITCH_FLOOR, pitch_ceiling=PITCH_CEIL)
    f0 = pitch.selected_array["frequency"]
    voiced = f0 > 0
    sung = np.where(voiced, hz_to_midi(np.where(voiced, f0, 440.0)), 0.0)
    target, idx, _ = target_contour(lnotes, spb, length)
    devs = note_deviations(sung, voiced, align(sung, voiced, target), idx, target)
    return float(np.mean([abs(d) for d in devs.values()])) if devs else 9.0


def place(sounds_and_starts, total: float, sr: int) -> np.ndarray:
    """Mix (Sound, start_sec, max_len) into one mono buffer of `total` seconds."""
    buf = np.zeros(int(math.ceil(total * sr)) + 1)
    for snd, start, max_len in sounds_and_starts:
        y = snd.values[0]
        if snd.sampling_frequency != sr:
            import librosa
            y = librosa.resample(y, orig_sr=snd.sampling_frequency, target_sr=sr)
        y = y[: int(max_len * sr)]
        fade = min(len(y), int(0.03 * sr))
        if fade:
            y[-fade:] *= np.linspace(1.0, 0.0, fade)
        a = int(start * sr)
        buf[a:a + len(y)] += y[: max(0, len(buf) - a)]
    return buf
