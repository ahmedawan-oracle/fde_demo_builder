# -*- coding: utf-8 -*-
# Parts of this file are ported from third-party code under the Apache License 2.0 and changed here: see the
# NOTICE.md of the FDE Demo Builder plugin.
"""grade.py -- truthful footage normalisation for real product recordings (v4, vfx area).

    python tools/grade.py probe recording.mp4 [t0 t1] [--frames 5] [--broll] [--write broll/nb/meta.json] [--match other_meta.json]
    python tools/grade.py apply in.jpg out.jpg --adjust '{"exposure":0.1,"temperature":-0.05,"blacks":0.03}' [--broll] [--swatches swatches.json]
    python tools/grade.py filter --adjust '{...}'                      -> the equivalent ffmpeg -vf fragment for seq clips
    python tools/grade.py compare frame.jpg grades.json out/qa/grade_compare.png [--crop x,y,w,h] [--cell 560]
    python tools/grade.py lut look.cube [--apply in.png out.png --intensity 0.4]   (b-roll only; prints the lut3d fragment)
    python tools/grade.py bake-lut adjust.json look.cube [--size 33]
    python tools/grade.py ramp '[[0,3],[2,3],[2.5,1]]' --fps 30 --frames 120 [--dur 4]
    python tools/grade.py looks [--json] [--project DIR]                 (v5.3) the look recipes on file, looks/<id>.json
    python tools/grade.py compare frame.jpg --looks all|id,id out.png [--strength 0.5] [--flags]
    python tools/grade.py compare --groups [--project DIR] [--out out/qa/grade_groups]      one page per grade group
    python tools/grade.py groups [--project DIR] [--stamp] [--json]      grade groups, their members, what to extract again
    python tools/grade.py bake-lut --look dawn-warm [--strength 0.5] look.cube [--size 33|65]
    python tools/grade.py scopes <frame|clip> [out.png] [--t 2.0] [--json]
    python tools/grade.py --selftest
    exit 0 ok, 1 findings (groups: a clip to extract again or a grade that does not resolve), 2 usage

Doctrine (encoded in code, not just in the docs)
  * Product footage may only be CORRECTED: exposure, contrast, highlights, shadows, whites, blacks, temperature, tint
    (the "adjust" vector). Saturation, vibrance, curves, LUTs and every stylising effect are refused unless the clip is
    marked broll=True. Product limits are tighter than the maths allows: exposure +-0.3 EV, temperature/tint +-0.15.
  * Every correction of product pixels is verified: up to 6 UI swatches (brand accent, a status red/green, the panel
    background, body text) must stay within dE76 <= 6 after the grade, or apply_adjust_image() raises.
  * Measure before you grade: probe() runs ffprobe + ffmpeg signalstats on 5 frames and derives a BOUNDED suggestion.
    On UI footage highlight-clip risk is reported, never auto-corrected (a white panel legitimately sits at Y >= 235).

Maths (sRGB floats 0..1, Rec.709 luma 0.2126/0.7152/0.0722, fixed order)
  gain 2^exposure -> shadows*0.35*(1-smoothstep(0,0.65,Y)) + highlights*0.35*smoothstep(0.35,1,Y)
  -> black point blacks*0.18, white point 1-whites*0.18, (c-bp)/(wp-bp) -> R += 0.08*T + 0.04*tint, G -= 0.08*tint,
  B -= 0.08*T - 0.04*tint -> contrast (c-0.5)*(1+k)+0.5 -> [b-roll only] vibrance, saturation mix(Y, c, 1+s) -> clip.
  Limits: exposure +-2, every other key +-1.

Speed ramps (seq clips): a lane [[t, rate], ...] in clip-local seconds; rates clamp 0.1..10; log-space interpolation
(0.5 -> 2 passes 1 at the midpoint); source time = trapezoid integral at 48 cells per segment. The same maths lives in
lib/vfx.js (VFX.ramp) so the film and the QA agree on which source frame is on screen at a word.

v5.3, the b-roll kit (references/broll-ingest-and-grade.md). Everything below is for clips marked "broll": true in
clips.json; product footage keeps the rules above, and a project that uses none of these keys grades as it did.
  look        a recipe file looks/<id>.json {id, intent, adjust, strength {default, min, max}, use_for, never_for}. A
              grade names it: {"look": "dawn-warm", "strength": 0.5}. out = in + (recipe(in) - in) * strength, applied
              after the grade's own corrective keys. A strength above the recipe's band is refused.
  shoulder    0..1, per channel. Values above the knee 1 - 0.4 s are compressed, and 1 + 0.5 s lands on 1.
  split_tone  {pivot, shadow_tint [r,g,b], highlight_tint [r,g,b], amount}: two colour offsets, each made luma-neutral
              and each channel within +-0.10, weighted by smooth luma masks that cross at the pivot. Deep black and
              clipped white are left alone.
  order       exposure -> shadows/highlights -> black/white point -> temperature/tint -> contrast -> shoulder ->
              split tone -> vibrance -> saturation -> LUT -> look.
  group       grade_groups.json {"<id>": <grade>} beside clips.json. A clip joins with "grade": {"group": "<id>"}. A
              clip's own grade replaces the group's (nothing is merged), groups do not nest, an unknown id fails, and
              a product clip may join a group of corrective keys only. grade_key() is the hash of the resolved grade:
              editing a group changes the key of its members and of no other clip.
  guard       "guard": [[x, y, "name"], ...] (clip px) on a b-roll grade: each 5x5 patch keeps its hue within 6 degrees
              and its saturation within 10 points, or the grade is refused. For an object whose colour must hold.
  tables      3D .cube only, 2..65 points a side, exactly N^3 finite rows; a failure names the line. A larger table
              (up to 129) is resampled to 65 with a note. bake-lut writes six decimals and LF line ends, refuses a key
              that depends on where a pixel is, and reads its file back at every lattice point (within one level).
              The lut3d fragment (`grade.py lut`, `filter`) quotes the table's path and mixes the table in at the stated
              intensity; the 5.2.6 fragment mixed in the remainder (0.4 gave 60 % of the table). A table named by a
              relative path is looked for in the working directory, then in the project.
  bounds      by what the media ledger says a clip is (check_bounds; gates/grade_gate.py `broll grade` enforces them).
"""
import hashlib, json, math, os, re, shutil, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
ADJUST_KEYS = ('exposure', 'contrast', 'highlights', 'shadows', 'whites', 'blacks', 'temperature', 'tint')
BROLL_KEYS = ADJUST_KEYS + ('saturation', 'vibrance', 'lut', 'lut_intensity')
LIMITS = {'exposure': 2.0}                              # every other adjust key: +-1
PRODUCT_LIMITS = {'exposure': 0.3, 'temperature': 0.15, 'tint': 0.15}   # the plugin's honesty budget for UI footage
DE_PRODUCT = 6.0                                        # swatch budget at extraction (clean pixels)
LUMA709 = np.array([0.2126, 0.7152, 0.0722], np.float32)
SAMPLE_FRAMES = 5
# v5.3 b-roll kit
LOOK_KEYS = ('shoulder', 'split_tone')                  # tone and colour moves a recipe or a b-roll grade may add
REF_KEYS = ('look', 'strength', 'guard')                # a look at a strength; colours that must hold
RECIPE_KEYS = ADJUST_KEYS + ('saturation', 'vibrance') + LOOK_KEYS      # what a look recipe may carry
SPLIT_KEYS = ('pivot', 'shadow_tint', 'highlight_tint', 'amount')
SPLIT_CAP = 0.10                                        # each channel of a split-tone offset
SPATIAL_KEYS = ('blur', 'soften', 'sharpen', 'vignette', 'mask', 'grain', 'denoise', 'crop', 'dim')   # not colour -> colour: never in a table
LOOK_ID_RE = re.compile(r'^[a-z0-9][a-z0-9-]{0,39}$')
GROUPS_FILE, KEYS_FILE = 'grade_groups.json', os.path.join('out', 'grade_keys.json')
CUBE_MAX, CUBE_READ_MAX = 65, 129                       # points a side: what a table may have, what is still read (and resampled)
GUARD_HUE, GUARD_SAT = 6.0, 10.0                        # a guarded colour: degrees of hue, points of saturation
PEOPLE_LIMITS = {'exposure': 0.15, 'temperature': 0.10, 'tint': 0.10, 'saturation': 0.05}   # footage with people: corrective only
PEOPLE_KEYS = ADJUST_KEYS + ('saturation', 'shoulder', 'look', 'strength', 'lut', 'lut_intensity', 'guard')
PEOPLE_LOOK_MAX = 0.6                                   # look strength (and LUT intensity) on footage with people
SKIN_LINE_DEG = 123.0                                   # the skin-tone line of a vectorscope, counter-clockwise from +Cb
_PROJECT = None                                         # set_project(): where grade_groups.json and looks/ are read from


def smoothstep(a, b, x):
    u = np.clip((x - a) / (b - a), 0.0, 1.0)
    return u * u * (3.0 - 2.0 * u)


# ----------------------------------------------------------------------------------------------------- adjust vector
def validate_adjust(adj, broll=False):
    """Return a clean adjust dict or raise ValueError. Product clips: adjust keys only, within PRODUCT_LIMITS.
    v5.3: a group reference is followed first (resolve_grade); b-roll may add shoulder, split_tone, look + strength, guard."""
    if not isinstance(adj, dict):
        raise ValueError('grade must be an object of adjust keys')
    adj = resolve_grade(adj, broll)
    allowed = (BROLL_KEYS + LOOK_KEYS + REF_KEYS) if broll else ADJUST_KEYS
    bad = [k for k in adj if k not in allowed]
    if bad:
        raise ValueError('grade keys %s are not allowed on %s (%s)' % (bad, 'b-roll' if broll else 'PRODUCT footage',
                         'allowed: ' + ', '.join(allowed)))
    out = {}
    for k, v in adj.items():
        if k == 'lut':
            out[k] = str(v); continue
        if k == 'look':
            out[k] = load_look(v)['id']; continue
        if k == 'split_tone':
            out[k] = _clean_split(v); continue
        if k == 'guard':
            out[k] = _clean_guard(v); continue
        v = float(v)
        if v != v:                                          # NaN passes every comparison below and turns the picture black
            raise ValueError('%s is not a number' % k)
        lim = LIMITS.get(k, 1.0)
        if abs(v) > lim + 1e-9:
            raise ValueError('%s=%.3f exceeds the maths limit +-%.1f' % (k, v, lim))
        if not broll and k in PRODUCT_LIMITS and abs(v) > PRODUCT_LIMITS[k] + 1e-9:
            raise ValueError('%s=%.3f exceeds the PRODUCT limit +-%.2f (a visible UI colour change; mark the clip broll or lower it)'
                             % (k, v, PRODUCT_LIMITS[k]))
        if k == 'shoulder' and v < 0:
            raise ValueError('shoulder=%.3f: 0 (off) to 1' % v)
        if k == 'strength' and not v > 0:
            raise ValueError('strength=%.3f: above 0, up to the top of the look\'s band' % v)
        out[k] = v
    if 'strength' in out and 'look' not in out:
        raise ValueError('strength is the strength of a look: name the look ("look": "<id>")')
    if 'look' in out:
        band = load_look(out['look'])['strength']
        if out.setdefault('strength', band['default']) > band['max'] + 1e-9:
            raise ValueError('look %s at strength %.2f is over its band %.2f-%.2f (past its band a look reads as a filter)'
                             % (out['look'], out['strength'], band['min'], band['max']))
    return out


def _clean_split(v):
    if not isinstance(v, dict):
        raise ValueError('split_tone must be an object {%s}' % ', '.join(SPLIT_KEYS))
    bad = [k for k in v if k not in SPLIT_KEYS]
    if bad:
        raise ValueError('split_tone keys %s are not known (%s)' % (bad, ', '.join(SPLIT_KEYS)))
    out = {'pivot': float(v.get('pivot', 0.5)), 'amount': float(v.get('amount', 1.0))}
    if not 0.2 <= out['pivot'] <= 0.8:
        raise ValueError('split_tone pivot=%.2f: 0.2 to 0.8' % out['pivot'])
    if not 0.0 <= out['amount'] <= 1.0:
        raise ValueError('split_tone amount=%.2f: 0 to 1' % out['amount'])
    for k in ('shadow_tint', 'highlight_tint'):
        t = v.get(k, [0.0, 0.0, 0.0])
        if not (isinstance(t, (list, tuple)) and len(t) == 3):
            raise ValueError('split_tone %s must be [r, g, b]' % k)
        t = [float(x) for x in t]
        if max(abs(x) for x in t) > SPLIT_CAP + 1e-9:
            raise ValueError('split_tone %s %s: each channel stays within +-%.2f' % (k, t, SPLIT_CAP))
        out[k] = t
    return out


def _clean_guard(v):
    if not isinstance(v, (list, tuple)) or not v:
        raise ValueError('guard must be a list of points [[x, y, "name"], ...] in clip px')
    out = []
    for i, p in enumerate(v):
        if not (isinstance(p, (list, tuple)) and len(p) >= 2 and all(isinstance(n, (int, float)) and not isinstance(n, bool) for n in p[:2])):
            raise ValueError('guard point %d must be [x, y] or [x, y, "name"]' % (i + 1))
        out.append([p[0], p[1], str(p[2]) if len(p) > 2 else 'guard%d' % (i + 1)])
    return out


def _shoulder(c, s):
    """Per channel: unchanged up to the knee k = 1 - 0.4 s; above it u / (1 + 5u/9) with u = (c - k) / (1 - k). The slope
    is 1 at the knee and 1 + 0.5 s lands exactly on 1, so what exposure or contrast pushed over white comes back."""
    k = np.float32(1.0 - 0.4 * s); w = np.float32(1.0) - k
    u = np.maximum(c - k, np.float32(0.0)) / w
    return np.where(c > k, k + w * u / (np.float32(1.0) + u * np.float32(5.0 / 9.0)), c).astype(np.float32)


def _split_tone(c, st):
    """Two luma-neutral colour offsets weighted by smooth luma masks that cross at the pivot (each is 0.5 there)."""
    Y = c @ LUMA709
    hi = smoothstep(st['pivot'] - 0.25, st['pivot'] + 0.25, Y)
    lo = (1.0 - hi) * smoothstep(0.0, 0.06, Y)                          # deep black stays black
    hi = hi * (1.0 - smoothstep(0.94, 1.0, Y))                          # clipped white stays white
    neutral = lambda v: np.asarray(v, np.float32) - np.float32(float(np.dot(np.asarray(v, np.float64), LUMA709.astype(np.float64))))
    off = lo[..., None] * neutral(st['shadow_tint']) + hi[..., None] * neutral(st['highlight_tint'])
    return (c + np.float32(st['amount']) * off).astype(np.float32)


def apply_adjust(arr, adj, broll=False):
    """arr: float32 HxWx3 in 0..1 -> graded float32 (clipped). Pure numpy, fixed order (see module doc)."""
    a = validate_adjust(adj, broll)
    c = arr.astype(np.float32) * np.float32(2.0 ** a.get('exposure', 0.0))
    if a.get('shadows') or a.get('highlights'):
        Y = c @ LUMA709
        c = c + (a.get('shadows', 0.0) * 0.35 * (1.0 - smoothstep(0.0, 0.65, Y)) + a.get('highlights', 0.0) * 0.35 * smoothstep(0.35, 1.0, Y))[..., None]
    bp, wp = a.get('blacks', 0.0) * 0.18, 1.0 - a.get('whites', 0.0) * 0.18
    if bp != 0.0 or wp != 1.0:
        c = (c - bp) / (wp - bp)
    T, tn = a.get('temperature', 0.0), a.get('tint', 0.0)
    if T or tn:
        c = c + np.array([0.08 * T + 0.04 * tn, -0.08 * tn, -(0.08 * T - 0.04 * tn)], np.float32)
    k = a.get('contrast', 0.0)
    if k:
        c = (c - 0.5) * (1.0 + k) + 0.5
    if broll:
        if a.get('shoulder'):
            c = _shoulder(c, a['shoulder'])
        if a.get('split_tone'):
            c = _split_tone(c, a['split_tone'])
        if a.get('vibrance'):
            Y = c @ LUMA709
            sat = c.max(axis=-1) - c.min(axis=-1)
            skin = smoothstep(0.02, 0.18, c[..., 0] - c[..., 1]) * smoothstep(0.0, 0.16, c[..., 1] - c[..., 2]) * smoothstep(0.18, 0.82, Y)
            w = a['vibrance'] * (1.0 - sat * 0.72) * (1.0 - 0.45 * skin)
            c = Y[..., None] + (c - Y[..., None]) * (1.0 + w)[..., None]
        if a.get('saturation'):
            Y = c @ LUMA709
            c = Y[..., None] + (c - Y[..., None]) * (1.0 + a['saturation'])
        if a.get('lut'):
            c = apply_lut(np.clip(c, 0, 1), load_cube(lut_file(a['lut'])), a.get('lut_intensity', 1.0))
        if a.get('look'):                                   # v5.3: the recipe on top of the corrected picture, mixed by strength
            c = np.clip(c, 0.0, 1.0).astype(np.float32)
            c = c + (apply_adjust(c, load_look(a['look'])['adjust'], broll=True) - c) * np.float32(a['strength'])
    return np.clip(c, 0.0, 1.0).astype(np.float32)


