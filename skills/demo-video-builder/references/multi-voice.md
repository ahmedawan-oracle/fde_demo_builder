# Multi-voice narration (v2)

A **cast** gives each job in a film its own voice: the story, a person's question, the product's answer. This
reference covers casting, the placed-beat method for re-voicing a recording, and the failure modes that actually
bite.

The default is a warm two- or three-role cast, for a film that has two or three jobs to do. A film with one job
has one voice. A voice change marks a story function, never variety.

How the lines are written, and which voices narrate, is in `narration-writing.md` (sections 5 and 10). The order
of work is the same for every cast: draft the script, run `python narration_lint.py`, read it aloud in order,
record that with `python narration_lint.py approve --by "<name>"`, and only then synthesize. In a project whose
`qa.json` carries a `narration` block the generator refuses a script that fails the check, and honours
`require_signoff`. List the voices that do not narrate (people in the film, typed questions, the product's own
answers) under `qa.json` `narration.verbatim_voices`; without the list the voice with the most words is taken as
the narrator and every other voice as verbatim. A guide narrates too: for the cast below the list names the
character only, because with no list only one of the two narrating voices is counted.

## Casting

Two or three voices, each with a *job* — not voices for variety's sake:

| Role | Job | Good default |
|---|---|---|
| **Narrator** | the problem story, the turns, the close | `en-US-AndrewNeural` `+3%` |
| **Guide** | the product walkthrough; names each screen before reading anything off it ("This is the station map in Acme Console.") | `en-US-AvaNeural` `+4%` |
| **Character** | one persona with 1–3 short lines: an operator call, an exec question, a system refusal | `en-US-ChristopherNeural` `+2%` |

Edge TTS remains the zero-OCI-dependency default and sends text to Microsoft. With explicit cloud-TTS approval, OCI Speech
`TTS_2_NATURAL` can supply natural voices and authoritative word marks; see `oci-speech.md`. Do not silently fall
back between providers because a voice change alters duration, word timing, pronunciation, and the approved media
provenance.

A generated voice is allowed by default for internal and customer showings only; its publishing terms are not
confirmed. A free read-aloud client gives no licence to publish what it speaks. For a public film, a person
records that the service terms allow it (`python tools/ledger.py voice --confirmed-by NAME --terms-url URL`), or
the film is voiced with a licensed engine; the `voice licence` row fails otherwise (`public-release-check.md`).

Rules that held up across productions:

- **The character never explains the product.** One line a person on a radio would really say ("Twelve alerts
  came in overnight, and I have one crew.") does more than a paragraph. Give explanations to the guide.
- **Hand the narrative *turns* to the narrator** even mid-walkthrough — the voice change
  itself signals "this is the important part".
- **Christopher reads ~10% slower** than Andrew/Ava at the same rate setting. Give his
  beats ~15% more budget or shorter lines. Slow spots that keep overrunning after two
  auto-bumps need a shorter line, not a faster rate (+16% starts to sound rushed).
- **One line can carry its own speed.** A phase may set `"rate": "-8%"` (for an OCI Speech voice, `"tempo"`),
  which replaces the rate of its voice for that one line. The shipped sample slows its second opening line this
  way: fifteen short words that the narrator's own rate reads at just over three words a second, where the pace
  check warns.
- **Radio treatment** (`radio: True`) — bandpass 320–3300 Hz + slight drive — sells field
  radio / dispatch moments. Don't use it for office characters; it reads as "walkie-talkie".
- TTS reads long IDs and case numbers *very* slowly. "Case A B C one two three four" can eat
  4 seconds. Say what the thing is ("The storm case is open.") and show the full ID on screen. Decide once
  how an identifier is spoken, and keep it.

## Word timestamps (the sync backbone)

`gen_vo_multivoice.py` requests `WordBoundary` events from Edge TTS or word speech marks from OCI Speech and saves
per-word marks `{t, d, w}` (the start, the engine's own length of the word, and the word) to
`vo/<name>_words.json`. Three facts to rely on:

1. **Same text + voice + speed reproduces stable audio and word times for a locked provider.** Cache and preserve
   the approved voice files; do not assume two providers or model revisions are interchangeable. You can
   re-render a scene without regenerating VO and nothing drifts.
2. **A line is sent once, and a take is checked whole** (v5.3). A phase keeps the take it holds
   (`vo/<name>_takes.json` is the record), `vo/.cache` keeps one take per signature, and only a line with no take
   is sent; `--refresh` sends every selected line again. Before a take is used, its word marks must reach the end
   of the line and its audio must be as long as the words need. A cut-off take is asked for again, four tries in
   all, and if it is still not whole the run stops with the scene's files as the last full run wrote them. The
   track `vo_<name>.mp3` is replaced only when the new mix differs from it, so a run that changes nothing leaves
   the file and its time as they were.
   Narration made before v5.3 has no record of its takes, so a plain run sends every line once and can move a
   film whose picture is cut: there, name the phases to `python tools/revoice.py <scene> <phase> --hold`.
3. **Hyphenated phrases are ONE token.** "twenty-three-point-five" arrives as a single word —
   the scene's `wt()` helper strips non-alphanumerics, so look it up as
   `twentythreepointfive`. When in doubt, print the tokens from the words JSON.

The generator's checks before the first line is sent, its take cache, and re-voicing on a held clock
(`python tools/revoice.py <scene> --hold`) are in `takes-and-revoice.md`. A wording change after the picture is
keyed is a locked revision: check it first with `python narration_lint.py --against <the script the picture was
cut to>` (`narration-writing.md` section 9). After a re-voice, run `python tools/ledger.py adopt`: in a project
that keeps a media ledger `revoice.py` names that step, because the ledger's record of the narration track is
stale until then and the QA row `media ledger` fails on it.

## Placed beats: re-voicing a screen recording

The v1 pipeline fits footage to VO. The v2 `PLACED` mode does the reverse — it pins narration
to a recording that keeps its original timing, so cursor movement and UI reveals stay in sync:

1. **Find the cut boundaries.** Extract 1 fps frames around candidate points
   (`ffmpeg -ss A -to B -i rec.mp4 -vf fps=1 f_%02d.jpg`) and pick the exact second the
   screen content changes. Transcribe the original audio (faster-whisper) to get every
   original narration beat's start time.
2. **Offsets**: `at = original_beat_start − cut_start`. Because the original narration was
   already aligned to the screen, placing new lines at the same offsets keeps them aligned.
3. **Budgets**: `budget = next_beat_at − this_beat_at − 0.3`. The generator re-renders an
   overrunning beat up to twice at +7% rate each, then WARNs. On a WARN: shorten the line
   first; shifting the beat (if the target screen lingers) is the fallback — 1–1.5 s of
   drift is usually invisible. A beat that still runs more than 0.05 s into the next one, or past the
   segment `length`, refuses the segment (`REFUSING: narration timing overlap`) before any file is replaced.
4. **Verify placement** without listening:
   `ffmpeg -i vo_<seg>.mp3 -af silencedetect=noise=-38dB:d=1.2 -f null -` — each
   `silence_end` should match a beat's `at` (±0.2 s).
5. **Mux**: cut the recording video-only (add fade in/out), then map the placed VO over it
   with `apad` + `-shortest` (exact commands in `assemble.example.sh`).

## Levels

Don't loudnorm per beat (it pumps). Level-match the cast within about 2 dB, then apply one
`loudnorm=I=-16:TP=-1.5:LRA=13` on the **final concatenated mix** and spot-check with
`volumedetect` at a few points per segment — means within ~2 dB of each other is done.
The radio filter chain already compensates its own level.

## QA that catches real bugs

- `silencedetect` offsets vs the beat map (above) — catches placement mistakes.
- One QA still per beat at `at + 1s` over the recording — catches "line lands on the wrong
  screen" (wrong cut boundary math) which audio checks can't see.
- Listen to the first 20 seconds of every **voice transition** — clipped starts mean a beat
  overlaps the previous one's trailing silence (the generator refuses an overlap of more than
  0.05 s, measured on the MP3 length, which includes the provider's tail of about 0.5 s).
- On a finished film, the QA rows `voice heard` and `voice sync` (v5.3) transcribe the film with a local speech
  model and hold it against the script word by word and against its own narration track. They list the places
  worth a listen; they do not replace listening (`voice-check.md`).
