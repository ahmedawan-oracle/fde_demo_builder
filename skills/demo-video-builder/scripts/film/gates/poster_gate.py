# -*- coding: utf-8 -*-
"""poster_gate.py - a film made for a feed opens on a picture that carries its point.  (qa_film.py plug-in, v5.3)

  open frame   for a film that opens on a poster: film.json "open": "poster". Only that key switches the row on; the
               social genre alone does not.
                 frame 0 is a picture   not a flat plate: a luma deviation of 5 levels or more, or 40 levels or more
                                        between its brightest and its darkest spot (the definition the shot edges row
                                        uses for a blank frame). A head fade leaves frame 0 on the plate and FAILS.
                 a reading line         a line of text whose height is 5 percent of the frame height or more is on
                                        screen at 0.0, 0.25 or 0.5 s, read with the leak gate's text engine (the fast
                                        engine first). The detail names the line and its height.
               Without a text engine the line is estimated from the pixels (tools/poster.py measure). The estimate
               can pass the row, with a `warn:`; it never fails it, because it takes a short bar chart for a line
               and misses thin type. The frame-0 test needs no engine and fails as usual.
               A film with no "open", whatever its genre, or with "open": "fade": "not configured - skipped".
               A booth loop keeps "fade": it restarts on its head fade. An "open" that is neither "poster" nor "fade"
               (a typing mistake) FAILS: the key is set and cannot be read.

The measuring lives in tools/poster.py, which also picks and writes the poster frame (python tools/poster.py --at auto).
`python tools/poster.py --open` prints this row for any film or cut-down.

qa.json (optional):  "open_frame": {"line_min": 5.0, "within_s": 0.5, "backend": "auto"}
                     line_min   the height a reading line needs, in percent of the frame height
                     within_s   the time by which it has to be on screen
                     backend    auto | winocr | rapidocr | none (none: estimate from the pixels)

Name: qa_film.py has a built-in row of the same name (the frame at 0.45 s is not black). It runs the built-in row
for a film that does not open on a poster and leaves this row out when its detail starts with "not configured", so
every film prints one `open frame` row and a film without "open" prints the one it printed on 5.2.6. Run from the
command line, this module prints its row either way.

    python gates/poster_gate.py --selftest        synthetic films in a temporary folder (ffmpeg)
    python gates/poster_gate.py <project> [film]  exit 1 when the row fails, 2 for a folder with no film.json
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['open frame']


def _tool(project, dirs=None):
    """tools/poster.py beside this gate, or the project's copy."""
    for d in (dirs if dirs is not None else (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools'))):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'poster.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('poster')
    raise ImportError('tools/poster.py not found')


SKIP = 'not configured - skipped (film.json "open": "poster" switches it on%s)'       # qa_film.py leaves out a row that starts this way


def _film_cfg(ctx):
    """film.json of this run: the gate context's own, else the file in the project; {} when there is none."""
    cfg = ctx.get('cfg')
    if not isinstance(cfg, dict):
        try:
            with open(os.path.join(ctx.get('project') or '.', 'film.json'), encoding='utf-8') as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            cfg = {}
    return cfg if isinstance(cfg, dict) else {}


def _configured(cfg):
    """Does the film ask for this row? Only an explicit film.json "open" does: "poster", or a value the row will refuse
    (a typing mistake is not a reason to skip). The social genre alone does not, and neither does any other key."""
    return cfg.get('open') not in (None, 'fade')


def run(ctx, dirs=None):
    project = os.path.abspath(ctx.get('project') or '.')
    cfg = _film_cfg(ctx)
    if not _configured(cfg):                                         # decided here, so the film is not opened and no tool is loaded
        return [(GATE_NAMES[0], True, SKIP % ('; this film says "fade"' if cfg.get('open') == 'fade' else ''))]
    try:
        PO = _tool(project, dirs)
    except ImportError as e:
        return [(GATE_NAMES[0], False, 'film.json asks for this row and %s: the opening was not judged' % e)]
    try:
        ok, detail = PO.gate_row(ctx)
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
    t(all(len(n) <= 18 for n in GATE_NAMES) and GATE_NAMES == ['open frame'], 'one row, "open frame", 10 characters')
    root = tempfile.mkdtemp(prefix='poster_gate_')
    try:
        PO = _tool(root)
        skip = [('open frame', True, 'not configured - skipped (film.json "open": "poster" switches it on)')]
        t(run({'project': root, 'cfg': {'name': 'film'}, 'film': os.path.join(root, 'none.mp4')}) == skip
          and run({'project': root, 'cfg': {'name': 'film', 'genre': 'proof'}}) == skip and run({'project': root, 'cfg': {'name': 'film', 'genre': 'social'}}) == skip
          and run({'project': root}) == skip and not os.listdir(root),
          'a film with no "open" key: not configured, whatever its genre, the social one included; the film is not opened and nothing is written')
        t(all(run({'project': root, 'cfg': c})[0][2].startswith('not configured') for c in ({}, {'genre': 'social'}, {'open': 'fade'}, {'genre': 'social', 'open': 'fade'})),
          'every row of a film that does not ask for it starts with "not configured": that is what qa_film.py reads to leave the row out')
        t(run({'project': root, 'cfg': {}}, dirs=[os.path.join(root, 'nowhere')]) == skip
          and not run({'project': root, 'cfg': {'open': 'poster'}}, dirs=[os.path.join(root, 'nowhere')])[0][1],
          'without tools/poster.py: still not configured for a film with no "open"; a poster film fails, because nothing judged it')
        typo = run({'project': root, 'cfg': {'name': 'film', 'open': 'Poster'}})[0]
        t(not typo[1] and typo[2] == 'film.json "open" is "Poster"; it is "poster" or "fade"'
          and not run({'project': root, 'cfg': {'open': 'Poster'}}, dirs=[os.path.join(root, 'nowhere')])[0][1] and not os.listdir(root),
          'an "open" that is neither "poster" nor "fade" fails the row, with the tool or without it: a typing mistake is not "not configured"')
        if not shutil.which('ffmpeg'):
            print('  note  ffmpeg is not on the path: the film cases were skipped')
        else:
            w, h = 480, 270
            plate = bytes([18]) * (w * h)
            head = PO._card(w, h, 18, 230, [(100, 20, 60, 24)])
            fade = PO._film(os.path.join(root, 'fade.mp4'), [plate] * 15 + [head] * 30)
            opens = PO._film(os.path.join(root, 'opens.mp4'), [head] * 45)
            qa = {'open_frame': {'backend': 'none'}}                 # the pixel estimate: the same verdict on every machine
            r_fade = run({'project': root, 'cfg': {'open': 'poster'}, 'qa': qa, 'film': fade})[0]
            r_open = run({'project': root, 'cfg': {'open': 'poster'}, 'qa': qa, 'film': opens})[0]
            r_social = run({'project': root, 'cfg': {'genre': 'social'}, 'qa': qa, 'film': fade})
            r_both = run({'project': root, 'cfg': {'genre': 'social', 'open': 'poster'}, 'qa': qa, 'film': fade})[0]
            r_loop = run({'project': root, 'cfg': {'genre': 'social', 'open': 'fade'}, 'qa': qa, 'film': fade})[0]
            t(not r_fade[1] and 'frame 0 is a flat plate' in r_fade[2] and not r_both[1] and 'frame 0 is a flat plate' in r_both[2],
              'a film that opens on a poster and starts on its head-fade plate fails, whatever its genre')
            t(r_social == skip, 'the social genre with no "open" key is not judged, even on a film that starts on its head-fade plate: only "open": "poster" switches the row on')
            t(r_open[1] and 'frame 0 is a picture' in r_open[2] and 'a reading line of' in r_open[2] and 'warn: estimated from the pixels' in r_open[2],
              'a film that opens on its headline passes; with the text engine off the line is an estimate and the row says so')
            t(r_loop[1] and 'this film says "fade"' in r_loop[2], '"open": "fade" keeps the head fade: the row is not configured')
            gone = run({'project': root, 'cfg': {'open': 'poster'}, 'qa': qa, 'film': os.path.join(root, 'none.mp4')})[0]
            t(not gone[1] and 'not there' in gone[2], 'a poster film whose file is missing fails')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('poster_gate selftest %s  (%.0f s)' % ('PASS' if ok else 'FAIL', time.time() - started))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--selftest' in sys.argv or not args:
        sys.exit(selftest())
    proj = os.path.abspath(args[0])
    if not os.path.exists(os.path.join(proj, 'film.json')):
        print('poster_gate.py: no film.json in %s' % proj, file=sys.stderr)
        sys.exit(2)
    cfg = json.load(open(os.path.join(proj, 'film.json'), encoding='utf-8'))
    qa = json.load(open(os.path.join(proj, 'qa.json'), encoding='utf-8')) if os.path.exists(os.path.join(proj, 'qa.json')) else {}
    film = args[1] if len(args) > 1 else os.path.join(proj, cfg.get('output', 'out/%s.mp4' % cfg.get('name', 'film')))
    failed = 0
    for name, ok_, detail in run({'project': proj, 'cfg': cfg, 'qa': qa, 'film': film}):
        print('  %-18s %s  %s' % (name, 'PASS' if ok_ else 'FAIL', detail))
        failed += 0 if ok_ else 1
    sys.exit(1 if failed else 0)
