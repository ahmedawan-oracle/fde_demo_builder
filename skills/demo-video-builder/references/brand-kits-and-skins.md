# Brand kit and skins — the look is approved before the build

Three pieces: `tools/brand_kit.py` (a brand → a contrast-checked skin + a six-frame style sheet), `skins/`
(ten complete looks, catalogued in `skins/README.md`), and the skin loader (`tools/skin_apply.py` →
`scenes/skin_data.js`; `film.json → "skin"`). The review pack that signs the plan off is in
`review-pack-and-studio.md`.

## 1. From a logo to a skin

```
python tools/brand_kit.py extract --logo assets/logo.png --site assets/site.png --bg dark --mood corporate \
       --name acme --out skin_tokens.json --sheet out/style_sheet.png
```

| Step | Rule |
|---|---|
| pixels | box-reduce to ≤ 160 px so every pixel counts once; drop alpha < 128, near-white (min channel > 235), near-black (max < 24); greys (max − min < 12) kept as neutral candidates; a site screenshot weighs 0.35 of a logo pixel |
| clusters | weighted k-means in CIE L\*a\*b\*, k = 6, k-means++ seed 0, 4 restarts, best inertia; sorted by weight then hex (our own numpy engine; `BRAND_KIT_ENGINE=sklearn` cross-checks and lands on the same roles) |
| primary | heaviest cluster with chroma ≥ 15 |
| accent | farthest hue from the primary (≥ 40°, chroma ≥ 20), ranked by √weight × hue distance; none → synthesised at hue + 150°, L\* 66, C 55 |
| dark ground | paper L\* 15 / C ≤ 12 in the primary hue, paper2 L\* 24, ink L\* 95, muted L\* 70, gold L\* 82 C 48 at hue 85 |
| light ground | paper L\* 95, paper2 L\* 90, ink L\* 15, muted L\* 48, gold L\* 58; `black` (the head-fade plate) = the paper |
| contrast | WCAG 2.x against the paper: ink ≥ 7:1, ink-soft ≥ 4.5, muted ≥ 4.5, accent ≥ 3, gold ≥ 3 — L\* nudged one step at a time, hue fixed, chroma shrunk only to stay in gamut; achieved ratios are written into the skin |
| type | Windows-local pairings by mood: editorial Georgia / Segoe UI · technical Bahnschrift / Segoe UI · friendly Segoe UI / Segoe UI · corporate Cambria / Arial; Consolas mono. Stage sizes: title 64, body 22, label 13 (+0.12 em), mono 18 |
| motion | mood → profile: editorial calm, corporate + technical medium, friendly high |
| captions | mood → lane style: documentary · anchor · broadcast · keynote |

Nothing is pure #000 or #FFF (it crushes on an H.264 booth screen). `--bg auto` picks light only when the
mark itself is mostly dark (mean L\* of the chromatic pixels < 45). Logos must be rasterised PNGs (no SVG
rasteriser is installed — export from the browser or the design tool first).

## 2. The style sheet

Six half-stage frames (640x360) in the skin's own fonts and colours: title card, caption lane over a
*synthetic* product plate (the active word in the accent; an inverted pill falls back to gold when the
accent is < 3:1 on the ink), KPI tiles (one focal tile takes the accent), lower third (3 px accent edge,
tracked label, one line), chart (one focal bar), close card (first line gold) with the mandatory credit.
The dashed line at 83 % is the caption keep-out. Figures are labelled *sample values* — a film shows only
figures traced in `claims.json`. The words on the sheet are the Acme sample film's (v5.3): its title card, the
first caption of its answer line, its sub line under the lower third's label, the three lines of its close card.
The tiles and the chart are a look demo and keep their sample values. A skin made without `--title`,
`--subtitle` or `--caption` carries the sample's card copy as its content defaults (`The Monday question`,
`Asked where the data already is`). Look at the sheet before the build; if it is wrong, change the skin, not the
scene. A 2000x912 PNG; `python tools/brand_kit.py --from-skin skins/<name>.json --sheet out/sheet.png`
regenerates one for any skin.

## 3. Skins

A skin is `templates/skin_tokens.example.json` (the 16 token ids the scene reads as `--paper`, `--ink`,
`--accent` … plus `forbidden_tokens` and `css_snippet`) plus the sections that make a look complete:
`type`, `motion`, `captions`, `seams` (the 2–3 techniques the film repeats), `when_to_use`, `contrast`. Ten
ship in `skins/` — Harbor (the house look, deep navy + coral), Meridian Dark, Paper, Signal, Slate, Ember,
Cobalt, Mint Ledger, Noir, Sunrise — with their sheets in `skins/sheets/`. Compose your own from colours you
already have:

