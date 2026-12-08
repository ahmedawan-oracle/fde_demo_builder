# Delivery colour - one BT.709 policy for every encode (v5.3)

`tools/colour.py` is the one place that knows how a delivered picture is coded and tagged. Every video encode asks it
for its filter chain and its encoder arguments. `gates/colour_gate.py` checks the result (`colour tags`,
`colour round trip`, `edge columns`), and `scripts/test_colour_policy.py` fails when an encode in the scripts goes
round the helper. Numbers on this page were measured on ffmpeg 8.1.1 with a 640x360 chart unless a line says otherwise.

## The defect this replaces

Through 5.2.6 the first encode kept the screenshots' BT.601 data and only changed the range. A 1920x1080 film came out
tagged `bt470bg` (the SD matrix) with primaries and transfer not tagged at all. A player that reads the tag showed it
right. A player or re-encoder that assumes the HD matrix for an HD picture did not: a full green (0, 255, 0) was shown as
(0, 216, 0), and the worst chart patch was 18.7 delta-E76 from its source. In the 5.2.6 build of the Acme sample film
the accent at 12 s, (236, 101, 95) by its tags, read (248, 114, 92) as HD: 8.6 apart. Read by its own tags the old
chain was still 1.99 from the chart, because its range conversion rounded loosely. The swatch gate decoded through a
tool that honours the tag, so it never saw any of this.

## The policy

| field | value | ffprobe name |
|---|---|---|
| matrix | BT.709 | `color_space=bt709` |
| primaries | BT.709 | `color_primaries=bt709` |
| transfer | BT.709 | `color_transfer=bt709` |
| range | limited | `color_range=tv` |
| pixel format | 8-bit 4:2:0 | `pix_fmt=yuv420p` |

One policy for every film, every export and every working clip. There is no per-shot or per-preset override and no
film.json key: the policy applies to every encode of every film built with the v5.3 scripts, also a film that carries
no v5.3 key, because it corrects a defect. Its id is `bt709-tv/1`; the number goes up when any argument changes. The
build writes the id into the render receipt and into the take record (`out/takes.jsonl`, `colour: {policy,
threads}`), so that a part made under another id is never joined to a new one.

`RENDER_COLOUR=5.2.6` makes `render_frames.js` use the 5.2.6 encoder arguments word for word. It is for a byte
comparison with an older render only: the take record then says `5.2.6`, and `colour tags` fails such a film.

## How an encode asks

```python
if sys.path[:1] != [TOOLS]: sys.path.insert(0, TOOLS)   # TOOLS = the project's tools folder, first on the path
import colour as COL
vf   = COL.vf('jpeg', 1920, 1080)                        # the whole chain: conversion, size, format, tags
args = ['-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc()
```

A script puts the project's `tools` folder first on `sys.path` on the line directly above the import, or loads
`tools/colour.py` by its path (as `gates/colour_gate.py` and `credit.py` do), so that an installed package of the same
name is never taken. The repo test asserts this for every importing file.

`enc()` returns `-pix_fmt yuv420p`, the four tag arguments and `-threads`. The codec, quality and preset stay with the
caller. The chain depends on what the input is:

| input | `head()` returns | why |
|---|---|---|
| `'jpeg'` screenshots piped as JPEG | `colorspace=ispace=bt470bg:irange=pc:space=bt709:range=tv:...:format=yuv420p` | a JPEG holds full-range BT.601 data |
| `'rgb'` PNG frames or raw RGB | `scale=flags=lanczos+accurate_rnd+full_chroma_int:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p` | one scaler call converts |
| `'video'` on the policy | `format=yuv420p` | nothing to convert |
| `'video'` with another matrix or range | `colorspace=ispace=<its matrix>:irange=<its range>:space=bt709:range=tv:...` | an older film, an SD clip |

For a larger graph take the pieces: `head(kind, src=file)` at the start, `scale(w, h)` for every resize in between
(both matrices and both ranges named, accurate rounding), `finish()` at the end (`format=yuv420p` and the four tags on
the frames), `enc()` on the encoder. A shell or Node script gets the same strings from the command line:
`python tools/colour.py head video --src in.mp4`, `scale 1080 1920`, `finish`, `enc`, or all of them as JSON with
`args video --src in.mp4 --json`. `render_frames.js` carries its own copy as one line of data, printed by
`python tools/colour.py twin`; the repo test compares the two.

