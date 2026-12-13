"""Generate spoken TTS via official Azure Speech F0 or Gemini 2.5 Flash TTS, synthesize MIDI, and mix at -14 LUFS."""

import json
import os
import subprocess
import wave
from pathlib import Path
from xml.sax.saxutils import escape

from midi_builder import MELODIES, generate_midi

SOUNDFONT_CANDIDATES = [
    "/usr/share/sounds/sf2/FluidR3_GM.sf2",
    "/usr/share/sounds/sf2/default-GM.sf2",
    "/usr/share/soundfonts/default.sf2",
]


def _escape_ssml_text(text: str) -> str:
    return escape(text)


def _run(cmd: list[str]) -> str:
    proc = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return proc.stdout.strip()


def _probe_duration(media_path: Path) -> float:
    out = _run([
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(media_path),
    ])
    return float(out)


def _synthesize_azure(text: str, entry: dict, out_wav: Path) -> None:
    import azure.cognitiveservices.speech as speechsdk

    key = os.environ["AZURE_SPEECH_KEY"]
    region = os.environ["AZURE_SPEECH_REGION"]
    speech_config = speechsdk.SpeechConfig(subscription=key, region=region)
    audio_config = speechsdk.audio.AudioOutputConfig(filename=str(out_wav))
    synthesizer = speechsdk.SpeechSynthesizer(speech_config=speech_config, audio_config=audio_config)

    voice = entry["azure_tts_voice"]
    rate = entry.get("tts_rate", "-5%")
    lang_tag = entry["id"]
    safe_text = _escape_ssml_text(text)
    ssml = (
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" xml:lang="{lang_tag}">'
        f'<voice name="{voice}"><prosody rate="{rate}">{safe_text}</prosody></voice></speak>'
    )
    result = synthesizer.speak_ssml_async(ssml).get()
    if result.reason != speechsdk.ResultReason.SynthesizingAudioCompleted:
        details = getattr(result, "cancellation_details", None)
        raise RuntimeError(f"Azure Speech failed: {result.reason} {getattr(details, 'error_details', '')}")


def _synthesize_gemini(text: str, entry: dict, out_wav: Path) -> None:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    prompt = (
        f"Speak warmly, joyfully, and clearly in {entry['language']} ({entry['country']}) "
        f"as a family birthday greeting: {text}"
    )
    response = client.models.generate_content(
        model="gemini-2.5-flash-preview-tts",
        contents=prompt,
        config=types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name="Kore")
                )
            ),
        ),
    )
    audio_bytes = response.candidates[0].content.parts[0].inline_data.data
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(audio_bytes)


def _find_soundfont() -> str:
    env_sf = os.environ.get("SOUNDFONT_PATH")
    if env_sf and Path(env_sf).exists():
        return env_sf
    for candidate in SOUNDFONT_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    raise FileNotFoundError("No GM SoundFont (.sf2) found. Install fluid-soundfont-gm or set SOUNDFONT_PATH.")


