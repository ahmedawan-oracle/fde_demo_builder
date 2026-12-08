# Media ledger, export presets, timeline printout, skin tokens (v4 — media area)

Four tools and one gate module answer the questions a booth film gets asked after it is built: *where did
that music / font / clip come from, can we show it; give me the LinkedIn cut; show me the edit before you
render; make the same film in the day-time skin.* Everything is fictional in the examples ("Acme").

v5.3 changes what the ledger says about voices and footage: **nothing is cleared by default.** The ledger
records what a voice and a clip really are and who confirmed it; a clearance exists only where a person looked
and the record names that person (section 1, "What a voice and a clip are"). Three more tools decide whether
the film may leave the project: `tools/people_check.py`, `tools/release_check.py` and `tools/deliver.py`
(section 6; `public-release-check.md`, `third-party-footage.md`).

## 1. The media ledger — `tools/ledger.py`, `media.jsonl`, `media_index.md`

One append-only JSONL file per film, keyed by path. **A path can have several records; the newest one counts**
(the one lowest in the file: no dates are compared), so a rejected version's history survives and nothing is
ever deleted. `media_index.md` is a regenerated table.

| field | meaning |
|---|---|
| `id` | `<kind>_NNN`, zero-padded to 3; an asset keeps its id when it is re-registered |
| `kind` | `music` · `sfx` · `footage` · `image` · `font` · `voice` · `deliverable` (written by export.py); a line of kind `name` with no `path` is an invented name with its register check |
| `path` | POSIX, project-relative; footage folders end with `/` (`broll/nb/`) |
| `sha256`, `bytes` | of the file, or a digest over every file of a footage folder — a re-trimmed bed is **stale** until re-added; so is a narration track that was voiced again, until `python tools/ledger.py adopt` (`tools/revoice.py` names that step in its last line when it wrote files) |
| `probe` | ffprobe facts: `duration` rounded to 0.1 s, `width`/`height`, `codec`, `sample_rate`, `channels` (QA keeps timing from `vo/<name>_phases.json`) |
| `source` | `{kind: recording · extracted · third-party · generated · licensed · bundled · existing · derived, url, recording, window, provider}` — e.g. `extracted recording.mp4 14.60-15.10 s (median n=3)`. A voice also has `voice` and `model` (and `voices` on the assembled track); third-party footage also has `third_party` (`stock` · `press` · `public-domain` · `customer-supplied`) |
| `licence` | `{name, url, attribution, commercial_ok}` — `UNKNOWN` until a human fills it in. A voice also carries `terms_url`, `audiences` and `confirmed_by` |
| `vetting`, `conditions`, `people` | third-party footage only: what the clip shows and stands for, what its source asks for, who is in it (`third-party-footage.md`) |
| `format` | `2` on a record written by v5.3; a 5.2.6 record has none and is read again by the 5.3 rules on the next `adopt` |
| `added_by`, `date`, `used_in` | who, when (UTC), which deliverables mixed it in |

Ledger rules: append-only / last-wins, `<type>_NNN` ids, 0.1 s duration rounding, a lock file with a **15 s
stale-steal and 20 s timeout**, malformed lines skipped (never fatal), index regenerated after every write. The
licence block lives IN the asset's record, never in a separate credits file — rights kept apart from the asset
are exactly the gap a booth film cannot afford.

