# -*- coding: utf-8 -*-
"""shot_edges_gate.py - clean shot ends, steady brightness, no dead air.  (qa_film.py plug-in, v5.3)

Three rows, all measured on the finished film. The film is decoded once at 160x90 (every frame: mean and deviation of
luma, the mean change from the frame before, the share of 10 px cells that changed); the rows share that pass.

  shot edges     the first and the last settled frame of every footage shot (two frames at each end), and the frames
                 inside declared dissolve windows:
                   loading line   a recognised line that starts with one of `loading_terms` and carries at most three
                                  more words ("Loading orders", "Please wait", "Thinking..."), and that is NOT on the
                                  same shot one second further in. A label that belongs to the page ("Working capital",
                                  a panel called "Loading dock") is on both frames and is left alone. A phrase listed
                                  in `shot_edges.always` fails wherever a line starts with it, with no comparison.
                                  With burned-in captions the caption lane is not read: it is the narration.
                                  On a still or a page that the kit scrolls inside that second (the `windows.scroll`
                                  rows of out/camera_curves.json) the comparison frame is one on which the page is
                                  parked as on the end frame: the frame on which the last step lands before the end,
                                  the frame on which the first step starts after the start. A label that a step
                                  brings into view was on the page all along. A step that runs right up to the end
                                  frame leaves nothing to compare with: that end is not judged, and a note names
                                  it. A recording that scrolls by itself (a seq clip) is compared one second further
                                  in as before: a label that comes into view there is reported, and
                                  `shot_edges.allow` with a reason clears it.
                   spinner        on shots that play real frames (seq clips): tools/idle_detect.py analyses the first and
                                  the last 3 s of the shot; a spinner or progress span that reaches the edge fails. A
                                  spinner needs about a second of turning inside the shot to be recognised.
                   blank          a flat plate: luma deviation under 5 levels and less than 40 levels between the
                                  brightest and the darkest spot (a night shot with a few lights is not blank). The
                                  whole frame is measured: an empty panel inside the product's own chrome is not blank.
                   frozen         camera footage that opens or closes on a held frame (a clip shorter than its slot):
                                  the first or last 4 frames are identical while the rest of the shot moves. Both
                                  are measured on the shot itself. A frame pair changes when it moves by 0.1 level
                                  or more; a frame is held when it moves by less than a quarter of the median of
                                  those changes (never more than 0.3) and no 10 px cell changes; a shot that holds
                                  as many frames somewhere in its middle is not judged. Camera footage is a clip
                                  marked `broll` in clips.json of which half the frame pairs change, or an unmarked
                                  clip whose picture has no ground colour (a photograph) and of which 80 % of the
                                  frame pairs change in half of the picture or more. A product recording is left
                                  alone: a page that scrolls and parks before its cut ends as it should.
                                  Inside a dissolve: a repeated frame in the middle half of a window that changes the
                                  picture.
                 "Settled" means outside the seam window that owns the shot's start or end: a shot that leaves through
                 a seam is read on the last frame before the window opens. A shot marked `time_lapse: true` shows a
                 wait on purpose: a working state on its FIRST frame is not judged, its last frame is (the mark is read
                 from out/timeline.json or out/camera_curves.json). Without a text engine the loading-line test is
                 skipped with a `warn:`; the other checks still run. A film that cannot be decoded, or that ends before
                 one of its footage shots does, FAILS the row.
                 And every frame of the film, its first and last second included, for a change of picture:
                   picture cut    a frame whose mean change from the frame before is 5 levels or more and at least
                                  2.5 times the change on either side of it (the frame before and the frame after;
                                  two frames each way at 50 or 60 frames a second, where 25 or 30 frame material is
                                  shown twice; at any rate a frame that repeats the one before it is stepped over,
                                  so that footage shown two or three times a frame, such as footage at half speed,
                                  is not a row of cuts). It is full-frame when 60 % of the 10 px cells change. A
                                  full-frame cut strictly inside a shot whose clip is marked `broll`, at a time
                                  that is not a declared cut, join or seam window, FAILS: "the footage changes
                                  picture inside the shot" (a footage window that crosses a cut of its source).
                                  Inside any other footage shot the same event is taken for the product's own (a
                                  page that navigates) and is noted. In the first and last `seam_edges` seconds
                                  only the film's own fade is left out: a change next to which the deviation rises
                                  on every frame from a flat frame, or falls on every frame to one, that flat
                                  frame no more than 4 frames away (at 30 frames a second). A change of picture
                                  under a longer fade is a cut like any other.
                   short shot     a picture that is on screen for less than 0.6 s (18 frames at 30 fps): two
                                  full-frame cuts that close together, or one that close to the film's first or
                                  last frame. Part of the failure above when one of its cuts is an undeclared cut
                                  inside marked camera footage. Noted when both of its ends are the product's own
                                  changes inside one recording (a page that scrolls in steps, a page that flashes
                                  by). A `warn:` in every other case: both cuts declared, or an undeclared one
                                  next to a declared cut or a film end, or inside camera footage that is not
                                  marked (known by its picture, as for the frozen check).
                 Declared means: a cut of out/timeline.json, a seam or join window, a shader window, a reveal, a sync
                 point, and the boundary at which one footage shot ends where the next one starts (also when the
                 timeline lists no cut there; not when the incoming shot is marked `seam`, a hand-off inside one take).
  luma steps     the per-frame mean luma of the whole film:
                   pop    one frame that differs from both neighbours by 6 levels or more, the neighbours agreeing
                   step   a change of 10 levels or more between two frames, with less than 40 % of it on either side
                          (a frame that repeats the one before it is stepped over, as for the picture cut)
                   dip    luma that falls 10 levels or more under both the half second before and the half second after
                 Not judged: frames inside declared seam windows, at declared cuts (the boundary of two footage shots
                 that abut is one), reveals and sync points (one frame of slack), the first and last `seam_edges`
                 seconds of the film, and `luma_steps.allow`.
                 A declared DISSOLVE window is judged, and a dip is read in its own way there. The frames inside the
                 window are held against its two ends only: the outgoing picture on the frame that is on screen
                 when the window opens (the last frame drawn at or before its start), and the incoming picture on
                 the first frame drawn at or after its end (for a ledger dissolve the frame of its cut). A frame
                 10 levels or more (`dip`) darker than the darker of the two is a dip, "darker than both sides": a
                 dissolve that dims through the ground colour. A frame as far lighter than the lighter of the two is
                 a `peak` and is reported the same way: the same fault over a light ground. An honest dissolve runs
                 from the one level to the other and gives neither, however far apart the two pictures are. A frame
                 inside the window that is declared (a sync point, a reveal, `luma_steps.allow`) is not held
                 against the ends. Outside the window a shot is held against its own frames: the half second of a
                 dip stops at the end of the window on that side. So what the incoming shot does after the cut (a
                 page that brightens while it settles) is that shot's own change and is judged as in any shot, and
                 so is what the outgoing shot does before the window opens. For a pop or a step the cut that ends
                 the window, or lies inside it, is judged with the window: a card that fades to the ground before
                 the next shot appears on the cut is a dip inside the window and a step on the frame of the cut.
                 One thing is not held against an end frame: the step of the mix next to it. The frame before the
                 cut is one step of the mix away from the frame of the cut, so the frame of the cut is a pop only
                 when it differs from that neighbour by more than the dissolve's own step, or the other way (one
                 frame of the ground on the cut is). A pop or a step is "inside the dissolve" from the frame on
                 screen when the window opens to the frame on which it ends.
                 Where it counts: on a still or a page shot, and on a hand-off between two footage shots that is not
                 a declared cut, every finding fails. Inside a product recording that plays real frames the change is
                 the product's own and is only noted. Inside camera footage that plays real frames (a clip marked
                 `broll`) a pop or a step fails, and a dip is noted. On a recreated card a pop fails; a step or a dip
                 is a `warn:` (a step fails when film.json `register` is "boardroom"). A finding inside a dissolve
                 window fails whatever it sits on. With `register: "showreel"` nothing fails.
  wordless hold  every gap between two narration phases (end of one phase's audio to the start of the next) is listed.
                 With no music bed (film.json `bed`), a gap over 2.0 s warns and a gap over 2.5 s fails, unless it is
                 declared: `"silent": "<reason>"` on the phase before it in vo_script.py, or a `wordless_hold.allow`
                 window. The declarations are read from ctx['phases'] and from vo_script.py itself, so they are seen
                 whichever keys the caller keeps on its phase rows.

Dissolve windows: a ledger row in out/timeline.json whose technique or type names a dissolve (dissolve, crossfade,
timeskip; shader rows excluded), and the windows listed in qa.json `shot_edges.dissolves`.

qa.json (a row runs when one of its blocks is present, or when film.json carries `product_camera`; `false` switches a
row off; with neither, the row passes as 'not configured - skipped'. `"loading_terms": false` or `[]` switches off the
loading-line test only):
    "loading_terms": ["loading", "working", "thinking", "please wait"],
    "shot_edges":    {"dissolves": [[t0, t1]], "allow": [[t0, t1, "reason"]], "always": ["loading workspace"],
                      "spinner": true, "blank_sd": 5.0, "blank_span": 40, "freeze_frames": 4, "max_ocr_frames": 120,
                      "cut": 5.0, "cut_ratio": 2.5, "cut_share": 0.6, "short_shot": 0.6, "backend": "auto"},
    "luma_steps":    {"step": 10, "pop": 6, "dip": 10, "dip_window": 1.0, "allow": [[t0, t1, "reason"]]},
    "wordless_hold": {"warn": 2.0, "fail": 2.5, "allow": [[t0, t1, "reason"]]}

Every finding in full: out/qa/shot_edges.json (with every picture cut and short shot), out/qa/luma_steps.json (with the
luma of every frame), out/qa/wordless_hold.json.

The standalone scan (--luma) reads no timeline, so nothing is declared and nothing is judged. It reads the film's own
frame rate with ffprobe, prints it, and lists every picture cut (`cut`), every short shot, every pop, step and dip. A
luma step on the frame of a picture cut is that cut's line. A dip whose fall or rise is one frame's (it begins or ends on
a step or a cut) is part of that line. A dip whose lowest frame is blank is a fade through a flat frame and is listed
whatever its depth. The windows counted in frames (the dip half-window, the short shot, the reach of the film's own
fade) follow the frame rate.

    python gates/shot_edges_gate.py --selftest               synthetic films in a temporary folder
    python gates/shot_edges_gate.py <project> [film.mp4]     run the three rows on a project
    python gates/shot_edges_gate.py --luma <film.mp4>        list the cuts, short shots, pops, steps and dips of any film
    exit: --selftest and a project run 0 pass, 1 findings. --luma 0 when the listing is printed, whatever it lists (it
    is a listing to read, not a verdict), 1 when the film cannot be read. 2 usage.
"""
import difflib, io, json, math, os, re, subprocess, sys, time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import edge_gate as EG

GATE_NAMES = ['shot edges', 'luma steps', 'wordless hold']
TERMS = ['loading', 'working', 'thinking', 'please wait']
D_EDGES = {'dissolves': [], 'allow': [], 'always': [], 'spinner': True, 'spinner_window': 3.0, 'inset': 1.0, 'blank_sd': 5.0, 'blank_span': 40.0,
           'freeze_frames': 4, 'max_ocr_frames': 120, 'slow_ms': 10000, 'slow_frames': 12, 'backend': 'auto',
           'cut': 5.0, 'cut_ratio': 2.5, 'cut_share': 0.6, 'short_shot': 0.6}
D_LUMA = {'step': 10.0, 'pop': 6.0, 'dip': 10.0, 'dip_window': 1.0, 'allow': []}
D_HOLD = {'warn': 2.0, 'fail': 2.5, 'allow': []}
MOVES = 0.1                               # the held-frame test: a frame pair that changes at all moves by this many levels or more
FLAT_DIP = 1.0                            # the standalone listing: a flat frame this far under both of its shoulders is a fade through it
FADE_REACH = 4                            # the film's own fade: its flat frame lies within this many frames (at 30 a second) of a step that stands alone
TWIN = 0.2                                # a frame repeats the one before it when it changes by less than this share of the change beyond it
SPREAD = 0.1                              # ... and that change reaches this share of the picture, as the movement of footage does (measured: 0.16 and up)
CAP_CROP = 0.82                          # a burned-in caption lane changes every word: measure above it (as qa_film.py does)
DISSOLVE = re.compile(r'dissolve|cross-?fade|xfade|time-?skip', re.I)
ELLIPSIS, BULLET = chr(0x2026), chr(0x2022)
SKIP = 'not configured - skipped (%s in qa.json, or film.json product_camera, switches it on)'
HINT_EDGES = ('start the shot after the page has settled and end it before the product starts to load; take camera footage from one take of its source; '
              'a deliberate case goes in qa.json shot_edges.allow with a reason')
HINT_LUMA = 'fade it, or put the change on a declared cut or seam; a deliberate case goes in qa.json luma_steps.allow with a reason'
HINT_HOLD = 'shorten the pause, start the next line earlier, or declare the hold ("silent" on the phase in vo_script.py, or qa.json wordless_hold.allow)'


# ---------------------------------------------------------------- the film, read once
_SCANS = {}


def scan(film, crop=None, w=160, h=90):
    """{n, mean, sd, span, diff, active}: one number per frame for the whole film. span is brightest minus darkest,
    diff[k] the mean absolute change from frame k-1 to k (grey levels), active[k] the share of 10 px cells whose mean
    change is over 1.5."""
    st = os.stat(film)
    key = (os.path.abspath(film), st.st_mtime_ns, st.st_size, crop)
    if key in _SCANS:
        return _SCANS[key]
    hh = int(round(h * crop)) if crop else h
    vf = ('crop=iw:ih*%.3f:0:0,' % crop if crop else '') + 'scale=%d:%d:flags=area,format=gray' % (w, hh)
    gh, gw, n = hh // 10, w // 10, w * hh
    S = None
    for sync in (['-fps_mode', 'passthrough'], ['-vsync', '0']):          # the second spelling is for an ffmpeg older than 5.1
        mean, sd, span, diff, act, prev = [], [], [], [], [], None
        p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', film, '-an', '-sn', '-vf', vf] + sync + ['-f', 'rawvideo', '-'],
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        while True:
            buf = p.stdout.read(n)
            if len(buf) < n:
                break
            f = np.frombuffer(buf, dtype=np.uint8).reshape(hh, w).astype(np.int16)
            mean.append(float(f.mean())); sd.append(float(f.std())); span.append(float(f.max() - f.min()))
            if prev is None:
                diff.append(0.0); act.append(0.0)
            else:
                d = np.abs(f - prev)
                diff.append(float(d.mean()))
                act.append(float((d[:gh * 10, :gw * 10].reshape(gh, 10, gw, 10).mean(axis=(1, 3)) > 1.5).mean()))
            prev = f
        p.stdout.close(); p.wait()
        S = {'n': len(mean), 'mean': np.array(mean), 'sd': np.array(sd), 'span': np.array(span), 'diff': np.array(diff), 'active': np.array(act)}
        if S['n']:
            break
    _SCANS.clear()
    _SCANS[key] = S
    return S


def is_blank(S, k, cfg):
    """a flat plate: almost no deviation and no bright or dark detail (a night shot with a few lights is not blank)."""
    return S['sd'][k] < float(cfg['blank_sd']) and S['span'][k] < float(cfg['blank_span'])


def grab(film, k, fps):
    """frame k of the film as a PIL image (seeking half a frame early makes frame k the first one decoded)."""
    from PIL import Image
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.4f' % max(0.0, (k - 0.5) / fps), '-i', film, '-frames:v', '1',
                        '-f', 'image2pipe', '-vcodec', 'bmp', '-'], capture_output=True)
    if not r.stdout:
        return None
    try:
        return Image.open(io.BytesIO(r.stdout)).convert('RGB')
    except Exception:
        return None


def kf(t, fps):
    """index of the first frame drawn at or after t."""
    return int(math.ceil(t * fps - 1e-6))


def film_fps(film):
    """(frames per second, note): the film's own frame rate as ffprobe reports it for the first video stream, the average
    rate first. (30.0, why) when it cannot be read; the note also says when the frame times of the film are not even."""
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=avg_frame_rate,r_frame_rate', '-of', 'json', film],
                           capture_output=True, text=True, timeout=120)
        st = (json.loads(r.stdout or '{}').get('streams') or [{}])[0]
    except (OSError, ValueError, IndexError, subprocess.SubprocessError) as e:
        return 30.0, 'the frame rate could not be read (ffprobe: %s), 30 assumed' % type(e).__name__
    got = []
    for key in ('avg_frame_rate', 'r_frame_rate'):
        num, _, den = str(st.get(key) or '').partition('/')
        try:
            v = float(num) / float(den or 1)
        except (ValueError, ZeroDivisionError):
            continue
        if 1.0 <= v <= 1000.0:
            got.append(v)
    if not got:
        return 30.0, 'the frame rate could not be read (ffprobe names none), 30 assumed'
    uneven = len(got) == 2 and abs(got[0] - got[1]) > 0.01 * got[1]
    return got[0], ('the frame times of this film are not even: the times below are frame number / average rate' if uneven else None)


# ---------------------------------------------------------------- a change of picture
def _fade(S, k, cfg, opening, near=FADE_REACH):
    """True when the change into frame k belongs to the film's own fade. Opening: walking back from k the luma deviation
    falls on every frame down to a flat frame (the picture came up from it). Closing: walking on from k it falls on every
    frame down to a flat frame. A hard cut out of, or into, a flat frame is the shortest such fade.

    The flat frame has to lie within `near` frames of k. A frame can only stand alone inside a fade that is steep, and
    a steep fade is a short one: its flat frame is a few frames away. A fade of half a second moves by a little on
    every frame, so a frame that stands alone in the middle of it is not the fade: it is a change of picture under the
    fade (a footage window that crosses a cut of its source while the film fades in), and it is kept."""
    sd, n = S['sd'], len(S['sd'])
    if opening:
        j = k - 1
        while j >= 0 and k - j <= near and sd[j] < sd[j + 1]:
            if is_blank(S, j, cfg):
                return True
            j -= 1
        return False
    j = k
    while j < n and j - k < near and sd[j] < sd[j - 1]:
        if is_blank(S, j, cfg):
            return True
        j += 1
    return False


def _beyond(C, S, k, way, ratio):
    """for the two 'stands alone' tests (a picture cut, a luma step): the change that lies beyond the repeated frames on
    one side of frame k (way -1: before it, +1: after it), read from the series C; 0.0 when the frames on that side do
    not repeat. S is the scan: its picture change (`diff`) and the share of the picture that changes (`active`) decide
    what repeats.

    Material that is shown two or three times a frame (footage slowed down by repeating frames, a 15-frame recording
    in a 30-frame film, a 30-frame film played at 60) changes on one frame and repeats on the next one or two. A repeat
    shows no change of its own, and against it any movement would stand alone. The side is read as repeating when
      - the one or two frames next to k change by less than TWIN of the change beyond them, and
      - that change is ordinary movement: the next change beyond it, after no, one or two repeats, is alike (neither
        is `ratio` times the other), and both reach SPREAD of the picture.
    The second condition keeps two things in view. A picture that is on screen for two or three frames: the cut at
    its other end stands alone against what follows it, so it is not read as movement and the frames between are not
    read as repeats. And marks that land one after the other on a still card, two or three frames apart: each of them
    changes a small part of the picture, which is not what repeated footage does."""
    D, A = S['diff'], S['active']
    n = len(D)

    def changes(j, gaps):
        """the frames that may hold the next change when `gap` repeats start at frame j, nearest first."""
        for gap in gaps:
            c = j + way * gap
            if not 0 < c < n:
                return
            if D[c] > 0 and A[c] >= SPREAD and all(D[j + way * i] < TWIN * D[c] for i in range(gap)):
                yield c
    for c1 in changes(k + way, (1, 2)):
        if any(max(D[c1], D[c2]) <= ratio * min(D[c1], D[c2]) for c2 in changes(c1 + way, (0, 1, 2))):
            return float(C[c1])
    return 0.0


def picture_cuts(S, cfg=None, fps=30, edge=1.0):
    """[{k, size, share, full, luma}] the frames on which the picture changes at once: the mean change from the frame
    before (S['diff']) is `cut` levels or more and at least `cut_ratio` times the change on either side of it. `full`
    says the change reaches `cut_share` of the picture or more (S['active']); `luma` is the change of mean luma. The
    whole film is read. In its first and last `edge` seconds only the film's own fade is left out (_fade).

    "Either side" is the frame before and the frame after at up to 44 frames a second. At 50 or 60 it is two frames
    each way: a film at that rate made from 25 or 30 frame material shows every frame twice, so every second change is
    nil, and against a nil neighbour any movement would count as a cut. At every rate a frame that repeats the one
    before it is stepped over (_beyond), for the same reason: footage at half speed in a 30-frame film repeats too."""
    cfg = cfg or D_EDGES
    D, A, L = S['diff'], S['active'], S['mean']
    n = len(D)
    lo, ratio, share = float(cfg['cut']), float(cfg['cut_ratio']), float(cfg['cut_share'])
    ends = int(round(edge * fps))
    reach = max(1, int(round(fps / 30.0)))                               # frames on either side: one up to 44 frames a second, two at 50 and 60
    near = max(2, int(round(FADE_REACH * fps / 30.0)))                   # how far from a flat frame a step of the film's own fade can stand
    out = []
    for k in range(1, n):
        side = max(float(D[max(0, k - reach):k].max()), float(D[k + 1:k + 1 + reach].max()) if k + 1 < n else 0.0)
        if D[k] < lo or D[k] < ratio * side:
            continue
        if D[k] < ratio * max(_beyond(D, S, k, -1, ratio), _beyond(D, S, k, 1, ratio)):
            continue                                                     # the frames beside it repeat: it is the movement of footage shown twice
        if (k <= ends and _fade(S, k, cfg, True, near)) or (k >= n - ends and _fade(S, k, cfg, False, near)):
            continue
        out.append({'k': k, 'size': float(D[k]), 'share': float(A[k]), 'full': bool(A[k] >= share), 'luma': float(L[k] - L[k - 1])})
    return out


def short_shots(cuts, n, limit):
    """[{k0, k1, ends, edge}] the pictures that are on screen for fewer than `limit` frames: between two full-frame
    picture cuts, or between one and the film's first or last frame (`edge` then says which). `ends` holds the cut, or
    the two cuts, that bound it."""
    full = [c for c in cuts if c['full']]
    out = []
    if full and full[0]['k'] < limit:
        out.append({'k0': 0, 'k1': full[0]['k'], 'ends': [full[0]], 'edge': 'first'})
    for a, b in zip(full, full[1:]):
        if b['k'] - a['k'] < limit:
            out.append({'k0': a['k'], 'k1': b['k'], 'ends': [a, b], 'edge': None})
    if full and n - full[-1]['k'] < limit:
        out.append({'k0': full[-1]['k'], 'k1': n, 'ends': [full[-1]], 'edge': 'last'})
    return out


# ---------------------------------------------------------------- what the project declares
def crop_of(ctx):
    cap = (ctx.get('cfg') or {}).get('captions') or {}
    return CAP_CROP if (cap.get('config') and cap.get('burn') is not False) else None


