# -*- coding: utf-8 -*-
"""highlight_gate.py - a marker sits on the product's own text, an outline cuts none of it, and a figure the narration
speaks can be read on the delivered frame.  (qa_film.py plug-in)

Both rows run when film.json carries "product_camera" (either value); `claim legible` also runs when qa.json has a
"claim_legible" block. Otherwise they pass with 'not configured - skipped'. Text is read with the leak gate's engine
(gates/leak_gate.py pick_backend, the fast engine first); without an engine a row passes with `warn:`.

Gates (GATE_NAMES):
  highlight fit   reads out/camera_report.json -> highlights (written by `node scenes/lib/camera.js --curves` under a
                  camera policy) and the clip's own picture (broll/<clip>/f_001.jpg, f_NNN.jpg of a seq, page.jpg):
                    mark   at least 70 % of its width lies on one text line; it covers at least 0.8 of the height of
                           the glyphs under it; it is no taller than 1.4 line boxes. One text line is what the eye
                           reads as one: the cells of a table row, or the halves of a line the engine split, count
                           together when the marker runs over them from end to end (the space between two boxes
                           counts when both lie wholly under the marker, or when it is at most 3 line heights wide).
                    box    its outline cuts no text line: no edge runs through the glyphs of a line
                    any    no more than two highlights at once, none that a guard window leaves no time to show, none
                           with no cue, no rect or an id used twice, none whose `until` word is spoken before it
                           starts (the camera lint's findings)
                  A marker on a dark surface (median luma under 96) is a `warn:`: a multiply marker does not show
                  there; use kind 'line'. A highlight whose cue is spoken while no shot shows its clip is drawn
                  nowhere; it is listed as a `warn:`.
  claim legible   for every claims.json claim: the delivered frame 0.4 s after the claim's figure is spoken and at the
                  middle of that narration phase (footage shots only) is read, the claim's figure or words are found
                  on it, and its type size is measured. Under the floor (2.6 % of the short side, 28 px at 1080p) the
                  row passes with `warn:` and the remedies the camera policy allows; it fails only when qa.json asks.
                  Report: out/qa/claim_legible.json (claim, time, px at 1080p, px on a 360 px wide phone view).

How sizes are measured (the same on every engine): an engine only says where a line is. The glyph run is then read
from the pixels (the rows of ink around the line), and the type size is that ink height divided by the share of the
type size those letters occupy (0.73 for capitals, digits and ascenders, 0.52 for x-height letters, plus 0.21 for
descenders, 0.14 for a comma). The line box is 1.2 type sizes. The two engines box the same 16 px line at 16-17 px
and at 19-20 px; the pixels give 15-16 px with both, so a verdict does not depend on the engine.
A rule between two cells of a grid row (a column of ink from the top to the bottom of the rows read: the line's box
and 0.45 of its height above and below) is not a glyph and is left out, so a marker over several cells is judged
on the type alone. A rule that stops within that distance of the text (the first or the last row of a grid, a
tab bar no taller than its rules) can still be read as ink: mark such a row one cell at a time.

What a claim's figure is: "shown" on the claim (a string or a list, the text as the screen writes it) when present;
else every number in the phrase (digits, or number words such as "forty-one" -> 41); else the phrase itself. A
figure that is spoken rounded ("nearly forty-one thousand" for 40,862) needs "shown": "40,862" to be measured.
"shown" is text in quotes. A number typed without them is read as its digits (3 and 3.0 as "3", 2.50 as "2.5"), so
a figure whose writing matters must be quoted; true, false, null or an object is no "shown" at all.
A figure can be written in several places on a frame: the readings that count are the one a highlight points at and
those with another word of the claim in their line or in the line next to them, and the largest of them is the size
the claim can be read at (so a figure restated in a label or a tile counts). With neither, the largest reading on the
frame counts.

qa.json (optional):
  "highlight_fit": {"min_on_line": 0.70, "cover": 0.8, "h_max": 1.4, "line_box_em": 1.2, "box_ink": 0.10, "dark_luma": 96}
  "claim_legible": {"floor_pct": 2.6, "fail": false, "lead": 0.4, "max_frames": 24}

    python gates/highlight_gate.py --selftest
    python gates/highlight_gate.py <project> [film]           exit 0 pass, 1 a row failed, 2 usage
    python gates/highlight_gate.py --find <clip> "<words>" [--n 1] [--frame 1] [--box] [--project DIR]
        prints the rect of those words on the clip's own picture, in the coordinates window.HL uses (source px on a
        still or seq, doc px on a page), sized the way `highlight fit` expects: {"kind", "r", ...}; exit 1 not found
        --box: an outline with a margin of max(6 px, 0.4 type sizes); where a word or a line stands closer than
        that, the margin ends half-way to it, so the rect is one the row passes. "warn" in the output says when
        the text stands too close for any outline (use a marker there)
"""
import bisect
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import numpy as np
    from PIL import Image
except ImportError:                                       # the gates pass with a note without them (run())
    np = Image = None

HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)

GATE_NAMES = ['highlight fit', 'claim legible']
FIT = {'min_on_line': 0.70, 'cover': 0.8, 'h_max': 1.4, 'line_box_em': 1.2, 'box_ink': 0.10, 'dark_luma': 96}
LEGIBLE = {'floor_pct': 2.6, 'fail': False, 'lead': 0.4, 'max_frames': 24, 'phone_w': 360}
SCHEDULE_RULES = ('highlights stacked', 'highlight dropped', 'highlight invalid', 'highlight reversed')      # the rule names lib/camera.js CAM.lint writes
SKIP = 'not configured - skipped (film.json has no product_camera)'
INK_DELTA = 40                                            # grey levels from the local background that count as ink
EM = {'tall': 0.73, 'x': 0.52, 'deep': 0.21, 'dip': 0.14, 'full': 0.92}
TALL, DEEP, DIP = set('bdfhklt' 'ij' '!?%&#$/\\()[]{}|@'), set('gjpqy()[]{}|@_'), set(',;')
CONFUSE = {'l': '[l1I|]', '1': '[1lI|]', 'i': '[iI1l|]', 'o': '[oO0]', '0': '[0oO]', 's': '[sS5]', '5': '[5sS]', 'b': '[bB8]', '8': '[8B]'}
UNITS = dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen'.split(), range(20)))
TENS = dict(zip('twenty thirty forty fifty sixty seventy eighty ninety'.split(), range(20, 100, 10)))
SCALES = {'hundred': 100, 'thousand': 1000, 'million': 1000000, 'billion': 1000000000}
FILLER = set('nearly about around almost more than less with from that this they were have been their there which into over under just only each every also'.split())


# ---------------------------------------------------------------- reading sizes from the pixels
def has_tall(text):
    """True when the run holds a glyph that reaches capital height (a capital, a digit, an ascender, the dot of an i)."""
    return any(c in TALL or c.isdigit() or (c.isalpha() and c.isupper()) for c in str(text))


def glyph_ratio(text):
    """The ink height of a run of text as a share of its type size, from the letters it contains."""
    chars = [c for c in str(text) if not c.isspace()]
    if any(ord(c) > 0x024F and c.isalpha() for c in chars):          # scripts whose glyphs fill the type size
        return EM['full']
    bot = EM['deep'] if any(c in DEEP for c in chars) else (EM['dip'] if any(c in DIP for c in chars) else 0.0)
    return (EM['tall'] if has_tall(text) else EM['x']) + bot


def ink_run(grey, x0, x1, y0, y1, delta=INK_DELTA):
    """(top, bottom, background) of the glyph run that crosses rows [y0, y1) inside columns [x0, x1): the rows of ink
    around the middle of the box, grown until a blank row. bottom is exclusive. None when the box holds no ink.
    A column that is ink over nine tenths of the rows read (the box and 0.45 of its height above and below) is a rule
    between two cells, not a glyph, and is left out."""
    H, W = grey.shape
    xa, xb = max(0, int(math.floor(x0))), min(W, int(math.ceil(x1)))
    h = max(1.0, float(y1 - y0))
    pad = max(3, int(round(0.45 * h)))
    ya, yb = max(0, int(math.floor(y0)) - pad), min(H, int(math.ceil(y1)) + pad)
    if xb - xa < 2 or yb - ya < 2:
        return None
    reg = grey[ya:yb, xa:xb].astype(np.int16)
    bg = float(np.median(reg))
    ink = np.abs(reg - bg) > delta
    ink &= ~(ink.mean(axis=0) >= 0.9)                     # a cell border or a tab separator: ink in every row, so it would make every row a glyph row
    rows = ink.sum(axis=1) >= max(1, int(0.004 * (xb - xa)))
    idx = np.flatnonzero(rows)
    if idx.size == 0:
        return None
    c = (y0 + y1) / 2.0 - ya
    k = int(idx[int(np.argmin(np.abs(idx - c)))])
    if abs(k - c) > 0.5 * h + 1:                          # the nearest ink lies outside the box
        return None
    gap = 1 if h < 40 else 2                              # a blank row inside a run (an accent, the dot of an i) is bridged
    lo = hi = k
    while True:
        nxt = [j for j in range(max(0, lo - 1 - gap), lo) if rows[j]]
        if not nxt:
            break
        lo = min(nxt)
    while True:
        nxt = [j for j in range(hi + 1, min(len(rows), hi + 2 + gap)) if rows[j]]
        if not nxt:
            break
        hi = max(nxt)
    return ya + lo, ya + hi + 1, bg


def ink_share(grey, x0, x1, y0, y1, bg, delta=INK_DELTA):
    """Share of the pixels of a rectangle that are ink against background bg."""
    H, W = grey.shape
    xa, xb, ya, yb = max(0, int(round(x0))), min(W, int(round(x1))), max(0, int(round(y0))), min(H, int(round(y1)))
    if xb <= xa or yb <= ya:
        return 0.0
    return float((np.abs(grey[ya:yb, xa:xb].astype(np.int16) - bg) > delta).mean())


def measure(grey, box, text):
    """{top, bottom, ink_h, em, bg} of a recognised run of text (box = [x, y, w, h] in image px), or None."""
    x, y, w, h = [float(v) for v in box[:4]]
    r = ink_run(grey, x, x + w, y, y + h)
    if r is None:
        return None
    top, bot, bg = r
    return {'top': top, 'bottom': bot, 'ink_h': float(bot - top), 'em': (bot - top) / glyph_ratio(text), 'bg': bg}


def text_lines(lines):
    """Recognised lines as [{text, box, words}], boxes of one visual row that nearly touch joined into one line
    (an engine may split '2.' from the sentence it numbers)."""
    L = [{'text': str(l.get('text', '')), 'box': [float(v) for v in l['box'][:4]], 'words': l.get('words')}
         for l in (lines or []) if l.get('box') and re.search(r'\w', str(l.get('text', '')))]
    out = []
    for l in sorted(L, key=lambda l: l['box'][0]):
        x, y, w, h = l['box']
        for g in out:
            gx, gy, gw, gh = g['box']
            if abs((gy + gh / 2.0) - (y + h / 2.0)) <= 0.5 * min(gh, h) and -0.5 * min(gh, h) <= x - (gx + gw) <= 1.5 * max(gh, h) \
                    and 0.6 <= h / max(1.0, gh) <= 1.67:                # the same row, nearly touching, the same size of type
                y0, y1 = min(gy, y), max(gy + gh, y + h)
                g['box'] = [gx, y0, x + w - gx, y1 - y0]
                g['words'] = (g['words'] + l['words']) if (g['words'] and l['words']) else None
                g['text'] = g['text'] + ' ' + l['text']
                break
        else:
            out.append(l)
    return sorted(out, key=lambda l: (l['box'][1], l['box'][0]))


# ---------------------------------------------------------------- highlight fit
def row_of(best, lines, rect):
    """The recognised boxes on the visual row of `best` that a mark reaches, left to right. An engine reports the
    cells of a table row, or the two halves of a long line, as separate lines; to the eye they are one text line."""
    x, _, w, _ = rect
    bx, by, bw, bh = best['box']
    out = []
    for ln in lines:
        lx, ly, lw, lh = ln['box']
        if ln is not best and (abs((ly + lh / 2.0) - (by + bh / 2.0)) > 0.5 * min(lh, bh) or not 0.6 <= lh / max(1.0, bh) <= 1.67):
            continue
        if min(x + w, lx + lw) - max(x, lx) > 0:
            out.append(ln)
    return sorted(out, key=lambda l: l['box'][0])


