# -*- coding: utf-8 -*-
"""name_scrub.py - blur one name wherever the footage shows it, and only its letters (v5.3, generic cut).

    python tools/name_scrub.py [--project DIR] [clip ...]     read the clips, write the plan to out/name_scrub.json
    python tools/name_scrub.py --apply [clip ...]             the same, then merge the plan into clips.json (.bak kept)
    python tools/name_scrub.py --verify [clip ...]            read the footage as it is on disk now and report every
                                                              place where a term can still be read
    python tools/name_scrub.py --reset [clip ...]             take this tool's entries out of clips.json again
    python tools/name_scrub.py --selftest
    options: --terms FILE (one term a line)  --term "Acme Air" (repeatable)  --backend auto|fast|winocr|rapidocr
             --cache DIR (default out/name_scrub_cache)  --no-cache  --step SECONDS  --invert auto|always|never
             --out FILE  --full-text (print the terms and what was read, on the console only)  --json
    exit 0 ok, 1 findings (a name that stays readable, a stale entry, a clip that could not be read), 2 usage (no
    project, no clips.json, no term, no text engine)

A film made for one customer is shown again without the customer's name. The name sits inside the product's own
screens: a workspace called acme_air_orders, a catalog, a breadcrumb, a typed question. This tool finds every place a
recorded clip shows a term of the never-on-screen list and writes blur entries for clips.json that cover the letters
of the term and nothing else: "acme_air_orders" becomes a soft patch followed by "_orders". extract_clips.py bakes the
entries into the frames, so the blur rides every camera move and every scroll of the film.

The terms are the never-on-screen list (gates/name_scan_gate.py load_terms: qa.json "never_on_screen", BRIEF.md
"## Never on screen", the leak gate's deny terms) plus --terms / --term. How a term is matched (word, inside, near)
and the look-alike words in qa.json name_scan.allow are that gate's too: what the gate fails on, this tool blurs.

METHOD
  1. Distinct screens. Every frame of a seq is reduced to a 480 px grey thumbnail and compared, in cells of 10 x 10
     thumbnail pixels, with what has been read so far. No cell changed by more than 2.5 levels: the same screen,
     nothing is read. More than 2 % of the cells changed: a new screen, the whole frame is read. Fewer: a small
     change (a pointer, a typed word, a tooltip), and only the rows that changed are read, across the full width.
     While the picture keeps changing (a scroll) a read happens at most every `--step` seconds (0.2; 1.0 after a
     first read slower than 3 s) and when it stops changing. A still is one screen. A page is read once, and so is
     each of its chrome frames.
  2. Reading. gates/leak_gate.py's engine, the fast one first. With the fast engine a frame with a dark area of 8 %
     or more is read a second time with its colours inverted and the lines that are new are added (`--invert
     auto`; `always` does it on every frame and with either engine, `never` switches it off). Measured on 150 lines
     of light text on five dark grounds at 11 to 15 px: the second read added no line with the fast engine and one
     with the other, so it is cheap insurance and no more. What the engine read is kept in one file per take (the
     clip's source recording), keyed by the sha1 of the frame file, the engine and its version: a second run reads
     nothing again, and another term list or another cut of the same take reads only the frames it has not met
     (which frames are read depends on what is being followed).
  3. The exact span. Where the engine's own words spell the term and nothing else, their box is the span. Else the
     line's own rows are cut between glyphs: at every gap (columns with no ink), and inside a run of ink wider than
     a glyph and a half at its thinnest stretch (an underscore that joins two letters) or its palest column. The
     engine then reads crops of the line again: the largest left cut that still reads the term is where it
     starts, the smallest right cut is where it ends, and the two are pulled in one cut at a time while the crop
     between them still reads the term. A crop is read in two framings before it counts as "not the term". The
     span is the ink between the two cuts and 3 px each side, never past the gap to the next glyph. A term that
     cannot be read again from its own line gets a wider cover (the words it touches, or its share of the line
     and three characters each side) and is listed as `wide`; so is a span that is more than twice or less than
     half as wide as the term's share of the line.
  4. Following. Each occurrence keeps a small picture of itself and is looked for again on every later frame: where
     it was, where the scroll of the frame before would put it, then up and down by 64 px, then sideways by 8 px
     (a correlation of 0.75 counts as found). When the whole picture of it is not found, its upper and its lower
     half are tried, so a line that slides under a fixed header stays blurred while half of it shows. It is also
     looked for on the frames before the one it was read on. So the blur starts when the name scrolls in, moves
     with it and ends when it has left, and a read that missed the name on one screen does not let it through
     while its pixels are still there. A name that goes missing while the picture changes forces a read of that
     frame; one that is covered for a moment (a pointer) keeps its place for up to 5 frames.
  5. The entries. One blur per occurrence and run of frames: {"blur": [x, y, w, h, r], "frames": [a, b],
     "move": [[dx, dy], ...], "scrub": {"key": "<clip>"}} in clip px (doc px on a page, frame px for chrome, where
     "frames" is the number of the chrome frame). The box is the span, the line's rows and 15 % of their height
     above and below; the radius is the leak tools' rule, max(6, 0.45 x text height). `move` is there only on a
     run in which the box moves. `scrub.key` is a fingerprint of the clip's own definition and of the size of its
     recording: when the clip is re-cut or recorded again its entries are stale, --verify says so and the next
     --apply drops them (extract again and run --apply once more: the dropped ones were computed for other frames).
  6. The check. Before an entry is written the blurred line is read again; a term that still reads gets a larger
     box and radius, three times at most, and is reported if it still reads (exit 1). --verify reads the frames
     extract_clips.py wrote: every distinct screen, and the first, middle and last frame of every entry and the
     frames just outside it. The finished film is the gate's to read (gates/name_scan_gate.py).

MEASURED on this laptop with the fast engine: 308 rendered lines (seven fonts, 12 to 20 px, four colour schemes, the
term inside words, identifiers and addresses): the blur starts 0 to 4 px before the first letter's ink and ends
between 1 px inside and 5 px past the last letter's ink on 301 of 304 lines, with 13 crops a line; no line was
left readable. A 32-frame 1080p seq with a scroll and a wandering pointer: 5 frames read whole, 9 occurrences
followed, 19 s, 4 s on a second run. The other engine reads a whole frame in 10 to 40 s (about 0.4 s a line; 25 to
40 s for a dense frame of 66 lines); the method is the same.
What it does not see: a logo or any name that is a picture, text the engine cannot read (very small, very low
contrast, a script it does not know), and the narration: those are for a person and for the other checks.

WHAT TO RUN
    python extract_clips.py                      the frames, as they are
    python tools/name_scrub.py --apply           the plan, merged into clips.json
    python extract_clips.py                      the blur lands in the pixels
    python tools/name_scrub.py --verify          exit 1 while a term can still be read; then run --apply again:
                                                 it reads the blurred frames and adds what is still missing

Nothing here is sent anywhere. The plan and the reports hold no term and no recognised text (a term is written as its
first character and its length); the per-take cache does hold what the engine read, so keep out/ out of what you share.
"""
import hashlib, json, math, os, re, shutil, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
VERSION = 1
CELL = 10                                           # thumbnail pixels per cell
DEFAULTS = {'thumb_w': 480, 'cell_levels': 2.5, 'screen_cells': 0.02, 'step_s': 0.2, 'slow_step_s': 1.0, 'slow_read_s': 3.0,
            'search_y': 64, 'search_x': 8, 'match': 0.75, 'back_frames': 90, 'grace': 5,
            'pad_x': 3, 'pad_y': 0.15, 'radius_k': 0.45, 'min_radius': 6, 'dark': 0.08, 'ocr_width': 1920}


def _gate(name):
    """gates/<name>.py beside this tool, or the project's copy."""
    import importlib
    for d in (os.path.join(HERE, '..', 'gates'), os.path.join(os.getcwd(), 'gates')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, name + '.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module(name)
    raise ImportError('gates/%s.py not found' % name)


# ---------------------------------------------------------------- small geometry
def _iou(a, b):
    ix = max(0, min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0])); iy = max(0, min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1]))
    u = a[2] * a[3] + b[2] * b[3] - ix * iy
    return (ix * iy) / float(u) if u > 0 else 0.0


def _runs(mask):
    """[(a, b)] index runs where a 1-D boolean array is True, b exclusive."""
    import numpy as np
    m = np.concatenate(([0], np.asarray(mask, dtype=np.int8), [0]))
    edges = np.flatnonzero(np.diff(m))
    return [(int(a), int(b)) for a, b in zip(edges[0::2], edges[1::2])]


def radius_for(text_h):
    """the leak tools' rule (tools/mask_propose.py): a Gaussian of 0.45 x the text height, never under 6."""
    return max(DEFAULTS['min_radius'], int(math.ceil(DEFAULTS['radius_k'] * text_h)))


def blur_box(im, box, r):
    """one blur, the way extract_clips.py applies a frame-ranged entry: the box cut at the picture's edge, blurred, pasted back."""
    from PIL import ImageFilter
    x, y, w, h = [int(v) for v in box]
    x1, y1 = min(im.size[0], x + w), min(im.size[1], y + h); x, y = max(0, x), max(0, y)
    if x1 > x and y1 > y:
        im.paste(im.crop((x, y, x1, y1)).filter(ImageFilter.GaussianBlur(r)), (x, y))
    return im


def entry_box(entry, frame=None):
    """[x, y, w, h] of a blur entry on one frame, or None outside its range (the rule of extract_clips.py blur_at)."""
    x, y, w, h = [int(v) for v in entry['blur'][:4]]
    rng = entry.get('frames')
    if frame is not None and isinstance(rng, (list, tuple)) and len(rng) == 2:
        a, b = int(rng[0]), int(rng[1])
        if not a <= frame <= b:
            return None
        mv = entry.get('move')
        if isinstance(mv, (list, tuple)) and mv:
            dx, dy = mv[min(frame - a, len(mv) - 1)][:2]
            x, y = x + int(dx), y + int(dy)
    return [x, y, w, h]


