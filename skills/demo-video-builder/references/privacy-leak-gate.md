# Leak gate — nothing private ships in the footage (`gates/leak_gate.py`, `tools/mask_propose.py`)

`gates/leak_gate.py` reads the pixels the film will actually show and fails QA on any identifier that is on
screen and not neutralised. `tools/mask_propose.py` turns its findings into the blur fixes `clips.json`
already understands. Together they look for what a screen recording carries into a film unnoticed: the
address bar, the account badge, the tenancy identifier in a form, a customer name in a table.
`references/privacy-scrubbing.md` is the hand checklist; this is the adversarial pass — it reads the pixels,
not your intentions.

**The gate samples.** It reads every still, every page and every chrome frame, and a sample of each sequence:
every 15th frame, at most 8 a clip, the first and the last always. At most 60 frames a run go to the text
engine. The finished film is not opened unless `qa.json` asks for it. The row `leak ocr` says how many frames
were read out of how many exist (`read 23 of 431 extracted frames (a seq is sampled)`), and `leaks.json`
carries the same count under `summary.coverage`. A clean result is a statement about the frames that were
read. One name that must stay out of every frame of a film is a different job: `tools/name_scrub.py` reads
every distinct screen of a clip, and the row `name scan` reads the finished film → `generic-cut.md`.

## What is scanned

| source | file(s) | coordinates | sampling |
|---|---|---|---|
| still (median) | `broll/<clip>/f_001.jpg` | clip px (origin = crop) | the one frame |
| page (stitched) | `broll/<clip>/page.jpg`, `chrome_k.jpg` | doc px / frame px | page once, every chrome frame |
| seq | `broll/<clip>/f_NNN.jpg` | clip px | every 15th frame, ≤ 8 per clip, first + last; a frame whose 160x90 grey matches the last OCR'd frame (< 1 level) reuses its text and still counts as read |
| footage folders no clip names | `broll/*/` | frame px | as a seq |
| rasters the scene loads | `<img src>` png/jpg/webp | frame px | once |
| finished film (opt-in) | `out/<film>.mp4` | frame px | `leak.film_frames` evenly spaced frames, inside the 60-frame budget |
| finished film on a cadence (opt-in, v5.3) | `out/<film>.mp4` | frame px | one frame every `leak.film_every` seconds (the first at 1.0 s), read on top of `max_ocr_frames` for at most `leak.film_budget_s` (600) s of reading; frames without a hit are deleted after the scan; the credit line of the end screen is not read as a leak |

Budget: `max_ocr_frames` 60 per run; results cached by file hash in `out/leak_ocr_cache.json`, so re-runs
cost nothing and the output is identical with or without the cache. `leaks.json` carries no timings or dates
and is byte-identical across runs. `summary.coverage` (v5.3) holds what was read out of what exists:
`extracted_frames`, `sampled`, `not_read`, `film_frames`, `film_not_read`, `film_every`, `film_missing` and
`credit_line_frames`. When the frame budget leaves frames unread, `leak ocr` says so with a WARN and names the
key to raise. v5.3 also lists the frame files with the project folder's name taken literally, so a project kept
in a folder such as `acme [draft]` is read like any other; on 5.2.6 the gate found almost none of the extracted
frames in a folder named with `[` and `]`, and still passed.

## Four detectors

1. **OCR** through a pluggable backend (`recognize(PIL.Image) → [{text, box, conf}]`). Two engines:
   `rapidocr_onnxruntime` (a bundled PP-OCRv3 model on onnxruntime, needs `opencv-python-headless`) and
   `winocr` (the Windows OS engine). Measured on the build machine (Python 3.14, Windows 11): rapidocr reads
   a dense 1920-px browser frame in 25–40 s, winocr in 0.3–0.5 s with more character confusions — all still
   caught by the tolerant patterns. **Prefer winocr on Windows** (`"leak": {"backend": "winocr"}`), rapidocr
   elsewhere; `auto` hands the remaining frames to winocr when a first rapidocr pass exceeds 10 s. winocr reads
   frames up to 4000 px wide at 2× native — a Retina address bar that 1920-wide OCR missed is read in full.
   v5.3: `"backend": "fast"` tries the fast engine first (winocr, then rapidocr when winocr does not import). A
   film whose film.json carries `product_camera` gets `fast` when `qa.json` names no backend; `auto` itself, and
   every project without the key, are unchanged.
   No engine → `leak ocr` reads WARN and the three detectors below still run.
2. **Patterns** on every OCR line (raw and with spaces removed): e-mail, cloud resource identifiers (tolerant
   of OCR `.` → `_`/`-` and `l`/`1`), IPv4, any `http(s)` URL, internal host names (`.internal .corp .local
   .lan .test .dev`, `-dev.`, `staging`, `localhost`, `host:port`), JWT and other three-segment tokens, 32+ hex,
   UUID, phone, `Bearer …`, key shapes (`AKIA…`, `sk-…`, `token=`, key fingerprints, PEM headers).
   `leak.allow_patterns` whitelists your own public domains.