def windows(ctx):
    """[{id, cut, t0, t1, dissolve}] the declared seam windows: every ledger row of out/timeline.json plus the dissolves
    listed in qa.json shot_edges.dissolves. A row with a time that is not a finite number (NaN or infinite, in a
    timeline or a qa.json edited by hand) has no frames: it is left out, and the film is judged without it."""
    tl = ctx.get('timeline') or {}
    out = []
    for r in tl.get('seams') or []:
        if not isinstance(r, dict) or not isinstance(r.get('cut'), (int, float)):
            continue
        c = float(r['cut'])
        t0 = float(r['t0']) if isinstance(r.get('t0'), (int, float)) else c
        t1 = float(r['t1']) if isinstance(r.get('t1'), (int, float)) else c
        if r.get('type') == 'gl' and t0 == c and t1 == c:               # a shader row that carries dur/split instead of a window
            d, s = float(r.get('dur', 0.3)), float(r.get('split', 0.5))
            t0, t1 = c - d * s, c + d * (1 - s)
        if not (math.isfinite(c) and math.isfinite(t0) and math.isfinite(t1)):
            continue                                                     # no frame arithmetic on a time that is not a finite number
        name = '%s %s' % (r.get('type', 'cut'), r.get('technique', ''))
        out.append({'id': str(r.get('id', 'seam')), 'cut': c, 't0': min(t0, c), 't1': max(t1, c),
                    'dissolve': r.get('type') != 'gl' and bool(DISSOLVE.search(name))})
    se = (ctx.get('qa') or {}).get('shot_edges')
    rows = se.get('dissolves') if isinstance(se, dict) else None
    for w in rows if isinstance(rows, (list, tuple)) else []:
        if _window(w) and w[1] > w[0] and math.isfinite(w[0]) and math.isfinite(w[1]):     # a malformed row is the shot edges row's finding
            a, b = float(w[0]), float(w[1])
            out.append({'id': 'dissolve %.2f-%.2f' % (a, b), 'cut': (a + b) / 2.0, 't0': a, 't1': b, 'dissolve': True})
    return sorted(out, key=lambda w: (w['t0'], w['t1']))


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _window(w):
    """True for a qa.json window row [t0, t1, ...] with two numbers, t1 not before t0."""
    return isinstance(w, (list, tuple)) and len(w) >= 2 and _num(w[0]) and _num(w[1]) and w[1] >= w[0]


def _bad_windows(block, name, keys):
    """a sentence naming the window list of a qa.json block that is not [[t0, t1, "reason"], ...], or None."""
    for k in keys:
        rows = (block or {}).get(k)
        if rows is not None and not (isinstance(rows, (list, tuple)) and all(_window(w) for w in rows)):
            return 'qa.json %s.%s: each row is [t0, t1%s] in film seconds, t1 not before t0' % (name, k, '' if k == 'dissolves' else ', "reason"')
    return None


def film_edge(ctx):
    """seconds at each end of the film that are not read (qa.json `seam_edges`, the key the seam gate uses; 1.0 when it is
    absent or not a number)."""
    v = (ctx.get('qa') or {}).get('seam_edges', 1.0)
    return float(v) if _num(v) and v >= 0 else 1.0


def shot_rows(ctx, wins, n, fps, edge):
    """the footage shots with their frame ranges: ks..kz as cut, ka..ke settled (outside the seam windows that own the
    shot's two ends and outside the film's first and last `edge` seconds)."""
    dur = n / float(fps)
    rows = []
    for s in EG.footage_shots(ctx):
        info = EG.clip_info(ctx, s['clip'])
        th, te = s['t0'], min(s['t1'], dur)
        for w in wins:
            if abs(w['cut'] - s['t0']) <= 0.05 or w['t0'] <= s['t0'] <= w['t1']:
                th = max(th, w['t1'])
            if abs(w['cut'] - s['t1']) <= 0.05 or w['t0'] <= s['t1'] <= w['t1']:
                te = min(te, w['t0'])
        th, te = max(th, edge), min(te, dur - edge)
        kind = info['kind'] or ('seq' if s.get('play') else None)
        rows.append(dict(s, kind=kind, broll=info['broll'], ks=max(0, kf(s['t0'], fps)), kz=min(n, kf(s['t1'], fps)),
                         ka=max(0, kf(th, fps)), ke=min(n, kf(te, fps))))
    return rows


def _not_numbers(cfg, block, keys):
    """a sentence naming the keys of a qa.json block that are not numbers of 0 or more, or None."""
    bad = [k for k in keys if not _num(cfg.get(k)) or cfg.get(k) < 0]
    return 'qa.json %s: %s must be %s, 0 or more' % (block, ', '.join(bad), 'a number' if len(bad) == 1 else 'numbers') if bad else None


def _allowed(t0, t1, allow):
    """the reason of the first allow window [a, b, reason] that overlaps [t0, t1], else None."""
    for w in allow if isinstance(allow, (list, tuple)) else []:
        if _window(w) and float(w[0]) <= t1 and float(w[1]) >= t0:
            return str(w[2]) if len(w) > 2 and w[2] else 'no reason given'
    return None


# ---------------------------------------------------------------- shot edges: loading lines
def term_patterns(terms):
    """[(term, regex)]: the term at the start of a line, whole words, tolerant of the engine's l/1/I, o/0, s/5 mix-ups."""
    try:
        import spec_gate as SG
        mix = dict(SG.CONFUSE)
    except Exception:
        mix = {}
    out = []
    for term in terms or []:
        t = ' '.join(term.lower().split()) if isinstance(term, str) else ''
        if t:
            body = r'\s+'.join(''.join(mix.get(ch, re.escape(ch)) for ch in word) for word in t.split(' '))
            out.append((t, re.compile(r'^\W*' + body + r'(?![^\W_])', re.I)))
    return out


def loading_lines(segs, pats):
    """[(term, regex, segment)] lines that read as a loading or working message: the line starts with a term and
    carries at most three more words."""
    out = []
    for s in segs or []:
        if not isinstance(s, dict) or not isinstance(s.get('text'), str):
            continue
        txt = s['text'].replace(ELLIPSIS, '...')
        for term, pat in pats:
            m = pat.match(txt)
            if m and len(re.findall(r'[^\W_]+', txt[m.end():])) <= 3:
                out.append((term, pat, s))
                break
    return out


def _alnum(s):
    return ''.join(ch for ch in str(s).lower() if ch.isalnum())


def also_on(hit, pat, segs):
    """True when the line is on another frame of the shot too, so it belongs to the page and is not a passing state:
    the same words (four characters in five), or a line that starts with the same term on the same row from the same
    left edge (a line that is being typed or grows)."""
    key = _alnum(hit.get('text') or '')
    hb = hit.get('box')
    for s in segs or []:
        if not isinstance(s, dict):
            continue
        k2 = _alnum(s.get('text') or '')
        if key and k2 and (key == k2 or difflib.SequenceMatcher(None, key, k2).ratio() >= 0.8):
            return True
        b = s.get('box')
        if pat is not None and hb and b and pat.match(str(s.get('text') or '').replace(ELLIPSIS, '...')):
            rows = min(hb[1] + hb[3], b[1] + b[3]) - max(hb[1], b[1])
            if rows >= 0.5 * min(hb[3], b[3]) and abs(b[0] - hb[0]) <= 2 * max(hb[3], b[3]):
                return True
    return False


class Reader(object):
    """reads the text of film frames through the engine: one pass per distinct picture, within a frame budget. `crop`
    (a fraction of the height, from the top) keeps a burned-in caption lane out of the reading: a caption is narration,
    and one that starts with "Loading" or "Working" is not a loading state."""

    def __init__(self, film, fps, backend, reader, cfg, crop=None):
        self.film, self.fps, self.be, self.reader, self.crop = film, fps, backend, reader or EG.read_box, crop
        self.budget, self.slow_ms, self.slow_frames = int(cfg['max_ocr_frames']), float(cfg['slow_ms']), int(cfg['slow_frames'])
        self.cache, self.sigs, self.read, self.unread, self.slow = {}, [], 0, 0, None

    def segs(self, k):
        """text lines of frame k; None when the frame could not be read (budget spent, frame not decoded)."""
        if k in self.cache:
            return self.cache[k]
        im = grab(self.film, k, self.fps)
        if im is None:
            self.cache[k] = None
            return None
        if self.crop:
            im = im.crop((0, 0, im.width, max(1, int(round(im.height * self.crop)))))
        sig = np.asarray(im.convert('L').resize((64, 36)), dtype=np.float32)
        for s, v in self.sigs:                                           # the same picture again: reuse its text
            if float(np.abs(s - sig).max()) < 3.0:
                self.cache[k] = v
                return v
        if self.read >= self.budget:
            self.unread += 1
            self.cache[k] = None
            return None
        t = time.perf_counter()
        v = EG.segments(self.reader(self.be, im), 2)
        ms = (time.perf_counter() - t) * 1000.0
        self.read += 1
        if self.read == 1 and ms > self.slow_ms:                         # a slow engine: keep the run finite and say so
            self.slow, self.budget = ms, min(self.budget, self.slow_frames)
        self.sigs.append((sig, v))
        self.cache[k] = v
        return v


# ---------------------------------------------------------------- shot edges: spinner, frozen frames
def _idle():
    tools = os.path.join(os.path.dirname(HERE), 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import idle_detect as ID
    return ID


def spinner_spans(film, a, b, crop=None, tmpdir=None):
    """[(t0, t1, period)] spinner and progress spans tools/idle_detect.py finds in [a, b] of the film (film seconds).
    With burned-in captions the window is re-encoded without the caption lane first."""
    st = os.stat(film)
    key = (os.path.abspath(film), st.st_mtime_ns, st.st_size, round(a, 3), round(b, 3), crop)
    if key not in _SPINS:
        _SPINS[key] = _spinner_spans(film, a, b, crop, tmpdir)
    return _SPINS[key]


_SPINS = {}


def _spinner_spans(film, a, b, crop, tmpdir):
    ID = _idle()
    path, off, t0, t1 = film, 0.0, a, b
    if crop:
        path = os.path.join(tmpdir or os.path.dirname(os.path.abspath(film)), '_window_%d_%d.mp4' % (int(round(a * 1000)), int(round(b * 1000))))
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', '%.3f' % a, '-i', film, '-t', '%.3f' % (b - a), '-an',
                        '-vf', 'crop=iw:ih*%.3f:0:0,scale=960:-2' % crop, '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '12',
                        '-pix_fmt', 'yuv420p', path], capture_output=True)
        if not os.path.exists(path):
            raise RuntimeError('window clip not written')
        off, t0, t1 = a, 0.0, None
    try:
        res = ID.analyse(path, t0, t1)
    finally:
        if crop:
            try:
                os.remove(path)
            except OSError:
                pass
    return [(s['t0'] + off, s['t1'] + off, s.get('period_s')) for s in res['spans'] if s['kind'] == 'spinner']


def time_lapse_shots(ctx):
    """{(clip, t0)} of the shots marked `time_lapse: true` (a wait shown faster than it ran): from out/timeline.json when
    its shot rows carry the key, and from out/camera_curves.json, which carries it when film.json sets a camera policy."""
    out = set()

    def take(rows):
        for s in rows if isinstance(rows, list) else []:
            if isinstance(s, dict) and s.get('time_lapse') is True and _num(s.get('t0')):
                out.add((str(s.get('clip')), round(float(s['t0']), 2)))
    take((ctx.get('timeline') or {}).get('shots'))
    try:
        doc = json.load(open(os.path.join(ctx.get('project') or '.', 'out', 'camera_curves.json'), encoding='utf-8'))
        take(doc.get('shots') if isinstance(doc, dict) else None)
    except (OSError, ValueError):
        pass
    return out


def kit_scrolls(ctx):
    """{(clip, t0): [(a, b)]} the windows in which the kit itself scrolls the page of a shot (film seconds): the
    `windows.scroll` rows of out/camera_curves.json, which the build writes for every shot with scroll steps. No
    file, or no rows, gives {}; a row whose times are not finite numbers is left out."""
    out = {}
    try:
        doc = json.load(open(os.path.join(ctx.get('project') or '.', 'out', 'camera_curves.json'), encoding='utf-8'))
    except (OSError, ValueError):
        return out
    shots = doc.get('shots') if isinstance(doc, dict) else None
    for s in shots if isinstance(shots, list) else []:
        if not isinstance(s, dict) or not _num(s.get('t0')):
            continue
        w = s.get('windows')
        rows = w.get('scroll') if isinstance(w, dict) else None
        rows = [(float(x[0]), float(x[1])) for x in (rows if isinstance(rows, list) else []) if _window(x) and math.isfinite(x[0]) and math.isfinite(x[1])]
        if rows:
            out[(str(s.get('clip')), round(float(s['t0']), 2))] = rows
    return out


