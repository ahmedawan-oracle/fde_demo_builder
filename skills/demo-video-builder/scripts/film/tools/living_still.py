# -*- coding: utf-8 -*-
"""living_still.py - a held photograph with one moving region, and a short clip that loops with no visible seam (v5.3, b-roll kit).

    python tools/living_still.py build <clip> --span A,B --region SPEC [--freeze T] [--feather 24]
                                       [--method crossfade|pingpong] [--overlap 0.6] [--plate freeze|median]
                                       [--stabilise] [--fps 30] [--out PATH.mp4] [--project DIR] [--no-ledger] [--force]
    python tools/living_still.py verify <record.living.json> [--frames DIR]
    python tools/living_still.py --selftest
    exit 0 ok, 1 refused or a check failed, 2 usage (a --project that is not a folder is refused: it is never looked
    up in the folders above it)

    SPEC   ellipse:cx,cy,rx,ry | rect:x,y,w,h | polygon:x1,y1,x2,y2,... | a mask image (white = moves) | whole
           in pixels of the clip. `whole` makes no still: it loops the whole picture of a short clip.

WHY. With the camera locked, a real shot that is held needs another source of life, and a stock clip that is shorter
than its slot freezes on its last frame. A frozen photographic plate with one softly edged region that keeps moving
(water, a flag, screens in a room, steam) reads as a photograph taken on the spot. A clip whose end is folded into
its start plays as long as the slot needs.

WHAT IT MAKES. A loop of whole frames, H.264 without loss, BT.709 limited range, the film rate:
    region    every frame is the plate (the frozen frame, or the per-pixel median of the span) with the region of one
              source frame laid in through a feathered mask. Outside the region's box every frame is the same bytes.
    whole     the frames of the span, its end cross-faded into its start.
It plays through the footage lane like any seq clip: add the printed entry to clips.json, extract, and give the shot
`play: {at: <shot start>, loop: [0, N - 1]}`. lib/footage.js then shows frame 1 + floor((t - at) * fps) mod N: the
frame is a function of the film time alone, so a cold seek and a stepped render agree across the wrap.
Beside the loop: <stem>.living.json (source sha256, settings, every measurement, the sha256 of each file),
<stem>_plate.png and <stem>_mask.png for the review. With a media ledger, the loop is recorded as derived from its
source (kind, licence, vetting and conditions follow the source; the people review of the extracted frames stays open;
the loop of a plate recorded as made for the film stays the film's own). The loop has the size of its clip: build it
from the 1920x1080 working copy, which is what extraction reads; another size is built with a warning.

THE CHECKS, in the order they run. A refusal is a sentence that says what to change.
    source      upright, square pixels, SDR with BT.709 colours (an HDR or wide-gamut clip needs its working copy first);
                not a product recording (the ledger's own rule): a product screen is shown as it was recorded
    region      at most 25 % of the frame (one region: this is ambient motion, not a second shot)
    span        the loop is at least 1 s long; the span at most 10 s
    camera      the shift of the picture against the frozen frame, measured by phase correlation on up to 16 textured
                patches outside the region, spread over the picture, on eight frames spread over the span. The camera
                is what the largest group of patches agrees on within 0.35 px: a patch on other water, on a flag or
                on a passer-by measures that motion and is outvoted. Refused above 0.5 px. With fewer than four
                patches in agreement the camera is not measured, and the build says so instead of guessing.
                --stabilise measures every frame and moves the region back by its shift, for a slow drift of up to
                8 px. (`whole`: the frames that are cross-faded must sit within 0.5 px of each other.)
    edge        temporal deviation of luma on the feather ring, over the same inside the region, both with the noise
                outside the region taken off: warn above 0.35, refused above 0.6 (motion crosses the edge of the
                region). Refused when the inside does not move at all (under 0.5 level above the noise).
    seam        after the build: the luma difference inside the region from the last frame to the first, over the mean
                difference between neighbouring frames: refused above 1.5
    crossfade   a span of n frames with an overlap of m gives a loop of n - m: its last m frames mix the end of the span
                into its start, the start gaining weight frame by frame. A cross-fade ghosts on motion that travels;
                pingpong (the span forwards, then backwards: 2n - 2 frames) suits motion with no direction, and only a
                region (it keeps every frame in memory).
The record also carries two numbers for the film's own gates: the change of the whole frame per half second (the
`no long freeze` test needs 0.25 level; a small or slow region under it will read as frozen after `max_hold`), and a
`holdBg` value for a shot that declares `hold` (gates/hold_gate.py: only the declared background may move).

VERIFY re-measures a finished loop, or the frames extracted from it (--frames broll/<clip>): the picture outside the
region's box is identical in every frame (within 2 levels on JPEG frames), the seam, the plate against the loop on the
outer feather (under 2 levels), and that the region changes at all.
"""
import argparse, json, math, os, re, shutil, subprocess, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import ingest as IG                                         # the working-copy encoder settings, the ledger entry, Refused
from grade import file_sha256

COL = IG.COL                                                # the delivery colour policy (tools/colour.py), or None in a tree without it

FILM_FPS = 30
MAX_REGION, MIN_LOOP_S, MAX_SPAN_S, MAX_OVERLAP_S = 0.25, 1.0, 10.0, 1.0
LOCK_PX, STABILISE_PX = 0.5, 8.0
EDGE_WARN, EDGE_REFUSE, MOVES_MIN = 0.35, 0.6, 0.5
SEAM_MAX = 1.5
PATCHES, PATCH_TEXTURE = 16, 3.0
AGREE_PX, AGREE_MIN = 0.35, 4                               # patches within this of each other measure the same shift; fewer than four agreeing is no measurement
FREEZE_FLOOR = 0.25                                         # qa_film.py `no long freeze`: mean change per half second, levels
RECORD_EXT = '.living.json'
RGB_TO_POLICY = 'scale=flags=lanczos+accurate_rnd+full_chroma_int:in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p'   # only without tools/colour.py
FILM_SIZE = IG.FILM_SIZE
LUMA = np.array([0.299, 0.587, 0.114], np.float32)
Refused = IG.Refused


# ----------------------------------------------------------------------------------------------- the region
def region_mask(spec, w, h, feather=24, base=None):
    """(mask float32 (h, w) in 0..1, box [x0, y0, x1, y1]) for a region spec, or (None, None) for `whole`.
    The hard shape is blurred by a Gaussian of sigma feather / 2.5, so the edge ramps over about one feather width."""
    spec = str(spec).strip()
    if spec.lower() == 'whole':
        return None, None
    hard = Image.new('L', (w, h), 0)
    d = ImageDraw.Draw(hard)
    kind, _, rest = spec.partition(':')
    try:
        nums = [float(v) for v in rest.split(',')] if rest else []
    except ValueError:
        nums = None
    if kind.lower() == 'ellipse' and nums and len(nums) == 4:
        cx, cy, rx, ry = nums
        d.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
    elif kind.lower() == 'rect' and nums and len(nums) == 4:
        x, y, rw, rh = nums
        d.rectangle((x, y, x + rw - 1, y + rh - 1), fill=255)
    elif kind.lower() == 'polygon' and nums and len(nums) >= 6 and len(nums) % 2 == 0:
        d.polygon(list(zip(nums[0::2], nums[1::2])), fill=255)
    else:
        path = spec if os.path.isabs(spec) else os.path.join(base or os.getcwd(), spec)
        if not os.path.isfile(path):
            raise Refused('--region is ellipse:cx,cy,rx,ry, rect:x,y,w,h, polygon:x1,y1,..., a mask image or whole (got %r)' % spec)
        with Image.open(path) as im:
            hard = im.convert('L')
        if hard.size != (w, h):
            raise Refused('the mask image is %dx%d and the clip is %dx%d' % (hard.size + (w, h)))
    if feather > 0:
        hard = hard.filter(ImageFilter.GaussianBlur(feather / 2.5))
    mask = np.asarray(hard, np.float32) / 255.0
    ys, xs = np.nonzero(mask > 1.0 / 255.0)
    if not len(xs):
        raise Refused('the region is empty: it lies outside the %dx%d picture' % (w, h))
    box = [max(0, int(xs.min()) - 2), max(0, int(ys.min()) - 2), min(w, int(xs.max()) + 3), min(h, int(ys.max()) + 3)]
    return mask, box


