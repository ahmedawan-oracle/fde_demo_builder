# Changelog

## 5.3.0 - Plain narration, whole product screens, checked claims

The changes come from the films made since 5.2.0 and from their review notes. Every new key is optional. A project
made before 5.3 that sets none of them is checked and built exactly as before, apart from what is listed under
Changed and Fixed: a new QA row passes with a `not configured` note when its key or file is absent. Each difference
is one entry there, and the delivery colour is the one that changes every delivered file. A project carries its own
copy of the scripts, so nothing changes for it until the 5.3 scripts are copied in. The defaults that differ for a
film scaffolded from 5.3 are at the end.

### Added

- **Narration standard, check and sign-off.** `references/narration-writing.md` is the one home for how narration
  is written: one person telling a colleague what happened and what the product did. `python narration_lint.py`
  reads `vo_script.py` before any speech is made, and QA repeats it as the rows `narration lint`,
  `narration devices`, `narration terms` and `narration signoff`. It finds what a voice cannot say, a sentence of
  more than 26 words, glossary and banned wording (`glossary.json`), a superlative outside a sourced claim, and the
  advert devices counted against a ceiling for the film's register (boardroom, product, showreel); the usual shapes
  of memo cadence are warnings. `approve --by "<name>"` records that a person read the script aloud, and
  `--against OLD_vo_script.py` checks a revision once the picture is keyed to the words. The check cannot hear:
  the read-aloud is a person's job, every time.
- **Takes and re-voicing.** `python tools/revoice.py <scene>` voices only the lines that changed. With `--hold`
  every phase keeps its start and the change is taken up by the silence after the line, so no cut, scroll or
  highlight moves. After any re-voice run `python tools/ledger.py adopt` again: the track changed, and
  `media ledger` fails a record that no longer matches its file. In a project with a media ledger the tool ends
  a run that wrote files by naming that step. A run that stops while it replaces the files of a scene leaves
  `"unfinished"` in `vo/<scene>_takes.json`. The next run finishes it: `python gen_vo_multivoice.py <scene>` on a
  clock that is not held, `python tools/revoice.py <scene> --hold` on a held one, with or without a phase named.
  `build_film.py` refuses to build until then. → `references/takes-and-revoice.md`
- **Product camera.** `film.json` `"product_camera": "locked" | "establish-push"`. Locked: every recorded screen
  whole at scale 1; `mark` and `line` highlights on the product's own text; the page's own scroll
  (`FOOT.withScroll`); `allow_push: '<reason>'` for at most two pushes the film's owner asked for.
  Establish-push: one establish and at most one more move a shot, never in and back out. Rows `camera locked`,
  `camera runs`, `highlight fit` and `claim legible` (warnings only); `python gates/highlight_gate.py --find <clip>
  "<words>"` gives the rect of a marker; `no long freeze` allows 6.5 s inside a product shot of a locked film.
  → `references/product-camera.md`
- **Joins and page fades.** Two rows for the seam ledger: `"type": "dissolve"` (0.3 to 0.8 s, ending on the cut;
  nothing is scaled or moved) and `"type": "plain"` (a cut inside a run). On a locked film the seam lint refuses,
  and `camera locked` fails, a row that scales or moves the product screen. A scrolled page fades out at the edge
  of its band, and `tools/camera_from_events.py` proposes highlights and scroll stops for a locked film. Two older
  checks read a dissolve as the join: `gates/snapshot.py --pairs` takes the END still of a segment that leaves
  through one 0.3 s before the window opens (the frames next to a dissolve are softer in the encoded film; 0.1 s
  for a segment too short for that), and `hold still` measures a hold up to the opening of the window and, for a
  card that arrives through a dissolve, what moved before the hold from the opening of the window. With no
  dissolve row both read a film as before. → `references/joins-and-page-fades.md`
- **Shot hygiene.** Four rows: `edges clean` (no line of product text cut by a frame edge or a scroll stop),
  `shot edges` (no loading line, spinner, blank frame or run-out footage at a shot end; no camera footage that
  changes picture inside a shot), `luma steps` (no unplanned one-frame brightness change, no dissolve that dims
  below both of its ends; a dim that stays between the brightness of the two ends is not seen)
  and `wordless hold` (with no music bed a silence over 2.0 s warns and over 2.5 s fails, unless it is declared).
  `python gates/shot_edges_gate.py --luma <film.mp4>` lists every cut, short shot, pop, step and dip of any film.
  Camera clips are marked `"broll": true` in `clips.json`. → `references/shot-hygiene.md`
- **Claims in both directions.** Rows `claims listed`, `claims sourced`, `absolutes` and `latency sourced`: every
  number and absolute word the film speaks, captions or draws is listed in `claims.json` with a source (`numbers`,
  `words`, `not_claims`), and a measured time says where its clock starts, how many runs were counted, their range
  and which run is shown. A claim to stand above everything else (first, only, best, instantly, guaranteed) fails
  outside a sourced wording; a sweeping word (every, all, never, always) is a warning, and `qa.json` `"absolutes":
  {"sweeping": "fail"}` makes it fail. `python tools/wording_sheet.py` lists every sentence, caption and on-screen
  string with the same findings before a long render, and the build's preflight runs it (`--skip-wording` for a
  draft render). The rows that read captions (`claims listed`, `absolutes`, `screen terms`, and `labels policy`
  when it looks for forbidden label words) say in a `warn:` when the film's `.srt` is older than `vo_script.py`
  and was not read. → `references/claims-and-wording.md`
- **Labels as a decision.** `film.json` `labels` holds the brief's five answers (`synthetic_data`,
  `rebuilt_interface`, `time_lapse`, `draft`, `close_small_print`); none has a default. Rows `labels policy` (the
  tags asked for are authored, no forbidden label word) and `screen terms` (no glossary `never` form or retired
  word in a caption or on screen). With `labels.draft` true the scene draws a Draft mark until the film is
  approved. Every render records whether the scene drew the mark, in the receipt beside the picture
  (`out/seg_<name>.render.json`) and in the take (`out/takes.jsonl`, `draft_mark`), and a build with
  `--skip-render` keeps the value on record for the picture it reuses. `tools/deliver.py` refuses while
  `labels.draft` is true and the status is not `approved`, and it refuses a film whose picture is on record with
  the mark, whatever `film.json` says by then. So the order is: review with the mark, set `"status": "approved"`,
  render once more (`python build_film.py`, not `--skip-render`), run the checks again, deliver. `tools/export.py`
  exports such a film and warns that the export carries the mark; in a share pack made after the approval and
  before the new render, `DELIVERY.md` says so too. The status is read trimmed and without regard to capitals by
  the scene, the build, the narration check, the row `labels policy`, the export and the delivery tool, so
  `"Approved"` is approved.
- **Story.** The brief asks for the kind of film, who may see it, the hard cap (`max_length_s`), the outcome in the
  customer's terms, how the work is done today with a source, the product surfaces a beat may be recorded on and
  the five labels; `python tools/brief.py BRIEF.md --seed-film --write` writes the answers into `film.json`. A
  recorded product beat states `problem:`, `capability:`, `proof:` and `result:`, and `storyboard.py check --build`
  refuses one with no problem and result, a surface the brief does not list, a setup with no payoff, a `vo:` line
  that differs from `vo_script.py` and a plan over the cap. `python tools/budget.py` says before any voice is made
  whether the script fits and what to cut first. Built-in row `length cap`. A fourth film template, `pitch`.
  → `references/story-structure.md`
- **Media ledger: nothing cleared by default.** A generated narration voice is on record for internal and customer
  showings; before a public film `python tools/ledger.py voice --confirmed-by NAME --terms-url URL` records that a
  person read the service's terms. A video that is not the product recording is third-party until
  `ledger.py footage` records its kind, its licence and what it shows, and `ledger.py people` who is in it;
  `python tools/people_check.py <clip>` makes the sheets a person reviews. Rows `voice licence`, `footage vetted`
  and `people cleared`. → `references/third-party-footage.md`, `references/media-ledger-and-export.md`
- **Release check and delivery.** `python tools/release_check.py` reads the ledger, the claims, the sign-offs, the
  text of the post and one frame a second of the finished film, and writes `out/RELEASE_CHECK.md` in three parts:
  no blocker, fix first, only the owner can confirm. It never says a film is safe. It also reads the brief's
  `## Invented names` list: a name on it that the ledger has no entry for goes to the owner's part. A film
  with a `delivery` block is `out/<Title>_DRAFT_v<N>.mp4` until
  `python tools/deliver.py --approved-by "<the owner's words>"` moves one verified copy to the delivery folder and
  writes the approval into `DELIVERY.md`. The tool puts a delivery on record as pending in `out/delivery.json`
  before the film moves; a run that was stopped is finished by the next one, and a file in the delivery folder
  that no record names is not adopted. → `references/public-release-check.md`
- **Review.** `python tools/span.py render --beat NN` (or `--range`, `--shots`) renders one range with its sound,
  and `--patch` puts it into the previous take. A span and a patch are review material: export, QA, the release
  check and delivery refuse them. `python tools/review_sheets.py` writes a beat sheet, five frames around every cut
  and a phone-width sheet. `references/whole-cut-review.md` gains the first-viewer pass and one form for a note
  (time, where, problem, the exact change, what stays), with three priorities, no numeric score and the fix order
  wording, timing, detail. `qa_film.py` gains `--profile words` (narration, claims, labels, text) and `--only a,b`
  (a scoped run, which says it is not a release verdict). → `references/span-render-and-review-sheets.md`
- **Cut-downs and a poster frame.** `cuts/<name>.json` lists the sentences to keep, and `python tools/cutdown.py
  build <name>` cuts the picture and the stems in the measured pauses of the voice, lays the bed again, masters to
  the same loudness, stamps the credit and checks the result, without rendering or voicing again (`new <name>
  --recipe event|executive|sales|social` writes a first list). Row `cutdown joins`. `python tools/poster.py --at
  auto` writes a poster frame at 1920x1080 and 1280x720; a film with `"open": "poster"` gets its `open frame` row
  from the poster gate. → `references/cut-downs.md`
- **Second-language narration on one edit.** `film.json` `variants`, `gen_vo_multivoice.py --script`,
  `build_film.py --variant <lang>` and `qa_film.py --variant <lang>`. `tools/lang_clock.py` re-times every cue
  word of the source narration onto the second voice, and the row `variant cues` fails a clock that is missing,
  stale or out of order. Word cues compare the letters and digits of any script, and a script written without
  spaces gets phrase captions. As on 5.2.6, the word of a caption override and the words handed to a hero yield
  are still matched by their ASCII letters and digits, and `pair words` and `pair roster` read only words that
  begin with a Latin letter. → `references/second-language.md`
