# -*- coding: utf-8 -*-
"""people_check.py — sheets for a person to check who is in a clip (v5.3, release area). It never clears a clip.

    python tools/people_check.py <clip> [--project DIR] [--every N] [--from A] [--to B] [--max-frames 150]
                                 [--gain 2.0] [--cols 6] [--edge 0.22] [--face-model FILE] [--no-faces]
                                 [--no-ledger] [--json]
    python tools/people_check.py --selftest
    exit 0 sheets written · 1 the clip could not be read · 2 usage

<clip> is a folder of frames (broll/<clip>/ or any folder of images), a video file, or one image.

WHY. A note that says "people seen from behind" is a guess until somebody has looked at every frame. In real footage a
person can face the camera for two seconds at one edge of a dark shot, and a second person can walk in at the other
edge once the start of the clip is trimmed. Both are invisible at normal brightness on a small preview. This tool
makes the pictures that show them; the looking is a person's job.

WHAT IT WRITES, under <project>/out/qa/people/<clip>/
  sheet_NN.jpg   contact sheets of the frames, brightened. Each thumbnail carries its frame number (the number in the
                 file name for a folder of frames, the 1-based frame index for a video) and its time when the frame
                 rate is known. Gain: 1.6 to 2.4, chosen from the clip's mean brightness (a dark graded shot gets 2.4,
                 a daylight shot 1.6); --gain sets it and is held inside that range.
  edges_NN.jpg   the left and the right edge of every sampled frame (--edge 0.22 = 22 % of the width each), at half
                 size for a 1080-line source, with a ruler in SOURCE pixels above each strip and down the side. People
                 enter and leave at the edges; the ruler is how you measure both ends of a clean window, and how far
                 the picture must be enlarged from one edge to keep a person out, BEFORE you promise a trim.
  people.json    what was read: frames, sampling, gain, the sheets, the face hint, what was written to the ledger.

SAMPLING. Every frame, up to --max-frames (150). A longer clip is sampled every Nth frame and the report says so:
frames between samples are NOT on the sheets. To measure a boundary, run again on that stretch with
`--from A --to B --every 1`: its sheets go to <clip>/frames_A_B/ and leave the full sheets and the ledger entry alone.
Frames are read in the order of their numbers (f_1000.jpg after f_999.jpg). A file in the folder that does not open as
an image is passed over and named in the run's output and in people.json ("unreadable"): it has not been looked at.

FACE HINT (optional). With OpenCV installed and a detector available, frames with a face-like region are outlined on
the sheets and listed. Two detectors are tried: the cascade files some OpenCV builds ship, or a local detector model
given with --face-model (never downloaded). A hint is not a finding: a detector misses profiles, small faces and dark
faces, and it marks things that are not faces. No detector: the sheets are made all the same.

THE LEDGER. The clip's record in media.jsonl gets people {status: "unreviewed", sheets, frames, gain, hint}. A review a
person already recorded for the same, unchanged clip is left alone. This tool writes no other status, ever. After
looking at every sheet, the person records the result:

    python tools/ledger.py people <clip> --status none|behind|distant|identifiable --by NAME
                                  [--clean-window A-B] [--crop "enlarged 8 % from the right edge"] [--permission "..."]
"""
import argparse, json, math, os, re, shutil, subprocess, sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
GAIN_MIN, GAIN_MAX, GAIN_TARGET = 1.6, 2.4, 150.0       # gain = target / mean luma, held inside [1.6, 2.4]
MAX_FRAMES, THUMB_W, COLS, ROWS, LABEL_H = 150, 320, 6, 5, 20
EDGE, EDGE_ROWS, EDGE_PAIRS, RULER_H, RULER_W = 0.22, 2, 4, 18, 34
IMAGE_EXT = ('.jpg', '.jpeg', '.png', '.webp', '.bmp')
VIDEO_EXT = ('.mp4', '.mov', '.mkv', '.webm')
INK, PAPER, MARK = (236, 240, 244), (18, 22, 28), (255, 196, 0)
_FONTS = {}


def _font(px):
    if px not in _FONTS:
        f = None
        for p in ('C:/Windows/Fonts/segoeui.ttf', 'C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                  '/System/Library/Fonts/Supplemental/Arial.ttf'):
            if os.path.exists(p):
                try:
                    f = ImageFont.truetype(p, px); break
                except OSError:
                    continue
        if f is None:
            try:
                f = ImageFont.load_default(size=px)
            except TypeError:                                # an older Pillow: its one built-in size
                f = ImageFont.load_default()
        _FONTS[px] = f
    return _FONTS[px]


def slug(rel):
    return re.sub(r'[^A-Za-z0-9]+', '_', rel.strip('/\\')).strip('_') or 'clip'


# ----------------------------------------------------------------------------------------------- reading a clip
def _frame_no(name, position):
    """The number a person will trim by: the last run of digits in the file name, else the 1-based position."""
    m = re.findall(r'\d+', os.path.splitext(os.path.basename(name))[0])
    return int(m[-1]) if m else position


def probe_video(path):
    """{'w', 'h', 'fps', 'frames'} of a video through ffprobe; frames are counted, not trusted from the header."""
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                        'stream=width,height,r_frame_rate,nb_read_packets', '-of', 'json', path], capture_output=True, text=True)
    try:
        s = json.loads(r.stdout or '{}')['streams'][0]
        num, den = (s.get('r_frame_rate') or '30/1').split('/')
        return {'w': int(s['width']), 'h': int(s['height']), 'fps': float(num) / float(den or 1), 'frames': int(s.get('nb_read_packets') or 0)}
    except (KeyError, IndexError, ValueError, ZeroDivisionError):
        raise RuntimeError('ffprobe could not read %s' % path)