# ----------------------------------------------------------------------------------------------- camera lock
def _spectrum(p):
    """The Fourier transform of a patch with its mean taken off, under a Hann window."""
    h, w = p.shape
    return np.fft.fft2((p - p.mean()) * (np.hanning(h)[:, None] * np.hanning(w)[None, :]))


def _shift_from(A, B, up=4, beta=0.6):
    """The shift between two patches from their spectra. The cross-power spectrum is divided by its magnitude to the
    power beta (1 = pure phase correlation, which a few strong waves or a soft picture mislead; 0 = plain correlation,
    which the window pulls toward zero; 0.6 was the most accurate on sharp, soft and noisy test textures). The
    correlation is evaluated on a grid `up` times finer than the pixels and its peak refined by a parabola."""
    h, w = A.shape
    R = A * np.conj(B)
    mag = np.abs(R)
    R = R / np.maximum(mag, 1e-12 * max(float(mag.max()), 1e-30)) ** beta
    H, W, hy, hx = h * up, w * up, h // 2, w // 2
    P = np.zeros((H, W), complex)
    P[:hy, :hx] = R[:hy, :hx]; P[:hy, W - hx:] = R[:hy, w - hx:]; P[H - hy:, :hx] = R[h - hy:, :hx]; P[H - hy:, W - hx:] = R[h - hy:, w - hx:]
    c = np.real(np.fft.ifft2(P))
    py, px = np.unravel_index(int(np.argmax(c)), c.shape)

    def refine(lo, mid, hi):
        den = lo - 2.0 * mid + hi
        return 0.0 if abs(den) < 1e-12 else max(-0.5, min(0.5, 0.5 * (lo - hi) / den))
    fy = (py + refine(c[(py - 1) % H, px], c[py, px], c[(py + 1) % H, px])) / up
    fx = (px + refine(c[py, (px - 1) % W], c[py, px], c[py, (px + 1) % W])) / up
    if fy > h / 2.0: fy -= h
    if fx > w / 2.0: fx -= w
    return -float(fx), -float(fy)


def phase_shift(a, b):
    """How far picture b has moved against picture a (same size, 2-D floats): (dx, dy) with b(x, y) = a(x - dx, y - dy).
    Good to about a tenth of a pixel on a textured 32 px patch, a few hundredths on a 64 px one."""
    return _shift_from(_spectrum(a), _spectrum(b))


