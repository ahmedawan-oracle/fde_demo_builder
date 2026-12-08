# Framing & zoom

This page is the v1 flow: one recording, `demo_config.py` and `build.py`. That flow has no camera policy. A film
built with `scripts/film` takes its framing from `film.json` `"product_camera"`, and a new film is `locked`: every
recorded screen is shown whole at scale 1 and does not move (`product-camera.md`). The default below, original
framing, is the same idea; the push-in further down is the v1 flow's option only.

## Default: original framing (1:1)
Keep each screen at its **native scale**. Don't crop-and-scale-to-fill — it changes the look reviewers
expect from the recording, and it can trim content off the sides. Instead, remove only the browser chrome
by **covering it with a color-matched bar** (see `privacy-scrubbing.md`), leaving the app exactly as
recorded inside a 1920×1080 frame.

Why not crop+scale to fill the frame? Because it (a) zooms ~10% and shifts the composition, (b) trims the
left nav or right margin, and (c) makes the body clips look different from the animated bookends. A viewer
comparing to the live product notices. Only crop when explicitly asked.

## Zoom for readability (not reframing; v1 flow only)
When an answer is dense (small table text, many numbers), the v1 flow can add a gentle **push-in** so viewers can
read it, without permanently reframing. It is off unless a beat asks for it (`zoom=None`). In `demo_config.py`:
```python
dict(id="answer", zoom=(0.42, 0.44), ...)   # (fx, fy) focus fraction, 0..1
```
`build.py` implements it as a `zoompan` that holds 1.0 for ~1.5 s, then ramps to ~1.10 focused on
`(fx, fy)`, then holds. Effects:
- `fx` = horizontal focus (0 left, 1 right). Left-of-center answers ≈ 0.40–0.45; centered ≈ 0.5; Agent/chat
  panels that sit right-of-a-rail ≈ 0.55–0.6.
- `fy` = vertical focus. Answers near the top ≈ 0.40–0.45.

Keep the ramp subtle (≤1.10) so it reads as emphasis, not motion sickness. Combine with a `freeze` so the
zoom finishes on the held final answer. The push has a destination, the answer, and stays there; it never zooms
back out.

## When to zoom vs. not
- **Zoom (v1 flow):** dense answers, tables, key numbers the VO calls out.
- **No zoom:** setup screens, scrolling views (a zoom fighting a scroll is busy), and anything already
  legible at native scale.

## The same problem on a locked film
A film with `"product_camera": "locked"` does not push in, however small the text. What it does instead
(`product-camera.md`):

- **Record it larger.** A product laid out at 1600 x 900 CSS px and captured at 1920 x 1080 shows its type 20 %
  larger with no camera move.
- **Mark it.** A marker over the figure's own text, drawn from the word that names it (`kind: 'mark'`); the page's
  own scroll brings the row into view (`FOOT.withScroll`).
- **Restate it.** A quiet label on a blank area of the screen repeats the figure at a readable size
  (`capability-labels.md`). The `claim legible` row warns when a spoken figure is under 28 px at 1080p.
- **Ask for one push.** `allow_push: '<reason>'` on the shot, at most two shots per film, when the owner asks to see
  something closer.

## Aspect / letterboxing
The chrome-cover-bar approach keeps the full 1920×1080 with no letterbox. If you must crop and end up with
a non-16:9 region, scale to fit and pad to 1920×1080 with a color close to the app background rather than
pure black, so it doesn't look like a broken export.