def describe(clip):
    """{'kind': 'frames' | 'video' | 'image', 'frames': n, 'fps': f | None, 'w', 'h', 'files': [...]} or RuntimeError."""
    if os.path.isdir(clip):
        # by frame number, then by name: f_1000.jpg comes after f_999.jpg, not between f_100.jpg and f_101.jpg
        files = sorted((f for f in os.listdir(clip) if f.lower().endswith(IMAGE_EXT)), key=lambda f: (_frame_no(f, 0), f))
        if not files:
            raise RuntimeError('no frames (%s) in %s' % (', '.join(IMAGE_EXT), clip))
        fps = None
        meta = os.path.join(clip, 'meta.json')
        if os.path.exists(meta):
            try:
                fps = float(json.load(open(meta, encoding='utf-8')).get('fps') or 0) or None
            except (ValueError, TypeError, AttributeError):
                fps = None
        size = None
        for f in files:                                        # the picture size comes from the first frame that opens
            try:
                with Image.open(os.path.join(clip, f)) as im:
                    size = im.size
                break
            except (OSError, ValueError, SyntaxError):
                continue
        if size is None:
            raise RuntimeError('no frame in %s could be opened as an image' % clip)
        return {'kind': 'frames', 'frames': len(files), 'fps': fps, 'w': size[0], 'h': size[1], 'files': files, 'unreadable': []}
    if not os.path.isfile(clip):
        raise RuntimeError('no such clip: %s' % clip)
    if clip.lower().endswith(IMAGE_EXT):
        try:
            with Image.open(clip) as im:
                w, h = im.size
        except (OSError, ValueError, SyntaxError):
            raise RuntimeError('%s could not be opened as an image' % clip)
        return {'kind': 'image', 'frames': 1, 'fps': None, 'w': w, 'h': h, 'files': [os.path.basename(clip)]}
    if clip.lower().endswith(VIDEO_EXT):
        v = probe_video(clip)
        if v['frames'] <= 0:
            raise RuntimeError('no video frames in %s' % clip)
        return dict(v, kind='video', files=[])
    raise RuntimeError('%s is neither a folder of frames, a video nor an image' % clip)


def iter_frames(clip, info, every=1, first=None, last=None):
    """Yield (frame number, PIL RGB image) for every `every`-th frame whose number lies in [first, last]. One frame is
    held in memory at a time: a folder is opened file by file, a video is read as raw frames from one ffmpeg pipe. A
    file in a folder that does not decode is passed over and named in info['unreadable']: the run says so, because a
    frame that is not on the sheets has not been looked at."""
    every = max(1, int(every))
    if info['kind'] == 'image':
        yield 1, Image.open(clip).convert('RGB')
        return
    if info['kind'] == 'frames':
        picked = [(_frame_no(f, i + 1), f) for i, f in enumerate(info['files'])]
        picked = [x for x in picked if (first is None or x[0] >= first) and (last is None or x[0] <= last)]
        for n, f in picked[::every]:
            try:
                with Image.open(os.path.join(clip, f)) as im:
                    frame = im.convert('RGB')
            except (OSError, ValueError, SyntaxError):
                if f not in info.setdefault('unreadable', []):
                    info['unreadable'].append(f)
                continue
            yield n, frame
        return
    w, h = info['w'], info['h']
    a, b = max(1, first or 1), min(info['frames'], last or info['frames'])
    # select keeps the wanted frames; setpts renumbers them so the muxer neither drops nor repeats one
    vf = "select='between(n\\,%d\\,%d)*not(mod(n-%d\\,%d))',setpts=N/FRAME_RATE/TB" % (a - 1, b - 1, a - 1, every)
    # -noautorotate: the frames arrive at the size ffprobe reported, whatever rotation tag the file carries
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-noautorotate', '-i', clip, '-vf', vf, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        n, size = a, w * h * 3
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            yield n, Image.frombytes('RGB', (w, h), buf)
            n += every
    finally:
        p.stdout.close(); p.kill(); p.wait()


# ----------------------------------------------------------------------------------------------- brightness
def mean_luma(im):
    g = im.convert('L').resize((64, 36), Image.BILINEAR)
    px = g.tobytes()
    return sum(px) / float(len(px))


def pick_gain(luma, asked=None):
    """(gain, note). Asked for: held inside [1.6, 2.4]. Otherwise target / mean luma, held inside the same range."""
    if asked is not None:
        g = min(GAIN_MAX, max(GAIN_MIN, float(asked)))
        return g, ('' if abs(g - float(asked)) < 1e-9 else 'gain %.2f asked for, held at %.1f (the range is %.1f to %.1f)' % (float(asked), g, GAIN_MIN, GAIN_MAX))
    return round(min(GAIN_MAX, max(GAIN_MIN, GAIN_TARGET / max(1.0, luma))), 2), ''


def brighten(im, gain):
    lut = [min(255, int(round(v * gain))) for v in range(256)]
    return im.point(lut * 3)


