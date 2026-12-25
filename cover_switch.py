"""Cover Switch: turn a transcribed ABC score into a cover by another singer in another style.

Sits between the score (SheetSage2 / a score box) and ACE Music Flash Generate Music. It moves the
vocal line or the whole key with ACE's own transposing code (ace_transpose.py, Apache-2.0, copied
unchanged from github.com/ACE-Music/ACE-Music-V1-Flash, acemusic/cover/transpose.py), simplifies or
removes chord names, and writes the caption and the lyric section notes for the chosen style.
The melody's intervals and rhythm are never changed.
"""

import re
import statistics

from . import ace_transpose as T

STYLE_KEEP = "Keep (use my caption)"
SINGERS = ["Keep", "Female", "Male"]
OCTAVES = ["Auto", "None", "Up one octave", "Down one octave"]
KEY_SHIFTS = ["0 (keep key)"] + [f"+{n}" for n in range(1, 13)] + [f"-{n}" for n in range(1, 13)]
CHORDS = ["Auto (by style)", "Keep", "Simplify", "Remove"]
TEMPOS = ["Keep", "Style tempo"]
TAGS = ["Add style notes", "Leave as written"]
MODELS = ["ACE Music Flash", "YuE2"]
LANGUAGES = ["English", "Spanish", "French", "German", "Italian", "Portuguese", "Japanese", "Korean", "Chinese", "(not named)"]
# Median of the sung notes (MIDI number) below this reads as a male lead in a SheetSage2 score.
MALE_BELOW = 70
# A female cover of a male song is raised an octave only when the sung middle is below this (C5).
FEMALE_FROM = 72


def _s(sound, voice, band, mood, mix, bpm, chords, verse, chorus, bridge, intro, outro):
    return dict(sound=sound, voice=voice, band=band, mood=mood, mix=mix, bpm=bpm, chords=chords,
                verse=verse, chorus=chorus, bridge=bridge, intro=intro, outro=outro)


