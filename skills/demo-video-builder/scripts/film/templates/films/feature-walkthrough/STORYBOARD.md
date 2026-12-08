---
title: <Feature set name — two to four words>
version: 1                      # == number of "## Changes from" blocks + 1 (tools/storyboard.py check)
name: film                      # film.json "name" / vo_script SCENES key → vo/film_phases.json is the clock
format: 1920x1080
duration: 90s                   # feature walkthrough: 60–120 s; the beats below must sum to it (± 10 %); film.json max_length_s 120 is the hard cap
message: "<the job these features do for the person at the desk, in one sentence>"
audience: <practitioners who will use the feature this week>
arc: Walkthrough — the job → the name → feature one → its result → feature two → its result → feature three → recap → the outcome
mood: technical, medium pace, one accent
music: bed                      # the bed breathes −3 dB at every cut; no riser in a walkthrough
captions: yes                   # the lane shows the two chapter lines (01, 08) in kinetic; nothing is burned in over a product screen
template: feature-walkthrough   # templates/films/feature-walkthrough — grammar, seams, caption style and skin pre-wired
---

<!-- Feature-walkthrough skeleton (templates/films/feature-walkthrough). Everything is FICTIONAL (Acme, synthetic data).
     Replace every <…> and keep the shape. Each feature beat is a chapter (`- chapter:` ≤ 40 chars) and shows the whole
     recorded screen; highlights and the page's own scroll show where the presenter works. Heading = "## Beat NN — Name (t0–t1, ~dur s)".
     Quote EVERY word that renders on screen. Figures: "— figure —" until claims.json supplies the number.
     v5.3 (references/story-structure.md): every feature beat carries problem: / capability: / proof: / result: and
     surface: (a line of BRIEF.md ## Surfaces), so each feature answers a problem and is not a stop on a tour;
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
- palette: the skin (skins/meridian-dark.json): charcoal ground, one electric-teal accent per beat, broadcast captions; `python tools/skin_apply.py skins/meridian-dark.json`
- motion profile: medium — entries 0.4 s power4.out, exits 0.3 s power2.in, stagger 0.06 s per item (≤ 0.5 s), hold ≥ 2 s, rack focus ≤ once per 8 s and between two cards only; this is the recreated layer's profile, the product shots do not move
- recording-native: redrawn cursor with click rings and the keystroke pill from events.jsonl; idle spans ramped (tools/idle_detect.py), never cut mid-word, and a wait that plays faster than it ran is marked time_lapse: true on its shot; highlights land on the nearest spoken word
- real footage is sacred: every feature shows the whole recorded screen at its own size (film.json product_camera: locked): no push, no drift; a marker highlight on the product's own words and the page's own scroll lead the eye; masks are small soft blurs; nothing recolours product pixels
- seam rule: a 0.5 s dissolve into each feature's screen, out of it to its result card, and from the third feature into the recap; card to card rides the leftward current; no join scales or moves the product screen; no shader seams
- result cards land on the real answer's words and carry the tag BRIEF.md answers under labels.rebuilt_interface (a tag text, or none); one LIGHT.sweep per card, no bloom
- keep-out: nothing authored below 83 % of the height except the caption lane and the creator credit
- never invent figures: every spoken number is a claim in claims.json and is visible on screen when it is spoken

## Decisions
- spine (hero prop): the question "<the question feature one answers, word for word>" — spoken in 03, typed in 03, answered in 04
- setup and payoff: 01 sets up the job (setup: the-job); 07 pays it off when the third feature finishes it
- outcome: "<BRIEF.md outcome, word for word>" — said in 09, the last narrated beat
- breather: 09 — the lockup is the one deliberately still read
- captions: a line that the screen itself spells out is not captioned as well, and a caption lies on a blank part of a product screen or is not burned in: 03 burns in none, because the typed question is its own caption; 05 burns in none, because the page scrolls under the lane; 07 burns in none, because the answer arrives on the screen under the lane; the lane shows the two chapter lines, 01 and 08, over their cards, and nothing else
- tokens: skins/meridian-dark.json (design.md tokens are rewritten from it by tools/skin_apply.py)
- truthfulness line: "<Acme> is fictional, and so is its data." — spoken in 02 and shown as the title-card caption

## Still open
- <feature three: a result card too, or straight into the recap?>

## Locked
- the three-chapter walkthrough shape; a dissolve between a card and the product, the current between two cards; no shader seams

## Beat 01 — The job (0.0–6.0, ~6.0 s)
- phase: hook
- act: OPEN
- real: recreated
- voice: narrator
- vo: "At Acme, an analyst rebuilds the late-delivery report by hand before each Monday review." <example: the job the features do, in one sentence, with no feature name yet>
- screen: "<the job, four words>" built word by word on the charcoal ground
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- hero_prop: —
- motion: TYPO.centerBuild BUILDS the line 0.4 s per word power4.out, first motion at 0.15 s; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static (recreated layer)
- seam: cut → 02, leftward (cut-the-curve)
- caption: kinetic — the chapter line waterfalls in, leaves as a block
- constraint: one line; no figure; no glow
- why: the viewer hears what the feature is for before what it is called
- type: hook
- setup: the-job
- persuasion: relevance
- beat: tension

## Beat 02 — The name (6.0–10.0, ~4.0 s)
- phase: title
- act: OPEN
- real: recreated
- voice: narrator
- vo: "Acme is fictional, and so is its data." <example: the honesty line; name the feature set in a full sentence when the beat has room for it>
- screen: lockup "<Feature set name>" with its rule; caption "Fictional company · synthetic data"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: TYPO.lockup DRAWS the rule 0.5 s power4.out on wt(title, "<name word>"); caption FADES in 0.2 s on "fictional"
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 03, ending on the first word of feature one (cause chapter; the product screen arrives whole and still)
- caption: "Fictional company · synthetic data"
- constraint: one title device; no logo unless the skin's logo slot is set
- why: names the thing and says what is real before the product appears
- type: value
- persuasion: honesty as credibility
- beat: trust

## Beat 03 — Feature one (10.0–26.0, ~16.0 s)
- phase: f1
- act: FEATURE ONE
- chapter: <Feature one — ≤ 40 chars>
- real: recorded
- clip: f1
- surface: <the surface from BRIEF.md ## Surfaces where this feature is used>
- voice: guide
- vo: "This is the chat in Acme Console. I type the question the operations lead asks each Monday: which regions missed their on-time delivery target last week?" <example: what the presenter does, in the order the screen shows it, with the hero question spoken exactly as typed>
- verbatim: yes
- screen: the whole recorded screen at its own size; redrawn cursor with click rings; the keystroke pill while typing; the typed question uncovered word by word; a marker highlight on the line the presenter works in
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- hero_prop: "<the hero question>"
- camera: locked: the whole recorded screen for the whole beat, no push; a marker highlight on the work line on its spoken word; idle spans ramped from scenes/idle.js; hold ≥ 2 s
- seam: dissolve 0.5 s → 04, ending on "<first word of the result>"
- caption: none — lane: drop (the presenter types the question on the product screen as it is spoken, so the typed line is the caption; the line is in out/caption_groups.json for a caption file with every line)
- constraint: the scene types nothing — the typed line is the recording's own pixels, uncovered as the words are spoken, and the lane draws its caret at the edge of the plate; the pointer is redrawn from the recording's own events; no paraphrase; no zoom; identifiers masked with small soft blurs only
- why: the first feature does the job the hook promised
- type: evidence
- problem: <what the person at the desk cannot do before this feature, in one sentence>
- capability: <feature one, named once, and the one thing it does>
- proof: <what on the recorded screen proves it>
- result: <what the screen shows to be true when the beat ends>
- persuasion: demonstration
- beat: anticipation

## Beat 04 — Result one (26.0–32.0, ~6.0 s)
- phase: r1
- act: FEATURE ONE
- real: recreated
- voice: narrator
- vo: "The answer came back from governed tables, and it names three regions over target." <example: what came back, with the one figure>
- screen: receipt card: "<the answer's first line>"; "— figure —"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.receipt STAMPS on wt(r1, "<figure word>") with the 2 % snap; LIGHT.sweep SWEEPS the card once 0.5 s sine-in-out; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 05, ending on the first word of feature two (cause chapter)
- caption: none (the card is the caption)
- constraint: lands on the real answer's words; carries the brief's tag for a rebuilt screen when the brief asks for one; one sweep, no bloom
- why: the result read without the UI's noise
- type: proof
- persuasion: evidence
- beat: relief

## Beat 05 — Feature two (32.0–50.0, ~18.0 s)
- phase: f2
- act: FEATURE TWO
- chapter: <Feature two — ≤ 40 chars>
- real: recorded
- clip: f2
- surface: <the surface from BRIEF.md ## Surfaces where this feature is used>
- voice: guide
- vo: "Under the answer I open Sources. The console lists the two tables it read and the filter it applied, which is the same rule the late-delivery report uses. When I scroll down, the count for each region is there with its orders." <example: what the presenter does, in the order the screen shows it>
- screen: the whole recorded screen at its own size; redrawn cursor; the page scrolls to the second part on its spoken word; a marker highlight on what changed
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen; the page's own scroll 1.1 s on "<part word>"; a marker highlight on what changed on its spoken word; hold ≥ 2 s
- seam: dissolve 0.5 s → 06, ending on "<first word of the result>"
- caption: none — lane: drop (the page scrolls under the lane, so a caption plate would lie on the product's own rows; the line is in out/caption_groups.json for a caption file with every line)
- constraint: no zoom; nothing recoloured; idle ramped, never cut mid-word
- why: the second feature extends the first
- type: evidence
- problem: <what is still missing after feature one, in one sentence>
- capability: <feature two, named once, and the one thing it does>
- proof: <what on the recorded screen proves it>
- result: <what the screen shows to be true when the beat ends>
- persuasion: demonstration
- beat: recognition

## Beat 06 — Result two (50.0–56.0, ~6.0 s)
- phase: r2
- act: FEATURE TWO
- real: recreated
- voice: narrator
- vo: "The answer shows its two source tables, so the analyst can check the figure." <example: what changed, with the one figure>
- screen: card: "— figure —" large, label "<what the figure is>"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.countUp COUNTS to the claim and LANDS on wt(r2, "<figure word>") with the 1.07 pulse; LIGHT.sweep SWEEPS once 0.5 s sine-in-out; then HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: dissolve 0.5 s → 07, ending on the first word of feature three (cause chapter)
- caption: none
- constraint: the figure is a claim; one sweep
- why: one number per feature
- type: proof
- persuasion: evidence
- beat: relief

## Beat 07 — Feature three (56.0–74.0, ~18.0 s)
- phase: f3
- act: FEATURE THREE
- chapter: <Feature three — ≤ 40 chars>
- real: recorded
- clip: f3
- surface: <the surface from BRIEF.md ## Surfaces where this feature is used>
- voice: guide
- vo: "I click Schedule and choose Monday at seven. The console then runs the same question before each review and sends the answer to the operations lead. This is the message she received this week, with the three regions in it." <example: what the presenter does, then the answer in the product's own words>
- screen: the whole recorded screen at its own size; a box highlight on the control the presenter clicks (logged click), then the real answer frames play
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence>
- camera: locked: the whole recorded screen; the box highlight lands on the logged click; a marker highlight on the answer's first line on its spoken word; hold ≥ 2 s
- seam: dissolve 0.5 s → 08, ending on "<first word of the recap>"
- caption: none — lane: drop (the answer arrives on the product screen while the presenter speaks, so a caption plate would lie on the product's own text; the line is in out/caption_groups.json for a caption file with every line)
- constraint: the box sits on a logged click, never across product text; no zoom
- why: the third feature closes the loop the hook opened
- type: evidence
- payoff: the-job
- problem: <what is still missing after feature two, in one sentence>
- capability: <feature three, named once, and the one thing it does>
- proof: <what on the recorded screen proves it>
- result: <the job from the hook is done: what the screen shows>
- persuasion: demonstration
- beat: anticipation

## Beat 08 — Recap (74.0–83.0, ~9.0 s)
- phase: recap
- act: RECAP
- real: recreated
- voice: narrator
- vo: "The analyst can now ask the question in the chat and check where the answer came from. On Mondays the console sends the answer without being asked." <example: what the person at the desk can now do with the three features, in one or two full sentences>
- screen: three scene cards: "<Feature one>" / "<Feature two>" / "<Feature three>", each with its one figure "— figure —"
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- motion: BL2.sceneCards CUTS card to card on wt(recap, "<name word>", n) with cut-the-curve 0.33 s expo.out each; the set HOLDS after the third
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: cut → 09 on "<first word of the close>", leftward
- caption: kinetic — the chapter line waterfalls in, leaves as a block
- constraint: three cards, three figures already shown; no new figure here
- why: a viewer who skipped a chapter still leaves with all three
- type: close
- persuasion: summary
- beat: resolve

## Beat 09 — Close (83.0–90.0, ~7.0 s)
- phase: close
- act: CLOSE
- real: recreated
- voice: narrator
- vo: "The late-delivery report is ready before the Monday review, and the analyst no longer rebuilds it by hand." <example: the outcome in the practitioner's terms, as the brief states it, said as the job that is now done>
- screen: lockup "<Feature set name>" with its rule; then nothing moves while the credit lands
- start: <what is on screen on the first frame — one sentence>
- end: <the last frame the next cut lands on — one sentence; mandatory on a recreated beat>
- callback: 01
- breather: yes
- motion: TYPO.lockup DRAWS the rule 0.5 s power4.out on wt(close, "<first word>"); then the card HOLDS
- hold: 0.6 (the last 40 % holds; only a declared background may move — or "none (reason)")
- camera: static
- seam: end — the creator credit, when the brief keeps it, is stamped by build_film.py in the footer
- caption: none
- constraint: bottom 120 px free for the credit; no scale creep; no glow
- why: the film ends on the job that is now done; the still read is where the credit lands
- type: close
- beat: resolve
