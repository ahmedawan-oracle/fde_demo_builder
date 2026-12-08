# Public release check - what stands between a finished film and its release (v5.3)

A film can pass every QA gate and still be wrong to publish: a narration voice with no licence to publish, a person
facing the camera in a stock shot, a post that quotes the fastest run as the result, a sign-off that covers last
week's wording. `tools/release_check.py` reads what the project has on record and the finished film itself, and
writes `out/RELEASE_CHECK.md` in three parts. It never says "safe". `tools/deliver.py` keeps the film a draft until
its owner approves it, then moves one copy to the delivery folder.

Code: `tools/release_check.py`, `tools/deliver.py`, `tools/ledger.py`, `gates/ledger_gate.py`, `tools/export.py`.
Third-party footage and the people in it have their own reference: `third-party-footage.md`. The claims and the
label decisions the check reads are in `claims-and-wording.md`, the name matcher in `generic-cut.md`, the release
of a shorter cut in `cut-downs.md`, and the record that a person listened in `voice-check.md`.

## 1. Who may see the film: `destination`

`film.json "destination"` is `internal`, `customer` or `public`. A project without the key is `internal`, which is
how every film behaved before v5.3.

| | internal | customer | public |
|---|---|---|---|
| narration voices | may be shown by default; publishing terms not confirmed | may be shown by default; publishing terms not confirmed | need a recorded confirmation, or a licensed engine |
| third-party footage | kind, licence, vetting | the same | the same |
| people in footage | open reviews are listed | open reviews are listed | no clip unreviewed, none identifiable without a recorded permission |
| release check before delivery | optional | optional | required by `deliver.py` |

Ask "what if this went public?" at any time with `python tools/release_check.py --destination public`.

## 2. Voices

A voice record in `media.jsonl` holds the provider, the voice id and the model, read from the normalised `VOICES`
entry of `vo_script.py`. It never holds the raw entry, a profile name or a config path. Its licence block has three
more fields:

| field | meaning |
|---|---|
| `audiences` | the destinations the voice may be shown to. A new record starts with `internal` and `customer`: allowed by default, with nobody having cleared it |
| `terms_url` | where the speech service's terms are |
| `confirmed_by` | the person who read them |

`public` is added by one command, and only that command:

```bash
python tools/ledger.py voice --provider edge --confirmed-by "A. Owner" --terms-url https://speech.example.com/terms
```

`public` counts only beside `confirmed_by` and `terms_url`; a list edited by hand is not a confirmation. The
confirmation follows new takes of the same provider, voice and model. A line voiced again with another voice starts
unconfirmed. An assembled track may be shown to the audiences that all of its voices may be shown to. A voice is
called "cleared" only where a person confirmed the terms and the record names that person and the terms: the QA
row, both lines of the release report (the passing one and the one under "Fix first"), the hand-off table of
`export.py` and the ledger index say "may be shown to ... by default" or "allowed by default" for every other
voice.

The build registers the assembled track when the ledger does not hold it yet; the provider and the voices are read
from `vo_script.py` there too, so the record never says less than `adopt` would write.

A narrator the team recorded is declared once, `python tools/ledger.py add vo/film_hook.mp3 --kind voice --source
recording`, and reads "own recording" in every message. It starts with the same two audiences. For a public film
`ledger.py voice --confirmed-by NAME --terms-url "<where the narrator's consent is filed>"` records the confirmation.

Why the default is not `public`: a free consumer read-aloud client (provider id `edge`) gives no licence to publish
what it speaks, and a paid speech service has terms that a person has to read. The plugin cannot read them for you
and this is not legal advice. For a public film there are two honest ways: record the confirmation, or voice the
film with an engine whose licence allows publishing and build again.

Gate `voice licence` (in `gates/ledger_gate.py`) fails when a narration file on record may not be shown to the
destination. A public film with no ledger fails too. A ledger written by 5.2.6 reads as `internal` and `customer`,
so nothing fails until the film is made public. Its passing detail says which case holds: `2 narration files
allowed by default for customer showings, publishing terms not confirmed (edge en-US-AcmeNeural)` for a voice no
person has confirmed, and `2 narration files cleared for public (edge en-US-AcmeNeural), confirmed by A. Owner`
once the command above is on record.

