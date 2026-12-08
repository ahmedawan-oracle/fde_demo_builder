# Customer proof films: story first, product proof second

Use this treatment for a prospect-specific film or a generic industry use case rather than a feature walkthrough.
It applies the production-film pipeline to a customer or industry world, then hands the story to real product evidence.
A customer name, logo and customer engagement are optional. Accept prose-only briefs and preserve free-form
requirements. For a generic demo, use an industry/use-case title and slug; never invent customer branding.
In the `customer-story` template, replace example company names with the industry/use-case title, and interpret
customer beats as industry/operator beats; no example branding survives.

What the film labels on screen is a decision recorded in the brief (`labels:`: synthetic data, a rebuilt
interface, a time-lapse, a draft mark, small print on the close). None of the five has a default. The template's
`film.json` carries the answers of the example brief (the data tag "Fictional company · synthetic data", and no
tag on a rebuilt screen) until `python tools/brief.py BRIEF.md --seed-film --write` writes yours. A generic demo
that keeps a data tag words it for the film, for example "Industry demo · synthetic data", and `labels policy`
checks that the tag text is in the scene. What the narration says about the data is the brief's `honesty_line`.

What the film has to contain is in `story-structure.md`, and how its narration is written is in
`narration-writing.md`.

## Learn craft from a reference, never copy content

Run `tools/ref_study.py measure <reference.mp4>` and record only craft measurements: shot-length range, cut rhythm,
luma/contrast bands, framing, camera movement, and the ratio of story footage to product proof. Then run
`tools/ref_study.py report`; it generates `REFERENCES.md`, which is not hand-edited. Do not reuse a reference's
logos, copy, diagrams, music, claims, or customer data. Write the new film from the current brief and verified
product evidence.

## Treatment

For a kinetic/cinematic brief, use [story-film-recipe.md](story-film-recipe.md) with the base production scaffold.
The `customer-story` template below intentionally uses calm motion; choose it when that is the requested treatment.

Use the `customer-story` scaffold and divide the film into three acts:

1. **Customer world and decision.** Establish the industry, the decision that is currently hard, and one measurable
   consequence. Say in one sentence how the work is done today, with its source: a line of the brief's `## Today`
   section (a link or a publication, `customer-stated`, or `hypothesis`, which a public brief may not use). Use
   approved customer assets or licensed/generated b-roll; do not imitate a product screen. Any video that is not
   the product recording is third-party until its licence, what it shows and who is in it are on record
   (`third-party-footage.md`).
2. **Data-to-agent explanation.** In a few animated beats, show the real architecture or semantic relationships that
   make the decision possible. Every number is in `claims.json`; every system relationship comes from the approved
   design or implementation. Whether synthetic data carries an on-screen tag is the brief's `labels.synthetic_data`
   answer.
3. **Product proof and outcome.** Hand off to the recorded product, each screen shown whole. Every product beat
   states its problem, its capability, its proof and its result (`story-structure.md` section 4). Show a small
   connected sequence of actions and results. Each spoken result links to a receipt or visible product state, and a
   measured time is said where the answer appears. Close on what changed for the customer, in the customer's own
   terms: the brief's `outcome`.

For a 90-150 second film, budget roughly 15-25 seconds for acts 1-2, 65-110 seconds for product proof, and 10-15
seconds for the close. Longer films may expand each act, but product proof remains the majority. A short film should
show fewer complete proofs, not montage a long capability list. The length is a hard cap: the template sets
`max_length_s: 150`, tail included, and `python tools/budget.py` says before any voice is made whether the script
fits and what to cut first.

## Visual and sound language

- Derive a contrast-checked skin from the approved brand kit, or use a shipped default skin when none is supplied.
  Keep product footage in its recorded colours.
