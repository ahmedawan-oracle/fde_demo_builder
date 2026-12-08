# -*- coding: utf-8 -*-
"""build_film.py — v5: plan → preflight → render → mix → master → mux → captions → MANDATORY credit → ledger → exports.

    python build_film.py [--skip-render] [--skip-canary] [--skip-wording] [--autonomous] [--variant <lang>]
                                                                                (reads film.json; see film.example.json)

  0. plan + preflight   (v5.1: every build is a take — out/takes.jsonl + .history/takes/<n>/, tools/takes.py)
       draft name              v5.3: film.json "delivery" + a draft status → tools/deliver.py sets film.json "output" to
                               out/<Title>_DRAFT_v<N>.mp4 before anything reads it (a film with no delivery block keeps its name)
       skin                    film.json "skin": skins/<name>.json → tools/skin_apply.py writes scenes/skin_data.js (window.SKIN +
                               the tokens as CSS variables on :root at load) and rewrites design.md's tokens; the head-fade plate
                               is the skin's `black` token (light skins open from their own paper, never from a dark flash)
       export_timeline.js      cuts, seams (seams.json → scenes/seams_data.js), shots, sync points → out/timeline.json;
                               v5.3: film.json product_camera / register / labels / status → scenes/film_cfg_data.js (window.FILM_CFG:
                               the camera policy, and the Draft mark the scene draws), blank_areas.json → scenes/blank_areas_data.js.
                               Whether the scene draws the Draft mark on this build's picture is noted here and goes into the
                               render receipt and the take ("draft_mark"): tools/deliver.py does not move a film that has it
       captions export         scenes/captions.json → out/caption_groups.json + scenes/captions_data.js (lib/captions.js); with
                               "captions": {"luma"} the lane's luma is probed once for the ink of each phase (gates/overlay_gate.py
                               --probe), v5.3: and again when a phase that draws burned-in captions has no entry in
                               out/caption_luma.json, the file the probe writes (a phase the probe could not measure is noted in
                               out/caption_probe_<name>.json and not asked for again until its captions move; a luma file kept
                               under another name is read as it is)
       chapters                film.json "chapters": tools/chapters.py from STORYBOARD.md + seams.json + the narration →
                               out/chapters.vtt, chapters_youtube.txt, timeline.md, chapters.json (--merge when the film is < 60 s)
       doctor --fast           ffmpeg / node / Chrome / edge-tts / fonts / disk
       disk                    v5.3: tools/clean.py estimates what this build writes against the free space (a warning only)
       footage                 v5.3: python tools/ingest.py check, only in a project that holds ingest records (<copy>.ingest.json);
                               a clip that extraction would get wrong stops the build
       lint_scene              static determinism + seekability scan (errors block the render; "lint": "strict" blocks warnings)
       camera ladder           node scenes/lib/camera.js --curves (pose ladder lint + zoom budget → out/camera_report.json; with
                               film.json "product_camera" also the camera policy and what the gates read: out/camera_curves.json)
       cues                    v5.3: node check_cues.js, only for a film with "product_camera" or a --variant build: a word cue
                               that no spoken word answers stops the build
       storyboard check        STORYBOARD.md must be locked and add up to the narration (--autonomous for a drive-it run)
       wording                 v5.3: python tools/wording_sheet.py, the findings QA would fail after the render (out/wording_sheet.md);
                               --skip-wording for a draft render whose claims are not final
       canary                  render a few frames twice and compare (determinism); --skip-canary to accept a known seam;
                               v5.3: a probe that crashed twice stops the build as that, not as a seam (start the build again)
  1. render   scenes/film.html deterministically (render_frames.js): 1920x1080, 30 fps CFR, frame 0 = clock 0;
              the first frame is compared with the skin's head-fade plate (warn-only; not for film.json "open": "poster",
              which the scene gets as ?open=poster). v5.3: the capture hashes go to out/seg_<name>.frames.json (tools/span.py),
              and the render receipt to out/seg_<name>.render.json (tools/takes.py: the picture's size and whether the scene
              drew the Draft mark on it, on record even when the build stops before its take)
  2. mix      narration (pan-upmixed, optional voice preset, optional "fx" voice chain) + bed (optional "fx" bed chain, carved
              around the voice band, optional "bed_env" breathe/swell gain curve) + SFX: a hand-made stem ("sfx": "path.wav")
              or "sfx": {"auto": true} → audio/sfx_synth.py (once) + audio/sfx_place.py from out/timeline.json + sync.json,
              word-safe, rendered as out/sfx_<name>.wav with the bus gain already in it (optional "fx" sfx chain);
              writes out/stem_vo_<name>.wav / out/stem_bed_<name>.wav for the audio gates
  3. master   two-pass LINEAR loudnorm to -16 LUFS / TP -1.5; refuses to ship if loudnorm falls back to dynamic;
              v5.3: out/master_<name>.json records the sha256 of what the master was made from (tools/span.py)
  4. mux      video copy + AAC 256k, faststart, provenance in the container comment (no paths, no user names)
  5. captions out/<film>.srt (+ .vtt) from the same caption groups the lane burns in — with "captions": {"ass": true} the
              .ass sidecar with per-word timing, .srt and .vtt come from ONE tools/captions_ass.py call (+ overrides)
  6. credit   credit.py stamps "Crafted with FDE Demo Builder · by Ahmed Awan" on the end screen and verifies it.
              This step is not optional: there is no flag to skip it, and QA fails a video without it.
  7. after    media ledger marks what the build used; v5.3: audio/sound_sheet.py writes out/sound_sheet.txt (measured, not
              heard); film.json "exports" derive presets (tools/export.py: chapters, .ass, burn_ass, reflow crops ride
              along); the storyboard truth pass redraws out/storyboard.html from the real frames; the take ledger
              (tools/takes.py) gets one record, v5.3 with the picture's file and whether it carries the Draft mark.

--variant <lang> (v5.3, references/second-language.md): the same edit on the clock of a second-language narration.
tools/lang_clock.py makes that clock and the variant's scene fresh at every build and refuses while an anchor or the
target script does not hold. The film is out/<name>_<lang>.mp4 unless the variant names an "output"; exports, the
chapter files, the storyboard check, the wording sheet and the sound sheet are the source film's and are left out.
The plan data in out/ and scenes/ (timeline.json, camera_curves.json, caption_groups.json, captions_data.js) is
that of the film built last: check or export a film after its own build, not after the build of another language.

film.json keys the build reads since v5.3 (every one optional; without them the build is the 5.2.6 build):
    "delivery": {"dir", "title"} + "status"   a draft builds to out/<Title>_DRAFT_v<N>.mp4 (tools/deliver.py)
    "product_camera", "register", "labels"    exported to the scene (window.FILM_CFG); the build stamps no Draft mark. The
                                              scene draws it while "labels": {"draft": true} and "status" is not approved
                                              ("Approved" and "approved" are one value), and the take records whether the
                                              picture carries it; --skip-render keeps the value of the picture it reuses
    "open": "poster"                          the scene gets ?open=poster and frame 0 is not held against the head-fade plate
    "variants": [{"lang", "script", "output"}]   see --variant
    "tail": 3.6                               seconds the film holds after the last word (tools/budget.py reads the same key)

film.json keys added in v5 (every one opt-in; a v4 film.json builds exactly as before):
    "skin": "skins/harbor.json", "skin_design": true, "skin_strict": false
    "captions": {..., "ass": true, "overrides": "captions_overrides.json"}
    "captions": {..., "burn": false, "translation": "captions_ar.json", "fonts_dir": "assets/fonts"}
    # use exports:["burn_ass"] for the localized master
    "chapters": true | {"merge": "auto"|true|false, "min": 10, "max_title": 40, "snap": 0.75}
    "sfx": {"auto": true, "sync": "sync.json", "db": -14, "guard": 0.15, "nudge": 0.12, "dir": "audio/sfx"}
    "fx": {"buses": {"voice": {"preset": "voice-booth"}, "bed": {"preset": "bed-under-voice"}, "sfx": {"preset": "sfx-tight"}}}
    "bed_env": true | {"breathe": -3, "swell": "climax"|<seconds>|null, "swell_dur": 2.0, "max_slope": 6}
Order inside the voice bus: voice_preset first, then the "fx" chain (level_match in the gates still sees the raw stems).
The bed chain runs BEFORE the carve (its static presence dip is the bias the carve works under); the gain curve multiplies
the carved bed. Templates with everything switched on: templates/films/<booth-trailer|customer-story|feature-walkthrough|pitch>.

The narration is the clock: the total length comes from vo/<name>_phases.json, so picture and sound cannot drift.
v5.3: the build stops before it reads that clock while vo/<name>_takes.json says "unfinished": a narration run stopped half
way, and the track may speak another line than the clock and the timing files hold. python gen_vo_multivoice.py <name>
finishes such a run, or python tools/revoice.py <name> --hold on a held clock (narration_unfinished() below). A project
with no such file, as every project made before v5.3, builds as it did.
"""
import json, math, os, re, subprocess, sys


