# Story structure - a problem, a capability, a proof and a result on every product beat (v5.3)

A film that walks through capabilities reads as a tour: the viewer sees the product work and never learns what each
part solves. v5.3 makes the plan answer that before any pixel. The brief states the outcome in the customer's terms,
how the work is done today and which product surfaces a beat may be recorded on. Every recorded product beat states
its problem, its capability, its proof and its result. `tools/storyboard.py check` holds the plan to the brief, to
the narration script and to a hard length cap, and `tools/budget.py` says whether a script fits that cap before a
voice is made. Fictional examples only ("Acme").

Files: `tools/brief.py`, `tools/storyboard.py`, `tools/budget.py`, `templates/BRIEF.example.md`,
`templates/PROOFMAP.example.md`, `templates/films/` (booth-trailer, customer-story, feature-walkthrough, pitch).
How a line is written is in `narration-writing.md`; this file is about what the film has to contain.

## 1. When the rules apply

| The project has | What runs |
|---|---|
| no v5.3 key in `BRIEF.md` and no `genre` in `film.json` | nothing new. Both tools print `not configured - skipped` and return what 5.2.6 returned |
| `max_length_s` in `film.json` and nothing else | the length cap only |
| a v5.3 key in `BRIEF.md` (`genre`, `outcome`, `## Surfaces`, ...) or `genre` in `film.json` | every rule below |

A brief that carries one v5.3 key is asked all of them, so a new film answers the whole set and an old project is
left alone. `## Never on screen` is older than v5.3 and does not switch anything on. A storyboard that happens to
carry a `problem:` or `setup:` bullet on a 5.2.6 project is read as before.

## 2. The brief's story keys

| Key | Values | What it decides | Goes to |
|---|---|---|---|
| `genre` | `walkthrough` \| `proof` \| `pitch` \| `executive` \| `social` | the shape of the film (section 3) | `film.json genre` |
| `release` | `internal` \| `customer` \| `public` | who may see the film; a public film needs voices licensed for public use, no identifiable person in real footage and a decision on every label | `film.json destination` |
| `max_length_s` | seconds | the hard cap, tail included | `film.json max_length_s` |
| `register` | `boardroom` \| `product` \| `showreel` | how much motion the audience accepts | `film.json register` |
| `outcome` | one sentence | what the customer gains, in their own terms; the last narrated beat says it | the storyboard check |
| `proof_metric` | one sentence | the measurement that proves the outcome, and the recorded take it comes from | the author lists it as a claim in `claims.json` |
| `product_camera` | `locked` \| `establish-push` | how product screens are framed; `locked` is the scaffold's answer | `film.json product_camera` |
| `labels:` | five indented answers | what the film labels on screen | `film.json labels` |
| `delivery:` | `dir`, `title` | the one folder the approved film moves to, and its clean title | `film.json delivery` |

`destination` in the brief is still the place the film plays (booth, session, ...). `release` is the new question, and
it is the value `film.json` calls `destination`.

What a key does once it is in `film.json` is in its own reference: the register in `motion-register.md`, the
camera policy in `product-camera.md`, the labels in `claims-and-wording.md` and `capability-labels.md`, the release
and the delivery in `public-release-check.md`, and the never-on-screen list in `generic-cut.md`.

Sections, one bullet per line:

| Section | A line reads | Checked by `brief.py` |
|---|---|---|
| `## Today` | `statement — source — date` | a line with no source fails (a year or a date alone is not a source); a line with no date fails. The source is a link or a publication, or the words `customer-stated` or `hypothesis`. A hypothesis warns, and fails when `release` is `public` |
| `## Already covered` | what an existing system or team already does well | an empty section warns |
| `## Surfaces` | `name — who works there — interactive` or `... — show only` | an empty list warns; a list with only show-only surfaces warns |
| `## Never on screen` | one name per line | a section with only a comment is the answer "none"; the leak gate and the name scan read it |
| `## Must show` | one named thing per line | each needs a recorded beat (section 5) |

