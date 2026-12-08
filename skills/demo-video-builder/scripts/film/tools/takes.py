# -*- coding: utf-8 -*-
"""takes.py — the per-take ledger: what every build cost, what it rendered, and whether its gates passed.

    python tools/takes.py list      [--project DIR]            one line per take: when, wall s, frames, workers, gl, gates, what changed
    python tools/takes.py time      [--project DIR]            time per take (our cost): last, median, total; frames per second of wall time
    python tools/takes.py annotate  [--project DIR]            fill the latest take's gates from out/qa_report.json
    python tools/takes.py keep      [--project DIR]            copy the latest take's scene + film + reports into .history/takes/<take>/
    python tools/takes.py prune     --after-lock [--keep 1]    delete retained takes once STORYBOARD.md carries the sign-off;
                                                               a take that clean_keep.txt names stays
    python tools/takes.py --selftest

build_film.py appends one record per build to out/takes.jsonl:
  {take, when, scene_md5, wall_s, frames, workers, gl, gl_renderer, film, colour: {policy, threads} | null,
   draft_mark: true | false, picture: {file, bytes}, gates: {pass, fail, failed: [...]} | null}
(`colour` is the delivery colour policy and the encoder thread count the picture was coded with, tools/colour.py; a
take written before 5.3 has no such key)
(`draft_mark`, v5.3, says whether the scene drew the Draft mark on the picture of this take: true when film.json had
"labels": {"draft": true} and a status other than approved while the picture was rendered. `picture` is the rendered
picture the film was made from, out/seg_<name>.mp4, with its size. The moment a render ends the build also writes the
render receipt beside the picture, out/seg_<name>.render.json: {picture: {file, bytes}, draft_mark, when, after_take}
(render_receipt), so a build that stops after the render, in the mix for example, still leaves the mark on record.
A build that renders nothing (--skip-render) keeps the `draft_mark` of the picture it reuses: picture_mark() gives
what the receipt says, or without a receipt what the newest take of that file says, as long as the file still has
the size on record. A take with no `draft_mark` says nothing about the mark: an older build script wrote it, or the
picture it reuses has no record. tools/deliver.py asks film_mark() and does not deliver a film whose newest take says
the mark was drawn, whatever film.json says by then; a later take that says nothing does not clear that mark, a
render does. When a build stopped before it wrote its take, the receipt of the film's picture is the latest record:
a film that no take says anything about, and one whose picture was rendered again with the mark after the take that
said no mark, are refused too.)
and retains the take (`keep`): scenes/film.html, scenes/shots.js, out/timeline.json, the film and out/qa_report.json
under .history/takes/<take>/. Every take is kept until the review is locked (tools/review_pack.py --lock writes
`signed off by` into ## Locked); `prune --after-lock` then removes all but the newest --keep takes and refuses while
the plan is unsigned. scene_md5 is the md5 of the scene html + shots.js: two takes with the same hash rendered the
same picture, so a changed hash beside a gate flip says which edit did it.
A retained take cannot be made again, so in a tree that holds tools/clean.py (v5.3) `prune` follows that tool's
rules for it. A take that clean_keep.txt protects stays whole and is named in the message: a line of that file
may name the take's folder (.history/takes/003) or one file in it. Each take that goes is marked in its own
record of out/takes.jsonl, "removed": {when, by, bytes} (mark_removed), and the deletion is appended to
out/clean_log.jsonl in the form tools/clean.py writes, with "by": "tools/takes.py prune". A project with a
clean_keep.txt is refused when tools/clean.py is not beside this tool: nothing can read the keep list then. A
tree with neither prunes as on 5.2.6 and writes neither record.
Stdlib only.
"""
import argparse, datetime, hashlib, json, os, re, shutil, sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

RETAIN = ('scenes/film.html', 'scenes/shots.js', 'out/timeline.json', 'out/qa_report.json')


def scene_md5(project, scene='scenes/film.html', shots='scenes/shots.js'):
    h = hashlib.md5()
    for rel in (scene, shots):
        p = os.path.join(project, rel.split('?')[0])
        if os.path.exists(p):
            h.update(open(p, 'rb').read())
    return h.hexdigest()[:12]


def read(project):
    p = os.path.join(project, 'out', 'takes.jsonl')
    out = []
    if os.path.exists(p):
        for ln in open(p, encoding='utf-8'):
            ln = ln.strip()
            if ln:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    return out


def gates_from_report(project):
    p = os.path.join(project, 'out', 'qa_report.json')
    try:
        d = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return None
    g = d.get('gates', [])
    return {'pass': sum(1 for x in g if x.get('ok')), 'fail': sum(1 for x in g if not x.get('ok')), 'failed': [x.get('name') for x in g if not x.get('ok')], 'profile': d.get('profile')}