A ledger written by 5.2.6 can hold a speech provider's profile name and config path in a voice record. `ledger.py
adopt` removes them from the file, history included, and `export.py share_pack --with-source` packs a scrubbed copy.

## 3. The report: three parts

```bash
python tools/release_check.py [--destination public] [--post post.txt] [--no-scan] [--scan-fps 1] [--json]
```

| part | what goes there |
|---|---|
| No blocker | what was checked and found in order, with what it was checked against |
| Fix first | what would be wrong to release as it is, each with the way to put it right |
| Only the owner can confirm | what a tool cannot know: a permission, a judgement, an approval given elsewhere |

Exit code 1 while "Fix first" is not empty, 0 otherwise, 2 for a missing project or film, and 2 for a span or a
review patch (`span-render-and-review-sheets.md`): a release check reads the film of one full render. A `--project`
that is not a folder is refused with exit 2 (`release_check.py: <path> is not a folder (--project DIR)`) and nothing
is written: a mistyped path is never looked up in the folders above it. A folder inside the film, such as its
`out/`, stands for the film. The report and `out/release_check.json` both name the film's sha256: they are about
that one file. Build again and the check has to run again. A cut-down (`--film <a file tools/cutdown.py built>`)
gets its own record in `out/cuts/<name>/`, is judged by its own checks, run again at that moment, and is read by
the sentences it keeps (`cut-downs.md`).

| check | fix first | only the owner can confirm |
|---|---|---|
| voice licence | a voice that may not be shown to the destination; provider configuration left in the ledger | |
| footage | a third-party clip without kind, licence or vetting; on a public film, a record with no origin | a credit the source asks for that is in neither the film's text nor the post; a source that asks for no implied endorsement; on other films, a record with no origin |
| people in footage | on a public film: a clip unreviewed, changed after its review, or with identifiable people and no permission | on a public film: identifiable people with a recorded permission |
| text on screen | a never-on-screen term, a glossary `never` form or a retired word read on a frame | the scan did not run (no engine, or `--no-scan`), or ran out of its time budget; a term in a script the engine may not read |
| the post | a number that claims.json does not list; the fastest of several runs quoted bare | no post text given for a public film; a post given for a film that is not public; for a cut-down, a figure that no kept sentence says |
| sweeping words (public) | with `qa.json` `"absolutes": {"sweeping": "fail"}`: every, all, never, always, nobody or nothing outside a sourced wording | the same words without that switch: the owner knows whether each is a claim about the world or a statement of scope the film shows |
| sound | | the project has `audio/sound_sheet.py` and no listening record matches this file: the sound was measured, not heard. A film is never held for it |
| sign-offs | | no sign-off; a sign-off older than the film or the script; a read-aloud sign-off of an earlier script, or one recorded by a delegated run; for a cut-down, a lock that names the long film; undecided reviewer notes |
| rebuilt interface (public) | the tag film.json asks for is not in the scene sources | a rebuilt product screen shown with no label by decision; no decision at all |
| invented names | a name that matched a real organisation in a film with no "fictional" tag on screen; on a public film, a name with no register check | a matched name under an on-screen "fictional" tag; on other films, a name with no register check; a name the brief lists under `## Invented names` that the ledger has no entry for, or whose entry is retired (any destination; the list alone never adds a point to fix first); a public film that says its company is fictional, has no name on file and lists none in the brief |
| QA | failing gates; on a public film, a picture-profile run | no report, a report for another file, a report older than the film; on other films, a picture-profile run |

Every passing check prints what it was checked against under "No blocker": the voices and who confirmed them, each
third-party clip with what it shows beside what the film uses it as, the people reviews with their clean window,
the number of frames read.

## 4. The text scan

