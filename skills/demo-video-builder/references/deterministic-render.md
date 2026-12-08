# Deterministic render + narration as the clock (v5)

## The narration is the clock

1. Write the whole film's narration as one sequential SCENE in `vo_script.py` (phases back to back).
2. `python gen_vo_multivoice.py` renders it with edge-tts **WordBoundary** timestamps and writes
   `scenes/timing_<name>.js` (browser) + `scenes/timing_<name>_data.js` (node) + `vo/<name>_phases.json`.
   v5.3: before any line is sent the generator runs the narration check (`narration_lint.py`; a project whose
   `qa.json` has a `narration` block is refused on a failing finding), and a line whose take is already in place
   is not sent again (`narration-writing.md`, `takes-and-revoice.md`). The track `vo_<name>.mp3` is replaced only
   when the new mix differs from it, so a run that changes nothing leaves the file and its time as they were.
3. Every event in the film is a spoken word: `wt('nb', 'counts')` = the moment "counts" is said in phase
   `nb`. Change a line, regenerate, and every cut, scroll and highlight (on an establish-push film, every push
   too) moves with it. Once the picture is cut,
   `python tools/revoice.py <scene> --hold` re-voices only the changed line and keeps every start
   (`takes-and-revoice.md`). In a project that keeps a media ledger its last line names the next step, `python
   tools/ledger.py adopt`: the track changed, and its ledger record is stale until then.
4. `node check_cues.js …` exits 1 when a cue silently falls back to its phase start (a typo, or a
   word edge-tts tokenised differently — hyphenated phrases arrive as one token, "Three" can come back
   as "free", acronyms may split into letters). `python build_film.py` runs it in its preflight and refuses
   on a finding for a film with `product_camera` and for a `--variant` build; on a film without the key, run
   it by hand.

`pad` (lead-in before each phase) and `pause` (silence after a phrase) shape the rhythm without touching
the text.

## The scene contract

A scene is one HTML page with one pure function `frame(t)` of the film clock:

- `?render` in the URL → `body.pre` hides the stage until the first seek (no flash of unstyled frame 0).
- `window.__seek(t)` → full reset, draw t, return a Promise that resolves when every image is decoded.
- `window.__step(t)` → draw t sequentially (keeps caches), return the decode Promise.
- `window.__total` → film length.
- No `Date.now()`, no CSS animations, no transitions: everything is computed from `t`.

## Rendering

```bash
node render_frames.js scenes/film.html out/seg_film.mp4 54.356 30 96 3   # Acme sample: seconds, fps, JPEG q, workers
```

Frame-by-frame, never real-time: each of N workers seeks once, then steps frame by frame, screenshots
(JPEG q96 at DPR 1.5 → 1920x1080) and pipes into its own ffmpeg (libx264 crf 17, CFR). Chunks are
joined losslessly. No dropped frames, no timing jitter, identical output every run, and frame 0 is
film time 0 (so audio offsets need no head-trim).

Needs `puppeteer` (bundled Chromium, `PUPPETEER_EXECUTABLE_PATH`, or a system Chrome). Known limit, as on
5.2.6: the renderer, the canary probe and the receipts probe open the scene by a `file://` address built from its
path, so a project folder whose name holds `#` or `%` may not open.

**Colour (v5.3).** Every encode writes BT.709 matrix, primaries and transfer, limited range, 8-bit 4:2:0, with
the four tags on the frames and on the encoder: `bt709/bt709/bt709/tv`. The renderer carries the policy of
`tools/colour.py` as one line of data (`python tools/colour.py twin` prints it), and every later encode of the
build (the credit stamp, the exports, a pilot, a cut list) asks the same helper. Through 5.2.6 a 1080p film
carried the SD matrix tag with primaries and transfer untagged; this is corrected for every film, also one with
no v5.3 key. The encoder runs on 4 threads, because libx264 writes different bytes for a different thread
count; `FILM_ENCODE_THREADS` (1 to 64) changes the count for one machine, and the bytes with it.
`RENDER_COLOUR=5.2.6` gives the 5.2.6 encoder command word for word, for a byte comparison with an older
render only: the film it writes fails `colour tags`. A picture rendered before the policy is not reused:
`python build_film.py --skip-render` stops on it with one line, `REFUSING: out/seg_<name>.mp4 was rendered
before the colour policy (...). Render it again: drop --skip-render.` → `delivery-colour.md`.

**Three flags (v5.3).** Without them the frames, the chunks and the seeks are the ones 5.2.6 rendered.

| flag | what it does |
|---|---|
| `--from <s> --to <s>` | renders only that stretch of the film clock, snapped to frames. The workers split the stretch, every chunk opens with a cold seek at its absolute film time, and the output's timestamps start at zero. A frame of a range is the frame a full render gives at that index |
| `--hashes <file>` (or `RENDER_HASHES=1`, which writes `<out>.frames.json`) | writes the md5 of every captured frame, so two renders can be compared frame by frame before any encoder touched the picture. `build_film.py` passes `--hashes out/seg_<name>.frames.json` on every full render (about 35 bytes a frame; no frame changes) |
| `--plan` | prints the plan as one JSON line (frames, range, chunks, encoder arguments) and exits. No browser |