def _size(project, rel):
    """The size of a file of the project in bytes, or None when it cannot be read."""
    try:
        return os.path.getsize(rel if os.path.isabs(str(rel)) else os.path.join(project, str(rel)))
    except (OSError, TypeError, ValueError):
        return None


def record(project, wall_s, frames, workers, gl=None, gl_renderer=None, film=None, scene='scenes/film.html', shots='scenes/shots.js', when=None, colour=None,
           draft_mark=None, picture=None):
    """Append one take (build_film.py calls this at the end of a build). Returns the record.
    draft_mark: True or False when the build knows whether the scene drew the Draft mark on this take's picture; None
    (no key in the record) when it does not. picture: the rendered picture the film was made from, as a path in the
    project (out/seg_<name>.mp4); the record keeps it with its size, so that a later build that renders nothing can
    tell whether it reuses this picture (picture_mark). Without either argument the record is the one of 5.2.6."""
    takes = read(project)
    rec = {'take': (takes[-1]['take'] + 1) if takes else 1, 'when': when or datetime.datetime.now().isoformat(timespec='seconds'),
           'scene_md5': scene_md5(project, scene, shots), 'wall_s': round(float(wall_s), 1), 'frames': int(frames), 'workers': int(workers),
           'gl': gl, 'gl_renderer': gl_renderer, 'film': film, 'colour': colour}
    if draft_mark is not None:
        rec['draft_mark'] = bool(draft_mark)
    if picture:
        rec['picture'] = {'file': str(picture).replace('\\', '/'), 'bytes': _size(project, picture)}
    rec['gates'] = None
    os.makedirs(os.path.join(project, 'out'), exist_ok=True)
    with open(os.path.join(project, 'out', 'takes.jsonl'), 'a', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return rec


def _ledger(project):
    """The takes as records, oldest first, for the two readers below. They decide a delivery, so a ledger that an
    editor saved must not hide a take: a byte order mark is stepped over, and a line that is not a record is left out."""
    out = []
    try:
        with open(os.path.join(project, 'out', 'takes.jsonl'), encoding='utf-8-sig', errors='replace') as fh:
            for ln in fh:
                try:
                    rec = json.loads(ln) if ln.strip() else None
                except ValueError:
                    rec = None
                if isinstance(rec, dict):
                    out.append(rec)
    except OSError:
        pass
    return out


def _same_file(project, a, b):
    """Do two paths, each absolute or relative to the project, name one file?"""
    if not (isinstance(a, str) and a.strip() and isinstance(b, str) and b.strip()):
        return False
    full = lambda p: os.path.normcase(os.path.abspath(p if os.path.isabs(p) else os.path.join(project, p)))
    return full(a) == full(b)


def _receipt_file(project, picture):
    """Where the render receipt of a picture is kept: beside it, out/seg_<name>.render.json for out/seg_<name>.mp4."""
    p = str(picture)
    return os.path.splitext(p if os.path.isabs(p) else os.path.join(project, p))[0] + '.render.json'


def render_receipt(project, picture, draft_mark, when=None):
    """Write the render receipt of a picture: its file and size, whether the scene drew the Draft mark on it, when, and
    the number of the newest take on the ledger at that moment (`after_take`, 0 with none), which says which takes
    are older than this render. build_film.py calls this the moment a render ends, so a build that stops after the
    render (a mix or a master that fails) still leaves the mark on record: the build that finishes the film with
    --skip-render reads it (picture_mark). Returns the receipt."""
    number = lambda v: isinstance(v, int) and not isinstance(v, bool)
    rec = {'picture': {'file': str(picture).replace('\\', '/'), 'bytes': _size(project, picture)}, 'draft_mark': bool(draft_mark),
           'when': when or datetime.datetime.now().isoformat(timespec='seconds'),
           'after_take': next((r['take'] for r in reversed(_ledger(project)) if number(r.get('take'))), 0)}
    path = _receipt_file(project, picture)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    return rec


def _receipt(project, picture):
    """The render receipt of a picture when it is about the file that is there now (the same size), else None."""
    try:
        with open(_receipt_file(project, picture), encoding='utf-8-sig') as fh:
            rec = json.load(fh)
    except (OSError, ValueError):
        return None
    pic, size = (rec.get('picture') if isinstance(rec, dict) else None), _size(project, picture)
    known = isinstance(pic, dict) and size is not None and pic.get('bytes') == size and isinstance(rec.get('draft_mark'), bool)
    return rec if known else None


def film_mark(project, film, picture=None):
    """Does the picture of `film` carry the Draft mark, as far as the record knows? Returns (value, record). The newest
    take that built this file decides when it carries `draft_mark`: True, the scene drew the mark; False, it did not.
    When it carries none (an older build script wrote it, or it reused a picture nothing is known about), a mark that
    an earlier take of the file recorded still stands: the value is True, with that take, because nothing on record
    says the mark has gone. `picture` is the rendered picture the caller knows the film to be made from, and it is
    asked in two cases, in which a build stopped before it wrote its take. The newest take says no mark, and the
    receipt of the picture says it was rendered again after that take, with the mark: the value is True, with the
    receipt. The takes of the file say nothing, or there is none: if the receipt of the picture, or the newest take
    made from it, says the mark was drawn (picture_mark), the value is True with that record. In every other case
    the value is None, there is no such record, and the record is the newest take of the file, or None without one."""
    mine = [rec for rec in reversed(_ledger(project)) if _same_file(project, rec.get('film'), film)]
    asked = isinstance(picture, str) and bool(picture.strip())
    if mine and isinstance(mine[0].get('draft_mark'), bool):
        receipt = _receipt(project, picture) if asked and not mine[0]['draft_mark'] else None
        number = lambda v: isinstance(v, int) and not isinstance(v, bool)
        if receipt is not None and receipt['draft_mark'] and number(receipt.get('after_take')) and number(mine[0].get('take')) \
                and mine[0]['take'] <= receipt['after_take']:
            return True, receipt                                # the latest render is newer than the take that said no mark
        return mine[0]['draft_mark'], mine[0]
    said = next((rec for rec in mine[1:] if isinstance(rec.get('draft_mark'), bool)), None)
    if said is not None and said['draft_mark']:
        return True, said
    if asked:
        value, rec = picture_mark(project, picture)
        if value is True:
            return True, rec
    return None, (mine[0] if mine else None)


def picture_mark(project, picture):
    """For a build that renders nothing: the Draft mark of the picture it reuses. Returns (value, record). The render
    receipt beside the picture decides when it is about the file that is there now (the same size): it was written
    the moment that picture was rendered, so it also covers a render whose build stopped before the take. Without
    such a receipt the newest take made from this picture file decides, as long as the file still has the size that
    take recorded. The record is that take when it says what the value says, else the receipt. Value None means
    nothing is known: no receipt fits the file, and the take has no `draft_mark`, or the file no longer has the size
    the take recorded (it was rendered again outside the build), or no take names the picture (then the record is
    None too). Takes of another picture of the project, a second-language cut for example, are passed over."""
    receipt, size = _receipt(project, picture), _size(project, picture)
    take = next((rec for rec in reversed(_ledger(project))
                 if isinstance(rec.get('picture'), dict) and _same_file(project, rec['picture'].get('file'), picture)), None)
    vouched = take is not None and size is not None and take['picture'].get('bytes') == size and isinstance(take.get('draft_mark'), bool)
    if receipt is not None:
        return receipt['draft_mark'], (take if vouched and take['draft_mark'] is receipt['draft_mark'] else receipt)
    return (take['draft_mark'] if vouched else None), take


def annotate(project):
    """Fill the newest take's gates from out/qa_report.json (QA runs after the build)."""
    takes = read(project)
    if not takes:
        return None
    g = gates_from_report(project)
    if g is None:
        return None
    takes[-1]['gates'] = g
    with open(os.path.join(project, 'out', 'takes.jsonl'), 'w', encoding='utf-8', newline='\n') as fh:
        for r in takes:
            fh.write(json.dumps(r, ensure_ascii=False) + '\n')
    return takes[-1]


def keep(project, take=None, film=None):
    """Retain a take under .history/takes/<take>/ (scene, shots, timeline, qa report, the film). Returns the directory."""
    takes = read(project)
    if not takes:
        return None
    rec = takes[-1] if take is None else next((r for r in takes if r['take'] == take), None)
    if rec is None:
        return None
    d = os.path.join(project, '.history', 'takes', '%03d' % rec['take'])
    os.makedirs(d, exist_ok=True)
    for rel in list(RETAIN) + [film or rec.get('film') or '']:
        if not rel:
            continue
        src = os.path.join(project, rel)
        if os.path.exists(src):
            dst = os.path.join(d, rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
    json.dump(rec, open(os.path.join(d, 'take.json'), 'w', encoding='utf-8'), indent=1)
    return d


def locked(project, storyboard='STORYBOARD.md'):
    """True when STORYBOARD.md's ## Locked section carries `signed off by` (tools/review_pack.py --lock)."""
    p = os.path.join(project, storyboard)
    if not os.path.exists(p):
        return False
    m = re.search(r'^##\s+Locked\b(.*?)(?=^##\s|\Z)', open(p, encoding='utf-8').read(), re.S | re.M | re.I)
    return bool(m and re.search(r'^\s*-\s*signed off by:\s*\S', m.group(1), re.M | re.I))


PRUNED_BY = 'tools/takes.py prune'                           # who removed a take, in its record and in the deletion log


def _cleaner():
    """tools/clean.py when it lies beside this tool, as it does in a v5.3 tree: it reads the keep list (clean_keep.txt)
    and names the deletion log. None when it is not there, False when it is there and cannot be used."""
    here = os.path.dirname(os.path.abspath(__file__))
    if not os.path.exists(os.path.join(here, 'clean.py')):
        return None
    if here not in sys.path:
        sys.path.insert(0, here)
    try:
        import clean as CL
    except Exception:
        return False
    return CL if hasattr(CL, 'load_keep') and hasattr(CL, 'kept_by') else False


def mark_removed(project, gone, when, by=PRUNED_BY):
    """Mark retained takes that were deleted, each in its own record of out/takes.jsonl: "removed": {when, by, bytes}.
    `gone` is {take number: bytes freed}. Every other line of the ledger is left as it is. Returns the records marked."""
    path = os.path.join(project, 'out', 'takes.jsonl')
    if not gone or not os.path.isfile(path):
        return 0
    with open(path, encoding='utf-8', newline='') as fh:
        lines = fh.read().split('\n')
    n = 0
    for i, ln in enumerate(lines):
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get('take'), int) and not isinstance(rec['take'], bool) and rec['take'] in gone:
            rec['removed'] = {'when': when, 'by': by, 'bytes': gone[rec['take']]}
            lines[i] = json.dumps(rec, ensure_ascii=False) + ('\r' if ln.endswith('\r') else '')
            n += 1
    if n:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='') as fh:
            fh.write('\n'.join(lines))
        os.replace(tmp, path)
    return n


