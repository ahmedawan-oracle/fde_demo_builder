# Captions and graphic overlays (v5)

Burned-in captions and overlays for the v3/v4 film: `lib/captions.js` (CAP), `lib/overlays.js` (OVL),
`tools/captions_srt.py`, `gates/overlay_gate.py`, `templates/captions.example.json`. Everything is a pure
function of the narration clock `t`; nothing here grades the footage. Examples are fictional (Acme).

## Doctrine

- **Three fates for a spoken phrase.** *Drop* (not shown — fillers in a real-audio segment, or a phase whose
  words are already the title card), *rail* (the verbatim lower-third lane, the default: scripted TTS has
  no fillers, so the lane is 100 % verbatim), *embed* (the phrase becomes the picture: big, centred, one at
  a time — the title beat, or the sentence of the close that says what changed). Set the default with `mode`,
  per phase with `phases`, per word with `overrides[].drop`. The lane shows the narration; how the narration is
  written is in `narration-writing.md`.
- **Overlay, not a reserved band.** Captions and cards are composited on the finished frame in screen space
  (outside `#camera`, so a camera move can never move them off safe). Compose the picture on the true centre
  (y = H/2); keep only critical small text out of the bottom ~80 px centre span. The one real keep-out is the
  credit footer (bottom ~120/1080 of the frame, last 4 s; the credit is on unless `film.json` sets
  `"creator_credit": false`): the lane hides itself there.
- **Legibility is glyph-local.** Soft dark shadow (0 3px 14px rgba(0,0,0,.65)) or a 30–40 % scrim / gradient
  pill sized to the text box; a hard white box is the last resort; never a frame-wide bar, never a grade.
- **Subject reads first.** The product UI the voice is naming is the subject: never put a caption, callout or
  hero over readable product text (text-on-text); restate a figure that is on screen, never introduce one
  (every callout value goes in `claims.json`).
- **A caption on a product screen lies on a blank part of it, or is left out (v5.3).** The lane is an overlay like
  any other there. A rail caption of two lines lies in the middle four fifths of the width, between 75 % and 90 %
  of the height, unless the lane is lifted. Where that would cover the product's own text, place the scroll stops
  so that blank page lies under the lane, or drop the burned-in caption for that phase (`"<phase>": "drop"`). A
  phase whose words the screen itself spells out (a title card, a question typed into the product, an answer card
  the voice reads) is `drop` as well. No QA row reads this in 5.3: `overlay on blank` measures plates only. A
  dropped phase is in no caption file the build writes: the .srt, .vtt and .ass hold the groups the lane shows, and
  `caption timing` compares the film's .srt with the lane.
  `python tools/captions_srt.py out/caption_groups.json out/<film>.all.srt --vtt out/<film>.all.vtt --all`
  (`tools/captions_ass.py` takes the same flag) writes every group; give such a file another name than the film's
  own. Keep one line on the rail: a caption file in which every phase is dropped gives an .srt with no cue, and the
  QA row `captions` fails on it.
- **One family, two weights, one accent hue.** Display tracking −0.015…−0.035 em, body +0.005…+0.015 em;
  body cap height 3.5–5 % of frame height (40–55 px at 1080), emphasis 70–100 px; never italic for emphasis
  (only a literal quotation). Animate transform / opacity / clip-path only — never letter-spacing, size,
  weight or blur on word spans. The lane's and the overlays' own timings are the tokens listed below, unchanged
  in 5.3. They were set before the 5.3 exit rule and do not all meet it: the lower third card leaves in 64 % of
  the time it takes to arrive, and the anchor rail takes longer to leave (0.15 s) than to arrive (0.12 s). Motion
  you author yourself follows the 5.3 rule: an exit is 40 to 50 percent shorter than its entrance
  (`motion-doctrine.md` Part 5). Never fade a caption out during speech. An overlay that has arrived stays put
  until it leaves.
- **Emphasis ladder per film:** 70 % plain, 20 % slight lift (colour *or* weight), 8 % full emphasis, 2 % climax;
  em words on ≤ ~30 % of groups, never two adjacent. A rhythm break every ~30 s.

## Style presets (`CAP.STYLES`, tokens at 1080p, scaled by stage height)