def narration_unfinished(project, names, scripts=None):
    """v5.3: the refusal for narration that a run left half replaced, or None.

    gen_vo_multivoice.py and tools/revoice.py list the phases whose take a run replaces under "unfinished" in
    vo/<scene>_takes.json, from before the track changes until the clock and the timing files are written. A record that
    still has the key is of a run that stopped half way: the track may speak a line whose word times and timing files are
    still the old line's, and a film built now would pair the two. The sentence names the scene, the phases the record
    lists and the two commands that finish such a run: the generator on a clock that is not held, tools/revoice.py --hold
    on one that is. The record says which clock this is, and that command is named first. Several scenes make one line.
    A project made before v5.3 has no such file, a run that finished leaves no such key, and a record that cannot be read
    is no record, as the generator reads it: None for each. `names` are the scenes whose narration the build reads;
    `scripts` is {scene: script file} for a scene that is not in vo_script.py, so that the commands name the file."""
    found = []
    for name in names:
        try:
            with open(os.path.join(project, 'vo', '%s_takes.json' % name), encoding='utf-8') as fh:
                record = json.load(fh)
        except (OSError, ValueError):
            continue
        if not isinstance(record, dict) or 'unfinished' not in record:
            continue
        listed, takes = record['unfinished'], record.get('takes')
        phases = [n for n in listed if isinstance(n, str) and not (isinstance(takes, dict) and n in takes)] if isinstance(listed, list) else []
        script = (scripts or {}).get(name)
        flag = ' --script %s' % script if isinstance(script, str) and script and os.path.basename(script) != 'vo_script.py' else ''
        generator, revoice = 'python gen_vo_multivoice.py%s %s' % (flag, name), 'python tools/revoice.py %s%s --hold' % (name, flag)
        if phases:
            what = ('a narration run of %s stopped half way and left %s unfinished (vo/%s_takes.json), so its track, its word '
                    'times and its timing files may be of different lines.' % (name, ', '.join(phases), name))
        else:
            what = ('a narration run of %s that replaced no take stopped half way (vo/%s_takes.json says "unfinished" and '
                    'lists no phase), so its track, its clock and its timing files may not agree.' % (name, name))
        if record.get('held'):
            found.append('%s Its clock is held: %s finishes it%s (on a clock that is not held, %s does).'
                         % (what, revoice, '' if phases else ', with the --airs of that run', generator))
        else:
            found.append('%s %s finishes it (on a held clock, %s does).' % (what, generator, revoice))
    return 'REFUSING: ' + ' Also, '.join(found) if found else None


HERE = os.path.dirname(os.path.abspath(__file__))
C = json.load(open(os.path.join(HERE, 'film.json'), encoding='utf-8'))
# v5.3: --variant <lang> builds the same edit on the clock of a second-language narration. The flag is read only when this
# file is the build itself: qa_film.py and tools/span.py import it, and an import must neither write a clock nor rename a film.
VARIANT = VARIANT_SCRIPT = None
if __name__ == '__main__':
    VARIANT = next((a.split('=', 1)[1] for a in sys.argv[1:] if a.startswith('--variant=')), None)
    if VARIANT is None and '--variant' in sys.argv[1:]:
        _i = sys.argv.index('--variant')
        VARIANT = sys.argv[_i + 1] if _i + 1 < len(sys.argv) and not sys.argv[_i + 1].startswith('--') else ''
if __name__ == '__main__' and VARIANT is None and isinstance(C.get('delivery'), dict) and os.path.exists(os.path.join(HERE, 'tools', 'deliver.py')):
    # v5.3: a draft film that has a delivery block builds to out/<Title>_DRAFT_v<N>.mp4. tools/deliver.py owns that name and
    # writes it into film.json "output", so film.json is read again. A film without the block keeps the output it names.
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    try:
        import deliver as _DELIVER
        if _DELIVER.ensure_draft_output(HERE):
            C = json.load(open(os.path.join(HERE, 'film.json'), encoding='utf-8'))
    except Exception as _e:
        print('  note: draft output name not set (%s)' % _e)
if VARIANT is not None:
    if not os.path.exists(os.path.join(HERE, 'tools', 'lang_clock.py')):
        raise SystemExit('REFUSING: --variant needs tools/lang_clock.py, which this project does not have')
    sys.path.insert(0, os.path.join(HERE, 'tools'))
    import lang_clock as LC
    VAR = next((v for v in LC.variants(C) if v['lang'] == VARIANT), None)
    if VAR is None:
        raise SystemExit('REFUSING: film.json has no variant "%s" (it lists: %s)' % (VARIANT, ', '.join(v['lang'] for v in LC.variants(C)) or 'none'))
    try:
        # the clock is made fresh at every build, and the build refuses while an anchor or the target script does not hold
        _clock = LC.make(HERE, VARIANT, cfg=C)
        _found = LC.script_findings(HERE, LC.resolve(HERE, VARIANT, cfg=C)) + _clock['findings']
        if _clock['fatal'] or _found:
            raise SystemExit('REFUSING: the %s clock has findings (python tools/lang_clock.py --lang %s --check):\n  %s'
                             % (VARIANT, VARIANT, '\n  '.join(_found) or 'the phases of the two narrations differ'))
        LC.write(_clock)
        _scene = LC.variant_scene(HERE, VARIANT, cfg=C)       # the source scene with the timing file changed: every tool that takes a scene works on it
    except (FileNotFoundError, ValueError) as e:
        raise SystemExit('REFUSING: %s' % e)
    VARIANT_SCRIPT = os.path.join(HERE, str(VAR.get('script') or 'vo_script.py'))
    C = dict(C, **{k: v for k, v in VAR.items() if k not in ('lang', 'script', 'anchors', 'name', 'output')})
    C['name'], C['scene'] = _clock['target'], _scene
    C['output'] = VAR.get('output') or 'out/%s.mp4' % C['name']        # never the source film's file
    C.pop('exports', None)                                              # tools/export.py reads film.json itself: it would export the source film
NAME = C.get('name', 'film')
if __name__ == '__main__':
    # v5.3: asked once, before this file reads the clock of the film, and only when it is the build itself (an import by
    # qa_film.py or tools/span.py is not a build). A second-language build is made from the narration of two scenes, the
    # source film's and its own (tools/lang_clock.py has read both by now), and its own lines may be in another script file
    _stop = narration_unfinished(HERE, [NAME] if VARIANT is None else [_clock['source'], NAME],
                                 None if VARIANT is None else {NAME: VAR.get('script')})
    if _stop:
        raise SystemExit(_stop)
OUT = os.path.join(HERE, 'out'); os.makedirs(OUT, exist_ok=True)
PHASES_JSON = os.path.join(HERE, 'vo', NAME + '_phases.json')
WORDS_JSON = os.path.join(HERE, 'vo', NAME + '_words.json')
TOTAL = float(json.load(open(PHASES_JSON))['total'])
FPS = int(C.get('fps', 30))
SCENE = C.get('scene', 'scenes/film.html')
SEG = os.path.join(OUT, 'seg_%s.mp4' % NAME)
MIX, MASTER, RAW = (os.path.join(OUT, '%s_%s.wav' % (k, NAME)) for k in ('mix', 'master', 'raw'))
STEM_VO, STEM_BED = (os.path.join(OUT, 'stem_%s_%s.wav' % (k, NAME)) for k in ('vo', 'bed'))
PRE = os.path.join(OUT, 'precredit_%s.mp4' % NAME)
FILM = os.path.join(HERE, C.get('output', 'out/%s.mp4' % NAME))
SRT = os.path.splitext(FILM)[0] + '.srt'
VO = os.path.join(HERE, 'vo_%s.mp3' % NAME)
BED = os.path.join(HERE, C['bed']) if C.get('bed') else None
SFX_CFG = C.get('sfx')
SFX = os.path.join(HERE, SFX_CFG) if isinstance(SFX_CFG, str) and SFX_CFG else None      # v4: a hand-made stem; v5 dict → sfx_auto()
SFX_DB = float(C.get('sfx_db', -5.0))
BED_DB = float(C.get('bed_db', -12.0))             # v4 default -12 (was -9): the pan upmix restores 3 dB of voice
LRA_CONFIG = C.get('loudness_range', 11.0)
if LRA_CONFIG is None or isinstance(LRA_CONFIG, bool):
    raise ValueError('loudness_range must be a number, not null or a boolean')
LUFS_I, LUFS_TP, LUFS_LRA = -16.0, -1.5, float(LRA_CONFIG)
if not math.isfinite(LUFS_LRA) or not 1 <= LUFS_LRA <= 50:
    raise ValueError('loudness_range must be finite and between 1 and 50 LU')
LIMITER_LATENCY_S = 239 / 48000.0                   # alimiter attack=5 ms look-ahead = 239 samples of delay at 48 kHz (v5.1, measured)
_TAIL = C.get('tail', 3.6)                          # v5.3: film.json "tail", for a film that must come in under a hard cap (tools/budget.py)
if isinstance(_TAIL, bool) or not isinstance(_TAIL, (int, float)) or not math.isfinite(_TAIL) or _TAIL < 0:
    raise ValueError('film.json "tail" must be a number of seconds, zero or more')
TAIL = float(C.get('tail', 3.6))                    # music/room tail after the last word (TAIL_S): the closing card HOLDS while the credit lands —
                                                    # credit.py's 4 s window starts at END + TAIL - 4 = END - 0.4, after the lockup's rule has finished
                                                    # (was 1.2: the credit faded in while the last title words were still arriving). A shorter tail
                                                    # brings the credit in over the last words. tools/storyboard.py film_tail() reads this line.
ARGS = sys.argv[1:]
TIMING_DATA = os.path.join(HERE, 'scenes', 'timing_%s_data.js' % NAME)
SHOTS_JS = os.path.join(HERE, 'scenes', 'shots.js')
SKIN = C.get('skin')
SKIN_INFO = None                                    # tools/skin_apply.py report (head_fade, css_vars …) once the skin is applied
FX = (C.get('fx') or {}).get('buses') if isinstance(C.get('fx'), dict) else None
BED_ENV = None                                      # out/bedenv_<name>.wav once audio/envelope.py has written the gain curve

sys.path.insert(0, os.path.join(HERE, 'audio')); sys.path.insert(0, os.path.join(HERE, 'tools'))
try:
    import carve_bed as CB, voice_presets as VP, beat_grid as BG
