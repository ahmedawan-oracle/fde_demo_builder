# Joins and page fades - a dissolve between two shots, a plain cut inside a run, a soft edge on a scrolled page (v5.3)

On a locked film a recorded screen is shown whole and does not move (`references/product-camera.md`). Two questions are
left: how one screen gives way to the next, and what happens where a scrolled page meets the edge of its band. This
reference covers both. Code: `lib/seams.js` (the join rows and the lint), `lib/footage.js` (the second layer and the
fade), `lib/camera.js` (the `fade` key of the trace), `gates/camera_policy_gate.py` (the seam rule of `camera locked`),
`gates/edge_gate.py` (the fade measured in `edges clean`), `tools/camera_from_events.py` (proposals for a locked film).
Every example is fictional (Acme Console).

The arithmetic, the element writes and the gate rules are proven by the selftests at the end of this page, on a small
stand-in for the page's elements. The sample film has been rendered with three dissolves (a card to footage, footage to
footage, footage to a card): through each window the mean brightness of the encoded film moves in equal steps and no
frame lies outside its two ends, `shot edges` and `luma steps` pass, and two whole renders gave the same picture file,
byte for byte. Its notebook shot carries the page fade, but its scroll stops cut no line, so the fade over a cut line
has not been looked at on a rendered film. "First render" below lists what to look at on a film of your own.

## Which join where

| The two shots | Join | In `seams.json` |
|---|---|---|
| one surface, and the take goes on | cut | `{"type": "plain", "technique": "cut"}`, or no row at all |
| one surface, with time skipped between them | dissolve | `{"type": "dissolve", "technique": "dissolve"}` |
| two surfaces (a notebook, then a chat) | dissolve | the same |
| a card and a product screen, either way | dissolve | the same, with the card named in `exit` or `entry` |
| two cards | the card technique | `cut-the-curve` and the other vector rows, as before |
| one take, no visible change | hand-off | no row; `seam: true` on the incoming shot in `shots.js` |

A run is consecutive shots on one surface: the same `run: '<surface id>'`, or with no id the same clip. On a locked
film no row may scale or move the footage layer; see "The seam lint" below.

## The dissolve

```json
{ "id": "notebook->question", "cut": "P.ask", "type": "dissolve", "technique": "dissolve", "dur": 0.5 }
```

For `dur` seconds that end on the cut, the incoming shot fades in over the outgoing one. The outgoing shot stays fully
opaque, and neither shot is scaled, moved or blurred.

- **Window.** `t0 = cut - dur`, `t1 = cut`. `dur` is 0.5 s by default and may be 0.3 to 0.8 s: 15 frames at 30 fps, or 9
  to 24. Each frame adds the same share of the incoming picture (one fifteenth at the default). On the cut the incoming
  shot is alone, so everything it does on its own clock (a typed line, a marker, a scroll step, the narration line that
  starts there) happens on a whole picture.
- **Why the outgoing shot stays opaque.** A frame of the window is `p x incoming + (1 - p) x outgoing`: a straight mix,
  whose brightness runs from one level to the other. Two layers that are both part opaque let the stage ground through
  in the middle. Over a ground of 8 levels, two pictures of 200 levels dim to 152 half way; the straight mix stays at
  200.
- **Which layer carries the ramp.** The upper one. Fading the upper layer in over an opaque lower one, or out over it,
  gives the same frames. A card lies above the footage lane, so a card that leaves fades out over the incoming shot
  and a card that arrives fades in over the outgoing one. `lib/seams.js` works this out from the row.
- **Sides.** `exit: {"selector": "#titleCard"}` names a card that leaves, `entry: {"selector": "#closeCard"}` a card
  that arrives. A side with no selector is the footage lane, and so is a side that names the lane's own elements
  (`#camera`, `#camera-in`, `#clipWrap`). Between two cards the incoming one is taken to lie above; `"top": "exit"`
  says the outgoing one does.
- **Cut and shot.** The window ends where the incoming shot starts. Key the row's `cut` and the shot's `t0` to one
  expression (`P.ask`). The lane takes the shot that starts within 0.05 s of the cut and follows the shot; the lint
  warns when the two differ.

### What draws it

