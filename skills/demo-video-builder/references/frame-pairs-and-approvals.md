# Frame pairs and approvals — first and last still per shot, approved before the cut ships (v5.1)

Reviewers read a film from stills before they watch it. One still per shot (the golden set) says *what* a shot
is; two stills — the frame it opens on and the frame it leaves on — say whether the cut will work, because every
cut is the end frame of one shot meeting the start frame of the next. Code: `gates/snapshot.py --pairs`,
`tools/review_pack.py` (Approve start / Approve end → `approvals.json`), `tools/storyboard.py check --build`.

## Capture

```
python gates/snapshot.py --pairs out/<film>.mp4          # from the rendered film (ffmpeg, no browser)
python gates/snapshot.py --pairs scenes/film.html        # from the scene through the canary probe
```

For every segment — the title card, each footage shot, the closing card — the frame at `t0 + 0.1 s` and the frame
at `t1 − 0.1 s` go to `out/pairs/<label>_start.jpg` and `<label>_end.jpg` (960x540, `--png` for 1280x720), tiled as
rows START | END in `out/pairs/pairs.jpg`, listed in `out/pairs/pairs.json`
(`{label, t0, t1, start:{t, file}, end:{t, file}, changed_pct, static}`, and `held` on a locked film). Segments come from `scenes/shots.js`
(via node) or `out/timeline.json`. Segments under 0.3 s have no still to approve and are skipped. A pair whose two
frames differ by less than 0.5 % of pixels is flagged `static`: nothing moved — a slide, not a shot.

v5.3 changes two things, and neither touches a film without the keys:

- **A held product screen is not a slide.** On a film whose film.json says `"product_camera": "locked"` a footage
  shot whose two stills are the same picture is marked `held` (and not `static`) in `pairs.json`, and the listing
  prints `HELD`. The camera shows the recorded screen whole and still; a marker or the narration carries the
  shot. Cards keep `static`, and so does every shot of a film without the key. If nothing at all happens on a
  held screen, the remedy is real action (run the scroll, step the highlight, cut to real footage, shorten the
  beat and its words), not a camera move (`product-camera.md`).
- **A dissolve is not an end frame.** A segment that leaves through a ledger dissolve (`type: dissolve` in
  `out/timeline.json` `seams`) gets its END still 0.3 s before the window opens, where the frame is still that
  segment alone, unless the window would leave under 0.3 s of the segment (`joins-and-page-fades.md`). The still is
  not taken closer to the window: the frames next to a dissolve are softer in the encoded film, and `pair words`
  reads the text of that still. A marker that is on until the window (it fades over its last 0.25 s) is still fully
  drawn in it, so a footage shot that ends on a marker and leaves through a dissolve is no longer listed `HELD`.
  A segment too short to hold the still at least one frame after its START still keeps 0.1 s. The rule is one
  for a card and for a footage shot. `pairs.json` lists the segment up to where the window opens. A dissolve row
  whose window does not open before its own cut is not read as a window.

## Approve

`python tools/review_pack.py build --project .` shows the pair under every beat (a segment belongs to the beat whose
span holds its midpoint; a beat with two segments opens on the first START and leaves on the last END), with the
storyboard's `start:` / `end:` sentence beside each frame and two buttons: **Approve start**, **Approve end**. Save
writes `out/review/approvals.json` (`{pack, approvals:[{beat, start, end, by, at}]}`) — POSTed to `/approvals` when
served, downloaded beside `comments.json` when opened as a file. The header pill counts END approvals; an unapproved
END and a static pair are honesty flags. A `held` pair of a recorded beat on a locked film is listed as
information ("a held product screen on a locked camera"), not as a flag against the beat.

Approve the END frame first. It is the frame the next cut lands on, and the frame a reviewer remembers.

## The gate

Once `out/review/approvals.json` exists, `tools/storyboard.py check --build` (which `build_film.py` runs in
preflight) refuses while any beat's END frame is unapproved: `beat 06: END frame not approved (approvals.json)`.
`--require-approvals [path]` forces the check on; `--no-require-approvals` opts out for a drive-it run. The approval
is per pack version — a storyboard edit that changes an end state wants a new look at the frame, so re-run `--pairs`
and re-approve; the pack id (`<title>-v<version>`) is stored with the approvals.

## Why two frames and not the film

- A still is reviewed in a second; a film takes its own length. Ten shots are twenty stills on one sheet.
- A wrong end frame is visible before a render exists: `storyboard.py sheet` prints the two sentences, `--pairs`
  on the scene prints the two frames, and the pair is compared with the sentence, not with a memory of the film.
- The approval is a record. `approvals.json` says who approved which frame and when; the lock (`--lock`) and the
  `review lock` gate remain the sign-off for the whole plan.

Selftest (no browser): `python gates/snapshot.py --selftest --pairs` builds a synthetic film with a title, a sliding
shot, a frozen shot and a close, and checks the plan, the files, the times, the static flag, the `held` mark of a
locked film and the END still of a segment that leaves through a dissolve.
`python tools/review_pack.py --selftest` maps synthetic pairs to beats, posts approvals and proves the storyboard
check reads the same file.