def to_float(im):
    return np.asarray(im.convert('RGB'), np.float32) / 255.0


def to_image(arr):
    return Image.fromarray(np.clip(np.rint(arr * 255.0), 0, 255).astype(np.uint8), 'RGB')


def apply_adjust_image(im, adj, broll=False, swatches=None, de_max=DE_PRODUCT):
    """PIL in -> PIL out. On product footage the swatch guard runs (swatches = [[x, y, '#hex'?], ...] in image px):
    every 5x5 patch must stay within dE76 <= de_max of its pre-grade colour, else ValueError. Apply BEFORE blur/word/text
    fixes and BEFORE the JPEG save, so repainted words sample corrected ink and nothing is quantised twice."""
    src = to_float(im)
    dst = apply_adjust(src, adj, broll)
    if swatches and not broll:
        rep = swatch_report(src, dst, swatches)
        worst = max(rep, key=lambda r: r['de76'])
        if worst['de76'] > de_max:
            raise ValueError('UI colour truth: swatch %s moved dE76 %.1f (> %.1f) hue %+.1f deg sat %+.1f %%: lower the grade'
                             % (worst['name'], worst['de76'], de_max, worst['hue_shift'], worst['sat_change']))
    if broll and isinstance(adj, dict) and adj.get('guard'):            # v5.3: colours a b-roll grade promised to hold
        moved = [r for r in guard_report(src, dst, adj['guard']) if not r['held']]
        if moved:
            w = max(moved, key=lambda r: max(abs(r['hue_shift']) / GUARD_HUE, abs(r['sat_change']) / GUARD_SAT))
            raise ValueError('guarded colour %s moved hue %+.1f deg, saturation %+.1f points (limits %.0f deg, %.0f points): lower the '
                             'look strength, or give this clip its own grade' % (w['name'], w['hue_shift'], w['sat_change'], GUARD_HUE, GUARD_SAT))
    return to_image(dst)


def guard_report(before, after, guard):
    """swatch_report() rows for the guard points of a b-roll grade, each with `held` (hue and saturation inside the limits).
    A point outside the picture is refused: there is no colour there to hold."""
    pts = _clean_guard(guard)
    h, w = np.asarray(before).shape[:2]
    for p in pts:
        if not (0 <= p[0] < w and 0 <= p[1] < h):
            raise ValueError('guard point %s at [%s, %s] is outside the %dx%d picture (clip px, counted inside the crop)' % (p[2], p[0], p[1], w, h))
    rows = swatch_report(before, after, [[p[0], p[1], None, p[2]] for p in pts])
    for r in rows:
        r['held'] = abs(r['hue_shift']) <= GUARD_HUE and abs(r['sat_change']) <= GUARD_SAT
    return rows


# --------------------------------------------------------------------------------------------------- colour metrics
def srgb_to_lab(rgb):
    """rgb float 0..1 (..., 3) -> CIE Lab (D65)."""
    c = np.asarray(rgb, np.float64)
    lin = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750], [0.0193339, 0.1191920, 0.9503041]])
    xyz = lin @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16.0 / 116.0)
    return np.stack([116.0 * f[..., 1] - 16.0, 500.0 * (f[..., 0] - f[..., 1]), 200.0 * (f[..., 1] - f[..., 2])], axis=-1)


def de76(a, b):
    return float(np.sqrt(((srgb_to_lab(a) - srgb_to_lab(b)) ** 2).sum()))


def hue_sat(rgb):
    """-> (hue degrees 0..360, HSV saturation in %, chroma 0..255) of one rgb float triple."""
    r, g, b = [float(v) for v in rgb]
    mx, mn = max(r, g, b), min(r, g, b)
    ch = mx - mn
    if ch < 1e-6:
        return 0.0, 0.0, 0.0
    if mx == r: h = ((g - b) / ch) % 6
    elif mx == g: h = (b - r) / ch + 2
    else: h = (r - g) / ch + 4
    return (h * 60.0) % 360.0, 100.0 * ch / mx if mx > 0 else 0.0, ch * 255.0


def hue_delta(h0, h1):
    d = (h1 - h0 + 180.0) % 360.0 - 180.0
    return d


def sample_patch(arr, x, y, r=2):
    h, w = arr.shape[:2]
    x0, x1, y0, y1 = max(0, int(x) - r), min(w, int(x) + r + 1), max(0, int(y) - r), min(h, int(y) + r + 1)
    return arr[y0:y1, x0:x1].reshape(-1, 3).mean(axis=0)


def swatch_report(before, after, swatches, scale=(1.0, 1.0), min_chroma=12.0):
    """before/after float arrays; swatches [[x, y, '#hex'?, 'name'?], ...] or dicts {xy, hex?, name?} in BEFORE px;
    scale maps before px -> after px. Hue shift is only measured when both patches have chroma >= min_chroma (hue is
    undefined on grey)."""
    out = []
    for i, s in enumerate(swatches):
        if isinstance(s, dict):
            x, y = s['xy']; hx = s.get('hex'); name = s.get('name', 'swatch%d' % i)
        else:
            x, y = s[0], s[1]; hx = s[2] if len(s) > 2 and isinstance(s[2], str) and s[2].startswith('#') else None
            name = s[3] if len(s) > 3 else (s[2] if len(s) > 2 and isinstance(s[2], str) and not s[2].startswith('#') else 'swatch%d' % i)
        ref = hex_to_rgb(hx) if hx else sample_patch(before, x, y)
        got = sample_patch(after, x * scale[0], y * scale[1])
        h0, s0, c0 = hue_sat(ref); h1, s1, c1 = hue_sat(got)
        out.append({'name': name, 'xy': [x, y], 'ref': rgb_to_hex(ref), 'got': rgb_to_hex(got), 'de76': round(de76(ref, got), 2),
                    'hue_shift': round(hue_delta(h0, h1), 2) if min(c0, c1) >= min_chroma else 0.0,
                    'sat_change': round(s1 - s0, 2), 'chroma': round(min(c0, c1), 1)})
    return out


def auto_swatches(arr, n=6, patch=5, min_chroma=40.0, max_std=4.0, grid=24):
    """Pick up to n flat, saturated 5x5 regions (chip faces, accent bars) plus the flattest bright region (panel
    background) and the flattest dark one (text/ink) from a float image. Returns [[x, y, None, name], ...]."""
    h, w = arr.shape[:2]
    cands = []
    for gy in range(grid):
        for gx in range(grid):
            x, y = int((gx + 0.5) * w / grid), int((gy + 0.5) * h / grid)
            r = patch // 2
            p = arr[max(0, y - r):y + r + 1, max(0, x - r):x + r + 1].reshape(-1, 3)
            std = float(p.std(axis=0).max() * 255.0)
            if std > max_std:
                continue
            m = p.mean(axis=0); _, _, ch = hue_sat(m)
            cands.append((ch, std, x, y, m))
    sat = sorted([c for c in cands if c[0] >= min_chroma], key=lambda c: -c[0])
    picked, seen = [], []
    for ch, std, x, y, m in sat:
        if any(abs(x - sx) < w / grid * 2 and abs(y - sy) < h / grid * 2 for sx, sy in seen):
            continue
        picked.append([x, y, None, 'accent%d' % (len(picked) + 1)]); seen.append((x, y))
        if len(picked) >= n: break
    grey = [c for c in cands if c[0] < min_chroma]
    if grey:
        bright = max(grey, key=lambda c: c[4].sum()); dark = min(grey, key=lambda c: c[4].sum())
        picked.append([bright[2], bright[3], None, 'panel']); picked.append([dark[2], dark[3], None, 'ink'])
    return picked


def hex_to_rgb(h):
    h = h.lstrip('#')
    return np.array([int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], np.float32)


def rgb_to_hex(rgb):
    return '#%02X%02X%02X' % tuple(int(round(float(v) * 255)) for v in rgb)


# ------------------------------------------------------------------------------------------------- ffmpeg fragments
def ffmpeg_filter(adj, broll=False):
    """The adjust vector as an ffmpeg -vf fragment for seq clips graded in ffmpeg instead of numpy.
    Luma moves (gain, black/white point, contrast) are applied identically to R, G and B; the cast correction
    (temperature, tint) is a per-channel additive offset -- i.e. levels + a neutral cast, nothing hue-selective.
    shadows/highlights depend on luma and are NOT expressible per channel: use the numpy path for them."""
    a = validate_adjust(adj, broll)
    table_only = [k for k in ('shoulder', 'split_tone', 'look') if a.get(k)]
    if table_only:                                          # v5.3: these mix the channels or bend them; a per-channel lutrgb cannot
        raise ValueError('%s cannot be written as a lutrgb fragment: bake a table (grade.py bake-lut) and use its lut3d fragment'
                         % ', '.join(table_only))
    g, bp, wp, k = 2.0 ** a.get('exposure', 0.0), a.get('blacks', 0.0) * 0.18, 1.0 - a.get('whites', 0.0) * 0.18, a.get('contrast', 0.0)
    T, tn = a.get('temperature', 0.0), a.get('tint', 0.0)
    offs = {'r': 0.08 * T + 0.04 * tn, 'g': -0.08 * tn, 'b': -(0.08 * T - 0.04 * tn)}
    expr = lambda o: "'clip(((((val/255)*%.6f-%.6f)/%.6f+%.6f-0.5)*%.6f+0.5)*255,0,255)'" % (g, bp, wp - bp, o, 1.0 + k)   # quoted: commas inside
    parts = ['lutrgb=r=%s:g=%s:b=%s' % (expr(offs['r']), expr(offs['g']), expr(offs['b']))]
    if broll and a.get('saturation'):
        parts.append('eq=saturation=%.4f' % (1.0 + a['saturation']))
    if broll and a.get('lut'):
        parts.append(lut_filter(lut_file(a['lut']), a.get('lut_intensity', 1.0)))
    if a.get('shadows') or a.get('highlights'):
        sys.stderr.write('note: shadows/highlights are luma-masked and omitted from the ffmpeg fragment; grade in numpy for those\n')
    return ','.join(parts)


def ffmpeg_path(path):
    """A file path as a filter argument: absolute, forward slashes, the drive colon escaped, the whole in single quotes.
    ffmpeg reads the text twice (the filter graph, then the filter's own options), so an apostrophe in a folder name is
    written `\\'` for the second reading, between a closing and an opening quote for the first."""
    return "'%s'" % os.path.abspath(path).replace('\\', '/').replace(':', '\\:').replace("'", "\\'\\''")


def lut_filter(cube_path, intensity=1.0):
    """ffmpeg fragment for a .cube LUT at a given intensity (b-roll only): intensity is the share of the table in the
    result, as in apply_lut(). The path is written forward-slash absolute and quoted, with the drive colon escaped: an
    unquoted `C\\:/...` is taken apart by the filter parser on Windows. v5.3 fixes, both run by the selftest: the quoted
    path, and the blend. 5.2.6 handed the picture to `blend` as its top layer, so intensity 0.4 gave 60 % of the table;
    the table is the top layer now."""
    p = ffmpeg_path(cube_path)
    if intensity >= 0.999:
        return 'lut3d=file=%s:interp=trilinear' % p
    return 'split[a][b];[b]lut3d=file=%s:interp=trilinear[c];[c][a]blend=all_mode=normal:all_opacity=%.3f' % (p, intensity)


# ------------------------------------------------------------------------------------------------------------ probe
def _ffprobe_meta(path):
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                        'stream=color_space,color_transfer,color_primaries,pix_fmt,width,height,duration:format=duration', '-of', 'json', path],
                       capture_output=True, text=True)
    d = json.loads(r.stdout or '{}')
    st = (d.get('streams') or [{}])[0]; fm = d.get('format') or {}
    dur = float(st.get('duration') or fm.get('duration') or 0) or None
    g = lambda k: st.get(k) or 'unknown'
    return {'duration': dur, 'color_space': g('color_space'), 'transfer': g('color_transfer'), 'primaries': g('color_primaries'),
            'pix_fmt': g('pix_fmt'), 'width': st.get('width'), 'height': st.get('height')}


def parse_signalstats(raw):
    frames, cur = [], None
    for line in raw.splitlines():
        if re.match(r'^frame:\d', line):
            if cur: frames.append(cur)
            m = re.search(r'pts_time:([+-]?\d*\.?\d+)', line); cur = {'pts_time': float(m.group(1)) if m else None}
            continue
        m = re.search(r'lavfi\.signalstats\.([A-Z]+)=([+-]?\d*\.?\d+)', line)
        if m:
            cur = cur or {}; cur[m.group(1)] = float(m.group(2))
    if cur: frames.append(cur)
    need = ('YMIN', 'YLOW', 'YAVG', 'YHIGH', 'YMAX', 'UAVG', 'VAVG')
    return [f for f in frames if all(k in f for k in need)]


def summarize(frames):
    if not frames:
        raise RuntimeError('ffmpeg returned no analysable frames')
    avg = lambda k: sum(f[k] for f in frames) / len(frames)
    return {'frames': len(frames), 'YMIN': min(f['YMIN'] for f in frames), 'YLOW': avg('YLOW'), 'YAVG': avg('YAVG'), 'YHIGH': avg('YHIGH'),
            'YMAX': max(f['YMAX'] for f in frames), 'UAVG': avg('UAVG'), 'VAVG': avg('VAVG'), 'SATAVG': sum(f.get('SATAVG', 0) for f in frames) / len(frames),
            'shadow_clip_risk': sum(1 for f in frames if f['YLOW'] <= 16) / len(frames),
            'highlight_clip_risk': sum(1 for f in frames if f['YHIGH'] >= 235) / len(frames)}


def suggest(m, ui=True):
    """Bounded starting correction from the measured 8-bit YUV stats.
    ui=True (product footage): highlight-clip risk is reported, not corrected, and the product limits apply."""
    lim = lambda k, v: max(-LIMITS.get(k, 1.0), min(LIMITS.get(k, 1.0), v))
    avg, lo, hi = m['YAVG'] / 255.0, m['YLOW'] / 255.0, m['YHIGH'] / 255.0
    exp = 0.0
    if avg < 0.28 and hi < 0.65: exp = (0.32 - avg) * 1.2
    elif avg > 0.72 and lo > 0.3: exp = (0.68 - avg) * 1.2
    spread = hi - lo
    con = (0.35 - spread) * 0.4 if spread < 0.35 else 0.0
    warmth = ((m['VAVG'] - 128) + (128 - m['UAVG'])) / 128.0
    cast = m['UAVG'] + m['VAVG'] - 256
    adj = {'exposure': lim('exposure', exp), 'contrast': lim('contrast', con), 'blacks': lim('blacks', 0.08 * m['shadow_clip_risk']),
           'whites': 0.0 if ui else lim('whites', -0.08 * m['highlight_clip_risk']),
           'temperature': lim('temperature', -0.25 * warmth) if abs(warmth) >= 0.08 else 0.0,
           'tint': lim('tint', -cast / 512.0) if abs(cast) >= 10 else 0.0}
    notes = []
    if ui:
        for k, v in list(adj.items()):
            if k in PRODUCT_LIMITS and abs(v) > PRODUCT_LIMITS[k]:
                notes.append('%s %.3f capped to the product limit +-%.2f' % (k, v, PRODUCT_LIMITS[k])); adj[k] = math.copysign(PRODUCT_LIMITS[k], v)
        if m['highlight_clip_risk'] > 0:
            notes.append('highlights at Y>=235 in %.0f%% of frames: expected on white UI panels, reported not corrected' % (100 * m['highlight_clip_risk']))
        if m['shadow_clip_risk'] > 0:
            notes.append('deep shadows (YLOW<=16): dark theme or crushed levels? check the raw frame before lifting')
    return {k: round(v, 3) + 0.0 for k, v in adj.items()}, notes


