# QA gates — the index (`qa_film.py` + `gates/*.py`)

`qa_film.py` judges the finished film. It prints its 14 built-in rows, then the rows of the gate modules the run
loads (a module is a file in `gates/` with `GATE_NAMES` and `run(ctx) → [(name, ok, detail)]`), and **CREDIT last —
it checks the configured presence or absence**. Every row prints PASS or FAIL. A warning is a PASS whose detail
says `warn:` (`WARN` in the older rows). A row whose input is not configured passes with `not configured -
skipped`; an input that is configured and missing fails. A gate that crashes is a failed gate, never a skipped
one. Measure a failing gate before loosening it.

This page lists every row the code has: 15 built in (CREDIT included) and 105 from 36 modules. For each it says
what fails it, what switches it on and which profile runs it.

## The scope of a run

```
python qa_film.py                                 # the full profile: every module in gates/
python qa_film.py --profile picture               # the 18 modules that judge the picture
python qa_film.py --profile words                 # the 4 modules that judge a wording change
python qa_film.py --only seam,"no long freeze"    # a scoped run of what it names
python qa_film.py --variant ja                    # a second-language cut listed in film.json "variants"
```

| scope | gate modules | last line | report |
|---|---|---|---|
| `full` (the default) | every module in `gates/`, in name order | `ALL GATES PASS  (0 failed)` or `FAILED: <rows>  (N failed)` | `out/qa_report.json` |
| `picture` | 18, in this order: `seam_gate`, `camera_policy_gate`, `motion_diag`, `hold_gate`, `look_gate`, `overlay_gate`, `lint_scene`, `canary`, `text_gate`, `chart_gate`, `reveal_gate`, `annotate_gate`, `skin_gate`, `highlight_gate`, `edge_gate`, `shot_edges_gate`, `labels_gate`, `colour_gate` | the same line with `  - profile picture, not the full run` at its end | `out/qa_report.json` with `"profile": "picture"` |
| `words` (v5.3) | 4: `narration_gate`, `claims_gate`, `labels_gate`, `text_gate`, for a wording change after the picture is locked | the same line with `  - profile words, not the full run` at its end | `out/qa_report.json` with `"profile": "words"` |
| `--only a,b` (v5.3) | the modules and rows it names | `scoped run - not a release verdict  (0 failed)`, or `FAILED: <rows>  (N failed)` and then `scoped run - not a release verdict` | `out/qa_report_scoped.json`; `out/qa_report.json` is left as it was |

- **Profile.** `--profile picture` and `--profile=picture` are the same, and qa.json `"profile"` sets the
  default. A bare `--profile` or an unknown name stops the run with exit 2 before anything is measured. A module
  of the profile that the project does not have is left out; the run prints `profile picture: N gate modules
  (...)`. The built-in rows and CREDIT run in every profile. The full profile finds its modules by listing
  `gates/`, and since v5.3 it takes the folder's name literally: on 5.2.6 a project folder with `[` and `]` in
  its name listed no module, ran no plug-in gate and still printed the all-pass line.
- **The verdict on a film is the full profile's.** `tools/deliver.py`, `tools/release_check.py` and
  `tools/cutdown.py` read `out/qa_report.json`: a report from another profile, for another file or older than
  the film stops a delivery, and the release check names it in its report. qa.json `"gates": [...]` replaces the
  module list of a profile run and the report still names the profile, so do not deliver a film on a list that
  leaves modules out.
- **`--only`** takes gate module names with or without `_gate` (`seam`, `seam_gate`), built-in row names, and
  the name of a row a module prints, which runs that whole module. Case does not count; a space, an underscore
  and a hyphen are the same (`no_long_freeze`). `--only=a,b`, `--only a,b`, `--only a b` and a repeated flag all
  work. An unknown or empty name stops with exit 2 and lists the names. The run prints `only <names>: scoped
  run - not a release verdict` first, exits 1 when a row fails, and runs CREDIT only when CREDIT is named.
