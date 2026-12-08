# -*- coding: utf-8 -*-
"""review_sheets.py - the finished film on three kinds of sheet: every beat, every cut, the beats at phone width (v5.3).

    python tools/review_sheets.py [FILM] [--project DIR] [--out out/review] [--shots I-J | --range A,B]
                                  [--sync beat|all|none] [--json]
    python tools/review_sheets.py --selftest
    exit 0 ok · 1 findings (a frame could not be read, no timeline, nothing to show) · 2 usage

FILM is the finished film (film.json "output" when it is not given). The times come from out/timeline.json, which
export_timeline.js writes at every build. The tool needs ffmpeg and ffprobe and nothing else: no browser and no imaging
package. Frames are taken from the film by frame number, tiled and labelled here, and written as JPEG by ffmpeg.

  beat sheet    out/review/sheets/beats_NN.jpg   every shot and every recreated segment 0.3 s after it starts and, when it
                                                 is longer than 1.5 s, at its midpoint; plus the sync points flagged as a
                                                 beat. 24 frames a sheet, each labelled with its id and its time.
  cut strips    out/review/sheets/cuts_NN.jpg    one row for every cut and seam: the frames at -0.2, -0.1, 0, +0.1 and
                                                 +0.2 s, where 0 is the first frame after the cut. The row names the
                                                 seam and its technique. Twelve cuts a sheet. A shot edge that the
                                                 timeline lists neither as a cut nor as a seam gets a row too, marked
                                                 "(shot edge)": it is a join in the picture all the same.
  phone sheet   out/review/sheets/phone_NN.jpg   the beat frames scaled with an area filter to 360 px wide, one column:
                                                 what a phone held upright shows. Twelve frames a sheet.
  index         out/review/review.json           every frame and every cut with its time, its frame number and its box on
                                                 its sheet, so a review pack can show one strip or one frame.

A segment is a stretch between two neighbouring cuts or shot edges: a shot when a footage shot covers it (its id is the
clip name), a recreated segment otherwise (the id of the hold declared for it, else `open`, `close` or `cardN`). Recreated
segments that follow one another with no cut between them are told apart by the holds the scene declares (FILM.holds).
Labels on the sheets are drawn in printable ASCII; any other character of an id is shown as `?` (the index keeps the id).

Sync points. The scene publishes sync points for sound cues (a block landing, a stamp). One that carries "beat": true in
out/timeline.json, or whose kind is "beat", gets a frame on the beat sheet. `--sync all` adds every sync point,
`--sync none` leaves them out.

Claims on a phone. When out/qa/claim_legible.json exists (the `claim legible` gate writes it), every claim whose verdict
is `small` is marked on the phone sheet: the frame at the time the gate read it is added if no beat frame is there
already, and an accent bar under it names the claim and its type size at phone width. Without the file nothing is marked.

The poster. When tools/poster.py has written a poster for this film (<film>_poster.json beside it) and the film has not
been built again since, the poster's frame is the first row of the phone sheet, labelled POSTER: it is what a feed
shows before anybody presses play. A span and a review patch get no such row.

A span. Given a file that tools/span.py rendered, the sheets cover its range only and go to a folder beside it
(<span>_sheets/), so they never replace the film's own sheets. The sheets of a review patch go beside the patch too.

The same film and the same timeline give the same bytes on every run: no clock, no random value, sorted keys.
"""
import json, math, os, re, shutil, subprocess, sys, tempfile

BEAT_W, CUT_W, PHONE_W = 480, 384, 360               # tile widths; the height follows the film's shape
BEAT_COLS, BEAT_ROWS = 4, 6                          # 24 beat frames a sheet
CUTS_PER_SHEET, PHONE_PER_SHEET = 12, 12
START_IN, MID_MIN = 0.3, 1.5                         # a segment's first still, and the length from which it gets a second
CUT_OFFSETS = (-0.2, -0.1, 0.0, 0.1, 0.2)            # seconds around the first frame after a cut
BATCH, DECODER_THREADS = 6, 2                        # frames read by one ffmpeg process, each with a decoder of its own (see grab())
JPEG_Q = 3
BAR, FOOT, GAP = 24, 22, 6                           # label bar, the bar under a cut tile, space between rows
GROUND, PLATE, INK, ACCENT, QUIET = (5, 22, 28), (8, 42, 52), (233, 243, 249), (229, 107, 94), (129, 169, 171)
SYNC_MODES = ('beat', 'all', 'none')
VIDEO_EXT = ('.mp4', '.mov', '.mkv', '.webm')

# A 5 x 7 dot face drawn for these sheets: a label reads the same on every machine, and no font file is needed.
_GLYPHS = {
    ' ': '...../...../...../...../...../...../.....', '!': '..#../..#../..#../..#../..#../...../..#..',
    '"': '.#.#./.#.#./.#.#./...../...../...../.....', '#': '.#.#./.#.#./#####/.#.#./#####/.#.#./.#.#.',
    '$': '..#../.####/#.#../.###./..#.#/####./..#..', '%': '##..#/##..#/...#./..#../.#.../#..##/#..##',
    '&': '.##../#..#./#.#../.#.../#.#.#/#..#./.##.#', "'": '..#../..#../..#../...../...../...../.....',
    '(': '...#./..#../.#.../.#.../.#.../..#../...#.', ')': '.#.../..#../...#./...#./...#./..#../.#...',
    '*': '...../..#../#.#.#/.###./#.#.#/..#../.....', '+': '...../..#../..#../#####/..#../..#../.....',
    ',': '...../...../...../...../..##./..#../.#...', '-': '...../...../...../#####/...../...../.....',
    '.': '...../...../...../...../...../.##../.##..', '/': '....#/....#/...#./..#../.#.../#..../#....',
    '0': '.###./#...#/#..##/#.#.#/##..#/#...#/.###.', '1': '..#../.##../..#../..#../..#../..#../.###.',
    '2': '.###./#...#/....#/...#./..#../.#.../#####', '3': '#####/...#./..#../...#./....#/#...#/.###.',
    '4': '...#./..##./.#.#./#..#./#####/...#./...#.', '5': '#####/#..../####./....#/....#/#...#/.###.',
    '6': '..##./.#.../#..../####./#...#/#...#/.###.', '7': '#####/....#/...#./..#../.#.../.#.../.#...',
    '8': '.###./#...#/#...#/.###./#...#/#...#/.###.', '9': '.###./#...#/#...#/.####/....#/...#./.##..',
    ':': '...../.##../.##../...../.##../.##../.....', ';': '...../.##../.##../...../.##../..#../.#...',
    '<': '...#./..#../.#.../#..../.#.../..#../...#.', '=': '...../...../#####/...../#####/...../.....',
    '>': '.#.../..#../...#./....#/...#./..#../.#...', '?': '.###./#...#/....#/...#./..#../...../..#..',
    '@': '.###./#...#/#.###/#.#.#/#.###/#..../.####', 'A': '.###./#...#/#...#/#####/#...#/#...#/#...#',
    'B': '####./#...#/#...#/####./#...#/#...#/####.', 'C': '.###./#...#/#..../#..../#..../#...#/.###.',
    'D': '###../#..#./#...#/#...#/#...#/#..#./###..', 'E': '#####/#..../#..../####./#..../#..../#####',
    'F': '#####/#..../#..../####./#..../#..../#....', 'G': '.###./#...#/#..../#.###/#...#/#...#/.####',
    'H': '#...#/#...#/#...#/#####/#...#/#...#/#...#', 'I': '.###./..#../..#../..#../..#../..#../.###.',
    'J': '..###/...#./...#./...#./...#./#..#./.##..', 'K': '#...#/#..#./#.#../##.../#.#../#..#./#...#',
    'L': '#..../#..../#..../#..../#..../#..../#####', 'M': '#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#',
    'N': '#...#/##..#/#.#.#/#..##/#...#/#...#/#...#', 'O': '.###./#...#/#...#/#...#/#...#/#...#/.###.',
    'P': '####./#...#/#...#/####./#..../#..../#....', 'Q': '.###./#...#/#...#/#...#/#.#.#/#..#./.##.#',
    'R': '####./#...#/#...#/####./#.#../#..#./#...#', 'S': '.####/#..../#..../.###./....#/....#/####.',
    'T': '#####/..#../..#../..#../..#../..#../..#..', 'U': '#...#/#...#/#...#/#...#/#...#/#...#/.###.',
    'V': '#...#/#...#/#...#/#...#/#...#/.#.#./..#..', 'W': '#...#/#...#/#...#/#.#.#/#.#.#/##.##/#...#',
    'X': '#...#/#...#/.#.#./..#../.#.#./#...#/#...#', 'Y': '#...#/#...#/.#.#./..#../..#../..#../..#..',
    'Z': '#####/....#/...#./..#../.#.../#..../#####', '[': '.###./.#.../.#.../.#.../.#.../.#.../.###.',
    '\\': '#..../#..../.#.../..#../...#./....#/....#', ']': '.###./...#./...#./...#./...#./...#./.###.',
    '^': '..#../.#.#./#...#/...../...../...../.....', '_': '...../...../...../...../...../...../#####',
    '`': '.#.../..#../...#./...../...../...../.....', 'a': '...../...../.###./....#/.####/#...#/.####',
    'b': '#..../#..../#.##./##..#/#...#/#...#/####.', 'c': '...../...../.###./#..../#..../#...#/.###.',
    'd': '....#/....#/.##.#/#..##/#...#/#...#/.####', 'e': '...../...../.###./#...#/#####/#..../.###.',
    'f': '..##./.#..#/.#.../###../.#.../.#.../.#...', 'g': '...../...../.####/#...#/.####/....#/.###.',
    'h': '#..../#..../#.##./##..#/#...#/#...#/#...#', 'i': '..#../...../.##../..#../..#../..#../.###.',
    'j': '...#./...../..##./...#./...#./#..#./.##..', 'k': '#..../#..../#..#./#.#../##.../#.#../#..#.',
    'l': '.##../..#../..#../..#../..#../..#../.###.', 'm': '...../...../##.#./#.#.#/#.#.#/#...#/#...#',
    'n': '...../...../#.##./##..#/#...#/#...#/#...#', 'o': '...../...../.###./#...#/#...#/#...#/.###.',
    'p': '...../...../####./#...#/####./#..../#....', 'q': '...../...../.####/#...#/.####/....#/....#',
    'r': '...../...../#.##./##..#/#..../#..../#....', 's': '...../...../.####/#..../.###./....#/####.',
    't': '.#.../.#.../###../.#.../.#.../.#..#/..##.', 'u': '...../...../#...#/#...#/#...#/#..##/.##.#',
    'v': '...../...../#...#/#...#/#...#/.#.#./..#..', 'w': '...../...../#...#/#...#/#.#.#/#.#.#/.#.#.',
    'x': '...../...../#...#/.#.#./..#../.#.#./#...#', 'y': '...../...../#...#/#...#/.####/....#/.###.',
    'z': '...../...../#####/...#./..#../.#.../#####', '{': '...#./..#../..#../.#.../..#../..#../...#.',
    '|': '..#../..#../..#../..#../..#../..#../..#..', '}': '.#.../..#../..#../...#./..#../..#../.#...',
    '~': '...../...../.#.../#.#.#/...#./...../.....',
}
FONT = {ch: tuple(int(row.replace('.', '0').replace('#', '1'), 2) for row in rows.split('/')) for ch, rows in _GLYPHS.items()}
_PLAIN = {'·': '.', '–': '-', '—': '-', '→': '>', '×': 'x', '‘': "'", '’': "'", '“': '"', '”': '"',
          '…': '...', '\t': ' ', '\n': ' '}


