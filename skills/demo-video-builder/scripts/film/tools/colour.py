# -*- coding: utf-8 -*-
"""colour.py - the delivery colour policy, and the filters and encoder arguments that keep it (v5.3, delivery area).

    python tools/colour.py probe <video> [<video> ...] [--json]      the four colour fields of each file against the policy
    python tools/colour.py args <jpeg|rgb|video> [--w W --h H] [--src FILE] [--extra OPT] [--json]
                                                                      the filter chain and encoder arguments for one encode
    python tools/colour.py head <jpeg|rgb|video> [--src FILE]  |  scale <W> <H> [--extra OPT]  |  finish  |  enc
                                                                      one piece on one line, for a shell script or a Node script
    python tools/colour.py twin                                       the line render_frames.js carries (its copy of this policy)
    python tools/colour.py chart <out.ppm> [--w 640 --h 360]          the synthetic chart (12 saturated patches, 4 neutrals)
    python tools/colour.py roundtrip [--keep DIR] [--json]            the chart through every encoder setting, decoded twice
    python tools/colour.py leadin <film> <master.wav>                 the first 100 ms of the delivered sound against the master
    python tools/colour.py --selftest
    exit 0 ok · 1 findings · 2 usage

THE POLICY (one, for every film; no per-shot or per-preset override). A delivered picture is coded with the BT.709 matrix,
tagged with BT.709 matrix, primaries and transfer, limited range, 8-bit 4:2:0:  bt709 / bt709 / bt709 / tv / yuv420p.
This file is the one place that says so. An encode asks it for two things and adds nothing of its own:

    import colour as COL                                   (put tools/ first on sys.path on the line above, or load this file by its path)
    vf   = COL.vf('jpeg', 1920, 1080)                      the filter chain, given what the input is
    args = ['-c:v', 'libx264', '-crf', '17'] + COL.enc()   the encoder's colour arguments and its thread count

  what the input is        what head() does to it
  'jpeg'   screenshots piped as JPEG: full-range BT.601 data (4:2:0 or 4:4:4). The `colorspace` filter changes matrix and
           range sample by sample and leaves the chroma grid alone.
  'rgb'    PNG frames or raw RGB: one scaler call, RGB to BT.709 limited 4:2:0.
  'video'  an already coded file (src= or tags=): nothing when it is on the policy; a matrix or range change when its tags
           say otherwise; the RGB path for an RGB file. An untagged stream is read the way ffmpeg reads it (BT.601,
           limited); pass tags={'matrix': 'bt709', ...} when you know better. BT.2020, PQ and HLG are refused here:
           that is a tone-mapping job (tools/ingest.py). The `colorspace` filter takes even sizes only, so a picture
           with an odd width or height is converted by the scaler instead (src= gives the size; with tags= pass
           'width' and 'height'). JPEG frames must have an even width and height: the renderer's are 1920x1080.

  head(kind, ...)   the conversion alone, for the start of a larger graph (never empty)
  scale(w, h)       every resize inside an encode chain: both matrices and both ranges named, accurate rounding
  finish()          the end of every chain: format=yuv420p and the four tags on the frames
  enc()             -pix_fmt, the four tag arguments, -threads
  vf(kind, w, h)    head + scale + finish for the plain one-input case
  overlay_rgba(x, y)   an RGBA picture laid over the film (the credit line): its conversion, and the place to hand to
                    `overlay=X:Y:format=yuv420` so that it lands on its exact pixel

WHY BOTH THE FILTER AND THE ARGUMENTS (measured on ffmpeg 8.1.1). `-color_primaries` and `-color_trc` on the command line do
not reach the encoder on this build: it takes them from the frames, so the tags must be put on the frames (setparams).
`-colorspace bt709` on this build converts the picture when no filter did; a build that only wrote the tag would leave
BT.601 data under it. Naming both matrices in the filter makes the pixels independent of which of the two a build does, and
the arguments cover a build that reads the tags from the command line. Other builds were not measured: the round trip is
the check that runs on the machine in use.

ENCODER THREADS. libx264 gives different bytes for a different thread count (measured: 1, 2, 4, 6, 8, 12, 16 and automatic,
eight different files; the same count twice, the same file). The count is therefore pinned: 4, or FILM_ENCODE_THREADS when
that is set (1-64). receipt() carries the number for the render receipt and the take ledger.

DUAL DECODE. decode_filter('tags') turns a frame into RGB the way a player that reads the tags does; decode_filter('hd')
forces the BT.709 matrix and limited range, as a player that ignores tags does on an HD picture. A film is right when both
give the source colours. frames_rgb(film, t) returns one frame in both readings from a single ffmpeg pass, for any gate
that compares colours; round_trip() takes the chart through each setting and measures both (delta-E76, CIE Lab, D65).
hd_reading_differs(probe(film)) says whether the two readings can differ at all (they cannot on a film that is BT.709
limited by its tags), so a gate with a decode of its own adds frame_rgb(film, t, 'hd') only when it tells something.

Also here, for the gates and the builder: probe(), check(), edge_strips() (a dead strip on the right or bottom edge),
lead_in() (first 100 ms of the delivered sound against the master), build_note() (the ffmpeg build the numbers in
references/delivery-colour.md were measured on). Stdlib only; ffmpeg and ffprobe on PATH; no network.
"""
import json, math, os, re, subprocess, sys

POLICY_ID = 'bt709-tv/1'                             # bump the number when any string below changes: it is part of every cache key
POLICY = {'id': POLICY_ID, 'matrix': 'bt709', 'primaries': 'bt709', 'transfer': 'bt709', 'range': 'tv', 'pix_fmt': 'yuv420p'}
FIELDS = ('matrix', 'primaries', 'transfer', 'range')
THREADS = 4                                           # measured on a 12-thread laptop, 1080p medium: 461 MB peak (automatic: 737 MB), 1.7x the time
ROUNDING = 'accurate_rnd+full_chroma_int'
CALIBRATED_FFMPEG = '8.1.1'                           # the build the colour, thread and lead-in numbers were measured on
KINDS = ('jpeg', 'rgb', 'video')
SD_MATRICES = ('bt470bg', 'smpte170m', 'bt601')
TAGS = 'setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv'
_CS_OUT = 'space=bt709:range=tv:iprimaries=bt709:primaries=bt709:itrc=bt709:trc=bt709:format=yuv420p'
_CS_NAMES = {'bt470bg': 'bt470bg', 'smpte170m': 'smpte170m', 'bt601': 'bt470bg', 'bt709': 'bt709', 'smpte240m': 'smpte240m', 'fcc': 'fcc'}
_SWS_NAMES = {'bt470bg': 'bt601', 'smpte170m': 'smpte170m', 'bt601': 'bt601', 'bt709': 'bt709', 'smpte240m': 'smpte240m', 'fcc': 'fcc'}   # the scaler's names for the same matrices
_WIDE = {'matrix': ('bt2020nc', 'bt2020c', 'bt2020_ncl', 'bt2020_cl', 'ictcp', 'ycgco'), 'primaries': ('bt2020', 'smpte431', 'smpte432'),
         'transfer': ('smpte2084', 'arib-std-b67', 'bt2020-10', 'bt2020-12')}
_RGB_RE = re.compile(r'^(rgb|bgr|gbr|argb|abgr|0rgb|0bgr|x2rgb|x2bgr|pal8|gray|ya\d|mono|bayer)')
DE_SOURCE, DE_BETWEEN = 2.0, 1.0                      # round trip: delta-E76 against the source in either decode / between the two decodes
EDGE_N, EDGE_BLACK, EDGE_STEP = 8, 8, 8               # edge strips: columns or rows, the luma a dead strip stays under, the step up to its neighbour
EDGE_FRAMES = (0.05, 0.25, 0.5, 0.75, 0.95)           # where the frames are taken, as fractions of the length
LEAD_MS, LEAD_DB, LEAD_SILENT = 100, 0.5, -60.0       # lead-in: window, tolerance, the level under which the master opens in silence
LEAD_RATE = 32000                                     # both sounds are read at this rate: the level is taken below 16 kHz, where the lossy encoder keeps everything

# the chart: twelve saturated patches (the default skin's accent and a skin tone among them) and four neutrals, 4 x 4
CHART = [('red', (255, 0, 0)), ('green', (0, 255, 0)), ('blue', (0, 0, 255)), ('cyan', (0, 255, 255)),
         ('magenta', (255, 0, 255)), ('yellow', (255, 255, 0)), ('orange', (255, 128, 0)), ('violet', (128, 0, 255)),
         ('accent', (229, 107, 94)), ('teal', (14, 124, 134)), ('skin', (197, 140, 110)), ('lime', (128, 255, 0)),
         ('black', (0, 0, 0)), ('dark', (64, 64, 64)), ('light', (192, 192, 192)), ('white', (255, 255, 255))]
