# -*- coding: utf-8 -*-
"""overlay_gate.py — QA gates for the caption lane and the graphic overlays (plug-in for qa_film.py).

  overlays safe      the caption lane and hero words stay inside title-safe (80 %, 10 % inset per edge; qa.json
                     overlay_safe_box), lower thirds / callouts / quotes inside action-safe (90 %; qa.json
                     overlay_action_box), no visible text element leaves the canvas by > 2 px
                     (> 8 px fails, <= 8 px warns), no two visible overlays intersect, nothing sits in the credit
                     footer (bottom 120/1080 of the frame, centre 60 %) during the last 4 s. data-ov-bleed="1" opts a
                     deliberate edge-kiss out of the safe-zone test only.
  caption shape      <= caption_max_words (6; keynote 5) words, <= 2 lines, each line <= caption_max_chars_per_line (42)
                     and narrower than 92 % of the lane box when measured with the real TTF, >= 0.5 s on screen, one
                     group visible at a time, >= 1.5 s median cadence (warn). v5.3: a phrase cue ("finished": true in
                     out/caption_groups.json, written for a script without spaces between words) is one phrase shown
                     whole: its tokens are not counted as words, and a line is held to the character limit in
                     display cells (a full-width character takes two) instead of the pixel measure.
  caption timing     every caption word matches the narration WORDS within 80 ms, group windows envelop their words
                     (in <= first start, out >= last end), the SRT cues equal the shown groups (count + times, 20 ms).
                     v5.3: a phrase cue of a phase that has text and no spoken tokens is checked for its window only.
  caption contrast   WCAG ratio between the lane ink and the REAL composited background under the glyphs (captions-off
                     pass, scrim alpha composited) >= 4.5 (>= 3.0 for text >= 0.04*h at weight >= 600), and no light
                     ink over a p95 background luma > 180 (washout).
  hero scarcity      promoted words: <= hero_max_per_film (2), never two co-visible, >= 0.6 s air between windows.
  overlay on blank   (v5.3) every OVL.plate sits on a part of the frame that shows nothing, for its whole time on screen:
                     the picture under it (the scene with the plates and the caption lane hidden, read at the delivered
                     size at both ends of its window, every 0.5 s between, one frame before and one after every cut,
                     one frame before a seam or dissolve window opens and one after it closes, and one frame after a
                     scroll step, a streamed answer, a typed line or a played clip ends) holds ink on at most 0.1 % of
                     the plate's box plus a 5 px margin; ink is a luma step of more than 12 levels between two
                     neighbouring pixels (tools/blank_areas.py ink_mask). Nothing is read inside a seam or dissolve
                     window: the picture is in motion there by design, and a plate may not be up in one anyway.
                     A plate is also not up while the camera of a footage shot moves (the camera samples of
                     out/camera_curves.json, read through gates/camera_policy_gate.py: scale within 0.003 and shift
                     under 0.5 px of the pose it started on) nor inside a seam or dissolve window (the windows
                     gates/shot_edges_gate.py reads from the ledger and qa.json shot_edges.dissolves); it keeps 16 px
                     from the frame edge instead of the action-safe box; it fits the blank rectangle it was given; and
                     a plate that is never shown (no rectangle on record, no clear time) fails. A tag (style 'tag')
                     may ride through a camera move and a join; the ink rule holds for it wherever the picture is at
                     rest and through a camera move. A plate up for under 2 s is a `warn:`. A scene that draws no
                     OVL.plate passes with 'not configured - skipped'.

How it measures: a small puppeteer script (written to out/qa/measure_overlays.js) opens the scene at 1280x720,
DPR 1, seeks a 0.5 s grid plus every cut + 0.4 s and every caption mid-point, records every [data-ov] box and any
visible text box leaving the canvas, reads window.OVL.windows(), then reopens the scene with ?nocap and saves the
lane rect's pixels at every caption mid-point (out/qa/capbg/<id>.jpg) for the contrast probe. Results → out/overlays.json.
When the scene has plates, a second script (out/qa/measure_plates.js) opens it at DPR 1.5, hides every plate and the
caption lane after each seek and saves the box of each plate plus its margin (out/qa/platebg/<id>_<t>.png).

qa.json (optional): "overlay_blank": {"max_ink": 0.001, "thr": 12, "margin": 5, "step": 0.5, "max_samples": 24, "max_gap": 1.0,
                                      "edge_px": 16, "min_read": 2.0, "scale_tol": 0.003, "shift_px": 0.5,
                                      "allow": [{"id": "<plate id>", "reason": "<why, in words>"}]}
    max_samples is the number of frames read under one plate (a plate of up to 12 s at the 0.5 s step). A longer window,
    a tag that is up for a whole act, is read every max_gap seconds at the least, so its count grows with its length;
    "max_gap": 0 lets max_samples cap every window.
    An allowed plate is not judged and is listed in the row. A value that is not a number fails the row with its name.

CLI:
    python gates/overlay_gate.py --selftest                       synthetic frames + fixtures, no browser
    python gates/overlay_gate.py --measure scenes/film.html       measurement pass only (needs out/timeline.json)
    python gates/overlay_gate.py --probe scenes/film.html         + writes out/caption_luma.json {phase: {mean, p95}}
                                                                  (feed it back: node lib/captions.js … --luma out/caption_luma.json)
Thresholds are our measured rules; see references/captions-and-overlays.md and references/capability-labels.md.
"""
import json, math, os, re, subprocess, sys, tempfile

GATE_NAMES = ['overlays safe', 'caption shape', 'caption timing', 'caption contrast', 'hero scarcity', 'overlay on blank']
HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)

# per-style shape tokens (mirror of CAP.STYLES: words / chars per line / lines / size as a fraction of h / weight / font file)
STYLE = {
    'anchor':      dict(words=6, chars=42, lines=2, sizeH=0.045, weight=600, ink='#F2EFE9', scrim=('shadow', 0.65), font='seguisb.ttf'),
    'broadcast':   dict(words=6, chars=34, lines=2, sizeH=0.045, weight=600, ink='#FFFFFF', scrim=('pill', 0.40), font='seguisb.ttf'),
    'documentary': dict(words=6, chars=42, lines=2, sizeH=0.045, weight=500, ink='#F5EFE6', scrim=('shadow', 0.55), font='segoeui.ttf'),
    'keynote':     dict(words=5, chars=22, lines=2, sizeH=0.16,  weight=800, ink='#FFFFFF', scrim=('none', 0.0), font='segoeuib.ttf'),
    'ink':         dict(words=6, chars=42, lines=2, sizeH=0.045, weight=600, ink='#111418', scrim=('pill-light', 0.55), font='seguisb.ttf'),
    'conference':  dict(words=6, chars=40, lines=2, sizeH=0.042, weight=700, ink='#FFFFFF', scrim=('pill-dark', 0.72), font='segoeuib.ttf'),
    'typewriter':  dict(words=8, chars=48, lines=1, sizeH=0.040, weight=500, ink='#E9F3F9', scrim=('gradient', 0.40), font='consola.ttf'),
    'clipwipe':    dict(words=6, chars=36, lines=2, sizeH=0.05,  weight=300, ink='#FFFFFF', scrim=('shadow', 0.6), font='segoeuil.ttf'),
}
FONT_DIRS = ['C:/Windows/Fonts', '/System/Library/Fonts', '/Library/Fonts', '/usr/share/fonts/truetype/dejavu']
FALLBACK_FONTS = ['segoeui.ttf', 'arial.ttf', 'Helvetica.ttc', 'DejaVuSans.ttf']

