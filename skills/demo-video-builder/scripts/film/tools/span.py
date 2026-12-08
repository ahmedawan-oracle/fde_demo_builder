# -*- coding: utf-8 -*-
"""span.py - one range of the film rendered for review, with its sound, and a review patch into the previous take (v5.3).

    python tools/span.py plan   (--range A,B | --shots I-J | --beat NN) [--handles 1.0] [--patch] [--workers N] [--json]
    python tools/span.py render (--range A,B | --shots I-J | --beat NN) [--handles 1.0] [--patch] [--workers N]
                                [--audio auto|master|narration|none] [--guard exact|measured] [--previous FILE]
                                [--no-plan] [--no-lint] [--json]
    python tools/span.py guard  SPAN [--previous FILE] [--guard exact|measured] [--json]     the check alone
    python tools/span.py patch  SPAN [--previous FILE] [--guard exact|measured] [--audio ...] [--json]
    python tools/span.py check  VIDEO [VIDEO ...]                 exit 1 when a file is a span or an assembled patch
    python tools/span.py hashes A.frames.json B.frames.json       the frames two renders share, compared capture by capture
    python tools/span.py --selftest
    every command takes --project DIR (default: the current folder).   exit 0 ok · 1 findings or refused · 2 usage
    --json: standard output carries one JSON document and nothing else (the plan step and the lint write to standard
    error). A refusal stays one plain line and exit 1 or 2, with one exception: a patch refused after its span was
    rendered is reported as "refused" in the document, beside the span that was kept (exit 1).
    --workers N is the number of render chunks: 16 at most, or film.json "workers" when that is more.

WHY. A change to one beat should not cost a render of the whole film. `render` draws only the frames of a range and
gives them the sound of that range, so the changed beat is watched on its own. A span is review material: it carries
no credit, and it is marked in its container and in a record beside it so that export, QA and delivery can refuse it
(review_only() below). The film that ships is always one full render (python build_film.py).

THE RANGE. --range in seconds of the film clock, --shots as 1-based shot numbers of out/timeline.json, --beat as a beat
number of STORYBOARD.md (its narration phase on the measured clock). The range is snapped to frames. `--handles` adds
that many seconds of picture on both sides (default 1.0), so the join is seen in context and the frames just outside
the range are rendered from the new scene. The plan step of the build (timeline, seams, captions and claims data) and
the scene lint run for the whole film first, as in a build; only the range is rendered. `plan` prints what `render`
would do against the timeline as it is and starts nothing.

THE RENDER. render_frames.js --from --to: every chunk opens with a cold seek at its absolute film time, so a frame of
the span is the frame a full render gives at that index. The renderer writes the md5 of every captured frame beside
the span (<span>.frames.json).

THE SOUND. --audio auto (default): the matching slice of the last mixed master, out/master_<name>.wav, cut on the
frame's own sample and faded over 20 ms at both ends. When the master is older than the narration or another of its
inputs, the narration track alone is used and the record says so: a full mix belongs to the build. The age is judged
by content when the build left out/master_<name>.json ({"inputs": {path: sha256}}), by file time otherwise.

OUTPUT. out/spans/<name>_<a>-<b>_take<n>.mp4, .json (the record), .frames.json (the capture hashes) and _sheet.jpg
(the frames on both sides of the two edges of the range). The container comment starts with "fde-review-only".

THE PATCH (optional, `render --patch` or `patch SPAN`). previous picture + the new range + previous picture, with the
sound of the whole film, as out/spans/<...>_patch.mp4. It is marked "assembled" and is review material too. Before
anything is joined:
  colour     the previous take must be on the delivery colour policy (tools/colour.py check), the take ledger must say
             it was built on the policy this build uses, and so must the span. A part made under other encoder
             arguments is never joined to a new one.
  guard      the frames just outside the range, rendered from the new scene, must match the previous take's.
             --guard exact (default): capture hash against capture hash, for every frame of both handles. It needs the
             previous take's list (out/seg_<name>.frames.json: RENDER_HASHES=1 at the build, or --hashes). A frame
             that is the first of a render chunk in one of the two renders is drawn by a cold seek there and by a step
             in the other; if it differs it is named and not counted, unless it is one of the two frames that touch the
             range.
             --guard measured: for a take that has no list. The frames of both handles (the 60 nearest the range at
             most) are decoded from both files and compared as pictures: no 16-pixel block may differ by more than 12
             levels on average, the frame by no more than 8. Two encodes of one 1080p picture measured 1 to 8 and 1.0
             to 5.4 (the highest on heavy grain); a changed word 15 or more. It does not see a faint change spread
             over a large area, and the record says "measured", not "exact".
  joins      with --patch the range is widened to the cuts around it first, so both joins sit on a cut.
The previous take is out/seg_<name>.mp4 (the last full render, picture only), or --previous FILE. `render --patch`
checks what does not depend on the render before it starts (the previous take, its colour, its length, its hash
list); when the guard refuses after the render, the span is kept and the command exits 1.

Public functions for other tools: review_only(path) -> why a file must not be exported, judged or delivered, or None;
read_record(path); compare_hashes(a, b).
"""
import argparse, contextlib, hashlib, importlib.util, json, math, os, re, shutil, subprocess, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.path[:1] != [HERE]:
    sys.path.insert(0, HERE)                                 # this folder first: `import colour` below must take tools/colour.py, never an installed package
import review_sheets as RS                                   # frames by number, the labelled strip, the frame arithmetic
try:
    import colour as COL                                     # the delivery colour policy (tools/colour.py)
    if not (hasattr(COL, 'enc') and hasattr(COL, 'vf') and hasattr(COL, 'check') and hasattr(COL, 'POLICY_ID')):
        COL = None                                           # another module of that name
except Exception:
    COL = None

MARK = 'fde-review-only'                                     # first word of the container comment of a span or a patch
SR, FADE_S = 48000, 0.02
QUALITY = 96                                                 # the build's JPEG quality: other bytes would fail every exact guard
HANDLES = 1.0
FRAMES_PER_WORKER = 150                                      # a second worker pays for its page load from about 5 s of picture
GUARD_RUN = 60                                               # --guard measured: at most this many handle frames on each side, nearest the range
BLOCK_MAX, MEAN_MAX = 12, 8.0                                # measured guard: largest 16-pixel block, whole-frame mean (levels). One 1080p picture
                                                             # encoded twice read 1 to 8 and 1.0 to 5.4 (the highest on heavy grain); a changed word 15 or more
MAX_WORKERS = 16                                             # --workers above this (and above film.json "workers") is taken for a slip of the hand
PATCH_PRESET, PATCH_CRF = 'veryfast', '14'                   # the patch is watched, never shipped
DEFAULT_TAIL = 3.6
AUDIO, GUARDS = ('auto', 'master', 'narration', 'none'), ('exact', 'measured')


class Refused(Exception):
    """A rule said no. Exit 1."""


class Usage(Exception):
    """The command line cannot be read. Exit 2."""


# ------------------------------------------------------------------------------------------------ small helpers
def js_round(x):
    """Math.round of the renderer: half goes up. The frame arithmetic here must give the renderer's numbers."""
    return int(math.floor(x + 0.5))


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _run(cmd, cwd=None, timeout=3600):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    except OSError as e:
        raise RuntimeError('%s could not be started (%s): is it on PATH?' % (cmd[0], type(e).__name__))
    if r.returncode != 0:
        raise RuntimeError('%s failed: %s' % (os.path.basename(cmd[0]), (r.stderr or r.stdout).decode('utf-8', 'replace').strip()[-400:]))
    return r


def _rel(project, path):
    try:
        return os.path.relpath(path, project).replace('\\', '/')
    except ValueError:                                       # another drive
        return str(path).replace('\\', '/')


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def _clock(k, fps):
    return '%.3f' % (k / float(fps))


def _frames_of(path):
    r = _run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries', 'stream=nb_read_frames', '-of', 'csv=p=0', path])
    try:
        return int(r.stdout.decode('utf-8', 'replace').strip().split(',')[0])
    except ValueError:
        return -1


# ------------------------------------------------------------------------------------------------ the project
def film_tail(project, cfg):
    """Seconds the build holds the film after the last word, read the way tools/storyboard.py reads it."""
    try:
        import storyboard as SB
        return float(SB.film_tail(project, cfg))
    except Exception:
        pass
    try:
        with open(os.path.join(project, 'build_film.py'), encoding='utf-8', errors='replace') as fh:
            m = re.search(r'(?m)^TAIL\s*=\s*([0-9]+(?:\.[0-9]+)?)', fh.read())
        return float(m.group(1)) if m else DEFAULT_TAIL
    except OSError:
        return DEFAULT_TAIL


def load_project(project):
    """What the build knows about the film: its name, clock, frame count and the files a span reads."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    if not isinstance(cfg, dict):
        raise Refused('no film.json in %s: span.py runs inside a film project' % project)
    name = str(cfg.get('name', 'film'))
    fps = int(cfg.get('fps', 30))
    phases = _json(os.path.join(project, 'vo', name + '_phases.json'))
    if not (isinstance(phases, dict) and _num(phases.get('total'))):
        raise Refused('vo/%s_phases.json is missing or has no total: the narration is the clock (python gen_vo_multivoice.py)' % name)
    tail = film_tail(project, cfg)
    seconds = float('%.3f' % (float(phases['total']) + tail))            # the build hands the renderer this very number
    scene = str(cfg.get('scene', 'scenes/film.html'))
    if (cfg.get('captions') or {}).get('burn') is False:
        scene += ('&' if '?' in scene else '?') + 'nocap'
    out = os.path.join(project, 'out')
    return {'project': project, 'cfg': cfg, 'name': name, 'fps': fps, 'phases': phases, 'tail': tail, 'seconds': seconds,
            'frames': js_round(seconds * fps), 'scene': scene, 'workers': max(1, int(cfg.get('workers', 3) or 3)),
            'seg': os.path.join(out, 'seg_%s.mp4' % name), 'master': os.path.join(out, 'master_%s.wav' % name),
            'vo': os.path.join(project, 'vo_%s.mp3' % name), 'film': os.path.join(project, cfg.get('output', 'out/%s.mp4' % name)),
            'spans': os.path.join(out, 'spans')}


def timeline(P):
    tl = _json(os.path.join(P['project'], 'out', 'timeline.json'))
    return tl if isinstance(tl, dict) else {}


# ------------------------------------------------------------------------------------------------ the range
def beat_window(P, nn):
    """(t0, t1) of a storyboard beat on the measured clock: its narration phase, to the start of the next one."""
    try:
        number = int(str(nn).strip())
    except ValueError:
        raise Usage('--beat takes a beat number of STORYBOARD.md, for example --beat 4')
    try:
        import storyboard as SB
    except Exception as e:
        raise Refused('--beat needs tools/storyboard.py (%s: %s)' % (type(e).__name__, e))
    sb = os.path.join(P['project'], P['cfg'].get('storyboard', 'STORYBOARD.md'))
    if not os.path.exists(sb):
        raise Refused('--beat reads %s, which is not in the project' % os.path.basename(sb))
    with open(sb, encoding='utf-8') as fh:
        man = SB.parse(fh.read())
    beat = next((b for b in man['beats'] if b['number'] == number), None)
    if beat is None:
        raise Usage('STORYBOARD.md has no beat %02d (it has %s)' % (number, ', '.join('%02d' % b['number'] for b in man['beats']) or 'no beats'))
    order = [p['name'] for p in P['phases'].get('phases', [])]
    named = [x.strip() for x in str(beat['fields'].get('phase') or '').split(',') if x.strip()] or ([order[beat['index']]] if beat['index'] < len(order) else [])
    spans = SB.phase_spans(P['phases'])
    missing = [n for n in named if n not in spans]
    if missing or not named:
        raise Refused('beat %02d names the phase "%s", which the narration clock does not have' % (number, ', '.join(missing) or '?'))
    t0, t1 = min(spans[n][0] for n in named), max(spans[n][1] for n in named)
    if t1 >= float(P['phases']['total']) - 1e-6:                          # the last phase holds through the tail
        t1 = P['frames'] / float(P['fps'])
    return t0, t1


def resolve_range(P, rng=None, shots=None, beat=None, tl=None):
    """(A, B, how it was given): frames A .. B-1 of the film."""
    if sum(x is not None for x in (rng, shots, beat)) != 1:
        raise Usage('give one of --range A,B (seconds), --shots I-J and --beat NN')
    fps, N = P['fps'], P['frames']
    if rng is not None:
        w = RS.range_window(rng)
        if not w:
            raise Usage('--range takes two times in seconds on the film clock, the second later than the first: --range 12,18.5')
        A, B, by = js_round(w[0] * fps), js_round(w[1] * fps), 'range %g to %g s' % w
    elif shots is not None:
        w = RS.shot_window(tl or {}, shots)
        if not w:
            n = len([s for s in (tl or {}).get('shots') or [] if isinstance(s, dict) and _num(s.get('t0'))])
            raise Usage('--shots takes 1-based shot numbers of out/timeline.json such as 3-5; the timeline has %d shot%s' % (n, '' if n == 1 else 's'))
        A, B, by = RS.first_frame_at(w[0], fps), RS.first_frame_at(w[1], fps), 'shots %s' % str(shots).strip()
    else:
        w = beat_window(P, beat)
        A, B, by = RS.first_frame_at(w[0], fps), RS.first_frame_at(w[1], fps), 'beat %02d' % int(str(beat).strip())
    A, B = max(0, min(N, A)), max(0, min(N, B))
    if B <= A:
        raise Usage('the range is empty: frames %d to %d of a film of %d frames (%.2f s)' % (A, B, N, N / float(fps)))
    return A, B, by


def cut_frames(tl, fps, N):
    """The frames a cut lands on, with both ends of the film."""
    ts = [float(c) for c in (tl.get('cuts') or []) if _num(c)]
    for s in tl.get('shots') or []:
        if isinstance(s, dict):
            ts += [float(s[k]) for k in ('t0', 't1') if _num(s.get(k))]
    return sorted(set([0, N] + [k for k in (RS.first_frame_at(t, fps) for t in ts) if 0 < k < N]))


def chunk_starts(i0, i1, workers):
    """The first frame of each render chunk: the renderer's own split of frames i0 .. i1-1."""
    w = max(1, min(int(workers), i1 - i0))
    return [i0 + js_round(k * (i1 - i0) / float(w)) for k in range(w)]


