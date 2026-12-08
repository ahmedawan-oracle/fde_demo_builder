# Staging and reflow — `lib/stage.js` (`STAGE`)

A real recording looks produced when the screen sits in a frame and the vertical cut follows the action —
without a single product pixel being recoloured. `STAGE.mount` stages the footage lane; `STAGE.reflow`
writes the per-frame crop rects a 9:16, 1:1 or 4:5 export follows. Node CLI with `--selftest` and `--help`
(exit 0 ok · 1 findings · 2 usage).

**Which films may stage (v5.3).** Staging shows the recorded screen smaller than the frame, in a window on a
wallpaper. On a locked film (`film.json` `"product_camera": "locked"`, what a new film gets) every footage shot is
the whole recorded screen filling the frame, so a staged shot fails: the camera lint reports `locked staging`,
`camera locked` fails the shot after the render, and `allow_push` does not allow it (`product-camera.md`). Staging
is for an `establish-push` film and for a film with no `product_camera` key. Reflow, the second half of this page,
is for every film.

## Staging — the screen in a frame (establish-push and key-less films)

```js
const stage = F.stage ? STAGE.mount($('#stage'), F.stage) : null;   // {wallpaper:'mesh', padding:64, bezel:'window', title:'Acme Console'}
// in applyCam, after CAM.resolve: if (stage) pose = stage.pose({ s, cx, cy });
```

`STAGE.mount(stageEl, {wallpaper, padding, radius, shadow, bezel, title})` puts a wallpaper BEHIND `#camera`
and wraps `#clipWrap` in a `#stageFrame` inside `#camera`. The lane keeps its 1280x720 box and gets one
uniform scale `k = min((1280 − 2p)/1280, (720 − 2p − b)/720)` (p = 64, window bezel b = 34 → k = 0.775).
Uniform scale is what the camera already does to the recording; nothing is recoloured, warped or redrawn.

| Option | Values | Notes |
|---|---|---|
| `wallpaper` | `navy-gradient` (radial — linear bands under H.264), `mesh` (four fixed radial pools of the palette at 14–22 %), `solid` | all static |
| `padding` | 48–96 px (default 64) | breathing room around the screen |
| `radius` / `shadow` | 14 px / `0 30px 80px rgba(0,0,0,.45)` | the house card level |
| `bezel` | `none`, `hairline` (1 px outline), `window` (34 px neutral bar: hollow dots + optional title pill — no platform trade dress) | |

Camera: author poses in footage space as before and map them — `stage.pose({s, cx, cy})` →
`{s, F.x + k·cx, F.y + k·cy}`. `stage.full()` = `{s: 1/k, cx: 640, cy: 360}` is the pose where the footage
fills the stage, so "open staged, push to the whole screen" is the establishing move of a staged shot. On an
establish-push film the zoom-pump rules apply to it as to every shot (`product-camera.md`). Zoom budget:
multiply the measured upsample by `k` (staging is gentler on the recording's pixels). A scene that stages the
lane sets `#clipWrap` visible by design. The lint's rule for a full-frame element that starts visible
(`whole_frame_cover_at_load`) reports an element as information, not as an error, when a script of the scene
names it, which a staged lane's scene does. On a staged shot `edges clean` tests the scroll band only, not the
camera window (`shot-hygiene.md`), and a dissolve cannot join a staged shot to one that fills the frame: the
seam lint refuses that row (`joins-and-page-fades.md`).

## Reflow — vertical and square cuts that follow the action

```
node lib/stage.js --reflow 9:16 --track out/camera_curves.json --total 92.5 [--fps 30] [--source 1920x1080] --out out/stage_reflow_9x16.json
python tools/export.py --preset vertical_9x16 --fill reflow      # reads out/stage_reflow_9x16.json; square_1x1 reads out/stage_reflow_1x1.json
```

`STAGE.reflow('9:16' | '1:1' | '4:5', {follow, total, fps 30, tau 0.6, dead 0.18, source})` returns crop rects
on the 1280x720 stage per frame (9:16 → 405x720, 1:1 → 720x720, 4:5 → 576x720; `export.py` multiplies by 1.5 for
the 1920x1080 master. Its presets follow the 9:16 and the 1:1 file; it has no 4:5 preset). The window follows a track like a camera
operator: first-order follow with τ = 0.6 s (62 % of the way in 0.6 s, 95 % in 1.8 s), an 18 % dead zone of
the crop width, hard stage clamps; a jump of the subject across the whole screen moves the window at most
~53 px per frame. Deterministic frame by frame from t = 0.

Tracks (`STAGE.track(any, {source})`): `[{t, x, y}]` stage px (cursor or caret), `out/camera_curves.json`
(a pushed-in camera → the frame centre; at scale ≈ 1 → the pose's own cx, cy), or recording-px events
(`events.jsonl`) with `source: [1920, 1080]`. On a locked film the camera stays at scale 1 on the centre of the
screen, so its samples give a crop window that never moves: follow the cursor or caret track there. Safe zones
per format: title-safe 10 %; player-UI bands 9:16 top 10 % / bottom 20 %, 4:5 6 % / 12 %, 1:1 bottom 10 % —
captions for a reflowed cut sit inside
`reflow.safe.text`, and `export.py`'s captions note quotes it. `?guides` draws the zones in a `#stageGuides`
layer (preview only, never rendered). `STAGE.rectAt(reflow, t)`, `STAGE.cropOf(f)`, `STAGE.safeOf(f, crop)` are
the pure helpers the selftest checks.

## Rules

- Staging is a frame, not a grade: the lane's pixels pass through one uniform scale and nothing else. It is still
  a scale: a locked film does not stage.
- The bezel is neutral — no traffic-light colours, no platform chrome, a fictional title at most.
- Reflow follows a track you can name (cursor, caret, camera); it never guesses a subject from the pixels.
- Nested scaled layers (the staged frame, a PiP arriving) are exactly the case the renderer's compositor-sync
  flags exist for; leave `RENDER_COMPOSITOR_SYNC` on when a scene stages the lane.
- Reflow constants (τ 0.6 s, dead zone 18 %) come from camera-operator practice; validate them against a real
  cursor track before relying on them for a client cut.