def probe(path, t0=None, t1=None, frames=SAMPLE_FRAMES, ui=True):
    """ffprobe colour metadata + ffmpeg signalstats over `frames` frames spread across [t0, t1] -> dict."""
    meta = _ffprobe_meta(path)
    is_img = path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp'))
    span = (t1 - t0) if (t0 is not None and t1 is not None) else meta['duration']
    vf = []
    if not is_img and span:
        vf.append('fps=%.4f' % max(0.1, min(2.0, frames / span)))
    vf += ['format=yuv444p', 'signalstats', 'metadata=print:file=-']
    cmd = ['ffmpeg', '-hide_banner', '-nostdin', '-v', 'error']
    if t0 is not None: cmd += ['-ss', '%.3f' % t0]
    cmd += ['-i', path]
    if t0 is not None and t1 is not None: cmd += ['-t', '%.3f' % (t1 - t0)]
    cmd += ['-vf', ','.join(vf), '-frames:v', str(frames), '-f', 'null', '-']
    r = subprocess.run(cmd, capture_output=True, text=True)
    m = summarize(parse_signalstats((r.stdout or '') + '\n' + (r.stderr or '')))     # Windows builds print to either stream
    adj, notes = suggest(m, ui)
    hdr = meta['transfer'] in ('smpte2084', 'arib-std-b67')
    if hdr: notes.append('HDR transfer flagged; this pipeline is SDR sRGB only (camera footage: python tools/ingest.py normalise makes an SDR working copy)')
    return {'source': meta, 'hdr': hdr, 'window': [t0, t1], 'measured': {k: round(v, 3) for k, v in m.items()}, 'suggest': adj, 'notes': notes}


def match(a, b, ui=True):
    """Offsets that bring measured B onto measured A's levels and cast (two clips of the same product screen)."""
    ya, yb = max(1.0, a['YAVG']), max(1.0, b['YAVG'])
    exp = math.log2(ya / yb)
    temp = -0.25 * (((b['VAVG'] - a['VAVG']) + (a['UAVG'] - b['UAVG'])) / 128.0)
    tint = -((b['UAVG'] + b['VAVG']) - (a['UAVG'] + a['VAVG'])) / 512.0
    cap = lambda k, v: max(-PRODUCT_LIMITS[k], min(PRODUCT_LIMITS[k], v)) if ui else v
    return {'exposure': round(cap('exposure', exp), 3), 'temperature': round(cap('temperature', temp), 3), 'tint': round(cap('tint', tint), 3),
            'delta': {'YAVG': round(b['YAVG'] - a['YAVG'], 2), 'UAVG': round(b['UAVG'] - a['UAVG'], 2), 'VAVG': round(b['VAVG'] - a['VAVG'], 2)}}


# ----------------------------------------------------------------------------------------------------- compare sheet
def _font(px):
    for p in ('C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'):
        if os.path.exists(p):
            return ImageFont.truetype(p, px)
    return ImageFont.load_default()


def compare_sheet(frame_path, grades, out, crop=None, cell_w=560, cols=4, pad=16, label_h=32, native=False, flags=False):
    """One reference frame under every candidate grade (grades: {label: adjust | {'lut':..,'intensity':..}}), the
    untouched frame first as 'original'; up to 16 cells, 4 per row. native=True keeps the crop at 1:1 so 1-2 level
    shifts stay visible (a 560 px downscale hides them). flags=True (v5.3) adds a second label line to every cell with
    what a scope would show: the clipped share, the cast and the skin-cluster angle (scope_flags)."""
    im = Image.open(frame_path).convert('RGB')
    if crop: x, y, w, h = crop; im = im.crop((x, y, x + w, y + h))
    src = to_float(im)
    cells = [('original', src)]
    for label, g in list(grades.items())[:15]:
        g = dict(g); broll = bool(g.pop('broll', False))
        cells.append((label, apply_adjust(src, g, broll=broll or any(k not in ADJUST_KEYS for k in g))))
    if flags: label_h = max(label_h, 52)
    cw = im.width if native else cell_w
    ch = int(round(im.height * cw / im.width))
    rows = (len(cells) + cols - 1) // cols
    sheet = Image.new('RGB', (pad + cols * (cw + pad), pad + rows * (ch + label_h + pad)), (24, 24, 24))
    d = ImageDraw.Draw(sheet); f = _font(16); f2 = _font(13)
    for i, (label, arr) in enumerate(cells):
        r, c = divmod(i, cols); x0, y0 = pad + c * (cw + pad), pad + r * (ch + label_h + pad)
        d.rectangle((x0, y0, x0 + cw - 1, y0 + label_h - 1), fill=(40, 40, 40)); d.text((x0 + 8, y0 + 8), label, font=f, fill=(235, 235, 235))
        if flags: d.text((x0 + 8, y0 + 31), flags_text(scope_flags(arr)), font=f2, fill=(170, 176, 184))
        sheet.paste(to_image(arr).resize((cw, ch), Image.LANCZOS) if (cw, ch) != im.size else to_image(arr), (x0, y0 + label_h))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); sheet.save(out)
    return sheet.size, len(cells)


# ------------------------------------------------------------------------------------------------------------- LUTs
def parse_cube(path, max_size=CUBE_MAX):
    """.cube -> {'size': N, 'table': float32 (N,N,N,3) indexed [r][g][b], 'domain': (min, max), 'title'}.
    3D only (LUT_1D_SIZE is rejected); exactly N^3 finite rows in the standard red-fastest order; a failure names the
    line. v5.3: 2..65 points a side (grading applications export 65); a larger table, up to 129, is read and resampled
    to `max_size` with a 'note' in the result."""
    size, title, dmin, dmax, data, where = None, '', np.zeros(3), np.ones(3), [], []
    with open(path, encoding='utf-8-sig', errors='replace') as fh:     # -sig: a byte-order mark before the first keyword is passed over
        for ln, line in enumerate(fh, 1):
            s = line.strip()
            if not s or s[0] == '#': continue
            if s[0] in '0123456789-+.':                                  # a table row; the numbers are read together below
                data.append(s); where.append(ln); continue
            key = s.split()[0].upper()
            if key == 'TITLE': title = s[5:].strip().strip('"')
            elif key == 'LUT_1D_SIZE': raise ValueError('%s: 1D LUTs are not supported' % path)
            elif key == 'LUT_3D_SIZE':
                try: size = int(s.split()[1])
                except (IndexError, ValueError): raise ValueError('%s:%d LUT_3D_SIZE needs a whole number' % (path, ln))
                if not 2 <= size <= max(max_size, CUBE_READ_MAX):
                    raise ValueError('%s:%d LUT_3D_SIZE %d outside 2..%d (export a %d-point table)' % (path, ln, size, max(max_size, CUBE_READ_MAX), max_size))
            elif key in ('DOMAIN_MIN', 'DOMAIN_MAX', 'LUT_3D_INPUT_RANGE'):
                need = 2 if key == 'LUT_3D_INPUT_RANGE' else 3
                try: nums = [float(v) for v in s.split()[1:need + 1]]
                except ValueError: nums = []
                if len(nums) != need: raise ValueError('%s:%d %s needs %d numbers' % (path, ln, key, need))
                if key == 'DOMAIN_MIN': dmin = np.array(nums)
                elif key == 'DOMAIN_MAX': dmax = np.array(nums)
                else: dmin, dmax = np.full(3, nums[0]), np.full(3, nums[1])
            else:
                data.append(s); where.append(ln)                         # not a keyword of the format: named as an unreadable row below
    try:                                                                 # every row three numbers, all finite: read them in one go
        whole = all(len(s.split()) == 3 for s in data)
        vals = np.array(' '.join(data).split(), np.float64) if whole else None
        whole = whole and len(vals) == 3 * len(data) and bool(np.isfinite(vals).all())
    except ValueError:
        whole = False
    if not whole:                                                        # row by row, as 5.2.6 read them: the first three numbers of a row count
        rows = []
        for s, ln in zip(data, where):
            try: row = [float(v) for v in s.split()[:3]]
            except ValueError: raise ValueError('%s:%d unreadable line %r' % (path, ln, s[:40]))
            if len(row) != 3: raise ValueError('%s:%d a table row has three numbers, this one has %d' % (path, ln, len(row)))
            if not all(math.isfinite(v) for v in row): raise ValueError('%s:%d a value is not finite: %r' % (path, ln, s[:40]))
            rows.append(row)
        vals = np.array(rows, np.float64).reshape(-1)
    if size is None: raise ValueError('%s: missing LUT_3D_SIZE' % path)
    if len(data) != size ** 3:
        raise ValueError('%s: expected %d rows for LUT_3D_SIZE %d, found %d (the data ends at line %d)' % (path, size ** 3, size, len(data), where[-1] if where else 0))
    if (dmax <= dmin).any(): raise ValueError('%s: DOMAIN_MAX must exceed DOMAIN_MIN' % path)
    tbl = vals.astype(np.float32).reshape(size, size, size, 3).transpose(2, 1, 0, 3)        # file order: r fastest -> [r][g][b]
    lut = {'size': size, 'table': tbl, 'domain': (dmin, dmax), 'title': title}
    if size > max_size:
        lut = resample_lut(lut, max_size)
        lut['note'] = 'resampled from %d to %d points a side' % (size, max_size)
    return lut


def resample_lut(lut, size):
    """The same table at `size` points a side (trilinear samples of the original at the new lattice)."""
    dmin, dmax = lut['domain']
    g = np.linspace(0.0, 1.0, size)
    r, gg, b = np.meshgrid(g, g, g, indexing='ij')
    pts = (np.stack([r, gg, b], axis=-1) * (dmax - dmin) + dmin).astype(np.float32)
    return {'size': size, 'table': apply_lut(pts, lut).astype(np.float32), 'domain': (dmin, dmax), 'title': lut.get('title', '')}


def apply_lut(arr, lut, intensity=1.0):
    """Trilinear 3D LUT lookup on a float image, mixed with the source by intensity. B-ROLL ONLY."""
    N, T = lut['size'], lut['table']; dmin, dmax = lut['domain']
    p = np.clip((arr - dmin) / (dmax - dmin), 0, 1) * (N - 1)
    i0 = np.floor(p).astype(np.int32); i0 = np.clip(i0, 0, N - 2); f = p - i0
    r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
    fr, fg, fb = f[..., 0:1], f[..., 1:2], f[..., 2:3]                 # (..., 1) so they broadcast over the 3 output channels
    c00 = T[r0, g0, b0] * (1 - fr) + T[r0 + 1, g0, b0] * fr
    c10 = T[r0, g0 + 1, b0] * (1 - fr) + T[r0 + 1, g0 + 1, b0] * fr
    c01 = T[r0, g0, b0 + 1] * (1 - fr) + T[r0 + 1, g0, b0 + 1] * fr
    c11 = T[r0, g0 + 1, b0 + 1] * (1 - fr) + T[r0 + 1, g0 + 1, b0 + 1] * fr
    c0 = c00 * (1 - fg) + c10 * fg; c1 = c01 * (1 - fg) + c11 * fg
    out = c0 * (1 - fb) + c1 * fb
    return arr + (out - arr) * float(intensity)


_CUBES = {}


def lut_file(path):
    """Where a grade's table is: the path as written (absolute, or from the working directory, as in 5.2.6), else the
    same path inside the project, so that a grade and its key do not depend on the folder a tool was started from."""
    p = str(path)
    if os.path.isabs(p) or os.path.exists(p):
        return p
    alt = os.path.join(default_project(), p)
    return alt if os.path.exists(alt) else p


def load_cube(path):
    """parse_cube() once per file state: a grade that names a table is applied to every frame of a clip."""
    st = os.stat(path); key = (os.path.abspath(path), st.st_mtime_ns, st.st_size)
    if key not in _CUBES:
        _CUBES.clear(); _CUBES[key] = parse_cube(path)
    return _CUBES[key]


