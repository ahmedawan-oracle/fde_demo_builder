# Takes — what every build cost, kept until the review is locked (v5.1)

A retake is free in pixels (two renders are byte-identical) and not free in time. The take ledger says what each
build cost, whether its picture changed, and how its gates went; retention keeps every take's scene and film until
the plan is signed off, so a reviewer can ask for "the one before" and get it. Code: `tools/takes.py`,
`build_film.py` (`take_ledger()` at the end of a build).

## The ledger — `out/takes.jsonl`

One line per build:

```
{"take": 21, "when": "2026-12-08T02:46:23", "scene_md5": "8ac3…", "wall_s": 680.8, "frames": 1631, "workers": 3,
 "gl": "software", "gl_renderer": "ANGLE (…)", "film": "out/Acme_Monday_Film_DRAFT_v1.mp4",
 "colour": {"policy": "bt709-tv/1", "threads": 4}, "draft_mark": false,
 "picture": {"file": "out/seg_film.mp4", "bytes": 3951227},
 "gates": {"pass": 119, "fail": 0, "failed": [], "profile": "full"}}
```

`scene_md5` is the md5 of `scenes/film.html` + `scenes/shots.js`: two takes with the same hash rendered the same
picture, so a changed hash beside a gate flip says which edit did it. `gl` / `gl_renderer` come from the render
receipt (the last JSON line `render_frames.js` prints); `wall_s` is the whole build. `gates` is `null` until
`takes.py annotate` fills it after `qa_film.py` has written `out/qa_report.json` (QA runs after the build). The
record above is a build of the shipped Acme sample on a busy machine, with the verdicts of its full QA run
(119 rows) annotated.

`colour` (v5.3) is the delivery colour policy the picture was coded with and the encoder's thread count, as the
renderer reported them (`tools/colour.py`, `delivery-colour.md`). A take written before 5.3 has no such key, and
that is how QA and the span tool know an older picture: the colour rows of QA warn, and do not fail, on a film
for which no take records a policy, and `python tools/span.py render --patch` joins a new range only to a take
that was built on the policy in use. `python build_film.py --skip-render` probes the picture itself: it refuses
one rendered before the policy and says to render it once more.

`draft_mark` and `picture` (v5.3) say whether the scene drew the Draft mark on the picture of this take (film.json
`"labels": {"draft": true}` with a status other than approved while it was rendered) and which picture the film
was made from, `out/seg_<name>.mp4`, with its size. The moment a render ends the build also writes a small record
beside the picture, `out/seg_<name>.render.json` (`{picture, draft_mark, when, after_take}`), so a build that
stops after the render still leaves the mark on record. A build with `--skip-render` keeps the value of the
picture it reuses, as long as the file still has the size on record; otherwise its take says nothing about the
mark, and neither does a take written before 5.3. `tools/deliver.py` reads this record and refuses a film whose
picture carries the mark, whatever film.json says by then. A later take that says nothing does not clear a mark;
a new render does (`media-ledger-and-export.md`, section 6).

```
python tools/takes.py list        # take · when · wall s · frames · workers · gl · gates · scene hash · same / CHANGED
python tools/takes.py time        # last, median and total wall seconds; frames rendered per wall second
python tools/takes.py annotate    # copy the gate verdicts of out/qa_report.json onto the newest take
```

## Retention — `.history/takes/<take>/`

`build_film.py` calls `takes.py keep` after every build: `scenes/film.html`, `scenes/shots.js`,
`out/timeline.json`, `out/qa_report.json` (when present) and the film are copied under `.history/takes/004/`
with `take.json`. Nothing is deleted on its own. Once `tools/review_pack.py --lock` has written `signed off by`
into `## Locked`:

```
python tools/takes.py prune --after-lock [--keep 1]
```

removes the older takes and keeps the newest `--keep`. Before the lock the command refuses — a reviewer's "go
back two takes" must still be answerable while the plan is open. `.history/` never leaves the project in a share
pack (`export.py share_pack` excludes it); the scaffold's `.gitignore` lists it.

`python tools/clean.py` (v5.3) lists the same older takes together with everything else a project can give
back, under the same sign-off rule. A take cannot be made again, so `--delete` alone leaves it: `--delete
--include takes` names it. A take that goes is marked `"removed": {"when", "by", "bytes"}` in its own record of
`out/takes.jsonl`, and every deletion is logged in `out/clean_log.jsonl` → `disk-and-cleanup.md`. Beside that
tool `takes.py prune` follows the same rules: a take that `clean_keep.txt` names, as its folder or through one
file in it, stays whole and is named in the message, and a take that goes is marked and logged the same way,
with `"by": "tools/takes.py prune"`. A project that has a `clean_keep.txt` is refused when `tools/clean.py` is
not beside `takes.py`, because nothing could read the keep list.

Two more things read the takes since v5.3. `tools/deliver.py` lists the retained copy of the delivered film
under `.history/takes/` among the other copies it finds; it deletes nothing. A span (`tools/span.py`) is not a
take of the film: the number in its name (`out/spans/<name>_<a>-<b>_take<n>.mp4`) counts the renders of that
range, and a span adds no line to the ledger.

Selftest: `python tools/takes.py --selftest` — two synthetic takes with a scene change between them, annotate
from a QA report, keep, time per take, prune refused before the lock and applied after it, prune beside
`tools/clean.py` (the keep list, the mark in the ledger, the deletion log), and the Draft mark on record (a take,
a build with `--skip-render`, the record beside the picture).
