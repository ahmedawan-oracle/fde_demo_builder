# -*- coding: utf-8 -*-
"""blank_areas.py - where a quiet label may sit: the largest rectangles of a picture that hold no ink for a whole window.

A capability label (lib/overlays.js OVL.plate) belongs on a part of the frame that shows nothing: no text, no rule, no
edge of a panel, for as long as the label is up. This tool reads a film, a recording, a folder of clip frames or one
image, marks every pixel that carries ink in ANY frame of the window, and lists the largest rectangles that stay clear.

    python tools/blank_areas.py <film.mp4 | take.mp4 | broll/<clip> | frame.png> [--t0 S] [--t1 S]
           [--step 0.25] [--fps 30] [--min 240x76] [--top 3] [--margin 8] [--edge 16] [--thr 8]
           [--avoid x,y,w,h ...] [--for "KICKER|One short line" [--style tag]]
           [--id NAME [--pick 1] --write] [--project DIR] [--sheet out/qa/blank/NAME.png] [--json]
    python tools/blank_areas.py --sync [--project DIR]      rewrite scenes/blank_areas_data.js from blank_areas.json
    python tools/blank_areas.py --selftest

What counts as ink. The picture is read in grey at the size the film is delivered (1920 px wide; a smaller input at
its own size). A pixel is ink when its luma differs from the pixel to its right or below it by more than --thr levels
(8 of 255): text, icons, hairlines and the border between two panels are ink; a flat panel, a soft gradient, a drop
shadow and the noise of an encoded film are not. Ink is then grown by --margin (8 stage px), so every rectangle
listed keeps that distance from the nearest ink, and a band of --edge (16 stage px) along the frame border is left
out. The search works on 4 px cells and returns every maximal clear rectangle of at least --min (240 x 76 stage px:
room for a short plate; --for sets it from the copy), largest first, without near-duplicates. The QA row reads the
same pixels with a threshold of 12, so a mark that is just visible here does not fail there.

--avoid x,y,w,h (stage px; may be given more than once) leaves a rectangle out as if it were ink: the caption lane
of a film that burns its captions in, when the input is a clip that does not show them, or another overlay.

The window. --t0 / --t1 are seconds in the input's own time: film seconds for the delivered film or a span render,
recording seconds for a take. A folder of frames (broll/<clip>/f_001.jpg ...) is read at --fps frames per second.
What is read is what is on screen inside the window and nothing outside it: the frame on screen at --t0, one frame
every --step seconds after it, and the frame on screen at --t1 (at most 240). A window that ends at a cut does not
see the next shot. Something that is on screen for less than a step between two frames read can be missed: lower
--step for a busy window. A window that runs past the end of the input is read up to its end and the output says so;
one that starts after the end is an error, and so is a window in film seconds given to a clip folder of several
frames (a folder with one frame, a still, is that frame for any window). A recording at a variable frame rate, one
that holds a still picture as a single long frame, is read as it plays: the frame that is on screen at each time,
looked for up to 10 s before the window. Read the film itself (a render without the plate) whenever the page
scrolls, the shot is staged or the camera moves; a clip frame only matches the frame of the film when the clip
fills it.

Units. --min, --margin and --edge are stage px (the 1280 x 720 space the scene draws in; 1.5 delivered px each).
Rectangles are printed in stage px and in the input's own px. An input that is not 16:9 is not a frame of the film:
its rectangles are in a 1280 px wide copy of it, and the output says so.

--for estimates the size of a plate for that copy (node lib/overlays.js --plate-size) and says which rectangles can
hold it. The browser measures the real box; the estimate is within about 8 percent for Latin text.

--write records one rectangle under --id in <project>/blank_areas.json and writes scenes/blank_areas_data.js
(window.BLANK_AREAS), which the scene loads; OVL.plate({id, anchor: 'auto'}) then sits in that rectangle. --pick N
takes the N-th rectangle listed (an N that is not listed is a usage error). Without --write nothing in the project
is touched. A record that cannot be read leaves both files as they were. The QA row `overlay on blank`
(gates/overlay_gate.py) measures the film's own pixels under every plate afterwards, so a rectangle that no longer
holds is found there.

Exit codes: 0 ok, 1 no clear rectangle of the minimum size, 2 usage, a missing or unreadable input, a window outside
the input, a record that cannot be read, or numpy / ffmpeg missing.
No network. Needs numpy and ffmpeg; Pillow only for --sheet (and to read a folder of frames faster).
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile

try:
    import numpy as np
except ImportError:                                       # the tool exits 2 with a sentence; the gate passes with a note
    np = None

HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)
STAGE = (1280, 720)
READ_W = 1920                                             # the widest copy that is measured: the delivered frame
THR, MARGIN, EDGE, CELL = 8, 8, 16, 4                     # luma levels, stage px, stage px, stage px
MIN_SIZE, TOP, STEP, MAX_FRAMES = (240, 76), 3, 0.25, 240      # stage px: the smallest useful plate is about 240 x 70
VFR_BACK = 10.0                                           # s read before a window of a variable-rate input, to find the frame on screen at its start
IMAGES = ('.png', '.jpg', '.jpeg', '.webp', '.bmp')
RECORD, TWIN = 'blank_areas.json', os.path.join('scenes', 'blank_areas_data.js')
DOC = ('Blank areas measured by tools/blank_areas.py: where a plate may sit, in stage px (1280 x 720). '
       'scenes/blank_areas_data.js is written from this file (python tools/blank_areas.py --sync).')


# ---------------------------------------------------------------- ink
def ink_mask(grey, thr=THR):
    """bool array, True where the picture holds ink: a luma step of more than thr levels to the right or below.
    Both pixels of a step are marked."""
    g = np.asarray(grey).astype(np.int16)
    m = np.zeros(g.shape, dtype=bool)
    if g.shape[1] > 1:
        d = np.abs(g[:, 1:] - g[:, :-1]) > thr
        m[:, 1:] |= d
        m[:, :-1] |= d
    if g.shape[0] > 1:
        d = np.abs(g[1:, :] - g[:-1, :]) > thr
        m[1:, :] |= d
        m[:-1, :] |= d
    return m


def ink_share(grey, thr=THR):
    """Share of the pixels of a picture that are ink (0..1)."""
    m = ink_mask(grey, thr)
    return float(m.mean()) if m.size else 0.0


def grow(mask, r):
    """The mask with every True pixel grown to a square of (2r + 1) px: what lies within r px of ink."""
    r = int(r)
    if r <= 0:
        return mask.copy()
    H, W = mask.shape
    S = np.zeros((H + 1, W + 1), dtype=np.int32)
    S[1:, 1:] = np.cumsum(np.cumsum(mask, axis=0, dtype=np.int32), axis=1)
    ys, xs = np.arange(H), np.arange(W)
    y0, y1 = np.clip(ys - r, 0, H), np.clip(ys + r + 1, 0, H)
    x0, x1 = np.clip(xs - r, 0, W), np.clip(xs + r + 1, 0, W)
    return (S[y1][:, x1] - S[y0][:, x1] - S[y1][:, x0] + S[y0][:, x0]) > 0


def maximal_rects(blank):
    """Every maximal all-True rectangle of a bool grid, as (x, y, w, h) in cells. A rectangle is maximal when it
    cannot grow on any side. One pass per row over a histogram of clear heights."""
    grid = np.asarray(blank, dtype=bool).tolist()
    rows = len(grid)
    cols = len(grid[0]) if rows else 0
    heights, out = [0] * cols, []
    for r in range(rows):
        row = grid[r]
        for c in range(cols):
            heights[c] = heights[c] + 1 if row[c] else 0
        below = None
        if r + 1 < rows:                                  # ink per column prefix of the next row: can a rectangle grow down?
            nxt, acc, below = grid[r + 1], 0, [0]
            for c in range(cols):
                acc += 0 if nxt[c] else 1
                below.append(acc)
        stack = []                                        # (first column, height), heights strictly rising
        for c in range(cols + 1):
            h = heights[c] if c < cols else 0
            start = c
            while stack and stack[-1][1] > h:
                s, hh = stack.pop()
                if below is None or below[c] - below[s] > 0:
                    out.append((s, r - hh + 1, c - s, hh))
                start = s
            if h and (not stack or stack[-1][1] < h):
                stack.append((start, h))
    return out


def pick(rects, min_w, min_h, top=TOP, overlap=0.8):
    """The largest rectangles of at least min_w x min_h, largest first; one that lies for more than `overlap` of its own
    area inside a larger one already picked is a near-duplicate and is left out."""
    cand = sorted((r for r in rects if r[2] >= min_w and r[3] >= min_h), key=lambda r: (-r[2] * r[3], r[1], r[0]))
    out = []
    for r in cand:
        dup = False
        for k in out:
            iw = min(r[0] + r[2], k[0] + k[2]) - max(r[0], k[0])
            ih = min(r[1] + r[3], k[1] + k[3]) - max(r[1], k[1])
            if iw > 0 and ih > 0 and iw * ih > overlap * r[2] * r[3]:
                dup = True
                break
        if not dup:
            out.append(r)
            if len(out) >= top:
                break
    return out


def blank_rects(ink, margin=MARGIN, edge=EDGE, cell=CELL, min_size=MIN_SIZE, top=TOP, avoid=()):
    """[(x, y, w, h)] in the mask's own px: the largest rectangles that keep `margin` px from every ink pixel and `edge`
    px from the border of the picture, and stay out of every rectangle of `avoid`."""
    busy = grow(ink, margin)
    H, W = busy.shape
    for x, y, w, h in avoid:
        busy[max(0, int(math.floor(y))):max(0, int(math.ceil(y + h))), max(0, int(math.floor(x))):max(0, int(math.ceil(x + w)))] = True
    e = int(edge)
    if e > 0:
        busy[:e, :] = True
        busy[H - e:, :] = True
        busy[:, :e] = True
        busy[:, W - e:] = True
    c = max(1, int(cell))
    gh, gw = H // c, W // c
    if gh == 0 or gw == 0:
        return []
    cells = ~busy[:gh * c, :gw * c].reshape(gh, c, gw, c).any(axis=(1, 3))
    got = pick(maximal_rects(cells), int(math.ceil(min_size[0] / float(c))), int(math.ceil(min_size[1] / float(c))), top)
    return [(x * c, y * c, w * c, h * c) for x, y, w, h in got]


# ---------------------------------------------------------------- reading pictures
def _run(cmd, timeout=600):
    return subprocess.run(cmd, capture_output=True, timeout=timeout)


_PROBED = {}


def _rate(v):
    """'30000/1001' or '30' as frames per second, or None."""
    try:
        a, _, b = str(v).partition('/')
        f = float(a) / (float(b) if b else 1.0)
        return f if 1.0 <= f <= 240.0 else None
    except (ValueError, ZeroDivisionError):
        return None


def probe(path):
    """(width, height, duration in s or None, frames per second or None, frame count or None, variable rate) of a video
    or an image, through ffprobe (once per file and state). The duration is the picture's own when the container says
    it, else the file's. Variable rate: the mean frame rate is not the rate the frames are timed on (a screen recording
    that holds a still picture as one long frame); the rate is then the one the frames are timed on, and there is no
    frame count."""
    try:
        st = os.stat(path)
        key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key in _PROBED:
        return _PROBED[key]
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=width,height,avg_frame_rate,r_frame_rate,duration,nb_frames:format=duration', '-of', 'json', path],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
    try:
        d = json.loads(r.stdout or '{}')
        st = (d.get('streams') or [{}])[0]
        w, h = int(st['width']), int(st['height'])
        durs = [float(v) for v in (st.get('duration'), (d.get('format') or {}).get('duration')) if v not in (None, 'N/A')]
        dur = next((v for v in durs if v > 0), None)
        count = int(st['nb_frames']) if str(st.get('nb_frames', '')).isdigit() and int(st['nb_frames']) > 0 else None
    except (ValueError, KeyError, IndexError, TypeError):
        raise RuntimeError('ffprobe could not read %s (%s)' % (path, (r.stderr or '').strip()[:120]))
    if w < 1 or h < 1:
        raise RuntimeError('%s is not a picture or a video that ffprobe can read' % path)
    mean, tick = _rate(st.get('avg_frame_rate')), _rate(st.get('r_frame_rate'))
    vfr = bool(mean and tick and abs(mean - tick) > 0.02 * tick)
    got = w, h, dur, ((min(tick, 120.0) if vfr else mean) or tick), (None if vfr else count), vfr
    if key is not None:
        _PROBED[key] = got
    return got


def _natural(name):
    return [int(p) if p.isdigit() else p.lower() for p in re.split(r'(\d+)', name)]


def _image(path, aw, ah, use_pil=True):
    """One image as a grey array of ah x aw."""
    if use_pil:
        try:
            from PIL import Image
            with Image.open(path) as im:
                return np.asarray(im.convert('L').resize((aw, ah), Image.BOX), dtype=np.uint8)
        except ImportError:
            pass
    r = _run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-vf', 'scale=%d:%d:flags=area,format=gray' % (aw, ah),
              '-frames:v', '1', '-f', 'rawvideo', '-'])
    if r.returncode != 0 or len(r.stdout) < aw * ah:
        raise RuntimeError('ffmpeg could not read %s (%s)' % (path, r.stderr.decode('utf-8', 'replace').strip()[:120]))
    return np.frombuffer(r.stdout[:aw * ah], dtype=np.uint8).reshape(ah, aw)


def source_of(path):
    """What the input is: ('image', path) | ('video', path) | ('frames', [files])."""
    if os.path.isdir(path):
        files = sorted((f for f in os.listdir(path) if f.lower().endswith(IMAGES)), key=_natural)
        seq = [f for f in files if re.match(r'f_\d+\.', f)]            # a clip folder: its frames, not page.jpg or chrome_k.jpg
        files = seq or files
        if not files:
            raise RuntimeError('no image in %s' % path)
        return 'frames', [os.path.join(path, f) for f in files]
    if not os.path.exists(path):
        raise RuntimeError('%s does not exist' % path)
    return ('image', path) if path.lower().endswith(IMAGES) else ('video', path)


def _video(src, start, length, vf, aw, ah, limit):
    """Grey frames ah x aw of a video from `start` s: at most `limit`, read for `length` s when it is given. `start` is
    where ffmpeg seeks to, so the first frame is the first one that begins at or after it."""
    cmd = ['ffmpeg', '-nostdin', '-v', 'error']
    if start > 0:
        cmd += ['-ss', '%.6f' % start]
    if length is not None:
        cmd += ['-t', '%.6f' % length]
    cmd += ['-i', src, '-vf', vf + 'scale=%d:%d:flags=area,format=gray' % (aw, ah), '-frames:v', '%d' % limit, '-f', 'rawvideo', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    size = aw * ah
    try:
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            yield np.frombuffer(buf, dtype=np.uint8).reshape(ah, aw)
    finally:
        p.stdout.close()
        p.wait()


def read_frames(path, t0=None, t1=None, step=STEP, fps=30.0, aw=None, max_frames=MAX_FRAMES, use_pil=True):
    """({'kind', 'size': (w, h), 'analysed': (aw, ah), 't0', 't1', 'note'}, generator of grey frames ah x aw) for the
    window: the frame on screen at t0, one every `step` s after it, and the frame on screen at t1. Nothing outside
    the window is read. aw: the width the frames are read at; by default the input's own width, at most 1920.
    note: a sentence when the window was cut back to the input's end, else ''."""
    kind, src = source_of(path)
    w, h, dur, rate, count, vfr = probe(src[0] if kind == 'frames' else src)
    aw = int(aw) if aw else min(READ_W, w)
    ah = max(2, int(round(h * aw / float(w))))
    info = {'kind': kind, 'size': (w, h), 'analysed': (aw, ah), 'note': ''}
    step = max(1e-3, float(step))
    if t0 is not None and t1 is not None and float(t1) < float(t0):
        raise RuntimeError('--t1 is before --t0')
    if kind == 'image':
        info.update(t0=0.0, t1=0.0)
        return info, (f for f in [_image(src, aw, ah, use_pil)])
    if kind == 'frames':
        if not fps or fps <= 0:
            raise RuntimeError('--fps must be above 0')
        n = len(src)
        i0 = 0 if t0 is None else max(0, int(math.floor(float(t0) * fps + 1e-6)))
        i1 = n - 1 if t1 is None else max(i0, int(math.floor(float(t1) * fps + 1e-6)))
        if n == 1:                                                     # a still: the one frame, whatever the window
            i0 = i1 = 0
        elif i0 > n - 1:
            raise RuntimeError('the window starts at %.2f s, after the end of %s (%d frames, %.2f s at %g frames per second; '
                               'a clip folder is read in its own seconds, not in film seconds)' % (float(t0), path, n, n / fps, fps))
        elif i1 > n - 1:
            i1 = n - 1
            info['note'] = 'the clip ends at %.2f s (%d frames at %g frames per second): the window was read up to there' % (n / fps, n, fps)
        stride = max(1, int(round(step * fps)))
        while (i1 - i0) // stride + 2 > max_frames:
            stride += 1
        idx = list(range(i0, i1 + 1, stride))
        if idx[-1] != i1:
            idx.append(i1)                                             # the last frame of the window is always read
        info.update(t0=i0 / fps, t1=i1 / fps)
        return info, (_image(src[i], aw, ah, use_pil) for i in idx)
    rate = rate or 30.0
    frame = 1.0 / rate
    a = 0.0 if t0 is None else max(0.0, float(t0))
    b = dur if t1 is None else float(t1)
    if b is None:
        raise RuntimeError('%s has no duration: give --t1' % path)
    if dur is not None:
        if a >= dur:
            raise RuntimeError('the window starts at %.2f s, after the end of %s (%.2f s)' % (a, path, dur))
        if b > dur + 0.5 * frame:
            info['note'] = 'the input ends at %.2f s: the window was read up to there' % dur
        b = min(b, dur)
    b = max(a, b)
    info.update(t0=a, t1=b)
    # Frame k is on screen from k / rate to (k + 1) / rate. k0 and k1 are the frames on screen at a and at b. ffmpeg
    # returns the first frame that begins at or after its seek point, so a seek half a frame before frame k lands on k.
    k0, k1 = int(math.floor(a * rate + 1e-6)), int(math.floor(b * rate + 1e-6))
    if count is not None or dur is not None:
        last = max(0, (count if count is not None else int(round(dur * rate))) - 1)      # the last frame of the input
        k0, k1 = min(k0, last), min(k1, last)
    k1 = max(k0, k1)
    stride = max(1, int(round(step * rate)))
    while (k1 - k0) // stride + 2 > max_frames:
        stride += 1
    seek = max(0.0, (k0 - 0.5) * frame)
    n = k1 - k0
    want = n // stride + 1 + (1 if n % stride else 0)                  # every stride-th frame from the first, and the last
    pick = ("select='not(mod(n,%d))+eq(n,%d)',setpts=N/(%.6f*TB)," % (stride, n, rate)) if stride > 1 else ''

    def steady(t, n):
        """The filters that turn a variable-rate input into a steady one from t on, n + 1 frames long, and where to seek.
        ffmpeg starts up to VFR_BACK s before t, repeats each frame until the next one begins (slot j of the steady
        stream is the frame on screen at j / rate) and keeps the slots from t on."""
        back = min(t, VFR_BACK)
        j = int(math.floor(back * rate + 1e-6))
        # trim rounds its times to whole slots: a quarter of a slot before slot j starts at j, three quarters after the last one ends on it
        vf = 'fps=%.6f:round=up,trim=start=%.6f:end=%.6f,setpts=PTS-STARTPTS,' % (rate, max(0.0, (j - 0.25) * frame), (j + n + 0.75) * frame)
        return t - back, vf

    def gen():
        got = 0
        if vfr:
            at, vf = steady(k0 * frame, n)
            main = _video(src, at, None, vf + pick, aw, ah, want)
        else:
            main = _video(src, seek, (k1 + 0.5) * frame - seek, pick, aw, ah, want)
        for f in main:
            got += 1
            yield f
        # Fewer frames than asked for: the input ended before the frame at t1 (a container a little longer than its
        # picture). Its last frame is then read by itself: the one at t1, else the one before it.
        if stride > 1 and n > 0 and got < want:
            for k in (k1, k1 - 1):
                if vfr:
                    at, vf = steady(k * frame, 0)
                    end = list(_video(src, at, None, vf, aw, ah, 1))
                else:
                    end = list(_video(src, max(0.0, (k - 0.5) * frame), None, '', aw, ah, 1))
                if end:
                    got += 1
                    yield end[0]
                    break
        if not got:
            raise RuntimeError('ffmpeg read no frame of %s between %.2f and %.2f s' % (path, a, b))
    return info, gen()