CHART_COLS = 4


# ------------------------------------------------------------------------------------------------ filters and arguments
def threads():
    """The encoder thread count: THREADS, or FILM_ENCODE_THREADS when that is a whole number from 1 to 64."""
    try:
        n = int(os.environ.get('FILM_ENCODE_THREADS', ''))
    except ValueError:
        n = 0
    return n if 1 <= n <= 64 else THREADS


def enc(n=None):
    """The encoder's colour arguments and its thread count. The codec, quality and preset stay with the caller."""
    return ['-pix_fmt', POLICY['pix_fmt'], '-colorspace', POLICY['matrix'], '-color_primaries', POLICY['primaries'], '-color_trc', POLICY['transfer'],
            '-color_range', POLICY['range'], '-threads', str(int(n) if n else threads())]


def finish():
    """The end of every encode chain: 8-bit 4:2:0 and the four tags on the frames themselves."""
    return 'format=yuv420p,' + TAGS


def scale(w=None, h=None, flags='lanczos', extra=''):
    """A scaler call for a picture that is already BT.709 limited: every resize inside an encode chain goes through here.
    w and h are passed to ffmpeg as given (numbers or expressions such as -2); `extra` is appended as more scale options."""
    size = '%s:%s:' % (w, h) if w is not None and h is not None else ''
    return 'scale=%sflags=%s+%s:in_color_matrix=bt709:in_range=tv:out_color_matrix=bt709:out_range=tv%s' % (size, flags, ROUNDING, (':' + extra) if extra else '')


def _from_rgb(w=None, h=None, flags='lanczos', fmt='yuv420p'):
    size = '%s:%s:' % (w, h) if w is not None and h is not None else ''
    return 'scale=%sflags=%s+%s:in_range=pc:out_color_matrix=bt709:out_range=tv,format=%s' % (size, flags, ROUNDING, fmt)


def is_rgb(pix_fmt):
    """True for the pixel formats that carry no YCbCr matrix (RGB orders, palette, grey)."""
    return bool(_RGB_RE.match(pix_fmt or ''))


def head(kind, src=None, tags=None, w=None, h=None, flags='lanczos', fmt='yuv420p'):
    """The filter that makes the input BT.709 limited 4:2:0, for the start of a chain. Never empty.
    kind 'jpeg' | 'rgb' | 'video'. For 'video' give src=<file> (probed here) or tags=<probe() result>. w, h and flags apply
    where the scaler converts (conversion and resize in one call): 'rgb', an RGB file, and a video with an odd width or
    height. fmt='yuva420p' keeps the alpha of an RGBA overlay."""
    if kind == 'jpeg':
        return 'colorspace=ispace=bt470bg:irange=pc:' + _CS_OUT
    if kind == 'rgb':
        return _from_rgb(w, h, flags, fmt)
    if kind != 'video':
        raise ValueError('colour: unknown input kind %r (use one of %s)' % (kind, ', '.join(KINDS)))
    t = tags if tags is not None else (probe(src) if src else None)
    if t is None:
        raise ValueError('colour: a "video" input needs src=<file> or tags=<colour.probe() result>')
    pf = t.get('pix_fmt') or ''
    if is_rgb(pf):
        return _from_rgb(w, h, flags, fmt)
    for f in ('matrix', 'primaries', 'transfer'):
        if t.get(f) in _WIDE[f]:
            raise ValueError('colour: %s %s is wide-gamut or HDR; make an SDR BT.709 working copy first (tools/ingest.py normalise)' % (f, t.get(f)))
    m = t.get('matrix') or 'bt470bg'                 # untagged: what ffmpeg itself reads it as
    r = t.get('range') or ('pc' if pf.startswith('yuvj') else 'tv')
    if m == 'bt709' and r == 'tv':
        return 'format=yuv420p'
    if m not in _CS_NAMES:
        raise ValueError('colour: no conversion from matrix %s; name the input with tags={"matrix": ...}' % m)
    if (t.get('width') or 0) % 2 or (t.get('height') or 0) % 2:      # the colorspace filter refuses an odd size: the scaler makes the same change
        size = '%s:%s:' % (w, h) if w is not None and h is not None else ''
        return 'scale=%sflags=%s+%s:in_color_matrix=%s:in_range=%s:out_color_matrix=bt709:out_range=tv,format=yuv420p' % (size, flags, ROUNDING, _SWS_NAMES[m], r)
    return 'colorspace=ispace=%s:irange=%s:%s' % (_CS_NAMES[m], r, _CS_OUT)


def overlay_rgba(x, y):
    """(filter, x, y) for an RGBA picture that is laid over a film at (x, y) with ffmpeg's overlay in its 4:2:0 mode:
    the filter converts the picture to BT.709 limited 4:2:0 and keeps its alpha; x and y are what to hand to
    `overlay=X:Y:format=yuv420`. ffmpeg puts a 4:2:0 overlay on even coordinates, so at an odd x or y the picture would
    sit one pixel off; one clear column or row in front of it keeps every pixel where it was asked for. The film under
    it is not converted to RGB and back."""
    x, y = int(x), int(y)
    ox, oy = x % 2, y % 2
    return 'pad=iw+%d:ih+%d:%d:%d:color=black@0,%s' % (ox, oy, ox, oy, _from_rgb(fmt='yuva420p')), x - ox, y - oy


def vf(kind, w=None, h=None, src=None, tags=None, flags='lanczos'):
    """The whole chain for a plain one-input encode: conversion, optional resize to w x h, format and tags."""
    hd = head(kind, src=src, tags=tags, w=w, h=h, flags=flags)
    parts = [] if hd == 'format=yuv420p' else [hd]
    if w is not None and h is not None and not hd.startswith('scale='):
        parts.append(scale(w, h, flags))
    if hd.startswith('scale='):                      # the scaler converted (an RGB input, an odd-sized video): it already ends in format=yuv420p
        return hd + ',' + TAGS
    return ','.join(parts + [finish()])


def legacy_526(w, h):
    """(filter, arguments) of the 5.2.6 first encode, word for word. For fixtures that must fail the gates and for
    comparing a render with a 5.2.6 baseline. Never for a delivery: the result carries the SD matrix on an HD picture."""
    return 'scale=%s:%s:flags=lanczos:in_range=pc:out_range=tv,format=yuv420p' % (w, h), ['-color_range', 'tv', '-pix_fmt', 'yuv420p']


def twin():
    """What render_frames.js needs of this policy, as plain data (its first encode takes JPEG screenshots)."""
    e = enc(THREADS)
    return {'policy': POLICY_ID, 'jpeg': head('jpeg'), 'scale': scale('%W', '%H'), 'finish': finish(), 'enc': e[:e.index('-threads')], 'threads': THREADS}


def twin_js():
    return 'const COLOUR = ' + json.dumps(twin(), separators=(',', ':')) + ';'


def receipt():
    """The policy as a build records it (render receipt, take ledger, cache keys)."""
    return {'policy': POLICY_ID, 'matrix': POLICY['matrix'], 'primaries': POLICY['primaries'], 'transfer': POLICY['transfer'], 'range': POLICY['range'],
            'threads': threads(), 'ffmpeg': ffmpeg_version()}


# ------------------------------------------------------------------------------------------------ probe and verdict
def _run(cmd, timeout=120, **kw):
    try:
        return subprocess.run(cmd, capture_output=True, timeout=timeout, **kw)
    except OSError as e:
        raise RuntimeError('%s could not be started (%s): is it on PATH?' % (cmd[0], type(e).__name__))


def _known(v):
    return v if v and v not in ('unknown', 'unspecified', 'reserved') else None


def _text(b):
    """What a tool wrote, as text. ffmpeg and ffprobe write UTF-8 whatever the console code page is: decoding it as the
    code page fails on some file names (a letter whose UTF-8 form holds a byte the code page does not define)."""
    return b.decode('utf-8', 'replace') if isinstance(b, bytes) else (b or '')


def probe(path):
    """{'matrix', 'primaries', 'transfer', 'range', 'pix_fmt', 'width', 'height', 'codec', 'duration'} of the first video
    stream; None = not tagged (duration: seconds of the file, None when the container does not say)."""
    r = _run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
              'stream=codec_name,pix_fmt,width,height,color_range,color_space,color_transfer,color_primaries:format=duration', '-of', 'json', path])
    try:
        doc = json.loads(_text(r.stdout))
        s = doc['streams'][0]
    except (ValueError, KeyError, IndexError, TypeError):
        said = _text(r.stderr).strip()
        raise RuntimeError('ffprobe could not read a video stream in %s%s' % (os.path.basename(str(path)), (': ' + said[-120:]) if said else ''))
    try:
        dur = float((doc.get('format') or {}).get('duration'))
    except (TypeError, ValueError):
        dur = None
    return {'matrix': _known(s.get('color_space')), 'primaries': _known(s.get('color_primaries')), 'transfer': _known(s.get('color_transfer')),
            'range': _known(s.get('color_range')), 'pix_fmt': s.get('pix_fmt'), 'width': int(s.get('width') or 0), 'height': int(s.get('height') or 0),
            'codec': s.get('codec_name'), 'duration': dur}


