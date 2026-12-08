# Lessons by step, and the decisions kept manual (v5.1)

Every step of the flow was built on one lesson from a real build. The lesson is printed where the step runs, so the
reason travels with the command; and every delivery lists what no gate decided — a person did — with the file that
records it. Code: `tools/lessons.py`, `build_film.py` (`lesson()` under its stage headers), `tools/export.py share_pack`
(`DELIVERY.md → Decisions kept manual`), and since v5.3 `tools/deliver.py` (the approval, in the delivery
folder's `DELIVERY.md`).

## Lessons

```
python tools/lessons.py qa            # one step
python tools/lessons.py --all         # every step
python tools/lessons.py --md          # the same steps as one Markdown table
```

Each entry is one sentence of cause, one of consequence, and what the step leaves to a person on purpose.
`SKILL.md` points to the tool (the lessons row of its v5.1 table) and does not carry the table, so there is one
copy: what `lessons.py` prints. A lesson changes only when a build teaches us otherwise. There are 19 steps;
v5.3 added the last two, `release` and
`deliver`, after `export`: a film can pass every gate and still be wrong to publish, and a second copy of a
deliverable is the one somebody sends by mistake. What they leave to a person: the voice terms, the people on the
sheets, the approval, and what happens to the other copies.

## Decisions kept manual (`DELIVERY.md`)

| decision | what was chosen | where it is recorded |
|---|---|---|
| final length | seconds and frames | the narration clock + the closing tail |
| cut points | cuts, seam rows, the current | `seams.json` · `out/timeline.json` |
| speeds | every re-timed clip's rate (and reverse) | `cutlist.txt` · `shots.js play{}` |
| holds | the held segments and their fractions | `FILM.holds` · `STORYBOARD.md hold:` |
| take | which take shipped, its wall time, scene hash and gates | `out/takes.jsonl` · `.history/takes/` |
| reviewer notes | accepted / rejected / pending | `out/review/review_notes.json` (table above it) |
| frame approvals | START and END approvals | `out/review/approvals.json` · `out/pairs/pairs.jpg` |
| listening (v5.3, in a project with `audio/sound_sheet.py`) | who confirmed listening to this build, or that nobody has: the sound was measured, not auditioned | `out/review/sound_listened.json` · `out/sound_sheet.txt` |
| sign-off | who signed, or *not signed* | `STORYBOARD.md ## Locked` |

The table is built from the project files at export time — nothing is typed in by hand — so it says what the
project actually recorded, including the gaps ("none recorded", "not signed").

v5.3 adds decisions that no gate takes. Each has its own record:

| decision | who decides | where it is recorded |
|---|---|---|
| what the film labels on screen | the brief's author; no label has a default | `BRIEF.md` → film.json `labels` |
| the narration was read aloud | the person who read it | `vo/script_approval.json` (`python narration_lint.py approve --by "<name>"`) |
| a voice may be published | the person who read the speech service's terms | `media.jsonl` (`ledger.py voice --confirmed-by NAME --terms-url URL`) |
| what a third-party clip shows, and who is in it | the person who looked at every sheet | `media.jsonl` (`ledger.py footage`, `ledger.py people`) |
| a camera push on a locked film | the owner, with a reason | `shots.js` `allow_push`; listed in the delivery folder's `DELIVERY.md` |
| the film may leave | its owner, in the owner's own words | the delivery folder's `DELIVERY.md` (`tools/deliver.py --approved-by "..."`) · `out/delivery.json` |

A share pack's `DELIVERY.md` reports some of these in its section *What is real, rebuilt and synthetic*: which
beats are recorded on the product and which are built for the film, the third-party footage with what it shows
and stands for, the voices and their audiences, the data label, the status of the figures and the invented
names. It also carries the table *Standing preferences* when `tools/prefs.py` applied any, and the section
*Sound* in a project with `audio/sound_sheet.py` → `media-ledger-and-export.md`, `public-release-check.md`.

Selftests: `python tools/lessons.py --selftest`; the decisions table is asserted inside `python tools/export.py
--selftest`.