def on_row(rect, row, em):
    """How many px of a mark's width lie on its text row: on the recognised boxes, and on the space between two
    neighbours when that space is narrow (a line the engine split, at most 3 line heights) or when both neighbours
    lie wholly under the mark (a row of cells marked from end to end). A mark that only straddles a wide gap between
    two columns gets no credit for the gap."""
    x, _, w, _ = rect
    x1, tol = x + w, max(4.0, 0.5 * em)
    total, edge, prev = 0.0, x, None                      # edge: how far along the mark has been counted (boxes may overlap)
    for ln in row:
        lx, _, lw, lh = ln['box']
        if prev is not None:
            px, _, pw, ph = prev['box']
            if lx > px + pw and (lx - (px + pw) <= 3.0 * max(lh, ph) or (px >= x - tol and lx + lw <= x1 + tol)):
                a, b = max(edge, px + pw), min(x1, lx)
                if b > a:
                    total, edge = total + (b - a), b
        a, b = max(edge, lx), min(x1, lx + lw)
        if b > a:
            total, edge = total + (b - a), b
        if prev is None or lx + lw > prev['box'][0] + prev['box'][2]:
            prev = ln
    return min(float(w), total)


def fit_mark(rect, lines, grey, K=None):
    """(ok, reason, warn) for one marker rect [x, y, w, h] in image px against the recognised lines."""
    K = K or FIT
    x, y, w, h = [float(v) for v in rect[:4]]
    if not (w > 0 and h > 0):
        return False, 'has no width or no height', ''
    best = None                                           # the line the mark shares the most area with
    for ln in lines:
        lx, ly, lw, lh = ln['box']
        ovy = min(y + h, ly + lh) - max(y, ly)
        if ovy <= 0.3 * min(h, lh):
            continue
        ov = min(x + w, lx + lw) - max(x, lx)
        if ov > 0 and (best is None or ov * ovy > best[2]):
            best = (ov, ln, ov * ovy)
    warn = ''
    ya, yb, xa, xb = max(0, int(y)), min(grey.shape[0], int(math.ceil(y + h))), max(0, int(x)), min(grey.shape[1], int(math.ceil(x + w)))
    if yb > ya and xb > xa and float(np.median(grey[ya:yb, xa:xb])) < K['dark_luma']:
        warn = 'sits on a dark surface, where a multiply marker does not show (use kind line)'
    if best is None:
        # an engine can miss a line. Judge the mark on the pixels alone before calling it misplaced: a run of ink
        # under it, spanning its width, covered by it, and no shorter than the smallest type the mark could suit.
        run = ink_run(grey, x, x + w, y, y + h)
        if run is None:
            return False, 'sits on no text', warn
        top, bot, bg = run
        cols = np.flatnonzero((np.abs(grey[top:bot, xa:xb].astype(np.int16) - bg) > INK_DELTA).any(axis=0))
        span = (cols[-1] - cols[0] + 1) / w if cols.size else 0.0
        cover = (min(y + h, bot) - max(y, top)) / float(max(1, bot - top))
        if span < K['min_on_line'] - 1e-9 or cover < K['cover'] - 1e-9 or h > K['h_max'] * K['line_box_em'] * (bot - top) / EM['x'] + 0.5:
            return False, 'sits on no recognised text (the ink under it spans %d %% of its width and it covers %d %% of that ink)' % (round(100 * span), max(0, round(100 * cover))), warn
        return True, '', (warn + '; ' if warn else '') + 'the engine read no text under it: judged on the pixels alone'
    ov, ln = best[0], best[1]
    lx, ly, lw, lh = ln['box']
    whole = measure(grey, ln['box'], ln['text'])
    row = row_of(ln, lines, [x, y, w, h])
    if len(row) > 1:                                      # a table row, or a line the engine split: one text line to the eye
        ov = max(ov, on_row([x, y, w, h], row, whole['em'] if whole else lh / K['line_box_em']))
    if ov / w < K['min_on_line'] - 1e-9:
        return False, 'has %d %% of its width on a text line (at least %d %%): "%s"' % (round(100 * ov / w), round(100 * K['min_on_line']), ln['text'][:28]), warn
    under = ink_run(grey, max(x, lx), min(x + w, lx + lw), ly, ly + lh)
    top, bot = (under[0], under[1]) if under else ((whole['top'], whole['bottom']) if whole else (ly, ly + lh))
    cover = (min(y + h, bot) - max(y, top)) / float(max(1, bot - top))
    if cover < K['cover'] - 1e-9:
        return False, 'covers %d %% of the height of the glyphs under it (at least %d %%): "%s"' % (max(0, round(100 * cover)), round(100 * K['cover']), ln['text'][:28]), warn
    line_box = K['line_box_em'] * (whole['em'] if whole else lh / K['line_box_em'])
    if h > K['h_max'] * line_box + 0.5:
        return False, 'is %.1f line boxes tall (at most %.1f): "%s"' % (h / line_box, K['h_max'], ln['text'][:28]), warn
    return True, '', warn


def box_cuts(rect, lines, grey, K=None, border=3.0):
    """The text lines a box outline cuts: [(edge, text)]. rect is the highlight's rect in image px; the outline is the
    2 stage px border the lane draws, `border` image px wide, outside the rect's left and top as the shipped rule does."""
    K = K or FIT
    x, y, w, h = [float(v) for v in rect[:4]]
    b, cuts = max(1.0, float(border)), []
    for ln in lines:
        lx, ly, lw, lh = ln['box']
        if lx > x + w + 2 * b or lx + lw < x or ly > y + h + 2 * b + lh or ly + lh < y - lh:
            continue                                                  # nowhere near the outline
        m = measure(grey, ln['box'], ln['text'])
        if m is None:
            continue
        top, bot, ih = m['top'], m['bottom'], m['ink_h']
        mg = max(1.0, 0.12 * ih)
        for name, e0, e1 in (('top', y, y + b), ('bottom', y + h + b, y + h + 2 * b)):
            xa, xb = max(x, lx), min(x + w + 2 * b, lx + lw)
            if top + mg < (e0 + e1) / 2.0 < bot - mg and xb - xa >= max(4.0, 0.5 * ih) and ink_share(grey, xa, xb, e0, e1, m['bg']) >= K['box_ink']:
                cuts.append((name, ln['text']))
        for name, e0, e1 in (('left', x, x + b), ('right', x + w + b, x + w + 2 * b)):
            ya, yb = max(y, top), min(y + h + 2 * b, bot)
            if lx + 2 < (e0 + e1) / 2.0 < lx + lw - 2 and yb - ya >= 0.5 * ih and ink_share(grey, e0, e1, ya, yb, m['bg']) >= K['box_ink']:
                cuts.append((name, ln['text']))
    return cuts


def _backend(backend):
    if not isinstance(backend, str):
        return backend, '' if backend is not None else 'ocr disabled'
    import leak_gate as LG
    return LG.pick_backend(backend, fastest=True)


def ocr_lines(backend, im, key=None):
    """Recognised lines of a PIL image, boxes in its own px (the selftest replaces this function)."""
    import leak_gate as LG
    return LG.ocr_image(backend, im.convert('RGB'), 1920)


def _clip_picture(project, row):
    name = 'page.jpg' if row.get('space') == 'doc' else 'f_%03d.jpg' % int(row.get('frame') or 1)
    return os.path.join(project, 'broll', str(row.get('clip')), name)


def _cfg(qa, key, base):
    K = dict(base)
    K.update({k: v for k, v in ((qa or {}).get(key) or {}).items() if k in base})
    return K


def gate_fit(ctx, engine):
    import camera_policy_gate as CPG
    P, cfg, qa = ctx.get('project') or '.', ctx.get('cfg') or {}, ctx.get('qa') or {}
    policy = cfg.get('product_camera')
    if policy not in CPG.POLICIES:
        return False, 'film.json product_camera is %r (locked | establish-push)' % (policy,)
    curves, report, note = CPG.load_camera(ctx, policy)
    if report is None:
        return False, note
    K = _cfg(qa, 'highlight_fit', FIT)
    fails = ['%s %s: %s' % (x.get('shot'), x.get('rule'), x.get('detail')) for x in (report.get('lint') or {}).get('items') or []
             if x.get('level') == 'FAIL' and x.get('rule') in SCHEDULE_RULES]
    rows, seen, todo = report.get('highlights') or [], set(), []
    for r in rows:
        key = (r.get('clip'), r.get('id'), r.get('frame'))
        if r.get('kind') in ('mark', 'box') and not r.get('dropped') and r.get('shot') and key not in seen:
            seen.add(key)
            todo.append(r)
    # a highlight whose cue is spoken while no shot shows its clip is drawn nowhere: the lint only warns, so say it here
    never = ["'%s' (%s)" % (r.get('id'), r.get('clip')) for r in rows if r.get('dropped') and not r.get('shot') and not r.get('invalid')]
    off = ('; warn: %d highlight(s) never show, their cue is spoken while no shot shows their clip: %s' % (len(never), ', '.join(never)[:120])) if never else ''
    if not todo and not fails:
        return True, 'no mark or box highlight to check (%d highlight(s) of other kinds)' % (len(rows) - len(never)) + off
    warns, n_mark, n_box, name = [], 0, 0, 'ocr'
    if todo:
        be, why = engine()
        if be is None:
            if fails:
                return False, '; '.join(fails)[:380]
            return True, 'warn: no OCR engine - %d mark / box highlight(s) not checked against the text (%s)' % (len(todo), str(why)[:70]) + off
        name = getattr(be, 'name', 'ocr')
        cache = {}
        for r in todo:
            path = _clip_picture(P, r)
            if path not in cache:
                if not os.path.exists(path):
                    cache[path] = None
                else:
                    with Image.open(path) as im:
                        im = im.convert('RGB')
                        cache[path] = (np.asarray(im.convert('L'), dtype=np.int16), text_lines(ocr_lines(be, im, path)), im.width)
            who = "%s '%s' (%s)" % (r['kind'], r.get('id'), r.get('clip'))
            if cache[path] is None:
                fails.append('%s: %s is missing' % (who, os.path.relpath(path, P).replace('\\', '/')))
                continue
            grey, lines, iw = cache[path]
            sc = iw / float(r.get('w') or iw)                     # image px per clip px (a clip saved at a smaller width)
            ox, oy = (r.get('origin') or [0, 0])[:2]
            for rc in r.get('rects') or []:
                if len(rc) < 4:
                    continue
                q = [(rc[0] - ox) * sc, (rc[1] - oy) * sc, rc[2] * sc, rc[3] * sc]
                if r['kind'] == 'mark':
                    ok, why, warn = fit_mark(q, lines, grey, K)
                    n_mark += 1
                    if not ok:
                        fails.append('%s %s' % (who, why))
                    if warn:
                        warns.append('%s %s' % (who, warn))
                else:
                    n_box += 1
                    cuts = box_cuts(q, lines, grey, K, border=2.0 / float(r.get('k') or (1280.0 / 1920.0)) * sc)
                    if cuts:
                        fails.append('%s: its %s edge cuts the line "%s"' % (who, cuts[0][0], cuts[0][1][:28]))
    tail = (('; warn: ' + '; '.join(warns)[:200]) if warns else '') + off
    if fails:
        return False, ('; '.join(fails))[:380] + tail
    return True, '%d mark rect(s) on their text line, %d box(es) clear of text (%s)' % (n_mark, n_box, name) + tail


