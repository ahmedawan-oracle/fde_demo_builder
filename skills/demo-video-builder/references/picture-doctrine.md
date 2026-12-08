# Picture doctrine — how a v5 film is put together (read this first)

A film is one HTML scene whose only input is the narration clock `t`. Everything the viewer sees is a pure
function of that number, drawn on top of, beside or between the recording's own pixels. This page is the
map: the four laws, the layers, the device vocabulary and when to spend which device. Every number here
was measured on the 1280x720 stage rendered at DPR 1.5 (1920x1080) on the software GL path.

## The four laws

1. **One clock.** Word times from `gen_vo_multivoice.py` are the clock; `wt(phase, word)` is the only way to
   say *when*. A scene exposes `__seek(t)` (full reset) and `__step(t)` (sequential) and nothing else moves it.
   GSAP timelines are mounted paused through `MOTION.block` and set per frame by `MOTION.seek(t)`; the ticker
   never runs. No `Date.now`, no `performance.now`, no `Math.random` (use `MOTION.rng(seed)`), no rAF outside
   the preview branch and the studio, and **never `will-change`** in a scene or a lib (a promoted layer rasters
   at a scale picked from its transform history; the lint refuses it). Proof: render twice with three workers
   while the machine is busy, `ffmpeg -f framemd5`, diff empty — on the Acme sample repeat builds with three
   workers each gave the same picture byte for byte, and 0 of 1631 captures differ between them
   (`out/seg_<name>.frames.json` holds the hash of every capture). One known limit, older than 5.3: a caption lane
   that is lifted, to clear an overlay or to lie on a blank part of a product screen, can be captured with a
   difference of up to three levels on a few dozen pixels of one frame, just after a word changes state. Measured
   while the sample still lifted its lane: the encoded film was the same byte for byte from build to build, and
   the capture record differed on two frames of 1631. The sample as shipped never lifts its lane.
2. **Real footage is sacred.** Product pixels are evidence. They are shown at one uniform scale and masked with
   small soft blurs — never recoloured, warped, grained or redrawn. How they are framed is the camera policy in
   `film.json` (`product-camera.md`):
   - **`locked`, what a new film gets.** Every recorded screen is shown whole at scale 1 and does not move: no
     push, no drift, no zoom. The eye is led by a marker over the product's own words (the one blend allowed on
     the lane: `.hl.mark`, multiply) and by the page's own scroll. Product shots on one surface are joined by a
     cut; a time skip or a change of surface is joined by a dissolve of 0.3–0.8 s in which the incoming screen
     fades in over the opaque outgoing one and nothing is scaled or moved (`joins-and-page-fades.md`). A seam
     that scales or moves the footage fails the film.
   - **`establish-push`, the legacy policy, for a film that asks for it.** A product beat opens full screen
     (~1 s), then pushes in once.
   - **No key.** The film is linted, drawn and judged exactly as on 5.2.6.

   An effect may pass over footage only inside a declared shader window ≤ 0.5 s, with at most 2 frames of
   visible tint on the footage side (a `lightLeak` or `iris` next to footage runs at `dur 0.5, split 0.15`,
   intensity 0.6). On a locked film the four shaders that displace the picture are refused over a footage shot,
   and in the `product` and `boardroom` registers `look register` fails any shader window that crosses one
   (`motion-register.md`). `grade_gate`, `look_gate`, `seam_gate`, `camera_policy_gate` and the lint enforce
   this; `GL.pass` throws on a footage texture and `GL.cutTransition` refuses a window > 0.5 s with footage on a
   side.
   **The one sanctioned exception: reveals.** `lib/reveals.js` may move, mask or particle-assemble the FIRST
   real still as the film opens (heroDive 0.9 s, assemble 1.2 s, irisFrom 0.5 s, lightWipe 0.7 s) and lift the
   LAST still as it closes (pullBack 0.9 s). Inside that window the still is only displaced — transform, clip,
   particle positions — never recoloured, grained or redrawn, and on the hand-over frame the footage lane shows
   the file plain. For every reveal that has a row in `reveals.json` (`reveals.md`), `reveal_gate` measures that
   frame pair (mean |ΔY| ≤ 1.0, fewer than 1 % of pixels moved by > 24 levels) and the still at `end` against the
   clip file (≤ 3.0), and fails the film otherwise. Scarcity: one reveal in, one reveal out, none between shots;
   the 0.5 s rule governs every other transition over footage.
   Since v5.3 a reveal is also a register matter: `look register` reads each of them as an effect over footage,
   so a reveal fails in the `product` and `boardroom` registers unless `qa.json` `look_register.allow` names it
   with a reason, and passes in `showreel`. The four film templates bring the product in on a dissolve from a
   card and use no reveal.
