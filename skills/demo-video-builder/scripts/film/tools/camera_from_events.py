# -*- coding: utf-8 -*-
"""camera_from_events.py — propose camera cues from where the presenter actually worked (clicks and typing).

    python tools/camera_from_events.py events.jsonl --out out/camera_auto.json [--md out/camera_auto.md]
                                       [--source 1920x1080] [--rec-start 12.0 --film-t0 8.4] [--max-upsample 1.6]
                                       [--film film.json] [--policy locked|establish-push|none]
                                       [--words vo/<name>_words.json --phases vo/<name>_phases.json] [--clip <id>]
    python tools/camera_from_events.py --selftest
    python tools/camera_from_events.py --help

Locked films (v5.3). When film.json says "product_camera": "locked" (--film, else film.json beside the events file, in
its parent folder or in the working folder; --policy overrides, `none` asks for the proposal of a film with no key) the
recorded screen is shown whole and never moves, so the tool proposes no push and no pull-back. From the same islands it
proposes what leads the eye on such a film (references/product-camera.md, references/joins-and-page-fades.md):
  highlights   one per island, from 0.15 s before its first event until 0.6 s after its last (at least 2.0 s), ending
               0.35 s before the next one starts, so only one is up at a time. A typed field is a `box` around the field
               (the click point, 420 x 36 source px to its right); a click is a `mark` on the line under the pointer
               (240 x 28 source px); several clicks are a `box` around them. Every rect is an ESTIMATE in source px:
               replace it with the rect of the words themselves (`python gates/highlight_gate.py --find <clip> "<words>"`;
               on a page clip that is doc px). With --words and --phases the cue is the narration word spoken as the
               highlight starts, and `until` the word spoken as it ends. The two flags go together; a file that is
               missing, or two files that hold no word, are a usage error (exit 2).
  scroll stops one per burst of scrolling (events less than 1.2 s apart): PageDown, PageUp, Home and End keys, and events
               of type `scroll` or `wheel` when a recorder writes them. The page is taken as parked 0.4 s after the last
               one. A `scroll` event may carry the page position (`scrollY`, `scroll_y` or `top`, doc px), which becomes
               the stop's `y`; otherwise `y` is null, the note says where to read it (the clip's parked offsets), and
               the pasted stop names a highlight to fill in (left as it is, the scroll plan reports it).
               Scroll keys are not attention points on a locked film. tools/record_events.py does not see the mouse wheel.
Output for a locked film: the same file with "policy": "locked", "cues": [] and "moves_js": "", plus "highlights", "scroll_stops",
"hl_js" (lines for the HL list of shots.js) and "stops_js" (stops for FOOT.withScroll); the storyboard fragment carries one
`- camera: locked: ...` line per proposal. A film with no key gets exactly the proposal below.

Establish-push films (v5.3). When film.json says "product_camera": "establish-push" the camera lint takes one establish
plus at most one move a shot and no zoom back out (lib/camera.js, the zoom-pump rules `one move` and `scale reversal`),
and the proposal below breaks both. So from the same islands and poses the tool proposes at most two cues:
  the establish  the push onto the first island that takes a zoom, timed as below;
  one move       onto the next island the camera can reach without zooming out: that island's own pose when its zoom
                 is the same or larger (a pan, or a further push), else a pan at the zoom the camera holds when the
                 island's box fits that viewport. An island that already lies inside the held viewport spends no move.
No pull-back is proposed: a pose holds until the next move, and the last one to the end of the shot (--clip-end). The
file carries "policy": "establish-push" and a "note": one line that says the zoom-pump rules refuse more and how many
later islands of work get no move. The note is printed in the summary and written at the top of the storyboard fragment.

Why. A film built from a real recording should move the frame to where the hand is working without the author
hand-writing every zoom cue. events.jsonl (from record_events.py or cursor_track.py) says where clicks and keystrokes
happened; this tool turns them into a short list of proposed camera moves for shots.js, with a storyboard fragment the
author reads and accepts. It proposes; the storyboard decides.

Method
  1. Attention points. Every `down` (click) is a point. Every `key` event is a point placed at the last click within
     5 s (typing happens where the field was clicked), else at the pointer. Pointer movement alone is not attention.
  2. Islands. Points are chained in time order: a point joins the open island when it is <= 1.2 s after the island's
     last point and <= 220 px from the island's centroid (source px); otherwise a new island starts. This is a
     density link in space-time (one-pass, DBSCAN-like with eps = 220 px / 1.2 s, minPts = 1), so a typed sentence
     plus its send button become one island and a click on the far side of the screen starts another.
  3. Pose from the ladder. Each island gets a target box (its points' bounds, padded 120 px, never smaller than
     480x270 source px). The pose is the LARGEST zoom in the ladder 1.0 / 1.35 / 1.6 / 2.0 whose viewport
     (source W/z x H/z) still contains the box, and whose upsample (z x 1920 / W, the camera.js budget) is <=
     --max-upsample (default 1.6 = motion_diag's WARN line; 2.0 is its FAIL line and is only reachable by asking for
     it). A lone click is a glance and is capped at 1.35; typing or several clicks are the work and may take the
     largest rung that fits. Centre = box centre, clamped so the viewport stays inside the frame. When no zoom > 1
     fits, the camera stays wide (cause says so).
  4. Timing (the measured camera rules in references/cinematic-grammar.md and camera.js RULES): the push starts
     0.8 s before the island's first point and lasts 1.0 s, so it lands just after the click; the pose is held from
     arrival until 0.6 s after the island's last point and never less than 2.0 s; two consecutive islands that fit
     in one viewport are merged into one hold; a hold longer than 6 s with nothing happening pulls back to 1.0
     (nothing stays static for long); between islands the camera pulls back to 1.0 (1.0 s) when there is room for
     pull + 1.0 s dwell + push, otherwise it pans/zooms directly from pose to pose in one move; a final pull-back
     closes the sequence unless the clip ends within 1.5 s. Every move is >= 0.8 s (under that teleports) and
     <= 2.5 s, and >= 1.0 s of dwell separates two moves.
  5. Film time. Events are in RECORDING seconds; a shot shows recording time rec_start at film time film_t0, so
     t_film = t_rec - rec_start + film_t0 (--rec-start / --film-t0, default 0 / 0 = same clock).

Output camera_auto.json:
    {"source":[1920,1080], "stage":[1280,720], "islands":[{"t0","t1","n_clicks","n_keys","box":[x,y,w,h],"zoom","centre":[x,y]}],
     "cues":[{"t":12.4,"dur":1.0,"zoom":1.35,"cx":640,"cy":300,"src":[960,450],"hold":3.2,"cause":"3 clicks + 12 keys ...","ease":"io"}],
     "moves_js":"{ t0: 12.40, dur: 1.0, s: 1.35, c: [640, 300], ease: 'io', abs: true },  // ...", "lint":[...], "budget":{...}}
  cx/cy are STAGE pixels (1280x720) — exactly what a shots.js move with abs:true takes; src is the same point in
  source pixels. camera_auto.md is the storyboard fragment: one "- camera:" line per cue in the STORYBOARD.md field
  grammar, ready to paste into the beat and edit.
Exit codes: 0 ok, 1 findings (a lint item or a cue over the budget), 2 usage. Deterministic: sorted, seedless, no clock.
Stdlib only.
"""
import argparse
import json
import math
import os
import sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

VERSION = '1.0'
LADDER = (1.0, 1.35, 1.6, 2.0)
RULES = {
    'link_px': 220.0, 'link_s': 1.2,          # island chaining (space / time)
    'key_click_window': 5.0,                  # a key event sits at the last click within this many seconds
    'pad_px': 120.0, 'min_box': (480.0, 270.0),
    'lead': 0.8, 'push': 1.0, 'pull': 1.0,    # seconds: push starts `lead` before the first point; move durations
    'tail': 0.6, 'min_hold': 2.0, 'max_hold': 6.0,
    'dwell': 1.0, 'move_min': 0.8, 'move_max': 2.5,
    'warn_upsample': 1.6, 'fail_upsample': 2.0, 'out_w': 1920.0,
    'end_slack': 1.5,
}
STAGE = (1280.0, 720.0)
POLICIES = ('locked', 'establish-push')
SCROLL_KEYS = ('PageDown', 'PageUp', 'Home', 'End')      # keys that move the page; on a locked film they are scroll moments, not attention
SCROLL_FIELDS = ('scrollY', 'scroll_y', 'top')           # where a `scroll` event may carry the page position (doc px)
LOCKED = {
    'lead': 0.15, 'tail': 0.6, 'min_show': 2.0, 'gap': 0.35,     # seconds: a highlight starts `lead` before its island, ends `gap` before the next
    'short': 1.0,                                                 # a highlight left with less than this is a WARN
    'field': (420.0, 36.0), 'field_in': 40.0,                     # a typed field: this box, starting field_in px left of the click
    'line': (240.0, 28.0), 'pad': 12.0,                           # a clicked line, and the padding around several clicks
    'scroll_link': 1.2, 'settle': 0.4,                            # scroll events this close are one burst; the page is parked `settle` after it
}


