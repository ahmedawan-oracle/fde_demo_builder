# Film template — feature walkthrough

**When to use it.** A 60–120 s film that shows two or three features of one product, each as its own chapter a
viewer can jump to: a release note with pictures, a partner enablement clip, a docs page video. Watched at a desk
with the sound on. The grammar is medium-paced and technical: the whole recorded screen with no zoom, a marker
highlight where the presenter works, a redrawn cursor and a keystroke pill, idle time ramped out, one result card
per feature that lands on the real answer.

**Not for:** a passer-by screen (use `booth-trailer`), a narrative with a person in it (use `customer-story`) or a
case made to a decision maker (use `pitch`).

## What is pre-wired

| File | What it fixes |
|---|---|
| `STORYBOARD.md` | nine beats, 90 s: hook → title → feature one (real, chapter) → result card → feature two (real, chapter) → result card → feature three (real, chapter) → recap → the outcome; an example narration line in every `vo:` bullet |
| `seams.json` | a dissolve into each feature's screen and out of it to its result card, and from the third feature into the recap (each feature cut carries cause `chapter`); cut-the-curve on the current between two cards; no `gl` rows, and no row scales or moves the product screen |
| `captions.json` | `broadcast` lane; the burned-in lane shows the two chapter lines (the hook and the recap) in `kinetic`, each over a card that does not print the sentence. Every other phase is `drop`: the title and the result cards carry their words or figures, the close is spoken over the lockup (the film's one still read, which prints the feature set's name and not the line), and nothing is burned in over a product screen (the typed question of feature one is its own caption, the page of feature two scrolls under the lane, the answer of feature three arrives under it). A caption over a product screen lies on a blank part of it or is not burned in. `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --all` writes a caption file with every line, the dropped ones too |
| `skin.json` | `skins/meridian-dark.json` — charcoal ground, electric teal accent, `medium` profile, broadcast captions. `mint-ledger.json` is the light alternative |
| `film.json` | v5.3 keys: `genre: walkthrough`, `max_length_s: 120` (the hard cap, tail included), `product_camera: locked`, `register: product`, `status: draft`, `glossary: glossary.json`, and `destination`, `labels` and `delivery` as the fictional example brief answers them (internal; the data tag of the title card and no tag on a rebuilt screen; the draft is `out/Acme_Feature_Walkthrough_DRAFT_v1.mp4`); `.ass` sidecar, chapters on (one per feature, no merge), SFX on (tick on landings, ui-confirm on the result cards, one impact per act, no riser), bus chains, bed breathe at seams, caret/cursor telemetry expected (`events.jsonl`) |

## Grammar (what the viewer sees)

- **Hook** one line, `TYPO.centerBuild` on the `medium` profile (0.4 s power4.out); the job the feature does, not its name.
- **Title** `TYPO.lockup` with the feature's name and the honesty caption.
- **Each feature** the whole recorded screen at its own size for the whole beat: no push, no zoom (`product_camera: locked`) → a marker highlight on the line the presenter works in, on its spoken word → `CURSOR` redraw with click rings, `HUD` keystroke pill → the page's own scroll to the next part → `tools/idle_detect.py` ramps spinners and dead air (a wait that plays faster than it ran is a time lapse: mark the shot `time_lapse: true` and answer `labels.time_lapse` in the brief) → hold ≥ 2 s.
- **Result card** `BL2.receipt` or `BL2.decisionCard` lands on the real answer's words (`ui-confirm` on the stamp); `LIGHT.sweep` once per card; it carries the tag the brief answers under `labels.rebuilt_interface`, or none.
- **Recap** `BL2.sceneCards` — one card per feature, cut-the-curve between them, a dissolve from the third feature's screen into the set; the line says what the person at the desk can now do, in full sentences.
- **Close** the outcome in the practitioner's terms, spoken over `TYPO.lockup`; the card then holds still and the credit lands. No reveal device: `register: product` allows no effect over the product screens (`references/motion-register.md`).

## Joins (which one is used where)

| From → to | Join in `seams.json` | Why |
|---|---|---|
| 01 the job → 02 the name | cut-the-curve, leftward | two cards: the card technique |
| 02 the name → 03 feature one | dissolve, 0.5 s, ending on the cut | a card gives way to the product screen; the chapter starts on the cut |
| 03 feature one → 04 result one | dissolve | the product screen gives way to its result card |
| 04 result one → 05 feature two | dissolve | a card to the product; chapter |
| 05 feature two → 06 result two | dissolve | the product to a card |
| 06 result two → 07 feature three | dissolve | a card to the product; chapter |
| 07 feature three → 08 recap | dissolve | the product to the recap cards |
| 08 recap → 09 close | cut-the-curve, leftward | two cards |

