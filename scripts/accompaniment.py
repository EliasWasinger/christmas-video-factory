"""Generated instrumental backing for cached a cappella sung tracks.

The Gemini vocal has no fixed key or tempo, so the backing follows it instead of the
other way round:
  1. pYIN reads the singer's pitch classes; the transposition that best matches the
     country's melody (midi_builder.MELODIES) gives the key actually sung.
  2. The melody is harmonised automatically (diatonic triads per bar).
  3. Under the voice only sustained chords play, stretched per lyric line onto the
     detected sung phrases, so small timing drift never clashes with the melody.
  4. The recognisable tune is played as an instrumental intro (first phrases) and
     outro (last phrase) at the melody's own tempo, in the singer's key.
Everything is synthesised (FluidSynth + free GM SoundFont): no third-party recording,
so no Content ID claims. Melodies are traditional / public domain.
"""

from __future__ import annotations

import math
import re
import struct
import subprocess
from pathlib import Path

from midi_builder import MELODIES

TPQ = 480
TICKS_PER_SEC = TPQ * 2  # tempo fixed at 120 bpm, so 1 s = 2 beats

MAJOR_PROFILE = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
MINOR_PROFILE = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
MAJOR_TRIADS = [(0, (0, 4, 7)), (5, (5, 9, 0)), (7, (7, 11, 2)), (9, (9, 0, 4)), (2, (2, 5, 9))]
MINOR_TRIADS = [(0, (0, 3, 7)), (5, (5, 8, 0)), (7, (7, 11, 2)), (8, (8, 0, 3)), (3, (3, 7, 10))]

# Bar length / pickup per melody (beats). Default: 2-beat harmonic rhythm, no pickup.
METER = {"happy_birthday_classic": (3, 1), "parabens_traditional": (3, 1), "silent_night": (3, 0), "jingle_bells": (4, 0), "il_est_ne": (2, 0), "tu_scendi": (3, 0.5), "bog_sie_rodzi": (3, 0), "campana_sobre_campana": (2, 0)}

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def note_to_midi(name: str) -> int:
    m = re.fullmatch(r"([A-G])([#b]?)(-?\d)", name)
    if not m:
        raise ValueError(f"Bad note name {name}")
    pc = _PC[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]
    return 12 * (int(m.group(3)) + 1) + pc


# ---------------------------------------------------------------------------
# Pure music logic (unit-tested)
# ---------------------------------------------------------------------------

def pc_histogram(notes: list[tuple[int, float]]) -> list[float]:
    h = [0.0] * 12
    for midi, dur in notes:
        h[midi % 12] += dur
    return h


def best_transposition(score_hist: list[float], sung_hist: list[float]) -> int:
    """Semitones (0..11) to add to the score so its pitch classes match the singer's."""
    def score(t):
        return sum(score_hist[pc] * sung_hist[(pc + t) % 12] for pc in range(12))
    return max(range(12), key=score)


def detect_key(hist: list[float]) -> tuple[int, str]:
    best = (-1e9, 0, "major")
    for mode, prof in (("major", MAJOR_PROFILE), ("minor", MINOR_PROFILE)):
        for tonic in range(12):
            s = sum(hist[(tonic + i) % 12] * prof[i] for i in range(12))
            if s > best[0]:
                best = (s, tonic, mode)
    return best[1], best[2]


def score_key(notes: list[tuple[int, float]], spec: dict) -> tuple[int, str]:
    """Carols end on the tonic; mode comes from the score spec (default major).
    Profile-based detection misreads melodies that dwell on the third (e.g. Jingle Bells)."""
    return notes[-1][0] % 12, spec.get("mode", "major")


