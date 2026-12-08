---
description: Scaffold a v5 production film — recorded product screens shown whole (a locked camera, marker highlights, the page's own scroll and typing) on word-synced multi-voice narration that is checked and read aloud before any speech is made; a brief that records the outcome, how the work is done today, the hard length cap and what the film labels on screen; sourced claims, kinetic type, WebGL transitions, 3D titles, story blocks, karaoke captions, skins, a live studio and a review pack; a deterministic software-GL render, the QA gates, a release check, one delivery step and the brief's creator-credit preference.
argument-hint: <project-name> [--template booth-trailer|customer-story|feature-walkthrough|pitch]
---

This file is the shared Claude Code and Codex scaffolding specification. A Claude slash-command invocation
expands its project-name and plugin-root placeholders. When this file is read directly in either client and a
placeholder remains literal, take the project name and optional template from the user's request, then resolve
the plugin root as `dirname(<absolute SKILL.md path>)/../..`. Execute the same brief, scaffold, build, and QA
requirements in either client.

Scaffold a new v5 film project named **$0** from the FDE Demo Builder templates. `--template <name>` picks one of
the four film templates in step 2 without asking (30–45 s booth trailer · 90–150 s customer story · 60–120 s
feature walkthrough · a pitch of at most 120 s); without it, offer them and let the author choose or keep the Acme
defaults.

Two lists at the end of this file bind every step: the hard rules, and what the agent refuses. Read both before
step 0.

0. **Standing preferences first.** Run
   `python "${CLAUDE_PLUGIN_ROOT}/skills/demo-video-builder/scripts/film/tools/prefs.py" list` and read it before any
   question: each item is a lasting rule of this person. Follow it unless this request says otherwise
   (`references/standing-preferences.md`). When the person states a rule meant to last ("from now on", "always",
   "never again"), add it with `prefs.py add "<their words>" [--rule kind=value]` and say which item number it got.
   **Choose the scaffold.** Resolve the requested template (or the Acme default) before creating files. Template duration,
   destination and angle are recommendations until the requester confirms them; inference is not an answer.
   When the requester has delegated direction or supplied an autonomous brief, make reasonable documented choices
   from that brief. For a cinematic/kinetic story, read `references/story-film-recipe.md` and use the base scaffold;
   do not force the calm customer-story template. The recipe is a treatment, not another `--template` option.
1. Create `$0/` in the current working directory (stop politely if it already exists; never overwrite). Keep `#`
   and `%` out of the project's path: the renderers open a scene by a `file://` address built from that path, and a
   scene under such a folder may not open.
2. From `${CLAUDE_PLUGIN_ROOT}/skills/demo-video-builder/scripts/film/` copy into `$0/`:
   - `vo_script.example.py` → `vo_script.py` · `clips.example.json` → `clips.json` · `film.example.json` → `film.json`
     · `qa.example.json` → `qa.json` · `claims.example.json` → `claims.json`
   - `templates/seams.example.json` → `seams.json` · `templates/captions.example.json` → `scenes/captions.json`
     · `templates/captions_overrides.example.json` → `captions_overrides.json` (if present)
     · `templates/BRIEF.example.md` → `BRIEF.md` · `templates/STORYBOARD.example.md` → `STORYBOARD.md`
     · `templates/PROOFMAP.example.md` → `PROOFMAP.md`
     · `templates/glossary.example.json` → `glossary.json` (replace its Acme terms with the film's own names before the first check)
     · `templates/design.example.md` → `design.md` (do NOT copy `templates/media.example.jsonl`; `ledger.py adopt` writes the real one.
     Do NOT copy `templates/pronunciation.example.json` either: a film gets a `pronunciation.json` only when a spelling or a
     line start had to change to read right, and it holds tested entries only)
   - the film templates in `templates/films/` (booth-trailer · customer-story · feature-walkthrough · pitch; each has a README,
     STORYBOARD skeleton, `seams.json`, `captions.json`, `clips.json`, `film.json`, `skin.json`): copy the one named by `--template`
     (or chosen when offered) over the defaults — `STORYBOARD.md`, `seams.json`, `scenes/captions.json`, `film.json`,
     `clips.json`, and its `skin.json` as `film.json → "skin"`. Never overwrite a completed `BRIEF.md`.
     These are planning skeletons, not alternate rendered Acme scenes: after selecting one, rewrite `vo_script.py` and
     `scenes/shots.js` so their phases and visual ids implement that template before rendering. Do not call a selected
     template render-ready merely because its brief and storyboard validate.
   - `extract_clips.py`, `render_frames.js`, `build_film.py`, `qa_film.py`, `check_cues.js`, `export_timeline.js`,
     `make_sample_recording.py` (unchanged)
   - `film.example.html` → `scenes/film.html` · `shots.example.js` → `scenes/shots.js`
   - `lib/*.js` → `scenes/lib/` (all of them: grammar, timeline, footage, camera, seams, captions, overlays, blocks, vfx,
     motion, typo, shaders, title3d, blocks2, light, depth, annotate, glass, reveals, stage, charts, compare, cursor, hud, reel,
     world3d, filmback)
   - `gates/*.py` → `gates/` · `tools/*` → `tools/` · `audio/*.py` → `audio/` · `skins/` → `skins/` · `studio/` → `studio/`
     · `looks/` → `looks/`
3. From `${CLAUDE_PLUGIN_ROOT}/skills/demo-video-builder/scripts/` copy `gen_vo_multivoice.py`, `tts_providers.py`,
   `narration_lint.py`, `credit.py` and `requirements.txt` into `$0/` (`narration_lint.py` stays beside the voice generator:
   the generator and the narration rows of QA look for it there).
3a. **Brief before any pixel.** The copied `BRIEF.md` is a fictional example, not a record of requester answers. The
   other copied examples are the sample's too: the `numbers` and `words` entries in the copied `claims.json`
   belong to the Acme sample narration (replace them with the film's own), `glossary.json` holds Acme terms,
   `PROOFMAP.md` maps the sample's proof (rewrite it for this film), and the `text.exempt` entry of the copied
   `qa.json` is the question the sample's opening card types. `text budget` fails an on-screen string of eight
   words or more that the narration also speaks; a line the screen types as input is listed under `text.exempt`,
   with the reason in a `_note` beside it, and a film without such a line removes the block. If the
   request names no angle, run the pitch round: five tellings (the subject's world · the emotion · the audience met or
   broken · the anti-pattern inverted · an unusual format), three lines each, at least two unlikely ones, all five before
   a recommendation; mixing is an answer; one round. For a delegated/autonomous brief, instead choose an angle,
   fill unanswered creative fields under `## Inferred`, and record the reasons without starting another questionnaire.
   This never substitutes for authorization or a human sign-off that was explicitly required.
   Otherwise fill the brief one field per message, recommended option first with
   its receipt; skip fields the request already answered. A standing preference answers a field the same way: write
   its answer and note it under `## Stated` as `standing preference <id>`. Reconcile the chosen template's suggested
   duration and destination here, put defaults only under `## Inferred`, and hand off with STATED and INFERRED as two
   groups (`python tools/brief.py BRIEF.md --summary`).
   A v5.3 brief also answers the story keys: `genre`, `release`, `max_length_s`, `register`, `outcome`,
   `proof_metric`, `product_camera`, the five `labels:` answers, `delivery:` (`dir`, `title`) and the sections
   `## Today`, `## Already covered`, `## Surfaces`, `## Never on screen` and `## Must show`. `python tools/brief.py questions.md`
   (any file name that does not exist: the bare command would check the `BRIEF.md` that step 2 copied and print
   `BRIEF OK`) prints every question in the order it is asked, and `references/story-structure.md` section 2 says
   what each answer decides. `destination` is still the place the film plays; `release` is who may see it.
   **Seven of these answers have no default the agent may assume**, in a delegated run either: they are the
   requester's facts and decisions, not creative fields. Ask each one, recommended option first, and record the
   answer under `## Stated` with where it was said:
   - the kind of film (`genre`: walkthrough, proof, pitch, executive or social);
   - who may see it (`release`: internal, customer or public);
   - the hard length cap (`max_length_s`, tail included). It is a cap, not a target;
   - the outcome in the customer's own terms (`outcome`: what they can now do or no longer risk). A measured time is
     proof and goes in `proof_metric`;
   - how the work is done today, with its source (`## Today`: statement, source, date; the source is a link or a
     publication, or the words `customer-stated` or `hypothesis`). Never an unsourced duration;
   - the product surfaces a beat may be recorded on (`## Surfaces`: name, who works there, `interactive` or
     `show only`);
   - what the film labels on screen (`labels:`). `synthetic_data`, `rebuilt_interface` and `close_small_print` take
     the tag text or `false`; `time_lapse` and `draft` take `true` or `false`. Recommend a visible tag for a rebuilt
     interface when `release` is `public`. The words recreated, simulated and mock-up go on screen only when the
     requester's own answer is that tag text.

   None of the copied example's answers carries over. The one exception is the Acme sample itself: when the request
   is to build the untemplated scaffold as it ships (the first bullet of step 6), the copied `BRIEF.md` is the
   sample's own fictional record. Leave it as copied, ask nothing in this step, and say in the hand-off that its
   answers are the sample's and not the requester's. A film of the requester's own that keeps the Acme defaults is
   not this exception: the seven are asked. In a delegated or autonomous run take these seven from the
   delegating request's own words, or from a standing preference that answers the field; where both are silent,
   ask, and when nobody can be asked stop here and report which answers are open. In the `--summary` hand-off
   `genre`, `release`, `max_length_s`, `outcome` and each `labels.*` answer must print under STATED.
   Add the `## Never on screen` list (customer and colleague names the recording may show: the leak gate fuzzy-matches
   them, and the `name scan` row reads the finished film for them).
   `python tools/brief.py BRIEF.md` must print BRIEF OK; do not proceed while required answers remain open.
4. Create empty `$0/broll/`, `$0/vo/`, `$0/out/`, `$0/music/`, `$0/golden/`, `$0/takes/` (further product
   recordings), `$0/footage/raw/` and `$0/footage/work/` (other people's clips and their working copies); run
   `python tools/ledger.py adopt` inside `$0/`. Nothing is cleared by default. A product recording kept in a media
   folder is declared with `adopt --recording PATH`. Every other video is third-party until
   `python tools/ledger.py footage <path> --third-party ...` puts its kind, its licence, what it shows and who checked
   it on record (`references/third-party-footage.md`). An organisation name the film invents is listed in the brief
   under `## Invented names` and goes on record with the register it was checked against:
   `python tools/ledger.py name "<name>" --register "..." --result clear|match --checked-by NAME`. The release check
   reads both: a listed name the ledger has no entry for goes to the owner as not checked, whatever the
   destination, and on a public film a name on file with no register check is to fix first.
   After `python tools/brief.py BRIEF.md` prints BRIEF OK, run `python tools/brief.py BRIEF.md --seed-qa --write`, then
   `python tools/brief.py BRIEF.md --seed-film --write`. The second writes the brief's answers to `film.json` and
   nothing else: genre, register, product_camera, max_length_s, destination (from `release`), labels, delivery, and
   `status: draft` when the file has none. An answer that is missing or not valid is printed as `HELD` and the command
   exits 1; no `labels` object is written until all five answers are there. Until then a templated `film.json` still
   holds the example's answers. Then run `python tools/prefs.py apply --project . --replace --write`, with
   `--scope customer:<slug>` when `prefs.py list` shows rules for this film's customer: it prints the diff and what it
   kept because the brief decides. From here the film is a draft: with a `delivery` block the build names its file
   `out/<Title>_DRAFT_v<N>.mp4`, and `python tools/deliver.py draft --write` sets that name before the first build.
   Append to the project `.gitignore`: `events.jsonl`, `*.events.jsonl`, `scenes/events_data.js`, `leaks.json`,
   `out/`, `.history/`, `vo/.cache/`, `audio/sfx/`, `footage/`, and for each second-language variant the files its clock tool
   generates: `scenes/<scene>_<lang>.html`, `scenes/timing_<name>_<lang>.js`, `scenes/timing_<name>_<lang>_data.js`
   and `vo/<name>_<lang>_cues.json`.
5. Install once **inside `$0/`**: `npm install --prefix . puppeteer gsap three d3-delaunay` (the explicit prefix prevents
   npm from silently hoisting into a parent workspace; scenes load the three libraries from
   `$0/node_modules` by relative browser paths — a parent/hoisted install is not visible to `file:` scenes; never use a CDN)
   and `pip install -r requirements.txt`
   (edge-tts, Pillow, numpy and **scipy** — scipy is a hard dependency of the SFX synth, the voice chain, cursor
   tracking, idle detection and the leak gate's avatar detector; + `pip install winocr` on Windows — the preferred
   OCR engine there, 60–100× faster than the bundled model at equal recall — or `rapidocr-onnxruntime
   opencv-python-headless onnxruntime` elsewhere, to enable OCR in the leak gate). `python tools/doctor.py` confirms
   ffmpeg, node, Chrome, the Python modules (scipy included), the node libs and the GL path.
   `python tools/clean.py --estimate` says whether the disk has room for the build.
6. Print the flow as the next steps:
   - **Try it first (untemplated Acme default):** `python make_sample_recording.py` creates a fictional `recording.mp4`,
     its pointer telemetry `events.jsonl` and `runs/notebook_part3.txt`, the run text the sample's `claims.json` cites.
     Run it before the wording sheet and before QA: without that file the sample's own figure has no source to be
     read from. The default example config is then the sample film, "The Monday question" (seven beats, four voices,
     about 54 s under its 60 s cap); build it once to see the whole flow. Built as scaffolded on a Windows 11 laptop,
     its full QA run printed 119 rows with none failing and three warnings: `hold declared` (the two beats of the
     opening card waive their hold), `narration signoff` (the sign-off was delegated) and `review lock` (nobody has
     signed the plan). The build took five to six minutes and the QA run three to five, and both took longer while
     other jobs ran. A selected `--template` replaces the plan,
     seam and clip vocabulary; finish its `vo_script.py` and `scenes/shots.js` adaptation before trying to render it.
   - **References.** `python tools/ref_study.py log --title "…" --shot "len|camera|lighting|cut" …` for the films this one
     resembles (craft only — logos, taglines and copy are refused), `measure <film.mp4>` for the ones you have, `report` →
     `REFERENCES.md` with the shot-length, rhythm, luma and contrast bands the storyboard is written against.
   - **Look pass.** Pick a skin from `skins/README.md` (open its sheet in `skins/sheets/`) or extract one from a logo:
     `python tools/brand_kit.py extract --logo assets/logo.png --bg dark --mood corporate --name $0 --out skin_tokens.json
     --sheet out/style_sheet.png`. Look at the sheet; set `film.json → "skin"`; `python tools/brand_kit.py check <skin>`;
     `python tools/skin_apply.py skins/<name>.json` writes `scenes/skin_data.js` (and the head-fade plate for light skins).
     If the look is wrong, change the skin, not the scene.
   - **Storyboard.** Edit `STORYBOARD.md` (one beat per idea, `real: recorded|recreated|placeholder`, `chapter:` on the
     beats that open a chapter; `start:` and `end:` — the first and the last frame in one sentence each, `end:` mandatory on
     recreated beats; `hold:` on recreated beats — the fraction after which only the background moves, or `none (reason)`;
     the beats must add up to the narration). `real: recreated` is the planning term for an authored scene; it is not
     a word for the screen. Every recorded product beat states its `problem:`, its `capability:`, its `proof:` and its
     `result:` and names its `surface:` (a line of the brief's `## Surfaces`), or says `continues: NN` when it only
     carries an earlier beat on. `picture:` says what a beat is made of (`product`, `card`, `real`, `3d`); `setup:` and
     `payoff:` tie the opening to the beat that answers it; `vo:` is the `vo_script.py` line of the beat's phase word
     for word, or `vo: @script`. The film says how the work is done today in the brief's sourced `## Today` words, and
     the last narrated beat states the brief's `outcome` (`references/story-structure.md`).
     `python tools/storyboard.py check STORYBOARD.md` (`--build`, which the build runs, refuses a product beat without
     a problem and a result, a surface the brief does not list, a `setup:` with no `payoff:`, a `vo:` line that differs
     from `vo_script.py` and a plan over `max_length_s`);
     `python tools/storyboard.py sheet STORYBOARD.md` → open `out/storyboard.html`, revise only the cells that change;
     `sheet --mobile --out out/storyboard_mobile.html` for a phone review (one column, tap to zoom).
   - **Lock.** Write `## Locked`. The sketch pass is the default stop; `build_film.py` runs only after the lock
     (`--autonomous` for a drive-it run).
   - **Seams before shots.** `seams.json`: one row per cut. Between cards: every ordinary seam on the current (LEFT), at
     most one reserved vector per act, at most one `type: gl` accent per act (`dur` ≤ 0.5 s, never between two product
     screens). On a locked film a product screen is joined by a cut inside a run (`{"type": "plain", "technique":
     "cut"}`, or no row) and by a dissolve row (`{"type": "dissolve", "technique": "dissolve"}`, 0.3 to 0.8 s, ending
     on the cut) for a time skip, a change of surface, or a card that gives way to the product or follows it. No row
     scales or moves the footage layer: the seam lint refuses it and `camera locked` fails it
     (`references/joins-and-page-fades.md`).
   - **Narration: the words before the voice.** Write `vo_script.py` to `references/narration-writing.md`: one person
     telling a colleague what happened and what the product did. It fails two ways, as an advert (fragments,
     slogans, "not this, that", three beats and a product name) and as a memo (one flat fact per sentence, every
     sentence the same shape). Tell the check which voices do not narrate (people in the film, typed questions, the
     product's own answers): `qa.json` `narration.verbatim_voices`, as the chosen template's README lists them.
     Without the list the voice with the most words is taken as the only narrator. Then, in this order:
     `python narration_lint.py` → fix every fail and read every warning; `python tools/budget.py` → whether the script
     fits `max_length_s`, and what to cut first when it does not (the cap is hard: cut or merge lines, never raise the
     cap). A person reads the script aloud, in order. The check cannot hear, so this is done every time, and only
     then `python narration_lint.py approve --by "<name>"` records it with the name of the person who read. A run with
     nobody to read records `approve --by "<the run>" --delegated`, which never stands for a person: the row
     `narration signoff` warns (it fails under `"require_signoff": "require"`), the release check hands it to the
     owner, and the run's report says that nobody has read the script aloud yet.
     Only after that `python gen_vo_multivoice.py` → narration + word timings (the clock). The generator reads the
     whole script first; in a project whose `qa.json` carries a `narration` block, as the scaffold's does, it refuses
     on a failing finding and honours `require_signoff`. There is no flag that skips the check; `--autonomous` waives
     the sign-off only. It sends only the lines it has no take for (`--refresh` sends all of them again), and it
     leaves the track `vo_<name>.mp3` as it is when the new mix holds the same bytes.
     When a spelling or a line start had to change to read right, copy `templates/pronunciation.example.json` from the
     plugin to `pronunciation.json` and keep only tested entries. With a local speech model (`qa.json`
     `voice_check.model`, else `FDE_WHISPER_MODEL_PATH`; the small size or larger, since a tiny or a base model only
     lists what it hears), `python gates/voice_gate.py . vo_film.mp3` holds the spoken words against the script
     before any render (`references/voice-check.md`).
     Once the picture is keyed to the words the script is locked: set `"mode": "locked"` in `qa.json` `narration`,
     keep a copy of the script the picture was cut to, check every later edit with
     `python narration_lint.py --against <that copy>`, voice it with `python tools/revoice.py film --hold` (only the
     changed lines are sent and every start is kept), run `python tools/ledger.py adopt` (the re-voiced track is a
     stale ledger record until then, and `revoice.py` ends by naming this step) and run
     `python qa_film.py --profile words` (`references/takes-and-revoice.md`).
   - **Footage.** Record with telemetry when you can: `python tools/record_events.py capture --out events.jsonl` (F8 clap,
     F9 stop), then `python tools/record_events.py align events.jsonl --video recording.mp4`. Old tape: `python tools/cursor_track.py recording.mp4 --sheet out/cursor.jpg`
     (a proposal — read the sheet). `python extract_clips.py` → real-pixel clips; `python tools/ledger.py adopt` again; for
     music / fonts: `python tools/ledger.py add <path> --kind music --licence "…" --licence-url … --commercial-ok yes`.
     A locked film shows the screen at the size it was recorded, so record text large enough to read (a product laid
     out at 1600 x 900 CSS px and captured at 1920 x 1080 shows its type 20 % larger) and extract the whole frame
     (`"crop": [0, 0, 1920, 1080]`): a clip cut to a part of the screen fails the camera lint.
     Camera or stock clips go in `footage/raw/` and are put on record before they are used
     (`python tools/ledger.py footage footage/raw/<clip> --third-party stock ...`). `python tools/ingest.py probe <clip>`
     says what a clip is, `python tools/ingest.py normalise <clip>` writes the SDR 1920x1080 constant-rate working copy
     to `footage/work/` and prints its `clips.json` entry, and `python tools/ingest.py check` must print "every clip
     can be extracted" before `python extract_clips.py`. Mark camera clips `"broll": true` in `clips.json`; such a clip
     may take a look recipe (`"grade": {"look": "<id>", "strength": 0.5}`, or a group in `grade_groups.json`, then
     `python tools/grade.py groups --stamp`), which product pixels never do. Before a
     public film `python tools/people_check.py <clip>` writes the sheets a person looks at, and that person records
     `python tools/ledger.py people <clip> --status ... --by NAME`. A wordless hold on real footage is a living still
     (`python tools/living_still.py build <copy> --span A,B --region ...`), never a camera move
     (`references/broll-ingest-and-grade.md`, `references/living-still.md`).
   - **Proposals you accept in the storyboard.** `python tools/camera_from_events.py events.jsonl --out out/camera_auto.json`
     reads the camera policy from `film.json`. On a locked film it proposes no push and no pull-back: it proposes
     highlights and scroll stops (`hl_js` for the `HL` list of `shots.js`, `stops_js` for `FOOT.withScroll`; with
     `--words vo/film_words.json --phases vo/film_phases.json` each is keyed to the word spoken as it starts). Its
     rects are estimates: take each real one from `python gates/highlight_gate.py --find <clip> "<words>"`. On an
     establish-push film it proposes one establish and at most one more move a shot on the 1.0 / 1.35 / 1.6 / 2.0
     ladder (paste `moves_js` into `shots.js`).
     `python tools/idle_detect.py recording.mp4 --t0 W0 --t1 W1 --js scenes/idle.js --clip <clip> --sheet out/idle_<clip>.png`
     per seq clip (cuts and ramps — wire `IDLE.<clip>.proposals.map` into the shot's `play`; caret follow is for an
     establish-push film). A wait played faster than it ran is declared on its shot (`time_lapse: true`); whether the
     film tags it on screen is the brief's `labels.time_lapse` answer.
   - **Cut list.** For every footage shot that plays real motion, one text row (clip, length, start, speed, reverse) in
     `cutlist.txt`: write it by hand, or let `python tools/cutlist.py export --out cutlist.txt` write it from
     `out/timeline.json` once the timeline exists. Then
     `python tools/cutlist.py resolve cutlist.txt --auto-window --fit` (the window with the most motion; speed to the slot,
     never trim it; a short clip holds its end state) → `emit` writes `scenes/cutlist_data.js`; in `shots.js`:
     `play: Object.assign({ at: <cue> }, CUTLIST.<clip>)`; `check --check-length` before the build.
   - **Pilot a look.** Two skins or two choreographies: `python tools/pilot.py scenes/film.html scenes/film_b.html
     --shots 3-6` → `out/pilot.mp4` (A over B on one clock) — pick one as a cut, write why in `## Decisions`. For a
     second skin, `python tools/skin_apply.py skins/cobalt.json --out scenes/skin_data_b.js --no-design` writes its
     loader and a copy of the scene (`scenes/film_b.html`) includes that file; the scene reads no `?skin=` query.
   - **Build the scene.** Devices by moment: `references/picture-doctrine.md`. The scaffold's `film.json` says
     `"product_camera": "locked"`: every recorded product screen is shown whole at scale 1 from the first frame of its
     shot to the last, with no `establish`, no `moves`, no `drift` and no staging. The camera lint refuses the build
     otherwise and `camera locked` fails the film. The eye is led by marker highlights on the product's own text (`HL`
     entries of `kind: 'mark'`, or `'line'` on a dark surface, each keyed to the word that names it, at most two at
     once; the rect comes from `python gates/highlight_gate.py --find <clip> "<words>"`) and by the page's own scroll
     (`FOOT.withScroll(shot, stops)`). A stretch where nothing happens gets real action: run the scroll, step the
     highlight, cut to real footage, or shorten the beat and its words. It never gets a camera move. On a card
     `no long freeze` fails a still stretch of 5 s, and text that types or streams in changes too little to end one:
     a card with typing gets a line, a panel or a marker arriving at least every five seconds, or a shorter beat.
     `allow_push: '<reason>'` on a shot is for a push the owner asked for: at most two a film, each listed with its
     reason in the delivery notes. `"establish-push"` (the whole screen first, then one push) is the legacy policy,
     for a film whose brief asks for it; a film with no `product_camera` key is linted, drawn and judged as on 5.2.6
     (`references/product-camera.md`). A shot may carry its contract:
     `spec: { forbidden: [...], claims: [...], references: [...] }` (gates/spec_gate.py reads the rendered frames). Every number a block or chart shows is a
     `claims.json` value; marks sit on a claim figure or a logged click. Declare the holds: `FILM.holds` for the recreated
     segments, `hold:` on a footage shot that ends settled, never on a footage match-cut (`references/hold-doctrine.md`).
     For everything the scene animates, the eight motion rules of `references/motion-doctrine.md` Part 5 apply; the
     brief's `register` decides which motion devices the scene may call (`references/motion-register.md`).
   - **Labels on screen.** The scene draws the tags the brief asked for (`film.json` `labels`) and no others.
     `labels policy` fails a film that lacks a tag the brief asked for, or that speaks, captions or shows a word of
     `labels.forbid` while `rebuilt_interface` is `false`. The row reads the scene sources, not the frames: look at
     where each tag sits and how long it is up. A label over a product screen is an `OVL.plate` on a blank area: render once
     without it, then `python tools/blank_areas.py out/<film>.mp4 --t0 .. --t1 .. --for "KICKER|line" --id <plate id>
     --write`, look at the `--sheet` picture, and set `anchor: 'auto'` (`references/capability-labels.md`).
     A burned-in caption follows the same rule, and no QA row reads it: look at the frames. Over a product screen it
     lies on a blank part of the screen, or its phase is `"drop"` in `scenes/captions.json`; a phase whose words the
     screen itself spells out is dropped too. At least one line stays on the rail: a film whose `.srt` has no cue
     fails `captions`. A dropped phase is in no caption file the build writes.
     `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --vtt out/<film>.all.vtt --all` writes
     every line (`tools/captions_ass.py` takes the same flag), under another name, because `caption timing` holds
     the film's own `.srt` to the groups the lane shows. The copied `scenes/captions.json` drops six of the sample's
     seven phases by name: write this film's own list.
   - **A beat a camera could not film.** `references/real-footage-and-3d.md`: a 3D shot on `lib/world3d.js` and
     `lib/filmback.js`, built on the first frame of its beat and shot only inside its window; stills with
     `python tools/studio.py --tap <t>`.
   - (with a bed) `python audio/beat_grid.py <bed> --out out/beats_film.json`; `python audio/carve_bed.py vo_film.mp3 --bed <bed>
     --bed-db -12` prints which bands the carve takes — keep `"carve": true`. SFX: `python audio/sfx_synth.py --out audio/sfx`,
     then `sfx_place.py` / `envelope.py` run from the build. The word guard drops a transient within 0.15 s of a spoken
     word; a sync point that must land anyway carries `"force": true` (reported as `forced: true`, still counted by
     `sfx one impact`). Chapters: `"chapters": true` merges automatically for films under 60 s (`{"merge": "auto"}`;
     set `true`/`false` to override) — a 35 s trailer gets one chapter, not six. With no bed, a silent gap between two
     narration lines warns over 2.0 s and fails `wordless hold` over 2.5 s, unless it is declared (`"silent":
     "<reason>"` on the phase before it, or `qa.json` `wordless_hold.allow`).
   - **Customer/industry proof and localization.** For a prospect-specific or generic industry story, follow `references/customer-proof-film.md`
     and, for a kinetic treatment, `references/story-film-recipe.md`:
     measure references for craft only, choose the calm or kinetic treatment, and map every setup claim to later product
     proof. When localization is requested, emit and complete the source-locked caption template, set
     `captions.translation` with `captions.burn:false`, and export `burn_ass`; keep the narration clock and product
     footage unchanged. The narration itself in a second language, on the same edit, is a variant
     (`references/second-language.md`): add `film.json` `variants`, write the target script with the same phase names
     in a scene `<name>_<lang>`, have a fluent reader review it and sign it off
     (`python narration_lint.py approve <script> --by "<name>"`), voice it
     (`python gen_vo_multivoice.py --script <script> <name>_<lang>`), make its clock with
     `python tools/lang_clock.py --lang <lang>` (`--template` adds an `anchors.json` row for every cue word the
     picture uses), then `python build_film.py --variant <lang>` and `python qa_film.py --variant <lang>`. Check each
     film straight after its own build.
   - `node check_cues.js scenes/timing_film_data.js scenes/shots.js scenes/film.html seams.json` — a call listed as
     NOT READ or READ IN PART is a cue nobody checked. The build runs this check itself for a film with `product_camera`.
   - `node scenes/lib/camera.js --curves scenes/timing_film_data.js scenes/shots.js broll/clips.js` — fix every FAIL.
     With a camera policy it also lints the policy, the highlights and the scroll plan.
   - **Studio.** `python tools/studio.py` → http://127.0.0.1:8765 : scrub, frame-step, hot reload at the same t; **T** taps a
     1920x1080 still through the real renderer (`out/taps/`), **Q** runs the quick lint. Before the first studio session or tap, and again after a change
     to `seams.json`, `scenes/captions.json`, `film.json`, `events.jsonl` or `blank_areas.json`, write the scene's data
     files: `node export_timeline.js scenes/timing_film_data.js scenes/shots.js` (the seam ledger, the camera policy, the
     pointer events and `out/timeline.json`) and `node scenes/lib/captions.js scenes/timing_film_data.js
     scenes/captions.json --out out/caption_groups.json --js scenes/captions_data.js` (the caption lane; once
     `out/caption_luma.json` exists add `--luma out/caption_luma.json`, as the build does). The build writes them again
     at every run. Without them the quick lint lists five `script not found` errors, and the preview has no seams or
     dissolves, burns in a caption for every phase, the dropped ones included, and shows no pointer.
     Iterate here; render once.
     After a change to one beat, `python tools/span.py render --beat NN` renders that range with its sound for review.
     A span is review material: QA, the exports, the release check and the delivery step all refuse it
     (`references/span-render-and-review-sheets.md`).
   - **Wording sheet before a long render.** `python tools/wording_sheet.py` → `out/wording_sheet.md`: every sentence
     the film speaks, every caption and every authored on-screen string, with what QA would fail after the render.
     Its "Fix before the render" list must be empty; read its "To check" list. Claims are checked in both directions:
     every claim listed is spoken and sourced, and every number and absolute word the film speaks, captions or draws
     is listed in `claims.json` with a source. A measured time says where its clock starts, how many runs were
     counted, their range and which run is shown (`references/claims-and-wording.md`). The build runs the sheet in
     its preflight and refuses on a finding; `--skip-wording` is for a draft render whose claims are not final.
   - **Build + QA.** `python tools/doctor.py` → `python build_film.py` (plan → preflight → render on software GL → mix →
     master → captions → **credit** → ledger → exports → truth pass) → `python qa_film.py` (the full run, every gate;
     `--profile=picture` is the fast picture set and `--profile=words` the wording gates after a wording change, and
     neither is the full run; `--only <gate,...>` is a scoped run with no verdict) → `python tools/timeline.py`.
     On a `leaks` FAIL: `python tools/mask_propose.py
     leaks.json --verify`, then `--apply`, re-extract, re-run. On a `name scan` FAIL, or for a generic cut:
     `python tools/name_scrub.py --apply`, extract the clips again, `python tools/name_scrub.py --verify`, build and run
     QA again (`references/generic-cut.md`). On an `edges clean`, `shot edges`, `luma steps` or `wordless hold` FAIL read
     `out/qa/edges_clean.json`, `shot_edges.json`, `luma_steps.json` or `wordless_hold.json` (every finding in full)
     and `references/shot-hygiene.md`. On a `colour tags` FAIL `python tools/colour.py probe out/<film>.mp4` prints
     which of the four colour fields differs (`references/delivery-colour.md`). The build writes
     `out/sound_sheet.txt` (measured, not heard); after a person
     has listened, that person's `python audio/sound_sheet.py confirm --by "<name>" --note "<what was listened to>"`
     records it.
   - **Frame pairs.** `python gates/snapshot.py --pairs out/<film>.mp4` → `out/pairs/pairs.jpg` (START | END per segment;
     a `STATIC` pair never moved; on a locked film a product shot whose two stills are the same picture is listed as
     `HELD`, a held product screen; the END still of a segment that leaves through a dissolve is taken 0.3 s before
     the window opens); `python gates/pair_gate.py .` — anchors within 2 px, no unplanned word, no unnamed newcomer.
   - **Takes.** Every build is a take: `python tools/takes.py list | time`; `annotate` after QA; `prune --after-lock` once the
     plan is signed off. A later change is `python tools/cutlist.py bump v3.txt v4.txt --replace 'old=new' --previous-film
     out/<film>.mp4`, a render, and `python gates/identity_gate.py . out/<film>_v3.mp4` to prove the rest unchanged.
     `python tools/clean.py` lists what the project can give back to the disk (a dry run; `--delete` removes what can
     be made again; older takes and drafts go only with `--include` and after the sign-off)
     (`references/disk-and-cleanup.md`).
   - **Review pack.** `python tools/review_pack.py build --project . --film out/<film>.mp4` → send `out/review/index.html`
     → **Approve start / Approve end** per beat (END first — it is the frame the next cut lands on; once `approvals.json`
     exists the build refuses while an END is unapproved) → resolve comments → `python tools/review_pack.py --lock --by "Name"`;
     the `review lock` gate passes after that. The name is the reviewer's own: the lock is theirs to give.
   - **Review notes.** `python tools/review_sheets.py` writes the film's own frames to `out/review/sheets/` (every beat,
     five frames around every cut, the beats at phone width). Run the shared reviewer specification on the film in
     `out/` (Claude agent; Codex separate no-edit pass) before the owner is asked to approve it. The reviewer takes
     a first-viewer pass on the sheets with only `STORYBOARD.md` beside it, before it reads anything else, and ends
     with the whole-cut pass (`references/whole-cut-review.md`). Each note is one
     line: the time, where, the problem, the exact change, what stays; three priorities, no numeric score. Fix in
     this order: wording, then timing, then detail. `python tools/review_notes.py import notes.txt`
     (each note snaps to the nearest cut / seam / shot boundary) → `decide N --accept|--reject --why "…"` → the table lands in
     `DELIVERY.md` with the share pack. Rejections are kept on purpose.
   - After the first reviewed build: `python gates/snapshot.py scenes/film.html --update` freezes golden frames.
   - **Sound proof.** After the build `cue sync` (sfx_gate) locates every SFX in the finished audio; `python audio/cues_check.py
     --cues out/cues_film.json --film out/<film>.mp4` prints the per-cue offsets. `--shutter 240` on `render_frames.js` only when
     a card slide should smear like a camera (default off). On a locked film give the windows by hand
     (`RENDER_SHUTTER_WINDOWS`) and leave the product shots out: the measured windows would blur a page while it
     scrolls (`references/motion-blur-shutter.md`).
   - **Export.** `python tools/export.py --preset linkedin,booth_loop,youtube,share_pack` (`--closure hardcut` when the film
     opens and closes on the same composition — the score and the fallback are recorded). A vertical or square cut
     (`--preset vertical_9x16`, `square_1x1`) keeps the whole picture in a band by default; `--fill reflow` makes the
     crop follow a track: `node scenes/lib/stage.js --reflow 9:16 --track out/camera_curves.json --total <END> --out
     out/stage_reflow_9x16.json`, then `--preset vertical_9x16 --fill reflow`. On a locked film the camera does not
     move, so that track gives a window that stays in the centre: give `--track` a cursor or caret track instead,
     one JSON list of `{t, x, y}` in film seconds, with `--source 1920x1080` when the positions are recording pixels
     (`references/staging-and-reflow.md`). Make exports and share packs from the
     film in `out/`, before it is delivered: delivery moves it out of the project.
   - **Shorter cuts.** `python tools/cutdown.py list`, `new exec --recipe executive`, edit `cuts/exec.json`, `plan exec`,
     `build exec`; look at `out/cuts/exec/joins.jpg` and listen once (`references/cut-downs.md`). A poster frame:
     `python tools/poster.py --at auto`.
   - **Release check.** `python tools/release_check.py [--post post.txt]` reads the ledger, the claims, the sign-offs,
     the brief's list of invented names, the text of the post and one frame a second of the finished film, and
     writes `out/RELEASE_CHECK.md` in three parts: no blocker, fix first, only the owner can confirm. Report the
     three parts to the requester as they are. It never says a film is safe, and neither does the agent
     (`references/public-release-check.md`).
   - **Deliver.** The film is a draft, `out/<Title>_DRAFT_v<N>.mp4`, until its owner approves it. A film whose picture
     carries the Draft mark (`labels.draft: true` while the status is not approved) is not delivered. For that film
     the order is: review, approve, render once more, check, deliver. After the owner's approval set
     `"status": "approved"` in `film.json`, render again (`python build_film.py`, not `--skip-render`: the mark is
     then not drawn) and run QA again, with the release check for a public film. The build keeps the mark on
     record: each render in the receipt `out/seg_<name>.render.json`, each build in its take (`draft_mark` in
     `out/takes.jsonl`), and a build with `--skip-render` keeps the value of the picture it reuses. The refusal
     follows the record of the latest render: a film rendered with the mark is refused whatever `film.json` says
     now, until it is rendered again. Exports and shorter cuts made from the marked build carry the mark too:
     `tools/export.py` warns for every preset and writes `"draft_mark": true` into the export's record, and a share
     pack made after the status was set to approved and before the approved render says in its `DELIVERY.md` that
     its pictures carry the mark. Make the ones that go out from the approved render. A film that answered
     `draft: false` carries no mark. Then
     `python tools/deliver.py --approved-by "<the owner's words>"` moves one verified copy and its captions to the
     delivery folder and writes the approval into `DELIVERY.md`. It refuses while a gate fails, without a full-profile
     QA report for this file, for a public film without a release check of the same file with nothing to fix first,
     and for a film that still carries the Draft mark. Never copy a draft into the delivery folder by hand.
   - Render notes: the default is software GL (frames identical on every machine; a DOM shot in 80 ms); `RENDER_GL=hardware`
     is for previews only — never mix the two in one film. A scene with a 3D title renders with `"workers": 1`; a scene
     with a 3D world renders with one worker, or builds the world on the first frame of its beat. Known limit, older
     than 5.3: a caption lane that is lifted (to clear an overlay, or to lie on a blank part of a product screen) can
     be captured up to three levels apart on a few dozen pixels of one frame, right after a word changes state, from
     one render to the next. The capture hashes the build writes to `out/seg_<name>.frames.json` show it.

Remind them of the hard rules:
- **Product camera.** A new film is `"product_camera": "locked"`: every recorded product screen is shown whole at
  scale 1, with no push, drift or zoom. Marker highlights on the product's own text and the page's own scroll lead
  the eye. `"establish-push"` (the whole screen first, then one push) is the legacy policy, kept for a film whose
  brief asks for it. A film with no `product_camera` key behaves exactly as on 5.2.6.
- **Joins.** Joins are declared in `seams.json`. Between cards: a seam, same axis, same direction, mid-flight on both
  sides. On a locked film a product screen is joined by a cut inside a run (a plain row, or no row), or by a
  dissolve row (`type: "dissolve"`, 0.3 to 0.8 s) for a time skip, a change of surface or a card next to the
  product, and no row scales or moves it. Never a fade through the
  ground between scenes; a shader transition crosses footage only inside its ≤ 0.5 s window and never between two
  product screens.
- Product footage is never recoloured, warped, grained or redrawn; masks are small soft blurs. Ask before masking
  code. Camera footage marked `"broll": true` may take a look recipe, inside the bounds the `broll grade` row holds.
- **Narration.** One person telling a colleague what happened and what the product did: no slogans, no three-beat
  closes, no persuasion formula, and no row of flat one-fact sentences either. The check runs, and a person reads
  the script aloud, before any speech is synthesized. A run with nobody to read records a delegated sign-off, and
  QA and the release check say so.
- **Story.** Every product beat states its problem, the capability, the proof and the result. The film says how the
  work is done today, with a source, and closes on what changed for the customer in the customer's own terms.
  `max_length_s` is a hard cap.
- **Claims.** Checked in both directions (gates `claims listed`, `claims sourced`, `absolutes`, `latency sourced`):
  every claim listed is spoken and sourced, and every number and absolute word the film speaks, captions or draws is
  listed in `claims.json` with a source. A measured time says where its clock starts, how many runs, their range and
  which run is shown. A figure the narration speaks is on screen while it is spoken. Charts take claim ids, never
  numbers; every beat carries a truthfulness tag (`real:`); a placeholder never ships.
- **Labels.** What the film labels on screen (synthetic data, a rebuilt interface, a time-lapse, a draft mark, small
  print on the close) is the brief's decision, written to `film.json` `labels`. None has a default. `labels policy`
  fails a film that lacks a tag the brief asked for, or that carries a forbidden label word.
- **Media.** Nothing is cleared by default. A narration voice may be shown to internal and customer audiences until
  a person records that its terms allow publishing. Any video that is not the product recording is third-party
  until its licence, what it shows and who is in it are on record.
- **Release.** A film is a draft until its owner approves it. One delivery step moves one verified copy and records
  the approval in the owner's words. The release check gives three lists and never says a film is safe.
- **Motion.** An element that has arrived stays put. Continuing motion belongs to content that is really changing.
  A camera move needs a destination. Passing the target and settling back is for physical objects only. Animate
  together only properties with the same intent. The delay between items is shorter than one item's animation. The
  focal element moves first. Exits are 40 to 50 percent shorter than entrances.
- On-screen text is a hero word, a stat or a one-word emphasis — never a narration sentence. Nothing authored in the
  bottom 17 % except the caption lane and the credit.
- Everything the scene loads is a local file inside the project — a URL in the scene is a bug. No wall clock, no
  unseeded randomness; GSAP only through `MOTION` (`tl.set` inside a block, `MOTION.set` outside — a bare `gsap.set`
  never renders); **never `will-change`** in a scene or a lib (the lint refuses it: a promoted layer rasters at a
  scale the compositor picks from history and two renders stop matching). Proof is two 3-worker renders made while
  the machine is busy with an empty `framemd5` diff.
- Type floor: labels, kickers, ticks 16 stage px (24 px at 1080p), body 18, headlines 40 — `design.md → scale`. A
  figure the narration speaks reads at 28 px or more at 1080p on the recorded screen (`claim legible` warns below it).
- No customer names or internal identifiers in the scenes, the VO, the examples or `events.jsonl` in the repo.
- **Creator credit follows the brief.** Keep the default credit on every export unless omission is explicitly
  requested. For omission, set `film.json` to `creator_credit:false` and `BRIEF.md` to `credit: none`; QA verifies absence.

What the agent refuses, and says why when it does:
- To assume one of the seven brief answers of step 3a, or to keep the copied example's answer for one of them
  (the Acme sample built as it ships keeps its own brief).
- To make speech before `python narration_lint.py` has no fail left, to look for a way round the generator's
  refusal, or to record a read-aloud that nobody did. Where a person can read the script aloud, no speech is made
  before they have. A run with nobody to read records the delegated sign-off and says so in its report.
- To record a statement in a person's name. The read-aloud sign-off (`narration_lint.py approve --by`), the review
  lock (`review_pack.py --lock --by`), a voice confirmation (`ledger.py voice --confirmed-by`), the vetting of a
  clip (`ledger.py footage --checked-by`), a people review (`ledger.py people --by`), the register check of an
  invented name (`ledger.py name --checked-by`), the listening record (`sound_sheet.py confirm --by`) and the
  approval (`deliver.py --approved-by`) carry what a named person said or did. A delegated run says what it did in
  its own name, never in theirs.
- To add a camera move to a product screen of a locked film: as the remedy for a still stretch, to get past
  `no long freeze`, or because a screen looks static. `allow_push` is for a push the owner asked for, with the
  owner's reason.
- To put a label on screen that the brief did not ask for (the words recreated, simulated and mock-up among them),
  or to leave out one it did ask for.
- To treat a voice or a clip as cleared because nobody objected. Publishing a voice needs the recorded
  confirmation; third-party footage needs its record.
- To add a number, an absolute word or a "today" figure with no source, or to list a real claim under `not_claims`
  so that a row passes.
- To raise `max_length_s`, or to stretch motion to fill a slot, so that a script fits. The words are cut.
- To make a check pass by switching it off. A waiver carries its written reason, and `--skip-wording` is for a
  draft render.
- To call a film safe to publish, or to call it approved. The agent reports the three lists of the release check as
  they are; the owner approves.
- To deliver a draft: to copy a `_DRAFT_` file into the delivery folder, to deliver without the owner's own words,
  or to deliver a film that still carries the Draft mark, a span or a review patch.

Use forward-slash paths and platform-appropriate copy commands.