STYLES = {
    "Nu metal": _s(
        "Nu metal, late 1990s",
        "{g} lead vocal, tense and menacing in the verses, raspy full-chest belting with a screamed edge in the choruses",
        "Distorted seven-string guitars tuned low, thick syncopated chugging riffs, tight palm-muted chugs under the verses, distorted five-string bass, heavy kick, dry cracking snare",
        "Dark, tense, explosive", "Dry, punchy production, wide stereo guitars", (85, 115), "Simplify",
        "Tense Menacing {g} Vocal, Palm-Muted Down-Tuned Chugs, Heavy Bass", "Belted Raspy {g} Vocal, Full Band, Heavy Riff", "Screamed {g} Vocal, Heavy Breakdown",
        "Heavy Down-Tuned Distorted Riff", "Heavy Riff, Feedback"),
    "Thrash metal": _s(
        "Thrash metal, 1980s",
        "{g} lead vocal, aggressive and snarling, shouted gang-vocal choruses",
        "Fast palm-muted down-picked rhythm guitars, twin harmonised lead guitars, galloping bass, double-kick drums, sharp snare",
        "Fierce, relentless, urgent", "Tight, scooped-mid guitar production, dry drums", (150, 200), "Simplify",
        "Snarled {g} Vocal, Palm-Muted Riff", "Shouted {g} Vocal, Gang Vocals, Full Band", "Half-Time Breakdown, Lead Guitar",
        "Fast Palm-Muted Distorted Riff Intro", "Fast Riff, Hard Stop"),
    "Hard rock": _s(
        "Hard rock, arena sound",
        "{g} lead vocal, gritty and powerful, big belted choruses with stacked backing vocals",
        "Crunchy overdriven electric guitars, driving bass, hard-hitting live drums, a melodic guitar solo",
        "Bold, energetic, anthemic", "Big live-room production, wide guitars", (100, 140), "Simplify",
        "Gritty {g} Vocal, Driving Riff", "Belted {g} Vocal, Stacked Harmonies, Full Band", "Guitar Solo Build",
        "Guitar Riff Intro", "Big Ending, Ringing Chords"),
    "Punk rock": _s(
        "Punk rock, fast and raw",
        "{g} lead vocal, shouted and sneering, group-shout choruses",
        "Buzzsaw power-chord guitars, fast picked bass, driving straight-ahead drums",
        "Reckless, loud, fun", "Raw garage production", (160, 200), "Simplify",
        "Sneering {g} Vocal, Power Chords", "Shouted {g} Vocal, Group Shouts, Full Band", "Bass and Drums Break",
        "Four-Count, Fast Guitars", "Fast Ending, Hard Stop"),
    "Grunge": _s(
        "Grunge, early 1990s",
        "{g} lead vocal, weary and mumbled in the verses, hoarse strained shouting in the choruses",
        "Sludgy fuzz guitars, quiet-loud dynamics, thick bass, heavy loose drums",
        "Brooding, raw, cathartic", "Unpolished live production", (80, 125), "Simplify",
        "Mumbled Weary {g} Vocal, Murky Overdriven Guitar", "Hoarse Shouted {g} Vocal, Fuzz Guitars, Full Band", "Feedback and Noise Break",
        "Sludgy Fuzz Guitar Riff Intro", "Feedback Fade"),
    "Modern pop": _s(
        "Modern pop, radio-ready",
        "{g} lead vocal, clear and intimate in the verses, bright layered hooks in the choruses, soft backing harmonies",
        "Polished synths, clean electric guitar, punchy programmed drums, deep sub bass, hand claps",
        "Catchy, bright, emotional", "Glossy, wide, modern production", (90, 125), "Simplify",
        "Intimate {g} Vocal, Sparse Synths", "Bright Layered {g} Vocal, Full Production", "Stripped-Back {g} Vocal, Building Drums",
        "Soft Synth Intro", "Vocal Hook Fade"),
    "Country pop": _s(
        "Country pop, storytelling",
        "{g} lead vocal, warm and conversational with a light twang, sweet stacked harmonies in the choruses",
        "Strummed acoustic guitar, banjo, pedal steel, fiddle, clean electric guitar, steady live drums, warm bass",
        "Heartfelt, bright, nostalgic", "Clean Nashville production", (90, 130), "Simplify",
        "Conversational {g} Vocal, Acoustic Guitar", "Bright {g} Vocal, Stacked Harmonies, Full Band", "Soft {g} Vocal, Pedal Steel",
        "Acoustic Guitar and Banjo Intro", "Acoustic Guitar Ending"),
    "Synth-pop (1980s)": _s(
        "Synth-pop, 1980s",
        "{g} lead vocal, cool and melodic, airy doubled choruses",
        "Analog synth pads, arpeggiated synth bass, gated-reverb drum machine, bright synth lead",
        "Nostalgic, dreamy, danceable", "Wide, reverb-rich 1980s production", (105, 130), "Simplify",
        "Cool {g} Vocal, Synth Bass", "Airy Doubled {g} Vocal, Full Synths", "Synth Solo",
        "Arpeggiated Synth Intro", "Synth Fade"),
    "Acoustic folk": _s(
        "Acoustic folk, intimate",
        "{g} lead vocal, soft, close and unadorned, gentle harmony vocals",
        "Fingerpicked acoustic guitar, upright bass, light brushed percussion, a little mandolin",
        "Warm, tender, reflective", "Natural room sound, no heavy processing", (70, 110), "Keep",
        "Soft {g} Vocal, Fingerpicked Guitar", "Warm {g} Vocal, Gentle Harmonies", "Hushed {g} Vocal, Guitar Only",
        "Fingerpicked Guitar Intro", "Guitar Ending"),
    "R&B / soul": _s(
        "Contemporary R&B with a soul feel",
        "{g} lead vocal, smooth and expressive with melismatic runs, lush stacked harmonies",
        "Electric piano, deep warm bass, crisp laid-back drums, soft guitar licks, strings",
        "Sensual, smooth, heartfelt", "Warm, polished production", (65, 100), "Keep",
        "Smooth {g} Vocal, Electric Piano", "Soaring {g} Vocal, Lush Harmonies", "Ad-Libbed {g} Vocal Runs",
        "Electric Piano Intro", "Ad-Lib Fade"),
    "Jazz ballad": _s(
        "Jazz ballad, small combo",
        "{g} lead vocal, warm, relaxed and behind the beat",
        "Piano, upright bass, brushed drums, muted trumpet",
        "Smoky, romantic, late-night", "Warm, close club recording", (55, 90), "Keep",
        "Warm {g} Vocal, Piano", "Expressive {g} Vocal, Full Combo", "Muted Trumpet Solo",
        "Piano Intro", "Slow Piano Ending"),
    "Reggae": _s(
        "Roots reggae",
        "{g} lead vocal, laid-back and soulful, call-and-response harmony vocals",
        "Off-beat skank guitar, deep melodic bass, one-drop drums, organ bubble, horn stabs",
        "Relaxed, sunny, uplifting", "Warm, bass-heavy production", (65, 95), "Simplify",
        "Laid-Back {g} Vocal, Skank Guitar", "Soulful {g} Vocal, Harmony Vocals, Horns", "Dub Break, Bass and Drums",
        "Drum Fill, Organ Intro", "Dub Fade"),
    "EDM / dance pop": _s(
        "EDM dance pop, festival sound",
        "{g} lead vocal, bright and catchy, chopped vocal hooks in the drops",
        "Sidechained supersaw synths, four-on-the-floor kick, big risers, punchy bass, claps",
        "Euphoric, energetic, uplifting", "Loud, clean club production", (118, 132), "Simplify",
        "Intimate {g} Vocal, Filtered Synths", "Soaring {g} Vocal, Build Into Drop", "Breakdown, Soft {g} Vocal, Riser",
        "Filtered Synth Intro", "Synth Fade"),
    "Orchestral ballad": _s(
        "Cinematic orchestral ballad",
        "{g} lead vocal, tender at first, soaring and powerful at the climax",
        "Grand piano, sweeping strings, French horns, timpani, soft choir",
        "Epic, emotional, moving", "Wide concert-hall sound", (55, 85), "Keep",
        "Tender {g} Vocal, Piano", "Soaring {g} Vocal, Full Orchestra", "Quiet {g} Vocal, Strings Only",
        "Piano and Strings Intro", "Orchestral Ending"),
}