| style | use when | face / size / weight | treatment | motion |
|---|---|---|---|---|
| `anchor` | default verbatim rail; pick when unsure | Segoe UI 0.045·h, 600 (em 700) | shadow .65 | in 0.12 s y4, out 0.15 s y6 |
| `broadcast` | busy footage, broadcast-length lines (34 characters) | 0.045·h, 600 | 40 % gradient pill | 200 ms up / 150 ms down |
| `documentary` | trust beat, gravitas; bottom-left block at 10 % | 0.045·h, 500/700, bone #F5EFE6 | shadow, no accent | none; held 0.5 s past the last word |
| `keynote` | title / thesis beat (embed fate) | 0.16·h, 800, uppercase, −0.045 em | none | wipe-x 0.4 s expo-out, exit 0.3 s |
| `ink` | bright product screens (lane luma > 150) | near-black #111418, 600 | light pill .92 | 0.12 s fade, no float |
| `conference` | persona lines: role 400 / line 700 card | 0.042·h, 700 on charcoal | pill .72 | 0.4 s swipe once, then static |
| `typewriter` | the product's own voice | Consolas 0.040·h, 500 | 40 % gradient band | 33 chars/s, 600 ms cursor blink |
| `clipwipe` | openers / chapter lines | 0.05·h, 300 → 700 on line 2 | shadow | per-word clip wipe 0.25 s |
| `karaoke` (v5) | a hero question or a quoted answer that no screen spells out (≤ 2 phases per film) | Segoe UI 0.045·h, 600 → 700 cross-fade, accent #E8C874 | shadow .65 | spoken word: attack 0.12 s, pulse 1.06, rest 0.82 / future 0.55 — no reflow |
| `kinetic` (v5) | recreated lines, chapter cards | 0.05·h, 700, accent #E56B5E | shadow .6 | word waterfall 0.06 s × 0.84ⁱ ≤ 0.3 s, lead 0.3 s, block exit 0.18 s |

Forbidden in this register (`CAP.FORBIDDEN`): highlight sweeps, neon, glitch, kinetic slams, particle
bursts, emoji pops, gradient fills, matrix decodes. Fonts are local Windows/mac families only — never a
web-font URL (offline booth builds, determinism).

## Grouping and timing (`CAP.group`, identical in node and the browser)

Word end = `min(next.t − 0.03, t + 0.35)`, the window rule. It applies whether or not the timing carries the
engine's own word length `d`, which the 5.3 generator writes for both providers, so a film that is voiced again
keeps its caption timing. `"grouping": {"wordEnds": "engine"}` in `captions.json` (v5.3) uses `d` instead; a word
then still ends no later than 0.03 s before the next word starts. Under either setting a word lasts at least
0.04 s. Cut a new group at a pause ≥ 0.35 s
(our breath gaps come from `pause`/`pad`), a sentence terminator, a comma followed by ≥ 0.25 s, or when
the style's cap is reached (anchor 6 words / 42 chars × 2 lines; keynote 5 / 22) or 2.5 s elapsed. Never
cross a phase (a phase = one voice). Hard shape: ≥ 2 words (singles merge into a neighbour), ≥ 0.5 s on
screen, one group at a time, ≤ 2 lines, no dangling 1-word second line (balanced break).
Windows: `in = first.start − 0.08`, `out = min(next.in − 0.05, last.end + 0.6)`, always ≥ `last.end`;
fades are clamped to the air around the words so the lane hard-cuts rather than fading during speech.
`density: true` lowers the cap to 2 / 3 / 4 words at > 3.5 / > 2.5 words per second (1 s window).
Active-word envelope (`CAP.env`): linear attack 0.12 s → sustain to the word end → release 0.3 s to rest
0.55; drives colour dim→ink and an optional scale ≤ 1.10 (rail default 0).

## Files and build steps

```
scenes/captions.json              copy of templates/captions.example.json — style, mode, phases, overrides, grouping
node scenes/lib/captions.js scenes/timing_film_data.js scenes/captions.json \
     --out out/caption_groups.json --js scenes/captions_data.js [--luma out/caption_luma.json]
python tools/captions_srt.py out/caption_groups.json out/<film>.srt --vtt out/<film>.vtt
python tools/captions_ass.py out/caption_groups.json --out out/<film>.ass --srt out/<film>.srt --vtt out/<film>.vtt   # v5: + .ass with per-word tags
python tools/chapters.py STORYBOARD.md --seams seams.json --phases vo/film_phases.json --out out               # v5: chapters on cuts
python gates/overlay_gate.py --probe scenes/film.html        # per-phase lane luma -> out/caption_luma.json
```
Run the export before `render_frames.js` (the scene loads `captions_data.js`) and the SRT step after it,
in place of the per-phase SRT. Feed the probe back (`--luma`) and the lane picks ink per phase with
hysteresis: luma > 150 → dark ink + light pill; < 60 → bare light text; between → light + scrim 0.45.