3. **Denylist** from `BRIEF.md → ## Never on screen` (one term per line; a comment `<!-- ... -->` is not a term,
   also when it wraps over lines) plus `leak.deny` / `--deny` files.
   Fuzzy: at most one edit per 8 characters, rounded up, as an approximate substring, so `G1obex` hits
   `Globex`. The same terms are checked in the text that names footage — `clips.json` "shows", `meta.json`,
   `shots.js`, the scene, the ledger — the path that needs no OCR. This gate does not read `qa.json`
   `never_on_screen`; the row `name scan` and `tools/name_scrub.py` do. A term in `BRIEF.md` reaches all three.
   A false hit on a denylisted name (a look-alike word on a product screen) is cleared with `allow_patterns`: a
   pattern for the whole fragment the gate matched, which `--full-text` shows.
4. **Account badge**, no OCR. Real product badges are discs *or rounded squares* with initials over a
   patterned fill, 16–72 px at 1920-normalised scale (measured 21 and 26 px), in the top 20 % of the source
   frame (8 % on a Windows capture, 17.4 % on macOS with tabs and bookmarks) and the right 30 % of the width
   (measured 96–98 %). The bar colour is a local tile median (a whole-row median failed beside a modal
   dialog). Candidates must contrast with the bar by 24 levels (measured 53 and 90), be compact (aspect
   0.8–1.25, fill 0.60–1.0, radius spread ≤ 0.2) and pass the inside-corner test: the centre colour differs
   from the bounding-box corners — keeps discs and rounded squares, rejects sharp square icons, ring favicons
   and hollow logos. A browser profile ring or a round header logo may be flagged — list it under `leak.ignore`.

## Masks and windows

Declared masks are `clips.json` `fix: [{"blur": [x, y, w, h, r]}]` (clip px on stills/seqs, doc px on pages)
and `chrome.fix` (frame px). A hit ≥ 80 % inside one is `masked`. **A badge inside a declared mask passes** (a
blurred disc is still a disc; the identity is gone). **Text inside a declared mask that OCR can still read
fails** with *declared mask not applied or too weak*: `extract_clips.py` was not re-run or the radius is too
small. `out/timeline.json` shots give every clip its on-screen window; a hit in a clip no shot uses is listed
with `on_screen: false` and does not fail. An `ignore` box behaves like a declared mask: it clears an account
badge, not text that can still be read.

v5.3: a blur entry may carry `"frames": [a, b]` and `"move": [[dx, dy], ...]` (`tools/name_scrub.py` writes
them): it is a mask only on frames a to b of a sequence (the numbers in the file names), moved by its offset for
each frame. An entry without `frames` is read as before.

## From hit to mask

```
python qa_film.py                                  # leaks FAIL → leaks.json (text redacted to 3+2 chars)
python tools/mask_propose.py leaks.json --verify   # proposal → leaks.masks.json; blurred copies re-scanned
python tools/mask_propose.py leaks.json --apply    # accept: entries appended to clips.json (.bak kept)
python extract_clips.py && python qa_film.py       # the blur lands in the pixels; leaks PASS
```

The proposal pads every box by 6 px, merges touching boxes on the same clip, and sets the radius by rule:
`r = max(6, ceil(0.45 × text height))` — at that radius a 12–24 px UI line keeps under 1 % of its horizontal
gradient energy and neither engine reads it — and `ceil(d / 3)` for badges. Each entry records which kinds it
covers and the shot window it is on screen. Hits in authored text cannot be masked; they are listed under
`edits` with file:line. `--apply` is idempotent.

## Knobs (`qa.json → "leak"`)

`backend` auto|fast|rapidocr|winocr|none (fast = the fast engine when it is installed, else the other; the
default on a film whose film.json carries `product_camera` when `qa.json` names no backend) · `seq_stride` 15 ·
`seq_max_frames` 8 · `max_ocr_frames` 60 · `ocr_width` 1920 · `src_size` [1920, 1080] · `slow_ms` 10000 ·
`avatar` {band 0.20, right_of 0.70, dmin 16, dmax 72, contrast 24} · `deny` · `deny_terms` · `allow_patterns` ·
`ignore` [{clip|src, box}] · `film_frames` 0 · `film_every` 0 (off; seconds between frames of the finished
film) · `film_budget_s` 600 · `full_text` false · `cache` · `out`.

`film_every` is off in a new film. To read the finished film for the names on the never-on-screen list, the row
`name scan` is on in a new film and needs no key. Set `"leak": {"film_every": 3.5}` to have addresses, tokens
and the account badge looked for in the finished film as well.

## Rules of the lane

Mask private data only, with a small soft blur, never a white box and never a redraw. The gate reads the
extracted files, not the recording, so it judges exactly what `footage.js` will load. `leaks.json` never
contains the identifier it found. Run `python gates/leak_gate.py --scan frame.png` on any grab to check a
recording before you extract from it. Install: `pip install winocr` on Windows (fast) or
`pip install rapidocr-onnxruntime opencv-python-headless onnxruntime` elsewhere — both optional; the badge
and denylist detectors need neither. Gates (full profile): `leaks` (FAIL on any live unmasked hit) · `leak ocr`
(backend and ms/frame; WARN when no engine; v5.3: how many extracted frames were read out of how many exist, and
on the cadence how many frames of the finished film). CLI: `--project DIR [--out leaks.json] [--deny FILE]
[--backend auto|fast|rapidocr|winocr|none] [--no-ocr] [--seq-stride N] [--max-frames N] [--film-every S]
[--full-text] [--no-cache] [--json]`; `--scan IMG…`; `--selftest [--no-ocr]`; exit 0 clean / 1 findings /
2 usage. The no-name cut of a film (one name out of every frame, and the proof that it is gone) → `generic-cut.md`.