def camera_footage(ctx, r, film, fps):
    """True when a shot shows camera footage: its clip is marked `broll` in clips.json, or its picture has no ground
    colour (EG.photographic: the clip's first frame, else the film frame in the middle of the shot)."""
    if r.get('broll'):
        return True
    from PIL import Image
    try:
        im = Image.open(os.path.join(EG.clip_info(ctx, r['clip'])['dir'], 'f_001.jpg')).convert('L')
    except (OSError, ValueError):
        im = grab(film, (r['ka'] + r['ke']) // 2, fps)
        im = im.convert('L') if im is not None else None
    return im is not None and EG.photographic(np.asarray(im))


def frozen_ends(S, r, need_frames=4):
    """[('first' | 'last', frames)] when a shot that moves opens or closes on a held frame: a clip marked `broll` of which
    half the frame pairs change, or any shot of which 80 % of the pairs change in half of the picture or more. The caller
    keeps the finding for camera footage only (camera_footage): a recorded page that scrolls and parks is not a fault.

    Both halves are measured on the shot itself, because darkened footage moves by a fraction of a level from frame to
    frame. A frame pair changes when it moves by MOVES (0.1 level) or more. The median of those changes is what this
    shot's frames usually move by, and a frame is held when it moves by less than a quarter of it (never more than 0.3
    level) and no 10 px cell changes. A shot that holds as many frames somewhere in its middle (footage slowed down by
    repeating frames, a take with a pause in it) is not judged: its ends hold no more than the rest of it."""
    ka, ke = r['ka'], r['ke']
    if ke - ka < 20:
        return []
    D, A = S['diff'], S['active']
    live = D[ka + 1:ke][D[ka + 1:ke] >= MOVES]
    if len(live) < 10:
        return []
    still = min(0.3, float(np.median(live)) / 4.0)
    held = lambda k: D[k] < still and A[k] == 0.0                       # frame k shows what frame k-1 showed
    head = 0
    while ka + 1 + head < ke and held(ka + 1 + head):
        head += 1
    tail = 0
    while ke - 1 - tail > ka and held(ke - 1 - tail):
        tail += 1
    body = range(ka + 1 + head, ke - tail)
    if len(body) < 10:
        return []
    wide = sum(1 for k in body if A[k] >= 0.5) / float(len(body))
    some = sum(1 for k in body if D[k] >= MOVES) / float(len(body))
    if not (wide >= 0.8 or (r.get('broll') and some >= 0.5)):
        return []
    inner = max([b - a for a, b in EG.runs([held(k) for k in body])] or [0])
    out = []
    if head + 1 >= need_frames and head > inner:
        out.append(('first', head + 1))
    if tail + 1 >= need_frames and tail > inner:
        out.append(('last', tail + 1))
    return out


# ---------------------------------------------------------------- row: shot edges
def check_edges(ctx, cfg, terms, backend=None, reader=None, be_note=''):
    """{fails, warns, notes, allowed, missing, shots, read} for `shot edges`."""
    film, fps = ctx['film'], int(ctx.get('fps') or 30)
    crop = crop_of(ctx)
    S = scan(film, crop)
    n = S['n']
    edge = film_edge(ctx)
    wins = windows(ctx)
    rows = shot_rows(ctx, wins, n, fps, edge)
    R = {'fails': [], 'warns': [], 'notes': [], 'allowed': [], 'missing': [], 'shots': len(rows), 'read': 0, 'frames': n}
    if n < 3:
        R['missing'].append('the film could not be decoded (%d frames)' % n)
        return R
    late = [r for r in rows if r['t1'] > (n + 1.5) / float(fps)]         # a shot the film does not hold to its end was not looked at
    if late:
        R['missing'].append("the film ends at %.2f s, before the end of %s" % (n / float(fps), ', '.join("'%s' (%.2f-%.2f s)" % (r['clip'], r['t0'], r['t1']) for r in late[:3])))
        return R
    pats = term_patterns(terms)
    always = term_patterns(cfg.get('always'))
    rd = Reader(film, fps, backend, reader, cfg, crop) if backend is not None and (pats or always) else None
    inset = max(3, int(round(float(cfg['inset']) * fps)))
    tsec = lambda k: k / float(fps)
    lapse = time_lapse_shots(ctx)
    scrolls = kit_scrolls(ctx)

    def add(t0, t1, msg, key='fails'):
        """files the finding under `key`, or under 'allowed' when an allow window covers it; True when it stands."""
        why = _allowed(t0, t1, cfg.get('allow'))
        if why is None:
            R[key].append(msg)
        else:
            R['allowed'].append('%s (allowed: %s)' % (msg, why))
        return why is None

    def lines_at(k, refs):
        """[(text, listed)] loading lines on frame k: a line that starts with a `shot_edges.always` phrase (listed), and
        a loading line that is on none of the reference frames."""
        if rd is None:
            return []
        segs = rd.segs(k)
        out = [(s['text'], True) for s in segs or [] if isinstance(s.get('text'), str) and any(p.match(s['text'].replace(ELLIPSIS, '...')) for _, p in always)]
        hits = [h for h in loading_lines(segs, pats) if not any(h[2]['text'] == t for t, _ in out)]
        if not hits:
            return out
        others = [rd.segs(q) for q in refs if q is not None and 0 <= q < n and abs(q - k) >= 3]
        if not others or any(o is None for o in others):
            return out                                                   # nothing to compare with: not judged
        return out + [(s['text'], False) for term, pat, s in hits if not any(also_on(s, pat, o) for o in others)]

    spin_note, short, waits, unheld = None, [], [], []
    for r in rows:
        ka, ke, clip = r['ka'], r['ke'], r['clip']
        if ke - ka < 6:
            short.append(clip)
            continue
        wait = (clip, round(r['t0'], 2)) in lapse                         # a time-lapse shot opens on the product working, by design
        if wait and clip not in waits:
            waits.append(clip)
        mid = (ka + ke) // 2
        ref0, ref1 = min(ka + inset, mid), max(ke - 1 - inset, mid)
        inward = (ref0, ref1)                                            # one second further in, or the middle of a shorter shot
        if r['kind'] != 'seq':                                           # a still page the kit scrolls: what a step brings into view was on the page all
            for a, b in scrolls.get((clip, round(r['t0'], 2)), []):      # along, so an end frame is held against a frame on which the page is parked where it is
                if a < tsec(ref0) and b > tsec(ka):
                    ref0 = max(ka, min(ref0, int(math.floor(a * fps + 1e-6))))
                if b > tsec(ref1) and a < tsec(ke - 1):
                    ref1 = min(ke - 1, max(ref1, kf(b, fps)))
        ends = (('first frame', [ka, ka + 1], ref0, inward[0]), ('last frame', [ke - 1, ke - 2], ref1, inward[1]))
        for label, ks, ref, usual in ends:
            done = set()
            if rd is not None and pats and ref != usual and abs(ref - ks[0]) < 3 and not (wait and label == 'first frame'):
                unheld.append("'%s' %s" % (clip, label))                 # a step moves the page right up to this end: no parked frame to compare with
            for k in ks:
                if 'blank' not in done and is_blank(S, k, cfg):
                    done.add('blank')
                    add(tsec(k), tsec(k), "'%s' %s %.2f s: blank (luma deviation %.1f)" % (clip, label, tsec(k), S['sd'][k]))
                for text, listed in ([] if wait and label == 'first frame' else lines_at(k, [ref])):
                    if text not in done:
                        done.add(text)
                        add(tsec(k), tsec(k), "'%s' %s %.2f s: \"%s\" is on screen %s" % (clip, label, tsec(k), text[:40], '(listed in shot_edges.always)' if listed else
                                                                                         'and is not there %.1f s %s' % (abs(ref - k) / float(fps), 'later' if ref > k else 'earlier')))
        frozen = frozen_ends(S, r, int(cfg['freeze_frames']))
        if frozen and camera_footage(ctx, r, film, fps):                 # a product page that scrolls and parks is left alone
            for which, frames in frozen:
                t0, t1 = (tsec(ka), tsec(ka + frames - 1)) if which == 'first' else (tsec(ke - frames), tsec(ke - 1))
                add(t0, t1, "'%s' %s frames %.2f-%.2f s: the picture holds still for %d frames while the rest of the shot moves" % (clip, which, t0, t1, frames))
        if cfg.get('spinner') and r['kind'] == 'seq' and tsec(ke) - tsec(ka) >= 1.2 and spin_note is None:
            span, ta, te = float(cfg['spinner_window']), tsec(ka), tsec(ke)
            wins_ = sorted({(ta, min(te, ta + span)), (max(ta, te - span), te)})     # one window when the shot is shorter than the span
            head, tail = wait, False
            try:
                for wa, wb in wins_:
                    for s0, s1, period in spinner_spans(film, wa, wb, crop, os.path.join(ctx.get('project') or '.', 'out')):
                        what = 'a spinner or progress mark is turning (%.2f-%.2f s%s)' % (s0, s1, ', period %.1f s' % period if period else '')
                        if s0 <= ta + 0.35 and not head:
                            head = True
                            add(s0, s1, "'%s' first frame %.2f s: %s" % (clip, ta, what))
                        if s1 >= te - 0.35 and not tail:
                            tail = True
                            add(s0, s1, "'%s' last frame %.2f s: %s" % (clip, tsec(ke - 1), what))
            except Exception as e:                                       # idle_detect or scipy missing, a window that does not decode
                spin_note = 'spinner test not run (%s: %s)' % (type(e).__name__, str(e)[:60])
    for w in wins:
        if not w['dissolve']:
            continue
        k0, k1 = max(1, kf(w['t0'], fps)), min(n - 1, kf(w['t1'], fps))
        if k1 - k0 < 2:
            continue
        tag = 'dissolve %.2f-%.2f s' % (w['t0'], w['t1'])
        flat = [k for k in range(k0, k1) if is_blank(S, k, cfg)]
        if flat:
            add(tsec(flat[0]), tsec(flat[-1]), '%s: blank frame at %.2f s (luma deviation %.1f)' % (tag, tsec(flat[0]), S['sd'][flat[0]]))
        if float(S['diff'][k0:k1 + 1].sum()) >= 10.0:
            q0, q1 = k0 + (k1 - k0) // 4, k1 - (k1 - k0) // 4
            rep = [k for k in range(max(k0 + 1, q0), q1 + 1) if S['diff'][k] < 0.02 and S['active'][k] == 0.0]
            if rep:
                add(tsec(rep[0]), tsec(rep[0]), '%s: frame %.2f s repeats the frame before it (the dissolve stalls)' % (tag, tsec(rep[0])))
        seen = set()
        for q in (0.25, 0.5, 0.75):
            k = k0 + int(round((k1 - k0) * q))
            for text, listed in lines_at(k, [k0 - 2, k1 + 2]):
                if text not in seen:
                    seen.add(text)
                    add(tsec(k), tsec(k), '%s: "%s" shows through at %.2f s %s' % (tag, text[:40], tsec(k), '(listed in shot_edges.always)' if listed else
                                                                                   'and is on neither side of the dissolve'))
    if short:
        R['notes'].append('too short to read after their seams: %s' % ', '.join(sorted(set(short))))
    if waits:
        R['notes'].append('time-lapse shots, a working state on the first frame is not judged: %s' % ', '.join(waits))
    if unheld:
        R['notes'].append('the kit scrolls the page right up to these shot ends, so a loading line there has no parked frame to be held against and is not judged: %s' % ', '.join(unheld))
    if spin_note:
        R['warns'].append(spin_note)
    if rd is None and (pats or always):
        R['warns'].append('no text engine (%s): loading lines not read' % (be_note or 'none installed')[:90])
    if rd is not None:
        R['read'] = rd.read
        if rd.unread:
            R['warns'].append('%d frames not read (text budget %d%s; raise shot_edges.max_ocr_frames)' % (
                rd.unread, rd.budget, ', the engine took %.0f s on the first frame' % (rd.slow / 1000.0) if rd.slow else ''))
    check_picture(ctx, cfg, S, rows, wins, fps, edge, R, add)
    return R


def on_screen(rows, k):
    """the footage shot on screen on frame k, as the footage lane picks it: the last one in timeline order that holds the
    frame (a shot with no end of its own is on screen until the next one starts), or None on a card."""
    hit = None
    for r in rows:
        if r['ks'] <= k < r['kz']:
            hit = r
    return hit


def check_picture(ctx, cfg, S, rows, wins, fps, edge, R, add):
    """the changes of picture of the whole film, filed into R (see the module docstring): R['cuts'] every picture cut with
    where it sits and what it costs, R['short_shots'] every picture that is on screen for less than `short_shot` seconds."""
    n = S['n']
    tsec = lambda k: k / float(fps)
    limit = max(2, int(round(float(cfg['short_shot']) * fps)))
    dec = declared(ctx, wins, n, fps)
    cuts = picture_cuts(S, cfg, fps, edge)
    for c in cuts:
        k = c['k']
        r = on_screen(rows, k)
        if r is not on_screen(rows, k - 1):                              # strictly inside one shot: it owns the frame before and this frame
            r = None
        planned = bool(dec[k])
        c.update(t=round(tsec(k), 3), declared=planned, clip=r['clip'] if r else None, camera=bool(r and r['broll']), shot=r,
                 verdict=None if planned or not c['full'] else 'fail' if r and r['broll'] else 'note')
    shorts = short_shots(cuts, n, limit)
    known = {}

    def recording(r):
        """True for a shot that shows a product recording: not camera footage by its mark, nor by its picture."""
        if id(r) not in known:
            known[id(r)] = not camera_footage(ctx, r, ctx['film'], fps)
        return known[id(r)]
    beside = {}                                                          # cut frame -> what the short shots next to it add to its finding
    for s in shorts:
        s.update(t0=round(tsec(s['k0']), 3), t1=round(tsec(s['k1']), 3), frames=s['k1'] - s['k0'])
        bad = [c for c in s['ends'] if c['verdict'] == 'fail']
        a, b = s['ends'][0], s['ends'][-1]                               # both ends the product's own change inside one recording: its own, like them
        own = (len(s['ends']) == 2 and a['verdict'] == 'note' and b['verdict'] == 'note' and a['shot'] is not None
               and a['shot'] is b['shot'] and recording(a['shot']))
        s['verdict'] = 'fail' if bad else 'note' if own else 'warn'
        for c in bad:
            beside.setdefault(c['k'], []).append('the picture %s it is on screen for %d frames, %.2f-%.2f s' % (
                'before' if c['k'] == s['k1'] else 'after', s['frames'], s['t0'], s['t1']))
    for c in cuts:
        if c['verdict'] == 'fail':
            more = ''.join('; ' + x for x in beside.get(c['k'], []))
            if not add(c['t'], c['t'], "'%s' %.2f s: the footage changes picture inside the shot (a change of %.1f levels on %d %% of the picture%s)" % (
                    c['clip'], c['t'], c['size'], int(round(100 * c['share'])), more)):
                c['verdict'] = 'allowed'

    def end_words(c):
        if c['declared']:
            return 'the declared cut at %.2f s' % c['t']
        return 'the change of picture at %.2f s %s' % (c['t'], "on '%s'" % c['clip'] if c['clip'] else 'that the timeline does not list')
    for s in shorts:
        if s['verdict'] == 'fail':                                       # said with the cut that fails; allowed when every such cut is
            if not any(c['verdict'] == 'fail' for c in s['ends']):
                s['verdict'] = 'allowed'
            continue
        if s['verdict'] == 'note':
            continue
        ends = [end_words(c) for c in s['ends']]
        if s['edge'] == 'first':
            ends.insert(0, "the film's first frame")
        if s['edge'] == 'last':
            ends.append("the film's last frame")
        if not add(s['t0'], s['t1'], 'short shot %.2f-%.2f s: one picture is on screen for %d frames (under %d), between %s and %s' % (
                s['t0'], s['t1'], s['frames'], limit, ends[0], ends[1]), 'warns'):
            s['verdict'] = 'allowed'
    own = ["%.2f s '%s'" % (c['t'], c['clip']) for c in cuts if c['verdict'] == 'note' and c['clip']]
    loose = ['%.2f s' % c['t'] for c in cuts if c['verdict'] == 'note' and not c['clip']]
    if own:
        R['notes'].append("%d full-frame picture change%s in shots not marked as camera footage, taken as the product's own: %s" % (
            len(own), '' if len(own) == 1 else 's', ', '.join(own)))
    if loose:
        R['notes'].append('%d full-frame picture change%s on a card or at a hand-off, not listed as a cut: %s' % (len(loose), '' if len(loose) == 1 else 's', ', '.join(loose)))
    brief = ["%.2f-%.2f s '%s'" % (s['t0'], s['t1'], s['ends'][0]['clip']) for s in shorts if s['verdict'] == 'note']
    if brief:
        R['notes'].append("%d short shot%s inside one recording, between two of the product's own changes (a page that scrolls in steps or flashes by), noted: %s" % (
            len(brief), '' if len(brief) == 1 else 's', ', '.join(brief)))
    R['cuts'] = [{'k': int(c['k']), 't': c['t'], 'size': round(c['size'], 2), 'share': round(c['share'], 3), 'full': c['full'], 'luma': round(c['luma'], 2),
                  'declared': c['declared'], 'clip': c['clip'], 'camera': c['camera'], 'verdict': c['verdict']} for c in cuts]
    R['short_shots'] = [{'k0': int(s['k0']), 'k1': int(s['k1']), 't0': s['t0'], 't1': s['t1'], 'frames': int(s['frames']), 'edge': s['edge'], 'verdict': s['verdict']} for s in shorts]


def loading_terms(ctx):
    """the terms of qa.json `loading_terms`: the default list when the key is absent or malformed, none when it is false
    or empty (the loading-line test is then off and the rest of the row still runs); one string is one term."""
    v = (ctx.get('qa') or {}).get('loading_terms')
    if v is False:
        return []
    return [v] if isinstance(v, str) else list(v) if isinstance(v, (list, tuple)) else list(TERMS)


def row_shot_edges(ctx, backend='auto', reader=None):
    state, block = EG.switch(ctx, 'shot_edges')
    if state == 'absent' and isinstance((ctx.get('qa') or {}).get('loading_terms'), (list, tuple, str)):
        state = 'on'                                                     # the terms alone switch the row on
    if state == 'absent':
        return True, SKIP % '"shot_edges" or "loading_terms"'
    if state == 'off':
        return True, 'switched off in qa.json'
    if not EG.footage_shots(ctx):
        return True, 'no footage shots in out/timeline.json - nothing to read'
    film = ctx.get('film')
    if not film or not os.path.exists(film):
        return False, 'configured but the film is missing: %s' % film
    cfg = dict(D_EDGES)
    cfg.update(block)
    bad = _not_numbers(cfg, 'shot_edges', ('spinner_window', 'inset', 'blank_sd', 'blank_span', 'freeze_frames', 'max_ocr_frames',
                                           'cut', 'cut_ratio', 'cut_share', 'short_shot')) or _bad_windows(block, 'shot_edges', ('dissolves', 'allow'))
    if bad:
        return False, bad
    cfg['always'] = [cfg['always']] if isinstance(cfg.get('always'), str) else cfg['always'] if isinstance(cfg.get('always'), (list, tuple)) else []
    be, note = backend, ''
    if isinstance(backend, str):
        be, note = EG.engine(cfg.get('backend') if backend == 'auto' else backend)
    R = check_edges(ctx, cfg, loading_terms(ctx), be, reader, note)
    _report(ctx, 'shot_edges', R)
    if R['missing']:
        return False, 'configured but an input is missing: %s' % '; '.join(R['missing'])[:330]
    return _verdict(R, '%d footage shots: no loading line, spinner, blank or held frame at their ends, no change of picture inside camera footage (%s, %d frames read)' % (
        R['shots'], getattr(be, 'name', None) or 'no text engine', R['read']), HINT_EDGES)


# ---------------------------------------------------------------- what the timeline declares, frame by frame
def abutting(ctx, wins):
    """[t] the boundaries at which one footage shot ends where the next one starts. Such a boundary is a cut by
    construction, also when out/timeline.json lists none there (a timeline written by an older or a hand-made exporter
    lists the cuts between scenes only). A shot with no end of its own is on screen until the next one starts, so it
    abuts that one too. Two cases declare nothing: an incoming shot marked `seam` is a hand-off inside one take, which
    shows no change; a boundary inside a declared seam window belongs to that window."""
    shots = EG.footage_shots(ctx)
    out = []
    for b in shots:
        t = b['t0']
        if b.get('seam') or any(w['t0'] - 0.05 <= t <= w['t1'] + 0.05 for w in wins):
            continue
        if any(a is not b and a['t0'] < t - 1e-6 and a['t1'] >= t - 0.05 for a in shots):     # another footage shot is on screen until this one starts
            out.append(t)
    return sorted(out)


def _span(ex, fps, t0, t1, pad=1):
    """marks the frames of [t0, t1], with `pad` frames of slack on each side, in the per-frame array ex. A span with a
    time that is not a finite number (NaN or infinite, in a timeline or a qa.json edited by hand) has no frames: it
    marks nothing."""
    if not (math.isfinite(t0) and math.isfinite(t1)):
        return
    n = len(ex) - 1
    a, b = max(0, int(math.floor(t0 * fps + 1e-6)) - pad), min(n, int(math.ceil(t1 * fps - 1e-6)) + pad)
    if b >= a:
        ex[a:b + 1] = True


def declared(ctx, wins, n, fps, dissolves=True):
    """bool per frame: the change INTO that frame is planned (one frame of slack on each side): a cut of
    out/timeline.json, a boundary at which two footage shots abut, a seam window, a shader window, a reveal, a sync
    point. With dissolves=False a dissolve window is left out, because the luma row judges what happens inside one, and
    so is a cut that ends such a window or lies inside it (the exporter lists every ledger cut among the cuts). A cut,
    a shader window, a reveal or a sync point of out/timeline.json whose time is not a finite number is left out: it
    marks no frame."""
    ex = np.zeros(n + 1, dtype=bool)
    tl = ctx.get('timeline') or {}
    # a cut that ends a dissolve window, or lies inside one, belongs to the dissolve: the luma row judges it with the window
    diss = [] if dissolves else [w for w in wins if w['dissolve']]
    for c in list(tl.get('cuts') or []) + abutting(ctx, wins):
        if isinstance(c, (int, float)) and math.isfinite(c) and not any(w['t0'] - 1.0 / fps <= c <= w['t1'] + 1.0 / fps for w in diss):
            _span(ex, fps, c, c)
    for w in wins:
        if dissolves or not w['dissolve']:
            _span(ex, fps, w['t0'], w['t1'])
    for g in tl.get('glSeams') or []:
        if isinstance(g, dict) and isinstance(g.get('at'), (int, float)):
            _span(ex, fps, g['at'], g['at'] + float(g.get('dur') or 0.3))
    for r in tl.get('reveals') or []:
        if isinstance(r, dict) and isinstance(r.get('at'), (int, float)):
            end = r.get('end') if isinstance(r.get('end'), (int, float)) else r['at'] + float(r.get('dur') or 0.0)
            _span(ex, fps, r['at'], end)
    for s in tl.get('sync') or []:
        if isinstance(s, dict) and isinstance(s.get('t'), (int, float)):
            _span(ex, fps, s['t'], s['t'])
    return ex


# ---------------------------------------------------------------- row: luma steps
def exempt(ctx, wins, n, fps, edge, allow):
    """bool per frame: the change INTO that frame is declared (a cut, a boundary of two footage shots that abut, a seam
    window that is not a dissolve, a reveal, a sync point, an allow window) or lies in the film's first or last `edge`
    seconds. A dissolve window is not declared here, and neither is the cut it ends on: both are judged. An allow
    window that runs to infinity marks no frame: the film is judged without it."""
    ex = declared(ctx, wins, n, fps, dissolves=False)
    for w in allow if isinstance(allow, (list, tuple)) else []:
        if _window(w):
            _span(ex, fps, float(w[0]), float(w[1]), 0)
    k = min(n, int(round(edge * fps)))
    ex[:k + 1] = True
    ex[max(0, n - k):] = True
    return ex


def luma_events(L, fps, cfg, ex=None, flat=None, series=None, spans=None):
    """[{kind: pop | step | dip | peak, k, size, a, b}] on the per-frame mean luma L (see the module docstring); `ex` marks
    the frames whose incoming change is declared. A dip also carries its two shoulders (`from`, `to` the frames, `left`,
    `right` their luma; `a` is the lower of the two). `flat` is given by the standalone listing only: a bool per frame
    that marks the blank frames. A dip that passes through one is then marked `flat`, and a blank frame that lies
    FLAT_DIP or more under both of its shoulders is kept as a dip whatever its depth: a fade through a flat frame.
    `series` is the scan the luma came from (its `diff` and `active` are read). With it a step is held against the change
    beyond a repeated frame too (_beyond), so that a fade in material shown twice a frame is not a row of steps.
    `spans` is given by the row only: [(ka, kc)] for every declared dissolve window, the frame on screen when it opens
    (the outgoing picture alone) and the frame on which it ends (the incoming picture alone). A dip is then read in
    three parts. The frames inside a window (ka+1 .. kc-1, those that are not declared) are held against its two ends
    only: the darkest of them is a dip when it lies `dip` levels or more under the darker end, the lightest a `peak`
    when it lies as far over the lighter end. Both carry `ends` (True), the two end frames as `from` and `to` and their
    luma as `left` and `right`; `a` is the end the frame is measured against. No frame from ka to kc is the low point of
    a dip of the other kind. Outside the windows the half second on either side of a frame stops at the nearest end of a
    window (that frame included), so a shot is held against its own picture and never against the mix. And an end
    frame is not a pop because of the step of the mix beside it (mix_step)."""
    n = len(L)
    ex = np.zeros(n + 1, dtype=bool) if ex is None else ex
    moved = np.abs(np.diff(np.asarray(L, dtype=float), prepend=float(L[0]))) if series is not None and n else None     # moved[k]: the luma change into frame k
    spans = sorted(set((int(ka), int(kc)) for ka, kc in (spans or []) if 0 <= ka < kc < n))

    def mix_step(k):
        """True when frame k is an end of a dissolve window and the frame beside it inside the window differs from it by
        the dissolve's own step: in the direction of the mix, and no larger than the step next to it (a quarter and one
        level of slack). An end frame shows one picture alone and its neighbour inside the window is one step of the
        mix away by construction. That difference says nothing about frame k; counted, it would turn any change of 6
        levels in the shot on the other side of k into a pop. One wrong frame on an end differs by far more, or the
        other way, and stays a pop."""
        for ka, kc in spans:
            if kc - ka >= 3 and k in (ka, kc):
                d, s = (L[kc] - L[kc - 1], L[kc - 1] - L[kc - 2]) if k == kc else (L[ka + 1] - L[ka], L[ka + 2] - L[ka + 1])
                if d * s > 0 and abs(d) <= 1.25 * abs(s) + 1.0:
                    return True
        return False
    ev, used = [], set()
    for k in range(1, n - 1):
        a, b = L[k] - L[k - 1], L[k] - L[k + 1]
        m = min(abs(a), abs(b))
        if a * b > 0 and m >= cfg['pop'] and abs(L[k + 1] - L[k - 1]) <= 0.5 * m and not (ex[k] or ex[k + 1]) and not mix_step(k):
            ev.append({'kind': 'pop', 'k': k, 'size': float(math.copysign(m, a)), 'a': float(L[k - 1]), 'b': float(L[k])})
            used.update((k, k + 1))
    for k in range(1, n):
        c = L[k] - L[k - 1]
        if abs(c) < cfg['step'] or k in used or ex[k]:
            continue
        before = abs(L[k - 1] - L[k - 2]) if k >= 2 else 0.0
        after = abs(L[k + 1] - L[k]) if k + 1 < n else 0.0
        if moved is not None:                                            # 2.5 = 1 / 0.4: what "alike" means for the step, as for the cut
            before, after = max(before, _beyond(moved, series, k, -1, 2.5)), max(after, _beyond(moved, series, k, 1, 2.5))
        if max(before, after) <= 0.4 * abs(c):
            ev.append({'kind': 'step', 'k': k, 'size': float(c), 'a': float(L[k - 1]), 'b': float(L[k])})
    W = max(2, int(round(cfg['dip_window'] * fps / 2.0)))
    idx = np.arange(n)
    lo_, hi_ = np.maximum(0, idx - W), np.minimum(n, idx + W + 1)        # the half window of frame k: lo_[k] .. k-1 before it, k+1 .. hi_[k]-1 after it
    inside = np.zeros(n, dtype=bool)
    for ka, kc in spans:                                                 # a dissolve window: its frames are held against its two ends (below) ...
        inside[ka:kc + 1] = True
        lo_[kc + 1:] = np.maximum(lo_[kc + 1:], kc)                      # ... and a frame outside it looks no further than the end on its side:
        hi_[:ka] = np.minimum(hi_[:ka], ka + 1)                          # back to the incoming picture on kc, on to the outgoing picture on ka
    depth = np.zeros(n)
    for k in range(1, n - 1):
        if not inside[k]:
            depth[k] = min(L[lo_[k]:k].max(), L[k + 1:hi_[k]].max()) - L[k]
    def dip(a, b):
        """the dip of the frame run a..b-1: its lowest frame against the brightest frame of the half window on each side
        (from, to). w0 and w1 are the frames nearest to the dip that stand at those two levels, within a quarter of a
        level: where the luma leaves the one shoulder and where it reaches the other."""
        k = a + int(np.argmax(depth[a:b]))
        lo, hi = int(lo_[k]), int(hi_[k])
        i_l = lo + int(np.argmax(L[lo:k]))
        i_r = k + 1 + int(np.argmax(L[k + 1:hi]))
        w0 = max(q for q in range(lo, k) if L[q] >= L[i_l] - 0.25)
        w1 = min(q for q in range(k + 1, hi) if L[q] >= L[i_r] - 0.25)
        return {'kind': 'dip', 'k': k, 'size': -float(depth[k]), 'a': float(min(L[i_l], L[i_r])), 'b': float(L[k]), 'from': i_l, 'to': i_r,
                'left': float(L[i_l]), 'right': float(L[i_r]), 'w0': w0, 'w1': w1}
    dips = []
    for a, b in EG.runs(depth >= cfg['dip']):
        e = dip(a, b)
        if ex[e['from']:e['to'] + 1].any() or any(q in used for q in range(a, b + 1)):
            continue
        if flat is not None:
            e['flat'] = bool(np.asarray(flat[a:b]).any())
        dips.append(e)
    if flat is not None:
        for a, b in EG.runs((depth >= FLAT_DIP) & np.asarray(flat[:n], dtype=bool)):
            e = dip(a, b)
            if ex[e['from']:e['to'] + 1].any() or any(q in used for q in range(a, b + 1)) or any(d['from'] <= e['k'] <= d['to'] for d in dips):
                continue
            dips.append(dict(e, flat=True))
    popped = set(e['k'] for e in ev if e['kind'] == 'pop')
    for ka, kc in spans:
        # inside a declared dissolve the luma runs from the one picture to the other: a frame is a fault only when it lies
        # outside the two ends. What the shots do before ka and after kc is theirs, and the loop above has judged it.
        # An end that is one wrong frame (a pop) is no measure of its picture: the pop is the finding.
        q = [k for k in range(ka + 1, kc) if not ex[k] and k not in used]
        if not q or ka in popped or kc in popped:
            continue
        lo, hi = float(min(L[ka], L[kc])), float(max(L[ka], L[kc]))
        kd, ku = min(q, key=lambda k: L[k]), max(q, key=lambda k: L[k])
        both = {'from': ka, 'to': kc, 'left': float(L[ka]), 'right': float(L[kc]), 'w0': ka, 'w1': kc, 'ends': True}
        if lo - L[kd] >= cfg['dip']:
            dips.append(dict(both, kind='dip', k=kd, size=-float(lo - L[kd]), a=lo, b=float(L[kd])))
        if L[ku] - hi >= cfg['dip']:
            dips.append(dict(both, kind='peak', k=ku, size=float(L[ku] - hi), a=hi, b=float(L[ku])))
    return sorted(ev + dips, key=lambda e: e['k'])


def where_is(k, rows):
    """('playback' | 'camera' | 'footage' | 'recreated', words): what the change into frame k sits on. Inside one shot
    that plays real frames it is the product's own (playback), unless the clip is marked `broll`: camera footage does
    not change brightness in one frame (camera). Inside a still or a page shot, and on a hand-off between two footage
    shots that is not a declared cut, it is footage; anything else is a recreated card."""
    a, b = on_screen(rows, k - 1), on_screen(rows, k)                    # the shot that owns the frame before, and the frame itself
    if a is not None and b is not None:
        if a is not b:
            return 'footage', "between '%s' and '%s'" % (a['clip'], b['clip'])
        if a['kind'] == 'seq' and a.get('broll'):
            return 'camera', "inside the camera footage '%s'" % a['clip']
        return ('playback' if a['kind'] == 'seq' else 'footage'), "on '%s'" % a['clip']
    return 'recreated', 'on a recreated card'


def judge(kind, where, register):
    """'fail' | 'warn' | 'note' for one event (see the module docstring)."""
    if register == 'showreel' or where == 'playback' or (where == 'camera' and kind == 'dip'):
        return 'note'
    if where == 'recreated' and kind != 'pop':
        return 'fail' if (kind == 'step' and register == 'boardroom') else 'warn'
    return 'fail'


def row_luma(ctx):
    state, block = EG.switch(ctx, 'luma_steps')
    if state == 'absent':
        return True, SKIP % '"luma_steps"'
    if state == 'off':
        return True, 'switched off in qa.json'
    film, fps = ctx.get('film'), int(ctx.get('fps') or 30)
    if not film or not os.path.exists(film):
        return False, 'configured but the film is missing: %s' % film
    cfg = dict(D_LUMA)
    cfg.update(block)
    bad = _not_numbers(cfg, 'luma_steps', ('step', 'pop', 'dip', 'dip_window')) or _bad_windows(block, 'luma_steps', ('allow',))
    if bad:
        return False, bad
    S = scan(film, crop_of(ctx))
    n, L = S['n'], S['mean']
    if n < 3:
        return False, 'the film could not be decoded (%d frames)' % n
    edge = film_edge(ctx)
    # a dissolve row whose start or end is not a finite number (a hand-edited timeline) has no frames to hold against its
    # ends: it is left out, and the film is judged without that window
    wins = sorted((w for w in windows(ctx) if not w['dissolve'] or (math.isfinite(w['t0']) and math.isfinite(w['t1']))), key=lambda w: (w['t0'], w['t1']))
    rows = shot_rows(ctx, wins, n, fps, edge)
    register = str((ctx.get('cfg') or {}).get('register') or 'product').lower()
    ex = exempt(ctx, wins, n, fps, edge, cfg.get('allow'))
    R = {'fails': [], 'warns': [], 'notes': [], 'allowed': [], 'events': [], 'frames': n, 'register': register,
         'luma': [round(float(v), 1) for v in L]}
    own, light = [], []
    # the two ends of each dissolve window: the frame on screen when it opens (the last one drawn at or before its start, the
    # outgoing picture alone) and the first frame drawn at or after its end (the incoming picture alone, the frame of the cut)
    ends = dict(((max(0, int(math.floor(w['t0'] * fps + 1e-6))), min(n - 1, kf(w['t1'], fps))), w) for w in reversed(wins) if w['dissolve'])
    for e in luma_events(L, fps, cfg, ex, series=S, spans=sorted(ends)):
        k, t = e['k'], e['k'] / float(fps)
        if e.get('ends'):                                                # a frame inside a dissolve window, held against its two ends
            diss = [ends[(e['from'], e['to'])]]
        else:                                                            # a pop or a step on a frame of a window, its two ends included. What a shot
            diss = [ends[s] for s in sorted(ends) if s[0] <= k <= s[1]]  # does before the window opens or after the cut is that shot's own
        where, place = where_is(k, rows)
        if diss:
            where, place = 'dissolve', 'inside the dissolve %.2f-%.2f s' % (diss[0]['t0'], diss[0]['t1'])
        if e.get('ends'):
            msg = '%s of %.0f at %.2f s %s (luma %.0f, %s than both sides: %.0f and %.0f)' % (
                e['kind'], abs(e['size']), t, place, e['b'], 'darker' if e['kind'] == 'dip' else 'lighter', e['left'], e['right'])
        elif e['kind'] == 'dip':
            msg = 'dip of %.0f at %.2f s %s (luma %.0f, %.0f on both sides)' % (-e['size'], t, place, e['b'], e['a'])
        else:
            msg = '%s %+.0f at %.2f s %s (luma %.0f -> %.0f)' % (e['kind'], e['size'], t, place, e['a'], e['b'])
        sev = judge(e['kind'], where, register)
        R['events'].append(dict(e, t=round(t, 3), where=where, verdict=sev, k=int(k)))
        if sev == 'fail':
            R['fails'].append(msg)
        elif sev == 'warn':
            R['warns'].append(msg)
        else:
            (light if where == 'camera' and register != 'showreel' else own).append(msg)
    if own:
        R['notes'].append('%d not judged (%s): %s' % (len(own), 'register showreel' if register == 'showreel' else "the product's own change inside real-frame playback", '; '.join(own)[:150]))
    if light:
        R['notes'].append('%d not judged (a dip inside camera footage is the light in the shot): %s' % (len(light), '; '.join(light)[:150]))
    dmax = np.abs(np.diff(L))
    dmax[ex[1:n]] = 0.0
    kmax = int(np.argmax(dmax)) + 1 if len(dmax) else 0
    _report(ctx, 'luma_steps', R)
    return _verdict(R, '%d frames: no pop, step or dip outside the declared windows (largest undeclared change %.1f at %.2f s)' % (
        n, float(dmax.max()) if len(dmax) else 0.0, kmax / float(fps)), HINT_LUMA)


# ---------------------------------------------------------------- row: wordless hold
def gaps(phases):
    """[{after, before, t0, t1, gap}] between consecutive narration phases: from the end of everything said so far to the
    start of the next phase."""
    P = sorted([p for p in (phases or []) if isinstance(p, dict) and isinstance(p.get('start'), (int, float)) and isinstance(p.get('dur'), (int, float))],
               key=lambda p: float(p['start']))
    out, end, last = [], None, None
    for p in P:
        if end is not None:
            out.append({'after': str(last), 'before': str(p.get('name')), 't0': round(end, 3), 't1': round(float(p['start']), 3),
                        'gap': round(float(p['start']) - end, 3)})
        e = float(p['start']) + float(p['dur'])
        if end is None or e >= end:
            end, last = e, p.get('name')
    return out


def script_phases(ctx):
    """(rows, note): the phase (or beat) dicts of this film exactly as vo_script.py writes them, every key kept; [] when
    the project has no vo_script.py. The module qa_film.py already imported is reused; else the file is loaded by path
    under a private name and nothing is left on sys.path."""
    path = os.path.join(ctx.get('project') or '.', 'vo_script.py')
    if not os.path.exists(path):
        return [], None
    mod = sys.modules.get('vo_script')
    if mod is None or os.path.abspath(getattr(mod, '__file__', '') or '') != os.path.abspath(path):
        import importlib.util
        proj = os.path.dirname(os.path.abspath(path))
        added = proj not in sys.path
        if added:
            sys.path.insert(0, proj)
        try:
            spec = importlib.util.spec_from_file_location('_shot_hygiene_vo_script', path)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
        except Exception as e:
            return [], 'vo_script.py could not be read (%s): "silent" phases not seen' % type(e).__name__
        finally:
            if added and proj in sys.path:
                sys.path.remove(proj)
    name = ctx.get('name') or (ctx.get('cfg') or {}).get('name', 'film')
    scenes, placed = getattr(mod, 'SCENES', None), getattr(mod, 'PLACED', None)
    spec_ = (scenes.get(name) if isinstance(scenes, dict) else None) or (placed.get(name) if isinstance(placed, dict) else None) or {}
    rows = (spec_.get('phases') or spec_.get('beats') or []) if isinstance(spec_, dict) else []
    return (list(rows) if isinstance(rows, (list, tuple)) else []), None


def silent_phases(ctx):
    """({phase name: reason}, note): the phases marked `"silent": "<reason>"` (a deliberate wordless stretch after the
    phase). Both sources are read, ctx['phases'] first and vo_script.py after it: a caller that passes its phases as
    {name, voice, text} rows drops the key, and a declared hold must not fail for that."""
    rows = ctx.get('phases')
    script, note = script_phases(ctx)
    out = {}
    for p in (list(rows) if isinstance(rows, (list, tuple)) else []) + script:
        if isinstance(p, dict) and p.get('name') is not None and p.get('silent') and str(p['name']) not in out:
            out[str(p['name'])] = str(p['silent'])
    return out, note


def check_hold(phases, cfg, bed, silent):
    """{fails, warns, notes, gaps} for `wordless hold`."""
    R = {'fails': [], 'warns': [], 'notes': [], 'allowed': [], 'gaps': gaps(phases), 'bed': bool(bed)}
    warn, fail = float(cfg['warn']), float(cfg['fail'])
    for g in R['gaps']:
        why = silent.get(g['after']) or _allowed(g['t0'], g['t1'], cfg.get('allow'))
        over = 'fail' if g['gap'] > fail + 1e-6 else 'warn' if g['gap'] > warn + 1e-6 else None
        g['declared'], g['verdict'] = why, None
        if over is None:
            continue
        msg = "%.2f s after '%s' (%.2f-%.2f s)" % (g['gap'], g['after'], g['t0'], g['t1'])
        if bed:
            g['verdict'] = 'bed'
        elif why:
            g['verdict'] = 'declared'
            R['allowed'].append('%s (declared: %s)' % (msg, why))
        elif over == 'fail':
            g['verdict'] = 'fail'
            R['fails'].append('%s with no music bed: over %.1f s' % (msg, fail))
        else:
            g['verdict'] = 'warn'
            R['warns'].append('%s with no music bed: over %.1f s' % (msg, warn))
    return R


def row_wordless(ctx):
    state, block = EG.switch(ctx, 'wordless_hold')
    if state == 'absent':
        return True, SKIP % '"wordless_hold"'
    if state == 'off':
        return True, 'switched off in qa.json'
    phases = (ctx.get('timeline') or {}).get('phases') or (ctx.get('vo_phases') or {}).get('phases') or []
    if not gaps(phases):
        return True, 'fewer than two narration phases - no gap to measure'
    cfg = dict(D_HOLD)
    cfg.update(block)
    bad = _not_numbers(cfg, 'wordless_hold', ('warn', 'fail')) or _bad_windows(block, 'wordless_hold', ('allow',))
    if bad:
        return False, bad
    bed = (ctx.get('cfg') or {}).get('bed')
    silent, note = silent_phases(ctx)
    R = check_hold(phases, cfg, bed, silent)
    if note:
        R['warns'].append(note)
    _report(ctx, 'wordless_hold', R)
    G = R['gaps']
    longest = max(G, key=lambda g: g['gap'])
    listing = ', '.join("%s %.2f" % (g['after'], g['gap']) for g in G)
    ok = '%d gaps between narration phases, longest %.2f s after \'%s\' (%s; warn over %.1f s, fail over %.1f s) [%s]' % (
        len(G), longest['gap'], longest['after'], 'a music bed plays under them, so none is judged' if bed else 'no music bed',
        float(cfg['warn']), float(cfg['fail']), listing if len(listing) <= 170 else listing[:170] + '... all in out/qa/wordless_hold.json')
    return _verdict(R, ok, HINT_HOLD)


# ---------------------------------------------------------------- shared output
def _verdict(R, ok_text, hint):
    tail = ''
    if R.get('allowed'):
        tail += '; %d declared or allowed: %s' % (len(R['allowed']), ' | '.join(R['allowed'])[:140])
    if R.get('notes'):
        tail += '; ' + '; '.join(R['notes'])[:220]
    if R.get('warns'):
        tail += '  warn: ' + ' | '.join(R['warns'])[:300]
    if R['fails']:
        more = ' (+%d more in out/qa)' % (len(R['fails']) - 4) if len(R['fails']) > 4 else ''
        return False, ('; '.join(R['fails'][:4]) + more)[:420] + ' -> ' + hint + tail[:200]
    return True, ok_text + tail


def _report(ctx, name, R):
    try:
        d = os.path.join(ctx.get('project') or '.', 'out', 'qa')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + '.json'), 'w', encoding='utf-8') as f:
            json.dump(R, f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write('\n')
    except (OSError, TypeError, ValueError):
        pass


def run(ctx, backend='auto', reader=None):
    out = []
    for name, fn in (('shot edges', lambda: row_shot_edges(ctx, backend, reader)), ('luma steps', lambda: row_luma(ctx)),
                     ('wordless hold', lambda: row_wordless(ctx))):
        try:
            ok, detail = fn()
        except Exception as e:                                           # a broken row is a failed row, and the others still report
            ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160])
        out.append((name, bool(ok), detail))
    return out