`build_film.py` runs the probe itself when film.json names a luma file (`captions.luma`, normally
`out/caption_luma.json`, the one file the probe writes): once when the file is not there yet, and since v5.3
again, before the render, when a phase that draws burned-in captions (a phase that is not `drop`, in a film that
burns its captions) has no entry in it, for example a phase added after the last probe. It prints one line that
names those phases. A file with an entry for every such phase is left alone, and a build with `--skip-render`
never probes. The probe looks at the middle of each caption: a phase whose captions are not on screen there (they
lie in the lane's credit window, or a hero line has taken their words) gets no entry. The build notes such a phase
in `out/caption_probe_<name>.json` and asks the probe about it again only when its captions move. A luma file kept
under another name is the author's own: the build reads it as it is and does not probe for it again.

Add `scenes/captions.json` to `qa.json → authored` so display substitutions pass hygiene / over-claims.

### Scene wiring (screen space, outside `#camera`)

```html
<div id="ovl"></div><div id="cap"></div>          <!-- z above footage, below #black -->
<script src="lib/captions.js"></script><script src="lib/overlays.js"></script><script src="captions_data.js"></script>
<script>
const lane = CAP.build(TX, Object.assign({ end: END + 3.6 }, window.CAPTIONS || {}));   // end = the film's length: the narration + the 3.6 s tail of build_film.py
function frame(t) { …
  const lt = OVL.lowerThird($('#ovl'), t, { id:'lt-nb', t0: P.nb + 0.2, dur: 4.8, label:'THE ANALYST',
                              text:'She builds the weekly delivery report.', variant:'auto', phase:'nb' });
  const co = OVL.callout($('#ovl'), t, { id:'co-late', t0: wt('nb','counts') - 0.2, dur: 3.6, zone:'lower-right',
                              kicker:'LATE ORDERS', value:{ from:0, to:412, dec:0 }, detail:'last week · 3 regions over target', style:'swiss' });
  OVL.hero($('#ovl'), t, { id:'h-gov', t0: wt('close','governed') - 0.08, dur: 2.0, text:'governed', style:'keynote' });
  lane.draw($('#cap'), t, { avoid: [lt.rect, co.rect] });      // lane bottom = overlay top − 24 px when they collide
  // lt and co sit over the notebook shot here. On a product or boardroom film, label a product shot with OVL.plate on a blank area.
}
</script>
```

The shipped sample draws none of these three and declares no plate, so its lane is never lifted. Known limit,
older than 5.3: a lane that is lifted, by `avoid` or by `lift`, can be captured with a difference of up to three
levels on a few dozen pixels of one frame, just after a word changes state, from one render to the next. In the
repeat builds that showed it the encoded film had the same bytes each time, while the capture hashes that every
render records (`out/seg_<name>.frames.json`) differed on those frames.

## Overlay components (`OVL`, tokens at 1080p)

- **Lower third** `OVL.lowerThird(host, t, {id, t0, dur:4.8, label, text, variant:'card'|'cardless'|'dark'|'auto', accent, side, phase})`.
  Anchor left 120–130 / bottom 110–120 px. Card: clip-path inset(0 100% 0 0)→0 over 0.55 s power3-out at
  +0.10, accent tab scaleY 0.45 s at +0.28, line y22→0 0.5 s at +0.34, label at +0.44; exit y+18 + fade
  0.35 s power2-in. Cardless: line y28→0 0.55 s at +0.10, 6 px rule scaleX 0.5 s power4-out at +0.30, label
  y16→0 at +0.46; exit label 0.3 s, rule retracts 0.3 s, line lifts −16 px 0.32 s; text-shadow 0 2px 22px
  rgba(0,0,0,.45). Rule: cardless over clean footage, charcoal `#16181d` card over bright or busy footage —
  `variant:'auto'` decides from the probed luma. Cards follow the design tokens: radius ≤ 4, no drop shadow, and
  no accent stripe unless asked (`tab:false` is the house default — the sample's craft review found the 12 px
  stripe, 14 px radius and shadow all banned by `design.md`); the line starts with the wipe so the plate is
  never empty. Label ≥ 16 stage px. Give it ≥ 4.8 s so the exit plays, or 2 s for a short hand-off when one voice
  must own the hero line. Labels are roles ("THE ANALYST"), never names; quote the copy
  verbatim. The line under the role says what the person does, in plain words; it is not a place for a slogan.
- **Callout / stat card** `OVL.callout(host, t, {id, t0, dur, zone:'lower-right'|'lower-left'|'side-panel'|'glass', kicker, value:{from,to,dec,prefix,suffix}, detail, style:'swiss'|'minimal'|'terminal'|'glass'})`.
  Card fade 0.4 s power2-out + y12; kicker +0.05 (16 px 600 uppercase tracking 0.28 em); odometer
  `G.odo(from,to,t,t0+0.3,0.7,dec)` at 60 px 800; rule grow-x 0.5 s power3-out at +0.65; detail 26 px at
  +1.05; exit 0.35 s power2-in. Glass = solid rgba(15,16,22,.82) + radius 18 (no backdrop blur: first-frame
  decode differences between workers). Zones: lower band, right 42 % panel, 660×540 at (48,460).
- **Pull-quote** `OVL.quote(host, t, {id, t0, dur, kicker, lines, attribution, style:'editorial'|'minimal', zone})` —
  cream #f1e8d5 / ink #0e1018 / coral block, Georgia italic (literal quotation); kicker → words (step 0.1 s,
  fade 0.3 s) → rule → attribution. Quotes are verbatim from the narration or the screen.
