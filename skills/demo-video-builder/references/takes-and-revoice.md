# Takes and re-voicing - each line is sent once, checked whole, and re-voiced without moving the clock (v5.3)

Code: `scripts/gen_vo_multivoice.py`, `scripts/tts_providers.py`, `scripts/gen_vo.py`, `tools/revoice.py`.
How the lines are written is in `narration-writing.md`; casting and placed beats are in `multi-voice.md`; the
spellings kept in `pronunciation.json` are in `voice-check.md`; a second script file is in `second-language.md`.

## Before a line is sent

`python gen_vo_multivoice.py [scene ...]` reads every selected scene first. Nothing leaves the machine until
all of this holds:

| Step | What stops the run |
|---|---|
| command line | a scene name that is not in the script, or an option the generator does not know (exit 2) |
| structure | a phase with no text, with a voice that is not in `VOICES` or does not normalise, with a name that cannot be a file name, or with the name of another phase of its scene; a scene name that is not text or cannot be a file name, a scene with no phases, a name that is both a scene and a placed segment; a `gap`, `pad`, `pause`, `at`, `budget` or `length` that is not a number; with `--script`, a scene name that `vo_script.py` has too |
| narration check | in a project whose `qa.json` has a `"narration"` block: a failing finding of `narration_lint.py`, a `narration_lint.py` that is missing, a `qa.json` that cannot be read. A finding is fixed in the script or waived in `narration.waive`; no option skips the check. Without the block the run prints one line with the count and carries on |
| sign-off | `narration.require_signoff: "require"` with a sign-off that is missing, stale or delegated. `"warn"` prints a line. `--autonomous` waives the sign-off and nothing else. The sign-off is kept per script file, so a file given with `--script` needs its own |
| locked mode | `narration.mode: "locked"`: a cue word of the picture that is no longer in the text of its phase. The scene of a second language is not checked this way |
| `pronunciation.json` | a phase that opens on a `bad_initial` word of its voice; a file that cannot be read or is not in the shape the generator reads |

