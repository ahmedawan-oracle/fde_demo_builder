# -*- coding: utf-8 -*-
"""chart_gate.py — qa_film.py plug-in: a chart is a claim. Every figure a chart draws is traced to claims.json.

    python gates/chart_gate.py --selftest        (synthetic project, node lib/charts.js --check about thirty times: 5 to 20 s)
    python gates/chart_gate.py <project>         the three rows for a project (reads out/scene_receipts.json as QA last
                                                 wrote it; never opens a browser)

lib/charts.js refuses literal numbers at build time; this gate is the adversarial pass over the AUTHORED files and
the mounted charts, so a scene that bypasses the library (or a claims.json edited after the build) still fails QA.

Gates (GATE_NAMES, in order):
  chart claims     `node lib/charts.js --check claims.json <authored files>` — every `claim: '<id>'` / `total: '<id>'`
                   reference in scenes/film.html, scenes/shots.js and qa.json "authored" resolves in claims.json
                   "values" ({id: {value, unit, source}} or {id: number}). FAIL lists file:line id. PASS 'no charts'
                   when the scene loads no lib/charts.js and has no claim: references.
  chart figures    (a) static: inside every CHART.<bars|line|kpiTiles|race|donut>(...) call (comments stripped) no
                   `value:` literal number and no label / legend / note / title / name string that reads as a figure
                   (12.4 %, $3.2M, 1,204 — Q3 / 2025 / Week 12 pass, the same rule as CHART.guardText);
                   (b) mounted: when the scene's receipts are available (gates/_receipts.py: CHART.manifest()), every
                   rendered ref's value equals claims.json values[id].value — the chart shows the traced number, not a
                   stale one. Derived figures (shares, deltas, totals) are never computed: each is its own claim.
                   (c) v5.3, mounted: a race that declares `swaps` shows exactly those rank changes (FAIL otherwise);
                   a line chart shows no stroke pixel at either end of its path one frame before its draw cue
                   (`warn:` only; two frames of the delivered film are compared, so a ground of the stroke's own
                   colour does not count; lib/charts.js names a draw cue only on a film with a camera policy,
                   film.json "product_camera", so the line chart of a film without the key is not judged here).
  chart source     v5.3. PASS 'not configured - skipped' when no chart uses a data-story key (source, heading,
                   reference, emphasis, count, labels, swaps) and qa.json has no "chart_source". Otherwise:
                   FAIL  a chart that says source: true while a claim it draws has no "source" in claims.json;
                         a count outside 1.2-1.6 s or without an emphasis; more than one note; an attribution line
                         outside title-safe (the middle 80 % of the stage), or inside the caption lane while a caption
                         is up during the chart; with "chart_source": "require", a chart with no attribution line;
                         a scene that uses these keys while its mounted lib/charts.js is older than 5.3 (that
                         library ignores them, so nothing they ask for is drawn).
                   warn: a chart with no attribution line beside charts that carry one; more than one accent series in
                         a chart; a key for three series or fewer (label the marks: labels: 'direct'); two or more
                         figures counting at the same moment (a race is exempt: its figures move with their bars).
                   The attribution's place is read from the mounted chart's layout; without receipts the row judges
                   the authored files only and says so.

qa.json keys: "claims" (default claims.json), "authored" (extra files), "chart_receipts": false to skip the mounted
checks, "chart_source": "require" | {"mode": "require", "title_safe": 0.8, "key_max": 3, "caption_size": 0.045,
"caption_bottom": 112, "dot_px": 4, "dot_radius": 5, "dot_tol": 48} (all optional; the values shown are the defaults).
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)
sys.path.insert(0, HERE)

GATE_NAMES = ['chart claims', 'chart figures', 'chart source']
CHART_KINDS = ('bars', 'line', 'kpiTiles', 'race', 'donut')
FIGURE_RE = re.compile(r'\d[\d,]*\.\d+|\d+ ?%|[$€£] ?\d|\d{1,3}(,\d{3})+')     # CHART.guardText's rule
TEXT_KEYS = ('label', 'legend', 'note', 'title', 'name', 'totalLabel', 'sub')
STRIP = lambda s: re.sub(r'(?m)//[^\n]*', ' ', re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', s, flags=re.S))
# v5.3 chart keys that switch the 'chart source' row on ('note' is left out: a 5.2.6 tile carries a note of its own)
STORY_KEYS = ('source', 'heading', 'reference', 'emphasis', 'count', 'labels', 'swaps')
STAGE_W, STAGE_H = 1280.0, 720.0
DEFAULTS = {'require': False, 'title_safe': 0.8, 'key_max': 3, 'caption_size': 0.045, 'caption_bottom': 112,
            'dot_px': 4, 'dot_radius': 5, 'dot_tol': 48}


def _charts_js(project):
    for p in (os.path.join(project, 'scenes', 'lib', 'charts.js'), os.path.join(FILM_DIR, 'lib', 'charts.js')):
        if os.path.exists(p):
            return p
    return None


def authored_files(ctx):
    P, Q = ctx['project'], ctx.get('qa') or {}
    files = [ctx.get('scene_html'), ctx.get('shots_js')] + [os.path.join(P, f) for f in Q.get('authored', [])]
    out, seen = [], set()
    for f in files:
        if f and os.path.exists(f) and os.path.abspath(f) not in seen:
            seen.add(os.path.abspath(f)); out.append(f)
    return out


def call_args(txt, pos, limit=6000):
    depth, i = 1, pos
    while i < len(txt) and i - pos < limit:
        ch = txt[i]
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
            if depth == 0:
                break
        i += 1
    return txt[pos:i]


def static_figures(files):
    """[(file, line, what)] — literal values and figure-like free text inside CHART.<kind>(...) calls."""
    bad = []
    for f in files:
        txt = STRIP(open(f, encoding='utf-8', errors='replace').read())
        base = os.path.basename(f)
        for m in re.finditer(r'\bCHART\s*\.\s*(%s)\s*\(' % '|'.join(CHART_KINDS), txt):
            args = call_args(txt, m.end())
            line0 = txt.count('\n', 0, m.start()) + 1
            for v in re.finditer(r'\bvalue\s*:\s*(-?\d+(?:\.\d+)?)', args):
                bad.append((base, line0 + args.count('\n', 0, v.start()), 'CHART.%s value: %s is a literal — give a claim id' % (m.group(1), v.group(1))))
            for s in re.finditer(r'\b(%s)\s*:\s*([\'"])((?:(?!\2).)*)\2' % '|'.join(TEXT_KEYS), args):
                if FIGURE_RE.search(s.group(3)):
                    bad.append((base, line0 + args.count('\n', 0, s.start()), 'CHART.%s %s %r reads as a figure' % (m.group(1), s.group(1), s.group(3)[:40])))
    return bad


def load_values(claims_path):
    if not os.path.exists(claims_path):
        return None
    doc = json.load(open(claims_path, encoding='utf-8'))
    V = doc.get('values') if isinstance(doc, dict) else None
    out = {}
    for k, v in (V or {}).items():
        out[k] = float(v['value']) if isinstance(v, dict) else float(v)
    return out


def mounted_figures(receipts, values):
    """[(chart id, claim id, shown, traced)] for every CHART.manifest() ref whose value is not the claim's value."""
    bad = []
    for ch in (receipts or {}).get('charts') or []:
        for r in ch.get('refs') or []:
            cid = r.get('claim')
            if cid not in (values or {}):
                bad.append((ch.get('id'), cid, r.get('value'), None))
            elif r.get('value') is None or abs(float(r['value']) - values[cid]) > 1e-9:
                bad.append((ch.get('id'), cid, r.get('value'), values[cid]))
    return bad