- **Hairline / PiP frame** `OVL.hairline(host, rect, {accent})`, `OVL.pip(t, spec)` → geometry for the real
  screen shrinking to 460×258 at (1432,28) or 400×300 at (1480,760) over 0.6 s power2-inOut,
  `OVL.pipFrame(host, t, spec)` draws the pill ring (0 0 0 4px rgba(255,255,255,.7) + 5px rgba(0,0,0,.18),
  radius 14, shadow 0 24px 60px −20px) and the double-stroke viewfinder with 24 px corner ticks. Mark the
  transition `seam:true`; never during a typed or scroll beat; never a frame over full-bleed video. Not on a
  locked film (`"product_camera": "locked"`): the PiP scales and moves the recorded screen, and `camera locked`
  reads the camera samples of the shots, so it does not see a rect that the scene applies (`product-camera.md`).
- **Hero word** `OVL.hero(host, t, {id, t0, dur:2.4, text, style:'keynote'|'ink'|'documentary', apex, dim:0.12})`.
  ≤ 1 per beat, never two co-visible, ≥ 0.6 s air, ≤ `hero_max_per_film` (2), one apex per film. Size fits
  0.9·W from 0.22·h down to the 0.18·h floor (widen the box, never go smaller); apex tracks a short word up to
  +0.32 em toward 93 % of the usable width. Wipe-up 0.6 s power4-out, dwell ≥ 1 s, exit 0.45 s power2-in to
  opacity 0, a local 10–15 % plate under the word only. **Yield rule:** the lane dims to 0.55 from t0 − 0.2 s
  to t1 + 0.9 s and hides the promoted word's own group. Pick the payoff, not the topic; a promoted figure
  must be in `claims.json`; `ink` style over bright screens. The lane compares the words of a yield, and the
  `word` of an `overrides` row, by ASCII letters and digits, as on 5.2.6. In a script written with spaces, a word
  with no ASCII letter or digit therefore matches the first such token of its phase (the n-th with `n`), and a
  yield on such a word hides every group in its window that holds one (`second-language.md`, Limits).
- **Plate** (v5.3) `OVL.plate(host, t, {id, t0, dur, kicker, text, anchor:'auto'|[x,y,w,h]|[x,y], maxw, style:'plate'|'tag'})`:
  a quiet capability label on a part of the frame that holds no product pixels. Kicker 24 px capitals, one line
  30 px (27 px floor); neither wraps. Opacity only, in 0.35 s, out 0.30 s; it ends before a seam or a dissolve
  opens. `anchor: 'auto'` takes the rectangle that `python tools/blank_areas.py <film or clip> --id <id> --write`
  recorded. `style: 'tag'` is one line in a bordered box for a data tag that stays up for a whole beat. On a
  product shot use a plate in place of a lower third or a callout: those two sit at fixed anchors, and
  `overlay on blank` measures plates only, so no row checks what they cover. Whether a film carries a data tag at
  all is the brief's `labels` decision. See `capability-labels.md`.

## Gates (`gates/overlay_gate.py`, measured by one puppeteer pass + a captions-off pass, + a plates-off pass when the scene has plates)

