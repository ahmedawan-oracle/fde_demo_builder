# Pilot — judge two variants as a cut (v5.1)

A look, a skin or a choreography is never decided on a still. What decides it is how three or four shots cut
together: the rhythm, whether the seam reads, how the type sits on the footage. `tools/pilot.py` renders the same
shots from two scene variants, cuts each set into a sequence and stacks the two on one clock.

```
python tools/pilot.py scenes/film.html scenes/film_b.html --shots 3-6 --labels harbor,cobalt
python tools/pilot.py scenes/film.html "scenes/film.html?nocap" --windows "13.6-21.8,21.8-26.5"
python tools/pilot.py --from-renders out/a.mp4 out/b.mp4 --shots 3-6          # two existing films, ffmpeg only
```

- **A and B** are scene files, or the same scene with a query that the scene reads (`?nocap`: the film without
  its burned-in captions). The scene reads no `?skin=` query, so a second skin is a second scene file: `python
  tools/skin_apply.py skins/cobalt.json --out scenes/skin_data_b.js --no-design` writes its loader, and a copy of
  the scene (`scenes/film_b.html`) includes that file. `--shots` are 1-based indices into
  `out/timeline.json shots[]`, `--windows` explicit spans. Both variants are rendered through `render_frames.js` to
  the end of the last window, so the frame times are shared.
- **The cut.** Each variant's windows are trimmed and joined in order with the film clock burned in (seconds of the
  original film, so "B wins at 15.2" names the same instant in both).
- **The stack.** A above, B below, each at 960×540, labelled → `out/pilot.mp4` (960×1080 — reads on a phone) with
  `out/pilot_sheet.jpg` (one tile per second, A row over B row) and `out/pilot.json` (windows, frames, length).
- **The decision** is written where decisions live: `STORYBOARD.md ## Decisions` — which variant, and why, in one
  line. Price the pipeline, not the clip: both variants paid the same render and are read in the same minute.
- **Colour (v5.3).** Both the cut and the stack are encoded through the delivery colour policy (`tools/colour.py`):
  each input is first brought onto it, and the output is BT.709, limited range, tagged. So `--from-renders` can
  stack a film rendered on 5.2.6 against one rendered on 5.3 and the two are read in one colour space; what
  differs is then the picture, not its tags (`delivery-colour.md`).
- **A pilot is review material.** `out/pilot.mp4` carries a burned-in clock and is not stamped with the credit:
  it is not a deliverable. To look at one changed stretch of one film, render a span instead (`python tools/span.py render
  --beat NN`, `deterministic-render.md`); the pilot is for choosing between two variants.
- **On a locked film** (film.json `"product_camera": "locked"`) the two variants differ in look, skin, joins,
  highlights or wording, never in a camera move on a product screen: both show the recorded screen whole at
  scale 1 (`product-camera.md`).

Selftest: `python tools/pilot.py --selftest` — two synthetic films (cool and warm) through `--from-renders`, two
windows, 105 frames at 960×1080, A on top, the sheet and the record written. Without ffmpeg or ffprobe on the PATH
it checks the parsing of shot ranges and windows and passes with a note. Rendering A and B needs Chrome.
