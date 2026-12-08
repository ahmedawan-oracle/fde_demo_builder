# Living still - a held photograph with one moving region, and a clip that loops without a seam (v5.3)

With the camera locked (`product-camera.md`), camera footage gets no push and no drift, so a real shot that is
held for two or three seconds needs another source of life. A stock clip that is shorter than its slot freezes on
its last frame, and the `shot edges` row fails that as camera footage held still when the clip is marked
`"broll": true` (`shot-hygiene.md`). `tools/living_still.py` makes two things from a clip that already exists:

- **a living still**: one frozen frame of the clip, in which one softly edged region keeps moving (water, a flag,
  the screens of a room, steam). It reads as a photograph taken on the spot, not as animation.
- **a whole-frame loop**: the clip with its end folded into its start, so that it plays as long as the slot needs.

Both are ordinary footage when they reach the film: a seq clip of whole frames that the footage lane plays with
`play.loop`. No scene helper, no mask and no blend is drawn at render time. Code: `tools/living_still.py`; the
working copy it reads is made by `tools/ingest.py` (`broll-ingest-and-grade.md`).

## 1. When to use it

| Use it for | Do not use it for |
|---|---|
| a wordless hold of 2 s or more on real footage | a product screen: the tool refuses a product recording |
| ambient motion that has no beginning and no end | an action (a person walking, a vehicle passing): that is a clip |
| one region, at most 25 % of the frame | several regions, or most of the frame |
| a stock clip that is 4 s long in an 8 s slot (`whole`) | a clip whose camera travels: a cross-fade of two framings ghosts |

## 2. Build

```bash
python tools/living_still.py build footage/work/quay.mp4 --span 2.0,5.0 --region ellipse:1240,700,260,150
python tools/living_still.py build footage/work/quay.mp4 --span 0,4 --region whole --overlap 0.5
```

| Option | Meaning | Default |
|---|---|---|
| `--span A,B` | the stretch of the clip that is used, in seconds; at most 10 s | required |
| `--region` | `ellipse:cx,cy,rx,ry`, `rect:x,y,w,h`, `polygon:x1,y1,...`, a mask image (white moves) or `whole`, in clip pixels | required |
| `--freeze T` | the frame that becomes the plate | the first frame of the span |
| `--plate freeze\|median` | the plate is the frozen frame, or the per-pixel median of 15 frames of the span (takes passers-by and noise out of the still part) | `freeze` |
| `--feather N` | width of the region's soft edge in pixels (a Gaussian of sigma N / 2.5) | 24 |
| `--method crossfade\|pingpong` | how the loop closes | `crossfade` |
| `--overlap S` | length of the cross-fade, at most 1 s | 0.6 |
| `--stabilise` | move the region back by the measured camera drift | off |

**Cross-fade.** A span of n frames with an overlap of m gives a loop of n - m frames. Its last m frames mix the
end of the span into the start, the start gaining weight frame by frame, so the frame after the loop's last is the
frame the loop starts on. A cross-fade ghosts on motion that travels in one direction. **Ping-pong** plays the span
forwards and then backwards (2n - 2 frames): right for motion with no direction (ripples, heat haze), wrong for
anything that would be seen running backwards. It keeps every frame in memory, so it is for a region only.

What is written, beside each other: the loop `<stem>_living.mp4` (H.264 without loss, BT.709 limited range, the
film rate, a keyframe every second), `<stem>_living.living.json` (the source's sha256, the settings, every
measurement below, the sha256 of each file, the `clips.json` entry and the `play` values), and for a region
`<stem>_living_plate.png` and `<stem>_living_mask.png` to look at. Outside the region's box every frame of the loop
is the same bytes. The same clip and settings give the same bytes (the selftest compares two builds). With a media
ledger, the loop is recorded as derived from its source and takes the source's kind, licence, vetting and
conditions; the people review of the extracted frames stays open (`third-party-footage.md`). The loop of a plate
the ledger records as made for the film (`--source generated`) stays the film's own.

## 3. The checks

Each one either passes, warns or refuses the build with a sentence that says what to change.

| Check | Measured | Limit |
|---|---|---|
| source | upright, square pixels, SDR with BT.709 colours (an HDR or wide-gamut clip needs its working copy first); not a product recording by the ledger's rule | refused |
| region | share of the frame under the feathered mask | refused over 25 % |
| span | length of the loop | refused under 1 s |
| camera | the shift of the picture against the frozen frame: phase correlation on up to 16 textured patches outside the region (64 px patches from 540 lines up, else 32 px), spread over the picture, on eight frames spread over the span. The camera is what the largest group of patches agrees on within 0.35 px | refused over 0.5 px; with `--stabilise` every frame is measured and the region is moved back, up to a drift of 8 px |
| camera, `whole` | the shift between the frames that are cross-faded into each other | refused over 0.5 px |
| edge | deviation of luma over time on the feather ring, divided by the same inside the region, both with the picture's own noise taken off | warn over 0.35, refused over 0.6; refused when the inside moves less than 0.5 level |
| seam | luma difference inside the region from the last frame to the first, divided by the mean difference between neighbouring frames | refused over 1.5 |

