# Film template — pitch

**When to use it.** A film of two minutes at most that asks a decision maker for one thing: a meeting, a pilot, a
first engagement. It states the customer's problem with a sourced figure, concedes what already works, names the
product or service once, shows it working on one recorded screen, gives three measured results, says how it starts
and ends on the outcome and one next step. `film.json` sets `genre: pitch` and `max_length_s: 120`: the cap is hard,
tail included.

**Not for:** showing how the product is used (use `feature-walkthrough`: the technical cut is a separate, longer
film), a story with a person in it (use `customer-story`), or a passer-by screen (use `booth-trailer`).

## What is pre-wired

| File | What it fixes |
|---|---|
| `STORYBOARD.md` | ten beats, 90 s planned: hook → the gap → the name → how it works (the one recorded beat, 20 s) → three measured results (8 s each) → how it starts → the outcome and the next step → lock-up; an example narration line in every `vo:` bullet |
| `seams.json` | a dissolve into the one product beat and out of it; cut-the-curve on the current (leftward) between two cards; no `gl` rows, and no row scales or moves the product screen |
| `captions.json` | `broadcast` lane over the four cards whose line is not printed (the hook, the gap, how it starts, the close); the name card, the three result cards and the lock-up `drop` (their words and figures are on screen), and so does the product beat: the take scrolls under the lane and a marker is on the words being read. A caption over a product screen lies on a blank part of it or is not burned in. `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --all` writes a caption file with every line, the dropped ones too |
| `skin.json` | `skins/cobalt.json` — cobalt ground, one warm yellow accent, `medium` profile, broadcast captions. `slate.json` is the neutral alternative, `signal.json` the light one |
| `film.json` | `genre: pitch`, `max_length_s: 120`, `product_camera: locked`, `register: showreel`, `status: draft`, `glossary: glossary.json`, and `destination`, `labels` and `delivery` as the fictional example brief answers them (internal; the data tag on the product beat and no tag on a rebuilt screen; the draft is `out/Acme_Pitch_DRAFT_v1.mp4`); `.ass` sidecar, three chapters, quiet SFX (whoosh on cuts, tick on the count-up landings), bus chains, bed breathe at seams |

## The shape, with its budget

| Beat | Seconds | What it has to do |
|---|---|---|
| 01 Hook | 8 | the customer's problem as one plain statement, with a sourced figure; `setup:` what the film will answer |
| 02 The gap | 9 | how the work is done today (`BRIEF.md ## Today`, with its source), what already works (`## Already covered`), the one gap that is left |
| 03 The name | 6 | the full name, once, and what it is in one sentence |
| 04 How it works | 20 | the recorded product, whole screen: `problem:`, `capability:`, `proof:`, `result:`, `surface:` |
| 05–07 Three results | 24 | one measured result each: who measured, what, from what to what, with its qualifier; 07 carries the `payoff:` |
| 08 How it starts | 9 | the first step, who takes it, how long it takes |
| 09 The outcome and the next step | 9 | `BRIEF.md outcome`, said to the viewer as what they keep, then one plain invitation |
| 10 Lock-up | 5 | the name and where to go; the voice says the link is on screen and does not read it out |

The plan is 90 s and the film adds a 3.6 s tail, which leaves about 26 s under the cap for the takes that run long.
About 200 spoken words fit the plan at 2.4 words a second. `python tools/budget.py` prints the headroom from the script
alone, before any voice is made, and again from the measured takes; when the film is over the cap it lists what to cut,
in the order the narration standard gives: cut or merge lines, move a line to the screen, shorten pauses and the tail,
raise the rate by 5 percent at most.

## Joins (which one is used where)

| From → to | Join in `seams.json` | Why |
|---|---|---|
| 03 the name → 04 how it works | dissolve, 0.5 s, ending on the cut | a card gives way to the product screen, which arrives whole and still; the chapter starts on the cut |
| 04 how it works → 05 result one | dissolve | the product screen gives way to a card; chapter |
| every other join (01 → 02 → 03, 05 → … → 10) | cut-the-curve, leftward | two cards: the card technique |

