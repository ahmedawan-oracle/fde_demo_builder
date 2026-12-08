# Real footage and 3D - show the story where a camera could and could not go (v5.3)

A story film shows the use case. Where a camera could have stood, the picture is real footage. Where no camera
could have been (the place at an hour nobody filmed, the thing too small, too fast or too large, the event that
has not happened yet), the picture is a 3D scene that is lit, exposed and blurred the way a camera would have
recorded it. The product appears as short proof shots. Cards and long chat screens do not carry a story.

Code: `lib/world3d.js` (`WORLD3D`: the place), `lib/filmback.js` (`FILMBACK`: the lens),
`scripts/film/scenes_world3d_demo.html` (a fictional harbour at dawn for Acme Freight). Real footage itself is
covered in `third-party-footage.md` (licence, vetting, people) and `broll-ingest-and-grade.md` (ingest, grade).

## 1. Which picture carries which beat

| the beat shows | picture | storyboard tag |
|---|---|---|
| a place or an action a camera could have filmed | real footage | `picture: real` |
| what a camera could not film | a 3D scene through the film back | `picture: 3d` |
| that the product does it | the recorded product, full screen | `picture: product` |
| a name, a figure, a lock-up | a card | `picture: card` |

In two story cuts that were accepted after an all-card version had been rejected, real footage filled about a
quarter of the running time, 3D between two fifths and a little over a half, and the recorded product between a
fifth and a third. `storyboard.py check` reads the `picture:` tags and warns when cards and chat fill more than a
third of a story film (`story-structure.md`).

Real footage, in short: it must be the right place (read the signs and screens in the clip), a label over it names
only what that picture shows, and nobody in it faces the camera unless their consent is on file. A clip is graded
to the film's time of day, not the film to the clip.

## 2. What makes a 3D shot read as photography

| rule | why |
|---|---|
| Dark surfaces; the light comes from lamps that are in the scene | an evenly lit model shows that it is a model |
| A low sun, only on the horizon | grazing light draws long glare and leaves the faces toward the lens dark |
| The subject in silhouette against the light | a silhouette needs no detail the model does not have |
| Every frame through the lens | a clean, sharp, grainless frame beside real footage reads as drawn |
| Simple models stay small, far, blurred or backlit | the one close subject gets a real profile and a rough surface |
| Never a close hero shot of a simple model beside real footage | the cut puts the two side by side |
| No flat fills | paint, steel and asphalt carry a seeded texture; a clean strip of colour reads as drawn |

Craft notes from the shots this kit was taken from:

- Keep the sun's glare streak off the ground where a label must read: move the camera, or turn the sun down for
  that shot (`w.lights.sun.intensity` inside the pose).
- Turn the gaze by blending two directions (`W.aim` with `WORLD3D.mixDir`). A look-at target that comes close
  whips the camera.
- A glow sprite whose centre is lower than 0.42 of its size above the ground is cut by the ground in a hard edge.
  `W.glow` lifts it.
- Decide the shot of a frame from the frame's time, not from the sub-frame's: sub-frames that straddle a cut
  blend two cameras.
- Expose for the wide shot and keep that exposure. List in the delivery notes what was staged for the eye.

## 3. The place: `lib/world3d.js`

```html
<script src="lib/world3d.js"></script><script src="lib/filmback.js"></script>
<script>
const ready = WORLD3D.load('../node_modules/three/build/three.module.js').then(build);
window.__seek = t => ready.then(() => { document.body.classList.remove('pre'); frame(t); });
</script>
```

`WORLD3D.load(path)` imports three once from the project's own `node_modules` (`npm i three`); an address on
another host is refused. `WORLD3D.create(host, { look })` returns the world `W`: a renderer with filmic tone
mapping, sRGB output and a kept drawing buffer; exponential fog; a shader sky dome with a low sun, a glow round its
bearing and a cloud band; 700 seeded stars; a hemisphere light, the sun, a weak cool fill; one practical key light.