- **Generic cut.** `python tools/name_scrub.py --apply` finds a name on the brief's never-on-screen list wherever
  the footage shows it and writes blur entries into `clips.json` that cover only its letters. `extract_clips.py`
  blurs the frames, `--verify` reads them again, and the row `name scan` reads the finished film every 3.5 s, at
  both ends of every footage shot and in the captions. The leak gate says how many of the extracted frames it read
  and can read the finished film on a cadence (`leak.film_every`). → `references/generic-cut.md`
- **Voice check.** With a `voice_check` block in `qa.json` and a local speech model, the rows `voice heard` and
  `voice sync` transcribe the finished film and hold it against the script word by word: a wrong figure or name
  fails (with a model of the small size or larger; a smaller one only lists what it finds), and the places worth
  a listen are listed. `python audio/sound_sheet.py` writes every sentence, pause, effect and bed part as
  measured, under the heading "measured, not heard", and `confirm --by` records that a person listened.
  `pronunciation.json` keeps the spellings that were tested for a voice. → `references/voice-check.md`
- **Camera footage.** `python tools/ingest.py normalise <clip>` writes one SDR, constant-rate, upright 1920x1080
  working copy, and `tools/living_still.py` makes a held photograph with one moving region or a clip that loops.
  `normalise` refuses a second source for one working copy and a file at the copy path that it has no record of
  making. B-roll is graded with look recipes (`looks/*.json`) shared through `grade_groups.json`; the row
  `broll grade` holds a graded clip to the bounds of its ledger record and `look continuity` (warnings only)
  compares the story shots. Product pixels are still never recoloured. → `references/broll-ingest-and-grade.md`,
  `references/living-still.md`
- **Real footage and photographic 3D.** `lib/world3d.js` (a place built once and put back to its built state
  before every frame: filmic tone mapping, fog, a sky with a low sun, lamps with pools, seeded textures, water) and
  `lib/filmback.js` (sub-frame motion blur, depth of field by rows, bloom, glare, grain seeded by the frame
  number). → `references/real-footage-and-3d.md`, `scripts/film/scenes_world3d_demo.html`
- **Capability labels and a motion register.** `OVL.plate` draws a kicker and one short line on a dark plate over a
  blank part of the product screen; `python tools/blank_areas.py` finds that part, and the row `overlay on blank`
  fails a plate that covers ink, is up while the camera moves or is still up at a join. `film.json` `register`
  (boardroom, product, showreel) says how much motion the audience accepts, and the row `look register` holds the
  scene's device calls and shader seams to it. → `references/capability-labels.md`,
  `references/motion-register.md`
- **Delivery colour gate.** Rows `colour tags`, `colour round trip` and `edge columns`
  (`gates/colour_gate.py`); `python tools/colour.py probe <video>` reads a file against the policy described under
  Fixed. → `references/delivery-colour.md`
- **Scene lint.** 27 new rules, all warnings, so a film that passed 5.2.6 still passes: `--strict` keeps failing
  on the 5.2.6 warnings only and `--strict=all` fails on these too. One line is waived with a `lint-allow: <code>`
  comment, `--rules` lists the rules and `--seek-proof` repeats the timeline measurements under Node. Shader
  numeric domain: `shader_pow_signed_base`, `shader_root_log_domain`, `shader_trig_unclamped`,
  `shader_normalize_zero`, `shader_divide_unfloored`, `shader_smoothstep_edges`, `shader_mod_zero`. Draw-on:
  `draw_on_end_cap`. Timeline seek order: `tl_overlap_same_property`, `tl_set_inside_tween`,
  `tl_relative_overlap`, `tl_repeat_reads_start_again`, `tl_hidden_end_no_opacity`, `tl_zero_time_hide`,
  `tl_unstable_baseline`, `tl_repeat_count`, `tl_child_visibility_order`, `tl_library_before_load`,
  `tl_layout_read_in_callback`. Scene hazards: `random_uuid`, `server_root_path`, `stylesheet_url_unresolved`,
  `footage_slot_exceeds_source`, `transform_3d_oversize`, `selector_matches_style_text`, `window_never_visible`,
  `world_one_worker`. → `references/lint-and-determinism.md`
- **Charts.** A chart can carry a heading, an attribution line read from the claims' own source text, a reference
  line, one emphasised series, a count of 1.2 to 1.6 s that ends on its spoken word, one note, direct labels on a
  donut and declared race swaps; a chart that uses none of them is drawn as before. Row `chart source`.
  → `references/story-blocks.md`
- **Chat reveal caret.** `BL2.chatReveal` takes `caret: 'text'`: the caret then stands directly after the last
  typed character of a question that fits on one line, where it otherwise stands at the right end of the field,
  beside the send button. Without the option the block draws what it drew on 5.2.6. The sample's opening card
  uses it. → `references/story-blocks.md`
- **Motion rules.** Eight written rules for anything a film animates, with no new library code: an element that
  has arrived stays put, a camera move needs a destination, exits are 40 to 50 percent shorter than entrances,
  and five more. → `references/motion-doctrine.md` Part 5
- **Standing preferences and disk.** `python tools/prefs.py` keeps a person's lasting rules in one private file
  outside any project and proposes the matching `film.json`, `qa.json` and glossary keys as a diff; nothing is
  written without `--write`. `python tools/clean.py` lists what a project can give back to the disk, deletes only
  with `--delete`, and `--estimate` compares what the next build writes with the free space.
  → `references/standing-preferences.md`, `references/disk-and-cleanup.md`
- **Doctor.** New rows `ffmpeg build`, `ffmpeg b-roll filters`, `voice check`, `disk budget` and
  `footage sources`; `python tools/doctor.py --selftest`.
- **One runner for the repository's checks.** `python scripts/run_all_checks.py` compiles every Python file,
  parses every JavaScript and JSON file, fails when a text file holds an invisible or a control character, and
  runs the repository tests and every module selftest, one at a time (`--fast`, `--only TEXT`, `--list`). New
  repository tests hold the copy lists of the three scaffold commands (and the kit's own files against the
  hygiene patterns of `qa.example.json`), the colour policy, the one reading of figures and absolute words, the
  narration check, the generator and the scope flags of the QA runner.

### Changed

What differs for a project made before 5.3 that sets no new key, once it runs the 5.3 scripts. The last entry is
about the plugin's own command, agent and skill files, which are not part of a project.

- **Narration generator: checks before the first line is sent.** `gen_vo_multivoice.py` reads every selected scene
  first: a voice that is not in `VOICES`, an empty line or two phases with one name stops the run before any text
  leaves the machine. A scene name that is not in the script and an unknown option are errors (exit 2), where
  5.2.6 did nothing. When `narration_lint.py` sits beside the generator the narration check runs; without a
  `narration` block in `qa.json` it prints one line with the number of findings and carries on. A `qa.json` that
  is there and cannot be read stops the run, because the generator cannot tell whether the check is enforced;
  5.2.6 never read the file.
- **Narration generator: the take record.** A line that did not change is not sent again (`--refresh` sends it).
  Every take is checked to be the whole line and asked for again, four tries in all, before the run stops.
  `vo/<name>_takes.json` and `vo/.cache/` are new, and word marks carry the engine's own word length `d`.
  A project scaffolded from 5.3 lists `vo/.cache/`, `.history/` and `scenes/events_data.js` in its `.gitignore`
  (`commands/new-film.md`, step 4); a project made before 5.3 adds the three lines by hand.
  The track `vo_<name>.mp3` is replaced only when the new mix differs from it, so a run that changes nothing
  leaves the file and its time as they were (also through `tools/revoice.py`).
  `gen_vo.py` reads every beat first and checks its takes the same way when `tts_providers.py` sits beside it.
- **Captions keep their timing.** A caption word still ends by the 5.2.6 window rule, whether or not the timing
  carries `d`; `"grouping": {"wordEnds": "engine"}` in the captions config reads the engine's length. A project
  that fed a `d` of its own into the timing gets the window rule unless it sets that key.