With a `pronunciation.json`, each whole-word use of a written form in `say` is sent in its spoken spelling
("SQL" goes out as "S Q L") and the word marks keep the written form, so captions and `wt('nb', 'SQL')` read
the line as it is written. The narration check reads each line as it is sent: a written form that `say` lists
for the voice of the line (the `all` block, or the block of that voice by role or by voice id) is not an
`unspeakable` finding, and the line keeps the written form. A form that only `glossary.json` lists (`spoken`,
or a term's `say`) is not replaced by the generator and still fails the check: write the spoken spelling in
the line, or list the form under `pronunciation.json` `say`.

## Takes

- **Signature.** sha256 of the text sent, the provider, the voice, the model, the language, the rate or tempo
  and the radio flag. White space does not count. A profile name, a config path, a region or an auth mode is
  never part of a signature or of a cache record. A phase may carry its own `"rate"` (Edge) or `"tempo"` (OCI
  Speech, 0.75 to 1.25), which replaces the speed of its voice for that one line and is part of the take's
  signature.
- **Where a take comes from**, in this order: the phase already holds it (`vo/<scene>_takes.json` is the
  record) and it is left untouched; `vo/.cache/<signature>.mp3` with its word marks; the provider. `--refresh`
  sends every selected line again. `vo/.cache` can be deleted at any time: the takes in place stay.
  `tools/clean.py` lists nothing under `vo/`, so the cache is removed by hand (`disk-and-cleanup.md`).
  Narration made before v5.3 has no record, so its first run on v5.3 sends every line once.
- **Whole takes.** The word marks hold at least 80 percent of the line's letters and digits and, when they
  follow the line letter for letter, reach its last word; the audio ends no more than 0.2 s before the last
  mark does; the audio is at least 0.12 s a word long (0.05 s a character in a script written without spaces).
  A take that fails is asked for again, four tries in all, and each try prints its reason
  (`retry 1 for film_nb.mp3: the word marks stop at "for", before the last word of the line`). Then the run
  stops with `REFUSING`, and the scene keeps the files of its last full run.
- **Word marks** are `{"t", "d", "w"}`: start, length and word. `d` is the engine's own figure and is left out
  when the engine gives none. Captions end a word by their own window rule unless `captions.json` asks for
  `"grouping": {"wordEnds": "engine"}` (`captions-and-overlays.md`).
- **Draft phases** (`"draft": True`) are voiced and listed under `"draft"` in `vo/<scene>_phases.json`.
- The takes, the track, the clock and the record of a scene are replaced together, after every take is whole
  and the track is mixed. The track `vo_<scene>.mp3` is replaced only when the new mix differs from it, so a run
  that changes no take and no start leaves the file and its time as they were. The clock, the word marks, the
  record and the scene timing are written each time, with the same bytes when nothing changed.
- A track that cannot be replaced (a player holds it open) stops the run with all of them as they were. A run
  that stops after that, while it replaces the rest (a take another program holds open, a full disk, Ctrl-C),
  leaves the record saying so: `vo/<scene>_takes.json` lists the phases whose take the run replaces under
  `"unfinished"`. The next run puts those takes in place again and writes the track, the clock and the scene
  timing again; nothing is sent again while `vo/.cache` holds the takes. On a held clock that next run is one
  of `tools/revoice.py` (below). `python build_film.py` does not build a film while the record of its narration
  says `"unfinished"`: it stops before it reads the film's clock, with one `REFUSING` line that names the scene,
  the phases and both commands.

`gen_vo.py`, the single-voice flow, reads every beat first and checks each take the same way when
`tts_providers.py` sits beside it. It keeps no cache and does not run the narration check.

## Re-voicing a film whose picture is cut

```
python tools/revoice.py <scene> [phase ...] --hold [--airs phase:seconds] [--dry]
```

Only the phases whose signature changed are voiced. Every other phase keeps its MP3 untouched and its word
times as they are. The length of a line is the length of its take, which includes the silence the provider
leaves after the last word (about half a second).

| Option | Effect |
|---|---|
| `--hold` | every phase keeps its start and the narration keeps its length; the change in length goes into the silence after the line. A line that would end more than 0.05 s after the next phase starts, or after the end of the narration, overruns: it is listed, nothing is written, exit 1 |
| `--airs nb:0.3` | with `--hold`: the phase after `nb` starts 0.3 s after `nb` ends; everything later keeps its start. Works with no changed line too, and then makes no speech |
| no `--hold` | the clock is worked out again as the generator does it, and the phases that move are listed. On a held clock this takes `--reflow` |
| `--dry` | voices the changed lines into `vo/.cache`, prints the clock, writes nothing else |
| `<phase ...>` | look at these phases only. Needed for narration made before v5.3, which has no record of its takes; a phase that a stopped run left unfinished is re-voiced whether it is named or not |
| `--refresh` | a new take of a named phase whose line did not change |
| `--script FILE`, `--project DIR`, `--autonomous` | another script file (a second language), whose own sign-off is the one asked for: a name that is not a full path is looked for in the project first, and in the working folder only when the project has no file of that name; the project folder (default: the working folder); waive the read-aloud sign-off, as on the generator |

A placed segment (`PLACED` in `vo_script.py`) is not handled by `revoice.py`: its beats are pinned already,
and the generator sends only the beats that changed.

### Worked example (fictional Acme Freight)

A film of four phases; the line of `nb` gets two words longer. The first run exits 1, the second 0.

```
$ python tools/revoice.py film --hold --dry
[film] 1 of 4 phases re-voiced (1 sent to the provider, 0 from vo/.cache), 3 kept as they are
   nb             4.40 s  (was   3.60, +0.80)
   narration 17.800 s as before
   OVERRUN  nb ends 0.30 s after ask starts. Shorten the line, raise its rate by 5 percent at most, give it room with --airs, or run without --hold and let the later phases move.
   nothing was written; the new takes are in vo/.cache

$ python tools/revoice.py film --hold --airs nb:0.3
[film] 1 of 4 phases re-voiced (0 sent to the provider, 1 from vo/.cache), 3 kept as they are
   nb             4.40 s  (was   3.60, +0.80)
   ask          starts 0.30 s after nb ends (was 0.50)
   moved: ask +0.60 s
   narration 17.800 s as before
   written: vo_film.mp3, vo/film_phases.json, vo/film_words.json, vo/film_takes.json, scenes/timing_film.js
   Picture events keyed to words of nb, ask have new times; events keyed to the other phases are where they were.
   The clock is held: gen_vo_multivoice.py leaves this scene alone, and refuses once a line changes, until --reflow.
```

After a re-voice, run the cue check and render the stretches of the phases the report names
(`span-render-and-review-sheets.md`). The rest of the picture still fits.

Neither `tools/revoice.py` nor the generator writes the media ledger. After narration is voiced again, run
`python tools/ledger.py adopt`: the track `vo_<name>.mp3` and the changed takes have new bytes, and the QA row
`media ledger` fails on a stale record (`stale vo_<name>.mp3`) until then. In a project that keeps a media ledger
(the file `film.json` `"ledger"` names, else `media.jsonl`), `revoice.py` ends a run that wrote files with the line
`next: python tools/ledger.py adopt   (the narration track changed; its ledger record is stale until then)`. The
example project above keeps none.

### A held clock stays held

After `--hold` the starts are no longer the ones the script's gap, pad and pauses give, and a plain run of the
generator would work them out again and move every phase after a changed line. So
the run marks the clock as held in `vo/<scene>_takes.json`. From then on `python gen_vo_multivoice.py` leaves
that scene alone while no line changed, and refuses, before anything is sent, once one did. Change a line with
`tools/revoice.py <scene> --hold`. On a held clock `tools/revoice.py` asks for `--hold` or `--reflow`, so that
leaving `--hold` out by mistake moves nothing. `--reflow`, on either command, lets the clock follow the script
again. The generator also refuses a held scene while its record says `"unfinished"`, and names the command that
finishes the run that stopped: `python tools/revoice.py <scene> <the phases it lists> --hold`, or the `--airs` of
that run when it replaced no take. `python tools/revoice.py <scene> --hold` with no phase named finishes it too:
the phases the record lists are re-voiced with the changed lines (from `vo/.cache`, so nothing is sent again while
the takes are there), and the track, the clock and the timing files are written again even when no line changed.
After a stopped run with `--airs` alone the track is mixed again at the starts the clock holds, and the tool says
that the `--airs` is applied only when it is given again, unless the clock holds it already.

## Exit codes and known limits

Exit codes. Generator: 0 done, 1 refused, 2 usage. `revoice.py`: 0 done or nothing to do, 1 a held line
overruns or the run was refused, 2 usage.

Known limits. No live voice was called while the whole-take rules were built: they were proven on stand-in
takes and on finished takes read from disk, so watch the first live voicing for a false "not the whole line"
(the four numbers are constants at the top of `tts_providers.py`; no option skips the check). A take cut
inside the last 0.2 s of its last word is not seen. A provider or network failure after four tries still
ends in a Python traceback.

Selftest: `python tools/revoice.py --selftest` (72 checks), and in the plugin repository
`python scripts/test_vo_generator.py` and `python scripts/test_tts_providers.py`.
