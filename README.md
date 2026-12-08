# FDE Demo Builder

A Claude Code and Codex plugin that turns a **raw screen recording** of a product/customer demo into a
**voice‑narrated, privacy‑scrubbed demo video** — with an optional animated opener/outro —
**entirely from scripts**. No video editor, no manual timeline. Edit a config, run one command, get a
shareable `.mp4`.

There are three flows, each scaffolded by one command (see *Install*): the **v1 demo** from one recording
(*What it does*, below), the **v2 story rebuild** with animated story scenes and a cast of voices, and the
**production film** (v3 to v5.3), in which every product frame is the recording's own pixels on the narration's
clock, real footage and authored scenes carry the story around them, and QA gates check the result. Frames are
rendered by headless Chrome and assembled by ffmpeg on your machine; the narration comes from a text-to-speech
service.

## What it does

Given one screen recording, the pipeline:

1. **Maps** the recording into named "beats" (setup, question 1, answer 1, …).
2. **Cuts the dead air** — the "thinking…", spinner, and loading lags between actions.
3. **Scrubs privacy leaks** — browser chrome (URL/token/bookmarks), usernames, extension badges, internal
   names — by covering/masking them (including *time‑gated* masks for content that scrolls mid‑beat).
4. **Generates the voiceover** with neural TTS (`edge-tts`, Andrew voice by default).
5. **Syncs VO to the screen** — each beat's footage is time‑fit to its narration so words land on the
   on‑screen action; short answers can freeze‑hold; a beat may ask for a gentle push‑in on a dense answer (this
   v1 flow only: a new production film shows product screens whole, see v5.3).
6. **Bookends** with an animated opener/outro (headless‑Chrome render of an HTML/Canvas scene) — optional.
7. **Self‑QAs** — decode integrity, silence gaps, and a frame contact sheet; plus an adversarial QA agent.

Everything is driven by a single `demo_config.py` (one source of truth for beats + narration) and two
scripts (`gen_vo.py`, `build.py`). It's fully reproducible: change the config, re‑run.

## Requirements