# ----------------------------------------------------------------------------- pure checks (unit-tested) ----
def luma(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


def rel_lum(rgb):
    def ch(c):
        c = c / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(rgb[0]) + 0.7152 * ch(rgb[1]) + 0.0722 * ch(rgb[2])


def wcag(a, b):
    la, lb = rel_lum(a), rel_lum(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def hex_rgb(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def composite(bg, scrim):
    """Background seen through the lane's glyph-local treatment: pill = black/charcoal/white at alpha, gradient = 0.4 black,
    shadow = a soft dark halo modelled as a 35 % black composite, none = raw."""
    kind, a = scrim
    if kind == 'none':
        return bg
    col, alpha = (0, 0, 0), a
    if kind == 'pill-light':
        col = (255, 255, 255)
    elif kind == 'pill-dark':
        col = (22, 24, 29)
    elif kind == 'shadow':
        alpha = 0.35
    return tuple(bg[i] * (1 - alpha) + col[i] * alpha for i in range(3))


def contrast_check(ink_hex, bg_mean, bg_p95, scrim, size_px, weight, h):
    """-> (ok, ratio, threshold, note). Large text (>= 0.04*h at weight >= 600) needs 3.0, else 4.5; light ink over a p95
    composited luma > 180 is a washout regardless of the mean."""
    ink = hex_rgb(ink_hex)
    thr = 3.0 if (size_px >= 0.04 * h and weight >= 600) else 4.5
    cm, cp = composite(bg_mean, scrim), composite(bg_p95, scrim)
    ratio = wcag(ink, cm)
    ok = ratio >= thr
    note = ''
    if luma(ink) > 128 and luma(cp) > 180:
        ok, note = False, 'washout: light ink over p95 luma %.0f' % luma(cp)
    return ok, ratio, thr, note


def intersects(a, b, pad=0.0):
    return a[0] < b[0] + b[2] + pad and b[0] < a[0] + a[2] + pad and a[1] < b[1] + b[3] + pad and b[1] < a[1] + a[3] + pad


def inside(box, safe, tol=1.0):
    return box[0] >= safe[0] - tol and box[1] >= safe[1] - tol and box[0] + box[2] <= safe[0] + safe[2] + tol and box[1] + box[3] <= safe[1] + safe[3] + tol


def safe_box(W, H, frac=0.8):
    ix, iy = W * (1 - frac) / 2, H * (1 - frac) / 2
    return [ix, iy, W - 2 * ix, H - 2 * iy]


def credit_zone(W, H):
    return [W * 0.2, H - 120.0 * H / 1080.0, W * 0.6, 120.0 * H / 1080.0]


TITLE_SAFE_KINDS = ('cap', 'hero')          # captions and key text: title-safe (80 %); lower thirds / cards / quotes: action-safe (90 %)
EDGE_KINDS = ('plate',)                     # a plate sits on a measured blank area, often a margin: `overlay on blank` holds it to the frame edge instead


def check_overlays(samples, W, H, dur, frac=0.8, keep_out=4.0, action=0.9):
    """samples: [{t, boxes:[{kind, id, box:[x,y,w,h], opacity, bleed, text}], overflow:[{text, off}]}] -> (fails, warns)."""
    sb, ab, cz, fails, warns = safe_box(W, H, frac), safe_box(W, H, action), credit_zone(W, H), [], []
    for s in samples:
        vis = [b for b in s['boxes'] if b.get('opacity', 1) >= 0.06 and b['box'][2] > 0 and b['box'][3] > 0]
        for b in vis:
            title = b['kind'] in TITLE_SAFE_KINDS
            if not b.get('bleed') and b['kind'] not in EDGE_KINDS and not inside(b['box'], sb if title else ab):
                fails.append('t=%.2f %s "%s" outside %s-safe %s' % (s['t'], b['kind'], (b.get('text') or '')[:28], 'title' if title else 'action', [round(v) for v in b['box']]))
            if s['t'] >= dur - keep_out and intersects(b['box'], cz):
                fails.append('t=%.2f %s in the credit footer' % (s['t'], b['kind']))
        for i in range(len(vis)):
            for j in range(i + 1, len(vis)):
                a, b = vis[i], vis[j]
                if a['kind'] == 'pip' or b['kind'] == 'pip':
                    continue
                if intersects(a['box'], b['box']):
                    fails.append('t=%.2f %s x %s collide' % (s['t'], a['kind'], b['kind']))
        for o in s.get('overflow', []):
            worst = max(o['off'].values()) if o.get('off') else 0
            (fails if worst > 8 else warns).append('t=%.2f "%s" off-canvas %s' % (s['t'], o.get('text', '')[:28], o['off']))
    return fails, warns


def _font(name, px):
    try:
        from PIL import ImageFont
    except ImportError:
        return None
    for d in FONT_DIRS:
        for n in [name] + FALLBACK_FONTS:
            p = os.path.join(d, n)
            if os.path.exists(p):
                try:
                    return ImageFont.truetype(p, int(px))
                except Exception:
                    pass
    return None


def _cells(s):
    """Display cells of a caption line: a full-width character takes two, a combining mark none."""
    import unicodedata
    return sum(0 if unicodedata.combining(c) or unicodedata.category(c) in ('Cf', 'Mn', 'Me') else 2 if unicodedata.east_asian_width(c) in ('W', 'F') else 1 for c in str(s))


def check_shape(groups, W, H, max_words=6, max_chars=42, keep_out=4.0, end=None, explicit=False):
    """explicit=True: qa.json states the word and character limits itself — a film that regroups the lane into whole spoken
    clauses (captions.json grouping) owns its shape, and the measured pixel width (92 % of the box) stays the hard limit.
    Otherwise qa.json may only tighten a style's own limits, never widen them.
    v5.3: a phrase cue ("finished": true, which lib/captions.js writes for a script without spaces between words) is one
    phrase shown whole. Its `words` are the voice's tokens, so they are not counted; a line is measured in display cells
    (a full-width character takes two) against the character limit, and not in pixels of a font that may lack the glyphs."""
    fails, warns, durs, prev = [], [], [], None
    for g in groups:
        if g.get('fate') == 'drop':
            continue
        st = STYLE.get(g.get('style', 'anchor'), STYLE['anchor'])
        if explicit:
            mw, mc = int(max_words), int(max_chars)
        else:
            mw, mc = min(max_words, st['words']), min(max_chars, st['chars']) if st['chars'] < max_chars else max_chars
        lines = g.get('lines') or [g.get('text', '')]
        phrase = bool(g.get('finished'))
        if not phrase and len(g.get('words', [])) > mw:
            fails.append('%s %d words > %d' % (g['id'], len(g['words']), mw))
        if len(lines) > st['lines']:
            fails.append('%s %d lines > %d' % (g['id'], len(lines), st['lines']))
        for ln in lines:
            n = _cells(ln) if phrase else len(ln)
            if n > mc:
                fails.append('%s line "%s" %d %s > %d' % (g['id'], ln[:20], n, 'cells' if phrase else 'chars', mc))
        px = st['sizeH'] * H
        f = _font(st['font'], px)
        box_w = (0.9 if g.get('fate') == 'embed' else 0.8) * W * 0.92
        if f is not None and not phrase:
            for ln in lines:
                w = f.getlength(ln)
                if w > box_w:
                    fails.append('%s line "%s" measures %.0f px > 92%% of the box (%.0f)' % (g['id'], ln[:20], w, box_w))
        d = g['out'] - g['in']
        durs.append(d)
        if d < 0.5 - 1e-6:
            fails.append('%s on screen %.2f s < 0.5' % (g['id'], d))
        if prev is not None and g['in'] < prev['out'] - 1e-3:
            fails.append('%s co-visible with %s' % (g['id'], prev['id']))
        if len(lines) == 2 and len(lines[1].split()) == 1 and len(lines[0].split()) > 2:
            warns.append('%s dangling 1-word line' % g['id'])
        prev = g
    if durs:
        med = sorted(durs)[len(durs) // 2]
        if med < 1.5:
            warns.append('median caption %.2f s < 1.5 s cadence (strobe risk)' % med)
    if end is not None:
        late = [g['id'] for g in groups if g.get('fate') != 'drop' and g['out'] > end - keep_out]
        if late:
            warns.append('%d groups reach the credit window (lane hides them; sidecar keeps them)' % len(late))
    return fails, warns


def check_timing(groups, phases, words, srt_cues=None, tol=0.08):
    """phases: [{name,start,dur}], words: {phase: [{t,d,w}]} (vo/<name>_words.json). -> (fails, warns)."""
    fails, warns = [], []
    P = {p['name']: p['start'] for p in phases}
    for g in groups:
        ws = g.get('words', [])
        if not ws:
            fails.append('%s has no words' % g['id']); continue
        if g['in'] > ws[0]['start'] + 1e-3:
            fails.append('%s in %.2f > first word %.2f' % (g['id'], g['in'], ws[0]['start']))
        if g['out'] < ws[-1]['end'] - 1e-3:
            fails.append('%s out %.2f < last word end %.2f (fades during speech)' % (g['id'], g['out'], ws[-1]['end']))
        src = (words or {}).get(g['phase'])
        if src is None or g['phase'] not in P:
            warns.append('%s phase %s not in WORDS' % (g['id'], g['phase'])); continue
        if g.get('finished') and not src:                  # v5.3: a phrase cue of a phase that has text and no spoken tokens
            continue
        for w in ws:
            i = w.get('i')
            if i is None or i >= len(src):
                fails.append('%s word "%s" has no WORDS index' % (g['id'], w.get('w'))); continue
            drift = abs(P[g['phase']] + src[i]['t'] - w['start'])
            if drift > tol:
                fails.append('%s "%s" drifts %.0f ms from the narration' % (g['id'], w.get('w'), drift * 1000))
            if ''.join(c for c in str(src[i]['w']).lower() if c.isalnum()) != ''.join(c for c in str(w.get('w', '')).lower() if c.isalnum()):
                fails.append('%s word "%s" != narration "%s"' % (g['id'], w.get('w'), src[i]['w']))
    if srt_cues is not None:
        shown = [g for g in groups if g.get('fate') != 'drop']
        if len(srt_cues) != len(shown):
            fails.append('SRT has %d cues, lane shows %d groups' % (len(srt_cues), len(shown)))
        else:
            for (a, b), g in zip(srt_cues, shown):
                if abs(a - g['in']) > 0.02 or (abs(b - g['out']) > 0.02 and b < g['out']):
                    fails.append('%s SRT %.2f-%.2f != lane %.2f-%.2f' % (g['id'], a, b, g['in'], g['out']))
                    break
    return fails, warns


def crop_stats(path):
    """(mean rgb, p95 rgb-by-luma) of a saved lane crop, inset 1 px, sampled on a <= 12x6 grid."""
    from PIL import Image
    im = Image.open(path).convert('RGB')
    w, h = im.size
    xs = list(range(1, max(2, w - 1), max(1, (w - 2) // 12))); ys = list(range(1, max(2, h - 1), max(1, (h - 2) // 6)))
    px = [im.getpixel((x, y)) for y in ys for x in xs] or [im.getpixel((0, 0))]
    mean = tuple(sum(p[i] for p in px) / len(px) for i in range(3))
    px.sort(key=luma)
    return mean, px[min(len(px) - 1, int(0.95 * (len(px) - 1)))]


def check_contrast(groups, crops, H, luma_override=None):
    """crops: {group id: path to the lane crop (captions-off pass)}; -> (fails, warns, per_phase_luma)."""
    fails, warns, per_phase = [], [], {}
    for g in groups:
        if g.get('fate') == 'drop' or g['id'] not in crops:
            continue
        st = STYLE.get(g.get('style', 'anchor'), STYLE['anchor'])
        mean, p95 = crop_stats(crops[g['id']])
        per_phase.setdefault(g['phase'], []).append((luma(mean), luma(p95)))
        ink, scrim = st['ink'], st['scrim']
        if luma_override and luma_override.get(g['phase'], {}).get('mean', 0) > 150:   # the lane switched to dark ink for this phase
            ink, scrim = STYLE['ink']['ink'], STYLE['ink']['scrim']
        ok, ratio, thr, note = contrast_check(ink, mean, p95, scrim, st['sizeH'] * H, st['weight'], H)
        if not ok:
            fails.append('%s %.2f:1 < %.1f (%s)' % (g['id'], ratio, thr, note or 'bg luma %.0f' % luma(mean)))
    out = {ph: {'mean': round(sum(m for m, _ in v) / len(v), 1), 'p95': round(max(p for _, p in v), 1)} for ph, v in per_phase.items()}
    return fails, warns, out


def check_heroes(windows, max_per_film=2):
    H = sorted([w for w in windows if w.get('kind') == 'hero'], key=lambda w: w['t0'])
    bad = []
    if len(H) > max_per_film:
        bad.append('%d hero windows > %d' % (len(H), max_per_film))
    for a, b in zip(H, H[1:]):
        if b['t0'] < a['t1']:
            bad.append('%s and %s co-visible' % (a['id'], b['id']))
        elif b['t0'] - a['t1'] < 0.6:
            bad.append('%.2f s air between %s and %s (< 0.6)' % (b['t0'] - a['t1'], a['id'], b['id']))
    return bad


# ----------------------------------------------------------------------------- the measurement pass ----
MEASURE_JS = r"""
/* measure_overlays.js (generated by gates/overlay_gate.py) — seeks the scene and records overlay boxes.
   node measure_overlays.js <scene.html> <times.json> <out/overlays.json> <capbg dir> */
const puppeteer = require('puppeteer'); const fs = require('fs'); const path = require('path');
const [SCENE, TIMES, OUT, CAPDIR] = process.argv.slice(2);
async function chromePath() {
  if (process.env.PUPPETEER_EXECUTABLE_PATH) return process.env.PUPPETEER_EXECUTABLE_PATH;
  try { const p = await puppeteer.executablePath(); if (fs.existsSync(p)) return p; } catch (e) {}
  return ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe'].find(fs.existsSync);
}
const T = JSON.parse(fs.readFileSync(TIMES, 'utf8'));
const url = q => 'file://' + path.resolve(SCENE.split('?')[0]) + '?render' + q;
async function open(b, q) {
  const p = await b.newPage(); await p.setViewport({ width: T.W, height: T.H, deviceScaleFactor: 1 });
  await p.goto(url(q), { waitUntil: 'load', timeout: 120000 }); await new Promise(r => setTimeout(r, 800));
  await p.evaluate(async () => { try { await document.fonts.ready; } catch (e) {} });
  return p;
}
const MEASURE = (W, H) => {
  const out = { boxes: [], overflow: [] };
  for (const el of document.querySelectorAll('[data-ov]')) {
    const cs = getComputedStyle(el); let op = parseFloat(cs.opacity); let p = el.parentElement;
    while (p && p !== document.body) { const c = getComputedStyle(p); op *= parseFloat(c.opacity); if (c.visibility === 'hidden' || c.display === 'none') op = 0; p = p.parentElement; }
    if (cs.visibility === 'hidden' || cs.display === 'none') op = 0;
    const r = el.getBoundingClientRect();
    out.boxes.push({ kind: el.getAttribute('data-ov'), id: el.getAttribute('data-ovid') || '', box: [r.left, r.top, r.width, r.height], opacity: +op.toFixed(3),
      bleed: el.getAttribute('data-ov-bleed') === '1', text: (el.textContent || '').trim().slice(0, 60) });
  }
  for (const el of document.body.querySelectorAll('*')) {
    if (el.closest('#camera')) continue;                       // footage is framed by design; overlays and cards are screen space
    const own = Array.from(el.childNodes).filter(n => n.nodeType === 3).map(n => n.textContent.trim()).join(' ').trim();
    if (!own) continue;
    const cs = getComputedStyle(el); if (cs.display === 'none' || cs.visibility === 'hidden' || parseFloat(cs.opacity) < 0.06) continue;
    let p = el.parentElement, hid = false; while (p && p !== document.body) { const c = getComputedStyle(p); if (c.visibility === 'hidden' || parseFloat(c.opacity) < 0.06) { hid = true; break; } p = p.parentElement; }
    if (hid) continue;
    const b = el.getBoundingClientRect(); if (!b.width || !b.height) continue;
    const off = { left: Math.max(0, Math.round(-b.left - 2)), right: Math.max(0, Math.round(b.right - W - 2)), top: Math.max(0, Math.round(-b.top - 2)), bottom: Math.max(0, Math.round(b.bottom - H - 2)) };
    if (off.left || off.right || off.top || off.bottom) out.overflow.push({ text: own.slice(0, 42), off });
  }
  out.windows = window.OVL && window.OVL.windows ? window.OVL.windows() : [];
  out.hasCap = !!(window.CAP && window.CAP.lane);
  return out;
};
(async () => {
  // same Chrome switches as render_frames.js: file: images may feed GL textures (a GL.cutTransition window otherwise throws a
  // cross-origin texImage2D error and the whole measure pass dies) and the software rasteriser keeps the boxes machine-independent
  const glArgs = process.env.RENDER_GL === 'hardware' ? [] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu'];
  const b = await puppeteer.launch({ headless: 'new', executablePath: await chromePath(),
    args: ['--no-sandbox', '--hide-scrollbars', '--font-render-hinting=none', '--disable-lcd-text', '--allow-file-access-from-files'].concat(glArgs) });
  const res = { W: T.W, H: T.H, samples: [], windows: [], crops: {}, hasCap: false };
  const p = await open(b, '');
  let first = true;
  for (const t of T.times) {
    await p.evaluate(t => (first => first ? window.__seek(t) : (window.__step || window.__seek)(t))(true), t);
    const m = await p.evaluate(MEASURE, T.W, T.H);
    res.samples.push({ t, boxes: m.boxes, overflow: m.overflow }); res.windows = m.windows; res.hasCap = m.hasCap; first = false;
  }
  await p.close();
  if (T.caps && T.caps.length) {                                   // captions-off pass: the real pixels under each caption
    fs.mkdirSync(CAPDIR, { recursive: true });
    const q = await open(b, '&nocap');
    for (const c of T.caps) {
      await q.evaluate(t => window.__seek(t), c.t);
      const r = c.box; const clip = { x: Math.max(0, r[0] + 1), y: Math.max(0, r[1] + 1), width: Math.max(2, Math.min(T.W - r[0] - 2, r[2] - 2)), height: Math.max(2, Math.min(T.H - r[1] - 2, r[3] - 2)) };
      const f = path.join(CAPDIR, c.id + '.jpg'); await q.screenshot({ type: 'jpeg', quality: 92, path: f, clip }); res.crops[c.id] = f;
    }
    await q.close();
  }
  await b.close();
  fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(res));
  console.log('overlays: ' + res.samples.length + ' samples, ' + res.windows.length + ' overlay windows, ' + Object.keys(res.crops).length + ' caption crops -> ' + OUT);
})().catch(e => { console.error(e); process.exit(1); });
"""


def measure(scene_html, project, timeline, groups, W=1280, H=720, dur=None, grid=0.5):
    """Run the puppeteer pass. Returns the parsed out/overlays.json (or raises)."""
    qa_dir = os.path.join(project, 'out', 'qa'); os.makedirs(qa_dir, exist_ok=True)
    js = os.path.join(qa_dir, 'measure_overlays.js')
    open(js, 'w', encoding='utf-8').write(MEASURE_JS)
    total = float(dur or timeline.get('total', 0))
    times = set()
    t = 0.3
    while t < total - 0.1:
        times.add(round(t, 3)); t += grid
    for c in timeline.get('cuts', []):
        if 0 < c + 0.4 < total:
            times.add(round(c + 0.4, 3))
    caps = []
    for g in groups or []:
        if g.get('fate') == 'drop':
            continue
        mid = round((g['in'] + g['out']) / 2, 3)
        times.add(mid)
        caps.append({'id': g['id'], 't': mid})
    times = sorted(times)
    tj = os.path.join(qa_dir, 'overlay_times.json')
    out = os.path.join(project, 'out', 'overlays.json')
    # pass 1 (boxes) decides the lane rect per caption; pass 2 needs those rects -> run pass 1 first without crops
    json.dump({'W': W, 'H': H, 'times': times, 'caps': []}, open(tj, 'w'))
    env = dict(os.environ)
    if 'NODE_PATH' not in env:
        for cand in [os.path.join(project, 'node_modules'), os.path.join(FILM_DIR, 'node_modules')]:
            if os.path.isdir(cand):
                env['NODE_PATH'] = cand
    r = subprocess.run(['node', js, scene_html, tj, out, os.path.join(qa_dir, 'capbg')], cwd=project, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError('measure pass failed: ' + (r.stderr or r.stdout)[-400:])
    res = json.load(open(out, encoding='utf-8'))
    if caps and res.get('hasCap'):
        by_t = {s['t']: s for s in res['samples']}
        want = []
        for c in caps:
            s = by_t.get(c['t'])
            box = next((b['box'] for b in (s or {}).get('boxes', []) if b['kind'] == 'cap' and b['opacity'] >= 0.06), None)
            if box and box[2] > 4 and box[3] > 4:
                want.append({'id': c['id'], 't': c['t'], 'box': box})
        if want:
            json.dump({'W': W, 'H': H, 'times': [], 'caps': want}, open(tj, 'w'))
            out2 = os.path.join(qa_dir, 'overlays_caps.json')
            r = subprocess.run(['node', js, scene_html, tj, out2, os.path.join(qa_dir, 'capbg')], cwd=project, capture_output=True, text=True, env=env)
            if r.returncode != 0:
                raise RuntimeError('caption crop pass failed: ' + (r.stderr or r.stdout)[-400:])
            res['crops'] = json.load(open(out2, encoding='utf-8')).get('crops', {})
            json.dump(res, open(out, 'w'))
    return res


# ----------------------------------------------------------------------------- plates on blank areas (v5.3) ----
BLANK = {'max_ink': 0.001, 'thr': 12, 'margin': 5, 'step': 0.5, 'max_samples': 24, 'max_gap': 1.0, 'edge_px': 16, 'min_read': 2.0,
         'scale_tol': 0.003, 'shift_px': 0.5}
SEAM_TOL = 0.02                             # s a plate may touch a seam window (lib/overlays.js keeps it 0.03 s clear)
UNDER_DPR = 1.5                             # the picture under a plate is read at the delivered size (1920 px wide)
SKIP_BLANK = 'not configured - skipped (the scene draws no OVL.plate)'
PLATE_CALL = re.compile(r'\bOVL\s*\.\s*plate\s*\(')

PLATE_JS = r"""
/* measure_plates.js (generated by gates/overlay_gate.py) — the picture under each plate, with the plates and the caption
   lane hidden.  node measure_plates.js <scene.html> <plan.json> <out.json> <crop dir> */
const puppeteer = require('puppeteer'); const fs = require('fs'); const path = require('path');
const [SCENE, PLAN, OUT, DIR] = process.argv.slice(2);
async function chromePath() {
  if (process.env.PUPPETEER_EXECUTABLE_PATH) return process.env.PUPPETEER_EXECUTABLE_PATH;
  try { const p = await puppeteer.executablePath(); if (fs.existsSync(p)) return p; } catch (e) {}
  return ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe'].find(fs.existsSync);
}
const T = JSON.parse(fs.readFileSync(PLAN, 'utf8'));
(async () => {
  // the same Chrome switches as measure_overlays.js and render_frames.js
  const glArgs = process.env.RENDER_GL === 'hardware' ? [] : ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu'];
  const b = await puppeteer.launch({ headless: 'new', executablePath: await chromePath(),
    args: ['--no-sandbox', '--hide-scrollbars', '--font-render-hinting=none', '--disable-lcd-text', '--allow-file-access-from-files'].concat(glArgs) });
  const p = await b.newPage(); await p.setViewport({ width: T.W, height: T.H, deviceScaleFactor: T.dpr || 1.5 });
  await p.goto('file://' + path.resolve(SCENE.split('?')[0]) + '?render&nocap', { waitUntil: 'load', timeout: 120000 }); await new Promise(r => setTimeout(r, 800));
  await p.evaluate(async () => { try { await document.fonts.ready; } catch (e) {} });
  fs.mkdirSync(DIR, { recursive: true });
  const res = { crops: [] };
  for (const s of T.shots) {
    await p.evaluate(t => window.__seek(t), s.t);
    // the frame is drawn; hide every plate and the caption lane, so the shot shows what they cover
    await p.evaluate(() => { for (const el of document.querySelectorAll('[data-ov="plate"], [data-ov="cap"]')) el.style.visibility = 'hidden'; });
    const f = path.join(DIR, s.file); await p.screenshot({ type: 'png', path: f, clip: s.clip }); res.crops.push({ id: s.id, t: s.t, file: f });
  }
  await b.close();
  fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(res));
  console.log('plates: ' + res.crops.length + ' crop(s) under ' + T.plates + ' plate(s) -> ' + DIR);
})().catch(e => { console.error(e); process.exit(1); });
"""


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def _rect4(r):
    """True for [x, y, w, h, ...]: at least four numbers."""
    return isinstance(r, (list, tuple)) and len(r) >= 4 and all(_num(v) for v in r[:4])


def authored_code(ctx):
    """[(file, script text without comments)] for the authored scene files (qa.json `authored`, .html and .js only)."""
    project, qa = ctx.get('project') or '.', ctx.get('qa') or {}
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import lint_scene as LS
        strip, blocks = LS.strip_js_comments, LS._blocks
    except Exception:                                        # the lint could not be loaded: a plain reading
        strip = lambda s: re.sub(r'/\*.*?\*/', ' ', s, flags=re.S)
        blocks = lambda html, tag: [(m.group(1), m.group(2), m.start(2)) for m in re.finditer(r'<%s\b([^>]*)>(.*?)</%s\s*>' % (tag, tag), html, flags=re.S | re.I)]
    out = []
    for f in qa.get('authored', ['scenes/film.html', 'scenes/shots.js']):
        if not isinstance(f, str) or not f.lower().endswith(('.html', '.htm', '.js')):
            continue
        p = os.path.join(project, f)
        if not os.path.exists(p):
            continue
        with open(p, encoding='utf-8', errors='replace') as fh:
            src = fh.read()
        if f.lower().endswith('.js'):
            out.append((f, strip(src)))
        else:
            out.append((f, '\n'.join(strip(body) for _, body, _ in blocks(src, 'script'))))
    return out


def scene_has_plates(ctx):
    """True when an authored scene file calls OVL.plate (outside comments)."""
    return any(PLATE_CALL.search(code) for _, code in authored_code(ctx))


def collect_plates(M):
    """{id: row} of the plates of a measurement: the registry rows of kind 'plate' (window.OVL.windows(): window, style,
    fit, fault) joined with the boxes the overlay pass measured on screen. The measured box wins over the registry's."""
    P = {}
    for w in (M or {}).get('windows') or []:
        if isinstance(w, dict) and w.get('kind') == 'plate' and w.get('id') is not None:
            P[str(w['id'])] = dict(w, seen=[])
    best = {}
    for s in (M or {}).get('samples') or []:
        for b in s.get('boxes') or []:
            if b.get('kind') != 'plate':
                continue
            pid = str(b.get('id') or '')
            p = P.setdefault(pid, {'kind': 'plate', 'id': pid, 'style': 'plate', 'text': b.get('text', ''), 'seen': []})
            box, op = b.get('box'), b.get('opacity', 0)
            if _num(op) and op >= 0.06 and _rect4(box) and box[2] > 0 and box[3] > 0:
                p['seen'].append(s['t'])
                if op > best.get(pid, 0):
                    best[pid], p['box'] = op, [float(v) for v in box[:4]]
    for p in P.values():
        rect = p.get('box') or p.get('rect')
        p['rect'] = [float(v) for v in rect[:4]] if _rect4(rect) else None          # a row with no usable rectangle was not measured
        if not (_num(p.get('t0')) and _num(p.get('t1'))) and p['seen']:      # no registry row: the window is what the samples saw
            p['t0'], p['t1'] = min(p['seen']), max(p['seen'])
    return P


def blank_cfg(qa):
    """(numbers, {plate id: reason}, error) from qa.json overlay_blank."""
    K, blk = dict(BLANK), (qa or {}).get('overlay_blank')
    if blk is None:
        return K, {}, ''
    if not isinstance(blk, dict):
        return K, {}, 'qa.json overlay_blank is not an object'
    bad = [k for k, v in sorted(blk.items()) if k in BLANK and not (_num(v) and v >= 0)]
    if bad:
        return K, {}, 'qa.json overlay_blank: %s is not a number' % ', '.join(bad)
    K.update({k: v for k, v in blk.items() if k in BLANK})
    if K['step'] <= 0 or K['max_samples'] < 2:
        return K, {}, 'qa.json overlay_blank: step must be above 0 and max_samples at least 2'
    rows, allow = blk.get('allow') or [], {}
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from camera_policy_gate import reason_of             # the one rule for a written reason (allow_push uses it)
    for r in rows if isinstance(rows, list) else [None]:
        reason = reason_of(r.get('reason')) if isinstance(r, dict) else ''
        if not isinstance(r, dict) or not r.get('id') or not reason:
            return K, {}, 'qa.json overlay_blank.allow: each row is {"id": "<plate id>", "reason": "<why, in words>"}'
        allow[str(r['id'])] = reason
    return K, allow, ''


def sample_times(a, b, K=None, fps=30.0, marks=(), skip=()):
    """The film times at which the picture under a plate is read: one frame inside each end of its window [a, b], every
    `step` seconds between, and one frame after every mark inside it (a cut, the end of a seam, the end of a scroll
    step: the moments the picture under it can change at once). max_samples caps the count, and the ends and the marks
    are kept; a window too long for the cap is still read every max_gap seconds (a tag that is up for a whole act).
    skip: [(t0, t1)] windows in which the picture is in motion by design (a seam, a dissolve): no time inside one is
    read, unless that would leave nothing."""
    got = _sample_times(a, b, K, fps, marks)
    keep = [t for t in got if not any(s0 - 1e-6 <= t <= s1 + 1e-6 for s0, s1 in skip)]
    return keep or got


def _sample_times(a, b, K=None, fps=30.0, marks=()):
    K = K or BLANK
    fps = fps if _num(fps) and fps > 0 else 30.0
    f = 1.0 / fps
    lo, hi = a + f, b - f
    if hi <= lo:
        return [round((a + b) / 2.0, 3)]
    def thin(rows, n):                                       # an even choice of n rows (the middle one when n is 1)
        if len(rows) <= n:
            return rows
        if n <= 1:
            return [rows[len(rows) // 2]] if n == 1 else []
        return [rows[int(round(i * (len(rows) - 1) / float(n - 1)))] for i in range(n)]
    cap = max(2, int(K['max_samples']))
    ends = [round(lo, 3), round(hi, 3)]
    inner = sorted({round(m + f, 3) for m in marks if lo < m + f < hi} - set(ends))
    must = sorted(set(ends) | set(thin(inner, cap - 2)))            # more marks than room: an even choice of them, the ends always
    n = int(math.ceil((hi - lo) / float(K['step']) - 1e-9))
    room = cap - len(must)
    if n - 1 > room:                                         # a long window: the frames that are left, spread evenly between its ends,
        gap = K.get('max_gap', BLANK['max_gap'])             # and never further apart than max_gap (0: the cap alone decides)
        n = min(n, max(room + 1, int(math.ceil((hi - lo) / float(gap) - 1e-9)) if gap > 0 else 0))
    grid = [round(lo + (hi - lo) * i / n, 3) for i in range(1, n)]
    return sorted(set(must) | set(grid))


def plan_under(plates, K=None, W=1280, H=720, fps=30.0, marks=(), skip=()):
    """[{id, t, clip: {x, y, width, height}, file}] the shots of the plates-off pass: for each plate its box plus the
    margin, clamped to the canvas, at every sample time of its window (none inside a `skip` window)."""
    K = K or BLANK
    shots, m = [], K['margin']
    for k, pid in enumerate(sorted(plates)):
        p = plates[pid]
        x, y, w, h = p['rect']
        x0, y0 = max(0, int(math.floor(x - m))), max(0, int(math.floor(y - m)))
        x1, y1 = min(W, int(math.ceil(x + w + m))), min(H, int(math.ceil(y + h + m)))
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        safe = re.sub(r'[^A-Za-z0-9_-]+', '_', pid)[:40] or 'plate'
        for t in sample_times(float(p['t0']), float(p['t1']), K, fps, marks, skip):
            shots.append({'id': pid, 't': t, 'clip': {'x': x0, 'y': y0, 'width': x1 - x0, 'height': y1 - y0}, 'file': '%02d_%s_%08.3f.png' % (k, safe, t)})
    return sorted(shots, key=lambda s: (s['t'], s['id']))


def under_chrome(ctx, shots, W=1280, H=720):
    """Run the plates-off pass in Chrome. -> [{id, t, file}] (raises RuntimeError when the pass fails)."""
    project = ctx['project']
    qa_dir = os.path.join(project, 'out', 'qa')
    out_dir = os.path.join(qa_dir, 'platebg')
    os.makedirs(out_dir, exist_ok=True)
    for f in os.listdir(out_dir):                            # the crops of an earlier run are not this run's
        if f.endswith('.png'):
            os.remove(os.path.join(out_dir, f))
    js, plan, res = os.path.join(qa_dir, 'measure_plates.js'), os.path.join(qa_dir, 'plate_times.json'), os.path.join(qa_dir, 'plates_under.json')
    with open(js, 'w', encoding='utf-8') as f:
        f.write(PLATE_JS)
    with open(plan, 'w', encoding='utf-8') as f:
        json.dump({'W': W, 'H': H, 'dpr': UNDER_DPR, 'plates': len({s['id'] for s in shots}), 'shots': shots}, f)
    env = dict(os.environ)
    if 'NODE_PATH' not in env:
        for cand in [os.path.join(project, 'node_modules'), os.path.join(FILM_DIR, 'node_modules')]:
            if os.path.isdir(cand):
                env['NODE_PATH'] = cand
    r = subprocess.run(['node', js, ctx['scene_html'], plan, res, out_dir], cwd=project, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout)[-300:])
    with open(res, encoding='utf-8') as f:
        return json.load(f).get('crops', [])


def camera_change(curves, a, b):
    """[(shot, scale change, its time, shift in stage px, its time, samples that are not numbers)] for every footage shot
    on screen between a and b, measured against the pose the camera has when the window opens. The samples are the ones
    gates/camera_policy_gate.py reads (out/camera_curves.json) and are judged by its own measure: each is re-based on
    the first pose of the window, so 'scale 1, centred' means 'the camera has not moved'."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import camera_policy_gate as CPG
    out = []
    for sh in (curves or {}).get('shots') or []:
        if not isinstance(sh, dict) or not (_num(sh.get('t0')) and _num(sh.get('t1'))):
            continue
        lo, hi = max(a, sh['t0']), min(b, sh['t1'])
        S = [s for s in sh.get('samples') or [] if isinstance(s, dict) and _num(s.get('t')) and lo - 1e-6 <= s['t'] <= hi + 1e-6]
        if hi - lo <= 1e-6 or len(S) < 2:
            continue
        base = S[0]
        if not all(_num(base.get(k)) for k in ('s', 'cx', 'cy')) or not base['s']:
            out.append((sh.get('shot', '?'), 0.0, None, 0.0, None, len(S)))
            continue
        moved = []
        for s in S:
            if all(_num(s.get(k)) for k in ('s', 'cx', 'cy')):
                moved.append({'t': s['t'], 's': s['s'] / base['s'], 'cx': CPG.STAGE[0] / 2 + (s['cx'] - base['cx']) * base['s'],
                              'cy': CPG.STAGE[1] / 2 + (s['cy'] - base['cy']) * base['s']})
            else:
                moved.append({'t': s['t']})                  # counted by the measure as a sample that is not a number
        ds, ts, dd, td, broken = CPG._worst(moved)
        out.append((sh.get('shot', '?'), ds, ts, dd, td, broken))
    return out


def check_plates(plates, K=None, inks=None, curves=None, guards=None, W=1280, H=720, allow=None):
    """plates: {id: row} (collect_plates); inks: {id: [(t, share of the picture under it that is ink)]};
    curves: out/camera_curves.json; guards: [{id, t0, t1, dissolve}] -> (fails, warns, stats)."""
    K, inks, allow = K or BLANK, inks or {}, allow or {}
    fails, warns, st = [], [], {'plates': 0, 'tags': 0, 'worst': 0.0, 'frames': 0, 'allowed': []}
    order = sorted(plates, key=lambda k: (plates[k]['t0'] if _num(plates[k].get('t0')) else 0.0, k))
    for pid in order:
        p = plates[pid]
        tag = p.get('style') == 'tag'
        who = "%s '%s'" % ('tag' if tag else 'plate', pid)
        if pid in allow:
            st['allowed'].append('%s "%s"' % (pid, allow[pid]))
            continue
        st['tags' if tag else 'plates'] += 1
        if p.get('fault'):
            fails.append('%s is never shown: %s' % (who, str(p['fault'])[:170]))
            continue
        rect, a, b = p.get('rect'), p.get('t0'), p.get('t1')
        if not rect or not (_num(a) and _num(b)) or b <= a:
            fails.append('%s was not measured on screen' % who)
            continue
        x, y, w, h = rect
        if p.get('fit') is False:
            area = p.get('area')
            fails.append('%s is %d x %d px and does not fit its blank area%s: shorten the kicker or the line, or give it a larger area'
                         % (who, round(w), round(h), (' of %d x %d px' % (round(area[2]), round(area[3]))) if area else ''))
        off = min(x, y, W - (x + w), H - (y + h))
        if off < K['edge_px'] - 0.5:
            fails.append('%s is %d px from the frame edge (at least %d)' % (who, round(off), K['edge_px']))
        rows = inks.get(pid)
        if not rows:
            fails.append('%s: the picture under it was not read' % who)
        else:
            st['frames'] += len(rows)
            t_bad, share = max(rows, key=lambda r: r[1])
            st['worst'] = max(st['worst'], share)
            over = [r for r in rows if r[1] > K['max_ink'] + 1e-12]
            if over:
                fails.append('%s covers ink at %.2f s: %.2f %% of the picture under it (at most %.2f %%; in %d of the %d frames read)'
                             % (who, t_bad, 100 * share, 100 * K['max_ink'], len(over), len(rows)))
        if tag:
            continue
        for name, ds, ts, dd, td, broken in camera_change(curves, a, b):
            if broken:
                fails.append('%s: %d camera sample(s) of %s are not numbers' % (who, broken, name))
            elif ds > K['scale_tol'] + 1e-9:
                fails.append('%s is up while the camera of %s zooms (its scale changes by %.3f, at %.2f s): end it before the move or start it after'
                             % (who, name, ds, ts if _num(ts) else a))
            elif dd >= K['shift_px']:
                fails.append('%s is up while the camera of %s moves (%.1f px, at %.2f s): end it before the move or start it after'
                             % (who, name, dd, td if _num(td) else a))
        for g in guards or []:
            if min(b, g['t1']) - max(a, g['t0']) > SEAM_TOL:
                fails.append('%s is up inside the %s %s (%.2f-%.2f s): end it before the join or start it after'
                             % (who, 'dissolve' if g.get('dissolve') else 'seam', g.get('id'), g['t0'], g['t1']))
        if b - a < K['min_read'] - 1e-9:
            warns.append('%s is up for %.1f s (a kicker and a line need about %g s to be read)' % (who, b - a, K['min_read']))
    return fails, warns, st


def _blank_areas():
    """tools/blank_areas.py (the ink measure), or None when the file is not there."""
    tools = os.path.join(FILM_DIR, 'tools')
    if not os.path.exists(os.path.join(tools, 'blank_areas.py')):
        return None
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import blank_areas as BA
    return BA


def _curves(ctx):
    """(out/camera_curves.json, note) through gates/camera_policy_gate.py: rebuilt when stale on a film with a camera
    policy, read as it stands on a film without one. (None, why) when it cannot be read."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import camera_policy_gate as CPG
    policy = (ctx.get('cfg') or {}).get('product_camera')
    if policy in CPG.POLICIES:
        cur, _, note = CPG.load_camera(ctx, policy)
        if cur is not None and not isinstance(cur, dict):
            return None, 'out/camera_curves.json is not an object, so the camera under the plates cannot be read'
        return cur, note
    cur = CPG._read(CPG._paths(ctx))[0]
    if cur is not None and not isinstance(cur, dict):
        return None, 'out/camera_curves.json is not an object, so the camera under the plates cannot be read'
    return cur, ('' if cur is not None else 'out/camera_curves.json or out/camera_report.json is missing, so the camera under the plates cannot be read (the build writes both: node scenes/lib/camera.js --curves ...)')


def _curves_as_they_stand(ctx):
    """out/camera_curves.json when it is there, for the moments a picture changes (scroll steps, streamed answers): no
    rebuild, no finding. A film with tags only does not need the file; it is read when it exists."""
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import camera_policy_gate as CPG
        with open(CPG._paths(ctx)['cur'], encoding='utf-8') as f:
            cur = json.load(f)
        return cur if isinstance(cur, dict) else None
    except Exception:
        return None


MOTION_WINDOWS = ('scroll', 'stream', 'reveal', 'seq')       # the scheduled motion of a footage shot (lib/camera.js trace): the picture has changed when one ends


def change_marks(tl, guards, curves, fps=30.0):
    """The film times just after which the picture under a plate is read (sample_times reads one frame after a mark):
    every cut and the frame before it, the end of every seam or dissolve window and the frame before it opens, the
    start of every footage shot, and the end of every scroll step, streamed answer, typed line and played clip."""
    f = 1.0 / (fps if _num(fps) and fps > 0 else 30.0)
    marks = []
    for c in (tl or {}).get('cuts') or []:
        if _num(c):
            marks += [c - 2 * f, c]
    for g in guards or []:
        marks += [g['t0'] - 2 * f, g['t1']]
    for sh in (curves or {}).get('shots') or []:
        if not isinstance(sh, dict):
            continue
        if _num(sh.get('t0')):
            marks.append(sh['t0'])
        W = sh.get('windows') if isinstance(sh.get('windows'), dict) else {}
        for k in MOTION_WINDOWS:
            marks += [w[1] for w in (W.get(k) or []) if isinstance(w, (list, tuple)) and len(w) >= 2 and _num(w[1])]
    return marks


def gate_blank(ctx, M, under=None):
    """(ok, detail) of `overlay on blank`. M: the measurement of the overlay pass, or None when that pass failed.
    under(ctx, shots, W, H) -> [{id, t, file}] replaces the Chrome pass (the selftest)."""
    called = scene_has_plates(ctx)
    if M is None:
        return (True, SKIP_BLANK) if not called else (False, 'no measurement: the plates of the scene were not read')
    plates = collect_plates(M)
    if not plates:
        return True, (SKIP_BLANK if not called else 'the scene calls OVL.plate, but no plate was registered in the frames read')
    K, allow, err = blank_cfg(ctx.get('qa'))
    if err:
        return False, err
    try:
        import numpy as np
        from PIL import Image
    except ImportError:                                      # a pass, and a `warn:` so that the row does not read as checked
        return True, 'skipped, warn: numpy and Pillow are needed to read pixels (%d plate(s) not checked)' % len(plates)
    BA = _blank_areas()
    if BA is None:
        return False, 'tools/blank_areas.py is missing: it holds the ink measure this row uses'
    W, H = int(M.get('W') or 1280), int(M.get('H') or 720)
    tl, fps = ctx.get('timeline') or {}, float(ctx.get('fps') or 30)
    judged = {pid: p for pid, p in plates.items() if pid not in allow}
    curves, note = None, ''
    if tl.get('shots') and any(p.get('style') != 'tag' and not p.get('fault') for p in judged.values()):
        curves, note = _curves(ctx)
        if curves is None:
            return False, note
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import shot_edges_gate as SEG
        guards = SEG.windows(ctx)
    except Exception as e:
        return False, 'the seam windows could not be read (gates/shot_edges_gate.py: %s)' % str(e)[:100]
    marks = change_marks(tl, guards, curves if curves is not None else _curves_as_they_stand(ctx), fps)
    skip = [(g['t0'], g['t1']) for g in guards if g['t1'] > g['t0']]      # in motion by design: read before it opens and after it closes
    todo = {pid: p for pid, p in judged.items() if not p.get('fault') and p.get('rect') and _num(p.get('t0')) and _num(p.get('t1')) and p['t1'] > p['t0']}
    inks = {}
    shots = plan_under(todo, K, W, H, fps, marks, skip)
    if shots:
        try:
            crops = (under or under_chrome)(ctx, shots, W, H)
        except Exception as e:                               # a row that cannot measure fails; the other rows keep their verdicts
            return False, 'plates-off pass: %s' % str(e)[:170]
        try:
            for c in crops:
                with Image.open(c['file']) as im:
                    inks.setdefault(str(c['id']), []).append((float(c['t']), BA.ink_share(np.asarray(im.convert('L')), K['thr'])))
        except (OSError, KeyError, TypeError, ValueError) as e:
            return False, 'plates-off pass: a crop could not be read (%s: %s)' % (type(e).__name__, str(e)[:120])
    fails, warns, st = check_plates(plates, K, inks, curves, guards, W, H, allow)
    tail = ''
    if st['allowed']:
        tail += '; %d allowed: %s' % (len(st['allowed']), '; '.join(st['allowed'])[:160])
    if warns or note.startswith('warn:'):
        tail += '; warn: ' + '; '.join(warns + ([note[5:].strip()] if note.startswith('warn:') else []))[:220]
    if fails:
        return False, ('; '.join(fails))[:420] + tail
    n = st['plates'] + st['tags']
    if not n:
        return True, 'no plate to judge' + tail
    return True, ('%d plate(s) and %d tag(s) on blank areas for their whole time (%d frames read; most ink under one %.2f %% of its box)%s'
                  % (st['plates'], st['tags'], st['frames'], 100 * st['worst'], ', clear of camera moves and seams' if st['plates'] else '')) + tail


def _blank_row(ctx, M, under=None):
    try:
        ok, detail = gate_blank(ctx, M, under)
    except Exception as e:                                   # this row's own failure never takes the caption rows with it
        ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
    return (GATE_NAMES[5], ok, detail)


# ----------------------------------------------------------------------------- gate entry point ----
def run(ctx, measure_fn=None, under_fn=None):
    """measure_fn and under_fn stand in for the two browser passes (the selftest hands in synthetic measurements)."""
    qa, project = ctx.get('qa', {}), ctx['project']
    W, H = 1280, 720
    dur = float(ctx.get('dur') or ctx['timeline'].get('total', 0))
    gpath = os.path.join(project, 'out', 'caption_groups.json')
    gdoc = json.load(open(gpath, encoding='utf-8')) if os.path.exists(gpath) else None
    groups = (gdoc or {}).get('groups', [])
    keep_out = float((gdoc or {}).get('creditKeepOut', 4.0))
    res = []
    try:
        M = (measure_fn or measure)(ctx['scene_html'], project, ctx['timeline'], groups, W, H, dur, grid=float(qa.get('overlay_grid', 0.5)))
    except Exception as e:                                   # a gate that cannot measure is a failed gate, never a skipped one
        return [(GATE_NAMES[0], False, 'measure pass: %s' % str(e)[:140])] + [(n, False, 'no measurement') for n in GATE_NAMES[1:5]] + [_blank_row(ctx, None, under_fn)]
    fails, warns = check_overlays(M['samples'], W, H, dur, float(qa.get('overlay_safe_box', 0.8)), keep_out, float(qa.get('overlay_action_box', 0.9)))
    nbox = sum(len([b for b in s['boxes'] if b['opacity'] >= 0.06]) for s in M['samples'])
    res.append((GATE_NAMES[0], not fails, (fails[:3] if fails else '%d samples, %d visible overlay boxes' % (len(M['samples']), nbox)) if not warns or fails else '%d samples, %d boxes; warn %s' % (len(M['samples']), nbox, warns[:2])))
    if gdoc is None:
        res += [(n, True, 'no caption lane (out/caption_groups.json absent)') for n in GATE_NAMES[1:4]]
    else:
        f, w = check_shape(groups, W, H, int(qa.get('caption_max_words', 6)), int(qa.get('caption_max_chars_per_line', 42)), keep_out, gdoc.get('end'),
                           explicit=('caption_max_words' in qa and 'caption_max_chars_per_line' in qa))
        shown = len([g for g in groups if g.get('fate') != 'drop'])
        res.append((GATE_NAMES[1], not f, f[:3] if f else '%d groups shown%s' % (shown, '; warn %s' % w[:2] if w else '')))
        srt = ctx.get('srt')
        cues = None
        if srt and os.path.exists(srt):
            sys.path.insert(0, os.path.join(FILM_DIR, 'tools'))
            try:
                from captions_srt import parse_srt
                cues = parse_srt(open(srt, encoding='utf-8').read())
            except Exception:
                cues = None
        f, w = check_timing(groups, ctx['timeline'].get('phases', []), ctx.get('words'), cues)
        res.append((GATE_NAMES[2], not f, f[:3] if f else 'words within 80 ms, windows envelop, SRT == lane%s' % ('; warn %s' % w[:2] if w else '')))
        if M.get('crops'):
            f, w, per_phase = check_contrast(groups, M['crops'], H, (gdoc.get('luma') or None))
            json.dump(per_phase, open(os.path.join(project, 'out', 'caption_luma.json'), 'w'), indent=1)
            res.append((GATE_NAMES[3], not f, f[:3] if f else '%d captions probed, per-phase luma -> out/caption_luma.json' % len(M['crops'])))
        else:
            res.append((GATE_NAMES[3], not M.get('hasCap') or not shown, 'no caption crops (lane not drawn in the scene?)' if shown and M.get('hasCap') else 'lane off'))
    bad = check_heroes(M.get('windows', []), int(qa.get('hero_max_per_film', 2)))
    nh = len([w for w in M.get('windows', []) if w.get('kind') == 'hero'])
    res.append((GATE_NAMES[4], not bad, bad[:3] if bad else '%d hero window%s' % (nh, '' if nh == 1 else 's')))
    res.append(_blank_row(ctx, M, under_fn))
    return res


# ----------------------------------------------------------------------------- selftest + CLI ----
def selftest():
    from PIL import Image
    W, H, dur = 1280, 720, 40.0
    sb = safe_box(W, H); assert [round(v) for v in sb] == [128, 72, 1024, 576], sb
    # overlays: a safe lower third, a caption, an off-safe callout, a collision, a credit-zone hit, an 11 px overflow
    S = [{'t': 5.0, 'boxes': [{'kind': 'lt', 'id': 'lt1', 'box': [80, 560, 400, 80], 'opacity': 1}, {'kind': 'cap', 'id': '', 'box': [520, 600, 600, 44], 'opacity': 1}], 'overflow': []},
         {'t': 9.0, 'boxes': [{'kind': 'callout', 'id': 'c1', 'box': [1100, 500, 300, 120], 'opacity': 1}], 'overflow': [{'text': 'long persona name', 'off': {'right': 11}}]},
         {'t': 12.0, 'boxes': [{'kind': 'lt', 'id': 'lt2', 'box': [200, 500, 400, 80], 'opacity': 1}, {'kind': 'cap', 'id': '', 'box': [300, 540, 600, 44], 'opacity': 1}], 'overflow': []},
         {'t': 37.5, 'boxes': [{'kind': 'cap', 'id': '', 'box': [400, 605, 400, 40], 'opacity': 0.9}], 'overflow': []},
         {'t': 20.0, 'boxes': [{'kind': 'hero', 'id': 'h', 'box': [0, 300, 1280, 160], 'opacity': 1, 'bleed': True}], 'overflow': [{'text': 'kiss', 'off': {'left': 3}}]}]
    f, w = check_overlays(S, W, H, dur)
    assert len(f) == 4 and any('action-safe' in x for x in f) and any('collide' in x for x in f) and any('credit' in x for x in f) and any('off-canvas' in x for x in f), f
    assert len(w) == 1, w                                     # the 3 px kiss is a warning, the bleed opt-out skips the safe test
    # shape
    G = [{'id': 'cg-0', 'phase': 'hook', 'style': 'anchor', 'fate': 'rail', 'in': 0.02, 'out': 2.6, 'lines': ['Every Monday, the operations', 'lead at Acme asks.'],
          'words': [{'w': 'Every', 'start': 0.1, 'end': 0.3, 'i': 0}, {'w': 'Monday,', 'start': 0.36, 'end': 0.7, 'i': 1}, {'w': 'the', 'start': 0.76, 'end': 0.9, 'i': 2}]},
         {'id': 'cg-1', 'phase': 'hook', 'style': 'anchor', 'fate': 'rail', 'in': 2.5, 'out': 2.8, 'lines': ['a', 'b', 'c'], 'words': [{'w': 'x', 'start': 2.55, 'end': 2.7, 'i': 3}] * 7},
         {'id': 'cg-2', 'phase': 'close', 'style': 'keynote', 'fate': 'embed', 'in': 30.0, 'out': 32.0, 'lines': ['ONE ANSWER THE WHOLE TEAM CAN TRUST TODAY'], 'words': [{'w': 'One', 'start': 30.1, 'end': 30.3, 'i': 0}]}]
    f, w = check_shape(G, W, H, end=41.2)
    assert any('7 words' in x for x in f) and any('3 lines' in x for x in f) and any('< 0.5' in x for x in f) and any('co-visible' in x for x in f), f
    assert any('chars >' in x for x in f) and any('92%' in x for x in f), f
    assert not [x for x in f if x.startswith('cg-0')], f
    # timing
    phases = [{'name': 'hook', 'start': 0.0, 'dur': 9.0}, {'name': 'close', 'start': 29.0, 'dur': 5.0}]
    words = {'hook': [{'t': 0.1, 'd': 0.2, 'w': 'Every'}, {'t': 0.36, 'd': 0.34, 'w': 'Monday,'}, {'t': 0.76, 'd': 0.14, 'w': 'the'}, {'t': 2.55, 'd': 0.15, 'w': 'x'}], 'close': [{'t': 1.1, 'd': 0.2, 'w': 'One'}]}
    f, w = check_timing(G[:1], phases, words, srt_cues=[(0.02, 2.6)])
    assert not f, f
    bad = dict(G[0]); bad['in'] = 0.35; bad['words'] = [dict(G[0]['words'][0], start=0.3)] + G[0]['words'][1:]
    f, w = check_timing([bad], phases, words, srt_cues=[(0.5, 2.6), (3, 4)])
    assert any('in 0.35 > first' in x for x in f) and any('drifts 200 ms' in x for x in f) and any('SRT has 2' in x for x in f), f
    # v5.3: phrase cues of a script written without spaces (lib/captions.js marks them "finished"). The words of such a cue are
    # the voice's tokens, about two characters each, and a phase may have text and no token at all
    line1, line2 = '上周四十二台变压器超过了额定负荷', '其中九台为医院供电'
    toks = [line1[i:i + 2] for i in range(0, len(line1), 2)]
    PH = [{'id': 'cg-0', 'phase': 'risk', 'style': 'anchor', 'fate': 'rail', 'finished': True, 'in': 19.9, 'out': 22.6, 'lines': [line1],
           'words': [{'w': x, 'start': 20.0 + 0.3 * i, 'end': 20.25 + 0.3 * i, 'i': i} for i, x in enumerate(toks)]},
          {'id': 'cg-1', 'phase': 'ask', 'style': 'anchor', 'fate': 'rail', 'finished': True, 'in': 22.9, 'out': 24.6, 'lines': [line2], 'words': [{'w': line2, 'start': 23.0, 'end': 24.5, 'i': 0}]}]
    assert _cells(line1) == 32 and _cells('Acme 42') == 7 and _cells('e' + chr(0x301)) == 1, _cells(line1)
    f, w = check_shape(PH, W, H, end=41.2)
    assert not f, f                                           # 8 tokens in a line of 16 characters is one phrase, not 8 words
    f, w = check_shape([dict(PH[0], finished=False)], W, H, end=41.2)
    assert any('8 words > 6' in x for x in f), f              # the same group read as a word cue keeps the word limit
    f, w = check_shape([dict(PH[0], lines=[line1 + line1])], W, H, end=41.2)
    assert any('64 cells > 42' in x for x in f), f            # a phrase line is still held to the line length, in display cells
    phases_p = [{'name': 'risk', 'start': 0.0, 'dur': 22.8}, {'name': 'ask', 'start': 22.9, 'dur': 3.0}]
    words_p = {'risk': [{'t': 20.0 + 0.3 * i, 'd': 0.25, 'w': x} for i, x in enumerate(toks)], 'ask': []}
    f, w = check_timing(PH, phases_p, words_p)
    assert not f and not w, (f, w)                            # tokens are checked by index; a phase with text and no tokens passes
    f, w = check_timing([dict(PH[1], finished=False)], phases_p, words_p)
    assert any('has no WORDS index' in x for x in f), f       # a word cue with no token behind it still fails
    f, w = check_timing([dict(PH[0], words=[dict(PH[0]['words'][0], start=20.3)] + PH[0]['words'][1:])], phases_p, words_p)
    assert any('drifts 300 ms' in x for x in f), f            # and a phrase cue whose token drifts from the narration still fails
    # contrast: synthetic crops — dark footage, white product page, mid grey
    d = tempfile.mkdtemp()
    crops = {}
    for gid, col in [('cg-dark', (20, 24, 30)), ('cg-white', (250, 250, 252)), ('cg-mid', (120, 120, 120))]:
        p = os.path.join(d, gid + '.jpg'); Image.new('RGB', (400, 60), col).save(p, quality=95); crops[gid] = p
    GG = [{'id': k, 'phase': k, 'style': 'anchor', 'fate': 'rail', 'in': 0, 'out': 1} for k in crops]
    f, w, per = check_contrast(GG, crops, H)
    assert [x.split()[0] for x in f] == ['cg-white'], f                       # anchor (shadow) fails only over the white page
    assert per['cg-white']['mean'] > 240 and per['cg-dark']['mean'] < 40, per
    f2, _, _ = check_contrast(GG, crops, H, luma_override=per)                 # with the probe fed back the lane switches to dark ink
    assert not f2, f2
    ok, ratio, thr, note = contrast_check('#FFFFFF', (250, 250, 250), (255, 255, 255), ('none', 0.0), 32.4, 600, 720)
    assert not ok and 'washout' in note, (ok, ratio, note)
    assert abs(wcag((255, 255, 255), (0, 0, 0)) - 21.0) < 0.01
    # heroes
    Wn = [{'kind': 'hero', 'id': 'h1', 't0': 10, 't1': 12.4}, {'kind': 'hero', 'id': 'h2', 't0': 12.8, 't1': 15}, {'kind': 'hero', 'id': 'h3', 't0': 14.5, 't1': 16}, {'kind': 'lt', 'id': 'l', 't0': 0, 't1': 5}]
    bad = check_heroes(Wn)
    assert len(bad) == 3 and any('co-visible' in x for x in bad) and any('air' in x for x in bad) and any('> 2' in x for x in bad), bad
    assert not check_heroes(Wn[:1])
    import shutil
    shutil.rmtree(d, ignore_errors=True)
    n = _selftest_plates(W, H, dur)
    print('overlay_gate selftest OK: safe box %s, overflow/collision/credit, shape and timing of word and phrase cues, contrast (dark %.0f / white %.0f / mid %.0f luma), heroes'
          % ([round(v) for v in sb], per['cg-dark']['mean'], per['cg-white']['mean'], per['cg-mid']['mean']))
    print('overlay_gate selftest OK: overlay on blank, %d checks; a film with no plate gets the five 5.2.6 rows unchanged and the new row skipped' % n)


# the five rows 5.2.6 returned for the two legacy projects of _legacy_case(), with a measurement and without one
# (taken from the 5.2.6 gate with the same stand-in measurement)
_SAFE_526 = ['t=9.00 callout "" outside action-safe [1100, 500, 300, 120]', 't=9.00 "long persona name" off-canvas {\'right\': 11}', 't=12.00 lt x cap collide']
_NO_LANE = 'no caption lane (out/caption_groups.json absent)'
ROWS_526 = {
    ('bare', True): [('overlays safe', False, _SAFE_526), ('caption shape', True, _NO_LANE), ('caption timing', True, _NO_LANE), ('caption contrast', True, _NO_LANE),
                     ('hero scarcity', False, ['0.40 s air between h1 and h2 (< 0.6)'])],
    ('lane', True): [('overlays safe', False, _SAFE_526), ('caption shape', True, '1 groups shown'), ('caption timing', True, 'words within 80 ms, windows envelop, SRT == lane'),
                     ('caption contrast', True, '1 captions probed, per-phase luma -> out/caption_luma.json'), ('hero scarcity', False, ['0.40 s air between h1 and h2 (< 0.6)'])],
    ('bare', False): [('overlays safe', False, 'measure pass: chrome not found')] + [(n, False, 'no measurement') for n in GATE_NAMES[1:5]],
    ('lane', False): [('overlays safe', False, 'measure pass: chrome not found')] + [(n, False, 'no measurement') for n in GATE_NAMES[1:5]],
}


def _legacy_case(d, lane):
    """A project as 5.2.6 films are: a scene with no plate, a stand-in measurement, and (lane) a caption lane with one
    probed group. -> (ctx, M)"""
    from PIL import Image
    os.makedirs(os.path.join(d, 'scenes'))
    os.makedirs(os.path.join(d, 'out'))
    with open(os.path.join(d, 'scenes', 'film.html'), 'w', encoding='utf-8') as f:
        f.write('<div id="ovl"></div><script>OVL.lowerThird($("#ovl"), t, { id: "lt1", t0: 4, dur: 4.8, label: "THE ANALYST", text: "Build it where the data is." });</script>')
    S = [{'t': 5.0, 'boxes': [{'kind': 'lt', 'id': 'lt1', 'box': [80, 560, 400, 80], 'opacity': 1}, {'kind': 'cap', 'id': '', 'box': [520, 600, 600, 44], 'opacity': 1}], 'overflow': []},
         {'t': 9.0, 'boxes': [{'kind': 'callout', 'id': 'c1', 'box': [1100, 500, 300, 120], 'opacity': 1}], 'overflow': [{'text': 'long persona name', 'off': {'right': 11}}]},
         {'t': 12.0, 'boxes': [{'kind': 'lt', 'id': 'lt2', 'box': [200, 500, 400, 80], 'opacity': 1}, {'kind': 'cap', 'id': '', 'box': [300, 540, 600, 44], 'opacity': 1}], 'overflow': []},
         {'t': 20.0, 'boxes': [{'kind': 'hero', 'id': 'h', 'box': [0, 300, 1280, 160], 'opacity': 1, 'bleed': True}], 'overflow': [{'text': 'kiss', 'off': {'left': 3}}]}]
    Wn = [{'kind': 'hero', 'id': 'h1', 't0': 10, 't1': 12.4, 'text': 'governed'}, {'kind': 'hero', 'id': 'h2', 't0': 12.8, 't1': 15, 'text': 'Monday'},
          {'kind': 'lt', 'id': 'lt1', 't0': 4, 't1': 8.8, 'text': 'Build it where the data is.'}]
    M = {'W': 1280, 'H': 720, 'samples': S, 'windows': Wn, 'crops': {}, 'hasCap': bool(lane)}
    phases = [{'name': 'hook', 'start': 0.0, 'dur': 9.0}]
    words = {'hook': [{'t': 0.1, 'd': 0.2, 'w': 'Every'}, {'t': 0.36, 'd': 0.34, 'w': 'Monday,'}, {'t': 0.76, 'd': 0.14, 'w': 'the'}]}
    ctx = {'project': d, 'qa': {}, 'cfg': {}, 'timeline': {'total': 40.0, 'cuts': [], 'phases': phases}, 'dur': 40.0, 'fps': 30,
           'scene_html': os.path.join(d, 'scenes', 'film.html'), 'words': words, 'srt': None}
    if lane:
        G = [{'id': 'cg-0', 'phase': 'hook', 'style': 'anchor', 'fate': 'rail', 'in': 0.02, 'out': 2.6, 'lines': ['Every Monday, the'],
              'words': [{'w': 'Every', 'start': 0.1, 'end': 0.3, 'i': 0}, {'w': 'Monday,', 'start': 0.36, 'end': 0.7, 'i': 1}, {'w': 'the', 'start': 0.76, 'end': 0.9, 'i': 2}]}]
        with open(os.path.join(d, 'out', 'caption_groups.json'), 'w', encoding='utf-8') as f:
            json.dump({'groups': G, 'end': 41.2}, f)
        p = os.path.join(d, 'out', 'cg-0.jpg')
        Image.new('RGB', (400, 60), (20, 24, 30)).save(p, quality=95)
        M['crops'] = {'cg-0': p}
    return ctx, M


def _selftest_plates(W, H, dur):
    """v5.3: the plate rows, on stand-in measurements and drawn crops (no browser). -> checks run"""
    import shutil
    from PIL import Image
    try:
        import numpy as np
    except ImportError:                                      # the row itself passes with a note without numpy; so does this part
        np = None
    BA = _blank_areas()
    assert BA is not None, 'tools/blank_areas.py not found beside gates/'
    n = [0]

    def t(cond, msg):
        n[0] += 1
        assert cond, msg

    def boom(*a, **k):
        raise RuntimeError('chrome not found')
    tmp = tempfile.mkdtemp(prefix='overlay_gate_')
    try:
        # ---- backward compatibility: a film with no plate, with and without a measurement
        for lane in ('bare', 'lane'):
            ctx, M = _legacy_case(os.path.join(tmp, 'legacy_' + lane), lane == 'lane')
            got = run(ctx, measure_fn=lambda *a, **k: M)
            t(got[:5] == ROWS_526[(lane, True)], 'no plate (%s): the first five rows are the 5.2.6 rows: %s' % (lane, got[:5]))
            t(got[5] == ('overlay on blank', True, SKIP_BLANK) and [r[0] for r in got] == GATE_NAMES, 'no plate (%s): the new row passes as not configured: %s' % (lane, got[5:]))
            got = run(ctx, measure_fn=boom)
            t(got[:5] == ROWS_526[(lane, False)] and got[5] == ('overlay on blank', True, SKIP_BLANK), 'no plate, no measurement (%s): five rows fail as in 5.2.6, the new row stays skipped: %s' % (lane, got))
        t(all(len(x) <= 18 for x in GATE_NAMES) and len(set(GATE_NAMES)) == 6, 'six row names, each at most 18 characters')
        if np is None:
            print('  SKIP  numpy is not installed: the plate checks that read pixels did not run (the row passes with a note without it)')
            return n[0]

        # ---- the safe-zone row: a plate in a margin is not an action-safe failure; it still collides and keeps out of the credit footer
        Sp = [{'t': 5.0, 'boxes': [{'kind': 'plate', 'id': 'cap-a', 'box': [43, 620, 380, 70], 'opacity': 1}], 'overflow': []},
              {'t': 6.0, 'boxes': [{'kind': 'plate', 'id': 'cap-a', 'box': [43, 620, 380, 70], 'opacity': 1}, {'kind': 'lt', 'id': 'lt', 'box': [130, 600, 400, 80], 'opacity': 1}], 'overflow': []},
              {'t': 38.0, 'boxes': [{'kind': 'plate', 'id': 'tag', 'box': [400, 650, 300, 31], 'opacity': 1}], 'overflow': []}]
        f, w = check_overlays(Sp, W, H, dur)
        t(len(f) == 2 and 't=6.00 plate x lt collide' in f and 't=38.00 plate in the credit footer' in f, 'overlays safe: a plate 43 px from the edge passes the safe test, collides with a lower third, and fails in the credit footer: %s' % f)

        # ---- ink under a plate, on drawn crops
        def pic(kind):
            g = np.full((110, 720), 246, dtype=np.uint8)
            if kind == 'text':
                g[40:54, 30:330:3] = 60                              # one line of small text
            elif kind == 'rule':
                g[55, :] = 214                                       # a hairline 32 levels off its panel
            elif kind == 'edge':
                g[:, 400:] = 236                                     # the border of a panel 10 levels off: under the threshold of 12
            elif kind == 'ramp':
                g[:] = np.linspace(200, 246, 720).astype(np.uint8)[None, :]
            elif kind == 'speck':
                g[20, 20] = 60                                       # one stray pixel
            return g
        sh = dict((k, BA.ink_share(pic(k), BLANK['thr'])) for k in ('blank', 'text', 'rule', 'edge', 'ramp', 'speck'))
        t(sh['blank'] == 0 and sh['ramp'] == 0 and sh['edge'] == 0 and 0 < sh['speck'] <= BLANK['max_ink'] and sh['text'] > 0.03 and sh['rule'] > 0.02,
          'ink under a plate: a flat panel, a gradient and a 10-level panel edge read 0; a stray pixel stays under the limit; a line of text and a hairline are far over it: %s' % sh)
        t(BA.ink_share(pic('edge'), BA.THR) > 0, 'the finder reads at %d levels, the gate at %d: a mark between the two is avoided by the finder and tolerated here' % (BA.THR, BLANK['thr']))

        # ---- sample times and the plan
        T = sample_times(12.0, 18.0)
        t(T[0] == 12.033 and T[-1] == 17.967 and len(T) == 13 and all(b - a <= 0.5 + 1e-6 for a, b in zip(T, T[1:])), 'sample times: one frame inside each end, at most 0.5 s apart: %s' % T)
        T = sample_times(12.0, 18.0, marks=[14.0, 16.5, 30.0, 12.0])
        t(14.033 in T and 16.533 in T and len(T) == 15, 'sample times: one frame after every cut, seam edge and scroll end inside the window')
        T = sample_times(0.0, 120.0, dict(BLANK, max_samples=10, max_gap=0), marks=[60.0])
        t(len(T) == 10 and T[0] == 0.033 and T[-1] == 119.967 and 60.033 in T, 'sample times: with max_gap 0, capped at max_samples, the ends and the marks kept: %s' % T)
        t(sample_times(5.0, 5.05) == [5.025], 'sample times: a window of a frame or two is read once')
        T = sample_times(0.0, 120.0, dict(BLANK, max_samples=10, max_gap=0), marks=[3.0 * i for i in range(1, 40)])
        t(len(T) == 10 and T[0] == 0.033 and T[-1] == 119.967 and T[1] == 3.033 and T[-2] == 117.033 and all(b - a < 25 for a, b in zip(T, T[1:])),
          'sample times: with more marks than room, an even choice of them across the whole window: %s' % T)
        T = sample_times(4.0, 64.0, marks=[20.0, 41.5])
        t(60 <= len(T) <= 64 and all(b - a <= 1.0 + 1e-6 for a, b in zip(T, T[1:])) and 20.033 in T and 41.533 in T and len(sample_times(4.0, 15.9)) == 24,
          'sample times: a window too long for max_samples (a tag for a whole act) is still read once a second; one of up to 12 s is read every 0.5 s (%d frames for 60 s)' % len(T))
        T = sample_times(12.0, 18.0, marks=[14.0, 15.2], skip=[(14.5, 15.5)])
        t(14.033 in T and not any(14.5 <= x <= 15.5 for x in T) and T[0] == 12.033 and T[-1] == 17.967 and sample_times(14.6, 15.4, skip=[(14.5, 15.5)]) == sample_times(14.6, 15.4),
          'sample times: nothing is read inside a window in which the picture moves by design; a plate that lies wholly inside one is still read: %s' % T)
        M_ = change_marks({'cuts': [20.0, 'x']}, [{'id': 's', 't0': 19.66, 't1': 20.42}], {'shots': [{'t0': 4.0, 'windows': {'scroll': [[9.0, 9.9]], 'stream': [[21.0, 24.0]], 'hl': [[5.0, 5.3]]}}, None]}, 30)
        t(sorted(round(x, 3) for x in M_) == [4.0, 9.9, 19.593, 19.933, 20.0, 20.42, 24.0],
          'marks: the frame before and after a cut, before a seam opens and after it closes, a shot start, the end of a scroll step and of a streamed answer: %s' % sorted(round(x, 3) for x in M_))
        shots = plan_under({'a': {'rect': [2, 700, 300, 60], 't0': 1.0, 't1': 3.0}, 'b/c d': {'rect': [100, 100, 200, 50], 't0': 1.0, 't1': 1.4}})
        t(shots[0]['clip'] == {'x': 0, 'y': 695, 'width': 307, 'height': 25} and [s for s in shots if s['id'] == 'b/c d'][0]['clip'] == {'x': 95, 'y': 95, 'width': 210, 'height': 60}
          and all(re.match(r'^\d\d_[A-Za-z0-9_-]+_\d{4}\.\d{3}\.png$', s['file']) for s in shots) and len(set(s['file'] for s in shots)) == len(shots),
          'plan: the box plus a 5 px margin, clamped to the canvas; file names are safe and unique: %s' % shots[0])

        # ---- the camera: judged against the pose it has when the plate comes up
        flat = [{'t': round(i / 30.0, 4), 's': 1.0, 'cx': 640.0, 'cy': 360.0} for i in range(120, 601)]

        def pushed(i):
            u = min(1.0, max(0.0, (i / 30.0 - 22.0) / 1.2))
            return {'t': round(i / 30.0, 4), 's': round(1.0 + 0.15 * u, 5), 'cx': round(640.0 + 60 * u, 2), 'cy': 360.0}
        curves = {'fps': 30, 'shots': [{'shot': 'nb@4.00', 'clip': 'nb', 't0': 4.0, 't1': 20.0, 'samples': flat, 'windows': {'scroll': [[9.0, 9.9]]}},
                                       {'shot': 'answer@20.00', 'clip': 'answer', 't0': 20.0, 't1': 29.5, 'samples': [pushed(i) for i in range(600, 886)], 'windows': {}}]}
        c = camera_change(curves, 12.0, 18.0)
        t(len(c) == 1 and c[0][0] == 'nb@4.00' and c[0][1] == 0 and c[0][3] == 0 and c[0][5] == 0, 'camera: a locked shot does not move: %s' % c)
        c = camera_change(curves, 21.0, 24.0)
        t(len(c) == 1 and abs(c[0][1] - 0.15) < 1e-6 and 22.0 < c[0][2] <= 23.21, 'camera: a push from 1.00 to 1.15 inside the window is a scale change of 0.15: %s' % (c,))
        c = camera_change(curves, 24.0, 28.0)
        t(len(c) == 1 and c[0][1] == 0 and c[0][3] == 0, 'camera: once the push has landed (scale 1.15, held) the camera is still: %s' % (c,))
        pan = {'shots': [{'shot': 'p@0.00', 't0': 0.0, 't1': 4.0, 'samples': [{'t': i / 30.0, 's': 1.5, 'cx': 640.0 + (0.4 if i > 60 else 0.0), 'cy': 360.0} for i in range(121)]}]}
        c = camera_change(pan, 0.0, 4.0)
        t(abs(c[0][3] - 0.6) < 1e-6 and c[0][1] == 0, 'camera: a 0.4 px pan at scale 1.5 is 0.6 px on screen: %s' % (c,))
        bad = {'shots': [{'shot': 'x@0.00', 't0': 0.0, 't1': 2.0, 'samples': [{'t': 0.0, 's': 1.0, 'cx': 640.0, 'cy': 360.0}, {'t': 1.0, 's': None, 'cx': 640.0, 'cy': 360.0}]}]}
        t(camera_change(bad, 0.0, 2.0)[0][5] == 1 and camera_change({'shots': None}, 0, 9) == [] and camera_change(None, 0, 9) == [], 'camera: a sample that is not a number is counted; no curves, no finding')
        P_ = {'cap-pan': {'kind': 'plate', 'id': 'cap-pan', 'style': 'plate', 't0': 0.5, 't1': 3.5, 'rect': [234.0, 632.0, 457.0, 70.0], 'fit': True}}
        f_, w_, s_ = check_plates(P_, BLANK, {'cap-pan': [(1.0, 0.0)]}, pan, [])
        f2_, _, _ = check_plates(dict(P_, **{'cap-pan': dict(P_['cap-pan'], style='tag')}), BLANK, {'cap-pan': [(1.0, 0.0)]}, pan, [])
        t(len(f_) == 1 and "plate 'cap-pan' is up while the camera of p@0.00 moves (0.6 px, at 2.03 s)" in f_[0] and not f2_ and not w_,
          'camera: a plate up while the camera pans by 0.6 px fails with the time; a tag may ride through it: %s' % f_)

        # ---- the row itself, through gate_blank with a stand-in for the browser pass
        def plate(pid, t0, t1, rect=(234, 632, 457, 70), style='plate', **kw):
            return dict({'kind': 'plate', 'id': pid, 't0': t0, 't1': t1, 'style': style, 'text': 'One answer from the notebook the team trusts', 'kicker': 'GOVERNED DATA' if style == 'plate' else '',
                         'anchor': 'auto', 'area': [232, 448, 1032, 256], 'rect': list(rect) if rect else None, 'fit': True, 'shown': True, 'asked': [t0, t1]}, **kw)
        TAG = plate('tag-data', 4.0, 29.5, rect=(866, 671, 396, 31), style='tag', text='Fictional company · synthetic data')

        def measured(rows):
            S, x = [], 0.3
            while x < 39.9:
                S.append({'t': round(x, 3), 'overflow': [], 'boxes': [{'kind': 'plate', 'id': r['id'], 'box': [r['rect'][0], r['rect'][1], r['rect'][2] + 0.4, r['rect'][3]], 'opacity': 1.0, 'text': r['text'][:60]}
                                                                    for r in rows if r.get('rect') and not r.get('fault') and r['t0'] + 0.35 <= x <= r['t1'] - 0.3]})
                x += 0.5
            return {'W': 1280, 'H': 720, 'samples': S, 'windows': rows, 'crops': {}, 'hasCap': False}

        def under(pics=None):
            def fn(ctx, shots, W_, H_):
                os.makedirs(os.path.join(tmp, 'crops'), exist_ok=True)
                out = []
                for s in shots:
                    p = os.path.join(tmp, 'crops', s['file'])
                    Image.fromarray(pic((pics or {}).get(s['id'], lambda x: 'blank')(s['t']))).save(p)
                    out.append({'id': s['id'], 't': s['t'], 'file': p})
                fn.shots = shots
                return out
            return fn
        TL = {'total': 40.0, 'cuts': [4.0, 20.0, 29.5], 'shots': [{'clip': 'nb', 't0': 4.0, 't1': 20.0}, {'clip': 'answer', 't0': 20.0, 't1': 29.5}],
              'seams': [{'id': 'nb->answer', 'cut': 20.0, 't0': 19.66, 't1': 20.42, 'type': 'cut', 'technique': 'cut-the-curve'}], 'phases': []}

        def proj(name, scene="OVL.plate($('#ovl'), t, { id: 'cap-a', t0: 12, dur: 6, kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts' });", cur=curves, cfg=None, qa=None, tl=TL):
            d = os.path.join(tmp, name)
            os.makedirs(os.path.join(d, 'scenes'))
            os.makedirs(os.path.join(d, 'out'))
            with open(os.path.join(d, 'scenes', 'film.html'), 'w', encoding='utf-8') as fh:
                fh.write('<div id="ovl"></div><script>\n// OVL.plate(old) in a comment is not a call\n' + scene + '\n</script>')
            if cur is not None:
                with open(os.path.join(d, 'out', 'camera_curves.json'), 'w', encoding='utf-8') as fh:
                    json.dump(cur, fh)
                with open(os.path.join(d, 'out', 'camera_report.json'), 'w', encoding='utf-8') as fh:
                    json.dump({'policy': {'name': cur.get('policy')}} if cur.get('policy') else {}, fh)
            return {'project': d, 'qa': qa or {}, 'cfg': cfg or {}, 'timeline': tl, 'dur': 40.0, 'fps': 30, 'scene_html': os.path.join(d, 'scenes', 'film.html'), 'words': None, 'srt': None}

        honest = proj('honest')
        t(scene_has_plates(honest) and not scene_has_plates(proj('nocall', scene="OVL.lowerThird($('#ovl'), t, {});")), 'the scene is read for OVL.plate( outside comments')
        P = collect_plates(measured([plate('cap-a', 12.0, 18.0), TAG]))
        t(sorted(P) == ['cap-a', 'tag-data'] and P['cap-a']['rect'] == [234.0, 632.0, 457.4, 70.0] and P['cap-a']['t0'] == 12.0 and P['tag-data']['style'] == 'tag' and len(P['cap-a']['seen']) >= 10,
          'collect: registry rows joined with the boxes measured on screen (the measured box wins): %s' % P['cap-a']['rect'])
        P = collect_plates({'samples': measured([plate('cap-a', 12.0, 18.0)])['samples'], 'windows': []})
        t(P['cap-a']['t0'] == 12.8 and P['cap-a']['t1'] == 17.3 and P['cap-a']['style'] == 'plate', 'collect: with no registry row the window is what the samples saw: %s-%s' % (P['cap-a']['t0'], P['cap-a']['t1']))
        u = under()
        ok, d = gate_blank(honest, measured([plate('cap-a', 12.0, 18.0), TAG]), u)
        t(ok and d.startswith('1 plate(s) and 1 tag(s) on blank areas for their whole time') and 'warn' not in d and 'most ink under one 0.00 %' in d, 'honest film: a plate on a blank area inside one locked shot and a data tag across the whole act pass with no waiver: %s' % d)
        tt = sorted(s['t'] for s in u.shots if s['id'] == 'tag-data')
        t(all(b - a <= 1.0 + 1e-6 for a, b in zip(tt, tt[1:])) and 4.033 in tt and 29.467 in tt and 19.627 in tt and 20.453 in tt and 9.933 in tt and not any(19.66 <= x <= 20.42 for x in tt),
          'the tag is read at both ends, once a second between, one frame before the seam opens and one after it closes, after the scroll step, and never inside the seam: %s' % tt)
        ok, d = gate_blank(honest, measured([TAG]), under({'tag-data': lambda x: 'text' if 19.66 <= x <= 20.42 else 'blank'}))
        t(ok and d.startswith('0 plate(s) and 1 tag(s)') and 'camera' not in d, 'a tag that rides through a join is not read while the picture slides under it: %s' % d)
        ok, d = gate_blank(honest, measured([TAG]), under({'tag-data': lambda x: 'text' if 19.0 <= x < 19.66 else 'blank'}))
        t(not ok and "tag 'tag-data' covers ink at 19." in d, 'ink that is under a tag when the seam opens fails, whatever the grid: %s' % d)
        u = under()
        gate_blank(proj('tagonly'), measured([TAG]), u)
        t(9.933 in [s['t'] for s in u.shots], 'a film with tags only still reads the frame after a scroll step when the camera samples are there')
        M_ = measured([plate('cap-a', 12.0, 18.0)])
        M_['windows'] = [dict(plate('cap-b', 12.0, 18.0), rect=[1, None, 3, 4]), dict(plate('cap-c', 12.0, 18.0), rect=[1, 2])]
        M_['samples'] = [dict(s, boxes=[]) for s in M_['samples']]
        ok, d = gate_blank(honest, M_, under())
        t(not ok and "plate 'cap-b' was not measured on screen" in d and "plate 'cap-c' was not measured on screen" in d, 'a registry row with no rectangle of four numbers was not measured: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-a', 12.0, 18.0)]), under({'cap-a': lambda x: 'text' if x >= 15.0 else 'blank'}))
        t(not ok and "plate 'cap-a' covers ink at 15." in d and 'at most 0.10 %' in d and 'of the 13 frames read' in d, 'text that comes up under a plate half way through its window fails, with the time: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-a', 12.0, 18.0)]), under({'cap-a': lambda x: 'rule'}))
        t(not ok and 'covers ink at 12.03 s' in d, 'a hairline under a plate fails: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-a', 12.0, 18.0)]), under({'cap-a': lambda x: 'edge' if x > 14 else 'speck'}))
        t(ok, 'a 10-level panel edge and a stray pixel under a plate pass: %s' % d)
        ok, d = gate_blank(honest, measured([TAG]), under({'tag-data': lambda x: 'text' if 21 < x < 22 else 'blank'}))
        t(not ok and "tag 'tag-data' covers ink at 21." in d, 'a tag is held to the ink rule for its whole time: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-push', 21.0, 24.0)]), under())
        t(not ok and "plate 'cap-push' is up while the camera of answer@20.00 zooms (its scale changes by 0.150" in d, 'a plate up during a push fails: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-after', 24.0, 28.0), plate('tag-push', 21.0, 28.0, rect=(866, 671, 396, 31), style='tag')]), under())
        t(ok and '1 plate(s) and 1 tag(s)' in d, 'a plate that comes up after the push has landed passes, and a tag may ride through the push: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-join', 18.0, 21.0)]), under())
        t(not ok and "plate 'cap-join' is up inside the seam nb->answer (19.66-20.42 s)" in d, 'a plate still up when a seam opens fails: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-before', 14.0, 19.63)]), under())
        t(ok, 'a plate that ends 0.03 s before the seam passes (what lib/overlays.js does by itself): %s' % d)
        ok, d = gate_blank(proj('dissolve', qa={'shot_edges': {'dissolves': [[15.0, 15.3]]}}), measured([plate('cap-a', 12.0, 18.0)]), under())
        t(not ok and 'is up inside the dissolve dissolve 15.00-15.30 (15.00-15.30 s)' in d, 'a declared dissolve window (qa.json shot_edges.dissolves) counts: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-edge', 12.0, 18.0, rect=(6, 640, 300, 70))]), under())
        t(not ok and "plate 'cap-edge' is 6 px from the frame edge (at least 16)" in d, 'a plate 6 px from the frame edge fails: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-ok', 12.0, 18.0, rect=(16, 634, 300, 70))]), under())
        t(ok, 'a plate 16 px from the frame edge passes: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-wide', 12.0, 18.0, fit=False, area=[40, 600, 300, 100])]), under())
        t(not ok and 'is 457 x 70 px and does not fit its blank area of 300 x 100 px: shorten the kicker or the line' in d, 'a plate wider than its blank area fails, with both sizes: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-none', 12.0, 18.0, rect=None, shown=False, fault='no blank area on record for "cap-none" (python tools/blank_areas.py ...)')]), under())
        t(not ok and "plate 'cap-none' is never shown: no blank area on record" in d, 'a plate with no rectangle on record fails: %s' % d)
        ok, d = gate_blank(honest, measured([plate('cap-short', 12.0, 13.2)]), under())
        t(ok and "warn: plate 'cap-short' is up for 1.2 s" in d, 'a plate up for 1.2 s is a warning: %s' % d)
        qa = {'overlay_blank': {'allow': [{'id': 'cap-a', 'reason': 'the owner asked for the label over the watermark'}]}}
        ok, d = gate_blank(proj('allow', qa=qa), measured([plate('cap-a', 12.0, 18.0), TAG]), under({'cap-a': lambda x: 'text'}))
        t(ok and '0 plate(s) and 1 tag(s)' in d and '1 allowed: cap-a "the owner asked for the label over the watermark"' in d, 'an allowed plate is listed and not judged: %s' % d)
        for blk, want in (({'allow': [{'id': 'cap-a', 'reason': 'ok'}]}, 'overlay_blank.allow: each row is'), ({'thr': 'high'}, 'overlay_blank: thr is not a number'), ([1], 'overlay_blank is not an object'),
                          ({'step': 0}, 'step must be above 0')):
            ok, d = gate_blank(proj('cfg%d' % n[0], qa={'overlay_blank': blk}), measured([plate('cap-a', 12.0, 18.0)]), under())
            t(not ok and want in d, 'qa.json overlay_blank %s fails the row: %s' % (blk, d))
        ok, d = gate_blank(proj('thr', qa={'overlay_blank': {'thr': 8}}), measured([plate('cap-a', 12.0, 18.0)]), under({'cap-a': lambda x: 'edge'}))
        t(not ok and 'covers ink' in d, 'qa.json overlay_blank.thr 8 reads the 10-level edge as ink: %s' % d)
        ok, d = gate_blank(proj('nocurves', cur=None), measured([plate('cap-a', 12.0, 18.0)]), under())
        t(not ok and 'out/camera_curves.json or out/camera_report.json is missing' in d, 'a film with footage shots, a plate and no camera samples fails: %s' % d)
        ok, d = gate_blank(proj('nocurves_tag', cur=None), measured([TAG]), under())
        t(ok, 'tags alone need no camera samples: %s' % d)
        ok, d = gate_blank(proj('cards', cur=None, tl=dict(TL, shots=[], seams=[])), measured([plate('cap-a', 12.0, 18.0)]), under())
        t(ok, 'a film with no footage shot has no camera to read: %s' % d)
        locked = dict(curves, policy='locked')
        ok, d = gate_blank(proj('locked', cur=locked, cfg={'product_camera': 'locked'}), measured([plate('cap-a', 12.0, 18.0)]), under())
        t(ok and 'warn' not in d, 'a locked film: the samples are read through the camera policy gate: %s' % d)
        ok, d = gate_blank(proj('otherpolicy', cur=locked, cfg={'product_camera': 'establish-push'}), measured([plate('cap-a', 12.0, 18.0)]), under())
        t(not ok and 'cannot be rebuilt' in d, 'samples written under another camera policy are not trusted: %s' % d[:110])
        ok, d = gate_blank(honest, measured([plate('cap-a', 12.0, 18.0)]), boom)
        t(not ok and d == 'plates-off pass: chrome not found', 'a browser pass that fails, fails this row: %s' % d)
        ok, d = gate_blank(honest, None)
        t(not ok and 'no measurement' in d, 'a scene with plates and no measurement fails: %s' % d)
        ok, d = gate_blank(honest, measured([]))
        t(ok and 'no plate was registered' in d, 'a scene that calls OVL.plate but drew none passes with a note: %s' % d)

        # ---- run(): the six rows together
        Mh = measured([plate('cap-a', 12.0, 18.0), TAG])
        got = run(honest, measure_fn=lambda *a, **k: Mh, under_fn=under())
        seen = sum(len(s['boxes']) for s in Mh['samples'])
        t([r[0] for r in got] == GATE_NAMES and all(r[1] for r in got) and got[0][2] == '%d samples, %d visible overlay boxes' % (len(Mh['samples']), seen) and seen > 50
          and got[4][2] == '0 hero windows' and got[5][2].startswith('1 plate(s) and 1 tag(s)'), 'run(): an honest film with a plate and a tag passes all six rows: %s' % [(r[0], r[1], r[2]) for r in got])
        got = run(honest, measure_fn=lambda *a, **k: measured([plate('cap-a', 12.0, 18.0)]), under_fn=boom)
        t(all(r[1] for r in got[:5]) and not got[5][1] and got[5][2].startswith('plates-off pass'), 'run(): a failed plates pass fails its own row and leaves the other five as they were')
        got = run(honest, measure_fn=boom, under_fn=under())
        t(not any(r[1] for r in got) and got[5][2].startswith('no measurement'), 'run(): with no measurement at all, a scene with plates fails the new row too')
        t('data-ov="plate"' in PLATE_JS and '[data-ov="cap"]' in PLATE_JS and 'deviceScaleFactor: T.dpr' in PLATE_JS and "type: 'png'" in PLATE_JS and UNDER_DPR == 1.5,
          'the browser pass hides plates and the caption lane after each seek and saves lossless crops at 1.5 x')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    assert not os.path.exists(tmp), 'the temporary folder was not removed'
    return n[0]


