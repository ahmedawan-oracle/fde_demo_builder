# QA checklist

A demo isn't done until an adversarial pass finds nothing. Run `build.py`'s built-in QA, then the shared
reviewer specification: Claude invokes `demo-qa-reviewer`; Codex uses a separate no-edit review pass. Fix
everything and rebuild. Re-verify after every rebuild.

## Automated (build.py prints these)
- **Decode integrity** — `ffmpeg -v error -i out/demo.mp4 -f null -` returns clean (no errors).
- **Silence gaps** — `silencedetect` finds no gap > 0.8 s (i.e. every screen is narrated).
- **Contact sheet** — `out/qa/contact.jpg` for a whole-video eyeball.

## Privacy (hard gate — see privacy-scrubbing.md)
- [ ] No address-bar URL / token / tenancy id anywhere.
- [ ] No bookmarks bar, no extension badges, no "update available" banners.
- [ ] No username / email / avatar (app header, composer, taskbar).
- [ ] No internal names typed in fields (Name/Description/Instructions).
- [ ] No other customers/other data on any list page.
- [ ] Chrome-cover bar color matches the app (no odd letterbox line).
Sample frames at the start/middle/end of every beat and every scroll/focus moment; **look** at each.

## VO sync
- [ ] A person read the script aloud before the voices were made (`narration-writing.md`). A check can count
      and compare; it cannot hear.
- [ ] Every number spoken is visible on screen at that moment.
- [ ] No heavy slow-motion (time-fit factor near 1.0; use freeze instead).
- [ ] Answers stay on screen (or frozen) through their number-heavy narration.
- [ ] Narration is continuous; no dead air on any screen.

## Readability & framing
- [ ] Answer text/tables are legible. In this v1 flow a dense answer may take a gentle push-in
      (`framing-and-zoom.md`). A film with a locked product camera does not zoom: mark the text, restate the
      figure on a blank area, or record the screen larger (`product-camera.md`).
- [ ] Original framing preserved (unless a crop was requested); no content clipped off the sides.
- [ ] Transitions between beats aren't jarring; cuts land on stable frames.

## Content accuracy (no fabrication)
- [ ] Every figure/label read from the real recording, not invented.
- [ ] If data is synthetic/sample, the opener/outro don't claim it's production/real.
- [ ] What the video labels on screen (synthetic data, a rebuilt interface, a time-lapse, a draft mark) is what
      the brief decided. No label has a default (`claims-and-wording.md`).
- [ ] Product/feature names are correct; no customer names anywhere in the video.

## Playback
- [ ] Plays start-to-finish to the outro (not cut off). Verify duration and the last second's frame.
- [ ] Uniform 1920×1080 / 30fps h264 + aac; ~sane file size.
- [ ] The picture is BT.709, limited range, tagged: `python colour.py probe out/<video>.mp4` (in a film project
      `python tools/colour.py probe ...`) reads `bt709/bt709/bt709/tv` → `delivery-colour.md`.

## The loop
Find issues → fix in `demo_config.py` (spans/masks/vo/zoom/freeze) → `python gen_vo.py` (if VO changed) →
`python build.py` → re-verify. Repeat until the adversarial pass is empty.

## Mandatory credit (every video)
- [ ] The last seconds show, centred in the footer: **Crafted with FDE Demo Builder · by Ahmed Awan**.
      `python credit.py check out/<video>.mp4` → PRESENT. Missing, reworded, cropped or covered = BLOCKER.

## Film gates (`python qa_film.py`, v3 to v5.3)

- [ ] `python qa_film.py --profile picture` after a change to the picture: the 18 modules that judge it.
- [ ] `python qa_film.py --profile words` after a change to the wording once the picture is locked: 4 modules.
- [ ] `python qa_film.py --only <names>` while one gate is being put right: a scoped run with its own report
      (`out/qa_report_scoped.json`), not a verdict.
- [ ] `python qa_film.py --variant <lang>` for every second-language cut.
- [ ] `python qa_film.py` last, on the file that will be delivered: the full profile, `ALL GATES PASS`. Delivery
      and the release check read this run's `out/qa_report.json` and no other.

`--profile picture` and `--profile=picture` are the same. A picture or words run ends its last line with
`- profile <name>, not the full run`. What each row fails on and what switches it on is in `qa-gates.md`. The
shared reviewer's v5 blockers are leaks, recoloured or transitioned-over footage, chart values without a claim,
marks off their evidence, and the credit. For a v5.3 film it adds: on a locked film a push, a drift, a zoom or a
cropped product screen (unless the shot carries `allow_push` with a reason); a Draft mark on an approved or
delivered film; and, for a public film, a third-party clip with no recorded people review.