# What the band plays at each level of a song: quiet, medium, loud; then the style's usual voice (a key of VOCALS).
# Which level a stanza gets comes from the song (Section Lyrics measures it on the original), not from the style.
LADDERS = {
    "Nu metal": ("Palm-Muted Down-Tuned Chugs, Sparse Drums", "Syncopated Chugging Riff, Heavy Bass", "Full Band, Wall Of Distorted Guitars", "Harsh"),
    "Thrash metal": ("Tight Palm-Muted Riff, Half-Time Drums", "Fast Palm-Muted Riff", "Full Speed, Double-Kick Drums, Gang Vocals", "Harsh"),
    "Hard rock": ("Overdriven Guitar Held Back, Steady Drums", "Driving Guitar Riff", "Full Band, Stacked Harmonies", "Raspy"),
    "Punk rock": ("Bass And Drums, Muted Power Chords", "Power Chords, Driving Drums", "Full Band, Group Shouts", "Raspy"),
    "Grunge": ("Murky Overdriven Guitar, Loose Drums", "Sludgy Guitar Riff", "Fuzz Guitars, Full Band", "Raspy"),
    "Modern pop": ("Sparse Synths", "Synths And Programmed Drums", "Full Production, Layered Hooks", "Clear"),
    "Country pop": ("Acoustic Guitar", "Acoustic Guitar, Steady Drums, Pedal Steel", "Full Band, Stacked Harmonies", "Twang"),
    "Synth-pop (1980s)": ("Synth Pad And Bass", "Synth Bass, Drum Machine", "Full Synths, Bright Lead", "Clear"),
    "Acoustic folk": ("Fingerpicked Guitar Only", "Fingerpicked Guitar, Upright Bass", "Strummed Guitar, Harmony Vocals", "Breathy"),
    "R&B / soul": ("Electric Piano", "Electric Piano, Laid-Back Drums", "Full Band, Lush Harmonies, Strings", "Soulful"),
    "Jazz ballad": ("Piano Only", "Piano, Upright Bass, Brushed Drums", "Full Combo, Muted Trumpet", "Crooned"),
    "Reggae": ("Bass And Organ Bubble", "Skank Guitar, One-Drop Drums", "Full Band, Horns, Harmony Vocals", "Soulful"),
    "EDM / dance pop": ("Filtered Synths", "Rising Synths, Build", "Drop, Full Synths, Four-On-The-Floor Kick", "Clear"),
    "Orchestral ballad": ("Piano", "Piano And Strings", "Full Orchestra, Timpani, Choir", "Belted"),
}
# A voice: how the caption describes it, then how it sings a quiet, a medium and a loud stanza.
VOCALS = {
    # The first text is what the description says when the song's own levels give no verse / chorus contrast: it still
    # names the verses and the choruses, because the description is where a model reads how the voice changes (user 2026-12-25).
    "Clear": ("clear and controlled in the verses, bright and powerful in the choruses", "Soft Clear", "Clear Confident", "Powerful Clear Belted"),
    "Raspy": ("low and gritty in the verses, raspy full-chest belting in the choruses", "Low Gritty", "Raspy", "Raspy Full-Chest Belted"),
    "Harsh": ("tense and menacing in the verses, raspy belting with a screamed edge in the choruses", "Tense Menacing", "Snarled", "Screamed Raspy Belted"),
    "Breathy": ("soft, breathy and close in the verses, airy and soaring in the choruses", "Whispered Breathy", "Breathy", "Airy Soaring"),
    "Crooned": ("warm, relaxed crooning behind the beat in the verses, big sustained notes in the choruses", "Hushed Crooned", "Warm Crooned", "Big Sustained Crooned"),
    "Belted": ("tender and restrained in the verses, soaring full belting in the choruses", "Tender Restrained", "Strong", "Soaring Full Belted"),
    "Twang": ("warm and conversational with a light twang in the verses, bright twangy belting in the choruses", "Soft Conversational", "Twangy", "Bright Twangy Belted"),
    "Soulful": ("smooth and hushed in the verses, soaring soulful belting with melismatic runs in the choruses", "Smooth Hushed", "Soulful", "Soaring Soulful Belted"),
}
VOCAL_AUTO = "Auto (the style's usual voice)"
VOCAL_STYLES = [VOCAL_AUTO] + list(VOCALS)
LEVELS = ("quiet", "medium", "loud")
_MARK = re.compile(r"\s*\((quiet|medium|loud)\)\s*$", re.I)
_TAG = re.compile(r"^(\s*)\[([^\]]+)\][ \t]*$", re.M)


