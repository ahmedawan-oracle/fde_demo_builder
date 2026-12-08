# Motion and typography — `lib/motion.js` (`MOTION`) and `lib/typo.js` (`TYPO`)

Eased, composable keyframes that still obey the film clock. GSAP supplies the easing and the timeline
algebra; `MOTION` makes every timeline a paused object that `seek(t)` sets, so the same `t` gives the same
pixels in any worker, in any order. `TYPO` builds the type devices on top of it. Fonts are local (Georgia ·
Arial · Segoe UI · Consolas); sizes are for the 1280x720 stage.

## MOTION — the clock adapter

```html
<script src="../node_modules/gsap/dist/gsap.min.js"></script>   <!-- npm i gsap; never a CDN -->
<script src="lib/motion.js"></script>
<script>
const title = MOTION.block('title', (tl, el, api) => {
  tl.fromTo(el.querySelector('h1'), { y: 40, opacity: 0 }, { y: 0, opacity: 1, duration: 0.6, ease: 'power3.out' });
  tl.fromTo(el.querySelector('p'), { y: 16, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, ease: 'power3.out' }, 0.25);
}, { el: $('#titleCard'), start: 0, end: P.nb, exit: 0.4 });   // the title leads, the line follows 0.25 s later; then the card holds
function frame(t) { /* lane, camera … */ MOTION.seek(t); /* captions … */ }
</script>
```

The 5.2 version of this example ended on a slow push of the whole card (`scale` 1 → 1.048 over 4 s, 1.2 %/s). Under
the v5.3 motion rules an element that has arrived stays put, so a new film leaves it out: the card lands its two
lines and holds, and `hold_gate` measures the stillness (`hold-doctrine.md`).

| API | What it does |
|---|---|
| `block(id, build(tl, el, api), {el, start, end, exit, seed, hide})` | mounts one paused timeline; `build` runs once, synchronously; `api.exitAt` = where the exit segment starts; outside `[start, end)` the element is hidden by visibility, so hard cuts cost nothing; a second block with the same id replaces the first |
| `seek(t)` | sets every mounted timeline to its local time, then runs the seek hooks |
| `onSeek(fn)` | per-frame hook for libs that need a callback (cursor, HUD) — GSAP suppresses `onUpdate` on a time-set |
| `set(target, vars)` | an immediate set that renders now; a bare `gsap.set` does nothing under the paused ticker |
| `rng(seed)` | the only randomness a block may use (mulberry32; the same generator REVEAL uses) |
| `arrive(tl, el, at, {dy 24, scale0 .985, dur .5})` · `leave(tl, el, at, {dx −120, dur .36})` · `cascade(tl, els, at, {gap0 .06, decay .84, cap .5})` | the shared entrance (power4.out, 0.5 s), exit (power4.in, 0.36 s by default: pass `dur: 0.25`–`0.3` for an exit 40 to 50 percent shorter than the entrance) and waterfall (items of 0.42 s, gaps 0.06 s × 0.84ⁱ, group offset capped at 0.5 s) |
| `EASE` | the vocabulary every lib shares: push `sine.out`, pan `sine.inOut`, reveal `power4.out`, exit `power4.in`, settle `power3.out`, expo `expo.out` — mirrored in `grammar.js` `EASE_NAME / EASE_FN / easeFn` |
| `get / remove / list` | inspection; `list()` gives `{id, start, end, dur}` per block |

Rules that keep a block seek-safe: every tween is a `fromTo` with explicit from-values (a bare `.to()` reads
its start from whatever the first-rendering worker saw); the DOM's inline state at mount equals the first
from-state; no zero-duration tweens — a hard cut is a 1/60 s tween with a step ease that is 1 on the cut
frame; nothing outside the block root is touched at local 0; 2D transforms only (`force3D:false` — measured
68 dB PSNR run-to-run on a 0.9 → 1 button press until it was set); no `will-change` on anything (a promoted
layer rasters at a scale picked from its transform history — 46/76 frames differed on a settling glass panel);
per-frame text or paint goes through a GSAP property plugin whose `render(ratio)` is pure. Any immediate
write outside a block goes through `MOTION.set` — a bare `gsap.set` never renders under the paused clock
(`typo.js` slam / heroWord pivots were the live case). Lint forbids `gsap.ticker` play, `.play()/.resume()`,
`repeat: -1`, timelines on the global clock (`timeline_autoplay`) and `will-change` (`will_change_layer`).

## TYPO — text that moves on the clock