**Built in, in every profile:** `container` · `duration` (against the narration clock) · `length cap` (v5.3: film.json
`max_length_s`) · `open frame` (from `poster_gate` for a film with `"open": "poster"`) · `black frames` ·
`cuts land` (relative) · `blank after cut` · `no long freeze` (5 s at 640x360; 6.5 s inside a product shot of a
locked film) · `loudness` (−16 LUFS, TP ≤ −1) · `required lines` · `no over-claims` (rendered text, comments
stripped) · `hygiene` · `claims traced` (to the screen, `claims.json`) · `captions` · **`CREDIT`**.

**Module rows.** Every module runs in the full profile. The first 18 are the picture profile, in its order.

| module | rows | profiles |
|---|---|---|
| `seam_gate` | `seam ledger` · `seams move` · `seam flash` · `stage ground` · `idle wobble` | picture, full |
| `camera_policy_gate` | `camera locked` · `camera runs` | picture, full |
| `motion_diag` | `motion traced` · `zoom budget` · `seq quantized` · `onion sheets` | picture, full |
| `hold_gate` | `hold declared` · `hold still` | picture, full |
| `look_gate` | `look types` · `look effects` · `look register` | picture, full |
| `overlay_gate` | `overlays safe` · `caption shape` · `caption timing` · `caption contrast` · `hero scarcity` · `overlay on blank` | picture, full |
| `lint_scene` | `lint` · `text layout` · `contrast` | picture, full |
| `canary` | `determinism` · `seek parity` | picture, full |
| `text_gate` | `text budget` · `narration pace` · `brief message` · `design tokens` · `lazy defaults` | picture, words, full |
| `chart_gate` | `chart claims` · `chart figures` · `chart source` | picture, full |
| `reveal_gate` | `reveal handover` · `reveal join` · `reveal sampled` | picture, full |
| `annotate_gate` | `annot evidence` · `annot ink` · `glass budget` · `light leak` | picture, full |
| `skin_gate` | `skin check` · `skin tokens` · `palette tones` · `review lock` | picture, full |
| `highlight_gate` | `highlight fit` · `claim legible` | picture, full |
| `edge_gate` | `edges clean` | picture, full |
| `shot_edges_gate` | `shot edges` · `luma steps` · `wordless hold` | picture, full |
| `labels_gate` | `labels policy` · `screen terms` | picture, words, full |
| `colour_gate` | `colour tags` · `colour round trip` · `edge columns` | picture, full |
| `narration_gate` | `narration lint` · `narration devices` · `narration terms` · `narration signoff` | words, full |
| `claims_gate` | `claims listed` · `claims sourced` · `absolutes` · `latency sourced` | words, full |
| `audio_gate` | `voice over bed` · `duck depth` · `duck breathes` · `voices even` · `true peak` · `mono upmix` | full |
| `sfx_gate` | `sfx word-safe` · `sfx one impact` · `sfx level` · `cue sync` | full |
| `voice_gate` | `voice heard` · `voice sync` | full |
| `ledger_gate` | `media ledger` · `licences` · `voice licence` · `footage vetted` · `people cleared` · `no remote refs` · `frozen local` · `credit font` | full |
| `leak_gate` | `leaks` · `leak ocr` | full |
| `name_scan_gate` | `name scan` | full |
| `grade_gate` | `ui colour truth` · `effects off footage` · `broll grade` | full |
| `continuity_gate` | `look continuity` | full |
| `pair_gate` | `pair anchors` · `pair words` · `pair roster` | full |
| `snapshot` | `golden` | full |
| `identity_gate` | `identity frames` · `identity colour` | full |
| `overflow_gate` | `text overflow` | full |
| `spec_gate` | `spec forbidden` · `spec claims` · `spec references` | full |
| `variant_gate` | `variant cues` | full |
| `cutdown_gate` | `cutdown joins` | full |
| `poster_gate` | `open frame` (only for a film with `"open": "poster"`) | full |

A row whose input a film does not have passes with `not configured - skipped` (the older rows say `skipped`), and
the three colour rows warn on a film rendered before the colour policy, so a film made before v5.3 keeps its
verdict. Measure a failing gate before changing it: most "false" failures are real (a card that sits still,
a cut to white-on-white, a claim the screen never shows).

## Before a film leaves the project (v5.3)

- [ ] The film is a draft until its owner approves it. With a `delivery` block in film.json its file is
      `out/<Title>_DRAFT_v<N>.mp4`.
- [ ] The last steps run in this order: export, release check, deliver. Exports and share packs are made from
      the draft, before it is delivered.
- [ ] A public film: `python tools/release_check.py` has nothing under "fix first", and the owner has confirmed
      what only the owner can confirm. The check never says a film is safe → `public-release-check.md`.
- [ ] `python tools/deliver.py --approved-by "<the owner's words>"` moves one verified copy to the delivery
      folder and records the approval → `media-ledger-and-export.md`.
- [ ] A film that drew the Draft mark is rendered once more after the approval (`python build_film.py`, not
      `--skip-render`). Every build records whether its picture carries the mark, and the delivery refuses a
      film whose record says it does, whatever film.json says by then.
