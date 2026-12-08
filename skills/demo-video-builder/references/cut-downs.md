# Cut-downs - a shorter cut of a finished film from a sentence-level edit list (v5.3)

A finished film is often asked for again at another length: five minutes for an event, two for an executive, three
for a sales call, one for a feed. `tools/cutdown.py` makes that shorter film from the film you already built. You
write which sentences stay; the tool finds each sentence in film time through the word times, cuts the clean picture
and the voice and effects stems on that one list, lays the music bed again under the new timeline, masters to the
same loudness, stamps the credit the way the film has it, writes the captions again and checks the result. The long
film is never written to. Fictional examples only ("Acme").

Code: `tools/cutdown.py`, `gates/cutdown_gate.py` (QA row `cutdown joins`), `tools/poster.py`,
`gates/poster_gate.py` (QA row `open frame`). The cut is released like any film: `public-release-check.md`.

## 1. Two ways to a shorter film

| | An edit list (this tool) | A new film on the same takes |
|---|---|---|
| The words | the film's own sentences, fewer of them | a new, shorter script |
| The voice | the film's takes, cut in their pauses | voiced again |
| The picture | the film's rendered picture, cut with the voice | rendered again from the same recordings |
| Good for | the same story in less time: event, executive, sales | another story: another hook, another audience, lines that have to be said shorter |
| Cost | minutes, no browser, no voice engine | a film: script, voice, cues, render, QA |

Use the list when the short version can be told with sentences the film already speaks, in an order the picture
can follow. Start a new film when the cut needs a line the film does not have, or when most kept sentences would
have to be reworded: work in a copy of the project, keep its recordings and extracted clips as they are, write the
shorter script (`narration-writing.md`), check it with `python tools/budget.py`, voice and build it. Every cue is
a spoken word, so the picture follows the new narration. A 60-second cut for a feed is often the second kind: the
point has to come in the first six seconds, and a film rarely opens on it.

## 2. The list: `cuts/<name>.json`

```json
{
 "target_s": 140,
 "recipe": "executive",
 "bed": true,
 "keep": [
  {"phase": "hook", "sentence": 1, "text": "Every Monday the operations lead at Acme asks which regions missed their delivery target."},
  {"phase": "ask"},
  {"phase": "close", "sentence": [1, 2]}
 ]
}
```