Every builder is `TYPO.<name>(tl, el, opts) → {start, end, …}`, called inside a block build; it splits the
text once (`.ty-w` wrapper for transform + blur, `.ty-i` child for opacity + colour) and chains on `state.end`.

### Tokens (`TYPO.tokens`)

| Group | Values |
|---|---|
| size | display 64 · 44 · 32, body 22, label 16 (16–18 — 16 stage px / 24 px at 1080p is the legibility floor for every label, kicker and tick), hero word 0.16–0.22 h (115–158 px) |
| weight / tracking | display 400 −0.01 em · label 500 +0.12 em caps · hero 700 |
| colour | navy #082A34 / #204A56, ink #E9F3F9, cream #ECDEC3, coral #E56B5E, mint #81A9AB, gold #E8C874 |
| motion | entry 0.55 s power3.out, blur 3.5 → 0 px, travel 36 px; exit 0.30 s power4.in lift 22 px; stagger 0.06 s × 0.84ⁱ ≤ 0.5 s |

### Builders

| Builder | What the eye sees | Numbers |
|---|---|---|
| `centerBuild(tl, line, {times \| gap, mode})` | words arrive one by one from the right with a short blur; in `'run'` mode (default) the visible run stays centred — shown words glide left by half the new word's measured width; `'slot'` slides each word into a fixed layout | 36 px, 0.55 s power3.out, blur 3.5 px; gap 0.12 s or one `times[i]` per spoken word |
| `swap(tl, host, {to, matchCut})` | a phrase replaced: outgoing lifts and fades, incoming rises in under it | out 22 px / 0.30 s power4.in; in from +22 px / 0.42 s power4.out, 0.15 s later |
| … `matchCut: true` | shared leading/trailing words stay put; only the differing run swaps, inside a cell whose width glides so the line re-centres by a few px instead of jumping | cell wA → wB over 0.42 s power3.inOut |
| `stagger(tl, el, {by: 'char' \| 'word'})` | letters or words waterfall in, gaps tightening | rise 18 px, 0.42 s power4.out; 0.06 s × 0.84ⁱ, cap 0.5 s; spaces take no slot |
| `scramble(tl, el, {dur, seed})` | glyph soup resolves left → right into the text; soup in mint, locked glyphs in ink | 0.6–1.0 s (default 0.8), 15 glyph changes/s, seeded by a hash of the text; each slot pre-sized to its final glyph |
| `slam(tl, el, {kicker, hold})` | a 1–3 word hit lands on its spoken word | scale 1.12 → 1 over the 0.165 s pulse (expo.out), opacity snaps in 0.05 s; kicker label 0.25 s earlier; `hold: <seconds>` adds a 1.2 %/s push after the hit and is off unless given. Leave it off: an arrived title stays put (v5.3) |
| `shimmer(tl, el)` | one light band sweeps across the glyphs | 0.9 s sine.inOut, gold band at 100°, 16 % wide; works across a split line |
| `heroWord(tl, line, {word})` | one word promoted: colour, weight, a little bigger | coral, 700 set at build (no reflow), scale 1.08 over 0.35 s; `weightAt: 'promote'` snaps the weight at the hit inside a pre-sized slot. The scale reserves no room, so a long word closes the space to its neighbour: pass `scale: 1` for it. On a line whose tracking is below zero (the display token is −0.01 em) the bold word can make two letters touch: set the tracking of that headline to 0 |
| `fit(el, maxWidth, {min 24, max 64})` | a long title shrinks to its column before frame 0 | 0.5 px steps, canvas-measured, no layout pass |
| `lockup(tl, host, {kicker, title, sub, build, fit, sizes})` | kicker → title → rule draws → sub | kicker at the label token (16 px; `sizes.kicker` sets another size) rising 12 px / 0.4 s; title rise + blur 0.55 s (or `build: 'center' \| 'stagger'`); rule scaleX 0 → 1 over 0.5 s power4.out at title + 0.42; sub rises 16 px / 0.5 s, 0.2 s after the rule |

`TYPO.enter / exit` are the shared entry and exit every builder uses; `TYPO.measure(text, font)` is the
synchronous canvas `measureText` behind run-mode glides, match-cut cells, scramble slots and `fit`. The
`typoPaint` GSAP plugin (`tl.to({}, {duration, ease, typoPaint: fn})`) calls `fn(u)` on every render —
forwards, backwards, on a worker jump — for effects that must rewrite text or backgrounds over time.

### Rules