def pick_patches(gray, box=None, k=PATCHES, margin=4):
    """Up to k textured square patches outside the region's box, spread over the picture: [(x, y, size)]. The picture is
    divided 4 x 4 and every part gives its most textured patch; places left over go to the most textured patches that
    remain. Spread matters: the most textured part of a harbour shot is its water, and patches taken by texture alone
    would all sit on what moves. The patch is 64 px in a picture of 540 lines or more, 32 px in a smaller one."""
    h, w = gray.shape
    size = 64 if min(h, w) >= 540 else 32
    cand = []
    for y in range(margin, h - size - margin + 1, size):
        for x in range(margin, w - size - margin + 1, size):
            if box and not (x + size <= box[0] or x >= box[2] or y + size <= box[1] or y >= box[3]):
                continue
            sd = float(gray[y:y + size, x:x + size].std())
            if sd >= PATCH_TEXTURE:
                cand.append((sd, x, y))
    cand.sort(reverse=True)
    part, rest = {}, []
    for c in cand:
        cell = (min(3, (c[1] + size // 2) * 4 // w), min(3, (c[2] + size // 2) * 4 // h))
        if cell not in part:
            part[cell] = c
        else:
            rest.append(c)
    out = sorted(part.values(), reverse=True)[:k]
    out += rest[:k - len(out)]
    return [(x, y, size) for _, x, y in out]


def patch_spectra(gray, patches):
    return [_spectrum(gray[y:y + n, x:x + n]) for x, y, n in patches]


def global_shift(ref_spectra, cur, patches):
    """The shift of the picture `cur` against the reference: (dx, dy, how many patches agree on it). `ref_spectra` is
    patch_spectra() of the reference picture. Every patch measures a shift; the camera is what the largest group of
    patches agrees on within AGREE_PX. A patch on water, on a flag or on a passer-by measures that motion, not the
    camera, and is outvoted by the patches on what stands still. Two groups of the same size: the one that moved
    further counts, so that a doubt ends in a refusal and not in a plate that slides. (0, 0, 0) with no patch."""
    if not patches:
        return 0.0, 0.0, 0
    s = np.array([_shift_from(A, _spectrum(cur[y:y + n, x:x + n])) for A, (x, y, n) in zip(ref_spectra, patches)])
    near = np.hypot(s[:, None, 0] - s[None, :, 0], s[:, None, 1] - s[None, :, 1]) <= AGREE_PX
    votes = near.sum(axis=1)
    groups = [s[near[i]] for i in range(len(s)) if votes[i] == votes.max()]
    centre = lambda g: (float(np.median(g[:, 0])), float(np.median(g[:, 1])))
    group = max(groups, key=lambda g: math.hypot(*centre(g)))
    return centre(group) + (int(len(group)),)


# ----------------------------------------------------------------------------------------------- frames in, frames out
def span_frames(path, a, b, fps, size):
    """The frames of [a, b) at the film rate (the nearest frame in time), uint8 RGB, one at a time."""
    w, h = size
    n = int(round((b - a) * fps))
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', IG._floor6(a), '-t', IG._floor6(b - a + 0.5 / fps), '-i', path, '-map', '0:v:0',
           '-vf', 'fps=%d:round=near' % fps, '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        for _ in range(n):
            buf = p.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close(); p.wait()


def loop_frames(path, size):
    """Every frame of a finished loop, uint8 RGB, one at a time."""
    w, h = size
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        while True:
            buf = p.stdout.read(w * h * 3)
            if len(buf) < w * h * 3:
                break
            yield np.frombuffer(buf, np.uint8).reshape(h, w, 3)
    finally:
        p.stdout.close(); p.wait()


def _encoder(out, size, fps):
    """ffmpeg reading RGB frames on stdin and writing the loop: H.264 without loss, tagged like a working copy. The
    conversion from RGB is the colour policy's own (tools/colour.py head('rgb')); the end of the chain and the encoder
    arguments are tools/ingest.py's, which take them from the same policy. A tree without tools/colour.py gets the
    same conversion from the string kept here."""
    tail, args = IG.encode_tail(fps, lossless=True)
    from_rgb = COL.head('rgb') if COL is not None else RGB_TO_POLICY
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % size, '-r', str(fps), '-i', '-',
           '-vf', from_rgb + ',' + tail, '-r', str(fps)] + args + [out]
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)


def _sample(frame, box, dx, dy):
    """The region's box of a frame, taken dx, dy further on (bicubic): the region moved back onto the frozen frame."""
    x0, y0, x1, y1 = box
    if abs(dx) < 1e-3 and abs(dy) < 1e-3:
        return frame[y0:y1, x0:x1]
    im = Image.fromarray(frame).transform((x1 - x0, y1 - y0), Image.AFFINE, (1, 0, x0 + dx, 0, 1, y0 + dy), resample=Image.BICUBIC)
    return np.asarray(im)


# ----------------------------------------------------------------------------------------------- build
def default_out(clip, project):
    stem = os.path.splitext(os.path.basename(clip))[0] + '_living.mp4'
    if project and IG._rel(project, clip) is not None:
        return os.path.join(project, 'footage', 'work', stem)
    return os.path.join(os.path.dirname(os.path.abspath(clip)), stem)


def record_path(loop):
    return os.path.splitext(loop)[0] + RECORD_EXT


def build(clip, span, region, freeze=None, feather=24, method='crossfade', overlap=0.6, plate='freeze', stabilise=False, fps=FILM_FPS,
          out=None, project=None, ledger=True, force=False, say=None):
    """Make the loop and its record -> the record. Raises Refused with a sentence when a check does not pass."""
    say = say or (lambda s: None)
    clip = os.path.abspath(clip)
    if not os.path.isfile(clip):
        raise Refused('no such file: %s' % clip)
    if method not in ('crossfade', 'pingpong'):
        raise Refused('--method is crossfade or pingpong')
    if plate not in ('freeze', 'median'):
        raise Refused('--plate is freeze or median')
    if int(fps) < 1:
        raise Refused('--fps is a whole number of frames a second, 1 or more')
    feather = max(0, int(feather))
    project = project or IG.find_project()
    if IG.source_class(project, clip) == 'product':
        raise Refused('%s is a product recording (the ledger records it as one, or no folder on its path is a media folder): a living still is for b-roll, '
                      'and a product screen is shown as it was recorded. Other people\'s footage belongs under footage/' % os.path.basename(clip))
    F = IG.stream_facts(clip)
    if F['rotation'] or abs(F['sar'] - 1.0) > 0.001:
        raise Refused('the clip is stored sideways or with pixels that are not square: make a working copy first (python tools/ingest.py normalise)')
    if F['needs_table']:
        raise Refused('the clip is %s: its frames would be written out flat and tagged as SDR. Make a working copy first (python tools/ingest.py normalise) and build the loop from the copy'
                      % ((F['hdr'] + ' HDR') if F['hdr'] else 'wide-gamut SDR (%s primaries)' % F['primaries']))
    W, H = F['width'], F['height']
    if W % 2 or H % 2:
        raise Refused('the picture is %dx%d: a width and a height that are even are needed' % (W, H))
    a, b = float(span[0]), float(span[1])
    n = int(round((b - a) * fps))
    if b <= a or n > int(MAX_SPAN_S * fps):
        raise Refused('--span A,B: B after A, and at most %.0f s (a loop of 2 to 6 s is enough)' % MAX_SPAN_S)
    if F['duration'] and b > F['duration'] + 0.5 / fps:
        raise Refused('the span ends at %.3f s and %s is %.3f s long: the span runs past the end of the clip' % (b, os.path.basename(clip), F['duration']))
    mask, box = region_mask(region, W, H, feather, base=os.getcwd())
    whole = mask is None
    if whole and method == 'pingpong':
        raise Refused('ping-pong keeps every frame in memory, so it is for a region only: use crossfade for a whole-frame loop')
    m = 0 if method == 'pingpong' else int(round(min(overlap, MAX_OVERLAP_S) * fps))
    if method == 'crossfade' and m < 2:
        raise Refused('--overlap %.2f s is under two frames: a cross-fade needs at least two' % overlap)
    loop_n = (2 * n - 2) if method == 'pingpong' else n - m
    if loop_n < int(MIN_LOOP_S * fps) or (method == 'crossfade' and n < 2 * m + 2):
        raise Refused('a span of %.2f s gives a loop of %.2f s: at least %.0f s is needed (lengthen --span%s)' % (b - a, loop_n / float(fps), MIN_LOOP_S, ', or shorten --overlap' if m else ''))
    share = 1.0 if whole else float(mask.mean())
    if not whole and share > MAX_REGION + 1e-6:
        raise Refused('the region covers %.0f %% of the frame; a living still moves at most %.0f %% (for more, use the clip as a clip)' % (100 * share, 100 * MAX_REGION))
    fi = 0 if freeze is None else int(round((float(freeze) - a) * fps))
    if not 0 <= fi < n:
        raise Refused('--freeze %.3f is not inside the span %.3f to %.3f' % (float(freeze), a, b))
    out = os.path.abspath(out or default_out(clip, project))
    settings = {'span': [round(a, 6), round(b, 6)], 'freeze': round(a + fi / float(fps), 6), 'region': str(region), 'feather': feather, 'method': method,
                'overlap': round(m / float(fps), 6), 'plate': plate, 'stabilise': bool(stabilise), 'fps': fps}
    src_sha = file_sha256(clip)
    old = None
    if os.path.exists(record_path(out)):
        try:
            with open(record_path(out), encoding='utf-8') as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            old = None
    if old and not force and os.path.exists(out) and (old.get('source') or {}).get('sha256') == src_sha and old.get('settings') == settings \
            and ((old.get('files') or {}).get('loop') or {}).get('bytes') == os.path.getsize(out):
        say('unchanged: %s was made from this clip with these settings' % out)
        return dict(old, unchanged=True)
    # ---- pass 1: measure
    hb = None if whole else [box[0] // 2, box[1] // 2, (box[2] + 1) // 2, (box[3] + 1) // 2]
    s1 = s2 = None
    patches, ref_gray, frozen, picks = [], None, None, []
    want = set(int(round(v)) for v in np.linspace(0, n - 1, min(15, n))) if plate == 'median' and not whole else set()
    # the frames the camera is measured on: every frame when the region is to be moved back, else eight spread over the
    # span and the frozen one; for a whole-frame loop, four pairs of the frames that are cross-faded into each other
    if stabilise and not whole:
        measure = set(range(n))
    elif whole:
        pairs = sorted(set(int(round(v)) for v in np.linspace(0, m - 1, 4)))
        measure = set(pairs) | set(n - m + i for i in pairs)
    else:
        measure = set(int(round(v)) for v in np.linspace(0, n - 1, 8)) | {fi}
    shifts = np.zeros((n, 2))
    got, agree = 0, None
    for k, fr in enumerate(span_frames(clip, a, b, fps, (W, H))):
        g = fr.astype(np.float32) @ LUMA
        if k == 0:
            patches = pick_patches(g, None if whole else [box[0] - feather, box[1] - feather, box[2] + feather, box[3] + feather])
            ref_gray = patch_spectra(g, patches)
        if k in measure:
            dx, dy, votes = global_shift(ref_gray, g, patches)
            shifts[k] = (dx, dy)
            agree = votes if agree is None else min(agree, votes)   # the frame on which the fewest patches agree
        half = g[::2, ::2].astype(np.float64)
        s1 = half if s1 is None else s1 + half
        s2 = half * half if s2 is None else s2 + half * half
        if k == fi:
            frozen = fr.copy()
        if k in want:
            picks.append(fr.copy())
        got += 1
    if got < n:
        raise Refused('the clip gave %d frames for the span and %d were expected: the span runs past the end of %s' % (got, n, os.path.basename(clip)))
    warnings, checks = [], {}
    rel = shifts - shifts[fi]                               # against the frozen frame (measured frames only)
    if whole:
        drift = max([float(np.hypot(*(shifts[n - m + i] - shifts[i]))) for i in pairs] or [0.0])
    else:
        drift = max(float(np.hypot(*rel[k])) for k in measure)
    agree = agree or 0
    checks['camera'] = {'patches': len(patches), 'agree': agree, 'drift_px': round(drift, 3), 'limit_px': LOCK_PX, 'stabilised': False}
    if agree < AGREE_MIN:
        if stabilise and not whole:
            raise Refused('the camera could not be measured (%d textured patches outside the region, %d of them agree on one shift; %d are needed), so --stabilise has nothing to go by: '
                          'choose a locked-off stretch' % (len(patches), agree, AGREE_MIN))
        warnings.append('the camera was not measured: %d textured patches outside the region, %d of them agree on one shift (%d are needed). Look at the edge of the region in the loop'
                        % (len(patches), agree, AGREE_MIN))
    elif drift > LOCK_PX:
        if whole:
            raise Refused('the frames that would be cross-faded sit %.2f px apart (limit %.1f): the picture would slide during the fade. Choose a stretch where the camera does not move' % (drift, LOCK_PX))
        if not stabilise:
            raise Refused('the camera moves %.2f px against the frozen frame across the span (limit %.1f px): a frozen plate and a moving region would slide against each other. '
                          'Choose a locked-off stretch, or add --stabilise for a slow drift' % (drift, LOCK_PX))
        if drift > STABILISE_PX:
            raise Refused('the camera moves %.1f px across the span; --stabilise only takes out a drift of up to %.0f px (it cannot undo a turn or a change of perspective)' % (drift, STABILISE_PX))
        checks['camera']['stabilised'] = True
        warnings.append('the region is moved back by the measured camera drift (up to %.2f px), frame by frame' % drift)
    do_stab = checks['camera']['stabilised']
    if not whole:
        sd = np.sqrt(np.maximum(s2 / n - (s1 / n) ** 2, 0.0))[hb[1]:hb[3], hb[0]:hb[2]]
        mh = mask[::2, ::2][hb[1]:hb[3], hb[0]:hb[2]]
        full_sd = np.sqrt(np.maximum(s2 / n - (s1 / n) ** 2, 0.0))
        outside = mask[::2, ::2] < 0.004
        noise = float(np.median(full_sd[outside])) if outside.any() else 0.0
        ring, core = (mh > 0.02) & (mh < 0.98), mh >= 0.98
        if not core.any():
            raise Refused('the region is thinner than its feather: enlarge it, or lower --feather (%d px)' % feather)
        core_sd, ring_sd = max(0.0, float(sd[core].mean()) - noise), max(0.0, float(sd[ring].mean()) - noise) if ring.any() else 0.0
        if core_sd < MOVES_MIN:
            raise Refused('nothing moves inside the region (%.2f level above the noise of the picture; %.1f is needed): place it on what moves' % (core_sd, MOVES_MIN))
        ratio = ring_sd / core_sd
        checks['edge'] = {'inside': round(core_sd, 3), 'ring': round(ring_sd, 3), 'noise': round(noise, 3), 'ratio': round(ratio, 3), 'warn': EDGE_WARN, 'limit': EDGE_REFUSE}
        if ratio > EDGE_REFUSE:
            raise Refused('motion crosses the edge of the region (the feather ring moves %.0f %% as much as the inside; the limit is %.0f %%): move or enlarge the region so that its edge lies on something still'
                          % (100 * ratio, 100 * EDGE_REFUSE))
        if ratio > EDGE_WARN:
            warnings.append('the edge of the region is not quiet (the feather ring moves %.0f %% as much as the inside): look at the edge in the loop' % (100 * ratio))
        plate_img = np.median(np.stack(picks), axis=0).astype(np.uint8) if plate == 'median' else frozen
        x0, y0, x1, y1 = box
        pb, mb = plate_img[y0:y1, x0:x1].astype(np.float32), mask[y0:y1, x0:x1]
        lay = lambda crop: np.clip(np.rint(pb + (crop.astype(np.float32) - pb) * mb[..., None]), 0, 255).astype(np.uint8)
    # ---- pass 2: build
    os.makedirs(os.path.dirname(out), exist_ok=True)
    enc = _encoder(out, (W, H), fps)
    seam = {'first': None, 'prev': None, 'sum': 0.0, 'count': 0, 'wrap': 0.0}
    wsum = 1.0 if whole else float(mb.mean())
    ring_buf, act, bg = [], 0.0, 0.0
    area = 1.0 if whole else (box[2] - box[0]) * (box[3] - box[1]) / float(W * H)

    def emit(part):
        """part: the composited box (region mode) or the whole frame; writes one loop frame and keeps the seam numbers."""
        nonlocal act, bg
        if whole:
            enc.stdin.write(part.tobytes())
        else:
            fr = plate_img.copy(); fr[y0:y1, x0:x1] = part
            enc.stdin.write(fr.tobytes())
        lum = part.astype(np.float32) @ LUMA
        if seam['first'] is None:
            seam['first'] = lum
        else:
            seam['sum'] += float(np.abs(lum - seam['prev']).mean()) / wsum; seam['count'] += 1
        seam['prev'] = lum
        ring_buf.append(lum)
        if len(ring_buf) > fps // 2:
            act = max(act, float(np.abs(lum - ring_buf[0]).mean()) * area)
            ring_buf.pop(0)
        if len(ring_buf) > 3:
            bg = max(bg, float(np.abs(lum - ring_buf[-4]).mean()) * area)

    part_of = (lambda fr, k: fr) if whole else (lambda fr, k: lay(_sample(fr, box, rel[k][0], rel[k][1]) if do_stab else fr[y0:y1, x0:x1]))
    try:
        if method == 'pingpong':
            kept = [part_of(fr, k).copy() for k, fr in enumerate(span_frames(clip, a, b, fps, (W, H)))]
            for p in kept + kept[-2:0:-1]:
                emit(p)
        else:
            head = []
            for k, fr in enumerate(span_frames(clip, a, b, fps, (W, H))):
                p = part_of(fr, k)
                if k < m:
                    head.append(np.array(p, np.uint8))      # kept as bytes: m whole 1080p frames as floats would be 25 MB each
                elif k < n - m:
                    emit(p)
                else:
                    i = k - (n - m)
                    wgt = (i + 1.0) / (m + 1.0)             # the start of the span gains weight frame by frame
                    emit(np.clip(np.rint(p.astype(np.float32) * (1.0 - wgt) + head[i].astype(np.float32) * wgt), 0, 255).astype(np.uint8))
                    head[i] = None
    finally:
        enc.stdin.close()
        err = enc.stderr.read().decode('utf-8', 'replace')
        rc = enc.wait()
    if rc != 0 or not os.path.exists(out):
        raise RuntimeError('ffmpeg could not write the loop: %s' % err.strip()[-300:])
    seam['wrap'] = float(np.abs(seam['first'] - seam['prev']).mean()) / wsum
    mean_step = seam['sum'] / max(1, seam['count'])
    score = seam['wrap'] / mean_step if mean_step > 1e-6 else 0.0
    checks['seam'] = {'wrap': round(seam['wrap'], 3), 'step': round(mean_step, 3), 'score': round(score, 3), 'limit': SEAM_MAX}
    if score > SEAM_MAX:
        os.remove(out)
        raise Refused('the loop jumps where it wraps (the last frame differs from the first %.1f times as much as neighbouring frames do; the limit is %.1f): lengthen --overlap, '
                      'or choose a span whose motion repeats' % (score, SEAM_MAX))
    if (W, H) != tuple(FILM_SIZE):
        warnings.append('the loop is %dx%d; extract_clips.py reads a seq clip from a %dx%d source: build the loop from the working copy (python tools/ingest.py normalise)'
                        % (W, H, FILM_SIZE[0], FILM_SIZE[1]))
    checks['activity'] = {'levels_per_half_second': round(act, 3), 'freeze_floor': FREEZE_FLOOR, 'hold_bg_percent': round(bg / 255.0 * 100.0, 3)}
    if act < FREEZE_FLOOR:
        warnings.append('the whole frame changes %.2f level per half second; the film\'s `no long freeze` test needs %.2f, so a hold longer than qa.json max_hold (5 s) will read as frozen: '
                        'use a larger or livelier region, or keep the hold shorter' % (act, FREEZE_FLOOR))
    stem = os.path.splitext(out)[0]
    files = {'loop': {'path': IG._rel(project, out) or os.path.basename(out), 'sha256': file_sha256(out), 'bytes': os.path.getsize(out)}}
    if not whole:
        Image.fromarray(plate_img).save(stem + '_plate.png')
        Image.fromarray(np.clip(np.rint(mask * 255.0), 0, 255).astype(np.uint8), 'L').save(stem + '_mask.png')
        for key in ('plate', 'mask'):
            p = '%s_%s.png' % (stem, key)
            files[key] = {'path': IG._rel(project, p) or os.path.basename(p), 'sha256': file_sha256(p), 'bytes': os.path.getsize(p)}
    name = re.sub(r'[^a-z0-9_]+', '_', os.path.basename(stem).lower()).strip('_') or 'living'
    hold_bg = math.ceil(checks['activity']['hold_bg_percent'] * 1.5 * 10.0) / 10.0
    rec = {'tool': 'living_still.py', 'version': 1, 'ffmpeg': IG.ffmpeg_version(),
           'source': {'path': IG._rel(project, clip) or os.path.basename(clip), 'sha256': src_sha, 'bytes': os.path.getsize(clip)},
           'settings': settings, 'size': [W, H], 'mode': 'whole' if whole else 'region',
           'region': None if whole else {'box': box, 'share': round(share, 4)},
           'loop': {'frames': loop_n, 'fps': fps, 'period_s': round(loop_n / float(fps), 6)},
           'checks': checks, 'warnings': warnings, 'files': files,
           'clip': {'name': name, 'kind': 'seq', 'file': files['loop']['path'], 't0': 0, 't1': math.floor(loop_n / float(fps) * 1e6) / 1e6, 'crop': [0, 0, W, H], 'broll': True},
           'shot': {'play': {'at': '<the shot\'s t0>', 'loop': [0, loop_n - 1]}, 'hold': 0.3, 'holdBg': max(0.1, hold_bg),
                    'note': 'play.loop repeats the clip for as long as the shot lasts; hold and holdBg are for a shot that declares a hold (hold_gate.py)'}}
    with open(record_path(out), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(rec, fh, indent=1, sort_keys=True); fh.write('\n')
    rec['ledger'] = None
    if ledger and project:
        try:
            state, sentence = IG.ledger_derived(project, out, clip, 'living_still.py', {'from_sha256': src_sha, 'settings': settings, 'record': os.path.basename(record_path(out))},
                                                product=False, description='living still of ' + os.path.basename(clip))
        except Exception as e:                              # the loop is made; a ledger that cannot be written is said, not hidden
            state, sentence = 'failed', 'ledger entry not written (%s: %s)' % (type(e).__name__, str(e)[:120])
        rec['ledger'] = {'state': state, 'detail': sentence}
    return rec


# ----------------------------------------------------------------------------------------------- verify
def verify(record, frames=None):
    """Re-measure a finished loop, or the frames extracted from it -> [(name, ok, detail)]. `record` is the path of a
    .living.json; `frames` a folder of f_NNN.jpg written by extract_clips.py (default: the loop file itself)."""
    with open(record, encoding='utf-8') as fh:
        rec = json.load(fh)
    base = os.path.dirname(os.path.abspath(record))
    W, H = rec['size']
    loop = os.path.splitext(os.path.abspath(record))[0][:-len('.living')] + '.mp4' if record.endswith(RECORD_EXT) else None
    region = rec.get('region')
    if frames:
        names = sorted([f for f in os.listdir(frames) if re.match(r'^f_\d+\.(jpg|jpeg|png)$', f, re.I)], key=lambda f: int(re.search(r'\d+', f).group(0)))
        if not names:
            return [('frames', False, 'no f_NNN.jpg in %s' % frames)]
        def it():
            for f in names:
                with Image.open(os.path.join(frames, f)) as im:
                    yield np.asarray(im.convert('RGB').resize((W, H), Image.LANCZOS) if im.size != (W, H) else im.convert('RGB'))
        src, tol, pad = it(), 2, 16
    else:
        if not loop or not os.path.exists(loop):
            return [('loop', False, 'the loop file beside %s is missing' % os.path.basename(record))]
        if file_sha256(loop) != rec['files']['loop']['sha256']:
            return [('loop', False, '%s is not the file this record was written for (sha256 differs)' % os.path.basename(loop))]
        src, tol, pad = loop_frames(loop, (W, H)), 0, 0
    mask = None
    if region:
        mp = os.path.join(base, os.path.basename(rec['files']['mask']['path']))
        pp = os.path.join(base, os.path.basename(rec['files']['plate']['path']))
        with Image.open(mp) as im:
            mask = np.asarray(im.convert('L'), np.float32) / 255.0
        with Image.open(pp) as im:
            plate = np.asarray(im.convert('RGB'), np.int16)
        x0, y0, x1, y1 = region['box']
        ox0, oy0, ox1, oy1 = max(0, x0 - pad), max(0, y0 - pad), min(W, x1 + pad), min(H, y1 + pad)
        mb = mask[y0:y1, x0:x1]
        outer = (mb > 0.004) & (mb < 0.08)
    first = prev = first_full = None
    n = 0
    worst_out, step_sum, steps, feather_sum, change = 0, 0.0, 0, 0.0, 0.0
    for fr in src:
        part = fr[y0:y1, x0:x1] if region else fr
        lum = part.astype(np.float32) @ LUMA
        if first is None:
            first, first_full = lum, fr.astype(np.int16)
        else:
            step_sum += float(np.abs(lum - prev).mean()); steps += 1
            if region:
                d = np.abs(fr.astype(np.int16) - first_full)
                d[oy0:oy1, ox0:ox1] = 0
                worst_out = max(worst_out, int(d.max()))
        if region and outer.any():
            feather_sum += float(np.abs(part.astype(np.int16) - plate[y0:y1, x0:x1])[outer].mean())
        prev = lum; n += 1
    if n < 2:
        return [('loop', False, 'fewer than two frames could be read')]
    wsum = float(mb.mean()) if region else 1.0
    wrap, step = float(np.abs(first - prev).mean()) / wsum, step_sum / steps / wsum
    score = wrap / step if step > 1e-6 else 0.0
    rows = []
    if region:
        rows.append(('still outside', worst_out <= tol, 'outside the region\'s box%s the largest difference between frames is %d level%s (limit %d)'
                     % (' (16 px of margin on JPEG frames)' if pad else '', worst_out, '' if worst_out == 1 else 's', tol)))
        f = feather_sum / n
        rows.append(('feather', f < 2.0 + (1.0 if pad else 0.0), 'on the outer feather the loop is %.2f level from the plate (limit %.0f)' % (f, 2.0 + (1.0 if pad else 0.0))))
    rows.append(('loop seam', score <= SEAM_MAX and n == rec['loop']['frames'], '%d frames; the wrap differs %.2f times as much as neighbouring frames (limit %.1f)' % (n, score, SEAM_MAX)))
    least = 0.3 if region else 0.01                         # a whole-frame loop may be a quiet shot; it must not be one frame repeated
    rows.append(('region moves' if region else 'picture moves', step >= least, 'neighbouring frames differ by %.2f level inside the %s (at least %s)' % (step, 'region' if region else 'picture', least)))
    return rows


# ----------------------------------------------------------------------------------------------- selftest
def _grain(w, h, seed, sigma=1.4):
    """A seeded, softly blurred noise picture (mean 0, deviation 1): the texture of a wall."""
    a = np.random.default_rng(seed).random((h, w))
    g = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(sigma)), np.float64)
    return (g - g.mean()) / g.std()


def _moved(img, dx, dy=0.0):
    """A picture moved by (dx, dy), exact for any fraction of a pixel (it wraps around at the edges)."""
    h, w = img.shape
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.fftfreq(w)[None, :]
    return np.real(np.fft.ifft2(np.fft.fft2(img) * np.exp(-2j * np.pi * (fx * dx + fy * dy))))


def _fixture_clip(path, n=48, w=240, h=136, drift=0.0, pool=(80.0, 68.0, 16.0, 13.0), fps=30, sea=0):
    """A synthetic locked-off shot of a fictional quay: a textured wall and, in an elliptical pool (cx, cy, rx, ry), ripples
    made of eight waves whose speeds differ, so that the water never repeats exactly. drift = how far the camera slides
    (px) over the clip; the wall and the pool slide with it. sea = the width (px) of a strip of open water on the right:
    strong waves that travel 1.5 px a frame, more textured than the wall."""
    rng = np.random.default_rng(11)
    wall = _grain(w, h, 7)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float64)
    lam, ang = rng.uniform(9.0, 30.0, 8), rng.uniform(0, 2 * np.pi, 8)
    kx, ky, ph, sp = 2 * np.pi / lam * np.cos(ang), 2 * np.pi / lam * np.sin(ang), rng.uniform(0, 2 * np.pi, 8), rng.uniform(2.0, 4.5, 8)
    base = [kx[i] * xx + ky[i] * yy + ph[i] for i in range(8)]
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % (w, h), '-r', str(fps), '-i', '-',
                          '-vf', 'format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '8', path], stdin=subprocess.PIPE)
    still = None
    for k in range(n):
        dx = drift * k / float(n - 1)
        if still is None or drift:
            g = 120 + 34 * _moved(wall, dx)
            still = np.stack([g * 1.02, g * 0.98, g * 0.9], axis=-1)
        rip = 110 + 22 * sum(np.sin(base[i] - kx[i] * dx + sp[i] * k / float(fps)) for i in range(8))
        r = np.sqrt(((xx - dx - pool[0]) / pool[2]) ** 2 + ((yy - pool[1]) / pool[3]) ** 2)
        wgt = np.clip((1.0 - r) * 8.0 + 0.5, 0.0, 1.0)[..., None]         # the pool's edge, drawn at sub-pixel positions
        fr = still * (1.0 - wgt) + np.stack([rip * 0.7, rip * 0.9, rip * 1.05], axis=-1) * wgt
        if sea:
            wave = 128 + 90 * np.sin((xx[:, w - sea:] - 1.5 * k) / 5.0) * np.cos(yy[:, w - sea:] / 6.0)
            fr[:, w - sea:] = np.stack([wave * 0.6, wave * 0.85, wave], axis=-1)
        p.stdin.write(np.clip(np.rint(fr), 0, 255).astype(np.uint8).tobytes())
    p.stdin.close()
    return path if p.wait() == 0 else None


