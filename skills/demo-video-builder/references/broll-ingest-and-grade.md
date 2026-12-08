# B-roll ingest and grade - an SDR working copy, look recipes, grade groups and bounds by source (v5.3)

Camera footage is not a screen recording. A phone clip is often HLG, 29.97 or 60 frames a second with a variable
rate, stored sideways and 10 bits deep; extraction reads a 1920x1080, constant-rate, upright SDR file and garbles
anything else. Once a clip is readable it still has to sit in the film's light, and one camera is usually cut into
several shots. This reference covers both halves: making the one copy the film reads, and grading it inside bounds
that depend on what the clip is. Product pixels are still never recoloured.

Code: `tools/ingest.py` (probe, normalise, preview, still, check), `tools/grade.py` (looks, groups, tables, scopes),
`looks/*.json` (the recipes), `gates/grade_gate.py` (`broll grade`), `gates/continuity_gate.py` (`look continuity`).
What a clip is, its licence and who is in it are recorded first: `third-party-footage.md`. A held shot with one
moving region, and a clip that loops: `living-still.md`. Which beat gets real footage at all:
`real-footage-and-3d.md`. On a locked film camera footage may be cropped to fill the frame and gets no push and no
drift: `product-camera.md`.

## 1. The path of a camera clip

| Step | Command | Leaves |
|---|---|---|
| record what the clip is | `python tools/ledger.py footage footage/raw/quay.mov --third-party stock ...` | kind, licence, vetting, conditions in `media.jsonl` |
| read the clip | `python tools/ingest.py probe footage/raw/quay.mov` | findings, each with its fix; exit 1 when a copy is needed |
| make the copy | `python tools/ingest.py normalise footage/raw/quay.mov --cadence conform` | `footage/work/quay.mp4`, `footage/work/quay.ingest.json`, a ledger record derived from the source |
| name it | paste the printed entry into `clips.json` (`"broll": true`) | a seq clip that reads the copy |
| check and extract | `python tools/ingest.py check` then `python extract_clips.py quay` | `broll/quay/f_NNN.jpg` |
| review people | `python tools/people_check.py broll/quay`, then `ledger.py people ...` | the people status the grade bounds read |
| grade | `"grade": {"look": "dawn-warm", "strength": 0.5}` or `{"group": "quay-cam"}`; extract again | graded frames, each clip's `grade_key` in `broll/<clip>/meta.json`; `python tools/grade.py groups` says what to extract again |
| QA | `python qa_film.py` | rows `broll grade` and `look continuity` |

## 2. Probe

`ingest.py probe <clip>` reads the container and the first 600 frames at 160x90 (`--frames N`; 0 reads as many as
it reads at most, 3600, and says so in a note when the clip is longer). A finding is `fix` (make a working copy
before extraction), `refuse` (this tool cannot convert the clip) or `note`. The cadence found on the frames read
is taken to hold for the whole clip: for `dedupe` on a clip longer than the read, look at the copy.

| Finding | Level | Found when |
|---|---|---|
| `hdr` | fix | the transfer is PQ or HLG, in the stream header or on the first frames |
| `wide-gamut` | fix | SDR with BT.2020 or P3 primaries |
| `single-layer-hdr` | refuse | Dolby Vision profile 5: no standard picture under the proprietary layer |
| `still-image` | refuse | one packet of a still-picture codec (JPEG, PNG, WebP): a photograph goes through `ingest.py still`, and `normalise` refuses it too |
| `variable-rate` | fix | more than 1 % of the intervals between timestamps differ from the median by over 10 % (1.5 ms at least: a container with a 1 ms clock is not a variable rate) |
| `rotated`, `pixel-shape`, `interlaced` | fix | a display rotation, pixels that are not square, a field order or an interlace flag |
| `size` | fix | the displayed picture is not 1920x1080 |
| `rate` | fix | a constant rate that is not the film's; the fix names the cadence that suits the ratio |
| `cadence` | fix | frames repeat the one before in a regular pattern (period 2 to 12, seen at least three times): the file holds fewer pictures a second than it says |
| `stillness` | note | 30 % or more of the frames do not change, in no regular pattern: a still shot |
| `hard-cut` | note | a frame differs from the one before by 18 levels or more and by five times its neighbourhood: the clip holds a cut |
| `log` | note | in 80 % of the sampled frames the 1st percentile of luma is 8 or more, the 99th 200 or less, the deviation 42 or less and the mean chroma 20 or less: probably log-encoded. A hazy scene reads the same, so this is a warning |
| `bit-depth`, `untagged`, `start-offset`, `keyframe`, `packet-duration`, `audio`, `gaps` | note | 10 bits; no colour tags (taken as BT.709 from 720 lines up); a first timestamp that is not 0; a first keyframe that is not the first frame; packet durations that contradict the timestamps; whether the sound decodes; dropped frames |

