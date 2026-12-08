# Disk and cleanup - what a film leaves on disk, what can go, and what the next build needs (v5.3)

Every build adds files: a silent render, five sound files, a copy of the take, canary frames, QA scratch. A render
that is stopped half-way leaves its part files behind. None of it is large for a 40-second film, and all of it adds
up over twenty takes of a five-minute one. `tools/clean.py` lists what a project can give back, with the reason each
item is safe to delete and how it comes back, and deletes only on request. The same tool estimates what the next
build writes and compares it with the free space.

Code: `tools/clean.py`. It reads `tools/takes.py` for the sign-off; the only files it writes are its own log and
the take ledger, both in `out/`. Sizes are printed the way the Windows file manager counts them: 1 MB = 1,048,576
bytes. The takes it waits to prune are in `takes-ledger.md`, the range renders under `out/spans/` in
`span-render-and-review-sheets.md`, and the narration takes it never lists in `takes-and-revoice.md`.

## 1. What one build leaves

Measured on the shipped Acme sample (54.4 s, 1631 frames, one build and one full QA run):

| where | size | what it is |
|---|---|---|
| `out/seg_film.mp4` | 3.8 MB | the silent render: 2.4 kB a frame for a still interface |
| `out/Acme_Monday_Film_DRAFT_v1.mp4` | 3.3 MB | the film |
| `out/*.wav` | 74.6 MB | five sound files (raw, mix, master, voice stem, effects), 14.9 MB each: 24-bit, 48 kHz, stereo |
| `out/canary/` | 1.5 MB | 18 frames of the determinism check, the build's and the QA run's |
| `out/qa/` | 1.1 MB | gate reports, motion sheets, and the gates' own crops |
| `.history/takes/001/` | 3.3 MB | the copy kept of the take |
| `broll/` | 5.0 MB | the extracted clips |

`out/` holds 84.7 MB after that run. The sound is fixed by the length; the picture grows with what moves on screen.

## 2. What `clean.py` lists

```bash
python tools/clean.py                              # a dry run: the list, nothing deleted
python tools/clean.py --delete                     # delete what the list shows and a build, a QA run or an extraction brings back
python tools/clean.py --delete --include drafts    # also the older drafts, which cannot be made again (takes; drafts,takes)
```

| item | where | why it is safe | how it comes back |
|---|---|---|---|
| render leftovers | `out/**/*.partN.mp4`, `concat_parts.txt`, `out/precredit_*.mp4`, `out/taps/tap_f*.mp4`, `out/shots_dump_*.js` | a render or build that finishes removes them itself | the next build writes its own |
| canary frames | `out/canary/` | every build renders them again | `python build_film.py` |
| studio taps | `out/taps/tap_f*.png`, `out/taps/_shim.html` | stills rendered on request | `python tools/studio.py --tap <seconds>` |
| span clips | `out/spans/` | review clips of a range; never shipped | `python tools/span.py` |
| QA scratch | `out/qa/legible/`, `out/qa/spec/`, `out/qa/capbg/`, `out/qa/platebg/`, `out/qa/colour/`, `out/qa/blank/`, `out/leak_frames/` | a gate's or a tool's own frames and crops, written again at every run | `python qa_film.py` |
| recognition caches | a file or folder under `out/` named `cache`, `*_cache` or `*_cache.json`, for example `out/leak_ocr_cache.json`; the transcripts of the spoken-word check, `out/qa/voice_heard.json` and `out/qa/voice_heard_track.json` | a scan gives the same result without them | the next scan reads the frames again, once (slower that one time); the next QA run transcribes once more |
| unreferenced clips | `broll/<name>/` | see below | put the clip back into `clips.json`, then `python extract_clips.py <name>` |
| temp leftovers | the system temp folder, with `--global` | see section 4 | each tool makes a new one at every run |

Two more items are listed apart, because they cannot be made again. `--delete` alone never removes them:

| item | where | when it is listed | what removes it |
|---|---|---|---|
| older takes | `.history/takes/NNN/` beyond the newest `--takes` (default 1) | only once `STORYBOARD.md` is signed off | `--delete --include takes` |
| older drafts | `out/<Title>_DRAFT_vN.mp4` beyond the newest `--takes`: the film's, each language variant's, each cut-down's | only once `STORYBOARD.md` is signed off | `--delete --include drafts` |

`--include drafts,takes` names both. `--include` without `--delete`, or with another category, is a usage error.

A `broll/<name>/` folder is listed only when all of this holds: `extract_clips.py` wrote it (its `meta.json` says
so), no clip list in the project names it (`clips.json` or another list of clips beside it; a note left in the list
does not weaken it), no scene, storyboard or cut list names it, `broll/clips.js` no longer lists it, and nobody has
put a kind, a licence, a vetting note or a people review on record for it in the media ledger (what the ledger
writes by itself does not count). Footage somebody placed by hand has no such `meta.json` and is never listed. A
folder that fails only the `broll/clips.js` test is named in a note: run `python extract_clips.py` first.

