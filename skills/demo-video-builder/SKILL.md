---
name: demo-video-builder
description: Build or QA polished, voice-narrated demo videos from screen recordings. Use for "build a demo video", "narrate this recording", "make a demo from this screen capture", cutting thinking lag, privacy scrubbing, synced voiceover, "add a wow animated opener", "multi voice demo", "b-roll story animation", customer proof films, localized subtitles, booth trailers, production films, kinetic titles, karaoke captions, sound design, transitions, vertical cuts, cut-downs, and second-language cuts. Covers real-pixel footage, narration-clock timing, the narration check, sourced claims, deterministic rendering, mastering, review gates, the release check, and the brief's creator-credit preference. Also use to scaffold v1 demos, v2 story rebuilds, or v5 production films.
---

# Demo Video Builder

Turn one screen recording into a polished, narrated, privacy-clean demo video — **fully scripted**, no
video editor.

## End-screen credit preference

By default, videos made with this plugin — v1, v2, v3, v4, v5, cut-downs and re-exports — end with one small line,
centred in the footer of the end screen: **"Crafted with FDE Demo Builder · by Ahmed Awan"**. `credit.py`
stamps it (last 4 s, fade-in, auto light/dark) and verifies it; `build.py`, `assemble.example.sh` and
`build_film.py` call it as their final step, `qa_film.py` and the `demo-qa-reviewer` agent fail a video
without it in the default mode. Honor an explicit request to omit creator attribution by setting
`"creator_credit": false` in `film.json`; the builder omits it and QA verifies its absence. Preserve license notices
in source packages regardless of the film preference. → `references/credit-footer.md`

## Operating principles (read first)

- **Use the real screen, never mock-ups.** Every product frame comes from the actual recording. Do not
  fabricate UI, type-ins or numbers. If a number is spoken, it is visible on screen at that moment, and every
  number and absolute word the film speaks, captions or draws is listed in `claims.json` with a source. What the
  film labels on screen is a decision recorded in the brief; none has a default.
  → `references/claims-and-wording.md`
- **Real footage is sacred.** Product pixels are never recoloured, warped, grained or redrawn; a mask is a small
  soft blur. A new film locks the product camera (`"product_camera": "locked"`): every recorded screen is shown
  whole at scale 1, with no push, drift or zoom. Marker highlights on the product's own text and the page's own
  scroll lead the eye; a cut joins shots on one surface, a short dissolve a time skip or a change of surface, and
  a seam that scales or moves the footage fails. `establish-push` (the whole screen first, then one push) is the
  legacy policy for a film that asks for it; a film with no `product_camera` key behaves as on 5.2.6. A camera
  that does move is rendered from the film clock with subpixel transforms: integer crop stepping, oscillating
  drift and low-rate screenshot upsampling are blockers. → `references/product-camera.md`,
  `references/joins-and-page-fades.md`, `references/motion-scans.md`
- **Privacy is non-negotiable and easy to miss.** Address bars with tokens, bookmarks, extension badges,
  usernames, avatars, internal names typed into fields. Every shipped frame is scrubbed; the leak gate reads the
  extracted stills and pages, a sample of each sequence and, when `leak.film_every` is set, the finished film,
  and says how many frames it read. → `references/privacy-scrubbing.md`, `references/privacy-leak-gate.md`,
  `references/generic-cut.md`
- **One clock.** Narration word times drive every cut, move, caption and sound (`wt(phase, word)`); every
  visual is a pure function of `t`; two renders are byte-identical. One known limit, older than 5.3: a caption lane
  that is lifted (`lift`, `avoid`) can be captured up to three levels apart on a few dozen pixels of one frame, from
  one render to the next.
- **Cast, do not announce.** Default to two or three warm, role-based presenters: narrator for the stakes and
  turns, guide for product proof, and at most one short customer or industry-operator persona. A single undifferentiated TTS voice is a
  deliberate exception, not the production default. Edge TTS remains supported as a cloud provider; approved OCI Speech
  `TTS_2_NATURAL` is available through the same multi-voice generator. → `references/multi-voice.md`,
  `references/oci-speech.md`
- **Warm energy, not rushing.** Audition engaged, conversational takes with purposeful emphasis and natural
  pauses. Aim for 150-160 wpm when the brief allows; shorten lines rather than increasing loudness or forcing
  speed to meet a beat. Reusing verified takes with modest tempo changes still requires retiming captions and
  checking the final mixed speech, handoffs and intelligibility.
- **Verify audible words.** OCI narration must pass actual-audio transcription before accepting a take. Plausible
  provider speech marks, valid codecs and correct levels can coexist with garbled synthesis. The generator checks
  that every take is the whole line; with a `voice_check` block in `qa.json` and a local speech model, QA holds
  the finished film against the script (`voice heard`, `voice sync`). Regenerate failed takes.
  → `references/voice-check.md`
- **Clicks are evidence.** Preserve real click telemetry or reconstruct only the recorded pointer path with
  `CURSOR`; show a restrained ring and press response on meaningful actions. Never decorate a screen with clicks that
  did not occur. → `references/recording-native.md`
- **Cut the dead air.** Spinners, loads and idle hands are the difference between a slog and a tight film. On a
  locked film a stretch where nothing happens gets real action (run the scroll, step the highlight, cut to real
  footage, shorten the beat and its words), never a camera move. On a card, typed or streamed text does not end
  a still stretch for `no long freeze`: a line, a panel or a marker arrives in under five seconds, or the beat is
  shorter.
- **One source of truth** per workflow (`demo_config.py`, `vo_script.py` + `STORYBOARD.md` + the ledgers).
  Change the source, re-run — never hand-edit intermediate files.
- **QA until clean, a draft until approved.** A demo is done when the gates pass and the adversarial reviewer
  finds nothing; a film stays a draft until its owner approves it. → `references/public-release-check.md`
