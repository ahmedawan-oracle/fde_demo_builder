# Whole-cut review — the reviewer proposes, you choose (v5.1; first-viewer pass and note form v5.3)

Gates find what is wrong in a frame or at a cut. A film is also wrong or right as a whole: the rhythm of its shot
lengths, the kind of transition at each cut, whether the grade holds from the first beat to the last, whether the
loop closes. That pass is a viewing, not a measurement, and its notes arrive as approximate timecodes. Two things
make them usable: snapping each note to the edit, and recording the decision on each note — including the
rejections. Code: `agents/demo-qa-reviewer.md` (the whole-cut pass), `tools/review_notes.py`, `tools/export.py
share_pack` (the table in `DELIVERY.md`), `tools/review_sheets.py` (the film's own frames on sheets).

v5.3 puts a second kind of viewing in front of it, the first-viewer pass, and gives every note one form.

## The first-viewer pass (v5.3)

The people who made a film know what every frame is meant to say. A first viewer does not. This pass is done by
somebody who has only two things: `STORYBOARD.md` and the frames of the finished film. They do not get the brief,
the script or the scene files, and they do not ask the makers what a frame means. A colleague can do it, and so
can a reviewer agent that is handed nothing else. The reviewer agent takes this pass first, before it reads the
brief, the script or the scene files, and reports the sentences with its notes.

The frames come from the film itself. `python tools/review_sheets.py` writes them under `out/review/sheets/`:
`beats_NN.jpg` (every shot and every recreated segment 0.3 s after it starts and, when it is longer than 1.5 s, at
its midpoint), `cuts_NN.jpg` (five frames around every cut and seam) and `phone_NN.jpg` (the beat frames at 360 px
wide, one column).

1. **One sentence per key frame.** For every frame of the beat sheet, write one sentence that names what is on it,
   with no context: "A notebook page with two parts, each a heading, four lines of code and one output row; a
   yellow marker lies on the row late orders: 412, regions over target: 3." Then hold the sentence against the
   beat's `screen:`, `start:` and `end:` lines. A frame the viewer cannot name, or names differently from the
   storyboard, is a note.
2. **The narration hidden.** Go through the beat sheet in order with the storyboard's `vo:` lines covered, or
   watch the film with the sound off and the caption lane covered. After each product beat, say what was wrong
   before it, what the product did, what on the screen proved it and what was true at the end. Then uncover the
   beat's `problem:`, `capability:`, `proof:` and `result:` lines and compare. A beat whose picture gives no answer
   to one of them leans on its narration, and that is a note. After the last beat, say what changed for the
   customer, and hold that against the storyboard's closing line.
3. **Phone size.** Read the phone sheet. Every word and every figure that cannot be read there is a note. The
   sheet marks the claims that the `claim legible` row measured as small.

## The whole-cut pass (demo-qa-reviewer, last step)

Watch the whole cut once at speed, then once with the shot list open, and write one note per observation:

| Lens | What to look for | Note kind |
|---|---|---|
| rhythm | shot lengths against the narration pace — a run of equal lengths reads as a slideshow, one long beat after short ones reads as a stall; the breather is the one deliberate still. On a locked film a product screen that holds while the voice explains it is by design. Where nothing happens at all, propose real action (run the scroll, step the highlight, cut to real footage, shorten the beat and its words), never a camera move | `rhythm` |
| transition per cut | name what the cut *is* (hard cut on a word, seam on the current, gl accent, match-cut hand-over, reveal, ledger dissolve) and whether that is what the ledger says; a dissolve the ledger does not declare, or a fade through the ground between scenes, is a finding, not a style | `cut` |
| grade | the recreated layers keep one palette and one contrast across the film; product footage keeps its own and is never graded; a jump at a cut between two recreated beats is a note, and so is a jump between two shots of camera footage | `grade` |
| loop closure | for a booth loop, the last frame against the first: does the dip land on the same ground, does the credit clear before the head fade | `loop` |

The agent does not change files; it hands the notes over.

## One line per note (v5.3)

A note from either pass is one line with five parts, in this order: the time, where, the problem, the exact
change, and what stays.

```
0:37 (1) beat 06, the answer card: the figure is spoken before the outline is on it. Change: start the outline 0.3 s earlier. Keep: the wording and the dissolve into the close.
0:27.5 (2) beat 04, the notebook: the scroll stops with a block of code cut at the top edge. Change: park the page 40 px lower. Keep: the marker and its word.
0:49 (3) beat 07, the close: the rule under the title is drawn before the title is complete. Change: start the rule on the last word. Keep: the card and its hold.
```

- **The time** as read off the player. It comes first, so `review_notes.py import` reads the line and snaps it to
  the edit.
- **Where**: the beat, the shot or the element, in the storyboard's words.
- **The problem**: what a viewer sees or hears, in one clause. "Boring" or "off" is a verdict; say what happens on
  screen.
- **The exact change**: one change, with its number or its words. "Start the marker 0.3 s earlier", not "tighten
  the timing".
- **What stays**: what the editor must not touch while making the change. This part keeps a short note from
  starting a rebuild.

The number in brackets is the priority, one of three: (1) a viewer is misled, or a rule of the film is broken;
(2) the film is weaker for it; (3) finish, which no viewer would miss. `review_notes.py` has no field for it, so
it leads the text of the note. A review gives no numeric score: a score does not say which line to change, and
the notes do. In its place the review names the three changes to make first.

Fix in this order: wording, then timing, then detail. A change of wording moves the clock, so it goes first. Once
the picture is keyed it is a locked revision, checked with `python narration_lint.py --against <the script the
picture was cut to>` before any line is voiced again (`narration-writing.md` section 9). Timing follows the words.
Detail comes last, because a detail in a beat that is then re-timed or cut is work thrown away.

## The ledger (`tools/review_notes.py`)

```
python tools/review_notes.py add --t 12.4 --note "the title leaves before the word" --kind cut --by reviewer
python tools/review_notes.py import notes.txt                 # "12.4 note" | "0:12.4 note" | "t=12.4 note" | "[12.4] note" | "12.4 s note"
python tools/review_notes.py decide 1 --accept --why "moved the exit 0.3 s later"
python tools/review_notes.py decide 2 --reject --why "the comma before the send is deliberate (SEAM.comma)"
python tools/review_notes.py list | table
```

Every note is snapped to the nearest boundary of the edit in `out/timeline.json` — a seam row (by id), a cut, a shot
start or end, the head or the tail — and keeps the distance it moved (`+0.70 s`). A timecode read off a player is
never a frame; the edit is. `remap` moves the notes with the edit after a narration regen.

`out/review/review_notes.json`: `{film, timeline, notes:[{n, t, shot:{t, label, delta}, note, kind, by, accepted,
why}]}`. `accepted` is `null` until decided; `list` exits 1 while anything is pending, so a pack is not shipped with
undecided notes.

## Why rejections are kept

A note that was seen and declined is information for the next reader — the stakeholder who had the same thought,
the editor who rebuilds the film in a year. `export.py --preset share_pack` prints the full table into
`DELIVERY.md` under *Reviewer notes — proposed, decided*: at, nearest boundary, kind, note, **accepted** /
**rejected**, why, and the count. The reviewer's eye proposes; the editor decides; the delivery shows both.

Selftest (no browser, no ffmpeg): `python tools/review_notes.py --selftest` — boundaries from a synthetic timeline,
snapping, the import forms, decisions persisting, the table, remap after a changed clock. `python tools/export.py
--selftest` proves the table lands in `DELIVERY.md`.