def prune(project, after_lock=True, keep_n=1):
    """Delete retained takes (oldest first) once the plan is signed off. Returns (removed, kept, message).
    In a tree that holds tools/clean.py (v5.3) the command follows the rules of that tool for a take, which cannot be
    made again: a take that clean_keep.txt protects, as a folder or through one file in it, stays whole and is named
    in the message; each take that goes is marked "removed" in its record of out/takes.jsonl (mark_removed) and the
    deletion is appended to out/clean_log.jsonl. A project that has a clean_keep.txt is refused when tools/clean.py,
    which reads that file, is not beside this tool. With neither, the command does what it did on 5.2.6."""
    root = os.path.join(project, '.history', 'takes')
    dirs = sorted(d for d in (os.listdir(root) if os.path.isdir(root) else []) if re.fullmatch(r'\d{3}', d))
    if after_lock and not locked(project):
        return [], dirs, 'refused: STORYBOARD.md is not signed off — every take is kept until review_pack.py --lock'
    victims = dirs[:max(0, len(dirs) - max(0, keep_n))]
    CL = _cleaner()
    if not CL and os.path.exists(os.path.join(project, 'clean_keep.txt')):
        return [], dirs, ('refused: the project has a clean_keep.txt, and tools/clean.py, which reads it, %s: no take was deleted'
                          % ('is not beside this tool' if CL is None else 'could not be loaded'))
    spared = []
    if CL:
        patterns = CL.load_keep(project)
        for d in (victims if patterns else []):                 # the folder, or any file in it, is on the keep list: the take stays whole
            names = ['.history/takes/' + d] + [os.path.relpath(os.path.join(r, f), project).replace(os.sep, '/')
                                               for r, _, fs in os.walk(os.path.join(root, d)) for f in fs]
            if any(CL.kept_by(n, patterns) for n in names):
                spared.append(d)
        victims = [d for d in victims if d not in spared]
    gone, stuck = {}, []
    for d in victims:
        folder = os.path.join(root, d)
        sizes = [os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(folder) for f in fs if os.path.isfile(os.path.join(r, f))] if CL else []
        shutil.rmtree(folder, ignore_errors=True)
        if CL and os.path.lexists(folder):
            stuck.append(d)                                     # a file in it would not go (held open, most likely): the take is still there, neither counted nor marked
        else:
            gone[d] = (sum(sizes), len(sizes))
    done = [d for d in victims if d in gone]
    kept = [d for d in dirs if d not in gone]
    message = 'pruned %d take(s), kept %d' % (len(done), len(kept))
    if spared:
        message += '; kept by clean_keep.txt: ' + ', '.join(spared)
    if stuck:
        message += '; not removed whole (is a file in it open?): ' + ', '.join(stuck)
    if CL and (done or stuck):
        when = datetime.datetime.now().isoformat(timespec='seconds')
        log = {'when': when, 'by': PRUNED_BY, 'freed_bytes': sum(gone[d][0] for d in done),
               'removed': [{'path': '.history/takes/%s/' % d, 'bytes': gone[d][0], 'files': gone[d][1], 'category': 'takes'} for d in done],
               'failed': [{'path': '.history/takes/%s/' % d, 'error': 'the folder could not be removed whole'} for d in stuck]}
        try:
            os.makedirs(os.path.join(project, 'out'), exist_ok=True)
            with open(os.path.join(project, str(getattr(CL, 'LOG', 'out/clean_log.jsonl')).replace('/', os.sep)), 'a', encoding='utf-8', newline='\n') as fh:
                fh.write(json.dumps(log, ensure_ascii=False) + '\n')
            mark_removed(project, {int(d): gone[d][0] for d in done}, when)
        except OSError as e:
            message += '; the deletion log or the take ledger could not be written (%s)' % (e.strerror or type(e).__name__)
    return done, kept, message


