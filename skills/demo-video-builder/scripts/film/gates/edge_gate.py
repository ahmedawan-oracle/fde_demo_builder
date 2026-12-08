# -*- coding: utf-8 -*-
"""edge_gate.py - no line of product text is cut by the edge of the picture.  (qa_film.py plug-in, v5.3)

Row `edges clean`. A footage shot shows a window of a recording: the whole screen, a zoomed part of it, or a band of a
long page that scrolls. Wherever that window ends, the picture must end between two lines of text, on a border of the
product's own layout or on blank page. A word, a table row or a paragraph that the window cuts through reads as
careless editing.

WHAT IS MEASURED
  Framings     every settled framing of every footage shot: the first and the last frame, the frame on which each
               camera move ends (read from the camera samples in out/camera_curves.json: the pose stops changing),
               and every scroll stop of a page clip. One framing is a camera pose plus, for a page, a scroll position.
  Window       the part of the source picture that framing shows, in source pixels:
                 still / seq       the camera rectangle on the clip's own frame
                 page              the camera rectangle on the stitched page at that scroll position
                 page in chrome    the scroll band (its top and bottom edge on the stitched page) and, when the camera
                                   is pushed in, the camera rectangle on the screen as it is drawn (chrome + band)
  Text test    for an edge with picture on both sides (a zoomed framing, a scroll band): a strip of the source picture
               across the edge is read by the text engine the leak gate uses. Every recognised line is measured again
               on the pixels (the rows or columns that really hold ink), and the row FAILS when that ink reaches more
               than `tolerance_px` (2 px of the delivered 1080p frame) past the edge on BOTH sides. Words on one row
               that stand further apart than 1.2 line heights are separate lines, so an edge in the gutter between
               two table columns is clean.
  Ink test     clusters of thin strokes that run into the edge. It runs on an edge that is the border of the source
               picture itself (nothing beyond it can be read), on every edge when no text engine is installed, and on
               an edge where the engine read no cut line (a script it does not read, type too small for it). This test
               cannot tell text from an icon, so it only ever adds a `warn:`. A picture with no ground colour (a
               photograph) is left alone.
  Page fade    a page shot may soften the top or bottom edge of its band: `fade: {top, bottom}` on the shot (stage px;
               lib/footage.js draws it, FOOT.withScroll sets it, lib/camera.js writes it into out/camera_curves.json). Such
               an edge is measured, not trusted: a line the edge cuts passes only when the fade, as tall as the lane draws
               it at that scroll position, reaches at least to the end of the part of the line that shows. A fade whose
               colour is `fade_ground` (32) grey levels or more from the page under it is a `warn:`, and so is a fade
               the shot asks to be taller than 96 px: it covers any cut line, and dims the lines under it as well. Where
               the engine read no line and only the ink test saw strokes, the detail says the fade was not measured.
  Scroll fade  an edge a scene softens by its own means is declared in qa.json `edges.fade_edges` and is not tested.
  Not tested   a clip marked `"broll": true` in clips.json (camera footage: any frame cuts a sign somewhere), and the
               camera rectangle of a staged shot (a window on a wallpaper; this gate does not know the stage geometry).
               The scroll band of a staged page is still tested, with the tolerance counted at camera scale 1. Both
               are named in the detail.
  Inputs       every footage shot of out/timeline.json needs its camera samples and its picture; a shot without them
               FAILS the row as a missing input.

The page scroll position comes from out/camera_curves.json: the `scrollStops` of the shot (written when film.json sets a
camera policy) or a `y` on every sample. Without either, scenes/shots.js is read through node (the chain
export_timeline.js uses). When none of the three works the page edges are reported as not checked.

qa.json (the row runs when the block is present, or when film.json carries `product_camera`; `"edges": false` switches
it off; with neither, the row passes as 'not configured - skipped'):
    "edges": {"tolerance_px": 2,
              "fade_edges": {"<clip>": ["top"], "*": []},     edges a scene softens itself ("*" = every clip): not tested
              "fade_ground": 32,                               grey levels between a page fade and the page before it warns
              "max_strips": 400,                               strips the text engine reads before the ink test takes over
              "backend": "auto"}                               auto | winocr | rapidocr | none

    python gates/edge_gate.py --selftest                synthetic pages and stills in a temporary folder
    python gates/edge_gate.py <project> [film.mp4]      run the row on a project
    exit 0 pass, 1 findings, 2 usage
"""
import json, math, os, re, subprocess, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['edges clean']
STAGE_W, STAGE_H = 1280.0, 720.0
FRAME_W = 1920.0                         # the recording width lib/footage.js assumes for a page drawn inside its chrome
DEFAULTS = {'tolerance_px': 2.0, 'fade_edges': {}, 'backend': 'auto', 'pad': 64, 'pad_side': 96, 'ink': 40.0,
            'min_chars': 2, 'max_strips': 400, 'film_w': 1920.0, 'fade_ground': 32.0}
FADE_TALL = 96.0                         # stage px: a page fade asked taller than this dims more than the line the edge cuts (FOOT.withScroll sets 32)
HINT = ('move the scroll stop or the framing so the edge falls between lines, give the page shot a fade tall enough for the line '
        '(fade: {top, bottom} in shots.js), or declare a fade the scene draws itself (qa.json edges.fade_edges)')


# ---------------------------------------------------------------- shared with shot_edges_gate.py
def switch(ctx, *keys):
    """('on' | 'off' | 'absent', block). A row is on when qa.json holds one of its blocks or when film.json carries
    `product_camera` (a film scaffolded on v5.3); `false` in qa.json switches it off; otherwise it is not configured."""
    qa, cfg = ctx.get('qa') or {}, ctx.get('cfg') or {}
    block, seen = {}, False
    for k in keys:
        if k in qa:
            if qa[k] is False:
                return 'off', {}
            seen = True
            if isinstance(qa[k], dict):
                block.update(qa[k])
    if seen:
        return 'on', block
    return ('on', {}) if 'product_camera' in cfg else ('absent', {})


def footage_shots(ctx):
    """[{clip, t0, t1, play, seam}] from out/timeline.json; a shot with no end runs to the end of the narration."""
    tl = ctx.get('timeline') or {}
    total = float(tl.get('total') or ctx.get('dur') or 0.0)
    out = []
    for s in tl.get('shots') or []:
        if not isinstance(s, dict) or not s.get('clip') or not isinstance(s.get('t0'), (int, float)):
            continue
        t1 = float(s['t1']) if isinstance(s.get('t1'), (int, float)) else total
        if math.isfinite(t1) and math.isfinite(float(s['t0'])) and t1 > float(s['t0']):
            out.append({'clip': str(s['clip']), 't0': float(s['t0']), 't1': t1, 'play': s.get('play') or None, 'seam': bool(s.get('seam'))})
    return out


def broll_clips(ctx):
    """names of the clips clips.json marks `"broll": true` (camera footage)."""
    p = os.path.join(ctx.get('project') or '.', (ctx.get('cfg') or {}).get('clips', 'clips.json'))
    try:
        rows = json.load(open(p, encoding='utf-8'))
    except (OSError, ValueError):
        return set()
    return {str(c['name']) for c in rows if isinstance(c, dict) and c.get('name') and c.get('broll')}


def clip_info(ctx, clip):
    """{dir, kind, meta, frames, broll} of a clip under broll/; kind is None when the folder holds no picture."""
    d = os.path.join(ctx.get('project') or '.', (ctx.get('cfg') or {}).get('broll', 'broll'), str(clip))
    meta = {}
    try:
        meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError):
        meta = {}
    frames = sorted(f for f in (os.listdir(d) if os.path.isdir(d) else []) if re.match(r'f_\d+\.jpg$', f))
    has_page = os.path.exists(os.path.join(d, 'page.jpg'))
    kind = meta.get('kind') if meta.get('kind') in ('still', 'seq', 'page') else None
    if kind is None:
        kind = 'page' if has_page else 'seq' if len(frames) > 1 else 'still' if frames else None
    if (kind == 'page' and not has_page) or (kind in ('still', 'seq') and not frames):
        kind = None
    return {'clip': str(clip), 'dir': d, 'kind': kind, 'meta': meta, 'frames': len(frames), 'broll': str(clip) in broll_clips(ctx)}


def engine(pref='auto'):
    """(backend | None, note): the leak gate's text engine, the fast one first."""
    if pref in ('none', False):
        return None, 'text engine switched off'
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import leak_gate as LG
        return LG.pick_backend(pref or 'auto', fastest=True)
    except Exception as e:                                   # a missing package, a DLL that does not load
        return None, 'text engine not loaded (%s)' % type(e).__name__