def split_tag(inside: str):
    """('Verse 1', 'quiet') of a tag's text `Verse 1 (quiet)`; the level is None when the tag names none."""
    m = _MARK.search(inside)
    return (inside[:m.start()].strip(), m[1].lower()) if m else (inside.strip(), None)


def tag_levels(lyrics: str):
    return [lvl for lvl in (split_tag(m[2])[1] for m in _TAG.finditer(lyrics) if " - " not in m[2]) if lvl]


def strip_levels(lyrics: str, plain: bool = False) -> str:
    """Tags without their (quiet) / (medium) / (loud) word. plain: a marked tag becomes YuE2's own form, [Verse] / [Chorus]."""

    def tag(m):
        name, level = split_tag(m[2])
        if not level:
            return m[0]
        if plain:   # YuE2's official tags are plain and unnumbered: [Verse], [Chorus] (yue2 skill, lyrics.md)
            name = re.sub(r"\s*\d+$", "", name).title()
        return f"{m[1]}[{name}]"

    return _TAG.sub(tag, lyrics)


def tag_parts(lyrics: str):
    """[('verse' | 'chorus', level or None)] of each verse and chorus tag, in order (a pre-chorus counts as a verse)."""
    out = []
    for m in _TAG.finditer(lyrics):
        name, level = split_tag(m[2].split(" - ")[0])
        low = name.lower()
        kind = "verse" if low.startswith("pre") or "verse" in low else "chorus" if "chorus" in low else None
        if kind:
            out.append((kind, level))
    return out


def by_section(parts):
    """(the verses' level, the choruses' level): the level most stanzas of each kind have, None when there is none of that
    kind. A tag with no level counts as medium for a verse and loud for a chorus."""

    def most(kind, default):
        got = [level or default for k, level in parts if k == kind]
        return min(set(got), key=lambda x: (-got.count(x), LEVELS.index(x))) if got else None

    return most("verse", "medium"), most("chorus", "loud")


def in_sections(rungs, verse, chorus) -> str:
    """'snarled in the verses, screamed raspy belted in the choruses' from the three rungs (quiet, medium, loud)."""
    v = rungs[LEVELS.index(verse)].lower() if verse else None
    c = rungs[LEVELS.index(chorus)].lower() if chorus else None
    if v and c and v != c:
        return f"{v} in the verses, {c} in the choruses"
    return f"{v or c} throughout"


def dynamics(levels) -> str:
    """One caption sentence for how the song moves, from its stanzas' levels; '' when they say nothing."""
    have = set(levels)
    if not have:
        return ""
    if have == {"loud"}:
        return "Full intensity from start to finish"
    if have == {"quiet"}:
        return "Restrained and intimate throughout"
    if "quiet" in have and "loud" in have:
        return "Quiet passages that build into loud, full ones"
    if "loud" in have:
        return "Some passages held back, others big and full"
    return ""


def _g(text: str, singer: str) -> str:
    text = re.sub(r"\s+", " ", text.replace("{g}", singer if singer in ("Female", "Male") else "")).strip()
    return text[:1].upper() + text[1:]


# --- reading the score ----------------------------------------------------------------------


def _vocal_lines(abc: str):
    """(line index, body) of each line of music sung by the vocal voice (every line if no voices)."""
    target = T.vocal_voice(abc)
    for i, (line, music, voice) in enumerate(T._lines_by_voice(abc)):
        if music and (target is None or voice == target):
            yield i, line.partition("%")[0]


def vocal_stats(abc: str):
    """Approximate MIDI numbers of the sung notes (explicit accidentals only), and the bar count."""
    pitches, bars = [], 0
    for _, body in _vocal_lines(abc):
        for m in T._TOKEN.finditer(body):
            if m["letter"]:
                pitches.append(60 + 12 * T._height(m["letter"], m["marks"]) + T.NATURAL[m["letter"].upper()]
                               + T.ACCIDENTAL.get(m["acc"] or "", 0))
        plain = re.sub(r'"[^"]*"|\[[A-Za-z]:[^\]]*\]', "", body)
        for seg in re.split(r"[|:\]\[]+", plain):
            seg = seg.strip()
            if seg:
                rest = re.fullmatch(r"Z(\d*)", seg)
                bars += int(rest[1] or 1) if rest else 1
    return pitches, bars


NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _name(midi: int) -> str:
    return f"{NAMES[midi % 12]}{midi // 12 - 1}"


def _field(abc: str, letter: str):
    m = re.search(rf"^{letter}:\s*(.*?)\s*$", abc, re.M)
    return m[1] if m else None


def tempo(abc: str):
    m = re.search(r"^Q:\s*(?:(\d+)/(\d+)\s*=\s*)?(\d+)", abc, re.M)
    if not m:
        return None
    unit = int(m[1]) / int(m[2]) if m[1] else 0.25
    return int(m[3]) * unit / 0.25  # quarter notes per minute


def seconds(abc: str, bars: int):
    q, metre = tempo(abc), re.match(r"(\d+)/(\d+)", _field(abc, "M") or "")
    if not q or not bars:
        return 0.0
    per_bar = int(metre[1]) * 4 / int(metre[2]) if metre else 4
    return round(bars * per_bar * 60 / q, 1)


# --- changing the score ---------------------------------------------------------------------


def _triad(name: str) -> str:
    text = name[1:-1]
    m = re.match(r"([A-G][#b]?)(.*)$", text)
    if not text or text[0] in "^_<>@" or not m:
        return name
    rest = m[2].split("/")[0]
    low = rest.lower()
    if "dim" in low or "m7b5" in low or "ø" in rest or low.startswith("o"):
        kind = "dim"
    elif "aug" in low or rest.startswith("+"):
        kind = "aug"
    elif rest.startswith("m") and not low.startswith("maj"):
        kind = "m"
    else:
        kind = ""
    return f'"{m[1]}{kind}"'


def set_chords(abc: str, mode: str) -> str:
    """Chord names made plain triads ("Simplify") or taken out ("Remove"); notes are untouched."""
    if mode not in ("Simplify", "Remove"):
        return abc
    out = []
    for line, music, _ in T._lines_by_voice(abc):
        if music:
            body, sep, comment = line.partition("%")

            def chord(m):
                if not m["quote"]:
                    return m[0]
                if mode == "Simplify":
                    return _triad(m["quote"])
                return m[0] if m["quote"][1:2] in tuple("^_<>@") else ""

            line = T._TOKEN.sub(chord, body) + sep + comment
        out.append(line)
    return "\n".join(out)


def set_tempo(abc: str, bpm: int) -> str:
    return re.sub(r"^(Q:\s*)(?:\d+/\d+\s*=\s*)?\d+", lambda m: f"{m[1]}1/4={bpm}", abc, count=1, flags=re.M)


# --- the words ------------------------------------------------------------------------------


def tag_lyrics(lyrics: str, style: dict, singer: str, ladder=None, vocal=None) -> str:
    """Section tags with the style's arrangement note after a dash; tags that have a note are kept.

    A verse or chorus note is built from the song, not fixed per style: the tag's level (`[Verse 1 (quiet)]`, written by
    Section Lyrics from the original recording) picks what the band plays (ladder) and how the voice sings (vocal) at
    that level. A tag with no level: a verse is medium, a chorus loud."""

    def note(kind: str, level=None):
        low = kind.lower()
        key = ("verse" if low.startswith("pre") else next((k for k in ("verse", "chorus", "bridge", "intro", "outro") if k in low), None))
        if not key:    # nobody sings in an interlude, a solo or a break: the band at full, no vocal words
            return f"Instrumental, {ladder[2]}" if ladder and any(k in low for k in ("interlude", "solo", "instrumental", "break")) else None
        if ladder and vocal and key in ("verse", "chorus"):
            i = LEVELS.index(level or ("loud" if key == "chorus" else "medium"))
            return _g(f"{vocal[1 + i]} {{g}} Vocal, {ladder[i]}", singer)
        return _g(style[key], singer).title()

    if not re.search(r"^\s*\[[^\]]+\]\s*$", lyrics, re.M):
        stanzas = [s.strip() for s in re.split(r"\n\s*\n", lyrics.strip()) if s.strip()]
        return "\n\n".join(f"[Verse {i} - {note('verse')}]\n{s}" for i, s in enumerate(stanzas, 1))

    def tag(m):
        if " - " in m[2]:
            return m[0]
        name, level = split_tag(m[2])
        extra = note(name, level)
        return f"{m[1]}[{name} - {extra}]" if extra else f"{m[1]}[{name}]"

    return _TAG.sub(tag, lyrics)


# --- the switch -----------------------------------------------------------------------------


def _key_words(key):
    m = re.match(r"\s*([A-G][#b]?)\s*(\w*)", key or "")
    if not m:
        return None
    mode = m[2].lower()
    return f"{m[1]} {'minor' if mode.startswith('m') and not mode.startswith(('maj', 'mix')) else 'major'}"


