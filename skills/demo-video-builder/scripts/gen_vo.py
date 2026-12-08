#!/usr/bin/env python3
"""
gen_vo.py — render one narration MP3 per beat using edge-tts (neural TTS).

Reads BEATS / VOICE / RATE from demo_config.py and writes vo/<beat id>.mp3.
Run this whenever you change any beat's `vo` text, then re-run build.py.

    pip install edge-tts
    python gen_vo.py

Before the first beat is sent (v5.3) every beat is read: its `id` must be usable as a file name and must not be
used twice, its `vo` must be text, VOICE must name a voice and RATE must be a signed percentage ("+2%"). One
problem stops the run before any text leaves the machine.

Every take is checked for completeness when tts_providers.py sits beside this script: its word marks must
reach the end of the line and its audio must be as long as the words need (tts_providers.check_take). A cut-off
take is asked for again, four tries in all; if it is still not whole the run stops and the beat's MP3 is left
as it was. Without tts_providers.py the takes are written unchecked, as before v5.3, and one line says so.

The narration check of the multi-voice flow (narration_lint.py) does not run here. This flow has no
vo_script.py for it to read and sign off, and no qa.json to switch it on.

Tips for clean narration:
  - Spell numbers and units the way they should sound: "twenty-three point two newtons".
    Test how the voice reads an abbreviation before spelling it letter by letter.
  - Keep each beat's line tight; build.py time-fits footage to the VO length, so shorter VO
    = less slow-motion / freeze needed.
"""
import asyncio
import os
import re
import sys

from demo_config import BEATS, VOICE, RATE

HERE = os.path.dirname(os.path.abspath(__file__))
VO_DIR = os.path.join(HERE, "vo")
_NOT_A_FILE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def structure_problems(beats, voice, rate):
    """What would stop a run half way, found before any text is sent: one sentence per problem."""
    out = []
    if not isinstance(voice, str) or not voice.strip():
        out.append('VOICE must name a voice, for example "en-US-AndrewNeural"')
    if not isinstance(rate, str) or not re.fullmatch(r"[+-]\d+%", rate):
        out.append(f'RATE {rate!r} must be a signed percentage such as "+2%"')
    if not isinstance(beats, (list, tuple)):
        return out + ["BEATS must be a list of beats"]
    seen = set()
    for index, beat in enumerate(beats):
        if not isinstance(beat, dict):
            out.append(f"beat {index + 1} is not a dictionary")
            continue
        name = beat.get("id")
        if not isinstance(name, str) or name != name.strip() or name in ("", ".", "..") or _NOT_A_FILE_NAME.search(name):
            out.append(f"beat {index + 1}: the id {name!r} cannot be a file name")
            continue
        if name in seen:
            out.append(f'beat {index + 1}: the id "{name}" is used twice, so the second take would overwrite the first')
        seen.add(name)
        if beat.get("vo") is not None and not isinstance(beat["vo"], str):
            out.append(f'beat "{name}": vo must be text')
    return out


def _providers():
    """tts_providers.py of v5.3 when it sits beside this script, else None."""
    if not os.path.isfile(os.path.join(HERE, "tts_providers.py")):
        return None
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import tts_providers
    except ImportError:
        return None
    return tts_providers if hasattr(tts_providers, "check_take") else None


async def main():
    problems = structure_problems(BEATS, VOICE, RATE)
    if problems:
        raise SystemExit("REFUSING: demo_config.py cannot be voiced as it is. No speech was synthesized.\n  "
                         + "\n  ".join(problems))
    os.makedirs(VO_DIR, exist_ok=True)
    providers = _providers()
    if providers is None:
        print("note: no v5.3 tts_providers.py beside gen_vo.py, so the takes are not checked for completeness. "
              "Copy it from the plugin scripts folder.")
    for b in BEATS:
        text = (b.get("vo") or "").strip()
        if not text:
            print(f"skip {b['id']} (no vo text)")
            continue
        path = os.path.join(VO_DIR, b["id"] + ".mp3")
        if providers is None:
            import edge_tts
            await edge_tts.Communicate(text, VOICE, rate=RATE).save(path)
        else:
            try:
                await providers.render_voice(text, providers.normalize_voice((VOICE, RATE)), RATE, path)
            except providers.TakeIncomplete as error:
                raise SystemExit(f"REFUSING: {b['id']}: the take is still not the whole line ({error}). "
                                 f"vo/{b['id']}.mp3 is left as it was; run again, or shorten the line.")
        print("wrote", os.path.relpath(path, HERE))


if __name__ == "__main__":
    asyncio.run(main())
