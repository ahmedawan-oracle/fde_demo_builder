# Product camera - the whole recorded screen, markers on its own text, the page's own scroll (v5.3)

On a locked film a recorded product screen is shown whole, at the size it was recorded, and it does not move. The
eye is led by a marker drawn over the words the narration says, and by the page scrolling to the next place.
`film.json` declares the policy, `lib/camera.js` lints the edit against it before the render, and two gate modules
read the result after it. Code: `lib/footage.js`, `lib/camera.js`, `gates/camera_policy_gate.py`,
`gates/highlight_gate.py`. Every example below is fictional (Acme Console).

Next to this page: how one screen gives way to the next, and the soft edge of a scrolled page, are in
`joins-and-page-fades.md`; the rows that read shot ends, brightness and silence are in `shot-hygiene.md`; a quiet
label on a blank part of the screen is in `capability-labels.md`; how much motion the audience accepts is in
`motion-register.md`; camera footage and a still that needs life are in `broll-ingest-and-grade.md` and
`living-still.md`.

## The policy

`film.json`: `"product_camera": "locked"` or `"establish-push"`.

| Value | A footage shot | Checked by |
|---|---|---|
| `locked` (what a new film gets) | the whole recorded screen at scale 1: no `establish`, no `moves` (however slow), no `drift`, no `idle`, no framed start (`s0` / `c0`), no `staged` window, no `enter` accent, and no clip that is itself a part of the screen | `CAM.lint` before the render (FAIL refuses the build); `camera locked` after it |
| `establish-push` | may open on the whole screen and push in, inside the zoom-pump rules below | `CAM.lint`; `camera runs` |
| key absent | a film made before 5.3: nothing here applies. The lint result, both camera files and every lane write are what 5.2.6 produced, and the four gate rows pass with `not configured - skipped` | the selftests compare hashes taken from 5.2.6 |

The lint names each finding by shot: `locked start`, `locked establish`, `locked move`, `locked drift`, `locked idle`,
`locked staging`, `locked entry`, `locked crop`.

- `locked move` also catches a move too slow to earn a verb. A push to x1.018 over 4 s is under the 2 % that the
  camera report calls a push, and it still leaves scale 1 by more than the 0.003 tolerance.
- `locked crop`: a still or seq cut to a crop narrower than the 1920 px recording, or a page drawn without its
  chrome, shows a part of the screen larger than it was recorded, with the camera at scale 1. A 1280 px crop is drawn
  x1.5. Extract the whole frame (`"crop": [0, 0, 1920, 1080]`, `"chrome": {}` on a page). Camera footage is not a
  product screen: a clip that `clips.json` marks `"broll": true` may be cropped. The other locked rules apply to every
  shot on the footage lane, camera footage included: it gets no push and no drift. A still that needs life is a
  living still (`living-still.md`), not a camera move.

When recorded text is too small to read at scale 1, record it larger: a product laid out at 1600 x 900 CSS px and
captured at 1920 x 1080 shows type 20 % larger with no camera move.

### An allowed push on a locked film

```js
{ t0: P.log, t1: P.next, clip: 'runlog', allow_push: 'the owner asked to see the run log closer',
  moves: [ { t0: P.log + 1.0, dur: 1.2, s: 1.6, c: [900, 300], ease: 'io' } ] }   // the whole screen for 1 s, one push, then it stays
```

`allow_push` is a sentence that says why: at least 8 characters, with a letter in it. The shot is exempt from the
locked rules for its clip crop, its start, its establish and its moves; it is listed by the lint (level NOTE), by
`camera locked` and, with its reason, in the row `allowed camera pushes` of DELIVERY.md (`tools/deliver.py`); a film
may carry two. It still follows the zoom-pump rules, and staging, drift, idle and entry accents stay FAILs on it.

### The zoom-pump rules (`establish-push`, and every allowed push)

| Rule (lint name) | A shot fails when |
|---|---|
| `one move` | it runs more than one move besides its establish |
| `scale reversal` | it zooms in and back out (or out and back in); a pan is not a reversal |
| `short shot move` | it is under 3.0 s and the camera moves at all. This is not the `short shot` of the row `shot edges`, which is a picture on screen for under 0.6 s (`shot-hygiene.md`) |
| `run establish` | it establishes although an earlier shot of the same run already did |