def write_caption(preset, singer, model, language, bpm, key, extra, voice_text=None, moves=""):
    """ACE reads sentences; YuE2 reads one comma-separated line: language, genre first, tempo, key, vocal, the rest.
    voice_text: the voice's wording in place of the style's own; moves: more sentences (what the band plays per section,
    how the song moves), a text or a list."""
    moves = [moves] if isinstance(moves, str) else list(moves)
    named = language if language in LANGUAGES[:-1] else None
    voice_text = voice_text or preset["voice"]
    voice = _g(voice_text, singer)
    if model == "YuE2":
        if singer in ("Female", "Male"):  # YuE2 wants "female vocal" said outright
            rest = _g(voice_text.replace("{g} lead vocal, ", ""), "")
            voice = f"{singer.lower()} vocal, " + rest[:1].lower() + rest[1:]
        parts = [named, preset["sound"], f"{bpm} BPM", _key_words(key), voice, preset["band"], *moves, preset["mix"], preset["mood"], extra.strip()]
        line = ", ".join(p.strip().rstrip(".") for p in parts if p and p.strip())
        return re.sub(r"[\[\]\n]", " ", line)
    parts = [preset["sound"], voice, preset["band"], preset["mood"], f"{bpm} BPM", preset["mix"]]
    parts += [m for m in moves if m]
    if named:
        parts.append(f"{named}-language vocals")
    return ". ".join(parts) + "." + (f" {extra.strip()}" if extra.strip() else "")