# ---------------------------------------------------------------- claim legible
def numbers_in(phrase):
    """[(digits as written or parsed, index of the word they start at)] for every number in a spoken phrase:
    digit groups as they stand, number words parsed ('forty-one thousand' -> '41000', 'four point five' -> '4.5',
    'twenty twenty-six' -> '2026'). A lone 'one' is a pronoun more often than a figure and is skipped."""
    words = phrase.split()
    toks = []                                              # (token, index of the word it came from)
    for i, w in enumerate(words):
        for part in re.split('[-' + chr(0x2013) + ']', w):                 # a hyphen or an en dash joins number words
            toks.append((re.sub(r"[^\w.,:%]", '', part).strip('.,:').lower(), i))
    out, k = [], 0
    while k < len(toks):
        tok, wi = toks[k]
        if re.fullmatch(r'\d[\d.,:]*%?', tok or ''):
            out.append((tok.rstrip('%'), wi))
            k += 1
            continue
        if tok not in UNITS and tok not in TENS:
            k += 1
            continue
        total = cur = 0
        j, seen = k, []
        while j < len(toks):
            t = toks[j][0]
            if t in UNITS or t in TENS:
                v = UNITS.get(t, TENS.get(t))
                if cur % 100 >= 10 and v >= 10:            # 'twenty twenty-six', 'nineteen eighty': a year read in pairs
                    cur = cur * 100 + v
                elif cur % 10 and v < 10:                  # 'three five': two figures, not one
                    break
                else:
                    cur += v
            elif t in SCALES and seen:
                if SCALES[t] == 100:
                    cur = max(1, cur) * 100
                else:
                    total, cur = total + max(1, cur) * SCALES[t], 0
            elif t == 'and' and seen and j + 1 < len(toks) and (toks[j + 1][0] in UNITS or toks[j + 1][0] in TENS):
                pass
            else:
                break
            seen.append(t)
            j += 1
        val = str(total + cur)
        if j < len(toks) and toks[j][0] == 'point':        # decimals, digit by digit
            d, m = '', j + 1
            while m < len(toks) and toks[m][0] in UNITS and UNITS[toks[m][0]] < 10:
                d += str(UNITS[toks[m][0]])
                m += 1
            if d:
                val, j = val + '.' + d, m
        if [s for s in seen if s != 'and'] != ['one']:
            out.append((val, wi))
        k = max(j, k + 1)
    return out


def needle_pattern(s):
    """A regex for a figure or a few words as an engine may read them: any case, look-alike glyphs, an optional
    separator at the thousands of a number, and no letters or digits glued to either end."""
    s = ' '.join(str(s).split())
    if re.fullmatch(r'[\d][\d,. ]*', s):
        whole, _, frac = s.replace(' ', '').replace(',', '') .partition('.')
        if len(frac) == 3 and len(whole) <= 3 and ',' not in s:       # '40.862' written with a point as the separator
            whole, frac = whole + frac, ''
        body = ''
        for i, ch in enumerate(whole):
            if i and (len(whole) - i) % 3 == 0:
                body += r'[,.\s]?'                          # \s also matches the no-break spaces some locales group digits with
            body += CONFUSE.get(ch, re.escape(ch))
        if frac:
            body += r'[.,]' + ''.join(CONFUSE.get(ch, re.escape(ch)) for ch in frac)
        return re.compile(r'(?<![\w.,])' + body + r'(?![\w]|[.,]\d)')
    body = ''
    for ch in s:
        if ch.isspace():
            body += r'\s*'
        elif ch.isalnum():
            body += CONFUSE.get(ch.lower(), re.escape(ch))
        else:
            body += r'\W{0,2}'
    return re.compile(r'(?<!\w)' + body + r'(?!\w)', re.I)


def claim_targets(doc):
    """[{id, phrase, needles, kind, word}] for claims.json claims[]: what to look for on screen, and which word of
    the phrase is the moment it is spoken."""
    out = []
    for c in (doc or {}).get('claims') or []:
        phrase = ' '.join(str(c.get('phrase', '')).split())
        if not phrase:
            continue
        cid = str(c.get('id') or re.sub(r'[^a-z0-9]+', '_', phrase.lower()).strip('_')[:32])
        nums = numbers_in(phrase)
        raw, sh = c.get('shown'), []
        for x in (raw if isinstance(raw, (list, tuple)) else [raw]):
            if isinstance(x, bool):
                continue
            if isinstance(x, int):                          # a figure typed without quotes is read as its digits
                x = str(x)
            elif isinstance(x, float):
                x = ('%d' % x if x.is_integer() else repr(x)) if math.isfinite(x) else None
            if isinstance(x, str) and x:
                sh.append(x)
        if sh:
            needles, kind = sh, 'shown'
        elif nums:
            needles, kind = [n for n, _ in nums], 'figure'
        else:
            needles, kind = [phrase], 'phrase'
        out.append({'id': cid, 'phrase': phrase, 'needles': needles, 'kind': kind, 'word': nums[0][1] if nums else 0})
    return out


def _norm(w):
    """The comparison form of a narration word: the twin of norm() in lib/timeline.js (v5.3). Letters, their combining
    marks and digits of any script, full-width forms folded, lower case; an ASCII word reads as it did on 5.2."""
    import unicodedata
    keep = lambda t: ''.join(c for c in t if unicodedata.category(c)[0] in 'LMN')
    return keep(unicodedata.normalize('NFKC', keep(str(w))).lower())


def spoken_at(target, words, phases, texts=None):
    """(cue, phase start, phase end, phase name) of a claim, or None when it is not in the narration. The cue is the
    time of the word that carries its figure (the first word for a claim with none). words = {phase: [{w, t}]};
    without word times the cue is placed by its position in the phase's text (texts = {phase: text})."""
    P = dict((p['name'], (float(p['start']), float(p['dur']))) for p in (phases or []) if isinstance(p, dict) and 'name' in p and 'start' in p)
    pw = target['phrase'].split()
    needle = ''.join(_norm(w) for w in pw)
    off = len(''.join(_norm(w) for w in pw[:target.get('word', 0)]))
    if not needle:
        return None
    for ph, lst in (words or {}).items():
        if ph not in P:
            continue
        toks = [_norm(x.get('w', '')) for x in lst]
        starts, s = [], 0
        for tk in toks:
            starts.append(s)
            s += len(tk)
        pos = ''.join(toks).find(needle)
        if pos < 0:
            continue
        j = max(0, bisect.bisect_right(starts, pos + off) - 1)
        while j + 1 < len(toks) and not toks[j]:
            j += 1
        return P[ph][0] + float(lst[j].get('t', 0.0)), P[ph][0], P[ph][0] + P[ph][1], ph
    for ph, text in (texts or {}).items():
        if ph not in P:
            continue
        flat = _norm(text)
        pos = flat.find(needle)
        if pos >= 0 and flat:
            return P[ph][0] + P[ph][1] * (pos + off) / float(len(flat)), P[ph][0], P[ph][0] + P[ph][1], ph
    return None


def _phase_texts(ctx):
    """{phase: text}: ctx['phases'] when the runner provides it, else vo_script.py of the project (guarded)."""
    if ctx.get('phases'):
        return dict((p.get('name'), p.get('text', '')) for p in ctx['phases'] if isinstance(p, dict))
    p = os.path.join(ctx.get('project') or '.', 'vo_script.py')
    if not os.path.exists(p):
        return {}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location('_hl_vo_script', p)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        scene = (getattr(mod, 'SCENES', {}) or {}).get(ctx.get('name') or (ctx.get('cfg') or {}).get('name', 'film')) or {}
        return dict((ph.get('name'), ph.get('text', '')) for ph in scene.get('phases', []))
    except Exception:
        return {}


def frame_at(film, t, path):
    try:
        from spec_gate import frame_at as grab            # one frame grabber for the gates that read frames
        return grab(film, t, path)
    except ImportError:
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', '%.3f' % max(0.0, t), '-i', film, '-frames:v', '1', '-q:v', '3', path], capture_output=True)
        return r.returncode == 0 and os.path.exists(path)


def context_words(phrase):
    """The other words of a claim (four letters or more, no number words, no filler): a reading that shares a line
    with one of them is this claim's figure and not the same digits somewhere else on the screen."""
    out = set()
    for w in re.findall(r'[A-Za-z]{4,}', str(phrase)):
        w = w.lower()
        if not (w in FILLER or w in UNITS or w in TENS or w in SCALES or w == 'point'):
            out.add(w)
    return out


def _shares(text, context):
    """True when a line holds one of the context words (the same word, or the same first five letters: region / regions)."""
    for tok in re.findall(r'[a-z]{4,}', str(text).lower()):
        if any(tok == c or (len(tok) >= 5 and len(c) >= 5 and tok[:5] == c[:5]) for c in context):
            return True
    return False


def _beside(box, own, lines, context):
    """True when a line right above, below or beside a reading holds a context word (a tile: the figure, its caption under it)."""
    x, y, w, h = box
    for ln in lines:
        if ln is own:
            continue
        lx, ly, lw, lh = ln['box']
        if max(ly - (y + h), y - (ly + lh)) <= 1.5 * max(h, lh) and max(lx - (x + w), x - (lx + lw)) <= 2.0 * max(h, lh) and _shares(ln['text'], context):
            return True
    return False


def find_on_frame(grey, lines, needles, hints=(), context=()):
    """The reading of a claim on one frame: {px (type size in image px), text, box, pointed, near} or None.
    A figure can be written in several places. The readings that count are the ones the film points at (inside a
    highlight: hints, image px rects) and the ones with another word of the claim in their line or in the line next
    to them (context); the largest of them is the size the claim can be read at, so a figure restated in a label
    counts. When no reading is pointed at or in context, the largest on the frame counts."""
    import leak_gate as LG
    found = []
    for nd in needles:
        if not re.search(r'\w', str(nd)):
            continue
        pat = needle_pattern(nd)
        for ln in lines:
            for m in pat.finditer(ln['text']):
                box = LG.span_box(ln, m.start(), m.end())
                ms = measure(grey, box, m.group(0) if ln.get('words') else ln['text'])
                if ms is None:
                    continue
                hit = any(box[0] < h[0] + h[2] and h[0] < box[0] + box[2] and box[1] < h[1] + h[3] and h[1] < box[1] + box[3] for h in hints)
                near = bool(context) and (_shares(ln['text'][:m.start()] + ' ' + ln['text'][m.end():], context) or _beside(box, ln, lines, context))
                found.append({'px': ms['em'], 'text': m.group(0), 'box': [int(v) for v in box], 'pointed': bool(hit), 'near': near})
    if not found:
        return None
    own = [f for f in found if f['pointed'] or f['near']]
    return max(own or found, key=lambda f: f['px'])


