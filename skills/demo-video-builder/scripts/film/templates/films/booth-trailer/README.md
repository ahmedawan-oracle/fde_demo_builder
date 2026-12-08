# Film template — booth trailer

**When to use it.** A 30–45 s film for a screen that nobody is listening to yet: an event booth, a lobby wall, a
LinkedIn feed. One product, one hero question, one figure that lands. The viewer decides in the first four
seconds whether to stop walking, so the grammar spends its energy at the open and the proof, and holds still
everywhere else. Loops (the `booth_loop` export pads the tail so the restart lands on the head fade).

**Not for:** a story that needs context (use `customer-story`), more than one feature (use `feature-walkthrough`), or
a case made to a decision maker (use `pitch`).

## What is pre-wired

| File | What it fixes |
|---|---|
| `STORYBOARD.md` | six beats, 36 s: cold open → title → the product, whole screen → the answer lands → the measured result → the outcome; every field filled with this template's grammar, and an example narration line in every `vo:` bullet — change the words, keep the shape |
| `seams.json` | the joins of a locked film: a dissolve from the title card into the product, a plain cut between the two product shots, cut-the-curve on the current (leftward) between two cards, ONE `gl` accent (`flashWhite`, cause `impact`) into the proof card; nothing else is allowed, and no row scales or moves the product screen |
| `captions.json` | default style `keynote` (the skin's); the burned-in lane shows one line, the close, in `kinetic`: the outcome is spoken over the lockup and the card does not print it. Every other phase is `drop`: the cards carry their words or their figure, the typed question is its own caption, and the product screen shows the answer the voice reads. A caption over a product screen lies on a blank part of it or is not burned in. A booth often plays without sound: `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --all` writes a caption file with every line, the dropped ones too |
| `skin.json` | `skins/ember.json` — warm near-black ground, ember accent, `high` motion profile, keynote captions. `signal.json` is the light alternative |
| `film.json` | v5.3 keys: `genre: proof`, `max_length_s: 45` (the hard cap, tail included), `product_camera: locked`, `register: showreel`, `status: draft`, `glossary: glossary.json`, and `destination`, `labels` and `delivery` as the fictional example brief answers them (internal; the data tag of the title card and no tag on a rebuilt screen; the draft is `out/Acme_Booth_Trailer_DRAFT_v1.mp4`); captions `.ass` sidecar on, chapters on (`--merge` because the film is under 60 s), synthesized SFX on (whoosh on cuts, one impact per act, tick on the figure landing, riser into the proof), bus chains on, bed breathe at seams |

## Grammar (what the viewer sees)

- **0–5 s** the customer's problem in one plain line, built word by word (`TYPO.centerBuild`), one figure counting up to the spoken number (`BL2.countUp`), a `GL.chromaSplit` only if the words earn it.
- **Title** three seconds, shard or lockup (`T3D.shardTitle` / `TYPO.lockup`), honesty caption under it.
- **Product** the whole recorded screen at its own size for the whole beat: no push, no zoom (`product_camera: locked`); redrawn cursor if telemetry exists; a marker highlight on the typed question; the typed question is its own caption, so the caption lane shows nothing here.
- **Answer** the whole recorded screen; a marker highlight draws across the spoken figure on its word, and nothing else is drawn on the product.
- **Proof** the one card that may glow: `BL2.countUp` landing on the word, `LIGHT.bloom` on the card, `DEPTH.planes` behind it; the only `gl` seam of the film brings it in.
- **Close** the outcome in the customer's terms, spoken over `TYPO.lockup` and captioned in the lane (`kinetic`), the one caption the film burns in; the card then holds still; the creator credit, when the brief keeps it, is stamped by the build.

Scarcity rules the gates enforce: one accent seam, one slam, one hero per beat, no SFX within 0.15 s of a word.

## Joins (which one is used where)

| From → to | Join in `seams.json` | Why |
|---|---|---|
| 01 cold open → 02 title | cut-the-curve, leftward | two cards: the card technique |
| 02 title → 03 the product | dissolve, 0.5 s, ending on the cut | a card gives way to the product screen, which arrives whole and still |
| 03 the product → 04 the answer | cut (`"type": "plain"`) | one surface and the take goes on: give the two shots one `run` id in `shots.js`, or `camera locked` warns that the cut changes the surface; make it a dissolve when the wait for the answer is skipped |
| 04 the answer → 05 the measured result | `gl` flashWhite, 0.3 s | the one accent of the film, from footage to a card |
| 05 the measured result → 06 close | cut-the-curve, leftward | two cards |

The camera is locked, so no join scales or moves the product screen: the seam lint refuses such a row when the timeline
is exported, and `camera locked` fails it (`references/joins-and-page-fades.md`). The title card fades during its last
half second, so its hold row ends where the dissolve opens (`FILM.holds`: `t1: P.demo - 0.5`). In the scene the product
shot is drawn under the title card while the card fades: `lane.lead(SHOTS, t)` names the shot, and `SEAM.dissolves()`
gives the window (`references/joins-and-page-fades.md`, "What draws it").

## Story fields (v5.3)

The two product beats are one moment: beat 03 carries `problem:`, `capability:`, `proof:`, `result:` and `surface:`, and
beat 04 says `continues: 03`. Beat 01 sets up what the question costs (`setup: the-cost`) and beat 05 pays it off with the
measured result. Beat 06 says the outcome from `BRIEF.md`; `tools/storyboard.py check` warns when it does not, and
`check --build` fails while a `problem:` or `result:` still holds its placeholder (`references/story-structure.md`).
When the project has a `PROOFMAP.md` (the scaffold's copy belongs to the sample film), rewrite its rows for these beats:
the check warns about a row marked shown in a beat that is not recorded here.
The `gl` accent and the 3D title of this template are not for a boardroom film; under `product` they belong on cards
only, so the accent into the proof card, whose window crosses the answer shot, becomes a dissolve. Answer `register` in
the brief when the room is not an event screen (`references/motion-register.md`).

## Narration (the example lines)

Every `vo:` bullet of `STORYBOARD.md` holds an example line in quotes and a `<…>` note that says what the line has to do.
The six examples tell one fictional Acme story, the operations lead who waits a day to learn which regions delivered
late, in the manner of `references/narration-writing.md`: whole sentences, whose fact it is, the measured result in
the beat after the answer, a close on what changed. They pass `python narration_lint.py` in the `showreel` register with no
waiver; a showreel may keep one slogan as its signature, and the examples use none. Write your own line between the
quotes, word for word as `vo_script.py` has it, and delete the note, or write `vo: @script`. Delete every note before
the narration is made: once the measured phases exist, `tools/storyboard.py check` counts the words of a note as
spoken, and a beat that then reads faster than 3.4 words a second fails. The typed question and the product's answer
are not narration: list their voices under `qa.json` `narration.verbatim_voices` (`lead`, `assistant`).

## Using it

`/new-film <name> --template booth-trailer` applies `STORYBOARD.md`, `seams.json`, `scenes/captions.json`, `clips.json`
and `film.json` over the base scaffold; `skin.json` supplies the path written into `film.json` `"skin"`. Then:

```
python tools/skin_apply.py skins/ember.json          # scenes/skin_data.js + design.md tokens (build_film.py repeats this)
python tools/brand_kit.py --from-skin skins/ember.json --sheet out/style_sheet.png     # look pass: approve before the sketch
python tools/storyboard.py check STORYBOARD.md       # the skeleton passes as a plan; fill the <…> fields, then lock
python tools/brief.py BRIEF.md --seed-film --write   # after the brief is answered: register, destination, labels, delivery
python narration_lint.py                             # the script against the narration standard, before any voice is made
python tools/budget.py                               # the script against the 45 s cap, before any voice is made
```

Studio taps for the review pack go to `out/taps/NN_<label>.jpg` (beat number, then a short label) — `tools/studio.py`
writes them there and `tools/review_pack.py` reads them in that order.

Everything in this template is fictional (Acme, synthetic data). The credit line is never reworded or moved.
This is a planning skeleton. Adapt `vo_script.py` and `scenes/shots.js` to its phase and visual vocabulary before
rendering; the untemplated scaffold is the out-of-box Acme render sample.