# ---------------------------------------------------------------- selftest
def _encode(path, frames, size=(640, 360), fps=30):
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '%dx%d' % size, '-r', str(fps), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', '-g', '30', path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f, dtype=np.uint8).tobytes())
    p.stdin.close()
    p.wait()


def _ui(seed, W=640, H=360):
    """a product page: light ground, a header band, a side rail, rows of text-like bars."""
    rng = np.random.default_rng(seed)
    f = np.full((H, W), 236, np.uint8)
    f[0:28, :] = 64
    f[28:, 0:84] = 214
    for i in range(12):
        y = 52 + i * 22
        for x in range(110, 110 + int(rng.integers(160, 420)), 5):
            f[y:y + 8, x:x + 2] = 40
    return f


MARK_LOADING, MARK_LABEL = (340, 600), (300, 600)                       # 16 px squares the selftest reader takes for lines of text
MARK_CAPTION = (338, 40)                                                # one inside the caption lane (the bottom 18 % of the frame)


def _mark(f, at):
    f[at[0]:at[0] + 16, at[1]:at[1] + 16] = 0


def _selftest_reader(backend, im, box=None):
    """a test double for the text engine: marker squares stand for a loading line, a page label and a caption that
    starts with a loading term. A marker that the picture handed over does not hold (it was cropped away) reads as absent."""
    g = np.asarray(im.convert('L'))

    def dark(at):
        spot = g[at[0] + 4:at[0] + 12, at[1] + 4:at[1] + 12]
        return spot.size > 0 and spot.mean() < 60
    out = [{'text': 'Acme Console', 'box': [8, 6, 120, 14], 'conf': 1.0, 'words': None}]
    if dark(MARK_LOADING):
        out.append({'text': 'Loading orders', 'box': [250, 170, 140, 16], 'conf': 1.0, 'words': None})
    if dark(MARK_LABEL):
        out.append({'text': 'Working hours', 'box': [480, 40, 150, 16], 'conf': 1.0, 'words': None})
    if dark(MARK_CAPTION):
        out.append({'text': 'Loading the orders', 'box': [200, 320, 240, 20], 'conf': 1.0, 'words': None})
    return out


def _spinner(f, t):
    from PIL import Image, ImageDraw
    im = Image.fromarray(f)
    a0 = (360.0 * t) % 360.0
    ImageDraw.Draw(im).arc([300, 150, 340, 190], start=a0, end=a0 + 270, fill=40, width=5)
    return np.asarray(im).copy()


def _film_frames(dirty, fps=30, total=15.0):
    """a 15 s film: card, a still page, a typed shot (seq), a waiting shot (seq), a dissolve into moving camera footage
    (seq, broll), card. `dirty` adds one fault of every kind."""
    A, B, C = _ui(1), _ui(2), _ui(3)
    rng = np.random.default_rng(9)
    tex = rng.standard_normal((45, 160)).repeat(8, axis=0).repeat(8, axis=1)       # 8 px blocks: texture that survives the encode
    tex = np.clip(120 + 60 * tex, 0, 255).astype(np.float32)
    card = lambda lvl: np.full((360, 640), lvl, np.uint8)
    out = []
    for k in range(int(total * fps)):
        t = k / float(fps)
        if t < 1.0:
            f = card(40); f[150:210, 200:440] = 120
        elif t < 4.0:                                                   # 'page': a still
            f = A.copy(); _mark(f, MARK_LABEL)
            if dirty and t < 1.2:
                _mark(f, MARK_LOADING)                                  # the page is still loading on its first frames
            if dirty and k == 60:
                f = np.clip(f.astype(np.int16) + 32, 0, 255).astype(np.uint8)       # a one-frame pop
            if dirty and t >= 3.0:
                f = (f.astype(np.float32) * 0.92).astype(np.uint8)                  # a veil that snaps on
        elif t < 7.0:                                                   # 'typed': real frames, waits 0.45 s, types, the page changes
            f = B.copy()
            if t >= 4.45:
                f[300:308, 110:110 + min(400, int((t - 4.45) * fps) * 3)] = 40
            if t >= 5.0:
                f[60:240, 420:620] = 90                                 # the product's own panel opens in one frame
            if dirty and k >= 206:
                f = card(236)                                           # the shot runs on into an empty page
        elif t < 9.85 or (9.85 <= t < 10.15):
            f = C.copy()                                                # 'wait': real frames
            if dirty and t < 8.5:
                f = _spinner(f, t)
            if t >= 8.5:
                f[80:200, 130:520] = 150
            if t >= 9.85:                                               # the dissolve into the camera footage
                u = (t - 9.85) / 0.3
                g = tex[:, (k * 3) % 640:(k * 3) % 640 + 640]
                mix = (1 - u) * f.astype(np.float32) + u * g
                if dirty:
                    mix *= 1.0 - 0.5 * math.sin(math.pi * u)            # two half-opaque layers over a dark ground
                f = np.clip(mix, 0, 255).astype(np.uint8)
        elif t < 13.0:                                                  # 'harbour': moving camera footage
            kk = min(k, 377) if dirty else k                            # dirty: the clip runs out 12 frames early
            f = np.clip(tex[:, (kk * 3) % 640:(kk * 3) % 640 + 640], 0, 255).astype(np.uint8)
            f[296:360, 596:620] = 128                                   # keep the two marker spots of the selftest reader neutral
        else:
            f = card(50)
            if dirty and t >= 13.3:
                f[100:260, 120:520] = 200                               # a headline lands in one frame
        out.append(f)
    return out


