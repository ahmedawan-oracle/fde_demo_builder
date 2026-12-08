# Shot hygiene - clean edges, clean shot ends, steady brightness, no dead air (v5.3)

Four gate rows catch the faults a careful editor finds by stepping through a cut frame by frame: a line of product
text sliced by the picture edge, a shot that starts or ends on a loading page, camera footage that shows another
picture for a few frames, a brightness jump that nobody planned, and a silence that runs too long. They are measured
on the finished film and on the footage the film draws from.
Code: `gates/edge_gate.py` (one row) and `gates/shot_edges_gate.py` (three rows).

| Row | Reads | Fails when |
|---|---|---|
| `edges clean` | the source picture of every settled framing of every footage shot | a recognised line of text passes an edge of the visible window by more than 2 px on both sides |
| `shot edges` | the first and last settled frames of every footage shot, the frames inside declared dissolves, and every frame of the film for a change of picture | a loading line, a spinner, a blank frame, camera footage held still, or camera footage that changes picture inside a shot |
| `luma steps` | the mean luma of every frame of the film | a pop, a step or a dip outside the declared cuts and seam windows |
| `wordless hold` | the gaps between narration phases | a gap over 2.5 s with no music bed and no declaration (over 2.0 s warns) |

## When the rows run

A row runs when `qa.json` holds its block (`edges`, `shot_edges` or `loading_terms`, `luma_steps`, `wordless_hold`),
or when `film.json` carries `product_camera`, which every film scaffolded on v5.3 does. `false` in `qa.json` switches
a row off. A project with neither passes each row as `not configured - skipped` and its film is not opened, so a film
made before v5.3 behaves as it did. A row that is on and cannot find its input fails and names what is missing: the
film, a film that does not decode or that ends before one of its footage shots, the camera samples of a shot, a
clip's picture.

Cost, measured on the 54 s 1080p sample film on a laptop: `edges clean` about 1 s (6 framings, 5 strips read), the
other three rows about 15 s together (one decode of 1,631 frames in about two seconds, 14 frames read by the text
engine, the spinner windows of one real-frame shot), and 36 to 40 s while another build kept the processors busy.
The text engine is the leak gate's; the fast one is tried first.

The decode grows with the film. On five finished 1080p films at 30 frames a second it took 3 to 20 s for a film of
96 s, 4 to 27 s for films of 110 and 120 s, and 8 to 60 s for a film of 302 s: between 0.03 and 0.25 s for each
second of film. The low figures are from a quiet laptop, the high ones from a laptop whose processors were fully
busy with other builds. `shot edges` and `luma steps` share one decode; the standalone scan below costs the same
decode and nothing else.

## `edges clean`

A footage shot shows a window of a recording. The row asks one question of every edge of that window: does it fall
between lines, or through one?

**Framings.** The first frame, the last frame, the frame on which each camera move ends (read from the camera samples
in `out/camera_curves.json`: the pose stops changing for three samples) and every scroll stop of a page clip. Two
framings with the same pose and the same scroll position are read once. The scroll positions come from the same file
(`scrollStops`, written when `film.json` sets a camera policy); without them the row reads `scenes/shots.js` through
node, and if that fails too it says in a `warn:` that the page edges were not checked.

**Window.** What the framing shows, in source pixels:

| Clip | Edges that are tested |
|---|---|
| still, seq | the camera rectangle on the clip's own frame. At scale 1 that is the whole frame |
| page | the camera rectangle on the stitched page at the scroll position |
| page inside its chrome | the top and bottom of the scroll band on the stitched page; with the camera pushed in, also the camera rectangle on the screen as drawn |