- **Scene lint: rule codes in the plugin's own words.** Sixteen codes that 5.2.6 printed have new names, and the
  messages or hints of six of those rules are reworded. What is found, its severity and its line are unchanged,
  with one exception: `media_driven_by_script` no longer reports `KIT.load()` on an upper-case library namespace
  (it still does when the same script uses that name as a media element or binds it to an element with
  `new Audio`, `createElement`, `querySelector`, `querySelectorAll` or `getElementById`).
  For a script file the kit generates (the timing, clip, skin, seam, caption and event data files, and the
  libraries under `node_modules`) the hint of `asset_file_not_found` names the command that writes it.
  No project file names a rule code. The codes say what each reports: `clock_or_random_in_scene` (a wall clock
  or an unseeded random number in a scene script), `media_driven_by_script` (a script that plays, pauses, loads or
  seeks a media element), `media_tag_self_closed` (a `<video/>` or `<audio/>` written self-closed),
  `example_url_in_scene` (a web address on a stand-in host), `comment_shows_as_text` (`/* */` in markup),
  `tag_left_open` (a `<` inside a tag that was not ended), `font_source_installed_only` (an `@font-face` with
  `local()` sources only), `media_load_switched_off` (`preload="none"`), `asset_file_not_found` (a script,
  stylesheet, image, font, clip frame, sound or timing file that is not on disk), `z_index_below_zero`,
  `style_tags_do_not_pair` and `script_tags_do_not_pair`, `transition_declared_in_css`,
  `whole_frame_cover_at_load` (a full-frame layer that is opaque as authored), `scene_over_line_limit` (a scene of
  more than 300 lines) and `stage_size_differs_from_capture` (html, body or #stage not 1280x720).
- **QA scope flags.** `--profile picture` written with a space now runs the picture profile; 5.2.6 read only the
  `--profile=picture` form, ignored the other and ran the full profile. An unknown profile, a bare `--profile` and
  an unknown `--only` name exit 2 before anything is measured.
- **Picture profile.** It runs 18 modules where it ran 12: the camera policy, highlights, edges, shot edges, labels
  and colour are added. On a film with no new key their rows pass as not configured, apart from the three colour
  rows (see Fixed).
- **`voices even`: the 1.2 s spread.** The spread of a phase is read two ways, each with its own limit: on the
  fixed grid of 5.2 (windows that do not overlap, from the first sample, silence counted; `voice_spread_db`, 8 dB,
  as before) and on speech-only windows (the same window slid over the take a thousandth of a second at a time,
  counted when speech fills 60 percent of it; `voice_spread_speech_db`, 12 dB, a new `qa.json` key). On a film
  with no new key a take fails on spread only when both readings are over their limits: a take that 5.2.6 failed
  because a window fell on a pause now passes and is named in the row, a take over on the speech-only reading
  alone is a warning, and no take that 5.2.6 passed fails. A `voice_spread_db` set in `qa.json` stays the limit of
  the fixed grid and is never used for the speech-only reading. Word marks written before 5.3 carry no length, so
  such a take is read from its level. On a film with `product_camera` in `film.json` or a `narration` block in
  `qa.json` the speech-only reading decides. `gates/audio_gate.py` and `audio/voice_presets.py` are copied into a
  project together. → `references/audio-carve-and-beats.md`
- **Build.** When the environment check of the preflight fails, the build prints the rows that failed and their
  hints before its `REFUSING: environment not ready` line, which now names `python tools/doctor.py --fast` (the
  same checks) and, for a row that says timeout, says to close other heavy programs and start the build again.
  The preflight adds a disk estimate (a warning) and writes `out/wording_sheet.md`; a full render also
  writes `out/seg_<name>.frames.json` (the hash of every captured frame), `out/seg_<name>.render.json` (the render
  receipt), `out/master_<name>.json` and `out/sound_sheet.txt`, and each take in `out/takes.jsonl` gains `picture`
  and `draft_mark`. `export_timeline.js` writes two more generated files into `scenes/` on every run,
  `film_cfg_data.js` and `blank_areas_data.js`, also for a film that sets none of the keys and whose scene loads
  neither. No frame changes. The share pack carries the two sheets, and its `DELIVERY.md` gains the section "What
  is real, rebuilt and synthetic" and, in a project that has `audio/sound_sheet.py`, the section "Sound" and a
  `listening` row among the decisions; its closing sentence is the 5.2.6 one. The capture hashes show a limit
  that is older than 5.3: a caption lane that is lifted (to clear an overlay or product text) can be captured up
  to three levels apart on a few dozen pixels of one frame, so the hashes of two renders of such a film can
  differ on a frame or two.
- **Cue check.** `check_cues.js` honours the occurrence in `wt(phase, word, n)` and reads double-quoted phases and
  mapped word lists, so a cue that names an occurrence its phase does not reach now fails when the check is run by
  hand. A cue with no letter or digit matches only a token spelled the same.
- **Word cues and captions of a narration that is not plain ASCII.** `wt()` and the tools that follow it compare
  the letters, marks and digits of any script, in every film. A cue with a letter or a digit, written in ASCII
  like its whole phase, keeps the time 5.2.6 gave. Otherwise a cue can move. A word in another script finds its own
  token, where 5.2.6 took the first token of the phase that had no ASCII letter or digit. `wt(phase, word, n)`
  counts that word only, so a number that picked the n-th such token lands on the phase start. A cue that matched
  only because 5.2.6 dropped every character outside a-z and 0-9 lands on the phase start too: `'caf'` for the
  token café, `'42'` for a token that also holds a counter in another script, a word typed with an ASCII
  apostrophe where the token has an ʻokina. In `seams.json` or `reveals.json` a cue word that no token matches
  stops the export. `film.json` `bed_anchor` follows the same comparison. A phase in a script written without
  spaces (Japanese, Chinese, Thai, Lao, Khmer, Myanmar) gets phrase captions; `"unspaced": false` in the captions
  config keeps the word groups of 5.2.6. The build runs the cue check only with `product_camera` or for a
  variant, so run it once by hand on such a film after the 5.3 scripts are copied in:
  `node check_cues.js scenes/timing_film_data.js scenes/shots.js scenes/film.html seams.json`. It lists the cues
  that no longer resolve; a cue that moved onto its own word passes, so look at that shot.
  → `references/second-language.md`
- **Media ledger.** A voice record written from now on no longer says it may be used commercially. The next
  `ledger.py adopt` classes a video that is not the product recording as third-party and removes a provider
  profile name or config path that 5.2.6 wrote into a voice record. Until that adopt the three new ledger rows
  pass on a film that is not public and list what is open. After it `footage vetted` fails for a third-party
  clip, on any film, until `ledger.py footage` records its kind, its licence and what it shows, and
  `tools/export.py` refuses a share pack while such a clip has no licence on record. A `--with-source` pack
  carries the ledger without that profile name or config path, also before the adopt. One record does not wait
  for the adopt: a footage record whose own `source.kind` says `third-party` (5.2.6 took any text for
  `ledger.py add --source`) is judged as third-party footage on every film. `footage vetted` fails for it until
  `ledger.py footage` has recorded its kind (`--third-party stock`, `press`, `public-domain` or
  `customer-supplied`), a licence with a name that is not UNKNOWN and that does not refuse commercial use, and
  the vetting: what the clip shows, what it stands for, the text that can be read in it and who checked it.
- **`--project` in `tools/export.py`, `tools/ledger.py` and `tools/timeline.py`.** A `--project` that is not a
  folder (a path that does not exist, or a file such as `film.json`) is refused with exit 2 before anything is
  read or written: `export.py: <path> is not a folder (--project DIR)`,
  `ledger.py <command>: <path> is not a folder (--project DIR)`,
  `timeline.py: <path> is not a folder (--project DIR)`. 5.2.6 looked for `film.json` in the folders above such
  a path, then above the working folder, then above the tool, so a mistyped path could end in another film, and
  `ledger.py` then wrote that film's ledger. A `--project` folder with no `film.json` in it or in the five
  folders above it is taken as given, where 5.2.6 took the film of the working folder or the film the tool lies
  in: `timeline.py` prints that folder's own `out/timeline.json` or stops with `missing out/timeline.json`,
  `ledger.py` keeps the ledger in that folder, and `export.py` looks for the film there. A folder inside the
  film, such as its `out/`, still stands for the film, and without `--project` the three tools find the film as
  before. Of the tools that are new in 5.3, `clean.py`, `cutdown.py`, `deliver.py`, `ingest.py`,
  `living_still.py`, `people_check.py`, `poster.py` and `release_check.py` refuse a `--project` that is not a
  folder the same way.
- **Review lock.** `tools/review_pack.py --lock` writes two more lines into `STORYBOARD.md`: the sha256 of the film
  and of the script.
- **ffmpeg.** `tools/doctor.py` asks for the filters `colorspace` and `setparams` as well; a full build of ffmpeg
  has both.
- **`tools/grade.py`.** A `.cube` table may have up to 65 points a side (a larger one, up to 129, is resampled),
  a table, a recipe and `grade_groups.json` may start with a byte-order mark, and a grade value that is not a
  number is refused.
- **Sample recording.** `make_sample_recording.py` draws another recording than the one the 5.2 sample was cut
  to: the notebook's parts and the answer card are laid out anew. A project scaffolded from the 5.2 sample keeps
  its `recording.mp4` and does not run the 5.3 generator, which would replace it while that project's
  `claims.json` and `shots.js` still point at the old figure and the old scroll stops.
- **Commands, agent and skill.** `commands/new-film.md` asks seven brief answers that have no default, runs the
  narration check and a read-aloud sign-off before any speech, adds the wording sheet, the release check and the
  delivery step, and ends with a list of what the agent refuses. `commands/new-demo.md` and
  `commands/new-broll.md` gain step 0 (the standing preferences) and put the read-aloud before any speech; the
  story-rebuild flow runs the narration check before it. `agents/demo-qa-reviewer.md` judges a film by the camera
  policy, the labels and the register it declares, never proposes a camera move on a locked film, takes a
  first-viewer pass, writes one-line notes with a priority, names three changes to make first and gives no
  score. `SKILL.md` has the flow in order with its commands near the top, a Work loop section, a v5.3 section
  with the gate rows, their profiles and what switches each on, and an index line for each of the 84 references.
  The "Lessons by step" table is no longer in `SKILL.md`; `python tools/lessons.py --md` prints it.

### Fixed

- **Delivery colour.** Every video encode goes through one policy (`tools/colour.py`): BT.709 matrix, primaries and
  transfer, limited range, 8-bit 4:2:0, tagged, with the encoder's thread count pinned at 4 (`FILM_ENCODE_THREADS`
  overrides). Through 5.2.6 a 1080p film carried the SD matrix tag with primaries and transfer untagged, so a
  player that assumes the HD matrix for an HD picture showed saturated interface colours wrong. This applies to
  every film built with the 5.3 scripts, also one with no new key: what Chrome draws is the same, how it is coded
  and tagged is not. The v1 and v2 flows follow the policy once `colour.py` sits beside their scripts, where the
  two scaffold commands now copy it. `RENDER_COLOUR=5.2.6` gives the old encoder arguments, for a byte comparison
  with an older render only. → `references/delivery-colour.md`
- **One re-render after the upgrade.** `build_film.py --skip-render` on a picture rendered before the policy stops
  with one line that says to render once more. Until then the three colour rows warn (`rendered before the v5.3
  colour policy - rebuild once`) and do not fail. Once a build has recorded the policy the rows fail on what they
  find: a wrong tag, a test chart that shifts through this machine's ffmpeg, a dead strip of pixels at the right or
  bottom edge. In a project that took the new `gates/` and not the new `tools/`, `tools/colour.py` is not beside
  `gates/` and nothing can be read: beside a film rendered before the policy the three rows pass with
  `warn: not judged - tools/colour.py is not beside gates/ (copy the tools folder of the plugin into the project)`,
  and with no film, or once a take records the policy, they fail with that reason. The previous render of an
  identity comparison is taken again once. → `references/identity-and-bump.md`
- **The credit on the last frame.** The credit picture could end before the film did, and the very last frame
  then came out without the credit line: at 30 frames a second this happened on 9 of 18 film lengths in a row.
  The credit picture now runs one second longer than the film, and the film still decides the length. The repair
  needs `colour.py` beside the scripts; a project scaffolded before 5.3 that has no copy is stamped with the
  5.2.6 arguments.
- **A project folder with square brackets in its name.** In a folder such as `acme [draft]` the full QA profile
  ran no plug-in gate and still printed ALL GATES PASS, and the leak gate left most of the footage unread. Both
  now list their files with the folder name escaped, so such a project runs its gates and its privacy check. Rows
  can fail there that never ran before. `tools/review_pack.py` and `tools/studio.py` list their files the same
  way. Not changed: a folder whose name holds `#` or `%` may still fail to open in the renderer, because a scene
  is opened by a `file://` address built from its path.
- **A comment that wraps over lines under `## Never on screen`.** `gates/leak_gate.py` read that section of the
  brief line by line, so a comment that closes on a later line than it opens put its own lines on the
  never-on-screen list. A comment that wraps is now taken out before the lines are read: it runs from its opener
  to the first closer after it, with no other opener between the two, and what stands before it and after it
  stay on their own lines. For a project made on 5.2.6 whose brief has such a comment, three things change:
  `leaks` no longer fails on words of the comment; a name written only inside the comment is no longer looked
  for, as a name inside a comment on one line never was; and a term followed on its line by the comment, or written
  after the comment on its last line, is looked for as the term alone, so a film that shows it fails where 5.2.6
  looked for the term with words of the comment attached and could miss it. A comment on one line, an opener that
  is never closed, a brief without the section, the deny file and `leak.deny_terms` are read as before. The row
  `name scan`, `tools/name_scrub.py`, `tools/mask_propose.py` and `tools/release_check.py` take the same list.
  → `references/privacy-leak-gate.md`
