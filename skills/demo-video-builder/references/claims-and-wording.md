# Claims and wording - every figure is listed, every label is a decision (v5.3)

The built-in `claims traced` gate checks one direction: a phrase somebody listed is spoken and has a source. A
figure nobody listed passed. v5.3 adds the other direction, a sheet to read before a long render, and a label
policy that is written down in the brief instead of assumed.

| Piece | When | What it does |
|---|---|---|
| `python tools/wording_sheet.py` | before a long render | lists every narration sentence, caption and authored on-screen string, and what is wrong with them |
| `gates/claims_gate.py` | QA | `claims listed`, `claims sourced`, `absolutes`, `latency sourced` |
| `gates/labels_gate.py` | QA | `labels policy`, `screen terms` |

The two gates call the tool, so the sheet shows before the render exactly what QA fails after it. A wording
fault found after the render costs the render again. `python build_film.py` runs the sheet in its preflight and
refuses on a finding QA would fail; `--skip-wording` leaves it out for a draft render whose claims are not final.

Next to this page: how the narration is written and checked before any speech is made is in
`narration-writing.md`; how the brief asks for the labels is in `story-structure.md`; the Draft mark and quiet
labels on the product are in `capability-labels.md`; what is checked before a film is published is in
`public-release-check.md`.

## The wording sheet

```
python tools/wording_sheet.py [project] [--scene NAME] [--out DIR] [--strict] [--json] [--no-write]
```

It writes `out/wording_sheet.md` and `out/wording_sheet.json` (the same content, no timestamp, so two runs give
the same bytes). On the shipped Acme sample it reads 11 sentences and 10 on-screen strings in about a second.

- **Fix before the render**: what QA would fail. Exit code 1.
- **To check**: what a person decides. A sentence that reads as a fact from outside the film ("today",
  "on average", "according to") under no claim that names its `basis`; a sentence about a recording, a run or a
  measurement with no run reference (`from_take` on the phase, or a claim with `shown_run` or a file and line);
  a measured value that names no `shown_run`; a duration that a listed wording covers and no `values` entry
  does ("in forty seconds" under a claim phrase only), because only a `values` entry is held to a status and a
  zero point; a Draft tag that an approved film still authors. Exit code stays 0 unless `--strict` is given. A
  `not_claims` wording around the cue word dismisses the first two.
- **Narration**: each sentence with its time (from the word marks, once the voice exists) and, for every number
  and absolute word in it, the entry that covers it. Read that column: `three: values.regions_over_target` under
  a sentence about three clicks is a figure covered by coincidence.
- **On screen** and **Captions**: the same, with file and line.
- **Listed and not found in the film**: `numbers`, `words` and `not_claims` entries that match nothing any more.
- A note at the top counts the strings that a `// not on screen` comment took off the sheet, with their lines.
  The `claims listed` row carries the same count.

A claims.json with none of the v5.3 keys is not enforced by QA; the sheet then lists its findings under "To
check". Exit codes: 0 nothing to fix, 1 findings, 2 usage.

## claims.json in v5.3

Every existing key keeps its meaning. New, all optional:

| Key | Shape | Meaning |
|---|---|---|
| `numbers` | `[{"text", "file", "line", "contains", "note"}]` | a figure with the file and line it comes from. QA opens the file and reads that line again |
| `words` | `[{"text", "source"}]` | wording that carries a count or an absolute word and has a source in prose. On-screen wording that is not spoken goes here, because a `claims` phrase must be spoken. A `file`, `line` and `contains` may replace `source` |
| `not_claims` | `["one place", "Part 3"]` | wording with a number in it that is not a figure |
| on a `values` entry | `status`, `zero_point`, `runs`, `range`, `shown_run`, `conditions` | what a figure is (`measured`, `chosen`, `modelled`, `illustrative`) and, for a time, how it was measured |
| on a `values`, `claims` or `words` entry | `basis`, `source_url`, `quoted_words`, `shown_run` | where an outside fact comes from (`public-source`, `customer-stated`, `hypothesis`), or which run a statement describes |