| gate | fails when |
|---|---|
| `overlays safe` | lane/hero outside title-safe (80 %, `overlay_safe_box`); lower third/callout/quote outside action-safe (90 %, `overlay_action_box`); any text > 8 px off-canvas (≤ 8 px warns); two visible overlays intersect; anything in the credit footer in the last 4 s. `data-ov-bleed="1"` opts a deliberate edge-kiss out. A plate is not held to the action-safe box (`overlay on blank` holds it to 16 px from the frame edge). |
| `caption shape` | > `caption_max_words` (6; keynote 5), > 2 lines, line > `caption_max_chars_per_line` (42) or wider than 92 % of the box with the real TTF, < 0.5 s on screen, two groups co-visible. Warns on median cadence < 1.5 s (the median of the groups the lane shows, so a film that drops phases is judged on what is left) and dangling 1-word lines. v5.3: a phrase cue (a script written without spaces between words) is one phrase shown whole; its line is held to the character limit in display cells, a full-width character counting as two (`second-language.md`). |
| `caption timing` | a word drifts > 80 ms from WORDS, a window does not envelop its words, SRT cues ≠ shown groups (count + 20 ms). |
| `caption contrast` | WCAG ratio (ink vs. real composited pixels under the glyphs, scrim composited) < 4.5, or < 3.0 for text ≥ 0.04·h at weight ≥ 600; light ink over a p95 luma > 180 (washout). Writes `out/caption_luma.json`. |
| `hero scarcity` | > `hero_max_per_film` heroes, two co-visible, < 0.6 s air. |
| `overlay on blank` (v5.3) | a plate covers ink (more than 0.1 % of the picture under it, with plates and captions hidden, in any frame read over its window; nothing is read inside a seam or dissolve window); a plate is up while a footage shot's camera moves or inside a seam or dissolve window; it is closer than 16 px to the frame edge; it does not fit its rectangle; it is never shown. A tag is exempt from the camera and join checks. A plate up for under 2 s warns. Skipped when the scene draws no plate. |

Sampling: a 0.5 s grid (`overlay_grid`) + every cut + 0.4 s + every caption mid-point; ~10 s per 40 s of film.
Everything is in `out/overlays.json` / `out/qa/capbg/` for inspection; the picture under each plate is in
`out/qa/platebg/`.

## Reviewer checklist (give the fresh-eyes reviewer only stills at caption mid-points + this list)

Five failures, any one blocks: **washout** (light text on a bright band), **text-on-text** (overlay over
product text), **reading order** (eye goes to the card before the UI the voice names), **hero presence**
(the promoted word is timid or two are up), **balance** (lane and lower third stacked on one side).
Five positives, pass ≥ 4: poster test (one still sells the beat), timid test (type has mass), one-glance
hierarchy at thumbnail size, scene handshake (≥ 2 of: accent from the UI, ink matches the band, card
aligns to the UI grid), dead-air audit (no caption lingering over a deliberate ≥ 1.5 s silence).

## Worked example (fictional Acme, `templates/captions.example.json`)

Phases hook → today → title → nb → ask → answer → close. The lane shows one line, `today` ("Today an analyst works
it out by hand, and the answer comes a day later."), on the default `anchor` rail: it is the one line of the film
that no screen spells out and that has blank ground under it, the dark ground below the opening card. Every other
phase is `drop`: `hook` because the opening card types the question while the narrator says it, `title` and
`close` because each card prints the point of its line, `nb` because the notebook fills its band and scrolls under
the lane, `ask` because the typed question is its own caption, and `answer` because the answer card shows the
sentence the voice reads. Of the 25 groups 3 are shown and 22 dropped, so the film's .srt has 3 cues (6.84 to
11.51 s); `--all` writes all 25 into a file of another name. The storyboard leaves one question open for that
reason: a booth may play without sound, and the analyst's line over the notebook is in no caption file the build
writes.

`"commaGap": 0.3` (the default is 0.25) keeps the line in three captions of 6, 6 and 3 words: its comma is
followed by a pause of 0.26 s, and at the default the lane cut there, one caption stood 0.67 s and `caption shape`
warned of a median under 1.5 s. The `display` overrides give the captions the commas and full stops the word tokens
do not carry and write the spoken "three" as the 3 on the screen; no word carries `em`. The probe reports `today`
at luma 61 (the dark opening card), between the two thresholds, so the lane draws light type on the 0.45 scrim. No
phase uses `karaoke` or `kinetic`.

The four film templates follow the same rule (`templates/films/<name>/captions.json`). `booth-trailer` shows
`close` (`kinetic`), `customer-story` shows `today` (`ink`), `feature-walkthrough` shows `hook` and `recap`
(`kinetic`), and `pitch` shows `hook`, `gap`, `start` and `close` (`broadcast`). Each of these lines is spoken over
a card that does not print it, except `today` of `customer-story`: it lies over a recorded screen that holds
still, and the author names the blank band under the lane on that beat's caption line. Every other phase spoken
over a recorded screen is `drop`.
