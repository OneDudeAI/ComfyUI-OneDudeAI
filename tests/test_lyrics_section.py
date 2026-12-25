"""Checks Section Lyrics: time stamps, the cut to a section, file names, finding the loader in a prompt.
Offline unless --live "<artist>" "<title>" <file seconds> <start> <length> is given (prints counts, never the words).
Run: D:\\ComfyUI-Easy-Install\\python_embeded\\python.exe -I tests\\test_lyrics_section.py
"""
import importlib.util
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
PACK = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("onedudeai_pack", PACK / "__init__.py", submodule_search_locations=[str(PACK)])
pack = importlib.util.module_from_spec(spec)
sys.modules["onedudeai_pack"] = pack
spec.loader.exec_module(pack)
L = sys.modules["onedudeai_pack.lyrics_section"]

bad = []


def check(name, got, want):
    if got != want:
        bad.append(f"{name}: got {got!r}, want {want!r}")


LRC = "\n".join(["[00:05.00] one", "[00:10.00] two", "[00:14.00]", "[01:00.00] three", "[01:04.50] four",
                 "[01:30.00] five", "[02:10.00] six"])
lines = L.parse_lrc(LRC)
check("parse count", len(lines), 7)
check("parse time", lines[3], (60.0, "three"))
check("cut start of song", L.cut(lines, 0, 30), "one\ntwo")
check("cut middle, pause makes a stanza", L.cut(lines, 55, 100), "three\nfour\n\nfive")
check("cut keeps a line that begins just before the start", L.cut(lines, 60.4, 70), "three\nfour")
check("cut drops a line in the last second", L.cut(lines, 60, 90.5), "three\nfour")
check("cut of a part with no words", L.cut(lines, 100, 125), "")
check("plain share", L.cut_plain("a\nb\nc\nd\ne\nf\ng\nh", 0, 50, 100), "a\nb\nc\nd")

for file, want in {
    "02 - Money for Nothing (Knopfler, Sting).flac": ("", "Money for Nothing"),
    "ABBA - Gimme! Gimme! Gimme!.mp3": ("ABBA", "Gimme! Gimme! Gimme!"),
    "patty_smyth-the_warrior.mp3": ("patty smyth", "the warrior"),
    "Frank Sinatra_Christmas Dreaming_05_Have Yourself A Merry Little Christmas.flac": ("Frank Sinatra", "Have Yourself A Merry Little Christmas"),
    "01. A Hard Day's Night.flac": ("", "A Hard Day's Night"),
    "05.Gimme Shelter.flac": ("", "Gimme Shelter"),
}.items():
    check(f"name {file}", L.split_name(file), want)

prompt = {
    "45": {"class_type": "PixaromaLoadAudio", "inputs": {"seconds": ["62", 1], "LoadAudioState": {"file": "a.flac", "start": 120, "length": 5}}},
    "62": {"class_type": "PixaromaDuration", "inputs": {}},
    "80": {"class_type": "OneDudeAI_SectionLyrics", "inputs": {"audio": ["45", 0], "mode": L.AUTO}},
}
check("source", L.find_source(prompt, "80"), {"file": "a.flac", "start": 120.0})
prompt["45"]["inputs"]["LoadAudioState"] = '{"file": "b.flac", "start": 7.5}'
check("source as text", L.find_source(prompt, 80), {"file": "b.flac", "start": 7.5})
check("no source", L.find_source({"80": {"inputs": {"mode": "x"}}}, "80"), None)

check("auto word is not a name", (L._typed("auto"), L._typed(" Auto "), L._typed(""), L._typed("ABBA")), ("", "", "", "ABBA"))
spec_in = L.OneDudeAI_SectionLyrics.INPUT_TYPES()["required"]
check("boxes show auto", (spec_in["artist"][1]["default"], spec_in["title"][1]["default"]), ("auto", "auto"))
L._CACHE[("", "song", 0)] = (None, "none")          # no network: the lookup answers "nothing found"
_, rep = L.section_lyrics("Somebody - Song.mp3", "", 0, 30, "auto", "Song")
check("report names the sources", [x for x in rep if x.startswith("Artist from")],
      ["Artist from: the file name. Title from: typed in the title box. A typed box stays in force when you load another song: set it back to auto."])

