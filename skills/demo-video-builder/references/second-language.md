# Second-language narration - one edit, one clock per language (v5.3)

A film can be delivered with its narration in a second language without cutting the picture again. The edit stays
keyed to words of the source narration. The target-language script is voiced with the same phase names, and
`tools/lang_clock.py` re-times every source cue word onto the target voice, so each shot start, scroll and marker
lands where the second language says the same thing. `gates/variant_gate.py` checks the result. v5.3 also makes
word cues and captions work in any script: `wt()` and `check_cues.js` compare the letters and digits of every
writing system, and the caption lane phrases scripts that are written without spaces.
Code: `tools/lang_clock.py`, `gates/variant_gate.py`, `check_cues.js`, `lib/timeline.js`, `lib/captions.js`,
`tools/captions_ass.py`. Every example below is fictional (Acme Utilities).

## Which case is yours

| You need | What changes | Use |
|---|---|---|
| subtitles in another language under the narration you have | captions only | the translated sidecar: `references/customer-proof-film.md`, "Localized captions" |
| the narration itself in another language, on the same edit | the voice and the clock; no cue is rewritten | a variant: this page |
| a film written and voiced in another language from the start | nothing in the edit | cues and captions in any script: "Check the cues" and "Captions" below |

## What a variant shares and what it owns

| Shared with the source film | Per language |
|---|---|
| `scenes/shots.js`, the scene, `seams.json`: every `wt('phase', 'word')`, every highlight cue | the script (`variants[].script`), its voices and its takes |
| the footage clips, stills and pages | `vo/<name>_<lang>_phases.json`, `vo/<name>_<lang>_words.json`, `vo_<name>_<lang>.mp3` |
| the phase names and their order | `vo/<name>_<lang>_cues.json`, `scenes/timing_<name>_<lang>.js` (the clock) |
| the claims' sources | the claim wording, required lines and banned phrases in that language; the output file |

The variant is longer or shorter than the source film, because the clock is the target narration. Everything keyed
to a word or a phase follows the clock: shot starts, scrolls, markers, seams. A time typed in seconds does not. A
moving clip (`seq`) plays at its recorded speed and holds its last frame when its shot got longer, so look at long
moving shots in the variant before you accept it.

`film.json`:

```json
"variants": [ { "lang": "ja", "script": "vo_script_ja.py", "output": "out/Acme_Overloads_JA.mp4" } ]
```

`lang` is letters, digits and hyphens (`ja`, `pt-BR`). Optional keys: `name` (the variant's film name; default
`<name>_<lang>`) and `anchors` (a file; see below). `script` may be left out when the scene `<name>_<lang>` is written
in `vo_script.py` itself. Without `output` the variant is written to `out/<name>_<lang>.mp4`, never over the source
film. A film with no `variants` is untouched by everything on this page.

## 1. Write the target script

- **The same phase names, in the same order,** in a scene named `<name>_<lang>` (`film_ja`). A scene named like the
  source would overwrite the source film's narration files when it is voiced: the generator and `tools/revoice.py`
  refuse a scene or segment that `vo_script.py` names too, and the tool and the gate report it. A script file of its
  own defines `VOICES` and `SCENES`; it may leave `PLACED` out. It may stand alone or build on the source script
  (`from vo_script import ...`).
- **Keep the source order of figures and items inside a line.** The picture marks "forty-two", then "nine", then
  "hospital". If the target line says them in another order, one of those marks cannot be kept ahead of another and
  behind it at once. Word order between the figures is free.
- **Spell numerals and abbreviations the way the target voice should say them.** The written form goes in the
  phase's `"caption"`.
- **A fluent reader reviews it before it is voiced**, against the source lines and the screens: every figure, every
  name, the register. A clean tool run says nothing about meaning. The reader reads it aloud and the sign-off is
  recorded for that script file: `python narration_lint.py approve vo_script_ja.py --by "<name>"` writes
  `vo/script_approval.vo_script_ja.json` and leaves the sign-off of the source script in place. `python
  narration_lint.py vo_script_ja.py --lang ja` checks the script for structure, sentence length, the glossary,
  banned phrases and the pronunciation lists; the English cadence rules are not applied
  (`references/narration-writing.md`).

