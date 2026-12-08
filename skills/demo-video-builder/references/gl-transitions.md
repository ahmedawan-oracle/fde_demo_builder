# GL transitions — `lib/shaders.js` (`GL`) and `type: gl` seams

Two pictures in, one out, at a progress the clock computes. Every effect is a fragment program over RGBA8
textures, drawn on demand inside `frame(t)` — never in a loop. The render default is software GL
(SwiftShader behind ANGLE), so the pixels do not depend on the laptop.

## Which films may use a shader seam (v5.3)

A shader seam is an accent between cards. Two `film.json` keys now decide where else it may go: the motion
register (`look register`, `motion-register.md`) and the camera policy (`camera locked`, `product-camera.md`).
No film puts a shader between two product screens.

| The film | Between two cards | With footage on one side |
|---|---|---|
| no `register` key (a film made before 5.3) | allowed | allowed inside the ≤ 0.5 s rule below |
| `register: showreel` | allowed | allowed inside the ≤ 0.5 s rule |
| `register: product` | allowed | fails `look register` (an effect over footage), unless `qa.json` `look_register.allow` names the row with a reason |
| `register: boardroom` | fails `look register` (a GL accent) | fails |

The camera policy adds one rule in every register. On a locked film the four shaders that displace the picture
(`crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve`) are refused when their window lies over a footage shot,
which leaves `lightLeak`, `flashWhite` and `iris` next to footage.

The joins of a locked film are not shaders: a plain cut inside a run, and the ledger's dissolve
(`type: "dissolve"`) at a time skip, at a change of surface and between a card and the product
(`joins-and-page-fades.md`). The four film templates use those; only the booth trailer, a `showreel` film, keeps
one shader accent (`flashWhite` into its proof card).

## What a cut can be

| Transition | Window | What the eye sees | Numbers |
|---|---|---|---|
| `chromaSplit` | 0.25–0.5 s (0.35) | red and blue pull apart radially, the picture breathes 1.5 % in, the cut lands at the peak, channels converge on the new picture | offset 3.5 % of the half-frame at the edge, 5-tap smear, hard cut at u 0.5, envelope sin²(πu) |
| `warpDissolve` | 0.4–0.6 s (0.5) | an ink cloud: seeded domain-warped noise sweeps a soft threshold; both sides breathe slightly | 2.6 cycles, feather 0.12, warp 0.6, optional gold edge glow (cards only, 0 on footage) |
| `lightLeak` | 0.6–0.9 s (0.7) between recreated cards; **0.5 s when a side is footage** (`split 0.15`, intensity 0.6) | a warm streak (gold core, coral skirt) sweeps across; the cut hides under its brightest moment | σ 10 % of the half-frame, −20°, core + 0.6 skirt + 0.35 haze + 0.4 trail, screen-combined, 0.12 white lift; default intensity 0.6 (1.0 read as a saturated reel beam and tinted the answer still gold 0.11 s before the cut) |
| `flashWhite` | 0.28 s | a white hit on the cut frame decaying to nothing | 0.55 → 0, power 1.6 |
| `iris` | 0.5–0.7 s (0.6) between recreated cards; **0.5 s when a side is footage** | a feathered circle (or rounded rectangle) grows the new picture / shrinks the old | power 2 (4–6 squarer), feather 6 %, the far corner is always covered |
| `slitScan` | 0.45 s | vertical slices on a wipe travelling left → right with a sine ripple | 32 slices, 22 % amplitude, scatter 0.25 |
| `crossWarp` | 0.5 s | both pictures travel the house current; the old grows and leaves, the new settles from behind the frame | 18 % travel, 12 % zoom, 5 % liquid bend, broad noise field decides hand-over order |