While it runs the renderer writes its `.partN.mp4` files and one `concat_parts.txt` into the folder of its
output. The list has the same name for every output, so two renders must not write into one folder at the same
moment (`tools/span.py` gives each span a working folder of its own).

## Rendering a changed stretch (v5.3)

A change to one beat does not need a render of the whole film to be looked at.

```bash
python tools/span.py render --beat 04              # or --range 12.4,18.6, or --shots 3-4
python tools/span.py render --beat 04 --patch      # and put it into the previous take, for review
python tools/review_sheets.py                      # the finished film on a beat sheet, cut strips and a phone sheet
```

- **A span** is the frames of one range (plus 1.0 s of handles on both sides), rendered with `--from` and `--to`
  and given the sound of that range. It goes to `out/spans/` with its record and its capture hashes. The plan
  step of the build and the scene lint run for the whole film first, as in a build.
- **A patch** is the previous picture, the new range, and the previous picture again, with the sound of the
  whole film. Before anything is joined the tool checks two things. Colour: the previous take and the span are
  both on the delivery colour policy, so a part made under other encoder arguments is never joined to a new
  one. Guard: the handle frames on both sides of the range, rendered from the new scene, match the previous
  take's.
  `--guard exact` (the default) compares capture hash with capture hash and needs the previous take's list,
  which every v5.3 build writes; `--guard measured` compares decoded pictures for a take that has no list, and
  the record says "measured". With `--patch` the range is widened to the cuts around it, so both joins sit on a
  cut.
- **Both are review material.** A span carries no credit; a span and a patch are marked in their container
  (`fde-review-only`) and in a record beside them, and `tools/export.py`, `qa_film.py`, `tools/deliver.py` and
  `tools/release_check.py` refuse them. The film that ships is always one full `python build_film.py`.

Ranges, the sound of a span, the guard's limits and the review sheets → `span-render-and-review-sheets.md`.

## Software GL (v5)

Chrome is launched on the software rasteriser by default (`--use-gl=angle --use-angle=swiftshader
--enable-unsafe-swiftshader --disable-gpu`), so WebGL2 scenes (`lib/shaders.js`, `lib/title3d.js`) render the
same bytes on every machine. Measured 2026-10-02: a DOM shot in 80 ms (157 ms through the GPU process),
120/120 frames identical across two three-worker renders, hardware vs software frames different on every
frame — never mix the two paths in one film. `RENDER_GL=hardware` opts out for previews. Compositor-sync flags
(`--run-all-compositor-stages-before-draw --disable-checker-imaging --disable-threaded-animation
--disable-image-animation-resync`) are on by default so nested scaled layers (a staged lane, an arriving PiP)
are not captured mid re-raster; `RENDER_COMPOSITOR_SYNC=0` disables them. Every declared `@font-face` is
loaded and the first frame is captured until two captures agree (max 8 × 250 ms) — local fonts paint up to
~1 s late. The receipt (`{out, frames, fps, workers, chrome, gl, gl_renderer, errors, wall_s}`) records the GL
path, and the build copies `gl` and `gl_renderer` into the take ledger, so two renders can be shown to have
used the same rasteriser (no gate compares them; the canary compares pixels); v5.3 adds `range` (a ranged
render), `hashes` (the file of capture hashes) and `colour` (`{policy, threads}`: `bt709-tv/1` and the encoder thread count, which
the build copies into the take ledger). Scenes with a 3D title render with one worker; a scene with a 3D world
(`lib/world3d.js`) renders with one worker or builds the world on the first frame of its beat
(`real-footage-and-3d.md`).
GSAP scenes mount every timeline through `MOTION.block`; the ticker never runs (`motion-and-typography.md`).

## Capture settle, exact CFR and what used to break them (verified 2026-10-02)

The determinism verifier rendered the Acme sample as it then was (36.6 s, 1099 frames) twice with three workers
while the machine was busy and found **98 frames** that differed: a receipt pill still drawn one frame past
its exit, the glyph edges of a scrolling page, and a frosted panel's text rasterised at a different scale for
the panel's whole life. Three mechanisms, three rules — all in the renderer and the libs now:

- **Two animation frames after every step, before the capture.** `__step(t)` resolves when the DOM writes and
  image decodes are done, not when the compositor has committed and *activated* them, so an immediate
  screenshot can still show the previous frame's tiles. `render_frames.js` awaits
  `requestAnimationFrame(() => requestAnimationFrame(r))` between the step and `page.screenshot` (≈ 2 × 16 ms a
  frame). Measured under load: tail 30.9–31.6 s 2/22 differing frames → 0/22 with the wait; the whole film
  98/1099 → 46/1099 (the remainder was the panel below). The canary's probe waits the same way.