**Text test.** For an edge with picture on both sides, a strip of the source across the edge (64 px either side of a
horizontal edge, 96 px either side of a vertical one) goes to the text engine the leak gate uses. Each line it finds
is measured again on the pixels, because engines pad their boxes: the rows or columns that really hold ink. The row
fails when that ink reaches more than `tolerance_px` past the edge on both sides. The tolerance is counted in pixels
of the delivered 1080p frame, so a page shown smaller than its recording gets more source pixels of slack. Words on
one row that stand further apart than 1.2 line heights are separate lines: an edge in the gutter between two table
columns is clean, an edge in the space between two words of a sentence is not. A mark taller than it is wide is a
rule or a divider and is ignored.

**Ink test.** An edge that is the border of the source picture itself has nothing beyond it to read, a machine with
no text engine cannot read at all, and an engine does not read every script or every size of type. In those three
cases the row looks for clusters of thin strokes that run into the edge: on a horizontal edge four or more strokes
under 14 px wide within 18 px of each other, on a vertical edge three or more under 30 px within 44 px, none
continuing for 40 px the way a divider does. This cannot tell a word from an icon, so it only ever adds a `warn:`.
On an edge the engine did read, the warning says `the text engine read no line there`: a page in a script the
engine does not know is checked this way, so installing an engine never makes the row see less. A picture with no
ground colour is taken for a photograph and left alone (the three neighbouring grey levels that hold the most
pixels hold under 30 % of it; 25 photographs measured 3 to 24 %, interface stills 39 to 75 %).

**Not tested.** A clip marked `"broll": true` in `clips.json` is camera footage: any frame cuts a sign or a number
plate somewhere, so its edges are not tested. A staged shot (a window on a wallpaper) is tested on its scroll band
only, with the tolerance counted at camera scale 1: the gate does not know the stage geometry, so it cannot say
where the frame edge of a staged push falls on the recording. Both are named in the detail.

**Page fade.** A page shot softens an edge of its band with `fade: {top, bottom}` (stage px): a strip in the
page's ground colour, opaque at the edge and clear at its inner end. `FOOT.withScroll` sets 32 px on every edge the
page continues beyond, and the camera samples carry it. The row measures it: a line the edge cuts passes when the
fade reaches at least to the end of the part of the line that shows inside the band, and fails with both heights
when it is shorter. A fade asked taller than 96 px is a `warn:`, and so is a fade whose colour is 32 grey levels or
more from the page under it (`joins-and-page-fades.md`). A fade the scene draws by its own means is declared
instead: `"fade_edges": {"<clip>": ["top"]}` (`"*"` for every clip). A declared edge is not tested and is listed in
the detail: the declaration is the author's statement that the fade is drawn.

**Fixing a failure.** Move the scroll stop by a few pixels so the band starts and ends between lines; change the
band height in `clips.json`; reframe a push so each edge lands in a gutter or on a border of the product's layout;
or give the page shot a fade tall enough for the line. The detail gives the clip, the time, the edge, the first words of the
line and how many pixels lie on each side (in delivered pixels; `2.4 px` means 2.4 px of the 1080p frame).

## `shot edges`

**Which frames.** Two frames at each end of every footage shot. "Settled" means outside the seam window that owns
that end: a shot that leaves through a seam is read on the last frame before the window opens, because inside the
window the picture is in transit by design. For these four checks the first and last `seam_edges` seconds of the
film are not read. The change of picture, further down, is read on every frame of the film.

| Check | How | Threshold |
|---|---|---|
| loading line | the frame is read by the text engine. A line counts when it starts with one of `loading_terms` and carries at most three more words, and it is not on the same shot one second further in | terms `loading`, `working`, `thinking`, `please wait` |
| spinner | on shots that play real frames (seq clips), `tools/idle_detect.py` analyses the first and last 3 s of the shot | a spinner or progress span that reaches within 0.35 s of the edge; it needs about a second of turning to be recognised |
| blank | luma deviation and range of the whole frame at 160x90 | deviation under 5 levels and range under 40 |
| frozen | camera footage only: change between consecutive frames over the shot | the first or last 4 frames are identical while the rest of the shot moves, both measured on the shot itself |

