# Span render and review sheets - one range rendered for review, and the film on three sheets (v5.3)

A change to one beat used to cost a render of the whole film. `tools/span.py` renders only the frames of a range,
gives them the sound of that range and writes a clip that is watched on its own. On request it also assembles a
review patch: the previous take with the new range in its place. `tools/review_sheets.py` lays a finished film out
as stills: every beat, the frames around every cut, and the beats at the width of a phone. Both are review tools.
The film that ships is one full render.

Code: `render_frames.js` (the range, the capture hashes, the plan), `tools/span.py`, `tools/review_sheets.py`.
`span.py` needs what a build needs. `review_sheets.py` needs ffmpeg and ffprobe only: no browser, no imaging package.
Numbers on this page were measured on ffmpeg 8.1.1 with synthetic films (1080p test patterns, and small clips whose
frames carry their own number) and, where a line says so, with finished 1080p renders read back from disk. No scene
was rendered in a browser for them; section 6 says what that leaves open.

## 1. The renderer: a range, capture hashes, a plan

```bash
node render_frames.js scenes/film.html out/x.mp4 39.767 30 96 3 --from 12 --to 18.2 --hashes out/x.frames.json
```

| flag | what it does |
|---|---|
| `--from <s>` `--to <s>` | Render frames `round(from x fps)` to `round(to x fps) - 1` of the film and nothing else. The workers split that range. Each chunk opens with a cold `__seek` at its absolute film time, so a frame of the range is the frame a full render gives at that index. The output's own timestamps start at zero. One flag alone runs from the start or to the end. |
| `--hashes <file>` | Write the md5 of every captured frame as JSON: `first_frame`, `frames`, `chunk_starts`, `quality`, `bytes` (the size of the output the list belongs to) and `md5`, one entry a frame. `RENDER_HASHES=1` does the same without the flag and names the list `<out>.frames.json`. About 35 bytes a frame: 250 kB for four minutes. |
| `--plan` | Print the plan as one JSON line and exit: frames, range, chunks with their seek times, the encoder command. No browser is started. |

The receipt (the last JSON line) gains `range` when a range was given, `hashes` when a list was written, and `colour`.
A flag that takes a value and has none (it ends the line, or another flag follows it) is refused before anything starts.

**Without `--from` and `--to` the renderer draws what it drew in 5.2.6.** The chunk split is the same (1193 frames in
three chunks open on frames 0, 398 and 795), and so are the seeks and the captures. Only the encoder arguments differ,
and only by the delivery colour policy, which applies to every film built with these scripts (`delivery-colour.md`).
`RENDER_COLOUR=5.2.6` gives the 5.2.6 encoder command word for word, so a render made that way can be compared byte
for byte with a 5.2.6 baseline. That setting is for the comparison only: the film it writes fails the colour gate.

**Why the hashes are taken on the captures.** An encoder writes a frame differently when its neighbours or its place
in a chunk differ, so the same picture rendered as a range and as part of the whole film does not decode to the same
bytes. The screenshot the browser hands over is the same in both. Two renders are therefore compared capture by
capture, before any encoder touched the picture.

**Cold seek and step.** The first frame of a chunk is drawn by a cold seek, every other frame by a step from the one
before it. The determinism canary checks that both give the same picture; inside a seam window the two can differ on
a few glyph edges (`deterministic-render.md` measured up to 14 grey levels there). The list records which frames opened
a chunk, and the guard in section 3 treats those frames on their own.

## 2. A span: one range with its sound

```bash
python tools/span.py plan   --beat 5                 # what would be rendered; nothing is started
python tools/span.py render --beat 5                 # the clip, in out/spans/
python tools/span.py render --range 24.6,31.2 --handles 0.5 --audio narration
python tools/span.py render --shots 3-4 --patch      # the clip, and the previous take with it patched in
```

| the range | meaning |
|---|---|
| `--range A,B` | seconds on the film clock, snapped to the nearest frame |
| `--shots I-J` | 1-based shot numbers of `out/timeline.json`, from the first frame of shot I to the last of shot J |
| `--beat NN` | a beat of `STORYBOARD.md`: its narration phase on the measured clock, to the start of the next phase |

