"""Section Lyrics: the words sung inside the part of the song you picked.

Wire the audio of Load Audio Pixaroma in. The node reads which file and which start point that loader
holds (its LoadAudioState in the queued prompt), reads the artist and title from the file's tags (or the
file name), asks lrclib.net for the time-stamped lyrics, and gives back only the lines sung between the
start and the end of the section, with a blank line where the singer pauses. No lyrics found, or the
mode set to your own: the text wired into own_lyrics goes out unchanged.

Only the artist and the title are sent to lrclib.net.
"""

import json
import math
import os
import re
import statistics
import urllib.parse
import urllib.request

API = "https://lrclib.net/api/search?"
AUTO, OWN = "Auto (find the words of the section)", "My own lyrics"
MODES = [AUTO, OWN]
AUTO_WORD = "auto"   # shown in the artist and title boxes: the node reads them from the file by itself
MARK, PLAIN = "Mark verse / chorus and how loud each is", "Plain lines"
PAUSE = 7.0      # seconds without a new line = a new stanza
LOUD_DB = 1.0    # a stanza this much above the section's middle level is loud
QUIET_DB = 3.0   # a stanza this much below it is quiet
LONG = 6         # a stanza with more lines than this is cut into parts of about four
INTRO_S = 10.0   # this long before the first line: an intro
BREAK_S = 20.0   # this long without a line (or 2.5 x the usual gap between lines, if that is more): an instrumental part
FLAT_DB = 3.0    # loudest to quietest stanza closer than this: the levels are not used (verse medium, chorus loud)
_CACHE = {}


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "comfyui-section-lyrics/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read())


def parse_lrc(text):
    """[(seconds, line)] of a time-stamped lyric text; empty lines kept (they mark a pause)."""
    out = []
    for m in re.finditer(r"^\[(\d+):(\d+(?:\.\d+)?)\][ \t]*(.*)$", text or "", re.M):
        out.append((int(m[1]) * 60 + float(m[2]), m[3].strip()))
    return out


def cut(lines, start, end):
    """The lines that begin inside start..end, stanza breaks where the singer pauses."""
    out, prev = [], None
    for t, text in lines:
        if t < start - 0.5:
            continue
        if t > end - 1.0:
            break
        if not text:
            continue
        if prev is not None and t - prev > PAUSE and out and out[-1] != "":
            out.append("")
        out.append(text)
        prev = t
    return "\n".join(out).strip()


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def _runs(flags):
    """[(from, to)] of each run of equal values."""
    out, a = [], 0
    for i in range(1, len(flags) + 1):
        if i == len(flags) or flags[i] != flags[a]:
            out.append((a, i))
            a = i
    return out


