# -*- coding: utf-8 -*-
"""qa_film.py — adversarial gates on a finished v3 film. Every gate prints PASS/FAIL; exit 1 if any FAIL.

    node export_timeline.js scenes/timing_film_data.js scenes/shots.js     # writes out/timeline.json
    python qa_film.py                                                      # reads qa.json + film.json
    python qa_film.py --profile picture                                    # the look gates only (seams, motion, overlays, lint, canary, text) + CREDIT
    python qa_film.py --profile words                                      # v5.3: the wording gates only (narration, claims, labels, text) + CREDIT
    python qa_film.py --only seam,"no long freeze"                         # v5.3: just the named gates: a scoped run, not a release verdict
    python qa_film.py --variant ja                                         # v5.3: a second-language cut listed in film.json "variants"

  1  container        1920x1080, 30 fps CFR
  2  duration         film length = narration clock (+ tail)
  3  length cap       v5.3: the film is not longer than film.json max_length_s (0.05 s of tolerance, the key as
                      tools/storyboard.py and tools/budget.py read it); without the key: not configured - skipped
  4  open frame       not black once the head fade is done. For a film that opens on a poster (film.json "open":
                      "poster") the row comes from gates/poster_gate.py instead: frame 0 is a picture and a reading
                      line is up within 0.5 s
  5  black frames     no black / near-black frames mid-film
  6  cuts land        the picture changes across every scripted cut far more than just before it (relative test:
                      white-to-white UI cuts change 2-4 % of pixels, a push in progress ~7 %, a still ~0 %)
  7  blank after cut  the frame 0.4 s after a cut is not a flat, inkless plate
  8  no long freeze   never frozen longer than max_hold (measured at 640x360 so slow pushes register). v5.3: inside a
                      product shot of a locked film (film.json "product_camera": "locked") the limit is 6.5 s, and a
                      highlight drawing or leaving, a scroll step or a narration line starting counts as life
                      (gates/camera_policy_gate.py freeze_policy); every other film is judged as before
  9  loudness         -17..-15 LUFS integrated, true peak <= -1 dBTP
 10  required lines   phrases that must be in the narration (honesty line, product messaging)
 11  no over-claims   banned phrases absent from narration and rendered scene text (comments stripped)
 12  hygiene          no identifier pattern (emails, tokens, internal hosts, customer names) in authored text
 13  claims traced    every claim listed in claims.json is spoken and has a source (the other direction, every figure
                      the film speaks or shows is a listed claim: gates/claims_gate.py)
 14  captions         SRT exists, ordered, ends inside the film
 15+ plug-in gates   gates/*.py modules (seams, motion, overlays, audio, lint, canary, snapshots, ledger (v5.3 rows:
                      voice licence · footage vetted · people cleared), text, grade,
                      leaks; v5.1: hold_gate — recreated beats move first then hold, the hold window stays still ·
                      look_gate — one look per shot type, no forbidden effect on a beat's look · pair_gate — start vs end
                      frame of a recreated beat (anchors ≤ 2 px, words and names in the plan) · identity_gate — untouched
                      shots render the same picture across a cut-list bump ·
                      v5: chart_gate — every chart figure is a claims.json value · reveal_gate — hand-over on one
                      frame, join invisible, lane frame equals the still · annotate_gate — marks on evidence, strokes
                      clear of product text, glass budget, leak only in a seam window · skin_gate — brand_kit check on the
                      active skin, scene tokens ⊆ skin, review sign-off · sfx_gate — no transient within 0.15 s of a
                      loud word onset, one impact per act, stem level). Modules that read the mounted scene share one
                      receipts probe (gates/_receipts.py -> out/scene_receipts.json, ~2 s).
                      v5.3: narration_gate — narration lint, narration devices, narration terms, narration signoff ·
                      camera_policy_gate — camera locked, camera runs · highlight_gate — highlight fit (a marker sits
                      on its line of text), claim legible (a spoken figure can be read on the frame; warnings only) ·
                      edge_gate — edges clean (no line of product text cut by a frame edge or a scroll band) ·
                      shot_edges_gate — shot edges (no loading line, spinner, blank or run-out frame at a shot end),
                      luma steps, wordless hold · claims_gate — claims listed, claims sourced, absolutes, latency
                      sourced · labels_gate — labels policy, screen terms (both read text only, through
                      tools/wording_sheet.py) · name_scan_gate — name scan · overlay_gate adds overlay on blank (every
                      OVL.plate on an ink-free area for its whole time, clear of camera moves and seams) · look_gate
                      adds look register (the device calls and shader seams a film's register forbids) · grade_gate
                      adds broll grade (a graded b-roll clip inside the bounds of its ledger record) ·
                      continuity_gate — look continuity (across story shots, warnings only) · colour_gate — colour
                      tags, colour round trip, edge columns · chart_gate prints three rows, chart claims, chart
                      figures and chart source (qa.json "chart_source": "require" or an object, see
                      gates/chart_gate.py; the lint takes "lint_strict": "all" and "lint_tweens": true) ·
                      voice_gate — voice heard (the film transcribed and held against the script) and voice sync (the
                      film's narration against its narration track); both need qa.json voice_check and a local
                      speech model, else warn: not run · variant_gate — variant cues (a second-language cut keeps
                      every cue of the picture, in the picture's order) · cutdown_gate — cutdown joins (every list in
                      cuts/ still cuts in pauses, outside seam windows, within its target) · poster_gate — row 4 for
                      a film that opens on a poster.
 16  CREDIT           the mandatory "Crafted with FDE Demo Builder · by Ahmed Awan" line is on the end screen

Scope of a run (v5.3). The built-in rows 1 to 14 and CREDIT run in every profile.
  --profile NAME, --profile=NAME or qa.json "profile":
      full     (default) every module in gates/
      picture  the modules that decide whether the film looks right
      words    narration_gate, claims_gate, labels_gate, text_gate: for a wording change after the picture is locked
      The closing line of a picture or words run names the profile: the verdict on the film is the full profile's.
  --only a,b   only the named gate modules (with or without _gate) and built-in rows. A row name with spaces goes in
               quotes or takes underscores (no_long_freeze); the name of a row a gate module prints runs that module.
               A scoped run says 'scoped run - not a release verdict', exits 1 on a failure, writes
               out/qa_report_scoped.json and leaves out/qa_report.json as it was.
  --variant LANG   the second-language cut <name>_<lang> of film.json "variants" (tools/lang_clock.py; built by
               build_film.py --variant LANG): its script, narration files and output are checked on the source film's
               picture. The other keys of its entry (max_length_s, tail ...) replace those of film.json, and the keys
               of qa.json "variants": {"<lang>": {...}} replace the top-level keys of qa.json, for that run.
A span or a review patch (tools/span.py) is refused: QA judges the film of one full render.
"""
import array, ast, glob, importlib, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
Q = json.load(open(os.path.join(HERE, 'qa.json'), encoding='utf-8'))
C = json.load(open(os.path.join(HERE, 'film.json'), encoding='utf-8'))
ARGV = sys.argv[1:]
TOOLS, gdir = os.path.join(HERE, 'tools'), os.path.join(HERE, 'gates')