| Join | Who draws what |
|---|---|
| footage to footage | `lane.draw(shot, t)` draws the outgoing shot as before and the incoming one in a second layer above it, at opacity `p`. The scene changes nothing. `SEAM.state(t)` returns nothing for the row, and `SEAM.offset(t, '#camera')` stays null |
| a card to footage | `SEAM.apply(t)` writes the card's opacity `1 - p`. The scene draws the incoming shot under the card from `cut - dur`: `const sh = lane.lead(SHOTS, t) \|\| lane.shotAt(SHOTS, t)`, then `lane.draw(sh, t)`. Whatever frames the lane (a stage frame, a wallpaper) is visible from the same moment |
| footage to a card | `SEAM.apply(t)` writes the card's opacity `p`. The scene shows the card from `cut - dur`: its own opacity is 1 and its `MOTION.block` starts there, in its first state |

A scene shows and hides a card on the cue itself (`t < P.ask`); the ledger has that time rounded to the millisecond.
Where the two differ and a frame falls between them, the card would stand at full opacity for that one frame: after
it has faded out, or before it starts to fade in. So the ledger holds a card for one more frame on each side of the
window: in the frame before the window opens a card that arrives is written at 0, and in the frame on the cut a card
that left is written at 0. `SEAM.apply(t)` runs after the scene's own opacity writes, as in the template. Take the
window from the ledger where the scene needs it (`SEAM.dissolves()`: `t0`, `t1`, `dur` of each row), not from a
copy of the number 0.5.

The lane reads the dissolve rows from the ledger the first time it draws and again after `lane.reset()`, which every
cold seek calls. A scene that builds its ledger after the lane, as the template does, needs no extra call;
`lane.setJoins(list, shots)` hands the lane another list.

In the second layer the incoming shot is drawn as it stands at the film time `t`, before its own `t0`: a still is the
still, a page is parked on `y0`, a typed line is still covered, and a seq holds its first frame unless `play.at` lies
before the shot (`play: {at: P.ask - 0.5}` lets camera footage run while it fades in). On the cut the first layer shows
the same shot at the same time, so the hand-over is one picture. No highlight is drawn in the second layer. When the
two shots stand on different framings (an allowed push next to a whole screen) the second layer gets the transform
that keeps the incoming shot on its own framing; on two whole screens it is `none`.

The lane makes the elements it needs the first time one is drawn: `<div id="clipWrapIn">` as the last child of
`#clipWrap`, filled with its own image, reveal host, curtains and page band. A scene that prefers to own the element
writes the empty `div` itself and passes it as `els.join`. A film with no dissolve row never gets the element, and its
lane writes are those of 5.2.6.

- A `mark` or `line` ends 0.03 s before the window opens (it reads `SEAM.windows()`). A `box`, `row` or `tag` keeps out
  when the scene hands the lane its windows: `lane.setGuards(SEAM.windows().map(w => [w.t0, w.t1]))`.
- Anything a scene draws above the lane (a call-out, a spotlight, the cursor) is the scene's to end before `cut - dur`.
- A layer the scene keeps over its cards only (a vignette) fades with the card that leaves. Switched off on the cut, it
  is a step in the corners of the picture.
