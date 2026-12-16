"""YouTube metadata for Christmas song videos: bilingual description (song language first, English
below), search-friendly titles and tags, and localization settings.

Each country has one public-domain Christmas song in two versions ("variants"): the default
warm solo (name == "") and a festive party version (name == variant id, e.g. "festive")."""

from __future__ import annotations

TITLE_MAX = 100
TAGS_MAX_CHARS = 450  # YouTube allows 500 characters; keep headroom for separators.
DIVIDER = "━━━━━━━━━━━━━━━━━━━━"

AI_DISCLOSURE = (
    "ℹ️ The vocals were generated with AI (Google Gemini text-to-speech) and are disclosed as altered or "
    "synthetic content. The song is traditional / public domain; music arranged and synthesized for this video."
)
KARAOKE_NOTE = (
    "ℹ️ Instrumental karaoke: no vocals, the melody is played so you can sing along. The song is traditional / "
    "public domain; music arranged and synthesized for this video."
)
SUBSCRIBE_LINE = "🔔 Subscribe for Christmas songs from every country, sung in their original language with lyrics."

VARIANTS = {
    "": {"label": "Sung Christmas Carol with Lyrics", "short": "Christmas Song", "emoji": "🎄"},
    "festive": {"label": "Festive Party Version with Lyrics", "short": "Festive Christmas Song", "emoji": "🎉"},
    "kids": {"label": "Children's Choir with Lyrics", "short": "Kids Christmas Choir", "emoji": "⭐"},
    "karaoke": {"label": "Karaoke Instrumental with Lyrics", "short": "Christmas Karaoke", "emoji": "🎤"},
    "family": {"label": "Family Sing-Along", "short": "Christmas Sing-Along", "emoji": "🎶"},
}


def song_native_title(entry: dict) -> str:
    return entry["song_title"].split("(")[0].strip()


def _language_en(entry: dict) -> str:
    return entry.get("youtube", {}).get("language_en") or entry["language"]


def _language_short(entry: dict) -> str:
    return _language_en(entry).split("(")[0].strip()


def _variant(name: str) -> dict:
    return VARIANTS.get(name, VARIANTS[""])


def _fit(title: str, fallback: str) -> str:
    return title if len(title) <= TITLE_MAX else fallback[:TITLE_MAX]


def _is_english(entry: dict) -> bool:
    return entry.get("youtube", {}).get("hl", "").startswith("en")


def build_title(entry: dict, name: str, short: bool) -> str:
    song = song_native_title(entry)
    en = entry.get("english_title", "")
    lang = _language_short(entry)
    v = _variant(name)
    if short:
        kind = "Christmas Karaoke" if name == "karaoke" else "Christmas Song"
        return _fit(f"{song} {v['emoji']} {kind} in {lang} #Shorts", f"{song} {v['emoji']} #Shorts")
    if _is_english(entry):
        return _fit(f"{song} {v['emoji']} {v['label']}", f"{song} {v['emoji']} Christmas Song")
    english = f" ({en})" if en and en.lower() != song.lower() else ""
    return _fit(
        f"{song}{english} {v['emoji']} Christmas Song in {lang} · {v['label'].replace(' with Lyrics', '')}",
        f"{song} {v['emoji']} {v['short']} in {lang} with Lyrics",
    )


def _hashtags(entry: dict, short: bool) -> str:
    lang = "".join(_language_short(entry).split())
    tags = ["#Christmas", "#ChristmasSongs", "#ChristmasCarols"]
    if not _is_english(entry):
        tags.insert(1, f"#ChristmasIn{lang}")
    if short:
        tags.append("#Shorts")
    return " ".join(tags)


