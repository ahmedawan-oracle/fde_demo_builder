# Lint, determinism and the pre-render loop (v5)

A v3 film is one HTML scene whose only input is the clock `t`. Everything the seek cannot drive — a CSS
transition, `Date.now()`, a rAF outside the preview loop, `Math.random()`, state that advances per call, a
`will-change` hint that lets the compositor pick a raster scale from history — makes the three-worker render
differ chunk to chunk and makes stills lie. Before `build_film.py` spends ten
minutes rendering, five cheap tools say whether it will be worth it.

```
python tools/doctor.py                                   # 1  environment: ffmpeg, node, Chrome, fonts, disk
python gates/lint_scene.py scenes/film.html --project .  # 2  static scan (ms): determinism, css, media, fonts…
node   tools/audit_text.js scenes/film.html --contrast   # 3  runtime text layout + WCAG AA at the shot times
python gates/canary.py scenes/film.html                  # 4  render-determinism canary (~25 s)
python gates/snapshot.py scenes/film.html [--update]     # 5  golden frames per shot + diff sheet
```

Rule of thumb: on any failure run doctor → lint → check, in that order.

## 1  doctor.py — pre-flight

`python tools/doctor.py [--project .] [--fast] [--offline] [--json]`. Checks python ≥ 3.10 and pip modules,
ffmpeg/ffprobe (found AND start within 5 s, major ≥ 6, libx264 + aac, filters loudnorm · sidechaincompress ·
alimiter · acrossover · lut3d · psnr · colorspace · setparams), node ≥ 18, where `puppeteer` resolves from,
Chrome (same resolution order as `render_frames.js`, then a real headless launch through puppeteer), edge-tts
(warn-only), credit font, scene fonts, disk ≥ 2048 MB at `out/` and `%TEMP%` (< 1024 MB fails), memory
≥ 2048 MB, UNC/synced project path, `recording.mp4` decodable. `--json` always exits 0 and redacts the home
directory — gate on `.ok`. Exit `3221225595` / `0xC0000409` from a bundled chrome-headless-shell is
STATUS_STACK_BUFFER_OVERRUN: set `PUPPETEER_EXECUTABLE_PATH` to the system Chrome.

Rows added in v5.3:

| row | what it says | level |
|---|---|---|
| `ffmpeg build` | names the ffmpeg build the encode numbers were measured on (`tools/colour.py`) | WARN on another major version |
| `ffmpeg b-roll filters` | the filters camera footage needs: bwdif, framerate, setparams, waveform, vectorscope, histogram, xstack (`tools/ingest.py`, `grade.py scopes`) | WARN when one is missing |
| `voice check` | only with a `qa.json` `voice_check` block: the speech recogniser is installed and a local model folder is set. A model is never downloaded; a tiny or a base model is named as one that lists what it hears and does not fail `voice heard`; `voice sync` is judged with any model | WARN |
| `disk budget` | what this film's next build writes against the free space (`tools/clean.py --estimate`), with what `clean.py` can give back → `disk-and-cleanup.md` | FAIL when short (full doctor only; the build's own disk step is a warning) |
| `footage sources` | only for a project with a working copy made by `tools/ingest.py`: `ingest.py check` reads every source from its container | WARN |

`python tools/doctor.py --selftest` runs these rows on a throwaway project with ffmpeg's answers canned; it starts
no program and needs no network.

## 2  lint_scene.py — what the lint refuses

`python gates/lint_scene.py <scene.html> [more] [--project .] [--profile v3|v2] [--strict | --strict=all] [--tweens] [--json] [--verbose]`
Exit 1 on errors; `--strict` also on the 5.2.6 warnings, `--strict=all` on the v5.3 warnings too; info hidden
unless `--verbose`. JS comments and string literals are stripped before matching (a displayed snippet
containing `Math.random` is inert); CSS comments are stripped before the font scan (a `}` inside one truncates
an `@font-face` block). `--profile v2` downgrades the seekability rules to info because b-roll scenes use
transitions and `__start()` by design. `--rules` lists the v5.3 rules, one line each; `--seek-proof` and
`--prove-dir` are described under "The v5.3 rules" below. The codes in the table are the lint's own; each row
says what the rule reports.