3. **Software GL by default.** `render_frames.js` launches Chrome on the software rasteriser
   (`--use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader --disable-gpu`): WebGL2 present, a DOM
   shot in 80 ms (157 ms through the laptop GPU), frames identical across machines, and the hardware frames
   differ from the software ones on every frame — so they are never mixed. `RENDER_GL=hardware` is for previews.
   Compositor sync flags are on by default (`RENDER_COMPOSITOR_SYNC=0` opts out); the first frame is captured
   until two captures agree (late local-font paint); every step is followed by two animation frames before the
   capture (the compositor must activate the step's writes — measured 98/1099 differing frames without it); the
   multi-worker join states each part's duration so the master is exactly CFR (`avg_frame_rate 30/1`). The
   receipt carries `gl` and `gl_renderer`. Details and numbers: `deterministic-render.md`.
4. **Honest numbers.** A figure shown by a block, chart or annotation equals the on-screen product figure
   listed in `claims.json`; derived figures (shares, deltas, totals) are never computed — every spoken number
   is its own claim. On a film whose `claims.json` uses a v5.3 key the check runs both ways: every claim listed is
   spoken and has a source, and every number and absolute word the film speaks, captions or draws is listed with a
   source; a measured time says where its clock starts, how many runs were counted, their range and which run is
   shown (`claims-and-wording.md`). Nothing private ships on trust: the leak gate reads the extracted stills and pages,
   a sample of each sequence and, when `qa.json` `leak.film_every` is set, frames of the finished film, and says
   how many frames it read (`privacy-leak-gate.md`). A name that must stay out of every frame is the job of
   `tools/name_scrub.py` and the `name scan` row (`generic-cut.md`).

## The layers (bottom to top, inside `#stage`)

| z | layer | who draws it | may touch footage? |
|---|---|---|---|
| 0 | wallpaper (`STAGE.mount`) | stage.js | — |
| 1 | `#camera` → `#clipWrap` footage lane (+ `CURSOR` as a sibling). Inside the lane: its highlights (`mark`, `line`, `box`, `row`, `tag`), which move with the page scroll; the page fade strips; and `#clipWrapIn`, the incoming shot of a dissolve | footage.js, camera.js | the lane IS the footage |
| 5–6 | recreated cards, `#cmp` comparisons, `#gl3d` 3D title | BL2, TYPO, T3D, COMPARE | never |
| 9 | `#reveals` plates (first / last real still) | REVEAL | displaces the still only inside its window |
| 30 | `#glx` GL transition canvas | GL via `SEAM.glSeams()` | only inside a `type: gl` row ≤ 0.5 s |
| 40 | `#ovl` marks, glass, light, charts, lower thirds, capability plates (`OVL.plate`, on a measured blank area of the product screen); `#cap` caption lane; `HUD` pill | ANNOTATE, GLASS, LIGHT, CHART, OVL, CAP | overlays only; no filter on the lane |
| top | `#black` head/tail plate, the mandatory credit | build_film.py, credit.py | — |

Overlays live in screen space, outside `#camera`, so a camera move (an establish-push film) can never move them
off safe. Marks are projected through the camera pose every frame (`ANNOTATE.projector`), so they stay on the
figure they point at. The pose does not carry the page scroll: on a page that scrolls, the lane's own highlights
follow the text and an `ANNOTATE` mark does not.

## The device vocabulary

| Moment in a film | Device | Lib | Reference |
|---|---|---|---|
| cold open, a number lands on its word | `BL2.countUp`, `TYPO.centerBuild`, `TYPO.slam` | blocks2, typo | story-blocks, motion-and-typography |
| the title | `TYPO.lockup`, or a 3D `T3D.shardTitle` (fallback `portalTitle`) | typo, title3d | motion-and-typography, titles-3d |
| the first real screen arrives | a dissolve from the card before it (`type: "dissolve"`). In the `showreel` register also `REVEAL.heroDive` / `assemble`, hand-over on one frame to the lane | seams, footage, reveals | joins-and-page-fades, reveals |
| product beat, locked film | lane: the whole screen at scale 1; `mark` / `line` highlights on the product's own words; the page's own scroll (`FOOT.withScroll`); `CURSOR` redraw, `HUD` keys | footage, camera, cursor, hud | product-camera, recording-native |
| product beat, establish-push film | lane: full screen ~1 s → one camera push; `CURSOR` redraw, `HUD` keys, idle ramps | footage, camera, cursor, hud | camera-moves, recording-native |
| point at a figure | on the product's own text, the lane's `mark` or `box`; on a `claims.json` figure or a logged click, `ANNOTATE.circle` / `arrow` / `box` / `underline`, `spotlight` glide, `label` | footage, annotate | product-camera, light-depth-annotation |
| name a capability over the product | `OVL.plate` on a blank area found by `tools/blank_areas.py` | overlays | capability-labels |
| a place a camera could film | camera footage: an SDR working copy, a look recipe, a living still for a held shot | `tools/ingest.py`, `tools/grade.py`, `tools/living_still.py` | broll-ingest-and-grade, living-still, third-party-footage |
| a place no camera filmed | `WORLD3D.create` + `FILMBACK.create` | world3d, filmback | real-footage-and-3d |
| a recreated card between beats | `BL2.decisionCard` / `receipt` / `twoLayers` / `sceneCards`, `GLASS.panel`, `LIGHT.bloom`, `DEPTH.planes` | blocks2, glass, light, depth | story-blocks, light-depth-annotation |
| a chart | `CHART.bars` / `line` / `kpiTiles` / `race` / `donut` — values are claim ids | charts | story-blocks |
| before / after | `COMPARE.split` / `wipe` / `pip`, both halves pixel-exact | compare | story-blocks |
| the cut between two cards | a `seams.json` row: cut-the-curve (default) · zoom-through · inverse · one `gl` accent | seams, shaders | motion-doctrine, gl-transitions |
| the join that touches a product screen, locked film | a cut inside a run (`type: "plain"`, or no row); a dissolve at a time skip, at a change of surface and next to a card (`type: "dissolve"`) | seams, footage | joins-and-page-fades |
| captions | `anchor` rail by default; `karaoke` on a spoken line that no screen shows; `kinetic` on recreated lines. Over a product screen a burned-in caption lies on a blank part of the screen, or its phase is `drop` (a question typed into the product is its own caption); one line stays on the rail, because the row `captions` fails a film with no cue. A dropped phase is in no caption file the build writes: `tools/captions_srt.py --all` writes every line, to a file under another name | captions | captions-and-overlays, captions-karaoke-chapters |
| the close | `TYPO.swap` → `TYPO.lockup`, then the card holds and the credit lands. In the `showreel` register also `REVEAL.pullBack` | typo, reveals, credit.py | reveals, credit-footer |

## Spending rules (scarcity is the style)

- **The register decides how much of the kit a film may spend at all.** `film.json` `register` is `boardroom`,
  `product` or `showreel`; `look register` holds the scene's device calls and the ledger's shader rows to it
  (`motion-register.md`). The rules below are the ceilings inside what the register allows.
- **2–3 seam techniques per film, repeated.** A dissolve counts as one of them, a plain cut as none. One `gl`
  accent per act at most; give a kind that travels (`slitScan`, `crossWarp`, `iris`) a `cause` (the lint asks for
  one only on a shader whose name starts with `whip`, `zoom` or `cinematic`).
- **One accent seam, one slam, one hero per beat.** Kinetic devices read as social reels when stacked.
- **One opener reveal per film**, in a register that allows one; iris and wipe are accents (≤ 25 % of cuts).
- **Light is a lamp, not a route**: bloom lands with its card and holds (peak .30, ceiling .45); a leak lives
  only inside a seam window ≤ 0.5 s; one sweep per beat.
- **Glass budget**: ≤ 2 panels on screen, never on the caption lane (stage y ≥ 570). Bloom on cards only.
  Measured cost: one panel + one bloom + one spotlight + one leak at DPR 1.5 ≈ 1.2 s/frame on software GL —
  keep these beats short.
- **A chart over white UI sits on a plate.** `lib/charts.js` draws light ink for the navy ground and no plate of
  its own, so the scene gives it one (the house plate: navy rgba(8,42,52,.92), r 14, pad 16).
- **Footage never wobbles; a card moves first and then holds.** Idle rules are scoped to `#clipWrap`. An element
  that has arrived stays put, and continuing motion belongs to content that is really changing: a count, a
  scroll, a line that draws (`motion-doctrine.md` Part 5, `hold-doctrine.md`). Inside the moving part of a beat,
  pause at any second and something meaningful is mid-flight; inside its hold nothing is. On a locked film a
  product screen holds between its markers and its scroll steps: 6.5 s at most without a marker drawing or
  leaving, a scroll step or a narration line starting (`no long freeze`). Past that it gets real action (run the
  scroll, step the highlight, cut to real footage, or shorten the beat and its words), never a camera move.
- **Entry ≤ 0.8 s, exit 40 to 50 percent shorter than the entry, stagger ≤ 0.5 s (0.06 s × 0.84ⁱ)**, siblings
  share one ease, and the delay between items is shorter than one item's animation.
- **Masks are small soft blurs** (`r = max(6, ceil(0.45 × text height))`), never white fills, never a redraw.
- **One legibility floor.** Labels, kickers, lower-third labels, receipt and chat text:
  **16 stage px minimum** (24 px at 1080p); body 18; headlines 40. `design.md → scale` (`label_min 16`,
  `body_min 18`, `headline_min 40`, `justify_below 16`) and `text_gate` carry the same numbers; the craft review
  of the sample measured 13–15 px kickers and labels unreadable at a booth distance. Chart type is set by
  `lib/charts.js` and sits under that floor: axis labels 14 px (13–16 through `axisPx`), ticks 13 px, values
  16 px. On a product screen the floor for a spoken figure is 28 px at 1080p (`claim legible`, a warning).
- **Lower thirds are flat**: a rule and two lines, no accent stripe, no radius above 4 px, no drop shadow (the
  design tokens ban all three); the ask beat's lower third is short so one voice owns the hero line.

## Timelines inside blocks

Inside a `MOTION.block` build use `tl.fromTo` with explicit from-values and `tl.set`; outside a block use
`MOTION.set` (a bare `gsap.set` is a no-op under the paused ticker). Per-frame hooks register with
`MOTION.onSeek(fn)` — GSAP suppresses `onUpdate` when a timeline is set by time. Per-frame text or paint goes
through a GSAP property plugin whose `render(ratio)` is pure (`typoPaint`, `b2num`, `b2txt`, `claimText`).
2D transforms only (`force3D:false`) and no `will-change` anywhere: a promoted layer re-rasters on Chrome's own
clock, at a scale it picks from history (glass panel: 46/76 frames differed run to run until the hint went).

## The build, end to end

BRIEF (the story keys, the camera policy, the register and the label decisions: `tools/brief.py --seed-film`
writes them to `film.json`) → look pass (`brand_kit.py` sheet or a skin from `skins/`) → STORYBOARD → sketch
sheet → lock → the narration: `python narration_lint.py`, `python tools/budget.py` against the length cap, the
read-aloud sign-off, then the voice → `build_film.py` (plan → preflight → render → mix → master → captions →
**credit** → ledger → exports) → `qa_film.py` (`--profile picture` = the 18 modules that judge the picture;
`--profile words` = the four that judge a wording change; `--only a,b` = a scoped run that is not a verdict;
`full` = everything) → studio taps → review pack → sign-off → export → `tools/release_check.py` (three lists,
never a yes) → the owner approves → `tools/deliver.py --approved-by "<the owner's words>"` moves one verified
copy and records the approval. A film is a draft until then. `tools/deliver.py` refuses a film whose picture
carries the Draft mark. The scene draws the mark while `film.json` says `"labels": {"draft": true}` and `status` is
not `approved`, and every build puts on record whether its picture has it: in the take, and in
`out/seg_<name>.render.json` the moment a render ends (a `--skip-render` build keeps the value of the picture it
reuses). A film whose record says the mark was drawn is refused whatever `film.json` says now, and no film is
delivered while `film.json` still asks for the mark. `tools/export.py` exports such a picture with a warning. So:
review the draft with the mark, get the approval, set `"status": "approved"`, render and check the film once more
(`python build_film.py`, not `--skip-render`), then deliver. `commands/new-film.md` walks it; `qa-gates.md` lists
every gate.

## Where the numbers come from

Every reference quotes what was measured, not what was intended: a software-GL DOM shot 80 ms; a glass beat
1.2 s/frame; the shard title 105 ms/frame with 4× MSAA (1390 ms with real transmission — not shipped);
cursor tracking 96.7 % within 6 px on the synthetic tape, ~50 % on a fast real one (so the tracker proposes,
telemetry decides); OCR 0.3–0.5 s per frame on the OS engine versus 25–40 s on the bundled model. The count
98/1099 in law 3 was taken on the 5.2 sample film; the 5.3 sample has 1631 frames (54.37 s). When you change a
device, re-measure and update the page that quotes it.
