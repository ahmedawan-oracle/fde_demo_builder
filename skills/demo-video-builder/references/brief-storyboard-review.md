# Brief, storyboard, review loop (v4 creative layer)

The plan layer between the shot log (pixels) and `vo_script.py` (the clock): a durable intake brief, a beat list
the arithmetic can check, a script-free review sheet, and the text/design economics gate. Fictional examples
only ("Acme"). Files: `templates/BRIEF.example.md`, `templates/STORYBOARD.example.md`, `templates/design.example.md`,
`tools/brief.py`, `tools/storyboard.py`, `tools/budget.py`, `gates/text_gate.py`.

v5.3 adds the story rules to this layer. What a film has to contain is in `story-structure.md`: the brief's story
keys, the four fields of a product beat, the hard length cap. How a line is written is in `narration-writing.md`,
the one standard for narration. This page keeps the loop, the fields and the checks, and points to those two for
the rules. A project with no v5.3 key in its brief and no `genre` in `film.json` is checked as on 5.2.6.

## 1. The review loop — fidelity one pass at a time

| Pass | Artifact | The one question | Cost of a change |
|---|---|---|---|
| Brief | `BRIEF.md` | the gaps, one field per message, recommended option first with its receipt | seconds |
| Plan | `STORYBOARD.md` + chat echo "This film tells [audience] that [message]" + frame table (NN · beat · on screen · why) | approve or change? sketches first, or straight to build? | 30 s |
| Sketch | `out/storyboard.html` (`tools/storyboard.py sheet`) | does the sheet look right, or which cells change? | a minute |
| Script (v5.3) | `vo_script.py`, checked by `python narration_lint.py` and read aloud | does every line pass when it is read aloud, and does `python tools/budget.py` say the film fits its cap? Then `python narration_lint.py approve --by "<name>"` | seconds, while no voice is made |
| Build | render on the confirmed layouts — dress, never redraw | — | minutes |
| Final look | `qa_film.py` + `storyboard.py sheet --truth` (frames from the real film, durations from the clock) + `tools/review_sheets.py` (every beat, every cut, the beats at phone width) | ship, or what changes? | a render |

The words come before the voice (`narration-writing.md` section 8): draft, check, read aloud, sign off, and only
then synthesize and key the picture. The check cannot hear, so a person reads the script aloud before the
sign-off, every time. In a project whose `qa.json` carries a `narration` block the generator refuses a script
that fails the check and honours `require_signoff`. Once the picture is keyed to the words, a wording change is a
locked revision: `python narration_lint.py --against <the script the picture was cut to>` lists the cue words,
lengths, figures and names it would break, `python tools/revoice.py <scene> --hold` re-voices only the changed
lines and keeps every start, and `python qa_film.py --profile words` runs the wording gates again. In a project
that keeps a media ledger the re-voice ends by naming the next step, `python tools/ledger.py adopt`: until then
the ledger's record of the narration track is stale, and the QA row `media ledger` fails on it.

Feedback is recorded verbatim under `## Changes from vN`, open items under `## Still open`, settled items under
`## Locked`; the version in the frontmatter equals the number of change blocks + 1 and `check` enforces it.
Revise only the cells named. Build only after the lock (`check` fails without `## Locked`; `--autonomous` waives
it for a drive-it run, which still posts the same decisions and the sheet). A confirmed sheet is a valid stopping
point when someone only wanted a storyboard to pitch. Render stays user-gated unless the requester explicitly
delegated end-to-end production. For that run, use `build_film.py --autonomous`, document creative decisions under
`## Inferred`, and set `qa.json`'s `review_lock` to `off` with the reason; do not invent human sign-off. Required
authorization, media consent and all technical/evidence gates still apply.

