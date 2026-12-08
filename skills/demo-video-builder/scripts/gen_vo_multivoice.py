#!/usr/bin/env python3
"""
gen_vo_multivoice.py — multi-voice narration with word-level timestamps (v2).

Reads VOICES / SCENES / PLACED from vo_script.py (see vo_script.example.py) and produces,
per scene or per recording segment:

  vo/<name>_<phase>.mp3          one MP3 per phase/beat (its cast voice)
  vo_<name>.mp3                  the assembled track for that scene/segment
  vo/<name>_phases.json          {"total": s, "phases":[{"name","start","dur"}]}, plus "draft": [names] when
                                 phases are marked `"draft": True` (written before their take exists)
  vo/<name>_words.json           per-phase word marks [{"t","d","w"}]: start, length and word (for word-synced
                                 animation and captions); "d" is the engine's own figure
  vo/<name>_takes.json           the signature of the take each phase holds (tools/revoice.py reads it)
  vo/.cache/<signature>.mp3      one take per signature, with its word marks in <signature>.json
  scenes/timing_<name>.js        window.PHASES / window.WORDS for b-roll scenes (SCENES only)

Two kinds of narration:

  SCENES  — sequential: phases play back-to-back with a small breath gap. Used for
            animated b-roll (openers, interstitials, finales). The scene HTML loads
            timing_<name>.js and keys every animation to spoken words (see
            references/broll-scenes.md).

  PLACED  — beats pinned to fixed offsets over a silent bed, so narration lands exactly
            on the on-screen action of a screen recording you re-voice. Each beat has a
            time `budget`; if the rendered audio overruns it, the beat is re-rendered a
            notch faster (up to twice) and a WARN is printed if it still doesn't fit.
            Overlapping beats or audio beyond the segment end refuse assembly before any file is replaced.
            (See references/multi-voice.md for how to derive offsets and budgets.)

Usage:
    pip install edge-tts
    python gen_vo_multivoice.py                # everything in vo_script.py
    python gen_vo_multivoice.py opener         # just one scene/segment by name
    python gen_vo_multivoice.py --refresh      # send every selected line again, cached or not
    python gen_vo_multivoice.py --script vo_script_ja.py film_ja    # another script file (a second language)
    python gen_vo_multivoice.py --autonomous   # a delegated run: waives the read-aloud sign-off, nothing else
    python gen_vo_multivoice.py --reflow       # a clock that tools/revoice.py --hold wrote follows the script again

A script named with --script is a file of the project (the folder this script is in). A name that is not a full
path is looked for in the project first, and in the working folder only when the project has no file of that name.
When the file that is read is not in the project, or a file of that name in the working folder was passed over for
the project's, one line names the file before anything is sent.

Exit codes: 0 done, 1 refused (the message starts with REFUSING), 2 usage (an unknown option or scene name).

Before the first line is sent (v5.3):
  1. Structure. Every selected scene is read first: each phase has a name that can be a file name, a text and
     a voice that is in VOICES and normalises; two phases of a scene do not share a name. One problem anywhere
     stops the run before any text leaves the machine. A script given with --script may leave PLACED out. A
     scene or segment of it that vo_script.py names too is refused, because its takes, track and clock would
     replace the ones of that script: the scene of a second language is named <name>_<lang> (film_ja).
  2. The narration check. When narration_lint.py sits beside this script it runs on the selected scenes. In a
     project whose qa.json carries a "narration" block a failing finding refuses the run and the findings are
     printed; they are fixed in the script or waived in qa.json narration.waive. There is no option that skips
     the check. Without the block the run prints one line with the number of findings and carries on.
     The read-aloud sign-off (python narration_lint.py approve --by "<name>") is honoured per qa.json
     narration.require_signoff: "warn" prints a line, "require" refuses. --autonomous waives the sign-off only.
     The sign-off is kept per script file: a script given with --script has its own
     (python narration_lint.py approve <that file> --by "<name>"), and signing it leaves vo_script.py's in place.
     With "mode": "locked" every cue word of the picture must still be in the text of its phase.
     A second language is read in its own language and its cue words are not looked for: the scene of a
     film.json variant (its "name", else <film name>_<lang>), and every scene of a script file other than
     vo_script.py that a variant names. The film's own scenes are read as the film is, also when a variant
     keeps its scene in vo_script.py and names that file.
  3. pronunciation.json, when the project has one: each whole-word use of a written form in its "say" map is
     sent to the voice in its spoken spelling, while the word marks keep the written form for captions and
     cues; a phase whose first word, as it is sent, is in "bad_initial" for its voice is refused. The narration
     check reads each line as it is sent, so a written form that "say" lists for the voice of the line (the
     "all" block, or the block of that voice) is not a finding there: the line keeps the written form. A form
     that only glossary.json lists ("spoken", or a term's "say") is not replaced here and still fails that
     check: write the spoken spelling in the line, or list the form under "say".

Takes (v5.3):
  - A line is sent once. The signature of a take is the sha256 of the text sent, the provider, the voice, the
    model, the language, the rate or tempo and the radio flag. A phase that already holds the take of its
    signature keeps it, untouched (vo/<name>_takes.json is the record). Otherwise a take in vo/.cache under
    that signature is used. Only then is the line sent. --refresh sends every selected line again.
    vo/.cache can be deleted at any time: the takes in place stay, and the next run sends only the lines it
    has no take for. With no record and no cache (narration made before v5.3) every line is sent once.
  - Every take is checked for completeness before it is used, also one that is in place or in the cache
    (tts_providers.check_take). A cut-off take is asked for again; if it is still not whole the run stops.
  - A scene's files are replaced only when all of its takes are whole and its track is mixed. Until then the
    takes, the track, the clock and the record of the scene are the ones the last full run wrote. A track that
    cannot be replaced (a player holds it open) stops the run with all of them as they were.
  - A run that stops after that, while it replaces the rest (a take that another program holds open, a full
    disk, Ctrl-C), leaves the record saying so: from before the track changes until the clock and the scene
    timing are written, vo/<name>_takes.json lists the phases whose take the run replaces under "unfinished".
    The next run puts those takes in place again and writes the track, the clock and the timing again; nothing
    is sent again while vo/.cache holds the takes. (On a held clock that next run is one of tools/revoice.py:
    see below.)
  - The track vo_<name>.mp3 is replaced only when the new mix differs from it by a byte. A run that changes no
    take and no offset mixes the bytes the track holds, so the file and its time stay as they were. The clock,
    the word marks, the record and the scene timing are still written each time, with the same bytes when
    nothing changed.
  - A clock that tools/revoice.py --hold wrote is held: its starts are no longer the ones the script's gap, pad
    and pauses give. A run leaves such a scene alone while no line changed, and refuses once one did, because it
    would move every phase after the change. tools/revoice.py <scene> --hold re-voices the line and keeps the
    clock; --reflow lets the clock follow the script again. A run refuses such a scene too while its record
    says "unfinished", and names the tools/revoice.py command that finishes the run that stopped.

Voice-casting tips (from real productions):
  - 2–3 voices is the sweet spot: a narrator (story), a guide (product walkthrough),
    and a character (an operator/executive quote, a refusal line). More gets noisy.
  - en-US-ChristopherNeural reads ~10% slower than Andrew/Ava — budget accordingly.
  - `radio: True` on a phase applies a handheld-radio bandpass — great for field/ops
    "voice moments". Skip it for office/desk characters.
  - Hyphenated phrases arrive as ONE WordBoundary token ("twenty-three-point-five" is
    a single word for sync purposes). Spell numbers the way they should sound.
"""
import asyncio
import contextlib
import importlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tokenize
import types