def bake_cube(adj, out, size=33, title='FDE Demo Builder adjust bake'):
    """Bake an adjust vector (b-roll keys allowed; v5.3: a look at a strength, a group) into a .cube so build tools can
    apply it with ffmpeg lut3d. Six decimals, LF line ends, 2..65 points a side. A table maps a colour to a colour: a
    key that depends on where a pixel is (a blur, a mask, guard points) is refused. The file is read back and compared
    with the maths at every lattice point; more than one level apart raises."""
    if not 2 <= int(size) <= CUBE_MAX:
        raise ValueError('table size %s outside 2..%d (33 is the default, 65 the largest)' % (size, CUBE_MAX))
    spatial = [k for k in (adj if isinstance(adj, dict) else {}) if k in SPATIAL_KEYS or k == 'guard']
    if spatial:
        raise ValueError('%s cannot be baked: a table maps a colour to a colour and knows no pixel position' % ', '.join(spatial))
    size = int(size)
    g = np.linspace(0, 1, size, dtype=np.float32)
    b, gg, r = np.meshgrid(g, g, g, indexing='ij')                      # red fastest in the file
    grid = np.stack([r, gg, b], axis=-1).reshape(-1, 1, 3)
    graded = apply_adjust(grid, adj, broll=True).reshape(-1, 3)
    with open(out, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('TITLE "%s"\nLUT_3D_SIZE %d\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n' % (title, size))
        fh.write('\n'.join(map('%.6f %.6f %.6f'.__mod__, map(tuple, graded.tolist()))) + '\n')
    _CUBES.clear()                                          # a table baked again at the same size has the same byte count: never read the earlier one from memory
    worst = cube_error(out, graded)
    if worst > 1.0:
        raise RuntimeError('%s reads back %.2f levels from the maths at a lattice point: the table was not written whole' % (out, worst))
    return out


def cube_error(path, graded):
    """Largest difference, in 8-bit levels, between a baked file and the values it was written from (file order)."""
    lut = parse_cube(path)
    back = lut['table'].transpose(2, 1, 0, 3).reshape(-1, 3)
    return float(np.abs(back - np.asarray(graded, np.float32).reshape(-1, 3)).max() * 255.0)


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


# ----------------------------------------------------------------------------------------- v5.3: looks and groups
def set_project(path):
    """Where grade_groups.json and looks/ are read from. The gates and the CLI call it; extraction needs no call."""
    global _PROJECT
    _PROJECT = os.path.abspath(path) if path else None


def default_project():
    """The project a grade belongs to: set_project() when it was called; else the folder above this tool when that is a
    film project (a scaffold copies tools/ into the project and extract_clips.py imports that copy); else the working
    directory."""
    if _PROJECT:
        return _PROJECT
    up = os.path.dirname(HERE)
    if os.path.exists(os.path.join(up, 'clips.json')) or os.path.exists(os.path.join(up, 'film.json')):
        return up
    return os.getcwd()


def look_dirs():
    """Folders searched for a recipe, in order: the project's looks/, then the looks/ beside this tool's folder."""
    out = []
    for d in (default_project(), os.path.dirname(HERE)):
        p = os.path.abspath(os.path.join(d, 'looks'))
        if os.path.isdir(p) and p not in out:
            out.append(p)
    return out


_LOOKS, _GROUPS = {}, {}


def _small_file(p):
    """(the bytes of a recipe or of grade_groups.json, a cache key made from them). The key is the content and not the
    file's time stamp: two saves within one tick of the clock can carry the same time and the same size (0.5 edited
    to 0.6), and a grade read from the earlier save would be applied and stamped as if it were the later one."""
    with open(p, 'rb') as fh:
        raw = fh.read()
    return raw, (os.path.abspath(p), hashlib.sha256(raw).hexdigest())


def validate_look(doc, where='look'):
    """A recipe document -> {id, intent, adjust, strength {default, min, max}, use_for, never_for}, or ValueError that
    names the file and the key."""
    if not isinstance(doc, dict):
        raise ValueError('%s: a look recipe is a JSON object' % where)
    known = ('id', 'intent', 'adjust', 'strength', 'use_for', 'never_for')
    bad = [k for k in doc if k not in known and not str(k).startswith('_')]
    if bad:
        raise ValueError('%s: unknown keys %s (a recipe has %s)' % (where, bad, ', '.join(known)))
    lid = str(doc.get('id') or '')
    if not LOOK_ID_RE.match(lid):
        raise ValueError('%s: "id" must be lower-case letters, digits and hyphens (got %r)' % (where, doc.get('id')))
    intent = ' '.join(str(doc.get('intent') or '').split())
    if not intent:
        raise ValueError('%s: "intent" is one line that says what the look is for' % where)
    adj = doc.get('adjust')
    if not isinstance(adj, dict) or not adj:
        raise ValueError('%s: "adjust" must be an object of recipe keys' % where)
    extra = [k for k in adj if k not in RECIPE_KEYS]
    if extra:
        raise ValueError('%s: adjust keys %s are not recipe keys (%s)' % (where, extra, ', '.join(RECIPE_KEYS)))
    try:
        clean = validate_adjust(adj, broll=True)
    except (ValueError, TypeError) as e:
        raise ValueError('%s: %s' % (where, e))
    st = doc.get('strength')
    if not isinstance(st, dict) or any(k not in st for k in ('default', 'min', 'max')):
        raise ValueError('%s: "strength" needs default, min and max' % where)
    try:
        band = {k: float(st[k]) for k in ('default', 'min', 'max')}
    except (TypeError, ValueError):
        raise ValueError('%s: "strength" default, min and max are numbers' % where)
    if not 0 < band['min'] <= band['default'] <= band['max'] <= 1:
        raise ValueError('%s: strength needs 0 < min <= default <= max <= 1' % where)
    tags = {}
    for k in ('use_for', 'never_for'):
        v = doc.get(k, [])
        if not isinstance(v, list) or any(not isinstance(x, str) for x in v):
            raise ValueError('%s: "%s" is a list of short tags' % (where, k))
        tags[k] = [x.strip().lower() for x in v if x.strip()]
    return {'id': lid, 'intent': intent, 'adjust': clean, 'strength': band, 'use_for': tags['use_for'], 'never_for': tags['never_for']}


def load_look(look_id):
    """The recipe looks/<id>.json (the project's own folder first), validated; ValueError when it is not on file."""
    lid = str(look_id)
    if not LOOK_ID_RE.match(lid):
        raise ValueError('look id %r: lower-case letters, digits and hyphens' % (look_id,))
    dirs = look_dirs()
    for d in dirs:
        p = os.path.join(d, lid + '.json')
        if not os.path.exists(p):
            continue
        raw, key = _small_file(p)
        if key not in _LOOKS:
            try:
                doc = json.loads(raw.decode('utf-8-sig'))  # -sig: a file saved with a byte-order mark is read all the same
            except ValueError as e:
                raise ValueError('%s is not valid JSON (%s)' % (p, e))
            rec = validate_look(doc, p)
            if rec['id'] != lid:
                raise ValueError('%s: "id" is %r but the file is named %s.json' % (p, rec['id'], lid))
            rec['file'] = p
            if len(_LOOKS) > 64:
                _LOOKS.clear()
            _LOOKS[key] = rec
        return _LOOKS[key]
    if not dirs:
        raise ValueError('look %r is not on file: there is no looks/ folder in %s (copy looks/ from the plugin\'s scripts/film/ folder into the project)'
                         % (lid, default_project()))
    raise ValueError('look %r is not on file (looked in %s); `python tools/grade.py looks` lists the recipes' % (lid, ', '.join(dirs)))


def list_looks():
    """Every recipe on file, the project's own first: [{id, intent, ...} | {id, error}]."""
    out, seen = [], set()
    for d in look_dirs():
        for f in sorted(os.listdir(d)):
            lid = f[:-5]
            if not f.endswith('.json') or lid in seen:
                continue
            seen.add(lid)
            try:
                out.append(load_look(lid))
            except ValueError as e:
                out.append({'id': lid, 'error': str(e)})
    return out


def load_groups():
    """grade_groups.json of the project -> {id: grade}; {} when the project has none. Keys that start with "_" are notes."""
    p = os.path.join(default_project(), GROUPS_FILE)
    if not os.path.exists(p):
        return {}
    raw, key = _small_file(p)
    if key not in _GROUPS:
        try:
            doc = json.loads(raw.decode('utf-8-sig'))
        except ValueError as e:
            raise ValueError('%s is not valid JSON (%s)' % (p, e))
        if not isinstance(doc, dict):
            raise ValueError('%s: write {"<group id>": <grade>, ...}' % p)
        _GROUPS.clear(); _GROUPS[key] = {str(k): v for k, v in doc.items() if not str(k).startswith('_')}
    return _GROUPS[key]


def resolve_grade(adj, broll=False):
    """A grade with its group reference followed: {"group": "<id>"} -> the group's own grade (plus the clip's guard
    points). Any other grade is returned as it is. The group replaces nothing and merges nothing: a clip either names a
    group or carries its own grade."""
    if not isinstance(adj, dict) or 'group' not in adj:
        return adj
    extra = [k for k in adj if k not in ('group', 'guard')]
    if extra:
        raise ValueError('a grade that names a group carries nothing else but guard points (found %s): a clip\'s own grade '
                         'replaces the group\'s, the two are not merged' % extra)
    groups, gid = load_groups(), str(adj['group'])
    if gid not in groups:
        raise ValueError('grade group %r is not defined in %s (defined: %s)' % (gid, os.path.join(default_project(), GROUPS_FILE),
                                                                              ', '.join(sorted(groups)) or 'none'))
    g = groups[gid]
    if not isinstance(g, dict):
        raise ValueError('grade group %r must be a grade object' % gid)
    if 'group' in g:
        raise ValueError('grade group %r names another group: groups do not nest' % gid)
    if 'guard' in g:
        raise ValueError('grade group %r carries guard points: they are pixel positions of one clip, so they go on the clip' % gid)
    if not broll and any(k not in ADJUST_KEYS for k in g):
        raise ValueError('grade group %r carries %s: a product clip never joins a look group (product footage takes corrective keys only)'
                         % (gid, sorted(k for k in g if k not in ADJUST_KEYS)))
    out = dict(g)
    if 'guard' in adj:
        out['guard'] = adj['guard']
    return out


def grade_key(adj, broll=False):
    """16 hex digits that change exactly when the pixels a grade produces can change: the resolved grade (a group
    followed, the look's recipe and strength, the bytes of a named table), without guard points. None for no grade."""
    if not adj:
        return None
    a = validate_adjust(adj, broll)
    doc = {k: v for k, v in a.items() if k != 'guard'}
    if 'look' in doc:
        doc['look'] = {'id': doc['look'], 'adjust': load_look(doc['look'])['adjust']}
    if 'lut' in doc:
        table = lut_file(doc['lut'])
        doc['lut'] = file_sha256(table) if os.path.isfile(table) else 'missing:' + doc['lut']
    doc['broll'] = bool(broll)
    return hashlib.sha256(json.dumps(doc, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def describe_grade(adj, broll=False):
    """One short phrase for a message: 'look dawn-warm at 0.50 (group harbour-cam) + exposure, contrast'."""
    if not adj:
        return 'no grade'
    a = validate_adjust(adj, broll)
    parts = []
    if a.get('look'):
        parts.append('look %s at %.2f' % (a['look'], a['strength']))
    if a.get('lut'):
        parts.append('table %s at %.2f' % (os.path.basename(a['lut']), a.get('lut_intensity', 1.0)))
    keys = [k for k in a if k not in ('look', 'strength', 'lut', 'lut_intensity', 'guard')]
    if keys:
        parts.append(', '.join(keys))
    text = ' + '.join(parts) or 'empty grade'
    return text + (' (group %s)' % adj['group'] if isinstance(adj, dict) and 'group' in adj else '')


def check_bounds(adj, source):
    """What a grade breaks for a clip the media ledger records as `source`:
         'product'  the product recording, or frames extracted from it: corrective keys inside the product limits
         'people'   third-party footage with people in it: corrective keys, exposure within 0.15 EV, temperature and
                    tint within 0.10, saturation within 0.05, a look or a table at no more than 0.6
         'story'    third-party footage with nobody in it, or frames the film made itself: the whole b-roll kit, a look
                    no stronger than the top of its band
       -> (problems, notes). A grade that does not validate is one problem; a look under its band is a note."""
    try:
        a = validate_adjust(adj, broll=source != 'product')
    except (ValueError, TypeError, OSError) as e:
        return [str(e) + (': product pixels are never recoloured' if source == 'product' else '')], []
    problems, notes = [], []
    if source == 'people':
        extra = [k for k in a if k not in PEOPLE_KEYS]
        if extra:
            problems.append('%s on footage with people: corrective keys only' % ', '.join(extra))
        for k, lim in PEOPLE_LIMITS.items():
            if abs(a.get(k, 0.0)) > lim + 1e-9:
                problems.append('%s=%+.2f is over +-%.2f for footage with people' % (k, a[k], lim))
        if a.get('look') and a['strength'] > PEOPLE_LOOK_MAX + 1e-9:
            problems.append('look %s at %.2f is over %.1f for footage with people' % (a['look'], a['strength'], PEOPLE_LOOK_MAX))
        if a.get('lut') and a.get('lut_intensity', 1.0) > PEOPLE_LOOK_MAX + 1e-9:
            problems.append('a table at intensity %.2f is over %.1f for footage with people (set "lut_intensity")'
                            % (a.get('lut_intensity', 1.0), PEOPLE_LOOK_MAX))
    if a.get('look'):
        rec = load_look(a['look'])
        if source == 'people' and 'people' in rec['never_for']:
            problems.append('look %s is marked never for people' % rec['id'])
        if a['strength'] < rec['strength']['min'] - 1e-9:
            notes.append('look %s at %.2f is under its band %.2f-%.2f: at that strength it changes little'
                         % (rec['id'], a['strength'], rec['strength']['min'], rec['strength']['max']))
    return problems, notes


def _project_clips(project):
    """The clips of a project's clips.json (entries that are objects with a name), and the default recording."""
    cj = os.path.join(project, 'clips.json')
    clips = []
    if os.path.exists(cj):
        with open(cj, encoding='utf-8') as fh:
            doc = json.load(fh)
        clips = [c for c in (doc if isinstance(doc, list) else []) if isinstance(c, dict) and c.get('name')]
    rec = 'recording.mp4'
    try:
        with open(os.path.join(project, 'film.json'), encoding='utf-8') as fh:
            rec = json.load(fh).get('recording') or rec
    except (OSError, ValueError):
        pass
    return clips, rec


def groups_report(project=None):
    """Every graded clip of the project with the key of its resolved grade, and what has to be extracted again:
       {'groups': {id: {'members': [...], 'grade': text | None, 'error': text | None}},
        'clips': [{'name', 'broll', 'group', 'key', 'recorded', 'state': 'current' | 'stale' | 'not stamped' | 'error', 'error'}],
        'stale': [names], 'errors': [text]}
    A clip's recorded key is `grade_key` in broll/<clip>/meta.json when extraction wrote one, else the stamp file
    out/grade_keys.json (`grade.py groups --stamp`, run after an extraction)."""
    set_project(project or default_project())
    P = default_project()
    clips, _ = _project_clips(P)
    stamp = {}
    sp = os.path.join(P, KEYS_FILE)
    if os.path.exists(sp):
        try:
            with open(sp, encoding='utf-8') as fh:
                stamp = json.load(fh)
        except ValueError:
            stamp = {}
        if not isinstance(stamp, dict):                     # not a stamp this tool wrote: as if there were none
            stamp = {}
    rep = {'project': P, 'groups': {}, 'clips': [], 'stale': [], 'errors': []}
    try:
        groups = load_groups()
    except ValueError as e:
        groups = {}; rep['errors'].append(str(e))
    for gid, g in groups.items():
        row = {'members': [], 'grade': None, 'error': None}
        try:
            row['grade'] = describe_grade(g, broll=True)
        except (ValueError, TypeError, OSError) as e:
            row['error'] = str(e); rep['errors'].append('group %s: %s' % (gid, e))
        rep['groups'][gid] = row
    for c in clips:
        g = c.get('grade')
        if not g:
            continue
        broll = bool(c.get('broll'))
        row = {'name': c['name'], 'broll': broll, 'group': g.get('group') if isinstance(g, dict) else None, 'key': None, 'recorded': None,
               'state': 'not stamped', 'error': None}
        try:
            row['key'] = grade_key(g, broll)
        except (ValueError, TypeError, OSError) as e:
            row['state'], row['error'] = 'error', str(e); rep['errors'].append('%s: %s' % (c['name'], e))
        if row['group'] in rep['groups']:
            rep['groups'][row['group']]['members'].append(c['name'])
        meta = os.path.join(P, 'broll', c['name'], 'meta.json')
        if os.path.exists(meta):
            try:
                with open(meta, encoding='utf-8') as fh:
                    row['recorded'] = json.load(fh).get('grade_key')
            except ValueError:
                pass
        row['recorded'] = row['recorded'] or stamp.get(c['name'])
        if row['key'] and row['recorded']:
            row['state'] = 'current' if row['recorded'] == row['key'] else 'stale'
            if row['state'] == 'stale':
                rep['stale'].append(c['name'])
        rep['clips'].append(row)
    return rep


def stamp_keys(project=None):
    """Record the grade key of every graded clip in out/grade_keys.json. Run it after extract_clips.py, so that a later
    edit of a grade, a group or a recipe shows up as the clips to extract again. A clip whose grade does not resolve has
    no key and is left out (groups_report() lists it under 'errors')."""
    rep = groups_report(project)
    doc = {r['name']: r['key'] for r in rep['clips'] if r['key']}
    p = os.path.join(rep['project'], KEYS_FILE)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(doc, fh, indent=1, sort_keys=True); fh.write('\n')
    return p, doc


def _clip_frame(project, c, recording):
    """One ungraded frame of a clip's source, cropped the way extraction crops it (a still's t or the middle of its
    window, a seq's first frame, a page's first layer)."""
    from io import BytesIO
    if 'win' in c: t = (c['win'][0] + c['win'][1]) / 2.0
    elif 't' in c: t = float(c['t'])
    elif 't0' in c: t = float(c['t0']) + 0.05
    else:
        L = (c.get('layers') or [{}])[0]
        t = (L['win'][0] + L['win'][1]) / 2.0 if 'win' in L else float(L.get('t', 0))
    src = os.path.join(project, c.get('file') or recording)
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % t, '-i', src, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'],
                       capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError('no frame at %.2f s in %s' % (t, src))
    im = Image.open(BytesIO(r.stdout)).convert('RGB')
    box = c.get('crop') or (c.get('band') if c.get('kind') == 'page' else None)
    if box:
        x, y, w, h = [int(v) for v in box[:4]]; im = im.crop((x, y, x + w, y + h))
    return im


def group_pages(project=None, out_dir=None, cell_w=480, pad=16, label_h=32):
    """One page per grade group: every member clip as shot and under the group's grade, side by side, so that the cuts
    of one camera can be judged in one light. -> [(group id, path, members)]."""
    rep = groups_report(project)
    P = rep['project']
    clips, recording = _project_clips(P)
    by_name = {c['name']: c for c in clips}
    out_dir = out_dir or os.path.join(P, 'out', 'qa', 'grade_groups')
    os.makedirs(out_dir, exist_ok=True)
    pages, f = [], _font(16)
    for gid, row in rep['groups'].items():
        pairs = []
        for name in row['members']:
            c = by_name[name]
            try:
                im = _clip_frame(P, c, recording)
                pairs.append((name, im, to_image(apply_adjust(to_float(im), c['grade'], broll=bool(c.get('broll'))))))
            except (RuntimeError, ValueError, OSError) as e:
                print('  %s/%s: %s' % (gid, name, str(e)[:120]))
        if not pairs:
            continue
        hs = [int(round(im.height * cell_w / im.width)) for _, im, _ in pairs]
        sheet = Image.new('RGB', (pad * 3 + cell_w * 2, pad + sum(h + label_h + pad for h in hs)), (24, 24, 24))
        d, y = ImageDraw.Draw(sheet), pad
        for (name, im, graded), h in zip(pairs, hs):
            for k, (pic, tag) in enumerate(((im, 'as shot'), (graded, row['grade'] or gid))):
                x0 = pad + k * (cell_w + pad)
                d.rectangle((x0, y, x0 + cell_w - 1, y + label_h - 1), fill=(40, 40, 40))
                d.text((x0 + 8, y + 8), ('%s: %s' % (name, tag))[:56], font=f, fill=(235, 235, 235))
                sheet.paste(pic.resize((cell_w, h), Image.LANCZOS), (x0, y + label_h))
            y += h + label_h + pad
        p = os.path.join(out_dir, re.sub(r'[^A-Za-z0-9._-]+', '_', gid) + '.png'); sheet.save(p)
        pages.append((gid, p, [n for n, _, _ in pairs]))
    return pages


# ------------------------------------------------------------------------------------------------- v5.3: scopes
def scope_flags(arr):
    """What a set of scopes shows, as numbers. arr: float RGB 0..1 ->
         clipped_high   share of pixels with a channel at the top of the range
         clipped_low    share of pixels with every channel at the bottom
         cast           {warm: R - B, green: G - (R + B) / 2} in levels over the near-neutral mid-tones, or None when under
                        2 % of the picture is near-neutral
         skin           {share, angle, off_line}: the mean vectorscope angle of the pixels inside a loose skin gate and
                        its distance from the skin-tone line (123 degrees), or None when under 1 % of the picture is"""
    px = np.asarray(arr, np.float32).reshape(-1, 3)
    mx, mn = px.max(axis=1), px.min(axis=1)
    Y = px @ LUMA709
    out = {'clipped_high': round(float((mx >= 254.5 / 255.0).mean()), 4), 'clipped_low': round(float((mx <= 1.5 / 255.0).mean()), 4),
           'cast': None, 'skin': None}
    neutral = ((mx - mn) < 24.0 / 255.0) & (Y > 40.0 / 255.0) & (Y < 220.0 / 255.0)
    if neutral.mean() >= 0.02:
        m = px[neutral].mean(axis=0) * 255.0
        out['cast'] = {'warm': round(float(m[0] - m[2]), 1), 'green': round(float(m[1] - (m[0] + m[2]) / 2.0), 1), 'share': round(float(neutral.mean()), 3)}
    y601 = px @ np.array([0.299, 0.587, 0.114], np.float32)
    cb = 128.0 + 224.0 * (px[:, 2] - y601) / 1.772
    cr = 128.0 + 224.0 * (px[:, 0] - y601) / 1.402
    gate = (cb >= 77) & (cb <= 127) & (cr >= 133) & (cr <= 173) & (y601 > 0.2) & ((cb - 128.0) ** 2 + (cr - 128.0) ** 2 >= 144.0)   # 12 from neutral: a warm grey is not skin
    if gate.mean() >= 0.01:
        ang = math.degrees(math.atan2(float(cr[gate].mean()) - 128.0, float(cb[gate].mean()) - 128.0)) % 360.0
        out['skin'] = {'share': round(float(gate.mean()), 3), 'angle': round(ang, 1), 'off_line': round(ang - SKIN_LINE_DEG, 1)}
    return out


def flags_text(f):
    parts = ['clipped %.1f%% high, %.1f%% low' % (100 * f['clipped_high'], 100 * f['clipped_low'])]
    c = f.get('cast')
    if c:
        warm = 'neutral' if abs(c['warm']) < 3 else ('warm %+.0f' % c['warm'] if c['warm'] > 0 else 'cool %+.0f' % c['warm'])
        green = '' if abs(c['green']) < 3 else (', green %+.0f' % c['green'] if c['green'] > 0 else ', magenta %+.0f' % c['green'])
        parts.append('cast ' + warm + green)
    s = f.get('skin')
    if s:
        parts.append('skin %.0f deg (%+.0f from the line)' % (s['angle'], s['off_line']))
    return '; '.join(parts)


SCOPE_GRAPH = ('format=yuv444p,split=4[a][b][c][d];'
               '[a]waveform=mode=column:components=1:display=overlay:graticule=green,scale=512:256[w];'
               '[b]format=gbrp,waveform=mode=column:display=parade:components=7:graticule=green,scale=512:256[p];'
               '[c]vectorscope=mode=color3:graticule=green,scale=256:256[v];'
               '[d]histogram=display_mode=stack,scale=256:256[h];'
               '[w][p][v][h]xstack=inputs=4:layout=0_0|0_256|512_0|512_256[o]')


def scopes(path, out, t=None):
    """One image for a frame or a clip (t seconds in; default the middle): luma waveform, RGB parade, vectorscope with
    the skin-tone line, histogram (ffmpeg's own filters), and the computed flags under them. -> (out, flags)."""
    from io import BytesIO
    is_img = path.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.webp'))
    if not is_img and t is None:
        t = (_ffprobe_meta(path)['duration'] or 0.0) / 2.0
    pre = ['-ss', '%.3f' % t] if not is_img else []
    raw = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error'] + pre + ['-i', path, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'],
                         capture_output=True)
    if raw.returncode != 0 or not raw.stdout:
        raise RuntimeError('no frame could be read from %s' % path)
    frame = Image.open(BytesIO(raw.stdout)).convert('RGB')
    flags = scope_flags(to_float(frame))
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'image2pipe', '-vcodec', 'png', '-i', '-', '-filter_complex', SCOPE_GRAPH,
                        '-map', '[o]', '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], input=raw.stdout, capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError('ffmpeg could not draw the scopes: %s' % (r.stderr.decode('utf-8', 'replace')[-160:]))
    body = Image.open(BytesIO(r.stdout)).convert('RGB')
    head, foot = 24, 30
    sheet = Image.new('RGB', (body.width, head + body.height + foot), (24, 24, 24))
    sheet.paste(body, (0, head))
    d, f = ImageDraw.Draw(sheet), _font(14)
    for x, y, label in ((8, head, 'luma waveform'), (8, head + 256, 'RGB parade'), (520, head, 'vectorscope, skin-tone line'), (520, head + 256, 'histogram')):
        d.text((x, y + 4), label, font=f, fill=(200, 205, 212))
    cx, cy, rad = 512 + 128.0, head + 127.5, 118.0                       # the vectorscope cell: x = Cb, y = 255 - Cr
    a = math.radians(SKIN_LINE_DEG)
    d.line((cx, cy, cx + rad * math.cos(a), cy - rad * math.sin(a)), fill=(240, 200, 150), width=1)
    name = os.path.basename(path) + ('' if is_img else ' @ %.2f s' % t)
    d.text((8, 4), name[:90], font=f, fill=(235, 235, 235))
    d.text((8, head + body.height + 7), flags_text(flags)[:120], font=f, fill=(235, 235, 235))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True); sheet.save(out)
    return out, flags