The establish is the leg `establish: {hold, dur}` wrote, or a first push-in written by hand in `moves` on a shot that
opens on the whole screen. Both count the same way: the whole screen, a push by hand and one more move pass `one
move`.

A run is consecutive shots on one surface: shots that carry the same `run: '<surface id>'`, or with no id the same
clip, each starting within 0.5 s of the end of the one before. The first shot of a run may establish; the others open
framed (`s0` / `c0`) and may make their one move. A card between two shots of a surface ends the run. `run establish`
fails a later shot that carries `establish`, and one that goes back to the whole screen and pushes in again by hand
after an earlier shot of the run was framed. A run that has only held the whole screen may still push in.

### Per-shot keys

| Key | Meaning |
|---|---|
| `allow_push: '<reason>'` | an owner-requested push on a locked film (above) |
| `run: '<surface id>'` | names the surface when a run spans several clips, or splits one clip into two surfaces |
| `time_lapse: true` | the shot shows a wait faster than it ran. The lint warns when a seq plays above x2.0 without it, and when it sits on a still or a page |
| `fade: {top, bottom, bg}` | a page shot softens the top or bottom edge of its scroll band over that many stage px. `FOOT.withScroll` sets 32 px on each edge the page continues beyond, and `edges clean` measures it (`joins-and-page-fades.md`) |

## Highlights

`window.HL[clip] = [{id, kind, r | rs, cue: [phase, word, n], dt, until, udt, draw, tone}]`. Rects are doc px on a
page and source px on a still or seq. The elements live inside the lane, so they move with the page scroll. On a seq
the rect stays where it is while the frames play: mark text that holds still for the time the marker is up.

| Kind | Draws | Timing |
|---|---|---|
| `mark` | a marker over the product's own text: multiply blend, alpha 0.62 (the lane caps it at 0.65) | drawn left to right from the cue over 0.4-1.2 s (stage width / 1000 px per second); fades over its last 0.25 s |
| `line` | an underline 3 px under the rect, for text on a dark surface where a multiply marker does not show | as `mark` |
| `box`, `row`, `tag` | an outline, a row band, a small label | fade in over 0.32 s on the cue, fade out over 0.3 s from `until`. On a film with a camera policy `until: [phase, word, n]` ends it on the occurrence `n`; without the key the first occurrence counts, as on 5.2.6. A `mark` or a `line` honours `n` on every film |

- `rs: [[x, y, w, h], ...]` gives a mark one rect per text line; the lines are drawn in order, the second starting
  when the first is complete.
- A `mark` or `line` belongs to the shot its cue is spoken in. It ends at `until` (+ `udt`) or with that shot, and is
  never carried into the next shot of the same clip. A lead (`dt: -0.15`, the marker starts 0.15 s before its word) does
  not move it into the shot before: the word decides the shot, and the marker starts with that shot at the earliest.
- An entry the lane cannot draw fails the lint as `highlight invalid`: no `cue`, no rect (or a rect with no width or
  height), or an `id` used twice on one clip (the lane finds an element by its id). A highlight whose cue is spoken
  while no shot shows its clip is drawn nowhere; the lint warns (`highlight off shot`) and `highlight fit` lists it.
- No highlight shows inside a guard window. The scene hands the lane its seam windows
  (`lane.setGuards(SEAM.windows().map(w => [w.t0, w.t1]))`, or `FOOT.create({guards})`); the camera lint reads the same
  windows from `out/timeline.json`. Handed none, a `mark` or `line` still reads the seam ledger itself
  (`SEAM.windows()`), while `box`, `row` and `tag` are drawn as 5.2.6 drew them. A mark is cut back 0.03 s clear of a
  window, and one left with under 0.2 s is not shown at all: the lint fails it as `highlight dropped`.