def flag(name):
    """The value of `--name=value` or `--name value`, whichever comes first: None when the flag is absent, '' when it
    carries no value."""
    for i, a in enumerate(ARGV):
        if a.startswith(name + '='):
            return a.split('=', 1)[1]
        if a == name:
            return ARGV[i + 1] if i + 1 < len(ARGV) and not ARGV[i + 1].startswith('--') else ''
    return None


# ---------------------------------------------------------------- v5.3: --variant LANG, a second-language cut
# The variant is the film <name>_<lang> of film.json "variants": its own script, narration files and output on the
# source film's picture. Its entry replaces film.json keys and qa.json "variants": {"<lang>": {...}} replaces qa.json
# keys for this run. Nothing is written here: build_film.py --variant makes the clock and the variant's scene.
VARIANT = flag('--variant')
VARIANT_SCRIPT = None
if VARIANT is not None:
    sys.path.insert(0, TOOLS)
    try:
        import lang_clock as LC
    except ImportError as e:
        raise SystemExit('--variant needs tools/lang_clock.py: %s' % e)
    VAR = next((v for v in LC.variants(C) if v['lang'] == VARIANT), None)
    if VAR is None:
        raise SystemExit('film.json has no variant "%s" (it lists: %s)' % (VARIANT, ', '.join(v['lang'] for v in LC.variants(C)) or 'none'))
    try:
        _target = LC.resolve(HERE, VARIANT, cfg=C)['target']
        _scene = LC.variant_scene(HERE, VARIANT, cfg=C, write_file=False).split('?')[0]
    except ValueError as e:
        raise SystemExit('the %s variant cannot be checked: %s' % (VARIANT, e))
    VARIANT_SCRIPT = os.path.join(HERE, str(VAR.get('script') or 'vo_script.py'))
    if not os.path.exists(VARIANT_SCRIPT):
        raise SystemExit('the %s variant cannot be checked: its script %s is missing' % (VARIANT, os.path.relpath(VARIANT_SCRIPT, HERE)))
    # The variant's script is loaded now, so that a missing scene stops the run before anything is measured. It is
    # registered as vo_script once it has run, unless it imported the source script itself: that module then keeps the
    # name, so a gate that runs the variant's script again (gates/text_gate.py) finds the source script behind its import.
    sys.path.insert(0, HERE)
    if os.path.abspath(VARIANT_SCRIPT) != os.path.abspath(os.path.join(HERE, 'vo_script.py')):
        import importlib.util
        _spec = importlib.util.spec_from_file_location('vo_script', VARIANT_SCRIPT)
        vo_script = importlib.util.module_from_spec(_spec); _spec.loader.exec_module(vo_script); sys.modules.setdefault('vo_script', vo_script)
    else:
        import vo_script
    if _target not in (getattr(vo_script, 'SCENES', None) or {}):
        raise SystemExit('the %s variant cannot be checked: %s has no scene "%s" in SCENES' % (VARIANT, os.path.relpath(VARIANT_SCRIPT, HERE), _target))
    C = dict(C, **{k: v for k, v in VAR.items() if k not in ('lang', 'script', 'anchors', 'name', 'output')})
    C['name'], C['scene'] = _target, _scene
    C['output'] = VAR.get('output') or 'out/%s.mp4' % C['name']
    _qv = Q.get('variants')
    _qv = _qv.get(VARIANT) if isinstance(_qv, dict) else None
    Q = dict(Q, **(_qv if isinstance(_qv, dict) else {}))