# ------------------------------------------------------------------------------------------------ drawing
def plain(s):
    """A label in the characters the dot face has: a few common marks are replaced, anything else becomes '?'."""
    out = []
    for ch in str(s):
        ch = _PLAIN.get(ch, ch)
        out.append(ch if all(c in FONT for c in ch) else '?')
    return ''.join(out)


def fit(s, n):
    """`s` in at most n characters; a cut label ends in '..'."""
    s = plain(s)
    if n <= 0:
        return ''
    return s if len(s) <= n else (s[:max(0, n - 2)] + '..')[:n]


def text_width(s, scale=2):
    return len(plain(s)) * 6 * scale


class Canvas:
    """An RGB picture held as bytes: fill a box, lay a tile, write a label."""

    def __init__(self, w, h, colour=GROUND):
        self.w, self.h = int(w), int(h)
        self.px = bytearray(bytes(colour) * (self.w * self.h))

    def rect(self, x, y, w, h, colour):
        x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(self.w, int(x + w)), min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(colour) * (x1 - x0)
        for yy in range(y0, y1):
            o = (yy * self.w + x0) * 3
            self.px[o:o + len(row)] = row

    def paste(self, rgb, w, h, x, y):
        """An RGB24 tile of w x h with its top left corner at (x, y). The tile must lie inside the canvas."""
        if rgb is None or len(rgb) < w * h * 3 or x < 0 or y < 0 or x + w > self.w or y + h > self.h:
            return False
        line = w * 3
        for yy in range(h):
            o = ((y + yy) * self.w + x) * 3
            self.px[o:o + line] = rgb[yy * line:(yy + 1) * line]
        return True

    def text(self, x, y, s, colour=INK, scale=2, max_w=None):
        """Write `s` with its top left corner at (x, y); returns the x after the last character."""
        s = plain(s)
        if max_w is not None:
            s = fit(s, int(max_w) // (6 * scale))
        for i, ch in enumerate(s):
            gx = x + i * 6 * scale
            for r, bits in enumerate(FONT.get(ch, FONT['?'])):
                c = 0
                while c < 5:                                     # one box for each run of dots in the row
                    if bits & (16 >> c):
                        c1 = c
                        while c1 < 5 and bits & (16 >> c1):
                            c1 += 1
                        self.rect(gx + c * scale, y + r * scale, (c1 - c) * scale, scale, colour)
                        c = c1
                    else:
                        c += 1
        return x + len(s) * 6 * scale

    def label(self, x, y, w, s, ground=PLATE, colour=INK, h=BAR, scale=2):
        """A bar of w x h with `s` in it, cut to fit."""
        self.rect(x, y, w, h, ground)
        self.text(x + 6, y + (h - 7 * scale) // 2, s, colour, scale, max_w=w - 10)


def save_jpeg(canvas, path):
    """The canvas as a JPEG. ffmpeg writes it; -bitexact leaves the encoder's version out of the file."""
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (canvas.w, canvas.h), '-i', '-',
                        '-frames:v', '1', '-q:v', str(JPEG_Q), '-pix_fmt', 'yuvj420p', '-bitexact', path], input=bytes(canvas.px), capture_output=True)
    if r.returncode != 0 or not os.path.exists(path):
        raise RuntimeError('ffmpeg could not write %s: %s' % (os.path.basename(path), r.stderr.decode('utf-8', 'replace').strip()[-200:]))
    return path


# ------------------------------------------------------------------------------------------------ the film and its frames
def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _even(v):
    return max(2, int(round(v / 2.0)) * 2)


def nearest(x):
    """Round half away from zero, the same for every frame rate (round() sends 2.5 to 2 and 3.5 to 4)."""
    return int(math.floor(abs(x) + 0.5)) * (1 if x >= 0 else -1)


def first_frame_at(t, fps):
    """The first frame whose time is at or after t: the frame a cut at t lands on."""
    return int(math.ceil(float(t) * fps - 1e-6))


