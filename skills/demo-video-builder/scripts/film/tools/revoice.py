# -*- coding: utf-8 -*-
"""revoice.py - re-voice only the lines that changed, and hold the film clock.  (v5.3)

    python tools/revoice.py <scene> [phase ...] [--hold] [--airs phase:seconds[,phase:seconds]] [--dry]
                            [--reflow] [--refresh] [--autonomous] [--script FILE] [--project DIR]
    python tools/revoice.py --selftest

Every cut, scroll and highlight of a film is keyed to a spoken word, so narration that is voiced again from the
top moves all of them. This tool voices only the phases of one scene whose take is out of date, and with --hold
it keeps the start of every phase where it is.

What counts as changed
  A phase is changed when the take it needs now has another signature than the take in place. The signature is
  the sha256 of the text sent to the voice, the provider, the voice, the model, the language, the rate or tempo
  and the radio flag; vo/<scene>_takes.json holds the signatures of the takes in place (gen_vo_multivoice.py and
  this tool write it). With no phase named, every changed phase is voiced. With phases named, only those are
  looked at: a named phase that did not change is kept unless --refresh asks for a new take, and a changed phase
  that is not named keeps its old line and is listed. Narration made before v5.3 has no record of its takes:
  name the phases to re-voice. A phase that a stopped run left unfinished is re-voiced in either case (below).

What is kept
  Every other phase keeps its MP3 file untouched and its word times as they stand in vo/<scene>_words.json.

The clock
  --hold      every phase keeps the start it has now, and the narration keeps its length. The change in length
              of a re-voiced line is taken up by the silence that follows it. A line that would end more than
              0.05 s after the next phase starts (the generator's own tolerance), or after the end of the
              narration, overruns: the tool lists it, writes nothing and exits 1.
  --airs      with --hold: `--airs nb:0.6` starts the phase after "nb" 0.6 s after "nb" ends, instead of at its
              old start. Lines inside one stretch can be spaced again while everything later keeps its clock.
              It works with no changed line too: the silence gets shorter or longer and no speech is made.
  no --hold   the starts are worked out again from the lengths, the gap, the pad and the pauses, exactly as the
              generator does. Every phase after the first change moves, and the tool lists them. On a clock
              that is held this takes --reflow.
  --dry       voice the changed lines, print their new lengths and the clock, and write nothing else. The lines
              are sent to the provider and kept in vo/.cache, so the run without --dry does not send them again.

A held clock
  After a run with --hold the starts are no longer the ones the script's gap, pad and pauses give, and a plain run
  of gen_vo_multivoice.py would work them out again and move every phase after a changed line. So the run marks
  the clock as held in vo/<scene>_takes.json. The generator then leaves the scene alone while no line changed
  and refuses once one did; this tool with --hold keeps re-voicing it. On a held clock this tool asks for
  --hold or --reflow, so that leaving --hold out by mistake moves nothing. --reflow here, or
  `python gen_vo_multivoice.py <scene> --reflow`, lets the clock follow the script again.

A run that stopped half way
  A run of this tool or of the generator that stops while it replaces the files of a scene (a take that another
  program holds open, a full disk, Ctrl-C) leaves "unfinished" in vo/<scene>_takes.json: the phases whose take it
  was replacing, or an empty list when it replaced none (a run with --airs alone). Until a run finishes, the
  track, the takes, the word times and the timing files may be of different lines. The next run of this tool
  finishes it, with or without a phase named: the phases the record lists are re-voiced with the changed ones
  (from vo/.cache, so nothing is sent again while the takes are there), and the track, the clock and the timing
  files are written again even when no line changed. After a stopped run with --airs alone the track is mixed
  again at the starts the clock holds: give that --airs again to space the lines as that run would have. The
  key is gone from the record once a run has finished.

Before a line is sent the generator's own checks run: structure, the narration check with the read-aloud sign-off
(--autonomous waives the sign-off only), and pronunciation.json. With --script FILE the sign-off asked for is that
file's own (vo/script_approval.<stem>.json; python narration_lint.py approve FILE --by "<name>"), not vo_script.py's.

Writes (never with --dry, never when a held line overruns): vo_<scene>.mp3 (mixed first, from the takes at
their starts, so a mix that fails changes nothing), the MP3 of each re-voiced phase, vo/<scene>_phases.json,
vo/<scene>_words.json, vo/<scene>_takes.json, scenes/timing_<scene>.js and its node twin. When the project keeps a
media ledger (the file film.json "ledger" names, else media.jsonl), a run that wrote files ends by naming the next
step, `python tools/ledger.py adopt`: the ledger's record of the narration track is of the old bytes until then.

Exit codes: 0 done, or nothing to do; 1 a held line overruns, or the run was refused (the message starts with
REFUSING); 2 usage: an unknown scene or phase, no narration to revise, a phase list that changed.
A placed segment (PLACED in vo_script.py) is not handled here. Its beats are pinned already, and the generator
sends only the beats that changed.
Needs gen_vo_multivoice.py and tts_providers.py of v5.3: the project's own copies, else the plugin's.
"""
import asyncio
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOLERANCE = 0.05          # seconds a line may run into the next one: enforce_timing() of the generator allows the same
USAGE = ("usage: python tools/revoice.py <scene> [phase ...] [--hold] [--airs phase:seconds[,phase:seconds]] [--dry]\n"
         "                               [--reflow] [--refresh] [--autonomous] [--script FILE] [--project DIR]")


class Usage(Exception):
    """A command line or a project state the tool cannot act on: exit code 2."""


def load_generator(project):
    """gen_vo_multivoice.py as a module: the project's copy, else the plugin's. A copy from before v5.3 is never run."""
    module = sys.modules.get("gen_vo_multivoice")
    if module is not None and getattr(module, "TAKES_API", 0) >= 1:
        return module
    old = None
    for folder in (project, os.path.join(HERE, ".."), os.path.join(HERE, "..", "..")):
        folder = os.path.normpath(os.path.abspath(folder))
        path = os.path.join(folder, "gen_vo_multivoice.py")
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8", errors="replace") as fh:
            if "TAKES_API" not in fh.read():
                old = old or path
                continue
        if folder not in sys.path:
            sys.path.insert(0, folder)
        sys.modules.pop("gen_vo_multivoice", None)
        try:
            return importlib.import_module("gen_vo_multivoice")
        except ImportError as error:
            raise Usage("gen_vo_multivoice.py in %s could not be loaded (%s): copy gen_vo_multivoice.py and "
                        "tts_providers.py of v5.3 from the plugin scripts folder" % (folder, str(error)[:120]))
    raise Usage(("%s is from before v5.3 and keeps no record of its takes" % old if old else "gen_vo_multivoice.py was not found")
                + ": copy gen_vo_multivoice.py and tts_providers.py from the plugin scripts folder into the project")


