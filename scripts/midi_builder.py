"""Pure-Python copyright-safe MIDI generator for traditional birthday melodies."""

import struct
from pathlib import Path

NOTE_MAP = {
    "C4": 60, "D4": 62, "E4": 64, "F4": 65, "F#4": 66, "G4": 67, "A4": 69, "Bb4": 70, "B4": 71,
    "C5": 72, "D5": 74, "E5": 76, "F5": 77, "F#5": 78, "G5": 79, "A5": 81,
    "C3": 48, "E3": 52, "F3": 53, "G3": 55, "A3": 57, "B3": 59,
}

# Traditional public-domain / folk birthday melodies defined as (note_name, duration_in_beats).
MELODIES = {
    "il_est_ne": {
        # Traditional French carol (public domain); from the Wikipedia LilyPond score.
        "bpm": 120,
        "notes": [
            ("D4", 1), ("G4", 1), ("G4", 1), ("B4", 0.5), ("G4", 0.5), ("D4", 1), ("G4", 1), ("G4", 2),
            ("G4", 1), ("G4", 0.5), ("A4", 0.5), ("B4", 1), ("C5", 0.5), ("B4", 0.5), ("A4", 1), ("G4", 1),
            ("A4", 0.5), ("F#4", 0.5), ("D4", 1), ("D4", 1), ("G4", 1), ("G4", 1), ("B4", 0.5), ("G4", 0.5),
            ("D4", 1), ("G4", 1), ("G4", 2), ("G4", 1), ("A4", 1), ("B4", 1), ("C5", 0.5), ("B4", 0.5),
            ("A4", 1), ("D5", 1), ("G4", 2), ("B4", 1), ("C5", 1), ("D5", 1), ("C5", 0.5), ("B4", 0.5),
            ("C5", 1), ("E5", 1), ("D5", 2), ("B4", 1), ("C5", 1), ("D5", 1), ("E5", 0.5), ("D5", 0.5),
            ("C5", 1), ("B4", 1), ("B4", 1), ("A4", 1), ("B4", 1), ("C5", 1), ("D5", 1), ("C5", 0.5),
            ("B4", 0.5), ("C5", 1), ("E5", 1), ("D5", 2), ("B4", 1), ("C5", 1), ("D5", 1), ("E5", 0.5),
            ("D5", 0.5), ("C5", 1), ("B4", 1), ("A4", 2),
        ],
    },
    "tu_scendi": {
        # Alfonso Maria de' Liguori, 1754 (public domain); soprano line of the Wikipedia LilyPond score.
        "bpm": 90,
        "notes": [
            ("Bb4", 0.5), ("Bb4", 1), ("C5", 0.5), ("Bb4", 1), ("Ab4", 0.5), ("Ab4", 0.5), ("G4", 2), ("F4", 0.5),
            ("G4", 0.5), ("Ab4", 0.5), ("Bb4", 0.5), ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5), ("F4", 2.5), ("G4", 0.5),
            ("F4", 1), ("G4", 0.5), ("Ab4", 1), ("G4", 0.5), ("F4", 1.5), ("C5", 1.5), ("Bb4", 0.5), ("C5", 0.5),
            ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5), ("F4", 0.5), ("Eb4", 1.5), ("G4", 0.5), ("Ab4", 0.5), ("Bb4", 0.5),
            ("Ab4", 1), ("Ab4", 0.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5), ("G4", 1), ("G4", 0.5), ("G4", 0.5),
            ("Ab4", 0.5), ("Bb4", 0.5), ("Ab4", 1), ("Ab4", 0.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5), ("G4", 2.5),
            ("G4", 0.5), ("F4", 1), ("G4", 0.5), ("Ab4", 1), ("G4", 0.5), ("F4", 1.5), ("C5", 1.5), ("Bb4", 0.5),
            ("C5", 0.5), ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5), ("F4", 0.5), ("Eb4", 3),
        ],
    },
    "bog_sie_rodzi": {
        # Traditional Polish polonaise (public domain); from the Wikipedia LilyPond score.
        "bpm": 100,
        "notes": [
            ("Eb4", 0.5), ("Eb5", 0.5), ("Eb5", 1), ("D5", 0.5), ("C5", 0.5), ("C5", 0.5), ("C5", 0.5), ("C5", 1),
            ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5), ("Bb4", 0.5), ("Eb5", 0.5), ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5),
            ("G4", 1), ("F4", 2), ("Eb4", 0.5), ("Eb5", 0.5), ("Eb5", 1), ("D5", 0.5), ("C5", 0.5), ("C5", 0.5),
            ("C5", 0.5), ("C5", 1), ("Bb4", 0.5), ("Ab4", 0.5), ("G4", 0.5), ("Bb4", 0.5), ("Eb5", 0.5), ("Bb4", 0.5),
            ("Ab4", 0.5), ("G4", 0.5), ("G4", 1), ("F4", 2), ("Ab4", 1.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5),
            ("Bb4", 0.5), ("Bb4", 0.5), ("G4", 1), ("Bb4", 1), ("Ab4", 1.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5),
            ("Bb4", 0.5), ("Bb4", 0.5), ("G4", 1), ("Bb4", 1), ("Ab4", 1.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5),
            ("Bb4", 0.5), ("Bb4", 0.5), ("G4", 1), ("Bb4", 1), ("Ab4", 1.5), ("F4", 0.5), ("G4", 0.5), ("Ab4", 0.5),
            ("Bb4", 0.5), ("D4", 0.5), ("F4", 1), ("Eb4", 1),
        ],
    },
    "campana_sobre_campana": {
        # Traditional Andalusian villancico (public domain); transcribed from a teaching score.
        "bpm": 110,
        "notes": [
            ("F4", 1), ("F4", 0.5), ("F4", 0.5), ("F4", 1), ("E4", 0.5), ("F4", 0.5), ("G4", 1.5), ("E4", 0.5),
            ("C4", 2), ("G4", 1), ("G4", 0.5), ("A4", 0.5), ("Bb4", 1), ("A4", 0.5), ("G4", 0.5), ("A4", 1.5),
            ("G4", 0.5), ("F4", 2), ("F4", 1), ("F4", 0.5), ("F4", 0.5), ("F4", 1), ("E4", 0.5), ("F4", 0.5),
            ("G4", 1.5), ("E4", 0.5), ("C4", 2), ("G4", 1), ("G4", 0.5), ("A4", 0.5), ("Bb4", 1), ("A4", 0.5),
            ("G4", 0.5), ("A4", 1.5), ("G4", 0.5), ("F4", 1.5), ("A4", 0.5), ("C5", 1.5), ("C5", 0.5), ("D5", 0.5),
            ("C5", 0.5), ("Bb4", 0.5), ("D5", 0.5), ("C5", 1.5), ("C5", 0.5), ("D5", 0.5), ("C5", 0.5), ("D5", 0.5),
            ("E5", 0.5), ("F5", 0.5), ("C5", 0.5), ("A4", 0.5), ("D5", 0.5), ("C5", 0.5), ("Bb4", 0.5), ("A4", 0.5),
            ("G4", 0.5), ("F4", 2),
        ],
    },
    "jingle_bells": {
        # James Lord Pierpont, 1857 (public domain). 4/4 in G: verse 1 + chorus twice (32 bars).
        "bpm": 116,
        "notes": [
            ("D4", 1), ("B4", 1), ("A4", 1), ("G4", 1), ("D4", 3), ("D4", 0.5), ("D4", 0.5),
            ("D4", 1), ("B4", 1), ("A4", 1), ("G4", 1), ("E4", 4),
            ("E4", 1), ("C5", 1), ("B4", 1), ("A4", 1), ("F#4", 4),
            ("D5", 1), ("D5", 1), ("C5", 1), ("A4", 1), ("B4", 4),
            ("D4", 1), ("B4", 1), ("A4", 1), ("G4", 1), ("D4", 4),
            ("D4", 1), ("B4", 1), ("A4", 1), ("G4", 1), ("E4", 3), ("E4", 1),
            ("E4", 1), ("C5", 1), ("B4", 1), ("A4", 1), ("D5", 1), ("D5", 1), ("D5", 1), ("D5", 1),
            ("E5", 1), ("D5", 1), ("C5", 1), ("A4", 1), ("G4", 2), ("D5", 2),
            ("B4", 1), ("B4", 1), ("B4", 2), ("B4", 1), ("B4", 1), ("B4", 2),
            ("B4", 1), ("D5", 1), ("G4", 1.5), ("A4", 0.5), ("B4", 4),
            ("C5", 1), ("C5", 1), ("C5", 1.5), ("C5", 0.5), ("C5", 1), ("B4", 1), ("B4", 1), ("B4", 0.5), ("B4", 0.5),
            ("B4", 1), ("A4", 1), ("A4", 1), ("B4", 1), ("A4", 2), ("D5", 2),
            ("B4", 1), ("B4", 1), ("B4", 2), ("B4", 1), ("B4", 1), ("B4", 2),
            ("B4", 1), ("D5", 1), ("G4", 1.5), ("A4", 0.5), ("B4", 4),
            ("C5", 1), ("C5", 1), ("C5", 1), ("C5", 1), ("C5", 1), ("B4", 1), ("B4", 1), ("B4", 0.5), ("B4", 0.5),
            ("D5", 1), ("D5", 1), ("C5", 1), ("A4", 1), ("G4", 4),
        ],
    },
    "silent_night": {
        # Franz Xaver Gruber, 1818 (public domain). 6/8 written in quarter-note units (bar = 3).
        "bpm": 84,
        "notes": [
            ("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0), ("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0),
            ("D5", 2.0), ("D5", 1.0), ("B4", 3.0), ("C5", 2.0), ("C5", 1.0), ("G4", 3.0),
            ("A4", 2.0), ("A4", 1.0), ("C5", 1.5), ("B4", 0.5), ("A4", 1.0), ("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0),
            ("A4", 2.0), ("A4", 1.0), ("C5", 1.5), ("B4", 0.5), ("A4", 1.0), ("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0),
            ("D5", 2.0), ("D5", 1.0), ("F5", 1.5), ("D5", 0.5), ("B4", 1.0), ("C5", 3.0), ("E5", 3.0),
            ("C5", 1.5), ("G4", 0.5), ("E4", 1.0), ("G4", 1.5), ("F4", 0.5), ("D4", 1.0), ("C4", 6.0),
        ],
    },
    "happy_birthday_classic": {
        "bpm": 108,
        "notes": [
            ("G4", 0.75), ("G4", 0.25), ("A4", 1.0), ("G4", 1.0), ("C5", 1.0), ("B4", 2.0),
            ("G4", 0.75), ("G4", 0.25), ("A4", 1.0), ("G4", 1.0), ("D5", 1.0), ("C5", 2.0),
            ("G4", 0.75), ("G4", 0.25), ("G5", 1.0), ("E5", 1.0), ("C5", 1.0), ("B4", 1.0), ("A4", 1.0),
            ("F5", 0.75), ("F5", 0.25), ("E5", 1.0), ("C5", 1.0), ("D5", 1.0), ("C5", 2.0),
        ],
    },
    "parabens_traditional": {
        "bpm": 112,
        "notes": [
            ("G4", 0.75), ("G4", 0.25), ("A4", 1.0), ("G4", 1.0), ("C5", 1.0), ("B4", 2.0),
            ("G4", 0.75), ("G4", 0.25), ("A4", 1.0), ("G4", 1.0), ("D5", 1.0), ("C5", 2.0),
            ("G4", 0.75), ("G4", 0.25), ("G5", 1.0), ("E5", 1.0), ("C5", 1.0), ("B4", 1.0), ("A4", 1.0),
            ("F5", 0.75), ("F5", 0.25), ("E5", 1.0), ("C5", 1.0), ("D5", 1.0), ("C5", 2.0),
        ],
    },
    "las_mananitas_traditional": {
        "bpm": 100,
        "notes": [
            ("G4", 1.0), ("C5", 1.0), ("C5", 1.0), ("B4", 1.0), ("C5", 1.0), ("D5", 1.0), ("B4", 2.0),
            ("G4", 1.0), ("D5", 1.0), ("D5", 1.0), ("C5", 1.0), ("D5", 1.0), ("E5", 1.0), ("C5", 2.0),
            ("E5", 1.0), ("F5", 1.0), ("G5", 1.5), ("E5", 0.5), ("D5", 1.0), ("C5", 1.0), ("B4", 2.0),
            ("G4", 1.0), ("A4", 1.0), ("B4", 1.0), ("C5", 1.0), ("D5", 1.0), ("E5", 1.0), ("C5", 2.0),
        ],
    },
    "sto_lat_traditional": {
        "bpm": 114,
        "notes": [
            ("G4", 1.0), ("E4", 1.0), ("G4", 1.0), ("E4", 1.0), ("G4", 1.0), ("A4", 1.0),
            ("F4", 1.0), ("D4", 1.0), ("F4", 1.0), ("D4", 1.0), ("F4", 1.0), ("G4", 1.0),
            ("E4", 1.0), ("G4", 1.0), ("C5", 1.5), ("B4", 0.5), ("A4", 1.0), ("G4", 1.0),
            ("F4", 1.0), ("E4", 1.0), ("D4", 1.0), ("G4", 1.0), ("C5", 2.0),
        ],
    },
    "lang_zal_ze_leven": {
        "bpm": 116,
        "notes": [
            ("C5", 1.0), ("G4", 1.0), ("E4", 1.0), ("G4", 1.0), ("C5", 2.0),
            ("D5", 1.0), ("C5", 1.0), ("B4", 1.0), ("A4", 1.0), ("G4", 2.0), ("E4", 2.0),
            ("F4", 1.0), ("A4", 1.0), ("G4", 1.0), ("E4", 1.0), ("D4", 2.0),
            ("C4", 1.0), ("E4", 1.0), ("G4", 1.0), ("C5", 1.0), ("C5", 2.0),
        ],
    },
    "ja_ma_han_leva": {
        "bpm": 114,
        "notes": [
            ("G4", 1.0), ("C5", 1.0), ("E5", 1.0), ("G5", 1.0), ("E5", 1.0), ("C5", 1.0),
            ("D5", 1.0), ("B4", 1.0), ("G4", 1.0), ("A4", 1.0), ("B4", 2.0), ("C5", 2.0),
            ("C5", 1.0), ("E5", 1.0), ("D5", 1.0), ("C5", 1.0), ("B4", 2.0),
            ("A4", 1.0), ("B4", 1.0), ("C5", 1.0), ("D5", 1.0), ("C5", 2.0),
        ],
    },
    "mnohaya_lita_traditional": {
        "bpm": 96,
        "notes": [
            ("C5", 1.0), ("C5", 1.0), ("D5", 1.0), ("E5", 1.0), ("D5", 1.0), ("C5", 1.0),
            ("A4", 1.0), ("B4", 1.0), ("C5", 2.0), ("G4", 2.0),
            ("C5", 1.0), ("D5", 1.0), ("E5", 1.0), ("D5", 1.0), ("C5", 2.0),
            ("A4", 1.0), ("B4", 1.0), ("C5", 2.0), ("C5", 2.0),
        ],
    },
}


def _varlen(value: int) -> bytes:
    buf = [value & 0x7F]
    value >>= 7
    while value:
        buf.append((value & 0x7F) | 0x80)
        value >>= 7
    return bytes(reversed(buf))


def _build_track(events: list[tuple[int, bytes]]) -> bytes:
    events_sorted = sorted(events, key=lambda x: x[0])
    out = bytearray()
    last_tick = 0
    for tick, msg in events_sorted:
        delta = max(0, tick - last_tick)
        out.extend(_varlen(delta))
        out.extend(msg)
        last_tick = tick
    out.extend(_varlen(0))
    out.extend(b"\xFF\x2F\x00")
    return b"MTrk" + struct.pack(">I", len(out)) + bytes(out)


def generate_midi(melody_id: str, out_path: Path, lead_in_sec: float = 0.5) -> float:
    """Write a two-track warm piano + celesta MIDI file and return total duration in seconds."""
    spec = MELODIES.get(melody_id, MELODIES["happy_birthday_classic"])
    bpm = spec["bpm"]
    tpq = 480
    us_per_beat = int(60_000_000 / bpm)
    sec_per_beat = 60.0 / bpm

    t0_events: list[tuple[int, bytes]] = [
        (0, b"\xFF\x51\x03" + us_per_beat.to_bytes(3, "big")),
        (0, bytes([0xC0, 0])),
    ]
    t1_events: list[tuple[int, bytes]] = [
        (0, bytes([0xC1, 8])),
    ]

    cursor_beats = lead_in_sec / sec_per_beat
    intro_chords = [("C3", 1.5), ("G3", 1.5), ("C4", 1.5), ("E4", 1.5)]
    intro_cursor = 0.0
    for note_name, dur in intro_chords:
        tick_on = int(intro_cursor * tpq)
        tick_off = int((intro_cursor + dur * 0.95) * tpq)
        midi_num = NOTE_MAP[note_name]
        t1_events.append((tick_on, bytes([0x91, midi_num, 58])))
        t1_events.append((tick_off, bytes([0x81, midi_num, 0])))
        intro_cursor += dur

    melody_start_beats = max(cursor_beats, intro_cursor)
    cursor = melody_start_beats

    for note_name, dur in spec["notes"]:
        tick_on = int(cursor * tpq)
        tick_off = int((cursor + dur * 0.92) * tpq)
        midi_num = NOTE_MAP[note_name]
        t0_events.append((tick_on, bytes([0x90, midi_num, 88])))
        t0_events.append((tick_off, bytes([0x80, midi_num, 0])))
        if int(round(cursor - melody_start_beats)) % 3 == 0:
            bass = max(48, midi_num - 12)
            t1_events.append((tick_on, bytes([0x91, bass, 50])))
            t1_events.append((int((cursor + 1.8) * tpq), bytes([0x81, bass, 0])))
        cursor += dur

    header = b"MThd" + struct.pack(">IHHH", 6, 1, 2, tpq)
    midi_bytes = header + _build_track(t0_events) + _build_track(t1_events)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(midi_bytes)
    return cursor * sec_per_beat + 2.0