| Tool | Why | Check |
|---|---|---|
| **ffmpeg / ffprobe** (≥ 6, built with libx264, aac and libass, and with the filters `colorspace` and `setparams`) | all video assembly, the delivery colour (v5.3: the render converts its frames with `colorspace` and every encode tags them with `setparams`), loudness, caption burn-in | `ffmpeg -version`, `ffmpeg -filters \| grep ass`, `python tools/doctor.py` |
| **Python** (≥ 3.10) + `pip install -r requirements.txt` (edge-tts, Pillow, numpy, **scipy** — hard: SFX synth, voice chain, cursor tracking, idle detection, the leak gate's avatar detector) | narration, extraction, gates, tools | `python tools/doctor.py` (checks scipy too) |
| **Node.js** (≥ 18) + `npm i puppeteer gsap three d3-delaunay` | the deterministic render; the v5 picture libraries, loaded from the project's `node_modules` by relative path (never a CDN) | `tools/doctor.py` → `node libs` |
| *(optional)* `winocr` — **preferred on Windows** (the OS engine: 0.3–0.5 s per frame, 60–100× faster than the bundled model at equal recall) — or `rapidocr-onnxruntime opencv-python-headless onnxruntime` elsewhere | OCR in the leak gate; without an engine the gate warns and still runs its pattern, denylist and badge detectors. The v5.3 rows that read text on frames (`highlight fit`, `claim legible`, `edges clean`, `shot edges`, `name scan`) use the same engine and say `warn:` when none is installed | `python gates/leak_gate.py --selftest` |
| *(optional)* `faster-whisper` | v1/v2 word timestamps; the take check of OCI Speech narration; the QA rows `voice heard` and `voice sync`, which read a local model folder (`qa.json` `voice_check.model`, else `FDE_WHISPER_MODEL_PATH`) and never download one | `python tools/doctor.py` (with a `voice_check` block) |
| *(optional)* `puppeteer-screen-recorder`, `pillow-heif` | v1/v2 bookends; HEIC and HEIF stills in `tools/ingest.py` (ffmpeg reads them when the package is absent). `opencv-python-headless`, when installed, also gives `tools/people_check.py` its face hint | |

A **1920×1080** source recording is assumed throughout (adjust coords if yours differs). Renders run on
Chrome's software GL path by default so the frames are identical on every machine; `RENDER_GL=hardware` is
for previews. Windows 10/11 fonts (Georgia, Cambria, Segoe UI, Arial, Consolas, Bahnschrift) are the skins'
local pairings; `tools/fonts_localize.py --local` keeps a public project free of font files.

## Install

Clone this repo, then add it as a local plugin or through your team marketplace:

```bash
git clone https://github.com/ahmedawan-oracle/fde_demo_builder.git
claude plugin marketplace add ahmedawan-oracle/fde_demo_builder
claude plugin install fde-demo-builder@fde-demo-builder
```

For Codex, a team or personal marketplace can point its plugin entry at the clone. After that marketplace
is configured, install with `codex plugin add fde-demo-builder@<marketplace-name>`.

Both manifests expose the same `demo-video-builder` skill and the same Markdown workflow specifications.
Claude additionally presents native slash-command and agent UI; Codex reaches those same files through the skill:

- **Skill** `demo-video-builder` — the full methodology in Claude Code and Codex.
- **Command** `/fde-demo-builder:new-demo <name>` — scaffolds a new demo project (scripts + starter config).
- **Command** `/fde-demo-builder:new-broll <name>` — *(v2)* scaffolds a story-rebuild project (b-roll scenes + multi-voice).
- **Command** `/fde-demo-builder:new-film <name>` — *(v3–v5.3)* scaffolds a production film: BRIEF → look pass →
  STORYBOARD → sketch → lock → narration check and read-aloud sign-off → build → QA → studio taps → review pack →
  export → release check → the owner's approval → delivery. Four film templates ship: booth trailer, customer
  story, feature walkthrough and pitch.
- **Agent** `demo-qa-reviewer` — adversarially QAs a finished video (privacy, footage honesty, the camera policy,
  claims and labels the film declares, chart truth, VO‑sync, credit), takes a first-viewer pass and hands over
  one-line notes.

In Codex, ask to scaffold a v1 demo, v2 story rebuild, or v5 production film, or ask it to QA a finished video.
The skill reads `commands/new-demo.md`, `commands/new-broll.md`, `commands/new-film.md`, or
`agents/demo-qa-reviewer.md` respectively, so the behavior and acceptance criteria stay aligned with Claude.

> **Default credit.** Every video built with this plugin ends with a small centred footer line on the end
> screen — *Crafted with FDE Demo Builder · by Ahmed Awan*. The build scripts stamp and verify it
> automatically and QA fails a video without it, unless the brief explicitly asks for omission
> (`film.json → "creator_credit": false`, `BRIEF.md → credit: none`), in which case QA verifies its absence.
> Please keep it on.

## v5.3 — Plain narration, whole product screens, checked claims

The changes in version 5.3 come from the films made since 5.2.0
and from their review notes. Every new key is optional. A project made before 5.3 is checked and built as before:
a new QA row passes with a `not configured` note when its key or file is absent. The few things that do differ
for such a project, the colour tags of every encode among them, are listed one entry each under Changed and Fixed
in [CHANGELOG.md](CHANGELOG.md).

What is new:

- **Product camera.** A new film is `"product_camera": "locked"`: every recorded product screen is shown whole at
  scale 1, with no push, drift or zoom. Marker highlights on the product's own text and the page's own scroll lead
  the eye. Product shots on one surface are joined by a cut; a time skip or a change of surface is joined by a
  short dissolve; a join that scales or moves the footage fails a locked film. `"establish-push"` (the whole
  screen first, then one push) is kept for films that ask for it, and a film with no `product_camera` key behaves
  as on 5.2.6. Where nothing happens on a locked screen, the remedy is real action (run the scroll, step the
  highlight, cut to real footage, shorten the beat and its words), never a camera move.
- **Narration.** One writing standard: narration is one person telling a colleague what happened and what the
  product did. It fails in two ways: as an advert (fragments, slogans, three beats and a product name) or as a
  memo (one flat fact per sentence, every sentence the same shape). `python narration_lint.py` reads the script
  before any speech is made, and QA repeats it. It counts the advert devices against a ceiling for the film's
  register, lists the usual shapes of memo cadence as warnings, checks the glossary and, once the picture is
  keyed to the words, the lock. It cannot hear, so a person reads the script aloud before the sign-off, every
  time.
- **Labels.** What a film labels on screen (synthetic data, a rebuilt interface, a time-lapse, a draft mark, small
  print on the close) is a decision recorded in the brief. None has a default, and the QA row `labels policy`
  holds the film to the answers.
- **Media.** Nothing is cleared by default. The ledger records what a voice and a clip are and who confirmed it. A
  generated narration voice may be shown to internal and customer audiences; it is cleared for publishing only
  when a person records that the service's terms allow it. Any video that is not the product recording is
  third-party until its licence, what it shows and who is in it are on record.
- **Claims.** Checked in both directions: every listed claim is spoken and sourced, and every number and absolute
  word the film speaks, captions or draws is listed with a source. A measured time says where its clock starts,
  how many runs were counted, their range and which run is shown.
- **Story.** Every product beat states its problem, the capability, the proof and the result. The film says how
  the work is done today, with a source, and closes on what changed for the customer, in the customer's own
  terms. The length cap is hard, and `python tools/budget.py` says before any voice is made whether the script
  fits.
- **Release.** A film is a draft until its owner approves it; with a `delivery` block in `film.json` it builds to
  `out/<Title>_DRAFT_v<N>.mp4`. One delivery step moves one verified copy and records the approval in the owner's
  words. The release check gives three lists (no blocker, fix first, only the owner can confirm) and never says a
  film is safe.
- **Motion.** Eight written rules and no new library code: an element that has arrived stays put; continuing
  motion belongs to content that is really changing; a camera move needs a destination; passing the target and
  settling back is for physical objects only; properties are animated together only when they share an intent;
  the delay between items is shorter than one item's animation; the focal element moves first; exits are 40 to
  50 percent shorter than entrances
  ([motion-doctrine](skills/demo-video-builder/references/motion-doctrine.md), Part 5).
- **Review.** A first-viewer pass that uses only the storyboard and the frames: one sentence per key frame naming
  what is on it, a pass with the narration hidden, and a pass at phone size. Notes are one line each (time, where,
  problem, the exact change, what stays), in three priorities and with no numeric score. Fixes go in the order
  wording, then timing, then detail ([whole-cut-review](skills/demo-video-builder/references/whole-cut-review.md)).

5.3 also adds cut-downs from a list of kept sentences, a poster frame, second-language narration on the same edit,
a cut with one name blurred out of the footage, a path for camera footage, a small 3D kit for a place no camera
filmed, quiet capability labels on blank areas of the product screen, a motion register per audience, one BT.709
colour policy for every encode, a transcription check of the finished film's narration, range renders and review
sheets, standing preferences and a disk clean-up tool. The table below lists each with its tools, its QA rows and
its reference.

### Quick start: the Acme sample

The scaffold is a complete fictional film, *The Monday question* (Acme Console, synthetic data): seven beats, four
voices, about 54 s under a 60 s cap. It takes the default path of a 5.3 film and nothing else: the brief, a
storyboard whose product beats state problem, capability, proof and result, plain narration, a locked product
camera with markers and the page's own scroll, a dissolve where the surface changes, sourced claims, the label
decisions, the ledger, the full QA run and the draft file name. The optional features (camera footage, a living
still, the 3D kit, a cut-down, a second language, a no-name cut, the transcription check, a third-party clip) are
not in the sample; each has its reference and its selftest.

```
/fde-demo-builder:new-film acme-monday
# Codex equivalent: ask "Scaffold a production film named acme-monday with FDE Demo Builder."
# when the agent offers the templates, answer: the Acme sample as it ships (its example brief then stays as copied)
cd acme-monday
npm install --prefix . puppeteer gsap three d3-delaunay
pip install -r requirements.txt
python make_sample_recording.py     # the fictional recording, its pointer telemetry and the run text the claims cite
python narration_lint.py            # the narration check, before any speech is made
python narration_lint.py approve --by "<your name>"    # only after you have read the script aloud
python gen_vo_multivoice.py         # narration and word times: the film's clock (this step goes online)
python extract_clips.py
python tools/ledger.py adopt
python build_film.py                # plan, preflight, render, mix, master, captions, credit
python qa_film.py                   # one PASS or FAIL line per row; exit 1 if any row fails
```

The film is `out/Acme_Monday_Film_DRAFT_v1.mp4`. `python tools/release_check.py` then writes
`out/RELEASE_CHECK.md` with its three lists. When the film's owner approves it,
`python tools/deliver.py --approved-by "<the owner's words>"` moves one verified copy to the folder that
`film.json` `delivery.dir` names and records the approval in `DELIVERY.md` there; it refuses while a gate of the
full QA run fails, and it refuses a film whose picture was rendered with the Draft mark (the sample's
`labels.draft` is false, so it draws none). The sign-off records who read the script aloud and the approval
records the owner's own words, so a real film names real people.

`python qa_film.py` runs every gate module. `--profile picture` runs the 18 modules that decide whether the film
looks right, `--profile words` the four that read wording (for a wording change after the picture is locked), and
`--only a,b` only the modules or rows it names. The verdict on a film is the full run. A picture or words run ends
its closing line with `- profile <name>, not the full run`; an `--only` run says
`scoped run - not a release verdict`, writes `out/qa_report_scoped.json` and leaves `out/qa_report.json` as it
was. The delivery tools accept a full-profile report only. On the sample the full run prints 119 rows and ends
`ALL GATES PASS  (0 failed)`. Two of its rows pass with a warning: `hold declared` (two beats waive their hold,
each with its reason) and `review lock` (nobody has signed the storyboard off). `narration signoff` warns as well
until a person has recorded the read-aloud.

### Tools and gates added in 5.3

Fourteen gate modules and eighteen files under `tools/` are new, with `narration_lint.py` beside the voice
generators and `audio/sound_sheet.py`. The table also names an older tool where 5.3 changes what it does or a new
step uses it. A QA row is named as `qa_film.py` prints it. A row whose key or file is absent passes with a
`not configured` note; the three colour rows run on every film. Every gate module with its rows, older ones
included, is in [qa-gates](skills/demo-video-builder/references/qa-gates.md).

| Area | Tools and keys | QA rows | Reference |
|---|---|---|---|
| Narration | `narration_lint.py` (`approve --by`, `--against OLD_vo_script.py`), `glossary.json`, `tools/revoice.py --hold` | `narration lint`, `narration devices`, `narration terms`, `narration signoff` | [narration-writing](skills/demo-video-builder/references/narration-writing.md), [takes-and-revoice](skills/demo-video-builder/references/takes-and-revoice.md) |
| Product camera | `film.json` `product_camera`; `mark` and `line` highlights; `FOOT.withScroll`; `python gates/highlight_gate.py --find <clip> "<words>"` | `camera locked`, `camera runs`, `highlight fit`; `claim legible`, which only warns | [product-camera](skills/demo-video-builder/references/product-camera.md) |
| Joins and page fades | `seams.json` rows of type `dissolve` and `plain`; the soft edge of a scrolled page; `tools/camera_from_events.py` (highlights and scroll stops on a locked film) | judged by `camera locked`, `edges clean`, `shot edges` and `luma steps` | [joins-and-page-fades](skills/demo-video-builder/references/joins-and-page-fades.md) |
| Shot hygiene | `python gates/shot_edges_gate.py --luma <film.mp4>` lists every cut, short shot, pop, step and dip | `edges clean`, `shot edges`, `luma steps`, `wordless hold` | [shot-hygiene](skills/demo-video-builder/references/shot-hygiene.md) |
| Claims and labels | `python tools/wording_sheet.py`; `claims.json` `numbers`, `words`, `not_claims`; `film.json` `labels` | `claims listed`, `claims sourced`, `absolutes`, `latency sourced`, `labels policy`, `screen terms` | [claims-and-wording](skills/demo-video-builder/references/claims-and-wording.md) |
| Story and length | `tools/brief.py --seed-film --write`, `tools/storyboard.py check --build`, `tools/budget.py`, `PROOFMAP.md`, the pitch template | `length cap` (built in) | [story-structure](skills/demo-video-builder/references/story-structure.md) |
| Media ledger | `tools/ledger.py voice`, `footage`, `people`, `name`; `tools/people_check.py` | `voice licence`, `footage vetted`, `people cleared` | [third-party-footage](skills/demo-video-builder/references/third-party-footage.md), [media-ledger-and-export](skills/demo-video-builder/references/media-ledger-and-export.md) |
| Release | `tools/release_check.py`, `tools/deliver.py` | none of their own: both read the report of a full QA run | [public-release-check](skills/demo-video-builder/references/public-release-check.md) |
| Review | `tools/span.py render --beat NN` (`--patch`), `tools/review_sheets.py`, `tools/review_notes.py import`; `qa_film.py --profile words`, `--only` | none | [span-render-and-review-sheets](skills/demo-video-builder/references/span-render-and-review-sheets.md), [whole-cut-review](skills/demo-video-builder/references/whole-cut-review.md) |
| Cut-downs and poster | `tools/cutdown.py new`, `plan`, `build`, `check`; `tools/poster.py --at auto`; `film.json` `"open": "poster"` | `cutdown joins`; `open frame` for a film that opens on a poster | [cut-downs](skills/demo-video-builder/references/cut-downs.md) |
| Second language | `film.json` `variants`, `tools/lang_clock.py`, `gen_vo_multivoice.py --script`, `build_film.py --variant`, `qa_film.py --variant` | `variant cues` | [second-language](skills/demo-video-builder/references/second-language.md) |
| Generic cut | `tools/name_scrub.py --apply`, `--verify`; the brief's `## Never on screen` list | `name scan` | [generic-cut](skills/demo-video-builder/references/generic-cut.md) |
| Voice check | `qa.json` `voice_check` with a local speech model; `audio/sound_sheet.py`; `pronunciation.json` | `voice heard`, `voice sync` | [voice-check](skills/demo-video-builder/references/voice-check.md) |
| Camera footage | `tools/ingest.py probe`, `normalise`, `preview`, `still`, `check`; `tools/living_still.py build`, `verify`; `looks/*.json`; `grade_groups.json` | `broll grade`; `look continuity`, which only warns | [broll-ingest-and-grade](skills/demo-video-builder/references/broll-ingest-and-grade.md), [living-still](skills/demo-video-builder/references/living-still.md) |
| 3D | `lib/world3d.js`, `lib/filmback.js`, `scenes_world3d_demo.html` | none; the lint warns (`world_one_worker`) when a scene with a world renders with more than one worker | [real-footage-and-3d](skills/demo-video-builder/references/real-footage-and-3d.md) |
| Capability labels and register | `OVL.plate`, `tools/blank_areas.py`; `film.json` `register` (boardroom, product, showreel) | `overlay on blank`, `look register` | [capability-labels](skills/demo-video-builder/references/capability-labels.md), [motion-register](skills/demo-video-builder/references/motion-register.md) |
| Delivery colour | `tools/colour.py` (`probe <video>` reads a file against the policy) | `colour tags`, `colour round trip`, `edge columns` | [delivery-colour](skills/demo-video-builder/references/delivery-colour.md) |
| Lint and charts | `gates/lint_scene.py --rules`, `--strict=all`, `--seek-proof`; chart heading, attribution, reference line, emphasis and count in `lib/charts.js` | `chart source`; 27 new lint rules, all warnings | [lint-and-determinism](skills/demo-video-builder/references/lint-and-determinism.md), [story-blocks](skills/demo-video-builder/references/story-blocks.md) |
| Preferences and disk | `tools/prefs.py list`, `add`, `remove`, `apply`; `tools/clean.py` (`--delete`, `--estimate`) | none | [standing-preferences](skills/demo-video-builder/references/standing-preferences.md), [disk-and-cleanup](skills/demo-video-builder/references/disk-and-cleanup.md) |

## v5 — The picture layer

Version 5 is about what the viewer sees. Every device runs on the narration clock, never touches a product pixel
and renders byte-identically on software GL. Read [picture-doctrine](skills/demo-video-builder/references/picture-doctrine.md) first.
Since v5.3 a film's register (`film.json` `register`: boardroom, product, showreel) says which of these devices it
may use: under `boardroom` and `product` no effect is laid over footage, so the reveals that put a real screen
through a device are for a `showreel` film. On a locked film the footage lane shows each product screen whole, so
the camera moves and the staging below are for an `establish-push` film or one with no `product_camera` key.

- **Motion and type on the clock** — GSAP timelines mounted paused and set per frame; words arrive as they are
  spoken, a phrase swaps with a match cut, one hero word, one slam, glyph soup resolving into a headline.
- **Transitions you can defend** — seven WebGL2 cuts (chroma split, ink dissolve, light leak, white hit, iris,
  slit scan, cross warp) declared in `seams.json`, ≤ 0.5 s over footage, never between two product screens.
- **3D titles** — a headline cut into glass shards that fly in from depth and past the lens; an outline that
  assembles from pieces; a card stack the camera dollies through (105 ms/frame with 4× MSAA on software GL).
- **Story blocks, charts, comparisons** — a count-up that lands on its word, a decision card that types and
  seals, a receipt that snaps, a chat reveal at human rhythm; charts that accept only `claims.json` ids;
  before/after split, wipe and picture-in-picture with both halves pixel-exact.
- **Light, depth, a human hand, glass** — a lamp behind a card, a light sweep on the landing word, parallax
  planes, a perspective dolly, hand-drawn circles / arrows / boxes projected through the camera, a spotlight
  that glides, frosted panels (≤ 2, never on the caption lane).
- **Reveals** — the first real screen arrives as a floating plate or compiles out of 6000 particles and hands
  over to the footage lane on one frame; the last one lifts away for the close.
- **Showreel motion** — for pitch films and team reels: a grid of days that rises as an iso voxel field and lands
  exactly back on the flat grid; a split-panel slam onto the title; pixel-matrix wipes at the big cuts; light-speed
  bursts and ripple rings on the payoff word; a glossy liquid core that drinks every arriving artifact (WebGL, works
  on software GL); outline marquees, smear trails and a film HUD with chapters and timecode. Pure functions of t,
  byte-identical renders, recreated layer only.
- **Recording-native** — pointer and keys captured while you record (clap-aligned) or recovered from an old
  tape as a proposal; a highlight that leads the eye to where the work happens (an `establish-push` film moves
  the frame there); a redrawn cursor with click rings; a keystroke pill; idle / spinner / typing / scroll
  detection that proposes the cuts.
- **Privacy, measured** — the leak gate reads the extracted footage for e-mails, identifiers, URLs, tokens,
  denylisted names and account badges and fails on anything unmasked. It reads the stills, the pages and a sample
  of each sequence, up to a frame budget for the run, and the finished film only when the project asks for it
  (`leak.film_every`, or the older `leak.film_frames`); its row says how many of the extracted frames it read
  ([privacy-leak-gate](skills/demo-video-builder/references/privacy-leak-gate.md)). Blur proposals with a measured
  radius.
- **Captions, chapters, reflow** — karaoke and kinetic caption styles; one groups file feeds the burn-in,
  `.srt`, `.vtt` and an `.ass` with per-word tags; chapters start on cuts; the screen in a frame; 9:16 and 1:1
  exports whose crop window follows the cursor or the camera (`lib/stage.js` also writes a 4:5 table, for which
  `tools/export.py` has no preset).
- **Look before the build** — a logo becomes a contrast-checked skin and a style sheet; ten skins ship; a live
  studio shows any frame in under a second and taps a still through the real renderer; one offline review
  page carries honesty flags, comments and the storyboard sign-off.
- **Sound without a sample pack** — thirteen synthesized sounds placed on seams and block landings, never
  within 0.15 s of a word; bus chains with a built de-esser; a bed that breathes at seams.

The commands that scaffold and build the sample film are under *Quick start: the Acme sample*, in the v5.3
section above.

## How it compares

Against code-first video frameworks and screen-recorder tools, without naming any:

| Capability | Code-first video frameworks | Screen-recorder tools | FDE Demo Builder v5 |
|---|---|---|---|
| Source of truth for timing | code / a composition timeline | the recording | the narration's word times — every cut, move, caption and sound is a spoken word |
| Real product pixels | imported as media; freely graded | the recording, auto-zoomed | the recording's own pixels: whole and unscaled on a locked film (v5.3), soft-masked for privacy, never recoloured; gates measure it |
| Transitions over footage | any shader, any length | presets | seven cuts, declared in a ledger, ≤ 0.5 s over footage, never between two product screens; on a locked film product screens are joined by a cut or a short dissolve |
| Determinism | usually, if you avoid wall-clock code | real-time capture | render twice → byte-identical; software GL default; a canary gate proves it. One known limit, older than 5.3: a caption lane that is lifted to clear an overlay can be captured up to three levels apart on a few dozen pixels of one frame |
| Cursor, zoom, keystrokes | none (you animate them) | automatic from the live pointer | from recorded telemetry (clap-aligned) or recovered from the tape; highlight, scroll-stop or camera proposals you accept in the storyboard |
| Dead air | manual trims | manual trims, some auto | measured change energy → proposed cuts and ramps (caret follow on an `establish-push` film) |
| Privacy | none | blur tools | OCR + identifier patterns + fuzzy denylist + badge detector on the extracted footage (sequences sampled) and, on request, the finished film; blur proposals; a name scan of the finished film for a generic cut |
| Charts and numbers | any | none | only values traced in `claims.json`; derived figures refused; every figure the film speaks, captions or draws is a listed, sourced claim (v5.3) |
| Captions | plugins | auto subtitles | karaoke / kinetic styles, one groups file → burn-in + .srt/.vtt/.ass, chapters on cuts |
| Look | code | themes | brand kit → contrast-checked skin + style sheet; ten skins; approved before the build |
| Review | your own | share links | one offline HTML with honesty flags, comments and a storyboard sign-off; a live studio with real-renderer taps |
| Sound | your assets | library SFX | synthesized on the machine, placed by rule, word-safe |
| Runs | locally / cloud render | desktop app | locally; only the narration step goes online, to a text-to-speech service (no account for the default voices); libraries from npm/pip under their own licences |

## v2 — Story rebuilds (b-roll + multi-voice)

Version 2 adds a second workflow that turns an existing demo (slides + screen recording) into a
**story film**: animated story acts around the real footage, narrated by a cast of voices.

- **B-roll story scenes** — clock-driven HTML/Canvas acts (problem-statement openers, interstitials,
  finales) where every element is keyed to the *spoken word* via edge-tts word timestamps: title
  reveals, stat cards, character "voice moment" cards, particle/flake fields, rain, animated charts,
  and pan-and-zoom cameras with spotlights over a real architecture diagram. QA with deterministic
  stills (`shot.js`), render once (`render_scene.js`).
- **Multi-voice narration** — cast a narrator, a guide, and a character voice
  (`gen_vo_multivoice.py` + `vo_script.py`); optional handheld-radio treatment for field/ops lines. Since v5.3
  the generator reads the whole script and runs the narration check (`narration_lint.py`) before it sends a line,
  sends each line once and keeps its take.
- **Placed re-voicing** — pin new narration beats at the original beat offsets of an existing
  recording so every line still lands on its on-screen action, with per-beat time budgets and
  automatic rate-bumping.
- **Assembly** — VO-length-derived trims, segment concat, one loudness pass
  (`assemble.example.sh`).

Method docs: [references/broll-scenes.md](skills/demo-video-builder/references/broll-scenes.md) ·
[references/multi-voice.md](skills/demo-video-builder/references/multi-voice.md).

## v3 — Production films (real pixels on the narration clock)

Version 3 turns a screen recording into a **production film** in which every product frame is the
recording's own pixels, driven on the narration's clock:

- **The whole recorded screen** — a new film is locked (v5.3): every product beat shows the whole, uncropped
  screen at scale 1, and markers and the page's own scroll lead the eye. "Original screen first, then the zoom"
  is the `establish-push` policy, kept for films that ask for it: the beat opens on the whole screen and pushes
  into the detail (one establish and at most one more move a shot, never back out); write your framing in a
  cropped view and `FOOT.fullscreen()` maps it.
- **Real scrolls** — long documents are stitched from the recording's parked scroll positions and scrolled
  for real inside the app's own chrome (the TOC highlight follows the scroll).
- **Real typing** — typed questions are uncovered glyph by glyph as the voice speaks them, then the real
  send frames play.
- **Pointer-free stills** — per-pixel median across a parked window erases the wandering cursor.
- **Narration is the clock** — 3–4 voices; every cut, scroll and highlight, and every push of an
  `establish-push` film, is a spoken word (`wt(phase, word)`), verified by `check_cues.js`.
- **Deterministic render** — frame-by-frame headless Chrome, multi-worker, no dropped frames.
- **Audio to a loudness target** — music bed ducked under the voices, two-pass *linear* loudnorm to −16 LUFS.
- **Customer proof treatment** — measure a supplied reference for craft, build a short customer-world and
  architecture setup, then hand off to connected real product evidence; optional reviewed localized captions use
  source-locked groups on the same cue windows without inventing word timing.
- **QA gates** — cuts land, no blank plates, no freeze > 5 s (6.5 s inside a product shot of a locked film),
  loudness, over-claims, identifier hygiene, every listed claim spoken and sourced (`claims.json`; v5.3 adds the
  other direction, every figure the film uses is listed), captions, and the credit.
- **Try it on the sample** — `make_sample_recording.py` generates a fictional "Acme Console" capture that
  the example config builds into the sample film (the commands are in the v5.3 section).

Method docs: [real-pixel-footage](skills/demo-video-builder/references/real-pixel-footage.md) ·
[deterministic-render](skills/demo-video-builder/references/deterministic-render.md) ·
[cinematic-grammar](skills/demo-video-builder/references/cinematic-grammar.md) ·
[honesty-audit](skills/demo-video-builder/references/honesty-audit.md) ·
[audio-mix](skills/demo-video-builder/references/audio-mix.md) ·
[credit-footer](skills/demo-video-builder/references/credit-footer.md).

## v4 — Production craft

Version 4 adds production craft on the real-pixel pipeline: seams, a camera kit, captions, audio, QA, planning,
blocks, a media ledger and finishing. Everything still renders on your laptop; the third-party libraries it uses
are listed in NOTICE.md.

- **Seams, not cuts** — a `seams.json` ledger declares each cut; the outgoing screen is still moving when the next
  arrives, same axis, matched speed. The seam gate measures the rendered frames and fails any such cut that stops
  early, mirrors direction, dissolves or flashes white. On a locked film (v5.3) a product screen is joined by a plain
  cut or by a dissolve declared in the same ledger, and the seam lint refuses a row that scales or moves it.
- **Camera kit** — punch-ins, zoom-out reveals, focus pulls, caret-follow; a zoom budget stops pushes past 88 % of the
  frame or 2× the recording's pixels; diagnostics print each shot's camera curve. These are for a film with no
  `product_camera` key and, inside its rules, for an `establish-push` film. A locked film makes no camera move on a
  product screen, apart from at most two pushes its owner asked for (`allow_push`, with the reason).
- **Captions and overlays** — a burned-in caption lane on the narration's own word times (eight quiet presets) that
  matches the SRT; lower thirds, stat cards, a scarce hero word, pull-quotes, PiP; a gate for safe zones, clipping,
  collisions and contrast. Since v5.3 a caption burned in over a product screen lies on a blank part of it or is left
  out for that phase (`"drop"`). The caption files the build writes hold the lines the lane shows, and
  `tools/captions_srt.py --all` writes every line; give that file another name than the film's own `.srt`, which
  `caption timing` holds to the lane.
- **Audio** — the bed ducks only in the bands the voice occupies; a mono→stereo fix recovers 3 dB; voice presets;
  per-phase level match; a beat grid so cuts land on bars; gates for separation, duck depth, even voices, true peak.
- **QA and determinism** — `lint_scene` (wall-clock code, CSS transitions, remote refs, fonts), a canary that renders
  twice and compares, golden snapshots, `doctor` preflight, text overflow + WCAG contrast audit. Gates are plug-ins;
  CREDIT stays last.
- **Planning and review** — `BRIEF.md` intake, `STORYBOARD.md` beat arithmetic rendered as a sketch sheet you lock
  before anything is built, design tokens, a text gate for beats that talk too fast or screens that say too much.
- **Blocks** — chat reveal with human typing rhythm, KPI count-up that lands on the spoken number, state rail / HUD,
  flash cut, title lockup, CTA close.
- **Media and export** — a ledger with every asset's source and licence; export presets (booth loop, LinkedIn, YouTube,
  vertical, square, GIF, share pack), each re-checked for the credit. Since v5.3 the ledger clears nothing by default:
  a voice and a third-party clip are recorded as what they are, with who confirmed it.