1. **Key to words.** `at` / `times` come from `wt(phase, word)`; a title word lands as it is spoken. Never
   animate the caption lane or lower thirds with these builders — they have their own grammar.
2. **One builder owns a line.** Chain effects on one line in one block build (`heroWord` after `centerBuild`
   shares the split). `shimmer` after `heroWord` on the same line is not allowed (the colour is still
   tweening); put the second effect on a second element.
3. **Layout is final before frame 0.** Splits, slot widths and fits happen at build; only a match-cut cell
   changes a line's geometry mid-shot. Build after `document.fonts.ready` when the scene declares
   `@font-face src: local()` faces (the renderer waits; blocks built at script load do not).
4. **Blur on the wrapper, opacity on the child**, filter cleared when the blur reaches zero so settled glyphs
   stay crisp at DPR 1.5. Blur windows ≤ 0.6 s — a full-frame filter costs render time.
5. **Per-character splits lose kerning pairs.** Use word splits for display serif lines, char splits for
   short hits and mono labels.
6. **Seeded only.** The same seed renders the same soup forever.
7. **Footage is sacred.** These builders draw on recreated cards and screen-space layers; nothing touches
   `#camera` or the footage lane.

### Doctrine fit

Entries ≤ 0.8 s (longer = a stagger), exits 40 to 50 percent shorter than entries (5.2 said ≈ 75 % of them),
siblings share one ease and duration. A word swap is a `y` move and a slam is a `z` arrival — spend them where
the vector law allows (one reserved vector per act). A run-mode build on the title card, one match-cut swap and
one slam is a full trailer's worth of type.
`look register` fails `TYPO.slam` and `TYPO.scramble` in the `boardroom` register (`motion-register.md`).

### Motion rules (v5.3)

Eight rules for everything these two libraries animate. They are text, not new code: `lib/motion.js` and
`lib/typo.js` are unchanged in 5.3, and where a default differs from a rule the option to set is named. The full
wording is in `motion-doctrine.md` Part 5.

1. **An element that has arrived stays put.** A line lands and holds. No scale tween runs on a card after its
   last landing, and `slam`'s `hold` push stays off.
2. **Continuing motion belongs to content that is really changing.** A `scramble` that is still resolving, a rule
   that is still drawing, a figure that is still counting (`BL2.countUp`). Not a line that has finished.
3. **A camera move needs a destination.** These builders do not move a camera; a block that scales its whole card
   for the length of a hold is a camera move with no destination.
4. **Passing the target and settling back is for physical objects only.** Type decelerates into place on
   `power3.out` or `power4.out` and stops. No `back`, `bounce` or `elastic` ease on a word or a panel.
5. **Animate together only properties with the same intent.** Travel, blur and opacity of one word's entry are one
   intent. `heroWord` is chained after `centerBuild` on a line it has landed, and `shimmer` is not put on a line
   whose colour is still tweening (rule 2 under "Rules" above).
6. **The delay between items is shorter than one item's animation.** `stagger` and `cascade` do this by default:
   gaps from 0.06 s, items of 0.42 s. `centerBuild`'s gap is 0.12 s under a 0.55 s entry; with `times` keyed to
   spoken words the gap is the speech's own.
7. **The focal element moves first.** The headline leads and its sub follows. `lockup` and `slam` bring a small
   kicker in ahead of the title; that order is the builders' own and is unchanged.
8. **Exits are 40 to 50 percent shorter than entrances.** The tokens already are: entry 0.55 s, exit 0.30 s.
   `swap` keeps its own pair (out 0.30 s, in 0.42 s), and `MOTION.leave` (0.36 s by default) takes `dur`.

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

## Lint and test

`gsap.min.js` under `node_modules` is a known library (left unlinted); `lib/motion.js` parks the global
timeline with `pause()` by design; `typo.js` injects one layout-only `<style data-typo>` and uses a 2D
canvas for measurement only. Both libs lint with 0 errors. Test any scene that uses them: render twice with
one worker, `ffmpeg -f framemd5`, diff empty; then the seek canary (step vs jump vs shuffled inside one
page, PNG hashes equal).

Since 5.3 the lint also reads the `tl.to / from / fromTo / set` calls of a block for seek-order hazards and
reports them as warnings (the `tl_…` rules: two tweens of one property that overlap, a zero-duration write inside
a running tween, a `fromTo` that hides its target and never brings it back, a zero-duration hide at time 0).
The docstring of `gates/lint_scene.py` lists them (`lint-and-determinism.md`); a line is waived with a `lint-allow`
comment that names the rule.