NAME = C.get('name', 'film')
FILM = os.path.join(HERE, C.get('output', 'out/%s.mp4' % NAME))
SRT = os.path.splitext(FILM)[0] + '.srt'
TL = json.load(open(os.path.join(HERE, 'out', 'timeline.json'), encoding='utf-8'))
if isinstance(C.get('variants'), list) and C['variants']:      # one folder, several films: out/timeline.json belongs to the last build
    try:
        _own = float(json.load(open(os.path.join(HERE, 'vo', NAME + '_phases.json'), encoding='utf-8'))['total'])
    except (OSError, ValueError, KeyError, TypeError):
        _own = None
    if _own is not None and abs(float(TL['total']) - _own) > 0.01:
        # a build writes the whole plan of its film; the timeline export alone would leave the caption groups of the other film in out/
        raise SystemExit('out/timeline.json was exported for another film of this project (its clock is %.2f s, %s runs %.2f s): build %s '
                         'again, or, when its picture in out/ is still the one to check, python build_film.py %s--skip-render'
                         % (float(TL['total']), NAME, _own, NAME, '--variant %s ' % VARIANT if VARIANT is not None else ''))
TOTAL, FPS, fails = float(TL['total']), 30, []
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# ---------------------------------------------------------------- the scope of the run: a profile, or --only
# profiles: 'full' (default) runs every gates/*.py module; 'picture' runs the modules that decide whether the film
# LOOKS right (seams, motion, overlays, lint, determinism, text, and the v5 layers: charts, reveals, annotations/glass/
# light, skin: each < 10 s on the Acme sample) and skips the slower audit modules (audio, sfx, ledger, snapshots,
# leak OCR, grade). The built-in picture/sound rows and the CREDIT gate always run. `--profile picture`,
# `--profile=picture` or qa.json "profile". Order matters only for the printout; the CREDIT gate is always last.
# v5.3 adds to 'picture': camera_policy_gate ahead of motion_diag (it rebuilds stale camera samples, which motion_diag
# reads), then highlight_gate (about 0.3 s a picture with the OS text engine, about 4 s with the ONNX one), edge_gate
# (about 1 s), shot_edges_gate (7 to 11 s on the 39 s sample), labels_gate (text only) and colour_gate (about 5 s).
# On a film with plates overlay_gate runs a second Chrome pass: about two seeks for each second a plate is up (24 for
# a plate of up to 12 s) and one a second for a tag that is up longer.
# 'words' (v5.3) is for a wording change after the picture is locked. claims_gate, narration_gate, ledger_gate,
# voice_gate, variant_gate, cutdown_gate, poster_gate, name_scan_gate, continuity_gate and grade_gate run in the full
# profile (claims_gate and narration_gate in 'words' too). A listed module that a project does not have is left out.
PROFILES = {'picture': ['seam_gate', 'camera_policy_gate', 'motion_diag', 'hold_gate', 'look_gate', 'overlay_gate', 'lint_scene', 'canary', 'text_gate',
                        'chart_gate', 'reveal_gate', 'annotate_gate', 'skin_gate', 'highlight_gate', 'edge_gate', 'shot_edges_gate', 'labels_gate',
                        'colour_gate'],
            'words': ['narration_gate', 'claims_gate', 'labels_gate', 'text_gate'],
            'full': None}
