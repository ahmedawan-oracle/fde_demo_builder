# -*- coding: utf-8 -*-
"""poster.py - a poster frame for a finished film, and the check that a film for a feed opens on one (v5.3).

    python tools/poster.py --at auto [--project DIR] [--film PATH | --cut NAME] [--out DIR] [--format png|jpg] [--json]
    python tools/poster.py --at 13.2 ...                      the frame on screen at that second, whatever it measures
    python tools/poster.py --open [--film PATH | --cut NAME]  judge the opening the way the QA row 'open frame' does
    python tools/poster.py --selftest
    exit 0 written (or the opening passes), 1 no beat frame meets the rules (or the opening fails), 2 usage

WHY  A film posted to a feed is shown by its first frame, and films open on a head-fade plate. A thumbnail picked
by hand is a step that gets forgotten. This tool picks the frame, writes it at 1920x1080 and 1280x720, and checks the
opening of a film that is made for a feed.

THE POSTER (--at auto)  Candidates are the film's own beat frames, read from out/timeline.json: the settled part of
every recreated segment (FILM.holds), 0.3 s into every footage shot and its midpoint, 0.3 s after every sync point,
0.5 s after every cut, the middle and the 85 % point of every narration phase and, in a film with burned-in
captions, the middle of every gap of half a second between two captions (a film with no timeline and no phase
times: twelve evenly spaced frames). A candidate is left out when it lies in the first 0.3 s, inside a declared
seam window, inside the window of a burned-in caption (out/caption_groups.json), in the last 4.1 s when the film
carries the credit, or in a shot whose footage has people nobody has cleared (the media ledger; no face is looked
for here). With --cut NAME the candidates are the film's, moved to the clock of that cut-down (out/cuts/NAME/cut.json),
plus the middle of every kept sentence; 0.15 s on each side of a join is left out. Each remaining frame is measured:
    ink            how much of the picture is occupied: the share of its cells (a grid 32 wide and 18 high) that carry
                   anything but the ground colour. 8 to 60 percent: more than a mark on an empty card, less than a
                   full table. A headline on a plain card is about 10 percent.
    reading line   the tallest line of text, as a share of the frame height: 5 percent or more
The pick is the frame with the tallest reading line (lines over 15 percent count as 15), then the ink nearest 25
percent, then the earliest. The same film gives the same pick. No frame within the rules: exit 1, with the table, so a
person chooses one with --at SECONDS.

THE OPENING (row 'open frame', gates/poster_gate.py)  For a film that opens on a poster: film.json says "open":
"poster". Only that key switches the row on; the social genre alone does not, so a film is never judged by a rule
its film.json does not state. A cut-down opens on a poster when its list says so or has the social recipe:
    frame 0 is a picture   not a flat plate (luma deviation under 5 levels and under 40 levels between its brightest
                           and its darkest spot, the same definition as the shot edges row)
    a reading line         a line of text of 5 percent of the frame height is on screen at 0.0, 0.25 or 0.5 s
"open": "fade" keeps the head fade and switches the row off: a booth loop restarts on its fade.

READING TEXT  The reading line is read with the leak gate's text engine (gates/leak_gate.py, the fast engine first):
the height of the tallest recognised line of three characters or more. Without an engine the line is estimated from
the pixels (the tallest band of rows that cross six or more ink edges, between 5 and 25 percent of the frame height);
the estimate takes a short bar chart for a line, so the row then passes with a `warn:` and never fails on it.

Outputs: <film>_poster_1920x1080.png and <film>_poster_1280x720.png beside the film (or in --out), and
<film>_poster.json with the time, the measures and the table. PNG is exact RGB; --format jpg writes JPEG instead.
For other tools: poster_for(project, film) gives the poster on record beside a film (its time, its images, whether
the film was built again since), so a review sheet can show it first.
A film.json "open" that is neither "poster" nor "fade" fails the row: the key is set and cannot be read.
qa.json (optional): "open_frame": {"line_min": 5.0, "within_s": 0.5, "backend": "auto"}
Stdlib and ffmpeg; the text engine and Pillow are optional.
"""
import argparse, hashlib, importlib, io, json, math, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)                 # tools/ledger.py, for the people reviews of third-party footage
GATE_NAME = 'open frame'
MW, MH = 960, 540                      # the size a frame is measured at
INK_DELTA = 32                         # levels from the ground colour that count as ink
INK_MIN, INK_MAX = 8.0, 60.0           # a poster's ink coverage, percent
LINE_MIN, LINE_CAP, BAND_MAX = 5.0, 15.0, 25.0      # a reading line, percent of the frame height
WITHIN_S = 0.5                         # a film for a feed shows its reading line by then
CREDIT_S = 4.1                         # the credit's window at the end of a credited film
BLANK_SD, BLANK_SPAN = 5.0, 40         # a flat plate (gates/shot_edges_gate.py uses the same two numbers)
SIZES = ((1920, 1080), (1280, 720))


def _json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _rel(path, start):
    try:
        return os.path.relpath(path, start).replace('\\', '/')
    except ValueError:
        return str(path).replace('\\', '/')


def probe(film):
    """{'w', 'h', 'fps', 'dur', 'matrix'} of a film, or None."""
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate,color_space:format=duration',
                            '-of', 'json', film], capture_output=True, text=True, timeout=120)
        j = json.loads(r.stdout)
        st = j['streams'][0]
        a, b = (st.get('r_frame_rate') or '30/1').split('/')
        return {'w': int(st['width']), 'h': int(st['height']), 'fps': float(a) / float(b or 1), 'dur': float(j['format']['duration']),
                'matrix': st.get('color_space') if st.get('color_space') not in (None, 'unknown', 'unspecified') else None}
    except (OSError, ValueError, KeyError, IndexError, ZeroDivisionError, subprocess.TimeoutExpired):
        return None


def frame_t(t, fps=None):
    """The start of the frame that is on screen at t. A time that was rounded to milliseconds stays on its own frame
    (2 ms of slack). Without a frame rate: t."""
    t = max(0.0, float(t))
    return math.floor((t + 0.002) * fps) / float(fps) if fps else t


def _ss(t, fps=None):
    """A seek argument that lands on the frame on screen at t. ffmpeg returns the first frame at or after the seek
    time, and a frame time printed with a few decimals can round past its own frame; 4 ms earlier it cannot."""
    return '%.5f' % max(0.0, frame_t(t, fps) - 0.004)


def grab(film, t, w=MW, h=MH, fps=None):
    """The frame on screen at t as w x h grey bytes, or None. Without `fps`: the first frame at or after t."""
    try:
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', _ss(t, fps), '-i', film, '-frames:v', '1', '-an',
                            '-vf', 'scale=%d:%d:flags=area,format=gray' % (w, h), '-f', 'rawvideo', '-'], capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout[:w * h] if len(r.stdout) >= w * h else None