| Key | Meaning | Absent |
|---|---|---|
| `target_s` | the longest the cut may run, in seconds. 0.05 s of tolerance, as for the film's own cap. It is a ceiling only: a cut far under its target passes | the recipe's default |
| `recipe` | `event`, `executive`, `sales` or `social` (section 5) | no recipe: no expectations |
| `keep` | the sentences, in the order they play | required |
| `bed` | `true`: the film's own bed and level. `false`: no music. A path, or `{"path", "db", "fade_in", "fade_out", "offset"}`: another bed | `true` |
| `tail` | `false`: do not end on the film's closing hold | `true` |
| `lead_s`, `hold_s` | the pause kept before a spliced sentence and after one | 0.15 and 0.25 |
| `fade_ms` | the audio fade at every join, 2 to 50 | 12 |
| `title`, `version` | the cut's title and draft number, when `film.json` has a `delivery` block | `<the film's title> <name>`, 1 |
| `open` | `poster` or `fade` (section 7) | `poster` for `social`, else `fade` |
| `required_phrases` | the lines this cut has to speak, in place of `qa.json required_phrases` | the film's own |

A sentence is addressed by its phase in `vo_script.py` and its number inside the phase; a sentence ends at `.`, `!`
or `?`. `sentence` is a number, a list of numbers, or left out for the whole phase. `python tools/cutdown.py list`
prints every address with its film time and length.

`text` is optional and worth keeping: when it is there it has to be the script's sentence still (case and
punctuation aside). Edit the script after the list was written and the plan fails on that entry, so a cut cannot
silently speak another line. `lead_s` and `hold_s` on one entry replace the pause kept before and after that entry:
a product screen that needs a second to be read gets `"hold_s": 1.2`, as far as the film's own pause allows.

The order of `keep` is the order of the cut. A sentence may play earlier than in the film; the plan notes it. A
list's name is letters, digits and hyphens (`exec`, `sales-3min`): it names the output file and `out/cuts/<name>/`.
A file named `cuts/_<name>.json` is parked: no command and no gate reads it. Any other file name in `cuts/` fails
the QA row, because no command can plan or build it.

## 3. Where a join may sit

| Rule | Number |
|---|---|
| The voice is measured, not assumed | `ffmpeg silencedetect` on `out/stem_vo_<name>.wav` (else `vo_<name>.mp3`): -45 dB, pauses of 0.05 s or more |
| A join sits in the pause before a sentence, or after one | the edge and its fade lie inside one measured pause |
| Pause kept before a sentence / after one | 0.15 s / 0.25 s, so two spliced sentences are 0.40 s apart |
| Sentences that follow each other in the script | one segment, no join |
| Frame grid | every edge is a whole frame; sound is cut to the sample at the same instants |
| Seam windows (`out/timeline.json` `seams`, `glSeams`; `qa.json shot_edges.dissolves`) | no edge frame inside one |
| A segment that would start inside a seam | starts after the seam has finished; when the pause ends too soon for that, in front of the seam, which then plays in full (noted) |
| A segment that would end inside a seam | ends before it begins. It never ends after one |
| A declared cut within 0.3 s inside an edge | the edge moves onto the cut, so no shot shows for a few frames; where the pause does not reach, the plan warns |
| The first sentence of the film, first in the list | the cut starts on the film's frame 0 |
| The first sentence of the film, later in the list | its segment starts inside the film's head fade (the first 0.3 s), so the picture comes up from the plate at that join: the plan warns |
| A list that does not end on the film's last sentence | the film's closing hold is appended: from the end of its last word, 4 s at most, so the credit lands where it does in the film |

The word times say where a sentence starts; they carry no word lengths, so where its sound ends is read from the
voice itself. Measured on one real narration of four minutes (a generated voice, 65 sentences, read from the
assembled track): all 66 pauses were found at -45 dB, the shortest 0.41 s; the sound of a sentence started 0.11 to
0.15 s after its first word mark, and its last word sounded for 0.14 to 0.77 s after its own mark. Taking a word to
last 0.35 s, as the caption lane does, would have been too short for 50 of the 65 endings.

Word marks are matched to the script by their letters, not by counting words: `twenty-three` arriving as one mark
still lands in its sentence, and a figure the engine wrote as digits does not stop the match. Marks that spell
other words than the script (under 90 percent alike) are another take: that phase can only be kept whole.

When a join cannot be made the plan fails and says what to do: two sentences spoken without a pause are kept
together or left out together; a pause that lies wholly inside a seam window takes no join, so the sentence on the
other side of the seam is kept as well. For a recorded voice with room tone, raise the level that counts as silent:
`qa.json "cutdown": {"silence_db": -35}`. The level is compared with every sample, not with an average, so it has to
sit above the loudest moments of the room tone: on a test voice with noise of -40 dB on average the pauses were found
at -24 dB and not at -32. A level that high also takes a quiet word ending for silence, so listen to every join of
such a cut. When fewer than half of the pauses are found, the plan and the QA row say so before they list the joins.

What the tool cannot see is whether the picture is moving at a join: a scroll or a typed line cut in half. Every
build writes `out/cuts/<name>/joins.jpg`, the frame before and the frame after each join, three joins to a row.
Look at every pair.

## 4. What is cut and what is made again

| Part | In the cut |
|---|---|
| Picture | `out/seg_<name>.mp4`, the render before the credit. One encode per segment (fast seek, exact frame count, no B-frames), then a stream copy. The encode takes its filter and its colour arguments from `tools/colour.py` (`delivery-colour.md`): a picture already on the delivery policy is only tagged, a picture rendered before v5.3 is converted to it. Burned-in captions are part of the picture and come along |
| Voice | `out/stem_vo_<name>.wav`, cut on the same list, a 12 ms fade at every join. A build that wrote no stem leaves the narration track `vo_<name>.mp3`, which is cut instead; the plan notes it for a film with a `voice_preset`, because the preset is not in that file |
| Effects | `out/sfx_<name>.wav` (or the file `film.json "sfx"` names), cut on the same list with the same fades |
| Bed | not cut: laid once from its start under the whole cut, at the film's level, ducked by the new voice with the film's own carve (`audio/carve_bed.py`), a plain sidechain without it. `bed_env` and a beat-matched in-point are not carried over |
| Master | the film's chain: pre-gain and a sample-peak limiter, then two-pass linear loudnorm to -16 LUFS / -1.5 dBTP. A dynamic fallback is refused. Kept as `out/cuts/<name>/master.wav` for exports of the cut |
| Credit | follows `film.json "creator_credit"`: stamped and checked, or left out and checked to be absent |
| Captions | written again on the new clock: from the film's caption groups (`out/caption_groups.json`) when it has a lane, so the display words and line breaks are the lane's; else one cue per kept sentence. A phase the film drops from its lane has no cue in the cut either, as in the film's own sidecars, so a cut that keeps no sentence of a phase the lane shows has no cue at all. Its `captions` row passes then and says so (`0 cues: the film drops every phase this cut keeps from its lane`), and names the command that writes every kept line from the cut's own groups file, which holds the film's groups on the cut's clock: `python tools/captions_srt.py out/cuts/<name>/caption_groups.json out/<film>_<name>.all.srt --all`, printed with the cut's own file name. In every other case a caption file with no cue fails the row: a film without a lane, a cut that keeps a sentence of a phase the lane shows, a cut whose groups file is gone or cannot be read. With `captions.ass` the word-timed `.ass` is made by `tools/captions_ass.py` from the groups on the cut's clock |
| Not made again | chapters, a translated caption file, the cue check: a cut has no scene to check |

Output: `out/<film>_<name>.mp4`, or `out/<Title>_<name>_DRAFT_v<N>.mp4` when `film.json` has a `delivery` block
(the draft name `tools/deliver.py` expects), with `.srt` (and `.vtt`, `.ass`) beside it. `out/cuts/<name>/` holds
`cut.json` (segments, joins, every kept sentence with its new time, loudness, sha256, and what the cut was built
from), `qa_report.json`, `master.wav` and `joins.jpg`.

A file of the output's name that this tool did not build is never written over: the build stops and asks for an
`"output"` of the list's own. A cut named `linkedin` or `youtube` in a project without a `delivery` block is
refused for the same reason: its file would carry the name `tools/export.py` gives the film's own export of that
preset (`out/<film>_linkedin.mp4`), and each tool would write over the other's file.

Measured on the selftest's film (1:03 at 320x180, 14 sentences, a cut of four segments and 0:35): the plan takes
under half a second and reads the voice once. The whole selftest, which builds two cuts of that film, checks them
and reads every frame back, took about 20 s on the idle build laptop and 30 to 80 s while other jobs kept its
processor busy. On a full-size film the time goes to two encodes of the kept frames (the cut, then the credit
stamp) and three loudness passes over the cut's sound.

## 5. Recipes

A recipe is a default target and what the list is expected to keep. Its expectations are warnings of the plan,
never failures: the editor decides.

| Recipe | Default | Keeps | The plan warns when | `new` takes, per phase |
|---|---|---|---|---|
| `event` | 300 s | every beat of the film in its order; the second half of each explanation goes | a phase has no kept sentence | as many as fit |
| `executive` | 140 s | the opening, the problem, one question with its answer, the decision, the close | the film's opening sentence, or every sentence of the close, is missing | 2 |
| `sales` | 180 s | the opening, what the product does in one breath, each point told once, the close | the opening or the close is missing; a sentence says 60 percent of an earlier sentence's content words again (the close is exempt) | 3 |
| `social` | 60 s | the point inside the first six seconds, one line per beat, captions in the picture | the first sentence ends after 6 s; a phase keeps two lines; the picture has no burned-in captions; the cut starts on the head-fade plate of the film (section 7) | 1 |

`python tools/cutdown.py new <name> --recipe <recipe> [--target <seconds>]` writes a first list that already fits:
the film's opening sentence, every required line and the close, then the first sentence of every phase, then the
second, up to the recipe's limit, for as long as the cut stays under the target. A closing sentence that leans on
the one before it ("That is ...") keeps that one too. `social` takes the film's opening sentence only when it is
over within six seconds and the film itself opens on a poster (section 7): a film that opens on a head fade would
give the cut a flat first frame. It is a starting point. Read it as a story, then take out and put in.

In every recipe:

- **Required lines stay.** A cut that no longer speaks a `required_phrases` line (the "fictional company" line)
  fails its own check. Decide per cut with `required_phrases` in the list, never by forgetting.
- **A figure travels with its qualifier.** When a sentence gives a number and the next one says what it does not
  mean, keep both or neither. No tool knows which sentence qualifies which.
- **Lines that lost their lead-in are listed.** A kept sentence that opens with It, That, This, They, And, But or
  So after a sentence that was cut is noted, to be read on its own.
- **The full name comes first.** With a glossary, a short form said before the full name was said in the cut is a
  warning: the sentence that names it was cut.

## 6. Checks and release

`build` ends with the cut's own checks, written to `out/cuts/<name>/qa_report.json` in the shape of the film's QA
report; `python tools/cutdown.py check <name>` runs them again.

| Row | Passes when |
|---|---|
| `source film` | the film the cut is made from passed its gates: `out/qa_report.json` is for that film, full profile, nothing failing, not older than the clean picture. The film's own row `cutdown joins` is left out of this: it judges the lists, not the film. A film already delivered passes on its delivery record |
| `cutdown joins` | no join where the voice sounds, none inside a seam window, the length within the target, and the file is the one the list describes, built from the picture and the narration the project holds now: edit the list, or render or voice the film again, and this row fails until the cut is built again |
| `container`, `duration` | the picture's size and rate; the frames a player gets equal the plan's |
| `loudness` | -17 to -15 LUFS, true peak at or under -1 dBTP |
| `required lines` | every required line is in a kept sentence |
| `captions` | the `.srt` is in order and ends inside the cut |
| `open frame` | only for a cut that opens on a poster (section 7) |
| `CREDIT` | present, or absent when the film leaves it out |

The film's own QA carries one row for all lists, `cutdown joins` (`gates/cutdown_gate.py`): every list in `cuts/`
still resolves, its joins sit in pauses and outside seam windows, and it is not longer than its target. Voice the
film again and a list whose joins no longer fit fails there. A cut built from an earlier list or narration passes
with a `warn:` while its recorded joins still sit in pauses, and fails when they do not. A project with no `cuts/`
folder gets `not configured - skipped`.

A built cut goes stale when the film changes under it. `cut.json` records what the cut was built from: its
segments, the list's own settings (bed, fade, opening, title), the narration clock, and the clean picture by size,
time and sha256. Render the film again and the cut still shows the earlier picture, whatever the film's new QA
report says: `check <name>` then fails `cutdown joins` until the cut is built again, and the film's QA row says so
as a `warn:`. A picture that was only written again with the same bytes (a build with no change) is not stale.

A cut is a new film for release. The sign-off of the long film names another file, so the release check sends it
back to the owner:

```bash
python tools/release_check.py --film out/Acme_Monday_Film_exec_DRAFT_v1.mp4 [--post post.txt]
python tools/deliver.py --film out/Acme_Monday_Film_exec_DRAFT_v1.mp4 --title "Acme Monday Film, executive cut" --approved-by "<the owner's words>"
```

Both tools ask `cutdown.cut_state(project, film)`: it runs the checks above again and answers with the verdict and
one sentence, because a report on file can be older than a new render of the film.

- **The release check of a cut** writes its record into `out/cuts/<name>/` (`RELEASE_CHECK.md`,
  `release_check.json`), so it never replaces the long film's record in `out/`. It reads the sentences the cut
  keeps, not the whole script: a sweeping word is listed only when a kept sentence says it, and a figure of the post
  that no kept sentence says goes to the owner, because the cut may no longer carry it.
- **Delivering a cut** moves it under its own title (`title` in the list, else the film's delivery title and the
  cut's name; `--title` overrides) and leaves `film.json` `status` as it is: the long film may still be a draft.
  With no `delivery` block in `film.json`, `--dir` is enough for a cut. A cut made from a film whose picture
  carries the Draft mark is refused with the film (`capability-labels.md`).
- **An export of a cut** (`python tools/export.py --film <the cut>`) takes its sound from the cut's own master,
  `out/cuts/<name>/master.wav`, else from the sound inside the cut, and never from the long film's master.
  `--fill reflow` is refused for a cut and `--fill auto` means `band`, because the reflow table is on the long
  film's clock; its share pack leaves out the long film's chapters, timeline, sound sheet and wording sheet.

## 7. The poster frame and the opening

A film in a feed is shown by its first frame, and films open on a head-fade plate. Two things follow.

**A poster.** `python tools/poster.py --at auto [--cut <name>]` picks a beat frame and writes it as
`<film>_poster_1920x1080.png` and `<film>_poster_1280x720.png`, with `<film>_poster.json` (the time, the measures,
the table of candidates).

| Rule | Number |
|---|---|
| Candidates | the settled part of every recreated segment (`FILM.holds`), 0.3 s into every footage shot and its middle, 0.3 s after every sync point, 0.5 s after every cut, the middle and the 85 % point of every phase and, in a film with burned-in captions, the middle of every gap of half a second or more between two captions. A film with neither `out/timeline.json` nor phase times: twelve evenly spaced frames |
| Left out | the first 0.3 s, inside a seam window (0.1 s of margin), under a burned-in caption, the last 4.1 s of a credited film, a shot whose footage has people nobody has cleared (the media ledger, matched by the clip's name) |
| Ink | 8 to 60 percent of the frame's cells (a grid 32 wide, 18 high) carry anything but the ground colour. A headline on a plain card is about 10 percent |
| Reading line | the tallest line of text is 5 percent of the frame height or more |
| The pick | the tallest reading line (over 15 percent counts as 15), then the ink nearest 25 percent, then the earliest. The same film gives the same pick |

No frame within the rules: exit 1 with the table, and `--at <seconds>` writes the frame that is on screen at that
second, with a note when it does not meet the rules. For a cut-down (`--cut <name>`) the film's beat frames are
moved to the cut's clock, the middle of every kept sentence is added, and 0.15 s on each side of a join is left out.
The tool does not look for faces: "people nobody has cleared" is the people review recorded in the media ledger.
`poster.poster_for(project, film)` gives another tool the poster on record beside a film (its time, its images,
whether the film was built again since), so a review sheet can show it first.

**The opening.** A film made for a feed says `"open": "poster"` in `film.json`. Only that explicit key switches
the poster row on: `"genre": "social"` alone does not, and the brief tool does not write the key. A cut-down with
the `social` recipe opens on a poster unless its list says `"open": "fade"`. Row `open frame`
(`gates/poster_gate.py`) then asks that frame 0 is a picture, not a flat plate, and that a reading line is on
screen at 0.0, 0.25 or 0.5 s. A film with no `"open"` key, or with `"open": "fade"`, keeps the head fade and the
built-in `open frame` row of 5.2.6: a booth loop restarts on its fade. Every film prints exactly one `open frame`
row. Any other value of `"open"` fails the row: a typing mistake is not "not configured". The poster row runs in
the full QA profile; `python tools/poster.py --open` prints the row for any film or cut.

The key asks; it does not draw. The scene has to open that way: its first card complete at t = 0, and no head fade
over it (in the example scene, the plate that fades out over the first 0.3 s). A cut-down that opens on a poster
and starts with the film's first sentence starts on the film's first frame; when the film opens on a head fade the
plan warns, because that frame is the plate. Start the list on a later sentence, or give the list `"open": "fade"`.

The reading line is read with the leak gate's text engine. Measured on the build laptop: a 130-pixel headline on a
1080-line frame is read as a line of 11.1 percent. Without an engine the line is estimated from the pixels (8.7
percent for the same frame); the estimate takes a short bar chart for a line, so it can pass the row with a `warn:`
and never fails it.

## 8. Worked example (fictional)

The selftest's film: Acme Monday, 1:03, seven phases, fourteen sentences, a seam across the start of the notebook
beat and a dissolve before the question.

```bash
python tools/cutdown.py list
python tools/cutdown.py new exec --recipe executive --target 36
```

```
CUT  exec  (executive, target 36 s)  from out/Acme_Monday.mp4
  seg  film time          length  plays at  keeps
    1     0.00 -    6.70    6.70    0:00.0  hook:1  "Every Monday the operations lead at Acme asks…"
    2    11.77 -   23.83   12.07    0:06.7  name:1-2, nb:1  "Acme Console answers it where the data lives."
    3    30.73 -   34.23    3.50    0:18.8  ask:1  "Which regions missed their target last week?"
    4    50.63 -   63.20   12.57    0:22.3  close:1-2  "On Monday morning the operations lead knows w…"
  join  plays at   leaves the film at  re-enters at  pause  placed by
     1    0:06.7                6.70         11.77   0.38  pause / pause
     2    0:18.8               23.83         30.73   0.37  pause / dissolve
     3    0:22.3               34.23         50.63   0.32  pause / cut
  length 0:34.8 (34.8 s) of 36 s, headroom 1.2 s; 4 segments, 3 joins; pauses measured on out/stem_vo_film.wav
