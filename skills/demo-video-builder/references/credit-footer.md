# The FDE Demo Builder credit

Creator attribution is enabled by default. An explicit request to omit it takes precedence: v3+ films set
`creator_credit: false` in `film.json`, and the builder, exports and QA verify the omitted state. For a custom v1/v2
pipeline, omit the stamping step when requested. Keep source license notices. The rules below describe the enabled
mode only.

Every video produced with this plugin ends with one small line, centred in the footer of the end screen:

> **Crafted with FDE Demo Builder · by Ahmed Awan**

## Rules

- **Mandatory on every deliverable**: v1 recordings, v2 story rebuilds, v3 films, cut-downs, and re-exports.
- **Not reworded, restyled, moved, shortened, or covered.** Wording, size, position and timing are fixed in
  `scripts/credit.py` so every demo built with the plugin carries the same signature.
- It appears over the **last 4 seconds**, fading in over 0.6 s, and stays to the final frame. Colour adapts
  automatically: light text on dark end screens, dark text on light ones.
- Leave the bottom ~120 px of your closing card free of other text so the credit reads cleanly.

## How it's enforced

| Where | What happens |
|---|---|
| `build.py` (v1) | stamps the credit as the last step and refuses to finish if it isn't legible |
| `assemble.example.sh` (v2) | `credit.py stamp` + `credit.py check` after the final concat; exits non-zero on failure |
| `build_film.py` (v3+) | step 6 of 7 (`[6/7] credit (mandatory)`) stamps and verifies; there is no flag to skip it |
| `tools/cutdown.py` (v5.3) | a cut-down is stamped after its master is laid and follows film.json `creator_credit` |
| `qa_film.py` | gate `CREDIT` fails the film if the line isn't on the end screen. It runs last in every profile (full, picture, words); a scoped run (`--only`) runs it only when it is named |
| `demo-qa-reviewer` agent | a missing or altered credit is a **BLOCKER** (DO-NOT-SHIP) |

`credit.py check` compares the end frame's pixels in the credit box with the credit's own glyphs
(correlation ≥ 0.55, either polarity), so it can't be satisfied by a different line.

```bash
python credit.py stamp out/precredit.mp4 out/demo.mp4
python credit.py check out/demo.mp4
python credit.py preview credit.png      # see the line on its own
```

Custom pipelines that don't use these scripts must still call `credit.py stamp` on the final file.

## What v5.3 changes around the credit

- **The stamp keeps the delivery colour policy.** `credit.py stamp` takes its filter chain and its encoder
  arguments from `colour.py` (in `tools/` of a film project, beside the script in a v1 or v2 project): the film
  is brought onto BT.709, the line is converted to it and placed so that it lands on its exact pixel, and the
  result is tagged (`delivery-colour.md`). A project scaffolded before 5.3 that has no `colour.py` is stamped
  with the 5.2.6 arguments.
- **The line reaches the last frame.** Through 5.2.6 the credit picture had the film's own length and could end
  before the film's last frame, so at about every second film length (measured at 30 frames a second) the last
  frame came out without the line. The picture now runs one second longer; the film still decides the length. A
  project with no `colour.py` keeps the 5.2.6 arguments.
- **The line is not read as a leak.** The checks that read the finished film (`name scan`, the leak gate's
  `leak.film_every` cadence, the text scan of `tools/release_check.py`) leave the credit line of the end screen
  out, so a creator whose own name is on the never-on-screen list does not fail on the plugin's signature. The
  row says when this was applied. A film with `"creator_credit": false` has no such line and nothing is left
  out.
- **Review material carries no credit.** A span and a review patch (`tools/span.py`) are marked review-only and
  are refused by export, QA, delivery and the release check. The film that ships is one full build, and that
  build is what gets the credit.
- **The Draft mark is not the credit.** When film.json `labels.draft` is true and the film is not approved, the
  scene draws a small Draft tag; it is a label decision of the brief and has nothing to do with this line
  (`claims-and-wording.md`).