Older takes and older drafts are the two items that cannot be rebuilt. The rule for listing them is the one
`takes.py prune --after-lock` uses: nothing is listed before `STORYBOARD.md` carries its sign-off, and then the
newest take stays. The file `film.json` names as `output` never goes, and neither does the `output` of a language
variant or the current film of a cut-down. A take the keep list holds one file of keeps that file, and its ledger
record is not marked. The sign-off is the storyboard's: a draft still out for review after the lock is listed
unless `clean_keep.txt` names it, which is one more reason these two need `--include`. `python tools/takes.py prune
--after-lock` reads the keep list too: there a take that a line names, by its folder or by one file in it, stays
whole, and each take that goes is marked in the take ledger and logged in `out/clean_log.jsonl` as here.

## 3. What is never listed

The recording and every other source; `vo/` and the narration track; the silent render `out/seg_<name>.mp4` with
its receipt and its list of capture hashes (`out/seg_<name>.render.json`, `out/seg_<name>.frames.json`: small, and
written again by the next render); the mastered sound and the stems; the current film, the current film of each
language variant and of each cut-down
(`film.json` `output` and `variants`; `out/cuts/<name>/cut.json` `output`) with their exports; captions (`.srt`,
`.vtt`, `.ass`); claims; the media ledger; licence files; `golden/`; `out/review/`, `out/pairs/`,
`out/qa/people/`, `out/cuts/`; the QA report, the take ledger, the delivery and release records; the reports of
the name scrub and the name scan (`out/name_scrub.json`, `out/name_scrub_verify.json`, `out/qa/name_scan.json`);
frames of a clip the film uses. A folder that holds one of these is left alone as a whole, and the list says which
file stopped it.

`vo/.cache` holds one narration take per wording that was voiced (`takes-and-revoice.md`). It belongs to `vo/` and
is never listed. It can be deleted by hand: the takes in place stay, and only a wording that comes back is sent to
the voice again.

Clips that the film still uses are not listed either, although `extract_clips.py` can rebuild them from the
recording. For a film that is delivered and done, deleting them is a decision for a person: check that the recording
and `clips.json` are still there, then remove `broll/<name>/` by hand. A frame folder with no recording behind it
cannot be made again.

## 4. Safety rules

| rule | what it means |
|---|---|
| dry run | nothing is deleted without `--delete` |
| age | nothing written in the last ten minutes is listed. `--older-than 30m`, `2h`, `7d` raises that floor |
| at work | render leftovers are listed only when nothing under `out/` has changed for ten minutes; until then a build may be running |
| in use | a file another program holds open is left alone. Windows answers that question; elsewhere the two rules above are the test |
| links | a link or a junction is never followed and never removed; a folder that holds one is left alone |
| keep list | `clean_keep.txt` in the project (one path or pattern a line, `#` for a comment) and `--keep PATTERN` protect what a reviewer still wants, for example `out/spans/intro*` or `.history/takes/003`. A line is relative to the project; `./` in front, backslashes, capitals and a full path inside the project all work, and `.` keeps everything |
| outside the project | `--global` only lists. Deleting there needs `--confirm-outside N`, where N is the number of outside items the list shows |
| the log | each deletion is appended to `out/clean_log.jsonl`; a take that goes is marked `"removed"` in its own record of `out/takes.jsonl` |

`--global` looks in the system temp folder for three kinds of folder: the throwaway browser profiles the renderer
makes for one run (`puppeteer_dev_chrome_profile-*`; any other program that drives a browser the same way leaves the
same kind of folder), and the work folders of the export and speech tools (`fde_export_*`, `fde-oci-speech-*`). A
killed render or export leaves them behind. On the build laptop the first run found 19 such profiles, 190.4 MB. A
profile whose browser is still running is not listed: on Windows the system says which files are open; on other
systems a browser keeps its lock entries in the profile as links, so a profile that still has them is named in a
note and left alone, whether that browser runs or was killed. Folders with other names are never looked at.
Because these folders are outside the project, show the list to the person and ask before passing
`--confirm-outside`.

Exit codes: 0 done, 1 when something could not be deleted (it is named), 2 for a `--project` that is not a folder,
a folder with no `film.json`, or a bad option. A read-only file is reported and stays.

## 5. The disk estimate

```bash
python tools/clean.py --estimate [--json]
```

| part | how it is counted |
|---|---|
| picture | frames x bytes per frame x 3: the silent render, the film, and a third copy (the film before its credit, then the copy of the take) |
| bytes per frame | measured on the last take in `out/takes.jsonl`; with no take yet, 64 kB (a film of still screens needs about a tenth) |
| sound | 288,000 bytes a second for each WAV: four always, one more each for a music bed, synthesized effects and an envelope carve; 192,000 for the bed's gain curve |
| canary | 64 MB at most |
| exports | each preset in `film.json "exports"` writes a dated file and a stable copy |
| clips | frames of clips in `clips.json` that are not extracted yet |
| less | the files of the last build that this one writes over |