# --- sections from the song: verse / chorus by repeated words, quiet / medium / loud from the audio ---------------------
import torch  # noqa: E402

SONG = "\n".join(f"[{t // 60:02d}:{t % 60:05.2f}] {x}" for t, x in [
    (10, "first verse line a"), (14, "first verse line b"), (18, "first verse line c"),
    (24, "hook line one"), (27, "hook line two"), (30, "hook line one"),
    (50, "second verse line a"), (54, "second verse line b"),
    (60, "hook line one"), (63, "hook line two"), (66, "hook line one")])
whole = L.stanzas(L.parse_lrc(SONG), 0, 100, 100)
check("stanza kinds, with the parts nobody sings in", [(s["kind"], len(s["lines"])) for s in whole],
      [("Intro", 0), ("Verse", 3), ("Chorus", 3), ("Interlude", 0), ("Verse", 2), ("Chorus", 3), ("Outro", 0)])
check("a part with no words is its tag alone", [x for x in L.tagged(L.loudness(whole, None, 0, 0)).splitlines() if x.startswith("[")],
      ["[Intro]", "[Verse 1 (medium)]", "[Chorus (loud)]", "[Interlude]", "[Verse 2 (medium)]", "[Chorus (loud)]", "[Outro]"])
REFRAIN = "\n".join(f"[{t // 60:02d}:{t % 60:05.2f}] {x}" for t, x in [
    (2, "a1"), (6, "title line"), (10, "a2"), (14, "title line"), (18, "b1"), (22, "b2"), (26, "b3"), (30, "title line"),
    (34, "c1"), (38, "c2"), (42, "c3"), (46, "title line")])
ref = L.stanzas(L.parse_lrc(REFRAIN), 0, 52, 52)
check("a title line that returns alone makes no chorus; a long stanza is cut in fours",
      [(s["kind"], len(s["lines"])) for s in ref], [("Verse", 4), ("Verse", 4), ("Verse", 4)])
sts = [s for s in L.stanzas(L.parse_lrc(SONG), 0, 80) if s["lines"]]
check("stanza kinds", [(s["kind"], len(s["lines"])) for s in sts], [("Verse", 3), ("Chorus", 3), ("Verse", 2), ("Chorus", 3)])
only = L.stanzas(L.parse_lrc(SONG), 20, 40)
check("a chorus heard once in the section is still a chorus", [(s["kind"], len(s["lines"])) for s in only], [("Chorus", 3)])
RATE = 1000
wave = torch.zeros(1, 1, 80 * RATE)
for (a, b), amp in {(10, 24): 0.05, (24, 36): 0.4, (50, 60): 0.3, (60, 72): 0.5}.items():   # quiet verse, loud chorus, medium verse, loud chorus
    wave[..., a * RATE:b * RATE] = amp
L.loudness(sts, wave, RATE, 0)
check("levels from the audio", [s["level"] for s in sts], ["quiet", "loud", "medium", "loud"])
text = L.tagged(sts)
check("tag lines", [x for x in text.splitlines() if x.startswith("[")], ["[Verse 1 (quiet)]", "[Chorus (loud)]", "[Verse 2 (medium)]", "[Chorus (loud)]"])
check("no audio: verse medium, chorus loud", [s["level"] for s in L.loudness(L.stanzas(L.parse_lrc(SONG), 0, 80), None, 0, 0) if s["lines"]], ["medium", "loud", "medium", "loud"])
inst = CS_ = sys.modules["onedudeai_pack.cover_switch"].switch(
    "X:1\nT:\nM:4/4\nL:1/8\nQ:1/4=100\nK:Em\nE2 G2 B2 e2 | d2 B2 G2 E2 |\n", "", L.tagged(L.loudness(whole, None, 0, 0)), "Female", "Hard rock")