def gate_legible(ctx, engine):
    P, cfg, qa = ctx.get('project') or '.', ctx.get('cfg') or {}, ctx.get('qa') or {}
    K = _cfg(qa, 'claim_legible', LEGIBLE)
    cp = ctx.get('claims_json') or os.path.join(P, qa.get('claims', 'claims.json'))
    if not cp or not os.path.exists(cp):
        return True, 'no claims.json - nothing to read'
    with open(cp, encoding='utf-8-sig') as f:             # a byte order mark at the start of the file is not text
        targets = claim_targets(json.load(f))
    if not targets:
        return True, 'claims.json lists no claim'
    TL = ctx.get('timeline') or {}
    phases = TL.get('phases') or (ctx.get('vo_phases') or {}).get('phases') or []
    words = ctx.get('words')
    texts = {} if words else _phase_texts(ctx)
    if not phases or not (words or texts):
        return True, 'warn: no narration timing (vo/<name>_words.json or the phase texts) - %d claim(s) not read' % len(targets)
    film = ctx.get('film')
    if not film or not os.path.exists(film):
        return False, 'film not found'
    shots = [s for s in TL.get('shots') or [] if s.get('t0') is not None]
    dur = float(ctx.get('dur') or TL.get('total') or 0.0)

    def in_footage(t):
        if not shots:
            return True
        return any(float(s['t0']) <= t < (float(s['t1']) if s.get('t1') is not None else 1e9) for s in shots)
    plan, rows = [], []
    for tg in targets:
        sp = spoken_at(tg, words, phases, texts)
        if sp is None:
            rows.append({'id': tg['id'], 'verdict': 'not spoken'})
            continue
        cue, p0, p1, ph = sp
        times = sorted(set(round(min(max(t, 0.0), max(0.0, dur - 0.1) if dur else t), 1) for t in (cue + K['lead'], (p0 + p1) / 2.0)))
        times = [t for t in times if in_footage(t)]
        if not times:
            rows.append({'id': tg['id'], 'phase': ph, 'verdict': 'spoken over a card'})
            continue
        plan.append((tg, ph, times))
    if not plan:
        _write_report(P, K, rows)
        return True, 'no claim is spoken over product footage (%d claim(s): %s)' % (len(rows), ', '.join(sorted(set(r['verdict'] for r in rows))))
    be, why = engine()
    if be is None:                                        # the report says so too: a file left by an earlier run would be read as this one's
        _write_report(P, K, rows + [{'id': tg['id'], 'phase': ph, 'kind': tg['kind'], 'looked_for': tg['needles'][:3], 'times': times, 'verdict': 'not read'} for tg, ph, times in plan])
        return True, 'warn: no OCR engine - %d spoken claim(s) not read (%s)' % (len(plan), str(why)[:70])
    try:
        import camera_policy_gate as CPG
        rep = CPG._read(CPG._paths(ctx))[1] or {}
    except Exception:
        rep = {}
    marks = [h for h in rep.get('highlights') or [] if h.get('stage') and not h.get('staged') and h.get('t0') is not None]
    work = os.path.join(P, 'out', 'qa', 'legible')
    os.makedirs(work, exist_ok=True)
    frames, skipped = {}, 0
    for tg, ph, times in plan:
        best = None
        for t in times:
            if t not in frames:
                if len(frames) >= int(K['max_frames']):
                    skipped += 1
                    continue
                path = os.path.join(work, 'claim_%07.2f.jpg' % t)
                frames[t] = None
                if frame_at(film, t, path):
                    with Image.open(path) as im:
                        im = im.convert('RGB')
                        frames[t] = (np.asarray(im.convert('L'), dtype=np.int16), text_lines(ocr_lines(be, im, ('film', t))), im.width, im.height)
            if not frames.get(t):
                continue
            grey, lines, fw, fh = frames[t]
            hints = [[v * fw / 1280.0 for v in r] for h in marks if h['t0'] - 0.3 <= t <= h['t1'] + 0.3 for r in h['stage']]
            got = find_on_frame(grey, lines, tg['needles'], hints, context_words(tg['phrase']))
            if got:
                px = got['px'] * 1080.0 / fh
                if best is None or px > best['px_1080']:
                    best = {'t': t, 'px_1080': round(px, 1), 'text': got['text'], 'pointed': got['pointed'], 'in_context': got['near']}
        row = {'id': tg['id'], 'phase': ph, 'kind': tg['kind'], 'looked_for': tg['needles'][:3], 'times': times}
        if best is None:
            row['verdict'] = 'not found on screen'
        else:
            row.update(best)
            row['px_phone'] = round(best['px_1080'] * K['phone_w'] / 1920.0, 1)
            row['verdict'] = 'ok'
        rows.append(row)
    floor = round(K['floor_pct'] / 100.0 * 1080.0)
    for r in rows:
        if r.get('verdict') == 'ok' and r['px_1080'] < floor:
            r['verdict'] = 'small'
    _write_report(P, K, rows, floor)
    small = [r for r in rows if r['verdict'] == 'small']
    lost = [r for r in rows if r['verdict'] == 'not found on screen' and r.get('kind') == 'shown']
    read = [r for r in rows if r['verdict'] in ('ok', 'small')]
    name = getattr(be, 'name', 'ocr')
    if not small and not lost:
        d = '%d of %d claim(s) read on product footage, the smallest %s px at 1080p (floor %d px; %s)' % (
            len(read), len(rows), ('%g' % min(r['px_1080'] for r in read)) if read else '-', floor, name)
        return True, d + ('; %d frame(s) over the max_frames cap not read' % skipped if skipped else '')
    locked = cfg.get('product_camera') == 'locked'
    parts = ['%s %g px at 1080p (%g px on a %d px phone view) at %.1f s' % (r['id'], r['px_1080'], r['px_phone'], K['phone_w'], r['t']) for r in small]
    parts += ['%s "%s" not recognised at %s s (too small to read, or not on screen)' % (r['id'], str(r['looked_for'][0])[:20], '/'.join('%.1f' % t for t in r['times'])) for r in lost]
    remedy = ('restate the figure in a quiet label on a blank area; mark its row and hold; ' +
              ('a push needs allow_push with a reason' if locked else 'a lift callout or one push onto the figure'))
    d = '%d claim(s) under the %d px floor: %s. Remedies, in order: %s' % (len(small) + len(lost), floor, '; '.join(parts)[:260], remedy)
    if K['fail']:
        return False, d
    return True, 'warn: ' + d


def _write_report(project, K, rows, floor=None):
    try:
        os.makedirs(os.path.join(project, 'out', 'qa'), exist_ok=True)
        with open(os.path.join(project, 'out', 'qa', 'claim_legible.json'), 'w', encoding='utf-8') as f:
            json.dump({'floor_px_1080': floor, 'phone_w': K['phone_w'], 'claims': rows}, f, indent=1, ensure_ascii=False)
    except OSError:
        pass


# ---------------------------------------------------------------- the gate
def run(ctx, backend='auto'):
    cfg, qa = ctx.get('cfg') or {}, ctx.get('qa') or {}
    if np is None:
        return [(n, True, 'skipped: numpy and Pillow are needed to read pixels') for n in GATE_NAMES]
    state = {}

    def engine():
        if 'be' not in state:
            state['be'] = _backend(backend)
        return state['be']
    res = []
    for name, fn, on in (('highlight fit', gate_fit, cfg.get('product_camera') is not None),
                         ('claim legible', gate_legible, cfg.get('product_camera') is not None or 'claim_legible' in qa)):
        if not on:
            res.append((name, True, SKIP))
            continue
        try:
            ok, detail = fn(ctx, engine)
        except Exception as e:                            # a broken gate is a failed gate, never a skipped one
            ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
        res.append((name, ok, detail))
    return res


# ---------------------------------------------------------------- --find: the rect of some words on a clip
def word_spans(grey, ln, m):
    """[(word, x0, x1)] of a recognised line in image px: the engine's own word boxes when it gives them, else the
    line's ink split at its blank columns (a gap of a quarter of the type size or more)."""
    if ln.get('words'):
        return [(str(w['text']), float(w['box'][0]), float(w['box'][0] + w['box'][2])) for w in ln['words']]
    x, y, w, h = ln['box']
    xa, xb = max(0, int(x) - 2), min(grey.shape[1], int(math.ceil(x + w)) + 2)
    cols = (np.abs(grey[int(m['top']):int(m['bottom']), xa:xb].astype(np.int16) - m['bg']) > INK_DELTA).any(axis=0)
    gap, segs, start, blank = max(2, int(round(0.25 * m['em']))), [], None, 0
    for i, c in enumerate(list(cols) + [False] * (gap + 1)):
        if c:
            if start is None:
                start = i
            blank = 0
        elif start is not None:
            blank += 1
            if blank >= gap:
                segs.append((xa + start, xa + i - blank + 1))
                start = None
    words = ln['text'].split()
    if len(segs) == len(words):
        return [(wd, float(a), float(b)) for wd, (a, b) in zip(words, segs)]
    total, out, pos = float(sum(len(wd) for wd in words) + len(words) - 1), [], 0     # the counts differ: by character position
    for wd in words:
        out.append((wd, x + w * pos / total, x + w * (pos + len(wd)) / total))
        pos += len(wd) + 1
    return out


def locate(grey, lines, phrase, n=1, box=False, border=3.0):
    """The n-th place the words are written: {'r': [x, y, w, h] in image px, 'line', 'em'} or None. The rect is sized
    as a marker: from 0.16 type sizes above the capital height to 0.30 below the baseline, 1.19 type sizes tall.
    With box=True it is an outline rect instead: the words with a margin of max(6 px, 0.4 type sizes), allowing for
    the `border` px the lane draws outside the rect's left and top. That rect is held against the row's own test
    (box_cuts). When it would cut a text line, each margin ends half-way to what stands beside the words (the next
    word of their line, a line beside them on the same row, the ink of the line above and of the line below), and a
    margin that still cuts is taken in a pixel at a time. When no outline fits (the words stand closer to what is
    beside them than the outline is wide, or the engine gave no word boxes and their place is only estimated),
    'cuts' names the edges that still cut."""
    pat, k = needle_pattern(phrase), 0
    for ln in lines:
        m = measure(grey, ln['box'], ln['text'])
        if m is None:
            continue
        spans = word_spans(grey, ln, m)
        joined, starts, s = ' '.join(w for w, _, _ in spans), [], 0
        for wd, _, _ in spans:
            starts.append(s)
            s += len(wd) + 1
        for hit in pat.finditer(joined):
            k += 1
            if k != n:
                continue
            i0 = max(0, bisect.bisect_right(starts, hit.start()) - 1)
            i1 = max(i0, bisect.bisect_left(starts, hit.end()) - 1)
            x0, x1, em = spans[i0][1], spans[i1][2], m['em']
            cap = m['top'] if has_tall(ln['text']) else m['top'] - (EM['tall'] - EM['x']) * em      # where a capital would top out
            base = cap + EM['tall'] * em                                                           # the baseline
            if not box:
                r = [x0 - 0.12 * em, cap - 0.16 * em, (x1 - x0) + 0.24 * em, (EM['tall'] + 0.46) * em]
                return {'r': [int(round(v)) for v in r], 'line': ln['text'], 'em': round(em, 1)}
            pad, low = max(6.0, 0.4 * em), base + EM['deep'] * em
            P = {'left': pad, 'right': pad, 'top': pad, 'bottom': pad}
            rect = lambda: [int(round(v)) for v in (x0 - P['left'] - border, cap - P['top'] - border, (x1 - x0) + P['left'] + P['right'], (low - cap) + P['top'] + P['bottom'])]
            cut = lambda q: set(e for e, _ in box_cuts(q, lines, grey, border=border))
            r = rect()
            bad = cut(r)
            if bad:                                       # something stands closer than the margin: a rect that passes as it is stays as it is
                half = lambda room: max(0.0, min(pad, (room - border) / 2.0))
                if i0 > 0:
                    P['left'] = half(x0 - spans[i0 - 1][2])
                if i1 < len(spans) - 1:
                    P['right'] = half(spans[i1 + 1][1] - x1)
                for other in lines:
                    om = None if other is ln else measure(grey, other['box'], other['text'])
                    if om is None:
                        continue
                    ox, _, ow, _ = other['box']
                    if om['bottom'] <= m['top'] + 1 or om['top'] >= m['bottom'] - 1:      # a line above or below
                        if ox + ow < x0 - pad - border or ox > x1 + pad + border:
                            continue
                        if om['bottom'] <= m['top'] + 1:
                            P['top'] = min(P['top'], half(cap - om['bottom']))
                        else:
                            P['bottom'] = min(P['bottom'], half(om['top'] - low))
                    elif ox + ow <= x0:                                                    # a line beside the words, on their row
                        P['left'] = min(P['left'], half(x0 - (ox + ow)))
                    elif ox >= x1:
                        P['right'] = min(P['right'], half(ox - x1))
                r = rect()
                for _ in range(int(pad) + 2):             # ink the engine read as no word: take the edge in until it is clear
                    bad = cut(r)
                    todo = [e for e in bad if P[e] > 0]
                    if not todo:
                        break
                    for e in todo:
                        P[e] = max(0.0, P[e] - 1.0)
                    r = rect()
                else:
                    bad = cut(r)
            got = {'r': r, 'line': ln['text'], 'em': round(em, 1)}
            if bad:
                got['cuts'] = sorted(bad)
            return got
    return None


def find_cli(argv):
    args = [a for a in argv if not a.startswith('--')]
    opt = lambda k, d: argv[argv.index(k) + 1] if k in argv and argv.index(k) + 1 < len(argv) else d
    for k in ('--n', '--frame', '--project'):
        if k in argv and opt(k, None) in args:
            args.remove(opt(k, None))
    try:
        nth, frame_no = int(opt('--n', '1')), int(opt('--frame', '1'))
    except ValueError:
        nth = frame_no = 0
    if len(args) < 2 or np is None or nth < 1 or frame_no < 1:
        print('usage: python gates/highlight_gate.py --find <clip> "<words>" [--n 1] [--frame 1] [--box] [--project DIR]')
        return 2
    P, clip, phrase = os.path.abspath(opt('--project', '.')), args[0], args[1]
    try:
        with open(os.path.join(P, 'broll', clip, 'meta.json'), encoding='utf-8') as f:
            meta = json.load(f)
    except (OSError, ValueError):
        print('broll/%s/meta.json not found - run extract_clips.py first' % clip)
        return 2
    page = meta.get('kind') == 'page'
    path = os.path.join(P, 'broll', clip, 'page.jpg' if page else 'f_%03d.jpg' % frame_no)
    if not os.path.exists(path):
        print('%s not found' % path)
        return 2
    be, why = _backend('auto')
    if be is None:
        print('no OCR engine: %s' % why)
        return 2
    with Image.open(path) as im:
        im = im.convert('RGB')
        grey, lines = np.asarray(im.convert('L'), dtype=np.int16), text_lines(ocr_lines(be, im, path))
        sc = im.width / float(meta.get('w') or im.width)
    # stage px per clip px, as lib/footage.js kOfClip has it: the outline is 2 stage px wide
    span = 1920.0 if (page and meta.get('chrome')) else float((meta.get('band') if page else meta.get('crop') or [0, 0, meta.get('w', 1920)])[2])
    got = locate(grey, lines, phrase, nth, '--box' in argv, border=2.0 * span / 1280.0 * sc)
    if got is None:
        print(json.dumps({'found': False, 'clip': clip, 'words': phrase, 'engine': be.name}))
        return 1
    ox, oy = (0, 0) if page else (meta.get('crop') or [0, 0])[:2]
    r = got['r']
    out = {'found': True, 'clip': clip, 'kind': 'box' if '--box' in argv else 'mark', 'space': 'doc px' if page else 'source px',
           'r': [int(round(r[0] / sc + ox)), int(round(r[1] / sc + oy)), int(round(r[2] / sc)), int(round(r[3] / sc))],
           'line': got['line'], 'type_px': got['em'], 'engine': be.name}
    if got.get('cuts'):                                   # the text stands too close for any outline: say so, the row would fail this rect
        out['warn'] = 'no outline fits around these words: the %s edge still cuts a text line, so `highlight fit` fails this rect - use a marker (leave out --box)' % ' and '.join(got['cuts'])
    print(json.dumps(out, ensure_ascii=False))
    return 0