def stanzas(lines, start, end, total=0.0):
    """The section as stanzas: [{'kind': 'Verse' | 'Chorus' | 'Intro' | 'Interlude' | 'Outro', 't0', 't1', 'lines'}].

    `lines` is the WHOLE song, so what comes back is known even when the section holds it only once.
    - A new stanza starts where the singer pauses.
    - A chorus is lines that come back TOGETHER (the same two lines in a row, twice or more in the song). One line that
      returns alone (a title line closing each verse) does not make a chorus.
    - A verse or chorus longer than LONG lines is cut into even parts of about four lines (a guess: most songs are in fours).
    - Where nobody sings for long (the intro, a solo, the ending) a part with no lines is put in, so the model plays it
      and does not sing on through it: Intro at the song's start, Outro at its end, Interlude anywhere else."""
    sung = [(t, x) for t, x in lines if x]
    norm = [_norm(x) for _, x in sung]
    pairs = {}
    for pair in zip(norm, norm[1:]):
        pairs[pair] = pairs.get(pair, 0) + 1
    back = [False] * len(sung)
    for i, pair in enumerate(zip(norm, norm[1:])):
        if pairs[pair] >= 2:
            back[i] = back[i + 1] = True
    gaps = [b[0] - a[0] for a, b in zip(sung, sung[1:])]
    usual = statistics.median(gaps) if gaps else PAUSE
    pause = max(PAUSE, 1.8 * usual)              # a slow song's lines sit far apart without a pause
    brk = max(BREAK_S, 2.5 * usual)              # this long without a line: an instrumental part
    blocks, prev = [], None
    for (t, text), hook in zip(sung, back):
        if t < start - 0.5 or t > end - 1.0:
            continue
        if prev is None or t - prev > pause:
            blocks.append([])
        blocks[-1].append((t, text, hook))
        prev = t
    out = []
    for block in blocks:
        hook = [h for _, _, h in block]
        for a, b in _runs(hook):                 # one line of the other kind inside a stanza is not a stanza
            if b - a == 1 and len(hook) > 1:
                hook[a] = hook[a + 1] if a + 1 < len(hook) else hook[a - 1]
        for a, b in _runs(hook):
            parts = -(-(b - a) // 4) if b - a > LONG else 1
            size = -(-(b - a) // parts)
            for c in range(a, b, size):
                part = block[c:min(c + size, b)]
                out.append({"kind": "Chorus" if hook[a] and b - a >= 2 else "Verse", "t0": part[0][0], "last": part[-1][0],
                            "lines": [x for _, x, _ in part]})
    for i, s in enumerate(out):
        s["t1"] = min(out[i + 1]["t0"] if i + 1 < len(out) else end, s["last"] + 6.0, end)
    if not out:
        return out

    def music(kind, t0, t1):
        return {"kind": kind, "t0": t0, "t1": t1, "last": t1, "lines": []}

    full = []
    if out[0]["t0"] - start >= INTRO_S:
        full.append(music("Intro" if start < 1.0 else "Interlude", start, out[0]["t0"]))
    for i, s in enumerate(out):
        if i and s["t0"] - out[i - 1]["last"] >= brk:
            full.append(music("Interlude", out[i - 1]["t1"], s["t0"]))
        full.append(s)
    if end - out[-1]["last"] >= brk:
        full.append(music("Outro" if total and end >= total - 3.0 else "Interlude", out[-1]["t1"], end))
    return full


def loudness(sts, wave, rate, start):
    """quiet / medium / loud for each stanza, measured on the section's own audio (the original recording): its level
    against the middle level of the section's stanzas. No audio, one stanza, or a recording that stays at one level
    (FLAT_DB): a verse is medium, a chorus loud. Parts with no lines get no level."""
    for s in sts:
        if not s["lines"]:
            s["level"], s["db"] = None, None
    everything, sts = sts, [s for s in sts if s["lines"]]
    dbs = []
    for s in sts:
        a, b = int(max(0.0, s["t0"] - start) * rate), int(max(0.0, s["t1"] - start) * rate)
        seg = wave[..., a:b] if wave is not None and rate and b - a > rate // 2 else None
        if seg is None or seg.shape[-1] == 0:
            dbs.append(None)
            continue
        dbs.append(20 * math.log10(float((seg.float() ** 2).mean().sqrt()) + 1e-9))
    known = [d for d in dbs if d is not None]
    middle = statistics.median(known) if known else 0.0
    flat = len(known) < 2 or max(known) - min(known) < FLAT_DB    # a recording at one level throughout says nothing
    for s, d in zip(sts, dbs):
        if d is None or flat:
            s["level"] = "loud" if s["kind"] == "Chorus" else "medium"
        else:
            s["level"] = "loud" if d >= middle + LOUD_DB else "quiet" if d <= middle - QUIET_DB else "medium"
        if s["kind"] == "Chorus" and s["level"] == "quiet":
            s["level"] = "medium"
        s["db"] = None if d is None else round(d - middle, 1)
    return everything


def tagged(sts):
    """The stanzas as text: a tag line `[Verse 1 (quiet)]` / `[Chorus (loud)]`, then the words. Cover Switch reads the
    word in brackets, writes the style's note for it and takes it out again."""
    out, n = [], 0
    for s in sts:
        if not s["lines"]:                       # nobody sings here: the tag alone is an instrumental part
            out.append(f"[{s['kind']}]")
            continue
        n += s["kind"] == "Verse"
        out.append(f"[{'Verse ' + str(n) if s['kind'] == 'Verse' else 'Chorus'} ({s['level']})]\n" + "\n".join(s["lines"]))
    return "\n\n".join(out)


def cut_plain(text, start, end, total):
    """No time stamps: the share of the lines that matches the section's share of the song."""
    lines = [x for x in (text or "").splitlines()]
    if not lines or total <= 0:
        return ""
    a, b = int(len(lines) * start / total), int(len(lines) * end / total + 0.999)
    return "\n".join(lines[a:max(b, a + 4)]).strip()


def split_name(file):
    """(artist, title) guessed from a file name; artist is '' when it cannot be told."""
    name = os.path.splitext(os.path.basename(file or ""))[0]
    name = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", name)          # (Remaster), [Live], (writers)
    name = re.sub(r"^\s*\d{1,3}\s*[\.\-_ ]\s*", "", name)          # track number in front
    if " - " in name:
        parts = [p.strip() for p in name.split(" - ") if p.strip() and not p.strip().isdigit()]
    elif "-" in name and "_" in name:                              # artist_name-song_title
        parts = [p.replace("_", " ").strip() for p in name.split("-") if p.strip()]
    elif name.count("_") >= 2:                                     # Artist_Album_05_Title
        parts = [p.strip() for p in name.split("_") if p.strip() and not p.strip().isdigit()]
    else:
        parts = [name.replace("_", " ").strip()]
    parts = [p for p in parts if p]
    if not parts:
        return "", ""
    return (parts[0], parts[-1]) if len(parts) > 1 else ("", parts[0])


def file_tags(path):
    """(artist, title, seconds) from the file's own tags; '' / 0 where it has none."""
    try:
        import av
        with av.open(path) as c:
            md = {str(k).lower(): str(v) for k, v in (c.metadata or {}).items()}
            for s in c.streams.audio:
                for k, v in (s.metadata or {}).items():
                    md.setdefault(str(k).lower(), str(v))
            dur = float(c.duration) / 1_000_000 if c.duration else 0.0
        return md.get("artist") or md.get("album_artist") or "", md.get("title") or "", dur
    except Exception:
        return "", "", 0.0


def find_source(prompt, node_id, depth=6):
    """The Load Audio state ({file, start, ...}) of the loader this node's audio comes from, or None."""
    seen, todo = set(), [str(node_id)]
    for _ in range(depth):
        nxt = []
        for nid in todo:
            node = (prompt or {}).get(nid)
            if not node or nid in seen:
                continue
            seen.add(nid)
            for key, val in (node.get("inputs") or {}).items():
                if isinstance(val, list) and len(val) == 2 and isinstance(val[0], (str, int)):
                    nxt.append(str(val[0]))
                    continue
                if nid == str(node_id):
                    continue
                if isinstance(val, str) and val.lstrip().startswith("{"):
                    try:
                        val = json.loads(val)
                    except ValueError:
                        continue
                if isinstance(val, dict) and "file" in val and "start" in val:
                    return {"file": str(val["file"]), "start": float(val.get("start") or 0)}
            if nid != str(node_id) and node.get("class_type") == "LoadAudio" and isinstance(node["inputs"].get("audio"), str):
                return {"file": node["inputs"]["audio"], "start": 0.0}
        todo = nxt
    return None


def _typed(value):
    """What the user typed in an artist or title box; 'auto' and an empty box both mean: read it from the file."""
    value = (value or "").strip()
    return "" if value.lower() == AUTO_WORD else value


def _clean(title):
    title = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", title or "")
    return re.sub(r"\s+-\s+(remaster|live|mono|stereo|single|album).*$", "", title, flags=re.I).strip()


def find_lyrics(artist, title, total):
    """(hit, how) from lrclib.net: the time-stamped entry whose length is nearest the file's."""
    key = (artist.lower(), title.lower(), round(total))
    if key in _CACHE:
        return _CACHE[key]
    hits = []
    queries = [{"artist_name": artist, "track_name": title}] if artist else []
    queries.append({"q": f"{title} {artist}".strip()})
    for q in queries:
        hits = [h for h in _get(API + urllib.parse.urlencode(q)) if not h.get("instrumental")]
        if hits:
            break
    synced = [h for h in hits if h.get("syncedLyrics")]
    if synced:
        best = min(synced, key=lambda h: abs((h.get("duration") or 0) - total) if total else 0)
        res = (best, "synced")
    else:
        plain = [h for h in hits if h.get("plainLyrics")]
        res = (plain[0], "plain") if plain else (None, "none")
    _CACHE[key] = res
    return res


def identity(file, path, artist="", title=""):
    """(artist, title, where the artist came from, where the title came from, the file's seconds)."""
    t_artist, t_title, total = file_tags(path) if path and os.path.isfile(path) else ("", "", 0.0)
    n_artist, n_title = split_name(file)
    artist, title = _typed(artist), _typed(title)
    a_from = "typed in the artist box" if artist else "the file's tags" if t_artist else "the file name" if n_artist else "not known"
    t_from = "typed in the title box" if title else "the file's tags" if t_title else "the file name"
    return artist or t_artist or n_artist, _clean(title or t_title or n_title), a_from, t_from, total


def compact(text):
    """Words run together with a capital each, no spaces or marks: 'You Give Love a Bad Name' -> 'YouGiveLoveABadName'."""
    words = re.findall(r"[^\W_]+", (text or "").replace("'", "").replace("\u2019", ""))
    return "".join(w[:1].upper() + w[1:] for w in words)


def song_name(artist, title):
    """'Artist_Title' as a file name part, no spaces: 'BonJovi_YouGiveLoveABadName'."""
    return "_".join(x for x in (compact(artist), compact(title)) if x)


def section_lyrics(file, path, start, length, artist="", title="", wave=None, rate=0, mark=False):
    """(lyrics, report lines). lyrics is '' when nothing usable was found."""
    report = []
    artist, title, a_from, t_from, total = identity(file, path, artist, title)
    end = start + length
    report.append(f"Section: {start:.1f} s to {end:.1f} s of {os.path.basename(file) or '(no file)'}"
                  + (f" ({total:.0f} s long)" if total else ""))
    if not title:
        return "", report + ["No title could be read from the file; fill in artist and title."]
    report.append(f"Looked up: {artist or '(artist not known)'} - {title}")
    report.append(f"Artist from: {a_from}. Title from: {t_from}."
                  + (" A typed box stays in force when you load another song: set it back to auto." if "typed" in a_from + t_from else ""))
    try:
        hit, how = find_lyrics(artist, title, total)
    except Exception as e:
        return "", report + [f"lrclib.net did not answer: {e}"]
    if not hit:
        return "", report + ["No lyrics found on lrclib.net."]
    found = f"{hit.get('artistName')} - {hit.get('trackName')} ({hit.get('duration') or 0:.0f} s)"
    if how == "synced":
        report.append(f"Found time-stamped lyrics: {found}")
        if mark:
            sts = loudness(stanzas(parse_lrc(hit["syncedLyrics"]), start, end, total), wave, rate, start)
            text = tagged(sts)
            if sts:
                report.append("Sections (level against the section's middle): " + ", ".join(
                    (f"{s['kind']} {s['level']}" + (f" ({s['db']:+.1f} dB)" if s["db"] is not None else "")) if s["lines"]
                    else f"{s['kind']} with no words ({s['t1'] - s['t0']:.0f} s)" for s in sts))
        else:
            text = cut(parse_lrc(hit["syncedLyrics"]), start, end)
        if total and abs((hit.get("duration") or 0) - total) > 5:
            report.append("WARNING: that version is not the same length as your file; the lines may be from the wrong moment")
    else:
        text = cut_plain(hit["plainLyrics"], start, end, total or hit.get("duration") or 240)
        report.append(f"Found lyrics without time stamps: {found}; cut by the section's share of the song (a guess)")
    n = len([x for x in text.splitlines() if x.strip() and not x.startswith("[")])
    report.append(f"{n} sung lines in the section" if n else "No sung lines start inside the section (an instrumental part)")
    return text, report


class OneDudeAI_SectionLyrics:
    """The lyrics of the picked part of the song, found by themselves."""

    CATEGORY = "OneDudeAI"
    FUNCTION = "run"
    RETURN_TYPES = ("STRING", "STRING", "STRING")
    RETURN_NAMES = ("lyrics", "report", "song")      # song: "Artist_Title" for a file name, also in My own lyrics mode
    DESCRIPTION = ("Section Lyrics: wire Load Audio Pixaroma's audio in and get the words sung inside the window you "
                   "picked there. Reads artist and title from the file, finds time-stamped lyrics on lrclib.net and keeps "
                   "the lines between the section's start and end. Nothing found: your own lyrics go out. "
                   "Leave artist and title on auto: the node finds them by itself; its report says where each came from.")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "audio": ("AUDIO", {"tooltip": "The audio output of Load Audio Pixaroma (the section you picked)."}),
                "mode": (MODES, {"default": AUTO, "tooltip": "Auto finds the words of the section. My own lyrics passes own_lyrics through."}),
                "artist": ("STRING", {"default": AUTO_WORD, "multiline": False, "placeholder": AUTO_WORD,
                                      "tooltip": "auto (or empty) = the node reads the artist from the file's tags or name. Type a name only when the report shows the wrong song, and set it back to auto for the next song."}),
                "title": ("STRING", {"default": AUTO_WORD, "multiline": False, "placeholder": AUTO_WORD,
                                     "tooltip": "auto (or empty) = the node reads the title from the file's tags or name. Type a title only when the report shows the wrong song, and set it back to auto for the next song."}),
                "sections": ([MARK, PLAIN], {"default": MARK, "tooltip": "Mark: each stanza gets a [Verse] or [Chorus] tag (a chorus is words that come back in the song) and quiet / medium / loud, measured on the original. Cover Switch turns that into the style's note. Plain: only the words."}),
            },
            "optional": {
                "own_lyrics": ("STRING", {"forceInput": True, "tooltip": "Used in My own lyrics mode, and when nothing is found."}),
            },
            "hidden": {"prompt": "PROMPT", "unique_id": "UNIQUE_ID"},
        }

    def run(self, audio, mode, artist="", title="", sections=MARK, own_lyrics="", prompt=None, unique_id=None):
        own = own_lyrics or ""
        wave = audio.get("waveform") if isinstance(audio, dict) else None
        length = float(wave.shape[-1]) / float(audio.get("sample_rate") or 1) if wave is not None else 0.0
        src = find_source(prompt, unique_id)
        report = []
        if not src:
            src = {"file": "", "start": 0.0}
            report.append("No Load Audio Pixaroma found on the audio wire: start taken as 0, artist and title from the boxes")
        path = ""
        if src["file"]:
            try:
                import folder_paths
                path = os.path.join(folder_paths.get_input_directory(), src["file"])
            except Exception:
                path = src["file"]
        who = identity(src["file"], path, artist, title)
        song = song_name(who[0], who[1])
        if mode == OWN:
            return own, f"Mode: my own lyrics; nothing looked up.\nSong name: {song or '(not known)'}", song
        text, lines = section_lyrics(src["file"], path, src["start"], length, artist, title,
                                     wave, int(audio.get("sample_rate") or 0) if wave is not None else 0, sections == MARK)
        report += lines
        if not text:
            report.append("Your own lyrics go out instead." if own.strip() else "No own lyrics wired either: the cover is instrumental.")
            text = own
        return text, "\n".join(report), song