```
python tools/brand_kit.py compose --name acme --paper "#082A34" --accent "#E56B5E" --bg dark --mood editorial \
       --profile calm --caption-style documentary --seams "cut-the-curve,inverse zoom-through" --when "…"
python tools/brand_kit.py check skins/acme.json          # exit 1 on findings
```

A skin for a film with a locked product camera (v5.3; film.json `"product_camera": "locked"`, what a new film
gets) names the two joins such a film uses and no push: `--seams "dissolve,cut"` on `compose`, and
`"push_scale": [1.0, 1.0]` in the skin's `motion` section. `check` accepts both. The ten shipped skins keep
their push ranges and their techniques; on a locked film a scene has no use for `push_s` or `push_scale`,
because no product shot pushes (`product-camera.md`, `joins-and-page-fades.md`).

Motion profiles (seconds on the film clock; the ranges `check` accepts: entry 0.1–0.8 s, exit no longer than
the entry, stagger ≤ 0.5 s at 0.04–0.08 s per item, push 0.9–2.0 s landing ×1.0–×2.0, dwell ≥ 1 s):

| Profile | Entry | Exit | Per item | Push | Hold | Rack focus |
|---|---|---|---|---|---|---|
| calm | 0.60 power4.out | 0.45 sine.in | 0.08 | 1.4 s ×1.3–1.6 | 2.5 s | no |
| medium | 0.40 power4.out | 0.30 power2.in | 0.06 | 1.1 s ×1.4–1.8 | 2.0 s | ≤ 1 per 8 s |
| high | 0.25 expo.out | 0.20 power3.in | 0.04 | 0.9 s ×1.5–2.0 | 1.5 s | ≤ 1 per 8 s |

`check` fails a skin outside these ranges, with a missing token, a pure black/white, a contrast below the
floor, a font outside the local table, an unknown caption style or seam technique, more than three
techniques, or no `when_to_use`. The `motion` / `captions` / `seams` sections guide the author and the gate;
they never move the clock.

Two notes on these numbers since v5.3. The push and rack-focus columns are for a film whose camera policy is
`establish-push`, or a film with no `product_camera` key; a locked film has neither (a rack-focus seam on the
footage layer fails `camera locked`). And the three profiles carry the exits they
shipped with, 75 to 80 percent of their entries, while the motion rule now asks for an exit 40 to 50 percent
shorter than its entrance (`motion-doctrine.md` Part 5, rule 8). `check` refuses only an exit longer than its
entry, so a skin may follow the rule: under the calm entry of 0.60 s write `"exit_s": 0.30` to `0.36`.

## 4. Applying a skin

`film.json → "skin": "skins/harbor.json"` (or your `skin_tokens.json`). `tools/skin_apply.py skins/<name>.json`
writes `scenes/skin_data.js`, which the scene includes. At load, before any block is built, that script sets each
colour, font, number and enum token on `:root` and exposes `window.SKIN`. A scene that calls
`SKIN.bind(document)` gets each text slot in the element its `binds` selector names when that element is empty,
and the logo in its image element. `shots.js` may read `SKIN.motion.enter_s / exit_s / push_s / push_scale /
hold_s` and `SKIN.captions.style` as its defaults; no library reads them by itself, and `captions.json` names
its own style. The scene reads no `?skin=` query: to preview another look, run `skin_apply.py` with that skin
(the studio reloads the scene). `seams.json` techniques stay inside `SKIN.seams.allowed`; the
list is guidance for the author, and no gate reads it. The shipped skins list moving seams, so on a locked film
the camera policy decides instead: a cut inside a run, a dissolve at a time skip or a change of surface. On a
light-ground skin `build_film.py` takes the head-fade plate from the `black` token, so the film does not open
on a dark flash. Gates (`skin_gate`, in the picture profile and the full profile): `skin check` runs
`brand_kit.check_skin` on the active skin; `skin tokens` fails a design token the scene uses and the skin does
not have (v5.3: the three properties the footage lane defines for its marker, `--hl-mark`, `--hl-line` and `--p`,
are not skin tokens and need no qa.json `skin_extra_tokens` entry); `palette tones` reads `design.md tones:`;
`review lock` needs the sign-off in `## Locked` when qa.json says `"review_lock": "require"` (the default
warns). → `qa-gates.md`.

## Rules

- Change the skin, not the scene: a scene reads tokens; it never hard-codes a brand colour.
- One accent per film; the gold is for figures and the first line of the close.
- Every value the sheet shows is a sample; every value the film shows is a claim.
- Fonts in a skin are faces that ship with the OS (Georgia, Cambria, Segoe UI, Arial, Consolas, Bahnschrift);
  `tools/fonts_localize.py --local` keeps a public repo free of font files.