check("ACE: the parts with no words get an instrumental note", [x for x in inst[2].splitlines() if x.startswith("[")][::3],
      ["[Intro - Guitar Riff Intro]", "[Interlude - Instrumental, Full Band, Stacked Harmonies]", "[Outro - Big Ending, Ringing Chords]"])
check("YuE2: official tags, the parts with no words kept", [x for x in inst[7].splitlines() if x.startswith("[")],
      ["[Intro]", "[Verse]", "[Chorus]", "[Interlude]", "[Verse]", "[Chorus]", "[Outro]"])

CS = sys.modules["onedudeai_pack.cover_switch"]
ABC = "X:1\nT:\nM:4/4\nL:1/8\nQ:1/4=100\nK:Em\nE2 G2 B2 e2 | d2 B2 G2 E2 |\n"
out = CS.switch(ABC, "", text, "Female", "Nu metal")
ace_tags = [x for x in out[2].splitlines() if x.startswith("[")]
check("ACE tags follow the song", ace_tags, [
    "[Verse 1 - Tense Menacing Female Vocal, Palm-Muted Down-Tuned Chugs, Sparse Drums]",
    "[Chorus - Screamed Raspy Belted Female Vocal, Full Band, Wall Of Distorted Guitars]",
    "[Verse 2 - Snarled Female Vocal, Syncopated Chugging Riff, Heavy Bass]",
    "[Chorus - Screamed Raspy Belted Female Vocal, Full Band, Wall Of Distorted Guitars]"])
check("YuE2 tags are plain", [x for x in out[7].splitlines() if x.startswith("[")], ["[Verse]", "[Chorus]", "[Verse]", "[Chorus]"])
check("no level word reaches a model", ("(quiet)" in out[2] + out[7], "(loud)" in out[2] + out[7]), (False, False))
check("captions say how the song moves", ("Quiet passages that build into loud, full ones" in out[1], "Quiet passages that build into loud, full ones" in out[6]), (True, True))
check("no clean guitar in nu metal", "clean" in (out[1] + out[2] + out[6]).lower(), False)
croon = CS.switch(ABC, "", text, "Male", "Nu metal", vocal_style="Crooned")
check("vocal style is its own choice", [x for x in croon[2].splitlines() if x.startswith("[")][0],
      "[Verse 1 - Hushed Crooned Male Vocal, Palm-Muted Down-Tuned Chugs, Sparse Drums]")
check("vocal style in the caption, per section", ("hushed crooned in the verses, big sustained crooned in the choruses" in croon[1],
                                                 "hushed crooned in the verses, big sustained crooned in the choruses" in croon[6]), (True, True))
check("ACE caption says what the band plays per section",
      "Palm-muted down-tuned chugs, sparse drums in the verses, full band, wall of distorted guitars in the choruses" in out[1], True)
check("YuE2 style line says how the voice sings per section",
      "female vocal, tense menacing in the verses, screamed raspy belted in the choruses" in out[6], True)
flat = CS.switch(ABC, "", "[Verse 1 (medium)]\na\n\n[Verse 2 (medium)]\nb", "Male", "Jazz ballad")
check("no contrast between sections: the voice's general wording stays", ("warm, relaxed and behind the beat" in flat[1], "throughout" in flat[1] + flat[6]), (True, False))
nolyr = CS.switch(ABC, "", "", "Male", "Jazz ballad")
check("no lyrics: the style's own voice wording", "warm, relaxed and behind the beat" in nolyr[1], True)
yue = CS.switch(ABC, "", text, "Female", "Nu metal", model="YuE2")
check("model YuE2: the three main outputs are YuE2's", (yue[0], yue[1], yue[2], yue[9]), (yue[5], yue[6], yue[7], "YuE2"))
check("model YuE2: plain tags in the main lyrics", [x for x in yue[2].splitlines() if x.startswith("[")], ["[Verse]", "[Chorus]", "[Verse]", "[Chorus]"])
check("model ACE is the default", (out[9], out[1] != out[6], out[2] != out[7]), ("ACE Music Flash", True, True))
pick = CS.OneDudeAI_EnginePick()
check("engine pick asks only for the picked model", (pick.check_lazy_status("YuE2"), pick.check_lazy_status("ACE Music Flash"),
                                                     pick.check_lazy_status("YuE2", yue2="a"), pick.check_lazy_status("ACE Music Flash", ace="a")),
      (["yue2"], ["ace"], [], []))