```bash
python tools/ledger.py adopt                   # walk vo/ broll/ music/ sfx/ assets/ fonts/ images/ + recording.mp4 + vo_<name>.mp3
python tools/ledger.py add music/bed.mp3 --kind music --licence "Example Music Library Standard Licence" \
       --licence-url https://music.example.com/licence --attribution "Quiet Monday" --commercial-ok yes \
       --source licensed --url https://music.example.com/tracks/quiet-monday
python tools/ledger.py list --unknown          # what still needs a licence
python tools/ledger.py check                   # exit 1 on UNKNOWN or stale sha256
python tools/ledger.py used music/bed.mp3 out/Acme_Monday_Film_DRAFT_v1.mp4
# v5.3: what a voice and a clip are, recorded by a person
python tools/ledger.py adopt --recording assets/take2.mp4   # a product recording kept in a media folder
python tools/ledger.py add broll/world --kind footage --source generated --licence "Rendered for this film"
python tools/ledger.py voice --confirmed-by NAME --terms-url URL
python tools/ledger.py footage <path> --third-party stock|press|public-domain|customer-supplied --licence "..." \
       --shows "..." --stands-for "..." --legible-text "..." --checked-by NAME
python tools/ledger.py people <path> --status none|behind|distant|identifiable --by NAME
python tools/ledger.py name "<name>" --register "..." --result clear|match --checked-by NAME
```

`adopt` infers the kind from folder + extension (`vo/`, `vo_*.mp3` → voice; `sfx/`, `/sound` → sfx; other audio →
music; `broll/` images → footage; `.ttf/.otf/.woff2` → font), skips 0-byte files loudly, skips `out/` and
`*.partN.mp4`, and is idempotent. Defaults: the product recording and what is extracted from it = "Own recording";
every other video = third-party, licence **UNKNOWN**, people unreviewed; a voice = "Generated speech (<provider>)"
with the provider, voice id and model of the normalised `VOICES` entry of `vo_script.py`; music/sfx/font/image =
**UNKNOWN** so the gate fails until someone records the source. It never matches assets by fuzzy words — our
films name every asset in `film.json` / `clips.json`.

### What a voice and a clip are (v5.3)

- **A voice.** `source` holds `{provider, voice, model}` and nothing else: never a profile name or a config
  path. A generated voice may be shown to internal and customer audiences by default, and its publishing terms
  are not confirmed. `public` is added to `licence.audiences` only by `ledger.py voice --confirmed-by NAME
  --terms-url URL`, which records who read the speech service's terms and where they are. A free read-aloud
  client gives no publishing licence by itself, so a public film either carries that record or is voiced with a
  licensed engine.
- **The product recording** is `recording.mp4`, any path named with `adopt --recording`, and any file a clip of
  `clips.json` names with `"file"`, unless a folder on its path is a media folder (`vo`, `broll`, `music`,
  `assets`, `sfx`, `fonts`, `images`, `img`, `logo`) or a folder kept for other people's material (`footage`,
  `stock`, `press`, `third-party`, `downloads`, `reels`). A `broll/<clip>/` folder that `clips.json` traces to a
  product recording is extracted from it.
- **Every other video is third-party** until a person records otherwise: `source.kind` `third-party`, its kind
  (`stock`, `press`, `public-domain`, `customer-supplied`) empty, licence **UNKNOWN**, and three blocks to fill:
  `vetting` (what the clip really shows, what the film uses it as, which text in it can be read, who checked and
  when), `conditions` (what the source asks for) and `people` (`none`, `behind`, `distant`, `identifiable` or
  `unreviewed`). A clip starts `unreviewed`, and a clip that changes after its review is unreviewed again.
  `tools/people_check.py <clip>` makes the sheets a person looks at; it never clears a clip. Only `ledger.py
  people` records the result, and a status counts only beside the name of the person who looked.
- **Frames the film made itself** (a rendered plate, an animation) are neither: a person says so once with
  `ledger.py add <path> --kind footage --source generated`.
- **An invented name** is recorded with `ledger.py name`, with the register it was checked against, the result
  and who checked.
- **What every film needs:** each third-party clip with its kind, its licence and its vetting on record. The
  row `footage vetted` fails without them, whoever the film is for.
- **What a public film needs on top** (film.json `"destination": "public"`): the voice confirmation on record;
  no clip unreviewed for people and no identifiable person without a recorded permission; a release check with
  nothing under "fix first". An internal or a customer film passes with these open and lists them. The gate rows
  are in section 2, the check in section 6. → `public-release-check.md`, `third-party-footage.md`.

