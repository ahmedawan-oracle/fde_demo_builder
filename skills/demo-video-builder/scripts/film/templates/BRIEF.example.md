---
# BRIEF.example.md — the intake brief a /new-film run writes BEFORE any pixel. Copy to <project>/BRIEF.md.
# One key per confirmed field. tools/brief.py validates it, prints the gaps as questions and seeds qa.json, claims.json
# and film.json (--seed-qa, --seed-claims, --seed-film). Everything here is FICTIONAL (Acme, synthetic data).
name: film                              # film.json "name" and the vo_script SCENES key
version: 1
message: "A question that took a day now has its answer before the first meeting on Monday, from data the team already trusts."
audience: "operations leads and the analysts who serve them"
genre: proof                            # walkthrough | proof | pitch | executive | social (references/story-structure.md)
destination: booth                      # where it plays: booth | session | linkedin | youtube | vertical | internal
release: internal                       # who may see it: internal | customer | public (film.json calls this "destination")
aspect: 1920x1080                       # derived from destination (booth/session/youtube → 1920x1080; linkedin → 1080x1080 or 1920x1080; vertical → 1080x1920)
length_s: 50                            # target; booth trailers run 30–45 s, booth loops 60–180 s
max_length_s: 60                        # the hard cap: the storyboard check, tools/budget.py and the length gate refuse a longer film
register: product                       # boardroom | product | showreel: how much motion this audience accepts
angle: "one Monday, two people, one question"
outcome: "On Monday morning the operations lead has the answer before the first meeting."
proof_metric: "three regions over target: the figure on the answer card equals the notebook's own output row, in one recorded take"
narration: restructured                 # verbatim (the recording's own words) | restructured (rewritten around the message)
voices: 4                               # narrator + persona voices + the product's own voice
honesty_line: "Acme is a fictional company, and its data is synthetic."
product_camera: locked                  # locked (the whole recorded screen; highlights and the page's own scroll lead the eye) | establish-push
labels:                                 # what the film labels on screen: five answers, none of them a default
  synthetic_data: "fictional · synthetic data"            # the tag text | false
  rebuilt_interface: false              # the tag text | false; the reason is under Notes, and a public film gets a tag
  time_lapse: false                     # true | false; no wait is shortened in this film
  draft: false                          # true | false; only its makers see this film before approval
  close_small_print: false              # the text | false
delivery:
  dir: "../deliveries"                  # the one folder the approved film is moved to
  title: "Acme Monday Film"             # the clean file title: no version, no DRAFT
review: with-me                         # with-me (plan → sketch → build → final look, ask at each) | drive-it (post decisions, keep going)
storyboard: yes                         # yes → STORYBOARD.md + storyboard.html pass before any render
placeholders: no                        # may a placeholder beat ship? no = tools/storyboard.py check --build fails on one
credit: "Crafted with FDE Demo Builder · by Ahmed Awan"   # default; use none with film.json creator_credit=false when omission is requested
---