def harmonize(notes: list[tuple[int, float]], tonic: int, mode: str, bar: float = 2.0, pickup: float = 0.0):
    """Return [(start_beat, end_beat, root_pc, (pcs))] covering the melody."""
    triads = [((tonic + r) % 12, tuple((tonic + p) % 12 for p in pcs))
              for r, pcs in (MAJOR_TRIADS if mode == "major" else MINOR_TRIADS)]
    total = sum(d for _, d in notes)
    bounds = [0.0] + ([pickup] if pickup else [])
    b = pickup
    while b + bar < total - 1e-6:
        b += bar
        bounds.append(b)
    bounds.append(total)
    onsets, t = [], 0.0
    for midi, d in notes:
        onsets.append((t, t + d, midi % 12))
        t += d
    chords, prev = [], None
    for i, (ws, we) in enumerate(zip(bounds, bounds[1:])):
        last = i == len(bounds) - 2
        best, best_s = triads[0], -1e9
        for idx, tri in enumerate(triads):
            s = 0.0
            for ns, ne, pc in onsets:
                ov = min(ne, we) - max(ns, ws)
                if ov > 0 and pc in tri[1]:
                    s += ov
            s += 0.15 if tri == prev else 0.0
            s += 0.1 if idx == 0 else 0.0
            if s > best_s:
                best, best_s = tri, s
        if last:
            best = triads[0]
        chords.append((ws, we, best[0], best[1]))
        prev = best
    return chords


def line_beat_spans(entry: dict, n_lines: int, total_beats: float):
    """Split the score into one beat span per lyric line, if the catalog allows it."""
    beats = [float(l.get("beats", 0)) for l in entry.get("lyrics_lines", [])]
    if len(beats) != n_lines or not all(beats) or abs(sum(beats) - total_beats) > 1.5:
        return None
    spans, c = [], 0.0
    for b in beats:
        spans.append((c, c + b))
        c += b
    return spans


def beat_to_sec_map(beat_spans, sec_spans, total_beats: float):
    """Piecewise-linear map from score beats to seconds in the vocal."""
    if beat_spans is None:
        start, end = sec_spans[0][0], sec_spans[-1][1]
        return lambda b: start + (end - start) * (b / total_beats)

    def f(b):
        for (bs, be), (ss, se) in zip(beat_spans, sec_spans):
            if b <= be + 1e-6:
                return ss + (se - ss) * ((b - bs) / max(be - bs, 1e-6))
        return sec_spans[-1][1]
    return f


# ---------------------------------------------------------------------------
# MIDI writing
# ---------------------------------------------------------------------------

def _varlen(v: int) -> bytes:
    buf = [v & 0x7F]
    v >>= 7
    while v:
        buf.append((v & 0x7F) | 0x80)
        v >>= 7
    return bytes(reversed(buf))


class _Track:
    def __init__(self, channel: int, program: int):
        self.ch = channel
        self.ev = [(0, bytes([0xC0 | channel, program]))]

    def note(self, t0: float, t1: float, midi: int, vel: int):
        if t1 <= t0:
            return
        self.ev.append((int(t0 * TICKS_PER_SEC), bytes([0x90 | self.ch, midi, vel])))
        self.ev.append((int(t1 * TICKS_PER_SEC), bytes([0x80 | self.ch, midi, 0])))

    def chunk(self) -> bytes:
        out, last = bytearray(), 0
        for tick, msg in sorted(self.ev, key=lambda e: (e[0], e[1][0] & 0xF0 == 0x90)):
            out += _varlen(max(0, tick - last)) + msg
            last = tick
        out += _varlen(0) + b"\xFF\x2F\x00"
        return b"MTrk" + struct.pack(">I", len(out)) + bytes(out)


def _voicing(pcs, low: int) -> list[int]:
    return sorted(low + ((pc - low) % 12) for pc in pcs)


def _write_midi(path: Path, tracks: list[_Track]) -> None:
    tempo = _Track(15, 0)
    tempo.ev = [(0, b"\xFF\x51\x03" + (500_000).to_bytes(3, "big"))]
    data = b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks) + 1, TPQ) + tempo.chunk()
    data += b"".join(t.chunk() for t in tracks)
    path.write_bytes(data)


# ---------------------------------------------------------------------------
# Audio analysis + full build
# ---------------------------------------------------------------------------

def sung_pc_histogram(wav_path: Path) -> list[float]:
    import librosa
    import numpy as np

    y, sr = librosa.load(str(wav_path), sr=22050, mono=True)
    f0, voiced, _ = librosa.pyin(y, sr=sr, fmin=librosa.note_to_hz("C2"), fmax=librosa.note_to_hz("C6"))
    midi = librosa.hz_to_midi(f0[voiced & ~np.isnan(f0)])
    h = [0.0] * 12
    for m in np.round(midi).astype(int):
        h[m % 12] += 1.0
    if sum(h) < 20:
        raise ValueError("Too few voiced frames to read the singer's key")
    return h


