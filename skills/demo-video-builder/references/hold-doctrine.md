# Hold doctrine — move first, then hold (v5.1)

Two kinds of shot want two kinds of ending. A footage match-cut carries motion through the cut: the eye's momentum
survives because both sides are moving in the ledger's direction (`motion-doctrine.md` Part 1, `seam_gate`). A
recreated or explainer beat does the opposite: everything it has to say moves early, then the composition **holds**
— only a declared background may drift — so the end frame is a still the next cut can land on, a reviewer can
approve (`frame-pairs-and-approvals.md`) and an editor can trim without losing the state. The cut still lands on a
word; what changes is which side owes the motion. Code: `gates/hold_gate.py`; declared in `scenes/shots.js`.

**Which films have a footage match-cut (v5.3).** A match-cut that carries motion through the cut is a vector seam
on the footage layer. Only an `establish-push` film, or a film with no `product_camera` key, can write one. On a
locked film a recorded product screen is shown whole and does not move: the seam lint refuses a vector row on the
footage layer, product shots are joined by a cut inside a run or by a dissolve (`joins-and-page-fades.md`), and a
product screen that stands still is the normal state, not a missed move (`product-camera.md`). The rule for
recreated beats is the same on every film.

## The rule

| Shot type | `hold:` | Why |
|---|---|---|
| recreated / explainer beat (title, hook card, close, any card segment) | **required** — `0.3`–`0.95`, house default `0.6` | the end state is the point of the beat; it must exist as a still |
| footage shot that ends on a settled state (the answer card, a dashboard that has finished loading) | optional | the recording owns its own causality; declare the hold if you want the gate to protect it. Since 5.3 the lint warns (`footage_slot_exceeds_source`) when a seq shot outlasts its frames by more than 0.1 s with no `hold` and no `play.loop`, and its hint names the fraction to write |
| footage shot that leaves through a ledger dissolve or a plain cut (a row of type `dissolve` or `plain`, v5.3) | optional | the join moves nothing. `hold still` measures a hold that ends on a dissolve up to the moment the window opens |
| footage match-cut (a ledger `cut` row with vectors, or a `match-cut` / `morph` row at the shot's end) | **forbidden** | motion must carry through that cut; a hold there is a dead beat. A locked film has no vector row on the footage layer |

A recreated beat that truly cannot hold — every element lands on its spoken word up to the cut — writes the waiver
in the storyboard: `- hold: none (reason)`. The gate prints the reason as a WARN instead of failing. A waiver with no
reason is still a warning in `storyboard.py check`; a missing line is a FAIL at QA.

## Declaring it

```js
// shots.js — a footage shot that ends held
{ t0: ANSWER_AT, t1: P.close, clip: 'answer', hold: 0.6, holdBg: 1.0 }

// the recreated segments (FILM.holds): id, span, fraction, optional background allowance (% change per 0.1 s)
root.FILM.holds = [ { id: 'close', t0: P.close, t1: T.total + 3.6, hold: 0.55, bg: 1.0 } ];
```

`export_timeline.js` writes both into `out/timeline.json → holds[]` (and `shots[].hold`). The storyboard carries
the same number per beat (`- hold: 0.6`) so the plan and the scene say one thing; `storyboard.py check` reads it.

`hold` is a fraction of the segment: with `hold: 0.6` the first 60 % may move, the last 40 % may not. The measured
window is `[t0 + hold·(t1−t0), t1 − 0.15 s]` (the cut pad keeps the seam's own exit out of the test).

## What the gate measures

`gates/hold_gate.py` (in the `picture` profile):

| Gate | Checks | Threshold |
|---|---|---|
| `hold declared` | `0.3 ≤ hold ≤ 0.95`; every recreated beat covered by a hold row (or waived in writing); no hold on a footage shot whose end is a vector or match-cut seam row; gl rows allowed | coverage ≥ 50 % of the beat |
| `hold still` | the film at 10 fps, 320x180 grey: mean absolute frame difference per 0.1 s inside the hold window | ≤ `bg` (default 1.0 % of full scale; per row `bg:`; `qa.json hold.bg`) — a slow drift, a breathing lamp or a flake field sit well under it; a word landing or a card sliding sits well over. WARN when nothing moved before the hold (max < 0.3 %: a slide) |

`seam_gate` reads the same rows and skips `seams move` for a ledger row whose cut ends a held segment — the hold
wins; the row is still validated and still guarded against flashes.

**A hold that ends on a dissolve (v5.3).** A hold row, a card or a footage shot, whose end is the cut of a ledger
dissolve is measured up to the moment the dissolve window opens, because the mix of the two pictures is the join
and not motion inside the hold. The detail says `to the dissolve at X s`. A hold whose own part begins after the
window opens passes with a WARN that nothing was measured. A ledger without a dissolve row changes nothing.

**A card that arrives through a dissolve (v5.3).** A card whose hold row starts on the cut of a ledger dissolve
that has an `entry` (`"entry": {"selector": "#closeCard"}`) arrives inside the window: it fades in there, and it may
build while it does. "Moved before the hold" is measured from the moment the window opens, not from the cut, and
the detail says `moved from the dissolve at X s`. The hold itself is measured as before. A footage row, a row that
starts on a dissolve with no entry, and a row that starts on any other cut are measured from the cut as before. The
fade counts as the arrival, so a card that only fades in is not told apart from one that builds.

**A held product screen (v5.3).** On a film whose `film.json` says `"product_camera": "locked"` a footage row in
which nothing moved before its hold is a held product screen: the camera shows the recorded screen whole and
still. The detail notes it (`note: <clip>: a held product screen`) and there is no WARN. A recreated card in which
nothing moved is still warned of as a slide, and so is any shot of a film that is not locked. `python gates/snapshot.py
--pairs` reads a footage shot whose start and end stills are the same picture the same way: on a locked film the
pair is marked `held` and listed as `HELD`, not `STATIC`.

## Writing to the rule

- Put every landing in the first 60 %: the headline, the figure, the rule, the sub. The words that carry them are
  usually there anyway; when the narration's last word is the beat's last landing, shorten the beat's motion, not
  the hold — or waive and say so.
- Declare the background. A lamp that breathes at 0.2 % per 0.1 s is background; raise `bg` only with a reason you
  can measure (`hold still` prints the max it saw). The allowance is for texture. It is not room to keep an arrived
  title drifting: under the v5.3 motion rules an element that has arrived stays put (`motion-doctrine.md` Part 5).
- The hold is where the reviewer's END frame lives. If `hold still` fails, the approved END frame is not what the
  film shows for the last 40 % of the beat — fix the motion, not the approval.
- A stretch that feels too still is not cured by motion inside the hold. Shorten the beat and its words, or bring
  the next landing forward. On a locked film a product screen may stand 6.5 s between a marker, a scroll step and a
  new narration line (`no long freeze`); past that it gets real action, never a camera move (`product-camera.md`).
- A card keeps the older limit of that row on every film: `no long freeze` fails a picture that has not changed
  for 5 s (`qa.json` `max_hold`), and on a card only a change the row can see ends a still stretch. Text that types
  or streams does not: it changes too few pixels in half a second to count (a known limit, not changed in 5.3). A
  card with typing needs a line, a panel or a marker arriving at least every five seconds, or a shorter beat.

Selftest (no browser): `python gates/hold_gate.py --selftest` — a synthetic card that moves for 60 % over a drifting
background passes; one that keeps sliding into its hold fails at the time and value; the plan rules (coverage,
waiver, forbidden on a vector seam, allowed on a gl row, range) are exercised on a tiny ledger and storyboard; a
second film ends a hold on a ledger dissolve, which passes with the row and fails without it.