- **`--variant LANG`** checks the film `<name>_<lang>` of film.json `"variants"` (or the `name` its entry
  gives) on the source film's picture: its script, its `vo/<name>_<lang>_*` files, and the output its entry
  names or `out/<name>_<lang>.mp4`. The other keys of the entry (`max_length_s`, `tail`) replace those of
  film.json, and each key of qa.json `"variants": {"<lang>": {...}}` replaces the top-level qa.json key of
  that name, for that run. QA makes
  neither the clock nor the scene of the variant: `python build_film.py --variant LANG` does. The run stops with
  one line when film.json has no such variant, its script or scene is missing, or `out/timeline.json` was
  exported for another film of the project. A variant run and a run on the source film write the same
  `out/qa_report.json` (the variant's carries `"variant": "<lang>"`), so run QA last on the film that is
  delivered next → `second-language.md`.
- **A span or a review patch** (`tools/span.py`) is refused before any row: `REFUSING: <file> is <why>. QA
  judges the film of one full render.` → `span-render-and-review-sheets.md`.
- **Exit codes:** 0 no row failed · 1 a row failed, or the run stopped with one line (a missing film, a refused
  file, a variant that cannot be checked) · 2 a wrong command line (an unknown profile, a bare `--profile`, an
  unknown or empty `--only`).

## Built in (every profile, in this order)

| row | fails when | switched on |
|---|---|---|
| `container` | the film is not 1920x1080 at 30 fps, constant frame rate | always |
| `duration` | the film is more than 0.1 s shorter than the narration clock, or longer than the clock plus the tail (3.6 s, or film.json `tail`) plus 0.5 s | always |
| `length cap` | v5.3: the film is longer than film.json `max_length_s` plus 0.05 s, or the key is not a positive number of seconds | film.json `max_length_s` |
| `open frame` | the frame at 0.45 s is black (mean luma 12 or less and deviation 6 or less). A film with film.json `"open": "poster"` gets this row from `poster_gate` instead, so every film prints one `open frame` row | always |
| `black frames` | a frame between 0.6 s and 0.6 s before the end, read every 0.5 s, is black (mean under 4, deviation under 2) | always |
| `cuts land` | across a scripted cut the picture changes less than 1 % of its pixels, or less than three times what it changed in the frames before the cut. Cuts the seam ledger owns are left to `seams move` | always |
| `blank after cut` | the frame 0.4 s after a cut is a flat, inkless plate (deviation under 6 levels, nothing darker than 180, mean over 235) | always |
| `no long freeze` | nothing moves for 5 s (qa.json `max_hold`), measured at 640x360 above a burned-in caption lane. v5.3: inside a product shot of a locked film a held screen may stand 6.5 s, and a highlight drawing or leaving, a scroll step or a narration line starting counts as life (a highlight or a scroll step only while its own shot is on screen); `max_hold` sets both numbers. Known limit: typed or streamed text on a card does not end a still stretch, because it changes too little of the frame (a half second is still when the 640x360 grey frame changes by under 0.25 level on average). A card with typing needs a change the row can see (a line, a panel or a marker arriving) at least every 5 s, or a shorter beat | always; the held-screen rule with film.json `"product_camera": "locked"` |
| `loudness` | integrated loudness outside −17 to −15 LUFS, or true peak above −1 dBTP | always |
| `required lines` | a phrase of qa.json `required_phrases` is not in the narration | always |
| `no over-claims` | a phrase of qa.json `banned_phrases` is in the narration or in the authored scene text (comments stripped) | always |
| `hygiene` | a pattern of qa.json `hygiene_patterns` matches the narration or the authored text | always |
| `claims traced` | a phrase listed in `claims.json` is not spoken word for word or has no source, or `claims.json` is missing. The other direction, every figure the film speaks or shows is listed, is `claims_gate` | always |
| `captions` | the `.srt` is missing, holds no cue, has cues out of order, or ends after the film. A caption config that drops every phase writes an `.srt` with no cue and fails here: one line stays on the rail | always |
| `CREDIT` | the credit line is not on the end screen; with film.json `"creator_credit": false`, the line is there although the film asked for none | always, last; in a scoped run only when named |

## Modules

"Switched on" says what makes a row judge the film. A row that is not switched on passes with `not configured -
skipped` (the older rows say `skipped` or name what is absent), so a project made before a key existed keeps its
verdict. `always` means every film. The `qa.json` a new film is scaffolded with carries the v5.3 blocks at their
defaults (`narration`, `edges`, `loading_terms`, `shot_edges`, `luma_steps`, `wordless_hold`, `claim_legible`,
`name_scan`), so those rows are on in a new film. It carries no `voice_check` block and no `never_on_screen` list.

### In the picture profile and the full profile (the picture profile's order)

| module → reference | row | fails when | switched on |
|---|---|---|---|
| `seam_gate` → joins-and-page-fades, motion-doctrine, gl-transitions | `seam ledger` | a ledger row's exit and entry do not share an axis and a signed direction; two consecutive seams reverse each other without a cause (click, chapter, impact); a cut does not resolve to a time inside the film; a `type: gl` row is not 0.1 to 0.5 s long, or a dissolve row not 0.3 to 0.8 s. WARN: more than 3 techniques, more than one reserved vector per act | a seam ledger (`out/timeline.json` `seams`, else `seams.json`) |
| | `seams move` | for a ledger row, the picture is not still moving in the last 0.1 s before the cut and already moving in the first 0.1 s after it, in the ledger's direction, or the cut frame is a blend of both sides. `type: gl` rows are measured in their window. Not judged: a row whose cut ends a held segment; v5.3: a `type: dissolve` row, which is listed and left to `shot edges` and `luma steps`. A `type: plain` row keeps only the test that the cut frame is one side | a seam ledger |
| | `seam flash` | a frame within 2 frames of a cut is more than 40 luma levels brighter than both neighbours, or above 235 while neither neighbour is. Brightening `gl` kinds are exempt | always |
| | `stage ground` | the authored scene declares no opaque background on `html`, `body` or `#stage` | always |
| | `idle wobble` | never; WARN for `Math.sin` or `Math.cos` of `t` driving a transform, `left` or `top` outside an element marked `data-diegetic` | always |
| `camera_policy_gate` → product-camera | `camera locked` | v5.3, on a locked film: a sample of a footage shot whose scale is outside 1 ± 0.003 or whose picture is shifted by 0.5 px or more; a staged shot or an entry accent; a clip that is a part of the screen drawn larger than it was recorded (a clip marked `"broll": true` may be cropped); more than two shots with `allow_push: '<reason>'` (a reason has 8 characters or more); a seam that scales or moves the footage layer through a cut (cut-the-curve, zoom-through, inverse zoom-through, combined, rack-focus, waterfall, or a shader that scales or moves the picture over a footage shot); a policy with no camera samples and no way to rebuild them. `warn:` for a plain cut between two product surfaces with no dissolve row on the join. On an establish-push film the row passes with a note | film.json `product_camera` |
| | `camera runs` | v5.3, what the camera lint found: more than one establish plus one move in a shot, a scale reversal inside a shot, a move on a shot under 3 s, a shot that establishes and is not the first of its run, a scroll still running at a cut. Every shot of an establish-push film; the allowed pushes of a locked one | film.json `product_camera` |
| `motion_diag` → camera-moves, motion-scans, palette-tones-and-speed-contrast | `motion traced` | a scripted camera move (over 1 px a frame) changes under 30 % of what it should; more than 4 % of change with no camera move, no scheduled motion and no cut within 0.15 s. WARN: a velocity jump over 3 times its neighbours away from a cut, a single-frame spike. Flags `--spikes`, `--pan-halves`, `--roster` | always |
| | `zoom budget` | the effective upsample of the recording in a shot is above 2.0 (qa.json `zoom_max`; WARN above 1.6), or a `pushToFit` target exceeds 88 % of the stage | always |
| | `seq quantized` | a real-motion (seq) clip does not show each source frame for exactly the output frames its rate asks for. WARN when every clip runs at one rate, except on a locked film (v5.3) | always |
| | `onion sheets` | a footage shot cannot be decoded into its sheet (`out/qa/motion_<shot>.png`: nine ghosts, a filmstrip, the scripted camera path) | always |
| `hold_gate` → hold-doctrine | `hold declared` | a `hold` outside 0.3 to 0.95; a recreated beat of STORYBOARD.md with no hold row (a written waiver, `hold: none (reason)`, is a WARN); a hold on a footage shot whose end is a vector seam or a match-cut row | always |
| | `hold still` | inside the hold window the picture changes by more than 1.0 % per 0.1 s. WARN when nothing moved before the hold. v5.3: a row whose end is the cut of a ledger dissolve is measured up to the moment the window opens; a card that arrives through a ledger dissolve (a dissolve row with an `entry` whose cut is the start of the card's hold row) has 'moved before the hold' measured from the moment that window opens; on a locked film a footage row in which nothing moved is noted as a held product screen, with no WARN | always |
| `look_gate` → looks-per-shot-type, motion-register | `look types` | a beat names a look that `design.md looks:` does not declare (the default looks apply without the block). v5.3: the block is read as written. A comment may follow `looks:` on its line, and a colour that is not quoted (`ground: #0b1b22`) belongs to its line; through 5.2.6 the comment hid the whole block and the colour cut its line, and the looks fell back to their defaults. A `#` after the closing brace of a look still starts a comment | always |
| | `look effects` | authored CSS, a `VFX` call or a `GL.pass` / `GL.chain` call puts a forbidden effect on a look's selectors, or a beat's `motion:` / `screen:` names one. A filter on the footage lane fails whatever the beat says; the incoming layer of a dissolve is footage too. v5.3: `mix-blend-mode: multiply` on a rule whose selector ends in `.hl.mark` (the marker highlight) is not a hit | always |
| | `look register` | v5.3: a device call in the authored scene files, or a shader row of the seam ledger, that the film's register forbids. `boardroom` forbids the showreel devices, slam and scramble titles, particle reveals, GL accents and all that `product` forbids; `product` forbids effects over footage; `showreel` allows the full kit. A block built in its long form (`BL.<block>.build(...)`, `.draw(...)`, `.calc(...)`) is the same device as the short call. qa.json `look_register.allow` names an exception with its reason | film.json `register` |
| `overlay_gate` → captions-and-overlays, text-fit-and-draw-on, capability-labels | `overlays safe` | the caption lane or a hero word outside title-safe (80 %); a lower third, callout or quote outside action-safe (90 %); visible text more than 8 px off the canvas (WARN up to 8 px); two visible overlays that intersect; anything in the credit footer during the last 4 s | always (needs the browser) |
| | `caption shape` | more than 6 words in a group (keynote 5), more than 2 lines, a line over 42 characters or wider than 92 % of the lane, under 0.5 s on screen, two groups visible at once. WARN under a 1.5 s median cadence; the median is taken over the groups the lane shows, so a film that drops phases is judged on what is left. Explicit qa.json limits apply when both caption keys are set. v5.3: a phrase cue of a script without spaces is one phrase, held to the character limit in display cells | a caption lane (`out/caption_groups.json`) |
| | `caption timing` | a caption word more than 80 ms from its narration word; a group window that does not envelop its words; SRT cues that differ from the shown groups | a caption lane |
| | `caption contrast` | the WCAG ratio between the lane ink and the real background under the glyphs is under 4.5 (3.0 for large bold text), or light ink sits over a background whose p95 luma is above 180. The row writes the luma it measured under each phase's captions to `out/caption_luma.json`, the file that film.json `captions.luma` hands to the lane for its ink. `build_film.py` probes the lane itself before the render when that file is absent and, since v5.3, again when a phase that draws burned-in captions has no entry in it; a phase the probe cannot measure (its captions are not on screen at the times the probe looks) is noted in `out/caption_probe_<name>.json` and asked for again only when its captions move; a luma file kept under another name is the author's own and is read as it is | a caption lane |
| | `hero scarcity` | more than 2 promoted words in the film, two visible together, or under 0.6 s between two | always |
| | `overlay on blank` | v5.3: a plate (`OVL.plate`) with ink under it at any sampled moment (more than 0.1 % of its box plus a 5 px margin); a plate that is up while the camera of a footage shot moves or inside a seam or dissolve window, closer than 16 px to the frame edge, larger than the blank rectangle it was given, or never shown. `warn:` for a plate up for under 2 s. A tag may ride through a camera move and a join | the scene draws an `OVL.plate` |
| `lint_scene` → lint-and-determinism, text-fit-and-draw-on | `lint` | the scene, its `lib/*.js` or the project assets give a lint error (the rule codes are in lint-and-determinism). qa.json `"lint_strict": true` also fails on the 5.2.6 warnings and `"all"` on the 27 warnings of the v5.3 pack, which otherwise ride on this row as `warn:`; `"lint_tweens": true` adds the in-browser tween pass | always |
| | `text layout` | a text issue (clipped, overflowing, off the stage, in the credit zone, overlapping) is held on two consecutive samples, or the page reports an error | always; qa.json `"audit_text": false` skips this row and the next |
| | `contrast` | only with qa.json `"contrast": "error"`: a visible text block under WCAG AA. Otherwise a warning | always |
| `canary` → lint-and-determinism, deterministic-render | `determinism` | two cold renders of the sampled frames differ visibly, by the test of the next row (the frames are, by default, the chunk boundaries of the render, the first cut, the title and the tail, at most `canary.max_times` of them), or the probe reports an error (a page error, a failed request, a cold frame that did not settle). v5.3: a probe whose browser goes away is run once more; when it fails again both rows FAIL with `canary: a probe crashed twice: <error>. No seam was found ...`, which is not a seam: run QA again. The gate compares pixels only: the GL path and the `gl_renderer` string of a render are in its receipt and in the take ledger, for a person to compare | always; qa.json `"canary": {"enabled": false}` switches both rows off |
| | `seek parity` | the probe reports an error, or a cold seek and a stepped run to the same frame differ visibly (a pixel moved more than 24 levels, or PSNR under 60 dB). Each time gets a fresh page; the two PNG captures are compared by the sha256 of their decoded pixels, and the probe waits two animation frames before each capture, as the renderer does | always |
| `text_gate` → brief-storyboard-review, narration-writing (also in the words profile) | `text budget` | a rendered string of 8 words or more is also spoken word for word. WARN for any rendered string over 9 words. A string listed in qa.json `text.exempt` is left out of both tests: that key is for typed input the narration also speaks, such as a question typed into a card word for word, with the reason in a `_note` beside it. v5.3: in an authored `.json` file (`scenes/captions.json`) a key that starts with an underscore (`_doc`) is a note, and neither the key nor its value is read | always |
| | `narration pace` | a phase is spoken above 3.4 words a second (WARN outside 1.8 to 3.0, and for a phase over 24 words). v5.3: a phase written without spaces is paced in characters a second (WARN outside 4.0 to 7.5, FAIL above 9.0); that FAIL needs film.json `product_camera` or `variants`, a variant under test, or qa.json `pace` `chars_warn` / `chars_fail`, and is a WARN otherwise | `vo/<name>_phases.json` |
| | `brief message` | the brief's `message` is empty; under 60 % of its content words are in the narration or the authored text; the brief gives a `honesty_line` and it is not spoken | `BRIEF.md` |
| | `design tokens` | a colour literal in authored CSS or JS is not in the declared palette, or a font family is not declared. WARN for radii, shadows and small type outside the declared levels | `design.md` |
| | `lazy defaults` | only the rows named in qa.json `css_fail`; otherwise WARN (a gradient ground on dark, gradient text, pure black or white, banned fonts, bouncy eases, clock-driven drift, type under the floor) | always |
| `chart_gate` → story-blocks | `chart claims` | a `claim:` or `total:` id in the authored files does not resolve in `claims.json` `values` | the scene loads `lib/charts.js` or names a `claim:` |
| | `chart figures` | a literal number or a label that reads as a figure inside a `CHART.*` call; a rendered figure that differs from its claim's value; v5.3: a race that does not show the rank changes it declares in `swaps`. `warn:` for a stroke pixel one frame before a line chart draws; `lib/charts.js` names the draw cue only on a film with a camera policy (film.json `product_camera`), so on a film without the key this part has nothing to judge | the same |
| | `chart source` | v5.3: `source: true` on a chart whose claim has no source; a count outside 1.2 to 1.6 s or without an emphasis; more than one note; an attribution line outside title-safe, or in the caption lane while a caption is up; with qa.json `"chart_source": "require"`, a chart with no attribution line; a scene whose mounted `lib/charts.js` is older than the chart keys it uses. `warn:` for a second accent series, a key for three series or fewer, figures counting together | a chart uses `source`, `heading`, `reference`, `emphasis`, `count`, `labels` or `swaps`, or qa.json has `chart_source` |
| `reveal_gate` → reveals | `reveal handover` | a reveal's `end` (a pull-back's `at`) is not on a footage shot boundary within 1 ms, or not on the frame grid; an assemble receipt that says `sampled: false` (a receipt planned from the ledger carries no `sampled`) | the project has a `reveals.json` ledger (known limit: a reveal mounted in the scene with no row there is not read; with no ledger the three rows pass with `no reveals in this film`; `reveals.md`) |
| | `reveal join` | across the hand-over pair of frames the mean change is above 1.0 luma level, or 1 % or more of the pixels move by over 24 levels | the same |
| | `reveal sampled` | the frame the lane takes over on differs from the still the plate carried by more than 3.0 levels | the same |
| `annotate_gate` → light-depth-annotation | `annot evidence` | a mark neither overlaps a claims figure nor holds a logged click within 12 px; more than two strokes draw at once; the scene loads the libraries and yields no receipts | the scene loads `lib/annotate.js`, `lib/glass.js` or `lib/light.js` |
| | `annot ink` | more than 15 % of a stroke's band crosses product text | the same |
| | `glass budget` | more than 2 glass panels at once, or a panel that reaches the caption lane or leaves the stage | the same |
| | `light leak` | a leak longer than 0.5 s, outside its declared window or outside a seam window; a bloom peak above 0.45 | the same |
| `skin_gate` → brand-kits-and-skins, palette-tones-and-speed-contrast, review-pack-and-studio | `skin check` | `brand_kit.check_skin` finds a fault in the active skin, or the skin file is missing | film.json `skin` |
| | `skin tokens` | the scene uses a design token the skin does not have (a WARN without a skin). v5.3: the three properties the footage lane defines for its marker (`--hl-mark`, `--hl-line`, `--p`) are not skin tokens: a scene may use or declare them with any skin, with no qa.json `skin_extra_tokens` entry | always |
| | `palette tones` | `design.md tones:` are not in luma order (black, mid, then live and warm), an accent is under 0.25 saturation, or live and warm are under 30° apart | `design.md` with a `tones:` block |
| | `review lock` | only with qa.json `"review_lock": "require"`: STORYBOARD.md `## Locked` carries no sign-off. The default `"warn"` passes with the hint | STORYBOARD.md |
| `highlight_gate` → product-camera | `highlight fit` | v5.3: a marker with under 70 % of its width on one text line, covering under 0.8 of the height of the glyphs, or taller than 1.4 line boxes; a box whose outline runs through the glyphs of a line; more than two highlights at once; a highlight with no time to show, no cue, no rect or an id used twice, or whose `until` word is spoken before it starts (`highlight reversed`; it fails the row also on a film built with `"camera_lint_soft": true`). `warn:` for a marker on a dark surface, for a highlight whose cue is spoken while no shot shows its clip, and when no text engine is installed | film.json `product_camera` |
| | `claim legible` | only with qa.json `"claim_legible": {"fail": true}`. Otherwise `warn:` when the figure of a claim, on the delivered frame, is under 2.6 % of the short side (28 px at 1080p). Report: `out/qa/claim_legible.json` | film.json `product_camera`, or a qa.json `claim_legible` block |
| `edge_gate` → shot-hygiene, joins-and-page-fades | `edges clean` | v5.3: on a settled framing or a scroll stop of a footage shot, a recognised line of product text reaches more than 2 delivered px past an edge of the visible window on both sides; a page fade that does not reach the end of the line it covers; a footage shot without its camera samples or its picture. `warn:` from the ink test (the picture's own border, no text engine, no line read) and for a fade far from the page colour or taller than 96 px. Not tested: a clip marked `"broll": true`, the camera window of a staged shot, an edge declared in `edges.fade_edges` | qa.json `edges`, or film.json `product_camera`; `"edges": false` switches it off |
| `shot_edges_gate` → shot-hygiene, joins-and-page-fades | `shot edges` | v5.3: on the first or last settled frame of a footage shot, or inside a declared dissolve: a loading line, a spinner that reaches the edge, a blank frame, camera footage that opens or closes on a held frame. Anywhere in the film: a full-frame picture cut inside a shot whose clip is marked `"broll": true`, at a time that is not a declared cut, join or seam window. A film that cannot be decoded. `warn:` for a short shot (a picture on screen under 0.6 s) between declared cuts. A `time_lapse: true` shot may open on a working state. On a still or a page the film scrolls, a loading line is held against a frame on which the page is parked, not the frame one second further in | qa.json `loading_terms` or `shot_edges`, or film.json `product_camera` |
| | `luma steps` | v5.3, on the mean luma of every frame: a one-frame pop of 6 levels, a step of 10 or a dip of 10, outside declared cuts, seam windows, reveals and sync points. A cut, a seam or shader window, a reveal, a sync point or an allow window whose time is not a finite number marks no frame, in this row and in `shot edges`: the film is judged without it. A declared dissolve is judged against its two ends, the outgoing picture on the frame the window opens and the incoming picture on the frame of the cut: a frame inside the window 10 levels or more darker than the darker of the two is a dip (a dissolve that dims), and a frame as far lighter than the lighter of the two is a `peak`, reported the same way. A card that fades to the ground before the next shot appears on the cut is a dip in the window and a step on the cut. What the incoming shot does after the cut is judged as in any shot. Known limit: a dissolve that dims and stays between the brightness of its two ends is not found. Every finding fails on a still or page shot and on an undeclared hand-off between footage shots. Inside a product recording that plays real frames it is noted. Inside marked camera footage a pop or a step fails. On a recreated card a pop fails and a step or a dip is a `warn:` (a step fails in the `boardroom` register). A finding inside a dissolve window fails whatever it sits on. In the `showreel` register nothing fails | qa.json `luma_steps`, or film.json `product_camera` |
| | `wordless hold` | v5.3, with no music bed (film.json `bed`): a gap between two narration phases over 2.5 s (`warn:` over 2.0 s), unless `"silent": "<reason>"` on the phase before it or a `wordless_hold.allow` window declares it | qa.json `wordless_hold`, or film.json `product_camera` |
| `labels_gate` → claims-and-wording (also in the words profile) | `labels policy` | v5.3: a tag that film.json `labels` asks for is not in the scene sources; with `labels.time_lapse` true, a shot declares `time_lapse: true` and no time-lapse tag is authored; `labels.draft` is true, the film is a draft and no Draft tag is authored, or film.json `status` is neither `draft` nor `approved` (the status is read trimmed and without regard to capitals, so `Approved` is approved; absent is draft); with `rebuilt_interface: false`, a word of `forbid` (by default recreated, simulated, mockup, mock-up) is spoken, captioned or on screen; film.json cannot be read | film.json `labels` |
| | `screen terms` | v5.3: a glossary `never` form or `retired` word in a caption, in authored on-screen text or in a one-word string a script may draw; a glossary that film.json names and that is missing or unreadable | a glossary (film.json `glossary`, else `glossary.json`) |
| `colour_gate` → delivery-colour | `colour tags` | v5.3: the film, or an export beside it, does not read bt709 / bt709 / bt709 / tv; a film rendered with `RENDER_COLOUR=5.2.6`; an export off the policy beside a film on it. A film rendered before the policy (no take in `out/takes.jsonl` records one) passes with `warn: rendered before the v5.3 colour policy - rebuild once to correct the tags`. Without `tools/colour.py` beside `gates/`, the three colour rows pass with `warn: not judged - tools/colour.py is not beside gates/ (copy the tools folder of the plugin into the project)` on a film rendered before the policy and fail with that reason otherwise | always |
| | `colour round trip` | v5.3: the synthetic chart, through each encoder setting, is more than 2 delta-E76 from its source read by its tags or with the HD matrix forced, or the two readings are more than 1 apart. It tests the ffmpeg on the machine and does not read the film | always; a `warn:` on a film rendered before the policy |
| | `edge columns` | v5.3: the last 8 columns or rows of the film or an export are black on every sampled frame (5, 25, 50, 75 and 95 % of the length) whose neighbouring strip carries picture | always; a `warn:` on a film rendered before the policy |

### In the words profile and the full profile

`text_gate` and `labels_gate`, above, are in this profile too.

| module → reference | row | fails when | switched on |
|---|---|---|---|
| `narration_gate` → narration-writing | `narration lint` | v5.3: text that cannot be spoken (digits, symbols, brackets, a slash, a dash as punctuation, a web address, an abbreviation in its display form, a phase that opens on a word its voice garbles); a sentence over 26 words; a phase with no text or no voice; two phases with one name; a draft phase in a film whose status is approved (read as in `labels policy`). Memo-cadence and number-load findings are `warn:` | qa.json `narration` |
| | `narration devices` | v5.3: an advert-cadence device is used more often than the budget of the film's register allows (film.json `register`, `product` when absent; qa.json `narration.budgets` changes a number). Every instance is listed | qa.json `narration` |
| | `narration terms` | v5.3: a glossary `never` form, a short form before the first full name, a `retired` word, a banned phrase, a superlative or a guarantee outside a sourced claim. A sweeping word (every, always, never, all) is a `warn:` unless qa.json `"absolutes": {"sweeping": "fail"}` | qa.json `narration`; a glossary alone switches on this row only |
| | `narration signoff` | v5.3, only with `"require_signoff": "require"`: the read-aloud sign-off (`python narration_lint.py approve --by "<name>"`) is missing, stale or delegated. `"warn"` passes with `warn:`, `"off"` passes | qa.json `narration` |
| `claims_gate` → claims-and-wording | `claims listed` | v5.3: a number, in digits or in words, in the narration, the captions or the authored on-screen text that `claims.json` does not cover (a claim phrase, a `numbers`, `words` or `not_claims` wording, a `values` entry or a listed bare figure) | `claims.json` uses a v5.3 key: `numbers`, `words` or `not_claims`, or `status`, `zero_point`, `runs`, `range`, `shown_run`, `conditions`, `basis`, `source_url` or `quoted_words` on an entry |
| | `claims sourced` | v5.3: a `numbers` entry is not found again at its `file` and `line`; a `words` entry has no source; `"basis": "public-source"` without `source_url` and `quoted_words`, or `"customer-stated"` without `quoted_words`. WARN for a figure not among the cited words, a cited file outside the project or the film's own script or scene, a `values` entry with no source | the same |
| | `absolutes` | v5.3: a claim to stand above everything else (best, fastest, the most, guarantee, zero, instantly, in real time, in seconds, one hundred percent, "first" and "only" as a claim of primacy), spoken or shown outside a sourced wording. A sweeping word (every, all, never, always, nobody, nothing) is a warning that names its line; qa.json `"absolutes": {"sweeping": "fail"}` makes it fail | the same |
| | `latency sourced` | v5.3: a `values` entry with a time unit has no `status` (measured, chosen, modelled, illustrative) or no `zero_point`; a measured one has no `runs`, `range` or `shown_run`, or its value lies outside its range. WARN without `conditions` | the same |

On `python qa_film.py --variant <lang>` the rows `narration lint`, `narration devices` and `narration terms` pass
with a note that the rules are English and a fluent reader reviews the script. `narration signoff` is judged: it
reads the sign-off of the variant's own script (`vo/script_approval.<stem>.json`) and applies `require_signoff`.

The `.srt` beside the film is read for captions only when it is not older than `vo_script.py`: an older one holds
the captions of an earlier wording. The rows that read captions (`claims listed`, `absolutes`, `screen terms`, and
`labels policy` when it looks for forbidden label words) then judge the rest and say so: `warn: <file> is older
than vo_script.py and was not read`.

### In the full profile only

| module → reference | row | fails when | switched on |
|---|---|---|---|
| `audio_gate` → audio-carve-and-beats | `voice over bed` | the voice sits under 9 LU over the bed (target 12) | film.json `bed` (a bed whose stems are missing fails) |
| | `duck depth` | the bed under speech is under 3 dB or over 12 dB below its level in the gaps | the same, and a gap of 0.8 s or more |
| | `duck breathes` | in a gap of 1.5 s or more the bed recovers under 60 % of the duck depth | the same, and a gap of 1.5 s or more |
| | `voices even` | a phase stem is more than 1.5 LU from the cast median, or its 1.2 s spread is over its limit. The spread has two readings, each with its own limit: the fixed grid of 5.2 (`voice_spread_db`, 8 dB) and speech-only windows (`voice_spread_speech_db`, 12 dB; a 1.2 s window counts only when speech fills 60 % of it, and a take whose counted windows cover under 0.2 s of positions is not judged on spread). On a film with a v5.3 key (film.json `product_camera` or a qa.json `narration` block) the speech-only reading decides; a `voice_spread_db` set in qa.json stays the limit of the fixed grid, which is not judged there, and the row says so. On any other film a take fails only when both readings are over their limits, and one over on the speech-only reading alone is a `warn:`. Speech is the take's word marks when at least one of them carries a length; a take with no marks, or with marks that carry no length (a film voiced before v5.3), is read from its level: a sample is speech when the 50 ms around it are within 42 dB of the loudest 400 ms of the take. Not seen whole: a quiet phrase with under 0.72 s of speech, or one shorter than the window with no pause beside it. Beside an `audio/voice_presets.py` from before v5.3 (`gates/` copied into a project, `audio/` not) the fixed grid alone decides, as on 5.2, and the row says in a `warn:` to copy `audio/` too | two or more per-phase stems in `vo/` |
| | `true peak` | the master is above −1.4 dBTP, or the voice stem is clipped | always |
| | `mono upmix` | the voice stem is not stereo with both channels equal, within 0.7 dB of the mono source | always |
| `sfx_gate` → audio-fx-and-sfx, cue-sync | `sfx word-safe` | a placed transient is within 0.15 s of a loud word onset (a cue pinned with `"force": true` is named and does not fail) | a cue plan (`out/cues_<name>.json`; film.json `"sfx": {"auto": true}` writes it) |
| | `sfx one impact` | more than one `impact-low` in an act | a cue plan |
| | `sfx level` | the stem's peak is outside −24 to −16 dBFS, or bed plus effects is not 0.1 to 3.0 LU louder than the bed alone | film.json `sfx` |
| | `cue sync` | a placed sound is not found in the finished audio within 1 ms of its cue | a cue plan |
| `voice_gate` → voice-check | `voice heard` | v5.3: a phase matches its script under 0.75 (three or more words differ, or nothing was heard), the whole film under 0.90, a figure, a glossary name or a pronunciation spelling is not heard as written, or a figure is heard where the script has none. Words the recogniser wrote into silence are left out of the match. A finding fails only with a model of the small size or larger; a tiny or a base model lists it as `warn:` unless `trust_model` is set | qa.json `voice_check`, the speech-recognition package and a local model folder (`voice_check.model`, else `FDE_WHISPER_MODEL_PATH`); without the package or the folder both rows pass with `warn: not run` |
| | `voice sync` | v5.3: the film's narration is more than 50 ms from its narration track, the recogniser's own lag taken out; a track that reads more than 250 ms off its word times | the same |
| `ledger_gate` → media-ledger-and-export, public-release-check, third-party-footage | `media ledger` | an asset the film uses has no current record, or a stale sha256 | a ledger; without one the row passes while nothing licensable is referenced |
| | `licences` | a music, sfx, font or image record is `UNKNOWN`, empty or refuses commercial use | the same |
| | `voice licence` | v5.3: on a public film a narration voice has no recorded confirmation that its terms allow publishing, or the film has no ledger; film.json `destination` is not `internal`, `customer` or `public`. For an internal or a customer film a voice nobody confirmed passes, and the row says `allowed by default for <destination> showings, publishing terms not confirmed` | a ledger; always on a film whose film.json `destination` is `public` |
| | `footage vetted` | v5.3: a third-party footage record lacks its kind, a licence or a vetting block, or a footage record that is not third-party has a licence that is UNKNOWN or refuses commercial use; one that 5.2.6 wrote that way is a `warn:` while the film is not public. A footage record that 5.2.6 wrote with no origin is a `warn:` until the next `ledger.py adopt` | a ledger |
| | `people cleared` | v5.3, on a public film: a footage record whose people status is unreviewed, identifiable with no recorded permission, changed after its review, or has no reviewer named; on any film, a film.json `destination` that is not `internal`, `customer` or `public`. An internal or a customer film passes and lists what is open with `warn:` | a ledger |
| | `no remote refs` | the scene, the shots or `scenes/lib/*.js` load something over the network | always |
| | `frozen local` | a relative reference in the scene does not resolve to a file inside the project | always |
| | `credit font` | none of the fonts `credit.py` can draw the credit with is on the machine | always |
| `leak_gate` → privacy-leak-gate, generic-cut | `leaks` | an identifier (a pattern, a denylisted name, an account badge) is on screen and not inside a declared mask, in the extracted footage: stills, pages and a sample of each sequence; `leak.film_every` adds the finished film | always |
| | `leak ocr` | never; it names the text engine and its speed, says how many of the extracted frames were read, and is a WARN when no engine is installed | always |
| `name_scan_gate` → generic-cut | `name scan` | v5.3: a term of the never-on-screen list can be read in the finished film: one frame every 3.5 s, the first and last frame of every footage shot, the captions; as a whole word, inside a longer word (five characters or more) or one character away (six or more). The credit line the build stamps is not counted. `warn:` when no text engine is installed or frames were left unread. The report is redacted and bound to the film's sha256 (`out/qa/name_scan.json`) | qa.json `never_on_screen` or `name_scan`, or film.json `product_camera`; `"name_scan": false` switches it off |
| `grade_gate` → vfx-and-grading, broll-ingest-and-grade | `ui colour truth` | a listed UI swatch in the finished film shifts by more than 6° of hue, 10 points of saturation or 8 delta-E76 against the raw recording or a stated hex; a product clip is graded and no swatch is listed. v5.3: a film whose tags are not BT.709 limited is also read with the HD matrix forced, and a swatch that shifts there fails as `<name> read as HD` (a `warn:` on a film rendered before the colour policy) | `swatches.json`, or a graded product clip |
| | `effects off footage` | a product clip is graded outside the product limits or with a look, a table or saturation; a `VFX` call, a `GL.pass` / `GL.chain`, a CSS filter or a blend mode is aimed at the footage lane (the `.hl.mark` marker may multiply); film.json `grade` targets product clips | always |
| | `broll grade` | v5.3: a graded clip marked `"broll": true` is outside the bounds of what the media ledger records for it: product footage keeps the product limits and takes no look; third-party footage with people takes corrective keys only and a look at 0.6 at most; third-party footage with nobody in it, and frames made for the film, take a look no stronger than the top of its band. Also a grade that does not resolve, and a look on a PQ or HLG source that `tools/ingest.py` did not convert | a graded clip marked `"broll": true` |
| `continuity_gate` → broll-ingest-and-grade | `look continuity` | v5.3, a warning only: luma, contrast, saturation and warmth of each story shot against the one before it and the first of its act, with the worst cut and its correction. It fails only when the film is missing or its qa.json block cannot be read | a shot whose clip is marked `"broll": true`, or qa.json `continuity.also`; `"continuity": false` switches it off |
| `pair_gate` → pair-gate | `pair anchors` | a top-band ink box of a recreated beat moved more than 2 px at 1080p between its start still and its end still | `out/pairs/pairs.json` and STORYBOARD.md |
| | `pair words` | the end frame carries a word the plan never named (WARN-pass without a text engine). v5.3: the end frame of a segment that leaves through a ledger dissolve is the still `gates/snapshot.py --pairs` takes 0.3 s before the window opens → frame-pairs-and-approvals | the same |
| | `pair roster` | a name arrives on the end frame and the beat's `end:` line does not say so (WARN-pass without a text engine) | the same |
| `snapshot` → lint-and-determinism | `golden` | a per-shot frame differs from `golden/` by more than 1.0 % of its pixels and reads under 40 dB PSNR | a `golden/` folder |
| `identity_gate` → identity-and-bump | `identity frames` | an untouched shot carries another number of frames than in the previous render | a previous render on record (`out/cutlist_bump.json`, or qa.json `identity`) |
| | `identity colour` | on a sampled frame of an untouched shot the mean colour is more than 0.5 ΔE from the previous render | the same |
| `overflow_gate` → text-fit-and-draw-on | `text overflow` | at any second of the film a visible text box holds more than its box by over 3 px (icon labels, headline rounding and the stage are left out) | always (needs the browser) |
| `spec_gate` → shot-spec | `spec forbidden` | a token of a shot's `forbidden` list is read on one of three frames of that shot (WARN-pass without a text engine) | a shot with a `spec` |
| | `spec claims` | an id or a phrase a shot promises does not resolve in `claims.json` | the same |
| | `spec references` | never; WARN for a reference that `refs.json` does not log | the same |
| `variant_gate` → second-language | `variant cues` | v5.3, for each variant: the two narrations do not have the same phases in the same order; an anchor does not hold; the clock files are missing or stale; a cue of the picture does not resolve on the target clock, or two cues change places. `warn:` for a variant not voiced yet (a FAIL when that variant is the film under test), an unpinned highlight cue, a generated scene older than the scene, a seam time typed in seconds | film.json `variants` |
| `cutdown_gate` → cut-downs | `cutdown joins` | v5.3, for each list in `cuts/`: a segment starts or ends where the voice sounds or inside a declared seam window; the cut is longer than its `target_s`; the list cannot be read, or names sentences the script no longer has; a built cut whose joins no longer sit in pauses. `warn:` for a built cut older than its list, its narration or the film's picture | a `cuts/` folder with a list |
| `poster_gate` → cut-downs | `open frame` | v5.3: frame 0 is a flat plate, or no line of text 5 % of the frame height or taller is on screen at 0.0, 0.25 or 0.5 s; an `open` value that is neither `poster` nor `fade`. Without a text engine the line is estimated from the pixels and can only pass, with `warn:` | film.json `"open": "poster"` only. The row then replaces the built-in one; in a picture or words run, which do not load this module, such a film gets the built-in test with the note `(gates/poster_gate.py was not in this run)` |

Every module answers `--selftest`; `tools/doctor.py` runs the environment preflight before any of them.

For a gate author: `ctx` carries `film`, `dur`, `fps`, `timeline`, `project`, `cfg` (film.json), `qa` (qa.json),
`frame`, `name`, `claims_json`, `scene_html`, `shots_js`, `script`, `srt`, `vo_phases` and `words`. v5.3 adds
`phases` (`{name, voice, text, draft}`, with `caption`, `silent` and `from_take` when the phase has them),
`variant` (the language under test, or none) and `spoken` (the voice's own word times; on a variant run `words`
holds the source words on the variant's clock).

## The rules the gates encode

- Product footage is never recoloured, filtered or displaced outside a declared window ≤ 0.5 s; masks are small
  soft blurs. Camera footage marked `"broll": true` may carry a grade inside the bounds of its ledger record
  (`broll grade`).
- The product camera follows the film's policy. On a locked film (film.json `"product_camera": "locked"`, what a
  new film gets) every recorded product screen is shown whole at scale 1; markers on the product's own text and
  the page's own scroll lead the eye; product shots on one surface are joined by a cut, and a time skip or a
  change of surface by a short dissolve. "Whole screen first, then one push" is the `establish-push` policy. A
  film with no `product_camera` key is judged as on 5.2.6 → `product-camera.md`.
- Every figure the film speaks, captions or draws is a listed, sourced claim (`claims traced`, `claims listed`,
  `claims sourced`); an absolute needs a sourced wording; a measured time says where its clock starts, how many
  runs, their range and which run is shown; charts show only claims; marks sit on a claim figure or a logged
  click.
- What the film labels on screen (synthetic data, a rebuilt interface, a time-lapse, a draft mark, small print
  on the close) is a decision recorded in the brief, and `labels policy` holds the film to it. No label has a
  default.
- The narration holds to the writing standard and carries a read-aloud sign-off. The rows count and compare; they
  cannot hear, so a person reads the script aloud before the sign-off → `narration-writing.md`.
- Nothing private is on screen; nothing remote is loaded; nothing moves on the wall clock.
- No voice and no third-party clip is cleared by default: the ledger records what each is and who confirmed it,
  and a public film needs those confirmations on record → `media-ledger-and-export.md`.
- One group of captions at a time, inside title-safe, never over product text, never over the credit. A caption
  burned in over a product screen lies on a blank part of it, or its phase is `drop` in the caption config; no row
  reads this in v5.3. A dropped phase is in no caption file the build writes: `python tools/captions_srt.py
  out/caption_groups.json <file> --all` (the same flag on `tools/captions_ass.py`) writes every group, under
  another name than the film's own `.srt`, which `caption timing` holds to the lane → `captions-and-overlays.md`.
- Sound never lands on a word; one impact per act; the bed breathes at seams.
- The plan is locked, every END frame approved, and the review signed before the render that ships.
- A recreated beat moves first and then holds. On an `establish-push` film, and on a film with no
  `product_camera` key, a footage match-cut carries motion through the cut; on a locked film a seam that scales
  or moves the footage fails `camera locked`. A held product screen on a locked film is not a freeze: when
  nothing happens on it, run the scroll, step the highlight, cut to real footage or shorten the beat and its
  words. A camera move is not the remedy.
- Every delivered picture is BT.709, limited range, tagged → `delivery-colour.md`.
- A film is a draft until its owner approves it, and the verdict that counts is the full profile's on the file
  that is delivered → `public-release-check.md`.
- **"Crafted with FDE Demo Builder · by Ahmed Awan"** is on the end screen of every output and every export,
  unless the film is configured without it (`credit-footer.md`).
