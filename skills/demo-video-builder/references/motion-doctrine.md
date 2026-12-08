# Motion doctrine: seams, the current, carriers (v5)

How a film feels like one camera move instead of a stack of slides. The law is in Part 1, the catalog
and its numbers in Part 2, the ledger + gate in Part 3, performance between seams in Part 4, the motion rules
added in v5.3 in Part 5. Code:
`scripts/film/lib/seams.js` (`window.SEAM`), gate: `scripts/film/gates/seam_gate.py`, ledger template:
`scripts/film/templates/seams.example.json`. Everything measured on the 1280x720 stage (12 % = 153.6 px).

**Which films Parts 1 to 3 apply to (v5.3).** They describe seams that move a layer. On a film whose
`film.json` says `"product_camera": "locked"` (what a new film gets) the recorded product screen never moves, so
every vector seam on this page is a technique between two cards. Product shots are joined by a plain cut inside
a run, and a time skip, a change of surface or a card next to the product by the ledger's dissolve; the seam lint
refuses any row that scales or moves the footage layer, and `camera locked` fails it
(`joins-and-page-fades.md`, `product-camera.md`). An `establish-push` film and a film with no key read this page
as before.

## Part 1 — The vector law

How a scene leaves decides how the next one arrives:

1. **Axis** — x stays x, y stays y, z stays z across the cut.
2. **Direction** — never mirrored. On z the direction is the sign of d(scale)/dt: growing = push,
   shrinking = pull. The classic violation is a pull-back exit answered by a grow-from-small entry.
3. **Speed** — matched through mirrored eases: exit `power4.in`, entry `power4.out`, same distance; the
   incoming side is already past the half of its notional path when we see it.
4. **Phase — by shot type.** On a footage match-cut the cut lands mid-motion on BOTH sides: a product screen
   that settles and then cuts, or an entry that starts from rest, is a dead beat (`seams move` measures exactly
   this). A recreated or explainer beat owes the cut something else: a *still*. It moves first — every landing
   inside the first part of the beat — and then holds, with nothing but a declared background drifting, so the
   frame the next cut lands on is the end state the storyboard wrote and the reviewer approved. The hold is
   declared as a fraction of the beat (`hold: 0.6` — the last 40 % is still), **required on recreated beats,
   forbidden on footage match-cuts, optional on a footage shot that ends settled**. `hold_gate` measures the
   stillness; `seams move` skips the cut that ends a held segment because the hold owns that frame. The cut still
   lands on a word either way — what changes is which side carries the motion. → `hold-doctrine.md`
   A locked film has no footage match-cut: both sides of a product join stand still, through a cut or a dissolve.

**The current.** A film picks one direction for every ordinary seam — house default LEFT (`x-1`). The other
vectors are reserved and spending one means something; spend at most one per act:

| Vector | Meaning in a demo film |
|---|---|
| `x-1` the current | next beat, neutral progress: title → footage, footage → footage |
| `y-1` upward | elevation: the conclusion / close card rises above what came before |
| `z+1` push (zoom-through) | deeper into the same thought: a headline that becomes its detail |
| `z-1` pull (inverse zoom) | ARRIVAL: the answer, the payoff, the held end state lands |
| a scale burst | leaving a world — rare, usually once, at a chapter boundary |

Consecutive seams never oppose each other (ping-pong reads as an error); a direction change needs a
visible cause (`cause: "click" | "chapter" | "impact"` in the ledger row).

On a locked film these vectors are spent between cards only. Title → footage and footage → card are dissolves, in
which the card fades over the standing screen; footage → footage is a cut inside a run or a dissolve.

**Carriers.** The eye follows objects. The strongest seams hand one concrete thing across the cut at
matched position and velocity: the typed question plate becoming the sent message, the lower-third label,
an odometer figure that becomes the on-screen number, a cursor mid-path. Carriers land on something that is
really in the recording — never carry a synthetic element into the product frame as if the product drew it.
Tolerance: 12 px centre, 5 % size at cut ± 1 frame. With no natural carrier the scene heroes carry the
motion (partial travel + early fade, entry mid-flight). A crossfade carries nothing and is not a card technique.
On a locked film the ledger's dissolve (`joins-and-page-fades.md`) joins a product screen to the next one or to a
card: both stand still, so there is nothing to carry.

