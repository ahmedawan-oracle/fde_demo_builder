# -*- coding: utf-8 -*-
"""colour_gate.py - the delivered picture keeps the colour policy of tools/colour.py.  (qa_film.py plug-in)

  colour tags        ffprobe of the film and of every export beside it: matrix, primaries, transfer and range must read
                     bt709 / bt709 / bt709 / tv. FAIL names each file and each field. A picture of 720 lines or more that
                     carries the SD matrix is named as such whatever its other tags say: a player that assumes the HD
                     matrix shows its saturated colours wrong (a full green reads 216). The cure is a rebuild from
                     frames; writing new tags onto the old picture does not change it. A GIF has no such tags and is
                     not probed.
                     A film rendered before the policy existed keeps its verdict: when the film is off the policy and
                     no take of out/takes.jsonl carries colour.policy (the build records it with every render), the
                     row passes with `warn: rendered before the v5.3 colour policy - rebuild once to correct the tags`
                     and names what it read; the exports made from that film are covered by the same warning. A
                     film whose take records a policy and whose tags are wrong FAILS, and so does a film rendered
                     with RENDER_COLOUR=5.2.6 and an export that is off the policy beside a film that is on it.
  colour round trip  the synthetic chart of tools/colour.py (12 saturated patches, 4 neutrals) goes through each encoder
                     setting the helper hands out (JPEG frames, RGB frames, a coded film again, a resize, a film that still
                     carries the SD matrix), and every result is decoded twice: by its tags, and with the HD matrix forced
                     as a player that ignores tags does. FAIL above delta-E76 2 against the source in either reading, or
                     above 1 between the two readings. This row tests the ffmpeg on this machine with the helper's
                     arguments (3 to 5 s); it does not read the film. With qa.json "colour": {"renderer": true}, or
                     --with-renderer, the chart also goes through render_frames.js (needs Chrome, about a minute).
  edge columns       the last 8 columns and the last 8 rows of the film and of each export, on five frames (5, 25, 50, 75
                     and 95 percent of the length). FAIL when a strip is uniformly black on every frame whose neighbouring
                     8 columns or rows carry picture: the mark of a scaler defect on widths such as 1080. A dark film, a
                     pillar bar wider than the strip, and a strip that carries picture on any sampled frame all pass.
A film rendered before the policy existed keeps its verdict in the other two rows as well. When no take of
out/takes.jsonl carries colour.policy, what `colour round trip` finds (a chart that shifts, a chart that could not be
encoded) and what `edge columns` finds (a dead strip) is listed and the row passes with `warn: rendered before the v5.3
colour policy - rebuild once; what is still found then fails`. A file that cannot be read, and a renderer part that
qa.json asks for and that cannot be run, fail on any film. Once a take records the policy the rows fail as described.
When tools/colour.py is not beside gates/ (a project that took the new gates/ and not the new tools/) nothing can be
read. Beside a film rendered before the policy each row then passes with `warn: not judged - tools/colour.py is not
beside gates/ (copy the tools folder of the plugin into the project)`; with no film, or once a take records the policy,
each row fails with that reason.

What counts as an export, and is judged: the files export.py lists in <film>_exports.json; the stable preset copies beside
the film (<film>_linkedin.mp4, <film>_booth_loop_silent.mp4, <film>_gif_teaser.gif and the other presets of export.py,
the copies a share pack takes; a dated copy is left alone); the cut-downs of this film that tools/cutdown.py has on
record in out/cuts/<name>/cut.json; each film.json "variants" output that exists (the entry's "output", or
out/<name>_<lang>.mp4, where build_film.py --variant writes a cut that names none; that default is taken on the
source film's run only: on a run of qa_film.py --variant the film under test is the cut itself); and the files
matched by qa.json "colour": {"also": [...]}.
What is looked at and never failed: any other <film>_<name> video beside the film, such as an earlier version kept to
compare with (<film>_v3.mp4). When one is off the policy, `colour tags` passes with a `warn:` that names it; name it in
"also" to have it judged.

qa.json (optional; a project without the block gets the defaults):
    "colour": {"renderer": false,              true: the chart also goes through the real renderer
               "also": ["out/social/*.mp4"]}   more delivered files, as globs from the project folder (one glob may be
                                               given as a plain string); a glob that matches nothing fails, because a
                                               configured input is missing

    python gates/colour_gate.py --selftest                      synthetic films in a temporary folder, ffmpeg only
    python gates/colour_gate.py <project> [film] [--with-renderer]
"""
import glob, importlib.util, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['colour tags', 'colour round trip', 'edge columns']
VIDEO_EXT = ('.mp4', '.mov', '.m4v')
DATED = re.compile(r'_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}')
PRESET_COPY = re.compile(r'^_(booth_loop|linkedin|youtube|vertical_9x16|square_1x1|gif_teaser|burn_ass)(_silent)?$')   # the presets of tools/export.py
_HELPER, _RT, _PROBED = {}, {}, {}


