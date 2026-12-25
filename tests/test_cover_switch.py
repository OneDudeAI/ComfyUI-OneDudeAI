"""Checks Cover Switch on real scores: the melody (intervals and rhythm) must survive every change.
Reads pitches with its own reader, not the node's. Prints PASS or FAIL and the problems.
Run: D:\\ComfyUI-Easy-Install\\python_embeded\\python.exe -I tests\\test_cover_switch.py
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
PACK = Path(__file__).resolve().parent.parent
if len(sys.argv) > 1:
    PACK = Path(sys.argv[1])
spec = importlib.util.spec_from_file_location("onedudeai_pack", PACK / "__init__.py", submodule_search_locations=[str(PACK)])
pack = importlib.util.module_from_spec(spec)
sys.modules["onedudeai_pack"] = pack
spec.loader.exec_module(pack)
CS = sys.modules["onedudeai_pack.cover_switch"]
T = sys.modules["onedudeai_pack.ace_transpose"]

WF = Path("D:/ComfyUI-Easy-Install/ComfyUI/user/default/workflows/OneDudeAI")
SAMPLE = """X:1
T:
M:4/4
L:1/8
Q:1/4=90
V: Vocal clef=treble name="Vocal Melody" snm="Vocal"
V: Ins clef=treble name="Ins Melody" snm="Inst."
K:Eb
% verse
V: Vocal
"Eb"G2 B2 "Cm7"c3 =B|"Fm7b5"_A2 ^F2 "Bb7"G4|"Ebmaj7/G"e2 d c B2 z2|
V: Ins
Z2|E,2 G,2 B,2 e2|
"""
bad = []


def find_score(o):
    if isinstance(o, str):
        if o.lstrip().startswith("X:"):
            return o
        if o[:1] in "{[":
            try:
                return find_score(json.loads(o))
            except ValueError:
                return None
    for v in o.values() if isinstance(o, dict) else o if isinstance(o, list) else []:
        r = find_score(v)
        if r:
            return r


def scores():
    found = {"sample": SAMPLE}
    for f in sorted(WF.glob("*.json")) if WF.exists() else []:
        try:
            nodes = json.loads(f.read_text(encoding="utf-8")).get("nodes", [])
        except ValueError:
            continue
        for n in nodes:
            s = find_score([n.get("properties"), n.get("widgets_values")])
            if s and "K:" in s and s not in found.values():
                found[f"{f.stem}#{n['id']}"] = s
    return found


MAJOR = {"C": 0, "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7, "F": -1, "Bb": -2, "Eb": -3, "Ab": -4, "Db": -5, "Gb": -6, "Cb": -7}
NAT = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
ACC = {"^^": 2, "^": 1, "=": 0, "_": -1, "__": -2}


def signature(key):
    m = re.match(r"\s*([A-G][#b]?)\s*(\w*)", key)
    mode = m[2].lower()
    fifths = MAJOR[m[1]] if m[1] in MAJOR else MAJOR[{"G#": "Ab", "D#": "Eb", "A#": "Bb"}[m[1]]] + 0
    if m[1] in ("G#", "D#", "A#"):  # only as minor tonics: G#m = B major, D#m = F# major, A#m = C# major
        fifths = {"G#": 8, "D#": 9, "A#": 10}[m[1]]
    if mode.startswith("m") and not mode.startswith(("maj", "mix")):
        fifths -= 3
    elif mode and not mode.startswith("maj"):
        raise ValueError(f"mode not handled by the test reader: {key}")
    order = "FCGDAEB" if fifths >= 0 else "BEADGCF"
    return {x: (1 if fifths >= 0 else -1) for x in order[: abs(fifths)]}


def read(abc):
    """{voice: [pitch, ...]}, {voice: rhythm skeleton}, chord names."""
    pitches, shape, chords, voice, sig, body = {}, {}, [], "_", {}, False
    for line in abc.split("\n"):
        v = re.match(r"\s*V:\s*(\S+)", line)
        if v:
            voice = v[1]
            continue
        f = re.match(r"([A-Za-z]):(.*)$", line)
        if f and not line.startswith("|"):
            if f[1] == "K":
                sig, body = signature(f[2]), True
            continue
        if not body:
            continue
        text = line.partition("%")[0]
        chords += re.findall(r'"([^"]*)"', text)
        text = re.sub(r'"[^"]*"', "", text)
        bar = {}
        for m in re.finditer(r"(\^\^|__|\^|_|=)?([A-Ga-g])([,']*)|(\|)", text):
            if m[4]:
                bar = {}
                continue
            letter = m[2].upper()
            octave = (1 if m[2].islower() else 0) + m[3].count("'") - m[3].count(",")
            if m[1]:
                bar[(letter, octave)] = ACC[m[1]]
            pitches.setdefault(voice, []).append(60 + 12 * octave + NAT[letter] + bar.get((letter, octave), sig.get(letter, 0)))
        shape[voice] = shape.get(voice, "") + re.sub(r"(\^\^|__|\^|_|=)?[A-Ga-g][,']*", "n", text) + "\n"
    for v in list(shape):
        pitches.setdefault(v, [])
    pitches.setdefault(T.vocal_voice(abc) or "_", [])
    shape.setdefault(T.vocal_voice(abc) or "_", "")
    return pitches, shape, chords


def check(name, cond, why):
    if not cond:
        bad.append(f"{name}: {why}")


summary = []
for name, abc in scores().items():
    p0, s0, c0 = read(abc)
    vocal = T.vocal_voice(abc) or "_"
    others = [v for v in p0 if v != vocal]
    for octs in (1, -1):
        p, s, c = read(T.shift_vocal(abc, octs))
        check(name, p[vocal] == [x + 12 * octs for x in p0[vocal]], f"vocal octave {octs}: sung notes are not all moved 12 semitones")
        check(name, all(p[v] == p0[v] for v in others), f"vocal octave {octs}: another voice changed")
        check(name, s == s0 and c == c0, f"vocal octave {octs}: rhythm or chords changed")
    for n in range(-12, 13):
        out = T.transpose(abc, n)
        p, s, c = read(out)
        check(name, all(p[v] == [x + n for x in p0[v]] for v in p0), f"key shift {n}: a note is not moved exactly {n} semitones")
        check(name, s == s0, f"key shift {n}: rhythm changed")
        check(name, len(c) == len(c0), f"key shift {n}: chord count changed")
        back, _, _ = read(T.transpose(out, -n))
        check(name, back == p0, f"key shift {n} and back: notes differ from the original")
    for mode in ("Simplify", "Remove"):
        p, s, c = read(CS.set_chords(abc, mode))
        check(name, p == p0 and s == s0, f"chords {mode}: notes or rhythm changed")
        check(name, len(c) == (len(c0) if mode == "Simplify" else 0), f"chords {mode}: wrong chord count {len(c)}")
        check(name, all(re.fullmatch(r"[A-G][#b]?(m|dim|aug)?", x) for x in c), f"chords {mode}: not plain chords: {sorted(set(c))[:6]}")
    lyrics = "Line one of the song\nLine two\n\n[Chorus]\nSing it loud\n\n[Bridge - Quiet]\nHush"
    for style in [CS.STYLE_KEEP] + list(CS.STYLES):
        for singer in CS.SINGERS:
            for tempo in CS.TEMPOS:
                out, cap, lyr, secs, rep, yabc, ycap, ylyr, _name, _model = CS.switch(abc, "My own caption.", lyrics, singer, style, tempo_mode=tempo)
                p, s, _ = read(out)
                d0 = [b - a for a, b in zip(p0[vocal], p0[vocal][1:])]
                check(name, [b - a for a, b in zip(p[vocal], p[vocal][1:])] == d0, f"{style}/{singer}: melody intervals changed")
                check(name, s[vocal] == s0[vocal], f"{style}/{singer}: vocal rhythm changed")
                check(name, cap and len(cap) + len(lyr) <= 4096 and "{g}" not in cap + lyr, f"{style}/{singer}: bad caption or lyrics")
                check(name, (singer.lower() in cap.lower()) == (singer != "Keep"), f"{style}/{singer}: singer word wrong in caption: {cap[:60]}")
                check(name, "[Bridge - Quiet]" in lyr and "WARNING" not in rep, f"{style}/{singer}: tag overwritten or warning: {rep[-80:]}")
                if style != CS.STYLE_KEEP:
                    lo, hi = CS.STYLES[style]["bpm"]
                    q = CS.tempo(out)
                    check(name, tempo == "Keep" or lo <= q <= hi, f"{style}: tempo {q} outside {lo}-{hi}")
                    check(name, "[Chorus - " in lyr, f"{style}: chorus tag got no note")
                    check(name, secs > 0, f"{style}: no length")
    for style in CS.STYLES:
        out, _c, _l, secs, rep, yabc, cap, lyr, _name, _model = CS.switch(abc, "", lyrics, "Female", style)
        check(name, cap.startswith("English, ") and "female vocal" in cap and not re.search(r"[\[\]\n.]", cap), f"{style}: YuE2 style line wrong: {cap[:90]}")
        yrep = CS.switch(abc, "", lyrics, "Female", style, model="YuE2")[4]
        check(name, lyr == lyrics and "mode to melody" in yrep and chr(34) not in yabc.split("K:", 1)[1], f"{style}: YuE2 lyrics changed or no mode advice")
    pv, bars = CS.vocal_stats(abc)
    summary.append(f"{name}: key {CS._field(abc, 'K')}, {len(pv)} sung notes, {bars} bars, middle {CS._name(sorted(pv)[len(pv) // 2]) if pv else 'none'}, test reader: { {v: len(x) for v, x in p0.items()} }")

node = pack.NODE_CLASS_MAPPINGS.get("OneDudeAI_CoverSwitch")
check("pack", node is not None and "OneDudeAI_GroupPlay" in pack.NODE_CLASS_MAPPINGS, "node not registered beside Group Play")
if node:
    it = node.INPUT_TYPES()
    args = {k: (v[1].get("default") if isinstance(v[0], list) or v[0] == "STRING" and "default" in v[1] else SAMPLE) for k, v in it["required"].items()}
    res = node().run(**args)
    check("pack", len(res) == len(node.RETURN_TYPES) == 10 and res[0].startswith("X:1"), "run() with the defaults failed")

print("\n".join(summary))
print("FAIL |" if bad else "PASS |", f"{len(bad)} problems" if bad else f"{len(summary)} scores", *sorted(set(bad))[:12], sep="\n" if bad else " ")
sys.exit(1 if bad else 0)