The "one second further in" rule is what keeps the loading-line check quiet on honest films. A page label such as
"Working capital" or a panel titled "Loading dock" is on both frames and is left alone. A question that is being
typed and happens to start with one of the terms is the same line growing, on the same row from the same left edge,
and is left alone too. A status line that is there on the edge frame and gone a second later is what the check is
for.

A page that the film itself scrolls inside that second is compared differently, because a scroll step brings labels
into view that were on the page all along. On a still or a page clip with scroll steps (the `windows.scroll` rows
of `out/camera_curves.json`) the comparison frame is one on which the page is parked as on the end frame: the frame
on which the last step lands before the end of the shot, or the frame on which the first step starts after its
start. A step that runs right up to the end frame leaves no parked frame to compare with: that end is not judged
for a loading line, and the detail names it. A recording that scrolls by itself (a seq clip) is compared one second
further in as before; a label that comes into view there is reported, and `shot_edges.allow` with a reason clears
it.

The other side of that rule: a line that is still there a second further in is taken as part of the page. If the
product shows a fixed phrase while it loads, list it under `shot_edges.always`. A line that starts with a listed
phrase fails at a shot end or inside a dissolve with no comparison. `"loading_terms": false` (or `[]`) switches the
loading-line check off and leaves the other checks on.

With burned-in captions the caption lane (the bottom 18 % of the frame) is not read. A caption is narration: one
that reads "Loading the orders" on the first frame of a shot is not a loading state.

A shot marked `time_lapse: true` in `shots.js` shows a wait on purpose, faster than it ran. A working state on its
first frame (a status line, a spinner) is not judged; its last frame is, because the shot should end on the settled
result. The row reads the mark from `out/timeline.json` or from `out/camera_curves.json`, which carries it when
`film.json` sets `product_camera`; the detail lists the shots it applied to.

The frozen check is about camera footage that runs out before its slot ends. Camera footage is a clip marked
`"broll": true` in `clips.json` of which half the frame pairs change, or an unmarked clip whose picture has no
ground colour (the test `edges clean` uses) and of which 80 % of the frame pairs change in half of the picture or
more. A product recording is left alone: a page that scrolls and parks before its cut ends the way it should.

"Moves" and "identical" are measured on the shot itself, because graded footage under a card moves very little: on
real darkened footage the median change from frame to frame was 0.2 to 0.3 of a level. A frame pair changes when
it moves by 0.1 level or more. The median of those changes is what the shot's frames usually move by, and a frame is
held when it moves by less than a quarter of that (never more than 0.3 level) with no 10 px cell changing. Two
kinds of shot are not judged: one in which fewer than half the frame pairs change (a locked view of a quiet scene),
and one that holds as many frames somewhere in its middle as at its end (footage slowed down by repeating frames, a
take with a pause in it). Mark camera footage: of 17 stretches of real camera footage that were measured, 15 count
as moving when the clip is marked and none when it is not, so an unmarked camera clip is in practice not tested by
this check.

**A change of picture inside a shot.** A footage window that crosses a cut of its source shows a different picture
for a few frames at one end of the shot (choosing the window: `references/broll-ingest-and-grade.md`). The two
pictures can be as bright as each other, so the brightness row does not see it. This check reads the picture itself, on every frame of the film:

| Finding | Definition | Default |
|---|---|---|
| picture cut | a frame whose mean change from the frame before is large and stands alone: several times the change on either side of it | 5 levels, 2.5 times |
| full-frame | the share of 10 px cells that change on that frame | 60 % |
| short shot | a picture that is on screen for less than this, between two full-frame cuts or between one and the first or last frame of the film | 0.6 s (18 frames at 30 frames a second) |