def plan_backing(entry: dict, sung_hist: list[float], phrase_spans: list[tuple[float, float]], n_lines: int):
    """Compute intro length and the note list (in seconds relative to the vocal at 0)."""
    melody_id = entry.get("melody_id")
    spec = MELODIES.get(melody_id)
    events = {"melody": [], "sparkle": [], "pad": [], "bass": [], "keys": []}
    if spec:
        notes = [(note_to_midi(n), float(d)) for n, d in spec["notes"]]
        shift = best_transposition(pc_histogram(notes), sung_hist)
        if shift > 6:
            shift -= 12
        notes = [(m + shift, d) for m, d in notes]
        tonic, mode = score_key(notes, spec)
        bar, pickup = METER.get(melody_id, (2.0, 0.0))
        chords = harmonize(notes, tonic, mode, bar, pickup)
        spb = 60.0 / spec["bpm"]
        total = sum(d for _, d in notes)
        # intro: first phrases, at least 8 beats, ending on a line boundary when possible
        lb = line_beat_spans(entry, n_lines, total)
        intro_beats = next((e for _, e in (lb or []) if e >= 8), min(total, 12.0))
        outro_beats_start = lb[-1][0] if lb else max(0.0, total - 6.0)
        intro_len = 0.6 + intro_beats * spb + 0.5
        lead = intro_len

        def play_melody(b0, b1, t_origin):
            c = 0.0
            for m, d in notes:
                if b0 - 1e-6 <= c < b1 - 1e-6:
                    t = t_origin + (c - b0) * spb
                    events["melody"].append((t, t + d * spb * 0.92, m, 84))
                    events["sparkle"].append((t, t + d * spb * 0.6, m + 12, 34))
                c += d
            for cs, ce, root, pcs in chords:
                if ce <= b0 + 1e-6 or cs >= b1 - 1e-6:
                    continue
                t0 = t_origin + (max(cs, b0) - b0) * spb
                t1 = t_origin + (min(ce, b1) - b0) * spb
                for p in _voicing(pcs, 53):
                    events["pad"].append((t0, t1, p, 44))
                events["bass"].append((t0, t1, 36 + root, 58))

        play_melody(0.0, intro_beats, 0.6)
        # under the voice: chords only, mapped onto the sung phrases
        to_sec = beat_to_sec_map(lb, [(s + lead, e + lead) for s, e in phrase_spans], total)
        for cs, ce, root, pcs in chords:
            t0, t1 = to_sec(cs), to_sec(ce)
            for p in _voicing(pcs, 53):
                events["pad"].append((t0, t1, p, 40))
            events["keys"].extend((t0, t0 + min(1.2, t1 - t0), p, 36) for p in _voicing(pcs, 60))
            events["bass"].append((t0, t1, 36 + root, 52))
        voice_end = phrase_spans[-1][1] + lead
        outro_t = voice_end + 0.5
        play_melody(outro_beats_start, total, outro_t)
        end_t = outro_t + (total - outro_beats_start) * spb
        for p in _voicing(chords[-1][3], 53):
            events["pad"].append((end_t, end_t + 3.0, p, 40))
        events["bass"].append((end_t, end_t + 3.0, 36 + chords[-1][2], 50))
        return lead, events, f"{melody_id} shifted {shift:+d} st, key {tonic} {mode}"

    # Unknown melody: harmonic bed in the singer's key (I-IV-V-I per line)
    tonic, mode = detect_key(sung_hist)
    tri = MAJOR_TRIADS if mode == "major" else MINOR_TRIADS
    # Vary the progression per song so carols without a score do not all sound alike.
    pattern = [(0, 1, 2, 0), (0, 3, 1, 2), (0, 4, 2, 0), (0, 1, 0, 2)][sum(map(ord, entry.get("id", ""))) % 4]
    prog = [tri[i] for i in pattern]
    lead = 0.6 + 8.0 + 0.4
    for i, (r, pcs) in enumerate(prog):  # intro: arpeggiated progression, 2 s each
        t0 = 0.6 + 2.0 * i
        ab = [(tonic + p) % 12 for p in pcs]
        for k, p in enumerate(_voicing(ab, 60) * 2):
            events["melody"].append((t0 + k * 0.33, t0 + k * 0.33 + 0.6, p + (12 if k >= 3 else 0), 70))
        events["bass"].append((t0, t0 + 2.0, 36 + (tonic + r) % 12, 55))
    for s, e in phrase_spans:
        s, e = s + lead, e + lead
        q = (e - s) / 4
        for i, (r, pcs) in enumerate(prog):
            ab = [(tonic + p) % 12 for p in pcs]
            for p in _voicing(ab, 53):
                events["pad"].append((s + i * q, s + (i + 1) * q, p, 40))
            events["bass"].append((s + i * q, s + (i + 1) * q, 36 + (tonic + r) % 12, 50))
    end_t = phrase_spans[-1][1] + lead + 0.5
    for p in _voicing([(tonic + p) % 12 for p in tri[0][1]], 53):
        events["pad"].append((end_t, end_t + 3.5, p, 42))
    return lead, events, f"no score for {melody_id}: key {tonic} {mode} bed"