def _json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _num(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


ADOPT_HINT = "next: python tools/ledger.py adopt   (the narration track changed; its ledger record is stale until then)"


def media_ledger(project):
    """The media ledger of the project when it keeps one: the file film.json "ledger" names, else media.jsonl. None
    when that file is not there."""
    cfg = _json(os.path.join(project, "film.json"))
    named = cfg.get("ledger") if isinstance(cfg, dict) else None
    path = os.path.join(project, named.strip() if isinstance(named, str) and named.strip() else "media.jsonl")
    return path if os.path.isfile(path) else None


def parse_args(argv):
    opts = {"scene": None, "phases": [], "hold": False, "dry": False, "refresh": False, "autonomous": False, "reflow": False,
            "airs": {}, "script": None, "project": None, "help": False}
    index = 0
    while index < len(argv):
        arg = argv[index]
        flag, _, value = arg.partition("=")
        if flag in ("--airs", "--script", "--project"):
            if not value:
                index += 1
                if index >= len(argv):
                    raise Usage("%s needs a value" % flag)
                value = argv[index]
            if flag == "--airs":
                for pair in value.split(","):
                    phase, _, seconds = pair.partition(":")
                    try:
                        opts["airs"][phase.strip()] = float(seconds)
                    except ValueError:
                        raise Usage('--airs takes phase:seconds, for example --airs nb:0.6 (got "%s")' % pair)
                    if not phase.strip() or opts["airs"][phase.strip()] < 0:
                        raise Usage('--airs takes phase:seconds with a silence of 0 or more (got "%s")' % pair)
            else:
                opts[flag[2:]] = value
        elif arg in ("--hold", "--dry", "--refresh", "--autonomous", "--reflow"):
            opts[arg[2:]] = True
        elif arg in ("-h", "--help"):
            opts["help"] = True
        elif arg.startswith("-"):
            raise Usage("unknown option %s" % arg)
        elif opts["scene"] is None:
            opts["scene"] = arg
        else:
            opts["phases"].append(arg)
        index += 1
    if opts["airs"] and not opts["hold"]:
        raise Usage("--airs spaces lines on a held clock: use it with --hold")
    if opts["hold"] and opts["reflow"]:
        raise Usage("--hold keeps the clock and --reflow works it out again: give one of them")
    return opts


def held_clock(names, old, lengths, total, airs):
    """Every phase at the start it has now; the phase after one named in `airs` starts that long after it ends.

    -> (phases, overruns). An overrun is (the phase, the phase it runs into or None for the end of the narration,
    the seconds over). Values of phases that did not move are the ones that were read, so they are written back
    unchanged."""
    phases, over, prev = [], [], None
    for name in names:
        start = old[name]["start"]
        if prev is not None and prev["name"] in airs:
            start = round(prev["start"] + prev["dur"] + airs[prev["name"]], 3)
        if prev is not None and prev["start"] + prev["dur"] - start > TOLERANCE:
            over.append((prev["name"], name, prev["start"] + prev["dur"] - start))
        prev = {"name": name, "start": start, "dur": lengths[name]}
        phases.append(prev)
    if prev is not None and prev["start"] + prev["dur"] - total > TOLERANCE:
        over.append((prev["name"], None, prev["start"] + prev["dur"] - total))
    return phases, over


def run(project, opts):
    G = load_generator(project)
    G.use_project(project, create=False)
    try:
        G.load_script(opts["script"])
    except G.Usage as error:
        raise Usage(str(error))
    name, script = opts["scene"], os.path.basename(G.SCRIPT)
    if name not in G.SCENES:
        if name in G.PLACED:
            raise Usage('"%s" is a placed segment: its beats are pinned already. python gen_vo_multivoice.py %s sends only '
                        "the beats that changed" % (name, name))
        raise Usage('no scene named "%s" in %s (it has: %s)' % (name, script, ", ".join(map(str, G.SCENES)) or "none"))
    spec = G.SCENES[name]
    selection = [("scene", name, spec)]
    problems = G.structure_problems(selection)
    if problems:
        raise SystemExit("REFUSING: the narration script cannot be voiced as it is. No speech was synthesized.\n  " + "\n  ".join(problems))
    names = [ph["name"] for ph in spec["phases"]]
    take_file = lambda phase: os.path.join(G.VO_DIR, "%s_%s.mp3" % (name, phase))

    # ---- the narration in place
    clock, marks = _json(os.path.join(G.VO_DIR, name + "_phases.json")), _json(os.path.join(G.VO_DIR, name + "_words.json"))
    ok = (isinstance(clock, dict) and _num(clock.get("total")) and isinstance(clock.get("phases"), list) and isinstance(marks, dict)
          and all(isinstance(p, dict) and isinstance(p.get("name"), str) and _num(p.get("start")) and _num(p.get("dur")) for p in clock["phases"]))
    if not ok:
        raise Usage("no narration of %s to revise (vo/%s_phases.json and vo/%s_words.json): run python gen_vo_multivoice.py %s first"
                    % (name, name, name, name))
    record = _json(os.path.join(G.VO_DIR, name + "_takes.json"))
    known = record["takes"] if isinstance(record, dict) and isinstance(record.get("takes"), dict) else {}
    was_held = isinstance(record, dict) and bool(record.get("held"))
    if was_held and not opts["hold"] and not opts["reflow"]:
        raise Usage('the clock of "%s" is held: add --hold to keep it, or --reflow to let it follow the script again '
                    "(every phase after a changed line then moves)" % name)
    again = "python gen_vo_multivoice.py %s%s" % (name, " --reflow" if was_held else "")
    in_place = [p["name"] for p in clock["phases"]]
    if in_place != names:
        added, gone = [n for n in names if n not in in_place], [n for n in in_place if n not in names]
        what = "; ".join(x for x in ("added: " + ", ".join(added) if added else "", "removed: " + ", ".join(gone) if gone else "",
                                     "" if added or gone else "their order changed") if x)
        raise Usage("the phases of %s in %s are not the phases of the narration in place (%s): run %s, "
                    "which makes the clock again" % (name, script, what, again))
    missing = [n for n in names if not isinstance(marks.get(n), list) or not os.path.isfile(take_file(n))]
    if missing:
        raise Usage("the take or the word times of %s are missing in vo/: run %s" % (", ".join(missing), again))
    old = {p["name"]: p for p in clock["phases"]}

    # ---- which phases to voice
    for label, given in (("phase", opts["phases"]), ("--airs phase", list(opts["airs"]))):
        unknown = [n for n in given if n not in names]
        if unknown:
            raise Usage('no %s named %s in the scene "%s" (it has: %s)' % (label, ", ".join(unknown), name, ", ".join(names)))
    if names and names[-1] in opts["airs"]:
        raise Usage('--airs %s: no phase follows "%s"' % (names[-1], names[-1]))
    G.LEXICON = G.load_lexicon(project)
    voice_of, need = {}, {}
    for ph in spec["phases"]:
        voice = G.normalize_voice(G.VOICES[ph["voice"]])
        voice_of[ph["name"]] = (voice, G.phase_speed(ph, voice))
        need[ph["name"]] = G.line_signature(ph["voice"], ph["text"], voice, voice_of[ph["name"]][1], bool(ph.get("radio")))
    changed = [n for n in names if n in known and known[n] != need[n]]
    unknown = [n for n in names if n not in known]
    # a record that says "unfinished" is of a run that stopped while it replaced the files of the scene. The phases it
    # lists are off the record: they are re-voiced here, named or not, and the track, the clock and the timing files are
    # written again even when no phase is voiced. An empty list is of a run that replaced no take (--airs alone)
    unfinished = isinstance(record, dict) and "unfinished" in record
    listed = record["unfinished"] if unfinished and isinstance(record["unfinished"], list) else []
    half = [n for n in unknown if n in listed]
    notes = []
    if opts["phases"]:
        voiced = [n for n in names if n in half or (n in opts["phases"] and (opts["refresh"] or n in changed or n in unknown))]
        notes += ["%s did not change: kept (--refresh asks for a new take)" % n for n in opts["phases"] if n not in voiced]
        notes += ["%s changed in %s and is not named: it keeps its old line" % (n, script) for n in changed if n not in opts["phases"]]
    else:
        if not known and not unfinished:
            raise Usage("vo/%s_takes.json holds no record of the takes in place (narration made before v5.3): name the phases "
                        "to re-voice, for example python tools/revoice.py %s %s --hold" % (name, name, names[0] if names else "<phase>"))
        voiced = [n for n in names if n in changed or n in half]
        notes += ["%s has no record of its take: kept; name it to re-voice it" % n for n in unknown if n not in half]
    notes += ["%s is listed as unfinished: a run stopped half way, so its take is re-voiced with the changed lines" % n for n in half]
    if unfinished and not half:
        # the stop may have come before the clock was written, or after it and before the timing files: the note holds for both
        notes.append("the last run stopped half way and replaced no take, as a run with --airs alone does%s"
                     % ("" if opts["airs"] else ": its --airs is applied only when it is given again, unless the clock holds it already"))
    if not voiced and not opts["airs"] and not unfinished:
        print("[%s] nothing to re-voice: the %d phases hold the takes their lines need" % (name, len(names)))
        for note in notes:
            print("   note: " + note)
        return 0

    # ---- the same checks as the generator, then the takes
    if voiced:
        G.preflight(selection, [name], opts["autonomous"])
    G.TALLY.update(sent=0, cached=0, kept=0)
    G.VOICED.clear()

    async def voice_all():
        made = {}
        for ph in spec["phases"]:
            if ph["name"] in voiced:
                voice, speed = voice_of[ph["name"]]
                # --refresh with phases named asks for a new take of those: an unfinished phase that is not named is not sent again
                resend = opts["refresh"] and (not opts["phases"] or ph["name"] in opts["phases"])
                made[ph["name"]] = await G.take(name, ph["name"], ph["voice"], ph["text"], voice, speed, bool(ph.get("radio")), resend)
        return made
    made = asyncio.run(voice_all())
    sent, cached = G.TALLY["sent"], G.TALLY["cached"]

    # ---- the clock
    fresh = {n: made[n]["length"] for n in voiced}
    if opts["hold"]:
        lengths = {n: (round(fresh[n], 3) if n in fresh else old[n]["dur"]) for n in names}
        phases, over = held_clock(names, old, lengths, clock["total"], opts["airs"])
        offsets, total = [p["start"] for p in phases], clock["total"]
    else:
        phases, offsets, total = G.scene_clock(spec, [fresh[n] if n in fresh else G.dur(take_file(n)) for n in names])
        over = []
    now = {p["name"]: p for p in phases}
    moved = [(n, now[n]["start"] - old[n]["start"]) for n in names if abs(now[n]["start"] - old[n]["start"]) >= 0.0005]

    # ---- the report
    print("[%s] %d of %d phases re-voiced (%d sent to the provider, %d from vo/.cache), %d kept as they are"
          % (name, len(voiced), len(names), sent, cached, len(names) - len(voiced)))
    for n in voiced:
        print("   %-12s %6.2f s  (was %6.2f, %+.2f)" % (n, now[n]["dur"], old[n]["dur"], now[n]["dur"] - old[n]["dur"]))
    for left, right in zip(names, names[1:]):
        if left in voiced or right in voiced or left in opts["airs"]:
            air = now[right]["start"] - (now[left]["start"] + now[left]["dur"])
            was = old[right]["start"] - (old[left]["start"] + old[left]["dur"])
            if abs(air - was) >= 0.0005 and air >= -TOLERANCE:
                print("   %-12s starts %.2f s after %s ends (was %.2f)" % (right, max(air, 0.0), left, was))
    if moved:
        print("   moved: " + ", ".join("%s %+.2f s" % item for item in moved))
    elif opts["hold"] and not over:
        print("   every start is held")
    print("   narration %.3f s%s" % (total, " as before" if abs(total - clock["total"]) < 0.0005 else " (was %.3f)" % clock["total"]))
    for note in notes:
        print("   note: " + note)
    for phase, into, seconds in over:
        print("   OVERRUN  %s ends %.2f s after %s. Shorten the line, raise its rate by 5 percent at most, give it room "
              "with --airs, or run without --hold and let the later phases move."
              % (phase, seconds, ("%s starts" % into) if into else "the narration ends"))
    if over or opts["dry"]:
        print("   nothing was written%s" % ("; the new takes are in vo/.cache" if voiced else ""))
        return 1 if over else 0

    # ---- write, as the generator does: the track is mixed first, then the re-voiced takes go in place, then the clock
    items = [made[n] if n in made else {"audio": take_file(n), "words": marks[n], "signature": known.get(n), "kept": True}
             for n in names]
    G.enforce_timing(name, total, phases)
    words, takes = G.install(name, spec["phases"], items, offsets, total + 0.6, held=opts["hold"])
    G.write_meta(name, total, phases, words, emit_timing_js=True, draft=[ph["name"] for ph in spec["phases"] if ph.get("draft")],
                 takes=takes, held=opts["hold"])
    touched = [n for n in names if n in voiced or any(n == m for m, _ in moved)]
    print("   written: vo_%s.mp3, vo/%s_phases.json, vo/%s_words.json, vo/%s_takes.json, scenes/timing_%s.js" % ((name,) * 5))
    if touched or not unfinished:
        print("   Picture events keyed to words of %s have new times; events keyed to the other phases are where they were."
              % ", ".join(touched))
    else:                                         # a stopped run that is finished here with no take and no start changed (--airs alone)
        print("   Every phase keeps its take and its start: the track and the timing files are written again from the clock in place.")
    if unfinished and "unfinished" not in (_json(os.path.join(G.VO_DIR, name + "_takes.json")) or {}):
        print("   The run that stopped half way is finished: the track, the takes, the word times and the timing files agree again.")
    if opts["hold"]:
        print("   The clock is held: gen_vo_multivoice.py leaves this scene alone, and refuses once a line changes, until --reflow.")
    elif was_held:
        print("   The clock is no longer held: it follows the gap, the pad and the pauses of the script again.")
    if media_ledger(project):                     # the track was written again: the record the ledger holds of it is of the old bytes
        print("   " + ADOPT_HINT)
    return 0


def main(argv):
    if "--selftest" in argv:
        return selftest()
    try:
        opts = parse_args(argv)
        if opts["help"]:
            print(__doc__)
            return 0
        if not opts["scene"]:
            raise Usage("name the scene to revise")
        return run(os.path.abspath(opts["project"] or "."), opts)
    except Usage as error:
        print("revoice: %s\n%s" % (error, USAGE), file=sys.stderr)
        return 2


# ------------------------------------------------------------------------------------------------ selftest
VO = '''VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%%"), "guide": ("en-GB-AcmeTwoNeural", "+0%%")}
SCENES = {"film": {"gap": 0.4, "pad": 0.1, "phases": [
    {"name": "hook", "voice": "narrator", "text": "Every Monday the operations lead at Acme Freight asks which depots fell behind."},
    {"name": "nb", "voice": "guide", "text": "%(nb)s"%(nb_more)s},
    {"name": "ask", "voice": "guide", "pause": 1.0, "text": "%(ask)s"},
    {"name": "close", "voice": "narrator", "text": "%(close)s"},
%(more)s]}}
PLACED = {"walk": {"length": 20.0, "beats": [
    {"name": "b1", "voice": "guide", "at": 0.5, "budget": 8.0, "text": "This is the depot board, with one row for each depot."},
]}}
'''
LINES = {'nb': 'The notebook counts the late loads for each depot.', 'ask': 'Which depots fell behind last week?',
         'close': 'This Monday the answer arrived before the first truck left.', 'nb_more': '', 'more': ''}


def selftest():
    import contextlib
    import hashlib
    import io
    import shutil
    import tempfile
    ok = [True, 0]

    def t(cond, label, detail=''):
        ok[1] += 1
        if not cond:
            ok[0] = False
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('   <- %s' % (detail,)) if detail != '' and not cond else ''))

    tmp = tempfile.mkdtemp(prefix='revoice_')
    keep_bytecode = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    G = load_generator(tmp)
    saved = {k: getattr(G, k) for k in ('render_voice', 'dur', 'build_track', 'radioize', 'PROJECT', 'VO_DIR', 'SCENE_DIR', 'CACHE_DIR',
                                        'VOICES', 'SCENES', 'PLACED', 'SCRIPT', 'LEXICON')}
    sent = []

    async def fake_render(text, voice, speed, path, tries=4):
        """A stand-in for the provider: 0.4 s a word at +0%, a file that names its own length, evenly spaced word marks."""
        tokens = text.split()
        step = 0.4 / (1 + int(str(speed).strip('%')) / 100.0)
        with open(path, 'wb') as fh:
            fh.write(('TAKE %.3f %s %s|%s' % (step * len(tokens), voice['voice'], speed, text)).encode('utf-8'))
        sent.append(text)
        return [{'t': round(step * i, 3), 'd': round(step * 0.75, 3), 'w': w} for i, w in enumerate(tokens)]

    def fake_dur(path):
        with open(path, 'rb') as fh:
            return float(fh.read(40).split(b' ')[1])

    def fake_track(out_path, placed, total):
        with open(out_path, 'w', encoding='utf-8') as fh:
            fh.write('TRACK %.3f\n' % total + ''.join('%s @%d\n' % (os.path.basename(f), int(off * 1000)) for f, off in placed))

    def script(**lines):
        with open(os.path.join(tmp, 'vo_script.py'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(VO % dict(LINES, **lines))

    def cli(*args):
        """(exit code, what was printed, how many lines were sent to the provider)."""
        before, out, err = len(sent), io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = main(list(args) + ['--project', tmp])
            except SystemExit as stop:
                code = 1 if isinstance(stop.code, str) else (stop.code or 0)
                out.write(str(stop.code))
        return code, out.getvalue() + err.getvalue(), len(sent) - before

    def generate(*args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = asyncio.run(G.main(list(args)))
            except SystemExit as stop:
                code = 1 if isinstance(stop.code, str) else (stop.code or 0)
                out.write(str(stop.code))
        return code, out.getvalue()

    def state():
        """Every narration file of the project: its sha256 and the moment it was written."""
        found = {}
        for root, _, names in os.walk(tmp):
            if '.cache' in root or '__pycache__' in root:
                continue
            for nm in names:
                if nm == 'vo_script.py':
                    continue
                path = os.path.join(root, nm)
                with open(path, 'rb') as fh:
                    found[os.path.relpath(path, tmp).replace(os.sep, '/')] = (hashlib.sha256(fh.read()).hexdigest(), os.stat(path).st_mtime_ns)
        return found

    def clock():
        return _json(os.path.join(tmp, 'vo', 'film_phases.json'))

    def starts():
        return {p['name']: p['start'] for p in clock()['phases']}

    def files():
        """The sha256 of every narration file of the project, without the moment it was written."""
        return {rel: seen[0] for rel, seen in state().items()}

    def record():
        return _json(os.path.join(tmp, 'vo', 'film_takes.json'))

    def offsets():
        """The milliseconds at which the stand-in track places each take."""
        with open(os.path.join(tmp, 'vo_film.mp3'), encoding='utf-8') as fh:
            return [ln.rsplit('@', 1)[1] for ln in fh.read().splitlines()[1:]]

    kept = {}

    def keep(tag):
        """Copy the project as it is now, so that a later step can start from this state again."""
        kept[tag] = '%s_%s' % (tmp, tag)
        shutil.rmtree(kept[tag], ignore_errors=True)
        shutil.copytree(tmp, kept[tag])

    def back(tag):
        """Make the project the copy keep(tag) made: every file as it was then, its time too, and no file that was not
        there. No folder is removed, since a folder that was just emptied cannot always be removed at once."""
        there = kept[tag]
        for root, _, names in os.walk(tmp):
            for nm in names:
                if not os.path.isfile(os.path.join(there, os.path.relpath(os.path.join(root, nm), tmp))):
                    os.remove(os.path.join(root, nm))
        for root, _, names in os.walk(there):
            target = os.path.normpath(os.path.join(tmp, os.path.relpath(root, there)))
            os.makedirs(target, exist_ok=True)
            for nm in names:
                shutil.copy2(os.path.join(root, nm), os.path.join(target, nm))

    def stop_at(holder, attr, stand_in, *args):
        """One run of the tool while a step it takes is replaced by a stand-in that stops it. -> the name of the error."""
        real = getattr(holder, attr)
        setattr(holder, attr, stand_in(real))
        try:
            cli(*args)
        except (OSError, RuntimeError) as stop:
            return type(stop).__name__
        finally:
            setattr(holder, attr, real)
        return None

    def take_held_open(real):
        """os.replace as it is when another program holds the take of nb open: that one swap is refused."""
        def replace(src, dst):
            if os.path.basename(dst) == 'film_nb.mp3':
                raise PermissionError(13, 'stand-in: the take is open in another program', dst)
            return real(src, dst)
        return replace

    def no_timing_files(real):
        """write_meta() as it is, with the folder of the timing files gone while it runs: it stops where it opens the first."""
        def meta(*args, **more):
            scenes, G.SCENE_DIR = G.SCENE_DIR, os.path.join(G.SCENE_DIR, 'not_there')
            try:
                return real(*args, **more)
            finally:
                G.SCENE_DIR = scenes
        return meta

    try:
        G.render_voice, G.dur, G.build_track, G.radioize = fake_render, fake_dur, fake_track, lambda path: None
        G.use_project(tmp)

        # ---- usage, before any narration exists
        script()
        code, out, n = cli('film', '--hold')
        t(code == 2 and 'no narration of film to revise' in out and n == 0, 'a scene that was never voiced is a usage error (exit 2)', out)
        code, out = generate()
        t(code == 0 and len(sent) == 5 and os.path.isfile(os.path.join(tmp, 'vo', 'film_takes.json')),
          'fixture: the generator voices four phases and one placed beat, and records their takes', out)
        first = starts()
        t(first == {'hook': 0.1, 'nb': 5.8, 'ask': 9.9, 'close': 13.8} and clock()['total'] == 17.8, 'fixture: the clock of the fake voice', (first, clock()['total']))
        code, out, n = cli('opener', '--hold')
        t(code == 2 and 'no scene named "opener"' in out and 'film' in out, 'an unknown scene is a usage error that names the scenes', out)
        code, out, n = cli('walk', '--hold')
        t(code == 2 and 'placed segment' in out and n == 0, 'a placed segment is sent to the generator, not handled here', out)
        code, out, n = cli('film', 'title', '--hold')
        t(code == 2 and 'no phase named title' in out, 'an unknown phase is a usage error', out)
        code, out, n = cli('film', '--airs', 'nb:0.5')
        code2, out2, _ = cli('film', '--hold', '--airs', 'close:0.5')
        code3, out3, _ = cli('film', '--hold', '--airs', 'nb=half')
        code4, out4, _ = cli('film', '--fast')
        code5, out5, _ = cli('--hold')
        t(code == 2 and 'with --hold' in out and code2 == 2 and 'no phase follows' in out2 and code3 == 2 and code4 == 2
          and 'unknown option --fast' in out4 and code5 == 2 and 'name the scene' in out5,
          '--airs without --hold, --airs on the last phase, a malformed --airs, an unknown option and no scene are usage errors')

        # ---- nothing changed
        before = state()
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 0 and 'nothing to re-voice' in out and state() == before, 'no changed line: nothing is sent and no file is touched', out)

        # ---- one line gets shorter: the clock is held
        script(nb='The notebook counts the late loads.')                        # 6 words: 2.4 s, was 3.6 s
        code, out, n = cli('film', '--hold')
        after = state()
        same = [f for f in before if f in after and before[f] == after[f]]
        t(code == 0 and n == 1 and sent[-1] == 'The notebook counts the late loads.', 'one changed line: one line is sent', out)
        t(all('vo/film_%s.mp3' % p in same for p in ('hook', 'ask', 'close')) and 'vo/film_nb.mp3' not in same,
          'the other takes are byte for byte the files they were, and were not written again', sorted(same))
        words = _json(os.path.join(tmp, 'vo', 'film_words.json'))
        t(list(words) == ['hook', 'nb', 'ask', 'close'] and len(words['nb']) == 6 and len(words['hook']) == 13 and 'd' in words['nb'][0],
          'the word times of the re-voiced phase are new; the other phases keep theirs')
        t(starts() == first and clock()['total'] == 17.8 and 'every start is held' in out and 'as before' in out,
          '--hold: every phase keeps its start and the narration keeps its length', (starts(), out))
        t([p['dur'] for p in clock()['phases']] == [5.2, 2.4, 2.4, 4.0] and 'ask starts 1.70 s after nb ends (was 0.50)' in ' '.join(out.split()),
          'the shorter line leaves its time to the silence after it, and the report says how long that is', out)
        js = open(os.path.join(tmp, 'scenes', 'timing_film.js'), encoding='utf-8').read()
        track = open(os.path.join(tmp, 'vo_film.mp3'), encoding='utf-8').read()
        t('"start": 5.8, "dur": 2.4' in js and [ln.rsplit('@', 1)[1] for ln in track.splitlines()[1:]] == ['100', '5800', '9900', '13800']
          and 'film_close.mp3 @13800' in track and track.startswith('TRACK 18.400'),
          'the timing file and the track are made again at the held starts', track)
        t('events keyed to words of nb have new times' in out, 'the report names the phases whose picture events moved', out)
        t('written: vo_film.mp3' in out and 'ledger.py adopt' not in out, 'a project that keeps no media ledger is not told to adopt anything', out)
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 0 and 'nothing to re-voice' in out, 'a second run finds nothing to do: the record of takes was updated')

        # ---- the held clock is not undone by a plain run of the generator
        held = state()
        t(_json(os.path.join(tmp, 'vo', 'film_takes.json')).get('held') is True, 'a run with --hold marks the clock as held')
        code, out = generate('film')
        t(code == 0 and 'its clock is held' in out and state() == held, 'the generator leaves a held scene alone while no line changed', out)
        script(nb='The notebook counts the late loads for each depot.')
        before_sent = len(sent)
        code, out = generate('film')
        t(code == 1 and len(sent) == before_sent and 'REFUSING' in out and 'film: nb changed' in out and 'revoice.py <scene> --hold' in out
          and '--reflow' in out and state() == held, 'and refuses, before anything is sent, once a line changed', out)
        script(nb='The notebook counts the late loads.')

        # ---- one line gets longer than its slot: overrun
        long_nb = 'The notebook counts the late loads for each depot this week.'                      # 11 words: 4.4 s
        script(nb=long_nb)
        before = state()
        code, out, n = cli('film', '--hold')
        t(code == 1 and 'OVERRUN  nb ends 0.30 s after ask starts' in out and 'nothing was written' in out and n == 1,
          '--hold: a line that runs into the next phase exits 1 and says by how much', out)
        t(state() == before, 'an overrun writes nothing: the take in place, the clock and the track are as they were')
        code, out, n = cli('film', '--hold', '--dry')
        t(code == 1 and n == 0 and '0 sent to the provider, 1 from vo/.cache' in out, 'the refused take is in the cache: asking again sends nothing', out)

        # ---- --airs gives it room inside the stretch, later phases keep their clock
        code, out, n = cli('film', '--hold', '--airs', 'nb:0.3', '--dry')
        t(code == 0 and n == 0 and 'moved: ask +0.60 s' in out and 'nothing was written' in out and state() == before,
          '--dry prints the clock and writes nothing', out)
        code, out, n = cli('film', '--hold', '--airs', 'nb:0.3')
        now = starts()
        t(code == 0 and n == 0 and now == {'hook': 0.1, 'nb': 5.8, 'ask': 10.5, 'close': 13.8} and clock()['total'] == 17.8,
          '--airs: the phase after the named one starts that long after it ends; the phases after that keep their start', (now, out))
        t('moved: ask +0.60 s' in out and 'close' not in out.split('moved:')[1].split('\n')[0] and 'events keyed to words of nb, ask' in out,
          'the report lists the phase that moved, and only that one', out)
        code, out, n = cli('film', '--hold', '--airs', 'nb:2.5')
        t(code == 1 and 'OVERRUN  ask ends 1.30 s after close starts' in out and starts() == now,
          'an --airs that pushes the next line into the one after it overruns too', out)
        code, out, n = cli('film', '--hold', '--airs', 'nb:0.1,ask:0.2')
        t(code == 0 and n == 0 and starts() == {'hook': 0.1, 'nb': 5.8, 'ask': 10.3, 'close': 12.9} and clock()['total'] == 17.8
          and '0 of 4 phases re-voiced' in out,
          '--airs with no changed line cuts or adds silence and makes no speech', (starts(), out))

        # ---- the last line: the end of the narration is held too
        script(nb=long_nb, close='This Monday the answer arrived before the first truck left the yard at six.')     # 14 words: 5.6 s
        before = state()
        code, out, n = cli('film', '--hold')
        t(code == 1 and 'OVERRUN  close ends 0.70 s after the narration ends' in out and state() == before,
          '--hold: a last line that runs past the end of the narration overruns', out)

        # ---- without --hold the clock is the generator's; on a held clock that takes --reflow
        script(nb=long_nb, close='This Monday the answer arrived early.')            # 6 words: 2.4 s
        code, out, n = cli('film')
        code2, out2, _ = cli('film', '--hold', '--reflow')
        t(code == 2 and n == 0 and 'is held: add --hold to keep it, or --reflow' in out and state() == before and code2 == 2 and 'give one of them' in out2,
          'a held clock asks for --hold or --reflow: leaving --hold out by mistake moves nothing', out)
        code, out, n = cli('film', '--reflow')
        mine = clock()
        t(code == 0 and n == 1 and 'moved: ask +0.40 s, close +1.70 s' in out and mine['total'] == 17.0,
          'no --hold: the phases after a change move, and are listed', out)
        t('held' not in _json(os.path.join(tmp, 'vo', 'film_takes.json')) and 'no longer held' in out, 'and the clock is no longer marked as held', out)
        shutil.rmtree(os.path.join(tmp, 'vo', '.cache'))
        code, out = generate('film')
        t(code == 0 and clock() == mine, 'no --hold gives the clock a full run of the generator gives', (mine, clock()))

        # ---- named phases
        script(nb='The notebook counts every late load.', close='This Monday the answer came early.')
        before = state()
        code, out, n = cli('film', 'close', '--hold')
        t(code == 0 and n == 1 and sent[-1].startswith('This Monday') and 'nb changed in vo_script.py and is not named: it keeps its old line' in out
          and state()['vo/film_nb.mp3'] == before['vo/film_nb.mp3'],
          'a named phase is voiced; a changed phase that is not named keeps its old line and is listed', out)
        code, out, n = cli('film', 'hook', '--hold')
        t(code == 0 and n == 0 and 'hook did not change: kept' in out, 'a named phase that did not change is kept and not sent', out)
        code, out, n = cli('film', 'hook', '--hold', '--refresh')
        t(code == 0 and n == 1 and sent[-1].startswith('Every Monday'), '--refresh asks for a new take of a named phase that did not change', out)
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 1 and sent[-1] == 'The notebook counts every late load.', 'the phase that was left out is still found as changed on the next run', out)

        # ---- the next step: a project that keeps a media ledger is told to adopt the new track, once files were written
        ledger = os.path.join(tmp, 'media.jsonl')
        with open(ledger, 'w', encoding='utf-8') as fh:
            fh.write('{"_comment": "the media ledger of this fixture"}\n')
        script(nb='The notebook counts each late load.', close='This Monday the answer came early.')
        _, dry, _ = cli('film', '--hold', '--dry')
        code, out, n = cli('film', '--hold')
        _, idle, _ = cli('film', '--hold')
        t(code == 0 and out.count(ADOPT_HINT) == 1 and out.rstrip().endswith(ADOPT_HINT) and 'nothing was written' in dry and 'ledger.py adopt' not in dry
          and 'nothing to re-voice' in idle and 'ledger.py adopt' not in idle,
          'a project with a media ledger: a run that wrote files ends with the next step; a dry run and a run with nothing to do name none', out)
        os.remove(ledger)
        with open(os.path.join(tmp, 'film.json'), 'w', encoding='utf-8') as fh:
            json.dump({'ledger': 'records/media.jsonl'}, fh)
        script(nb='The notebook lists each late load.', close='This Monday the answer came early.')
        code, out, n = cli('film', '--hold')
        os.makedirs(os.path.join(tmp, 'records'))
        with open(os.path.join(tmp, 'records', 'media.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write('{"_comment": "the media ledger of this fixture"}\n')
        script(nb='The notebook counts each late load.', close='This Monday the answer came early.')
        code2, out2, n2 = cli('film', '--hold')
        t(code == 0 and 'written: vo_film.mp3' in out and 'ledger.py adopt' not in out and code2 == 0 and n2 == 0 and out2.count(ADOPT_HINT) == 1,
          'the ledger is the file film.json "ledger" names: while that file is not there nothing is said, and with it the step is named', out + out2)
        os.remove(os.path.join(tmp, 'film.json'))
        shutil.rmtree(os.path.join(tmp, 'records'))

        # ---- a mix that fails changes nothing; a stop after the mix leaves no signature on other audio
        script(nb='The notebook lists every late load.', close='This Monday the answer came early.')      # as long as the line in place
        before = state()

        def stopped(*args, **more):
            raise RuntimeError('stopped')
        G.build_track = stopped
        try:
            cli('film', '--hold')
            failed = False
        except RuntimeError:
            failed = True
        G.build_track = fake_track
        t(failed and state() == before, 'a mix that fails leaves the takes, the track, the clock and the record as they were')
        write_meta, G.write_meta = G.write_meta, stopped
        try:
            cli('film', '--hold')
        except RuntimeError:
            pass
        G.write_meta = write_meta
        rec = _json(os.path.join(tmp, 'vo', 'film_takes.json'))['takes']
        t(list(rec) == ['hook', 'ask', 'close'], 'a run that stops before the clock is written takes the re-voiced phase off the record', rec)
        script(nb='The notebook counts every late load.', close='This Monday the answer came early.')     # the line the clock still describes
        code, out, n = cli('film', 'nb', '--hold')
        with open(os.path.join(tmp, 'vo', 'film_nb.mp3'), encoding='utf-8') as fh:
            in_place = fh.read()
        t(code == 0 and n == 0 and in_place.endswith('counts every late load.')
          and list(_json(os.path.join(tmp, 'vo', 'film_takes.json'))['takes']) == ['hook', 'nb', 'ask', 'close'],
          'naming the phase puts the take of its line back from the cache, and back on the record', out)

        # ---- narration made before v5.3: no record of the takes
        os.remove(os.path.join(tmp, 'vo', 'film_takes.json'))
        script(nb='The notebook counts every late load.', close='This Monday the answer came early.', ask='Which depots fell behind?')
        code, out, n = cli('film', '--hold')
        t(code == 2 and 'name the phases' in out and n == 0, 'no record of the takes and no phase named: a usage error that says what to do', out)
        code, out, n = cli('film', 'ask', '--hold')
        rec = _json(os.path.join(tmp, 'vo', 'film_takes.json'))
        t(code == 0 and n == 1 and list(rec['takes']) == ['ask'], 'with the phase named it is voiced, and its take is on record from then on', out)
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 0 and 'hook has no record of its take: kept' in out, 'phases without a record are kept and listed', out)

        # ---- the phase list changed, a missing take
        script(more='    {"name": "end", "voice": "narrator", "text": "The board is clear."},\n')
        code, out, n = cli('film', '--hold')
        t(code == 2 and 'added: end' in out and 'gen_vo_multivoice.py film' in out and n == 0, 'a new phase has no start to hold: the generator makes the clock', out)
        script(nb='The notebook counts every late load.', close='This Monday the answer came early.', ask='Which depots fell behind?')
        os.rename(os.path.join(tmp, 'vo', 'film_hook.mp3'), os.path.join(tmp, 'vo', 'film_hook.bak'))
        code, out, n = cli('film', 'ask', '--hold', '--refresh')
        os.rename(os.path.join(tmp, 'vo', 'film_hook.bak'), os.path.join(tmp, 'vo', 'film_hook.mp3'))
        t(code == 2 and 'the take or the word times of hook are missing' in out and n == 0, 'a take that is gone is reported before anything is sent', out)

        # ---- structure and drafts
        script(nb_more=', "draft": True')
        code, out = generate('film', '--reflow')
        t(code == 0 and 'held' not in _json(os.path.join(tmp, 'vo', 'film_takes.json')), '--reflow lets the generator make a held clock again', out)
        script(nb='The notebook counts every late load of the week.', nb_more=', "draft": True')
        code, out, n = cli('film', '--hold')
        t(code == 0 and clock().get('draft') == ['nb'], 'a draft phase stays listed under "draft" after a re-voice', clock())
        script(nb='')
        code, out, n = cli('film', '--hold')
        t(code == 1 and out.count('REFUSING') == 1 and 'film/nb: no text to speak' in out and n == 0, 'a phase with no text refuses before anything is sent', out)

        # ---- the narration check of the generator runs first (when narration_lint.py is beside it)
        NL, why = G._narration_lint()
        if NL is None:
            print('  note  the narration check is not beside the generator here (%s): its two checks were skipped' % why)
        else:
            with open(os.path.join(tmp, 'qa.json'), 'w', encoding='utf-8') as fh:
                json.dump({'narration': {'require_signoff': 'off'}}, fh)
            script(close='This Monday the answer arrived 30% sooner.')
            code, out, n = cli('film', '--hold')
            t(code == 1 and 'REFUSING: the narration check' in out and 'unspeakable' in out and n == 0,
              'a configured project: a line that fails the narration check is not sent', out[-400:])
            script(close='This Monday the answer arrived before lunch.')
            code, out, n = cli('film', '--hold')
            t(code == 0 and n == 1 and 'narration check: no failing finding' in out, 'the same project with a plain line is voiced', out)
            os.remove(os.path.join(tmp, 'qa.json'))

        # ---- a run that stopped half way: the record says "unfinished", and the next run of this tool finishes it
        short = 'The notebook counts the late loads.'                           # 6 words: 2.4 s, was 3.6 s
        script()
        reflowed, _ = generate('film', '--reflow')                              # the clock of the script again, not held
        script(nb=short)
        keep('plain')
        cli('film', '--hold')
        want = files()                                                          # what a run that never stops leaves
        back('plain')
        err = stop_at(os, 'replace', take_held_open, 'film', '--hold')
        rec = record()
        t(reflowed == 0 and starts() == first and err == 'PermissionError' and rec.get('unfinished') == ['nb'] and list(rec['takes']) == ['hook', 'ask', 'close']
          and rec.get('held') is True and not [f for f in os.listdir(os.path.join(tmp, 'vo')) if f.endswith('.tmp')],
          'fixture: a re-voice whose take cannot be swapped in leaves "unfinished": [nb] on the record, nb off it and no work file', (err, rec))
        code, out = generate('film')
        t(code == 1 and 'film: the last run stopped half way' in out and 'python tools/revoice.py film nb --hold finishes it' in out,
          'the generator refuses that scene and names this tool', out)
        before = state()
        code, out, n = cli('film', '--hold', '--dry')
        t(code == 0 and n == 0 and 'nothing to re-voice' not in out and 'nothing was written' in out and state() == before,
          '--dry over an unfinished record takes the line from vo/.cache and writes nothing: the record still says unfinished', out)
        code, out, n = cli('film', '--hold')
        rec = record()
        t(code == 0 and n == 0 and 'nothing to re-voice' not in out and '1 of 4 phases re-voiced (0 sent to the provider, 1 from vo/.cache)' in out
          and 'nb is listed as unfinished' in out and 'The run that stopped half way is finished' in out,
          'the same command with no phase named finishes the run: the take comes from vo/.cache and nothing is sent', out)
        t('unfinished' not in rec and list(rec['takes']) == ['hook', 'nb', 'ask', 'close'] and rec.get('held') is True and files() == want,
          'the key is gone from the record, nb is back on it, and every file is the one of a run that never stopped', rec)
        code, out, n = cli('film', '--hold')
        code2, out2 = generate('film')
        t(code == 0 and n == 0 and 'nothing to re-voice' in out and code2 == 0 and 'its clock is held' in out2,
          'after that this tool has nothing to do, and the generator leaves the scene alone again', out + out2)
        back('plain')
        stop_at(os, 'replace', take_held_open, 'film', '--hold')
        code, out, n = cli('film', 'nb', '--hold')
        t(code == 0 and n == 0 and 'unfinished' not in record() and files() == want,
          'the command the generator names, with the phase, finishes it the same way', out)
        back('plain')
        stop_at(os, 'replace', take_held_open, 'film', '--hold')
        shutil.rmtree(os.path.join(tmp, 'vo', '.cache'), ignore_errors=True)   # its files are gone: the row below counts the line that is sent
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 1 and sent[-1] == short and 'unfinished' not in record() and files() == want,
          'with vo/.cache deleted after the stop the line is sent once, and the files are the same', out)
        back('plain')
        err = stop_at(G, 'write_meta', no_timing_files, 'film', '--hold')
        with open(os.path.join(tmp, 'scenes', 'timing_film.js'), encoding='utf-8') as fh:
            js = fh.read()
        t(err == 'FileNotFoundError' and record().get('unfinished') == ['nb'] and clock()['phases'][1]['dur'] == 2.4 and '"start": 5.8, "dur": 3.6' in js,
          'fixture: a stop after the clock and the word times, before the timing files: the clock is new, the timing file old', (err, record()))
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 0 and 'unfinished' not in record() and files() == want,
          'the same command finishes that run too: the timing files hold the new clock', out)

        # ---- a run with --airs alone replaces no take: the list is empty, and the stopped run is named
        keep('held')
        cli('film', '--hold', '--airs', 'nb:0.3')
        aired = files()
        back('held')
        err = stop_at(G, 'write_meta', lambda real: stopped, 'film', '--hold', '--airs', 'nb:0.3')
        rec = record()
        t(err == 'RuntimeError' and rec.get('unfinished') == [] and list(rec['takes']) == ['hook', 'nb', 'ask', 'close']
          and offsets() == ['100', '5800', '8500', '13800'] and starts() == first,
          'fixture: a run with --airs alone that stops before the clock leaves "unfinished": [], every take on the record and a track ahead of the clock',
          (err, rec, offsets()))
        code, out = generate('film')
        t(code == 1 and 'python tools/revoice.py film --hold finishes it, with the --airs of that run' in out,
          'the generator names this tool and the --airs of that run', out)
        keep('stopped')
        code, out, n = cli('film', '--hold')
        t(code == 0 and n == 0 and 'nothing to re-voice' not in out and '0 of 4 phases re-voiced' in out
          and 'replaced no take, as a run with --airs alone does: its --airs is applied only when it is given again' in out
          and 'Every phase keeps its take and its start' in out and 'unfinished' not in record()
          and offsets() == ['100', '5800', '9900', '13800'] and starts() == first,
          'with no --airs the stopped run is named, and the track is mixed again at the starts the clock holds', (out, offsets()))
        back('stopped')
        code, out, n = cli('film', '--hold', '--airs', 'nb:0.3')
        t(code == 0 and n == 0 and 'as a run with --airs alone does' in out and 'only when it is given again' not in out
          and 'unfinished' not in record() and files() == aired,
          'with that --airs given again it is applied: every file is the one of a run that never stopped', out)
        code, out, n = cli('film', '--hold', '--airs', 'nb:0.3')
        t(code == 0 and n == 0 and 'stopped half way' not in out and 'Every phase keeps its take and its start' not in out and files() == aired,
          'the same command again, over a record that no longer says unfinished, names no stopped run and writes the same files', out)
        back('held')
        err = stop_at(G, 'write_meta', no_timing_files, 'film', '--hold', '--airs', 'nb:0.3')
        rec = record()
        code, out, n = cli('film', '--hold')
        t(err == 'FileNotFoundError' and rec.get('unfinished') == [] and code == 0 and n == 0 and 'unless the clock holds it already' in out
          and 'unfinished' not in record() and files() == aired,
          'a run with --airs alone that stops after the clock, before the timing files: with no --airs the files are those of a run that never stopped',
          (err, rec, out))

        # ---- narration made before v5.3 (no record of its takes), and runs that name a phase
        os.remove(os.path.join(tmp, 'vo', 'film_takes.json'))
        script(nb='The notebook lists the late loads.')
        err = stop_at(os, 'replace', take_held_open, 'film', 'nb', '--hold')
        rec = record()
        code, out, n = cli('film', '--hold')
        after = record()
        t(err == 'PermissionError' and rec == {'scene': 'film', 'takes': {}, 'held': True, 'unfinished': ['nb']} and code == 0 and n == 0
          and 'name the phases' not in out and list(after['takes']) == ['nb'] and 'unfinished' not in after
          and 'hook has no record of its take: kept' in out and 'nb has no record' not in out,
          'narration with no record of its takes: the phase a stopped run left unfinished is finished with no phase named, and the others are kept and listed',
          (rec, out))
        script()
        generate('film', '--reflow')
        script(nb=short)
        stop_at(os, 'replace', take_held_open, 'film', '--hold')
        script(nb=short, close='This Monday the answer was on time.')         # 7 words: 2.8 s
        code, out, n = cli('film', 'close', '--hold')
        rec = record()
        t(code == 0 and n == 1 and sent[-1] == 'This Monday the answer was on time.'
          and '2 of 4 phases re-voiced (1 sent to the provider, 1 from vo/.cache)' in out
          and 'unfinished' not in rec and list(rec['takes']) == ['hook', 'nb', 'ask', 'close'],
          'a run that names another phase puts the unfinished one in place too', out)
        script(nb='The notebook counts late loads.', close='This Monday the answer was on time.')       # 5 words: 2.0 s
        stop_at(os, 'replace', take_held_open, 'film', '--hold')
        code, out, n = cli('film', 'hook', '--hold', '--refresh')
        t(code == 0 and n == 1 and sent[-1].startswith('Every Monday') and '2 of 4 phases re-voiced (1 sent to the provider, 1 from vo/.cache)' in out
          and 'unfinished' not in record(),
          '--refresh sends the phase it names again and not the unfinished one, whose take still comes from vo/.cache', out)
        t(not os.path.isdir(os.path.join(tmp, '__pycache__')), 'no bytecode folder is left in the project')
    finally:
        for key, value in saved.items():
            setattr(G, key, value)
        sys.dont_write_bytecode = keep_bytecode
        for folder in [tmp] + list(kept.values()):
            shutil.rmtree(folder, ignore_errors=True)
    print('\nrevoice.py selftest: %s (%d checks)' % ('PASS' if ok[0] else 'FAIL', ok[1]))
    return 0 if ok[0] else 1


if __name__ == '__main__':
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