# ------------------------------------------------------------------------------------- v5.3: the data story
def chart_calls(files):
    """One row per CHART.<kind>(...) call in the authored files: {file, line, kind, id, keys (the v5.3 keys it uses),
    asked: True (source: true or a claim id) | False (source: false) | None (no source key)}."""
    out = []
    for f in files:
        txt = STRIP(open(f, encoding='utf-8', errors='replace').read())
        for m in re.finditer(r'\bCHART\s*\.\s*(%s)\s*\(' % '|'.join(CHART_KINDS), txt):
            args = call_args(txt, m.end())
            idm = re.search(r'\bid\s*:\s*([\'"])([^\'"\n]+)\1', args)
            sm = re.search(r'\bsource\s*:\s*(true\b|false\b|null\b|[\'"])', args)
            asked = None if not sm or sm.group(1) == 'null' else sm.group(1) != 'false'
            out.append({'file': os.path.basename(f), 'line': txt.count('\n', 0, m.start()) + 1, 'kind': m.group(1),
                        'id': idm.group(2) if idm else 'CHART.' + m.group(1),
                        'keys': sorted(k for k in STORY_KEYS if re.search(r'\b%s\s*:' % k, args)), 'asked': asked})
    return out


def safe_box(frac):
    ix, iy = STAGE_W * (1 - frac) / 2, STAGE_H * (1 - frac) / 2
    return [ix, iy, STAGE_W - 2 * ix, STAGE_H - 2 * iy]


def inside(box, safe, tol=1.0):
    return box[0] >= safe[0] - tol and box[1] >= safe[1] - tol and box[0] + box[2] <= safe[0] + safe[2] + tol and box[1] + box[3] <= safe[1] + safe[3] + tol


