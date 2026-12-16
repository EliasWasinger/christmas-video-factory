"""Prepare the Kaggle input for ACE-Step: the carol's karaoke (score tempo/key, guide melody)
as karaoke.wav plus job.json with lyrics, style caption and settings.
usage: python scripts/ace_job.py <language_id> <strengths csv> <out_dir> [style]"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_audio import build_karaoke_audio_and_timings  # noqa: E402
from midi_builder import MELODIES  # noqa: E402

NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
LANG = {"en": "en", "es": "es", "de": "de", "fr": "fr", "it": "it", "pl": "pl"}
# Genre presets only: describe a style, never a specific artist or recording.
STYLES = {
    "rockabilly": ("Upbeat 1950s rockabilly Christmas song, the traditional carol \"{song}\" in {language}. "
                   "Warm, smooth adult male crooner lead vocal with a friendly smile, light backing vocals on the chorus, "
                   "twangy clean electric guitar, upright slap bass, brushed swing drums, sleigh bells, "
                   "bouncy shuffle rhythm, vintage polished studio recording."),
}

lang_id, strengths, out = sys.argv[1], [float(s) for s in sys.argv[2].split(",") if s], Path(sys.argv[3])
style = sys.argv[4] if len(sys.argv) > 4 else "singalong"
entry = {e["id"]: e for e in json.loads(Path("data/languages.json").read_text(encoding="utf-8"))}[lang_id]
work = Path("out/ace-karaoke")
t = build_karaoke_audio_and_timings(entry, work)
out.mkdir(parents=True, exist_ok=True)
subprocess.run(["ffmpeg", "-y", "-i", str(work / "final_audio.m4a"), "-ar", "48000", "-ac", "2", str(out / "karaoke.wav")],
               check=True, capture_output=True)
key = t["backing"].split("key ")[1].split(",")[0].split()  # e.g. ["7", "major"]
song = entry["song_title"].split("(")[0].strip()
job = {
    "lyrics": "[verse]\n" + "\n".join(l["native"] for l in entry["lyrics_lines"]),
    "caption": STYLES[style].format(song=song, language=entry["language"]) if style != "singalong" else (f"Joyful family Christmas sing-along of the traditional carol \"{song}\" in {entry['language']}. "
                "Warm, bright, smiling lead vocal with a light children's choir on the chorus, natural human singing, "
                "clear diction, festive band with piano, bass, soft drums and sleigh bells, polished studio recording."),
    "language": LANG.get(lang_id[:2], "unknown"),
    "bpm": int(MELODIES[entry["melody_id"]]["bpm"]),
    "key": f"{NOTE[int(key[0]) % 12]} {key[1].capitalize()}",
    "duration": round(float(t["total_duration"]), 1),
    "strengths": strengths,
    "seed": 42,
}
(out / "job.json").write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
print("[ace-job]", json.dumps({k: v for k, v in job.items() if k != "lyrics"}, ensure_ascii=False))