def probe(film):
    """{'w', 'h', 'fps', 'frames', 'seconds'} of the first video stream."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,r_frame_rate,nb_frames:format=duration',
                        '-of', 'json', film], capture_output=True)
    try:
        doc = json.loads(r.stdout.decode('utf-8', 'replace'))
        s = doc['streams'][0]
        num, den = (s.get('r_frame_rate') or '30/1').split('/')
        fps = float(num) / float(den or 1)
        dur = float((doc.get('format') or {}).get('duration') or 0)
        frames = int(s['nb_frames']) if str(s.get('nb_frames') or '').isdigit() else int(round(dur * fps))
        return {'w': int(s['width']), 'h': int(s['height']), 'fps': fps, 'frames': frames, 'seconds': frames / fps if fps else dur}
    except (ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        raise RuntimeError('ffprobe could not read a video stream in %s' % os.path.basename(str(film)))


def grab(film, wanted, fps, work):
    """Frames of the film by frame number. wanted = [(frame, key, w, h, flags)]; returns {(frame, key): RGB24 bytes or None}.
    One seek per distinct frame, placed half a frame before it so the frame asked for is the first one decoded; up to
    BATCH frames in one ffmpeg process, each frame scaled once for every size asked of it.
    Every frame is an input with a decoder of its own, so the batch size and the decoder's thread count set the memory
    the process needs. Measured on a four-minute 1080p render (78 beats, 38 cuts: 268 frames to read), the same sheets
    byte for byte each time: 12 inputs with the decoder's own thread count 1.3 GB at the peak (71 s); 6 inputs with two
    threads each 265 MB (46 to 51 s); 4 inputs with two threads 185 MB (56 to 62 s); 4 inputs with one thread 155 MB
    (70 to 81 s). Hence BATCH = 6 and DECODER_THREADS = 2."""
    by_frame = {}
    for k, key, w, h, flags in wanted:
        sizes = by_frame.setdefault(int(k), [])
        if not any(s[0] == key for s in sizes):                   # two cuts close together share frames: each is read once
            sizes.append((key, int(w), int(h), flags))
    got = {}
    frames = sorted(by_frame)

    def run(batch):
        cmd, outs = ['ffmpeg', '-nostdin', '-v', 'error', '-y'], []
        for k in batch:
            cmd += ['-noautorotate', '-threads', str(DECODER_THREADS)] + (['-ss', '%.6f' % ((k - 0.5) / fps)] if k > 0 else []) + ['-i', film]
        for i, k in enumerate(batch):
            for key, w, h, flags in by_frame[k]:
                path = os.path.join(work, 'f%d_%s.raw' % (k, key))
                outs.append((k, key, w, h, path))
                cmd += ['-map', '%d:v:0' % i, '-frames:v', '1', '-vf', 'scale=%d:%d:flags=%s+accurate_rnd+full_chroma_int,format=rgb24' % (w, h, flags),
                        '-f', 'rawvideo', path]
        ok = subprocess.run(cmd, capture_output=True).returncode == 0
        for k, key, w, h, path in outs:
            data = None
            if os.path.exists(path):
                with open(path, 'rb') as fh:
                    data = fh.read()
                os.remove(path)
            got[(k, key)] = data if data is not None and len(data) >= w * h * 3 else None
        return ok
    for i in range(0, len(frames), BATCH):
        batch = frames[i:i + BATCH]
        if not run(batch) and len(batch) > 1:                     # one frame that cannot be read must not cost its neighbours
            for k in batch:
                if any(got.get((k, key)) is None for key, _, _, _ in by_frame[k]):
                    run([k])
    return got


# ------------------------------------------------------------------------------------------------ the plan
def segments(tl, n_frames, fps):
    """[{id, kind: 'shot' | 'card', f0, f1}] - the film between neighbouring cuts and shot edges, in frames. A recreated
    segment the scene declares as a hold (FILM.holds: id, t0, t1) is a segment of its own, also when no cut separates
    it from the next one; a hold never divides a footage shot."""
    T = n_frames / float(fps)
    cuts = sorted(float(c) for c in (tl.get('cuts') or []) if _num(c) and 0 < c < T)
    raw = sorted((s for s in (tl.get('shots') or []) if isinstance(s, dict) and _num(s.get('t0'))), key=lambda s: s['t0'])
    shots = []
    for i, s in enumerate(raw):
        t0 = float(s['t0'])
        if _num(s.get('t1')):
            t1 = float(s['t1'])
        else:                                                      # an open shot runs to the next cut or the next shot
            later = [c for c in cuts if c > t0 + 1e-6] + ([float(raw[i + 1]['t0'])] if i + 1 < len(raw) else [])
            t1 = min(later) if later else T
        if t1 > t0:
            shots.append((first_frame_at(max(0.0, t0), fps), first_frame_at(min(T, t1), fps), str(s.get('clip') or 'shot')))
    edges = set([0, n_frames] + [first_frame_at(c, fps) for c in cuts] + [f for a, b, _ in shots for f in (a, b)])
    holds = [h for h in (tl.get('holds') or []) if isinstance(h, dict) and not h.get('footage') and _num(h.get('t0')) and _num(h.get('t1')) and h.get('id')]
    near = max(1, nearest(0.1 * fps))                             # a hold edge this close to a cut is that cut, not a sliver of its own
    for f in sorted(set(first_frame_at(min(T, max(0.0, t)), fps) for h in holds for t in (float(h['t0']), float(h['t1'])))):
        if not any(a < f < b for a, b, _ in shots) and all(abs(f - e) >= near for e in edges):
            edges.add(f)
    edges = sorted(e for e in edges if 0 <= e <= n_frames)
    out, seen, cards = [], {}, 0
    for a, b in zip(edges, edges[1:]):
        if b <= a:
            continue
        mid = (a + b) / 2.0
        shot = next((s for s in shots if s[0] <= mid < s[1]), None)
        if shot:
            kind, name = 'shot', shot[2]
        else:
            kind, cards = 'card', cards + 1
            hold = next((h for h in holds if float(h['t0']) * fps <= mid < float(h['t1']) * fps), None)
            name = str(hold['id']) if hold else ('film' if (a == 0 and b == n_frames) else 'open' if a == 0 else 'close' if b == n_frames else 'card%d' % cards)
        seen[name] = seen.get(name, 0) + 1
        out.append({'id': name if seen[name] == 1 else '%s_%d' % (name, seen[name]), 'kind': kind, 'f0': a, 'f1': b})
    return out


def sync_points(tl, mode='beat'):
    """[(t, id)] of the sync points that get a frame on the beat sheet."""
    if mode == 'none':
        return []
    out = []
    for s in tl.get('sync') or []:
        if not (isinstance(s, dict) and _num(s.get('t'))):
            continue
        if mode == 'all' or s.get('beat') is True or str(s.get('kind') or '').lower() == 'beat':
            out.append((float(s['t']), str(s.get('id') or 'sync')))
    return sorted(out)


def plan_beats(tl, n_frames, fps, sync='beat', window=None):
    """[{frame, t, id, kind: 'start' | 'mid' | 'sync', segment}] sorted by frame, one row per frame (ids of rows that
    share a frame are joined). window = (f0, f1) keeps the frames inside it."""
    segs = segments(tl, n_frames, fps)
    rows = []
    lead = nearest(START_IN * fps)
    for s in segs:
        n = s['f1'] - s['f0']
        rows.append((s['f0'] + (lead if n > lead else n // 2), s['id'], 'start', s['kind']))
        if n / float(fps) > MID_MIN:
            rows.append((s['f0'] + n // 2, s['id'], 'mid', s['kind']))
    for t, sid in sync_points(tl, sync):
        k = first_frame_at(t, fps)
        if 0 <= k < n_frames:
            seg = next((s for s in segs if s['f0'] <= k < s['f1']), None)
            rows.append((k, sid, 'sync', seg['kind'] if seg else 'card'))
    out = {}
    for k, name, kind, seg_kind in sorted(rows, key=lambda r: (r[0], ('start', 'mid', 'sync').index(r[2]))):
        if window and not (window[0] <= k < window[1]):
            continue
        if k in out:
            if name not in out[k]['id'].split(' + '):
                out[k]['id'] += ' + ' + name
            continue
        out[k] = {'frame': k, 't': round(k / float(fps), 4), 'id': name, 'kind': kind, 'segment': seg_kind}
    return [out[k] for k in sorted(out)]


def strip_frames(k0, fps, n_frames):
    """The five frames of a cut strip around k0, the first frame after the cut; None where the film has no frame."""
    out = []
    for off in CUT_OFFSETS:
        k = k0 + nearest(off * fps)
        out.append({'offset': off, 'frame': k if 0 <= k < n_frames else None})
    return out


def plan_cuts(tl, n_frames, fps, window=None):
    """[{n, t, frame, seam, technique, into, frames: [{offset, frame | None}]}] - every cut and seam row, in film order.
    `frame` is the first frame after the cut, the centre of its strip.
    A shot edge the timeline lists neither as a cut nor as a seam row is a join in the picture all the same (footage
    that gives way to a card; a hand-off with no ledger row; a timeline whose `cuts` name only some of its joins): it
    gets a strip too, marked `"by": "shot edge"`, unless a listed cut lies within 0.1 s of it."""
    T = n_frames / float(fps)
    seams = [s for s in (tl.get('seams') or []) if isinstance(s, dict) and _num(s.get('cut'))]
    times = [float(c) for c in (tl.get('cuts') or []) if _num(c)] + [float(s['cut']) for s in seams]
    segs = segments(tl, n_frames, fps)
    by_frame, edge = {}, {}
    for c in sorted(times):
        k0 = first_frame_at(c, fps)
        if 0 < k0 < n_frames and 0 < c < T and k0 not in by_frame:
            by_frame[k0] = c
    shots = [s for s in (tl.get('shots') or []) if isinstance(s, dict) and _num(s.get('t0'))]
    ends = [(float(s['t0']), 0, 'hand-off' if s.get('seam') else 'cut') for s in shots] + [(float(s['t1']), 1, 'cut') for s in shots if _num(s.get('t1'))]
    near = max(1, nearest(0.1 * fps))
    for c, _, how in sorted(ends):                                # at one time, the shot that starts says what the join is
        k0 = first_frame_at(c, fps)
        if 0 < k0 < n_frames and 0 < c < T and all(abs(k0 - k) >= near for k in by_frame):
            by_frame[k0], edge[k0] = c, how
    out = []
    for k0 in sorted(by_frame):
        if window and not (window[0] <= k0 < window[1]):
            continue
        c = by_frame[k0]
        seam = next((s for s in seams if first_frame_at(float(s['cut']), fps) == k0), None)
        into = next((s['id'] for s in segs if s['f0'] == k0), None)
        row = {'n': len(out) + 1, 't': round(c, 4), 'frame': k0, 'seam': str(seam['id']) if seam and seam.get('id') is not None else None,
               'technique': (str(seam.get('technique') or seam.get('type') or 'cut') if seam else edge.get(k0, 'cut')), 'into': into,
               'frames': strip_frames(k0, fps, n_frames)}
        if k0 in edge:
            row['by'] = 'shot edge'
        out.append(row)
    return out


def on_a_frame_time(t, fps):
    """True when a time written with three decimals lies within its own rounding (0.5 ms) of a frame time. The timeline
    rounds a cut to a millisecond and the scene cuts on the exact value, so for such a cut the timeline alone cannot
    say whether the picture changes on that frame or on the next one."""
    x = float(t) * fps
    return abs(x - nearest(x)) <= 0.0005 * fps + 1e-9


def settle_cuts(film, cuts, fps, n_frames, first=0, n_file=None):
    """For the hard cuts whose time sits on a frame time (see on_a_frame_time), let the picture say which frame is the
    first one after the cut: the frame at that time or the one after it, whichever the picture changes on. A cut with
    no clear step in the picture keeps the frame the timeline gives, and so does every seam row that moves or blends
    a layer: the scene reads such a seam's cut from the ledger with the same three decimals. A plain cut of the ledger
    (technique `cut`) is made by the shot's own start, like a cut the ledger does not list, and is settled the same
    way. `first` and `n_file` say which film frames the file holds. Changes `cuts` in place and returns how many it
    moved."""
    last = first + (n_file if n_file is not None else n_frames - first) - 1
    doubt = []
    for c in cuts:
        k = nearest(c['t'] * fps)
        hard = not c.get('seam') or c.get('technique') == 'cut'
        if hard and on_a_frame_time(c['t'], fps) and first <= k - 1 and k + 1 <= last:
            doubt.append((c, k))
    if not doubt:
        return 0
    work = tempfile.mkdtemp(prefix='review_cuts_')
    try:
        got = grab(film, [(j - first, 'd', 160, 90, 'area') for _, k in doubt for j in (k - 1, k, k + 1)], fps, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    step = lambda p, q: sum(abs(x - y) for x, y in zip(p, q)) / float(len(p))
    moved = 0
    for c, k in doubt:
        a, b, d = (got.get((j - first, 'd')) for j in (k - 1, k, k + 1))
        if not (a and b and d):
            continue
        into, after = step(a, b), step(b, d)                      # how much the picture changes onto frame k, and onto k + 1
        frame = k if (into > 1.0 and into >= 2 * after) else (k + 1 if (after > 1.0 and after >= 2 * into) else c['frame'])
        if frame != c['frame']:
            c['frame'], c['frames'], c['settled'] = frame, strip_frames(frame, fps, n_frames), 'picture'
            moved += 1
    return moved


def small_claims(project, n_frames, fps, first_frame=0):
    """[{id, t, frame, px_phone, px_1080}] - the claims the `claim legible` gate found under its floor, with the frame
    it read them on. px_phone is the type size on this sheet's 360 px (the gate's own figure when it measured for the
    same width, else its 1080p size scaled). Empty when the gate has not written out/qa/claim_legible.json."""
    p = os.path.join(project, 'out', 'qa', 'claim_legible.json')
    try:
        with open(p, encoding='utf-8') as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return []
    out = []
    same_width = isinstance(doc, dict) and doc.get('phone_w') in (None, PHONE_W)
    for c in (doc.get('claims') if isinstance(doc, dict) else None) or []:
        if not (isinstance(c, dict) and c.get('verdict') == 'small' and _num(c.get('t'))):
            continue
        k = nearest(float(c['t']) * fps) - first_frame
        if 0 <= k < n_frames:
            px_1080 = c.get('px_1080') if _num(c.get('px_1080')) else None
            px_phone = c.get('px_phone') if _num(c.get('px_phone')) and same_width else (round(px_1080 * PHONE_W / 1920.0, 1) if px_1080 is not None else None)
            out.append({'id': str(c.get('id') or 'claim'), 't': round(float(c['t']), 4), 'frame': k + first_frame, 'px_phone': px_phone, 'px_1080': px_1080})
    return sorted(out, key=lambda c: (c['frame'], c['id']))


def shot_window(tl, spec):
    """'3-5' or '4' (1-based indices into the timeline's shots) -> (t0, t1) in seconds, or None."""
    m = re.match(r'^\s*(\d+)\s*(?:-\s*(\d+))?\s*$', str(spec))
    shots = [s for s in (tl.get('shots') or []) if isinstance(s, dict) and _num(s.get('t0'))]
    if not m or not shots:
        return None
    i, j = int(m.group(1)), int(m.group(2) or m.group(1))
    if not (1 <= i <= j <= len(shots)):
        return None
    t1 = shots[j - 1].get('t1')
    if not _num(t1):
        t1 = shots[j]['t0'] if j < len(shots) else tl.get('total')
    return (float(shots[i - 1]['t0']), float(t1)) if _num(t1) else None


def range_window(spec):
    """'12,18.5' or '12-18.5' -> (t0, t1) in seconds, or None."""
    m = re.match(r'^\s*(\d+(?:\.\d+)?)\s*[,-]\s*(\d+(?:\.\d+)?)\s*$', str(spec))
    if not m or float(m.group(2)) <= float(m.group(1)):
        return None
    return float(m.group(1)), float(m.group(2))


def span_offset(film):
    """(first film frame, kind) when `film` has the record tools/span.py writes beside its files: kind 'span' for a
    rendered range, 'assembled' for a review patch (a whole film, so its first frame is 0). Else (0, None)."""
    try:
        with open(os.path.splitext(film)[0] + '.json', encoding='utf-8') as fh:
            rec = json.load(fh)
        if isinstance(rec, dict) and rec.get('kind') == 'span' and isinstance(rec.get('render'), dict):
            return int(rec['render'].get('first_frame') or 0), 'span'
        if isinstance(rec, dict) and rec.get('kind') == 'assembled':
            return 0, 'assembled'
    except (OSError, ValueError, TypeError):
        pass
    return 0, None


def span_film_frames(film):
    """The frame count of the whole film as the record beside a span states it (`film_frames`), or 0."""
    try:
        with open(os.path.splitext(film)[0] + '.json', encoding='utf-8') as fh:
            rec = json.load(fh)
        n = rec.get('film_frames') if isinstance(rec, dict) else None
        return int(n) if _num(n) and n > 0 else 0
    except (OSError, ValueError, TypeError):
        return 0


# ------------------------------------------------------------------------------------------------ the sheets
def _clock(t):
    return '%.2f s' % t


def strip(film, frames, out_path, title=None, tile_w=BEAT_W, fps=None, info=None):
    """One row of labelled frames: frames = [(frame number in the file, label)]. For a tool that needs a few stills
    side by side (tools/span.py: the frames at the two edges of a range). Returns {'file', 'frames': [...], 'missing'}."""
    info = info or probe(film)
    fps = fps or info['fps']
    th = _even(tile_w * info['h'] / float(info['w']))
    work = tempfile.mkdtemp(prefix='review_strip_')
    try:
        ok = [(k, lab) for k, lab in frames if 0 <= k < info['frames']]
        got = grab(film, [(k, 't', tile_w, th, 'lanczos') for k, _ in ok], fps, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    top = BAR if title else 0
    cv = Canvas(max(tile_w, tile_w * len(frames)), top + th + BAR)
    if title:
        cv.label(0, 0, cv.w, title, ground=GROUND, colour=QUIET)
    missing = []
    for i, (k, lab) in enumerate(frames):
        x = i * tile_w
        if not cv.paste(got.get((k, 't')), tile_w, th, x, top):
            cv.rect(x, top, tile_w, th, PLATE)
            missing.append(k)
        cv.label(x, top + th, tile_w, lab)
    save_jpeg(cv, out_path)
    return {'file': out_path, 'frames': [k for k, _ in frames], 'missing': missing}


def build(film, project=None, out_dir=None, shots=None, rng=None, sync='beat', timeline=None, log=None):
    """Write the three kinds of sheet and the index. Returns the index (also written as review.json) with
    'ok' and 'findings' added."""
    film = os.path.abspath(film)
    project = os.path.abspath(project or os.path.dirname(os.path.dirname(film)))
    log = log or (lambda *a: None)
    info = probe(film)
    fps, nf, w, h = info['fps'], info['frames'], info['w'], info['h']
    first, kind = span_offset(film)
    if timeline is None:
        try:
            with open(os.path.join(project, 'out', 'timeline.json'), encoding='utf-8') as fh:
                timeline = json.load(fh)
        except (OSError, ValueError):
            raise RuntimeError('out/timeline.json is missing or unreadable: run the build, or node export_timeline.js, first')
    if not isinstance(timeline, dict):
        raise RuntimeError('out/timeline.json is not the object export_timeline.js writes: run the build, or node export_timeline.js, first')
    if out_dir is None:
        out_dir = (os.path.splitext(film)[0] + '_sheets') if kind else os.path.join(project, 'out', 'review')
    out_dir = os.path.abspath(out_dir if os.path.isabs(out_dir) else os.path.join(project, out_dir))      # --out is read from the project folder
    sheets_dir = os.path.join(out_dir, 'sheets')

    def rel(p):
        try:
            return os.path.relpath(p, project).replace('\\', '/')
        except ValueError:                                         # another drive: the full path
            return str(p).replace('\\', '/')
    findings = []

    film_frames = first + nf                                       # the film's own frame count as far as this file shows it
    if kind == 'span':                                             # a span holds frames first .. first + nf - 1 of the film
        total = timeline.get('total')                              # its record knows the film's length; the timeline's total has no tail
        film_frames = max(film_frames, span_film_frames(film), int(math.ceil(float(total) * fps)) if _num(total) else 0)
    window = (first, first + nf)
    win_s = shot_window(timeline, shots) if shots else (range_window(rng) if rng else None)
    if (shots or rng) and not win_s:
        raise ValueError('--shots takes 1-based shot numbers such as 3-5, --range seconds such as 12,18.5')
    if win_s:
        window = (max(window[0], first_frame_at(win_s[0], fps)), min(window[1], first_frame_at(win_s[1], fps)))
    beats = plan_beats(timeline, film_frames, fps, sync, window)
    cuts = plan_cuts(timeline, film_frames, fps, window)
    settle_cuts(film, cuts, fps, film_frames, first, nf)
    claims = small_claims(project, nf, fps, first)
    claims = [c for c in claims if window[0] <= c['frame'] < window[1]]

    # the phone column: the beat frames, and a frame for a small claim when no beat frame is on it
    phone = [dict(b, claims=[]) for b in beats]
    for c in claims:
        row = next((p for p in phone if p['frame'] == c['frame']), None)
        if row is None:
            row = {'frame': c['frame'], 't': round(c['frame'] / float(fps), 4), 'id': c['id'], 'kind': 'claim', 'segment': None, 'claims': []}
            phone.append(row)
        row['claims'].append(c)
    phone.sort(key=lambda p: p['frame'])
    # the poster frame tools/poster.py picked for this film leads the phone sheet: it is what a feed shows first. Not for
    # a span or a patch, and not when the film was built again since the poster was taken.
    try:
        import poster as PO
        po = PO.poster_for(project, film) if not kind else None
    except Exception:
        po = None
    if po and po.get('current') is not False and _num(po.get('t')):
        k = first_frame_at(po['t'], fps)
        if window[0] <= k < window[1]:
            phone.insert(0, {'frame': k, 't': round(k / float(fps), 4), 'id': 'poster', 'kind': 'poster', 'segment': None, 'claims': []})

    bh, ch_, ph = _even(BEAT_W * h / float(w)), _even(CUT_W * h / float(w)), _even(PHONE_W * h / float(w))
    wanted = []
    local = lambda k: k - first                                    # a frame of the film -> a frame of this file
    for b in beats:
        wanted.append((local(b['frame']), 'b', BEAT_W, bh, 'lanczos'))
    for p in phone:
        wanted.append((local(p['frame']), 'p', PHONE_W, ph, 'area'))
    for c in cuts:
        for f in c['frames']:
            if f['frame'] is not None and first <= f['frame'] < first + nf:
                wanted.append((local(f['frame']), 'c', CUT_W, ch_, 'lanczos'))
    if not wanted:
        raise RuntimeError('nothing to show: no beat and no cut of the timeline lies inside %s' % ('the range asked for' if win_s else 'the film'))
    if os.path.isdir(sheets_dir):                                  # the sheets of an earlier run would outlive a shorter film
        for old in os.listdir(sheets_dir):
            if re.match(r'^(beats|cuts|phone)_\d+\.jpg$', old):
                os.remove(os.path.join(sheets_dir, old))
    os.makedirs(sheets_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix='review_sheets_')
    try:
        got = grab(film, wanted, fps, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    files = {'beats': [], 'cuts': [], 'phone': []}

    def missing(what, frame):
        findings.append('%s: frame %d (%.3f s) could not be read from the film' % (what, frame, frame / float(fps)))

    # ---- beat sheets
    per = BEAT_COLS * BEAT_ROWS
    for page in range(0, len(beats), per):
        chunk = beats[page:page + per]
        rows = (len(chunk) + BEAT_COLS - 1) // BEAT_COLS
        cv = Canvas(BEAT_COLS * BEAT_W, rows * (bh + BAR))
        path = os.path.join(sheets_dir, 'beats_%02d.jpg' % (page // per + 1))
        for i, b in enumerate(chunk):
            x, y = (i % BEAT_COLS) * BEAT_W, (i // BEAT_COLS) * (bh + BAR)
            if not cv.paste(got.get((local(b['frame']), 'b')), BEAT_W, bh, x, y):
                cv.rect(x, y, BEAT_W, bh, PLATE)
                missing('beat %s' % b['id'], b['frame'])
            cv.label(x, y + bh, BEAT_W, '%s  %s  %s' % (b['id'], b['kind'], _clock(b['t'])))
            b['sheet'], b['box'] = rel(path), [x, y, BEAT_W, bh]
        files['beats'].append(rel(save_jpeg(cv, path)))

    # ---- cut strips
    row_h = BAR + ch_ + FOOT
    for page in range(0, len(cuts), CUTS_PER_SHEET):
        chunk = cuts[page:page + CUTS_PER_SHEET]
        cv = Canvas(len(CUT_OFFSETS) * CUT_W, len(chunk) * (row_h + GAP) - GAP)
        path = os.path.join(sheets_dir, 'cuts_%02d.jpg' % (page // CUTS_PER_SHEET + 1))
        for r, c in enumerate(chunk):
            y = r * (row_h + GAP)
            head = 'cut %02d  %s  frame %d  %s%s%s' % (c['n'], _clock(c['t']), c['frame'], ('seam %s  %s' % (c['seam'], c['technique'])) if c['seam'] else c['technique'],
                                                        '  (shot edge)' if c.get('by') else '', ('  into %s' % c['into']) if c['into'] else '')
            cv.label(0, y, cv.w, head)
            for i, f in enumerate(c['frames']):
                x = i * CUT_W
                centre = f['offset'] == 0.0
                if f['frame'] is None:
                    cv.rect(x, y + BAR, CUT_W, ch_, PLATE)
                    note = 'before the film' if f['offset'] < 0 else 'after the film'
                elif not (first <= f['frame'] < first + nf):
                    cv.rect(x, y + BAR, CUT_W, ch_, PLATE)
                    note = 'outside this file'
                else:
                    if not cv.paste(got.get((local(f['frame']), 'c')), CUT_W, ch_, x, y + BAR):
                        cv.rect(x, y + BAR, CUT_W, ch_, PLATE)
                        missing('cut %02d' % c['n'], f['frame'])
                    note = 'first frame after the cut' if centre else '%+.1f s' % f['offset']
                    f['t'] = round(f['frame'] / float(fps), 4)
                    f['box'] = [x, y + BAR, CUT_W, ch_]
                cv.label(x, y + BAR + ch_, CUT_W, note, ground=ACCENT if centre else PLATE, colour=GROUND if centre else QUIET, h=FOOT)
            c['sheet'], c['box'] = rel(path), [0, y, cv.w, row_h]
        files['cuts'].append(rel(save_jpeg(cv, path)))

    # ---- phone sheets: one column, 360 px wide
    for page in range(0, len(phone), PHONE_PER_SHEET):
        chunk = phone[page:page + PHONE_PER_SHEET]
        height = sum(BAR + ph + (BAR * len(p['claims'])) + GAP for p in chunk) - GAP
        cv = Canvas(PHONE_W, height)
        path = os.path.join(sheets_dir, 'phone_%02d.jpg' % (page // PHONE_PER_SHEET + 1))
        y = 0
        for p in chunk:
            cv.label(0, y, PHONE_W, ('POSTER  %s' % _clock(p['t'])) if p['kind'] == 'poster' else '%s  %s  %s' % (p['id'], p['kind'], _clock(p['t'])))
            if not cv.paste(got.get((local(p['frame']), 'p')), PHONE_W, ph, 0, y + BAR):
                cv.rect(0, y + BAR, PHONE_W, ph, PLATE)
                missing('phone %s' % p['id'], p['frame'])
            p['sheet'], p['box'] = rel(path), [0, y + BAR, PHONE_W, ph]
            y += BAR + ph
            for c in p['claims']:                                 # the mark: an accent bar that names the claim
                size = ('%g px' % c['px_phone']) if c['px_phone'] is not None else 'small'
                cv.label(0, y, PHONE_W, 'small  %s  %s' % (c['id'], size), ground=ACCENT, colour=GROUND)
                y += BAR
            y += GAP
        files['phone'].append(rel(save_jpeg(cv, path)))

    index = {'film': rel(film), 'fps': fps, 'frames': nf, 'size': [w, h], 'first_frame': first, 'span': kind == 'span', 'review_only': bool(kind),
             'window': [round(window[0] / float(fps), 4), round(window[1] / float(fps), 4)] if win_s else None,
             'sync': sync, 'phone_width': PHONE_W, 'sheets': files, 'beats': beats,
             'phone': [{'frame': p['frame'], 't': p['t'], 'id': p['id'], 'kind': p['kind'], 'sheet': p.get('sheet'), 'box': p.get('box'),
                        'small_claims': [{'id': c['id'], 'px_phone': c['px_phone'], 'px_1080': c['px_1080'], 't': c['t']} for c in p['claims']]} for p in phone],
             'cuts': cuts, 'small_claims': len(claims)}
    with open(os.path.join(out_dir, 'review.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(index, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    log('beat sheet   %s  (%d frames)' % (', '.join(files['beats']) or 'none', len(beats)))
    log('cut strips   %s  (%d cuts, %d frames each)' % (', '.join(files['cuts']) or 'none', len(cuts), len(CUT_OFFSETS)))
    log('phone sheet  %s  (%d frames at %d px%s)' % (', '.join(files['phone']) or 'none', len(phone), PHONE_W,
                                                    ('; %d claim%s under the type floor marked' % (len(claims), '' if len(claims) == 1 else 's')) if claims else ''))
    log('index        %s' % rel(os.path.join(out_dir, 'review.json')))
    for f in findings:
        log('  finding  ' + f)
    return dict(index, ok=not findings, findings=findings, index=rel(os.path.join(out_dir, 'review.json')))


# ------------------------------------------------------------------------------------------------ CLI
def _opt(argv, flag, default=None):
    return argv[argv.index(flag) + 1] if flag in argv and argv.index(flag) + 1 < len(argv) else default


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0
    known = ('--project', '--out', '--shots', '--range', '--sync')
    args, i = [], 0
    while i < len(argv):
        if argv[i] in known:
            if i + 1 >= len(argv):
                print('review_sheets: %s takes a value' % argv[i]); return 2
            i += 2
        elif argv[i].startswith('--'):
            if argv[i] != '--json':
                print('review_sheets: unknown option %s' % argv[i]); return 2
            i += 1
        else:
            args.append(argv[i]); i += 1
    project = os.path.abspath(_opt(argv, '--project', os.getcwd()))
    sync = _opt(argv, '--sync', 'beat')
    if sync not in SYNC_MODES or len(args) > 1 or ('--shots' in argv and '--range' in argv):
        print('review_sheets: [FILM] [--project DIR] [--out DIR] [--shots I-J | --range A,B] [--sync beat|all|none] [--json]'); return 2
    film = args[0] if args else None
    if not film:
        try:
            with open(os.path.join(project, 'film.json'), encoding='utf-8') as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            cfg = {}
        film = os.path.join(project, cfg.get('output', 'out/%s.mp4' % cfg.get('name', 'film')))
    if not os.path.exists(film):
        print('review_sheets: no film at %s' % film); return 2
    try:
        rep = build(film, project=project, out_dir=_opt(argv, '--out'), shots=_opt(argv, '--shots'), rng=_opt(argv, '--range'), sync=sync,
                    log=(lambda *a: None) if '--json' in argv else print)
    except ValueError as e:
        print('review_sheets: %s' % e); return 2
    except RuntimeError as e:
        print('review_sheets: %s' % e); return 1
    if '--json' in argv:
        print(json.dumps(rep, indent=1, sort_keys=True, ensure_ascii=False))
    return 0 if rep['ok'] else 1


# ------------------------------------------------------------------------------------------------ selftest
CODE_BITS, CODE_BLOCK = 12, 16                                    # the fixture film writes each frame's number along its top edge


def _selftest_frame(k, w, h, ground):
    """One synthetic frame: a flat ground, a bar that moves, and the frame number as 12 black or white blocks."""
    px = bytearray(bytes(ground) * (w * h))
    line = w * 3
    for b in range(CODE_BITS):
        v = bytes((255, 255, 255) if (k >> (CODE_BITS - 1 - b)) & 1 else (0, 0, 0)) * CODE_BLOCK
        for y in range(4, 4 + CODE_BLOCK):
            o = y * line + (8 + b * (CODE_BLOCK + 4)) * 3
            px[o:o + len(v)] = v
    bar = bytes((240, 200, 60)) * 24
    x = 10 + (k * 3) % (w - 44)
    for y in range(h // 2, h // 2 + 30):
        o = y * line + x * 3
        px[o:o + len(bar)] = bar
    return bytes(px)


def _selftest_code(rgb, w, h, src_w=320):
    """Read the frame number back from a tile of any size (the tile is the 320-wide fixture frame, scaled)."""
    s = w / float(src_w)
    k = 0
    for b in range(CODE_BITS):
        x = int((8 + b * (CODE_BLOCK + 4) + CODE_BLOCK / 2.0) * s)
        y = int((4 + CODE_BLOCK / 2.0) * s)
        o = (y * w + x) * 3
        k = (k << 1) | (1 if sum(rgb[o:o + 3]) > 380 else 0)
    return k


def _selftest_film(path, n, fps, grounds, w=320, h=180, audio=True):
    """A synthetic film of n frames whose ground colour changes at the frames in `grounds` ({first frame: colour})."""
    keys = sorted(grounds)
    ff = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (w, h), '-r', str(fps), '-i', '-']
                          + (['-f', 'lavfi', '-i', 'sine=frequency=330:sample_rate=48000:duration=%.6f' % (n / float(fps)), '-c:a', 'aac'] if audio else [])
                          + ['-c:v', 'libx264', '-preset', 'veryfast', '-crf', '14', '-pix_fmt', 'yuv420p', '-g', '30', '-movflags', '+faststart', path],
                          stdin=subprocess.PIPE)
    for k in range(n):
        ground = grounds[max(x for x in keys if x <= k)]
        ff.stdin.write(_selftest_frame(k, w, h, ground))
    ff.stdin.close()
    if ff.wait() != 0:
        raise RuntimeError('the fixture film could not be encoded')
    return path


def _selftest_read(jpg, w):
    """A sheet of known width as (w, h, RGB24 bytes)."""
    raw = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', jpg, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
    return w, len(raw) // (w * 3), raw


def _selftest_crop(sheet, box):
    w, h, raw = sheet
    x, y, bw, bh = box
    return b''.join(raw[((y + r) * w + x) * 3:((y + r) * w + x + bw) * 3] for r in range(bh)), bw, bh


def selftest():
    import hashlib, time
    t_start = time.time()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    # ---- drawing
    t(set(FONT) >= set(chr(c) for c in range(32, 127)) and all(len(g) == 7 and all(0 <= r < 32 for r in g) for g in FONT.values()),
      'the dot face has all %d printable ASCII characters, 5 x 7 each' % len(FONT))
    t(plain('a·b → c—d é') == 'a.b > c-d ?' and fit('zoom-through', 8) == 'zoom-t..' and fit('cut', 8) == 'cut' and text_width('abc') == 36,
      'labels: common marks are replaced, an unknown character is "?", a long label is cut with ".."')
    cv = Canvas(40, 20)
    cv.rect(-5, -5, 10, 10, INK); cv.text(8, 4, 'I', ACCENT, scale=2)
    t(bytes(cv.px[0:3]) == bytes(INK) and bytes(cv.px[(5 * 40 + 5) * 3:(5 * 40 + 5) * 3 + 3]) == bytes(GROUND) and bytes(cv.px[(4 * 40 + 10) * 3:(4 * 40 + 10) * 3 + 3]) == bytes(ACCENT)
      and not cv.paste(b'\x00' * 12, 2, 2, 39, 0) and cv.paste(b'\x01' * 12, 2, 2, 38, 18), 'canvas: a box is clipped at the edge, a tile must lie inside, text lands where asked')

    # ---- the plan, on a timeline with a seam, an open shot, a hold id and sync points
    fps = 30
    tl = {'total': 8.0, 'cuts': [1.5, 3.5, 5.017, 7.0],
          'seams': [{'id': 's1', 'cut': 3.5, 't0': 3.2, 't1': 3.8, 'type': 'cut', 'technique': 'cut-the-curve'}, {'id': 's2', 'cut': 5.017, 'type': 'dissolve', 'technique': 'dissolve'}],
          'shots': [{'clip': 'nb', 't0': 1.5, 't1': 3.5}, {'clip': 'ask', 't0': 3.5, 't1': None, 'seam': True}, {'clip': 'nb', 't0': 5.017, 't1': 7.0}],
          'holds': [{'id': 'hook', 't0': 0.0, 't1': 1.5, 'hold': 0.6}, {'id': 'nb', 't0': 1.5, 't1': 3.5, 'hold': 0.5, 'footage': True}],
          'sync': [{'id': 'kpi:land', 't': 2.4, 'kind': 'land'}, {'id': 'stamp', 't': 6.02, 'beat': True}, {'id': 'pulse', 't': 7.5, 'kind': 'beat'}]}
    N = 249                                                       # 8.3 s: the narration clock plus a short tail
    segs = segments(tl, N, fps)
    t([(s['id'], s['kind'], s['f0'], s['f1']) for s in segs] == [('hook', 'card', 0, 45), ('nb', 'shot', 45, 105), ('ask', 'shot', 105, 151), ('nb_2', 'shot', 151, 210), ('close', 'card', 210, 249)],
      'segments: a hold names its card, an open shot runs to the next cut, a repeated clip is numbered, the tail is "close"')
    held = {'cuts': [3.0], 'shots': [{'clip': 'nb', 't0': 3.0, 't1': 5.0}],
            'holds': [{'id': 'hook', 't0': 0.0, 't1': 1.0}, {'id': 'title', 't0': 1.0, 't1': 2.95}, {'id': 'over', 't0': 3.5, 't1': 4.0}, {'id': 'nb', 't0': 3.0, 't1': 5.0, 'footage': True}]}
    t([(s['id'], s['kind'], s['f0'], s['f1']) for s in segments(held, 180, fps)] == [('hook', 'card', 0, 30), ('title', 'card', 30, 90), ('nb', 'shot', 90, 150), ('close', 'card', 150, 180)]
      and [(b['frame'], b['id'], b['kind']) for b in plan_beats(held, 180, fps)][:3] == [(9, 'hook', 'start'), (39, 'title', 'start'), (60, 'title', 'mid')],
      'segments: two recreated segments with no cut between them are told apart by their holds; a hold edge two frames from a cut is that cut; a hold does not divide a shot')
    t(first_frame_at(5.017, fps) == 151 and first_frame_at(3.5, fps) == 105 and first_frame_at(3.4999999, fps) == 105 and first_frame_at(3.501, fps) == 106
      and nearest(2.5) == 3 and nearest(-2.5) == -3 and nearest(-0.2 * 30) == -6,
      'a cut between two frame times lands on the next frame (5.017 s -> frame 151); offsets round half away from zero')
    t(on_a_frame_time(0.667, fps) and on_a_frame_time(1.5, fps) and not on_a_frame_time(5.017, fps) and not on_a_frame_time(3.566, fps) and on_a_frame_time(3.567, fps),
      'a cut time within half a millisecond of a frame time is one the timeline cannot place by itself (0.667 s is frame 20 written with three decimals)')
    beats = plan_beats(tl, N, fps)
    t([(b['frame'], b['id'], b['kind']) for b in beats] == [(9, 'hook', 'start'), (54, 'nb', 'start'), (75, 'nb', 'mid'), (114, 'ask', 'start'), (128, 'ask', 'mid'), (160, 'nb_2', 'start'),
                                                             (180, 'nb_2', 'mid'), (181, 'stamp', 'sync'), (219, 'close', 'start'), (225, 'pulse', 'sync')],
      'beats: 0.3 s into each segment, a midpoint only when it is longer than 1.5 s, and the two sync points flagged as a beat')
    t(len(plan_beats(tl, N, fps, 'all')) == 11 and len(plan_beats(tl, N, fps, 'none')) == 8 and [b['id'] for b in plan_beats(tl, N, fps, 'all') if b['kind'] == 'sync'] == ['kpi:land', 'stamp', 'pulse'],
      '--sync all adds every sync point, --sync none leaves them out')
    short = plan_beats({'cuts': [0.2], 'shots': []}, 30, fps)
    t([(b['frame'], b['id']) for b in short] == [(3, 'open'), (15, 'close')] and plan_beats({}, 60, fps)[0]['id'] == 'film',
      'a segment shorter than 0.3 s is shown at its middle; a film with no cut is one segment')
    cuts = plan_cuts(tl, N, fps)
    t([(c['frame'], c['seam'], c['technique'], c['into']) for c in cuts] == [(45, None, 'cut', 'nb'), (105, 's1', 'cut-the-curve', 'ask'), (151, 's2', 'dissolve', 'nb_2'), (210, None, 'cut', 'close')]
      and [f['frame'] for f in cuts[1]['frames']] == [99, 102, 105, 108, 111], 'cuts: every cut and seam row once, with its seam id and technique; five frames, 3 apart at 30 fps')
    joins = plan_cuts({'cuts': [2.0], 'shots': [{'clip': 'a', 't0': 2.0, 't1': 4.0}, {'clip': 'b', 't0': 4.0, 't1': 5.0, 'seam': True}, {'clip': 'c', 't0': 5.03, 't1': 6.0}]}, 240, fps)
    t([(c['frame'], c['technique'], c.get('by')) for c in joins] == [(60, 'cut', None), (120, 'hand-off', 'shot edge'), (150, 'cut', 'shot edge'), (180, 'cut', 'shot edge')],
      'cuts: a shot edge the timeline does not list is a join too (a hand-off with no ledger row, footage that gives way to a card); one frame from another join it is that join')
    edge = plan_cuts({'cuts': [0.1, 0.9]}, 30, fps)
    t([f['frame'] for f in edge[0]['frames']] == [None, 0, 3, 6, 9] and [f['frame'] for f in edge[1]['frames']] == [21, 24, 27, None, None],
      'a cut near either end of the film keeps its place in the strip; the frames outside the film are left empty')
    t(shot_window(tl, '2-3') == (3.5, 7.0) and shot_window(tl, '2') == (3.5, 5.017) and shot_window(tl, '0-2') is None and shot_window(tl, '3-9') is None
      and range_window('12,18.5') == (12.0, 18.5) and range_window('2-4') == (2.0, 4.0) and range_window('5,5') is None and range_window('a,b') is None,
      '--shots and --range read; a shot number outside the timeline and an empty range are refused')

    if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('  note  ffmpeg / ffprobe not on PATH: the film checks were not run (skipped)')
        print('review_sheets selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
        return 0 if ok else 1

    d = tempfile.mkdtemp(prefix='review_sheets_selftest_')
    try:
        os.makedirs(os.path.join(d, 'out'))
        film = _selftest_film(os.path.join(d, 'out', 'film.mp4'), N, fps,
                              {0: (20, 40, 60), 45: (200, 200, 200), 105: (90, 30, 30), 151: (30, 90, 40), 210: (20, 40, 60)})
        with open(os.path.join(d, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            json.dump(tl, fh)
        info = probe(film)
        t(info['frames'] == N and (info['w'], info['h']) == (320, 180) and abs(info['fps'] - 30) < 1e-9, 'the fixture film: %d frames with sound, B-frames and a keyframe each second' % info['frames'])

        # ---- frames by number: every frame asked for is the frame returned, at the first and the last frame too
        work = tempfile.mkdtemp(prefix='rs_grab_', dir=d)
        ask = [0, 1, 29, 30, 31, 104, 105, 150, 151, 247, 248]
        got = grab(film, [(k, 'x', 320, 180, 'lanczos') for k in ask] + [(105, 'p', 360, 202, 'area'), (0, 'x', 320, 180, 'lanczos'), (151, 'x', 320, 180, 'lanczos')], fps, work)
        read = [_selftest_code(got[(k, 'x')], 320, 180) if got.get((k, 'x')) else None for k in ask]
        t(read == ask and _selftest_code(got[(105, 'p')], 360, 202) == 105 and len(got) == len(ask) + 1,
          'grab(): %d frames asked for by number, the same %d returned (first, last, both sides of a keyframe and of a cut); a frame asked for twice is read once' % (len(ask), len(ask)))
        t(grab(film, [(N + 5, 'x', 320, 180, 'lanczos')], fps, work)[(N + 5, 'x')] is None, 'a frame past the end of the film comes back empty, not as the last frame')

        # ---- the sheets
        said = []
        rep = build(film, project=d, log=said.append)
        with open(os.path.join(d, 'out', 'review', 'review.json'), encoding='utf-8') as fh:
            idx = json.load(fh)
        t(rep['ok'] and rep['sheets'] == {'beats': ['out/review/sheets/beats_01.jpg'], 'cuts': ['out/review/sheets/cuts_01.jpg'], 'phone': ['out/review/sheets/phone_01.jpg']}
          and all(os.path.exists(os.path.join(d, p)) for v in rep['sheets'].values() for p in v) and len(idx['beats']) == 10 and len(idx['cuts']) == 4 and len(idx['phone']) == 10
          and idx['review_only'] is False, 'build(): a beat sheet, a cut sheet, a phone sheet and out/review/review.json (%s)' % said[-1].strip())
        sheet_c = _selftest_read(os.path.join(d, idx['sheets']['cuts'][0]), len(CUT_OFFSETS) * CUT_W)
        centre_ok, strip_ok, colour_ok = True, True, True
        for c in idx['cuts']:
            codes = [_selftest_code(*_selftest_crop(sheet_c, f['box'])) for f in c['frames']]
            centre_ok = centre_ok and codes[2] == c['frame']
            strip_ok = strip_ok and codes == [c['frame'] - 6, c['frame'] - 3, c['frame'], c['frame'] + 3, c['frame'] + 6]
            before, _, _ = _selftest_crop(sheet_c, c['frames'][1]['box'])
            after, bw, bh2 = _selftest_crop(sheet_c, c['frames'][2]['box'])
            o = ((bh2 - 20) * bw + 20) * 3                         # a point of plain ground, away from the code and the bar
            colour_ok = colour_ok and sum(abs(a - b) for a, b in zip(before[o:o + 3], after[o:o + 3])) > 60
        t(centre_ok and strip_ok and colour_ok, 'cut strips: the centre frame of each of the %d strips is the first frame after its cut (read back from the sheet), the frame before it still shows the old shot' % len(idx['cuts']))
        t(sheet_c[1] == 4 * (BAR + 216 + FOOT + GAP) - GAP and len(sheet_c[2]) == sheet_c[0] * sheet_c[1] * 3, 'cut sheet: five frames across, one row a cut (%dx%d)' % sheet_c[:2])
        sheet_b = _selftest_read(os.path.join(d, idx['sheets']['beats'][0]), BEAT_COLS * BEAT_W)
        t([_selftest_code(*_selftest_crop(sheet_b, b['box'])) for b in idx['beats']] == [b['frame'] for b in idx['beats']] and sheet_b[1] == 3 * (270 + BAR) and len(sheet_b[2]) == 1920 * sheet_b[1] * 3,
          'beat sheet: the %d frames of the plan, in order, four across (%dx%d)' % (len(idx['beats']), sheet_b[0], sheet_b[1]))
        sheet_p = _selftest_read(os.path.join(d, idx['sheets']['phone'][0]), PHONE_W)
        t(len(sheet_p[2]) == PHONE_W * sheet_p[1] * 3 and [_selftest_code(*_selftest_crop(sheet_p, p['box'])) for p in idx['phone']] == [p['frame'] for p in idx['phone']]
          and all(p['box'][2] == 360 for p in idx['phone']) and idx['small_claims'] == 0 and all(not p['small_claims'] for p in idx['phone']) and small_claims(d, N, fps) == [],
          'phone sheet: one column 360 px wide with the same frames; no claim file, so nothing is marked')

        # ---- a cut written as 0.667 s is frame 20 (20 / 30 s) rounded up: the picture says where the cut is
        film2 = _selftest_film(os.path.join(d, 'near.mp4'), 90, fps, {0: (20, 40, 60), 20: (200, 200, 200), 51: (90, 30, 30), 61: (30, 90, 40), 80: (20, 40, 60)}, audio=False)
        tl2 = {'total': 3.0, 'cuts': [0.667, 1.667, 2.0, 2.667], 'shots': [],
               'seams': [{'id': 's9', 'cut': 2.0, 'type': 'dissolve', 'technique': 'dissolve'}, {'id': 'k1', 'cut': 2.667, 'type': 'plain', 'technique': 'cut'}]}
        cuts2 = plan_cuts(tl2, 90, fps)
        by_timeline = [c['frame'] for c in cuts2]
        moved = settle_cuts(film2, cuts2, fps, 90)
        t(by_timeline == [21, 51, 60, 81] and moved == 2 and [(c['frame'], c.get('settled')) for c in cuts2] == [(20, 'picture'), (51, None), (60, None), (80, 'picture')]
          and [f['frame'] for f in cuts2[0]['frames']] == [14, 17, 20, 23, 26] and (cuts2[3]['seam'], cuts2[3]['technique']) == ('k1', 'cut'),
          'a hard cut on a frame time: the timeline alone gives frame 21, the picture changes on frame 20 and the strip is centred there; a cut just after a frame time stays on 51; '
          'a dissolve row keeps the ledger\'s frame; a plain cut of the ledger is settled by the picture like any hard cut')

        # ---- claims under the type floor are marked on the phone sheet
        os.makedirs(os.path.join(d, 'out', 'qa'))
        with open(os.path.join(d, 'out', 'qa', 'claim_legible.json'), 'w', encoding='utf-8') as fh:
            json.dump({'floor_px_1080': 28, 'phone_w': 360, 'claims': [
                {'id': 'regions_missed', 't': 2.5, 'px_1080': 19.0, 'px_phone': 3.6, 'verdict': 'small'},          # the nb midpoint: an existing beat frame
                {'id': 'on_time_target', 't': 4.0, 'px_1080': 22.0, 'px_phone': 4.1, 'verdict': 'small'},          # no beat frame there: one is added
                {'id': 'orders', 't': 6.0, 'px_1080': 40.0, 'px_phone': 7.5, 'verdict': 'ok'},
                {'id': 'late', 'verdict': 'not found on screen'}, {'id': 'spoken', 'verdict': 'spoken over a card'}, {'id': 'unread', 'verdict': 'not read'}]}, fh)
        rep2 = build(film, project=d)
        marked = [(p['frame'], p['kind'], [c['id'] for c in p['small_claims']]) for p in rep2['phone'] if p['small_claims']]
        sheet_p2 = _selftest_read(os.path.join(d, rep2['sheets']['phone'][0]), PHONE_W)
        row = next(p for p in rep2['phone'] if p['frame'] == 75)
        o = ((row['box'][1] + row['box'][3] + 2) * PHONE_W + 340) * 3              # the bar under the marked frame, right of its words
        nxt = next(p for p in rep2['phone'] if p['frame'] == 114)
        o2 = ((nxt['box'][1] + nxt['box'][3] + 2) * PHONE_W + 340) * 3
        t(marked == [(75, 'mid', ['regions_missed']), (120, 'claim', ['on_time_target'])] and rep2['small_claims'] == 2 and len(rep2['phone']) == 11 and len(rep2['beats']) == 10
          and sum(abs(a - b) for a, b in zip(sheet_p2[2][o:o + 3], ACCENT)) < 40 and sum(abs(a - b) for a, b in zip(sheet_p2[2][o2:o2 + 3], ACCENT)) > 120
          and _selftest_code(*_selftest_crop(sheet_p2, next(p for p in rep2['phone'] if p['frame'] == 120)['box'])) == 120,
          'claims: the two with the verdict "small" carry an accent bar on the phone sheet (one on a beat frame, one on a frame added at its time); ok, not found, spoken over a card and not read are not marked')

        # ---- the command line; the same input gives the same bytes
        import contextlib, io

        def digest():
            h = hashlib.sha256()
            for name in sorted(os.listdir(os.path.join(d, 'out', 'review', 'sheets'))) + ['../review.json']:
                with open(os.path.join(d, 'out', 'review', 'sheets', name), 'rb') as fh:
                    h.update(fh.read())
            return h.hexdigest()

        def cli(*args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = main(list(args))
            return code, buf.getvalue()
        first_run = digest()
        code, said_json = cli(film, '--project', d, '--json')
        t(code == 0 and digest() == first_run and json.loads(said_json)['small_claims'] == 2, 'a second run on the same film, from the command line, writes the same bytes (three sheets and the index)')
        code, said_json = cli(film, '--project', d, '--shots', '2-3', '--out', 'out/win', '--json')          # --out is read from the project folder
        win = json.loads(said_json) if code == 0 else {}
        t(code == 0 and [c['frame'] for c in win['cuts']] == [105, 151] and all(105 <= b['frame'] < 210 for b in win['beats']) and win['window'] == [3.5, 7.0] and win['index'] == 'out/win/review.json'
          and digest() == first_run, '--shots 2-3 --out DIR keeps the beats and cuts of those shots and leaves out/review alone')

        # ---- a span, a review patch, a strip, and the refusals
        os.makedirs(os.path.join(d, 'out', 'spans'))
        span = _selftest_film(os.path.join(d, 'out', 'spans', 'film_3.00-5.50_take1.mp4'), 75, fps, {0: (200, 200, 200), 15: (90, 30, 30), 61: (30, 90, 40)}, audio=False)
        with open(os.path.splitext(span)[0] + '.json', 'w', encoding='utf-8') as fh:
            json.dump({'kind': 'span', 'film_frames': N, 'render': {'first_frame': 90, 'frames': 75}}, fh)
        rep4 = build(span, project=d)
        sheet_s = _selftest_read(os.path.join(d, rep4['sheets']['cuts'][0]), len(CUT_OFFSETS) * CUT_W)
        t(rep4['span'] and rep4['review_only'] and rep4['first_frame'] == 90 and [c['frame'] for c in rep4['cuts']] == [105, 151] and rep4['index'] == 'out/spans/film_3.00-5.50_take1_sheets/review.json'
          and [_selftest_code(*_selftest_crop(sheet_s, f['box'])) for f in rep4['cuts'][0]['frames']] == [9, 12, 15, 18, 21] and digest() == first_run,
          'a span: film frame 105 is frame 15 of the file, the sheets go beside the span and the film\'s own sheets stay')
        patched = os.path.join(d, 'out', 'spans', 'film_3.00-5.50_take1_patch.mp4')
        with open(os.path.splitext(patched)[0] + '.json', 'w', encoding='utf-8') as fh:
            json.dump({'kind': 'assembled'}, fh)
        with open(os.path.join(d, 'out', 'qa', 'claim_legible.json'), 'w', encoding='utf-8') as fh:
            json.dump({'floor_px_1080': 28, 'phone_w': 400, 'claims': [{'id': 'regions_missed', 't': 2.5, 'px_1080': 19.0, 'px_phone': 4.0, 'verdict': 'small'}]}, fh)
        t(span_offset(patched) == (0, 'assembled') and span_offset(span) == (90, 'span') and span_offset(film) == (0, None) and span_film_frames(span) == N
          and span_film_frames(film) == 0 and small_claims(d, N, fps)[0]['px_phone'] == 3.6,
          'a review patch is known by its record, like a span, and a span\'s record gives the length of the whole film; a claim measured for another phone width is shown at this sheet\'s 360 px')
        st = strip(film, [(44, 'before'), (45, 'first'), (104, 'last'), (105, 'after'), (999, 'none')], os.path.join(d, 'out', 'strip.jpg'), title='frames 45 to 104')
        sheet_t = _selftest_read(st['file'], 5 * BEAT_W)
        t(sheet_t[1] == BAR + 270 + BAR and st['missing'] == [999] and _selftest_code(*_selftest_crop(sheet_t, [BEAT_W, BAR, BEAT_W, 270])) == 45,
          'strip(): a row of named frames for another tool; a frame outside the film is an empty tile')
        # ---- the poster frame (tools/poster.py) leads the phone sheet while it is the poster of this very build
        stem = os.path.splitext(film)[0]
        with open(stem + '_poster_1280x720.png', 'wb') as fh:
            fh.write(b'the poster image: only its presence is read here')

        def poster_record(sha):
            with open(stem + '_poster.json', 'w', encoding='utf-8') as fh:
                json.dump({'t': 3.0, 'files': [os.path.relpath(stem + '_poster_1280x720.png', d).replace('\\', '/')], 'sha256': sha}, fh)
        with open(film, 'rb') as fh:
            poster_record(hashlib.sha256(fh.read()).hexdigest())
        rep5 = build(film, project=d, out_dir='out/with_poster')
        poster_record('0' * 64)                                    # the film was built again since: the poster shows another build
        rep6 = build(film, project=d, out_dir='out/with_poster')
        t((rep5['phone'][0]['id'], rep5['phone'][0]['kind'], rep5['phone'][0]['frame']) == ('poster', 'poster', 90) and len(rep5['phone']) == len(rep6['phone']) + 1
          and all(p['kind'] != 'poster' for p in rep6['phone']) and all(p['kind'] != 'poster' for p in rep4['phone']),
          'the poster on record for this build is the first row of the phone sheet; a poster of an earlier build, and a span, get none')
        codes = [cli(film, '--project', d, '--sync', 'loud')[0], cli(film, '--project', d, '--shots', '9')[0], cli(film, '--project', d, '--range', '9,9')[0],
                 cli(os.path.join(d, 'nope.mp4'), '--project', d)[0], cli(film, '--project', d, '--bogus')[0], cli(film, '--project', d, '--out')[0],
                 cli(film, '--project', d, '--range', '8.1,8.25', '--sync', 'none')[0]]
        os.remove(os.path.join(d, 'out', 'timeline.json'))
        code, said_missing = cli(film, '--project', d)
        with open(os.path.join(d, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            fh.write('[1.5, 3.5]\r\n')
        code_list, said_list = cli(film, '--project', d)
        t(codes == [2, 2, 2, 2, 2, 2, 1] and code == 1 and 'out/timeline.json is missing' in said_missing and code_list == 1 and 'is not the object' in said_list,
          'CLI: 2 for a bad option, a shot that is not there, an empty range, a missing film or an option without its value; 1 when nothing of the timeline lies in the range, '
          'or the timeline is missing or is not a timeline')
    finally:
        shutil.rmtree(d, ignore_errors=True)
    print('review_sheets selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - t_start))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