def intersects(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


def caption_bands(groups, t0, t1, cfg):
    """The caption lane's box (stage px) for every caption group on screen at some moment of [t0, t1]: the lane's nominal
    box as lib/captions.js lays it out (two lines of 0.045 x the stage height at most, a pill pad, 112 px of a 1080 frame
    above the bottom edge, up to 80 % of the width). -> [(group id, [x, y, w, h])]"""
    out = []
    for g in groups or []:
        if g.get('fate') == 'drop' or g.get('out') is None or g.get('in') is None or g['out'] <= t0 or g['in'] >= t1:
            continue
        n = max(1, len(g.get('lines') or [1]))
        if g.get('fate') == 'embed':                         # a centred keynote caption: 0.16 x the stage height a line
            h = n * 0.16 * STAGE_H * 1.2
            out.append((g.get('id'), [STAGE_W * 0.05, STAGE_H / 2 - h / 2, STAGE_W * 0.9, h]))
            continue
        px = float(cfg['caption_size']) * STAGE_H
        h = n * px * 1.2 + 0.8 * px
        out.append((g.get('id'), [STAGE_W * 0.1, STAGE_H - float(cfg['caption_bottom']) * STAGE_H / 1080.0 - h, STAGE_W * 0.8, h]))
    return out


def count_overlaps(charts):
    """[(t, [chart:claim, ...])] — every moment at which two or more figures start counting together or one starts while
    another still runs. A race lists no count (its figures move with their bars by design)."""
    runs = sorted((float(c['t0']), float(c['t1']), '%s:%s' % (ch.get('id'), c.get('claim'))) for ch in charts for c in (ch.get('counts') or []))
    out, i = [], 0
    while i < len(runs):
        grp, end = [runs[i]], runs[i][1]
        j = i + 1
        while j < len(runs) and runs[j][0] < end - 1e-6:       # starts before the running ones have all stopped
            grp.append(runs[j]); end = max(end, runs[j][1]); j += 1
        if len(grp) > 1:
            out.append((grp[0][0], [g[2] for g in grp]))
        i = j
    return out


def swap_faults(receipts):
    """[(chart id, declared, measured)] for every race whose declared rank changes are not the ones its data shows."""
    return [(ch.get('id'), ch['swaps'].get('declared'), ch['swaps'].get('measured')) for ch in (receipts or {}).get('charts') or []
            if isinstance(ch.get('swaps'), dict) and ch['swaps'].get('declared') is not None and ch['swaps'].get('declared') != ch['swaps'].get('measured')]


def _cfg(qa):
    cfg, raw = dict(DEFAULTS), (qa or {}).get('chart_source')
    if isinstance(raw, str):
        cfg['require'] = raw.lower() == 'require'
    elif isinstance(raw, dict):
        cfg.update({k: v for k, v in raw.items() if k in DEFAULTS})
        cfg['require'] = bool(raw.get('require')) or str(raw.get('mode', '')).lower() == 'require'
    return cfg, raw


def source_row(ctx, files, rep, receipts, note):
    """(ok, detail) of the 'chart source' row. rep = the charts.js --check report, receipts = the scene receipts or None."""
    cfg, raw = _cfg(ctx.get('qa'))
    calls = chart_calls(files)
    mounted = [c for c in (receipts or {}).get('charts') or [] if 'asked' in c]          # charts mounted by a 5.3 library
    used = lambda c: c.get('asked') is not None or c.get('heading') or c.get('reference') or (c.get('emphasis') is not None and c.get('emphasis') >= 0) or (c.get('swaps') or {}).get('declared') is not None
    if raw is None and not any(c['keys'] for c in calls) and not any(used(c) for c in mounted):
        return True, 'not configured - skipped (no chart uses source, heading, reference, emphasis, count, labels or swaps)'
    fails, warns, notes = [], [], []
    # a chart mounted by a library from before 5.3 lists none of these keys: it ignored them, so nothing they ask for is drawn
    old = [c.get('id') for c in (receipts or {}).get('charts') or [] if isinstance(c, dict) and 'asked' not in c]
    if old and any(c['keys'] for c in calls):
        fails.append('the scene\'s lib/charts.js is older than 5.3 (chart %s is mounted without the data-story keys), so the attribution, heading and reference are not drawn: copy the kit\'s lib/charts.js into scenes/lib/, or delete out/scene_receipts.json if an older build wrote it' % old[0])
    for m in rep.get('source_missing') or []:
        fails.append('%s draws claim %s, which has no "source" in claims.json' % (m.get('chart'), m.get('id')))
    for s in rep.get('story') or []:
        fails.append('%s:%s %s: %s' % (os.path.basename(str(s.get('file'))), s.get('line'), s.get('chart'), s.get('what')))
    rows = [{'id': c.get('id'), 'asked': c.get('asked'), 'm': c} for c in mounted] if mounted else [{'id': c['id'], 'asked': c['asked'], 'm': None} for c in calls]
    if receipts is None:
        notes.append('mounted charts not checked (%s)' % str(note)[:60])
    groups = None
    gp = os.path.join(ctx.get('project') or '.', 'out', 'caption_groups.json')
    if os.path.exists(gp):
        try:
            doc = json.load(open(gp, encoding='utf-8'))
            groups = doc.get('groups') if isinstance(doc, dict) else doc
        except ValueError:
            groups = None
    safe, unmeasured = safe_box(float(cfg['title_safe'])), 0
    for r in rows:
        c = r['m']
        if not r['asked'] or c is None:
            continue
        src = c.get('source') or {}
        if not str(src.get('text') or '').strip():
            fails.append('%s asks for an attribution line and draws none' % r['id'])
            continue
        rect = src.get('rect')
        if not rect:
            unmeasured += 1
            continue
        if not inside(rect, safe):
            fails.append('the attribution of %s at %s is outside title-safe %s' % (r['id'], [round(v) for v in rect], [round(v) for v in safe]))
        t1 = c.get('end') if c.get('end') is not None else 1e9
        hit = [g for g, band in caption_bands(groups, c.get('start') or 0, t1, cfg) if intersects(rect, band)]
        if hit:
            fails.append('the attribution of %s (y %d-%d) sits in the caption lane while caption %s is up: place the chart higher' % (r['id'], rect[1], rect[1] + rect[3], hit[0]))
    if unmeasured:
        notes.append('the place of %d attribution line(s) was not measured' % unmeasured)
    bare = [r['id'] for r in rows if r['asked'] is None]
    stated = [r['id'] for r in rows if r['asked'] is False]
    if cfg['require']:
        fails += ['%s carries no attribution line (qa.json "chart_source": "require")' % i for i in bare + stated]
    else:
        if bare:
            warns.append('%d chart(s) carry no attribution line: %s (source: true draws it; source: false says the chart has none)' % (len(bare), ', '.join(map(str, bare[:4]))))
        if stated:
            notes.append('%d chart(s) state source: false' % len(stated))
    for c in mounted:
        if (c.get('accents') or 0) > 1:
            warns.append('%s has %d accent series: one series carries the accent (emphasis)' % (c.get('id'), c['accents']))
        if 0 < (c.get('key') or 0) <= int(cfg['key_max']):
            warns.append('%s uses a key for %d series: label the marks themselves (labels: \'direct\')' % (c.get('id'), c['key']))
    for t, ids in count_overlaps(mounted):
        warns.append('%d figures count together at %.2f s (%s): one figure per moment (count + emphasis)' % (len(ids), t, ', '.join(ids[:3])))
    if fails:
        return False, '; '.join(fails[:3]) + (' (+%d more)' % (len(fails) - 3) if len(fails) > 3 else '')
    shown = len([r for r in rows if r['asked']])
    # without the mounted charts the row has read the authored calls only: it knows what they ask for, not what is drawn
    detail = '%d of %d chart(s) %s an attribution line' % (shown, len(rows), 'carry' if mounted else 'ask for')
    if warns:
        detail += '; warn: ' + '; '.join(warns[:3]) + (' (+%d more)' % (len(warns) - 3) if len(warns) > 3 else '')
    if notes:
        detail += '; ' + '; '.join(notes)
    return True, detail


def colour_rgb(colour):
    """(r, g, b) of '#rrggbb', '#rgb', 'rgb(r, g, b)' or 'rgba(r, g, b, a)'; None for anything else (a colour name, a
    gradient): the pixel check then has no colour to look for and leaves that chart alone."""
    s = str(colour or '').strip()
    m = re.match(r'^#([0-9a-fA-F]{6})$', s)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    m = re.match(r'^#([0-9a-fA-F]{3})$', s)
    if m:
        return tuple(int(ch * 2, 16) for ch in m.group(1))
    m = re.match(r'^rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,[^)]*)?\)$', s)
    if m and all(int(v) <= 255 for v in m.groups()):
        return tuple(int(v) for v in m.groups())
    return None


def stroke_pixels(rgb, pts, colour, radius=5, tol=48):
    """How many pixels within `radius` of any of `pts` ([[x, y], ...], pixels of `rgb`, an HxWx3 uint8 array) are within
    `tol` levels of `colour` (see colour_rgb) on every channel. 0 when the colour cannot be read."""
    import numpy as np
    h, w = rgb.shape[:2]
    if colour_rgb(colour) is None:
        return 0
    want = np.array(colour_rgb(colour), dtype=np.int16)
    seen = np.zeros((h, w), dtype=bool)
    for x, y in pts:
        x0, x1, y0, y1 = max(0, int(x) - radius), min(w, int(x) + radius + 1), max(0, int(y) - radius), min(h, int(y) + radius + 1)
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        near = (xx - x) ** 2 + (yy - y) ** 2 <= radius * radius
        close = (np.abs(rgb[y0:y1, x0:x1].astype(np.int16) - want) <= tol).all(axis=2)
        seen[y0:y1, x0:x1] |= near & close
    return int(seen.sum())


def _frame(film, t):
    """One frame of the film at t, scaled to the stage (1280x720), as an HxWx3 array; None when it cannot be read."""
    import numpy as np
    try:
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % max(0.0, t), '-i', film, '-frames:v', '1',
                            '-vf', 'scale=%d:%d' % (STAGE_W, STAGE_H), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0 or len(r.stdout) != int(STAGE_W) * int(STAGE_H) * 3:
        return None
    return np.frombuffer(r.stdout, dtype=np.uint8).reshape(int(STAGE_H), int(STAGE_W), 3)


def draw_cue_dots(ctx, receipts, cfg, frame=None):
    """['<chart>: N px at t=..'] for every line chart that shows stroke-coloured pixels at an end of its path one frame before
    its draw cue and did not show them one frame before the chart came up. `frame(t)` is injectable for the selftest."""
    film, fps = ctx.get('film'), float(ctx.get('fps') or 30)
    out = []
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    for c in (receipts or {}).get('charts') or []:
        d = c.get('draw') if isinstance(c.get('draw'), dict) else {}
        stage = d.get('stage') if isinstance(d.get('stage'), list) else []
        pts = [p for p in stage if isinstance(p, (list, tuple)) and len(p) == 2 and num(p[0]) and num(p[1])]
        # a chart whose place, draw time or colour cannot be read is left alone: this check only ever adds a warning
        if not pts or len(pts) != len(stage) or colour_rgb(d.get('color')) is None or not num(d.get('t')) or not num(c.get('start')):
            continue
        grab = frame or (lambda t: _frame(film, t) if film and os.path.exists(film) else None)
        try:
            a, b = grab(d['t'] - 1.0 / fps), grab(max(0.0, c['start'] - 1.0 / fps))
            if a is None or b is None:
                continue
            n = stroke_pixels(a, pts, d['color'], int(cfg['dot_radius']), int(cfg['dot_tol'])) - stroke_pixels(b, pts, d['color'], int(cfg['dot_radius']), int(cfg['dot_tol']))
        except ImportError:                                  # no numpy: the pixels are not read
            return out
        if n >= int(cfg['dot_px']):
            out.append('%s: %d px at t=%.2f' % (c.get('id'), n, d['t'] - 1.0 / fps))
    return out


def run(ctx):
    P, Q = ctx['project'], ctx.get('qa') or {}
    claims = os.path.join(P, Q.get('claims', 'claims.json'))
    files = authored_files(ctx)
    refs = sum(len(re.findall(r'\b(?:claim|total)\s*:\s*[\'"]', STRIP(open(f, encoding='utf-8', errors='replace').read()))) for f in files)
    scene = ctx.get('scene_html') or ''
    uses = bool(scene and os.path.exists(scene) and re.search(r'lib/charts\.js', open(scene, encoding='utf-8', errors='replace').read()))
    res = []
    if not uses and not refs:
        return [('chart claims', True, 'no charts in this scene (no lib/charts.js, no claim: references)'),
                ('chart figures', True, 'no charts in this scene'), ('chart source', True, 'not configured - skipped (no charts in this scene)')]
    js = _charts_js(P)
    rep = {}
    if not os.path.exists(claims):
        res.append(('chart claims', False, '%s missing: charts need a "values" map to draw from' % os.path.relpath(claims, P)))
    elif js is None:
        res.append(('chart claims', False, 'lib/charts.js not found (copy lib/charts.js into scenes/lib/)'))
    else:
        r = subprocess.run(['node', js, '--check', claims] + files, capture_output=True, text=True, cwd=P)
        try:                                       # charts.js prints one pretty-printed JSON object
            s = r.stdout.strip()
            rep = json.loads(s[s.index('{'):]) if '{' in s else {}
        except ValueError:
            rep = {}
        if rep and r.returncode in (0, 1) and not rep.get('missing') and (r.returncode == 0 or rep.get('source_missing') or rep.get('story')):
            res.append(('chart claims', True, '%d claim refs resolve in %d values' % (rep.get('found', 0), rep.get('values', 0))))
        elif r.returncode == 1 and rep.get('missing'):
            miss = ['%s:%s %s' % (os.path.basename(x['file']), x['line'], x['id']) for x in rep['missing']]
            res.append(('chart claims', False, 'untraceable %s (add them to claims.json "values" with a source)' % miss[:4]))
        else:
            res.append(('chart claims', False, 'charts.js --check failed (%s): %s' % (r.returncode, (r.stderr or r.stdout).strip()[-160:])))
    bad = static_figures(files)
    parts = []
    if bad:
        parts.append('literal figures %s' % ['%s:%d %s' % b for b in bad[:3]])
    values = load_values(claims) or {}
    R, note = None, 'chart_receipts is off' if Q.get('chart_receipts', True) is False else 'the scene loads no lib/charts.js'
    if Q.get('chart_receipts', True) is not False and uses:
        import _receipts
        R, note = _receipts.load(ctx)
        if R is None:
            parts.append('mounted charts not checked (%s)' % note[:80])
        else:
            mb = mounted_figures(R, values)
            if mb:
                parts.append('mounted value != claim (chart, id, shown, traced) %s' % mb[:3])
                bad = bad or mb
            else:
                n = sum(len(c.get('refs') or []) for c in R.get('charts') or [])
                parts.append('%d mounted figures equal their claims' % n)
            sf = swap_faults(R)
            if sf:
                parts.append('race swaps declared != measured (chart, declared, measured) %s' % sf[:3])
                bad = bad or sf
            dots = draw_cue_dots(ctx, R, _cfg(Q)[0])
            if dots:
                parts.append('warn: stroke pixels one frame before a draw cue (%s): update lib/charts.js or hide the line until it draws' % ', '.join(dots[:2]))
    res.append(('chart figures', not bad, '; '.join(parts) if parts else 'no literal figures in CHART calls'))
    try:
        ok, detail = source_row(ctx, files, rep, R, note)
    except Exception as e:                                   # a broken gate is a failed gate
        ok, detail = False, 'gate error: %s: %s' % (type(e).__name__, str(e)[:140])
    res.append(('chart source', ok, detail))
    return res


# ----------------------------------------------------------------------------------------------- selftest
def _selftest():
    import time
    T0 = time.time()
    tmp = tempfile.mkdtemp(prefix='chartgate_')
    os.makedirs(os.path.join(tmp, 'scenes'))
    json.dump({'claims': [], 'values': {'late_west': {'value': 15.2, 'unit': '%', 'source': 'Deliveries table'}, 'late_north': 9.8}},
              open(os.path.join(tmp, 'claims.json'), 'w'))
    good = ("<script src=\"lib/charts.js\"></script><script>\n// CHART.bars(x, {value: 99}) in a comment is inert\n"
            "CHART.bars($('#ovl'), { id: 'lateBars', series: [{label: 'West', claim: 'late_west'}, {label: 'North', claim: 'late_north'}],\n"
            "  legend: 'Late delivery rate by region, Q3 2025 (synthetic data)', land: 12.4, end: 30 });\n</script>")
    bad = ("<script src=\"lib/charts.js\"></script><script>\nCHART.bars($('#ovl'), { id: 'b', series: [{label: 'South', claim: 'late_south'}],\n"
           "  value: 12.4, legend: 'up 12.4% this week' });\n</script>")
    sg, sb = os.path.join(tmp, 'scenes', 'good.html'), os.path.join(tmp, 'scenes', 'bad.html')
    open(sg, 'w', encoding='utf-8').write(good); open(sb, 'w', encoding='utf-8').write(bad)
    ok = True

    def check(label, cond, detail=''):
        nonlocal ok
        ok = ok and bool(cond)
        print('  %-44s %s  %s' % (label, 'PASS' if cond else 'FAIL', str(detail)[:150]))
    base = {'project': tmp, 'qa': {'claims': 'claims.json', 'chart_receipts': True}, 'shots_js': None}
    rows = run(dict(base, scene_html=sg, _receipts=({'charts': [{'id': 'lateBars', 'refs': [{'claim': 'late_west', 'value': 15.2}, {'claim': 'late_north', 'value': 9.8}]}]}, 'synthetic')))
    R = {n: (o, d) for n, o, d in rows}
    check('good scene: claims resolve', R['chart claims'][0], R['chart claims'][1])
    check('good scene: no literal figures, mounted == claims', R['chart figures'][0] and '2 mounted' in R['chart figures'][1], R['chart figures'][1])
    check('a 5.2.6 film: the two old rows read as before', rows[0] == ('chart claims', True, '2 claim refs resolve in 2 values') and rows[1] == ('chart figures', True, '2 mounted figures equal their claims'), rows[:2])
    check('a 5.2.6 film: chart source is not configured', [n for n, _, _ in rows] == GATE_NAMES and R['chart source'][0] and R['chart source'][1].startswith('not configured - skipped'), R['chart source'][1])
    R = {n: (o, d) for n, o, d in run(dict(base, scene_html=sb, _receipts=({'charts': [{'id': 'b', 'refs': [{'claim': 'late_west', 'value': 15.0}]}]}, 'synthetic')))}
    check('bad scene: missing claim id fails', not R['chart claims'][0] and 'late_south' in R['chart claims'][1], R['chart claims'][1])
    check('bad scene: literal value + figure text fail', not R['chart figures'][0] and 'value: 12.4' in R['chart figures'][1] and 'reads as a figure' in R['chart figures'][1], R['chart figures'][1])
    check('bad scene: stale mounted value listed', 'mounted value != claim' in R['chart figures'][1], R['chart figures'][1])
    R = {n: (o, d) for n, o, d in run(dict(base, scene_html=sg, _receipts=(None, 'no puppeteer')))}
    check('receipts unavailable -> static only, noted', R['chart figures'][0] and 'not checked' in R['chart figures'][1], R['chart figures'][1])
    plain = os.path.join(tmp, 'scenes', 'plain.html'); open(plain, 'w').write('<script>const x = 1;</script>')
    R = {n: (o, d) for n, o, d in run(dict(base, scene_html=plain))}
    check('scene without charts -> PASS no charts', all(o for o, _ in R.values()) and 'no charts' in R['chart claims'][1] and len(R) == 3 and R['chart source'][1].startswith('not configured - skipped'))
    check('static_figures: Q3 / 2025 / Week 12 allowed', not static_figures([sg]))
    check('mounted_figures pure: 1e-9 tolerance', not mounted_figures({'charts': [{'id': 'a', 'refs': [{'claim': 'x', 'value': 1.0 + 1e-12}]}]}, {'x': 1.0}))

    # ---- v5.3: chart source
    def scene(name, body):
        p = os.path.join(tmp, 'scenes', name)
        open(p, 'w', encoding='utf-8').write('<script src="lib/charts.js"></script><script>\n' + body + '\n</script>')
        return p

    def mount(cid, **kw):
        c = {'id': cid, 'kind': 'bars', 'start': 10.0, 'end': 20.0, 'land': 12.0, 'refs': [{'claim': 'late_west', 'value': 15.2}], 'heading': None,
             'source': {'text': 'Source: Deliveries table', 'lines': 1, 'px': 14, 'box': [8, 340, 160, 18], 'rect': [208, 440, 160, 18]}, 'asked': True,
             'reference': None, 'emphasis': 0, 'note': None, 'accents': 1, 'series': 1, 'key': 0, 'counts': [{'claim': 'late_west', 't0': 10.6, 't1': 12.0}]}
        c.update(kw)
        return c

    def src(scene_path, charts, qa=None, groups=None):
        gp = os.path.join(tmp, 'out', 'caption_groups.json')
        if os.path.exists(gp):
            os.remove(gp)
        if groups is not None:
            os.makedirs(os.path.join(tmp, 'out'), exist_ok=True)
            json.dump({'groups': groups}, open(gp, 'w'))
        rr = run(dict(base, qa=dict(base['qa'], **(qa or {})), scene_html=scene_path, _receipts=(None, 'no browser') if charts is None else ({'charts': charts}, 'synthetic')))
        return {n: (o, d) for n, o, d in rr}
    s1 = scene('src_good.html', "CHART.bars($('#ovl'), { id: 'late', series: [{label: 'West', claim: 'late_west'}], source: true, emphasis: 0, count: 1.4, land: 12, end: 20 });")
    R = src(s1, [mount('late')])
    check('attribution drawn, title-safe, one count -> passes',R['chart source'][0] and R['chart source'][1] == '1 of 1 chart(s) carry an attribution line' and R['chart claims'][0] and R['chart figures'][0], R['chart source'][1])
    R = src(s1, None)
    check('no receipts: the row says what the calls ask for, not what is drawn', R['chart source'][0] and R['chart source'][1].startswith('1 of 1 chart(s) ask for an attribution line') and 'mounted charts not checked' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [{'id': 'late', 'kind': 'bars', 'start': 10.0, 'end': 20.0, 'land': 12.0, 'refs': [{'claim': 'late_west', 'value': 15.2}]}])
    check('source: true mounted by a 5.2.6 lib/charts.js -> fails', not R['chart source'][0] and 'older than 5.3' in R['chart source'][1] and R['chart figures'][0], R['chart source'][1])
    s2 = scene('src_bare.html', "CHART.bars($('#ovl'), { id: 'late', series: [{label: 'West', claim: 'late_west'}, {label: 'North', claim: 'late_north'}], source: true, land: 12, end: 20 });")
    R = src(s2, None)
    check('source: true on a claim with no source -> fails',not R['chart source'][0] and 'late_north' in R['chart source'][1] and R['chart claims'][0], R['chart source'][1])
    check('... and the ids still resolve on chart claims', R['chart claims'] == (True, '2 claim refs resolve in 2 values'), R['chart claims'][1])
    s3 = scene('src_count.html', "CHART.bars($('#ovl'), { id: 'late', series: [{label: 'West', claim: 'late_west'}], source: true, count: 0.6, note: ['a', 'b'], land: 12, end: 20 });")
    R = src(s3, None)
    check('a 0.6 s count without emphasis, two notes -> fails',not R['chart source'][0] and 'count 0.6 s' in R['chart source'][1] and 'without emphasis' in R['chart source'][1] and 'more than one note' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late', source={'text': 'Source: Deliveries table', 'rect': [8, 690, 140, 16]})])
    check('attribution outside title-safe -> fails',not R['chart source'][0] and 'outside title-safe' in R['chart source'][1], R['chart source'][1])
    lane = [{'id': 'g7', 'fate': 'rail', 'in': 11.0, 'out': 13.0, 'lines': ['Three regions are late']}]
    low = mount('late', source={'text': 'Source: Deliveries table', 'rect': [208, 600, 140, 16]})
    R = src(s1, [low], groups=lane)
    check('attribution in the caption lane while a caption is up -> fails',not R['chart source'][0] and 'caption lane' in R['chart source'][1] and 'g7' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [low], groups=[dict(lane[0], **{'in': 21.0, 'out': 23.0})])
    check('the same place with no caption during the chart -> passes',R['chart source'][0], R['chart source'][1])
    R = src(s1, [mount('late')], groups=lane)
    check('attribution above the caption lane -> passes',R['chart source'][0], R['chart source'][1])
    R = src(s1, [mount('late', source={'text': '', 'rect': None})])
    check('asks for an attribution, draws none -> fails',not R['chart source'][0] and 'draws none' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late', source={'text': 'Source: Deliveries table', 'rect': None})])
    check('place not measured -> passes and says so',R['chart source'][0] and 'not measured' in R['chart source'][1] and 'warn:' not in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('other', asked=None, source=None, counts=[])])
    check('one chart without an attribution: warn', R['chart source'][0] and 'warn: 1 chart(s) carry no attribution line: other' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('other', asked=None, source=None, counts=[])], qa={'chart_source': 'require'})
    check('... with "chart_source": "require" -> fails',not R['chart source'][0] and 'other carries no attribution line' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('other', asked=False, source=None, counts=[])])
    check('source: false is stated, not warned', R['chart source'][0] and 'warn:' not in R['chart source'][1] and 'state source: false' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late', accents=2)])
    check('two accent series: warn', R['chart source'][0] and 'warn: late has 2 accent series' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late', kind='donut', key=3)])
    check('a key for three series: warn', R['chart source'][0] and 'uses a key for 3 series' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late', kind='donut', key=5)])
    check('a key for five series: no warning', R['chart source'][0] and 'warn:' not in R['chart source'][1], R['chart source'][1])
    three = [{'claim': 'a', 't0': 10.6, 't1': 11.2}, {'claim': 'b', 't0': 10.66, 't1': 11.26}, {'claim': 'c', 't0': 10.72, 't1': 11.32}]
    R = src(s1, [mount('late', counts=three)])
    check('three figures counting together: warn', R['chart source'][0] and 'warn: 3 figures count together at 10.60 s' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('two', counts=[{'claim': 'x', 't0': 12.0, 't1': 13.4}])])
    check('one count after another: no warning', R['chart source'][0] and 'warn:' not in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('two', counts=[{'claim': 'x', 't0': 11.5, 't1': 12.9}])])
    check('counts in two charts at once: warn', 'warn: 2 figures count together at 10.60 s (late:late_west, two:x)' in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('race', kind='race', counts=[], swaps={'declared': None, 'measured': 4}, accents=1)])
    check('a race lists no count and no undeclared swap fault', R['chart source'][0] and R['chart figures'][0] and 'together' not in R['chart source'][1], R['chart source'][1])
    R = src(s1, [mount('late'), mount('race', kind='race', counts=[], swaps={'declared': 1, 'measured': 2})])
    check('declared race swaps != measured -> chart figures fails',not R['chart figures'][0] and "('race', 1, 2)" in R['chart figures'][1], R['chart figures'][1])
    R = src(s1, [mount('late'), mount('race', kind='race', counts=[], swaps={'declared': 2, 'measured': 2})])
    check('declared race swaps == measured -> passes',R['chart figures'][0], R['chart figures'][1])
    R = src(sg, [{'id': 'lateBars', 'refs': [{'claim': 'late_west', 'value': 15.2}, {'claim': 'late_north', 'value': 9.8}]}], qa={'chart_source': 'require'})
    check('"require" on a film whose charts have no attribution -> fails',not R['chart source'][0] and 'lateBars carries no attribution line' in R['chart source'][1], R['chart source'][1])
    calls = chart_calls([s1, sg, s3])
    check('chart_calls: ids, v5.3 keys, asked', [(c['id'], c['keys'], c['asked']) for c in calls] == [('late', ['count', 'emphasis', 'source'], True), ('lateBars', [], None), ('late', ['count', 'source'], True)], [(c['id'], c['keys'], c['asked']) for c in calls])
    bands = caption_bands(lane, 10, 20, DEFAULTS)
    check('caption band: one line 32.4 px + pill pad, 74.7 px above the bottom', len(bands) == 1 and abs(bands[0][1][1] - (720 - 112 * 720 / 1080.0 - (32.4 * 1.2 + 0.8 * 32.4))) < 1e-6 and bands[0][1][0] == 128.0 and bands[0][1][2] == 1024.0, bands)
    check('count_overlaps: touching runs are not together', count_overlaps([{'id': 'a', 'counts': [{'claim': 'x', 't0': 1.0, 't1': 2.4}, {'claim': 'y', 't0': 2.4, 't1': 3.8}]}]) == [])
    try:
        import numpy as np
        ground = np.zeros((720, 1280, 3), dtype=np.uint8); ground[:] = (8, 42, 52)
        dot = ground.copy(); dot[299:302, 99:102] = (129, 169, 171)                      # a 3x3 speck of the stroke colour on the path start
        mint = ground.copy(); mint[:] = (129, 169, 171)
        check('stroke_pixels: a speck at the path start is counted, the ground is not', stroke_pixels(dot, [[100, 300], [500, 200]], '#81A9AB') == 9 and stroke_pixels(ground, [[100, 300]], '#81A9AB') == 0)
        rc = {'charts': [{'id': 'trend', 'start': 8.0, 'draw': {'t': 8.45, 'color': '#81A9AB', 'ends': [[56, 280], [600, 60]], 'stage': [[100, 300], [500, 200]]}}]}
        seen = []
        check('draw cue: a speck one frame before the draw is reported', draw_cue_dots({'fps': 30}, rc, DEFAULTS, frame=lambda t: (seen.append(round(t, 3)), dot if t > 8.2 else ground)[1]) == ['trend: 9 px at t=8.42'] and seen == [8.417, 7.967], seen)
        check('draw cue: a clean frame is not reported', draw_cue_dots({'fps': 30}, rc, DEFAULTS, frame=lambda t: ground) == [])
        check('draw cue: a ground of the stroke colour does not count', draw_cue_dots({'fps': 30}, rc, DEFAULTS, frame=lambda t: mint) == [])
        check('draw cue: a chart whose place is unknown is skipped', draw_cue_dots({'fps': 30}, {'charts': [{'id': 't', 'start': 8.0, 'draw': {'t': 8.45, 'color': '#81A9AB', 'stage': [None, None]}}]}, DEFAULTS, frame=lambda t: dot) == [])
        recol = lambda col: {'charts': [dict(rc['charts'][0], draw=dict(rc['charts'][0]['draw'], color=col))]}
        check('draw cue: #rgb and rgb() colours are read; a colour name leaves the chart alone',
              draw_cue_dots({'fps': 30}, recol('#8AA'), DEFAULTS, frame=lambda t: dot if t > 8.2 else ground) == ['trend: 9 px at t=8.42']
              and draw_cue_dots({'fps': 30}, recol('rgba(129, 169, 171, 0.9)'), DEFAULTS, frame=lambda t: dot if t > 8.2 else ground) == ['trend: 9 px at t=8.42']
              and draw_cue_dots({'fps': 30}, recol('teal'), DEFAULTS, frame=lambda t: dot if t > 8.2 else ground) == [] and colour_rgb('#81A9AB') == (129, 169, 171) and colour_rgb(None) is None)
        check('draw cue: a record with no draw time is skipped, not an error', draw_cue_dots({'fps': 30}, {'charts': [{'id': 't', 'start': 8.0, 'draw': {'color': '#81A9AB', 'stage': [[100, 300]]}}]}, DEFAULTS, frame=lambda t: dot) == [])
    except ImportError:
        print('  %-44s %s  %s' % ('draw cue pixel checks', 'SKIP', 'numpy is not installed'))
    shutil.rmtree(tmp, ignore_errors=True)
    print('\n%s  (%.1f s)  temporary project removed' % ('SELFTEST PASS' if ok else 'SELFTEST FAIL', time.time() - T0))
    return 0 if ok else 1