Iteration discipline: one variable per edit; absolute targets ("the marker starts 0.15 s before its word", never
"a bit late"); a freeze clause for what already works; strip then re-layer a misfiring scene; the gates verify
structure, not quality — the loop ends at the render, not at the gate. Fix in this order: wording, then timing,
then detail (`whole-cut-review.md`). Fire independent generations (stills, and the voice once the script is signed
off) in the background and batch visual checks at pass boundaries: one sheet beats N single-frame views.

## 2. The brief (`BRIEF.md`, `tools/brief.py`)

Frontmatter, one key per confirmed field: `name, message, audience, destination, aspect, length_s, angle,
narration (verbatim|restructured), voices, honesty_line, review (with-me|drive-it), storyboard (yes|no),
placeholders (yes|no), credit` (default credit verbatim, or `none` with `film.json creator_credit=false`). Sections: Intent,
**Stated** (what the requester said, where), **Inferred** (defaults with receipts — corrections live here),
Must-haves, Deferred asks, Assets, Bans, Notes (with the one integration check).

A v5.3 brief also carries the story keys: `genre, release, max_length_s, register, outcome, proof_metric,
product_camera`, the nested `labels:` and `delivery:`, and the sections `## Today`, `## Already covered`,
`## Surfaces`, `## Never on screen` and `## Must show`. A brief that carries one of them is asked all of them
(`## Never on screen` is older than v5.3 and does not by itself make a brief a v5.3 one); a brief with none is
validated as on 5.2.6. What each key decides and what `brief.py` checks is in `story-structure.md` section 2. The
template also has `## Invented names`, one name a line. `brief.py` does not check that section; the release check
reads it, and a name on it that the media ledger holds no entry for is listed under what only the owner can
confirm (`public-release-check.md`). Four things to know here:

- **Where it plays and who may see it are two keys.** `destination` is still the place the film plays (booth,
  session, linkedin ...) and sets the aspect and the length range. `release` (`internal | customer | public`) is
  who may see it, and `--seed-film` writes it to `film.json` as `destination`.
- **Today, with a source.** `## Today` says how the work is done now, one line each: statement, source, date. The
  source is a link or a publication, or the words `customer-stated` or `hypothesis`; a line with no source or no
  date fails, and a hypothesis fails a brief whose `release` is `public`.
- **The outcome is the customer's.** `outcome` is one sentence that says what the customer gains, in their own
  terms, and `storyboard.py check` warns when the last narrated beat does not carry it. A measured time is proof
  and goes in `proof_metric`.
- **What the film labels on screen is decided here.** `labels:` has five answers: `synthetic_data`,
  `rebuilt_interface` and `close_small_print` take the tag text or `false`; `time_lapse` and `draft` take `true`
  or `false`. None has a default, and a brief with one unanswered is incomplete. `labels policy` then holds the
  scene to the answers (`claims-and-wording.md`).

`max_length_s` is a hard cap, tail included: `storyboard.py check --build` and the QA row `length cap` fail a
longer film, and `python tools/budget.py` says before any voice is made whether the script fits.

Protocol: ask only what the request did not answer — inference is not an answer; one field per message; the
recommended option first with its receipt; the two run-shape questions (storyboard? review with me or drive it?)
last and separately; one integration check for a consequence no single answer showed; a hand-off that shows
stated and inferred as two groups; a revision to the summary is not a confirmation. A "just build it" signal sets
`review: drive-it, storyboard: no` and the run still posts decisions with reasons and a sheet.
For delegated creative direction, fill unanswered creative fields as inferred choices instead of asking each one;
do not infer authorization or record those choices as requester answers.

A standing preference (`python tools/prefs.py list`) answers a field as if the requester had stated it; note it
under `## Stated` as `standing preference <id>`. After the seeds, `python tools/prefs.py apply --project .
--replace --write` adds the rules the brief does not answer → `standing-preferences.md`.