# ------------------------------------------------------------------------------------------------------ speed ramps
RMIN, RMAX, CELLS = 0.1, 10.0, 48


def _lane(lane):
    return sorted([[float(p[0]), max(RMIN, min(RMAX, float(p[1]))), float(p[2]) if len(p) > 2 else 0.0] for p in lane], key=lambda p: p[0])


def rate_at(lane, dt):
    """Rate at clip-local dt: log-space interpolation, optional per-segment bend x^(2^(2*curve))."""
    if isinstance(lane, (int, float)): return float(lane)
    P = _lane(lane)
    if not P: return 1.0
    if dt <= P[0][0]: return P[0][1]
    if dt >= P[-1][0]: return P[-1][1]
    lo, hi = 0, len(P) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if P[m][0] <= dt: lo = m
        else: hi = m
    a, b = P[lo], P[hi]; span = b[0] - a[0]
    if span <= 0: return b[1]
    x = (dt - a[0]) / span
    if a[2]: x = x ** (2.0 ** (2.0 * a[2]))
    return math.exp(math.log(a[1]) + (math.log(b[1]) - math.log(a[1])) * x)


def ramp_table(lane):
    """(ts, ss): clip-local times and the source seconds consumed by each, 48 trapezoid cells per segment."""
    P = _lane(lane); ts, ss = [0.0], [0.0]
    def push(t):
        pt = ts[-1]
        if t <= pt: return
        ts.append(t); ss.append(ss[-1] + (rate_at(lane, pt) + rate_at(lane, t)) / 2.0 * (t - pt))
    if P:
        push(max(0.0, P[0][0]))
        for i in range(1, len(P)):
            a, b = P[i - 1][0], P[i][0]
            if b <= 0: continue
            for k in range(1, CELLS + 1): push(max(a, 0.0) + (b - a) * k / CELLS)
    return ts, ss, (P[0][1] if P else 1.0), (P[-1][1] if P else 1.0)


def _interp(xs, ys, x):
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if xs[m] <= x: lo = m
        else: hi = m
    return ys[lo] + (ys[hi] - ys[lo]) * (x - xs[lo]) / (xs[hi] - xs[lo])


def source_time(lane, dt):
    """Source seconds on screen at clip-local dt (the integral of the rate)."""
    if isinstance(lane, (int, float)): return dt * float(lane)
    ts, ss, first, last = ramp_table(lane)
    if dt <= 0: return dt * first
    if dt >= ts[-1]: return ss[-1] + (dt - ts[-1]) * last
    return _interp(ts, ss, dt)


def time_at_source(lane, s):
    """Inverse: the clip-local time at which `s` source seconds have been consumed."""
    if isinstance(lane, (int, float)): return s / float(lane)
    ts, ss, first, last = ramp_table(lane)
    if s <= 0: return s / first
    if s >= ss[-1]: return ts[-1] + (s - ss[-1]) / last
    return _interp(ss, ts, s)


def frame_at(lane, dt, fps, n_frames, from_=1):
    """Source frame index (1-based, like f_001.jpg) shown at dt; held on the last frame once the source runs out."""
    f = from_ + int(math.floor(max(0.0, source_time(lane, max(0.0, dt))) * fps + 1e-6))
    return max(from_, min(n_frames, f))


def hold_frames(lane, shot_dur, fps, n_frames, from_=1):
    """How many film frames of the shot show the held last source frame (0 = the source outlasts the shot)."""
    avail = (n_frames - from_ + 1) / float(fps)
    t_end = time_at_source(lane, avail)
    return max(0, int(round((shot_dur - t_end) * fps))) if t_end < shot_dur else 0


def ramp_to(reveal_src, land_at, ease=0.25):
    """Lane that runs fast through the wait and is at exactly 1.0x when source moment `reveal_src` is on screen at
    clip time `land_at` (a wt() word), easing into 1x over the last `ease` s. None if the rate leaves 0.1..10."""
    ease = min(ease, land_at); flat = land_at - ease
    def integral(r):
        return r * flat + (ease if abs(r - 1) < 1e-9 else ease * (r - 1) / math.log(r))
    lo, hi = RMIN, RMAX
    if reveal_src < integral(lo) or reveal_src > integral(hi): return None
    for _ in range(60):
        m = (lo + hi) / 2
        if integral(m) < reveal_src: lo = m
        else: hi = m
    r = (lo + hi) / 2
    return [[0.0, r], [flat, r], [land_at, 1.0]] if flat > 0 else [[0.0, r], [land_at, 1.0]]


JS_SNIPPET = """// footage.js seqFrame(): accept play.rate as a number OR a lane [[t, rate], ...] in clip-local seconds
const rate = (sh.play && sh.play.rate) || 1, dt = Math.max(0, t - at);
let f = Array.isArray(rate) ? root.VFX.ramp.frameAt(rate, dt, c.fps, n, from) : from + Math.floor(dt * c.fps * rate + 1e-6);"""


# --------------------------------------------------------------------------------------------------------- selftest
def _synthetic_ui(w=1280, h=720):
    """A fictional 'Acme Console' panel: white page, grey rail, teal accent, red/green status chips, dark text."""
    im = Image.new('RGB', (w, h), '#FFFFFF'); d = ImageDraw.Draw(im)
    d.rectangle((0, 0, w, 64), fill='#0E7C86'); d.rectangle((0, 64, 240, h), fill='#F1F3F4')
    d.rectangle((300, 140, 520, 180), fill='#D93025'); d.rectangle((560, 140, 780, 180), fill='#1E8E3E')
    d.rectangle((300, 220, 1180, 236), fill='#1C1815'); d.rectangle((300, 260, 900, 272), fill='#5F6368')
    d.rectangle((300, 320, 1180, 640), fill='#E8F0FE', outline='#1A73E8', width=3)
    return im


SWATCHES = [[640, 32, None, 'accent'], [410, 160, None, 'status red'], [670, 160, None, 'status green'],
            [120, 400, None, 'rail'], [740, 228, None, 'ink'], [1000, 500, None, 'panel']]


