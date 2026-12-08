# Generic cut - one name out of the footage, only its letters, and a check that it is gone (v5.3)

A film made for one customer is often asked for again without that customer's name: for an event, for another
account, for a public page. The name is not only in the narration. It sits inside the product's own screens: a
workspace called `acme_air_orders`, a breadcrumb, a typed question, a table cell. This page covers the two ways to
make that cut, the tool that blurs a name where recorded footage shows it, and the gate row that reads the finished
film. Code: `tools/name_scrub.py`, `gates/name_scan_gate.py`, and two edits: `extract_clips.py` (blur entries
for a range of frames) and `gates/leak_gate.py` (the fast engine by name, a real scan of the finished film).
The leak gate itself is in `privacy-leak-gate.md` and `privacy-scrubbing.md`; the release check reads the
finished frames with the same matcher (`public-release-check.md`); the brief's `## Never on screen` section is in
`story-structure.md`. Every example is fictional (Acme Air, Acme Console).

## Two routes

| Route | When | What it costs |
|---|---|---|
| Record again with neutral names | the demo can be set up again: rename the workspace, the catalog and the sample records, then record the same beats | a recording session; the footage then needs no blur at all |
| Blur the name in the footage | the takes cannot be made again, or the cut is needed today | a few minutes of machine time; every blur is a small soft patch on a product screen |

Recording again gives the cleaner film. The blur route is what this page automates. On both routes the gate row at
the end is the same: it does not care how the name went, only that it cannot be read.

## A generic cut is its own project

Copy the project folder. The customer's cut keeps the name; the generic cut forbids it, so the two need different
lists, different narration and different titles. In the copy:

| Where the name is | What to do | What checks it |
|---|---|---|
| recorded product screens | `tools/name_scrub.py` (below) | `name_scrub.py --verify`, then `name scan` on the film |
| narration | reword the lines in `vo_script.py` and voice them again | the captions are read by `name scan`; the spoken words are for the narration lint and for your ear |
| title cards, lower thirds, the close | reword the scene's own text | `leaks` lists a denylisted term in authored text with file and line |
| a logo, brand colours | a picture is not text: mask it by hand with a `fix` blur, change the skin | a person, on the frame pairs |
| file names, the delivery title, clip notes in `clips.json` | rename | `leaks` reads `clips.json`; the rest is a person's check |

## The never-on-screen list

One term a line in `BRIEF.md` under `## Never on screen`, or `"never_on_screen": ["Acme Air"]` in `qa.json`. The
leak gate's own deny terms (`leak.deny`, `leak.deny_terms`) count as well. Prefer the brief: it is the one place
every check reads, and it stays out of a share pack, while `qa.json` travels in one made with `--with-source` and
would carry the names with it. A new film's `qa.json` therefore holds no such key. The leak gate, which also
looks through the scene's own text and `clips.json`, reads the brief and its deny terms and not the `qa.json` key. The tool also takes `--term` and `--terms FILE` for a list that
should not be written into the project.

A term is looked for at three levels. The tool blurs all three; the gate fails on all three.

| Level | Term length | What counts | Examples for the term `Acme Air` |
|---|---|---|---|
| `word` | any | the term as a whole word. Any case, accents folded, an apostrophe read as one sign however it is written (plain or typographic), look-alike characters equal (l 1 I, O 0, S 5, B 8, Z 2), its words run together or split by a space, a dot, an underscore, a hyphen or a dash. A digit or an underscore may touch it, a letter may not | `Acme Air`, `acme_air_orders`, `ACME-AIR`, `AcmeAir`, `Acme A1r` |
| `inside` | 5 or more | the same letters inside a longer word | `myacmeair`, `acmeairport` |
| `near` | 6 or more | a whole word one character away, because a text engine misreads a letter now and then: one wrong, or one missing or extra inside the term. From 8 characters also one wrong character in eight anywhere in the line, as the release check counts it | `Acme Aar`, `Acme Ar` |

Not the term: `Acme Console`, `Acme Utilities`, `Air quality`, `Acme AI` (the term without its last letter is too
often a word of its own).

How a term is written decides what it finds:

- Write a name with its words apart. `Acme Air` also finds `AcmeAir` and `acme_air`; `AcmeAir` finds only the one
  word and misses `Acme Air` and `acme_air`.
- A term of three characters or fewer matches only as written, case included: `AAX` does not find `aax_orders`.
  List every spelling the screens show.
- Two spellings that are matched differently are two terms and may both be listed (`"AcmeAir", "Acme Air"`,
  `"AAX", "aax"`). Two that are matched alike (`Acme Air`, `acme air`) count once.

A word that only looks like the term is listed once and left alone from then on:

```json
{"never_on_screen": ["Acme Air"], "name_scan": {"allow": ["Acme Aid"]}}
```

`allow` clears `inside` and `near` findings whose whole word is on the list. It never clears a `word` finding.

The leak gate does not read `allow`, and it matches a term of the brief more loosely: one wrong character in
eight, anywhere in a line, so `Acme Aid desk` and `Acme AI assistant` are both hits for `Acme Air`. When its
`leaks` row reports such a look-alike on a frame it sampled, run `python gates/leak_gate.py --project .
--full-text` to see the fragment it matched (for `Call the Acme Aid desk` it is `e Acme Ai`) and list a pattern
for that whole fragment in `leak.allow_patterns`: `"^e Acme Ai$"`. A looser pattern such as `Acme Ai` would clear
the name as well. A term that is listed only in `qa.json` `never_on_screen` is not a leak gate term, so this
does not arise for it; the name scan and the scrub tool still look for it.

## `tools/name_scrub.py`

```
python extract_clips.py                    the frames as they are
python tools/name_scrub.py --apply         reads the clips, writes out/name_scrub.json, merges the blurs into clips.json
python extract_clips.py                    the blurs land in the pixels
python tools/name_scrub.py --verify        reads the frames again; exit 1 while a term can still be read
```

If `--verify` finds something, run `--apply` again: it reads the blurred frames and adds what is still missing.
`--reset` takes the tool's entries out of `clips.json`. Clip names after the options limit a run to those clips.
A clip that could not be read (a frame that does not decode, frame files whose numbers have a break) is named
with the reason, and the run exits 1: extract that clip again.

What it does, in the order it does it:

1. **Distinct screens.** Each frame of a seq becomes a 480 px grey thumbnail and is compared, in cells of 10 x 10
   thumbnail pixels, with what has been read so far. Nothing changed by more than 2.5 levels: the same screen, no
   read. More than 2 % of the cells changed: a new screen, the whole frame is read. Fewer: a pointer, a typed word
   or a tooltip, and only the rows that changed are read. While the picture keeps changing a read happens at most
   every 0.2 s (`--step`). A still is one read; a page is one read and one per chrome frame.
2. **One read per screen, kept.** The engine is the leak gate's, the fast one first. What it read is kept in
   `out/name_scrub_cache/<take>.json`, keyed by the sha1 of the frame file and the engine. A second run reads
   nothing; another term list reads only frames it has not met. With the fast engine a dark screen is read a
   second time with its colours inverted (`--invert`). Measured on 150 lines of light text on dark grounds, that
   second read added no line with the fast engine and one with the other: it is insurance and no more.
3. **The exact span.** On a line that shows the term, the line is cut at the gaps between glyphs and the engine
   reads narrower and narrower crops of it: the largest left cut that still reads the term is where it starts,
   the smallest right cut is where it ends. Each crop is read in two framings before it counts as "not the term".
   The blur is the ink between those cuts and 3 px each side, never past the gap to the next glyph.
4. **Following.** Each occurrence keeps a small picture of itself and is looked for on every later frame and on
   the frames before the one it was read on. The blur starts when the name scrolls in, moves with it and ends
   when it has left. Half a line that slides under a fixed header stays blurred. A read that missed the name on
   one screen does not let it through while its pixels are still there.
5. **The check.** The blurred line is read again before the entry is written. A term that still reads gets a
   larger box and radius, three times at most, and is reported.

A term that cannot be read again from its own line gets a wider cover (the words it touches) and is counted as
`wide` in the output. Look at those: they blur more than the name.

Camera footage (a clip marked `"broll": true`) is read and scrubbed like product footage, so a listed name on a
real sign is blurred too.