"Either side" is the frame before and the frame after. A repeated frame shows no change of its own, and against it
any movement would stand alone, so two things keep repeated frames from reading as cuts. At 50 or 60 frames a second
"either side" is two frames each way: a film at that rate made from 25 or 30 frame material shows every frame twice.
And at every rate a frame that repeats the one before it is stepped over and the change beyond it is taken: footage
slowed to half speed by showing every frame twice, or a 15-frame recording in a 30-frame film, moves on every second
frame only. A frame counts as a repeat when it changes by less than a fifth of the change beyond it, and that change
is ordinary movement: the next change beyond it is alike (neither is 2.5 times the other) and both reach a tenth of
the picture. The second condition keeps two things in view. A picture that is on screen for two or three frames:
the cut at its other end stands alone, so it is not taken for movement, and the frames between are not taken for
repeats. And marks that land on a still card one after the other, two or three frames apart: each changes a small
part of the picture, which the movement of footage does not (of 211 frames of real camera footage that moved by 2
levels or more, 210 changed 16 % of the picture or more).

| Where the full-frame cut sits | Verdict |
|---|---|
| on a declared cut, join or seam window | planned: nothing |
| strictly inside a shot whose clip is marked `"broll": true` | fail: `the footage changes picture inside the shot` |
| inside any other footage shot | noted: a page that navigates is the product's own change |
| on a card, or on a hand-off between two shots | noted |

A short shot is judged by the two cuts at its ends:

| The ends of the short shot | Verdict |
|---|---|
| one of them is an undeclared cut inside marked camera footage | that cut already fails, and its line says how long the other picture is on screen |
| both are the product's own changes inside one recording (a page that scrolls in steps, a page that flashes by) | noted |
| anything else: both declared; an undeclared change next to a declared cut or a film end; two undeclared changes inside camera footage that is not marked, or on a card | `warn:` |

Whether an unmarked shot is a recording or camera footage is read from its picture, as for the frozen check. The
short shot of this row is a picture and is counted in frames. It is not the `short shot move` of the camera policy,
which is a footage shot under 3.0 s whose camera moves (`references/product-camera.md`).

Declared means: a cut of `out/timeline.json`, a seam or join window, a shader window, a reveal, a sync point (one
frame of slack on each side), and the boundary at which one footage shot ends where the next one starts. The last
one holds also when the timeline lists no cut there, as the timelines of older and hand-made exporters do not; a
shot with no end of its own is on screen until the next one starts, and abuts it too. It does not hold when the
incoming shot is marked `seam` (a hand-off inside one take, which shows no change) or when the boundary lies inside
a declared window (the window says what happens there).

The first and the last second of the film are read too. Only the film's own fade is left out there: a change next
to which the luma deviation rises on every frame from a flat frame (a fade-in), or falls on every frame down to one
(a fade-out), with that flat frame no more than 4 frames away (at 30 frames a second; the count follows the frame
rate). A hard cut out of black is the shortest such fade. The 4 frames are there because only a steep fade has a
frame that stands alone, and a steep fade is short. A fade of half a second moves a little on every frame, so a
frame that stands alone in the middle of it is a change of picture under the fade, and it is judged like any other:
camera footage that shows another picture for its first 16 frames fails also when the film fades in over them.

A change that is meant goes in `shot_edges.allow` with its reason: a jump cut inside one take, or a full-frame card
that lands in one frame over footage the timeline keeps running. The numbers are `cut`, `cut_ratio`, `cut_share`
and `short_shot` in the `shot_edges` block.

**Dissolve windows.** A ledger row whose technique or type names a dissolve (`dissolve`, `crossfade`, `timeskip`;
shader rows are not counted) and every window listed in `shot_edges.dissolves`. Inside one, three frames are read
for a loading line that is on neither side of the dissolve, every frame is tested for blank, and, when the window
changes the picture, a frame in its middle half that repeats the one before it fails as a stalled dissolve.

Without a text engine the loading-line check is skipped and the detail says so with a `warn:`. The other checks
need no engine.

## `luma steps`

The film is decoded once at 160x90 and the mean luma of every frame is kept.