- **Never `will-change` in a scene or a lib.** A promoted layer whose transform changes rasters its content at a
  scale the compositor picks from how that transform has been changing, so a cold seek and a stepped run — or two
  renders under load — raster the same glyphs differently. Measured: the `lib/glass.js` panel settling .96 → 1
  with `will-change: transform, opacity` differed on 46/76 frames run to run; without it 0/76. Removed from
  glass.js, depth.js, light.js and annotate.js; `lint_scene.py` `will_change_layer` (error) refuses it in scenes
  and in `lib/*.js`. Blur, backdrop-filter and canvases are composited anyway — nothing in a `frame(t)` scene
  needs a hint. Same reason `force3D: false` is set on every GSAP tween.
- **The concat list states each part's `duration`.** Without it the concat demuxer offsets the next part by the
  mp4 header's millisecond-rounded duration (100 frames → 3.333 s, five ticks short at timescale 15360): pts
  3.333008, 3.366341 …, `avg_frame_rate 460800/15359`, and ffmpeg's `psnr` filter mis-pairs frames across the
  seam. `render_frames.js` writes `duration (i1 − i0)/FPS` under every `file` line: `avg_frame_rate 30/1`,
  duration exact, pixels identical to the previous encode.

With all three: two 3-worker renders of that sample running **concurrently** → **0/1099** differing frames
(`ffmpeg -f framemd5`), 275 s wall each (the unfixed sequential renders took 504–555 s under the same load).
The v5.3 sample (54.37 s, 1631 frames) holds to it: four builds in a row with three workers, made while other
work ran on the machine, gave the same film byte for byte and the same 1631 capture hashes.

Also measured and kept as rules:

- **Staging scales the lane with `transform: scale(k)`** (`#clipWrap` inside `STAGE.mount`; staging belongs to
  an establish-push film or a film with no `product_camera` key, and `camera locked` fails a staged shot on a
  locked film). Do not switch to
  CSS `zoom`: geometry matches, but whole worker chunks differ run to run (18/54 frames, PSNR 37.7) because a
  zoomed lane rasters at a per-page scale. With `transform` the staged mini scene rendered 0/54 twice, with the
  compositor-sync flags on and off.
- **`gsap.set()` is a no-op under the paused clock.** The global timeline never ticks, so a zero-duration tween
  without `immediateRender` never renders (probe: the inline style still empty 600 ms and two rAFs later).
  Inside a block use `tl.set`; outside use `MOTION.set`, which writes at once. The live case was `typo.js`
  slam / heroWord pivoting about 50 % 50 % instead of 50 % 60 % / 50 % 70 %.
- **`MOTION.onSeek(fn)` is the per-frame hook.** GSAP suppresses `onUpdate` when a timeline is set by time, so a
  lib that must run code each frame (cursor, HUD) registers here instead of wrapping `MOTION.seek`.
- **One GL texture per picture, not per element.** `GL.texture` caches an `<img>` by `currentSrc`: the footage
  lane's `<img>` changes `src` every frame of a seq clip and keeps its size, so a per-element cache showed
  whichever frame the worker happened to upload first (chunk-boundary dependent).
- **`framemd5` of a 1-worker and a 3-worker render legitimately differ** (x264 chunk boundaries); compare
  decoded frames (`ffmpeg -i a.mp4 -i b.mp4 -lavfi psnr`) or run the canary. Two renders with the *same* worker
  count must match byte for byte.
- **Proof recipe.** Render twice with 3 workers *while the machine is busy* (or start both renders at once) and
  diff `ffmpeg -f framemd5`; a quiet machine hides compositor races. v5.3: two renders can also be compared
  capture for capture, before the encoder: `--hashes` on both, then `python tools/span.py hashes a.frames.json
  b.frames.json`. It compares the frames the two lists share, so a range can be held against a full render; a
  differing frame that opens a chunk in only one of the two renders (a cold seek there, a step in the other) is
  listed apart as `cold`. Known limit, older than 5.3: a caption lane that is lifted (to clear an overlay, or to
  lie on a blank part of a product screen) can be captured with a difference of up to three levels on a few
  dozen pixels of a single frame, right after a word changes state, from one render to the next. Seen on four
  builds of one film with a lifted lane: the encoded films had the same bytes, and the capture list of one
  build differed from the others on 2 of 1631 frames. The code that lifts the lane is the 5.2.6 code; 5.3 shows
  the difference because every build now records the hash of every capture. `gates/canary.py` samples 5–8
  frames and snaps each requested time to the exact frame (`round(t·fps)/fps`, csv at six decimals) — a
  3-decimal snap seeked 0.33 ms off the frame the stepped path ends on and reported a 43 dB phantom "seek
  parity" failure on a gliding title.
- Inside a cut-the-curve window two overlapping opacity ramps can differ cold vs stepped by ≤ 14 grey levels on
  the entering glyphs (PSNR 45, no pixel > 24): Chrome partial raster, not scene state. The canary's *invisible*
  verdict covers it; a chunk boundary inside such a window is still byte-stable run to run.
