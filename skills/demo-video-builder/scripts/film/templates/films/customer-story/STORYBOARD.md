---
title: <working title: what changed for the team, in plain words>
version: 1                      # == number of "## Changes from" blocks + 1 (tools/storyboard.py check)
name: film                      # film.json "name" / vo_script SCENES key → vo/film_phases.json is the clock
format: 1920x1080
duration: 120s                  # customer story: 90–150 s; the beats below must sum to it (± 10 %); film.json max_length_s 150 is the hard cap
message: "<what changed for the team, in one sentence they would say themselves>"
audience: <the customer's peers — the people who recognise the Monday>
arc: Story — the customer → the situation → the turn → the work → the question → the answer → what changed → the team today → the outcome
mood: calm, warm, exact
music: bed                      # the bed breathes −3 dB at every cut; no swell, no riser in a story
captions: yes                   # ink lane; it shows one line, the analyst's in 08, on a blank band of that screen; no other line is burned in
template: customer-story        # templates/films/customer-story — grammar, seams, caption style and skin pre-wired
---

<!-- Customer-story skeleton (templates/films/customer-story). Everything is FICTIONAL (Acme, synthetic data).
     Replace every <…> and keep the shape. Nine beats; real beats 12–20 s on the whole recorded screen, no zoom.
     Heading = "## Beat NN — Name (t0–t1, ~dur s)" in absolute seconds; the sum is checked against duration.
     Quote EVERY word that renders on screen. Figures: "— figure —" until claims.json supplies the number.
     v5.3 (references/story-structure.md): a recorded product beat carries problem: / capability: / proof: / result: and
     surface: (a line of BRIEF.md ## Surfaces); a beat that only continues an earlier product beat says continues: NN;
     setup: <id> on an early beat needs payoff: <id> on a later one; "vo: @script" takes the line from vo_script.py.
     check --build fails while a problem: or result: still holds its <…>.
     Narration (references/narration-writing.md): every vo: bullet is an example line in quotes, then a <…> note that
     says what the line has to do. The nine examples tell one fictional Acme story and pass `python narration_lint.py`
     in this template's register (product) with no waiver. Write your own line between the quotes, word for word as
     vo_script.py has it, and delete the note (or write "vo: @script"). While a note is there the check reads the beat
     as a plan: it does not compare the line with vo_script.py before --build, and it does not ask the close for the
     outcome. Delete every note before the narration is made: once vo/film_phases.json exists the check counts the
     words of a note as spoken, and a beat that then reads faster than 3.4 words a second fails. The times are a plan
     too: once the narration exists, set each heading to its measured phase. -->

## Video direction
- palette: the skin (skins/paper.json): warm paper ground, serif display, one oxblood accent per beat, ink captions; `python tools/skin_apply.py skins/paper.json`
- light ground: the head fade opens from the paper (the skin's black token = paper), never from a dark flash
- motion profile: calm — entries 0.6 s power4.out, exits 0.45 s sine.in, stagger 0.08 s per item (≤ 0.5 s), hold ≥ 2.5 s, no rack focus; this is the recreated layer's profile, the product shots do not move
- real footage is sacred: every product beat shows the whole recorded screen at its own size (film.json product_camera: locked): no push, no drift, no staged window; a marker highlight on the product's own words and the page's own scroll lead the eye; masks are small soft blurs; nothing recolours product pixels
- seam rule: every join is a 0.5 s dissolve (each card meets a product screen; the work gives way to the question on a change of surface); no join scales or moves the product screen; no shader seams in a story
- comparisons: both halves of a wipe or split are real stills, pixel-exact; charts show only claims.json values; nothing derived
- keep-out: nothing authored below 83 % of the height except the caption lane and the creator credit
- never invent figures: every spoken number is a claim in claims.json and is visible on screen when it is spoken

## Decisions
- spine (hero prop): the question "<the question the team asks every week, word for word>" — spoken in 05, typed in 05, answered in 06
- setup and payoff: 02 sets up what the old way costs (setup: the-day-it-cost); 07 pays it off with the before and the after
- outcome: "<BRIEF.md outcome, word for word>" — said in 09, the last narrated beat
- today: 02 says how the work is done now, in the words of BRIEF.md ## Today, and shows what the old tool already does well
- breather: 09 — the closing card is the one deliberately still read
- captions: a line that the screen itself spells out is not captioned as well, and a caption lies on a blank part of a recorded screen or is not burned in: 02 and 04 burn in none, because the page scrolls under the lane; 05 burns in none, because the typed question is its own caption; 06 burns in none, because the product screen shows the answer the voice reads; the lane shows the analyst's line in 08, where the screen holds still and is blank under the lane, and nothing else
- tokens: skins/paper.json (design.md tokens are rewritten from it by tools/skin_apply.py)
- truthfulness line: "<Acme> is fictional, and so is its data." — spoken in 01 and shown as the title-card caption

## Still open
- <does the lower third on 04 need the person's role, or is the first-person voice enough?>

## Locked
- the nine-beat story shape, the calm profile, no shader seams

## Beat 01 — Open on the customer (0.0–9.0, ~9.0 s)
- phase: open
- act: THE CUSTOMER
- real: recreated
- voice: narrator
- vo: "On Monday mornings the operations team at Acme reviews last week's deliveries. Acme is fictional, and so is its data." <example: who they are and the Monday they recognise, then the honesty line>
- screen: title card on the paper ground: "<the film's title>" then a short accent rule; caption "Fictional company · synthetic data"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- hero_prop: —
- motion: TYPO.centerBuild BUILDS the line 0.6 s power4.out landing on wt(open, "<first stressed word>"); the rule DRAWS 0.5 s; caption FADES in 0.4 s on "fictional"
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static (recreated layer)
- seam: dissolve 0.5 s → 02 (the card fades out over the whole product screen)
- caption: "Fictional company · synthetic data"
- constraint: no logo unless the skin's logo slot is set; no third line; nothing else moves
- why: the viewer meets a person before a product
- type: hook
- persuasion: recognition
- beat: tension

## Beat 02 — The situation (9.0–22.0, ~13.0 s)
- phase: before
- act: THE CUSTOMER
- real: recorded
- clip: before
- surface: <the old tool's screen, as listed in BRIEF.md ## Surfaces (show only)>
- voice: analyst
- vo: "Each Monday the operations lead asks me which regions missed their on-time delivery target. My notebook already counts the late deliveries by region, but the answer reaches her a day later." <example, first person: how the question is answered today, in the words of the brief's Today section, what the old tool already does well and what the wait costs>
- screen: the whole recorded screen of the old way (a notebook, a spreadsheet, a ticket queue); the page scrolls; a marker highlight on the output row
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen; the page's own scroll 1.2 s on "<scroll word>"; a marker highlight on the output row on wt(before, "<figure word>"); hold ≥ 2.5 s
- seam: dissolve 0.5 s → 03, ending on "<first word of the turn>"
- caption: lower third "<ROLE> — <one line>" on a blank part of the screen — lane: drop (the old tool's page scrolls under the lane, so a caption plate would lie on its rows; the line is in out/caption_groups.json for a caption file with every line)
- constraint: no repainted code; no masked output; no zoom; nothing that belittles the old tool
- why: evidence of the cost, on real pixels
- type: value
- setup: the-day-it-cost
- problem: <what the team cannot do today, and what it costs them>
- capability: <what the existing tool already does well (BRIEF.md ## Already covered)>
- proof: <what on the recorded screen shows the cost>
- result: <the viewer has seen how the work is done today, and that part of it already works>
- persuasion: demonstration
- beat: recognition

## Beat 03 — The turn (22.0–30.0, ~8.0 s)
- phase: turn
- act: THE TURN
- real: recreated
- voice: narrator
- vo: "The team decided to ask that question where the notebook's data already is, in Acme Console." <example: the decision the team made, in one sentence>
- screen: one line on the paper: "<the decision, in the team's words>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: TYPO.swap SWAPS "<old word>" for "<new word>" 0.6 s power4.out on wt(turn, "<new word>"); then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 04, ending on the first word of the work phase
- caption: none (the line is on screen)
- constraint: one swap; no second device
- why: the hinge of the story stated plainly
- type: value
- persuasion: the decision, said once
- beat: anticipation

## Beat 04 — The work, where it lives (30.0–50.0, ~20.0 s)
- phase: work
- act: THE WORK
- chapter: The work, where it lives
- real: recorded
- clip: work
- surface: <the surface from BRIEF.md ## Surfaces where the analyst builds>
- voice: analyst
- vo: "This is my notebook in Acme Console. It loads last week's orders and filters the late deliveries. In the last part it counts them by region, and three regions are over target. Those figures sit in governed tables, so the rest of the team can ask about them too." <example, first person: what the notebook, pipeline or model does, in the order the screen shows it>
- screen: the whole recorded screen; the page scrolls to each part on its spoken word; a marker highlight on the result
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen; the page's own scroll 1.2 s on "<part two word>" and 1.2 s on "<part three word>"; a marker highlight on the result on its spoken word; hold ≥ 2.5 s
- seam: dissolve 0.5 s → 05, ending on "<first word of the question>" (a change of surface)
- caption: lower third "<ROLE> — <one line>" on a blank part of the screen — lane: drop (the page scrolls to each part under the lane, so a caption plate would lie on the product's own rows; the line is in out/caption_groups.json for a caption file with every line)
- constraint: no repainted code; no zoom; identifiers masked with small soft blurs only
- why: the day of work the question used to cost, shown as it is
- type: evidence
- problem: <what the analyst had to do by hand, every week>
- capability: <the one capability this beat shows>
- proof: <what on the recorded screen proves it>
- result: <what the screen shows to be true when the beat ends>
- persuasion: demonstration
- beat: recognition

## Beat 05 — The question anyone can ask (50.0–68.0, ~18.0 s)
- phase: ask
- act: THE QUESTION
- chapter: The question anyone can ask
- real: recorded
- clip: q
- surface: <the surface from BRIEF.md ## Surfaces where the end user asks>
- voice: lead
- vo: "Which regions missed their on-time delivery target last week?" <example: the hero question, exactly as typed on screen>
- verbatim: yes
- screen: the whole recorded screen with the composer; the typed line uncovered word by word as it is spoken
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- hero_prop: "<the hero question>"
- camera: locked: the whole recorded screen for the whole beat, no push; hold ≥ 2.5 s after the last typed word
- seam: hand-off (one take, no cut) → 06 real send frames
- caption: none — lane: drop (the typed question is the caption)
- constraint: the scene types nothing — the typed line is the recording's own pixels, uncovered as the words are spoken, and the lane draws its caret at the edge of the plate; no paraphrase — the spoken words are the typed words; no zoom
- why: the hero prop — the same question, asked where the work is
- type: evidence
- problem: <who could not ask this question before, and why>
- capability: <the one capability this beat shows>
- proof: <the typed question and, in 06, the answer on the recorded screen>
- result: <what the screen shows to be true when the answer has landed in 06>
- persuasion: demonstration
- beat: anticipation

## Beat 06 — The answer, traced (68.0–86.0, ~18.0 s)
- phase: answer
- act: THE QUESTION
- real: recorded
- clip: send
- continues: 05
- voice: assistant
- vo: "Three regions missed their on-time delivery target last week. They are West, North and Central. Across the company, four hundred twelve orders arrived late. These figures come from the same tables as the analyst's notebook." <example: the answer in the product's own words, in short sentences with verbs, with the figure the change beat repeats>
- screen: the real send frames play on the whole recorded screen; a marker underline on the spoken figure, on its word; nothing else is drawn on the product
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- hero_prop: "<the hero question>"
- callback: 05
- camera: locked: the whole recorded screen; the underline lands on wt(answer, "<figure word>") and holds ≥ 2.5 s
- seam: dissolve 0.5 s → 07, ending on "<first word of the change>"
- caption: none — lane: drop (the product screen shows the answer the voice reads and an underline marks its figure; a caption there would say the same words again, over the product's own text)
- constraint: the mark sits on the product's own figure, which is a claim in claims.json; no invented figure
- why: the proof that the question now takes a minute on data the team already trusts
- type: proof
- persuasion: demonstration + trust
- beat: relief

## Beat 07 — What changed (86.0–95.0, ~9.0 s)
- phase: change
- act: WHAT CHANGED
- chapter: What changed
- real: recreated
- voice: narrator
- vo: "This question used to take a day. In the recorded run it took under a minute, and the three regions match the notebook." <example: before and after, the baseline first and the result last, with what the result was measured on>
- screen: COMPARE.wipe of two real stills "Before" / "After"; two tiles "— figure —" / "— figure —" with their labels under them
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: COMPARE.wipe WIPES left to right 0.9 s sine-in-out on wt(change, "<after word>"); BL2.countUp COUNTS both tiles and LANDS each on its spoken figure with the 1.07 pulse
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 08, ending on the first word of the today phase (the product screen arrives whole and still)
- caption: none (the figures are the caption)
- constraint: both halves real and pixel-exact; both figures are claims; no third tile
- why: the change made visible without a single invented number
- type: proof
- payoff: the-day-it-cost
- persuasion: evidence
- beat: resolve

## Beat 08 — The team today (95.0–112.0, ~17.0 s)
- phase: today
- act: TODAY
- real: recorded
- clip: today
- surface: <the surface from BRIEF.md ## Surfaces the team opens first>
- voice: analyst
- vo: "On Mondays the question no longer waits for me. I keep the notebook current, because the answer reads its tables. The day I used to lose to that question goes to the regions that are behind." <example, first person: what Monday looks like now>
- screen: the whole recorded screen of the new routine (the morning review, the shared answer); a marker highlight on the thing the team reads first
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen; a marker highlight on the first read on wt(today, "<its word>"); hold ≥ 2.5 s
- seam: dissolve 0.5 s → 09, ending on "<first word of the close>"
- caption: lane, ink — no screen spells this line out, so it is burned in where this screen is blank under the lane: <where the blank band is; the lane takes at most the middle four fifths of the width, between 75 % and 90 % of the height>; lower third "<ROLE> — <one line>" on a blank part of the screen too, with its rectangle passed to the lane so that the lane rises above it while it is up, and the screen is blank that high as well; on a screen with no blank band this line reads none — lane: drop, with the reason, and scenes/captions.json drops today
- constraint: no zoom; no highlight that is not on the product's own pixels
- why: the story ends in the customer's own routine, not in a slogan
- type: evidence
- problem: <what the Monday routine could not do before the change>
- capability: <the one capability this beat shows>
- proof: <what on the recorded screen proves it>
- result: <what the team's routine looks like now, on the screen they open first>
- persuasion: demonstration
- beat: relief

## Beat 09 — Close (112.0–120.0, ~8.0 s)
- phase: close
- act: CLOSE
- real: recreated
- voice: narrator
- vo: "Now the operations lead walks into the Monday review knowing which regions missed their on-time delivery target." <example: the outcome in the team's own terms, as the brief states it, said as what they can now do>
- screen: closing card: the outcome's figure "— figure —" with its label "<what the figure is, in the team's words>"; then nothing moves while the credit lands
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- callback: 01
- breather: yes
- motion: the line RISES 12 px 0.6 s power4.out on its first spoken word; TYPO.lockup DRAWS the rule 0.5 s; then the card HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: end — the creator credit, when the brief keeps it, is stamped by build_film.py in the footer
- caption: none
- constraint: bottom 120 px free for the credit; no scale creep; no glow
- why: the film ends on what the team gains; the still read is where the credit lands
- type: close
- beat: resolve