except ImportError:                                 # a v3 project without the audio/ folder keeps the v3 graph
    CB = VP = BG = None
try:
    import fx_chain as FXC
except ImportError:
    FXC = None


def run(cmd, **kw):
    print('  $', ' '.join(str(c) for c in cmd[:8]), '...' if len(cmd) > 8 else '')
    return subprocess.run(cmd, check=True, **kw)


RECEIPT = {}                                        # the renderer's last JSON line (frames, workers, gl, gl_renderer, wall_s) → the take ledger
T_START = None


def run_receipt(cmd, **kw):
    """run() that streams the child's output and keeps its last JSON line as the render receipt."""
    print('  $', ' '.join(str(c) for c in cmd[:8]), '...' if len(cmd) > 8 else '')
    pr = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace', **kw)
    last = None
    for line in pr.stdout:
        sys.stdout.write(line)
        if line.lstrip().startswith('{') and '"frames"' in line:
            last = line.strip()
    rc = pr.wait()
    if last:
        try:
            RECEIPT.update(json.loads(last))
        except ValueError:
            pass
    if rc:
        raise subprocess.CalledProcessError(rc, cmd)


def have(*rel):
    return os.path.exists(os.path.join(HERE, *rel))


def say(line):
    """v5.3: print() for a line that carries a name the project chose (a phase). Where the output cannot write one of its
    characters (a pipe on a console code page), the character's code is printed in its place: a note never stops a build."""
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        print(line.encode('ascii', 'backslashreplace').decode('ascii'), flush=True)


def lesson(step):
    """v5.1: the one lesson a stage was built on, printed under its header (tools/lessons.py)."""
    try:
        import lessons as LS
        ln = LS.line(step)
        if ln:
            print(ln)
    except Exception:
        pass


def hex_luma_y(hexc):
    """Full-range BT.601 luma of a #RRGGBB plate — what ffmpeg's format=gray reports for a flat frame of that colour
    (measured: the #05161C plate reads 16-17, the #F4F1EA paper ~241)."""
    h = hexc.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.299 * r + 0.587 * g + 0.114 * b


# ---------------------------------------------------------------- 0. plan + preflight
def skin():
    """film.json "skin" → scenes/skin_data.js (+ design.md tokens). The scene must load it: <script src="skin_data.js"></script>."""
    global SKIN_INFO
    if not SKIN:
        return
    if not have('tools', 'skin_apply.py'):
        raise SystemExit('REFUSING: film.json names a skin but tools/skin_apply.py is missing')
    import skin_apply as SK
    SKIN_INFO = SK.apply(HERE, SKIN, design=C.get('skin_design', True))
    print('      skin %s (%s ground, motion %s, captions %s) -> %s · head fade plate %s%s' % (
        SKIN_INFO['name'], SKIN_INFO['background'], SKIN_INFO['motion'], SKIN_INFO['captions'], SKIN_INFO['out'], SKIN_INFO['head_fade'],
        ('; design.md: ' + ', '.join(SKIN_INFO['design_changed'])) if SKIN_INFO['design_changed'] else ''))
    for f in SKIN_INFO['findings']:
        print('      SKIN FINDING  ' + f)
    if SKIN_INFO['findings'] and C.get('skin_strict'):
        raise SystemExit('REFUSING: skin check findings (python tools/brand_kit.py check %s)' % SKIN)
    scene_path = os.path.join(HERE, SCENE.split('?')[0])
    if os.path.exists(scene_path) and 'skin_data.js' not in open(scene_path, encoding='utf-8', errors='replace').read():
        print('      WARN  %s does not load skin_data.js — add <script src="skin_data.js"></script> after its <style> block, or the skin never reaches the DOM' % SCENE)


def chapters():
    """film.json "chapters" → tools/chapters.py (findings are warnings; the YouTube rules are the gate's call)."""
    cfg = C.get('chapters')
    if not cfg or not have('tools', 'chapters.py'):
        return
    cfg = cfg if isinstance(cfg, dict) else {}
    sb = os.path.join(HERE, C.get('storyboard', 'STORYBOARD.md'))
    if not os.path.exists(sb):
        print('      chapters: no %s — skipped' % os.path.basename(sb)); return
    merge = cfg.get('merge', 'auto')
    merge = (TOTAL < 60.0) if merge == 'auto' else bool(merge)
    cmd = [sys.executable, os.path.join(HERE, 'tools', 'chapters.py'), sb, '--phases', PHASES_JSON, '--out', OUT]
    seams = os.path.join(HERE, cfg.get('seams', 'seams.json'))
    if os.path.exists(seams):
        cmd += ['--seams', seams]
    for key, flag in (('min', '--min'), ('max_title', '--max-title'), ('snap', '--snap')):
        if key in cfg:
            cmd += [flag, str(cfg[key])]
    if merge:
        cmd.append('--merge')
    rc = subprocess.run(cmd, cwd=HERE).returncode
    if rc == 2:
        raise SystemExit('REFUSING: tools/chapters.py could not read the storyboard (usage error above)')
    if rc:
        print('      WARN  chapters: findings above — add/adjust `- chapter:` bullets in STORYBOARD.md%s' % ('' if merge else ', or set "chapters": {"merge": true}'))
    else:
        print('      chapters -> out/chapters.vtt, chapters_youtube.txt, timeline.md%s' % (' (--merge: film under 60 s)' if merge and TOTAL < 60.0 else ''))