def _synthetic_story(w=320, h=180):
    """A fictional harbour at dusk drawn with numbers only: a sky that warms toward the horizon, water, a near-neutral
    quay, a deep shadow, a white hull, a skin tone, a lamp and a red buoy. It locks the statistics of the house looks."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yy /= (h - 1); xx /= (w - 1)
    im = np.empty((h, w, 3), np.float32)
    im[..., 0] = 0.35 + 0.35 * yy; im[..., 1] = 0.45 + 0.30 * yy; im[..., 2] = 0.70 - 0.10 * yy
    water = yy > 0.55
    im[water] = np.stack([0.10 + 0.10 * xx, 0.16 + 0.12 * xx, 0.24 + 0.10 * xx], axis=-1)[water]
    quay = yy > 0.80
    im[quay] = np.stack([0.20 + 0.05 * xx, 0.19 + 0.05 * xx, 0.18 + 0.05 * xx], axis=-1)[quay]
    for x0, y0, x1, y1, rgb in ((0.08, 0.60, 0.20, 0.78, (0.03, 0.03, 0.04)), (0.30, 0.42, 0.52, 0.56, (0.93, 0.94, 0.95)),
                                (0.62, 0.62, 0.72, 0.80, (0.82, 0.62, 0.50)), (0.80, 0.30, 0.84, 0.36, (1.00, 0.86, 0.55)),
                                (0.88, 0.50, 0.96, 0.58, (0.75, 0.15, 0.12))):
        im[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = rgb
    return im


def look_stats(a):
    """[mean luma, luma deviation, warmth R - B, mean chroma] of a float picture, in 8-bit levels."""
    Y = a @ LUMA709
    return [float(Y.mean() * 255), float(Y.std() * 255), float((a[..., 0] - a[..., 2]).mean() * 255), float((a.max(axis=-1) - a.min(axis=-1)).mean() * 255)]


# The house recipes at their default strength on _synthetic_story(): change of mean luma (levels), ratio of the luma
# deviation, change of warmth R - B (levels), ratio of the mean chroma. A recipe file or a line of the maths that moves
# one of these has changed the look, and the selftest says so.
LOOK_FIXTURES = {
    'neutral-day':       (-1.53, 1.037, -2.99, 1.084),
    'overcast-clean':    (+2.72, 1.076, -10.03, 1.198),
    'tungsten-interior': (-0.66, 1.024, +6.45, 0.893),
    'control-room':      (-13.29, 0.953, -7.60, 1.104),
    'night-exterior':    (-13.38, 0.928, -3.83, 1.026),
    'dawn-warm':         (+3.53, 1.002, +8.73, 0.935),
}


def _legacy_apply(arr, a, broll=False):
    """apply_adjust() as 5.2.6 shipped it, for keys already validated. Kept only so that the selftest can prove that a
    grade written before v5.3 gives the same numbers."""
    c = arr.astype(np.float32) * np.float32(2.0 ** a.get('exposure', 0.0))
    if a.get('shadows') or a.get('highlights'):
        Y = c @ LUMA709
        c = c + (a.get('shadows', 0.0) * 0.35 * (1.0 - smoothstep(0.0, 0.65, Y)) + a.get('highlights', 0.0) * 0.35 * smoothstep(0.35, 1.0, Y))[..., None]
    bp, wp = a.get('blacks', 0.0) * 0.18, 1.0 - a.get('whites', 0.0) * 0.18
    if bp != 0.0 or wp != 1.0:
        c = (c - bp) / (wp - bp)
    T, tn = a.get('temperature', 0.0), a.get('tint', 0.0)
    if T or tn:
        c = c + np.array([0.08 * T + 0.04 * tn, -0.08 * tn, -(0.08 * T - 0.04 * tn)], np.float32)
    k = a.get('contrast', 0.0)
    if k:
        c = (c - 0.5) * (1.0 + k) + 0.5
    if broll:
        if a.get('vibrance'):
            Y = c @ LUMA709
            sat = c.max(axis=-1) - c.min(axis=-1)
            skin = smoothstep(0.02, 0.18, c[..., 0] - c[..., 1]) * smoothstep(0.0, 0.16, c[..., 1] - c[..., 2]) * smoothstep(0.18, 0.82, Y)
            w = a['vibrance'] * (1.0 - sat * 0.72) * (1.0 - 0.45 * skin)
            c = Y[..., None] + (c - Y[..., None]) * (1.0 + w)[..., None]
        if a.get('saturation'):
            Y = c @ LUMA709
            c = Y[..., None] + (c - Y[..., None]) * (1.0 + a['saturation'])
        if a.get('lut'):
            c = apply_lut(np.clip(c, 0, 1), parse_cube(a['lut']), a.get('lut_intensity', 1.0))
    return np.clip(c, 0.0, 1.0).astype(np.float32)


def _selftest_v53(tmp, check, png, src):
    """The b-roll kit: old grades unchanged, shoulder and split tone, look recipes, groups and keys, guard points, 65-point
    tables, bounds by source, the compare sheet with flags, scopes."""
    J = lambda p, doc: json.dump(doc, open(p, 'w', encoding='utf-8'))
    def refuses(fn, *words):
        try: fn()
        except (ValueError, RuntimeError) as e: return all(w in str(e) for w in words), str(e)
        return False, 'no error raised'
    story = _synthetic_story()
    set_project(None)
    # A. a grade written before v5.3 gives the same numbers, and the same clean vector
    cube33 = os.path.join(tmp, 'look.cube')                                 # baked by the 5.2.6 part of the selftest
    old = [({'blacks': 0.03, 'temperature': -0.05, 'tint': 0.02}, False), ({'exposure': -0.2, 'contrast': 0.1, 'shadows': 0.2, 'highlights': -0.3, 'whites': -0.05}, False),
           ({'exposure': 0.4, 'saturation': 0.3, 'vibrance': 0.5, 'contrast': -0.2}, True), ({'temperature': 0.6, 'lut': cube33, 'lut_intensity': 0.4}, True), ({}, False)]
    small_ui = np.ascontiguousarray(src[::4, ::4])                          # every fourth pixel of the console picture: the maths is per pixel
    same = all(np.array_equal(apply_adjust(a, g, b), _legacy_apply(a, validate_adjust(g, b), b)) for g, b in old for a in (small_ui, story))
    check('5.2.6 grades give the same numbers', same, '%d grades on two pictures, compared value for value' % len(old))
    check('5.2.6 grades validate to the same vector', all(validate_adjust(g, b) == {k: (str(v) if k == 'lut' else float(v)) for k, v in g.items()} for g, b in old))
    legacy_rows = [[float(v) for v in ln.split()[:3]] for ln in open(cube33, encoding='utf-8').read().splitlines()[4:]]      # the way 5.2.6 read a table
    extra = os.path.join(tmp, 'extra.cube')
    open(extra, 'w', newline='\n').write('LUT_3D_SIZE 2\n' + '\n'.join('%d %d %d 1.0' % (r, g, b) for b in (0, 1) for g in (0, 1) for r in (0, 1)) + '\n')
    check('a 5.2.6 table reads to the same numbers', np.array_equal(parse_cube(cube33)['table'], np.array(legacy_rows, np.float32).reshape(33, 33, 33, 3).transpose(2, 1, 0, 3))
          and parse_cube(extra)['table'][1, 0, 0].tolist() == [1.0, 0.0, 0.0], '33^3 values compared bit for bit; a fourth column on a row is passed over as before')
    # B. shoulder and split tone
    ramp = np.linspace(0, 1.5, 301, dtype=np.float32).reshape(1, -1, 1).repeat(3, axis=2)
    sh = _shoulder(ramp, 0.5)[0, :, 0]
    check('shoulder: knee, slope and landing', np.array_equal(sh[:160], ramp[0, :160, 0]) and abs(sh[250] - 1.0) < 1e-6 and (np.diff(sh) > 0).all() and abs((sh[161] - sh[160]) / 0.005 - 1.0) < 0.02,
          'unchanged to 0.80, 1.25 lands on %.4f, 1.00 becomes %.3f' % (sh[250], sh[200]))
    check('shoulder 0 and no key are the same', np.array_equal(apply_adjust(story, {'shoulder': 0.0}, True), apply_adjust(story, {}, True)))
    st = _clean_split({'pivot': 0.5, 'shadow_tint': [-0.02, 0.0, 0.03], 'highlight_tint': [0.03, 0.01, -0.03]})
    lo, hi = _split_tone(np.full((1, 1, 3), 0.2, np.float32), st)[0, 0], _split_tone(np.full((1, 1, 3), 0.8, np.float32), st)[0, 0]
    ends = np.abs(_split_tone(np.array([[[0, 0, 0], [1, 1, 1]]], np.float32), st) - np.array([[[0, 0, 0], [1, 1, 1]]], np.float32)).max()
    check('split tone: two offsets, luma kept', abs(float(lo @ LUMA709) - 0.2) < 1e-6 and abs(float(hi @ LUMA709) - 0.8) < 1e-6 and lo[2] > lo[0] and hi[0] > hi[2] and ends < 1e-6,
          'shadows %s, highlights %s, black and white untouched' % ([round(float(v), 3) for v in lo], [round(float(v), 3) for v in hi]))
    r1, r2, r3 = refuses(lambda: validate_adjust({'split_tone': {'shadow_tint': [0.11, 0, 0]}}, True), '0.10'), refuses(lambda: validate_adjust({'shoulder': -0.1}, True), 'shoulder'), \
        refuses(lambda: validate_adjust({'shoulder': 0.3}), 'PRODUCT')
    r4 = refuses(lambda: validate_adjust({'exposure': float('nan')}, True), 'exposure is not a number')
    check('refuses a tint over 0.10, a negative shoulder, a shoulder on product, a value that is not a number', r1[0] and r2[0] and r3[0] and r4[0], r1[1][:70])
    # C. look recipes
    looks = list_looks()
    check('six house recipes on file and valid', sorted(l['id'] for l in looks) == sorted(LOOK_FIXTURES) and not any(l.get('error') for l in looks),
          ', '.join('%s %.1f-%.1f' % (l['id'], l['strength']['min'], l['strength']['max']) for l in looks if not l.get('error')) or str(looks)[:200])
    s0, off = look_stats(story), []
    for lid, want in LOOK_FIXTURES.items():
        s = look_stats(apply_adjust(story, {'look': lid}, True))
        got = (s[0] - s0[0], s[1] / s0[1], s[2] - s0[2], s[3] / s0[3])
        if not (abs(got[0] - want[0]) <= 0.6 and abs(got[1] - want[1]) <= 0.02 and abs(got[2] - want[2]) <= 0.6 and abs(got[3] - want[3]) <= 0.02):
            off.append('%s (%+.2f, %.3f, %+.2f, %.3f)' % ((lid,) + got))
    check('look statistics are the locked ones', not off, '; '.join(off) or 'luma, deviation, warmth and chroma of six looks at default strength')
    full = story + (apply_adjust(story, load_look('dawn-warm')['adjust'], True) - story)
    half = apply_adjust(story, {'look': 'dawn-warm', 'strength': 0.5}, True)
    check('strength mixes the look with the picture', np.abs(half - (story + (full - story) * 0.5)).max() < 1e-6 and np.array_equal(half, apply_adjust(story, {'look': 'dawn-warm'}, True)),
          '0.5 is halfway; no strength = the recipe default')
    corr = apply_adjust(story, {'exposure': 0.2, 'look': 'dawn-warm', 'strength': 0.4}, True)
    base = apply_adjust(story, {'exposure': 0.2}, True)
    check('corrective keys first, then the look', np.abs(corr - (base + (apply_adjust(base, load_look('dawn-warm')['adjust'], True) - base) * 0.4)).max() < 1e-6)
    r1, r2, r3, r4 = refuses(lambda: validate_adjust({'look': 'dawn-warm', 'strength': 0.8}, True), 'band'), refuses(lambda: validate_adjust({'look': 'no-such-look'}, True), 'not on file'), \
        refuses(lambda: validate_adjust({'look': 'dawn-warm'}), 'PRODUCT'), refuses(lambda: validate_adjust({'strength': 0.5}, True), 'look')
    check('refuses a look over its band, unknown, on product, a strength alone', r1[0] and r2[0] and r3[0] and r4[0], r1[1][:80])
    r1, r2, r3 = refuses(lambda: validate_look({'id': 'x', 'intent': 'y', 'adjust': {'lut': 'a.cube'}, 'strength': {'default': .5, 'min': .3, 'max': .7}}, 'x.json'), 'x.json', 'lut'), \
        refuses(lambda: validate_look({'id': 'x', 'intent': 'y', 'adjust': {'contrast': .1}, 'strength': {'default': .2, 'min': .3, 'max': .7}}, 'x.json'), 'min <= default'), \
        refuses(lambda: validate_look({'id': 'x', 'adjust': {'contrast': .1}, 'strength': {'default': .5, 'min': .3, 'max': .7}}, 'x.json'), 'intent')
    check('a recipe with a table, a band out of order or no intent is refused', r1[0] and r2[0] and r3[0], r1[1][:80])
    # D. groups and keys, in a small project
    proj = os.path.join(tmp, 'project'); os.makedirs(os.path.join(proj, 'looks'), exist_ok=True)
    own = dict(json.load(open(os.path.join(os.path.dirname(HERE), 'looks', 'dawn-warm.json'), encoding='utf-8')), id='quay-dawn', intent='The quay at first light, for this film only.')
    J(os.path.join(proj, 'looks', 'quay-dawn.json'), own)
    groups = {'_note': 'one entry per camera', 'quay-cam': {'look': 'quay-dawn', 'strength': 0.5}, 'room-cam': {'exposure': -0.1, 'look': 'control-room', 'strength': 0.4},
              'console': {'blacks': 0.02, 'temperature': -0.04}}
    clips = [{'name': 'quay_a', 'kind': 'seq', 'broll': True, 'grade': {'group': 'quay-cam'}}, {'name': 'quay_b', 'kind': 'seq', 'broll': True, 'grade': {'group': 'quay-cam', 'guard': [[200, 120, 'hull']]}},
             {'name': 'room', 'kind': 'seq', 'broll': True, 'grade': {'group': 'room-cam'}}, {'name': 'crane', 'kind': 'seq', 'broll': True, 'grade': {'look': 'overcast-clean', 'strength': 0.6}},
             {'name': 'q', 'kind': 'still', 'grade': {'group': 'console'}}, {'name': 'plain', 'kind': 'still'}]
    J(os.path.join(proj, GROUPS_FILE), groups); J(os.path.join(proj, 'clips.json'), clips)
    set_project(proj)
    check('a clip joins a group; a project recipe is found', np.array_equal(apply_adjust(story, {'group': 'quay-cam'}, True), apply_adjust(story, {'look': 'quay-dawn', 'strength': 0.5}, True))
          and np.array_equal(apply_adjust(src, {'group': 'console'}), apply_adjust(src, groups['console'])), describe_grade({'group': 'room-cam'}, True))
    marked = lambda p, doc: open(p, 'wb').write(b'\xef\xbb\xbf' + json.dumps(doc, indent=1).replace('\n', '\r\n').encode('utf-8'))
    marked(os.path.join(proj, GROUPS_FILE), groups); marked(os.path.join(proj, 'looks', 'quay-dawn.json'), own)
    check('a groups file and a recipe saved with a byte-order mark and CRLF line ends are read',
          np.array_equal(apply_adjust(story, {'group': 'quay-cam'}, True), apply_adjust(story, {'look': 'quay-dawn', 'strength': 0.5}, True)))
    J(os.path.join(proj, GROUPS_FILE), groups); J(os.path.join(proj, 'looks', 'quay-dawn.json'), own)
    r = [refuses(lambda: validate_adjust({'group': 'nope'}, True), 'not defined', 'quay-cam'), refuses(lambda: validate_adjust({'group': 'quay-cam', 'exposure': 0.1}, True), 'not merged'),
         refuses(lambda: validate_adjust({'group': 'quay-cam'}), 'never joins a look group')]
    J(os.path.join(proj, GROUPS_FILE), dict(groups, nested={'group': 'quay-cam'}, pinned={'exposure': 0.1, 'guard': [[1, 1]]}))
    r += [refuses(lambda: validate_adjust({'group': 'nested'}, True), 'do not nest'), refuses(lambda: validate_adjust({'group': 'pinned'}, True), 'guard')]
    J(os.path.join(proj, GROUPS_FILE), groups)
    check('unknown id, merge, product in a look group, nesting, a guard in a group: refused', all(x[0] for x in r), '; '.join(x[1][:38] for x in r if not x[0]) or r[0][1][:80])
    keys = lambda: {x['name']: x['key'] for x in groups_report(proj)['clips']}
    k0 = keys()
    J(os.path.join(proj, GROUPS_FILE), dict(groups, **{'quay-cam': {'look': 'quay-dawn', 'strength': 0.6}}))
    k1 = keys()
    J(os.path.join(proj, 'looks', 'quay-dawn.json'), dict(own, adjust=dict(own['adjust'], contrast=0.09)))
    k2 = keys()
    changed = lambda a, b: sorted(n for n in a if a[n] != b[n])
    check('a group edit changes the key of its members only', changed(k0, k1) == ['quay_a', 'quay_b'] and changed(k1, k2) == ['quay_a', 'quay_b'] and k0['quay_a'] == k0['quay_b']
          and len(k0) == 5 and all(k0.values()), 'group edit: %s; recipe edit: %s; guard points do not enter the key' % (changed(k0, k1), changed(k1, k2)))
    J(os.path.join(proj, GROUPS_FILE), groups); J(os.path.join(proj, 'looks', 'quay-dawn.json'), own)
    rep0 = groups_report(proj)
    stamp_keys(proj)
    rep1 = groups_report(proj)
    J(os.path.join(proj, GROUPS_FILE), dict(groups, **{'room-cam': {'exposure': -0.15, 'look': 'control-room', 'strength': 0.4}}))
    rep2 = groups_report(proj)
    check('groups: members, the stamp, what to extract again', rep0['groups']['quay-cam']['members'] == ['quay_a', 'quay_b'] and all(c['state'] == 'not stamped' for c in rep0['clips'])
          and all(c['state'] == 'current' for c in rep1['clips']) and rep2['stale'] == ['room'] and not rep2['errors'], 'after an edit of room-cam: stale %s' % rep2['stale'])
    J(os.path.join(proj, GROUPS_FILE), groups)
    rec_mp4 = os.path.join(tmp, 'rec.mp4')                                  # the recording the 5.2.6 part of the selftest made
    J(os.path.join(proj, 'clips.json'), [dict(c, file=rec_mp4, t=0.3, crop=[300, 100, 480, 270]) for c in clips])
    pages = group_pages(proj, os.path.join(tmp, 'pages'))
    with Image.open(pages[0][1]) as pg: page_size = pg.size
    check('one page per group, every member as shot and graded', [(g, m) for g, _, m in pages] == [('quay-cam', ['quay_a', 'quay_b']), ('room-cam', ['room']), ('console', ['q'])]
          and page_size == (16 * 3 + 480 * 2, 16 + 2 * (270 + 32 + 16)), '%s, %dx%d' % (os.path.basename(pages[0][1]), page_size[0], page_size[1]))
    J(os.path.join(proj, 'clips.json'), clips)
    # E. guard points on a b-roll clip
    pic = to_image(story)
    held = apply_adjust_image(pic, {'look': 'neutral-day', 'guard': [[int(0.92 * 320), int(0.54 * 180), 'buoy']]}, broll=True)
    r1 = refuses(lambda: apply_adjust_image(pic, {'temperature': -1.0, 'tint': -0.6, 'guard': [[int(0.67 * 320), int(0.70 * 180), 'jacket']]}, broll=True), 'jacket', 'hue')
    check('guard: a held colour passes, a moved one is refused', held.size == pic.size and r1[0], r1[1][:96])
    r2, r3 = refuses(lambda: apply_adjust_image(pic, {'saturation': 0.05, 'guard': [[5000, 97, 'far']]}, broll=True), 'far', 'outside the 320x180 picture'), \
        refuses(lambda: apply_adjust_image(pic, {'saturation': 0.05, 'guard': [[-4, 10]]}, broll=True), 'outside')
    check('guard: a point outside the picture is refused', r2[0] and r3[0], r2[1][:96])
    # F. tables: 65 points, line ends, read-back, malformed files
    c65, ident, c17, c17b = os.path.join(tmp, 'look65.cube'), os.path.join(tmp, 'ident65.cube'), os.path.join(tmp, 'look17.cube'), os.path.join(tmp, 'look17b.cube')
    lookg = {'look': 'tungsten-interior', 'strength': 0.6}
    bake_cube(lookg, c65, size=65); bake_cube({}, ident, size=65); bake_cube(lookg, c17, size=17); bake_cube(lookg, c17b, size=17)
    L65 = parse_cube(c65)
    raw = open(c65, 'rb').read()
    d_id = np.abs(apply_lut(story, parse_cube(ident)) - story).max() * 255
    d_look = np.abs(apply_lut(story, L65) - apply_adjust(story, lookg, True)).max() * 255
    check('65-point identity and look agree with numpy', L65['size'] == 65 and d_id <= 1.0 and d_look <= 1.0, 'identity %.3f, look %.3f levels (limit 1)' % (d_id, d_look))
    check('six decimals, LF line ends, same bytes twice', b'\r' not in raw and re.match(rb'^-?\d\.\d{6} -?\d\.\d{6} -?\d\.\d{6}$', raw.split(b'\n')[4]) is not None
          and file_sha256(c17) == file_sha256(c17b) and b'\r' not in open(c17, 'rb').read(), '65 points: %d bytes; two bakes of a 17-point table: sha256 %s both' % (len(raw), file_sha256(c17)[:12]))
    r1, r2, r3 = refuses(lambda: bake_cube({}, os.path.join(tmp, 'x.cube'), size=66), '65'), refuses(lambda: bake_cube({'blur': 3}, os.path.join(tmp, 'x.cube')), 'pixel position'), \
        refuses(lambda: bake_cube({'saturation': 0.1, 'guard': [[1, 1]]}, os.path.join(tmp, 'x.cube')), 'guard')
    check('bake refuses 66 points, a blur, guard points', r1[0] and r2[0] and r3[0], r2[1][:80])
    def write_cube(path, n, rows=None, head=None):
        g = np.linspace(0, 1, n); b, gg, rr = np.meshgrid(g, g, g, indexing='ij')
        body = rows if rows is not None else ['%.6f %.6f %.6f' % (r_ ** 1.1, g_, b_ * 0.9) for r_, g_, b_ in np.stack([rr, gg, b], -1).reshape(-1, 3)]
        open(path, 'w', newline='\n').write((head or 'LUT_3D_SIZE %d\n' % n) + '\n'.join(body) + '\n')
    big, small, bad = os.path.join(tmp, 'big13.cube'), os.path.join(tmp, 'same9.cube'), os.path.join(tmp, 'bad.cube')
    write_cube(big, 13); write_cube(small, 9)
    lb = parse_cube(big, max_size=9)                                        # the same code path as a 67-point file read at the default 65
    d_rs = np.abs(apply_lut(story, lb) - apply_lut(story, parse_cube(small))).max() * 255
    write_cube(bad, 2, head='LUT_3D_SIZE 67\n', rows=['0 0 0']); r67 = refuses(lambda: parse_cube(bad), 'expected 300763 rows')
    check('a table over the limit is resampled, with a note', lb['size'] == 9 and 'resampled from 13 to 9' in lb.get('note', '') and d_rs <= 1.0 and 'note' not in L65 and r67[0],
          '%s: %.3f levels from the same curve written at 9 points; a 67-point header is read (up to 129), a 65-point table is taken as it is' % (lb.get('note'), d_rs))
    write_cube(bad, 2, rows=['0 0 0', '1 0 0', '0 1 0', '1 1 0', '0 0 1', 'nan 0 1', '0 1 1', '1 1 1']); r1 = refuses(lambda: parse_cube(bad), 'bad.cube:7', 'not finite')
    write_cube(bad, 2, rows=['0 0 0', '1 0 0', '0 1 0', '1 1', '0 0 1', '1 0 1', '0 1 1', '1 1 1']); r2 = refuses(lambda: parse_cube(bad), 'bad.cube:5', 'three numbers')
    write_cube(bad, 2, rows=['0 0 0', '1 0 0', '0 1 0']); r3 = refuses(lambda: parse_cube(bad), 'expected 8 rows', 'line 4')
    write_cube(bad, 2, head='LUT_3D_SIZE 200\n', rows=['0 0 0']); r4 = refuses(lambda: parse_cube(bad), 'bad.cube:1', '129')
    write_cube(bad, 2, head='LUT_1D_SIZE 2\n', rows=['0 0 0', '1 1 1']); r5 = refuses(lambda: parse_cube(bad), '1D')
    write_cube(bad, 2, head='LUT_3D_SIZE 2\nDOMAIN_MIN 0 0\n'); r6 = refuses(lambda: parse_cube(bad), 'bad.cube:2', 'DOMAIN_MIN needs 3 numbers')
    check('a malformed table names its line', all(x[0] for x in (r1, r2, r3, r4, r5, r6)), '; '.join(x[1][-44:] for x in (r1, r2, r3)))
    bom = os.path.join(tmp, 'bom.cube'); open(bom, 'wb').write(b'\xef\xbb\xbf' + open(c17, 'rb').read().replace(b'\n', b'\r\n'))
    check('a table saved with a byte-order mark and CRLF line ends reads the same', np.array_equal(parse_cube(bom)['table'], parse_cube(c17)['table']))
    ff = os.path.join(tmp, 'ff65.png'); story_png = os.path.join(tmp, 'story.png'); to_image(story).save(story_png)
    rr = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', story_png, '-vf', lut_filter(c65), ff], capture_output=True, text=True)
    if rr.returncode == 0:
        d_ff = np.abs(to_float(Image.open(ff)) - apply_lut(to_float(Image.open(story_png)), L65)).max() * 255
        check('ffmpeg lut3d reads the 65-point table', d_ff <= 1.5, 'max |diff| %.2f levels from the numpy lookup' % d_ff)
    else: check('ffmpeg lut3d reads the 65-point table', False, rr.stderr[-120:])
    strong = os.path.join(tmp, "quay o'clock", 'strong.cube'); os.makedirs(os.path.dirname(strong), exist_ok=True)     # an apostrophe in a folder name
    bake_cube({'temperature': 0.8, 'saturation': 0.5, 'exposure': 0.3}, strong, size=9)
    rr = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', story_png, '-vf', lut_filter(strong, 0.4), ff], capture_output=True, text=True)
    if rr.returncode == 0:
        got, was, Ls = to_float(Image.open(ff)), to_float(Image.open(story_png)), parse_cube(strong)
        d04, d06 = [np.abs(got - apply_lut(was, Ls, i)).max() * 255 for i in (0.4, 0.6)]
        check('the lut3d fragment at 0.4 is 40 % of the table', d04 <= 2.0 and d06 > 6.0, '%.2f levels from the numpy lookup at 0.4 (%.1f from it at 0.6); the path holds an apostrophe' % (d04, d06))
    else: check('the lut3d fragment at 0.4 is 40 % of the table', False, rr.stderr[-120:])
    r1 = refuses(lambda: ffmpeg_filter({'look': 'dawn-warm'}, broll=True), 'bake a table')
    check('a look is a table, not a lutrgb fragment', r1[0] and 'lutrgb' in ffmpeg_filter({'exposure': 0.1, 'saturation': 0.2}, broll=True), r1[1][:80])
    # G. bounds by what the ledger says the clip is
    B = lambda g, s: check_bounds(g, s)
    prod = [B({'look': 'dawn-warm'}, 'product')[0], B({'saturation': 0.1}, 'product')[0], B({'temperature': 0.3}, 'product')[0], B({'blacks': 0.03, 'temperature': -0.05}, 'product')[0]]
    check('bounds, product: corrective keys inside the limits', all(prod[:3]) and not prod[3] and 'never recoloured' in prod[0][0], prod[0][0][:96])
    ppl_bad = [B(g, 'people')[0] for g in ({'exposure': 0.2}, {'temperature': -0.12}, {'saturation': 0.08}, {'look': 'dawn-warm', 'strength': 0.7}, {'lut': cube33}, {'vibrance': 0.2},
                                          {'split_tone': {'shadow_tint': [0, 0, 0.02]}})]
    ppl_ok = [B(g, 'people')[0] for g in ({'exposure': 0.15, 'temperature': 0.1, 'saturation': -0.05, 'contrast': 0.3}, {'look': 'dawn-warm', 'strength': 0.6}, {'group': 'quay-cam'},
                                         {'lut': cube33, 'lut_intensity': 0.5}, {'shoulder': 0.4, 'blacks': 0.05})]
    check('bounds, people: small corrections, a look to 0.6', all(ppl_bad) and not any(ppl_ok), '; '.join(p[0] for p in ppl_bad[:4])[:110])
    st_ok, st_note, st_bad = B({'look': 'dawn-warm', 'strength': 0.7, 'vibrance': 0.3}, 'story'), B({'look': 'dawn-warm', 'strength': 0.2}, 'story'), B({'look': 'dawn-warm', 'strength': 0.75}, 'story')
    check('bounds, story: a look to the top of its band', st_ok == ([], []) and not st_note[0] and 'under its band' in st_note[1][0] and 'band' in st_bad[0][0], st_note[1][0][:90])
    set_project(None)
    # H. the compare sheet with looks and flags, and the scopes
    grades = {'%s %.2f' % (l['id'], l['strength']['default']): {'look': l['id']} for l in list_looks()}
    size, n = compare_sheet(story_png, grades, os.path.join(tmp, 'looks.png'), flags=True)
    plain, _ = compare_sheet(story_png, grades, os.path.join(tmp, 'looks_plain.png'))
    check('compare sheet: seven cells, a flags line', n == 7 and size[1] - plain[1] == 2 * 20 and size[0] == plain[0], '%sx%s' % size)
    fl = np.full((100, 100, 3), 0.5, np.float32); fl[:10] = 1.0; fl[10:15] = 0.0; fl[50:, :, 0] += 0.04; fl[50:, :, 2] -= 0.04
    f1 = scope_flags(fl)
    sk = np.full((100, 100, 3), 0.35, np.float32); sk[20:60, 20:80] = (0.82, 0.62, 0.50)
    f2 = scope_flags(sk)
    y = 0.299 * 0.82 + 0.587 * 0.62 + 0.114 * 0.50
    want = math.degrees(math.atan2((0.82 - y) / 1.402, (0.50 - y) / 1.772)) % 360
    check('flags: clipped share, cast, skin angle', abs(f1['clipped_high'] - 0.10) < 1e-3 and abs(f1['clipped_low'] - 0.05) < 1e-3 and abs(f1['cast']['warm'] - 0.08 * 255 * 50 / 85) < 0.6
          and f1['skin'] is None and f2['skin'] and abs(f2['skin']['angle'] - want) < 0.5 and abs(f2['skin']['share'] - 0.24) < 0.01, flags_text(f1) + ' | ' + flags_text(f2))
    try:
        sp, sf = scopes(story_png, os.path.join(tmp, 'scopes.png'))
        with Image.open(sp) as im: check('scopes: four scopes and the flags in one image', im.size == (768, 24 + 512 + 30) and sf == scope_flags(to_float(Image.open(story_png))), '%dx%d; %s' % (im.size + (flags_text(sf),)))
    except RuntimeError as e: check('scopes: four scopes and the flags in one image', False, str(e)[:120])
    # I. the command line of the new commands (the group is edited first, so that two clips wait for a new extraction)
    import contextlib, io
    J(os.path.join(proj, GROUPS_FILE), dict(groups, **{'quay-cam': {'look': 'quay-dawn', 'strength': 0.6}}))
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
        rc = [main(['looks']), main(['groups', '--project', proj]), main(['groups', '--project', proj, '--stamp']), main(['groups', '--project', proj]),
              main(['bake-lut', '--look', 'night-exterior', '--strength', '0.4', os.path.join(tmp, 'night.cube')]), main(['bake-lut', '--look', 'no-such-look', os.path.join(tmp, 'x.cube')]),
              main(['compare', story_png, '--looks', 'dawn-warm,control-room', os.path.join(tmp, 'two.png'), '--flags'])]
        J(os.path.join(proj, 'clips.json'), clips + [{'name': 'lost', 'kind': 'seq', 'broll': True, 'grade': {'group': 'nowhere'}}])
        rc += [main(['groups', '--project', proj, '--stamp']), main(['groups', '--project', os.path.join(tmp, 'no such folder')])]
        J(os.path.join(proj, 'clips.json'), clips)
    said = buf.getvalue()
    set_project(None)
    check('commands: looks, groups, bake-lut, compare --looks', rc == [0, 1, 0, 0, 0, 2, 0, 1, 2] and 'dawn-warm' in said and 'extract again' in said and parse_cube(os.path.join(tmp, 'night.cube'))['size'] == 33
          and "error: lost: grade group 'nowhere'" in said and 'is not a folder' in said, 'exit codes %s; a stamp with a grade that does not resolve exits 1, a --project that is no folder 2' % rc)


def selftest(tmp=None):
    import gc, tempfile
    own = tmp is None                                       # a folder of our own is removed when the run ends
    tmp = tmp or tempfile.mkdtemp(prefix='grade_selftest_'); os.makedirs(tmp, exist_ok=True)
    ok = True
    def check(name, cond, detail=''):
        nonlocal ok; ok = ok and bool(cond); print('  %-34s %s  %s' % (name, 'PASS' if cond else 'FAIL', detail))
    ui = _synthetic_ui(); src = to_float(ui); png = os.path.join(tmp, 'ui.png'); ui.save(png)
    # 1 adjust maths + swatch guard
    g1 = {'blacks': 0.03, 'temperature': -0.05, 'tint': 0.02}          # a white-panel UI: levels + cast, never + exposure
    out = apply_adjust_image(ui, g1, swatches=SWATCHES)
    rep = swatch_report(src, to_float(out), SWATCHES)
    check('adjust keeps UI colour truth', max(r['de76'] for r in rep) <= DE_PRODUCT and max(abs(r['hue_shift']) for r in rep) <= 6,
          'worst dE76 %.2f hue %+.2f deg sat %+.1f%%' % (max(r['de76'] for r in rep), max((r['hue_shift'] for r in rep), key=abs), max((r['sat_change'] for r in rep), key=abs)))
    try: apply_adjust_image(ui, {'exposure': 0.1}, swatches=SWATCHES); check('guard: +0.1 EV clips a light panel', False)
    except ValueError as e: check('guard: +0.1 EV clips a light panel', 'panel' in str(e), str(e)[:72])
    mid = np.full((4, 4, 3), 0.5, np.float32)
    check('exposure gain 2^x', abs(apply_adjust(mid, {'exposure': 0.3})[0, 0, 0] - 0.5 * 2 ** 0.3) < 1e-6)
    check('temperature +0.1 -> R +0.008 B -0.008', np.allclose(apply_adjust(mid, {'temperature': 0.1})[0, 0], [0.508, 0.5, 0.492], atol=1e-6))
    check('levels bp/wp', abs(apply_adjust(np.full((1, 1, 3), 0.18 * 0.5, np.float32), {'blacks': 0.5})[0, 0, 0]) < 1e-6)
    for bad, why in (({'saturation': 0.3}, 'saturation on product'), ({'temperature': 0.3}, 'temperature beyond +-0.15'), ({'lut': 'x.cube'}, 'LUT on product'), ({'exposure': 0.5}, 'exposure beyond +-0.3')):
        try: validate_adjust(bad); check('refuses ' + why, False)
        except ValueError as e: check('refuses ' + why, True, str(e)[:60])
    check('b-roll allows saturation', validate_adjust({'saturation': 0.3}, broll=True) == {'saturation': 0.3})
    try: apply_adjust_image(ui, {'temperature': 0.15, 'tint': 0.15, 'exposure': 0.3}, swatches=SWATCHES, de_max=2.0); check('swatch guard raises on a big move', False)
    except ValueError as e: check('swatch guard raises on a big move', 'UI colour truth' in str(e), str(e)[:70])
    # 2 ffmpeg fragment == numpy (no shadows/highlights)
    g2 = {'exposure': -0.2, 'contrast': 0.1, 'blacks': 0.05, 'whites': -0.05, 'temperature': 0.1, 'tint': -0.08}
    ff = os.path.join(tmp, 'ff.png')
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', png, '-vf', ffmpeg_filter(g2), ff], capture_output=True, text=True)
    if r.returncode == 0:
        diff = np.abs(to_float(Image.open(ff)) - apply_adjust(src, g2)).max() * 255
        check('ffmpeg lutrgb fragment == numpy', diff <= 2.0, 'max |diff| %.2f levels' % diff)
    else: check('ffmpeg lutrgb fragment == numpy', False, r.stderr[-120:])
    # 3 probe on a 1 s synthetic recording
    mp4 = os.path.join(tmp, 'rec.mp4')
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-loop', '1', '-i', png, '-t', '1', '-r', '30', '-vf', 'scale=1920:1080', '-pix_fmt', 'yuv420p', mp4], check=True)
    pr = probe(mp4)
    y_expect = 16 + 219 * float((src @ np.array([0.299, 0.587, 0.114], np.float32)).mean())
    check('probe YAVG matches the frame', abs(pr['measured']['YAVG'] - y_expect) <= 4, 'YAVG %.1f expected %.1f, %d frames' % (pr['measured']['YAVG'], y_expect, pr['measured']['frames']))
    check('probe reports highlight risk, no whites fix', pr['measured']['highlight_clip_risk'] > 0 and pr['suggest']['whites'] == 0.0, '; '.join(pr['notes'])[:90])
    dark = {'YAVG': 50, 'YLOW': 10, 'YHIGH': 120, 'YMIN': 0, 'YMAX': 200, 'UAVG': 120, 'VAVG': 140, 'SATAVG': 20, 'shadow_clip_risk': 1.0, 'highlight_clip_risk': 0.0}
    s, _ = suggest(dark, ui=False)
    check('suggest: dark warm clip', abs(s['exposure'] - min(2, (0.32 - 50 / 255) * 1.2)) < 1e-3 and s['blacks'] == 0.08 and s['temperature'] < 0, json.dumps(s))
    mm = match(pr['measured'], dict(pr['measured'], YAVG=pr['measured']['YAVG'] * 0.9))
    check('match: 10% darker clip -> +exposure', 0.1 < mm['exposure'] <= 0.3, json.dumps(mm['exposure']))
    # 4 LUT round trip
    cube = os.path.join(tmp, 'look.cube'); bake_cube({'temperature': 0.3, 'saturation': 0.2, 'contrast': 0.1}, cube, size=33)
    lut = parse_cube(cube)
    diff = np.abs(apply_lut(src, lut) - apply_adjust(src, {'temperature': 0.3, 'saturation': 0.2, 'contrast': 0.1}, broll=True)).max() * 255
    check('bake -> parse -> trilinear == numpy', lut['size'] == 33 and diff <= 3.0, 'max |diff| %.2f levels (33^3)' % diff)
    ident = os.path.join(tmp, 'ident.cube'); bake_cube({}, ident, size=9)
    check('identity LUT is identity', np.abs(apply_lut(src, parse_cube(ident)) - src).max() * 255 < 0.6)
    check('lut3d fragment at 0.4', 'blend=all_mode=normal:all_opacity=0.400' in lut_filter(cube, 0.4))
    # 5 compare sheet
    size, n = compare_sheet(png, {'A levels': g1, 'B warm': {'temperature': 0.1}, 'look 40%': {'lut': cube, 'lut_intensity': 0.4, 'broll': True}}, os.path.join(tmp, 'sheet.png'))
    check('compare sheet 4 cells', n == 4 and size[0] == 16 + 4 * (560 + 16), '%sx%s' % size)
    # 6 ramp maths
    lane = [[0, 0.5], [1, 2]]
    check('log lane: 0.5->2 passes 1 at midpoint', abs(rate_at(lane, 0.5) - 1.0) < 1e-9)
    check('integral of the log lane', abs(source_time(lane, 1.0) - 1.5 / math.log(4)) < 2e-4, '%.5f vs %.5f' % (source_time(lane, 1.0), 1.5 / math.log(4)))
    check('inverse round trip', abs(time_at_source(lane, source_time(lane, 0.73)) - 0.73) < 1e-6)
    r2 = ramp_to(6.0, 3.0)
    check('rampTo lands the reveal at 1x', r2 is not None and abs(source_time(r2, 3.0) - 6.0) < 1e-3 and abs(rate_at(r2, 3.0) - 1.0) < 1e-9, json.dumps([[round(a, 3), round(b, 3)] for a, b in [(p[0], p[1]) for p in r2]]) if r2 else 'None')
    check('rampTo refuses impossible', ramp_to(100.0, 1.0) is None)
    check('frame hold on the last frame', frame_at([[0, 3], [2, 1]], 10.0, 30, 90) == 90 and hold_frames([[0, 3]], 4.0, 30, 90) == 90,
          '3 s source at 3x inside a 4 s shot -> %d held frames' % hold_frames([[0, 3]], 4.0, 30, 90))
    check('rate clamp 0.1..10', rate_at([[0, 50]], 0) == 10.0)
    # 7 the b-roll kit of v5.3
    try:
        _selftest_v53(tmp, check, png, src)
    finally:
        set_project(None)
    if own:
        gc.collect(); shutil.rmtree(tmp, ignore_errors=True)
    print('\n%s  (%s)' % ('SELFTEST PASS' if ok else 'SELFTEST FAIL', 'temporary folder removed' if own else tmp))
    return ok


# -------------------------------------------------------------------------------------------------------------- CLI
def _arg(args, flag, default=None, cast=str):
    if flag in args:
        i = args.index(flag); v = args[i + 1]; del args[i:i + 2]; return cast(v)
    return default


def main(argv):
    args = list(argv)
    if not args or args[0] in ('-h', '--help'):
        print(__doc__); return 0
    if args[0] == '--selftest':
        return 0 if selftest(args[1] if len(args) > 1 else None) else 1
    cmd = args.pop(0)
    proj = _arg(args, '--project')                          # v5.3: where grade_groups.json and looks/ are read from
    if proj and not os.path.isdir(proj):
        print('grade.py %s: --project %s is not a folder' % (cmd, proj), file=sys.stderr); return 2
    if proj:
        set_project(proj)
    if cmd in ('looks', 'groups', 'scopes') or (cmd == 'compare' and ('--looks' in args or '--groups' in args)) or (cmd == 'bake-lut' and '--look' in args):
        try:
            return _main_v53(cmd, args, proj)
        except (ValueError, RuntimeError, OSError, IndexError) as e:
            print('grade.py %s: %s' % (cmd, e if not isinstance(e, IndexError) else 'an argument is missing (see `python tools/grade.py --help`)'), file=sys.stderr)
            return 2
    if cmd == 'probe':
        frames = _arg(args, '--frames', SAMPLE_FRAMES, int); broll = '--broll' in args; args = [a for a in args if a != '--broll']
        write = _arg(args, '--write'); other = _arg(args, '--match')
        path = args.pop(0); t0 = float(args.pop(0)) if args else None; t1 = float(args.pop(0)) if args else None
        res = probe(path, t0, t1, frames, ui=not broll)
        if other:
            o = json.load(open(other, encoding='utf-8')); o = o.get('measured', o)
            res['match'] = match(o, res['measured'], ui=not broll)
        if write:
            meta = json.load(open(write, encoding='utf-8')) if os.path.exists(write) else {}
            meta['measured'] = res['measured']; meta['grade_suggest'] = res['suggest']; json.dump(meta, open(write, 'w'), indent=1)
        print(json.dumps(res, indent=1)); return 0
    if cmd == 'apply':
        adj = json.loads(_arg(args, '--adjust', '{}')); broll = '--broll' in args; args = [a for a in args if a != '--broll']
        sw = _arg(args, '--swatches'); src, dst = args[0], args[1]
        swl = json.load(open(sw, encoding='utf-8')) if sw else None
        im = Image.open(src).convert('RGB')
        if swl is None and not broll:
            swl = auto_swatches(to_float(im)); print('auto swatches:', json.dumps(swl))
        out = apply_adjust_image(im, adj, broll=broll, swatches=swl)
        out.save(dst, quality=94)
        if swl and not broll: print(json.dumps(swatch_report(to_float(im), to_float(out), swl), indent=1))
        print('wrote', dst); return 0
    if cmd == 'filter':
        adj = json.loads(_arg(args, '--adjust', '{}')); print(ffmpeg_filter(adj, broll='--broll' in args)); return 0
    if cmd == 'compare':
        crop = _arg(args, '--crop'); cell = _arg(args, '--cell', 560, int); native = '--native' in args; args = [a for a in args if a != '--native']
        frame, gj, out = args[0], args[1], args[2]
        size, n = compare_sheet(frame, json.load(open(gj, encoding='utf-8')), out, crop=[int(v) for v in crop.split(',')] if crop else None, cell_w=cell, native=native)
        print('wrote %s  %dx%d  %d cells' % (out, size[0], size[1], n)); return 0
    if cmd == 'lut':
        inten = _arg(args, '--intensity', 1.0, float); ap = _arg(args, '--apply')
        cube = args[0]; lut = parse_cube(cube)
        print('LUT %s size %d title %r' % (cube, lut['size'], lut['title'])); print(lut_filter(cube, inten))
        if ap:
            dst = args[1]; im = Image.open(ap).convert('RGB'); to_image(apply_lut(to_float(im), lut, inten)).save(dst); print('wrote', dst, '(b-roll only)')
        return 0
    if cmd == 'bake-lut':
        size = _arg(args, '--size', 33, int); adj = json.load(open(args[0], encoding='utf-8')); print('wrote', bake_cube(adj, args[1], size)); return 0
    if cmd == 'ramp':
        fps = _arg(args, '--fps', 30, int); n = _arg(args, '--frames', 0, int); dur = _arg(args, '--dur', None, float)
        lane = json.loads(args[0]); dur = dur if dur is not None else (time_at_source(lane, n / fps) if n else max(p[0] for p in lane))
        rows = []
        for k in range(int(round(dur * fps)) + 1):
            dt = k / fps; rows.append({'film_frame': k, 'dt': round(dt, 3), 'rate': round(rate_at(lane, dt), 3), 'src_s': round(source_time(lane, dt), 3),
                                       'src_frame': frame_at(lane, dt, fps, n) if n else None})
        print(json.dumps({'lane': lane, 'hold_frames': hold_frames(lane, dur, fps, n) if n else None, 'rows': rows}, indent=1)); return 0
    print('unknown command', cmd); print(__doc__); return 2


def _main_v53(cmd, args, proj):
    """looks | groups | scopes | compare --looks | compare --groups | bake-lut --look. Errors are raised to main()."""
    if cmd == 'looks':
        rows = list_looks()
        if '--json' in args:
            print(json.dumps(rows, indent=1)); return 1 if any(r.get('error') for r in rows) else 0
        for r in rows:
            if r.get('error'):
                print('%-18s NOT VALID  %s' % (r['id'], r['error'])); continue
            b = r['strength']
            print('%-18s strength %.2f (%.2f to %.2f)  %s' % (r['id'], b['default'], b['min'], b['max'], r['intent']))
            print('%-18s use for: %s; never for: %s' % ('', ', '.join(r['use_for']) or '-', ', '.join(r['never_for']) or '-'))
        print('%d recipe%s in %s' % (len(rows), '' if len(rows) == 1 else 's', ', '.join(look_dirs()) or 'no looks/ folder'))
        return 1 if any(r.get('error') for r in rows) else 0
    if cmd == 'groups':
        if '--stamp' in args:
            p, doc = stamp_keys(proj)
            print('stamped the grade key of %d clip%s -> %s' % (len(doc), '' if len(doc) == 1 else 's', p))
            errors = groups_report(proj)['errors']          # a grade that does not resolve has no key: said, and exit 1
            for e in errors:
                print('error: ' + e)
            return 1 if errors else 0
        rep = groups_report(proj)
        if '--json' in args:
            print(json.dumps(rep, indent=1))
        else:
            for gid, row in rep['groups'].items():
                print('group %-16s %s  members: %s' % (gid, row['error'] or row['grade'], ', '.join(row['members']) or 'none'))
            for c in rep['clips']:
                print('  %-14s %-8s %-18s %s  %s' % (c['name'], 'b-roll' if c['broll'] else 'product', ('group ' + c['group']) if c['group'] else 'own grade', c['key'] or '-', c['error'] or c['state']))
            if rep['stale']:
                print('graded differently since the last extraction, extract again: python extract_clips.py ' + ' '.join(rep['stale']))
            elif rep['clips'] and all(c['state'] == 'not stamped' for c in rep['clips']):
                print('no key on record yet: run `python tools/grade.py groups --stamp` after extract_clips.py')
            for e in rep['errors']:
                print('error: ' + e)
            if not rep['clips'] and not rep['groups']:
                print('no graded clip and no %s in %s' % (GROUPS_FILE, rep['project']))
        return 1 if rep['stale'] or rep['errors'] else 0
    if cmd == 'scopes':
        t = _arg(args, '--t', None, float); as_json = '--json' in args; args = [a for a in args if a != '--json']
        out, flags = scopes(args[0], args[1] if len(args) > 1 else os.path.splitext(args[0])[0] + '_scopes.png', t)
        print(json.dumps(dict(flags, out=out), indent=1) if as_json else 'wrote %s\n%s' % (out, flags_text(flags))); return 0
    if cmd == 'compare' and '--groups' in args:
        args.remove('--groups')
        pages = group_pages(proj, _arg(args, '--out'))
        for gid, p, members in pages:
            print('wrote %s  group %s: %s' % (p, gid, ', '.join(members)))
        if not pages:
            print('no grade group with a member clip to show')
        return 0
    if cmd == 'compare':
        ids = _arg(args, '--looks'); strength = _arg(args, '--strength', None, float); crop = _arg(args, '--crop'); cell = _arg(args, '--cell', 560, int)
        flags = '--flags' in args; native = '--native' in args; args = [a for a in args if a not in ('--flags', '--native')]
        frame, out = args[0], args[1]
        recs = [load_look(i.strip()) for i in ids.split(',') if i.strip()] if ids != 'all' else [r for r in list_looks() if not r.get('error')]
        grades = {}
        for r in recs:
            s = strength if strength is not None else r['strength']['default']
            grades['%s %.2f' % (r['id'], s)] = {'look': r['id'], 'strength': s}
        size, n = compare_sheet(frame, grades, out, crop=[int(v) for v in crop.split(',')] if crop else None, cell_w=cell, native=native, flags=flags)
        print('wrote %s  %dx%d  %d cells' % (out, size[0], size[1], n)); return 0
    if cmd == 'bake-lut':
        size = _arg(args, '--size', 33, int); look = _arg(args, '--look'); strength = _arg(args, '--strength', None, float)
        adj = {'look': look}
        if strength is not None:
            adj['strength'] = strength
        out = bake_cube(adj, args[0], size, title='FDE Demo Builder look %s' % look)
        print('wrote %s  %d points a side, checked at every lattice point  sha256 %s' % (out, size, file_sha256(out))); return 0
    return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