**Outcome and proof are two fields.** "The answer comes back in under a minute" is a measurement: it goes in
`proof_metric`. "The operations lead knows which regions missed their delivery target before the Monday review
starts" is what she gains: it goes in `outcome`. `brief.py` warns when the two are the same sentence, warns when the
outcome names a response time in seconds or minutes (or says "faster" or "real time"), and fails an outcome that uses
product vocabulary or a banned claim.

**The labels have no default.** `synthetic_data`, `rebuilt_interface` and `close_small_print` take the tag text or
`false`; `time_lapse` and `draft` take `true` or `false`. Write `false` without quotes: `"false"` in quotes would be
the tag text, and `brief.py` refuses it. A brief with a label unanswered is incomplete, and
`--seed-film` writes no `labels` object until all five are there. The recommendation for `rebuilt_interface` is a
visible tag when the film is public, because a public viewer cannot ask which screens were recorded; `brief.py`
warns when a public brief answers `false`, until `## Notes` carries a `Label decision:` line with the reason (no
screen is rebuilt, or the owner decided against a tag). With `false`, the words recreated, simulated, mockup and
mock-up are kept off the screen and out of the narration (`film.json labels.forbid`), and the delivery notes still
list every rebuilt screen. A sixth line under `labels:`, `forbid: [word, word]`, replaces that list of four.

`python tools/brief.py BRIEF.md --seed-film --write` writes the answers into `film.json` and nothing else: genre,
register, product_camera, max_length_s, destination, labels, delivery, and `status: draft` when the file has no
status. A film template's `film.json` carries the example brief's answers until the brief is seeded, so seed it
before the first build; the build then names the draft file from the brief's delivery title. An answer that is missing or not valid is held, printed as `HELD`, and the command exits 1. The banned-phrase
list is one list of eleven: `brief.py BANNED_DEFAULT` and `qa.example.json banned_phrases` are the same, in the same
order, and the brief's `## Bans` adds to it.

## 3. Genres

| Genre | Shape | Usual ceiling | Template |
|---|---|---|---|
| `walkthrough` | the job, the name, then two or three features, each a chapter that answers a problem, a recap, the outcome | 180 s | `feature-walkthrough` (90 s planned, cap 120) |
| `proof` | one question answered on the recorded product, with the evidence on screen | 150 s | `booth-trailer` (36 s, cap 45), `customer-story` (120 s, cap 150), the Acme sample |
| `pitch` | hook, the gap, the name, how it works, three measured results, how it starts, the outcome and one next step, lock-up | 120 s | `pitch` (90 s planned, cap 120) |
| `executive` | the problem, the experience, a short how, the decision it supports | 150 s | none: start from `customer-story` and keep one question |
| `social` | the point in the first six seconds, one line per beat | 60 s | none: cut it down from the finished film |

The ceilings are what the brief recommends, not what a tool enforces; `max_length_s` is the number that is enforced.
The one exception is the pitch: `brief.py` warns when a pitch sets a cap above 120 s. A pitch and its technical
walkthrough are two films.

## 4. Beat fields

| Field | On | It says |
|---|---|---|
| `problem:` | every recorded product beat | what the viewer's own team cannot do before this beat, in their words |
| `capability:` | every recorded product beat | the one capability the beat shows, credited only with what the recording does |
| `proof:` | every recorded product beat | what on the recorded screen proves it: the row, the figure, the line |
| `result:` | every recorded product beat | what the screen shows to be true when the beat ends |
| `surface:` | every recorded product beat | the product surface it is recorded on: a line of `BRIEF.md ## Surfaces` |
| `continues: NN` | a product beat that only continues an earlier one | it inherits that beat's problem, result and surface (in the sample, the question in 05 and its answer in 06) |
| `picture:` | any beat | `real` (camera footage), `3d` (a 3D scene: `real-footage-and-3d.md`), `product` or `card`; untagged, a recorded beat is `product` and any other beat is `card`. A beat tagged `real` or `3d` is not given the advisories written for cards (1.5 to 9 s, quoted on-screen words) or for product screens (4 to 20 s, a `camera:` line) |
| `setup: <id>` / `payoff: <id>` | an early beat / a later beat | the opener sets up something the film answers; several ids are separated by commas |
| `vo: @script` | any narrated beat | the line is the `vo_script.py` text of the beat's phase, so there is one copy |
| `interactive: yes` | a product beat with a click | with `verbatim: yes` (a typed question) it marks a beat that needs an interactive surface |
| `chat: yes` | a product beat | counts as chat when its surface name does not contain the word |
| `type: lockup` | the final name card | the beat before it is the one that has to carry the outcome |