# The characters JavaScript's trim() removes, by code point: export_timeline.js trims the status with it, and the build
# must read the same value. (Python's own strip() takes five more characters and leaves the byte order mark.)
JS_TRIM = ''.join(map(chr, (9, 10, 11, 12, 13, 32, 0xA0, 0x1680) + tuple(range(0x2000, 0x200B)) + (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))
DRAFT_MARK = None                                  # plan(): does the scene draw the Draft mark on a picture this build renders


def film_status(cfg):
    """film.json "status" as export_timeline.js hands it to the scene: trimmed and in lower case, so "Approved" and
    "approved" are one value for the scene, for this build and for tools/deliver.py. Absent or empty is "draft"."""
    return str((cfg.get('status') if isinstance(cfg, dict) else None) or 'draft').strip(JS_TRIM).lower()


def draws_draft_mark(cfg=None):
    """v5.3: does the scene draw the Draft mark on a picture rendered now? True when film.json has "labels": {"draft":
    true} and a status other than approved, which is the test the scene template makes on scenes/film_cfg_data.js.
    Without `cfg`, film.json is read as it is at this moment, the way export_timeline.js reads it: an entry of
    "variants" does not change what the scene is given. The build stamps nothing; this is what the take records."""
    if cfg is None:
        try:
            with open(os.path.join(HERE, 'film.json'), encoding='utf-8') as fh:
                cfg = json.load(fh)
        except (OSError, ValueError):
            cfg = {}
    labels = cfg.get('labels') if isinstance(cfg, dict) else None
    return isinstance(labels, dict) and labels.get('draft') is True and film_status(cfg) != 'approved'


def film_cfg_note():
    """v5.3: export_timeline.js writes film.json product_camera, register, labels and status to scenes/film_cfg_data.js
    (window.FILM_CFG). That is how the camera policy reaches an edit in the browser, and how the scene knows to draw the
    Draft mark (labels.draft true while the status is not approved): the build itself stamps nothing on the picture.
    A scene that does not load the file never sees either, so say so. A film with neither key prints nothing."""
    wants = [w for w, on in (('the camera policy', C.get('product_camera') is not None), ('the Draft mark', draws_draft_mark(C))) if on]
    scene_path = os.path.join(HERE, SCENE.split('?')[0])
    if wants and os.path.exists(scene_path) and 'film_cfg_data.js' not in open(scene_path, encoding='utf-8', errors='replace').read():
        print('      WARN  %s does not load film_cfg_data.js — add <script src="film_cfg_data.js"></script> before shots.js, or %s never reach%s the scene'
              % (SCENE.split('?')[0], ' and '.join(wants), 'es' if len(wants) == 1 else ''))


def caption_luma_gaps(cap):
    """v5.3: the phases that draw burned-in captions and have no entry in the luma file (film.json "captions": {"luma"}),
    in film order, each with the times gates/overlay_gate.py --probe looks at for it: {phase: [seconds]}. A phase draws
    them when the film burns its captions (neither film.json "captions": {"burn"} nor the caption config's own "burn" is
    false) and at least one of its captions is not dropped; the probe looks at the middle of each of those. Read from
    out/caption_groups.json as lib/captions.js has just written it. Empty when one of the two files cannot be read."""
    if cap.get('burn') is False:
        return {}
    try:
        with open(os.path.join(OUT, 'caption_groups.json'), encoding='utf-8') as fh:
            doc = json.load(fh)
        with open(os.path.join(HERE, cap['luma']), encoding='utf-8') as fh:
            luma = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not isinstance(doc, dict) or doc.get('burn') is False or not isinstance(luma, dict):
        return {}
    gaps = {}
    for g in doc.get('groups') or []:
        if not isinstance(g, dict) or g.get('fate') == 'drop' or not isinstance(g.get('phase'), str) or isinstance(luma.get(g['phase']), dict):
            continue
        try:
            middle = round((g['in'] + g['out']) / 2, 3)
        except (KeyError, TypeError):
            continue
        gaps.setdefault(g['phase'], []).append(middle)
    return gaps


def caption_probe_asked(keep=None):
    """v5.3: out/caption_probe_<name>.json, the phases a caption probe could not measure: {phase: [the times it looked at]}.
    The probe writes no entry for a phase whose captions the lane does not show at those times (they lie in the credit
    window, a hero line has taken their words, the scene hides the lane). plan() asks for such a phase again only when
    its times have changed, so a film that has one is not probed at every build. Without `keep` the record is read ({}
    when there is none); with it the record is written, or removed when `keep` is empty. A film whose luma file has an
    entry for every phase that draws captions has no such file."""
    path = os.path.join(OUT, 'caption_probe_%s.json' % NAME)
    if keep is None:
        try:
            with open(path, encoding='utf-8') as fh:
                doc = json.load(fh)
        except (OSError, ValueError):
            return {}
        asked = doc.get('no_lane') if isinstance(doc, dict) else None
        return asked if isinstance(asked, dict) else {}
    try:
        if keep:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump({'note': 'Phases for which gates/overlay_gate.py --probe found no caption lane, with the times it looked at (the middle of '
                                   'each caption). build_film.py probes for them again when these times change.', 'no_lane': keep}, fh, indent=1)
        elif os.path.exists(path):
            os.remove(path)
    except OSError as e:                                # a record: without it the next build asks the probe once more
        say('      note: out/%s was not updated (%s)' % (os.path.basename(path), e))
    return keep


def plan():
    global DRAFT_MARK
    print('[0/7] plan: skin, timeline, seams, captions, chapters'); lesson('seams')
    skin()
    if have('export_timeline.js'):
        run(['node', os.path.join(HERE, 'export_timeline.js'), TIMING_DATA, SHOTS_JS], cwd=HERE)
        film_cfg_note()
    DRAFT_MARK = draws_draft_mark()                     # v5.3: read where the scene data was just written; render() puts it in the receipt
    cap = C.get('captions') or {}
    translation = cap.get('translation')
    if translation:
        if cap.get('burn') is not False:
            raise SystemExit('REFUSING: localized captions require captions.burn=false; otherwise English and localized captions overlap')
        if cap.get('overrides'):
            raise SystemExit('REFUSING: captions.translation and captions.overrides are mutually exclusive')
        if not cap.get('ass'):
            raise SystemExit('REFUSING: captions.translation requires captions.ass=true')
        if not have(translation):
            raise SystemExit('REFUSING: captions.translation file is missing: %s' % translation)
        fonts_dir = cap.get('fonts_dir')
        if not fonts_dir or not os.path.isdir(os.path.join(HERE, fonts_dir)):
            raise SystemExit('REFUSING: localized captions require captions.fonts_dir with local licensed font files')
        font_files = [name for name in os.listdir(os.path.join(HERE, fonts_dir)) if name.lower().endswith(('.ttf', '.otf', '.ttc'))]
        if not font_files:
            raise SystemExit('REFUSING: captions.fonts_dir contains no .ttf, .otf or .ttc files')
        for required in (cap.get('config'), os.path.join('scenes', 'lib', 'captions.js'), os.path.join('tools', 'captions_ass.py')):
            if not required or not have(required):
                raise SystemExit('REFUSING: localized captions require %s' % (required or 'captions.config'))
    if cap.get('config') and have(cap['config']) and have('scenes', 'lib', 'captions.js'):
        def captions_cmd(with_luma):
            cmd = ['node', os.path.join(HERE, 'scenes', 'lib', 'captions.js'), TIMING_DATA, os.path.join(HERE, cap['config']),
                   '--out', os.path.join(OUT, 'caption_groups.json'), '--js', os.path.join(HERE, 'scenes', 'captions_data.js')]
            if with_luma and cap.get('luma') and have(cap['luma']):
                cmd += ['--luma', os.path.join(HERE, cap['luma'])]
            return cmd
        run(captions_cmd(True), cwd=HERE)                       # groups first: the probe crops the lane at every group's mid-point
        if cap.get('luma') and have('gates', 'overlay_gate.py') and '--skip-render' not in ARGS:
            # the lane picks dark ink on bright screens: probe the scene once (captions off) for per-phase luma, THEN rebuild the
            # groups with it — probing before caption_groups.json exists finds no groups and never writes the luma file.
            # v5.3: a luma file that is there is probed again when a phase that draws burned-in captions has no entry in it (a
            # phase added since the last probe), so the first build of that phase picks the ink its next build would. A file
            # with an entry for every such phase is left alone, and so is one whose missing phases the probe has already
            # looked at, at the same times, without finding a caption on screen (caption_probe_asked). The probe writes
            # out/caption_luma.json and no other file: a luma file kept anywhere else is the author's own and is read as it is
            first = not have(cap['luma'])
            probed = os.path.normcase(os.path.abspath(os.path.join(HERE, cap['luma']))) == os.path.normcase(os.path.abspath(os.path.join(OUT, 'caption_luma.json')))
            gaps = caption_luma_gaps(cap) if probed and not first else {}
            asked = caption_probe_asked() if gaps else {}
            again = [ph for ph in gaps if asked.get(ph) != gaps[ph]]
            if again:
                say('      caption ink: %s has no entry for the phase%s %s: the lane is probed again before the render'
                    % (cap['luma'], '' if len(again) == 1 else 's', ', '.join(again)))
            if first or again:
                rc = subprocess.run([sys.executable, os.path.join(HERE, 'gates', 'overlay_gate.py'), '--probe', SCENE.split('?')[0]], cwd=HERE).returncode
                if have(cap['luma']):
                    run(captions_cmd(True), cwd=HERE)
                    if rc == 0:                                 # the probe ran to its end: a phase with no entry now is one it could not measure
                        left = caption_probe_asked(keep=caption_luma_gaps(cap))
                        if left:
                            say('      caption ink: no entry for %s after the probe: the lane shows no caption there at the times it looked. '
                                'The probe is asked again when those captions move (out/caption_probe_%s.json)' % (', '.join(left), NAME))
            elif not gaps:
                caption_probe_asked(keep={})                    # every phase is covered: a record of an earlier probe has nothing left to say
    if VARIANT is None:                                 # out/chapters.* are the source film's (the share pack reads them): a variant build leaves them as they are
        chapters()


def ingest_records():
    """Does the project hold a record that tools/ingest.py wrote beside a working copy (<copy>.ingest.json)? Looked for
    beside the sources clips.json and film.json name, in the project folder and under footage/. The copy of a clip in a
    raw/ folder goes to the work/ folder beside it, so that folder is read too: a clip that still names the raw file is
    then checked and named. A project that never ran the ingest tool has none, and its clips are not checked before
    the render (as on 5.2.6)."""
    folders = {HERE, os.path.join(HERE, 'footage')}
    try:
        clips = json.load(open(os.path.join(HERE, 'clips.json'), encoding='utf-8'))
    except (OSError, ValueError):
        clips = []
    for src in [C.get('recording')] + [c.get('file') for c in (clips if isinstance(clips, list) else []) if isinstance(c, dict)]:
        if isinstance(src, str) and src:
            folder = os.path.dirname(src if os.path.isabs(src) else os.path.join(HERE, src))
            folders.add(folder)
            if os.path.basename(folder).lower() == 'raw':
                folders.add(os.path.join(os.path.dirname(folder), 'work'))
    for top in sorted(folders):
        if not os.path.isdir(top):
            continue
        # footage/ is read with its sub-folders (footage/work, footage/<shoot>/work); every other folder as it is
        walk = os.walk(top) if os.path.basename(top) == 'footage' else [(top, [], os.listdir(top))]
        for _, _, names in walk:
            if any(n.endswith('.ingest.json') for n in names):
                return True
    return False


def preflight():
    print('[0/7] preflight: doctor, disk, footage, lint, camera ladder, cues, storyboard, wording, canary'); lesson('lock')
    if have('tools', 'doctor.py'):
        r = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'doctor.py'), '--project', HERE, '--fast', '--json'], capture_output=True, text=True)
        try:
            ok = json.loads(r.stdout or '{}').get('ok')
        except ValueError:
            ok = False
        if not ok:
            # v5.3: the rows that failed are printed. A cause that is gone a moment later (a browser that did not start
            # inside the doctor's time on a busy machine) leaves no trace in a doctor that is run by hand afterwards
            try:
                rows = [c for c in json.loads(r.stdout or '{}').get('checks') or [] if c.get('level') == 'fail']
            except ValueError:
                rows = []
            for c in rows:
                say('      FAIL  %-16s %s' % (c.get('name'), c.get('detail')))
                if c.get('hint'):
                    say('            -> %s' % c['hint'])
            if not rows:
                say('      ' + (r.stdout or r.stderr or 'the doctor printed nothing').strip()[-400:])
            late = any('timeout' in str(c.get('detail')) for c in rows)
            raise SystemExit('REFUSING: environment not ready: %s (python tools/doctor.py --fast runs the same checks again%s)' % (
                'the doctor rows above failed' if rows else 'the doctor gave no rows, and what it printed last is above',
                '; a row that says timeout is a program that did not start in time: close other heavy programs and start the build again' if late else ''))
    if have('tools', 'clean.py'):                       # v5.3: the disk this build writes, against what is free. A warning: the build carries on
        try:
            import clean as CL
            E = CL.estimate(HERE)
            if E.get('estimated') and E['level'] != 'ok':
                print('      WARN  disk: %s' % E['summary'])
                for x in E.get('lean') or []:
                    print('            to make room: ' + x)
        except Exception as e:
            print('      note: disk budget not estimated (%s)' % type(e).__name__)
    if have('tools', 'ingest.py') and ingest_records():  # v5.3: only a project that holds ingest records is checked
        rc = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'ingest.py'), 'check', '--project', HERE], cwd=HERE).returncode
        if rc == 1:
            raise SystemExit('REFUSING: python tools/ingest.py check lists clips that extraction would get wrong (above). Make the working copy '
                             'it names, or correct clips.json, then extract again.')
        if rc:
            raise SystemExit('REFUSING: python tools/ingest.py check did not run (exit %d), and this project holds ingest records. Run it by hand to see why.' % rc)
    if have('gates', 'lint_scene.py'):
        lint = [sys.executable, os.path.join(HERE, 'gates', 'lint_scene.py'), SCENE.split('?')[0], '--project', HERE]
        if C.get('lint') == 'strict':
            lint.append('--strict')
        if subprocess.run(lint, cwd=HERE).returncode != 0:
            raise SystemExit('REFUSING: fix lint errors before rendering (python gates/lint_scene.py %s --project .)' % SCENE)
    if have('scenes', 'lib', 'camera.js') and have('broll', 'clips.js'):
        r = subprocess.run(['node', os.path.join(HERE, 'scenes', 'lib', 'camera.js'), '--curves', TIMING_DATA, SHOTS_JS,
                            os.path.join(HERE, 'broll', 'clips.js'), '--out', OUT], cwd=HERE)
        if r.returncode and not C.get('camera_lint_soft'):
            raise SystemExit('REFUSING: camera lint FAIL or zoom budget exceeded (out/camera_report.json; "camera_lint_soft": true renders anyway).')
    if (C.get('product_camera') is not None or VARIANT is not None) and have('check_cues.js') and os.path.exists(TIMING_DATA):
        # v5.3: a highlight, a scroll stop or a cut keyed to a word that is not spoken falls back to the start of its phase in
        # silence. Run for a film that names a camera policy and for a second-language build; other films build as on 5.2.6.
        files = [f for f in (SHOTS_JS, os.path.join(HERE, SCENE.split('?')[0]), os.path.join(HERE, 'seams.json')) if os.path.exists(f)]
        rc = subprocess.run(['node', os.path.join(HERE, 'check_cues.js'), TIMING_DATA] + files + ['--film', os.path.join(HERE, 'film.json')],
                            cwd=HERE).returncode if files else 0
        if rc:
            raise SystemExit('REFUSING: a word cue does not resolve to a spoken word (listed above; node check_cues.js %s scenes/shots.js %s). '
                             'Correct the cue word or its occurrence, or the line.' % (os.path.relpath(TIMING_DATA, HERE).replace('\\', '/'), SCENE.split('?')[0]))
    sb = os.path.join(HERE, C.get('storyboard', 'STORYBOARD.md'))
    if VARIANT is None and os.path.exists(sb) and have('tools', 'storyboard.py'):      # the plan is the source film's: it is checked when that film is built
        rc = subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'storyboard.py'), 'check', sb, '--build']
                            + (['--autonomous'] if '--autonomous' in ARGS else []), cwd=HERE).returncode
        if rc:
            raise SystemExit('REFUSING: STORYBOARD.md check failed (see above). Fix the plan, or pass --autonomous for a drive-it run.')
    if VARIANT is None and have('tools', 'wording_sheet.py') and '--skip-wording' not in ARGS:
        # v5.3: what QA would fail after the render is found before it. A project with none of the v5.3 claims keys exits 0
        if subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'wording_sheet.py'), HERE], cwd=HERE).returncode == 1:
            raise SystemExit('REFUSING: the wording sheet lists findings QA would fail after the render (out/wording_sheet.md). '
                             'Fix the wording or claims.json, or pass --skip-wording for a draft render.')
    if C.get('canary', True) and '--skip-canary' not in ARGS and have('gates', 'canary.py'):
        rc = subprocess.run([sys.executable, os.path.join(HERE, 'gates', 'canary.py'), SCENE.split('?')[0], '--dur', '%.3f' % (TOTAL + TAIL),
                             '--workers', str(C.get('workers', 3)), '--fps', str(FPS)], cwd=HERE).returncode
        if rc == 3:
            # v5.3: gates/canary.py runs a probe that crashed once more (its browser went away, for example) and ends with 3 when
            # it crashed again. It has printed the error itself. That is not a seam, so it is not reported as one. A canary from
            # before 5.3 never ends with 3, and every other code is read as it always was
            raise SystemExit('REFUSING: the determinism canary could not run: a probe crashed twice (see the lines above). No seam was found; start the build again.')
        if rc:
            raise SystemExit('REFUSING: the determinism canary found a seam (out/canary/); render with --skip-canary only if you accept it')


