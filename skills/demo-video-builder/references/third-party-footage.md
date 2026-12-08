# Third-party footage - record what a clip is before the film uses it (v5.3)

A stock clip, a press reel, a public-domain film or a customer's own video comes with a licence, with conditions
and sometimes with people in it. Until v5.3 the ledger wrote "Own recording" for every video in the project, so a
stock clip was cleared before anybody had looked at it. Now nothing is cleared by default: the product recording is
the only footage that is taken as the team's own, and everything else is third-party until a person records four
things: where it comes from and under which licence, what it really shows, what the source asks for, and who is
in it.

Code: `tools/ledger.py` (the record, `footage`, `people`), `tools/people_check.py` (the sheets a person reviews),
`gates/ledger_gate.py` (`footage vetted`, `people cleared`), `tools/release_check.py` (the same facts in the release
report). Voices, the post and delivery are in `public-release-check.md`. Making a camera clip readable and grading
it is in `broll-ingest-and-grade.md`; which beat gets real footage at all is in `real-footage-and-3d.md`.

## 1. What counts as the product recording, and what does not

| in the project | the ledger records it as |
|---|---|
| `recording.mp4` | the product recording: "Own recording" |
| a file a clip in `clips.json` names with `"file"`, with no media folder on its path (`takes/open.mp4`, `recording_part2.mp4`) | the product recording |
| a file named with `python tools/ledger.py adopt --recording PATH` | the product recording |
| `broll/<clip>/` whose clip in `clips.json` reads from a product recording | extracted from it: "Own recording" |
| any other video (`assets/stock_city.mp4`, a video the scene loads) | third-party, licence UNKNOWN, people unreviewed |
| a file `clips.json` reads from under a media folder (`assets/`, `broll/`, `images/`, `img/`, `logo/`, `music/`, `sfx/`, `fonts/`, `vo/`) | third-party until somebody records what it is |
| a file `clips.json` reads from under a folder kept for other people's material (`footage/`, `stock/`, `press/`, `third-party/`, `third_party/`, `thirdparty/`, `downloads/`, `reels/`) | third-party until somebody records what it is |
| `broll/<clip>/` extracted from a third-party file | third-party, with the kind, licence, vetting and conditions of that file |
| a `broll/` folder or image that `clips.json` does not trace | third-party |

Every folder on the path counts, also for a file outside the project: `footage/raw/reel.mp4` and
`takes/stock/city.mp4` are both third-party. Keep your own takes in the project root or under `takes/`, and other
people's clips under `footage/` or `assets/`: the place then says what the clip is. A third-party clip saved
under `takes/` or in the root would be taken for a recording, so do not put one there.

A take of your own that lives in a media folder is declared once and stays declared:
`python tools/ledger.py adopt --recording assets/take2.mp4` (a video file; a path that does not exist, or a folder,
is refused with a sentence). A class a person recorded is never changed by a later `adopt`. A record written by
5.2.6 is read again by these rules on the next `adopt`: a stock clip that was recorded as "Own recording" becomes
third-party, and a folder that 5.2.6 traced to the recording stays as it is.

Frames the film made itself (a rendered 3D plate, an animation written to `broll/world/`) are neither the product
recording nor third-party. `adopt` cannot tell them from a stock clip, so a person says it once and the record
keeps that class:

```bash
python tools/ledger.py add broll/world --kind footage --source generated --licence "Rendered for this film"
```

## 2. The record

A third-party footage record in `media.jsonl` has `source.kind: "third-party"` and three blocks.

| field | meaning |
|---|---|
| `source.third_party` | `stock`, `press`, `public-domain` or `customer-supplied`; empty until recorded |
| `source.url` | where the clip comes from |
| `licence` | `{name, url, attribution, commercial_ok}`; `UNKNOWN` until recorded |
| `vetting.shows` | what the clip really shows, from looking at it |
| `vetting.stands_for` | what the film uses it as |
| `vetting.legible_text` | which signs, screens, liveries or badges can be read; "none readable" is an answer, an empty field is not |
| `vetting.checked_by`, `vetting.date` | who looked, and when |
| `conditions.credit` | the credit the source asks for, or `false` |
| `conditions.no_endorsement` | the source asks that no endorsement by it is implied |
| `conditions.people` | what the source says about recognisable people |
| `people.status` | `none`, `behind`, `distant`, `identifiable` or `unreviewed` |
| `people.clean_window` | first and last frame of the clip that the film may use |
| `people.crop` | how the picture is reframed to keep a person out |
| `people.permission` | where an identifiable person's consent is filed |
| `people.reviewed_by`, `people.date` | who looked at the sheets, and when |

