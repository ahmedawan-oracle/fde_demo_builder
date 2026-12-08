# Film template — customer story

**When to use it.** A 90–150 s film with a person in it: a team, a Monday, a question that used to cost a day.
Watched with the sound on, often in a bright room (an executive briefing, a conference session, a customer's
own all-hands). The grammar is calm: long product beats on the whole recorded screen with no zoom, one figure per
beat, a before/after that is pixel-exact on both halves, and a closing card that holds still. Nothing glows.

**Not for:** a passer-by screen (use `booth-trailer`), a feature tour (use `feature-walkthrough`) or a case made to
a decision maker (use `pitch`).

## What is pre-wired

| File | What it fixes |
|---|---|
| `STORYBOARD.md` | nine beats, 120 s: open on the customer → the situation (real) → the turn → the work where it lives (real, chapter) → the question (real, hero) → the answer traced (real) → what changed (before/after) → the team today (real) → the outcome; an example narration line in every `vo:` bullet |
| `seams.json` | a dissolve on every join: each card meets a product screen, and the work gives way to the question on a change of surface; no row scales or moves a product screen, and there are no `gl` rows — a story is not a trailer |
| `captions.json` | `ink` lane (dark ink on a light plate). The burned-in lane shows one line, the analyst's in beat 08 (`today`): no screen spells it out, the screen holds still, and the beat's caption line in the storyboard has a `<…>` for where the screen is blank under the lane. Every other phase is `drop`: the cards carry their words or figures, the pages of beats 02 and 04 scroll under the lane, the typed question is its own caption, and the product screen shows the answer the voice reads. A caption over a recorded screen lies on a blank part of it or is not burned in. No karaoke, no kinetic. `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --all` writes a caption file with every line, the dropped ones too |
| `skin.json` | `skins/paper.json` — warm paper ground, serif display, oxblood accent, `calm` profile. Light ground: the head fade opens from the paper, never from black. `noir.json` is the dark alternative |
| `film.json` | v5.3 keys: `genre: proof`, `max_length_s: 150` (the hard cap, tail included), `product_camera: locked`, `register: product`, `status: draft`, `glossary: glossary.json`, and `destination`, `labels` and `delivery` as the fictional example brief answers them (internal; the data tag of the title card and no tag on a rebuilt screen; the draft is `out/Acme_Customer_Story_DRAFT_v1.mp4`); `.ass` sidecar, chapters on (acts become chapters, no merge: nine beats over 120 s give ≥ 3 chapters of ≥ 10 s), SFX on but quiet (−18 dB bus, whoosh and tick only — no impact, no riser), bus chains, bed breathe only (no swell) |

## Grammar (what the viewer sees)

- **Open** a still card in the skin's serif, one line built slowly (`TYPO.centerBuild`, 0.6 s power4.out), the honesty line spoken and shown.
- **Real beats** 12–20 s each on the whole recorded screen at its own size: no push and no staged window (`product_camera: locked`); the page's own scroll and a marker highlight on the product's own words lead the eye; hold ≥ 2.5 s.
- **The question** the typed words are the spoken words, so the typed line is its own caption and the caption lane shows nothing over it.
- **The answer** a marker underline on the spoken figure, on its word, never across other product text; the figure is a claim.
- **What changed** `COMPARE.wipe` or `split` of two real stills (both halves pixel-exact) with `BL2.countUp` on the before/after claims; `CHART.bars` only over `claims.json` values.
- **Close** the outcome in the team's own terms, spoken over a still card with the outcome's figure; `TYPO.lockup`, hold; the credit lands on the still read.

The `calm` profile forbids rack focus and keeps every entry at 0.6 s; the gates hold the film to it.

## Joins (which one is used where)

| From → to | Join in `seams.json` | Why |
|---|---|---|
| 01 open → 02 the situation | dissolve, 0.5 s, ending on the cut | a card gives way to the product screen |
| 02 the situation → 03 the turn | dissolve | the product screen gives way to a card |
| 03 the turn → 04 the work | dissolve | a card to the product; the chapter starts on the cut |
| 04 the work → 05 the question | dissolve | a change of surface: where the analyst builds, then where the end user asks |
| 05 the question → 06 the answer | hand-off (`seam: true` in `shots.js`, no row) | one take, no cut |
| 06 the answer → 07 what changed | dissolve | the product to a card |
| 07 what changed → 08 the team today | dissolve | a card to the product |
| 08 the team today → 09 close | dissolve | the product to a card |