- **A share pack leaves the key log of the recording in the project.** `tools/export.py` never packs the events
  file of a recording session (`events*.jsonl`, `*.events.jsonl`) or its copy for the scene,
  `scenes/events_data.js`, and `DELIVERY.md` says when that copy was left out; through 5.2.6 a `--with-source`
  pack carried the copy, typed text included. Such a pack now carries `qa.json` without the hygiene patterns that
  match their own text, so a pattern that lists names no longer refuses the pack that carries it, as the
  scaffold's own `customer names (add yours)` pattern did; the project's `qa.json` is not rewritten. `broll/`,
  `vo/`, `.history/` and `out/seg_` on the never list now stand for everything below or so named (5.2.6 matched
  each only as written), so a film whose own output is named `out/seg_*.mp4` is left out of its pack.
  → `references/media-ledger-and-export.md`
- **`gates/look_gate.py` reads the `looks:` block as written.** A comment after `looks:` on its line no longer
  hides the block, and a colour that is not quoted in a line of the block (`ground: #0b1b22`) no longer cuts the
  line there; through 5.2.6 such a look fell back to its defaults. The design template of 5.2.6 carried such a
  comment, so a project copied from it now has its own block read where the defaults were used. A `#` after a
  blank that opens no colour, and any `#` after the closing brace of a look, still starts a comment.
  → `references/looks-per-shot-type.md`
- **`text budget` leaves an author's notes alone.** In a `.json` file that `qa.json` lists under `authored`, such
  as `scenes/captions.json`, a key that starts with an underscore (`"_doc"`) holds a note for the author, and the
  row no longer reads the key or its value as words on screen. Through 5.2.6 a note of more than nine words was
  listed as a long on-screen string, and a note of eight words or more that the narration also speaks word for
  word failed the row. The other four rows of `gates/text_gate.py` read the file as before.
- **`text layout` and `contrast`.** Through 5.2.6, when `tools/audit_text.js` stopped with exit code 1 before it
  had written its report (with no puppeteer to load, for example), the two rows were judged from the report an
  earlier run had left in `out/audit_text.json`, and could pass. The gate now removes that report before the
  tool starts, so both rows fail with `audit failed`.
- **A crashed canary probe is not a seam.** When the browser of a canary probe goes away, the canary runs the
  probe once more and says so. A probe that crashes twice stops the build with 'the determinism canary could not
  run: a probe crashed twice' and the words that no seam was found, where it used to say 'the determinism canary
  found a seam'. `gates/canary.py` then ends with exit code 3 (0 the paths agree, 1 a seam or a page error,
  2 usage). In QA the rows `determinism` and `seek parity` both fail with the canary's own line,
  `canary: a probe crashed twice: <error>`, and say that no seam was found.
  `python gates/canary.py --selftest --standin` runs the rows on a crashed probe with stand-in probes, without a
  browser.
- **Caption ink on the first build after a phase is added.** With `film.json` `captions.luma`, the build probes
  the caption lane again when a phase that draws burned-in captions has no entry in `out/caption_luma.json`, and
  names the phases. Before, such a phase was drawn in the default ink until the next QA run wrote its entry, so
  two builds of one film differed. A luma file with an entry for every such phase is left alone. A phase the
  probe cannot measure is noted in `out/caption_probe_<name>.json` and asked for again only when its captions
  move. A luma file that `film.json` keeps under another name is the author's own and is read as it is.
- **A narration run that stops half way.** Through 5.2.6 a run of `gen_vo_multivoice.py` that stopped part way
  left the takes, the track and the timing files of a scene as far as it had written them, with nothing on
  record, and the next build used them as they lay. The generator now replaces the files of a scene only when
  every take is whole and the track is mixed, and it lists the phases it is replacing under `"unfinished"` in
  `vo/<scene>_takes.json` until the clock and the scene timing are written. `build_film.py` stops with one
  `REFUSING` line while a record says so, and the next narration run finishes the scene (Takes and re-voicing,
  under Added, has the two commands). A project with no such record is built as before.
  → `references/takes-and-revoice.md`
- **`tools/timeline.py`** printed a traceback on a film whose `film.json` `"sfx"` is an object, which is every film
  scaffolded from the sample or a template. It lists the automatic stem now, and with no `bed_db` in `film.json`
  it shows the bed at -12 dB, the level the build mixes it at (it showed -9).
- **`tools/takes.py prune`** follows `tools/clean.py` when that tool is beside it: a take that `clean_keep.txt`
  names stays, and a take that goes is marked `removed` in `out/takes.jsonl` and logged in `out/clean_log.jsonl`.
  A project with a `clean_keep.txt` and no `tools/clean.py` is refused, and a tree with neither prunes as on
  5.2.6. → `references/takes-ledger.md`
- **Line chart.** On a film with a camera policy (`product_camera`), `CHART.line` paints nothing on its path
  before it draws; on 5.2.6 a line could show a dot at the end of its path there. While it draws, the line runs
  up to 3 px behind the 5.2.6 one. A film without the key draws the line as on 5.2.6.
- **`tools/grade.py lut --intensity`.** The lut3d fragment mixes the table in at the stated intensity; 5.2.6 mixed
  in the remainder, so 0.4 gave 60 percent of the table. It also quotes the table's path, so an absolute Windows
  path and an apostrophe work. B-roll only.
- **`gates/grade_gate.py`** no longer stops on a note or a nameless entry in `clips.json`.
- **`tools/captions_ass.py`** finds `captions.js` in a scaffolded project (`scenes/lib/`), so its timing and words
  inputs work there.
- **`scripts/shot.js`** starts Chrome with file access allowed and waits for a seek that returns a promise, so it
  can take a still of a scene that loads three.
- **Shader numeric domain.** `lib/title3d.js` and `lib/reel.js` keep `pow` and two divisions inside their numeric
  domain. No visible change is expected.
- **Selftest scratch folders.** The selftests of `skin_gate`, `annotate_gate`, `motion_diag`, `reveal_gate`,
  `sfx_gate`, `_receipts`, `audio_gate`, `audio/voice_presets.py`, `tools/brand_kit.py`, `tools/captions_srt.py`,
  `tools/cursor_track.py`, `tools/record_events.py` and `make_sample_recording.py` no longer leave a scratch
  folder in the temp folder after a clean run; all but the two audio ones keep it after a failed row and print
  where it is. `python tools/cutlist.py render` removes its work folder.
- **Notices.** `NOTICE.md` lists the routines that are ported from, or follow, another open-source project under
  the Apache License 2.0, and `LICENSES/Apache-2.0.txt` carries that licence; those routines have been in the
  plugin since version 4, and the four files that hold ported ones say so at the top. The library table is
  corrected: edge-tts is imported in the narration scripts' own process and declares LGPL-3.0, the optional OCI
  command line client has a row, the ffmpeg row names GPL-3 builds, and the credit stamp is no longer called
  mandatory. No behaviour changes.

### Defaults that differ for a new film

A film scaffolded from 5.3 starts with these; an older project gets none of them unless it adds the key.

- **Locked product camera.** `film.json` carries `"product_camera": "locked"`, and the sample and the four
  templates join product screens with cuts and dissolves: no zoom-through, no rack-focus seam, no pull-back.
- **The narration block.** `qa.json` carries `"narration": {"mode": "draft", "require_signoff": "warn"}`, so the
  four narration rows run and the generator refuses a script with a failing finding. A missing sign-off is a
  warning until the film sets `"require_signoff": "require"`. The example lines of the sample and the templates
  pass the check. The scaffold's `banned_phrases` list gains six entries (instantly, seamless, unlock the power,
  streamline your workflow, revolutionary, game-changing), which the narration check and the row
  `no over-claims` refuse.
- **Shot hygiene rows.** `edges clean`, `shot edges`, `luma steps` and `wordless hold` run, and with them
  `claim legible` and `name scan`, because the scaffold's `qa.json` carries their blocks. `qa.json` no longer sets
  `max_hold`: the limit is 5 s, and 6.5 s inside a product shot of a locked film. As on 5.2.6, text that is typed
  or streamed on a card changes too little to end a still stretch for `no long freeze`: such a card needs a change
  the row can see (a line, a panel or a marker arriving) at least every five seconds, or a shorter beat.
- **`voices even` on speech-only windows.** With `product_camera` or the `narration` block, both of which the
  scaffold carries, the 1.2 s spread of a phase is judged on the speech-only reading alone, limit 12 dB
  (`voice_spread_speech_db`).
- **Captions on product screens.** A caption burned into the picture lies on a blank part of a product screen or
  is left out for that phase (`"<phase>": "drop"` in `scenes/captions.json`), and a line that the screen itself
  spells out is not captioned as well. The sample's lane shows one line, `today`, the one line of the film that
  no screen spells out and that has blank ground under it. Three of the four templates burn in only lines spoken
  over a card that does not print them; the customer story burns in one line, over a blank band of a product
  screen. One line has to stay in the lane, because a film with no caption cue fails the row `captions`. A dropped
  phase is in no caption file the build writes. This command writes every line to files of another name, and
  `tools/captions_ass.py` takes the same flag:
  `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --vtt out/<film>.all.vtt --all`.
  The scaffold's `qa.json` lists the question that the sample's opening card types under `text.exempt`, so that
  `text budget` does not read it as a narration line printed twice; a film without such a string removes the
  block.
- **Labels asked in the brief.** The five label answers are written to `film.json` `labels` once the brief gives
  all five. None has a default; until then the scaffold holds the sample's own answers. While `rebuilt_interface`
  is false the words recreated, simulated and mock-up are refused in the narration, the captions and on screen.
- **Story keys.** `genre`, `register`, `max_length_s` and `destination` come from the brief, and `glossary.json`
  is copied into the project.
- **Draft file name.** `film.json` carries `"status": "draft"` and a `delivery` block, so the film builds to
  `out/<Title>_DRAFT_v<N>.mp4`. The sample, *The Monday question*, builds to `out/Acme_Monday_Film_DRAFT_v1.mp4`.
- **Skins.** The ten skins carry the sample's title and subtitle as their content defaults (*The Monday question*,
  *Asked where the data already is*), a skin made by `tools/brand_kit.py` starts with the same two, and the ten
  sheets under `skins/sheets/` are drawn again with the sample's words.
- **Examples of the two older flows.** The example narration and opener card of the v1 demo and the v2 story
  rebuild (`demo_config.example.py`, `vo_script.example.py`, `scenes/opener.example.html`) are rewritten in plain
  sentences; the example lines pass the narration check in all three registers. The title card and one stat label
  of `scenes/broll_opener.example.html` get plain words as well; its cue words are unchanged.

## 5.2.6 - Production rebuild reliability