# ----------------------------------------------------------------------------------------------- the face hint
def face_detector(model=None, off=False):
    """(detect, name, note). detect(PIL RGB image) -> [[x, y, w, h], ...] in the image's own pixels, or None when no
    detector is available on this machine. Nothing is ever downloaded."""
    if off:
        return None, None, 'face hint off (--no-faces)'
    try:
        import cv2
        import numpy as np
    except Exception as e:
        return None, None, 'no face hint: OpenCV is not installed (%s)' % type(e).__name__
    cascades = []
    if hasattr(cv2, 'CascadeClassifier') and getattr(getattr(cv2, 'data', None), 'haarcascades', None):
        for f in ('haarcascade_frontalface_default.xml', 'haarcascade_profileface.xml'):
            p = os.path.join(cv2.data.haarcascades, f)
            if os.path.exists(p):
                try:
                    c = cv2.CascadeClassifier(p)
                    if not c.empty():
                        cascades.append(c)
                except Exception:
                    pass
    if cascades:
        def detect(im):
            g = np.asarray(im.convert('L'))
            k = min(1.0, 960.0 / g.shape[1])
            if k < 1.0:
                g = cv2.resize(g, (int(g.shape[1] * k), int(g.shape[0] * k)), interpolation=cv2.INTER_AREA)
            out = []
            for c in cascades:
                for (x, y, w, h) in c.detectMultiScale(g, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20)):
                    out.append([int(x / k), int(y / k), int(w / k), int(h / k)])
            return out
        return detect, 'opencv cascade (%d)' % len(cascades), ''
    if model and os.path.isfile(model) and hasattr(cv2, 'FaceDetectorYN'):
        try:
            det = cv2.FaceDetectorYN.create(model, '', (320, 320), 0.6, 0.3, 500)
        except Exception as e:
            return None, None, 'no face hint: the model %s did not load (%s)' % (os.path.basename(model), type(e).__name__)

        def detect(im):
            bgr = np.asarray(im.convert('RGB'))[:, :, ::-1].copy()
            det.setInputSize((bgr.shape[1], bgr.shape[0]))
            faces = det.detect(bgr)[1]
            return [] if faces is None else [[int(f[0]), int(f[1]), int(f[2]), int(f[3])] for f in faces]
        return detect, 'local model ' + os.path.basename(model), ''
    if model and not os.path.isfile(model):
        return None, None, 'no face hint: --face-model %s is not a file' % model
    return None, None, 'no face hint: this OpenCV build ships no detector files; pass --face-model with a local detector model to get one'


def ranges(numbers):
    """[1, 2, 3, 7, 9, 10] -> '1-3, 7, 9-10'."""
    out, run = [], []
    for n in sorted(set(numbers)):
        if run and n == run[-1] + 1:
            run.append(n)
        else:
            if run:
                out.append(run)
            run = [n]
    if run:
        out.append(run)
    return ', '.join('%d' % r[0] if len(r) == 1 else '%d-%d' % (r[0], r[-1]) for r in out)