```

Seven sentences became four segments: `name:1`, `name:2` and `nb:1` follow each other in the script, so they are
one segment with no join, and the seam between them plays as it does in the film. Join 2 re-enters after the dissolve
has finished. Join 3 re-enters on the declared cut to the closing card, 0.07 s later than the pause alone would
put it.

Add the proof line, `{"phase": "answer", "sentence": 2}`, and the plan fails before anything is cut:

```
  length 0:38.8 (38.8 s) of 36 s, OVER by 2.8 s; 5 segments, 4 joins; pauses measured on out/stem_vo_film.wav
  FAIL  the cut runs 0:38.8 (38.8 s), 2.8 s over its target of 36 s: take sentences out, or raise "target_s"
  note  answer:2 opens with "It" and the sentence before it is not in the cut: read it on its own ("It shows the row that proves each one.")
```

A list that starts at the notebook, with no sentence before it, starts in front of the seam and says so:

```
  note  segment 1 starts 0.57 s before its first word, in front of the seam title→nb, which then plays in full: its first frames show the shot before it. Look at this join on the sheet; keeping the sentence before nb:1 removes it
```

Back on the first list:

```bash
python tools/cutdown.py build exec
```

```
  [1/5] picture   4 segments, 1045 frames
  [2/5] sound     voice and effects on the same list, 12 ms fade at every join
  [3/5] mix       bed music/bed.wav at -14.0 dB, laid once under 0:34.8
        bed carved around the new voice (dynamic), as in the film
        master linear, I -15.97 LUFS, TP -13.67 dBTP
  [4/5] mux, credit
        credit stamped: last 4.0 s
  [5/5] captions, record, checks