prof = flag('--profile')
if prof == '' and '--profile' in ARGV:
    print('--profile needs a name (picture | words | full)'); sys.exit(2)
prof = prof or Q.get('profile', 'full')
if prof not in PROFILES:
    print('unknown profile %r (picture | words | full)' % prof); sys.exit(2)
BUILTIN = ('container', 'duration', 'length cap', 'open frame', 'black frames', 'cuts land', 'blank after cut', 'no long freeze', 'loudness',
           'required lines', 'no over-claims', 'hygiene', 'claims traced', 'captions', 'CREDIT')
# Every film prints one `open frame` row. A film that opens on a poster (film.json "open": "poster"; any other value
# but "fade" is a typing mistake, which the poster gate fails) gets it from gates/poster_gate.py and every other film
# from the built-in test; the poster gate's 'not configured' row is then left out.
POSTER = C.get('open') not in (None, 'fade') and os.path.exists(os.path.join(gdir, 'poster_gate.py'))


def only_names():
    """The names given to --only (`--only=a,b`, `--only a,b` or `--only a b`), or None when the flag is not there."""
    out, there, i = [], False, 0
    while i < len(ARGV):
        if ARGV[i].startswith('--only='):
            there = True; out += ARGV[i].split('=', 1)[1].split(',')
        elif ARGV[i] == '--only':
            there = True
            while i + 1 < len(ARGV) and not ARGV[i + 1].startswith('--'):
                i += 1; out += ARGV[i].split(',')
        i += 1
    return [n.strip() for n in out if n.strip()] if there else None


def row_key(name):
    """A gate or row name as --only compares it: case, spaces, underscores and hyphens do not count."""
    return ' '.join(re.sub(r'[\s_-]+', ' ', str(name).lower()).split())


def plugin_rows(mods):
    """{row name: module} for these gate modules, read from each file's GATE_NAMES line without importing it."""
    out = {}
    for m in mods:
        try:
            hit = re.search(r'(?m)^GATE_NAMES\s*=\s*(\[[^\]]*\])', open(os.path.join(gdir, m + '.py'), encoding='utf-8').read())
            rows = ast.literal_eval(hit.group(1)) if hit else []
        except (OSError, ValueError, SyntaxError):
            rows = []
        for r in rows if isinstance(rows, list) else []:
            out.setdefault(row_key(r), m)
    return out


ONLY = only_names()                            # None: a profile run. A list: a scoped run of just these names
ONLY_ROWS, ONLY_MODS = [], []
if ONLY is not None:
    _have = sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(glob.escape(gdir), '*.py'))
                   if not os.path.basename(f).startswith('_'))
    _rows = {row_key(b): b for b in BUILTIN}
    _mods = {row_key(m): m for m in _have}
    for m in _have:
        if m.endswith('_gate'):
            _mods.setdefault(row_key(m[:-5]), m)
    _plug, _unknown = None, []
    for n in ONLY:
        k = row_key(n)
        if k in _rows:
            ONLY_ROWS.append(_rows[k])
        elif k in _mods:
            ONLY_MODS.append(_mods[k])
        else:
            _plug = plugin_rows(_have) if _plug is None else _plug
            if k in _plug:
                ONLY_MODS.append(_plug[k])
            else:
                _unknown.append(n)
    if _unknown or not ONLY:
        print('--only: %s. Built-in rows: %s. Gate modules (with or without _gate): %s. The name of a row that a gate module prints works too.'
              % ('unknown name%s %s' % ('' if len(_unknown) == 1 else 's', ', '.join(repr(n) for n in _unknown)) if _unknown else 'no name given',
                 ', '.join(BUILTIN), ', '.join(_have) or 'none in gates/'))
        sys.exit(2)
    if POSTER and 'open frame' in ONLY_ROWS:   # this film's open frame row is the poster gate's
        ONLY_MODS.append('poster_gate')
    ONLY_ROWS = [b for b in BUILTIN if b in ONLY_ROWS]
    ONLY_MODS = list(dict.fromkeys(ONLY_MODS))


def want(row):
    """Does this built-in row run? Always in a profile run; in a scoped run only when --only names it."""
    return ONLY is None or row in ONLY_ROWS