# ---------------------------------------------------------------- 1. picture
def head_fade_check():
    """Frame 0 must sit on the skin's plate (var(--black) in the scene): a light skin opens from its paper, never from a dark flash."""
    plate = (SKIN_INFO or {}).get('head_fade') or '#05161C'
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', SEG, '-frames:v', '1', '-vf', 'scale=32:18,format=gray', '-f', 'rawvideo', '-'],
                       capture_output=True)
    if not r.stdout:
        return None
    luma, want = sum(r.stdout) / float(len(r.stdout)), hex_luma_y(plate)
    ok = abs(luma - want) < 40
    print('      head fade: frame 0 luma %.0f vs plate %s (Y %.0f) — %s' % (luma, plate, want, 'OK' if ok else
          'MISMATCH: does the scene load skin_data.js and does #black read var(--black)?'))
    return ok


def render():
    print('[1/7] render picture (%.2f s)' % (TOTAL + TAIL)); lesson('build')
    scene = SCENE
    if (C.get('captions') or {}).get('burn') is False:
        scene += ('&' if '?' in scene else '?') + 'nocap'
    poster = C.get('open') == 'poster'                 # v5.3: only an explicit "open": "poster" - the film opens on a settled frame, with no head fade
    if poster:
        scene += ('&' if '?' in scene else '?') + 'open=poster'
    # v5.3: --hashes writes the md5 of every captured frame beside the picture (about 35 bytes a frame, no frame changes): the
    # exact guard of a review patch compares them (tools/span.py). A renderer from before 5.3 ignores the two arguments.
    run_receipt(['node', os.path.join(HERE, 'render_frames.js'), scene, SEG, '%.3f' % (TOTAL + TAIL), str(FPS), '96', str(C.get('workers', 3)),
                 '--hashes', os.path.join(OUT, 'seg_%s.frames.json' % NAME)], cwd=HERE)
    # v5.3: the receipt says whether the scene drew the Draft mark on this picture (the build stamps nothing). The take
    # keeps it, and tools/deliver.py does not move a film whose picture has the mark, whatever film.json says by then.
    RECEIPT['draft_mark'] = DRAFT_MARK if DRAFT_MARK is not None else draws_draft_mark()
    if have('tools', 'takes.py'):
        # the receipt goes on disk beside the picture the moment the render ends (out/seg_<name>.render.json): a build that
        # stops later, in the mix for example, still leaves on record whether this picture carries the mark, and the
        # build that finishes the film with --skip-render reads it
        try:
            import takes as TK
            if hasattr(TK, 'render_receipt'):
                TK.render_receipt(HERE, os.path.relpath(SEG, HERE).replace('\\', '/'), RECEIPT['draft_mark'])
        except Exception as e:                          # a record: it never stops a build whose picture is rendered
            print('      note: the render receipt was not written (%s), so a later build with --skip-render cannot tell '
                  'whether this picture carries the Draft mark' % e)
    if RECEIPT['draft_mark']:
        print('      Draft mark: the scene draws it on this picture (film.json "labels": {"draft": true}, status not approved). '
              'The take records it; once the film is approved, render it again before it is delivered.')
    if not poster:
        head_fade_check()


# ---------------------------------------------------------------- 2. audio
def bed_plan():
    """Bed in-point and fade-out end from out/beats_<name>.json (film.json: beats, bed_offset 'auto'|s, bed_anchor, bed_end)."""
    off = 0.0 if C.get('bed_offset') == 'auto' else float(C.get('bed_offset') or 0.0)
    fade_end = TOTAL + TAIL
    bp = os.path.join(HERE, C['beats']) if C.get('beats') else None
    if not (BG and bp and os.path.exists(bp)):
        return off, fade_end
    G = json.load(open(bp, encoding='utf-8'))
    ph = json.load(open(PHASES_JSON, encoding='utf-8')); wd = json.load(open(WORDS_JSON, encoding='utf-8'))
    P = {p['name']: p['start'] for p in ph['phases']}

    def norm(s):
        """A word as the film kit compares it (lib/timeline.js): the letters, marks and digits of any script, lower case.
        For a word of ASCII letters and digits this is the 5.2.6 rule; a word in another script no longer compares as empty."""
        import unicodedata
        keep = lambda t: ''.join(c for c in t if unicodedata.category(c)[0] in 'LMN')
        return keep(unicodedata.normalize('NFKC', keep(str(s))).lower())
    if C.get('bed_offset') == 'auto':
        pname, word = (list(C.get('bed_anchor') or [ph['phases'][0]['name'], None]) + [None])[:2]
        anchor = P[pname] + next((w['t'] for w in wd.get(pname, []) if word is None or norm(w['w']) == norm(word)), 0.0)
        plan_ = BG.bed_in_point(G, anchor, 1.5, TOTAL + TAIL)
        off = plan_['offset']
        print('      bed in-point %.2f s -> downbeat on %.2f s (%s)' % (off, anchor, plan_['reason']))
    if C.get('bed_end', 'tail') == 'phrase':
        last = max(p['start'] + max([w['t'] for w in wd.get(p['name'], [])] or [p['dur']]) for p in ph['phases'])
        be = BG.bed_end(G, last, off)
        fade_end = min(TOTAL + TAIL, be['fade_end'])
        print('      bed fade completes at %.2f s (%s)' % (fade_end, be['reason']))
    return off, fade_end