def read_box(backend, img, box=None):
    """the lines the engine reads on a PIL image, or inside `box` of it (boxes relative to the box origin)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import leak_gate as LG
    part = img.crop(tuple(int(v) for v in box)) if box else img
    return LG.ocr_image(backend, part, 1920)


def segments(lines, min_chars=2):
    """[{text, box}] text lines as the eye reads them: an engine line is split where two neighbouring words stand
    further apart than 1.2 line heights (table columns, a label beside a button); lines the engine is unsure of and
    lines with fewer than `min_chars` letters or digits are dropped."""
    out = []
    for ln in lines or []:
        if not isinstance(ln, dict) or not ln.get('box') or float(ln.get('conf', 1.0)) < 0.5:
            continue
        words = sorted([w for w in (ln.get('words') or []) if w.get('box')], key=lambda w: w['box'][0])
        if not words:
            parts = [(ln.get('text', ''), ln['box'])]
        else:
            hs = sorted(w['box'][3] for w in words)
            gap = 1.2 * max(8.0, float(hs[len(hs) // 2]))
            groups, cur = [], [words[0]]
            for w in words[1:]:
                p = cur[-1]['box']
                if w['box'][0] - (p[0] + p[2]) > gap:
                    groups.append(cur); cur = [w]
                else:
                    cur.append(w)
            groups.append(cur)
            parts = []
            for g in groups:
                x0 = min(w['box'][0] for w in g); y0 = min(w['box'][1] for w in g)
                x1 = max(w['box'][0] + w['box'][2] for w in g); y1 = max(w['box'][1] + w['box'][3] for w in g)
                parts.append((' '.join(str(w.get('text', '')) for w in g), [x0, y0, x1 - x0, y1 - y0]))
        for text, box in parts:
            text = ' '.join(str(text).split())
            if sum(1 for ch in text if ch.isalnum()) >= int(min_chars):
                out.append({'text': text, 'box': [int(round(v)) for v in box]})
    return out


def runs(mask):
    """[(a, b)] index runs where mask is True, b exclusive."""
    out, a = [], None
    for i, v in enumerate(mask):
        if v and a is None:
            a = i
        elif not v and a is not None:
            out.append((a, i)); a = None
    if a is not None:
        out.append((a, len(mask)))
    return out


# ---------------------------------------------------------------- camera samples, scroll positions, framings
def load_curves(ctx):
    """(curves | None, note): out/camera_curves.json, rebuilt the way motion_diag does when it is missing or stale."""
    P = ctx.get('project') or '.'
    path = os.path.join(P, 'out', 'camera_curves.json')
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import motion_diag as MD
        cur, _rep, _note = MD._curves(dict(ctx, cfg=ctx.get('cfg') or {}))
        if isinstance(cur, dict):
            return cur, None
    except Exception:
        pass                                                 # no node, no camera.js, a broken shots.js: read what is on disk
    if not os.path.exists(path):
        return None, 'out/camera_curves.json not found (node scenes/lib/camera.js --curves scenes/timing_<name>_data.js scenes/shots.js broll/clips.js)'
    try:
        cur = json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError) as e:
        return None, 'out/camera_curves.json unreadable (%s)' % type(e).__name__
    if not isinstance(cur, dict):
        return None, 'out/camera_curves.json is not an object with a "shots" list'
    shots = ctx.get('shots_js') or os.path.join(P, 'scenes', 'shots.js')
    stale = os.path.exists(shots) and os.path.getmtime(path) < os.path.getmtime(shots)
    return cur, ('camera samples are older than scenes/shots.js' if stale else None)


_DUMP = ("const path=require('path');const [timing,shots,lib]=process.argv.slice(1);global.window=global;"
         "require(path.resolve(lib,'grammar.js'));global.TX=require(path.resolve(lib,'timeline.js')).load(timing);"
         "require(path.resolve(lib,'footage.js'));try{require(path.resolve(lib,'camera.js'));}catch(e){}"
         "require(path.resolve(shots));"
         "process.stdout.write(JSON.stringify((global.SHOTS||[]).map(s=>({clip:s.clip,t0:s.t0,y0:s.y0||0,staged:!!s.staged,"
         "fade:s.fade&&typeof s.fade==='object'?s.fade:null,"
         "scroll:(s.scroll||[]).map(k=>({t0:k.t0,dur:k.dur,y:k.y}))}))));")


def shot_scrolls(ctx):
    """{(clip, t0): {y0, staged, fade, scroll: [{t0, dur, y}]}} read from scenes/shots.js through node; None when it
    cannot be read."""
    P = ctx.get('project') or '.'
    name = (ctx.get('cfg') or {}).get('name', 'film')
    timing = os.path.join(P, 'scenes', 'timing_%s_data.js' % name)
    shots = ctx.get('shots_js') or os.path.join(P, 'scenes', 'shots.js')
    lib = os.path.join(P, 'scenes', 'lib')
    if not (os.path.exists(timing) and os.path.exists(shots) and os.path.isdir(lib)):
        return None
    try:
        r = subprocess.run(['node', '-e', _DUMP, os.path.abspath(timing), os.path.abspath(shots), os.path.abspath(lib)],
                           capture_output=True, text=True, timeout=30, cwd=P)
        rows = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None
    if not isinstance(rows, list):
        return None
    return {(str(x.get('clip')), round(float(x.get('t0') or 0.0), 2)): x for x in rows if isinstance(x, dict)}


def scroll_at(sc, t):
    """page scroll (doc px) at film time t: the arithmetic of lib/footage.js scrollY."""
    y = float((sc or {}).get('y0') or 0.0)
    for k in (sc or {}).get('scroll') or []:
        u = min(1.0, max(0.0, (t - float(k['t0'])) / max(1e-6, float(k['dur']))))
        y += (float(k['y']) - y) * (1.0 - (1.0 - u) ** 3)
    return y


def visible(pose):
    """(x0, y0, x1, y1) of the stage the camera shows at a pose {s, cx, cy}."""
    s = max(1.0, float(pose.get('s', 1.0)))
    cx, cy = float(pose.get('cx', STAGE_W / 2)), float(pose.get('cy', STAGE_H / 2))
    hw, hh = STAGE_W / 2 / s, STAGE_H / 2 / s
    return (max(0.0, cx - hw), max(0.0, cy - hh), min(STAGE_W, cx + hw), min(STAGE_H, cy + hh))


def _same(a, b):
    return abs(a['s'] - b['s']) < 5e-4 and abs(a['cx'] - b['cx']) < 0.06 and abs(a['cy'] - b['cy']) < 0.06


def settled(samples, still=3):
    """indices of the samples on which a camera move ends and the pose then rests for at least `still` more samples."""
    out, n, i = [], len(samples), 1
    while i < n:
        if _same(samples[i], samples[i - 1]):
            i += 1; continue
        j = i
        while j < n and not _same(samples[j], samples[j - 1]):
            j += 1
        if j + still - 1 < n and all(_same(samples[q], samples[q - 1]) for q in range(j, j + still)):
            out.append(j - 1)
        i = j
    return out


def scroll_stops(cv):
    """[(t, y)] the parked scroll positions a camera curve carries (`scrollStops`, written with a camera policy), or None."""
    rows = cv.get('scrollStops')
    if not isinstance(rows, list) or not rows:
        return None
    out = [(float(r['t']), float(r['y'])) for r in rows if isinstance(r, dict) and isinstance(r.get('t'), (int, float)) and isinstance(r.get('y'), (int, float))]
    return sorted(out) or None


def framings(cv, sc=None):
    """[{t, why, pose, y}] the settled framings of one shot's camera curve; y is None when the scroll is unknown.
    The scroll position comes from the samples (`y`), else from the curve's `scrollStops`, else from `sc`
    (scenes/shots.js read through node)."""
    S = [s for s in (cv.get('samples') or []) if isinstance(s, dict) and 't' in s]
    if not S:
        return []
    idx = {}
    for i in settled(S):
        idx[i] = 'after a move'
    parked = scroll_stops(cv)
    if parked:
        stops = [t for t, _ in parked[1:]]
    else:
        stops = [float(k['t0']) + float(k['dur']) for k in (sc or {}).get('scroll') or []]
    if not stops:
        stops = [float(w[1]) for w in ((cv.get('windows') or {}).get('scroll') or []) if isinstance(w, (list, tuple)) and len(w) == 2]
    for te in stops:
        after = [i for i, s in enumerate(S) if s['t'] >= te - 1e-6]
        if after and after[0] < len(S) - 1:
            idx[after[0]] = 'scroll stop'
    idx[0] = 'first frame'
    idx[len(S) - 1] = 'last frame'
    has_y = all('y' in s for s in S)

    def y_at(s):
        if has_y:
            return float(s['y'])
        if parked:                                               # the last stop the page has reached (the first one is the start)
            return [y for t, y in parked if t <= float(s['t']) + 1e-6 or t == parked[0][0]][-1]
        return scroll_at(sc, float(s['t'])) if sc else None
    out, seen = [], set()
    for i in sorted(idx):
        s = S[i]
        y = y_at(s)
        key = (round(float(s['s']), 4), round(float(s['cx']), 1), round(float(s['cy']), 1), None if y is None else int(round(y)))
        if key in seen:
            continue
        seen.add(key)
        out.append({'t': float(s['t']), 'why': idx[i], 'pose': s, 'y': y})
    return out


def shot_fade(obj):
    """{'top': px, 'bottom': px, 'bg': colour}: the page fade of a shot, from its camera curve (lib/camera.js writes `fade`
    under a camera policy) or from the shot as scenes/shots.js has it. Stage px at camera scale 1; an edge with no usable
    height is left out, and {} means the shot has no fade."""
    f = (obj or {}).get('fade') if isinstance(obj, dict) else None
    if not isinstance(f, dict):
        return {}
    out = {}
    for k in ('top', 'bottom'):
        v = f.get(k)
        if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and v > 0:
            out[k] = float(v)
    if out and isinstance(f.get('bg'), str) and f['bg'].strip():
        out['bg'] = f['bg'].strip()
    return out


def fade_at(fade, t, fr):
    """(stage px of the shot's page fade on the edge test `t` sits on, stage px per source px): the fade as the lane draws
    it with the page at this framing's scroll position, never taller than the page continues beyond that edge
    (lib/footage.js fadeAt). (0.0, k) when the edge has no fade: the edge is not the top or bottom of a page band, the
    shot has none there, or the camera is pushed in on a bare page so that its window no longer ends on the band."""
    name, what = t['name'], t['what']
    W, H = t['pic'][0].size
    k = STAGE_W / FRAME_W if what == 'scroll band' else STAGE_W / float(W)
    if not fade or name not in fade or what not in ('scroll band', 'page') or fr.get('y') is None:
        return 0.0, k
    y = max(0.0, float(fr['y']))
    if what == 'page':
        V = visible(fr['pose'])
        if (name == 'top' and V[1] > 0.5) or (name == 'bottom' and V[3] < STAGE_H - 0.5):
            return 0.0, k
    beyond = y if name == 'top' else max(0.0, H - float(t['e']))
    return min(float(fade[name]), beyond * k), k


def _rgb(col):
    """(r, g, b) of a CSS colour written as #rgb, #rrggbb, rgb(...) / rgba(...), white or black; None for anything else."""
    s = str(col or '').strip().lower()
    if s in ('white', 'black'):
        return (255, 255, 255) if s == 'white' else (0, 0, 0)
    m = re.fullmatch(r'#([0-9a-f]{3}|[0-9a-f]{6})', s)
    if m:
        h = m.group(1)
        h = ''.join(ch + ch for ch in h) if len(h) == 3 else h
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r'rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,[^)]*)?\)', s)
    return tuple(min(255, int(v)) for v in m.groups()) if m else None


def ground_gap(t, f_px, k, bg):
    """grey levels between a page fade's colour and the page it lies on (the median of the rows under the fade; text is
    the smaller part of them, so the median is the ground). None when the colour is not one this gate can read."""
    rgb = _rgb(bg)
    if rgb is None:
        return None
    gray = t['pic'][1]
    H, W = gray.shape
    n = max(2, int(round(f_px / max(1e-6, k))))
    r0, r1 = (t['e'], min(H, t['e'] + n)) if t['name'] == 'top' else (max(0, t['e'] - n), t['e'])
    reg = gray[max(0, r0):r1, max(0, t['a']):min(W, t['b'])]
    if reg.size == 0:
        return None
    return abs(float(np.median(reg)) - (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]))


def seq_index(play, meta, t0, t1, t):
    """1-based source frame a seq shot shows at film time t (lib/footage.js seqFrameIndex for a numeric rate; a shot on
    a speed map or a rate lane is read proportionally, which is close enough to pick a frame to look at)."""
    n = int(meta.get('frames') or 1)
    p = play or {}
    frm = int(p.get('from') or 1)
    to = min(n, int(p.get('to') or n))
    rate = p.get('rate', 1)
    if p.get('map') or isinstance(rate, (list, tuple)):
        u = min(1.0, max(0.0, (t - t0) / max(1e-6, t1 - t0)))
        return max(1, min(n, frm + int(round(u * (to - frm)))))
    at = float(p.get('at', t0)) if play else t0
    f = frm + int(math.floor(max(0.0, t - at) * float(meta.get('fps') or 30) * float(rate or 1) + 1e-6))
    if f > to:
        if p.get('loop'):
            a, b = int(p['loop'][0]) + 1, int(p['loop'][1]) + 1
            f = a + ((f - to - 1) % max(1, b - a + 1))
        else:
            f = to
    if p.get('reverse'):
        f = to - (f - frm)
    return max(1, min(n, f))


# ---------------------------------------------------------------- pictures and the edges of a window
class Pics(object):
    """a small cache of source pictures: path -> (PIL RGB image, uint8 grey array)."""

    def __init__(self, keep=6):
        self.keep, self.c, self.order = keep, {}, []

    def put(self, key, im):
        self.c[key] = (im, np.asarray(im.convert('L'), dtype=np.uint8))
        self.order.append(key)
        while len(self.order) > self.keep:
            self.c.pop(self.order.pop(0), None)
        return self.c[key]

    def get(self, path):
        if path in self.c:
            return self.c[path]
        from PIL import Image
        return self.put(path, Image.open(path).convert('RGB'))


def _rect_tests(key, pic, x0, y0, x1, y1, fx, fy, what=''):
    """the four edges of a window (x0, y0, x1, y1) on a picture; an edge on the picture's own border is not interior."""
    W, H = pic[0].size
    x0, y0, x1, y1 = max(0.0, x0), max(0.0, y0), min(float(W), x1), min(float(H), y1)
    T = []

    def add(name, orient, e, a, b, interior, scale):
        if b - a >= 16:
            T.append({'name': name, 'orient': orient, 'e': int(round(e)), 'a': int(math.floor(a)), 'b': int(math.ceil(b)),
                      'interior': bool(interior), 'scale': float(scale), 'what': what, 'key': key, 'pic': pic})
    add('top', 'h', y0, x0, x1, y0 > 0.5, fy)
    add('bottom', 'h', y1, x0, x1, y1 < H - 0.5, fy)
    add('left', 'v', x0, y0, y1, x0 > 0.5, fx)
    add('right', 'v', x1, y0, y1, x1 < W - 0.5, fx)
    return T


