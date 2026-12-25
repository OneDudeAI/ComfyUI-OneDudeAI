# ComfyUI-OneDudeAI

## Group Play

Drop it inside a group — a native ComfyUI group or one of Pixaroma's own
pixgroup frames — and resize it as big as you need so it stays readable
when zoomed way out. Its color comes from the node's own right-click color
(the standard picker, same as every other Pixaroma node), not the group.

- **Idle**: a play circle. Click it to queue only that group's output nodes
  (same partial-run call ComfyUI-Pixaroma's pixgroup module uses).
- **No output node in the group**: a warning toast instead of running —
  put a Save/Preview node in the group first.
- **Running**: the circle becomes a progress ring showing the *current
  node's* step progress, with a cancel "X" in the center, plus a vertical
  bar + percentage showing the *whole run's* progress (nodes finished so
  far out of the run's total, from ComfyUI's own `progress_state` event —
  an approximation early in a run that becomes exact once every node has
  started at least once). The X calls ComfyUI's one global interrupt — it
  stops whatever is currently executing, not provably just this group
  (ComfyUI has no per-group cancel). Fine for single-job use.
- Every shape has a black contrast halo, so it stays visible even if you
  pick a flat "solid color" that sets the node's title and body to the
  same hex.

Works in both renderers, and rebuilds live if you flip ComfyUI's
"Modern Node Design (Nodes 2.0)" setting mid-session (no page reload
needed) — same renderer-switch handling Pixaroma's own nodes use. Classic
paints the circle on the node's own canvas; Nodes 2.0 gets an inline-SVG
DOM widget instead, since that renderer never calls `onDrawForeground`.

## Cover Switch (singer + style)

`OneDudeAI_CoverSwitch` sits between an ABC score (SheetSage2 or a score box) and ACE Music Flash Generate Music or
YuE2 Generate Music. Pick the model, a singer, a style and a vocal style; it moves the vocal line an octave or the whole
song to another key without changing the melody, simplifies or removes chord names, and writes the description and the
lyric sheet in the picked model's form: sentences and tags with a note after a dash for ACE Music Flash, one comma line
and plain tags for YuE2. A stanza's note follows the song: the level Section Lyrics measured for it (quiet, medium,
loud) picks what the style's band plays and how the voice sings there.
Outputs: `abc`, `caption`, `lyrics` (the picked model's form), `seconds`, `report`, `yue2_abc`, `yue2_style`,
`yue2_lyrics`, `name` (song and style, for the file name), `model` (for Engine Pick).

## Section Lyrics (words of the picked part)

`OneDudeAI_SectionLyrics` takes the `audio` output of Load Audio Pixaroma and gives back the words sung inside the
window picked there. It reads the loader's file and start point from the queued prompt, the artist and title from the
file's tags (or its name, or the node's two boxes; `auto` means read them from the file), finds time-stamped lyrics on
[lrclib.net](https://lrclib.net) and keeps the lines between the section's start and end. It marks each stanza
`[Verse]` or `[Chorus]` (two lines in a row that come back together) with its level measured on the recording, and
puts `[Intro]`, `[Interlude]` or `[Outro]` where nobody sings for long. Nothing found, or mode `My own lyrics`: the
text wired into `own_lyrics` goes out. It needs the internet; only the artist and the title are sent.
Outputs: `lyrics`, `report`, `song` (artist and title, for a file name). Tests: `python tests/test_lyrics_section.py`.

## Engine Pick (runs the picked model)

`OneDudeAI_EnginePick` takes Cover Switch's `model` output and the decoded audio of both chains (`ace`, `yue2`), and
passes on the picked one. Its audio inputs are lazy, so only the picked model's chain runs.

## Workflow

`workflows/OneDudeAI_ABC123.json`: a song, or a part of one, turned into a cover by another singer in another style
with ACE Music Flash or YuE2. It also needs ComfyUI-Pixaroma and ComfyUI-VideoHelperSuite. YuE2 and SheetSage2 are
licensed CC BY-NC 4.0 (non-commercial).

Transposing is ACE Music's own code: `ace_transpose.py` is copied unchanged from
[ACE-Music-V1-Flash](https://github.com/ACE-Music/ACE-Music-V1-Flash) (`acemusic/cover/transpose.py`), Apache-2.0,
see `ace_transpose.LICENSE.txt`. Tests: `python tests/test_cover_switch.py`.