def sfx_auto():
    """film.json "sfx": {"auto": true}: synthesize the set once (audio/sfx/), place cues from out/timeline.json (seams + block sync
    points) and sync.json (hand-authored flash/stamp/climax; "force": true skips the word guard for that point), render the stem."""
    global SFX, SFX_DB
    if not (isinstance(SFX_CFG, dict) and SFX_CFG.get('auto')):
        return None
    if not (have('audio', 'sfx_place.py') and have('audio', 'sfx_synth.py')):
        raise SystemExit('REFUSING: "sfx": {"auto": true} needs audio/sfx_place.py and audio/sfx_synth.py')
    import sfx_place as SP
    sfx_dir = os.path.join(HERE, SFX_CFG.get('dir', 'audio/sfx'))
    tl = os.path.join(OUT, 'timeline.json'); sync = os.path.join(HERE, SFX_CFG.get('sync', 'sync.json'))
    beats = os.path.join(HERE, C['beats']) if C.get('beats') and have(C['beats']) else None
    plan_ = SP.plan_from_files(timeline=tl if os.path.exists(tl) else None, sync=sync if os.path.exists(sync) else None, beats=beats,
                               words=WORDS_JSON if os.path.exists(WORDS_JSON) else None, phases=PHASES_JSON, vo=VO if os.path.exists(VO) else None,
                               total=TOTAL + TAIL, sfx_dir=sfx_dir, sfx_db=float(SFX_CFG.get('db', SP.SFX_BUS_DB)),
                               guard=float(SFX_CFG.get('guard', SP.GUARD_S)), nudge=float(SFX_CFG.get('nudge', SP.NUDGE_S)))
    stem = os.path.join(OUT, 'sfx_%s.wav' % NAME)
    SP.render(plan_, sfx_dir, stem)
    plan_['stem'] = os.path.relpath(stem, HERE).replace('\\', '/'); plan_['sfx_dir'] = os.path.relpath(sfx_dir, HERE).replace('\\', '/')
    json.dump(plan_, open(os.path.join(OUT, 'cues_%s.json' % NAME), 'w', encoding='utf-8'), indent=1)
    forced = [c for c in plan_['cues'] if c.get('forced')]
    print('      sfx: %d cues placed (%d dropped by the word guard, %d demoted, %d forced), %d words guarded -> out/sfx_%s.wav' % (
        len(plan_['cues']), len(plan_['dropped']), len(plan_['demoted']), len(forced), plan_['words_guarded'], NAME))
    for d in plan_['dropped']:
        print('        dropped %s: %s' % (d['id'], d['reason']))
    SFX, SFX_DB = stem, 0.0                           # the bus gain is already in the stem
    return plan_


def bed_env():
    """film.json "bed_env": the bed breathes −3 dB into every cut and swells under the riser — keyframes limited to ±6 dB/s,
    rendered by audio/envelope.py as a float32 gain WAV that multiplies the carved bed."""
    global BED_ENV
    cfg = C.get('bed_env')
    if not cfg or not BED:
        return None
    if not have('audio', 'envelope.py'):
        raise SystemExit('REFUSING: "bed_env" needs audio/envelope.py')
    import envelope as EV
    cfg = cfg if isinstance(cfg, dict) else {}
    T = TOTAL + TAIL
    lists, note = [], []
    depth = cfg.get('breathe', -3.0)
    tl = os.path.join(OUT, 'timeline.json')
    if depth is not None and os.path.exists(tl):
        cuts = [t for t in EV.seam_times_from(tl) if 0.0 < t < T]
        if cuts:
            lists.append(EV.breathe(cuts, float(depth))); note.append('breathe %.1f dB at %d cuts' % (float(depth), len(cuts)))
    sw = cfg.get('swell')
    if sw == 'climax':
        sw = None
        sync = os.path.join(HERE, SFX_CFG.get('sync', 'sync.json') if isinstance(SFX_CFG, dict) else 'sync.json')
        if os.path.exists(sync):
            pts = json.load(open(sync, encoding='utf-8'))
            pts = pts.get('points', pts if isinstance(pts, list) else [])
            cl = [float(p['t']) for p in pts if 't' in p and (str(p.get('kind', '')).lower() == 'climax' or str(p.get('id', '')).endswith(':climax'))]
            if cl:
                sw = max(cl)
    if isinstance(sw, (int, float)) and 0.0 < float(sw) <= T:
        lists.append(EV.swell(float(sw), float(cfg.get('swell_dur', EV.SWELL['dur'])))); note.append('swell to %.2f s' % float(sw))
    if not lists:
        print('      bed envelope: nothing to automate (no cuts in out/timeline.json, no climax point)'); return None
    keys = EV.merge(*lists) if len(lists) > 1 else lists[0]
    rep = EV.resolve(keys, T, float(cfg.get('max_slope', EV.MAX_SLOPE_DB_S)))
    wav = os.path.join(OUT, 'bedenv_%s.wav' % NAME)
    EV.to_wav(rep['keyframes'], T, wav)
    json.dump(dict(rep, wav=os.path.relpath(wav, HERE).replace('\\', '/')), open(os.path.join(OUT, 'env_%s.json' % NAME), 'w', encoding='utf-8'), indent=1)
    for w in rep['warnings']:
        print('      WARN  envelope: ' + w)
    print('      bed envelope: %s; %d keyframes, %.1f .. %.1f dB -> out/bedenv_%s.wav' % ('; '.join(note), len(rep['keyframes']), rep['min_db'], rep['max_db'], NAME))
    BED_ENV = wav
    return rep


def fx_frag(bus, inp, out):
    """(preset, fragment) for a bus declared in film.json "fx" {"buses": {bus: {preset, chain}}}; None when the bus has no chain."""
    if not (FXC and isinstance(FX, dict) and bus in FX):
        return None
    preset, chain = FXC.resolve_chain({'buses': FX}, bus, None)
    if not chain:
        return None
    return preset, FXC.chain_fragment(chain, bus, inp, out)


def mixdown(dest, pre_db=0.0, limit_db=None):
    """Narration at unity (pan upmix: mono -> stereo without the 3 dB aformat loses), the bed ducked under speech —
    band-limited (carve) when audio/carve_bed.py is present, full-band sidechain otherwise — and optional SFX.
    Declared bus chains ("fx") splice in per bus; the bed gain curve ("bed_env") multiplies the carved bed.
    pre_db lifts the whole mix; limit_db caps sample peaks so the master can stay LINEAR. Stems on the RAW pass."""
    T = TOTAL + TAIL
    stems = dest == RAW and CB is not None
    upmix = CB.VO_UPMIX if CB else 'aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo'
    stereo_fmt = CB.STEREO_FMT if CB else 'aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo'
    vchain = (VP.preset_chain(C['voice_preset'], C.get('voice_evenness'), C.get('voice_deess', False), C.get('voice_jobs', [])) + ',') if (VP and C.get('voice_preset')) else ''
    ins = ['-i', VO]
    split = 'apad=whole_dur=%.3f,asplit=%d[v][vsc]%s' % (T, 3 if stems else 2, '[vst]' if stems else '')
    vfx = fx_frag('voice', 'v0', 'v1')
    if vfx:                                           # voice preset first, then the declared chain, then the split;
        # the voice STEM is tapped before the chain so the audio gates (mono upmix, level match) still see the raw upmix
        fc = ['[0:a]%s%s,apad=whole_dur=%.3f,asplit=%d[v0]%s' % (vchain, upmix, T, 2 if stems else 1, '[vst]' if stems else ''), vfx[1],
              '[v1]asplit=2[v][vsc]']
    else:
        fc = ['[0:a]%s%s,%s' % (vchain, upmix, split)]
    mixes = ['[v]']; n_in = 1
    if BED:
        off, fade_end = bed_plan()
        fi, fo = (BG.clamp_fades(float(C.get('bed_fade_in', 1.5)), float(C.get('bed_fade_out', 3.0)), fade_end) if BG
                  else (float(C.get('bed_fade_in', 1.5)), float(C.get('bed_fade_out', 3.0))))
        ins += ['-ss', '%.3f' % off, '-stream_loop', '-1', '-i', BED]
        fc.append('[%d:a]%s,atrim=0:%.3f,asetpts=N/SR/TB,volume=%.1fdB,afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f[bed]'
                  % (n_in, stereo_fmt, T, BED_DB, fi, max(0.0, fade_end - fo), fo))
        n_in += 1
        bed_lbl = 'bed'
        bfx = fx_frag('bed', 'bed', 'bedf')
        if bfx:                                       # the bed chain runs before the carve: its static dip is the bias the carve works under
            fc.append(bfx[1]); bed_lbl = 'bedf'
        if CB:
            mode = {True: 'dynamic', False: 'full'}.get(C.get('carve', True), C.get('carve'))
            gain_label = None
            if mode == 'envelope':
                env = CB.envelope_for_film(PHASES_JSON, WORDS_JSON, os.path.join(OUT, 'duck_%s.wav' % NAME), T, float(C.get('duck_db', -10.0)))
                ins += ['-i', env['wav']]; gain_label = '%d:a' % n_in; n_in += 1
            # the carve ranks the bed's own bands against the voice at the mix gain (a pink reference stands in when no bed is given)
            fc.append(CB.carve_fragment(VO, bed_lbl, 'vsc', 'bedc', mode=mode, gain_label=gain_label,
                                        json_out=os.path.join(OUT, 'carve_%s.json' % NAME), verbose=stems,
                                        bed_path=BED, bed_gain_db=BED_DB, **C.get('carve_opts', {})))
            carved = 'bedc'
            if BED_ENV:                               # the gain curve (mono float32) rides both channels of the carved bed
                ins += ['-i', BED_ENV]
                fc.append('[%d:a]aformat=sample_fmts=fltp:sample_rates=48000,pan=stereo|c0=c0|c1=c0,apad=whole_dur=%.3f,atrim=0:%.3f[env]' % (n_in, T, T)); n_in += 1
                fc.append('[bedc][env]amultiply[bede]'); carved = 'bede'
            fc.append('[%s]asplit=2[b][bst]' % carved if stems else '[%s]anull[b]' % carved)
        else:
            # both legs re-framed to the same sample count first (carve_bed.SC_ALIGN): ffmpeg 8.1.1 can spin forever on a
            # sidechaincompress whose legs arrive in different frame sizes (0/12 hangs aligned vs 5/12 unaligned)
            sc_align = CB.SC_ALIGN if CB else 'asetnsamples=n=1024:p=0'
            fc.append('[%s]%s[bda]' % (bed_lbl, sc_align)); fc.append('[vsc]%s[vsca]' % sc_align)
            fc.append('[bda][vsca]sidechaincompress=threshold=0.04:ratio=4:attack=20:release=500[b]')
        mixes.append('[b]')
    else:
        fc.append('[vsc]anullsink')
    if SFX:
        ins += ['-i', SFX]
        fmt = stereo_fmt if isinstance(SFX_CFG, dict) else upmix          # the synthesized stem is already stereo; a hand-made mono file is pan-upmixed
        kfx = fx_frag('sfx', 'k0', 'k')
        if kfx:
            fc.append('[%d:a]%s,volume=%.1fdB[k0]' % (n_in, fmt, SFX_DB)); fc.append(kfx[1])
        else:
            fc.append('[%d:a]%s,volume=%.1fdB[k]' % (n_in, fmt, SFX_DB))
        n_in += 1
        mixes.append('[k]')
    chain = ';'.join(fc) + ';' + ''.join(mixes) + 'amix=inputs=%d:duration=first:normalize=0:dropout_transition=0[m];[m]volume=%.2fdB' % (len(mixes), pre_db)
    if limit_db is not None:
        # the limiter's 5 ms attack is a look-ahead buffer: it delays the whole mix by 239 samples (measured by audio/cues_check.py on
        # the finished sample: every SFX read +4.98 ms late, peak 0.96). Trim that latency off the front so the clock stays the clock.
        chain += ',alimiter=limit=%.5f:attack=5:release=80:level=false,atrim=start=%.6f,asetpts=PTS-STARTPTS' % (10 ** (limit_db / 20.0), LIMITER_LATENCY_S)
    chain += ',atrim=0:%.3f,asetpts=N/SR/TB[out]' % T
    outs = ['-map', '[out]', '-c:a', 'pcm_s24le', '-ar', '48000', dest]
    if stems:
        outs += ['-map', '[vst]', '-c:a', 'pcm_s24le', STEM_VO] + (['-map', '[bst]', '-c:a', 'pcm_s24le', STEM_BED] if BED else [])
    if stems and FX:
        json.dump({'buses': {b: fx_frag(b, 'in', 'out')[0] for b in ('voice', 'bed', 'sfx') if fx_frag(b, 'in', 'out')}, 'filter_complex': chain},
                  open(os.path.join(OUT, 'fx_%s.json' % NAME), 'w', encoding='utf-8'), indent=1)
    run(['ffmpeg', '-nostdin', '-v', 'error', '-y'] + ins + ['-filter_complex', chain] + outs)