`media_index.md` gains a table for each of these when the ledger holds such records: the voices with their
audiences, who confirmed them and the terms; the third-party footage with its vetting and people review; the
invented names with their check. The leak gate reads `media.jsonl` as authored text, so keep the terms on the
never-on-screen list out of every note.

Python API: `Ledger(project, path=None)` → `.records()`, `.current()`, `.get(path)`, `.add(path, kind, licence,
source, description, added_by, used_in, force)`, `.adopt(by)`, `.mark_used(path, film)`, `.unknown()`,
`.check_path(rel) → 'ok'|'stale'|'missing'|'absent'`, `.write_index()`; v5.3: `.amend`, `.confirm_voice`,
`.record_footage`, `.record_people`, `.record_name`, `.names`, `.voices`, `.unlicensed_footage`, `.scrub`,
`.voice_source`. Helpers: `sha256_file`, `sha256_dir`, `ffprobe_facts`, `infer_kind`, `licence_ok`, `posix_rel`,
`find_project`, `ledger_for(project)`; v5.3: `voice_audiences`, `voice_label`, `is_third_party`, `media_folder`,
`vetting_missing`, `people_state`, `name_check_ok`, `scrub_text`.

## 2. The gate — `gates/ledger_gate.py` (eight names, loaded by `qa_film.py` in the full profile)

| gate | fails when |
|---|---|
| `media ledger` | an asset the film uses has no current record or a stale sha256: `film.json` bed/sfx, `vo_<name>.mp3`, every `broll/<clip>/` and source recording in `clips.json`, local `@font-face` files and `<img>/<video>` sources in the scene |
| `licences` | any music / sfx / font / image record is `UNKNOWN`, empty, or `commercial_ok: false` (a booth is commercial use). Voices and footage have their own rows |
| `voice licence` | v5.3: a narration file on record may not be shown to film.json `"destination"` (`internal`, `customer` or `public`; absent = `internal`). In practice: the film is public and a voice has no `ledger.py voice --confirmed-by NAME --terms-url URL` on record, or the film is public and has no ledger |
| `footage vetted` | v5.3: a third-party footage record lacks its kind, a licence or a vetting block, or a footage record that is not third-party has a licence that is UNKNOWN or refuses commercial use; one that 5.2.6 wrote that way is a `warn:` while the film is not public, and a footage record that 5.2.6 wrote with no origin is listed with `warn:` until the next `adopt` classifies it |
| `people cleared` | v5.3: on a public film a clip is unreviewed, changed after its review, shows identifiable people with no recorded permission, or carries a status with no reviewer named; an internal or a customer film passes and lists what is open with `warn:`; a `destination` that is none of the three fails the row |
| `no remote refs` | `src=`, `href=`, `url(`, `@import`, `fetch(`/`import(` point at `http(s)://` or `//host` in the scene, shots or `scenes/lib/*.js` (comments stripped — a licence URL in a comment is fine). A booth laptop without network must render the same film |
| `frozen local` | a relative reference in the scene does not resolve to an existing file inside the project |
| `credit font` | none of `credit.py`'s font candidates exists, so the mandatory credit could not be drawn |

Without a ledger file the first two gates pass **only while nothing licensable is referenced** (the shipped sample:
no bed, sound effects the build makes itself, system fonts) and tell you to run `adopt`; the moment `film.json`
names a bed the ledger is required.
The three v5.3 rows pass with "not configured, skipped" without a ledger, except `voice licence` on a public film.
They judge only records whose file is still in the project, and they never fail on a ledger that 5.2.6 wrote for
a film that is not public, with one exception: a footage record that itself names its source `third-party` is
judged as third-party footage on every film.
Rule for every scene: *everything the render loads is a local file inside the project — a URL is a bug.*