- A card or a footage shot that leaves through a dissolve changes during the window, because the incoming picture is
  mixed in. `hold still` allows for it: a hold row whose end is the cut of a ledger dissolve is measured up to the
  moment the window opens, and the row says `to the dissolve at X s`. A hold whose own part begins after the window
  opens passes with a WARN that nothing was measured. Ending a card's hold row where the window opens
  (`FILM.holds`: `t1: FILM.openEnd - 0.5`) still works. A card that arrives through a dissolve (a row with an
  `entry`, whose cut is the start of the card's hold row) fades in inside the window and may build while it does:
  "moved before the hold" is measured from the moment the window opens, and the row says `moved from the dissolve at
  X s`. `python gates/snapshot.py --pairs` takes the END still of a segment that leaves through a dissolve 0.3 s
  before the window opens (the frames next to a dissolve are softer in the encoded film), unless the window would
  leave less than 0.3 s of the segment; a segment too short to hold that still one frame after its START still
  keeps 0.1 s.
- A dissolve cannot join a staged shot to a shot that fills the frame: the lane draws both shots in one frame, the
  window of the stage or the whole stage. The lint refuses the row.

### What the lint says about a dissolve row

`SEAM.validate(rows)` runs when the timeline is exported and again when the scene loads.

| Finding | Level |
|---|---|
| `dur` outside 0.3 to 0.8 s, or not a number | error |
| a `technique` other than `dissolve`; a `top` other than `exit` or `entry` | error |
| an `exit` or `entry` that is not `{"selector": "#card"}` (a bare string would be read as the footage lane) | error |
| the incoming side is footage and no footage shot starts within 0.05 s of the cut | error |
| the outgoing side is footage and no footage shot is on screen for the whole window | error |
| footage on both sides, one shot staged and the other filling the frame | error |
| the cut and the start of the shot differ by more than 0.002 s | warning |

The last four need the shots (`window.SHOTS`, which is loaded before the ledger is built). A dissolve counts as one
technique in the budget of three; a plain cut does not.

In `out/timeline.json` the row keeps `cut`, `t0`, `t1`, `dur`, `type` and `technique`, and gains `carrier: {out, in}`,
the two layers of the join, so the seam gate's ledger lint takes the row as it is. `shot edges` and `luma steps` find
the window by the row's name (`references/shot-hygiene.md`) and judge its frames, the frame on the cut included.
`luma steps` holds the frames inside the window against its two ends only, the outgoing picture as the window
opens and the incoming picture on the cut: a frame 10 levels or more darker than both, or lighter than both, fails,
and a dissolve between two pictures of very different brightness does not. What the incoming shot does after the
cut is judged as in any shot.
`seams move` leaves a dissolve row to those two rows and lists it in its detail: its test for a cut (one side per
frame, both sides in motion) does not fit a join that is a mix by design. When `luma steps` is not switched on for
the film (no `product_camera` key and no `luma_steps` block in `qa.json`), that detail says that nothing judges
those frames. `effects off footage` and `look effects` count the incoming layer (`#clipWrapIn`, `#clipImgIn`,
`#pageViewIn`, `#pageImgIn`) as footage.

On a film with a camera policy a `cut` keyed to an occurrence its phase does not reach stops the export and the
scene: `seam cue wt(ask, the, 3) does not resolve: the phase says the word 2 times`. Without the key such a cue
lands on the phase start, as on 5.2.6.

## The plain cut

```json
{ "id": "ask->send", "cut": "FILM.send", "type": "plain", "technique": "cut" }
```

Nothing is written and the row has no window. It declares the join, and it is listed in `out/timeline.json` without
`t0` and `t1`. It is not in `SEAM.windows()`, so no highlight and no plate is cut back at it. A join with no row is the
same cut to the lint and to `camera locked`; what a row changes is that the ledger owns the cut, so the inline
`cuts land` test, which asks for a visible change across a cut, no longer measures it.

## The seam lint on a locked film

With `"product_camera": "locked"` the lint refuses a row that scales or moves the footage layer, and `camera locked`
fails it.

| Row | On the footage layer | Between two cards |
|---|---|---|
| `cut-the-curve`, `combined`, `waterfall` (slide) | refused | allowed |
| `zoom-through`, `inverse zoom-through` (scale) | refused | allowed |
| `rack-focus` (blur, scale and slide) | refused | allowed |
| a `gl` row whose shader scales or moves the picture: `crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve`, or a scene's own shader named `whip...`, `zoom...` or `cinematic...` | refused when its window lies over a footage shot | allowed |
| a `gl` row that adds light or masks the picture (`lightLeak`, `flashWhite`, `iris`), a `match-cut` row | not this rule | allowed |
| `dissolve`, `cut` | allowed | allowed |

The four shaders named are the programs of `lib/shaders.js` that displace their samples: `crossWarp` travels 18 % of
the frame and zooms 12 %, `slitScan` slides its slices, `chromaSplit` zooms 1.5 % and parts the colour channels,
`warpDissolve` bends both pictures. The window of a shader row is `dur` split around the cut; a footage shot counts
when any part of it lies inside, camera footage included.

The footage layer is known by the ids the scene template gives it: `#camera`, `#camera-in` and the lane's own elements
(`#clipWrap`, `#clipImg`, `#pageView`, `#pageDoc`, `#pageImg`, and the same with the suffix `In`). A card whose id only
starts the same way (`#cameraCard`) is a card.

- **Before the render.** `SEAM.validate(rows, {policy})` adds an error per row; without the option it reads
  `window.FILM_CFG.product_camera`, the scene data written from `film.json`. An error stops the export and the scene.
- **After it.** `camera locked` reads the ledger of `out/timeline.json` beside the camera samples, which do not carry
  seam offsets, and FAILS on the same rows.
- **A plain cut between two surfaces** is a `warn:` on `camera locked`: two product shots that meet, share neither a
  `run` id nor a clip, and whose join has no row or a plain cut row. Camera footage (`"broll": true`) and hand-offs
  (`seam: true`) are left alone. Give the join a dissolve row, or name the run the two shots belong to.

A film with no `product_camera` key is read exactly as on 5.2.6, and on an `establish-push` film the rule is not
applied. Both are part of the selftests.

## The page fade

```js
{ t0: P.nb, t1: P.ask, clip: 'nb', y0: 760, fade: { top: 32, bottom: 32 } }
```

A page shot may soften the top or the bottom edge of its band. `fade.top` and `fade.bottom` are heights in stage px at
camera scale 1 (32 stage px are 48 px of the 1080p frame). Over that height a strip runs from the page's ground colour
at the edge to clear, so a line the edge would slice fades out instead. The colour is `fade.bg`, else the clip's `bg`,
else white. The strip is a pure function of the shot and its scroll position.

- **Only as far as the page continues.** The strip is never taller than the page continues beyond that edge. A page
  parked at its top has no top strip; 12 doc px down, on a page drawn at two thirds, it is 8 px; from 48 doc px on it is
  whole. The same holds at the end of the page. So the strip grows with the first pixels scrolled and nothing appears in
  one frame.
- **`FOOT.withScroll` sets it by itself**: 32 px on each edge the page continues beyond at one of the positions the shot
  parks it on. `{fade: 20}` in the options sets another height, `{fade: false}` none; a `fade` the shot already carries
  is kept, and `fade: false` on the shot switches it off. A page that fits its band gets none.
- **Elements.** Two strips inside the band, above the page and its highlights. The lane makes them
  (`#pageFadeTop`, `#pageFadeBottom`, the last children of `#pageView`) the first time a fade is drawn; a scene that
  prefers to own them passes two empty elements as `els.pageFadeTop` and `els.pageFadeBottom`.
- **Only pages.** A still or a seq has no band. Where a scene softens another edge by its own means, declare it in
  `qa.json` `edges.fade_edges`; that edge is then not tested.

With a camera policy `lib/camera.js` writes the resolved fade on the shot in `out/camera_curves.json`
(`"fade": {"top": 32, "bottom": 32, "bg": "#fff"}`, or `null`). `edges clean` reads it and measures the edge:

| What it finds at a faded edge | Verdict |
|---|---|
| a line the edge cuts, and the fade reaches at least to the end of the part of the line that shows | pass; the detail lists the edge under `page fades measured` |
| a line the edge cuts, and the fade is shorter | FAIL, with both heights in stage px and the height that would cover the line |
| a fade whose colour is 32 grey levels or more from the page under it | `warn:` (`edges.fade_ground` moves the limit) |
| a fade the shot asks to be taller than 96 px | `warn:`: it covers any cut line, and dims the lines under it as well |
| strokes at the edge and no line read there (no text engine, or one that reads nothing there) | listed as not measured |

The fade is counted as the lane draws it at that scroll position, so a page 6 doc px from its top has a 4 px fade
whatever the shot asks for. A fade the camera samples do not carry (a film with no policy) is read from
`scenes/shots.js`. On a bare page the fade sits on the band, so it does not cover the window of a camera that is pushed
in.

## Proposals from recorded events on a locked film

`python tools/camera_from_events.py events.jsonl` reads `product_camera` from `film.json` (`--film`, or the file beside
the events, in the folder above, or in the working folder; `--policy locked|establish-push|none` overrides). On a locked
film it proposes no push and no pull-back:

- one highlight per island of work, from 0.15 s before its first event to 0.6 s after its last, at least 2.0 s, ending
  0.35 s before the next one starts. A typed field is a `box`, a click a `mark` on the line under the pointer, clicks that
  lie apart a `box` around them. Every rect is an estimate in source px: take the real one from
  `python gates/highlight_gate.py --find <clip> "<words>"`;
- one scroll stop per burst of scrolling (PageDown, PageUp, Home, End, and `scroll` or `wheel` events when a recorder
  writes them), parked 0.4 s after the last event. `tools/record_events.py` does not see the mouse wheel. A stop whose
  position the events do not carry is written as `{ hl: '<highlight id>', at: 8.80 }`: name the highlight the page
  should show, or write `y`; pasted as it is, the scroll plan reports it.

`--words vo/film_words.json --phases vo/film_phases.json` names the narration word each highlight starts and ends on.
The two flags go together; a file that is missing, or two files that hold no word, end the run with exit code 2. A word
with an apostrophe is written escaped (`'it\'s'`), so a pasted line parses. The file carries `highlights`,
`scroll_stops`, `hl_js` and `stops_js`, and `cues` is empty. A film with no key gets the proposal it got on 5.2.6.
On an `establish-push` film the tool proposes at most two cues a shot, the establish and one move the camera can
reach without zooming out, and no pull-back, because the zoom-pump rules refuse more (`references/product-camera.md`).
The file then carries a `note` that says so and how many later islands of work get no move.

## Worked example (fictional Acme film)

The sample film. Its notebook page scrolls to two stops, then gives way to the chat: a change of surface. The row is
one of the three dissolves in its `seams.json`; the other two join a card and a product screen.

```json
{ "seams": [ { "id": "notebook->question", "cut": "P.ask", "type": "dissolve", "technique": "dissolve", "dur": 0.5, "act": "demo" } ] }
```

```js
// scenes/shots.js: each stop names its place on the page (doc px); the scroll steps give the band its fade
root.SHOTS = [
  FOOT.withScroll({ t0: P.nb, t1: P.ask, clip: 'nb', run: 'notebook', y0: 0 },
    [ { hl: 'flt', y: 425 }, { y: 850, cue: ['nb', 'region'] } ], { HL: HL }),
  { t0: P.ask, t1: SEND, clip: 'q', run: 'chat', reveal: RVQ },
  { t0: SEND, t1: ANSWER_AT, clip: 'send', run: 'chat', play: { at: SEND }, seam: true },
  { t0: ANSWER_AT, t1: P.close, clip: 'answer', run: 'chat', seam: true }
];
```

The scene needs no change for this join. Both sides are footage and stand on the same framing, so `lane.draw()` draws
the second layer by itself and makes its elements. The template hands the lane its windows after `SEAM.build(...)`
(`lane.setGuards(SEAM.windows().map(w => [w.t0, w.t1]));`), so that a `box`, `row` or `tag` highlight keeps out of
the window as the markers already do.

With `P.ask` at 31.148 s the row is exported with `"t0": 30.648, "t1": 31.148`: at 30 fps the window is frames 920 to
934 and the cut is frame 935. The camera lint reports `4 guard windows` (the film's four ledger rows), the second
marker ends at 30.62 s instead of 31.15, and the notebook shot carries `"fade": {"top": 32, "bottom": 32, "bg": "#fff"}`.

```
python gates/camera_policy_gate.py .
  camera locked      PASS  4 footage shot(s) at scale 1 (largest deviation 0.0000, shift 0.00 px)
python gates/edge_gate.py .
  edges clean        PASS  6 framings of 4 footage shots: no line of text crosses an edge (<engine>, 5 strips read)
```

The two stops put white page at both edges of the band, so no line is cut and the row lists no fade. The same film in
three other states:

- With the first stop at `y: 460` the bottom edge of the band cuts a heading, and the fade covers it: `edges clean PASS
  ...; page fades measured, each as tall as the line it covers: nb bottom (1)`. With `fade: false` on the notebook shot
  as well: `edges clean FAIL 'nb' 23.87 s (scroll stop): the bottom edge of the scroll band cuts "Part 4 - Chart" (9 px
  on one side, 11 px on the other)`. With `fade: {top: 32, bottom: 4}`: `its fade is too short: 6 px of the line show
  inside the band, the fade is 4 px tall there (stage px; fade.bottom of 6 or more covers it)`.
- With no row for the join: `camera locked PASS ...; warn: 1 plain cut(s) between two product surfaces (nb@21.36 ->
  q@31.15): a locked film joins a change of surface with a dissolve (seams.json type "dissolve")`.
- With the 5.2 row (`cut-the-curve` from `#camera` to `#camera-in`): the export stops with `notebook->question:
  cut-the-curve slides and fades the product screen (#camera, #camera-in) through the cut; with product_camera locked a
  footage join is a cut inside a run (technique "cut") or a dissolve (type "dissolve")`, and `camera locked` fails with
  `1 seam(s) scale or move the product screen through a cut`.

## First render: what to look at

The dissolve:

1. The frames at the start, the quarter, the middle and the three-quarter point of the window, and the frame on the
   cut. No frame is darker or lighter than both of its sides, and the mean brightness moves by the same amount from
   frame to frame. `python gates/shot_edges_gate.py --luma out/<film>.mp4` lists every cut, short shot, pop, step and
   dip of the film, and exits 0 whatever it lists: it is a listing to read, not a verdict (`shot-hygiene.md`).
2. The last frame of the window against the frame on the cut: the second layer lies exactly on the first, with no
   shift of a pixel and no change of size. Text of both pictures is sharp in every frame of the window.
3. A frame inside the window rendered from a cold seek against the same frame of a stepped run (`seek parity`), and two
   whole renders byte for byte.
4. The marker is gone before the window opens, and so is everything the scene draws above the lane.
5. An incoming seq holds its first frame, or runs when its `play.at` lies before the shot; an incoming page stands on
   its `y0` inside its chrome, with its own fade.
6. A card that leaves: the product screen is already under it in the first frame of the window. A card that arrives: it
   is drawn, in its first state, from the first frame of the window.

The page fade:

1. At every scroll stop, the strip against the page: no band lighter or darker than the page, and no edge where the
   strip ends. On a dark page the clip needs its `bg`.
2. The line the edge cuts fades out; the first whole line under the strip still reads.
3. While the page leaves its top the strip grows with it; nothing appears in one frame. The same at the end of the page.
4. The strip stays inside the band, off the product's own header and side rail, and over the markers.
5. `edges clean` lists the faded edges under `page fades measured`.

## What this does not do

- It does not judge the look. The rows read numbers: the window, the layers' opacities as written, the height and the
  colour of the fade against the source picture. The film's own pixels inside a window are read by `shot edges` and
  `luma steps`.
- `luma steps` holds the frames of a dissolve against its two ends. A dim that stays between the levels of the two
  ends is not seen, so step through the window on the first render (item 1 of the list above).
- The fade has one colour for the whole strip. A band whose ground changes across its width (a grey side column inside
  the scrolling page) shows the strip over the other colour.
- There is no fade on a left or right edge, and none on a still or a seq.
- The footage layer is known by its template ids. A scene that names the lane's wrapper differently is not seen by
  the lint or by `camera locked`.
- `box`, `row` and `tag` highlights keep out of a window only when the scene hands the lane its windows.

Selftest: `node lib/seams.js --selftest` (109 checks; a 5.2.6 ledger hashed over 886 frames, the four film templates),
`node lib/footage.js --selftest` (114 checks; the lane's writes over a 796-frame legacy edit match the 5.2.6 hash, and
the first layer is written the same with and without a dissolve), `node lib/camera.js --selftest` (100 policy checks),
`python gates/edge_gate.py --selftest` (85 cases), `python gates/camera_policy_gate.py --selftest` (92 cases),
`python tools/camera_from_events.py --selftest` (63 checks; the proposal for a film with no policy matches the 5.2.6
hash). No browser. Measured on the build laptop: 1 s or less for each node selftest and for the proposal tool, 3 to
7 s for the camera policy gate, 5 to 15 s for the edge gate, more while the machine is busy.