def measure(p):
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', p, '-af', 'loudnorm=I=%.1f:TP=%.1f:LRA=%.1f:print_format=json'
                        % (LUFS_I, LUFS_TP, LUFS_LRA), '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)
    if not m:
        raise SystemExit('loudnorm measurement failed:\n' + r.stderr[-1200:])
    return json.loads(m[-1])


def mix():
    # Two stages: a linear master only survives if the mix arrives near the target with headroom, so lift the
    # raw mix to just above target and sample-peak-limit it below the true-peak ceiling first.
    sfx_auto(); bed_env()
    buses = [b for b in ('voice', 'bed', 'sfx') if fx_frag(b, 'in', 'out')]
    print('[2/7] mix narration%s%s%s%s' % (' + carved bed' if BED else '', ' + bed envelope' if BED_ENV else '',
                                            (' + sfx (%s)' % ('synthesized' if isinstance(SFX_CFG, dict) else 'stem')) if SFX else '',
                                            (' · fx chains: ' + ', '.join('%s=%s' % (b, fx_frag(b, 'in', 'out')[0]) for b in buses)) if buses else ''))
    mixdown(RAW)
    raw_i = float(measure(RAW)['input_i'])
    pre, ceil = (LUFS_I + 0.45) - raw_i, LUFS_TP - 0.8
    print('      raw %.2f LUFS -> pre-gain %+.2f dB, limiter %.2f dBFS' % (raw_i, pre, ceil))
    mixdown(MIX, pre_db=pre, limit_db=ceil)


def master():
    print('[3/7] master (two-pass linear loudnorm)')
    st = measure(MIX)
    af = ('loudnorm=I=%.1f:TP=%.1f:LRA=%.1f:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:'
          'linear=true:print_format=json' % (LUFS_I, LUFS_TP, LUFS_LRA, st['input_i'], st['input_tp'], st['input_lra'],
                                             st['input_thresh'], st['target_offset']))
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-y', '-i', MIX, '-af', af, '-ar', '48000', '-c:a', 'pcm_s24le', MASTER],
                       capture_output=True, text=True)
    rep = json.loads(re.findall(r'\{[^{}]*"normalization_type"[\s\S]*?\}', r.stderr)[-1])
    print('      %s  out I %s  TP %s' % (rep['normalization_type'], rep['output_i'], rep['output_tp']))
    if rep['normalization_type'].lower() != 'linear':
        raise SystemExit('REFUSING: loudnorm fell back to %s. Lower the bed or raise TP headroom.' % rep['normalization_type'])
    master_record()


def master_inputs():
    """What the mixed master is made from, as far as film.json names it: the narration track and its clock, the bed, the
    beat grid and the effects (a hand-made stem, or the sync file of the synthesized set). The list of tools/span.py audio_inputs()."""
    rels = ['vo_%s.mp3' % NAME, 'vo/%s_phases.json' % NAME, 'vo/%s_words.json' % NAME]
    rels += [C[k] for k in ('bed', 'beats') if isinstance(C.get(k), str) and C[k]]
    if isinstance(SFX_CFG, str) and SFX_CFG:
        rels.append(SFX_CFG)
    elif isinstance(SFX_CFG, dict) and SFX_CFG.get('auto'):
        rels.append(SFX_CFG.get('sync', 'sync.json'))
    return rels


def master_record():
    """v5.3: out/master_<name>.json, {"inputs": {path: sha256}} of what this master was made from. tools/span.py tells a
    stale master by content from it; without the record it can only compare file times. An extra file: nothing else reads it."""
    import hashlib

    def sha(p):
        h = hashlib.sha256()
        with open(p, 'rb') as fh:
            for block in iter(lambda: fh.read(1 << 20), b''):
                h.update(block)
        return h.hexdigest()
    try:
        with open(os.path.splitext(MASTER)[0] + '.json', 'w', encoding='utf-8', newline='\n') as fh:
            json.dump({'inputs': {r: sha(os.path.join(HERE, r)) for r in master_inputs() if os.path.isfile(os.path.join(HERE, r))}}, fh, indent=1, sort_keys=True)
    except OSError as e:
        print('      note: out/%s was not written (%s)' % (os.path.basename(os.path.splitext(MASTER)[0] + '.json'), e))


def tool_versions():
    def ver(cmd, rx):
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout
            m = re.search(rx, out); return m.group(1) if m else '?'
        except Exception:
            return '?'
    return ver(['ffmpeg', '-version'], r'ffmpeg version (\S+)'), ver(['node', '--version'], r'v?(\S+)')


def video_frames(path):
    result = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames',
                             '-show_entries', 'stream=nb_read_frames', '-of', 'json', path],
                            check=True, capture_output=True, text=True)
    frames = int(json.loads(result.stdout)['streams'][0]['nb_read_frames'])
    if frames <= 0:
        raise ValueError('Video has no decoded frames: ' + path)
    return frames


def mux():
    print('[4/7] mux')
    ffv, nodev = tool_versions()
    provenance = 'ffmpeg %s · node %s · %d fps' % (ffv, nodev, FPS)
    if C.get('creator_credit', True) is not False:
        provenance = 'FDE Demo Builder 5 · ' + provenance
    expected_frames = video_frames(SEG)
    # AAC packet rounding with -shortest can discard the last video frame.
    run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', SEG, '-i', MASTER, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy',
         '-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-ac', '2', '-t', '%.6f' % (TOTAL + TAIL),
         '-metadata', 'comment=' + provenance,
         '-movflags', '+faststart', PRE])
    if video_frames(PRE) != expected_frames:
        raise SystemExit('REFUSING: mux changed the rendered video frame count.')


