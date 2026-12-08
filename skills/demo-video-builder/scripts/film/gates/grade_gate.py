# -*- coding: utf-8 -*-
"""grade_gate.py -- QA gates for colour truth on product footage (v4, vfx area). Loaded by qa_film.py.

  ui colour truth      Known UI swatches (brand accent, status chips, panel background, body text) are sampled
                       5x5 in the FINISHED FILM at a full-screen moment and compared with the same patch in the RAW
                       RECORDING (or a user-stated #hex). FAIL when any swatch shifts hue > 6 deg (measured only when
                       both patches have chroma >= 12/255), changes saturation > 10 points, or moves dE76 > 8
                       (the 6 of grade.py plus JPEG q96 + yuv420p loss). If a product clip is graded but no
                       swatches are listed, the gate FAILS: graded product pixels must be verified, not trusted.
                       v5.3: a film whose tags are not BT.709 limited range is also read with the HD matrix forced,
                       as a player that ignores tags shows it (tools/colour.py); a swatch that shifts in that reading
                       is listed as `<name> read as HD` and FAILS. On a film rendered before the colour policy (no
                       take in out/takes.jsonl records one; gates/colour_gate.py) the same finding is a `warn:`, so
                       an older film keeps the verdict it had. A film on the policy has one reading.
  effects off footage  Static: (a) clips.json -- every product clip's `grade` uses adjust keys only, within the
                       product limits (exposure +-0.3, temperature/tint +-0.15), and never lut/saturation/vibrance;
                       (b) the authored scene + shots (comments stripped) never aim a VFX drawing call, a GL finishing
                       pass (GL.pass / GL.chain: vignette, grain, bloom, chromatic aberration), a CSS filter or a blend
                       mode at the footage lane (#clipWrap, #clipImg, #pageImg, #pageDoc, #pageView, FOOT.*, lane.*;
                       v5.3: also the incoming layer of a dissolve, the same ids with the In suffix, #clipWrapIn ...);
                       (c) film.json `grade` never targets product clips.
                       v5.3: a product clip that joins a grade group ("grade": {"group": "<id>"}) is judged by the
                       group's own grade. The marker highlight is allowed: a rule whose selector ends in `.hl.mark`
                       may carry `mix-blend-mode: multiply` (and nothing else that blends or filters) although it sits
                       inside the lane, and so may `...('#clipWrap .hl.mark').style.mixBlendMode = 'multiply'`. Every
                       selector of a list must be the marker: `#clipImg, #clipWrap .hl.mark` names the picture too and
                       fails, and so does `#clipImg.hl.mark` (the marker's classes written onto the picture).
  broll grade          (v5.3) Every clip marked "broll": true that carries a grade is judged by what the MEDIA LEDGER
                       says the clip is; the source type is read from the clip's own ledger record (broll/<clip>/, else
                       the file it reads), never from a second list:
                         the product recording, or extracted from it   corrective keys inside the product limits; a
                                                                       look, a table or saturation FAILS (product
                                                                       pixels are never recoloured, whatever the flag)
                         third-party, people behind/distant/identifiable   corrective keys only; exposure within 0.15 EV,
                                                                       temperature and tint within 0.10, saturation
                                                                       within 0.05; a look or a table at 0.6 at most
                         third-party, people not reviewed yet          the same bounds, reported with `warn:`
                         third-party, review reset by a change of the clip    the bounds of its last review: the ledger
                                                                       resets a review when the frames change, and a
                                                                       new grade changes them. A clip in which a
                                                                       person recorded people stays under the people
                                                                       bounds until a person reviews it again
                         third-party with nobody in it, or made for the film   the b-roll kit; a look no stronger than
                                                                       the top of its band (under the band: `warn:`)
                       Also FAILS: a grade that does not resolve (unknown group, unknown look, a group inside a group),
                       and a look on a source whose transfer is PQ or HLG and that is not a working copy made by
                       tools/ingest.py (a table alone on such a source, which 5.2.6 allowed, is a `warn:`). `warn:`
                       too when a clip was extracted before its grade or group changed, and when the working copy's
                       source was flagged as probably log-encoded.
                       No graded b-roll clip: 'not configured - skipped'. No media ledger, or a record written before
                       v5.3: the bounds by source are not judged and the detail says so; the rest still is.

swatches.json (project root; path from qa.json "swatches", default "swatches.json"):
  [ {"clip": "nb", "t": 12.4, "name": "accent",  "xy": [1680, 32],  "hex": "#0E7C86"},
    {"clip": "nb", "t": 12.4, "name": "panel",   "xy": [900, 600]},
    {"clip": "q",  "t": 20.1, "auto": 6} ]
  xy = SOURCE px of the recording (1920x1080). `t` = film seconds at which that clip is on screen at scale 1.0
  (the establishing hold: shot.t0 + establish.hold + 0.1); when out/timeline.json carries `shots` the gate finds
  t itself from clip + establish. `hex` replaces the raw-recording reference when the brand colour is known.
  `auto: n` picks n flat saturated patches + the flattest bright and dark patch from the raw frame.

    python gates/grade_gate.py --selftest        (synthetic recording + film, ~3 s of ffmpeg)
"""
import json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
import numpy as np
from PIL import Image

GATE_NAMES = ['ui colour truth', 'effects off footage', 'broll grade']
HUE_DEG, SAT_PCT, DE76_MAX, MIN_CHROMA = 6.0, 10.0, 8.0, 12.0
ADJUST_KEYS = ('exposure', 'contrast', 'highlights', 'shadows', 'whites', 'blacks', 'temperature', 'tint')
PRODUCT_LIMITS = {'exposure': 0.3, 'temperature': 0.15, 'tint': 0.15}
FOOTAGE_RE = re.compile(r'clipWrap|clipImg|pageImg|pageDoc|pageView|revealHost|stillHl|pageHl|\bFOOT\.|\blane\.|data-footage|footage', re.I)
VFX_CALL_RE = re.compile(r'\b(?:VFX\s*\.\s*(grain|haze|glitch|waveWarp|bloom|applyBloomGhost|chromaticSplit|drawSeam|vignette)|GL\s*\.\s*(pass|chain))\s*\(')


def call_args(txt, pos, limit=400):
    """The balanced argument list that starts at txt[pos] (just after the opening paren)."""
    depth, i = 1, pos
    while i < len(txt) and i - pos < limit:
        ch = txt[i]
        if ch in '([{': depth += 1
        elif ch in ')]}':
            depth -= 1
            if depth == 0: break
        i += 1
    return txt[pos:i]