A picture laid over the film, such as the credit line, takes `overlay_rgba(x, y)`: the filter that converts it with
its alpha kept, and the place to give `overlay=X:Y:format=yuv420`. ffmpeg puts a 4:2:0 overlay on even coordinates:
handed (11, 7) as it is, a 6x4 mark started at (10, 6), and a credit line one pixel off read as missing on a 1280x720
film (glyph correlation 0.28 against 1.00 in place). The helper adds one clear column or row so the picture lands
where it was asked for, and the film under it is not taken through RGB and back.

An untagged file is read the way ffmpeg reads it: BT.601, limited range. When you know better, pass
`tags={'matrix': 'bt709', 'range': 'tv', 'pix_fmt': 'yuv420p'}`. BT.2020, PQ and HLG inputs are refused: that is a
tone-mapping job for the ingest tool, not a matrix change.

Untagged video: camera footage goes through `tools/ingest.py`, which reads 720 lines or more as BT.709 and a
smaller picture as BT.601, and writes a tagged working copy. Every other encode reads untagged input as 5.2.6 read
it (BT.601), so a product recording decodes exactly as before (`broll-ingest-and-grade.md`).

Two limits of the `colorspace` filter shape the chain. It takes even sizes only, so `head('video')` hands out a scaler
call instead for a file with an odd width or height (a 641x361 BT.601 file came out 0.86 from the chart), and JPEG
frames must be even-sized, as the renderer's 1920x1080 frames are. And a filter that paints a colour does not always
follow the frame's matrix: `fade` and `pad` did, while `drawbox` computed its colour with BT.601 arithmetic on a BT.709
picture (a saturated bar came out 6 to 9 delta-E76 off, a near-neutral one under 1). A chain that draws boxes on a
BT.601 source therefore draws first and puts `head()` after the boxes.

## Why it is built this way (measured)

- **Tags must be on the frames.** On this build `-color_primaries` and `-color_trc` on the command line do not reach
  the encoder; it copies them from the first frame. With the arguments alone an RGB source came out
  `bt709/none/none/tv`. `finish()` puts all four on the frames with `setparams`, and the arguments stay for builds that
  read them from the command line.
- **Both matrices are named in the filter.** On this build `-colorspace bt709` makes ffmpeg convert the picture when no
  filter did; a build that only wrote the tag would leave BT.601 data under it. With the conversion in the filter the
  pixels do not depend on which of the two a build does. Other builds were not measured; `colour round trip` is the
  check that runs on the machine in use.
- **The matrix change of JPEG frames is not done by the scaler.** The scaler goes through RGB and resamples the chroma
  twice. On a 1920x1080 card of small coloured text and 1 and 2 px lines (JPEG quality 96, crf 17, read by its tags) the
  mean error against the source picture was 2.07 levels with the 5.2.6 chain, 1.70 with the `colorspace` filter and
  1.81 through the scaler, at 33.5, 33.5 and 32.0 dB PSNR. Flat colours were equally accurate either way.
- **`scale()` to the size a picture already has changes nothing.** The frame hashes are identical with and without it,
  so the first encode keeps its 1920x1080 guard.
- **Stream copies keep the tags.** The mux, the concat of render parts and the silent booth loop need no change. In an
  mp4 the tags are in the bitstream and in the container (`colr`).

## Encoder threads

libx264 writes different bytes for a different thread count: 1, 2, 4, 6, 8, 12, 16 and automatic gave eight different
files from one 1080p source, and each count gave the same file twice. The count is pinned at 4. On a 12-thread laptop
one 1080p encode at preset medium peaked at 461 MB with 4 threads, 547 MB with 8 and 737 MB on automatic, and took
1.7 s, 1.5 s and 1.0 s for 90 frames. Three render workers encode at once, so the pin saves about 0.8 GB during a render
whose pace is set by the browser. `FILM_ENCODE_THREADS=8` changes the count for one machine; the bytes change with it,
and `receipt()` records the number.