Measured on the build laptop with the fast engine: on 308 rendered lines (seven fonts, 12 to 20 px, four colour
schemes, the term in sentences, identifiers and addresses) the blur starts 0 to 4 px before the first letter and
ends between 1 px inside and 5 px past the last letter on 301 of 304, with 13 crops of about 10 ms a line; none
was left readable. A 32-frame 1080p seq with a scroll and a wandering pointer took 19 s: 5 frames read whole, 9
occurrences followed, 9 entries. A second run took 4 s. The other engine needs 10 to 40 s for a whole frame, so
budget an hour for a five-minute film with it; the method is the same.

The plan and the verify report never hold a term or what the engine read. A term is printed as its first
character and its length (`A… (7)`); `--full-text` prints it on the console only. The cache does hold what the
engine read, so keep `out/` out of anything you share.

## Blur entries for a range of frames (`extract_clips.py`)

```json
{"blur": [704, 293, 34, 19, 7], "frames": [31, 90], "move": [[0, 0], [0, -12], [0, -24]],
 "scrub": {"key": "f557ec7a78"}}
```

`frames` are the numbers in the file names, both ends included: `f_001.jpg` is frame 1, a still is frame 1,
`chrome_0.jpg` is frame 0. `move` is optional: one `[dx, dy]` per frame from the first, added to `x` and `y`; the
last offset holds when the list is shorter than the range. A box that leaves the picture is cut at its edge. An
entry without `frames` is the blur it always was, on every frame: with no ranged entry in `clips.json` the
extracted files are byte for byte what 5.2.6 wrote. `scrub.key` is a fingerprint of the clip's own definition and
of the size of its recording: when the clip is re-cut or recorded again, `--verify` counts its entries as stale
and the next `--apply` drops them. Extract again and run `--apply` once more after that, because the dropped
entries were computed for other frames. The leak gate treats a ranged entry as a declared mask on its own frames
only.

## `name scan`

The row reads the finished film: one frame every 3.5 s (the first at 1.0 s), the first and the last frame of
every footage shot, and the `.srt` beside the film. It fails when a term can be read, and says where:

```
name scan  FAIL  "A… (7)" can be read at 0:42 (first frame of 'orders'), 1:16 -> blur the name where the footage
                 shows it (python tools/name_scrub.py), reword what the film draws, or list a look-alike in
                 qa.json name_scan.allow
```

Three rules decide what counts:

- **The same picture.** A frame keeps the text of a frame already read only when the two are the same picture
  down to a 480 x 270 grey copy (no cell 8 levels apart). Measured on 12 to 16 px text with the fast engine: a
  frame whose name is blurred and the same frame with the name sharp are 2 to 4 levels apart on a 64 x 36 copy
  and 70 to 96 on a 480 x 270 one, while two frames of one held screen are 3 apart. So a blur that ends a few
  frames before its shot does is read, and fails.
- **Captions.** Each cue is read, and each cue together with the next one when the two are less than 1.5 s
  apart: `"A… (7)" runs from caption 12 into caption 13 (0:31)`. Formatting tags are taken out first.