`python tools/lang_clock.py --lang ja --check` compares the two scripts before any voice exists: it prints whether
the target script keeps the source phase names, then stops with exit 2, because there is no narration to time yet.

## 2. Voice it

Voice the scene `<name>_<lang>` with the generator, from the variant's script file:
`python gen_vo_multivoice.py --script vo_script_ja.py film_ja` (with the scene written in `vo_script.py` itself:
`python gen_vo_multivoice.py film_ja`). It writes the takes, `vo/film_ja_phases.json` and
`vo/film_ja_words.json` (what the voice really says, token by token). It also writes `scenes/timing_film_ja.js` with
those tokens; step 3 replaces that file.

The generator reads the variant in its own language: the `lang` of the `film.json` variant whose `script` is the
file given, or whose scene name (`name`, else `<name>_<lang>`) is the scene. It does not look for the picture's cue
words there, and with `narration.require_signoff` it asks for that script's own sign-off. Change a line later with
`python tools/revoice.py film_ja --script vo_script_ja.py --hold`, then make the clock again (step 3): the re-voice
writes `scenes/timing_film_ja.js` with the voice's own tokens (`references/takes-and-revoice.md`).

## 3. Make the clock

```
python tools/lang_clock.py --lang ja            # writes the clock; exit 1 when an anchor does not hold
python tools/lang_clock.py --lang ja --scene    # and the variant's scene file (step 5)
python tools/lang_clock.py --lang ja --check    # the same report, nothing written
python tools/lang_clock.py --lang ja --list risk    # the source words and the target tokens of a phase, with times
python tools/lang_clock.py --lang ja --template     # an anchors row for every cue word the picture uses (needs node)
```

The clock is the source words, in their order, with times on the target narration. It is written three times:
`vo/<name>_<lang>_cues.json`, `scenes/timing_<name>_<lang>.js` (what the scene loads) and its node twin
`scenes/timing_<name>_<lang>_data.js` (what `check_cues.js` and the timeline export read).

**How a word is placed.** Inside its phase, by a map from source seconds to target seconds made of straight pieces.
With no anchor a word keeps its relative position: `t' = t x target duration / source duration`. An anchor pins a
source word to the moment the target voice starts the text that says the same thing; between two anchors, and from
the phase edges to the nearest anchor, the map is a straight line. The map never goes backwards, so the source
words keep their order and every cue that resolves in the source film resolves in the variant.

**Why anchors.** Measured on two delivered two-language films (English and Japanese, 171 anchors): a pinned cue sat
0.33 s and 0.53 s (median) from its relative position, 1.2 s and 1.9 s at the ninetieth percentile, and up to 4.9 s;
46 percent of the anchors moved their cue by more than half a second. A marker that is a second early is on the
wrong words. Phases stretched by 0.89 to 1.53 inside one film, so no single factor places a word. Run on those two
films (1,438 words), the tool gave the same clock, to the millisecond, as the one they were delivered with.

**anchors.json**, one section per language (or `anchors_<lang>.json`, or the variant's `anchors` file, holding one
section on its own):

```json
{ "ja": { "risk": [ ["Forty-two", 1, "四十二台", 1], ["nine", 1, "九台", 1], ["hospital", "病院"] ] } }
```

A row is `[source word, n, target text, n]`, or `[source word, target text]` for the first occurrence of both.

- The source word is one token of the source phase, compared the way `wt()` compares.
- The target text is compared with the phase's spoken tokens, letters and digits only: whole tokens, one or several
  in a row, and `n` counts those. `八件` is the token 八件, not the end of 二十八件. `--list` shows the tokens.
- Only when the text is nowhere a whole token, and the script is written without spaces, is it looked for inside
  tokens; the moment is then taken inside the token by its share of the characters and the report says so. In a
  script written with spaces the text must be whole tokens: `ein` is never found inside `eine`.
- A row with an empty target text is not filled in yet and is skipped. `--template` writes such rows.

Pin every highlight cue (`cue: [...]`, `until: [...]`), and every `wt()` that puts a figure or a name on screen.
A cue that only starts a shot can usually stay unpinned.