## The gates

| row | passes when | fails with |
|---|---|---|
| `colour tags` | the film and every export read `bt709/bt709/bt709/tv` | the file and each field that differs |
| `colour round trip` | the chart through each encoder setting is within delta-E76 2 of its source read by the tags and read as HD, and the two readings are within 1 | the setting and the worst patch |
| `edge columns` | the last 8 columns and rows carry picture on some sampled frame, or sit beside a dark neighbour | the file, its size and the two luma values |

- The three rows run in the picture profile (`python qa_film.py --profile picture`) and in the full one.
- **A film rendered before the policy keeps its verdict.** The test is the take ledger: when the film is off the
  policy and no take in `out/takes.jsonl` carries `colour.policy`, `colour tags` passes with what it read and
  `warn: rendered before the v5.3 colour policy - rebuild once to correct the tags`, and the exports made from that
  film are covered by the same warning. `colour round trip` and `edge columns` list what they found and end
  `warn: rendered before the v5.3 colour policy - rebuild once; what is still found then fails`. A file that cannot
  be read, and a renderer part that `qa.json` asks for and that cannot run, fail on any film.
- **A film rendered under the policy fails as the table says.** Every v5.3 build records the policy in its take, so
  from the first rebuild on a wrong tag fails. So does a film rendered with `RENDER_COLOUR=5.2.6`, and an export that
  is off the policy beside a film that is on it.
- **Without the colour tool.** When `tools/colour.py` is not beside `gates/` (a project that took the new `gates/`
  and not the new `tools/`), nothing can be read. Beside a film rendered before the policy each of the three rows
  passes with
  `warn: not judged - tools/colour.py is not beside gates/ (copy the tools folder of the plugin into the project)`.
  With no film, or once a take records the policy, each row fails with that reason.
- An HD picture (720 lines or more) with the SD matrix is named as such whatever its other tags say. The cure is a
  rebuild from frames. Writing new tags onto the old picture is not a fix: such a file passed the tag check and was
  18.7 off in both readings.
- `colour round trip` tests the ffmpeg on the machine with the helper's arguments and does not read the film. It takes
  3 to 5 s. Measured: JPEG frames 0.62, RGB frames 0.68, a coded film again 0.62, the same resized 0.62, a film with
  the SD matrix brought onto the policy 0.84; the two readings 0.00 apart in every case. The chart has twelve saturated
  patches, the default skin's accent and a skin tone among them, and four neutrals. With `"colour": {"renderer": true}`
  in qa.json, or `--with-renderer`, the chart also goes through `render_frames.js`.
- `edge columns` looks at five frames (5, 25, 50, 75 and 95 percent). A strip fails only when it is uniformly black on
  every frame whose neighbour carries picture. A scaler defect is in every frame of an encode, so the frames near the
  two ends cannot hide one; they clear a film whose middle frames share one screen with a black gutter. Widths of 1000,
  1080 and 1112 through `scale()` came out clean on this build; a card with eight black columns is flagged; a pillar bar
  wider than the strip, a dark navy plate and a black film are not.
- Exports are the files listed in `<film>_exports.json`, the stable preset copies beside the film
  (`<film>_linkedin.mp4`, `<film>_booth_loop_silent.mp4` and the other presets; a dated copy is left alone), the
  cut-downs on record in `out/cuts/<name>/cut.json`, built `variants` outputs, and the globs in
  `"colour": {"also": [...]}`. A variant that names no `output` is looked for where the build writes it,
  `out/<name>_<lang>.mp4`, on the source film's run; on a `qa_film.py --variant` run the film under test is the
  variant itself. A glob that matches nothing fails. A GIF is checked for edges only.
- Any other `<film>_<name>` video beside the film is looked at and never failed. An earlier version kept to compare
  with, such as `Acme_Monday_Film_v3.mp4` built on 5.2.6, gives `colour tags` a pass with a `warn:` that names it.
  Name the file in `"also"` to have it judged.

## The first 100 ms of sound

