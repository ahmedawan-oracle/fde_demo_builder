# Capability labels - quiet plates on measured blank areas (v5.3)

A capability label names what the product screen is showing: a kicker in capitals and one short line on a dark
plate. It sits on a part of the frame that shows nothing, it fades in and out, and it is gone before the picture
changes. Three pieces do the work: `OVL.plate` draws it, `tools/blank_areas.py` finds where it may sit, and the QA
row `overlay on blank` reads the film's own pixels under it. Code: `lib/overlays.js`, `tools/blank_areas.py`,
`gates/overlay_gate.py`. Every example below is fictional (Acme Console).

Next to this page: the locked product screen a plate sits on is in `product-camera.md`; which labels a film
carries at all is a decision of the brief (`story-structure.md`) that `claims-and-wording.md` checks; the other
overlays are in `captions-and-overlays.md`.

## When a label helps

- The narration names a capability and the screen alone does not say which part of it the viewer is looking at.
  The label says it in the words the audience uses for it.
- One label per shot. A label restates what the screen shows; a figure in it is a claim like any other
  (`claims.json`).
- The copy is two short parts. The kicker is the capability in two to four words (`GOVERNED DATA`). The line is
  what this screen shows of it (`One answer from the notebook the team trusts`). Take the words from the take:
  when the page says "notebook", the line says "notebook".
- Neither part wraps. A kicker of 27 capitals makes the plate about 350 stage px wide; a blank margin is often
  narrower. Shorten the copy until it fits; do not shrink it.
- The line has nine words at most and is not a sentence the narration speaks word for word: the `text budget` row
  fails a printed copy of a spoken sentence of eight words or more and warns on a longer string.
- A label over the product is not a lower third. `OVL.lowerThird` and `OVL.callout` sit at fixed anchors and are
  held to the action-safe box; on a product shot use a plate on a blank area instead.

## The plate (`OVL.plate`)

```js
OVL.plate($('#ovl'), t, { id: 'cap-governed', t0: wt('answer', 'regions') - 0.2, dur: 4.5,
                          kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts',
                          anchor: 'auto' });
```

Call it on every frame, like the other overlays; it hides itself outside its window. It returns
`{visible, rect, el, window, fit}`; pass `rect` to the caption lane's `avoid` list when the lane is burned in.