def union_ink(frames, thr=THR):
    """(ink in any frame, frames read, the first frame)."""
    ink, n, first = None, 0, None
    for f in frames:
        m = ink_mask(f, thr)
        ink = m if ink is None else (ink | m)
        if first is None:
            first = np.array(f, copy=True)
        n += 1
    return ink, n, first


# ---------------------------------------------------------------- the search
def find(path, t0=None, t1=None, step=STEP, fps=30.0, thr=THR, margin=MARGIN, edge=EDGE, min_size=MIN_SIZE, top=TOP,
         aw=None, use_pil=True, keep=False, avoid=()):
    """The clear rectangles of an input over a window. -> dict (rects in stage px and in the input's own px).
    avoid: [[x, y, w, h], ...] in stage px, left out as if they were ink."""
    info, frames = read_frames(path, t0, t1, step, fps, aw, MAX_FRAMES, use_pil)
    ink, n, first = union_ink(frames, thr)
    if ink is None:
        raise RuntimeError('no frame was read from %s' % path)
    aw_, ah_ = info['analysed']
    k = STAGE[0] / float(aw_)                             # stage px per analysed px
    px = lambda v: max(0, int(round(v / k)))              # a stage length in analysed px
    got = blank_rects(ink, px(margin), px(edge), max(1, px(CELL)), (min_size[0] / k, min_size[1] / k), top,
                      [[v / k for v in r[:4]] for r in avoid])
    sw = info['size'][0] / float(aw_)                     # the input's own px per analysed px
    rects = []
    for i, (x, y, w, h) in enumerate(got):
        rects.append({'n': i + 1, 'stage': [int(math.ceil(x * k)), int(math.ceil(y * k)), int(math.floor(w * k)), int(math.floor(h * k))],
                      'source': [int(round(x * sw)), int(round(y * sw)), int(round(w * sw)), int(round(h * sw))],
                      'share': round(w * h / float(aw_ * ah_), 4)})
    wide = abs(ah_ * k - STAGE[1]) <= 2
    out = {'input': path, 'kind': info['kind'], 't0': round(info['t0'], 3), 't1': round(info['t1'], 3), 'frames': n,
           'size': list(info['size']), 'analysed': [aw_, ah_], 'full_frame': wide, 'thr': thr, 'margin': margin, 'edge': edge,
           'ink_share': round(float(ink.mean()), 4), 'rects': rects}
    if info.get('note'):
        out['note'] = info['note']
    if keep:
        out['_ink'], out['_first'] = ink, first
    return out