What the four kinds usually ask for: a stock library has a licence text to read and sometimes a credit; a press
reel comes with the organisation's media terms, which often ask for a credit, for no implied endorsement and for
the permission of recognisable people; public-domain material has no licence fee and can still carry the same two
requests; customer-supplied footage needs the customer's written permission and its scope (internal, customer
room, public).

```bash
python tools/ledger.py footage assets/press_reel_harbour.mp4 --third-party press \
       --licence "Acme Press Office media terms" --licence-url https://press.example.com/terms \
       --url https://press.example.com/reels/harbour-2026 \
       --shows "a harbour control room at night: a wall of quay cameras, two consoles" \
       --stands-for "the operations room of the Acme Freight harbour" \
       --legible-text "a wall clock; no name, logo or screen text can be read" --checked-by "A. Reviewer" \
       --credit "Control-room footage: Acme Press Office" --no-endorsement yes \
       --people-condition "recognisable people need their permission"
```

Recorded once on the source file, the kind, licence and conditions reach every folder extracted from it. The vetting
reaches a folder that has none of its own. A working copy made by `tools/ingest.py` and a loop made by
`tools/living_still.py` are recorded as derived from their source and take its kind, licence, vetting and
conditions; the people review stays with the extracted frames (`broll-ingest-and-grade.md`, `living-still.md`).

## 3. Vetting: look before you write

- **The right place.** Read the screens and signs in the clip. A city traffic room cannot stand for a harbour
  control room: somebody who works in one will see it in a second. `shows` and `stands_for` are printed side by
  side in the release report so that a second person reads the pair.
- **Legible text.** Signs, liveries, badges, a channel on a wall screen, a name on a title card at the start of the
  reel. Soften or crop what can be read, or choose another stretch.
- **Label only what the picture shows.** A caption over real footage states what is in that picture, not what the
  story would like it to be.
- **Keep the never-on-screen names out of the notes.** The leak gate reads `media.jsonl` as authored text, and
  `media_index.md` travels in every share pack. Write "a carrier's name on a tail fin, readable", not the name.

## 4. People: `tools/people_check.py`

A note that says "people seen from behind" is a guess until somebody has looked at every frame. A person can face
the camera for two seconds at one edge of a dark shot, and a second person can walk in at the other edge once the
start is trimmed. Both are invisible at normal brightness on a small preview.

```bash
python tools/people_check.py broll/harbour                              # sheets under out/qa/people/broll_harbour/
python tools/people_check.py broll/harbour --from 45 --to 60 --every 1  # one boundary, every frame, in frames_45_60/
```

| output | what it is |
|---|---|
| `sheet_NN.jpg` | contact sheets, 6 columns by 5 rows, each frame brightened and labelled with its frame number |
| `edges_NN.jpg` | the left and right 22 % of each frame, 8 frames to a sheet, with rulers in source pixels |
| `people.json` | frames read, sampling, gain, the sheets, the face hint, what was written to the ledger |

- **Gain** is between 1.6 and 2.4: 150 divided by the clip's mean brightness, held inside that range. A dark graded
  shot gets 2.4, a daylight shot 1.6. `--gain` sets it inside the same range.
- **Sampling** is every frame up to 150 frames. A longer clip is sampled and the report says how many frames are
  not on the sheets. Measure a boundary on its own stretch with `--from A --to B --every 1`. Frames are read in the
  order of their numbers (`f_1000.jpg` after `f_999.jpg`). A file in the folder that does not open as an image is
  passed over and named in the output and in `people.json`: it has not been looked at.
- **Rulers** give x and y in source pixels from the top-left corner. Use them to measure both ends of a clean
  window, and how far the picture has to be enlarged from one edge, before you promise a trim. A first guess is
  usually short, and moving the start can bring a new person in at the other end.
- **The face hint** is optional: with OpenCV and a detector on the machine (the cascade files some builds ship, or
  a local model given with `--face-model`), frames with a face-like region are outlined and listed. It misses
  profiles, small faces and dark faces, and it marks things that are not faces. It changes no status.

The tool writes one status, `unreviewed`, and no other. After looking at every sheet, the person records the result:

```bash
python tools/ledger.py people broll/harbour --status behind --by "A. Reviewer" --clean-window 53-189
```

| status | a public film |
|---|---|
| `none` | may use the clip |
| `behind` | may use it: nobody's face can be seen |
| `distant` | may use it: too small to recognise |
| `identifiable` | only with `--permission "<where the consent is filed>"`, and the release report asks the owner to confirm it |
| `unreviewed` | may not use it |

