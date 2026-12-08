# PROOFMAP.example.md — every named thing the film says, and the recorded moment that shows it. Copy to <project>/PROOFMAP.md.

<!-- Everything here is FICTIONAL (Acme, synthetic data). It matches templates/BRIEF.example.md and the Acme sample film.
     One row per named thing: a capability, a named agent, a screen, a figure the narration or a card names.
     A thing is "shown" only when a recorded take shows it working. tools/storyboard.py check reads this table on a v5.3
     project: a row marked shown has to name a recorded beat, and each item of BRIEF.md "Must show" is matched to its row
     (same words), or, when it has no row, to a recorded beat whose on-screen fields carry its words.
     Keep the header row as it is: the columns are found by the words "thing", "beat", "status" and "proof". -->

| named thing | where it is named | proof on screen | beat | status |
|---|---|---|---|---|
| the question typed word for word in the chat | narration, beat 05 | the composer on the recorded chat screen; the question typed as it is spoken | 05 | shown |
| the answer with its figure | narration, beat 06 | the answer card on the recorded chat screen: "3 regions missed their on-time delivery target last week: West, North, Central." | 06 | shown |
| the notebook's output row | narration, beat 04 | the notebook's Part 3 output row "late orders: 412   regions over target: 3", marked as the figure is spoken | 04 | shown |
| the same governed tables as the notebook | narration, beat 07 | the answer card says "Grounded in the Orders workspace", the workspace the notebook belongs to; no screen shows how its tables are governed | 07 | stated |
| a forecast for next week | the request | the take is not recorded yet | | pending |
| write-back to the order system | the request | the recorded console has no such screen | | not built |

## Status

- **shown** — a recorded take shows it working, and the beat column names the beat. Only these may be narrated as done.
- **stated** — the film says it and no product screen shows it. Keep the line only if it is true of the recorded build,
  mark the card or the delivery notes "stated here, not shown on a product screen", or cut the line.
- **pending** — it exists and its take is not recorded. It may be planned; it is not narrated until the row says shown.
- **not built** — it does not exist in the build that was recorded. It stays out of the narration and off the cards.

## How to use it

1. List the things the brief's "Must show" section names, then every further name the narration or a card uses.
2. For each one, write what on the recorded screen proves it and which beat shows that screen.
3. Read the table before the narration is voiced: a row that is not "shown" is a line to cut or a take to record.
4. Run `python tools/storyboard.py check STORYBOARD.md`; it warns for a must-show item with no recorded beat, for a
   must-show item whose row is not "shown", and for a row marked shown in a beat that is not recorded.