Writing the four product fields:

- **Problem before capability.** The narration of a product beat names the screen and why it is up, then the
  capability. "In the Acme Console chat, the Monday question no longer waits for an analyst" names the screen and
  the problem before any feature is named.
- **Concede what already works.** A beat recorded on the existing tool gives its `capability:` to what that tool
  already does well (`## Already covered`). The film then claims only the gap that is left.
- **One sourced sentence about today.** The line comes from `## Today`. A duration or a count with no source is cut.
- **A measured time is proof.** It belongs in `proof:` and on screen, with the run it was measured on. The `result:`
  is what the person can now do.
- **People decide.** Write that the product recommends, highlights or prepares, and that a named role approves.

**The `vo:` line in a film template.** Every `vo:` bullet of the four film templates holds a quoted fictional
Acme line followed by a note in angle brackets that says what the line has to do: `vo: "..." <example: ...>`.
Write your own line between the quotes, word for word as `vo_script.py` has it, and delete the note; or write
`vo: @script`. While a bullet still holds a `<...>` note the check reads the beat as a plan: before `--build` its
line is not compared with `vo_script.py`, and a close that holds a note is not asked for the outcome, at `--build`
either. At `--build` the quoted line is compared with the script. Once the narration is measured
(`vo/<name>_phases.json`) the words of a note that was left in are counted as spoken, so such a beat can fail the
pace rule (over 3.4 words a second); the message then says to delete the note. The example lines pass
`python narration_lint.py` in their template's register and use no device. Nobody has read them aloud: they show
the shape of a line, and the film's own lines are still read aloud before sign-off (`narration-writing.md`).

## 5. What `storyboard.py check` does

Rules in the first table fail at `--build` and warn before it, with "(fails at --build)" in the warning.

| Rule | Fails when |
|---|---|
| product fields | a recorded product beat has no `problem:` or no `result:`, or one of them still holds its `<...>` placeholder or says nothing (`tbd`, `n/a`, `none`, `yes`, `same`, a dash or a full stop). `picture: real` and `continues: NN` exempt a beat; `continues:` must name an earlier recorded product beat. `picture: real` is taken on trust: the tool cannot see whether the clip is camera footage |
| surface | `surface:` is not a line of `## Surfaces` (names compare without case or punctuation); a beat with `verbatim: yes` or `interactive: yes` sits on a surface listed as show only; a beat names a surface and the brief has no `## Surfaces` |
| setup | a `setup:` id has no `payoff:` on a later beat |
| script | a beat's `vo:` and the `vo_script.py` text of the same phase differ in any word (case and punctuation are ignored); the message names the first differing word. `vo: @script` with no such phase fails too. A beat that says `vo: silent`, with or without a reason after it, has no line and is not compared |
| length cap | the last beat's end plus the tail is over `max_length_s`, or the measured narration total plus the tail is. The tail is the one the build uses: `film.json` `"tail"` when the film sets it, else 3.6 s; the tolerance is 0.05 s. A `max_length_s` in `film.json` that is not a positive number (a string, `true`, zero) fails as well: a cap that cannot be read is not "no cap" |