from tts_providers import (
    TakeIncomplete, bump_speed, cache_drop, cache_files, cache_load, cache_store, check_take, normalize_voice,
    render_voice, take_signature,
)

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = HERE                          # the film project: this script's folder, unless use_project() names another
VO_DIR = os.path.join(PROJECT, "vo")
SCENE_DIR = os.path.join(PROJECT, "scenes")
CACHE_DIR = os.path.join(VO_DIR, ".cache")
VOICES, SCENES, PLACED = {}, {}, {}     # filled by load_script()
SCRIPT = None                           # the narration script in use
LEXICON = None                          # the project's pronunciation.json, when it has one
TAKES_API = 1                           # what tools/revoice.py needs from this file
TALLY = {"sent": 0, "cached": 0, "kept": 0}   # takes of the scene in hand: sent, read from vo/.cache, held already
VOICED = set()                          # signatures sent to the provider in this run
USAGE = "usage: python gen_vo_multivoice.py [scene ...] [--script FILE] [--refresh] [--reflow] [--autonomous]"
_WORD = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")
_NOT_A_FILE_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_EDGE_RATE = re.compile(r"[+-]\d+%")


class Usage(Exception):
    """A command line the generator cannot act on: exit code 2."""


def use_project(folder=None, create=True):
    """Point the generator at a film project. The default is this script's own folder."""
    global PROJECT, VO_DIR, SCENE_DIR, CACHE_DIR
    PROJECT = os.path.abspath(folder or HERE)
    VO_DIR = os.path.join(PROJECT, "vo")
    SCENE_DIR = os.path.join(PROJECT, "scenes")
    CACHE_DIR = os.path.join(VO_DIR, ".cache")
    if create:
        os.makedirs(VO_DIR, exist_ok=True)
        os.makedirs(SCENE_DIR, exist_ok=True)


def _real(path):
    """A path as the file system has it (links followed), for telling two names of one file from two files."""
    return os.path.normcase(os.path.realpath(path))


def _in_project(path):
    """Is a file in the project folder, or in a folder under it?"""
    try:
        return os.path.commonpath([_real(PROJECT), _real(path)]) == _real(PROJECT)
    except ValueError:                            # another drive
        return False


def load_script(path=None):
    """Read VOICES, SCENES and PLACED from vo_script.py in the project, or from the script file named.

    A name that is not a full path is a file of the project: it is looked for there first, and in the working
    folder only when the project has no file of that name. Run from another folder that holds a script of the same
    name, the generator would otherwise voice that other script into this project. One line names the file that
    is read when it is not in the project, or when a file of that name in the working folder was passed over."""
    global VOICES, SCENES, PLACED, SCRIPT
    if path and not os.path.isabs(path):
        inside, typed = os.path.join(PROJECT, path), os.path.abspath(path)
        if os.path.isfile(inside) or not os.path.isfile(typed):
            if os.path.isfile(inside) and os.path.isfile(typed) and _real(inside) != _real(typed):
                print(f"narration script: {os.path.abspath(inside)} (the project's file; {typed} in the working folder is not read)")
            path = inside                         # a name found in neither folder is reported at its place in the project
    path = os.path.abspath(path or os.path.join(PROJECT, "vo_script.py"))
    if not os.path.isfile(path):
        raise Usage(f"no narration script at {path}")
    if not _in_project(path):
        print(f"narration script: {path} (it is not in the project {PROJECT})")
    folder = os.path.dirname(path)
    if folder not in sys.path:
        sys.path.insert(0, folder)                # the script may import a helper that sits beside it
    own = os.path.basename(path) == "vo_script.py"
    module = types.ModuleType("vo_script" if own else "_vo_script_in_use")
    module.__file__ = path
    if own:
        sys.modules["vo_script"] = module         # one copy for this run: the narration check reads the same module
    with tokenize.open(path) as fh:               # read as written, every run: no stale bytecode, none left behind
        source = fh.read()
    exec(compile(source, path, "exec"), module.__dict__)
    if not own and not hasattr(module, "PLACED"):
        module.PLACED = {}                        # a second-language script holds scenes; it need not name PLACED
    missing = [key for key in ("VOICES", "SCENES", "PLACED") if not isinstance(getattr(module, key, None), dict)]
    if missing:
        raise SystemExit("REFUSING: %s must define %s as a dictionary (an empty {} will do)."
                         % (os.path.basename(path), ", ".join(missing)))
    VOICES, SCENES, PLACED, SCRIPT = module.VOICES, module.SCENES, module.PLACED, path


def dur(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
        capture_output=True, text=True)
    return float(out.stdout.strip())


def phase_speed(phase, voice):
    key = "tempo" if voice["provider"] == "oci_speech" else "rate"
    speed = phase.get(key, voice["speed"])
    if voice["provider"] == "oci_speech":
        if "rate" in phase:
            raise ValueError("OCI Speech phases use tempo, not Edge rate")
        if not 0.75 <= float(speed) <= 1.25:
            raise ValueError("OCI Speech phase tempo must be between 0.75 and 1.25")
    return speed


def radioize(path):
    """Handheld-radio treatment: band-limit + a touch of drive, loudness preserved."""
    tmp = path.replace(".mp3", "_r.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-i", path, "-af",
         "highpass=f=320,lowpass=f=3300,volume=1.6,alimiter=limit=0.92,volume=0.85",
         "-c:a", "libmp3lame", "-q:a", "2", tmp],
        check=True, capture_output=True)
    os.replace(tmp, path)