def measure(gray, w=MW, h=MH):
    """What a grey frame carries: {'ink' percent of cells, 'line' percent of the frame height (pixel estimate), 'sd',
    'span', 'ground', 'blank'}. Pure arithmetic on bytes: the same frame gives the same numbers on every machine.
    ink is the share of the frame's cells (a grid 32 cells wide) in which at least 1 percent of the pixels are more
    than 32 levels from the ground colour: how much of the picture is occupied, not how many pixels are bright. A
    headline on a plain card covers 2 percent of the pixels and about 10 percent of the cells."""
    n = w * h
    hist = [gray.count(v) for v in range(256)]
    lo = next(v for v in range(256) if hist[v])
    hi = next(v for v in range(255, -1, -1) if hist[v])
    mean = sum(v * c for v, c in enumerate(hist)) / float(n)
    sd = math.sqrt(sum(c * (v - mean) ** 2 for v, c in enumerate(hist)) / float(n))
    ground = max(range(256), key=lambda v: (sum(hist[max(0, v - 8):v + 9]), hist[v], -v))      # the fullest 17-level band, at its own peak
    mask = gray.translate(bytes(1 if abs(v - ground) > INK_DELTA else 0 for v in range(256)))
    cell = max(8, w // 32)
    cols, need, cells, full = w // cell, max(1, cell * cell // 100), 0, 0
    for cy in range(0, h - cell + 1, cell):
        counts = [0] * cols
        for y in range(cy, cy + cell):
            base = y * w
            for cx in range(cols):
                counts[cx] += mask.count(1, base + cx * cell, base + (cx + 1) * cell)
        cells += cols
        full += sum(1 for c in counts if c >= need)
    ink = 100.0 * full / max(1, cells)
    best, run, x0, x1 = 0.0, 0, w, 0
    for y in range(h + 1):
        row = mask[y * w:(y + 1) * w] if y < h else b''
        text = bool(row) and row.count(b'\x00\x01') + row.count(b'\x01\x00') >= 6 and row.count(1) <= 0.7 * w
        if text:
            run += 1
            x0, x1 = min(x0, row.find(1)), max(x1, row.rfind(1))
        else:
            pct = 100.0 * run / h
            if run and LINE_MIN <= pct <= BAND_MAX and (x1 - x0) >= 0.08 * w:
                best = max(best, pct)
            run, x0, x1 = 0, w, 0
    return {'ink': round(ink, 1), 'line': round(best, 1), 'sd': round(sd, 2), 'span': hi - lo, 'ground': ground,
            'blank': sd < BLANK_SD and (hi - lo) < BLANK_SPAN}


# ------------------------------------------------------------------------------------------------ reading text
def engine(project=None, prefer='auto'):
    """((leak_gate module, backend), '') when the leak gate's text engine loads, else (None, why)."""
    if prefer == 'none':
        return None, 'the text engine is switched off'
    for d in (os.path.join(HERE, '..', 'gates'), os.path.join(project or '.', 'gates')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'leak_gate.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                LG = importlib.import_module('leak_gate')
                be, note = LG.pick_backend(prefer, fastest=True)
                return ((LG, be), '') if be is not None else (None, note or 'no text engine is installed')
            except Exception as e:                                    # numpy or Pillow missing, or an engine that will not start
                return None, 'the text engine did not load (%s)' % type(e).__name__
    return None, 'gates/leak_gate.py is not in this project'


def read_lines(film, t, eng, fps=None):
    """[(text, height in percent of the frame)] of the lines the engine reads on the frame at t."""
    LG, backend = eng
    from PIL import Image
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', _ss(t, fps), '-i', film, '-frames:v', '1', '-an',
                        '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True, timeout=120)
    if not r.stdout:
        return []
    im = Image.open(io.BytesIO(r.stdout)).convert('RGB')
    out = []
    for ln in LG.ocr_image(backend, im, 1920):
        text = ' '.join(str(ln.get('text', '')).split())
        if len(re.findall(r'[^\W_]', text)) >= 3 and ln.get('box'):
            out.append((text, 100.0 * float(ln['box'][3]) / im.height))
    return out


def reading_line(film, t, eng=None, reader=None, m=None, fps=None):
    """(percent of the frame height, text, how) of the tallest line of text on the frame at t. how is 'read' when a
    text engine (or `reader`, a function (film, t) -> [(text, percent)]) read it, 'estimated' when the pixels did."""
    if reader is not None or eng is not None:
        lines = reader(film, t) if reader is not None else read_lines(film, t, eng, fps)
        best = max(lines, key=lambda x: (x[1], x[0]), default=None)
        return (round(best[1], 1), best[0], 'read') if best else (0.0, '', 'read')
    if m is None:
        g = grab(film, t, fps=fps)
        m = measure(g) if g else None
    return (m['line'] if m else 0.0, '', 'estimated')


# ------------------------------------------------------------------------------------------------ the opening
def wants_poster(cfg):
    """Does this film open on a poster? Only when film.json says "open": "poster". The key is the decision: the social
    genre alone does not switch the row on, and "open": "fade" or no key keeps the head fade."""
    cfg = cfg if isinstance(cfg, dict) else {}
    return cfg.get('open') == 'poster'


def open_frame(film, cfg=None, qa=None, reader=None, eng='auto', project=None, fps=None):
    """(ok, detail) for the row 'open frame': frame 0 is a picture and a reading line is on screen within half a second.
    `fps` is the film's frame rate when the caller knows it; else the film is asked, and only when a later frame is needed."""
    q = (qa or {}).get('open_frame') if isinstance((qa or {}).get('open_frame'), dict) else {}
    line_min = float(q['line_min']) if _num(q.get('line_min')) and q['line_min'] > 0 else LINE_MIN
    within = float(q['within_s']) if _num(q.get('within_s')) and q['within_s'] >= 0 else WITHIN_S
    if not film or not os.path.exists(film):
        return False, 'the film is not there'
    g0 = grab(film, 0.0)
    if g0 is None:
        return False, 'the first frame of the film could not be read'
    m0 = measure(g0)
    if m0['blank']:
        return False, ('frame 0 is a flat plate (luma deviation %.1f, ink %.1f %%): a film for a feed is shown by its first frame. Draw the first card '
                       'complete at t = 0 with no head fade over it, or say "open": "fade"' % (m0['sd'], m0['ink']))
    note = ''
    if reader is None and eng == 'auto':
        eng, note = engine(project, str(q.get('backend') or 'auto'))
    elif isinstance(eng, str):
        eng = None
    times = sorted({0.0, round(within / 2.0, 3), within})
    fps = float(fps) if _num(fps) and fps > 0 else None
    seen = []
    for t in times:
        if t > 0 and fps is None and reader is None:                  # the frame on screen at t, not the one after it
            fps = (probe(film) or {}).get('fps') or 0.0
        pct, text, how = reading_line(film, t, eng, reader, m0 if t == 0.0 else None, fps or None)
        seen.append((pct, text, t, how))
        if pct >= line_min:
            return True, 'frame 0 is a picture (ink %.0f %%); a reading line of %.1f %% of the frame height is on screen at %.2f s%s%s' % (
                m0['ink'], pct, t, (' ("%s")' % text[:40]) if text else '',
                '' if how == 'read' else '; warn: estimated from the pixels (%s)' % (note or 'no text engine'))
    pct, text, t, how = max(seen)
    if how == 'estimated':                                            # the pixel estimate never fails a film by itself
        return True, 'frame 0 is a picture (ink %.0f %%); warn: no text engine (%s), and the pixels show no line of %g %% of the frame height in the first %.2g s: look at the first frame' % (
            m0['ink'], note or 'none installed', line_min, within)
    return False, ('frame 0 is a picture (ink %.0f %%) and no line of text of %g %% of the frame height is on screen within %.2g s: the tallest line read is %.1f %%%s. '
                   'Open on the card that carries the point' % (m0['ink'], line_min, within, pct, (' ("%s")' % text[:40]) if text else ''))


def gate_row(ctx):
    """(ok, detail) for the QA row 'open frame'. A film that does not open on a poster: not configured."""
    cfg = ctx.get('cfg')
    if not isinstance(cfg, dict):
        cfg = _json(os.path.join(ctx.get('project') or '.', 'film.json'), {}) or {}
    if cfg.get('open') not in (None, 'poster', 'fade'):               # a key that is set and cannot be read is not "not configured"
        return False, 'film.json "open" is %s; it is "poster" or "fade"' % json.dumps(cfg['open'], ensure_ascii=False)[:40]
    if not wants_poster(cfg):
        return True, 'not configured - skipped (film.json "open": "poster" switches it on%s)' % (
            '; this film says "fade"' if cfg.get('open') == 'fade' else '')
    return open_frame(ctx.get('film'), cfg, ctx.get('qa') if isinstance(ctx.get('qa'), dict) else {}, project=ctx.get('project'), fps=ctx.get('fps'))


# ------------------------------------------------------------------------------------------------ the poster
def _clip_people(project, cfg):
    """Names of clips whose footage has people nobody has cleared, from the media ledger. Empty without a ledger."""
    try:
        LG = importlib.import_module('ledger')
        L = LG.Ledger(project, cfg.get('ledger') or LG.LEDGER_FILE)
        if not L.exists():
            return set()
        return {os.path.splitext(os.path.basename(str(r.get('path', '')).rstrip('/')))[0] for r in L.current().values()
                if r.get('kind') == 'footage' and not LG.people_state(r)[1]}
    except Exception:
        return set()


def candidates(project, cfg, dur, timeline=None, credit=True):
    """([(t, why)], [(t0, t1, why)]): the beat frames of a film, and the stretches a poster may not come from."""
    name = cfg.get('name', 'film')
    tl = timeline if isinstance(timeline, dict) else (_json(os.path.join(project, 'out', 'timeline.json')) or {})
    C, X = [], []
    for hd in tl.get('holds') or []:
        if isinstance(hd, dict) and _num(hd.get('t0')) and _num(hd.get('t1')) and hd['t1'] > hd['t0']:
            f = float(hd['hold']) if _num(hd.get('hold')) and 0 <= hd['hold'] < 1 else 0.5
            C.append((hd['t0'] + (f + (1 - f) / 2.0) * (hd['t1'] - hd['t0']), 'the hold of %s' % hd.get('id', 'a recreated beat')))
    undecided = _clip_people(project, cfg)
    for s in tl.get('shots') or []:
        if isinstance(s, dict) and _num(s.get('t0')):
            C.append((s['t0'] + 0.3, 'shot %s' % s.get('clip', '')))
            if _num(s.get('t1')):
                C.append(((s['t0'] + s['t1']) / 2.0, 'shot %s, middle' % s.get('clip', '')))
                if s.get('clip') in undecided:
                    X.append((s['t0'], s['t1'], 'people in "%s" are not cleared' % s['clip']))
    for p in tl.get('sync') or []:
        if isinstance(p, dict) and _num(p.get('t')):
            C.append((p['t'] + 0.3, 'sync %s' % p.get('id', '')))
    for c in tl.get('cuts') or []:
        if _num(c):
            C.append((c + 0.5, 'after the cut at %.2f' % c))
    phases = tl.get('phases') or (_json(os.path.join(project, 'vo', name + '_phases.json')) or {}).get('phases') or []
    for p in phases:
        if isinstance(p, dict) and _num(p.get('start')) and _num(p.get('dur')):
            C += [(p['start'] + 0.5 * p['dur'], 'phase %s, middle' % p.get('name', '')), (p['start'] + 0.85 * p['dur'], 'phase %s, late' % p.get('name', ''))]
    if not C:                                                         # no timeline: twelve evenly spaced frames
        C = [(dur * (k + 0.5) / 12.0, 'frame %d of 12' % (k + 1)) for k in range(12)]
    for r in tl.get('seams') or []:
        if isinstance(r, dict) and _num(r.get('t0')) and _num(r.get('t1')):
            X.append((r['t0'] - 0.1, r['t1'] + 0.1, 'inside the seam %s' % r.get('id', '')))
    for r in tl.get('glSeams') or []:
        if isinstance(r, dict) and _num(r.get('at')) and _num(r.get('dur')):
            X.append((r['at'] - 0.1, r['at'] + r['dur'] + 0.1, 'inside the seam %s' % r.get('id', '')))
    cap = cfg.get('captions') if isinstance(cfg.get('captions'), dict) else {}
    if cap.get('config') and cap.get('burn') is not False:
        shown = sorted((g['in'] - 0.1, g['out'] + 0.15) for g in (_json(os.path.join(project, 'out', 'caption_groups.json')) or {}).get('groups') or []
                       if isinstance(g, dict) and g.get('fate') != 'drop' and _num(g.get('in')) and _num(g.get('out')))
        for a, b in shown:
            X.append((a, b, 'a caption is on screen'))
        for (_, b), (a, _) in zip(shown, shown[1:]):                  # the picture is clear between two captions: a beat frame of its own
            if a - b >= 0.5:
                C.append(((a + b) / 2.0, 'between two captions'))
    X.append((-1.0, 0.3, 'the head of the film'))
    X.append(((dur - CREDIT_S) if credit else (dur - 0.1), dur + 1.0, 'the credit is on screen' if credit else 'the last frame'))
    return C, X


def choose(film, cands, excluded, fps=30.0, eng=None, reader=None, limit=40):
    """(pick or None, table). A row of the table: {'t', 'why', 'ink', 'line', 'text', 'how', 'verdict'}."""
    seen, table = set(), []
    for t, why in sorted(cands):
        k = int(round(t * fps))
        if k in seen:
            continue
        seen.add(k)
        t = k / float(fps)
        out = next((x[2] for x in excluded if x[0] <= t <= x[1]), None)
        table.append({'t': round(t, 3), 'why': why, 'ink': None, 'line': None, 'text': '', 'how': '', 'verdict': out or ''})
    todo = [r for r in table if not r['verdict']]
    if len(todo) > limit:                                             # spread over the film, never a silent cut-off at its start
        keep = {id(todo[int(i * len(todo) / float(limit))]) for i in range(limit)}
        for r in todo:
            if id(r) not in keep:
                r['verdict'] = 'not measured (more than %d candidates)' % limit
    for r in table:
        if r['verdict']:
            continue
        g = grab(film, r['t'], fps=fps)
        if g is None:
            r['verdict'] = 'the frame could not be read'; continue
        m = measure(g)
        r['ink'] = m['ink']
        if not INK_MIN <= m['ink'] <= INK_MAX:
            r['verdict'] = 'ink %.0f %% is outside %g to %g %%' % (m['ink'], INK_MIN, INK_MAX); continue
        r['line'], r['text'], r['how'] = reading_line(film, r['t'], eng, reader, m, fps)
        r['verdict'] = 'ok' if r['line'] >= LINE_MIN else 'no reading line (%.1f %% of the frame height)' % r['line']
    good = sorted((r for r in table if r['verdict'] == 'ok'), key=lambda r: (-round(min(r['line'], LINE_CAP), 1), round(abs(r['ink'] - 25.0), 1), r['t']))
    return (good[0] if good else None), table


def export(film, t, out_dir, stem, fmt='png', info=None):
    """The frame at t as <stem>_poster_<W>x<H>.<fmt> for each size; returns the paths. RGB is made from the film's own
    colour matrix, so the still shows what a player shows."""
    info = info or probe(film) or {}
    matrix = {'bt709': 'bt709', 'smpte170m': 'bt601', 'bt470bg': 'bt601'}.get(info.get('matrix') or '')
    os.makedirs(out_dir, exist_ok=True)
    paths = []
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', _ss(t, info.get('fps')), '-i', film]      # one read of the frame, an output for each size
    for w, h in SIZES:
        if info.get('w') and info.get('h') and abs(info['w'] / float(info['h']) - w / float(h)) > 0.01:      # not 16:9: fit the frame, keep its shape
            k = min(w / float(info['w']), h / float(info['h']))
            w, h = int(round(info['w'] * k / 2.0)) * 2, int(round(info['h'] * k / 2.0)) * 2
        vf = 'scale=%d:%d:flags=lanczos+accurate_rnd+full_chroma_int%s,format=rgb24' % (w, h, (':in_color_matrix=%s:in_range=tv' % matrix) if matrix else '')
        dest = os.path.join(out_dir, '%s_poster_%dx%d.%s' % (stem, w, h, fmt))
        if os.path.exists(dest):
            os.remove(dest)
        cmd += ['-frames:v', '1', '-an', '-vf', vf] + (['-pix_fmt', 'yuvj444p', '-q:v', '2'] if fmt == 'jpg' else []) + [dest]
        paths.append(dest)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if r.returncode != 0 or not all(os.path.exists(p) for p in paths):
        raise RuntimeError('the poster could not be written: %s' % (r.stderr or '')[-300:])
    return paths


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given, else from the working directory
    and from this file. A --project that is not a folder is refused by the command line before it comes here."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base or os.getcwd())
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return os.path.abspath(start or os.getcwd())


def _cut_view(project, name, C, X):
    """The film's candidates and exclusions on the clock of a cut-down (out/cuts/<name>/cut.json)."""
    rec = _json(os.path.join(project, 'out', 'cuts', name, 'cut.json'))
    if not isinstance(rec, dict) or not isinstance(rec.get('segments'), list) or not rec['segments'] or \
            not all(isinstance(g, dict) and all(_num(g.get(k)) for k in ('src_in', 'src_out', 'at')) for g in rec['segments']):
        return None, None, None                                       # no record, or one that was edited by hand and lost its times
    segs = rec['segments']

    def to(t):
        g = next((g for g in segs if g['src_in'] + 0.15 <= t <= g['src_out'] - 0.15), None)
        return None if g is None else g['at'] + (t - g['src_in'])
    C2 = [(to(t), why) for t, why in C if to(t) is not None]
    X2 = []
    for a, b, why in X:
        for g in segs:
            lo, hi = max(a, g['src_in']), min(b, g['src_out'])
            if hi > lo and 'head of the film' not in why and 'credit' not in why and 'last frame' not in why:
                X2.append((g['at'] + lo - g['src_in'], g['at'] + hi - g['src_in'], why))
    for j in rec.get('joins') or []:
        if isinstance(j, dict) and _num(j.get('at')):
            X2.append((j['at'] - 0.15, j['at'] + 0.15, 'a join of the cut'))
    for s in rec.get('sentences') or []:                              # a cut's own beats: the middle of every kept sentence
        if isinstance(s, dict) and isinstance(s.get('at'), list) and len(s['at']) == 2 and _num(s['at'][0]) and _num(s['at'][1]):
            C2.append(((s['at'][0] + s['at'][1]) / 2.0, 'sentence %s:%s' % (s.get('phase'), s.get('n'))))
    return rec, C2, X2


def run(project, film=None, cut=None, at='auto', out_dir=None, fmt='png', reader=None, eng='auto', log=print):
    """Pick (or take) the poster frame and write it. Returns (exit code, record)."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'), {}) or {}
    credit = cfg.get('creator_credit', True) is not False
    rec = None
    fpath = os.path.abspath(os.path.join(project, film or cfg.get('output') or 'out/%s.mp4' % cfg.get('name', 'film')))
    if cut:
        rec = _json(os.path.join(project, 'out', 'cuts', cut, 'cut.json'))
        if not isinstance(rec, dict) or not rec.get('output'):
            raise RuntimeError('the cut "%s" has not been built (python tools/cutdown.py build %s)' % (cut, cut))
        fpath = os.path.join(project, rec['output'])
    info = probe(fpath) if os.path.exists(fpath) else None
    if info is None:
        raise RuntimeError('no finished film at %s' % fpath)
    note = ''
    if reader is None and eng == 'auto':
        eng, note = engine(project)
    elif isinstance(eng, str):
        eng = None
    stem = os.path.splitext(os.path.basename(fpath))[0]
    out_dir = os.path.abspath(out_dir) if out_dir else os.path.dirname(fpath)
    head = 'POSTER  %s  (%.1f s)  text %s' % (_rel(fpath, project), info['dur'], 'read with %s' % getattr(eng[1], 'name', 'the engine') if eng else
                                            ('read by the caller' if reader else 'estimated from the pixels: %s' % (note or 'no text engine')))
    table, pick = [], None
    if at == 'auto':
        C, X = candidates(project, cfg, info['dur'], credit=credit)
        if cut:
            _, C, X = _cut_view(project, cut, *candidates(project, cfg, 1e9, credit=False))
            if C is None:
                raise RuntimeError('the record of the cut "%s" names no segments with their times: build it again (python tools/cutdown.py build %s)' % (cut, cut))
            X = list(X) + [(-1.0, 0.0, 'before the film'), (info['dur'] - (CREDIT_S if credit else 0.1), info['dur'] + 1.0, 'the credit is on screen' if credit else 'the last frame')]
        pick, table = choose(fpath, C, X, info['fps'], eng, reader)
        log(head)
        log('       t    ink   line  verdict')
        for r in table:
            log('  %6.2f  %5s  %5s  %s%s' % (r['t'], ('%.0f %%' % r['ink']) if r['ink'] is not None else '', ('%.1f %%' % r['line']) if r['line'] is not None else '',
                                            r['verdict'], ('  "%s"' % r['text'][:36]) if r['text'] else ''))
        if pick is None:
            log('no beat frame meets the rules (ink %g to %g %%, a reading line of %g %% of the frame height, outside seams, captions and the credit). '
                'Choose one yourself: python tools/poster.py --at SECONDS' % (INK_MIN, INK_MAX, LINE_MIN))
            return 1, {'film': _rel(fpath, project), 'pick': None, 'table': table}
        t = pick['t']
    else:
        t = frame_t(min(max(0.0, float(at)), max(0.0, info['dur'] - 1.0 / info['fps'])), info['fps'])      # the frame on screen at that second
        g = grab(fpath, t, fps=info['fps'])
        m = measure(g) if g else {'ink': None, 'line': 0.0}
        pct, text, how = reading_line(fpath, t, eng, reader, m if g else None, info['fps'])
        pick = {'t': round(t, 3), 'why': 'chosen with --at', 'ink': m['ink'], 'line': pct, 'text': text, 'how': how, 'verdict': 'chosen'}
        log(head)
        short = ([] if m['ink'] is None or INK_MIN <= m['ink'] <= INK_MAX else ['ink %.0f %% is outside %g to %g %%' % (m['ink'], INK_MIN, INK_MAX)]) + \
                ([] if pct >= LINE_MIN else ['no reading line of %g %% of the frame height (%.1f %%)' % (LINE_MIN, pct)])
        if short:
            log('  note  the frame at %.2f s does not meet the poster rules: %s. It is written all the same: you chose it.' % (t, '; '.join(short)))
    paths = export(fpath, t, out_dir, stem, fmt, info)
    doc = {'film': _rel(fpath, project), 'sha256': _sha256(fpath), 't': pick['t'], 'ink': pick['ink'],
           'line': pick['line'], 'text': pick['text'], 'how': pick['how'], 'why': pick['why'], 'files': [_rel(p, project) for p in paths], 'table': table}
    with open(os.path.join(out_dir, stem + '_poster.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False); fh.write('\n')
    log('poster: %.2f s (%s), ink %s, reading line %.1f %% of the frame height%s%s' % (
        pick['t'], pick['why'], ('%.0f %%' % pick['ink']) if pick['ink'] is not None else 'not measured', pick['line'],
        (' "%s"' % pick['text'][:40]) if pick['text'] else '', '' if pick['how'] != 'estimated' else ' (estimated: look at it)'))
    log('written: ' + ', '.join(_rel(p, project) for p in paths))
    return 0, doc


def _sha256(path):
    sha = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            sha.update(block)
    return sha.hexdigest()


def poster_for(project, film=None):
    """The poster on record for a film, for a review sheet that shows it first: {'t', 'files', 'small' (the 1280-wide
    image), 'text', 'current'}, or None when no poster was written beside the film. 'current' is False when the film
    has been built again since: the poster then shows a frame of an earlier build."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'), {}) or {}
    fpath = os.path.abspath(os.path.join(project, film or cfg.get('output') or 'out/%s.mp4' % cfg.get('name', 'film')))
    doc = _json(os.path.splitext(fpath)[0] + '_poster.json')
    if not isinstance(doc, dict) or not isinstance(doc.get('files'), list):
        return None
    files = [os.path.join(project, f) for f in doc['files'] if isinstance(f, str) and os.path.exists(os.path.join(project, f))]
    if not files:
        return None
    current = (_sha256(fpath) == doc.get('sha256')) if os.path.exists(fpath) else None
    return {'t': doc.get('t'), 'files': files, 'small': files[-1], 'text': doc.get('text') or '', 'current': current}


# ------------------------------------------------------------------------------------------------ selftest
def _card(w, h, ground, ink, lines):
    """A grey frame: `lines` are (y, height, x0, glyphs) rows of block letters, `height` tall, in level `ink`."""
    rows = [bytearray([ground]) * w for _ in range(h)]
    for y, gh, x0, n in lines:
        gw, gap = max(2, int(gh * 0.55)), max(1, int(gh * 0.3))
        for k in range(n):
            x = x0 + k * (gw + gap)
            if x + gw >= w:
                break
            for yy in range(y, min(h, y + gh)):
                rows[yy][x:x + gw] = bytes([ink]) * gw
    return b''.join(bytes(r) for r in rows)


def _film(path, frames, w=480, h=270, fps=30):
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '%dx%d' % (w, h), '-r', str(fps), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p', path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f)
    p.stdin.close(); p.wait()
    return path


def selftest():
    import time
    started, ok = time.time(), True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', label)); ok = ok and bool(cond)
    W, H = MW, MH
    plate = bytes([18]) * (W * H)
    headline = _card(W, H, 18, 230, [(200, 40, 120, 24)])                                   # one line of 40 rows (7.4 % of 540) across the card
    mark = _card(W, H, 18, 230, [(200, 40, 120, 4)])                                        # the same line, four letters wide
    small = _card(W, H, 240, 40, [(40 + 22 * k, 10, 60, 40) for k in range(20)])            # twenty lines of 10 rows: 1.9 % each
    bar = bytes([18]) * (W * 250) + bytes([200]) * (W * 60) + bytes([18]) * (W * (H - 310))
    busy = _card(W, H, 18, 230, [(10 + 52 * k, 44, 10, 26) for k in range(10)])             # ten tall lines, edge to edge
    mh, mm, ms, mb, mp, my = measure(headline), measure(mark), measure(small), measure(bar), measure(plate), measure(busy)
    t(mp['blank'] and mp['ink'] == 0 and mp['line'] == 0 and mp['ground'] == 18 and not mh['blank'],
      'a flat plate is blank and carries no ink; a card with a headline is a picture')
    t(mh['line'] == 7.4 and INK_MIN <= mh['ink'] <= INK_MAX and mm['ink'] < INK_MIN and my['ink'] > INK_MAX and INK_MIN <= ms['ink'] <= INK_MAX,
      'ink is the share of occupied cells: a headline across the card %.0f %%, four letters on an empty card %.0f %%, ten lines edge to edge %.0f %%'
      % (mh['ink'], mm['ink'], my['ink']))
    t(ms['line'] == 0 and mb['line'] == 0 and my['line'] == 8.1,
      'a line of 40 rows on 540 is a reading line of 7.4 %; lines of 10 rows are not one, and a filled bar is not text: its rows cross no ink edges')
    t(measure(headline) == mh, 'the measure is arithmetic on the bytes: the same frame gives the same numbers')
    t(wants_poster({'open': 'poster'}) and wants_poster({'genre': 'social', 'open': 'poster'}) and not wants_poster({'genre': 'social'})
      and not wants_poster({'genre': 'social', 'open': 'fade'}) and not wants_poster({}) and not wants_poster({'genre': 'proof'}) and not wants_poster(None),
      'a film opens on a poster only when film.json says "open": "poster"; the social genre alone, "open": "fade" and any other film do not')
    typo = gate_row({'cfg': {'open': 'Poster'}})
    t(not typo[0] and typo[1] == 'film.json "open" is "Poster"; it is "poster" or "fade"' and gate_row({'cfg': {'open': None}})[0]
      and not gate_row({'cfg': {'genre': 'social', 'open': True}})[0],
      'film.json "open" with a value that is neither "poster" nor "fade" fails the row: a key that is set and cannot be read is not skipped')
    if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('  note  ffmpeg is not on the path: the film part of the selftest was skipped')
        print('\nposter.py selftest: %s  (%.0f s)' % ('PASS' if ok else 'FAIL', time.time() - started))
        return 0 if ok else 1
    root = tempfile.mkdtemp(prefix='poster_')
    try:
        os.makedirs(os.path.join(root, 'out'))
        w, h = 480, 270
        c_plate = bytes([18]) * (w * h)
        c_head = _card(w, h, 18, 230, [(100, 20, 60, 24)])                                  # 20 rows of 270: 7.4 %
        c_big = _card(w, h, 18, 230, [(90, 30, 40, 16)])                                    # 30 rows: 11.1 %
        c_small = _card(w, h, 240, 40, [(20 + 11 * k, 5, 30, 40) for k in range(20)])
        c_busy = _card(w, h, 18, 230, [(5 + 26 * k, 22, 5, 26) for k in range(10)])         # ten tall lines edge to edge: too much ink
        fade = _film(os.path.join(root, 'out', 'fade.mp4'), [c_plate] * 15 + [c_head] * 45)
        opens = _film(os.path.join(root, 'out', 'opens.mp4'), [c_head] * 60)
        late = _film(os.path.join(root, 'out', 'late.mp4'), [c_small] * 30 + [c_head] * 30)
        f_ok, d_ok = open_frame(opens, eng=None)
        f_fade, d_fade = open_frame(fade, eng=None)
        f_late, d_late = open_frame(late, eng=None)
        got = re.search(r'a reading line of (\d+\.\d) % of the frame height is on screen at 0\.00 s', d_ok)
        t(f_ok and got and 7.0 <= float(got.group(1)) <= 8.2 and 'warn: estimated from the pixels' in d_ok,
          'open frame: a film that opens on its headline passes; with no text engine the line is an estimate and the row says so')
        t(not f_fade and 'frame 0 is a flat plate' in d_fade, 'open frame: a film that opens on a head-fade plate fails, engine or not (%s)' % d_fade[:50])
        t(f_late and 'warn: no text engine' in d_late and 'look at the first frame' in d_late,
          'open frame: small text only and no text engine: the pixel estimate never fails a film, the row passes with a warn:')
        small_read = lambda film, tt: [('Orders by region', 2.1), ('late', 1.8)]
        big_read = lambda film, tt: [('Monday, answered.', 7.9), ('Acme Console', 2.2)] if tt >= 0.25 else [('Acme Console', 2.2)]
        f_r, d_r = open_frame(late, reader=small_read)
        f_b, d_b = open_frame(late, reader=big_read)
        t(not f_r and 'no line of text of 5 % of the frame height is on screen within 0.5 s' in d_r and 'tallest line read is 2.1 % ("Orders by region")' in d_r
          and f_b and 'a reading line of 7.9 %' in d_b and 'at 0.25 s ("Monday, answered.")' in d_b and 'warn' not in d_b,
          'open frame, text read: lines of 2 % fail and the detail names the tallest; a line of 7.9 % that is up by 0.25 s passes')
        f_q, _ = open_frame(late, qa={'open_frame': {'line_min': 2.0}}, reader=small_read)
        t(f_q, 'qa.json "open_frame": {"line_min": 2.0} lowers the bar for a film that needs it')
        t(gate_row({'project': root, 'film': fade, 'cfg': {'name': 'film'}}) == (True, 'not configured - skipped (film.json "open": "poster" switches it on)')
          and gate_row({'project': root, 'film': fade, 'cfg': {'genre': 'social', 'open': 'fade'}})[1].endswith('; this film says "fade")')
          and not gate_row({'project': root, 'film': fade, 'cfg': {'open': 'poster'}, 'qa': {'open_frame': {'backend': 'none'}}})[0]
          and gate_row({'project': root, 'film': fade, 'cfg': {'genre': 'social'}}) == (True, 'not configured - skipped (film.json "open": "poster" switches it on)')
          and gate_row({'project': root, 'film': opens, 'cfg': {'genre': 'social', 'open': 'poster'}, 'qa': {'open_frame': {'backend': 'none'}}})[0]
          and not gate_row({'project': root, 'film': os.path.join(root, 'out', 'none.mp4'), 'cfg': {'open': 'poster'}})[0],
          'the row: a film with no "open" is not configured (so is one that says "fade", and a social film that does not say "open": "poster", '
          'although it starts on its head-fade plate); a poster film is judged; a film that is not there fails')
        # ---- the poster: an 8 s film of four cards, a seam across 3.9-4.2 s, a caption over the second card's first half
        film = _film(os.path.join(root, 'out', 'Acme_Poster_Test.mp4'), [c_plate] * 60 + [c_head] * 60 + [c_small] * 60 + [c_busy] * 30 + [c_big] * 30)
        with open(os.path.join(root, 'film.json'), 'w', encoding='utf-8') as fh:
            json.dump({'name': 'film', 'output': 'out/Acme_Poster_Test.mp4', 'creator_credit': False, 'captions': {'config': 'scenes/captions.json', 'burn': True}}, fh)
        tl = {'total': 8.0, 'cuts': [2.0, 4.0, 6.0, 7.0], 'seams': [{'id': 'a\u2192b', 'cut': 4.0, 't0': 3.9, 't1': 4.2}],
              'holds': [{'id': 'title', 't0': 2.0, 't1': 4.0, 'hold': 0.5}], 'shots': [{'clip': 'nb', 't0': 4.0, 't1': 6.0}],
              'sync': [{'id': 'stamp', 't': 7.1}], 'phases': [{'name': 'hook', 'start': 0.0, 'dur': 2.0}, {'name': 'title', 'start': 2.0, 'dur': 2.0}]}
        with open(os.path.join(root, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            json.dump(tl, fh)
        groups = [{'fate': 'rail', 'in': 2.0, 'out': 2.9}, {'fate': 'drop', 'in': 3.0, 'out': 3.8}, {'fate': 'rail', 'in': 5.0, 'out': 5.5}]

        def captions(rows):
            with open(os.path.join(root, 'out', 'caption_groups.json'), 'w', encoding='utf-8') as fh:
                json.dump({'groups': rows}, fh)
        captions(groups)
        dark = lambda tt, fps=None: measure(grab(film, tt, fps=fps))['ground'] < 128      # the headline card (frames 60-119) is dark, the small text (120-179) light
        t(dark(3.967, 30) and dark(3.99, 30) and not dark(4.0, 30) and dark(3.967) and not dark(3.99)
          and frame_t(3.967, 30) == 119 / 30.0 and frame_t(3.933, 30) == 118 / 30.0 and frame_t(0.25, 25) == 0.24 and frame_t(-1, 30) == 0.0,
          'the frame on screen at t is the one that is read: a frame time rounded to milliseconds stays on its own frame, and 3.99 s is still frame 119')
        lines = []
        rc, doc = run(root, eng=None, log=lines.append)
        by = {r['t']: r for r in doc.get('table', [])}
        t(rc == 0 and doc['t'] == 7.4 and 10.6 <= doc['line'] <= 12.0 and doc['how'] == 'estimated' and doc['why'] == 'sync stamp',
          'auto: the frame with the tallest reading line wins, the earliest of equals: 7.40 s, a line of %.1f %% (%s)' % (doc.get('line') or 0, doc.get('why')))
        t(by[2.5]['verdict'] == 'a caption is on screen' and by[3.5]['verdict'] == 'ok' and 7.0 <= by[3.5]['line'] <= 8.2 and by[3.5]['why'] == 'the hold of title'
          and by[4.3]['verdict'] == 'inside the seam a→b' and 'no reading line' in by[4.5]['verdict'] and by[5.0]['verdict'] == 'a caption is on screen'
          and by[6.5]['verdict'] == 'ink 100 % is outside 8 to 60 %' and by[1.0]['verdict'].startswith('ink 0 %') and 7.5 in by and 3.7 in by
          and [r['t'] for r in doc['table'] if r['why'] == 'between two captions'] == [3.967],
          'auto: frames under a caption, inside a seam window, with too little or too much ink, or with small text only are left out, each with its reason; '
          'the gap between two captions is a candidate of its own')
        files = [os.path.join(root, f) for f in doc['files']]
        sizes = [tuple(int.from_bytes(open(p, 'rb').read(24)[k:k + 4], 'big') for k in (16, 20)) for p in files]      # the PNG header's width and height
        t(sizes == [(1920, 1080), (1280, 720)] and [os.path.basename(p) for p in files] == ['Acme_Poster_Test_poster_1920x1080.png', 'Acme_Poster_Test_poster_1280x720.png']
          and os.path.exists(os.path.join(root, 'out', 'Acme_Poster_Test_poster.json')),
          'the poster is written at 1920x1080 and 1280x720 beside the film, with a record of the pick')
        first = [open(p, 'rb').read() for p in files]
        rc2, doc2 = run(root, eng=None, log=lambda *_: None)
        t(rc2 == 0 and doc2['t'] == doc['t'] and [open(p, 'rb').read() for p in files] == first, 'a second run picks the same frame and writes the same bytes')
        on_record = poster_for(root) or {}
        with open(film, 'ab') as fh:                                        # the film built again: other bytes under the same name
            fh.write(b'\0')
        rebuilt = poster_for(root) or {}
        with open(film, 'rb+') as fh:
            fh.truncate(os.path.getsize(film) - 1)
        t(on_record.get('t') == 7.4 and os.path.basename(on_record.get('small', '')) == 'Acme_Poster_Test_poster_1280x720.png' and on_record.get('current') is True
          and rebuilt.get('current') is False and poster_for(root, 'out/fade.mp4') is None,
          'poster_for() gives a review sheet the poster on record, its time and its 1280-wide image, and says when the film was built again since; a film with no poster has none')
        rc3, doc3 = run(root, at='1.01', eng=None, fmt='jpg', log=lines.append)
        t(rc3 == 0 and doc3['t'] == 1.0 and [os.path.splitext(f)[1] for f in doc3['files']] == ['.jpg', '.jpg'] and all(os.path.exists(os.path.join(root, f)) for f in doc3['files'])
          and any('does not meet the poster rules' in x and 'ink 0 %' in x for x in lines),
          '--at SECONDS writes the frame on screen at that second (1.01 s is the frame at 1.00 s), as JPEG on request, and says when it does not meet the rules')
        with open(os.path.join(root, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            json.dump({'total': 8.0, 'cuts': [2.0], 'phases': [{'name': 'hook', 'start': 0.0, 'dur': 2.0}]}, fh)
        posters = lambda: [f for f in os.listdir(os.path.join(root, 'out')) if '_poster' in f]
        for f in posters():
            os.remove(os.path.join(root, 'out', f))
        rc6, doc6 = run(root, eng=None, log=lambda *_: None)                # no seam now: the gap between the captions is the one good frame
        t(rc6 == 0 and doc6['t'] == 3.967 and doc6['why'] == 'between two captions' and 7.0 <= doc6['line'] <= 8.2 and len(posters()) == 3,
          'auto: with no other beat frame within the rules, the clear picture between two captions is the poster (3.97 s, the last frame of the headline)')
        for f in posters():
            os.remove(os.path.join(root, 'out', f))
        captions(groups[:2])                                                # one caption on screen: no gap, and so no frame at all
        rc5, doc5 = run(root, eng=None, log=lambda *_: None)
        t(rc5 == 1 and doc5['pick'] is None and len(doc5['table']) >= 2 and all(r['verdict'] not in ('', 'ok') for r in doc5['table']) and not posters(),
          'no beat frame within the rules: exit 1 with the table and a reason on every row, and no image is written')
        captions(groups)
        os.makedirs(os.path.join(root, 'out', 'cuts', 'soc'))
        with open(os.path.join(root, 'out', 'cuts', 'soc', 'cut.json'), 'w', encoding='utf-8') as fh:
            json.dump({'output': 'out/Acme_Poster_Test.mp4', 'segments': [{'src_in': 2.0, 'src_out': 4.0, 'at': 0.0}, {'src_in': 7.0, 'src_out': 8.0, 'at': 2.0}],
                       'joins': [{'at': 2.0}], 'sentences': [{'phase': 'title', 'n': 1, 'at': [0.4, 1.6]}]}, fh)
        with open(os.path.join(root, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            json.dump(tl, fh)
        C, X = candidates(root, _json(os.path.join(root, 'film.json')), 1e9, credit=False)
        rec, C2, X2 = _cut_view(root, 'soc', C, X)
        t(rec is not None and all(0.15 <= c[0] <= 2.85 for c in C2) and any(abs(c[0] - 1.5) < 1e-6 for c in C2) and any('sentence title:1' in c[1] for c in C2)
          and any(x[2] == 'a join of the cut' for x in X2) and any(x[2] == 'a caption is on screen' and abs(x[0] - 0.0) < 1e-6 for x in X2),
          'for a cut-down the film\'s beat frames move to the cut\'s clock: frames of cut sentences drop out, joins are left out, captions come along')
        rc7, doc7 = run(root, cut='soc', eng=None, log=lambda *_: None)     # the record names the test film as the cut's file: the path, not the picture, is under test
        try:
            run(root, cut='nope', eng=None, log=lambda *_: None); unbuilt = ''
        except RuntimeError as e:
            unbuilt = str(e)
        t(rc7 == 0 and doc7['t'] == 2.4 and doc7['why'] == 'sync stamp' and 'has not been built' in unbuilt,
          '--cut NAME picks on the cut\'s clock (2.40 s: the sync point the film has at 7.40 s); a cut that was not built is refused')
        os.makedirs(os.path.join(root, 'out', 'cuts', 'torn'))
        with open(os.path.join(root, 'out', 'cuts', 'torn', 'cut.json'), 'w', encoding='utf-8') as fh:      # a record edited by hand: no times left
            json.dump({'output': 'out/Acme_Poster_Test.mp4', 'segments': [{'k0': 0, 'k1': 30}], 'joins': [{}], 'sentences': [{}]}, fh)
        try:
            run(root, cut='torn', eng=None, log=lambda *_: None); torn = ''
        except RuntimeError as e:
            torn = str(e)
        import contextlib
        with contextlib.redirect_stderr(io.StringIO()) as said:
            rc_nan, rc_inf = main(['--at', 'nan', '--project', root]), main(['--at', 'inf', '--project', root])
        t('names no segments with their times' in torn and (rc_nan, rc_inf) == (2, 2) and said.getvalue().count('--at takes "auto" or a time in seconds') == 2,
          'a cut record that lost its times is refused in a plain sentence; --at takes a number of seconds, not "nan" or "inf"')
        # ---- --project: a path that is not a folder is refused, and the film around it is never the one that gets the poster
        missing = os.path.join(root, 'copies', 'acme-generik')
        held = lambda: sorted((p, os.path.getsize(p), os.path.getmtime(p)) for p in (os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs))
        was = held()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as said:
            codes = (main(['--at', 'auto', '--project', missing]), main(['--at', '1.0', '--project', missing]), main(['--open', '--project', missing]))
        t(codes == (2, 2, 2) and said.getvalue().count('is not a folder (--project DIR)') == 3 and held() == was and find_project(os.path.join(root, 'out')) == os.path.abspath(root),
          'a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its out/ for example, stands for the film')
        # ---- a shot whose footage has people nobody has cleared (the media ledger)
        try:
            LG = importlib.import_module('ledger')
            os.makedirs(os.path.join(root, 'footage'))
            with open(os.path.join(root, 'footage', 'harbour.mp4'), 'wb') as fh:
                fh.write(b'a stand-in for a stock clip of a harbour')
            L = LG.Ledger(root)
            L.add('footage/harbour.mp4', kind='footage')
            cfg5 = _json(os.path.join(root, 'film.json'))
            shots = {'total': 8.0, 'shots': [{'clip': 'harbour', 't0': 4.0, 't1': 6.0}, {'clip': 'nb', 't0': 6.0, 't1': 8.0}]}
            people = lambda: [x for x in candidates(root, cfg5, 8.0, timeline=shots, credit=False)[1] if 'people' in x[2]]
            open_review = people()
            L.record_people('footage/harbour.mp4', 'none', 'A. Reviewer')
            t(open_review == [(4.0, 6.0, 'people in "harbour" are not cleared')] and not people(),
              'a shot of third-party footage whose people review is open gives no poster frame; once a person has recorded "none" it may')
            os.remove(os.path.join(root, 'media.jsonl'))
        except ImportError:
            print('  note  tools/ledger.py is not beside this tool: the people case was skipped')
        # ---- one real read, when the fast text engine and a font are on this machine
        eng, why = engine(root)
        font = next((f for f in ('C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/System/Library/Fonts/Helvetica.ttc') if os.path.exists(f)), None)
        if eng and getattr(eng[1], 'name', '') == 'winocr' and font:
            ff = font.replace(':', '\\:')
            real = os.path.join(root, 'out', 'real.mp4')
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'color=c=0x10202A:s=1920x1080:r=30', '-t', '0.2', '-vf',
                            "drawtext=fontfile='%s':text='Monday answered':x=200:y=400:fontsize=130:fontcolor=white,"
                            "drawtext=fontfile='%s':text='Acme is fictional and so is its data':x=200:y=800:fontsize=30:fontcolor=white" % (ff, ff),
                            '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', real], capture_output=True)
            pct, text, how = reading_line(real, 0.1, eng)
            est = measure(grab(real, 0.1))
            f_real, d_real = open_frame(real, project=root)
            t(how == 'read' and 6.0 <= pct <= 14.0 and 'monday' in text.lower() and abs(est['line'] - pct) <= 4.0 and f_real and 'warn' not in d_real,
              'one real read with %s: a 130 px headline on a 1080-line frame is read as a line of %.1f %% ("%s"); the pixel estimate says %.1f %%'
              % (eng[1].name, pct, text[:24], est['line']))
        else:
            print('  note  no fast text engine or no font file here (%s): the real read was skipped' % (why or 'the installed engine is the slow one'))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('\nposter.py selftest: %s  (%.0f s)' % ('PASS' if ok else 'FAIL', time.time() - started))
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selftest' in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog='poster.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project'); ap.add_argument('--film', help='film path relative to the project (default: film.json output)')
    ap.add_argument('--cut', help='a cut-down built by tools/cutdown.py: its file and its clock')
    ap.add_argument('--at', help='"auto", or a time in seconds'); ap.add_argument('--open', action='store_true', help='judge the opening instead of writing a poster')
    ap.add_argument('--out', help='folder for the images (default: beside the film)'); ap.add_argument('--format', choices=('png', 'jpg'), default='png')
    ap.add_argument('--json', action='store_true')
    try:
        ns = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if ns.project and not os.path.isdir(ns.project):           # a mistyped path is never looked up in the folders above it: that would be another film
        print('poster.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    project = find_project(ns.project)
    if not os.path.exists(os.path.join(project, 'film.json')):
        print('poster.py: no film.json in %s' % project, file=sys.stderr); return 2
    cfg = _json(os.path.join(project, 'film.json'), {}) or {}
    if ns.open:
        film = os.path.join(project, ns.film or cfg.get('output') or 'out/%s.mp4' % cfg.get('name', 'film'))
        if ns.cut:
            rec = _json(os.path.join(project, 'out', 'cuts', ns.cut, 'cut.json')) or {}
            film = os.path.join(project, rec.get('output') or 'out/none.mp4')
        okf, detail = open_frame(film, cfg, _json(os.path.join(project, 'qa.json'), {}) or {}, project=project)
        print('  %-18s %s  %s' % (GATE_NAME, 'PASS' if okf else 'FAIL', detail))
        return 0 if okf else 1
    if not ns.at:
        ap.print_help(); return 2
    if ns.at != 'auto':
        try:
            if not math.isfinite(float(ns.at)):
                raise ValueError(ns.at)
        except ValueError:
            print('poster.py: --at takes "auto" or a time in seconds', file=sys.stderr); return 2
    try:
        rc, doc = run(project, ns.film, ns.cut, ns.at, ns.out, ns.format, log=(lambda *_: None) if ns.json else print)
    except RuntimeError as e:
        print('poster.py: %s' % e, file=sys.stderr); return 2
    if ns.json:
        print(json.dumps(doc, indent=1, ensure_ascii=False))
    return rc


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