The frame rate is the container's own fraction when the timestamps agree with it within 0.2 %, else the measured
rate. 29.97 and 30 are 0.1 % apart, so a rate is never rounded to "about 30".

## 3. The working copy

`ingest.py normalise <clip>` writes one file: constant rate, progressive, upright, square pixels, 1920x1080, 8-bit
4:2:0, BT.709 matrix, primaries and transfer, limited range, H.264 at CRF 12 with a keyframe every second, no sound,
no metadata. The copy is read back and the run fails if its tags, size or rate are not these. On one ffmpeg build
the same clip and settings give the same bytes (the selftest compares two runs), and a copy that is already
current is not made again. The encoder's colour arguments and thread count come from `tools/colour.py`.

Untagged video: camera footage goes through `tools/ingest.py`, which reads 720 lines or more as BT.709 and a
smaller picture as BT.601, and writes a tagged working copy. Every other encode reads untagged input as 5.2.6 read
it (BT.601), so a product recording decodes exactly as before (`delivery-colour.md`).

**The clip window.** Take the window of a clip (`--from` and `--to` here, `t0` and `t1` in `clips.json`) from one
take of the source. `ingest.py probe` notes a cut it finds in the frames it reads (`hard-cut`), and
`python gates/shot_edges_gate.py --luma <source.mp4>` lists every cut of the source with its time. A window that
crosses one shows another picture for a few frames at one end of the shot, and `shot edges` fails it as `the
footage changes picture inside the shot`, also when the two pictures are equally bright and also under the film's
opening or closing fade. The `"broll": true` mark in `clips.json` decides: with it the picture check and the frozen
check judge the clip as camera footage; without it a change of picture is only noted or warned about and the
frozen check is in practice not run. Footage slowed by showing every frame two or three times is recognised and is
not read as cuts (`shot-hygiene.md`).

**HDR to SDR.** The conversion is a 65-point table this tool computes and applies with ffmpeg's `scale` and `lut3d`
(no optional filter is needed):

| Stage | What happens | Numbers |
|---|---|---|
| signal to light | HLG: inverse OETF, then the reference OOTF. PQ: the ST 2084 curve | HLG display peak 1000 cd/m2, system gamma 1.2 |
| reference white | scaled to 1.0, the SDR white | 203 cd/m2 = 75 % HLG signal = 58 % PQ signal |
| roll-off | on the largest channel: unchanged to the knee k, then `k + (1-k)(1-exp(-(x-k)/(1-k)))` | `--rolloff soft` k 0.6, reference white at 93.6 % signal; `firm` k 0.8, 96.9 % |
| gamut | BT.2020 (or P3) to BT.709 in linear light; a colour outside BT.709 moves toward its own grey only as far as it needs to fit | grey stays grey to 1e-9 |
| SDR | gamma 1/2.4, dithered to 8 bits | 18 % grey (38 % HLG signal) lands at 42.6 % |

Measured on an HLG ramp in the selftest: signal 20, 38, 50 and 75 % read 57, 108, 143 and 238 in the copy, where
the formula gives 57.4, 108.5, 143.5 and 238.5. The tone curve is a matter of taste per camera:
`ingest.py preview <clip>` writes one frame three ways (as it is, soft, firm) for the owner to choose once.

**Cadence.** One explicit policy per clip:

| `--cadence` | What it does | Refused when |
|---|---|---|
| `nearest` (default) | the frame nearest in time; frames are dropped or repeated | never |
| `conform` | every source frame once at the film rate; 29.97 to 30 plays 0.10 % faster and says so | the speed would change by more than 4 %; the source rate is variable |
| `dedupe` | the unique frames of a duplicated cadence, once each. A 60 fps file with 20 pictures a second becomes a 20 fps copy and its clip is given `"fps": 20`; a unique rate within 4 % of the film's runs at the film rate | no regular cadence was found |
| `blend` | neighbouring frames mixed to the film rate, after dedupe when the cadence is duplicated | the clip is a product recording |

**Geometry.** `--fit cover` (default) fills the frame and crops the rest; `contain` shows the whole picture between
bars. `--crop x,y,w,h` picks the window first, in displayed pixels. The run says when the picture is enlarged (a
portrait clip under `cover` is enlarged 1.78 times) and which sides are cropped. `--from` and `--to` are snapped down
to a source frame and passed to ffmpeg floored to six decimals, so a trim never starts one frame late.

**Product recordings.** A file with no media folder on its path, or one the ledger records as a recording, is a
product recording (the ledger's own rule; `--product` says so by hand). It may be given a constant rate or its
duplicates removed. It is never tone-mapped, never gamut-converted and never blended; its copy is written beside
the take (`takes/take2_work.mp4`), so the folder rule still takes it for a product take.

**The record.** `<copy stem>.ingest.json` holds the source path, sha256 and probe facts, the settings, the filter
chain, the table's sha256, the ffmpeg version, the copy's sha256, frame count and tags, and the `clips.json` entry.
It carries no date, so two runs write the same file. When the project has a media ledger, the copy is recorded as
footage derived from its source: `source.recording` names the source, and kind, licence, vetting and conditions come
from the source's record, so `footage vetted` passes for the copy when it passes for the source. Record the source
first. A source recorded later reaches the copy, but not frames that were already extracted from the copy: record
the copy as well then (`ledger.py footage footage/work/quay.mp4 ...` reaches its frames). The people review is
never copied: the frames the film shows carry it. The copy of a plate the ledger records as made for the film
(`--source generated`) stays the film's own and keeps that licence statement; no vetting is asked of it. A project
with no ledger gets the copy and its record, and no ledger is started.

Refused before anything is written: a `--size` with an odd width or height, a `--fps` under 1, a negative `--from`
or `--to`, a `--from` at or past the end of the clip, a still picture, a copy that would overwrite its source, and a
file at the copy's path that is the working copy of another source or that this tool has no record of making.
Without `--out` the copy is named after the source's file name, so two sources of one name share a path: give the
second its own `--out`, or `--force` to replace what is there. The copy is encoded as `<copy stem>.part.mp4`
beside its place and moved there once it passes its own check, so a run that is stopped leaves an earlier copy as
it was.

## 4. Stills and the check

`ingest.py still <image>` applies the orientation tag, converts from the embedded colour profile to sRGB and saves
an 8-bit PNG with no profile and no metadata. HEIC and HEIF are read with `pillow-heif` when it is installed, else
by ffmpeg (which does not see an embedded profile; the run says so). A photograph needs a licence on record like
any other image.

`ingest.py check` reads every clip of `clips.json` against its source from the container alone (two ffprobe calls
a source; three packets of picture are decoded). Findings, exit 1: a b-roll source that is HDR, wide-gamut,
variable-rate, sideways, interlaced or non-square and is not a working copy; a working copy that changed after it
was made; a seq clip on a source that is not 1920x1080 (the frames would be garbled); a crop or band that does not
fit the picture; a window past the end of the source; an extracted frame count that differs from the plan. A
product recording with a variable rate is a note: extraction samples it by time, as it always has.

`python build_film.py` runs the check in its preflight when the project holds an ingest record (a
`<copy>.ingest.json` beside a source that `clips.json` or `film.json` names, in a `work/` folder beside its `raw/`
folder, in the project folder or under `footage/`), and its findings stop the build. A project that never ran the
ingest tool is not checked, as on 5.2.6. With `tools/ingest.py` and ffprobe present, `extract_clips.py` also stops
on a seq clip whose source does not decode to 1920x1080 and prints the `normalise` command.

## 5. Looks

A look is a recipe file, `looks/<id>.json`, applied at a strength:

```json
{"id": "dawn-warm", "intent": "First light: a warm low sun, cool lifted shadows, soft highlights.",
 "adjust": {"exposure": 0.06, "contrast": 0.05, "shadows": 0.10, "temperature": 0.55, "tint": 0.06,
            "saturation": 0.05, "vibrance": 0.12, "shoulder": 0.40,
            "split_tone": {"pivot": 0.5, "shadow_tint": [-0.012, 0.0, 0.022],
                           "highlight_tint": [0.030, 0.012, -0.026], "amount": 1.0}},
 "strength": {"default": 0.5, "min": 0.3, "max": 0.7},
 "use_for": ["dawn", "sunrise", "golden hour"], "never_for": ["product screen", "night", "interior under lamps"]}
```

`out = in + (recipe(in) - in) * strength`, after the grade's own corrective keys. A strength above the band is
refused (past its band a look reads as a filter); under the band is allowed and noted. A project's own `looks/`
folder is searched first, so a film can carry a recipe of its own. `python tools/grade.py looks` lists them.

The house set, with what each does at strength 0.5 to the selftest's reference picture (a fictional harbour at
dusk, mean luma 102, warmth R - B of -34 levels). The selftest locks these four numbers per recipe, so a changed
recipe or a changed line of the maths is noticed:

| Recipe | For | Luma | Warmth | Contrast | Chroma |
|---|---|---|---|---|---|
| `neutral-day` | daylight that should look as shot | -1.5 | -3.0 | x1.04 | x1.08 |
| `overcast-clean` | flat grey daylight made clean | +2.7 | -10.0 | x1.08 | x1.20 |
| `tungsten-interior` | a room under warm lamps | -0.7 | +6.5 | x1.02 | x0.89 |
| `control-room` | a dim room lit by its screens | -13.3 | -7.6 | x0.95 | x1.10 |
| `night-exterior` | night outside, lamps kept warm | -13.4 | -3.8 | x0.93 | x1.03 |
| `dawn-warm` | first light | +3.5 | +8.7 | x1.00 | x0.94 |

Two moves were added to the adjust maths for recipes (b-roll only):

- `shoulder` s, 0 to 1, per channel. Unchanged up to the knee `1 - 0.4 s`; above it `u / (1 + 5u/9)` with
  `u = (c - knee) / (1 - knee)`. The slope is 1 at the knee and `1 + 0.5 s` lands on 1. At s 0.5: nothing changes
  below 0.80, 1.00 becomes 0.93, and 1.25 (what exposure pushed over white) comes back to 1.00.
- `split_tone` `{pivot, shadow_tint, highlight_tint, amount}`. Two colour offsets, each made luma-neutral and each
  channel within 0.10, weighted by smooth luma masks that cross at the pivot. Deep black (under 6 %) and clipped
  white (over 94 %) are left alone.

Order: exposure, shadows and highlights, black and white point, temperature and tint, contrast, shoulder, split
tone, vibrance, saturation, table, look. A grade written before v5.3 gives the same numbers: the selftest compares
the old maths and the new value for value. A look costs one to two seconds for a 1080p frame at extraction
(measured: 1.0 s for `neutral-day`, 1.8 s for `dawn-warm`, against 0.3 s for a plain correction), so a 12 s clip of
360 frames takes several minutes: choose the look on one frame with the compare sheet first.

`python tools/grade.py compare broll/quay/f_001.jpg --looks all out/qa/looks.png --flags` puts the original and
every recipe on one sheet, each with its clipped share, cast and skin-cluster angle.
`python tools/grade.py scopes <frame or clip> [--t S]` writes a luma waveform, an RGB parade, a vectorscope with the
skin-tone line at 123 degrees and a histogram, with the same flags as numbers under them.

## 6. Grade groups, guard points, tables

**Groups.** One camera cut into five shots is graded once. `grade_groups.json`, beside `clips.json`:

```json
{"quay-cam": {"look": "dawn-warm", "strength": 0.5},
 "room-cam": {"exposure": -0.10, "look": "control-room", "strength": 0.4}}
```