What `voice licence` prints when it passes says how far the record goes. A voice nobody has confirmed reads
`N narration files allowed by default for <destination> showings, publishing terms not confirmed (<voices>)`.
Once a person has recorded the terms it reads `N narration files cleared for <destination> (<voices>), confirmed
by <name>`. This page uses the same words: a voice that nobody confirmed, and a clip whose people nobody
reviewed, may be shown to internal and customer audiences by default, and "cleared" is said only where a person
confirmed it and the record names that person. The other tools say it the same way: the Voices table of
`media_index.md` has a column `may be shown to`, the hand-off table of a share pack reads `may be shown to
internal and customer audiences by default; publishing terms not confirmed`, and so does the release check.

## 3. Export presets — `tools/export.py` (derived from the master, never a second render)

Inputs are `build_film.py`'s outputs: the credited film, `out/master_<name>.wav` (24-bit, −16 LUFS) and the `.srt`.
Outputs land next to the film as `<stem>_<preset>_<YYYY-MM-DD>_<HH-MM-SS>.<ext>` plus a stable `<stem>_<preset>.<ext>`
copy; a run manifest goes to `<stem>_exports.json`. **Every MP4 passes `credit.check` or is deleted**, is probed for
loudness, and (when a ledger exists) gets a `deliverable` record carrying preset, target and measured LUFS/TP.
v5.3: every preset that encodes a picture takes its filter chain and its encoder arguments from `tools/colour.py`,
so an export is BT.709, limited range and tagged like the film, and the rows `colour tags` and `edge columns` read
the exports beside the film (`delivery-colour.md`). While the film is a draft the exports carry the draft's
name; make them before the film is delivered (section 6).

| preset | destination | what it does |
|---|---|---|
| `booth_loop` | looping booth player | 1.0 s loop pad: last (credit) frame held, dipping over the final 0.6 s to the film's head-fade plate (black; with film.json `"skin"`, the skin's `black` token) so the restart lands on the scene's own head fade; silence-padded audio; CRF 17, AAC 192k; also `*_silent.mp4` with no audio stream; prints first/last-frame luma (both on the plate = the loop restarts without a visible step) |
| `linkedin` | LinkedIn / Teams post | 1080p H.264 High CRF 18, AAC 192k, faststart, −16 LUFS from the WAV; WARN above 10 min |
| `youtube` | upload | the CRF 17 master picture stream-copied (no generation loss), audio re-mastered to **−14 LUFS / TP −1.5 / LRA 11** (socials target), AAC 256k |
| `vertical_9x16` | phone feed | 1080x1920. `--fill band` (default): picture at 1080 px wide centred inside title-safe over a blurred, darkened fill of itself; `--fill crop`: smart 9:16 crop centred on the picture's edge energy (12 sampled grey frames). Credit re-stamped for the canvas and checked; `*.captions.md` says where burned-in text now sits and where to re-place the SRT; SRT copied beside |
| `square_1x1` | feed | 1080x1080, same two modes, same credit + note |
| `gif_teaser` | PRs, docs, chat | first N s (`--seconds`, default 12) + a 1.5 s hold on the credit frame; 15 fps, 960 px, two-pass `palettegen` → `paletteuse`, no audio |
| `share_pack` | what leaves the project | `<stem>_share_<date>.zip`: film, stable preset variants, `.srt`, `media_index.md`, `claims.json`, generated `DELIVERY.md` (duration, size, loudness, credit, ledger status, feedback wanted); `--with-source` adds the authored set. **Never** `recording.mp4`, `broll/`, `vo/`, `.history/`, `out/seg_*`, WAVs, nor (v5.3) the events file of the recording session (`events*.jsonl`, `*.events.jsonl`) and its copy for the scene, `scenes/events_data.js`: it holds what was typed, and `DELIVERY.md` says when that copy was left out. Refuses on a licence `UNKNOWN` or a `qa.json` hygiene-regex hit in any included text file. v5.3: a hygiene pattern that lists names matches its own text in `qa.json`, so a `--with-source` pack carries `qa.json` without the patterns that match their own text; the scan reads that copy with every pattern of the project, `DELIVERY.md` gives the number left out, and the project's `qa.json` is not rewritten. Third-party footage with a licence `UNKNOWN` refuses the pack too; the pack also carries `out/sound_sheet.txt` and `out/wording_sheet.md` when they exist, and `--with-source` adds `grade_groups.json` and `looks/`; `DELIVERY.md` gains the section *What is real, rebuilt and synthetic* (which beats are recorded on the product and which are built for the film, the third-party footage with what it shows and stands for, the voices and their audiences, the data label, the status of the figures, the invented names) with a closing sentence that follows film.json `labels`, the table *Standing preferences* when `tools/prefs.py apply --write` ran in the project (how many rules are in effect, overridden or not applied, by kind and key; never their words), and, in a project with `audio/sound_sheet.py`, the section *Sound* and a `listening` row among the decisions |

