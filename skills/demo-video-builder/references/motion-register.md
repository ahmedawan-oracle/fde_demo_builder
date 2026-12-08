# Motion register - how much motion a film's audience accepts (v5.3)

The same story is cut differently for a board, for the people who run the product, and for an event screen. The
register is that decision, made once in the brief and written to `film.json`. The QA row `look register` reads the
scene's device calls and the shader rows of the seam ledger against it, so a film made for a quiet room cannot
pick up a reel device on the way. Code: `gates/look_gate.py`. Every example below is fictional (Acme Console).

The register says which devices a film may use at all. How a thing that does move should move (what arrives first,
how long an exit is, when a camera move has a destination) is in `references/motion-doctrine.md`, Part 5; what the
camera may do on a product screen is in `references/product-camera.md`.

## The three registers

`film.json`: `"register": "boardroom" | "product" | "showreel"`. Ask for it in the brief; what one audience called
impressive does not carry to the next.

| Register | The room | What moves | What the row forbids |
|---|---|---|---|
| `boardroom` | executives; finance and public-sector audiences | cuts; type that builds on its spoken words; a rule drawing in; a figure counting up; a soft sweep or lamp on a card; on the product only marker highlights, the page's own scroll and plates on blank areas | the showreel devices, slam and scramble titles, particle reveals, GL accents, and everything `product` forbids |
| `product` | the people who use or run the product | the same on the product; the cards between the product shots may use the kit | effects over footage |
| `showreel` | an event screen, a pitch, a booth loop | the full kit | nothing |

A film with no `register` key was made before 5.3: the row passes with `not configured - skipped`, and the two
older rows of the gate return what they returned on 5.2.6.

## What the row reads

The authored scene files (`qa.json` `authored`: `.html` and `.js`; in an `.html` file only its `<script>` blocks),
with comments and string contents left out, and the shader rows of the seam ledger.

| Family | Calls |
|---|---|
| showreel device | `REEL.hud`, `REEL.stinger`, `REEL.streaks`, `REEL.rings`, `REEL.voxel`, `REEL.blob`, `REEL.slam`, `REEL.marquee`, `REEL.smear`, `REEL.decode` |
| slam or scramble title | `TYPO.slam`, `TYPO.scramble` |
| particle reveal | `REVEAL.assemble` |
| GL accent | `GL.cutTransition`, `GL.transition`, `GL.pass`, `GL.chain`; a `gl` row of the seam ledger; the 3D titles `T3D.shardTitle`, `T3D.portalTitle`, `T3D.depthStack` |
| effect over footage | a reveal that puts a real still through a device: `REVEAL.assemble`, `irisFrom`, `lightWipe`, `heroDive`, `pullBack`; a focus pull, `CAM.applyFocus`; a dressed freeze, `BL.freezeDress`; a `GL` (also `GL.texture`, `GL.snapshotToCanvas`), `LIGHT`, `REEL`, `T3D` call or a flash (`BL.flash`, `BL2.flash`, `BL.hardCut`) whose arguments name the footage lane; a `LIGHT.leak` hosted on the stage or given a `window`; a `gl` seam whose window crosses a footage shot |

"Names the footage lane" means the arguments hold `clipWrap`, `clipImg`, `pageView`, `pageDoc`, `pageImg`,
`revealHost`, `data-footage`, `lane.` or `FOOT.` (the pattern the scene lint uses), or `#camera`. A block call is
read in its short form and in its long form: `BL.freezeDress(...)` and `BL.freezeDress.build(...)`, `.draw(...)` or
`.calc(...)` are the same call to the row.

Not a finding in any register: type that builds or locks up (`TYPO.centerBuild`, `lockup`, `heroWord`), a lamp or
a sweep on a card (`LIGHT.bloom`, `LIGHT.sweep`), the story blocks, hand-drawn marks and glass panels (they have
their own gate), overlays, captions, the lane's own highlights, and a 3D world with its film back (`WORLD3D`,
`FILMBACK`): a picture, like footage (`references/real-footage-and-3d.md`). A grade, a blur, a blend or a `VFX`
call on the lane is not this row's business either: `look effects` fails it in every register
(`references/looks-per-shot-type.md`).

### The seam ledger decides a shader seam

The scene template feeds the ledger's shader rows to one call:

```js
(HAS_SEAMS ? SEAM.glSeams() : []).forEach(g => GL.cutTransition(glx, { at: g.at, dur: g.dur, name: g.name,
  from: () => lane.imageFor('answer'), to: () => closeCanvas }));
```

That call is in every scene made from the template, whether the film has a shader seam or not. So a
`GL.cutTransition` fed from `SEAM.glSeams()` (in a `forEach`, a `map`, a `for ... of`, or with `at: g.at` from a
row) is judged by the rows, not by the call: `out/timeline.json` `glSeams` with their windows, else the `gl` rows
of `seams.json`. No row, no finding. A row is a GL accent; it is an effect over footage when its window crosses a
footage shot of the timeline (with no timeline: when the loop names the lane). A scene that never feeds the ledger
draws no shader seam, so its rows are not judged. A `GL.cutTransition` written by hand is judged as a call.