- Preserve digital-silence loudness time slots with per-channel PCM verification; measurement failures still fail.
- Preserve the last muxed video frame and honor explicit credit omission in container comments as well as picture.
- Allow a validated mastering LRA target for short pilots, retaining the existing default and linear-master gate.
- Add shared rebuild guidance for dated real evidence, role-based voice/motivated sound, privacy review and retention.
- Regression tests cover silence, anti-phase audio, invalid PCM, band filtering, credit defaults and an actual FFmpeg mux.

## 5.2.5 - Kinetic story treatment

- Preserve custom OCI config paths in narration and allow an explicit local ASR model path for pinned/offline checks.

- Add a shared story-film recipe for customer and generic industry films using the existing renderer and motion libraries.
- Tie visual emphasis to narration, use one evidence ledger, and adapt duration, casting and motion to the brief.
- Distinguish calm and cinematic treatments; require a representative pilot and project render preflight.
- Keep recreated explanatory art separate from real product proof and honor the requested creator-credit setting.

## 5.2.4 - Flexible use-case briefs and energetic narration

- Support customer-specific and generic industry demos from structured or prose-only briefs, without mandatory branding.
- Specify warm, engaged narration, modest pacing and final-mix verification after any tempo change.
- Preserve Claude commands, Codex Markdown routing, shared rendering and existing timing/privacy gates.

## 5.2.3 - Verified narration and optional attribution

- Verify OCI Speech's audible output using transcription; retry garbled takes rather than trusting speech marks.
- Honor an explicit no-creator-credit brief while preserving source license notices.
- Synchronize voice handoffs, smooth camera guidance, and real-click evidence across both runtimes.

## 5.2.1 — Claude Code and Codex parity

- Added a Codex plugin manifest over the same `demo-video-builder` skill used by Claude Code.
- Made the existing command and QA-agent Markdown the shared runtime specifications, with explicit placeholder handling.
- Preserved Claude slash commands and isolated QA-agent behavior while adding Codex natural-language routing.
- Added a shared customer-proof-film treatment and deterministic localized ASS/SRT/VTT captions, including RTL font,
  provenance, timing, and review guidance.

## 5.2.0 — Showreel motion (`lib/reel.js`)

For pitch films and team reels: the grammar of a motion-design reel on the recreated layer, as nine pure functions
of the film clock (no GSAP, no randomness). → `references/showreel-motion.md`, `scripts/film/scenes_reel_demo.html`

- **`REEL.voxel` + `REEL.view` + `REEL.project`** — a flat grid seen as an iso field of cubes whose heights and colours
  the scene drives (fill, crest ripple, living wave); the camera intro-settles, sways, and un-tilts to top-down with
  heights → 0 at `flatAt`, landing every cell exactly on its flat DOM position for a seamless hand-off.
- **`REEL.stinger` + `REEL.coverAt`** — pixel-matrix cut: navy tiles close on a diagonal (mirrored on alternate cuts),
  the pattern morphs square → cross → triangle in accent + cream, fully covered at the cut; throws if the window
  exceeds 0.8 s.
- **`REEL.slam`** — two accent panels snap shut on the word and split open onto the title.
- **`REEL.streaks` / `REEL.rings`** — light-speed burst and staggered ripple rings out of a point, u 0 → 1.
- **`REEL.blob`** — glossy liquid core: smooth-union metaballs, orthographic raymarch, fresnel + two speculars, accent
  colour; balls in stage px so droplets launch from any element. Third sanctioned WebGL owner in `lint_scene.py`.
- **`REEL.marquee`, `REEL.smear`, `REEL.decode`, `REEL.hud`** — outline marquee rows, vertical motion trails for
  rising glyphs, decode-on labels, and a film HUD (corner brackets with per-corner alpha, chapter index, timecode).
- Proof: `node lib/reel.js --selftest` 13/13; `lint_scene.py` 0 errors on the demo + lib; two 2-worker renders of the
  14 s demo framemd5-identical (0 / 420). `/new-film` copies `reel.js` with the other libs.

## 5.1.0 — Frames first, then motion (Wave 1)
- Studio server guard: Host allow-list on every request, per-session token + Origin check on `/tap` and `/qa`, POST → 405 (same discipline as the review pack server); selftest cases added.

v5.1 adds the review discipline of a storyboard that is approved on stills before anything moves, a hold doctrine
by shot type, a whole-cut review whose notes become decisions, and the edit as a text cut list. Everything renders
and tests without a browser except the scene-side pair capture; every new tool and gate ships a Chrome-free
`--selftest` on synthetic frames.

- **Storyboard start / end frames.** `STORYBOARD.md` beats carry `start:` and `end:` — the first and the last frame
  in one sentence each. `end:` is mandatory on recreated beats (`check` warns; `check --build` fails without it): the
  end frame is the one the next cut lands on. `storyboard.py sheet` prints both under every cell; `sheet --mobile`
  lays the sheet out for a phone (one column under 480 px, larger type, a tap on a frame zooms it edge to edge — CSS
  focus, still no scripts). Templates (`STORYBOARD.example.md`, the three film templates) carry the lines.
  → `references/storyboard-start-end.md`
- **First/last frame pairs + approvals.** `gates/snapshot.py --pairs [film|scene]` captures `t0 + 0.1 s` and
  `t1 − 0.1 s` of every segment (title, each shot, close) into `out/pairs/<label>_{start,end}.jpg`, tiles them as
  START | END rows in `pairs.jpg`, lists them in `pairs.json` with `changed_pct` (a pair under 0.5 % is flagged
  `static`). From a rendered film the frames come straight out of ffmpeg. `tools/review_pack.py` shows the pair under
  the beat whose span holds the segment, with the `start:` / `end:` sentences and **Approve start / Approve end**;
  Save writes `out/review/approvals.json` (`POST /approvals` when served). `tools/storyboard.py check --build` refuses
  while any END frame is unapproved once that file exists (`--require-approvals [path]`, `--no-require-approvals`).
  → `references/frame-pairs-and-approvals.md`
- **Hold doctrine by shot type.** Footage match-cuts keep motion through the cut; recreated / explainer beats move
  first and then hold. `shots.js` shots take `hold: 0.6` (`holdBg` for the background allowance); `FILM.holds`
  declares the recreated segments; `export_timeline.js` writes `holds[]` and `shots[].hold` (and `play{}`) into
  `out/timeline.json`. New `gates/hold_gate.py` (in the `picture` profile): `hold declared` (0.3–0.95; required on
  every recreated storyboard beat unless the beat writes `hold: none (reason)`, which is printed as a WARN; forbidden
  on a footage shot whose end is a vector or match-cut seam row; gl rows allowed) and `hold still` (10 fps, 320x180:
  mean frame change per 0.1 s inside `[t0 + hold·(t1−t0), t1 − 0.15 s]` ≤ `bg`, default 1.0 %; WARN when nothing moved
  before the hold). `seam_gate` skips `seams move` for the row that ends a held segment (still validated, still
  flash-guarded). `storyboard.py check` reads `hold:` per beat (range, waiver reason, never on a footage match-cut).
  `motion-doctrine.md` Part 1 rule 4 rewritten by shot type. The sample declares `FILM.holds` for the close card and
  waives the hook and the title in the storyboard. → `references/hold-doctrine.md`
- **Whole-cut review + notes ledger.** `agents/demo-qa-reviewer.md` gains a whole-cut pass — rhythm, the transition
  type at every cut, grade continuity, loop closure — handed over as `<seconds> <note>` lines. New
  `tools/review_notes.py` (`add / import / decide / list / table / remap`) snaps every note to the nearest boundary of
  the edit in `out/timeline.json` (seam id > cut N > shot start/end > head/tail) with the distance moved, and keeps
  `out/review/review_notes.json` entries `{t, shot, note, kind, by, accepted, why}`; `list` exits 1 while a note is
  undecided. `export.py --preset share_pack` prints the accepted / rejected table into `DELIVERY.md` under *Reviewer
  notes — proposed, decided* and ships the JSON. → `references/whole-cut-review.md`
- **Cut list.** New `tools/cutlist.py`: one text row per footage shot (clip, length, start, speed, reverse) that
  round-trips with `shots.js play{}` through `scenes/cutlist_data.js` (`window.CUTLIST`) and back from
  `out/timeline.json` (`export`). `--auto-window` picks the `length·speed` window with the most frame-to-frame motion;
  `--fit` sets speed = available / required frames, capped at `--max-speed 1.6` (trimmed beyond, and the row says so),
  and holds a short clip's end state with cloned frames (`pad`) instead of shortening the slot; `--check-length` fails
  a list whose rows do not match their shots on the clock; `render` previews the list through ffmpeg (reverse,
  setpts, `tpad=stop_mode=clone`). `lib/footage.js` gains `play.to` and `play.reverse` and exposes the pure
  `FOOT.seqFrameIndex` (the end state is held past `to`; a reversed window holds its first frame).
  → `references/cut-list.md`
- **Reference study.** New `tools/ref_study.py`: `log` references as craft (shot length | camera | lighting | cut), `measure`
  a local mp4 (10 fps scene-cut detection above max(8, mean + 3σ), shot lengths, median, cuts per 10 s, length CV, per-shot
  luma and contrast, luma percentiles), `report` → `REFERENCES.md` with the derived bands this film is written against,
  `lint` = craft not content (logos, taglines, quoted copy, "recreate", "copy the" … refused at log time and by report).
  → `references/reference-study.md`
- **Looks per shot type.** `design.md looks:` (product / recreated / title / people: `forbid` effects + `selectors`; defaults
  when absent), `look:` per storyboard beat (inferred from `real:`/phase otherwise). New `gates/look_gate.py` (`picture`
  profile): `look types`, `look effects` — authored CSS (`filter`, `backdrop-filter`, `mix-blend-mode`) and `VFX.*` /
  `GL.pass|chain` calls on a look's selectors (or `data-look` elements), and a beat's `motion:`/`screen:` naming a
  forbidden effect without a negation. `templates/design.example.md` carries a `looks:` block. → `references/looks-per-shot-type.md`
- **Pair gate.** New `gates/pair_gate.py` on `out/pairs/pairs.json` for recreated beats: `pair anchors` (top-band ink
  boxes relocated by normalised cross-correlation, ≤ 2 px at 1080p; a vanished anchor warns unless `end:` says it leaves),
  `pair words` (end-frame OCR words ⊆ `end:` ∪ quotes ∪ screen/motion/caption ∪ claims), `pair roster` (Title-case
  newcomers must be named in `end:`). OCR through the leak gate's backends; without an engine the two OCR gates pass with
  a WARN. → `references/pair-gate.md`
- **Bump + identity.** `tools/cutlist.py bump v3 v4 --replace 'old=new' [--previous-film]` writes version N+1 by text
  replacement and `out/cutlist_bump.json` (changed clips). New `gates/identity_gate.py`: `identity frames` (same frame
  count per untouched shot and per file) and `identity colour` (mean colour per sampled frame ≤ 0.5 ΔE76 vs the previous
  render); changed shots reported, not judged. → `references/identity-and-bump.md`
