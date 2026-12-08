---
title: <working title: what the viewer is asked to decide, in plain words>
version: 1                      # == number of "## Changes from" blocks + 1 (tools/storyboard.py check)
name: film                      # film.json "name" / vo_script SCENES key → vo/film_phases.json is the clock
format: 1920x1080
duration: 90s                   # pitch: the beats below must sum to it (± 10 %); film.json max_length_s 120 is the hard cap, tail included
message: "<the one claim: what the customer can now do, as they would say it>"
audience: <the person who decides, and what they already believe about the subject>
arc: Pitch — hook → the gap → the name → how it works → three measured results → how it starts → the outcome and the next step → lock-up
mood: direct, exact, one accent
music: bed                      # film.json "bed" — the bed breathes −3 dB at every cut
captions: yes                   # broadcast lane over the cards whose line is not printed (01, 02, 08, 09); the result cards carry their own figures; nothing is burned in over the product beat
template: pitch                 # templates/films/pitch — shape, seams, caption style and skin pre-wired
---

<!-- Pitch skeleton (templates/films/pitch). Everything is FICTIONAL (Acme, synthetic data).
     Replace every <…> and keep the shape. Ten beats, 90 s planned; the cap is 120 s with the tail (film.json max_length_s).
     Run `python tools/budget.py` on every draft of vo_script.py: about 200 spoken words fit the plan.
     Heading = "## Beat NN — Name (t0–t1, ~dur s)" in absolute seconds; the sum is checked against duration.
     Quote EVERY word that renders on screen. Figures: "— figure —" until claims.json supplies the number.
     v5.3 (references/story-structure.md): the recorded product beat carries problem: / capability: / proof: / result: and
     surface: (a line of BRIEF.md ## Surfaces); setup: <id> on the hook needs payoff: <id> on a result; picture: says what
     each beat's picture is made of (real | 3d | product | card); "vo: @script" takes the line from vo_script.py.
     check --build fails while a problem: or result: still holds its <…>.
     Narration (references/narration-writing.md): every vo: bullet is an example line in quotes, then a <…> note that
     says what the line has to do. The ten examples are one fictional pitch for Acme Console and pass `python narration_lint.py`
     in this template's register (showreel) with no waiver: the team says "we", the viewer is "you", and the close is
     what the viewer keeps and one plain invitation. Write your own line between the quotes, word for word as
     vo_script.py has it, and delete the note (or write "vo: @script"). While a note is there the check reads the beat
     as a plan: it does not compare the line with vo_script.py before --build, and it does not ask the close for the
     outcome. Delete every note before the narration is made: once vo/film_phases.json exists the check counts the
     words of a note as spoken, and a beat that then reads faster than 3.4 words a second fails. The times are a plan
     too: once the narration exists, set each heading to its measured phase. -->

## Video direction
- palette: the skin (skins/cobalt.json): cobalt ground, one warm yellow accent per beat, broadcast captions; `python tools/skin_apply.py skins/cobalt.json`
- motion profile: medium — entries 0.4 s power4.out, exits 0.3 s power2.in, stagger 0.06 s per item (≤ 0.5 s), hold ≥ 2 s; this is the recreated layer's profile, the product shot does not move
- register: showreel in film.json allows the full motion kit on the cards; set boardroom for a finance, public-sector or executive room and keep to cuts and quiet highlights
- real footage is sacred: the product beat shows the whole recorded screen at its own size (film.json product_camera: locked): no push, no drift; a marker highlight on the product's own words and the page's own scroll lead the eye; nothing recolours product pixels
- seam rule: a 0.5 s dissolve into the one product beat and out of it; every other join is card to card on the leftward current; no join scales or moves the product screen; no shader seams
- every figure carries its source: a result card shows the figure, what was measured and who measured it, on what, when; a qualifier in the source ("up to", "in the pilot", "initial") is spoken and shown with the number
- keep-out: nothing authored below 83 % of the height except the caption lane and the creator credit
- never invent figures: every spoken number is a claim in claims.json and is visible on screen when it is spoken

## Decisions
- setup and payoff: 01 sets up what is at stake (setup: the-stake); 07 pays it off with the result that answers it
- today: 02 says how the work is done now, in the words of BRIEF.md ## Today, and concedes what BRIEF.md ## Already covered lists
- the name: said in full in 03 and again only on the lock-up (glossary.json); the short form in between
- address: the narration speaks to the person watching ("you", "your team") and the team speaks as "we"; nobody is called "the customer"
- outcome: "<BRIEF.md outcome, word for word>", said to the viewer as what they keep — in 09, the last narrated beat before the lock-up, followed by one plain invitation
- breather: 10 — the lock-up is the one deliberately still read
- captions: a line that the screen itself spells out is not captioned as well, and a caption lies on a blank part of a product screen or is not burned in: 04 burns in none, because the take scrolls under the lane and a marker is on the words being read; the lane shows the lines spoken over the cards of 01, 02, 08 and 09, and nothing else
- tokens: skins/cobalt.json (design.md tokens are rewritten from it by tools/skin_apply.py)
- what is not in this film: the technical walkthrough is a separate, longer film (templates/films/feature-walkthrough)

## Still open
- <is the hook a card, real footage of the place, or a 3D scene? set picture: and real: on beat 01 accordingly>

## Locked
- the ten-beat pitch shape, one product beat, three measured results, the 120 s cap

## Beat 01 — Hook (0.0–8.0, ~8.0 s)
- phase: hook
- act: OPEN
- real: recreated
- picture: card
- voice: narrator
- vo: "In a survey of operations teams, most said a weekly question about their own data takes a day to answer." <example: the viewer's problem as one plain statement, with the sourced figure that says what it costs>
- screen: "— figure —" large; under it "<what the figure counts>"; a source line "<publication, year>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- hero_prop: —
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(hook, "<figure word>") 0.4 s power4.out; the source line RISES 12 px 0.4 s; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static (recreated layer)
- seam: cut → 02, leftward (cut-the-curve)
- caption: rail (broadcast)
- constraint: one figure, with its source on screen; no product name yet
- why: the viewer recognises their own problem and what it costs before anything is offered
- type: hook
- setup: the-stake
- beat: tension

## Beat 02 — The gap (8.0–17.0, ~9.0 s)
- phase: gap
- act: OPEN
- real: recreated
- picture: card
- voice: narrator
- vo: "Your analysts already hold the right figure in a notebook, but the notebook cannot answer the person who asks for it." <example, said to the viewer: how the work is done today, in the words of the brief's Today section, what already works and the one gap that is left>
- screen: two lines: "<what already works>" then "<the gap that is left>"; a source line "<source, date>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: the first line RISES 12 px 0.4 s power4.out on wt(gap, "<its word>"); the second line RISES on wt(gap, "<its word>"); then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 03, leftward (cut-the-curve)
- caption: rail (broadcast)
- constraint: nothing that belittles what the customer already runs; no duration or count without its source
- why: the claim is the gap that is left, not a problem the customer has already solved
- type: value
- beat: recognition

## Beat 03 — The name (17.0–23.0, ~6.0 s)
- phase: name
- act: OPEN
- real: recreated
- picture: card
- voice: narrator
- vo: "Acme Console is a workspace where your team's governed data answers a typed question." <example: the product's or service's full name, said once, and what it is in one sentence>
- screen: lockup "<the full name>" with its rule
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: TYPO.lockup DRAWS the rule 0.5 s power4.out on wt(name, "<name word>"); then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 04, ending on the first word of the product phase (cause chapter; the product screen arrives whole and still)
- caption: none (the name is on screen)
- constraint: the full name, as the glossary writes it; no second line
- why: the thing is named after the viewer knows what it is for
- type: value
- beat: trust

## Beat 04 — How it works (23.0–43.0, ~20.0 s)
- phase: how
- act: HOW IT WORKS
- chapter: How it works
- real: recorded
- clip: how
- picture: product
- surface: <the surface from BRIEF.md ## Surfaces where the end user works>
- voice: guide
- vo: "This is the chat in the console, on the delivery data of Acme Freight, a fictional company. An operations lead types her Monday question, which regions missed their on-time delivery target last week. The answer names three regions, West, North and Central, and lists the tables it read." <example: what the recorded screen shows, in the order it shows it, with the screen named, the one capability and the figure on screen>
- screen: the whole recorded product screen at its own size; the take plays from the first action to the result, with the page's own scroll as it was recorded; a marker highlight on the words being read; a data tag "Fictional company · synthetic data" (OVL.plate, style tag) on a blank area of the screen for the whole beat
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen for the whole beat, no push; a marker highlight on wt(how, "<word>"), on text that holds still while the marker is up; the only scroll is the page's own, as the take recorded it; hold ≥ 2 s on the result
- seam: dissolve 0.5 s → 05, ending on "<first word of the first result>" (cause chapter)
- caption: none — lane: drop (the take plays on the whole product screen with the page's own scroll, and a marker is on the words being read, so a caption plate would lie on the product's own text; the line is in out/caption_groups.json for a caption file with every line)
- constraint: no zoom; nothing but the marker is drawn over the product's own text, and the data tag stays on a blank area; the line names the screen and what it is up for
- why: the one place the film shows the product doing the thing it claims
- type: proof
- problem: <what the customer cannot do today, in one sentence: the gap from 02>
- capability: <the one capability this beat shows, credited only with what the recording does>
- proof: <what on the recorded screen proves it>
- result: <what the screen shows to be true when the beat ends>
- beat: recognition

## Beat 05 — Result one (43.0–51.0, ~8.0 s)
- phase: r1
- act: RESULTS
- chapter: Three measured results
- real: recreated
- picture: card
- voice: narrator
- vo: "At Acme Freight, the recorded answer named the same three regions as the analyst's own notebook." <example: the first measured result, with who measured it, what was measured and its qualifier>
- screen: card: "— figure —" large; label "<what was measured>"; a source line "<who measured it, on what, when>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(r1, "<figure word>") 0.4 s power4.out; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 06, leftward (cut-the-curve)
- caption: none (the figure is the caption)
- constraint: one figure pair in the line; the figure is a claim with status measured; its qualifier is on the card
- why: the first result a decision maker can check
- type: proof
- beat: relief

## Beat 06 — Result two (51.0–59.0, ~8.0 s)
- phase: r2
- act: RESULTS
- real: recreated
- picture: card
- voice: narrator
- vo: "In the first pilot week there, four people outside the analytics team asked that question themselves." <example: the second measured result, from a different place or measure, with its qualifier>
- screen: card: "— figure —" large; label "<what was measured>"; a source line "<who measured it, on what, when>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(r2, "<figure word>") 0.4 s power4.out; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 07, leftward (cut-the-curve)
- caption: none (the figure is the caption)
- constraint: one figure pair in the line; the figure is a claim with status measured; its qualifier is on the card
- why: a second result from a different place or measure
- type: proof
- beat: relief

## Beat 07 — Result three (59.0–67.0, ~8.0 s)
- phase: r3
- act: RESULTS
- real: recreated
- picture: card
- voice: narrator
- vo: "The answer that used to take a day came back in under a minute, in the same recorded run." <example: the third measured result, the one that answers the hook's figure, baseline first and result last, with its qualifier>
- screen: card: "— figure —" large; label "<what was measured>"; a source line "<who measured it, on what, when>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(r3, "<figure word>") 0.4 s power4.out; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 08, leftward (cut-the-curve)
- caption: none (the figure is the caption)
- constraint: one figure pair in the line; the figure is a claim with status measured; its qualifier is on the card
- why: the result that answers what the hook set up
- type: proof
- payoff: the-stake
- beat: resolve

## Beat 08 — How it starts (67.0–76.0, ~9.0 s)
- phase: start
- act: HOW IT STARTS
- chapter: How it starts
- real: recreated
- picture: card
- voice: narrator
- vo: "We start with one question your team asks each week. Within four weeks, your analysts and ours have it answered on your own data." <example, in the team's own voice: the first step, who takes it, how long it takes and what the viewer has at the end of it>
- screen: three short labels in a row: "<step one>" / "<step two>" / "<step three>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: each label RISES 12 px 0.4 s power4.out on its spoken word; then the row HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 09, leftward (cut-the-curve)
- caption: rail (broadcast)
- constraint: three steps at most; only steps the documented method has; no date or duration the method does not promise
- why: the viewer learns what saying yes costs them in the first weeks
- type: evidence
- beat: anticipation

## Beat 09 — The outcome and the next step (76.0–85.0, ~9.0 s)
- phase: close
- act: CLOSE
- real: recreated
- picture: card
- voice: narrator
- vo: "You keep the tables, the notebook and the answers we build with you. Talk to us, and we will try the console on your own question." <example: the outcome, said to the viewer as what they keep, then one plain invitation with book, talk, meet, call, ask, see, try, start, contact or visit in it>
- screen: card: "<the next step, in the viewer's words>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- callback: 01
- motion: the line RISES 12 px 0.4 s power4.out on wt(close, "<first word of the next step>"); then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 10, leftward (cut-the-curve)
- caption: rail (broadcast)
- constraint: one next step; no second offer; no claim that was not shown or sourced earlier in the film
- why: the film ends on what the customer keeps, said to them as "you", and on one plain invitation
- type: close
- beat: resolve

## Beat 10 — Lock-up (85.0–90.0, ~5.0 s)
- phase: lockup
- act: CLOSE
- real: recreated
- picture: card
- voice: narrator
- vo: "Acme Console. The link is on screen." <example: the full name, then where to start; the voice says the link is on screen and does not read it out>
- screen: lock-up "<the full name>" with its rule; under it "<the link or the contact>"; then nothing moves while the credit lands
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- breather: yes
- motion: TYPO.lockup DRAWS the rule 0.5 s power4.out on wt(lockup, "<name word>"); the link RISES 12 px 0.4 s; then HOLDS — nothing moves while the credit lands
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: end — the creator credit, when the brief keeps it, is stamped by build_film.py in the footer
- caption: none (the name is on screen)
- constraint: the voice says the link is on screen and does not read it out; bottom 120 px free for the credit; no glow
- why: the name and the one place to go, on a still the credit can land on
- type: lockup
- beat: resolve