| Finding | Definition | Default |
|---|---|---|
| pop | one frame that differs from both neighbours in the same direction, the two neighbours agreeing with each other | 6 levels |
| step | a change between two frames with less than 40 % of it on the frame before and on the frame after | 10 levels |
| dip | luma that falls under both the half second before and the half second after | 10 levels |

The "less than 40 %" rule separates a step from a fade. A 0.3 s fade between a dark and a bright picture moves about
22 levels on every one of its nine frames; none of them stands alone, so none is a step. A plate that covers 5 % of
the frame at full contrast and appears in one frame moves the mean by about 12 levels, and it is one. For the step,
as for the picture cut, a frame that repeats the one before it is stepped over, so a fade in material that is shown
twice a frame (a 30-frame film played at 60) is not a row of steps.

**Not judged:** the frames at declared cuts (one frame of slack on each side), inside seam windows, reveals and
shader windows, at sync points, in the first and last `seam_edges` seconds, and in `luma_steps.allow` windows. The
boundary at which one footage shot ends where the next one starts is a declared cut, also when the timeline lists
none there (the exceptions are those given under `shot edges`: a `seam` hand-off, a boundary inside a window).
A cut, a seam window, a shader window, a reveal, a sync point or an allow window whose time is not a finite number
(NaN or infinite, in a timeline or a `qa.json` edited by hand) marks no frame, and neither does a footage shot whose
start or end is not one: `shot edges` and `luma steps` judge the film without it. A `seam_edges` that is not a
finite number is not covered.

**Judged although declared:** a dissolve window, and a dip is read in its own way there. The frames inside the
window are held against its two ends only: the outgoing picture on the frame that is on screen when the window
opens, and the incoming picture on the first frame at or after its end (for a ledger dissolve, the frame of its
cut). A frame 10 levels or more darker than the darker of the two is a dip, `darker than both sides`: two layers at
part opacity over a dark ground dim in the middle of a crossfade. A frame as far lighter than the lighter of the
two is a `peak`, the same fault over a light ground. An honest dissolve runs from the one level to the other and
gives neither, however far apart the two pictures are. A known limit follows from the two ends: a dim that stays
between their two levels is not seen, so a faulty crossfade from a bright picture to a much darker one can dim in
the middle and still pass. What the incoming shot does after the cut (a page that
brightens while it settles) is that shot's own change and is judged as in any shot, and so is what the outgoing
shot does before the window opens. For a pop or a step, the cut that ends the window, or lies inside it, is judged
with the window: a card that fades to the ground before the next shot appears on the cut is a dip inside the
window and a step on the frame of the cut. A frame inside the window that is itself declared (a sync point, a
reveal, `luma_steps.allow`) is not held against the ends. This holds for a ledger row and for a window listed in
`shot_edges.dissolves` alike.

**Where a finding counts:**

| Place | pop | step | dip |
|---|---|---|---|
| a still or a page shot | fail | fail | fail |
| a hand-off between two footage shots that is not a declared cut | fail | fail | fail |
| a product recording that plays real frames | noted | noted | noted |
| camera footage that plays real frames (a clip marked `"broll": true`) | fail | fail | noted |
| a recreated card | fail | `warn:` (fail when `register` is `boardroom`) | `warn:` |
| inside a dissolve window | fail | fail | fail |

Inside a product recording that plays real frames a page change is the product's own, so it is listed in the detail
and not judged. Camera footage does not change brightness in one frame: a pop or a step inside it fails, and a dip
is noted as the light in the shot. With `"register": "showreel"` in `film.json` every finding is listed and none
fails.

**What the row measures, and what it does not.** The row reads brightness, so it sees a hard cut only when the two
shots differ by 10 levels or more. On five finished films that was 20 of 49 hard cuts; 12 of the others moved the
mean luma by less than 3 levels. A cut between two shots of the same brightness is the business of the picture check
in `shot edges`. A fade through the ground is a dip only when both sides are 10 levels or more above the ground
within half a second: a fade through black into a dark shot is not one.

## The standalone scan