What `render` does, in order:

1. The plan step of the build runs for the whole film (`build_film.py` `plan()`: timeline, seams, captions and claims
   data), then the scene lint. A lint error refuses the render. `--no-plan` and `--no-lint` skip them. The plan step
   is the build's own, so it also probes the caption lane again when a phase that draws burned-in captions has no
   entry in `out/caption_luma.json` yet (`captions-and-overlays.md`).
2. The range becomes frames. `--handles` (default 1.0 s) adds picture on both sides, so the join is seen in context and
   the frames next to the range are rendered from the new scene.
3. `render_frames.js --from --to --hashes` renders those frames with the build's JPEG quality. One worker is used for
   every 150 frames, up to film.json `workers` (a rule of thumb: each worker loads the scene before its first frame);
   `--workers N` sets the count, 16 at most (or film.json `workers` when that is more), because every worker is a
   browser page and an encoder. A worker is dropped when a chunk would open on one of the two frames that touch the
   range.
4. The sound is the matching slice of the last mixed master, `out/master_<name>.wav`, cut on the sample the first frame
   starts on (1,600 samples a frame at 30 fps) and faded over 20 ms at each end that lies inside the film. Between the
   fades every sample is the master's.
5. Picture (copied, not encoded again) and sound are muxed to `out/spans/<name>_<a>-<b>_take<n>.mp4`.

| file in `out/spans/` | what it is |
|---|---|
| `<name>_<a>-<b>_take<n>.mp4` | the span: the range with its handles and its sound |
| `..._take<n>.json` | the record: range, rendered frames, chunks, sound source, colour policy, the renderer's receipt |
| `..._take<n>.frames.json` | the capture hashes of the span |
| `..._take<n>_sheet.jpg` | four frames: the one before the range, its first, its last, the one after it |

**Sound when the narration changed.** A master that is older than the narration track or another of its inputs no
longer fits the picture. `--audio auto` then uses the narration track alone, cut the same way, and the record says so;
a full mix belongs to the build. The age is judged by content when a record of the master's inputs lies beside it
(`out/master_<name>.json`: `{"inputs": {"vo_film.mp3": "<sha256>"}}`), by file time otherwise. Every v5.3 build
writes that record: the sha256 of the narration track, its two clock files, the bed, the beat grid and the effects
stem or sync file, as far as they exist. Where file time decides, a generator run that changed nothing still makes
the master read as older: the run leaves the narration track as it is when its bytes would be the same, but it
writes the two clock files again. `--audio master`, `narration` and `none` choose by hand.

**Review only.** A span carries no credit. Its container comment starts with `fde-review-only`, its title says "not
a delivery", and the record beside it says `"kind": "span"`. `python tools/span.py check FILE` exits 1 for a span or
a patch, also after the file was copied elsewhere under another name. For another tool, `span.review_only(path)`
returns the reason as a sentence, or `None` for any other file: a tool that must not take review material asks it
before it reads the film. Four tools do, and each refuses a span or a review patch: `qa_film.py` (`REFUSING: <file>
is a span: one range of the film rendered for review, with no credit. QA judges the film of one full render.`),
`tools/export.py` (`An export is made from the film of one full render.`), `tools/deliver.py` and
`tools/release_check.py` (exit 2). A project without `tools/span.py` is not checked. A copy that was encoded again
without its metadata, outside `out/spans/`, is not known.

**`--json`.** `plan`, `render`, `guard` and `patch` then print their result as one JSON document on standard output
and nothing else there; what the plan step and the lint print goes to standard error. A refusal is one plain line,
as without the flag. One case is reported inside the document: when `render --patch` kept the span and the guard
refused the patch, the document carries the span, `"patch": null` and `"refused"` with the reason, and the command
exits 1.

