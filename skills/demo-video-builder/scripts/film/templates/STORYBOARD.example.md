---
title: The Monday question
version: 1                      # == number of "## Changes from" blocks + 1 (tools/storyboard.py check)
name: film                      # film.json "name" / vo_script SCENES key → vo/film_phases.json is the clock
format: 1920x1080
duration: 50s                   # expectation from BRIEF.md length_s; the beats below must sum to it (± 10 %)
message: "A question that took a day now has its answer before the first meeting on Monday, from data the team already trusts."
audience: operations leads and the analysts who serve them
arc: Demo Loop — the question → how it is answered today → where it is asked now → the notebook → the question, typed → the answer → close
mood: calm, exact, unhurried
music: none
captions: yes                   # bottom 17 % of the canvas is the caption keep-out (y ≤ 598 on the 720 stage)
---

<!-- Everything here is FICTIONAL (Acme, synthetic data). Copy to <project>/STORYBOARD.md.
     One beat per idea. Heading = "## Beat NN — Name (t0–t1, ~dur s)" in absolute seconds; the sum is checked.
     Fields are "- key: value" bullets; unknown keys are kept. Quote EVERY word that renders on screen.
     start: / end: = the first and the last frame of the beat in one sentence each (end: is mandatory on recreated
     beats — the next cut lands on it; check --build refuses without it). The review pack shows both frames per
     beat with Approve start / Approve end; once approvals.json exists the build waits for every END.
     hold: = move first, then hold (gates/hold_gate.py): on a recreated beat the fraction after which only the background
     may move (0.3–0.95), or "none (reason)" as a written waiver the gate prints; never on a footage match-cut.
     v5.3 (references/story-structure.md): a recorded product beat says what it solves — surface: (a line of the brief's
     Surfaces), problem:, capability:, proof:, result: — or continues: NN when it only carries an earlier beat on;
     picture: says what the beat is made of (product | card | real | 3d); setup: / payoff: tie the opening to the beat
     that answers it; vo: is the vo_script.py line of the beat's phase, word for word. -->

## Video direction
- palette: ground "#082A34" + ink "#E9F3F9"; the accent "#E56B5E" touches one focal element per beat and nothing else
- two-colour discipline: one ground, one ink; emphasis is size, weight, an inverted card or density, never another hue
- reveal model: a beat opens with only the words being spoken; each further piece lands on its word; reveals spread over the back ~50 % of a beat, never front-loaded in the first ~25 %
- product camera: locked — every recorded screen is shown whole, at the size it was recorded, and does not move; a marker on the product's own text and the page's own scroll lead the eye; nothing sits over the console but the lane's own highlights, the plate and the caret of the typed reveal, and the pointer the presenter moved
- holds: a held read beats bad motion; no breathing loops, no glow drift, no slow push in the back half; low-amplitude jitter is the only sanctioned aliveness
- seam rule: card to card travels leftward — exits go left, entries arrive from the right; a product screen is joined by a cut inside a run or by a 0.5 s dissolve on a change of surface, and no join scales or moves it; this film has no shader accent
- keep-out: nothing authored below 83 % of the height except the mandatory credit box
- no slideshow (a fresh card that enters then freezes) and no screensaver (motion that says nothing)
- no empty plates: a card's first words are inked on the frame it appears
- no gradient text, no left-edge accent stripes, no pure #000/#fff, no full-screen linear gradient on the dark ground, no bouncy eases
- legibility floor: 16 stage px for every label, kicker and tick (24 px at 1080p), 18 for body lines; a figure the narration speaks reads at 28 px or more on the recorded screen at 1080p
- never invent figures: every number a block shows is a claims.json value; render "— figure —" until the script supplies it