def build_description(entry: dict, name: str, lines: list[dict], short: bool) -> str:
    yt = entry.get("youtube", {})
    song = song_native_title(entry)
    en = entry.get("english_title", "")
    lang = _language_en(entry)
    native_lyrics = "\n".join(line["native"] for line in lines)
    festive = name == "festive"

    parts: list[str] = []
    intro = yt.get("intro_native_festive") if festive and yt.get("intro_native_festive") else yt.get("intro_native", "")
    if intro:
        parts.append(intro)
    parts.append(f"🎵 {song} · {entry['country']}\n{yt.get('lyrics_label', 'Lyrics')}:\n{native_lyrics}")

    if not _is_english(entry):
        mood = {"festive": "a joyful, festive party version", "kids": "a children's choir version",
                "karaoke": "an instrumental karaoke version (no vocals) for you to sing",
                "family": "a warm family sing-along version"}.get(name, "a warm, elegant solo version")
        english = [
            f"{DIVIDER}\n🇬🇧 English",
            f"Christmas song in {lang}: “{song}”" + (f" ({en})" if en else "")
            + f" is a traditional Christmas song sung in {entry['country']}. This is {mood}, sung in the original "
            "language and melody, with on-screen lyrics"
            + (f", {yt['romanization']}" if yt.get("romanization") else "")
            + " and English translation. Merry Christmas! 🎄",
        ]
        roman_lines = [line["romanized"] for line in lines if line.get("romanized")]
        if roman_lines:
            english.append(f"Pronunciation ({yt.get('romanization', 'romanized')}):\n" + "\n".join(roman_lines))
        trans_lines = [line["translation"] for line in lines if line.get("translation")]
        if trans_lines:
            english.append("English translation:\n" + "\n".join(trans_lines))
        parts.extend(english)
    credits = entry.get("credits")
    if credits:
        parts.append(f"Credits: {credits}")
    parts.append(SUBSCRIBE_LINE)
    parts.append(KARAOKE_NOTE if name == "karaoke" else AI_DISCLOSURE)
    parts.append(_hashtags(entry, short))
    return "\n\n".join(parts)[:5000]


def build_tags(entry: dict, name: str, short: bool) -> list[str]:
    yt = entry.get("youtube", {})
    song = song_native_title(entry)
    en = entry.get("english_title", "")
    lang = _language_short(entry).lower()
    country = entry["country"]
    candidates: list[str] = [song]
    if en:
        candidates += [en, f"{en} lyrics", f"{en} in {lang}"]
    candidates += yt.get("search_native", [])
    if name == "festive":
        candidates += ["festive christmas song", "christmas party song"]
    if name == "kids":
        candidates += ["children's choir christmas", "kids christmas songs"]
    if name == "karaoke":
        candidates += ["christmas karaoke", f"{en or song} karaoke", "instrumental with lyrics", "sing along"]
    if not _is_english(entry):
        candidates += [
            f"christmas song in {lang}",
            f"{lang} christmas songs",
            f"{lang} christmas carol",
            f"merry christmas in {lang}",
            f"{country} christmas song",
        ]
    candidates += ["christmas songs", "christmas carols with lyrics", "christmas music"]
    if short:
        candidates.append("shorts")

    tags: list[str] = []
    total = 0
    for tag in candidates:
        tag = " ".join(tag.replace("<", "").replace(">", "").split())
        if not tag or tag.lower() in (t.lower() for t in tags):
            continue
        cost = len(tag) + (2 if " " in tag else 0) + 1
        if total + cost > TAGS_MAX_CHARS:
            break
        tags.append(tag)
        total += cost
    return tags


def build_localizations(entry: dict, name: str, lines: list[dict], short: bool) -> dict:
    yt = entry.get("youtube", {})
    if not yt.get("hl") or yt["hl"].startswith("en"):
        return {}
    en = entry.get("english_title") or "Christmas Song"
    title = f"{en} in {_language_short(entry)} {_variant(name)['emoji']} {song_native_title(entry)}" + (" #Shorts" if short else "")
    description = build_description(entry, name, lines, short).split(f"{DIVIDER}\n🇬🇧 English\n\n", 1)[-1]
    return {"en": {"title": title[:TITLE_MAX], "description": description}}


def build_metadata(entry: dict, name: str, lines: list[dict], short: bool) -> dict:
    yt = entry.get("youtube", {})
    playlist = f"Christmas Songs in {_language_en(entry)} · {song_native_title(entry)}"
    return {
        "title": build_title(entry, name, short),
        "description": build_description(entry, name, lines, short),
        "tags": build_tags(entry, name, short),
        "default_language": yt.get("hl"),
        "localizations": build_localizations(entry, name, lines, short),
        "playlist_title": f"{playlist} · Shorts" if short else playlist,
    }