A clip joins with `"grade": {"group": "quay-cam"}`. Rules: a clip's own grade replaces the group's and nothing is
merged (a grade that names a group carries nothing else but guard points); groups do not nest; an unknown id stops
the extraction; a product clip may join a group of corrective keys only. `grade.py groups` lists every graded clip
with the key of its resolved grade (16 hex digits over the grade, the recipe and the bytes of a named table). A
group edit changes the key of its members and of no other clip. Extraction writes the key of a graded clip into
`broll/<clip>/meta.json` (`grade_key`); for clips extracted by an older `extract_clips.py`, `grade.py groups --stamp`
records the keys in `out/grade_keys.json` instead (it exits 1 and names the clip when a grade does not resolve).
From then on `grade.py groups` names the clips to extract again and exits 1, and `broll grade` warns.
`grade.py compare --groups` writes one page per group, every
member as shot and graded. `grade_groups.json` and a recipe may be saved with a byte-order mark and CRLF line ends.

**Guard points.** For an object whose colour must hold (a livery, a product in the picture):
`"grade": {"group": "quay-cam", "guard": [[1210, 640, "crane"]]}`, in clip pixels counted inside the crop. Each
5x5 patch keeps its hue within 6 degrees and its saturation within 10 points, or the extraction stops and names
the point. A point outside the picture is refused. The points are fixed positions and are read on every frame of
a seq clip, so guard an object that stays where it is.

**Tables.** A `.cube` must be 3D, 2 to 65 points a side (grading applications export 65), with exactly N^3 finite
rows; a failure names the line. A larger table, up to 129, is resampled to 65 and says so. `grade.py bake-lut
--look dawn-warm --strength 0.5 out/luts/dawn.cube [--size 65]` writes six decimals and LF line ends, refuses a key
that depends on where a pixel is, and reads the file back at every lattice point (within one level; the selftest
measures 0.02 level between a 65-point look and the numpy path). Keep baked tables under `out/`: they are build
products, and their sha256 is printed and enters every grade key. A table named by a relative path is looked for
in the working directory, then in the project. Two faults of the 5.2.6 ffmpeg fragment (`grade.py lut`,
`grade.py filter`) are fixed, and the selftest runs the fragment for both: the path is quoted, so an absolute
Windows path and a folder name with an apostrophe work; and the table is mixed in at the stated intensity (the old
fragment mixed in the remainder: `--intensity 0.4` gave 60 % of the table; measured now, 1.2 levels from the
numpy lookup at 0.4).

## 7. Bounds by source, and the two gate rows

`broll grade` judges every clip marked `"broll": true` that carries a grade by what the media ledger says the clip
is. The source type is read from the clip's own record (`broll/<clip>/`, else the file it reads), not from a
second list:

| The ledger says | Allowed |
|---|---|
| the product recording, or extracted from it | corrective keys inside the product limits. A look, a table or saturation fails, whatever the `broll` flag says |
| third-party, people `behind`, `distant` or `identifiable` | corrective keys only; exposure within 0.15 EV, temperature and tint within 0.10, saturation within 0.05; a look or a table at 0.6 at most |
| third-party, people not reviewed | the same bounds, reported as `warn:` until a person records the review |
| third-party, review reset because the frames changed | the bounds of its last review. The ledger resets a people review when a clip changes, and a new grade changes the frames: a clip in which a person recorded people stays under the people bounds until it is reviewed again |
| third-party with nobody in it, or made for the film (`--source generated`) | the b-roll kit; a look no stronger than the top of its band |

It also fails a grade that does not resolve, and a look on a source whose transfer is PQ or HLG and that is not a
working copy (a table alone on such a source, which 5.2.6 allowed, is a warning). It warns when a clip was
extracted before its grade changed, and when the working copy's source was flagged as probably log-encoded. No
graded b-roll clip: `not configured - skipped`. No ledger, or a record written before v5.3: the bounds by source
are not judged and the detail says so.