RESULTS = []                                   # every gate verdict, written to out/qa_report.json for tools/review_pack.py


def gate(name, ok, detail=''):
    print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', detail))
    RESULTS.append({'name': name, 'ok': bool(ok), 'detail': str(detail)})
    if not ok:
        fails.append(name)


def frame(t, w=160, h=90, crop=None):
    """Grey frame at t; crop=(fraction of height kept from the top) measures above the caption lane."""
    vf = ('crop=iw:ih*%.3f:0:0,' % crop if crop else '') + 'scale=%d:%d,format=gray' % (w, h)
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % t, '-i', FILM, '-frames:v', '1',
                        '-vf', vf, '-f', 'rawvideo', '-'], capture_output=True)
    seg = array.array('B', r.stdout)
    m = sum(seg) / max(1, len(seg))
    sd = (sum((x - m) ** 2 for x in seg) / max(1, len(seg))) ** 0.5
    return m, sd, min(seg or [0]), seg


print('QA  ' + os.path.relpath(FILM, HERE))
if not os.path.exists(FILM):
    raise SystemExit('missing ' + FILM)
_REVIEW_ONLY = None
if os.path.exists(os.path.join(TOOLS, 'span.py')):   # v5.3: a span or an assembled review patch is never judged as the film
    try:
        if TOOLS not in sys.path:
            sys.path.insert(0, TOOLS)
        import span as _SPAN
        _REVIEW_ONLY = _SPAN.review_only(FILM)
    except ImportError:
        _REVIEW_ONLY = None
if _REVIEW_ONLY:
    raise SystemExit('REFUSING: %s is %s. QA judges the film of one full render.' % (os.path.relpath(FILM, HERE), _REVIEW_ONLY))
if ONLY is not None:
    print('only %s: scoped run - not a release verdict' % ', '.join(ONLY_ROWS + ONLY_MODS))
info = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                       'stream=width,height,r_frame_rate,avg_frame_rate:format=duration', '-of', 'default=nw=1', FILM],
                      capture_output=True, text=True).stdout
d = dict(l.split('=', 1) for l in info.splitlines() if '=' in l)
dur = float(d.get('duration', 0))
if want('container'):
    gate('container', d.get('width') == '1920' and d.get('height') == '1080' and d.get('r_frame_rate') == '30/1'
         and d.get('r_frame_rate') == d.get('avg_frame_rate'), '%sx%s %s' % (d.get('width'), d.get('height'), d.get('r_frame_rate')))
# the render is TOTAL + TAIL (build_film.py TAIL: the closing card holds while the credit lands); allow that plus half a second
_argv = sys.argv
try:
    if VARIANT is not None:                          # only TAIL is wanted: the import must not see --variant, which is the build's flag too
        sys.argv = _argv[:1]
    from build_film import TAIL as _TAIL
except (Exception, SystemExit):
    _TAIL = 3.6
finally:
    sys.argv = _argv
_vtail = C.get('tail') if VARIANT is not None else None      # a variant entry may carry its own "tail": build_film.py --variant builds the cut with it
if isinstance(_vtail, (int, float)) and not isinstance(_vtail, bool) and 0 <= _vtail < float('inf'):
    _TAIL = float(_vtail)
if want('duration'):
    gate('duration', TOTAL - 0.1 <= dur <= TOTAL + _TAIL + 0.5, 'film %.2f s vs narration %.2f s (+ %.1f s tail)' % (dur, TOTAL, _TAIL))
if want('length cap'):                               # v5.3: the hard cap, the key read as tools/storyboard.py and tools/budget.py read it
    _cap = C.get('max_length_s')
    if _cap is None:
        gate('length cap', True, 'not configured - skipped (film.json has no max_length_s)')
    else:
        try:
            if TOOLS not in sys.path:
                sys.path.insert(0, TOOLS)
            from storyboard import positive_seconds as _seconds
        except Exception:                            # a project whose tools/storyboard.py is older: the same reading, written out
            _seconds = lambda v: float(v) if not isinstance(v, bool) and isinstance(v, (int, float)) and 0 < v < float('inf') else None
        _cap_s = _seconds(_cap)
        if _cap_s is None:
            gate('length cap', False, 'film.json max_length_s %s is not a positive number of seconds' % json.dumps(_cap, ensure_ascii=False)[:40])
        else:
            gate('length cap', dur <= _cap_s + 0.05, 'film %.2f s, max_length_s %g s%s' % (dur, _cap_s, '' if dur <= _cap_s + 0.05 else ' (%.2f s over)' % (dur - _cap_s)))