# ---------------------------------------------------------------- the plate's size (lib/overlays.js is the one place that knows it)
def plate_size(copy, style='plate', maxw=None):
    """{'w', 'h', ...} in stage px for "KICKER|line" from `node lib/overlays.js --plate-size`, or None without node or
    the lib."""
    lib = next((p for p in (os.path.join(FILM_DIR, 'lib', 'overlays.js'), os.path.join(FILM_DIR, 'scenes', 'lib', 'overlays.js'))
                if os.path.exists(p)), None)
    if not lib or not shutil.which('node'):
        return None
    kicker, _, text = copy.partition('|')
    if not _:
        kicker, text = '', copy
    spec = {'kicker': kicker.strip(), 'text': text.strip(), 'style': style}
    if maxw:
        spec['maxw'] = maxw
    try:
        r = subprocess.run(['node', lib, '--plate-size', json.dumps(spec)], capture_output=True, text=True, encoding='utf-8', timeout=60)
        d = json.loads(r.stdout)
        return d if isinstance(d, dict) and 'w' in d else None
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


# ---------------------------------------------------------------- the record the scene reads
def load_record(project):
    p = os.path.join(project, RECORD)
    if not os.path.exists(p):
        return {'_doc': DOC, 'stage': list(STAGE), 'areas': {}}
    try:
        with open(p, encoding='utf-8-sig') as f:                       # a byte-order mark from an editor is not an error
            doc = json.load(f)
    except ValueError as e:
        raise RuntimeError('%s is not JSON (%s)' % (RECORD, str(e)[:80]))
    if not isinstance(doc, dict) or not isinstance(doc.get('areas', {}), dict):
        raise RuntimeError('%s is not {"areas": {...}}' % RECORD)
    doc.setdefault('areas', {})
    return doc