def describe(t):
    return '/'.join(t.get(f) or 'none' for f in FIELDS)


def check(t):
    """What differs from the policy, as a list of short findings (empty = on the policy)."""
    out = []
    if (t.get('height') or 0) >= 720 and t.get('matrix') in SD_MATRICES:
        out.append('SD matrix (%s) on a %d-line picture' % (t['matrix'], t['height']))
    for f in FIELDS:
        if t.get(f) != POLICY[f] and not (f == 'matrix' and out):
            out.append('%s %s' % (f, t.get(f) or 'not tagged'))
    return out


# ------------------------------------------------------------------------------------------------ decode twice
def decode_filter(mode='tags'):
    """RGB the way a player shows it. 'tags': the stream's own matrix and range. 'hd': BT.709 limited whatever the tags say."""
    if mode == 'tags':
        return 'scale=flags=%s,format=rgb24' % ROUNDING
    if mode == 'hd':
        return 'scale=flags=%s:in_color_matrix=bt709:in_range=tv,format=rgb24' % ROUNDING
    raise ValueError('colour: decode mode is "tags" or "hd", not %r' % (mode,))


def hd_reading_differs(t):
    """True when a player that ignores the tags shows this file (a probe() result) differently from one that reads them:
    its matrix or its range is not BT.709 limited. A gate that decodes by the tags needs the second reading only then;
    on such a file's own decode nothing changes. False for an RGB file, which has no matrix to mistake."""
    pf = t.get('pix_fmt') or ''
    if is_rgb(pf):
        return False
    m = t.get('matrix') or 'bt470bg'                 # untagged: what ffmpeg itself reads it as
    r = t.get('range') or ('pc' if pf.startswith('yuvj') else 'tv')
    return not (m == 'bt709' and r == 'tv')


def _grab(path, shots, size):
    """One frame per (time, filter, bytes per pixel) in `shots`, from ONE ffmpeg process: a seek per distinct time, a
    one-frame raw output per shot, written to temporary files (measured on a 1080p film, five frames: 0.5 s against 1.2 s
    for five processes, the same bytes). Returns [bytes or None]. Falls back to one process per shot when the call fails.
    -noautorotate in front of every input (it is a per-input option): a frame arrives at the size ffprobe reported,
    whatever rotation tag the file carries."""
    import shutil, tempfile
    w, h = size
    times = []
    for t, _, _ in shots:
        if t not in times:
            times.append(t)
    d = tempfile.mkdtemp(prefix='colour_frames_')
    try:
        cmd, outs = ['ffmpeg', '-nostdin', '-v', 'error', '-y'], []
        for t in times:
            cmd += ['-noautorotate'] + (['-ss', '%.3f' % max(0.0, t)] if t is not None else []) + ['-i', path]
        for i, (t, flt, bpp) in enumerate(shots):
            outs.append(os.path.join(d, 'f%d.raw' % i))
            cmd += ['-map', '%d:v:0' % times.index(t), '-frames:v', '1', '-vf', flt, '-f', 'rawvideo', outs[-1]]
        got = []
        if _run(cmd).returncode == 0:
            for o, (_, _, bpp) in zip(outs, shots):
                b = b''
                if os.path.exists(o):
                    with open(o, 'rb') as fh:
                        b = fh.read()
                got.append(b[:w * h * bpp] if len(b) >= w * h * bpp else None)
            return got
        for t, flt, bpp in shots:
            r = _run(['ffmpeg', '-nostdin', '-v', 'error', '-noautorotate'] + (['-ss', '%.3f' % max(0.0, t)] if t is not None else []) +
                     ['-i', path, '-frames:v', '1', '-vf', flt, '-f', 'rawvideo', '-'])
            got.append(r.stdout[:w * h * bpp] if len(r.stdout) >= w * h * bpp else None)
        return got
    finally:
        shutil.rmtree(d, ignore_errors=True)


def frames_rgb(path, t=None, modes=('tags', 'hd'), size=None):
    """(w, h, [bytes]): one frame as RGB24 in each of `modes` (see decode_filter), read in one pass.
    size=(w, h) when the caller already knows it."""
    w, h = size if size else (lambda p: (p['width'], p['height']))(probe(path))
    got = _grab(path, [(t, decode_filter(m), 3) for m in modes], (w, h))
    if any(g is None for g in got):
        raise RuntimeError('no frame at %s s in %s' % ('%.2f' % t if t is not None else '0', os.path.basename(str(path))))
    return w, h, got


def frame_rgb(path, t=None, mode='tags', size=None):
    """(w, h, bytes): one frame as RGB24, decoded as decode_filter(mode) says."""
    w, h, got = frames_rgb(path, t, (mode,), size)
    return w, h, got[0]


# ------------------------------------------------------------------------------------------------ the chart
def chart_ppm(path, w=640, h=360):
    """Write the chart as a binary PPM (ffmpeg reads it as RGB). Returns the path."""
    rows = (len(CHART) + CHART_COLS - 1) // CHART_COLS
    pw, ph = w // CHART_COLS, h // rows
    lines = []
    for r in range(rows):
        line = b''.join(bytes(CHART[r * CHART_COLS + c][1]) * pw for c in range(CHART_COLS))
        line += bytes(CHART[r * CHART_COLS + CHART_COLS - 1][1]) * (w - pw * CHART_COLS)
        lines.append(line * ph)
    body = b''.join(lines) + lines[-1][:w * 3] * (h - ph * rows)
    with open(path, 'wb') as fh:
        fh.write(b'P6\n%d %d\n255\n' % (w, h) + body)
    return path


def patch_means(rgb, w, h):
    """Mean (r, g, b) of the inner half of each chart patch in an RGB24 frame of any size, in CHART order."""
    rows = (len(CHART) + CHART_COLS - 1) // CHART_COLS
    pw, ph = w // CHART_COLS, h // rows
    out = []
    for i in range(len(CHART)):
        c, r = i % CHART_COLS, i // CHART_COLS
        x0, x1, y0, y1 = c * pw + pw // 4, c * pw + 3 * pw // 4, r * ph + ph // 4, r * ph + 3 * ph // 4
        acc = [0, 0, 0]
        for y in range(y0, y1):
            row = rgb[(y * w + x0) * 3:(y * w + x1) * 3]
            for k in range(3):
                acc[k] += sum(row[k::3])
        n = float(max(1, (x1 - x0) * (y1 - y0)))
        out.append(tuple(a / n for a in acc))
    return out


def lab(rgb):
    """sRGB (0-255) to CIE Lab, D65."""
    def lin(v):
        v = max(0.0, min(255.0, v)) / 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(v) for v in rgb)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883
    f = lambda v: v ** (1 / 3.0) if v > 0.008856 else 7.787 * v + 16 / 116.0
    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def de76(a, b):
    la, lb = lab(a), lab(b)
    return math.sqrt(sum((p - q) ** 2 for p, q in zip(la, lb)))


def measure_chart(path, t=None):
    """A chart film decoded twice: {'tags': probe, 'de_tags', 'de_hd', 'between', 'worst': (patch, source, shown)}."""
    tg = probe(path)
    size = (tg['width'], tg['height'])
    src = [p[1] for p in CHART]
    both = frames_rgb(path, t, ('tags', 'hd'), size)[2]
    a, b = patch_means(both[0], *size), patch_means(both[1], *size)
    da, db, dab = [de76(x, s) for x, s in zip(a, src)], [de76(x, s) for x, s in zip(b, src)], [de76(x, y) for x, y in zip(a, b)]
    use, d = (a, da) if max(da) >= max(db) else (b, db)
    k = max(range(len(src)), key=lambda i: d[i])
    return {'tags': tg, 'de_tags': max(da), 'de_hd': max(db), 'between': max(dab), 'worst': (CHART[k][0], src[k], tuple(int(round(v)) for v in use[k]))}