**What the tool reports.** Each is a finding and exit 1; the files are still written from the anchors that hold.

| Finding | Meaning | Fix |
|---|---|---|
| missing | the source word or the target text is not spoken that often in the phase | correct the row; `--list` shows what is spoken |
| out of order | the target says two pinned things in the other order; the largest set of anchors that keeps the order is used and the rest are dropped by name | rewrite the target line, or remove one anchor |
| duplicate | one source word is pinned twice | remove a row |
| unknown phase, bad row | the file does not match the narration | correct the file |

Phases that differ between the two narrations (a name missing on either side, another order) stop the tool and
nothing is written: a cue on a missing phase has no time at all.

## 4. Check the cues

`node check_cues.js scenes/timing_film_ja_data.js scenes/shots.js scenes/film.html seams.json` runs the cue check on
the variant's clock. `python build_film.py` runs the check in its preflight for a `--variant` build and for a film
that sets `product_camera`; a film with neither is not checked by the build, as on 5.2.6. The check itself changed
in v5.3, for every film:

- The occurrence is honoured: `wt('close', 'One', 3)` fails when the phase says "One" twice. 5.2 passed it and the
  scene fell back to the phase start. On a film with a camera policy such a cue in `seams.json` or `reveals.json`
  also stops the export (`seam cue wt(ask, the, 3) does not resolve: the phase says the word 2 times`); without the
  key it lands on the phase start as before.
- A double-quoted phase is read, and so are `cue: ['phase', 'word', n]` arrays in either quote style.
- Words are compared by the letters and digits of any script, so a cue word that is not spoken fails in every
  language. In 5.2 every non-Latin word compared as empty and matched the first non-Latin token.
- Words of a literal list are read: `['One', 'answer'].map(w => wt('close', w))` and
  `[['One', 1], ['One', 2]].map(([w, n]) => wt('close', w, n))`.
- `until: ['phase', 'word']` is checked like `cue:` when `film.json` sets `product_camera` (the `film.json` beside
  `check_cues.js`, or `--film <file>`). A film without the key is checked as before.
- A trailing comma after the word or the occurrence, as a formatter writes it, is read as written.
- A call it cannot read (a variable phase or word) is listed as `NOT READ`, and one whose occurrence is an
  expression as `READ IN PART`. Neither fails the check: it is a cue nobody verified, and the last line counts them.
- Inside a comment nothing is new: a single-quoted call there still has its word looked up, as in 5.2.6, and the
  new shapes are taken for prose. A project that uses only the shapes 5.2.6 read, and asks for no occurrence its
  phase does not reach, gets the line it always got.

`lib/timeline.js`: for a cue and a token written in ASCII, the cue holding a letter or a digit, the comparison is
the 5.2 rule, and in a phase whose tokens are all written in ASCII the time is the one 5.2 returned (5,796 lookups
compared in the selftest). Two things differ from
5.2, and the cue check names both as unresolved. A cue with no letter or digit (`'&'`) matches only a token spelled
exactly the same; 5.2 took the first token that had no ASCII letter or digit, whatever it was. A letter outside
ASCII now counts: `'café'` finds the token café as before, `'caf'` no longer does, and a cue typed with an ASCII
apostrophe does not find a token written with a letter-like mark such as the ʻokina. `TX.find(phase, word, n)`
returns the index of the word, or -1; `TX.wt()` still falls back to the phase start.

## 5. Build and check the variant

Build it as the film `<name>_<lang>`: `python build_film.py --variant ja`, then `python qa_film.py --variant ja`.
The build makes the clock again, refuses while an anchor does not hold, and writes the variant's scene,
`scenes/<scene>_<lang>.html`: the source scene with one thing changed, the timing file it loads
(`timing_film.js` becomes `timing_film_ja.js`). The scene must therefore load `timing_<name>.js` in exactly one
script tag. The variant scene is a generated file, like the clock; never edit it. By hand the same two steps are
`python tools/lang_clock.py --lang ja --scene`. The variant's narration files, its output and its QA inputs follow
from its name; the picture, the clips and the seams are the source film's.