`brief.py BRIEF.md` validates (message ≤ 25 words, one sentence, outcome language — no identifiers, table or API
names, no "Welcome to / Introducing", no banned claim; aspect follows destination; the credit verbatim; on a v5.3
brief every story key, the `## Today` lines and the five label answers) and prints the gaps as questions.
`--summary` prints the two groups. `--seed-qa --write` adds `honesty_line` to `required_phrases`, `## Bans` + the
cliché list to `banned_phrases`, and the `brief/design/storyboard/hook_banned_tokens` keys. `--seed-claims --write`
starts `claims.json` with the honesty line; for a v5.3 brief the new file also carries `numbers`, `words` and
`not_claims`, which switch the four claims rows on. `--seed-film --write` (v5.3) writes the brief's answers into
`film.json` and nothing else: genre, register, product_camera, max_length_s, destination (from `release`), labels,
delivery, and `status: draft` when the file has no status. An answer that is missing or not valid is printed as
`HELD` and the command exits 1; no `labels` object is written until all five answers are there.

## 3. Pitch round — five tellings for an unformed ask

When the facts are formed but the telling is not ("make a video about this recording"), diverge once before the
brief. Internally answer four questions specifically: what the subject's own visual world looks like; what the
target emotion looks like as a frame (longing = empty space, urgency = compression, awe = one element too large
for the canvas); what the playback surface demands (a booth is glanced at from 2–4 m, a feed fights for its first
second); what every other video on this subject looks like (the anti-pattern). Then five concepts, one per path,
at least two unlikely ones, and a silhouette check (two concepts with the same bounding-box layout are one):

| Path | Acme example |
|---|---|
| the subject's world | *the ops lead's Monday* — the film stays with one person from her question to its answer, with the clock on the wall in view |
| the emotion | *the quiet minute* — the day of waiting compressed into one held frame |
| the audience, met or broken | *side by side* — the notebook and the chat on one screen, showing the same figure |
| the anti-pattern inverted | *the audit trail* — start from the answer and walk back to the data (no feature tour) |
| an unusual format | *a front page from next quarter* — the result as a headline, the demo as the story under it |

Present all five as three lines each (concept · visual world · how it opens) before recommending one; mixing is
a first-class answer; one round only. The pick lands under `## Intent`, the two rejected ones under `## Notes`.
A telling changes how the story is shown, not what it has to contain: whichever is picked still opens on the
problem, says how the work is done today, carries the four fields on every product beat and closes on the outcome
(section 4).

## 4. Value-first spine (checked by `storyboard.py check`)

1. The opener states the problem in the audience's own terms: what they wait for, lose or cannot do today. Table,
   function, API and feature names are banned from the first two beats (`qa.json hook_banned_tokens`; a verbatim
   voiced question is exempt). A number belongs there only when it is the stake ("the answer comes a day later"),
   never inventory ("23 files"). A line that opens "Welcome to" or "Introducing" fails the check.
2. The value claim lands by beat 2 (`type: value`); everything after is evidence. Two delete-tests on the beat
   list: delete every evidence beat — the value must still be stated; delete the value beats — if the film still
   works, it was a feature tour.
3. The storyboard is a proposal: echo line, frame table with a `why:` traced to the message (an untraceable beat
   is cut, not decorated), receipts on the beat order and the beat count, "approve or adjust".
4. Props point back to the source: the recording's own phrases, numbers and motifs. A prop that could appear
   unchanged in another product's film did not come from the source.
5. The shape comes from the brief's `genre` (walkthrough, proof, pitch, executive, social: `story-structure.md`
   section 3), not from a copywriting formula. The frontmatter's `arc:` line states the order of the beats in
   plain words.
6. Whatever the genre, the film says in one sourced sentence how the work is done today (`BRIEF.md ## Today`).
   Every recorded product beat states its problem, its capability, its proof and its result. The last narrated
   beat says what changed for the customer, in the customer's own terms (the brief's `outcome`). A measured time
   is proof: it is said where the answer appears, and it is not the close.
7. The length cap is hard. `python tools/budget.py` reads `vo_script.py` before any voice is made, says whether
   the script fits `max_length_s` with the tail, and lists what to cut first.