def switch(abc, caption="", lyrics="", singer="Keep", style=STYLE_KEEP, vocal_octave="Auto", key_shift=KEY_SHIFTS[0],
           chords=CHORDS[0], tempo_mode="Keep", lyric_tags=TAGS[0], extra="", language=LANGUAGES[0], sung_by="Auto",
           vocal_style=VOCAL_AUTO, song="", model=MODELS[0]):
    """Returns abc, caption, lyrics (all three in the form of the picked model), seconds, report, then YuE2's three
    whatever is picked (score without chords, style line, lyrics), a file name (the song's name from Section Lyrics and
    the style, no spaces) and the model's name (for Engine Pick)."""
    abc, caption, lyrics = abc or "", caption or "", lyrics or ""
    model = model if model in MODELS else MODELS[0]
    preset, report = STYLES.get(style), []
    words = re.findall(r"[^\W_]+", style.replace("&", "") if preset else "")
    name = "_".join(x for x in ((song or "").strip(), "".join(w[:1].upper() + w[1:] for w in words)) if x)
    levels = tag_levels(lyrics)                  # quiet / medium / loud per stanza, when Section Lyrics marked them
    yue_lyrics = strip_levels(lyrics, plain=True)
    if lyrics.strip() and not re.search(r"^\s*\[[^\]]+\]\s*$", lyrics, re.M):  # YuE2 needs a tag on every section
        yue_lyrics = "\n\n".join("[verse]\n" + s.strip() for s in re.split(r"\n\s*\n", lyrics.strip()) if s.strip())
    if not abc.strip():
        return (abc, caption, yue_lyrics if model == "YuE2" else strip_levels(lyrics), 0.0, "No score came in; nothing changed.",
                abc, caption, yue_lyrics, name, model)

    before, _ = vocal_stats(abc)
    median = int(statistics.median(before)) if before else None
    read_as = None if median is None else ("Male" if median < MALE_BELOW else "Female")
    source = sung_by if sung_by in ("Male", "Female") else read_as
    report.append(f"Score in: key {_field(abc, 'K')}, {tempo(abc) or '?'} BPM, sung {_name(min(before))}-{_name(max(before))}, "
                  f"middle {_name(median)} (reads as a {read_as.lower()} lead" + (f", you said {sung_by.lower()}" if source != read_as else "") + ")"
                  if before else "Score in: no sung notes")

    octaves = {"Up one octave": 1, "Down one octave": -1, "None": 0}.get(vocal_octave)
    if octaves is None:  # Auto
        # A high male tenor and a low female alto sing the same notes (A Hard Day's Night reads at D5, The Warrior at E5),
        # so the line moves only when it sits outside the new singer's range.
        if singer == "Keep" or source in (None, singer):
            octaves = 0
        elif singer == "Female":
            octaves = 1 if median < FEMALE_FROM else 0
        else:
            octaves = -1 if median >= MALE_BELOW else 0
    semitones = int(key_shift.split()[0])
    abc = T.shift_vocal(abc, octaves)
    abc = T.transpose(abc, semitones)

    chord_mode = chords if not chords.startswith("Auto") else (preset["chords"] if preset else "Keep")
    abc = set_chords(abc, chord_mode)

    q = tempo(abc)
    if tempo_mode == "Style tempo" and preset and q:
        new = int(min(max(q, preset["bpm"][0]), preset["bpm"][1]))
        if new != int(q):
            abc, q = set_tempo(abc, new), new

    after, bars = vocal_stats(abc)
    length = seconds(abc, bars)
    report.append(f"Vocal line: {'+' if octaves > 0 else ''}{octaves} octave, whole song: {'+' if semitones > 0 else ''}{semitones} semitones, "
                  f"chords: {chord_mode.lower()}")
    if after:
        report.append(f"Score out: key {_field(abc, 'K')}, {int(q) if q else '?'} BPM, sung {_name(min(after))}-{_name(max(after))}, "
                      f"{bars} bars, about {length:.0f} s")

    if preset:
        bpm = int(q) if q else sum(preset["bpm"]) // 2
        ladder = LADDERS.get(style)
        voice_name = vocal_style if vocal_style in VOCALS else (ladder[3] if ladder else None)
        vocal = VOCALS.get(voice_name)
        voice_text = f"{{g}} lead vocal, {vocal[0]}" if vocal_style in VOCALS else None
        moves = dynamics(levels)
        # The description is the one text both models read, and YuE2 reads nothing else about a section: say there how the
        # voice sings and what the band plays in the verses and in the choruses, from the same levels the tags carry.
        v_lvl, c_lvl = by_section(tag_parts(lyrics))
        band_text = ""
        if ladder and vocal and v_lvl and c_lvl and v_lvl != c_lvl:   # no contrast measured: the voice's general wording says more
            voice_text = "{g} lead vocal, " + in_sections(vocal[1:], v_lvl, c_lvl)
            band_text = in_sections(ladder, v_lvl, c_lvl)
            band_text = band_text[:1].upper() + band_text[1:]
            report.append(f"Described per section: voice '{in_sections(vocal[1:], v_lvl, c_lvl)}'; band '{band_text.lower()}'")
        elif v_lvl or c_lvl:
            report.append("Verses and choruses came in at the same level (or only one kind): the description keeps the voice's general wording")
        said = [x for x in (band_text, moves) if x]
        caption = write_caption(preset, singer, MODELS[0], language, bpm, _field(abc, "K"), extra, voice_text, said)
        yue_style = write_caption(preset, singer, "YuE2", language, bpm, _field(abc, "K"), extra, voice_text, said)
        if lyric_tags == TAGS[0] and lyrics.strip():  # the dash notes are ACE's own tag form; YuE2 gets the plain tags
            lyrics = tag_lyrics(lyrics, preset, singer, ladder, vocal)
        report.append(f"Caption, style line and lyric notes written for: {style}, singer: {singer.lower()}, voice: {(voice_name or 'the style').lower()}")
        report.append("Stanza levels from the song: " + ", ".join(levels) + (f" -> '{moves}'" if moves else "") if levels
                      else "No stanza levels came in (lyrics not marked by Section Lyrics): a verse is played medium, a chorus loud")
    else:
        yue_style = re.sub(r"[\[\]\n]", " ", caption).strip()
        if singer != "Keep" and not re.search(rf"\b{singer}\b", caption, re.I):
            caption = f"{singer} lead vocal. {caption}".strip()
            yue_style = f"{singer.lower()} vocal, {yue_style}".strip(", ")
        if extra.strip():
            caption, yue_style = f"{caption} {extra.strip()}".strip(), f"{yue_style}, {extra.strip()}".strip(", ")
        report.append("Caption: yours" + (f", with '{singer} lead vocal' put first" if singer != "Keep" else ""))
        if not caption:
            report.append("WARNING: no caption came in and no style is picked")
    yue_abc, lyrics = set_chords(abc, "Remove"), strip_levels(lyrics)
    if model == "YuE2":
        report.append("Written for YuE2: abc (no chord names), caption (one comma line) and lyrics (plain tags) are in its form. "
                      "Set YuE2 Generate Music's mode to melody.")
        return yue_abc, yue_style, yue_lyrics, float(length), "\n".join(report), yue_abc, yue_style, yue_lyrics, name, model
    report.append("Written for ACE Music Flash: abc, caption (sentences) and lyrics (tags with notes) are in its form.")
    if len(caption) + len(lyrics) > 4096:
        report.append(f"WARNING: caption and lyrics are {len(caption) + len(lyrics)} characters; ACE reads 4096")
    return abc, caption, lyrics, float(length), "\n".join(report), yue_abc, yue_style, yue_lyrics, name, model


