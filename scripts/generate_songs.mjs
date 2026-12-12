// Generate sung Christmas song tracks (two variants per country: warm solo = "generic", festive party = "festive") with Gemini TTS and cache them under assets/songs/<id>/<slug>.wav.
// Existing files are never regenerated, so the free tier quota (10 requests/day/model) is spent only on new tracks.
//
// Env:
//   GEMINI_API_KEY    required
//   GEMINI_TTS_MODEL  default gemini-3.8-flash-tts
//   SONG_IDS          comma list of catalog ids (default: all entries with gemini_singing.enabled)
//   SONG_NAMES        comma list of names to render in addition to the generic version
//                     (default: every entry's popular_names, only after all generic tracks exist
//                     and data/upload_queue.json settings.names_generate (pre-generate only)
//                     or settings.names_enabled (generate and publish) is true)
//   MAX_REQUESTS      budget for this run (default 10)
// Tracks are stored as Opus (.opus, ~10x smaller than WAV); legacy .wav files are converted on start.
import fs from "node:fs";
import path from "node:path";
import { execFileSync } from "node:child_process";

const KEY = process.env.GEMINI_API_KEY;
if (!KEY) throw new Error("GEMINI_API_KEY is not set");
const MODEL = process.env.GEMINI_TTS_MODEL || "gemini-3.8-flash-tts";
const MAX_REQUESTS = Number(process.env.MAX_REQUESTS || 10);
const list = (v) => (v || "").split(",").map((x) => x.trim()).filter(Boolean);

const catalog = JSON.parse(fs.readFileSync("data/languages.json", "utf8"));
const ids = list(process.env.SONG_IDS);
const explicitNames = list(process.env.SONG_NAMES);
const entries = catalog.filter((e) => e.gemini_singing?.enabled && (!ids.length || ids.includes(e.id)));
const songDir = (id) => path.join("assets", "songs", id);
const trackExists = (id, slug) => [".opus", ".wav"].some((ext) => fs.existsSync(path.join(songDir(id), slug + ext)));

function toOpus(wavFile) {
  const out = wavFile.replace(/.wav$/, ".opus");
  execFileSync("ffmpeg", ["-y", "-loglevel", "error", "-i", wavFile, "-c:a", "libopus", "-b:a", "64k", out]);
  fs.unlinkSync(wavFile);
  return out;
}
// One-time migration of legacy WAV tracks.
for (const id of fs.existsSync("assets/songs") ? fs.readdirSync("assets/songs") : []) {
  for (const file of fs.readdirSync(songDir(id))) if (file.endsWith(".wav")) console.log(`[opus] ${toOpus(path.join(songDir(id), file))}`);
}

// Work list: generic tracks first; popular names start only once every generic track exists,
// round-robin across languages so each language gets its first name before any gets a second one.
// SONG_NAMES given: only those variants ("generic" selects the plain track), so a forced
// regeneration of one variant never overwrites the hand-picked generic take.
const jobs = explicitNames.length
  ? (explicitNames.includes("generic") ? entries.map((e) => ({ entry: e, name: "" })) : [])
  : entries.map((e) => ({ entry: e, name: "" }));
const genericsDone = entries.every((e) => trackExists(e.id, "generic"));
if (explicitNames.length) {
  for (const e of entries) for (const n of explicitNames.filter((x) => x !== "generic")) jobs.push({ entry: e, name: n });
} else if (genericsDone && ((st) => st?.names_generate || st?.names_enabled)(JSON.parse(fs.readFileSync("data/upload_queue.json", "utf8")).settings)) {
  const depth = Math.max(0, ...entries.map((e) => (e.popular_names || []).length));
  for (let i = 0; i < depth; i++) for (const e of entries) if (e.popular_names?.[i]) jobs.push({ entry: e, name: e.popular_names[i].native });
}