def table(takes):
    L = ['take  when                 wall s  frames  w  gl        gates          scene']
    prev = None
    for r in takes:
        g = r.get('gates')
        gs = ('%d/%d%s' % (g['pass'], g['pass'] + g['fail'], (' FAIL ' + ','.join(g['failed'][:2])) if g['fail'] else '')) if g else 'not run'
        ch = '' if prev is None else ('same' if prev == r['scene_md5'] else 'CHANGED')
        L.append('%4d  %-19s %7.1f %7d %2d  %-9s %-14s %s %s' % (r['take'], r['when'][:19], r['wall_s'], r['frames'], r['workers'], (r.get('gl') or '?')[:9], gs[:14], r['scene_md5'], ch))
        prev = r['scene_md5']
    return '\n'.join(L)


def cost(takes):
    if not takes:
        return None
    w = sorted(r['wall_s'] for r in takes)
    med = w[len(w) // 2]
    last = takes[-1]
    return {'takes': len(takes), 'last_s': last['wall_s'], 'median_s': med, 'total_s': round(sum(w), 1),
            'fps_wall': round(last['frames'] / last['wall_s'], 2) if last['wall_s'] else None}


# ------------------------------------------------------------------------------------------------ selftest
def selftest():
    import tempfile
    d = tempfile.mkdtemp(prefix='takes_')
    os.makedirs(os.path.join(d, 'scenes')); os.makedirs(os.path.join(d, 'out'))
    open(os.path.join(d, 'scenes', 'film.html'), 'w').write('<html>a</html>'); open(os.path.join(d, 'scenes', 'shots.js'), 'w').write('SHOTS=[]')
    open(os.path.join(d, 'out', 'film.mp4'), 'wb').write(b'\x00' * 64)
    json.dump({'total': 3}, open(os.path.join(d, 'out', 'timeline.json'), 'w'))
    open(os.path.join(d, 'STORYBOARD.md'), 'w').write('---\ntitle: t\n---\n## Locked\n- beat order\n')
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    r1 = record(d, 61.2, 1170, 3, 'software', 'ANGLE (software)', 'out/film.mp4', when='2026-01-01T09:00:00')
    k1 = keep(d)
    json.dump({'gates': [{'name': 'a', 'ok': True}, {'name': 'hold still', 'ok': False}]}, open(os.path.join(d, 'out', 'qa_report.json'), 'w'))
    a1 = annotate(d)
    open(os.path.join(d, 'scenes', 'shots.js'), 'w').write('SHOTS=[1]')
    r2 = record(d, 58.0, 1170, 3, 'software', 'ANGLE (software)', 'out/film.mp4', when='2026-01-01T09:05:00')
    k2 = keep(d)
    T = read(d)
    t(r1['take'] == 1 and r2['take'] == 2 and T[0]['gates']['fail'] == 1 and T[0]['gates']['failed'] == ['hold still'] and T[1]['gates'] is None, 'record + annotate: two takes, the first carries its gates from qa_report.json')
    t(T[0]['scene_md5'] != T[1]['scene_md5'] and 'CHANGED' in table(T), 'scene_md5 changes when shots.js changes (table says CHANGED)')
    t(os.path.exists(os.path.join(k1, 'scenes', 'film.html')) and os.path.exists(os.path.join(k1, 'out', 'film.mp4')) and os.path.exists(os.path.join(k2, 'take.json')), 'keep: .history/takes/001 and 002 retain scene, film, reports')
    c = cost(T)
    t(c['takes'] == 2 and c['last_s'] == 58.0 and c['median_s'] == 61.2 and c['total_s'] == 119.2 and c['fps_wall'] > 20, 'time per take: last / median / total / frames per wall second (%s)' % c)
    rem, kept, msg = prune(d)
    t(rem == [] and 'refused' in msg and len(kept) == 2, 'prune --after-lock refuses while the plan is unsigned')
    with open(os.path.join(d, 'STORYBOARD.md'), 'a') as fh:
        fh.write('- signed off by: Reviewer\n- signed off date: 2026-01-02\n')
    rem, kept, msg = prune(d, keep_n=1)
    t(rem == ['001'] and kept == ['002'] and not os.path.exists(k1) and os.path.exists(k2), 'prune after the lock removes the older take, keeps the newest')
    t(list(r1) == ['take', 'when', 'scene_md5', 'wall_s', 'frames', 'workers', 'gl', 'gl_renderer', 'film', 'colour', 'gates'] and film_mark(d, 'out/film.mp4') == (None, T[1])
      and picture_mark(d, 'out/seg_film.mp4') == (None, None), 'a take recorded as on 5.2.6 has the keys of 5.2.6 and says nothing about the Draft mark')
    # ---- v5.3: prune beside tools/clean.py: the keep list is read, the take that goes is marked in the ledger, the deletion is logged
    if _cleaner():
        ledger = lambda: [json.loads(ln) for ln in open(os.path.join(d, 'out', 'takes.jsonl'), encoding='utf-8') if ln.strip()]
        logged = lambda: [json.loads(ln) for ln in open(os.path.join(d, 'out', 'clean_log.jsonl'), encoding='utf-8') if ln.strip()]
        held = lambda: sorted(os.path.relpath(os.path.join(r, f), d).replace(os.sep, '/') for r, _, fs in os.walk(os.path.join(d, '.history', 'takes')) for f in fs)
        L1, log = ledger(), logged()
        t(msg == 'pruned 1 take(s), kept 1' and L1[0].get('removed', {}).get('by') == PRUNED_BY and L1[0]['removed']['bytes'] > 0 and 'removed' not in L1[1]
          and len(log) == 1 and log[0]['by'] == PRUNED_BY and log[0]['freed_bytes'] == L1[0]['removed']['bytes'] and log[0]['failed'] == []
          and [(x['path'], x['bytes'], x['category']) for x in log[0]['removed']] == [('.history/takes/001/', L1[0]['removed']['bytes'], 'takes')]
          and [r['take'] for r in read(d)] == [1, 2] and 'take' in table(read(d)),
          'the take that went is marked "removed" in its own record of the ledger and the deletion is in out/clean_log.jsonl; the ledger still lists both takes')
        for n in (3, 4, 5):
            record(d, 50.0, 1170, 3, 'software', 'ANGLE (software)', 'out/film.mp4', when='2026-01-01T09:%02d:00' % (5 * n)); keep(d)
        with open(os.path.join(d, 'clean_keep.txt'), 'w') as fh:
            fh.write('# what a reviewer still wants\n.history/takes/003\n.history/takes/004/take.json   # one file of a take\n')
        before = held()
        rem, kept, msg = prune(d, keep_n=1)
        after, L2 = held(), ledger()
        t(rem == ['002'] and kept == ['003', '004', '005'] and msg == 'pruned 1 take(s), kept 3; kept by clean_keep.txt: 003, 004'
          and after == [p for p in before if not p.startswith('.history/takes/002/')] and len(after) < len(before)
          and L2[1].get('removed', {}).get('by') == PRUNED_BY and not any('removed' in r for r in L2[2:]) and len(logged()) == 2,
          'a take that clean_keep.txt names, as a folder or through one file in it, stays whole and is named in the message; the take that went is marked and logged')
        real_rmtree, was = shutil.rmtree, open(os.path.join(d, 'out', 'takes.jsonl'), 'rb').read()
        try:
            shutil.rmtree = lambda *a, **k: None                # a take that will not go, as when a player holds its film open
            rem, kept, msg = prune(d, keep_n=0)
        finally:
            shutil.rmtree = real_rmtree
        t(rem == [] and kept == ['003', '004', '005'] and msg == 'pruned 0 take(s), kept 3; kept by clean_keep.txt: 003, 004; not removed whole (is a file in it open?): 005'
          and open(os.path.join(d, 'out', 'takes.jsonl'), 'rb').read() == was and logged()[-1]['removed'] == [] and [x['path'] for x in logged()[-1]['failed']] == ['.history/takes/005/'],
          'a take that could not be removed is not counted as pruned and not marked; the message and the log name it')
        real, n_log = globals()['_cleaner'], len(logged())
        try:
            globals()['_cleaner'] = lambda: None                 # the tree of 5.2.6: tools/clean.py is not beside this tool
            rem, kept, msg = prune(d, keep_n=0)
            refused = rem == [] and kept == ['003', '004', '005'] and msg.startswith('refused') and 'clean_keep.txt' in msg and held() == after
            os.remove(os.path.join(d, 'clean_keep.txt'))
            was = open(os.path.join(d, 'out', 'takes.jsonl'), 'rb').read()
            rem, kept, msg = prune(d, keep_n=1)
            as_before = (rem == ['003', '004'] and kept == ['005'] and msg == 'pruned 2 take(s), kept 1' and all(p.startswith('.history/takes/005/') for p in held())
                         and open(os.path.join(d, 'out', 'takes.jsonl'), 'rb').read() == was and len(logged()) == n_log)
        finally:
            globals()['_cleaner'] = real
        t(refused, 'a project with a clean_keep.txt and no tools/clean.py beside this tool is refused: nothing can read the keep list, and no take is deleted')
        t(as_before, 'with neither that file nor that tool the command does what it did on 5.2.6: the takes go, and neither the ledger nor a log is written')
    else:
        print('  note  tools/clean.py is not beside this tool: the keep list, the mark in the ledger and the deletion log were not exercised')
    shutil.rmtree(d, ignore_errors=True)
    # ---- v5.3: whether the scene drew the Draft mark, on record with the picture the film was made from
    e = tempfile.mkdtemp(prefix='takes_mark_')
    os.makedirs(os.path.join(e, 'scenes')); os.makedirs(os.path.join(e, 'out'))
    seg, seg_ja, v1, v2 = 'out/seg_film.mp4', 'out/seg_film_ja.mp4', 'out/Acme_Film_DRAFT_v1.mp4', 'out/Acme_Film_DRAFT_v2.mp4'

    def picture(rel, n):
        with open(os.path.join(e, rel), 'wb') as fh:
            fh.write(b'\x00' * n)

    def reuse(film):                                         # what build_film.py --skip-render does: the take keeps the value of the picture it reuses
        value, _ = picture_mark(e, seg)
        return record(e, 5, 900, 3, film=film, draft_mark=value, picture=seg)
    t(film_mark(e, v1) == (None, None) and picture_mark(e, seg) == (None, None), 'no ledger: nothing is known about any film or picture')
    picture(seg, 100)
    m1 = record(e, 60, 900, 3, film=v1, draft_mark=True, picture=seg)
    t(m1['draft_mark'] is True and m1['picture'] == {'file': seg, 'bytes': 100} and list(m1)[-1] == 'gates' and film_mark(e, v1) == (True, m1)
      and film_mark(e, os.path.join(e, 'out', 'Acme_Film_DRAFT_v1.mp4'))[0] is True and film_mark(e, 'out/Other.mp4') == (None, None),
      'a render under a draft status: the take says the mark was drawn and names the picture with its size; a film no take names has no record')
    m2 = reuse(v1)
    picture(seg_ja, 80)
    m3 = record(e, 50, 900, 3, film='out/film_ja.mp4', draft_mark=False, picture=seg_ja)       # another picture of the project, rendered once the film was approved
    m4 = reuse(v2)                                           # the next draft name, built on the picture of the first
    t(m2['draft_mark'] is True and m4['draft_mark'] is True and film_mark(e, v2) == (True, m4) and film_mark(e, 'out/film_ja.mp4') == (False, m3)
      and picture_mark(e, seg) == (True, m4), 'a build that renders nothing keeps the value of the picture it reuses, under a new film name too; a take of another picture is passed over')
    picture(seg, 120)
    m5 = record(e, 60, 900, 3, film=v2, draft_mark=False, picture=seg)
    t(film_mark(e, v2) == (False, m5) and film_mark(e, v1) == (True, m2) and picture_mark(e, seg) == (False, m5) and reuse(v2)['draft_mark'] is False,
      'a new render under an approved status: the newest take of the film says no mark, and a later build without a render keeps that')
    picture(seg, 130)
    gone = picture_mark(e, 'out/seg_gone.mp4')
    m7 = reuse(v2)
    t(picture_mark(e, seg)[0] is None and gone == (None, None) and 'draft_mark' not in m7 and m7['picture'] == {'file': seg, 'bytes': 130} and film_mark(e, v2) == (None, m7),
      'a picture that no longer has the recorded size was rendered outside the build: the take says nothing about the mark, and the film it built has no record '
      '(the last take that said something said no mark)')
    m8 = reuse(v1)                                           # the first film built again on that unknown picture
    t('draft_mark' not in m8 and film_mark(e, v1) == (True, m2), 'a take that says nothing does not clear a mark that an earlier take of the same film recorded')
    json.dump({'gates': [{'name': 'a', 'ok': True}]}, open(os.path.join(e, 'out', 'qa_report.json'), 'w'))
    a7 = annotate(e)
    lines = open(os.path.join(e, 'out', 'takes.jsonl'), 'rb').read()
    with open(os.path.join(e, 'out', 'takes.jsonl'), 'wb') as fh:      # the ledger after an editor saved it: a byte order mark, CRLF, lines that are no take
        fh.write(b'\xef\xbb\xbf' + lines.replace(b'\n', b'\r\n') + b'[1, 2]\r\nnot a record\r\n')
    t(a7['gates']['pass'] == 1 and a7['picture'] == m7['picture'] and [r.get('draft_mark') for r in _ledger(e)] == [True, True, False, True, False, False, None, None]
      and film_mark(e, v1)[0] is True and film_mark(e, v2)[0] is None, 'annotate keeps the new keys; a byte order mark and lines that are no record hide no take from the two readers')
    shutil.rmtree(e, ignore_errors=True)
    # ---- v5.3: the render receipt beside the picture, written the moment a render ends
    g = tempfile.mkdtemp(prefix='takes_receipt_')
    os.makedirs(os.path.join(g, 'scenes')); os.makedirs(os.path.join(g, 'out'))
    receipt_path = os.path.join(g, 'out', 'seg_film.render.json')

    def render(n, mark, when='2026-01-02T10:00:00'):        # what build_film.py does when a render ends: the picture is there, the receipt says what it carries
        with open(os.path.join(g, seg), 'wb') as fh:
            fh.write(b'\x00' * n)
        return render_receipt(g, seg, mark, when=when)

    def finish(film):                                        # a build with --skip-render: its take keeps the value of the picture it reuses
        value, _ = picture_mark(g, seg)
        return record(g, 5, 900, 3, film=film, draft_mark=value, picture=seg)
    r1 = render(100, True)
    t(r1 == {'picture': {'file': seg, 'bytes': 100}, 'draft_mark': True, 'when': '2026-01-02T10:00:00', 'after_take': 0}
      and json.load(open(receipt_path, encoding='utf-8')) == r1 and picture_mark(g, seg) == (True, r1) and film_mark(g, v1) == (None, None)
      and film_mark(g, v1, seg) == (True, r1) and film_mark(g, v1, 'out/seg_other.mp4') == (None, None),
      'a render whose build stops before the take: the receipt beside the picture says the mark was drawn, and a film no take names is answered from the picture it is made from')
    f1 = finish(v1)
    t(f1['draft_mark'] is True and film_mark(g, v1) == (True, f1) and picture_mark(g, seg) == (True, f1),
      'the build that finishes that film without a render keeps the mark of the receipt; from then on the take is the record')
    r2 = render(100, False, when='2026-01-02T11:00:00')      # rendered again once the film was approved; the file happens to have the size it had
    held = film_mark(g, v1, seg)
    f2 = finish(v1)
    t(r2['after_take'] == 1 and held == (True, f1) and picture_mark(g, seg)[0] is False and f2['draft_mark'] is False and film_mark(g, v1, seg) == (False, f2),
      'a receipt is newer than any take of its picture: a build without a render keeps what it says, also when the file has the size the older take '
      'recorded. A receipt alone never clears a mark a take recorded: the take of the finished build does')
    r3 = render(140, True, when='2026-01-02T12:00:00')       # rendered once more with the mark, and that build stops before its take
    t(r3['after_take'] == 2 and film_mark(g, v1) == (False, f2) and film_mark(g, v1, seg) == (True, r3) and film_mark(g, v2, seg) == (True, r3),
      'the picture was rendered again, with the mark, after the take that said no mark: asked with its picture, the film has the mark on record, '
      'and so has a film that no take names yet')
    f3 = finish(v1)
    with open(os.path.join(g, seg), 'wb') as fh:             # a picture rendered outside the build: no receipt and no take fits it
        fh.write(b'\x00' * 150)
    unknown = picture_mark(g, seg)
    with open(receipt_path, 'w', encoding='utf-8') as fh:
        fh.write('not a receipt')
    t(f3['draft_mark'] is True and unknown == (None, f3) and picture_mark(g, seg) == (None, f3) and film_mark(g, v2, seg) == (None, None)
      and 'draft_mark' not in finish(v2), 'a receipt that does not fit the file, or cannot be read, says nothing: the take of that build records nothing about the mark')
    shutil.rmtree(g, ignore_errors=True)
    print('takes selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selftest' in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog='takes.py', description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=['list', 'time', 'annotate', 'keep', 'prune'])
    ap.add_argument('--project', default=os.getcwd()); ap.add_argument('--after-lock', action='store_true'); ap.add_argument('--keep', type=int, default=1)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    P = os.path.abspath(a.project)
    T = read(P)
    if a.cmd == 'list':
        print(table(T) if T else 'no takes yet (out/takes.jsonl is written by build_film.py)'); return 0
    if a.cmd == 'time':
        c = cost(T)
        if not c:
            print('no takes yet'); return 0
        print(json.dumps(c) if a.json else '%d takes — last %.1f s, median %.1f s, total %.1f s (%.1f min); %.1f frames per wall second' % (c['takes'], c['last_s'], c['median_s'], c['total_s'], c['total_s'] / 60, c['fps_wall'] or 0)); return 0
    if a.cmd == 'annotate':
        r = annotate(P); print('take %d gates: %s' % (r['take'], r['gates']) if r else 'nothing to annotate (no takes or no out/qa_report.json)'); return 0
    if a.cmd == 'keep':
        k = keep(P); print('kept → %s' % k if k else 'no take to keep'); return 0
    if a.cmd == 'prune':
        if not a.after_lock:
            print('prune needs --after-lock (takes are kept until the review is signed off)', file=sys.stderr); return 2
        rem, kept, msg = prune(P, True, a.keep); print(msg); return 1 if 'refused' in msg else 0


if __name__ == '__main__':
    sys.exit(main())