class OneDudeAI_CoverSwitch:
    """Pick a singer and a style; the score, caption and lyric notes come out switched."""

    CATEGORY = "OneDudeAI"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING", "FLOAT", "STRING", "STRING", "STRING", "STRING", "STRING", "STRING")
    RETURN_NAMES = ("abc", "caption", "lyrics", "seconds", "report", "yue2_abc", "yue2_style", "yue2_lyrics", "name", "model")
    DESCRIPTION = ("Cover Switch: between the ABC score and ACE Music Flash Generate Music or YuE2 Generate Music. Moves the "
                   "vocal line or the key without changing the melody, and writes the caption (ACE), the style line (YuE2) "
                   "and the lyric notes for the picked style. Wire caption + lyrics to ACE, yue2_style + yue2_lyrics to YuE2.")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "abc": ("STRING", {"forceInput": True}),
                "singer": (SINGERS, {"default": "Female", "tooltip": "Who sings the cover."}),
                "style": ([STYLE_KEEP] + list(STYLES), {"default": STYLE_KEEP, "tooltip": "The cover's style. Keep uses the caption you wire in."}),
                "vocal_octave": (OCTAVES, {"default": "Auto", "tooltip": "Auto moves the sung line an octave when the song's singer and yours differ."}),
                "key_shift": (KEY_SHIFTS, {"default": KEY_SHIFTS[0], "tooltip": "Move the whole song (notes, chords, key) by semitones."}),
                "chords": (CHORDS, {"default": CHORDS[0], "tooltip": "Simplify turns jazz chords into plain ones; Remove lets the model choose."}),
                "tempo": (TEMPOS, {"default": "Keep", "tooltip": "Style tempo moves the score's BPM into the style's usual range."}),
                "lyric_tags": (TAGS, {"default": TAGS[0], "tooltip": "Add the style's note to each [Verse] / [Chorus] tag."}),
                "extra": ("STRING", {"default": "", "multiline": False, "tooltip": "Words added to the end of the caption."}),
                "language": (LANGUAGES, {"default": LANGUAGES[0], "tooltip": "The language of the lyrics, named in the caption."}),
                "sung_by": (["Auto", "Male", "Female"], {"default": "Auto", "tooltip": "Who sings the original. Auto reads it from how high the melody sits; set it when the report reads it wrong (a high male tenor reads as female)."}),
                "vocal_style": (VOCAL_STYLES, {"default": VOCAL_AUTO, "tooltip": "How the singer sings, apart from the song style: a raspy voice on a jazz ballad, a crooner on metal. Auto takes the style's usual voice. Each stanza is still sung quiet, medium or loud as the song goes."}),
                "model": (MODELS, {"default": MODELS[0], "tooltip": "The model that makes the cover. The abc, caption and lyrics outputs are written in its form, and Engine Pick (wire the model output into it) runs only that model."}),
            },
            "optional": {
                "caption": ("STRING", {"forceInput": True}),
                "lyrics": ("STRING", {"forceInput": True}),
                "song": ("STRING", {"forceInput": True, "tooltip": "The song's name from Section Lyrics; the name output adds the style to it for the saved file."}),
            },
        }

    def run(self, abc, singer, style, vocal_octave, key_shift, chords, tempo, lyric_tags, extra,
            language=LANGUAGES[0], sung_by="Auto", vocal_style=VOCAL_AUTO, model=MODELS[0], caption="", lyrics="", song=""):
        return switch(abc, caption, lyrics, singer, style, vocal_octave, key_shift, chords, tempo, lyric_tags, extra, language, sung_by, vocal_style, song, model)


class OneDudeAI_EnginePick:
    """Lets through the audio of the model picked on Cover Switch, and runs only that model."""

    CATEGORY = "OneDudeAI"
    FUNCTION = "run"
    RETURN_TYPES = ("AUDIO",)
    RETURN_NAMES = ("audio",)
    DESCRIPTION = ("Engine Pick: wire Cover Switch's model output in, ACE Music Flash's decoded audio into ace and YuE2's "
                   "into yue2. Only the picked model's chain runs; the other one is not asked for.")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {"model": ("STRING", {"forceInput": True, "tooltip": "Cover Switch's model output."})},
            "optional": {
                "ace": ("AUDIO", {"lazy": True, "tooltip": "The audio of the ACE Music Flash chain."}),
                "yue2": ("AUDIO", {"lazy": True, "tooltip": "The audio of the YuE2 chain."}),
            },
        }

    @staticmethod
    def _want(model):
        return "yue2" if str(model).strip() == "YuE2" else "ace"

    def check_lazy_status(self, model, ace=None, yue2=None):
        return [self._want(model)] if {"ace": ace, "yue2": yue2}[self._want(model)] is None else []

    def run(self, model, ace=None, yue2=None):
        audio = {"ace": ace, "yue2": yue2}[self._want(model)]
        if audio is None:
            raise ValueError(f"Engine Pick: the model is {model}, and nothing is wired into {self._want(model)}")
        return (audio,)