| Warning | When |
|---|---|
| outcome | the last narrated beat before the lock-up carries fewer than half of the content words of `outcome` (words over three letters, stop words dropped; "safe" matches "safety", "protect" matches "protected") |
| cards and chat | in a story film, card beats and chat beats fill more than a third of the planned time. A story film has at least one beat tagged `picture: real` or `picture: 3d` and is not a `pitch` or a `social` cut; the lock-up is not counted. A film with no beat tagged `real` or `3d` is not measured, so a film told only with cards and chat gets no warning from this rule |
| must show | an item of `## Must show` has no row marked shown in `PROOFMAP.md` and no recorded beat whose title, `screen:`, `proof:`, `capability:`, `start:` or `end:` carries two thirds of its words |
| product fields | a product beat has its problem and result and lacks `capability:`, `proof:` or `surface:` |
| plan without script | three or more narration lines, and more than half of them, differ from `vo_script.py`: one warning that the script is not written yet, in place of one per beat (before `--build` only) |

`check` prints one line that says which state it is in, for example
`story rules: on (BRIEF.md carries v5.3 keys and film.json names a genre); cap 60 s with a 3.6 s tail; narration compared with vo_script.py`.
On a v5.3 project the sheet (`storyboard.py sheet`) prints each product beat's problem and result under its frame.
When `film.json` sets `product_camera: locked`, the hints for a missing `camera:` line and a short product beat ask
for highlights and scroll steps, not for a push.

## 6. The proof map

`PROOFMAP.md` (template `templates/PROOFMAP.example.md`) has one row per named thing the film says: a capability, a
named agent, a screen, a figure. Columns: the thing, where it is named, the proof on screen, the beat, the status.

| Status | Meaning |
|---|---|
| `shown` | a recorded take shows it working; the row names the beat |
| `stated` | the film says it and no product screen shows it: keep the line only if it is true of the recorded build, and say so in the delivery notes |
| `pending` | it exists and its take is not recorded yet |
| `not built` | it is not in the build that was recorded: it stays out of the narration and off the cards |

`check` reads the table by its header words. It warns for a row marked shown in a beat that is not recorded, and for
a must-show item whose row is not marked shown.

## 7. The length cap and the budget

`python tools/budget.py` reads `vo_script.py` and prints how long the film will run. It synthesizes nothing and
writes nothing.

| A phase is counted as | When |
|---|---|
| its measured file duration | its words are the words that were voiced (`vo/<name>_phases.json`, `vo/<name>_words.json`) |
| words / the voice's measured words per second | the line changed or is new, and the same voice has measured phases |
| words / 2.4 words per second + 0.35 s per sentence break | the voice has no timing yet |

The clock is the generator's own: the `pad` before every phase, the `gap` between phases, each phase's `pause`, then
the tail. Under the cap the tool prints the headroom and exits 0. Over the cap it exits 1 and lists the cheapest cuts
in the fit order of the narration standard:

1. **Cut or merge lines.** Two neighbouring phases of one voice merged into one save a gap and a pad and lose no
   word. Then sentences: the ones that say earlier words again (60 percent of their content words), then the
   shortest one that closes the overrun alone, then the longest.
2. **Move a line to the screen.** A sentence that lists more than three things, or speaks more than two figures.
3. **Shorten pauses and the tail.** Pauses down to 0.3 s, the gap down to 0.2 s, the tail down to 2.0 s.
4. **Raise the rate.** By 5 percent at most.

Steps 3 and 4 are bounded, so the report ends with how much of the overrun they can take and how many seconds of
lines have to be cut or moved. A shorter tail is set with `film.json` `"tail"` (seconds, zero or more); a scene
that draws its closing hold to `T.total + 3.6`, as the template does, has to follow by hand.

Exit codes: 0 the film fits or no cap is set, 1 it is over the cap, 2 usage (no `vo_script.py`, an unknown scene, a
`film.json` that cannot be parsed or whose `max_length_s` is not a positive number). The assumed rate counts words
separated by spaces; a line in a script written without spaces is taken at 5.5 spoken characters a second until
its take is measured. `--script FILE` budgets a second-language cut kept in its own script file:
`python tools/budget.py --script vo_script_ja.py --name film_ja` (`second-language.md`).

