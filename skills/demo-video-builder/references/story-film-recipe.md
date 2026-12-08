# Kinetic Story Films

Use for a cinematic, narration-led customer or industry film: a business situation becomes a problem, product work
changes the decision, and the outcome resolves the opening. This is a treatment of the existing production pipeline,
not a new renderer. Honor the requested duration, evidence requirements and creator-credit preference.

Two references hold the rules this treatment works inside. What a film has to contain is in `story-structure.md`:
the problem, the capability, the proof and the result of every product beat, the sourced line about today, the
outcome, the hard length cap. How its narration is written is in `narration-writing.md`, the one standard; its
sections 5 and 10 say which voices narrate and how the check is told.

## Choose the Story and Its Length

Take the audience, decision, systems, approved media and desired outcome from the existing brief, including prose.
For a generic industry demo, use an operator role and an industry title. A customer name, website and logo are optional.
For a customer film, inspect approved public branding and visible computed styles; record colours, type and asset
provenance. Public availability alone does not establish reuse rights. With no brand assets, choose a shipped skin.

Write the cause-and-effect chain before listing product features. Select only the connected capabilities that prove
it. The chain has four fixed points. The film says in one sourced sentence how the work is done today, taken from
the `## Today` section of the brief. Every recorded product beat states its problem, its capability, its proof and
its result. A measured time is proof and is said where the answer appears. The close says what changed for the
customer, in the customer's own terms (the brief's `outcome`).

An illustrative two-minute allocation is 12 s of context, 15 s of pressure, 15 s of architecture, 63 s of real
product work and decision, then 15 s of outcome/close. These total 120 s including transitions. Longer requested films
can expand the investigation, comparison, approval/action and everyday-use beats; never expand two minutes to five
just because a reference film is longer. Existing verified narrative details are inputs, not another questionnaire.
The length is a hard cap: answer `max_length_s` in the brief, and run `python tools/budget.py` on the script before
any voice is made. It says whether the script fits with the tail, and what to cut first when it does not;
`storyboard.py check --build` and the QA row `length cap` refuse a film over the cap.

The `customer-story` template is deliberately calm. For an explicitly kinetic brief, follow `commands/new-film.md`
using the base production scaffold, then author the story beats and choose a suitable medium/high motion skin.
Treat the sample scene as scaffolding, not delivered content. Do not inherit the calm template's no-kinetic,
quiet-only-SFX rules and then describe the result as cinematic. Change the treatment coherently: brief, design,
storyboard, skin, seams, captions and audio settings must agree. This is not a new `--template` value.
Say how much motion the audience accepts in the brief's `register` (`boardroom`, `product` or `showreel`); the QA
row `look register` holds the scene to it (`motion-register.md`). A kinetic treatment lives in the authored scenes:
cards, titles, diagrams. The recorded product screens are not part of it. The product camera of a new film is
locked, so each recorded screen is shown whole at scale 1 (`product-camera.md`).

## One Story, One Evidence Ledger

Use `claims.json` as the source of truth for narrative figures: its `values` feed counters/charts and its `claims`
link the spoken phrase to evidence. Record the unit, the scenario assumptions and the `status` of each value
(`measured`, `chosen`, `modelled` or `illustrative`). Technical timings, camera coordinates and scene indices are not
business facts.
Do not introduce a second manually maintained `facts.json`. If supplied facts exist, import and reconcile them once.
Derive any scene data module from the ledger, and check narration against it before synthesis.

v5.3 checks the ledger in both directions (`claims-and-wording.md`). Every claim listed is spoken and sourced, and
every number and every absolute word the film speaks, captions or draws is listed with a source. A measured time
says where its clock starts (`zero_point`), how many runs were counted (`runs`), their `range` and which run is
shown (`shown_run`). `python tools/wording_sheet.py` lists every sentence, caption and on-screen string with these
findings before a long render.

Choose three to six meaningful figures, not a screen full of metrics. A dramatized starting condition is listed as
`illustrative`; a claimed improvement needs a comparable baseline and a verified result. Synthetic input data does
not make an invented model metric or agent answer valid. What the film labels on screen (synthetic data, a rebuilt
interface, a time-lapse, a draft mark, small print on the close) is a decision recorded in the brief's `labels:`.
None of the five has a default, and the QA row `labels policy` holds the scene to the answers.

Prefer the full product name in audience-facing narration and titles (for example, "Acme Data Cloud"), and lock the
names in `glossary.json`. Preserve the actual names and text in recorded UI, code and identifiers. Avoid invented
people or customer adoption claims. Explain "zero copy", automatic ontology generation, optimality or agent execution
only when independently supported by the implementation/evidence; these are not default title cards.