# ---------------------------------------------------------------- selftest
def _font(px):
    from PIL import ImageFont
    for path in ('C:/Windows/Fonts/arial.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/Library/Fonts/Arial.ttf',
                 '/System/Library/Fonts/Supplemental/Arial.ttf'):
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            pass
    return ImageFont.load_default(px)


def _draw(rows, size=(1400, 700), bg=255, fg=28, bands=()):
    """A fictional screen. rows = [(x, y, text, type px[, ink])] -> (PIL 'L' image, the lines as an engine with word boxes
    reports them, each with its true type size under 'px')."""
    from PIL import ImageDraw
    im = Image.new('L', size, bg)
    d = ImageDraw.Draw(im)
    for x0, y0, x1, y1, shade in bands:
        d.rectangle([x0, y0, x1, y1], fill=shade)
    truth = []
    for row in rows:
        x, y, s, px = row[:4]
        f = _font(px)
        d.text((x, y), s, font=f, fill=row[4] if len(row) > 4 else fg)
        bb = d.textbbox((x, y), s, font=f)
        words, cx = [], float(x)
        for wd in s.split(' '):
            wb = d.textbbox((cx, y), wd, font=f)
            words.append({'text': wd, 'box': [int(wb[0]), int(wb[1]), int(wb[2] - wb[0]), int(wb[3] - wb[1])]})
            cx += d.textlength(wd + ' ', font=f)
        truth.append({'text': s, 'box': [int(bb[0]), int(bb[1]), int(bb[2] - bb[0]), int(bb[3] - bb[1])], 'words': words, 'px': px})
    return im, truth


def _loose(truth):
    """The same lines as an engine with padded line boxes and no word boxes reports them."""
    return [{'text': t['text'], 'box': [t['box'][0] - 4, int(t['box'][1] - 0.3 * t['px']), t['box'][2] + 8, int(t['box'][3] + 0.6 * t['px'])], 'words': None} for t in truth]


class _Stub(object):
    name, upscale = 'stub', 1


def _film(folder, stills, seconds=4, fps=10):
    """A short film that shows each still for `seconds`; None without ffmpeg."""
    if not shutil.which('ffmpeg'):
        return None
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y']
    for i, im in enumerate(stills):
        p = os.path.join(folder, 'still_%d.png' % i)
        im.convert('RGB').save(p)
        cmd += ['-loop', '1', '-t', str(seconds), '-i', p]
    out = os.path.join(folder, 'film.mp4')
    cmd += ['-filter_complex', ''.join('[%d:v]' % i for i in range(len(stills))) + 'concat=n=%d:v=1:a=0[v]' % len(stills), '-map', '[v]',
            '-r', str(fps), '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', out]
    r = subprocess.run(cmd, capture_output=True)
    return out if r.returncode == 0 and os.path.exists(out) else None