def judge_chart(m):
    """(ok, text) of a measure_chart() result against the policy and the two limits."""
    why = list(check(m['tags']))
    if m['de_tags'] > DE_SOURCE:
        why.append('read by its tags it is %.1f from the source (limit %.0f)' % (m['de_tags'], DE_SOURCE))
    if m['de_hd'] > DE_SOURCE:
        why.append('read as HD it is %.1f from the source (limit %.0f)' % (m['de_hd'], DE_SOURCE))
    if m['between'] > DE_BETWEEN:
        why.append('the two readings are %.1f apart (limit %.0f)' % (m['between'], DE_BETWEEN))
    if why:
        return False, '%s; worst patch %s %s shown as %s' % ('; '.join(why), m['worst'][0], m['worst'][1], m['worst'][2])
    return True, 'tags %.2f / HD %.2f from the source, %.2f apart' % (m['de_tags'], m['de_hd'], m['between'])


# ------------------------------------------------------------------------------------------------ the round trip (ffmpeg only)
def _ffmpeg(args, data=None, timeout=180):
    r = _run(['ffmpeg', '-nostdin', '-v', 'error', '-y'] + args, timeout=timeout, input=data)
    if r.returncode != 0:
        raise RuntimeError('ffmpeg failed: %s' % r.stderr.decode('utf-8', 'replace').strip()[-400:])
    return r