CHECK  out/Acme_Monday_exec.mp4
  source film        PASS  1 gate passes on out/Acme_Monday.mp4
  cutdown joins      PASS  exec 0:34.8 of 36 s, 3 joins in pauses, built
  container          PASS  320x180 30/1
  duration           PASS  1045 frames = 0:34.8 of 36 s
  loudness           PASS  I -15.98 LUFS  TP -13.66 dBTP
  required lines     PASS  1 present in the kept sentences
  captions           PASS  8 cues on the cut's clock
  CREDIT             PASS  "Crafted with FDE Demo Builder  ·  by Ahmed Awan" on the end screen
ALL CUT CHECKS PASS  (0 failed)

CUT BUILT  out/Acme_Monday_exec.mp4  0:34.8 (34.8 s)  joins: out/cuts/exec/joins.jpg
```

The selftest builds two cuts of this film and reads the frame number back from every frame of each: every frame is
the one the list names, in order, and the cut voice is exactly 1600 samples long for each frame.

## 9. Limits

- The tool checks where the voice is silent and where seams are declared. It does not see motion at a join: look at
  `joins.jpg`.
- Nobody has heard the cut. The joins are in measured pauses and the loudness is measured; listen once before it
  goes out.
- A cut speaks only sentences the film speaks. It cannot shorten a line.
- Burned-in captions and a burned-in translation lane come along with the picture. A film that will be cut several
  ways is best built with `captions.burn: false`, so each cut carries its captions as files.
- Delivery and the release check judge a cut by its own checks (`cutdown.cut_state`, which writes
  `out/cuts/<name>/qa_report.json`), not by the long film's QA report. `qa_film.py` is not run on a cut: a cut has
  no scene, timeline or script of its own, and the long film's gates stand for its picture and voice through the
  row `source film`.
- A cut has a length ceiling and no floor: a cut of ten seconds against a target of 140 passes.
- On a second-language QA run (`qa_film.py --variant`) the row `cutdown joins` reads the source script, whose
  clock and lists it judges.
- The staleness test follows the clean picture, the narration clock and the list. A bed, an effects stem or a
  voice chain that changed while the clock stayed the same is not noticed: build the cut again after such a change.
- The numbers in this file were measured on the selftest's films (320x180) and on one real narration that was
  planned, not cut. No cut of a full-size film has been timed.
- Chapters are not re-timed. A cut of a few minutes rarely needs them.

Selftest: `python tools/cutdown.py --selftest` (the planner on a synthetic film with every rule on a list that must
trip it and one that must not, then two cuts built with ffmpeg and read back frame by frame),
`python gates/cutdown_gate.py --selftest`, `python tools/poster.py --selftest` (one real read when the fast text
engine is installed), `python gates/poster_gate.py --selftest`. All four run on synthetic fixtures in a temporary
folder, with no browser and no voice engine. The two gates take a second or two. The two tools start ffmpeg for
every cut and every measured frame, so their time follows the machine: about 20 s and 12 s on the idle build laptop.
Without ffmpeg on the path each of the four passes with a note: the cut-down gate reads its lists on estimated word
ends, and the parts that build or read a film are skipped.