Rule of thumb: 2–3 devices per film, repeated. A transition passes over product footage only inside its
window and that window is ≤ 0.5 s — so `lightLeak` and `iris` must be given `dur: 0.5` (or less) whenever
`from()` or `to()` is the footage lane; their longer defaults are for card ↔ card cuts. Next to footage the
cut sits early in the window (`split 0.15`: 0.075 s = 2 frames at 30 fps before the cut on the footage side,
where the leak's envelope is still dim) so **no more than 2 frames of visible tint** land on product pixels;
the bright moment belongs to the card side. Check it on the contact sheet of the window edges (for example an
`answer->close` row: footage → recreated close card). The leak and the shader dissolve belong between recreated
cards or card ↔ footage; **never between two product screens**. Two product screens are joined by a cut inside a
run or by the ledger's plain dissolve (`type: "dissolve"`, no shader: `joins-and-page-fades.md`), which shows a
time skip or a change of surface and displaces nothing. On a locked film the four shaders that displace the
picture (`crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve`) are refused wherever their window lies over a
footage shot. Three guards: `seams.json` rows of `type: gl` are clamped to 0.1–0.5 s by `lib/seams.js`; the
lint (`gl_transition_over_footage`) refuses the static case; and `GL.cutTransition` resolves `from()` / `to()`
once at registration and throws when `dur` > 0.5 s and either side is the footage lane (the runtime twin — a
thunk that returns `#clipImg` with the 0.7 s default no longer renders).

## Finishing (recreated layers only)

`vignette` (0.75·amount darkening outside a superellipse, mid .78, feather .45), `grain` (hash noise
seeded by the integer frame index, midtone-masked, size 1.5·dpr px), `bloom` (threshold 0.72, knee 0.1,
9-tap separable blur at half resolution, screen-combined, amount 0.55), `chromaticAberration` (0.25 %
radial). `GL.pass` and `GL.chain` throw when the texture came from the footage lane, except `copy`: a plain copy
with an optional zoom about a centre, which 5.2 used for a slow push of a still through a `MOTION` proxy. Do not
zoom a product still that way on a locked film: the camera rows read the lane and do not see it, and
`look register` fails a `GL` call that names the lane in the `product` and `boardroom` registers.

## How a scene uses it

```html
<canvas id="glx"></canvas>              <!-- one screen-space canvas at z 30: above cards and camera, below #ovl -->
<script src="lib/shaders.js"></script>  <!-- after lib/motion.js; no npm dependency -->
<script>
const glx  = GL.create($('#glx'), { width: 1280, height: 720, dpr: devicePixelRatio, edgeColor: '#082A34' });
const card = GL.textCard(glx, { title: F.title, sub: F.subtitle });            // cards are DRAWN to canvases
for (const s of SEAM.glSeams())                                                 // the ledger is the single source of truth
  GL.cutTransition(glx, { at: s.at, dur: s.dur, name: s.name, from: () => sideA(s), to: () => sideB(s), params: s.opts });
function frame(t) { /* DOM layers, SEAM.apply … */ GL.drive(glx, t); }         // null outside every window → canvas hidden
</script>
```

Sources: an `<img>` (footage — `lane.imageFor(shot, t)` gives the decoded frame for one side of a cut, uploaded
once **per picture**: the texture cache is keyed on `currentSrc`, so the lane's own `<img>`, whose `src` changes
every frame of a seq clip at a constant size, re-uploads when the picture changes instead of showing whichever
frame the worker started on), a `<canvas>` / `<video>` (re-uploaded each call), or another GL result. The browser cannot read a DOM
subtree back synchronously, so `GL.snapshotToCanvas` refuses one with instructions: draw the card with
`GL.cardCanvas` / `GL.textCard` or mirror it to a canvas the scene owns. `GL.cutTransition` is a no-op outside
`[at, at + dur)`, hides the canvas on the first frame after, and throws on overlapping windows. Chains
(`GL.chain(glx, tex, [['vignette', {}], ['grain', { frame: GL.frameIndex(t) }]])`) ping-pong through two FBOs.

## The ledger rows (`seams.json`, `type: "gl"`)

```json
{ "id": "hook->title", "type": "gl", "technique": "chromaSplit", "cut": "P.title", "dur": 0.35, "split": 0.5,
  "act": "open", "cause": "chapter" }
```

The row joins two cards, so it passes under every camera policy and in every register but `boardroom`, where any
shader row fails. The same shader into a product screen (`"cut": "P.nb"`) is refused on a locked film, because
`chromaSplit` displaces the picture, and fails `look register` in the `product` register.

A gl row has no exit/entry vectors: the two sides are textures and the window (`dur`, `split` before/after the
cut) *is* the transition. `SEAM.glSeams()` resolves the rows to `{id, at, dur, split, name, cause, opts}` for the scene;
`export_timeline.js` writes them to `out/timeline.json → glSeams`; `seam_gate.py` measures them. Validation:
`technique` must name one of the seven; `dur` within 0.1–0.5 s; the technique set counts toward the ≤ 3 per
film. `flashWhite` and `lightLeak` brighten by design and are exempt from the luma-spike check (`seam flash`).
`BL2.sceneCards.cutAt(t)` offers a 0.33 s hook for card-to-card cuts; when a gl row exists for that cut the
row wins and the hook is ignored.

## The honesty matrix

| from → to | allowed | why |
|---|---|---|
| card → card | every transition, finishing on either side | both sides are ours |
| card → footage, footage → card | chromaSplit, flashWhite, iris, crossWarp, slitScan at ≤ 0.5 s; leak and dissolve only at `dur 0.5, split 0.15`, intensity ≤ 0.6, with the card side carrying the light. On a locked film only flashWhite, iris and the leak; in the `product` and `boardroom` registers none (the table at the top) | the footage texture is sampled, never displaced beyond the window; ≤ 2 frames of visible tint on the footage side; `passes` apply to the card side only |
| footage → footage | **no shader**: a cut inside a run, or a `type: "dissolve"` row for a time skip or a change of surface | a shader between two product screens warps or tints product pixels on both sides |
| any, `dur` > 0.5 s over footage | **refused** by the ledger, the lint and `GL.cutTransition` itself | half a second is the longest a product frame may be touched |
| the kinds that travel (`slitScan`, `crossWarp`, `iris`) | give the row a `cause` | a direction change without a cause reads as an error. The ledger lint asks for a cause only on a shader whose name starts with `whip`, `zoom` or `cinematic`, which none of the seven does, so this one is the author's to keep |
| `crossWarp`, `slitScan`, `chromaSplit`, `warpDissolve` with their window over a footage shot, on a locked film | **refused** by the seam lint; `camera locked` fails the row | they scale or move product pixels: `crossWarp` travels 18 % of the frame and zooms 12 %, `slitScan` slides its slices, `chromaSplit` zooms 1.5 %, `warpDissolve` bends both pictures |

Footage may sit on a side only if that texture is never displaced outside the window; on the last frame the
lane draws the real file plain.

## Determinism

No wall clock, no scheduling, no unseeded randomness. Seeds come from params (default: a hash of the effect
name); the only time-like inputs are `u` and the integer frame index for grain. Mixing happens in encoded
(sRGB) space so `u = 0` is picture A to the byte and `u = 1` is picture B to the byte; uploads skip the
browser's colour-space conversion; light is added with a screen combine so it never clips. Edges clamp (or
mirror); displacing programs return the stage ground outside the frame (`fill: 'edge'`), so a displaced slice
shows navy, not a smeared border. Integer PCG hash, `highp float`, RGBA8 only. Measured: the GL mini scene
(3 cuts + finishing, 120 frames) is byte-identical across two renders; 1920x1080 at ~0.6 s/frame on
software GL. `GL.create` takes `dpr` explicitly — pass 1.5 so preview and render agree on grain cell size.
Chrome prints "GPU stall due to ReadPixels" per screenshot under SwiftShader; it is harmless. The canvas never
asks for `will-change`; the renderer waits two animation frames after every step before it captures, so the
last `GL.drive` of a window is composited before the shot (`deterministic-render.md`).

## Gates

`determinism` (the canary: two cold renders of the sampled frames identical, or invisibly close at PSNR ≥ 60 dB with
no pixel off by more than 24 levels; the receipt and the take ledger record `gl` and `gl_renderer` for a person to
compare) · `effects off footage`
(no `GL.pass` / `GL.chain` on the lane, `grade_gate`) · `seam ledger` (gl rows valid, ≤ 0.5 s, techniques ≤ 3)
· `seams move` / `seam flash` on gl rows (brightening kinds exempt) · lint: one GL owner per scene
(`getContext('webgl2')` only in `lib/shaders.js`, `lib/title3d.js`, `lib/reel.js` and, since 5.3, the 3D world kit
`lib/world3d.js` with `lib/filmback.js`), `cutTransition` over footage ≤ 0.5 s · v5.3: `look register` (a shader
row against the film's register) and `camera locked` (a displacing shader over a footage shot of a locked film).