| group | code (severity) | fix hint |
|---|---|---|
| determinism | `clock_or_random_in_scene` (E) `Math.random(` `Date.now(` zero-arg `new Date()` `performance.now(` `crypto.getRandomValues(` | derive from `t`; seeded noise; `new Date(fixed)` is fine |
| | `wall_clock_scheduler` (E) setTimeout / setInterval / rAF outside `if (!RENDER)` or `function loop()` | only the preview branch schedules |
| | `fetch_mid_render` (E) · `missing_render_contract` (E) · `scene_over_line_limit` (W > 300 lines) · `seeded_random_helper` (I) a seeded random helper is defined: the same seed gives the same frames | load assets via tags / the footage lane; copy the contract block from the template |
| css | `transition_declared_in_css` (E) · `css_animation_present` (E, incl. `@keyframes`) | `G.rmp / EZ / EIO / fadeInOut` inside `frame(t)` |
| | `missing_opaque_stage_background` (E) html/body not opaque → white flash pre-seek | `html,body{background:#082A34}` |
| | `whole_frame_cover_at_load` (E; info when the script drives the id) | author `opacity:0`, raise it in `frame(t)` |
| | `transform_set_twice` (W) · `layout_property_motion` (W width/height in frame(); I otherwise) | the script owns the whole transform; prefer translate/scale |
| media | `video_or_audio_tag_in_scene` (E) · `img_loading_lazy` (E) · `example_url_in_scene` (E) · `remote_ref` (E) · `base64_media` (E a/v; W image > 50 KB or < 15 unique chars) · `media_driven_by_script` (E) · `media_load_switched_off` (W) · `crossorigin_attr` (W) · `img_without_decode` (W) | extracted JPEG frames via `lib/footage.js`; every asset local; push `img.decode()` into the pending list |
| fonts | `font_family_unresolved` (E) no @font-face, not on this machine, no resolvable fallback · `font_family_system_only` (W) · `font_fallback_in_use` (W) · `font_family_unverified` (W) no @font-face and `tools/fonts_localize.py` is not there to check the OS fonts · `font_face_remote_src` (E) · `font_source_installed_only` (I) | `tools/fonts_localize.py`, or `src: local('Exact Name')` |
| markup | `style_tags_do_not_pair` / `script_tags_do_not_pair` (E) · `comment_shows_as_text` (E) · `tag_left_open` (E) · `media_tag_self_closed` (E) · `html_dir_attribute` (E) · `root_css_zoom` (E) · `js_syntax_error` (E, `node --check`) · `z_index_below_zero` · `id_starts_with_digit` · `stage_size_differs_from_capture` · `css_brace_balance` (W) | five-minute regex checks for the blank-frame bugs |
| perf | `heavy_overlay_count` (W ≥ 25 blur/backdrop-filter/radial-gradient/clip-path) · `large_image_asset` (W > 3840×4320; seq frames > 1920×1080) | flatten decorative layers; source at most 2× delivery |
| project | `asset_file_not_found` (E) every CLIPS file on disk, bed/sfx, scripts · `shot_clip_unknown` (E) · `timing_total_mismatch` (E) | `extract_clips.py`, `gen_vo_multivoice.py` |
| motion (v5) | `timeline_autoplay` (E) `gsap.to/from/set` on the global timeline, `gsap.ticker.add`, `repeat: -1`, `tl.play()/.resume()`, a rAF outside the preview branch · `third_party_library` (I) gsap / three / d3-delaunay loaded from `node_modules` by relative path are known and left unlinted (a relative `import()` of three is allowed; any `http(s)` import or `<script src>` stays `remote_ref`) · `third_party_runtime` (E) any other script from `node_modules`: a second animation runtime brings its own scheduler · `sync_push_in_frame` (E) `window.__sync.push` inside `frame()`, `__seek` or `__step` | drive every timeline through `MOTION.block`; `npm i gsap three d3-delaunay`; publish sync points once, at mount |
| gl (v5) | `gl_context_owner` (E) `getContext('webgl')` or `('webgl2')` outside `lib/shaders.js`, `lib/title3d.js`, `lib/reel.js`, `lib/world3d.js` and `lib/filmback.js` (one GL owner per scene) · `finishing_on_footage` (E) a `GL.pass` or `GL.chain` whose texture is the footage lane (`#clipImg`, `#pageImg`, `#clipWrap`, `lane.*`, `FOOT.*`, `data-footage`); v5.3: also a `FILMBACK.create` whose host or source is the lane · `gl_transition_over_footage` (E) a `GL.cutTransition` over the footage lane longer than 0.5 s, stated or by the effect's default (lightLeak 0.7, iris 0.6) · `dynamic_import` (E) `import()` of something that is not a string literal, or of an `http(s)` URL | the sanctioned `GL.*` calls need no allowance; transitions over footage only inside a `type: gl` seam row; the film back develops a 3D world, never footage; a relative `node_modules` path in `import()` is fine |
| draw-on (v5) | `dash_nonscaling_stroke` (E) a `stroke-dashoffset` draw-on in a file that also sets `vector-effect: non-scaling-stroke` | drop `non-scaling-stroke` on every path that draws on: the dash is measured in user units and the draw stops part-way otherwise |
| layers (v5) | `will_change_layer` (E) `will-change:` in CSS or `.style.willChange =` in JS, in the scene or in `lib/*.js` (node_modules excluded) | delete it — a promoted layer rasters at a scale the compositor picks from its transform history, so a cold seek and a stepped run (or two renders under load) raster the glyphs differently (measured: glass panel 46/76 frames, title line 43 dB, annotate circle composited as `WillChangeTransform`); blur, backdrop-filter and canvases are composited anyway |