def selftest():
    import tempfile
    td = tempfile.mkdtemp(prefix='living_still_')
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    def refused(fn, *words):
        try:
            fn()
        except Refused as e:
            return all(w in str(e) for w in words), str(e)
        return False, 'not refused'
    P_ = lambda *a: os.path.join(td, *a)
    J = lambda p, doc: json.dump(doc, open(p, 'w', encoding='utf-8'))
    try:
        # ---- the measuring tools
        errs = {64: [], 32: []}
        for seed in (3, 5):
            field = _grain(128, 128, seed)
            for size in (64, 32):
                for dx, dy in ((0.3, -0.7), (1.0, 0.0), (0.0, 1.0), (2.4, 1.6), (-0.45, 0.2), (0.5, 0.5)):
                    sx, sy = phase_shift(field[40:40 + size, 40:40 + size], _moved(field, dx, dy)[40:40 + size, 40:40 + size])
                    errs[size].append(math.hypot(sx - dx, sy - dy))
        t(max(errs[64]) <= 0.06 and max(errs[32]) <= 0.15, 'a known shift of a textured patch is measured to a fraction of a pixel: worst error %.3f px on 64 px patches, %.3f px on 32 px patches (12 shifts each)'
          % (max(errs[64]), max(errs[32])))
        mk, box = region_mask('ellipse:160,90,60,40', 320, 180, 12)
        mr, _ = region_mask('rect:10,10,100,50', 320, 180, 0)
        mp, _ = region_mask('polygon:10,10,110,10,60,90', 320, 180, 0)
        Image.fromarray((mr * 255).astype(np.uint8), 'L').save(P_('mask.png'))
        mf, _ = region_mask(P_('mask.png'), 320, 180, 0)
        t(abs(mk.mean() - math.pi * 60 * 40 / (320 * 180.0)) < 0.004 and mk[90, 160] == 1.0 and 0.3 < mk[90, 219] < 0.7 and mk[90, 240] == 0.0 and box[0] <= 96 and box[2] >= 224
          and abs(mr.sum() - 5000) < 1 and abs(mp.sum() - 4000) < 200 and np.array_equal(mf, mr) and region_mask('whole', 320, 180) == (None, None),
          'regions: an ellipse of %.1f %% of the frame with an edge that ramps over the feather, a rectangle, a polygon, a mask image, whole' % (100 * mk.mean()))
        # ---- a locked-off clip (240x136, 1.6 s): the loop is built and passes its own checks
        clip = _fixture_clip(P_('quay.mp4'))
        R, S = 'ellipse:80,68,26,22', (0.0, 1.6)
        B = lambda c, **kw: build(c, kw.pop('span', S), kw.pop('region', R), **dict({'feather': 8, 'overlap': 0.4, 'ledger': False}, **kw))
        r1 = B(clip, out=P_('o', 'quay_living.mp4'))
        rows = verify(record_path(P_('o', 'quay_living.mp4')))
        t(r1['loop']['frames'] == 48 - 12 and r1['checks']['camera']['drift_px'] <= 0.25 and r1['checks']['edge']['ratio'] <= EDGE_WARN and r1['checks']['seam']['score'] <= SEAM_MAX
          and r1['region']['share'] < 0.1 and all(o for _, o, _ in rows) and [n for n, _, _ in rows] == ['still outside', 'feather', 'loop seam', 'region moves'],
          'a locked-off clip gives a loop of %d frames: camera %.2f px, edge %.2f, seam %.2f; verify: %s' % (
              r1['loop']['frames'], r1['checks']['camera']['drift_px'], r1['checks']['edge']['ratio'], r1['checks']['seam']['score'], '; '.join(d for _, _, d in rows)[:130]))
        F = IG.stream_facts(P_('o', 'quay_living.mp4'))
        t((F['matrix'], F['transfer'], F['primaries'], F['range']) == ('bt709', 'bt709', 'bt709', 'tv') and F['frames'] == 36 and F['nominal_fps'] == 30.0 and r1['clip']['t1'] == 1.2
          and r1['shot']['play']['loop'] == [0, 35], 'the loop is a 30 fps BT.709 clip of 36 frames; the record carries the clips.json entry and play.loop [0, 35]')
        side = open(record_path(P_('o', 'quay_living.mp4')), 'rb').read()
        r2 = B(clip, out=P_('o', 'quay_living.mp4'))
        t(r2.get('unchanged') and open(record_path(P_('o', 'quay_living.mp4')), 'rb').read() == side and b'\r' not in side, 'a loop that is current is not built again, and its record is untouched')
        # ---- the frame the lane shows is a function of the film time alone (node, lib/footage.js)
        lib = next((p for p in (os.path.join(os.path.dirname(HERE), 'lib', 'footage.js'), os.path.join(os.path.dirname(HERE), 'scenes', 'lib', 'footage.js')) if os.path.exists(p)), None)
        node = shutil.which('node')
        if lib and node:
            js = ("const F = require(%s); const N = %d, c = {frames: N, fps: 30}, sh = {t0: 4, play: {at: 4, loop: [0, N - 1]}};"
                  "const idx = k => F.seqFrameIndex(sh, c, 4 + k / 30 + 1e-9); const fwd = []; for (let k = 0; k < 3 * N; k++) fwd.push(idx(k));"
                  "const cold = [2 * N + 5, 7, N - 1, N, N + 1, 0].map(k => [k, idx(k)]);"
                  "console.log(JSON.stringify({ok: fwd.every((f, k) => f === 1 + k %% N) && cold.every(p => p[1] === 1 + p[0] %% N), wrap: [idx(N - 1), idx(N), idx(2 * N - 1), idx(2 * N)]}));"
                  % (json.dumps(lib.replace('\\', '/')), r1['loop']['frames']))
            rr = subprocess.run([node, '-e', js], capture_output=True, text=True)
            try:
                res = json.loads(rr.stdout.strip().splitlines()[-1])
            except (ValueError, IndexError):
                res = {'ok': False, 'wrap': rr.stderr[-120:]}
            t(res['ok'] and res['wrap'] == [36, 1, 36, 1], 'the lane plays the loop with play.loop: frame 1 + floor((t - at) * 30) mod 36; a cold seek and a stepped pass agree across the wrap (%s)' % res['wrap'])
        else:
            t(True, 'node or lib/footage.js is not here: the lane check is skipped')
        # ---- what is refused
        drift = _fixture_clip(P_('drift.mp4'), drift=1.0)
        rd = refused(lambda: B(drift, out=P_('o', 'drift.mp4')), 'camera moves', '--stabilise')
        t(rd[0] and not os.path.exists(P_('o', 'drift.mp4')), 'a camera that slides 1 px across the span is refused: ' + rd[1][:86])
        rs = B(drift, region='ellipse:80,68,40,34', out=P_('o', 'drift.mp4'), stabilise=True)
        vs = verify(record_path(P_('o', 'drift.mp4')))
        yy, xx = np.mgrid[0:136, 0:240]                         # wall that lies inside this larger region, clear of the pool
        wall = (np.hypot((xx - 80) / 16.0, (yy - 68) / 13.0) > 1.5) & (np.hypot((xx - 80) / 40.0, (yy - 68) / 34.0) < 0.75)
        with Image.open(P_('o', 'drift_plate.png')) as im:
            plate = np.asarray(im.convert('RGB'), np.float32)
        held = max(float(np.abs(fr.astype(np.float32) - plate)[wall].mean()) for fr in loop_frames(P_('o', 'drift.mp4'), (240, 136)))
        slid = max(float(np.abs(fr.astype(np.float32) - plate)[wall].mean()) for fr in span_frames(drift, 0.0, 1.6, 30, (240, 136)))
        t(rs['checks']['camera']['stabilised'] and 0.8 < rs['checks']['camera']['drift_px'] < 1.2 and all(o for _, o, _ in vs) and any('moved back' in w for w in rs['warnings'])
          and held < 0.5 * slid, '--stabilise builds it: measured drift %.2f px; the wall inside the region stays on the plate (%.1f levels off, against %.1f in the clip itself)'
          % (rs['checks']['camera']['drift_px'], held, slid))
        rr_ = [refused(lambda: B(clip, region='rect:0,0,160,90', out=P_('o', 'x.mp4')), '25 %'),
               refused(lambda: B(clip, region='ellipse:190,40,22,18', out=P_('o', 'x.mp4')), 'nothing moves'),
               refused(lambda: B(clip, region='ellipse:80,68,9,8', feather=4, out=P_('o', 'x.mp4')), 'crosses the edge'),
               refused(lambda: B(clip, span=(0.0, 1.0), overlap=0.6, out=P_('o', 'x.mp4')), 'at least 1 s'),
               refused(lambda: B(clip, freeze=3.0, out=P_('o', 'x.mp4')), 'not inside the span'),
               refused(lambda: B(clip, span=(0.0, 3.0), out=P_('o', 'x.mp4')), 'past the end'),
               refused(lambda: B(clip, region='whole', method='pingpong', out=P_('o', 'x.mp4')), 'region only'),
               refused(lambda: B(clip, region='circle:1,2,3', out=P_('o', 'x.mp4')), '--region'),
               refused(lambda: B(drift, region='whole', out=P_('o', 'x.mp4')), 'cross-faded', 'slide')]
        raw10 = (np.full((136, 240), 400, '<u2').tobytes() + np.full((68, 120), 512, '<u2').tobytes() * 2) * 12       # 12 frames tagged HLG, never converted
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p10le', '-s', '240x136', '-r', '30', '-i', '-', '-vf',
                        'setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv', '-c:v', 'ffv1', '-pix_fmt', 'yuv420p10le', P_('hlg.mkv')], input=raw10, check=True)
        rr_ += [refused(lambda: B(P_('hlg.mkv'), region='whole', span=(0.0, 0.4), out=P_('o', 'x.mp4')), 'HLG HDR', 'working copy'), refused(lambda: B(clip, fps=0, out=P_('o', 'x.mp4')), '--fps')]
        t(all(r[0] for r in rr_) and not os.path.exists(P_('o', 'x.mp4')), 'refused with a sentence: a region over 25 %, a region where nothing moves, motion across its edge, a loop under 1 s, '
          'a freeze frame outside the span, a span past the end, ping-pong on the whole frame, an unknown region, a whole-frame loop of a sliding camera, an HDR clip that has no working copy, a rate of 0'
          + ''.join(' [%s]' % r[1][:70] for r in rr_ if not r[0]))
        # ---- open water beside the wall, more textured than the wall: the camera is what most patches agree on
        sea = _fixture_clip(P_('sea.mp4'), sea=80)
        rs1, rs2 = B(sea, region='whole', out=P_('o', 'sea.mp4')), B(sea, out=P_('o', 'sea_still.mp4'))
        c1, c2 = rs1['checks']['camera'], rs2['checks']['camera']
        t(c1['patches'] == 16 and AGREE_MIN <= c1['agree'] < 16 and c1['drift_px'] <= 0.25 and c2['drift_px'] <= 0.25 and not c2['stabilised'] and all(o for _, o, _ in verify(record_path(P_('o', 'sea.mp4')))),
          'a strip of travelling waves beside the wall does not pass for a moving camera: the patches are spread over the picture and %d of %d agree on %.2f px (whole) and %d of %d on %.2f px (region)'
          % (c1['agree'], c1['patches'], c1['drift_px'], c2['agree'], c2['patches'], c2['drift_px']))
        # ---- ping-pong, the median plate, a whole-frame loop
        rp = B(clip, span=(0.0, 0.8), method='pingpong', plate='median', out=P_('o', 'pp.mp4'))
        vp = verify(record_path(P_('o', 'pp.mp4')))
        t(rp['loop']['frames'] == 46 and rp['settings']['plate'] == 'median' and all(o for _, o, _ in vp), 'ping-pong over 0.8 s with a median plate: 46 frames, seam %.2f' % rp['checks']['seam']['score'])
        rw = B(clip, region='whole', out=P_('o', 'whole.mp4'))
        vw = verify(record_path(P_('o', 'whole.mp4')))
        t(rw['mode'] == 'whole' and rw['loop']['frames'] == 36 and rw['region'] is None and all(o for _, o, _ in vw) and [n for n, _, _ in vw] == ['loop seam', 'picture moves'],
          'whole: a 1.6 s clip becomes a 36-frame loop with no jump at the wrap (seam %.2f)' % rw['checks']['seam']['score'] + ''.join(' [%s]' % d for _, o, d in vw if not o))
        # ---- the frames extraction writes: JPEG, checked with a margin; a frame that differs outside the region is found
        os.makedirs(P_('broll', 'quay_living'))
        for k, fr in enumerate(loop_frames(P_('o', 'quay_living.mp4'), (240, 136))):
            Image.fromarray(fr).save(P_('broll', 'quay_living', 'f_%03d.jpg' % (k + 1)), quality=92)
        vj = verify(record_path(P_('o', 'quay_living.mp4')), P_('broll', 'quay_living'))
        with Image.open(P_('broll', 'quay_living', 'f_007.jpg')) as im:
            bad = im.convert('RGB')
        bad.paste((255, 255, 255), (200, 106, 220, 126)); bad.save(P_('broll', 'quay_living', 'f_007.jpg'), quality=92)
        vb = verify(record_path(P_('o', 'quay_living.mp4')), P_('broll', 'quay_living'))
        t(all(o for _, o, _ in vj) and [o for n, o, _ in vb if n == 'still outside'] == [False], 'verify on extracted JPEG frames passes; a frame that changes outside the region fails `still outside`')
        # ---- the command line; product footage is refused; the ledger takes the loop as derived from its source
        import contextlib, io
        LG = IG._ledger()
        pr = P_('film'); os.makedirs(P_('film', 'footage', 'work')); os.makedirs(P_('film', 'takes'))
        J(P_('film', 'film.json'), {'name': 'film'}); J(P_('film', 'clips.json'), [])
        shutil.copy(clip, P_('film', 'footage', 'work', 'quay.mp4')); shutil.copy(clip, P_('film', 'takes', 'screen.mp4'))
        if LG is not None:
            LG.Ledger(pr).record_footage('footage/work/quay.mp4', third_party='stock', licence={'name': 'Acme Stock standard licence', 'url': 'https://stock.example.com/licence', 'commercial_ok': True},
                                         vetting={'shows': 'a quay wall and water', 'stands_for': 'the Acme Freight harbour', 'legible_text': 'none', 'checked_by': 'A. Reviewer'})
        common = ['--span', '0,1.6', '--region', R, '--feather', '8', '--overlap', '0.4', '--project', pr]
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            codes = [main(['build', P_('film', 'footage', 'work', 'quay.mp4')] + common), main(['verify', P_('film', 'footage', 'work', 'quay_living.living.json')]),
                     main(['build', P_('film', 'takes', 'screen.mp4')] + common), main(['build', clip, '--span', 'soon', '--region', R]), main(['verify', P_('nothing.living.json')]), main([])]
        said = buf.getvalue()
        t(codes == [0, 0, 1, 2, 2, 2] and 'clips.json' in said and 'play: {at:' in said and 'is a product recording' in said and 'still outside' in said,
          'exit codes: built 0, verified 0, a product take refused 1, bad usage 2 (%s)' % codes)
        again = json.load(open(P_('film', 'footage', 'work', 'quay_living.living.json'), encoding='utf-8'))['files']
        t(all(again[k]['sha256'] == r1['files'][k]['sha256'] for k in ('loop', 'plate', 'mask')),
          'a second build of the same clip with the same settings gives the same bytes: loop sha256 %s, plate and mask too' % r1['files']['loop']['sha256'][:12])
        if LG is None:
            t(True, 'tools/ledger.py of v5.3 is not beside this tool: the ledger part is skipped')
        else:
            rec = LG.Ledger(pr).get('footage/work/quay_living.mp4')
            t(rec is not None and LG.is_third_party(rec) and rec['source']['recording'] == 'footage/work/quay.mp4' and rec['source']['third_party'] == 'stock' and LG.vetting_missing(rec) == []
              and rec['source']['provider'] == 'living_still.py' and '"file": "footage/work/quay_living.mp4"' in said,
              'the loop of a stock clip is recorded in the ledger as derived from it, with its kind, licence and vetting')
        # ---- --project: a path that is not a folder is refused, and the film around it is never the one that gets the loop
        held = lambda: sorted((p, os.path.getsize(p), os.path.getmtime(p)) for p in (os.path.join(r, f) for r, _, fs in os.walk(pr) for f in fs))
        was, buf = held(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            wrong = main(['build', P_('film', 'footage', 'work', 'quay.mp4'), '--out', P_('film', 'footage', 'work', 'wrong.mp4')] + common[:-1] + [P_('film', 'copies', 'acme-generik')])
        t(wrong == 2 and 'is not a folder (--project DIR)' in buf.getvalue() and held() == was,
          'a --project that is not a folder is refused (exit 2) and nothing is written: the film around a mistyped path is not taken for it')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('living_still selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


# ----------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    b = sub.add_parser('build'); b.add_argument('clip'); b.add_argument('--span', required=True); b.add_argument('--region', required=True)
    b.add_argument('--freeze', type=float); b.add_argument('--feather', type=int, default=24); b.add_argument('--method', default='crossfade', choices=('crossfade', 'pingpong'))
    b.add_argument('--overlap', type=float, default=0.6); b.add_argument('--plate', default='freeze', choices=('freeze', 'median')); b.add_argument('--stabilise', '--stabilize', action='store_true')
    b.add_argument('--fps', type=int, default=FILM_FPS); b.add_argument('--out'); b.add_argument('--project'); b.add_argument('--no-ledger', action='store_true')
    b.add_argument('--force', action='store_true'); b.add_argument('--json', action='store_true')
    v = sub.add_parser('verify'); v.add_argument('record'); v.add_argument('--frames')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if not ns.cmd:
        ap.print_help(); return 2
    if getattr(ns, 'project', None) and not os.path.isdir(ns.project):      # a mistyped path is never looked up in the folders above it: that would be another film
        print('living_still.py %s: %s is not a folder (--project DIR)' % (ns.cmd, ns.project), file=sys.stderr); return 2
    try:
        if ns.cmd == 'build':
            m = re.match(r'^\s*(\d+(?:\.\d+)?)\s*,\s*(\d+(?:\.\d+)?)\s*$', ns.span)
            if not m:
                print('living_still.py build: --span is A,B in seconds, for example 2.0,5.5', file=sys.stderr); return 2
            rec = build(ns.clip, (float(m.group(1)), float(m.group(2))), ns.region, ns.freeze, ns.feather, ns.method, ns.overlap, ns.plate, ns.stabilise, ns.fps, ns.out,
                        IG.find_project(ns.project), not ns.no_ledger, ns.force, say=(lambda s: None) if ns.json else print)
            if ns.json:
                print(json.dumps(rec, indent=1)); return 0
            c = rec['checks']
            print('living still  %s -> %s' % (rec['source']['path'], rec['files']['loop']['path']))
            print('  loop      %d frames at %d a second (%.2f s), %s%s' % (rec['loop']['frames'], rec['loop']['fps'], rec['loop']['period_s'], rec['settings']['method'],
                                                                           '' if rec['mode'] == 'whole' else ', region %.1f %% of the frame' % (100 * rec['region']['share'])))
            print('  camera    %.2f px against the frozen frame, agreed by %d of %d patches (limit %.1f)%s' % (c['camera']['drift_px'], c['camera']['agree'], c['camera']['patches'], LOCK_PX,
                                                                                                           ', stabilised' if c['camera']['stabilised'] else ''))
            if 'edge' in c:
                print('  edge      the feather ring moves %.0f %% as much as the inside (warn %.0f %%, limit %.0f %%)' % (100 * c['edge']['ratio'], 100 * EDGE_WARN, 100 * EDGE_REFUSE))
            print('  seam      the wrap differs %.2f times as much as neighbouring frames (limit %.1f)' % (c['seam']['score'], SEAM_MAX))
            print('  activity  the whole frame changes %.2f level per half second (`no long freeze` needs %.2f)' % (c['activity']['levels_per_half_second'], FREEZE_FLOOR))
            for w in rec['warnings']:
                print('  warn      ' + w)
            print('  record    %s' % record_path(rec['files']['loop']['path']))
            if rec.get('ledger'):
                print('  ledger    %s' % rec['ledger']['detail'])
            print('  clips.json  %s' % json.dumps(rec['clip']))
            print('  shots.js    play: {at: <the shot\'s t0>, loop: [0, %d]}   (with a declared hold: hold: 0.3, holdBg: %.1f)' % (rec['loop']['frames'] - 1, rec['shot']['holdBg']))
            return 0
        if ns.cmd == 'verify':
            if not os.path.isfile(ns.record):
                print('living_still.py verify: no such record: %s' % ns.record, file=sys.stderr); return 2
            rows = verify(ns.record, ns.frames)
            for name, okay, detail in rows:
                print('  %-14s %s  %s' % (name, 'PASS' if okay else 'FAIL', detail))
            return 0 if all(o for _, o, _ in rows) else 1
    except Refused as e:
        print('living_still.py %s: %s' % (ns.cmd, e), file=sys.stderr)
        return 1
    except KeyError as e:                                   # verify: a JSON file that is not a record of this tool
        print('living_still.py %s: not a record written by living_still.py (it has no %s)' % (ns.cmd, e), file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError) as e:
        print('living_still.py %s: %s' % (ns.cmd, e), file=sys.stderr)
        return 1
    return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