**Built once, posed from scratch.** A scene builds its place once. Then, for every frame, `W.pose(t, fn)` puts the
world back to the state it was sealed in (the first pose seals it) and only then runs the scene's `fn(t, W)`. The
scene writes no reset code. Rebuilding the geometry for every frame would cost seconds a frame and change nothing
in the picture.

| put back before every pose | |
|---|---|
| an object | position, rotation, scale, visibility, render order; its parent, its material and its geometry (an object a pose moved to another parent or took out of the scene is back) |
| a light | intensity, colours, distance, decay, cone |
| a material | opacity, roughness, metalness, emissive strength; its colours; the flags that decide how it is drawn (`transparent`, depth test and write, `side`, blending, wireframe, alpha test); which textures it uses and how each is placed |
| a shader | every uniform that is a number, a flag, a vector, a colour, a matrix, a list of those, or a texture |
| instances | the matrices and colours of a mesh built with `W.instanced(..., { dynamic: true })` |
| the rest | the camera and its lens, the fog, the look, the exposure and the gains, the tone mapping |

Not put back: the vertices of a geometry, the pixels of a texture, the instances of a mesh that is not dynamic,
and a material or a texture that nothing in the world used when it was sealed. A pose that writes one of those
writes it on every pose: a rope whose points are computed from t on every pose is fine; a rope whose points are
written only after 5 s keeps them when a frame before 5 s is drawn next. `WORLD3D.audit` compares the values in
the table and cannot see such a leak; `fb.audit` compares pixels and can.

| builder | makes |
|---|---|
| `W.points().add(x, y, z, colour, size).build()` | lamps: additive light points that shrink with distance but never below about 3 px, drawn 1.2 m nearer in depth so the ground does not cut them |
| `W.pools().add(x, z, radius, colour).build()` | the soft pool each lamp throws on the ground |
| `W.glow(colour, size, [x, y, z])` | one additive glow sprite: a beacon, a tail light |
| `W.key({ at, power, reach, color })` | the practical key light for a close shot; off again in the next pose unless that pose sets it |
| `W.slab(x0, z0, x1, z1, y, material)` | ground: pavement, a yard, a deck |
| `W.paint(rects, colour)` | worn painted markings, lit like the ground they are on |
| `W.solid(parts)`, `WORLD3D.merged(parts)` | coloured boxes and cylinders merged into one mesh |
| `W.instanced(geometry, material, list)` | one geometry drawn many times (containers, posts, cranes) |
| `WORLD3D.loft(rings)` | a skinned surface through rings of points: a hull, a tank |
| `W.water({ x0, z0, x1, z1, y, lamps })` | a water surface: it mirrors the sky function of the dome, with a column under the sun and a streak under each of up to 8 lamps |
| `W.noiseTex`, `W.stripeTex`, `W.windowTex`, `W.canvasTex` | seeded textures drawn in code: grain for asphalt and iron, corrugated sheet, lit windows |
| `W.mat('standard' \| 'lambert' \| 'basic', params)` | a three.js material whose hex colours are the colours you want to see |

Camera: `W.view(pos, target, fov)`, `W.aim(pos, direction, fov)`, `W.shot(a, b, u)` for one move from pose `a` to
pose `b`. `W.project(x, y, z)` returns `[x, y, inFront]` in stage pixels, for a label or a leader line on an object.

**Looks.** `WORLD3D.LOOKS.dawn` and `.night` hold every number that decides the light. A scene starts from one
and changes what it names: `{ look: Object.assign({}, WORLD3D.LOOKS.dawn, { sunAz: 3, skyGain: 0.85 }) }`. An
object that names only some values is laid over `dawn`. Inside a pose, `W.look('night')` switches the whole look
and `W.look({ sun: 0.5 })` changes that value and keeps the rest of the look the world was built with; the next
pose starts from the built look again. A sky colour is `[r, g, b]` in display values; the colours of the lights
and of the fog are hex numbers.

