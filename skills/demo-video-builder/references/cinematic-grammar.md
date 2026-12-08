# Cinematic grammar for product films (v3; camera, cuts and motion revised for v5.3)

Measured rules that separate a booth-ready film from a screen recording with music.

## Story shape (2–3 min booth/session film)

| Act | Share | What happens |
|---|---|---|
| Cold open | 15–25 % | the **problem**: how the work is done today, with its source (`BRIEF.md` `## Today`). Real footage where a camera could have stood, a 3D or recreated scene where it could not (`real-footage-and-3d.md`); not a slide |
| Title + thesis | 5–10 % | the promise in one sentence, and whatever the brief decided to label (a synthetic-data tag, for example: `film.json` `labels`). No label has a default |
| The demo | 45–60 % | real product footage in persona acts ("THE ANALYST", "THE BUSINESS USER"), lower-third per act. Every product beat states its problem, the capability, the proof and the result |
| Turn / payoff | 10 % | the finding, and **what the product won't claim** (the trust beat) |
| What's next | 5–10 % | told as what comes next, never as available |
| Close | 3–5 % | what changed for the customer, in the customer's own terms (the brief's `outcome`), as one full sentence; the mandatory credit sits in its footer |

The kind of film (`genre`), the hard length cap (`max_length_s`) and the fields a product beat carries are in
`story-structure.md`. `python tools/budget.py` says, before any voice is made, whether the script fits the cap.

## Voices

Use two or three warm role-based voices: narrator for the story and turns, guide for product proof, and at most one
first-person customer persona. A fourth product voice is useful only when the product itself speaks. Edge TTS is the
default; approved OCI Speech `TTS_2_NATURAL` is optional. Speak on-screen text exactly as shown and leave a tight,
audible handoff between speakers.