Rules 5 to 7 are the v5.3 story rules. `check` applies them when the brief carries a v5.3 key or `film.json` names
a genre, and applies the length cap whenever `max_length_s` is set.

## 5. The storyboard (`STORYBOARD.md`, `tools/storyboard.py`)

Frontmatter: `title, version, name, format, duration, message, audience, arc, mood, music, captions`. Then the
decisions written once: `## Video direction` (every beat inherits it), `## Decisions` (spine / hero prop, callback
pair, the one breather, tokens file, truthfulness line), `## Changes from vN`, `## Still open`, `## Locked`.

One beat per idea: `## Beat NN — Name (t0–t1, ~dur s)` in absolute seconds, then bullets —
`phase` (vo_script phase), `real: recorded|recreated|placeholder`, `clip` (recorded), `voice`, `vo` (verbatim, or
`silent`), `verbatim: yes` (the typed question), `screen` with **every rendered word in quotes**, `hero_prop`,
`callback: NN`, `motion` (VERB + ease + duration — SLAMS / SLIDES / DRAWS / COUNTS / TYPES / RISES / HOLDS …; an
element without a verb is not designed), **`start:` and `end:`** (the first and the last frame in one sentence each —
`end:` mandatory on recreated beats, it is the frame the next cut lands on; → `storyboard-start-end.md`), **`hold:`**
(recreated beats: the fraction after which only the background may move, 0.3–0.95, or `none (reason)` as a written
waiver; never on a footage match-cut; → `hold-doctrine.md`), `camera` (on a locked film, which highlight and which
scroll step lead the eye; on an `establish-push` film, establish → push → hold; → `product-camera.md`),
`push: [x, y, w, h]` (the framing of an `establish-push` shot in source px, drawn on the sheet), `act`, `seam` (one
direction rule for the whole film), `caption`, `constraint` (one explicit "no …"), `why`, `type`, `beat`,
`breather: yes` (exactly one), `sketch:` (an image for the sheet). `persuasion` is an optional free-text note on
what the beat does for the viewer (stakes, demonstration, evidence); `check` does not read it, and it is not a
place to plan a narration device.

The v5.3 story fields (`story-structure.md` section 4): every recorded product beat carries `problem`, `capability`,
`proof`, `result` and `surface` (a line of `BRIEF.md ## Surfaces`); a product beat that only continues an earlier
one says `continues: NN` and inherits them; `picture: real | 3d | product | card` says what the picture is made of;
`setup: <id>` on an early beat is answered by `payoff: <id>` on a later one; `vo: @script` takes the line from
`vo_script.py`, so the script is the one copy; `interactive: yes` and `chat: yes` mark a clicked beat and a chat
beat; `type: lockup` marks the final name card. `real: recreated` is still the tag of an authored beat. It is a
planning term: what the film labels on screen is the brief's `labels` decision.

`check` fails on: broken arithmetic (gaps, sums ≠ duration ± 10 %, > 10 % drift against
`vo/<name>_phases.json`), a phase without a beat or a beat without a phase, missing `why/constraint/screen/seam/vo`,
a recreated beat without a verb, a recreated beat without `end:` at `--build`, an END frame unapproved at `--build`
once `out/review/approvals.json` exists (`--require-approvals` / `--no-require-approvals`), a `hold:` outside
0.3–0.95 or on a footage match-cut, a recorded beat without a clip in `clips.json`, a placeholder at `--build` (unless
the brief allows it), a dangling or forward callback, zero or two breathers, a hero prop quoted differently, hook
vocabulary, a version/lock mismatch, and > 3.4 words/s in any beat. It warns on a missing `start:`, a missing `end:`
before the build, a two-sentence frame line, a recreated beat with no `hold:` line, pace outside 1.8–3.0 w/s, > 24
words, recreated beats outside 1.5–9 s, product beats outside 4–20 s, more than 4 on-screen strings at once, a
string > 9 words or a narration sentence on screen, lazy verbs (FLOATS/DRIFTS/BREATHES), and TTS spelling
(digits, %, $, 10x, 135+, abbreviations, domains — the voice rounds, the screen keeps the exact figure):