def build_track(out_path, placed, total):
    """Mix per-phase MP3s at offsets over a silent bed of `total` seconds."""
    args = ["ffmpeg", "-y", "-f", "lavfi", "-t", f"{total}", "-i", "anullsrc=r=44100:cl=mono"]
    for f, _ in placed:
        args += ["-i", f]
    fc, labels = "", ["[0:a]"]
    for i, (f, off) in enumerate(placed):
        fc += f"[{i + 1}:a]adelay={int(off * 1000)}:all=1[d{i}];"
        labels.append(f"[d{i}]")
    fc += "".join(labels) + f"amix=inputs={len(labels)}:normalize=0[a]"
    args += ["-filter_complex", fc, "-map", "[a]", "-c:a", "libmp3lame", "-q:a", "2", out_path]
    subprocess.run(args, check=True, capture_output=True)


def enforce_timing(name, total, phases, tolerance=0.05):
    """Fail closed when generated narration cannot fit the declared clock."""
    ordered = sorted(phases, key=lambda phase: float(phase["start"]))
    offenders = []
    for left, right in zip(ordered, ordered[1:]):
        end = float(left["start"]) + float(left["dur"])
        if float(right["start"]) - end < -tolerance:
            offenders.append(
                f"{left['name']} ends at {end:.2f}s; {right['name']} starts at {float(right['start']):.2f}s"
            )
    for phase in ordered:
        end = float(phase["start"]) + float(phase["dur"])
        if end > total + tolerance:
            offenders.append(f"{phase['name']} ends at {end:.2f}s after total {total:.2f}s")
    if offenders:
        raise SystemExit("REFUSING: narration timing overlap in %s:\n  %s" % (name, "\n  ".join(offenders)))


def write_meta(name, total, phases, words, emit_timing_js, draft=(), takes=None, held=False):
    enforce_timing(name, total, phases)
    clock = {"total": round(total, 3), "phases": phases}
    if draft:
        clock["draft"] = list(draft)              # lines written before their take exists: not final
    with open(os.path.join(VO_DIR, f"{name}_phases.json"), "w") as fh:
        json.dump(clock, fh, indent=1)
    with open(os.path.join(VO_DIR, f"{name}_words.json"), "w") as fh:
        json.dump(words, fh, indent=1)
    if emit_timing_js:
        with open(os.path.join(SCENE_DIR, f"timing_{name}.js"), "w", encoding="utf-8") as fh:
            fh.write(f"window.PHASES={json.dumps({'total': round(total, 3), 'phases': phases})};\n")
            fh.write(f"window.WORDS={json.dumps(words)};\n")
        # node twin for build/QA tools (check_cues.js, export_timeline.js)
        with open(os.path.join(SCENE_DIR, f"timing_{name}_data.js"), "w", encoding="utf-8") as fh:
            fh.write("module.exports=" + json.dumps({"PHASES": {"total": round(total, 3), "phases": phases}, "WORDS": words}) + ";\n")
    if takes is not None:
        # written last: until then the record install() wrote says "unfinished", so a run that stops before the
        # timing files are written is seen by the next run. A phase that an earlier run left unfinished stays
        # listed while its take is still not on the record
        left = [n for n in _unfinished(name) if n not in takes]
        record_takes(name, takes, held, unfinished=left or None)


# ---------------------------------------------------------------------------------------------- before the first request
def select(names=()):
    """The scenes and placed segments a run covers, as [(kind, name, spec)]. An unknown name is a usage error."""
    unknown = [n for n in names if n not in SCENES and n not in PLACED]
    if unknown:
        has = list(SCENES) + [n for n in PLACED if n not in SCENES]
        raise Usage("no scene or placed segment named %s in %s (it has: %s)"
                    % (", ".join(unknown), os.path.basename(SCRIPT or "vo_script.py"), ", ".join(map(str, has)) or "none"))
    which = set(names)
    return ([("scene", n, spec) for n, spec in SCENES.items() if not which or n in which]
            + [("placed", n, spec) for n, spec in PLACED.items() if not which or n in which])


def _file_name_part(value):
    return isinstance(value, str) and value == value.strip() and value not in ("", ".", "..") \
        and not _NOT_A_FILE_NAME.search(value)


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _own_script_names():
    """The scene and placed-segment names of the project's vo_script.py while another script file is in use
    (--script), or None when the script in use is vo_script.py, the project has none, or it cannot be read."""
    own = os.path.join(PROJECT, "vo_script.py")
    if not SCRIPT or not os.path.isfile(own) or _same_file(own, SCRIPT):
        return None
    module = types.ModuleType("_vo_script_of_the_project")
    module.__file__ = own
    try:
        with tokenize.open(own) as fh:
            source = fh.read()
        with contextlib.redirect_stdout(io.StringIO()):       # read for its names only: its prints are not this run's
            exec(compile(source, own, "exec"), module.__dict__)
    except (Exception, SystemExit):
        return None
    names = set()
    for key in ("SCENES", "PLACED"):
        table = getattr(module, key, None)
        if isinstance(table, dict):
            names.update(table)
    return names


def structure_problems(selection):
    """What would stop a run half way, found before any text is sent: one sentence per problem."""
    out = []
    picked = {name for _, name, _ in selection}
    for name in sorted(n for n in picked if n in SCENES and n in PLACED):
        out.append(f'"{name}" is a scene and a placed segment: their files would overwrite each other')
    # a second script file (--script) writes into the same vo/ folder: a name vo_script.py has too would replace its takes
    for name in sorted((picked & (_own_script_names() or set())), key=str):
        out.append(f'"{name}" is also in vo_script.py, so its takes, its track and its clock would replace the ones of that '
                   f'script: name the scene of a second language <name>_<lang> ("{name}_ja")')
    for kind, name, spec in selection:
        key, one = ("phases", "phase") if kind == "scene" else ("beats", "beat")
        if not _file_name_part(name):
            out.append(f"the {kind} name {name!r} cannot be part of a file name")
        if not isinstance(spec, dict) or not isinstance(spec.get(key), (list, tuple)) or not spec[key]:
            out.append(f"{name}: no {key} to voice")
            continue
        for setting in (("gap", "pad") if kind == "scene" else ("length",)):
            if setting in spec and not _number(spec[setting]) or (kind == "placed" and setting not in spec):
                out.append(f'{name}: "{setting}" must be a number of seconds')
        seen = set()
        for index, phase in enumerate(spec[key]):
            if not isinstance(phase, dict):
                out.append(f"{name}: {one} {index + 1} is not a dictionary")
                continue
            label = phase.get("name")
            where = f"{name}/{label}" if _file_name_part(label) else f"{name} {one} {index + 1}"
            if not _file_name_part(label):
                out.append(f"{where}: the name {label!r} cannot be part of a file name")
            elif label in seen:
                out.append(f"{where}: two {key} carry this name, so the second take would overwrite the first")
            seen.add(label if isinstance(label, str) else None)
            if not isinstance(phase.get("text"), str) or not _WORD.search(phase["text"]):
                out.append(f"{where}: no text to speak")
            if "pause" in phase and not _number(phase["pause"]):
                out.append(f'{where}: "pause" must be a number of seconds')
            if kind == "placed":
                for setting in ("at", "budget"):
                    if not _number(phase.get(setting)):
                        out.append(f'{where}: "{setting}" must be a number of seconds')
            role = phase.get("voice")
            if not isinstance(role, str) or role not in VOICES:
                out.append(f"{where}: the voice {role!r} is not in VOICES ({', '.join(map(str, VOICES)) or 'which is empty'})")
                continue
            try:
                voice = normalize_voice(VOICES[role])
                speed = phase_speed(phase, voice)
                if voice["provider"] == "edge" and not _EDGE_RATE.fullmatch(str(speed)):
                    raise ValueError(f'the rate {speed!r} is not a signed percentage such as "+3%"')
            except KeyError as error:
                out.append(f'{where}: the voice "{role}" has no {error}')
            except (TypeError, ValueError) as error:
                out.append(f'{where}: the voice "{role}": {error}')
    return out