## The marker is allowed

The marker highlight of the footage lane multiplies over the product's own text. The look gate allows exactly that:
in `look effects`, `mix-blend-mode: multiply` on a rule whose selector ends in `.hl.mark` is not a hit on the
product look (`#clipWrap .hl.mark{...}`, `.hl.mark.tone-accent{...}`), and a storyboard line that names the
multiply blend of a marker ("a marker (multiply blend) on the output row", "the marker multiplies over the row")
is not one either. Still a hit: a blend on the lane itself, also when the lane is classed as a marker
(`#clipWrap.hl.mark`); another blend mode on the marker; multiply on another highlight kind; a filter on the
marker; another blend named in the same line as a marker ("a marker on the row, then a screen blend").

## One device, allowed with a reason

```json
{ "look_register": { "allow": [ { "device": "REVEAL.heroDive", "reason": "the owner asked for the dive at the open" },
                                { "seam": "answer->close", "reason": "the owner asked for the leak into the closing card" } ] } }
```

A device is named as the row prints it, a shader seam by its ledger id. The reason is a sentence (at least 8
characters, with a letter). An allowed item is listed in the row; an allow row that matches nothing is a `warn:`.

## What the row does not read

- When a device drawn on its own canvas is on screen. `REEL.hud` and a stinger are forbidden in `boardroom`
  wherever they are; in `product` they are allowed, and whether they cross a product shot is for the reviewer:
  switch a HUD off while a product shot is up.
- Seam techniques that move or blur the lane without a shader (`rack-focus`, `zoom-through`). On a locked film the
  seam lint refuses such a row on the footage layer and `camera locked` fails it
  (`references/joins-and-page-fades.md`).
- A lower third or a callout over the product. Use a plate on a blank area (`references/capability-labels.md`).
- What a scene does with the numbers of `BL.hardCut(t, tSwitch)`. The call takes two times and returns a streak,
  a blur and an offset; the scene applies them to an element itself. The row finds the call only when its
  arguments name the footage lane, so a hard-cut connector applied to the lane by hand is not found.
- A call built at run time or made through another name (`const R = REEL; R.hud(...)`, `const B = BL.flash;
  B.build(...)`), a lane element fetched without one of the names above (`document.getElementById('camera')`), and
  the words of the storyboard.

## Worked example (fictional Acme film)

```js
// scenes/film.html, lines 3 to 8
MOTION.block('title', (tl, el) => { TYPO.centerBuild(tl, $('#tTitle'), { text: F.title }); LIGHT.bloom(tl, $('#tTitle'), 0.2, {}); });
REEL.stinger(hud, t, { cuts: [P.demo] });
const hero = REVEAL.mount(REVEAL.host($('#stage')), { still: '../broll/nb/f_001.jpg' });
MOTION.block('opener', tl => { REVEAL.heroDive(tl, { el: hero, land: wt('nb', 'notebook') }); }, {});
SEAM.glSeams().forEach(g => GL.cutTransition(glx, { at: g.at, dur: g.dur, name: g.name, from: () => lane.imageFor('answer'), to: () => closeCanvas }));
OVL.plate($('#ovl'), t, { id: 'cap-governed', t0: wt('answer', 'governed') - 0.2, dur: 5.0, kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts' });
```

The ledger has one shader row, `answer->close` (lightLeak, 31.24 to 31.64 s); the answer shot ends at 31.3 s.

```
"register": "showreel"
  look register      PASS  showreel: the full kit is allowed (3 device call(s) and 1 gl seam(s) read in 2 file(s))
"register": "product"
  look register      FAIL  product forbids: REVEAL.heroDive (effect over footage, film.html:6); gl seam answer->close (lightLeak) (effect over footage, seam ledger, 31.24-31.64 s, over a footage shot)
"register": "boardroom"
  look register      FAIL  boardroom forbids: REEL.stinger (showreel device, film.html:4); REVEAL.heroDive (effect over footage, film.html:6); gl seam answer->close (lightLeak) (GL accent, seam ledger, 31.24-31.64 s, over a footage shot)
```

The stinger, the lamp behind the title and the type are on cards, so `product` leaves them alone. With the dive
replaced by a cut onto the whole screen, the stinger taken out and the ledger row changed to a plain cut:

```
  look register      PASS  boardroom: no showreel device, slam or scramble title, particle reveal, GL accent or effect over footage (1 device call(s) read in 2 file(s))
```

The one call still read is the template's loop, which now has no row to draw.

Selftest: `python gates/look_gate.py --selftest` (58 checks: the two 5.2.6 rows unchanged on three fixtures and
the new row skipped without the key; the marker allowance, each case with its counterpart that still fails; three
drawn scenes under the three registers; the ledger with and without a timeline; the allow list). No browser,
about 1 s.