if not POSTER and want('open frame'):
    m, sd = frame(0.45)[:2]
    gate('open frame', m > 12 or sd > 6, 'mean %.1f std %.1f' % (m, sd))
if want('black frames'):
    bad, t = [], 0.6
    while t < dur - 0.6:
        m, sd = frame(t)[:2]
        if m < 4 and sd < 2:
            bad.append(round(t, 2))
        t += 0.5
    gate('black frames', not bad, 'offenders %s' % (bad[:6] or 'none'))

# cuts that the seam ledger owns are measured by gates/seam_gate.py (both sides move, so the legacy change tests do not apply)
SEAM_CUTS = [w.get('cut') for w in TL.get('seams', []) if isinstance(w, dict) and isinstance(w.get('cut'), (int, float))]
cuts = [c for c in TL['cuts'] if 1.0 < c < dur - 1.0 and not any(abs(c - sc) < 0.05 for sc in SEAM_CUTS)]
changed = lambda a, b: 100.0 * sum(1 for x, y in zip(a, b) if abs(x - y) > 24) / len(a)
if want('cuts land'):
    weak = []
    for c in cuts:
        p0, p1, po = (frame(x, 640, 360)[3] for x in (c - 6.5 / FPS, c - 3.5 / FPS, c + 1.5 / FPS))
        across, before = changed(p1, po), changed(p0, p1)
        if not (across >= 1.0 and across >= 3.0 * before + 0.2):
            weak.append((round(c, 2), round(across, 1), round(before, 1)))
    gate('cuts land', not weak, 'weak (t, across%%, before%%) %s' % weak[:5] if weak else 'all %d cuts read' % len(cuts))
if want('blank after cut'):
    blank = []
    for c in cuts:
        m, sd, mn = frame(c + 0.4, 640, 360)[:3]
        if sd < 6 and mn > 180 and (m > 235 or m < 20):
            blank.append(round(c, 2))
    gate('blank after cut', not blank, 'offenders %s' % (blank or 'none'))

if want('no long freeze'):
    hold, t = float(Q.get('max_hold', 5.0)), 1.0
    # v5.3: on a locked film a narrated product screen stands still on purpose. gates/camera_policy_gate.py gives the product
    # shots, their limit (6.5 s unless qa.json sets max_hold) and the moments that count as life. Every other film, and a
    # locked film with no product shot in out/camera_curves.json, is judged by the 5.2.6 run below.
    FZ = None
    if C.get('product_camera') == 'locked':
        try:
            if gdir not in sys.path:
                sys.path.insert(0, gdir)
            import camera_policy_gate as _CPG
            FZ = _CPG.freeze_policy(C, Q, HERE, TL)
        except Exception:
            FZ = None
    # a burned-in caption lane changes pixels every word, so the freeze test looks only above it (top 82 % of the frame)
    CAP_BURN = bool((C.get('captions') or {}).get('config')) and (C.get('captions') or {}).get('burn') is not False
    FREEZE_CROP = 0.82 if CAP_BURN else None
    prev, still = frame(t, 640, 360, FREEZE_CROP)[3], []
    while t < dur - 1.0:
        t += 0.5
        cur = frame(t, 640, 360, FREEZE_CROP)[3]
        still.append(sum(abs(x - y) for x, y in zip(prev, cur)) / len(cur) < 0.25)   # True: nothing moved in this half second
        prev = cur
    frozen, limit, why = None, 'never > %.0f s' % hold, ''
    if FZ and FZ.get('product'):
        try:
            frozen = _CPG.frozen_times(still, 0.5, FZ['max_hold'], FZ['life'], 1.0, FZ['product'], FZ['product_hold'])
            limit += ' (%g s inside a product shot of a locked film)' % FZ['product_hold']
        except Exception:
            frozen = None
    if frozen is None:                               # the 5.2.6 run: one limit, and only a changed picture ends a still stretch
        frozen, run = [], 0.0
        for i, s in enumerate(still):
            run = run + 0.5 if s else 0.0
            if run >= hold:
                frozen.append(round(1.0 + (i + 1) * 0.5, 1))
        if C.get('product_camera') == 'locked' and not (FZ and FZ.get('product')):
            why = ' (locked film with no product shot in out/camera_curves.json: the held-screen limit of a product shot was not applied)'
    gate('no long freeze', not frozen, 'frozen at %s' % frozen[:5] + why if frozen else limit)

