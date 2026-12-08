# Real-pixel footage (v3)

Viewers trust a demo when the product on screen is the product — not a mock-up, not a re-typed answer.
v3 drives **the recording's own pixels** on the film clock: real scrolls, real typing, real motion. How the
screen is framed is the camera policy of `film.json` (section 3): a new film shows every recorded screen whole
and does not move it; an establish-push film starts each beat from the original full screen and pushes in once.
Tools: `film/extract_clips.py` (pixels)
and `film/lib/footage.js` (placement). Template: `film/film.example.html` + `film/shots.example.js`.

## 1. Map the recording first (shot log)

Scrub the capture at 1 fps and write `SHOTLOG.md` before touching code:

| Column | What to note |
|---|---|
| time range | where each screen lives, to 0.1 s |
| state | parked (nothing moves but the pointer) / scrolling / typing / loading / zoomed |
| scroll area | the rectangle that scrolls (`band` = x, y, w, h) vs the fixed chrome around it |
| baked zooms | where the presenter zoomed the recording itself (you'll need to invert them) |
| leaks | anything private (emails, tokens, other customers) and where it sits |
| on-screen claims | every number or statement the narration may cite, with its time |

## 2. Clip kinds

| Kind | Use it for | Key trick |
|---|---|---|
| `still` | a screen that doesn't change | `win:[t0,t1], n` = per-pixel **median** of n frames: text stays exact, the wandering pointer, caret blink and hover states vanish |
| `seq` | real motion (a send, a spinner, a chart drawing) | plays at 30 fps on the film clock: `play:{at, from, rate, loop:[a,b]}` |
| `page` | a long document the presenter scrolled | stitch the **parked scroll positions** into one tall page (`layers[].off` = doc y); later layers skip their top `trim` px so no half-clipped row sits on a seam |

A film that cuts between several recordings gives each clip its own `"file"`; long speed-ramped sequences can set
`"fps": 15` and `"width"` to keep the frame count and disk size sane; `--out DIR` writes somewhere other than `broll/`.

A clip that is camera footage, not the product recording, is marked `"broll": true` in `clips.json`, and its
window is taken from one take of its source. The mark decides how the clip is judged: with it `shot edges` fails
a change of picture inside the shot and footage that runs out before its slot ends; without it a change of
picture is only noted, the frozen check is in practice not run, and `edges clean` has only the picture itself to
tell footage from an interface (`shot-hygiene.md`). Its working copy, its grade and its record are in
`broll-ingest-and-grade.md` and `third-party-footage.md`.

`page` + `chrome` also saves the original full screen for each parked position (`chrome_k.jpg`). The film
draws the page inside the app's real chrome, and swaps the chrome as the scroll passes each position, so
the app's own state (table-of-contents highlight, scrollbar thumb) follows the scroll.

Baked-in zoom: measure two landmarks at 1.0x and zoomed, solve `x' = s·x + tx`, and give the layer
`unzoom: [s, tx, ty]`. Take chrome for that position from an unzoomed frame (`chrome.layers[k] = {"t": …}`),
because the inverted frame has empty edges.

## 3. Framing: the whole screen (locked), or the whole screen first and then one push (establish-push)

`film.json` `"product_camera"` says which (`product-camera.md`). A film with no key is framed as on 5.2.6.

**Locked, what a new film gets.** Every footage shot is the whole recorded screen at scale 1, from its first
frame to its last. Viewers see where they are for the whole beat.

- Extract the whole frame: `"crop": [0, 0, 1920, 1080]` on a still or a seq, and `"chrome": {}` on a page so it
  is drawn inside the app's own screen. A narrower crop, or a page without its chrome, is a part of the screen
  drawn larger than it was recorded, and the lint fails it (`locked crop`).
- Write the shot with no `s0` / `c0`, no `establish`, no `moves` and no `drift`. Each of them fails the lint by
  name, and `camera locked` reads the same from the camera samples after the render.
- Lead the eye with highlights on the product's own text (`window.HL`: `kind: 'mark'`, or `'line'` on a dark
  surface) and with the page's own scroll, written from anchors by `FOOT.withScroll(shot, stops)`. A scrolled
  page fades out at the edge of its band (`fade`, which `FOOT.withScroll` sets), so no line is sliced there
  (`joins-and-page-fades.md`).
- When the owner asks to see something closer, `allow_push: '<reason>'` on that shot permits one push; a film may
  carry two.

**Establish-push, the legacy policy, for a film that asks for it.** Every product beat **opens on the whole,
original screen** at 1.0x, holds ~0.9–1.6 s, then pushes into the region of interest (sine-in-out, 1.0–1.4 s).
One establish plus at most one more move per shot, no zoom in and back out, and only the first shot of a run
establishes (`camera runs`).

Write each shot in the view you think in (the page band, or a crop), then let `FOOT.fullscreen(SHOTS, VIEW)`
map it onto the full screen and add `establish: {hold, dur}`. Moves with `abs: true` are already in
full-screen coordinates (the whole screen is `{s: 1, c: [640, 360], abs: true}`; under `establish-push` a pull
back to it after a push fails as a scale reversal).

## 4. Typing that is real

If the presenter pasted or typed fast, uncover the **already-typed glyphs** word by word as the voice
speaks them (`reveal`). Measure the line and word ends with:

```bash
python extract_clips.py --word-ends recording.mp4 15.0 520 982 1500 1012
```

Voice the question **exactly as it appears on screen** so each spoken word maps to one on-screen word.
Then hand off to the real send frames with a `seam: true` seq shot (QA won't count it as a cut).

Streaming answers: `stream: {t0, dur, from, to}` lowers a curtain top-down over a finished answer.

## 5. Repaint vs mask vs leave alone

| Content | Default | Tool |
|---|---|---|
| Private data: emails, tokens, OCIDs, other customers' names, personal bookmarks | **mask** | `blur` fix |
| One name that must stay out of the whole film (a generic cut) | blur its letters only | `python tools/name_scrub.py --apply`, then extract again and `--verify`; the `name scan` row reads the finished film (`generic-cut.md`) |
| A baked-in pointer or tooltip on blank space | erase | `fill` fix with the sampled background |
| Demo-authored words you're renaming (headings, prose, TOC entries) | repaint | `word` fix: measures cap height (including antialiasing) and ink colour, redraws; `bg: "mode"` on highlighted rows |
| Real code, API names, tool labels | **leave as recorded** | never rewrite code; ask the owner before masking it |

Many reviewers want the real product untouched. Ask before masking anything that isn't private.

## 6. Checks before rendering

- `node check_cues.js scenes/timing_film_data.js scenes/shots.js scenes/film.html` → every `wt()` resolves. The
  build runs it itself for a film that has `product_camera`.
- Snapshot stills around every beat and look at them. Locked: the whole screen as the shot opens, with each
  marker up, and at every scroll stop. Establish-push: full screen → push → detail.
- A shot does not start or end on a loading line, a spinner or a blank frame, and no frame edge or scroll stop
  cuts a line of product text. The rows `shot edges` and `edges clean` check both on the finished film
  (`shot-hygiene.md`).
- A stretch where nothing happens. Locked: a held product screen may stand 6.5 s without a marker drawing or
  leaving, a scroll step or a narration line starting (`no long freeze`). Past that the remedy is real action:
  run the scroll, step the highlight, cut to real footage, or shorten the beat and its words. A slow push or a
  `drift` fails the lint (`locked move`, `locked drift`). Establish-push or no key: the limit is ~5 s; 5.2 added
  a slow push there (`drift`, or a 2–3 %/s move), and real action is the better remedy on those films too.