if __name__ == '__main__':
    argv = sys.argv[1:]
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--selftest' in argv:
        selftest(); sys.exit(0)
    if '--measure' in argv or '--probe' in argv:
        scene = argv[argv.index('--measure' if '--measure' in argv else '--probe') + 1]
        project = os.path.abspath(argv[argv.index('--project') + 1]) if '--project' in argv else os.getcwd()
        TL = json.load(open(os.path.join(project, 'out', 'timeline.json'), encoding='utf-8'))
        gp = os.path.join(project, 'out', 'caption_groups.json')
        gdoc = json.load(open(gp, encoding='utf-8')) if os.path.exists(gp) else {'groups': []}
        res = measure(scene, project, TL, gdoc['groups'], dur=float(gdoc.get('end') or TL['total']))
        dur = float(gdoc.get('end') or TL['total'])
        f, w = check_overlays(res['samples'], res['W'], res['H'], dur)
        print('overlays safe: %s %s' % ('PASS' if not f else 'FAIL', f[:4] or w[:2] or ''))
        if res.get('crops'):
            f, w, per = check_contrast(gdoc['groups'], res['crops'], res['H'], gdoc.get('luma'))
            json.dump(per, open(os.path.join(project, 'out', 'caption_luma.json'), 'w'), indent=1)
            print('caption contrast: %s %s  luma per phase -> out/caption_luma.json %s' % ('PASS' if not f else 'FAIL', f[:4] or '', per))
        print('heroes:', check_heroes(res.get('windows', [])) or 'ok (%d windows)' % len(res.get('windows', [])))

        def _doc(rel):
            try:
                with open(os.path.join(project, rel), encoding='utf-8') as fh:
                    doc = json.load(fh)
                return doc if isinstance(doc, dict) else {}
            except (OSError, ValueError):
                return {}
        row = _blank_row({'project': project, 'qa': _doc('qa.json'), 'cfg': _doc('film.json'), 'timeline': TL, 'scene_html': scene, 'fps': 30}, res)
        print('overlay on blank: %s %s' % ('PASS' if row[1] else 'FAIL', row[2]))
        sys.exit(0)
    print(__doc__)