def make_plan(P, A, B, by, handles=HANDLES, workers=None, patch=False, tl=None):
    """The frames to render for the range A .. B-1 and how: handles, chunks, the two guard frames."""
    fps, N = P['fps'], P['frames']
    asked = (A, B)
    cf = cut_frames(tl or {}, fps, N)
    if patch:                                                              # both joins on a cut
        A, B = max(c for c in cf if c <= A), min(c for c in cf if c >= B)
        if A == 0 and B == N:
            raise Refused('with its edges on the cuts around it the range is the whole film: a patch has nothing to keep; render the film')
    h = max(0, js_round(float(handles) * fps))
    i0, i1 = max(0, A - h), min(N, B + h)
    if patch and ((A > 0 and A - i0 < 2) or (B < N and i1 - B < 1)):
        raise Refused('a patch needs handles: the frames just outside the range are rendered from the new scene and compared with the previous take '
                      '(--handles 0.1 or more)')
    nf = i1 - i0
    w = int(workers) if workers else min(P['workers'], nf // FRAMES_PER_WORKER)
    w = max(1, min(w, nf))
    guards = [f for f in ((A - 1) if A > 0 else None, B if B < N else None) if f is not None and i0 <= f < i1]
    while w > 1 and any(g in chunk_starts(i0, i1, w)[1:] for g in guards):    # a guard frame should be a stepped frame, as in a full render
        w -= 1
    return {'film': P['name'], 'fps': fps, 'film_frames': N, 'by': by,
            'range': {'first_frame': A, 'frames': B - A, 'from': round(A / float(fps), 6), 'to': round(B / float(fps), 6),
                      'asked': {'first_frame': asked[0], 'frames': asked[1] - asked[0]}, 'on_cuts': A in cf and B in cf},
            'render': {'first_frame': i0, 'frames': nf, 'from': round(i0 / float(fps), 6), 'to': round(i1 / float(fps), 6), 'handles': float(handles),
                       'workers': w, 'chunk_starts': chunk_starts(i0, i1, w)},
            'guard_frames': guards}


def span_paths(P, pl):
    """The names of the next take of this range in out/spans."""
    fps = float(pl['fps'])
    a, b = pl['range']['first_frame'], pl['range']['first_frame'] + pl['range']['frames']
    base = '%s_%.2f-%.2f' % (re.sub(r'[^A-Za-z0-9_-]+', '_', P['name']) or 'film', a / fps, b / fps)
    taken = [int(m.group(1)) for f in (os.listdir(P['spans']) if os.path.isdir(P['spans']) else [])
             for m in [re.match(r'^%s_take(\d+)(?:_patch|_sheet|_sheets)?(?:\.|$)' % re.escape(base), f)] if m]
    n = max(taken or [0]) + 1
    stem = os.path.join(P['spans'], '%s_take%d' % (base, n))
    # the renderer keeps its part files and its concat list in the folder of its output: a folder of its own for each
    # span, so that two renders never share them
    work = stem + '.work'
    return {'take': n, 'stem': stem, 'film': stem + '.mp4', 'record': stem + '.json', 'hashes': stem + '.frames.json', 'sheet': stem + '_sheet.jpg',
            'work': work, 'picture': os.path.join(work, 'picture.mp4'), 'sound': os.path.join(work, 'sound.wav')}


# ------------------------------------------------------------------------------------------------ plan, lint, render
@contextlib.contextmanager
def stdout_to_stderr():
    """While open, what this process and the programs it starts write to standard output goes to standard error. With
    --json the plan step and the lint still say what they do, and standard output carries the records and nothing else."""
    sys.stdout.flush()
    keep = None
    try:
        fd, err = sys.stdout.fileno(), sys.stderr.fileno()
        keep = os.dup(fd)
        os.dup2(err, fd)
    except (AttributeError, OSError, ValueError):             # a stream that is not a file (a test's buffer): only the prints of this process move
        if keep is not None:
            os.close(keep)
        keep = None
    try:
        with contextlib.redirect_stdout(sys.stderr):
            yield
    finally:
        if keep is not None:
            sys.stderr.flush()
            os.dup2(keep, fd)
            os.close(keep)


def run_plan(P, log):
    """The build's own plan step (timeline, seams, captions and claims data), so the scene loads current data."""
    bf = os.path.join(P['project'], 'build_film.py')
    if not os.path.exists(bf):
        raise Refused('the project has no build_film.py, so the plan step could not run; --no-plan renders with the scene data as it is')
    try:
        spec = importlib.util.spec_from_file_location('build_film_for_span', bf)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not callable(getattr(mod, 'plan', None)):
            raise Refused('build_film.py has no plan() to call; --no-plan renders with the scene data as it is')
        mod.plan()
    except Refused:
        raise
    except SystemExit as e:
        raise Refused('the plan step refused: %s' % e)
    except subprocess.CalledProcessError as e:
        raise Refused('the plan step failed: %s exited %s' % (os.path.basename(str((e.cmd or ['?'])[0])), e.returncode))
    except Exception as e:
        raise Refused('the plan step did not run (%s: %s); --no-plan renders with the scene data as it is' % (type(e).__name__, str(e)[:160]))
    log('plan    done for the whole film (build_film.py plan)')


def run_lint(P, log):
    lint = os.path.join(P['project'], 'gates', 'lint_scene.py')
    if not os.path.exists(lint):
        return
    scene = P['scene'].split('?')[0]
    cmd = [sys.executable, lint, scene, '--project', P['project']] + (['--strict'] if P['cfg'].get('lint') == 'strict' else [])
    if subprocess.run(cmd, cwd=P['project']).returncode != 0:
        raise Refused('the scene lint found errors: fix them before rendering (python gates/lint_scene.py %s --project .), or pass --no-lint' % scene)
    log('lint    clean for the whole scene')


def renderer_cmd(P):
    """['node', <the project's render_frames.js>]. A renderer from before v5.3 takes no --from and --to and would
    render the whole film into the span, so it is refused by its text before anything is started."""
    for d in (P['project'], os.path.dirname(HERE)):
        p = os.path.join(d, 'render_frames.js')
        if os.path.exists(p):
            with open(p, encoding='utf-8', errors='replace') as fh:
                src = fh.read()
            if "'--from'" not in src or "'--hashes'" not in src:
                raise Refused('%s is older than v5.3: it cannot render a range. Copy the v5.3 render_frames.js into the project' % _rel(P['project'], p))
            return ['node', p]
    raise Refused('render_frames.js is not in the project')


def render_args(P, pl, picture, hashes):
    fps = float(pl['fps'])
    i0, nf = pl['render']['first_frame'], pl['render']['frames']
    return [P['scene'], picture, '%.3f' % P['seconds'], str(P['fps']), str(QUALITY), str(pl['render']['workers']),
            '--from', '%.6f' % (i0 / fps), '--to', '%.6f' % ((i0 + nf) / fps), '--hashes', hashes]


def render(P, pl, picture, hashes, renderer=None, log=print):
    """Render the plan's frames to `picture`. Returns the renderer's receipt. The renderer runs in the project folder
    and is given paths inside it, as the build gives them, so its receipt names no folder outside the project."""
    cmd = (renderer or renderer_cmd(P)) + render_args(P, pl, _rel(P['project'], picture), _rel(P['project'], hashes))
    try:
        pr = subprocess.Popen(cmd, cwd=P['project'], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace')
    except OSError as e:
        raise Refused('%s could not be started (%s)' % (cmd[0], type(e).__name__))
    last, tail = None, []
    for line in pr.stdout:
        if line.lstrip().startswith('{') and '"frames"' in line:
            last = line.strip()
        else:
            tail = (tail + [line.rstrip()])[-6:]
            log('        ' + line.rstrip())
    rc = pr.wait()
    try:
        receipt = json.loads(last) if last else {}
    except ValueError:
        receipt = {}
    if rc != 0:
        raise Refused('the render failed (exit %d): %s' % (rc, '; '.join(str(e) for e in receipt.get('errors') or []) or ' | '.join(tail)[-300:] or 'no message'))
    rg = receipt.get('range') or {}
    if rg.get('first_frame') != pl['render']['first_frame'] or rg.get('frames') != pl['render']['frames']:
        raise Refused('the renderer did not render the range that was planned (asked for frames %d + %d, its receipt says %s): is render_frames.js the v5.3 one?'
                      % (pl['render']['first_frame'], pl['render']['frames'], rg or 'no range'))
    if not os.path.exists(picture) or str(receipt.get('probed')) != str(pl['render']['frames']):      # the renderer counts the frames of its own output
        raise Refused('the rendered file does not hold the %d frames that were planned (the renderer counted %s)' % (pl['render']['frames'], receipt.get('probed')))
    return receipt


# ------------------------------------------------------------------------------------------------ sound
def audio_inputs(P):
    """What the mixed master is made from, as far as film.json names it."""
    cfg, name = P['cfg'], P['name']
    out = ['vo_%s.mp3' % name, 'vo/%s_phases.json' % name, 'vo/%s_words.json' % name]
    for key in ('bed', 'beats'):
        if isinstance(cfg.get(key), str) and cfg[key]:
            out.append(cfg[key])
    sfx = cfg.get('sfx')
    if isinstance(sfx, str) and sfx:
        out.append(sfx)
    elif isinstance(sfx, dict) and sfx.get('auto'):
        out.append(sfx.get('sync', 'sync.json'))
    return out


def master_stale(P):
    """What the mixed master is older than, or None when nothing says it is. By content when the build left a record
    of its inputs beside it (out/master_<name>.json: {"inputs": {path: sha256}}), by file time otherwise."""
    master = P['master']
    if not os.path.exists(master):
        return None
    rec = _json(os.path.splitext(master)[0] + '.json')
    if isinstance(rec, dict) and isinstance(rec.get('inputs'), dict) and rec['inputs']:
        for rel, sha in sorted(rec['inputs'].items()):
            p = os.path.join(P['project'], rel)
            if not os.path.exists(p) or _sha256(p) != sha:
                return rel
        return None
    mt = os.path.getmtime(master)
    for rel in audio_inputs(P):
        p = os.path.join(P['project'], rel)
        if os.path.exists(p) and os.path.getmtime(p) > mt + 1.0:
            return rel
    return None


def audio_source(P, want='auto'):
    """(kind, file, note): the sound a span or a patch gets. kind is 'master', 'narration' or 'none'."""
    master, vo = P['master'], P['vo']
    rm, rv = _rel(P['project'], master), _rel(P['project'], vo)
    if want == 'none':
        return 'none', None, 'no sound was asked for'
    stale = master_stale(P)
    if want == 'master':
        if not os.path.exists(master):
            raise Refused('--audio master: %s is not there (python build_film.py makes it)' % rm)
        return 'master', master, ('the master is older than %s' % stale) if stale else ''
    if want == 'narration':
        if not os.path.exists(vo):
            raise Refused('--audio narration: %s is not there (python gen_vo_multivoice.py makes it)' % rv)
        return 'narration', vo, 'the narration track alone, as asked'
    if os.path.exists(master) and not stale:
        return 'master', master, ''
    if os.path.exists(vo):
        why = ('the mixed master is older than %s' % stale) if stale else 'there is no mixed master yet'
        return 'narration', vo, 'the narration track alone: %s. A build makes a fresh mix' % why
    if os.path.exists(master):
        return 'master', master, 'the master is older than %s and there is no narration track to use instead' % stale
    return 'none', None, 'no mixed master and no narration track: the span is silent'


AUDIO_HEAD = 'pan=stereo|FL=FL+FC|FR=FR+FC,aformat=sample_fmts=fltp:sample_rates=%d:channel_layouts=stereo' % SR   # a mono track on both channels at its own level


def slice_audio(src, i0, i1, fps, dst, fade_in=True, fade_out=True):
    """The sound of film frames i0 .. i1-1 as a 48 kHz stereo WAV: cut on the samples the frames start on, with a short
    fade at each end that is inside the film. Returns the number of samples."""
    s0, s1 = js_round(i0 * SR / float(fps)), js_round(i1 * SR / float(fps))
    n = s1 - s0
    fade = min(FADE_S, n / float(SR) / 2.0)
    af = [AUDIO_HEAD, 'apad=whole_len=%d' % s1, 'atrim=start_sample=%d:end_sample=%d' % (s0, s1), 'asetpts=PTS-STARTPTS']
    if fade_in:
        af.append('afade=t=in:st=0:d=%.4f' % fade)
    if fade_out:
        af.append('afade=t=out:st=%.6f:d=%.4f' % (n / float(SR) - fade, fade))
    _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-vn', '-af', ','.join(af), '-c:a', 'pcm_s24le', '-ar', str(SR), dst])
    return n


def mux(picture, wav, out, fps, frames, comment, title):
    """The rendered picture, copied, with the sound slice; the comment marks the file as review material."""
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', picture] + (['-i', wav] if wav else []) + ['-map', '0:v:0'] + (['-map', '1:a:0'] if wav else [])
    cmd += ['-c:v', 'copy'] + (['-c:a', 'aac', '-b:a', '256k', '-ar', str(SR), '-ac', '2'] if wav else [])
    cmd += ['-t', '%.6f' % (frames / float(fps)), '-metadata', 'comment=' + comment, '-metadata', 'title=' + title, '-movflags', '+faststart', out]
    _run(cmd)
    if _frames_of(out) != frames:
        raise RuntimeError('the mux changed the frame count of the span')
    return out


# ------------------------------------------------------------------------------------------------ the mark
def read_record(path):
    """The record span.py wrote beside a span or a patch (<file>.json), or None."""
    p = str(path)
    rec = _json(p if p.lower().endswith('.json') else os.path.splitext(p)[0] + '.json')
    return rec if isinstance(rec, dict) and rec.get('kind') in ('span', 'assembled') else None


def _comment(path):
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format_tags=comment', '-of', 'default=nw=1:nk=1', path], capture_output=True, timeout=60)
        return r.stdout.decode('utf-8', 'replace').strip()
    except (OSError, subprocess.TimeoutExpired):
        return ''


def review_only(path):
    """Why a video is review material that must not be exported, judged as the film or delivered: a sentence, or None
    for any other file. A span or a patch is known by the record beside it, by its container comment, or by its place
    in out/spans."""
    path = str(path)
    rec = read_record(path) if os.path.splitext(path)[1].lower() in RS.VIDEO_EXT else None
    kind = rec.get('kind') if rec else None
    if not kind and os.path.exists(path):
        c = _comment(path)
        if c.startswith(MARK):
            kind = 'assembled' if c[len(MARK):].strip().startswith('assembled') else 'span'
    if not kind and re.search(r'(^|[\\/])out[\\/]spans[\\/]', os.path.abspath(path)):
        kind = 'span'
    if kind == 'assembled':
        return 'a review patch assembled from a span and the previous take, not one full render'
    if kind == 'span':
        return 'a span: one range of the film rendered for review, with no credit'
    return None


# ------------------------------------------------------------------------------------------------ capture hashes
def load_hashes(path):
    """A list render_frames.js --hashes wrote, or None."""
    doc = _json(path)
    if not (isinstance(doc, dict) and doc.get('kind') == 'capture-hashes' and isinstance(doc.get('md5'), list) and _num(doc.get('first_frame'))):
        return None
    if len(doc['md5']) != doc.get('frames') or not all(isinstance(x, str) and x for x in doc['md5']):
        return None
    return doc


def hashes_of_take(video):
    """(list, '') for the capture hashes that belong to a rendered file, or (None, why not)."""
    p = os.path.splitext(video)[0] + '.frames.json'
    name = os.path.basename(video)
    if not os.path.exists(p):
        return None, '%s has no capture hashes beside it (%s)' % (name, os.path.basename(p))
    doc = load_hashes(p)
    if doc is None:
        return None, '%s is not a capture-hash list' % os.path.basename(p)
    if _num(doc.get('bytes')) and int(doc['bytes']) != os.path.getsize(video):
        return None, '%s belongs to another render of %s (it was written for a file of %d bytes, this one has %d)' % (os.path.basename(p), name, doc['bytes'], os.path.getsize(video))
    return doc, ''


def compare_hashes(a, b, lo=None, hi=None):
    """The frames two capture-hash lists share (or those in lo .. hi-1): {'frames', 'same', 'differ': [frame],
    'cold': [frame]}. `cold` are differing frames that open a render chunk in exactly one of the two renders: a cold
    seek there, a step in the other."""
    a0, b0 = int(a['first_frame']), int(b['first_frame'])
    f0, f1 = max(a0, b0), min(a0 + len(a['md5']), b0 + len(b['md5']))
    if lo is not None:
        f0 = max(f0, lo)
    if hi is not None:
        f1 = min(f1, hi)
    once = set(a.get('chunk_starts') or []) ^ set(b.get('chunk_starts') or [])
    differ, cold, same = [], [], 0
    for f in range(f0, f1):
        if a['md5'][f - a0] == b['md5'][f - b0]:
            same += 1
        elif f in once:
            cold.append(f)
        else:
            differ.append(f)
    return {'frames': max(0, f1 - f0), 'same': same, 'differ': differ, 'cold': cold}


# ------------------------------------------------------------------------------------------------ the guard
def previous_take(P, previous=None):
    """The picture a patch keeps outside the range: --previous, else the last full render, else the finished film."""
    if previous:
        p = previous if os.path.isabs(previous) else os.path.join(P['project'], previous)
        if not os.path.exists(p):
            raise Refused('--previous %s is not there' % previous)
        return os.path.abspath(p)
    for p in (P['seg'], P['film']):
        if os.path.exists(p):
            return p
    raise Refused('there is no previous take to patch: neither %s nor %s exists (python build_film.py makes them)'
                  % (_rel(P['project'], P['seg']), _rel(P['project'], P['film'])))


def take_record(P, prev):
    """The take-ledger record of the render a picture comes from. For a take kept under .history/takes/<n>/ that is
    its take.json, otherwise the newest line of out/takes.jsonl. A take with no colour entry of its own (a build that
    did not render, written by a build script that records none) is passed over: the newest earlier take that has one
    is the render its picture comes from."""
    takes = []
    try:
        with open(os.path.join(P['project'], 'out', 'takes.jsonl'), encoding='utf-8') as fh:
            for ln in fh:
                try:
                    rec = json.loads(ln) if ln.strip() else None
                except ValueError:
                    rec = None
                if isinstance(rec, dict):
                    takes.append(rec)
    except OSError:
        pass
    m = re.search(r'^(.*[\\/]\.history[\\/]takes[\\/](\d{3}))[\\/]', os.path.abspath(prev))
    if m:
        own = _json(os.path.join(m.group(1), 'take.json'))
        line = [own] if isinstance(own, dict) else []
        line += [r for r in reversed(takes) if _num(r.get('take')) and r['take'] < int(m.group(2))]
    else:
        line = list(reversed(takes))
    for rec in line:
        if isinstance(rec.get('colour'), dict) and rec['colour'].get('policy'):
            return rec
    return line[0] if line else None


def colour_verdict(prev_found, span_found, take, rec):
    """Why a span may not be joined to a take as far as colour goes, or None. prev_found and span_found are what
    COL.check() found on the two files, `take` the previous take's ledger record, `rec` the span's record. Parts made
    under different encoder arguments are never joined: both files must probe as the policy, and the ledger and the
    span's receipt must say they were built on the one this build uses."""
    if prev_found:
        return ('the previous take is not on the delivery colour policy (%s). Build the film once with these scripts, then patch'
                % '; '.join(prev_found))
    take = take or {}
    pol = take['colour'].get('policy') if isinstance(take.get('colour'), dict) else None
    if pol != COL.POLICY_ID:
        return ('the take ledger %s for the previous take, and this build uses %s. A part made under other encoder arguments is not '
                'joined to a new one: build the film once with these scripts, then patch'
                % (('records colour policy %s' % pol) if pol else 'records no colour policy', COL.POLICY_ID))
    span_pol = rec['colour'].get('policy') if isinstance(rec.get('colour'), dict) else None
    if span_pol != COL.POLICY_ID or span_found:
        return 'the span was rendered with colour policy %s%s, not %s: render it again without RENDER_COLOUR' % (
            span_pol or 'unknown', (' (%s)' % '; '.join(span_found)) if span_found else '', COL.POLICY_ID)
    return None


def colour_block(P, prev, rec, span_file):
    """colour_verdict() for two files: the previous take and the span are probed, the take ledger is read."""
    if COL is None:
        return 'tools/colour.py did not load, so the colour of the two parts cannot be checked'
    try:
        prev_found = COL.check(COL.probe(prev))
        span_found = COL.check(COL.probe(span_file))
    except RuntimeError as e:
        return str(e)
    return colour_verdict(prev_found, span_found, take_record(P, prev), rec)


def _picture_steps(a, ka, b, kb, n, fps, size):
    """[(largest 16-pixel block, mean)] for n frame pairs: frame ka + j of file a against frame kb + j of file b, as
    the mean absolute luma difference in levels. ffmpeg takes the difference and averages it over the blocks."""
    bw, bh = max(1, size[0] // 16), max(1, size[1] // 16)
    seek = lambda k: (['-ss', '%.6f' % ((k - 0.5) / float(fps))] if k > 0 else [])
    r = _run(['ffmpeg', '-nostdin', '-v', 'error'] + seek(ka) + ['-i', a] + seek(kb) + ['-i', b, '-filter_complex',
              '[0:v]format=gray,setpts=PTS-STARTPTS[a];[1:v]format=gray,setpts=PTS-STARTPTS[b];[a][b]blend=all_mode=difference,scale=%d:%d:flags=area' % (bw, bh),
              '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'gray', '-'])
    out = []
    for j in range(len(r.stdout) // (bw * bh)):
        fr = r.stdout[j * bw * bh:(j + 1) * bw * bh]
        out.append((max(fr), sum(fr) / float(len(fr))))
    return out


def judge_exact(sh, ph, A, B, N):
    """The exact guard on two capture-hash lists alone: the span's (sh) and the previous take's (ph), for the range
    A .. B-1 of a film of N frames. Returns {'ok', 'why', 'before', 'after', 'inside', 'notes'}. Every frame the span
    rendered outside the range is compared; the two frames that touch the range must be there and must be equal."""
    fps = float(sh.get('fps') or 30)
    i0, i1 = int(sh['first_frame']), int(sh['first_frame']) + len(sh['md5'])
    p0, p1 = int(ph['first_frame']), int(ph['first_frame']) + len(ph['md5'])
    res = {'ok': False, 'why': '', 'before': None, 'after': None, 'inside': None, 'notes': []}

    def no(why):
        res['why'] = why
        return res
    if ph.get('quality') != sh.get('quality') or ph.get('fps') != sh.get('fps'):
        return no('the previous take was captured at JPEG quality %s and %s fps, the span at %s and %s: no capture can be the same'
                  % (ph.get('quality'), ph.get('fps'), sh.get('quality'), sh.get('fps')))
    for side, lo, hi in (('before', i0, A), ('after', B, i1)):
        c = compare_hashes(sh, ph, lo, hi)
        res[side] = {'frames': c['frames'], 'same': c['same'], 'differ': c['differ'][:8], 'cold': c['cold']}
        for f in c['cold']:
            res['notes'].append('frame %d (%s s) opens a render chunk in one of the two renders and differs: a cold seek against a stepped frame, not counted'
                                % (f, _clock(f, fps)))
    inside = compare_hashes(sh, ph, A, B)
    res['inside'] = {'frames': inside['frames'], 'changed': inside['frames'] - inside['same']}
    for side, f in (('before', A - 1), ('after', B)):
        if not 0 <= f < N:
            continue                                                      # the range starts or ends the film: nothing to keep on that side
        if not (i0 <= f < i1):
            return no('frame %d (%s s), the frame just %s the range, was not rendered: the span has no handle there' % (f, _clock(f, fps), side))
        if not (p0 <= f < p1):
            return no('the previous take\'s capture hashes do not reach frame %d (%s s), the frame just %s the range' % (f, _clock(f, fps), side))
        if f in res[side]['cold']:
            if f in (sh.get('chunk_starts') or []):            # the span's own chunk: another split moves it
                way = 'the span opens a render chunk on it. Render the span with another --workers count or other --handles'
            else:                                              # the previous take's chunk: nothing about the span moves it
                way = 'the previous take opened a render chunk on it. Pass --guard measured, or give a range whose edge is another cut'
            return no('frame %d (%s s), the frame just %s the range, differs and cannot be compared capture for capture (a cold seek in one render, '
                      'a step in the other): %s' % (f, _clock(f, fps), side, way))
    setup = lambda h: ', '.join('%s %s' % (k, h.get(k)) for k in ('chrome', 'gl', 'compositor_sync', 'shutter') if h.get(k) is not None)
    other_setup = any(ph.get(k) is not None and sh.get(k) is not None and ph.get(k) != sh.get(k) for k in ('chrome', 'gl', 'compositor_sync', 'shutter'))
    bad = [(side, res[side]['differ'][0]) for side in ('before', 'after') if res[side]['differ']]
    if bad:
        side, f = bad[0]
        outside = res['before']['frames'] + res['after']['frames']
        if other_setup and outside >= 2 and res['before']['same'] + res['after']['same'] == 0:
            return no('none of the %d frames outside the range is the capture the previous take has, and the two renders did not run in the same '
                      'setup (%s; the span: %s). Captures are the same only within one setup: render the previous take again in this one, or pass '
                      '--guard measured' % (outside, setup(ph), setup(sh)))
        return no('frame %d (%s s), %s the range, is not the frame the previous take has: the change reaches outside the range. '
                  'Widen the range to cover it, or build the film. If nothing was edited there, the scene does not draw that frame the same way '
                  'twice (after a seek and after a step, or in two renders): python gates/canary.py finds it' % (f, _clock(f, fps), side))
    if other_setup:
        res['notes'].append('the two renders did not run in the same setup (%s; the span: %s); the frames compared are identical all the same' % (setup(ph), setup(sh)))
    if not res['inside']['changed']:
        res['notes'].append('no frame inside the range differs from the previous take: the patch will show the same picture')
    res['ok'] = True
    return res


def guard(P, rec, previous=None, mode='exact'):
    """Do the frames just outside the range, rendered from the new scene, match the previous take? Returns
    {'ok', 'mode', 'previous', 'before', 'after', 'notes', 'why'}; nothing is written."""
    if mode not in GUARDS:
        raise Usage('--guard is exact or measured')
    project, fps, N = P['project'], float(rec['fps']), int(rec['film_frames'])
    A, B = rec['range']['first_frame'], rec['range']['first_frame'] + rec['range']['frames']
    i0, i1 = rec['render']['first_frame'], rec['render']['first_frame'] + rec['render']['frames']
    span_file = os.path.join(project, rec['file'])
    prev = previous_take(P, previous)
    res = {'ok': False, 'mode': mode, 'previous': _rel(project, prev), 'before': None, 'after': None, 'notes': [], 'why': ''}

    def no(why):
        res['why'] = why
        return res
    if not os.path.exists(span_file):
        return no('the span %s is not there' % rec['file'])
    if _num(P.get('frames')) and P['frames'] != N:
        return no('the span was rendered for a film of %d frames and the film now has %d: the clock moved since. Render the span again' % (N, P['frames']))
    if COL is None:
        return no('tools/colour.py did not load, so the colour of the two parts cannot be checked')
    try:
        pt, st = COL.probe(prev), COL.probe(span_file)
    except RuntimeError as e:
        return no(str(e))
    block = colour_verdict(COL.check(pt), COL.check(st), take_record(P, prev), rec)
    if block:
        return no(block)
    size = (st['width'], st['height'])
    if (pt['width'], pt['height']) != size:
        return no('the previous take is %dx%d, the span %dx%d' % (pt['width'], pt['height'], size[0], size[1]))

    def moved(frames):
        return no('the previous take has %s frames and the film now has %d: the clock moved, so its frames no longer stand where the new ones do. '
                  'Build the film' % (frames, N))
    need = [(side, f) for side, f in (('before', A - 1), ('after', B)) if 0 <= f < N]
    if not need:
        return no('the range is the whole film: there is nothing of the previous take to keep')
    for side, f in need:
        if not (i0 <= f < i1):
            return no('frame %d (%s s), the frame just %s the range, was not rendered: the span has no handle there' % (f, _clock(f, fps), side))

    if mode == 'exact':
        sh = load_hashes(os.path.join(project, rec.get('hashes') or '')) if rec.get('hashes') else None
        if sh is None or int(sh['first_frame']) != i0 or len(sh['md5']) != i1 - i0:
            return no('the span has no capture hashes of its own (%s): render it again' % (rec.get('hashes') or 'none recorded'))
        ph, why = hashes_of_take(prev)
        if ph is None:
            return no('%s. An exact guard compares capture hashes: build the previous take with RENDER_HASHES=1 (or render_frames.js --hashes), '
                      'or pass --guard measured to compare the decoded pictures instead' % why)
        if int(ph['first_frame']) != 0 or len(ph['md5']) != N:                 # the list is the file's own (its size was checked): it knows the frame count
            return moved(len(ph['md5']) if int(ph['first_frame']) == 0 else 'not all the')
        res.update(judge_exact(sh, ph, A, B, N))
        return res

    # measured: the decoded pictures of the handle frames on each side
    pi = RS.probe(prev)
    if pi['frames'] != N or abs(pi['fps'] - fps) > 1e-6:
        return moved(pi['frames']) if pi['frames'] != N else no('the previous take runs at %g fps, the span at %g' % (pi['fps'], fps))
    for side, lo, hi in (('before', max(i0, A - GUARD_RUN), A), ('after', B, min(i1, B + GUARD_RUN))):
        if hi <= lo:
            continue
        steps = _picture_steps(span_file, lo - i0, prev, lo, hi - lo, fps, size)
        if len(steps) != hi - lo:
            return no('the %d frames %s the range could not be read from both files' % (hi - lo, side))
        worst = max(range(len(steps)), key=lambda j: steps[j])
        res[side] = {'frames': len(steps), 'block': max(s[0] for s in steps), 'mean': round(max(s[1] for s in steps), 2)}
        if res[side]['block'] > BLOCK_MAX or res[side]['mean'] > MEAN_MAX:
            f = lo + worst
            return no('frame %d (%s s), %s the range, does not read as the previous take\'s frame: a 16-pixel block differs by %d levels '
                      '(limit %d), the frame by %.1f (limit %g). The change reaches outside the range: widen it, or build the film'
                      % (f, _clock(f, fps), side, steps[worst][0], BLOCK_MAX, steps[worst][1], MEAN_MAX))
    res['notes'].append('measured on decoded pictures, not capture for capture: a faint change spread over a large area would not be seen')
    res['ok'] = True
    return res


def patch_preflight(P, previous=None, mode='exact'):
    """What already rules a patch out before anything is rendered, or None: no previous take, a previous take off
    the colour policy or of another length, no capture hashes for an exact guard."""
    if COL is None:
        return 'tools/colour.py did not load, so the colour of the two parts cannot be checked'
    prev = previous_take(P, previous)
    try:
        found = COL.check(COL.probe(prev))
    except RuntimeError as e:
        return str(e)
    block = colour_verdict(found, [], take_record(P, prev), {'colour': {'policy': COL.POLICY_ID}})
    if block:
        return block
    if mode == 'exact':
        ph, why = hashes_of_take(prev)
        if ph is None:
            return ('%s. An exact guard compares capture hashes: build the previous take with RENDER_HASHES=1 (or render_frames.js --hashes), '
                    'or pass --guard measured to compare the decoded pictures instead' % why)
        frames = len(ph['md5']) if int(ph['first_frame']) == 0 else None
    else:
        frames = RS.probe(prev)['frames']
    if frames != P['frames']:
        return 'the previous take has %s frames and the film now has %d: the clock moved. Build the film' % (frames if frames is not None else 'not all the', P['frames'])
    return None


def guard_line(g):
    """One sentence for a guard result."""
    if not g['ok']:
        return 'guard   REFUSED  %s' % g['why']
    parts = []
    for side in ('before', 'after'):
        s = g.get(side)
        if not (s and s['frames']):
            continue
        if g['mode'] == 'exact':
            parts.append('%d frames %s%s' % (s['same'], side, (' (%d cold-seek frame%s not counted)' % (len(s['cold']), '' if len(s['cold']) == 1 else 's')) if s['cold'] else ''))
        else:
            parts.append('%d frames %s (block %d, mean %.1f)' % (s['frames'], side, s['block'], s['mean']))
    how = 'capture for capture, identical' if g['mode'] == 'exact' else 'measured as pictures, within encode noise'
    return 'guard   %s: %s the range are the frames of %s' % (how, ' and '.join(parts) or 'the frames beside', g['previous'])


# ------------------------------------------------------------------------------------------------ the patch
def assemble(prev, span_file, A, B, i0, N, fps, audio, out, comment, title):
    """previous picture up to frame A, the span's frames A .. B-1, previous picture from frame B: one encode on the
    delivery colour policy, with the sound of the whole film. Returns the pieces."""
    vf = COL.vf('video', src=prev)
    fps = float(fps)
    pieces = [p for p in (('previous', prev, 0, A, 0), ('span', span_file, A, B, i0), ('previous', prev, B, N, 0)) if p[3] > p[2]]
    ins, graph = [], []
    for n, (_, path, k0, k1, base) in enumerate(pieces):
        a, count = k0 - base, k1 - k0                                   # the frame of the file the piece starts on
        ins += (['-ss', '%.6f' % ((a - 0.5) / fps)] if a > 0 else []) + ['-t', '%.6f' % ((count - (0 if a > 0 else 0.5)) / fps), '-i', path]
        graph.append('[%d:v]trim=end_frame=%d,setpts=PTS-STARTPTS[p%d]' % (n, count, n))
    graph.append('%sconcat=n=%d:v=1:a=0[c]' % (''.join('[p%d]' % n for n in range(len(pieces))), len(pieces)))
    graph.append('[c]%s[v]' % vf)
    maps = ['-map', '[v]']
    if audio:
        ins += ['-i', audio]
        graph.append('[%d:a]%s,apad=whole_dur=%.6f,atrim=0:%.6f,asetpts=PTS-STARTPTS[a]' % (len(pieces), AUDIO_HEAD, N / fps, N / fps))
        maps += ['-map', '[a]', '-c:a', 'aac', '-b:a', '256k', '-ar', str(SR), '-ac', '2']
    enc = ['-c:v', 'libx264', '-preset', PATCH_PRESET, '-crf', PATCH_CRF] + COL.enc()

    def drop():                                                         # a patch that did not come out whole is not left behind
        try:
            os.remove(out)
        except OSError:
            pass
    try:
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y'] + ins + ['-filter_complex', ';'.join(graph)] + maps + ['-r', '%g' % fps] + enc
             + ['-t', '%.6f' % (N / fps), '-metadata', 'comment=' + comment, '-metadata', 'title=' + title, '-movflags', '+faststart', out])
    except RuntimeError:
        drop()
        raise
    got = _frames_of(out)
    if got != N:
        drop()
        raise RuntimeError('the assembled picture has %d frames, the film %d: nothing was kept' % (got, N))
    return [{'from': name, 'first_frame': k0, 'frames': k1 - k0} for name, _, k0, k1, _ in pieces]


def patch(P, rec, previous=None, mode='exact', audio='auto', log=print):
    """Guard, then assemble out/spans/<span>_patch.mp4. Returns the patch record; raises Refused when a rule says no."""
    project = P['project']
    g = guard(P, rec, previous, mode)
    if not g['ok']:
        raise Refused('no patch was assembled: ' + g['why'])
    log(guard_line(g))
    for n in g['notes']:
        log('        note: ' + n)
    prev = os.path.join(project, g['previous'])
    span_file = os.path.join(project, rec['file'])
    fps, N = rec['fps'], int(rec['film_frames'])
    A, B = rec['range']['first_frame'], rec['range']['first_frame'] + rec['range']['frames']
    kind, src, note = audio_source(P, audio)
    out = os.path.splitext(span_file)[0] + '_patch.mp4'
    try:
        os.remove(os.path.splitext(out)[0] + '.json')                     # the record of an earlier patch of this span goes with its file
    except OSError:
        pass
    comment = '%s assembled %s: frames %d to %d from %s, the rest from %s. Not a delivery.' % (MARK, P['name'], A, B - 1, os.path.basename(span_file), os.path.basename(prev))
    pieces = assemble(prev, span_file, A, B, rec['render']['first_frame'], N, fps, src, out, comment,
                      'Review patch %s to %s s (assembled, not a delivery)' % (_clock(A, fps), _clock(B, fps)))
    for p in pieces:
        p['file'] = _rel(project, prev if p['from'] == 'previous' else span_file)
    prec = {'kind': 'assembled', 'review_only': True, 'film': P['name'], 'fps': fps, 'frames': N, 'file': _rel(project, out), 'span': _rel(project, os.path.splitext(span_file)[0] + '.json'),
            'pieces': pieces, 'guard': g, 'audio': {'source': kind, 'file': _rel(project, src) if src else None, 'note': note},
            'colour': {'policy': COL.POLICY_ID, 'threads': COL.threads()}, 'on_cuts': bool(rec['range'].get('on_cuts')),
            'when': time.strftime('%Y-%m-%dT%H:%M:%S')}
    with open(os.path.splitext(out)[0] + '.json', 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(prec, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    log('patch   %s  %d frames: %s' % (prec['file'], N, ', '.join('%s %d to %d' % (p['from'], p['first_frame'], p['first_frame'] + p['frames'] - 1) for p in pieces)))
    if not rec['range'].get('on_cuts'):
        log('        note: the range was not widened to the cuts around it, so a join may sit inside a shot')
    log('        sound: %s%s' % ('none' if kind == 'none' else _rel(project, src), (' (%s)' % note) if note else ''))
    log('        review only: an assembled patch. The film that ships is one full render (python build_film.py); the identity gate then compares it with the previous one.')
    return prec


# ------------------------------------------------------------------------------------------------ commands
def plan_lines(P, pl, paths=None, audio='auto'):
    fps = pl['fps']
    r, w = pl['range'], pl['render']
    a, b = r['first_frame'], r['first_frame'] + r['frames']
    L = ['range   frames %d to %d of %d (%s to %s s), from %s%s' % (a, b - 1, pl['film_frames'], _clock(a, fps), _clock(b, fps), pl['by'],
                                                                   '; widened to the cuts around it' if (r['on_cuts'] and (a, b - a) != (r['asked']['first_frame'], r['asked']['frames'])) else ''),
         'render  frames %d to %d (%s to %s s): %g s handles, %d frames, %d worker%s' % (w['first_frame'], w['first_frame'] + w['frames'] - 1, _clock(w['first_frame'], fps),
                                                                                     _clock(w['first_frame'] + w['frames'], fps), w['handles'], w['frames'], w['workers'], '' if w['workers'] == 1 else 's'),
         'chunks  a cold seek at %s' % ', '.join('%s s (frame %d)' % (_clock(k, fps), k) for k in w['chunk_starts'])]
    if w['workers'] > P['workers']:
        L.append('        note: %d workers is more than film.json gives a build (%d); every worker is a browser page and an encoder' % (w['workers'], P['workers']))
    try:
        kind, src, note = audio_source(P, audio)
        L.append('sound   %s%s' % ('none' if kind == 'none' else _rel(P['project'], src), (' (%s)' % note) if note else ''))
    except Refused as e:
        L.append('sound   %s' % e)
    if paths:
        L.append('output  %s' % _rel(P['project'], paths['film']))
    return L


def cmd_plan(P, ns, log=print):
    tl = timeline(P)
    A, B, by = resolve_range(P, ns.range, ns.shots, ns.beat, tl)
    pl = make_plan(P, A, B, by, ns.handles, ns.workers, ns.patch, tl)
    paths = span_paths(P, pl)
    if ns.json:
        print(json.dumps(dict(pl, output=_rel(P['project'], paths['film'])), indent=1, sort_keys=True))
        return 0
    for line in plan_lines(P, pl, paths, getattr(ns, 'audio', 'auto')):
        log(line)
    log('command %s' % ' '.join(['node', 'render_frames.js'] + render_args(P, pl, _rel(P['project'], paths['picture']), _rel(P['project'], paths['hashes']))))
    log('nothing was started. The timeline was read as it is; `render` runs the plan step of the build first.')
    return 0


def cmd_render(P, ns, renderer=None, log=print):
    t_start = time.time()
    project = P['project']
    if ns.json:                                                           # --json prints the records and nothing else
        log = lambda *a: None
    if ns.audio in ('master', 'narration'):                               # a missing file is said before the render, not after it
        audio_source(P, ns.audio)
    renderer = renderer or renderer_cmd(P)                                # and so is a renderer that cannot render a range
    if ns.patch:                                                          # and a patch that cannot be made whatever the render shows
        why = patch_preflight(P, ns.previous, ns.guard)
        if why:
            raise Refused('the patch cannot be made, so nothing was rendered: %s. For the span alone, render without --patch' % why)
    with (stdout_to_stderr() if ns.json else contextlib.nullcontext()):   # the build's plan step and the lint print for themselves
        if not ns.no_plan:
            run_plan(P, log)
        if not ns.no_lint:
            run_lint(P, log)
    tl = timeline(P)
    A, B, by = resolve_range(P, ns.range, ns.shots, ns.beat, tl)
    pl = make_plan(P, A, B, by, ns.handles, ns.workers, ns.patch, tl)
    os.makedirs(P['spans'], exist_ok=True)
    for _ in range(100):                                                  # the working folder claims the take number
        paths = span_paths(P, pl)
        try:
            os.makedirs(paths['work'])
            break
        except FileExistsError:
            continue
    else:
        raise Refused('no free take number in %s' % _rel(project, P['spans']))
    for line in plan_lines(P, pl, paths, ns.audio):
        if not line.startswith(('sound', 'output')):                      # those two are said after the render, when they are known
            log(line)
    fps = P['fps']
    a, b = pl['range']['first_frame'], pl['range']['first_frame'] + pl['range']['frames']
    i0, nf = pl['render']['first_frame'], pl['render']['frames']
    try:
        receipt = render(P, pl, paths['picture'], paths['hashes'], renderer, log)
        kind, src, note = audio_source(P, ns.audio)
        if src:
            slice_audio(src, i0, i0 + nf, fps, paths['sound'], fade_in=i0 > 0, fade_out=i0 + nf < P['frames'])
        comment = '%s span %s: frames %d to %d of %d (range %d to %d), take %d. Not a delivery.' % (MARK, P['name'], i0, i0 + nf - 1, P['frames'], a, b - 1, paths['take'])
        mux(paths['picture'], paths['sound'] if src else None, paths['film'], fps, nf, comment,
            'Review span %s to %s s, take %d (not a delivery)' % (_clock(a, fps), _clock(b, fps), paths['take']))
    except (Refused, RuntimeError):
        for p in (paths['film'], paths['hashes']):                        # a span that failed leaves nothing behind
            if os.path.exists(p):
                os.remove(p)
        raise
    finally:
        shutil.rmtree(paths['work'], ignore_errors=True)
    sheet = None
    try:
        marks = [(a - 1, 'before  %s s' % _clock(a - 1, fps)), (a, 'first  %s s' % _clock(a, fps)), (b - 1, 'last  %s s' % _clock(b - 1, fps)), (b, 'after  %s s' % _clock(b, fps))]
        marks = [(k - i0, lab) for k, lab in marks if i0 <= k < i0 + nf]
        sheet = RS.strip(paths['film'], marks, paths['sheet'], title='%s  frames %d to %d of %d  take %d  review only' % (P['name'], a, b - 1, P['frames'], paths['take']), fps=fps)['file']
    except RuntimeError as e:
        log('        note: no frame sheet (%s)' % e)
    try:
        import takes as TK
        scene_md5 = TK.scene_md5(project, P['scene'])
    except Exception:
        scene_md5 = None
    rec = dict(pl, kind='span', review_only=True, take=paths['take'], file=_rel(project, paths['film']), hashes=_rel(project, paths['hashes']),
               sheet=_rel(project, sheet) if sheet else None, audio={'source': kind, 'file': _rel(project, src) if src else None, 'note': note, 'fade_ms': int(FADE_S * 1000)},
               colour=receipt.get('colour'), receipt=receipt, scene_md5=scene_md5, quality=QUALITY, when=time.strftime('%Y-%m-%dT%H:%M:%S'),
               wall_s=round(time.time() - t_start, 1))
    with open(paths['record'], 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(rec, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    log('span    %s  %d frames, %.1f s wall' % (rec['file'], nf, rec['wall_s']))
    log('        sound: %s%s' % ('none' if kind == 'none' else _rel(project, src), (' (%s)' % note) if note else ''))
    if sheet:
        log('        sheet: %s' % rec['sheet'])
    log('        review only: a span carries no credit and is never a delivery (python tools/span.py check FILE tells one from a film).')
    out = {'span': rec, 'patch': None}
    if ns.patch:
        try:
            out['patch'] = patch(P, rec, ns.previous, ns.guard, ns.audio, log)
        except Refused as e:
            if not ns.json:
                raise
            out['refused'] = str(e)                                       # --json: the span that was kept is still reported, with the reason
    if ns.json:
        print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=False))
    return 1 if out.get('refused') else 0


def _span_record(P, arg):
    p = arg if os.path.isabs(arg) else os.path.join(P['project'], arg)
    if not os.path.exists(p) and os.path.exists(os.path.join(P['spans'], arg)):
        p = os.path.join(P['spans'], arg)
    rec = read_record(p)
    if not rec or rec.get('kind') != 'span':
        raise Usage('%s is not a span made by `span.py render` (%s)' % (arg, 'it is a review patch' if rec else 'no record beside it'))
    whole = lambda d, *keys: isinstance(d, dict) and all(isinstance(d.get(k), int) and not isinstance(d.get(k), bool) for k in keys)
    if not (whole(rec.get('range'), 'first_frame', 'frames') and whole(rec.get('render'), 'first_frame', 'frames') and whole(rec, 'film_frames')
            and _num(rec.get('fps')) and rec['fps'] > 0 and isinstance(rec.get('file'), str)):
        raise Refused('the record beside %s is incomplete (it must state range, render, fps, film_frames and file): render the span again' % arg)
    return rec


def _where(project, p):
    """A path as it was given, or inside the project when it is not there as given."""
    q = os.path.join(project, p)
    return q if not os.path.isabs(p) and not os.path.exists(p) and os.path.exists(q) else p


def cmd_guard(P, ns, log=print):
    g = guard(P, _span_record(P, ns.span), ns.previous, ns.guard)
    if ns.json:
        print(json.dumps(g, indent=1, sort_keys=True))
    else:
        log(guard_line(g))
        for n in g['notes']:
            log('        note: ' + n)
    return 0 if g['ok'] else 1


def cmd_patch(P, ns, log=print):
    prec = patch(P, _span_record(P, ns.span), ns.previous, ns.guard, ns.audio, (lambda *a: None) if ns.json else log)
    if ns.json:
        print(json.dumps(prec, indent=1, sort_keys=True, ensure_ascii=False))
    return 0


def cmd_check(paths, log=print, project=None):
    bad = 0
    for given in paths:
        p = _where(project or os.getcwd(), given)
        if not os.path.exists(p):
            log('  ?     %s  not found' % given); bad += 1; continue
        why = review_only(p)
        log('  %s  %s%s' % ('REVIEW' if why else 'ok    ', given, ('  %s' % why) if why else ''))
        bad += 1 if why else 0
    return 1 if bad else 0


def cmd_hashes(a_path, b_path, log=print, project=None):
    a_path, b_path = _where(project or os.getcwd(), a_path), _where(project or os.getcwd(), b_path)
    a, b = load_hashes(a_path), load_hashes(b_path)
    for p, doc in ((a_path, a), (b_path, b)):
        if doc is None:
            log('span hashes: %s is not a list written by render_frames.js --hashes' % p)
            return 2
    c = compare_hashes(a, b)
    fps = float(a.get('fps') or 30)
    if not c['frames']:
        log('the two renders share no frame (%d to %d, and %d to %d)' % (a['first_frame'], a['first_frame'] + a['frames'] - 1, b['first_frame'], b['first_frame'] + b['frames'] - 1))
        return 1
    lo = max(a['first_frame'], b['first_frame'])
    log('%d frames in both (%d to %d): %d identical capture for capture' % (c['frames'], lo, lo + c['frames'] - 1, c['same']))
    for f in c['cold'][:8]:
        log('  frame %d (%s s) differs and opens a render chunk in one of the two: a cold seek against a stepped frame' % (f, _clock(f, fps)))
    for f in c['differ'][:8]:
        log('  frame %d (%s s) differs' % (f, _clock(f, fps)))
    if a.get('quality') != b.get('quality'):
        log('  the two were captured at JPEG quality %s and %s: no capture can be the same' % (a.get('quality'), b.get('quality')))
    return 0 if c['same'] == c['frames'] else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    if '--selftest-renderer' in argv:
        return _selftest_renderer([a for a in argv if a != '--selftest-renderer'])
    if '--selftest' in argv:
        return selftest()
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if argv else 2
    ap = argparse.ArgumentParser(prog='span.py', description=__doc__.split('\n\n')[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd')

    def common(p, ranged=False, guarded=False):
        p.add_argument('--project', default=os.getcwd())
        p.add_argument('--json', action='store_true')
        if ranged:
            p.add_argument('--range'); p.add_argument('--shots'); p.add_argument('--beat')
            p.add_argument('--handles', type=float, default=HANDLES); p.add_argument('--workers', type=int)
            p.add_argument('--patch', action='store_true')
        if guarded:
            p.add_argument('--previous'); p.add_argument('--guard', choices=GUARDS, default='exact')
            p.add_argument('--audio', choices=AUDIO, default='auto')
    common(sub.add_parser('plan'), ranged=True)
    r = sub.add_parser('render'); common(r, ranged=True, guarded=True)
    r.add_argument('--no-plan', action='store_true'); r.add_argument('--no-lint', action='store_true')
    for name in ('guard', 'patch'):
        p = sub.add_parser(name); common(p, guarded=True); p.add_argument('span')
    c = sub.add_parser('check'); c.add_argument('videos', nargs='+'); c.add_argument('--project', default=os.getcwd())
    h = sub.add_parser('hashes'); h.add_argument('a'); h.add_argument('b'); h.add_argument('--project', default=os.getcwd())
    try:
        ns = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if not ns.cmd:
        print(__doc__.split('\n\n')[0]); print('commands: plan, render, guard, patch, check, hashes, --selftest')
        return 2
    try:
        if ns.cmd == 'check':
            return cmd_check(ns.videos, project=ns.project)
        if ns.cmd == 'hashes':
            return cmd_hashes(ns.a, ns.b, project=ns.project)
        handles, workers = getattr(ns, 'handles', 0), getattr(ns, 'workers', None)
        if not (math.isfinite(handles) and handles >= 0) or (workers is not None and workers < 1):
            raise Usage('--handles is zero or more seconds, --workers one or more')
        P = load_project(ns.project)
        if workers is not None and workers > max(MAX_WORKERS, P['workers']):
            raise Usage('--workers %d: every worker is a browser page and an encoder. film.json gives a build %d; more than %d is not started'
                        % (workers, P['workers'], max(MAX_WORKERS, P['workers'])))
        return {'plan': cmd_plan, 'render': cmd_render, 'guard': cmd_guard, 'patch': cmd_patch}[ns.cmd](P, ns)
    except Usage as e:
        print('span: %s' % e)
        return 2
    except (Refused, RuntimeError) as e:
        print('span: REFUSED  %s' % e if isinstance(e, Refused) else 'span: %s' % e)
        return 1


# ------------------------------------------------------------------------------------------------ selftest
# A stand-in for the browser package, for the selftest only. A copy of render_frames.js beside it runs its real loop
# against pages that remember the time they were sent to and hand back the numbered JPEG of that frame. No browser.
_SELFTEST_BROWSER = r'''
const fs = require('fs'), path = require('path');
const DIR = process.env.STANDIN_FRAMES, FPS = parseInt(process.env.STANDIN_FPS || '30', 10), LOG = process.env.STANDIN_LOG;
global.requestAnimationFrame = cb => setTimeout(cb, 0);
global.document = { body: { classList: { remove() {} } }, fonts: { ready: Promise.resolve(), forEach() {} }, createElement: () => ({ getContext: () => null }) };
let pages = 0;
class Page {
  constructor() {
    this.id = pages++; this.t = null;
    this.win = { __seek: t => { this.t = t; if (LOG) fs.appendFileSync(LOG, 'seek ' + this.id + ' ' + t + String.fromCharCode(10)); }, __step: t => { this.t = t; } };
  }
  on() {} setDefaultNavigationTimeout() {}
  async setViewport() {} async goto() {} async close() {}
  async evaluate(fn, arg) { global.window = this.win; return fn(arg); }
  async screenshot(o) {
    const k = Math.round((this.t || 0) * FPS);
    if (o.type === 'png') return Buffer.from('frame ' + k);
    return fs.readFileSync(path.join(DIR, 'f_' + String(k).padStart(3, '0') + '.jpg'));
  }
}
const browser = { newPage: async () => new Page(), version: async () => 'stand-in/1.0', close: async () => {}, process: () => null };
module.exports = { launch: async () => browser, executablePath: async () => '' };
'''


def _selftest_renderer(argv):
    """Stands in for render_frames.js in the selftest: the same command line and receipt, frames drawn here and not in
    a browser. The scene file is a small JSON: grounds per first frame, a `changed` stretch that gets one more element,
    `cold` (the first frame of a chunk differs by one pixel), `fail`, `policy`."""
    args = list(argv)

    def take(name):
        if name not in args:
            return None
        i = args.index(name)
        v = args[i + 1]
        del args[i:i + 2]
        return v
    frm, to, hashes = take('--from'), take('--to'), take('--hashes')
    scene, out, dur, fps, quality, workers = args[0], args[1], float(args[2]), int(args[3]), int(args[4]), int(args[5])
    with open(scene.split('?')[0], encoding='utf-8') as fh:
        spec = json.load(fh)
    N = js_round(dur * fps)
    i0 = max(0, min(N, js_round(float(frm) * fps))) if frm is not None else 0
    i1 = max(0, min(N, js_round(float(to) * fps))) if to is not None else N
    ranged = frm is not None or to is not None
    nf = i1 - i0
    w, h = spec['w'], spec['h']
    starts = chunk_starts(i0, i1, workers) if ranged else [js_round(k * N / float(workers)) for k in range(workers)]
    grounds = {int(k): tuple(v) for k, v in spec['grounds'].items()}
    keys = sorted(grounds)
    old = spec.get('policy') == '5.2.6'
    if spec.get('fail'):
        print(json.dumps({'out': out, 'frames': nf, 'errors': ['PAGEERROR[0] the scene threw'], 'range': None}))
        return 2
    chain, tags = (COL.legacy_526(w, h) if old else (COL.vf('rgb'), COL.enc()))
    ff = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (w, h), '-r', str(fps), '-i', '-', '-vf', chain,
                           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '17'] + tags + ['-g', '30', out], stdin=subprocess.PIPE)
    md5 = []
    box = bytes((229, 107, 94)) * 60
    for k in range(i0, i1):
        px = bytearray(RS._selftest_frame(k, w, h, grounds[max(x for x in keys if x <= k)]))
        ch = spec.get('changed')
        if ch and ch[0] <= k < ch[1]:                                      # the edit: one more element, in these frames only
            for y in range(h - 40, h - 20):
                o = (y * w + w - 90) * 3
                px[o:o + len(box)] = box
        if spec.get('cold') and k in starts:
            o = ((h - 2) * w + 2) * 3
            px[o:o + 3] = b'\xff\xff\xff'
        md5.append(hashlib.md5(px).hexdigest())
        ff.stdin.write(px)
    ff.stdin.close()
    if ff.wait() != 0:
        return 3
    colour = {'policy': '5.2.6' if old else COL.POLICY_ID, 'threads': None if old else COL.threads()}
    if hashes:
        with open(hashes, 'w', encoding='utf-8') as fh:
            json.dump({'kind': 'capture-hashes', 'fps': fps, 'quality': quality, 'first_frame': i0, 'frames': nf, 'film_frames': N, 'chunk_starts': starts, 'shutter': 0,
                       'chrome': 'none', 'gl': 'software', 'compositor_sync': 'on', 'colour': colour, 'bytes': os.path.getsize(out), 'md5': md5}, fh)
    rec = {'out': out, 'frames': nf, 'rendered': nf, 'probed': str(nf), 'fps': fps, 'seconds': nf / float(fps), 'workers': len(starts), 'chrome': 'none', 'gl': 'software',
           'gl_renderer': 'none', 'compositor_sync': 'on', 'shutter': None, 'colour': colour, 'errors': [], 'wall_s': 0}
    if ranged:
        rec['range'] = {'from': i0 / float(fps), 'to': i1 / float(fps), 'first_frame': i0, 'frames': nf, 'film_frames': N}
    print('[w0] frame %d/%d' % (i0, N))
    print(json.dumps(rec))
    return 0


def _selftest_project(d, changed=None, cold=False, policy=None, fail=False):
    """A film project small enough to render here: 10 s at 30 fps, three shots between two cards."""
    for sub in ('out', 'vo', 'scenes'):
        os.makedirs(os.path.join(d, sub), exist_ok=True)

    def put(rel, text):                                                    # a file whose text is the same keeps its time
        path = os.path.join(d, rel)
        if os.path.exists(path):
            with open(path, encoding='utf-8') as fh:
                if fh.read() == text:
                    return
        with open(path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
    put('film.json', json.dumps({'name': 'film', 'fps': 30, 'workers': 3, 'scene': 'scenes/film.html', 'output': 'out/film.mp4'}))
    put('vo/film_phases.json', json.dumps({'total': 6.4, 'phases': [{'name': 'hook', 'start': 0.0, 'dur': 1.8}, {'name': 'nb', 'start': 2.0, 'dur': 1.9},
                                                                    {'name': 'ask', 'start': 4.0, 'dur': 1.8}, {'name': 'close', 'start': 6.0, 'dur': 0.4}]}))
    put('out/timeline.json', json.dumps({'total': 6.4, 'cuts': [2.0, 4.0, 6.0, 8.0], 'seams': [], 'sync': [],
                                         'shots': [{'clip': 'nb', 't0': 2.0, 't1': 4.0}, {'clip': 'ask', 't0': 4.0, 't1': 6.0}, {'clip': 'answer', 't0': 6.0, 't1': 8.0}]}))
    put('scenes/film.html', json.dumps({'w': 320, 'h': 180, 'changed': changed, 'cold': cold, 'policy': policy, 'fail': fail,
                                        'grounds': {'0': [20, 40, 60], '60': [200, 200, 200], '120': [90, 30, 30], '180': [30, 90, 40], '240': [20, 40, 60]}}))
    put('STORYBOARD.md', '---\ntitle: Monday, answered.\n---\n\n## Beat 01 - The old way (0.0-2.0, ~2 s)\n- phase: hook\n\n## Beat 02 - The notebook (2.0-4.0, ~2 s)\n- phase: nb\n\n'
                         '## Beat 03 - The question (4.0-6.0, ~2 s)\n- phase: ask\n\n## Beat 04 - Close (6.0-6.4, ~0.4 s)\n- phase: close\n')
    put('build_film.py', 'import os\nHERE = os.path.dirname(os.path.abspath(__file__))\nTAIL = 3.6\n\n\ndef plan():\n'
                         '    open(os.path.join(HERE, "out", "plan_ran.txt"), "a").write("x")\n'
                         '    if os.path.exists(os.path.join(HERE, "out", "say")):          # a build prints what it does\n'
                         '        print("[0/7] plan: the plan step of the build")\n')
    return d


def selftest():
    import contextlib, io, wave
    from concurrent.futures import ThreadPoolExecutor
    t_start = time.time()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    def refused(fn):
        try:
            fn()
            return ''
        except (Refused, Usage) as e:
            return '%s: %s' % (type(e).__name__, e)

    # ---- frame arithmetic (no ffmpeg, no node)
    t(js_round(2.5) == 3 and js_round(397.5) == 398 and js_round(0.49999) == 0 and chunk_starts(0, 1193, 3) == [0, 398, 795] and chunk_starts(300, 361, 3) == [300, 320, 341]
      and chunk_starts(30, 32, 3) == [30, 31], 'rounding and the chunk split are the renderer\'s (half goes up; 1193 frames in three chunks start at 0, 398, 795)')
    P0 = {'name': 'film', 'fps': 30, 'frames': 300, 'workers': 3, 'phases': {'total': 6.4, 'phases': []}, 'cfg': {}, 'project': '.', 'spans': os.path.join('.', 'out', 'spans'), 'seconds': 10.0, 'scene': 'scenes/film.html'}
    tl0 = {'cuts': [2.0, 4.0, 6.0, 8.0], 'shots': [{'clip': 'nb', 't0': 2.0, 't1': 4.0}, {'clip': 'ask', 't0': 4.0, 't1': 6.0}, {'clip': 'answer', 't0': 6.0, 't1': 8.0}]}
    t(resolve_range(P0, rng='4.2,5.8') == (126, 174, 'range 4.2 to 5.8 s') and resolve_range(P0, shots='2-3', tl=tl0)[:2] == (120, 240) and resolve_range(P0, shots='2', tl=tl0)[:2] == (120, 180)
      and resolve_range(P0, rng='9.5,99')[:2] == (285, 300), 'a range in seconds or in shots becomes frames; it is clamped to the film')
    t('Usage' in refused(lambda: resolve_range(P0, rng='5,5')) and 'Usage' in refused(lambda: resolve_range(P0, rng='4', shots='2', tl=tl0)) and 'Usage' in refused(lambda: resolve_range(P0))
      and 'has 3 shots' in refused(lambda: resolve_range(P0, shots='7', tl=tl0)) and 'Usage' in refused(lambda: resolve_range(P0, rng='12,14')),
      'an empty range, two kinds of range at once, none, a shot that is not there and a range past the end are usage errors')
    pl = make_plan(P0, 126, 174, 'range', tl=tl0)
    t((pl['render']['first_frame'], pl['render']['frames'], pl['render']['workers'], pl['render']['chunk_starts']) == (96, 108, 1, [96]) and pl['range']['on_cuts'] is False
      and pl['guard_frames'] == [125, 174] and make_plan(P0, 120, 180, 'beat 03', tl=tl0)['range']['on_cuts'] is True,
      'plan: 1 s handles on both sides, one worker for a short range, the two guard frames named, and whether both edges sit on a cut')
    plp = make_plan(P0, 126, 174, 'range', patch=True, tl=tl0)
    t((plp['range']['first_frame'], plp['range']['frames']) == (120, 60) and plp['range']['asked'] == {'first_frame': 126, 'frames': 48} and plp['render']['first_frame'] == 90
      and plp['guard_frames'] == [119, 180] and plp['range']['on_cuts'] is True, 'plan --patch: the range is widened to the cuts around it (4.2 to 5.8 s becomes 4 to 6 s)')
    edge = make_plan(P0, 0, 60, 'range', patch=True, tl=tl0)
    t((edge['render']['first_frame'], edge['render']['frames'], edge['guard_frames']) == (0, 90, [60]) and make_plan(P0, 240, 300, 'range', handles=0.5)['render']['frames'] == 75,
      'a range at the start or the end of the film has a handle on one side only')
    many = make_plan(P0, 60, 240, 'range', handles=1.0, workers=3, patch=True, tl=tl0)
    t(many['render']['workers'] == 3 and not set(many['guard_frames']) & set(many['render']['chunk_starts'])
      and make_plan(P0, 61, 239, 'range', handles=0.0334, workers=2)['render']['chunk_starts'] == [60, 150],
      'workers are kept when no chunk opens on a guard frame')
    onguard = make_plan(dict(P0, frames=600), 100, 200, 'range', handles=100 / 30.0, workers=3)    # frames 0 .. 299 in three chunks open on 0, 100 and 200
    clamped = make_plan(dict(P0, frames=600), 50, 100, 'range', handles=100 / 30.0, workers=2)     # frames 0 .. 199 in two chunks open on 0 and 100
    clear = make_plan(dict(P0, frames=600), 100, 150, 'range', handles=50 / 30.0, workers=4)       # frames 50 .. 199 in four: 50, 88, 125, 163
    t(onguard['guard_frames'] == [99, 200] and onguard['render']['workers'] == 2 and onguard['render']['chunk_starts'] == [0, 150] and clamped['render']['workers'] == 1
      and clear['render']['workers'] == 4 and clear['render']['chunk_starts'] == [50, 88, 125, 163],
      'a worker is dropped when a chunk would open on a guard frame (frames 0 to 299 in three chunks open on 200, the frame after the range; two do not)')
    t('needs handles' in refused(lambda: make_plan(P0, 126, 174, 'range', handles=0.0, patch=True, tl=tl0)) and 'whole film' in refused(lambda: make_plan(P0, 10, 290, 'range', patch=True, tl={}))
      and make_plan(P0, 126, 174, 'range', handles=0.0)['render']['frames'] == 48, 'a patch without handles and a patch of the whole film are refused; a plain span may have no handles')

    # ---- the exact guard on capture-hash lists made up here (no file is read): what must pass and what must not
    def lists(changed=(), i0=90, i1=210, starts=(90,), quality=96, film=300):
        full = {'kind': 'capture-hashes', 'fps': 30, 'quality': 96, 'first_frame': 0, 'frames': film, 'chunk_starts': [0, 100, 200], 'md5': ['f%03d' % k for k in range(film)]}
        part = {'kind': 'capture-hashes', 'fps': 30, 'quality': quality, 'first_frame': i0, 'frames': i1 - i0, 'chunk_starts': list(starts),
                'md5': [('x%03d' if k in changed else 'f%03d') % k for k in range(i0, i1)]}
        return part, full
    edit = set(range(130, 170))
    j = judge_exact(*lists(edit), 120, 180, 300)
    c = compare_hashes(*lists(edit))
    t(j['ok'] and j['before'] == {'frames': 30, 'same': 30, 'differ': [], 'cold': []} and j['after']['same'] == 30 and j['inside'] == {'frames': 60, 'changed': 40} and not j['notes']
      and (c['frames'], c['same'], c['differ'][0], c['differ'][-1], c['cold']) == (120, 80, 130, 169, []),
      'exact guard: an edit inside the range passes; the 30 frames before and the 30 after are the previous take\'s captures, 40 inside changed')
    jb, ja = judge_exact(*lists(set(range(110, 170))), 120, 180, 300), judge_exact(*lists(set(range(130, 185))), 120, 180, 300)
    t(not jb['ok'] and 'frame 110 (3.667 s), before the range, is not the frame the previous take has' in jb['why'] and 'reaches outside the range' in jb['why'] and jb['before']['same'] == 20
      and not ja['ok'] and 'frame 180 (6.000 s), after the range' in ja['why'],
      'exact guard: an edit that starts 10 frames before the range, or ends 5 after it, is refused and the first frame that differs is named')
    jc = judge_exact(*lists(edit | {90, 150}, starts=(90, 150)), 120, 180, 300)        # the span's two chunks open on 90 and 150
    jp = judge_exact(*lists(edit | {100}), 120, 180, 300)                              # the previous take's second chunk opens on 100
    jx = judge_exact(*lists(edit | {100}, starts=(90, 100)), 120, 180, 300)            # both renders open a chunk on 100: two cold seeks, comparable
    t(jc['ok'] and jc['before']['cold'] == [90] and jc['before']['same'] == 29 and any('frame 90 (3.000 s)' in n and 'cold seek' in n for n in jc['notes'])
      and jp['ok'] and jp['before']['cold'] == [100] and not jx['ok'] and 'frame 100 (3.333 s), before the range' in jx['why'],
      'exact guard: a frame that opens a render chunk in one of the two renders and differs is named and not counted; one that opens a chunk in both is counted')
    jt = judge_exact(*lists(edit | {119}, i0=119, i1=181, starts=(119,)), 120, 180, 300)
    jt_ok = judge_exact(*lists(edit, i0=119, i1=181, starts=(119,)), 120, 180, 300)
    jt_prev = judge_exact(*lists(set(range(130, 170)) | {200}, i0=90, i1=230), 120, 200, 300)       # the previous take's third chunk opens on 200, the frame after this range
    t(not jt['ok'] and 'frame 119 (3.967 s), the frame just before the range, differs and cannot be compared' in jt['why'] and 'the span opens a render chunk on it' in jt['why']
      and '--workers' in jt['why'] and jt_ok['ok'] and jt_ok['before']['same'] == 1
      and not jt_prev['ok'] and 'frame 200 (6.667 s), the frame just after the range' in jt_prev['why'] and 'the previous take opened a render chunk on it' in jt_prev['why']
      and '--guard measured' in jt_prev['why'] and '--workers' not in jt_prev['why'],
      'exact guard: a handle of one frame is enough when that frame is the previous take\'s; when it differs and opened a chunk, the guard does not pass on it, '
      'and says which of the two renders opened the chunk and what moves it')
    jq, jn = judge_exact(*lists(edit, quality=90), 120, 180, 300), judge_exact(*lists(()), 120, 180, 300)
    js_, jh = judge_exact(*lists(set(range(10, 50)), i0=0, i1=90, starts=(0,)), 0, 60, 300), judge_exact(*lists(edit, i0=120, i1=180, starts=(120,)), 120, 180, 300)
    jr = judge_exact(*lists(edit, film=150), 120, 180, 300)
    t(not jq['ok'] and 'JPEG quality 96' in jq['why'] and jn['ok'] and any('no frame inside the range differs' in n for n in jn['notes']) and js_['ok'] and js_['before']['frames'] == 0
      and js_['after']['same'] == 30 and not jh['ok'] and 'was not rendered' in jh['why'] and not jr['ok'] and 'do not reach frame 180' in jr['why'],
      'exact guard: another JPEG quality, a span without handles and a previous list that stops short are refused; a range at the start of the film needs the frame after it only')
    browsers = lambda part, full, a, b: (dict(part, chrome=a, gl='software'), dict(full, chrome=b, gl='software'))
    jv = judge_exact(*browsers(*lists(set(range(90, 210))), 'Chrome/131', 'Chrome/133'), 120, 180, 300)      # every capture differs, and so does the browser
    jw = judge_exact(*browsers(*lists(set(range(90, 210))), 'Chrome/131', 'Chrome/131'), 120, 180, 300)      # every capture differs in one browser: the scene changed
    jy = judge_exact(*browsers(*lists(edit), 'Chrome/131', 'Chrome/133'), 120, 180, 300)                     # the captures agree across two browsers
    t(not jv['ok'] and 'did not run in the same setup' in jv['why'] and 'chrome Chrome/133' in jv['why'] and '--guard measured' in jv['why']
      and not jw['ok'] and 'reaches outside the range' in jw['why'] and jy['ok'] and any('did not run in the same setup' in n for n in jy['notes']),
      'exact guard: when no capture agrees and the two renders ran in different browsers, the refusal names the setup, not the scene; in one browser it names the frame')

    have_ff = bool(shutil.which('ffmpeg') and shutil.which('ffprobe'))
    node, rjs = shutil.which('node'), os.path.join(os.path.dirname(HERE), 'render_frames.js')
    d = tempfile.mkdtemp(prefix='span_selftest_')
    try:
        # ---- render_frames.js --plan: no browser. Without a range the plan is the 5.2.6 one; with RENDER_COLOUR=5.2.6 so are the encoder's words
        if node and os.path.exists(rjs) and COL is not None:
            base_env = {k: v for k, v in os.environ.items() if k not in ('RENDER_COLOUR', 'RENDER_HASHES', 'FILM_ENCODE_THREADS', 'RENDER_SHUTTER', 'RENDER_SHUTTER_WINDOWS')}
            film_args = ['scenes/film.html', 'out/seg_film.mp4', '39.767', '30', '96', '3']

            def rplan(job):
                extra, env, pos = job
                r = subprocess.run([node, rjs] + (pos or film_args) + ['--plan'] + extra, cwd=d, capture_output=True, text=True, env=dict(base_env, **(env or {})))
                return r.returncode, (json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip().startswith('{') else {}), r.stderr
            rates = {'r25': ('12.34', 25), 'r60': ('7.017', 60), 'r24': ('100.5', 24)}
            jobs = {'full': ([], None, None), 'old': ([], {'RENDER_COLOUR': '5.2.6'}, None), 'range': (['--from', '10', '--to', '12.0333', '--hashes', 'out/spans/x.frames.json'], None, None),
                    'from': (['--from', '38'], None, None), 'two': (['--to', '0.05'], None, None), 'clamp': (['--from', '-4', '--to', '900'], None, None),
                    'empty': (['--from', '5', '--to', '5'], None, None), 'word': (['--from', 'soon'], None, None), 'env': ([], {'RENDER_HASHES': '1', 'FILM_ENCODE_THREADS': '8'}, None)}
            for key, (dur, rate) in rates.items():
                jobs[key] = (['--from', '1.234', '--to', '6.789'], None, ['scenes/film.html', 'out/x.mp4', dur, str(rate), '96', '4'])
            with ThreadPoolExecutor(max_workers=4) as pool:
                got = dict(zip(jobs, pool.map(rplan, list(jobs.values()))))
            legacy_526 = ['-hide_banner', '-loglevel', 'error', '-y', '-f', 'image2pipe', '-framerate', '30', '-vcodec', 'mjpeg', '-i', '-',
                          '-vf', 'scale=1920:1080:flags=lanczos:in_range=pc:out_range=tv,format=yuv420p', '-color_range', 'tv', '-r', '30', '-c:v', 'libx264',
                          '-preset', 'medium', '-crf', '17', '-pix_fmt', 'yuv420p', '-g', '30', '<part>.mp4']
            rc, full, _ = got['full']
            n526 = 1193
            t(rc == 0 and full['frames'] == n526 and full['range'] is None and full['workers'] == 3 and full['hashes'] is None
              and [(c['first_frame'], c['frames']) for c in full['chunks']] == [(js_round(k * n526 / 3.0), js_round((k + 1) * n526 / 3.0) - js_round(k * n526 / 3.0)) for k in range(3)]
              and [c['seek'] for c in full['chunks']] == [0, 398 / 30.0, 795 / 30.0],
              'renderer, no range: the 5.2.6 plan (1193 frames, chunks at 0, 398, 795, no range in the receipt, no hash list)')
            rc, old, _ = got['old']
            t(rc == 0 and old['ffmpeg'] == legacy_526 and old['colour'] == {'policy': '5.2.6', 'threads': None} and old['chunks'] == full['chunks'],
              'renderer, no range, RENDER_COLOUR=5.2.6: the encoder command is the 5.2.6 one word for word, so the same frames give the same bytes')
            want = legacy_526[:12] + ['-vf', COL.vf('jpeg', 1920, 1080), '-r', '30', '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc(COL.THREADS) + ['-g', '30', '<part>.mp4']
            t(full['ffmpeg'] == want and full['colour'] == {'policy': COL.POLICY_ID, 'threads': COL.THREADS} and COL.twin()['policy'] == full['colour']['policy'],
              'renderer, no range, as shipped: the same command with the colour policy\'s filter and arguments (tools/colour.py), nothing else changed')
            rc, rg, _ = got['range']
            t(rc == 0 and rg['range'] == {'from': 10, 'to': 361 / 30.0, 'first_frame': 300, 'frames': 61, 'film_frames': 1193} and rg['frames'] == 61 and rg['hashes'] == 'out/spans/x.frames.json'
              and [c['first_frame'] for c in rg['chunks']] == chunk_starts(300, 361, 3) and [c['seek'] for c in rg['chunks']] == [k / 30.0 for k in chunk_starts(300, 361, 3)]
              and sum(c['frames'] for c in rg['chunks']) == 61 and rg['ffmpeg'] == full['ffmpeg'],
              'renderer --from 10 --to 12.0333: frames 300 to 360, three chunks, each opening with a seek at its absolute film time; the same encoder command')
            (rc1, a1, _), (rc2, a2, _), (rc3, a3, _) = got['from'], got['two'], got['clamp']
            t(rc1 == 0 and (a1['range']['first_frame'], a1['frames']) == (1140, 53) and rc2 == 0 and (a2['frames'], a2['workers'], len(a2['chunks'])) == (2, 2, 2)
              and rc3 == 0 and (a3['range']['first_frame'], a3['frames']) == (0, 1193) and a3['chunks'] == full['chunks'],
              'renderer: --from alone runs to the end, a range of two frames gets two workers, a range past both ends is clamped to the film')
            (rc4, _, e4), (rc5, _, e5), (rc6, a6, _) = got['empty'], got['word'], got['env']
            t(rc4 == 1 and 'empty range' in e4 and rc5 == 1 and '--from takes seconds' in e5 and rc6 == 0 and a6['hashes'] == 'out/seg_film.frames.json'
              and a6['colour']['threads'] == 8 and a6['ffmpeg'][a6['ffmpeg'].index('-threads') + 1] == '8',
              'renderer: an empty range and a range that is not a number exit 1; RENDER_HASHES=1 names the list beside the output; FILM_ENCODE_THREADS is honoured')
            ok_rate = True
            for key, (dur, rate) in rates.items():
                doc = got[key][1]
                n_ = js_round(float(dur) * rate)
                i0_, i1_ = js_round(1.234 * rate), min(n_, js_round(6.789 * rate))
                ok_rate = ok_rate and bool(doc) and [c['first_frame'] for c in doc['chunks']] == chunk_starts(i0_, i1_, 4) and doc['range']['first_frame'] == i0_ and doc['frames'] == i1_ - i0_
            t(ok_rate, 'chunk_starts() here gives the renderer\'s split at 24, 25 and 60 fps too')

            # ---- the renderer's own loop, run against a stand-in for the browser: 30 numbered frames, whole and as a range
            if have_ff:
                rf = os.path.join(d, 'rf')
                os.makedirs(os.path.join(rf, 'node_modules', 'puppeteer')); os.makedirs(os.path.join(rf, 'frames'))
                shutil.copy2(rjs, os.path.join(rf, 'render_frames.js'))                # beside its stand-in, so that no installed browser package is found first
                with open(os.path.join(rf, 'node_modules', 'puppeteer', 'index.js'), 'w', encoding='utf-8') as fh:
                    fh.write(_SELFTEST_BROWSER)
                _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=s=320x180:r=30', '-frames:v', '30', '-start_number', '0', '-q:v', '2',
                      '-pix_fmt', 'yuvj420p', os.path.join(rf, 'frames', 'f_%03d.jpg')])
                want_md5 = []
                for k in range(30):
                    with open(os.path.join(rf, 'frames', 'f_%03d.jpg' % k), 'rb') as fh:
                        want_md5.append(hashlib.md5(fh.read()).hexdigest())

                def rrun(job):
                    # each render in a folder of its own: the renderer keeps its concat list in the folder of its output
                    name, args, env = job
                    log = os.path.join(rf, name + '.seeks')
                    e = dict(base_env, STANDIN_FRAMES=os.path.join(rf, 'frames'), STANDIN_LOG=log, **env)
                    r = subprocess.run([node, os.path.join(rf, 'render_frames.js'), 'scene.html', '%s/film.mp4' % name, '1.0', '30', '96'] + args + ['--hashes', '%s/film.frames.json' % name],
                                       cwd=rf, capture_output=True, text=True, env=e)
                    last = [ln for ln in r.stdout.splitlines() if ln.startswith('{') and '"frames"' in ln]
                    seeks = sorted(set(float(ln.split()[2]) for ln in open(log))) if os.path.exists(log) else []
                    return r.returncode, (json.loads(last[-1]) if last else {}), seeks, r.stderr

                def holds(fn):                                             # a check on a render that failed is a FAIL, not a crash
                    try:
                        return bool(fn())
                    except Exception:
                        return False
                with ThreadPoolExecutor(max_workers=2) as pool:
                    whole, part = pool.map(rrun, [('whole', ['3'], {}), ('part', ['2', '--from', '0.4', '--to', '0.8'], {'RENDER_COLOUR': '5.2.6'})])
                wh, ph_ = load_hashes(os.path.join(rf, 'whole', 'film.frames.json')), load_hashes(os.path.join(rf, 'part', 'film.frames.json'))
                wfile, pfile_ = os.path.join(rf, 'whole', 'film.mp4'), os.path.join(rf, 'part', 'film.mp4')
                t(holds(lambda: whole[0] == 0 and wh['md5'] == want_md5 and wh['chunk_starts'] == [0, 10, 20] and whole[2] == [0.0, 10 / 30.0, 20 / 30.0] and wh['bytes'] == os.path.getsize(wfile)
                        and 'range' not in whole[1] and (whole[1]['frames'], whole[1]['rendered'], whole[1]['probed'], whole[1]['workers']) == (30, 30, '30', 3)
                        and whole[1]['colour'] == {'policy': COL.POLICY_ID, 'threads': COL.THREADS} and whole[1]['hashes'] == 'whole/film.frames.json' and COL.check(COL.probe(wfile)) == []
                        and not os.path.exists(os.path.join(rf, 'whole', 'concat_parts.txt'))),
                  'the renderer\'s loop on a stand-in browser, no range: 30 frames in three chunks, frame i captured at i / 30 s, the film on the colour policy, one hash a frame (%s)' % (whole[3].strip()[-120:] or 'clean'))
                t(holds(lambda: part[0] == 0 and ph_['first_frame'] == 12 and ph_['md5'] == want_md5[12:24] and ph_['chunk_starts'] == [12, 18] and part[2] == [0.4, 0.6]
                        and part[1].get('range') == {'from': 0.4, 'to': 0.8, 'first_frame': 12, 'frames': 12, 'film_frames': 30} and (part[1]['frames'], part[1]['probed']) == (12, '12')
                        and RS.probe(pfile_)['frames'] == 12 and compare_hashes(wh, ph_) == {'frames': 12, 'same': 12, 'differ': [], 'cold': []}),
                  'the same loop with --from 0.4 --to 0.8: frames 12 to 23, each chunk opened by a seek at its film time (0.4 s, 0.6 s); every capture is the capture of the whole render (12 of 12) (%s)'
                  % (part[3].strip()[-120:] or 'clean'))
                old_tags = COL.check(COL.probe(pfile_)) if os.path.exists(pfile_) else []
                t(holds(lambda: part[1]['colour'] == {'policy': '5.2.6', 'threads': None} and old_tags[0].startswith('SD matrix')),
                  'RENDER_COLOUR=5.2.6 on the same loop writes the film 5.2.6 wrote: %s' % ('; '.join(old_tags) or 'no finding'))
        else:
            print('  note  node, render_frames.js or tools/colour.py not found: the renderer plan checks were not run (skipped)')

        if not have_ff or COL is None:
            print('  note  %s: the film checks were not run (skipped)' % ('ffmpeg / ffprobe not on PATH' if not have_ff else 'tools/colour.py did not load'))
            print('span selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
            return 0 if ok else 1

        stub = [sys.executable, os.path.abspath(__file__), '--selftest-renderer']
        quiet = lambda *a: None

        class NS(object):
            def __init__(self, **kw):
                self.range = self.shots = self.beat = self.workers = self.previous = None
                self.handles, self.patch, self.audio, self.guard, self.no_plan, self.no_lint, self.json = HANDLES, False, 'auto', 'exact', False, False, False
                self.__dict__.update(kw)

        def codes(film, ks):
            """[(the frame number drawn on the frame, the brightness where the edit sits)] for frames ks of a file."""
            work = tempfile.mkdtemp(prefix='sp_', dir=d)
            got = RS.grab(film, [(k, 'x', 320, 180, 'lanczos') for k in ks], 30, work)
            o = ((180 - 30) * 320 + 320 - 60) * 3
            return [(RS._selftest_code(got[(k, 'x')], 320, 180), sum(got[(k, 'x')][o:o + 3])) if got.get((k, 'x')) else (None, 0) for k in ks]

        # ---- the previous take: a full render of the first scene, with its capture hashes, its master and its ledger line
        p = _selftest_project(os.path.join(d, 'film'))
        P = load_project(p)
        t((P['frames'], P['seconds'], P['tail'], P['scene']) == (300, 10.0, 3.6, 'scenes/film.html') and resolve_range(P, beat='3') == (120, 180, 'beat 03')
          and resolve_range(P, beat='4')[:2] == (180, 300) and 'has no beat 09' in refused(lambda: resolve_range(P, beat='9')),
          'the project: 6.4 s of narration plus the 3.6 s tail is 300 frames, as the build counts them; beat 3 is frames 120 to 179, the last beat runs through the tail')
        r = subprocess.run(stub + ['scenes/film.html', 'out/seg_film.mp4', '10.000', '30', '96', '3', '--hashes', 'out/seg_film.frames.json'], cwd=p, capture_output=True, text=True)
        full_h = load_hashes(os.path.join(p, 'out', 'seg_film.frames.json'))
        t(r.returncode == 0 and full_h is not None and full_h['frames'] == 300 and full_h['chunk_starts'] == [0, 100, 200] and COL.check(COL.probe(P['seg'])) == [],
          'fixture: a full render of 300 frames on the colour policy, with a capture hash for every frame')
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'anoisesrc=d=10:c=pink:r=48000:a=0.4:seed=7', '-ac', '2', '-c:a', 'pcm_s24le', P['master']])

        def ledger(*colours):                                              # one take per argument; None = a build that recorded no colour
            with open(os.path.join(p, 'out', 'takes.jsonl'), 'w', encoding='utf-8') as fh:
                for n, col in enumerate(colours, 1):
                    fh.write(json.dumps(dict({'take': n, 'frames': 300, 'film': 'out/film.mp4'}, **({'colour': col} if col else {}))) + '\n')
        on_policy = {'policy': COL.POLICY_ID, 'threads': COL.threads()}
        ledger(on_policy)

        # ---- the scene is edited inside shot 2 (frames 130 to 169): one command renders the range, guards it and patches it
        _selftest_project(p, changed=[130, 170])
        said = []
        rc = cmd_render(P, NS(range='4.2,5.8', patch=True), renderer=stub, log=said.append)
        stem = os.path.join(p, 'out', 'spans', 'film_4.00-6.00_take1')
        rec, prec = read_record(stem + '.json'), read_record(stem + '_patch.json')
        span, pfile = stem + '.mp4', stem + '_patch.mp4'
        t(rc == 0 and rec is not None and (rec['range']['first_frame'], rec['range']['frames'], rec['render']['first_frame'], rec['render']['frames']) == (120, 60, 90, 120)
          and rec['range']['asked'] == {'first_frame': 126, 'frames': 48} and rec['range']['on_cuts'] is True and rec['take'] == 1 and rec['kind'] == 'span' and rec['review_only'] is True
          and os.path.exists(os.path.join(p, 'out', 'plan_ran.txt')) and any('widened to the cuts' in s for s in said),
          'render --range 4.2,5.8 --patch: the build\'s plan step ran, the range was widened to the cuts at 4 and 6 s, frames 90 to 209 went to out/spans/film_4.00-6.00_take1.mp4')
        c = codes(span, [0, 35, 45, 119])
        t(RS.probe(span)['frames'] == 120 and [x[0] for x in c] == [90, 125, 135, 209] and c[2][1] > 300 and c[1][1] < 300,
          'the span\'s frame 0 is film frame 90, its frame 45 is film frame 135 with the edit on it, its last is 209')
        sp_h = load_hashes(os.path.join(p, rec['hashes']))
        t(sp_h is not None and sp_h['first_frame'] == 90 and all(sp_h['md5'][k - 90] == full_h['md5'][k] for k in list(range(90, 130)) + list(range(170, 210)))
          and all(sp_h['md5'][k - 90] != full_h['md5'][k] for k in range(130, 170)),
          'capture hashes: the frames of the range rendered alone equal the full render\'s wherever the scene did not change (80 of 80), and differ where it did (40 of 40)')
        pr = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,duration,start_time:format_tags=comment,title', '-of', 'json', span], capture_output=True, text=True)
        streams = json.loads(pr.stdout)
        aud = next(s for s in streams['streams'] if s['codec_type'] == 'audio')
        vid = next(s for s in streams['streams'] if s['codec_type'] == 'video')
        t(streams['format']['tags']['comment'].startswith(MARK + ' span film: frames 90 to 209 of 300') and 'not a delivery' in streams['format']['tags']['title']
          and aud['codec_name'] == 'aac' and abs(float(aud['duration']) - 4.0) < 0.03 and abs(float(vid['duration']) - 4.0) < 1e-3 and abs(float(vid['start_time'])) < 1e-6
          and rec['audio']['source'] == 'master' and rec['audio']['note'] == '' and rec['colour'] == {'policy': COL.POLICY_ID, 'threads': COL.threads()} and COL.check(COL.probe(span)) == [],
          'the span: picture copied on the colour policy, 4.0 s of AAC from the mixed master, a container comment that starts with "%s"' % MARK)
        t(os.path.exists(os.path.join(p, rec['sheet'])) and not os.path.exists(stem + '.work') and rec['receipt']['out'] == 'out/spans/film_4.00-6.00_take1.work/picture.mp4'
          and any('review only: a span' in s for s in said), 'a sheet of the frames at both edges is beside it; the working folder is gone; no path outside the project is recorded; the output says "review only"')
        g = prec['guard'] if prec else {}
        t(prec is not None and g.get('ok') and g['mode'] == 'exact' and g['before'] == {'frames': 30, 'same': 30, 'differ': [], 'cold': []} and g['after']['same'] == 30
          and g['inside'] == {'frames': 60, 'changed': 40} and g['previous'] == 'out/seg_film.mp4' and any('capture for capture, identical: 30 frames before and 30 frames after' in s for s in said),
          'guard exact, on the files: the 30 frames before and the 30 after the range are the previous take\'s captures; 40 frames inside changed')
        c = codes(pfile, [0, 119, 120, 125, 150, 179, 180, 185, 299])
        t(prec['kind'] == 'assembled' and prec['file'] == 'out/spans/film_4.00-6.00_take1_patch.mp4' and RS.probe(pfile)['frames'] == 300
          and [(x['from'], x['first_frame'], x['frames']) for x in prec['pieces']] == [('previous', 0, 120), ('span', 120, 60), ('previous', 180, 120)]
          and [x[0] for x in c] == [0, 119, 120, 125, 150, 179, 180, 185, 299] and c[4][1] > 300 and c[3][1] < 300 and c[7][1] < 300,
          'patch: 300 frames, each on its own number: previous 0 to 119, the new range 120 to 179 with the edit, previous 180 to 299')
        t(COL.check(COL.probe(pfile)) == [] and 'assembled' in (review_only(pfile) or '') and _comment(pfile).startswith(MARK + ' assembled') and prec['on_cuts'] is True
          and prec['audio']['source'] == 'master' and any('review only: an assembled patch' in s for s in said) and not any('inside a shot' in s for s in said),
          'patch: on the colour policy, with the master\'s sound, marked assembled in its container and its record, and named as review material')

        # ---- the sound slice starts on the frame's own sample
        wav = os.path.join(d, 'slice.wav')
        n = slice_audio(P['master'], 90, 210, 30, wav)
        with wave.open(P['master'], 'rb') as wm, wave.open(wav, 'rb') as ws:
            whole, part = wm.readframes(wm.getnframes()), ws.readframes(ws.getnframes())
            shape = (ws.getnchannels(), ws.getsampwidth(), ws.getframerate(), ws.getnframes())
        s0, fade = 90 * 1600, 960
        t(n == 120 * 1600 and shape == (2, 3, 48000, n) and part[fade * 6:-fade * 6] == whole[(s0 + fade) * 6:(s0 + n - fade) * 6] and part[:6] == bytes(6)
          and part[100 * 6:200 * 6] != whole[(s0 + 100) * 6:(s0 + 200) * 6] and whole[s0 * 6:(s0 + 1) * 6] != bytes(6),
          'sound: 120 frames are 192,000 samples starting on sample 144,000; between the two 20 ms fades every sample is the master\'s')
        n2 = slice_audio(P['master'], 0, 300, 30, wav, fade_in=False, fade_out=False)
        with wave.open(wav, 'rb') as ws:
            t(n2 == 480000 and ws.readframes(480000) == whole[:480000 * 6], 'sound: with no fade the whole film\'s slice is the master, sample for sample')

        # ---- review only: export, QA and delivery ask review_only()
        moved = os.path.join(p, 'out', 'Acme_Monday_Film.mp4')
        shutil.copy2(span, moved)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            check_codes = (main(['check', span]), main(['check', P['seg']]), main(['check', moved]), main(['check', os.path.join(p, 'nope.mp4')]))
        t('a span' in (review_only(span) or '') and review_only(P['seg']) is None and review_only(os.path.join(p, 'out', 'nope.mp4')) is None and 'a span' in (review_only(moved) or '')
          and check_codes == (1, 0, 1, 1),
          'review_only(): a span is named as review material, also when it was copied over the film\'s name (its container comment says so); an ordinary render is not; `check` exits 1 for a span')
        os.remove(moved)

        # ---- an edit that starts 10 frames before the range: the same command renders the span and refuses the patch
        _selftest_project(p, changed=[110, 170])
        r = refused(lambda: cmd_render(P, NS(range='4.2,5.8', patch=True, no_plan=True), renderer=stub, log=quiet))
        stem2 = os.path.join(p, 'out', 'spans', 'film_4.00-6.00_take2')
        leak = read_record(stem2 + '.json')
        t('no patch was assembled' in r and 'frame 110 (3.667 s), before the range' in r and leak is not None and leak['take'] == 2 and os.path.exists(stem2 + '.mp4')
          and not os.path.exists(stem2 + '_patch.mp4'), 'render --patch with an edit that leaks: the span is kept for review, the patch is refused and the first frame that differs is named')
        # ---- --json: standard output carries the records and nothing else, also when the plan step prints and the patch is refused
        open(os.path.join(p, 'out', 'say'), 'w').close()
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            rcj = cmd_render(P, NS(range='4.2,5.8', patch=True, json=True), renderer=stub)
        os.remove(os.path.join(p, 'out', 'say'))
        try:
            doc = json.loads(buf.getvalue())
        except ValueError:
            doc = {}
        t(rcj == 1 and doc.get('patch') is None and 'frame 110 (3.667 s)' in (doc.get('refused') or '') and (doc.get('span') or {}).get('take') == 3
          and os.path.exists(os.path.join(p, (doc.get('span') or {}).get('file') or 'none')) and 'the plan step of the build' in err.getvalue(),
          'render --json: what the plan step prints goes to standard error; standard output is one JSON document with the span that was kept and why the patch was refused')
        _selftest_project(p, changed=[130, 170])

        # ---- the guard without a hash list: refused by default, measured on request
        os.replace(os.path.join(p, 'out', 'seg_film.frames.json'), os.path.join(p, 'out', 'kept.frames.json'))
        g0 = guard(P, rec)
        gm, gml = guard(P, rec, mode='measured'), guard(P, leak, mode='measured')
        spans_now = sorted(os.listdir(os.path.join(p, 'out', 'spans')))
        early = refused(lambda: cmd_render(P, NS(range='4.2,5.8', patch=True, no_plan=True), renderer=stub, log=quiet))
        t(not g0['ok'] and 'has no capture hashes' in g0['why'] and '--guard measured' in g0['why'] and 'RENDER_HASHES=1' in g0['why']
          and 'nothing was rendered' in early and 'has no capture hashes' in early and sorted(os.listdir(os.path.join(p, 'out', 'spans'))) == spans_now
          and patch_preflight(P, mode='measured') is None,
          'guard exact: a previous take without a hash list is refused, and the two ways on are named; render --patch says so before it renders anything')
        t(gm['ok'] and gm['mode'] == 'measured' and gm['before']['frames'] == 30 and gm['after']['frames'] == 30 and gm['before']['block'] <= BLOCK_MAX and any('not capture for capture' in n for n in gm['notes'])
          and not gml['ok'] and 'does not read as the previous take' in gml['why'] and 'before the range' in gml['why'],
          'guard measured: two encodes of one picture pass (largest block %d, limit %d); the edit that leaks is refused (%s)'
          % (gm['before']['block'] if gm['before'] else -1, BLOCK_MAX, (re.search(r'differs by \d+ levels', gml['why']) or re.search('', '')).group(0)))
        shutil.copy2(os.path.join(p, 'out', 'kept.frames.json'), os.path.join(p, 'out', 'seg_film.frames.json'))
        other = _json(os.path.join(p, 'out', 'seg_film.frames.json'))
        other['bytes'] += 1
        with open(os.path.join(p, 'out', 'seg_film.frames.json'), 'w', encoding='utf-8') as fh:
            json.dump(other, fh)
        gs = hashes_of_take(P['seg'])
        other['bytes'] -= 1
        other['md5'], other['frames'] = other['md5'][:290], 290                # a take of another length: the narration clock moved since
        with open(os.path.join(p, 'out', 'seg_film.frames.json'), 'w', encoding='utf-8') as fh:
            json.dump(other, fh)
        gn = guard(P, rec)
        gl = guard(dict(P, frames=310), rec)                                   # the narration was made again after the span: the film is longer now
        t(gs[0] is None and 'belongs to another render' in gs[1] and not gn['ok'] and 'has 290 frames and the film now has 300' in gn['why']
          and not gl['ok'] and 'rendered for a film of 300 frames and the film now has 310' in gl['why'],
          'a hash list left beside a newer render (its size does not match) is not taken for that render\'s own; a previous take of another length, '
          'and a span rendered before the clock moved, are refused')
        os.replace(os.path.join(p, 'out', 'kept.frames.json'), os.path.join(p, 'out', 'seg_film.frames.json'))

        # ---- colour: a part made under other encoder arguments is never joined
        verdict = lambda take_of=P['seg'], r=rec, prev_found=(), span_found=(): colour_verdict(list(prev_found), list(span_found), take_record(P, take_of), r)
        ledger(None)
        c1 = verdict()
        ledger(on_policy, {'policy': 'bt709-tv/0'})
        c2 = verdict()
        ledger(on_policy, None)                                            # a --skip-render build after the render: the picture is still take 1's
        c0 = verdict()
        c4 = verdict(r=dict(rec, colour={'policy': '5.2.6', 'threads': None}))
        c6 = verdict(span_found=['matrix bt470bg'])
        kept = os.path.join(p, '.history', 'takes', '003')
        os.makedirs(kept)
        with open(os.path.join(kept, 'take.json'), 'w', encoding='utf-8') as fh:
            json.dump({'take': 3, 'colour': {'policy': 'bt709-tv/0'}}, fh)
        c5 = verdict(take_of=os.path.join(kept, 'out', 'film.mp4'))
        old_take = os.path.join(p, 'out', 'old_take.mp4')
        chain, tags = COL.legacy_526(320, 180)
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=0x204A56:s=320x180:r=30', '-frames:v', '30', '-vf', chain, '-c:v', 'libx264', '-preset', 'veryfast'] + tags + [old_take])
        c3 = guard(P, rec, previous=old_take)                              # on the files: the previous take is probed
        t(c0 is None and 'records no colour policy' in c1 and 'records colour policy bt709-tv/0' in c2 and not c3['ok'] and 'not on the delivery colour policy' in c3['why']
          and 'the span was rendered with colour policy 5.2.6' in c4 and 'records colour policy bt709-tv/0' in c5 and 'matrix bt470bg' in c6 and colour_block(P, P['seg'], rec, span) is None,
          'colour: a ledger with no policy, a newer take on another policy, a previous take off the policy, a span rendered with the 5.2.6 arguments and a retained take '
          'built on another policy are each refused; a build that did not render (no colour of its own) after one that did is not')

        # ---- sound: a master older than the narration is not used
        vo = P['vo']
        try:
            _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=220:sample_rate=24000:duration=10', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '48k', vo])
        except RuntimeError:
            vo = None
        if vo:
            os.utime(vo, (time.time() + 60, time.time() + 60))
            k1 = audio_source(P)
            record = os.path.splitext(P['master'])[0] + '.json'
            with open(record, 'w', encoding='utf-8') as fh:
                json.dump({'inputs': {'vo_film.mp3': _sha256(vo)}}, fh)
            k2 = audio_source(P)
            with open(record, 'w', encoding='utf-8') as fh:
                json.dump({'inputs': {'vo_film.mp3': '0' * 64}}, fh)
            k3 = audio_source(P)
            n3 = slice_audio(vo, 30, 60, 30, wav)
            with wave.open(wav, 'rb') as ws:
                shape3 = (ws.getnchannels(), ws.getframerate(), ws.getnframes())
            os.remove(record); os.remove(vo)
            t(k1[0] == 'narration' and 'older than vo_film.mp3' in k1[2] and k2[0] == 'master' and k3[0] == 'narration' and n3 == 48000 and shape3 == (2, 48000, 48000)
              and audio_source(P)[0] == 'master' and audio_source(P, 'none')[0] == 'none' and 'Refused' in refused(lambda: audio_source(P, 'narration')),
              'sound: a master older than the narration gives the narration track alone (mono, on both channels) and says so; with the build\'s record of its inputs the content decides, not the file time')
        else:
            print('  note  this ffmpeg has no MP3 encoder: the stale-master check was not run (skipped)')

        # ---- refusals that leave nothing behind, and the command line
        before = sorted(os.listdir(os.path.join(p, 'out', 'spans')))
        _selftest_project(p, fail=True)
        r1 = refused(lambda: cmd_render(P, NS(beat='3', no_plan=True), renderer=stub, log=quiet))
        _selftest_project(p, changed=[130, 170])
        os.makedirs(os.path.join(p, 'gates'))
        with open(os.path.join(p, 'gates', 'lint_scene.py'), 'w') as fh:
            fh.write('import sys\nsys.exit(1)\n')
        r2 = refused(lambda: cmd_render(P, NS(beat='3', no_plan=True), renderer=stub, log=quiet))
        shutil.rmtree(os.path.join(p, 'gates'))
        os.rename(os.path.join(p, 'build_film.py'), os.path.join(p, 'build_film.off'))
        r3 = refused(lambda: cmd_render(P, NS(beat='3'), renderer=stub, log=quiet))
        os.rename(os.path.join(p, 'build_film.off'), os.path.join(p, 'build_film.py'))
        r4 = refused(lambda: cmd_render(P, NS(beat='9', no_plan=True), renderer=stub, log=quiet))
        with open(os.path.join(p, 'render_frames.js'), 'w', encoding='utf-8') as fh:      # a renderer from before v5.3: no range flags in its text
            fh.write('const [SCENE, OUT, DUR, FPS_S, Q_S, W_S] = process.argv.slice(2);\n')
        r5 = refused(lambda: cmd_render(P, NS(beat='3', no_plan=True), log=quiet))
        os.remove(os.path.join(p, 'render_frames.js'))
        t('the render failed (exit 2): PAGEERROR[0] the scene threw' in r1 and 'scene lint found errors' in r2 and 'no build_film.py' in r3 and '--no-plan' in r3 and 'has no beat 09' in r4
          and 'render_frames.js is older than v5.3' in r5 and sorted(os.listdir(os.path.join(p, 'out', 'spans'))) == before and (not os.path.exists(rjs) or renderer_cmd(dict(P, project=d))[0] == 'node'),
          'a failed render, a lint error, a missing plan step, a beat that is not there and a renderer from before v5.3 are refused and leave nothing in out/spans')
        with open(os.path.join(p, 'out', 'spans', 'cut_short_take1.json'), 'w', encoding='utf-8') as fh:     # a record that lost most of its keys
            json.dump({'kind': 'span', 'file': 'out/spans/cut_short_take1.mp4'}, fh)
        tree = lambda: sorted(os.path.join(r, f) for r, _, fs in os.walk(p) for f in fs)
        files_before = tree()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            cli = (main(['plan', '--shots', '2', '--project', p]), main(['plan', '--beat', '3', '--patch', '--json', '--project', p]), main(['plan', '--project', p]),
                   main(['plan', '--range', '4,5', '--handles', '-1', '--project', p]), main(['guard', 'out/spans/film_4.00-6.00_take1.mp4', '--project', p]),
                   main(['guard', 'film_4.00-6.00_take2.json', '--project', p]), main(['guard', 'out/seg_film.mp4', '--project', p]), main(['plan', '--range', '4,5', '--project', d]),
                   main(['hashes', os.path.join(p, 'out', 'seg_film.frames.json'), stem + '.frames.json']),
                   main(['hashes', os.path.join(p, 'out', 'seg_film.frames.json'), os.path.join(p, 'out', 'seg_film.frames.json')]), main(['hashes', os.path.join(p, 'film.json'), 'x']), main([]), main(['bogus']),
                   main(['check', 'out/seg_film.mp4', '--project', p]), main(['check', 'out/seg_film.mp4', 'out/spans/film_4.00-6.00_take1.mp4', '--project', p]),
                   main(['hashes', 'out/seg_film.frames.json', 'out/seg_film.frames.json', '--project', p]), main(['plan', '--range', '4,5', '--workers', '99', '--project', p]),
                   main(['plan', '--range', '4,5', '--handles', 'nan', '--project', p]), main(['guard', 'out/spans/cut_short_take1.json', '--project', p]),
                   main(['patch', 'out/spans/film_4.00-6.00_take1_patch.mp4', '--project', p]))
        out = buf.getvalue()
        t(cli == (0, 0, 2, 2, 0, 1, 2, 1, 1, 0, 2, 2, 2, 0, 1, 0, 2, 2, 1, 2) and 'frames 120 to 179 of 300 (4.000 to 6.000 s), from shots 2' in out and 'nothing was started' in out
          and '"guard_frames"' in out and '120 frames in both (90 to 209): 80 identical' in out and 'frame 130 (4.333 s) differs' in out and '300 frames in both (0 to 299): 300 identical' in out
          and 'no film.json' in out and 'ok      out/seg_film.mp4' in out and '--workers 99' in out and 'cut_short_take1.json is incomplete' in out and 'it is a review patch' in out
          and tree() == files_before,
          'CLI: plan prints the frames and starts nothing; guard exits 0 or 1; hashes compares two renders; check and hashes find a file inside --project; a bad command line, '
          '99 workers and a patch given as a span exit 2; a record that lost its keys is refused in a sentence; none of them writes a file')
        os.remove(os.path.join(p, 'out', 'spans', 'cut_short_take1.json'))
        t(all(not f.endswith('.work') for f in os.listdir(os.path.join(p, 'out', 'spans'))), 'no working folder is left in out/spans')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('span selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