- **Hard-cut loop closure.** `export.py --preset booth_loop --closure hardcut [--closure-min 0.6]`: Sobel column profiles
  of the final and opening second correlated pairwise; the best (last, first) pair ≥ 1 s apart cuts the loop with no pad
  and no dip when its score clears the floor, else the dip is kept and the record says why (`closure`, `closure_score`,
  `cut_at`). → `references/loop-closure.md`
- **Motion scans.** `gates/motion_diag.py --spikes` (a frame that differs from both neighbours while they match each other,
  plus the plain isolated outlier; also a WARN inside `motion traced`), `--pan-halves film t0 t1` (camera recovered on the
  left and right halves separately; disagreement = partial pan), `--roster start.jpg end.jpg` (named entities via OCR).
  → `references/motion-scans.md`
- **Takes.** `build_film.py` records every build in `out/takes.jsonl` (take, when, scene md5, wall s, frames, workers, gl,
  gl_renderer from the render receipt, film, gates) and retains scene + shots + timeline + QA report + film under
  `.history/takes/<n>/`. New `tools/takes.py list / time / annotate / keep / prune --after-lock` (refuses before the
  storyboard carries `signed off by`). → `references/takes-ledger.md`
- **Review server hardening.** `review_pack.py --serve` refuses cross-origin writes: Host must be `127.0.0.1:<port>` /
  `localhost:<port>` (GET and POST), a POST must be `application/json` from an Origin of `http://127.0.0.1:<port>` /
  `http://localhost:<port>` and carry the per-session token the served page embeds (`X-Review-Token`); anything else
  is 403 (body drained first). Selftest covers the good request and five refusals.
- **Storyboard ↔ scene holds.** `storyboard.py check` reads `out/timeline.json` holds and fails a beat whose `hold:` differs
  from the scene's declared row by more than 0.05 (warns on a plan hold with no row, and on a waived beat with a row).
- **Text fits, strokes finish, captions own their shape.** New `gates/overflow_gate.py` (`text overflow`, `full` profile):
  the scene seeked every second in headless Chrome, every visible text box whose scrollWidth / scrollHeight exceeds its
  client box by > 3 px fails with (t, id, text, box) — icon-node labels, line-height rounding (vertical excess under
  half the font size, no horizontal excess) and full-stage containers excluded; `out/qa/overflow.json`. `lint_scene` rule
  `dash_nonscaling_stroke`: a `stroke-dashoffset` draw-on in the same authored file as `vector-effect: non-scaling-stroke`
  is an error (the dash is in user units; the stroke stops part-way on a scaled path). `overlay_gate` `caption shape`
  honours explicit `qa.json` limits when both `caption_max_words` and `caption_max_chars_per_line` are set (a lane
  regrouped into whole clauses owns its shape; the 92 % pixel width stays the hard limit). → `references/text-fit-and-draw-on.md`
- **Cue sync.** New `audio/cues_check.py`: every placed SFX is located in the finished audio by high-passed cross-correlation
  inside ±50 ms of its planned start (sub-sample peak); over 1 ms fails, no prominence = not found, a riser is measured on
  its landing. `sfx_gate` gains `cue sync` (`qa.json cue_tol_ms`). `sfx_place.py` snaps UNANCHORED sync points (flash,
  impact, chapter, climax, reveal with no `snap` key) to the nearest beat within half a period on a rhythmic grid;
  `snap: false` opts out; block landings and seams never move; the word guard still runs after. → `references/cue-sync.md`
- **Limiter latency fixed.** The first thing `cue sync` found on the finished sample: every SFX read +4.98 ms late (peak 0.96) —
  the mastering limiter's 5 ms attack is a look-ahead buffer that delayed the whole mix by 239 samples, voice included.
  `build_film.py` now trims that latency off the front of the mix (`LIMITER_LATENCY_S`), so the narration clock and the picture
  agree to the sample.
- **Motion blur by accumulation.** `render_frames.js --shutter <deg>` (or `RENDER_SHUTTER`; default off): inside windows where
  `out/qa/camera_measured.json` (or `RENDER_SHUTTER_WINDOWS`) shows the picture moving > 3 stage px per frame, k = min(48,
  2·⌈flow/3⌉) real sub-frame seeks spread over the shutter angle are averaged by ffmpeg `tmix` (integer, deterministic);
  receipt `shutter: {deg, windows, frames_accumulated}`. Measured: a 1 s pass with one 0.3 s window accumulated 10 frames
  at k = 8. → `references/motion-blur-shutter.md`
- **Four tones + speed contrast.** `design.md tones: {black, mid, live, warm}` and `skin_gate` `palette tones` (roles present,
  luma order black < mid < live/warm, two saturated accents ≥ 30° apart); `motion-doctrine.md` Part 4 gains the speed-contrast
  rule (product 1.3–1.5×, people ~0.8×, slowest ≈ 3× the fastest) and `motion_diag` `seq quantized` prints every real-motion
  shot's playback rate (WARN outside 0.5–2.0× or all equal). → `references/palette-tones-and-speed-contrast.md`
- **Shot spec.** `shots.js` per-shot `spec: {forbidden, claims, references}` rides into `out/timeline.json`; new
  `gates/spec_gate.py`: `spec forbidden` (three frames per shot OCR'd, confusion-tolerant whole-word match), `spec claims`
  (figure id / claim id / verbatim phrase in claims.json), `spec references` (WARN: unlogged in refs.json). The sample's
  answer shot carries one. → `references/shot-spec.md`
- **Pilot.** New `tools/pilot.py A B --shots 3-6 | --windows | --from-renders`: the same shots from two scene variants (or
  `?skin=` variants) rendered, cut as sequences with the film clock burned in, stacked A over B at 960×1080 → `out/pilot.mp4`
  + `pilot_sheet.jpg` + `pilot.json`; drawtext uses an explicit font file (Windows ffmpeg has no fontconfig). → `references/pilot.md`
- **Lessons and decisions.** New `tools/lessons.py` (17 steps: cause, rule, kept manual; `--md` writes the SKILL.md table);
  `build_film.py` prints a stage's lesson under its header; `export.py share_pack` adds *Decisions kept manual* to
  `DELIVERY.md` (final length, cut points, speeds, holds, take, reviewer notes, frame approvals, sign-off — read from the
  project files). → `references/lessons-and-decisions.md`
- **Probe fallback everywhere.** `gates/canary.py` and `gates/_receipts.py` (and so `snapshot.py`) carry the same capture
  probe as the renderer: a 30 s race on a plain page, then a relaunch without the compositor-sync flags when it hangs;
  `RENDER_COMPOSITOR_SYNC=0` is no longer needed by hand. Receipts record `compositor_sync`.
- **Render hardening.** `render_frames.js` launches Chrome with `protocolTimeout: 900000` and probes one capture on a plain
  page before the render: on Chrome 154 the compositor-sync flags (`--run-all-compositor-stages-before-draw` …) make
  `Page.captureScreenshot` wait forever (measured: a one-frame probe hung past 150 s with the flags, 2.3 s without, same
  scene, same machine), so a probe that hangs 30 s kills that Chrome and relaunches without the flags — the receipt carries
  `compositor_sync: on | off (fallback …)` and the console says so. The first-frame settle loop waits two animation frames
  before each capture like the per-frame path. `gates/canary.py`, `snapshot.py` and `_receipts.py` still take the flags from
  `RENDER_COMPOSITOR_SYNC` as the default and fall back the same way (see *Probe fallback everywhere*).
- **Docs and flow.** SKILL.md gains the v5.1 table and the extended flow; `/new-film` walks start/end/hold lines, the
  cut list, the pairs, the approvals and the whole-cut notes; `qa-gates.md`, `brief-storyboard-review.md`,
  `review-pack-and-studio.md` updated. Selftests: `storyboard.py`, `snapshot.py --selftest --pairs`, `review_pack.py`,
  `hold_gate.py`, `seam_gate.py`, `review_notes.py`, `cutlist.py`, `export.py` — all synthetic, none launch a browser.
- **Credit.** Unchanged and mandatory: "Crafted with FDE Demo Builder · by Ahmed Awan" on every output and every export.

## 5.0.0 — The picture layer

v5 keeps everything v3 and v4 do and adds the layer the viewer actually sees: GSAP
timelines on the narration clock, kinetic type, WebGL transitions in declared windows, 3D titles, story blocks,
light / depth / annotation / glass, reveals, a redrawn cursor and camera from telemetry, idle detection, an OCR
leak gate, karaoke captions, staging and reflow, brand kits and ten skins, a live studio, a review pack, and
synthesized sound. Nothing needs an account or a cloud; libraries come from npm and pip under their own
licences (NOTICE.md). Product pixels are never recoloured; effects cross footage only inside a seam window
≤ 0.5 s. Read `references/picture-doctrine.md` first.

- **Render.** `render_frames.js` defaults to Chrome's software GL path (`--use-gl=angle --use-angle=swiftshader
  --enable-unsafe-swiftshader --disable-gpu`): WebGL2 present, a DOM shot in **80 ms vs 157 ms** on the laptop GPU
  path, **120/120 frames identical** across two three-worker renders, hardware and software frames differ on every
  frame so they are never mixed; `RENDER_GL=hardware` for previews. Compositor-sync flags on by default
  (`RENDER_COMPOSITOR_SYNC=0` opts out). The first frame is captured until two captures agree (local fonts paint up
  to ~1 s late). After every step the renderer waits two animation frames before the capture (the compositor must
  commit and activate the step's writes — without it two 3-worker renders of the finished sample differed on
  98/1099 frames under load; with it 0/1099, two renders running concurrently). The multi-worker join states each
  part's `duration`, so the master is exactly CFR (`avg_frame_rate 30/1`; before, every chunk boundary slid
  0.33 ms early). The receipt carries `gl` and `gl_renderer`; `canary.py` and `doctor.py` use the same path.
- **Motion and type.** `lib/motion.js` (`MOTION.block / seek / onSeek / set / rng / arrive / leave / cascade`): paused
  GSAP timelines set per frame; one ease table shared through `grammar.js`. `lib/typo.js`: centerBuild (run / slot),
  match-cut swap, stagger 0.06 s × 0.84ⁱ ≤ 0.5 s, scramble (0.6–1.0 s, 15 glyph changes/s, seeded), slam 1.12 → 1 in
  0.165 s, shimmer, heroWord, fit, lockup (rule draws 0.5 s); size tokens 64 / 44 / 32 / 22 at 720p with the label
  token at 16 (16–18) — one legibility floor across the plugin: labels 16 stage px (24 px at 1080p), body 18,
  headline 40, in `design.md → scale`, `typo.js`, `text_gate` and every reference.
- **GL transitions.** `lib/shaders.js`: chromaSplit 0.35 s, warpDissolve 0.5, lightLeak 0.7 between cards (0.5 s,
  `split 0.15`, intensity 0.6 when a side is footage — ≤ 2 frames of visible tint on product pixels), flashWhite
  0.28, iris 0.6 between cards (0.5 s next to footage), slitScan 0.45, crossWarp 0.5; passes vignette, grain (seeded
  by frame index), bloom, chromatic aberration; `GL.pass` refuses footage textures and `GL.cutTransition` refuses a
  window > 0.5 s with footage on either side; the texture cache is keyed per picture (`currentSrc`), not per
  element. `seams.json` gains `type: gl` rows (dur 0.1–0.5 s, `split`), `SEAM.glSeams()`,
  `out/timeline.json → glSeams`; `seam_gate.py` measures them (brightening kinds exempt from the flash check).
  Mixing in encoded space: u = 0 / 1 byte-exact; the 120-frame GL mini scene renders byte-identical.
- **3D titles.** `lib/title3d.js` on three (ESM, imported from `node_modules`) + d3-delaunay: shardTitle (Voronoi
  glass panes, fly-in 2.3 s / hold / fly-out 2.4 s), portalTitle, depthStack (footage cards billboarded, never
  tinted). Measured on software GL at 1080p, ms/frame above the DOM baseline: shard 4× MSAA **105** (default),
  no AA 70, post AA 121, 2× SSAA 257, physical transmission 1390 (hardware only); portal 82; stack 135.
- **Story blocks, charts, comparisons.** `lib/blocks2.js`: countUp (1.72 s, pulse 1.07 / 0.165 s), decisionCard (types
  in 0.9 s, seal from 1.35), receipt (2 % snap), twoLayers, sceneCards (period 3 s, `cutAt` 0.33 s hook), chatReveal,
  approvalCard, flash — every block `land()`s on a word and publishes `sync()`. `lib/charts.js`: bars / line / kpiTiles /
  race / donut take `claim:` ids only, grow from the baseline 0.6 s / 0.06 s stagger, sit on a plate; `--check` fails
  an untraceable id. `lib/compare.js`: split, wipe (0.9 s), PiP at 28 % — both halves pixel-exact. `lib/blocks.js`
  lockup / kpi / flash delegate to the new libs.
- **Light, depth, annotation, glass.** `lib/light.js` bloom (peak .30, ceiling .45, blur 28 fixed), leak (≤ 0.5 s, seam
  window required), sweep 105° / 0.9 s, rim; `lib/depth.js` planes (rates .2 / 1 / 6, one occluder crossing) and dolly
  (perspective 1200, near 1.175×, far 0.909 → 0.975); `lib/annotate.js` circle / arrow / box / underline / strike with
  a 3-frame boil, spotlight glide 0.8 s, label — projected through the camera pose; `lib/glass.js` panels (blur 26 px
  fixed, ≤ 2, never on the caption lane). Measured: one panel + bloom + spotlight + leak ≈ 1.2 s/frame at DPR 1.5.
- **Reveals.** `lib/reveals.js`: heroDive (.62 → 1, 0.9 s), pullBack, assemble (6000 → 103x58 cells, landed by 90 %),
  irisFrom, lightWipe, matchCutHandover — each ending on the exact frame the footage lane takes over.
- **Recording-native.** `tools/record_events.py` (60 Hz pointer + keys, F8 clap flash, align within one video frame),
  `tools/cursor_track.py` (signed-gradient templates + background model; **96.7 % within 6 px** on the synthetic tape,
  ~50 % on a fast real one → proposal grade, sheet mandatory), `tools/camera_from_events.py` (islands ≤ 1.2 s / 220 px,
  ladder 1.0 / 1.35 / 1.6 / 2.0 under the upsample budget, pushes snap to word onsets ±0.4 s), `lib/cursor.js`
  (12x19 arrow at 1.75×, ring 28 → 64 px / 0.32 s), `lib/hud.js` (keycap pill at bottom 170). `tools/idle_detect.py`:
  change energy measured on 409 s of real recordings (static 0.00–0.11, scroll 0.25–3.2, action 0.6–12, page change
  36–158); idle / spinner / typing / scroll / page → cuts, ramps (6× / 4× / 1.6× / 2×), caret follow, `working` hook;
  `--exit-zero` for scaffold use.
- **Privacy.** `gates/leak_gate.py` (gates `leaks`, `leak ocr`): OCR (winocr **0.3–0.5 s/frame** on Windows vs 25–40 s
  for the bundled model → winocr preferred on win32), identifier patterns tolerant of OCR confusions, fuzzy
  denylist from `BRIEF.md → ## Never on screen` (1 edit per 8 chars), account-badge detector (16–72 px, top 20 %,
  right 30 %, contrast ≥ 24, inside-corner test); results cached and byte-identical. `tools/mask_propose.py`:
  radius `max(6, ceil(0.45 × text height))` (< 1 % gradient energy left; neither engine reads it), `--verify`, `--apply`.