`COL.lead_in(film, master)` compares the first 100 ms of the delivered sound with the master it was encoded from and
allows 0.5 dB; `python tools/colour.py leadin <film> <master.wav>` prints it. It is a tool function: no QA row runs
it in v5.3. Both are read at 32 kHz, so the level is taken below 16 kHz: the encoder drops what lies above its band
limit, which took 1.0 dB off an opening of white noise at 192k (0.5 dB at 256k) when measured at 48 kHz, and takes
0.2 dB (0.1 dB) off it at 32 kHz. On this build the AAC
encoder needs no help: a tone from the first sample came out -0.01 dB, a chord -0.04 dB, a drum hit on sample 0
+0.03 dB. A silent lead-in in front of the encoder (`-af adelay=2048S:all=1,asetpts=PTS-2048/SR/TB`, with `-t`
lengthened by 2048/48000 s so the tail is kept) stays on the sample and changes none of these numbers, so no encode
uses it. It is the remedy to try if the check ever fails on another build; it relies on the player honouring the audio
edit list, as the encoder's own priming already does.

## One-time change of baseline

A film built on 5.3 differs in bytes from the same film built on 5.2.6, in the picture data and in the tags. Read by
their tags the two are 42 dB apart on the 1080p card above (a mean of 1.1 levels, the looser rounding of the old range
conversion). Take each of these again once: the previous render that the identity gate compares with, any
kept take that a new range would be joined to, and exports made before the change. A part rendered under the old
arguments must not be reused: `COL.check(COL.probe(file))` says whether a file is on the policy, and
`python build_film.py --skip-render` on a picture rendered before the policy stops with one line: `REFUSING:
out/seg_<name>.mp4 was rendered before the colour policy (...). Render it again: drop --skip-render.` A film that is
not rebuilt keeps its QA verdict, with the warnings described under "The gates"; one rebuild corrects its tags. A
range render (`tools/span.py`) refuses to patch a take that records no policy (`span-render-and-review-sheets.md`).
The 4:2:0 chroma samples stay where the JPEG put them, as before; chroma siting is not part of the policy. A
`format=gray` probe still
reads the BT.601 luma of the picture, because ffmpeg goes through RGB to make it: the #05161C plate read 16 on a 5.3
film and 17 on a 5.2.6 one, the #F4F1EA paper 240 and 241, a full red 76 on both. The plate checks that compare such
a probe with a BT.601 luma keep their numbers.

## Worked example

The fictional Acme Monday film, built on 5.2.6 and probed:

```
$ python tools/colour.py probe out/Acme_Monday_Film.mp4
  FAIL  out/Acme_Monday_Film.mp4
        bt470bg/none/none/tv yuv420p 1920x1080 - SD matrix (bt470bg) on a 1080-line picture; primaries not tagged; transfer not tagged
```

The same film built on 5.3 (its file is now `out/Acme_Monday_Film_DRAFT_v1.mp4`, and it has no export):

```
$ python tools/colour.py probe out/Acme_Monday_Film_DRAFT_v1.mp4
  ok    out/Acme_Monday_Film_DRAFT_v1.mp4
        bt709/bt709/bt709/tv yuv420p 1920x1080
policy bt709/bt709/bt709/tv  (bt709-tv/1)
$ python gates/colour_gate.py .
  colour tags        PASS  1 file read bt709/bt709/bt709/tv (the film)
  colour round trip  PASS  5 encoder settings within 2 of the source in both readings and 1 of each other (worst 0.84); ...
  edge columns       PASS  1 file: no dead strip in the last 8 columns and rows on 5 frames
```

Watch the film once in the players it is meant for: the transfer tag is read differently by some of them, and a
measurement on one machine does not settle that.

Selftest: `python tools/colour.py --selftest` (the strings, the round trip, an odd-sized film, the 5.2.6 arguments and a
re-tagged film as failing fixtures, stream copies, the thread pin, edge strips at three widths, a rotated file, the
lead-in check; 10 s to about a minute, depending on the load) and `python gates/colour_gate.py --selftest` (films
and exports on and off the policy, an earlier version beside the film, a cut-down on record, dead strips, a missing
film; 10 s to about two minutes).
Repo check: `python scripts/test_colour_policy.py` (`--list` prints every video encode and whether it is wired; it also
flags a matrix conversion written out by hand in an ffmpeg call).