| Key | Meaning |
|---|---|
| `id` | names the element and the blank area it uses |
| `t0`, `dur` or `t1` | when it is up, in film seconds (`dur` 4.0 when neither is given) |
| `kicker`, `text` | the two parts of the copy; a plate with no `kicker` is one line |
| `anchor` | `'auto'` (the default): the rectangle `blank_areas.py` recorded for this `id`. `[x, y, w, h]`: a blank rectangle given by hand. `[x, y]`: a point that one corner of the plate sits on. Stage px (1280 x 720) |
| `area` | with `anchor: 'auto'`, the id of another record (two labels that use one place, one after the other) |
| `align` | the corner it is placed against: `bl` (the default), `br` (the default of a tag), `tl`, `tr` |
| `maxw` | the widest it may be, stage px. Never wider than its rectangle; 0.44 of the stage (563 px) on a point |
| `style` | `'plate'` or `'tag'` |
| `accent` | the colour of the edge and the kicker (the skin's `--gold` when not given) |
| `guards` | `[[t0, t1], ...]` windows in which it must not show (see Timing) |

Measured tokens, at 1080p and on the 1280 x 720 stage:

| Part | 1080p | Stage | Note |
|---|---|---|---|
| kicker | 24 px, weight 600, capitals, tracking 0.12 em | 16 px | the label floor; it never wraps |
| line | 30 px, weight 600 | 20 px | stepped down 1 px at a time to 27 px (18 stage px, the body floor) when `maxw` asks for it; never under it |
| accent edge | 4 px, on the left | 2.7 px | |
| padding | 15 / 26 / 17 / 28 px (top, right, bottom, left), 6 px between kicker and line | 10 / 17.3 / 11.3 / 18.7 px, 4 px | |
| plate | 104 px high with a kicker, radius 6 px, ground at 0.93 | 69.5 px, radius 4 px | a 1 px inner line in the ink colour at 0.2 |
| tag | 24 px capitals, tracking 0.10 em, padding 9 / 16 px, ground at 0.82 | 16 px; 31.2 px high | one line, a 1 px border, no edge |

Colours come from the skin when the page has one: the ground is the darker of `--paper` and `--ink`, the text the
lighter, the edge and the kicker `--gold`. So the plate is dark on a light skin too. On the ten shipped skins the
line reads at 13:1 or better against the plate and the gold kicker at 4.8:1 or better on nine; a kicker colour
under 4.5:1 is replaced by the text colour (the tenth skin, where the gold reads at 3.1:1). Without a skin the
plate is `#0C1A28`, white and `#E8C874`.

`style: 'tag'` is for a data label that stays up for a whole beat (`Fictional company · synthetic data`): one line
in a bordered box, placed by its bottom-right corner.

### Timing

- Opacity only: in over 0.35 s, out over 0.30 s. The box does not move, so what lies under it is one question for
  its whole time on screen.
- A plate keeps out of every guard window. It ends 0.03 s before a seam or a dissolve that opens while it is up and
  starts 0.03 s after one that covers its start. Left with under 0.8 s, it is not shown.
- The guards are `spec.guards`, else `OVL.setGuards([[t0, t1], ...])`, else the seam ledger (`SEAM.windows()`).
  A dissolve the scene draws without the ledger has to be handed over with `OVL.setGuards`.
- A tag is not cut back. It may ride through a join and a camera move. It has to sit on a blank area whenever the
  picture is at rest and all through a camera move; while a seam or a dissolve slides the picture under it, it is
  not read.
- Give a plate at least 2 s. The gate warns under that.
- A fade is picture change like any other. Inside a declared hold window the `hold still` row measures it, so
  bring a plate up before the hold begins, or leave the hold off a shot that carries one late.

### What it reports

A plate that cannot be placed is not drawn: `anchor: 'auto'` with no rectangle on record, an anchor that is neither
a rectangle nor a point, a rectangle with no size, no `t0`. The preview's console says why, once per plate. A plate
that is wider or taller than its rectangle is drawn and marked `fit: false`. Both, and every plate's window and
box, are in `OVL.windows()` for the gate:

```json
{"kind": "plate", "id": "cap-governed", "t0": 36.78, "t1": 41.28, "style": "plate", "anchor": "auto",
 "area": [184, 392, 1080, 236], "rect": [186, 556.5, 457.4, 69.5], "textPx": 20, "fit": true, "shown": true}
```

## Finding a blank area (`tools/blank_areas.py`)

```
python tools/blank_areas.py out/Acme_Monday_Film_DRAFT_v1.mp4 --t0 36.8 --t1 41.3 \
       --for "GOVERNED DATA|One answer from the notebook the team trusts" --id cap-governed --write
```

It reads what is on screen inside the window and nothing outside it: the frame at `--t0`, one frame every 0.25 s
after it (`--step`) and the frame at `--t1`. So a window that ends at a cut does not see the next shot, and one
that starts on a cut does not miss the first frame. It marks every pixel that is ink in any frame read and lists
the largest rectangles that stay clear, in stage px and in the input's own px.

**Ink** is a luma step of more than 8 levels (of 255) between two neighbouring pixels, read at the size the film is
delivered. Measured on a drawn 1920 x 1080 product screen, as a PNG, a JPEG at quality 90 and H.264 at crf 14 to 23:

| On the screen | Largest step | Ink |
|---|---|---|
| a flat panel, an empty band | 0 | no |
| a soft drop shadow | 1 to 3 | no |
| the edge of a row band 6 levels off its page | 5 | no |
| the border of a panel 11 levels off its page, a 1 px hairline that faint | 10 to 13 | for the finder (8); for the gate (12) only when the encode sharpens it |
| a 1 px hairline `#E5E7EB` on white | 23 to 24 | yes |
| 13 px text in `#D1D5DB` on white | 43 to 48 | yes |
| 13 px text in `#9CA3AF`, in dark grey | 93 to 101, 191 to 196 | yes |

The finder is the stricter of the two readings on purpose: a mark between 8 and 12 levels is avoided when the area
is chosen and is not a failure afterwards.

Ink is then grown by `--margin` (8 stage px), a band of `--edge` (16 stage px) along the frame border is left out,
and the search returns every maximal clear rectangle of at least `--min` (240 x 76 stage px), largest first.
`--avoid x,y,w,h` (stage px, repeatable) leaves a rectangle out as if it were ink: the caption lane of a film that
burns its captions in, when the input is a clip that does not show them.

| Input | `--t0` / `--t1` are | Use it when |
|---|---|---|
| the film, or a span of it, rendered without the plate | film seconds | the page scrolls, the shot is staged, the camera moves, captions are burned in: the film is what the viewer sees |
| a take (the recording) | recording seconds | the clip is cut from it 1:1 and fills the frame |
| a clip folder `broll/<clip>` | seconds at `--fps` (30) from its first frame | a still or a seq that is the whole recorded screen (the locked camera) |
| one image | none | a single frame |

A clip frame only matches the frame of the film when the clip fills it. An input that is not 16:9 (a stitched
`page.jpg`) is measured on a 1280 px wide copy and the output says its rectangles are not in the frame of the film.

The window is in the input's own seconds. One that runs past the end of the input is read up to its end, and the
output says so; one that starts after the end is an error (exit 2). That is also what a window in film seconds does
on a clip folder of several frames. A folder with one frame, a still, is that frame for any window. A recording at
a variable frame rate, which holds a still picture as one long frame, is read as it plays: the frame on screen at
each time, looked for up to 10 s before the window.

Something on screen for less than a step, between two frames read, can be missed; `--step 0.0333` reads every
frame of a 30 fps input (at most 240 frames a run: a longer window is read at a wider step). A 6 s window of a
1080p film is 24 frames and took 3.5 s on a busy laptop; one image 0.7 s.

`--for "KICKER|line"` asks `lib/overlays.js` for the estimated box of that plate, lists only rectangles that hold
it and says so. The estimate adds up mean advances per glyph class; against Segoe UI Semibold, Segoe UI Bold and
Arial Bold on 13 Latin labels it was between 6.8 % under and 8.7 % over. A full-width glyph (kana, Han, Hangul)
is counted as one em. The browser measures the real box, so leave some room around a line that fits by a few pixels.

`--id NAME --write` records one rectangle (`--pick 2` for the second; a number that is not listed is an error and
nothing is recorded) in `blank_areas.json` and writes `scenes/blank_areas_data.js`, which the scene loads before
it draws:

```html
<script src="blank_areas_data.js"></script>
```

```json
{"areas": {"cap-governed": {"rect": [184, 392, 1080, 236], "source": "out/Acme_Monday_Film_DRAFT_v1.mp4",
                            "t0": 36.8, "t1": 41.3, "frames": 18, "thr": 8, "margin": 8}}}
```

Both files hold no date and no path outside the project, so writing them twice gives the same bytes.
`python tools/blank_areas.py --sync` rewrites the scene file after `blank_areas.json` was edited by hand, and
`export_timeline.js` writes it again from `blank_areas.json` on every build (an empty object when the project has
no record; a record that cannot be read stops the export).
`--sheet out/qa/blank/cap-governed.png` saves the first frame with the ink tinted and the rectangles outlined;
look at it before recording a rectangle. Without `--write` nothing in the project is touched.

What the finder does not know: a white card on a white page is one flat area to it (its shadow is not ink), and a
film that already carries the plate shows the plate as ink. Measure a render without the plate, or the clip.

## The gate row (`overlay on blank`)

The overlay pass of `gates/overlay_gate.py` already seeks the scene in Chrome. When the scene has plates, a second
pass opens it at 1.5 x (the delivered size), hides every plate and the caption lane after each seek, and saves the
box of each plate plus a 5 px margin (`out/qa/platebg/`). The row then checks, per plate:

| Check | A plate fails when |
|---|---|
| on blank | more than 0.1 % of the picture under it is ink in any frame read (ink here is a step of more than 12 levels). The frames read: one frame inside each end of its window; every 0.5 s between (24 frames for a plate of up to 12 s; a longer window, a tag for a whole act, once a second); one frame before and one after every cut; one frame before a seam or dissolve window opens and one after it closes; one frame after a scroll step, a streamed answer, a typed line or a played clip ends. Nothing is read inside a seam or dissolve window: the picture is in motion there by design |
| camera | a footage shot's camera changes scale by more than 0.003 or shifts 0.5 px or more against the pose it had when the plate came up (the samples of `out/camera_curves.json`) |
| joins | it is up inside a seam window of the ledger or a dissolve declared in `qa.json` `shot_edges.dissolves` (0.02 s of touch is allowed) |
| frame edge | it is closer than 16 stage px to the frame edge. Plates are not held to the action-safe box: a blank area is often a margin |
| fit | it is wider or taller than the rectangle it was given |
| shown | it is never drawn: no rectangle on record, no clear time, a broken anchor |

A tag is exempt from the camera and the join checks; the picture under it is read at rest and through a camera
move, not while a seam slides it. A plate up for under 2 s is a `warn:`. Plates still may not overlap another
overlay or enter the credit footer (`overlays safe`).

How much ink the limit is: under a plate of 457 x 70 stage px, the word "OK" in 13 px text is 0.19 % of the
picture read, one 22-character line 1.4 %, one hairline 2.5 %, a flat page 0.

On a 3D picture that `lib/filmback.js` develops, the film grain itself is ink where the picture under the plate
is brighter than about luma 63 of 255 at the default grain of 0.11 (69 at 0.10, 77 at 0.09); the finder, which
reads at 8 levels, offers such an area only below about 42, 46 and 51 (`real-footage-and-3d.md`, section 6).

The row passes with `not configured - skipped` when no authored scene file calls `OVL.plate`, with or without a
browser. A scene that calls it and has no plate to draw (an empty `FILM.plates`) passes with a note. With plates
and no measurement it fails. A film with footage shots and a plate needs `out/camera_curves.json` (the build
writes it); a film with tags only, or with no footage, does not.

What the row cannot see: whether the label is true, and whether it is needed. It measures plates only: a lower
third or a callout over a product shot is not held to the blank rule, and neither is the caption lane. A
burned-in caption lies on a blank part of a product screen too, or its phase is `drop` in `scenes/captions.json`
(`captions-and-overlays.md`); that is the author's check. The row's thresholds were set on drawn screens,
not on a rendered film. Something that crosses under a plate between two frames read and is gone again can be
missed: within half a second under a plate, within a second under a tag that is up for longer than 12 s. Without
numpy and Pillow the row passes with `skipped, warn:` and says how many plates it did not check.

## The labels a film may carry, and the Draft mark

What a film labels on screen is a decision recorded in the brief and written to `film.json` `labels`: the
synthetic-data tag, a tag on a rebuilt interface, a time-lapse tag, the Draft mark and the small print on the
close. None has a default, and the row `labels policy` holds the film to what was answered
(`claims-and-wording.md`, `story-structure.md`). A data tag over a product shot is drawn as a plate of style `tag`
(above). A card can carry the tag itself: the one data tag of the sample film stands on its opening card.

The Draft mark is drawn by the scene, not stamped by the build. The scene template carries a small "Draft" tag in
the top right corner (`#draftTag`) and shows it for the whole film while `film.json` says `"labels": {"draft":
true}` and `"status"` is not `"approved"`. Both keys reach the page through `scenes/film_cfg_data.js`
(`window.FILM_CFG`), which `export_timeline.js` writes from `film.json`; the build prints one WARN when such a
film's scene does not load that file. The mark is the same in every frame, so it needs no clock.

A film whose picture carries the mark is not delivered. Every build records whether the scene drew the mark on
the picture: in its take (`draft_mark` in `out/takes.jsonl`) and, the moment a render ends, in a receipt beside
the picture (`out/seg_<name>.render.json`), so a build that stops after the render still leaves the mark on
record. A build that renders nothing (`--skip-render`) keeps the value on record for the picture it reuses.
`tools/deliver.py` refuses a film whose newest take says the mark was drawn, and a cut-down made from it, whatever
`film.json` says by then: a status changed by hand does not take the mark out of the picture, and neither does a
later take that records nothing about it; a new render does. While `film.json` still asks for the mark
(`labels.draft` true and the status not approved) the film is not delivered, whatever is on record. With no record
at all (a film rendered before the build kept one) `film.json` alone decides. `tools/export.py` refuses nothing:
when the record says the mark was drawn, every preset prints `warn: this export carries the Draft mark; export
again after the approved render` and its record carries `"draft_mark": true` (`media-ledger-and-export.md`). The
status is read trimmed and in lower case, so `"Approved"` is approved for the scene, the build, the delivery tool,
the export, the QA row `labels policy` and the narration check alike. The order is:

1. review the draft with the mark on it;
2. get the owner's approval and set `"status": "approved"` in `film.json`;
3. render and check the film once more (`python build_film.py`, not `--skip-render`): the mark is then not drawn;
4. deliver (`public-release-check.md`).

`deliver.py` reads the record, not the frames. A film that answers `"draft": false` carries no mark; with a
`delivery` block its file name says DRAFT until it is delivered.

## Worked example (fictional Acme film)

The sample film declares no plate (its row reads `the scene calls OVL.plate, but no plate was registered in the
frames read`), and its one data tag stands on the opening card. This example adds one plate to it: in the film
template a plate is one entry of `FILM.plates` in `scenes/shots.js`, which the scene hands to `OVL.plate`. The
answer card of Acme Console has settled by 36.4 s. The page between the card and the composer is empty.

```
python tools/blank_areas.py out/Acme_Monday_Film_DRAFT_v1.mp4 --t0 36.8 --t1 41.3 \
       --for "GOVERNED DATA|One answer from the notebook the team trusts" --id cap-governed --write
blank areas  out/Acme_Monday_Film_DRAFT_v1.mp4  36.80-41.30 s, 18 frame(s) at 1920 x 1080; ink is a step over 8 levels; 8 stage px clear of ink, 16 from the frame edge
  plate for "GOVERNED DATA|One answer from the notebook the team trusts": about 457 x 70 stage px (an estimate; the browser measures the real box)
  1  stage [184, 392, 1080, 236]   input px [276, 588, 1620, 354]   27.7 % of the frame   holds the plate
  recorded 'cap-governed' = [184, 392, 1080, 236] -> blank_areas.json, scenes/blank_areas_data.js   (OVL.plate({id: 'cap-governed', anchor: 'auto', ...}))
```

The scene draws the plate from the second word of the answer, when the card is being read:

```js
OVL.plate($('#ovl'), t, { id: 'cap-governed', t0: wt('answer', 'regions') - 0.2, dur: 4.5,
                          kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts', anchor: 'auto' });
```

```
  overlay on blank   PASS  1 plate(s) and 0 tag(s) on blank areas for their whole time (10 frames read; most ink under one 0.00 % of its box), clear of camera moves and seams
```

The same plate put by hand on a point of the empty chat (`anchor: [356, 358]`) and brought up at 35.0 s, before
the answer card arrives there:
`plate 'cap-governed' covers ink at 38.97 s: 24.15 % of the picture under it (at most 0.10 %; in 8 of the 11 frames read)`.
A plate asked for from 38.0 s to the end of the shot at 42.3 s and drawn with `guards: []`:
`plate 'cap-governed' is up inside the dissolve answer->close (41.81-42.31 s): end it before the join or start it after`.
Left to the seam ledger, that plate ends by itself at 41.78 s and the row passes.

## qa.json

```json
{ "overlay_blank": { "max_ink": 0.001, "thr": 12, "margin": 5, "step": 0.5, "max_samples": 24, "max_gap": 1.0,
                     "edge_px": 16, "min_read": 2.0, "scale_tol": 0.003, "shift_px": 0.5,
                     "allow": [ { "id": "cap-governed", "reason": "the owner asked for the label over the watermark" } ] } }
```

All optional; the values shown are the defaults. `max_samples` is the number of frames read under one plate at the
0.5 s step; a window too long for it is still read every `max_gap` seconds, so a tag that is up for 60 s is read
about 60 times (`"max_gap": 0` lets `max_samples` cap every window). An allowed plate is not judged and is listed
in the row with its reason (a sentence: at least 8 characters, with a letter). A value that is not a number fails
the row with its name.

Selftest: `node lib/overlays.js --selftest` (47 plate checks; the 5.2.6 overlays draw the same writes over a
361-frame sweep, by hash), `python tools/blank_areas.py --selftest` (50 checks on drawn screens, an encoded film, a
variable-rate recording, an image, a clip folder and the command line; 6 to 28 s, depending on the load),
`python gates/overlay_gate.py --selftest` (66 checks on stand-in measurements and drawn crops; a film with no plate
gets the five 5.2.6 rows unchanged). No browser.