def load_lexicon(project=None):
    """pronunciation.json of the project, or None when it has none. A file that is there and cannot be read stops the run."""
    path = os.path.join(project or PROJECT, "pronunciation.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as error:
        raise SystemExit(f"REFUSING: pronunciation.json cannot be read ({str(error)[:80]}). Fix it or remove it. No speech was synthesized.")
    problems = []
    if not isinstance(doc, dict):
        problems.append("it is not a JSON object")
    else:
        voices = doc.get("voices")
        if voices is not None and not isinstance(voices, dict):
            problems.append('"voices" is not an object')
            voices = None
        for label, block in [("all", doc.get("all"))] + [(f'voices "{key}"', value) for key, value in (voices or {}).items()]:
            if block is None:
                continue
            if not isinstance(block, dict):
                problems.append(f"{label} is not an object")
                continue
            say, bad = block.get("say"), block.get("bad_initial")
            if say is not None and not (isinstance(say, dict) and all(isinstance(k, str) and isinstance(v, str) for k, v in say.items())):
                problems.append(f'{label} "say" is not a map from a written form to its spoken spelling')
            if bad is not None and not (isinstance(bad, list) and all(isinstance(word, str) for word in bad)):
                problems.append(f'{label} "bad_initial" is not a list of words')
    if problems:
        raise SystemExit("REFUSING: pronunciation.json is not in the shape the generator reads: %s. No speech was synthesized."
                         % "; ".join(problems))
    return doc


def lexicon_for(role, voice_id):
    """(say map, bad_initial words) of one voice: the "all" block, then the block of its role, then of its voice id."""
    say, bad = {}, set()
    if not LEXICON:
        return say, bad
    voices = LEXICON.get("voices") or {}
    for block in [LEXICON.get("all")] + [voices.get(key) for key in dict.fromkeys((role, voice_id)) if key]:
        if isinstance(block, dict):
            say.update(block.get("say") or {})
            bad.update(word.casefold() for word in block.get("bad_initial") or [])
    return say, bad


def spoken_form(text, say):
    """A line as the voice receives it: each whole-word use of a written form replaced by its spoken spelling.

    -> (the text to send, [(start, end, written form)] for each replaced stretch of that text). A written form
    that already stands inside its spoken spelling is left alone ("Data Cloud" in "Acme Data Cloud")."""
    forms = {written: spoken for written, spoken in say.items() if written.strip() and spoken.strip() and written != spoken}
    if not forms:
        return text, []
    edge = r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])"
    standing = [m.span() for written, spoken in forms.items() if written in spoken
                for m in re.finditer(edge % re.escape(spoken), text)]
    out, replaced, at, shift = [], [], 0, 0
    for m in re.finditer(edge % "|".join(re.escape(w) for w in sorted(forms, key=len, reverse=True)), text):
        if any(a <= m.start() and m.end() <= b for a, b in standing):
            continue
        written, spoken = m.group(0), forms[m.group(0)]
        # the words both forms share at their ends keep their own marks: "Acme DX2" -> "Acme D X two" replaces "DX2"
        w_tokens, s_tokens = written.split(), [t.span() for t in re.finditer(r"\S+", spoken)]
        lead = tail = 0
        while lead < min(len(w_tokens), len(s_tokens)) - 1 and w_tokens[lead] == spoken[slice(*s_tokens[lead])]:
            lead += 1
        while tail < min(len(w_tokens), len(s_tokens)) - lead - 1 and w_tokens[-1 - tail] == spoken[slice(*s_tokens[-1 - tail])]:
            tail += 1
        start = m.start() + shift
        replaced.append((start + s_tokens[lead][0], start + s_tokens[len(s_tokens) - 1 - tail][1],
                         " ".join(w_tokens[lead:len(w_tokens) - tail])))
        out.append(text[at:m.start()] + spoken)
        at = m.end()
        shift += len(spoken) - len(written)
    return "".join(out) + text[at:], replaced


def written_marks(marks, sent, replaced):
    """The word marks of a take with each spoken spelling turned back into its written form, so that captions
    and cue words read the line as it is written. -> (marks, True), or (the marks as they came, False) when a
    replaced stretch cannot be found among them."""
    if not replaced:
        return marks, True
    letters = lambda value: "".join(ch for ch in str(value).casefold() if ch.isalnum())
    stream, spans, cursor = letters(sent), [], 0
    for mark in marks:
        token = letters(mark.get("w", ""))
        if not stream.startswith(token, cursor):
            return marks, False
        spans.append((cursor, cursor + len(token)))
        cursor += len(token)
    out, index = [], 0
    for start, end, written in replaced:
        a, b = len(letters(sent[:start])), len(letters(sent[:end]))
        if a == b:
            continue                              # nothing of it is spoken, so no mark stands for it
        first = next((i for i in range(index, len(marks)) if spans[i][0] == a and spans[i][1] > a), None)
        last = next((i for i in range(first if first is not None else len(marks), len(marks)) if spans[i][1] == b), None)
        if first is None or last is None:
            return marks, False
        out += marks[index:first]
        merged = {"t": marks[first]["t"]}
        if "d" in marks[last]:
            merged["d"] = round(float(marks[last]["t"]) + float(marks[last]["d"]) - float(marks[first]["t"]), 3)
        # the punctuation the engine left on the first and the last mark stays on the written form ("two." -> "DX2.")
        merged["w"] = (re.match(r"[\W_]*", str(marks[first].get("w", ""))).group(0) + written
                       + re.search(r"[\W_]*$", str(marks[last].get("w", ""))).group(0))
        out.append(merged)
        index = last + 1
    return out + marks[index:], True