`python gates/shot_edges_gate.py --luma <film.mp4>` lists what happens in any film, with no project around it. It
is a way to look at a cut before the timeline exists, or at a film made elsewhere. It reads no timeline, so nothing
is declared and nothing is judged: the planned cuts and fades are listed with the rest, and the exit code is 0
whatever it lists (1 only when the film cannot be read). It is a listing to read, not a verdict.

- It reads the film's own frame rate with `ffprobe` and prints it. Times are frame number over that rate. The
  windows that are counted in frames follow it: the half second on each side of a dip, the 0.6 s of a short shot and
  the 4 frames of the film's own fade.
- `cut`: a picture cut as defined under `shot edges`, with the luma on both sides, the size of the change and the
  share of the frame it covers. A hard cut is a `cut` whatever the brightness of its two shots.
- `short shot`: a picture on screen for less than 0.6 s between two full-frame cuts or at a film end. This is the
  line to look at first: on real films it marked a footage window that crossed a cut of its source, twice in one
  shot, and nothing else.
- `step`, `pop`, `dip`: as in the table above. A step on the frame of a cut is that cut's line. A dip that ends or
  begins on a step or a cut (the picture fades down, then cuts) is part of that line too. A dip prints both of its
  shoulders with their times and its lowest frame.
- A dip whose lowest frame is blank is printed as `a fade through a flat frame` and is listed whatever its depth,
  from 1 level (a flat card that is held is not a fade), so a fade through black into a dark shot is there
  too.

A fictional listing (the Acme Air film of the worked example, before its repairs):

```
acme_air.mp4: 1171 frames at 30 frames a second (39.03 s), mean luma 164.8 (min 16.0, max 247.2)
  short shot    0.000 s  frame     0  14 frames (0.000-0.467 s), between the film's first frame and the cut at 0.467 s
  cut           0.467 s  frame    14     -4.1  (luma 62.0 -> 57.9)  the picture changes by 9.6 on 92 % of the frame
  cut          12.400 s  frame   372   +170.2  (luma 66.3 -> 236.5)  the picture changes by 171.0 on 100 % of the frame; before it the luma falls by 12.0 (luma 78.3 at 12.100 s -> 66.3)
  dip          31.300 s  frame   939    -42.0  (luma 121.0 at 31.133 s -> 79.0 -> 121.4 at 31.467 s)
4 lines: 2 cut, 1 short shot, 1 dip
```

The first two lines are one fault: the opening camera shot shows another picture for its first 14 frames. The third
is a planned cut that the card before it fades down into. The fourth is the dissolve that dims. Under the count the
tool prints three more lines, left out here: the limits it used for cuts and for luma, and that the listing is
not a verdict.

## `wordless hold`

