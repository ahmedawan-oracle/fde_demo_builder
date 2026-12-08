# -*- coding: utf-8 -*-
"""camera_policy_gate.py - the camera policy of a film, read from the camera samples the build writes.  (qa_film.py plug-in)

film.json "product_camera":
    "locked"           every footage shot is the whole recorded screen at scale 1; markers and the page's own scroll lead the eye
    "establish-push"   a shot may open on the whole screen and push in, inside the zoom-pump rules
    (absent)           a film made before the key existed: both rows pass with 'not configured - skipped'

Inputs: out/camera_curves.json and out/camera_report.json, written by `node scenes/lib/camera.js --curves ...` in the
build's preflight. They are rebuilt here when they are missing, were written under another policy, or are older than
anything the camera CLI reads (shots.js, the timing data, broll/clips.js, the two libs, film.json, clips.json,
out/timeline.json). A configured policy with no samples and no way to rebuild them FAILS.

Gates (GATE_NAMES):
  camera locked   locked film: on every sample of every footage shot the scale is within 1 +/- 0.003 and the picture is
                  shifted by less than 0.5 px; no shot is staged or carries an entry accent; no clip is itself a part
                  of the screen drawn larger than it was recorded (a still or seq cut to a narrower crop, a page
                  without its chrome; camera footage that clips.json marks "broll": true may be cropped). A shot with
                  allow_push: '<reason>' (a sentence: at least 8 characters, with a letter) is exempt and is listed;
                  more than two FAIL. The camera samples do not carry seam offsets, so the seam ledger of
                  out/timeline.json is read beside them: a seam that scales or moves the footage layer through a cut
                  FAILS the row (cut-the-curve, zoom-through, inverse zoom-through, combined, rack-focus or waterfall
                  with the footage layer on either side; a shader that scales or moves the picture, with its window
                  over a footage shot: crossWarp, slitScan, chromaSplit, warpDissolve, or a scene's own shader named
                  for a whip or a zoom). A locked film joins product shots with a cut inside a run or a dissolve: a
                  plain cut between two product surfaces (two shots that share neither a `run` id nor a clip, with no
                  dissolve row on their join) is a `warn:`; camera footage and `seam: true` hand-offs are left alone.
                  On an establish-push film the row passes with a note.
  camera runs     what the camera lint of the same node run found: one establish plus at most one move per shot, no
                  scale reversal inside a shot, no move on a shot under 3 s, only the first shot of a run establishes,
                  no scroll still running at a cut. Every shot of an establish-push film; the allowed pushes of a
                  locked one.

qa.json (optional): "camera_policy": {"scale_tol": 0.003, "shift_px": 0.5, "max_allowed": 2}
    These numbers are the gate's. The lint that runs before the render keeps its own (CAM.POLICY in lib/camera.js), so
    the block can make the gate stricter than the lint; a looser value does not get a film past the lint.

For qa_film.py's `no long freeze` (references/product-camera.md):
  freeze_policy(cfg, qa, project, timeline) -> {'max_hold', 'product_hold', 'product': [(t0, t1)], 'life': [(t0, t1)]}
      locked film: inside a product shot a held screen may stand for 6.5 s (qa.json max_hold still wins), and a
      highlight drawing or leaving, a scroll step or a narration line starting counts as life. A highlight or a
      scroll step is life only while its own shot is on screen. Outside product shots, and on any other film:
      qa.json max_hold or 5.0 and no life windows, which is the 5.2.6 behaviour.
  frozen_times(still, step, max_hold, life, t0, product, product_hold) -> the times at which a still run reached its limit

    python gates/camera_policy_gate.py --selftest      synthetic projects in a temporary folder; node only, no browser
    python gates/camera_policy_gate.py <project>       exit 0 pass, 1 a row failed, 2 usage
"""
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)
GATE_NAMES = ['camera locked', 'camera runs']
POLICIES = ('locked', 'establish-push')
DEFAULTS = {'scale_tol': 0.003, 'shift_px': 0.5, 'max_allowed': 2, 'reason_min': 8}
PUMP_RULES = ('one move', 'scale reversal', 'short shot move', 'run establish')      # the rule names lib/camera.js CAM.lint writes
SCROLL_RULES = ('scroll across cut', 'scroll plan')
STAGE = (1280.0, 720.0)
LOCKED_HOLD, LEGACY_HOLD, LINE_LIFE = 6.5, 5.0, 0.5
# the seam rule of a locked film: the footage layer by the ids the scene template gives it (lib/seams.js FOOTAGE_SEL), the
# shaders that scale or move the picture they are handed (lib/seams.js SHADER_MOVES: the four programs of lib/shaders.js
# that displace their samples, and a scene's own shader named for a whip or a zoom; lightLeak, flashWhite and iris leave
# every pixel where it was), and how close a ledger cut and a shot boundary are to be one join
FOOTAGE_SEL = re.compile(r'^#(camera|clipWrap|clipImg|pageView|pageDoc|pageImg)(In)?(?![A-Za-z0-9_])')
SHADER_MOVES = re.compile(r'^(whip|zoom|cinematic|crosswarp|slitscan|chromasplit|warpdissolve)', re.I)
JOIN_TOL = 0.05
SKIP = 'not configured - skipped (film.json has no product_camera)'


# ---------------------------------------------------------------- the camera samples
def _paths(ctx):
    P = ctx.get('project') or '.'
    name = (ctx.get('cfg') or {}).get('name', 'film')
    return {'P': P, 'cam': os.path.join(P, 'scenes', 'lib', 'camera.js'), 'cur': os.path.join(P, 'out', 'camera_curves.json'),
            'rep': os.path.join(P, 'out', 'camera_report.json'), 'shots': ctx.get('shots_js') or os.path.join(P, 'scenes', 'shots.js'),
            'timing': os.path.join(P, 'scenes', 'timing_%s_data.js' % name), 'clips': os.path.join(P, 'broll', 'clips.js'),
            'film': os.path.join(P, 'film.json')}


def _read(p):
    try:
        with open(p['cur'], encoding='utf-8') as f:
            cur = json.load(f)
        with open(p['rep'], encoding='utf-8') as f:
            rep = json.load(f)
        return cur, rep
    except (OSError, ValueError):
        return None, None


def _node_error(stderr, stdout):
    """The line of a failed node run that says what went wrong: the error itself (`SyntaxError: ...`), not the stack."""
    lines = [l.strip() for l in (stderr or '').splitlines() if l.strip()]
    err = next((l for l in lines if re.match(r'^\w*Error\b', l)), '')
    loc = next((m.group(0) for m in (re.search(r'[^\\/\s]+\.js:\d+', l) for l in lines if not l.startswith('at ')) if m), '')
    if err:
        return (err + (' (%s)' % loc if loc else ''))[:200]
    rest = lines or [l.strip() for l in (stdout or '').splitlines() if l.strip()]
    return (rest[-1] if rest else 'no output')[:200]