- A highlight whose `until` word is spoken before it starts ends before it starts. The lint fails it as
  `highlight reversed`, names both moments, and says so when the word is not spoken in its phase at all (the start of
  the phase is then taken; the usual cause is a mistyped word). A reversed `mark` or `line` draws nothing. A reversed
  `box`, `row` or `tag` draws nothing when its `until` word comes 0.3 s or more before its start, and otherwise a
  flash of under a quarter of its opacity. A highlight that ends on its own cue word is not reversed. Under a
  policy the camera trace writes no fade window for a highlight that never shows, so the freeze check does not
  count it as life.
- At most two highlights at once (`highlights stacked`; a `tag` is not counted, a reversed highlight is not counted,
  and one that ends as the next starts is not stacked).
- The look of `mark` and `line` is three CSS rules. The lane inserts them first in `<head>` when a film uses those
  kinds, so a rule in the scene template wins; the colours are `--hl-mark` and `--hl-line`. `tone: 'accent'` only adds
  the class `tone-accent`; the scene gives it its colour (`.hl.mark.tone-accent{background:#F6B8AE}`).

```css
.hl.mark,.hl.line{position:absolute;pointer-events:none}
.hl.mark{background:var(--hl-mark,#FFCD46);mix-blend-mode:multiply;border-radius:3px;
  clip-path:inset(-2px calc((1 - var(--p,0)) * 100%) -2px -2px round 3px)}
.hl.line::after{content:"";position:absolute;left:0;bottom:-3px;height:3px;border-radius:2px;
  background:var(--hl-line,#F2D894);width:calc(var(--p,0) * 100%)}
```

The rect of some words is read off the clip's own picture, in the coordinates `HL` uses and sized the way the gate
expects (a marker 1.19 type sizes tall, from 0.16 above the capital height to 0.30 below the baseline):

```
python gates/highlight_gate.py --find nb "late orders: 412"
{"found": true, "clip": "nb", "kind": "mark", "space": "doc px", "r": [28, 665, 243, 37], "line": "late orders: 412", "type_px": 31.5, ...}
python gates/highlight_gate.py --find answer "3" --box --n 2
```

`--n 2` takes the second place the words are read at: on the sample's answer screen the first `3` the engine reads
is in the contents list, the second is the figure of the answer. `--box` gives the rect of an outline: the words
with a margin of 6 px or 0.4 type sizes, whichever is larger. Where a word or a line stands closer than that, the
margin ends half-way to it, so the rect is one that `highlight fit` passes. When the text stands too close for any
outline the output carries `"warn"`: use a marker there.

## Scroll from anchors