## Intent
Show an operations lead that the Monday question, which waits a day for its answer, can be asked where the work
is and answered from the data the analysts already trust. Calm, exact, unhurried — closer to a well-run handover
than a launch. The chosen telling: *one Monday, two people, one question* (rejected: "the agent's night
shift", "the audit trail" — see Notes).

## Stated
<!-- facts the requester gave, one per line: field — value — where it was said -->
- message — "a question that took a day, answered before the first meeting on Monday" — the request ("Mondays cost us a day")
- audience — operations leads + their analysts — the request
- genre — proof — "show the answer and the row of the notebook it comes from, nothing else"
- destination — booth loop at the event — the request
- release — internal — "this one is for our own review first"
- max_length_s — 60 — "the booth slot is one minute"
- outcome — the lead has the answer before the first meeting on Monday — "the lead should walk in already knowing"
- labels.synthetic_data — fictional · synthetic data — "say that the data is made up, on screen, from the first picture"
- labels.rebuilt_interface — false — "no tag on the old-way card; list it in the delivery notes"
- labels.time_lapse — false — "let the wait for the answer play as it was recorded"
- labels.draft — false — "no Draft mark on the picture; the file name says DRAFT until we approve it"
- labels.close_small_print — false — "no legal line on the end card"
- honesty_line — Acme is a fictional company and its data is synthetic — team policy, restated by the requester
- review — with me — "show me the plan first"

## Inferred
<!-- defaults we chose, each with its receipt; this is where corrections live -->
- aspect 1920x1080 — derived from destination: booth
- length_s 50 — seven beats and 120 words at the voices' measured 2.2 to 2.9 words a second; the plan ends at 50.8 s and the tail adds 3.6 s, under the stated cap of 60 s (tools/budget.py shows the headroom before the first take); the sample recording is 16 s of usable screen
- register product — an operations audience: cuts and quiet highlights, nothing over the console
- proof_metric — the one figure the recording shows twice: in the notebook output and on the answer card
- narration restructured — the recording's own narration names tables and functions in the hook (honesty audit)
- voices 4 — narrator, analyst, operations lead, the product's own voice
- product_camera locked — the scaffold default: the whole recorded screen, no zoom
- delivery.dir ../deliveries — one folder beside the project, so one copy of the film exists
- delivery.title Acme Monday Film — what the team calls it
- storyboard yes — more than two beats
- placeholders no — the capture covers every beat

## Must-haves
- the on-screen question spoken verbatim and typed word for word (hero prop)
- every product beat shows the whole recorded screen at its own size: no zoom; highlights and the page's own scroll lead the eye
- the truthfulness line spoken once, over the title card; the data tag on screen from the first beat
- the last narrated beat states the outcome in the operations lead's terms
- the default credit on the end screen, unless omission is explicitly requested

## Today
<!-- how the work is done now, one line each: statement — source — date. The source is a link or a publication, or the words customer-stated or hypothesis. -->
- The Monday question goes to an analyst and the answer comes back the next day — customer-stated (the request: "Mondays cost us a day") — 2026-09-28

## Already covered
<!-- what the existing systems and people already do well: the film concedes these and claims only the gap that is left -->
- the analyst's notebook already computes the late deliveries by region, and its figure is right
- the weekly report already carries the same figure, one day later

## Surfaces
<!-- the product surfaces a beat may be recorded on, one line each: name — who works there — interactive | show only -->
- Acme Console chat — where the operations lead asks — interactive
- Acme Console notebook — where the analyst builds — show only

## Never on screen
<!-- one term per line: customer, colleague and workspace names the recording may show. The leak gate and the name scan read this list. -->
<!-- The sample recording is synthetic (make_sample_recording.py) and shows no real name. One fictional term that it never shows is listed, so
     the name scan has something to look for. A real film lists every such name before recording. -->
- Acme Air

## Invented names
<!-- one name per line: organisations, codes and products the film makes up. Each is checked against a company register and the web before data
     and recordings carry it: python tools/ledger.py name "<name>" --register "..." --result clear|match --checked-by NAME -->
- Acme

## Must show
<!-- the named things the film must show working, one line each; each needs a recorded beat, and PROOFMAP.md records where -->
- the question typed word for word in the chat
- the answer with its figure
- the notebook's output row

## Deferred asks
- a burned-in caption over the notebook (its lane would lie on the page's own rows; the line is kept for a sidecar)
- a music bed (after the first mix; booth may run silent)
- a LinkedIn cut-down (after the booth version ships)

## Assets
- recording.mp4 — the Acme Console capture from make_sample_recording.py; the only source of product pixels
- SHOTLOG.md — parked / scrolling / typing map with the leaks to mask

## Bans
<!-- phrases this film must not say or show, one per line, ON TOP of the standard list (tools/brief.py BANNED_DEFAULT, the same eleven qa.example.json ships). tools/brief.py --seed-qa appends them to qa.json banned_phrases. -->
- single source of truth
- self-service

## Notes
- Integration check: a 50 s film with four voices leaves under a second between speakers — keep the gap at 0.45 s. The
  opening card names the operations lead and then the analyst, and each then speaks in the first person, so no label
  sits over the console; the one longer gap is the send, which plays at the speed it was recorded before the answer is
  read.
- Label decision: beats 01 and 02 share a rebuilt chat card that shows the old way. It carries the data tag, which is
  on screen from the first beat, and no tag of its own: the film is internal, and the delivery notes list the card as
  rebuilt. The title card carries no second data tag, because the narrator says the same there. A public cut answers
  labels.rebuilt_interface with a tag text.
- Captions: the lane is burned in for one line, the narrator's second sentence over the opening card (how the
  question is answered today): no screen spells that line out, and the dark ground under the card is blank. Every
  other line has its words on the screen already (the question the opening card types under its kicker, the title
  card, the typed question, the answer card, the closing card) or is spoken over a screen with no blank part for the
  lane (the notebook, which fills its band and scrolls under it).
- Opening card: it types the question the product is asked later, word for word, because the title card calls it the
  same question. qa.json lists that string under text.exempt: the QA row `text budget` reads a narration line that is
  also written on a card as printed twice, and here the line is spoken over the product's own typed question, which
  no caption repeats.
- Release: internal while this is a rehearsal film. A real booth film is public: answer release: public, record the
  voices' licence for public use in the media ledger, and answer the label question again.
- Rejected tellings: "the agent's night shift" (no overnight run in the capture), "the audit trail" (the
  capture never shows lineage).
- Render stays gated: the sketch pass is the default stop; build only after "## Locked" in STORYBOARD.md.