The camera is locked, so no join scales or moves the product screen: the seam lint refuses such a row when the timeline
is exported, and `camera locked` fails it (`references/joins-and-page-fades.md`). A feature shown in two shots on one
surface joins them with a cut row (`"type": "plain", "technique": "cut"`), or with a dissolve when time is skipped
between them. A card that leaves through a dissolve fades during its last half second, so its hold row ends where the
dissolve opens (`FILM.holds`: `t1: P.f1 - 0.5`); a result card that arrives through one is drawn from half a second
before its cut, so its block starts there. In the scene a card that dissolves into the product has the incoming shot
drawn under it while it fades (`lane.lead(SHOTS, t)` names the shot); `SEAM.dissolves()` gives each window
(`references/joins-and-page-fades.md`, "What draws it").

## Story fields (v5.3)

Each feature answers a problem: every feature beat carries `problem:` (what the person at the desk cannot do before
this feature), `capability:`, `proof:`, `result:` and `surface:`. Beat 01 sets up the job (`setup: the-job`) and beat 07
pays it off when the third feature finishes it. Beat 09 says the outcome from `BRIEF.md`; `tools/storyboard.py check`
warns when it does not, and `check --build` fails while a `problem:` or `result:` still holds its placeholder
(`references/story-structure.md`). When the project has a `PROOFMAP.md` (the scaffold's copy belongs to the sample
film), rewrite its rows for these beats: the check warns about a row marked shown in a beat that is not recorded here.

Chapters: every feature beat carries `- chapter: <title ≤ 40 chars>`; `tools/chapters.py` snaps each start to its cut and
writes `chapters.vtt` + the YouTube block the share pack carries.

## Narration (the example lines)

Every `vo:` bullet of `STORYBOARD.md` holds an example line in quotes and a `<…>` note that says what the line has to do.
The nine examples walk through three fictional features of Acme Console (the chat, Sources and Schedule) on one job, the
late-delivery report an analyst rebuilds before each Monday review, in the manner of `references/narration-writing.md`:
the presenter names each screen before reading from it, a typed question is spoken exactly as typed, and the close says
which job is now done. They pass `python narration_lint.py` in the `product` register with no waiver. Write your own
line between the quotes, word for word as `vo_script.py` has it, and delete the note, or write `vo: @script`. Delete
every note before the narration is made: once the measured phases exist, `tools/storyboard.py check` counts the words
of a note as spoken, and a beat that then reads faster than 3.4 words a second fails. The presenter and the narrator
both narrate in this shape, so tell the check: write `"verbatim_voices": []` in the `narration` block of `qa.json`.
Without the key the check takes only the voice with the most words as the narrator (the presenter, in the examples),
and the lines of the other voice, the close among them, stay out of the device counts.

## Using it

`/new-film <name> --template feature-walkthrough` applies its planning files over the base scaffold. Then:

```
python tools/skin_apply.py skins/meridian-dark.json
python tools/brand_kit.py --from-skin skins/meridian-dark.json --sheet out/style_sheet.png
python tools/record_events.py capture --out events.jsonl   # while recording (Windows; F8 clap, F9 stop); or accept cursor_track.py proposals
python tools/camera_from_events.py events.jsonl --out out/camera_auto.json   # locked film: proposes highlights and scroll stops, never a push
python tools/storyboard.py check STORYBOARD.md
python tools/brief.py BRIEF.md --seed-film --write      # after the brief is answered: register, destination, labels, delivery
python narration_lint.py                                # the script against the narration standard, before any voice is made
python tools/budget.py                                  # the script against the 120 s cap, before any voice is made
```

Studio taps for the review pack: `out/taps/NN_<label>.jpg`. Everything here is fictional (Acme, synthetic data); `events.jsonl`
is confidential and stays out of the repo. The credit line is never reworded or moved.
This is a planning skeleton. Adapt `vo_script.py` and `scenes/shots.js` to its phase and visual vocabulary before
rendering; the untemplated scaffold is the out-of-box Acme render sample.