def chart_jfif_planes(w=640, h=360):
    """One frame of the chart as the planes a JPEG holds: full-range BT.601 Y, Cb, Cr, 4:2:0, each value rounded once
    (the JFIF arithmetic a browser's screenshot encoder uses). w and h must be even."""
    rows = (len(CHART) + CHART_COLS - 1) // CHART_COLS
    pw, ph = w // CHART_COLS, h // rows
    q = lambda v: max(0, min(255, int(math.floor(v + 0.5))))
    ycc = [(q(0.299 * r + 0.587 * g + 0.114 * b), q(128 - 0.168736 * r - 0.331264 * g + 0.5 * b), q(128 + 0.5 * r - 0.418688 * g - 0.081312 * b)) for _, (r, g, b) in CHART]

    def plane(k, ww, hh, cw, ch):
        lines = []
        for r in range(rows):
            line = b''.join(bytes([ycc[r * CHART_COLS + c][k]]) * cw for c in range(CHART_COLS))
            line += bytes([ycc[r * CHART_COLS + CHART_COLS - 1][k]]) * (ww - cw * CHART_COLS)
            lines.append(line * ch)
        return b''.join(lines) + lines[-1][:ww] * (hh - ch * rows)
    return plane(0, w, h, pw, ph) + plane(1, w // 2, h // 2, pw // 2, ph // 2) + plane(2, w // 2, h // 2, pw // 2, ph // 2)


def chart_frames(work, w=640, h=360, frames=30):
    """The chart as the two kinds of frame a renderer pipes: (jpeg bytes, png bytes), `frames` images each.
    JPEG the way a browser screenshot arrives: full-range BT.601, 4:2:0."""
    os.makedirs(work, exist_ok=True)
    ppm = chart_ppm(os.path.join(work, 'chart.ppm'), w, h)
    jpg, png = os.path.join(work, 'chart.mjpeg'), os.path.join(work, 'chart_png.bin')
    raw = chart_jfif_planes(w, h) * frames
    src = ['-f', 'rawvideo', '-s', '%dx%d' % (w, h), '-framerate', '30']
    try:
        _ffmpeg(src + ['-pix_fmt', 'yuvj420p', '-i', '-', '-c:v', 'mjpeg', '-q:v', '1', '-f', 'mjpeg', jpg], data=raw)
    except RuntimeError:                              # a build without the full-range pixel format names
        _ffmpeg(src + ['-pix_fmt', 'yuv420p', '-i', '-', '-vf', 'setparams=range=pc', '-color_range', 'pc', '-strict', 'unofficial', '-c:v', 'mjpeg', '-q:v', '1',
                       '-f', 'mjpeg', jpg], data=raw)
    _ffmpeg(['-loop', '1', '-i', ppm, '-frames:v', str(frames), '-c:v', 'png', '-f', 'image2pipe', png])
    with open(jpg, 'rb') as a, open(png, 'rb') as b:
        return a.read(), b.read()


def encode_frames(data, codec, chain, out, extra=None, fps=30, crf=17, preset='medium'):
    """Piped image frames to H.264 the way the renderer does it: image2pipe in, the given chain, libx264."""
    _ffmpeg(['-f', 'image2pipe', '-framerate', str(fps), '-vcodec', codec, '-i', '-', '-vf', chain, '-r', str(fps), '-c:v', 'libx264', '-preset', preset,
             '-crf', str(crf)] + (enc() if extra is None else extra) + ['-g', str(fps), out], data=data)
    return out


def encode_video(src, chain, out, extra=None, crf=17, preset='medium'):
    """A coded file through a chain to H.264: the second generation every stamp and export is."""
    _ffmpeg(['-i', src, '-an', '-vf', chain, '-c:v', 'libx264', '-preset', preset, '-crf', str(crf)] + (enc() if extra is None else extra) + [out])
    return out


def round_trip(work, w=640, h=360, frames=30):
    """The chart through each encoder setting, decoded twice. Returns [{'setting', 'ok', 'detail', ...measure_chart()}].
    Settings: JPEG frames (the first encode), RGB frames, a coded film again (a stamp), the same resized (an export),
    and a film that still carries the SD matrix converted by the 'video' path (an export of an older film)."""
    os.makedirs(work, exist_ok=True)
    jpg, png = chart_frames(work, w, h, frames)
    t = frames / 60.0
    p = lambda n: os.path.join(work, n)
    first = encode_frames(jpg, 'mjpeg', vf('jpeg', w, h), p('rt_jpeg.mp4'))
    # an accurately coded BT.601 film, tagged as such: what the 'video' path must bring onto the policy
    old = encode_frames(png, 'png', 'scale=flags=%s:in_range=pc:out_color_matrix=bt601:out_range=tv,format=yuv420p,setparams=colorspace=bt470bg:range=tv' % ROUNDING,
                        p('rt_sd_source.mp4'), extra=['-pix_fmt', 'yuv420p', '-colorspace', 'bt470bg', '-color_range', 'tv', '-threads', str(threads())])
    made = [('jpeg frames', first),
            ('rgb frames', encode_frames(png, 'png', vf('rgb'), p('rt_rgb.mp4'))),
            ('coded film again', encode_video(first, vf('video', src=first), p('rt_video.mp4'))),
            ('coded film resized', encode_video(first, vf('video', w * 3 // 4 // 2 * 2, h * 3 // 4 // 2 * 2, src=first), p('rt_resized.mp4'))),
            ('film with the SD matrix', encode_video(old, vf('video', src=old), p('rt_from_sd.mp4')))]
    rows = []
    for name, path in made:
        m = measure_chart(path, t)
        ok, detail = judge_chart(m)
        rows.append(dict(m, setting=name, ok=ok, detail=detail, file=path))
    return rows


# ------------------------------------------------------------------------------------------------ edge strips
def _strip_state(over, count, strip_mean, nb_mean):
    """'strip' = a dead strip beside a lit neighbour; 'lit' = the strip carries picture; 'dark' = both dark, no evidence.
    Dead = uniformly black: a mean under half the black level and at most 1 sample in 100 above it (coding noise at the join)."""
    if strip_mean <= EDGE_BLACK / 2.0 and over * 100 <= count:
        return 'strip' if nb_mean - strip_mean >= EDGE_STEP else 'dark'
    return 'lit'


def edge_strips(path, dur=None, fractions=EDGE_FRAMES, n=EDGE_N, tags=None):
    """The last n columns and rows on a few frames. {'right': v, 'bottom': v, 'frames': [...], 'size': (w, h)} where v is
    'strip' (uniformly black on every frame that had a lit neighbour), 'clean' or 'dark' (no frame had a lit neighbour).
    'frames' is empty when no frame could be read; a picture under 4 n pixels a side is not judged ('small': True).
    A scaler defect is in every frame of an encode, so more frames never hide one: the frames near the two ends are there
    to clear a film whose three middle frames happen to share one screen with a black gutter. tags = a probe() result
    the caller already has."""
    tg = tags if tags is not None else probe(path)
    w, h = tg['width'], tg['height']
    dur = float(dur) if dur is not None else (tg.get('duration') or 0.0)
    frames = []
    if w < 4 * n or h < 4 * n:
        return {'right': 'clean', 'bottom': 'clean', 'frames': frames, 'size': (w, h), 'small': True}
    times = [min(dur * f, max(0.0, dur - 0.1)) for f in fractions]   # never past the last frame of a short clip
    for at, g in zip(times, _grab(path, [(t, 'format=gray', 1) for t in times], (w, h))):
        if g is None:
            continue
        bs, bn = g[w * (h - n):w * h], g[w * (h - 2 * n):w * (h - n)]
        rover, rsum, nsum = 0, 0, 0
        for y in range(h):
            row = g[y * w + w - 2 * n:y * w + w]
            rsum += sum(row[n:]); nsum += sum(row[:n])
            if max(row[n:]) > EDGE_BLACK:
                rover += sum(1 for v in row[n:] if v > EDGE_BLACK)
        frames.append({'t': round(at, 3), 'right': _strip_state(rover, n * h, rsum / float(n * h), nsum / float(n * h)),
                       'bottom': _strip_state(sum(1 for v in bs if v > EDGE_BLACK), len(bs), sum(bs) / float(len(bs)), sum(bn) / float(len(bn))),
                       'right_luma': (round(rsum / float(n * h), 1), round(nsum / float(n * h), 1)),
                       'bottom_luma': (round(sum(bs) / float(len(bs)), 1), round(sum(bn) / float(len(bn)), 1))})
    out = {'frames': frames, 'size': (w, h)}
    for edge in ('right', 'bottom'):
        st = [fr[edge] for fr in frames]
        out[edge] = 'strip' if 'strip' in st and 'lit' not in st else ('clean' if 'lit' in st else 'dark')
    return out


# ------------------------------------------------------------------------------------------------ audio lead-in
def _dbfs(path, ms):
    r = _run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-vn', '-t', '%.3f' % (ms / 1000.0), '-f', 's16le', '-ac', '2', '-ar', str(LEAD_RATE), '-'])
    if r.returncode != 0 or len(r.stdout) < 4:
        return None
    import array
    a = array.array('h'); a.frombytes(r.stdout[:len(r.stdout) // 2 * 2])
    if sys.byteorder == 'big':
        a.byteswap()
    ms2 = sum(v * v for v in a) / float(len(a))
    return 10 * math.log10(ms2 / (32768.0 * 32768.0)) if ms2 > 0 else -200.0


def lead_in(film, master, ms=LEAD_MS, tol_db=LEAD_DB):
    """The first `ms` of the delivered sound against the master it was encoded from: {'ok', 'delta_db', 'film_dbfs', 'master_dbfs', 'note'}.
    A lossy encoder that mangles its first frames shows here as a level difference. A master that opens in silence passes.
    Both are read at 32 kHz: the encoder drops what lies above its band limit (about 19 kHz at 192k), which took 1.0 dB
    off a white-noise opening measured at 48 kHz and takes 0.2 dB off it here; a tone or a drum hit reads the same."""
    a, m = _dbfs(film, ms), _dbfs(master, ms)
    if a is None or m is None:
        return {'ok': False, 'delta_db': None, 'film_dbfs': a, 'master_dbfs': m, 'note': 'no sound read from %s' % ('the film' if a is None else 'the master')}
    if m < LEAD_SILENT:
        ok = a < LEAD_SILENT + 6
        return {'ok': ok, 'delta_db': None, 'film_dbfs': round(a, 1), 'master_dbfs': round(m, 1),
                'note': 'the master opens in silence (%.0f dBFS)%s' % (m, '' if ok else '; the film does not (%.0f dBFS)' % a)}
    d = a - m
    return {'ok': abs(d) <= tol_db, 'delta_db': round(d, 2), 'film_dbfs': round(a, 1), 'master_dbfs': round(m, 1),
            'note': 'first %d ms %+.2f dB against the master (limit %.1f)' % (ms, d, tol_db)}


# ------------------------------------------------------------------------------------------------ the ffmpeg build
_VERSION = []


def ffmpeg_version():
    """'8.1.1' from `ffmpeg -version`, or None when ffmpeg does not start."""
    if not _VERSION:
        try:
            out = _text(subprocess.run(['ffmpeg', '-version'], capture_output=True, timeout=10).stdout)
            m = re.search(r'ffmpeg version\s+n?(\d+(?:\.\d+)*)', out)
            _VERSION.append(m.group(1) if m else None)
        except (OSError, subprocess.TimeoutExpired):
            _VERSION.append(None)
    return _VERSION[0]


def build_note(version=None):
    """(same_major, sentence): the ffmpeg build in use against the one the colour, thread and lead-in numbers were measured on."""
    v = version if version is not None else ffmpeg_version()
    if not v:
        return False, 'ffmpeg did not report a version; the encode numbers were measured on %s' % CALIBRATED_FFMPEG
    same = v.split('.')[0] == CALIBRATED_FFMPEG.split('.')[0]
    return same, ('ffmpeg %s; the encode numbers were measured on %s' % (v, CALIBRATED_FFMPEG)) + ('' if same else
                                                                                                    ': another major version, run the colour gate before trusting a delivery')


# ------------------------------------------------------------------------------------------------ CLI
def _opt(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else default


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if not argv or argv[0] in ('-h', '--help'):
        print(__doc__)
        return 0 if argv else 2
    cmd, rest = argv[0], [a for a in argv[1:] if not a.startswith('--')]
    as_json = '--json' in argv
    if cmd == 'probe':
        if not rest:
            print('colour probe: give at least one video file'); return 2
        bad, rows = 0, []
        for p in rest:
            try:
                t = probe(p)
            except RuntimeError as e:
                rows.append({'file': p, 'error': str(e)}); bad += 1; continue
            why = check(t)
            rows.append({'file': p, 'tags': describe(t), 'pix_fmt': t['pix_fmt'], 'size': '%dx%d' % (t['width'], t['height']), 'findings': why}); bad += 1 if why else 0
        if as_json:
            print(json.dumps({'policy': POLICY, 'files': rows}, indent=1))
        else:
            for r in rows:
                print('  %s  %s' % ('FAIL' if r.get('error') or r.get('findings') else 'ok  ', r['file']))
                print('        %s' % (r.get('error') or ('%s %s %s%s' % (r['tags'], r['pix_fmt'], r['size'], (' - ' + '; '.join(r['findings'])) if r['findings'] else ''))))
            print('policy %s  (%s)' % ('/'.join(POLICY[f] for f in FIELDS), POLICY_ID))
        return 1 if bad else 0
    if cmd in ('args', 'head'):
        kind = rest[0] if rest else None
        if kind not in KINDS or (kind == 'video' and not _opt(argv, '--src')):
            print('colour %s: <jpeg|rgb|video> [--w W --h H] [--extra OPT]; "video" needs --src FILE' % cmd); return 2
        w, h, src, extra = _opt(argv, '--w'), _opt(argv, '--h'), _opt(argv, '--src'), _opt(argv, '--extra', '')
        try:
            hd = head(kind, src=src)
        except (ValueError, RuntimeError) as e:
            print(str(e)); return 1
        if cmd == 'head':
            print(hd); return 0
        sc = scale(w, h, extra=extra) if w is not None and h is not None else None
        chain = ','.join(([] if hd == 'format=yuv420p' else [hd]) + ([sc] if sc else []) + [finish()])
        if as_json:
            print(json.dumps({'policy': POLICY_ID, 'head': hd, 'scale': sc, 'finish': finish(), 'vf': chain, 'enc': enc()}))
        else:
            print('-vf %s %s' % (chain, ' '.join(enc())))
        return 0
    if cmd == 'scale':
        if len(rest) < 2:
            print('colour scale: <W> <H> [--extra OPT]'); return 2
        print(scale(rest[0], rest[1], extra=_opt(argv, '--extra', ''))); return 0
    if cmd == 'finish':
        print(finish()); return 0
    if cmd == 'enc':
        print(' '.join(enc())); return 0
    if cmd == 'twin':
        print(twin_js()); return 0
    if cmd == 'chart':
        if not rest:
            print('colour chart: give the output file (.ppm)'); return 2
        print(chart_ppm(rest[0], int(_opt(argv, '--w', 640)), int(_opt(argv, '--h', 360)))); return 0
    if cmd == 'roundtrip':
        import shutil, tempfile
        keep = _opt(argv, '--keep')
        work = keep or tempfile.mkdtemp(prefix='colour_rt_')
        try:
            rows = round_trip(work)
        except RuntimeError as e:
            print('colour roundtrip: %s' % e); return 1
        finally:
            if not keep:
                shutil.rmtree(work, ignore_errors=True)
        if as_json:
            print(json.dumps([{k: v for k, v in r.items() if k != 'file'} for r in rows], indent=1))
        else:
            for r in rows:
                print('  %s  %-24s %s  %s' % ('PASS' if r['ok'] else 'FAIL', r['setting'], describe(r['tags']), r['detail']))
            print(build_note()[1])
        return 0 if all(r['ok'] for r in rows) else 1
    if cmd == 'leadin':
        if len(rest) < 2:
            print('colour leadin: <film> <master.wav>'); return 2
        r = lead_in(rest[0], rest[1])
        print(json.dumps(r) if as_json else '  %s  %s' % ('PASS' if r['ok'] else 'FAIL', r['note']))
        return 0 if r['ok'] else 1
    print('colour: unknown command %r (probe, args, head, scale, finish, enc, twin, chart, roundtrip, leadin, --selftest)' % cmd)
    return 2


# ------------------------------------------------------------------------------------------------ selftest
def selftest():
    import hashlib, shutil, tempfile, time, wave
    t_start = time.time()
    d = tempfile.mkdtemp(prefix='colour_selftest_')
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    p = lambda n: os.path.join(d, n)
    try:
        # ---- the strings: what an encode is handed
        j, r, e = vf('jpeg', 1920, 1080), vf('rgb'), enc(4)
        t(j == 'colorspace=ispace=bt470bg:irange=pc:space=bt709:range=tv:iprimaries=bt709:primaries=bt709:itrc=bt709:trc=bt709:format=yuv420p,'
               'scale=1920:1080:flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:out_color_matrix=bt709:out_range=tv,'
               'format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv',
          'jpeg frames: matrix and range change, a size guard, format, tags')
        t(r == 'scale=flags=lanczos+accurate_rnd+full_chroma_int:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p,' + TAGS
          and vf('rgb', 1280, 720).startswith('scale=1280:720:flags=lanczos+accurate_rnd'), 'rgb frames: one scaler call converts (and resizes)')
        on = {'matrix': 'bt709', 'primaries': 'bt709', 'transfer': 'bt709', 'range': 'tv', 'pix_fmt': 'yuv420p', 'height': 1080}
        t(vf('video', tags=on) == finish() and head('video', tags=on) == 'format=yuv420p', 'a film on the policy is left alone (format and tags only)')
        t(vf('video', 1280, 720, tags=on) == scale(1280, 720) + ',' + finish(), 'a resize of a film on the policy is one scaler call')
        sd = dict(on, matrix='bt470bg', primaries=None, transfer=None)
        t(head('video', tags=sd).startswith('colorspace=ispace=bt470bg:irange=tv:space=bt709') and head('video', tags=dict(on, range='pc')).startswith('colorspace=ispace=bt709:irange=pc:'),
          'a film with the SD matrix, or full range, is converted')
        t(head('video', tags={'pix_fmt': 'yuv420p'}).startswith('colorspace=ispace=bt470bg:irange=tv') and head('video', tags={'pix_fmt': 'yuvj420p'}).startswith('colorspace=ispace=bt470bg:irange=pc'),
          'an untagged stream is read as ffmpeg reads it (BT.601; full range only for the yuvj formats)')
        t(head('video', tags={'pix_fmt': 'gbrp'}).startswith('scale=flags=') and head('video', tags={'pix_fmt': 'rgb24'}) == head('rgb') and 'yuva420p' in head('rgb', fmt='yuva420p'),
          'an RGB file takes the rgb path; an overlay can keep its alpha')
        odd = dict(sd, width=641, height=361)
        t(head('video', tags=odd) == 'scale=flags=lanczos+accurate_rnd+full_chroma_int:in_color_matrix=bt601:in_range=tv:out_color_matrix=bt709:out_range=tv,format=yuv420p'
          and vf('video', 1280, 720, tags=odd).startswith('scale=1280:720:flags=lanczos+') and vf('video', 1280, 720, tags=odd).endswith('format=yuv420p,' + TAGS)
          and head('video', tags=dict(on, width=641, height=361)) == 'format=yuv420p' and head('video', tags=dict(sd, width=640, height=360)).startswith('colorspace='),
          'a film with an odd width or height is converted by the scaler (the colorspace filter takes even sizes only)')

        def refuses(fn):
            try:
                fn(); return ''
            except ValueError as ex:
                return str(ex)
        t('ingest' in refuses(lambda: head('video', tags=dict(on, matrix='bt2020nc'))) and 'ingest' in refuses(lambda: head('video', tags=dict(on, transfer='arib-std-b67')))
          and 'unknown input kind' in refuses(lambda: head('film')) and 'src=' in refuses(lambda: head('video')), 'wide gamut, HDR, an unknown kind and a video with no input are refused')
        every = [j, r, vf('rgb', 640, 360), vf('video', 1280, 720, tags=on), scale(960, -2), scale(1080, 1920, extra='force_original_aspect_ratio=increase'), head('rgb', fmt='yuva420p')]
        t(all('accurate_rnd' in part for s in every for part in s.split(',') if part.startswith('scale=')), 'every scaler call asks for accurate rounding')
        t(scale(1080, 1920, extra='force_original_aspect_ratio=increase').endswith(':force_original_aspect_ratio=increase') and scale(960, -2).startswith('scale=960:-2:flags=lanczos+'),
          'scale() passes sizes, expressions and extra options through')
        t(e == ['-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', '-threads', '4'],
          'encoder arguments: pixel format, four tags, a thread count')
        old = os.environ.get('FILM_ENCODE_THREADS')
        try:
            os.environ['FILM_ENCODE_THREADS'] = '8'; a8 = threads()
            os.environ['FILM_ENCODE_THREADS'] = 'many'; bad = threads()
            os.environ['FILM_ENCODE_THREADS'] = '0'; zero = threads()
        finally:
            if old is None: os.environ.pop('FILM_ENCODE_THREADS', None)
            else: os.environ['FILM_ENCODE_THREADS'] = old
        t((a8, bad, zero) == (8, THREADS, THREADS) and receipt()['policy'] == POLICY_ID and receipt()['threads'] == threads(),
          'the thread count is %d, or FILM_ENCODE_THREADS when it is a number from 1 to 64; receipt() records it' % THREADS)
        tw = json.loads(twin_js()[len('const COLOUR = '):-1])
        t(tw == twin() and tw['jpeg'] == head('jpeg') and tw['scale'].replace('%W', '1920').replace('%H', '1080') == scale(1920, 1080) and tw['finish'] == finish()
          and tw['enc'] == enc()[:-2] and ','.join([tw['jpeg'], tw['scale'].replace('%W', '1920').replace('%H', '1080'), tw['finish']]) == j,
          'the twin for render_frames.js is the same strings as plain data')
        t(check(on) == [] and check(dict(sd, height=1080)) == ['SD matrix (bt470bg) on a 1080-line picture', 'primaries not tagged', 'transfer not tagged']
          and check(dict(sd, height=480)) == ['matrix bt470bg', 'primaries not tagged', 'transfer not tagged'] and check(dict(on, range='pc')) == ['range pc']
          and describe(sd) == 'bt470bg/none/none/tv', 'check(): the four fields against the policy; the SD matrix on 720 lines or more is named')
        t(not hd_reading_differs(on) and hd_reading_differs(sd) and hd_reading_differs(dict(on, range='pc')) and hd_reading_differs({'pix_fmt': 'yuv420p'})
          and not hd_reading_differs({'matrix': 'bt709', 'pix_fmt': 'yuv420p'}) and hd_reading_differs({'matrix': 'bt709', 'pix_fmt': 'yuvj420p'}) and not hd_reading_differs({'pix_fmt': 'gbrp'}),
          'hd_reading_differs(): only a film whose tags are not BT.709 limited can look different in a player that ignores them')
        same, note = build_note('8.1.1'); other, note2 = build_note('6.1.1')
        t(same and not other and 'another major version' in note2 and CALIBRATED_FFMPEG in note and not build_note('')[0], 'build_note(): the measured build is named; another major version is flagged')
        t(abs(de76((255, 0, 0), (255, 0, 0))) < 1e-9 and 2.2 < de76((128, 128, 128), (134, 134, 134)) < 2.6 and abs(lab((255, 255, 255))[0] - 100) < 0.01,
          'delta-E76 in CIE Lab (white is L 100; six grey levels are about 2.4)')

        if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
            print('  note  ffmpeg / ffprobe not on PATH: the encode checks were not run (skipped)')
            print('colour selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
            return 0 if ok else 1

        # ---- the round trip: each setting gives the policy tags and the source colours in both readings
        rows = round_trip(p('rt'))
        for row in rows:
            t(row['ok'] and describe(row['tags']) == 'bt709/bt709/bt709/tv' and row['tags']['pix_fmt'] == 'yuv420p', 'round trip, %s: %s' % (row['setting'], row['detail']))
        first = rows[0]['file']
        # two more kinds of coded input the 'video' path must bring onto the policy: full range, and an RGB-coded file
        jpg0, png0 = chart_frames(p('more'), 640, 360, 12)
        full = encode_frames(png0, 'png', 'scale=flags=%s:in_range=pc:out_color_matrix=bt709:out_range=pc,format=yuv420p,setparams=colorspace=bt709:range=pc' % ROUNDING,
                             p('full.mp4'), extra=['-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_range', 'pc'])
        rgbfile = p('rgb.mkv'); _ffmpeg(['-f', 'image2pipe', '-framerate', '30', '-vcodec', 'png', '-i', '-', '-c:v', 'ffv1', '-pix_fmt', 'gbrp', rgbfile], data=png0)
        for name, src in (('a full-range film', full), ('an RGB-coded film', rgbfile)):
            tin = probe(src)
            m = measure_chart(encode_video(src, vf('video', tags=tin), p('from_%s.mp4' % os.path.basename(src))), 0.2)
            okm, dm = judge_chart(m)
            t(okm and check(tin) != [], 'round trip, %s (%s %s in): %s' % (name, describe(tin), tin['pix_fmt'], dm))
        # an odd-sized BT.601 file: the colorspace filter refuses it, so the 'video' path must hand out the scaler
        oddfile = p('odd.mkv')
        _ffmpeg(['-f', 'image2pipe', '-framerate', '30', '-vcodec', 'png', '-i', '-', '-vf', 'scale=641:361:flags=neighbor+%s:in_range=pc:out_color_matrix=bt601:out_range=tv,format=yuv444p,'
                 'setparams=colorspace=bt470bg:range=tv' % ROUNDING, '-c:v', 'ffv1', '-pix_fmt', 'yuv444p', '-colorspace', 'bt470bg', '-color_range', 'tv', oddfile], data=png0)
        tin = probe(oddfile)
        m = measure_chart(encode_video(oddfile, vf('video', 640, 360, src=oddfile), p('from_odd.mp4')), 0.2)
        okm, dm = judge_chart(m)
        t(okm and (tin['width'], tin['height']) == (641, 361) and tin['matrix'] in SD_MATRICES and vf('video', 640, 360, src=oddfile).startswith('scale=640:360:'),
          'round trip, an odd-sized film (%dx%d %s in, resized to 640x360): %s' % (tin['width'], tin['height'], describe(tin), dm))

        # ---- fixtures that must fail: the 5.2.6 arguments, and a film that was only re-tagged
        jpg, png = chart_frames(p('hd'), 1280, 720, 12)
        lvf, largs = legacy_526(1280, 720)
        legacy = encode_frames(jpg, 'mjpeg', lvf, p('legacy.mp4'), extra=largs)
        ml = measure_chart(legacy, 0.2); okl, why = judge_chart(ml)
        t(not okl and ml['tags']['matrix'] in SD_MATRICES and ml['tags']['primaries'] is None and ml['de_hd'] > 10 and ml['between'] > 10
          and 'SD matrix' in why and 'read as HD' in why, 'the 5.2.6 arguments: %s, %.2f from the source by its tags, %.1f in a player that assumes HD (%s)'
          % (describe(ml['tags']), ml['de_tags'], ml['de_hd'], 'green %s shown as %s' % (ml['worst'][1], ml['worst'][2]) if ml['worst'][0] == 'green' else ml['worst'][0]))
        retag = encode_frames(jpg, 'mjpeg', lvf + ',' + TAGS, p('retagged.mp4'), extra=enc())
        mr = measure_chart(retag, 0.2); okr, whyr = judge_chart(mr)
        t(describe(mr['tags']) == 'bt709/bt709/bt709/tv' and ((not okr and mr['between'] < 0.01 and mr['de_tags'] > 5) or (okr and mr['de_tags'] <= DE_SOURCE)),
          'tags alone on the old chain: %s' % ('the tags pass and the colours are %.1f off in both readings: re-tagging is not a fix' % mr['de_tags'] if not okr
                                               else 'this build converted the picture to match the tags (%.2f)' % mr['de_tags']))
        args_only = encode_frames(png, 'png', head('rgb'), p('args_only.mp4'))
        ta = probe(args_only)
        t(ta['matrix'] == 'bt709' and ta['range'] == 'tv', 'encoder arguments without finish(): %s%s' % (describe(ta), '' if ta['primaries'] else
                                                                                                         ' (this build takes primaries and transfer from the frames, so the tag filter is needed)'))

        # ---- stream copies keep the tags
        mux = p('copy.mp4'); _ffmpeg(['-i', first, '-c', 'copy', '-movflags', '+faststart', mux])
        listed = first.replace('\\', '/').replace("'", "'\\''")
        with open(p('list.txt'), 'w', encoding='utf-8') as fh:
            fh.write("file '%s'\nduration 1.000000\nfile '%s'\nduration 1.000000\n" % (listed, listed))
        cat = p('concat.mp4'); _ffmpeg(['-f', 'concat', '-safe', '0', '-i', p('list.txt'), '-c', 'copy', '-movflags', '+faststart', cat])
        t(check(probe(mux)) == [] and check(probe(cat)) == [], 'a stream copy and a concat copy keep the four tags')

        # ---- the pinned thread count gives the same bytes twice
        def md5(f):
            with open(f, 'rb') as fh:
                return hashlib.md5(fh.read()).hexdigest()
        a, b = encode_frames(jpg0, 'mjpeg', vf('jpeg', 640, 360), p('th_a.mp4')), encode_frames(jpg0, 'mjpeg', vf('jpeg', 640, 360), p('th_b.mp4'))
        c = encode_frames(jpg0, 'mjpeg', vf('jpeg', 640, 360), p('th_c.mp4'), extra=enc(1))
        t(md5(a) == md5(b), 'two encodes with the pinned thread count are byte-identical%s' % ('; one thread gives other bytes' if md5(c) != md5(a) else '; one thread gave the same bytes at this size'))

        # ---- the size guard is a no-op at the same size
        h1 = _ffmpeg(['-f', 'image2pipe', '-framerate', '30', '-vcodec', 'mjpeg', '-i', '-', '-vf', head('jpeg') + ',' + finish(), '-f', 'framemd5', '-'], data=jpg0).stdout
        h2 = _ffmpeg(['-f', 'image2pipe', '-framerate', '30', '-vcodec', 'mjpeg', '-i', '-', '-vf', vf('jpeg', 640, 360), '-f', 'framemd5', '-'], data=jpg0).stdout
        t(h1 == h2 and h1.count(b'\n') > 12, 'scale() to the size the picture already has changes no frame')

        # ---- an RGBA picture laid over the film at an odd position: on its exact pixel
        plate = p('plate.mp4')
        _ffmpeg(['-f', 'lavfi', '-i', 'color=c=0x204A56:s=64x36:r=10,format=rgb24', '-frames:v', '3', '-vf', vf('rgb'), '-c:v', 'libx264', '-crf', '4'] + enc() + [plate])

        def laid(chain, at_x, at_y, out):
            _ffmpeg(['-i', plate, '-f', 'lavfi', '-i', 'color=c=white:s=6x4:r=10,format=rgba', '-filter_complex',
                     '[1:v]%s[c];[0:v]%s[m];[m][c]overlay=%d:%d:format=yuv420:shortest=1,%s[v]' % (chain, head('video', src=plate), at_x, at_y, finish()),
                     '-map', '[v]', '-frames:v', '1', '-c:v', 'libx264', '-crf', '4'] + enc() + [out])
            g = _grab(out, [(None, 'format=gray', 1)], (64, 36))[0]
            lit = [(i % 64, i // 64) for i, v in enumerate(g) if v > 128]
            return (min(q[0] for q in lit), min(q[1] for q in lit), max(q[0] for q in lit), max(q[1] for q in lit)) if lit else None
        ovl, ex, ey = overlay_rgba(11, 7)
        exact, plain = laid(ovl, ex, ey, p('laid.mp4')), laid(head('rgb', fmt='yuva420p'), 11, 7, p('laid_plain.mp4'))
        t(exact == (11, 7, 16, 10) and (ex, ey) == (10, 6) and overlay_rgba(10, 6)[1:] == (10, 6) and 'yuva420p' in ovl and check(probe(p('laid.mp4'))) == [],
          'overlay_rgba(): a 6x4 picture asked for at (11, 7) covers x 11-16, y 7-10%s' % ('; handed to ffmpeg as it is, it starts at %s' % (plain[:2],) if plain and plain != exact else ''))

        # ---- edge strips: cards at the three widths through scale(), then fixtures that must and must not trigger
        card = p('card.mp4')
        _ffmpeg(['-f', 'lavfi', '-i', 'color=c=0xE9F3F9:s=1920x1080:r=10,format=rgb24', '-frames:v', '6', '-vf', vf('rgb'), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14'] + enc() + [card])
        got = []
        for wd in (1000, 1080, 1112):
            out = encode_video(card, vf('video', wd, -2, tags=on), p('w%d.mp4' % wd), preset='veryfast')
            es = edge_strips(out)
            got.append((wd, es['size'], es['right'], es['bottom']))
        t(all(g[2] == 'clean' and g[3] == 'clean' and g[1][0] == g[0] for g in got), 'cards at 1000, 1080 and 1112 wide through scale(): no dead strip (%s)' % ', '.join('%dx%d' % g[1] for g in got))
        card = p('w1080.mp4')                         # the fixtures below are cut from the 1080-wide card
        dead = encode_video(card, 'drawbox=x=iw-8:y=0:w=8:h=ih:color=black:t=fill,drawbox=x=0:y=ih-8:w=iw:h=8:color=black:t=fill,' + finish(), p('dead.mp4'), preset='veryfast')
        es = edge_strips(dead)
        t(es['right'] == 'strip' and es['bottom'] == 'strip', 'a card with 8 black columns and rows at the edge is flagged (right %s, bottom %s)' % (es['frames'][0]['right_luma'], es['frames'][0]['bottom_luma']))
        bars = encode_video(card, 'drawbox=x=iw-40:y=0:w=40:h=ih:color=black:t=fill,' + finish(), p('bars.mp4'), preset='veryfast')
        navy = p('navy.mp4'); _ffmpeg(['-f', 'lavfi', '-i', 'color=c=0x05161C:s=640x360:r=10,format=rgb24', '-frames:v', '6', '-vf', vf('rgb'), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14'] + enc() + [navy])
        blk = p('black.mp4'); _ffmpeg(['-f', 'lavfi', '-i', 'color=c=black:s=640x360:r=10,format=rgb24', '-frames:v', '6', '-vf', vf('rgb'), '-c:v', 'libx264', '-preset', 'veryfast'] + enc() + [blk])
        eb, en, ek = edge_strips(bars), edge_strips(navy), edge_strips(blk)
        t(eb['right'] == 'dark' and eb['bottom'] == 'clean' and en['right'] == 'clean' and en['bottom'] == 'clean' and ek['right'] == 'dark' and ek['bottom'] == 'dark',
          'a 40-pixel pillar bar, a dark navy plate (luma %s) and a black film are not flagged' % (en['frames'][0]['right_luma'][0],))
        fade = encode_video(card, "drawbox=x=iw-8:y=0:w=8:h=ih:color=black:t=fill:enable='lt(t,0.25)'," + finish(), p('fade.mp4'), preset='veryfast')
        ef = edge_strips(fade)
        t(ef['right'] == 'clean' and [fr['right'] for fr in ef['frames']].count('strip') >= 1, 'a strip that is black on one frame and carries picture on another is not a dead strip')
        tiny = p('tiny.mp4'); _ffmpeg(['-f', 'lavfi', '-i', 'color=c=black:s=24x24:r=10,format=rgb24', '-frames:v', '3', '-vf', vf('rgb'), '-c:v', 'libx264'] + enc() + [tiny])
        et = edge_strips(tiny)
        t(et.get('small') is True and et['right'] == 'clean' and et['frames'] == [], 'a picture under 32 pixels a side is not judged')

        # ---- reading frames: a rotation tag changes no frame size; a file name the console code page cannot decode fails quietly
        rot = p('rotated.mp4')
        try:
            _ffmpeg(['-display_rotation', '90', '-i', first, '-c', 'copy', rot])
        except RuntimeError:
            rot = None                                # a build without -display_rotation: nothing to test
        if rot:
            two = _grab(rot, [(0.1, 'format=gray', 1), (0.6, 'format=gray', 1)], (640, 360))
            alone = _run(['ffmpeg', '-nostdin', '-v', 'error', '-noautorotate', '-ss', '0.600', '-i', rot, '-frames:v', '1', '-vf', 'format=gray', '-f', 'rawvideo', '-']).stdout
            t(two[0] is not None and len(alone) >= 640 * 360 and two[1] == alone[:640 * 360], 'a file with a rotation tag: every frame of one read arrives unrotated, at the size ffprobe reports')
        else:
            print('  note  this ffmpeg has no -display_rotation: the rotation check was not run (skipped)')
        import threading
        crashed, hook = [], threading.excepthook
        threading.excepthook = lambda a: crashed.append(a)
        try:
            probe(p(''.join(map(chr, (0x306a, 0x3044, 0x30d5, 0x30a3, 0x30eb, 0x30e0))) + '.mp4'))      # a name whose UTF-8 form holds bytes cp1252 does not define
            said_no = ''
        except RuntimeError as ex:
            said_no = str(ex)
        finally:
            threading.excepthook = hook
        t(not crashed and 'could not read a video stream' in said_no, 'a missing file with a name outside the console code page is refused by name, with no decoding error')

        # ---- the lead-in check: a tone from the first sample, an encode that fades in, a silent open
        sr, n = 48000, 48000
        def wav(path, fn):
            with wave.open(path, 'wb') as w_:
                w_.setnchannels(2); w_.setsampwidth(2); w_.setframerate(sr)
                w_.writeframes(b''.join(int(max(-32767, min(32767, fn(i) * 32767))).to_bytes(2, 'little', signed=True) * 2 for i in range(n)))
            return path
        tone = wav(p('tone.wav'), lambda i: 0.4 * math.sin(2 * math.pi * 330 * i / sr) + 0.2 * math.sin(2 * math.pi * 495 * i / sr))
        quiet = wav(p('quiet.wav'), lambda i: 0.0 if i < 14400 else 0.4 * math.sin(2 * math.pi * 330 * i / sr))
        vid = p('v.mp4'); _ffmpeg(['-f', 'lavfi', '-i', 'color=c=0x204A56:s=320x180:r=30,format=rgb24', '-t', '1', '-vf', vf('rgb'), '-c:v', 'libx264', '-preset', 'veryfast'] + enc() + [vid])
        muxed = lambda audio, out, af=None: _ffmpeg(['-i', vid, '-i', audio, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy'] + (['-af', af] if af else []) +
                                                    ['-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2', '-t', '1.000000', out]) and out
        good = lead_in(muxed(tone, p('a_good.mp4')), tone)
        weak = lead_in(muxed(tone, p('a_weak.mp4'), 'afade=t=in:st=0:d=0.2'), tone)
        hush = lead_in(muxed(quiet, p('a_quiet.mp4')), quiet)
        t(good['ok'] and abs(good['delta_db']) <= LEAD_DB and not weak['ok'] and weak['delta_db'] < -3 and hush['ok'] and hush['delta_db'] is None and 'silence' in hush['note']
          and not lead_in(vid, tone)['ok'], 'lead-in: a tone from the first sample %+.2f dB (pass), a faded-in encode %+.1f dB (fail), a silent open passes, no sound fails'
          % (good['delta_db'], weak['delta_db']))
        import random
        rnd = random.Random(7)
        hiss = wav(p('hiss.wav'), lambda i: 0.05 * rnd.uniform(-1, 1))
        wide = lead_in(_ffmpeg(['-i', vid, '-i', hiss, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2', '-t', '1.000000', p('a_hiss.mp4')])
                       and p('a_hiss.mp4'), hiss)
        t(wide['ok'] and abs(wide['delta_db']) <= LEAD_DB, 'lead-in: an opening of white noise at 192k %+.2f dB (pass: the level is taken below the encoder\'s band limit)' % wide['delta_db'])

        # ---- the command line
        import contextlib, io
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            codes = (main(['probe', first, '--json']), main(['probe', legacy]), main(['args', 'video']), main(['nonsense']), main(['args', 'jpeg', '--w', '1920', '--h', '1080']), main(['twin']))
            said.write('<pieces>')
            codes += (main(['head', 'video', '--src', legacy]), main(['scale', '1080', '-2', '--extra', 'force_original_aspect_ratio=decrease']), main(['finish']), main(['enc']),
                      main(['args', 'video', '--src', first, '--w', '1280', '--h', '720', '--json']))
        said = said.getvalue()
        pieces = said.split('<pieces>')[1].split('\n')
        t(codes == (0, 1, 2, 2, 0, 0, 0, 0, 0, 0, 0) and 'SD matrix (bt470bg) on a 720-line picture' in said and twin_js() in said and '-vf ' + j + ' ' + ' '.join(enc()) in said,
          'CLI: probe exits 0 on the policy and 1 off it with the reason; a bad call exits 2; args and twin print')
        t(pieces[0] == head('video', src=legacy) and pieces[1] == scale(1080, -2, extra='force_original_aspect_ratio=decrease') and pieces[2] == finish() and pieces[3] == ' '.join(enc())
          and json.loads(pieces[4]) == {'policy': POLICY_ID, 'head': 'format=yuv420p', 'scale': scale(1280, 720), 'finish': finish(), 'vf': vf('video', 1280, 720, src=first), 'enc': enc()},
          'CLI: head, scale, finish and enc print one piece each; args --json carries them all')
        v = ffmpeg_version()
        t(bool(v) and re.match(r'^\d+(\.\d+)*$', v) is not None, 'ffmpeg %s (%s)' % (v, build_note()[1].split('; ')[-1]))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('colour selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