- **Rebuilds preserve evidence.** Reuse dated captures honestly; retain accepted takes and hash-bound QA. For
  recorded-screen holds, privacy false positives and authorized cleanup, see [story-film-recipe.md](references/story-film-recipe.md#rebuild-and-retention).

## Work loop

- **Answer a question instead of editing.** Asked why, whether or what if, answer from the project's files and
  change nothing.
- **Look before replying.** After a change, look at the frames it changed (`python tools/studio.py --tap <seconds>`,
  `python tools/span.py render --beat NN`, `python tools/review_sheets.py`) and say what was not checked.
- **Render only on approval**: the storyboard sign-off (`## Locked`) or an explicit request for the file.
  `--autonomous` is for production that was delegated end to end.
- **Standing preferences hold unless the request says otherwise.** A rule the person states as lasting is added
  with `python tools/prefs.py add`, and its id is said back.
- **Never sign for a person.** `--by`, `--confirmed-by` and `--approved-by` record what that person did or said;
  a delegated run signs as itself (`python narration_lint.py approve --by "<the run>" --delegated`).

## A production film, in order (v5.3)

For production-film scaffolding, Claude invokes `/fde-demo-builder:new-film <name>` (`--template booth-trailer`,
`customer-story`, `feature-walkthrough` or `pitch`). Codex reads and follows
[`commands/new-film.md`](../../commands/new-film.md); the same Markdown defines the workflow and ends with the hard
rules and what the agent refuses. Commands run inside the project.

1. **Standing rules, references.** `python tools/prefs.py list`; `python tools/ref_study.py log | measure | report`.
2. **Brief.** `BRIEF.md`, one field per message. A v5.3 brief also answers `genre`, `register`, `release`
   (internal, customer or public), `max_length_s`, `outcome`, `proof_metric`, `product_camera`, five `labels`
   answers and `delivery`, and fills `## Today` (with a source), `## Already covered`, `## Surfaces`,
   `## Never on screen` and `## Must show`; the names the film makes up go under `## Invented names` (the release
   check reads it, `brief.py` does not). `python tools/brief.py BRIEF.md` prints `BRIEF OK`; then
   `--seed-qa --write`, `--seed-film --write` (the answers go to `film.json`) and
   `python tools/prefs.py apply --project . --replace --write`.
3. **Look.** A skin or a brand kit sheet; `design.md looks:`.
4. **Storyboard.** `start:` / `end:` / `hold:` / `look:` per beat; `problem:`, `capability:`, `proof:`, `result:`
   and `surface:` on every recorded product beat; `vo: @script`. `python tools/storyboard.py check STORYBOARD.md`,
   `sheet --mobile`, then the sign-off under `## Locked`.
5. **Narration.** `vo_script.py`, written to the standard of `references/narration-writing.md`, and the film's
   names in `glossary.json`. `python narration_lint.py` (exit 0), `python tools/budget.py` (does it fit the cap),
   a person reads it aloud, `python narration_lint.py approve --by "<name>"`. Only then
   `python gen_vo_multivoice.py`: the clock.
6. **Footage.** Camera footage first: `python tools/ledger.py footage <clip> --third-party ...`,
   `python tools/ingest.py normalise <clip>`, `"broll": true` in `clips.json`. Then `python extract_clips.py`,
   `python tools/ledger.py adopt` and, once a person has looked at the sheets of `tools/people_check.py`,
   `ledger.py people`.
7. **The edit.** `seams.json` first: no row for a cut inside a run; for a time skip, a change of surface or a card
   next to the product, `{"type": "dissolve", "technique": "dissolve", "dur": 0.5}`. `scenes/shots.js`:
   whole-screen shots, `HL` marks (`python gates/highlight_gate.py --find <clip> "<words>"` prints the rect),
   `FOOT.withScroll(shot, stops)`. `python tools/camera_from_events.py events.jsonl` proposes highlights and
   scroll stops; `cutlist.py` sets the footage windows.
8. **Scene.** Devices by moment, within the register; iterate in `python tools/studio.py`.
9. **Wording sheet**, before a long render: `python tools/wording_sheet.py` lists every sentence, caption and
   on-screen string with what QA would fail (`out/wording_sheet.md`).
10. **Build, on approval.** `python tools/doctor.py`, `python build_film.py` → `out/<Title>_DRAFT_v<N>.mp4`, the
    draft name a `delivery` block in `film.json` gives.
11. **QA.** `python qa_film.py` is the verdict; `--profile picture` or `--profile words` while iterating.
12. **Review.** `python tools/review_sheets.py`, `python gates/snapshot.py --pairs out/<film>.mp4`,
    `python gates/pair_gate.py .`, `python tools/review_pack.py build`, then `--lock --by "Name"`; notes through
    `review_notes.py import` and `decide`; `python audio/sound_sheet.py confirm --by "<name>"` after listening.
13. **A change.** Wording, then timing, then detail. A changed script is held against the one the picture was cut
    to: `python narration_lint.py --against OLD_vo_script.py`, `python tools/revoice.py <scene> --hold`,
    `python tools/ledger.py adopt` (a re-voiced track is a stale record until then),
    `python qa_film.py --profile words`. One beat: `python tools/span.py render --beat NN [--patch]`, for review
    only: export, QA, the release check and delivery refuse a span or a patch. Then one full build and the full
    QA run.
14. **Export** from the draft: `python tools/export.py --preset linkedin,booth_loop,youtube,share_pack`.
15. **Release check.** `python tools/release_check.py [--post post.txt]` → `out/RELEASE_CHECK.md`: no blocker,
    fix first, only the owner can confirm. It never says a film is safe. It reads the brief's `## Invented names`
    and lists a name that has no register check in the ledger (`python tools/ledger.py name`).
16. **Deliver.** `python tools/deliver.py --approved-by "<the owner's words>"` moves one verified copy and writes
    the approval into the delivery folder's `DELIVERY.md`. It wants a passing full QA report for that file and,
    for a public film, a release check with nothing to fix first. A film that draws a Draft mark (`labels.draft`)
    is approved, set to `"status": "approved"`, then rendered (`python build_film.py`, not `--skip-render`), checked
    and exported once more before delivery. Every build records whether its picture carries the mark (in its take
    and, after a render, in `out/seg_<name>.render.json`), and `--skip-render` keeps the recorded value.
    `deliver.py` refuses a film whose picture carries the mark, whatever `film.json` says now; `export.py` exports
    it with a `warn:`.
17. **Clean up.** `python tools/takes.py prune --after-lock`, `python tools/clean.py`.

Acme sample ("The Monday question", about 54 s under a 60 s cap): `python make_sample_recording.py` writes
`recording.mp4`, `events.jsonl` and `runs/notebook_part3.txt`; the build ends `DONE` with the path of
`out/Acme_Monday_Film_DRAFT_v1.mp4`; the full QA run prints 119 rows and ends `ALL GATES PASS  (0 failed)`; a run
with a failing row ends `FAILED: <rows>`.

## v1 — Polish one recording (7 phases)

1. **Map** beats and lags. → `references/map-and-cut.md` 2. **Cut lags** with `spans`. 3. **Scrub privacy**
(chrome bar, time-gated masks). → `references/privacy-scrubbing.md` 4. **Frame & zoom** (native scale; a push-in
only where a beat asks for one). → `references/framing-and-zoom.md` 5. **Voiceover** per beat with edge-tts (how
a line is written: `references/narration-writing.md`). 6. **Assemble & sync** (`build.py` time-fits footage to VO).
→ `references/voiceover-and-sync.md` 7. **QA** → `references/qa-checklist.md`.
For v1 scaffolding, Claude invokes `/fde-demo-builder:new-demo <name>`. Codex reads and follows
[`commands/new-demo.md`](../../commands/new-demo.md) from a natural-language request. If a client reads the file
directly, its preamble defines placeholder substitution.
Then `gen_vo.py` → `build.py` → `out/demo.mp4`. Pitfalls: `references/ffmpeg-gotchas.md`.

## v2 — Story rebuilds: b-roll acts + a multi-voice cast

Review the source (frames + transcript) → write `vo_script.py` (2–3 warm role-based voices, SCENES + PLACED beats;
the generator runs `narration_lint.py` on it first) →
`gen_vo_multivoice.py` (word timestamps) → clock-driven b-roll scenes (`frame(t)`, `wt()`, flakes, pan and zoom)
QA'd with `shot.js` and rendered with `render_scene.js` → `assemble.sh`. B-roll is clearly stylised and
fictional; recorded segments are real screens only. The stylised scenes suit the pitch and showreel registers; a
story film uses real footage or a 3D scene (`references/real-footage-and-3d.md`). → `references/broll-scenes.md`,
`references/multi-voice.md`.
For v2 scaffolding, Claude invokes `/fde-demo-builder:new-broll`. Codex reads and follows
[`commands/new-broll.md`](../../commands/new-broll.md); the same Markdown defines the workflow.

## v3 — Production films: real pixels on the narration clock

Shot log + honesty audit → narration is the clock (`check_cues.js` fails unresolved cues) → `extract_clips.py`
(median stills, stitched pages in the app's own chrome, 30 fps seqs, inverted zooms, repaint never rewrite) →
the recorded screen whole, a marker on the words the voice says, the page's own scroll, typed text uncovered as
it is spoken (`establish` and `FOOT.fullscreen` belong to an `establish-push` film) → `render_frames.js`
(frame-by-frame, N workers, frame 0 = clock 0) → `build_film.py` (carved bed, two-pass linear loudnorm to
−16 LUFS, captions, **credit**) → `qa_film.py`. → `references/real-pixel-footage.md`,
`deterministic-render.md`, `cinematic-grammar.md`, `honesty-audit.md`, `audio-mix.md`.

### Customer proof treatment

For a cinematic or "wow" story with b-roll, kinetic data and an outcome arc, read
[`references/story-film-recipe.md`](references/story-film-recipe.md). It adapts the existing production scaffold
to customer or generic industry stories without forcing the calm customer-story template or recreating live proof;
verify a short pilot before the full render.

For a calm prospect-specific film or generic industry use case, use the `customer-story` scaffold and
[`references/customer-proof-film.md`](references/customer-proof-film.md): a short customer or industry setup, then
most of the film on connected real product proof, with optional reviewed localized captions. The template name is
historical: accept free-form briefs, use an industry/use-case title and project slug when no customer is named,
and never invent a customer identity.

## v4 — Production craft

| Layer | Lib / tool | Gate | Reference |
|---|---|---|---|
| Seams: cut-the-curve, zoom-through (+inverse), waterfall, nudge, rack-focus, carriers, the vector ledger `seams.json` (between cards only on a locked film); v5.3: the dissolve and the plain cut that join product screens | `lib/seams.js` | `seam_gate` | `motion-doctrine.md`, `joins-and-page-fades.md` |
| Camera moves, for an establish-push or key-less film (a locked film makes none on a product screen): punch in/out, zoom-out reveal, focus pull, caret-follow, pose ladder, zoom budget (≤ 88 % frame, ≤ 2× source px) | `lib/camera.js` | `motion_diag` | `camera-moves.md`, `product-camera.md` |
| Caption lane on the word times (8 presets) + lower thirds, stat cards, hero word, pull-quote, PiP (not on a locked film) | `lib/captions.js`, `lib/overlays.js`, `tools/captions_srt.py` | `overlay_gate` | `captions-and-overlays.md` |
| Audio: band-limited voice carve, pan upmix, voice presets, level match, beat grid | `audio/carve_bed.py`, `voice_presets.py`, `beat_grid.py` | `audio_gate` | `audio-carve-and-beats.md` |
| Lint + determinism, golden frames, doctor, fonts, text audit | `gates/lint_scene.py`, `tools/doctor.py`, `fonts_localize.py`, `audit_text.js` | `canary`, `snapshot`, `lint_scene` | `lint-and-determinism.md` |
| Planning: BRIEF, STORYBOARD arithmetic + sketch sheet + lock, design tokens; `start:` / `end:` per beat and a phone sheet (v5.1) | `tools/brief.py`, `tools/storyboard.py` (`sheet --mobile`) | `text_gate` | `brief-storyboard-review.md`, `storyboard-start-end.md` |
| v4 blocks (delegating to v5 where they overlap) | `lib/blocks.js` | — | `blocks-catalog.md` |
| Media ledger, export presets, timeline printout; v5.3: the release check, people sheets, delivery | `tools/ledger.py`, `tools/export.py`, `tools/timeline.py`, `tools/release_check.py`, `tools/people_check.py`, `tools/deliver.py` | `ledger_gate` | `media-ledger-and-export.md`, `public-release-check.md`, `third-party-footage.md` |
| Finishing on recreated layers only; truthful footage normalisation | `lib/vfx.js`, `tools/grade.py` | `grade_gate` | `vfx-and-grading.md` |

## v5 — The picture layer: what the viewer sees

Start with `references/picture-doctrine.md` (one clock, the layers, the device vocabulary, the spending rules).
Everything below is deterministic on software GL (`render_frames.js` default; `RENDER_GL=hardware` for
previews), loads its libraries from the project's `node_modules` by relative path (`npm i puppeteer gsap three
d3-delaunay`), and never touches a product pixel. Gates are footnotes: the device is the point. Which devices a
film may use is its `register`: `product` and `boardroom` forbid effects over footage, and `boardroom` forbids the
showreel devices and more (`motion-register.md`). On a locked film a recorded product screen is never staged, put
through a reveal or displaced by a shader.

| What the viewer sees | Device | Lib / tool | Reference |
|---|---|---|---|
| A number that lands on the word that names it; a card that types, seals and recoils; a receipt that snaps into place; a question typed at human rhythm and answered in a stream | `BL2.countUp` · `decisionCard` · `receipt` · `twoLayers` · `sceneCards` · `chatReveal` · `approvalCard` · `flash` ¹ | `lib/blocks2.js` on `lib/motion.js` | `story-blocks.md`, `motion-and-typography.md` |
| Titles whose words arrive as they are spoken, a phrase that becomes another phrase without the line jumping, one word promoted, a slam on the payoff, glyph soup resolving into a headline | `TYPO.centerBuild` · `swap` (match cut) · `heroWord` · `slam` · `scramble` · `stagger` · `shimmer` · `lockup` | `lib/typo.js` | `motion-and-typography.md` |
| A headline cut into glass shards that fly in from depth, settle, hold and fly past the lens; or an outline that assembles from pieces; a stack of cards the camera dollies through | `T3D.shardTitle` · `portalTitle` · `depthStack` | `lib/title3d.js` (three, d3-delaunay) | `titles-3d.md` |
| A cut that splits the colours and converges on the new screen, an ink dissolve, a warm light leak, an iris from a click, a slit-scan wipe, a cross-warp on the house current — ≤ 0.5 s over footage, never between two product screens ² | `GL.cutTransition` driven by `seams.json` `type: gl` rows | `lib/shaders.js` (WebGL2) | `gl-transitions.md` |
| Not in the `product` or `boardroom` register: the first real screen arriving as a floating plate that flattens into the lane, or compiling out of 6000 particles; the last one lifting away for the close | `REVEAL.heroDive` · `assemble` · `irisFrom` · `lightWipe` · `matchCutHandover` · `pullBack` ³ | `lib/reveals.js` | `reveals.md` |
| A clean pointer with click rings where the real one was erased; the keys the presenter pressed; a highlight that leads the eye to where the work happens (an establish-push film moves the frame there) | `record_events.py` (clap-aligned telemetry) · `cursor_track.py` (proposal from pixels) · `camera_from_events.py` · `CURSOR.mount` · `HUD.mount` | `tools/`, `lib/cursor.js`, `lib/hud.js` | `recording-native.md` |
| Dead air gone: idle, spinner, typing, scroll and page change found from change energy and turned into cuts, speed ramps and a "working" caption (caret-follow and camera hops on an establish-push film) | `idle_detect.py` → `play.map` / `play.rate` / camera hops ⁴ | `tools/idle_detect.py` | `recording-native.md` |
| A hand-drawn circle, arrow, box or underline on the figure the voice names, a spotlight that glides between two stops, a label with a leader — projected through the camera | `ANNOTATE.circle` · `arrow` · `box` · `underline` · `strike` · `spotlight` · `label` ⁵ | `lib/annotate.js` | `light-depth-annotation.md` |
| A card that is lit: a lamp behind it, a 105° light sweep on the landing word, a 1 px rim; parallax planes with one occluder crossing; a dolly with real differential growth; frosted panels | `LIGHT.bloom` · `leak` · `sweep` · `rim` · `DEPTH.planes` · `dolly` · `GLASS.panel` ⁶ | `lib/light.js`, `lib/depth.js`, `lib/glass.js` | `light-depth-annotation.md` |
| Showreel devices (not in the `boardroom` register): a grid of days that rises as iso cubes and lands back flat; accent panels that slam shut and split onto the title; a pixel-matrix wipe at the big cuts; bursts and ripple rings on the payoff word; a liquid core; outline marquees, smear trails, a film HUD with chapters and timecode | `REEL.voxel` · `view` · `slam` · `stinger` · `streaks` · `rings` · `blob` · `marquee` · `smear` · `hud` · `decode` | `lib/reel.js` (no GSAP; `scenes_reel_demo.html`) | `showreel-motion.md` |
| Charts whose every value is a claim; a before/after split, wipe or picture-in-picture where both halves are the recording's own pixels | `CHART.bars` · `line` · `kpiTiles` · `race` · `donut` ⁷ · `COMPARE.split` · `wipe` · `pip` | `lib/charts.js`, `lib/compare.js` | `story-blocks.md` |
| The screen in a frame (wallpaper, padding, neutral title bar; a staged shot fails a locked film) and a vertical or square cut that follows the cursor like an operator | `STAGE.mount` · `stage.pose` · `STAGE.reflow` → `export.py --fill reflow` | `lib/stage.js` | `staging-and-reflow.md` |
| The spoken word lighting up in the caption; a word waterfall on recreated lines; reviewed localized cues; the same timing in the burn-in, the .srt/.vtt and an .ass; chapters that start on cuts | `karaoke` · `kinetic` styles · `captions_ass.py --translations` · `chapters.py` ⁸ | `lib/captions.js`, `tools/` | `captions-karaoke-chapters.md`, `customer-proof-film.md` |
| Nothing private: extracted frames read (stills, pages, a sample of each sequence; the row says how many of how many) for e-mails, identifiers, URLs, tokens, phone numbers, denylisted names and account badges; a blur proposal with a measured radius | `leak_gate.py` · `mask_propose.py --verify --apply` ⁹ | `gates/`, `tools/` | `privacy-leak-gate.md` |
| A look approved before the build: a logo → a contrast-checked skin + a six-frame style sheet; ten shipped skins with motion profiles and caption styles | `brand_kit.py extract · compose · check` · `skins/*.json` · `skin_apply.py` ¹⁰ | `tools/`, `skins/` | `brand-kits-and-skins.md` |
| Any frame in under a second, hot reload at the same t, a 1920x1080 tap through the real renderer; one offline review page with honesty flags, per-beat comments and the storyboard sign-off | `studio.py` (T tap, Q lint) · `review_pack.py build · --serve · --lock` ¹¹ | `tools/`, `studio/` | `review-pack-and-studio.md` |
| Sound that was never sampled: whoosh, tick, snap, impact, riser, shimmer, confirm and six keys synthesized at −6 dBFS, placed on seams and block landings, never within 0.15 s of a word; a voice chain with a built de-esser; a bed that breathes at seams | `sfx_synth.py` · `sfx_place.py` · `fx_chain.py` · `envelope.py` ¹² | `audio/` | `audio-fx-and-sfx.md` |

¹ sync points → `out/timeline.json` for SFX; `flash` over footage ≤ 0.5 s once per act. ² `seam ledger` validates gl rows; `effects off footage` forbids `GL.pass` on the lane; `determinism` proves two cold renders of the sampled frames identical (the render receipt and the take ledger record `gl` and `gl_renderer`). ³ `reveal handover` · `reveal join` · `reveal sampled`. ⁴ proposals are accepted in the storyboard; on an establish-push film `zoom budget` measures the pushes you paste. ⁵ `annot evidence` · `annot ink`. ⁶ `light leak` · `glass budget`. ⁷ `chart claims` · `chart figures`; derived figures are never computed. ⁸ `caption shape / timing / contrast`; `captions_ass.py` and `chapters.py` exit 1 on findings. ⁹ `leaks` FAILs on any live unmasked hit; `leak ocr` warns without an engine. ¹⁰ `skin check` · `skin tokens`. ¹¹ `review lock`. ¹² `sfx word-safe` · `sfx one impact` · `sfx level`. Limits and the full index: `references/qa-gates.md`.

## v5.1 — Frames first, then motion

| What the viewer (and the reviewer) gets | Device | Lib / tool | Reference |
|---|---|---|---|
| A beat that is approved on two stills — the frame it opens on and the frame the next cut lands on — before any motion exists; the storyboard writes both in one sentence each and is read on a phone | `start:` / `end:` per beat (END mandatory on recreated beats) · `storyboard.py sheet --mobile` · `snapshot.py --pairs` → `out/pairs/pairs.jpg` · review pack **Approve start / Approve end** → `approvals.json`; `check --build` refuses while an END is unapproved | `tools/storyboard.py`, `gates/snapshot.py`, `tools/review_pack.py` | `storyboard-start-end.md`, `frame-pairs-and-approvals.md` |
| A recreated beat that moves first and then holds, so its end frame is a still the cut can land on — while a footage match-cut (establish-push and key-less films only) keeps carrying motion through the cut | `hold: 0.6` per shot / `FILM.holds` (required on recreated beats, forbidden on footage match-cuts, `hold: none (reason)` as a written waiver) · `hold declared` · `hold still` · `seams move` skips the cut that ends a hold ¹³ | `gates/hold_gate.py`, `lib/footage.js` | `hold-doctrine.md`, `motion-doctrine.md` |
| A first-viewer pass (v5.3: only the storyboard and the frames; one sentence per key frame, a pass with the narration hidden, a phone-size pass) and a whole-cut review — rhythm, the transition at every cut, grade, loop closure — whose one-line notes (time, where, problem, the exact change, what stays; three priorities, no score) snap to the edit and carry a decision, rejections included, into the delivery | `review_sheets.py` · `demo-qa-reviewer` whole-cut pass · `review_notes.py add / import / decide / table` → `review_notes.json` → `DELIVERY.md` *Reviewer notes — proposed, decided* | `tools/review_sheets.py`, `tools/review_notes.py`, `tools/export.py share_pack` | `whole-cut-review.md` |
| The edit as a text list — clip, length, start, speed, reverse — that opens where the product does something, speeds a long clip to its slot instead of trimming it, holds a short clip's end state, plays a window backwards frame-exact | `cutlist.py export / resolve --auto-window --fit / emit / check --check-length / render` ↔ `play{from, to, rate, reverse}` via `scenes/cutlist_data.js` | `tools/cutlist.py`, `lib/footage.js` | `cut-list.md` |
| A film that knows which films it resembles — as numbers: median shot, shot-length band, cut rhythm, luma and contrast bands — and never as content | `ref_study.py log / measure / report / lint` → `refs.json`, `REFERENCES.md` (craft-not-content lint refuses logos, taglines, quoted copy) | `tools/ref_study.py` | `reference-study.md` |
| One look per kind of shot — product as recorded, cards in the house identity, titles allowed their effect, people never glitched — and every beat checked against the look of its type | `design.md looks:` · `look:` per beat · `look types` · `look effects` | `gates/look_gate.py` | `looks-per-shot-type.md` |
| An end frame that is an edit of the start frame: anchors within 2 px, no word the plan never wrote, no name that arrives unannounced | `pair anchors` · `pair words` · `pair roster` (OCR via the leak gate's engine, WARN-pass without one) | `gates/pair_gate.py` | `pair-gate.md` |
| Version N+1 written from N by text replacement, with proof that the shots you did not touch rendered the same picture | `cutlist.py bump --replace --previous-film` → `out/cutlist_bump.json` · `identity frames` · `identity colour` (≤ 0.5 ΔE) | `tools/cutlist.py`, `gates/identity_gate.py` | `identity-and-bump.md` |
| A booth loop that restarts on a matching picture instead of a dip — when the edges line up | `export.py --preset booth_loop --closure hardcut` (Sobel column-profile correlation, score reported, dip fallback) | `tools/export.py` | `loop-closure.md` |
| The failures a mean misses: a single-frame jump, a pan that moved one half of the frame, a roster that changed between two stills | `motion_diag.py --spikes · --pan-halves · --roster` (+ spikes as a WARN in `motion traced`) | `gates/motion_diag.py` | `motion-scans.md` |
| Every build as a take — wall time, frames, GL path, scene hash, gates — kept with its scene and film until the review is locked | `out/takes.jsonl` · `takes.py list / time / annotate / prune --after-lock` · `.history/takes/<n>/` | `build_film.py`, `tools/takes.py` | `takes-ledger.md` |
| Text that fits its box at every second, draw-on strokes that reach their end, a caption lane that may own its shape when it speaks in clauses | `text overflow` (scroll box ≤ client box + 3 px, browser-measured) · lint `dash_nonscaling_stroke` · `caption shape` explicit limits | `gates/overflow_gate.py`, `gates/lint_scene.py`, `gates/overlay_gate.py` | `text-fit-and-draw-on.md` |
| Every sound proven on its frame after the mux; hand-placed moments that sit on the beat while landings sit on their words | `cue sync` (≤ 1 ms, high-passed cross-correlation in the finished audio) · `sfx_place.py` beat snap for unanchored sync points | `audio/cues_check.py`, `gates/sfx_gate.py` | `cue-sync.md` |
| A fast card slide, or a push on an establish-push film, that smears the way a camera would — only where the picture moves, and the same on every render | `render_frames.js --shutter 240` (k real sub-frames per measured window, averaged by `tmix`; receipt `shutter`) | `render_frames.js`, `gates/motion_diag.py` | `motion-blur-shutter.md` |
| Four tones the film rests on and a speed ladder it moves at | `design.md tones:` · `palette tones` · `seq quantized` playback rates | `gates/skin_gate.py`, `gates/motion_diag.py` | `palette-tones-and-speed-contrast.md` |
| A shot's own contract read against its rendered frames: words that may never show, the figure it must trace, the study it borrows | `shots.js spec{}` · `spec forbidden` · `spec claims` · `spec references` | `gates/spec_gate.py` | `shot-spec.md` |
| Two looks judged as a cut — the same shots, stacked on one clock | `pilot.py A B --shots 3-6` → `out/pilot.mp4` + sheet | `tools/pilot.py` | `pilot.md` |
| The lesson each step was built on, printed where it runs; a delivery that lists the decisions a person made | `lessons.py <step>` (`--md`: all 19 steps) · `build_film.py` stage lessons · `DELIVERY.md → Decisions kept manual` | `tools/lessons.py`, `tools/export.py` | `lessons-and-decisions.md` |

¹³ the hold window and the limits of `hold declared` and `hold still`: `hold-doctrine.md`.

## v5.3 — five themes

A check is switched on by its key or file. Without it the row passes as not configured and the film is
drawn, linted and judged as on 5.2.6, apart from what the changelog lists under Changed and Fixed. Among those:
every encode is BT.709, limited range, tagged (`tools/colour.py`, `delivery-colour.md`); a `looks:` block in
`design.md` is read as written (`looks-per-shot-type.md`); and `voices even` reads the 1.2 s spread of a take two
ways, on the fixed grid of 5.2 (`voice_spread_db`, 8 dB) and on speech-only windows (`voice_spread_speech_db`,
12 dB). A film with `product_camera` or a `narration` block is judged on the speech-only reading; any other film
fails a take on spread only when both readings are over their limits (`audio-carve-and-beats.md`).

1. **Narration that sounds like a person.** One standard: one person telling a colleague what happened and what
   the product did. It fails as an advert (fragments, slogans, "not this, that", three beats and a product name)
   and as a memo (one flat fact per sentence, every sentence the same shape). `narration_lint.py` checks the
   script before any speech is made and QA repeats it. The check cannot hear, so a person reads the script aloud
   before sign-off, every time. Each line is sent once; a changed line is re-voiced on a held clock.
   → `narration-writing.md`, `takes-and-revoice.md`, `voice-check.md`
2. **Product screens shown whole.** The locked camera, marker highlights, the page's own scroll, cuts and
   dissolves, and rows that keep shots clean (`python gates/shot_edges_gate.py --luma <film.mp4>` lists a film's
   cuts and brightness events). A caption burned in over a product screen lies on a blank part of it (no QA row
   measures this), or its phase is `"drop"` in `scenes/captions.json`, as is a phase whose words the screen itself
   spells out; one line stays in the lane, because an `.srt` with no cue fails `captions`. A dropped phase is in no
   caption file the build writes: `tools/captions_srt.py` and `tools/captions_ass.py` take `--all` and write every
   group; give that file another name, because `caption timing` holds the film's own `.srt` to the lane.
   → `product-camera.md`, `joins-and-page-fades.md`, `shot-hygiene.md`, `captions-and-overlays.md`
3. **Claims, labels and release.** Claims are checked in both directions, and a measured time says where its
   clock starts, how many runs, their range and which run is shown. The brief answers five labels: synthetic
   data, a rebuilt interface, a time-lapse, a draft mark, small print on the close. Nothing is cleared by default:
   the ledger records what a voice and a clip really are and who confirmed it. A generated voice may be shown to
   internal and customer audiences, and publishing needs a person's record that its terms allow it; any video
   that is not the product recording is third-party until its licence, what it shows and who is in it are on
   record. → `claims-and-wording.md`, `media-ledger-and-export.md`, `third-party-footage.md`,
   `public-release-check.md`
4. **Story and versions.** Problem, capability, proof and result on every product beat; how the work is done
   today, with a source; a close on what changed for the customer; a hard length cap. From one edit: a cut-down
   (`tools/cutdown.py`, `tools/poster.py`), a no-name cut (`tools/name_scrub.py`), a second-language cut
   (`tools/lang_clock.py`, `build_film.py --variant`, `qa_film.py --variant`). → `story-structure.md`,
   `cut-downs.md`, `generic-cut.md`, `second-language.md`
5. **Real footage and photographic 3D.** Real footage where a camera could have stood, a 3D scene where it could
   not (`lib/world3d.js`, `lib/filmback.js`); camera footage through `tools/ingest.py`, look recipes, a living
   still (`tools/living_still.py`); a quiet label on a blank area (`OVL.plate`, placed with
   `tools/blank_areas.py`); a motion `register` per audience.
   → `real-footage-and-3d.md`, `broll-ingest-and-grade.md`, `living-still.md`, `capability-labels.md`,
   `motion-register.md`

The v5.3 gate rows, beside the ones in the footnotes above. `python qa_film.py` runs the `full` profile (every
module in `gates/`), the only verdict on a film; `--profile picture` runs up to 18 modules that judge the look,
`--profile words` four that judge wording, `--only a,b` a scoped run. The built-in rows run in every profile, and
CREDIT last: it enforces the explicit creator-credit preference.

| Rows | Profiles | Switched on by |
|---|---|---|
| `narration lint` · `narration devices` · `narration terms` · `narration signoff` | words, full | `qa.json` `narration` (a glossary alone: `narration terms`) |
| `voice heard` · `voice sync` | full | `qa.json` `voice_check` and a local speech model |
| `camera locked` · `camera runs` · `highlight fit` | picture, full | `film.json` `product_camera` |
| `claim legible` (a warning only) · `edges clean` · `shot edges` · `luma steps` · `wordless hold` | picture, full | `product_camera`, or the row's `qa.json` block |
| `claims listed` · `claims sourced` · `absolutes` · `latency sourced` | words, full | a v5.3 key in `claims.json`, such as `numbers` or `not_claims` |
| `labels policy` · `screen terms` | picture, words, full | `film.json` `labels`; a glossary |
| `voice licence` · `footage vetted` · `people cleared` | full | a media ledger; `voice licence` also on a public film without one |
| `length cap` | every profile | `film.json` `max_length_s` |
| `cutdown joins` · `open frame` on a poster · `name scan` · `variant cues` | full | `cuts/*.json`; `"open": "poster"`; `never_on_screen`, `name_scan` or `product_camera`; `variants` |
| `overlay on blank` · `look register` | picture, full | an `OVL.plate` in the scene; `film.json` `register` |
| `broll grade` · `look continuity` (a warning only) | full | a graded b-roll clip; a shot of a clip marked `"broll": true` |
| `colour tags` · `colour round trip` · `edge columns` · `chart source` | picture, full | every film; a chart with `source` or another data-story key |

## Build and working rules

**How the pieces meet.** `build_film.py` runs plan (skin, timeline, seams, captions, chapters) →
preflight (doctor, disk, footage, lint, camera ladder, cues, storyboard, wording, canary) → render (software GL,
compositor sync, first-frame settle) → mix (carve, SFX stem, bus chains, bed envelope) → master → captions
(.srt/.vtt/.ass) → **credit** → ledger → sound sheet → exports (incl. reflow) → storyboard truth pass. The scene
loads only the libs it uses; overlays, marks, glass and captions live in screen space outside `#camera`; nothing
may filter the lane.

**Working rules (v5).** Write `seams.json` before the shots; 2–3 techniques per film (a dissolve counts as one, a
plain cut does not), one `gl` accent per act where the register allows it (≤ 0.5 s; in the `product` and
`boardroom` registers never over footage, and no reveal of the first or last still: `gl-transitions.md`,
`reveals.md`). One slam, one hero, one accent seam per beat. Light is a lamp, not a route; glass ≤ 2 panels; a
chart sits on a card. Inside a block `tl.set`, outside `MOTION.set`; per-frame hooks through `MOTION.onSeek`; never
`will-change` in a scene or a lib (the renderer waits two animation frames after every step and joins the chunks
at exact CFR). One type floor: labels 16 stage px (24 px at 1080p), body 18, headline 40. Marks on evidence only.
`events.jsonl` stays with the tape. Capture beats recovery: ask for `record_events.py` on every Windows take.
Everything the scene loads is a local file.

**Motion rules (v5.3).** An element that has arrived stays put. Continuing motion belongs to content that is
really changing. A camera move needs a destination. Passing the target and settling back is for physical objects
only. Animate together only properties with the same intent. The delay between items is shorter than one item's
animation. The focal element moves first. Exits are 40 to 50 percent shorter than entrances.
→ `references/motion-doctrine.md`, Part 5

For a final adversarial review, Claude must invoke the isolated `demo-qa-reviewer` agent. Codex reads
[`agents/demo-qa-reviewer.md`](../../agents/demo-qa-reviewer.md) in a separate no-edit review pass (use an
independent subagent when available). Both return the same evidence-backed ranked verdict contract.

## Reference index

Every file under `references/`, one line each.

**Start here**
- `picture-doctrine.md`: how a v5 film is put together
- `qa-gates.md`: every QA row, its module and its limit
- `qa-checklist.md`: the checklist for a v1 or v2 video
- `lessons-and-decisions.md`: the lesson behind each step
- `ffmpeg-gotchas.md`: read before debugging an encode

**Plan and story**
- `brief-storyboard-review.md`: brief, storyboard, review loop
- `story-structure.md`: the story fields, the cap, the budget
- `storyboard-start-end.md`: `start:` and `end:` per beat
- `reference-study.md`: craft bands from reference films
- `customer-proof-film.md`: the calm proof film
- `story-film-recipe.md`: the kinetic story treatment
- `honesty-audit.md`: narration against the screen
- `standing-preferences.md`: `tools/prefs.py`

**Words and voice**
- `narration-writing.md`: the standard, the check, the sign-off
- `takes-and-revoice.md`: takes, `tools/revoice.py`
- `multi-voice.md`: the cast, SCENES and PLACED
- `oci-speech.md`: OCI Speech voices
- `voiceover-and-sync.md`: v1 voiceover and time-fit
- `voice-check.md`: `voice heard`, `voice sync`, the sound sheet
- `second-language.md`: a second language on one edit
- `claims-and-wording.md`: claims, labels, the wording sheet

**Footage and camera**
- `real-pixel-footage.md`: shot log, clip kinds, the footage lane
- `product-camera.md`: the camera policy, markers, scroll
- `joins-and-page-fades.md`: dissolve, plain cut, page fade
- `shot-hygiene.md`: edges, shot ends, brightness, dead air
- `camera-moves.md`: moves of an establish-push film
- `cinematic-grammar.md`: shots, cuts and pacing
- `recording-native.md`: `events.jsonl`, cursor, idle detection
- `cut-list.md`: the edit as a text list
- `real-footage-and-3d.md`: real footage, `WORLD3D`, `FILMBACK`
- `broll-ingest-and-grade.md`: camera footage in, looks, grade groups
- `living-still.md`: a still with one moving region
- `third-party-footage.md`: licence, vetting, people
- `broll-scenes.md`: v2 b-roll scenes
- `map-and-cut.md`: v1, map and cut the lags
- `framing-and-zoom.md`: v1, framing
- `opener-outro.md`: v1, opener and outro

**Motion and devices**
- `motion-doctrine.md`: seams; Part 5, the motion rules
- `motion-register.md`: boardroom, product, showreel
- `motion-and-typography.md`: `MOTION`, `TYPO`
- `hold-doctrine.md`: move first, then hold
- `story-blocks.md`: `BL2`, `CHART`, `COMPARE`
- `blocks-catalog.md`: the v4 blocks, `BL`
- `titles-3d.md`: `T3D`
- `gl-transitions.md`: `GL`, `type: gl` seams
- `reveals.md`: `REVEAL`
- `light-depth-annotation.md`: `LIGHT`, `DEPTH`, `ANNOTATE`, `GLASS`
- `showreel-motion.md`: `REEL`
- `capability-labels.md`: `OVL.plate` on a blank area
- `captions-and-overlays.md`: caption lane, lower thirds
- `captions-karaoke-chapters.md`: karaoke, `.ass`, chapters
- `text-fit-and-draw-on.md`: text overflow, draw-on strokes
- `staging-and-reflow.md`: `STAGE`, vertical and square cuts
- `looks-per-shot-type.md`: one look per kind of shot
- `palette-tones-and-speed-contrast.md`: four tones, speed ladder
- `brand-kits-and-skins.md`: brand kit, skins
- `vfx-and-grading.md`: finishing, `grade_gate`
- `shot-spec.md`: `spec{}` on a shot

**Sound**
- `audio-mix.md`: mix and master
- `audio-carve-and-beats.md`: carved bed, presets, beat grid
- `audio-fx-and-sfx.md`: synthesized effects, voice chain
- `cue-sync.md`: every sound on its frame

**Render and checks**
- `deterministic-render.md`: the frame-by-frame render
- `lint-and-determinism.md`: scene lint, canary, golden frames
- `delivery-colour.md`: BT.709 on every encode
- `motion-blur-shutter.md`: `--shutter`
- `motion-scans.md`: spikes, half-frame pans, the roster
- `privacy-scrubbing.md`: masks, the chrome bar
- `privacy-leak-gate.md`: `leak_gate.py`, `mask_propose.py`
- `generic-cut.md`: a no-name cut, `name scan`
- `pair-gate.md`: end frame against start frame
- `frame-pairs-and-approvals.md`: `snapshot.py --pairs`
- `identity-and-bump.md`: version N+1, `identity_gate`
- `pilot.md`: two variants judged as a cut
- `span-render-and-review-sheets.md`: `span.py`, `review_sheets.py`

**Review and delivery**
- `review-pack-and-studio.md`: studio, review pack, sign-off
- `whole-cut-review.md`: first-viewer pass, one-line notes
- `takes-ledger.md`: every build as a take
- `media-ledger-and-export.md`: ledger, export presets
- `public-release-check.md`: release check, draft, delivery
- `cut-downs.md`: `cutdown.py`, `poster.py`
- `loop-closure.md`: `--closure hardcut`
- `credit-footer.md`: the end-screen credit
- `disk-and-cleanup.md`: `tools/clean.py`