def _texture(seed, level=110.0, depth=45.0, W=640, H=180, cell=16):
    """a camera picture for the fixtures: random blocks that survive the encode, twice as wide as the frame so that a
    shot can travel across it."""
    rng = np.random.default_rng(seed)
    t = rng.standard_normal((H // cell + 1, W // cell)).repeat(cell, axis=0).repeat(cell, axis=1)[:H]
    return np.clip(level + depth * t, 0, 255).astype(np.float32)


def _view(tex, j, W=320):
    """the frame a camera shot shows on its j-th frame: the picture travels one pixel a frame."""
    return tex[:, j:j + W]


def _page(seed, ground=236, W=320, H=180):
    """a small product page: ground, header band, side rail, rows of text-like bars (a dark page with ground under 128)."""
    rng = np.random.default_rng(seed)
    light = ground > 128
    f = np.full((H, W), ground, np.float32)
    f[0:14, :] = 64 if light else 200
    f[14:, 0:42] = ground - 22 if light else ground + 22
    for i in range(12):
        y = 26 + i * 12
        for x in range(55, 55 + int(rng.integers(80, 210)), 4):
            f[y:y + 5, x:x + 2] = 40 if light else 215
    return f


def _quay_frames(dirty, faded=False):
    """a 320x180 film that opens and closes on camera footage: 'quay' 3 s, 'crane' 2 s (brighter; the timeline lists
    no cut between the two), 'console' 3 s (a product recording that navigates once), 'badge' (a still), 'dusk' 2 s, to
    the last frame. Clean: an eased fade-in and fade-out, the still stays 18 frames. Dirty: the quay window crosses two
    cuts of its source (another picture, about as bright, for its first 16 and its last 12 frames), the crane shot
    flashes for one frame and then jumps in exposure, the still stays 12 frames, and the dusk shot changes picture 10
    frames before the film ends.
    `faded` is the dirty film with three things more. It fades in from black over its first 20 frames and out to black
    over its last 15, so the wrong pictures at its two ends lie under a fade. The console shows its first page again
    for 10 frames (two changes of the product's own, close together, twice). The dusk shot shows another picture for
    6 frames in its middle (two changes that the timeline does not list, inside one camera shot)."""
    Q, C, D = _texture(21, 110), _texture(22, 136), _texture(23, 80)
    X, Y, Z = _texture(24, 105), _texture(25, 105), _texture(26, 84)
    P1, P2, P3 = _page(1), _page(2, ground=34), _page(3)
    badge = 12 if dirty else 18
    n = 240 + badge + 60
    out = []
    for k in range(n):
        if k < 90:
            f = _view(X if dirty and k < 16 else Y if dirty and k >= 78 else Q, k)
            if not dirty and k < 3:
                f = f * (0.0, 0.7, 0.92)[k]                             # the film's own fade-in, eased: most of it on the first step
        elif k < 150:
            f = _view(C, k - 90) + (30.0 if dirty and k == 105 else 0.0) + (20.0 if dirty and k >= 120 else 0.0)
        elif k < 240:
            f = P1 if k < 195 or (faded and 205 <= k < 215) else P2
        elif k < 240 + badge:
            f = P3
        else:
            j = k - 240 - badge
            f = _view(Z if dirty and k >= n - 10 else Y if faded and 18 <= j < 24 else D, j)
            if not dirty and k >= n - 3:
                f = f * (0.3, 0.08, 0.0)[k - (n - 3)]                   # the film's own fade-out, eased the same way
        if faded:
            f = f * min(1.0, (k + 1) / 20.0) * min(1.0, (n - 1 - k) / 15.0)        # a plain fade at each end: a little on every frame
        out.append(np.clip(f, 0, 255).astype(np.uint8))
    return out


def _dissolve_frames():
    """a 320x180 film of flat plates, 14.5 s, with five half-second dissolves that end on their cuts, each drawn as the
    seam library draws one: the frame on which the window opens shows the outgoing picture alone, the frame of the cut
    the incoming one. Two are faults: the first dims by 52 levels half way (1.5-2.0 s), the second is a card that fades
    toward the ground and is gone before the shot appears on the cut (4.0-4.5 s). Three are honest, each a straight mix
    in equal steps: from a bright card into a page that brightens by 30 levels in the half second after the cut
    (7.0-7.5 s), from a white picture into a black one (10.0-10.5 s), and from a dark picture into a bright shot that
    darkens by 8 levels on the frame after the cut (12.0-12.5 s). The changes of level at 3, 6, 9 and 11.5 s are plain
    cuts."""
    def level(k):
        if k < 90:
            return 235.0 - (52.0 * math.sin(math.pi * (k - 45) / 15.0) if 45 <= k <= 60 else 0.0)
        if k < 180:
            return 200.0 if k < 120 else 200.0 - 173.0 * (k - 120) / 15.0 if k < 135 else 180.0
        if k < 270:
            return 236.0 if k < 210 else 236.0 - 140.0 * (k - 210) / 15.0 if k < 225 else min(126.0, 96.0 + 2.0 * (k - 225))
        if k < 345:
            return 236.0 if k < 300 else max(16.0, 236.0 - 220.0 * (k - 300) / 15.0)
        return 96.0 if k < 360 else 96.0 + 140.0 * (k - 360) / 15.0 if k < 375 else 236.0 if k == 375 else 228.0
    return [np.full((180, 320), int(round(level(k))), np.uint8) for k in range(435)]


def _series(D, A=None, L=None, sd=None, span=None):
    """a hand-made scan for the unit checks: the change of every frame, with a picture (deviation 30, range 200) and a
    steady luma of 100 unless given."""
    n = len(D)
    full = lambda v, d: np.array(v if v is not None else [d] * n, dtype=float)
    return {'n': n, 'diff': np.array(D, dtype=float), 'active': full(A, 1.0), 'mean': full(L, 100.0), 'sd': full(sd, 30.0), 'span': full(span, 200.0)}


class _Stub(object):
    name = 'stub'


def selftest():
    import shutil, tempfile
    tmp = tempfile.mkdtemp(prefix='shot_edges_gate_')
    fails = 0

    def check(name, cond, detail=''):
        nonlocal fails
        print('  %s %s  %s' % ('PASS' if cond else 'FAIL', name, str(detail)[:260]))
        if not cond:
            fails += 1
    real_grab, seen_frames = grab, {}

    def grab_once(film, k, fps):                                         # the rows run many times on the same small films: decode a frame once
        if (film, k) not in seen_frames:
            seen_frames[(film, k)] = real_grab(film, k, fps)
        return seen_frames[(film, k)]
    globals()['grab'] = grab_once
    try:
        t_all = time.time()
        # ---- units: loading lines
        pats = term_patterns(TERMS)
        seg = lambda *texts: [{'text': t, 'box': [0, 0, 10, 10]} for t in texts]
        hit = lambda t: [x[0] for x in loading_lines(seg(t), pats)]
        check('loading line: a status line starts with the term and is short',
              hit('Loading workspace') == ['loading'] and hit('Please wait') == ['please wait'] and hit('Thinking...') == ['thinking']
              and hit(BULLET + ' Working on it' + ELLIPSIS) == ['working'] and hit('1oading orders') == ['loading'])
        check('loading line: a sentence, a longer word and a term inside a line are not status lines',
              hit('Working capital by region for the last four quarters') == [] and hit('Workload by team') == [] and hit('Downloading report') == []
              and hit('Orders loading dock 4') == [] and hit('Acme Console') == [])
        one = lambda text, box: {'text': text, 'box': box}
        work, load = pats[1][1], pats[0][1]
        check('loading line: a label that is on the other frame too belongs to the page, a new line does not',
              also_on(one('Working hours', [480, 40, 150, 16]), work, [one('Acme Console', [8, 6, 120, 14]), one('Working h0urs', [481, 40, 150, 16])])
              and not also_on(one('Working', [300, 400, 80, 16]), work, [one('Working hours', [480, 40, 150, 16])])
              and not also_on(one('Loading orders', [250, 170, 140, 16]), load, [one('Acme Console', [8, 6, 120, 14]), one('Orders', [250, 170, 60, 16])]))
        check('loading line: a typed question that starts with a term is the same line growing, not a passing state',
              also_on(one('Loading times by port?', [100, 300, 260, 18]), load, [one('Loading ti', [100, 301, 120, 18])])
              and not also_on(one('Loading times by port?', [100, 300, 260, 18]), load, [one('Which regions missed', [100, 300, 240, 18])]))
        # ---- units: luma events
        base = [100.0] * 60
        L = np.array(base[:20] + [130.0] + base[21:30] + [112.0] * 30)             # a pop at 20, a step at 30
        ev = luma_events(L, 30, D_LUMA)
        check('luma: one bright frame is a pop, a level change that stays is a step',
              [(e['kind'], e['k'], round(e['size'])) for e in ev] == [('pop', 20, 30), ('step', 30, 12)], ev)
        ramp = np.array([40.0] * 20 + [40 + 200 * (i + 1) / 9.0 for i in range(9)] + [240.0] * 20)
        check('luma: a nine-frame fade between a dark and a bright scene is neither', luma_events(ramp, 30, D_LUMA) == [], luma_events(ramp, 30, D_LUMA))
        dim = np.array([235.0] * 20 + [235 - 52 * math.sin(math.pi * (i + 1) / 16.0) for i in range(15)] + [235.0] * 20)
        ev = luma_events(dim, 30, D_LUMA)
        check('luma: a crossfade that dims in the middle is one dip', len(ev) == 1 and ev[0]['kind'] == 'dip' and 50 <= -ev[0]['size'] <= 53, ev)
        slow = np.array([200 - 60 * math.sin(math.pi * i / 90.0) for i in range(91)])
        check('luma: a slow three-second fall and rise is not a dip', luma_events(slow, 30, D_LUMA) == [])
        flash = np.array([60.0] * 20 + [130.0, 114.0, 101.0, 90.0, 81.0, 74.0, 68.0, 64.0, 61.0] + [60.0] * 20)
        ev = luma_events(flash, 30, D_LUMA)
        check('luma: a flash that decays is a step, not a pop', [e['kind'] for e in ev] == ['step'] and ev[0]['k'] == 20, ev)
        exm = np.zeros(len(L) + 1, dtype=bool); exm[29:32] = True
        check('luma: a step on a declared cut is not reported', [e['kind'] for e in luma_events(L, 30, D_LUMA, exm)] == ['pop'])
        two = [{'clip': 'q', 'kind': 'still', 'ks': 30, 'kz': 60}, {'clip': 'send', 'kind': 'seq', 'ks': 60, 'kz': 120}]
        check('where_is(): inside a still, inside real frames, on a hand-off that is no declared cut, on a card',
              [where_is(k, two) for k in (45, 90, 60, 30, 130)] == [('footage', "on 'q'"), ('playback', "on 'send'"), ('footage', "between 'q' and 'send'"),
                                                                   ('recreated', 'on a recreated card'), ('recreated', 'on a recreated card')], [where_is(k, two) for k in (45, 90, 60, 30, 130)])
        check('judge(): where an event sits decides what it costs',
              [judge('step', 'footage', 'product'), judge('step', 'playback', 'product'), judge('step', 'recreated', 'product'),
               judge('step', 'recreated', 'boardroom'), judge('dip', 'recreated', 'boardroom'), judge('pop', 'recreated', 'product'),
               judge('dip', 'dissolve', 'product'), judge('pop', 'footage', 'showreel')] ==
              ['fail', 'note', 'warn', 'fail', 'warn', 'fail', 'fail', 'note'])
        cam = [{'clip': 'quay', 'kind': 'seq', 'broll': True, 'ks': 30, 'kz': 120}, {'clip': 'photo', 'kind': 'still', 'broll': True, 'ks': 120, 'kz': 180}]
        check('where_is() and judge(): inside camera footage that plays real frames a pop or a step fails and a dip is noted; a photograph is a still like any other',
              where_is(60, cam) == ('camera', "inside the camera footage 'quay'") and where_is(150, cam) == ('footage', "on 'photo'")
              and [judge(k, 'camera', 'product') for k in ('pop', 'step', 'dip')] == ['fail', 'fail', 'note'] and judge('step', 'camera', 'showreel') == 'note')
        check('the thresholds stand as they were: pop 6, step 10, dip 10, blank 5 and 40',
              (D_LUMA['pop'], D_LUMA['step'], D_LUMA['dip'], D_EDGES['blank_sd'], D_EDGES['blank_span']) == (6.0, 10.0, 10.0, 5.0, 40.0))
        # ---- units: a change of picture, the film's own fade, short shots
        quiet = [0.3] * 20
        pc = lambda S: [(c['k'], c['full']) for c in picture_cuts(S)]
        one = _series(quiet + [8.0] + quiet)
        check('picture cut: 8 levels of change in one frame with quiet frames on both sides is a cut, also when the brightness does not move',
              pc(one) == [(20, True)] and luma_events(one['mean'], 30, D_LUMA) == [], pc(one))
        check('picture cut: a change under 5 levels, a fast move (the frame before changes by half as much) and a nine-frame dissolve are not cuts',
              pc(_series(quiet + [4.9] + quiet)) == [] and pc(_series(quiet[:19] + [4.0, 8.0] + quiet)) == [] and pc(_series(quiet + [12.0] * 9 + quiet)) == [])
        check('picture cut: one frame of another picture changes twice in a row, so neither change stands alone (only its brightness can give it away, as a pop)',
              pc(_series(quiet + [30.0, 30.0] + quiet)) == [])
        check('picture cut: full-frame from 60 % of the cells; a change on the last frame of the film has one side only',
              pc(_series(quiet + [8.0] + quiet, A=[0.0] * 20 + [0.59] + [0.0] * 20)) == [(20, False)]
              and pc(_series(quiet + [8.0] + quiet, A=[0.0] * 20 + [0.6] + [0.0] * 20)) == [(20, True)] and pc(_series(quiet + quiet + [9.0])) == [(40, True)])
        still60 = [0.3] * 60
        fin = _series([0.0, 77.0, 24.0, 9.0] + still60, sd=[0.0, 21.0, 27.6] + [30.0] * 61, span=[0.0, 140.0, 184.0] + [200.0] * 61)
        check("the film's own fade-in, eased so that its first step is the largest, is not a cut; the same change with a picture before it is one",
              pc(fin) == [] and pc(_series([0.3, 77.0, 24.0, 9.0] + still60)) == [(1, True)], pc(fin))
        fout = _series(still60 + [0.3, 56.0, 17.6, 6.4], sd=[30.0] * 61 + [9.0, 2.4, 0.0], span=[200.0] * 61 + [60.0, 16.0, 0.0])
        check("the film's own fade-out is not a cut; a change of picture in the last second that does not run down to a flat frame is one",
              pc(fout) == [] and pc(_series(still60 + [0.3, 56.0, 0.3, 0.3])) == [(61, True)], pc(fout))
        mid = _series([0.3] * 50 + [60.0] + [0.3] * 50, sd=[30.0] * 45 + [0.0] * 5 + [30.0] * 51, span=[200.0] * 45 + [0.0] * 5 + [200.0] * 51)
        check('a cut out of a flat frame in the middle of the film is a cut: only the first and the last second allow for a fade', pc(mid) == [(50, True)], pc(mid))
        ease = _series([0.0, 0.3, 0.7, 2.1, 6.8, 21.6, 68.5] + still60, sd=[0.0, 0.1, 0.5, 1.4, 4.5, 14.2] + [45.0] * 61, span=[0.0, 0.6, 2.0, 6.2, 19.8, 63.0] + [200.0] * 61)
        check("the film's own fade-in, eased the other way so that its last step is the largest, is not a cut either: a flat frame lies two frames back", pc(ease) == [], pc(ease))
        under = _series([0.0] + [4.7] * 15 + [40.0] + [4.7] * 4 + still60, sd=[0.0] + [2.2 * i for i in range(1, 16)] + [37.0, 38.5, 40.0, 41.5, 43.0] + [45.0] * 60,
                        span=[0.0] + [10.0 * i for i in range(1, 16)] + [200.0] * 65)
        tail = _series(still60 + [6.0] * 5 + [38.0] + [6.0] * 9, sd=[45.0] * 60 + [42.0 - 3.0 * i for i in range(15)], span=[200.0] * 60 + [200.0 - 14.0 * i for i in range(15)])
        check("a change of picture UNDER the film's fade is a cut all the same. Frame 16 of a 20-frame fade-in stands alone and the flat frame the fade starts from "
              "lies 14 frames back; a change 10 frames before the end of a 15-frame fade-out is one too", pc(under) == [(16, True)] and pc(tail) == [(65, True)], (pc(under), pc(tail)))

        def lead(d, k=20, n=80):                                                            # a step that stands alone on frame k; the nearest flat frame lies d frames before it
            return _series([0.3] * k + [40.0] + [0.3] * (n - k - 1), sd=[1.0] * (k - d + 1) + [6.0 + 2.0 * i for i in range(d)] + [45.0] * (n - k - 1),
                           span=[10.0] * (k - d + 1) + [200.0] * (n - k + d - 1))

        def trail(d, k=70, n=80):                                                           # the same at the end of the film: the flat frame is the d-th frame from the step on
            return _series([0.3] * k + [40.0] + [0.3] * (n - k - 1), sd=[45.0] * k + [20.0 - 2.0 * i for i in range(d - 1)] + [1.0] * (n - k - d + 1),
                           span=[200.0] * (k + d - 1) + [10.0] * (n - k - d + 1))
        check("the reach of the film's own fade is 4 frames at 30 a second and 8 at 60: a flat frame that close to a step that stands alone makes the step the fade, "
              "one frame further it is a cut, at the start and at the end of the film",
              pc(lead(4)) == [] and pc(lead(5)) == [(20, True)] and pc(trail(4)) == [] and pc(trail(5)) == [(70, True)]
              and picture_cuts(lead(8, k=40), fps=60) == [] and [c['k'] for c in picture_cuts(lead(9, k=40), fps=60)] == [40],
              (pc(lead(4)), pc(lead(5)), pc(trail(4)), pc(trail(5))))
        C4 = [{'k': 16, 'full': True}, {'k': 118, 'full': True}, {'k': 124, 'full': False}, {'k': 130, 'full': True}, {'k': 346, 'full': True}]
        ss = lambda cuts, n=2880, limit=18: [(s['k0'], s['k1'], s['edge']) for s in short_shots(cuts, n, limit)]
        check('short shot: under 18 frames between two full-frame cuts, or between one and the first frame of the film; a cut on part of the frame does not count',
              ss(C4) == [(0, 16, 'first'), (118, 130, None)], ss(C4))
        check('short shot: 18 frames are not short; the last 17 frames of the film are',
              ss([{'k': 100, 'full': True}, {'k': 118, 'full': True}]) == [] and ss([{'k': 100, 'full': True}], n=117) == [(100, 117, 'last')]
              and ss([{'k': 100, 'full': True}], n=118) == [])
        # ---- units: what the standalone scan lists
        rows_of = lambda ev: [(e['kind'], e['k']) for e in ev]
        Lc = [110.0] * 40 + [110 - 2.0 * (i + 1) for i in range(9)] + [236.0] * 40          # the picture fades down by 18, then cuts to a bright page
        ev = film_events(_series([0.3] * 40 + [2.0] * 9 + [144.0] + [0.3] * 39, L=Lc), 30)
        check('listing: a dip that ends on a step is one line, the cut, with the fall before it',
              rows_of(ev) == [('cut', 49)] and round(ev[0]['fall']['left'] - ev[0]['fall']['b']) == 18
              and 'before it the luma falls by 18.0 (luma 110.0 at 1.300 s -> 92.0)' in _event_line(ev[0], 30), [_event_line(e, 30) for e in ev])
        ev = film_events(_series([0.3] * 40 + [70.0] + [0.3] * 8 + [42.0] + [0.3] * 40, L=[120.0] * 40 + [50.0] * 9 + [92.0] * 41), 30)
        check('listing: a darker picture between two cuts is the two cuts (and a short shot when it stays under 18 frames), not a dip on top of them',
              rows_of(ev) == [('cut', 40), ('short shot', 40), ('cut', 49)] and not any('fall' in e or 'rise' in e for e in ev), [_event_line(e, 30) for e in ev])
        ev = film_events(_series([1.0] * len(dim), L=dim), 30)
        check('listing: a dip that rises as slowly as it fell is its own line, with both shoulders and the window between them',
              rows_of(ev) == [('dip', 27)] and '(luma 235.0 at 0.633 s -> 183.0 -> 235.0 at 1.167 s)' in _event_line(ev[0], 30), [_event_line(e, 30) for e in ev])
        Lf = [236.0] * 40 + [236 - 219 * (i + 1) / 9.0 for i in range(9)] + [17 + 8 * (i + 1) / 9.0 for i in range(9)] + [25.0] * 40
        sdf, spf = [30.0] * len(Lf), [200.0] * len(Lf)
        sdf[48] = spf[48] = 0.0                                                             # the lowest frame is flat
        ev = film_events(_series([3.0] * len(Lf), L=Lf, sd=sdf, span=spf), 30)
        check('listing: a fade through a flat frame is listed whatever its depth (8 levels here) and says so; the same dip with a picture on its lowest frame is not listed',
              [(e['kind'], e['k'], e.get('flat')) for e in ev] == [('dip', 48, True)] and round(-ev[0]['size']) == 8
              and _event_line(ev[0], 30).endswith('a fade through a flat frame') and film_events(_series([3.0] * len(Lf), L=Lf), 30) == [], [_event_line(e, 30) for e in ev])
        Lv = [110.0] * 60 + [110 - 14 * (1 - abs(j - 28) / 28.0) for j in range(57)] + [110.0] * 60
        vee = lambda rate: rows_of(film_events(_series([1.0] * len(Lv), L=Lv), rate))
        check('frame rate: the dip half-window follows it (a dim of 14 levels over 0.9 s is a dip at 60 frames a second, and none if 30 were assumed)',
              vee(60) == [('dip', 88)] and vee(30) == [], (vee(60), vee(30)))
        two = lambda gap: _series([0.3] * 50 + [40.0] + [0.3] * (gap - 1) + [40.0] + [0.3] * 50)
        shorts = lambda S, rate: [(e['k'], e['k1']) for e in film_events(S, rate) if e['kind'] == 'short shot']
        check('frame rate: a short shot is under 0.6 s (15 frames at 25, 18 at 30, 36 at 60): 16 frames are short at 30 only, 24 frames at 60 only',
              shorts(two(16), 25) == [] and shorts(two(16), 30) == [(50, 66)] and shorts(two(24), 30) == [] and shorts(two(24), 60) == [(50, 74)])
        twice = _series([6.0, 0.0] * 20 + [60.0, 0.0] + [6.0, 0.0] * 20)                     # 30-frame material shown twice: every second change is nil
        check('frame rate: at 60 frames a second the change on either side is looked for two frames each way, so movement between two repeated frames is not a cut and a cut still is',
              [c['k'] for c in picture_cuts(twice, fps=60)] == [40], [c['k'] for c in picture_cuts(twice, fps=60)])
        # ---- units: footage that repeats frames at the film's own rate
        kcuts = lambda D, rate=30: [c['k'] for c in picture_cuts(_series(D), fps=rate)]
        half = [0.0] + [6.0, 0.1] * 30                                                      # half speed: a change, a repeat, a change, a repeat
        check('repeated frames: footage shown twice a frame in a 30-frame film (half speed) moves on every second frame, and that movement is not a cut; '
              'read with no regard for repeats it would be 30 of them',
              kcuts(half) == [] and sum(1 for k in range(1, len(half) - 1) if half[k] >= 5 and half[k] >= 2.5 * max(half[k - 1], half[k + 1])) == 30, kcuts(half))
        check('repeated frames: footage shown three times a frame, and footage with one frame in six repeated (25 on 30), give no cut either',
              kcuts([0.0] + [6.0, 0.1, 0.1] * 20) == [] and kcuts([0.0] + [6.0, 6.0, 6.0, 6.0, 6.0, 0.1] * 10) == [], kcuts([0.0] + [6.0, 0.1, 0.1] * 20))
        check('repeated frames: a cut inside footage shown twice a frame is still a cut, and so is one that follows a single repeated frame',
              kcuts([0.0] + [6.0, 0.1] * 15 + [60.0, 0.1] + [6.0, 0.1] * 15) == [31] and kcuts([0.3] * 20 + [2.0, 2.0, 2.0, 0.05, 30.0] + [2.0] * 20) == [24],
              kcuts([0.0] + [6.0, 0.1] * 15 + [60.0, 0.1] + [6.0, 0.1] * 15))
        check('repeated frames: a picture that is on screen for two frames is not footage shown twice. Both of its cuts are found: on a still page, at the end of '
              'a moving shot (a window that runs two frames into the next take of its source), and before a still shot whose encoder noise comes and goes like repeats',
              kcuts(quiet + [40.0, 0.0, 40.0] + quiet) == [20, 22] and kcuts([2.0] * 20 + [11.5, 0.3, 12.5] + [2.0] * 20) == [20, 22]
              and kcuts([2.0] * 20 + [11.5, 0.3, 12.5] + [0.001, 0.02] * 10) == [20, 22], kcuts(quiet + [40.0, 0.0, 40.0] + quiet))
        Lt = [16.0] * 10 + [16.0 + 11.0 * (i // 2 + 1) for i in range(20)] + [126.0] * 10    # a ten-step fade in material shown twice: the luma moves on every second frame
        Dt = [0.3] * 10 + [11.0, 0.05] * 10 + [0.3] * 10
        steps = lambda L, D=None, A=None: [e['k'] for e in luma_events(np.array(L), 60, D_LUMA, series=None if D is None else _series(D, A=A)) if e['kind'] == 'step']
        check('repeated frames: a fade in material shown twice a frame is not a row of steps once the scan is at hand (ten steps without it); '
              'a real step in such material still is one',
              steps(Lt, Dt) == [] and len(steps(Lt)) == 10
              and steps([100.0] * 20 + [130.0] * 20, [2.0, 0.05] * 10 + [35.0, 0.05] + [2.0, 0.05] * 9) == [20], (steps(Lt, Dt), steps(Lt)))
        Lm = [60.0] * 10 + [60.0 + 12.0 * (i // 2 + 1) for i in range(8)] + [108.0] * 10     # four marks land on a still card, two frames apart, 12 levels each
        Dm = [0.0] * 10 + [12.0, 0.0] * 4 + [0.0] * 10
        small = lambda D: [0.08 if d else 0.0 for d in D]                                    # each mark changes 8 % of the picture
        Dc = [0.0] * 10 + [12.0, 0.0] * 4 + [17.0] + [0.3] * 20
        check('repeated frames: marks that land one after the other on a still card, two frames apart, each change a small part of the picture. That is not repeated '
              'footage: each of them is still a step, and a cut that follows them is still a cut (with the marks on the whole picture both would be read as footage shown twice)',
              steps(Lm, Dm, small(Dm)) == [10, 12, 14, 16] and steps(Lm, Dm) == []
              and [(c['k'], c['full']) for c in picture_cuts(_series(Dc, A=small(Dc[:18]) + [0.97] + [0.0] * 20))] == [(10, False), (12, False), (14, False), (16, False), (18, True)]
              and kcuts(Dc) == [], (steps(Lm, Dm, small(Dm)), kcuts(Dc)))
        # ---- units: wordless hold
        ph = [{'name': 'hook', 'start': 0.0, 'dur': 5.0}, {'name': 'title', 'start': 5.5, 'dur': 3.0}, {'name': 'orders', 'start': 10.7, 'dur': 2.0},
              {'name': 'ask', 'start': 16.6, 'dur': 3.0}, {'name': 'answer', 'start': 22.0, 'dur': 2.0}]
        G = gaps(ph)
        check('wordless: every gap between phases is listed', [(g['after'], g['gap']) for g in G] == [('hook', 0.5), ('title', 2.2), ('orders', 3.9), ('ask', 2.4)], G)
        R = check_hold(ph, D_HOLD, None, {})
        check('wordless: with no bed 2.2 s and 2.4 s warn, 3.9 s fails', len(R['warns']) == 2 and len(R['fails']) == 1 and "3.90 s after 'orders'" in R['fails'][0], (R['fails'], R['warns']))
        R = check_hold(ph, D_HOLD, None, {'orders': 'the order table is read in silence'})
        check('wordless: "silent" on the phase declares the hold', not R['fails'] and 'the order table is read in silence' in R['allowed'][0], R['allowed'])
        R = check_hold(ph, dict(D_HOLD, allow=[[12.5, 16.7, 'harbour footage with its own sound']]), None, {})
        check('wordless: an allow window declares it too', not R['fails'] and len(R['warns']) == 2 and 'its own sound' in R['allowed'][0], R['allowed'])
        R = check_hold(ph, D_HOLD, 'music/bed.mp3', {})
        check('wordless: under a music bed the gaps are listed and not judged', not R['fails'] and not R['warns'] and len(R['gaps']) == 4)
        over = gaps([{'name': 'a', 'start': 0.0, 'dur': 9.0}, {'name': 'b', 'start': 2.0, 'dur': 1.0}, {'name': 'c', 'start': 9.5, 'dur': 1.0}])
        check('wordless: a gap is measured from the end of everything said so far', [(g['after'], g['gap']) for g in over] == [('a', -7.0), ('a', 0.5)], over)
        # ---- the films
        os.makedirs(os.path.join(tmp, 'out'))
        for name, kind in (('page', 'still'), ('typed', 'seq'), ('wait', 'seq'), ('harbour', 'seq')):
            os.makedirs(os.path.join(tmp, 'broll', name))
            open(os.path.join(tmp, 'broll', name, 'f_001.jpg'), 'wb').write(b'')
            json.dump({'kind': kind, 'frames': 1 if kind == 'still' else 90, 'fps': 30}, open(os.path.join(tmp, 'broll', name, 'meta.json'), 'w'))
        json.dump([{'name': 'page', 'kind': 'still'}, {'name': 'harbour', 'kind': 'seq', 'broll': True}], open(os.path.join(tmp, 'clips.json'), 'w'))
        clean, dirty = os.path.join(tmp, 'out', 'clean.mp4'), os.path.join(tmp, 'out', 'dirty.mp4')
        _encode(clean, _film_frames(False)); _encode(dirty, _film_frames(True))
        tl = {'total': 15.0, 'cuts': [1.0, 4.0, 7.0, 13.0], 'seams': [], 'phases': ph[:2],
              'shots': [{'clip': 'page', 't0': 1.0, 't1': 4.0}, {'clip': 'typed', 't0': 4.0, 't1': 7.0, 'play': {'at': 4.45}},
                        {'clip': 'wait', 't0': 7.0, 't1': 10.0, 'play': {'at': 7.0}}, {'clip': 'harbour', 't0': 10.0, 't1': 13.0, 'seam': True}]}
        qa = {'shot_edges': {'dissolves': [[9.85, 10.15]]}, 'luma_steps': {}, 'wordless_hold': {}, 'seam_edges': 1.0}

        def ctx(film, **over):
            c = {'project': tmp, 'film': film, 'fps': 30, 'dur': 15.0, 'timeline': tl, 'cfg': {'name': 'film'}, 'qa': qa, 'name': 'film'}
            c.update(over)
            return c
        S = scan(clean)
        check('scan(): one number per frame, the film read once', S['n'] == 450 and scan(clean) is S, S['n'])
        raw = [(e['kind'], e['k']) for e in luma_events(S['mean'], 30, D_LUMA)]
        check('the scan with no timeline (--luma): a hard cut between two different brightness levels shows up as a step',
              all(('step', k) in raw for k in (30, 210, 390)) and not any(kind == 'pop' for kind, _ in raw), raw)
        rows = shot_rows(ctx(clean), windows(ctx(clean)), S['n'], 30, 1.0)
        check('shot_rows(): the shots on either side of the dissolve are read outside its window',
              [(r['clip'], r['ka'], r['ke']) for r in rows] == [('page', 30, 120), ('typed', 120, 210), ('wait', 210, 296), ('harbour', 305, 390)],
              [(r['clip'], r['ka'], r['ke']) for r in rows])
        led = dict(tl, seams=[{'id': 'page->typed', 'cut': 4.0, 't0': 3.66, 't1': 4.42, 'type': 'cut', 'technique': 'cut-the-curve'},
                              {'id': 'gl', 'cut': 7.0, 'type': 'gl', 'technique': 'warpDissolve', 'dur': 0.4, 'split': 0.5},
                              {'id': 'join', 'cut': 13.0, 't0': 12.85, 't1': 13.15, 'type': 'cut', 'technique': 'dissolve'}])
        W = windows(ctx(clean, timeline=led, qa={}))
        check('windows(): ledger rows carry their window; only a row named as a dissolve (and no shader row) is a dissolve window',
              [(w['id'], w['t0'], w['t1'], w['dissolve']) for w in W] == [('page->typed', 3.66, 4.42, False), ('gl', 6.8, 7.2, False), ('join', 12.85, 13.15, True)], W)
        rows = shot_rows(ctx(clean, timeline=led, qa={}), W, S['n'], 30, 1.0)
        check('shot_rows(): a shot that leaves through a seam is read on the last frame before the window opens',
              [(r['clip'], r['ka'], r['ke']) for r in rows][:3] == [('page', 30, 110), ('typed', 133, 204), ('wait', 216, 300)], [(r['clip'], r['ka'], r['ke']) for r in rows])
        ex = exempt(ctx(clean, timeline=led), W, S['n'], 30, 1.0, [[5.0, 5.2, 'x']])
        check('exempt(): cuts, seam windows that are not dissolves, allow windows and the film ends are declared; a dissolve window is judged',
              bool(ex[110]) and bool(ex[133]) and bool(ex[120]) and bool(ex[150]) and not ex[145] and not ex[160] and not ex[380] and bool(ex[10]) and bool(ex[440]),
              [k for k in (110, 133, 120, 150, 145, 160, 380, 10, 440) if ex[k]])
        # ---- a ledger dissolve ends on its cut, and the exporter lists that cut among the cuts of the timeline
        endc = dict(tl, seams=[{'id': 'end-on-cut', 'cut': 13.0, 't0': 12.5, 't1': 13.0, 'type': 'dissolve', 'technique': 'dissolve'}])
        Wc = windows(ctx(clean, timeline=endc, qa={}))
        exc = exempt(ctx(clean, timeline=endc, qa={}), Wc, S['n'], 30, 1.0, [])
        check('exempt(): a cut that ends a dissolve window belongs to the dissolve and is judged with it; the other cuts stay declared, and the '
              'picture row still takes the window and its cut as planned',
              [w['dissolve'] for w in Wc] == [True] and not exc[375:392].any() and bool(exc[120]) and bool(exc[210])
              and bool(declared(ctx(clean, timeline=endc, qa={}), Wc, S['n'], 30)[374:392].all()), [k for k in (120, 210, 375, 389, 390, 391) if exc[k]])
        old = exc.copy(); old[389:392] = True                              # the cut marked as planned, which hid both faults below
        side = lambda v: [float(v)] * 375
        dims = np.array(side(235) + [235 - 52 * math.sin(math.pi * (i + 1) / 16.0) for i in range(15)] + [235.0] * 60)
        ev = luma_events(dims, 30, D_LUMA, exc)
        check('a ledger dissolve that dims toward the ground is a dip, also when its window ends on a cut of the timeline',
              [(e['kind'], e['k']) for e in ev] == [('dip', 382)] and 50 <= -ev[0]['size'] <= 53 and luma_events(dims, 30, D_LUMA, old) == [], ev)
        gone = np.array(side(200) + [200 - 173 * (i + 1) / 15.0 for i in range(15)] + [180.0] * 60)
        ev = luma_events(gone, 30, D_LUMA, exc)
        check('a card that fades to the ground before the next shot appears on the cut is a dip and a step on the frame of the cut',
              [(e['kind'], e['k']) for e in ev] == [('dip', 389), ('step', 390)] and round(ev[1]['size']) == 153 and luma_events(gone, 30, D_LUMA, old) == [], ev)
        honest = lambda a, b: np.array(side(a) + [a + (b - a) * (i + 1) / 16.0 for i in range(15)] + [float(b)] * 60)
        check('an honest dissolve, equal steps of brightness from one side to the other with the last step on the cut, gives no event (a bright page '
              'into darker footage, a dark card into a bright page)',
              luma_events(honest(236, 96), 30, D_LUMA, exc) == [] and luma_events(honest(27, 236), 30, D_LUMA, exc) == [],
              (luma_events(honest(236, 96), 30, D_LUMA, exc), luma_events(honest(27, 236), 30, D_LUMA, exc)))
        # ---- the row tells luma_events() where the window is: frame 375 is on screen when it opens and frame 390 is the frame
        # of its cut. A dip inside it is then held against those two frames, and a shot outside it against its own frames.
        win = [(375, 390)]
        brief = lambda ev: [(e['kind'], e['k'], round(e['size'])) for e in ev]
        inwin = lambda L, ex=exc: brief(luma_events(np.asarray(L, dtype=float), 30, D_LUMA, ex, spans=win))
        ev = luma_events(dims, 30, D_LUMA, exc, spans=win)
        check('a dissolve that dims toward the ground in its middle is still a dip: darker than both ends of its window',
              brief(ev) == [('dip', 382, -42)] and ev[0].get('ends') is True and (ev[0]['from'], ev[0]['to']) == (375, 390)
              and round(ev[0]['a']) == 225 and round(ev[0]['b']) == 183, ev)
        check('a card that fades to the ground before the shot appears on the cut is still a dip inside the window and a step on the frame of the cut',
              inwin(gone) == [('dip', 389, -153), ('step', 390, 153)], inwin(gone))
        then = lambda a, b, tail: np.array(list(honest(a, b)[:391]) + list(tail) + [float(tail[-1])] * (59 - len(tail)))     # frame 391 on: what the shot does
        rises = then(236, 96, [96 + 2.0 * (i + 1) for i in range(15)])
        check('an honest dissolve from a bright card into a page that brightens by 30 levels in the half second after the cut gives no event; '
              'held against the half second on each side it was a dip of 30 on the frame of the cut',
              inwin(rises) == [] and brief(luma_events(rises, 30, D_LUMA, exc)) == [('dip', 390, -30)], (inwin(rises), brief(luma_events(rises, 30, D_LUMA, exc))))
        check('an honest dissolve between two pictures of very different brightness, in equal steps, gives no event (a bright page into darker '
              'footage, a dark card into a bright page, white into black)',
              inwin(honest(236, 96)) == [] and inwin(honest(27, 236)) == [] and inwin(honest(255, 0)) == [],
              (inwin(honest(236, 96)), inwin(honest(27, 236)), inwin(honest(255, 0))))
        darker = [then(236, 126, [118.0]), then(96, 236, [228.0]), then(27, 236, [227.0]), then(236, 126, [126 - 0.9 * (i + 1) for i in range(10)])]
        check('a dissolve into a shot that darkens after the cut by less than a step gives no event: by 8 levels on the next frame after a dissolve '
              'that falls, by 8 and by 9 after one that rises, by 9 levels over ten frames. After a rise the frame of the cut was a pop: the last '
              'step of the mix before it, the change of the shot after it',
              [inwin(L) for L in darker] == [[], [], [], []] and [brief(luma_events(L, 30, D_LUMA, exc)) for L in darker[1:3]] == [[('pop', 390, 8)], [('pop', 390, 9)]],
              ([inwin(L) for L in darker], [brief(luma_events(L, 30, D_LUMA, exc)) for L in darker[1:3]]))
        wrong = honest(236, 96).copy(); wrong[390] = 20.0                   # the ground for one frame, on the frame of the cut
        early = honest(236, 96).copy(); early[375] = 90.5                   # the incoming picture almost at full strength on the frame on which the window opens
        check('one wrong frame on an end of the window is still a pop, and the one finding: the ground on the frame of the cut, the incoming picture '
              'on the frame on which the window opens (such an end is no measure of its picture, so the frames between are not held against it)',
              inwin(wrong) == [('pop', 390, -76)] and inwin(early) == [('pop', 375, -128)], (inwin(wrong), inwin(early)))
        low = then(236, 96, [94.0] + [94 + 2.0 * (i + 1) for i in range(16)])
        own_dip = then(236, 126, [126 - 6.0 * (i + 1) for i in range(5)] + [96.0] + [96 + 6.0 * (i + 1) for i in range(5)])
        ev = luma_events(own_dip, 30, D_LUMA, exc, spans=win)
        check('after the cut the shot is held against its own frames: a page whose darkest frame comes one frame after the cut and that then '
              'brightens gives no event, and a shot that dips by 30 levels and comes back is that shot\'s dip, measured from the frame of the cut',
              inwin(low) == [] and brief(luma_events(low, 30, D_LUMA, exc)) == [('dip', 391, -30)]
              and brief(ev) == [('dip', 395, -30)] and 'ends' not in ev[0] and ev[0]['from'] == 390, (inwin(low), brief(luma_events(low, 30, D_LUMA, exc)), ev))
        falls = np.array([57.0] * 360 + [57 - 2.0 * (i + 1) for i in range(15)] + [27 + 209 * i / 15.0 for i in range(15)] + [236.0] * 60)
        check('before the window the same holds: a dark page that darkens by 30 levels in the half second before an honest dissolve into a bright '
              'card gives no event (frame 375 shows that page alone, as the seam library draws the frame on which a window opens)',
              inwin(falls) == [] and brief(luma_events(falls, 30, D_LUMA, exc)) == [('dip', 374, -30)], (inwin(falls), brief(luma_events(falls, 30, D_LUMA, exc))))
        glare = np.array(side(120) + [120 + 100 * math.sin(math.pi * (i + 1) / 16.0) for i in range(15)] + [140.0] * 60)
        ev = luma_events(glare, 30, D_LUMA, exc, spans=win)
        check('a frame lighter than both ends of the window is reported the same way, as a peak (a dissolve over a light ground); read without '
              'the window it gave no event',
              brief(ev) == [('peak', 382, 80)] and ev[0].get('ends') is True and round(ev[0]['a']) == 140 and luma_events(glare, 30, D_LUMA, exc) == []
              and judge('peak', 'dissolve', 'product') == 'fail' and judge('peak', 'dissolve', 'showreel') == 'note', ev)
        planned = exc.copy(); planned[375:391] = True                      # luma_steps.allow over the whole window
        synced = exc.copy(); synced[389:392] = True                        # a sync point on the frame of the cut
        check('declared frames inside the window are not held against its ends: an allow window over the dissolve takes the finding out, a sync '
              'point on the frame of the cut does not hide a dissolve that dims, nor a card that fades to the ground (its step on the cut is planned)',
              inwin(dims, planned) == [] and inwin(dims, synced) == [('dip', 382, -42)] and luma_events(dims, 30, D_LUMA, synced) == []
              and inwin(gone, planned) == [] and inwin(gone, synced) == [('dip', 388, -141)], (inwin(dims, planned), inwin(dims, synced), inwin(gone, synced)))
        fake = {'sd': np.array([1.0, 3.0, 30.0]), 'span': np.array([6.0, 190.0, 220.0])}
        check('blank: a flat plate is blank, a dark frame with a few lights is not', is_blank(fake, 0, D_EDGES) and not is_blank(fake, 1, D_EDGES) and not is_blank(fake, 2, D_EDGES))
        n = 120
        move = {'diff': np.full(n, 6.0), 'active': np.full(n, 0.9)}
        move['diff'][100:] = 0.0; move['active'][100:] = 0.0
        ui = {'diff': np.zeros(n), 'active': np.zeros(n)}
        ui['diff'][20:60] = 0.8; ui['active'][20:60] = 0.05
        some = {'diff': np.where(np.arange(n) % 2 == 0, 0.9, 0.0), 'active': np.where(np.arange(n) % 2 == 0, 0.1, 0.0)}
        some['diff'][:12] = 0.0; some['active'][:12] = 0.0
        shot = {'ka': 0, 'ke': n}
        check('frozen: moving footage that holds its last frames is found; a recording that waits, types and waits is not',
              frozen_ends(move, dict(shot, broll=False)) == [('last', 21)] and frozen_ends(ui, dict(shot, broll=False)) == [],
              (frozen_ends(move, dict(shot, broll=False)), frozen_ends(ui, dict(shot, broll=False))))
        check('frozen: a clip marked broll needs only half of its frames to change',
              frozen_ends(some, dict(shot, broll=True)) == [('first', 12)] and frozen_ends(some, dict(shot, broll=False)) == [], frozen_ends(some, dict(shot, broll=True)))
        dark = lambda held_from=None, pause=None: {'active': np.zeros(n), 'diff': np.array([0.0 if (held_from is not None and k >= held_from) or (pause and pause[0] <= k < pause[1])
                                                                                            else 0.22 for k in range(n)])}
        check('frozen: darkened footage that moves by a fifth of a level a frame and holds its last frames is found (the shot is measured against its own change); '
              'the same footage that keeps moving is not, and without the mark it is not tested',
              frozen_ends(dark(114), dict(shot, broll=True)) == [('last', 7)] and frozen_ends(dark(), dict(shot, broll=True)) == []
              and frozen_ends(dark(114), dict(shot, broll=False)) == [], frozen_ends(dark(114), dict(shot, broll=True)))
        check('frozen: footage that holds as many frames in its middle (slowed by repeating frames, a pause in the take) is not judged; a longer hold at its end is',
              frozen_ends(dark(116, (40, 45)), dict(shot, broll=True)) == [] and frozen_ends(dark(110, (40, 45)), dict(shot, broll=True)) == [('last', 11)],
              (frozen_ends(dark(116, (40, 45)), dict(shot, broll=True)), frozen_ends(dark(110, (40, 45)), dict(shot, broll=True))))
        calm = {'active': np.zeros(n), 'diff': np.where(np.arange(n) >= 110, 0.0, 0.06)}
        check('frozen: a shot whose frames change by less than 0.1 level does not move, so a hold at its end is not judged', frozen_ends(calm, dict(shot, broll=True)) == [])
        stub = _Stub()
        R = {n: (ok, d) for n, ok, d in run(ctx(clean), backend=stub, reader=_selftest_reader)}
        check('clean film: shot edges pass (a product shot that waits before it types is not a held frame)', R['shot edges'][0] and 'warn:' not in R['shot edges'][1], R['shot edges'][1])
        check("clean film: luma steps pass with no warning; the product's own page changes are noted and not judged",
              R['luma steps'][0] and 'warn:' not in R['luma steps'][1] and "not judged (the product's own change inside real-frame playback)" in R['luma steps'][1], R['luma steps'][1])
        check('clean film: wordless hold lists its one gap', R['wordless hold'][0] and '1 gaps' in R['wordless hold'][1], R['wordless hold'][1])
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty), backend=stub, reader=_selftest_reader)}
        d = R['shot edges'][1]
        allf = json.load(open(os.path.join(tmp, 'out', 'qa', 'shot_edges.json')))['fails']
        check('dirty film: the loading line on the first frame of the page is reported, the page label is not',
              not R['shot edges'][0] and any("'page' first frame 1.00 s: \"Loading orders\"" in f for f in allf) and not any('Working hours' in f for f in allf), allf)
        check('dirty film: the shot that runs on into an empty page fails as blank', any("'typed' last frame" in f and 'blank' in f for f in allf), allf)
        check('dirty film: the spinner on the first frame of the waiting shot is found', any("'wait' first frame 7.00 s: a spinner" in f for f in allf), allf)
        check('dirty film: camera footage that runs out and holds its last frame is found',
              any("'harbour' last frames" in f and 'holds still for 13 frames' in f for f in allf) and not any("'typed' first frames" in f for f in allf), allf)
        check('dirty film: four findings, the hint and nothing else', len(allf) == 4 and 'shot_edges.allow' in d, len(allf))
        lf = json.load(open(os.path.join(tmp, 'out', 'qa', 'luma_steps.json')))
        check('dirty film: the pop, the veil that snaps on and the dissolve that dims all fail',
              not R['luma steps'][0] and len(lf['fails']) == 3 and lf['fails'][0].startswith('pop +') and "at 2.00 s on 'page'" in lf['fails'][0]
              and lf['fails'][1].startswith('step -') and "at 3.00 s on 'page'" in lf['fails'][1]
              and lf['fails'][2].startswith('dip of') and 'inside the dissolve 9.85-10.15 s' in lf['fails'][2], lf['fails'])
        check('dirty film: the headline that lands in one frame on a card is a warning in the product register',
              len(lf['warns']) == 1 and 'on a recreated card' in lf['warns'][0] and len(lf['luma']) == 450, lf['warns'])
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty, cfg={'name': 'film', 'register': 'boardroom'}), backend=stub, reader=_selftest_reader)}
        check('boardroom register: the same headline fails', not R['luma steps'][0] and len(json.load(open(os.path.join(tmp, 'out', 'qa', 'luma_steps.json')))['fails']) == 4)
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty, cfg={'name': 'film', 'register': 'showreel'}), backend=stub, reader=_selftest_reader)}
        check('showreel register: luma findings are listed and nothing fails', R['luma steps'][0] and 'not judged (register showreel)' in R['luma steps'][1], R['luma steps'][1])
        q2 = dict(qa, shot_edges={'dissolves': [[9.85, 10.15]], 'allow': [[6.8, 7.0, 'the empty page is the point of this beat']]},
                  luma_steps={'allow': [[1.9, 2.1, 'camera flash in the story']]})
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty, qa=q2), backend=stub, reader=_selftest_reader)}
        check('allow windows take a finding out with its reason', 'the empty page is the point' in R['shot edges'][1] and 'blank' not in R['shot edges'][1].split(' -> ')[0]
              and 'pop' not in R['luma steps'][1], (R['shot edges'][1], R['luma steps'][1]))
        q3 = dict(qa, shot_edges={'dissolves': [[9.85, 10.15]], 'always': ['working hours']})
        ok, det = row_shot_edges(ctx(clean, qa=q3), backend=stub, reader=_selftest_reader)
        check('a phrase listed in shot_edges.always fails at both ends of the shot that shows it, with no comparison',
              (not ok) and "'page' first frame 1.00 s: \"Working hours\" is on screen (listed in shot_edges.always)" in det and "'page' last frame" in det, det)
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty), backend=None)}
        check('no text engine: the loading line is not read and the row says so; the other findings stand',
              not R['shot edges'][0] and 'warn: no text engine' in R['shot edges'][1] and 'Loading orders' not in R['shot edges'][1] and 'spinner' in R['shot edges'][1], R['shot edges'][1])
        seam = dict(tl, seams=[{'id': 'wait->harbour', 'cut': 10.0, 't0': 9.85, 't1': 10.15, 'type': 'cut', 'technique': 'cut-the-curve'}])
        ok, det = row_luma(ctx(dirty, timeline=seam, qa={'luma_steps': {}}))
        check('the same dim inside a declared seam window that is not a dissolve is in transit by design and is not judged',
              (not ok) and 'pop +' in det and 'step -' in det and 'dip' not in det, det)
        plain = dict(tl, cuts=[1.0, 13.0], shots=[dict(s, seam=False) for s in tl['shots']])
        ok, det = row_luma(ctx(dirty, timeline=plain))
        check('footage shots that abut: the boundaries the timeline does not list are cuts all the same, but the one inside the declared dissolve belongs to the dissolve, '
              'which is judged and still fails when it dims',
              (not ok) and 'inside the dissolve 9.85-10.15 s' in det and 'between' not in det
              and [round(t, 2) for t in abutting(ctx(dirty, timeline=plain), windows(ctx(dirty, timeline=plain)))] == [4.0, 7.0], det)
        on_cut = dict(tl, cuts=[1.0, 4.0, 7.0, 10.15, 13.0],
                      seams=[{'id': 'wait->harbour', 'cut': 10.15, 't0': 9.85, 't1': 10.15, 'type': 'dissolve', 'technique': 'dissolve'}],
                      shots=tl['shots'][:2] + [dict(tl['shots'][2], t1=10.15), dict(tl['shots'][3], t0=10.15, seam=False)])
        ok, det = row_luma(ctx(dirty, timeline=on_cut, qa={'luma_steps': {}}))
        lf = json.load(open(os.path.join(tmp, 'out', 'qa', 'luma_steps.json')))
        okc, detc = row_luma(ctx(clean, timeline=on_cut, qa={'luma_steps': {}}))
        check('the row on a ledger dissolve that ends on a cut of the timeline: the one that dims fails as a dip inside the dissolve, the honest one '
              'passes with no warning',
              (not ok) and len(lf['fails']) == 3 and lf['fails'][2].startswith('dip of') and 'inside the dissolve 9.85-10.15 s' in lf['fails'][2]
              and okc and 'warn:' not in detc, (lf['fails'], detc))
        # ---- the row on a film with five ledger dissolves that end on their cuts: two faults and three honest ones. The shots
        # that follow the third and the fifth are stills, on which every finding fails.
        five = os.path.join(tmp, 'out', 'dissolves.mp4')
        _encode(five, _dissolve_frames(), size=(320, 180))
        tl5 = {'total': 14.5, 'cuts': [2.0, 3.0, 4.5, 6.0, 7.5, 9.0, 10.5, 11.5, 12.5], 'phases': [],
               'seams': [{'id': 'd%d' % i, 'cut': c, 't0': c - 0.5, 't1': c, 'type': 'dissolve', 'technique': 'dissolve', 'dur': 0.5}
                         for i, c in enumerate((2.0, 4.5, 7.5, 10.5, 12.5))],
               'shots': [{'clip': 'page', 't0': 7.5, 't1': 9.0}, {'clip': 'page', 't0': 12.5, 't1': 14.5}]}
        c5 = ctx(five, dur=14.5, timeline=tl5, qa={'luma_steps': {}})
        ok, det = row_luma(c5)
        lf = json.load(open(os.path.join(tmp, 'out', 'qa', 'luma_steps.json')))
        check('five ledger dissolves on one film: the one that dims and the card that fades to the ground fail (a dip inside the window; a dip '
              'inside the window and a step on the frame of the cut), and nothing else is reported',
              (not ok) and len(lf['fails']) == 3 and not lf['warns'] and not lf['notes'] and len(lf['events']) == 3
              and lf['fails'][0].startswith('dip of') and 'inside the dissolve 1.50-2.00 s' in lf['fails'][0] and 'darker than both sides' in lf['fails'][0]
              and lf['fails'][1].startswith('dip of') and 'inside the dissolve 4.00-4.50 s' in lf['fails'][1] and 'darker than both sides' in lf['fails'][1]
              and lf['fails'][2].startswith('step +') and 'at 4.50 s inside the dissolve 4.00-4.50 s' in lf['fails'][2], (lf['fails'], lf['warns'], lf['notes']))
        S5 = scan(five)
        shoulders = [(e['kind'], e['k']) for e in luma_events(S5['mean'], 30, D_LUMA, exempt(c5, windows(c5), S5['n'], 30, 1.0, []), series=S5)]
        check('the same film read without its windows gave two findings more, both on the frame of a cut: a dip where the page brightens after an '
              'honest dissolve, and a pop where the shot darkens by 8 levels after one',
              len(shoulders) == 5 and any(kind == 'dip' and 224 <= k <= 226 for kind, k in shoulders) and ('pop', 375) in shoulders, shoulders)
        q5 = {'luma_steps': {'allow': [[1.5, 2.0, 'the dim is the point of this beat'], [4.0, 4.5, 'a fade through the ground that the story asks for']]}}
        ok, det = row_luma(ctx(five, dur=14.5, timeline=tl5, qa=q5))
        check('with the two faults declared in luma_steps.allow the three honest dissolves pass with no warning and no note: into a page that '
              'brightens by 30 levels after the cut, from a white picture into a black one, into a shot that darkens by 8 levels after the cut',
              ok and 'warn:' not in det and 'not judged' not in det, det)
        # ---- a dissolve row whose time is not a finite number (a hand-edited timeline, a qa.json row that runs to infinity)
        odd = [{'id': 'no-time', 'cut': float('nan'), 'type': 'dissolve', 'technique': 'dissolve'},
               {'id': 'no-end', 'cut': 13.0, 't0': 12.9, 't1': float('inf'), 'type': 'dissolve', 'technique': 'dissolve'},
               {'id': 'no-start', 'cut': 13.5, 't0': float('-inf'), 't1': 13.5, 'type': 'dissolve', 'technique': 'dissolve'}]
        okn, detn = row_luma(ctx(five, dur=14.5, timeline=dict(tl5, seams=tl5['seams'] + odd), qa=dict(q5, shot_edges={'dissolves': [[13.2, float('inf')]]})))
        check('a dissolve row whose start or end is not a finite number (NaN, infinite) is left out of `luma steps`: the row does not crash and the film '
              'is judged as it is without that window', (okn, detn) == (ok, det), detn)
        # ---- a time that is not a finite number in three more places. Neither row may end as 'gate crashed': each leaves the
        # entry out and judges the film as it is without it
        def two_rows(timeline, q):
            """[shot edges, luma steps] on the film of five dissolves, each as run() reports it"""
            c, got = ctx(five, dur=14.5, timeline=timeline, qa=q), []
            for fn in (lambda: row_shot_edges(c, backend=None), lambda: row_luma(c)):
                try:
                    got.append(fn())
                except Exception as e:
                    got.append((False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160])))
            return got
        q6 = dict(q5, shot_edges={})
        base6 = two_rows(tl5, q6)
        got6 = two_rows(dict(tl5, seams=tl5['seams'] + odd), dict(q5, shot_edges={'dissolves': [[13.2, float('inf')]]}))
        check('`shot edges` on dissolve rows whose time is not a finite number (the three ledger rows above and the qa.json row that runs to infinity): '
              'no crash, the film is judged without them',
              got6 == base6 and base6[1] == (ok, det) and not any('gate crashed' in d for _, d in base6), got6[0][1])
        loose = [{'id': 'no-start', 'cut': 13.0, 't0': float('nan'), 't1': 13.0, 'type': 'cut', 'technique': 'cut-the-curve'},
                 {'id': 'no-end', 'cut': 13.0, 't0': 12.8, 't1': float('inf'), 'type': 'cut', 'technique': 'cut-the-curve'},
                 {'id': 'no-length', 'cut': 13.0, 'type': 'gl', 'technique': 'lightLeak', 'dur': float('inf')}]
        got6 = two_rows(dict(tl5, seams=tl5['seams'] + loose), q6)
        check('a seam window that is not a dissolve and has a time that is not a finite number: `luma steps` and `shot edges` do not crash and judge '
              'the film without it', got6 == base6 and windows(ctx(five, timeline=dict(tl5, seams=loose), qa={})) == [], got6[1][1])
        got6 = two_rows(dict(tl5, cuts=[float('-inf')] + tl5['cuts'] + [float('nan'), float('inf')]), q6)
        check('an entry of out/timeline.json cuts that is not a finite number: `luma steps` and `shot edges` do not crash and judge the film without it',
              got6 == base6, got6[1][1])
        got6 = two_rows(dict(tl5, glSeams=[{'at': float('nan'), 'dur': 0.3}, {'at': 13.2, 'dur': float('inf')}],
                             reveals=[{'at': float('-inf'), 'dur': 0.3}, {'at': 13.2, 'end': float('nan')}], sync=[{'t': float('inf')}]),
                        dict(q6, luma_steps={'allow': q6['luma_steps']['allow'] + [[13.0, float('inf'), 'to the end of the film']]}))
        check('a shader window of out/timeline.json glSeams, a reveal, a sync point or a luma_steps.allow window with a time that is not a finite number: '
              '`luma steps` and `shot edges` do not crash and judge the film without it', got6 == base6, (got6[0][1], got6[1][1]))
        # ---- a shot marked time_lapse shows a wait on purpose: its first frame may show the product working
        json.dump({'policy': 'locked', 'shots': [{'clip': 'wait', 't0': 7.0, 't1': 10.0, 'time_lapse': True}, {'clip': 'page', 't0': 1.0, 'time_lapse': False}]},
                  open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w'))
        ok, det = row_shot_edges(ctx(dirty), backend=stub, reader=_selftest_reader)
        os.remove(os.path.join(tmp, 'out', 'camera_curves.json'))
        rep = json.load(open(os.path.join(tmp, 'out', 'qa', 'shot_edges.json')))
        check('a time-lapse shot: the spinner on its first frame is not judged, the other three findings stand and the detail says so',
              (not ok) and len(rep['fails']) == 3 and not any('spinner' in f for f in rep['fails'])
              and any('time-lapse shots, a working state on the first frame is not judged: wait' in x for x in rep['notes']), (rep['fails'], rep['notes']))
        check('time_lapse_shots(): the mark is read from the timeline rows too',
              time_lapse_shots({'project': tmp, 'timeline': {'shots': [{'clip': 'wait', 't0': 7.0, 'time_lapse': True}, {'clip': 'page', 't0': 1.0}]}}) == {('wait', 7.0)})
        # ---- camera footage only: the held-frame test leaves a recorded page alone
        json.dump([{'name': 'page', 'kind': 'still'}, {'name': 'harbour', 'kind': 'seq'}], open(os.path.join(tmp, 'clips.json'), 'w'))
        ok, det = row_shot_edges(ctx(dirty), backend=None)
        check('camera footage that is not marked broll is still known by its picture, and its run-out is found', (not ok) and "'harbour' last frames" in det, det)
        json.dump([{'name': 'page', 'kind': 'still'}, {'name': 'harbour', 'kind': 'seq', 'broll': True}], open(os.path.join(tmp, 'clips.json'), 'w'))
        rng = np.random.default_rng(5)
        doc = np.full((1200, 556), 236, np.uint8)                              # a long page of text-like rows
        for i in range(54):
            for x in range(16, 16 + int(rng.integers(430, 536)), 5):
                doc[10 + i * 22:18 + i * 22, x:x + 2] = 40
        frames = []
        for k in range(150):                                                   # the page's own scroll, recorded: 2 s of travel, parked for the last second
            f = np.full((360, 640), 236, np.uint8)
            f[0:28, :] = 64
            f[28:, 0:84] = 214
            y = 6 * min(60, max(0, k - 30))
            f[28:360, 84:640] = doc[y:y + 332]
            frames.append(f if 30 <= k < 120 else np.full((360, 640), 44, np.uint8))
        scr = os.path.join(tmp, 'out', 'scroll.mp4')
        _encode(scr, frames)
        os.makedirs(os.path.join(tmp, 'broll', 'scrolls'))
        json.dump({'kind': 'seq', 'frames': 90, 'fps': 30}, open(os.path.join(tmp, 'broll', 'scrolls', 'meta.json'), 'w'))
        c4 = {'project': tmp, 'film': scr, 'fps': 30, 'dur': 5.0, 'qa': {'shot_edges': {}}, 'name': 'film', 'cfg': {'name': 'film'},
              'timeline': {'total': 5.0, 'cuts': [1.0, 4.0], 'seams': [], 'phases': [], 'shots': [{'clip': 'scrolls', 't0': 1.0, 't1': 4.0, 'play': {'at': 1.0}}]}}
        S4 = scan(scr)
        row4 = shot_rows(c4, [], S4['n'], 30, 1.0)[0]
        held = frozen_ends(S4, row4)
        ok, det = row_shot_edges(c4, backend=None)
        check('a recorded page that scrolls and parks before its cut moves like footage and holds its last frames, and is left alone',
              bool(held) and held[-1][0] == 'last' and not camera_footage(c4, row4, scr, 30) and ok and 'holds still' not in det, (held, det))
        # ---- a page the kit scrolls: a label that a step brings into view (or takes out of it) was on the page all along
        def scrolled(step, label, status=None):
            """card, the page 1.0-4.0 s with one scroll step of 480 px over frames step..step+18 (the kit's ease), card. `label`
            (k -> bool): the frames on which the page label is in view; `status`: the first frame of a status line."""
            fr = []
            for k in range(150):
                f = np.full((360, 640), 236, np.uint8)
                f[0:28, :] = 64
                f[28:, 0:84] = 214
                u = min(1.0, max(0.0, (k - step) / 18.0))
                y = int(round(480 * (1.0 - (1.0 - u) ** 3)))
                f[28:360, 84:640] = doc[y:y + 332]
                if label(k):
                    _mark(f, MARK_LABEL)
                if status is not None and k >= status:
                    _mark(f, MARK_LOADING)
                fr.append(f if 30 <= k < 120 else np.full((360, 640), 44, np.uint8))
            return fr

        def curves(clip, rows):
            p = os.path.join(tmp, 'out', 'camera_curves.json')
            if rows is None:
                if os.path.exists(p):
                    os.remove(p)
            else:
                json.dump({'fps': 30, 'shots': [{'clip': clip, 't0': 1.0, 't1': 4.0, 'windows': {'scroll': rows}}]}, open(p, 'w'))

        def edges_of(film, clip='page', rows=None, play=None, t0=1.0):
            curves(clip, rows)
            shot = dict({'clip': clip, 't0': t0, 't1': 4.0}, **({'play': play} if play else {}))
            c = {'project': tmp, 'film': film, 'fps': 30, 'dur': 5.0, 'qa': {'shot_edges': {}}, 'name': 'film', 'cfg': {'name': 'film'},
                 'timeline': {'total': 5.0, 'cuts': [t0, 4.0], 'seams': [], 'phases': [], 'shots': [shot]}}
            ok_, det_ = row_shot_edges(c, backend=stub, reader=_selftest_reader)
            curves(clip, None)
            return ok_, det_
        late, lazy, early = [os.path.join(tmp, 'out', x) for x in ('scroll_late.mp4', 'scroll_lazy.mp4', 'scroll_early.mp4')]
        _encode(late, scrolled(87, lambda k: k >= 105))                    # the step ends at 3.5 s, half a second before the cut, and brings the label into view
        _encode(lazy, scrolled(87, lambda k: k >= 105, status=111))        # the same, and a status line comes up at 3.7 s
        _encode(early, scrolled(45, lambda k: k <= 45))                    # the step starts at 1.5 s and takes a label at the top out of view
        step_late, step_early = [[2.9, 3.5]], [[1.5, 2.1]]
        (ok, det), (ok0, det0) = edges_of(late, rows=step_late), edges_of(late)
        check('a label that the last scroll step brings into view half a second before the cut is left alone when out/camera_curves.json lists the step; '
              'without the file it is compared one second earlier and reported',
              ok and 'Working hours' not in det and (not ok0) and "'page' last frame 3.97 s: \"Working hours\" is on screen and is not there 1.0 s earlier" in det0, (det, det0))
        ok, det = edges_of(lazy, rows=step_late)
        check('a status line that comes up after that step still fails, held against the frame on which the step landed',
              (not ok) and "'page' last frame 3.97 s: \"Loading orders\" is on screen and is not there 0.5 s earlier" in det and 'Working hours' not in det, det)
        ok, det = edges_of(late, clip='scrolls', rows=step_late, play={'at': 1.0})
        check('the same film as a shot that plays real frames (a recording that scrolls by itself) is compared one second earlier as before',
              (not ok) and "'scrolls' last frame 3.97 s: \"Working hours\"" in det, det)
        (ok, det), (ok0, det0) = edges_of(early, rows=step_early), edges_of(early)
        check('a label at the top that the first step takes out of view half a second into the shot is left alone with the step listed, and reported without it',
              ok and 'Working hours' not in det and (not ok0) and "'page' first frame 1.00 s: \"Working hours\" is on screen and is not there 1.0 s later" in det0, (det, det0))
        (ok, det), (ok0, det0) = edges_of(late, rows=[[3.4, 4.0]]), edges_of(late, t0=3.8)
        check('a step that runs right up to the end frame leaves nothing to compare with: that end is not judged, and a note names it; '
              'a shot of six frames with no scroll step gets no such note',
              ok and "so a loading line there has no parked frame to be held against and is not judged: 'page' last frame" in det and ok0 and 'kit scrolls' not in det0, (det, det0))
        json.dump({'shots': [{'clip': 'page', 't0': 1.0, 'windows': {'scroll': [[2.9, 3.5], [3, float('nan')], 'x', [5, 4], [1, float('inf')]]}}, {'clip': 'q', 't0': 'x', 'windows': {'scroll': [[1, 2]]}},
                             {'clip': 'r', 't0': 2.0, 'windows': {'scroll': 5}}, {'clip': 's', 't0': 3.0}, 7]}, open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w'))
        got = kit_scrolls({'project': tmp})
        json.dump({'shots': 5}, open(os.path.join(tmp, 'out', 'camera_curves.json'), 'w'))
        got2 = kit_scrolls({'project': tmp})
        curves('page', None)
        check('kit_scrolls(): the scroll windows of a shot are read from out/camera_curves.json; a row that is no window of finite numbers, a shot with no start and a file with no shot list are left out',
              got == {('page', 1.0): [(2.9, 3.5)]} and got2 == {} and kit_scrolls({'project': tmp}) == {}, (got, got2))
        # ---- burned-in captions: the caption lane must not hide a spinner, and a caption is not a loading line
        cap = os.path.join(tmp, 'out', 'cap.mp4')
        frames = []
        for k in range(150):
            f = _ui(3).copy()
            if k >= 30 and k < 105:
                f = _spinner(f, k / 30.0)
            f[320:340, 200 + 40 * ((k // 4) % 6):240 + 40 * ((k // 4) % 6)] = 20          # a caption word that moves every four frames
            if 30 <= k < 48:
                _mark(f, MARK_CAPTION)                                                    # a caption that starts with "Loading", on the shot's first frames
            frames.append(f)
        _encode(cap, frames)
        tl2 = {'total': 5.0, 'cuts': [], 'seams': [], 'shots': [{'clip': 'wait', 't0': 1.0, 't1': 4.0, 'play': {'at': 1.0}}], 'phases': []}
        c2 = {'project': tmp, 'film': cap, 'fps': 30, 'dur': 5.0, 'timeline': tl2, 'qa': {'shot_edges': {}}, 'name': 'film',
              'cfg': {'name': 'film', 'captions': {'config': 'scenes/captions.json', 'burn': True}}}
        ok, det = row_shot_edges(c2, backend=None)
        check('burned-in captions: the spinner is still found above the caption lane', (not ok) and "'wait' first frame 1.00 s: a spinner" in det, det)
        ok, det = row_shot_edges(c2, backend=stub, reader=_selftest_reader)
        check('burned-in captions: a caption that starts with a loading term is narration and is not read', 'Loading the orders' not in det and 'spinner' in det, det)
        ok, det = row_shot_edges(dict(c2, cfg={'name': 'film', 'captions': {'config': 'scenes/captions.json', 'burn': False}}), backend=stub, reader=_selftest_reader)
        check('the same line on a film whose captions are not burned in is on the picture and is read', (not ok) and '"Loading the orders" is on screen' in det, det)
        # ---- a film that cannot be read is a failure, never a pass
        junk = os.path.join(tmp, 'out', 'junk.mp4')
        open(junk, 'wb').write(b'not a film')
        ok, det = row_shot_edges(dict(c2, film=junk), backend=None)
        check('a film that cannot be decoded FAILS shot edges', (not ok) and 'could not be decoded' in det, det)
        ok, det = row_shot_edges(dict(c2, timeline=dict(tl2, shots=[{'clip': 'wait', 't0': 1.0, 't1': 9.0, 'play': {'at': 1.0}}])), backend=None)
        check('a film that ends before one of its footage shots FAILS shot edges and names the shot', (not ok) and "the film ends at 5.00 s, before the end of 'wait' (1.00-9.00 s)" in det, det)
        R = {n: (ok, d) for n, ok, d in run(ctx(dirty, qa=dict(qa, loading_terms=False)), backend=stub, reader=_selftest_reader)}
        check('"loading_terms": false switches off the loading-line test only; the rest of the row still runs',
              not R['shot edges'][0] and 'Loading orders' not in R['shot edges'][1] and 'blank' in R['shot edges'][1] and 'switched off' not in R['shot edges'][1], R['shot edges'][1])
        ok, det = row_shot_edges(ctx(dirty, qa=dict(qa, shot_edges={'allow': [['soon', 2]]})), backend=None)
        check('a window row that is not [t0, t1, "reason"] fails with its key named', (not ok) and det.startswith('qa.json shot_edges.allow: each row is [t0, t1, "reason"]'), det)
        # ---- backward compatibility and missing inputs
        legacy = {'project': tmp, 'film': os.path.join(tmp, 'no_such_film.mp4'), 'fps': 30, 'timeline': tl, 'cfg': {'name': 'film'}, 'qa': {'max_hold': 5.0}}
        R = run(legacy)
        check('a project with none of the new keys: three rows pass as not configured, the film is not opened',
              [n for n, ok, d in R] == GATE_NAMES and all(ok and 'not configured - skipped' in d for n, ok, d in R), R)
        R = {n: (ok, d) for n, ok, d in run(dict(legacy, cfg={'name': 'film', 'product_camera': 'locked'}))}
        check('film.json product_camera switches the rows on; a missing film then fails the two rows that read it',
              not R['shot edges'][0] and not R['luma steps'][0] and 'film is missing' in R['luma steps'][1] and R['wordless hold'][0], R)
        R = {n: (ok, d) for n, ok, d in run(dict(legacy, qa={'shot_edges': False, 'luma_steps': False, 'wordless_hold': False}, cfg={'product_camera': 'locked'}))}
        check('false in qa.json switches a row off', all(ok and 'switched off' in d for ok, d in R.values()), R)
        # ---- "silent" read from vo_script.py
        open(os.path.join(tmp, 'vo_script.py'), 'w', encoding='utf-8').write(
            "VOICES = {}\nPLACED = {}\nSCENES = {'film': {'phases': [\n {'name': 'hook', 'voice': 'N', 'text': 'x'},\n"
            " {'name': 'title', 'voice': 'N', 'text': 'x'},\n {'name': 'orders', 'voice': 'N', 'text': 'x', 'silent': 'the order table is read in silence'},\n"
            " {'name': 'ask', 'voice': 'N', 'text': 'x'}, {'name': 'answer', 'voice': 'N', 'text': 'x'}]}}\n")
        c3 = {'project': tmp, 'cfg': {'name': 'film'}, 'qa': {'wordless_hold': {}}, 'name': 'film', 'timeline': {'phases': ph}}
        ok, det = row_wordless(c3)
        check('wordless hold on a project: the declared 3.9 s passes, the two gaps over 2.0 s warn, vo_script is not left imported',
              ok and 'warn:' in det and 'declared: the order table is read in silence' in det and '4 gaps' in det and '_shot_hygiene_vo_script' not in sys.modules
              and 'vo_script' not in sys.modules, det)
        thin = [{'name': n, 'voice': 'N', 'text': 'x'} for n in ('hook', 'title', 'orders', 'ask', 'answer')]
        ok, det = row_wordless(dict(c3, phases=thin))
        check('wordless hold: phase rows handed over as {name, voice, text} do not hide a hold declared in vo_script.py',
              ok and 'declared: the order table is read in silence' in det, det)
        os.remove(os.path.join(tmp, 'vo_script.py'))
        ok, det = row_wordless(c3)
        check('wordless hold: without the declaration the 3.9 s gap fails and names the phase', (not ok) and "3.90 s after 'orders'" in det and 'wordless_hold.allow' in det, det)
        ok, det = row_wordless(dict(c3, phases=thin[:2] + [dict(thin[2], silent='kept on the row')] + thin[3:]))
        check('wordless hold: a declaration carried on the phase rows the caller hands over counts too', ok and 'declared: kept on the row' in det, det)
        ok, det = row_wordless(dict(c3, qa={'wordless_hold': {'allow': 'yes'}}))
        check('wordless hold: an allow list that is not a list of windows fails with its key named', (not ok) and det.startswith('qa.json wordless_hold.allow: each row is [t0, t1, "reason"]'), det)
        ok, det = row_wordless(dict(c3, cfg={'name': 'film', 'bed': 'music/bed.mp3'}))
        check('wordless hold: a music bed under the film passes it', ok and 'music bed plays' in det, det)
        ok, det = row_wordless(dict(c3, qa={'wordless_hold': {'warn': 'two'}}))
        check('a qa.json value that is not a number fails with its key named', (not ok) and det == 'qa.json wordless_hold: warn must be a number, 0 or more', det)
        check('qa.json seam_edges that is not a number takes the default instead of stopping the row', film_edge({'qa': {'seam_edges': 'one'}}) == 1.0 and film_edge({'qa': {'seam_edges': 0.5}}) == 0.5)
        ok, det = row_wordless({'project': tmp, 'cfg': {}, 'qa': {'wordless_hold': {}}, 'timeline': {'phases': [{'name': 'a'}, 'x', None]}})
        check('phases that carry no timing are no gap to measure, not a crash', ok and 'fewer than two' in det, det)
        check('a term that is not text is ignored', [t for t, _ in term_patterns(['loading', '', None, 7])] == ['loading']
              and loading_lines([{'text': None}, {}, None, {'text': 'Loading'}], pats)[0][0] == 'loading')
        # ---- a change of picture inside the shots: camera footage that crosses a cut of its source, short shots, the film's first and last second
        qp = os.path.join(tmp, 'acme_quay')
        os.makedirs(os.path.join(qp, 'out'))
        for name, kind in (('quay', 'seq'), ('crane', 'seq'), ('console', 'seq'), ('badge', 'still'), ('dusk', 'seq')):
            os.makedirs(os.path.join(qp, 'broll', name))
            open(os.path.join(qp, 'broll', name, 'f_001.jpg'), 'wb').write(b'')
            json.dump({'kind': kind, 'frames': 1 if kind == 'still' else 60, 'fps': 30}, open(os.path.join(qp, 'broll', name, 'meta.json'), 'w'))
        marks = lambda on: [{'name': 'quay', 'kind': 'seq', 'broll': on}, {'name': 'crane', 'kind': 'seq', 'broll': on}, {'name': 'console', 'kind': 'seq'},
                            {'name': 'badge', 'kind': 'still'}, {'name': 'dusk', 'kind': 'seq', 'broll': on}]
        json.dump(marks(True), open(os.path.join(qp, 'clips.json'), 'w'))
        json.dump(marks(False), open(os.path.join(qp, 'clips_unmarked.json'), 'w'))
        qclean, qdirty = os.path.join(qp, 'out', 'clean.mp4'), os.path.join(qp, 'out', 'dirty.mp4')
        _encode(qclean, _quay_frames(False), size=(320, 180)); _encode(qdirty, _quay_frames(True), size=(320, 180))

        def qtl(badge):                                                        # the timeline lists the two cuts between footage and product only
            b = round(8.0 + badge / 30.0, 3)
            return {'total': b + 2.0, 'cuts': [5.0, 8.0], 'seams': [], 'phases': [],
                    'shots': [{'clip': 'quay', 't0': 0.0, 't1': 3.0, 'play': {'at': 0.0}}, {'clip': 'crane', 't0': 3.0, 't1': 5.0, 'play': {'at': 3.0}},
                              {'clip': 'console', 't0': 5.0, 't1': 8.0, 'play': {'at': 5.0}}, {'clip': 'badge', 't0': 8.0, 't1': b},
                              {'clip': 'dusk', 't0': b, 't1': b + 2.0, 'play': {'at': b}}]}
        qqa = {'loading_terms': False, 'shot_edges': {'spinner': False}, 'luma_steps': {}}

        def qctx(film, badge, **over):
            c = {'project': qp, 'film': film, 'fps': 30, 'timeline': qtl(badge), 'cfg': {'name': 'film'}, 'qa': qqa, 'name': 'film'}
            c.update(over)
            return c
        qrep = lambda name: json.load(open(os.path.join(qp, 'out', 'qa', name + '.json')))
        ok, det = row_shot_edges(qctx(qclean, 18), backend=None)
        Q1 = qrep('shot_edges')
        check("clean footage film: shot edges pass with no warning. The eased fade-in and fade-out are not cuts, the cut between the two camera shots is planned "
              "although the timeline does not list it, the page that navigates is the product's own, and a still of 18 frames is not short",
              ok and 'warn:' not in det and not Q1['short_shots'] and [(c['k'], c['verdict']) for c in Q1['cuts']] == [(90, None), (150, None), (195, 'note'), (240, None), (258, None)]
              and all(c['declared'] for c in Q1['cuts'] if c['k'] != 195) and "6.50 s 'console'" in det, (det, Q1.get('cuts')))
        ok, det = row_luma(qctx(qclean, 18))
        check('clean footage film: luma steps pass. The step between the two camera shots sits on their boundary, a cut although the timeline lists none there',
              ok and 'warn:' not in det and "on 'console'" in det and 'crane' not in det, det)
        handoff = qtl(18)
        handoff['shots'][1] = dict(handoff['shots'][1], seam=True)
        ok, det = row_luma(qctx(qclean, 18, timeline=handoff))
        check('the same boundary with the incoming shot marked `seam` is a hand-off inside one take, which declares no cut: the step fails',
              (not ok) and "between 'quay' and 'crane'" in det, det)
        ab = lambda c, w=(): [round(t, 3) for t in abutting(c, list(w))]
        check('abutting(): the boundary of two footage shots that abut is a cut; a `seam` hand-off and a boundary inside a declared window are not',
              ab(qctx(qclean, 18)) == [3.0, 5.0, 8.0, 8.6] and ab(qctx(qclean, 18, timeline=handoff)) == [5.0, 8.0, 8.6]
              and ab(qctx(qclean, 18), [{'t0': 2.7, 't1': 3.0, 'dissolve': True}]) == [5.0, 8.0, 8.6], ab(qctx(qclean, 18)))
        open_end = qtl(18)
        open_end['shots'][0] = {key: v for key, v in open_end['shots'][0].items() if key != 't1'}
        ok, det = row_shot_edges(qctx(qclean, 18, timeline=open_end), backend=None)
        Q5 = qrep('shot_edges')
        ok2, det2 = row_luma(qctx(qclean, 18, timeline=open_end))
        check('a shot with no end of its own is on screen until the next one starts: the cut into the next shot is planned, and what happens in the later shots is theirs',
              ok and ok2 and ab(qctx(qclean, 18, timeline=open_end)) == [3.0, 5.0, 8.0, 8.6] and "on 'console'" in det2
              and [(c['k'], c['clip'], c['verdict']) for c in Q5['cuts']] == [(90, None, None), (150, None, None), (195, 'console', 'note'), (240, None, None), (258, None, None)],
              (det, det2, Q5.get('cuts')))
        lines, ev, rate = listing(qclean)
        check("--luma on the clean footage film: the planned cuts are listed (no timeline is read) and there is no short shot. The film's own fades, eased steeply here, "
              "are listed as steps of brightness and not as cuts, so they bound no short shot",
              rows_of(ev) == [('step', 1), ('cut', 90), ('cut', 150), ('cut', 195), ('cut', 240), ('cut', 258), ('step', 315)] and rate == 30.0, rows_of(ev))
        ok, det = row_shot_edges(qctx(qdirty, 12), backend=None)
        Q2 = qrep('shot_edges')
        F = Q2['fails']
        check('dirty footage film: the camera shot that shows another picture for its first 16 frames fails, inside the first second of the film',
              (not ok) and any(f.startswith("'quay' 0.53 s: the footage changes picture inside the shot") and 'the picture before it is on screen for 16 frames, 0.00-0.53 s' in f for f in F), F)
        check('dirty footage film: the same shot shows another picture for its last 12 frames and fails again; the planned cut 12 frames later does not',
              any(f.startswith("'quay' 2.60 s: the footage changes picture inside the shot") and 'the picture after it is on screen for 12 frames, 2.60-3.00 s' in f for f in F)
              and not any(' 3.00 s: the footage' in f for f in F), F)
        check('dirty footage film: a jump of exposure inside camera footage and a change of picture 10 frames before the film ends fail too; four findings and the hint',
              any(f.startswith("'crane' 4.00 s: the footage changes picture inside the shot") for f in F)
              and any(f.startswith("'dusk' 10.07 s: the footage changes picture inside the shot") and 'on screen for 10 frames' in f for f in F)
              and len(F) == 4 and 'one take of its source' in det, F)
        check('dirty footage film: the still that stays 12 frames between two planned cuts is a warning; the short pictures inside camera footage belong to their failures',
              [(s['k0'], s['k1'], s['verdict']) for s in Q2['short_shots']] == [(0, 16, 'fail'), (78, 90, 'fail'), (240, 252, 'warn'), (302, 312, 'fail')] and len(Q2['warns']) == 1
              and Q2['warns'][0] == 'short shot 8.00-8.40 s: one picture is on screen for 12 frames (under 18), between the declared cut at 8.00 s and the declared cut at 8.40 s',
              (Q2.get('short_shots'), Q2['warns']))
        ok, det = row_luma(qctx(qdirty, 12))
        LF = qrep('luma_steps')['fails']
        check('dirty footage film: a pop and a step inside camera footage fail in luma steps instead of being noted; the two wrong pictures are as bright as the right one '
              'and are not seen there',
              (not ok) and len(LF) == 2 and LF[0].startswith('pop +') and "at 3.50 s inside the camera footage 'crane'" in LF[0]
              and LF[1].startswith('step +') and "at 4.00 s inside the camera footage 'crane'" in LF[1], LF)
        ok, det = row_shot_edges(qctx(qdirty, 12, cfg={'name': 'film', 'clips': 'clips_unmarked.json'}), backend=None)
        Q3 = qrep('shot_edges')
        check('the same film with no clip marked as camera footage: nothing fails. The changes of picture are noted as the product\'s own, every short picture is a warning',
              ok and not Q3['fails'] and len(Q3['warns']) == 4 and "0.53 s 'quay'" in ' '.join(Q3['notes']) and all(w.startswith('short shot') for w in Q3['warns']), (det, Q3['warns']))
        allow = dict(qqa, shot_edges={'spinner': False, 'allow': [[0.4, 0.6, 'the old quay is the point of the opening']]})
        ok, det = row_shot_edges(qctx(qdirty, 12, qa=allow), backend=None)
        Q4 = qrep('shot_edges')
        check('an allow window takes a change of picture out with its reason, and the short picture beside it',
              len(Q4['fails']) == 3 and any('0.53 s' in a and 'the old quay is the point' in a for a in Q4['allowed']) and Q4['short_shots'][0]['verdict'] == 'allowed',
              (Q4['fails'], Q4['allowed']))
        ok, det = row_shot_edges(qctx(qclean, 18, qa=dict(qqa, shot_edges={'cut': 'five'})), backend=None)
        check('a picture-cut threshold that is not a number fails with its key named', (not ok) and det == 'qa.json shot_edges: cut must be a number, 0 or more', det)
        # ---- the standalone scan: one line per event, the film's own frame rate, a listing and not a verdict
        want = [('short shot', 0), ('cut', 16), ('cut', 78), ('short shot', 78), ('cut', 90), ('pop', 105), ('cut', 120), ('cut', 150), ('cut', 195), ('cut', 240),
                ('short shot', 240), ('cut', 252), ('cut', 302), ('short shot', 302)]
        lines, ev, rate = listing(qdirty)
        check("--luma on the dirty footage film: every change of picture is a `cut`, every short picture a `short shot`, the flash a pop; a step on the frame of a cut is that cut's line",
              rows_of(ev) == want and rate == 30.0 and 'at 30 frames a second' in lines[0] and lines[1].lstrip().startswith('short shot') and '16 frames (0.000-0.533 s)' in lines[1],
              (rows_of(ev), lines[:2]))
        import contextlib
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            codes = (_luma_cli(qdirty), _luma_cli(junk))
        check('--luma is a listing and not a verdict: exit code 0 with findings to read, 1 only for a film that cannot be read',
              codes == (0, 1) and 'short shot' in said.getvalue() and 'not a verdict' in said.getvalue() and 'could not be decoded' in said.getvalue(), codes)
        # ---- the same faults under a fade at each end of the film; short pictures inside one recording and inside one camera shot
        qfaded = os.path.join(qp, 'out', 'faded.mp4')
        _encode(qfaded, _quay_frames(True, faded=True), size=(320, 180))
        lines, ev, rate = listing(qfaded)
        check('--luma on the film that fades in and out: the wrong picture under the 20-frame fade-in and the one under the 15-frame fade-out are both listed as a cut '
              'and a short shot, and the two fades themselves add no line',
              rows_of(ev) == [('short shot', 0), ('cut', 16), ('cut', 78), ('short shot', 78), ('cut', 90), ('pop', 105), ('cut', 120), ('cut', 150), ('cut', 195),
                              ('short shot', 195), ('cut', 205), ('short shot', 205), ('cut', 215), ('cut', 240), ('short shot', 240), ('cut', 252), ('cut', 270),
                              ('short shot', 270), ('cut', 276), ('cut', 302), ('short shot', 302)], rows_of(ev))
        ok, det = row_shot_edges(qctx(qfaded, 12), backend=None)
        Q6 = qrep('shot_edges')
        check('the film that fades in and out, in a project: the camera shots that change picture under the two fades fail like the others, six findings in all',
              (not ok) and len(Q6['fails']) == 6 and any(f.startswith("'quay' 0.53 s: the footage changes picture inside the shot") for f in Q6['fails'])
              and any(f.startswith("'dusk' 10.07 s: the footage changes picture inside the shot") and 'on screen for 10 frames' in f for f in Q6['fails'])
              and any(f.startswith("'dusk' 9.00 s:") and 'the picture after it is on screen for 6 frames, 9.00-9.20 s' in f for f in Q6['fails']), Q6['fails'])
        check("a page that comes back for 10 frames inside one recording: the two short pictures lie between the product's own changes and are noted, not warned; "
              "the still between two planned cuts is still the one warning",
              [(s['k0'], s['k1'], s['verdict']) for s in Q6['short_shots']] == [(0, 16, 'fail'), (78, 90, 'fail'), (195, 205, 'note'), (205, 215, 'note'), (240, 252, 'warn'),
                                                                               (270, 276, 'fail'), (302, 312, 'fail')]
              and len(Q6['warns']) == 1 and Q6['warns'][0].startswith('short shot 8.00-8.40 s')
              and any(x.startswith("2 short shots inside one recording, between two of the product's own changes") and "6.50-6.83 s 'console'" in x for x in Q6['notes']),
              (Q6['short_shots'], Q6['warns'], Q6['notes']))
        ok, det = row_shot_edges(qctx(qfaded, 12, cfg={'name': 'film', 'clips': 'clips_unmarked.json'}), backend=None)
        Q7 = qrep('shot_edges')
        check('the same film with no clip marked: the short picture between two unlisted changes inside the dusk shot is a warning, because the shot is camera footage '
              'by its picture; the two inside the console recording stay notes',
              ok and not Q7['fails'] and [(s['k0'], s['verdict']) for s in Q7['short_shots']] == [(0, 'warn'), (78, 'warn'), (195, 'note'), (205, 'note'), (240, 'warn'),
                                                                                                  (270, 'warn'), (302, 'warn')]
              and len(Q7['warns']) == 5 and any(w.startswith('short shot 9.00-9.20 s') and "on 'dusk'" in w for w in Q7['warns']), (Q7['short_shots'], Q7['warns']))
        T1, T2, T3 = _texture(31), _texture(32), _texture(33)
        cut3 = lambda a, b, total: [np.clip(_view(T1 if k < a else T2 if k < b else T3, k), 0, 255).astype(np.uint8) for k in range(total)]
        f25, f60 = os.path.join(tmp, 'out', 'rate25.mp4'), os.path.join(tmp, 'out', 'rate60.mp4')
        _encode(f25, cut3(50, 66, 106), size=(320, 180), fps=25); _encode(f60, cut3(60, 84, 144), size=(320, 180), fps=60)
        lines, ev, rate = listing(f25)
        check('--luma reads the frame rate of the film and prints it: at 25 frames a second the two cuts stand at 2.000 and 2.640 s, and the 16 frames between them are not a short shot',
              rate == 25.0 and 'at 25 frames a second' in lines[0] and rows_of(ev) == [('cut', 50), ('cut', 66)] and ' 2.000 s ' in lines[1] and ' 2.640 s ' in lines[2]
              and 'under 15 frames' in lines[-3], lines)
        lines, ev, rate = listing(f60)
        check('--luma at 60 frames a second: the cuts stand at 1.000 and 1.400 s, and the 24 frames between them are a short shot (under 36)',
              rate == 60.0 and 'at 60 frames a second' in lines[0] and rows_of(ev) == [('cut', 60), ('short shot', 60), ('cut', 84)] and ' 1.000 s ' in lines[1]
              and ' 1.400 s ' in lines[3] and 'under 36 frames' in lines[-3], lines)
        no_rate = film_fps(junk)
        check('film_fps(): a file with no video stream gives 30 and says that it was assumed', no_rate[0] == 30.0 and '30 assumed' in no_rate[1], no_rate)
        # ---- the real engine, when one is installed
        be, note = EG.engine('auto')
        if be is None:
            print('  SKIP no text engine on this machine (%s): the real-engine reading was not exercised' % note[:70])
        else:
            try:
                from PIL import Image, ImageDraw, ImageFont
                font = ImageFont.load_default(size=26)
                im = Image.new('RGB', (1280, 720), (250, 250, 250))
                dr = ImageDraw.Draw(im)
                dr.text((40, 30), 'Acme Console', fill=(20, 20, 20), font=font)
                dr.text((900, 30), 'Working hours', fill=(20, 20, 20), font=font)
                dr.text((80, 200), 'Working capital by region for the last four quarters', fill=(20, 20, 20), font=font)
                dr.text((480, 400), 'Loading orders...', fill=(90, 90, 90), font=font)
                segs = EG.segments(EG.read_box(be, im), 2)
                got = sorted(s['text'] for _, _, s in loading_lines(segs, pats))
                check('real engine (%s): the status line and the panel title are candidates, the sentence is not' % be.name,
                      len(got) == 2 and got[0].lower().startswith('loading orders') and got[1].lower().startswith('working hours'), got)
            except TypeError:
                print('  SKIP this Pillow cannot size its built-in font: the real-engine reading was not exercised')
        print('  (%.1f s)' % (time.time() - t_all))
    finally:
        globals()['grab'] = real_grab
        _SCANS.clear()
        _SPINS.clear()
        shutil.rmtree(tmp, ignore_errors=True)
    print('\n%s  (%d failed)' % ('SELFTEST PASS' if not fails else 'SELFTEST FAILED', fails))
    return fails


# ---------------------------------------------------------------- the standalone scan (--luma)
def film_events(S, fps, luma=None, edges=None):
    """what the standalone scan lists, in frame order: [{kind: cut | short shot | pop | step | dip, k, ...}]. No timeline
    is read, so nothing is declared and every picture cut is listed. One event is one row:
      - a luma step on the frame of a picture cut is that cut's row (the row carries the luma on both sides);
      - a dip whose rise is one frame's (it ends on a step or a cut that makes half of the climb or more) rides on that
        row as `fall`; a dip whose fall is one frame's rides on it as `rise`; a dip of which both are one frame's is
        the stretch between two rows that are listed already, and adds nothing;
      - a dip that passes through a blank frame is marked `flat` (a fade through a flat frame) and is kept whatever
        its depth;
      - a picture that is on screen for less than `short_shot` seconds, between two full-frame cuts or between one and
        a film end, is a short shot (k its first frame, k1 the frame after its last)."""
    luma, edges = luma or D_LUMA, edges or D_EDGES
    L = S['mean']
    n = len(L)
    flat = (np.asarray(S['sd']) < float(edges['blank_sd'])) & (np.asarray(S['span']) < float(edges['blank_span']))
    cuts = picture_cuts(S, edges, fps)
    rows, at, dips = [], {}, []
    for c in cuts:
        at[c['k']] = dict(c, kind='cut', a=float(L[c['k'] - 1]), b=float(L[c['k']]))
        rows.append(at[c['k']])
    for e in luma_events(L, fps, luma, flat=flat, series=S):
        if e['kind'] == 'dip':
            dips.append(e)
        elif e['kind'] != 'step' or e['k'] not in at:
            if e['kind'] == 'step':
                at[e['k']] = e
            rows.append(e)
    for e in dips:
        up = next((at[q] for q in range(e['k'] + 1, e['to'] + 1) if q in at and L[q] - L[q - 1] >= 0.5 * (e['right'] - e['b'])), None)
        down = next((at[q] for q in range(e['k'], e['from'], -1) if q in at and L[q - 1] - L[q] >= 0.5 * (e['left'] - e['b'])), None)
        if up is not None and down is not None:
            continue                                                     # a darker stretch between two steps or cuts: both lines are there already
        if up is not None:
            up['fall'] = e                                               # the climb out of the dip is one frame's: the luma falls, then steps up
        elif down is not None:
            down['rise'] = e                                             # the fall into it is one frame's: the luma steps down, then rises
        else:
            rows.append(e)
    for s in short_shots(cuts, n, max(2, int(round(float(edges['short_shot']) * fps)))):
        rows.append({'kind': 'short shot', 'k': s['k0'], 'k1': s['k1'], 'frames': s['k1'] - s['k0'], 'edge': s['edge']})
    order = {'dip': 1, 'short shot': 2}
    return sorted(rows, key=lambda e: (e['k'], order.get(e['kind'], 0)))


def _event_line(e, fps):
    t = lambda k: k / float(fps)
    head = '  %-10s %8.3f s  frame %5d  ' % (e['kind'], t(e['k']), e['k'])
    if e['kind'] == 'short shot':
        ends = ("the film's first frame" if e['edge'] == 'first' else 'the cut at %.3f s' % t(e['k']),
                "the film's last frame" if e['edge'] == 'last' else 'the cut at %.3f s' % t(e['k1']))
        return head + '%d frames (%.3f-%.3f s), between %s and %s' % (e['frames'], t(e['k']), t(e['k1']), ends[0], ends[1])
    if e['kind'] == 'dip':
        return head + '%+7.1f  (luma %.1f at %.3f s -> %.1f -> %.1f at %.3f s)%s' % (
            e['size'], e['left'], t(e['w0']), e['b'], e['right'], t(e['w1']), '  a fade through a flat frame' if e.get('flat') else '')
    if e['kind'] == 'cut':
        line = head + '%+7.1f  (luma %.1f -> %.1f)  the picture changes by %.1f on %d %% of the frame' % (e['luma'], e['a'], e['b'], e['size'], int(round(100 * e['share'])))
    else:
        line = head + '%+7.1f  (luma %.1f -> %.1f)' % (e['size'], e['a'], e['b'])
    d = e.get('fall')
    if d:
        line += '; before it %s (luma %.1f at %.3f s -> %.1f)' % ('the picture fades to a flat frame' if d.get('flat') else 'the luma falls by %.1f' % (d['left'] - d['b']),
                                                                 d['left'], t(d['w0']), d['b'])
    d = e.get('rise')
    if d:
        line += '; after it %s (luma %.1f -> %.1f at %.3f s)' % ('the picture comes up from a flat frame' if d.get('flat') else 'the luma rises by %.1f' % (d['right'] - d['b']),
                                                                d['b'], d['right'], t(d['w1']))
    return line


def listing(film):
    """(lines, events, fps): the standalone scan of one film as --luma prints it. events is None, and lines hold the
    reason, when the film cannot be decoded. The frame rate is the film's own (film_fps), and the two windows that are
    counted in frames, the dip half-window and the short shot, are sized with it."""
    name = os.path.basename(film)
    S = scan(film)
    if S['n'] < 3:
        return ['%s could not be decoded (%d frames)' % (name, S['n'])], None, None
    fps, note = film_fps(film)
    ev = film_events(S, fps)
    L = S['mean']
    lines = ['%s: %d frames at %g frames a second (%.2f s), mean luma %.1f (min %.1f, max %.1f)%s' % (
        name, S['n'], round(fps, 3), S['n'] / fps, float(L.mean()), float(L.min()), float(L.max()), '; ' + note if note else '')]
    lines += [_event_line(e, fps) for e in ev]
    kinds = [(k, sum(1 for e in ev if e['kind'] == k)) for k in ('cut', 'short shot', 'pop', 'step', 'dip')]
    lines.append('%d lines%s' % (len(ev), ': ' + ', '.join('%d %s' % (c, k) for k, c in kinds if c) if ev else ''))
    lines.append('  cut: the picture changes by %g levels or more in one frame, %g times the change on either side. short shot: under %d frames (%g s) '
                 'between two full-frame cuts, or between one and a film end.' % (D_EDGES['cut'], D_EDGES['cut_ratio'],
                                                                                 max(2, int(round(D_EDGES['short_shot'] * fps))), D_EDGES['short_shot']))
    lines.append('  pop >= %g, step >= %g, dip >= %g levels of mean luma (a dip is measured against the %g s on each side); a fade through a flat frame at any depth.' % (
        D_LUMA['pop'], D_LUMA['step'], D_LUMA['dip'], D_LUMA['dip_window'] / 2.0))
    lines.append('  No timeline is read here, so the planned cuts and fades are listed with the rest. This is a listing to read, not a verdict.')
    return lines, ev, fps


def _luma_cli(film):
    lines, ev, _ = listing(film)
    print('\n'.join(lines))
    return 0 if ev is not None else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(1 if selftest() else 0)
    if '--luma' in sys.argv:
        if not a or not os.path.isfile(a[0]):
            print('usage: python gates/shot_edges_gate.py --luma <film.mp4>')
            sys.exit(2)
        sys.exit(_luma_cli(a[0]))                                        # 0: the listing was printed; 1: the film could not be read
    if not a or not os.path.isdir(a[0]):
        print(__doc__)
        sys.exit(2)
    if not os.path.exists(os.path.join(a[0], 'out', 'timeline.json')):
        print('no out/timeline.json in %s (node export_timeline.js scenes/timing_<name>_data.js scenes/shots.js writes it)' % a[0])
        sys.exit(2)
    c = EG._ctx_from_project(os.path.abspath(a[0]), a[1] if len(a) > 1 else None)
    try:
        c['vo_phases'] = json.load(open(os.path.join(c['project'], 'vo', '%s_phases.json' % c['name']), encoding='utf-8'))
    except (OSError, ValueError):
        c['vo_phases'] = None
    bad = 0
    for name, ok, dd in run(c):
        print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', dd)); bad += 0 if ok else 1
    sys.exit(1 if bad else 0)