## Build the Acts on the Narration Clock

| Story beat | Visual treatment | Evidence and timing |
| --- | --- | --- |
| Context | Camera footage or stills that are on record in the media ledger; readable location/industry title; on a locked film the footage holds still (no push, no drift) | Establish the operator's decision and one relevant fact, and say in one sourced sentence how the work is done today; no invented customer branding |
| Pressure | A queue, deadline, threshold or timeline visibly changes; one counter lands | Illustrative figures are listed as `illustrative` in `claims.json`; whether they carry an on-screen tag is the brief's `labels` decision; the change lands on its spoken word |
| How data becomes useful | Systems and data objects connect into the actual pipeline/model/semantic relationships | Animate outside the product screen; distinguish implemented links from a proposed design |
| Work and decision | Real notebook, run, pipeline, lineage, model comparison or agent interaction | Each beat states its problem, its capability, its proof and its result. Show the whole recorded screen, let the action play, hold the result, and lead the eye with a marker on the product's own text or with the page's own scroll |
| Action and consequence | Real authorized execution and receipt, or a next step that the narration says is proposed | An animated approval click never proves a real approval or execution |
| Outcome and close | Before/after or supported result, steady closing frame | The last narrated line says what changed for the customer in the customer's own terms; a measured time is proof and was said where the answer appeared; hold 3-4 s inside the length cap; honor creator_credit |

