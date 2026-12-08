---
title: <working title: the question the film answers, in plain words>
version: 1                      # == number of "## Changes from" blocks + 1 (tools/storyboard.py check)
name: film                      # film.json "name" / vo_script SCENES key → vo/film_phases.json is the clock
format: 1920x1080
duration: 36s                   # booth trailer: 30–45 s; the beats below must sum to it (± 10 %); film.json max_length_s 45 is the hard cap
message: "<the one claim: what the customer can now do, as they would say it>"
audience: people walking past a screen with the sound off, then on
arc: Trailer — the problem in one line → title → the product, whole screen → the answer lands → the measured result → the outcome
mood: quick, exact, one accent
music: bed                      # film.json "bed" — the bed breathes −3 dB at every cut and swells under the riser
captions: yes                   # the lane shows the closing line only (kinetic); every other line has its words or its figure on screen; nothing authored below 83 % of the height
template: booth-trailer         # templates/films/booth-trailer — grammar, seams, caption style and skin pre-wired
---

<!-- Booth-trailer skeleton (templates/films/booth-trailer). Everything is FICTIONAL (Acme, synthetic data).
     Replace every <…> and keep the shape: the fields are the template's grammar, the words are yours.
     Heading = "## Beat NN — Name (t0–t1, ~dur s)" in absolute seconds; the sum is checked against duration.
     Quote EVERY word that renders on screen. Figures: "— figure —" until claims.json supplies the number.
     v5.3 (references/story-structure.md): a recorded product beat carries problem: / capability: / proof: / result: and
     surface: (a line of BRIEF.md ## Surfaces); a beat that only continues an earlier product beat says continues: NN;
     setup: <id> on an early beat needs payoff: <id> on a later one; "vo: @script" takes the line from vo_script.py.
     check --build fails while a problem: or result: still holds its <…>.
     Narration (references/narration-writing.md): every vo: bullet is an example line in quotes, then a <…> note that
     says what the line has to do. The six examples tell one fictional Acme story and pass `python narration_lint.py`
     in this template's register (showreel) with no waiver. Write your own line between the quotes, word for word as
     vo_script.py has it, and delete the note (or write "vo: @script"). While a note is there the check reads the beat
     as a plan: it does not compare the line with vo_script.py before --build, and it does not ask the close for the
     outcome. Delete every note before the narration is made: once vo/film_phases.json exists the check counts the
     words of a note as spoken, and a beat that then reads faster than 3.4 words a second fails. The times are a plan
     too: once the narration exists, set each heading to its measured phase. -->

## Video direction
- palette: the skin (skins/ember.json): warm near-black ground, one ember accent per beat, keynote captions; `python tools/skin_apply.py skins/ember.json`
- motion profile: high — entries 0.25 s expo.out, exits 0.20 s power3.in, stagger 0.04 s per item (≤ 0.4 s), hold ≥ 1.5 s; this is the recreated layer's profile, the product shots do not move
- scarcity: one `gl` accent seam (into the proof card), one slam, one hero element per beat, bloom on the proof card only
- real footage is sacred: every product beat shows the whole recorded screen at its own size (film.json product_camera: locked): no push, no drift; a marker highlight on the product's own words and the page's own scroll lead the eye; masks are small soft blurs; nothing recolours product pixels
- seam rule: no join scales or moves the product screen: a dissolve brings it in from the title card, a plain cut joins the two product shots of one surface; card to card rides the leftward current (exits travel left, entries arrive from the right)
- keep-out: nothing authored below 83 % of the height except the caption lane and the creator credit
- never invent figures: every spoken number is a claim in claims.json and is visible on screen when it is spoken

## Decisions
- spine (hero prop): the question "<the question the product answers, word for word>" — spoken in 03, typed in 03, answered in 04
- setup and payoff: 01 sets up the cost of the question (setup: the-cost); 05 pays it off with the measured result
- outcome: "<BRIEF.md outcome, word for word>" — said in 06, the last narrated beat
- breather: 06 — the lockup is the one deliberately still read
- captions: a line that the screen itself spells out is not captioned as well, and a caption lies on a blank part of a product screen or is not burned in: 03 burns in none, because the typed question is its own caption; 04 burns in none, because the product screen shows the answer the voice reads and a marker draws across its figure; the lane shows the closing line, 06, on the empty band under the lockup, and nothing else
- tokens: skins/ember.json (design.md tokens are rewritten from it by tools/skin_apply.py)
- truthfulness line: "<Acme> is fictional, and so is its data." — spoken in 02 and shown as the title-card caption

## Still open
- <the first thing the author still has to decide>

## Locked
- the six-beat trailer shape and the single gl accent into the proof card

## Beat 01 — Cold open (0.0–5.0, ~5.0 s)
- phase: hook
- act: OPEN
- real: recreated
- voice: narrator
- vo: "At Acme, the operations lead waits a day to learn which regions delivered late." <example: the customer's problem as one plain statement, with the one figure that says what it costs>
- screen: "<the problem in the customer's words>" built word by word on the dark ground; the figure "— figure —" counts up and lands on its spoken word
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- hero_prop: —
- motion: TYPO.centerBuild BUILDS the line word by word 0.25 s per word expo.out, first motion at 0.15 s; BL2.countUp LANDS on wt(hook, "<figure word>") with the 1.07 pulse; nothing else moves
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static (recreated layer)
- seam: cut → 02, leftward (cut-the-curve)
- caption: none (the words are already on screen)
- constraint: one accent element (the figure); no glow drift; no second line before the figure lands
- why: a passer-by decides in four seconds — the problem and its cost, nothing about the product yet
- type: hook
- setup: the-cost
- persuasion: stakes (what the question costs today)
- beat: tension

## Beat 02 — Title + honesty (5.0–9.0, ~4.0 s)
- phase: title
- act: OPEN
- real: recreated
- voice: narrator
- vo: "Acme is fictional, and so is its data." <example: the honesty line, and one clause on what the film shows when the beat has room for it>
- screen: title "<the film's title>" as a shard title; caption "Fictional company · synthetic data"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: T3D.shardTitle FLIES the panes in from depth 0.6 s expo.out, SETTLES, HOLDS 2 s; caption FADES in 0.2 s on "fictional"
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 03, ending on the first word of the product phase (the title card fades out over the whole product screen; nothing moves)
- caption: "Fictional company · synthetic data"
- constraint: one title device only (shard OR lockup, never both); no logo unless the skin's logo slot is set
- why: says what is real before the product appears; the only 3D moment in the film
- type: value
- persuasion: honesty as credibility
- beat: trust

## Beat 03 — The product, whole screen (9.0–17.0, ~8.0 s)
- phase: demo
- act: DEMO
- real: recorded
- clip: demo
- surface: <the surface from BRIEF.md ## Surfaces where the end user asks>
- voice: lead
- vo: "Which regions missed their on-time delivery target last week?" <example: the hero question, exactly as typed on screen>
- verbatim: yes
- screen: the whole recorded product screen at its own size; the composer; the question typed word for word as it is spoken
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- hero_prop: "<the hero question>"
- camera: locked: the whole recorded screen for the whole beat, no push; the redrawn cursor from events.jsonl if telemetry exists; a marker highlight draws across the typed question on wt(demo, "<last word of the question>")
- seam: cut → 04 on "<first word of the answer phase>" (a plain cut inside the run: one surface, the take goes on)
- caption: none — lane: drop (the typed question is the caption)
- constraint: the scene types nothing — the typed line is the recording's own pixels, uncovered as the words are spoken, and the lane draws its caret at the edge of the plate; no paraphrase; no zoom; identifiers masked with small soft blurs only
- why: the promise made concrete — the question asked where the work is
- type: evidence
- problem: <what the customer cannot do today, in one sentence>
- capability: <the one capability this beat shows>
- proof: <what on the recorded screen proves it>
- result: <what the screen shows to be true when the answer has landed in 04>
- persuasion: demonstration
- beat: anticipation

## Beat 04 — The answer lands (17.0–25.0, ~8.0 s)
- phase: answer
- act: DEMO
- real: recorded
- clip: answer
- continues: 03
- voice: assistant
- vo: "Three regions missed their on-time delivery target last week. They are West, North and Central." <example: the answer in the product's own words, in short sentences with verbs, with the figure the proof will repeat>
- screen: the real answer frames play on the whole recorded screen; a marker highlight draws across the spoken figure on its word; nothing else is drawn on the product
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- hero_prop: "<the hero question>"
- callback: 03
- camera: locked: the whole recorded screen; the marker lands on wt(answer, "<figure word>") and holds ≥ 1.5 s
- seam: gl flashWhite 0.3 s, cause impact → 05 (the one accent seam of the film)
- caption: none — lane: drop (the product screen shows the answer the voice reads and a marker draws across its figure; a caption there would say the same words again, over the product's own text)
- constraint: the marker sits on the product's own figure, which is a claim in claims.json; no invented figure in the answer
- why: proof on real pixels — the answer, with the figure the next beat repeats
- type: proof
- persuasion: demonstration + trust
- beat: relief

## Beat 05 — The measured result (25.0–31.0, ~6.0 s)
- phase: proof
- act: PROOF
- real: recreated
- voice: narrator
- vo: "In the recorded run, Acme Console named the same three regions an analyst had counted by hand." <example: the measured result in one sentence, with the one figure and what it was measured on>
- screen: a single card: "— figure —" large, one label under it "<what the figure is>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(proof, "<figure word>") with the 1.07 pulse; LIGHT.bloom BLOOMS on the card 0.4 s sine-out; DEPTH.planes HOLD two planes behind it; the riser ENDS on the landing
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 06 on "<first word of the close>", leftward
- caption: none (the figure is the caption)
- constraint: bloom on this card only; one figure; the figure is a claim in claims.json
- why: the one number a passer-by takes away
- type: proof
- payoff: the-cost
- persuasion: evidence
- beat: resolve

## Beat 06 — Close (31.0–36.0, ~5.0 s)
- phase: close
- act: CLOSE
- real: recreated
- voice: narrator
- vo: "Now the operations lead has the answer on Monday morning, before the review starts." <example: the outcome in the customer's terms, as the brief states it, said as what they can now do>
- screen: lockup "<the film's title>" with its rule; then nothing moves while the credit lands
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- callback: 01
- breather: yes
- motion: TYPO.lockup DRAWS the rule 0.5 s sine-out on wt(close, "<first word>"); then the card HOLDS — nothing moves while the credit lands
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: end — the creator credit, when the brief keeps it, is stamped by build_film.py in the footer
- caption: lane, kinetic — the closing line waterfalls in and leaves as a block, on the empty band of the card under the lockup; the card does not print this line, so a booth that plays without sound reads it here
- constraint: bottom 120 px free for the credit; no scale creep; no glow
- why: the film ends on what the customer gains; the still read is where the credit lands
- type: close
- beat: resolve