def edge_tests(info, pics, fr, frame_no, film_w=1920.0):
    """(tests, note) for one framing of one clip. A test is one edge of the visible window on one source picture."""
    V = visible(fr['pose'])
    zoom = STAGE_W / max(1e-6, V[2] - V[0])
    fs = float(film_w) / STAGE_W * zoom                       # delivered px per stage px
    d, kind, meta = info['dir'], info['kind'], info['meta']
    if kind in ('still', 'seq'):
        path = os.path.join(d, 'f_%03d.jpg' % (frame_no if kind == 'seq' else 1))
        if not os.path.exists(path):
            return None, 'picture not found: %s' % os.path.basename(path)
        pic = pics.get(path)
        W, H = pic[0].size
        ax, ay = W / STAGE_W, H / STAGE_H
        return _rect_tests(path, pic, V[0] * ax, V[1] * ay, V[2] * ax, V[3] * ay, fs / ax, fs / ay), None
    if fr.get('y') is None:
        return [], 'scroll position unknown'
    y = float(fr['y'])
    doc_path = os.path.join(d, 'page.jpg')
    doc = pics.get(doc_path)
    bw, dh = doc[0].size
    band = meta.get('band') or [0, 0, bw, int(round(bw * STAGE_H / STAGE_W))]
    chrome = sorted(f for f in os.listdir(d) if re.match(r'chrome_\d+\.jpg$', f)) if meta.get('chrome') else []
    if not chrome:
        k = STAGE_W / float(bw)                               # stage px per doc px: the page fills the stage width
        T = _rect_tests(doc_path, doc, V[0] / k, y + V[1] / k, V[2] / k, y + V[3] / k, fs * k, fs * k, 'page')
        if y + V[3] / k > dh + 0.5:                           # the page ends above the bottom of the picture: blank below it
            T = [t for t in T if t['name'] != 'bottom']
        return T, None
    k = STAGE_W / FRAME_W
    bx, by, bwid, bh = [float(v) for v in band[:4]]
    T = []
    sx0, sx1 = max(V[0], bx * k), min(V[2], (bx + bwid) * k)
    if sx1 - sx0 >= 16 * k:
        a, b = sx0 / k - bx, sx1 / k - bx

        def band_edge(name, row, interior):
            if interior:
                T.append({'name': name, 'orient': 'h', 'e': int(round(row)), 'a': int(math.floor(a)), 'b': int(math.ceil(b)),
                          'interior': True, 'scale': fs * k, 'what': 'scroll band', 'key': doc_path, 'pic': doc})
        if V[1] - 0.5 <= by * k < V[3]:
            band_edge('top', y, y > 0.5)
        if V[1] < (by + bh) * k <= V[3] + 0.5:
            band_edge('bottom', y + bh, y + bh < dh - 0.5)
    offs = meta.get('offsets') or [0]
    i = 0
    for j, o in enumerate(offs):
        if float(o) <= y + 40:
            i = j
    cpath = os.path.join(d, 'chrome_%d.jpg' % i)
    if not os.path.exists(cpath):
        return T, 'chrome frame not found: chrome_%d.jpg' % i
    ckey = '%s|%d' % (cpath, int(round(y)))
    if ckey in pics.c:
        comp = pics.c[ckey]
    else:
        fim = pics.get(cpath)[0].copy()
        y0 = int(round(y))
        fim.paste(doc[0].crop((0, y0, int(bwid), min(dh, y0 + int(bh)))), (int(bx), int(by)))
        comp = pics.put(ckey, fim)
    T += _rect_tests(ckey, comp, V[0] / k, V[1] / k, V[2] / k, V[3] / k, fs * k, fs * k, 'screen')
    return T, None


# ---------------------------------------------------------------- the two tests
def _walk(mask, centre, gap):
    """(lo, hi) inclusive: the run of True positions around the one nearest `centre`, bridging gaps of up to `gap`."""
    idx = np.where(mask)[0]
    if not len(idx):
        return None
    k = int(np.argmin(np.abs(idx - centre)))
    lo = hi = k
    while lo > 0 and idx[lo] - idx[lo - 1] <= gap + 1:
        lo -= 1
    while hi < len(idx) - 1 and idx[hi + 1] - idx[hi] <= gap + 1:
        hi += 1
    return int(idx[lo]), int(idx[hi])


def ink_extent(sub, box, orient):
    """(lo, hi) inclusive: where the ink of the text inside `box` really sits, across the edge direction (rows for a
    horizontal edge, columns for a vertical one). None when the box holds no legible ink. A row that is ink almost from
    end to end is a rule or a band, not text; a column that is ink above and below the text is a divider."""
    x, y, w, h = [int(v) for v in box]
    H, W = sub.shape
    m = 3
    x0, x1, y0, y1 = max(0, x - m), min(W, x + w + m), max(0, y - m), min(H, y + h + m)
    if x1 - x0 < 3 or y1 - y0 < 3:
        return None
    reg = sub[y0:y1, x0:x1].astype(np.float32)
    dev = np.abs(reg - float(np.median(reg)))
    peak = float(np.percentile(dev, 98))
    if peak < 24.0:
        return None
    ink = dev > max(16.0, 0.3 * peak)
    rows = ink.sum(axis=1)
    r = _walk((rows >= 2) & (rows <= 0.85 * ink.shape[1]), (y - y0) + h / 2.0, 2)
    if r is None:
        return None
    if orient == 'h':
        return r[0] + y0, r[1] + y0
    cols = ink[r[0]:r[1] + 1].sum(axis=0) >= 1
    above, below = ink[max(0, r[0] - 3):max(0, r[0] - 1)], ink[r[1] + 2:r[1] + 4]
    if len(above) and len(below):
        cols &= ~(above.all(axis=0) & below.all(axis=0))
    c = _walk(cols, (x - x0) + w / 2.0, max(4, int(round(0.6 * (r[1] - r[0] + 1)))))
    if c is None:
        return None
    return c[0] + x0, c[1] + x0


def text_cuts(t, tol, backend, reader, cfg):
    """[(text, px on one side, px on the other)] recognised lines whose ink passes the edge by more than tol px on both
    sides. px are source px; the caller scales them to delivered px."""
    im, gray = t['pic']
    H, W = gray.shape
    P = int(cfg['pad'] if t['orient'] == 'h' else cfg['pad_side'])
    if t['orient'] == 'h':
        box = (max(0, t['a']), max(0, t['e'] - P), min(W, t['b']), min(H, t['e'] + P))
        le = t['e'] - box[1]
    else:
        box = (max(0, t['e'] - P), max(0, t['a']), min(W, t['e'] + P), min(H, t['b']))
        le = t['e'] - box[0]
    if box[2] - box[0] < 12 or box[3] - box[1] < 12:
        return []
    sub = gray[box[1]:box[3], box[0]:box[2]]
    out = []
    for seg in segments(reader(backend, im, box), cfg['min_chars']):
        x, y, w, h = seg['box']
        lo_b, hi_b = (y, y + h) if t['orient'] == 'h' else (x, x + w)
        if w < 0.6 * h or not (lo_b - 4 <= le <= hi_b + 4):  # taller than wide is a rule or a divider, never a line of text
            continue
        ext = ink_extent(sub, seg['box'], t['orient'])
        if ext is None:
            continue
        a_px, b_px = le - ext[0], ext[1] + 1 - le
        if a_px > tol + 1e-6 and b_px > tol + 1e-6:
            out.append((seg['text'], a_px, b_px))
    return out


