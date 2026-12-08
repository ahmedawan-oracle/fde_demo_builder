# Standing preferences - a person's lasting rules, kept private and applied to each film (v5.3)

Someone who makes more than one film has rules that outlast any one of them: a product is always named in full, a
phrase is never used, product screens are shown whole, a boardroom film carries no slogan. Said once in a chat, such
a rule is gone by the next film. `tools/prefs.py` keeps these rules in one file that belongs to the person, lists
them before a film is scaffolded, and proposes the matching keys for a project as a diff. Nothing is written without
`--write`.

Code: `tools/prefs.py`. It reads `tools/brief.py` (what the brief answers) and writes the keys that the brief tool,
the narration lint, `gates/labels_gate.py` and `gates/camera_policy_gate.py` read. What those keys mean is in the
reference of each: the brief in `story-structure.md`, the glossary and the device budgets in
`narration-writing.md`, the camera policy in `product-camera.md`, the register in `motion-register.md`, the labels
in `claims-and-wording.md`.

## 1. Where the rules live

| | |
|---|---|
| the file | `~/.config/fde-demo-builder/preferences.json` (`$XDG_CONFIG_HOME/fde-demo-builder/` when that variable is set) |
| another place | set `FDE_DEMO_BUILDER_PREFS` to a file; `python tools/prefs.py path` prints the one in use |
| never | inside a film project (a folder with `film.json`) or a git repository: `add` and `remove` refuse, `list` warns |
| network | none. The tool imports nothing that can open a connection or start a program |
| share packs | cannot hold the file: a pack is made of project files, and this file is not in a project |

This is how a team keeps private naming rules out of the public plugin and still has them enforced: the rules are on
each maker's own machine, and `apply` writes them into each film's own configuration.

What does travel: once applied, a value is part of the project. `export.py share_pack --with-source` packs
`film.json` and `qa.json`; it does not pack the glossary. So a name that must stay private goes into a glossary
`term`, not into a banned phrase. `apply` says so whenever it changes `qa.json`.

## 2. An item

```bash
python tools/prefs.py add "Say Acme Data Cloud in full the first time, then Data Cloud; never ADC." \
       --rule "term=Acme Data Cloud; short=Data Cloud; never=ADC, Acme DC"
python tools/prefs.py add "Quiet motion only in a boardroom film." --scope register:boardroom
python tools/prefs.py list [--scope customer:acme-air] [--json]
python tools/prefs.py remove 4
```

| field | meaning |
|---|---|
| `id` | a number that is never given to a later item, so `remove 4` cannot hit the wrong rule |
| `text` | the rule in the person's own words, 500 characters at most |
| `date` | the day it was added |
| `scope` | `all` (default), `register:boardroom` / `product` / `showreel`, or `customer:<slug>` (the name in lower case, letters and digits of any script, hyphens between: `customer:Acme Air` is stored as `customer:acme-air`) |
| `rule` | optional: one `kind=value` that stands for a project key (section 3) |

An item with no `rule` is for the film's maker to read and follow; `list` and `apply` print it. Adding an item twice
(the same words and the same rule in the same scope), or a rule that an item of that scope already carries, changes
nothing: the file stays byte-identical. Words that are already there without a rule take the rule when they are
added again with one. A second value for one key in one scope is refused, and so is a phrase that is both banned and
required: remove the old item first, or give the new one a narrower scope. `list --scope X` shows the items for all
films plus those of scope X.

A file edited by hand is read with care: an entry that is not an item refuses the whole file, and a rule or scope
the tool cannot read is kept as written, applied to no film, and named by `list`.

## 3. Rule kinds