if want('loudness'):
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', FILM, '-af', 'loudnorm=I=-16:TP=-1:print_format=json', '-f', 'null', '-'],
                       capture_output=True, text=True)
    st = json.loads(re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)[-1])
    I, TP = float(st['input_i']), float(st['input_tp'])
    gate('loudness', -17.0 <= I <= -15.0 and TP <= -1.0, 'I %.2f LUFS  TP %.2f dBTP' % (I, TP))

sys.path.insert(0, HERE)
if VARIANT is None:                                  # a variant's script was loaded with the flag, at the top
    import vo_script
script = ' '.join(' '.join(p['text'].split()) for p in vo_script.SCENES[NAME]['phases'])
strip = lambda s: re.sub(r'(?m)//[^\n]*', ' ', re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', s, flags=re.S))
if want('required lines'):
    missing = [p for p in Q.get('required_phrases', []) if p.lower() not in script.lower()]
    gate('required lines', not missing, 'missing %s' % missing if missing else '%d present' % len(Q.get('required_phrases', [])))
if want('no over-claims') or want('hygiene'):
    authored = ''.join(open(os.path.join(HERE, f), encoding='utf-8').read() for f in Q.get('authored', ['scenes/film.html', 'scenes/shots.js']))
if want('no over-claims'):
    said = (script + ' ' + strip(authored)).lower()
    hit = [p for p in Q.get('banned_phrases', []) if p.lower() in said]
    gate('no over-claims', not hit, 'found %s' % hit if hit else 'clean')
if want('hygiene'):
    found = {k: sorted(set(re.findall(p, script + authored, re.I)))[:3] for k, p in Q.get('hygiene_patterns', {}).items()
             if re.search(p, script + authored, re.I)}
    gate('hygiene', not found, str(found) if found else 'clean')

cp = os.path.join(HERE, Q.get('claims', 'claims.json'))
if want('claims traced'):
    if os.path.exists(cp):
        CL = json.load(open(cp, encoding='utf-8'))['claims']
        flat = ' '.join(script.split())
        un = [c['phrase'] for c in CL if c['phrase'] not in flat or not c.get('source')]
        gate('claims traced', not un, 'unbacked %s' % un if un else 'all %d claims traced to the screen' % len(CL))
    else:
        gate('claims traced', False, 'claims.json missing')

if want('captions'):
    if os.path.exists(SRT):
        ts = re.findall(r'(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)', open(SRT, encoding='utf-8').read())
        secs = [(int(a) * 3600 + int(b) * 60 + int(c) + int(e) / 1000, int(f) * 3600 + int(g) * 60 + int(h) + int(i) / 1000)
                for a, b, c, e, f, g, h, i in ts]
        ok = bool(secs) and all(secs[k][1] <= secs[k + 1][0] + 0.001 for k in range(len(secs) - 1)) and secs[-1][1] <= dur + 0.05
        gate('captions', ok, '%d cues' % len(secs))
    else:
        gate('captions', False, 'missing ' + SRT)

# ---------------------------------------------------------------- plug-in gates (gates/*.py)
# Each module exposes GATE_NAMES and run(ctx) -> [(name, ok, detail)]. qa.json "gates" lists the modules to run
# (default: every module in gates/). The mandatory CREDIT gate always runs last and cannot be disabled in a profile
# run; a scoped run (--only) judges what it names and is not a verdict on the film.
ctx = {'film': FILM, 'dur': dur, 'fps': FPS, 'timeline': TL, 'project': HERE, 'cfg': C, 'qa': Q, 'frame': frame, 'name': NAME,
       'claims_json': cp,
       'scene_html': os.path.join(HERE, C.get('scene', 'scenes/film.html')), 'shots_js': os.path.join(HERE, 'scenes', 'shots.js'),
       'script': script, 'srt': SRT, 'vo_phases': json.load(open(os.path.join(HERE, 'vo', NAME + '_phases.json'))) if os.path.exists(os.path.join(HERE, 'vo', NAME + '_phases.json')) else None,
       'words': json.load(open(os.path.join(HERE, 'vo', NAME + '_words.json'))) if os.path.exists(os.path.join(HERE, 'vo', NAME + '_words.json')) else None}
# v5.3 context keys.
#   phases   this film's narration in script order: {name, voice, text, draft}, plus the phase's own "caption", "silent"
#            and "from_take" when it has them
#   variant  the language under test (--variant), or None
#   spoken   what the voice says, {phase: [{t, w}]}. Without a variant it is `words`. On a variant `words` becomes the
#            source words on the variant's clock (vo/<name>_cues.json, what the cues of the picture resolve against)
#            and `spoken` keeps the voice's own tokens, for the sound gates
ctx['phases'] = [dict({'name': p.get('name'), 'voice': p.get('voice'), 'text': ' '.join(str(p.get('text') or '').split()), 'draft': bool(p.get('draft'))},
                      **{k: p[k] for k in ('caption', 'silent', 'from_take') if p.get(k) is not None})
                 for p in vo_script.SCENES[NAME]['phases'] if isinstance(p, dict)]
ctx['variant'], ctx['spoken'] = VARIANT, ctx['words']
_cues = os.path.join(HERE, 'vo', NAME + '_cues.json')
if VARIANT is not None and os.path.exists(_cues):
    ctx['words'] = json.load(open(_cues, encoding='utf-8'))
if ONLY is not None:                                 # a scoped run: just the modules --only names
    mods = ONLY_MODS
else:                                                # a profile run (PROFILES, at the top of this file)
    wanted = Q.get('gates') if Q.get('gates') is not None else PROFILES[prof]
    # The folder name is escaped, as in the --only listing above: a `[` or `]` in the project path is a character of the
    # path, not a pattern. Unescaped, a project folder named with square brackets listed no module and ran no plug-in gate.
    mods = wanted if wanted is not None else sorted(os.path.splitext(os.path.basename(f))[0] for f in glob.glob(os.path.join(glob.escape(gdir), '*.py'))
                                                    if not os.path.basename(f).startswith('_'))
    if PROFILES[prof] is not None:
        mods = [m for m in mods if os.path.exists(os.path.join(gdir, m + '.py'))]
        print('profile %s: %d gate modules (%s)' % (prof, len(mods), ', '.join(mods)))
if mods:
    sys.path.insert(0, gdir)
    for mname in mods:
        try:
            M = importlib.import_module(mname)
            for name, ok, detail in M.run(ctx):
                if mname == 'poster_gate' and str(detail).startswith('not configured') and any(r['name'] == 'open frame' for r in RESULTS):
                    continue                         # the built-in row above is this film's `open frame`
                gate(name, ok, detail)
        except Exception as e:                      # a broken gate is a failed gate, never a skipped one
            gate(mname, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160]))