def colour_tool(path=None):
    """(module, note): tools/colour.py beside gates/, loaded by its path so that no other module named colour is taken."""
    path = path or os.path.join(os.path.dirname(HERE), 'tools', 'colour.py')
    if path not in _HELPER:
        if not os.path.exists(path):
            return None, 'tools/colour.py is not beside gates/ (copy the tools folder of the plugin into the project)'
        spec = importlib.util.spec_from_file_location('film_colour_policy', path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _HELPER[path] = mod
    return _HELPER[path], ''


def _block(ctx):
    """qa.json "colour" as a dict; {} when the block is absent or is not an object."""
    b = (ctx.get('qa') or {}).get('colour')
    return b if isinstance(b, dict) else {}


def _read_json(path):
    """A JSON file, or None when it is not there or does not parse."""
    try:
        with open(path, encoding='utf-8-sig') as fh:
            return json.load(fh)
    except (ValueError, OSError):
        return None


def deliverables(ctx):
    """([(label, path)], [notes], [(label, path)]): the film first, then every export of it that exists (module
    docstring: what counts as one); a note that starts with MISSING is a configured input that is not there; last, the
    other <film>_<name> videos beside the film, which are looked at and never failed."""
    film = ctx.get('film')
    project = ctx.get('project') or (os.path.dirname(os.path.dirname(os.path.abspath(film))) if film else '.')
    out, notes, others, seen = [], [], [], set()

    def add(label, path, into=None):
        key = os.path.normcase(os.path.abspath(path))
        if key not in seen and os.path.isfile(path):
            seen.add(key); (out if into is None else into).append((label, path))
    if not film or not os.path.isfile(film):
        return out, ['film not found'], others
    add('film', film)
    d, stem = os.path.dirname(os.path.abspath(film)), os.path.splitext(os.path.basename(film))[0]
    man = os.path.join(d, stem + '_exports.json')
    if os.path.exists(man):
        doc = _read_json(man)
        listed = doc.get('outputs') if isinstance(doc, dict) else None
        if not isinstance(listed, list):
            notes.append('%s could not be read' % os.path.basename(man))
        for o in listed if isinstance(listed, list) else []:
            for rel in ((o.get('latest'), o.get('file')) if isinstance(o, dict) else ()):
                p = os.path.join(project, rel) if isinstance(rel, str) and rel else None
                if p and os.path.isfile(p) and p.lower().endswith(VIDEO_EXT + ('.gif',)):
                    add(os.path.basename(p), p); break
    beside = [f for f in sorted(os.listdir(d)) if f.startswith(stem + '_') and f.lower().endswith(VIDEO_EXT + ('.gif',)) and not DATED.search(f)]
    for f in beside:                                 # the stable preset copies of tools/export.py
        if PRESET_COPY.match(os.path.splitext(f)[0][len(stem):]):
            add(f, os.path.join(d, f))
    for rec_path in sorted(glob.glob(os.path.join(glob.escape(project), 'out', 'cuts', '*', 'cut.json'))):      # the cut-downs tools/cutdown.py has on record
        rec = _read_json(rec_path)
        if not isinstance(rec, dict) or not isinstance(rec.get('output'), str):
            continue
        of = rec.get('film')
        if isinstance(of, str) and os.path.normcase(os.path.abspath(os.path.join(project, of))) != os.path.normcase(os.path.abspath(film)):
            continue                                 # a cut of another film in this project
        add('cut-down %s' % os.path.basename(os.path.dirname(rec_path)), os.path.join(project, rec['output']))
    missing = 0
    variants = (ctx.get('cfg') or {}).get('variants')
    src = (ctx.get('cfg') or {}).get('name') or 'film'
    for v in variants if isinstance(variants, list) else []:
        rel = v.get('output') if isinstance(v, dict) else None
        if not (isinstance(rel, str) and rel) and isinstance(v, dict) and isinstance(v.get('lang'), str) and v['lang'].strip() and not ctx.get('variant'):
            rel = 'out/%s.mp4' % (v.get('name') or '%s_%s' % (src, v['lang']))       # where build_film.py --variant writes a cut that names no output
        if isinstance(rel, str) and rel and os.path.isfile(os.path.join(project, rel)):
            add('variant %s' % (v.get('lang') or os.path.basename(rel)), os.path.join(project, rel))
        elif isinstance(rel, str) and rel:
            missing += 1
    if missing:
        notes.append('%d variant%s not built yet' % (missing, '' if missing == 1 else 's'))
    also = _block(ctx).get('also') or []
    if isinstance(also, str):
        also = [also]
    if not isinstance(also, (list, tuple)):
        notes.append('MISSING qa.json colour.also must be a list of globs'); also = []
    for pat in also:
        if not isinstance(pat, str) or not pat.strip():
            notes.append('MISSING qa.json colour.also holds %r, which is not a glob' % (pat,)); continue
        hits = sorted(h for h in glob.glob(os.path.join(glob.escape(project), pat)) if os.path.isfile(h))      # a [ in the project path is not a pattern
        if not hits:
            notes.append('MISSING qa.json colour.also "%s" matches no file' % pat)
        for p in hits:
            try:
                label = os.path.relpath(p, project).replace('\\', '/')
            except ValueError:                       # another drive
                label = p.replace('\\', '/')
            add(label, p)
    for f in beside:                                 # what is left: not on record as an export, a cut-down or a variant
        add(f, os.path.join(d, f), others)
    return out, notes, others


PRE_POLICY = 'warn: rendered before the v5.3 colour policy - rebuild once to correct the tags'


def render_policy(project, film):
    """The colour policy the build recorded for the render this film comes from, or None. The record is the take ledger
    (out/takes.jsonl, one line a build; build_film.py writes colour.policy from the renderer's receipt): the newest take
    of this film that carries one, or of any film of the project when no take names this one. None means no build under
    a colour policy is on record: a film rendered before v5.3, or one that never went through the take ledger."""
    takes = []
    try:
        # a byte order mark must not hide the first take, and a line that is not text is skipped like one that is not JSON
        with open(os.path.join(project or '.', 'out', 'takes.jsonl'), encoding='utf-8-sig', errors='replace') as fh:
            for ln in fh:
                try:
                    rec = json.loads(ln) if ln.strip() else None
                except ValueError:
                    rec = None
                if isinstance(rec, dict):
                    takes.append(rec)
    except OSError:
        return None
    want = os.path.normcase(os.path.abspath(film)) if film else None
    same = lambda rel: isinstance(rel, str) and rel and os.path.normcase(os.path.abspath(os.path.join(project or '.', rel))) == want
    mine = [r for r in takes if same(r.get('film'))]
    for rec in reversed(mine or takes):
        col = rec.get('colour')
        if isinstance(col, dict) and isinstance(col.get('policy'), str) and col['policy'].strip():
            return col['policy'].strip()
    return None


PRE_POLICY_FOUND = 'warn: rendered before the v5.3 colour policy - rebuild once; what is still found then fails'


def before_policy(ctx):
    """True when no take on record says this film was rendered under a colour policy (render_policy): a film from
    before v5.3, or one that never went through the take ledger. It is the test `colour tags` uses."""
    film = ctx.get('film')
    project = ctx.get('project') or (os.path.dirname(os.path.dirname(os.path.abspath(film))) if film else '.')
    return render_policy(project, film) is None


def _found(ctx, finding):
    """(ok, detail) for what `colour round trip` or `edge columns` found: a failure on a film rendered under the
    policy; on a film rendered before it existed a `warn:`, so that the film keeps the verdict it had."""
    if before_policy(ctx):
        return True, finding[:230] + '; ' + PRE_POLICY_FOUND
    return False, finding


def _plural(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def _unread(label, err):
    """One finding for a file that gave no picture: the tool that would not start, or the file that is not a video."""
    return str(err)[:120] if 'could not be started' in str(err) else '%s could not be read by ffprobe' % label


def probed(COL, path):
    """COL.probe(path), once per state of the file: the tags row and the edges row both need it."""
    st = os.stat(path)
    key = (os.path.normcase(os.path.abspath(path)), st.st_mtime_ns, st.st_size)
    if key not in _PROBED:
        _PROBED[key] = COL.probe(path)
    return _PROBED[key]


def tags_row(ctx, COL):
    files, notes, others = deliverables(ctx)
    if not files:
        return False, 'film not found'
    bad, n, gifs, off, unread, film_off = [], 0, 0, 0, 0, False
    for label, path in files:
        if path.lower().endswith('.gif'):
            gifs += 1; continue
        n += 1
        try:
            t = probed(COL, path)
        except RuntimeError as e:
            bad.append(_unread(label, e)); unread += 1; continue
        why = COL.check(t)
        if why:
            bad.append('%s reads %s: %s' % (label, COL.describe(t), ', '.join(why))); off += 1
            film_off = film_off or path == files[0][1]         # deliverables() lists the film first
    lost = [x for x in notes if x.startswith('MISSING')]
    project = ctx.get('project') or os.path.dirname(os.path.dirname(os.path.abspath(ctx['film'])))
    policy = render_policy(project, ctx['film']) if film_off else None
    if film_off and policy is None and not unread and not lost:
        # the film was rendered before the policy existed (no take on record carries one): its verdict does not flip on
        # upgrade. Exports made from it then are covered too; a film whose take records a policy fails below
        return True, ('%s off the delivery colour policy: %s' % (_plural(off, 'file'), '; '.join(bad)))[:230] + '; ' + PRE_POLICY
    if bad or lost:
        said = ' (the take ledger records RENDER_COLOUR=5.2.6: that switch is for a byte comparison with an older render only)' if policy == '5.2.6' else ''
        return False, ('; '.join(bad + [x[8:] for x in lost]))[:230] + (' - rebuild from frames; new tags on the old picture do not change it' + said if off else '')
    aside = []                                       # other videos beside the film: named when off the policy, never failed
    for label, path in others:
        if path.lower().endswith('.gif'):
            continue
        try:
            t = probed(COL, path)
        except RuntimeError:
            continue
        if COL.check(t):
            aside.append('%s (%s)' % (label, COL.describe(t)))
    warn = ('warn: %s beside the film %s off the policy and not judged, being no export, cut-down or variant on record: %s%s'
            % (_plural(len(aside), 'other video'), 'is' if len(aside) == 1 else 'are', ', '.join(aside[:2]), ' and %d more' % (len(aside) - 2) if len(aside) > 2 else '')) if aside else ''
    extra = '; '.join(filter(None, [_plural(gifs, 'gif') + ' not probed' if gifs else '', '; '.join(x for x in notes if not x.startswith('MISSING')), warn]))
    return True, '%s read %s (the film%s)%s' % (_plural(n, 'file'), '/'.join(COL.POLICY[f] for f in COL.FIELDS), ' and %s' % _plural(n - 1, 'export') if n > 1 else '',
                                              ('; ' + extra) if extra else '')


def chart_html():
    """The chart as a scene render_frames.js can drive: sixteen flat patches on the 1280x720 stage, the same at every time."""
    COL = colour_tool()[0]
    cells = ''.join('<div style="background:rgb(%d,%d,%d)"></div>' % rgb for _, rgb in COL.CHART)
    return ('<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#000}'
            '#stage{position:absolute;left:0;top:0;width:1280px;height:720px;display:grid;grid-template-columns:repeat(%d,1fr);grid-auto-rows:1fr}'
            '</style></head><body><div id="stage">%s</div><script>window.__total=2;window.__seek=function(t){return null};window.__step=window.__seek;</script></body></html>'
            % (COL.CHART_COLS, cells))


def renderer_chart(project, COL, seconds=2.0, fps=30):
    """The chart through the project's own render_frames.js, then measured like any other chart film. Needs node, puppeteer
    and Chrome in the project. Returns a COL.measure_chart() result with 'ok' and 'detail'."""
    rf = os.path.join(project, 'render_frames.js')
    if not os.path.exists(rf):
        raise RuntimeError('qa.json colour.renderer is set but render_frames.js is not in the project')
    work = os.path.join(project, 'out', 'qa', 'colour')
    os.makedirs(work, exist_ok=True)
    scene, out = os.path.join(work, 'chart.html'), os.path.join(work, 'chart_renderer.mp4')
    with open(scene, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(chart_html())
    if os.path.exists(out):
        os.remove(out)                               # never measure the film an earlier run left
    r = subprocess.run(['node', rf, scene, out, '%.3f' % seconds, str(fps), '96', '1'], cwd=project, capture_output=True, timeout=900)
    if r.returncode != 0 or not os.path.exists(out):
        said = (r.stderr or r.stdout or b'').decode('utf-8', 'replace').strip()
        raise RuntimeError('the renderer did not make the chart film (exit %s): %s' % (r.returncode, said[-160:]))
    m = COL.measure_chart(out, seconds / 2.0)
    ok, detail = COL.judge_chart(m)
    return dict(m, setting='the renderer', ok=ok, detail=detail, file=out)


def round_trip_row(ctx, COL):
    import shutil, tempfile
    key = (id(COL), COL.POLICY_ID, COL.ffmpeg_version())
    if key not in _RT:
        work = tempfile.mkdtemp(prefix='colour_gate_')
        try:
            rows = COL.round_trip(work)
            if not all(r['ok'] for r in rows) and ctx.get('project') and os.path.isdir(os.path.join(ctx['project'], 'out')):
                keep = os.path.join(ctx['project'], 'out', 'qa', 'colour')              # a failure leaves its films to look at
                os.makedirs(keep, exist_ok=True)
                for r in rows:
                    shutil.copyfile(r['file'], os.path.join(keep, os.path.basename(r['file'])))
            _RT[key] = [{k: v for k, v in r.items() if k != 'file'} for r in rows]
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            return _found(ctx, 'the chart could not be encoded and read back: %s' % str(e)[:200])
        finally:
            shutil.rmtree(work, ignore_errors=True)
    rows = list(_RT[key])
    wanted = bool(_block(ctx).get('renderer')) or bool(ctx.get('with_renderer'))
    if wanted:
        try:
            rows.append(renderer_chart(ctx.get('project') or '.', COL))
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
            return False, 'the renderer part: %s' % str(e)[:220]
    bad = [r for r in rows if not r['ok']]
    if bad:                                          # a failure, or a warning on a film from before the policy
        return _found(ctx, '; '.join('%s: %s' % (r['setting'], r['detail']) for r in bad)[:280])
    worst = max(max(r['de_tags'], r['de_hd']) for r in rows)
    return True, '%s within %.0f of the source in both readings and %.0f of each other (worst %.2f)%s' % (
        _plural(len(rows), 'encoder setting'), COL.DE_SOURCE, COL.DE_BETWEEN, worst,
        '; the renderer included' if wanted else '; the renderer part was not run (qa.json colour.renderer)')


def edges_row(ctx, COL):
    files = deliverables(ctx)[0]
    if not files:
        return False, 'film not found'
    bad, dark, read, unread = [], 0, 0, 0
    for label, path in files:
        try:
            es = COL.edge_strips(path, dur=ctx.get('dur') if label == 'film' else None, tags=probed(COL, path))
        except RuntimeError as e:
            bad.append(_unread(label, e)); unread += 1; continue
        if es.get('small'):
            continue
        read = max(read, len(es['frames']))
        if not es['frames']:
            bad.append('%s: no frame could be read' % label); unread += 1; continue
        for edge, what in (('right', 'columns'), ('bottom', 'rows')):
            if es[edge] == 'strip':
                fr = next(f for f in es['frames'] if f[edge] == 'strip')
                bad.append('%s (%dx%d): the last %d %s are black (luma %s) beside picture (luma %s) on every sampled frame'
                           % (label, es['size'][0], es['size'][1], COL.EDGE_N, what, fr[edge + '_luma'][0], fr[edge + '_luma'][1]))
            elif es[edge] == 'dark':
                dark += 1
    if bad and unread:                               # a file that gave no picture fails on any film
        return False, '; '.join(bad)[:280]
    if bad:                                          # dead strips: a failure, or a warning on a film from before the policy
        return _found(ctx, '; '.join(bad)[:280])
    return True, '%s: no dead strip in the last %d columns and rows on %s%s' % (_plural(len(files), 'file'), COL.EDGE_N, _plural(read, 'frame'),
                                                                               (' (%s dark with a dark neighbour: nothing to compare)' % _plural(dark, 'edge')) if dark else '')


def run(ctx, tool=None):
    COL, why = colour_tool(tool)
    if COL is None:
        film = ctx.get('film')
        if film and os.path.isfile(film) and before_policy(ctx):
            # the helper was not copied into a project whose film was rendered before the policy: nothing can be read,
            # the film keeps the verdict it had, and each row says what to copy
            return [(n, True, 'warn: not judged - ' + why) for n in GATE_NAMES]
        return [(n, False, why) for n in GATE_NAMES]
    out = []
    for name, fn in zip(GATE_NAMES, (tags_row, round_trip_row, edges_row)):
        try:
            ok, detail = fn(ctx, COL)
        except Exception as e:
            ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160])
        out.append((name, ok, detail))
    return out


# ---------------------------------------------------------------------------------------------------------- selftest
def selftest():
    import shutil, tempfile, time, types
    t_start = time.time()
    COL, why = colour_tool()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    t(COL is not None, 'tools/colour.py loads from beside gates/ %s' % why)
    t(all(len(n) <= 18 for n in GATE_NAMES), 'three gate names of at most 18 characters')
    absent = os.path.join(HERE, 'no_such_folder', 'colour.py')
    r0 = run({'film': None}, tool=absent)
    t([x[0] for x in r0] == GATE_NAMES and not any(x[1] for x in r0) and 'tools/colour.py' in r0[0][2], 'without the helper and without a film every row fails and says what to copy')
    # the helper was not copied (a project made on 5.2.6 that took the new gates/ and not the new tools/): beside a film
    # rendered before the policy the rows warn, in every other state they fail. Nothing is probed without the helper, so
    # a stand-in file is the film here and ffmpeg is not needed
    nd = tempfile.mkdtemp(prefix='colour_gate_selftest_')
    try:
        os.makedirs(os.path.join(nd, 'out'))
        stand, takes = os.path.join(nd, 'out', 'Acme_Older_Film.mp4'), os.path.join(nd, 'out', 'takes.jsonl')
        with open(stand, 'wb') as fh:
            fh.write(b'a stand-in for a film rendered on 5.2.6')
        nohelp, reason = {'project': nd, 'film': stand}, 'tools/colour.py is not beside gates/ (copy the tools folder of the plugin into the project)'
        r1 = run(nohelp, tool=absent)
        with open(takes, 'w', encoding='utf-8') as fh:   # the ledger as 5.2.6 wrote it: no take records a policy
            fh.write(json.dumps({'take': 1, 'film': 'out/Acme_Older_Film.mp4', 'gates': None}) + '\n')
        r2 = run(nohelp, tool=absent)
        t(r1 == r2 == [(n, True, 'warn: not judged - ' + reason) for n in GATE_NAMES] and before_policy(nohelp),
          'without the helper, beside a film rendered before the policy (no take ledger, or takes that record no policy), every row passes with a warning that says what to copy: %s' % r1[0][2])
        with open(takes, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps({'take': 2, 'film': 'out/Acme_Older_Film.mp4', 'colour': {'policy': 'bt709-tv/1', 'threads': 4}}) + '\n')
        r3 = run(nohelp, tool=absent)
        r4 = run({'project': os.path.join(nd, 'elsewhere'), 'film': os.path.join(nd, 'elsewhere', 'out', 'absent.mp4')}, tool=absent)
        t(r3 == r4 == [(n, False, reason) for n in GATE_NAMES] and not before_policy(nohelp), 'must fail: without the helper, beside a film whose take records the policy, and beside a film that is not there')
    finally:
        shutil.rmtree(nd, ignore_errors=True)
    if COL is None or not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('  note  ffmpeg / ffprobe not on PATH: the film checks were not run (skipped)')
        print('colour_gate selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
        return 0 if ok else 1
    d = tempfile.mkdtemp(prefix='colour_gate_selftest_')
    try:
        out = os.path.join(d, 'out'); os.makedirs(out)
        p = lambda n: os.path.join(out, n)
        W, H = 1280, 720
        jpg, png = COL.chart_frames(os.path.join(d, 'work'), W, H, 12)
        film = COL.encode_frames(jpg, 'mjpeg', COL.vf('jpeg', W, H), p('Acme_Colour_Film.mp4'), preset='veryfast')
        lvf, largs = COL.legacy_526(W, H)
        old = COL.encode_frames(jpg, 'mjpeg', lvf, p('old_take.mp4'), extra=largs, preset='veryfast')
        R = lambda ctx, **kw: {n: (o, dd) for n, o, dd in run(ctx, **kw)}
        base = {'project': d, 'film': film, 'dur': 0.4, 'cfg': {}, 'qa': {}}

        # a film on the policy, alone, in a project that has none of the v5.3 keys
        r = R(base)
        t(all(v[0] for v in r.values()) and '1 file read bt709/bt709/bt709/tv (the film)' in r['colour tags'][1], 'a film made with the helper passes all three rows: %s' % r['colour tags'][1])
        t('5 encoder settings' in r['colour round trip'][1] and 'renderer part was not run' in r['colour round trip'][1], 'round trip: %s' % r['colour round trip'][1])
        bare = R({'project': d, 'film': film})
        t(bare == r, 'the same verdicts with no film.json and no qa.json content at all (nothing new is required of a project)')

        # exports: the manifest, the stable copies, a gif, a dated copy that is left alone, a variant, an extra glob
        COL.encode_video(film, COL.vf('video', 960, 540, src=film), p('Acme_Colour_Film_linkedin.mp4'), preset='veryfast')
        shutil.copyfile(film, p('Acme_Colour_Film_youtube.mp4'))
        shutil.copyfile(old, p('Acme_Colour_Film_linkedin_2026-12-01_10-00-00.mp4'))
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', film, '-vf', 'fps=10,' + COL.scale(320, -2), p('Acme_Colour_Film_gif_teaser.gif')], check=True)
        with open(p('Acme_Colour_Film_exports.json'), 'w', encoding='utf-8') as fh:
            json.dump({'film': 'out/Acme_Colour_Film.mp4', 'outputs': [{'preset': 'linkedin', 'file': 'out/Acme_Colour_Film_linkedin_2026-12-01_10-00-00.mp4',
                                                                        'latest': 'out/Acme_Colour_Film_linkedin.mp4'}]}, fh)
        os.makedirs(os.path.join(out, 'social'))
        shutil.copyfile(film, os.path.join(out, 'social', 'short.mp4')); shutil.copyfile(film, p('Acme_Film_ja.mp4'))
        full = dict(base, cfg={'variants': [{'lang': 'ja', 'output': 'out/Acme_Film_ja.mp4'}, {'lang': 'ar', 'output': 'out/Acme_Film_ar.mp4'}]}, qa={'colour': {'also': ['out/social/*.mp4']}})
        labels = [x[0] for x in deliverables(full)[0]]
        t(labels == ['film', 'Acme_Colour_Film_linkedin.mp4', 'Acme_Colour_Film_gif_teaser.gif', 'Acme_Colour_Film_youtube.mp4', 'variant ja', 'out/social/short.mp4'],
          'the film, its exports, a built variant and an extra glob are found; the dated copy is left alone (%d files)' % len(labels))
        r = R(full)
        t(all(v[0] for v in r.values()) and '5 files read' in r['colour tags'][1] and '1 gif not probed' in r['colour tags'][1] and '1 variant not built yet' in r['colour tags'][1]
          and '6 files' in r['edge columns'][1], 'film and exports on the policy pass: %s' % r['colour tags'][1])

        # a film rendered before the policy existed keeps its verdict on upgrade; a film whose take records a policy must carry it
        T, E = (lambda ctx: tags_row(ctx, COL)), (lambda ctx: edges_row(ctx, COL))

        def ledger(*recs):
            with open(p('takes.jsonl'), 'w', encoding='utf-8') as fh:
                fh.write(''.join(json.dumps(x) + '\n' for x in recs))
        r = R(dict(base, film=old))
        t(r['colour tags'][0] and r['colour tags'][1].endswith(PRE_POLICY) and 'SD matrix (bt470bg) on a 720-line picture' in r['colour tags'][1] and r['edge columns'][0]
          and r['colour round trip'][0], 'a film made with the 5.2.6 arguments, with no take on record, passes colour tags with the warning: %s' % r['colour tags'][1])
        shutil.copyfile(old, p('old_take_linkedin.mp4'))
        ledger({'take': 1, 'film': 'out/old_take.mp4'}, {'take': 2, 'film': 'out/old_take.mp4', 'colour': {'policy': None, 'renderer': None, 'tags': 'bt470bg/none/none/tv'}})
        okx, dx = T(dict(base, film=old))
        t(okx and dx.startswith('2 files off the delivery colour policy') and dx.endswith(PRE_POLICY) and render_policy(d, old) is None,
          'takes that record no policy, and an export made from that film, change nothing: %s' % dx[:70])
        os.remove(p('old_take_linkedin.mp4'))
        ledger({'take': 1, 'film': 'out/old_take.mp4'}, {'take': 2, 'film': 'out/old_take.mp4', 'colour': {'policy': COL.POLICY_ID, 'threads': 4}})
        okx, dx = T(dict(base, film=old))
        t(not okx and 'SD matrix (bt470bg) on a 720-line picture' in dx and 'rebuild from frames' in dx and 'warn:' not in dx and render_policy(d, old) == COL.POLICY_ID,
          'must fail: the same film once a take records that it was rendered under the policy: %s' % dx[:90])
        with open(p('takes.jsonl'), 'wb') as fh:         # the same record after an editor saved the ledger: a byte order mark, CRLF, a line that is no take
            fh.write(b'\xef\xbb\xbf' + json.dumps({'take': 2, 'film': 'out/old_take.mp4', 'colour': {'policy': COL.POLICY_ID, 'threads': 4}}).encode('utf-8') + b'\r\nnot a take \xff\r\n')
        t(render_policy(d, old) == COL.POLICY_ID and not T(dict(base, film=old))[0], 'must fail: the same record in a ledger saved with a byte order mark and CRLF is still read')
        ledger({'take': 1, 'film': 'out/old_take.mp4', 'colour': {'policy': '5.2.6', 'threads': None}})
        okx, dx = T(dict(base, film=old))
        t(not okx and 'RENDER_COLOUR=5.2.6' in dx, 'must fail: a film rendered with RENDER_COLOUR=5.2.6, and the row says what that switch is for')
        ledger({'take': 1, 'film': 'out/Acme_Colour_Film.mp4', 'colour': {'policy': COL.POLICY_ID, 'threads': 4}})
        okx, dx = T(dict(base, film=old))
        t(not okx and T(base)[0] and 'warn:' not in T(base)[1],
          'must fail: a film no take names, in a project whose builds are under the policy; the film on the policy passes with no warning')
        # that ledger stays for the rest of this selftest: the project builds under the policy
        # must fail: an export off the policy beside a good film; a glob with no match
        shutil.copyfile(old, p('Acme_Colour_Film_booth_loop.mp4'))
        okx, dx = T(base)
        t(not okx and dx.startswith('Acme_Colour_Film_booth_loop.mp4 reads bt470bg/none/none/tv'), 'an export off the policy fails beside a good film: %s' % dx[:90])
        os.remove(p('Acme_Colour_Film_booth_loop.mp4'))
        okx, dx = T(dict(base, qa={'colour': {'also': ['out/nothing/*.mp4']}}))
        t(not okx and 'matches no file' in dx, 'a configured glob that matches nothing fails: %s' % dx)

        # an earlier version kept beside the film is no export: named in a warning, never failed; named in "also", it is judged
        shutil.copyfile(old, p('Acme_Colour_Film_v3.mp4'))
        okx, dx = T(base)
        t(okx and 'warn: 1 other video beside the film is off the policy and not judged' in dx and 'Acme_Colour_Film_v3.mp4 (bt470bg/none/none/tv)' in dx
          and [x[0] for x in deliverables(base)[2]] == ['Acme_Colour_Film_v3.mp4'], 'an earlier version beside a good film passes with a warning: %s' % dx[dx.find('warn:'):][:110])
        okx, dx = T(dict(base, qa={'colour': {'also': 'out/Acme_Colour_Film_v3.mp4'}}))
        t(not okx and 'out/Acme_Colour_Film_v3.mp4 reads bt470bg/none/none/tv' in dx, 'named in "also" (here as one plain string) the same file is judged: %s' % dx[:70])
        # a cut-down that tools/cutdown.py has on record is a delivery of this film
        os.makedirs(os.path.join(out, 'cuts', 'executive'))
        cut_json = os.path.join(out, 'cuts', 'executive', 'cut.json')
        with open(cut_json, 'w', encoding='utf-8') as fh:
            json.dump({'cut': 'executive', 'film': 'out/Acme_Colour_Film.mp4', 'output': 'out/Acme_Colour_Film_v3.mp4'}, fh)
        okx, dx = T(base)
        with open(cut_json, 'w', encoding='utf-8') as fh:
            json.dump({'cut': 'executive', 'film': 'out/Another_Film.mp4', 'output': 'out/Acme_Colour_Film_v3.mp4'}, fh)
        oky, dy = T(base)
        t(not okx and dx.startswith('cut-down executive reads bt470bg/none/none/tv') and oky and 'warn:' in dy, 'a cut-down on record is judged; the cut of another film is not: %s' % dx[:60])
        shutil.rmtree(os.path.join(out, 'cuts')); os.remove(p('Acme_Colour_Film_v3.mp4'))
        # a second-language cut that names no "output" is built to out/<name>_<lang>.mp4: a delivery of this film like one that names it
        unnamed = dict(base, cfg={'name': 'film', 'variants': [{'lang': 'de', 'script': 'vo_script_de.py'}, {'lang': 'fr'}, {'lang': 'it', 'name': 'film_italiano'}, 'de', {'lang': ' '}]})
        named = dict(base, cfg={'name': 'film', 'variants': [{'lang': 'de', 'output': 'out/film_de.mp4'}]})
        shutil.copyfile(old, p('film_de.mp4')); shutil.copyfile(film, p('film_italiano.mp4'))
        (okx, dx), (oky, dy) = T(unnamed), T(named)
        t(not okx and not oky and dx.startswith('variant de reads bt470bg/none/none/tv') and dy.startswith('variant de reads bt470bg/none/none/tv')
          and [x[0] for x in deliverables(unnamed)[0]] == [x[0] for x in deliverables(base)[0]] + ['variant de', 'variant it'],
          'must fail: a variant built to its default output, off the policy, like the same file named in "output": %s' % dx[:60])
        t(T(dict(unnamed, variant='de')) == T(base), 'on a variant run (ctx variant) no default output is looked for: the film under test is the cut itself')
        COL.encode_video(film, 'drawbox=x=iw-8:y=0:w=8:h=ih:color=black:t=fill,' + COL.finish(), p('film_de.mp4'), preset='veryfast')
        (oke, de), (okx, dx) = E(unnamed), T(unnamed)
        t(not oke and 'variant de (1280x720): the last 8 columns are black' in de and okx and '1 variant not built yet' in dx and E(dict(unnamed, variant='de'))[0],
          'must fail: eight dead columns in a variant built to its default output; on the policy its tags pass, and the unbuilt one is a note: %s' % dx[-40:])
        os.remove(p('film_de.mp4')); os.remove(p('film_italiano.mp4'))
        sd = COL.encode_frames(COL.chart_frames(os.path.join(d, 'sd'), 640, 360, 12)[0], 'mjpeg', COL.legacy_526(640, 360)[0], p('sd_take.mp4'), extra=largs, preset='veryfast')
        okx, dx = T(dict(base, film=sd))
        t(not okx and 'matrix bt470bg' in dx and 'SD matrix' not in dx, 'the same arguments on a 360-line film fail on the four fields: %s' % dx[:80])

        # edge columns, in a second small project: a dead strip on an export fails; a pillar bar, a navy plate and a tiny picture do not
        d2 = os.path.join(d, 'second'); os.makedirs(os.path.join(d2, 'out'))
        q = lambda n: os.path.join(d2, 'out', n)
        film2 = q('Acme_Edge_Film.mp4'); shutil.copyfile(film, film2)
        two = {'project': d2, 'film': film2, 'dur': 0.4}
        COL.encode_video(film, 'drawbox=x=iw-8:y=0:w=8:h=ih:color=black:t=fill,' + COL.finish(), q('Acme_Edge_Film_square_1x1.mp4'), preset='veryfast')
        oke, de = E(two)                                 # no take on record yet: a film rendered before the policy keeps its verdict
        t(oke and before_policy(two) and 'Acme_Edge_Film_square_1x1.mp4 (1280x720): the last 8 columns are black' in de and de.endswith(PRE_POLICY_FOUND),
          'eight dead columns beside a film with no take on record are a warning on edge columns: %s' % de[-len(PRE_POLICY_FOUND):])
        with open(q('takes.jsonl'), 'w', encoding='utf-8') as fh:      # from here on this project builds under the policy
            fh.write(json.dumps({'take': 1, 'film': 'out/Acme_Edge_Film.mp4', 'colour': {'policy': COL.POLICY_ID, 'threads': 4}}) + '\n')
        (oke, de), (okt, dt) = E(two), T(two)
        t(not oke and not before_policy(two) and 'Acme_Edge_Film_square_1x1.mp4 (1280x720): the last 8 columns are black' in de and 'warn:' not in de and okt,
          'must fail: the same eight dead columns once a take records the policy: %s' % de[:110])
        COL.encode_video(film, 'drawbox=x=0:y=ih-8:w=iw:h=8:color=black:t=fill,' + COL.finish(), q('Acme_Edge_Film_square_1x1.mp4'), preset='veryfast')
        oke, de = E(two)
        t(not oke and 'the last 8 rows are black' in de, 'eight dead rows fail too: %s' % de[:100])
        COL.encode_video(film, 'drawbox=x=iw-64:y=0:w=64:h=ih:color=black:t=fill,' + COL.finish(), q('Acme_Edge_Film_square_1x1.mp4'), preset='veryfast')
        navy = p('Navy_Film.mp4')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=0x05161C:s=1280x720:r=30,format=rgb24', '-frames:v', '12', '-vf', COL.vf('rgb'),
                        '-c:v', 'libx264', '-preset', 'veryfast'] + COL.enc() + [navy], check=True)
        (oke, de), (okn, dn), (oktn, _) = E(two), E(dict(base, film=navy)), T(dict(base, film=navy))
        t(oke and 'dark with a dark neighbour' in de and '5 frames' in de and okn and oktn, 'a 64-pixel pillar bar and a dark navy film pass: %s' % de)
        with open(q('Acme_Edge_Film_vertical_9x16.mp4'), 'wb') as fh:
            fh.write(b'not a film')
        (okt, dt), (oke, de) = T(two), E(two)
        t(not okt and 'Acme_Edge_Film_vertical_9x16.mp4 could not be read by ffprobe' in dt and 'rebuild' not in dt and not oke and 'could not be read' in de,
          'an export that is not a video fails by name, without a crash: %s' % dt[:70])
        os.rename(q('takes.jsonl'), q('takes.kept'))     # the same with no take on record: a file that cannot be read is no finding to carry over
        oke, de = E(two)
        os.rename(q('takes.kept'), q('takes.jsonl'))
        t(not oke and 'could not be read' in de and 'warn:' not in de, 'must fail: a file that cannot be read fails edge columns beside a film from before the policy too')
        os.remove(q('Acme_Edge_Film_vertical_9x16.mp4'))
        tiny = p('Tiny.mp4')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=black:s=24x24:r=10,format=rgb24', '-frames:v', '3', '-vf', COL.vf('rgb'),
                        '-c:v', 'libx264'] + COL.enc() + [tiny], check=True)
        t(E(dict(base, film=tiny))[0] and T(dict(base, film=tiny))[0], 'a picture under 32 pixels a side is not judged for edges')

        # the round trip must fail when the helper hands out the 5.2.6 chain, and a missing film fails the rows that read it
        def round_trip_526(work, w=640, h=360, frames=30):
            lvf2, largs2 = COL.legacy_526(w, h)
            f = COL.encode_frames(COL.chart_frames(work, w, h, frames)[0], 'mjpeg', lvf2, os.path.join(work, 'x.mp4'), extra=largs2)
            m = COL.measure_chart(f, 0.5)
            o, dd = COL.judge_chart(m)
            return [dict(m, setting='jpeg frames', ok=o, detail=dd, file=f)]
        broken = types.SimpleNamespace(**{k: getattr(COL, k) for k in dir(COL) if not k.startswith('__')})
        broken.round_trip = round_trip_526
        okb, db = round_trip_row(base, broken)
        t(not okb and 'jpeg frames' in db and 'read as HD' in db and 'warn:' not in db and os.path.exists(os.path.join(out, 'qa', 'colour', 'x.mp4')),
          'a helper that hands out the 5.2.6 chain fails the round trip and leaves the film in out/qa/colour: %s' % db[:120])
        older = {'project': os.path.join(d, 'older'), 'film': film}      # a project with no take on record: rendered before the policy
        okw, dw = round_trip_row(older, broken)
        t(okw and before_policy(older) and 'jpeg frames' in dw and 'read as HD' in dw and dw.endswith(PRE_POLICY_FOUND),
          'the same finding beside a film with no take on record is a warning on colour round trip: %s' % dw[-len(PRE_POLICY_FOUND):])

        def no_encoder(work, *a, **kw):
            raise RuntimeError('the encoder did not start')
        stuck = types.SimpleNamespace(**dict(vars(broken), round_trip=no_encoder))
        (oks, ds), (okw, dw) = round_trip_row(base, stuck), round_trip_row(older, stuck)
        t(not oks and ds == 'the chart could not be encoded and read back: the encoder did not start' and okw and dw == ds + '; ' + PRE_POLICY_FOUND,
          'a chart that cannot be encoded fails under the policy and is a warning before it')
        r = R({'project': d, 'film': p('absent.mp4')})
        t(not r['colour tags'][0] and not r['edge columns'][0] and r['colour tags'][1] == 'film not found' and r['colour round trip'][0], 'a missing film fails the two rows that read it')
        okr, dr = round_trip_row(dict(base, qa={'colour': {'renderer': True}}), COL)
        t(not okr and 'render_frames.js is not in the project' in dr and not round_trip_row(dict(older, qa={'colour': {'renderer': True}}), COL)[0],
          'the renderer part asked for in a project without render_frames.js fails, also beside a film from before the policy: %s' % dr[:90])
        html = chart_html()
        t(html.count('<div style="background:rgb(') == 16 and 'window.__seek' in html and 'window.__total=2' in html and 'rgb(229,107,94)' in html, 'the renderer chart scene: 16 patches, a clock, no moving part (not rendered here)')

        # odd configuration and odd paths: read as absent or refused in a sentence, never a crash
        plain = T(base)
        t(plain[0] and all(T(dict(base, qa=q)) == plain for q in ({'colour': True}, {'colour': {'also': None}}, {'colour': {'renderer': 0}})) and T(dict(base, cfg={'variants': 'ja'})) == plain,
          'a "colour" block that is not an object, an empty "also" and a "variants" that is not a list are read as absent')
        okx, dx = T(dict(base, qa={'colour': {'also': [3]}}))
        t(not okx and 'which is not a glob' in dx, 'an "also" entry that is not a string fails in a sentence: %s' % dx[:70])
        with open(p('Acme_Colour_Film_exports.json'), 'w', encoding='utf-8') as fh:
            json.dump({'outputs': None}, fh)
        okx, dx = T(base)
        t(okx and 'Acme_Colour_Film_exports.json could not be read' in dx, 'an export list with no outputs is noted; the stable copies beside the film are still judged')
        d3 = os.path.join(d, 'third [v2] ' + chr(0xe9)); os.makedirs(os.path.join(d3, 'out', 'social'))
        film3 = os.path.join(d3, 'out', 'Acme Third Film.mp4'); shutil.copyfile(film, film3); shutil.copyfile(film, os.path.join(d3, 'out', 'social', 'short.mp4'))
        okx, dx = T({'project': d3, 'film': film3, 'qa': {'colour': {'also': ['out/social/*.mp4']}}})
        t(okx and '2 files read' in dx, 'a project folder with brackets, a space and an accented letter in its name: the glob still finds its file')

        # the command line
        import contextlib, io
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            codes = (main([d2, film2]), main([d, old]), main([]))
        t(codes == (0, 1, 2) and 'colour tags        FAIL' in said.getvalue() and 'edge columns       PASS' in said.getvalue(), 'CLI: exit 0 on a good film, 1 on a finding, 2 on no project')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('colour_gate selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
    return 0 if ok else 1


def main(argv):
    if '--selftest' in argv:
        return selftest()
    a = [x for x in argv if not x.startswith('--')]
    if not a or '--help' in argv or '-h' in argv:
        print(__doc__)
        return 0 if ('--help' in argv or '-h' in argv) else 2
    proj = os.path.abspath(a[0])
    cfg, qa = {}, {}
    for rel in ('film.json', 'qa.json'):
        if os.path.exists(os.path.join(proj, rel)):
            doc = _read_json(os.path.join(proj, rel))
            if not isinstance(doc, dict):
                print('colour_gate: %s is not a JSON object' % rel)
                return 2
            cfg, qa = (doc, qa) if rel == 'film.json' else (cfg, doc)
    film = os.path.abspath(a[1]) if len(a) > 1 else os.path.join(proj, cfg.get('output', 'out/%s.mp4' % cfg.get('name', 'film')))
    bad = 0
    for name, ok, dd in run({'project': proj, 'film': film, 'cfg': cfg, 'qa': qa, 'with_renderer': '--with-renderer' in argv}):
        print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', dd)); bad += 0 if ok else 1
    return 1 if bad else 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