```bash
python tools/export.py --preset linkedin,gif_teaser
python tools/export.py --all --fill crop --seconds 8 --json
```

Three options the table leaves to their own pages: the preset `burn_ass` (the film with its `.ass` captions
burned in; `--burn-ass` adds it to any preset list → `captions-karaoke-chapters.md`), `--fill reflow` and
`--fill auto` on the two reframed presets (the crop follows the rectangles `lib/stage.js --reflow` wrote →
`staging-and-reflow.md`), and `--closure hardcut` on `booth_loop` (→ `loop-closure.md`).

What an export is made from (v5.3). A cut-down (`--film <a file tools/cutdown.py built>`) takes its sound from
its own master, `out/cuts/<name>/master.wav`, and its share pack leaves out the long film's chapters, timeline
and sheets (`cut-downs.md`). A second-language cut (`--film <the output of a film.json "variants" entry>`) takes
its sound from `out/master_<its name>.wav`, never from the source film's master (`second-language.md`). A span
or a review patch (`tools/span.py`) is refused: an export is made from the film of one full render.

Re-mastering reuses the build's two-stage trick (pre-gain to +0.45 LU above target + sample-peak limiter 0.8 dB
under the ceiling, then two-pass `loudnorm` with `linear=true`) and its REFUSE rule: a `dynamic` report aborts the
preset. Always from the 24-bit WAV; the film's AAC is used only when the WAV is gone, with a warning. No 4K preset:
product recordings are 1080p and upscaling adds no detail. Finish checklist for any export: watch the file itself,
first and last seconds, the hardest cut, the credit, duration / dimensions / audio, and the versioned filename.

## 4. The timeline printout — `tools/timeline.py`

Static (no browser). Reads `out/timeline.json`, `vo/<name>_phases.json` + `vo_script.py`, a node dump of
`FILM`/`SHOTS`/`HL` from `scenes/shots.js` (same loading as `export_timeline.js`), the `.srt` and `film.json`.

```
timeline 54.37s  (narration 50.76s + tail)
cuts        ·········|······|······|·······|········  cuts 12.58 21.36 31.15 42.31
footage
  ················███████·················  shot1         21.36-31.15  s  clip=nb scroll×2
cards
  ████████████████························  title          0.00-21.36  s  "The Monday question"
highlights
  ·····················██·················  late          28.65-31.15  s  cue=nb:three clip=nb  dur=inferred (shot end)
captions / narration / audio …
check  coverage gap  OK
check  shot overlap  OK
```

The rows are from the shipped Acme sample, a film with a locked product camera: no product shot pushes unless
its owner allowed it with `allow_push` (`product-camera.md`). On an establish-push film a footage row also
carries `establish` and `moves×n`.