def load_camera(ctx, policy):
    """(curves, report, note). curves is None when the samples are missing and cannot be rebuilt; note says why.
    The two files are rebuilt with node when missing, stale or written under another policy (the same command the
    build's preflight runs, with the policy passed explicitly). Stale means older than anything the camera CLI reads:
    the edit, the timing, the clip geometry, the two libs, film.json, clips.json and the seam windows of the timeline."""
    p = _paths(ctx)
    cur, rep = _read(p)
    also = [p['clips'], os.path.join(os.path.dirname(p['cam']), 'footage.js'), os.path.join(p['P'], 'clips.json'), os.path.join(p['P'], 'out', 'timeline.json')]
    deps = [f for f in [p['shots'], p['timing'], p['cam'], p['film']] + also if os.path.exists(f)]
    fresh = cur is not None and (not deps or min(os.path.getmtime(p['cur']), os.path.getmtime(p['rep'])) >= max(os.path.getmtime(f) for f in deps))
    same = cur is not None and cur.get('policy') == policy and ((rep or {}).get('policy') or {}).get('name') == policy
    if fresh and same:
        return cur, rep, ''
    if not all(os.path.exists(p[k]) for k in ('cam', 'timing', 'shots')):
        if same:
            return cur, rep, 'warn: the camera samples may be older than the edit and cannot be rebuilt here'
        why = 'is missing' if cur is None else 'was written under another policy'
        return None, None, 'out/camera_curves.json %s and cannot be rebuilt (needs scenes/lib/camera.js, %s and scenes/shots.js)' % (
            why, os.path.relpath(p['timing'], p['P']).replace('\\', '/'))
    try:
        r = subprocess.run(['node', p['cam'], '--curves', p['timing'], p['shots'], p['clips'], '--out', os.path.join(p['P'], 'out'), '--policy', policy],
                           cwd=p['P'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, None, 'node scenes/lib/camera.js --curves could not run (%s)' % type(e).__name__
    # the CLI names the two files on its last line once it has written them; a run that died before that left the old
    # files in place, and they are not its result
    wrote = 'camera_curves.json' in (r.stdout or '')
    cur, rep = _read(p) if wrote else (None, None)
    if cur is None:
        return None, None, 'scenes/lib/camera.js --curves wrote no samples: %s' % _node_error(r.stderr, r.stdout)
    if cur.get('policy') != policy:
        return None, None, 'scenes/lib/camera.js --curves wrote samples without the camera policy: the project has the 5.2 lib (copy lib/camera.js and lib/footage.js of v5.3 into scenes/lib)'
    return cur, rep, 'rebuilt'


# ---------------------------------------------------------------- camera locked
def _worst(samples):
    """(largest |scale - 1|, its time, largest shift in stage px, its time, samples that are not numbers) over a
    shot's samples. A sample that is not a number is a pose the scene cannot draw; it is counted, never passed over."""
    ds = dd = 0.0
    ts = td = None
    broken = 0
    for s in samples:
        try:
            sc, cx, cy = float(s['s']), float(s['cx']), float(s['cy'])
        except (KeyError, TypeError, ValueError):
            broken += 1
            continue
        if not (math.isfinite(sc) and math.isfinite(cx) and math.isfinite(cy)):
            broken += 1
            continue
        a = abs(sc - 1.0)
        b = math.hypot(cx - STAGE[0] / 2, cy - STAGE[1] / 2) * sc
        if a > ds:
            ds, ts = a, s.get('t')
        if b > dd:
            dd, td = b, s.get('t')
    return ds, ts, dd, td, broken


def reason_of(value, min_len=8):
    """allow_push as a reason: a string of at least min_len characters that holds a letter, else '' (CAM.lint's rule)."""
    s = value.strip() if isinstance(value, str) else ''
    return s if len(s) >= min_len and any(ch.isalpha() for ch in s) else ''


def check_locked(curves, K=None):
    """(ok, detail) for a locked film."""
    K = K or DEFAULTS
    bad, allowed, n, wide, far = [], [], 0, 0.0, 0.0
    for sh in (curves or {}).get('shots') or []:
        if not isinstance(sh, dict):
            continue
        name = sh.get('shot', '?')
        reason = reason_of(sh.get('allow_push'), K['reason_min'])
        if sh.get('staged'):
            bad.append('%s is staged (a window on a wallpaper)' % name)
        if sh.get('enter'):
            bad.append('%s enters with a %s accent' % (name, sh['enter']))
        if reason:
            allowed.append((name, reason))
            continue
        if sh.get('allow_push') not in (None, ''):
            bad.append('%s: allow_push must say why, in words' % name)
        n += 1
        shown = sh.get('shown')
        if isinstance(shown, (int, float)) and not sh.get('broll') and shown > 1.0 + K['scale_tol'] + 1e-9:
            bad.append('%s shows a part of the screen x%.3f the size it was recorded at (clip %s is a crop, or a page without its chrome)' % (name, shown, sh.get('clip')))
        ds, ts, dd, td, broken = _worst(sh.get('samples') or [])
        wide, far = max(wide, ds), max(far, dd)
        if broken:
            bad.append('%s has %d camera sample(s) that are not numbers' % (name, broken))
        if ds > K['scale_tol'] + 1e-9:
            bad.append('%s reaches x%.3f at %.2f s' % (name, 1.0 + ds if ts is None else _scale_at(sh, ts), ts or 0.0))
        elif dd >= K['shift_px']:
            bad.append('%s is shifted %.1f px at %.2f s' % (name, dd, td or 0.0))
    if len(allowed) > K['max_allowed']:
        bad.append('%d shots carry allow_push (at most %d per film): %s' % (len(allowed), K['max_allowed'], ', '.join(a[0] for a in allowed)))
    listed = ('; %d allowed push: %s' % (len(allowed), '; '.join('%s "%s"' % a for a in allowed))) if allowed else ''
    if bad:
        return False, ('; '.join(bad))[:340] + listed[:120]
    if not n and not allowed:
        return True, 'no footage shots'
    return True, ('%d footage shot(s) at scale 1 (largest deviation %.4f, shift %.2f px)' % (n, wide, far) + listed)[:400]


def _scale_at(sh, t):
    for s in sh.get('samples') or []:
        if isinstance(s, dict) and s.get('t') == t:
            return float(s['s'])
    return 1.0


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def seam_kind(row):
    """dissolve | plain | gl | cut | another type: what a ledger row is, the way lib/seams.js reads it (a row may name the
    two joins of v5.3 by type or by technique alone)."""
    t, q = row.get('type'), row.get('technique')
    if t == 'dissolve' or (q == 'dissolve' and t in (None, 'cut')):
        return 'dissolve'
    if t == 'plain' or (q == 'cut' and t in (None, 'cut')):
        return 'plain'
    return t or 'cut'


def seam_moves(timeline):
    """Seams of the build's ledger (out/timeline.json) that scale or move the footage layer through a cut, as a list of
    sentences: a vector seam (cut-the-curve, zoom-through, inverse zoom-through, combined, rack-focus, waterfall) whose
    exit or entry is the footage layer, and a shader that scales or moves the picture (SHADER_MOVES) whose window lies
    over a footage shot. A dissolve, a plain cut, a seam between two cards and a shader that only adds light or masks
    the picture (lightLeak, flashWhite, iris) are not in the list."""
    tl = timeline if isinstance(timeline, dict) else {}
    shots = [(float(s['t0']), float(s['t1']) if _num(s.get('t1')) else float('inf'), str(s.get('clip')))
             for s in tl.get('shots') or [] if isinstance(s, dict) and _num(s.get('t0'))]
    out = []
    for w in tl.get('seams') or []:
        if not isinstance(w, dict):
            continue
        kind, tech = seam_kind(w), str(w.get('technique') or '')
        if kind == 'cut':
            hit = [str(v['selector']) for v in (w.get('exit'), w.get('entry')) if isinstance(v, dict) and FOOTAGE_SEL.match(str(v.get('selector') or ''))]
            if hit:
                out.append('%s (%s on %s)' % (w.get('id'), tech or 'cut-the-curve', ', '.join(hit)))
        elif kind == 'gl' and SHADER_MOVES.match(tech) and _num(w.get('cut')):
            c, d, s = float(w['cut']), w.get('dur', 0.3), w.get('split', 0.5)
            d, s = (float(d) if _num(d) else 0.3), (float(s) if _num(s) else 0.5)
            t0 = float(w['t0']) if _num(w.get('t0')) else c - d * s
            t1 = float(w['t1']) if _num(w.get('t1')) else c + d * (1 - s)
            over = [clip for a, b, clip in shots if a < t1 and b > t0]
            if over:
                out.append('%s (%s shader over %s)' % (w.get('id'), tech, ', '.join(over)))
    return out


def surface_cuts(curves, timeline):
    """Direct joins between two product shots that change the surface on a plain cut, as 'shot -> shot': two footage shots
    that meet (within 0.05 s), are not camera footage, do not belong to one run (the same `run` id, or with no id the same
    clip), are not a seamless hand-off (`seam: true` on the incoming shot), and whose join the ledger either does not list
    or lists as a plain cut. A join the ledger gives a dissolve, or any other seam, is not in the list."""
    shots = sorted([s for s in (curves or {}).get('shots') or [] if isinstance(s, dict) and _num(s.get('t0')) and _num(s.get('t1'))], key=lambda s: s['t0'])
    rows = [w for w in ((timeline if isinstance(timeline, dict) else {}).get('seams') or []) if isinstance(w, dict) and _num(w.get('cut'))]
    surface = lambda s: ('run', str(s['run'])) if s.get('run') is not None else ('clip', str(s.get('clip')))
    out = []
    for a, b in zip(shots, shots[1:]):
        if abs(float(b['t0']) - float(a['t1'])) > JOIN_TOL + 1e-9 or a.get('broll') or b.get('broll') or b.get('seam') or surface(a) == surface(b):
            continue
        row = next((w for w in rows if abs(float(w['cut']) - float(b['t0'])) <= JOIN_TOL + 1e-9), None)
        if row is None or seam_kind(row) == 'plain':
            out.append('%s -> %s' % (a.get('shot'), b.get('shot')))
    return out


# ---------------------------------------------------------------- camera runs
def check_runs(report, policy):
    """(ok, detail): the zoom-pump and scroll findings of the camera lint."""
    lint = (report or {}).get('lint') or {}
    if lint.get('policy') != policy:
        return False, 'out/camera_report.json carries no lint for the %s policy (run node scenes/lib/camera.js --curves again)' % policy
    items = [x for x in lint.get('items') or [] if x.get('level') == 'FAIL' and x.get('rule') in PUMP_RULES + SCROLL_RULES]
    if items:
        return False, ('; '.join('%s %s: %s' % (x.get('shot'), x.get('rule'), x.get('detail')) for x in items))[:400]
    pol = report.get('policy') or {}
    n, runs, allowed = len(report.get('ladders') or []), len(pol.get('runs') or []), len(pol.get('allowed') or [])
    if policy == 'locked':
        return True, ('locked film: %d allowed push(es) inside the zoom-pump rules' % allowed) if allowed else 'locked film: no camera move to check'
    return True, '%d shot(s): one establish plus at most one move, no reversal, no move under 3 s; %s' % (
        n, ('%d run(s) of several shots, each opened once' % runs) if runs else 'no run of several shots')


# ---------------------------------------------------------------- the freeze policy (for qa_film.py `no long freeze`)
def freeze_policy(cfg, qa=None, project=None, timeline=None):
    """What qa_film.py's `no long freeze` needs, as a dict:
        max_hold      the limit outside product shots, and everywhere on a film that is not locked: qa.json max_hold or 5.0
        product_hold  the limit inside a product shot of a locked film: qa.json max_hold when it is set, else 6.5
        product       [(t0, t1)] the product shots of a locked film (out/camera_curves.json; camera footage is left out)
        life          [(t0, t1)] inside those shots: a highlight drawing or leaving, a scroll step, a narration line starting
    A film that is not locked, or a locked one with no camera samples, gets no product windows and no life windows:
    frozen_times() is then the 5.2.6 loop. A held card of a locked film is judged as before as well."""
    qa = qa or {}
    locked = (cfg or {}).get('product_camera') == 'locked'
    legacy = float(qa.get('max_hold', LEGACY_HOLD))
    out = {'max_hold': legacy, 'product_hold': float(qa.get('max_hold', LOCKED_HOLD)) if locked else legacy, 'product': [], 'life': []}
    if not locked:
        return out
    try:
        with open(os.path.join(project or '.', 'out', 'camera_curves.json'), encoding='utf-8') as f:
            shots = json.load(f).get('shots') or []
    except (OSError, ValueError, AttributeError):
        shots = []
    product, life = [], []
    for sh in shots:
        try:
            a, b = float(sh['t0']), float(sh['t1'])
        except (KeyError, TypeError, ValueError):
            continue
        if sh.get('broll'):
            continue
        product.append((a, b))
        W = sh.get('windows') or {}
        for k in ('hl', 'scroll'):
            # a window is life where its own shot is on screen: the part of it outside the shot shows nothing there
            for w in W.get(k) or []:
                if isinstance(w, (list, tuple)) and len(w) >= 2 and float(w[1]) > a and float(w[0]) < b:
                    life.append((max(a, float(w[0])), min(b, float(w[1]))))
    for p in (timeline or {}).get('phases') or []:
        if isinstance(p, dict) and isinstance(p.get('start'), (int, float)) and any(a <= p['start'] < b for a, b in product):
            life.append((float(p['start']), float(p['start']) + LINE_LIFE))
    out['product'], out['life'] = sorted(product), sorted(life)
    return out


def frozen_times(still, step, max_hold, life=(), t0=1.0, product=(), product_hold=None):
    """The freeze run of qa_film.py on sampled stillness. still[i] is True when the picture did not change between
    t0 + i*step and t0 + (i+1)*step. Inside a product window (the middle of the interval lies in one) the limit is
    product_hold and an interval that overlaps a life window restarts the run; everywhere else the limit is max_hold
    and nothing restarts it. Returns the sample times at which the run had reached its limit. With no product
    windows this is exactly the 5.2.6 loop."""
    run, out = 0.0, []
    for i, s in enumerate(still):
        a, b = t0 + i * step, t0 + (i + 1) * step
        on_product = product_hold is not None and any(p0 <= (a + b) / 2.0 < p1 for p0, p1 in product)
        alive = on_product and any(w0 <= b and w1 >= a for w0, w1 in life)
        run = run + step if (s and not alive) else 0.0
        if run >= (product_hold if on_product else max_hold):
            out.append(round(b, 1))
    return out


# ---------------------------------------------------------------- the gate
def run(ctx):
    cfg, qa = ctx.get('cfg') or {}, ctx.get('qa') or {}
    policy = cfg.get('product_camera')
    if policy is None:
        return [(n, True, SKIP) for n in GATE_NAMES]
    if policy not in POLICIES:
        return [(n, False, 'film.json product_camera is %r (locked | establish-push)' % (policy,)) for n in GATE_NAMES]
    K = dict(DEFAULTS)
    blk = qa.get('camera_policy')
    if blk is not None:
        wrong = 'is not an object' if not isinstance(blk, dict) else ', '.join(
            '%s is not a number' % k for k, v in sorted(blk.items()) if k in DEFAULTS and (isinstance(v, bool) or not isinstance(v, (int, float))))
        if wrong:
            return [(n, False, 'qa.json camera_policy: %s' % wrong) for n in GATE_NAMES]
        K.update({k: v for k, v in blk.items() if k in DEFAULTS})
    curves, report, note = load_camera(ctx, policy)
    if curves is None:
        return [(n, False, note) for n in GATE_NAMES]
    tail = ('; ' + note) if note.startswith('warn:') else ''
    try:
        if policy == 'locked':
            ok, detail = check_locked(curves, K)
            moves = seam_moves(ctx.get('timeline'))
            if moves:                                                   # the camera is not locked while a seam moves the screen
                head = '%d seam(s) scale or move the product screen through a cut: %s (on a locked film a footage join is a cut inside a run or a dissolve)' % (
                    len(moves), '; '.join(moves)[:200])
                ok, detail = False, head if ok else (head + '; ' + detail)[:520]
            hard = surface_cuts(curves, ctx.get('timeline'))
            if hard:
                detail += '; warn: %d plain cut(s) between two product surfaces (%s): a locked film joins a change of surface with a dissolve (seams.json type "dissolve")' % (
                    len(hard), ', '.join(hard)[:120])
            res = [('camera locked', ok, detail + tail)]
        else:
            res = [('camera locked', True, 'establish-push film: the locked camera is not asked for' + tail)]
        ok, detail = check_runs(report, policy)
        res.append(('camera runs', ok, detail + tail))
    except (AttributeError, KeyError, TypeError, ValueError) as e:      # a camera file that is not in the shape the CLI writes
        return [(n, False, 'out/camera_curves.json or out/camera_report.json is not in the shape the camera CLI writes (%s: %s)' % (type(e).__name__, str(e)[:80])) for n in GATE_NAMES]
    return res


# ---------------------------------------------------------------- selftest
# A fictional edit ("Acme Console"). LEGACY is an edit as 5.2.6 films wrote it; its two output files were hashed with the
# 5.2.6 lib/camera.js + lib/footage.js, so the selftest proves a film with no product_camera key still gets them byte for byte.
LEGACY_SHA = {'camera_curves.json': 'e2b1e6152e0aec88d3d2a29e3d28bc1123cd476410fa28a8278f122d9e8bc919',
              'camera_report.json': 'b1522285e1b5f1ee342472b2bd876dba983cae71f960f93697c0869dc44e3ad7'}
_TIMING = """module.exports = { PHASES: { total: 30.0, phases: [ { name: 'nb', start: 4.0, dur: 9.6 }, { name: 'ask', start: 14.0, dur: 5.6 }, { name: 'answer', start: 20.0, dur: 9.5 } ] },
  WORDS: { nb: [ { w: 'The', t: 0.2 }, { w: 'notebook', t: 0.5 }, { w: 'filters', t: 2.3 }, { w: 'counts', t: 5.2 }, { w: 'region', t: 7.2 }, { w: 'Three', t: 8.0 } ],
           ask: [ { w: 'Ask', t: 0.1 }, { w: 'question', t: 1.4 } ],
           answer: [ { w: 'The', t: 0.2 }, { w: 'answer', t: 0.6 }, { w: 'back', t: 3.1 } ] } };
"""
_CLIPS = """window.CLIPS = { nb: { kind: 'page', frames: 1, fps: 30, w: 1400, h: 2420, band: [480, 150, 1400, 900], offsets: [0, 760, 1520], bg: '#fff', chrome: 3 },
  q: { kind: 'still', frames: 1, fps: 30, w: 1920, h: 1080, crop: [0, 0, 1920, 1080] },
  send: { kind: 'seq', frames: 52, fps: 30, dur: 1.733, w: 1920, h: 1080, crop: [0, 0, 1920, 1080], t0: 15.05 },
  answer: { kind: 'still', frames: 1, fps: 30, w: 1920, h: 1080, crop: [0, 0, 1920, 1080] } };
"""
_SHOTS_LEGACY = """(function (root) {
  const T = root.TX, P = T.P, wt = T.wt;
  root.FILM = { openEnd: 4.0, close: 29.5 };
  const VIEW = { nb: [480, 150, 1400], q: [0, 0, 1920], send: [0, 0, 1920], answer: [0, 0, 1920] };
  root.SHOTS = root.FOOT.fullscreen([
    { t0: 4.0, t1: P.ask, clip: 'nb', seam: true, staged: true, y0: 0, s0: 0.875, c0: [640, 360], establish: { hold: 0.9, dur: 1.2 },
      scroll: [ { t0: wt('nb', 'filters') - 0.3, dur: 1.1, y: 760 }, { t0: wt('nb', 'counts') - 0.3, dur: 1.1, y: 1380 } ],
      moves: [ { t0: wt('nb', 'region') - 0.2, dur: 1.0, s: 1.15, c: [600, 330], ease: 'io' } ] },
    { t0: P.ask, t1: P.answer, clip: 'q', s0: 1.0, c0: [640, 360], moves: [ { t0: P.ask + 0.5, dur: 1.0, s: 1.15, c: [720, 400], ease: 'out' } ] },
    { t0: P.answer, t1: P.answer + 2.2, clip: 'send', play: { at: P.answer + 0.45 }, s0: 1.15, c0: [720, 400], seam: true,
      moves: [ { t0: P.answer + 0.5, dur: 0.8, s: 1.0, c: [640, 360], ease: 'io', abs: true } ] },
    { t0: P.answer + 2.2, t1: 29.5, clip: 'answer', s0: 1.0, c0: [640, 360], seam: true }
  ], VIEW);
  root.HL = { nb: [ { id: 'late', kind: 'box', r: [16, 1612, 520, 30], cue: ['nb', 'Three'], dt: 0 } ] };
})(typeof window !== 'undefined' ? window : globalThis);
"""
# the same beats on a locked camera: the whole screen, two markers, the page's own scroll from the marker anchors
_SHOTS_LOCKED = """(function (root) {
  const T = root.TX, P = T.P, FOOT = root.FOOT;
  root.FILM = { openEnd: 4.0, close: 29.5 };
  const HL = { nb: [ { id: 'flt', kind: 'mark', r: [16, 1030, 400, 26], cue: ['nb', 'filters'], until: ['nb', 'counts'] },
                     { id: 'late', kind: 'mark', r: [16, 1650, 520, 30], cue: ['nb', 'Three'] } ],
               answer: [ { id: 'fig', kind: 'box', r: [540, 452, 52, 63], cue: ['answer', 'back'] } ] };
  root.SHOTS = [
    FOOT.withScroll({ t0: 4.0, t1: P.ask, clip: 'nb', y0: 0 }, [ { hl: 'flt' }, { hl: 'late' } ], { HL: HL }),
    /*Q*/{ t0: P.ask, t1: P.answer, clip: 'q' },
    { t0: P.answer, t1: P.answer + 2.2, clip: 'send', play: { at: P.answer + 0.45 }, seam: true },
    { t0: P.answer + 2.2, t1: 29.5, clip: 'answer', seam: true }
  ];
  root.HL = HL;
})(typeof window !== 'undefined' ? window : globalThis);
"""
_Q_PUSH = "{ t0: P.ask, t1: P.answer, clip: 'q', moves: [ { t0: P.ask + 0.5, dur: 1.0, s: 1.15, c: [720, 400], ease: 'out' } ] },"
_Q_ALLOWED = "{ t0: P.ask, t1: P.answer, clip: 'q', allow_push: 'the owner asked to see the composer closer', moves: [ { t0: P.ask + 0.5, dur: 1.0, s: 1.15, c: [720, 400], ease: 'out' } ] },"
_Q_FLAT = "/*Q*/{ t0: P.ask, t1: P.answer, clip: 'q' },"


def _lib_dir():
    for d in (os.path.join(FILM_DIR, 'lib'), os.path.join(FILM_DIR, 'scenes', 'lib')):
        if os.path.exists(os.path.join(d, 'camera.js')) and os.path.exists(os.path.join(d, 'footage.js')):
            return d
    return None


def _project(root, name, shots, film):
    """a tiny project: scenes/lib (the four libs the camera CLI loads), timing, clips, shots, film.json."""
    d = os.path.join(root, name)
    os.makedirs(os.path.join(d, 'scenes', 'lib'))
    os.makedirs(os.path.join(d, 'broll'))
    for f in ('camera.js', 'footage.js', 'grammar.js', 'timeline.js'):
        shutil.copyfile(os.path.join(_lib_dir(), f), os.path.join(d, 'scenes', 'lib', f))
    for rel, text in (('scenes/timing_film_data.js', _TIMING), ('scenes/shots.js', shots), ('broll/clips.js', _CLIPS)):
        with open(os.path.join(d, rel), 'wb') as f:
            f.write(text.encode('utf-8'))
    if film is not None:
        with open(os.path.join(d, 'film.json'), 'w', encoding='utf-8') as f:
            json.dump(film, f)
    return d


def _ctx(d):
    """The part of qa_film.py's ctx these rows read, from a project folder (the CLI and the selftest)."""
    def load(rel):
        p = os.path.join(d, rel)
        if not os.path.exists(p):
            return {}
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    return {'project': d, 'cfg': load('film.json'), 'qa': load('qa.json'), 'timeline': load(os.path.join('out', 'timeline.json'))}


def _sha(p):
    with open(p, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def selftest():
    import time
    T0 = time.time()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))
        ok = ok and bool(cond)

    # ---- camera locked on samples
    flat = lambda name, **kw: dict({'shot': name, 'samples': [{'t': i / 30.0, 's': 1.0, 'cx': 640.0, 'cy': 360.0} for i in range(60)]}, **kw)

    def moved(name, s=1.0, cx=640.0, cy=360.0, **kw):
        sh = flat(name, **kw)
        sh['samples'][40] = {'t': 40 / 30.0, 's': s, 'cx': cx, 'cy': cy}
        return sh
    o, d = check_locked({'shots': [flat('a@0.00'), flat('b@8.00')]})
    t(o and '2 footage shot(s) at scale 1' in d, 'locked: two whole-screen shots pass (%s)' % d)
    o, d = check_locked({'shots': [flat('a@0.00'), moved('b@8.00', s=1.0025)]})
    t(o and '0.0025' in d, 'locked: a deviation of 0.0025 is inside the 0.003 tolerance (%s)' % d)
    o, d = check_locked({'shots': [flat('a@0.00'), moved('b@8.00', s=1.004)]})
    t(not o and 'b@8.00 reaches x1.004 at 1.33 s' in d and 'a@0.00' not in d, 'locked: scale 1.004 fails and names the shot and the time (%s)' % d)
    o, d = check_locked({'shots': [moved('b@8.00', s=1.002, cx=640.6)]})
    t(not o and 'shifted 0.6 px' in d, 'locked: a 0.6 px shift fails (%s)' % d)
    o, d = check_locked({'shots': [moved('b@8.00', s=1.002, cx=640.4)]})
    t(o, 'locked: a 0.4 px shift passes (%s)' % d)
    o, d = check_locked({'shots': [flat('a@0.00', staged=True), flat('b@8.00', enter='whip')]})
    t(not o and 'a@0.00 is staged' in d and 'b@8.00 enters with a whip accent' in d, 'locked: staging and an entry accent fail (%s)' % d)
    o, d = check_locked({'shots': [flat('a@0.00'), flat('q@8.00', clip='q', shown=1.5, broll=False)]})
    t(not o and 'q@8.00 shows a part of the screen x1.500' in d and 'clip q' in d, 'locked: a clip that is a crop of the screen, drawn x1.5, fails although the camera never moves (%s)' % d)
    o, d = check_locked({'shots': [flat('a@0.00', shown=1.0, broll=False), flat('harbour@8.00', clip='harbour', shown=1.3333, broll=True)]})
    t(o and '2 footage shot(s) at scale 1' in d, 'locked: the whole frame passes, and so does cropped camera footage (%s)' % d)
    o, d = check_locked({'shots': [{'shot': 'a@0.00', 'samples': [{'t': 0.0, 's': None, 'cx': 640.0, 'cy': 360.0}, {'t': 0.1, 's': 1.0}]}]})
    t(not o and 'a@0.00 has 2 camera sample(s) that are not numbers' in d, 'locked: a sample that is not a number fails, it is not passed over (%s)' % d)
    t(check_locked({'shots': None}) == (True, 'no footage shots') and check_locked({}) == (True, 'no footage shots'), 'locked: a curves file with no shots is a film with no footage shots')
    why = 'the owner asked to see the run log'
    o, d = check_locked({'shots': [flat('a@0.00'), moved('b@8.00', s=1.6, allow_push=why), moved('c@16.00', s=2.0, allow_push=why)]})
    t(o and '2 allowed push' in d and 'b@8.00 "%s"' % why in d and '1 footage shot(s)' in d, 'locked: two allowed pushes pass and are listed (%s)' % d[:150])
    o, d = check_locked({'shots': [moved('b@%d.00' % k, s=1.6, allow_push=why) for k in (0, 8, 16)]})
    t(not o and '3 shots carry allow_push (at most 2 per film)' in d, 'locked: a third allowed push fails (%s)' % d[:110])
    o, d = check_locked({'shots': [moved('b@8.00', s=1.6, allow_push='ok')]})
    t(not o and 'allow_push must say why' in d and 'reaches x1.600' in d, 'locked: a reason of two letters exempts nothing (%s)' % d)
    o, d = check_locked({'shots': [moved('b@8.00', s=1.6, allow_push='........')]})
    t(not o and 'allow_push must say why' in d and reason_of('  the owner asked  ') == 'the owner asked' and reason_of('12345678') == '' and reason_of(12345678) == '',
      'locked: eight dots or eight digits are not a reason (%s)' % d[:60])
    o, d = check_locked({'shots': [flat('q@8.00', clip='q', shown=1.5, allow_push=why)]})
    t(o and '1 allowed push' in d, 'locked: allow_push exempts the framing a crop is (%s)' % d[:90])
    o, d = check_locked({'shots': [flat('b@8.00', staged=True, allow_push=why)]})
    t(not o and 'is staged' in d, 'locked: allow_push does not allow staging (%s)' % d[:80])
    t(check_locked({'shots': []}) == (True, 'no footage shots'), 'locked: a film with no footage shots passes with a note')
    # ---- the seam rule: what scales or moves the footage layer, and what does not
    vec = lambda rid, tech, a, b, axis='x', d=-1, **kw: dict({'id': rid, 'cut': 10.0, 't0': 9.66, 't1': 10.42, 'type': 'cut', 'technique': tech,
                                                               'exit': {'selector': a, 'axis': axis, 'dir': d}, 'entry': {'selector': b, 'axis': axis, 'dir': d}}, **kw)
    seams = {'seams': [vec('title->f1', 'zoom-through', '#titleCard', '#camera', 'z', 1), vec('f1->r1', 'cut-the-curve', '#camera', '#r1Card'),
                       vec('r1->r2', 'zoom-through', '#r1Card', '#r2Card', 'z', 1)]}
    t(seam_moves(seams) == ['title->f1 (zoom-through on #camera)', 'f1->r1 (cut-the-curve on #camera)'] and seam_moves({}) == [] and seam_moves(None) == [] and seam_moves({'seams': ['x', None]}) == [],
      'seams: a zoom-through into the footage layer and a slide out of it are found; a zoom between two cards is not (%s)' % seam_moves(seams))
    for tech, axis, d in (('inverse zoom-through', 'z', -1), ('combined', 'x', -1), ('rack-focus', 'x', -1), ('waterfall', 'x', -1)):
        t(seam_moves({'seams': [vec('m', tech, '#aCard', '#camera-in', axis, d)]}) == ['m (%s on #camera-in)' % tech] and seam_moves({'seams': [vec('m', tech, '#aCard', '#bCard', axis, d)]}) == [],
          'seams: %s with the footage layer on one side is found, between two cards it is not' % tech)
    t(seam_moves({'seams': [vec('m', 'cut-the-curve', '#camera', '#camera-in')]}) == ['m (cut-the-curve on #camera, #camera-in)']
      and seam_moves({'seams': [{'id': 'm', 'cut': 10.0, 'exit': {'selector': '#clipWrap', 'axis': 'x', 'dir': -1}, 'entry': {'selector': '#r1Card', 'axis': 'x', 'dir': -1}}]}) == ['m (cut-the-curve on #clipWrap)']
      and seam_moves({'seams': [vec('m', 'cut-the-curve', '#cameraCard', '#clipboardCard')]}) == [],
      "seams: both sides are named once; a row with no technique is a cut-the-curve; the lane's own element counts, a card whose id only starts the same way does not")
    calm = [{'id': 'd1', 'cut': 14.0, 't0': 13.5, 't1': 14.0, 'type': 'dissolve', 'technique': 'dissolve', 'dur': 0.5}, {'id': 'd2', 'cut': 20.0, 'technique': 'dissolve', 'exit': {'selector': '#camera'}, 'entry': {'selector': '#camera-in'}},
            {'id': 'd3', 'cut': 26.0, 'type': 'dissolve', 'technique': 'dissolve', 'exit': {'selector': '#titleCard'}}, {'id': 'p1', 'cut': 30.0, 'type': 'plain', 'technique': 'cut'}, {'id': 'p2', 'cut': 32.0, 'technique': 'cut'},
            {'id': 'mc', 'cut': 4.0, 'type': 'match-cut', 'carrier': {'out': '#titleCard', 'in': '#reveals'}}]
    t(seam_moves({'seams': calm}) == [] and [seam_kind(r) for r in calm] == ['dissolve', 'dissolve', 'dissolve', 'plain', 'plain', 'match-cut'] and seam_kind({'technique': 'cut-the-curve'}) == 'cut' and seam_kind({'type': 'gl', 'technique': 'cut'}) == 'gl',
      'seams: a dissolve (named by type or by technique, with or without the footage layer named), a plain cut and a match-cut row move nothing')
    tls = {'shots': [{'clip': 'nb', 't0': 4.0, 't1': 14.0}, {'clip': 'q', 't0': 14.0, 't1': 20.0}, {'clip': 'answer', 't0': 26.0, 't1': None}]}
    glr = lambda tech, cut, **kw: dict({'id': 'g', 'cut': cut, 'type': 'gl', 'technique': tech, 'dur': 0.4, 'split': 0.5}, **kw)
    t(seam_moves(dict(tls, seams=[glr('whipPan', 14.0)])) == ['g (whipPan shader over nb, q)'] and seam_moves(dict(tls, seams=[glr('zoomBlur', 20.1, t0=19.9, t1=20.3)])) == ['g (zoomBlur shader over q)']
      and seam_moves(dict(tls, seams=[glr('cinematicZoom', 40.0)])) == ['g (cinematicZoom shader over answer)'],
      'seams: a whip or zoom shader whose window lies over a footage shot is found, from its own window or from its dur and split')
    t(seam_moves(dict(tls, seams=[glr('whipPan', 23.0)])) == [] and seam_moves(dict(tls, seams=[glr('lightLeak', 14.0)])) == [] and seam_moves({'seams': [glr('whipPan', 14.0)]}) == [] and seam_moves(dict(tls, seams=[glr('whipPan', 'P.x')])) == [],
      'seams: the same shader between two cards, a shader that neither whips nor zooms, and a film with no footage shots are not')
    for tech in ('crossWarp', 'slitScan', 'chromaSplit', 'warpDissolve'):                  # the programs of lib/shaders.js that displace their samples
        t(seam_moves(dict(tls, seams=[glr(tech, 14.0)])) == ['g (%s shader over nb, q)' % tech] and seam_moves(dict(tls, seams=[glr(tech, 23.0)])) == [],
          'seams: %s moves the picture it is handed: over a footage shot it is found, between two cards it is not' % tech)
    t(all(seam_moves(dict(tls, seams=[glr(tech, 14.0)])) == [] for tech in ('lightLeak', 'flashWhite', 'iris')),
      'seams: lightLeak, flashWhite and iris leave the picture where it is, and are not found over a footage shot')

    # ---- the vocabulary of a locked film: a plain cut inside a run, a dissolve for a change of surface
    cv = lambda name, clip, t0, t1, **kw: dict({'shot': name, 'clip': clip, 't0': t0, 't1': t1, 'seam': False, 'run': None, 'broll': False}, **kw)
    two = lambda a=None, b=None: {'shots': [cv('nb@4.00', 'nb', 4.0, 14.0, **(a or {})), cv('q@14.00', 'q', 14.0, 20.0, **(b or {}))]}
    drow = {'id': 'nb->q', 'cut': 14.0, 't0': 13.5, 't1': 14.0, 'type': 'dissolve', 'technique': 'dissolve'}
    t(surface_cuts(two(), {}) == ['nb@4.00 -> q@14.00'] and surface_cuts(two(), None) == ['nb@4.00 -> q@14.00'] and surface_cuts(two(), {'seams': [{'id': 'p', 'cut': 14.0, 'type': 'plain', 'technique': 'cut'}]}) == ['nb@4.00 -> q@14.00'],
      'joins: a plain cut between two surfaces is listed, with no ledger row or with a plain one')
    t(surface_cuts(two(), {'seams': [drow]}) == [] and surface_cuts(two(), {'seams': [dict(drow, cut=14.04)]}) == [] and surface_cuts(two(), {'seams': [dict(drow, cut=14.2)]}) == ['nb@4.00 -> q@14.00'],
      'joins: a dissolve row on the join clears it (within 0.05 s of the shot boundary), one elsewhere does not')
    t(surface_cuts(two({'run': 'console'}, {'run': 'console'}), {}) == [] and surface_cuts({'shots': [cv('nb@4.00', 'nb', 4.0, 14.0), cv('nb@14.00', 'nb', 14.0, 20.0)]}, {}) == []
      and surface_cuts(two({'run': 'list'}, {'run': 'detail'}), {}) == ['nb@4.00 -> q@14.00'], 'joins: two shots of one run (the same run id, or the same clip) may cut; two run ids are two surfaces')
    t(surface_cuts(two(None, {'seam': True}), {}) == [] and surface_cuts(two({'broll': True}), {}) == [] and surface_cuts(two(None, {'broll': True}), {}) == []
      and surface_cuts({'shots': [cv('nb@4.00', 'nb', 4.0, 13.6), cv('q@14.00', 'q', 14.0, 20.0)]}, {}) == [] and surface_cuts({}, {}) == [] and surface_cuts({'shots': [cv('a', 'a', 0.0, 5.0), 'x', {'shot': 'b'}]}, {}) == [],
      'joins: a seamless hand-off, camera footage and two shots with a card between them are left alone')
    t(surface_cuts(two(), {'seams': [vec('m', 'cut-the-curve', '#camera', '#camera-in', cut=14.0)]}) == [] and surface_cuts(two(), {'seams': [glr('lightLeak', 14.0)]}) == [],
      'joins: a join the ledger gives another seam is not listed here (the seam rule and the look rows judge it)')

    # ---- camera runs on a lint
    rep = lambda policy, items, **pol: {'ladders': [1, 2, 3], 'lint': {'policy': policy, 'items': items, 'allowed': []}, 'policy': dict({'name': policy, 'runs': [], 'allowed': []}, **pol)}
    it = lambda level, rule: {'shot': 'send@20.00#2', 'level': level, 'rule': rule, 'detail': 'pull-out on a 2.20 s shot'}
    o, d = check_runs(rep('establish-push', [], runs=[['a@0.00', 'a@8.00']]), 'establish-push')
    t(o and '3 shot(s)' in d and '1 run(s)' in d, 'runs: a clean establish-push lint passes (%s)' % d)
    for rule in PUMP_RULES + SCROLL_RULES:
        o, d = check_runs(rep('establish-push', [it('FAIL', rule)]), 'establish-push')
        t(not o and rule in d and 'send@20.00#2' in d, 'runs: "%s" fails with the shot' % rule)
    o, d = check_runs(rep('establish-push', [it('WARN', 'scroll fast'), it('NOTE', 'allowed push'), it('FAIL', 'move too long'), it('FAIL', 'highlights stacked')]), 'establish-push')
    t(o, 'runs: warnings, notes and the findings other rows own do not fail this row')
    o, d = check_runs(rep('locked', [], allowed=[{'shot': 'q@14.00#1', 'reason': why}]), 'locked')
    t(o and '1 allowed push(es)' in d, 'runs: a locked film reports its allowed pushes (%s)' % d)
    t(check_runs(rep('locked', []), 'locked') == (True, 'locked film: no camera move to check'), 'runs: a locked film with no push has nothing to check')
    o, d = check_runs({'lint': {'items': []}}, 'locked')
    t(not o and 'no lint for the locked policy' in d, 'runs: a report with no policy lint fails (%s)' % d[:60])

    # ---- the freeze policy
    none = {'max_hold': 5.0, 'product_hold': 5.0, 'product': [], 'life': []}
    t(freeze_policy({}, {}) == none and freeze_policy({'product_camera': 'establish-push'}, {'max_hold': 4.0}) == dict(none, max_hold=4.0, product_hold=4.0) and freeze_policy(None, None, None, None) == none,
      'freeze: a film with no policy, or an establish-push one, keeps max_hold 5.0 (or qa.json), no product windows and no life windows')
    tmp = tempfile.mkdtemp(prefix='camera_policy_gate_')
    try:
        os.makedirs(os.path.join(tmp, 'fz', 'out'))
        json.dump({'shots': [{'t0': 4.0, 't1': 14.0, 'windows': {'hl': [[12.0, 12.4], [13.75, 14.0]], 'scroll': [[5.05, 6.0]], 'seq': [[20.0, 22.0]]}},
                             {'t0': 14.0, 't1': 20.0, 'windows': {}}, {'t0': 30.0, 't1': 36.0, 'broll': True, 'windows': {'hl': [[31.0, 31.4]]}}, {'windows': {'hl': [[50.0, 51.0]]}}]},
                  open(os.path.join(tmp, 'fz', 'out', 'camera_curves.json'), 'w'))
        fz = freeze_policy({'product_camera': 'locked'}, {}, os.path.join(tmp, 'fz'),
                           {'phases': [{'name': 'hook', 'start': 0.4, 'dur': 3.0}, {'name': 'nb', 'start': 4.0, 'dur': 9.6}, {'name': 'ask', 'start': 14.0, 'dur': 5.6}, {'name': 'close', 'start': 24.0, 'dur': 4.0}]})
        t(fz['max_hold'] == 5.0 and fz['product_hold'] == 6.5 and fz['product'] == [(4.0, 14.0), (14.0, 20.0)] and fz['life'] == [(4.0, 4.5), (5.05, 6.0), (12.0, 12.4), (13.75, 14.0), (14.0, 14.5)],
          'freeze: a locked film gets 6.5 s inside its product shots, with life windows from their highlights, scroll steps and line starts; a line over a card and camera footage are left out (%s)' % fz['life'])
        fq = freeze_policy({'product_camera': 'locked'}, {'max_hold': 7.0}, os.path.join(tmp, 'fz'))
        t(fq['max_hold'] == 7.0 and fq['product_hold'] == 7.0, 'freeze: qa.json max_hold still wins on a locked film')
        os.makedirs(os.path.join(tmp, 'fz2', 'out'))                       # a notebook 0-10 s, then a chat 10-21 s
        json.dump({'shots': [{'t0': 0.0, 't1': 10.0, 'windows': {'hl': [[15.0, 15.32], [3.0, 3.32], [9.9, 10.2]]}}, {'t0': 10.0, 't1': 21.0, 'windows': {'hl': [[3.0, 3.32]]}}]}, open(os.path.join(tmp, 'fz2', 'out', 'camera_curves.json'), 'w'))
        f2 = freeze_policy({'product_camera': 'locked'}, {}, os.path.join(tmp, 'fz2'))
        held = [not (1.0 + i * 0.5 < 10.0 <= 1.5 + i * 0.5) for i in range(40)]   # the picture changes at the cut at 10 s and nowhere else
        t(f2['life'] == [(3.0, 3.32), (9.9, 10.0)] and frozen_times(held, 0.5, 5.0, f2['life'], 1.0, f2['product'], 6.5) == [17.0 + 0.5 * i for i in range(9)], 'freeze: a highlight window is life only where its own shot is on screen: one written for a time after the shot, or before it, is not life on another product shot (%s)' % f2['life'])
        os.makedirs(os.path.join(tmp, 'fz3', 'out'))                       # the same two shots, each window written inside its own shot
        json.dump({'shots': [{'t0': 0.0, 't1': 10.0, 'windows': {'hl': [[3.0, 3.32]], 'scroll': [[6.0, 6.4]]}}, {'t0': 10.0, 't1': 21.0, 'windows': {'hl': [[15.0, 15.32]]}}]}, open(os.path.join(tmp, 'fz3', 'out', 'camera_curves.json'), 'w'))
        f3 = freeze_policy({'product_camera': 'locked'}, {}, os.path.join(tmp, 'fz3'))
        t(f3['life'] == [(3.0, 3.32), (6.0, 6.4), (15.0, 15.32)] and frozen_times(held, 0.5, 5.0, f3['life'], 1.0, f3['product'], 6.5) == [], 'freeze: a highlight or a scroll step inside its own shot is life as before: the same two held shots with a box drawn at 15 s on the chat do not fail (%s)' % f3['life'])
        t(freeze_policy({'product_camera': 'locked'}, {}, os.path.join(tmp, 'nowhere')) == dict(none, product_hold=6.5), 'freeze: a locked film with no camera samples is judged as 5.2.6 judged it')
        still = [True] * 20                                                # 10 s of an unchanged picture, sampled every 0.5 s from t = 1.0
        legacy = []
        run_ = 0.0
        for i, s in enumerate(still):                                      # the 5.2.6 loop of qa_film.py, verbatim in spirit
            run_ = run_ + 0.5 if s else 0.0
            if run_ >= 5.0:
                legacy.append(round(1.0 + (i + 1) * 0.5, 1))
        t(frozen_times(still, 0.5, 5.0) == legacy and legacy[0] == 6.0 and frozen_times(still, 0.5, 5.0, [(5.2, 5.6)]) == legacy and frozen_times(still, 0.5, 5.0, [(5.2, 5.6)], 1.0, [], 6.5) == legacy,
          'freeze: with no product windows the run is the 5.2.6 run (first hit at %s s), whatever life windows are handed over' % legacy[0])
        shot = [(0.0, 12.0)]
        t(frozen_times(still, 0.5, 5.0, [], 1.0, shot, 6.5) == [7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0], 'freeze: a locked product screen held 10 s with nothing happening fails from 7.5 s')
        t(frozen_times(still, 0.5, 5.0, [(5.2, 5.6)], 1.0, shot, 6.5) == [], 'freeze: the same hold with a marker drawn at 5.2 s is alive')
        t(frozen_times(still, 0.5, 5.0, [(1.2, 1.6)], 1.0, shot, 6.5) == [8.5, 9.0, 9.5, 10.0, 10.5, 11.0], 'freeze: 9 s after the last sign of life still fails')
        t(frozen_times(still, 0.5, 5.0, [(5.2, 5.6)], 1.0, [(20.0, 30.0)], 6.5) == legacy, 'freeze: a card of a locked film held 10 s fails from 6.0 s as before, and a line spoken over it is not life')
        t(frozen_times(still, 0.5, 5.0, [], 1.0, [(0.0, 6.2), (6.2, 12.0)], 6.5) == [7.5, 8.0, 8.5, 9.0, 9.5, 10.0, 10.5, 11.0], 'freeze: two product shots that meet at 6.2 s are one product stretch')
        t(frozen_times([True, False] * 10, 0.5, 5.0, [], 1.0, shot, 6.5) == [], 'freeze: a moving picture never freezes')

        # ---- run(): skipped, invalid, configured but missing
        R = run({'project': os.path.join(tmp, 'none'), 'cfg': {'name': 'film'}, 'qa': {}})
        t(all(o and 'not configured - skipped' in d for _, o, d in R) and [n for n, _, _ in R] == GATE_NAMES, 'run: no product_camera key -> both rows skipped')
        R = run({'project': os.path.join(tmp, 'none'), 'cfg': {'product_camera': 'lock'}, 'qa': {}})
        t(all(not o and "'lock'" in d for _, o, d in R), 'run: an unknown value fails both rows')
        R = run({'project': os.path.join(tmp, 'none'), 'cfg': {'product_camera': 'locked'}, 'qa': {}})
        t(all(not o and 'cannot be rebuilt' in d for _, o, d in R), 'run: a configured policy with no samples fails (%s)' % R[0][2][:70])

        # ---- end to end through node scenes/lib/camera.js
        if not shutil.which('node') or not _lib_dir():
            print('  SKIP  node or the libs are not available: the end-to-end cases did not run')
        else:
            d0 = _project(tmp, 'legacy', _SHOTS_LEGACY, None)
            r = subprocess.run(['node', os.path.join(d0, 'scenes', 'lib', 'camera.js'), '--curves', os.path.join(d0, 'scenes', 'timing_film_data.js'), os.path.join(d0, 'scenes', 'shots.js'),
                                os.path.join(d0, 'broll', 'clips.js'), '--out', os.path.join(d0, 'out')], cwd=d0, capture_output=True, text=True)
            got = {f: _sha(os.path.join(d0, 'out', f)) for f in LEGACY_SHA} if r.returncode == 0 else {}
            t(got == LEGACY_SHA and 'camera policy' not in r.stdout, 'no key: camera_curves.json and camera_report.json are byte-identical to 5.2.6, and the console says nothing new')
            R = run(_ctx(d0))
            t(all(o and 'skipped' in d for _, o, d in R) and got == {f: _sha(os.path.join(d0, 'out', f)) for f in LEGACY_SHA}, 'no key: both rows skipped and the gate left the two files alone')

            d1 = _project(tmp, 'locked', _SHOTS_LOCKED, {'name': 'film', 'product_camera': 'locked'})
            os.makedirs(os.path.join(d1, 'out'))                           # the notebook gives way to the chat on a dissolve, as the ledger of the build would say
            with open(os.path.join(d1, 'out', 'timeline.json'), 'w', encoding='utf-8') as f:
                json.dump({'seams': [{'id': 'nb->q', 'cut': 14.0, 't0': 13.5, 't1': 14.0, 'type': 'dissolve', 'technique': 'dissolve', 'dur': 0.5}], 'glSeams': []}, f)
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d1)))
            t(R['camera locked'][0] and '4 footage shot(s) at scale 1' in R['camera locked'][1] and 'warn:' not in R['camera locked'][1] and R['camera runs'][0],
              'locked: an honest film (the whole screen, a dissolve where the surface changes) passes both rows with no waiver and no warning (%s | %s)' % (R['camera locked'][1], R['camera runs'][1]))
            rep1 = json.load(open(os.path.join(d1, 'out', 'camera_report.json'), encoding='utf-8'))
            cur1 = json.load(open(os.path.join(d1, 'out', 'camera_curves.json'), encoding='utf-8'))
            t(rep1['lint']['fails'] == 0 and rep1['lint']['warns'] == 0 and rep1['policy']['name'] == 'locked' and cur1['policy'] == 'locked', 'locked: the camera lint of the honest film is clean (%s)' % rep1['lint']['items'])
            hl = dict((h['id'], h) for h in rep1['highlights'])
            t(len(hl) == 3 and hl['flt']['kind'] == 'mark' and hl['flt']['space'] == 'doc' and hl['flt']['t0'] == 6.3 and hl['flt']['t1'] == 9.2 and hl['fig']['space'] == 'source' and len(hl['late']['stage']) == 1,
              'locked: the report lists the highlights with their windows and stage rects')
            sw = [round(x, 3) for w in cur1['shots'][0]['windows']['scroll'] for x in w]
            t(cur1['shots'][0]['scrollStops'] == [{'t': 4.0, 'y': 0}, {'t': 6.0, 'y': 760}, {'t': 11.7, 'y': 1380}] and sw == [5.05, 6.0, 10.925, 11.7],
              'locked: the scroll plan lands 0.3 s before each marker and is in the samples (%s)' % cur1['shots'][0]['scrollStops'])
            fz = freeze_policy({'product_camera': 'locked'}, {}, d1, {'phases': [{'name': 'nb', 'start': 4.0, 'dur': 9.6}]})
            t((5.05, 6.0) in fz['life'] and (6.3, 6.7) in fz['life'] and (4.0, 4.5) in fz['life'], 'locked: marker draws, scroll steps and line starts are life for the freeze gate')
            t(cur1['shots'][0]['fade'] == {'top': 32, 'bottom': 32, 'bg': '#fff'} and cur1['shots'][1]['fade'] is None and rep1['policy']['guards'] == [[13.5, 14.0]] and hl['late']['t1'] == 13.47,
              'locked: the page shot carries the fade FOOT.withScroll gave it, and the dissolve window keeps the marker out (%s, marker until %s)' % (cur1['shots'][0]['fade'], hl['late']['t1']))
            R = dict((n, (o, d)) for n, o, d in run(dict(_ctx(d1), timeline={})))
            t(R['camera locked'][0] and 'warn: 1 plain cut(s) between two product surfaces (nb@4.00 -> q@14.00): a locked film joins a change of surface with a dissolve' in R['camera locked'][1],
              'locked: the same film with a plain cut where the surface changes passes with a warning that names the join (%s)' % R['camera locked'][1][-150:])
            R = dict((n, (o, d)) for n, o, d in run(dict(_ctx(d1), timeline=seams)))
            t(not R['camera locked'][0] and R['camera locked'][1].startswith('2 seam(s) scale or move the product screen through a cut: title->f1 (zoom-through on #camera); f1->r1 (cut-the-curve on #camera)')
              and 'a cut inside a run or a dissolve' in R['camera locked'][1] and R['camera runs'][0], 'locked: seams that zoom or slide the product screen through a cut FAIL the row (%s)' % R['camera locked'][1][:150])

            # ---- the rows lib/seams.js exports are the rows this rule, the seam lint and the shot-hygiene rows read
            sj = os.path.join(_lib_dir(), 'seams.js')
            if not os.path.exists(sj):
                print('  SKIP  lib/seams.js is not beside the camera lib: the exported ledger rows were not cross-checked')
            else:
                dump = ("global.window=global;const S=require(process.argv[1]);const TX={P:{demo:9,answer:17,close:31},WORDS:{},norm:s=>s,wt:()=>0};"
                        "S.build({seams:[{id:'title->demo',cut:'P.demo',type:'dissolve',technique:'dissolve',exit:{selector:'#titleCard'}},{id:'demo->answer',cut:'P.answer',type:'plain',technique:'cut'},"
                        "{id:'bad',cut:'P.close',technique:'cut-the-curve',exit:{selector:'#camera',axis:'x',dir:-1},entry:{selector:'#closeCard',axis:'x',dir:-1}}]},TX,{});"
                        "process.stdout.write(JSON.stringify({rows:S.toJSON().seams,locked:S.validate(S.ledger().rows,{policy:'locked',shots:null}).errors,free:S.validate(S.ledger().rows,{shots:null}).errors}));")
                r = subprocess.run(['node', '-e', dump, sj], capture_output=True, text=True, encoding='utf-8', errors='replace')
                doc = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {'rows': [], 'locked': [r.stderr[-200:]], 'free': ['-']}
                rows = doc['rows']
                t([seam_kind(w) for w in rows] == ['dissolve', 'plain', 'cut'] and seam_moves({'seams': rows}) == ['bad (cut-the-curve on #camera)'] and len(doc['locked']) == 1
                  and doc['locked'][0].startswith('bad: cut-the-curve slides and fades the product screen (#camera)') and doc['free'] == [],
                  'the seam lint of lib/seams.js and this row refuse the same seam on a locked film, and pass the same dissolve and plain cut (%s)' % doc['locked'])
                names = ['chromaSplit', 'warpDissolve', 'lightLeak', 'flashWhite', 'iris', 'slitScan', 'crossWarp', 'whipPan']
                dump = ("global.window=global;const S=require(process.argv[1]);const SH=[{clip:'nb',t0:4,t1:14},{clip:'q',t0:14,t1:20}],out={};"
                        "JSON.parse(process.argv[2]).forEach(function(n){S.build({seams:[{id:'g',cut:14,type:'gl',technique:n,cause:'impact',dur:0.4}]},null,{});"
                        "out[n]=S.validate(S.ledger().rows,{policy:'locked',shots:SH}).errors.length;});process.stdout.write(JSON.stringify(out));")
                r = subprocess.run(['node', '-e', dump, sj, json.dumps(names)], capture_output=True, text=True, encoding='utf-8', errors='replace')
                js = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {'node': r.stderr[-200:]}
                py = dict((n, len(seam_moves(dict(tls, seams=[glr(n, 14.0)])))) for n in names)
                t(js == py and sorted(n for n in names if py[n]) == ['chromaSplit', 'crossWarp', 'slitScan', 'warpDissolve', 'whipPan'],
                  'the seam lint of lib/seams.js and this row refuse the same shaders over a product screen: the four of lib/shaders.js that move the picture, and one named for a whip (%s)' % js)
                try:
                    import shot_edges_gate as SE
                    W = [(w['id'], w['t0'], w['t1'], w['dissolve']) for w in SE.windows({'timeline': {'seams': rows}})]
                    t(W == [('title->demo', 8.5, 9.0, True), ('demo->answer', 17.0, 17.0, False), ('bad', 30.66, 31.42, False)],
                      'the shot-hygiene rows find the exported dissolve by its name, with its window from cut - dur to the cut (%s)' % W)
                except Exception as e:                                     # numpy or the sibling gate is not here
                    print('  SKIP  gates/shot_edges_gate.py could not be loaded (%s): its reading of the exported rows was not checked' % type(e).__name__)
                try:
                    import seam_gate as SG
                    errs = SG.validate_rows(rows[:2])[0]
                    t(errs == [], "the seam gate's ledger lint takes the exported dissolve and plain cut rows as they are (%s)" % errs)
                except Exception as e:
                    print('  SKIP  gates/seam_gate.py could not be loaded (%s): its reading of the exported rows was not checked' % type(e).__name__)

            d6 = _project(tmp, 'guarded', _SHOTS_LOCKED, {'name': 'film', 'product_camera': 'locked'})
            os.makedirs(os.path.join(d6, 'out'))
            json.dump({'seams': [{'id': 'a', 't0': 8.9, 't1': 9.4}, {'id': 'b', 't0': 11.9, 't1': 14.2}], 'glSeams': []}, open(os.path.join(d6, 'out', 'timeline.json'), 'w'))
            run(_ctx(d6))
            rep6 = json.load(open(os.path.join(d6, 'out', 'camera_report.json'), encoding='utf-8'))
            h6 = dict((h['id'], h) for h in rep6['highlights'])
            t(h6['flt']['t1'] == 8.87 and 'dropped' in h6['late'] and [x['rule'] for x in rep6['lint']['items'] if x['level'] == 'FAIL'] == ['highlight dropped'] and rep6['policy']['guards'] == [[8.9, 9.4], [11.9, 14.2]],
              'locked: the seam windows of out/timeline.json guard the highlights: one is cut back, one that never shows fails the lint')

            d2 = _project(tmp, 'pushed', _SHOTS_LOCKED.replace(_Q_FLAT, _Q_PUSH), {'name': 'film', 'product_camera': 'locked'})
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d2)))
            t(not R['camera locked'][0] and 'q@14.00 reaches x1.150' in R['camera locked'][1] and R['camera runs'][0], 'locked: a push fails `camera locked` with the shot (%s)' % R['camera locked'][1])
            rep2 = json.load(open(os.path.join(d2, 'out', 'camera_report.json'), encoding='utf-8'))
            t([x['rule'] for x in rep2['lint']['items'] if x['level'] == 'FAIL'] == ['locked move'], 'locked: the lint that blocks the build names the same push')

            d3 = _project(tmp, 'allowed', _SHOTS_LOCKED.replace(_Q_FLAT, _Q_ALLOWED), {'name': 'film', 'product_camera': 'locked'})
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d3)))
            t(R['camera locked'][0] and '1 allowed push: q@14.00 "the owner asked to see the composer closer"' in R['camera locked'][1] and R['camera runs'][0] and '1 allowed push(es)' in R['camera runs'][1],
              'locked: allow_push with a reason passes and is listed (%s)' % R['camera locked'][1])

            d4 = _project(tmp, 'pump', _SHOTS_LEGACY, {'name': 'film', 'product_camera': 'establish-push'})
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d4)))
            t(R['camera locked'][0] and 'establish-push film' in R['camera locked'][1] and not R['camera runs'][0] and 'short shot move' in R['camera runs'][1] and 'send@20.00' in R['camera runs'][1],
              'establish-push: `camera locked` passes with a note; a move on a 2.2 s shot fails `camera runs` (%s)' % R['camera runs'][1][:90])
            R4 = dict((n, (o, d)) for n, o, d in run(dict(_ctx(d4), timeline=seams)))
            t(R4['camera locked'] == R['camera locked'], 'establish-push: the seam rule of a locked film is not applied (a zoom-through into the product changes nothing on the row)')

            d5 = _project(tmp, 'ep', _SHOTS_LEGACY.replace("moves: [ { t0: P.answer + 0.5, dur: 0.8, s: 1.0, c: [640, 360], ease: 'io', abs: true } ] },", '},'), {'name': 'film', 'product_camera': 'establish-push'})
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d5)))
            t(R['camera locked'][0] and R['camera runs'][0] and '4 shot(s)' in R['camera runs'][1], 'establish-push: establish plus one move, a held 2.2 s shot: both rows pass (%s)' % R['camera runs'][1])

            json.dump({'name': 'film', 'product_camera': 'locked'}, open(os.path.join(d5, 'film.json'), 'w'))
            os.utime(os.path.join(d5, 'film.json'), (time.time() - 3600, time.time() - 3600))      # older than the samples: only the policy differs
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d5)))
            t(not R['camera locked'][0] and 'staged' in R['camera locked'][1] and json.load(open(os.path.join(d5, 'out', 'camera_curves.json'), encoding='utf-8'))['policy'] == 'locked',
              'a policy changed in film.json is noticed: the samples are rebuilt under it (%s)' % R['camera locked'][1][:70])

            # ---- what the lint and the gate must both catch on a locked film
            slow = "{ t0: P.ask, t1: P.answer, clip: 'q', moves: [ { t0: P.ask + 0.5, dur: 4.0, s: 1.018, c: [640, 360] } ] },"
            d7 = _project(tmp, 'slow', _SHOTS_LOCKED.replace(_Q_FLAT, slow), {'name': 'film', 'product_camera': 'locked'})
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d7)))
            rep7 = json.load(open(os.path.join(d7, 'out', 'camera_report.json'), encoding='utf-8'))
            t(not R['camera locked'][0] and 'q@14.00 reaches x1.018' in R['camera locked'][1] and [x['rule'] for x in rep7['lint']['items'] if x['level'] == 'FAIL'] == ['locked move'],
              'locked: a 1.8 %% push over 4 s fails the row and the lint that runs before the render (%s)' % R['camera locked'][1])
            part = _CLIPS.replace("q: { kind: 'still', frames: 1, fps: 30, w: 1920, h: 1080, crop: [0, 0, 1920, 1080] }", "q: { kind: 'still', frames: 1, fps: 30, w: 1280, h: 720, crop: [320, 180, 1280, 720] }")
            d8 = _project(tmp, 'part', _SHOTS_LOCKED, {'name': 'film', 'product_camera': 'locked'})
            with open(os.path.join(d8, 'broll', 'clips.js'), 'wb') as f:
                f.write(part.encode('utf-8'))
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d8)))
            rep8 = json.load(open(os.path.join(d8, 'out', 'camera_report.json'), encoding='utf-8'))
            t(part != _CLIPS and not R['camera locked'][0] and 'q@14.00 shows a part of the screen x1.500' in R['camera locked'][1] and [x['rule'] for x in rep8['lint']['items'] if x['level'] == 'FAIL'] == ['locked crop'],
              'locked: a clip cut to a 1280 px crop fails the row and the lint, although the camera never moves (%s)' % R['camera locked'][1][:90])
            with open(os.path.join(d8, 'clips.json'), 'w', encoding='utf-8') as f:
                json.dump([{'name': 'nb', 'kind': 'page'}, {'name': 'q', 'kind': 'still', 'broll': True}], f)
            R = dict((n, (o, d)) for n, o, d in run(_ctx(d8)))
            cur8 = json.load(open(os.path.join(d8, 'out', 'camera_curves.json'), encoding='utf-8'))
            t(R['camera locked'][0] and cur8['shots'][1]['broll'] is True and cur8['shots'][1]['shown'] == 1.5 and cur8['shots'][0]['broll'] is False,
              'locked: the same crop on a clip clips.json marks "broll": true is camera footage and passes; a newer clips.json rebuilds the samples (%s)' % R['camera locked'][1][:60])

            # ---- one scroll plan, whoever reads shots.js: a tool that loads it through node without broll/clips.js
            dump = ("const path=require('path');global.window=global;const P=process.argv[1];"
                    "require(path.join(P,'scenes/lib/grammar.js'));global.TX=require(path.join(P,'scenes/lib/timeline.js')).load(path.join(P,'scenes/timing_film_data.js'));"
                    "require(path.join(P,'scenes/lib/footage.js'));require(path.join(P,'scenes/shots.js'));process.stdout.write(JSON.stringify(global.SHOTS[0].scroll));")
            r = subprocess.run(['node', '-e', dump, d1], capture_output=True, text=True)
            want = [{'t0': 5.05, 'dur': 0.95, 'y': 760}, {'t0': 10.925, 'dur': 0.775, 'y': 1380}]
            t(r.returncode == 0 and json.loads(r.stdout or 'null') == want, 'a tool that reads shots.js through node without loading broll/clips.js plans the scroll the film plays (%s)' % (r.stdout or r.stderr)[:90])

            # ---- a broken edit after a good run is not judged on the samples of the good run
            with open(os.path.join(d1, 'scenes', 'shots.js'), 'ab') as f:
                f.write(b'\nthis is not javascript\n')
            os.utime(os.path.join(d1, 'scenes', 'shots.js'), (time.time() + 5, time.time() + 5))
            R = run(_ctx(d1))
            t(all(not o and 'wrote no samples' in d and 'SyntaxError' in d and 'shots.js' in d for _, o, d in R), 'a shots.js that no longer loads fails both rows with the error, not with the samples of the last good run (%s)' % R[0][2][:110])
            R = run(dict(_ctx(d3), qa={'camera_policy': {'scale_tol': 'loose'}}))
            t(all(not o and 'qa.json camera_policy: scale_tol is not a number' in d for _, o, d in R), 'qa.json: a tolerance that is not a number fails with its name')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    t(not os.path.exists(tmp), 'the temporary folder is removed')
    print('camera_policy_gate selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - T0))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if not args or not os.path.isdir(args[0]):
        print(__doc__)
        sys.exit(2)
    code = 0
    for name, ok_, detail_ in run(_ctx(os.path.abspath(args[0]))):
        print('  %-18s %s  %s' % (name, 'PASS' if ok_ else 'FAIL', detail_))
        code = code or (0 if ok_ else 1)
    sys.exit(code)