One frame a second of the finished film is read with the leak gate's text engine (no second engine) and every
recognised line is matched against three lists: the never-on-screen list (`qa.json "never_on_screen"`, `BRIEF.md`
`## Never on screen`, the leak gate's deny terms), the glossary's `never` forms and its `retired` words.

| rule | value |
|---|---|
| sampling | 1 frame a second (`--scan-fps`). A frame keeps the text of the frame before it only when the two are the same picture down to a 480 x 270 grey copy, with no cell 8 levels apart, so a small name that appears on a held screen is read |
| the matcher | the one of the QA row `name scan` (`generic-cut.md`), so the two read a name alike |
| a never-on-screen term | counts as a whole word, inside a longer word (five characters or more) and one character away (six or more). `qa.json` `name_scan.allow` clears a look-alike word |
| a glossary `never` form, a retired word | counts as a whole word, a `never` form also letter-spaced (`A D C`), and from eight characters with one wrong character in eight, anywhere in the line: retired `seamless` is reported for `seamlessly` |
| letters | either case; the look-alike characters a text engine mixes up (l/1/I, O/0, S/5); words run together or split |
| short terms | three characters or fewer match exactly, case included |
| digits | a term that ends in a letter may be followed by a number (`GH123` shows the code `GH`) |
| diacritics | folded on both sides: `Häfen` is found as `Hafen`, and the other way round |
| other scripts | a term in a script other than Latin is searched as written, anywhere in a line. The engine may not read that script, so such terms are also listed under "only the owner can confirm" |
| the credit line | the line the build stamps on the end screen is not counted |
| the report | a never-on-screen term is printed as its first character and its length (`G… (13)`), so the report does not become the leak |
| time budget | 15 minutes of work (`--scan-budget`); a scan that runs out says how far it got and goes to the owner |

When a name is read on a frame, the remedy the report names is the scrub of `generic-cut.md`: `python
tools/name_scrub.py --apply`, extract again, `--verify`.

Measured on the build laptop with the operating system's engine: 0.50 s for each 1920x1080 frame read (25 lines of
text). A 24 s film that holds each screen for two seconds took 6.0 s: 12 frames read, 12 kept. A film of 1:50
takes between half a minute and a minute. The other engine the leak gate can load needs 25 to 40 s for a dense
browser frame of 66 lines (the leak gate's own measurement, about 0.4 s a line), which is what the time budget is
for.

Limits, printed in every report: a word shown for less than a second between two samples can be missed, and
recognition is not perfect. A clean scan lowers the risk. It does not replace watching the film.

## 5. The post

`--post FILE` is the text that will carry the film. Every number in it has to be in `claims.json`: a `values` entry
(its value, its `range`, its `runs`), a claim phrase, a `numbers` or `words` entry, or `not_claims`.

- Read as numbers: digits (`1,512`, `2.5`, `70%`, `$2M`, `40 thousand`), clock times (`2:51` is also 171 seconds),
  number words (`three`, `twenty-three`, `one hundred and five`, `two point five`) and the words that carry a
  figure without one (`twice`, `thrice`, `tenfold`, `a hundred`, `a million`).
- Left out: years (a number from 1900 to 2099 written with no separator), days of the month, list numbers,
  ordinals, times with am or pm, versions, links, hashtags,
  handles, the names of picture and network formats (`2D`, `3D`, `5G`, `1080p`, `30 fps`, and `4K` where it names a
  picture format), and `one` or `zero` unless a quantity follows (`one second`).
- Rounded: `70` is accepted for a claim of 69.6 and the report says so. A whole number is never rounded further, so
  `1,500` is not accepted for 1,512.
- The fastest of several: when the post quotes a measured time that is the low end of its `range` and the entry has
  more than one run, the same sentence must say so ("the fastest of five runs") or give the range.

A number that is not a claim (a room number, a phone number, the number of a standard) goes under `not_claims` in
`claims.json`.

Limit: a number is compared by its value, not by what it counts. "3 times faster" is covered by a claim of three
regions. The check finds a figure the film does not carry; it does not prove that the sentence around a figure is
true. Read the post against the film.

## 6. Sign-offs

- `STORYBOARD.md` `## Locked`: `signed off by` and `signed off date`, written by `review_pack.py --lock`. The check
  compares the date with the file dates of the film and of `vo_script.py`. The lock holds a date and no time, so the
  same day counts as covered; file dates can be wrong after a copy, and the report says both.
- A lock that also carries `- film: <file> · sha256 <hex>` or `- script: vo_script.py · sha256 <hex>` is compared by
  sha256 instead of by date: it stands for exactly those files, however old it is, and for no others.
  `review_pack.py --lock` writes both bullets when the files exist. A file the lock does not name is still compared
  by date: a lock signed before the first build names the script only. For a cut-down, a lock that names the long
  film goes to the owner.
- `vo/script_approval.json`: the read-aloud sign-off of the narration, compared with the script as it is now. A
  sign-off recorded by a delegated run goes to the owner, because nobody read the script aloud
  (`narration-writing.md`).
- `out/review/review_notes.json`: notes still undecided are listed.
- `out/delivery.json`: an approval recorded by `deliver.py` names the film's sha256, the only sign-off bound to the
  exact file.

A stale sign-off is never "fix first": only the person who signed can say whether it covers this version.

## 7. Draft until approved, then one copy: `tools/deliver.py`

Configured by `film.json`: `"delivery": {"dir": "../deliveries", "title": "Acme Monday Film"}` and `"status"`
(`draft` or `approved`, absent = draft; read trimmed and in lower case, so `"Approved"` is approved). A project with
no `delivery` block is not touched: its output name stays.

```bash
python tools/deliver.py draft --write                       # film.json "output": "out/Acme_Monday_Film_DRAFT_v3.mp4"
python tools/deliver.py --approved-by "Approved, move it"   # the owner's own words, quoted as given
python tools/deliver.py status
```

- The draft is `out/<Title>_DRAFT_v<N>.mp4`. N is the storyboard's `version`; `draft --next` takes the next number.
  `python build_film.py` sets that name itself, before it reads `film.json` `"output"`, when the film has a
  `delivery` block and is not approved; a film with no `delivery` block keeps the output it names. A draft is sent
  for review from `out/`. It is never copied into the delivery folder.
- Delivery refuses while a gate fails: the QA report must be for this film, not older than it, a full-profile run,
  with no failing gate. A public film also needs a release check of the same file with nothing to fix first.
- Delivery refuses a span or a review patch (`span-render-and-review-sheets.md`): review material is never
  delivered.
- Delivery refuses a film whose picture carries the Draft mark. While `film.json` says `"labels": {"draft": true}`
  and `"status"` is not `"approved"`, the scene draws the mark, and every build records whether the picture has it:
  in its take (`draft_mark` in `out/takes.jsonl`) and, the moment a render ends, in the receipt beside the picture
  (`out/seg_<name>.render.json`). While `film.json` still asks for the mark the film is not delivered, whatever is
  on record. After that, a film whose newest take says the mark was drawn is not delivered, and neither is a
  cut-down made from it, whatever `film.json` says by then; a `--dry` run is refused in the same words. The order
  is: review the draft with the mark, get the approval, set `"status": "approved"` in
  `film.json`, render and check the film once more (`python build_film.py`, not `--skip-render`: the mark is then
  not drawn), deliver. The tool reads the record of the latest render, not the frames: a film whose status was
  changed by hand is still refused until it is rendered again, and a `--skip-render` build does not count as a
  render. A film rendered before that record existed is judged by `film.json` (`capability-labels.md`).
- The film and its captions are moved, never copied. On the same volume that is a rename. On another volume the
  bytes go to a `.part` file, the sha256 is compared, and only then is the source removed. A caption file that
  will not move stays beside the draft and is named in the notes; the film is delivered all the same.
- `DELIVERY.md` in the delivery folder gets one section for each approved film: the file, its sha256, the words of
  approval, the date, the QA and release-check state, and the table "What is real, rebuilt and synthetic". It also
  carries a row for each poster frame and for a cut-down, a row `allowed camera pushes` with each reason on a locked
  film (`product-camera.md`), the standing preferences that were applied (`standing-preferences.md`) and, in a
  project with `audio/sound_sheet.py`, the section "Sound" (`voice-check.md`). Poster frames written by
  `tools/poster.py` move with the film.
- Every other file with the same bytes is listed (the project's `out/` and `.history/`, the delivery folder, any
  `--also` folder), with the older drafts and the exports left in `out/`. The tool lists them. It deletes nothing.
  A copy in an `--also` folder is named `<name of that folder>/<path inside it>` in `DELIVERY.md` and in the record,
  which lists it under `copies_in_also_folders`; its whole path holds the user's name and is printed on the console
  only.
- A file of the same title in the folder refuses the delivery. `--supersede` first moves the older file and its
  captions into `Older versions (superseded <date>)`. When the new film then will not move (a player has it open),
  the older file goes back under its title and nothing has changed.
- The title is the clean one: the word DRAFT in it is refused ("Acme Overdraft Alerts" is a title, "Acme Film
  draft 2" is not). `--project` names the film's folder, or a folder inside it such as its `out/`. A path that is
  not a folder is refused, and so is a folder with no `film.json` in it or in the folders above it: a mistyped
  path never falls back to another film.
- A run that is stopped (the keyboard, a crash, the power) is finished by the same command, run again. Before the
  film moves, the delivery is written to `out/delivery.json` as `pending`; it leaves that place once the record,
  the status and the notes are written, and `python tools/deliver.py status` names it until then. When the film
  is gone from `out/` and the delivery folder holds a file under its title that no record names, that file is
  never adopted: the delivery is refused, with how to move the file back so that the checks run on it. An
  `out/delivery.json` that is not a record (not JSON, or its `deliveries` is not a list) refuses a delivery before
  anything moves.
- After a delivery `film.json` says `"status": "approved"` and `"output"` still names the draft, which has left
  `out/`. The status changes only when the delivered file is the film itself: delivering a cut-down, an export or a
  language variant leaves it as it is. Make exports and share packs from the draft before delivering it. The next
  round starts with `python tools/deliver.py draft --next --write`.

`export.py share_pack` writes the same table into its own `DELIVERY.md`, and its closing sentence now follows
`film.json "labels"`. A project without `labels` keeps the 5.2.6 sentence word for word. An export is never refused
for the Draft mark: when the build's record says the pictures carry it, every preset prints `warn: this export
carries the Draft mark; export again after the approved render` and its record carries `"draft_mark": true`. A share
pack made after the status was set to approved and before the approved render also says in its `DELIVERY.md`: "The
pictures of this export carry the Draft mark: it was rendered before the film was approved."

## 8. Worked example: the Acme Monday film goes public

The sample film is built as `internal`. Its narration uses the free read-aloud client, and the post reads: "Four
regions were over target. The report now takes 18 seconds." `claims.json` says three regions; for this example it
also holds a measured time, `report_s`: 18 s, the fastest of five runs (18 to 31 s). The film's one invented name,
Acme, is on file in the ledger and has no register check yet.

```bash
python tools/release_check.py --destination public --post post.txt        # exit 1
```

```
Fix first: 4. Only the owner can confirm: 4. No blocker: 4.

## Fix first
1. Voice licence. The narration uses edge en-US-GuyNeural + edge en-US-AvaNeural + ... (1 file: vo_film.mp3); ...
   On record, these voices may be shown to internal and customer audiences by default; publishing terms not
   confirmed. This film is public. ...
2. Post. The post says "Four" (in: "Four regions were over target"). claims.json lists no such figure.
3. Post. The post quotes "18" (in: "The report now takes 18 seconds"). claims.json records 5 runs of report_s,
   from 18 to 31 s, and 18 is the fastest.
4. Invented names. No register check is on file for the invented name "Acme".

## Only the owner can confirm
1. Sound. The sound has not been confirmed by listening. ...
2. Sign-off. No sign-off is on record (STORYBOARD.md has no "signed off by" line).
3. Script sign-off. The narration script was signed off by a delegated run (sample author): nobody read it aloud.
4. Rebuilt interface. 2 beats are rebuilt for the film and shown with no label, by the decision in film.json
   (labels.rebuilt_interface: false): 01 The question; 02 The old way.
```

The owner reads the speech terms and records the confirmation, the post is corrected to "Three regions were over
target. The fastest of five runs took 18 seconds.", the name is looked up and recorded, and the plan is signed:

```bash
python tools/ledger.py voice --provider edge --confirmed-by "A. Owner" --terms-url https://speech.example.com/terms
python tools/ledger.py name "Acme" --register "national company register and a web search" --result clear --checked-by "A. Owner"
python tools/review_pack.py --lock --by "A. Owner"
python tools/release_check.py --destination public --post post.txt        # exit 0: fix first 0, owner 3, no blocker 8
```

Three points are left, and each is the owner's: nobody has confirmed the sound by listening, the read-aloud
sign-off of the script was recorded by a delegated run, and the two rebuilt beats are shown with no label. The
report keeps saying so. With `"destination": "public"` in `film.json`, a passing full-profile QA run and this release check on
the same file:

```bash
python tools/deliver.py --approved-by "Approved for the public post"
```

## 9. What the check does not cover

Printed at the end of every report: a disclosure line your organisation requires in a post, where the idea for the
film came from, patents and trade marks, and every claim in the post that is not a number. The check reads records
and pixels. It does not look at the pictures of people (a person does, with `tools/people_check.py`), and it does
not hear the film.

Selftest: `python tools/release_check.py --selftest` (numbers and terms, a film that must be stopped, the same film
made honest, a cut-down, a term in another script, a 5.2.6 project, one real scan when an engine is installed),
`python tools/deliver.py --selftest` (names, every refusal, one delivery, a superseded one, a delivery that fails
half-way, a run that is stopped and finished by the next one, the copies report),
`python tools/ledger.py --selftest`, `python gates/ledger_gate.py --selftest` and
`python tools/export.py --selftest-honesty`. Each takes between a second and twenty seconds, depending on the load.