check("engine pick passes the picked audio", (pick.run("YuE2", ace="A", yue2="Y"), pick.run("ACE Music Flash", ace="A", yue2="Y")), (("Y",), ("A",)))
check("engine pick is registered", "OneDudeAI_EnginePick" in pack.NODE_CLASS_MAPPINGS, True)
hand = CS.switch(ABC, "", "[Verse]\na\n\n[Chorus]\nb\n\n[Bridge]\nc", "Female", "Hard rock")
check("hand tags: verse medium, chorus loud, bridge kept", [x for x in hand[2].splitlines() if x.startswith("[")], [
    "[Verse - Raspy Female Vocal, Driving Guitar Riff]", "[Chorus - Raspy Full-Chest Belted Female Vocal, Full Band, Stacked Harmonies]", "[Bridge - Guitar Solo Build]"])
keep = CS.switch(ABC, "my caption", text, "Keep", CS.STYLE_KEEP)
check("style Keep: level words taken out, tags kept", [x for x in keep[2].splitlines() if x.startswith("[")], ["[Verse 1]", "[Chorus]", "[Verse 2]", "[Chorus]"])
check("every style has a ladder and its voice exists", [s for s in CS.STYLES if s not in CS.LADDERS or CS.LADDERS[s][3] not in CS.VOCALS], [])

node = L.OneDudeAI_SectionLyrics()
check("own mode", node.run({}, L.OWN, own_lyrics="mine")[0], "mine")
check("song name is file-safe", L.song_name("AC/DC", 'Who Made Who? "Live"'), "ACDC_WhoMadeWhoLive")
check("song name has no spaces", L.song_name("Bon Jovi", "You Give Love a Bad Name"), "BonJovi_YouGiveLoveABadName")
check("song name keeps a word with an apostrophe whole", L.song_name("The Beatles", "A Hard Day's Night"), "TheBeatles_AHardDaysNight")
check("song name without an artist", L.song_name("", "Money for Nothing"), "MoneyForNothing")
check("own mode still names the song", node.run({}, L.OWN, artist="Bon Jovi", title="Runaway", own_lyrics="mine")[2], "BonJovi_Runaway")
named = CS.switch(ABC, "", text, "Female", "Nu metal", song="BonJovi_Runaway")
check("cover name carries the style", named[8], "BonJovi_Runaway_NuMetal")
check("cover name, style with marks", CS.switch(ABC, "", "", "Male", "Synth-pop (1980s)", song="X")[8], "X_SynthPop1980s")
check("cover name, style Keep", CS.switch(ABC, "cap", "", "Keep", CS.STYLE_KEEP, song="X")[8], "X")
check("cover name, no song wired", CS.switch(ABC, "", "", "Male", "Reggae")[8], "Reggae")
check("cover name, no score", CS.switch("", "", "", "Male", "Reggae", song="X")[8], "X_Reggae")
check("three outputs", L.OneDudeAI_SectionLyrics.RETURN_NAMES, ("lyrics", "report", "song"))

if "--live" in sys.argv:
    a = sys.argv[sys.argv.index("--live") + 1:]
    hit, how = L.find_lyrics(a[0], a[1], float(a[2]))
    if not hit:
        bad.append("live: nothing found")
    else:
        text = L.cut(L.parse_lrc(hit.get("syncedLyrics") or ""), float(a[3]), float(a[3]) + float(a[4]))
        n = len([x for x in text.splitlines() if x.strip()])
        print(f"live: {how}, {hit.get('artistName')} - {hit.get('trackName')} ({hit.get('duration')} s), {n} sung lines in the section")
        if how != "synced" or n < 2:
            bad.append(f"live: {how}, {n} lines")

print("PASS" if not bad else "FAIL")
for b in bad:
    print(" -", b)
sys.exit(1 if bad else 0)
