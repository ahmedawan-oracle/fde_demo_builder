# -*- coding: utf-8 -*-
"""cutdown_gate.py - every cut-down list of the project still cuts cleanly.  (qa_film.py plug-in, v5.3)

  cutdown joins   for every list cuts/<name>.json (tools/cutdown.py; a file whose name starts with "_" is parked and
                  is not read), resolved against the film as it is now:
                    words    no segment starts or ends where the voice sounds. The voice is measured (ffmpeg
                             silencedetect on out/stem_vo_<name>.wav, or on vo_<name>.mp3 when the build wrote no stem):
                             the edge and its 12 ms fade lie inside a measured pause. A voice file that cannot be
                             measured (no ffmpeg on the path): the word ends are estimated from the word marks and the
                             row says so with a `warn:`.
                    seams    no segment starts or ends on a frame inside a declared seam window: the rows of
                             out/timeline.json "seams" and "glSeams", and qa.json shot_edges.dissolves.
                    length   the cut is not longer than its "target_s" (0.05 s of tolerance, as for the film's own cap).
                    list     the list can be read: a JSON object, phases and sentence numbers that exist, no sentence
                             twice, a quoted "text" that is still the script's sentence; and its file is named with
                             letters, digits and hyphens, the names the commands of tools/cutdown.py accept.
                    source   the film the list is cut from is one film: the clean picture is as long as the narration
                             clock, and no voiced phase is missing from vo_script.py.
                  A cut that was built is judged by its file too: longer than its target fails; built from an earlier
                  list or narration passes with a `warn:` while its recorded joins still sit in pauses, and fails when
                  they no longer do; built before the film's picture was rendered again passes with a `warn:` (the
                  cut's own check, tools/cutdown.py check NAME, fails it until it is built again).
                  A voice in which fewer than half of the pauses are found (a recorded voice with room tone) fails
                  the joins, and the row names the setting first: qa.json "cutdown": {"silence_db"}.
                  The recipe's expectations, the required lines and the other notes of the plan are not this row: they
                  are warnings of the plan and rows of the cut's own check (tools/cutdown.py check NAME).
                  No cuts/ folder, or no list in it: "not configured - skipped". Nothing is read and nothing is written.
                  Lists with nothing to resolve them (vo/<name>_phases.json missing, no vo_script.py) or to measure
                  them on (no voice file at all) FAIL.

qa.json (optional):  "cutdown": {"silence_db": -45, "min_silence_s": 0.05}
                     silence_db      the level under which the voice counts as silent; raise it for a recorded voice
                                     with room tone
                     min_silence_s   the shortest pause that counts
Every finding in full: out/qa/cutdown_joins.json.

    python gates/cutdown_gate.py --selftest        synthetic projects in a temporary folder. With ffmpeg the voice is
                                                   measured; without it the rows run on estimated word ends and the
                                                   built-cut case is skipped with a note
    python gates/cutdown_gate.py <project>         exit 1 when the row fails, 2 for a folder with no film.json
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['cutdown joins']


def _tool(project, dirs=None):
    """tools/cutdown.py beside this gate, or the project's copy."""
    for d in (dirs if dirs is not None else (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools'))):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'cutdown.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('cutdown')
    raise ImportError('tools/cutdown.py not found')


def _configured(project):
    """Is there a list to judge? Asked only when the tool cannot be loaded."""
    d = os.path.join(project, 'cuts')
    return os.path.isdir(d) and any(f.endswith('.json') and not f.startswith('_') for f in os.listdir(d))


def run(ctx, dirs=None):
    project = os.path.abspath(ctx.get('project') or '.')
    try:
        CD = _tool(project, dirs)
    except ImportError as e:
        if not _configured(project):
            return [(GATE_NAMES[0], True, 'not configured - skipped (no cuts/*.json)')]
        return [(GATE_NAMES[0], False, 'cuts/ holds a list and %s' % e)]
    try:
        ok, detail = CD.gate_row(project, ctx)
    except Exception as e:                                           # a broken gate is a failed gate
        ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
    return [(GATE_NAMES[0], ok, detail)]


# ------------------------------------------------------------------------------------------------ selftest
def selftest():
    import shutil
    import tempfile
    import time
    started, ok = time.time(), True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', label)); ok = ok and bool(cond)

    def K(*ids):
        return [{'phase': x.split(':')[0], 'sentence': int(x.split(':')[1])} for x in ids]
    t(all(len(n) <= 18 for n in GATE_NAMES) and GATE_NAMES == ['cutdown joins'], 'one row, "cutdown joins", 13 characters')
    root = tempfile.mkdtemp(prefix='cutdown gate [selftest] ')        # a project folder may carry a space and brackets: it is a folder, not a pattern
    try:
        CD = _tool(root)
        measured = bool(shutil.which('ffmpeg'))
        fx = CD._fixture(root, audio=True)
        ctx = {'project': root}

        def put(name, data):
            os.makedirs(os.path.join(root, 'cuts'), exist_ok=True)
            with open(os.path.join(root, 'cuts', name), 'w', encoding='utf-8') as fh:
                fh.write(data if isinstance(data, str) else json.dumps(data))
        before = sorted(os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs)
        row = run(ctx)
        t(row == [('cutdown joins', True, 'not configured - skipped (no cuts/*.json)')] and sorted(os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs) == before,
          'a project with no cuts/ folder: the row passes as not configured and nothing is written')
        t(run(ctx, dirs=[os.path.join(root, 'nowhere')]) == row, 'no list and no tools/cutdown.py: still not configured')
        # name:2 is kept with the sentence after it, so no join sits in the pause between them. That pause lies against the
        # fixture's seam into "nb": with word ends that are estimated (no ffmpeg) what is left of it is inside the seam
        # window, and a join there fails. This list holds on a machine with ffmpeg and on one without
        good = {'target_s': 45, 'recipe': 'executive', 'keep': K('hook:1', 'name:2', 'nb:1', 'nb:3', 'ask:1', 'answer:1', 'close:1', 'close:2')}
        put('exec.json', good)
        row = run(ctx)[0]
        t(row[1] and '1 list: exec ' in row[2] and '3 joins in pauses' in row[2] and ('warn:' not in row[2]) == measured,
          'a list whose joins sit in pauses and whose length is within its target passes%s (%s)' % ('' if measured else ', with a warn: that the pauses are estimated', row[2][:70]))
        est = CD.joins_row(CD.load_film(root, measure=False), CD.read_spec(os.path.join(root, 'cuts', 'exec.json')), 'exec')
        t(est[0] and '3 joins in pauses' in est[1] and est[1].endswith('warn: pauses estimated, not measured'),
          'the same list read as a machine with no ffmpeg reads it (word ends estimated from the word marks) passes too, and says so (%s)' % est[1][:60])
        t(os.path.exists(os.path.join(root, 'out', 'qa', 'cutdown_joins.json')), 'every finding in full is written to out/qa/cutdown_joins.json')
        missing = run(ctx, dirs=[os.path.join(root, 'nowhere')])[0]
        t(not missing[1] and 'tools/cutdown.py not found' in missing[2], 'a list with no tools/cutdown.py to resolve it fails')
        put('_parked.json', dict(good, target_s=5))
        t(run(ctx)[0] == row, 'a list parked as _name.json is not read')
        put('long.json', dict(good, target_s=20))
        long_ = run(ctx)[0]
        t(not long_[1] and 'long: the cut runs' in long_[2] and 'over its target of 20 s' in long_[2] and 'exec' not in long_[2],
          'a cut longer than its target fails the row, and the row names that list only')
        os.remove(os.path.join(root, 'cuts', 'long.json'))
        tl_path = os.path.join(root, 'out', 'timeline.json')
        tl = json.load(open(tl_path, encoding='utf-8'))
        a2 = fx['spans'][('answer', 2)]
        with open(tl_path, 'w', encoding='utf-8') as fh:               # a seam across the whole pause after answer:2
            json.dump(dict(tl, seams=tl['seams'] + [{'id': 'answer→proof', 'cut': a2[1] + 0.2, 't0': a2[1] - 0.3, 't1': a2[1] + 0.9}]), fh)
        put('proof.json', {'target_s': 30, 'keep': K('answer:2')})
        seam = run(ctx)[0]
        put('proof.json', {'target_s': 30, 'keep': K('answer:2', 'answer:3')})
        both = run(ctx)[0]
        with open(tl_path, 'w', encoding='utf-8') as fh:
            json.dump(tl, fh)
        put('proof.json', {'target_s': 30, 'keep': K('answer:2')})
        clear = run(ctx)[0]
        t(not seam[1] and 'inside the seam answer→proof' in seam[2] and both[1] and clear[1],
          'a join inside a declared seam window fails; the same list with the sentence after it kept, or without the seam, passes')
        os.remove(os.path.join(root, 'cuts', 'proof.json'))
        put('typo.json', dict(good, keep=K('hook:1', 'intro:1')))
        typo = run(ctx)[0]
        os.remove(os.path.join(root, 'cuts', 'typo.json'))
        put('broken.json', '{"keep": [')
        broken = run(ctx)[0]
        os.remove(os.path.join(root, 'cuts', 'broken.json'))
        t(not typo[1] and 'names the phase "intro"' in typo[2] and not broken[1] and 'not valid JSON' in broken[2],
          'a list that names a phase the film does not have, and a list that is not JSON, fail')
        if measured:
            w0 = fx['spans'][('nb', 2)][0]
            stale = {'cut': 'exec', 'output': 'out/Acme_Monday_exec.mp4', 'segments': [{'k0': int(round((w0 + 1.5) * 30)), 'k1': int(round((w0 + 2.5) * 30))}]}
            os.makedirs(os.path.join(root, 'out', 'cuts', 'exec'))
            with open(os.path.join(root, 'out', 'cuts', 'exec', 'cut.json'), 'w', encoding='utf-8') as fh:
                json.dump(stale, fh)
            with open(os.path.join(root, 'out', 'Acme_Monday_exec.mp4'), 'w') as fh:
                fh.write('a stand-in for a cut built from an earlier narration\n')
            old = run(ctx)[0]
            shutil.rmtree(os.path.join(root, 'out', 'cuts'))
            os.remove(os.path.join(root, 'out', 'Acme_Monday_exec.mp4'))
            t(not old[1] and 'was cut from an earlier narration or list' in old[2] and run(ctx)[0][1],
              'a built cut whose recorded joins now land in speech fails until it is built again')
        else:
            print('  note  ffmpeg is not on the path: the voice was not measured and the built-cut case was skipped')
        phases = [{'name': n, 'voice': v, 'text': x} for n, v, x in CD._FIX]
        os.rename(os.path.join(root, 'vo_script.py'), os.path.join(root, 'vo_script.keep'))
        no_script = run(ctx)[0]
        with_ctx = run(dict(ctx, phases=phases))[0]
        os.rename(os.path.join(root, 'vo_script.keep'), os.path.join(root, 'vo_script.py'))
        t(not no_script[1] and 'no vo_script.py' in no_script[2] and with_ctx == row,
          'lists in a project with no vo_script.py fail; the script handed over in ctx["phases"] is used when it is there')
        os.rename(os.path.join(root, 'out', 'stem_vo_film.wav'), os.path.join(root, 'out', 'stem.keep'))
        silent = run(ctx)[0]
        os.rename(os.path.join(root, 'out', 'stem.keep'), os.path.join(root, 'out', 'stem_vo_film.wav'))
        t(not silent[1] and 'the narration sound is missing' in silent[2] and run(ctx)[0] == row,
          'lists in a project with no voice file fail: whether a join sits in a pause cannot be judged without it')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('cutdown_gate selftest %s  (%.0f s)' % ('PASS' if ok else 'FAIL', time.time() - started))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--selftest' in sys.argv or not args:
        sys.exit(selftest())
    proj = os.path.abspath(args[0])
    if not os.path.exists(os.path.join(proj, 'film.json')):
        print('cutdown_gate.py: no film.json in %s' % proj, file=sys.stderr)
        sys.exit(2)
    failed = 0
    for name, ok_, detail in run({'project': proj}):
        print('  %-18s %s  %s' % (name, 'PASS' if ok_ else 'FAIL', detail))
        failed += 0 if ok_ else 1
    sys.exit(1 if failed else 0)