Use two or three purposeful voices: narrator for stakes/transitions, operator for the business question, and guide
for product explanation. An agent voice is optional and must quote/paraphrase a verified answer faithfully; never
add agent dialogue solely to use a third presenter. Audition the opening and one numeric result before full synthesis.
Keep warm, engaged delivery, actual-audio transcription and clean speaker handoffs. Which voices narrate and how
each one speaks is in `narration-writing.md` section 5; list the voices that do not narrate (the operator's
question, an agent's answer) under `qa.json` `narration.verbatim_voices` (section 10). A guide who explains the
product narrates, so the guide stays off that list.

The script is checked and signed off before any speech is made. Run `python narration_lint.py`, read the script
aloud in order, then record that with `python narration_lint.py approve --by "<name>"`. The check counts devices and
catches what a voice cannot say; it cannot hear, so the read-aloud is never skipped. In a project whose `qa.json`
carries a `narration` block the generator refuses a script that fails the check.

Generate word timings with the existing narration tools. Anchor emphasis, reveals and counters to resolved word
cues, using occurrence/context when a word repeats. A lead-in is one shared timeline offset, applied once to all
voices, captions and visuals. Group captions into short readable phrases (about 6-11 words), never across a speaker
or phase, respecting the selected caption style's stricter `maxWords`. Reconcile recognizer tokens with the approved
script before word lookup; inspect punctuation in the existing caption configuration without moving timestamps.
Use the existing captions and timeline modules. A caption burned in over a product screen lies on a blank part of
that screen, or its phase is dropped from the lane; a dropped phase is in no caption file the build writes
(`captions-and-overlays.md`).

Once the picture is keyed to the words, a wording change is a locked revision (`narration-writing.md` section 9).
`python narration_lint.py --against <the script the picture was cut to>` lists the cue words, lengths, figures and
names the change would break. `python tools/revoice.py <scene> --hold` then re-voices only the changed lines and
keeps every start, and `python qa_film.py --profile words` runs the wording gates again. After a re-voice run
`python tools/ledger.py adopt` (in a project that keeps a media ledger the tool names that step): the narration
track changed, and the QA row `media ledger` fails a record that no longer matches its file.

## Motion and Sound Direction

- Use the existing `lib/typo.js`, `blocks2.js`, `charts.js`, `annotate.js`, `reel.js`, `camera.js` and `seams.js` devices.
  Pick devices by meaning: a threshold breaks when pressure rises, connectors draw when sources join, a counter
  settles when the result is named. Avoid an effect on every noun.
- Keep real product pixels untouched. Brand grading belongs only on camera footage and recreated explanatory art.
  Any video that is not the product recording is third-party until its licence, what it shows and who is in it
  are on record (`third-party-footage.md`).
  A measured recreation is still a recreation; if the engagement requires live product capture, it cannot replace
  missing agent, chat, workflow or action evidence. Whether a rebuilt screen or a concept sequence carries an
  on-screen tag is the brief's decision (`labels.rebuilt_interface`); the delivery notes list every rebuilt screen
  either way.
- Use a small motion vocabulary on the authored scenes: rise and settle, short staggers, and at most two or three
  join styles. An element that has arrived stays put; continuing motion belongs to content that is really changing
  (a count, a stream, a scroll). The focal element moves first, the delay between items is shorter than one item's
  animation, and an exit is 40 to 50 percent shorter than its entrance. Animate together only properties with the
  same intent. A camera move needs a destination. Passing the target and settling back is for physical objects
  only (`motion-doctrine.md` Part 5). Ordinarily leave several seconds between large accents. One slam or reveal
  earns more attention than repeated bursts. Rich art direction does not require a dark palette, decorative
  particles or continuous drift.
- A new film locks the product camera (`"product_camera": "locked"`, `product-camera.md`). Every recorded product
  screen is shown whole at scale 1, with no push, drift or zoom, and the eye is led by marker highlights on the
  product's own text and by the page's own scroll. Product shots on one surface are joined by a cut; a time skip or
  a change of surface is joined by a short dissolve; a seam that scales or moves the footage fails a locked film
  (`joins-and-page-fades.md`). Camera footage on the lane does not push or drift either, and a still that needs
  life is a living still (`living-still.md`). Where nothing happens on a product screen, let real action carry it:
  run the scroll, step the highlight, cut to real footage, or shorten the beat and its words. A camera move is not
  a remedy. `establish-push` (the whole screen first, then one push) is the legacy policy, kept for a film that
  asks for it. For every join inspect both sides, including full-frame coverage when the design relies on a
  covering stinger.
- Score the emotional change: restrained tension under the problem, space around proof, and a small lift at the
  verified outcome. Use the existing carved bed, envelopes and synthesized SFX; keep speech-word guards and ducking.
  Do not copy fixed dB gains from a reference: source levels differ. Measure the mastered mix and the final words:
  `python audio/sound_sheet.py` lists every sentence, pause, effect and bed part of the built film, measured and
  not heard (`voice-check.md`). On a film with no music bed the QA row `wordless hold` warns on a silent gap over
  2.0 s and fails one over 2.5 s; a deliberate silence is declared with `"silent": "<reason>"` on the phase
  before it.
- Localize and license fonts before rendering. Keep the plugin's stronger readability floor, responsive caption
  safe zones and letter-spacing conventions; never copy a reference's fixed pixel bands onto a different stage.

## Reuse and Verify

Reuse `tools/ref_study.py`, `brand_kit.py`, `storyboard.py`, `pilot.py`, `fonts_localize.py`, `check_cues.js`,
`render_frames.js`, `build_film.py`, `qa_film.py` and the existing gates. If a reference names an engine or an API
that is not in this plugin, verify it exists before calling it. None is required for this treatment.
Independent assets or scene modules can be authored in parallel after agreeing on the shared clock, ledger, palette,
safe zones and join times; final timing/mix/integration remain one coordinated build. Start with one render worker.

Before a full render, inspect a small style sheet and a 10-15 s pilot containing context, a representative real
product beat, one transition and a speaker handoff. It must establish audience relevance, legibility, motion and
voice/music balance. Choose the treatment internally when the requester has delegated direction; do not require
another questionnaire or invent human sign-off. A pilot that feels like disconnected slides needs reworking.

Build that mixed pilot as a small separate production project with two or three short narration phases using
`build_film.py` (`--autonomous` only for delegated production), the selected provider, licensed bed, SFX and captions. Author its own brief/storyboard/claims with
the short duration; do not mutate the full-film plan. Reuse verified media and voices, then transfer the selected
style/settings to the main project. `tools/pilot.py` is only a silent A/B look comparison and is not this acceptance
pilot. Never synthesize the scaffold's default cloud voices without approval: configure the selected provider first
and use `doctor.py --offline` when its external speech probe is not authorized.

Use `tts_providers.verify_audio_content(text, path, language)` for every provider's takes and the final mixed
narration (or extracted phase windows), followed by listening and exact checks of names/figures. Its similarity
threshold is a screening check, not proof that every figure is right. Load the local ASR model before synthesis;
a verifier setup failure is not a reason to change speech provider. Set `FDE_WHISPER_MODEL_PATH` to the approved
downloaded model directory when using a pinned/offline model.

On the finished film the content-transcription gate is the pair of QA rows `voice heard` and `voice sync`
(`voice-check.md`). They run when `qa.json` carries a `voice_check` block and a local model folder is configured:
`voice_check.model`, else the same `FDE_WHISPER_MODEL_PATH`. A finding of `voice heard` fails only with a model of
the small size or larger; a tiny or a base model lists the same findings as warnings. `voice sync` is judged with
any model. Without a model both rows say `warn: not run`.

Keep `BRIEF.md`'s `credit` field consistent with `film.json`: use `credit: none` when `creator_credit=false`.
For delegated creative direction, deliberately set `qa.json`'s `review_lock` to `off` and document the agent's pilot
decision; do not manufacture a human signature. If human review was required, keep `review_lock: require` and wait.
The read-aloud sign-off of the narration follows the same rule: a run in which nobody read the script aloud records
`python narration_lint.py approve --by "<the agent's run>" --delegated`, which never stands for a person, and passes
`--autonomous` to the generator.
Do not disable technical, evidence, privacy or audio gates.

Run the film doctor after project dependencies are installed. Verify Puppeteer/Chrome, software WebGL2 when used,
project-local JS libraries, fonts, local ASR model, FFmpeg filters, disk and memory. Browser control alone does not
prove the render environment works. Keep scenes pure functions of time; no scene randomness, wall-clock timers or
CSS animations. Compare repeated short renders with the same browser, fonts, assets and worker count; do not
promise byte identity across arbitrary machines/encoders. Use the existing determinism gate for the final project.
Scene `__seek`/`__step` callbacks must return nothing or a finite frame-decode promise, never a paused GSAP timeline:
GSAP timelines are thenable and can make the renderer wait indefinitely.

Delivery requires the evidence, privacy, captions, motion, audio, narration, content-transcription and applicable
credit gates, plus a complete viewing of the final mix. Explicitly report unavailable capabilities, proposed actions
and any QA still incomplete. The recipe improves production decisions; passing technical checks alone does not
certify taste. Look at the frames wherever scenario figures appear and hold them against the brief's label answers:
`labels policy` reads the scene sources, not the pixels.

A film is a draft until its owner approves it. `python tools/deliver.py --approved-by "<the owner's words>"` moves
one verified copy to the delivery folder and writes the approval into `DELIVERY.md`. Before a public release,
`python tools/release_check.py` writes a report in three parts: no blocker, fix first, only the owner can confirm.
It never says a film is safe (`public-release-check.md`). The last steps run in this order: export, release check,
deliver. When the brief answers `labels.draft: true`, the scene draws a Draft mark while `film.json` `status` is
not `approved` (the build stamps nothing), and `deliver.py` refuses a film built that way. The status is read
trimmed and without regard to capitals. The build records, for every render, whether the picture carries the
mark: in the take (`out/takes.jsonl`) and, the moment the render ends, in the receipt beside the picture
(`out/seg_<name>.render.json`). A build with `--skip-render` keeps the value of the picture it reuses, so a film
whose picture carries the mark is refused whatever `film.json` says by then. The order is then: review the draft
with the mark, get the approval, set `"status": "approved"` in `film.json`, render and check the film once more
(`python build_film.py`, not `--skip-render`), and deliver.

## Rebuild and Retention

For a film rebuild, dated real captures and matching execution receipts may be reused when they still prove
the requested story. Disclose reuse; do not call it a fresh live run. Record capture dates and local receipt
references in claims provenance and redacted delivery notes. Recheck that
the evidence supports the intended product/version claims; recapture when a current-state claim needs it.
Recapture is live activity and requires the same authorization as other live work. Without it, omit the
current-state claim or qualify the evidence as of its capture date; do not log in or rerun workloads implicitly.
A recorded screen that is held is shown as it was recorded: do not pass low-rate screenshots off as smooth new
interaction, and do not add a camera move to give a held screen life. What the film labels on screen, a shortened
wait included (`labels.time_lapse`), is the brief's decision. Preserve
real pointer evidence; never invent clicks. Keep configuration, evaluation, deployment and realized outcomes
distinct in both script and claims. Omit unavailable components rather than inventing a successful result.

Give each voice a role in the conversation, not equal airtime. Let the score rise between lines and land a
small number of word-safe transition cues. Reject or regenerate a cold/garbled performance before adding
tempo processing; ASR similarity alone does not validate pronunciation, warmth or the exact spoken number.

Review OCR false positives in their exact source context. Keep the original findings, review reasons and
source/frame hashes; never suppress all matches for a short company name or call a sampled scan full-frame.
Keep raw OCR text and denylists internal; deliver only redacted review summaries with no leaked identifiers.
Only reuse cached OCR when the decoded pixels match, and bind final QA reports to the delivered MP4 hash.
An alternative OCR backend is not a pass of another backend's validator; state actual coverage and limitations.

After acceptance, prune superseded exports and regenerable frame/render caches only when authorized.
`python tools/clean.py` lists what can be made again; `--delete` removes only that, and older drafts or takes go
only when `--include` names them (`disk-and-cleanup.md`). Keep
the accepted master, captions, claims, QA/review evidence, source captures, approved voice takes, media licenses,
scene/build scripts and dependency lockfiles. Remove references to deleted projects before pruning them.