def twin_areas(doc):
    """[(id, [x, y, w, h])] the areas the scene twin carries, in the order it lists them. An area with no rectangle of
    four entries is left out (its plate then says that it has none); a rectangle that holds something other than a
    number is an error, with the id."""
    out = []
    for k in sorted(doc.get('areas') or {}, key=lambda s: s.encode('utf-16-be')):       # the order a JavaScript sort gives
        v = doc['areas'][k]
        r = v.get('rect') if isinstance(v, dict) else v
        if not isinstance(r, (list, tuple)) or len(r) < 4:
            continue
        if not all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) for x in r[:4]):
            raise RuntimeError('%s: the rect of area "%s" must hold four numbers' % (RECORD, k))
        out.append((k, [int(math.floor(float(x) + 0.5)) for x in r[:4]]))                # half pixels round up, as Math.round does
    return out


def twin_text(doc):
    """The scene twin, byte for byte what the build step writes from the same record: one line, ids in sorted order."""
    body = ','.join('%s:{"rect":[%s]}' % (json.dumps(k, ensure_ascii=False), ','.join('%d' % x for x in r)) for k, r in twin_areas(doc))
    return '/* generated by tools/blank_areas.py from blank_areas.json -- do not edit */\nwindow.BLANK_AREAS = {' + body + '};\n'


def _write(path, data):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)


def sync(project):
    """Write scenes/blank_areas_data.js from blank_areas.json. -> number of areas written. A record that cannot be
    read raises before the file is touched."""
    doc = load_record(project)
    data = twin_text(doc).encode('utf-8')
    _write(os.path.join(project, TWIN), data)
    return len(twin_areas(doc))