Kinds print in a **fixed order — footage → cards → highlights → captions → narration → audio** — one row per
element by absolute start, a 40-column bar (`█` span, `·` empty) with exact seconds beside it (bars under-resolve a
0.3 s cue; the numbers do not), extras only when present, and a provenance tag on every unauthored duration
(`default`, `inferred`, `media`). One caption track, never one row per cue. "The graphics track has a 2 s hole at
41 s" is how we talk about the edit. Derived checks: `coverage gap` (a moment between `FILM.openEnd` and `FILM.close`
with no shot — positive delta) and `shot overlap` (two non-seam shots sharing time — negative delta); they print
OK/FOUND and `--json` carries them, ready to be promoted to QA gates. `--at 20` lists what plays at 20 s; `--json`
prints `{total, end, cuts, rows[], checks[]}`; `out/timeline.json` itself is never rewritten. v5.3: a highlight
row ends on the occurrence its `until` names for a mark or a line, and for a box, row or tag on a film with a
camera policy (film.json `product_camera`); film.json `"sfx": {"auto": true}` prints one audio row named for the
stem the build makes (`sfx_<name>.wav`); and the bed row shows the level the build mixes at, −12 dB when
film.json gives no `bed_db`.

## 5. Skin tokens — `templates/skin_tokens.example.json`

A skin is a flat set of typed slots (`color`, `font`, `number` with min/max/step/unit, `string`, `image`, `enum`),
each with a default, a `role` (style / content / layout) and optional `portrays` tags (`subject_tagline`,
`subject_logo`, `authority_badge`, `host_identity`) so an agent knows which slots carry identity. film.json
`"skin"` names the skin. Step 0 of the build runs `tools/skin_apply.py`, which writes `scenes/skin_data.js`, and
the scene includes that script: at load, before the first `__seek`, every colour, font, number and enum slot
becomes `--<id>` on the scene's `:root`. The content slots (title, subtitle, caption, logo) are not pushed into
the page: a scene that calls `SKIN.bind(document)` gets each text slot in the element its `binds` selector names
when that element is empty, and the logo in its image element. Defaults are the colours `film.example.html` ships
with, so a film without a skin renders unchanged. Precedence: **skin file > authored `:root` values**. The scene
reads no `?skin=` query: a `file:` page cannot fetch a skin, so the tokens come from that one local script.
Never tokens: narration text (the clock), fps, 1920x1080, total length, codec, the credit.
Prove a re-skin differentially — a probe skin with paper/ink inverted must change > 5 % of a 160x90 grey still.

Batch re-skin is a plan, not a command. The template describes it (`rows.json`, one film per row, an output
template such as `out/{name}.mp4`, a manifest) and marks it as planned: `build_film.py` has no `--batch`. Today a
build takes one skin: write a skin for each look (`python tools/brand_kit.py compose`), point film.json `"skin"`
at it and build again.

## 6. Draft, release check, delivery (v5.3)

A film is a draft until its owner approves it. Then one copy moves, and the approval is on record in the owner's
own words. The last steps run in this order: export (section 3), release check, deliver.

- **The draft name.** With a `delivery` block in film.json (`"delivery": {"dir": "../deliveries", "title": "Acme
  Monday Film"}`) and a `status` that is not `approved`, the film's file is `out/<Title>_DRAFT_v<N>.mp4`: the
  title with underscores, and N from STORYBOARD.md `version` (without a storyboard, the highest draft already in
  `out/`, or 1). `build_film.py` sets film.json `"output"` to that name before anything reads it. `python
  tools/deliver.py draft --write` does the same by hand, and `draft --next --write` takes the next number for a
  new round. A project with no `delivery` block keeps the output it names and is not touched. A draft is sent
  for review from `out/`; it is never copied into the delivery folder.
- **The release check.** `python tools/release_check.py [--destination public] [--post FILE]` reads the ledger,
  the claims, the sign-offs, the text of the post and one frame a second of the finished film. It writes
  `out/RELEASE_CHECK.md` and `out/release_check.json`, both bound to the film's sha256, in three parts: *No
  blocker*, *Fix first*, *Only the owner can confirm*. It never says a film is safe. Exit 1 while "fix first"
  is not empty. It also reads the brief's list of invented names (`BRIEF.md`, `## Invented names`, one name a
  line): a name on it that the ledger holds no entry for goes to the owner as not checked against real
  companies and products. The list alone puts nothing under "fix first".