## Decisions
- spine (hero prop): the question "Which regions missed their on-time delivery target last week?" — typed on the old-way card in 01 and sent there in 02, spoken and typed in the product in 05, in its bubble above the answer in 06; identical word for word every time, because 03 calls it "the same question"
- the old way first: 01 and 02 share one rebuilt chat card (it carries the data tag, no tag of its own); in 01 the question is typed to a colleague, in 02 it is sent and waits a day; 03 says where it is asked now
- one line a beat: the opening card holds for two sentences, so it is two beats and two narration phases with no cut between them; each beat then says one thing and runs at a pace the eye and the ear can follow
- callback: 01 plants "Monday"; 03 is titled "The Monday question"; 07 answers it on Monday morning, before the first meeting
- the one figure: "3" — spoken in 04 over the notebook's own output row, which a marker runs over as it is said, and read again in 06 from the answer card, where an outline sits on it
- the typed question is its own caption: 05 captions nothing; one voice owns the hero line
- a caption lies on a blank part of a product screen or is not burned in, and a line that the screen itself spells out is not captioned as well: 04 burns in none, because the notebook fills its band and scrolls under the lane; 06 burns in none, because the answer card shows the sentence the voice reads and a marker is drawn over it as the voice starts to read it; 01 burns in none either, because the card types the question while the narrator says it and its kicker carries the words "Every Monday"; the lane shows one line, 02, the one line of the film that no screen spells out and that has blank ground under it
- nothing over the console: no lower third and no call-out; 01 names the operations lead and 02 the analyst, and each then speaks in the first person, so the voices need no label
- the send plays at the speed it was recorded: 1.75 s from the click to the settled answer, with nobody speaking; no wait is shortened, so the film carries no time-lapse tag
- breather: 07 — the closing card is the one deliberately still read, and it holds while the credit lands
- tokens: design.md (two colours + accent, Georgia display / Segoe UI sans), skin harbor
- truthfulness line: "Acme is a fictional company, and its data is synthetic." — spoken in 03 over the title card, which carries no tag of its own; the data tag is on screen through 01 and 02

## Still open
- the booth may play without sound, and the analyst's line over the notebook (04) is in no caption file the build writes: ship the file with every line beside the film (tools/captions_srt.py --all), or let the two markers carry that beat?

## Locked
- beat order and the Demo Loop arc
- the hero prop wording
- the two-colour palette

## Beat 01 — The question (0.0–6.8, ~6.8 s)
- phase: hook
- chapter: The old way
- real: recreated
- picture: product
- voice: narrator
- vo: "Every Monday, the operations lead at Acme asks which regions missed their on-time delivery target."
- screen: a rebuilt chat card on the dark ground: kicker "Every Monday", the data tag "fictional · synthetic data"; the kicker stands alone first, the card arrives at the composer's own height as Acme is named, and the question "Which regions missed their on-time delivery target last week?" TYPES into the composer, on one line, while the narrator says what is asked
- start: the dark ground with the kicker "Every Monday" alone above the card slot; the card is not there yet
- end: the rebuilt chat card at the composer's height with the whole question typed in the composer, not yet sent
- hero_prop: "Which regions missed their on-time delivery target last week?"
- motion: kicker RISES 12 px on wt(hook, "Monday"), sine-out; the card arrives 0.38 s on wt(hook, "Acme") and the data tag RISES 6 px over 0.4 s as it settles; the question TYPES at 21–24 characters per second from "asks", done on the sentence's last word
- hold: none (the question types until the sentence ends; the card carries on into 02 with no cut, so there is no cut for a still to serve)
- camera: static (recreated layer)
- seam: hand-off → 02 (one card and no cut: the question typed here is sent in 02)
- caption: none — lane: drop (the card types the question while the narrator says it, and its kicker carries the words "Every Monday"; a caption under the card would put the same words on the screen twice; the line is in out/caption_groups.json for a sidecar)
- constraint: no product pixels yet, no glow drift, the card carries the data tag, never an empty box
- why: names the question and who asks it every Monday, in the audience's own terms, before any product word
- type: hook
- persuasion: recognition (a question the audience asks every week)
- beat: tension