Any one of these keys switches the four claims rows on. A claims.json without them passes each row with
`not configured - skipped`, so a 5.2 project behaves as before. To switch the rows on with nothing to list yet,
add `"not_claims": []`.

### What covers a number

1. **A listed wording around it.** The number sits inside a `claims` phrase, or inside the `text` of a
   `numbers`, `words` or `not_claims` entry, and that wording occurs in the same sentence or string. Case and
   punctuation do not matter. `forty`, `40` and `40.0` are one figure, so `"40 depots"` covers a spoken
   "forty depots". `S Q L` and `SQL` are one word; `70 s` and `seventy seconds` are one wording.
2. **A listed value.** The number equals a `values` entry (its `value`, its `runs` or an end of its `range`), or
   a `numbers` or `words` entry that is only a figure (`"9"`, `"15.2 %"`, `"70 s"`). A clock such as `1:04`
   counts as 64 seconds.
3. **Its spoken line.** A caption is covered by what covers the phase it belongs to, so a line is listed once.
4. **A glossary name.** A term or a spoken spelling in the glossary that has a number in it is a name.

A `not_claims` entry that is only a number (`"one"`) fails: it would hide that number everywhere.

### What is a number

| Counts | Does not count |
|---|---|
| digits: `3`, `1,284`, `15.2 %`, `$3.2M`, `12k`, `1:04`, `10x`, each part of `64-118` and of a date | digits glued to letters on their left: `B2B`, `v2`, `Q3`, `MP4` |
| number words and compounds: `three`, `thirty-four`, `two hundred and nine`, `fifteen point two`, `a hundred and forty-second` | `second`, `third`, `first` on their own |
| quantities with no single value: `thousands`, `dozens`, `twice`, `half`, `double`, `a third of`, `a quarter of`. Only a listed wording covers them | `double-click`, `double-check` |
| `one` | `no one`, `one of`, `one by one`, `one another`, `which one`, `this one`, `a better one.` |

`forty-second` is read both ways, as forty seconds and as the 42nd, so a value of 40 covers "a forty-second
clip". Number words are English. Digits are read in any script.

Three readings that are easy to trip over:

- **A possessive.** The possessive of a spelled number is that number: "bay twelve's lights" holds 12. "one's" is
  the pronoun and stays a word.
- **A letter after digits.** A capital `B`, `M`, `K` or `T` straight after digits is a scale (`$12B`, `3.2M`),
  except in the name of a place or an asset. After one of the labels Stand, Gate, Bay, Dock, Unit, Room, Platform,
  Zone, Level, Block, Building, Row, Seat, Flight, Line, Track, Pier, Terminal, Hall, Aisle, Shelf, Rack or Lane
  (any case, on the same line, with only blanks between), a number with no currency sign and no decimal point is
  read with the letter as part of the name: `Stand 12B` is the number 12. The label may open a list of names: every
  further number joined to the one before it by a comma, "and", "or" or "to" is read the same way (`Stand 12B or
  14B`, `Gates 3A, 4B and 5M`, `Bays 7K to 9K`). A label in the plural counts only with such a list of two or more:
  one figure after a plural (`Units 7M`) is a count. In every other case the scale reading stays, because a figure
  that is missed is worse for these rows than one the author has to list: `Stand 12B plus 14B` keeps fourteen
  billion, a dash range (`Stands 12B-14B`) keeps both scales, and a label followed by a colon or standing on the
  line above does not count. List such a wording under
  `not_claims`. A real scale straight after one of the labels (`Level 2M users`), or after a labelled name in a
  list (`At Gate 4B, 2K passengers boarded`), is read as the plain number, 2. Write such a figure out (`2,000
  passengers`), or list the wording together with its label (`Gate 4B, 2K passengers`) under `numbers`: a wording
  listed without the label (`2K passengers`) is read as two thousand and does not cover it, and neither does a
  `values` entry of 2000.
- **A currency.** A currency sign and the word that says it are left out of the comparison, pounds like dollars and
  euros: a pound sign in front of 40, `40 pounds` and `forty pounds` are one reading, so the currency itself is not
  compared. `times` after a number is left out the same way (`10x` and `ten times`).

### Absolutes

