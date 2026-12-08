# -*- coding: utf-8 -*-
"""continuity_gate.py - does the look hold from one story shot to the next?  (qa_film.py plug-in, v5.3)

A film that mixes third-party clips and rendered plates is graded by eye, one shot at a time, on a laptop screen. This
row measures what the eye compares at a cut: brightness, contrast, saturation and warmth of each story shot against
the story shot before it and against the first story shot of its act.

  look continuity   A WARNING ONLY: the row does not fail on what it measures. Statistics do not see what a picture
                    shows, and a night shot after a day shot differs on purpose. It fails when the film is missing or
                    when its own qa.json block cannot be read (a region, a tolerance, an act or a break that is not
                    what is described below).
                    Story shots: every shot of out/timeline.json whose clip is marked "broll": true in clips.json
                    (camera footage and rendered plates on the footage lane), plus the windows listed in qa.json
                    continuity.also (story beats the scene draws itself, such as a 3D world). Product shots and cards
                    are not measured. A shot with no end of its own ends where the next shot of any kind starts.
                    Each story shot is read at 2 frames a second, 160 px wide, leaving out its first and last 0.25 s
                    and every seam window of out/timeline.json (`seams`, `glSeams`): inside a dissolve the picture is
                    a mix of two shots. At most 24 frames are read, the first 12 s of a longer shot.
                      luma        mean luma (levels)
                      contrast    deviation of luma inside the frame (levels)
                      saturation  mean chroma, largest minus smallest channel (levels)
                      warmth      mean red minus mean blue (levels)
                      mono        share of pixels with a chroma under 8 levels
                    A comparison is outside tolerance when
                      luma        the ratio is off by more than 15 % and the two differ by 6 levels or more
                      contrast    the ratio is off by more than 25 % and the two differ by 4 levels or more
                      saturation  the ratio is off by more than 25 % and the two differ by 4 levels or more; not judged
                                  when either shot is near-monochrome (mono over 0.9)
                      warmth      the two differ by more than 12 levels
                    Acts start at the times in continuity.acts (default: one act); the first story shot of an act is
                    its reference. A cut can be declared: the shot that starts at a time in continuity.breaks is not
                    compared with the shot before it, and is the reference of the shots after it.
                    The detail names the worst cut and the correction, in the adjust terms of tools/grade.py, that
                    brings the later shot onto the earlier one:
                      exposure = log2(luma A / luma B)   saturation = chroma A / chroma B - 1
                      temperature = (warmth A - warmth B) / 40.8        (temperature 1.0 moves R - B by 40.8 levels)
                    Written under out/qa/continuity/: continuity.json (every shot and every comparison) and
                    pair_NN.jpg (the two shots of each of the three worst cuts, side by side).

qa.json:
    "continuity": {"also": [{"id": "harbour3d", "t0": 12.0, "t1": 18.5}],     story beats that are not footage shots
                   "acts": [0, 42.0], "breaks": [[42.0, "night falls"]],
                   "tolerance": {"luma": 0.15, "contrast": 0.25, "saturation": 0.25, "warmth": 12},
                   "region": [0, 0, 1, 0.82]}        the part of the frame that is measured, as fractions x, y, w, h
    "continuity": false                              switches the row off
The default region is the whole frame, or its top 82 % when captions are burned in (film.json captions.config with
burn not false): the caption lane is the narration, not the picture.
No story shot: 'not configured - skipped'. A project written before v5.3 that marks a clip "broll" is measured and can
only gain a warning.

    python gates/continuity_gate.py --selftest               synthetic films in a temporary folder
    python gates/continuity_gate.py <project> [film.mp4]     run the row on a project
    exit 0 pass (also with a warning), 1 the film could not be read, 2 usage
"""
import json, math, os, subprocess, sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['look continuity']
TOLERANCE = {'luma': 0.15, 'contrast': 0.25, 'saturation': 0.25, 'warmth': 12.0}
FLOOR = {'luma': 6.0, 'contrast': 4.0, 'saturation': 4.0}        # levels two shots must differ by before a ratio counts
SAMPLE_FPS, SAMPLE_W, SAMPLE_H, MAX_FRAMES, EDGE = 2.0, 160, 90, 24, 0.25
SEAM_GUARD, GRID_RATE = 0.04, 30                                 # seconds kept clear of a seam window; the rate the chosen frames are handed over at
MONO_CHROMA, MONO_SHARE = 8.0, 0.9
WARMTH_PER_TEMPERATURE = 40.8                                    # tools/grade.py: temperature T adds 0.08 T to R and takes 0.08 T from B
CAPTION_REGION = [0.0, 0.0, 1.0, 0.82]
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def story_shots(ctx):
    """[{'id', 't0', 't1', 'from': 'clip' | 'declared'}] in film order: footage shots whose clip is marked "broll", and the
    windows of qa.json continuity.also."""
    project, qa = ctx.get('project') or '.', ctx.get('qa') or {}
    cfg = qa.get('continuity') if isinstance(qa.get('continuity'), dict) else {}
    broll = set()
    cj = os.path.join(project, qa.get('clips', 'clips.json'))
    if os.path.exists(cj):
        try:
            with open(cj, encoding='utf-8') as fh:
                doc = json.load(fh)
            broll = {c['name'] for c in (doc if isinstance(doc, list) else []) if isinstance(c, dict) and c.get('name') and c.get('broll')}
        except ValueError:
            broll = set()
    out = []
    tl = ctx.get('timeline') or {}
    end = ctx.get('dur') or tl.get('total')                 # a last shot with no t1 of its own runs to the end of the film
    starts = sorted(float(s['t0']) for s in tl.get('shots', []) or [] if isinstance(s, dict) and isinstance(s.get('t0'), (int, float)))
    for s in tl.get('shots', []) or []:
        if not isinstance(s, dict) or s.get('clip') not in broll or not isinstance(s.get('t0'), (int, float)):
            continue
        # a shot with no t1 is on screen until the next shot of any kind starts (lib/footage.js shows the later shot)
        t1 = s.get('t1') if isinstance(s.get('t1'), (int, float)) else next((x for x in starts if x > s['t0'] + 1e-6), end)
        if isinstance(t1, (int, float)) and t1 > s['t0']:
            out.append({'id': str(s['clip']), 't0': float(s['t0']), 't1': float(t1), 'from': 'clip'})
    for w in cfg.get('also') or []:
        if isinstance(w, dict) and isinstance(w.get('t0'), (int, float)) and isinstance(w.get('t1'), (int, float)) and w['t1'] > w['t0']:
            out.append({'id': str(w.get('id') or 'beat'), 't0': float(w['t0']), 't1': float(w['t1']), 'from': 'declared'})
    return sorted(out, key=lambda s: s['t0'])