def render_backing(events: dict, mid_path: Path, wav_path: Path, soundfont: str) -> None:
    spec = {"melody": (0, 0), "sparkle": (1, 8), "pad": (2, 48), "bass": (3, 32), "keys": (4, 0)}
    tracks = []
    for key, (ch, prog) in spec.items():
        tr = _Track(ch, prog)
        for t0, t1, m, v in events[key]:
            tr.note(t0, t1, max(0, min(127, m)), v)
        tracks.append(tr)
    _write_midi(mid_path, tracks)
    subprocess.run(["fluidsynth", "-ni", "-g", "0.6", "-r", "44100", "-F", str(wav_path), soundfont, str(mid_path)],
                   check=True, capture_output=True)


# ---------------------------------------------------------------------------
# Full arrangement on a fixed grid (vocal already aligned by vocal_grid.py)
# ---------------------------------------------------------------------------

BAND_PROGRAMS = {
    # key: (channel, GM program)
    "lead": (0, 0), "double": (1, 9), "pad": (2, 48), "bass": (3, 33), "comp": (4, 0),
    "arp": (5, 46), "warm": (6, 52), "drums": (9, 0),
}
GENTLE_PROGRAMS = {**BAND_PROGRAMS, "lead": (0, 73), "double": (1, 8), "bass": (3, 32)}


def band_style(melody_id: str, spec: dict) -> str:
    bar, _ = METER.get(melody_id, (2.0, 0.0))
    return "festive" if spec["bpm"] >= 104 and bar in (2, 4) else "gentle"