The camera is locked, so no join scales or moves the product screen: the seam lint refuses such a row when the timeline
is exported, and `camera locked` fails it (`references/joins-and-page-fades.md`). The name card fades during its last
half second, so its hold row ends where the dissolve opens (`FILM.holds`: `t1: P.how - 0.5`); the first result card is
drawn from half a second before its cut, so its block starts there. If the product beat is cut into two shots on its
one surface, join them with a cut row (`"type": "plain", "technique": "cut"`), or with a dissolve when time is skipped.
In the scene the product shot is drawn under the name card while the card fades (`lane.lead(SHOTS, t)` names the shot);
`SEAM.dissolves()` gives each window (`references/joins-and-page-fades.md`, "What draws it").

## Rules of the genre

- **Every figure has a source and keeps its qualifier.** A result card shows the figure, what was measured, and who
  measured it, on what, when. "Up to", "in the pilot" and "initial" are spoken and shown with the number. Each result
  is a claim in `claims.json` with `status: measured`; a result that is a hypothesis for a named customer is labelled
  as one and stays out of a public cut.
- **Concede what already works.** The gap beat says what the customer's existing systems and people already do, then
  the one thing that is left. A film that claims a gap the customer has already closed is not believed.
- **One recorded product beat.** It proves "how it works" on the real screen and credits the product only with what
  the recording shows. The other beats may be cards; a pitch is not held to the rule that cards fill at most a third.
  When the recording runs on synthetic data, the data tag the brief answers under `labels.synthetic_data` sits on a
  blank area of that screen for the whole beat (`references/capability-labels.md`).
- **The close is the outcome, then one next step.** In a pitch the outcome is what the viewer keeps, said to them
  ("you keep ..."), and the next step is one plain invitation. `tools/storyboard.py check` warns when beat 09 does not
  carry the words of `BRIEF.md outcome`.
- **Speak to the viewer.** The narration speaks to the viewer ("you", "your team") and the team speaks in its own voice
  ("we"); the next step in beat 09 uses one of book, talk, meet, call, ask, see, try, start, contact, visit. With
  `genre: pitch` the narration check warns otherwise (`third_person_pitch`, `no_ask`).
- **Names.** The full name is said in beat 03 and again only on the lock-up, the short form in between; no competitor
  is named; a customer or a person is named only with their approval, and then the film is not a generic cut.
- **Register.** `showreel` allows the full motion kit on the cards. Answer `register: boardroom` in the brief for a
  finance, public-sector or executive room: cuts and quiet highlights only.
- **Proof map.** When the project has a `PROOFMAP.md` (the scaffold's copy belongs to the sample film), rewrite its
  rows for these beats: `tools/storyboard.py check` warns about a row marked shown in a beat that is not recorded here.

## Narration (the example lines)

Every `vo:` bullet of `STORYBOARD.md` holds an example line in quotes and a `<…>` note that says what the line has to do.
The ten examples are one fictional pitch for Acme Console, in the manner of `references/narration-writing.md`: a sourced
figure in the hook, what the viewer's analysts already do well before the gap, the full name in beat 03, three results
with who measured them and on what, and a close on what the viewer keeps and one invitation. They pass
`python narration_lint.py` in the `showreel` register with no waiver. Write your own line between the quotes, word for
word as `vo_script.py` has it, and delete the note, or write `vo: @script`. Delete every note before the narration is
made: once the measured phases exist, `tools/storyboard.py check` counts the words of a note as spoken, and a beat that
then reads faster than 3.4 words a second fails. The presenter of the product beat narrates as well: write
`"verbatim_voices": []` in the `narration` block of `qa.json`, so that the check counts both voices together. Without
the key the check reads the presenter's beat as a line of a person in the film and leaves it out of the device counts.

## Using it

`/new-film <name> --template pitch` applies `STORYBOARD.md`, `seams.json`, `scenes/captions.json`, `clips.json` and
`film.json` over the base scaffold; `skin.json` supplies the path written into `film.json` `"skin"`. Then:

```
python tools/brief.py BRIEF.md                         # answer the brief: genre pitch, the outcome, the three results' sources
python tools/brief.py BRIEF.md --seed-film --write     # register, destination, labels and delivery from the brief's answers
python tools/skin_apply.py skins/cobalt.json
python tools/storyboard.py check STORYBOARD.md         # the skeleton passes as a plan; fill the <…> fields, then lock
python narration_lint.py                               # after every draft of vo_script.py, before any voice is made
python tools/budget.py                                 # after every draft of vo_script.py
```

Everything in this template is fictional (Acme, synthetic data). This is a planning skeleton: adapt `vo_script.py`
and `scenes/shots.js` to its phases and layer names before rendering; the untemplated scaffold is the out-of-box
Acme render sample.