The camera is locked, so no join scales or moves the product screen: the seam lint refuses such a row when the timeline
is exported, and `camera locked` fails it (`references/joins-and-page-fades.md`). Two shots of one surface with nothing
skipped between them join on a cut row (`"type": "plain", "technique": "cut"`). A card that leaves through a dissolve
fades during its last half second, so its hold row ends where the dissolve opens (`FILM.holds`: `t1: P.before - 0.5`);
a card that arrives through one is drawn from half a second before its cut, so its block starts there. In the scene a
card that dissolves into the product has the incoming shot drawn under it while it fades (`lane.lead(SHOTS, t)` names
the shot); `SEAM.dissolves()` gives each window (`references/joins-and-page-fades.md`, "What draws it").

## Story fields (v5.3)

Every recorded beat carries `problem:`, `capability:`, `proof:`, `result:` and `surface:`; the answer (06) says
`continues: 05`. Beat 02 shows how the work is done today: its narration uses the sourced sentence from
`BRIEF.md ## Today`, and its `capability:` is what the existing tool already does well (`## Already covered`), so the
film concedes it before it claims the gap. Beat 02 sets up what the old way costs (`setup: the-day-it-cost`) and beat 07
pays it off with the before and the after. Beat 09 says the outcome from `BRIEF.md`; `tools/storyboard.py check` warns
when it does not, and `check --build` fails while a `problem:` or `result:` still holds its placeholder
(`references/story-structure.md`). When the project has a `PROOFMAP.md` (the scaffold's copy belongs to the sample
film), rewrite its rows for these beats: the check warns about a row marked shown in a beat that is not recorded here.
`register: product` allows no effect over the product screens: no reveal device and no shader seam across a product
shot; a lamp or a sweep on a card passes. Answer `register: boardroom` in the brief for an executive room
(`references/motion-register.md`).

## Narration (the example lines)

Every `vo:` bullet of `STORYBOARD.md` holds an example line in quotes and a `<…>` note that says what the line has to do.
The nine examples tell one fictional Acme story, the Monday question about late deliveries, in the manner of
`references/narration-writing.md`: the analyst says what the notebook already does well before naming the wait, the
measured time is said in the beat after the answer, with its baseline first, and the close says what changed for the
operations lead. They pass `python narration_lint.py` in the `product` register with no waiver. Write your own line
between the quotes, word for word as `vo_script.py` has it, and delete the note, or write `vo: @script`. Delete every
note before the narration is made: once the measured phases exist, `tools/storyboard.py check` counts the words of a
note as spoken, and a beat that then reads faster than 3.4 words a second fails. The analyst speaks more words than the
narrator in this shape, so tell the check who narrates: list the people and the product's answer under `qa.json`
`narration.verbatim_voices` (`analyst`, `lead`, `assistant`).

## Using it

`/new-film <name> --template customer-story` applies its planning files over the base scaffold. Then:

```
python tools/skin_apply.py skins/paper.json
python tools/brand_kit.py --from-skin skins/paper.json --sheet out/style_sheet.png
python tools/storyboard.py check STORYBOARD.md
python tools/brief.py BRIEF.md --seed-film --write     # after the brief is answered: register, destination, labels, delivery
python narration_lint.py                               # the script against the narration standard, before any voice is made
python tools/budget.py                                 # the script against the 150 s cap, before any voice is made
```

Studio taps for the review pack: `out/taps/NN_<label>.jpg`. Everything here is fictional (Acme, synthetic data); a real
customer's data appears only with their approval, and then the honesty line and the brief's `labels.synthetic_data`
answer change to say so. The credit line is never reworded or moved.
This is a planning skeleton. Adapt `vo_script.py` and `scenes/shots.js` to its phase and visual vocabulary before
rendering; the untemplated scaffold is the out-of-box Acme render sample.
