# Honesty audit: narration vs screen (v3)

Source narrations drift from what the recording actually shows. Before writing a single line, audit the
original script against the footage and log every contradiction. Typical findings:

| Narration says | Screen shows | Fix |
|---|---|---|
| a version number ("version four") | a different version in two places | speak no version |
| an accuracy figure | a training metric with no baseline | don't claim it; leave it visible, unhighlighted |
| "we import the model" | "already imported" | describe what is shown ("The notebook hands the model over and checks the feature order.") |
| result figures | the output cell is never on screen | drop them |
| "same numbers as before" | nothing to compare | replace with the product's own caveat |
| "in plain English" | the prompt names tables and functions | don't claim it |

## claims.json

Every figure or claim the narration makes gets one entry: the phrase **verbatim** from `vo_script.py`, and
the on-screen source (time + what's visible). `qa_film.py` fails if a phrase is missing from the narration
or has no source (`claims traced`). Record what you dropped under `dropped_from_the_original_narration` so the
owner sees why.

Since v5.3 the check also runs the other way: every number and every absolute word the film speaks, captions
or draws must be listed with a source (`claims listed`, `claims sourced`, `absolutes`), and a measured time says
where its clock starts, how many runs were counted, their range and which run is shown (`latency sourced`).
The four rows switch on when `claims.json` uses a v5.3 key. `python tools/wording_sheet.py` prints the same
findings before the render → `claims-and-wording.md`.

## Words to avoid unless the screen proves them

"plain English", "instantly", "100 % accurate", "guaranteed", "generally available", "available now",
competitor names, customer names. Put your list in `qa.json → banned_phrases`. A claim to be first, only, best
or fastest, a guarantee and "one hundred percent" need a sourced wording in `claims.json`; "every", "all",
"never" and "always" are listed for a person to judge → `claims-and-wording.md` ("Absolutes").

## What the film says about itself (v5.3)

The audit does not end at the narration. Four more things are decided by a person and recorded, and no tool
decides them by default.

- **Labels.** What the film labels on screen (synthetic data, a rebuilt interface, a time-lapse, a draft mark,
  small print on the close) is a decision in the brief, written to `film.json` `labels`. None has a default, and
  the row `labels policy` holds the film to what was decided → `claims-and-wording.md` ("Labels").
- **Voices.** The media ledger records each narration voice as what it is: provider, voice id, model. A
  generated voice may be shown to internal and customer audiences by default; its publishing terms are not
  confirmed. A public film needs `python tools/ledger.py voice --confirmed-by NAME --terms-url URL`: a person
  read the speech service's terms and the record names that person → `media-ledger-and-export.md`,
  `public-release-check.md`.
- **Footage.** Any video that is not the product recording is third-party until its licence, what it really
  shows, what the film uses it as and who is in it are on record. `python tools/people_check.py <clip>` makes
  the sheets, a person looks, and `python tools/ledger.py people <clip> --status ... --by NAME` records what
  that person saw → `third-party-footage.md`.
- **Release.** The film is a draft (`out/<Title>_DRAFT_v<N>.mp4` when film.json has a `delivery` block) until
  its owner approves it. `python tools/release_check.py` lists what it found in three parts (no blocker, fix
  first, only the owner can confirm) and never says a film is safe. `python tools/deliver.py --approved-by
  "<the owner's words>"` then moves one verified copy and records the approval → `public-release-check.md`.