# ---------------------------------------------------------------- input
def read_events(path):
    meta, ev = {}, []
    with open(path, encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if line:
                o = json.loads(line)
                if o.get('type') == 'meta':
                    meta = o
                else:
                    ev.append(o)
    ev.sort(key=lambda e: (e['t'], e['type']))
    return meta, ev


def attention_points(events, rules=RULES, skip_keys=()):
    """[(t, x, y, kind)] — clicks, and keys placed at the last click within key_click_window. skip_keys: key names that
    are left out (the scroll keys, on a locked film)."""
    pts, last_click = [], None
    for e in events:
        if e['type'] == 'down':
            last_click = (e['t'], e['x'], e['y'])
            pts.append((e['t'], float(e['x']), float(e['y']), 'click'))
        elif e['type'] == 'key' and e.get('key') in skip_keys:
            continue
        elif e['type'] == 'key':
            if last_click and e['t'] - last_click[0] <= rules['key_click_window']:
                pts.append((e['t'], float(last_click[1]), float(last_click[2]), 'key'))
            else:
                pts.append((e['t'], float(e['x']), float(e['y']), 'key'))
    return pts


def islands(points, rules=RULES):
    """Chain points into attention islands (eps 220 px / 1.2 s, one pass in time order)."""
    out = []
    for t, x, y, kind in points:
        if out:
            isl = out[-1]
            cx, cy = isl['sx'] / isl['n'], isl['sy'] / isl['n']
            if t - isl['t1'] <= rules['link_s'] and math.hypot(x - cx, y - cy) <= rules['link_px']:
                isl['t1'] = t
                isl['n'] += 1
                isl['sx'] += x
                isl['sy'] += y
                isl['xs'].append(x)
                isl['ys'].append(y)
                isl['n_clicks' if kind == 'click' else 'n_keys'] += 1
                continue
        out.append({'t0': t, 't1': t, 'n': 1, 'sx': x, 'sy': y, 'xs': [x], 'ys': [y],
                    'n_clicks': 1 if kind == 'click' else 0, 'n_keys': 1 if kind == 'key' else 0})
    res = []
    for isl in out:
        x0, x1, y0, y1 = min(isl['xs']), max(isl['xs']), min(isl['ys']), max(isl['ys'])
        res.append({'t0': round(isl['t0'], 3), 't1': round(isl['t1'], 3), 'n_clicks': isl['n_clicks'], 'n_keys': isl['n_keys'],
                    'points': [round(x0, 1), round(y0, 1), round(x1 - x0, 1), round(y1 - y0, 1)]})
    return res


# ---------------------------------------------------------------- pose
def target_box(isl, source, rules=RULES):
    x, y, w, h = isl['points']
    pad = rules['pad_px']
    bx, by, bw, bh = x - pad, y - pad, w + 2 * pad, h + 2 * pad
    mw, mh = rules['min_box']
    if bw < mw:
        bx -= (mw - bw) / 2.0
        bw = mw
    if bh < mh:
        by -= (mh - bh) / 2.0
        bh = mh
    W, H = source
    bx = min(max(0.0, bx), max(0.0, W - bw))
    by = min(max(0.0, by), max(0.0, H - bh))
    return [round(bx, 1), round(by, 1), round(min(bw, W), 1), round(min(bh, H), 1)]


def upsample(z, source, rules=RULES):
    return z * rules['out_w'] / float(source[0])


def pick_pose(box, source, max_up, rules=RULES, zmax=2.0):
    """Largest ladder zoom <= zmax whose viewport contains the box and whose upsample <= max_up; centre clamped.
    Returns (z, cx, cy, level). zmax = 1.35 for a lone click (a glance), 2.0 for typing or several clicks (the work)."""
    W, H = source
    bx, by, bw, bh = box
    z = 1.0
    for cand in LADDER:
        if cand <= zmax + 1e-9 and W / cand >= bw - 1e-6 and H / cand >= bh - 1e-6 and upsample(cand, source, rules) <= max_up + 1e-9:
            z = cand
    vw, vh = W / z, H / z
    cx = min(max(bx + bw / 2.0, vw / 2.0), W - vw / 2.0)
    cy = min(max(by + bh / 2.0, vh / 2.0), H - vh / 2.0)
    up = upsample(z, source, rules)
    level = 'fail' if up > rules['fail_upsample'] + 1e-9 else 'warn' if up > rules['warn_upsample'] + 1e-9 else 'ok'
    return z, cx, cy, level


def fits(box, z, cx, cy, source):
    """Does the box lie inside the viewport of pose (z, cx, cy)?"""
    W, H = source
    vw, vh = W / z, H / z
    bx, by, bw, bh = box
    return bx >= cx - vw / 2 - 1e-6 and by >= cy - vh / 2 - 1e-6 and bx + bw <= cx + vw / 2 + 1e-6 and by + bh <= cy + vh / 2 + 1e-6


# ---------------------------------------------------------------- cues
def plan(isls, source, max_up=None, rec_start=0.0, film_t0=0.0, clip_end=None, rules=RULES):
    """Islands -> cues (film time). Returns (cues, islands_out, lint)."""
    max_up = rules['warn_upsample'] if max_up is None else max_up
    R = rules
    shift = film_t0 - rec_start
    out_isl, poses = [], []
    for isl in isls:
        box = target_box(isl, source, R)
        z, cx, cy, level = pick_pose(box, source, max_up, R, zmax=1.35 if isl['n_clicks'] + isl['n_keys'] == 1 else 2.0)
        out_isl.append(dict(isl, box=box, zoom=z, centre=[round(cx, 1), round(cy, 1)], budget=level))
        poses.append((z, cx, cy, box))
    # merge consecutive islands that fit in one viewport and are close in time
    merged = []
    for isl, pose in zip(out_isl, poses):
        if merged:
            prev, ppose = merged[-1]
            if pose[0] > 1.0 and ppose[0] > 1.0 and fits(pose[3], ppose[0], ppose[1], ppose[2], source) and isl['t0'] - prev['t1'] <= R['max_hold']:
                prev['t1'] = isl['t1']
                prev['n_clicks'] += isl['n_clicks']
                prev['n_keys'] += isl['n_keys']
                prev['merged'] = prev.get('merged', 1) + 1
                continue
        merged.append((dict(isl), pose))
    cues, lint = [], []
    cur = (1.0, source[0] / 2.0, source[1] / 2.0)        # current pose, source px
    cur_arrive = None                                   # film time the current pose was reached
    sx, sy = STAGE[0] / source[0], STAGE[1] / source[1]

    def cue(t, dur, z, cx, cy, hold, cause, ease='io'):
        cues.append({'t': round(t, 3), 'dur': round(dur, 3), 'zoom': z, 'cx': round(cx * sx, 1), 'cy': round(cy * sy, 1),
                     'src': [round(cx, 1), round(cy, 1)], 'hold': round(hold, 3), 'cause': cause, 'ease': ease,
                     'upsample': round(upsample(z, source, R), 3)})

    for i, (isl, (z, cx, cy, box)) in enumerate(merged):
        ta, tb = isl['t0'] + shift, isl['t1'] + shift
        what = ' + '.join(s for s in ['%d click%s' % (isl['n_clicks'], '' if isl['n_clicks'] == 1 else 's') if isl['n_clicks'] else '',
                                      '%d key%s' % (isl['n_keys'], '' if isl['n_keys'] == 1 else 's') if isl['n_keys'] else ''] if s)
        where = 'around (%d, %d)' % (cx, cy)
        if z <= 1.0:
            cause = '%s %s — target box %dx%d too wide for any ladder zoom under the budget, stay wide' % (what, where, box[2], box[3])
            if cur[0] > 1.0:
                t_pull = max(ta - R['lead'], (cur_arrive or -1e9) + R['dwell'])
                cue(t_pull, R['pull'], 1.0, source[0] / 2.0, source[1] / 2.0, 0.0, 'pull back: ' + cause)
                cur, cur_arrive = (1.0, source[0] / 2.0, source[1] / 2.0), t_pull + R['pull']
            else:
                lint.append({'level': 'INFO', 'at': round(ta, 2), 'rule': 'stay wide', 'detail': cause})
            continue
        t_push = ta - R['lead']
        hold_end = max(tb + R['tail'], t_push + R['push'] + R['min_hold'])
        cause = '%s %s' % (what, where)
        if cur[0] > 1.0:
            # coming from another pose: room for pull + dwell + push?  else one direct move
            gap = t_push - (cur_arrive + R['dwell'])
            if gap >= R['pull'] + R['dwell']:
                t_pull = cur_arrive + max(R['dwell'], R['min_hold'] - 0.0)
                t_pull = max(t_pull, cur_arrive + R['dwell'])
                cue(t_pull, R['pull'], 1.0, source[0] / 2.0, source[1] / 2.0, t_push - (t_pull + R['pull']), 'pull back before the next island')
                cur, cur_arrive = (1.0, source[0] / 2.0, source[1] / 2.0), t_pull + R['pull']
                cue(t_push, R['push'], z, cx, cy, hold_end - (t_push + R['push']), cause)
            else:
                t_move = max(t_push, cur_arrive + R['dwell'])
                cue(t_move, R['push'], z, cx, cy, max(0.0, hold_end - (t_move + R['push'])), 'move on: ' + cause)
                t_push = t_move
        else:
            if cur_arrive is not None and t_push < cur_arrive + R['dwell']:
                t_push = cur_arrive + R['dwell']
            cue(t_push, R['push'], z, cx, cy, hold_end - (t_push + R['push']), cause)
        cur, cur_arrive = (z, cx, cy), t_push + R['push']
        # a long quiet hold pulls back on its own ("nothing static for long")
        nxt = merged[i + 1][0]['t0'] + shift - R['lead'] if i + 1 < len(merged) else None
        if nxt is None or nxt - hold_end > R['pull'] + R['dwell']:
            if nxt is None and clip_end is not None and clip_end + shift - hold_end < R['end_slack']:
                continue
            t_pull = min(hold_end, cur_arrive + R['max_hold'])
            t_pull = max(t_pull, cur_arrive + R['dwell'])
            cue(t_pull, R['pull'], 1.0, source[0] / 2.0, source[1] / 2.0, 0.0, 'pull back after the island' if t_pull >= hold_end - 1e-6 else 'pull back: hold would exceed %.0f s' % R['max_hold'])
            cur, cur_arrive = (1.0, source[0] / 2.0, source[1] / 2.0), t_pull + R['pull']
    lint += lint_cues(cues, R)
    out_islands = [dict(isl, box=isl['box'], zoom=pose[0]) for isl, pose in merged]
    return cues, out_islands, lint


def lint_cues(cues, rules=RULES):
    """The proposal held against the camera rules: dwell between moves, move duration, zoom budget, hold after a push."""
    R, lint = rules, []
    for a, b in zip(cues, cues[1:]):
        gap = b['t'] - (a['t'] + a['dur'])
        if gap < R['dwell'] - 1e-6:
            lint.append({'level': 'WARN', 'at': b['t'], 'rule': 'no dwell', 'detail': '%.2f s between moves (>= %.1f s)' % (gap, R['dwell'])})
    for c in cues:
        if c['dur'] < R['move_min'] - 1e-6 or c['dur'] > R['move_max'] + 1e-6:
            lint.append({'level': 'FAIL', 'at': c['t'], 'rule': 'move duration', 'detail': '%.2f s (0.8-2.5 s)' % c['dur']})
        if c['upsample'] > R['fail_upsample'] + 1e-9:
            lint.append({'level': 'FAIL', 'at': c['t'], 'rule': 'zoom budget', 'detail': 'upsample %.2f > %.1f' % (c['upsample'], R['fail_upsample'])})
        elif c['upsample'] > R['warn_upsample'] + 1e-9:
            lint.append({'level': 'WARN', 'at': c['t'], 'rule': 'zoom budget', 'detail': 'upsample %.2f > %.1f (soft text on a booth wall)' % (c['upsample'], R['warn_upsample'])})
        if c['zoom'] > 1.0 and c['hold'] + 1e-6 < R['min_hold'] and not c['cause'].startswith('move on'):
            lint.append({'level': 'WARN', 'at': c['t'], 'rule': 'short hold', 'detail': '%.2f s (>= %.1f s)' % (c['hold'], R['min_hold'])})
    return lint


# ---------------------------------------------------------------- an establish-push film: one establish, one move, no pull-back
ESTABLISH_NOTE = ('establish-push: at most one establish and one move a shot are proposed, and no pull-back; the zoom-pump rules of the '
                  'camera lint (lib/camera.js: one move, scale reversal) refuse more')


def plan_establish(isls, source, max_up=None, rec_start=0.0, film_t0=0.0, clip_end=None, rules=RULES):
    """Islands -> cues (film time) for a film whose film.json says "product_camera": "establish-push" (v5.3). The camera
    lint of such a film takes one establish plus at most one move a shot and no zoom back out, so the proposal holds at
    most two cues:
      the establish   a push from the whole screen onto the first island that takes a zoom, timed as in plan();
      one move        onto the next island the camera can reach without zooming out: its own pose when that zoom is the
                      same or larger (a pan, or a further push), else a pan at the zoom the camera already holds when the
                      island's box fits that viewport. An island that already lies inside the held viewport needs no move.
    Nothing pulls back: the last pose holds to the end of the shot (clip_end when it is given). An island the camera
    cannot follow under these rules is counted in the note. Returns (cues, islands_out, lint, note)."""
    R = rules
    max_up = R['warn_upsample'] if max_up is None else max_up
    _, merged, _ = plan(isls, source, max_up, rec_start, film_t0, clip_end, R)       # the same islands, boxes and merging
    shift = film_t0 - rec_start
    end = None if clip_end is None else clip_end + shift
    W, H = source
    sx, sy = STAGE[0] / W, STAGE[1] / H
    cues, lint, left = [], [], 0
    cur, arrive = None, None                                                          # the pose the camera holds (source px) and when it got there

    def centre(box, z):                                                               # the viewport of zoom z on a box, kept inside the frame
        vw, vh = W / z, H / z
        return min(max(box[0] + box[2] / 2.0, vw / 2.0), W - vw / 2.0), min(max(box[1] + box[3] / 2.0, vh / 2.0), H - vh / 2.0)

    def cue(t, z, cx, cy, need, cause):
        cues.append({'t': round(t, 3), 'dur': round(R['push'], 3), 'zoom': z, 'cx': round(cx * sx, 1), 'cy': round(cy * sy, 1),
                     'src': [round(cx, 1), round(cy, 1)], 'hold': 0.0, 'cause': cause, 'ease': 'io', 'upsample': round(upsample(z, source, R), 3),
                     '_need': need})                                                  # _need: the film time this pose is wanted until

    for isl in merged:
        ta, tb, z, box = isl['t0'] + shift, isl['t1'] + shift, isl['zoom'], isl['box']
        what = ' + '.join(s for s in ['%d click%s' % (isl['n_clicks'], '' if isl['n_clicks'] == 1 else 's') if isl['n_clicks'] else '',
                                      '%d key%s' % (isl['n_keys'], '' if isl['n_keys'] == 1 else 's') if isl['n_keys'] else ''] if s)
        if cur is None:                                                               # nothing established yet
            cx, cy = centre(box, z)
            if z <= 1.0:
                lint.append({'level': 'INFO', 'at': round(ta, 2), 'rule': 'stay wide',
                             'detail': '%s around (%d, %d) — target box %dx%d too wide for any ladder zoom under the budget, stay wide' % (what, cx, cy, box[2], box[3])})
                continue
            t = ta - R['lead']
            cue(t, z, cx, cy, max(tb + R['tail'], t + R['push'] + R['min_hold']), '%s around (%d, %d)' % (what, cx, cy))
            cur, arrive = (z, cx, cy), t + R['push']
            continue
        if fits(box, cur[0], cur[1], cur[2], source):                                 # already inside the viewport the camera holds
            cues[-1]['_need'] = max(cues[-1]['_need'], tb + R['tail'])
            continue
        if len(cues) >= 2:                                                            # the one move is spent
            left += 1
            continue
        z2 = z if z >= cur[0] - 1e-9 else (cur[0] if W / cur[0] >= box[2] - 1e-6 and H / cur[0] >= box[3] - 1e-6 else None)
        if z2 is None:                                                                # only a zoom back out would show it
            left += 1
            continue
        cx, cy = centre(box, z2)
        t = max(ta - R['lead'], arrive + R['dwell'])
        cue(t, z2, cx, cy, max(tb + R['tail'], t + R['push'] + R['min_hold']), 'move on: %s around (%d, %d)' % (what, cx, cy))
        cur, arrive = (z2, cx, cy), t + R['push']
    for i, c in enumerate(cues):                                                      # a pose holds until the next move, the last one to the end of the shot
        there = c['t'] + c['dur']
        until = cues[i + 1]['t'] if i + 1 < len(cues) else max(c['_need'], end if end is not None else c['_need'])
        c['hold'] = round(max(0.0, until - there), 3)
        del c['_need']
    lint += lint_cues(cues, R)
    note = ESTABLISH_NOTE + ('. %d later island%s of work get%s no move: cut the take into another shot there, or lead the eye with a highlight.'
                             % (left, '' if left == 1 else 's', 's' if left == 1 else '') if left else '.')
    return cues, merged, lint, note


def moves_js(cues):
    return '\n'.join("{ t0: %.2f, dur: %.1f, s: %.2f, c: [%d, %d], ease: '%s', abs: true },   // %s" %
                     (c['t'], c['dur'], c['zoom'], round(c['cx']), round(c['cy']), c['ease'], c['cause']) for c in cues)


# ---------------------------------------------------------------- a locked film: highlights and scroll stops, never a push
def policy_of(film_json):
    """film.json "product_camera" ('locked' | 'establish-push'), or None when the file, the key or a known value is missing."""
    try:
        with open(film_json, encoding='utf-8') as f:
            v = json.load(f).get('product_camera')
    except (OSError, ValueError, AttributeError, TypeError):
        return None
    return v if v in POLICIES else None


def find_film(arg, events_path):
    """the film.json to read the camera policy from: --film, else beside the events file, in its parent folder, or in
    the working folder (tools/ is run from the project). None when there is none."""
    if arg:
        return arg if os.path.exists(arg) else None
    d = os.path.dirname(os.path.abspath(events_path)) if events_path else os.getcwd()
    for p in (os.path.join(d, 'film.json'), os.path.join(os.path.dirname(d), 'film.json'), os.path.join(os.getcwd(), 'film.json')):
        if os.path.exists(p):
            return p
    return None


def scroll_moments(events):
    """[(t, y | None, what)] the moments the page was scrolled, in recording time: a PageDown / PageUp / Home / End key, and
    an event of type `scroll` or `wheel` when a recorder writes one. y is the page position a `scroll` event carries."""
    out = []
    for e in events:
        typ = e.get('type')
        if typ == 'key' and e.get('key') in SCROLL_KEYS:
            out.append((float(e['t']), None, str(e['key'])))
        elif typ in ('scroll', 'wheel'):
            y = next((e[k] for k in SCROLL_FIELDS if isinstance(e.get(k), (int, float)) and not isinstance(e.get(k), bool)), None) if typ == 'scroll' else None
            out.append((float(e['t']), None if y is None else float(y), typ))
    return sorted(out, key=lambda m: m[0])


def load_words(words_json, phases_json):
    """[(film t, phase, word, n)] every narration word on the film clock, in order: vo/<name>_words.json ({phase: [{w, t}]},
    t from the phase start) placed by the phase starts of vo/<name>_phases.json or out/timeline.json ({phases: [{name,
    start}]}). [] when either file is missing or not in that shape."""
    try:
        with open(words_json, encoding='utf-8') as f:
            W = json.load(f)
        with open(phases_json, encoding='utf-8') as f:
            P = json.load(f)
        starts = {str(p['name']): float(p['start']) for p in (P.get('phases') if isinstance(P, dict) else P) or []}
        out = []
        for ph, rows in W.items():
            seen = {}
            for r in rows if ph in starts else []:
                k = ''.join(ch for ch in str(r['w']).lower() if ch.isalnum())
                if not k:
                    continue
                seen[k] = seen.get(k, 0) + 1
                out.append((starts[ph] + float(r['t']), ph, str(r['w']).strip('.,:;?!"“”'), seen[k]))
        return sorted(out)
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def cue_at(words, t, slack=0.1):
    """[phase, word, n]: the narration word being spoken at film time t (the last one that starts at or before t + slack),
    or None when there is none."""
    hit = None
    for tw, ph, w, n in words or []:
        if tw <= t + slack:
            hit = [ph, w, n]
        else:
            break
    return hit


def plan_locked(isls, moments, source, rec_start=0.0, film_t0=0.0, words=None, rules=LOCKED):
    """Islands and scroll moments -> (highlights, scroll stops, lint) in film time, for a film whose camera is locked."""
    R, shift, (W, H) = rules, film_t0 - rec_start, source
    hls, lint = [], []
    for i, isl in enumerate(isls):
        x, y, w, h = isl['points']
        cx, cy = x + w / 2.0, y + h / 2.0
        what = ' + '.join(s for s in ['%d click%s' % (isl['n_clicks'], '' if isl['n_clicks'] == 1 else 's') if isl['n_clicks'] else '',
                                      '%d key%s' % (isl['n_keys'], '' if isl['n_keys'] == 1 else 's') if isl['n_keys'] else ''] if s)
        if isl['n_keys'] >= 2:                                   # typing: the field the keys went into, from the click point to its right
            kind, r, thing = 'box', [x - R['field_in'], cy - R['field'][1] / 2.0, R['field'][0], R['field'][1]], 'the field typed into'
        elif w > R['line'][0] or h > R['line'][1]:               # several clicks apart: one box around them
            kind, r, thing = 'box', [x - R['pad'], y - R['pad'], w + 2 * R['pad'], h + 2 * R['pad']], 'the controls clicked'
        else:                                                    # a click: the line under the pointer
            kind, r, thing = 'mark', [cx - R['line'][0] / 2.0, cy - R['line'][1] / 2.0, R['line'][0], R['line'][1]], 'the line clicked'
        r[2], r[3] = min(r[2], float(W)), min(r[3], float(H))
        r[0], r[1] = min(max(0.0, r[0]), W - r[2]), min(max(0.0, r[1]), H - r[3])
        t_on = isl['t0'] + shift - R['lead']
        hls.append({'id': 'ev%d' % (i + 1), 'kind': kind, 't': round(t_on, 3), 'until': round(max(isl['t1'] + shift + R['tail'], t_on + R['min_show']), 3),
                    'r': [int(round(v)) for v in r], 'point': [round(cx, 1), round(cy, 1)], 'rect': 'estimate',
                    'cause': '%s at (%d, %d): %s' % (what, cx, cy, thing)})
    for a, b in zip(hls, hls[1:]):                               # one at a time: a highlight ends before the next one starts
        a['until'] = round(min(a['until'], b['t'] - R['gap']), 3)
    for hl in hls:
        if hl['until'] - hl['t'] < R['short'] - 1e-6:
            lint.append({'level': 'WARN', 'at': hl['t'], 'rule': 'short highlight', 'detail': '%s is up for %.2f s before the next one starts (under %.1f s)' % (hl['id'], hl['until'] - hl['t'], R['short'])})
        hl['cue'] = cue_at(words, hl['t'] + R['lead'])
        hl['until_cue'] = cue_at(words, hl['until'])
    stops, burst = [], []
    for m in list(moments) + [None]:
        if m is None or (burst and m[0] - burst[-1][0] > R['scroll_link']):
            if burst:
                ys = [b[1] for b in burst if b[1] is not None]
                kinds = sorted(set(b[2] for b in burst))
                stops.append({'t': round(burst[-1][0] + shift + R['settle'], 3), 'y': int(round(ys[-1])) if ys else None, 'n': len(burst),
                              'cause': '%d scroll event%s (%s) ending at %.2f s of the recording' % (len(burst), '' if len(burst) == 1 else 's', ', '.join(kinds), burst[-1][0])})
            burst = []
        if m is not None:
            burst.append(m)
    for s in stops:
        if s['y'] is None:
            lint.append({'level': 'INFO', 'at': s['t'], 'rule': 'scroll position', 'detail': 'the events do not say where the page was parked: take y from the page clip (clips.json layers[].off) or anchor the stop on a highlight'})
    return hls, stops, lint


def _js(s):
    """a word as it stands inside a single-quoted JavaScript string (it's -> it\\'s), so a pasted line still parses."""
    return str(s).replace('\\', '\\\\').replace("'", "\\'")


def hl_js(hls, clip='<clip>'):
    """lines for the HL list of shots.js: one highlight each, cued on the narration word when it is known."""
    out = []
    for h in hls:
        cue = "['%s', '%s'%s]" % (_js(h['cue'][0]), _js(h['cue'][1]), ', %d' % h['cue'][2] if h['cue'][2] > 1 else '') if h.get('cue') else "['<phase>', '<word>']"
        unt = (", until: ['%s', '%s'%s]" % (_js(h['until_cue'][0]), _js(h['until_cue'][1]), ', %d' % h['until_cue'][2] if h['until_cue'][2] > 1 else '')) if h.get('until_cue') and h['until_cue'] != h.get('cue') else ''
        out.append("{ id: '%s', kind: '%s', r: [%d, %d, %d, %d], cue: %s, dt: -%.2f%s },   // %.2f-%.2f s: %s; the rect is an estimate: python gates/highlight_gate.py --find %s \"<words>\"" % (
            h['id'], h['kind'], h['r'][0], h['r'][1], h['r'][2], h['r'][3], cue, LOCKED['lead'], unt, h['t'], h['until'], h['cause'], clip))
    return '\n'.join(out)


def stops_js(stops):
    """stops for FOOT.withScroll(shot, [ ... ]): the page is parked by `at`. A stop whose position the events do not carry
    names a highlight to fill in: pasted as it is, the scroll plan reports it; a made-up y would scroll the page to it."""
    return '\n'.join("{ %s, at: %.2f },   // %s%s" % ('y: %d' % s['y'] if s['y'] is not None else "hl: '<highlight id>'", s['t'], s['cause'],
                                                      '' if s['y'] is not None else '; the events do not carry the page position: name the highlight the page should show, or write y: <doc px>')
                     for s in stops)


def storyboard_md_locked(hls, stops, source):
    lines = ['<!-- camera_from_events.py proposal for a locked film: the whole recorded screen, no push. Paste what fits into the beat it falls in, then edit or delete. -->', '']
    rows = [(h['t'], '- camera: locked: the whole recorded screen; a %s highlight at (%d, %d) of %dx%d from %.2f s to %.2f s%s — auto: %s' % (
        'marker' if h['kind'] == 'mark' else 'box', h['point'][0], h['point'][1], source[0], source[1], h['t'], h['until'],
        ' on "%s"' % h['cue'][1] if h.get('cue') else '', h['cause'])) for h in hls]
    rows += [(s['t'], "- camera: locked: the whole recorded screen; the page's own scroll%s, parked by %.2f s — auto: %s" % (
        ' to y %d' % s['y'] if s['y'] is not None else '', s['t'], s['cause'])) for s in stops]
    return '\n'.join(lines + [r[1] for r in sorted(rows, key=lambda r: r[0])]) + '\n'


def storyboard_md(cues, source, note=None):
    lines = ['<!-- camera_from_events.py proposal: paste each camera line into the beat it falls in, then edit or delete. -->', '']
    if note:                                             # an establish-push film: why the list is this short
        lines.insert(1, '<!-- %s -->' % note)
    for c in cues:
        verb = 'PULL' if c['zoom'] <= 1.0 else 'PUSH'
        if c['cause'].startswith('move on'):
            verb = 'PAN/ZOOM'
        tgt = 'to the full screen' if c['zoom'] <= 1.0 else 'onto (%d, %d) of %dx%d' % (c['src'][0], c['src'][1], source[0], source[1])
        hold = ', hold %.1f s' % c['hold'] if c['hold'] > 0 else ''
        lines.append('- camera: %s %.2fx %s at %.2f s, %.1f s sine-in-out%s — auto: %s' % (verb, c['zoom'], tgt, c['t'], c['dur'], hold, c['cause']))
    return '\n'.join(lines) + '\n'


def run_locked(events, source, rec_start=0.0, film_t0=0.0, words=None, clip='<clip>'):
    """The proposal for a film whose product camera is locked: highlights and scroll stops, no camera cue."""
    pts = attention_points(events, skip_keys=SCROLL_KEYS)
    isls = islands(pts)
    hls, stops, lint = plan_locked(isls, scroll_moments(events), source, rec_start, film_t0, words)
    up = upsample(1.0, source)
    return {'tool': 'camera_from_events', 'version': VERSION, 'policy': 'locked', 'source': list(source), 'stage': [1280, 720],
            'rec_start': rec_start, 'film_t0': film_t0, 'points': len(pts), 'islands': isls, 'cues': [], 'moves_js': '',
            'highlights': hls, 'scroll_stops': stops, 'hl_js': hl_js(hls, clip), 'stops_js': stops_js(stops), 'lint': lint,
            'budget': {'peak_upsample': round(up, 3), 'level': 'fail' if up > RULES['fail_upsample'] else 'warn' if up > RULES['warn_upsample'] else 'ok'}}


def run(events, source, max_up=None, rec_start=0.0, film_t0=0.0, clip_end=None, policy=None, words=None, clip='<clip>'):
    """policy 'locked' gives the locked proposal; 'establish-push' one establish, at most one move and no pull-back (the
    same file with "policy" and a "note"); None gives the camera cues of a film with no key, as before v5.3."""
    if policy == 'locked':
        return run_locked(events, source, rec_start, film_t0, words, clip)
    pts = attention_points(events)
    isls = islands(pts)
    note = None
    if policy == 'establish-push':
        cues, isl_out, lint, note = plan_establish(isls, source, max_up, rec_start, film_t0, clip_end)
    else:
        cues, isl_out, lint = plan(isls, source, max_up, rec_start, film_t0, clip_end)
    peak = max([c['upsample'] for c in cues] or [upsample(1.0, source)])
    rep = {'tool': 'camera_from_events', 'version': VERSION, 'source': list(source), 'stage': [1280, 720], 'ladder': list(LADDER),
           'rec_start': rec_start, 'film_t0': film_t0, 'points': len(pts), 'islands': isl_out, 'cues': cues, 'moves_js': moves_js(cues),
           'lint': lint, 'budget': {'peak_upsample': round(peak, 3), 'level': 'fail' if peak > RULES['fail_upsample'] else 'warn' if peak > RULES['warn_upsample'] else 'ok'}}
    if note:
        rep.update({'policy': 'establish-push', 'note': note})
    return rep


# ---------------------------------------------------------------- selftest
def synthetic_events():
    """A fictional take: click a field (1.0 s), type 12 keys there (1.3-3.4 s), click Send 180 px right (4.0 s);
    a far click top-left at 12.0 s; two quick clicks bottom-right at 20.0 / 20.5 s; nothing else until 26 s."""
    ev = []
    for k in range(0, 260):
        t = k / 10.0
        ev.append({'t': round(t, 3), 'x': 400 + 2 * k, 'y': 300 + k, 'type': 'move'})
    ev += [{'t': 1.0, 'x': 900, 'y': 640, 'type': 'down', 'button': 'left'}, {'t': 1.08, 'x': 900, 'y': 640, 'type': 'up', 'button': 'left'}]
    for i in range(12):
        ev.append({'t': round(1.3 + i * 0.18, 3), 'x': 1300, 'y': 900, 'type': 'key', 'key': 'abcdefghijkl'[i], 'mods': [], 'char': 'abcdefghijkl'[i], 'vk': 65 + i})
    ev += [{'t': 4.0, 'x': 1080, 'y': 650, 'type': 'down', 'button': 'left'}, {'t': 4.08, 'x': 1080, 'y': 650, 'type': 'up', 'button': 'left'},
           {'t': 12.0, 'x': 180, 'y': 140, 'type': 'down', 'button': 'left'}, {'t': 12.08, 'x': 180, 'y': 140, 'type': 'up', 'button': 'left'},
           {'t': 20.0, 'x': 1700, 'y': 950, 'type': 'down', 'button': 'left'}, {'t': 20.08, 'x': 1700, 'y': 950, 'type': 'up', 'button': 'left'},
           {'t': 20.5, 'x': 1640, 'y': 980, 'type': 'down', 'button': 'left'}, {'t': 20.58, 'x': 1640, 'y': 980, 'type': 'up', 'button': 'left'}]
    ev.sort(key=lambda e: (e['t'], e['type']))
    return ev


def synthetic_scrolls():
    """Scrolling in the same fictional take: PageDown twice (8.0 / 8.4 s), two `scroll` events that carry the page position
    (15.0 / 15.5 s, to 400 then 760 px), one `wheel` event with no position (22.5 s)."""
    return [{'t': 8.0, 'x': 700, 'y': 500, 'type': 'key', 'key': 'PageDown', 'mods': [], 'char': None, 'vk': 34},
            {'t': 8.4, 'x': 700, 'y': 500, 'type': 'key', 'key': 'PageDown', 'mods': [], 'char': None, 'vk': 34},
            {'t': 15.0, 'x': 700, 'y': 500, 'type': 'scroll', 'scrollY': 400}, {'t': 15.5, 'x': 700, 'y': 500, 'type': 'scroll', 'scrollY': 760},
            {'t': 22.5, 'x': 700, 'y': 500, 'type': 'wheel', 'dy': -120}]


# what a film with no camera policy is proposed: sha256 of five proposals on synthetic_events() and of the storyboard
# fragment, taken from the 5.2.6 file. The selftest holds the current code to it.
LEGACY_SHA = '86bb777b05803075b672dc708b9f1976f1797e06980aa44805449c66e4b06f9e'


def selftest():
    import time
    t0 = time.time()
    ev = synthetic_events()
    r1 = run(ev, (1920, 1080), clip_end=26.0)
    r2 = run(ev, (1920, 1080), clip_end=26.0)
    checks = []

    def ok(name, cond, detail=''):
        checks.append({'name': name, 'ok': bool(cond), 'detail': detail})
    isl = r1['islands']
    ok('three islands (typing+send, far click, double click)', len(isl) == 3, '%d: %s' % (len(isl), [(i['t0'], i['t1'], i['n_clicks'], i['n_keys']) for i in isl]))
    ok('keys sit at the clicked field', isl and isl[0]['n_keys'] == 12 and isl[0]['box'][0] <= 900 <= isl[0]['box'][0] + isl[0]['box'][2])
    cues = r1['cues']
    ok('every zoom from the ladder', all(c['zoom'] in LADDER for c in cues), str([c['zoom'] for c in cues]))
    ok('budget never above warn by default', all(c['upsample'] <= 1.6 + 1e-9 for c in cues), str(r1['budget']))
    ok('pushes hold >= 2 s', all(c['hold'] >= 2.0 - 1e-6 for c in cues if c['zoom'] > 1 and not c['cause'].startswith('move on')), str([(c['zoom'], c['hold']) for c in cues]))
    ok('>= 1 s dwell between moves', all(b['t'] - (a['t'] + a['dur']) >= 1.0 - 1e-6 for a, b in zip(cues, cues[1:])), str([round(b['t'] - a['t'] - a['dur'], 2) for a, b in zip(cues, cues[1:])]))
    ok('first push lands just after the first click', cues and abs(cues[0]['t'] - (1.0 - 0.8)) < 1e-6 and cues[0]['zoom'] > 1)
    ok('pull back between distant islands', any(c['zoom'] == 1.0 for c in cues[1:]))
    ok('stage coordinates inside 1280x720', all(0 <= c['cx'] <= 1280 and 0 <= c['cy'] <= 720 for c in cues))
    ok('no lint FAIL', not any(l['level'] == 'FAIL' for l in r1['lint']), str(r1['lint']))
    ok('deterministic twice', json.dumps(r1, sort_keys=True) == json.dumps(r2, sort_keys=True))
    r3 = run(ev, (1920, 1080), max_up=2.0, clip_end=26.0)
    ok('--max-upsample 2.0 reaches 2.0 and lints WARN', any(c['zoom'] == 2.0 for c in r3['cues']) and any(l['rule'] == 'zoom budget' for l in r3['lint']), str([c['zoom'] for c in r3['cues']]))
    r4 = run(ev, (2426, 1282), clip_end=26.0)
    ok('a 2426-px tape may use the 2.0 rung (upsample 1.58)', any(c['zoom'] == 2.0 for c in r4['cues']) and r4['budget']['level'] == 'ok', str(r4['budget']))
    r5 = run(ev, (1920, 1080), rec_start=10.0, film_t0=30.0, clip_end=26.0)
    ok('film-time shift', abs(r5['cues'][0]['t'] - (r1['cues'][0]['t'] + 20.0)) < 1e-6)
    md = storyboard_md(cues, (1920, 1080))
    ok('storyboard fragment has one camera line per cue', md.count('- camera:') == len(cues))

    # ---- a film with no camera policy gets what it got before v5.3: five proposals and the storyboard fragment, hashed
    #      with the 5.2.6 file
    import contextlib, hashlib, io, shutil, tempfile
    legacy = json.dumps([r1, r3, r4, r5, run(ev, (1920, 1080))], sort_keys=True) + '\n' + md
    sha = hashlib.sha256(legacy.encode('utf-8')).hexdigest()
    ok('no camera policy: the proposals are byte for byte those of 5.2.6', sha == LEGACY_SHA, sha)

    # ---- an establish-push film: one establish, at most one move, no pull-back
    def pump_fails(cs):
        """the two zoom-pump rules of lib/camera.js that a list of moves can break, on one shot that opens on the whole screen"""
        verbs, s, c = [], 1.0, (STAGE[0] / 2.0, STAGE[1] / 2.0)
        for m in cs:
            ds, pan = m['zoom'] / s - 1.0, (s + m['zoom']) / 2.0 * math.hypot(m['cx'] - c[0], m['cy'] - c[1])
            verbs.append('push-in' if ds > 0.02 else 'pull-out' if ds < -0.02 else 'pan' if pan > 8 else 'hold')
            s, c = m['zoom'], (m['cx'], m['cy'])
        moves = [v for v in verbs if v != 'hold']
        extra = moves[1:] if moves and moves[0] == 'push-in' else moves              # a first push-in from the whole screen is the establish
        zooms = [v for v in moves if v != 'pan']
        return (['one move'] if len(extra) > 1 else []) + (['scale reversal'] if any(a != b for a, b in zip(zooms, zooms[1:])) else [])
    E1 = run(ev, (1920, 1080), clip_end=26.0, policy='establish-push')
    EC = E1['cues']
    ok('establish-push: at most one establish and one move are proposed, and no pull-back',
       len(EC) == 2 and all(c['zoom'] > 1.0 for c in EC) and E1.get('policy') == 'establish-push' and len(cues) == 6, str([(c['t'], c['zoom']) for c in EC]))
    ok('establish-push: the establish is the first push of a film with no key',
       bool(EC) and all(EC[0][k] == cues[0][k] for k in ('t', 'dur', 'zoom', 'cx', 'cy', 'src', 'cause', 'ease', 'upsample')), str(EC[:1]))
    ok('establish-push: the one move is a pan at the held zoom onto the next island (a lone click does not zoom the frame back out)',
       len(EC) == 2 and EC[1]['zoom'] == EC[0]['zoom'] == 1.6 and EC[1]['src'] == [600.0, 337.5] and abs(EC[1]['t'] - 11.2) < 1e-6 and EC[1]['cause'] == 'move on: 1 click around (600, 337)', str(EC[1:]))
    ok('establish-push: a pose holds until the next move, and the last one to the end of the shot when --clip-end says where that is',
       len(EC) == 2 and abs(EC[0]['hold'] - 10.0) < 1e-6 and abs(EC[1]['hold'] - 13.8) < 1e-6
       and abs(run(ev, (1920, 1080), policy='establish-push')['cues'][1]['hold'] - 2.0) < 1e-6, str([c['hold'] for c in EC]))
    ok('establish-push: the proposal passes the zoom-pump rules; the proposal of a film with no key breaks both',
       pump_fails(EC) == [] and pump_fails(cues) == ['one move', 'scale reversal'], '%s / %s' % (pump_fails(EC), pump_fails(cues)))
    ok('establish-push: the note says the zoom-pump rules refuse more and counts the island left without a move; no lint item',
       E1.get('note', '').startswith(ESTABLISH_NOTE + '. 1 later island of work gets no move') and 'zoom-pump rules' in ESTABLISH_NOTE and E1['lint'] == [], E1.get('note', ''))
    emd = storyboard_md(EC, (1920, 1080), E1.get('note'))
    ok('establish-push: the storyboard fragment carries the note, one camera line per cue and no pull', emd.count('- camera:') == 2 and 'PULL' not in emd and ('<!-- ' + ESTABLISH_NOTE) in emd)
    ok('establish-push: deterministic twice', json.dumps(E1, sort_keys=True) == json.dumps(run(ev, (1920, 1080), clip_end=26.0, policy='establish-push'), sort_keys=True))
    click = lambda t, x, y: {'t': t, 'x': x, 'y': y, 'type': 'down', 'button': 'left'}
    typing = lambda t, x, y: [click(t, x, y)] + [{'t': round(t + 0.3 + i * 0.18, 3), 'x': x, 'y': y, 'type': 'key', 'key': 'abcdef'[i], 'mods': []} for i in range(6)]
    E2 = run([click(1.0, 300, 300)] + typing(6.0, 1200, 700), (1920, 1080), policy='establish-push')
    ok('establish-push: after a glance at 1.35 the one move may push further in onto typed work (1.6); nothing is left out',
       [c['zoom'] for c in E2['cues']] == [1.35, 1.6] and pump_fails(E2['cues']) == [] and E2['note'] == ESTABLISH_NOTE + '.', str([(c['t'], c['zoom']) for c in E2['cues']]))
    tall = [click(10.0, 400, 100), click(10.5, 400, 300), click(11.0, 400, 410)]         # three clicks 310 px apart: a box 550 px high
    E3 = run(typing(1.0, 900, 640) + tall + [click(18.0, 1500, 300)], (1920, 1080), max_up=2.0, policy='establish-push')
    ok('establish-push: an island that only a zoom back out would show gets no move and is counted; the move goes to the next one the held zoom can show',
       [(c['zoom'], c['t']) for c in E3['cues']] == [(2.0, 0.2), (2.0, 17.2)] and pump_fails(E3['cues']) == [] and '1 later island of work gets no move' in E3['note']
       and [l['rule'] for l in E3['lint']] == ['zoom budget', 'zoom budget'], '%s %s' % ([(c['zoom'], c['t']) for c in E3['cues']], E3['lint']))
    E4 = run(typing(1.0, 900, 640) + [click(12.0, 1000, 700), click(20.0, 200, 150), click(30.0, 1700, 950)], (1920, 1080), policy='establish-push')
    ok('establish-push: an island inside the held viewport spends no move; the next one off it gets the move, a third one is counted',
       [(c['zoom'], c['t']) for c in E4['cues']] == [(1.6, 0.2), (1.6, 19.2)] and abs(E4['cues'][0]['hold'] - 18.0) < 1e-6 and '1 later island of work gets no move' in E4['note'],
       str([(c['zoom'], c['t'], c['hold']) for c in E4['cues']]))
    E5 = run(ev, (1280, 720), policy='establish-push')
    ok('establish-push: when no island takes a zoom under the budget nothing is proposed, and the lint says each one stays wide',
       E5['cues'] == [] and E5['moves_js'] == '' and [l['rule'] for l in E5['lint']] == ['stay wide'] * 3 and E5['note'] == ESTABLISH_NOTE + '.', str(E5['lint'])[:200])

    # ---- a locked film: highlights and scroll stops, never a push
    lev = sorted(ev + synthetic_scrolls(), key=lambda e: (e['t'], e['type']))
    L1, L2 = run(lev, (1920, 1080), policy='locked'), run(lev, (1920, 1080), policy='locked')
    HLS, STOPS = L1['highlights'], L1['scroll_stops']
    ok('locked: no camera cue at all', L1['cues'] == [] and L1['moves_js'] == '' and L1['policy'] == 'locked' and 'ladder' not in L1 and L1['budget']['level'] == 'ok')
    ok('locked: one highlight per island, in the order of the work', [h['id'] for h in HLS] == ['ev1', 'ev2', 'ev3'], str([h['id'] for h in HLS]))
    ok('locked: a typed field is a box on the field, a lone click a marker on its line, two clicks apart a box around them',
       [(h['kind'], h['r']) for h in HLS] == [('box', [860, 627, 420, 36]), ('mark', [60, 126, 240, 28]), ('box', [1628, 938, 84, 54])], str([(h['kind'], h['r']) for h in HLS]))
    ok('locked: a highlight starts 0.15 s before its island and is up for at least 2 s',
       abs(HLS[0]['t'] - 0.85) < 1e-6 and abs(HLS[1]['t'] - 11.85) < 1e-6 and abs(HLS[0]['until'] - 4.6) < 1e-6 and all(h['until'] - h['t'] >= 2.0 - 1e-6 for h in HLS), str([(h['t'], h['until']) for h in HLS]))
    ok('locked: one highlight at a time (each ends 0.35 s before the next starts)', all(a['until'] <= b['t'] - 0.35 + 1e-6 for a, b in zip(HLS, HLS[1:])))
    ok('locked: every rect lies inside the frame and says it is an estimate',
       all(h['r'][0] >= 0 and h['r'][1] >= 0 and h['r'][0] + h['r'][2] <= 1920 and h['r'][1] + h['r'][3] <= 1080 and h['rect'] == 'estimate' for h in HLS))
    ok('locked: scroll keys and scroll events become scroll stops, one per burst, parked 0.4 s after the last event',
       [(s['t'], s['y'], s['n']) for s in STOPS] == [(8.8, None, 2), (15.9, 760, 2), (22.9, None, 1)], str([(s['t'], s['y'], s['n']) for s in STOPS]))
    ok('locked: scroll keys are not attention points (they are, in the proposal of a film with no key)', L1['points'] == r1['points'] and len(L1['islands']) == 3 and run(lev, (1920, 1080))['points'] == r1['points'] + 2)
    ok('locked: the lint informs about stops with no position and holds no WARN or FAIL', [l['level'] for l in L1['lint']] == ['INFO', 'INFO'], str(L1['lint']))
    ok('locked: deterministic twice', json.dumps(L1, sort_keys=True) == json.dumps(L2, sort_keys=True))
    L3 = run(lev, (1920, 1080), rec_start=10.0, film_t0=30.0, policy='locked')
    ok('locked: film-time shift', abs(L3['highlights'][0]['t'] - (HLS[0]['t'] + 20.0)) < 1e-6 and abs(L3['scroll_stops'][0]['t'] - (STOPS[0]['t'] + 20.0)) < 1e-6)
    near = lambda t2: run([{'t': 1.0, 'x': 900, 'y': 640, 'type': 'down'}, {'t': t2, 'x': 200, 'y': 200, 'type': 'down'}], (1920, 1080), policy='locked')
    L5, L6 = near(2.2), near(2.5)
    ok('locked: a highlight the next one leaves under 1 s is a WARN (0.85 s here); one left with 1.15 s is not',
       [l['rule'] for l in L5['lint']] == ['short highlight'] and abs(L5['highlights'][0]['until'] - 1.7) < 1e-6 and L6['lint'] == [] and abs(L6['highlights'][0]['until'] - 2.0) < 1e-6, str(L5['lint']))
    edge = run([{'t': 1.0, 'x': 1915, 'y': 4, 'type': 'down'}], (1920, 1080), policy='locked')['highlights'][0]
    ok('locked: a click in a corner keeps its rect inside the frame', edge['r'] == [1680, 0, 240, 28], str(edge['r']))
    words = [(0.6, 'ask', 'Type', 1), (1.0, 'ask', 'the', 1), (1.4, 'ask', 'question', 1), (4.4, 'ask', 'send', 1), (11.6, 'nb', 'the', 1), (12.05, 'nb', 'notebook', 1), (13.5, 'nb', 'the', 2)]
    L4 = run(lev, (1920, 1080), policy='locked', words=words, clip='q')
    ok('locked: with the narration words a highlight is cued on the word spoken as it starts, and ends on the word spoken as it ends',
       L4['highlights'][0]['cue'] == ['ask', 'the', 1] and L4['highlights'][0]['until_cue'] == ['ask', 'send', 1] and L4['highlights'][1]['cue'] == ['nb', 'notebook', 1] and L4['highlights'][1]['until_cue'] == ['nb', 'the', 2],
       str([(h['cue'], h['until_cue']) for h in L4['highlights']]))
    js = L4['hl_js'].split('\n')
    ok('locked: hl_js is one line per highlight for the HL list of shots.js',
       len(js) == 3 and js[0].startswith("{ id: 'ev1', kind: 'box', r: [860, 627, 420, 36], cue: ['ask', 'the'], dt: -0.15, until: ['ask', 'send'] },") and '--find q ' in js[0]
       and "until: ['nb', 'the', 2]" in js[1] and "cue: ['<phase>', '<word>']" in L1['hl_js'], js[0])
    apos = run(lev, (1920, 1080), policy='locked', words=[(0.9, 'ask', "it's", 1), (4.4, 'ask', 'key\\', 1)], clip='q')['hl_js'].split('\n')[0]
    ok('locked: a word with an apostrophe or a backslash is written so that the pasted line still parses',
       "cue: ['ask', 'it\\'s'], dt: -0.15, until: ['ask', 'key\\\\'] }," in apos, apos)
    sj = L1['stops_js'].split('\n')
    ok('locked: stops_js are stops for FOOT.withScroll; a stop with no known position names a highlight to fill in, never a made-up y',
       len(sj) == 3 and sj[1].startswith('{ y: 760, at: 15.90 },') and sj[0].startswith("{ hl: '<highlight id>', at: 8.80 },") and 'y: 0' not in sj[0] and 'do not carry the page position' in sj[0], sj[0])
    mdl = storyboard_md_locked(HLS, STOPS, (1920, 1080))
    ok('locked: the storyboard fragment has one locked camera line per proposal and no push', mdl.count('- camera: locked:') == len(HLS) + len(STOPS) and 'PUSH' not in mdl and 'PULL' not in mdl)
    ok('cue_at / load_words: no words, no cue; a missing file is no words', cue_at([], 5.0) is None and cue_at(words, 0.2) is None and load_words('no_such_words.json', 'no_such_phases.json') == [])

    # ---- the policy is read from film.json, and the command line writes the matching file (a temporary folder, removed)
    tmp = tempfile.mkdtemp(prefix='camera_from_events_')
    try:
        evp, film, out = os.path.join(tmp, 'events.jsonl'), os.path.join(tmp, 'film.json'), os.path.join(tmp, 'camera_auto.json')
        with open(evp, 'w', encoding='utf-8') as f:
            f.write(json.dumps({'type': 'meta', 'source': [1920, 1080]}) + '\n' + '\n'.join(json.dumps(e) for e in lev) + '\n')

        def put(doc):
            with open(film, 'w', encoding='utf-8') as f:
                json.dump(doc, f)

        def cli(*args):
            err, said = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(said), contextlib.redirect_stderr(err):
                code = main(list(args))
            cli.err, cli.out = err.getvalue(), said.getvalue()   # what the run said on stderr (the usage checks) and printed (the summary)
            return code

        def read(p):
            with open(p, encoding='utf-8') as f:
                return f.read()
        put({'name': 'film'})
        ok('policy: a film.json with no product_camera, a missing file and an unknown value are no policy',
           policy_of(film) is None and policy_of(os.path.join(tmp, 'nope.json')) is None and policy_of(None) is None)
        cli(evp, '--film', film, '--out', out)
        plain = json.loads(read(out))
        ok('cli: a film with no key writes the camera cues, as before', plain == json.loads(json.dumps(run(lev, (1920, 1080)))) and 'policy' not in plain and '- camera: PUSH' in read(os.path.join(tmp, 'camera_auto.md')))
        put({'name': 'film', 'product_camera': 'locked'})
        ok('policy: locked is read from film.json, found beside the events file', policy_of(film) == 'locked' and find_film(None, evp) == film)
        code = cli(evp, '--out', out)
        lk, lmd = json.loads(read(out)), read(os.path.join(tmp, 'camera_auto.md'))
        ok('cli: on a locked film the file carries highlights and scroll stops, no cue, and the fragment no push',
           code == 0 and lk['policy'] == 'locked' and lk['cues'] == [] and len(lk['highlights']) == 3 and len(lk['scroll_stops']) == 3 and lmd.count('- camera: locked:') == 6 and 'PUSH' not in lmd)
        cli(evp, '--out', out, '--policy', 'none')
        ok('cli: --policy none asks for the proposal of a film with no key', json.loads(read(out)) == plain)
        put({'name': 'film', 'product_camera': 'establish-push'})
        code = cli(evp, '--out', out)
        ep, epmd, said = json.loads(read(out)), read(os.path.join(tmp, 'camera_auto.md')), json.loads(cli.out)
        ok('cli: an establish-push film gets one establish and one move, no pull-back, and the file says which policy it was written for',
           code == 0 and policy_of(film) == 'establish-push' and ep.get('policy') == 'establish-push' and len(ep['cues']) == 2 and all(c['zoom'] > 1.0 for c in ep['cues'])
           and ep['moves_js'].count('\n') == 1 and epmd.count('- camera:') == 2 and 'PULL' not in epmd, str([(c['t'], c['zoom']) for c in ep['cues']]))
        ok('cli: the summary of an establish-push film prints one line that says the zoom-pump rules refuse more; the fragment carries it too',
           said.get('policy') == 'establish-push' and said.get('note') == ep.get('note') and 'the zoom-pump rules' in said.get('note', '') and 'refuse more' in said.get('note', '')
           and ('<!-- ' + ep.get('note', '-')) in epmd, str(said.get('note')))
        cli(evp, '--out', out, '--policy', 'none')
        ok('cli: --policy none on an establish-push film asks for the proposal of a film with no key', json.loads(read(out)) == plain and 'note' not in json.loads(cli.out))
        cli(evp, '--out', out, '--policy', 'locked')
        ok('cli: --policy locked wins over film.json', json.loads(read(out)).get('policy') == 'locked')
        put({'name': 'film', 'product_camera': 'sideways'})
        ok('policy: a value that is not a policy is no policy', policy_of(film) is None)
        ok('cli: a --film that does not exist is a usage error', cli(evp, '--film', os.path.join(tmp, 'missing.json'), '--out', out) == 2)
        wj, pj = os.path.join(tmp, 'film_words.json'), os.path.join(tmp, 'film_phases.json')
        with open(wj, 'w', encoding='utf-8') as f:
            json.dump({'ask': [{'w': 'Type', 't': 0.6}, {'w': "it's", 't': 1.0}, {'w': 'send.', 't': 4.4}]}, f)
        with open(pj, 'w', encoding='utf-8') as f:
            json.dump({'phases': [{'name': 'ask', 'start': 0.0, 'dur': 9.0}]}, f)
        code = cli(evp, '--out', out, '--policy', 'locked', '--words', wj, '--phases', pj, '--clip', 'q')
        ok('cli: --words and --phases name the narration word of each highlight in the pasted line',
           code == 0 and "cue: ['ask', 'it\\'s'], dt: -0.15, until: ['ask', 'send'] }," in json.loads(read(out))['hl_js'], json.loads(read(out))['hl_js'].split('\n')[0])
        ok('cli: --words without --phases (or the reverse) is a usage error', cli(evp, '--out', out, '--words', wj) == 2 and 'go together' in cli.err and cli(evp, '--out', out, '--phases', pj) == 2)
        ok('cli: a words file that does not exist is a usage error that names the file',
           cli(evp, '--out', out, '--words', os.path.join(tmp, 'none.json'), '--phases', pj) == 2 and 'no such file' in cli.err and 'none.json' in cli.err)
        ok('cli: two files that hold no narration word are a usage error, not a proposal with placeholders',
           cli(evp, '--out', out, '--words', film, '--phases', pj) == 2 and 'no narration word read' in cli.err)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    ok('the temporary folder is removed', not os.path.exists(tmp))
    passed = all(c['ok'] for c in checks)
    print(json.dumps({'PASS': passed, 'checks': checks, 'cues': cues, 'moves_js': r1['moves_js'], 'md': md, 'locked': {'hl_js': L4['hl_js'], 'stops_js': L1['stops_js'], 'md': mdl},
                      'seconds': round(time.time() - t0, 2)}, indent=1))
    return 0 if passed else 1


# ---------------------------------------------------------------- CLI
def main(argv=None):
    ap = argparse.ArgumentParser(description='Propose camera cues (shots.js moves + storyboard lines) from click/typing events. JSON in / JSON out.')
    ap.add_argument('events', nargs='?', help='events.jsonl from record_events.py (aligned) or cursor_track.py')
    ap.add_argument('--out', help='camera_auto.json (default beside the events)')
    ap.add_argument('--md', help='storyboard fragment path (default: <out>.md)')
    ap.add_argument('--source', help='WxH of the recording (default: the events meta "source", else 1920x1080)')
    ap.add_argument('--max-upsample', type=float, default=RULES['warn_upsample'], help='largest allowed upsample (default 1.6 = warn line; 2.0 = fail line)')
    ap.add_argument('--rec-start', type=float, default=0.0, help='recording time shown at --film-t0')
    ap.add_argument('--film-t0', type=float, default=0.0, help='film time at which recording time --rec-start is shown')
    ap.add_argument('--clip-end', type=float, help='recording time where the shot ends (suppresses a pull-back in the last 1.5 s; on an establish-push film the last pose holds until then)')
    ap.add_argument('--film', help='film.json to read "product_camera" from (default: beside the events file, in its parent folder, or in the working folder)')
    ap.add_argument('--policy', choices=POLICIES + ('none',), help='the camera policy, instead of the one in film.json (none: a film with no key)')
    ap.add_argument('--words', help='vo/<name>_words.json; with --phases, a locked proposal names the narration word of each highlight')
    ap.add_argument('--phases', help='vo/<name>_phases.json or out/timeline.json: the phase starts on the film clock')
    ap.add_argument('--clip', default='<clip>', help='the clip the proposal is for (written into the pasted lines of a locked proposal)')
    ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest()
    if not a.events:
        ap.print_help()
        return 2
    if not os.path.exists(a.events):
        print('no such file: ' + a.events, file=sys.stderr)
        return 2
    if a.film and not os.path.exists(a.film):
        print('no such file: ' + a.film, file=sys.stderr)
        return 2
    if bool(a.words) != bool(a.phases):                   # the words of each phase, and where each phase starts: one needs the other
        print('--words and --phases go together (vo/<name>_words.json and vo/<name>_phases.json)', file=sys.stderr)
        return 2
    for p in (a.words, a.phases):
        if p and not os.path.exists(p):
            print('no such file: ' + p, file=sys.stderr)
            return 2
    policy = (None if a.policy == 'none' else a.policy) if a.policy else policy_of(find_film(a.film, a.events))
    meta, ev = read_events(a.events)
    if a.source:
        source = tuple(int(v) for v in a.source.lower().split('x'))
    else:
        source = tuple(meta.get('source') or meta.get('screen') or (1920, 1080))
    words = load_words(a.words, a.phases) if (a.words and a.phases) else None
    if a.words and not words:                             # two files that hold no word on the film clock: say so, do not write placeholders
        print('no narration word read from %s and %s (expected {"<phase>": [{"w", "t"}]} and {"phases": [{"name", "start"}]})' % (a.words, a.phases), file=sys.stderr)
        return 2
    rep = run(ev, source, a.max_upsample, a.rec_start, a.film_t0, a.clip_end, policy=policy, words=words, clip=a.clip)
    locked = rep.get('policy') == 'locked'
    out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.events)), 'camera_auto.json')
    os.makedirs(os.path.dirname(os.path.abspath(out)) or '.', exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        json.dump(rep, f, indent=1, sort_keys=True)
    md = a.md or os.path.splitext(out)[0] + '.md'
    with open(md, 'w', encoding='utf-8') as f:
        f.write(storyboard_md_locked(rep['highlights'], rep['scroll_stops'], source) if locked else storyboard_md(rep['cues'], source, rep.get('note')))
    findings = [l for l in rep['lint'] if l['level'] in ('WARN', 'FAIL')]
    summary = {'out': out, 'md': md, 'points': rep['points'], 'islands': len(rep['islands']), 'cues': len(rep['cues']),
               'budget': rep['budget'], 'findings': findings}
    if locked:                                   # a locked film: say what was proposed in place of the cues
        summary.update({'policy': 'locked', 'highlights': len(rep['highlights']), 'scroll_stops': len(rep['scroll_stops'])})
    elif rep.get('note'):                        # an establish-push film: one line on what the zoom-pump rules leave room for
        summary.update({'policy': rep['policy'], 'note': rep['note']})
    print(json.dumps(summary, indent=1))
    return 1 if findings else 0


if __name__ == '__main__':
    sys.exit(main())