# ---------------------------------------------------------------- the exact span of a term on its line
def glyph_cuts(strip, cw, pad=3):
    """Where a line can be cut between two glyphs: (cuts, hard, inked). `cuts` are x positions in the strip, both ends
    included. A hard cut is the middle of a stretch of columns with no ink: the gap between two glyphs. A soft cut
    is made only inside a run of ink wider than a glyph and a half, where glyphs touch: the middle of its thinnest
    stretch (an underscore or a hyphen that joins two letters), else its thinnest column. `hard` says which is
    which, `inked` whether a column holds ink. `strip` is the line's own rows as an (h, w, 3) array, `cw` the width
    of an average character. Ink is told from the ground by luma (colour bleeds across a gap in a JPEG, luma does
    not), by colour when the two have the same luma. A rule that runs along the whole strip (an underline, a border)
    is not ink. No cuts when there is no ink."""
    import numpy as np
    a = strip.astype(np.float32)
    h, w = a.shape[:2]
    none = ([], [], np.zeros(max(0, w), bool))
    if h < 3 or w < 3:
        return none
    luma = a[:, :, 0] * 0.299 + a[:, :, 1] * 0.587 + a[:, :, 2] * 0.114
    dev = np.abs(luma - np.median(luma))
    top = float(np.percentile(dev, 99.5))
    if top < 24:                                         # text and ground of the same brightness: tell them apart by colour
        dev = np.abs(a - np.median(a.reshape(-1, 3), axis=0)).max(axis=2)
        top = float(np.percentile(dev, 99.5))
        if top < 24:
            return none
    ink = dev > max(16.0, 0.4 * top)
    if w >= 3 * h:
        ink[ink.mean(axis=1) > 0.85] = False             # an underline or a border along the whole strip
    col = ink.sum(axis=0)
    runs = _runs(col > 0)                                # stretches of ink: glyph by glyph wherever glyphs do not touch
    if not runs:
        return none
    cuts = {max(0, runs[0][0] - pad - 1): True, min(w, runs[-1][1] + pad + 1): True}
    for (a0, a1), (b0, b1) in zip(runs, runs[1:]):
        cuts[(a1 + b0) // 2] = True
    weak = max(1, int(round(0.08 * h)))
    limit = max(6.0, 1.5 * float(cw))
    weight = np.minimum(dev, top).sum(axis=0)            # ink by its strength: where two stems touch, the seam is paler than the stems

    def soft(x0, x1, depth=0):
        if x1 - x0 <= limit or depth > 8:
            return []
        m = max(1, int(round(0.3 * min(cw, (x1 - x0) / 2.0))))
        inner = col[x0 + m:x1 - m]
        if inner.size < 1:
            return []
        thin = _runs(inner <= weak)
        if thin:
            t0, t1 = max(thin, key=lambda r: r[1] - r[0])
            k = x0 + m + (t0 + t1) // 2
        else:
            k = int(np.argmin(inner)) + x0 + m
            if col[k] > 0.5 * float(col[x0:x1].max()):
                # no thin column: letters that touch stem to stem. Look for the palest column near each place where
                # glyphs of the average width would meet
                out, n = [], int(round((x1 - x0) / float(cw)))
                for i in range(1, n):
                    at = x0 + i * (x1 - x0) / float(n)
                    lo, hi = int(max(x0 + 1, at - 0.3 * cw)), int(min(x1 - 1, at + 0.3 * cw)) + 1
                    if hi > lo:
                        q = lo + int(np.argmin(weight[lo:hi]))
                        if weight[q] <= 0.85 * float(weight[x0:x1].max()):
                            out.append(q)
                return out
        return soft(x0, k, depth + 1) + [k] + soft(k, x1, depth + 1)
    for x0, x1 in runs:
        for k in soft(x0, x1):
            cuts.setdefault(k, False)
    xs = sorted(cuts)
    return xs, [cuts[x] for x in xs], col > 0


def _ink_span(inked, a, b, pad):
    """the columns [a, b) of a cut interval drawn in to the ink they hold and let out again by `pad` for the soft edge
    of the glyphs, never past the cuts: the neighbouring glyphs begin right behind them."""
    cols = [i for i in range(max(0, a), min(len(inked), b)) if inked[i]]
    if not cols:
        return a, b
    return max(a, cols[0] - pad), min(b, cols[-1] + 1 + pad)


class Spans(object):
    """Finds the pixel span of every occurrence of a term inside a window of one text line by reading narrower crops
    (see METHOD 3). `reads` counts the crops that went to the engine."""

    def __init__(self, backend, read_line):
        self.be, self.read_line, self.reads = backend, read_line, 0

    def _has(self, im, box, pred):
        """does the crop `box` of the picture read as the term? Two framings before the answer is no."""
        if box[2] - box[0] < 4:
            return False
        crop = im.crop(box)
        for variant in (0, 1):
            self.reads += 1
            if pred(self.read_line(self.be, crop, variant)):
                return True
        return False

    def find(self, im, rows, x0, x1, term, cw, pad=3):
        """[(xl, xr)] image x spans of the term inside [x0, x1) on rows [rows[0], rows[1]), right to left: the ink of
        the term's glyphs and `pad` px each side, never past the gap to the next glyph. None when the window does not
        read as the term at all (the caller then covers wider)."""
        import numpy as np
        x0, x1 = max(0, int(x0)), min(im.size[0], int(x1))
        y0, y1 = max(0, int(rows[0])), min(im.size[1], int(rows[1]))
        if x1 - x0 < 4 or y1 - y0 < 3:
            return None
        P = lambda a, b, pred: self._has(im, (x0 + a, y0, x0 + b, y1), pred)
        strict, loose = term.core, (lambda text: bool(term.find(text)))
        pred = strict if P(0, x1 - x0, strict) else loose if P(0, x1 - x0, loose) else None
        if pred is None:
            return None
        cuts, hard, inked = glyph_cuts(np.asarray(im.crop((x0, y0, x1, y1)).convert('RGB')), cw, pad)
        if len(cuts) < 2:
            return None
        out, end = [], len(cuts) - 1
        while end > 0 and len(out) < 8 and (not out or P(cuts[0], cuts[end], pred)):
            lo, hi = 0, end                              # the largest left cut that still reads the term
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if P(cuts[mid], cuts[end], pred):
                    lo = mid
                else:
                    hi = mid
            i = lo
            lo, hi = i, end                              # the smallest right cut, from there
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if P(cuts[i], cuts[mid], pred):
                    hi = mid
                else:
                    lo = mid
            j = hi
            for _ in range(12):                          # pull both ends in while the crop between them still reads the term
                if j - i > 1 and P(cuts[i + 1], cuts[j], pred):
                    i += 1
                elif j - i > 1 and P(cuts[i], cuts[j - 1], pred):
                    j -= 1
                else:
                    break
            start = i
            # a soft cut may sit inside the last glyph (an r reads as an r without the tip of its arm): when the gap
            # behind it is less than a glyph away, the gap is the edge
            nxt = next((q for q in range(j + 1, len(cuts)) if hard[q]), None)
            if not hard[j] and nxt is not None and cuts[nxt] - cuts[j] < 0.6 * cw:
                j = nxt
            prv = next((q for q in range(i - 1, -1, -1) if hard[q]), None)
            if not hard[i] and prv is not None and cuts[i] - cuts[prv] < 0.6 * cw:
                i = prv
            xl, xr = _ink_span(inked, cuts[i], cuts[j], pad)
            out.append((x0 + xl, x0 + xr))
            end = min(start, i)                          # an earlier occurrence, if there is one, ends before this one starts
        return out


def _touched(ln, a, b):
    """the engine's words that hold characters [a, b) of a line (the rule of gates/leak_gate.py span_box)."""
    pos, out = 0, []
    for w in ln.get('words') or []:
        s, e = pos, pos + len(w['text'])
        if e > a and s < b:
            out.append(w)
        pos = e + 1
    return out


def occurrences(im, lines, terms, allow, spans, cfg=None, known=()):
    """Every place the picture shows a term: [{'box': [x, y, w, h] (the blur, image px), 'r', 'term' (masked),
    'level', 'method': word | span | wide, 'wide': bool, 'line': [x, y, w, h], 'text_h', 'still': bool}]. The blurred
    line is read again before a box is accepted (METHOD 6); `still` is true when the term reads even so. `known` are
    boxes that are blurred on this picture already (occurrences that are being followed): a term that sits where one
    of them is, is not searched again."""
    NS = _gate('name_scan_gate')
    cfg = cfg or DEFAULTS
    pad = int(cfg['pad_x'])
    out = []
    for ln in lines or []:
        text, box = ln.get('text'), ln.get('box')
        if not isinstance(text, str) or not box or box[2] < 4 or box[3] < 3:
            continue
        found = NS.find_terms(terms, text, NS.LEVELS, allow)
        if not found:
            continue
        lx, ly, lw, lh = [int(v) for v in box[:4]]
        cw = lw / float(max(1, len(text)))
        got = []                                         # (xl, xr, y, h, level, term, method)
        done = {}                                        # (term, window) -> did reading crops of it find its occurrences?
        wins = []                                        # the window each finding is searched in: the words it touches, else the line
        for a, b, level, term in found:
            words = _touched(ln, a, b)
            if words:
                wx = min(w['box'][0] for w in words); wy = min(w['box'][1] for w in words)
                ww = max(w['box'][0] + w['box'][2] for w in words) - wx; wh = max(w['box'][1] + w['box'][3] for w in words) - wy
            else:
                wx, wy, ww, wh = lx, ly, lw, lh
            wins.append((a, b, level, term, words, wx, wy, ww, wh))
        for a, b, level, term, words, wx, wy, ww, wh in wins:
            ex0, ex1 = lx + a * cw, lx + b * cw          # where its share of the line's characters puts it
            key = (term.key, wx, wx + ww)
            if done.get(key):
                continue                                 # this window was read for this term and its occurrences are all in
            if key not in done:
                same = sum(1 for w_ in wins if w_[3] is term and (w_[5], w_[7]) == (wx, ww))
                have = sum(1 for k in known if k[1] < wy + wh and wy < k[1] + k[3] and wx - 2 <= k[0] + k[2] / 2.0 <= wx + ww + 2)
                if have >= same:                         # as many blurs are being followed in this window as it shows occurrences
                    done[key] = True
                    continue
            if words and ''.join(w.get('text', '') for w in words).isalnum() and NS._letters(''.join(w['text'] for w in words)) == term.key:
                got.append((wx - pad, wx + ww + pad, wy, wh, level, term, 'word'))      # the engine's own words are the term and nothing else
                done[key] = True
                continue
            res = None
            if key not in done:                          # (a window that did not read as the term is not read a second time)
                res = spans.find(im, (wy, wy + wh), wx - 2, wx + ww + 2, term, cw, pad)
                if res is None and (wy, wh) != (ly, lh):
                    res = spans.find(im, (ly, ly + lh), wx - 2, wx + ww + 2, term, cw, pad)
                done[key] = bool(res)
            est = max(cw, (b - a) * cw)
            if res:
                for xl, xr in res:
                    odd = not 0.45 * est <= xr - xl <= max(2.2 * est, est + 3 * cw)
                    got.append((xl, xr, wy, wh, level, term, 'wide' if odd else 'span'))
            elif words:                                  # not read again from its own line: cover the words it touches
                got.append((wx - pad, wx + ww + pad, wy, wh, level, term, 'wide'))
            else:                                        # or its share of the line and three characters each side
                got.append((ex0 - 3 * cw, ex1 + 3 * cw, ly, lh, level, term, 'wide'))
        if not got:
            continue
        occ = []
        for xl, xr, y, h, level, term, method in got:
            py = max(2, int(round(cfg['pad_y'] * h)))
            x_, y_ = max(0, int(math.floor(xl))), max(0, int(y) - py)
            occ.append({'box': [x_, y_, int(math.ceil(xr)) - x_, int(y) + int(h) + py - y_], 'r': radius_for(h), 'term': term.masked, 'level': level,
                        'method': method, 'wide': method == 'wide', 'line': [lx, ly, lw, lh], 'text_h': int(h), 'still': False})
        occ = [o for o in occ if not any(_iou(k, o['box']) >= 0.3 or _inside(o['box'], k) for k in known)]      # one that is followed already was found again
        if not occ:
            continue
        # the check: blur the line in memory and read it again
        near = [k for k in known if k[1] < ly + lh and ly < k[1] + k[3]]          # what is blurred on this line already
        for attempt in range(4):
            probe = im.crop((max(0, lx - 4), max(0, ly - 12), min(im.size[0], lx + lw + 4), min(im.size[1], ly + lh + 12)))
            ox, oy = max(0, lx - 4), max(0, ly - 12)
            for k in near:
                blur_box(probe, [k[0] - ox, k[1] - oy, k[2], k[3]], radius_for(lh))
            for o in occ:
                blur_box(probe, [o['box'][0] - ox, o['box'][1] - oy, o['box'][2], o['box'][3]], o['r'])
            crop = probe.crop((lx - ox, ly - oy, lx - ox + lw, ly - oy + lh))
            left = []
            for variant in (0, 1):                       # either framing that still reads the term counts
                spans.reads += 1
                left = NS.find_terms(terms, spans.read_line(spans.be, crop, variant), NS.LEVELS, allow)
                if left:
                    break
            if not left:
                break
            if attempt == 3:
                for o in occ:
                    o['still'] = True
                break
            for o in occ:                                # a larger box and a stronger blur, and read again
                o['box'] = [max(0, o['box'][0] - 2), max(0, o['box'][1] - 1), o['box'][2] + 4, o['box'][3] + 2]
                o['r'] += 2
        out += occ
    return out


# ---------------------------------------------------------------- reading frames, with the per-take cache
class Frame(object):
    """One picture file. It is read from disk once; the thumbnail, the grey picture, the colour picture and the sha1
    are made from those bytes when they are asked for."""

    def __init__(self, path):
        self.path, self._data, self._rgb, self._sha = path, None, None, None

    def data(self):
        if self._data is None:
            with open(self.path, 'rb') as f:
                self._data = f.read()
        return self._data

    def sha1(self):
        if self._sha is None:
            self._sha = hashlib.sha1(self.data()).hexdigest()
        return self._sha

    def _open(self):
        import io
        from PIL import Image
        try:
            return Image.open(io.BytesIO(self.data()))
        except Exception as e:                           # a truncated or foreign file: name it (the library's own message names a memory address)
            raise ValueError('%s is not a picture that can be read (%s)' % (os.path.basename(self.path), type(e).__name__))

    def rgb(self):
        if self._rgb is None:
            self._rgb = self._open().convert('RGB')
        return self._rgb

    def grey(self):
        import numpy as np
        return np.asarray(self._rgb.convert('L') if self._rgb is not None else self._open().convert('L'))

    def thumb(self, tw=480):
        """(grey thumbnail as float32, frame size): tw wide, its height a whole number of cells."""
        import numpy as np
        from PIL import Image
        im = self._open()
        W, H = im.size
        th = max(CELL, int(round(tw * H / float(W) / CELL)) * CELL)
        try:
            im.draft('L', (tw, th))                      # a JPEG is decoded at a quarter of its size: four times faster
        except Exception:
            pass
        return np.asarray(im.convert('L').resize((tw, th), Image.BOX), dtype=np.float32), (W, H)


class Reads(object):
    """Whole frames and row bands through the text engine, kept per take (METHOD 2)."""

    def __init__(self, backend, cache_dir=None, invert='auto', ocr_width=1920):
        self.be, self.dir, self.invert, self.width = backend, cache_dir, invert, int(ocr_width)
        self.LG = _gate('leak_gate')
        self.id = '%s|%s|%d|%s' % (getattr(backend, 'name', 'engine'), getattr(backend, 'version', ''), self.width, invert)
        self.takes, self.dirty = {}, set()
        self.full_reads = self.band_reads = self.cached = 0
        self.first_s = None

    def _take(self, take):
        if take not in self.takes:
            doc = None
            if self.dir:
                try:
                    doc = json.load(open(os.path.join(self.dir, take + '.json'), encoding='utf-8'))
                except (OSError, ValueError):
                    doc = None
            ok = isinstance(doc, dict) and doc.get('version') == VERSION and isinstance(doc.get('reads'), dict)
            self.takes[take] = doc if ok else {'version': VERSION, 'take': take, 'reads': {}}
        return self.takes[take]

    def save(self):
        if not self.dir:
            return
        os.makedirs(self.dir, exist_ok=True)
        for take in sorted(self.dirty):
            with open(os.path.join(self.dir, take + '.json'), 'w', encoding='utf-8') as f:
                json.dump(self.takes[take], f, sort_keys=True, ensure_ascii=False)
        self.dirty = set()

    def _engine(self, im):
        import numpy as np
        from PIL import ImageOps
        t = time.perf_counter()
        lines = self.LG.ocr_image(self.be, im, self.width)
        took = time.perf_counter() - t
        if self.first_s is None:
            self.first_s = took
        if self.invert != 'never':
            # `auto`: a dark picture, and an engine fast enough that a second read costs little
            dark = float((np.asarray(im.convert('L').resize((96, 54))) < 96).mean())
            if self.invert == 'always' or (dark >= DEFAULTS['dark'] and self.first_s <= DEFAULTS['slow_read_s']):
                for ln in self.LG.ocr_image(self.be, ImageOps.invert(im.convert('RGB')), self.width):
                    if not any(self.LG._cover(ln['box'], o['box']) > 0.5 or self.LG._cover(o['box'], ln['box']) > 0.5 for o in lines):
                        lines.append(ln)
        return lines

    def read(self, take, frame, band=None):
        """the lines of a Frame (band None) or of its rows band = (y0, y1), full width; boxes in frame px."""
        key = '%s%s|%s' % (frame.sha1(), '' if band is None else '@%d-%d' % band, self.id)
        reads = self._take(take)['reads']
        if key in reads:
            self.cached += 1
            return reads[key]
        im = frame.rgb()
        if band is None:
            lines = self._engine(im)
            self.full_reads += 1
        else:
            y0, y1 = band
            lines = []
            for ln in self._engine(im.crop((0, y0, im.size[0], y1))):
                if (y0 > 0 and ln['box'][1] <= 1) or (y1 < im.size[1] and ln['box'][1] + ln['box'][3] >= (y1 - y0) - 1):
                    continue                             # a line the band cuts through: it lies outside what changed
                ln['box'][1] += y0
                for w in (ln.get('words') or []):
                    w['box'][1] += y0
                lines.append(ln)
            self.band_reads += 1
        reads[key] = lines
        self.dirty.add(take)
        return lines


# ---------------------------------------------------------------- following an occurrence from frame to frame
def _best(sub, tpl, need):
    """(iy, ix, score) of the place in `sub` that correlates best with `tpl`, or None under `need`. A flat place has
    nothing to compare and is never a match."""
    import numpy as np
    th, tw = tpl.shape
    if sub.shape[0] < th or sub.shape[1] < tw:
        return None
    tz = tpl - tpl.mean()
    tn = float(np.sqrt((tz * tz).sum()))
    if tn < 1e-3:
        return None
    win = np.lib.stride_tricks.sliding_window_view(sub, (th, tw))
    num = np.einsum('ijkl,kl->ij', win, tz)
    mean = win.mean(axis=(2, 3))
    wn = np.sqrt(np.maximum(np.einsum('ijkl,ijkl->ij', win, win) - mean * mean * (th * tw), 0.0))
    ncc = np.where(wn > 0.3 * tn, num / (tn * np.maximum(wn, 1e-6)), -1.0)
    iy, ix = np.unravel_index(int(np.argmax(ncc)), ncc.shape)
    return (int(iy), int(ix), float(ncc[iy, ix])) if ncc[iy, ix] >= need else None


def locate(grey, tpl, rx, ry, cfg, hints=(), need=None, wide=True):
    """Where the small picture `tpl` is on the frame `grey` (uint8), given that it was at (rx, ry): (dx, dy, score) or
    None. First where it was and at the offsets in `hints` (how it moved on the frame before, how other occurrences
    moved on this one), then straight up and down by cfg['search_y'] (a page scrolls), then, unless `wide` is false,
    sideways by cfg['search_x'] within half that height. The best place has to correlate by `need` (cfg['match'])."""
    import numpy as np
    th, tw = tpl.shape
    H, W = grey.shape
    need = cfg['match'] if need is None else need

    tz = tpl - tpl.mean()
    tn = float(np.sqrt((tz * tz).sum()))
    if tn < 1e-3:
        return None
    sure = max(need, 0.9)
    for dx, dy in [(0, 0)] + list(hints):                # one place at a time: as good as found when it correlates by 0.9
        x, y = rx + dx, ry + dy
        if x < 0 or y < 0 or x + tw > W or y + th > H:
            continue
        p = grey[y:y + th, x:x + tw].astype(np.float32)
        pz = p - p.mean()
        pn = float(np.sqrt((pz * pz).sum()))
        if pn > 0.3 * tn and float((pz * tz).sum()) / (tn * pn) >= sure:
            return dx, dy, 1.0
    V, Hs = int(cfg['search_y']), int(cfg['search_x'])
    y0, y1 = max(0, ry - V), min(H, ry + th + V)
    if 0 <= rx and rx + tw <= W:
        got = _best(grey[y0:y1, rx:rx + tw].astype(np.float32), tpl, need)
        if got:
            return 0, y0 + got[0] - ry, got[2]
    if not wide:
        return None
    y0, y1 = max(0, ry - V // 2), min(H, ry + th + V // 2)
    x0, x1 = max(0, rx - Hs), min(W, rx + tw + Hs)
    got = _best(grey[y0:y1, x0:x1].astype(np.float32), tpl, need)
    if got:
        return x0 + got[1] - rx, y0 + got[0] - ry, got[2]
    return None


class Track(object):
    """one occurrence followed through the frames of a seq: pos[frame] = (x, y) of its blur box."""

    def __init__(self, occ, frame, grey):
        import numpy as np
        self.occ = occ
        x, y, w, h = occ['box']
        H, W = grey.shape
        self.rx0, self.ry0 = max(0, x - 8), max(0, y - 6)
        rx1, ry1 = min(W, x + w + 8), min(H, y + h + 6)
        self.tpl = grey[self.ry0:ry1, self.rx0:rx1].astype(np.float32)
        self.off = (x - self.rx0, y - self.ry0)
        self.pos = {frame: (x, y)}
        self.held = []                                   # frames on which it was not found and keeps its last place for now
        self.vel = (0, 0)                                # how it moved on the last frame it was found on

    def box_at(self, frame):
        p = self.pos.get(frame)
        return [p[0], p[1], self.occ['box'][2], self.occ['box'][3]] if p else None

    def step(self, frame, prev, grey, cfg, hints=(), cheap=False):
        """follow from frame `prev` to `frame`; False when it is not found there. When the whole picture of it is not
        found, its lower and its upper half are tried: a line that slides under a fixed header, or in over the bottom
        edge, shows half of itself for a few frames, and half a name is still a name. `cheap` (an occurrence that is
        already missing and only held) looks where it was and straight up and down, and no further."""
        px, py = self.pos[prev]
        rx, ry = px - self.off[0], py - self.off[1]
        hints = ([self.vel] if self.vel != (0, 0) else []) + [h for h in hints if h != self.vel]
        got = locate(grey, self.tpl, rx, ry, cfg, hints, wide=not cheap)
        if got is None and self.tpl.shape[0] >= 12 and not cheap:
            half = self.tpl.shape[0] // 2
            strict = min(0.95, cfg['match'] + 0.1)
            got = locate(grey, self.tpl[half:], rx, ry + half, cfg, hints, strict) or locate(grey, self.tpl[:half], rx, ry, cfg, hints, strict)
        if got is None:
            return False
        self.pos[frame] = (px + got[0], py + got[1])
        self.vel = (got[0], got[1])
        return True


def cells(a, b):
    """mean absolute difference of two thumbnails in cells of CELL x CELL pixels."""
    import numpy as np
    d = np.abs(a - b)
    return d.reshape(d.shape[0] // CELL, CELL, d.shape[1] // CELL, CELL).mean(axis=(1, 3))


def scrub_seq(files, take, reads, terms, allow, spans, fps=30, cfg=None, detect_only=False, extra_frames=()):
    """Walk the frames of one seq (METHOD 1, 3, 4). -> (tracks, stats). With `detect_only` nothing is followed and no
    span is searched: stats['hits'] lists what was read, [{frame, term, level, box}], for --verify; `extra_frames`
    are read whole as well."""
    NS = _gate('name_scan_gate')
    cfg = dict(DEFAULTS, **(cfg or {}))
    stats = {'frames': len(files), 'screens': 0, 'bands': 0, 'forced': 0, 'hits': []}
    tracks, active = [], []
    greys = {}                                           # the last few frames, for looking back

    def grey_of(k, frame=None):
        g = greys.get(k)
        if g is None:
            g = greys[k] = (frame or Frame(files[k - 1])).grey()
            for old in sorted(greys)[:max(0, len(greys) - 14)]:
                if old != k:
                    del greys[old]
        return g
    seen = prev = None
    since = 10 ** 9
    step = max(1, int(round(cfg['step_s'] * fps)))
    extra = set(int(f) for f in extra_frames)
    for k, path in enumerate(files, 1):
        fr = Frame(path)
        th, (W, H) = fr.thumb(cfg['thumb_w'])
        if seen is None:
            changed, moving, big = None, False, True
        else:
            changed = cells(th, seen) > cfg['cell_levels']
            moving = bool((cells(th, prev) > cfg['cell_levels']).any())
            big = float(changed.mean()) > cfg['screen_cells']
        prev = th
        # 1. follow what is being followed
        lost = False
        if active:
            g = grey_of(k, fr)
            hints = []
            for tr in list(active):
                if tr.step(k, k - 1, g, cfg, hints, cheap=bool(tr.held)):
                    d = (tr.pos[k][0] - tr.pos[k - 1][0], tr.pos[k][1] - tr.pos[k - 1][1])
                    if d != (0, 0) and d not in hints:
                        hints.append(d)                  # what scrolls, scrolls together: the next one is tried there first
                    tr.held = []
                else:
                    lost = lost or not tr.held           # the first frame it is missing on asks for a read; the next ones do not
                    if len(tr.held) >= cfg['grace']:     # gone: it ends on the last frame it was found on
                        for f in tr.held:
                            tr.pos.pop(f, None)
                        tr.held = []
                        active.remove(tr)
                    else:                                # covered for a moment (a pointer): hold its place and keep looking
                        tr.pos[k] = tr.pos[k - 1]
                        tr.held.append(k)
        # 2. read?
        full = band = False
        if seen is None or k in extra:
            full = True
        elif changed.any():
            if big:
                full = (not moving) or since >= step or lost
                stats['forced'] += 1 if (full and lost and moving and since < step) else 0
            else:
                band = (not moving) or since >= step or lost
        since += 1
        if not (full or band):
            continue
        bands = []
        if band:
            ch = H / float(changed.shape[0])
            for a, b in _runs(changed.any(axis=1)):
                y0, y1 = int(max(0, (a - 1) * ch)), int(min(H, (b + 1) * ch))
                if bands and y0 <= bands[-1][1]:
                    bands[-1] = (bands[-1][0], y1)
                else:
                    bands.append((y0, y1))
            if sum(b - a for a, b in bands) > 0.5 * H:
                full, band = True, False
        if full:
            lines = reads.read(take, fr)
            seen = th.copy()
            stats['screens'] += 1
        else:
            lines = []
            for y0, y1 in bands:
                lines += reads.read(take, fr, (y0, y1))
                r0 = int(y0 * seen.shape[0] / float(H)) // CELL * CELL
                r1 = int(math.ceil(y1 * seen.shape[0] / float(H) / CELL)) * CELL
                seen[r0:r1] = th[r0:r1]
            stats['bands'] += 1
        if reads.first_s is not None and reads.first_s > cfg['slow_read_s']:
            step = max(step, int(round(cfg['slow_step_s'] * fps)))          # a slow engine: fewer reads while the picture moves
        since = 0
        if detect_only:
            for ln in lines:
                for a, b, level, term in NS.find_terms(terms, ln.get('text') or '', NS.LEVELS, allow):
                    stats['hits'].append({'frame': k, 'term': term.masked, 'level': level, 'box': [int(v) for v in ln['box'][:4]]})
            continue
        if not any(NS.find_terms(terms, ln.get('text') or '', NS.LEVELS, allow) for ln in lines):
            continue                                     # nothing on these lines: the picture is not even decoded
        known = [tr.box_at(k) for tr in active if not tr.held]             # one that is only held is read afresh: its look may have changed
        occ = occurrences(fr.rgb(), lines, terms, allow, spans, cfg, known)
        if not occ:
            continue
        g = grey_of(k, fr)
        for o in occ:
            if any(_iou(b, o['box']) >= 0.3 or _inside(o['box'], b) for b in known):
                continue
            tr = Track(o, k, g)
            for f in range(k - 1, max(0, k - 1 - int(cfg['back_frames'])), -1):      # the frames before the one it was read on
                if any(t2.box_at(f) and _iou(t2.box_at(f), tr.box_at(f + 1)) >= 0.3 for t2 in tracks):
                    break
                if not tr.step(f, f + 1, grey_of(f), cfg):
                    break
            tr.vel = (0, 0)                              # (looking back moved it the other way: no hint for the next frame)
            tracks.append(tr); active.append(tr)
    for tr in active:                                    # a place that was held to the end and never found again is not blurred
        for f in tr.held:
            tr.pos.pop(f, None)
    return tracks, stats


def _inside(a, b):
    """is the centre of box a inside box b?"""
    cx, cy = a[0] + a[2] / 2.0, a[1] + a[3] / 2.0
    return b[0] <= cx <= b[0] + b[2] and b[1] <= cy <= b[1] + b[3]


def _stretches(tr, hold=12):
    """a track cut into runs of frames: [(frames, moving)]. A run in which the box holds still for `hold` frames or more
    is one entry with no `move`; what lies between two such runs is one entry that moves."""
    frames = sorted(tr.pos)
    out, i = [], 0
    while i < len(frames):
        j = i
        while j + 1 < len(frames) and frames[j + 1] == frames[j] + 1:
            j += 1
        block, a = frames[i:j + 1], 0                    # one unbroken stretch of frames
        parts = []
        while a < len(block):
            b = a
            while b + 1 < len(block) and tr.pos[block[b + 1]] == tr.pos[block[a]]:
                b += 1
            parts.append((a, b))                         # frames on which the box is where it was at block[a]
            a = b + 1
        cur = []
        for a, b in parts:
            if b - a + 1 >= hold or len(parts) == 1:
                if cur:
                    out.append((cur, True)); cur = []
                out.append((block[a:b + 1], False))
            else:
                cur += block[a:b + 1]
        if cur:
            out.append((cur, True))
        i = j + 1
    return out


def entries_of(tracks, k, key):
    """clips.json entries for the tracks of one seq (METHOD 5). `k` = clip px per image px, `key` = the clip's
    fingerprint."""
    out = []
    for tr in tracks:
        w, h, r = tr.occ['box'][2], tr.occ['box'][3], tr.occ['r']
        for run, moving in _stretches(tr):
            x, y = tr.pos[run[0]]
            e = {'blur': [int(math.floor(x * k)), int(math.floor(y * k)), int(math.ceil(w * k)), int(math.ceil(h * k)), int(math.ceil(r * k))],
                 'frames': [run[0], run[-1]]}
            if moving:
                e['move'] = [[int(round((tr.pos[f][0] - x) * k)), int(round((tr.pos[f][1] - y) * k))] for f in run]
            e['scrub'] = dict({'key': key}, **({'wide': True} if tr.occ['wide'] else {}))
            out.append(e)
    return _merge(out)


def _merge(entries):
    """the same box on touching runs of frames is one entry (an occurrence that was read on two screens in a row)."""
    out = []
    for e in sorted(entries, key=lambda e: (e['blur'][1], e['blur'][0], e['frames'][0])):
        for o in out:
            if 'move' not in o and 'move' not in e and o['frames'][1] + 1 >= e['frames'][0] and o['frames'][0] <= e['frames'][1] + 1 \
                    and all(abs(a - b) <= 2 for a, b in zip(o['blur'][:2], e['blur'][:2])) and all(abs(a - b) <= 4 for a, b in zip(o['blur'][2:4], e['blur'][2:4])):
                x0, y0 = min(o['blur'][0], e['blur'][0]), min(o['blur'][1], e['blur'][1])
                x1 = max(o['blur'][0] + o['blur'][2], e['blur'][0] + e['blur'][2]); y1 = max(o['blur'][1] + o['blur'][3], e['blur'][1] + e['blur'][3])
                o['blur'] = [x0, y0, x1 - x0, y1 - y0, max(o['blur'][4], e['blur'][4])]
                o['frames'] = [min(o['frames'][0], e['frames'][0]), max(o['frames'][1], e['frames'][1])]
                if e['scrub'].get('wide'):
                    o['scrub']['wide'] = True
                break
        else:
            out.append(e)
    return sorted(out, key=lambda e: (e['frames'][0], e['blur'][1], e['blur'][0]))


# ---------------------------------------------------------------- a project
def clip_key(c, project=None):
    """a fingerprint of what decides where a clip's pixels are: every key but its fixes and its notes, and the size of
    its recording when that file is found under `project` (a take that was recorded again is another take, even
    under the same name)."""
    d = {k: v for k, v in c.items() if k not in ('fix', 'shows', 'name', 'grade', 'swatches', 'bg', 'broll')}
    if isinstance(d.get('chrome'), dict):
        d['chrome'] = {k: v for k, v in d['chrome'].items() if k != 'fix'}
    size = None
    if project:
        try:
            size = os.path.getsize(os.path.join(project, str(c.get('file') or 'recording.mp4')))
        except OSError:
            size = None
    return hashlib.sha1(json.dumps([d, size], sort_keys=True).encode('utf-8')).hexdigest()[:10]


def load_project(project):
    project = os.path.abspath(project)

    def _json(name, default):
        try:
            return json.load(open(os.path.join(project, name), encoding='utf-8'))
        except (OSError, ValueError):
            return default
    cfg, qa = _json('film.json', {}), _json('qa.json', {})
    cpath = os.path.join(project, cfg.get('clips', 'clips.json'))
    clips = _json(cfg.get('clips', 'clips.json'), None)
    return {'project': project, 'cfg': cfg if isinstance(cfg, dict) else {}, 'qa': qa if isinstance(qa, dict) else {}, 'clips_path': cpath,
            'clips': [c for c in clips if isinstance(c, dict) and c.get('name')] if isinstance(clips, list) else None,
            'broll': os.path.join(project, (cfg.get('broll') if isinstance(cfg, dict) else None) or 'broll')}


def clip_files(P, c):
    """{'kind', 'frames': [paths], 'gaps': bool, 'page': path | None, 'chrome': [(number, path)], 'k': clip px per image
    px, 'take'}. The frames are in the order of the number in their names (f_1000.jpg comes after f_999.jpg, which a
    sort by name does not give); `gaps` is true when those numbers are not 1, 2, 3, ... without a break, so that the
    place of a frame in the list is not its number."""
    d = os.path.join(P['broll'], c['name'])
    meta = {}
    try:
        meta = json.load(open(os.path.join(d, 'meta.json'), encoding='utf-8'))
    except (OSError, ValueError):
        meta = {}
    names = sorted(os.listdir(d)) if os.path.isdir(d) else []
    numbered = sorted((int(m.group(1)), f) for f in names for m in [re.match(r'f_(\d+)\.jpg$', f)] if m)
    frames = [os.path.join(d, f) for _n, f in numbered]
    gaps = [n for n, _f in numbered] != list(range(1, len(numbered) + 1))
    chrome = sorted((int(m.group(1)), os.path.join(d, f)) for f in names for m in [re.match(r'chrome_(\d+)\.jpg$', f)] if m)
    page = os.path.join(d, 'page.jpg') if 'page.jpg' in names else None
    kind = c.get('kind') or meta.get('kind') or ('page' if page else 'seq' if len(frames) > 1 else 'still')
    crop = c.get('crop') or meta.get('crop')
    k = (float(crop[2]) / float(c['width'])) if kind != 'page' and c.get('width') and crop else 1.0
    take = os.path.splitext(os.path.basename(str(c.get('file') or 'recording')))[0] or 'recording'
    return {'kind': kind, 'frames': frames, 'gaps': gaps, 'page': page, 'chrome': chrome, 'k': k, 'take': re.sub(r'[^\w.-]+', '_', take),
            'fps': int(c.get('fps') or meta.get('fps') or 30), 'dir': d}


def scrub_entries(c):
    """[(where, entry)] of this tool's entries in a clip."""
    out = [('fix', e) for e in (c.get('fix') or []) if isinstance(e, dict) and 'blur' in e and isinstance(e.get('scrub'), dict)]
    ch = c.get('chrome') if isinstance(c.get('chrome'), dict) else {}
    return out + [('chrome.fix', e) for e in (ch.get('fix') or []) if isinstance(e, dict) and 'blur' in e and isinstance(e.get('scrub'), dict)]


def _still_entries(im, lines, terms, allow, spans, k, key, frame=None):
    occ = occurrences(im, lines, terms, allow, spans)
    out = []
    for o in occ:
        x, y, w, h = o['box']
        e = {'blur': [int(math.floor(x * k)), int(math.floor(y * k)), int(math.ceil(w * k)), int(math.ceil(h * k)), int(math.ceil(o['r'] * k))]}
        if frame is not None:
            e['frames'] = [frame, frame]
        e['scrub'] = dict({'key': key}, **({'wide': True} if o['wide'] else {}))
        out.append(e)
    return out, occ


def plan_clip(P, c, reads, terms, allow, spans, cfg=None):
    """the plan for one clip: {'kind', 'take', 'frames', 'screens', 'bands', 'followed', 'entries': [{where, entry}],
    'wide', 'still', 'note'}."""
    F = clip_files(P, c)
    key = clip_key(c, P['project'])
    R = {'kind': F['kind'], 'take': F['take'], 'key': key, 'frames': len(F['frames']) or (1 if F['page'] else 0), 'screens': 0, 'bands': 0, 'followed': 0,
         'entries': [], 'wide': 0, 'still': 0, 'note': None}
    if F['kind'] == 'page':
        if not F['page']:
            R['note'] = 'no page.jpg under broll/%s: run extract_clips.py first' % c['name']
            return R
        fr = Frame(F['page'])
        es, occ = _still_entries(fr.rgb(), reads.read(F['take'], fr), terms, allow, spans, 1.0, key)
        R['entries'] += [{'where': 'fix', 'entry': e} for e in es]
        allocc = list(occ)
        for num, path in F['chrome']:
            fr = Frame(path)
            es, occ = _still_entries(fr.rgb(), reads.read(F['take'], fr), terms, allow, spans, 1.0, key, num)
            R['entries'] += [{'where': 'chrome.fix', 'entry': e} for e in es]
            allocc += occ
        R['screens'] = 1 + len(F['chrome'])
        R['followed'] = len(allocc)
    elif not F['frames']:
        R['note'] = 'no frames under broll/%s: run extract_clips.py first' % c['name']
        return R
    elif F['gaps']:                                      # a frame range is written in the numbers of the file names: they have to run 1, 2, 3, ...
        R['note'], R['failed'] = 'the frames under broll/%s are not numbered 1, 2, 3, ... without a break: run extract_clips.py again' % c['name'], True
        return R
    elif F['kind'] == 'still' or len(F['frames']) == 1:
        fr = Frame(F['frames'][0])
        es, allocc = _still_entries(fr.rgb(), reads.read(F['take'], fr), terms, allow, spans, F['k'], key)
        R['entries'] += [{'where': 'fix', 'entry': e} for e in es]
        R['screens'], R['followed'] = 1, len(allocc)
    else:
        tracks, st = scrub_seq(F['frames'], F['take'], reads, terms, allow, spans, F['fps'], cfg)
        R['entries'] += [{'where': 'fix', 'entry': e} for e in entries_of(tracks, F['k'], key)]
        R['screens'], R['bands'], R['followed'] = st['screens'], st['bands'], len(tracks)
        allocc = [t.occ for t in tracks]
    R['wide'] = sum(1 for o in allocc if o['wide'])
    R['still'] = sum(1 for o in allocc if o['still'])
    R['levels'] = {lv: sum(1 for o in allocc if o['level'] == lv) for lv in ('word', 'inside', 'near') if any(o['level'] == lv for o in allocc)}
    return R


def allow_list(qa):
    """the look-alike words of qa.json name_scan.allow (one word may be given as a string)."""
    block = (qa or {}).get('name_scan')
    v = block.get('allow') if isinstance(block, dict) else None
    return [v] if isinstance(v, str) else [str(a) for a in v] if isinstance(v, (list, tuple)) else []


def make_plan(P, terms, backend, names=(), cache_dir=None, invert='auto', cfg=None, say=None):
    """The plan for the clips of a project (all of them, or `names`): the dict that is written to out/name_scrub.json."""
    LG = _gate('leak_gate')
    allow = allow_list(P['qa'])
    reads = Reads(backend, cache_dir, invert, DEFAULTS['ocr_width'])
    spans = Spans(backend, LG.read_line)
    doc = {'version': VERSION, 'engine': ('%s %s' % (getattr(backend, 'name', 'engine'), getattr(backend, 'version', ''))).strip(),
           'terms': [t.masked for t in terms], 'clips': {}}
    for c in P['clips']:
        if names and c['name'] not in names:
            continue
        before = (reads.full_reads, reads.band_reads, reads.cached, spans.reads)
        try:
            R = plan_clip(P, c, reads, terms, allow, spans, cfg)
        except Exception as e:                           # a frame that does not decode, an engine that fails: this clip is not planned, and the run says so
            R = {'kind': str(c.get('kind') or '?'), 'take': '', 'key': clip_key(c, P['project']), 'frames': 0, 'screens': 0, 'bands': 0, 'followed': 0, 'entries': [], 'wide': 0,
                 'still': 0, 'failed': True, 'note': 'not read (%s: %s)' % (type(e).__name__, str(e)[:120])}
        R['read_now'], R['cached'], R['crops'] = reads.full_reads + reads.band_reads - before[0] - before[1], reads.cached - before[2], spans.reads - before[3]
        doc['clips'][c['name']] = R
        reads.save()
        if say:
            say(c['name'], R)
    cl = doc['clips'].values()
    doc['summary'] = {'clips': len(doc['clips']), 'entries': sum(len(r['entries']) for r in cl), 'followed': sum(r['followed'] for r in cl),
                      'wide': sum(r['wide'] for r in cl), 'still_readable': sum(r['still'] for r in cl), 'read_now': sum(r['read_now'] for r in cl),
                      'cached': sum(r['cached'] for r in cl), 'failed': sum(1 for r in cl if r.get('failed')), 'notes': sorted('%s: %s' % (n, r['note']) for n, r in doc['clips'].items() if r['note'])}
    doc['apply'] = 'python tools/name_scrub.py --apply'
    doc['then'] = 'python extract_clips.py && python tools/name_scrub.py --verify'
    return doc


def dump_clips(clips):
    """clips.json as text: one key a line, a fix list one entry a line (an entry with `move` stays one line long)."""
    def val(k, v, ind):
        if k == 'fix' and isinstance(v, list) and v:
            return '[\n' + ',\n'.join(ind + '  ' + json.dumps(e, ensure_ascii=False) for e in v) + '\n' + ind + ' ]'
        if k == 'chrome' and isinstance(v, dict) and isinstance(v.get('fix'), list) and v['fix']:
            return '{' + ', '.join('%s: %s' % (json.dumps(kk), val(kk, vv, ind + ' ') if kk == 'fix' else json.dumps(vv, ensure_ascii=False)) for kk, vv in v.items()) + '}'
        return json.dumps(v, ensure_ascii=False)
    rows = []
    for c in clips:
        if not isinstance(c, dict):
            rows.append(' ' + json.dumps(c, ensure_ascii=False))
            continue
        rows.append(' {\n' + ',\n'.join('  %s: %s' % (json.dumps(k), val(k, v, '  ')) for k, v in c.items()) + '\n }')
    return '[\n' + ',\n'.join(rows) + '\n]\n'


def _load(path):
    with open(path, encoding='utf-8') as f:
        return json.load(f)


def apply_plan(doc, clips_path, project=None):
    """Merge a plan into clips.json. For every clip of the plan: this tool's entries whose key is not the clip's
    present fingerprint are dropped (the clip was re-cut), the others stay, the plan's entries are added unless the
    same entry is there already. -> {'added', 'dropped', 'kept'}; the file is rewritten (and .bak kept) only when
    something changed. `project` is the folder the recordings are looked for in, as the plan did (the folder of
    clips.json when it is not given: the two differ when film.json keeps clips.json in a sub-folder)."""
    clips = _load(clips_path)
    res = {'added': 0, 'dropped': 0, 'kept': 0}
    for c in clips:
        if not isinstance(c, dict) or c.get('name') not in doc['clips']:
            continue
        key = clip_key(c, project or os.path.dirname(os.path.abspath(clips_path)))
        new = doc['clips'][c['name']]['entries']
        for where in ('fix', 'chrome.fix'):
            holder = c if where == 'fix' else (c.get('chrome') if isinstance(c.get('chrome'), dict) else None)
            add = [e['entry'] for e in new if e['where'] == where]
            if holder is None:
                if not add:
                    continue
                c['chrome'] = holder = {}
            cur = holder.get('fix') if isinstance(holder.get('fix'), list) else []
            keep = []
            for e in cur:
                if isinstance(e, dict) and 'blur' in e and isinstance(e.get('scrub'), dict):
                    if e['scrub'].get('key') != key:
                        res['dropped'] += 1
                        continue
                    res['kept'] += 1
                keep.append(e)
            for e in add:
                if not any(isinstance(o, dict) and o.get('blur') == e['blur'] and o.get('frames') == e.get('frames') and o.get('move') == e.get('move') for o in keep):
                    keep.append(e); res['added'] += 1
            if keep or 'fix' in holder:
                holder['fix'] = keep
    if res['added'] or res['dropped']:
        shutil.copyfile(clips_path, clips_path + '.bak')
        with open(clips_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(dump_clips(clips))
    return res


def reset(clips_path, names=()):
    """take this tool's entries out of clips.json; -> how many."""
    clips = _load(clips_path)
    n = 0
    for c in clips:
        if not isinstance(c, dict) or (names and c.get('name') not in names):
            continue
        for holder in (c, c.get('chrome') if isinstance(c.get('chrome'), dict) else None):
            if holder and isinstance(holder.get('fix'), list):
                keep = [e for e in holder['fix'] if not (isinstance(e, dict) and 'blur' in e and isinstance(e.get('scrub'), dict))]
                n += len(holder['fix']) - len(keep)
                holder['fix'] = keep
    if n:
        shutil.copyfile(clips_path, clips_path + '.bak')
        with open(clips_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(dump_clips(clips))
    return n


def verify(P, terms, backend, names=(), cache_dir=None, invert='auto', cfg=None, say=None):
    """Read the footage as it is on disk (METHOD 6). -> {'clips': {name: {'frames', 'read', 'hits': [...], 'stale',
    'entries', 'note'}}, 'readable', 'stale', 'unchecked'}. `unchecked` counts the clips that were not read: no
    picture on disk, a frame that does not decode, frames whose numbers have a break."""
    NS = _gate('name_scan_gate')
    allow = allow_list(P['qa'])
    reads = Reads(backend, cache_dir, invert, DEFAULTS['ocr_width'])
    out = {'version': VERSION, 'engine': ('%s %s' % (getattr(backend, 'name', 'engine'), getattr(backend, 'version', ''))).strip(), 'terms': [t.masked for t in terms], 'clips': {}}
    for c in P['clips']:
        if names and c['name'] not in names:
            continue
        F = clip_files(P, c)
        mine = scrub_entries(c)
        key = clip_key(c, P['project'])
        R = {'kind': F['kind'], 'frames': len(F['frames']) or (1 if F['page'] else 0), 'entries': len(mine), 'stale': sum(1 for _w, e in mine if e['scrub'].get('key') != key),
             'hits': [], 'read': 0, 'note': None, 'unchecked': False}
        before = reads.full_reads + reads.band_reads + reads.cached
        pics = []
        if F['kind'] == 'page':
            pics = ([(None, F['page'])] if F['page'] else []) + [(n, p) for n, p in F['chrome']]
        elif F['kind'] == 'still' or len(F['frames']) == 1:
            pics = [(1, p) for p in F['frames'][:1]]
        try:
            if F['kind'] != 'page' and len(F['frames']) > 1 and F['gaps']:
                R['note'], R['unchecked'] = 'the frames under broll/%s are not numbered 1, 2, 3, ... without a break: run extract_clips.py again' % c['name'], True
            elif F['kind'] != 'page' and len(F['frames']) > 1:
                n = len(F['frames'])
                extra = set()
                for _w, e in mine:
                    a, b = (e.get('frames') or [1, n])[:2]
                    extra |= {f for f in (a - 1, a, (a + b) // 2, b, b + 1) if 1 <= f <= n}
                _t, st = scrub_seq(F['frames'], F['take'], reads, terms, allow, None, F['fps'], cfg, detect_only=True, extra_frames=extra)
                R['hits'] = st['hits']
            elif not pics:
                R['note'], R['unchecked'] = 'no picture under broll/%s: run extract_clips.py first' % c['name'], True
            for num, path in pics:
                for ln in reads.read(F['take'], Frame(path)):
                    for a, b, level, term in NS.find_terms(terms, ln.get('text') or '', NS.LEVELS, allow):
                        R['hits'].append({'frame': num, 'file': os.path.basename(path), 'term': term.masked, 'level': level, 'box': [int(v) for v in ln['box'][:4]]})
        except Exception as e:                           # a frame that does not decode, an engine that fails: the clip was not checked, and the run says so
            R['note'], R['unchecked'] = 'not read (%s: %s)' % (type(e).__name__, str(e)[:120]), True
        R['read'] = reads.full_reads + reads.band_reads + reads.cached - before
        meta = os.path.join(F['dir'], 'meta.json')
        if mine and not R['unchecked'] and os.path.exists(meta) and os.path.getmtime(meta) + 1 < os.path.getmtime(P['clips_path']):
            R['note'] = 'broll/%s is older than clips.json: run extract_clips.py so the blur is in the frames' % c['name']
        out['clips'][c['name']] = R
        reads.save()
        if say:
            say(c['name'], R)
    out['readable'] = sum(len(r['hits']) for r in out['clips'].values())
    out['stale'] = sum(r['stale'] for r in out['clips'].values())
    out['unchecked'] = sum(1 for r in out['clips'].values() if r['unchecked'])
    return out


# ---------------------------------------------------------------- CLI
def _write_json(path, doc):
    os.makedirs(os.path.dirname(os.path.abspath(path)) or '.', exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, indent=1, sort_keys=True, ensure_ascii=False)
        f.write('\n')


def main(argv):
    if '-h' in argv or '--help' in argv:
        print(__doc__); return 0
    if '--selftest' in argv:
        return selftest()
    flags = ('--apply', '--verify', '--reset', '--no-cache', '--full-text', '--json')
    valued = ('--project', '--terms', '--term', '--backend', '--cache', '--step', '--invert', '--out')
    opts, extra_terms, names, i = {}, [], [], 0
    while i < len(argv):
        a = argv[i]
        if a in flags:
            opts[a] = True
        elif a in valued:
            if i + 1 >= len(argv):
                print('%s needs a value' % a); return 2
            if a == '--term':
                extra_terms.append(argv[i + 1])
            else:
                opts[a] = argv[i + 1]
            i += 1
        elif a.startswith('--'):
            print('unknown option %s' % a); print(__doc__.split('\n\n')[1]); return 2
        else:
            names.append(a)
        i += 1
    project = opts.get('--project', os.getcwd())
    if not os.path.isdir(project):
        print('no such project folder: %s' % project); return 2
    P = load_project(project)
    if P['clips'] is None:
        print('no clips.json in %s' % P['project']); return 2
    unknown = [n for n in names if n not in [c['name'] for c in P['clips']]]
    if unknown:
        print('not a clip of clips.json: %s' % ', '.join(unknown)); return 2
    if opts.get('--reset'):
        n = reset(P['clips_path'], names)
        print('%d entr%s of this tool taken out of %s%s' % (n, 'y' if n == 1 else 'ies', os.path.basename(P['clips_path']), ' (backup .bak); run extract_clips.py again' if n else ''))
        return 0
    try:
        NS, LG = _gate('name_scan_gate'), _gate('leak_gate')
    except Exception as e:
        print('this tool needs gates/name_scan_gate.py and gates/leak_gate.py with numpy and Pillow (%s: %s)' % (type(e).__name__, str(e)[:80])); return 2
    if opts.get('--terms'):
        try:
            extra_terms += [t.strip() for t in open(opts['--terms'], encoding='utf-8', errors='replace').read().splitlines() if t.strip() and not t.strip().startswith('#')]
        except OSError:
            print('cannot read %s' % opts['--terms']); return 2
    terms, bad = NS.load_terms(P['project'], P['qa'], extra_terms)
    if bad:
        print(bad); return 2
    if not terms:
        print('no term to look for: list the names in BRIEF.md "## Never on screen" or qa.json "never_on_screen", or pass --term / --terms'); return 2
    backend, note = LG.pick_backend(opts.get('--backend', 'auto'), fastest=True)
    if backend is None:
        print('no text engine: %s' % note); return 2
    cache_dir = None if opts.get('--no-cache') else os.path.join(P['project'], opts.get('--cache', os.path.join('out', 'name_scrub_cache')))
    cfg = {}
    if opts.get('--step'):
        try:
            cfg['step_s'] = cfg['slow_step_s'] = max(0.0, float(opts['--step']))
        except ValueError:
            print('--step takes a number of seconds'); return 2
    invert = opts.get('--invert', 'auto')
    if invert not in ('auto', 'always', 'never'):
        print('--invert takes auto, always or never'); return 2
    full = bool(opts.get('--full-text'))
    quiet = bool(opts.get('--json'))
    print_ = (lambda *a: None) if quiet else print
    print_('%d term%s (%s), text engine %s %s' % (len(terms), '' if len(terms) == 1 else 's', ', '.join(t.text if full else t.masked for t in terms), backend.name, backend.version))
    if opts.get('--verify'):
        def say(name, R):
            print_('  %-10s %-5s %4d frames  %3d read  %s%s%s' % (name, R['kind'], R['frames'], R['read'], 'clean' if not R['hits'] else '%d place%s where a term reads' % (len(R['hits']), '' if len(R['hits']) == 1 else 's'),
                                                              ', %d stale entr%s (the clip changed)' % (R['stale'], 'y' if R['stale'] == 1 else 'ies') if R['stale'] else '', ('  ' + R['note']) if R['note'] else ''))
            for h in R['hits'][:6]:
                print_('      frame %s  "%s"  %s  line at %s' % (h.get('file') or h['frame'], h['term'], h['level'], h['box']))
        V = verify(P, terms, backend, names, cache_dir, invert, cfg, say)
        _write_json(os.path.join(P['project'], 'out', 'name_scrub_verify.json'), V)
        if quiet:
            print(json.dumps(V, indent=1, sort_keys=True, ensure_ascii=False))
        print_('verify: %d place%s where a term can still be read, %d stale entr%s%s -> out/name_scrub_verify.json%s' % (
            V['readable'], '' if V['readable'] == 1 else 's', V['stale'], 'y' if V['stale'] == 1 else 'ies',
            ', %d clip%s not read (see the note beside %s)' % (V['unchecked'], '' if V['unchecked'] == 1 else 's', 'it' if V['unchecked'] == 1 else 'each') if V['unchecked'] else '',
            '' if not (V['readable'] or V['stale']) else '\n  run: python tools/name_scrub.py --apply, then python extract_clips.py, then --verify again'))
        return 1 if V['readable'] or V['stale'] or V['unchecked'] else 0

    def say(name, R):
        lv = ', '.join('%d %s' % (n, k) for k, n in sorted((R.get('levels') or {}).items()))
        print_('  %-10s %-5s %4d frames  %3d read now (%d from the cache), %d crops  %d followed%s -> %d entr%s%s%s%s' % (
            name, R['kind'], R['frames'], R['read_now'], R['cached'], R['crops'], R['followed'], (' (%s)' % lv) if lv else '', len(R['entries']), 'y' if len(R['entries']) == 1 else 'ies',
            ', %d wide' % R['wide'] if R['wide'] else '', ', %d STILL READABLE' % R['still'] if R['still'] else '', ('  ' + R['note']) if R['note'] else ''))
    doc = make_plan(P, terms, backend, names, cache_dir, invert, cfg, say)
    out = opts.get('--out') or os.path.join(P['project'], 'out', 'name_scrub.json')
    _write_json(out, doc)
    if quiet:
        print(json.dumps(doc, indent=1, sort_keys=True, ensure_ascii=False))
    S = doc['summary']
    print_('%d entr%s over %d clip%s, %d read now and %d from the cache%s%s -> %s' % (
        S['entries'], 'y' if S['entries'] == 1 else 'ies', S['clips'], '' if S['clips'] == 1 else 's', S['read_now'], S['cached'],
        '; %d wide cover%s to look at' % (S['wide'], '' if S['wide'] == 1 else 's') if S['wide'] else '',
        '; %d place%s where the term still reads through its blur' % (S['still_readable'], '' if S['still_readable'] == 1 else 's') if S['still_readable'] else '', out))
    if opts.get('--apply'):
        res = apply_plan(doc, P['clips_path'], P['project'])
        print_('applied to %s: %d added, %d kept, %d stale dropped%s' % (os.path.basename(P['clips_path']), res['added'], res['kept'], res['dropped'],
                                                                         ' (backup .bak) -> python extract_clips.py, then python tools/name_scrub.py --verify' if res['added'] or res['dropped'] else ''))
        if res['dropped']:
            print_('  the dropped entries belonged to frames that have changed: after extract_clips.py run --apply once more, it reads the new frames')
    elif S['entries']:
        print_('  next: python tools/name_scrub.py --apply')
    return 1 if S['still_readable'] or S['failed'] else 0


def selftest():
    """Synthetic pages in a test font that a small reader of its own reads back (gates/name_scan_gate.py FixReader), so
    the run is the same on every machine: stills, a hold, a scroll, typing, a project with apply / verify / reset,
    extract_clips.py on a synthetic recording, and one page in a real font when a text engine is installed."""
    import subprocess, tempfile
    import numpy as np
    from PIL import Image
    NS, LG = _gate('name_scan_gate'), _gate('leak_gate')
    t_start = time.time()
    tmp = tempfile.mkdtemp(prefix='name_scrub_')
    fails = [0]

    def t(cond, label, detail=''):
        fails[0] += 0 if cond else 1
        print('  %s  %s%s' % ('PASS' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:320]) if detail and not cond else ''))

    L1, L2, L3, L4, L5 = ('WORKSPACE ACME AIR ORDERS', 'CATALOG ACME_AIR_SALES.ORDERS_2026', 'ACME CONSOLE 5.3 FOR ACME UTILITIES', 'CALL THE ACME AID DESK',
                          'ACMEAIR-PROD-01 AND ACME AIR TOO')
    DOC = [(40, 30, L1), (40, 60, L2), (40, 90, L3), (40, 120, L4), (40, 150, L5), (40, 330, 'LATE ORDERS 1284'), (40, 560, 'OWNER ACME AIR OPERATIONS'), (40, 600, 'END OF PAGE')]

    def doc(s=2, w=960, h=900, lines=DOC):
        d = np.full((h * s // 2, w * s // 2), 240, np.uint8)
        for x, y, text in lines:
            NS.fix_draw(d, x * s // 2, y * s // 2, text, s, 30)
        return d

    def shot(d, shift=0, pointer=None, typed=None, s=2):
        """the fictional console: a dark header that stays, and the page under it at a scroll position."""
        k = s // 2
        W, H = 960 * k, 540 * k
        a = np.full((H, W), 240, np.uint8)
        a[0:40 * k, :] = 44
        NS.fix_draw(a, 16 * k, 13 * k, 'ACME CONSOLE', s, 232)
        a[40 * k:H] = d[shift * k:shift * k + H - 40 * k]
        if typed:
            NS.fix_draw(a, 500 * k, 480 * k, typed, s, 30)
        if pointer:
            a[pointer[1]:pointer[1] + 12, pointer[0]:pointer[0] + 8] = 10
        return a

    def save(frames, folder, quality=92):
        os.makedirs(folder, exist_ok=True)
        out = []
        for k, a in enumerate(frames, 1):
            out.append(os.path.join(folder, 'f_%03d.jpg' % k))
            Image.fromarray(a).convert('RGB').save(out[-1], quality=quality)
        return out

    def blurred(path, entries, n, k=1.0):
        """the frame as extract_clips.py would write it with these entries (clip px -> image px by 1 / k)."""
        im = Image.open(path).convert('RGB')
        for e in entries:
            b = entry_box(e, n)
            if b:
                blur_box(im, [int(math.floor(b[0] / k)), int(math.floor(b[1] / k)), int(math.ceil(b[2] / k)), int(math.ceil(b[3] / k))], e['blur'][4] / k)
        return im

    def readable(files, entries, terms, s=2, allow=(), k=1.0, every=1):
        """[(frame, lines)] on which a term still reads once the entries are applied: every frame is read (or every
        `every`-th and the last)."""
        rd, bad = NS.FixReader(s), []
        for n, p in enumerate(files, 1):
            if (n - 1) % every and n != len(files):
                continue
            left = [ln['text'] for ln in rd.recognize(blurred(p, entries, n, k)) if NS.find_terms(terms, ln['text'], NS.LEVELS, allow)]
            if left:
                bad.append((n, left))
        return bad

    try:
        terms = [NS.Term('Acme Air')]
        D = doc()
        still = Image.fromarray(shot(D)).convert('RGB')
        truth = {'L1': NS.fix_span(40, L1, 10, 18), 'L2': NS.fix_span(40, L2, 8, 16), 'L4': NS.fix_span(40, L4, 9, 17), 'L5a': NS.fix_span(40, L5, 0, 7), 'L5b': NS.fix_span(40, L5, 20, 28)}
        rows = {'L1': 70, 'L2': 100, 'L4': 160, 'L5a': 190, 'L5b': 190}

        def on_still(reader, allow=()):
            sp = Spans(reader, LG.read_line)
            return occurrences(still, reader.recognize(still), terms, allow, sp), sp

        def match(occ, name):
            xa, xb = truth[name]
            return [o for o in occ if abs(o['line'][1] - rows[name]) <= 2 and o['box'][0] <= xa and o['box'][0] + o['box'][2] >= xb and o['box'][0] >= xa - 5 and o['box'][0] + o['box'][2] <= xb + 5]

        def after(occ):
            im = still.copy()
            for o in occ:
                blur_box(im, o['box'], o['r'])
            return [ln['text'] for ln in NS.FixReader(2).recognize(im)]

        # ---- a still: where the blur lands, and what it leaves alone
        occ, sp = on_still(NS.FixReader(2))
        t(len(occ) == 5 and all(len(match(occ, n)) == 1 for n in truth), 'five occurrences on the page, each box on the letters of the term and within 5 px of them', [(o['box'], o['method']) for o in occ])
        t(sorted(o['method'] for o in occ) == ['span', 'span', 'span', 'word', 'word'] and sorted(o['level'] for o in occ) == ['near', 'word', 'word', 'word', 'word'],
          'two words of the engine that spell the term are taken as they are; a term inside an identifier, and a look-alike, are searched for', [(o['method'], o['level']) for o in occ])
        txt = after(occ)
        t(txt[0] == 'acme console' and 'acme console 5.3 for acme utilities' in txt and not any(NS.find_terms(terms, x) for x in txt), 'after the blur no term reads; "Acme Console" and "Acme Utilities" are untouched', txt)
        t(all(x in txt for x in ('workspace', 'orders', 'catalog', '_sales.orders_2026', '-prod-01 and', 'too', 'call the', 'desk')),
          'the text on both sides of each blur still reads, letter for letter: "catalog" and "_sales.orders_2026", "-prod-01 and" and "too"', txt)
        t(all(o['r'] == 7 and o['box'][3] == 18 and not o['still'] and not o['wide'] for o in occ), 'radius 7 for 14 px text (0.45 x the height, never under 6); the line is read again after the blur')
        occ2, _ = on_still(NS.FixReader(2), allow=['Acme Aid'])
        t(len(occ2) == 4 and not match(occ2, 'L4') and 'call the acme aid desk' in after(occ2), 'a look-alike word listed in allow is not blurred')
        occ3, _ = on_still(NS.FixReader(2, words=False))
        t(len(occ3) == 5 and all(len(match(occ3, n)) == 1 for n in truth) and all(o['method'] == 'span' for o in occ3), 'an engine that gives no word boxes: the same five boxes, all by reading narrower crops', [(o['box'], o['method']) for o in occ3])
        occ4, sp4 = on_still(NS.FixReader(2, words=False, flaky=5))
        t(len(occ4) == 5 and all(len(match(occ4, n)) == 1 for n in truth) and sp4.reads > _.reads, 'an engine that misreads some crops the first time: the same five boxes, with more crops read', (sp4.reads, _.reads))

        class Blind(NS.FixReader):                           # reads whole pictures, cannot read a line again from a crop
            def read_line(self, im, variant=0):
                return ''
        for words in (True, False):
            occ5, _5 = on_still(Blind(2, words=words))
            wide = [o for o in occ5 if o['wide']]
            t(len(wide) >= 3 and not any(NS.find_terms(terms, x) for x in after(occ5)), 'a term that cannot be read again from its line gets a wider cover, marked wide (%s)' % ('the words it touches' if words else 'its share of the line and three characters each side'),
              [(o['box'], o['method']) for o in occ5])

        class Stubborn(NS.FixReader):                        # keeps reading the term whatever the pixels say
            def read_line(self, im, variant=0):
                return 'acme air'
        occ6, _6 = on_still(Stubborn(2, words=False))
        t(occ6 and all(o['still'] for o in occ6) and all(o['r'] > 7 for o in occ6), 'a term that still reads through its blur is tried with a larger box and radius, then reported')
        strip = np.full((14, 80, 3), 240, np.uint8)
        g = strip[:, :, 0].copy()
        NS.fix_draw(g, 4, 0, 'AB', 2, 30); NS.fix_draw(g, 36, 0, 'A', 2, 30); NS.fix_draw(g, 46, 0, '_', 2, 30); NS.fix_draw(g, 56, 0, 'B', 2, 30)     # A_B drawn with no gaps
        strip[:] = g[:, :, None]
        cuts, hard, inked = glyph_cuts(strip, 12.0)
        softs = [c for c, h in zip(cuts, hard) if not h]
        t([c for c, h in zip(cuts, hard) if h] == [0, 15, 31, 70] and softs and all(46 <= c < 56 for c in softs),
          'glyph cuts: every gap is a hard cut; letters joined by an underscore are cut in the underscore', list(zip(cuts, hard)))
        t(glyph_cuts(np.full((14, 60, 3), 240, np.uint8), 12.0)[0] == [], 'a strip with no ink has no cuts')

        # ---- a hold with a wandering pointer: one screen, one read, one entry per occurrence
        hold = save([shot(D, 0, pointer=(600 + 9 * k, 300 + 5 * k)) for k in range(14)], os.path.join(tmp, 'p', 'broll', 'hold'))
        rd = NS.FixReader(2)
        reads, sp = Reads(rd, None, 'never'), Spans(rd, LG.read_line)
        tracks, st = scrub_seq(hold, 'recording', reads, terms, [], sp)
        es = entries_of(tracks, 1.0, 'key')
        t(st['screens'] == 1 and reads.full_reads == 1 and st['bands'] >= 1 and len(es) == 5 and all(e['frames'] == [1, 14] and 'move' not in e for e in es),
          'hold: the frame is read once, the pointer costs %d reads of a few rows, five entries over all 14 frames, none moves' % reads.band_reads, (st, es))
        t(readable(hold, es, terms) == [] and len(readable(hold, [], terms, every=4)) == 5, 'hold: with the entries none of the 14 frames shows a term; without them each of the 5 that were read does')
        rd_i = NS.FixReader(2)
        ri = Reads(rd_i, None, 'always')
        both = ri.read('recording', Frame(hold[0]))
        t(rd_i.reads == 2 and [ln['text'] for ln in both] == [ln['text'] for ln in Reads(NS.FixReader(2), None, 'never').read('recording', Frame(hold[0]))],
          'the second read with inverted colours adds only lines the first one did not give')

        # ---- a scroll under a fixed header: the blur follows, starts when a name comes in, ends when it has gone
        sc_frames = [shot(D, 0)] * 3 + [shot(D, 8 * (k + 1)) for k in range(20)] + [shot(D, 160)] * 3
        scroll = save(sc_frames, os.path.join(tmp, 'p', 'broll', 'scroll'))
        cache = os.path.join(tmp, 'cache')
        rd = NS.FixReader(2)
        reads, sp = Reads(rd, cache, 'never'), Spans(rd, LG.read_line)
        tracks, st = scrub_seq(scroll, 'recording', reads, terms, ['Acme Aid'], sp)
        es = entries_of(tracks, 1.0, 'key')
        reads.save()
        moving = [e for e in es if 'move' in e]
        shown = readable(scroll, es, terms, allow=['Acme Aid'])
        t(shown == [], 'scroll: no frame of 26 shows a term once the entries are applied', shown[:3])
        t(moving and all(m[1] <= 0 and m[0] == 0 for e in moving for m in e['move']) and any(e['move'][-1][1] <= -100 for e in moving), 'scroll: the entries carry the offsets of the scroll (up, never sideways)', [e['move'][-1] for e in moving])
        late = [e for e in es if e['frames'][0] > 8]
        gone = [e for e in es if e['frames'][1] < 18]
        t(late and gone, 'scroll: a name that scrolls in gets its blur from the frame it comes in on (%s); one that leaves under the header loses it there (%s)' % (
            [e['frames'][0] for e in late], [e['frames'][1] for e in gone]), [e['frames'] for e in es])
        t(st['screens'] <= 14 and reads.full_reads == st['screens'], 'scroll: %d of 26 frames went to the engine whole' % reads.full_reads, st)
        t(os.path.exists(os.path.join(cache, 'recording.json')) and all(re.match(r'[0-9a-f]{40}(@\d+-\d+)?\|fixreader\|1\|', k) for k in json.load(open(os.path.join(cache, 'recording.json')))['reads']),
          'the cache is one file per take, keyed by the sha1 of the frame file and the engine')
        rd2 = NS.FixReader(2)
        reads2, sp2 = Reads(rd2, cache, 'never'), Spans(rd2, LG.read_line)
        tracks2, st2 = scrub_seq(scroll, 'recording', reads2, terms, ['Acme Aid'], sp2)
        t(reads2.full_reads == 0 and rd2.reads == 0 and reads2.cached == reads.full_reads and entries_of(tracks2, 1.0, 'key') == es, 'a second run reads no frame again and writes the same entries')
        reads3 = Reads(NS.FixReader(2), cache, 'never')
        _t, st3 = scrub_seq(scroll, 'recording', reads3, [NS.Term('Acme Console')], [], Spans(reads3.be, LG.read_line))
        t(reads3.cached >= 3 and reads3.full_reads < reads.full_reads and len(_t) >= 1,
          'another term list on the same frames: %d reads come from the cache, %d frames are new to it (which frames are read depends on what is followed)' % (reads3.cached, reads3.full_reads))

        class Misses(NS.FixReader):                          # the third whole picture comes back empty: a read that failed
            def recognize(self, im):
                out = NS.FixReader.recognize(self, im)
                return [] if self.reads == 3 else out
        rd = Misses(2)
        tracks, st = scrub_seq(scroll, 'recording', Reads(rd, None, 'never'), terms, ['Acme Aid'], Spans(rd, LG.read_line))
        t(rd.reads >= 4 and readable(scroll, entries_of(tracks, 1.0, 'key'), terms, allow=['Acme Aid'], every=2) == [], 'a read that misses every name on one screen lets nothing through: the names are followed by their pixels')

        # ---- typing: the name is there from the frame its last letter is typed
        word = 'USE ACME AIR'
        typed = save([shot(D, 0, typed=word[:max(0, k - 2)]) for k in range(20)], os.path.join(tmp, 'typed'))
        rd = NS.FixReader(2)
        reads = Reads(rd, None, 'never')
        tracks, st = scrub_seq(typed, 'recording', reads, terms, ['Acme Aid'], Spans(rd, LG.read_line))
        es = entries_of(tracks, 1.0, 'key')
        new = [e for e in es if e['blur'][0] > 480]
        t(len(new) == 1 and 13 <= new[0]['frames'][0] <= 16 and new[0]['frames'][1] == 20 and readable(typed, es, terms, allow=['Acme Aid']) == [],
          'typing: the typed name is found by reading the rows that changed (%d such reads, 1 whole frame) and is blurred from frame %s on' % (reads.band_reads, new and new[0]['frames'][0]), es)

        # ---- a project: plan, apply, extract, verify, re-cut, reset
        P_dir = os.path.join(tmp, 'p')
        Image.fromarray(shot(D)).convert('RGB').save(os.path.join(P_dir, 'broll', 'hold', 'unused.png'))          # not a frame: left alone
        big = doc(4)                                         # a still that was extracted at 1920 and saved at 960 wide
        os.makedirs(os.path.join(P_dir, 'broll', 'q')); os.makedirs(os.path.join(P_dir, 'broll', 'nb'))
        Image.fromarray(shot(big, 0, s=4)).convert('RGB').resize((960, 540), Image.NEAREST).save(os.path.join(P_dir, 'broll', 'q', 'f_001.jpg'), quality=94)
        Image.fromarray(D[:700]).convert('RGB').save(os.path.join(P_dir, 'broll', 'nb', 'page.jpg'), quality=94)
        Image.fromarray(shot(D, 0)).convert('RGB').save(os.path.join(P_dir, 'broll', 'nb', 'chrome_0.jpg'), quality=93)
        Image.fromarray(shot(D, 300)).convert('RGB').save(os.path.join(P_dir, 'broll', 'nb', 'chrome_1.jpg'), quality=93)
        plain = doc(lines=[(40, 30, 'ORDERS BY REGION'), (40, 60, 'ACME CONSOLE 5.3'), (40, 90, 'WEST 412 NORTH 388')])
        save([shot(plain, 0, pointer=(300 + 20 * k, 300)) for k in range(6)], os.path.join(P_dir, 'broll', 'plain'))
        hand = {'blur': [900, 500, 20, 12, 6]}
        clips = [{'name': 'hold', 'kind': 'seq', 'shows': 'the workspace list', 't0': 1.0, 't1': 1.47, 'crop': [0, 0, 960, 540], 'fix': [hand]},
                 {'name': 'scroll', 'kind': 'seq', 't0': 2.0, 't1': 3.27, 'crop': [0, 0, 960, 540]},
                 {'name': 'q', 'kind': 'still', 't': 4.0, 'crop': [0, 0, 1920, 1080], 'width': 960},
                 {'name': 'nb', 'kind': 'page', 'band': [0, 40, 960, 500], 'layers': [{'t': 5.0, 'off': 0}, {'t': 5.5, 'off': 200}], 'chrome': {}},
                 {'name': 'plain', 'kind': 'seq', 't0': 6.0, 't1': 6.2, 'crop': [0, 0, 960, 540]}]
        cpath = os.path.join(P_dir, 'clips.json')
        json.dump(clips, open(cpath, 'w', encoding='utf-8'), indent=1)
        json.dump({'never_on_screen': ['Acme Air'], 'name_scan': {'allow': 'Acme Aid'}}, open(os.path.join(P_dir, 'qa.json'), 'w', encoding='utf-8'))
        P = load_project(P_dir)
        terms_p, bad = NS.load_terms(P['project'], P['qa'])
        t(bad is None and [x.text for x in terms_p] == ['Acme Air'] and allow_list(P['qa']) == ['Acme Aid'], 'the terms and the allowed look-alikes come from qa.json')
        plan = make_plan(P, terms_p, NS.FixReader(2), cache_dir=os.path.join(P_dir, 'out', 'name_scrub_cache'), invert='never')
        C = plan['clips']
        n_e = {k: len(v['entries']) for k, v in C.items()}
        t(n_e == {'hold': 4, 'scroll': n_e['scroll'], 'q': 4, 'nb': 5 + 4 + 1, 'plain': 0} and n_e['scroll'] >= 5 and C['plain']['screens'] == 1,
          'plan: 4 entries on the hold, 4 on the still, 5 on the page and 4 + 1 on its two chrome frames, none on the clip that shows no term', n_e)
        q = sorted(e['entry']['blur'] for e in C['q']['entries'])
        s0 = sorted(o['box'] + [o['r']] for o in occ2)
        t(all(abs(a - 2 * b) <= 3 for qa_, sb in zip(q, s0) for a, b in zip(qa_[:4], sb[:4])) and all(e[4] == 14 for e in q) and all('frames' not in e['entry'] for e in C['q']['entries']),
          'a still saved at half its extracted width: the entries are in clip px (twice the picture), radius doubled, no frame range', (q, s0))
        t(sorted(e['entry'].get('frames') for e in C['nb']['entries'] if e['where'] == 'chrome.fix') == [[0, 0]] * 4 + [[1, 1]] and all('frames' not in e['entry'] for e in C['nb']['entries'] if e['where'] == 'fix'),
          'a page: plain entries for page.jpg (doc px), entries on chrome_0 and chrome_1 carry the number of their frame')
        blob = json.dumps(plan).lower()
        t('acme air' not in blob and 'acme_air' not in blob and plan['terms'] == ['A' + NS.ELLIPSIS + ' (7)'] and plan['summary']['still_readable'] == 0, 'the plan holds no term and no recognised text')
        before = open(cpath, 'rb').read()
        res = apply_plan(plan, cpath)
        after_clips = json.load(open(cpath, encoding='utf-8'))
        by = {c['name']: c for c in after_clips}
        t(res == {'added': sum(n_e.values()), 'dropped': 0, 'kept': 0} and os.path.exists(cpath + '.bak') and open(cpath + '.bak', 'rb').read() == before, 'apply: every entry is added and clips.json.bak holds the file as it was', res)
        t(by['hold']['fix'][0] == hand and len(by['hold']['fix']) == 5 and len(by['nb']['chrome']['fix']) == 5 and 'fix' not in by['plain'] and by['hold']['shows'] == 'the workspace list'
          and all(e['scrub']['key'] == clip_key(by['hold'], P_dir) for e in by['hold']['fix'][1:]), 'apply: a hand-made blur and every other key stay; a clip with nothing to blur is not touched')
        text = open(cpath, encoding='utf-8').read()
        t(json.loads(dump_clips(after_clips)) == after_clips and max(len(x) for x in text.splitlines()) < 2500 and text.count('\n') < 160, 'clips.json is written one entry a line: %d lines for %d entries' % (text.count('\n'), sum(n_e.values())))
        t(apply_plan(plan, cpath) == {'added': 0, 'dropped': 0, 'kept': sum(n_e.values())} and open(cpath, encoding='utf-8').read() == text, 'a second apply adds nothing and leaves the file as it is')
        P = load_project(P_dir)
        V = verify(P, terms_p, NS.FixReader(2), cache_dir=os.path.join(P_dir, 'out', 'name_scrub_cache'), invert='never')
        t(V['readable'] > 0 and V['stale'] == 0 and V['clips']['plain']['hits'] == [] and 'acme air' not in json.dumps(V).lower(), 'verify before extract_clips.py has run: the frames still show the term, and the report says where without naming it', V['readable'])
        for c in after_clips:                                # what extract_clips.py does with the entries (the real thing is run further down)
            F = clip_files(P, c)
            for n, path in enumerate(F['frames'], 1):
                blurred(path, [e for e in c.get('fix', [])], n, F['k']).save(path, quality=92)
            if F['page']:
                blurred(F['page'], c.get('fix', []), None).save(F['page'], quality=94)
            for num, path in F['chrome']:
                blurred(path, c['chrome'].get('fix', []), num).save(path, quality=93)
        V = verify(P, terms_p, NS.FixReader(2), cache_dir=os.path.join(P_dir, 'out', 'name_scrub_cache'), invert='never')
        t(V['readable'] == 0 and V['stale'] == 0 and all(r['read'] >= 1 for r in V['clips'].values()), 'verify after the blur is in the frames: nothing reads, on every distinct screen and at both ends of every entry', V)
        plan2 = make_plan(P, terms_p, NS.FixReader(2), invert='never')
        t(plan2['summary']['entries'] == 0 and apply_plan(plan2, cpath)['added'] == 0 and open(cpath, encoding='utf-8').read() == text, 'a plan made on blurred frames finds nothing and changes nothing: what is there stays')
        by['scroll']['t0'] = 2.2                             # the clip is re-cut: its entries no longer fit its frames
        open(cpath, 'w', encoding='utf-8').write(dump_clips(after_clips))
        P = load_project(P_dir)
        V = verify(P, terms_p, NS.FixReader(2), names=['scroll'], invert='never')
        t(V['stale'] == n_e['scroll'] and V['clips']['scroll']['stale'] == n_e['scroll'], 'a re-cut clip: verify counts its entries as stale')
        res = apply_plan(make_plan(P, terms_p, NS.FixReader(2), names=['scroll'], invert='never'), cpath)
        t(res['dropped'] == n_e['scroll'] and res['kept'] == 0, 'and the next apply drops them', res)
        n = reset(cpath)
        left = {c['name']: c for c in json.load(open(cpath, encoding='utf-8'))}
        t(n == sum(n_e.values()) - n_e['scroll'] and left['hold']['fix'] == [hand] and left['nb']['chrome']['fix'] == [] and not scrub_entries(left['q']), 'reset takes this tool\'s entries out and leaves the hand-made blur', n)
        take = {'name': 'x', 'kind': 'seq', 'file': 'take.mp4', 't0': 1.0, 't1': 2.0, 'crop': [0, 0, 960, 540]}
        open(os.path.join(tmp, 'take.mp4'), 'wb').write(b'0' * 100)
        k1 = clip_key(take, tmp)
        same = clip_key(dict(take, fix=[hand], shows='a note', name='y'), tmp) == k1
        other = clip_key(dict(take, t0=1.2), tmp) != k1 and clip_key(dict(take, crop=[0, 0, 960, 500]), tmp) != k1
        open(os.path.join(tmp, 'take.mp4'), 'wb').write(b'0' * 101)
        t(same and other and clip_key(take, tmp) != k1 and clip_key(take) == clip_key(take, os.path.join(tmp, 'nowhere')),
          'the key of a clip: its fixes and notes do not change it; its window, its crop and a recording of another size do')

        # ---- frame numbers past 999, a frame that does not decode, a clips.json kept in a sub-folder
        O_dir = os.path.join(tmp, 'o')
        dot = Image.new('RGB', (8, 8), (240, 240, 240))
        for clip, nums in (('long', (99, 100, 101, 1000)), ('short', (1, 2, 3))):
            os.makedirs(os.path.join(O_dir, 'broll', clip))
            for k in nums:
                dot.save(os.path.join(O_dir, 'broll', clip, 'f_%03d.jpg' % k), quality=60)
        Fl, Fs = (clip_files({'broll': os.path.join(O_dir, 'broll')}, {'name': n_, 'kind': 'seq'}) for n_ in ('long', 'short'))
        t([os.path.basename(p) for p in Fl['frames']] == ['f_099.jpg', 'f_100.jpg', 'f_101.jpg', 'f_1000.jpg'] and Fl['gaps'] and not Fs['gaps'],
          'frames are taken in the order of their numbers (f_1000 after f_101), and a break in the numbers is seen')
        save([shot(D, 0)], os.path.join(O_dir, 'broll', 'short'))
        open(os.path.join(O_dir, 'broll', 'short', 'f_002.jpg'), 'wb').write(b'not a picture')
        os.makedirs(os.path.join(O_dir, 'cfg'))
        save([shot(D, 0)] * 3, os.path.join(O_dir, 'broll', 'ok'))
        open(os.path.join(O_dir, 'recording.mp4'), 'wb').write(b'0' * 64)
        json.dump({'clips': 'cfg/clips.json'}, open(os.path.join(O_dir, 'film.json'), 'w', encoding='utf-8'))
        json.dump([{'name': n_, 'kind': 'seq', 't0': 0.0, 't1': 0.1, 'crop': [0, 0, 960, 540]} for n_ in ('long', 'short', 'ok')], open(os.path.join(O_dir, 'cfg', 'clips.json'), 'w', encoding='utf-8'))
        PO = load_project(O_dir)
        plan_o = make_plan(PO, terms, NS.FixReader(2), invert='never')
        Vo = verify(PO, terms, NS.FixReader(2), invert='never')
        notes = ' | '.join(plan_o['summary']['notes'])
        t(plan_o['summary']['failed'] == 2 and 'f_002.jpg is not a picture' in notes and 'not numbered 1, 2, 3' in notes and Vo['unchecked'] == 2 and 'f_002.jpg' in Vo['clips']['short']['note']
          and len(Vo['clips']['ok']['hits']) >= 4, 'a clip with a frame that does not decode, or with a break in its numbers, is reported by name in the plan and in verify; the other clips are still read', (notes, Vo['unchecked']))
        r1 = apply_plan(plan_o, PO['clips_path'], PO['project'])
        r2 = apply_plan(make_plan(load_project(O_dir), terms, NS.FixReader(2), invert='never'), PO['clips_path'], PO['project'])
        t(r1['added'] >= 4 and r2 == {'added': 0, 'dropped': 0, 'kept': r1['added']}, 'a clips.json in a sub-folder: the second apply keeps what the first one wrote', (r1, r2))

        # ---- the command line, without an engine
        say = lambda *a: main(list(a))
        import io, contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = [say('--project', os.path.join(tmp, 'nowhere')), say('--project', P_dir, 'no_such_clip'), say('--project', P_dir, '--frobnicate'), say('--project', P_dir, '--reset')]
            empty = os.path.join(tmp, 'empty'); os.makedirs(empty)
            json.dump(clips, open(os.path.join(empty, 'clips.json'), 'w'))
            rc.append(say('--project', empty))
        keep = open(os.path.join(empty, 'clips.json'), 'rb').read()
        t(rc == [2, 2, 2, 0, 2] and 'no term to look for' in buf.getvalue() and not os.path.exists(os.path.join(empty, 'out')) and json.loads(keep) == clips,
          'command line: no project, an unknown clip and an unknown option exit 2; a project with no term exits 2 and writes nothing', (rc, buf.getvalue()[-200:]))

        # ---- extract_clips.py itself, on a synthetic recording (ffmpeg): plan, apply, extract, verify
        ex = os.path.join(HERE, '..', 'extract_clips.py')
        E_dir = os.path.join(tmp, 'e')
        os.makedirs(E_dir)
        rec = os.path.join(E_dir, 'recording.mp4')
        D4 = doc(4)
        e_frames = [shot(D4, 0, s=4)] * 2 + [shot(D4, 12 * (k + 1), s=4) for k in range(4)] + [shot(D4, 48, s=4)] * 2
        try:
            ff = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '1920x1080', '-r', '30', '-i', '-', '-c:v', 'libx264',
                                   '-preset', 'ultrafast', '-crf', '12', '-pix_fmt', 'yuv420p', rec], stdin=subprocess.PIPE)
            for a in e_frames:
                ff.stdin.write(a.tobytes())
            ff.stdin.close()
            have = ff.wait() == 0 and os.path.exists(rec)
        except OSError:
            have = False
        if not have or not os.path.exists(ex):
            print('  note  ffmpeg or extract_clips.py not found: the round trip through extract_clips.py was not run')
        else:
            ecl = os.path.join(E_dir, 'clips.json')
            json.dump([{'name': 'nb', 'kind': 'seq', 't0': 0.0, 't1': 8 / 30.0, 'crop': [0, 0, 1920, 1080]}, {'name': 'head', 'kind': 'seq', 't0': 5 / 30.0, 't1': 8 / 30.0, 'crop': [0, 0, 1920, 80]}],
                      open(ecl, 'w', encoding='utf-8'))
            json.dump({'never_on_screen': ['Acme Air'], 'name_scan': {'allow': ['Acme Aid']}}, open(os.path.join(E_dir, 'qa.json'), 'w', encoding='utf-8'))

            def extract():
                r = subprocess.run([sys.executable, ex, rec, ecl, '--out', os.path.join(E_dir, 'broll')], capture_output=True, text=True)
                return r.returncode == 0, (r.stderr or r.stdout)[-300:]
            ok1, err1 = extract()
            PE = load_project(E_dir)
            files = clip_files(PE, PE['clips'][0])['frames'] if ok1 else []
            raw = {os.path.basename(p): open(p, 'rb').read() for p in files}
            tail_raw = [open(p, 'rb').read() for p in clip_files(PE, PE['clips'][1])['frames']] if ok1 else []
            t(ok1 and len(files) == 8 and len(readable(files, [], terms, 4, ['Acme Aid'], every=7)) == 2, 'extract_clips.py writes the 8 frames of a synthetic 1080p recording, with the term on them', err1)
            if ok1:
                plan_e = make_plan(PE, terms, NS.FixReader(4), cache_dir=os.path.join(E_dir, 'out', 'name_scrub_cache'), invert='never')
                res = apply_plan(plan_e, ecl)
                ok2, err2 = extract()
                PE = load_project(E_dir)
                Ve = verify(PE, terms, NS.FixReader(4), invert='never')
                t(res['added'] >= 4 and plan_e['clips']['head']['entries'] == [] and any('move' in e['entry'] for e in plan_e['clips']['nb']['entries']), 'the plan on real extracted frames: entries that move with the scroll, none for the clip that shows no term', res)
                t(ok2 and Ve['readable'] == 0 and Ve['stale'] == 0 and readable(files, [], terms, 4, ['Acme Aid']) == [], 'after apply and a second extract_clips.py no frame shows the term (all 8 read), and verify agrees', (err2, Ve['readable']))
                t([open(p, 'rb').read() for p in clip_files(PE, PE['clips'][1])['frames']] == tail_raw and any(open(p, 'rb').read() != raw[os.path.basename(p)] for p in files),
                  'the clip with no entry is byte for byte what it was; the clip with entries changed')

        # ---- a real font and a real engine, when one is installed
        try:
            be, note = LG.pick_backend('auto', fastest=True)
        except Exception as e:
            be, note = None, type(e).__name__
        if be is None:
            print('  note  no text engine on this machine (%s): the exact span was exercised on the test double only' % str(note)[:60])
        else:
            from PIL import ImageDraw
            f17, f15 = LG._font(17), LG._font(15)
            im = Image.new('RGB', (1280, 360), (246, 247, 249)); dr = ImageDraw.Draw(im)
            dr.rectangle((0, 0, 1280, 48), fill=(29, 39, 51)); dr.text((20, 14), 'Acme Console', font=f17, fill=(232, 238, 245))
            rows_ = [(120, 'Workspace: Acme Air / orders', 11, 19, f17), (170, 'catalog acme_air_sales.orders_2026', 8, 16, f15), (220, 'Acme Console 5.3 for Acme Utilities', None, None, f17),
                     (270, 'Welcome back to AcmeAir-prod-01', 16, 23, f17)]
            for y, text, a, b, f in rows_:
                dr.text((60, y), text, font=f, fill=(28, 36, 48))
            im = Image.open(_jpeg(im)).convert('RGB')
            sp = Spans(be, LG.read_line)
            t1 = time.perf_counter()
            occ = occurrences(im, LG.ocr_image(be, im, 1920), terms, [], sp)
            dt = time.perf_counter() - t1
            good = 0
            for y, text, a, b, f in rows_:
                if a is None:
                    continue
                ink = f.getbbox(text[a:b]); x0 = 60 + f.getlength(text[:a]) + ink[0]; x1 = 60 + f.getlength(text[:a]) + ink[2]
                good += any(abs(o['line'][1] - y) < 12 and o['box'][0] <= x0 + 1 and o['box'][0] + o['box'][2] >= x1 - 1 and o['box'][0] >= x0 - 7 and o['box'][0] + o['box'][2] <= x1 + 7 for o in occ)
            out = im.copy()
            for o in occ:
                blur_box(out, o['box'], o['r'])
            txt = ' | '.join(ln['text'] for ln in LG.ocr_image(be, out, 1920))
            low = txt.lower().replace(' ', '')
            t(len(occ) == 3 and good == 3 and not any(NS.find_terms(terms, x) for x in txt.split(' | ')) and 'acmeconsole' in low and 'acmeutilities' in low and 'sales' in low and 'prod' in low,
              'with %s on a real font at 15 and 17 px: three boxes within 7 px of the letters, nothing readable after the blur, "Acme Console", "Acme Utilities" and the words beside each blur still read (%d crops, %.1f s)'
              % (be.name, sp.reads, dt), (good, [(o['box'], o['method']) for o in occ], txt))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nname_scrub.py selftest: %s  (%.1f s)' % ('PASS' if not fails[0] else 'FAIL (%d)' % fails[0], time.time() - t_start))
    return 0 if not fails[0] else 1


def _jpeg(im, quality=92):
    import io
    b = io.BytesIO()
    im.save(b, 'JPEG', quality=quality)
    b.seek(0)
    return b


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