# ---------------------------------------------------------------- 5. captions
def captions():
    print('[5/7] captions')
    gp = os.path.join(OUT, 'caption_groups.json')
    cap = C.get('captions') or {}
    if os.path.exists(gp) and cap.get('ass') and have('tools', 'captions_ass.py'):
        # one call writes .ass (per-word \k timing) + .srt + .vtt from the groups the lane burns in — the sidecars cannot disagree
        ass = os.path.splitext(FILM)[0] + '.ass'
        cmd = [sys.executable, os.path.join(HERE, 'tools', 'captions_ass.py'), gp, '--out', ass, '--srt', SRT]
        if cap.get('vtt'):
            cmd += ['--vtt', os.path.splitext(FILM)[0] + '.vtt']
        ov = cap.get('overrides')
        translation = cap.get('translation')
        if ov and have(ov):
            cmd += ['--overrides', os.path.join(HERE, ov)]
        if translation:
            cmd += ['--translations', os.path.join(HERE, translation)]
        rc = subprocess.run(cmd, cwd=HERE).returncode
        if rc == 2:
            raise SystemExit('REFUSING: tools/captions_ass.py could not read out/caption_groups.json')
        if rc and translation:
            raise SystemExit('REFUSING: localized caption validation failed; no localized master was exported')
        if rc:
            print('      WARN  captions_ass findings above — the sidecars were still written')
        if translation and (not os.path.exists(ass) or not os.path.exists(SRT)):
            raise SystemExit('REFUSING: localized caption sidecars were not written')
        return
    if os.path.exists(gp) and have('tools', 'captions_srt.py'):
        cmd = [sys.executable, os.path.join(HERE, 'tools', 'captions_srt.py'), gp, SRT]
        if cap.get('vtt'):
            cmd += ['--vtt', os.path.splitext(FILM)[0] + '.vtt']
        run(cmd)
        return
    if VARIANT_SCRIPT:                                  # a second-language build: its lines are in the variant's script file
        import importlib.util
        _spec = importlib.util.spec_from_file_location('vo_script', VARIANT_SCRIPT)
        vo_script = importlib.util.module_from_spec(_spec)
        _spec.loader.exec_module(vo_script)
    else:
        sys.path.insert(0, HERE)
        import vo_script
    txt = {p['name']: ' '.join(p['text'].split()) for p in vo_script.SCENES[NAME]['phases']}
    ph = json.load(open(PHASES_JSON))['phases']
    ts = lambda x: '%02d:%02d:%02d,%03d' % (int(x // 3600), int(x % 3600 // 60), int(x % 60), round((x - int(x)) * 1000) % 1000)
    out = []
    for i, p in enumerate(ph):
        end = min(p['start'] + p['dur'] + 0.35, ph[i + 1]['start'] if i + 1 < len(ph) else TOTAL + TAIL)
        out.append('%d\n%s --> %s\n%s\n' % (i + 1, ts(p['start']), ts(end), txt.get(p['name'], '')))
    open(SRT, 'w', encoding='utf-8').write('\n'.join(out))


# ---------------------------------------------------------------- 6. credit (mandatory)
def credit():
    if C.get('creator_credit', True) is False:
        os.replace(PRE, FILM)
        return
    print('[6/7] credit (mandatory)')
    sys.path.insert(0, HERE)
    import credit as CR
    CR.stamp(PRE, FILM)
    if video_frames(FILM) != video_frames(SEG):
        raise SystemExit('REFUSING: credit stamping changed the rendered video frame count.')
    if not CR.check(FILM):
        raise SystemExit('REFUSING: the FDE Demo Builder credit is not legible on the end screen.')
    os.remove(PRE)


# ---------------------------------------------------------------- 7. after the film
def after():
    print('[7/7] ledger, exports, storyboard truth pass'); lesson('export')
    lp = os.path.join(HERE, C.get('ledger', 'media.jsonl'))
    if os.path.exists(lp) and have('tools', 'ledger.py'):
        import ledger as LG
        L = LG.Ledger(HERE, C.get('ledger', 'media.jsonl'))
        film_rel = os.path.relpath(FILM, HERE).replace('\\', '/')
        for rel in filter(None, [C.get('bed'), SFX_CFG if isinstance(SFX_CFG, str) else None, 'vo_%s.mp3' % NAME]):
            if os.path.exists(os.path.join(HERE, rel)):
                rel = rel.replace('\\', '/')
                if rel not in L.current():                 # a registered asset keeps its licence; add() would reset it to UNKNOWN
                    L.add(rel)
                L.mark_used(rel, film_rel)
        # v5.3: third-party footage starts with no licence on record, so it counts with the assets whose licence is unknown
        print('      ledger: %d assets, %d licence UNKNOWN' % (len(L.current()), len(L.unknown()) + (len(L.unlicensed_footage()) if hasattr(L, 'unlicensed_footage') else 0)))
    if VARIANT is None and have('audio', 'sound_sheet.py'):  # v5.3: the sound on one sheet, before the exports: the delivery notes quote it
        try:
            import sound_sheet as SS
            S, _paths = SS.write(HERE)
            print('      sound sheet -> out/sound_sheet.txt (%d sentences, %d pauses, %d effects, %d findings; measured, not heard)'
                  % (len(S['narration']['sentences']), len(S['pauses']), len(S['effects']), len(S['findings'])))
            for f in S['findings']:
                print('        ' + f)
        except Exception as e:                              # a report: it never stops a build
            print('      sound sheet not written: %s' % e)
    if C.get('exports') and have('tools', 'export.py'):
        import export as EX
        EX.Exporter(HERE).run(list(C['exports']))
    sb = os.path.join(HERE, C.get('storyboard', 'STORYBOARD.md'))
    if VARIANT is None and os.path.exists(sb) and have('tools', 'storyboard.py'):     # the truth pass compares the plan with the source film
        subprocess.run([sys.executable, os.path.join(HERE, 'tools', 'storyboard.py'), 'sheet', sb, '--truth', '--film', FILM], cwd=HERE)
        print('      storyboard truth pass -> out/storyboard.html')
    take_ledger()


def take_ledger():
    """v5.1: one record per build in out/takes.jsonl (tools/takes.py) and the take retained under .history/takes/<n>/ until the
    review is locked. The cost of a retake is the wall time; the scene hash says whether the picture changed.
    v5.3: the record also says which picture the film was made from and whether that picture carries the Draft mark."""
    if not have('tools', 'takes.py'):
        return
    import takes as TK
    import time
    wall = (time.time() - T_START) if T_START else float(RECEIPT.get('wall_s') or 0)
    colour = RECEIPT.get('colour')                  # what the renderer reported: {policy, threads}
    if colour is None and have('tools', 'colour.py') and os.path.exists(SEG):
        # the tools folder first on the module path: captions() and credit() put the film folder in front of it, and
        # `import colour` must take tools/colour.py, never another module or an installed package of that name
        if sys.path[:1] != [os.path.join(HERE, 'tools')]: sys.path.insert(0, os.path.join(HERE, 'tools'))
        import colour as COL                        # --skip-render, or a renderer older than 5.3: record what the picture carries
        seen = COL.probe(SEG)
        colour = dict(COL.receipt(), renderer=None) if not COL.check(seen) else {'policy': None, 'renderer': None, 'tags': COL.describe(seen)}
    args = (HERE, wall, RECEIPT.get('frames') or int(round((TOTAL + TAIL) * FPS)), RECEIPT.get('workers') or C.get('workers', 3),
            RECEIPT.get('gl'), RECEIPT.get('gl_renderer'), os.path.relpath(FILM, HERE).replace('\\', '/'), SCENE.split('?')[0], 'scenes/shots.js')
    # v5.3: the Draft mark. A render said whether the scene drew it (render()). A build that rendered nothing keeps what
    # is on record about the picture it reuses: the receipt its render left beside it, else the newest take made from it.
    # When neither vouches for that picture the take says nothing, and tools/deliver.py goes by film.json alone, as it
    # did before this record existed.
    seg_rel = os.path.relpath(SEG, HERE).replace('\\', '/')
    mark, asks = RECEIPT.get('draft_mark'), draws_draft_mark()
    if mark is None and hasattr(TK, 'picture_mark') and os.path.exists(SEG):
        mark, last = TK.picture_mark(HERE, seg_rel)
        if mark is not None and (mark or asks):
            source = ('take %s' % last['take']) if last.get('take') is not None else 'the render of %s' % str(last.get('when') or 'this picture').replace('T', ' ')
            print('      Draft mark: nothing was rendered, so this take keeps what %s recorded for %s: %s'
                  % (source, seg_rel, 'the mark is in the picture' if mark else 'no mark in the picture'))
        elif mark is None and asks:
            print('      note: no receipt and no take vouch for the Draft mark of %s (it was rendered by an older build script, or outside the build), '
                  'so this take says nothing about it' % seg_rel)
    extra = {'picture': seg_rel} if os.path.exists(SEG) else {}
    if isinstance(mark, bool):
        extra['draft_mark'] = mark
    try:
        rec = TK.record(*args, colour=colour, **extra)
    except TypeError:                               # a tools/takes.py older than this script: the take is recorded with what that copy knows
        try:
            rec = TK.record(*args, colour=colour)
        except TypeError:                           # from before 5.3: no colour either
            rec = TK.record(*args)
    kept = TK.keep(HERE)
    print('      take %d: %.0f s wall, %s frames, %s workers, gl %s, scene %s -> out/takes.jsonl%s' % (
        rec['take'], rec['wall_s'], rec['frames'], rec['workers'], rec.get('gl') or '?', rec['scene_md5'], (' · retained in %s' % os.path.relpath(kept, HERE)) if kept else ''))


if __name__ == '__main__':
    import time as _time
    T_START = _time.time()
    plan()
    if '--skip-render' not in ARGS:
        preflight()
        render()
    elif have('tools', 'colour.py') and os.path.exists(SEG):
        # the tools folder first on the module path, as in take_ledger(): the module named colour is tools/colour.py
        if sys.path[:1] != [os.path.join(HERE, 'tools')]: sys.path.insert(0, os.path.join(HERE, 'tools'))
        import colour as COL                        # a picture rendered under other colour arguments is never built on (references/delivery-colour.md)
        off = COL.check(COL.probe(SEG))
        if off:
            raise SystemExit('REFUSING: out/%s was rendered before the colour policy (%s). Render it again: drop --skip-render.' % (os.path.basename(SEG), '; '.join(off)))
    mix(); master(); mux(); captions(); credit(); after()
    print('\nDONE  ' + FILM)