| Written | Say |
|---|---|
| 135+ | more than one hundred thirty five |
| $1.9T | nearly two trillion dollars |
| 99.999 % | ninety nine point nine percent |
| 10x | ten times |
| acme.com | acme dot com |
| API | no rule: test how the voice reads it and keep the spelling that was heard right in `pronunciation.json` (`voice-check.md`) |

A form listed under `pronunciation.json` `say` is not flagged, because the generator sends its spoken spelling. A
form that only `glossary.json` `spoken` lists is flagged with that spelling.

With the story rules on (v5.3, `story-structure.md` section 5), `check --build` also fails on: a recorded product
beat with no `problem:` or no `result:`, or with a placeholder in either; a `continues:` that names no earlier
recorded product beat; a `surface:` that is not a line of the brief's `## Surfaces` (or any `surface:` when the
brief has no such list), or a typed or clicked beat on a surface listed as show only; a `setup:` with no later
`payoff:`; a `vo:` line that differs from the `vo_script.py` text of its phase in any word, or `vo: @script` with
no such phase; a plan, or a measured narration, that ends past `max_length_s` with the tail; and a `max_length_s`
in `film.json` that is not a positive number. Before `--build` each of these is a warning that says
"(fails at --build)". It warns when the last narrated beat before the lock-up carries fewer than half of the
content words of the brief's `outcome`, when cards and chat fill more than a third of a story film, when an item
of `## Must show` maps to no recorded beat, when a product beat lacks `capability:`, `proof:` or `surface:`, and
when a `payoff:` has no earlier `setup:`. A plan whose script is not written yet gets one warning in place of one
for every beat.

`sheet` writes the review page: header (title, version, dek = message, format · planned/actual length · beats ·
arc, the Changes / Still open / Locked notes), a three-column grid of 16:9 cells (`id="frame-NN"`, sizes in cqw so it
scales like the build) grouped under act bars, each cell drawing the beat's quoted words in the design tokens
(fit-to-measure: ≤ 3 words h1, 4–6 h2, 7+ h3), a REAL / RECREATED / PLACEHOLDER badge (a badge of the review
sheet, never of the film), the 83 % keep-out guide, the establish → push frame for a recorded beat that gives
`push:`, the label row `NN · NAME` / `phase · t0–t1`, a bold lead on what moves first, the START / END sentences,
on a v5.3 project each product beat's problem and result under its frame, seam and caption chips; two closing
cells (seam map, tokens). No scripts,
no external assets; opens from `file://`. `--mobile` lays the same sheet out for a phone: one column under 480 px,
larger type, a tap on a frame zooms it edge to edge (CSS focus, still no scripts) — every comment made there is a
free change. `--truth` pulls a frame per beat midpoint from the finished film and re-reads durations from the
clock. The sheet is generated, never hand-edited — it is not a second source of timing truth.

## 6. Direction block, design spec and the text gate