def lexicon_problems(selection):
    """Phases that open on a word their voice garbles at the start of a line (pronunciation.json "bad_initial")."""
    out = []
    for kind, name, spec in selection:
        for phase in spec["phases" if kind == "scene" else "beats"]:
            say, bad = lexicon_for(phase["voice"], normalize_voice(VOICES[phase["voice"]])["voice"])
            first = _WORD.search(spoken_form(phase["text"], say)[0])
            if first and first.group(0).casefold() in bad:
                out.append(f'{name}/{phase["name"]} starts with "{first.group(0)}", which pronunciation.json lists as a word '
                           "this voice garbles at the start of a line: put another word in front of it")
    return out


def _narration_block():
    """Does qa.json carry a "narration" block? True or False; None when qa.json is there and cannot be read."""
    path = os.path.join(PROJECT, "qa.json")
    if not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8-sig") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    return isinstance(doc, dict) and doc.get("narration") is not None


def _narration_lint():
    """(the narration_lint module, None), or (None, why it is not there)."""
    if "narration_lint" in sys.modules:
        return sys.modules["narration_lint"], None
    if not os.path.isfile(os.path.join(HERE, "narration_lint.py")):
        return None, "narration_lint.py is not beside gen_vo_multivoice.py"
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        return importlib.import_module("narration_lint"), None
    except Exception as error:                    # a damaged copy must not pass for an absent one without a word
        return None, f"narration_lint.py could not be loaded ({type(error).__name__}: {str(error)[:120]})"