- **Captions and chapters.** `karaoke` (attack 0.12 s, pulse 1.06, rest 0.82 / future 0.55, bold cross-fade without
  reflow) and `kinetic` (waterfall ≤ 0.3 s, lead 0.3 s) styles; `tools/captions_ass.py` writes .ass (`\k` per word,
  PlayRes 1920x1080) + .srt + .vtt from one groups file, per-word overrides (`phase:i`), `--burn`;
  `tools/chapters.py` (starts snap to cuts within 0.75 s, ≥ 10 s, ≤ 40 chars, `--merge` under 60 s).
- **Staging and reflow.** `lib/stage.js`: wallpaper + frame (k = 0.775 at padding 64 with a window bezel),
  `stage.pose()`, `stage.full()`; `--reflow 9:16 | 1:1 | 4:5` (τ 0.6 s, 18 % dead zone, ≤ ~53 px/frame) with per-format
  safe zones; `export.py --reflow` and a `portrait_4x5` preset.
- **Look and review.** `tools/brand_kit.py` (Lab k-means k = 6, WCAG floors ink 7:1 / 4.5 / 3, type by mood, motion
  profiles calm / medium / high, 2000x912 sheet, `check`), ten skins in `skins/` with sheets, `tools/skin_apply.py` +
  `?skin=`; `tools/review_pack.py` (one offline HTML ≈ 52 KB + 25 KB/frame, honesty flags, comments, `--serve`,
  `--lock` writes the sign-off into `## Locked`); `tools/studio.py` (any frame < 1 s, hot reload 0.03–0.4 s after a
  write, **T** = a 1920x1080 tap through the real renderer ≈ 4 s, **Q** = quick lint, `--manifest`, `--selftest`).
- **Audio.** `audio/carve_bed.py` rewritten: fifteen third-octave bands 200–5000 Hz, speaking-frames spectrum,
  benefit = audibility(snr + cut) − audibility(snr) weighted by speech presence, ranked against the real bed at its
  mix gain (pink reference without one). **Profile numbers changed:** strength 0.5 = 9 dB in 4 bands, Q 2.0, duck 10,
  headroom 12 (was 10 dB / 4 / Q 1.7 / duck 12); 0.25 = 6 dB / 2 bands; 0.8 = 12.6 dB / 5 bands (was 14.8 / 6); 1.0 = 15 dB
  / 6 bands / Q 3 — hand-tuned films carve slightly shallower. `audio/beat_grid.py` rewritten: log-compressed
  half-wave spectral flux, interval histogram folded over subdivisions + autocorrelation octave, weighted
  least-squares grid (downbeat error 7 ms, residual 19 ms on synthetic drums), −45 dBFS silence gate. New:
  `audio/sfx_synth.py` (13 sounds at −6 dBFS, md5 manifest), `audio/sfx_place.py` (seams → whoosh, one impact per act,
  word guard 0.15 s, bus −14 dB → cue peaks −20 dBFS), `audio/fx_chain.py` (voice-booth with a built de-esser: 5–8 kHz
  −2.5 dB for −0.2 LU; bed-under-voice; sfx-tight), `audio/envelope.py` (breathe −3 dB at seams, swell under the riser,
  ≤ 6 dB/s, gain WAV).
- **Gates and lint.** `qa_film.py --profile picture | full`, `out/qa_report.json`. New gate modules: `leak_gate`
  (leaks, leak ocr), `sfx_gate` (word-safe, one impact, level), `reveal_gate` (handover, join, sampled), `chart_gate`
  (claims, figures), `annotate_gate` (annot evidence, annot ink, glass budget, light leak), `skin_gate` (skin check,
  skin tokens, review lock); `seam_gate` gl rows;
  `canary` seek parity hashes PNGs inside one page (framemd5 of separately encoded chunks differs by codec noise).
  `lint_scene.py`: node_modules libraries are known and unlinted, `timeline_autoplay` (GSAP on the global clock,
  `gsap.ticker`, `.play()/.resume()`, `repeat: -1`), relative `import()` of three allowed, remote refs still errors,
  finishing never on the footage lane, one GL owner per scene.
- **Consolidation.** One ease table (`grammar.js`), one seam registry (`seams.js`: transform | css | gl backends),
  `vfx.js` keeps grain / vignette / bloom / haze / matte / ramp and hands transitions to `GL`; idle rules scoped to
  `#clipWrap` (footage never wobbles; recreated layers never freeze); `footage.js` `imageFor / preload / srcFor`.
