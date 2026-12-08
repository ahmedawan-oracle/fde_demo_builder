# Voiceover & sync

## Writing the narration
How a line is written is in `narration-writing.md`: the standard, the check and the read-aloud sign-off. In this
v1 flow the lines live in `demo_config.py`'s `vo` field, one per beat.

- **The check does not run in this flow.** `gen_vo.py` has no `vo_script.py` to read and no `qa.json` to switch
  the check on. Read every line aloud, in order, before you generate. A film that needs the check, the recorded
  sign-off and locked revisions is made with the multi-voice flow (`multi-voice.md`).
- **Never state a number that isn't visible** at that moment. If the VO says it, the frame must show it.
- **Spell numbers the way they are said** ("twenty-three point two"). For abbreviations and names there is no
  blanket rule: test the spelling for the voice and keep the one that was heard right. Put another word in front
  of a number that opens a line. The multi-voice flow records tested spellings in `pronunciation.json`
  (`voice-check.md`); `gen_vo.py` sends each line as it is written.
- **Keep a beat short**, so the footage time-fit stays near 1.0× (no slow-motion).

Regenerate after edits:
```
python gen_vo.py
```

`gen_vo.py` reads every beat before it sends anything: an `id` that can be a file name and is used once, a `vo`
that is text, `VOICE`, and `RATE` as a signed percentage. One problem stops the run before any text leaves the
machine. With `tts_providers.py` beside it, it checks that each take is the whole line; a cut-off take is asked
for again, four tries in all, and if it is still not whole the beat's MP3 is left as it was. That check measures
the take with ffprobe.

## How sync works
`build.py` sets each beat's on-screen duration to `vo_duration + 0.4s` and time-fits the footage to it:
```
factor = (vo_dur + 0.4) / footage_dur
setpts = factor * (PTS - STARTPTS)
```
- `factor ≈ 1.0` is ideal (natural speed). 0.85–1.15 is fine.
- The narration is delayed 150 ms (`adelay=150`) so it doesn't start on the very first frame, and padded so
  the beat ends ~0.25 s after the voice.

## When footage is shorter than the VO
Don't stretch heavily (looks like a stall). **Freeze-hold** the last frame instead:
```python
dict(id="answer", spans=[(609, 620)], freeze=8.0, ...)
```
This plays the real footage, then holds the fully-rendered answer while the voice finishes — which reads as
"let the result land." Prefer freeze whenever `factor` would exceed ~1.3 (`build.py` warns above 1.5). A long
freeze is a stretch where nothing happens: the remedy is a shorter line, not a `zoom` over the frozen frame.

## Keep the answer on screen during its numbers
Structure beats so the answer renders early and stays visible (or is frozen) through the number-heavy part
of the narration. If the VO cites three figures over 8 seconds, all three must be readable for those 8
seconds — scroll the footage so it settles on them, or freeze on the frame that shows them.

## Opener/outro sync
For animated bookends, time the animation beats to VO word anchors. Transcribe the bookend VO with
faster-whisper to get word timestamps, then set the scene's `setTimeout`s to match. See `opener-outro.md`.