def main(argv):
    if '--selftest' in argv:
        return _selftest()
    args = [a for a in argv if not a.startswith('--')]
    if not args or not os.path.isdir(args[0]):
        print(__doc__)
        return 2
    P = os.path.abspath(args[0])
    load = lambda f: json.load(open(os.path.join(P, f), encoding='utf-8')) if os.path.exists(os.path.join(P, f)) else {}
    cfg, qa, tl = load('film.json'), load('qa.json'), load(os.path.join('out', 'timeline.json'))
    scene = os.path.join(P, str(cfg.get('scene', 'scenes/film.html')).split('?')[0])
    film = os.path.join(P, cfg.get('output', os.path.join('out', '%s.mp4' % cfg.get('name', 'film'))))
    rp = os.path.join(P, 'out', 'scene_receipts.json')           # the CLI never opens a browser: it reads what QA last wrote
    cached = (json.load(open(rp, encoding='utf-8')), 'cached') if os.path.exists(rp) else (None, 'no out/scene_receipts.json; qa_film.py writes it')
    rows = run({'project': P, 'qa': qa, 'cfg': cfg, 'timeline': tl, 'film': film, 'fps': 30, 'scene_html': scene, 'shots_js': os.path.join(P, 'scenes', 'shots.js'), '_receipts': cached})
    for n, o, d in rows:
        print('  %-18s %s  %s' % (n, 'PASS' if o else 'FAIL', d))
    return 0 if all(o for _, o, _ in rows) else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