- **Scaffold and docs.** `/new-film`: BRIEF → look pass → STORYBOARD → sketch → lock → build → QA → studio taps →
  review pack → export; `npm i puppeteer gsap three d3-delaunay`; optional OCR extras in `requirements.txt`.
  New references: picture-doctrine (entry point), motion-and-typography, gl-transitions, titles-3d, story-blocks,
  light-depth-annotation, reveals, recording-native, privacy-leak-gate, captions-karaoke-chapters,
  staging-and-reflow, brand-kits-and-skins, review-pack-and-studio, audio-fx-and-sfx, qa-gates. SKILL.md rewritten
  as viewer-visible devices with gates as footnotes. NOTICE.md lists third-party libraries only. `requirements.txt`
  lists scipy as a hard dependency (sfx_synth, fx_chain, cursor_track, idle_detect, the leak gate's avatar detector)
  and `doctor.py` checks it; `winocr` is the preferred OCR engine on Windows (60–100× faster than the bundled model
  at equal recall), rapidocr elsewhere. `/new-film --template booth-trailer | customer-story | feature-walkthrough`
  copies a film template over the defaults.
- **Verified fixes (three adversarial reviews of the finished build).** Determinism: the two-animation-frame capture
  settle and the exact-CFR concat list above; `canary.py` snaps every time to the exact frame (`round(t·fps)/fps`,
  six decimals — a 3-decimal snap reported a phantom 43 dB seek-parity failure on a gliding title) and mirrors
  the renderer (explicit FontFace loads, first-frame settle, two-rAF wait); `will-change` removed from
  `glass.js`, `depth.js`, `light.js` and `annotate.js` (a settling glass panel differed on 46/76 frames run to run
  with the hint, 0/76 without) and refused by the new lint rule `will_change_layer` in scenes and libs;
  `typo.js` slam / heroWord pivots written through `MOTION.set` (a bare `gsap.set` never renders under the paused
  clock); the typewriter caret's border reset on every caption rebuild; `GL.texture` cached per picture. Hygiene:
  scipy in `requirements.txt`; `carve_bed.py` runs ffmpeg through a bounded wait with a retry (ffmpeg 8.1 spun
  forever on the asplit → sidechaincompress + acrossover + amix graph in 3 of 15 launches; the hung child is killed);
  `tools/storyboard.py --selftest` fixture realigned to the template's 32.3 s beats; lint allows exactly gsap /
  three / d3-delaunay from `node_modules`. Craft, on the sample: the ask beat stays unstaged with a shallower push
  (×1.25) and a tight spotlight (dim .22, clear 0.8, opaque 0.98) and its typed question is no longer captioned
  twice; the light leak into the close is tamed (`dur 0.4–0.5, split 0.15`, intensity 0.45, accent + ground
  colours, never gold over the answer still); `countUp` lands directly on its spoken number instead of counting
  0 → 1 → 2 → 3; glass panels get a `page` fill for white product pages (`rgba(5,22,28,.34)`); lower thirds lose
  the accent stripe, the 14 px radius and the drop shadow (design tokens: radius ≤ 4, no shadow); every label,
  kicker and chat line sits at or above the 16 px floor; the title card keeps one hue (no gold halo over a coral
  plane); the close card holds while the credit lands — `build_film.py` renders END + 3.6 s (`TAIL`, was 1.2).
- **Final-check fixes (fourth review).** Run-to-run determinism: the glass `page` panel no longer carries a backdrop blur (a backdrop root re-rasters the footage beneath it history-dependently — 62/1171 frames differed between two concurrent 3-worker renders, 0 without; `dark`/`light` keep the frost via `.frost`, for recreated cards only). `build_film.py` runs `captions.js` before the luma probe and again with `--luma`, so bright product pages get dark-ink captions and charcoal lower thirds (the probe used to run before any caption group existed). `qa_film.py` duration tolerance follows `TAIL` (3.6 s closing hold). The Send click's cursor ring + spotlight release are declared in `qa.example.json motion.allow`; the opener reveal registers a ledger row so `reveal_gate` measures it instead of passing on an empty list. Self-test fixtures repaired: `snapshot.py` (6-decimal probe keys), `storyboard.py` (35.4 s template clock), `review_pack.py` (tap by time). Sample craft (round 2): ask beat full screen then ×1.15 with a tight spotlight and no duplicated caption; page call-out rgba(5,22,28,.86) beside the boxed row; `countUp mode: 'land'`; title inked on the cut frame; lockup kicker; lower thirds without stripe/radius/shadow; label floor 16 px everywhere; receipt pill under the answer card; chat card grows from the composer; `ink` caption pill .92.
- **Credit.** Unchanged and mandatory: "Crafted with FDE Demo Builder · by Ahmed Awan" on every output and every export.

## 4.0.0 — Production craft

v4 keeps everything v3 does and adds the craft that turns a clean demo into a film people remember, built for our
real-pixel, narration-is-the-clock pipeline. Everything still renders on your laptop; nothing needs an account or a cloud. The fictional "Acme Console"
sample passes all 51 gates end to end (`make_sample_recording.py` → `build_film.py` → `qa_film.py`).

- **Motion and seams.** `lib/seams.js`: velocity-matched seams (cut-the-curve, zoom-through and its inverse, waterfall,
  nudge/whip, rack-focus), waterfall entries, carriers. A `seams.json` ledger declares each cut; `gates/seam_gate.py`
  measures the rendered frames and fails any cut that stops early, mirrors direction, dissolves, or flashes white.
- **Camera.** `lib/camera.js`: punch-in/out, zoom-out reveal, focus pull, caret-follow, dolly zoom, pose ladder, drift-to-
  zero. `gates/motion_diag.py`: per-shot camera curves, zoom budget (≤ 88 % of frame, ≤ 2× source pixels), onion-skin sheet.
- **Captions and overlays.** `lib/captions.js`: a burned-in caption lane on the narration's own word times (drop / rail /
  embed, eight corporate presets, fit-text) that matches the SRT. `lib/overlays.js`: lower-thirds, stat cards, hero word,
  pull-quote, PiP frame, lockup, CTA close. `gates/overlay_gate.py`: safe zones, clipping, collisions, caption shape.
- **Audio.** `audio/carve_bed.py`: the bed ducks only in the bands the narration occupies; mono→stereo pan fix (+3 dB that
  `aformat` silently lost). `audio/voice_presets.py`: clean / broadcast / warm / telephone / PA chains and per-phase level
  match. `audio/beat_grid.py`: beats.json from a bed so cuts land on bars. `gates/audio_gate.py`: voice-over-bed ≥ 12 LU,
  duck depth, even voices, true peak.
- **QA and determinism.** `gates/lint_scene.py` (wall-clock code, CSS transitions, unseeded random, remote refs, fonts),
  `gates/canary.py` (render twice, compare hashes), `gates/snapshot.py` (golden frames + diff contact sheet),
  `tools/doctor.py` (ffmpeg / Node / Chrome / edge-tts / fonts / RAM / disk preflight, `--json`), `tools/fonts_localize.py`,
  `tools/audit_text.js` (overflow + WCAG contrast). Gates are plug-ins (`gates/*.py`, `GATE_NAMES` + `run(ctx)`);
  CREDIT always runs last and cannot be disabled.
- **Planning and review.** `templates/BRIEF.example.md` + `tools/brief.py` (message, audience, destination, what is real,
  stated-vs-inferred), `templates/STORYBOARD.example.md` + `tools/storyboard.py` (beat arithmetic against the narration,
  truthfulness tag per beat, storyboard.html sketch sheet), `templates/design.example.md`, `gates/text_gate.py` (words per
  second and per beat, on-screen text budget, hooks that open with table names).
- **Blocks.** `lib/blocks.js`: chat reveal with human typing rhythm, count-up that lands on the spoken number, state rail /
  HUD / agent tag, flash cut and freeze dressing, title lockup and dead-still close, focus zoom + click ring, the shared
  elastic envelope.
- **Media and export.** `tools/ledger.py` + `gates/ledger_gate.py`: every asset's source and licence in `media.jsonl`;
  the render refuses remote URLs. `tools/export.py`: booth loop, LinkedIn, YouTube, vertical, square, GIF teaser and a
  share pack from one master, each re-checked for the credit. `tools/timeline.py`: human-readable timeline.
  `templates/skin_tokens.example.json`: brand tokens for re-skins.
- **Finishing.** `lib/vfx.js`: vignette, seeded grain, bloom, matte reveal, haze — recreated scenes only. `tools/grade.py` +
  `gates/grade_gate.py`: levels/cast normalisation that proves product pixels were never recoloured.
- **Extractor.** Per-clip `"file"` (films that cut between recordings), `"fps"`, `"width"`, `--out`; `play.map` speed ramps
  in the footage lane.
- **Credit.** Unchanged and mandatory: "Crafted with FDE Demo Builder · by Ahmed Awan" on every output and every export.

## 3.0.0 — Production films

**New: v3 film workflow** (`/fde-demo-builder:new-film`, `scripts/film/`)
- **Real-pixel footage engine** (`extract_clips.py` + `lib/footage.js`):
  - Per-pixel median stills remove the pointer.
  - Tall pages are stitched from parked scroll positions, drawn inside the app's own full-screen chrome, with one chrome frame per position.
  - Real 30 fps motion clips.
  - Baked-in recording zooms can be inverted.
  - Demo-authored words can be repainted (auto cap height, ink and background).
  - `--word-ends` measures typed lines.
- **Original screen first, then the zoom**: each shot can open on the full screen with `establish` and push into your framing. `FOOT.fullscreen()` maps edits written in cropped views, and `abs` moves pull back to the whole screen.
- **Real typing and streaming**:
  - Typed glyphs are uncovered word by word on the narration clock, handing off seamlessly to the real send frames.
  - A curtain effect streams answers in.
- **Narration as the clock**: `lib/timeline.js` provides `wt(phase, word)`, and `check_cues.js` fails on any cue that doesn't resolve.
  - `gen_vo_multivoice.py` now emits a node timing twin.
  - It also supports `pad` (lead-in before a phase) and `pause` (silence after one).
- **Deterministic renderer** (`render_frames.js`): frame by frame, multi-worker, decode-aware `__seek`/`__step`, CFR, and frame 0 equals clock 0.
- **Build** (`build_film.py`):
  - Music bed sidechain-ducked under the voices, plus optional SFX.
  - Two-pass *linear* loudnorm to −16 LUFS / TP −1.5; the build refuses to ship if loudnorm falls back to dynamic.
  - Captions.
  - Mandatory credit.
- **14 QA gates** (`qa_film.py` + `qa.json`):
  - Relative cut detection, blank-after-cut, and freeze over 5 s measured at 640×360.
  - Loudness.
  - Required lines, over-claims (rendered text only), identifier hygiene.
  - Claims traced to the screen (`claims.json`).
  - Captions and CREDIT.
- **Runnable out of the box**: `make_sample_recording.py` generates a fictional "Acme Console" capture. The example film passes all 14 gates.
- **New references**: `real-pixel-footage`, `deterministic-render`, `cinematic-grammar`, `honesty-audit`, `audio-mix`, `credit-footer`.

**New: mandatory end-screen credit** (all workflows)
- `credit.py` stamps **"Crafted with FDE Demo Builder · by Ahmed Awan"**:
  - Small and centred in the footer.
  - Shown over the last 4 s, with a fade-in.
  - Automatically light or dark to suit the end screen.
- It also verifies the stamp by correlating the end frame against the credit's glyphs.
- The stamp and check are wired into v1 `build.py`, v2 `assemble.example.sh` and v3 `build_film.py`. The `CREDIT` QA gate and the `demo-qa-reviewer` agent treat a missing credit as a BLOCKER.

**Changed**
- Privacy guidance: mask private data, not the product. Ask before masking code.
- `requirements.txt` adds `pillow` and `numpy`.

## 2.0.0 — Story rebuilds
B-roll story scenes and multi-voice narration (`gen_vo_multivoice.py`, `render_scene.js`, `shot.js`, `/new-broll`).

## 0.1.0 — First release
Beats, lag cutting, privacy scrubbing and VO sync (`demo_config.py`, `gen_vo.py`, `build.py`), `/new-demo`, and the `demo-qa-reviewer` agent.