def strokes(gray, orient, line, a, b, inward, thr=40.0, wmax=14, deep=40):
    """stroke-like ink on one pixel line (a row for a horizontal edge, a column for a vertical one) between a and b:
    [(start, end)] of runs no wider than `wmax` that differ from the local background by more than `thr` and that
    do not carry on for `deep` px away from the edge (`inward` = +1 or -1; a line that does is a divider or a band)."""
    H, W = gray.shape
    n_lines = H if orient == 'h' else W
    if not (0 <= line < n_lines):
        return []
    v = (gray[line, a:b] if orient == 'h' else gray[a:b, line]).astype(np.float32)
    n = len(v)
    if n < 16:
        return []
    win = min(151, n if n % 2 else n - 1)
    bg = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(v, win // 2, mode='edge'), win), axis=1)
    out = []
    for s, e in runs(np.abs(v - bg) > thr):
        if e - s > wmax:
            continue
        c = a + (s + e) // 2
        depth, q = 0, line
        while 0 <= q < n_lines and depth < deep:
            px = float(gray[q, c] if orient == 'h' else gray[c, q])
            if abs(px - float(bg[(s + e) // 2])) <= thr:
                break
            depth += 1; q += inward
        if depth < deep:
            out.append((a + s, a + e))
    return out


def clusters(R, gap, need, span):
    """[(start, end)] groups of at least `need` stroke runs no further than `gap` apart, at least `span` long."""
    out, cur = [], []
    for r in list(R) + [None]:
        if r is None or (cur and r[0] - cur[-1][1] > gap):
            if len(cur) >= need and cur[-1][1] - cur[0][0] >= span:
                out.append((cur[0][0], cur[-1][1]))
            cur = []
        if r is not None:
            cur.append(r)
    return out


def photographic(gray):
    """True for a picture with no ground colour (a photograph, camera footage): the ink test means nothing on it.
    A drawn interface keeps a large share of its pixels on one ground colour; a photograph spreads them over the
    scale. The measure is the share of the picture held by the three neighbouring grey levels that hold the most.
    Measured: 25 photographs gave 3 to 24 %, eleven interface stills and product frames of a film gave 39 to 75 %."""
    g = np.asarray(gray, dtype=np.uint8)[::2, ::2]
    if g.shape[0] < 8 or g.shape[1] < 8:
        return False
    h = np.bincount(g.ravel(), minlength=256).astype(np.float64)
    return float(np.convolve(h, np.ones(3), mode='same').max()) / float(h.sum()) < 0.30


def ink_cut(t, tol, cfg):
    """True when thin strokes run into the edge: across it for an edge with picture on both sides, up to it for an edge
    on the picture's own border. A heuristic, so the caller only warns."""
    gray = t['pic'][1]
    H, W = gray.shape
    n_lines = H if t['orient'] == 'h' else W
    sc = max(0.25, float(t['scale']))
    d = max(1, int(math.ceil(tol)))
    thr = float(cfg['ink'])
    if t['orient'] == 'h':
        wmax, gap, need, span = 14 / sc, 18 / sc, 4, 20 / sc
    else:
        wmax, gap, need, span = 30 / sc, 44 / sc, 3, 30 / sc
    deep = max(8, int(round(40 / sc)))
    e = t['e']
    if t['interior']:
        la, lb, ia, ib = e - 1 - d, e + d, -1, 1
    elif e <= 0:
        la, lb, ia, ib = 0, d, 1, 1
    else:
        la, lb, ia, ib = n_lines - 1, n_lines - 1 - d, -1, -1
    A = clusters(strokes(gray, t['orient'], la, t['a'], t['b'], ia, thr, int(round(wmax)), deep), gap, need, span)
    if not A:
        return False
    B = clusters(strokes(gray, t['orient'], lb, t['a'], t['b'], ib, thr, int(round(wmax)), deep), gap, need, span)
    return any(min(a1, b1) - max(a0, b0) > 0 for a0, a1 in A for b0, b1 in B)


# ---------------------------------------------------------------- the gate
def _cfg(block):
    c = dict(DEFAULTS)
    c.update({k: v for k, v in (block or {}).items()})
    c['tolerance_px'] = float(c['tolerance_px'])
    return c


def _faded(cfg, clip):
    fe = cfg.get('fade_edges') or {}
    out = set()
    for key in (clip, '*'):
        v = fe.get(key)
        if isinstance(v, dict):
            out |= {str(k) for k, on in v.items() if on}
        elif isinstance(v, (list, tuple)):
            out |= {str(k) for k in v}
        elif isinstance(v, str):
            out.add(v)
    return out


def check(ctx, cfg, backend=None, reader=None):
    """{fails, warns, notes, framings, shots, strips, missing} for every footage shot of the film."""
    reader = reader or read_box
    R = {'fails': [], 'warns': [], 'notes': [], 'framings': 0, 'shots': 0, 'strips': 0, 'missing': []}
    curves, note = load_curves(ctx)
    if curves is None:
        R['missing'].append(note)
        return R
    if note:
        R['notes'].append(note)
    tl_shots = {(s['clip'], round(s['t0'], 2)): s for s in footage_shots(ctx)}
    scrolls, asked, over = None, False, False
    pics, strip_cache, seen, faded_used, photo = Pics(), {}, set(), set(), {}
    traced, filmed, staged, hinted = set(), [], [], set()
    soft, unread, tinted = {}, [], set()                       # page fades: edges whose cut lines a fade covers, edges not measured, colour warnings given
    for cv in curves.get('shots') or []:
        if not isinstance(cv, dict):
            continue
        clip = str(cv.get('clip'))
        key = (clip, round(float(cv.get('t0') or 0.0), 2))
        traced.add(key)
        info = clip_info(ctx, clip)
        rel = os.path.relpath(info['dir'], ctx.get('project') or '.').replace('\\', '/')
        if info['kind'] is None:
            R['missing'].append("clip '%s': no picture under %s" % (clip, rel))
            continue
        R['shots'] += 1
        if info['broll']:                                      # camera footage: any frame cuts a sign somewhere
            if clip not in filmed:
                filmed.append(clip)
            continue
        no_scroll = info['kind'] == 'page' and not all('y' in s for s in (cv.get('samples') or [{}])) and not scroll_stops(cv)
        if (no_scroll or 'staged' not in cv) and not asked:    # curves written without a camera policy carry neither
            scrolls, asked = shot_scrolls(ctx), True
        fact = (scrolls or {}).get(key)
        sc = fact if no_scroll else None
        is_staged = bool(cv['staged']) if 'staged' in cv else bool((fact or {}).get('staged'))
        fade = shot_fade(cv) if 'fade' in cv else shot_fade(fact)   # curves written without a camera policy do not carry it
        if info['kind'] != 'page':
            fade = {}                                          # only a page has a band to fade
        for nm in ('top', 'bottom'):                           # a fade far taller than a line covers every cut line, and dims the page with it
            if fade.get(nm, 0.0) > FADE_TALL and (clip, nm, 'tall') not in tinted:
                tinted.add((clip, nm, 'tall'))
                R['warns'].append("'%s': the %s fade is %s px tall (stage px); over %d px it dims the lines under it as well as the one the edge cuts "
                                  "(FOOT.withScroll sets 32)" % (clip, nm, _px(fade[nm]), FADE_TALL))
        if is_staged and clip not in staged:
            staged.append(clip)
        shot = tl_shots.get(key) or {'t0': float(cv.get('t0') or 0.0), 't1': float(cv.get('t1') or 0.0), 'play': None}
        faded = _faded(cfg, clip)
        frs = framings(cv, sc)
        if not frs:
            R['missing'].append("clip '%s' at %.2f s: no camera samples in out/camera_curves.json" % key)
            continue
        for fr in frs:
            R['framings'] += 1
            fno = seq_index(shot.get('play'), info['meta'] or {'frames': info['frames']}, shot['t0'], shot['t1'], fr['t']) if info['kind'] == 'seq' else 1
            try:
                tests, tnote = edge_tests(info, pics, fr, fno, cfg['film_w'])
            except (OSError, ValueError) as e:                 # a picture that does not open, a meta.json value that is no number
                tests, tnote = None, 'the pictures under %s cannot be read (%s)' % (rel, type(e).__name__)
            if tests is None:
                R['missing'].append("clip '%s': %s" % (clip, tnote)); break
            if tnote:
                w = "'%s': %s, page edges not checked" % (clip, tnote)
                if w not in R['warns']:
                    R['warns'].append(w)
            if is_staged:                                      # the window sits on a wallpaper: only the band is known, and a
                V = visible(fr['pose'])                        # staged push fills less of the frame than its scale says, so
                zoom = STAGE_W / max(1e-6, V[2] - V[0])        # the tolerance is counted with the camera at scale 1
                tests = [dict(t, scale=t['scale'] / zoom) for t in tests if t['what'] == 'scroll band']
            for t in tests:
                if t['name'] in faded:
                    faded_used.add('%s %s' % (clip, t['name'])); continue
                f_px, k_st = fade_at(fade, t, fr)              # the shot's own page fade on this edge, as tall as it is drawn here
                if f_px > 0 and (clip, t['name']) not in tinted:
                    gap = ground_gap(t, f_px, k_st, fade.get('bg') or (info['meta'] or {}).get('bg') or '#fff')
                    if gap is not None and gap >= float(cfg['fade_ground']):
                        tinted.add((clip, t['name']))
                        R['warns'].append("'%s' %.2f s: the %s fade is %d grey levels from the page under it (give the clip its ground "
                                          "colour, \"bg\" in clips.json, or the shot fade.bg)" % (clip, fr['t'], t['name'], round(gap)))
                tol = cfg['tolerance_px'] / max(1e-6, t['scale'])
                ck = (t['key'], t['orient'], t['e'], t['a'], t['b'], t['interior'])
                if ck not in strip_cache:
                    cuts, read = [], False
                    if t['interior'] and backend is not None:
                        if R['strips'] < int(cfg['max_strips']):
                            R['strips'] += 1
                            cuts, read = text_cuts(t, tol, backend, reader, cfg), True
                        elif not over:
                            over = True
                            R['warns'].append('more than %d strips to read: the rest were checked by the ink test only (raise edges.max_strips)' % int(cfg['max_strips']))
                    if t['key'] not in photo:
                        photo[t['key']] = photographic(t['pic'][1])
                    # the ink test also runs where the engine read no cut line: an engine must never make the row see less
                    strip_cache[ck] = (cuts, read, (not cuts) and (not photo[t['key']]) and ink_cut(t, tol, cfg))
                cuts, read, ink = strip_cache[ck]
                where = "'%s' %.2f s (%s)" % (clip, fr['t'], fr['why'])
                edge = 'the %s edge%s' % (t['name'], ' of the %s' % t['what'] if t['what'] else '')
                for text, a_px, b_px in cuts:
                    if f_px > 0:                               # a faded edge: the fade must reach the end of what shows of the line
                        shows = (b_px if t['name'] == 'top' else a_px) * k_st
                        if f_px + 1e-6 >= shows:
                            soft['%s %s' % (clip, t['name'])] = soft.get('%s %s' % (clip, t['name']), 0) + 1
                            continue
                        k2 = (clip, t['name'], t['what'], text, 'fade')
                        if k2 in seen:
                            continue
                        seen.add(k2)
                        limited = f_px < float(fade.get(t['name'], 0.0)) - 1e-6     # the page ends before the fade is whole
                        R['fails'].append('%s: %s cuts "%s" and its fade is too short: %s px of the line show inside the band, the fade is %s px tall there%s' % (
                            where, edge, text[:28], _px(shows), _px(f_px),
                            ', as far as the page continues beyond that edge (stage px; park the page further along, or at its very top or end)' if limited
                            else ' (stage px; fade.%s of %d or more covers it)' % (t['name'], int(math.ceil(shows - 1e-6)))))
                        continue
                    k2 = (clip, t['name'], t['what'], text)
                    if k2 in seen:
                        continue
                    seen.add(k2)
                    hint = ''
                    if photo[t['key']] and clip not in hinted:
                        hinted.add(clip)
                        hint = ' (if this clip is camera footage, mark it "broll": true in clips.json)'
                    R['fails'].append('%s: %s cuts "%s" (%s px on one side, %s px on the other)%s' % (
                        where, edge, text[:28], _px(a_px * t['scale']), _px(b_px * t['scale']), hint))
                if ink:
                    if f_px > 0:                               # strokes under a fade and no line read: nothing to hold the fade against
                        if '%s %s' % (clip, t['name']) not in unread:
                            unread.append('%s %s' % (clip, t['name']))
                        continue
                    k2 = (clip, t['name'], t['what'], t['interior'])
                    if k2 in seen:
                        continue
                    seen.add(k2)
                    R['warns'].append('%s: ink runs %s %s%s' % (where, 'across' if t['interior'] else 'into', edge,
                                                                " (the picture's own border: nothing beyond it can be read)" if not t['interior']
                                                                else ' (the text engine read no line there)' if read else ''))
    for key in sorted(tl_shots):                               # a footage shot the camera samples do not cover was not looked at
        if key not in traced:
            R['missing'].append("clip '%s' at %.2f s: no camera samples in out/camera_curves.json" % key)
    if soft:
        R['notes'].append('page fades measured, each as tall as the line it covers: %s' % ', '.join('%s (%d)' % (k, soft[k]) for k in sorted(soft)))
    if unread:
        R['notes'].append('page fades not measured (ink at the edge, no line read there): %s' % ', '.join(unread))
    if faded_used:
        R['notes'].append('declared scroll fades not tested: %s' % ', '.join(sorted(faded_used)))
    if filmed:
        R['notes'].append('camera footage (broll) not tested: %s' % ', '.join(filmed))
    if staged:
        R['notes'].append('staged shots, scroll band only (the camera window is not tested): %s' % ', '.join(staged))
    return R


def _px(v):
    """a pixel count for a message: whole when it is whole, else one decimal (2.4 px past a 2 px tolerance reads right)."""
    return ('%.1f' % v).rstrip('0').rstrip('.')


def _config_error(block):
    """a sentence naming the first value of the qa.json `edges` block that cannot be used, or None."""
    fe = block.get('fade_edges')
    if fe is not None and not isinstance(fe, dict):
        return 'qa.json edges: fade_edges must be an object, {"<clip>": ["top"]} ("*" stands for every clip)'
    for k in ('tolerance_px', 'max_strips', 'pad', 'pad_side', 'ink', 'min_chars', 'film_w', 'fade_ground'):
        v = block.get(k, DEFAULTS[k])
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            return 'qa.json edges: %s must be a number%s, 0 or more' % (k, ' of pixels' if k == 'tolerance_px' else '')
    return None


def run(ctx, backend='auto', reader=None):
    name = GATE_NAMES[0]
    state, block = switch(ctx, 'edges')
    if state == 'absent':
        return [(name, True, 'not configured - skipped (qa.json "edges": {} or film.json product_camera switches it on)')]
    if state == 'off':
        return [(name, True, 'switched off in qa.json ("edges": false)')]
    if not footage_shots(ctx):
        return [(name, True, 'no footage shots in out/timeline.json - nothing to frame')]
    be, note = backend, ''
    bad = _config_error(block)
    if bad:
        return [(name, False, bad)]
    try:
        cfg = _cfg(block)
        if isinstance(backend, str):
            be, note = engine(cfg.get('backend') if backend == 'auto' else backend)
        R = check(ctx, cfg, be, reader)
    except Exception as e:                                   # a broken row is a failed row, never a skipped one
        return [(name, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160]))]
    _report(ctx, R, be)
    if R['missing']:
        return [(name, False, 'configured but an input is missing: %s' % '; '.join(R['missing'])[:330])]
    eng = getattr(be, 'name', None) or 'no text engine'
    warns = list(R['warns'])
    if be is None:
        warns.insert(0, 'no text engine (%s): edges checked by the ink test only' % (note or 'none installed')[:90])
    tail = ('  warn: ' + ' | '.join(warns)[:300]) if warns else ''
    if R['fails']:
        more = ' (+%d more in out/qa/edges_clean.json)' % (len(R['fails']) - 3) if len(R['fails']) > 3 else ''
        return [(name, False, ('; '.join(R['fails'][:3]) + more)[:360] + ' -> ' + HINT)]
    notes = ('; ' + '; '.join(R['notes'])[:240]) if R['notes'] else ''
    return [(name, True, '%d framings of %d footage shots: no line of text crosses an edge (%s, %d strips read)%s%s' % (
        R['framings'], R['shots'], eng, R['strips'], notes, tail))]


def _report(ctx, R, be):
    """out/qa/edges_clean.json: every finding in full, for the person who fixes the framing."""
    try:
        d = os.path.join(ctx.get('project') or '.', 'out', 'qa')
        os.makedirs(d, exist_ok=True)
        doc = {'engine': getattr(be, 'name', None), 'framings': R['framings'], 'shots': R['shots'], 'strips_read': R['strips'],
               'fails': R['fails'], 'warns': R['warns'], 'notes': R['notes'], 'missing': R['missing']}
        with open(os.path.join(d, 'edges_clean.json'), 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write('\n')
    except OSError:
        pass


# ---------------------------------------------------------------- selftest
class _InkEngine(object):
    """a test double for the text engine: it boxes dark marks on a light ground by projection and reads nothing.
    Marks no further than 4 px apart form a word; every row of marks is one line with its words."""
    name, version, upscale = 'ink-stub', '1', 1

    def recognize(self, im):
        g = np.asarray(im.convert('L'))
        ink = g < 128
        out = []
        for y0, y1 in runs(ink.any(axis=1)):
            cols = ink[y0:y1].any(axis=0)
            words, cur = [], None
            for a, b in runs(cols):
                if cur and a - cur[1] <= 4:
                    cur[1] = b
                else:
                    cur = [a, b]; words.append(cur)
            ws = [{'text': 'x' * max(2, (b - a) // 7), 'box': [a, y0, b - a, y1 - y0]} for a, b in words]
            if ws:
                out.append({'text': ' '.join(w['text'] for w in ws), 'box': [ws[0]['box'][0], y0, ws[-1]['box'][0] + ws[-1]['box'][2] - ws[0]['box'][0], y1 - y0],
                            'conf': 1.0, 'words': ws})
        return out


class _one_cache(object):
    """selftest only: inside the block every check() reads its pictures through one cache, so a fixture that many cases
    share is decoded once. The pictures of those cases do not change on disk while the block runs."""

    def __enter__(self):
        global Pics
        self.real, shared = Pics, Pics(keep=24)
        Pics = lambda keep=6: shared
        return shared

    def __exit__(self, *exc):
        global Pics
        Pics = self.real
        return False


LINE_W = 344                                                  # width of one line drawn by _draw_lines with its defaults


def _draw_lines(im, top, pitch, n, x=60, words=(10, 6, 13, 8, 11), space=7, h=16, fill=30, col2=None):
    """text-like lines: a word is a row of 3 px bars every 7 px, `h` px tall, with `space` blank px between words
    (word 1 covers x..x+65, word 2 starts at x+73, word 5 covers x+271..x+343). `col2` adds a second column that
    many px to the right of the line. Returns the top row of every line."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    tops = []

    def word(xx, y, nb):
        for b in range(nb):
            d.rectangle([xx + 7 * b, y, xx + 7 * b + 2, y + h - 1], fill=(fill, fill, fill))
        return xx + 7 * (nb - 1) + 3 + space
    for i in range(n):
        y = top + i * pitch
        xx = x
        for nb in words:
            xx = word(xx, y, nb)
        if col2:
            word(x + LINE_W + col2, y, 12)
        tops.append(y)
    return tops


def selftest():
    import shutil, tempfile
    from PIL import Image, ImageDraw
    tmp = tempfile.mkdtemp(prefix='edge_gate_')
    fails = 0

    def check_(name, cond, detail=''):
        nonlocal fails
        print('  %s %s  %s' % ('PASS' if cond else 'FAIL', name, str(detail)[:230]))
        if not cond:
            fails += 1
    try:
        stub = _InkEngine()
        cfg = _cfg({})
        # ---- units
        S = [{'t': i / 30.0, 's': 1.0, 'cx': 640.0, 'cy': 360.0} for i in range(30)]
        S += [{'t': (30 + i) / 30.0, 's': 1.0 + 0.5 * (i + 1) / 15.0, 'cx': 640.0 + 4 * (i + 1), 'cy': 360.0} for i in range(15)]
        S += [{'t': (45 + i) / 30.0, 's': 1.5, 'cx': 700.0, 'cy': 360.0} for i in range(30)]
        check_('settled(): one move, one settled sample (the last moving one)', settled(S) == [44], settled(S))
        drift = [{'t': i / 30.0, 's': 1.0 + 0.001 * i, 'cx': 640.0, 'cy': 360.0} for i in range(60)]
        check_('settled(): a camera that never rests has no settled sample', settled(drift) == [], settled(drift))
        fr = framings({'samples': S, 'windows': {'scroll': []}})
        check_('framings(): first frame, after the move, last frame deduplicated to two poses',
               [f['why'] for f in fr] == ['first frame', 'after a move'], [(f['why'], round(f['t'], 2)) for f in fr])
        sc = {'y0': 0, 'scroll': [{'t0': 0.5, 'dur': 0.5, 'y': 400}, {'t0': 1.5, 'dur': 0.4, 'y': 880}]}
        check_('scroll_at(): rests on each stop, eased in between',
               scroll_at(sc, 0.2) == 0 and abs(scroll_at(sc, 1.2) - 400) < 1e-6 and abs(scroll_at(sc, 2.4) - 880) < 1e-6 and 0 < scroll_at(sc, 0.7) < 400,
               [round(scroll_at(sc, t), 1) for t in (0.2, 0.7, 1.2, 2.4)])
        fr2 = framings({'samples': S[:30] + [dict(s, s=1.0, cx=640.0) for s in S[30:]], 'windows': {'scroll': []}}, sc)
        check_('framings(): each scroll stop is a framing with its own y', [(f['why'], int(f['y'])) for f in fr2] ==
               [('first frame', 0), ('scroll stop', 400), ('scroll stop', 880)], [(f['why'], f['y']) for f in fr2])
        fr3 = framings({'samples': S[:30] + [dict(s, s=1.0, cx=640.0) for s in S[30:]], 'windows': {'scroll': []},
                        'scrollStops': [{'t': 0.0, 'y': 120}, {'t': 1.0, 'y': 400}, {'t': 1.9, 'y': 880}]})
        check_('framings(): the scroll stops a camera curve carries are used as they are', [(f['why'], int(f['y'])) for f in fr3] ==
               [('first frame', 120), ('scroll stop', 400), ('scroll stop', 880)], [(f['why'], f['y']) for f in fr3])
        v = visible({'s': 2.0, 'cx': 320.0, 'cy': 180.0})
        check_('visible(): a x2 pose shows a quarter of the stage', v == (0.0, 0.0, 640.0, 360.0), v)
        check_('seq_index(): rate, start delay and the held last frame',
               [seq_index({'at': 1.0, 'rate': 2}, {'frames': 40, 'fps': 30}, 0.5, 3.0, t) for t in (0.5, 1.0, 1.5, 2.9)] == [1, 1, 31, 40])
        two = [{'text': 'Order Region', 'box': [10, 5, 300, 14], 'conf': 1.0,
                'words': [{'text': 'Order', 'box': [10, 5, 50, 14]}, {'text': 'Region', 'box': [250, 5, 60, 14]}]},
               {'text': 'late orders 412', 'box': [10, 40, 120, 14], 'conf': 1.0,
                'words': [{'text': 'late', 'box': [10, 40, 30, 14]}, {'text': 'orders', 'box': [45, 40, 45, 14]}, {'text': '412', 'box': [96, 40, 34, 14]}]},
               {'text': '|', 'box': [400, 40, 3, 14], 'conf': 1.0, 'words': None}, {'text': 'faint', 'box': [10, 80, 40, 14], 'conf': 0.2, 'words': None}]
        sg = segments(two)
        check_('segments(): a wide gutter splits a row; words of a sentence stay together; one mark and unsure lines are dropped',
               [s['text'] for s in sg] == ['Order', 'Region', 'late orders 412'], [s['text'] for s in sg])
        # ---- the text test on a stitched page: tolerance and gutters
        page = Image.new('RGB', (1400, 1300), (255, 255, 255))
        tops = _draw_lines(page, 40, 44, 28, col2=60)         # lines x 60..403, a 60 px gutter, a second column from x 464
        os.makedirs(os.path.join(tmp, 'broll', 'pg'))
        page.save(os.path.join(tmp, 'broll', 'pg', 'page.jpg'), quality=95)
        pics = Pics()
        pic = pics.get(os.path.join(tmp, 'broll', 'pg', 'page.jpg'))

        def htest(e):
            return {'name': 'top', 'orient': 'h', 'e': e, 'a': 0, 'b': 1400, 'interior': True, 'scale': 1.0, 'what': '', 'key': 'p', 'pic': pic}
        line = tops[5]
        got = {off: text_cuts(htest(line + off), 2.0, stub, read_box, cfg) for off in (-10, 2, 3, 8, 13, 14, 24)}
        check_('text test: an edge in the gap between two lines is clean', got[-10] == [] and got[24] == [], (got[-10], got[24]))
        check_('text test: 2 px of a line past the edge is within tolerance, 3 px is not',
               got[2] == [] and len(got[3]) == 2 and got[13] and got[14] == [], {k: [(g[1], g[2]) for g in v] for k, v in got.items()})
        check_('text test: both columns of the row are reported, each with its px on the two sides',
               sorted((g[1], g[2]) for g in got[8]) == [(8, 8), (8, 8)], got[8])

        def vtest(e):
            return {'name': 'right', 'orient': 'v', 'e': e, 'a': tops[3] - 10, 'b': tops[9] + 30, 'interior': True, 'scale': 1.0, 'what': '', 'key': 'p', 'pic': pic}
        through, gutter, space = (text_cuts(vtest(e), 2.0, stub, read_box, cfg) for e in (60 + 30, 60 + LINE_W + 30, 60 + 69))
        check_('text test: a vertical edge through a word cuts every line it crosses', len(through) == 7, len(through))
        check_('text test: a vertical edge in the 60 px gutter between two columns is clean', gutter == [], gutter)
        check_('text test: a vertical edge in the space between two words of one line still cuts that line', len(space) == 7, len(space))
        half3, half5 = (text_cuts(htest(line + off), 2.0 / 0.5, stub, read_box, cfg) for off in (3, 5))
        check_('text test: the tolerance is in delivered px (on a picture shown at half size, 2 px is 4 source px)', half3 == [] and len(half5) == 2, (half3, half5))
        # ---- the ink test
        still = Image.new('RGB', (1920, 1080), (250, 250, 250))
        d = ImageDraw.Draw(still)
        d.rectangle([0, 0, 1919, 63], fill=(32, 74, 86))                       # a header band
        d.rectangle([0, 64, 239, 1079], fill=(242, 240, 234))                  # a side rail
        d.line([(900, 64), (900, 1079)], fill=(120, 120, 120), width=2)        # a divider that runs into the bottom border
        _draw_lines(still, 140, 40, 12, x=300)
        clean = still.copy()
        _draw_lines(still, 1070, 40, 1, x=300)                                 # a line the bottom border cuts through
        os.makedirs(os.path.join(tmp, 'broll', 'cut')); os.makedirs(os.path.join(tmp, 'broll', 'ok'))
        still.save(os.path.join(tmp, 'broll', 'cut', 'f_001.jpg'), quality=95)
        clean.save(os.path.join(tmp, 'broll', 'ok', 'f_001.jpg'), quality=95)

        def border(path, name):
            p = pics.get(path)
            T = _rect_tests(path, p, 0, 0, 1920, 1080, 1.0, 1.0)
            return ink_cut([t for t in T if t['name'] == name][0], 2.0, cfg)
        cutp, okp = os.path.join(tmp, 'broll', 'cut', 'f_001.jpg'), os.path.join(tmp, 'broll', 'ok', 'f_001.jpg')
        check_('ink test: a line cut by the bottom border of the picture is seen', border(cutp, 'bottom') is True)
        check_('ink test: a header band, a side rail and a divider on the borders are not ink',
               not any(border(okp, n) for n in ('top', 'bottom', 'left', 'right')) and not border(cutp, 'top') and not border(cutp, 'left'))
        rng = np.random.default_rng(3)
        noise = rng.integers(0, 255, (270, 480), dtype=np.uint8)
        soft = np.asarray(Image.fromarray(rng.integers(40, 200, (27, 48), dtype=np.uint8)).resize((480, 270), Image.BICUBIC))      # smooth, no ground colour
        check_('ink test: a picture with no ground colour is taken for a photograph and left alone; a page and a console screen are not',
               photographic(noise) and photographic(soft) and not photographic(pic[1]) and not photographic(np.asarray(clean.convert('L'))))
        check_('a pixel count in a message is whole when it is whole, else one decimal', [_px(v) for v in (7.0, 2.4, 13.04, 0.96)] == ['7', '2.4', '13', '1'])
        # ---- the whole row on small projects
        os.makedirs(os.path.join(tmp, 'out'))
        json.dump({'kind': 'page', 'frames': 1, 'fps': 30, 'w': 1400, 'h': 1300, 'band': [0, 0, 1400, 788], 'offsets': [0]},
                  open(os.path.join(tmp, 'broll', 'pg', 'meta.json'), 'w'))
        for n in ('cut', 'ok'):
            json.dump({'kind': 'still', 'frames': 1, 'fps': 30, 'w': 1920, 'h': 1080, 'crop': [0, 0, 1920, 1080]}, open(os.path.join(tmp, 'broll', n, 'meta.json'), 'w'))
        vis = 1400 * 720 / 1280.0                                             # doc rows the stage shows: 787.5
        y_good = tops[4] + 28                                                 # top edge 12 px under line 4, bottom edge in a gap too
        y_bad = tops[6] + 3                                                   # top edge 3 px into line 6; the bottom edge still in a gap

        def samples(t0, t1, s=1.0, cx=640.0, cy=360.0, y=None):
            out = []
            for i in range(int(round(t0 * 30)), int(round(t1 * 30)) + 1):
                o = {'t': round(i / 30.0, 4), 's': s, 'cx': cx, 'cy': cy}
                if y is not None:
                    o['y'] = y(i / 30.0) if callable(y) else y
                out.append(o)
            return out

        def project(page_y, still_clip, pose=None):
            pose = pose or {}
            curves = {'fps': 30, 'shots': [
                {'shot': 'pg@1.00', 'clip': 'pg', 'kind': 'page', 't0': 1.0, 't1': 4.0, 'samples': samples(1.0, 4.0, y=page_y), 'windows': {'scroll': [[2.0, 2.6]]}},
                {'shot': 's@4.00', 'clip': still_clip, 'kind': 'still', 't0': 4.0, 't1': 6.0, 'samples': samples(4.0, 6.0, **pose), 'windows': {'scroll': []}}]}
            json.dump(curves, open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w'))
            tl = {'total': 7.0, 'shots': [{'clip': 'pg', 't0': 1.0, 't1': 4.0}, {'clip': still_clip, 't0': 4.0, 't1': 6.0}]}
            return {'project': tmp, 'cfg': {'name': 'film'}, 'qa': {'edges': {}}, 'timeline': tl, 'dur': 7.0}
        assert abs((y_good + vis) - (tops[22] + 16 + 5.5)) < 30, 'fixture geometry'
        good_y = lambda t: 0.0 if t < 2.0 else (y_good if t >= 2.6 else y_good * (t - 2.0) / 0.6)
        bad_y = lambda t: 0.0 if t < 2.0 else (y_bad if t >= 2.6 else y_bad * (t - 2.0) / 0.6)
        bottom_gap = [(yy, (yy + vis - 40) % 44) for yy in (0.0, y_good)]      # where the bottom edge falls inside the 44 px pitch
        check_('fixture: the clean stops put the bottom edge in a gap too', all(r > 18.5 for _, r in bottom_gap), bottom_gap)
        ctx = project(good_y, 'ok')
        r = run(ctx, backend=stub)[0]
        check_('run(): stops between lines and a whole-screen still pass with no warning', r[1] and 'warn:' not in r[2] and '3 framings of 2 footage shots' in r[2], r[2])
        ctx = project(bad_y, 'ok')
        r = run(ctx, backend=stub)[0]
        check_('run(): a scroll stop that cuts a line FAILS and names the clip, the time and the edge',
               (not r[1]) and "'pg' 2.60 s (scroll stop)" in r[2] and 'top edge' in r[2] and 'fade_edges' in r[2], r[2])
        ctx['qa'] = {'edges': {'fade_edges': {'pg': ['top']}}}
        r = run(ctx, backend=stub)[0]
        check_('run(): the same stop passes once its top edge is declared as a scroll fade', r[1] and 'declared scroll fades not tested: pg top' in r[2], r[2])
        r = run(dict(project(bad_y, 'ok'), qa={'edges': {'max_strips': 1}}), backend=stub)[0]
        check_('run(): past the strip budget the rest is checked by the ink test and the row says so', r[1] and 'more than 1 strips to read' in r[2], r[2])
        ctx = project(bad_y, 'ok')
        r = run(ctx, backend=None)[0]
        check_('run(): with no text engine the cut line is a warning, never a failure', r[1] and 'warn: no text engine' in r[2] and "'pg' 2.60 s" in r[2], r[2])
        blind = lambda be, im, box=None: []                                    # an engine that reads nothing (another script, type too small)
        r = run(project(bad_y, 'ok'), backend=stub, reader=blind)[0]
        check_('run(): where the engine reads no line the ink test still warns about the cut (an engine never makes the row see less)',
               r[1] and "warn: 'pg' 2.60 s (scroll stop): ink runs across the top edge of the page (the text engine read no line there)" in r[2], r[2])
        r = run(project(good_y, 'ok'), backend=stub, reader=blind)[0]
        check_('run(): the same engine on clean stops adds no warning', r[1] and 'warn:' not in r[2], r[2])
        ctx = project(good_y, 'cut')
        r = run(ctx, backend=stub)[0]
        check_("run(): text cut by the picture's own border is a warning", r[1] and "warn: 'cut' 4.00 s (first frame): ink runs into the bottom edge" in r[2], r[2])
        # the still's lines cover x 300..643 and y 140..595 (12 lines, 40 px apart). A x4 push to x 140..620, y 130..400:
        # the left edge sits in the side rail, top and bottom between lines, the right edge inside the last word.
        ctx = project(good_y, 'ok', {'s': 4.0, 'cx': 760.0 / 3, 'cy': 530.0 / 3})
        r = run(ctx, backend=stub)[0]
        check_('run(): a pushed-in framing whose right edge runs through the lines FAILS on that edge only',
               (not r[1]) and "'ok' 4.00 s (first frame): the right edge" in r[2] and 'top edge' not in r[2] and 'bottom edge' not in r[2] and 'left edge' not in r[2], r[2])
        # a x1.6 push to x 720..1920, y 405..1080: the left edge in the blank page right of the lines, the top edge between lines
        ctx = project(good_y, 'ok', {'s': 1.6, 'cx': 880.0, 'cy': 495.0})
        r = run(ctx, backend=stub)[0]
        check_('run(): a pushed-in framing whose edges sit in gutters passes', r[1] and 'warn:' not in r[2], r[2])
        # camera footage: the same push that failed above, on a clip clips.json marks as b-roll
        json.dump([{'name': 'ok', 'kind': 'still', 'broll': True}], open(os.path.join(tmp, 'clips.json'), 'w'))
        r = run(project(good_y, 'ok', {'s': 4.0, 'cx': 760.0 / 3, 'cy': 530.0 / 3}), backend=stub)[0]
        os.remove(os.path.join(tmp, 'clips.json'))
        check_('run(): a clip marked broll is camera footage and is not tested; the detail names it', r[1] and 'camera footage (broll) not tested: ok' in r[2], r[2])
        # ---- a page drawn inside its chrome: the scroll band's own top and bottom edge, and a push into the band
        os.makedirs(os.path.join(tmp, 'broll', 'nbk'))
        page.save(os.path.join(tmp, 'broll', 'nbk', 'page.jpg'), quality=95)
        chrome = Image.new('RGB', (1920, 1080), (246, 246, 244))
        cd = ImageDraw.Draw(chrome)
        cd.rectangle([0, 0, 1919, 149], fill=(32, 74, 86))
        cd.rectangle([0, 150, 479, 1079], fill=(236, 234, 228))
        chrome.save(os.path.join(tmp, 'broll', 'nbk', 'chrome_0.jpg'), quality=95)
        json.dump({'kind': 'page', 'frames': 1, 'fps': 30, 'w': 1400, 'h': 1300, 'band': [480, 150, 1400, 788], 'offsets': [0], 'chrome': 1},
                  open(os.path.join(tmp, 'broll', 'nbk', 'meta.json'), 'w'))

        def chrome_project(y, pose=None, **more):
            curves = {'fps': 30, 'shots': [dict({'shot': 'nbk@1.00', 'clip': 'nbk', 'kind': 'page', 't0': 1.0, 't1': 4.0,
                                                 'samples': samples(1.0, 4.0, y=y, **(pose or {})), 'windows': {'scroll': []}}, **more)]}
            json.dump(curves, open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w'))
            return {'project': tmp, 'cfg': {'name': 'film'}, 'qa': {'edges': {}}, 'dur': 7.0, 'timeline': {'total': 7.0, 'shots': [{'clip': 'nbk', 't0': 1.0, 't1': 4.0}]}}
        r = run(chrome_project(float(y_good)), backend=stub)[0]
        check_('run(): a page inside its chrome with the scroll band parked between lines passes', r[1] and 'warn:' not in r[2], r[2])
        r = run(chrome_project(float(y_bad)), backend=stub)[0]
        check_('run(): the scroll band cutting a line FAILS on the band', (not r[1]) and 'the top edge of the scroll band' in r[2] and 'of the screen' not in r[2], r[2])
        r = run(dict(chrome_project(float(y_bad)), qa={'edges': {'fade_edges': {'*': ['top']}}}), backend=stub)[0]
        check_('run(): "*" declares the scroll fade for every clip', r[1] and 'nbk top' in r[2], r[2])
        # frame px: band x 480..1879, y 150..937; at y_good line 8 sits on frame rows 298..313. A x2 push to x 510..1470, y 305..845
        r = run(chrome_project(float(y_good), {'s': 2.0, 'cx': 660.0, 'cy': 1150.0 / 3}), backend=stub)[0]
        check_('run(): a push into the band whose top edge runs through a line FAILS on the screen edge',
               (not r[1]) and 'the top edge of the screen' in r[2] and 'scroll band' not in r[2] and 'bottom edge' not in r[2], r[2])
        # a staged shot is a window on a wallpaper: the pose does not say where the frame edge falls on the recording
        r = run(chrome_project(float(y_good), {'s': 2.0, 'cx': 660.0, 'cy': 1150.0 / 3}, staged=True), backend=stub)[0]
        check_('run(): on a staged shot the camera window is not tested and the detail says so', r[1] and 'staged shots, scroll band only' in r[2] and 'nbk' in r[2], r[2])
        r = run(chrome_project(float(y_bad), staged=True), backend=stub)[0]
        check_('run(): the scroll band of a staged page is still tested', (not r[1]) and 'the top edge of the scroll band' in r[2], r[2])
        # ---- the page fade of a shot (v5.3): measured against the line it has to cover, not trusted
        check_('shot_fade(): px per edge and the colour; an edge with no usable height is left out; anything else is no fade',
               shot_fade({'fade': {'top': 32, 'bottom': 0, 'bg': ' #fff '}}) == {'top': 32.0, 'bg': '#fff'} and shot_fade({'fade': {'top': 24, 'bottom': 16}}) == {'top': 24.0, 'bottom': 16.0}
               and shot_fade({'fade': None}) == {} and shot_fade({'fade': 'soft'}) == {} and shot_fade({'fade': {'top': -5, 'bottom': True}}) == {} and shot_fade({}) == {} and shot_fade(None) == {}
               and shot_fade({'fade': {'top': float('nan')}}) == {} and shot_fade({'fade': 32}) == {})
        check_('_rgb(): hex, rgb() and the two names are read; anything else is not',
               _rgb('#fff') == (255, 255, 255) and _rgb('#1E1e1e') == (30, 30, 30) and _rgb('rgb(12, 26, 40)') == (12, 26, 40) and _rgb('rgba(1,2,3,.5)') == (1, 2, 3)
               and _rgb('white') == (255, 255, 255) and _rgb('var(--paper)') is None and _rgb('') is None and _rgb(None) is None)
        top0 = Image.new('RGB', (1400, 1300), (255, 255, 255))                 # a page whose first line starts 2 px from its top
        _draw_lines(top0, 2, 44, 28)
        dark = Image.new('RGB', (1400, 1300), (30, 30, 30))                    # light type on a dark ground
        _draw_lines(dark, 40, 44, 28, fill=220)
        for n, im in (('top0', top0), ('dark', dark)):
            os.makedirs(os.path.join(tmp, 'broll', n))
            im.save(os.path.join(tmp, 'broll', n, 'page.jpg'), quality=95)
            chrome.save(os.path.join(tmp, 'broll', n, 'chrome_0.jpg'), quality=95)
            json.dump({'kind': 'page', 'frames': 1, 'fps': 30, 'w': 1400, 'h': 1300, 'band': [480, 150, 1400, 788], 'offsets': [0], 'chrome': 1},
                      open(os.path.join(tmp, 'broll', n, 'meta.json'), 'w'))

        def faded(clip, y, fade='-', pose=None, qa=None):
            """a one-shot project: page clip `clip` parked at y, with `fade` on its camera curve ('-' = the curve has no such key)."""
            cv = {'shot': clip + '@1.00', 'clip': clip, 'kind': 'page', 't0': 1.0, 't1': 1.2, 'samples': samples(1.0, 1.2, y=float(y), **(pose or {})), 'windows': {'scroll': []}}
            if fade != '-':
                cv['fade'] = fade
            with open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w') as fh:
                fh.write(json.dumps({'fps': 30, 'shots': [cv]}))
            return {'project': tmp, 'cfg': {'name': 'film'}, 'qa': qa or {'edges': {}}, 'dur': 7.0, 'timeline': {'total': 7.0, 'shots': [{'clip': clip, 't0': 1.0, 't1': 1.2}]}}
        with _one_cache():                                     # these cases read the same few pictures again and again: decode each once
            # nbk at y_bad: the band's top edge is 3 px into line 6, so 13 source px of it (8.67 stage px) show inside the band
            r = run(faded('nbk', y_bad), backend=stub)[0]
            check_('page fade: fixture, a curve with no fade FAILS on the cut line as before', (not r[1]) and 'the top edge of the scroll band cuts' in r[2] and 'px on one side' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 32, 'bottom': 32, 'bg': '#fff'}), backend=stub)[0]
            check_('page fade: a 32 px fade over the cut line passes, with no warning, and the detail says what was measured',
                   r[1] and 'warn:' not in r[2] and 'page fades measured, each as tall as the line it covers: nbk top (2)' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 9}), backend=stub)[0]
            check_('page fade: 9 px reaches the end of the 8.67 px that show, and passes', r[1] and 'nbk top' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 8}), backend=stub)[0]
            check_('page fade: 8 px is shorter than the line, and FAILS with both numbers and the height that would cover it',
                   (not r[1]) and "'nbk' 1.00 s (first frame): the top edge of the scroll band cuts" in r[2] and 'its fade is too short: 8.7 px of the line show inside the band, the fade is 8 px tall there'
                   in r[2] and 'fade.top of 9 or more covers it' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 300, 'bottom': 96}), backend=stub)[0]
            check_('page fade: a fade asked far taller than a line covers the cut line and is a warning: it dims the lines under it; 96 px is not',
                   r[1] and "warn: 'nbk': the top fade is 300 px tall (stage px); over 96 px it dims the lines under it" in r[2] and 'the bottom fade is' not in r[2] and 'nbk top' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'bottom': 32}), backend=stub)[0]
            check_('page fade: a fade on the other edge does not cover this one', (not r[1]) and 'the top edge of the scroll band cuts' in r[2] and 'fade is too short' not in r[2], r[2])
            r = run(faded('nbk', y_bad, 'soft'), backend=stub)[0]
            check_('page fade: a fade that is not an object is no fade, and the cut line FAILS as before', (not r[1]) and 'the top edge of the scroll band cuts' in r[2] and 'px on one side' in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 8}, qa={'edges': {'fade_edges': {'nbk': ['top']}}}), backend=stub)[0]
            check_('page fade: an edge declared in qa.json is still not tested, whatever the shot carries', r[1] and 'declared scroll fades not tested: nbk top' in r[2], r[2])
            # the bottom edge: at y 320 the top edge sits just under line 6 and the bottom edge 12 px into line 24 (8 stage px show)
            y_low = tops[6] + 16
            r = run(faded('nbk', y_low), backend=stub)[0]
            check_('page fade: fixture, the bottom edge of the band cuts a line and the top edge does not', (not r[1]) and 'the bottom edge of the scroll band cuts' in r[2] and 'top edge' not in r[2], r[2])
            r = run(faded('nbk', y_low, {'top': 32, 'bottom': 8}), backend=stub)[0]
            check_('page fade: a bottom fade of 8 px covers the 8 px that show above the bottom edge', r[1] and 'nbk bottom (2)' in r[2], r[2])
            r = run(faded('nbk', y_low, {'top': 32, 'bottom': 7}), backend=stub)[0]
            check_('page fade: 7 px does not, and the finding names the bottom edge', (not r[1]) and 'the bottom edge of the scroll band cuts' in r[2] and 'fade.bottom of 8 or more covers it' in r[2], r[2])
            # the fade is only as tall as the page continues beyond the edge: a page 6 px from its top has a 4 px top fade
            r = run(faded('top0', 10, {'top': 32, 'bottom': 32}), backend=stub)[0]
            check_('page fade: 10 px from its top the page has a 6.7 px fade, enough for the 5.3 px of the first line that show', r[1] and 'top0 top (1)' in r[2], r[2])
            r = run(faded('top0', 6, {'top': 32, 'bottom': 32}), backend=stub)[0]
            check_('page fade: 6 px from its top the fade is 4 px tall whatever the shot asks for, 8 px of the line show, and the row FAILS and says why',
                   (not r[1]) and 'the fade is 4 px tall there, as far as the page continues beyond that edge' in r[2] and 'covers it' not in r[2], r[2])
            tp = pics.get(os.path.join(tmp, 'broll', 'top0', 'page.jpg'))
            fa = fade_at({'top': 32.0, 'bottom': 32.0}, {'name': 'top', 'what': 'scroll band', 'e': 6, 'pic': tp}, {'y': 6.0, 'pose': {}})
            fb = fade_at({'top': 32.0, 'bottom': 32.0}, {'name': 'bottom', 'what': 'scroll band', 'e': 1290, 'pic': tp}, {'y': 502.0, 'pose': {}})
            fc = fade_at({'top': 32.0}, {'name': 'bottom', 'what': 'scroll band', 'e': 900, 'pic': tp}, {'y': 112.0, 'pose': {}})
            fd = fade_at({'top': 32.0}, {'name': 'top', 'what': 'screen', 'e': 300, 'pic': tp}, {'y': 300.0, 'pose': {}})
            check_('fade_at(): the height the lane draws: what the page continues beyond the edge, at most what the shot asks for; none on an edge the shot leaves out, none on a camera edge',
                   abs(fa[0] - 4.0) < 1e-9 and abs(fa[1] - 2 / 3.0) < 1e-9 and abs(fb[0] - 10 * 2 / 3.0) < 1e-9 and fc[0] == 0.0 and fd[0] == 0.0, (fa, fb, fc, fd))
            # a bare page: the fade sits on the band, so it covers the stage edge and not the window of a camera that is pushed in
            r = run(faded('pg', y_bad, {'top': 12, 'bottom': 12}), backend=stub)[0]
            check_('page fade: on a bare page 12 px covers the 11.9 px that show under the top edge', r[1] and 'pg top (2)' in r[2], r[2])
            r = run(faded('pg', y_bad, {'top': 11, 'bottom': 12}), backend=stub)[0]
            check_('page fade: 11 px does not', (not r[1]) and 'the top edge of the page cuts' in r[2] and 'fade.top of 12 or more covers it' in r[2], r[2])
            r = run(faded('pg', tops[10] + 8 - 197, {'top': 32, 'bottom': 32}, {'s': 2.0, 'cx': 640.0, 'cy': 360.0}), backend=stub)[0]
            check_('page fade: with the camera pushed in, its window ends inside the band, where no fade is drawn: the cut line FAILS',
                   (not r[1]) and 'the top edge of the page cuts' in r[2] and 'fade is too short' not in r[2] and 'px on one side' in r[2], r[2])
            # the colour: a white fade over a dark page is a bar, and the row says so
            r = run(faded('dark', y_good, {'top': 32, 'bottom': 32, 'bg': '#fff'}), backend=stub)[0]
            check_('page fade: a white fade on a dark page is a warning on each edge, with the distance in grey levels',
                   r[1] and "warn: 'dark' 1.00 s: the top fade is 225 grey levels from the page under it" in r[2] and 'the bottom fade is 225 grey levels' in r[2], r[2])
            r = run(faded('dark', y_good, {'top': 32, 'bottom': 32, 'bg': '#1e1e1e'}), backend=stub)[0]
            check_('page fade: the same fade in the colour of the page adds no warning', r[1] and 'warn:' not in r[2], r[2])
            dk = pics.get(os.path.join(tmp, 'broll', 'dark', 'page.jpg'))
            edge_t = {'name': 'top', 'what': 'scroll band', 'e': int(y_good), 'a': 0, 'b': 1400, 'pic': dk}
            gaps = [ground_gap(edge_t, 32.0, 2 / 3.0, c) for c in ('#fff', '#1e1e1e', 'rgb(40, 40, 40)', 'var(--paper)')]
            check_('ground_gap(): grey levels between the fade and the page under it; a colour it cannot read is not judged',
                   abs(gaps[0] - 225) < 1.5 and gaps[1] < 1.5 and abs(gaps[2] - 10) < 1.5 and gaps[3] is None, gaps)
            json.dump({'kind': 'page', 'frames': 1, 'fps': 30, 'w': 1400, 'h': 1300, 'band': [480, 150, 1400, 788], 'offsets': [0], 'chrome': 1, 'bg': '#1e1e1e'},
                      open(os.path.join(tmp, 'broll', 'dark', 'meta.json'), 'w'))
            r = run(faded('dark', y_good, {'top': 32, 'bottom': 32}), backend=stub)[0]
            check_("page fade: a fade with no colour of its own takes the clip's ground colour (meta.json bg)", r[1] and 'warn:' not in r[2], r[2])
            r = run(faded('dark', y_good, {'top': 32, 'bg': '#fff'}, qa={'edges': {'fade_ground': 240}}), backend=stub)[0]
            check_('page fade: edges.fade_ground moves the limit', r[1] and 'warn:' not in r[2], r[2])
            r = run(faded('dark', y_good, {'top': 32}, qa={'edges': {'fade_ground': 'far'}}), backend=stub)[0]
            check_('page fade: a fade_ground that is not a number fails with its key', (not r[1]) and 'fade_ground must be a number' in r[2], r[2])
            # where no line is read (no engine, or one that reads nothing there) the fade cannot be held against a line
            r = run(faded('nbk', y_bad, {'top': 32, 'bottom': 32}), backend=None)[0]
            check_('page fade: with no text engine the faded edge is listed as not measured, and the ink warning is not repeated for it',
                   r[1] and 'warn: no text engine' in r[2] and 'page fades not measured (ink at the edge, no line read there): nbk top' in r[2] and 'ink runs across' not in r[2], r[2])
            r = run(faded('nbk', y_bad, {'top': 32, 'bottom': 32}), backend=stub, reader=blind)[0]
            check_('page fade: the same with an engine that reads no line there', r[1] and 'warn:' not in r[2] and 'page fades not measured' in r[2] and 'nbk top' in r[2], r[2])
            r = run(faded('nbk', y_good, {'top': 32, 'bottom': 32, 'bg': '#fff'}), backend=stub)[0]
            check_('page fade: a faded band parked between lines has nothing to measure and says nothing', r[1] and 'warn:' not in r[2] and 'page fades' not in r[2], r[2])
        # ---- backward compatibility and missing inputs
        legacy = dict(project(bad_y, 'ok'), qa={}, cfg={'name': 'film'})
        r = run(legacy, backend=stub)[0]
        check_('run(): a project with no "edges" block and no product_camera is not configured and passes', r[1] and 'not configured - skipped' in r[2], r[2])
        r = run(dict(legacy, cfg={'name': 'film', 'product_camera': 'locked'}), backend=stub)[0]
        check_('run(): film.json product_camera switches the row on', not r[1] and 'scroll stop' in r[2], r[2])
        r = run(dict(legacy, qa={'edges': False}, cfg={'product_camera': 'locked'}), backend=stub)[0]
        check_('run(): "edges": false switches it off', r[1] and 'switched off' in r[2], r[2])
        r = run(dict(legacy, qa={'edges': {'tolerance_px': 'two'}}), backend=stub)[0]
        check_('run(): a tolerance that is not a number fails and says so', (not r[1]) and 'tolerance_px must be a number' in r[2], r[2])
        os.remove(os.path.join(tmp, 'out', 'camera_curves.json'))
        r = run(project_ctx_only(tmp), backend=stub)[0]
        check_('run(): configured but the camera samples are missing FAILS', (not r[1]) and 'camera_curves.json not found' in r[2], r[2])
        ctx = project(good_y, 'gone')
        r = run(ctx, backend=stub)[0]
        check_('run(): configured but a clip has no picture FAILS', (not r[1]) and "clip 'gone'" in r[2], r[2])
        os.makedirs(os.path.join(tmp, 'broll', 'torn'))
        open(os.path.join(tmp, 'broll', 'torn', 'f_001.jpg'), 'wb').write(b'not a picture')
        r = run(project(good_y, 'torn'), backend=stub)[0]
        check_('run(): a picture that does not open FAILS as a missing input and names the folder', (not r[1]) and "clip 'torn': the pictures under broll/torn cannot be read" in r[2], r[2])
        ctx = project(good_y, 'ok')
        ctx['timeline']['shots'].append({'clip': 'ok', 't0': 9.0, 't1': 9.8})
        r = run(ctx, backend=stub)[0]
        check_('run(): a footage shot the camera samples do not cover FAILS (it was not looked at)', (not r[1]) and "clip 'ok' at 9.00 s: no camera samples" in r[2], r[2])
        ctx, cpath = project(good_y, 'ok'), os.path.join(tmp, 'out', 'camera_curves.json')
        cur = json.load(open(cpath))
        cur['shots'][1]['samples'] = []
        json.dump(cur, open(cpath, 'w'))
        r = run(ctx, backend=stub)[0]
        check_('run(): a shot whose samples are empty FAILS too', (not r[1]) and "clip 'ok' at 4.00 s: no camera samples" in r[2], r[2])
        json.dump([1, 2], open(cpath, 'w'))
        r = run(ctx, backend=stub)[0]
        check_('run(): a camera samples file that is not an object FAILS and says so', (not r[1]) and 'camera_curves.json is not an object' in r[2], r[2])
        r = run(dict(project(good_y, 'ok'), qa={'edges': {'fade_edges': ['top']}}), backend=stub)[0]
        check_('run(): fade_edges that is not an object fails and shows the shape', (not r[1]) and 'fade_edges must be an object' in r[2], r[2])
        r = run(dict(project(good_y, 'ok'), qa={'edges': {'max_strips': 'many'}}), backend=stub)[0]
        check_('run(): a strip budget that is not a number fails with its key', (not r[1]) and 'max_strips must be a number' in r[2], r[2])
        r = run({'project': tmp, 'cfg': {}, 'qa': {'edges': {}}, 'timeline': {'shots': []}}, backend=stub)[0]
        check_('run(): a film with no footage shots passes with a note', r[1] and 'no footage shots' in r[2], r[2])
        # ---- a page whose scroll is only in scenes/shots.js (read through node when node is installed)
        lib = os.path.join(tmp, 'scenes', 'lib')
        os.makedirs(lib)
        open(os.path.join(lib, 'grammar.js'), 'w').write('global.G = {};\n')
        open(os.path.join(lib, 'timeline.js'), 'w').write('module.exports = { load: f => ({ P: {}, total: 7 }) };\n')
        open(os.path.join(lib, 'footage.js'), 'w').write('global.FOOT = {};\n')
        open(os.path.join(tmp, 'scenes', 'timing_film_data.js'), 'w').write('module.exports = {};\n')
        open(os.path.join(tmp, 'scenes', 'shots.js'), 'w').write(
            "global.SHOTS = [{ clip: 'pg', t0: 1.0, t1: 4.0, y0: 0, scroll: [{ t0: 2.0, dur: 0.6, y: %d }] }, { clip: 'ok', t0: 4.0, t1: 6.0 }];\n" % y_bad)
        ctx = project(None, 'ok')
        got = shot_scrolls(ctx)
        if got is None:
            print('  SKIP node is not on PATH: the scenes/shots.js reader was not exercised')
            r = run(ctx, backend=stub)[0]
            check_('run(): an unknown scroll position is a warning that the page edges were not checked', r[1] and 'scroll position unknown' in r[2], r[2])
        else:
            check_('shot_scrolls(): y0 and the scroll steps come out of scenes/shots.js', got.get(('pg', 1.0), {}).get('scroll') == [{'t0': 2.0, 'dur': 0.6, 'y': y_bad}], got)
            r = run(ctx, backend=stub)[0]
            check_('run(): samples without y fall back to scenes/shots.js and the cut line still FAILS', (not r[1]) and "'pg' 2.60 s (scroll stop)" in r[2], r[2])
            open(os.path.join(tmp, 'scenes', 'shots.js'), 'w').write(
                "global.SHOTS = [{ clip: 'pg', t0: 1.0, t1: 4.0, y0: 0, scroll: [{ t0: 2.0, dur: 0.6, y: %d }], fade: { top: 32, bottom: 32 } }, { clip: 'ok', t0: 4.0, t1: 6.0 }];\n" % y_bad)
            r = run(project(None, 'ok'), backend=stub)[0]
            check_('run(): samples written without a camera policy carry no page fade; the one scenes/shots.js gives the shot is measured',
                   r[1] and 'page fades measured' in r[2] and 'pg top (2)' in r[2], r[2])
            open(os.path.join(tmp, 'scenes', 'shots.js'), 'w').write(
                "global.SHOTS = [{ clip: 'pg', t0: 1.0, t1: 4.0, y0: 0, scroll: [{ t0: 2.0, dur: 0.6, y: %d }] }, { clip: 'ok', t0: 4.0, t1: 6.0, staged: true }];\n" % y_good)
            r = run(project(None, 'ok', {'s': 4.0, 'cx': 760.0 / 3, 'cy': 530.0 / 3}), backend=stub)[0]
            check_('run(): samples written without a camera policy do not say which shot is staged; scenes/shots.js does',
                   r[1] and 'staged shots, scroll band only (the camera window is not tested): ok' in r[2], r[2])
        shutil.rmtree(os.path.join(tmp, 'scenes'))
        r = run(project(None, 'ok'), backend=stub)[0]
        check_('run(): with no scroll position at all the page edges are reported as not checked', r[1] and 'scroll position unknown, page edges not checked' in r[2], r[2])
        # ---- the real engine, when one is installed
        be, note = engine('auto')
        if be is None:
            print('  SKIP no text engine on this machine (%s): the real-engine reading was not exercised' % note[:70])
        else:
            try:
                from PIL import ImageFont
                font = ImageFont.load_default(size=22)
                real = Image.new('RGB', (1400, 400), (255, 255, 255))
                dr = ImageDraw.Draw(real)
                rows = ['Acme Console orders by region', 'Late orders shipped from the north depot', 'Regions over target this week']
                for i, s in enumerate(rows):
                    dr.text((60, 60 + i * 90), s, fill=(25, 25, 25), font=font)
                rp = os.path.join(tmp, 'real.png'); real.save(rp)
                rpic = pics.get(rp)
                g = rpic[1]
                band = [b for b in runs((g < 128).any(axis=1))]
                mid = (band[1][0] + band[1][1]) // 2
                gapy = (band[1][1] + band[2][0]) // 2
                t_cut = {'name': 'top', 'orient': 'h', 'e': mid, 'a': 0, 'b': 1400, 'interior': True, 'scale': 1.0, 'what': '', 'key': rp, 'pic': rpic}
                c1 = text_cuts(t_cut, 2.0, be, read_box, cfg)
                c2 = text_cuts(dict(t_cut, e=gapy), 2.0, be, read_box, cfg)
                check_('real engine (%s): a line the edge passes through is read and reported with its words' % be.name,
                       len(c1) == 1 and 'orders' in c1[0][0].lower() and c2 == [], (c1, c2))
            except TypeError:
                print('  SKIP this Pillow cannot size its built-in font: the real-engine reading was not exercised')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n%s  (%d failed)' % ('SELFTEST PASS' if not fails else 'SELFTEST FAILED', fails))
    return fails


def project_ctx_only(tmp):
    return {'project': tmp, 'cfg': {'name': 'film'}, 'qa': {'edges': {}}, 'dur': 7.0,
            'timeline': {'total': 7.0, 'shots': [{'clip': 'pg', 't0': 1.0, 't1': 4.0}]}}


def _ctx_from_project(proj, film=None):
    def load(*p):
        try:
            return json.load(open(os.path.join(proj, *p), encoding='utf-8'))
        except (OSError, ValueError):
            return {}
    cfg = load('film.json')
    tl = load('out', 'timeline.json')
    return {'project': proj, 'cfg': cfg, 'qa': load('qa.json'), 'timeline': tl, 'fps': int(cfg.get('fps', 30)), 'name': cfg.get('name', 'film'),
            'film': film or os.path.join(proj, cfg.get('output', 'out/%s.mp4' % cfg.get('name', 'film'))), 'dur': float(tl.get('total') or 0.0),
            'shots_js': os.path.join(proj, 'scenes', 'shots.js')}


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(1 if selftest() else 0)
    if not a or not os.path.isdir(a[0]):
        print(__doc__)
        sys.exit(2)
    if not os.path.exists(os.path.join(a[0], 'out', 'timeline.json')):
        print('no out/timeline.json in %s (node export_timeline.js scenes/timing_<name>_data.js scenes/shots.js writes it)' % a[0])
        sys.exit(2)
    bad = 0
    for name, ok, dd in run(_ctx_from_project(os.path.abspath(a[0]), a[1] if len(a) > 1 else None)):
        print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', dd)); bad += 0 if ok else 1
    sys.exit(1 if bad else 0)