## Beat 02 — The old way (6.8–12.6, ~5.8 s)
- phase: today
- real: recreated
- picture: product
- voice: narrator
- vo: "Today an analyst works it out by hand, and the answer comes a day later."
- screen: the same rebuilt chat card, the kicker "Every Monday" and the data tag "fictional · synthetic data" still up: the question "Which regions missed their on-time delivery target last week?" is sent as the sentence starts, the card GROWS as the question lifts into its bubble, on one line, three dots wait, and the reply "On it. I will have it by tomorrow." streams in
- start: the rebuilt chat card with the whole question typed in the composer, the kicker "Every Monday" and the data tag above it
- end: the rebuilt chat card at full height with the sent question in its bubble and the reply "On it. I will have it by tomorrow." fully streamed, the dots gone
- hero_prop: "Which regions missed their on-time delivery target last week?"
- setup: the-day
- motion: the card grows 0.6 s power3-out on the send, wt(today, "Today"); three dots wait; the reply LANDS word by word by wt(today, "answer")
- hold: none (the reply streams word by word up to "answer" and the caption lane changes under the card to the end of the line; the title cut lands on the finished bubble)
- camera: static (recreated layer)
- seam: cut → 03, leftward (cut-the-curve)
- caption: lane, anchor
- constraint: no product pixels yet, no glow drift, the reply is the colleague's own short line, never a figure
- why: the claim the film answers, in the audience's own terms: today the question waits a day for its answer
- type: value
- persuasion: the baseline first (how the work is done today, from the brief's Today line)
- beat: tension

## Beat 03 — The Monday question (12.6–21.4, ~8.8 s)
- phase: title
- chapter: The notebook
- real: recreated
- picture: card
- voice: narrator
- vo: "Acme is a fictional company, and its data is synthetic. This is the same question, asked where the data already is."
- screen: title card: the headline "The Monday question", inked on the cut frame; a short accent rule; the sub line "Asked where the data already is"; no data tag on this card (the narrator says what is fictional here, and the tag was on screen through 01 and 02)
- start: the headline "The Monday question" alone on the dark ground, complete
- end: the full title card — headline with its last word in the accent, rule and sub line — still, just before the notebook starts to show through it
- motion: the headline stands alone while the truthfulness sentence is spoken; the rule DRAWS 0.5 s on wt(title, "synthetic"), power4-out; the headline's last word takes the accent as it is spoken; the sub line RISES 16 px on wt(title, "asked"), power4-out 0.5 s; then the card HOLDS
- hold: 0.8 (FILM.holds "title": everything has landed by "asked", and the row ends where the dissolve into the notebook opens)
- camera: static
- seam: dissolve 0.5 s → 04, ending where the notebook phase starts (the title card fades out over the whole notebook screen)
- caption: none (the card prints the question's title and where it is asked; the truthfulness sentence is spoken, and its tag was on screen through 01 and 02)
- constraint: no third line, no logo, two hues only; no lamp, no drift and no slow push — the card moves on its words and then holds
- why: says what is real before the product appears, and names the question the film answers
- type: value
- persuasion: honesty as credibility
- beat: trust

## Beat 04 — The analyst's notebook (21.4–31.1, ~9.7 s)
- phase: nb
- real: recorded
- clip: nb
- picture: product
- surface: Acme Console notebook
- voice: analyst
- vo: "This is my notebook. It loads the orders, filters the late deliveries and counts them by region. Last week, three regions were over target."
- problem: the count of late regions exists, but it takes the analyst a day to produce and only the analyst can reach it
- capability: the notebook already computes the late deliveries by region, and its figure is right
- proof: the notebook's Part 3 output row "late orders: 412   regions over target: 3", marked as the figure is spoken
- result: the figure the answer will repeat is on screen, with the code that produced it
- screen: the whole notebook screen, as recorded and nothing zoomed: two parts of the notebook in the band at a time, each a heading, its own few lines of code and the row they print; Parts 1 and 2 under the page's one note on the data; the page SCROLLS one part down before the late deliveries are named and a marker runs over the output row of Part 2, "late orders: 412"; the page SCROLLS one more part down and a marker runs over the row of Part 3, "late orders: 412   regions over target: 3", as the figure is said
- start: the whole Acme Console screen with the notebook parked at its top, Parts 1 and 2 in the band, the title card just gone
- end: the same screen parked on Parts 3 and 4 with the marker on the output row of Part 3, just before the chat starts to show through it
- camera: locked — the whole recorded screen at scale 1 for the whole beat; the page's own scroll (425 px in 0.6 s, twice, each step landing 0.3 s before its word) and two markers lead the eye
- seam: dissolve 0.5 s → 05, ending on "Which" (a change of surface: the notebook gives way to the chat; nothing moves)
- caption: none — lane: drop (the notebook fills its band and scrolls under the lane, so a caption plate would lie against the page's own rows; the line is in out/caption_groups.json for a sidecar, with the spoken "three" as the 3 the screen writes)
- constraint: no repainted code, no masked output, nothing over the console but the marker on its own text, so no caption plate either; both edges of the page band lie on white page at every scroll stop; the marker is gone before the dissolve opens
- why: evidence — the day of work the question costs today, on real pixels, and the figure the answer will return to
- type: evidence
- persuasion: demonstration
- beat: recognition

## Beat 05 — The question, typed (31.1–36.5, ~5.4 s)
- phase: ask
- chapter: The question and the answer
- real: recorded
- clip: q
- picture: product
- surface: Acme Console chat
- voice: lead
- vo: "Which regions missed their on-time delivery target last week?"
- verbatim: yes
- problem: the operations lead cannot ask the question without waiting for an analyst
- capability: the question typed in the operations lead's own words in the console's chat, where the notebook's tables already are
- proof: the question typed word for word and, in beat 06, the answer card with the same figure as the notebook's output row
- result: the answer card names the three regions over target, on the same screen
- screen: the whole chat screen, as recorded: the typed line is uncovered word by word as it is spoken; the presenter's pointer, redrawn from the recording's telemetry, travels to Send and CLICKS; the real send plays at the speed it was recorded, the question lifts into its bubble and the answer card arrives
- start: the whole chat screen with the composer empty, the notebook just gone
- end: the answer card just settled under the question's bubble, the pointer faded, nobody speaking yet
- hero_prop: "Which regions missed their on-time delivery target last week?"
- camera: locked — the whole recorded screen at scale 1; the typed line and then the 52 real frames of the send are the only motion
- seam: hand-off → 06 (one take: the last frame of the send is the settled answer)
- caption: none — lane: drop (the typed question is the caption)
- constraint: the scene types nothing — the typed line is the recording's own pixels; a plate in the composer's own colour lifts off it as the words are spoken, and the lane draws its caret at the edge of that plate; no paraphrase — the spoken words are the typed words; the wait for the answer plays at the speed it was recorded and nothing is spoken over it
- why: the hero prop — the same question, now typed where the data already is
- type: evidence
- persuasion: demonstration
- beat: anticipation

## Beat 06 — The answer (36.5–42.3, ~5.8 s)
- phase: answer
- real: recorded
- clip: answer
- picture: product
- continues: 05
- voice: assistant
- vo: "Three regions missed their on-time delivery target last week: West, North and Central."
- screen: the settled answer card on the whole chat screen, read aloud by the product's own voice; an outline FADES in on its figure "3" as the figure is said; a marker runs over the two lines of the sentence it opens
- start: the answer card on the whole chat screen, the question in its bubble above it, nothing marked yet
- end: the same screen with the marker on the answer's two lines, just before the closing card starts to fade in over it
- hero_prop: "Which regions missed their on-time delivery target last week?"
- callback: 05
- camera: locked — the whole recorded screen at scale 1, held; the outline and the marker are the only things that move
- seam: dissolve 0.5 s → 07, ending on the first word of the close (the closing card fades in over the answer; nothing moves)
- caption: none — lane: drop (the answer card shows the sentence the voice reads and a marker is drawn over it as the voice starts to read it; a caption plate under the card would say the same words again, in larger type than the product's own; the line is in out/caption_groups.json, with the spoken "Three" as the 3 on the card)
- constraint: the outline sits on the claims.json figure and nowhere else; the marker is on the product's own words; nothing else sits over the console, so no caption plate either; both are gone before the dissolve opens
- why: the proof — the answer to the same question, with the figure the notebook showed, from data the team already trusts
- type: proof
- persuasion: demonstration + trust (the same figure on both screens)
- beat: relief

## Beat 07 — Close (42.3–50.8, ~8.5 s)
- phase: close
- real: recreated
- picture: card
- voice: narrator
- vo: "The answer comes from the same governed tables as the notebook. On Monday morning, the operations lead has it before the first meeting."
- screen: closing card: the title "The answer comes before the first meeting." has its first three words inked as the card fades in and its last four land as they are spoken; between the two the lockup's kicker "From data the team already trusts" (22 px, the card's ink-soft) lands as the first sentence ends; the rule DRAWS on "meeting"; sub "Acme Console"
- start: the closing card fading in over the answer, the words "The answer comes" alone on it
- end: the full lockup — kicker, "The answer comes before the first meeting.", the drawn rule and the sub "Acme Console" — still, the credit in the footer
- callback: 01
- payoff: the-day
- breather: yes
- motion: the first three words of the title ARRIVE while the card fades in, power3-out 0.55 s; the kicker RISES 12 px on wt(close, "notebook"), power4-out 0.4 s, so the card is never still for five seconds while the narrator speaks; the last four words ARRIVE on their own words; the rule DRAWS 0.5 s on wt(close, "meeting"); the sub RISES 16 px; then the card HOLDS for the 3.6 s tail — nothing moves while the credit lands
- hold: 0.7 (FILM.holds "close": the lockup is complete by the end of the narration and holds through the 3.6 s tail while the credit lands)
- camera: static
- seam: end — the mandatory credit is stamped by build_film.py in the footer
- caption: none (the card prints what the line says)
- constraint: no scale creep, no glow, bottom 120 px free for the credit
- why: the film ends on what the operations lead gains — the answer to the Monday question, from data the team already trusts, before the first meeting
- type: close
- persuasion: the outcome in the customer's terms
- beat: resolve