def record(project, name, rect, meta):
    """Set areas[name] in blank_areas.json and rewrite the scene twin. Neither file is touched when the record cannot
    be read. -> number of areas in the twin."""
    doc = load_record(project)
    doc.setdefault('_doc', DOC)
    doc.setdefault('stage', list(STAGE))
    doc['areas'][name] = dict({'rect': [int(v) for v in rect]}, **meta)
    twin = twin_text(doc).encode('utf-8')                              # both texts first: a fault leaves both files alone
    body = (json.dumps(doc, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    _write(os.path.join(project, RECORD), body)
    _write(os.path.join(project, TWIN), twin)
    return len(twin_areas(doc))


def _rel(path, project):
    """The input as the record names it: relative to the project when it lies inside it, else its file name alone."""
    a, p = os.path.abspath(path), os.path.abspath(project)
    try:
        rel = os.path.relpath(a, p)
    except ValueError:                                    # another drive
        rel = '..'
    return os.path.basename(a.rstrip('\\/')) if rel.startswith('..') else rel.replace('\\', '/')


# ---------------------------------------------------------------- a sheet a person can look at
def sheet(path, first, ink, rects, margin=MARGIN):
    """The first frame with the ink (and the margin around it, given in stage px) tinted and the rectangles outlined.
    False without Pillow."""
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError:
        return False
    g = np.asarray(first, dtype=np.float32)
    rgb = np.stack([g, g, g], axis=2)
    near = grow(ink, int(round(margin * ink.shape[1] / float(STAGE[0]))))
    rgb[near] = rgb[near] * 0.55 + np.array([70.0, 110.0, 160.0]) * 0.45
    rgb[ink] = rgb[ink] * 0.35 + np.array([215.0, 70.0, 60.0]) * 0.65
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    k = im.width / float(STAGE[0])
    try:
        font = ImageFont.load_default(max(12, int(round(16 * k))))     # Pillow 10.1 and later take a size
    except TypeError:
        font = ImageFont.load_default()
    for r in rects:
        x, y, w, h = [v * k for v in r['stage']]
        d.rectangle([x, y, x + w - 1, y + h - 1], outline=(40, 160, 90), width=3)
        d.text((x + 10, y + 8), '%d   stage [%d, %d, %d, %d]' % tuple([r['n']] + list(r['stage'])), fill=(20, 110, 60), font=font)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    im.save(path)
    return True


# ---------------------------------------------------------------- CLI
def _rect(s):
    try:
        r = [float(v) for v in str(s).split(',')]
    except ValueError:
        r = []
    if len(r) != 4 or r[2] <= 0 or r[3] <= 0:
        raise argparse.ArgumentTypeError('give a rectangle as x,y,w,h in stage px, for example 256,596,768,124')
    return r


def _size(s):
    m = re.match(r'^\s*(\d+)\s*[xX*]\s*(\d+)\s*$', str(s))
    if not m:
        raise argparse.ArgumentTypeError('give a size as WIDTHxHEIGHT in stage px, for example 240x76')
    return int(m.group(1)), int(m.group(2))


def main(argv=None):
    ap = argparse.ArgumentParser(prog='blank_areas.py', description='The largest rectangles with no ink for a whole window.',
                                 epilog='See the docstring of this file and references/capability-labels.md.')
    ap.add_argument('input', nargs='?', help='a video, an image or a folder of frames')
    ap.add_argument('--t0', type=float)
    ap.add_argument('--t1', type=float)
    ap.add_argument('--step', type=float, default=STEP)
    ap.add_argument('--fps', type=float, default=30.0)
    ap.add_argument('--min', dest='min_size', type=_size, default=None)
    ap.add_argument('--top', type=int, default=TOP)
    ap.add_argument('--margin', type=int, default=MARGIN)
    ap.add_argument('--edge', type=int, default=EDGE)
    ap.add_argument('--thr', type=int, default=THR)
    ap.add_argument('--avoid', type=_rect, action='append', default=[], help='x,y,w,h in stage px: a rectangle to keep out of')
    ap.add_argument('--for', dest='copy', help='"KICKER|One short line": estimate the plate and say where it fits')
    ap.add_argument('--style', default='plate', choices=('plate', 'tag'))
    ap.add_argument('--id', dest='name')
    ap.add_argument('--pick', type=int, default=1)
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--project', default=None)
    ap.add_argument('--sheet')
    ap.add_argument('--json', action='store_true')
    ap.add_argument('--sync', action='store_true')
    ap.add_argument('--selftest', action='store_true')
    try:
        a = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code not in (0, None) else 0
    if a.selftest:
        return selftest()
    if a.margin < 0 or a.edge < 0 or a.thr < 0 or a.pick < 1:
        print('blank_areas: --margin, --edge and --thr cannot be negative, and --pick counts from 1')
        return 2
    project = os.path.abspath(a.project or os.getcwd())
    if a.sync:
        if not os.path.exists(os.path.join(project, RECORD)):
            print('no %s in %s' % (RECORD, project))
            return 2
        try:
            n = sync(project)
            doc = load_record(project)
            left = sorted(set(doc['areas']) - set(k for k, _ in twin_areas(doc)))
        except (RuntimeError, ValueError, OSError) as e:
            print('blank_areas: %s' % e)
            return 2
        print('%d area(s) -> %s' % (n, TWIN.replace('\\', '/')))
        if left:
            print('  left out, no rect of four numbers: %s' % ', '.join(left))
        return 0
    if not a.input:
        ap.print_usage()
        return 2
    if np is None:
        print('blank_areas: numpy is needed to read pixels')
        return 2
    if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
        print('blank_areas: ffmpeg and ffprobe are needed to read the input')
        return 2
    if a.write and not a.name:
        print('blank_areas: --write needs --id NAME (the id of the plate that will use the rectangle)')
        return 2
    if a.write and not os.path.isdir(os.path.join(project, 'scenes')):
        print('blank_areas: no scenes/ folder in %s (run it in the project, or pass --project DIR)' % project)
        return 2
    plate = plate_size(a.copy, a.style) if a.copy else None
    min_size = a.min_size or ((int(math.ceil(plate['w'])) + 4, int(math.ceil(plate['h'])) + 4) if plate else MIN_SIZE)
    try:
        res = find(a.input, a.t0, a.t1, a.step, a.fps, a.thr, a.margin, a.edge, min_size, max(1, a.top), keep=bool(a.sheet), avoid=a.avoid)
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as e:
        print('blank_areas: %s' % e)
        return 2
    ink, first = res.pop('_ink', None), res.pop('_first', None)
    res['min'] = list(min_size)
    if plate:
        res['plate'] = plate
        for r in res['rects']:
            r['fits'] = bool(plate['w'] + 4 <= r['stage'][2] and plate['h'] + 4 <= r['stage'][3])
    elif a.copy:
        res['plate'] = None
    if a.sheet and first is not None:
        res['sheet'] = a.sheet if sheet(a.sheet, first, ink, res['rects'], a.margin) else None
    rec = None
    if a.write and res['rects']:
        if a.pick > len(res['rects']):
            print('blank_areas: --pick %d, but %d rectangle(s) are listed for this window; nothing was recorded' % (a.pick, len(res['rects'])))
            return 2
        r = res['rects'][a.pick - 1]
        meta = {'source': _rel(a.input, project), 't0': res['t0'], 't1': res['t1'], 'frames': res['frames'], 'thr': a.thr, 'margin': a.margin}
        try:
            record(project, a.name, r['stage'], meta)
        except (RuntimeError, ValueError, OSError) as e:
            print('blank_areas: %s' % e)
            return 2
        rec = res['recorded'] = {'id': a.name, 'rect': r['stage'], 'json': RECORD, 'js': TWIN.replace('\\', '/')}
    if a.json:
        print(json.dumps(res, indent=1, ensure_ascii=False))
        return 0 if res['rects'] else 1
    win = ('%.2f-%.2f s, ' % (res['t0'], res['t1'])) if res['kind'] != 'image' else ''
    print('blank areas  %s  %s%d frame(s) at %d x %d; ink is a step over %d levels; %d stage px clear of ink, %d from the frame edge'
          % (a.input, win, res['frames'], res['analysed'][0], res['analysed'][1], a.thr, a.margin, a.edge))
    if res.get('note'):
        print('  ' + res['note'])
    if not res['full_frame']:
        print('  the input is %d x %d, not 16:9: the rectangles are in a 1280 px wide copy of it, not in the frame of the film'
              % (res['size'][0], res['size'][1]))
    if plate:
        print('  plate for "%s": about %d x %d stage px%s (an estimate; the browser measures the real box)'
              % (a.copy, round(plate['w']), round(plate['h']), '' if plate.get('fit', True) else ', its kicker is wider than its maxw'))
    elif a.copy:
        print('  plate size not estimated (node or lib/overlays.js not found)')
    if not res['rects']:
        print('  no clear rectangle of at least %d x %d stage px in this window (%.1f %% of the picture is ink)'
              % (min_size[0], min_size[1], 100 * res['ink_share']))
        return 1
    for r in res['rects']:
        s, q = r['stage'], r['source']
        fits = '' if 'fits' not in r else ('   holds the plate' if r['fits'] else '   too small for the plate')
        print('  %d  stage [%d, %d, %d, %d]   input px [%d, %d, %d, %d]   %.1f %% of the frame%s'
              % (r['n'], s[0], s[1], s[2], s[3], q[0], q[1], q[2], q[3], 100 * r['share'], fits))
    if res.get('sheet'):
        print('  sheet -> %s' % res['sheet'])
    elif a.sheet:
        print('  no sheet: Pillow is not installed')
    if rec:
        print("  recorded '%s' = %s -> %s, %s   (OVL.plate({id: '%s', anchor: 'auto', ...}))" % (rec['id'], rec['rect'], rec['json'], rec['js'], rec['id']))
    elif a.name and not a.write:
        print("  not recorded: add --write to record rectangle %d under '%s'" % (a.pick, a.name))
    return 0


# ---------------------------------------------------------------- selftest
def _screen(toast=False, w=1280, h=720):
    """A drawn product screen (fictional Acme Console): a dark header with a title, a grey side rail with five entries,
    a list of six rows, and nothing below the list. `toast` adds a message box in the empty band."""
    g = np.full((h, w), 246, dtype=np.uint8)
    g[0:56, :] = 38                                                    # header
    g[20:36, 24:200:3] = 225                                           # its title: strokes 1 px wide, 3 px apart
    g[56:h, 0:220] = 222                                               # side rail
    for i in range(5):
        y = 96 + i * 44
        g[y:y + 12, 28:28 + 110 + 12 * i:3] = 90
    for i in range(6):                                                 # list rows: a label, a figure, a hairline under each
        y = 100 + i * 60
        g[y:y + 14, 268:268 + 300 + 20 * i:3] = 60
        g[y:y + 14, 980:1060:3] = 60
        g[y + 36, 260:1240] = 214
    if toast:
        g[600:672, 900:1200] = 252
        g[600, 900:1200] = 200
        g[671, 900:1200] = 200
        g[600:672, 900] = 200
        g[600:672, 1199] = 200
        g[628:642, 924:1150:3] = 70
    return g


def selftest():
    import time
    T0 = time.time()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))
        ok = ok and bool(cond)

    if np is None:
        print('  SKIP  numpy is not installed: nothing was measured')
        print('blank_areas selftest PASS (skipped)')
        return 0

    # ---- ink
    flat = np.full((60, 80), 240, dtype=np.uint8)
    t(not ink_mask(flat).any() and ink_share(flat) == 0.0, 'ink: a flat panel holds none')
    ramp = np.tile(np.linspace(40, 90, 720).astype(np.uint8)[:, None], (1, 64))
    t(not ink_mask(ramp).any(), 'ink: a soft gradient (50 levels over 720 px) holds none')
    line = flat.copy()
    line[30, 10:70] = 205
    faint = flat.copy()
    faint[30, 10:70] = 233
    t(ink_mask(line)[29:32, 10:70].all() and not ink_mask(faint).any(),
      'ink: a rule 35 levels off its panel is ink on both sides of the step; one 7 levels off is not (threshold %d)' % THR)
    t(ink_mask(faint, 6).any() and not ink_mask(line, 40).any(), 'ink: the threshold is an option')
    two = flat.copy()
    two[:, 40:] = 215
    m = ink_mask(two)
    t(m[:, 39:41].all() and int(m.sum()) == 2 * 60, 'ink: the border between two flat panels is a line of ink, the panels are not')
    word = flat.copy()
    word[20:30, 10:40:3] = 60
    t(0.05 < ink_share(word) < 0.5 and ink_share(word, 200) == 0.0, 'ink: a word is ink (%.1f %% of a 80 x 60 crop); a threshold above its contrast reads none' % (100 * ink_share(word)))
    e9, e8, r9, r8 = flat.copy(), flat.copy(), flat.copy(), flat.copy()
    e9[:, 40:], e8[:, 40:], r9[30:, :], r8[30:, :] = 240 - THR - 1, 240 - THR, 240 - THR - 1, 240 - THR
    t(ink_mask(e9).any() and not ink_mask(e8).any() and ink_mask(r9).any() and not ink_mask(r8).any(),
      'ink: a step of %d levels is ink and a step of %d is not, across and down' % (THR + 1, THR))
    g = grow(ink_mask(line), 8)
    t(g[21:40, 2:78].all() and not g[:21, :].any() and not g[40:, :].any() and not g[:, :1].any() and not g[:, 79:].any(),
      'grow: ink grown by 8 px reaches 8 px on every side and no further')
    t(blank_rects(np.zeros((200, 400), dtype=bool)) == [(16, 16, 368, 168)], 'a blank picture is one rectangle, %d px inside every edge' % EDGE)

    # ---- maximal rectangles
    B = np.ones((4, 6), dtype=bool)
    B[1, 2] = False
    want = {(0, 0, 6, 1), (0, 2, 6, 2), (0, 0, 2, 4), (3, 0, 3, 4)}
    t(set(maximal_rects(B)) == want, 'maximal rectangles: one blocked cell in a 6 x 4 grid leaves the four around it (%s)' % sorted(maximal_rects(B)))
    t(maximal_rects(np.zeros((3, 3), dtype=bool)) == [] and maximal_rects(np.ones((2, 5), dtype=bool)) == [(0, 0, 5, 2)],
      'maximal rectangles: a full grid has none, a clear grid is one rectangle')
    L = np.ones((6, 6), dtype=bool)
    L[0:3, 3:6] = False
    t(set(maximal_rects(L)) == {(0, 0, 3, 6), (0, 3, 6, 3)}, 'maximal rectangles: an L-shaped clear area is its two arms')
    rs = [(0, 0, 100, 50), (2, 2, 96, 46), (0, 60, 40, 40), (200, 0, 20, 300)]
    t(pick(rs, 30, 30, 5) == [(0, 0, 100, 50), (0, 60, 40, 40)] and pick(rs, 10, 10, 1) == [(200, 0, 20, 300)],
      'pick: largest first, a near-duplicate inside a larger one is left out, a rectangle under the minimum is not listed')

    # ---- a drawn screen
    S0, S1 = _screen(False), _screen(True)
    ink0 = ink_mask(S0)
    R = blank_rects(ink0)
    busy = grow(ink0, MARGIN)
    inner = (260, 500, 900, 180)                                       # the empty band under the list, right of the rail
    covers = lambda r, q: r[0] <= q[0] and r[1] <= q[1] and r[0] + r[2] >= q[0] + q[2] and r[1] + r[3] >= q[1] + q[3]
    t(bool(R) and covers(R[0], inner), 'screen: the largest clear rectangle is the empty band under the list (%s)' % (R[:1],))
    t(all(not busy[y:y + h, x:x + w].any() for x, y, w, h in R), 'screen: every rectangle keeps %d px from the nearest ink' % MARGIN)
    t(all(x >= EDGE and y >= EDGE and x + w <= 1280 - EDGE and y + h <= 720 - EDGE for x, y, w, h in R), 'screen: every rectangle keeps %d px from the frame edge' % EDGE)
    t(R[0][0] >= 220 + MARGIN and R[0][1] >= 436 + MARGIN, 'screen: it starts right of the rail and under the last hairline (x %d, y %d)' % (R[0][0], R[0][1]))
    t(not any(covers(r, (300, 110, 200, 40)) for r in blank_rects(ink0, top=20)), 'screen: no rectangle lies over the list')
    Rt = blank_rects(ink_mask(S1))
    toast = (900, 600, 300, 72)
    hit = lambda r, q: min(r[0] + r[2], q[0] + q[2]) > max(r[0], q[0]) and min(r[1] + r[3], q[1] + q[3]) > max(r[1], q[1])
    t(not any(hit(r, toast) for r in Rt) and any(r[2] >= 400 for r in Rt), 'screen with a message box in the band: no rectangle touches it, the rest of the band is still offered (%s)' % (Rt[:2],))
    U = S0.copy()
    U[40:680, 240:1260] = np.random.RandomState(7).randint(0, 255, (640, 1020)).astype(np.uint8)
    t(blank_rects(ink_mask(U)) == [], 'a screen with no clear area of %d x %d lists nothing' % MIN_SIZE)
    t(blank_rects(ink0, margin=0, edge=0, min_size=(1000, 200))[0][3] > R[0][3], 'margin and edge are options: without them the band is taller')
    lane = (256, 596, 768, 124)
    Ra = blank_rects(ink0, avoid=[lane])
    t(bool(Ra) and not any(hit(r, lane) for r in Ra) and hit(R[0], lane), 'avoid: a rectangle to keep out of (a caption lane) counts as ink (%s)' % (Ra[:2],))

    tmp = tempfile.mkdtemp(prefix='blank_areas_')
    try:
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            print('  SKIP  ffmpeg or ffprobe is not on the PATH: the reading of films, images and folders did not run')
        else:
            # ---- the window: a film of 3 s at 10 fps whose message box appears at 1.5 s
            film = os.path.join(tmp, 'film.mp4')
            p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1280x720', '-r', '10', '-i', '-',
                                  '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '16', '-pix_fmt', 'yuv420p', film], stdin=subprocess.PIPE)
            for k in range(30):
                p.stdin.write((S1 if k >= 15 else S0).tobytes())
            p.stdin.close()
            p.wait()
            a = find(film, 0.0, 1.2, step=0.2, keep=True)
            b = find(film, 0.0, 2.8, step=0.2)
            t(a['frames'] >= 6 and a['full_frame'] and a['size'] == [1280, 720] and covers(a['rects'][0]['stage'], inner),
              'film, 0-1.2 s (before the box appears): the band is clear (%d frames, %s)' % (a['frames'], a['rects'][0]['stage']))
            t(not any(hit(r['stage'], toast) for r in b['rects']) and b['ink_share'] > a['ink_share'],
              'film, 0-2.8 s: the box is ink for part of the window, so no rectangle touches it (%s)' % [r['stage'] for r in b['rects']][:2])
            noisy = float(ink_mask(a['_first'])[500:690, 260:1160].mean())
            t(noisy == 0.0, 'film: H.264 at crf 16 adds no ink to the empty band (%.4f)' % noisy)
            # ---- the window is read exactly: the frames on screen from --t0 to --t1, both ends, nothing outside
            c1, c2 = find(film, 0.0, 1.45, step=0.4), find(film, 1.4, 1.4)
            t(covers(c1['rects'][0]['stage'], inner) and c1['frames'] == 5 and covers(c2['rects'][0]['stage'], inner) and c2['frames'] == 1,
              'film: a window that ends at 1.45 s, or is the instant 1.4 s, does not see the box that comes up at 1.5 s (%d frames, %s)' % (c1['frames'], c1['rects'][0]['stage']))
            c3, c4 = find(film, 1.5, 1.5), find(film, 0.0, 1.5, step=0.4)
            t(c3['frames'] == 1 and c4['frames'] == 5 and not any(hit(r['stage'], toast) for r in c3['rects'] + c4['rects']),
              'film: the frame on screen at --t0 and the one at --t1 are read, whatever the step (the box is up from 1.5 s; %d frames at a step of 0.4 s)' % c4['frames'])
            c5 = find(film, 2.6, 9.0, step=0.1)
            try:
                find(film, 5.0, 6.0)
                late = ''
            except RuntimeError as e:
                late = str(e)
            t(c5['t1'] == 3.0 and 'ends at 3.00 s' in c5.get('note', '') and c5['frames'] >= 2 and 'after the end' in late,
              'film: a window that runs past the end is read up to the end and says so; one that starts after the end is an error')
            # ---- a variable-rate recording: the clear screen is one long frame from 0.63 s to 2.33 s, then the box comes up
            take = os.path.join(tmp, 'take.mp4')
            p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1280x720', '-r', '30', '-i', '-',
                                  '-vf', "setpts='if(gte(N,20),PTS+50/30/TB,PTS)'", '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '16', '-pix_fmt', 'yuv420p', take],
                                 stdin=subprocess.PIPE)
            for k in range(26):
                p.stdin.write((S1 if k >= 20 else S0).tobytes())
            p.stdin.close()
            p.wait()
            if not probe(take)[5]:
                print('  SKIP  this ffmpeg wrote the test recording at a steady rate: the variable-rate reading did not run')
            else:
                v1, v2 = find(take, 1.0, 1.5, step=0.5), find(take, 1.0, 2.4, step=0.7)
                t(covers(v1['rects'][0]['stage'], inner) and v1['frames'] == 2 and not any(hit(r['stage'], toast) for r in v2['rects']),
                  'a variable-rate recording: inside a still stretch the long frame that is on screen is read, not the next one; the box that follows it is seen once the window reaches it')
            # ---- an image, with and without Pillow, and a folder of clip frames
            png = os.path.join(tmp, 'frame.png')
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1280x720', '-i', '-', '-frames:v', '1', png],
                               input=S0.tobytes(), capture_output=True)
            i1, i2 = find(png), find(png, use_pil=False)
            t(r.returncode == 0 and i1['kind'] == 'image' and i1['frames'] == 1 and i1['rects'][0]['stage'] == list(R[0]) and i2['rects'][0]['stage'] == list(R[0]),
              'image: one frame, the same rectangle as the array, read with Pillow and with ffmpeg alone (%s)' % i1['rects'][0]['stage'])
            clip = os.path.join(tmp, 'broll', 'answer')
            os.makedirs(clip)
            p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1280x720', '-r', '30', '-i', '-',
                                  '-q:v', '2', os.path.join(clip, 'f_%03d.jpg')], stdin=subprocess.PIPE)
            for k in range(12):
                p.stdin.write((S1 if k >= 6 else S0).tobytes())
            p.stdin.close()
            p.wait()
            open(os.path.join(clip, 'page.jpg'), 'wb').write(open(os.path.join(clip, 'f_001.jpg'), 'rb').read())
            fa, fb = find(clip, 0.0, 0.1, fps=30.0), find(clip, fps=30.0)
            t(fa['kind'] == 'frames' and fa['frames'] <= 5 and covers(fa['rects'][0]['stage'], inner) and not any(hit(r['stage'], toast) for r in fb['rects']),
              'clip folder: f_NNN.jpg at --fps; the first 0.1 s is clear, the whole clip is not (%d and %d frames; page.jpg is not a frame)' % (fa['frames'], fb['frames']))
            still = os.path.join(tmp, 'broll', 'still')
            os.makedirs(still)
            shutil.copy(os.path.join(clip, 'f_001.jpg'), os.path.join(still, 'f_001.jpg'))
            fails = []
            for args, kw in (((clip, 21.4, 26.4), {}), ((clip, 0.3, 0.1), {}), ((clip,), {'fps': 0.0})):
                try:
                    find(*args, **kw)
                    fails.append('')
                except RuntimeError as e:
                    fails.append(str(e))
            fc = find(clip, 0.2, 9.0)
            t(find(still, 21.4, 26.4)['frames'] == 1 and 'after the end' in fails[0] and 'before --t0' in fails[1] and '--fps' in fails[2] and 'clip ends at 0.40 s' in fc.get('note', ''),
              'clip folder: a still is its one frame for any window; a window in film seconds on a clip of several frames, a --t1 before --t0 and --fps 0 are errors; a window past the end says so')
            half = os.path.join(tmp, 'half.png')
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', png, '-vf', 'scale=1920:1080:flags=neighbor', half], capture_output=True)
            hres = find(half)
            hs = hres['rects'][0]
            t(hres['size'] == [1920, 1080] and hs['source'] == [int(round(v * 1.5)) for v in hs['stage']] and covers(hs['stage'], inner),
              'a 1920 x 1080 input is measured at stage size and reported in both spaces (stage %s, input %s)' % (hs['stage'], hs['source']))
            tall = os.path.join(tmp, 'tall.png')
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1280x2000', '-i', '-', '-frames:v', '1', tall],
                           input=np.full((2000, 1280), 250, dtype=np.uint8).tobytes(), capture_output=True)
            t(find(tall)['full_frame'] is False, 'an input that is not 16:9 is flagged: its rectangles are not in the frame of the film')

            # ---- the command line and the record
            proj = os.path.join(tmp, 'proj')
            os.makedirs(os.path.join(proj, 'scenes'))
            import contextlib, io

            def cli(*argv):
                buf = io.StringIO()
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                    code = main(list(argv))
                return code, buf.getvalue()
            W1 = (film, '--t0', '0', '--t1', '1.2', '--step', '0.4')
            sh = os.path.join(tmp, 'sheet', 'band.png')
            code, out = cli(*W1, '--id', 'cap-governed', '--project', proj, '--sheet', sh, '--for', 'GOVERNED DATA|One answer from the notebook the team trusts')
            t(code == 0 and 'not recorded' in out and not os.path.exists(os.path.join(proj, RECORD)) and not os.path.exists(os.path.join(proj, TWIN)), 'cli: without --write nothing is written to the project')
            if 'plate size not estimated' in out:
                print('  SKIP  node or lib/overlays.js not found: the plate estimate did not run')
            else:
                t('plate for "GOVERNED DATA|' in out and 'holds the plate' in out, 'cli --for: the plate is sized by lib/overlays.js and the band holds it')
            try:
                import PIL                                             # noqa: F401
                t(os.path.exists(sh) and 'sheet ->' in out, 'cli --sheet: a picture of the frame with the ink tinted and the rectangles outlined')
            except ImportError:
                t('no sheet' in out, 'cli --sheet: without Pillow the tool says so and still lists the rectangles')
            code, out = cli(*W1, '--id', 'cap-governed', '--write', '--project', proj)
            doc = json.load(open(os.path.join(proj, RECORD), encoding='utf-8'))
            twin = open(os.path.join(proj, TWIN), encoding='utf-8').read()
            rec = doc['areas']['cap-governed']
            t(code == 0 and rec['rect'] == a['rects'][0]['stage'] and rec['t0'] == 0.0 and rec['t1'] == 1.2 and rec['source'] == 'film.mp4' and ':' not in rec['source'],
              'cli --write: the rectangle, its window and the file name of an input outside the project are recorded (%s)' % rec)
            t(twin == '/* generated by tools/blank_areas.py from blank_areas.json -- do not edit */\nwindow.BLANK_AREAS = {"cap-governed":{"rect":%s}};\n' % json.dumps(rec['rect'], separators=(',', ':')),
              'cli --write: scenes/blank_areas_data.js carries window.BLANK_AREAS for the scene, on one line')
            first_json, first_twin = open(os.path.join(proj, RECORD), 'rb').read(), open(os.path.join(proj, TWIN), 'rb').read()
            record(proj, 'cap-governed', rec['rect'], dict((k, rec[k]) for k in ('source', 't0', 't1', 'frames', 'thr', 'margin')))
            t(open(os.path.join(proj, RECORD), 'rb').read() == first_json and open(os.path.join(proj, TWIN), 'rb').read() == first_twin and b'\r' not in first_json,
              'recording the same rectangle again gives both files byte for byte (no date, no machine path)')
            code, out = cli(film, '--t0', '2.0', '--t1', '2.8', '--step', '0.4', '--id', 'tag-data', '--pick', '2', '--write', '--project', proj, '--json')
            js, doc = json.loads(out), json.load(open(os.path.join(proj, RECORD), encoding='utf-8'))
            t(code == 0 and sorted(doc['areas']) == ['cap-governed', 'tag-data'] and len(js['rects']) >= 2 and doc['areas']['tag-data']['rect'] == js['rects'][1]['stage'] == js['recorded']['rect']
              and '_ink' not in js and not any(hit(r['stage'], toast) for r in js['rects']),
              'cli --t0 2.0 --pick 2 --write --json: the window is read from --t0 (the box is up), and the second rectangle is recorded beside the first')
            os.remove(os.path.join(proj, TWIN))
            code, out = cli('--sync', '--project', proj)
            t(code == 0 and '2 area(s)' in out and 'tag-data' in open(os.path.join(proj, TWIN), encoding='utf-8').read(), 'cli --sync: the scene twin is rewritten from blank_areas.json')
            code, out = cli(*W1, '--min', '1100x600')
            t(code == 1 and 'no clear rectangle of at least 1100 x 600' in out, 'cli: exit 1 when no rectangle of the minimum size is clear')
            t(cli()[0] == 2 and cli(os.path.join(tmp, 'nothing.mp4'))[0] == 2 and cli(film, '--write')[0] == 2 and cli(film, '--id', 'x', '--write', '--project', tmp)[0] == 2
              and cli('--sync', '--project', tmp)[0] == 2 and cli(film, '--min', 'wide')[0] == 2 and cli(film, '--avoid', '1,2,3')[0] == 2,
              'cli: exit 2 on no input, a missing file, --write without --id, a project with no scenes/, --sync with no record, a size that is not WxH, a rectangle that is not x,y,w,h')
            code, out = cli(*W1, '--avoid', '256,596,768,124', '--avoid', '900,460,200,60', '--json')
            t(code == 0 and not any(hit(r['stage'], lane) or hit(r['stage'], (900, 460, 200, 60)) for r in json.loads(out)['rects']), 'cli --avoid: no rectangle enters a rectangle that was named')
            # ---- the record again: a rectangle that is not listed, an editor's byte-order mark, a record that cannot be read
            rec_p, twin_p = os.path.join(proj, RECORD), os.path.join(proj, TWIN)
            code, out = cli(*W1, '--id', 'cap-x', '--pick', '9', '--write', '--project', proj)
            t(code == 2 and '--pick 9' in out and 'cap-x' not in json.load(open(rec_p, encoding='utf-8'))['areas'] and cli(*W1, '--pick', '0')[0] == 2 and cli(*W1, '--margin', '-1')[0] == 2,
              'cli --pick 9: a rectangle that is not listed is not recorded (exit 2); --pick 0 and a negative --margin are usage errors')
            with open(rec_p, 'w', encoding='utf-8-sig', newline='\r\n') as fh:
                fh.write(json.dumps({'areas': {'cap-governed': {'rect': [232.5, 448, 1032, 256]}, '10': [1, 2, 3, 4], '9': {'rect': [5, 6, 7, 8]}, 'memo': 'no rect'}}, indent=1))
            code, out = cli('--sync', '--project', proj)
            twin = open(twin_p, encoding='utf-8').read()
            t(code == 0 and '3 area(s)' in out and 'left out' in out and 'memo' in out
              and twin.endswith('window.BLANK_AREAS = {"10":{"rect":[1,2,3,4]},"9":{"rect":[5,6,7,8]},"cap-governed":{"rect":[233,448,1032,256]}};\n'),
              'cli --sync: a record saved with a byte-order mark and CRLF is read; ids in sorted order, half a pixel rounds up, an area with no rect is left out and named')
            with open(rec_p, 'w', encoding='utf-8') as fh:
                fh.write('{"areas": {"a": {"rect": [1, 2, 3, null]}}}')
            before = open(rec_p, 'rb').read(), open(twin_p, 'rb').read()
            (code, out), (code2, out2) = cli('--sync', '--project', proj), cli(*W1, '--id', 'cap-z', '--write', '--project', proj)
            t(code == 2 and code2 == 2 and 'four numbers' in out and 'four numbers' in out2 and (open(rec_p, 'rb').read(), open(twin_p, 'rb').read()) == before,
              'a record that cannot be read: exit 2 with the id, and both files stay as they were')
            bad = os.path.join(tmp, 'not a picture.png')
            with open(bad, 'w') as fh:
                fh.write('this is not a picture')
            t(cli(bad)[0] == 2 and cli(clip, '--fps', '0')[0] == 2 and cli(film, '--t0', '9')[0] == 2, 'cli: exit 2 on a file that is not a picture, on --fps 0 and on a window after the end')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    t(not os.path.exists(tmp), 'the temporary folder is removed')
    print('blank_areas selftest %s (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - T0))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