**Cause before effect.** Each move is launched by the last (click → press → release → flight → impact →
reveal); the effect starts ON the causing frame, big things rebound slower, small things snap, and a force
is the only licence to change direction. Only for recreated scenes: the recording owns its own causality.

Anti-patterns: a fade through the ground between scenes, or a dissolve the ledger does not declare; on a vector
seam, a footage exit that completes before the scene changes, and an entry from rest; a pull exit answered by
grow-from-small; the incoming scene's own pop-in under a z seam
(hold it composed for the first 0.5 s); reserved vectors used as variety; a reaction a few frames after its cause;
a recreated card still landing words inside its hold window (the hold gate's failure); a hold declared on a
footage match-cut. On a locked film also: any row that scales or moves the footage layer, and a slow push or a
drift on a held product screen.

## Part 2 — The catalog (lib/seams.js)

All helpers are pure functions of `t` returning `{out:{x,y,s,op,blur,visible}, in:{…}, phase}`; one side is
visible per frame (opacity < 0.04 counts as invisible). Numbers are the defaults.

| Helper | Vector | Exit | Entry | Notes |
|---|---|---|---|---|
| `SEAM.cutCurve(t, cut, {axis:'x', dir:-1})` | x / y | 12 % (153.6 px) on power4.in, 0.34 s, opacity power3.in to 0 (still 27 % one frame before the cut, gone on it) | from 12 % off at 0.35 opacity, power4.out, 0.42 s | the default boundary; `fadeFrac: 0.3` = hand form (gone by 30 % of travel) for word cascades; `blur` 8–10 optional |
| `SEAM.zoomThrough(t, cut, {blur:10})` | z+1 | 1 → 1.2 power3.in 0.2 s, blur 0 → 10, separate linear fade to 0.15 | 0.75 → 1 expo.out 0.5 s from 0.15 | headlines only; blur 18 for a full-frame surface |
| `SEAM.inverseZoom(t, cut, {blur:10})` | z-1 | 1 → 0.8, 0.21 s | 1.25 → 1 expo.out 0.49 s | arrival beats only; the incoming arrives composed |
| `SEAM.combined(t, cut)` | x-1 + z-1 | slide 12 % and 1 → 0.92 | arrives at 1.08 and slides home | when the previous beat ends pushed in and the next must open on the whole screen: both sides shrink |
| `SEAM.rackFocus(t, cut, {peak:12, dx:80, scale:1.06})` | x (small) + z+ | fully opaque, blur to peak (8–12, max 18) + lens breathing 1.06, power2.in 0.30 s | refocus power2.out 0.36 s, 1/1.06 → 1 | the one cut meant to be seen: same surface, new state; ≤ once per ~8 s, never mid-caption |
| `SEAM.waterfallCut(t, cut, nOut, nIn)` | x-1 per word | 0.34 s power4.in each, 0.18 s fade, +0.022 s stagger; last word dies 0.02 s before the cut | 0.30 s power4.out from 0.35, gaps 0.05 s × 0.84 | recreated text beats only; returns arrays |

On a locked film `SEAM.validate` refuses each of these six when either side is the footage layer (`#camera`,
`#camera-in`, `#clipWrap` and the lane's own elements); between two cards they are allowed as before. The notes
above that speak of a full-frame surface, of a beat that ends pushed in, or of the same surface in a new state
describe an establish-push or key-less film. Two row kinds added in v5.3 move nothing: `type: "dissolve"`
(0.3–0.8 s, default 0.5, ending on the cut; the incoming picture fades in over the opaque outgoing one) and
`type: "plain"` (a cut inside a run, with no window). What draws them is in `joins-and-page-fades.md`.

In-scene (no cut):

- `SEAM.cascade(t, t0, items)` — **arrivals snap, seams fade**: binary 0 → 1 visibility, whip from below on
  power4.out. heavy 70 px / 0.18 s then a 1-frame gap; word 45 px / 0.15 s overlapping 1 frame; light 40 px /
  0.12 s overlapping 2; `frag` (split final word) 70 px / 0.16 s. Group stagger capped at 0.5 s (delays are
  tightened, not durations). Key `t0` to `wt()`. Never on captions or lower thirds.
- `SEAM.nudge(t, t0, dist, 0.57)` — slow-fast-slow slide: power3.in 10 % of distance in 20 % of time, linear
  burst 65 % in 18 % (about 2× average speed — reveal new content here), power4.out tail 25 % in 62 % (≥ 3×
  the ramp). Reference 270 px: −30 @0.12 s, −210 @0.22 s, −270 @0.57 s. `SEAM.nudgePhase()` says which.
- `SEAM.carrier(t, cut, {from, to, lead:0.3, tail:0.6})` — rect covering the first third on power2.in before
  the cut, finishing on power2.out after, speeds equal at the cut. `SEAM.cursorHandoff(cut, a, b)` gives the
  two cursor legs; `SEAM.morphRect(t, t0, dur, A, B, rA, rB)` docks a container (0.6–1.2 s, old content gone
  in the first 40 %, new in the last 40 %).
- `SEAM.comma(t, action, {hold:0.45, dwell:1.0})` — stillness before climax: the result lands 0.3–0.75 s
  after the click / send, then stays ≥ 1 s (2 s dramatic): `SEAM.dwellOK(resultAt, shotEnd)`. Write the
  comma into the script too (`pause` after the question phrase): the narration is the clock.
- `SEAM.idle(t, t0, t1, {amp:0.012, period:2.2, N})` — only if a loop is unavoidable: ±1.2 % scale, phase 0
  at t0, fades over the last 20 % before a seam, 1/√N for concurrent idles.

Eases exposed: `EP2I/EP2O, EP3I/EP3O, EP4I/EP4O, EXPO_O, BACK_O(1.4–1.7)`. No bounce, no elastic.

Blur: 10 px for text, 18–20 px for a full-frame surface, never on something that must be read now; put blur
on the wrapper and opacity on the child (headless Chrome composites the pair badly on one element). Every
full-frame blur costs render time at DPR 1.5 — keep windows short.

## Part 3 — The ledger and the gate

Write `seams.json` before the shots: one row per cut (`seam: true` hand-offs are not cuts).

An establish-push or key-less film, where a vector may carry the footage layer:

```json
{ "current": "x-1", "seams": [
  { "id": "title→notebook", "cut": "P.nb", "technique": "cut-the-curve", "act": "demo",
    "exit":  { "selector": "#titleCard", "axis": "x", "dir": -1 },
    "entry": { "selector": "#camera",    "axis": "x", "dir": -1 } },
  { "id": "answer→close", "cut": "P.close", "technique": "inverse zoom-through", "act": "close", "cause": "chapter",
    "exit":  { "selector": "#camera",    "axis": "z", "dir": -1 },
    "entry": { "selector": "#closeCard", "axis": "z", "dir": -1 }, "opts": { "blur": 10 } } ] }
```

On a locked film the lint refuses both rows (`cut-the-curve slides and fades the product screen (#camera) through
the cut`, `inverse zoom-through scales and blurs the product screen (#camera) through the cut`). The same film
there:

```json
{ "current": "x-1", "seams": [
  { "id": "title->notebook", "cut": "P.nb", "type": "dissolve", "technique": "dissolve", "dur": 0.5, "act": "demo",
    "exit": { "selector": "#titleCard" } },
  { "id": "notebook->question", "cut": "P.ask", "type": "dissolve", "technique": "dissolve", "dur": 0.5, "act": "demo" },
  { "id": "question->answer", "cut": "P.answer", "type": "plain", "technique": "cut", "act": "demo" },
  { "id": "answer->close", "cut": "P.close", "type": "dissolve", "technique": "dissolve", "dur": 0.5, "act": "close",
    "entry": { "selector": "#closeCard" } } ] }
```

A dissolve side with a `selector` is a card that leaves (`exit`) or arrives (`entry`); a side with none is the
footage lane. The plain row declares the cut inside the run (the chat surface goes on from the question to its
answer) and writes nothing.

`cut` is seconds or a cue expression (`P.<phase>`, `P.<phase>_end`, `wt('phase','word'[,n])`, arithmetic);
a cue that does not resolve throws. On a film with a camera policy, a cue keyed to an occurrence its phase does
not reach (`wt('ask','the',3)` where the word is said twice) throws as well; without the key such a cue lands on
the phase start, as on 5.2.6. In the scene: `SEAM.build(ledger, TX)`, `SEAM.validate(rows)` at load,
then once per frame after the base state is drawn `SEAM.apply(t, ['#camera'])` — layers the scene composes
itself (the footage `#camera` wrapper) take `SEAM.offset(t, '#camera')` and add `x/y` to the translate,
multiply `s` into the scale and apply `op/blur`. On a locked film no row moves the lane, so that offset stays
null. `SEAM.windows()` / `SEAM.toJSON()` give export_timeline.js
the resolved rows for `out/timeline.json`, so the gate and the scene read one source of truth. A VO regen
moves every cut and every seam together; it also re-opens every seam — rerun the gate.

`gates/seam_gate.py` (qa_film.py plug-in):

| Gate | Checks | Threshold |
|---|---|---|
| `seam ledger` | axis + direction agree per row; no ping-pong between consecutive seams without a cause; cuts inside the film | WARN: > 3 techniques; > 1 reserved vector per act |
| `seams move` | per row, on the rendered film: dominant motion (phase correlation x/y, dominant scale z) in cut−0.1 s..cut−1f and cut+1f..cut+0.1 s has the ledger's sign; the cut frame is not a mix of its neighbours | static < 15 px/s on a 1920 frame (5 px/s at 640) or < 0.04 scale/s; speed ratio > 3 WARN; blend = both neighbours' structure in the cut frame |
| `seam flash` | frames within ±2 of every cut (timeline + ledger) | mean luma above BOTH neighbours by > 40, or > 235 while neither neighbour is |
| `stage ground` | html/body/#stage declares an opaque background | static |
| `idle wobble` | `Math.sin/cos(…t…)` feeding transform/left/top outside `data-diegetic`, scoped to `#clipWrap` — footage never wobbles; recreated layers may breathe through their own block timeline | WARN only |
| (`hold_gate`) `hold declared` · `hold still` | the held segments (`FILM.holds`, `shots.js hold:`): required on recreated beats, forbidden on footage match-cuts, nothing but the declared background moves inside the hold window; `seams move` skips the cut that ends a held segment | `hold-doctrine.md` |

**The two joins of a locked film (v5.3).** `seam ledger` accepts a `dissolve` row (0.3–0.8 s, one technique of the
budget of three) and a `plain` row (not counted in the budget) with no vector and no carrier. `seams move` leaves a
dissolve row alone and lists it in its detail (`N dissolve(s) left to shot edges and luma steps`): its test, one
side per frame with both sides in motion, does not fit a join that is a mix by design. The frames of the window
are read by `shot edges` and `luma steps` (`shot-hygiene.md`); when `luma steps` is not switched on for the film,
the detail says so and names what switches it on (`film.json` `product_camera`, or a `luma_steps` block in
`qa.json`), because nothing then judges those frames. A plain row keeps the test that the cut frame is one side
or the other. `camera locked` reads the same ledger and fails a row that scales or moves the footage layer; a
plain cut between two product surfaces is a `warn:` there.

**Shader seams (v5).** The registry has three backends — `transform` (the catalog above), `css` and `gl`. A row
with `"type": "gl"` names one of the seven GL transitions in `technique` (`chromaSplit`, `warpDissolve`,
`lightLeak`, `flashWhite`, `iris`, `slitScan`, `crossWarp`), a `dur` within 0.1–0.5 s and a `split` (share of the
window before the cut); it has no exit/entry vectors because the two sides are textures and the window IS the
transition. `SEAM.glSeams()` hands the resolved rows to `GL.cutTransition`; `export_timeline.js` writes them to
`out/timeline.json → glSeams`; the gate measures them in their window and exempts the two brightening kinds
from `seam flash`. gl techniques count toward the ≤ 3 per film; never between two product screens. Give a kind
that travels (`slitScan`, `crossWarp`, `iris`) a `cause`: the lint asks for one only on a shader whose name starts
with `whip`, `zoom` or `cinematic`, which none of the seven does. On a locked film the lint refuses the four
shaders that displace the picture (`crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve`) when their window lies
over a footage shot, and in the `product` and `boardroom` registers `look register` fails a shader row whose
window crosses a footage shot (`motion-register.md`). The honesty matrix and the numbers are in
`gl-transitions.md`.

`python gates/seam_gate.py probe out/<film>.mp4 <t>` prints the measured vectors around a time so a row is
written from measurement; `--selftest` runs the synthetic film. Match-cut / morph rows (`type`) carry a
`carrier` and skip the vector checks. The final MP4 may sit one frame off the clock after mux; the gate snaps
to the real picture change within ±1 frame. Stage ground: the mid-cut opacity dip (0.35 ignition, 0.15 floor)
composites over whatever is behind — paint html/body/#stage, never leave the root transparent.

## Part 4 — Performance between seams

Idle loops (breathe, float, drift, glow pulse) are banned as a way to fill time; they read as the video
waiting. Every phase between an entry and an exit is owned by one named route:

| Route | Demo-film example |
|---|---|
| Staged reveals | title, rule, subtitle, caption each land on their spoken word |
| Camera with intent (an establish-push or key-less film) | establish on the whole screen, travel, arrive on what the voice names — by the next word. A locked film has no camera route on a product screen |
| Sequenced UI life | the real scroll runs, highlights step, a count ticks. On a locked film this is the route of every product shot: markers on the product's own words and the page's own scroll |
| Animated sequence | a card files into the stack, the data particle reaches the agent box and lights it |
| Cursor-led action | an oversized cursor (recreated scenes only) walks the eye to the click that ignites the beat |

A route owns the moving part of a phase, not all of it. A recreated beat moves first and then holds
(`hold-doctrine.md`), and on a locked film a product screen stands still between its markers and its scroll steps.
That is a held screen, not the video waiting: `no long freeze` lets it stand 6.5 s without a marker drawing or
leaving, a scroll step or a narration line starting. A stretch that runs longer gets real action (run the scroll,
step the highlight, cut to real footage, or shorten the beat and its words), never a camera move
(`product-camera.md`).

**Speed contrast (v5.1; an establish-push or key-less film).** A film where every real-motion clip plays at 1.0× has no tempo. Product footage reads best at
1.3–1.5× — a UI that answers briskly (the idle detector's ramps go further where nothing happens); people at ~0.8× — a face
at 1.3× looks nervous; the slowest beat of a film sits about 3× slower than the fastest. The speeds are set in the cut list
(`cutlist.py`, `speed` column, `--fit`) and `motion_diag`'s `seq quantized` prints every shot's rate so the ladder is read at a
glance (WARN outside 0.5–2.0×, or when every clip sits at the same rate). → `palette-tones-and-speed-contrast.md`
A locked film is shown as it was recorded: `seq quantized` still prints each rate and does not ask for contrast.
A wait that is played faster than it ran is declared on its shot (`time_lapse: true`; with a camera policy the
lint warns when a seq plays above ×2.0 at a constant rate without it), and whether the film labels it on screen
is the brief's decision (`labels.time_lapse`).

Test, inside the moving part of a beat: pause at any second — something meaningful is mid-flight. Inside its hold,
nothing is. Diegetic pulses (a spinner while the machine works) are allowed and die on the frame the result
lands. Flake fields are texture, not a route. Timing
intents: single entry ≤ 0.8 s (longer = a stagger of several elements), exit 40 to 50 percent shorter than the
entry (5.2 said ≈ 75 % of it; Part 5) except at a seam, where the technique's own lengths apply
(entry ≈ 127 % of exit), stagger ≤ 0.5 s with per-item 0.04–0.08 s, siblings share one ease and duration,
2–3 seam techniques per film and repeat them. Cameras, on an establish-push film: push 1.0–2.0 s, dwell ≥ 1 s, one
establish plus at most one more move per shot (`camera runs`) — see `cinematic-grammar.md`. A locked film has none.

Worked example (fictional Acme, an establish-push or key-less film): the title card rides the current into the
notebook (`cut-the-curve`, `#titleCard` → `#camera`), the notebook hands to the question on the same vector, and
the answer arrives on an inverse zoom into the close card (`z-1`, cause `chapter`): two techniques, one reserved
vector, and every cut lands with the picture moving.

The same film locked (the second ledger of Part 3): the title card dissolves onto the standing notebook, the
notebook dissolves to the chat because the surface changes, the answer follows the question on a plain cut inside
the run, and the close card dissolves in over the answer. One technique of the budget, no vector spent on the
product, and every product screen stands still through its join.

## Part 5 — Motion rules (v5.3)

Eight rules for everything a film animates. They are doctrine, not new code: 5.3 adds no motion library, and the
kit's defaults are what they were. Where a default differs from a rule, the rule names the option to set. How much
of the kit a film may use at all is its register (`motion-register.md`).

1. **An element that has arrived stays put.** A title, a card, a label, a figure or a product screen lands once
   and then does not drift, breathe or creep. `hold_gate` measures this on recreated beats (`hold-doctrine.md`); on
   a locked film `camera locked` reads it from the camera samples of every product screen. Some kit options still
   move an element after it has arrived, and a film that follows this rule runs none of them. On by default:
   `push` on a 3D title (1.2 %/s; `push: 0` holds it), the push of `BL2.sceneCards` (each card grows 3.5 % over
   its 3 s; `push: 0` holds it) and the push `BL2.twoLayers` runs after its landing (1.2 %/s, the shared number
   `BL2.N.push`). Off unless asked for: `hold` on `TYPO.slam`, and the idle helpers (`SEAM.idle`, `CAM.idle`).
2. **Continuing motion belongs to content that is really changing.** A figure that is still counting, a page that
   scrolls, a line that draws, an answer that streams, footage that plays: these move for as long as they change.
   A loop that only shows the film is still running does not (Part 4).
3. **A camera move needs a destination.** It ends on the thing the voice names, by the word that names it, and
   stays there. A push with no target is drift. A locked film makes no camera move on a product screen at all; an
   `establish-push` film makes one establish and at most one more move per shot and never zooms back out
   (`product-camera.md`).
4. **Passing the target and settling back is for physical objects only.** A key cap that is pressed or a chip that
   drops into a slot may overshoot: the key pill of `lib/hud.js` arrives on `back.out(1.6)`, and `BACK_O(1.4–1.7)`
   in `lib/seams.js` is for such a pop. Text, panels, charts and cameras decelerate into place (`power3.out`,
   `power4.out`, `expo.out`) and stop. No bounce, no elastic.
5. **Animate together only properties with the same intent.** Position and opacity of one arrival are one intent.
   A scale pulse that says "look here" is another: it starts after the arrival has finished, not on top of it.
6. **The delay between items is shorter than one item's animation.** Then a group reads as one gesture. The kit's
   cascade does this: gaps that start at 0.06 s and shrink by 0.84 per item under items of 0.42 s, the whole offset
   capped at 0.5 s. A gap as long as the item reads as a list being ticked off.
7. **The focal element moves first.** The figure or the headline the beat is about leads; its label, its rule and
   its supporting line follow.
8. **Exits are 40 to 50 percent shorter than entrances.** An entrance of 0.5 s leaves in 0.25 to 0.3 s. The type
   kit's pair is already there (entry 0.55 s, exit 0.30 s). `MOTION.leave` defaults to 0.36 s against
   `MOTION.arrive`'s 0.5 s: pass it `dur`. At a seam the technique's own lengths apply (Part 2).

**Pacing by kind of film.** The kind is `film.json` `genre`. The ceilings are the brief's, the beat lengths are
those of the film template of that kind, and the last row holds for every kind.

| Kind (`genre`) | Usual ceiling | Template (its register): plan | A product beat | A card beat | After a marker lands, hold |
|---|---|---|---|---|---|
| `walkthrough` | 180 s | `feature-walkthrough` (`product`): 90 s, cap 120 | 16–18 s, one feature each | 4–9 s | ≥ 2 s |
| `proof`, short | 150 s | `booth-trailer` (`showreel`): 36 s, cap 45 | 8 s | 4–6 s | ≥ 1.5 s |
| `proof`, long | 150 s | `customer-story` (`product`): 120 s, cap 150 | 13–20 s | 8–9 s | ≥ 2.5 s |
| `pitch` | 120 s | `pitch` (`showreel`): 90 s, cap 120 | one beat of 20 s | 5–9 s | ≥ 2 s on the result |
| `executive` | 150 s | none of its own: plan it on `customer-story`, or cut it down from a longer film with the `executive` recipe (140 s, `cut-downs.md`) | as `proof`, long: one question with its answer | as `proof`, long | ≥ 2.5 s |
| `social` | 60 s | none: cut it down from the finished film (`cut-downs.md`) | the point in the first six seconds | one line per beat | — |
| every kind | `max_length_s` is the cap that is enforced | — | 4–20 s (advisory) | 1.5–9 s (advisory) | a held product screen: 6.5 s at most without a marker, a scroll step or a new line (locked film) |

Narration runs at 1.8 to 3.0 words a second (`narration pace` warns outside that band and fails above 3.4);
`tools/budget.py` plans at 2.4 words a second plus 0.35 s per sentence break until a voice has been measured. A gap
between two narration phases warns over 2.0 s and fails over 2.5 s on a film with no music bed (`wordless hold`).
A dissolve lasts 0.5 s (0.3 to 0.8), a marker draws in 0.4 to 1.2 s, and a scroll step averages 800 px/s at most.

**From a note to an edit.** What a viewer says, the one change that answers it, and what that change leaves
alone. A review note is written with the same parts: the time, where, the problem, the exact change and what
stays (`whole-cut-review.md`).

| The note | The edit | What stays |
|---|---|---|
| "too fast" | slow the moving part only: a longer scroll step (`pxs` down or `dwell` up in `FOOT.withScroll`), a longer marker `draw`, a longer push `dur` on an establish-push film | the narration, the cuts and the playback rates |
| "it drags" | shorten the beat together with its words: cut or merge lines (`python tools/budget.py` lists the cheapest cuts), then re-time the beat | the pace of the voice. Motion is never stretched to fill a slot |
| "the titles drift" | hold: remove whatever still moves after the landing (`push: 0` on a 3D title, no `hold` on `TYPO.slam`, no scale tween on the card) | the entrance |
| "it feels like a slide deck" | carry one object across the cut and cut during a move: a carrier or a matched swap between two cards (`SEAM.carrier`, `TYPO.swap` with `matchCut`), a card seam that lands mid-flight | the order of the beats |
| "there is a jump at 0:41" | match position and speed across that join (`CAM.matchCut`, `CAM.velocityMatch`, a carrier within 12 px and 5 %). On a locked film both sides stand still, so look for a page parked on another scroll position (`y0`) or a brightness step (`python gates/shot_edges_gate.py --luma <film.mp4>`) | the cut time |
| "lifeless" | real action: run the scroll, step the highlight, play the real frames, cut to real footage, or shorten the beat and its words | the camera: no drift, no slow push, no idle loop |
