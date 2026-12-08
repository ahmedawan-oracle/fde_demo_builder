# Version N+1 from N — bump the cut list by text, prove the rest unchanged (v5.1)

A new version of the edit should be the old one with a named change, and everything else provably the same. The
cut list makes that possible: version N+1 is written from version N by text replacement, the replacement names the
clips it touched, and a gate compares the two renders shot by shot. Code: `tools/cutlist.py bump`,
`gates/identity_gate.py`.

## Bump

```
python tools/cutlist.py bump cutlist_v3.txt cutlist_v4.txt --replace 'short 1.00 0.0 1.0 yes=short 1.00 0.0 1.2 yes' \
                                                           --previous-film out/Acme_Film_v3.mp4
```

Every `--replace 'old=new'` is applied row by row; comments and blank lines ride through; the new list must still
parse. `out/cutlist_bump.json` records `from`, `to`, the replacements, the rows changed, the **changed clips** (a
renamed clip counts under both names) and the previous film. Then `resolve` / `emit` the new list and render.

## Identity

`gates/identity_gate.py` (every untouched shot, from `out/timeline.json` spans):

| Gate | Asserts | Threshold |
|---|---|---|
| `identity frames` | the previous and the current render carry the same number of frames inside the shot (10 fps sampling) and the two files the same frame count | exact |
| `identity colour` | per sampled frame, the mean colour of the two renders (sRGB mean → CIE Lab, ΔE76) | ≤ **0.5 ΔE** — codec noise on a 1080p frame sits near 0.1; a changed element moves it past 1 |

Changed shots are reported, not judged — that is what the bump was for. The previous render comes from
`out/cutlist_bump.json` or `qa.json "identity": {"previous": "out/v3.mp4", "changed": ["send"]}`; without one the
gate passes with a note. A mean colour is blind to an element that merely moves within the frame — that is the
job of `pair anchors` and `motion traced`; this gate answers a different question: did a shot I did not touch
render as the same picture at every frame.

## Upgrading to 5.3: render the previous version once more

v5.3 changes how every picture is coded: BT.709 data, limited range, tagged, where 5.2.6 wrote the SD matrix tag
on a 1080p film (`delivery-colour.md`). A render made on 5.2.6 and a render of the same picture made on 5.3
therefore differ in bytes, and their mean colour can be further apart than this gate allows: about 0.7 ΔE76 was
measured on one picture when the policy was built, against the limit of 0.5. This is the one upgrade note of 5.3:

- **Render once more before you compare.** The previous film of a bump must be a 5.3 render. Against a film
  rendered on 5.2.6 `identity colour` can fail on every untouched shot, because the encode changed, not the edit.
- **`--skip-render` does not reuse an older picture.** `python build_film.py --skip-render` on a picture rendered
  before the policy stops with one line: `REFUSING: out/seg_<name>.mp4 was rendered before the colour policy
  (...). Render it again: drop --skip-render.`
- **An older film keeps its QA verdict.** On a film for which no take in `out/takes.jsonl` records a colour
  policy, the three colour rows warn and do not fail; `colour tags` says `warn: rendered before the v5.3 colour
  policy - rebuild once to correct the tags`. Once a build on 5.3 has recorded the policy, wrong tags fail.
- **Exports and kept takes follow.** Exports made before the change are made again from the new film, and a
  range is joined only to a take built on the policy in use (`tools/span.py`).

Standalone: `python gates/identity_gate.py <project> out/v3.mp4 [out/v4.mp4] --changed send`.

Selftest: `python gates/identity_gate.py --selftest` — two synthetic three-shot clips where the middle shot
differs; declared → pass, undeclared → `identity colour` fails on that shot; a shorter render fails
`identity frames`; the bump record is read.