| `--rule` | project key | notes |
|---|---|---|
| `ban=<phrase>` | `qa.json` `banned_phrases` | appended after the brief's own list; compared without case |
| `require=<phrase>` | `qa.json` `required_phrases` | |
| `budget=<device>=<n>` | `qa.json` `narration.budgets` | devices: `fragment_run` `slogan` `contrast_pair` `triad` `self_question` `stacked_close` `echo_line` `run_up` `hype_word`. In a `qa.json` with no `narration` block this creates the block, and the four narration rows of QA then run on the film; `apply` warns before it writes |
| `term=<Name>; never=A, B; short=S; after_first=x, y; say=...; display=...` | glossary `terms` | "never ADC, say Acme Data Cloud" is `term=Acme Data Cloud; never=ADC`; a JSON object is accepted too. `never=` or `after_first=` written twice is one list; `short=`, `say=` or `display=` written twice is refused |
| `spoken=<written> -> <as spoken>` | glossary `spoken` | `spoken=SQL -> S Q L` |
| `retire=<word or phrase>` | glossary `retired` | |
| `camera=locked` or `establish-push` | `film.json` `product_camera` | |
| `register=boardroom`, `product` or `showreel` | `film.json` `register` | cannot itself be scoped to a register |
| `label=<key>=<value>` | `film.json` `labels.<key>` | `synthetic_data`, `rebuilt_interface`, `close_small_print`: the tag text or `false`; `time_lapse`, `draft`: `true` or `false` |
| `tag_ban=<word>` | `film.json` `labels.forbid` | added after the four default words |
| `captions=burn` or `sidecar` | `film.json` `captions.burn` | |
| `music=none` | `film.json` `bed` | checked only: a film that has a bed is reported, the bed is never removed |

The glossary is the file `film.json` names under `glossary`, else `glossary.json`; it is created when a term needs
it. A glossary outside the project folder is never written.

## 4. Applying the rules to a project

```bash
python tools/prefs.py apply --project . [--scope customer:acme-air] [--replace] [--write] [--json]
```

Items in scope: every `all` item, the items of the film's register, and the items of each customer named with
`--scope`. One key takes one value: customer beats register beats all, then the newer item. Lists are merged, never
replaced. Each item gets one result:

| result | meaning |
|---|---|
| `add` | the project does not say; the key is proposed |
| `same` | the project already says so |
| `kept` | the project says otherwise. The film's own answer stays, and the item is recorded as overridden |
| `set` | with `--replace`: the project has another value that the brief does not answer; the rule takes its place |
| `held` | not written as things stand; the line says why |
| `covered` | another standing rule with a narrower scope decides this key |

**The brief decides.** Where `BRIEF.md` answers a key (`register`, `product_camera`, the five labels and their
forbidden words), that answer is the film's, with or without `--replace`, and `brief.py --seed-film` is the tool
that writes it. `apply` reports `same` or `kept` and leaves the key alone, so the two tools never undo each other.
A forbidden word for a film whose brief answers the labels is `held`, with the `forbid:` line to write in the brief.

**`--replace`** is for the moment after scaffolding. A fresh `film.json` holds a template's suggestions, and a plain
`apply` would keep each of them as "the film's own answer". With `--replace`, a value the brief does not answer
(`captions.burn`, a narration budget, a glossary field) gives way to the standing rule. The diff shows every
replacement before anything is written.

**Labels have no silent default.** With no `labels` object in `film.json` and no label answers in the brief, `apply`
writes one only when the standing rules answer all five questions; a partial object is never written, because a
missing answer would read as "no label". A brief that answers some of the five keeps the labels too: its answers
stand, and a standing answer to a question it leaves open is `held` until the brief answers it. On a public film, a
standing rule that sets `rebuilt_interface` to `false` prints a warning: a visible label is the recommendation
there, and the release check will ask.

**The order in a new film.** (1) `prefs.py list` before the first question; the project does not exist yet, so run
the plugin's own copy, `<plugin>/skills/demo-video-builder/scripts/film/tools/prefs.py`. A standing rule answers a
brief field as if the requester had said it in this request, unless this request says otherwise; note it under `## Stated` as
"standing preference 3". (2) Answer the brief, then `brief.py --seed-qa --write` and `--seed-film --write`.
(3) `python tools/prefs.py apply --project . --replace --write`, with `--scope customer:<slug>` when the list holds
rules for this film's customer: a customer's rules apply only when the customer is named. When a person states a rule
that is meant to last ("from now on", "always", "never again"), add it with `prefs.py add` and say which id it got.