- **Finishing** — vignette, seeded grain, haze for recreated scenes only; a colour-truth gate proves product pixels were
  never recoloured.

Method docs: [motion-doctrine](skills/demo-video-builder/references/motion-doctrine.md) ·
[camera-moves](skills/demo-video-builder/references/camera-moves.md) ·
[captions-and-overlays](skills/demo-video-builder/references/captions-and-overlays.md) ·
[audio-carve-and-beats](skills/demo-video-builder/references/audio-carve-and-beats.md) ·
[lint-and-determinism](skills/demo-video-builder/references/lint-and-determinism.md) ·
[brief-storyboard-review](skills/demo-video-builder/references/brief-storyboard-review.md) ·
[blocks-catalog](skills/demo-video-builder/references/blocks-catalog.md) ·
[media-ledger-and-export](skills/demo-video-builder/references/media-ledger-and-export.md) ·
[vfx-and-grading](skills/demo-video-builder/references/vfx-and-grading.md) ·
[qa-gates](skills/demo-video-builder/references/qa-gates.md).

## Quickstart (v1)

```
/fde-demo-builder:new-demo acme-widgets
# Codex equivalent: ask "Scaffold a v1 demo named acme-widgets with FDE Demo Builder."
```

Then, in the new `acme-widgets/` folder:

1. Drop your recording in as `recording.mp4`.
2. Edit `demo_config.py` — list your beats: `spans` (start/end seconds), `vo` (narration), and any
   `masks`/`zoom`/`freeze`.
3. `python gen_vo.py`   → narration MP3s in `vo/`
4. `python build.py`    → `out/demo.mp4`
5. Ask Claude to invoke `demo-qa-reviewer`, or ask Codex for a separate no-edit QA pass using the shared reviewer specification; fix anything it flags and rebuild.

See [skills/demo-video-builder/SKILL.md](skills/demo-video-builder/SKILL.md) and the
[references/](skills/demo-video-builder/references/) for the detailed method and hard‑won ffmpeg lessons.

## Checking the plugin

`python scripts/run_all_checks.py` is the one runner for the repository's own checks. It compiles every Python
file, parses every JavaScript and JSON file, fails when a text file holds an invisible or a control character,
and runs the repository tests and the selftest of every module, one at a time, and prints one PASS, FAIL or SKIP
line for each. A check whose program or package is not on the machine (node, bash, ffmpeg, a Python or node
package, puppeteer for the checks that start Chrome) is skipped and never failed. `--fast` leaves out the slow
checks and the ones that start Chrome, `--only TEXT` runs the checks whose name holds the text, `--list` prints
them and runs nothing. The node packages are found through `NODE_PATH` or a `node_modules` folder beside the
scripts or above them:
`NODE_PATH=<a film project>/node_modules python scripts/run_all_checks.py`.

## Scope

This plugin builds the **demo video** from a recording. The *live* demo backend it records
(data, agents, connectors) is out of scope and set up separately.

## License

Released under the MIT License — see [LICENSE](LICENSE). Third-party libraries (gsap, three, d3-delaunay,
puppeteer, numpy, scipy, Pillow, edge-tts, and the optional OCR engines, faster-whisper and pillow-heif) are
installed from npm or pip, and ffmpeg is an external binary. Each is under its own licence and none is vendored;
GSAP is used under its standard no-charge licence. The full list is in [NOTICE.md](NOTICE.md).