The cap is checked three times: by the budget before any voice is made, by `storyboard.py check` on the plan and
on the measured narration, and by QA on the finished film. The QA row `length cap` passes when the film is not
longer than `max_length_s` plus 0.05 s, says `not configured - skipped` without the key, and fails on a value that
is not a positive number.

## 8. Worked example (fictional)

The brief of the Acme sample answers, among the other keys:

```
genre: proof
release: internal
max_length_s: 60
outcome: "On Monday morning the operations lead has the answer before the first meeting."
proof_metric: "three regions over target: the figure on the answer card equals the notebook's own output row, in one recorded take"

## Surfaces
- Acme Console chat — where the operations lead asks — interactive
- Acme Console notebook — where the analyst builds — show only
```

Two product beats and the close of its storyboard (only the fields this file is about; the other fields stay as
they are):

```
## Beat 05 — The question, typed (31.1–36.5, ~5.4 s)
- real: recorded
- clip: q
- surface: Acme Console chat
- vo: "Which regions missed their on-time delivery target last week?"
- verbatim: yes
- problem: the operations lead cannot ask the question without waiting for an analyst
- capability: the question typed in the operations lead's own words in the console's chat, where the notebook's tables already are
- proof: the question typed word for word and, in beat 06, the answer card with the same figure as the notebook's output row
- result: the answer card names the three regions over target, on the same screen

## Beat 06 — The answer (36.5–42.3, ~5.8 s)
- real: recorded
- clip: answer
- continues: 05

## Beat 07 — Close (42.3–50.8, ~8.5 s)
- real: recreated
- vo: "The answer comes from the same governed tables as the notebook. On Monday morning, the operations lead has it before the first meeting."
```

The close is 23 words, so its beat is planned at 8.5 s (2.7 words a second). With the same five fields on beat 04
(the notebook), `check --build` passes: the plan ends at 50.8 s, the tail adds 3.6 s, and 54.4 s is under the 60 s
cap. Take `problem:` out of beat 05 and the build is refused:

```
FAIL  beat 05: a product beat needs "problem:" and "result:" (missing: problem) — what the viewer cannot do before this beat, and what the screen shows to be true after it; a beat that only continues an earlier one says "continues: NN", and camera footage that is not the product says "picture: real"
```

Replace the close with three short slogans, in the storyboard and in `vo_script.py`, and the plan still builds, with
this warning (while the old take is still the measured one, a pace warning for the beat comes with it):

```
WARN  beat 07 (the last narrated beat) carries 0 of the 8 outcome words (missing: monday, morning, operations, lead, answer, before …) — end on the outcome in the customer's terms: "On Monday morning the operations lead has the answer before the first meeting."
```

The budget, on a four-phase script of 67 words with no timing yet and a 30 s cap (the report, shortened):

```
  speech 28.3 s + pauses 1.2 s + gaps 1.2 s + pads 0.4 s = narration 31.1 s; tail 3.6 s; film 34.7 s
  cap 30 s (film.json): OVER by 4.7 s. Fit it in this order (references/narration-writing.md):
  1 cut or merge lines
      merge  nb + nb2 (both analyst): saves 0.50 s and loses no word; re-point the cues of the second phase
      cut    nb2, sentence 1 of 1: saves 6.7 s (says earlier words again)  "My notebook loads the orders and counts the late deliveries aga…"
  2 move a line to the screen
      screen list, sentence 1: lists 4 things, saves 8.4 s  "The console shows four things: the orders, the late deliveries,…"
  3 shorten pauses and the tail: at most 3.1 s
  4 raise the rate by 5 percent at most: saves 1.3 s
```

Selftest: `python tools/brief.py --selftest` (a v5.3 brief and each key's good and bad values, the label answers,
the today lines, `--seed-film`, and a frozen 5.2.6 brief whose findings equal the 5.2.6 tool), `python tools/storyboard.py
--selftest` (every story rule on a fixture that must trigger it and one that must not, the four templates, and a
frozen 5.2.6 storyboard), `python tools/budget.py --selftest` (the estimate with and without timing, the cap, the four
steps of the fit order). All three run on synthetic fixtures in a temporary folder, with no render and no voice.