Generic families (`serif`, `sans-serif`, `monospace`, `system-ui`, `ui-*`, `-apple-system`, …) and
`inherit/initial/unset/revert` are never flagged; `var(--x)` tokens are skipped; Google Fonts `<link>` /
`@import` families count as declared (and are themselves a `remote_ref`). Tall stitched pages are legitimate:
`large_image_asset` warns, never blocks. `--selftest` lints a bundled bad/good pair (every code in the pair's
manifest must fire; the good scene must be error-free; exactly four live non-deterministic calls, string and
comment ignored).

### The v5.3 rules (warnings)

Twenty-seven rules were added in 5.3; `python gates/lint_scene.py --rules` lists them. Each is a warning, so a
film that passed 5.2.6 still passes: `--strict` and `"lint_strict": true` fail on the 5.2.6 warnings only,
`--strict=all` and `"lint_strict": "all"` on these too. One line is waived by a comment on that line or the line
above: `lint-allow:`, the rule's code (several with commas), then a reason if you want one
(`// lint-allow: draw_on_end_cap the card is hidden until the draw`). A 5.2.6 error cannot be waived. The rules
read text: a time that is computed, or a value held in a variable, is not judged.

| group | code | what it reports | fix |
|---|---|---|---|
| shader | `shader_pow_signed_base` | `pow()` of a subtraction that nothing keeps at or above zero: `pow(1.0 - max(dot(n, v), 0.0), 3.0)` (the `max` bounds one side only), `pow((x - c) * 2.4, 2.0)` | `clamp(dot(n, v), 0.0, 1.0)`; write a square as `d * d` |
| | `shader_root_log_domain` | `sqrt` of such a subtraction; `inversesqrt` or `log` of a length, a dot product, a unit-range value or a uniform with no floor | `sqrt(max(…, 0.0))`, `log(max(…, 1e-6))` |
| | `shader_trig_unclamped` | `acos` or `asin` of anything but `clamp(…, -1.0, 1.0)` | clamp the argument |
| | `shader_normalize_zero` | `normalize` of a zero vector, or of an offset from a screen coordinate (`normalize(uv - 0.5)` has no answer at one pixel) | `v / max(length(v), 1e-6)` |
| | `shader_divide_unfloored` | division by `length(…)`, `dot(…)`, the `sqrt` of one, or a uniform. Not reported: a floor, a guard in the same statement (`l > 1e-4 ? d / l : vec2(0.0)`), a uniform that carries the canvas size (one word of its name is res, resolution, aspect, size, texel, pixel, viewport or dims, as in `uRes` and `texelSize` but not `uProgress`; or it is used with `gl_FragCoord`) | `/ max(…, 1e-6)` |
| | `shader_smoothstep_edges` | `smoothstep` with literal edges that are equal or reversed, or the same edge twice | `1.0 - smoothstep(lo, hi, x)` for a falling ramp |
| | `shader_mod_zero` | `mod` by a literal zero or by an unfloored uniform | `mod(x, max(…, 1e-6))` |
| draw-on | `draw_on_end_cap` | a round- or square-capped stroke whose dash and gap equal its length and whose hidden offset equals the dash: the cap shows as a dot before the draw. Read from attribute objects, `style` and `setAttribute` calls, CSS rules, and shapes written as markup | give the dash a gap of the path plus two cap pads and a hidden offset of the path plus one pad (what `lib/charts.js` does on a film with a camera policy), hide the stroke until its draw starts, or use a butt cap while drawing |
| timeline | `tl_overlap_same_property` | a tween still running, by 0.25 s at most, when a later one starts on the same target and property | start the later one when the earlier ends |
| | `tl_set_inside_tween` | a zero-duration write inside a running tween of the same property | move the write to the end of the tween |
| | `tl_relative_overlap` | a relative value (`'+=40'`) while another tween writes the property | write the end value |
| | `tl_repeat_reads_start_again` | `repeatRefresh` with a relative or random value | explicit values, or compute the cycle from `t` |
| | `tl_hidden_end_no_opacity` | a `fromTo` whose from-values hide the target and whose to-values never bring it back | name the property in the to-values |
| | `tl_zero_time_hide` | an initial hide written as a zero-duration `set` at time 0 (not rendered on the first visit to time 0) | author the hidden state in CSS or with `MOTION.set` at build |
| | `tl_unstable_baseline` | a `from` / `fromTo` without `immediateRender: false` after another tween of the property; a `to()` or `from()` that starts while another tween is still writing | `immediateRender: false`; `fromTo` with explicit values after the other tween ends |
| | `tl_repeat_count` | a negative or fractional `repeat`; repeats that run past the end of their block | a whole count that fits the block |
| | `tl_child_visibility_order` | a child (a selector under its ancestor's) hidden at or after the moment the ancestor appears | author the child hidden |
| | `tl_layout_read_in_callback` | a layout read (`getBoundingClientRect`, `offsetWidth`, …) inside `onUpdate`, `onStart`, `onComplete` or `tl.call`: a callback never runs under `MOTION.seek` | measure once at build; draw per frame from `MOTION.onSeek` |
| | `tl_library_before_load` | `gsap.` or `MOTION.` used in a script above the tag that loads it; `lib/motion.js` above gsap; `async` or `defer` on a kit script | document order |
| scene | `random_uuid` | `crypto.randomUUID()`, `nanoid()`, `uuidv4()` | write the id or derive it from an index |
| | `server_root_path` | `src`, `href` or `url()` that starts with `/`, which a `file:` page resolves from the drive root | a path relative to the file |
| | `stylesheet_url_unresolved` | a `url()` in a linked stylesheet that is not found from that stylesheet's folder | move the asset or correct the path |
| | `footage_slot_exceeds_source` | a seq shot more than 0.1 s longer than its frames last at its rate, with no `play.loop` and no `hold` (read from `out/timeline.json`) | when the last frame is a settled screen that is meant to hold, write the `hold` the hint names on the shot; else end the shot with the source, slow the rate or loop a settled stretch |
| | `transform_3d_oversize` | a 3D transform on an element larger than four stages | a smaller element or wrapper |
| | `selector_matches_style_text` | `[style*=…]` in CSS or in `querySelector` | a class, an id or a `data-` attribute |
| | `window_never_visible` | `start` / `end` or `t0` / `t1` literals that end at or before their start (authored files); a shot whose `t1 <= t0` | swap the times or remove the entry |
| | `world_one_worker` | an authored file calls `WORLD3D.create(` and film.json `workers` is above 1 or absent (the build then renders with 3): every worker page builds its own world and GL context | `"workers": 1`, or build the world on the first frame of its beat and waive the line: `// lint-allow: world_one_worker` (`real-footage-and-3d.md`) |

The two shot findings (`footage_slot_exceeds_source`, and `window_never_visible` on a shot) point at the shot's own
line in `scenes/shots.js` when that file writes its shots in the timeline's order, so a `lint-allow` comment on
that line waives one shot; otherwise they point at `out/timeline.json`.

How the timeline rules were measured: gsap 3.15 on a paused timeline, set with `totalTime(t, true)` as
`MOTION.seek` does, three ways: a cold seek, stepping every frame from zero, a jump back from the end. A
relative value that starts while another tween writes the property ended at 90 after a cold seek and at 88.6
after stepping, and a timeline callback never ran. `python gates/lint_scene.py --seek-proof` repeats this for 13 cases under Node (no browser; it needs gsap in the
project's `node_modules`, or `--gsap <gsap.js>`) and checks that the pass over the mounted tweens agrees with the
static one. Two tweens that meet on one instant do not overlap: the four rules that read an overlap
(`tl_overlap_same_property`, `tl_set_inside_tween`, `tl_relative_overlap` and the mid-flight case of
`tl_unstable_baseline`) read one under a millionth of a second as none, and the in-browser pass rounds each start
and duration to four decimals before the rules read them.

`--tweens` (qa.json `"lint_tweens": true`) adds one pass in a page that reads every mounted tween with its real
times and runs the same rules; it needs puppeteer. The report ends with a line naming the linked files it did
not lint: libraries from `node_modules`, generated data, module imports, and linked stylesheets, which are read
for these rules only (JSON key `unread`). A `<script type="x-shader/...">` block is read as a shader and is not
parsed as JavaScript. `KIT.load()` on an upper-case library namespace is a loader, not a media control, unless
the same script (one .js file, or one inline script of a scene) uses that name as a media element (`VID.src = …`, `VID.play()`) or binds it to an element with
`new Audio`, `createElement`, `querySelector`, `querySelectorAll` or `getElementById`. `--prove-dir` renders
three frames in a browser to show whether `dir` on `<html>` still goes black.

## 3  fonts_localize.py — the same fonts on every machine

Fonts are the usual reason a render "shifts by a pixel between machines": a teammate's Mac has no Georgia,
title lines re-wrap, a caption breaks on a different word.
`python tools/fonts_localize.py scenes/film.html [--out scenes/fonts] [--local] [--dry-run] [--offline]`
reads every family the scene uses, finds the undeclared ones in the OS folders (Windows `%WINDIR%/Fonts` +
`%LOCALAPPDATA%/Microsoft/Windows/Fonts`, macOS `/Library/Fonts` + `/System/Library/Fonts(+/Supplemental)`,
Linux `~/.fonts`, `~/.local/share/fonts`, `/usr/share/fonts`, depth ≤ 2; family read from the font's name
table), picks the regular weight plus the weights/italics the CSS asks for (woff2 > otf > ttf > woff > ttc,
5 MB per-family cap), copies them to `scenes/fonts/`, writes `scenes/fonts.css` and inserts
`<link rel="stylesheet" href="fonts.css">` after the last `<style>`. Remote Google Fonts are downloaded and
rewritten. **Licences:** the tool writes into *your* project only. Never commit Segoe UI / Helvetica Neue /
Arial files to a public repo — use `--local` (`src: local('Exact Name')`) or an OFL family. The shipped
example keeps OS fonts through `src: local()` faces: on a machine that has them it lints with no error and no
warning, and `--verbose` lists the faces as info (`font_source_installed_only`).

## 4  canary.py — the three seek paths must agree

`render_frames.js` splits the film across W workers: worker k **cold**-seeks to `i0/FPS`, worker k−1
**steps** up to `i0−1`. Any state kept across frames shows up as a seam exactly there. The canary renders
a handful of frames three ways (cold #1, cold #2, stepped from `t − 1 s`) and compares decoded pixels:

- **determinism** = cold #1 == cold #2 (run-to-run); **seek parity** = cold == stepped (seek order).
- Default times: every chunk boundary `round(k·N/W)/fps`, first cut + 0.4 s, 0.5 s, END − 0.05 s (≤ 8).
- Verdict: byte-identical, or *invisible* — no pixel moved more than the cut threshold (|Δgray| > 24) AND
  PSNR ≥ 60 dB. Measured on an earlier Acme sample, which had a lower third: Chrome promotes the fading lower
  third to its own compositor layer after a few stepped frames and moves **one** pixel by 21 levels (85.8 dB;
  68.7 dB with `--disable-gpu`). On the v5.3 sample every sampled time reads identical on all three paths.
  A real seam (the per-call odometer in `--selftest`) sits near 32 dB with 0.13 % of pixels changed.
- `--cross-machine` relaxes to PSNR ≥ 40 dB (below that a frame difference starts to be visible). The probe
  runs on the same GL path as the render — software GL by default (`RENDER_GL=hardware` opts both out). The
  canary compares pixels and does not read the GL path: the render receipt records `gl` and the `gl_renderer`
  string, the build copies both into the take ledger (`out/takes.jsonl`; `python tools/takes.py list` prints
  `gl`), and two renders of one film should carry the same pair. Software GL measured 2026-10-02: WebGL2
  present, a DOM shot in 80 ms vs 157 ms through the GPU process, 120/120 frames identical across three-worker
  renders; hardware vs software frames differ on every frame, so a film is rendered on one path.
- Seek parity is judged on PNG captures, never on encoded video: `framemd5` of separately encoded x264 chunks
  differs by codec noise (~53 dB) even when the DOM is identical. The gate opens a fresh page for each time. For
  GSAP / canvas scenes the same was measured once inside ONE page, a test no shipped tool repeats: step every
  frame, then jump to the same frames in reverse and shuffled order. On that earlier sample 14 times visited in
  scrambled order in one page (0.5 … 36.567, one inside the GL seam) equalled the cold frames at every time.
- **Every requested time snaps to the exact frame** — `snap(t) = round(t·fps)/fps`, handed to the probe at six
  decimals. The cold probe seeks to that value and the stepped probe ends on it; they must be the same instant.
  A 3-decimal snap (7.833 for frame 235 = 7.8333…) moved a gliding title by 0.33 ms and reported a 43 dB
  "seek parity" failure on a scene whose two paths agree to the byte.
- On a mismatch: `out/canary/diff_*.png` (|a−b| × 8) and the changed-pixel % with the first offending t.
- **A probe that crashes is not a seam (v5.3).** A probe whose browser goes away (a protocol error such as
  `Target closed`), that does not start, that times out or whose output cannot be read is run once more. When the
  second run gives a result the canary goes on with it and prints `canary: a probe was run again: ...`. When it
  fails again the canary gives no verdict, prints `canary: a probe crashed twice: <error>` and `canary: no seam
  was found: ...`, and exits with code 3 (0 the paths agree, 1 a seam or a page error, 2 usage). `build_film.py`
  then stops with `REFUSING: the determinism canary could not run: a probe crashed twice (see the lines above).
  No seam was found; start the build again.` Exit code 1 is a seam, and the build's seam message is unchanged.
  As QA rows, `determinism` and `seek parity` both fail with the same sentence; `--json` carries
  `"probe_crashed": true`. A lasting cause (node or the browser driver missing) is also reported as a probe that
  crashed twice; the build runs `tools/doctor.py` first, which names what is missing.

The probe mirrors `render_frames.js` exactly: Chrome's determinism flags (`--font-render-hinting=none
--disable-lcd-text --force-color-profile=srgb --disable-background-timer-throttling
--disable-renderer-backgrounding`) plus the software-GL and compositor-sync flags; every declared `@font-face`
loaded explicitly after `document.fonts.ready` (`src: local()` faces settle up to ~1 s later); the cold frame
re-seeked and captured until two consecutive captures are byte-identical (max 8 × 250 ms — a late glyph paint is
a warm-up, not a seam); the decode Promise that `__seek/__step` return awaited; layout forced; then **two
animation frames** before the shot so the compositor has committed and activated the last step. The canary
samples 5–8 frames, so it is the smoke test; the proof is two full 3-worker renders of the film made while the
machine is busy (or started together) with an empty `framemd5` diff — on the v5.3 Acme sample four builds in
a row gave the same 1631-frame film byte for byte (`deterministic-render.md`). Since v5.3 two renders can also
be compared capture for capture, before the encoder, with `--hashes` and `python tools/span.py hashes` (the
same page, with the known limit of a lifted caption lane).

`python gates/canary.py --selftest` renders three scenes: one that agrees three ways, one with per-call state
that must fail seek parity, and (v5.3) the seven seek-edge cases of the lint in one scene, each in its own cell,
at 0 s, 1 s and 2 s. It needs Chrome and puppeteer; the third part also needs gsap in reach (`node_modules` or
`NODE_PATH`) and is skipped with a note without it. `python gates/canary.py --selftest --standin` runs the rows
on a crashed probe alone (a probe that fails once, one that fails twice, a seam), with a stand-in for the probe
and no browser; the full selftest runs them first.

## 5  snapshot.py — golden frames per shot

Captures title (`FILM.openEnd/2`), each shot `t0 + 1 s`, close (`FILM.close + 0.5`), explicit `--at` times
and the readable tail `END − max(0.05 s, 3 % · END)` (seeking to the exact end renders blank). Saved as
960×540 JPEG q85 in `out/snapshots/` with `contact.jpg` (cols = min(4, ⌈√n⌉)). With a `golden/` folder each
capture is compared: PASS when identical, changed-pixel % ≤ 1.0 or PSNR ≥ 40 dB; changed shots go into
`diff.jpg` as rows golden | current | |Δ| × 8. `--update` promotes the current set after review.

## 6  audit_text.js — text that leaves the frame

At the scene's own sample times (every shot `t0 + 0.4`, lower-third middles `acts.t0 + 2`, title, END − 0.5,
END − 0.05): `clipped_text` (overflow hidden and scroll − client > 2 px), `text_box_overflow` (2 px; vertical
max(2 px, 0.2 × font-size) when nothing clips), `stage_overflow`, `credit_zone` (y ≥ 600 during the last 4 s —
where `credit.py` stamps the mandatory line), `text_overlap`. Visible = not display:none, `checkVisibility`,
opacity chain ≥ 0.5. Held at ≥ 2 consecutive samples → error; one sample → info. `--contrast`: glyph paint
made transparent, one screenshot, paint restored first, median background inside the text box, WCAG AA
4.5:1 (3:1 for ≥ 24 px or ≥ 19 px bold) with a suggested colour nudged toward the passing side. Opt-outs:
`data-qa-ignore`, `data-qa-allow-overflow`, `data-qa-allow-overlap`, `data-qa-allow-contrast`.

## QA gates added (qa_film.py loads `gates/*.py`)

| gate | module | PASS | qa.json |
|---|---|---|---|
| `lint` | lint_scene | 0 errors on scene + lib/*.js + project assets; warnings of the v5.3 rules ride on the row as `warn:` | `lint_strict` (`true`, or `"all"` to fail on the v5.3 warnings too), `lint_profile`, `lint_tweens` |
| `text layout` | lint_scene | no text issue held ≥ 2 samples, no page error | `audit_text: false` skips |
| `contrast` | lint_scene | warning-only unless `"contrast": "error"` | `contrast` |
| `determinism` | canary | cold #1 == cold #2 at every time (identical, or ≥ 60 dB invisible), no probe error | `canary: {times, max_times, approach, cross_machine, enabled}` |
| `seek parity` | canary | cold == stepped (≥ 60 dB invisible) | same |
| `golden` | snapshot | every shot within threshold of golden/ (info when no golden/) | `snapshot: {golden, max_changed, psnr}` |

`lint_scene` and `canary` run in the picture profile and the full profile; `snapshot` in the full profile only.
Every row of every module, with its profile, is in `qa-gates.md`.

## Worked example (fictional Acme sample)

The two checks as the build's preflight runs them on the sample (54.37 s, three workers):

```
$ python gates/lint_scene.py scenes/film.html --project .
lint: linked files not linted: ../node_modules/gsap/dist/gsap.min.js (library); timing_film.js (generated data); ../broll/clips.js (generated data)
lint: 0 error(s), 0 warning(s)
$ python gates/canary.py scenes/film.html --dur 54.356 --workers 3 --fps 30
canary  chrome Chrome/154.0.8037.57  5 times: 18.13, 36.23, 12.97, 0.50, 54.30
  t= 18.13  run-to-run same  cold-vs-stepped same
  t= 36.23  run-to-run same  cold-vs-stepped same
  t= 12.97  run-to-run same  cold-vs-stepped same
  t=  0.50  run-to-run same  cold-vs-stepped same
  t= 54.30  run-to-run same  cold-vs-stepped same
determinism PASS | seek parity PASS -> out/canary
```

Selftest: `python gates/lint_scene.py --selftest` (a bad and a good scene, 32 fixtures over 24 of the v5.3 rules,
the project rules, the 5.2.6 scenes unchanged, the 3D world and its workers, the seven seek-edge scenes; 7 to
20 s), `python gates/lint_scene.py --seek-proof` (needs gsap), `python gates/canary.py --selftest` (needs Chrome
and puppeteer; `--selftest --standin` for its rows on a crashed probe, no browser, about 1 s),
`python tools/doctor.py --selftest`.