- Use one recurring visual idea from the customer domain, one architecture/ontology sequence, and no more than
  three transition techniques. Each product beat shows the whole recorded screen at scale 1, with no push
  (`"product_camera": "locked"`, the template's setting). A marker highlight on the product's own text and the
  page's own scroll lead the eye (`product-camera.md`). The template joins every card and product screen with a
  0.5 s dissolve, and no join scales or moves a product screen (`joins-and-page-fades.md`).
- Keep an instrumental bed across most of the film, carved beneath narration. Place restrained SFX on major act
  changes and evidence landings, outside the spoken-word guard window.
- Use clear narration that explains why the action matters. The screen carries evidence; it does not become a
  background for reading the interface aloud. Each product line names the screen and the problem before the
  capability (`narration-writing.md` section 4).
- Check the script before any speech is made: `python narration_lint.py`, a read-aloud in order, then
  `python narration_lint.py approve --by "<name>"`. The template's README names the voices to list under `qa.json`
  `narration.verbatim_voices` (`analyst`, `lead`, `assistant`): the analyst speaks more words than the narrator, so
  without the list the check takes the wrong voice as narrator. After the picture is keyed, a wording change goes
  through `python narration_lint.py --against <the script the picture was cut to>`.

## Localized captions

When the audience needs another language, translate reviewed caption groups rather than the narration script's
individual words. First render the current groups, then emit a source-locked translation template:

```bash
python tools/captions_ass.py out/caption_groups.json \
  --emit-translation-template captions_<lang>.json --language <lang> --direction rtl \
  --font "Noto Sans Arabic"
```

Fill its `lines` arrays without changing `source` or `source_sha256`:

```json
{
  "_language": "ar",
  "_direction": "rtl",
  "_font": "Noto Sans Arabic",
  "groups": {
    "cg-0": {
      "source": "Original narration cue",
      "source_sha256": "generated by the tool",
      "lines": ["First translated line", "Second translated line"]
    }
  }
}
```

Set `film.json` to use the translation and a single caption lane:

```json
{
  "captions": {
    "config": "scenes/captions.json",
    "burn": false,
    "ass": true,
    "vtt": true,
    "translation": "captions_<lang>.json",
    "fonts_dir": "assets/fonts"
  },
  "exports": ["burn_ass", "share_pack"]
}
```

`build_film.py` refuses a translation with `burn:true` or word overrides, generates the localized ASS/SRT/VTT from
the same cue windows, and `burn_ass` creates the localized master without English captions underneath it. A changed
source cue, unknown group, missing group, more than two lines, or overlong line is a finding, so regenerate the
template after narration changes rather than trusting positional ids.

The template's `scenes/captions.json` keeps one line on the lane (`today`) and drops every other phase: a caption
burned in over a product screen lies on a blank part of it or is left out (`captions-and-overlays.md`). A dropped
phase is in no caption file the build writes, so it is in neither the translation template nor the localized
files. To translate a line, give its phase the fate `rail` first. `burn_ass` then burns it where the lane lies,
so the same rule holds for that burn.

The translator or approved translation provider, glossary, and review status belong in the media ledger. Localize
product and business terms consistently; preserve numbers exactly. Use `tools/fonts_localize.py --local` for a font
that covers any localized text rendered in the HTML scene. For the ASS burn, place the licensed `.ttf`, `.otf`, or
`.ttc` files under `captions.fonts_dir`; the exporter passes that directory directly to libass. Record every font's
licence in the media ledger, inspect mixed right-to-left text/product names/numbers, and review the burn at delivery
size. Do not send confidential narration or customer data to a translation service without approval.

For the narration itself in a second language on the same edit, and for captions in scripts written without
spaces, see `second-language.md`.

## Proof gates

- `STORYBOARD.md` tags every beat `real: recorded` or `real: recreated`; no placeholder ships.
- Every recorded product beat carries `problem:` and `result:` (`storyboard.py check --build` fails without
  them), and the last narrated beat says the brief's `outcome` (`check` warns when it does not).
- A story claim has a `claims.json` entry and a later product/evidence payoff, or it is removed. In the other
  direction, every number and every absolute word the film speaks, captions or draws is listed with a source
  (`claims listed`, `claims sourced`, `absolutes`; `claims-and-wording.md`).
- The narration passes `python narration_lint.py` and carries a read-aloud sign-off before any speech is
  synthesized.
- The film fits `max_length_s` (`length cap`).
- The product section shows complete actions and readable outcomes, with dead waits removed.
- Localized captions cover every shown cue, fit in two lines, preserve figures and product names, and are reviewed
  by an approved speaker or translator.
- Reference measurements guide rhythm and contrast only; `ref_study.py lint` passes.
- Picture, privacy, audio, credit, evidence, and whole-cut review gates pass before export.
- The film is a draft until its owner approves it (`python tools/deliver.py --approved-by "<the owner's words>"`).
  A public film gets `python tools/release_check.py` first: its report has three parts (no blocker, fix first, only
  the owner can confirm) and never says the film is safe (`public-release-check.md`).
