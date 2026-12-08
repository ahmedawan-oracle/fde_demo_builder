# Looks per shot type — one look for each kind of shot, checked per beat (v5.1)

A film does not have one look. Product footage is shown as recorded; recreated cards carry the house identity; a
title may spend an effect a card may not; people — a presenter on camera — take a soft treatment and never a
glitch. `design.md` declares one look per shot type, every beat names its type, and `gates/look_gate.py` reads
the authored CSS and effect calls against the look of the beat they belong to.

## Declare the looks (`design.md` frontmatter)

```yaml
looks:
  product:   { forbid: [haze, grain, vignette, bloom, blur, filter, blend, recolour], selectors: ["#clipWrap", "#clipImg", "#camera"] }
  recreated: { forbid: [glitch], selectors: [".card"] }
  title:     { forbid: [], selectors: ["#titleCard", "#closeCard"] }
  people:    { forbid: [glitch, sharpen, chromatic], selectors: [".people"] }
```

`forbid` lists effect names (`haze grain vignette bloom blur filter blend recolour glitch chromatic sharpen`);
`selectors` are the ids / classes of the elements that carry that look. Without a `looks:` block the defaults
above apply — product forbids every cosmetic effect, the footage rule the grade gate already enforces, now by beat.
The gate's own defaults are a little wider than the block: the product look also forbids `glitch`, `chromatic` and
`sharpen`, and the title look also names `#title` and `#close`.
The default product selectors also name `#pageView` and `#pageImg` and, since v5.3, the incoming layer of a
dissolve (`#clipWrapIn`, `#clipImgIn`, `#pageViewIn`, `#pageImgIn`), so an effect call that names one of them is a
hit. A `design.md` that lists its own product selectors replaces the defaults.
In the scene an element may also carry `data-look="product"` to join a look's selector set.
A comment may follow `looks:` on its line. In a line of the block a `#` that opens a colour (three to eight hex
digits, as in `ground: #0b1b22`) belongs to the line; a `#` after a blank that opens no colour starts a comment; a
`#` straight after a double quote is a selector, so write selectors in double quotes; a `#` after the closing brace
of a look is a comment whatever follows it. Through 5.2.6 a colour that was not quoted cut the line there and the
look fell back to its defaults.

## Type every beat (`STORYBOARD.md`)

`- look: product | recreated | title | people`. When the line is absent: `type:` is read if it names a look;
otherwise `real: recorded` → product, `real: recreated` → title when the phase is title / open / close, recreated
otherwise. An unknown look name fails `look types`.

## What the gate checks

| Gate | Checks |
|---|---|
| `look types` | every beat resolves to a declared look; the note counts beats per look and names the design file |
| `look effects` | **scene:** a CSS rule on one of a look's selectors with `filter` (other than none), `backdrop-filter` or `mix-blend-mode`, or a `VFX.<effect>(` / `GL.pass` / `GL.chain(` call whose arguments name the selector, applying an effect the look forbids. **storyboard:** a beat's `motion:` / `screen:` naming a forbidden effect for its look without a negation ("no haze" is a constraint, not a use) |
| `look register` | `film.json` `register` (boardroom, product, showreel): a device call in the authored scene files, or a shader row of the seam ledger, that the register forbids. Skipped without the key. See `motion-register.md` |

Product footage is never graded: a filter on the lane is a FAIL whatever the beat says, and `grade_gate`'s
`effects off footage` keeps saying so from the other side. One blend is sanctioned on the product look: the
marker highlight. `mix-blend-mode: multiply` on a rule whose selector ends in `.hl.mark`, on an element of its
own, is not a hit, and neither is a storyboard line that names the multiply blend of a marker ("a marker
(multiply blend) on the output row"). A blend on the lane itself, another blend mode on the marker, or a filter on
it is still a hit. The point of the per-type rule is the other direction —
a title is allowed its shard glass and its light sweep, a card is allowed its lamp, and the gate stops asking the
same question of every element.

The look is what an element may wear. Whether it may move is two other decisions: the camera policy for product
shots (`product-camera.md`) and the register for devices (`motion-register.md`). The `people` look is for camera
footage of people; what such a clip is, who is in it and how far its grade may go are on record before the film
uses it (`third-party-footage.md`, `broll-ingest-and-grade.md`).

Selftest: `python gates/look_gate.py --selftest` — a design with three looks, a storyboard with four beats (one
unknown look), a clean scene and a scene with saturate on the lane, a blend on a card, a haze call and a GL grain
pass; the storyboard negation; the no-design default path; the marker allowance with each counterpart that still
fails; three scenes under the three registers, the ledger with and without a timeline, and the allow list.