The build also refuses while the target is not voiced or the target script has lost a phase. It leaves out, for a
variant, the exports, the chapter files (`out/chapters.*` stay the source film's), the storyboard check and truth
pass, the wording sheet and the sound sheet. The other keys of the variant's entry in `film.json` replace the
film's own while it is built and checked, `max_length_s` and `tail` included.

`python qa_film.py --variant ja` checks the film `<name>_<lang>`: its script, the `vo/<name>_<lang>_*` files and
its output. It stops with one line when `film.json` has no such variant, the script file is missing, the script
has no scene of that name, or the scene does not load `timing_<name>.js` in exactly one script tag. QA makes
neither the clock nor the variant's scene; the build does. What the rows do on such a run:

| Rows | On a variant run |
|---|---|
| `narration lint`, `narration devices`, `narration terms` | pass with a note: the rules are English, a fluent reader reviews the script |
| `narration signoff` | judged: it reads the sign-off of the variant's own script (`vo/script_approval.<stem>.json`) and applies `require_signoff` |
| the sound rows of the audio and effects gates | measured on what the voice says (the target tokens) |
| `narration pace` | reads the variant's script; a phase written without spaces is paced in spoken characters a second: a WARN outside 4.0 to 7.5, a FAIL above 9.0 |
| `caption shape`, `caption timing` | a phrase cue is one phrase shown whole: its line is held to the character limit in display cells |
| `voice heard`, `voice sync` | read the voice's own word times and the variant's script; the variant's `voice_check` block names the language (`references/voice-check.md`) |
| `claims listed` and the other claims rows, `labels policy`, `screen terms`, `cutdown joins` | read `vo_script.py`, the source script: the wording of the target language is not checked by them |

Three rules follow from one project folder holding several films:

- A build writes `out/timeline.json`, `out/camera_curves.json`, `out/caption_groups.json` and
  `scenes/captions_data.js` for the film it builds. Check a film after its own build, not after the build of
  another language. QA stops when `out/timeline.json` was exported for another film of the project and names the
  command that builds the right one.
- A variant run and a run on the source film write the same `out/qa_report.json`; a variant run adds `"variant":
  "<lang>"`. The delivery and release tools compare the report's film with the film in hand, so run QA last on the
  film that is delivered next.
- `qa.json` may carry `"variants": {"ja": {...}}`. Its keys replace the top-level keys whole while that variant is
  checked: the claims file, the required and banned phrases, any gate's own block. A block given there is not
  merged with the film's block, so it repeats what it still needs.

A QA run on the source film judges the colour of every variant that is built as well: at its `output`, or at
`out/<name>_<lang>.mp4` when the entry names none (`references/delivery-colour.md`).

The gate row **`variant cues`** runs with every full QA run of the project (it is not part of the picture or the
words profile). For each variant in `film.json` it recomputes the clock from what is on disk and fails when

- the two narrations do not have the same phases in the same order, or the target script drops or adds a phase;
- an anchor does not hold (the findings above), with the row named;
- the three clock files are missing or stale. They go stale when either narration is voiced again, when the
  anchors change, and when the generator rewrites the timing file with the target tokens. The detail names the first
  word that moved and the command: `python tools/lang_clock.py --lang ja`;
- a cue of the picture does not resolve on the target clock, or two cues change places.

It warns (`warn:`) in four cases:

- a highlight cue has no anchor;
- a seam or reveal row is timed in typed seconds (`"cut": 12.4` stays where the source film had it; `P.ask` and
  `wt('nb','counts') - 0.3` move with the clock). Seconds typed in `scenes/shots.js` or in the scene are not read;
- a variant has no narration at all yet while another film is under test. When the variant itself is under test,
  a missing narration fails;
- the variant's generated scene is not the scene as it is now, because the scene was edited after it was made or
  it was edited by hand. When the variant itself is under test that fails: its film was rendered from that file.
  Make it again with `python tools/lang_clock.py --lang ja --scene`, or build the variant again.

`qa.json`: `"variant_cues": {"unpinned": "warn" | "fail" | "off", "unvoiced": "warn" | "fail",
"files": ["scenes/film.html", ...]}`, or `false` to switch the row off. `unvoiced: "fail"` fails every QA of the
project while a listed variant has no narration. Without node the cues are not named; the clock itself is still
checked.

## Captions

| The variant shows | How |
|---|---|
| source-language captions under the target voice | nothing to do: the lane groups the clock's words, so each group appears where its cue words land. This is what a variant build burns in: in v5.3 the burned-in captions of a variant stay in the source language |
| target-language captions | sidecars from the target tokens (below), delivered beside the film; `--burn` prints the ffmpeg filter that burns the `.ass` into a copy |
| a third language | translate the source groups: `references/customer-proof-film.md` |

```
python tools/lang_clock.py --lang ja --captions scenes/captions_ja.json
python tools/captions_ass.py vo/film_ja_words.json --config scenes/captions_ja.json \
       --out out/film_ja.ass --srt out/film_ja.srt --vtt out/film_ja.vtt --font "Yu Gothic"
```

The first command writes each phase's display line (its `caption`, else its `text`) into the caption config as
`"text": {phase: line}`. The second groups the target tokens with the lane's own grouper and writes the sidecars.
That config is the variant's own and drops no phase unless you write so. Its sidecars therefore carry every line,
also where the source film drops a phase from its burned-in lane because the screen spells the words out or has no
blank part for a caption (`references/captions-and-overlays.md`).

### Scripts written without spaces: phrase cues

Japanese, Chinese, Thai, Lao, Khmer and Myanmar have no spaces to break on, and most of their glyphs are twice as
wide as a Latin letter. A phase in one of them is not grouped by words. It is split into phrases; each is a
*finished cue* (`"finished": true` in `out/caption_groups.json`): the whole phrase is shown at once, no word lights
up, and the `.ass` carries it without `\k` syllables.

| Rule | Value |
|---|---|
| a line | 16 full-width characters (a full-width character is two cells, a Latin letter one), never more than the style's own line, never more than the box |
| a cue | two lines; one line in a one-line style |
| a cue ends | at a sentence mark, or a pause of 0.5 s; inside a sentence at a clause mark (`、`, `，`, `,`, `;`, `:`, a space between two such characters) or a pause of 0.2 s |
| a line breaks, in order of preference | at a clause mark, after a particle or a verb ending, between two tokens, inside a token |
| never | a line that starts with closing punctuation, a small kana or the long-vowel mark; a line that ends on a prefix (お, 第); a break between two katakana or two Latin tokens of one name, unless nothing else fits |
| short clauses | a clause under 13 characters joins a neighbour when both fit one cue; one under 4 characters ("そして、") leans on what follows |
| timing | each token is its own timed word: a cue starts on its first token and ends on its last; no two cues are up together |

`"text"` in the caption config gives the line as it should read: punctuation, digits, written forms. It is matched
to the tokens character by character, so "42台" is timed on the token 四十二台. A stretch that differs from what the
voice says shares the time between its neighbours by character count, and so does a phase that has text and no
tokens. Without `"text"` the cues show the tokens, with no punctuation.

**By hand.** Rules of thumb cannot read a sentence. Where a break is wrong, give that phase as a list: one entry a
cue, `\n` breaking its lines.

```json
"text": { "risk": ["先週、42台の変圧器が\n定格を超えて運転し、", "そのうち9台は", "病院に電力を送っています。"] },
"unspaced": { "lineChars": 16, "minChars": 13, "lines": 2, "sentenceGap": 0.5, "clauseGap": 0.2, "maxDur": 6,
              "font": "'Yu Gothic Medium','Hiragino Sans'", "scale": 0.92 }
```

`"unspaced": false` sends every phase through the word grouper, as 5.2 did. `font` and `scale` apply to phrase cues
in the burned-in lane; name a local family that covers the script, since the style's own family does not.

Measured on three delivered films narrated in Japanese (57 to 136 cues each): no line over 16 full-width characters
(32 cells; a line with Latin words in it ran to 24 characters), no cue of more than two lines, no two cues up
together, a median of 2.6 s on screen, the shortest cue a little under 1 s and the longest 5.2 s; grouping a six-minute
film took about 0.1 s. The voice's pauses were about 0.3 to 0.4 s at a comma and 0.6 to 0.75 s at a sentence end, which is where the
two gaps come from. Tokens averaged two characters. By default a token is taken to last its share of characters at
the phase's median pace, whether or not the timing carries the engine's token length `d`, so a long numeral is not
mistaken for a pause; this is the path the three measured films used. With `"grouping": {"wordEnds": "engine"}` in
the caption config a token that carries `d` ends by it, still 0.03 s before the next token, and the cues then
break where those lengths leave air.

A phase in a script written with spaces never takes this path. The groups, the lane's markup and the files the
command line writes for such a film are those of 5.2.6: three hashes recorded from the 5.2.6 file are compared in the
selftest, and one more for the `.ass`, `.srt` and `.vtt` text. The cases whose words carry durations reproduce the
record with `"wordEnds": "engine"`; without the key they give the timing of the same words without durations,
which is the 5.2.6 window rule (`references/captions-and-overlays.md`).

### Right to left

Arabic and Hebrew are written with spaces, so their tokens group by words. The burned-in lane does not set a text
direction, so it is not the place for them: show right-to-left captions as the translated sidecar, burned by the
`burn_ass` export, where libass shapes and orders the line (`references/customer-proof-film.md`). Cues and anchors
work in those scripts as in any other.

## Length and pace

A second language does not fit the first one's length. Measured on seven delivered film versions, Japanese
narration ran 15 to 31 percent longer than the English at a voice rate of +0 to +14 percent; one film held to a
2:30 cap came out 2 percent longer only after text trims, shorter pauses and a rate of +26 percent. Counted per
phase over the phase's duration, the Japanese narration of three of those films ran at 5.3 to 5.7 spoken characters
a second (the median of each film; 4.3 to 8.5 across phases) and their English at 2.5 to 2.8 words a second.

- `max_length_s` applies to each variant: the row `length cap` judges a variant run against it, and a variant's
  entry in `film.json` may carry its own. Before the voice exists, `python tools/budget.py --script vo_script_ja.py
  --name film_ja` budgets a variant kept in its own script file; a line written without spaces is counted at 5.5
  spoken characters a second until its take is measured.
- Fit in the order of `references/narration-writing.md`: cut or merge lines first, then pauses and the tail, the
  rate last. A trimmed target line still keeps its figures in the source order.

## Exporting and delivering a variant

- `python tools/export.py --film <the variant's output>` takes the sound of a variant from its own master,
  `out/master_<name>_<lang>.wav`, which the variant build writes, else from the sound in the file, and never from the
  source film's master. Its share pack leaves out the source film's chapters, timeline and sheets. The reflow
  table follows the camera of the film built last, so reframe a variant straight after its own build.
- `tools/deliver.py`, `tools/poster.py` and `tools/release_check.py` are not wired for a variant in v5.3. The
  release check of a variant reads the source script for its sweeping words and for the sign-off. `deliver.py`
  takes the film's own delivery title unless `--title` names another, and leaves `film.json` `status` as it is when
  the file it moves is not the film itself. Deliver a variant with `--film` and `--title`, after its own QA run,
  and write its language, its reader and its listener into the delivery notes.

## What a second language still needs from people

- A fluent reader's review of the script, and a native listener for the finished voice. Record who, and when, in
  the delivery notes.
- An audio check of every take against its line (`references/voice-check.md`).
- Claims, required lines and banned phrases in that language: a figure that is right in the source line can be
  wrong in the translation. The claims rows, the label rows and the wording sheet read the source script, so no
  tool checks the wording of the target language.
- On-screen text the film authors (cards, labels, the close): the variant shows the source film's text unless the
  scene switches it.

## Limits

- The tool re-times cues. It does not translate, and it cannot tell that an anchor pins the wrong word: read the
  report, and step through the marked moments of the variant.
- A cue with no anchor is a guess by position. The gate warns for highlight cues only.
- A caption `"text"` that is not the line the voice speaks cannot be timed on the tokens. Its cues share the time by
  character count, and a cue that holds no token joins its neighbour, which can give more than two lines; the
  `caption shape` row fails such a cue.
- Phrase breaks are rules of thumb with a short list of Japanese particles and endings and of Chinese particles;
  Thai, Lao, Khmer and Myanmar break at pauses and between tokens. Check the cues and use the list form.
- Korean is written with spaces and takes the word path, which counts a wide glyph as one character: set
  `"grouping": {"maxChars": 21}` for a film in Korean.
- The phrase cues were checked on token timings and on a recording DOM, not on rendered frames. Look at the first
  frames of a film that burns them in.
- Cue words resolve in any script (section 4). Two matches inside the caption lane still compare by ASCII letters
  and digits, as on 5.2.6, for a script written with spaces: the `word` of a row in `overrides`, and the words
  handed to a hero yield. A word with no ASCII letter or digit (Cyrillic, Greek, Arabic, Hangul) compares as empty
  there, so such an override lands on the first token of its phase that has none either (the n-th with `n`), and
  a yield on such a word hides every group in its window that holds one. Check both on the frames. Phrase cues
  compare in any script.
- The rows `pair words` and `pair roster` read words that begin with a Latin letter. On-screen text in another
  script is not judged by them.

## Worked example (fictional Acme Utilities)

Source phase `risk`: "Forty-two transformers ran above their rating last week, and nine of them serve a hospital."
The picture marks `nine` until `hospital` and starts a shot on `Forty-two`.
Target line: 「先週、四十二台の変圧器が定格を超えて運転し、そのうち九台は病院に電力を送っています。」 It opens with
"last week", so the first figure is spoken 0.9 s into the phase and not at its start.

```
$ python tools/lang_clock.py --lang ja --list risk
risk
  source  Forty-two@0.10  transformers@0.60  ran@1.30  ...  nine@3.60  of@3.95  them@4.10  serve@4.35  a@4.70  hospital.@4.80
  target  先週@0.10  四十二台@0.90  の@1.60  変圧器@1.72  ...  そのうち@4.35  九台@4.95  は@5.40  病院@5.68  ...  ます@7.37

$ python tools/lang_clock.py --lang ja
LANG CLOCK  film -> film_ja (ja)
  source 14.6 s, target 19.0 s: the target runs 30% longer
  3 phases, 37 source words re-timed, 9 of 9 anchors pinned (anchors.json)
  phase stretch 1.24 (plan) to 1.42 (risk)
  the picture uses 9 cues; 6 pinned by an anchor, 3 placed by position
    risk       no anchor: serve
    plan       no anchor: planner, the
  wrote    vo/film_ja_cues.json, scenes/timing_film_ja.js, scenes/timing_film_ja_data.js

$ node check_cues.js scenes/timing_film_ja_data.js scenes/shots.js scenes/film.html
OK 9 cues all resolve

$ python gates/variant_gate.py .
  variant cues       PASS  ja: 3 phases, 37 words, 9 cues in order, 9 of 9 anchors pinned
```

With the anchor `["Forty-two", 1, "四十二台", 1]` the shot starts 0.76 s later than its relative position would put
it, on the figure. In phase `plan` the source says "replace them before they fail" and the target says 故障する前に
("before they fail") and then 交換します ("replace"). Pinning both `replace` and `fail` cannot work:

```
  FINDING  plan: 'fail' -> '故障' is out of order and was dropped: the source says it after 'replace', the target says '故障' before '交換'
```

The picture marks `replace`, so the `fail` row is removed. The Japanese sidecar of phase `risk`, from the two
commands under "Captions":

```
3
00:00:04,930 --> 00:00:09,130
先週、42台の変圧器が
定格を超えて運転し、

4
00:00:09,180 --> 00:00:13,230
そのうち9台は病院に
電力を送っています。
```

Selftest: `python tools/lang_clock.py --selftest` (72 checks), `python gates/variant_gate.py --selftest` (42 checks),
`node check_cues.js --selftest` (27 checks), `node lib/captions.js --selftest` (42 checks) and
`python tools/captions_ass.py --selftest` (needs ffmpeg with libass). The first two take between 3 and 25 s on a
laptop, depending on its load, because they start node and python a few dozen times; the other three take a second
or two. All run on fictional two-language projects in a temporary folder; the cue listing and `--template` need node.