def selftest():
    import time
    import camera_policy_gate as CPG
    T0 = time.time()
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))
        ok = ok and bool(cond)
    if np is None:
        print('  SKIP  numpy and Pillow are not installed')
        return 0
    G = globals()
    real_ocr, STUB = G['ocr_lines'], {}
    G['ocr_lines'] = lambda be, im, key=None: [dict(l) for l in STUB.get(key if isinstance(key, tuple) else os.path.normpath(key), [])]
    tmp = tempfile.mkdtemp(prefix='highlight_gate_')
    try:
        # ---- sizes from the pixels: a figure at 14, 24 and 40 px, with tight word boxes and with padded line boxes
        im, truth = _draw([(60, 60, 'Open orders 412', 14), (60, 120, 'Open orders 412', 24), (60, 200, 'Open orders 412', 40), (700, 60, '412', 14), (700, 120, '412', 24),
                           (700, 200, '412', 40), (700, 300, '40,862 parcels', 16), (700, 360, 'a new one', 20), (60, 300, 'Typography', 32)])
        grey = np.asarray(im, dtype=np.int16)
        for label, lines in (('word boxes', truth), ('padded line boxes', _loose(truth))):
            got = [round(measure(grey, l['box'], l['text'])['em'], 1) for l in lines]
            t(all(abs(g - x['px']) <= 2.0 for g, x in zip(got, truth)), 'type size from the pixels, %s: %s for %s px' % (label, got, [x['px'] for x in truth]))
        t(abs(glyph_ratio('TOTAL 412') - 0.73) < 1e-9 and abs(glyph_ratio('a new one') - 0.52) < 1e-9 and abs(glyph_ratio('Typography') - 0.94) < 1e-9 and abs(glyph_ratio('40,862') - 0.87) < 1e-9,
          'glyph_ratio: capitals and digits 0.73, x-height 0.52, with descenders 0.94, with a comma 0.87')
        L = text_lines(truth)
        f = find_on_frame(grey, L, ['412'])
        t(f and abs(f['px'] - 40) <= 2 and not f['pointed'], 'a figure written three times: with no highlight the largest reading counts (%s)' % (f and round(f['px'], 1)))
        small = truth[3]['box']
        f = find_on_frame(grey, L, ['412'], hints=[[small[0] - 4, small[1] - 4, small[2] + 8, small[3] + 8]])
        t(f and abs(f['px'] - 14) <= 2 and f['pointed'], 'the reading inside a highlight wins (%s)' % (f and round(f['px'], 1)))
        t(find_on_frame(grey, L, ['413', 'closed orders']) is None, 'a figure that is not on the frame is not found')
        im2, truth2 = _draw([(60, 60, 'Acme Console Part 3', 30), (60, 200, 'regions over target: 3', 13), (60, 320, '3 open tickets', 22)])
        g2, ctxw = np.asarray(im2, dtype=np.int16), context_words('Three regions are over target')
        f = find_on_frame(g2, text_lines(truth2), ['3'], context=ctxw)
        t(ctxw == {'regions', 'target'} and f and abs(f['px'] - 13) <= 2 and f['near'], 'the same digit in a heading does not stand in for the figure: the reading beside the claim\'s own words counts (%s)' % (f and round(f['px'], 1)))
        im3, truth3 = _draw([(60, 60, 'Acme Console Part 3', 30), (60, 200, 'regions over target: 3', 13), (60, 320, '3 regions over target', 36)])
        f = find_on_frame(np.asarray(im3, dtype=np.int16), text_lines(truth3), ['3'], hints=[[0, 190, 400, 40]], context=ctxw)
        t(f and abs(f['px'] - 36) <= 2, 'a figure restated in a label counts at the label\'s size, also when a marker points at the small one (%s)' % (f and round(f['px'], 1)))
        t(context_words('nearly forty-one thousand parcels') == {'parcels'} and context_words('up sixty-three percent') == {'percent'}, 'context words leave out number words and filler')
        im4, truth4 = _draw([(60, 60, 'Acme Console Part 3', 30), (60, 300, 'regions over target: 3', 13), (800, 100, '3', 56), (800, 172, 'regions over target', 16)])
        f = find_on_frame(np.asarray(im4, dtype=np.int16), text_lines(truth4), ['3'], context=ctxw)
        t(f and abs(f['px'] - 56) <= 3 and f['near'], 'a tile that restates the figure over its caption counts at the tile\'s size (%s)' % (f and round(f['px'], 1)))

        # ---- highlight fit: marks
        rows = [(60, 100, 'Run the remaining morning queue by region', 18), (60, 124, 'Put commercial accounts into the afternoon', 18), (60, 148, 'Use the spare hours for follow up calls', 18),
                (60, 260, 'TOTAL 40,862', 18), (60, 330, 'Open orders 412', 30), (60, 420, 'a new one', 18), (760, 530, 'Dark panel total 412', 20, 235)]
        im, truth = _draw(rows, bands=[(700, 500, 1400, 580, 30)])
        grey = np.asarray(im, dtype=np.int16)
        for label, lines in (('word boxes', truth), ('padded line boxes', _loose(truth))):
            L = text_lines(lines)
            line1 = truth[0]['box']
            words = dict((w['text'], w['box']) for w in truth[0]['words'])
            tight = [words['remaining'][0], line1[1], words['queue'][0] + words['queue'][2] - words['remaining'][0], line1[3]]
            m0 = locate(grey, L, 'remaining morning queue')['r']
            cases = [('the rect --find gives', m0, True), ('the tight box of the words', tight, True),
                     ('a mark as tall as the line pitch (1.33 type sizes)', [line1[0], line1[1] - 4, line1[2], 24], True),
                     ('a mark 1.5 type sizes tall', [line1[0], line1[1] - 5, line1[2], 27], True),
                     ('the tight box of a figure', list(truth[3]['words'][1]['box']), True),
                     ('the rect --find gives on a line of x-height letters', locate(grey, L, 'a new one')['r'], True),
                     ('a row band a quarter wider than its text', [line1[0] - 10, line1[1] - 3, int(line1[2] * 1.25), 22], True),
                     ('half a line too low', [m0[0], m0[1] + 12, m0[2], m0[3]], False),
                     ('mostly past the end of the line', [line1[0] + line1[2] - 100, m0[1], 300, m0[3]], False),
                     ('two lines tall', [m0[0], m0[1], m0[2], 48], False),
                     ('a thin strip through the letters', [m0[0], m0[1] + 9, m0[2], 5], False),
                     ('on blank screen', [900, 620, 200, 22], False),
                     ('stage px used where source px belong (x 2/3)', [int(v * 2 / 3) for v in m0], False),
                     ('twice as wide as its text', [line1[0], m0[1], line1[2] * 2, m0[3]], False)]
            bad = [(nm, fit_mark(r, L, grey)) for nm, r, want in cases if fit_mark(r, L, grey)[0] != want]
            t(not bad, 'mark fit, %s: %d rects that must pass and %d that must not %s' % (label, sum(1 for c in cases if c[2]), sum(1 for c in cases if not c[2]), bad or ''))
            o, why, warn = fit_mark(locate(grey, L, 'Dark panel total')['r'], L, grey)
            t(o and 'dark surface' in warn, 'mark fit, %s: a marker on a dark panel passes with a warning' % label)
        o, why, warn = fit_mark(m0, text_lines(truth[1:]), grey)
        t(o and 'judged on the pixels' in warn, 'mark fit: a line the engine missed is judged on the pixels, with a warning (%s)' % warn)
        o, why, warn = fit_mark([m0[0], m0[1] + 12, m0[2], m0[3]], text_lines(truth[3:]), grey)
        t(not o, 'mark fit: a misplaced mark still fails when the engine read nothing there (%s)' % why[:60])
        reasons = [fit_mark(r, text_lines(truth), grey)[1] for r in ([m0[0], m0[1] + 12, m0[2], m0[3]], [line1[0] + line1[2] - 100, m0[1], 300, m0[3]], [m0[0], m0[1], m0[2], 48], [900, 620, 200, 22])]
        t('covers' in reasons[0] and 'of its width on a text line' in reasons[1] and 'line boxes tall' in reasons[2] and reasons[3] == 'sits on no text', 'mark fit: each failure says what is wrong (%s)' % ' | '.join(x[:34] for x in reasons))

        # ---- highlight fit: a marker over a table row, whose cells an engine reports as separate lines
        cells = [(60, 'North'), (400, '1,204'), (680, '87.2%'), (960, 'over target')]
        tim, ttruth = _draw([(x_, 100, s_, 15) for x_, s_ in cells] + [(x_, 132, s_, 15) for x_, s_ in [(60, 'Coastal'), (400, '1,088'), (680, '88.9%'), (960, 'over target')]]
                            + [(60, 220, 'late = log.filter(status)', 15), (330, 220, 'groupBy(region).count()', 15),
                               (60, 64, 'Late deliveries by region in the last week of the quarter, for every carrier', 15)])      # a full line above the table
        tg_, TL_ = np.asarray(tim, dtype=np.int16), text_lines(ttruth)
        c0, c1, c3 = ttruth[0]['box'], ttruth[1]['box'], ttruth[3]['box']
        row = [c0[0] - 4, c0[1] - 3, c3[0] + c3[2] - c0[0] + 8, max(c0[3], c3[3]) + 6]
        h0, h1 = ttruth[8]['box'], ttruth[9]['box']
        cases = [('a marker over a whole table row of four cells', row, True),
                 ('a marker over the first three cells', [row[0], row[1], ttruth[2]['box'][0] + ttruth[2]['box'][2] - row[0] + 4, row[3]], True),
                 ('a marker over one cell', [c1[0] - 2, c1[1] - 2, c1[2] + 4, c1[3] + 4], True),
                 ('a marker over a line the engine split in two', [h0[0] - 2, h0[1] - 2, h1[0] + h1[2] - h0[0] + 4, max(h0[3], h1[3]) + 4], True),
                 ('a marker that straddles the gap between two columns', [c0[0] + c0[2] - 12, row[1], c1[0] + 12 - (c0[0] + c0[2] - 12), row[3]], False),
                 ('a marker that runs on past the last cell', [c3[0], row[1], c3[2] * 3, row[3]], False),
                 ('a row marker one row too low (between the rows)', [row[0], row[1] + 16, row[2], row[3]], False),
                 ('a marker over two rows', [row[0], row[1], row[2], 52], False)]
        t(len(TL_) == 11, 'row fit: the cells of a row stay separate lines, as an engine reports them (%d lines)' % len(TL_))
        bad = [(nm, fit_mark(r, TL_, tg_)) for nm, r, want in cases if fit_mark(r, TL_, tg_)[0] != want]
        t(not bad, 'row fit: 4 marks on a text row that must pass, 4 that must not %s' % (bad or ''))
        # one drawn line that an engine reports as two halves, 36 px apart; the marker covers the last word of one half
        # and the first word of the other, so most of its width is the space between them
        fw = sum(_draw([(60, 100, 'filter the late rows by', 16)])[1][0]['box'][i] for i in (0, 2))        # where the first half ends
        sim, struth = _draw([(60, 100, 'filter the late rows by', 16), (fw + 36, 100, 'id and week', 16)])
        sg, SL_ = np.asarray(sim, dtype=np.int16), text_lines([{'text': x['text'], 'box': x['box'], 'words': None} for x in struth])
        a_, b_ = struth[0]['words'][4]['box'], struth[1]['words'][0]['box']
        mid = [a_[0] - 2, struth[0]['box'][1] - 2, b_[0] + b_[2] - a_[0] + 4, struth[0]['box'][3] + 4]
        text_share = (a_[2] + b_[2]) / float(mid[2])
        t(len(SL_) == 2 and text_share < 0.6 and fit_mark(mid, SL_, sg)[0] and not fit_mark([mid[0], mid[1], mid[2] + 300, mid[3]], SL_, sg)[0],
          'row fit: a marker across the 36 px between the two halves of a split line is on one text line (%d %% of it lies on the two words); one that runs 300 px past the end is not' % round(100 * text_share))

        # ---- highlight fit: a row of a grid with drawn rules, 16 px between its cells, which an engine reports as one line
        from PIL import ImageDraw
        gcells, gx = [['North', '1,204', '87.2%', 'over target'], ['Coastal', '1,088', '88.9%', 'over target'], ['Central', '944', '91.0%', 'on target']], [60]
        for j in range(3):
            gx.append(gx[-1] + max(_draw([(0, 0, r_[j], 15)], size=(400, 60))[1][0]['box'][2] for r_ in gcells) + 16)
        gim, gtruth = _draw([(gx[j], 100 + 32 * i, r_[j], 15) for i, r_ in enumerate(gcells) for j in range(4)], size=(1400, 400))
        for j in range(1, 4):                             # a 1 px rule in every gap, the whole height of the table
            ImageDraw.Draw(gim).line([(gx[j] - 8, 92), (gx[j] - 8, 187)], fill=204, width=1)
        gg, gl = np.asarray(gim, dtype=np.int16), []
        for i in (0, 4, 8):
            cs = gtruth[i:i + 4]
            x0_, y0_ = min(c['box'][0] for c in cs), min(c['box'][1] for c in cs)
            gl.append({'text': ' '.join(c['text'] for c in cs), 'box': [x0_, y0_, max(c['box'][0] + c['box'][2] for c in cs) - x0_, max(c['box'][1] + c['box'][3] for c in cs) - y0_],
                       'words': [w for c in cs for w in c['words']], 'px': 15})
        mid, c1, c2 = gl[1]['box'], gtruth[5]['box'], gtruth[6]['box']
        for label, lines in (('word boxes', gl), ('padded line boxes', _loose(gl))):
            GL = text_lines(lines)
            cases = [('the whole row', [mid[0] - 3, mid[1] - 3, mid[2] + 6, mid[3] + 6], True),
                     ('two of its cells', [c1[0] - 3, mid[1] - 3, c2[0] + c2[2] - c1[0] + 6, mid[3] + 6], True),
                     ('one cell', [c1[0] - 3, mid[1] - 3, c1[2] + 6, mid[3] + 6], True),
                     ('the rect --find gives for the row', locate(gg, GL, gl[1]['text'])['r'], True),
                     ('half a row too low', [mid[0] - 3, mid[1] + 13, mid[2] + 6, mid[3] + 6], False),
                     ('two rows tall', [mid[0] - 3, mid[1] - 3, mid[2] + 6, mid[3] + 38], False)]
            bad = [(nm, fit_mark(r, GL, gg)) for nm, r, want in cases if fit_mark(r, GL, gg)[0] != want]
            em_ = measure(gg, GL[1]['box'], GL[1]['text'])['em']
            t(not bad and abs(em_ - 15) <= 2.0, 'ruled grid, %s: 4 marks on a row crossed by cell rules that must pass, 2 that must not; its type is read from the glyphs, not the rules (%.1f for 15 px) %s' % (label, em_, bad or ''))

        # ---- highlight fit: boxes
        for label, lines in (('word boxes', truth), ('padded line boxes', _loose(truth))):
            L = text_lines(lines)
            b0 = locate(grey, L, 'Open orders 412', box=True)['r']
            l2, w2 = truth[1]['box'], dict((w['text'], w['box']) for w in truth[1]['words'])
            gap = (w2['commercial'][0] + w2['commercial'][2] + w2['accounts'][0]) / 2.0
            mid = w2['accounts'][0] + w2['accounts'][2] / 2.0
            cases = [('the rect --find --box gives', b0, []),
                     ('around one line of a paragraph', [l2[0] - 7, l2[1] - 7, l2[2] + 8, l2[3] + 8], []),
                     ('ending in the gap between two words', [l2[0] - 7, l2[1] - 7, gap - 4.5 - (l2[0] - 7), l2[3] + 8], []),
                     ('its top edge through the letters', [l2[0] - 7, l2[1] + 4, l2[2] + 8, 40], ['top']),
                     ('its bottom edge through the letters', [l2[0] - 7, l2[1] - 30, l2[2] + 8, 30 + 4], ['bottom']),
                     ('its right edge through a word', [l2[0] - 7, l2[1] - 7, mid - 4.5 - (l2[0] - 7), l2[3] + 8], ['right']),
                     ('its left edge through a word', [mid - 1.5, l2[1] - 7, 200, l2[3] + 8], ['left'])]
            bad = [(nm, box_cuts(r, L, grey)) for nm, r, want in cases if sorted(set(e for e, _ in box_cuts(r, L, grey))) != want]
            t(not bad, 'box fit, %s: 3 outlines clear of text, 4 that cut a line %s' % (label, bad or ''))

        # ---- --find --box: the outline it prints is one the row passes, whatever stands beside the words
        para = ['Run the remaining morning queue by region', 'Put every plan through the duty manager again', 'Use the spare hours for the follow up calls', 'Typography jumps quickly past the gaps']
        pim, ptruth = _draw([(60, 60 + 24 * i, s_, 20) for i, s_ in enumerate(para)], size=(1400, 260))          # 20 px type, 24 px from line to line: leading 1.2
        fb = _draw([(100, 100, '412', 32)], size=(1200, 260))[1][0]['box']
        fim, ftruth = _draw([(100, 100, '412', 32), (fb[0] + fb[2] + 8, 117, 'late orders', 14)], size=(1200, 260))       # a figure, a smaller label 8 px beside it: two lines to an engine
        pg_, fg_ = np.asarray(pim, dtype=np.int16), np.asarray(fim, dtype=np.int16)
        for label, lo in (('word boxes', list), ('padded line boxes', _loose)):
            L, PL, FL = [text_lines(lo(x_)) for x_ in (truth, ptruth, ftruth)]
            got = [('a word inside a line', locate(grey, L, 'morning', box=True), L, grey), ('a figure that ends a line', locate(grey, L, '40,862', box=True), L, grey),
                   ('one line of a paragraph at leading 1.2', locate(pg_, PL, para[1], box=True), PL, pg_), ('a word of that paragraph', locate(pg_, PL, 'duty', box=True), PL, pg_),
                   ('a figure with a smaller label 8 px beside it', locate(fg_, FL, '412', box=True), FL, fg_)]
            bad = [(nm, g_ and g_['r'], g_ and box_cuts(g_['r'], L_, im_)) for nm, g_, L_, im_ in got if g_ is None or 'cuts' in g_ or box_cuts(g_['r'], L_, im_)]
            t(not bad, '--find --box, %s: the outline around a word of a line, a figure that ends one, a paragraph line at leading 1.2, a word of it, and a figure with a label beside it cuts no text %s' % (label, bad or ''))
            ln_ = [l for l in L if l['text'] == 'Open orders 412'][0]
            mm = measure(grey, ln_['box'], ln_['text'])
            sp, pad_ = word_spans(grey, ln_, mm), max(6.0, 0.4 * mm['em'])
            want = [int(round(v)) for v in (sp[0][1] - pad_ - 3.0, mm['top'] - pad_ - 3.0, sp[-1][2] - sp[0][1] + 2 * pad_, (EM['tall'] + EM['deep']) * mm['em'] + 2 * pad_)]
            t(locate(grey, L, 'Open orders 412', box=True) == {'r': want, 'line': 'Open orders 412', 'em': round(mm['em'], 1)}, '--find --box, %s: words that stand alone keep the full margin of max(6 px, 0.4 type sizes) on every side' % label)
        tb, off_ = _draw([(60, 60, 'total', 20)], size=(600, 140))[1][0]['box'], _draw([(0, 60, 'limit', 20)], size=(600, 140))[1][0]['box'][0]
        dim, dtruth = _draw([(60, 60, 'total', 20), (tb[0] + tb[2] + 1 - off_, 60, 'limit', 20)], size=(600, 140))       # two words whose ink is 1 px apart: no room for the 3 px outline
        db, dg_ = dtruth[1]['box'], np.asarray(dim, dtype=np.int16)
        DL = text_lines([{'text': 'total limit', 'box': [tb[0], min(tb[1], db[1]), db[0] + db[2] - tb[0], max(tb[1] + tb[3], db[1] + db[3]) - min(tb[1], db[1])], 'words': dtruth[0]['words'] + dtruth[1]['words']}])
        tight = locate(dg_, DL, 'limit', box=True)
        t(db[0] - (tb[0] + tb[2]) == 1 and tight is not None and 'left' in (tight.get('cuts') or []) and 'left' in [e for e, _ in box_cuts(tight['r'], DL, dg_)],
          '--find --box: where the text leaves no room for an outline the result names the edge that still cuts (%s)' % (tight and tight.get('cuts')))

        # ---- the gate on a project: marks and a box read from the camera report
        page_p = os.path.join(tmp, 'p1', 'broll', 'nb', 'page.jpg')
        os.makedirs(os.path.dirname(page_p))
        im.convert('RGB').save(page_p, quality=95)
        STUB[os.path.normpath(page_p)] = truth

        def project(name, highlights, items=(), policy='locked'):
            d = os.path.join(tmp, name)
            os.makedirs(os.path.join(d, 'out'), exist_ok=True)
            json.dump({'policy': policy, 'shots': []}, open(os.path.join(d, 'out', 'camera_curves.json'), 'w'))
            json.dump({'policy': {'name': policy}, 'lint': {'policy': policy, 'items': list(items)}, 'highlights': highlights}, open(os.path.join(d, 'out', 'camera_report.json'), 'w'))
            return {'project': d, 'cfg': {'name': 'film', 'product_camera': policy}, 'qa': {}}
        hl = lambda i, kind, r, **kw: dict({'shot': 'nb@4.00', 'clip': 'nb', 'id': i, 'kind': kind, 'space': 'doc', 'rects': [r], 't0': 5.0, 't1': 8.0, 'k': 0.66667, 'origin': [0, 0], 'w': 1400}, **kw)
        L = text_lines(truth)
        good = [hl('queue', 'mark', m0), hl('fig', 'mark', locate(grey, L, '40,862')['r']), hl('orders', 'box', locate(grey, L, 'Open orders 412', box=True)['r']),
                hl('row', 'row', [0, 0, 10, 10]), hl('queue', 'mark', m0, shot='nb@9.00'), hl('gone', 'mark', [0, 0, 5, 5], dropped='under 0.2 s')]
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good), backend=_Stub()))
        t(R['highlight fit'][0] and '2 mark rect(s) on their text line, 1 box(es) clear of text (stub)' in R['highlight fit'][1], 'run: honest highlights pass, each checked once (%s)' % R['highlight fit'][1])
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good + [hl('low', 'mark', [m0[0], m0[1] + 12, m0[2], m0[3]]), hl('cut', 'box', [53, 133, 400, 40])]), backend=_Stub()))
        t(not R['highlight fit'][0] and "mark 'low' (nb) covers" in R['highlight fit'][1] and "box 'cut' (nb): its top edge cuts the line" in R['highlight fit'][1] and 'queue' not in R['highlight fit'][1],
          'run: a misplaced mark and a cutting box fail, by name (%s)' % R['highlight fit'][1][:150])
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good), backend='none'))
        t(R['highlight fit'][0] and R['highlight fit'][1].startswith('warn: no OCR engine') and '3 mark / box' in R['highlight fit'][1], 'run: no engine -> pass with warn: (%s)' % R['highlight fit'][1][:80])
        stacked = [{'shot': 'nb@4.00#0', 'level': 'FAIL', 'rule': 'highlights stacked', 'detail': '3 highlights at once from 6.00 s (a, b, c): at most 2'}]
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good, stacked), backend='none'))
        t(not R['highlight fit'][0] and 'highlights stacked' in R['highlight fit'][1], 'run: three highlights at once fail with or without an engine')
        R = dict((n, (o, d)) for n, o, d in run(project('p1', [hl('row', 'row', [0, 0, 10, 10]), hl('ln', 'line', m0)]), backend=_Stub()))
        t(R['highlight fit'] == (True, 'no mark or box highlight to check (2 highlight(s) of other kinds)'), 'run: no mark or box -> pass with a note')
        lost = hl('late', 'mark', m0, shot=None, dropped='its cue is spoken while no shot shows clip nb')
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good + [lost]), backend=_Stub()))
        t(R['highlight fit'][0] and "warn: 1 highlight(s) never show" in R['highlight fit'][1] and "'late' (nb)" in R['highlight fit'][1] and '2 mark rect(s)' in R['highlight fit'][1],
          'run: a highlight that is drawn in no shot is a warning on the row (%s)' % R['highlight fit'][1][-110:])
        broken = [{'shot': '*', 'level': 'FAIL', 'rule': 'highlight invalid', 'detail': "'x' (mark) on clip nb: it has no rect"}]
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good, broken), backend=_Stub()))
        t(not R['highlight fit'][0] and 'highlight invalid' in R['highlight fit'][1] and 'no rect' in R['highlight fit'][1], 'run: a highlight the lane cannot draw fails the row')
        reversed_ = [{'shot': 'nb@4.00#0', 'level': 'FAIL', 'rule': 'highlight reversed', 'detail': "'x' (box) on clip nb: it ends before it starts: its `until` word (nb, counts) ends it at 9.20 s and its cue starts it at 10.30 s"}]
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good, reversed_), backend=_Stub()))
        t(not R['highlight fit'][0] and 'highlight reversed' in R['highlight fit'][1] and 'ends before it starts' in R['highlight fit'][1], 'run: a highlight that ends before it starts fails the row')
        gone = hl('x', 'box', [53, 133, 400, 40], t0=10.3, t1=9.2, dropped='it ends before it starts', invalid=True, reversed=True)
        R = dict((n, (o, d)) for n, o, d in run(project('p1', good + [gone], reversed_), backend=_Stub()))
        t(not R['highlight fit'][0] and "box 'x'" not in R['highlight fit'][1] and 'never show' not in R['highlight fit'][1], 'run: the reversed row of the report is neither read against the text nor listed as off its shot')
        t(fit_mark([10, 10, 0, 20], L, grey) == (False, 'has no width or no height', ''), 'mark fit: a rect with no width is not divided by')
        R = dict((n, (o, d)) for n, o, d in run(project('p2', [hl('queue', 'mark', m0)]), backend=_Stub()))
        t(not R['highlight fit'][0] and 'broll/nb/page.jpg is missing' in R['highlight fit'][1], 'run: a highlight whose clip picture is missing fails')
        R = run({'project': os.path.join(tmp, 'p1'), 'cfg': {'name': 'film'}, 'qa': {}}, backend=_Stub())
        t(all(o and 'not configured - skipped' in d for _, o, d in R) and [n for n, _, _ in R] == GATE_NAMES, 'run: no product_camera key -> both rows skipped')
        R = dict((n, (o, d)) for n, o, d in run({'project': os.path.join(tmp, 'none'), 'cfg': {'product_camera': 'locked'}, 'qa': {}}, backend=_Stub()))
        t(not R['highlight fit'][0] and 'cannot be rebuilt' in R['highlight fit'][1], 'run: a configured policy with no camera report fails')
        half = os.path.join(tmp, 'p3', 'broll', 'nb', 'page.jpg')
        os.makedirs(os.path.dirname(half))
        im.resize((700, 350), Image.LANCZOS).convert('RGB').save(half, quality=95)
        STUB[os.path.normpath(half)] = [{'text': x['text'], 'box': [v / 2.0 for v in x['box']], 'words': None} for x in truth]
        R = dict((n, (o, d)) for n, o, d in run(project('p3', [hl('queue', 'mark', m0), hl('low', 'mark', [m0[0], m0[1] + 12, m0[2], m0[3]])]), backend=_Stub()))
        t(not R['highlight fit'][0] and "'low'" in R['highlight fit'][1] and "'queue'" not in R['highlight fit'][1], 'run: a clip saved at half width is read in its own pixels (%s)' % R['highlight fit'][1][:70])

        # ---- claims: what is looked for, and when
        t(numbers_in('Three regions are over target') == [('3', 0)] and numbers_in('nearly forty-one thousand parcels') == [('41000', 1)] and numbers_in('one hundred and five orders') == [('105', 0)]
          and numbers_in('up sixty-three percent, to 40,862.') == [('63', 1), ('40,862', 4)] and numbers_in('four point five days') == [('4.5', 0)] and numbers_in('in twenty twenty-six') == [('2026', 1)]
          and numbers_in('One notebook, one question') == [] and numbers_in('rows three, five and nine') == [('3', 1), ('5', 2), ('9', 4)] and numbers_in('63% by 14:30') == [('63', 0), ('14:30', 2)],
          'numbers_in: digits and number words, a lone "one" is not a figure')
        pm = lambda nd, s: bool(needle_pattern(nd).search(s))
        t(pm('40862', '40,862 parcels') and pm('40,862', 'total 40862') and pm('40,862', '40.862') and pm('40,862', '40 862') and not pm('40,862', '140,862') and not pm('40,862', '40,8620')
          and pm('3', 'target: 3') and not pm('3', '2023') and not pm('3', '3.5 days') and not pm('3', 'v3') and pm('0.63', 'hit rate 0,63') and not pm('0.63', '0.635')
          and pm('105', 'l05 orders') and pm('Open orders', 'open  0rders') and not pm('Open orders', 'reopen orders'),
          'needle_pattern: separators and look-alike glyphs are tolerated, a longer number or word is not a match')
        claims = {'claims': [{'id': 'regions_over_target', 'phrase': 'Three regions are over target', 'source': 'the notebook output'},
                             {'id': 'parcels_sorted', 'phrase': 'nearly forty-one thousand parcels', 'shown': '40,862', 'source': 'the answer card'},
                             {'phrase': 'Acme is a fictional company', 'source': 'the title card'}, {'id': 'ghost', 'phrase': 'forty-two late orders', 'source': 'never narrated'}]}
        tg = claim_targets(claims)
        t([(x['id'], x['kind'], x['needles'], x['word']) for x in tg] == [('regions_over_target', 'figure', ['3'], 0), ('parcels_sorted', 'shown', ['40,862'], 1),
                                                                         ('acme_is_a_fictional_company', 'phrase', ['Acme is a fictional company'], 0), ('ghost', 'figure', ['42'], 0)], 'claim_targets: shown, figure and phrase claims')
        nb = lambda v: [(x['kind'], x['needles']) for x in claim_targets({'claims': [{'phrase': 'Three regions are over target', 'shown': v}]})]
        t(nb('3') == nb(3) == nb(3.0) == [('shown', ['3'])] and nb(2.5) == [('shown', ['2.5'])] and nb(0) == [('shown', ['0'])] and nb(['40,862', 41000, 3.0, True]) == [('shown', ['40,862', '41000', '3'])]
          and nb(10 ** 400) == [('shown', [str(10 ** 400)])] and nb(True) == nb(None) == nb({'text': '3'}) == nb(float('nan')) == nb(float('inf')) == nb([]) == nb('') == [('figure', ['3'])],
          'claim_targets: "shown" typed as a number is read as its digits; true, null, an object or a number that is no figure is no "shown"')
        words = {'nb': [{'w': 'Three', 't': 0.5}, {'w': 'regions', 't': 0.9}, {'w': 'are', 't': 1.3}, {'w': 'over', 't': 1.5}, {'w': 'target.', 't': 1.8}],
                 'sort': [{'w': 'Nearly', 't': 0.2}, {'w': 'forty', 't': 0.6}, {'w': 'one', 't': 0.9}, {'w': 'thousand', 't': 1.2}, {'w': 'parcels.', 't': 1.6}],
                 'title': [{'w': 'Acme', 't': 0.1}, {'w': 'is', 't': 0.4}, {'w': 'a', 't': 0.5}, {'w': 'fictional', 't': 0.6}, {'w': 'company.', 't': 1.0}]}
        phases = [{'name': 'nb', 'start': 0.5, 'dur': 3.0}, {'name': 'sort', 'start': 4.5, 'dur': 3.0}, {'name': 'title', 'start': 8.2, 'dur': 1.5}]
        sp = [spoken_at(x, words, phases) for x in tg]
        t(sp[0] == (1.0, 0.5, 3.5, 'nb') and sp[1] == (5.1, 4.5, 7.5, 'sort') and sp[2][3] == 'title' and sp[3] is None, 'spoken_at: the cue is the word that carries the figure, also when the voice splits a hyphenated word (%s)' % (sp[:2],))
        sp2 = spoken_at(tg[1], None, phases, {'sort': 'Nearly forty-one thousand parcels.'})
        t(sp2 and abs(sp2[0] - (4.5 + 3.0 * 6 / 29.0)) < 1e-6, 'spoken_at: without word times the cue is placed by its position in the phase text')
        # v5.3: words are compared as the scene compares them (lib/timeline.js norm), so a claim written in a script
        # without Latin letters is found on its own token; the 5.2 form of such a phrase was empty and it read as not narrated
        jw = {'risk': [{'w': '\u4e0a\u5468', 't': 0.2}, {'w': '\u56db\u5341\u4e8c\u53f0\u3001', 't': 0.8}, {'w': '\u53d8\u538b\u5668', 't': 1.5}]}
        sj = spoken_at({'phrase': '\u56db\u5341\u4e8c\u53f0', 'word': 0}, jw, [{'name': 'risk', 'start': 10.0, 'dur': 4.0}])
        t(sj == (10.8, 10.0, 14.0, 'risk') and _norm('Target.') == 'target' and _norm('40,862') == '40862' and _norm('\uff14\uff10') == '40',
          'spoken_at: a claim in another script lands on the token that says it; an ASCII word compares as before (%s)' % (sj,))

        # ---- claim legible on a delivered film (1280x720: 13 px type is 19.5 px at 1080p)
        a_im, a_truth = _draw([(100, 100, 'Acme Console Part 3', 30), (100, 300, 'regions over target: 3', 13), (100, 420, 'late deliveries by region', 20)], size=(1280, 720))
        b_im, b_truth = _draw([(100, 300, 'Parcels 40,862', 30), (100, 420, 'next supplier run', 20)], size=(1280, 720))
        c_im, _ = _draw([(300, 320, 'Acme is a fictional company', 36, 230)], size=(1280, 720), bg=20)
        film = _film(tmp, [a_im, b_im, c_im])
        if film is None:
            print('  SKIP  ffmpeg is not available: the delivered-film cases did not run')
        else:
            for tt in (1.4, 2.0):
                STUB[('film', tt)] = a_truth
            for tt in (5.5, 6.0):
                STUB[('film', tt)] = b_truth
            fig = a_truth[1]['words'][3]['box']
            d = os.path.join(tmp, 'film1')
            os.makedirs(os.path.join(d, 'out'))
            json.dump(claims, open(os.path.join(d, 'claims.json'), 'w'))
            json.dump({'policy': 'locked', 'shots': []}, open(os.path.join(d, 'out', 'camera_curves.json'), 'w'))
            json.dump({'policy': {'name': 'locked'}, 'lint': {'policy': 'locked', 'items': []},
                       'highlights': [{'shot': 'a@0.00', 'clip': 'a', 'id': 'fig', 'kind': 'mark', 'space': 'source', 'rects': [[0, 0, 1, 1]], 't0': 0.9, 't1': 3.9,
                                       'stage': [[fig[0] - 3, fig[1] - 3, fig[2] + 6, fig[3] + 6]]}]}, open(os.path.join(d, 'out', 'camera_report.json'), 'w'))
            TL = {'total': 9.7, 'phases': phases, 'shots': [{'clip': 'a', 't0': 0.0, 't1': 4.0}, {'clip': 'b', 't0': 4.0, 't1': 8.0}]}
            ctx = {'project': d, 'film': film, 'dur': 12.0, 'timeline': TL, 'cfg': {'name': 'film', 'product_camera': 'locked'}, 'qa': {}, 'words': words, 'claims_json': os.path.join(d, 'claims.json')}
            o, det = dict((n, (o, d_)) for n, o, d_ in run(ctx, backend=_Stub()))['claim legible']
            rep = json.load(open(os.path.join(d, 'out', 'qa', 'claim_legible.json'), encoding='utf-8'))
            by = dict((r['id'], r) for r in rep['claims'])
            t(o and det.startswith('warn: 1 claim(s) under the 28 px floor: regions_over_target') and 'allow_push' in det and 'quiet label' in det, 'legible: a 13 px figure the marker points at warns, with the remedies a locked camera allows (%s)' % det[:110])
            t(by['regions_over_target']['verdict'] == 'small' and 17.5 <= by['regions_over_target']['px_1080'] <= 21.5 and abs(by['regions_over_target']['px_phone'] - by['regions_over_target']['px_1080'] * 0.1875) < 0.06
              and by['parcels_sorted']['verdict'] == 'ok' and 43 <= by['parcels_sorted']['px_1080'] <= 47 and by['acme_is_a_fictional_company']['verdict'] == 'spoken over a card' and by['ghost']['verdict'] == 'not spoken',
              'legible: the report has px at 1080p and on a phone, and says why a claim was not read (%s)' % [(r['id'][:7], r['verdict'], r.get('px_1080')) for r in rep['claims']])
            bom = os.path.join(d, 'claims_bom.json')
            with open(bom, 'w', encoding='utf-8-sig') as f_:
                json.dump({'claims': [dict(claims['claims'][0], shown=3)] + claims['claims'][1:]}, f_)
            o2, det2 = dict((n, (o_, d_)) for n, o_, d_ in run(dict(ctx, claims_json=bom), backend=_Stub()))['claim legible']
            by2 = dict((r['id'], r) for r in json.load(open(os.path.join(d, 'out', 'qa', 'claim_legible.json'), encoding='utf-8'))['claims'])
            t(o2 and det2 == det and by2['regions_over_target'].get('kind') == 'shown' and by2['regions_over_target'].get('looked_for') == ['3'],
              'legible: a claims.json that starts with a byte order mark and types "shown" as a bare number is read like the quoted figure, not a crash (%s)' % det2[:50])
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, qa={'claim_legible': {'fail': True}}), backend=_Stub()))['claim legible']
            t(not o and '1 claim(s) under' in det, 'legible: it fails only when qa.json asks for it')
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, qa={'claim_legible': {'floor_pct': 1.5}}), backend=_Stub()))['claim legible']
            t(o and 'warn' not in det and '2 of 4 claim(s) read' in det and 'floor 16 px' in det, 'legible: the floor is configurable (%s)' % det)
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, cfg={'name': 'film', 'product_camera': 'establish-push'}, qa={'claim_legible': {}}), backend=_Stub()))['claim legible']
            t(o and 'one push onto the figure' in det and 'allow_push' not in det, 'legible: an establish-push film is offered a push')
            os.remove(os.path.join(d, 'out', 'camera_report.json'))
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, cfg={'name': 'film'}, qa={'claim_legible': {}}), backend=_Stub()))['claim legible']
            t(o and det.startswith('warn: 1 claim(s) under the 28 px floor: regions_over_target'), 'legible: with no highlight the reading beside the claim\'s own words counts, not the larger "3" of a heading (%s)' % det[:80])
            o, det = dict((n, (o, d_)) for n, o, d_ in run(ctx, backend='none'))['claim legible']
            rep = json.load(open(os.path.join(d, 'out', 'qa', 'claim_legible.json'), encoding='utf-8'))
            t(o and det.startswith('warn: no OCR engine') and sorted(r['verdict'] for r in rep['claims']) == ['not read', 'not read', 'not spoken', 'spoken over a card'],
              'legible: no engine -> pass with warn:, and the report says the claims were not read (not what an earlier run measured)')
            R = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, cfg={'name': 'film'}), backend=_Stub()))
            t(R['claim legible'] == (True, SKIP), 'legible: no product_camera key and no claim_legible block -> skipped')
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, film=os.path.join(tmp, 'nope.mp4')), backend=_Stub()))['claim legible']
            t(not o and det == 'film not found', 'legible: a missing film fails')
            o, det = dict((n, (o, d_)) for n, o, d_ in run(dict(ctx, words=None, timeline={'phases': phases}), backend=_Stub()))['claim legible']
            t(o and 'no narration timing' in det, 'legible: no word times and no phase text -> pass with warn:')

        # ---- end to end: rects read off the clip pictures (--find), written into shots.js, built by camera.js, gated
        if not shutil.which('node') or not CPG._lib_dir():
            print('  SKIP  node or the libs are not available: the end-to-end case did not run')
        else:
            pg, pg_truth = _draw([(20, 1034, 'filter the late deliveries by region and week', 20), (20, 1062, 'then count them for every region', 20),
                                  (20, 1654, 'regions over target: 3 of 12 this week', 22)], size=(1400, 2420))
            an, an_truth = _draw([(548, 455, '3', 56), (640, 478, 'regions over target', 22)], size=(1920, 1080))
            gp, ga = np.asarray(pg, dtype=np.int16), np.asarray(an, dtype=np.int16)
            r1, r2 = locate(gp, text_lines(pg_truth), 'late deliveries by region')['r'], locate(gp, text_lines(pg_truth), 'regions over target: 3')['r']
            rb = locate(ga, text_lines(an_truth), '3', box=True, border=3.0)['r']

            def build(name, rects):
                shots = CPG._SHOTS_LOCKED.replace('[16, 1030, 400, 26]', str(rects[0])).replace('[16, 1650, 520, 30]', str(rects[1])).replace('[540, 452, 52, 63]', str(rects[2]))
                dd = CPG._project(tmp, name, shots, {'name': 'film', 'product_camera': 'locked'})
                for clip, fn, img, tr in (('nb', 'page.jpg', pg, pg_truth), ('answer', 'f_001.jpg', an, an_truth)):
                    p = os.path.join(dd, 'broll', clip, fn)
                    os.makedirs(os.path.dirname(p), exist_ok=True)
                    img.convert('RGB').save(p, quality=95)
                    STUB[os.path.normpath(p)] = tr
                return dict((n, (o, d_)) for n, o, d_ in run({'project': dd, 'cfg': {'name': 'film', 'product_camera': 'locked'}, 'qa': {'claim_legible': {}}}, backend=_Stub()))
            R = build('e2e', [r1, r2, rb])
            t(R['highlight fit'][0] and '2 mark rect(s) on their text line, 1 box(es) clear of text' in R['highlight fit'][1], 'end to end: rects from --find pass through shots.js, camera.js and the gate (%s)' % R['highlight fit'][1])
            t(R['claim legible'][0] and 'no claims.json' in R['claim legible'][1], 'end to end: a project with no claims.json has nothing to read')
            R = build('e2e_low', [[r1[0], r1[1] + 14, r1[2], r1[3]], r2, [rb[0], rb[1] + 30, rb[2], rb[3]]])
            t(not R['highlight fit'][0] and "mark 'flt' (nb)" in R['highlight fit'][1] and "box 'fig' (answer)" in R['highlight fit'][1] and "'late'" not in R['highlight fit'][1],
              'end to end: the same edit with a mark and a box moved off their text fails, by name (%s)' % R['highlight fit'][1][:120])

        # ---- the engine of this machine, when there is one: the same sizes from a real reading
        G['ocr_lines'] = real_ocr
        be, why = _backend('winocr')
        if be is None:
            print('  SKIP  no fast OCR engine on this machine (%s): the real-engine case did not run' % str(why)[:50])
        else:
            im, truth = _draw([(700, 60, 'Total 412', 14), (700, 140, 'Total 412', 24), (700, 240, 'Total 412', 40)], size=(1400, 400))
            grey = np.asarray(im, dtype=np.int16)
            L = text_lines(ocr_lines(be, im.convert('RGB')))
            got = []
            for x in truth:
                near = [l for l in L if abs(l['box'][1] - x['box'][1]) < x['px']]
                f = find_on_frame(grey, near, ['412'])
                got.append(round(f['px'], 1) if f else None)
            if None in got:
                print('  SKIP  the engine did not read every line (%s): nothing to compare' % got)
            else:
                t(all(abs(g - x['px']) <= 2.0 for g, x in zip(got, truth)), 'real engine (%s): a figure at 14, 24 and 40 px is measured as %s px' % (be.name, got))
    finally:
        G['ocr_lines'] = real_ocr
        shutil.rmtree(tmp, ignore_errors=True)
    t(not os.path.exists(tmp), 'the temporary folder is removed')
    print('highlight_gate selftest %s  (%.1f s)' % ('PASS' if ok else 'FAIL', time.time() - T0))
    return 0 if ok else 1