Absolutes come in two kinds. A wording that has a source clears both.

- **A claim to stand above everything else**: `first`, `only`, `best`, `fastest`, `the most ...`, `guarantee`,
  `zero`, `instantly`, `in real time`, `in seconds`, `one hundred percent`. Spoken or shown outside a sourced
  wording, it fails the row `absolutes`.
- **A sweeping word**: `every`, `all`, `never`, `always`, `nobody`, `nothing`. Outside a sourced wording it is a
  warning, listed with its line, because it is one of two things and only a person can tell which: a claim about
  the world, which needs a sourced wording, or a statement of scope that the film shows ("every plan is approved by
  the duty manager", "every Monday"), which may stay. A film that wants the strict reading sets `qa.json`
  `"absolutes": {"sweeping": "fail"}`, and a sweeping word then fails like a claim word. A switch value that is
  neither `"warn"` nor `"fail"` is itself a failing finding on the row and on the sheet.

The sheet lists a sweeping word under "To check" (under "Fix before the render" when the switch is `"fail"`), and
its JSON carries the mode under `sweeping`. The narration check (`narration-writing.md`), the sheet, the QA row and
the release check read the same word lists and judge the two kinds alike.

| Word | Kind | Counted | Not counted |
|---|---|---|---|
| `best`, `fastest`, `guarantee` (`guaranteed`), `most advanced`, `the most ...` | claim | every use | `at best`, `best practice`, `next best`, `the most recent`, `the most likely`, `make the most of` |
| `first` | claim | where it claims to be ahead of everybody: `the world's first`, `industry-first`, `first-ever`, `first of its kind`, `the first to ...`, `first to market`, `the first platform to ...` (and company, vendor, bank, airline and the like) | as an ordinal or an adverb: `the first alert`, `what do I check first?`, `first of all`, `the first step is to ...` |
| `only` | claim | where it claims to be the one of its kind: `the only`, `the one and only`, a sentence that opens `Only Acme ...` or `Only we ...` | as a limit: `it only reads`, `only after approval`, `by order number only`, `read-only` |
| `zero` | claim | `zero copies` | a digit of a spoken number: `dock zero nine left`, `zero point seven one` |
| `instantly`, `instant` | claim | every use | `instant payment` |
| `in real time`, `real-time`, `in seconds`, `within seconds`, `one hundred percent`, `100%` | claim | every use | `in ninety seconds`, `1,100%`, `two hundred percent` (a figure) |
| `never`, `always`, `every`, `all` | sweeping | every use | `at all`, `after all`, `all right`, `above all`, `all in all`, `in all`, `once and for all`, `all week` (day, night, month, year), `all seven systems` (the count is the claim and is listed as a number) |
| `nobody`, `nothing` | sweeping | every use | |

A wording has a source when it is a `claims` phrase with a `source`, or a `words` or `numbers` entry with a
`source` or a file and line. Two more things cover an absolute word, because they are names and not claims: a
glossary name that holds it (`Acme Instant Pay`), and the film's own label tag from `film.json` `labels` (`All
names fictional`). `not_claims` does not cover an absolute. A listed wording that is the absolute word alone
(`"every"`, `"the only"`) covers nothing and fails: it would cover that word everywhere.

Text copied from a recorded answer or a recorded screen is listed in `words` or `numbers` with the file and line
it was copied from; that covers every absolute in it and says where the wording comes from. The absolute words
are English. The lists are `ABSOLUTES`, `SWEEPING` and `ABSOLUTE_IDIOMS` in `tools/wording_sheet.py`. That file
is the one reader of figures and absolute words: `gates/claims_gate.py` and `tools/release_check.py` import it, and
`narration_lint.py`, which also runs outside a project, holds a copy that a repo test compares with it
(`scripts/test_wording_readers.py`).

### Sources

- A `numbers` entry needs `file`, `line` and `contains`. The gate fails when the file is gone, the line does not
  exist, or `contains` is no longer on that line. That is what catches a figure that changed between two runs.
  The cited file is read as UTF-8, or as UTF-16 when it opens with a byte-order mark, which is what a redirect in
  PowerShell 5.1 writes.
- It warns when the listed figure is not among the figures of `contains` (a film may round: "fifteen percent"
  for 15.2 passes, "forty" for 41 warns), and when a cited file lies outside the project folder, because it will
  not travel with a share pack.
- It warns when the cited file is the film's own script, claims file or scene. That file says what the film
  says, not where the figure comes from.
- A `numbers` entry with no file fails. Wording that is not a figure belongs under `not_claims`.
- A `words` entry needs a `source`.
- It warns when a `values` entry has no `source`. A value covers its number wherever the number stands, so it
  should say where it comes from.
- `"basis": "public-source"` needs `source_url` and `quoted_words`: the words the source itself uses, read for
  the exact thing the film implies. `"customer-stated"` needs `quoted_words`. `"hypothesis"` needs nothing more,
  and the wording should then say it is one.

### Times

A `values` entry with a time unit (`ms`, `s`, `min`, `h`, `days`, `weeks`, `months`, `years`) needs `status` and
`zero_point`, the event its clock starts at. A `measured` one also needs `runs` (how many complete runs were
counted, or their names), `range` (`[fastest, slowest]` over those runs) and `shown_run`. The gate fails when the
value lies outside its own range (a run was left out of the range), when one run has a spread, and when
`shown_run` is not among the named runs. It warns when a measured time gives no `conditions` (who typed, what
was left out). Counting every complete run is safer than choosing some.

## Labels

What the film labels on screen is asked in the brief and written to `film.json`:

```json
"labels": {"synthetic_data": "Fictional company · synthetic data", "rebuilt_interface": false,
           "time_lapse": true, "draft": false, "close_small_print": false,
           "forbid": ["recreated", "simulated", "mockup", "mock-up"]}
```

| Key | `labels policy` checks |
|---|---|
| `synthetic_data`, `rebuilt_interface`, `close_small_print` | a tag text is in the scene sources. Words are compared in order; case, dots and dashes do not matter; a tag in any script is found. `false` asks for nothing |
| `time_lapse: true` | a shot that declares `time_lapse: true` needs a time-lapse tag in the scene sources. Declared shots are read from the timeline, `out/camera_curves.json` and the scripts. The camera lint, not this row, says when a fast shot should have declared it |
| `draft: true` | while `status` is `draft` a Draft tag is in the scene sources: the word `Draft` or `DRAFT`. `draft` in lower case is a status value or product wording ("Save as draft"). Once `status` is `approved` the row asks for nothing: whether the mark is gone is a question for the frames, and the sheet lists a Draft string that is still authored. The status is read trimmed and in lower case, as the scene, the build and the delivery tool read it: `"Approved"` is approved, an absent or empty status is `draft`, and any other word fails the row |
| `forbid` | only when `rebuilt_interface` is `false`: none of the words is spoken, captioned or on screen. Whole words; `mock-up`, `mock up` and `mockup` are one word; a plural counts |

A tag counts where text can be drawn: an HTML text node, a CSS `content` string, a script string, a content slot
of the skin. It does not count as one side of a comparison, an argument of a lookup, an id, a class, a style, or
on a line marked `// not on screen`.

A badge is often one word. So the `forbid` words and the glossary forms are also looked for in every one-word
script string that may be drawn, under any key, when it is written as a label is: `mark: 'RECREATED'` and
`stamp: ['Simulated']` fail. `layer: 'recreated'` in lower case is a value, and `kind: 'Recreated'` sits under a
key that is never drawn; both pass.

Without a `labels` object the row passes with `not configured - skipped`. A `film.json` that cannot be read
fails the row: the labels are unknown, not absent.

None of the five labels has a default: each is answered in the brief (`story-structure.md`). The Draft mark is
drawn by the scene, not stamped by the build: the scene template shows its `#draftTag` for the whole film while
`labels.draft` is true and `status` is not `approved`. A film that carries the mark is not delivered; the order
is review with the mark, approve, render once more, deliver (`capability-labels.md`).

`screen terms` reads the glossary (`film.json` `glossary`, else `glossary.json` when it exists): no `never` form
of a term and no `retired` word in a caption or in authored on-screen text. A short `never` form is also looked
for letter by letter. A `never` form inside the term's full name is the name. The spoken line belongs to the
narration lint. A glossary that `film.json` names and that is missing, unreadable or of the wrong shape fails.

## What counts as on-screen text

The tool reads sources, not frames. It reads the scene file, `scenes/shots.js`, every file in `qa.json`
`authored`, and every local script or style sheet the scene loads that is neither under `lib/` nor generated
data (`*_data.js`, `timing_*.js`).

- **HTML**: text outside `<head>`, `<script>` and `<style>`. Text that only an emphasis tag or a line break
  divides is one string. CSS `content:` strings.
- **Script**: a string literal of two words or more that is not code (CSS, a selector, a path, a call, SVG path
  data, a list of class names). A comparison sign in front of a figure (`< 2 min`, `>90%`), an arrow between
  words and a semicolon inside a sentence are wording. A one-word literal only as the value of a label-like key
  (`title`, `label`, `text`, `caption`, `kicker`, `tag`, `sub`, `value`, `stat` and the like), as the text of
  an element (`textContent`), as a table cell that holds only a figure, or, under any key, when it is a clock
  (`1:04`), a sum of money, a percent or a duration (`38s`). Markup in a string is read for its text, and
  character references (`&nbsp;`) are read as a browser reads them.
- **Beside a sentence**: in a list where most entries are sentences, a one-word entry is read too
  (`['grounded in the notebook', 'same governed data', 'traceable']`). Beside one sentence, a capitalised word
  is read (`['Predict', 'the model flags the bus']`) and an id in lower case is not (`['ro', 'Repair
  orders']`). A figure handed to a function beside its label is read: `kpi('412', 'late orders')`.
- **Any script**: text in a script written without spaces between words is read, in HTML and in strings.
- **Never**: comments, arguments of lookups, cue functions and checks (`wt(...)`, `querySelector(...)`,
  `ok(...)`), comparisons, style values, ids, clip and phase names, a shot's `spec` lists, `allow_push` reasons,
  and the values of keys that describe rather than draw (`description`, `role`, `reason`, `why`, `comment`).
- A line that carries the comment `// not on screen` is left out, and the sheet counts what that took away.

What it cannot see: text a script builds while it runs, numeric literals passed to a block (pass a `values` id
instead, as charts must), a bare number under a key that does not read as a label, a figure handed to a
function on its own (`badge(el, '57%')`), attribute text such as a placeholder, a script that another script
loads, and text inside recorded footage. One word under a key that does not read as a label is read for label
words and glossary terms only, not for absolutes. The label rows show that a tag is authored, not where or
for how long it is on screen. The release check reads the finished frames.

## Gate rows

| Row | Fails when | Passes with a warning when |
|---|---|---|
| `claims listed` | a number in the narration, a caption or on-screen text is not covered; a `not_claims` entry is only a number; the narration cannot be read | a file listed in `authored` is missing; the `.srt` beside the film is older than `vo_script.py` and was not read |
| `claims sourced` | a citation is not found again; a `numbers` entry has no file; a `words` entry has no source; a `basis` lacks its quote | the listed figure is not in the cited words; a cited file is outside the project, or is the film's own script or scene; a `values` entry has no source |
| `absolutes` | a claim word is outside a sourced wording; a sweeping word is outside one and `absolutes.sweeping` is `fail`; a listed wording is the absolute word alone; the switch holds a value that is neither `warn` nor `fail`; the narration cannot be read | a sweeping word is outside a sourced wording (each is listed with its line); the older `.srt` was not read |
| `latency sourced` | a time value has no `status` or `zero_point`; a measured one has no `runs`, `range` or `shown_run`, or contradicts them | a measured time gives no `conditions` |
| `labels policy` | a tag that was asked for is missing; a forbidden label word is used; a key has the wrong type; `film.json` cannot be read | the older `.srt` was not read, when the row looks for forbidden label words |
| `screen terms` | a `never` form or a `retired` word is captioned or on screen; the glossary is missing, unreadable or of the wrong shape | the older `.srt` was not read |

The captions these rows read are a phase's `caption`, the `display` overrides of the caption config,
`captions_overrides.json` and the `.srt` beside the film. An `.srt` that is older than `vo_script.py` holds the
captions of an earlier wording and is left out: the sheet notes it, and each row that reads captions judges the
rest and names the file in a `warn:`.

## Worked example

Acme Utilities, a 40 s proof film. Two of its narration phases (the film goes on to say what changed for the desk,
so the measured time is not its last line):

```python
{"name": "today", "voice": "narrator",
 "text": "Every morning the outage desk at Acme Utilities reads forty alerts by hand."},
{"name": "run", "voice": "narrator", "from_take": "desk",
 "text": "In the recorded run the agent grouped them into three events in sixty-four seconds.",
 "caption": "In the recorded run the agent grouped them into 3 events in 64 seconds."},
```

On screen, in `scenes/shots.js`:

```js
window.FILM = {
  kicker: 'Every morning',
  stat: '40 alerts',
  result: '3 events',
  clock: '1:04',
  closePrint: '4 complete recorded runs, grouped in 64 to 118 s'
};
```

The claims file:

```json
{
 "claims": [
  {"phrase": "Every morning the outage desk at Acme Utilities reads forty alerts by hand",
   "source": "BRIEF.md ## Today, line 1", "basis": "hypothesis"},
  {"phrase": "the agent grouped them into three events in sixty-four seconds",
   "source": "runs/take3.log lines 12 to 14", "shown_run": "take3"}
 ],
 "values": {
  "events": {"value": 3, "unit": "", "source": "runs/take3.log line 12", "status": "measured", "shown_run": "take3"},
  "grouped_s": {"value": 64, "unit": "s", "source": "runs/take3.log line 14", "status": "measured",
                "zero_point": "the first alarm", "runs": 4, "range": [64, 118], "shown_run": "take3",
                "conditions": "a script typed the question; nobody stopped to read the answer"}
 },
 "numbers": [{"text": "40 alerts", "file": "runs/take3.log", "line": 3, "contains": "alerts received: 40"}],
 "words": [{"text": "Every morning", "source": "the kicker repeats the spoken line; BRIEF.md ## Today, line 1"}],
 "not_claims": []
}
```

```
claims listed      PASS  11 numbers in 2 phases, 1 caption rows, 5 on-screen strings, each one listed
claims sourced     PASS  1 numbers entries found again at their file and line, 1 words entries with a source
absolutes          PASS  2 absolute words, each inside a sourced claim
latency sourced    PASS  1 time values carry a status and a zero point (1 measured, with runs, range and shown run)
```

`1:04` is covered by the 64 seconds of `grouped_s`, the `4` and the `118` of the small print by its `runs` and
`range`, and the caption by its spoken line. Now add the line `speed: 'Grouped in 70 s',` after `clock` and
delete `range` from `grouped_s`:

```
claims listed      FAIL  not listed: "70" in shots.js:6; "118" in shots.js:7. List each one in claims.json ...
latency sourced    FAIL  values.grouped_s: no range ([fastest, slowest] over those runs)
```

## Limits

- The reading is static. A string the scene computes, a figure typed as a number into a block, and the pixels
  of a recording are not seen.
- A value covers an equal number wherever it stands. The sheet prints which entry covered each number so that a
  reader can see a coincidence.
- The gate checks that a source is named and, for `numbers`, that the cited line still says so. It does not
  judge whether the source proves the sentence. That is what the read of the sheet is for.
- Number words and absolute words are English. In another language the digits, the captions, the label tags
  and the glossary terms are still checked; a spoken number word and a superlative are not.
- The absolute patterns are narrow on purpose for `first` and `only`, so that an ordinal and a limit need no
  entry. A claim of being first that uses another shape ("nobody did this before us") is not found.

Selftest: `python tools/wording_sheet.py --selftest` (311 checks), `python gates/claims_gate.py --selftest`
(62 checks), `python gates/labels_gate.py --selftest` (64 checks), each in a few seconds: synthetic projects in a
temporary folder, no render and no browser. The claims selftest also runs the shipped Acme example through its
four rows; without Pillow, which the script that writes the example's run text draws with, that one check is
skipped with a note.