# ----------------------------------------------------------------------------------------------- sheets
class _Pages(object):
    """A row-major grid of equal cells written page by page, so a long clip never sits in memory."""

    def __init__(self, out_dir, stem, cell_w, cell_h, cols, rows, quality=88):
        self.dir, self.stem, self.cw, self.ch, self.cols, self.rows, self.q = out_dir, stem, cell_w, cell_h, cols, rows, quality
        self.page, self.k, self.files = None, 0, []

    def add(self, cell):
        if self.page is None:
            self.page = Image.new('RGB', (self.cw * self.cols, self.ch * self.rows), PAPER)
        self.page.paste(cell, ((self.k % self.cols) * self.cw, (self.k // self.cols) * self.ch))
        self.k += 1
        if self.k == self.cols * self.rows:
            self.flush()

    def flush(self):
        if self.page is None or self.k == 0:
            return
        used = int(math.ceil(self.k / float(self.cols)))
        page = self.page.crop((0, 0, self.cw * self.cols, self.ch * used)) if used < self.rows else self.page
        path = os.path.join(self.dir, '%s_%02d.jpg' % (self.stem, len(self.files) + 1))
        page.save(path, quality=self.q)
        self.files.append(path); self.page, self.k = None, 0


def thumb_cell(im, label, boxes, thumb_w):
    """One contact-sheet cell: the brightened frame at thumb_w wide, hinted regions outlined, the label under it."""
    k = thumb_w / float(im.width)
    th = int(round(im.height * k))
    cell = Image.new('RGB', (thumb_w, th + LABEL_H), PAPER)
    cell.paste(im.resize((thumb_w, th), Image.BILINEAR), (0, 0))
    d = ImageDraw.Draw(cell)
    for x, y, w, h in boxes or []:
        d.rectangle([int(x * k), int(y * k), int((x + w) * k), int((y + h) * k)], outline=MARK, width=2)
    d.text((6, th + 2), label, font=_font(13), fill=MARK if boxes else INK)
    return cell


def ruler_strip(im, x0, x1, scale):
    """The columns [x0, x1) of a frame at `scale`, under a ruler whose numbers are SOURCE x in pixels from the frame's left edge."""
    w, h = int(round((x1 - x0) * scale)), int(round(im.height * scale))
    out = Image.new('RGB', (w, h + RULER_H), PAPER)
    out.paste(im.crop((x0, 0, x1, im.height)).resize((w, h), Image.BILINEAR), (0, RULER_H))
    d, step = ImageDraw.Draw(out), 100 if 100 * scale >= 38 else 200
    for x in range(int(math.ceil(x0 / 50.0)) * 50, x1 + 1, 50):
        px = int(round((x - x0) * scale))
        major = x % step == 0
        d.line([px, RULER_H - (9 if major else 4), px, RULER_H - 1], fill=INK)
        if major and px + 2 < w - 14:
            d.text((px + 2, 0), '%d' % x, font=_font(10), fill=INK)
    return out


def edge_cell(im, label, edge, scale):
    """Left edge | right edge of one frame, each under its ruler, with a ruler in source y down the side and the label on top."""
    ew = max(8, int(round(im.width * edge)))
    left, right = ruler_strip(im, 0, ew, scale), ruler_strip(im, im.width - ew, im.width, scale)
    gap = 6
    cell = Image.new('RGB', (RULER_W + left.width + gap + right.width + gap, LABEL_H + left.height + gap), PAPER)
    d = ImageDraw.Draw(cell)
    d.text((RULER_W, 2), label + '   left edge | right edge, x and y in source px', font=_font(12), fill=INK)
    cell.paste(left, (RULER_W, LABEL_H)); cell.paste(right, (RULER_W + left.width + gap, LABEL_H))
    step = 200 if 200 * scale >= 40 else 400
    for y in range(0, im.height + 1, 100):
        py = LABEL_H + RULER_H + int(round(y * scale))
        d.line([RULER_W - (8 if y % step == 0 else 4), py, RULER_W - 1, py], fill=INK)
        if y % step == 0 and py + 12 < cell.height:
            d.text((1, py + 1), '%d' % y, font=_font(10), fill=INK)
    return cell


# ----------------------------------------------------------------------------------------------- the ledger entry
def _ledger():
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import ledger as LG
    return LG


def pending_entry(project, clip, summary, stretch=False):
    """Record the clip as waiting for a person: people.status "unreviewed" with where the sheets are. A review a person
    recorded for the same, unchanged clip is left alone, and so is an entry that already exists when only a stretch of
    the clip was sheeted. Returns (state, sentence); state is 'pending' | 'kept' | 'outside'."""
    LG = _ledger()
    try:
        rel = os.path.relpath(os.path.abspath(clip), os.path.abspath(project)).replace('\\', '/')
    except ValueError:                                         # another drive
        rel = '../'
    if rel.startswith('../') or os.path.isabs(rel):
        return 'outside', 'not recorded: the clip is outside the project, so the ledger cannot name it'
    L = LG.ledger_for(project)
    rel = L.rel(rel)
    prev = L.current().get(rel)
    if prev is None:
        prev = L.add(rel, added_by='people_check.py', force=True)
    ppl = prev.get('people') or {}
    fresh = L.check_path(rel)[0] == 'ok'
    reviewed = LG.people_state(prev)[0]                        # None or 'unreviewed' unless a named person recorded a review
    if reviewed in LG.PEOPLE_STATUS and reviewed != 'unreviewed' and fresh:
        return 'kept', '%s: the review on record is kept (%s, by %s on %s); the clip has not changed since' % (
            rel, reviewed, ppl.get('reviewed_by') or '?', ppl.get('date') or '?')
    if stretch and ppl.get('sheets') and fresh:
        return 'kept', '%s: still unreviewed; the entry made with the full sheets is unchanged' % rel
    L.amend(rel, people={'status': 'unreviewed', 'clean_window': None, 'crop': None, 'permission': None, 'reviewed_by': None, 'date': None,
                         'note': 'sheets made on %s; not reviewed by a person' % LG.today(), 'sheets': summary['out'], 'frames': summary['frames'],
                         'every': summary['every'], 'gain': summary['gain'], 'hint': summary['hint']})
    return 'pending', '%s recorded as people: unreviewed' % rel


# ----------------------------------------------------------------------------------------------- the run
def run(clip, project=None, every=None, first=None, last=None, max_frames=MAX_FRAMES, gain=None, cols=COLS, edge=EDGE,
        face_model=None, faces=True, ledger=True, detector=None, thumb_w=THUMB_W, verbose=True):
    """Make the sheets for one clip. Returns the summary dict that is also written to people.json. `detector` replaces the
    face detector (a callable image -> boxes); the selftest uses it, since a real detector is not on every machine."""
    project = os.path.abspath(project or os.getcwd())
    clip_abs = clip if os.path.isabs(clip) else os.path.join(project, clip)
    info = describe(clip_abs)
    try:
        rel = os.path.relpath(clip_abs, project).replace('\\', '/')
    except ValueError:                                         # another drive: there is no relative path, the clip is outside the project
        rel = clip_abs.replace('\\', '/')
    outside = rel.startswith('..') or os.path.isabs(rel)
    numbers = [_frame_no(f, i + 1) for i, f in enumerate(info['files'])] if info['kind'] == 'frames' else list(range(1, info['frames'] + 1))
    span = [n for n in numbers if (first is None or n >= first) and (last is None or n <= last)]
    if not span:
        raise RuntimeError('no frame of %s lies between %s and %s (the clip has frames %d to %d)' % (rel, first, last, min(numbers), max(numbers)))
    stretch = first is not None or last is not None
    base = os.path.join(project, 'out', 'qa', 'people', slug(os.path.basename(clip_abs.rstrip('/\\')) if outside else rel))
    out_dir = os.path.join(base, 'frames_%d_%d' % (span[0], span[-1])) if stretch else base      # a stretch never replaces the full sheets
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):                              # sheets of an earlier run must not sit beside the new ones
        p = os.path.join(out_dir, f)
        if re.match(r'^(sheet|edges)_\d+\.jpg$', f):
            try:
                os.remove(p)
            except OSError:                                    # a viewer that locks the sheet it shows
                raise RuntimeError('%s is open in another program. Close it and run again: sheets of an earlier run must not sit beside the new ones' % p)
        elif not stretch and re.match(r'^frames_\d+_\d+$', f) and os.path.isdir(p):
            shutil.rmtree(p, ignore_errors=True)               # stretches measured on the clip as it was
    step = max(1, int(every)) if every else max(1, int(math.ceil(len(span) / float(max(1, max_frames)))))
    # gain: from up to 12 frames spread over the stretch
    probe_step = max(1, len(span) // 12)
    lumas = [mean_luma(im) for _, im in iter_frames(clip_abs, info, probe_step, first, last)]
    luma = sum(lumas) / max(1, len(lumas))
    g, gain_note = pick_gain(luma, gain)
    if detector is not None:
        detect, det_name, det_note = detector, 'supplied', ''
    else:
        detect, det_name, det_note = face_detector(face_model, off=not faces)
    scale = 0.5 if info['h'] >= 900 else (1.0 if info['h'] <= 540 else 0.75)
    ew = max(8, int(round(info['w'] * edge)))
    probe_cell = edge_cell(Image.new('RGB', (info['w'], info['h'])), '', edge, scale)
    sheets = _Pages(out_dir, 'sheet', thumb_w, int(round(info['h'] * thumb_w / float(info['w']))) + LABEL_H, cols, ROWS)
    edges = _Pages(out_dir, 'edges', probe_cell.width, probe_cell.height, EDGE_PAIRS, EDGE_ROWS)
    shown, hinted, boxes_by, resized = [], [], {}, []
    for n, im in iter_frames(clip_abs, info, step, first, last):
        if im.size != (info['w'], info['h']):                  # a frame of another size would spill over its neighbours on the sheet
            im = im.resize((info['w'], info['h']), Image.BILINEAR); resized.append(n)
        bright = brighten(im, g)
        boxes = []
        if detect is not None:
            try:
                boxes = [[int(v) for v in b[:4]] for b in (detect(bright) or [])]
            except Exception as e:                              # a detector that fails is a missing hint, never a missing sheet
                detect, det_note = None, 'face hint stopped at frame %d (%s: %s)' % (n, type(e).__name__, str(e)[:80])
        if boxes:
            hinted.append(n); boxes_by[str(n)] = boxes
        label = 'f %04d' % n + ('  %.2f s' % ((n - 1) / info['fps']) if info.get('fps') else '')
        sheets.add(thumb_cell(bright, label, boxes, thumb_w))
        edges.add(edge_cell(bright, label, edge, scale))
        shown.append(n)
    sheets.flush(); edges.flush()
    if not shown:
        raise RuntimeError('no frame of %s could be read' % rel)
    relp = lambda p: os.path.relpath(p, project).replace('\\', '/')
    hint = {'detector': det_name if detect is not None or hinted else None, 'frames': ranges(hinted), 'note': det_note or
            ('a hint, not a finding: a detector misses profiles, small faces and dark faces, and marks things that are not faces' if det_name else '')}
    summary = {'clip': rel, 'kind': info['kind'], 'size': [info['w'], info['h']], 'fps': info.get('fps'), 'frames': len(span), 'first': span[0], 'last': span[-1],
               'every': step, 'shown': len(shown), 'not_shown': len(span) - len(shown), 'mean_luma': round(luma, 1), 'gain': g, 'gain_note': gain_note,
               'edge': {'fraction': edge, 'source_px': ew, 'scale': scale, 'ruler': 'x and y in source pixels from the top-left corner of the frame'},
               'out': relp(out_dir) + '/', 'sheets': [relp(p) for p in sheets.files], 'edges': [relp(p) for p in edges.files],
               'unreadable': sorted(info.get('unreadable') or []), 'resized': ranges(resized),
               'hint': hint, 'boxes': boxes_by, 'ledger': None,
               'next': 'look at every sheet, then: python tools/ledger.py people %s --status none|behind|distant|identifiable --by NAME '
                       '[--clean-window A-B] [--crop "..."] [--permission "..."]' % rel}
    if ledger:
        try:
            state, sentence = pending_entry(project, clip_abs, summary, stretch)
        except Exception as e:
            state, sentence = 'failed', 'ledger entry not written (%s: %s)' % (type(e).__name__, str(e)[:120])
        summary['ledger'] = {'state': state, 'detail': sentence}
    with open(os.path.join(out_dir, 'people.json'), 'w', encoding='utf-8') as f:
        json.dump(summary, f, indent=1, ensure_ascii=False); f.write('\n')
    if verbose:
        print('people_check  %s  %d frame%s %dx%d, %s, gain %.2f (mean luma %.0f)%s' % (
            rel, len(span), '' if len(span) == 1 else 's', info['w'], info['h'],
            'every frame' if step == 1 else 'one frame in %d: %d of %d frames are NOT on the sheets' % (step, len(span) - len(shown), len(span)),
            g, luma, ('  ' + gain_note) if gain_note else ''))
        print('  sheets  %s  (%d)' % (summary['sheets'][0], len(summary['sheets'])))
        print('  edges   %s  (%d; left and right %.0f %% of the frame, rulers in source px)' % (summary['edges'][0], len(summary['edges']), edge * 100))
        if summary['unreadable']:
            print('  NOT READ  %d file%s could not be opened as an image and %s NOT on the sheets: %s' % (
                len(summary['unreadable']), '' if len(summary['unreadable']) == 1 else 's', 'is' if len(summary['unreadable']) == 1 else 'are',
                ', '.join(summary['unreadable'][:8]) + (' ...' if len(summary['unreadable']) > 8 else '')))
        if summary['resized']:
            print('  note    frames %s are not %dx%d and were resized for the sheets: their rulers are approximate' % (summary['resized'], info['w'], info['h']))
        print('  hint    %s' % (('face-like regions in frames %s; %s' % (hint['frames'], hint['note'])) if hinted else (hint['note'] or 'no face-like region marked; that clears nothing')))
        if summary['ledger']:
            print('  ledger  %s' % summary['ledger']['detail'])
        print('  next    %s' % summary['next'])
    return summary


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given (a --project that is not a folder is
    refused by the command line), else upwards from the working directory and from this file."""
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


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('clip', nargs='?', help='a folder of frames, a video file or one image (relative to the project)')
    ap.add_argument('--project'); ap.add_argument('--every', type=int, help='sample every Nth frame (default: every frame up to --max-frames)')
    ap.add_argument('--from', dest='first', type=int, help='first frame number to show'); ap.add_argument('--to', dest='last', type=int, help='last frame number to show')
    ap.add_argument('--max-frames', type=int, default=MAX_FRAMES); ap.add_argument('--gain', type=float, help='%.1f to %.1f (default: from the clip)' % (GAIN_MIN, GAIN_MAX))
    ap.add_argument('--cols', type=int, default=COLS); ap.add_argument('--edge', type=float, default=EDGE, help='fraction of the width shown at each edge (default 0.22)')
    ap.add_argument('--face-model', help='a local face-detector model file (never downloaded)'); ap.add_argument('--no-faces', action='store_true')
    ap.add_argument('--no-ledger', action='store_true'); ap.add_argument('--json', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if not ns.clip:
        ap.print_help(); return 2
    if not 0.05 <= ns.edge <= 0.5 or ns.cols < 1 or ns.max_frames < 1:
        print('people_check.py: --edge is 0.05 to 0.5, --cols and --max-frames are at least 1', file=sys.stderr); return 2
    if ns.project and not os.path.isdir(ns.project):           # a mistyped path is never looked up in the folders above it: that would be another film
        print('people_check.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    project = find_project(ns.project)
    if ns.project and not os.path.exists(os.path.join(project, 'film.json')):
        print('people_check.py: no film.json in %s' % project, file=sys.stderr); return 2
    try:
        s = run(ns.clip, project, ns.every, ns.first, ns.last, ns.max_frames, ns.gain, ns.cols, ns.edge, ns.face_model,
                not ns.no_faces, not ns.no_ledger, verbose=not ns.json)
    except RuntimeError as e:
        print('people_check.py: %s' % e, file=sys.stderr); return 1
    if ns.json:
        print(json.dumps(s, indent=1, ensure_ascii=False))
    return 0


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """Synthetic dark frames with a figure at the left edge early and at the right edge late: sheets, rulers, sampling,
    gain, the hint plumbing with a stub detector, and the one thing that matters most: the tool never clears a clip."""
    import shutil, tempfile
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    td = tempfile.mkdtemp(prefix='people_check_')
    try:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        clip = os.path.join(td, 'broll', 'yard'); os.makedirs(clip)
        W, H = 480, 270
        for n in range(1, 13):
            im = Image.new('RGB', (W, H), (26, 30, 36))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 150, W, H], fill=(34, 38, 44))                                   # the ground
            if n <= 4:
                d.rectangle([6, 90, 30, 200], fill=(70, 62, 58))                             # a figure at the left edge, frames 1-4
            if n >= 9:
                d.rectangle([W - 40, 100, W - 18, 205], fill=(64, 60, 70))                   # another at the right edge, frames 9-12
            im.save(os.path.join(clip, 'f_%04d.jpg' % n), quality=92)
        LG = _ledger()
        s = run('broll/yard', td, verbose=False)
        out = os.path.join(td, s['out'])
        t(s['frames'] == 12 and s['shown'] == 12 and s['every'] == 1 and s['not_shown'] == 0, 'every frame of a short clip is on the sheets (%d of %d)' % (s['shown'], s['frames']))
        t(s['gain'] == GAIN_MAX and GAIN_MIN <= s['gain'] <= GAIN_MAX, 'a dark clip (mean luma %.0f) is shown at gain %.1f' % (s['mean_luma'], s['gain']))
        sh = Image.open(os.path.join(td, s['sheets'][0])).convert('L')
        cell_h = int(round(H * THUMB_W / float(W))) + LABEL_H
        t(sh.size == (THUMB_W * COLS, cell_h * 2), 'contact sheet: %d columns, 2 rows used for 12 frames (%dx%d)' % (COLS, sh.width, sh.height))
        lit = sum(sh.crop((40, 20, 280, 60)).tobytes()) / float(240 * 40)
        t(lit > 1.9 * 30, 'the frames are brightened (a background of luma 30 reads %.0f on the sheet)' % lit)
        ed = Image.open(os.path.join(td, s['edges'][0])).convert('L')
        band = ed.crop((RULER_W, LABEL_H, RULER_W + 100, LABEL_H + RULER_H))
        t(len(s['edges']) == 2 and max(band.tobytes()) > 200 and min(band.tobytes()) < 60, 'edge sheets carry a ruler above each strip (%d sheets of %d frames)' % (len(s['edges']), EDGE_PAIRS * EDGE_ROWS))
        t(s['edge']['source_px'] == int(round(W * EDGE)) and s['edge']['scale'] == 1.0, 'edge strips: %d source px each, at full size for a %d-line source' % (s['edge']['source_px'], H))
        fig = ed.crop((RULER_W + 6, LABEL_H + RULER_H + 100, RULER_W + 30, LABEL_H + RULER_H + 190))
        t(sum(fig.tobytes()) / float(fig.width * fig.height) > 120, 'the figure at the left edge of frame 1 is plain to see on the edge sheet')
        rec = LG.Ledger(td).get('broll/yard/')
        t(rec is not None and LG.is_third_party(rec) and rec['people']['status'] == 'unreviewed' and rec['people']['sheets'] == s['out'] and s['ledger']['state'] == 'pending',
          'the ledger gets a pending entry: third-party footage, people unreviewed, sheets %s' % s['out'])
        t(LG.people_state(rec)[1] is False, 'a clip with sheets and no review is NOT cleared')
        t(s['hint']['detector'] is None or s['hint']['detector'].startswith(('opencv', 'local')), 'face hint: %s' % (s['hint']['note'] or s['hint']['detector']))
        # the hint plumbing, with a stub that "sees" a face wherever the left edge is bright
        stub = lambda im: [[6, 90, 24, 110]] if mean_luma(im.crop((6, 90, 30, 200))) > 120 else []
        s2 = run('broll/yard', td, detector=stub, verbose=False)
        rec = LG.Ledger(td).get('broll/yard/')
        t(s2['hint']['frames'] == '1-4' and sorted(s2['boxes']) == ['1', '2', '3', '4'], 'a detector hint lists the frames it marked (%s)' % s2['hint']['frames'])
        t(rec['people']['status'] == 'unreviewed' and rec['people']['hint']['frames'] == '1-4', 'a hint changes nothing: frames 5-12 unmarked, the clip is still unreviewed')
        boom = lambda im: (_ for _ in ()).throw(ValueError('detector broke'))
        s3 = run('broll/yard', td, detector=boom, verbose=False)
        t(s3['shown'] == 12 and 'stopped' in s3['hint']['note'] and len(s3['sheets']) == 1, 'a detector that fails costs the hint, never the sheets')
        # sampling and ranges
        s4 = run('broll/yard', td, max_frames=5, ledger=False, verbose=False)
        t(s4['every'] == 3 and s4['shown'] == 4 and s4['not_shown'] == 8, 'a clip longer than --max-frames is sampled and says how many frames are not shown (%d)' % s4['not_shown'])
        s5 = run('broll/yard', td, first=8, last=10, every=1, verbose=False)
        t(s5['shown'] == 3 and (s5['first'], s5['last']) == (8, 10), 'a boundary is measured with --from 8 --to 10 --every 1 (3 frames)')
        t(s5['out'].endswith('broll_yard/frames_8_10/') and os.path.exists(os.path.join(td, s3['sheets'][0])) and s5['ledger']['state'] == 'kept'
          and LG.Ledger(td).get('broll/yard/')['people']['frames'] == 12, 'a stretch has its own folder: the full sheets and the ledger entry are left as they were')
        t(pick_gain(40, 3.0)[0] == GAIN_MAX and 'held' in pick_gain(40, 3.0)[1] and pick_gain(40, 1.0)[0] == GAIN_MIN and pick_gain(200)[0] == GAIN_MIN and pick_gain(75)[0] == 2.0,
          'gain stays inside %.1f to %.1f: asked 3.0 -> %.1f, asked 1.0 -> %.1f, daylight -> %.1f, luma 75 -> 2.0' % (GAIN_MIN, GAIN_MAX, GAIN_MAX, GAIN_MIN, GAIN_MIN))
        # a person's review is kept while the clip is unchanged, and is gone when the clip changes
        L = LG.Ledger(td)
        L.record_people('broll/yard/', 'behind', 'A. Reviewer', [5, 8], 'none needed')
        s6 = run('broll/yard', td, verbose=False)
        rec = L.get('broll/yard/')
        t(s6['ledger']['state'] == 'kept' and rec['people']['status'] == 'behind' and rec['people']['clean_window'] == [5, 8], 'a recorded review of the unchanged clip is left alone')
        Image.new('RGB', (W, H), (40, 44, 50)).save(os.path.join(clip, 'f_0013.jpg'))
        s7 = run('broll/yard', td, verbose=False)
        rec = L.get('broll/yard/')
        t(s7['ledger']['state'] == 'pending' and rec['people']['status'] == 'unreviewed' and s7['frames'] == 13, 'the clip grew by a frame: the old review no longer stands')
        statuses = sorted({(r.get('people') or {}).get('status') for r in L.records() if (r.get('people') or {}).get('status')})
        src = open(os.path.abspath(__file__), encoding='utf-8').read().split('\ndef selftest():')[0]
        t(re.findall(r"'status':\s*'(\w+)'", src) == ['unreviewed'] and 'record_people' not in src,
          'the tool writes one status only, "unreviewed" (statuses in this ledger: %s; "behind" came from the person)' % ', '.join(statuses))
        # odd clips: more than 999 frames with three-digit names, a file that is not an image, a frame of another size, another drive
        long_clip = os.path.join(td, 'broll', 'long take'); os.makedirs(long_clip)
        for n in range(1, 1004):
            Image.new('RGB', (64, 36), (20 + n % 40, 30, 40)).save(os.path.join(long_clip, 'f_%03d.jpg' % n), quality=60)
        sl = run('broll/long take', td, first=995, last=1003, every=1, ledger=False, verbose=False)
        t((sl['first'], sl['last'], sl['shown']) == (995, 1003, 9) and sl['out'].endswith('broll_long_take/frames_995_1003/'),
          'frames are read in the order of their numbers: f_1000.jpg follows f_999.jpg (%d to %d, %d shown)' % (sl['first'], sl['last'], sl['shown']))
        with open(os.path.join(clip, 'a_broken.jpg'), 'wb') as f:
            f.write(b'not a picture')
        Image.new('RGB', (W // 2, H // 2), (40, 44, 50)).save(os.path.join(clip, 'f_0014.jpg'))
        sb = run('broll/yard', td, ledger=False, verbose=False)
        t(sb['unreadable'] == ['a_broken.jpg'] and sb['shown'] == 14 and sb['not_shown'] == 1 and sb['resized'] == '14',
          'a file that is not an image is named and counted as not shown; a frame of another size is resized and named (%s, %s)' % (sb['unreadable'], sb['resized']))
        os.remove(os.path.join(clip, 'a_broken.jpg')); os.remove(os.path.join(clip, 'f_0014.jpg'))
        junk = os.path.join(td, 'broll', 'junk'); os.makedirs(junk)
        with open(os.path.join(junk, 'f_0001.jpg'), 'wb') as f:
            f.write(b'not a picture')
        try:
            run('broll/junk', td, verbose=False); t(False, 'a folder with no readable frame must be refused')
        except RuntimeError as e:
            t('could be opened' in str(e), 'a folder with no readable frame is refused with a plain sentence')
        elsewhere = os.path.join(td, 'elsewhere'); os.makedirs(elsewhere)
        Image.new('RGB', (W, H), (40, 44, 50)).save(os.path.join(elsewhere, 'f_0001.jpg'))
        real_relpath = os.path.relpath
        try:                                                   # what Windows answers for a clip on another drive than the project
            os.path.relpath = lambda p, start=os.curdir: (_ for _ in ()).throw(ValueError('path is on another mount')) \
                if os.path.abspath(p) == os.path.abspath(elsewhere) else real_relpath(p, start)
            se = run(elsewhere, td, verbose=False)
        finally:
            os.path.relpath = real_relpath
        t(se['ledger']['state'] == 'outside' and se['out'].endswith('people/elsewhere/') and se['shown'] == 1, 'a clip on another drive gets its sheets and no ledger entry (%s)' % se['ledger']['state'])
        # one image, a video, a clip that is not there
        s8 = run('broll/yard/f_0001.jpg', td, ledger=False, verbose=False)
        t(s8['kind'] == 'image' and s8['shown'] == 1, 'one image is a clip of one frame')
        os.makedirs(os.path.join(td, 'assets'), exist_ok=True)
        Image.new('RGB', (W, H), (60, 66, 72)).save(os.path.join(td, 'assets', 'team_photo.jpg'))
        run('assets/team_photo.jpg', td, verbose=False)
        photo = L.get('assets/team_photo.jpg')
        t(photo['kind'] == 'image' and photo['people']['status'] == 'unreviewed' and LG.people_state(photo)[1] is False, 'a still photo gets the same pending entry on its image record')
        have = shutil.which('ffmpeg') and shutil.which('ffprobe')
        if have:
            vid = os.path.join(td, 'assets', 'yard.mp4')
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-framerate', '12', '-i', os.path.join(clip, 'f_%04d.jpg'), '-c:v', 'libx264',
                                '-pix_fmt', 'yuv420p', '-r', '12', vid], capture_output=True)
            if r.returncode == 0:
                s9 = run('assets/yard.mp4', td, verbose=False)
                t(s9['kind'] == 'video' and s9['frames'] == 13 and s9['shown'] == 13 and s9['fps'] == 12.0 and os.path.exists(os.path.join(td, s9['sheets'][0])),
                  'a video is read frame by frame through one ffmpeg pipe (%d frames at %.0f fps)' % (s9['frames'], s9['fps']))
                s10 = run('assets/yard.mp4', td, first=3, last=11, every=4, ledger=False, verbose=False)
                t(s10['shown'] == 3, 'a video stretch: frames 3, 7, 11 with --from 3 --to 11 --every 4 (%d shown)' % s10['shown'])
                t(LG.is_third_party(L.get('assets/yard.mp4')) and L.get('assets/yard.mp4')['people']['status'] == 'unreviewed', 'the video has its own pending entry')
            else:
                print('  note  ffmpeg could not encode the fixture video: the video path was not run')
        else:
            print('  note  ffmpeg / ffprobe not on PATH: the video path was not run (skipped)')
        try:
            run('broll/nowhere', td, verbose=False); t(False, 'a missing clip must be refused')
        except RuntimeError as e:
            t('no such clip' in str(e), 'a missing clip is refused')
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(['--project', td])
        t(code == 2, 'no clip: usage, exit 2')
        # --project: a path that is not a folder is refused, and the film around it is never the one that gets the sheets
        files = lambda: sorted((p, os.path.getsize(p), os.path.getmtime(p)) for p in (os.path.join(r, f) for r, _, fs in os.walk(td) for f in fs))
        was = files()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code, same = main(['broll/yard', '--project', os.path.join(td, 'copies', 'acme-generik')]), files() == was
            inside = main(['broll/yard', '--project', os.path.join(td, 'broll'), '--no-faces', '--no-ledger', '--json'])
        t(code == 2 and 'is not a folder (--project DIR)' in err.getvalue() and same and inside == 0,
          'a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its broll/ for example, stands for the film')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('people_check selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