def seam_windows(timeline):
    """[(t0, t1)], sorted: the stretches of the film in which a seam owns the picture, so that it shows a mix of two
    shots. From out/timeline.json: the ledger rows (`seams`: t0, t1) and the shader seams (`glSeams`: at, dur, the
    window split around the cut)."""
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    out = []
    for w in (timeline or {}).get('seams') or []:
        if isinstance(w, dict) and num(w.get('t0')) and num(w.get('t1')) and w['t1'] > w['t0']:
            out.append((float(w['t0']), float(w['t1'])))
    for g in (timeline or {}).get('glSeams') or []:
        if isinstance(g, dict) and num(g.get('at')) and num(g.get('dur')) and g['dur'] > 0:
            out.append((g['at'] - g['dur'] / 2.0, g['at'] + g['dur'] / 2.0))
    return sorted(out)


def sample_times(t0, t1, seams=()):
    """The film times at which one shot is measured: 2 a second from t0 + 0.25 to t1 - 0.25, at most 24 (the first 12 s
    of a longer shot), none of them inside a seam window. A shot too short for that is measured once, in the middle of
    what is left of it."""
    inside = lambda t: any(w0 - 1e-6 <= t <= w1 + 1e-6 for w0, w1 in seams)
    a, b = t0 + EDGE, t1 - EDGE
    for w0, w1 in seams:                                    # a seam that still owns the start of the shot
        if w0 - 1e-6 <= a <= w1 + 1e-6:
            a = w1 + SEAM_GUARD
    for w0, w1 in reversed(list(seams)):                    # and one that already owns its end
        if w0 - 1e-6 <= b <= w1 + 1e-6:
            b = w0 - SEAM_GUARD
    if b - a < 1.0 / SAMPLE_FPS:
        return [(a + b) / 2.0 if b >= a else (t0 + t1) / 2.0]
    n = min(MAX_FRAMES, int((b - a) * SAMPLE_FPS + 1e-6) + 1)
    ts = [a + k / SAMPLE_FPS for k in range(n)]
    return [t for t in ts if not inside(t)] or [ts[len(ts) // 2]]


def read_frames(film, times):
    """The frames of a film at the given times (ascending, on one 0.5 s grid; sample_times() makes them), 160x90 RGB ->
    float32 (n, 90, 160, 3) in levels. One ffmpeg pass: the first frame at or after times[0], then the first frame half
    a second after each one taken. (The `fps` filter is not used for this: it hands out the frame a quarter of a second
    after each time, which puts the last sample of a shot on the frames before its cut.)"""
    first = times[0]
    n = int(round((times[-1] - first) * SAMPLE_FPS)) + 1
    vf = "select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,%.3f)',setpts=N/%d/TB,scale=%d:%d:flags=area" % (1.0 / SAMPLE_FPS - 0.004, GRID_RATE, SAMPLE_W, SAMPLE_H)
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % first, '-i', film, '-vf', vf, '-r', str(GRID_RATE), '-frames:v', str(n), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    r = subprocess.run(cmd, capture_output=True)
    k = len(r.stdout) // (SAMPLE_W * SAMPLE_H * 3)
    want = [i for i in (int(round((t - first) * SAMPLE_FPS)) for t in times) if i < k]
    if not want:
        raise RuntimeError('no frame at %.2f s (%s)' % (first, (r.stderr or b'').decode('utf-8', 'replace').strip()[-100:]))
    grid = np.frombuffer(r.stdout[:k * SAMPLE_W * SAMPLE_H * 3], np.uint8).reshape(k, SAMPLE_H, SAMPLE_W, 3)
    return grid[want].astype(np.float32)


def stats(frames, region=None):
    """{'luma', 'contrast', 'saturation', 'warmth', 'mono', 'frames'} of a shot (levels; mono is a share)."""
    f = frames
    if region:
        x, y, w, h = region
        x0, y0 = int(round(x * SAMPLE_W)), int(round(y * SAMPLE_H))
        f = f[:, y0:max(y0 + 1, int(round((y + h) * SAMPLE_H))), x0:max(x0 + 1, int(round((x + w) * SAMPLE_W)))]
    Y = f @ LUMA
    ch = f.max(axis=-1) - f.min(axis=-1)
    per = Y.reshape(len(f), -1)
    return {'luma': round(float(per.mean()), 2), 'contrast': round(float(per.std(axis=1).mean()), 2), 'saturation': round(float(ch.mean()), 2),
            'warmth': round(float((f[..., 0] - f[..., 2]).mean()), 2), 'mono': round(float((ch < MONO_CHROMA).mean()), 3), 'frames': int(len(f))}


def compare(a, b, tol=None):
    """Shot b against shot a (the earlier one, or the reference). -> {'luma', 'contrast', 'saturation' (ratios b / a; saturation
    None when it is not judged), 'warmth' (b - a, levels), 'out': [what is outside tolerance], 'score' (largest excess as a
    multiple of its tolerance), 'fix': the adjust terms that bring b onto a}."""
    tol = dict(TOLERANCE, **(tol or {}))
    ratio = lambda k: (b[k] / a[k]) if a[k] > 1e-6 else (1.0 if b[k] <= 1e-6 else float('inf'))
    c = {'luma': round(ratio('luma'), 3), 'contrast': round(ratio('contrast'), 3), 'saturation': None, 'warmth': round(b['warmth'] - a['warmth'], 2), 'out': [], 'score': 0.0}
    judged = ['luma', 'contrast']
    if a['mono'] <= MONO_SHARE and b['mono'] <= MONO_SHARE:
        c['saturation'] = round(ratio('saturation'), 3); judged.append('saturation')
    for k in judged:
        if abs(b[k] - a[k]) >= FLOOR[k] and abs(c[k] - 1.0) > tol[k]:
            c['out'].append(k)
        if abs(b[k] - a[k]) >= FLOOR[k]:
            c['score'] = max(c['score'], abs(c[k] - 1.0) / tol[k] if math.isfinite(c[k]) else 99.0)
    if abs(c['warmth']) > tol['warmth']:
        c['out'].append('warmth')
    c['score'] = round(max(c['score'], abs(c['warmth']) / tol['warmth']), 3)
    fix = {}
    if 'luma' in c['out'] and b['luma'] > 1e-6 and a['luma'] > 1e-6:
        fix['exposure'] = round(math.log2(a['luma'] / b['luma']), 2)
    if 'saturation' in c['out'] and b['saturation'] > 1e-6:
        fix['saturation'] = round(a['saturation'] / b['saturation'] - 1.0, 2)
    if 'warmth' in c['out']:
        fix['temperature'] = round((a['warmth'] - b['warmth']) / WARMTH_PER_TEMPERATURE, 2)
    c['fix'] = fix
    return c


def plan(shots, acts=None, breaks=None):
    """Which shot each story shot is compared with: [(index, 'previous' | 'reference', index of the other shot)]."""
    acts = sorted(float(t) for t in (acts or [0.0]))
    brk = [float(b[0] if isinstance(b, (list, tuple)) else b) for b in (breaks or [])]
    is_break = lambda s: any(abs(s['t0'] - t) <= 0.1 for t in brk)
    act_of = lambda s: max([i for i, t in enumerate(acts) if s['t0'] >= t - 0.1] or [0])
    pairs, ref, ref_act = [], None, None
    for i, s in enumerate(shots):
        if i == 0 or is_break(s) or act_of(s) != ref_act:
            new_ref = True
        else:
            new_ref = False
        if i > 0 and not is_break(s):
            pairs.append((i, 'previous', i - 1))
        if new_ref:
            ref, ref_act = i, act_of(s)
        elif ref is not None and ref != i - 1:
            pairs.append((i, 'reference', ref))
    return pairs


def _pair_image(film, a, b, path, text):
    from io import BytesIO
    from PIL import Image, ImageDraw
    ims = []
    for s in (a, b):
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % ((s['t0'] + s['t1']) / 2.0), '-i', film, '-frames:v', '1', '-vf', 'scale=480:270',
                            '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
        ims.append(Image.open(BytesIO(r.stdout)).convert('RGB') if r.stdout else Image.new('RGB', (480, 270), (40, 40, 40)))
    sheet = Image.new('RGB', (480 * 2 + 12 * 3, 270 + 12 * 2 + 44), (24, 24, 24))
    d = ImageDraw.Draw(sheet)
    for i, (s, im) in enumerate(zip((a, b), ims)):
        x = 12 + i * 492
        d.text((x, 10), '%s  %.2f-%.2f s' % (s['id'], s['t0'], s['t1']), fill=(235, 235, 235))
        sheet.paste(im, (x, 32))
    d.text((12, 32 + 270 + 8), text[:150], fill=(200, 205, 212))
    sheet.save(path, quality=90)


def _phrase(c):
    parts = []
    for k in c['out']:
        parts.append('%s x%.2f' % (k, c[k]) if k != 'warmth' else 'warmth %+.0f levels' % c['warmth'])
    return ', '.join(parts)


def _fix_phrase(fix):
    return ', '.join('%s %+.2f' % (k, fix[k]) for k in ('exposure', 'saturation', 'temperature') if k in fix)


def look_continuity(ctx):
    qa, cfg_film = ctx.get('qa') or {}, ctx.get('cfg') or {}
    if qa.get('continuity') is False:
        return True, 'switched off (qa.json "continuity": false)'
    cfg = qa.get('continuity') if isinstance(qa.get('continuity'), dict) else {}
    shots = story_shots(ctx)
    if not shots:
        return True, 'no story shot (no shot of a clip marked "broll", no continuity.also) - not configured, skipped'
    film = ctx.get('film')
    if not film or not os.path.exists(film):
        return False, 'film not found: %s' % film
    caps = cfg_film.get('captions') or {}
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    region = cfg.get('region') or (CAPTION_REGION if caps.get('config') and caps.get('burn') is not False else None)
    if region is not None and not (isinstance(region, (list, tuple)) and len(region) == 4 and all(num(v) for v in region)
                                   and region[0] >= 0 and region[1] >= 0 and region[2] > 0 and region[3] > 0 and region[0] + region[2] <= 1.0001 and region[1] + region[3] <= 1.0001):
        return False, 'qa.json continuity.region must be [x, y, w, h] as fractions of the frame, inside it (got %s)' % json.dumps(region)[:60]
    given = cfg.get('tolerance') if isinstance(cfg.get('tolerance'), dict) else {}
    wrong = [k for k, v in given.items() if k in TOLERANCE and not (num(v) and v > 0)]
    if wrong:
        return False, 'qa.json continuity.tolerance: %s must be a number above 0' % ', '.join(wrong)
    tol = dict(TOLERANCE, **{k: float(v) for k, v in given.items() if k in TOLERANCE})
    for key, what in (('acts', 'times in seconds'), ('breaks', '[seconds, "reason"] pairs')):
        v = cfg.get(key)
        if v is not None and not (isinstance(v, list) and all(num(x) or (key == 'breaks' and isinstance(x, (list, tuple)) and len(x) > 0 and num(x[0])) for x in v)):
            return False, 'qa.json continuity.%s must be a list of %s' % (key, what)
    seams = seam_windows(ctx.get('timeline'))
    unread = []
    for s in shots:
        try:
            times = sample_times(s['t0'], s['t1'], seams)
            s['sampled'] = [round(t, 3) for t in times]
            s['stats'] = stats(read_frames(film, times), region)
        except RuntimeError as e:
            s['stats'] = None; unread.append('%s at %.2f s (%s)' % (s['id'], s['t0'], str(e)[:60]))
    rows = []
    for i, kind, j in plan(shots, cfg.get('acts'), cfg.get('breaks')):
        a, b = shots[j], shots[i]
        if a['stats'] is None or b['stats'] is None:
            continue
        c = compare(a['stats'], b['stats'], tol)
        rows.append(dict(c, against=kind, a=j, b=i, at=b['t0']))
    bad = sorted([r for r in rows if r['out']], key=lambda r: -r['score'])
    out_dir = os.path.join(ctx.get('project') or '.', 'out', 'qa', 'continuity')
    try:
        os.makedirs(out_dir, exist_ok=True)
        for f in os.listdir(out_dir):
            if f.startswith('pair_') and f.endswith('.jpg'):
                os.remove(os.path.join(out_dir, f))
        for n, r in enumerate(bad[:3], 1):
            r['pair'] = 'out/qa/continuity/pair_%02d.jpg' % n
            _pair_image(film, shots[r['a']], shots[r['b']], os.path.join(out_dir, 'pair_%02d.jpg' % n),
                        '%s against the %s shot: %s. To match it: %s' % (shots[r['b']]['id'], r['against'], _phrase(r), _fix_phrase(r['fix']) or 'no single correction'))
        with open(os.path.join(out_dir, 'continuity.json'), 'w', encoding='utf-8') as fh:
            json.dump({'tolerance': tol, 'floor': FLOOR, 'region': region, 'shots': shots, 'comparisons': rows}, fh, indent=1)
    except OSError:
        pass                                                # the files are a convenience; the detail below is the verdict
    head = '%d story shot%s' % (len(shots), '' if len(shots) == 1 else 's')
    if len(shots) == 1:
        return True, head + ': nothing to compare'
    notes = []
    if bad:
        w = bad[0]
        fix = _fix_phrase(w['fix'])
        notes.append('%d of %d comparisons outside tolerance; worst: %s at %.2f s against the %s shot %s: %s%s (out/qa/continuity/)'
                     % (len(bad), len(rows), shots[w['b']]['id'], w['at'], w['against'], shots[w['a']]['id'], _phrase(w),
                        ('; to match it grade the later shot %s' % fix) if fix else ''))
    if unread:
        notes.append('not read: ' + '; '.join(unread[:3]))
    if notes:
        return True, (head + '; warn: ' + '; '.join(notes))[:480]
    return True, '%s, %d comparison%s within tolerance (luma %.0f %%, contrast %.0f %%, saturation %.0f %%, warmth %.0f levels)' % (
        head, len(rows), '' if len(rows) == 1 else 's', 100 * tol['luma'], 100 * tol['contrast'], 100 * tol['saturation'], tol['warmth'])


def run(ctx):
    try:
        ok, detail = look_continuity(ctx)
    except Exception as e:                                  # a broken gate is a failed gate, never a skipped one
        ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
    return [(GATE_NAMES[0], ok, detail)]


# --------------------------------------------------------------------------------------------------------- selftest
def _picture(w=320, h=180):
    """A fictional quay drawn with numbers: a sky gradient, water, a pale hull and a red buoy (float32, 0..1)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    yy /= (h - 1); xx /= (w - 1)
    im = np.empty((h, w, 3), np.float32)
    im[..., 0] = 0.40 + 0.25 * yy; im[..., 1] = 0.46 + 0.20 * yy; im[..., 2] = 0.60 - 0.05 * yy
    water = yy > 0.6
    im[water] = np.stack([0.18 + 0.10 * xx, 0.24 + 0.10 * xx, 0.30 + 0.08 * xx], axis=-1)[water]
    im[int(0.45 * h):int(0.62 * h), int(0.25 * w):int(0.55 * w)] = (0.80, 0.80, 0.78)
    im[int(0.66 * h):int(0.76 * h), int(0.70 * w):int(0.78 * w)] = (0.70, 0.18, 0.14)
    return im


def _fixture_film(path, parts, fps=30):
    """parts: [(seconds, float picture)] -> a small H.264 film."""
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '320x180', '-r', str(fps), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '12', '-pix_fmt', 'yuv420p', path], stdin=subprocess.PIPE)
    for secs, pic in parts:
        raw = np.clip(np.rint(pic * 255.0), 0, 255).astype(np.uint8).tobytes()
        for _ in range(int(round(secs * fps))):
            p.stdin.write(raw)
    p.stdin.close()
    return p.wait() == 0


def selftest():
    import shutil, tempfile
    td = tempfile.mkdtemp(prefix='continuity_gate_')
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    try:
        base = _picture()
        luma = lambda p: (p @ LUMA)[..., None]
        dark, warm = base * 0.8, np.clip(base + np.array([10, 0, -10], np.float32) / 255.0, 0, 1)
        flat = luma(base) + (base - luma(base)) * 0.6
        white = np.full_like(base, 0.96)
        film = os.path.join(td, 'film.mp4')
        made = _fixture_film(film, [(2, base), (1, white), (2, dark), (2, warm), (2, flat), (2, base)])
        json.dump([{'name': 'ui', 'kind': 'still'}, 'a note'] + [{'name': n, 'kind': 'seq', 'broll': True} for n in ('quay', 'quay_dark', 'quay_warm', 'quay_flat', 'quay_again')],
                  open(os.path.join(td, 'clips.json'), 'w'))
        tl = {'shots': [{'clip': 'quay', 't0': 0.0, 't1': 2.0}, {'clip': 'ui', 't0': 2.0, 't1': 3.0}, {'clip': 'quay_dark', 't0': 3.0, 't1': 5.0}, {'clip': 'quay_warm', 't0': 5.0, 't1': 7.0},
                        {'clip': 'quay_flat', 't0': 7.0, 't1': 9.0}, {'clip': 'quay_again', 't0': 9.0, 't1': 11.0}]}
        ctx = {'project': td, 'film': film, 'timeline': tl, 'qa': {}, 'cfg': {}}
        R = lambda **kw: run(dict(ctx, **kw))[0]
        name, passed, detail = R()
        doc = json.load(open(os.path.join(td, 'out', 'qa', 'continuity', 'continuity.json'), encoding='utf-8'))
        S = {s['id']: s['stats'] for s in doc['shots']}
        t(made and 'ui' not in S and len(S) == 5 and abs(S['quay_dark']['luma'] / S['quay']['luma'] - 0.8) < 0.02 and abs(S['quay_warm']['warmth'] - S['quay']['warmth'] - 20) < 1.5
          and abs(S['quay_flat']['saturation'] / S['quay']['saturation'] - 0.6) < 0.03 and abs(S['quay_again']['luma'] - S['quay']['luma']) < 0.5,
          'five story shots measured, the product shot left out: luma %.1f, dark %.1f; warmth %+.1f, warm %+.1f; chroma %.1f, flat %.1f' % (
              S['quay']['luma'], S['quay_dark']['luma'], S['quay']['warmth'], S['quay_warm']['warmth'], S['quay']['saturation'], S['quay_flat']['saturation']))
        C = {(shots_b, c['against']): c for c in doc['comparisons'] for shots_b in [doc['shots'][c['b']]['id']]}
        d1, w1, f1, again = C[('quay_dark', 'previous')], C[('quay_warm', 'reference')], C[('quay_flat', 'reference')], C[('quay_again', 'reference')]
        t(d1['out'] == ['luma'] and abs(d1['fix']['exposure'] - 0.32) <= 0.02 and 'warmth' in w1['out'] and 'luma' not in w1['out'] and abs(w1['fix']['temperature'] + 0.49) <= 0.03
          and f1['out'] == ['saturation'] and abs(f1['fix']['saturation'] - 0.667) <= 0.05 and again['out'] == [] and ('quay_dark', 'reference') not in C,
          'known offsets give the expected findings and corrections: 0.8x luma -> exposure %+.2f; +20 warmth -> temperature %+.2f; 0.6x chroma -> saturation %+.2f; the same picture again -> nothing'
          % (d1['fix']['exposure'], w1['fix']['temperature'], f1['fix']['saturation']))
        t(name == 'look continuity' and passed and 'warn:' in detail and 'outside tolerance' in detail and 'to match it grade the later shot' in detail
          and os.path.exists(os.path.join(td, 'out', 'qa', 'continuity', 'pair_01.jpg')) and os.path.exists(os.path.join(td, 'out', 'qa', 'continuity', 'pair_03.jpg')),
          'the row passes with a warning and names the worst cut: ' + detail[:150])
        same = dict(tl, shots=[tl['shots'][0], tl['shots'][1], tl['shots'][5]])
        _, p2, d2 = R(timeline=same)
        t(p2 and 'warn' not in d2 and '2 story shots, 1 comparison within tolerance' in d2 and not [f for f in os.listdir(os.path.join(td, 'out', 'qa', 'continuity')) if f.startswith('pair_')],
          'two shots in one light raise nothing: ' + d2)
        _, p3, d3 = R(qa={'continuity': {'breaks': [[3.0, 'the light changes'], [5.0, 'dusk'], [7.0, 'fog']], 'acts': [0, 9.0]}})
        doc3 = json.load(open(os.path.join(td, 'out', 'qa', 'continuity', 'continuity.json'), encoding='utf-8'))
        pairs3 = [(doc3['shots'][c['b']]['id'], c['against'], doc3['shots'][c['a']]['id']) for c in doc3['comparisons']]
        t(p3 and pairs3 == [('quay_again', 'previous', 'quay_flat')] and plan([{'t0': 0}, {'t0': 3}, {'t0': 5}, {'t0': 7}], acts=[0, 5]) == [(1, 'previous', 0), (2, 'previous', 1), (3, 'previous', 2)]
          and plan([{'t0': 0}, {'t0': 3}, {'t0': 5}, {'t0': 7}]) == [(1, 'previous', 0), (2, 'previous', 1), (2, 'reference', 0), (3, 'previous', 2), (3, 'reference', 0)],
          'a declared break is not compared with the shot before it; an act gets its own reference shot (%s)' % pairs3)
        _, p4, d4 = R(qa={'continuity': {'tolerance': {'luma': 0.3, 'contrast': 0.4, 'warmth': 30, 'saturation': 0.7}}})
        t(p4 and 'warn' not in d4, 'tolerances can be widened in qa.json: ' + d4[:110])
        # floors and near-monochrome pictures: no finding from numbers that mean nothing
        night = np.full_like(base, 0.08); night[..., 2] += 0.004
        night2 = night * 1.18
        grey = luma(base) + (base - luma(base)) * 0.05
        grey2 = luma(base) + (base - luma(base)) * 0.10
        film2 = os.path.join(td, 'film2.mp4')
        _fixture_film(film2, [(2, night), (2, night2), (2, grey), (2, grey2)])
        tl2 = {'shots': [{'clip': 'quay', 't0': 0.0, 't1': 2.0}, {'clip': 'quay_dark', 't0': 2.0, 't1': 4.0}, {'clip': 'quay_warm', 't0': 4.0, 't1': 6.0}, {'clip': 'quay_flat', 't0': 6.0, 't1': 8.0}]}
        R(film=film2, timeline=tl2, qa={'continuity': {'breaks': [4.0]}})
        doc5 = json.load(open(os.path.join(td, 'out', 'qa', 'continuity', 'continuity.json'), encoding='utf-8'))
        c5 = {doc5['shots'][c['b']]['id']: c for c in doc5['comparisons']}
        t(c5['quay_dark']['luma'] > 1.18 and c5['quay_dark']['out'] == [] and c5['quay_flat']['saturation'] is None and c5['quay_flat']['out'] == [],
          'a dark shot %.0f %% brighter but only %.1f levels apart is no finding; two near-monochrome shots are not judged on saturation'
          % (100 * (c5['quay_dark']['luma'] - 1), doc5['shots'][1]['stats']['luma'] - doc5['shots'][0]['stats']['luma']))
        # which frames are measured: a film whose every frame carries its own index as a grey level
        film4 = os.path.join(td, 'film4.mp4')
        _fixture_film(film4, [(1.0 / 30, np.full_like(base, (20 + 3 * k) / 255.0)) for k in range(70)])
        every = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', film4, '-vf', 'scale=%d:%d:flags=area' % (SAMPLE_W, SAMPLE_H), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True).stdout
        level = np.frombuffer(every, np.uint8).reshape(-1, SAMPLE_H * SAMPLE_W * 3).mean(axis=1)        # what each frame of the film reads, in frame order
        which = lambda times: [int(np.argmin(np.abs(level - float(f.mean())))) for f in read_frames(film4, times)]
        t(which(sample_times(0.76, 2.26)) == [31, 46, 61] and which(sample_times(0.76, 2.26, [(1.9, 2.3)])) == [31, 46] and which(sample_times(0.76, 2.26, [(1.4, 1.6)])) == [31, 61]
          and which(sample_times(1.0, 1.62)) == [40] and len(sample_times(0.0, 60.0)) == 24 and seam_windows({'seams': [{'t0': 3, 't1': 4}, 'x'], 'glSeams': [{'at': 1.0, 'dur': 0.4}]}) == [(0.8, 1.2), (3.0, 4.0)],
          'a shot from 0.76 to 2.26 s is read on frames %s: the first frame at or after t0 + 0.25, then every half second, none in its last 0.25 s; a seam window takes its frames out'
          % which(sample_times(0.76, 2.26)))
        # a shot that leaves through a long dissolve: the frames inside the seam window are not the shot
        film5 = os.path.join(td, 'film5.mp4')
        _fixture_film(film5, [(1.0, dark)] + [(1.0 / 30, dark + (white - dark) * (k + 1) / 61.0) for k in range(60)] + [(1.5, white), (2.0, dark)])
        tl5 = {'total': 6.5, 'shots': [{'clip': 'quay', 't0': 0.0, 't1': None}, {'clip': 'ui', 't0': 2.0, 't1': 4.5}, {'clip': 'quay_again', 't0': 4.5, 't1': None}],
               'seams': [{'id': 'leave', 'cut': 2.0, 't0': 1.0, 't1': 3.0}]}
        _, p12, d12 = R(film=film5, timeline=tl5, dur=6.5)
        _, p13, d13 = R(film=film5, timeline=dict(tl5, seams=[]), dur=6.5)
        ends = [(s['t0'], s['t1']) for s in story_shots(dict(ctx, timeline=tl5, dur=6.5))]
        t(p12 and 'warn' not in d12 and '2 story shots, 1 comparison within tolerance' in d12 and p13 and 'warn' in d13 and ends == [(0.0, 2.0), (4.5, 6.5)],
          'the same shot twice, the first leaving through a 2 s dissolve: no finding when the seam window is in the timeline (%s); a shot with no t1 ends where the next shot starts' % d12[:44])
        bad_cfg = [R(qa={'continuity': {'region': [0, 0, 2]}}), R(qa={'continuity': {'tolerance': {'luma': 'wide'}}}), R(qa={'continuity': {'breaks': ['dusk']}})]
        t(all(not p and 'qa.json continuity.' in d for _, p, d in bad_cfg), 'a region, a tolerance or a break that cannot be read fails with a sentence: ' + bad_cfg[0][2][:70])
        # the caption lane, declared windows, nothing to do, switched off, no film
        cap = base.copy(); cap[150:] = 1.0
        film3 = os.path.join(td, 'film3.mp4')
        _fixture_film(film3, [(2, base), (2, cap)])
        tl3 = {'shots': [{'clip': 'quay', 't0': 0.0, 't1': 2.0}, {'clip': 'ui', 't0': 2.0, 't1': 4.0}]}
        also = {'continuity': {'also': [{'id': 'harbour3d', 't0': 2.0, 't1': 4.0}]}}
        _, p6, d6 = R(film=film3, timeline=tl3, qa=also, cfg={'captions': {'config': 'scenes/captions.json', 'burn': True}})
        _, p7, d7 = R(film=film3, timeline=tl3, qa=also)
        t(p6 and 'warn' not in d6 and p7 and 'warn' in d7 and 'harbour3d' in d7, 'a declared story beat is measured; with burned-in captions the caption lane is left out (%s)' % d6[:70])
        open_end = story_shots(dict(ctx, timeline={'total': 11.0, 'shots': [tl['shots'][0], dict(tl['shots'][5], t1=None)]}))
        t([(s['t0'], s['t1']) for s in open_end] == [(0.0, 2.0), (9.0, 11.0)], 'a last shot with no t1 runs to the end of the film')
        _, p8, d8 = R(timeline={'shots': [tl['shots'][1]]})
        _, p9, d9 = R(qa={'continuity': False})
        _, p10, d10 = R(film=os.path.join(td, 'missing.mp4'))
        _, p11, d11 = R(timeline={'shots': [tl['shots'][0]]})
        t(p8 and 'skipped' in d8 and p9 and 'switched off' in d9 and not p10 and 'film not found' in d10 and p11 and 'nothing to compare' in d11,
          'no story shot: skipped; "continuity": false: off; one story shot: nothing to compare; a missing film fails')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('continuity_gate selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if not a:
        print(__doc__); sys.exit(2)
    proj = os.path.abspath(a[0])
    if not os.path.isdir(proj):
        print('continuity_gate.py: %s is not a project folder' % a[0], file=sys.stderr); sys.exit(2)
    load = lambda p: json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {}
    cfg, qa = load(os.path.join(proj, 'film.json')), load(os.path.join(proj, 'qa.json'))
    film = a[1] if len(a) > 1 else os.path.join(proj, cfg.get('output', 'out/%s.mp4' % cfg.get('name', 'film')))
    name, ok, detail = run({'project': proj, 'film': film, 'timeline': load(os.path.join(proj, 'out', 'timeline.json')), 'qa': qa, 'cfg': cfg})[0]
    print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', detail))
    sys.exit(0 if ok else 1)