- **The delivery step.** `python tools/deliver.py --approved-by "<the owner's words>"` refuses a span or a
  review patch; a film whose scene still draws the Draft mark (`"labels": {"draft": true}` with a status that is
  not `approved`), or whose picture carries the mark by the build's record (the next point); a film whose
  `out/qa_report.json` is not a full-profile run on this file, newer than it, with no failing gate; and a public
  film with no release check on this exact file (same sha256), or with one that still lists something under "fix
  first". Then it moves the film and its captions to `<dir>/<title>.<ext>` (a rename; on another volume a
  copy that is verified before the source is removed, so the film is never in two places), checks the sha256,
  and appends the approval to `<dir>/DELIVERY.md`: the file, its sha256, the words of approval, the date, the QA
  and release-check state, every camera push the owner allowed on a locked film with its reason, the section
  *What is real, rebuilt and synthetic*, the standing preferences, the section *Sound*, and every other copy it
  found. It records the delivery in `out/delivery.json`, sets film.json `"status": "approved"` when the delivered
  file is the film itself, and lists the other copies (`out/`, `.history/`, the delivery folder, `--also`
  folders). It deletes nothing. `python tools/deliver.py status` shows what is a draft, what was delivered and
  which copies exist. A copy in an `--also` folder is named `<name of that folder>/<path inside it>` in
  `DELIVERY.md` and in the record, which lists it under `copies_in_also_folders`; its whole path is printed on
  the console only. A delivery that a run left half-way is on record as `pending` in `out/delivery.json`:
  `status` names it, and running the same delivery again finishes it. An `out/delivery.json` that is not a record
  (not JSON, or its `deliveries` is not a list) refuses a delivery before anything moves.
- **A film that draws the Draft mark** goes in this order: review the draft with the mark, get the approval, set
  `"status": "approved"` in film.json, render and check the film once more (`python build_film.py`, not
  `--skip-render`: the mark is then not drawn), deliver. The build records in each take whether the scene drew
  the mark (`draft_mark` in `out/takes.jsonl`, and in `out/seg_<name>.render.json` the moment a render ends; a
  build with `--skip-render` keeps the value of the picture it reuses), and the delivery tool reads that
  record: a status changed by hand with no new build is refused (`capability-labels.md`). A film rendered
  before the record existed is judged by film.json. The status is read trimmed and without regard to capitals
  everywhere, so `Approved` is approved. An export of a film whose record says the mark was drawn is not
  refused: every preset prints `warn: this export carries the Draft mark; export again after the approved
  render` and its record in `<stem>_exports.json` carries `"draft_mark": true`. When the status already says
  approved and the approved render has not been made, DELIVERY.md in its share pack also says "The pictures of
  this export carry the Draft mark: it was rendered before the film was approved."
- **After a delivery** film.json `"output"` still names the draft, which is no longer in `out/`. Exports and
  share packs are made from the draft before it is delivered. The next round starts with `python
  tools/deliver.py draft --next --write`.

The whole flow, with a worked example, is in `public-release-check.md`.

## Deliberately out of scope

No hosted publish, cloud render or deploy templates; no online media catalogues (music, SFX, image, avatar) or
logo resolvers; no cross-project asset cache (a cross-customer leak by design); no telemetry; no GUI timeline
mutations (our timing is the narration clock); no webm-alpha / ProRes / PNG-sequence / HLS / 4K exports; no bundled
third-party SFX files. The ledger is local, and every asset carries its own licence.

## Self-tests (synthetic fixtures, no renders)

```bash
python tools/ledger.py --selftest && python gates/ledger_gate.py --selftest
python tools/timeline.py --selftest && python tools/export.py --selftest     # export: a 6 s testsrc film, 3 to 11 minutes
python tools/people_check.py --selftest && python tools/release_check.py --selftest && python tools/deliver.py --selftest
python tools/export.py --selftest-honesty     # only the rows that need no film: the DELIVERY.md section "What is real, rebuilt and synthetic", what a share pack never carries, --project
```