`FOOT.withScroll(shot, stops, opts)` writes a page shot's `scroll` steps. A stop says where the page must be parked
and by when: `{hl: '<highlight id>'}` (the highlight's first rect lifted to 30 % of the band height, by its own cue),
`{y: <doc px>, cue: [phase, word]}`, or `{..., at: <seconds>}`.

| Option | Default | Meaning |
|---|---|---|
| `pxs` | 800 | doc px per second, the mean over a step (the ease starts faster and settles) |
| `dwell` | 1.0 s | the page is parked this long before the next step starts, the opening position included |
| `lead` | 0.3 s | the page lands this long before its cue |
| `endBy` | 0.5 s | the last step ends this long before the shot does |
| `minDur` | 0.6 s | the shortest step |

A step lasts `max(minDur, distance / pxs)` and ends `lead` before its cue. A stop that cannot keep the cap and the
dwell keeps its arrival time and is listed as an issue; `CAM.lint` fails on it (`scroll plan`). The fix is in the
narration or the anchors: move the cue, split the line so the page has time to land, or bring the anchors closer.
With the defaults the first stop needs 1.0 s of dwell, the step itself and 0.3 s of lead between the start of the shot
and its word: 2.25 s for a 760 px step. Hand-written steps are linted too: `scroll across cut` (FAIL, a step still
running when the shot ends) and `scroll fast` (WARN, above the cap).

An option counts only when it is a number, so `dwell: undefined` handed on from a caller leaves the default in force.
The plan reads the page from `window.CLIPS`: its band inside the chrome, or the 720 px a bare page fills. A tool that
loads `shots.js` through node without `broll/clips.js` (`export_timeline.js`, `tools/timeline.py`) gets the same plan,
because the lib then reads the project's `broll/clips.js` itself.

## The lint and the gates

`node scenes/lib/camera.js --curves ...` reads the policy from `--policy` or `film.json`, and with a policy writes it
into `out/camera_curves.json` (per shot: `staged`, `allow_push`, `run`, `time_lapse`, `scrollStops`, `shown`: how many
times its recorded size the clip is drawn at scale 1, `broll`, and `fade`: the page fade `{top, bottom, bg}` or
`null`) and `out/camera_report.json` (`policy`, and `highlights`: clip rects, windows, stage rects; a reversed
highlight is listed with `reversed: true`, its two moments and no stage rect). With a policy, `windows.hl` of a
shot holds the two fades of a `box`, `row` or `tag` only when that highlight is on screen in the shot, so the motion
diagnosis does not take the fades of one that never shows for scheduled motion and `no long freeze` does not count
them as life. With no policy both fades are written in every shot of the clip, as on 5.2.6. The command reads the
seam windows from
`out/timeline.json` and the `"broll"` flags from `clips.json`. Before it loads `shots.js` it sets
`FILM_CFG.product_camera`, which `CAM.policy()` returns. In the browser the scene gets the same value from
`scenes/film_cfg_data.js` (`window.FILM_CFG`), which `export_timeline.js` writes from `film.json`; the build prints
one WARN when a film with a policy has a scene that does not load that file.

| Gate row | Reads | Verdict |
|---|---|---|
| `camera locked` | the camera samples of every footage shot | FAIL when the scale leaves 1 +/- 0.003 or the picture is shifted 0.5 px or more, on a clip that is a part of the screen (`shown` above 1.003, camera footage excepted), on a staged shot, on an entry accent, on a third allowed push. Allowed pushes are listed. A ledger seam that scales or moves the footage layer through a cut fails the row: a vector seam (cut-the-curve, zoom-through, inverse zoom-through, combined, rack-focus, waterfall) with the footage layer on either side, or a shader that displaces the picture (`crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve`, or a scene's own shader named for a whip or a zoom) with its window over a footage shot. A plain cut between two product surfaces (two product shots that meet, share neither a `run` id nor a clip, and have no dissolve row on their join) is a `warn:`; camera footage and `seam: true` hand-offs are left alone (`joins-and-page-fades.md`). Passes with a note on an establish-push film |
| `camera runs` | the lint of the same node run | FAIL on a zoom-pump rule or a scroll still running at a cut |
| `highlight fit` | the report's highlights and the clip's own picture | FAIL when a `mark` has under 70 % of its width on one text line, covers under 0.8 of the height of the glyphs under it, or is taller than 1.4 line boxes; when a `box` edge runs through the glyphs of a line; on `highlights stacked`, `highlight dropped`, `highlight invalid` or `highlight reversed`. A marker on a dark surface, and a highlight that is drawn in no shot, are a `warn:` |
| `claim legible` | `claims.json`, the narration's word times, the delivered film | `warn:` when a spoken figure is under 28 px at 1080p (2.6 % of the short side); FAIL only with `"claim_legible": {"fail": true}` |

Both camera rows rebuild the two camera files when they are older than anything the camera CLI reads, and fail with
the error itself when the edit no longer loads (`SyntaxError: ... (shots.js:16)`); they never judge a broken edit on
the samples of the last good run.

### What a locked film may carry, and what no row sees

The policy covers the footage lane: the shots of `shots.js`. There a product screen is whole, at scale 1 and unmoved,
and `camera locked` reads the camera samples of those shots and the seam ledger beside them.

- **Authored cards are allowed.** A comparison (`COMPARE.split`, `COMPARE.wipe`), a picture-in-picture drawn as a
  block (`COMPARE.pip`) and the blocks that draw product stills at another size (`BL.screenRail`, `BL.beforeAfter`)
  are cards the scene authors, not shots on the lane. A locked film may carry them. `camera locked` does not read
  them. `claim legible` still judges their text: it reads the delivered frame, so a figure on such a card is
  measured like any other text on the frames that row takes (the frames it reads while a footage shot is on the
  clock).
- **Helpers that scale or move the live footage layer are not for a locked film**: `BL.servo`, `BL.focusZoom`,
  `BL.spring`, `BL.follow`, the offset and the push that `BL.hardCut` returns for the incoming shot, and an
  `OVL.pip` rect applied to the recorded screen. They write a transform that the camera samples do not carry, so
  no row sees them. Keeping them off a locked film is the author's job.
- A seam is read from the ledger only when it names the footage layer by its template ids (`#camera`, `#clipWrap`
  and the lane's other elements). A scene that wraps the lane in an element of another name is not seen.
- **A burned-in caption lies on a blank part of a product screen, or it is left out.** Where the caption lane would
  cover the product's own text, place the scroll stops so that blank page lies under the lane, or set the phase to
  `drop` in `scenes/captions.json` (`captions-and-overlays.md`). A phase whose words the screen itself spells out (a
  typed question, an answer the voice reads off the screen) is `drop` too. No row reads this in v5.3. Keep one line
  on the rail: a caption file with no cue fails the row `captions`. A dropped phase is in no caption file the build
  writes; `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --all` writes every line, and
  that file gets another name than the film's own `.srt` (`tools/captions_ass.py` takes the same flag). The sample
  film burns one line in, the narrator's second sentence over its opening card, and drops the six other phases.

### What else the key switches on

Either value of `product_camera` marks a film as made on v5.3. Besides the camera rules:

| What | With the key |
|---|---|
| a `box`, `row` or `tag` ends on the occurrence its `until` names | in the lane, the camera trace and the report (above) |
| a seam cut or a reveal cue keyed to an occurrence its phase does not reach | stops the export: `seam cue wt(ask, the, 3) does not resolve: the phase says the word 2 times`. Without the key the cue lands on the phase start, as on 5.2.6 |
| the build's cue check (`node check_cues.js`) | runs in the preflight and reads `until:` words too |
| the KPI ring and the line chart of `lib/blocks.js`, and `CHART.line` of `lib/charts.js` | paint nothing before their draw (the dash is padded); without the key they draw as on 5.2.6 |
| `edges clean`, `shot edges`, `luma steps`, `wordless hold` | run without their `qa.json` blocks (`shot-hygiene.md`) |
| `name scan` | runs without its `qa.json` block (`generic-cut.md`) |
| the leak gate | tries the fast text engine first when `qa.json` names no backend |

Adding the key to a film made before v5.3 switches all of these on together.

Text is read with the leak gate's engine. Without one, `highlight fit` and `claim legible` pass with `warn:`. A line
the engine misses does not fail a mark: the mark is then judged on the pixels alone, with a warning.

One text line is what the eye reads as one. An engine reports the cells of a table row, and sometimes the two halves
of a long line, as separate lines. A marker that runs over them from end to end is on one text line: the space between
two boxes counts when both lie wholly under the marker, or when it is at most 3 line heights wide. Measured on a drawn
table (four cells across 980 px, 15 px type) with both engines: counted against one box the row marker has 7 to 8 % of
its width on text, counted against the row 99 to 100 %, and it passes; a marker that only straddles the gap between
two columns has 7 to 10 %, and fails. A rule between two cells of a grid row is not a glyph: a column that is ink
from the top to the bottom of the rows read (the line's box and 0.45 of its height above and below) is left out, so
a marker over several cells is judged on the type alone. A rule that stops within that distance of the text (the
first or the last row of a grid, a tab bar no taller than its rules) can still be read as ink: mark such a row one
cell at a time.

### How sizes are measured

An engine says where a line is; the pixels say how large it is. The gate finds the rows of ink around the line and
divides that height by the share of the type size those letters occupy: 0.73 for capitals, digits and ascenders, 0.52
for x-height letters, plus 0.21 for descenders or 0.14 for a comma. The line box is 1.2 type sizes. Measured on drawn
lines of 12 to 40 px in two sans faces: one engine boxes a 16 px line at 16-17 px and the other at 19-20 px (on 12 to
16 px type its boxes ran from 1.0 to 1.75 type sizes); the ink reads 15-16 px with both, and the type size comes out
within 2 px. So a marker passes or fails the same way on either engine.

### Claim legibility

For each `claims.json` claim the gate takes the delivered frame 0.4 s after the claim's figure is spoken and at the
middle of that narration phase, on footage shots only. What it looks for: `"shown"` on the claim (the text as the
screen writes it), else every number in the phrase (digits, or number words: "forty-one" is 41), else the phrase.
A figure spoken rounded needs `"shown"`: "nearly forty-one thousand parcels" is on screen as `40,862`. `"shown"`
is text in quotes: a number typed without them is read as its digits (3 and 3.0 as `3`, 2.50 as `2.5`), so a
figure whose writing matters is quoted. A figure can be written in several places on a frame. The readings that
count are the one a highlight points at and those with
another word of the claim in their line or in the line next to them ("regions over target: 3" for "Three regions are
over target", or a tile with the 3 over its caption; not the 3 of a heading). The largest of them is the size the
claim can be read at, so a figure restated in a label counts. With neither, the largest reading on the frame counts.
The row reports the claim, its size at 1080p and on a 360 px wide phone view (x 0.1875), and writes
`out/qa/claim_legible.json`; without an engine the file says `not read` for each claim. The remedies it prints respect
the policy: restate the figure in a quiet label on a blank area; mark its row and hold; on a locked film a push needs
`allow_push`, on an establish-push film a lift callout or one push.

Two limits, measured with both engines on a drawn 1920 x 1080 screen: a single digit set large and alone (a 72 px "3"
in a tile) is not read by either, so a claim whose figure is only there is reported as `not found on screen` and the
row does not warn about it; and a claim is looked for by its figure, not by its sentence, so "Three regions are over
target" written out in a paragraph is not a reading of that claim.

### A held screen is not a freeze

On a locked film a narrated product screen stands still on purpose. `camera_policy_gate.freeze_policy()` gives the
freeze check its numbers. Inside a product shot the limit is 6.5 s instead of 5.0 (a `max_hold` in `qa.json` still
wins), and a highlight drawing or leaving, a scroll step or a narration line starting restarts the run. A highlight
or a scroll step counts only while its own shot is on screen. Outside
product shots (a title card, a closing card, camera footage) the limit and the run are what 5.2.6 had, on a locked
film too. There only a changed picture ends a still stretch, and text that is typed or streamed onto a card changes
too little to count: on the sample's opening card it reads under 0.2 of a grey level a half second, against the
0.25 the row asks for. A card with typing needs a change the row can see (a line, a panel or a marker arriving) at
least every five seconds, or a shorter beat. `frozen_times()` is that run; with no product windows it is the 5.2.6
loop. The row `no long freeze` then
reads `never > 5 s (6.5 s inside a product shot of a locked film)`. It needs `out/camera_curves.json`; a locked film
with no product shot in that file is judged with the one limit.

Two other checks know a held screen on a locked film. `hold still` lists a footage hold row in which nothing moved
as `note: <id>: a held product screen` with no WARN; the WARN `a slide, not a shot` stays for recreated segments and
for every film without the key. `python gates/snapshot.py --pairs` marks a footage shot whose two stills are the
same picture `held`, not `static`, and prints HELD.

When a stretch still stands too long, the remedy is real action: run the page's scroll, step the highlight, cut to
real footage, or shorten the beat and its words. A camera move is not the remedy.

## Worked example (fictional Acme film)

```json
{ "name": "film", "product_camera": "locked" }
```

```json
{ "seams": [ { "id": "notebook->question", "cut": "P.ask", "type": "dissolve", "technique": "dissolve", "dur": 0.5 } ] }
```

```js
// scenes/shots.js of the sample film: the notebook page whole, markers on its own text, the page's own scroll
const HL = { nb: [ { id: 'flt',  kind: 'mark', r: [28, 665, 243, 37], cue: ['nb', 'filters'], dt: -0.15, until: ['nb', 'counts'] },
                   { id: 'late', kind: 'mark', r: [28, 1113, 601, 37], cue: ['nb', 'three'] } ],
             answer: [ { id: 'fig', kind: 'box', r: [534, 435, 41, 54], cue: ['answer', 'Three'], until: ['answer', 'Central'] },
                       { id: 'ans', kind: 'mark', rs: [[592, 445, 623, 37], [546, 493, 457, 38]], cue: ['answer', 'regions'] } ] };
root.SHOTS = [
  FOOT.withScroll({ t0: P.nb, t1: P.ask, clip: 'nb', run: 'notebook', y0: 0 },
    [ { hl: 'flt', y: 425 }, { y: 850, cue: ['nb', 'region'] } ], { HL: HL }),
  { t0: P.ask, t1: SEND, clip: 'q', run: 'chat', reveal: RVQ },
  { t0: SEND, t1: ANSWER_AT, clip: 'send', run: 'chat', play: { at: SEND }, seam: true },
  { t0: ANSWER_AT, t1: P.close, clip: 'answer', run: 'chat', seam: true }
];
root.HL = HL;
```

Each stop names its place on the page (`y`), chosen so that both edges of the 900 px band fall on white page between
two parts of the notebook; the first takes its time from the marker `flt`, the second from the word "region". With
"filters" spoken at 24.31 s and "region" at 26.86 s, the plan scrolls 425 px in 0.6 s and lands at 23.86 s, 0.3 s
before the first marker starts, then 425 px in 0.6 s again and lands at 26.56 s. The first marker draws from 24.16 s
and ends at "counts"; the second starts on "three" at 28.65 s. The notebook gives way to the chat at 31.15 s, a
change of surface, so `seams.json` joins the two with a dissolve. Its window opens at 30.65 s and the second marker
ends at 30.62 s, 0.03 s clear of it.

```
node scenes/lib/camera.js --curves scenes/timing_film_data.js scenes/shots.js broll/clips.js --out out
camera policy locked (film.json) | 0 allowed push | 4 highlights | 4 guard windows
python gates/camera_policy_gate.py .
  camera locked      PASS  4 footage shot(s) at scale 1 (largest deviation 0.0000, shift 0.00 px)
  camera runs        PASS  locked film: no camera move to check
python gates/highlight_gate.py .
  highlight fit      PASS  4 mark rect(s) on their text line, 1 box(es) clear of text (<engine>)
```

The four guard windows are the film's four ledger rows: the one above, the two dissolves between a card and a
product screen, and the join of its two opening cards.

The same edit with a x1.15 push on the question shot: the lint prints `FAIL  q@31.15#1  locked move: push-in to
x1.150 at 31.648 s` and refuses the build; `camera locked` fails with `q@31.15 reaches x1.150 at 32.67 s`. With
`allow_push: 'the owner asked to see the composer closer'` on that shot both pass and the row lists it.

Without the dissolve row the film still passes `camera locked`, and the row ends `warn: 1 plain cut(s) between two
product surfaces (nb@21.36 -> q@31.15): a locked film joins a change of surface with a dissolve (seams.json type
"dissolve")`.

## qa.json

```json
{ "camera_policy": { "scale_tol": 0.003, "shift_px": 0.5, "max_allowed": 2 },
  "highlight_fit": { "min_on_line": 0.70, "cover": 0.8, "h_max": 1.4, "line_box_em": 1.2, "box_ink": 0.10, "dark_luma": 96 },
  "claim_legible": { "floor_pct": 2.6, "fail": false, "lead": 0.4, "max_frames": 24 } }
```

All optional; the values shown are the defaults. `camera_policy` holds the gate's numbers. The lint that runs before
the render keeps its own (`CAM.POLICY`), so the block can make the gate stricter than the lint; a looser value does
not get a film past the lint. A value that is not a number fails both camera rows with its name.

Selftest: `node lib/footage.js --selftest` (114 checks; the lane's writes over a 796-frame legacy edit match the 5.2.6
hash), `node lib/camera.js --selftest` (100 policy checks; no policy = the 5.2.6 lint),
`python gates/camera_policy_gate.py --selftest` (92 cases: samples, runs, the seam rule, the freeze run, and nine
projects through the node CLI; the legacy one byte-identical to 5.2.6), `python gates/highlight_gate.py --selftest` (drawn screens read with
tight and with padded line boxes, a table row, a delivered film, the rects of `--find` through shots.js and the gate).
No browser; each about 10 s or less, more while the machine is busy.