def _project_ctx(proj, film=None):
    def load(rel, default=None):
        p = os.path.join(proj, rel)
        try:
            with open(p, encoding='utf-8') as f:
                return json.load(f)
        except (OSError, ValueError):
            return default
    cfg = load('film.json', {})
    name = cfg.get('name', 'film')
    film = film or os.path.join(proj, cfg.get('output', 'out/%s.mp4' % name))
    dur = 0.0
    if os.path.exists(film):
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', film], capture_output=True, text=True)
        try:
            dur = float(r.stdout.strip())
        except ValueError:
            dur = 0.0
    return {'project': proj, 'film': film, 'dur': dur, 'cfg': cfg, 'qa': load('qa.json', {}), 'timeline': load('out/timeline.json', {}), 'name': name,
            'vo_phases': load('vo/%s_phases.json' % name), 'words': load('vo/%s_words.json' % name)}


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if '--find' in sys.argv:
        sys.exit(find_cli([a for a in sys.argv[1:] if a != '--find']))
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if not a or not os.path.isdir(a[0]):
        print(__doc__)
        sys.exit(2)
    code = 0
    for name_, ok_, detail_ in run(_project_ctx(os.path.abspath(a[0]), a[1] if len(a) > 1 else None)):
        print('  %-18s %s  %s' % (name_, 'PASS' if ok_ else 'FAIL', detail_))
        code = code or (0 if ok_ else 1)
    sys.exit(code)