# the lane's elements, and (v5.3) the same ids with the In suffix: the incoming layer lib/footage.js draws during a dissolve
CSS_RULE_RE = re.compile(r'#((?:clipWrap|clipImg|pageImg|pageDoc|pageView)(?:In)?)\b[^{]*\{([^}]*)\}', re.S)
STRIP = lambda s: re.sub(r'(?m)//[^\n]*', ' ', re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', s, flags=re.S))
MARK_SEL_RE = re.compile(r'\.(?:hl\.mark|mark\.hl)(?:\.[\w-]+)*$')         # v5.3: the marker highlight of lib/footage.js
LANE_OWN_RE = re.compile(r'(?:clipWrap|clipImg|pageImg|pageDoc|pageView)(?:In)?(?:\.[\w-]+)*$')      # classes written onto a lane element itself
BLEND_DECL_RE = re.compile(r'(?<![-\w])(filter|mix-blend-mode|backdrop-filter)\s*:\s*([^;}]*)')


def marker_selector(sel):
    """True when every selector of a list ends in the marker's own element, `.hl.mark` (further classes allowed). A list
    that also names the picture (`#clipImg, #clipWrap .hl.mark`) is not the marker, and neither are the marker's
    classes written onto a lane element (`#clipImg.hl.mark` is the picture)."""
    parts = [s.strip() for s in sel.split(',')]
    return all(MARK_SEL_RE.search(s) and not LANE_OWN_RE.search(s) for s in parts)


def marker_rule(rule):
    """True for a CSS rule that only styles the marker highlight: every selector of its list ends in `.hl.mark`, its one
    blend is `mix-blend-mode: multiply`, and it carries no filter. The marker multiplies over the product's own text
    inside the lane's highlight layer; it changes no product pixel in the clip."""
    sel, _, body = rule.partition('{')
    if not marker_selector(sel):
        return False
    decls = [(k.lower(), v.strip().lower()) for k, v in BLEND_DECL_RE.findall(body)]
    return bool(decls) and all((k == 'mix-blend-mode' and v in ('multiply', 'multiply !important')) or (k != 'mix-blend-mode' and v == 'none') for k, v in decls)


_frames = {}


def rgb_frame(path, t, w=None, h=None):
    """One RGB frame of a video (or image) as float32 HxWx3 in 0..1 (cached per path + time)."""
    key = (path, None if t is None else round(t, 3), w, h)
    if key not in _frames: _frames[key] = _rgb_frame(path, t, w, h)
    return _frames[key]


def _rgb_frame(path, t, w=None, h=None):
    vf = ['scale=%d:%d' % (w, h)] if w and h else []
    cmd = ['ffmpeg', '-nostdin', '-v', 'error']
    if t is not None: cmd += ['-ss', '%.3f' % t]
    cmd += ['-i', path, '-frames:v', '1'] + (['-vf', ','.join(vf)] if vf else []) + ['-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    r = subprocess.run(cmd, capture_output=True)
    if not w or not h:
        info = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0', path],
                              capture_output=True, text=True).stdout.strip().split(',')
        w, h = int(info[0]), int(info[1])
    if len(r.stdout) < w * h * 3:
        raise RuntimeError('no frame at %.2f s in %s' % (t or 0, os.path.basename(path)))
    return np.frombuffer(r.stdout[:w * h * 3], np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0


def source_time_of(clip):
    """A representative source time for a clip spec (the median window's middle, a still's t, a seq's t0)."""
    if 'win' in clip: return (clip['win'][0] + clip['win'][1]) / 2.0
    if 't' in clip: return float(clip['t'])
    if 't0' in clip: return float(clip['t0']) + 0.05
    L = (clip.get('layers') or [{}])[0]
    return (L['win'][0] + L['win'][1]) / 2.0 if 'win' in L else float(L.get('t', 0))


def map_to_film(clip, x, y, film_w=1920, film_h=1080, src_w=1920):
    """Source px -> film px at camera scale 1.0. still/seq: the crop fills the stage width; page+chrome: full screen;
    page without chrome: the band fills the stage width (scroll assumed at 0 at the sample time)."""
    kind = clip.get('kind')
    if kind == 'page':
        if 'chrome' in clip: return x * film_w / src_w, y * film_w / src_w
        b = clip['band']; k = film_w / b[2]; return (x - b[0]) * k, (y - b[1]) * k
    c = clip.get('crop', [0, 0, src_w, int(src_w * 9 / 16)]); k = film_w / c[2]
    return (x - c[0]) * k, (y - c[1]) * k


def shot_time(clip_name, timeline, swatch):
    if swatch.get('t') is not None: return float(swatch['t'])
    for sh in timeline.get('shots', []) or []:
        if sh.get('clip') == clip_name and sh.get('t0') is not None:
            est = sh.get('establish') or {}
            return float(sh['t0']) + float(est.get('hold', 0)) + 0.1
    return None


_HD = {}                                               # film path -> does a player that ignores its tags show it differently


def film_readings(path, t):
    """[(suffix, frame)] of one film frame: read by its tags as before; and, for a film whose tags are not BT.709 limited,
    read with the HD matrix forced, as a player that ignores tags shows it (tools/colour.py). A film on the delivery
    colour policy has one reading, because the two are the same; so has a project without tools/colour.py."""
    out = [('', rgb_frame(path, t))]
    try:
        _tools = os.path.join(os.path.dirname(HERE), 'tools')   # the tools folder first: no other module named colour can answer
        if sys.path[:1] != [_tools]: sys.path.insert(0, _tools)
        import colour as COL
        if path not in _HD:
            _HD[path] = COL.hd_reading_differs(COL.probe(path))
        if _HD[path]:
            w, h, buf = COL.frame_rgb(path, t, 'hd')
            out.append((' read as HD', np.frombuffer(buf, np.uint8).reshape(h, w, 3).astype(np.float32) / 255.0))
    except (ImportError, AttributeError):
        pass
    return out


def rendered_before_policy(ctx):
    """True when no take on record says this film was rendered under a colour policy (gates/colour_gate.py
    render_policy reads out/takes.jsonl): a film made before v5.3. Such a film keeps the verdict it had, so what the HD
    reading finds on it is a `warn:` and `colour tags` carries the same warning. Without gates/colour_gate.py the
    answer is False and the HD reading fails, as it does on a film rendered under the policy."""
    try:
        if HERE not in sys.path:                           # loaded by its path, with gates/ not on the module path
            sys.path.append(HERE)
        import colour_gate as CG
        return CG.render_policy(ctx.get('project') or '.', ctx.get('film')) is None
    except (ImportError, AttributeError):
        return False


def colour_truth(ctx):
    import grade as GR
    P, Q, C = ctx['project'], ctx.get('qa') or {}, ctx.get('cfg') or {}
    clips_path = os.path.join(P, Q.get('clips', 'clips.json'))
    clips = {c['name']: c for c in json.load(open(clips_path, encoding='utf-8')) if isinstance(c, dict) and c.get('name')} if os.path.exists(clips_path) else {}
    graded = [n for n, c in clips.items() if c.get('grade') and not c.get('broll')]
    sw_path = os.path.join(P, Q.get('swatches', 'swatches.json'))
    if not os.path.exists(sw_path):
        if graded: return False, 'graded product clips %s but no swatches.json to verify them' % graded
        return True, 'no graded product clips, nothing to verify (add swatches.json to check anyway)'
    rows, bad, errs, aside, old = [], [], [], [], None
    for s in json.load(open(sw_path, encoding='utf-8')):
        cl = clips.get(s.get('clip'))
        if not cl: errs.append('%s: unknown clip' % s.get('clip')); continue
        t = shot_time(s['clip'], ctx.get('timeline') or {}, s)
        if t is None: errs.append('%s: no t (give "t" or export shots in timeline.json)' % s['clip']); continue
        if any(w[0] <= t <= w[1] for w in [(x.get('t0', 0), x.get('t1', 0)) for x in (ctx.get('timeline') or {}).get('seams', [])]):
            errs.append('%s: t=%.2f is inside a seam window' % (s['clip'], t)); continue
        src_file = os.path.join(P, cl.get('file', C.get('recording', 'recording.mp4')))
        try:
            raw = rgb_frame(src_file, source_time_of(cl)) if (not s.get('hex') or s.get('auto')) else None
            readings = film_readings(ctx['film'], t)
            film = readings[0][1]
        except Exception as e:
            errs.append('%s: %s' % (s['clip'], str(e)[:80])); continue
        picks = GR.auto_swatches(raw, n=int(s['auto'])) if s.get('auto') else [[s['xy'][0], s['xy'][1], s.get('hex'), s.get('name', s['clip'])]]
        for x, y, hx, name in picks:
            fx, fy = map_to_film(cl, x, y, film.shape[1], film.shape[0])
            if not (0 <= fx < film.shape[1] and 0 <= fy < film.shape[0]): errs.append('%s/%s: maps off screen' % (s['clip'], name)); continue
            ref = GR.hex_to_rgb(hx) if hx else GR.sample_patch(raw, x, y)
            for reading, frame_ in readings:
                got = GR.sample_patch(frame_, fx, fy)
                h0, s0, c0 = GR.hue_sat(ref); h1, s1, c1 = GR.hue_sat(got)
                de = GR.de76(ref, got); dh = GR.hue_delta(h0, h1) if min(c0, c1) >= MIN_CHROMA else 0.0; ds = s1 - s0
                row = (s['clip'], name + reading, round(de, 1), round(dh, 1), round(ds, 1))
                if not reading: rows.append(row)
                if de > DE76_MAX or abs(dh) > HUE_DEG or abs(ds) > SAT_PCT:
                    if reading and old is None: old = rendered_before_policy(ctx)
                    (aside if reading and old else bad).append(row)     # a film from before the colour policy keeps its verdict
    if errs: return False, 'errors ' + '; '.join(errs)[:200]
    if bad: return False, 'shifted (clip, swatch, dE76, hue deg, sat pts) %s' % bad[:4]
    warn = ('  warn: %d swatch(es) shift in a player that ignores the tags %s: rendered before the v5.3 colour policy - rebuild once to correct the tags' % (len(aside), aside[:2])) if aside else ''
    return True, '%d swatches within dE76 %.0f / hue %.0f deg / sat %.0f pts; worst dE %.1f' % (len(rows), DE76_MAX, HUE_DEG, SAT_PCT, max([r[2] for r in rows] or [0])) + warn


def effects_off_footage(ctx):
    P, Q, C = ctx['project'], ctx.get('qa') or {}, ctx.get('cfg') or {}
    problems = []
    clips_path = os.path.join(P, Q.get('clips', 'clips.json'))
    if os.path.exists(clips_path):
        for c in json.load(open(clips_path, encoding='utf-8')):
            if not isinstance(c, dict) or not c.get('name'): continue      # a note in the list is not a clip
            g = c.get('grade')
            if not g or c.get('broll'): continue
            if isinstance(g, dict) and 'group' in g:        # v5.3: a product clip in a grade group is judged by the group's grade
                try:
                    import grade as GR
                    GR.set_project(P); g = GR.resolve_grade(g, broll=False)
                except (ImportError, AttributeError, ValueError) as e:
                    problems.append('%s: %s' % (c['name'], str(e)[:150])); continue
            extra = [k for k in g if k not in ADJUST_KEYS]
            if extra: problems.append('%s: non-adjust grade %s on product footage' % (c['name'], extra))
            for k, lim in PRODUCT_LIMITS.items():
                if abs(float(g.get(k, 0))) > lim + 1e-9: problems.append('%s: %s=%s beyond +-%.2f' % (c['name'], k, g[k], lim))
            for k in g:
                if k in ADJUST_KEYS and abs(float(g[k])) > (2.0 if k == 'exposure' else 1.0): problems.append('%s: %s out of range' % (c['name'], k))
    files = [ctx.get('scene_html'), ctx.get('shots_js')] + [os.path.join(P, f) for f in Q.get('authored', [])]
    seen = set()
    for f in files:
        if not f or not os.path.exists(f) or f in seen: continue
        seen.add(f); txt = STRIP(open(f, encoding='utf-8', errors='replace').read()); base = os.path.basename(f)
        for m in VFX_CALL_RE.finditer(txt):
            args = call_args(txt, m.end())
            who = ('VFX.' + m.group(1)) if m.group(1) else ('GL.' + m.group(2))
            if FOOTAGE_RE.search(args): problems.append('%s: %s(%s) targets the footage lane' % (base, who, ' '.join(args.split())[:40]))
        for m in CSS_RULE_RE.finditer(txt):
            body = m.group(2)
            if re.search(r'(?<![-\w])(filter|mix-blend-mode|backdrop-filter)\s*:', body) and not re.search(r'filter\s*:\s*none', body):
                if marker_rule(m.group(0)): continue        # v5.3: the marker highlight multiplies inside the lane's highlight layer
                problems.append('%s: CSS #%s has a filter/blend' % (base, m.group(1)))
        for m in re.finditer(r'(clipWrap|clipImg|pageImg)[^;\n]{0,60}style\.(filter|mixBlendMode)\s*=\s*(?!["\']none["\'])', txt):
            if m.group(2) == 'mixBlendMode' and marker_selector(re.split(r'["\']\s*\)', m.group(0))[0]) and re.match(r'''["']multiply["']''', txt[m.end():m.end() + 12]):
                continue                                    # ...querySelector('#clipWrap .hl.mark').style.mixBlendMode = 'multiply'
            problems.append('%s: %s.style.%s set in script' % (base, m.group(1), m.group(2)))
    fg = C.get('grade')
    if isinstance(fg, dict):
        for k in ('product', 'footage', 'clips_lut'):
            if k in fg: problems.append('film.json grade.%s: grading must happen per clip in clips.json (adjust only)' % k)
    if problems: return False, '; '.join(problems)[:360]
    return True, 'no VFX/filters on the footage lane; product grades adjust-only within limits'


def _tool(project, name):
    """A module of tools/ (the project's scaffolded copy, else the plugin's), or None when it is not there."""
    import importlib
    for d in (os.path.join(project, 'tools'), os.path.join(os.path.dirname(HERE), 'tools')):
        if os.path.exists(os.path.join(d, name + '.py')):
            if d not in sys.path: sys.path.insert(0, d)
            try: return importlib.import_module(name)
            except Exception: return None                   # a tool that does not load is a tool that is not there
    return None


SEEN_PEOPLE = ('behind', 'distant', 'identifiable')


def last_review(history, rel):
    """The people status a person last recorded for a path ('none' | 'behind' | 'distant' | 'identifiable'), or None.
    `history` is every record of the ledger in file order. The ledger resets a review when the clip changes, and a new
    grade changes the frames; what the reviewer saw in the picture is the same after a regrade."""
    last = None
    for r in history or ():
        p = r.get('people') if r.get('path') == rel else None
        if isinstance(p, dict) and str(p.get('status') or '').lower() in ('none',) + SEEN_PEOPLE and str(p.get('reviewed_by') or '').strip():
            last = str(p['status']).lower()
    return last


def clip_source(LG, cur, name, src, history=None):
    """What the media ledger says a clip is, read from the record of its extracted frames (broll/<name>/) or, failing
    that, of the file it reads: ('product' | 'people' | 'unreviewed' | 'story' | None, a phrase for the report).
    Only a record written by v5.3 counts: 5.2.6 recorded every video as its own recording. A clip whose review was
    reset because its frames changed is judged by its last review when that found people: a stronger grade must not
    be what frees a clip from the bounds for footage with people."""
    for rel in ('broll/%s/' % name, src):
        rec = cur.get(rel)
        if not rec or rec.get('kind') != 'footage' or rec.get('format') != LG.FORMAT: continue
        kind = (rec.get('source') or {}).get('kind')
        if kind in LG.OWN_FOOTAGE: return 'product', 'the product recording'
        if kind == 'generated': return 'story', 'made for this film'
        if kind == LG.THIRD_PARTY:
            st = LG.people_state(rec)[0]
            if st == 'none': return 'story', 'third-party, nobody in it'
            if st in SEEN_PEOPLE: return 'people', 'third-party, people %s' % st
            was = last_review(history, rel)
            if was in SEEN_PEOPLE: return 'people', 'third-party, people %s at its last review' % was
            return 'unreviewed', 'third-party, people not reviewed'
    return None, 'no v5.3 ledger record'


def broll_grade(ctx):
    P, Q, C = ctx['project'], ctx.get('qa') or {}, ctx.get('cfg') or {}
    clips_path = os.path.join(P, Q.get('clips', 'clips.json'))
    if not os.path.exists(clips_path):
        return True, 'no clips.json - not configured, skipped'
    doc = json.load(open(clips_path, encoding='utf-8'))
    clips = [c for c in (doc if isinstance(doc, list) else []) if isinstance(c, dict) and c.get('name') and c.get('broll') and c.get('grade')]
    if not clips:
        return True, 'no graded b-roll clip - not configured, skipped'
    import grade as GR
    if not hasattr(GR, 'check_bounds'):
        return True, 'tools/grade.py in this project predates v5.3 - copy the new tools/ to judge b-roll grades'
    GR.set_project(P)
    LG, IG = _tool(P, 'ledger'), _tool(P, 'ingest')
    L = LG.Ledger(P, C.get('ledger') or Q.get('ledger') or LG.LEDGER_FILE) if LG is not None and hasattr(LG, 'people_state') else None
    cur = L.current() if L is not None and L.exists() else None
    history = L.records() if cur is not None else []
    problems, warns, counts, unrecorded, transfers = [], [], {}, [], {}
    for c in clips:
        name, g = c['name'], c['grade']
        src = str(c.get('file') or C.get('recording', 'recording.mp4')).replace('\\', '/')
        try:
            a = GR.validate_adjust(g, broll=True)
        except (ValueError, TypeError, OSError) as e:
            problems.append('%s: %s' % (name, str(e)[:170])); continue
        key = L._clip_file(src) if cur is not None and hasattr(L, '_clip_file') else src     # the ledger's own spelling of a clip's source
        kind, phrase = clip_source(LG, cur, name, key, history) if cur is not None else (None, '')
        counts[kind or 'not on record'] = counts.get(kind or 'not on record', 0) + 1
        if kind is None:
            if cur is not None: unrecorded.append(name)
            bad, notes = [], GR.check_bounds(g, 'story')[1]
        elif kind == 'unreviewed':
            bad, notes = GR.check_bounds(g, 'story')
            notes = notes + ['if anybody is in the picture: ' + p for p in GR.check_bounds(g, 'people')[0] if p not in bad]
        else:
            bad, notes = GR.check_bounds(g, kind)
        problems += ['%s (%s): %s' % (name, phrase, p[:230]) if phrase else '%s: %s' % (name, p[:230]) for p in bad]
        warns += ['%s: %s' % (name, n) for n in notes]
        if a.get('look') or a.get('lut'):                   # a look on a source that is not SDR, or was flagged as log
            ap = os.path.join(P, src)
            side = IG.read_sidecar(ap) if IG is not None and hasattr(IG, 'read_sidecar') else None
            if side is not None:
                if os.path.exists(ap) and (side.get('copy') or {}).get('bytes') not in (None, os.path.getsize(ap)):
                    warns.append('%s: %s changed after tools/ingest.py made it' % (name, src))
                if ((side.get('source') or {}).get('probe') or {}).get('log_suspect'):
                    warns.append('%s: the source of %s was flagged as probably log-encoded; a look made for standard footage gives wrong colour on it' % (name, src))
            elif os.path.exists(ap):
                if ap not in transfers:
                    try: transfers[ap] = GR._ffprobe_meta(ap)['transfer']
                    except Exception: transfers[ap] = 'unknown'
                if transfers[ap] in ('smpte2084', 'arib-std-b67'):
                    said = '%s: a %s on %s, an HDR source (%s) with no SDR working copy - python tools/ingest.py normalise %s' % (
                        name, 'look' if a.get('look') else 'table', src, 'PQ' if transfers[ap] == 'smpte2084' else 'HLG', src)
                    (problems if a.get('look') else warns).append(said)     # a table alone is a 5.2.6 grade: said, not failed
    try:
        stale = GR.groups_report(P)['stale']
    except Exception:
        stale = []
    if stale:
        warns.append('extracted before their grade changed: %s - python extract_clips.py %s' % (', '.join(stale), ' '.join(stale)))
    if unrecorded:
        warns.append('no v5.3 ledger record for %s: bounds by source not judged - python tools/ledger.py adopt' % ', '.join(unrecorded[:6]))
    if problems:
        return False, ('; '.join(problems))[:480]
    order = ('people', 'unreviewed', 'story', 'product', 'not on record')
    label = {'people': 'with people', 'unreviewed': 'people not reviewed', 'story': 'story footage', 'product': 'product', 'not on record': 'not on record'}
    d = '%d graded b-roll clip%s within bounds (%s)' % (len(clips), '' if len(clips) == 1 else 's', ', '.join('%d %s' % (counts[k], label[k]) for k in order if counts.get(k)))
    if cur is None:
        d += '; %s: bounds by source not judged' % ('no media ledger' if L is not None or LG is None else 'tools/ledger.py in this project predates v5.3')
    if warns:
        d += '; warn: ' + '; '.join(warns)
    return True, d[:480]


def run(ctx):
    out = []
    for name, fn in zip(GATE_NAMES, (colour_truth, effects_off_footage, broll_grade)):
        try: ok, detail = fn(ctx)
        except Exception as e: ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
        out.append((name, ok, detail))
    return out


# --------------------------------------------------------------------------------------------------------- selftest
def selftest(tmp=None):
    import gc, shutil, tempfile
    import grade as GR
    own = tmp is None                                       # a folder of our own is removed when the run ends
    tmp = tmp or tempfile.mkdtemp(prefix='grade_gate_selftest_'); os.makedirs(tmp, exist_ok=True)
    ok = True
    def check(name, cond, detail=''):
        nonlocal ok; ok = ok and bool(cond); print('  %-34s %s  %s' % (name, 'PASS' if cond else 'FAIL', detail[:110]))
    ui = GR._synthetic_ui(1920, 1080); raw_png = os.path.join(tmp, 'raw.png'); ui.save(raw_png)
    rec = os.path.join(tmp, 'recording.mp4'); good = os.path.join(tmp, 'good.mp4'); bad = os.path.join(tmp, 'bad.mp4')
    enc = lambda src, dst: subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-loop', '1', '-i', src, '-t', '0.7', '-r', '30', '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '17', '-pix_fmt', 'yuv420p', dst], check=True)
    R = lambda **kw: {n: (o, d) for n, o, d in run(dict(base, **kw))}
    enc(raw_png, rec)
    GR.to_image(GR.apply_adjust(GR.to_float(ui), {'blacks': 0.03, 'temperature': -0.05})).save(os.path.join(tmp, 'good.png')); enc(os.path.join(tmp, 'good.png'), good)
    GR.to_image(GR.apply_adjust(GR.to_float(ui), {'temperature': 0.6, 'saturation': 0.5}, broll=True)).save(os.path.join(tmp, 'bad.png')); enc(os.path.join(tmp, 'bad.png'), bad)
    sw = [{'clip': 'ui', 't': 0.5, 'name': 'accent', 'xy': [960, 32]}, {'clip': 'ui', 't': 0.5, 'name': 'red', 'xy': [410, 160]},
          {'clip': 'ui', 't': 0.5, 'name': 'panel', 'xy': [1000, 500], 'hex': '#E8F0FE'}, {'clip': 'ui', 't': 0.5, 'auto': 3}]
    json.dump(sw, open(os.path.join(tmp, 'swatches.json'), 'w'))
    clips = [{'name': 'ui', 'kind': 'still', 't': 0.5, 'crop': [0, 0, 1920, 1080], 'grade': {'blacks': 0.03, 'temperature': -0.05}}]
    json.dump(clips, open(os.path.join(tmp, 'clips.json'), 'w'))
    scene_ok = os.path.join(tmp, 'film.html'); scene_bad = os.path.join(tmp, 'film_bad.html')
    open(scene_ok, 'w').write('<style>#clipWrap{position:absolute;filter:none}</style><script>/* VFX.grain(clipCtx) in a comment is fine */\nVFX.grain(grainCtx, t, {amount:0.12}); VFX.vignette($("#vig"));\n'
                              'GL.chain(glx, titleCanvas, [["vignette", {amount: 0.12}], ["grain", {frame: GL.frameIndex(t)}]]); GL.pass(glx, "copy", card, {zoom: push.z});</script>')
    open(scene_bad, 'w').write('<style>#clipImg{filter:saturate(1.3)}</style><script>VFX.glitch(ctx, $("#clipWrap"), t, 3, 0.3); clipImg.style.mixBlendMode="screen";\n'
                               'GL.pass(glx, "grain", $("#clipImg"), {amount: 0.06}); GL.chain(glx, lane.imageFor("q"), [["vignette", {}]]);</script>')
    base = {'project': tmp, 'qa': {'swatches': 'swatches.json', 'clips': 'clips.json'}, 'cfg': {'recording': 'recording.mp4'}, 'timeline': {}, 'shots_js': None}
    r = R(film=good, scene_html=scene_ok)
    check('good grade passes colour truth', r['ui colour truth'][0], r['ui colour truth'][1])
    check('clean scene passes effects gate', r['effects off footage'][0], r['effects off footage'][1])
    r = R(film=bad, scene_html=scene_bad)
    check('warm+saturated film fails truth', not r['ui colour truth'][0], r['ui colour truth'][1])
    check('filter on footage fails', not r['effects off footage'][0] and 'glitch' in r['effects off footage'][1] and 'CSS' in r['effects off footage'][1], r['effects off footage'][1])
    check('GL.pass / GL.chain on the lane fail', 'GL.pass(' in r['effects off footage'][1] and 'GL.chain(' in r['effects off footage'][1], r['effects off footage'][1])
    json.dump([dict(clips[0], grade={'saturation': 0.3, 'temperature': 0.2})], open(os.path.join(tmp, 'clips.json'), 'w'))
    r = R(film=good, scene_html=scene_ok)
    check('non-adjust grade on product fails', not r['effects off footage'][0] and 'non-adjust' in r['effects off footage'][1] and 'beyond' in r['effects off footage'][1], r['effects off footage'][1])
    os.remove(os.path.join(tmp, 'swatches.json'))
    r = R(film=good, scene_html=scene_ok)
    check('graded clip without swatches fails', not r['ui colour truth'][0], r['ui colour truth'][1])
    json.dump([dict(clips[0], grade=None)], open(os.path.join(tmp, 'clips.json'), 'w'))
    r = R(film=good, scene_html=scene_ok)
    check('ungraded + no swatches passes', r['ui colour truth'][0], r['ui colour truth'][1])
    tl = {'shots': [{'clip': 'ui', 't0': 0.2, 'establish': {'hold': 0.2}}]}
    json.dump([dict(sw[0], t=None)], open(os.path.join(tmp, 'swatches.json'), 'w')); json.dump(clips, open(os.path.join(tmp, 'clips.json'), 'w'))
    r = R(film=good, scene_html=scene_ok, timeline=tl)
    check('t resolved from timeline shots', r['ui colour truth'][0], r['ui colour truth'][1])
    fx, fy = map_to_film({'kind': 'still', 'crop': [480, 150, 1400, 900]}, 480 + 700, 150 + 450)
    check('map: cropped still -> film px', abs(fx - 960.0) < 1e-6 and abs(fy - 450 * 1920 / 1400) < 1e-6, '(%.1f, %.1f)' % (fx, fy))
    # ---- v5.3. A project with none of the new keys: the two old rows as they were, the new row with nothing to judge
    T = lambda *a: os.path.join(tmp, *a)
    J = lambda p, doc: json.dump(doc, open(p, 'w', encoding='utf-8'))
    r = R(film=good, scene_html=scene_ok, timeline=tl)
    check('5.2.6 project: three rows, broll grade skipped', len(r) == 3 and r['ui colour truth'][0] and r['effects off footage'][0] and r['broll grade'][0] and 'skipped' in r['broll grade'][1], r['broll grade'][1])
    J(T('clips.json'), clips + [{'name': 'city', 'kind': 'seq', 'file': 'recording.mp4', 't0': 0, 't1': 0.5, 'crop': [0, 0, 1920, 1080], 'broll': True, 'grade': {'saturation': 0.3, 'contrast': 0.1}}])
    b = R(film=good, scene_html=scene_ok, timeline=tl)
    check('5.2.6 project with a graded b-roll clip: passes, no warning', all(v[0] for v in b.values()) and 'warn' not in b['broll grade'][1] and 'no media ledger' in b['broll grade'][1], b['broll grade'][1])
    J(T('clips.json'), clips)
    # the marker highlight of lib/footage.js
    def scene(css='', js=''):
        open(T('mark.html'), 'w').write('<style>#clipWrap{position:absolute}%s</style><script>%s</script>' % (css, js)); return T('mark.html')
    eff = lambda css='', js='': R(film=good, scene_html=scene(css, js), timeline=tl)['effects off footage']
    e = eff('#clipWrap .hl.mark{mix-blend-mode:multiply} #pageDoc .hl.mark.tone-accent, #pageView .mark.hl{background:#FFE08A;mix-blend-mode:multiply}',
            "document.querySelector('#clipWrap .hl.mark').style.mixBlendMode = 'multiply';")
    check('the marker highlight may multiply', e[0], e[1])
    still_bad = {'another blend on the marker': ('#clipWrap .hl.mark{mix-blend-mode:screen}', ''), 'a filter on the marker': ('#clipWrap .hl.mark{mix-blend-mode:multiply;filter:blur(1px)}', ''),
                 'the picture in the same rule': ('#clipImg, #clipWrap .hl.mark{mix-blend-mode:multiply}', ''), 'multiply on the picture': ('#clipImg{mix-blend-mode:multiply}', ''),
                 'a box highlight that blends': ('#clipWrap .hl.box{mix-blend-mode:multiply}', ''), 'a blend set on the picture in script': ('', 'clipImg.style.mixBlendMode="multiply";'),
                 'another blend set on the marker in script': ('', "document.querySelector('#clipWrap .hl.mark').style.mixBlendMode = 'screen';"),
                 'the picture named beside the marker in script': ('', "document.querySelectorAll('#clipImg, #clipWrap .hl.mark').forEach(e => e.style.mixBlendMode = 'multiply');"),
                 'the marker classes written onto the picture': ('#clipImg.hl.mark{mix-blend-mode:multiply}', ''),
                 'the marker classes on the picture, set in script': ('', "document.querySelector('#clipImg.hl.mark').style.mixBlendMode = 'multiply';")}
    passed = [k for k, v in still_bad.items() if eff(*v)[0]]
    check('every other blend or filter on the lane fails', not passed, 'wrongly passed: %s' % passed if passed else '%d rules that must fail do' % len(still_bad))
    # the incoming layer of a dissolve (lib/footage.js draws it in #clipWrapIn, #clipImgIn, #pageViewIn ...) is footage too
    in_bad = {'a filter on the incoming layer': ('#clipWrapIn{filter:blur(2px)}', ''), 'a blend on the incoming picture': ('#clipImgIn{mix-blend-mode:screen}', ''),
              'a filter on the incoming page': ('#pageViewIn{filter:saturate(1.2)}', ''), 'the marker classes written onto the incoming picture': ('#clipImgIn.hl.mark{mix-blend-mode:multiply}', '')}
    passed = [k for k, v in in_bad.items() if eff(*v)[0]]
    e = eff('#clipWrapIn{position:absolute;filter:none} #clipWrapIn .hl.mark{mix-blend-mode:multiply}')
    check('the incoming layer of a dissolve is judged like the lane', not passed and e[0] and '#clipWrapIn' in eff(*in_bad['a filter on the incoming layer'])[1],
          'wrongly passed: %s' % passed if passed else e[1] if not e[0] else '%d rules on the In ids fail; the marker inside the incoming layer may multiply' % len(in_bad))
    # the colour helper is taken from tools/, also when another script has put a folder with a module of that name in front
    tools_dir = os.path.join(os.path.dirname(HERE), 'tools')
    if not os.path.exists(os.path.join(tools_dir, 'colour.py')):
        check('colour helper: tools/colour.py not found, fixture skipped', True)
    else:
        decoy = os.path.join(tmp, 'decoy'); os.makedirs(decoy, exist_ok=True)
        open(os.path.join(decoy, 'colour.py'), 'w').write('POLICY_ID = "not the helper"\n')
        kept = sys.modules.pop('colour', None)
        sys.path.insert(0, decoy)
        try:
            film_readings(good, 0.5)
            took = getattr(sys.modules.get('colour'), '__file__', None) or ''
        finally:
            sys.path.remove(decoy); sys.modules.pop('colour', None); _HD.pop(good, None)
            if kept is not None: sys.modules['colour'] = kept
        check('colour helper comes from tools/, not from a folder in front of it', os.path.dirname(os.path.abspath(took)) == tools_dir, took)
    # the HD reading: a saturated green as a player that ignores the tags shows it. On a film from before the colour policy (no
    # take on record carries one) that finding is a warning and the film keeps its verdict; once a take records the policy it fails
    try:
        _tools = os.path.join(os.path.dirname(HERE), 'tools')
        if sys.path[:1] != [_tools]: sys.path.insert(0, _tools)
        import colour as _COL
        policy_id = _COL.POLICY_ID if os.path.exists(os.path.join(HERE, 'colour_gate.py')) else None
    except (ImportError, AttributeError):
        policy_id = None
    if policy_id is None:
        check('HD reading: tools/colour.py or gates/colour_gate.py not found, fixture skipped', True)
    else:
        gi = ui.copy(); gi.paste((0, 255, 0), (800, 400, 1000, 600)); gi.save(T('green.png'))
        enc(T('green.png'), T('recording_green.mp4')); enc(T('green.png'), T('green.mp4'))
        J(T('clips.json'), [dict(clips[0], grade=None)]); J(T('swatches.json'), [{'clip': 'ui', 't': 0.5, 'name': 'green', 'xy': [900, 500]}])
        hd = lambda: R(film=T('green.mp4'), scene_html=scene_ok, cfg={'recording': 'recording_green.mp4'})['ui colour truth']
        h0 = hd()
        check('HD reading on a film from before the policy: a warning', h0[0] and 'warn: 1 swatch(es) shift in a player that ignores the tags' in h0[1] and 'green read as HD' in h0[1]
              and h0[1].endswith('rendered before the v5.3 colour policy - rebuild once to correct the tags'), h0[1][-150:])
        os.makedirs(T('out'), exist_ok=True)
        with open(T('out', 'takes.jsonl'), 'w', encoding='utf-8') as fh:
            fh.write(json.dumps({'take': 1, 'film': 'green.mp4', 'colour': {'policy': policy_id, 'threads': 4}}) + '\n')
        h1 = hd()
        check('HD reading on a film rendered under the policy: fails', not h1[0] and 'green read as HD' in h1[1], h1[1])
        os.remove(T('out', 'takes.jsonl'))
        json.dump([dict(sw[0], t=None)], open(T('swatches.json'), 'w')); J(T('clips.json'), clips)
    # a product clip in a grade group
    J(T('grade_groups.json'), {'console': {'blacks': 0.03, 'temperature': -0.05}, 'quay-cam': {'look': 'dawn-warm', 'strength': 0.5}})
    J(T('clips.json'), [dict(clips[0], grade={'group': 'console'}), 'a note in the list is not a clip'])
    r = R(film=good, scene_html=scene_ok, timeline=tl)
    check('a product clip may join a corrective group', r['effects off footage'][0] and r['ui colour truth'][0], r['effects off footage'][1])
    J(T('clips.json'), [dict(clips[0], grade={'group': 'quay-cam'})])
    e1 = R(film=good, scene_html=scene_ok, timeline=tl)['effects off footage']
    J(T('clips.json'), [dict(clips[0], grade={'group': 'nowhere'})])
    e2 = R(film=good, scene_html=scene_ok, timeline=tl)['effects off footage']
    check('a product clip in a look group, or an unknown group, fails', not e1[0] and 'never joins a look group' in e1[1] and not e2[0] and 'not defined' in e2[1], e1[1])
    # broll grade: the source type comes from the clip's own ledger record
    LG, IG = _tool(tmp, 'ledger'), _tool(tmp, 'ingest')
    if LG is None or not hasattr(LG, 'people_state'):
        check('broll grade: tools/ledger.py of v5.3 not found, ledger fixtures skipped', True)
    else:
        from PIL import Image as _Im
        for d in ('footage', 'plates', 'broll/harbour', 'broll/quay', 'broll/crowd', 'broll/world', 'broll/ui', 'broll/ui2'):
            os.makedirs(T(d), exist_ok=True)
        for f in ('footage/reel.mp4', 'footage/quay.mp4', 'footage/crowd.mp4', 'plates/world.mp4'):
            shutil.copy(rec, T(f))
        for k, d in enumerate(('harbour', 'quay', 'crowd', 'world', 'ui', 'ui2')):
            _Im.new('RGB', (64, 36), (40 + 20 * k, 60, 80)).save(T('broll', d, 'f_001.jpg'))
        seq = lambda name, src, grade: {'name': name, 'kind': 'seq', 'file': src, 't0': 0, 't1': 0.5, 'crop': [0, 0, 1920, 1080], 'broll': True, 'grade': grade}
        def project(**grades):
            g = dict({'harbour': {'look': 'control-room', 'strength': 0.5}, 'quay': {'group': 'quay-cam'}, 'crowd': {'exposure': 0.1}, 'world': {'look': 'night-exterior', 'strength': 0.6}}, **grades)
            J(T('clips.json'), [clips[0], seq('harbour', 'footage/reel.mp4', g['harbour']), seq('quay', 'footage/quay.mp4', g['quay']), seq('crowd', 'footage/crowd.mp4', g['crowd']),
                                seq('world', 'plates/world.mp4', g['world'])] + ([dict(seq('ui2', 'recording.mp4', g['ui2']), kind='still')] if 'ui2' in g else []))
            return R(film=good, scene_html=scene_ok, timeline=tl)['broll grade']
        project(ui2={'look': 'neutral-day'})
        L = LG.Ledger(tmp)
        L.adopt(by='selftest', verbose=False)
        L.record_people('broll/harbour/', 'behind', by='A. Reviewer'); L.record_people('broll/quay/', 'none', by='A. Reviewer')
        L.add('broll/world', kind='footage', source={'kind': 'generated'}, licence={'name': 'Rendered for this film', 'url': '', 'attribution': '', 'commercial_ok': True}, force=True)
        b = project()
        check('broll grade: four clips inside their bounds', b[0] and '1 with people' in b[1] and '1 people not reviewed' in b[1] and '2 story footage' in b[1] and 'warn' not in b[1], b[1])
        b1, b2, b3 = project(harbour={'look': 'control-room', 'strength': 0.7}), project(harbour={'exposure': 0.2}), project(harbour={'saturation': 0.04, 'vibrance': 0.2})
        check('people in the clip: a look over 0.6, +0.2 EV, vibrance fail', not b1[0] and 'harbour (third-party, people behind)' in b1[1] and '0.6' in b1[1] and not b2[0] and '0.15' in b2[1] and not b3[0] and 'corrective' in b3[1], b1[1])
        b1, b2 = project(quay={'look': 'dawn-warm', 'strength': 0.7}), project(quay={'look': 'dawn-warm', 'strength': 0.2})
        check('nobody in the clip: a look to the top of its band', b1[0] and 'warn' not in b1[1] and b2[0] and 'warn: quay: look dawn-warm at 0.20 is under its band' in b2[1], b2[1])
        b1 = project(crowd={'look': 'dawn-warm', 'strength': 0.7})
        check('people not reviewed: the people bounds as a warning', b1[0] and 'warn: crowd: if anybody is in the picture: look dawn-warm at 0.70 is over 0.6' in b1[1], b1[1])
        _Im.new('RGB', (64, 36), (90, 30, 30)).save(T('broll', 'harbour', 'f_001.jpg'))      # new frames (a regrade), then the ledger is refreshed: the review is reset
        L.adopt(by='selftest', verbose=False)
        b1, b2 = project(harbour={'look': 'control-room', 'strength': 0.7}), project()
        check('a review reset by new frames keeps the people bounds', LG.people_state(L.get('broll/harbour/'))[0] == 'unreviewed' and not b1[0]
              and 'harbour (third-party, people behind at its last review)' in b1[1] and b2[0] and '1 with people' in b2[1], b1[1])
        b1, b2 = project(ui2={'look': 'neutral-day'}), project(ui2={'blacks': 0.02})
        check('a product recording marked b-roll is not recoloured', not b1[0] and 'ui2 (the product recording)' in b1[1] and 'never recoloured' in b1[1] and b2[0] and '1 product' in b2[1], b1[1])
        b1, b2, b3 = project(quay={'group': 'nowhere'}), project(quay={'look': 'no-such-look'}), project(world={'look': 'night-exterior', 'strength': 0.9})
        check('an unknown group, an unknown look, a look over its band fail', not b1[0] and 'not defined' in b1[1] and not b2[0] and 'not on file' in b2[1] and not b3[0] and 'band' in b3[1], b2[1])
        GR.stamp_keys(tmp)
        J(T('grade_groups.json'), {'console': {'blacks': 0.03, 'temperature': -0.05}, 'quay-cam': {'look': 'dawn-warm', 'strength': 0.6}})
        b1 = project()
        J(T('grade_groups.json'), {'console': {'blacks': 0.03, 'temperature': -0.05}, 'quay-cam': {'look': 'dawn-warm', 'strength': 0.5}})
        check('a group edited after extraction is a warning', b1[0] and 'warn: extracted before their grade changed: quay - python extract_clips.py quay' in b1[1] and 'changed' not in project()[1], b1[1])
        os.rename(T('media.jsonl'), T('media.jsonl.off'))
        b1, b2 = project(harbour={'look': 'control-room', 'strength': 0.7}), project(quay={'group': 'nowhere'})
        check('no media ledger: bounds by source not judged, the rest is', b1[0] and 'no media ledger: bounds by source not judged' in b1[1] and not b2[0], b1[1])
        old = [json.loads(l) for l in open(T('media.jsonl.off'), encoding='utf-8') if l.strip()]
        open(T('media.jsonl'), 'w', encoding='utf-8').write(''.join(json.dumps({k: v for k, v in x.items() if k not in ('format', 'people', 'vetting', 'conditions')}) + '\n' for x in old))
        b1 = project(harbour={'look': 'control-room', 'strength': 0.7})
        check('a ledger written before v5.3: not judged, said with a warning', b1[0] and 'warn:' in b1[1] and 'no v5.3 ledger record for harbour, quay, crowd, world' in b1[1], b1[1][-150:])
        os.remove(T('media.jsonl')); os.rename(T('media.jsonl.off'), T('media.jsonl'))
        # a look on an HDR source needs the working copy tools/ingest.py makes
        ramp = (np.round(64 + 876 * np.linspace(0, 1, 320)[None, :].repeat(180, axis=0)).astype('<u2').tobytes() + np.full((90, 160), 512, '<u2').tobytes() * 2) * 12
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p10le', '-s', '320x180', '-r', '30', '-i', '-', '-vf',
                        'setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv', '-c:v', 'ffv1', '-pix_fmt', 'yuv420p10le', T('footage', 'night.mkv')], input=ramp, check=True)
        os.makedirs(T('broll', 'night'), exist_ok=True); _Im.new('RGB', (64, 36), (20, 20, 30)).save(T('broll', 'night', 'f_001.jpg'))
        def night(src):
            J(T('clips.json'), [clips[0], seq('night', src, {'look': 'night-exterior'})])
            return R(film=good, scene_html=scene_ok, timeline=tl)['broll grade']
        b1 = night('footage/night.mkv')
        GR.bake_cube({'saturation': 0.1}, T('small.cube'), size=5)
        J(T('clips.json'), [clips[0], seq('night', 'footage/night.mkv', {'lut': T('small.cube'), 'lut_intensity': 0.5})])
        b2 = R(film=good, scene_html=scene_ok, timeline=tl)['broll grade']
        check('a look on an HLG source with no working copy fails', not b1[0] and 'a look on footage/night.mkv, an HDR source (HLG) with no SDR working copy' in b1[1]
              and 'ingest.py normalise footage/night.mkv' in b1[1] and b2[0] and 'warn' in b2[1] and 'a table on footage/night.mkv' in b2[1], b1[1])
        if IG is None or not hasattr(IG, 'normalise'):
            check('tools/ingest.py not found: the working-copy fixture is skipped', True)
        else:
            IG.normalise(T('footage', 'night.mkv'), T('footage', 'work', 'night.mp4'), project=tmp, size=(320, 180), ledger=False)
            b1 = night('footage/work/night.mp4')
            side = json.load(open(IG.sidecar_path(T('footage', 'work', 'night.mp4')), encoding='utf-8'))
            side['source']['probe']['log_suspect'] = True; J(IG.sidecar_path(T('footage', 'work', 'night.mp4')), side)
            b2 = night('footage/work/night.mp4')
            check('the working copy passes; a source flagged as log is a warning', b1[0] and 'log-encoded' not in b1[1] and 'HDR' not in b1[1] and b2[0] and 'probably log-encoded' in b2[1], b2[1])
    GR.set_project(None)
    if own:
        gc.collect(); shutil.rmtree(tmp, ignore_errors=True)
    print('\n%s  (%s)' % ('SELFTEST PASS' if ok else 'SELFTEST FAIL', 'temporary folder removed' if own else tmp))
    return ok


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--selftest' in sys.argv:
        a = [x for x in sys.argv[1:] if x != '--selftest']
        sys.exit(0 if selftest(a[0] if a else None) else 1)
    print(__doc__)