def plan_band(entry: dict, sung_hist: list[float], n_lines: int, bpm: float | None = None):
    """Arrangement for a grid-aligned vocal. Returns (lead_sec, events, note, programs, line_beats).

    Timeline: instrumental intro (first line(s) of the melody) -> vocal on beat 0 at lead_sec
    -> instrumental outro (last line) -> final chord. Everything at the score's tempo.
    """
    melody_id = entry["melody_id"]
    spec = MELODIES[melody_id]
    notes = [(note_to_midi(n), float(d)) for n, d in spec["notes"]]
    shift = best_transposition(pc_histogram(notes), sung_hist)
    if shift > 6:
        shift -= 12
    notes = [(m + shift, d) for m, d in notes]
    tonic, mode = score_key(notes, spec)
    bar, pickup = METER.get(melody_id, (2.0, 0.0))
    chords = harmonize(notes, tonic, mode, bar, pickup)
    bpm = bpm or spec["bpm"]
    spb = 60.0 / bpm
    total = sum(d for _, d in notes)
    lb = line_beat_spans(entry, n_lines, total)
    if lb is None:
        raise ValueError("lyric line beats do not match the score")
    style = band_style(melody_id, spec)
    intro_beats = next((e for _, e in lb if e >= 8), min(total, 12.0))
    outro_start = lb[-1][0]
    t_intro = 0.4
    lead = t_intro + intro_beats * spb
    ev = {k: [] for k in BAND_PROGRAMS}

    def section(b0: float, b1: float, t0: float, melody: str):
        """melody: 'lead' (instrumental), 'double' (soft doubling under the voice)."""
        at = lambda b: t0 + (b - b0) * spb  # noqa: E731
        c = 0.0
        for m, d in notes:
            if b0 - 1e-6 <= c < b1 - 1e-6:
                if melody == "lead":
                    ev["lead"].append((at(c), at(c + d * 0.92), m, 88))
                    ev["double"].append((at(c), at(c + d * 0.7), m + 12, 46))
                else:
                    ev["lead"].append((at(c), at(c + d * 0.85), m, 54))
                    ev["double"].append((at(c), at(c + d * 0.6), m + 12, 40))
            c += d
        for cs, ce, root, pcs in chords:
            s, e = max(cs, b0), min(ce, b1)
            if e <= s + 1e-6:
                continue
            ev["pad"].append((at(s), at(e), _voicing(pcs, 55)[0], 30))
            for p in _voicing(pcs, 55)[1:]:
                ev["pad"].append((at(s), at(e), p, 30))
            beats = [s + i for i in range(int(math.ceil(e - s - 1e-6)))]
            for i, b in enumerate(beats):
                in_bar = (b - pickup) % bar
                if style == "festive":
                    # bass: root on strong beats, fifth on the others; piano stabs on the off-beats
                    note = 36 + root + (0 if in_bar % 2 == 0 else 7)
                    ev["bass"].append((at(b), at(b + 0.9), note, 70))
                    for p in _voicing(pcs, 60):
                        ev["comp"].append((at(b + 0.5), at(b + 0.85), p, 46))
                    # drums: kick 1 & 3, snare 2 & 4, hats + sleigh bells on eighths
                    ev["drums"].append((at(b), at(b + 0.2), 36 if in_bar % 2 == 0 else 38, 70 if in_bar % 2 == 0 else 52))
                    for h in (0.0, 0.5):
                        ev["drums"].append((at(b + h), at(b + h + 0.1), 42, 34 if h else 42))
                        ev["drums"].append((at(b + h), at(b + h + 0.2), 83, 58 if h == 0 else 40))
                    if in_bar % 2 == 1:
                        ev["drums"].append((at(b), at(b + 0.2), 54, 40))
                else:
                    # gentle: harp arpeggio in eighths over two octaves, warm choir pad, bass per bar
                    arp = _voicing(pcs, 55) + [p + 12 for p in _voicing(pcs, 55)]
                    for h in (0.0, 0.5):
                        k = int(((b - s) * 2 + h * 2)) % len(arp)
                        ev["arp"].append((at(b + h), at(b + h + 1.2), arp[k], 44 if h == 0 else 34))
                    if in_bar < 1e-6 or i == 0:
                        ev["bass"].append((at(b), at(min(e, b + bar)), 36 + root, 52))
            if style == "gentle":
                for p in _voicing(pcs, 60):
                    ev["warm"].append((at(s), at(e), p, 22))

    section(0.0, intro_beats, t_intro, "lead")
    section(0.0, total, lead, "double")
    t_outro = lead + total * spb
    section(outro_start, total, t_outro, "lead")
    end_t = t_outro + (total - outro_start) * spb
    _, _, root, pcs = chords[-1]
    for p in _voicing(pcs, 55) + _voicing(pcs, 67):
        ev["pad"].append((end_t, end_t + 3.5, p, 46))
    ev["bass"].append((end_t, end_t + 3.5, 36 + root, 60))
    ev["lead"].append((end_t, end_t + 3.0, 60 + root if 60 + root < 72 else 48 + root, 70))
    if style == "festive":
        ev["drums"].append((end_t, end_t + 2.5, 49, 70))
        ev["drums"].append((end_t, end_t + 0.3, 36, 80))
    programs = BAND_PROGRAMS if style == "festive" else GENTLE_PROGRAMS
    note = f"{melody_id} band ({style}), shifted {shift:+d} st, key {tonic} {mode}, {bpm:.0f} bpm"
    score = {"notes": notes, "line_beats": lb, "spb": spb}
    return lead, ev, note, programs, [(s * spb, e * spb) for s, e in lb], score


def render_events(events: dict, programs: dict, mid_path: Path, wav_path: Path, soundfont: str) -> None:
    tracks = []
    for key, (ch, prog) in programs.items():
        tr = _Track(ch, prog)
        for t0, t1, m, v in events.get(key, []):
            tr.note(t0, t1, max(0, min(127, m)), v)
        tracks.append(tr)
    _write_midi(mid_path, tracks)
    subprocess.run(["fluidsynth", "-ni", "-g", "0.7", "-R", "1", "-C", "1", "-r", "44100", "-F", str(wav_path),
                    soundfont, str(mid_path)], check=True, capture_output=True)