The length is the narration plus the 3.6 s closing hold; before any narration exists, `max_length_s`. The need plus
a margin (a fifth, at least 512 MB) is compared with the free space of the project's volume, and of the temp folder's
when that is another volume. Too little is exit 1. With no measured take the answer is a warning unless even a film
of still screens would not fit. A short disk is answered with what makes room: what `clean.py --delete` frees now,
the takes that wait for the sign-off, and the exports that can wait until the film is approved.

`estimate(project)` returns the same as a dict (`level`: `ok`, `warn` or `fail`; `summary`; `hint`) for
`tools/doctor.py` and the build's preflight. The two treat a short disk differently: `python build_film.py` prints
a warning with what makes room and carries on, and the full `python tools/doctor.py` fails its row `disk budget`.

## 6. Worked example: the Acme sample

```
$ python tools/clean.py
clean  ~/films/acme-monday   dry run: nothing is deleted
  canary frames: frames the determinism canary rendered to compare two runs; every build renders them again. Back: python build_film.py, or python gates/canary.py.
        1.5 MB      4 h  out/canary/ (18 files)
  QA scratch: frames and crops a QA gate wrote for its own reading; the gate writes them again at every run. Back: python qa_film.py.
        2.9 kB      4 h  out/qa/capbg/ (3 files)
      490.2 kB      4 h  out/qa/legible/ (7 files)
      230.5 kB      4 h  out/qa/spec/ (3 files)
  recognition caches: text-recognition results kept to save time; a scan gives the same result without them. Back: the next scan reads the frames again, once.
      108.2 kB      4 h  out/leak_ocr_cache.json
        1.9 kB      4 h  out/qa/name_scan_cache.json
6 items, 2.3 MB in the project. Nothing was deleted: run again with --delete

$ python tools/clean.py --delete
clean  ~/films/acme-monday   deleting what is listed
  (the same six items)
deleted 6 items, 2.3 MB freed. Log: out/clean_log.jsonl
```

The sample is not signed off and has one take, so no take is listed. With 400 MB free, the estimate for a rebuild:

```
$ python tools/clean.py --estimate
disk budget  ~/films/acme-monday   54.4 s at 30 fps = 1631 frames, 2.4 kB a frame, measured on take 1 (out/seg_film.mp4, 1631 frames)
  length from the narration plus its closing hold
  picture     11.3 MB  the silent render, the film, and a third copy: first the film before its credit, then the take kept under .history/
  sound       74.6 MB  5 WAV files (24-bit, 48 kHz, stereo)
  canary      64.0 MB  the frames of the determinism check, at most
  exports           -  film.json "exports": none
  clips             -  frames extract_clips.py has still to write
  less        83.2 MB  files of the last build that this one writes over
  the project: needs about 66.8 MB plus a margin of 512.0 MB; 400.0 MB free at ~/films/acme-monday/out -> SHORT by 178.8 MB
  to make room: python tools/clean.py --delete frees 2.3 MB now (python tools/clean.py lists it first)
```

The picture and sound lines are 85.9 MB against 85.0 MB really on disk after that build (render 3.8, film 3.3, take
copy 3.3, sound 74.6).

## 7. Limits

- The list is made of names the tool knows. A new tool that writes scratch somewhere else is not covered until its
  folder is added to the table in `clean.py`.
- A deleted recognition cache costs one slow scan: every frame is read again, which takes from under a second to
  many seconds a frame, depending on the text engine. The cache of the sample is 108.2 kB; keep it with
  `--keep "out/*cache*"` when the time matters more than the space.
- The estimate does not know what else will write to the disk during a long render; that is what the margin is for.
- On systems other than Windows the tool cannot ask whether a file is open; the two age rules stand in for that.
  There a killed browser's profile keeps its lock entries and is left for a person to remove (section 4). That path
  has not been run on such a system yet.
- On Windows the open-file question is asked by opening each file for a moment with no sharing. A program that tries
  to open the same file in that moment is refused once; nothing a running build still writes is asked, because of
  the two age rules.
- Measured on the build laptop: the sample is scanned and estimated in under 0.1 s each; a folder of 6,001 files is
  scanned in 1.4 s and deleted in 3.8 s. `--global` asks about every file of every leftover folder: 19 profiles took
  half a minute the first time on a busy disk and under 2 s the second time.

Selftest: `python tools/clean.py --selftest` (a few seconds, in a temporary folder: every item with a file that must
be listed, 77 files that must stay, the age, at-work, in-use, link and keep rules, the forms a keep line may take,
the sign-off, a language variant, a deletion with its log and the take ledger, a deletion that fails, the temp folder
with and without the confirmation, a 5.2.6 project that is left untouched, and the estimate measured, unmeasured,
short and on values it cannot read).