The shift measurement was tested on known sub-pixel shifts of textured patches: worst error 0.04 px on 64 px
patches and 0.12 px on 32 px patches. The patches are spread over the picture (each sixteenth of the frame gives
its most textured patch) and the camera is what most of them agree on, because the most textured part of a harbour
shot is its water: a patch on other water, on a flag or on a passer-by measures that motion and is outvoted. In the
selftest a strip of travelling waves fills the right third of the picture, more textured than the wall beside it;
12 of 16 patches agree on 0.00 px and the loop is built. When two groups are the same size, the one that moved
further counts, so a doubt ends in a refusal. With fewer than four patches in agreement (little texture, or a
camera that turns or zooms, so that no two parts of the picture move alike) the camera is not measured: the build
says so instead of guessing, and `--stabilise` is refused. `--stabilise` takes out a slow slide; it cannot undo a
turn or a change of perspective.

Two more numbers are in the record because other gates will read the shot:

- `activity.levels_per_half_second`: the largest change of the whole frame over half a second. The film's
  `no long freeze` test needs 0.25 level; a small or slow region under it reads as frozen once the hold passes
  `max_hold` (5 s; the 6.5 s of a locked film is for product shots only). The build warns. This is a known limit:
  QA has no exemption for a declared living still in v5.3, so give the region enough motion or shorten the hold.
- `shot.holdBg`: for a shot that declares `hold`, the background allowance (`hold_gate.py`) that the region's own
  motion needs, with half as much again in hand. It is a starting value; the hold gate measures the film.

## 4. Into the film

The build prints the entry for `clips.json` and the values for the shot:

```
clips.json  {"name": "quay_living", "kind": "seq", "file": "footage/work/quay_living.mp4", "t0": 0, "t1": 2.4,
             "crop": [0, 0, 1920, 1080], "broll": true}
shots.js    play: {at: <the shot's t0>, loop: [0, 71]}
```

The loop has the size of the clip it was made from. Extraction reads a seq clip from a 1920x1080 source, so build
the loop from the working copy; a loop of another size is built with a warning.
`python extract_clips.py quay_living` writes the frames; the lane then shows frame `1 + floor((t - at) * 30) mod N`.
The frame is a function of the film time alone, so a cold seek and a stepped render agree across the wrap (the
selftest asks `lib/footage.js` for three periods and for single times out of order). A grade, a look or a group
goes on the clip like on any b-roll clip; `python tools/people_check.py broll/quay_living` and the ledger review
apply to the extracted frames.

`python tools/living_still.py verify footage/work/quay_living.living.json [--frames broll/quay_living]`
re-measures the finished loop, or the JPEG frames extraction wrote:

| Row | Passes when |
|---|---|
| `still outside` | outside the region's box no pixel differs between frames (within 2 levels and 16 px of margin on JPEG frames) |
| `feather` | on the outer feather the loop is under 2 levels from the plate (3 on JPEG frames) |
| `loop seam` | the frame count is the record's and the wrap is under 1.5 times a normal step |
| `region moves` | neighbouring frames differ by 0.3 level or more inside the region (`picture moves` for a whole-frame loop: 0.01) |

## 5. Worked example: the quay at first light

The Acme Freight film holds on the quay for 3.5 s while the narrator pauses. The working copy
`footage/work/quay.mp4` is locked off for its first six seconds; the water in the lower right moves, a crane
further left does not.

```bash
python tools/living_still.py build footage/work/quay.mp4 --span 1.0,4.0 --region ellipse:1380,820,300,160 --feather 32
#  loop      72 frames at 30 a second (2.40 s), crossfade, region 7.3 % of the frame
#  camera    0.08 px against the frozen frame, agreed by 14 of 16 patches (limit 0.5)
#  edge      the feather ring moves 12 % as much as the inside (warn 35 %, limit 60 %)
#  seam      the wrap differs 1.04 times as much as neighbouring frames (limit 1.5)
#  activity  the whole frame changes 0.61 level per half second (`no long freeze` needs 0.25)
```

A first try with the ellipse 80 px further left was refused: `motion crosses the edge of the region (the feather
ring moves 74 % as much as the inside; the limit is 60 %): move or enlarge the region so that its edge lies on
something still`. The shot plays the 2.4 s loop one and a half times; nobody can point at the wrap. A handheld
clip of the same quay was refused at `the camera moves 3.20 px against the frozen frame`; with `--stabilise` it
built, and the review looked at the region's edge in the loop before using it.

## 6. What this does not do

It does not invent motion: a photograph with no clip behind it stays a photograph (procedural atmosphere on a
still is not built). It does not mask by content; the region is a shape you draw. It does not remove a camera
turn, a zoom or a change of perspective. It does not judge whether the loop looks right: watch it three times
round before it goes in the film.

Selftest: `python tools/living_still.py --selftest` (a synthetic locked-off quay, the same with a sliding camera,
a ping-pong, a whole-frame loop, JPEG frames, the lane's frame index through node when it is installed; 8 to 20 s,
depending on the load, in a temporary folder that is removed).