A narration change that moves the clock moves every frame after it. A span of the new range still shows the new
picture, but a patch is refused (the previous take no longer has the film's frame count): build the film.

## 3. The review patch

`render --patch`, or `patch SPAN` for a span that exists, writes `<span>_patch.mp4`: the previous picture up to the
range, the span's frames inside it, the previous picture after it, with the sound of the whole film. It is one encode
(preset veryfast, crf 14) on the delivery colour policy, marked `assembled`, and it is review material like the span.
The previous take is `out/seg_<name>.mp4`, the picture of the last full render, or `--previous FILE`.

With `--patch` the range is first widened to the cuts around it, so both joins sit on a cut. Nothing is joined before
these hold:

| check | passes when | refused with |
|---|---|---|
| colour | the previous take and the span probe as the policy (`COL.check`), and the take ledger and the span's receipt name the policy this build uses | which of the four does not |
| frame count | the previous take has the film's frame count | both counts |
| guard, `--guard exact` (default) | every frame the span rendered outside the range has the capture hash the previous take has | the first frame that differs, with its time |
| guard, `--guard measured` | the frames of both handles (the 60 nearest the range at most) read as the previous take's pictures | the frame, the block and the mean |

What does not depend on the render is checked before it: with `render --patch`, a previous take that is missing, off
the colour policy, of another length or (for the exact guard) without capture hashes refuses the command before a
frame is rendered. When the guard refuses after the render, the span is kept and the command exits 1.

**The take ledger.** `out/takes.jsonl` must record the colour policy of the render the previous take comes from. A
take that recorded none of its own is passed over, and the newest earlier take that has one counts. A film built
before v5.3 has no such record and is not on the policy: build it once, then patch. A span rendered before the
narration clock moved (the film has another frame count now) is refused as well: render it again.

**The exact guard** needs the previous take's capture hashes, `out/seg_<name>.frames.json`. Every full v5.3 build
writes that list (`build_film.py` passes `--hashes` to the renderer); a take rendered before v5.3, or by hand
without the flag, has none and can only be patched with the measured guard. A list whose `bytes` is not the size of the file beside it belongs to
another render and is not used. A frame that opened a render chunk in exactly one of the two renders was drawn by a
cold seek there and by a step in the other. If such a frame differs it is named and not counted, unless it is one of
the two frames that touch the range. Then the guard refuses and says which render opened the chunk: when it was the
span, another `--workers` count or other `--handles` move it; when it was the previous take, use the measured guard
or a range whose edge is another cut. A frame that opened a chunk in both renders is compared like any other.
Captures are the same only within one setup: when no frame outside the range agrees and the two lists name another
browser build, GL path or shutter setting, the refusal names the setup and not the scene. A refusal on a frame that
nothing in the edit touches means the scene does not draw that frame the same way twice (after a seek and after a
step, or in two renders); `gates/canary.py` is the tool that finds it. One such case is known and older than v5.3: a
caption lane that is lifted (to clear an overlay, or to lie on a blank part of a product screen) can be captured
with a difference of up to three levels on a few dozen pixels of one frame, directly after a word changes state, from
one render to the next. In repeat builds of a film with such a lane the encoded film had the same bytes each time,
while the capture lists of two of the builds differed on two frames of 1631.

**The measured guard** is for a previous take that has no list. ffmpeg takes the difference of the two decoded
pictures and averages it over 16-pixel blocks. Limits: no block above 12 levels, the frame mean not above 8.

| 1080p, crf 17, preset medium | largest block | frame mean |
|---|---|---|
| one synthetic picture encoded twice, as the whole clip and as a range of its own (test patterns, flat panels, fine detail, grain over a gradient; 30 to 60 frames each) | 1 to 8 | 1.0 to 3.1; 5.4 on heavy grain |
| a range of a real render decoded and encoded again, against the render (three films: product screens, camera footage at night with 3D plates, camera footage with product screens; seven ranges of 30 frames each) | 3 to 6 | 1.0 to 1.8 |
| a word-sized box, 60 x 14 px, 40 levels brighter | 15 to 28 | unchanged |
| a label of 120 x 20 px replaced | 34 to 157 | up by 0.1 at most |
| a veil of 2 percent over a quarter of the frame | 3 to 8 | up by 0.1 to 1.0 |

The frame limit is 8 and not lower because synthetic grain alone read 5.4: two encodes do not keep the same grain.
The last row is the limit of this mode: a faint change spread over a large area is not seen. The record says
`"mode": "measured"`, never "exact". The second row is a stand-in for two renders of one scene (the second encode
starts from decoded frames, not from fresh captures); section 6 names the check that is still to do.

Neither guard looks inside the range. An effect that carries state from frame to frame (the lint refuses those)
would make a span differ from a full render in ways the handles may not show. That is one more reason why the patch
is never the film: after the review the film is rendered whole, and the identity gate compares it with the take
before it.

## 4. Review sheets

```bash
python tools/review_sheets.py                        # the film named in film.json
python tools/review_sheets.py out/Acme_Monday_Film_DRAFT_v1.mp4 --shots 3-5 --out out/review_3-5
python tools/review_sheets.py out/spans/film_24.60-31.20_take1.mp4      # a span: its range only
```

The sheets are what the first-viewer pass reads: one sentence per key frame, a pass with the narration hidden and
a phone-size pass (`whole-cut-review.md`).

| sheet | file | what is on it |
|---|---|---|
| beats | `out/review/sheets/beats_NN.jpg` | every shot and every recreated segment 0.3 s after it starts and, when it is longer than 1.5 s, at its midpoint; 480 px tiles, 24 a sheet, each with its id, `start` or `mid`, and its time |
| cuts | `out/review/sheets/cuts_NN.jpg` | one row for every cut and seam: five frames at -0.2, -0.1, 0, +0.1 and +0.2 s, where 0 is the first frame after the cut; the row names the cut's time and frame, the seam id and its technique, and the segment it cuts into; twelve cuts a sheet |
| phone | `out/review/sheets/phone_NN.jpg` | the beat frames scaled with an area filter to 360 px wide, one column, twelve a sheet |
| index | `out/review/review.json` | every beat, cut and frame with its time, its frame number and its box on its sheet |

- **Segments.** The film between two neighbouring cuts or shot edges is a segment: a shot where a footage shot covers
  it (its id is the clip name, a repeated clip is numbered), a recreated segment otherwise (the id of the hold
  declared for it, else `open`, `close` or `cardN`). Two recreated segments with no cut between them are told apart
  by the holds the scene declares (`FILM.holds`: id, t0, t1); a hold edge within 0.1 s of a cut counts as that cut,
  and a hold never divides a footage shot.
- **Shot edges.** A shot edge that the timeline lists neither as a cut nor as a seam row is a join in the picture all
  the same: footage that gives way to a card, a hand-off with no ledger row, or a timeline whose `cuts` name only
  some of its joins. It gets a strip too; the row says `(shot edge)` and the index `"by": "shot edge"`. An edge
  within 0.1 s of a listed cut is that cut.
- **Sync points.** A sync point of `out/timeline.json` that carries `"beat": true`, or whose kind is `beat`, gets a
  frame on the beat sheet. The exporter writes `kind`, `act` and `beat` on a sync point only when the scene set
  them, so a scene that sets none shows shots and recreated segments only. `--sync all` adds every sync point,
  `--sync none` leaves them out.
- **The poster.** When `tools/poster.py` has a poster on record for the film and the film was not built again
  since, the poster's frame is the first row of the phone sheet, labelled POSTER with its time (`cut-downs.md`).
- **The first frame after a cut.** The timeline writes a cut to the millisecond and the scene cuts on the exact time.
  For a cut that lies within half a millisecond of a frame time, the timeline cannot say whether the picture changes
  on that frame or on the next: a cut on frame 20 (0.6667 s) is written 0.667 s and would be read as frame 21. For a
  hard cut the tool then looks at the picture and takes the frame it changes on; the index marks such a cut
  `"settled": "picture"`. A plain cut listed in the seam ledger (technique `cut`) is made by the shot's own start
  and is settled the same way. A seam row that moves or blends a layer (a dissolve, a zoom-through) keeps the frame
  of the seam ledger, which the scene reads with the same three decimals.
- **Claims on a phone.** When `out/qa/claim_legible.json` exists, every claim whose verdict is `small` is marked on the
  phone sheet: the frame at the time the gate read it is added when no beat frame is there already, and an accent
  bar under it names the claim and its type size at 360 px. The other verdicts are not marked. Without the file
  nothing is marked.
- **A span or a patch.** The sheets of a file from `out/spans/` go to a folder beside it (`<file>_sheets/`), and for a
  span they cover its range only. The film's own sheets in `out/review/` stay.
- **Labels** are drawn with a small dot face that is part of the tool, so a sheet reads the same on every machine and
  needs no font file. The face has the printable ASCII characters; any other character of an id is drawn as `?`, and
  the index keeps the id as it is. The same film and the same timeline give the same bytes on every run.

Measured on a 40 s 1080p test pattern with 11 cuts: 24 beat frames, 55 cut frames and 24 phone frames were read and
written in 13 to 15 s on a busy laptop (the same laptop took 30 s to encode those 40 s once with the renderer's
preset and crf). The beat sheet was 299 kB, the cut sheet 538 kB, the two phone sheets 122 kB each. A finished
four-minute 1080p render with 38 cuts (78 beat frames, 190 cut frames, 78 phone frames) took 46 to 51 s.

Frames are read six at a time with two decoder threads each. That keeps the ffmpeg process at 255 to 265 MB on both
films. Twelve at a time with the decoder's own thread count wrote the same bytes, took longer (18 s and 71 s) and
peaked at 1.3 GB. Assembling a review patch of the test film took 21 s and 410 MB: a little less than one encode of
the film.

## 5. Worked example

A fictional ten-second Acme film: 300 frames, three shots between an opening and a closing card, cuts at 2, 4, 6 and
8 s. A label inside the second shot is reworded, which changes frames 130 to 169. The lines are what the tools print;
the render itself was done by a stand-in for the browser, so no render time is shown.

```
$ python tools/span.py render --range 4.2,5.8 --patch
plan    done for the whole film (build_film.py plan)
range   frames 120 to 179 of 300 (4.000 to 6.000 s), from range 4.2 to 5.8 s; widened to the cuts around it
render  frames 90 to 209 (3.000 to 7.000 s): 1 s handles, 120 frames, 1 worker
chunks  a cold seek at 3.000 s (frame 90)
span    out/spans/film_4.00-6.00_take1.mp4  120 frames
        sound: out/master_film.wav
        sheet: out/spans/film_4.00-6.00_take1_sheet.jpg
        review only: a span carries no credit and is never a delivery (python tools/span.py check FILE tells one from a film).
guard   capture for capture, identical: 30 frames before and 30 frames after the range are the frames of out/seg_film.mp4
patch   out/spans/film_4.00-6.00_take1_patch.mp4  300 frames: previous 0 to 119, span 120 to 179, previous 180 to 299
        sound: out/master_film.wav
        review only: an assembled patch. The film that ships is one full render (python build_film.py); the identity gate then compares it with the previous one.
```

The same command after an edit that starts ten frames before the range keeps the span and refuses the patch:

```
span: REFUSED  no patch was assembled: frame 110 (3.667 s), before the range, is not the frame the previous take has:
the change reaches outside the range. Widen the range to cover it, or build the film. If nothing was edited there,
the scene does not draw that frame the same way twice (after a seek and after a step, or in two renders):
python gates/canary.py finds it
```

With no hash list beside the previous take the exact guard says so and names the two ways on; the measured one reads
the pictures:

```
$ python tools/span.py guard out/spans/film_4.00-6.00_take1.mp4 --guard measured
guard   measured as pictures, within encode noise: 30 frames before (block 1, mean 0.8) and 30 frames after (block 2, mean 0.8) the range are the frames of out/seg_film.mp4
        note: measured on decoded pictures, not capture for capture: a faint change spread over a large area would not be seen

$ python tools/span.py check out/spans/film_4.00-6.00_take1.mp4 out/spans/film_4.00-6.00_take1_patch.mp4 out/seg_film.mp4
  REVIEW  out/spans/film_4.00-6.00_take1.mp4  a span: one range of the film rendered for review, with no credit
  REVIEW  out/spans/film_4.00-6.00_take1_patch.mp4  a review patch assembled from a span and the previous take, not one full render
  ok      out/seg_film.mp4

$ python tools/review_sheets.py out/spans/film_4.00-6.00_take1_patch.mp4
beat sheet   out/spans/film_4.00-6.00_take1_patch_sheets/sheets/beats_01.jpg  (10 frames)
cut strips   out/spans/film_4.00-6.00_take1_patch_sheets/sheets/cuts_01.jpg  (4 cuts, 5 frames each)
phone sheet  out/spans/film_4.00-6.00_take1_patch_sheets/sheets/phone_01.jpg  (10 frames at 360 px)
index        out/spans/film_4.00-6.00_take1_patch_sheets/review.json
```

## 6. What is proved here and what is left to a render

Proved by the selftests, without a browser:

- The renderer's plan with no range is the 5.2.6 plan, and with `RENDER_COLOUR=5.2.6` its encoder command is the 5.2.6
  command. `span.py` plans the same chunks as the renderer at 24, 25, 30 and 60 fps. Checked once outside the
  selftest: the 5.2.6 renderer and this one with `RENDER_COLOUR=5.2.6`, given the same 40 stand-in frames in three
  chunks, wrote the same file byte for byte.
- The renderer's own loop, run on a copy beside a stand-in for the browser package whose pages hand back numbered
  frames: with no range, 30 frames in three chunks, frame i captured at i / 30 s, the film on the colour policy; with
  `--from 0.4 --to 0.8`, frames 12 to 23, each chunk opened by a seek at its film time, and every capture equal to
  the capture of the whole render; with `RENDER_COLOUR=5.2.6`, the tags 5.2.6 wrote.
- The sound slice is sample-exact. The guards pass and refuse as section 3 says. A patch has every frame on its own
  number. The centre frame of every cut strip is the first frame after its cut.

Left to a render of a real scene, because a stand-in draws nothing: that the browser gives the same capture for a
frame of a range as for that frame of the whole film.

```bash
python build_film.py                                                   # the film, with out/seg_film.frames.json
node render_frames.js scenes/film.html out/spans/check.mp4 39.767 30 96 1 --from 10 --to 12.0333 --hashes out/spans/check.frames.json
python tools/span.py hashes out/seg_film.frames.json out/spans/check.frames.json
```

(39.767 stands for the film's own length in seconds; `python tools/span.py plan --range 10,12` prints the exact
number in its `command` line.)

The last command must print `61 frames in both (300 to 360): 61 identical capture for capture`. A frame it names as a
cold seek against a stepped frame is a seek-parity finding for the canary, not a fault of the range.

Two more things were not measured here. The time a span saves: no real scene was rendered. The measured guard on
two renders of one real scene: render a span of an unchanged film and run
`python tools/span.py guard SPAN --guard measured`; the line it prints should show a block of 8 or less and a mean
of 5.4 or less, the highest values read so far. Higher values on honest footage mean the limits (12 and 8) need
raising for that kind of picture.

Run one render at a time: a span starts the same browser as a build and needs the same memory. The renderer keeps
its part files and its concat list in the folder of its output, so two renders must never write to one folder at the
same moment; `span.py` gives every span a working folder of its own (`<span>.work/`, removed when it ends).

Not in v5.3: QA on a range (QA judges the film of one full render), in and out marks in the studio, a fresh mix
for a span (the narration track alone is used when the master is stale), a text read of the phone sheet (it marks
the claims the `claim legible` row reports as small, `product-camera.md`), and the review sheets inside the review
pack. `tools/clean.py` lists `out/spans/` as review clips that a render brings back (`disk-and-cleanup.md`).

Selftest: `python tools/span.py --selftest` (12 s on an idle laptop, up to 35 s on a busy one: the frame arithmetic,
the exact guard on made-up lists, the renderer's plan read back in twelve forms, the renderer's loop on a stand-in
browser, then a small project rendered by a stand-in renderer: span, sound, record, guard exact and measured, patch,
`--json`, the colour and sound rules, the refusals) and `python tools/review_sheets.py --selftest` (9 s, up to 30 s
on a busy laptop: the plan of beats and cuts, frames read by number, the three sheets read back, a cut on a frame
time, claims marked, a span, the same bytes on a second run).