**Two-colour discipline** for recreated layers: one ground + one ink; emphasis by inversion, scale or density,
never a third hue; the brand accent only on the single focal element (15–25 % as atmosphere, never under 10 %).
**Reveal model**: a beat opens on the one thing the voice names first; each further piece lands on the word that
names it, spread over the back ~50 % of the beat, never all in the first ~25 % (the slideshow). **Holds**: a
held read beats bad motion; an element that has arrived stays put, and continuing motion belongs to content that
is really changing (a count, a stream, a scroll; `motion-doctrine.md` Part 5); no breathing loops, glow drift or
back-half pushes (the screensaver); exactly one breather per film. **Keep-out**: nothing authored in the bottom 17 %
except the credit. **Type** (1280×720 stage, ×1.5 at 1080p): headlines ≥ 40, body ≥ 18, labels ≥ 16 stage px
(24 px at 1080p — the one legibility floor; `design.md → scale` carries the same numbers, and `text_gate` warns
on authored type under `scale.justify_below`);
in-feed ×1.5 again; display tracking −0.03…−0.05 em; light-on-dark body weight 350, line-height +0.05–0.1;
tabular-nums where digits stack; a 5–7-word line gets 2–2.5 s; 3 s on screen must read in 2. **Pace**: ~2.5 words/s
(15 s ≈ 37 words, 30 s ≈ 75, 60 s ≈ 150); 1–2 sentences, 6–20 words per beat; on-screen text is a hero word, a stat,
a one-word emphasis — never a narration sentence (captions already print it). How the sentences themselves are
written is in `narration-writing.md`. **Numbers**: never invented — render "— figure —" until the script and the
screen supply them. On a v5.3 project every number and every absolute word the film speaks, captions or draws is
listed in `claims.json` with a source, and `python tools/wording_sheet.py` lists what is missing before a long
render (`claims-and-wording.md`).

`design.md` (frontmatter normative: `colors`, `type`, `fonts`, `scale`, `radii`, `borders`, `shadows`, `eases`,
`motion`, `keepout`, `bans`; prose = judgement) fixes the identity once per demo; tokens come from a capture of the
real product, never from memory. `gates/text_gate.py` (five gates, auto-loaded by `qa_film.py`; it runs in the
full profile, in `--profile picture` and in `--profile words`):

| Gate | FAIL | WARN | Skips when |
|---|---|---|---|
| text budget | a rendered string ≥ 8 words that is also spoken verbatim (double-print); a string listed under qa.json `text.exempt` is not read | any rendered string > 9 words | — |
| narration pace | any phase > 3.4 w/s; a phase written without spaces between words: > 9.0 spoken characters a second (v5.3; a warning on a film with no v5.3 key) | outside 1.8–3.0 w/s; > 24 words; outside 4.0–7.5 characters a second | no phases.json / vo_script.py |
| brief message | < 60 % of the message's content words in narration + authored text; honesty line not spoken | — | no BRIEF.md |
| design tokens | a hex/rgb(a) literal off the palette; an undeclared font-family | radii/shadows off spec; type under `scale.justify_below` | no design.md |
| lazy defaults | rows listed in `qa.json css_fail` | gradient ground, gradient text, pure #000/#fff, > 2 left stripes, banned fonts, bouncy eases, clock-driven drift, opacity < 10 %, type < 11 stage px (`qa.json stage_min_px`: 16 px at 1080p) | — |

Only authored CSS/JS is scanned — product footage keeps its own palette and is never graded here. Two notes on
`text budget`. Since v5.3, in an authored `.json` file (`scenes/captions.json`) a key that starts with an
underscore, such as `_doc`, is a note: the row reads neither the key nor its value. And qa.json `text.exempt`
lists strings the row does not read. The sample lists one, the question its opening card types: it is typed
input, the same words the product is asked later, and not a caption of the narration. The reason stands in a
`_note` beside the list.

## 7. Worked example (fictional)

`templates/` carries one coherent Acme set about one question: which regions missed their delivery target last
week. The brief answers the v5.3 story keys: `genre: proof`, `release: internal`, `max_length_s: 60`,
`register: product`, `product_camera: locked`, the outcome "On Monday morning the operations lead has the answer
before the first meeting.", one `customer-stated` line under `## Today`, two surfaces (the chat, interactive; the
notebook, show only) and the five label answers. Beside it are a seven-beat storyboard whose hero prop is the
typed question, and the two-colour design spec. `python tools/storyboard.py
--selftest`, `python tools/brief.py --selftest`, `python tools/budget.py --selftest` and `python gates/text_gate.py
--selftest` exercise all of it on synthetic clocks — no render.