`--by` is required for every status but `unreviewed`, and a status that clears a clip counts only beside that name:
a record that says `none` with no `reviewed_by` (a hand edit, another tool) reads as unreviewed. A clip that changes
after its review (a new extraction, a new grade) is unreviewed again: `adopt` resets it, and the gate treats a stale
record the same way without waiting for `adopt`. The safest clip holds nothing outside its clean window: set the
clip's `t0` and `t1` in `clips.json` to that stretch, extract again, run `people_check.py` again and record the
review on the trimmed clip. No tool checks that a scene plays only the clean window of a longer clip.

A file that frames were extracted from is judged through those frames: the `broll/` folder carries the review, and
the source file needs none of its own unless the scene plays the file itself. A still photo is checked the same
way (`python tools/people_check.py assets/team_photo.jpg`): its record gets the same people block, and `people
cleared` judges it like a clip.

## 5. The gates

| gate | passes when |
|---|---|
| `footage vetted` | every third-party footage record whose file is in the project has its kind, a licence and a complete vetting block, and every other footage record has a licence that is not UNKNOWN and does not refuse commercial use. A footage record that 5.2.6 wrote with no origin is listed with `warn:` until `adopt` classes it. One that 5.2.6 wrote without such a licence is listed with `warn:` too while the film is not public; it fails a public film, and any film once `adopt` has classed the clip as third-party |
| `people cleared` | on a public film: no clip is unreviewed, changed after its review, identifiable without a permission, or cleared with no reviewer named. An internal or a customer film passes and lists what is open with `warn:`; a `destination` that is none of the three fails the row |

Without a ledger both pass with "not configured, skipped". `python tools/ledger.py check` reports the same gaps
outside QA, and `export.py share_pack` refuses a pack while third-party footage has a licence UNKNOWN.

## 6. Worked example: a press reel in the Acme Freight film

The film needs eight seconds of a harbour control room. A press office publishes a reel; the segment is saved as
`assets/press_reel_harbour.mp4` and `clips.json` extracts it as the clip `harbour` (240 frames, 480x270 in this
example).

```bash
python tools/ledger.py adopt
#  footage_001  footage   assets/press_reel_harbour.mp4   <- third-party footage: record its source with `ledger.py footage` ...
#  footage_004  footage   broll/harbour/                  <- third-party footage: record its source with `ledger.py footage` ...
#  4 records added -> media.jsonl ; 2 licence UNKNOWN
python tools/people_check.py broll/harbour
#  240 frames 480x270, one frame in 2: 120 of 240 frames are NOT on the sheets, gain 2.40 (mean luma 29)
#  sheets  out/qa/people/broll_harbour/sheet_01.jpg  (4)      edges  .../edges_01.jpg  (15)
#  ledger  broll/harbour/ recorded as people: unreviewed
```

The sheets show a person at the right edge at the start and another at the left edge near the end. Each boundary is
measured frame by frame (`--from 45 --to 60 --every 1`, then `--from 185 --to 195 --every 1`): the first person is
gone after frame 52 and the second appears at frame 190. The source is recorded with the command of section 2, and
the review with `--status behind --clean-window 53-189`. For a public film the gates then read:

```
footage vetted     PASS  2 third-party clips: kind, licence and vetting on record
people cleared     PASS  1 clip reviewed for people: behind 1
```

and `media_index.md` carries the row a second reader needs:

```
| broll/harbour/ | press | Acme Press Office media terms | a harbour control room at night: a wall of quay cameras,
two consoles | the operations room of the Acme Freight harbour | a wall clock; no name, logo or screen text can be
read | credit: Control-room footage: Acme Press Office; no endorsement implied; people: recognisable people need
their permission | behind, frames 53 to 189 (A. Reviewer, 2026-12-07) | A. Reviewer 2026-12-07 |
```

The clip is then extracted again for frames 53 to 189 only, checked again and reviewed again, so the project holds
no frame with a person at an edge. Its entry in `clips.json` carries `"broll": true`: that mark is what makes the
row `shot edges` judge it as camera footage, so take the window from one take of the reel
(`broll-ingest-and-grade.md`, `shot-hygiene.md`). The credit the press office asks for is still open: the release
check looks for it in the film's text and in the post, and asks the owner where it goes.

## 7. What this does not do

It does not find clips, download anything or read a licence. It does not decide that a person is unrecognisable:
a person does, on the sheets. It does not check that a scene plays only the clean window of a longer clip. It is not
legal advice.

Selftest: `python tools/people_check.py --selftest` (5 s: sheets, rulers, gain, sampling, a stretch, the hint with
a stub detector, a clip of more than 999 frames, a file that is not an image, a video through one ffmpeg pipe, and
that the tool writes no status but `unreviewed`), `python tools/ledger.py --selftest` (11 to 19 s) and
`python gates/ledger_gate.py --selftest` (5 to 10 s); the longer times were measured on a busy laptop.