- **The credit line.** The line the build stamps on the end screen (`credit.py`) is the plugin's own. When a
  listed name is part of it (the creator's own name, listed because the recordings show it), that line is not
  counted and the row says so: `the credit line of the end screen holds a listed term and is not counted`. The
  line is recognised by its text, its place and its last seconds; the same words anywhere else fail. A film with
  `"creator_credit": false` has no such line.

It runs when `qa.json` holds `never_on_screen` or a `name_scan` block, or when `film.json` carries
`product_camera`; `"name_scan": false` switches it off. A project with neither passes as `not configured -
skipped` and its film is not opened. With no text engine, or when the frame budget ran out, it passes with a
`warn:` that says how many frames were not read. The report `out/qa/name_scan.json` carries the film's sha256,
no date, and no term in clear.

Cost: a five-minute film is 86 frames for the cadence and two to four per footage shot. Each frame is one seek
into the film and, when its picture is new, one read of about 0.4 s with the fast engine: a minute or two the
first time. What was found is kept under the film's sha256, so a second QA run on the same film reads nothing.
With the other engine (10 to 40 s a frame) a run reads 12 new frames, says so in a `warn:`, and the next run
goes on from there. `python gates/name_scan_gate.py <project> --full-text` prints what was read, on the console
only.

```json
{"name_scan": {"every": 3.5, "allow": [], "shot_edges": true, "captions": true, "max_ocr_frames": 600,
               "backend": "auto"}}
```

## The leak gate

- `"leak": {"backend": "fast"}` uses the fast engine when it is installed and the other one when it is not. A
  film whose `film.json` carries `product_camera` gets `fast` when `qa.json` names no backend. Measured: once the
  fast engine is loaded in a process, the other one no longer imports, and `auto` spends 19 s finding that out.
  `auto` itself, and every project without `product_camera`, are unchanged.
- `"leak": {"film_every": 3.5}` reads one frame of the finished film every 3.5 s with every detector (addresses,
  tokens, the denylist, the account badge), outside the 60-frame budget and for at most `film_budget_s` (600) s.
  Frames without a hit are removed after the scan. Without the key, or with `0` as a new film's `qa.json` has it,
  the film is not opened, as before. The credit
  line of the end screen is left out on these frames by the same rule as in `name scan`, and the `leak ocr` detail
  says so; the older `film_frames` key reads the end screen as it always did.
- The `leak ocr` detail now says what was left out: `read 11 of 58 extracted frames (a seq is sampled)`.

## Worked example (fictional)

The Acme Console film was made for Acme Air. A generic cut is wanted for a trade show.

1. The project is copied to `console-film-generic`. `BRIEF.md` gets `## Never on screen` with one line, `Acme
   Air`. The narration line "Acme Air starts every Monday here" becomes "The operations team starts every Monday
   here" and is voiced again. The title card loses the customer's name.
2. `python extract_clips.py`, then `python tools/name_scrub.py --apply`:
   `orders seq 240 frames 6 read now (0 from the cache), 141 crops 5 followed (4 word, 1 near) -> 7 entries`.
   The `near` finding is the help link "Acme Aid desk". It goes into `name_scan.allow`, and
   `python tools/name_scrub.py --reset orders` followed by `--apply` writes the six entries that are wanted. The
   term is in the brief, so the leak gate looks for it as well; if its `leaks` row reports the help link on a
   frame it sampled, the fragment goes into `leak.allow_patterns` as described above.
3. `python extract_clips.py`, then `python tools/name_scrub.py --verify`: `1 place where a term reads`, frame 131
   of `orders`, a tooltip that shows the workspace name for half a second. `--apply` again adds one entry for
   frames 128 to 143; after the next extract `--verify` is clean.
4. The film is built. QA: `name scan FAIL "A… (7)" is in caption 12 (0:31)`. One narration line was missed. It is
   reworded and voiced, the film is built again, and the row passes: `93 frames of the finished film (one every
   3.5 s, the first and last frame of 9 footage shots) and the captions: none of 1 never-on-screen term
   readable`.

## What this does not see

- A logo, a watermark, a name inside a photograph: pictures, not text.
- Text the engine cannot read: very small, very low in contrast, in a script it does not know. A term written in
  another script is counted in a `warn:`.
- Text set with very wide letter spacing. Measured with the fast engine on 18 px capitals: at 6 px between the
  letters the name is read; at 12 px its two words come back as two separate lines, and neither is the name.
- On the finished film, a name that shows for less than the cadence, between two samples and away from the ends
  of a footage shot. Lower `name_scan.every` for a film with fast cuts.
- The spoken name. The captions are read; the sound is not.
- A clean run lowers the risk. It does not replace watching the film once with the list beside you.

Selftest: `python tools/name_scrub.py --selftest`, `python gates/name_scan_gate.py --selftest`,
`python extract_clips.py --selftest` and `python gates/leak_gate.py --selftest` (synthetic pages and small films in a
temporary folder, read by a test font and its own reader so the result is the same on every machine, and once more
by the real engine when one is installed; 11 to 35 s, 13 to 30 s, up to 2 s and 13 to 30 s on the build laptop,
depending on what else keeps its processors busy).