`look continuity` reads each story shot of the finished film (shots of `broll` clips, plus the windows in
`qa.json` `continuity.also`) at 2 frames a second, 160 px wide, and compares it with the story shot before it and
with the first story shot of its act. It leaves out the first and last 0.25 s of a shot and every seam window of
`out/timeline.json`, where the picture is a mix of two shots (the selftest reads a film whose frames carry their
own number: a shot from 0.76 to 2.26 s is measured on frames 31, 46 and 61). At most 24 frames are read, the
first 12 s of a longer shot; a shot with no end of its own ends where the next shot starts.

Outside tolerance: luma off by more than 15 % (and 6 levels), contrast or saturation by more than 25 % (and 4
levels), warmth by more than 12 levels. The row does not fail on what it measures: statistics do not see what a
picture shows. It fails when the film cannot be found, or when its own `continuity` block cannot be read (a region
that is not `[x, y, w, h]`, a tolerance that is not a number). It names the worst cut and the correction in adjust
terms (`exposure = log2(luma A / luma B)`, `saturation = chroma A / chroma B - 1`, `temperature = (warmth A -
warmth B) / 40.8`) and writes the two shots of the three worst cuts side by side under `out/qa/continuity/`. A
deliberate change of light is declared in `continuity.breaks`. With burned-in captions the bottom 18 % of the
frame is left out.

## 8. Worked example: the Acme Freight harbour film

Two sources. A phone clip of the quay at first light, `footage/raw/quay.mov`: probe finds `hdr` (HLG, 10 bits),
`rate` (59.94) and `size` (3840x2160). A press reel of a control room, `footage/raw/room.mp4`, already recorded in
the ledger as `press`, with two operators seen from behind.

```bash
python tools/ingest.py preview footage/raw/quay.mov            # the owner picks soft
python tools/ingest.py normalise footage/raw/quay.mov          # nearest: 59.94 -> 30, one frame in two
#   colour    arib-std-b67 to SDR by a 65-point table, roll-off soft
#   copy      1920x1080, 372 frames at 30 a second (12.400 s), BT.709 limited range, sha256 ...
#   clips.json  {"name": "quay", "kind": "seq", "file": "footage/work/quay.mp4", "t0": 0, "t1": 12.4, ...}
python tools/ingest.py normalise footage/raw/room.mp4 --from 4.2 --to 12.0
python tools/ingest.py check                                   # every clip can be extracted
```

`clips.json` cuts the quay copy into `quay_wide`, `quay_crane` and `quay_water`, all with
`"grade": {"group": "quay-cam"}`; `grade_groups.json` gives the group `dawn-warm` at 0.5. The room clip gets
`{"exposure": -0.10, "look": "control-room", "strength": 0.5}`. After extraction and the people review:

```
broll grade        PASS  4 graded b-roll clips within bounds (1 with people, 3 story footage)
look continuity    PASS  4 story shots; warn: 2 of 5 comparisons outside tolerance; worst: room at 21.40 s against
                         the previous shot quay_water: luma x0.71, warmth -19 levels; to match it grade the later
                         shot exposure +0.49, temperature +0.47 (out/qa/continuity/)
```

The room is meant to be darker and cooler than the quay, so the cut is declared:
`"continuity": {"breaks": [[21.4, "inside the control room"]]}`. Raising the room's look to 0.7 would fail
`broll grade`: `room (third-party, people behind): look control-room at 0.70 is over 0.6 for footage with people`.

## 9. What this does not do

It does not choose a look, and it cannot see whether a look suits a picture: the compare sheet and the owner do.
It does not stabilise, denoise, sharpen or blur footage, and it does not soften signs or screens in a clip. It does
not convert log footage; that needs the camera maker's table. The log test and the continuity row are warnings.
`ingest.py check` is a tool, not a QA row. It is not a substitute for looking at the graded frames at full size.

Selftest: `python tools/ingest.py --selftest` (synthetic HLG, 29.97, tripled-cadence, sideways, variable-rate and
interlaced anamorphic clips), `python tools/grade.py --selftest`, `python gates/grade_gate.py --selftest` and
`python gates/continuity_gate.py --selftest`. Measured on a laptop that does nothing else: about 20 s, 10 s, 25 s
and 5 s; two to four times as long beside other builds, so run the ingest selftest alone. All run in a temporary
folder that is removed.