`--write` rewrites only files that change, with their indent, line endings and byte-order mark, one value per line
as the other tools write JSON. It also writes `out/prefs_applied.json`: the item ids, kinds and keys that are in
effect, overridden or held. The record never holds the words or the value of a rule. `prefs.delivery_lines(project)`
turns it into a short table for delivery notes, and `tools/deliver.py` and `export.py share_pack` put that table
into `DELIVERY.md` when any rule was applied (`public-release-check.md`). A project file that is not valid JSON, or holds a list where the
tools read an object, stops the whole apply with exit 1 and nothing written. So does a `--write` into a folder of
the plugin itself: its templates are public.

Removing an item does not undo what an earlier `apply` wrote; edit the project file for that.

## 5. Worked example: eight rules and the Acme sample

The maker has eight items: five for all films (a term, a spoken form, `camera=locked`, a banned phrase,
`captions=sidecar`), two for boardroom films (one in words only, one `budget=slogan=0`) and one for the customer
Acme Air (`register=boardroom`). The project is the shipped Acme sample: its brief answers `register: product`,
`product_camera: locked` and the labels, its glossary already holds the term and the spoken form, and its
`film.json` burns its captions in. The output below is the tool's own; only the hunk headers and the unchanged lines
of the two diffs are left out.

```
$ python tools/prefs.py apply --project . --scope customer:acme-air --replace
prefs apply  ~/films/acme-monday   scope: all, register:product, customer:acme-air   brief: BRIEF.md
  item  rule                                          result   what
     1  term=Acme Data Cloud; short=Data Cloud; nev…  same     glossary.json term "Acme Data Cloud" already says so
     2  spoken=SQL -> S Q L                           same     glossary.json spoken.SQL is already "S Q L"
     3  camera=locked                                 same     BRIEF.md answers product_camera "locked", as the rule says
     4  ban=single pane of glass                      add      qa.json banned_phrases + "single pane of glass"
     5  captions=sidecar                              set      film.json captions.burn: true -> false
     8  register=boardroom                            kept     BRIEF.md answers register "product": the brief decides for this film
  warn: qa.json travels in a share pack made with --with-source: keep a name that must stay private in a glossary term, not in a banned phrase

--- film.json
+++ film.json (proposed)
-  "burn": true,
+  "burn": false,

--- qa.json
+++ qa.json (proposed)
-  "self-service"
+  "self-service",
+  "single pane of glass"

1 to add, 1 to replace, 3 already so, 1 kept as the film has it, 0 held, 0 covered by a narrower rule. Nothing is written yet: run again with --write
```

Items 6 and 7 are boardroom rules and stay out of scope, because this film's brief says `product`. With `--write`
the two files change, and `out/prefs_applied.json` records five items in effect and item 8 as overridden by this
film. A second run changes nothing: `0 to add, 5 already so, 1 kept as the film has it`. In a project with no
glossary the first two items read `add`, and the diff shows the new `glossary.json`.

## 6. Limits

- A rule with no key is only as strong as the reader: the tool prints it, nothing checks it.
- `apply` trusts the brief it finds. A `BRIEF.md` that still holds the template's example answers counts as
  answered; fill the brief first.
- The file belongs to one person on one machine. To share rules in a team, pass the file by hand or point
  `FDE_DEMO_BUILDER_PREFS` at a private shared file outside any repository.
- The narration budgets are written under the nine device ids listed above; the narration lint is what reads them.
- There is no rule kind for names that must never be on screen. That list is written into each film's brief
  (`## Never on screen`), which stays out of a share pack (`generic-cut.md`).
- A customer's rules apply only when `--scope customer:<slug>` is passed to `apply`: nothing in the project
  remembers the customer.

Selftest: `python tools/prefs.py --selftest` (a second or two: every rule kind with values that must and must not
parse, add / list / remove, duplicates and contradictions, scopes, apply as a dry run and with `--write`,
`--replace`, the brief's answers when it gives all five labels and when it gives three, a second apply that changes
nothing, files that cannot be read, a 5.2.6 project that is left byte-identical, the same key names and value shapes
as `tools/brief.py`, and the same nine device ids as `narration_lint.py`).