if POSTER and want('open frame') and not any(r['name'] == 'open frame' for r in RESULTS):
    m, sd = frame(0.45)[:2]                          # a film that opens on a poster, in a run without the poster gate
    gate('open frame', m > 12 or sd > 6, 'mean %.1f std %.1f (gates/poster_gate.py was not in this run)' % (m, sd))

if want('CREDIT'):
    import credit as CR
    if C.get('creator_credit', True) is False:
        gate('CREDIT', not CR.check(FILM, verbose=False), 'Creator attribution omitted per film configuration')
    else:
        gate('CREDIT', CR.check(FILM, verbose=False), '"%s" on the end screen (default)' % CR.CREDIT_TEXT)

# A profile run writes out/qa_report.json. A scoped run writes out/qa_report_scoped.json and leaves out/qa_report.json
# as it was: tools/deliver.py, tools/release_check.py and tools/cutdown.py read that file as the verdict on the film.
REPORT = 'qa_report.json' if ONLY is None else 'qa_report_scoped.json'
try:
    os.makedirs(os.path.join(HERE, 'out'), exist_ok=True)
    rep = {'film': os.path.relpath(FILM, HERE), 'profile': prof if ONLY is None else 'scoped', 'gates': RESULTS, 'failed': fails}
    if ONLY is not None:
        rep['only'] = ONLY_ROWS + ONLY_MODS
    if VARIANT is not None:
        rep['variant'] = VARIANT
    json.dump(rep, open(os.path.join(HERE, 'out', REPORT), 'w', encoding='utf-8'), indent=1, ensure_ascii=False)
except Exception as e:                        # the report is a convenience; the verdict below is the contract
    print('  (%s not written: %s)' % (REPORT, e))
if ONLY is None:                                     # the verdict on the film is the full profile's; another profile says which one it was
    print('\n%s  (%d failed)%s' % ('ALL GATES PASS' if not fails else 'FAILED: ' + ', '.join(fails), len(fails),
                                   '' if prof == 'full' else '  - profile %s, not the full run' % prof))
elif fails:
    print('\nFAILED: %s  (%d failed)\nscoped run - not a release verdict' % (', '.join(fails), len(fails)))
else:
    print('\nscoped run - not a release verdict  (0 failed)')
sys.exit(1 if fails else 0)