| value | dawn | night | meaning |
|---|---|---|---|
| `sunEl`, `sunAz` | 4.7, -10 | 18, -10 | height and bearing of the sun (at night: the moon) in degrees; bearing 0 is +x |
| `sun` | 2.3 warm | 0.22 cool | its strength on lit surfaces |
| `hemi`, `fill` | 1.05, 0.32 | 0.42, 0.10 | sky light and the fill |
| `fogDensity` | 0.00026 | 0.00030 | per metre: 7 % of the fog colour at 1 km, 45 % at 3 km (dawn) |
| `exposure` | 1.05 | 1.10 | exposure of the lit surfaces (`W.exposure`) |
| `lightGain`, `skyGain`, `starGain` | 2.1, 1, 0.9 | 2.4, 1, 1.5 | gain of the lamps, of the sky and water, of the stars |

The sky, the lamps and the water are written in display values and the lit surfaces go through the tone curve, so
`W.exposure` moves the surfaces only. Colours do not depend on the colour-management switch of three, which
`lib/title3d.js` turns off for its page: the material, light and fog colours of a world are the same either way.

**What the kit stops.** Each of these is an error with a sentence, because each would otherwise draw a black or a
wrongly lit frame without a word:

- a shader that fails to compile (the frame stops with the compiler's message);
- an object added after the world was sealed, also when another was removed for it: it would not be reset. Build
  everything before the first pose, or call `W.seal()` after the change;
- a colour that is not a hex number, a `'#rrggbb'` string or `[r, g, b]` (a colour name would be read as black);
- a look value the kit does not have (`sunAZ` for `sunAz`), or a hex where the sky wants `[r, g, b]`;
- a camera position, target or direction that is not three numbers;
- a ninth water lamp, a water surface with no rectangle, a key light with no place;
- an address for three on another host. A relative path, a `file:` address and a Windows path with a drive
  letter are this machine.

## 4. The lens: `lib/filmback.js`

The GL canvas is never shown. `FILMBACK.create(host, { source: W.canvas, render: W.render })` hides it and shows
a 2D canvas on which every frame is developed: `fb.shoot(t, tt => W.pose(tt, pose), lens)`.

| lens key | default | what it does | use |
|---|---|---|---|
| `sub`, `shutter` | 1, 1/60 s | averages `sub` sub-frames spread across the shutter time, centred on t | fast shots: `{ sub: 12, shutter: 1/32 }` |
| `dof` | none | blurs the far rows, the near rows, or both: `{ blur: 7, far: [sharpRow, blurredRow] }`, rows and blur in stage px | close shots |
| `bloom` | 1 | what is brighter than about half bleeds into its surroundings (a tight pass and a wide one) | always; lamps need it |
| `glare` | 1 | the brightest areas streak sideways (the bloom copy squeezed to 1/64 of the width and stretched back) | a low sun, floodlights |
| `grain` | 0.11 | seeded noise overlaid, moved by the frame number | always |

- An unknown lens key, an impossible value and a lens that is not an object are errors. A shutter cannot stay
  open longer than one frame (1/30 s at 30 frames a second).
- A film that is not rendered at 30 frames a second passes its rate, `FILMBACK.create(host, { source, render,
  fps: 25 })`: the shutter limit and the grain's frame number follow it.
- A streak is drawn as `sub` copies, so its ends fade in `sub` steps. Its length in stage pixels is about
  focal length x speed x shutter x sideways distance / distance squared (focal length = 360 / tan(fov / 2)).
  Measured in the demo's travelling shot (11 m/s, 1/32 s, 46 degree lens): 62 px for a post 3.7 m away, 17 px at
  6.4 m, 6.5 px at 10 m, under 2 px at 20 m. With 8 sub-frames (8 px a step) the steps of the nearest post showed
  as ribs in a full-size still; the demo now uses 12 (5 px a step). What is straight ahead hardly streaks: put
  something near the lens and to the side.
- Depth of field is by rows, not by distance. It suits a subject that sits wholly below the horizon line of the
  shot: put the camera above the subject and look down the ground. A subject that crosses the blurred rows is
  blurred with them.
- The film back develops a 3D world or a drawn canvas. A source inside the footage lane is refused: grain, bloom
  and blur do not go on recorded product pixels.
- Use one shutter. Do not also render those seconds with the renderer's `--shutter`.

## 5. Stills, proof and render

| step | command | what it gives |
|---|---|---|
| without a browser | `node scenes/lib/world3d.js --selftest --scene scenes/<scene>.html` | for a 3D shot kept in its own scene file (one that loads only these two libs): the scene builds, sets the render contract, and gives the same world for the same t in any order (a stub renderer: no pixel is drawn). The page it runs in has elements, styles and attributes and nothing that measures layout. Exit 1 when the scene fails or could not be run (three is not in the project's `node_modules`) |
| one still | `python tools/studio.py --tap 6.4 --scene scenes/<scene>.html` | frame 192 through the real renderer, 1920x1080 |
| a contact sheet | `fb.sheet(times, shoot)` in the scene (the demo draws it when its address carries `?sheet=0.6,3.8,6.4`) | several film times in one frame, each with its time, mean luma and blown share |
| pixels | `fb.audit(times, shoot)` | shoots every time in order, in reverse and twice: the hashes of the developed pixels must agree |
| values | `WORLD3D.audit(W, pose, times)` | the same for the posed values; names the object that leaks |

- three is an ES module, and Chrome loads a module from a `file:` page only with
  `--allow-file-access-from-files`. The renderer and the tap pass that flag. `scripts/shot.js` (the still tool of
  the b-roll flow) passes it too and waits for a seek that returns a promise, so it can take a still of a scene
  that imports three; this has not been tried in a browser yet, so use the tap for a world.
- Every worker of the renderer is its own browser page. A world that is built when the page loads is built in
  each of them: a GL context of 1920x1080 with 4x anti-aliasing, and its textures. Either render with one worker
  (`film.json` `"workers": 1`; the whole film then renders on one page), or build the world on the first frame
  inside its beat (section 6), so that only a page whose frames reach the beat holds one. The scene lint warns
  (`world_one_worker`) when an authored file calls `WORLD3D.create(` and `film.json` `"workers"` is above 1 or
  absent (the build then renders with 3). A film that builds its world on the first frame inside its beat waives
  the warning with a comment on that line: `// lint-allow: world_one_worker`. The memory of two or three worlds
  at once was not measured.
- Measured on the demo (1920x1080 drawing buffer, 4x anti-aliasing, 98,000 triangles, 540 lamps, on a 12-thread
  laptop that was also running other jobs). Software GL, the default of the renderer: 0.9 s for a frame of the wide
  shot (1 sub-frame), 4.4 s for the travelling shot when it used 8 sub-frames (it now uses 12, and the cost of a
  frame grows with the number of sub-frames), 3.7 s for the close shot (3 sub-frames and depth of field). The same
  three frames on the laptop's own GPU (`RENDER_GL=hardware`, for look-dev only): 11 ms, 29 ms and 10 ms. A tap
  took 13 to 60 s, most of it Chrome starting.
- Two taps of frame 306 of the demo (the close shot: sub-frames, depth of field, bloom, glare, grain, key light),
  each in its own Chrome on software GL, gave the same file: 0 of 2,073,600 pixels differ. It was measured twice:
  on two launches of the same code, and before and after a change of the reset code that must not change the
  picture. Inside one page, the pixel audit of the wide shot agreed on both GL paths (8 shoots on the GPU, 4 on
  software GL). These are single frames on one machine; a whole film is proved by the two-render comparison of
  the build.

## 6. A 3D beat in a film

- **Live.** The film's scene gives the world its own layer under the overlays, loads three in its ready chain,
  builds the world on the first frame inside the beat and shoots only inside the beat's window. Outside the
  window the developed frame is hidden and nothing is drawn.

  ```js
  const READY = mount().then(() => WORLD3D.load('../node_modules/three/build/three.module.js'));
  let W = null, fb = null;
  function quay(t) {                                    // called from frame(t); T0 and T1 are wt(phase, word) times
    if (t < T0 || t >= T1) { if (fb) fb.show(0); return; }
    if (!W) { W = WORLD3D.create($('#w3d'), { look: 'dawn' }); build(W);
      fb = FILMBACK.create($('#w3d'), { source: W.canvas, render: W.render }); }
    fb.shoot(t, tt => W.pose(tt, pose), LENS); fb.show(1);
  }
  ```

  The world is seeded, so it is the same world whichever frame builds it. Keep it once it is built: a world that
  is disposed at the end of its beat has to be built again when a frame of the beat is asked for later (a gate
  reads frames in its own order). `W.dispose()` is for a page that replaces one world with another; it gives the
  GL context back at once.
- **Cuts.** A cut between two 3D shots is a cut like any other: one row in `seams.json`. An undeclared one is a
  step to the `luma steps` row only when the two shots differ by 10 levels or more of mean luma (the demo's wide
  shot has a mean luma of 0.26 and its travelling shot 0.17, about 23 levels of 255 apart, so that cut is one).
  Between two shots of the same brightness the row sees nothing, and `shot edges` lists the change of picture
  (`shot-hygiene.md`).
- **Baked.** Render the 3D scene once (`node render_frames.js scenes/<scene>.html out/plate.mp4 12 30 96 1`), name
  the file in `clips.json` as a `seq` clip marked as camera footage (`{"name": "quay", "kind": "seq", "file":
  "out/plate.mp4", "t0": 0, "t1": 12, "crop": [0, 0, 1920, 1080], "broll": true}`) and play it through the footage
  lane like any clip. The film then re-renders at the speed of a product film. Record the frames as the film's own
  (`third-party-footage.md`):
  `python tools/ledger.py add broll/quay --kind footage --source generated --licence "Rendered for this film"`.
  A plate is encoded twice, so keep its grain modest. The `"broll": true` mark is what makes `shot edges` judge
  the plate as camera footage, so a plate that holds more than one shot needs a `seams.json` row at each cut
  inside it, or one footage shot per take in `shots.js` (two shots that abut are a declared cut). Otherwise the
  row fails with `the footage changes picture inside the shot`, and a cut whose two sides differ by 10 levels or
  more also fails `luma steps`. This route was not run while the kit was built. The rows that read the footage
  lane (`shot edges`, `luma steps`, `broll grade`, `look continuity`, `look effects`) were written for product
  screens and camera clips: the first film that bakes a plate reads each of them on it.
- **Labels.** Tie a fact to its object: a leader line from the object (`W.project`) to a quiet plate on the darkest,
  emptiest part of the picture, usually the upper sky (`capability-labels.md`: 16 px capitals for the kicker, 20 px
  for the line, on the 1280 px stage). Never a list of words over the picture.
- **Labels and the `overlay on blank` row.** The row counts a luma step of more than 12 levels between two
  neighbouring pixels as ink and allows it on 0.1 % of the plate's box. Water, lamps, stars and the edges of
  clouds are ink. So is the grain once the picture under it is bright enough. Computed with the kit's own grain
  tile on a flat grey, over 30 frames: at the default grain (0.11) the grain alone stays inside the limit where
  the picture is darker than about luma 63 of 255, at 0.10 about 69, at 0.09 about 77 (two or three levels either
  way from frame to frame). `tools/blank_areas.py` reads at 8 levels and offers an area only below about luma 42,
  46 and 51. Put the plate on sky darker than that, or lower the grain of the shot.

  Measured on taps of the demo: the sky round the tag of the travelling shot has a luma of 10 and no ink. The
  wide shot looks into the dawn; only its top left corner is dark enough (mean luma 41, brightest pixel 61, no
  ink at 12 levels), and that is where its label sits. 48 px further in, the mean was 53 and the brightest pixel
  78, which is over the limit once the grain is at full strength. A tap has been through one video encode,
  which softens the grain: the row reads the frame before that.
- **An explaining beat** is one travelling shot: what happens follows along the camera's path.
- A 3D beat is a picture, like footage: `look register` has no finding for it in any register.

## 7. Worked example: the Acme Freight harbour at dawn

`scenes_world3d_demo.html` builds one place in about 80 lines: a quay of wet asphalt, a moored ship (a lofted hull,
lit windows aft, cargo on deck), four gantry cranes (one merged geometry drawn four times), about 6,700 containers
(one instanced box with a corrugated map), 57 quay lamps with pools, yard masts, a far shore with a town's lights,
a straddle carrier, a mooring bollard with its line, and the water. The look is `dawn` with the sun turned 3
degrees south of east and the sky a little darker.

| shot | camera | lens | what it shows |
|---|---|---|---|
| A, 0 to 4.4 s | low over the water, 26 degree lens, the sun behind the ship's bow | `{ bloom: 1.1, glare: 1, grain: 0.1 }` | the ship and the cranes are silhouettes; lamps streak on the water; a label in the top left corner. Mean luma 0.26, 5 % blown (the sun) |
| B, 4.4 to 8.4 s | travelling with the carrier at 11 m/s, 46 degree lens | `{ sub: 12, shutter: 1/32, ... }` | the carrier is sharp; the marker posts beside the lens are trails; a label is pinned to the container |
| C, 8.4 to 12 s | 1.25 m above the quay, looking down it past the bollard | `{ sub: 3, shutter: 1/50, dof: { blur: 7, far: [350, 285] }, ... }` | the bollard is sharp; the ship, the cranes and the passing carrier are blurred; the lamp overhead is the key light |

What looking at the picture changed: the water's ripples were noise interpolated on a grid, whose grid showed as
rays on the mirror at a grazing angle, and became a sum of 42 waves; each ripple size now fades out once a pixel
covers 0.15 of its length; a lamp was a flat white disc and became a small core with a long halo; a painted line was
a flat bright strip and became worn paint; the key light and the sun were turned down for the close shot, which
looks along the sun's glare.

Looked at in taps of the scene as it ships: frames 15 and 60 (the wide shot, with its label), 192 (the travelling
shot with 12 sub-frames, the darker carrier and the pinned label) and 306 (the close shot with the bollard). At
twice its size the nearest post of the travelling shot still shows faint steps; at the delivered size it reads as
a blur.

Not looked at in Chrome: the `night` look on lit surfaces (its sky, water and lamps were looked at outside Chrome),
a cross-fade through `fb.show`, the near blur zone of the depth of field, `W.dispose`, a page that holds a 3D title
and a world together, and a whole render. The first film that uses one of these looks at it first.

## 8. What this does not do

- No cast shadows: the low sun, the dark surfaces and the pools carry the grounding.
- The water mirrors the sky, the sun and up to 8 lamps. It does not mirror objects.
- No people, no faces, no real livery, no real place: generic objects of your own design.
- It does not make a simple model detailed. Keep it small, far, blurred or backlit.
- A lamp whose centre leaves the frame disappears with its glow (a point sprite is clipped by its centre).
- The contact sheet and the audits are look-dev tools: they are not film frames.

Selftest: `node lib/filmback.js --selftest` (84 checks, no browser, about 1 s) and
`node lib/world3d.js --selftest --three <project>/node_modules/three/build/three.module.js` (149 checks, about 1 s on
an idle machine and 10 s on a busy one; it also runs the demo scene without a browser), both from `scripts/film/`.
Without `--three`, three is looked for in the project's `node_modules`; when it is not there, the 58 checks that
need no three run and the JSON lists what was skipped. In a project the libs are under `scenes/lib/`.