def _same_file(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def _lint_scenes(NL, names):
    """Run the narration lint over the selected scenes. -> (cfg, rows, one result per language, fails, warns)."""
    cfg = NL.load_config(PROJECT)
    rows = NL.load_rows(SCRIPT, list(names) or None)
    cfg["partial"] = bool(names)
    ids = {}
    for role, raw in VOICES.items():
        try:
            ids[str(role)] = str(normalize_voice(raw)["voice"])
        except (KeyError, TypeError, ValueError):
            pass
    cfg["voice_ids"] = ids
    # a second-language variant is read in its own language: film.json "variants" names its script or its scene
    variants = [v for v in cfg.get("variants") or [] if isinstance(v, dict) and v.get("lang")]
    # a variant that names vo_script.py as its script keeps its scene in the film's own file: that scene is found by
    # its name below, and the film's own scenes are still read in the film's language
    own = _same_file(SCRIPT, os.path.join(PROJECT, "vo_script.py"))
    of_script = None if own else next((str(v["lang"]) for v in variants if isinstance(v.get("script"), str) and v["script"].strip()
                                       and _same_file(os.path.join(PROJECT, v["script"]), SCRIPT)), None)
    of_scene = {str(v.get("name") or f"{cfg.get('name') or 'film'}_{v['lang']}"): str(v["lang"]) for v in variants}
    groups = {}
    for row in rows:
        groups.setdefault(of_scene.get(row["scene"], of_script), []).append(row)
    results, fails, warns = [], 0, 0
    for lang, part in groups.items():
        settings = dict(cfg)
        if lang:
            settings["lang"] = lang
        res = NL.lint(part, settings)
        if settings.get("mode") == "locked" and not lang:      # a variant's cues are placed by its language clock, not by its words
            cues = NL.gather_cues(os.path.join(PROJECT, "scenes"),
                                  [os.path.join(PROJECT, str(settings.get("seams") or "seams.json")), os.path.join(PROJECT, "reveals.json")])
            # qa.json narration.waive applies to a cue finding as it does to any other: one rule, kept in narration_lint.py
            NL.waive_findings(NL.check_cues(part, cues), settings.get("waive"), res)
        results.append(res)
        fails += len(res["fails"])
        warns += len(res["warns"])
    return cfg, rows, results, fails, warns


def narration_check(names=(), autonomous=False):
    """The narration lint and the read-aloud sign-off, before any text is sent. -> True when the lint is enforced."""
    block = _narration_block()
    if block is None:
        raise SystemExit("REFUSING: qa.json cannot be read, so the generator cannot tell whether the narration check "
                         "is enforced. Fix qa.json. No speech was synthesized.")
    NL, why = _narration_lint()
    if NL is None:
        if block:
            raise SystemExit(f'REFUSING: qa.json carries a "narration" block and {why}. Copy narration_lint.py from the '
                             "plugin scripts folder. No speech was synthesized.")
        print(f"note: {why}, so the narration check did not run.")
        return False
    tool = "python narration_lint.py" + ("" if _same_file(SCRIPT, os.path.join(PROJECT, "vo_script.py")) else " " + os.path.basename(SCRIPT))
    try:
        cfg, rows, results, fails, warns = _lint_scenes(NL, names)
    except Exception as error:                    # the check itself stopped: said, and never passed over where it is enforced
        reason = f"{type(error).__name__}: {str(error)[:200]}"
        if block:
            raise SystemExit(f"REFUSING: the narration check stopped on an error ({reason}). No speech was synthesized.")
        print(f"note: the narration check stopped on an error ({reason}). It is not enforced here.")
        return False
    enforced = bool(cfg.get("configured")) or block
    errors = [str(e) for e in cfg.get("errors") or []]
    count = fails + len(errors)
    if count and not enforced:
        print(f'narration check: {count} finding{"" if count == 1 else "s"} would fail and {warns} would warn. It is not enforced here, '
              f'because qa.json has no "narration" block. {tool} lists them.')
        return False
    if count:
        for res in results:
            print(NL.report(res))
        for error in errors:
            print(f"  config  {error}")
        raise SystemExit(f'REFUSING: the narration check found {count} failing finding{"" if count == 1 else "s"} (listed above). '
                         "Fix the script, or waive a finding in qa.json narration.waive with its reason. No speech was synthesized.")
    if not enforced:
        return False
    print(f'narration check: no failing finding in {len(rows)} phase{"" if len(rows) == 1 else "s"}'
          + (f', {warns} warning{"" if warns == 1 else "s"} ({tool} lists them)' if warns else ""))
    want = str(cfg.get("require_signoff") or "warn").lower()
    if want not in ("off", "warn", "require"):
        raise SystemExit(f'REFUSING: qa.json narration.require_signoff is "{want}": use off, warn or require. No speech was synthesized.')
    if want != "off":
        # one sign-off per script file: a script given with --script is signed on its own (vo/script_approval.<stem>.json)
        state, detail = NL.check_approval(PROJECT, rows, script=SCRIPT)
        if state == "signed" and NL.approval_mode(PROJECT, script=SCRIPT) != "delegated":
            print(f"narration sign-off: {detail}")
        else:
            how = f'{detail}. A person reads the script aloud, then: {tool.replace("narration_lint.py", "narration_lint.py approve", 1)} --by "<name>"'
            if want == "require" and not autonomous:
                raise SystemExit(f"REFUSING: the narration is not signed off: {how}. A delegated run passes --autonomous. "
                                 "No speech was synthesized.")
            print(f"narration sign-off: {how}" + (" (waived for this run by --autonomous)" if want == "require" else ""))
    return True


def preflight(selection, names=(), autonomous=False):
    """Everything that is checked before the first line is sent. A problem raises SystemExit('REFUSING: ...')."""
    global LEXICON
    problems = structure_problems(selection)
    if problems:
        raise SystemExit("REFUSING: the narration script cannot be voiced as it is. No speech was synthesized.\n  "
                         + "\n  ".join(problems))
    LEXICON = load_lexicon(PROJECT)
    enforced = narration_check(names, autonomous)
    if LEXICON and not enforced:                  # an enforced narration check has read the same list, with its waivers
        problems = lexicon_problems(selection)
        if problems:
            raise SystemExit("REFUSING: a line opens on a word its voice garbles. No speech was synthesized.\n  "
                             + "\n  ".join(problems))


# ---------------------------------------------------------------------------------------------- takes
def line_signature(role, text, voice, speed, radio=False):
    """The signature of the take a phase needs now: tools/revoice.py compares it with the take in place."""
    return take_signature(spoken_form(text, lexicon_for(role, voice["voice"])[0])[0], voice, speed, radio)


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def record_takes(name, takes, held=False, unfinished=None):
    """vo/<name>_takes.json: the signature of the take each phase holds. A phase is listed only while its MP3 and
    its word marks in vo/<name>_words.json are that take. "held" marks a clock that tools/revoice.py --hold wrote:
    its starts are no longer the ones the script's gap, pad and pauses give. "unfinished" lists the phases whose
    take a run is replacing (none, when it only writes the track and the clock again): install() writes it before
    the track changes, and the record write_meta() writes last, after the clock and the timing files, has no such
    key. A record that still has it is of a run that stopped half way. A phase such a run left there stays listed
    until a run puts its take on the record."""
    record = {"scene": name, "takes": takes}
    if held:
        record["held"] = True
    if unfinished is not None:
        record["unfinished"] = list(unfinished)
    with open(os.path.join(VO_DIR, f"{name}_takes.json"), "w") as fh:
        json.dump(record, fh, indent=1)


def _unfinished(name):
    """The phases the record of a scene lists under "unfinished"."""
    record = _read_json(os.path.join(VO_DIR, f"{name}_takes.json"))
    listed = record.get("unfinished") if isinstance(record, dict) else None
    return [n for n in listed if isinstance(n, str)] if isinstance(listed, list) else []


def held_scenes(selection, refresh=False):
    """The scenes whose clock tools/revoice.py holds.
    -> ({scene with nothing to voice: its phases that have no record of their take}, why the other scenes cannot run).

    A plain run would work such a clock out again from the script and move every phase after a changed line, so
    it leaves a held scene alone while no recorded line changed and refuses once one did. A take from before v5.3
    has no record: it cannot be told from a changed line, so it is left alone and named. A record that still says
    "unfinished" is of a run that stopped half way: the track, the takes, the word times and the timing files may
    be of different lines, so the scene is refused and the command that finishes it is named."""
    quiet, problems = {}, []
    for kind, name, spec in selection:
        record = _read_json(os.path.join(VO_DIR, f"{name}_takes.json")) if kind == "scene" else None
        if not isinstance(record, dict) or not record.get("held"):
            continue
        clock = _read_json(os.path.join(VO_DIR, f"{name}_phases.json"))
        in_place = [p.get("name") for p in clock["phases"] if isinstance(p, dict)] \
            if isinstance(clock, dict) and isinstance(clock.get("phases"), list) else None
        takes = record.get("takes") if isinstance(record.get("takes"), dict) else {}
        changed = []
        for ph in spec["phases"]:
            voice = normalize_voice(VOICES[ph["voice"]])
            needs = line_signature(ph["voice"], ph["text"], voice, phase_speed(ph, voice), bool(ph.get("radio")))
            if ph["name"] in takes and takes[ph["name"]] != needs:
                changed.append(ph["name"])
        if refresh:
            problems.append(f"{name}: --refresh would voice every line again")
        elif in_place != [ph["name"] for ph in spec["phases"]]:
            problems.append(f"{name}: its list of phases changed")
        elif "unfinished" in record:
            # the phases the stopped run was replacing are off the record: named, tools/revoice.py puts their takes in
            # place again from vo/.cache. A run that replaced no take (--airs alone) is run again as it was
            listed = record["unfinished"] if isinstance(record["unfinished"], list) else []
            half = [ph["name"] for ph in spec["phases"] if ph["name"] in listed and ph["name"] not in takes]
            # a scene of another script file is finished with that file named, as it was voiced
            other = "" if SCRIPT is None or _real(SCRIPT) == _real(os.path.join(PROJECT, "vo_script.py")) else \
                " --script " + (os.path.relpath(SCRIPT, PROJECT).replace(os.sep, "/") if _in_project(SCRIPT) else SCRIPT)
            if half:
                problems.append(f"{name}: the last run stopped half way, so its track, its word times and its timing files may be "
                                f"of different lines: python tools/revoice.py {name} {' '.join(half)}{other} --hold finishes it")
            else:
                problems.append(f"{name}: the last run stopped half way, so its track, its clock and its timing files may not "
                                f"agree: python tools/revoice.py {name}{other} --hold finishes it, with the --airs of that run")
        elif changed:
            problems.append(f"{name}: {', '.join(changed)} changed")
        else:
            quiet[name] = [ph["name"] for ph in spec["phases"] if ph["name"] not in takes]
    return quiet, problems


def _in_place(scene, phase, signature):
    """The take a phase holds already, when the record says it is the take its line needs now: (MP3, word marks)."""
    record = _read_json(os.path.join(VO_DIR, f"{scene}_takes.json"))
    if not isinstance(record, dict) or not isinstance(record.get("takes"), dict) or record["takes"].get(phase) != signature:
        return None
    audio = os.path.join(VO_DIR, f"{scene}_{phase}.mp3")
    marks = _read_json(os.path.join(VO_DIR, f"{scene}_words.json"))
    marks = marks.get(phase) if isinstance(marks, dict) else None
    return (audio, marks) if os.path.isfile(audio) and isinstance(marks, list) and marks else None


def _whole(line, found):
    """The seconds of a take that is on disk already, or None when there is none or it is not the whole line."""
    if not found:
        return None
    try:
        seconds = dur(found[0])
        check_take(line, found[1], seconds)
    except (RuntimeError, ValueError, KeyError, TypeError):
        return None                               # a damaged take is voiced again, never used
    return seconds


async def take(scene, phase, role, text, voice, speed, radio=False, refresh=False):
    """One whole take of a line: the one the phase holds already, the one in the cache, or a new one from the provider.

    -> {"audio": the take's MP3, "words": its word marks, "signature", "length": its seconds,
        "sent": True when it went to the provider, "kept": True when the phase holds it already}."""
    sent, replaced = spoken_form(text, lexicon_for(role, voice["voice"])[0])
    signature = take_signature(sent, voice, speed, radio)
    audio = marks = length = None
    kept = fresh = False
    if not refresh:
        found = _in_place(scene, phase, signature)             # its marks carry the written forms already
        length = _whole(text, found)
        if length is not None:
            audio, words, kept = found[0], found[1], True
    if length is None and (not refresh or signature in VOICED):  # --refresh sends a line once a run, not once a phase
        found = cache_load(CACHE_DIR, signature)
        length = _whole(sent, found)
        if length is not None:
            audio, marks = found
    if length is None:
        os.makedirs(CACHE_DIR, exist_ok=True)
        audio = cache_files(CACHE_DIR, signature)[0]
        # the take in the cache stays whole until the new one is; the work file carries the name of the phase, so
        # that a "retry ... for film_hook.mp3" line says which line is asked for again, as it did before v5.3
        new = os.path.join(CACHE_DIR, f"{scene}_{phase}.mp3")
        try:
            try:
                marks = await render_voice(sent, voice, speed, new)
            except TakeIncomplete as error:
                raise SystemExit(f"REFUSING: {scene}/{phase}: the take is still not the whole line ({error}). "
                                 f"The files of {scene} are left as they were; run again, or shorten the line.")
            if radio:
                radioize(new)
            length = dur(new)
            cache_drop(CACHE_DIR, signature)
            os.replace(new, audio)
            cache_store(CACHE_DIR, signature, marks, voice, speed, radio)
        finally:
            if os.path.exists(new):
                os.remove(new)
        VOICED.add(signature)
        fresh = True
    TALLY["sent" if fresh else "kept" if kept else "cached"] += 1
    if not kept:
        words, matched = written_marks(marks, sent, replaced)
        if not matched:
            print(f"   note: {scene}/{phase}: the word marks could not be matched to the written line, "
                  "so its captions show the spoken spelling")
    return {"audio": audio, "words": words, "signature": signature, "length": length, "sent": fresh, "kept": kept}


def place(take_path, path):
    """Put a take where the film reads it. A file that already holds the same bytes is left untouched. A work file
    that cannot be swapped in (the take is open in another program) is removed, not left beside the take."""
    with open(take_path, "rb") as fh:
        data = fh.read()
    if os.path.exists(path) and os.path.getsize(path) == len(data):
        with open(path, "rb") as fh:
            if fh.read() == data:
                return False
    try:
        shutil.copyfile(take_path, path + ".tmp")
        os.replace(path + ".tmp", path)
    except BaseException:                         # Ctrl-C too: the stop is passed on once the work file is gone
        with contextlib.suppress(OSError):
            os.remove(path + ".tmp")
        raise
    return True


def _same_bytes(a, b):
    """Do two files hold the same bytes? False when one of them is not there or cannot be read."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            while True:
                x, y = fa.read(1 << 20), fb.read(1 << 20)
                if x != y:
                    return False
                if not x:
                    return True
    except OSError:
        return False


def _file_bytes(path):
    """The bytes of a file, or None when it is not there."""
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def _put_back(path, data):
    """Give a file the bytes it had (None: it was not there). When that cannot be done the file stays as it is."""
    with contextlib.suppress(OSError):
        if data is None:
            os.remove(path)
        else:
            with open(path, "wb") as fh:
                fh.write(data)


def scene_clock(spec, lengths):
    """The clock of a sequential scene from the length of each take: (phases, offsets, total)."""
    gap = spec.get("gap", 0.4)
    pad = spec.get("pad", 0.0)          # extra lead-in before each phase (keeps onsets off the previous tail)
    phases, offsets, t = [], [], 0.0
    for ph, d in zip(spec["phases"], lengths):
        t += pad
        phases.append({"name": ph["name"], "start": round(t, 3), "dur": round(d, 3)})
        offsets.append(t)
        t += d + gap + ph.get("pause", 0.0)      # optional dramatic silence after a phrase
    return phases, offsets, t - gap


def install(name, lines, made, offsets, length, held=False):
    """Mix the track of a scene from its takes, then put the track and the takes where the film reads them.
    -> (word marks, signatures).

    The mix is made first, in vo/.cache, so a mix that fails changes nothing. A track that already holds the bytes
    of the new mix is left as it is, so its file time changes only when its bytes do. A take the phase holds already
    is not touched. Before the track changes, the record of takes drops each phase whose file is about to change and
    lists it under "unfinished"; the phase is back on the record, and that key is gone, when write_meta() has written
    the clock and the timing files. So a run that stops half way leaves no signature on other audio, and its record
    says that it stopped. A phase that a stopped run left there, and that this run does not replace, stays listed.
    A track that cannot be swapped in (a player holds it open) changes nothing either: the record goes back to what
    it was, and the same command can be run again."""
    names = [line["name"] for line in lines]
    os.makedirs(CACHE_DIR, exist_ok=True)
    mix = os.path.join(CACHE_DIR, f"_track_{name}.mp3")
    track = os.path.join(PROJECT, f"vo_{name}.mp3")
    record = os.path.join(VO_DIR, f"{name}_takes.json")
    try:
        build_track(mix, [(item["audio"], offset) for item, offset in zip(made, offsets)], length)
        kept = {n: item["signature"] for n, item in zip(names, made) if item["kept"] and item["signature"]}
        replaced = [n for n, item in zip(names, made) if not item["kept"]]
        # a phase that a stopped run left unfinished, and that this run does not replace, stays listed
        carried = [n for n in _unfinished(name) if n not in kept]
        before = _file_bytes(record)
        try:
            record_takes(name, kept, held, unfinished=[n for n in names if n in replaced or n in carried])
            if not _same_bytes(mix, track):   # the same bytes, as after a run that sent nothing: the track and its time stay
                os.replace(mix, track)
        except OSError:                       # no file of the scene has changed yet: the record is the one of the last run again
            _put_back(record, before)
            raise
    finally:
        if os.path.exists(mix):
            os.remove(mix)
    words, takes = {}, {}
    for n, item in zip(names, made):
        if not item["kept"]:
            place(item["audio"], os.path.join(VO_DIR, f"{name}_{n}.mp3"))
        words[n] = item["words"]
        if item["signature"]:
            takes[n] = item["signature"]
    return words, takes


def _report_takes(drafts):
    print(f"   takes: {TALLY['sent']} sent to the provider, {TALLY['kept'] + TALLY['cached']} reused")
    if drafts:
        print(f"   draft, written before the take exists: {', '.join(drafts)}")


async def gen_scene(name, spec, refresh=False):
    """Sequential scene: phases back-to-back with a breath gap."""
    TALLY.update(sent=0, cached=0, kept=0)
    made = []
    for ph in spec["phases"]:
        voice = normalize_voice(VOICES[ph["voice"]])
        made.append(await take(name, ph["name"], ph["voice"], ph["text"], voice, phase_speed(ph, voice),
                               bool(ph.get("radio")), refresh))
    phases, offsets, total = scene_clock(spec, [item["length"] for item in made])
    enforce_timing(name, total, phases)
    words, takes = install(name, spec["phases"], made, offsets, total + 0.6)
    drafts = [ph["name"] for ph in spec["phases"] if ph.get("draft")]
    write_meta(name, total, phases, words, emit_timing_js=True, draft=drafts, takes=takes)
    print(f"[{name}] total={total:.2f}s")
    for p in phases:
        print(f"   {p['name']:12s} start={p['start']:7.2f} dur={p['dur']:5.2f}")
    _report_takes(drafts)


async def gen_placed(name, spec, refresh=False):
    """Placed segment: beats pinned at offsets; auto rate-bump on budget overrun."""
    TALLY.update(sent=0, cached=0, kept=0)
    seg_len = spec["length"]
    made, phases = [], []
    for b in spec["beats"]:
        voice = normalize_voice(VOICES[b["voice"]])
        speeds = [phase_speed(b, voice)]
        for _ in range(2):
            speeds.append(bump_speed(str(voice["provider"]), speeds[-1], 7))
        first = 0
        if not refresh:
            # the beat holds a faster take already, and a slower one it was chosen over is gone from the cache:
            # the take stays, and the slower ones are not sent again to be measured
            needed = [line_signature(b["voice"], b["text"], voice, s, bool(b.get("radio"))) for s in speeds]
            held = [k for k, signature in enumerate(needed) if _in_place(name, b["name"], signature)]
            if held and not all(cache_load(CACHE_DIR, signature) for signature in needed[:held[0]]):
                first = held[0]
        for attempt in range(first, 3):
            item = await take(name, b["name"], b["voice"], b["text"], voice, speeds[attempt], bool(b.get("radio")), refresh)
            d = item["length"]
            if d <= b["budget"] - 0.25 or attempt == 2:
                break
            print(f"   {b['name']}: {d:.2f}s > budget {b['budget']}s -> speed {speeds[attempt + 1]}")
        if d > b["budget"]:
            print(f"   WARN {b['name']}: {d:.2f}s exceeds budget {b['budget']}s "
                  f"(shorten the line, or shift the next beat)")
        made.append(item)
        phases.append({"name": b["name"], "start": b["at"], "dur": round(d, 3)})
    enforce_timing(name, seg_len, phases)
    words, takes = install(name, spec["beats"], made, [b["at"] for b in spec["beats"]], seg_len)
    drafts = [b["name"] for b in spec["beats"] if b.get("draft")]
    write_meta(name, seg_len, phases, words, emit_timing_js=False, draft=drafts, takes=takes)
    print(f"[{name}] placed {len(made)} beats over {seg_len}s")
    for p in phases:
        print(f"   {p['name']:6s} @{p['start']:7.2f} dur={p['dur']:6.2f}")
    _report_takes(drafts)


def parse_args(argv):
    opts = {"names": [], "script": None, "refresh": False, "autonomous": False, "reflow": False, "help": False}
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--script" or arg.startswith("--script="):
            value = arg.partition("=")[2]
            if not value:
                index += 1
                if index >= len(argv):
                    raise Usage("--script needs a file name")
                value = argv[index]
            opts["script"] = value
        elif arg in ("--refresh", "--autonomous", "--reflow"):
            opts[arg[2:]] = True
        elif arg in ("-h", "--help"):
            opts["help"] = True
        elif arg.startswith("-"):
            raise Usage(f"unknown option {arg}")
        else:
            opts["names"].append(arg)
        index += 1
    return opts


async def main(argv=None):
    try:
        opts = parse_args(list(sys.argv[1:] if argv is None else argv))
        if opts["help"]:
            print(__doc__)
            return 0
        load_script(opts["script"])
        selection = select(opts["names"])
        use_project(PROJECT)                      # makes vo/ and scenes/: only once there is something to voice
    except Usage as error:
        print(f"{error}\n{USAGE}", file=sys.stderr)
        return 2
    preflight(selection, opts["names"], opts["autonomous"])
    quiet, problems = ({}, []) if opts["reflow"] else held_scenes(selection, opts["refresh"])
    if problems:
        raise SystemExit("REFUSING: tools/revoice.py --hold wrote this clock, and a plain run would move every phase after a "
                         "changed line. No speech was synthesized.\n  " + "\n  ".join(problems)
                         + "\n  Re-voice a changed line with python tools/revoice.py <scene> --hold, or pass --reflow to let "
                         "the clock follow the script again.")
    VOICED.clear()
    for kind, name, spec in selection:
        if kind == "scene" and name in quiet:
            print(f"[{name}] its clock is held by tools/revoice.py and no line changed: nothing was voiced or written "
                  "(--reflow works the clock out again from the script)")
            if quiet[name]:
                print(f"   no record of the take of {', '.join(quiet[name])}: name a phase in tools/revoice.py to re-voice it")
        elif kind == "scene":
            await gen_scene(name, spec, opts["refresh"])
        else:
            await gen_placed(name, spec, opts["refresh"])
    return 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(asyncio.run(main()))