How a line is written, the check that runs before any speech is made and the read-aloud sign-off are in
`narration-writing.md`. A generated voice is on record for internal and customer showings only. A public film needs
a person to record that the voice's terms allow publishing (`python tools/ledger.py voice --confirmed-by NAME
--terms-url URL`, `public-release-check.md`).

## Camera

`film.json` `"product_camera"` sets the policy (`product-camera.md`). A film with no key is read exactly as on
5.2.6, where a beat pushed in, held 2–2.5 s and pulled back in ~1 s.

**Locked (what a new film gets).**

- Every recorded product screen is shown whole at scale 1 and does not move: no push, no drift, no zoom.
- The eye is led by a marker over the product's own words, drawn from the word that names them (0.4–1.2 s to draw,
  at most two highlights at once), and by the page's own scroll.
- The scroll is the page's own, eased like a browser (`1 − (1 − u)³`): 800 px/s at most as the mean of a step,
  parked 1.0 s before the next step, landing 0.3 s before its word (`FOOT.withScroll`).
- A held screen is not a fault. It may stand 6.5 s without a marker drawing or leaving, a scroll step or a
  narration line starting (`no long freeze`). When a stretch still has nothing happening, the remedy is real action:
  run the scroll, step the highlight, cut to real footage, or shorten the beat and its words. Never a camera move.

**Establish-push (the legacy policy, for a film that asks for it).**

- Each product beat opens on the original full screen (1.0x) and pushes in once: ×1.3–2.2 in 0.9–1.4 s (sine-out
  for pushes, sine-in-out for pans and scrolls), onto the thing the voice is naming, landing on its word.
- One establish plus at most one more move per shot, no zoom in and back out (the 5.2 pull-back fails as a scale
  reversal), no move on a shot under 3 s, and only the first shot of a run establishes (`camera runs`).
- Nothing static for more than ~5 s. 5.2 gave a long read a slow push (2–3 %/s); real action is the better remedy
  here too.
- Browser-eased scrolls: `1 − (1 − u)³` over ~1.1 s, starting ~0.3 s before the word.

**Either policy.**

- Use clock-driven CSS/Canvas transforms or FDE camera primitives, which retain subpixel positions. Do not build
  camera motion from integer `crop`/`zoompan` steps, alternate between neighbouring crop rectangles, or add sinusoidal
  wandering. If the only source is a low-rate screenshot sequence, select a clean parked frame and hold it (on an
  establish-push film, move the camera over it deterministically) instead of duplicating frames to imitate a 30 fps
  recording.
- On a locked film both sides of a dissolve stand still. On an establish-push film end a shot at zero or near-zero
  camera velocity before a dissolve, or match its position and velocity into the next shot.
- Before delivery run `python gates/motion_diag.py --spikes out/<film>.mp4`, then `--pan-halves out/<film>.mp4 <t0>
  <t1>` over any stretch that looks wrong (two runs: `motion-scans.md`), and inspect every reported boundary.

## Pointer and clicks

- Capture real pointer telemetry where possible. With median stills, restore that path using `lib/cursor.js` so the
  cursor sits on the product pixels, and travels with them through a push on an establish-push film.
- Show a restrained click ring and short press response on meaningful actions. Keep the real response visible and
  place any click sound away from speech onsets.
- Never add a decorative click, move the pointer to an element that was not used, or imply a result the capture does
  not contain.

## Cuts

- Cut on the word that names the new screen.
- Locked film: product shots on one surface are joined by a cut. A time skip or a change of surface is joined by a
  dissolve of 0.3–0.8 s (0.5 by default) that ends on the cut: the incoming screen fades in over the opaque outgoing
  one, and neither is scaled or moved. A seam that scales or moves the footage fails the film (`camera locked`,
  `joins-and-page-fades.md`).
- Establish-push or key-less film: a hard cut on every screen change.
- A hand-off inside one take (still → real motion of the same screen, `seam: true`) is not a cut.
- Never cut to a flat, empty plate; if a card fades in, its first words must already be inked.
- A product shot does not start or end on a loading line, a spinner or a blank frame, and no frame edge or scroll
  stop cuts a line of product text (`shot-hygiene.md`).

## Motion (v5.3)

Eight rules for everything a film animates. They are text, not new code; the kit's defaults are unchanged. The
full wording, with the kit options each rule touches, is in `motion-doctrine.md` Part 5.

1. An element that has arrived stays put: no drift, no breathing, no slow push after the landing.
2. Continuing motion belongs to content that is really changing: a count, a scroll, a line that draws, footage
   that plays.
3. A camera move needs a destination: it ends on the thing the voice names and stays. A locked film makes none on a
   product screen.
4. Passing the target and settling back is for physical objects only (a pressed key, a dropped chip). Text, panels,
   charts and cameras decelerate into place and stop.
5. Animate together only properties with the same intent: an arrival finishes before an emphasis starts.
6. The delay between items is shorter than one item's animation, so a group reads as one gesture.
7. The focal element moves first; its label and its supporting line follow.
8. Exits are 40 to 50 percent shorter than entrances.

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

## Recreated scenes

Clock-driven HTML/Canvas (see `broll-scenes.md`): one accent colour, particle fields, odometer digits
(0.5–0.8 s), typed questions at 55–90 c/s in word chunks, lower thirds with a label + one line.
Recreate *ideas* (architecture, the problem), never fake the product UI inside the demo act. A story film shows
real footage where a camera could have stood and a 3D scene where it could not (`real-footage-and-3d.md`); the
stylised scenes suit the pitch and showreel registers.

## Trust

- Every spoken number is visible on screen at that moment and listed in `claims.json` with its source. The check
  runs the other way too: every number and every absolute word the film speaks, captions or draws is listed with a
  source (`claims-and-wording.md`).
- A measured time says where its clock starts (`zero_point`), how many runs were counted (`runs`), their range
  (`range`) and which run is shown (`shown_run`).
- If the product states a limitation, **use it** — the film's trust beat.
- No availability claims for pre-GA capability; what is not available yet is told as where the product goes next.
- A film is a draft until its owner approves it. `tools/release_check.py` gives three lists (no blocker, fix
  first, only the owner can confirm) and never says a film is safe (`public-release-check.md`).