// Keep in sync with scripts/lyrics.py (song_slug / resolve_lines).
function songSlug(name) {
  if (!name.trim()) return "generic";
  const ascii = name.normalize("NFKD").replace(/[^\x00-\x7f]/g, "");
  const slug = ascii.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
  return slug || "u" + [...name.trim()].map((c) => c.codePointAt(0).toString(16)).join("-");
}
function stripName(t) {
  return t.replaceAll("{NAME}", "").replace(/\s+([,.!?，。！、])/g, "$1").replace(/([,，、])\s*([,，、.!?。！])/g, "$2").replace(/\s{2,}/g, " ").trim();
}
function songText(entry, name) {
  const female = (entry.popular_names || []).find((p) => p.native === name)?.gender === "f";
  return entry.lyrics_lines
    .map((l) => {
      if (!name.trim()) return l.generic_native || stripName(l.native);
      const tpl = female && l.native_female ? l.native_female : l.native;
      return tpl.replaceAll("{NAME}", name);
    })
    .join(" ");
}
function findAudio(node) {
  if (!node || typeof node !== "object") return null;
  if (typeof node.data === "string" && (node.type === "audio" || /audio/.test(node.mime_type || node.mimeType || ""))) return node.data;
  for (const v of Object.values(node)) { const f = findAudio(v); if (f) return f; }
  return null;
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Each country's own public-domain Christmas song, in two performance styles.
const VARIANT_STYLE = {
  "": { voice: "Kore", mood: "a happy, radiant, smiling female solo voice, warm and festive, full of Christmas joy, like singing for the family around the tree on Christmas Eve" },
  festive: { voice: "Leda", mood: "a very cheerful, bubbly, upbeat female voice, lively and playful, bright and bouncy, like the best moment of a happy family Christmas party" },
  kids: { voice: "Leda", mood: "a joyful, light, young and innocent voice singing like a child in a school Christmas concert, bright, sweet and enthusiastic, natural and unprocessed", choir: ["Leda", "Aoede", "Zephyr"] },
};
function variantOf(name) { return VARIANT_STYLE[name] || VARIANT_STYLE[""]; }
const TAKES = Math.max(1, Number(process.env.TAKES || 1));
const FORCE = process.env.FORCE === "true";

// Children's choir: no pitch/formant effects (they sound robotic). Each choir voice is a
// separate real performance (<slug>.opus, <slug>.layer2.opus, ...); the renderer aligns
// every layer to the score's beat grid and blends them into an ensemble.
function singingStyle(entry, name = "") {
  const v = variantOf(name);
  if (entry.gemini_singing.style) return `${entry.gemini_singing.style} Performance: ${v.mood}.`;
  const song = entry.song_title.split("(")[0].trim();
  return `Sing (do not speak) the traditional Christmas song "${song}" with its own traditional melody exactly as it is sung in ${entry.country}, ` +
    `in tune and on rhythm, in ${entry.language}. Performance: ${v.mood}.`;
}

async function sing(entry, text, name = "", voiceOverride = "") {
  const body = {
    model: MODEL,
    input: [{ type: "user_input", content: [{ type: "text", text, annotations: [{ type: "speech_metadata", style: singingStyle(entry, name) }] }] }],
    response_format: { type: "audio", mime_type: "audio/wav", sample_rate: 24000 },
    generation_config: { speech_config: [{ voice: voiceOverride || (name ? variantOf(name).voice : entry.gemini_singing.voice) || "Kore" }] },
  };
  for (let attempt = 1; attempt <= 4; attempt++) {
    const res = await fetch("https://generativelanguage.googleapis.com/v1beta/interactions", {
      method: "POST",
      headers: { "x-goog-api-key": KEY, "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (res.ok) {
      const data = findAudio(await res.json());
      if (!data) throw new Error("response contained no audio");
      return Buffer.from(data, "base64");
    }
    const err = (await res.text()).slice(0, 200);
    if (res.status === 429 && /per day/i.test(err)) throw Object.assign(new Error("daily quota exhausted"), { quota: true });
    if (res.status === 429 || res.status === 503) { console.log(`[retry] HTTP ${res.status} (${attempt})`); await sleep(30000 * attempt); continue; }
    throw new Error(`HTTP ${res.status}: ${err}`);
  }
  throw new Error("gave up after retries");
}

let used = 0, created = 0;
for (const { entry, name } of jobs) {
  const slug = songSlug(name);
  if (trackExists(entry.id, slug) && !(FORCE && ids.length)) continue;
  let quotaHit = false;
  const choir = variantOf(name).choir;
  const passes = choir ? choir.length : TAKES;
  for (let take = 1; take <= passes; take++) {
    if (used >= MAX_REQUESTS) { console.log(`[budget] reached ${MAX_REQUESTS} requests`); quotaHit = true; break; }
    used++;
    const file = choir ? (take === 1 ? `${slug}.wav` : `${slug}.layer${take}.wav`)
      : TAKES > 1 ? `${slug}.take${take}.wav` : `${slug}.wav`;
    const wav = path.join(songDir(entry.id), file);
    try {
      const audio = await sing(entry, songText(entry, name), name, choir ? choir[take - 1] : "");
      fs.mkdirSync(path.dirname(wav), { recursive: true });
      fs.writeFileSync(wav, audio);
      created++;
      console.log(`[ok] ${toOpus(wav)}`);
    } catch (e) {
      console.log(`[fail] ${entry.id}/${slug}: ${e.message}`);
      if (e.quota) { quotaHit = true; break; }
    }
    await sleep(22000); // free tier: 3 requests per minute
  }
  if (quotaHit) break;
}
console.log(`[songs] created=${created} requests=${used} model=${MODEL}`);