def build_audio_and_timings(name: str, entry: dict, work_dir: Path) -> dict:
    work_dir.mkdir(parents=True, exist_ok=True)
    greeting_text = entry["greeting_spoken"].replace("{NAME}", name)
    speech_wav = work_dir / "greeting.wav"

    if os.environ.get("TTS_PROVIDER", "auto").lower() == "silent":
        # Smoke-test mode: no TTS credentials needed; validates MIDI, FluidSynth, mixing and rendering.
        print("[audio] TTS_PROVIDER=silent: using 2.5s of silence instead of a spoken greeting")
        _run(["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "2.5", str(speech_wav)])
    elif os.environ.get("AZURE_SPEECH_KEY") and os.environ.get("AZURE_SPEECH_REGION"):
        print(f"[audio] Using official Microsoft Azure AI Speech ({entry['azure_tts_voice']})")
        _synthesize_azure(greeting_text, entry, speech_wav)
    elif os.environ.get("GEMINI_API_KEY"):
        print(f"[audio] Using official Google Gemini 2.5 Flash TTS ({entry['language']})")
        _synthesize_gemini(greeting_text, entry, speech_wav)
    else:
        raise EnvironmentError(
            "Missing TTS credentials: configure AZURE_SPEECH_KEY + AZURE_SPEECH_REGION or GEMINI_API_KEY."
        )

    speech_sec = _probe_duration(speech_wav)
    greeting_delay_sec = 2.0
    lead_in_sec = max(3.6, greeting_delay_sec + speech_sec + 0.8)

    midi_path = work_dir / "song.mid"
    melody_id = entry.get("melody_id", "happy_birthday_classic")
    generate_midi(melody_id, midi_path, lead_in_sec=lead_in_sec)

    inst_wav = work_dir / "instrumental.wav"
    sf2 = _find_soundfont()
    _run(["fluidsynth", "-ni", sf2, str(midi_path), "-F", str(inst_wav), "-r", "44100"])

    # Mix greeting at +2.0s over instrumental with gentle ducking, normalized to -14 LUFS
    final_m4a = work_dir / "final_audio.m4a"
    delay_ms = int(greeting_delay_sec * 1000)
    filter_complex = (
        f"[1:a]aresample=44100,adelay={delay_ms}|{delay_ms},apad[voice];"
        f"[0:a][voice]amix=inputs=2:duration=first:dropout_transition=2,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )
    _run([
        "ffmpeg", "-y",
        "-i", str(inst_wav),
        "-i", str(speech_wav),
        "-filter_complex", filter_complex,
        "-map", "[aout]",
        "-c:a", "aac", "-b:a", "192k",
        str(final_m4a),
    ])

    total_duration = _probe_duration(final_m4a)
    spec = MELODIES.get(melody_id, MELODIES["happy_birthday_classic"])
    sec_per_beat = 60.0 / spec["bpm"]
    # Intro arpeggio in midi_builder takes 6 beats unless lead_in_sec is longer
    song_start_sec = max(lead_in_sec, 6.0 * sec_per_beat)

    cursor = song_start_sec
    lyric_timings = []
    for line in entry["lyrics_lines"]:
        dur = line["beats"] * sec_per_beat
        lyric_timings.append({
            "native": line["native"].replace("{NAME}", name),
            "romanized": line.get("romanized", "").replace("{NAME}", name),
            "start": round(cursor, 3),
            "end": round(cursor + dur, 3),
        })
        cursor += dur

    timings = {
        "total_duration": round(total_duration, 3),
        "greeting_start": greeting_delay_sec,
        "greeting_end": round(greeting_delay_sec + speech_sec, 3),
        "song_start": round(song_start_sec, 3),
        "lyrics": lyric_timings,
        "audio_file": str(final_m4a.resolve()),
    }
    (work_dir / "timings.json").write_text(json.dumps(timings, ensure_ascii=False, indent=2), encoding="utf-8")
    return timings


# ---------------------------------------------------------------------------
# Sung mode: cached a cappella track from Gemini TTS (scripts/generate_songs.mjs)
# ---------------------------------------------------------------------------

SONGS_DIR = Path(__file__).resolve().parent.parent / "assets" / "songs"
SUNG_LEAD_IN_SEC = 1.5
SUNG_TAIL_SEC = 2.0


def _detect_voiced_segments(audio_path: Path, noise_db: int = -35, min_silence: float = 0.35) -> list[tuple[float, float]]:
    """Use ffmpeg silencedetect to find voiced spans (start, end) in seconds."""
    proc = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(audio_path), "-af", f"silencedetect=noise={noise_db}dB:d={min_silence}", "-f", "null", "-"],
        capture_output=True, text=True, check=True,
    )
    duration = _probe_duration(audio_path)
    silences, start = [], None
    for line in proc.stderr.splitlines():
        if "silence_start:" in line:
            start = float(line.split("silence_start:")[1].split()[0])
        elif "silence_end:" in line and start is not None:
            silences.append((start, float(line.split("silence_end:")[1].split()[0])))
            start = None
    if start is not None:
        silences.append((start, duration))
    voiced, cursor = [], 0.0
    for s, e in silences:
        if s - cursor > 0.15:
            voiced.append((cursor, s))
        cursor = e
    if duration - cursor > 0.15:
        voiced.append((cursor, duration))
    return voiced


def build_sung_audio_and_timings(name: str, entry: dict, work_dir: Path) -> dict:
    """Use the cached sung track for this entry/name; lyrics are timed from detected phrases."""
    from lyrics import map_segments_to_lines, resolve_lines, song_slug

    work_dir.mkdir(parents=True, exist_ok=True)
    base = SONGS_DIR / entry["id"] / song_slug(name)
    song = next((base.with_suffix(ext) for ext in (".opus", ".wav") if base.with_suffix(ext).exists()), base.with_suffix(".opus"))
    if not song.exists():
        raise FileNotFoundError(
            f"No cached sung track at {song}. Run the 'Generate sung tracks' workflow for {entry['id']} first."
        )
    print(f"[audio] Using cached sung track {song.relative_to(SONGS_DIR.parent.parent)}")

    lines = resolve_lines(entry, name)
    raw_segments = _detect_voiced_segments(song)
    weights = [max(1, len(l["native"])) for l in lines]
    raw_spans = map_segments_to_lines(raw_segments, weights)

    final_m4a = work_dir / "final_audio.m4a"
    lead = SUNG_LEAD_IN_SEC
    backing_note = "a cappella"
    if os.environ.get("ACCOMPANIMENT", "on").lower() != "off":
        try:
            grid = _build_on_grid(song, entry, lines, raw_segments, work_dir, final_m4a)
        except Exception as exc:  # fall back to the free-tempo backing
            print(f"[audio] grid alignment unavailable ({exc}); using free-tempo backing")
            grid = None
        if grid:
            lead, backing_note, spans = grid
            return _write_timings(lines, spans, lead, final_m4a, backing_note, work_dir)
    if os.environ.get("ACCOMPANIMENT", "on").lower() != "off":
        try:
            lead, backing_note = _mix_with_backing(song, entry, raw_spans, len(lines), work_dir, final_m4a)
        except Exception as exc:  # never lose a video because of the backing
            print(f"[audio] WARNING: backing failed ({exc}); falling back to a cappella")
            lead = SUNG_LEAD_IN_SEC
    if backing_note == "a cappella":
        lead_ms = int(lead * 1000)
        _run([
            "ffmpeg", "-y", "-i", str(song),
            "-af", f"aresample=44100,adelay={lead_ms}|{lead_ms},apad=pad_dur={SUNG_TAIL_SEC},loudnorm=I=-14:TP=-1.5:LRA=11",
            "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(final_m4a),
        ])
    print(f"[audio] Backing: {backing_note}")
    spans = [(round(s + lead, 3), round(e + lead, 3)) for s, e in raw_spans]
    return _write_timings(lines, spans, lead, final_m4a, backing_note, work_dir)


def _write_timings(lines, spans, lead, final_m4a: Path, backing_note: str, work_dir: Path) -> dict:
    lyric_timings = [
        {"native": l["native"], "romanized": l["romanized"], "translation": l["translation"], "start": s, "end": e}
        for l, (s, e) in zip(lines, spans)
    ]
    song_start = lyric_timings[0]["start"] if lyric_timings else lead
    timings = {
        "total_duration": round(_probe_duration(final_m4a), 3),
        "greeting_start": 0.0,
        "greeting_end": 0.0,
        "song_start": round(song_start, 3),
        "lyrics": lyric_timings,
        "audio_file": str(final_m4a.resolve()),
        "mode": "sung",
        "backing": backing_note,
    }
    (work_dir / "timings.json").write_text(json.dumps(timings, ensure_ascii=False, indent=2), encoding="utf-8")
    return timings


def _mix_with_backing(song: Path, entry: dict, raw_spans, n_lines: int, work_dir: Path, final_m4a: Path):
    """Render the generated backing in the singer's key and mix it under the vocal."""
    from accompaniment import plan_backing, render_backing, sung_pc_histogram

    vocal_wav = work_dir / "vocal.wav"
    _run(["ffmpeg", "-y", "-i", str(song), "-ac", "1", "-ar", "22050", str(vocal_wav)])
    lead, events, note = plan_backing(entry, sung_pc_histogram(vocal_wav), raw_spans, n_lines)
    backing_wav = work_dir / "backing.wav"
    render_backing(events, work_dir / "backing.mid", backing_wav, _find_soundfont())
    lead_ms = int(lead * 1000)
    fc = (
        f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[acc];"
        f"[1:a]aresample=44100,aformat=channel_layouts=stereo,adelay={lead_ms}|{lead_ms},asplit[v][sc];"
        f"[acc][sc]sidechaincompress=threshold=0.04:ratio=3:attack=30:release=350[duck];"
        f"[duck][v]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )
    _run(["ffmpeg", "-y", "-i", str(backing_wav), "-i", str(song), "-filter_complex", fc,
          "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(final_m4a)])
    return lead, note


def _mean_volume_db(path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "mean_volume:" in line:
            return float(line.split("mean_volume:")[1].split()[0])
    return -91.0


def _segments_for_lines(audio: Path, n_lines: int, first=None):
    """Voiced spans, retrying with shorter/shallower pauses until there are enough
    phrases to cover every lyric line (singers often do not pause between lines)."""
    segs = first or []
    for noise, gap in ((-35, 0.35), (-32, 0.22), (-30, 0.15), (-27, 0.1), (-24, 0.07), (-21, 0.05)):
        if len(segs) >= n_lines:
            break
        segs = _detect_voiced_segments(audio, noise_db=noise, min_silence=gap)
    return segs


def _build_on_grid(song: Path, entry: dict, lines, raw_segments, work_dir: Path, final_m4a: Path):
    """Score-backed carols: snap every sung line (and choir layer) to the beat grid and
    mix with a full band arrangement. Returns (lead, note, absolute line spans) or None."""
    from accompaniment import plan_band, render_events, sung_pc_histogram
    from midi_builder import MELODIES
    from vocal_grid import VOCAL_CHAIN, band_bpm, group_segments, quantize_vocal, write_reverb_ir

    if entry.get("melody_id") not in MELODIES:
        return None
    vocal_wav = work_dir / "vocal.wav"
    _run(["ffmpeg", "-y", "-i", str(song), "-ac", "1", "-ar", "22050", str(vocal_wav)])
    beats = [float(l["beats"]) for l in entry["lyrics_lines"]]
    main_segs = _segments_for_lines(song, len(beats), raw_segments)
    if len(main_segs) < len(beats):
        raise ValueError(f"{len(main_segs)} sung phrases for {len(beats)} lines")
    bpm = band_bpm(MELODIES[entry["melody_id"]]["bpm"], sum(beats), main_segs[-1][1] - main_segs[0][0])
    lead, events, note, programs, line_secs, score = plan_band(entry, sung_pc_histogram(vocal_wav), len(lines), bpm)
    slots = [e - s for s, e in line_secs]
    layers = [song] + sorted(song.parent.glob(f"{song.stem}.layer*.opus"))
    alts = sorted(song.parent.glob(f"{song.stem}.alt*.opus"))
    voices = None  # [(wav, pan, gain)]
    if os.environ.get("TUNE", "on").lower() != "off":
        try:
            voices = _tuned_voices(song, alts, layers[1:], main_segs, beats, slots, line_secs, score, entry, work_dir)
        except Exception as exc:  # keep the simpler grid alignment as a safety net
            print(f"[audio] tuning unavailable ({exc}); using plain grid alignment")
    if not voices:
        voices = []
        for i, take in enumerate(layers):
            segs = main_segs if i == 0 else _segments_for_lines(take, len(beats))
            groups = group_segments(segs, beats)
            if groups is None:
                if i == 0:
                    raise ValueError(f"{len(segs)} sung phrases for {len(beats)} lines")
                print(f"[audio] skipping choir layer {take.name}: phrases do not match lines")
                continue
            out = work_dir / f"vocal_grid{i}.wav"
            quantize_vocal(take, groups, slots, out)
            voices.append((out, 0.0, 1.0))
        if len(voices) > 1:
            voices = [(w, -0.7 + 1.4 * k / (len(voices) - 1), 0.62) for k, (w, _, _) in enumerate(voices)]
    aligned = []
    for i, (wav, pan, gain) in enumerate(voices):
        level = _mean_volume_db(wav)
        print(f"[audio] vocal layer {i} level {level:.1f} dB")
        if level < -40:  # never ship an instrumental by accident
            if i == 0:
                raise ValueError(f"aligned vocal is silent ({level:.1f} dB)")
            continue
        aligned.append((wav, pan, gain))
    backing_wav = work_dir / "backing.wav"
    render_backing(events, work_dir / "backing.mid", backing_wav, _find_soundfont())
    lead_ms = int(lead * 1000)
    fc = (
        f"[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.55[acc];"
        f"[1:a]aresample=44100,aformat=channel_layouts=stereo,adelay={lead_ms}|{lead_ms},asplit[v][sc];"
        f"[acc][sc]sidechaincompress=threshold=0.04:ratio=3:attack=30:release=350[duck];"
        f"[duck][v]amix=inputs=2:duration=longest:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )
    _run(["ffmpeg", "-y", "-i", str(backing_wav), "-i", str(song), "-filter_complex", fc,
          "-map", "[aout]", "-c:a", "aac", "-b:a", "192k", str(final_m4a)])
    return lead, note


def _mean_volume_db(path: Path) -> float:
    proc = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-af", "volumedetect", "-f", "null", "-"],
                          capture_output=True, text=True)
    for line in proc.stderr.splitlines():
        if "mean_volume:" in line:
            return float(line.split("mean_volume:")[1].split()[0])
    return -91.0


def _segments_for_lines(audio: Path, n_lines: int, first=None):
    """Voiced spans, retrying with shorter/shallower pauses until there are enough
    phrases to cover every lyric line (singers often do not pause between lines)."""
    segs = first or []
    for noise, gap in ((-35, 0.35), (-32, 0.22), (-30, 0.15), (-27, 0.1), (-24, 0.07), (-21, 0.05)):
        if len(segs) >= n_lines:
            break
        segs = _detect_voiced_segments(audio, noise_db=noise, min_silence=gap)
    return segs


def _build_on_grid(song: Path, entry: dict, lines, raw_segments, work_dir: Path, final_m4a: Path):
    """Score-backed carols: snap every sung line (and choir layer) to the beat grid and
    mix with a full band arrangement. Returns (lead, note, absolute line spans) or None."""
    from accompaniment import plan_band, render_events, sung_pc_histogram
    from midi_builder import MELODIES
    from vocal_grid import VOCAL_CHAIN, band_bpm, group_segments, quantize_vocal, write_reverb_ir

    if entry.get("melody_id") not in MELODIES:
        return None
    vocal_wav = work_dir / "vocal.wav"
    _run(["ffmpeg", "-y", "-i", str(song), "-ac", "1", "-ar", "22050", str(vocal_wav)])
    beats = [float(l["beats"]) for l in entry["lyrics_lines"]]
    main_segs = _segments_for_lines(song, len(beats), raw_segments)
    if len(main_segs) < len(beats):
        raise ValueError(f"{len(main_segs)} sung phrases for {len(beats)} lines")
    bpm = band_bpm(MELODIES[entry["melody_id"]]["bpm"], sum(beats), main_segs[-1][1] - main_segs[0][0])
    lead, events, note, programs, line_secs, score = plan_band(entry, sung_pc_histogram(vocal_wav), len(lines), bpm)
    slots = [e - s for s, e in line_secs]
    takes = [song] + sorted(song.parent.glob(f"{song.stem}.layer*.opus"))
    aligned = []
    for i, take in enumerate(takes):
        segs = main_segs if i == 0 else _segments_for_lines(take, len(beats))
        groups = group_segments(segs, beats)
        if groups is None:
            if i == 0:
                raise ValueError(f"{len(segs)} sung phrases for {len(beats)} lines")
            print(f"[audio] skipping choir layer {take.name}: phrases do not match lines")
            continue
        out = work_dir / f"vocal_grid{i}.wav"
        quantize_vocal(take, groups, slots, out)
        level = _mean_volume_db(out)
        print(f"[audio] vocal layer {i} level {level:.1f} dB")
        if level < -40:  # never ship an instrumental by accident
            if i == 0:
                raise ValueError(f"aligned vocal is silent ({level:.1f} dB)")
            continue
        aligned.append(out)
    backing_wav = work_dir / "backing.wav"
    render_events(events, programs, work_dir / "backing.mid", backing_wav, _find_soundfont())
    ir = work_dir / "hall_ir.wav"
    write_reverb_ir(ir)

    lead_ms = int(lead * 1000)
    n = len(aligned)
    inputs = ["-i", str(backing_wav)] + sum((["-i", str(a)] for a, _, _ in aligned), []) + ["-i", str(ir)]
    fc = []
    for k, (_, pan, gain) in enumerate(aligned):
        l, r = (1 - max(0.0, pan)) * gain, (1 + min(0.0, pan)) * gain
        fc.append(f"[{k + 1}:a]{VOCAL_CHAIN},aformat=channel_layouts=stereo,"
                  f"pan=stereo|c0={l:.2f}*c0|c1={r:.2f}*c1[v{k}]")
    vocal_mix = "".join(f"[v{k}]" for k in range(n))
    fc.append(f"{vocal_mix}amix=inputs={n}:normalize=0,"
              f"adelay={lead_ms}|{lead_ms},asplit=3[vd][vr][sc]")
    fc.append(f"[vr][{n + 1}:a]afir=dry=0:wet=10:length=1,volume={0.32 if n == 1 else 0.42}[wet]")
    fc.append("[0:a]aresample=44100,aformat=channel_layouts=stereo,volume=0.95[acc]")
    fc.append("[acc][sc]sidechaincompress=threshold=0.06:ratio=2:attack=40:release=300[duck]")
    fc.append("[duck][vd][wet]amix=inputs=3:duration=longest:normalize=0,"
              "loudnorm=I=-14:TP=-1.5:LRA=11[aout]")
    _run(["ffmpeg", "-y", *inputs, "-filter_complex", ";".join(fc), "-map", "[aout]",
          "-ac", "2", "-c:a", "aac", "-b:a", "192k", str(final_m4a)])
    spans = [(round(lead + s, 3), round(lead + e, 3)) for s, e in line_secs]
    print(f"[audio] Backing: {note}; voices={n}")
    return lead, f"{note}; voices={n}", spans


def _tuned_voices(song: Path, alts, layers, main_segs, beats, slots, line_secs, score, entry, work_dir: Path):
    """Melodyne-style correction (scripts/tune_vocal.py) of every line of every take.
    Lead = per line, the take that needed the least correction; repeated lines (choruses)
    get the second-best take as a quieter double. Choir layers are tuned and kept whole."""
    import parselmouth
    import soundfile as sf
    from tune_vocal import line_notes, place, tune_line
    from vocal_grid import group_segments

    sr = 44100
    spb = score["spb"]

    def tuned_lines(take: Path, segs):
        groups = group_segments(segs, beats)
        if groups is None:
            return None
        wav = work_dir / f"{take.stem}.src.wav"
        _run(["ffmpeg", "-y", "-i", str(take), "-ac", "1", "-ar", str(sr), str(wav)])
        snd = parselmouth.Sound(str(wav))
        out = []
        for (s, e), (b0, b1), slot in zip(groups, score["line_beats"], slots):
            part = snd.extract_part(from_time=max(0.0, s - 0.03), to_time=min(snd.xmax, e + 0.06), preserve_times=False)
            out.append(tune_line(part, line_notes(score["notes"], b0, b1), spb, slot * 0.96))
        return out

    candidates = []
    for i, take in enumerate([song] + list(alts)):
        segs = main_segs if i == 0 else _segments_for_lines(take, len(beats))
        lines = tuned_lines(take, segs)
        if lines:
            candidates.append(lines)
            print(f"[audio] tuned {take.name}: avg deviation before {sum(d for _, d in lines) / len(lines):.2f} st")
    if not candidates:
        return None
    total = line_secs[-1][1] + 1.0
    texts = [l.get("native", "") for l in entry["lyrics_lines"]]
    lead_parts, double_parts, picks = [], [], []
    for k, ((start, _), slot) in enumerate(zip(line_secs, slots)):
        ranked = sorted(range(len(candidates)), key=lambda c: candidates[c][k][1])
        picks.append(ranked[0])
        lead_parts.append((candidates[ranked[0]][k][0], start, slot))
        if len(ranked) > 1 and texts.count(texts[k]) > 1:
            double_parts.append((candidates[ranked[1]][k][0], start, slot))
    print(f"[audio] lead line picks (take index per line): {picks}")
    voices = []
    lead_wav = work_dir / "vocal_tuned.wav"
    sf.write(str(lead_wav), place(lead_parts, total, sr), sr)
    voices.append((lead_wav, 0.0, 1.0))
    if double_parts:
        dbl = work_dir / "vocal_double.wav"
        sf.write(str(dbl), place(double_parts, total, sr), sr)
        voices.append((dbl, 0.45, 0.42))
    for j, layer in enumerate(layers):
        lines = tuned_lines(layer, _segments_for_lines(layer, len(beats)))
        if not lines:
            continue
        w = work_dir / f"vocal_layer{j + 2}.wav"
        sf.write(str(w), place([(snd, st, sl) for (snd, _), (st, _), sl in zip(lines, line_secs, slots)], total, sr), sr)
        voices.append((w, -0.6 if j % 2 == 0 else 0.6, 0.55))
    if len(voices) > 1 and not double_parts:
        voices[0] = (voices[0][0], 0.0, 0.8)
    return voices