A gap is the time from the end of everything narrated so far to the start of the next phase, on the narration clock
(`out/timeline.json` phases: start plus the length of the phase's audio). Every gap is listed in the detail. With no
music bed (`film.json` `bed` is empty) a gap over 2.0 s is a `warn:` and a gap over 2.5 s fails. On narration-only
films a wordless stretch of about two seconds reads as a breath and one of about four seconds reads as dead air; the
defaults sit between the two.

A deliberate hold is declared, not waived: put `"silent": "<reason>"` on the phase before it in `vo_script.py`, or
list the window in `wordless_hold.allow`. With a music bed under the film the gaps are listed and none is judged.
The time before the first phase and after the last one is not a gap between phases and is not listed.

## qa.json

```json
{
  "edges": {"tolerance_px": 2, "fade_edges": {"orders_page": ["top"]}},
  "loading_terms": ["loading", "working", "thinking", "please wait"],
  "shot_edges": {"dissolves": [[41.2, 41.5]], "always": ["loading workspace"],
                 "allow": [[12.0, 12.4, "the empty inbox is the point of this beat"]]},
  "luma_steps": {"step": 10, "pop": 6, "dip": 10, "allow": []},
  "wordless_hold": {"warn": 2.0, "fail": 2.5, "allow": [[17.2, 19.6, "harbour footage with its own sound"]]}
}
```

The picture check of `shot edges` takes its numbers from the same block. The defaults are `"cut": 5`,
`"cut_ratio": 2.5`, `"cut_share": 0.6` and `"short_shot": 0.6` (seconds).

Every finding is also written in full to `out/qa/edges_clean.json`, `out/qa/shot_edges.json` (with every picture
cut and short shot of the film, where it sits and what it costs), `out/qa/luma_steps.json` (with the luma of every
frame) and `out/qa/wordless_hold.json`.

## Worked example (fictional)

The Acme Air film opens on harbour footage, then shows the Acme Console orders page, a typed question and its
answer, with a locked camera.

1. `edges clean` fails: `'orders_page' 18.40 s (scroll stop): the top edge of the scroll band cuts "Late orders by
   region" (7 px on one side, 10 px on the other)`. The second scroll stop parks the page with a heading half under
   the console's header. The stop moves from `y: 1380` to `y: 1362`; the band now starts in the gap above the heading
   and ends in the gap under the last table row. The row passes.
2. `shot edges` fails: `'ask' last frame 26.43 s: "Loading workspace" is on screen and is not there 1.0 s
   earlier`. The typed-question shot ran 0.1 s past the send, onto the console's loading page. The shot now ends
   0.45 s before the send.
3. `shot edges` fails again: `'harbour' 0.47 s: the footage changes picture inside the shot (a change of 9.6 levels
   on 92 % of the picture; the picture before it is on screen for 14 frames, 0.00-0.47 s)`. The harbour clip was
   taken from 7.0 to 11.0 s of a longer reel, and that window opens 14 frames before a cut of the reel. The window
   moves to 7.5 to 11.5 s, inside one take. `luma steps` had passed all along: the two pictures are about as bright
   as each other.
4. `luma steps` fails: `dip of 28 at 31.30 s inside the dissolve 31.15-31.45 s (luma 93, darker than both sides: 121
   and 121)`. The two
   shots were faded as two half-opaque layers over the stage ground. The incoming shot now fades in over the outgoing
   one at full opacity, and the luma runs straight from one level to the other.
5. `wordless hold` fails: `3.90 s after 'title' (17.20-21.10 s) with no music bed: over 2.5 s`. The pause after the
   title line drops from 3.4 s to 1.7 s and the title lands as the line ends. The gap is now 2.2 s: a `warn:`, which
   the author accepts.

## What the rows do not see

- A text engine is needed for the two text checks. Without one, `edges clean` falls back to the ink test (warnings
  only) and `shot edges` skips the loading line. An engine reads the scripts it was installed for: a cut line in
  another script is a `warn:` from the ink test, and a loading line in another script is not read.
- A status line that is still on screen one second into the shot is taken for a label, so a shot that opens on more
  than a second of loading is not caught by the loading-line check. The spinner check still applies,
  `shot_edges.always` closes the gap for a known phrase, and `tools/idle_detect.py` finds the wait on the recording
  before the edit is made.
- A spinner that turns for less than about a second inside the shot is not recognised: the analysis needs a full
  turn or two. Start the shot later.
- A spinner frozen into a still clip has no motion to analyse. Pick the still's time after the page has settled.
- Blank means the whole frame is a flat plate. An empty panel inside the product's own header and side rail is not
  blank to this check; the frame pairs of `gates/snapshot.py --pairs` are where a person sees it. A bare ground that
  carries a vignette, frame marks or a timecode is not blank either: such grounds measured a deviation of 3 to 9
  with a range of 30 to 70 on real films, against the limits of 5 and 40.
- Camera footage has to be marked `"broll": true` in `clips.json`. Three checks read the mark. Without it the
  frozen check is in practice not run (an unmarked clip must change in half of its picture on 80 % of its frames,
  and real footage rarely does), a change of picture inside the shot is taken for the product's own and only
  noted (a short picture still warns), and `edges clean` knows the footage by its picture alone, so that a dark
  picture with crushed blacks can pass for an interface.
- A change of picture is known by one frame that stands alone. One frame of another picture changes twice in a
  row, so neither change stands alone: a one-frame flash of a page as bright as its neighbours is seen by no row
  (a brighter or darker one is a pop). A cut inside fast movement, where the frames around it change by more than
  40 % as much, is not seen either. Nor is a footage window that crosses a dissolve of its source: the picture
  changes over several frames and none of them stands alone.
- A change on less than 60 % of the frame inside camera footage (a plate that lands over it, a picture inside a
  picture that switches) is listed in `out/qa/shot_edges.json` and not judged.
- A short picture inside camera footage that is not marked is a `warn:` and never a failure, and one between two
  of the product's own changes inside a recording is only noted. A person has to look at it.
- A declared cut has one frame of slack on each side. Another picture on the last frame or two before a planned
  cut, or on the first frame after it, lies inside that slack and is not seen.
- Footage that repeats frames. Material shot at 24 or 25 frames a second and laid on 30 repeats one frame in five
  or six; no check reports that. Material shown two or three times a frame (half speed, a 15-frame recording in a
  30-frame film) is recognised, and its movement is not taken for cuts. Two limits remain. A run of pictures that
  each stay two frames reads as such material and is not seen. Material that repeats every frame four times or
  more is not recognised: its quick movement can still read as cuts, which fail inside a marked clip. List that
  shot in `shot_edges.allow`.
- At 50 or 60 frames a second the picture cut and the step allow for material that is shown twice. The pop does
  not: a flash lasts two frames there and is not a pop (a bright one is listed as two steps).
- `luma steps` reads brightness only. A hard cut between two shots of about the same brightness is not a step, and
  a fade through the ground into a dark shot is not a dip. The standalone scan lists both, as a `cut` and as a fade
  through a flat frame; in a project the first is covered by the picture check when it falls inside marked footage
  and the second is not judged.
- A slow move from a dark picture into a brighter one can read as a dip of a little over 10 levels (one case in five
  films). In a project it is a `warn:` on a recreated scene and a note inside camera footage.
- The film's own fade at its first or last second is known by the flat frame it starts from or ends on. A steep
  fade over a ground that is not flat is taken for a cut. A change of picture within 4 frames of that flat frame is
  taken for the fade. Under a fast fade a change of picture may not stand alone, because the fade's own steps are
  large beside it, and is then not seen: the first and last second deserve a look by eye on a film that fades.
- For the four end checks and for `luma steps` the first and last `seam_edges` seconds of the film are still not
  read. Only the change of picture is read there.
- On a staged shot `edges clean` tests the scroll band and not the camera window.
- The `time_lapse` mark reaches the row through `out/camera_curves.json`, which carries it only when `film.json`
  sets `product_camera`. On a film without the key, list the wait in `shot_edges.allow`.
- A film overlay that cycles on a small area over the first or last three seconds of a real-frame shot (a running
  timecode, a hand-drawn mark that keeps redrawing) can read as a spinner. List the window in `shot_edges.allow`.
- The wordless hold is measured on the narration clock, not on the audio. A sound effect that fills a gap does not
  shorten it; declare the hold and say what plays.
- A dissolve that no ledger row and no `shot_edges.dissolves` entry declares is not recognised as one. `shot edges`
  then reads the two shot ends on blended frames, and `luma steps` judges a dim inside it by the shot it sits on.
  Declare it.

Selftest: `python gates/edge_gate.py --selftest` and `python gates/shot_edges_gate.py --selftest` (synthetic pages,
stills and thirteen small films in a temporary folder, two of them at 25 and 60 frames a second; about 5 s and 14 to
25 s on a laptop that does nothing else, up to a minute beside other builds; the text checks run on a test double
and again on the real engine when one is installed).
