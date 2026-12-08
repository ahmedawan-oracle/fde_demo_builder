# -*- coding: utf-8 -*-
"""cutdown.py - a shorter cut of a finished film, made from a sentence-level edit list (v5.3).

    python tools/cutdown.py list  [--project DIR]                 every sentence: its address, its film time, its length
    python tools/cutdown.py new   NAME --recipe event|executive|sales|social [--target SECONDS] [--force]
                                                                  write cuts/NAME.json, a first list for that recipe
    python tools/cutdown.py plan  NAME [--json]                   resolve the list: segments, joins, length, findings
    python tools/cutdown.py build NAME [--force] [--no-sheet] [--keep-work]
                                                                  cut picture and sound, lay the bed, master, credit, check
    python tools/cutdown.py check NAME                            run the checks on the built cut again
    python tools/cutdown.py --selftest
    exit 0 ok, 1 findings (a plan that fails, a check that fails), 2 usage (no project, no list, missing material)

THE LIST  cuts/NAME.json  (NAME is letters, digits and hyphens; a file whose name starts with "_" is parked: no
          command and no gate reads it; any other name in cuts/ fails the QA row, because no command can address it)
    {"target_s": 140, "recipe": "executive", "bed": true,
     "keep": [{"phase": "hook", "sentence": 1, "text": "Every Monday ..."}, {"phase": "ask"}]}
  target_s  the longest the cut may run, in seconds. Absent: the recipe's default.
  recipe    event | executive | sales | social: a default target and what the list is expected to keep (RECIPES).
  keep      the sentences, in the order they play. A sentence is addressed by its phase in vo_script.py and its number
            inside the phase (a sentence ends at . ! or ?). "sentence" is a number, a list of numbers, or absent for
            the whole phase. "text" is optional: when given it must still be the script's sentence, so a script edit
            cannot change the cut unseen. "lead_s" and "hold_s" on an entry replace the breath kept before and after it.
  bed       true or absent: the film's own bed (film.json "bed", "bed_db"). false: no music. A path, or
            {"path", "db", "fade_in", "fade_out", "offset"}: another bed.
  optional  "tail": false (do not end on the film's closing hold) · "lead_s" 0.15 · "hold_s" 0.25 · "fade_ms" 12 ·
            "title", "version" (the draft file name) · "output" · "open": "poster" | "fade" · "required_phrases": [...]

WHAT IT READS  what a finished build leaves in the project, and nothing else
    out/seg_<name>.mp4       the clean picture: no credit and no sound (burned-in captions are part of it)
    out/stem_vo_<name>.wav   the voice stem; vo_<name>.mp3 when the build wrote no stem
    out/sfx_<name>.wav       the effects stem, or the file film.json "sfx" names at "sfx_db"
    film.json "bed"          the music, laid again from its start under the new clock
    vo_script.py, vo/<name>_phases.json, vo/<name>_words.json, out/timeline.json, qa.json, film.json

HOW A LIST BECOMES A CUT
  1. Each kept sentence is found in film time through the word times: the letters of the word marks are matched to
     the letters of the script, so a hyphenated number that arrives as one mark still lands in its sentence.
  2. The voice is measured (ffmpeg silencedetect, -45 dB, 0.05 s). A join may only sit in the measured pause before
     a sentence or after one. By default the cut keeps 0.15 s of that pause before a sentence and 0.25 s after it.
  3. Sentences that follow each other in the script stay one segment: there is no join between them.
  4. Every join is moved onto the frame grid and out of declared seam windows (out/timeline.json seams and glSeams,
     qa.json shot_edges.dissolves). A segment starts after a seam has finished; when the pause ends too soon for
     that, it starts in front of the seam and plays it in full (the plan notes it). A segment ends before a seam
     begins, never after one. A declared cut within 0.3 s inside a segment edge takes the edge, so no shot shows for
     a few frames.
  5. A list that starts with the film's first sentence starts on the film's first frame (for a cut that opens on a
     poster the plan warns: that frame is the plate of the film's head fade). A list that does not end on the film's
     last sentence gets the film's closing hold (at most 4 s) appended, so the credit lands where it does in the film.
  6. Picture and stems are cut on that one list: frame-exact picture segments (encoded on the delivery colour policy
     of tools/colour.py), sample-exact sound segments with a 12 ms fade at every join. The bed is not cut: it is laid
     once under the whole new timeline and ducked by the new voice (the film's carve when audio/carve_bed.py is
     there, a plain sidechain otherwise).
  7. The mix is mastered like the film: pre-gain and a sample-peak limiter, then two-pass linear loudnorm to
     -16 LUFS / -1.5 dBTP; a dynamic fallback is refused. The credit follows film.json "creator_credit".
  8. Captions are written again on the new clock: from the film's caption groups when it has a lane (and, with
     captions.ass, as a word-timed .ass through tools/captions_ass.py), else one cue per kept sentence.
  9. The cut is checked and the rows are written to out/cuts/NAME/qa_report.json.

The long film is never written to. The cut is out/<film>_NAME.mp4, or out/<Title>_NAME_DRAFT_v<N>.mp4 when film.json
has a "delivery" block. A file of that name that this tool did not build (an export of the film, a recording) is
never written over, and a cut may not take the name tools/export.py gives the film's own export of a preset
(out/<film>_linkedin.mp4): the build stops and asks for another "output". out/cuts/NAME/ holds cut.json (the record),
qa_report.json, master.wav (the cut's own mastered sound, for exports) and joins.jpg (the frame before and the
frame after every join, in join order).

A BUILT CUT GOES STALE when the film changes under it. The record keeps what the cut was built from (the segments,
the list's settings, the narration clock, the clean picture by size, time and sha256). `check NAME` fails the row
'cutdown joins' when any of these is no longer what the project holds, and the film's own QA row says so as a `warn:`.

For other tools: record_for(project, film), qa_report_for(project, film) and master_for(project, film) say whether a
film file is a cut-down of this project and where its record, its QA report and its master are. cut_state(project,
film) runs the cut's checks again and returns (ok, sentence): what a tool that delivers or releases a cut asks,
because a report on file can be older than a new render of the film.

qa.json (optional): "cutdown": {"silence_db": -45, "min_silence_s": 0.05}

Not done here: a new story. A cut that needs other words is a new film on the same takes: a copy of the project, a
shorter script, a new voice and a new build (references/cut-downs.md). Chapters and translated captions are not
re-timed. Stdlib and ffmpeg; tools/colour.py for the encode; audio/carve_bed.py and audio/fx_chain.py (numpy) are
optional and give the cut the film's own bed treatment.
"""
import argparse, contextlib, datetime, difflib, glob, hashlib, importlib, io, json, math, os, re, shutil, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import storyboard as SB                      # load_script, film_tail, norm, STOP: one reader for vo_script.py

try:
    from budget import sentences             # one definition of a sentence for the budget and for a cut
except Exception:                            # a project copy without tools/budget.py
    def sentences(s):
        """A sentence ends at . ! or ? (the narration standard's definition)."""
        return [x.strip() for x in re.split(r'(?<=[.!?])\s+', (s or '').strip()) if x.strip()]

GATE_NAME = 'cutdown joins'
LUFS_I, LUFS_TP = -16.0, -1.5                # the film's own loudness target (build_film.py)
LIMITER_LATENCY_S = 239 / 48000.0            # the limiter's look-ahead, trimmed off again so the clock stays the clock
SR = 48000
FADE_S = 0.012                               # audio fade at every join
LEAD_S, HOLD_S = 0.15, 0.25                  # pause kept before a spliced sentence, and after one
GUARD_S = 0.02                               # distance a join keeps from the sound on the far side of the pause
MIN_SHOT_S = 0.3                             # a shot shorter than this at a segment edge reads as a flash
HEAD_FADE_S = 0.35                           # the film's head fade (0.3 s in the example scene) and one frame: a join inside it shows the plate
CLOSING_HOLD_S = 4.0                         # the credit's window: at most this much of the film's end is appended
SILENCE_DB, MIN_SILENCE_S = -45.0, 0.05      # what counts as a pause in the voice
ONSET_SLACK_S = 0.35                         # a word mark and the sound it marks may differ by this much
OVER_S = 0.05                                # the same tolerance as the film's length cap
ALIGN_MIN = 0.9                              # word marks that spell less than this share of the script are another take
HOOK_S = 6.0                                 # social: the first sentence is over by then
REPEAT_SHARE = 0.6                           # sales: a sentence that says this share of earlier content words again
GATE_KINDS = ('spec', 'source', 'word', 'seam', 'length')      # what fails the row 'cutdown joins'
NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,39}')         # a cut's name: it names cuts/NAME.json, out/cuts/NAME/ and the output file
EXPORT_NAMES = ('linkedin', 'youtube')                         # presets of tools/export.py whose kept copy is out/<film>_<preset>.mp4
OPENERS = ('and', 'but', 'so', 'then', 'because', 'instead', 'also', 'yet', 'otherwise', 'it', 'its', 'they', 'their',
           'this', 'that', 'these', 'those', 'he', 'she')
SPEC_KEYS = ('target_s', 'recipe', 'keep', 'bed', 'tail', 'lead_s', 'hold_s', 'fade_ms', 'title', 'version', 'output', 'open',
             'required_phrases', 'note', 'notes')
RECIPES = {
    'event':     {'target_s': 300.0, 'per_phase': None,
                  'keeps': 'every beat of the film in its order; the second half of each explanation goes'},
    'executive': {'target_s': 140.0, 'per_phase': 2,
                  'keeps': 'the opening, the problem, one question with its answer, the decision, the close'},
    'sales':     {'target_s': 180.0, 'per_phase': 3,
                  'keeps': 'the opening, what the product does in one breath, each point told once, the close'},
    'social':    {'target_s': 60.0, 'per_phase': 1,
                  'keeps': 'the point inside the first six seconds, one line per beat, captions in the picture'},
}


class CutError(Exception):
    """Something a cut cannot start without. The message is the reason, in one plain sentence (exit 2)."""


# ------------------------------------------------------------------------------------------------ small helpers
def _json(path, default=None):
    try:
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def _rel(path, start):
    try:
        return os.path.relpath(path, start).replace('\\', '/')
    except ValueError:                        # another drive
        return str(path).replace('\\', '/')


def _sha_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def _sha_obj(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()[:16]


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def clock(t):
    t = max(0.0, float(t))
    return '%d:%04.1f' % (int(t // 60), t - 60 * int(t // 60))


def _key(s):
    """Letters and digits only, lower case: how a word mark and a script word are compared."""
    return re.sub(r'[\W_]+', '', str(s).lower())


def _clip(s, n=58):
    s = ' '.join(str(s).split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


def _run(cmd, timeout=3600):
    """Run one command; a failure is a RuntimeError that carries the end of its own message."""
    try:
        r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=timeout)
    except FileNotFoundError:
        raise RuntimeError('%s is not installed or not on the path' % cmd[0])
    except subprocess.TimeoutExpired:
        raise RuntimeError('%s did not finish in %d s' % (os.path.basename(str(cmd[0])), timeout))
    if r.returncode != 0:
        raise RuntimeError('%s failed: %s' % (os.path.basename(str(cmd[0])), (r.stderr or r.stdout or '').strip()[-700:]))
    return r


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given, else from the working directory
    and from this file. A --project that is not a folder is refused by the command line before it comes here."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base or os.getcwd())
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return os.path.abspath(start or os.getcwd())


def spec_files(project):
    """cuts/*.json of a project, without the parked ones (a name that starts with "_"). The project's own path is
    taken as it is written: a folder named "Acme [v2]" is a folder, not a pattern."""
    return sorted(p for p in glob.glob(os.path.join(glob.escape(project), 'cuts', '*.json'))
                  if os.path.isfile(p) and not os.path.basename(p).startswith('_'))


# ------------------------------------------------------------------------------------------------ sentences and word marks
def align(sents, marks):
    """The first and last word mark of every sentence: ([(i0, i1), ...], None), or (None, why).
    The letters and digits of the marks, in order, are matched to those of the sentences, so the tokenisation does
    not matter ("twenty-three" as one mark, "A I" as two). Marks that spell slightly other words (a figure the engine
    wrote out) still align; marks of another take do not."""
    keys = [_key(m.get('w', '')) for m in marks]
    starts, pos = {}, 0
    for i, k in enumerate(keys):
        if k and pos not in starts:
            starts[pos] = i
        pos += len(k)
    spoken = ''.join(keys)
    skeys = [_key(s) for s in sents]
    if not spoken or any(not k for k in skeys):
        return None, 'a sentence or the word marks carry no letters'
    offs, pos = [], 0
    for k in skeys:
        offs.append(pos); pos += len(k)
    written = ''.join(skeys)
    if written == spoken:
        mapped = offs
    else:
        sm = difflib.SequenceMatcher(None, written, spoken, autojunk=False)
        if sm.ratio() < ALIGN_MIN:
            return None, 'the word times spell other words than the script (%d %% alike)' % int(round(100 * sm.ratio()))
        ops, mapped = sm.get_opcodes(), []
        for o in offs:                            # where each sentence start of the script sits in the spoken letters
            hit = None
            for tag, i1, i2, j1, j2 in ops:
                if i1 <= o < i2:
                    if tag == 'equal':
                        hit = j1 + (o - i1)
                    else:                         # the sentence starts in a stretch the voice spelled its own way
                        hit = j1 if o == i1 else j1 + int(round((o - i1) * (j2 - j1) / float(i2 - i1)))
                    break
            if hit is None:
                return None, 'a sentence start has no counterpart in the word times'
            mapped.append(hit)
    idx = []
    for o in mapped:
        if o not in starts:
            near = min(starts, key=lambda p: abs(p - o))
            if abs(near - o) > 3:
                return None, 'a sentence starts inside a word mark'
            o = near
        idx.append(starts[o])
    if any(b <= a for a, b in zip(idx, idx[1:])):
        return None, 'two sentences start on the same word mark'
    return [(idx[j], (idx[j + 1] - 1) if j + 1 < len(idx) else len(marks) - 1) for j in range(len(idx))], None


def _word_len(mark):
    """Seconds after its mark that a word is taken to sound when no voice file could be measured. On a generated
    voice the sound of a sentence's last word ended 0.14 s + 0.054 s a letter after its mark (65 endings, 0.14 to
    0.77 s); 0.30 + 0.06 a letter was never short of it. A mark that carries its own duration uses that."""
    d = mark.get('d')
    if _num(d) and d > 0:
        return float(d) + 0.15
    return min(1.2, 0.30 + 0.06 * len(_key(mark.get('w', ''))))


def _sentence_table(script, timing, marks, notes):
    """Every sentence of the narration, in script order, with the film time of its first and last word."""
    P = {}
    for p in timing.get('phases') or []:
        if isinstance(p, dict) and p.get('name') and _num(p.get('start')) and _num(p.get('dur')):
            P[p['name']] = (float(p['start']), float(p['dur']))
    sents, words = [], []
    for ph in script['phases']:
        name, ss = ph['name'], sentences(ph.get('text') or '')
        if not ss:
            continue
        if name not in P:
            notes.append('phase "%s" has no timing in the voiced film: it was written after the film was voiced, and it cannot be cut' % name)
            continue
        start, dur = P[name]
        mk = [m for m in (marks.get(name) or []) if isinstance(m, dict) and _num(m.get('t'))]
        words += [(start + float(m['t']), str(m.get('w', '')), name) for m in mk]
        pairs, why = align(ss, mk) if mk else (None, 'the phase has no word times')
        if pairs is None and len(ss) > 1:
            notes.append('phase "%s": %s, so the phase can only be kept whole' % (name, why))
        exact = bool(mk) and ''.join(_key(m.get('w', '')) for m in mk) == ''.join(_key(s) for s in ss)
        for j, s in enumerate(ss):
            e = {'i': len(sents), 'phase': name, 'n': j + 1, 'of': len(ss), 'text': s, 'voice': str(ph.get('voice', '')),
                 'aligned': pairs is not None, 'exact': exact, 'first': None, 'last': None, 'est_end': None}
            if pairs:
                i0, i1 = pairs[j]
                last = max([k for k in range(i0, i1 + 1) if keys_ok(mk[k])] or [i0])
                e['first'], e['last'] = start + float(mk[i0]['t']), start + float(mk[last]['t'])
                e['est_end'] = e['last'] + _word_len(mk[last])
            else:                             # the phase is one block: only its start and its end are known
                if j == 0:
                    e['first'] = start + (float(mk[0]['t']) if mk else 0.0)
                if j == len(ss) - 1:
                    e['last'] = (start + float(mk[-1]['t'])) if mk else start + max(0.0, dur - 0.6)
                    e['est_end'] = (e['last'] + _word_len(mk[-1])) if mk else start + dur
            sents.append(e)
    words.sort()
    return sents, P, words


def keys_ok(mark):
    return bool(_key(mark.get('w', '')))


# ------------------------------------------------------------------------------------------------ the film's material
def _probe_video(path):
    try:
        r = _run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries',
                  'stream=width,height,r_frame_rate,avg_frame_rate,nb_frames,color_space,color_primaries,color_transfer,color_range:format=duration',
                  '-of', 'json', path], timeout=120)
        j = json.loads(r.stdout)
        st = j['streams'][0]
        a, b = (st.get('r_frame_rate') or '30/1').split('/')
        fps = float(a) / float(b or 1)
        dur = float(j['format'].get('duration') or 0)
        frames = int(st['nb_frames']) if str(st.get('nb_frames', '')).isdigit() else int(round(dur * fps))
        return {'w': int(st['width']), 'h': int(st['height']), 'fps': fps, 'rate': st.get('r_frame_rate') or '30/1',
                'cfr': st.get('r_frame_rate') == st.get('avg_frame_rate'), 'frames': frames, 'dur': dur,
                'tags': {k: st.get(k) for k in ('color_space', 'color_primaries', 'color_transfer', 'color_range')
                         if st.get(k) and st.get(k) not in ('unknown', 'unspecified')}}
    except (RuntimeError, ValueError, KeyError, IndexError, ZeroDivisionError):
        return None


_SIL = {}


def silences(path, noise_db=SILENCE_DB, min_s=MIN_SILENCE_S):
    """([(start, end)], duration) of the stretches where an audio file is silent, or None when it cannot be measured."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    key = (os.path.abspath(path), st.st_mtime_ns, st.st_size, noise_db, min_s)
    if key in _SIL:
        return _SIL[key]
    try:
        r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', path, '-vn', '-af', 'silencedetect=noise=%gdB:d=%g' % (noise_db, min_s),
                            '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=900)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if r.returncode != 0:
        return None
    m = re.search(r'Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)', r.stderr)
    dur = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else None
    out, start = [], None
    for m in re.finditer(r'silence_(start|end):\s*(-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)', r.stderr):
        if m.group(1) == 'start':
            start = max(0.0, float(m.group(2)))
        elif start is not None:
            out.append((start, float(m.group(2)))); start = None
    if start is not None:
        out.append((start, dur if dur is not None else 1e9))
    if len(_SIL) >= 8:
        _SIL.clear()
    _SIL[key] = (out, dur)
    return _SIL[key]


def _windows(timeline, qa):
    """Declared seam windows [(t0, t1, label)]: the seam ledger's rows, shader seams, declared dissolves."""
    W, seen = [], set()

    def put(t0, t1, label):
        k = (round(float(t0), 3), round(float(t1), 3))
        if k[1] > k[0] and k not in seen:
            seen.add(k); W.append((k[0], k[1], label))
    tl = timeline if isinstance(timeline, dict) else {}
    for r in tl.get('seams') or []:
        if isinstance(r, dict) and _num(r.get('t0')) and _num(r.get('t1')):
            put(r['t0'], r['t1'], 'seam %s' % r.get('id', '?'))
    for r in tl.get('glSeams') or []:
        if isinstance(r, dict) and _num(r.get('at')) and _num(r.get('dur')):
            put(r['at'], r['at'] + r['dur'], 'seam %s' % r.get('id', '?'))
    se = qa.get('shot_edges') if isinstance(qa, dict) else None
    for d in (se.get('dissolves') if isinstance(se, dict) else None) or []:
        if isinstance(d, (list, tuple)) and len(d) >= 2 and _num(d[0]) and _num(d[1]):
            put(d[0], d[1], 'dissolve')
    return sorted(W)


def _bounds(sents, sil, end, measured):
    """The pause before every sentence, and the one after the last: [{q0, q1} | None], len(sents) + 1 entries.
    q0 is where the sound before the pause ends, q1 where the sound after it begins."""
    B = []
    for i in range(len(sents) + 1):
        prev = sents[i - 1] if i else None
        nxt = sents[i] if i < len(sents) else None
        lo = prev['last'] if prev else 0.0
        hi = nxt['first'] if nxt else end
        if lo is None or hi is None:
            B.append(None); continue
        if measured:                          # a silence that starts before the next word and lasts until it (or until the end)
            cands = [s for s in sil if s[0] < hi + 0.02 and s[1] > lo + 0.02 and s[1] >= ((hi - ONSET_SLACK_S) if nxt else (end - 0.05))]
            if not cands:
                B.append(None); continue      # the voice runs on, or something still sounds between the pause and the next word
            s0, s1 = max(cands, key=lambda s: min(s[1], hi) - max(s[0], lo))      # the long one: a stop inside a word is short
            q0, q1 = (max(s0, lo) if prev else s0), (min(s1, hi + 0.2) if nxt else end)
        else:
            q0, q1 = (min(prev['est_end'], hi) if prev else 0.0), hi
        B.append({'q0': q0, 'q1': q1} if q1 - q0 >= 0.02 else None)
    return B


def load_film(project, phases=None, sil=None, measure=True):
    """Everything a cut reads from a finished build, in one dict. `sil` injects a measured silence map (tests);
    `phases` is the script when the caller already holds it (a gate's ctx)."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    if not isinstance(cfg, dict):
        raise CutError('no readable film.json in %s: a cut is made inside the project of a finished film' % project)
    qa = _json(os.path.join(project, 'qa.json'), {})
    qa = qa if isinstance(qa, dict) else {}
    name = str(cfg.get('name') or 'film')
    if isinstance(phases, list) and phases:
        script = {'phases': [dict(p, text=' '.join(str(p.get('text') or '').split())) for p in phases if isinstance(p, dict) and p.get('name')]}
    else:
        script, why = SB.load_script(project, name)
        if script is None:
            raise CutError('%s in %s: the sentences of a cut are read from the SCENES narration of vo_script.py' % (why, project))
    timing = _json(os.path.join(project, 'vo', name + '_phases.json'))
    if not isinstance(timing, dict) or not isinstance(timing.get('phases'), list):
        raise CutError('vo/%s_phases.json is missing or unreadable: a film is voiced and built before it is cut' % name)
    marks = _json(os.path.join(project, 'vo', name + '_words.json'), {})
    marks = marks if isinstance(marks, dict) else {}
    notes = []
    sents, P, words = _sentence_table(script, timing, marks, notes)
    if not sents:
        raise CutError('no sentence of vo_script.py has a timing in vo/%s_phases.json: voice and build the film first' % name)
    fps = float(cfg['fps']) if _num(cfg.get('fps')) and cfg['fps'] > 0 else 30.0
    tail = float(SB.film_tail(project, cfg))
    total = float(timing['total']) if _num(timing.get('total')) else max(s + d for s, d in P.values())
    pic = os.path.join(project, 'out', 'seg_%s.mp4' % name)
    pv = _probe_video(pic) if os.path.exists(pic) else None
    source = []
    gone = [p for p in P if p not in {ph['name'] for ph in script['phases']}]
    if gone:                                  # their sound is in the voice file and no sentence stands for it
        source.append('the voiced film has the phase%s %s and vo_script.py does not: the script was changed after the film was voiced, '
                      'so voice and build the film again before it is cut' % ('' if len(gone) == 1 else 's', ', '.join('"%s"' % p for p in gone[:6])))
    if pv and pv['frames'] > 0:
        fps, frames = pv['fps'], pv['frames']
        if abs(frames / fps - (total + tail)) > 0.5:
            source.append('the clean picture out/seg_%s.mp4 runs %.2f s and the narration clock plus the tail is %.2f s: the picture was '
                          'rendered for another narration, so build the film again before it is cut' % (name, frames / fps, total + tail))
    else:
        pic, frames = None, int(round((total + tail) * fps))
        notes.append('the clean picture out/seg_%s.mp4 is not there: this is a plan, nothing can be built from it' % name)
    end = frames / fps
    timeline = _json(os.path.join(project, 'out', 'timeline.json'))
    if not isinstance(timeline, dict):
        timeline = None
        notes.append('no out/timeline.json: seam windows and cuts are unknown, so joins are placed by the pauses alone')
    windows = _windows(timeline, qa)
    cuts = sorted({round(float(c), 3) for c in ((timeline or {}).get('cuts') or [])
                   if _num(c) and 0 < c < end and not any(w[0] - 1e-6 <= c <= w[1] + 1e-6 for w in windows)})
    gq = qa.get('cutdown') if isinstance(qa.get('cutdown'), dict) else {}
    noise = float(gq['silence_db']) if _num(gq.get('silence_db')) else SILENCE_DB
    min_sil = float(gq['min_silence_s']) if _num(gq.get('min_silence_s')) and gq['min_silence_s'] > 0 else MIN_SILENCE_S
    voice = next((p for p in (os.path.join(project, 'out', 'stem_vo_%s.wav' % name), os.path.join(project, 'vo_%s.mp3' % name)) if os.path.exists(p)), None)
    if voice and voice.lower().endswith('.mp3') and cfg.get('voice_preset'):
        notes.append('out/stem_vo_%s.wav is not there, so the cut takes the voice from vo_%s.mp3: a "voice_preset" the build applied to the voice '
                     'is not in that file, and the cut may sound unlike the film' % (name, name))
    S, measured = [], False
    if sil is not None:
        S, measured = sorted((float(a), float(b)) for a, b in sil), True
    elif measure and voice and shutil.which('ffmpeg'):
        got = silences(voice, noise, min_sil)
        if got is not None:
            S, vdur = list(got[0]), got[1]
            if vdur is not None and vdur < end - 0.001:      # the track is shorter than the picture: what follows is silent
                if S and S[-1][1] >= vdur - 0.01:
                    S[-1] = (S[-1][0], end)
                else:
                    S.append((vdur, end))
            measured = True
    if not measured:
        notes.append('the voice was not measured (%s): word ends are estimated, so listen to every join'
                     % ('no out/stem_vo_%s.wav and no vo_%s.mp3' % (name, name) if not voice else 'ffmpeg did not read it'))
    F = {'project': project, 'cfg': cfg, 'qa': qa, 'name': name, 'fps': fps, 'frames': frames, 'end': end, 'total': total, 'tail': tail,
         'picture': pic, 'video': pv, 'voice': voice, 'sents': sents, 'P': P, 'words': words, 'windows': windows, 'cuts': cuts,
         'sil': S, 'measured': measured, 'notes': notes, 'source_problems': source, 'marks': marks, 'timing': timing,
         'script': script['phases'], 'silence_db': noise}
    F['bounds'] = _bounds(sents, S, end, measured)
    F['few_pauses'] = bool(measured and sum(1 for b in F['bounds'] if b) * 2 < len(F['bounds']))
    if F['few_pauses']:
        notes.append('fewer than half of the sentence pauses were found in the voice at %g dB: a recorded voice with room tone needs a higher '
                     'qa.json "cutdown": {"silence_db": ...}, above the loudest moments of the room tone' % noise)
    return F


# ------------------------------------------------------------------------------------------------ the list
def read_spec(path):
    """cuts/NAME.json as a dict. Raises CutError when the file is missing or is not a JSON object."""
    if not os.path.exists(path):
        raise CutError('there is no list at %s (python tools/cutdown.py new NAME --recipe ... writes a first one)' % path)
    try:
        with open(path, encoding='utf-8-sig') as fh:              # a list saved by an editor that writes a byte-order mark is still a list
            spec = json.load(fh)
    except ValueError as e:
        raise CutError('%s is not valid JSON (%s)' % (os.path.basename(path), str(e)[:80]))
    except OSError as e:
        raise CutError('%s could not be read (%s)' % (os.path.basename(path), e.strerror or type(e).__name__))
    if not isinstance(spec, dict):
        raise CutError('%s is not a JSON object with "target_s", "recipe" and "keep"' % os.path.basename(path))
    return spec


def settings(spec):
    """(values, problems): the list's own numbers with their defaults; a value that cannot be read is a problem."""
    probs = []
    recipe = spec.get('recipe')
    if recipe is not None and recipe not in RECIPES:
        probs.append('"recipe" is %s; it is one of %s' % (json.dumps(recipe, ensure_ascii=False)[:30], ', '.join(sorted(RECIPES))))
        recipe = None
    target = spec.get('target_s')
    if target is None:
        target = RECIPES[recipe]['target_s'] if recipe else None
        if target is None:
            probs.append('the list has no "target_s" and no "recipe" to take one from')
    elif SB.positive_seconds(target) is None:
        probs.append('"target_s" %s is not a positive number of seconds' % json.dumps(target, ensure_ascii=False)[:30])
        target = None
    V = {'recipe': recipe, 'target_s': float(target) if target is not None else None, 'tail': spec.get('tail', True) is not False}
    for key, default, lo, hi in (('lead_s', LEAD_S, 0.0, 10.0), ('hold_s', HOLD_S, 0.0, 10.0), ('fade_ms', FADE_S * 1000, 2.0, 50.0)):
        v = spec.get(key, default)
        if not _num(v) or not lo <= v <= hi:
            probs.append('"%s" %s is not a number from %g to %g' % (key, json.dumps(v, ensure_ascii=False)[:30], lo, hi)); v = default
        V[key] = float(v)
    V['fade'] = V.pop('fade_ms') / 1000.0
    op = spec.get('open')
    if op not in (None, 'poster', 'fade'):
        probs.append('"open" is "poster" or "fade"'); op = None
    V['open'] = op or ('poster' if recipe == 'social' else 'fade')
    V['unknown'] = sorted(k for k in spec if k not in SPEC_KEYS and not str(k).startswith('_'))
    return V, probs


def resolve(spec, F):
    """The keep list as sentence indices in list order, the breath each entry asks for, and what is wrong with it."""
    by, probs, kept, lead, hold, seen = {}, [], [], {}, {}, set()
    for s in F['sents']:
        by.setdefault(s['phase'], []).append(s)
    keep = spec.get('keep')
    if not isinstance(keep, list) or not keep:
        return [], {}, {}, ['"keep" is empty: list the sentences as {"phase": "<name>", "sentence": <number>}']
    for n, e in enumerate(keep, 1):
        if not isinstance(e, dict) or not isinstance(e.get('phase'), str):
            probs.append('keep entry %d is not {"phase": "<name>", "sentence": <number>}' % n); continue
        ph = e['phase']
        if ph not in by:
            probs.append('keep entry %d names the phase "%s"; the voiced narration has %s' % (n, ph, ', '.join(by)[:160])); continue
        which = e.get('sentence')
        if which is None or which == 'all':
            nums = list(range(1, len(by[ph]) + 1))
        elif isinstance(which, int) and not isinstance(which, bool):
            nums = [which]
        elif isinstance(which, list) and which and all(isinstance(x, int) and not isinstance(x, bool) for x in which):
            nums = list(which)
        else:
            probs.append('keep entry %d: "sentence" is a number, a list of numbers, or left out for the whole phase' % n); continue
        bad = [x for x in nums if not 1 <= x <= len(by[ph])]
        if bad:
            probs.append('keep entry %d asks for sentence %s of "%s", which has %d sentence%s'
                         % (n, ', '.join(str(x) for x in bad), ph, len(by[ph]), '' if len(by[ph]) == 1 else 's')); continue
        got = []
        for x in nums:
            i = by[ph][x - 1]['i']
            if i in seen:
                probs.append('keep entry %d: sentence %d of "%s" is in the list twice' % (n, x, ph)); continue
            seen.add(i); kept.append(i); got.append(i)
        if isinstance(e.get('text'), str) and len(nums) == 1 and SB.norm(e['text']) != SB.norm(by[ph][nums[0] - 1]['text']):
            probs.append('keep entry %d quotes "%s" and sentence %d of "%s" now reads "%s": the script changed after this list was written'
                         % (n, _clip(e['text'], 48), nums[0], ph, _clip(by[ph][nums[0] - 1]['text'], 48)))
        for key, store, at in (('lead_s', lead, 0), ('hold_s', hold, -1)):
            if key in e and got:
                if _num(e[key]) and 0 <= e[key] <= 10:
                    store[got[at]] = float(e[key])
                else:
                    probs.append('keep entry %d: "%s" is a number of seconds from 0 to 10' % (n, key))
    return kept, lead, hold, probs


# ------------------------------------------------------------------------------------------------ where a join may sit
def _in_window(F, t):
    return next((w for w in F['windows'] if w[0] + 1e-6 < t < w[1] - 1e-6), None)


def _snap(F, ideal, lo, hi, side):
    """A frame index for a segment edge: nearest to `ideal`, inside [lo, hi], off every seam window, and on a declared
    cut that would otherwise leave a few frames of another shot. Returns (k, why).
    A segment starts after a seam has finished; when the pause ends too soon for that, it starts before the seam and
    plays it in full. A segment ends before a seam begins and never after one: the shot a seam brings in belongs to
    the next sentence, and a segment that showed it arrive and then cut away would end on a picture it does not keep."""
    fps = F['fps']
    klo, khi = int(math.ceil(lo * fps - 1e-6)), int(math.floor(hi * fps + 1e-6))
    if klo > khi:
        return int(round((lo + hi) / 2.0 * fps)), 'short'
    k = min(max(int(round(ideal * fps)), klo), khi)
    edge = (lambda j: j / fps) if side == 'in' else (lambda j: (j - 1) / fps)      # the first frame of a segment, or its last
    why, w = 'pause', _in_window(F, edge(k))
    if w:
        free = lambda rng: next((j for j in rng if not _in_window(F, edge(j))), None)
        after = free(range(k + 1, khi + 1)) if side == 'in' else None
        before = free(range(k - 1, klo - 1, -1)) if after is None else None
        if after is None and before is None:
            return k, 'inseam'
        k, why = (after, w[2]) if after is not None else (before, w[2] + (', played in full' if side == 'in' else ''))
    span = int(round(MIN_SHOT_S * fps))
    for c in F['cuts']:
        kc = int(math.ceil(c * fps - 1e-6))                                        # the first frame of the shot after the cut
        near = (k < kc <= k + span) if side == 'in' else (k - span <= kc < k)
        if near and klo <= kc <= khi and not _in_window(F, edge(kc)):
            k, why = kc, 'cut'
            break
    return k, why


def _place(F, i, side, breath, fade):
    """The frame a segment starts on before sentence i ('in'), or ends on after it ('out')."""
    b = F['bounds'][i] if side == 'in' else F['bounds'][i + 1]
    s = F['sents'][i]
    if b is None:
        t = (s['first'] - breath) if side == 'in' else ((s['est_end'] if s['est_end'] is not None else s['last']) + breath)
        return max(0, min(F['frames'], int(round(t * F['fps'])))), 'nopause'
    if side == 'in':
        return _snap(F, b['q1'] - breath, b['q0'] + GUARD_S, b['q1'] - fade - 0.004, 'in')
    return _snap(F, b['q0'] + breath, b['q0'] + fade + 0.004, b['q1'] - GUARD_S, 'out')


def _word_at(F, a, b, fade):
    """The word that sounds somewhere in [a, b], or None when the stretch is silent."""
    if F['measured']:
        if any(s0 - 0.002 <= a and b <= s1 + 0.002 for s0, s1 in F['sil']):
            return None
        before = [w for w in F['words'] if w[0] <= b]
        return before[-1] if before else (F['words'][0] if F['words'] else (b, '?', '?'))
    for s in F['sents']:
        if s['last'] is not None and s['est_end'] is not None and s['first'] is not None and s['first'] < b and a < s['est_end']:
            inside = [w for w in F['words'] if s['first'] - 1e-6 <= w[0] <= b]
            return inside[-1] if inside else (s['first'], '?', s['phase'])
    return None


def verify(segs, F, fade=FADE_S):
    """Findings for segments [(k0, k1)] in frames, judged against the film as it is now: an edge where the voice
    sounds, an edge frame inside a declared seam window, a shot of a few frames at an edge. Independent of how the
    segments were placed, so a built cut can be judged again after the film changed."""
    out, fps, last = [], F['fps'], F['frames']
    for n, (k0, k1) in enumerate(segs, 1):
        for side, k in (('in', k0), ('out', k1)):
            if (side == 'in' and k <= 0) or (side == 'out' and k >= last):
                continue                                              # the film's own first and last frame are not joins
            x = k / fps
            a, b = (x, x + fade) if side == 'in' else (x - fade, x)
            w = _word_at(F, a, b, fade)
            if w:
                out.append({'level': 'fail', 'kind': 'word', 'segment': n, 'side': side, 't': round(x, 3),
                            'text': 'segment %d %s at %.2f s of the film, where the voice sounds (the word "%s" of %s)'
                                    % (n, 'starts' if side == 'in' else 'ends', x, w[1], w[2])})
            win = _in_window(F, x if side == 'in' else x - 1.0 / fps)
            if win:
                out.append({'level': 'fail', 'kind': 'seam', 'segment': n, 'side': side, 't': round(x, 3),
                            'text': 'segment %d %s at %.2f s of the film, inside the %s (%.2f to %.2f s)'
                                    % (n, 'starts' if side == 'in' else 'ends', x, win[2], win[0], win[1])})
            span = int(round(MIN_SHOT_S * fps))
            for c in F['cuts']:
                kc = int(math.ceil(c * fps - 1e-6))
                if (side == 'in' and k < kc <= k + span) or (side == 'out' and k - span <= kc < k):
                    held = abs(kc - k) / fps
                    out.append({'level': 'warn', 'kind': 'flash', 'segment': n, 'side': side, 't': round(x, 3),
                                'text': 'segment %d %s with %.2f s of the shot %s the cut at %.2f s: keep the sentence beside it, or give the '
                                        'entry a longer %s so the shot holds' % (n, 'opens' if side == 'in' else 'closes', held,
                                                                                'before' if side == 'in' else 'after', c, 'lead_s' if side == 'in' else 'hold_s')})
                    break
    return out


# ------------------------------------------------------------------------------------------------ the plan
def _ids(F, idx):
    """'hook:1-2, nb:3' for a run of sentence indices."""
    out = []
    for i in idx:
        s = F['sents'][i]
        if out and out[-1][0] == s['phase'] and out[-1][2] == s['n'] - 1:
            out[-1][2] = s['n']
        else:
            out.append([s['phase'], s['n'], s['n']])
    return ', '.join('%s:%d' % (p, a) if a == b else '%s:%d-%d' % (p, a, b) for p, a, b in out)


def _content(text):
    return [x for x in SB.norm(text).split() if x not in SB.STOP and len(x) > 3]


def _repeats(s, earlier, close_phase):
    """Does sentence `s` tell a point the `earlier` sentences already told: three or more content words, 60 percent of
    them said before. The close is exempt: a close that returns to the opening is how a film ends, not a repeat."""
    cw = _content(s['text'])
    if s['phase'] == close_phase or len(cw) < 3:
        return False
    before = set(x for e in earlier for x in _content(e['text']))
    return sum(1 for x in cw if x in before) / float(len(cw)) >= REPEAT_SHARE


def plan(F, spec, name='cut'):
    """The list resolved against the film: {'segments', 'joins', 'sentences', 'length_s', 'findings', ...}.
    Pure: the same film and the same list give the same plan. A finding is {'level': fail | warn | note, 'kind', 'text'}."""
    V, sprobs = settings(spec)
    fps, last, sents, M = F['fps'], F['frames'], F['sents'], len(F['sents'])
    out = {'name': name, 'recipe': V['recipe'], 'target_s': V['target_s'], 'fps': fps, 'open': V['open'], 'tail': V['tail'], 'fade': V['fade'],
           'segments': [], 'joins': [], 'sentences': [], 'findings': [], 'frames': 0, 'length_s': 0.0, 'headroom_s': None,
           'measured': F['measured'], 'kept': []}
    finds = out['findings']

    def add(level, kind, text, **kw):
        finds.append(dict({'level': level, 'kind': kind, 'text': text}, **kw))
    for p in sprobs:
        add('fail', 'spec', p)
    if V['unknown']:
        add('warn', 'spec', 'the list has key%s this tool does not read: %s' % ('' if len(V['unknown']) == 1 else 's', ', '.join(V['unknown'])))
    for p in F.get('source_problems') or []:
        add('fail', 'source', p)
    kept, lead, hold, kprobs = resolve(spec, F)
    for p in kprobs:
        add('fail', 'spec', p)
    out['kept'] = kept
    if not kept:
        return out
    runs = []
    for i in kept:
        if runs and i == runs[-1][-1] + 1:
            runs[-1].append(i)
        else:
            runs.append([i])
    segs = []
    for ri, run in enumerate(runs):
        a, b = run[0], run[-1]
        if sents[a]['first'] is None or sents[b]['last'] is None:
            ph = sents[a]['phase'] if sents[a]['first'] is None else sents[b]['phase']
            add('fail', 'source', 'phase "%s": its word times do not spell its script text, so its sentences cannot be told apart. '
                                  'Keep the whole phase or none of it, or voice the film again' % ph)
            continue
        if a == 0 and ri == 0:
            k0, how0 = 0, 'head'
        else:
            k0, how0 = _place(F, a, 'in', lead.get(a, V['lead_s']), V['fade'])
        if b == M - 1 and ri == len(runs) - 1 and V['tail']:
            k1, how1 = last, 'end'
        else:
            k1, how1 = _place(F, b, 'out', hold.get(b, V['hold_s']), V['fade'])
        if k1 <= k0:
            add('fail', 'word', 'the pauses around %s leave no room for a segment' % _ids(F, run))
            continue
        segs.append({'k0': k0, 'k1': k1, 'how': [how0, how1], 'keeps': run})
    if V['tail'] and segs and segs[-1]['k1'] != last:                 # the film's closing hold, so the cut ends as the film does
        b = F['bounds'][M]
        lo = (b['q0'] + GUARD_S) if b else F['total']
        k0, how0 = _snap(F, max(F['end'] - CLOSING_HOLD_S, lo), lo, F['end'] - 1.0 / fps, 'in')
        if k0 < last:
            segs.append({'k0': k0, 'k1': last, 'how': [how0, 'end'], 'keeps': []})
    at = 0
    for n, g in enumerate(segs, 1):
        g.update({'n': n, 'src_in': round(g['k0'] / fps, 4), 'src_out': round(g['k1'] / fps, 4), 'at': round(at / fps, 4),
                  'len': round((g['k1'] - g['k0']) / fps, 4), 'what': _ids(F, g['keeps']) if g['keeps'] else 'the closing hold'})
        for i in g['keeps']:
            s, nb = sents[i], F['bounds'][i + 1]
            snd = nb['q0'] if nb else s['est_end']
            to = lambda t: None if t is None else round(g['at'] + (min(max(t, g['src_in']), g['src_out']) - g['src_in']), 3)
            out['sentences'].append({'i': i, 'phase': s['phase'], 'n': s['n'], 'text': s['text'], 'segment': n,
                                     'src': [s['first'], snd], 'at': [to(s['first']), to(snd)]})
        at += g['k1'] - g['k0']
    out['segments'], out['frames'], out['length_s'] = segs, at, round(at / fps, 4)
    for j in range(1, len(segs)):
        p, q = segs[j - 1], segs[j]
        pb = F['bounds'][p['keeps'][-1] + 1] if p['keeps'] else None
        qb = F['bounds'][q['keeps'][0]] if q['keeps'] else F['bounds'][M]
        pause = ((p['src_out'] - pb['q0']) if pb else 0.0) + ((qb['q1'] - q['src_in']) if qb and q['keeps'] else 0.0)
        out['joins'].append({'n': j, 'at': q['at'], 'frame': int(round(q['at'] * fps)), 'out': p['src_out'], 'in': q['src_in'],
                             'how': [p['how'][1], q['how'][0]], 'after': p['what'], 'before': q['what'], 'pause': round(max(0.0, pause), 3)})
    found = verify([(g['k0'], g['k1']) for g in segs], F, V['fade'])
    for g in segs:                                                    # a join that cannot be made: say why, and what to do about it
        for side, how in (('in', g['how'][0]), ('out', g['how'][1])):
            where = 'before' if side == 'in' else 'after'
            ids = _ids(F, g['keeps'][:1] if side == 'in' else g['keeps'][-1:]) if g['keeps'] else 'the closing hold'
            mine = [f for f in found if f.get('segment') == g['n'] and f.get('side') == side and f['level'] == 'fail']
            if how in ('short', 'nopause'):
                found = [f for f in found if not (f in mine and f['kind'] == 'word')]
                found.append({'level': 'fail', 'kind': 'word', 'segment': g['n'], 'side': side, 't': round(g['k0' if side == 'in' else 'k1'] / fps, 3),
                              'text': 'there is no pause %s %s to cut in (%s): keep the sentence %s it as well, or leave both out'
                                      % (where, ids, 'the voice runs on' if how == 'nopause' else 'it is shorter than the fade and one frame', where)})
            elif mine and g['keeps']:
                for f in mine:
                    f['text'] += '. Keep the sentence %s %s as well, or leave both out' % (where, ids)
    finds += found
    if V['target_s'] is not None:
        out['headroom_s'] = round(V['target_s'] - out['length_s'], 3)
        if out['length_s'] > V['target_s'] + OVER_S:
            add('fail', 'length', 'the cut runs %s (%.1f s), %.1f s over its target of %g s: take sentences out, or raise "target_s"'
                % (clock(out['length_s']), out['length_s'], out['length_s'] - V['target_s'], V['target_s']))
    _story_findings(F, spec, V, out, add)
    return out


def _story_findings(F, spec, V, P, add):
    """What the list keeps, said as findings: required lines, the recipe's expectations, lines that lost their lead-in."""
    sents, kept, cfg = F['sents'], P['kept'], F['cfg']
    text = ' '.join(sents[i]['text'] for i in kept)
    req = spec.get('required_phrases') if isinstance(spec.get('required_phrases'), list) else (F['qa'].get('required_phrases') or [])
    missing = [p for p in req if isinstance(p, str) and p.strip() and p.lower() not in text.lower()]
    if missing:
        add('fail', 'required', 'the cut no longer says %s: keep the sentence that does (qa.json required_phrases; "required_phrases" in '
                                'the list replaces them for this cut)' % ', '.join('"%s"' % p for p in missing))
    if kept != sorted(kept):
        moved = sum(1 for a, b in zip(kept, kept[1:]) if b < a)
        add('note', 'order', 'the list is not in script order: %d sentence%s earlier than in the film' % (moved, ' plays' if moved == 1 else 's play'))
    if P['segments'] and P['segments'][0]['k0'] > 0:
        add('note', 'open', 'the cut opens %.2f s into the film, on a full picture and without the film\'s head fade' % P['segments'][0]['src_in'])
    elif P['segments'] and V['open'] == 'poster' and not _opens_on_poster(cfg):
        add('warn', 'open', 'the cut opens on a poster and starts on the film\'s first frame, the plate of its head fade: the cut\'s check "open frame" '
                            'fails on a flat first frame. Start the list on a later sentence, or say "open": "fade" in the list')
    for g in P['segments'][1:]:                                      # the film's first sentence, played later in the cut
        if g['keeps'] and g['src_in'] < HEAD_FADE_S and not _opens_on_poster(cfg):
            add('warn', 'flash', 'segment %d starts %.2f s into the film, inside its head fade: at this join the picture comes up from the plate. '
                                 'Keep the film\'s first sentence first in the list, or leave it out' % (g['n'], g['src_in']))
    for g in P['segments']:
        if g['keeps'] and g['how'][0].endswith(', played in full'):
            lead_in = sents[g['keeps'][0]]['first'] - g['src_in']
            add('note', 'seam', 'segment %d starts %.2f s before its first word, in front of the %s, which then plays in full: its first frames show the '
                                'shot before it. Look at this join on the sheet; keeping the sentence before %s removes it'
                % (g['n'], lead_in, g['how'][0][:-len(', played in full')], _ids(F, g['keeps'][:1])))
    if not V['tail'] and cfg.get('creator_credit', True) is not False and P['segments'] and P['segments'][-1]['k1'] != F['frames']:
        add('note', 'close', 'the cut does not end on the film\'s closing hold ("tail": false), so the credit is stamped on the last kept picture')
    if not F['measured']:
        add('note', 'voice', 'word ends are estimated, not measured: listen to every join')
    loose = []
    for i in kept:                                                    # word marks that are not quite the script's words
        if sents[i]['aligned'] and not sents[i]['exact'] and sents[i]['phase'] not in loose:
            loose.append(sents[i]['phase'])
    if loose:
        add('warn', 'source', 'the word marks of %s do not spell the script letter for letter. That is expected where the voice engine wrote a '
                              'figure its own way; if a line was edited after the film was voiced, the cut still speaks the old words' % ', '.join(loose[:6]))
    for g in P['segments']:                                           # sound the word marks do not explain
        if F['measured'] and g['keeps'] and g['how'][1] != 'end':
            s, b = sents[g['keeps'][-1]], F['bounds'][g['keeps'][-1] + 1]
            if b and s['last'] is not None and b['q0'] - s['last'] > 1.5:
                add('warn', 'source', 'the voice sounds for %.1f s after the last word mark of %s:%d: check that vo/%s_words.json belongs to this voice file'
                    % (b['q0'] - s['last'], s['phase'], s['n'], F['name']))
    last_phase = sents[-1]['phase']
    phases = []
    for s in sents:
        if s['phase'] not in phases:
            phases.append(s['phase'])
    per = {}
    for i in kept:
        per[sents[i]['phase']] = per.get(sents[i]['phase'], 0) + 1
    r = V['recipe']
    if r == 'event':
        gone = [p for p in phases if p not in per]
        if gone:
            add('warn', 'recipe', 'event keeps every beat of the film; nothing is kept of %s' % ', '.join(gone[:8]))
    if r in ('executive', 'sales'):
        if 0 not in kept:
            add('warn', 'recipe', '%s keeps the film\'s opening sentence (%s:1); the list starts elsewhere' % (r, phases[0]))
        if last_phase not in per:
            add('warn', 'recipe', '%s keeps a sentence of the close ("%s"); the list keeps none' % (r, last_phase))
    if r == 'sales':
        for pos, i in enumerate(kept):
            if _repeats(sents[i], [sents[j] for j in kept[:pos]], last_phase):
                add('warn', 'recipe', 'sales tells each point once; %s:%d says earlier words again ("%s")' % (sents[i]['phase'], sents[i]['n'], _clip(sents[i]['text'], 44)))
    if r == 'social':
        first = P['sentences'][0] if P['sentences'] else None
        if first and first['at'][1] is not None and first['at'][1] > HOOK_S + 1e-6:
            add('warn', 'recipe', 'social makes its point in the first %g s; the first sentence ends at %.1f s' % (HOOK_S, first['at'][1]))
        many = [p for p in phases if per.get(p, 0) > 1]
        if many:
            add('warn', 'recipe', 'social keeps one line per beat; %s keep%s more' % (', '.join(many[:8]), 's' if len(many) == 1 else ''))
        cap = cfg.get('captions') if isinstance(cfg.get('captions'), dict) else {}
        if not (cap.get('config') and cap.get('burn') is not False):
            add('warn', 'recipe', 'social plays muted in a feed and the film\'s picture has no burned-in captions: burn the cut\'s .srt before posting')
    for pos, i in enumerate(kept):                                    # a line that leans on a sentence the cut no longer has
        w = (re.findall(r"[^\W_]+", sents[i]['text']) or [''])[0].lower()
        if w in OPENERS and i > 0 and (pos == 0 or kept[pos - 1] != i - 1):
            add('note', 'opener', '%s:%d opens with "%s" and the sentence before it is not in the cut: read it on its own ("%s")'
                % (sents[i]['phase'], sents[i]['n'], w.capitalize(), _clip(sents[i]['text'], 44)))
    for term in _glossary_terms(F):
        full, short = term
        said = False
        for i in kept:
            t = sents[i]['text']
            if any(re.search(r'(?<!\w)%s(?!\w)' % re.escape(f), t, re.I) for f in full):
                said = True
            hit = None if said else next((s for s in short if re.search(r'(?<!\w)%s(?!\w)' % re.escape(s), t, re.I)), None)
            if hit:
                add('warn', 'terms', 'the cut says "%s" (%s:%d) before it has said "%s" in full: the sentence that names it is not in the list'
                    % (hit, sents[i]['phase'], sents[i]['n'], full[0]))
                break
            if said:
                break


def _opens_on_poster(cfg):
    """Is the film's own first frame a picture? Only when film.json says "open": "poster" (the rule of
    tools/poster.py: the social genre alone does not say so). Any other film opens on the plate of its head fade."""
    return cfg.get('open') == 'poster'


def _glossary_terms(F):
    """[(full forms, short forms)] from the project's glossary: the name is said in full before a short form."""
    if '_terms' in F:
        return F['_terms']
    F['_terms'] = out = []
    g = F['cfg'].get('glossary')
    path = os.path.join(F['project'], g if isinstance(g, str) and g.strip() else 'glossary.json')
    doc = _json(path)
    for t in (doc.get('terms') if isinstance(doc, dict) and isinstance(doc.get('terms'), list) else []):
        if not isinstance(t, dict) or not isinstance(t.get('name'), str) or not t['name'].strip():
            continue
        full = [t['name']] + ([t['say']] if isinstance(t.get('say'), str) and t['say'].strip() and t['say'] != t['name'] else [])
        short = [x for x in ([t.get('short')] + list(t.get('after_first') or [])) if isinstance(x, str) and x.strip()]
        if short:
            out.append((full, short))
    return out


def failures(P, kinds=None):
    return [f for f in P['findings'] if f['level'] == 'fail' and (kinds is None or f['kind'] in kinds)]


def render(P, F):
    """The plan as plain lines."""
    L = ['CUT  %s  (%s, target %s)  from %s' % (P['name'], P['recipe'] or 'no recipe', ('%g s' % P['target_s']) if P['target_s'] else 'none',
                                                 F['cfg'].get('output', 'out/%s.mp4' % F['name']))]
    if P['segments']:
        L.append('  seg  film time          length  plays at  keeps')
        text = {}
        for s in P['sentences']:
            text.setdefault(s['segment'], s['text'])
        for g in P['segments']:
            L.append('  %3d  %7.2f - %7.2f  %6.2f  %8s  %s  %s' % (g['n'], g['src_in'], g['src_out'], g['len'], clock(g['at']), g['what'],
                                                                 ('"%s"' % _clip(text[g['n']], 46)) if g['n'] in text else ''))
        if P['joins']:
            L.append('  join  plays at   leaves the film at  re-enters at  pause  placed by')
            for j in P['joins']:
                L.append('  %4d  %8s  %18.2f  %12.2f  %5.2f  %s / %s' % (j['n'], clock(j['at']), j['out'], j['in'], j['pause'], j['how'][0], j['how'][1]))
    if P['target_s']:
        L.append('  length %s (%.1f s) of %g s, %s; %d segment%s, %d join%s; pauses %s' % (
            clock(P['length_s']), P['length_s'], P['target_s'],
            ('headroom %.1f s' % P['headroom_s']) if P['headroom_s'] >= -OVER_S else ('OVER by %.1f s' % -P['headroom_s']),
            len(P['segments']), '' if len(P['segments']) == 1 else 's', len(P['joins']), '' if len(P['joins']) == 1 else 's',
            'measured on %s' % _rel(F['voice'], F['project']) if F['measured'] and F['voice'] else ('measured' if F['measured'] else 'estimated')))
    for lvl, tag in (('fail', 'FAIL'), ('warn', 'WARN'), ('note', 'note')):
        for f in P['findings']:
            if f['level'] == lvl:
                L.append('  %s  %s' % (tag, f['text']))
    for n in F['notes']:
        L.append('  note  ' + n)
    return L


# ------------------------------------------------------------------------------------------------ recipes: a first list
def propose(F, recipe, target=None):
    """A first keep list for a recipe, fitted under the target: the film's opening sentence, every required line and
    the closing sentence, then the first sentence of every phase, then the second, and so on up to the recipe's limit
    per phase, as long as the cut still fits. A starting point for an editor, not an edit.
    The close: a last sentence that leans on the one before it ("That is ...") keeps that one too; social, with one
    line per beat, takes the one before it instead. Social also leaves the film's opening out when it runs past six
    seconds, or when the film opens on a head fade: a cut for a feed starts on a picture. Sales drops a sentence that
    tells an earlier point again."""
    R = RECIPES[recipe]
    target = float(target or R['target_s'])
    sents, M = F['sents'], len(F['sents'])
    req = [p.lower() for p in (F['qa'].get('required_phrases') or []) if isinstance(p, str) and p.strip()]
    must = {M - 1} | ({0} if recipe != 'social' else set())
    if M > 1 and sents[M - 2]['phase'] == sents[M - 1]['phase'] and (re.findall(r'[^\W_]+', sents[M - 1]['text']) or [''])[0].lower() in OPENERS:
        must = (must - {M - 1} if R['per_phase'] == 1 else must) | {M - 2}
    for p in req:                                                     # the first sentence that says each required line
        hit = next((s['i'] for s in sents if p in s['text'].lower()), None)
        if hit is not None:
            must.add(hit)
    blocks = {s['phase'] for s in sents if not s['aligned']}          # phases that can only be kept whole
    keep = set(must)
    for s in sents:
        if s['phase'] in blocks and any(sents[i]['phase'] == s['phase'] for i in must):
            keep.add(s['i'])
    spec = lambda idx: {'target_s': target, 'recipe': recipe, 'keep': [{'phase': sents[i]['phase'], 'sentence': sents[i]['n']} for i in sorted(idx)]}

    def fits(idx):
        p = plan(F, spec(idx))
        return not failures(p, GATE_KINDS) and not (recipe == 'social' and any(
            (f['kind'] == 'recipe' and 'first sentence' in f['text']) or (f['kind'] == 'open' and f['level'] == 'warn') for f in p['findings']))
    depth = max(s['of'] for s in sents)
    for n in range(1, depth + 1):
        if R['per_phase'] and n > R['per_phase']:
            break
        for s in sents:
            if s['n'] != n or s['i'] in keep or s['phase'] in blocks:
                continue
            if R['per_phase'] and sum(1 for i in keep if sents[i]['phase'] == s['phase']) >= R['per_phase']:
                continue
            if recipe == 'sales' and _repeats(s, [sents[i] for i in sorted(keep) if i < s['i']], sents[-1]['phase']):
                continue
            if fits(keep | {s['i']}):
                keep.add(s['i'])
    if recipe == 'sales':                                             # a point told twice: the later telling goes
        for i in sorted(keep, reverse=True):
            if i not in must and _repeats(sents[i], [sents[j] for j in sorted(keep) if j < i], sents[-1]['phase']):
                keep.discard(i)
    out = spec(keep)
    for e in out['keep']:
        e['text'] = next(s['text'] for s in sents if s['phase'] == e['phase'] and s['n'] == e['sentence'])
    out['bed'] = True
    return out


# ------------------------------------------------------------------------------------------------ names
def cut_title(F, spec, name):
    """The title a cut is delivered under: the list's "title", else the film's delivery title and the cut's name.
    None for a project with no "delivery" block and no title in the list."""
    if isinstance(spec.get('title'), str) and spec['title'].strip():
        return ' '.join(spec['title'].split())
    d = F['cfg'].get('delivery') if isinstance(F['cfg'].get('delivery'), dict) else None
    if d and isinstance(d.get('title'), str) and d['title'].strip():
        return '%s %s' % (' '.join(d['title'].split()), name)
    return None


def output_path(F, spec, name):
    """Where the cut is written, relative to the project. Never the film's own file."""
    cfg = F['cfg']
    if isinstance(spec.get('output'), str) and spec['output'].strip():
        return spec['output'].strip().replace('\\', '/')
    film_stem = os.path.splitext(os.path.basename(str(cfg.get('output') or 'out/%s.mp4' % F['name'])))[0]
    if isinstance(cfg.get('delivery'), dict) and cut_title(F, spec, name):
        v = spec.get('version')
        v = int(v) if isinstance(v, int) and not isinstance(v, bool) and v > 0 else 1
        stem = re.sub(r'[^A-Za-z0-9]+', '_', re.sub(r'\s*\bv?\{v\}', '', cut_title(F, spec, name))).strip('_') or 'Film'
        return 'out/%s_DRAFT_v%d.mp4' % (stem, v)                     # the draft name tools/deliver.py expects
    return 'out/%s_%s.mp4' % (re.sub(r'_DRAFT_v\d+$', '', film_stem), name)


def cut_dir(project, name):
    return os.path.join(project, 'out', 'cuts', name)


def record_for(project, film):
    """(folder, record) of the cut-down whose output is `film`: out/cuts/<name>/ and its cut.json. (None, None) when
    `film` is not a cut this tool built."""
    project = os.path.abspath(project)
    want = os.path.normcase(os.path.abspath(film if os.path.isabs(str(film)) else os.path.join(project, film)))
    for rec_path in sorted(glob.glob(os.path.join(glob.escape(project), 'out', 'cuts', '*', 'cut.json'))):
        rec = _json(rec_path)
        if isinstance(rec, dict) and rec.get('output') and os.path.normcase(os.path.abspath(os.path.join(project, rec['output']))) == want:
            return os.path.dirname(rec_path), rec
    return None, None


def qa_report_for(project, film):
    """The QA report of a cut-down, given its film file: out/cuts/<name>/qa_report.json, or None. For tools/deliver.py
    and tools/release_check.py, which judge a film by its own report: the report in out/ is the long film's."""
    home, _ = record_for(project, film)
    rp = os.path.join(home, 'qa_report.json') if home else None
    return rp if rp and os.path.exists(rp) else None


def master_for(project, film):
    """The mastered sound of a cut-down, given its film file: out/cuts/<name>/master.wav (24 bit, -16 LUFS), or None.
    For tools/export.py: a preset of a cut takes its sound from here; out/master_<name>.wav is the long film's."""
    home, _ = record_for(project, film)
    wav = os.path.join(home, 'master.wav') if home else None
    return wav if wav and os.path.exists(wav) else None


def cut_state(project, film):
    """For tools/deliver.py and tools/release_check.py, which let a film through on its gates. None when `film` is not
    a cut-down of this project. Else (ok, sentence): the cut's own checks, run again now, because a report on file can
    be older than a new render of the film. The rows are written to out/cuts/<name>/qa_report.json as always."""
    home, rec = record_for(project, film)
    if rec is None:
        return None
    name = str(rec.get('cut') or os.path.basename(home))
    try:
        rows = check(os.path.abspath(project), name, log=lambda *a: None)
    except Exception as e:                                            # a check that cannot run has not passed
        return False, 'the cut-down "%s" could not be checked (%s): python tools/cutdown.py check %s' % (name, str(e)[:160] or type(e).__name__, name)
    failed = [r[0] for r in rows if not r[1]]
    if failed:
        return False, 'the cut-down "%s" fails %d of its %d checks (%s): python tools/cutdown.py check %s' % (name, len(failed), len(rows), ', '.join(failed), name)
    return True, '%d checks pass on the cut-down "%s", run now (python tools/cutdown.py check %s)' % (len(rows), name, name)


def _picture_sha(F):
    """sha256 of the clean picture, read once for a film dict."""
    if '_picture_sha' not in F:
        F['_picture_sha'] = _sha_file(F['picture']) if F['picture'] else None
    return F['_picture_sha']


def _signature(F, spec, sha=True):
    """What a build was made from: the list's own settings (its segments are in the record), the narration clock, the
    declared seams, and the clean picture: its size and time, and its sha256 for the day only the time has changed."""
    pic = os.stat(F['picture']) if F['picture'] else None
    V = settings(spec)[0]
    mine = {'bed': spec.get('bed', True), 'fade': V['fade'], 'open': V['open'], 'title': spec.get('title'), 'version': spec.get('version'),
            'output': spec.get('output')}
    return {'list': _sha_obj(mine), 'clock': _sha_obj([F['timing'], F['marks']]), 'seams': _sha_obj([F['windows'], F['cuts']]),
            'picture': [pic.st_size, pic.st_mtime_ns] if pic else None, 'picture_sha256': _picture_sha(F) if pic and sha else None}


def _changed(F, spec, rec):
    """What a built cut was made from that the project no longer holds, as the start of a sentence, or None. Asked
    when the plan still gives the segments the cut was built on: a new render of the picture, a narration voiced
    again on the same clock and a list whose own settings changed (bed, fade, title) all leave the segments as they were.
    A picture that was only written again (another time, the same size and the same bytes) has not changed."""
    sig = rec.get('signature') if isinstance(rec.get('signature'), dict) else None
    if not sig:
        return None
    now, was = _signature(F, spec, sha=False), sig.get('picture')
    if F['picture'] and isinstance(was, list) and len(was) == 2 and now['picture'] != was:
        if not (was[0] == now['picture'][0] and sig.get('picture_sha256') and sig['picture_sha256'] == _picture_sha(F)):
            return 'the film\'s picture was rendered again'
    if sig.get('clock') and sig['clock'] != now['clock']:
        return 'the narration was voiced again'
    if sig.get('list') and sig['list'] != now['list']:
        return 'the list\'s settings changed'
    return None


# ------------------------------------------------------------------------------------------------ build: picture
def _colour():
    """tools/colour.py, the one place that knows the delivery colour policy. Every video encode takes its filter and
    its encoder arguments from it."""
    try:
        if sys.path[:1] != [HERE]:
            sys.path.insert(0, HERE)                 # this folder first: the module named colour must be tools/colour.py, never an installed package
        COL = importlib.import_module('colour')
        if not (hasattr(COL, 'enc') and hasattr(COL, 'vf') and hasattr(COL, 'POLICY_ID')):
            raise ImportError('another module named colour was loaded before tools/colour.py')
        return COL
    except Exception as e:
        raise RuntimeError('tools/colour.py did not load (%s: %s): the cut cannot be encoded on the delivery colour policy'
                           % (type(e).__name__, str(e)[:80]))


def _cut_picture(F, segs, work, final, log):
    """The same frames as the list says, joined: one small encode per segment (fast seek, frame count exact), then a
    stream copy. Parts carry no B-frames, so each part's length is exactly its frames and the joins stay on the clock.
    Colour follows the delivery policy of tools/colour.py: a picture already on the policy is not converted, only
    tagged; a picture rendered before v5.3 is converted to it, so the cut reads the same in every player."""
    pv, fps = F['video'], F['fps']
    COL = _colour()
    try:
        vf = COL.vf('video', src=F['picture'])
    except ValueError as e:                                           # a picture the colour policy refuses (wide gamut), or one it cannot read
        raise RuntimeError(str(e))
    # The seek lands half a frame before the first frame of the segment, so that frame arrives half a frame late on
    # its own clock. Its time is set to zero here: the constant-rate output then has nothing to round.
    vf = 'setpts=PTS-STARTPTS,' + vf
    enc = ['-c:v', 'libx264', '-preset', 'medium' if final else 'veryfast', '-crf', '17' if final else '14', '-bf', '0'] + COL.enc()
    names = []
    for n, (k0, k1) in enumerate(segs):
        part = 'part_%03d.mp4' % n
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', '%.6f' % max(0.0, (k0 - 0.5) / fps), '-i', F['picture'], '-frames:v', str(k1 - k0), '-an',
              '-vf', vf] + enc + ['-r', pv['rate'], os.path.join(work, part)])
        names.append(part)
        if (n + 1) % 10 == 0:
            log('        %d of %d segments' % (n + 1, len(segs)))
    with open(os.path.join(work, 'parts.txt'), 'w', encoding='utf-8', newline='\n') as fh:      # each part's length stated exactly, as the renderer does
        fh.write(''.join("file '%s'\nduration %.6f\n" % (p, (k1 - k0) / fps) for p, (k0, k1) in zip(names, segs)))
    out = os.path.join(work, 'picture.mp4')
    _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', os.path.join(work, 'parts.txt'), '-c', 'copy', out])
    for p in names:
        os.remove(os.path.join(work, p))
    return out


def _frames_of(path, decode=False):
    """Frames of a video: the count in its header, or (decode=True) the frames a player really gets, which reads the
    whole file once. The steps of a build compare headers; the check of the finished cut decodes."""
    if not decode:
        pv = _probe_video(path)
        if pv is None:
            raise RuntimeError('%s could not be read' % os.path.basename(path))
        return pv['frames']
    r = _run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_frames', '-show_entries', 'stream=nb_read_frames', '-of', 'json', path], timeout=1800)
    return int(json.loads(r.stdout)['streams'][0]['nb_read_frames'])


# ------------------------------------------------------------------------------------------------ build: sound
def _cut_audio(src, segs, fps, end_s, last, dst, fade, chunk=24):
    """The list's segments from one audio file, each faded at a join, joined in list order: 48 kHz stereo, 24 bit.
    A mono file (the narration track) is put on both channels at its own level; a stereo stem passes unchanged."""
    pre = 'pan=stereo|FL=FL+FC|FR=FR+FC,aformat=sample_fmts=fltp:sample_rates=%d:channel_layouts=stereo,apad=whole_dur=%.6f' % (SR, end_s)
    parts = []
    for c in range(0, len(segs), chunk):
        group = segs[c:c + chunk]
        n = len(group)
        fc = ['[0:a]%s,asplit=%d%s' % (pre, n, ''.join('[a%d]' % i for i in range(n)))]
        for i, (k0, k1) in enumerate(group):
            s0, s1 = int(round(k0 * SR / fps)), int(round(k1 * SR / fps))
            f = (['afade=t=in:st=0:d=%.4f' % fade] if k0 > 0 else []) + (['afade=t=out:st=%.6f:d=%.4f' % (max(0.0, (s1 - s0) / float(SR) - fade), fade)] if k1 < last else [])
            fc.append('[a%d]atrim=start_sample=%d:end_sample=%d,asetpts=PTS-STARTPTS%s[s%d]' % (i, s0, s1, ''.join(',' + x for x in f), i))
        fc.append(''.join('[s%d]' % i for i in range(n)) + 'concat=n=%d:v=0:a=1[out]' % n)
        p = dst if len(segs) <= chunk else '%s.%02d.wav' % (dst, c // chunk)
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-filter_complex', ';'.join(fc), '-map', '[out]', '-c:a', 'pcm_s24le', '-ar', str(SR), p])
        parts.append(p)
    if len(parts) > 1:
        ins = [x for p in parts for x in ('-i', p)]
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y'] + ins + ['-filter_complex', ''.join('[%d:a]' % i for i in range(len(parts))) + 'concat=n=%d:v=0:a=1[out]' % len(parts),
                                                                   '-map', '[out]', '-c:a', 'pcm_s24le', '-ar', str(SR), dst])
        for p in parts:
            os.remove(p)
    return dst


def _audio_module(project, name):
    """audio/<name>.py of the project or of the plugin, or None (no numpy, or a project without the audio folder)."""
    for d in (os.path.join(project, 'audio'), os.path.normpath(os.path.join(HERE, '..', 'audio'))):
        if os.path.exists(os.path.join(d, name + '.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                return importlib.import_module(name)
            except Exception:
                return None
    return None


def bed_of(F, spec):
    """The bed a cut lays: {'path', 'db', 'fade_in', 'fade_out', 'offset'} or None. Raises CutError for a bed that is asked for and missing."""
    cfg, b = F['cfg'], spec.get('bed', True)
    if b is False or b is None:
        return None
    off = cfg.get('bed_offset')
    d = {'path': cfg.get('bed'), 'db': cfg.get('bed_db', -12.0), 'fade_in': cfg.get('bed_fade_in', 1.5), 'fade_out': cfg.get('bed_fade_out', 3.0),
         'offset': off if _num(off) else 0.0}
    if isinstance(b, str):
        d['path'] = b
    elif isinstance(b, dict):
        d.update({k: v for k, v in b.items() if k in d})
    elif b is not True:
        raise CutError('"bed" is true, false, a path, or {"path", "db", "fade_in", "fade_out", "offset"}')
    if not d['path']:
        return None                                                   # the film itself has no bed
    for k in ('db', 'fade_in', 'fade_out', 'offset'):
        if not _num(d[k]):
            raise CutError('the bed\'s "%s" is not a number' % k)
    path = os.path.join(F['project'], str(d['path']))
    if not os.path.exists(path):
        raise CutError('the bed %s is not in the project' % d['path'])
    return dict(d, path=path, rel=str(d['path']).replace('\\', '/'))


def effects_of(F):
    """The effects stem of the film: {'path', 'db'} or None."""
    cfg, name, project = F['cfg'], F['name'], F['project']
    s = cfg.get('sfx')
    if isinstance(s, dict) and s.get('auto'):
        p = os.path.join(project, 'out', 'sfx_%s.wav' % name)
        return {'path': p, 'db': 0.0} if os.path.exists(p) else None  # the bus gain is already in the stem
    if isinstance(s, str) and s:
        p = os.path.join(project, s)
        return {'path': p, 'db': float(cfg.get('sfx_db', -5.0)) if _num(cfg.get('sfx_db', -5.0)) else -5.0} if os.path.exists(p) else None
    return None


def _measure(path):
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', path, '-af', 'loudnorm=I=%.1f:TP=%.1f:LRA=11:print_format=json' % (LUFS_I, LUFS_TP),
                        '-f', 'null', '-'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3600)
    m = re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)
    if not m:
        raise RuntimeError('the loudness of %s could not be measured: %s' % (os.path.basename(path), r.stderr[-300:]))
    return json.loads(m[-1])


def _mix(F, P, voice, effects, bed, work, master):
    """Voice at unity, the effects on the same list, the bed laid once under the whole cut and ducked by the new
    voice; then the film's own two-stage master, written to `master`. Returns what was done."""
    cfg, T, project = F['cfg'], P['length_s'], F['project']
    CB, FXC = _audio_module(project, 'carve_bed'), _audio_module(project, 'fx_chain')
    fmt = 'aformat=sample_fmts=fltp:sample_rates=%d:channel_layouts=stereo' % SR
    buses = (cfg.get('fx') or {}).get('buses') if isinstance(cfg.get('fx'), dict) else None
    buses = buses if isinstance(buses, dict) else {}
    said = []

    def fx(bus, inp, outp):
        """The film's own chain for a bus (film.json "fx"), as a filter fragment, or None."""
        if not FXC or bus not in buses:
            return None
        try:
            _, chain = FXC.resolve_chain({'buses': buses}, bus, None)
            return FXC.chain_fragment(chain, bus, inp, outp) if chain else None
        except Exception:
            return None
    vfx, bfx, kfx = fx('voice', 'v0', 'v1'), (fx('bed', 'bed', 'bedf') if bed else None), (fx('sfx', 'k0', 'k') if effects else None)
    lost = [b for b, got in (('voice', vfx), ('bed', bfx if bed else True), ('sfx', kfx if effects else True)) if b in buses and not got]
    if lost:
        said.append('the film\'s %s chain%s (film.json "fx") could not be applied to the cut' % (', '.join(lost), '' if len(lost) == 1 else 's'))
    lra = float(cfg['loudness_range']) if _num(cfg.get('loudness_range')) and 1 <= cfg['loudness_range'] <= 50 else 11.0
    bed_label, env, carve = ('bedf' if bfx else 'bed'), None, None
    if bed and CB:
        mode = {True: 'dynamic', False: 'full'}.get(cfg.get('carve', True), cfg.get('carve'))
        try:
            if mode == 'envelope':                                    # the duck follows the kept sentences on the new clock
                spans = []
                for s in P['sentences']:
                    if s['at'][0] is None or s['at'][1] is None:
                        continue
                    if spans and s['at'][0] - spans[-1][1] < CB.ENV_MERGE_GAP_S:
                        spans[-1][1] = max(spans[-1][1], s['at'][1])
                    else:
                        spans.append([s['at'][0], s['at'][1]])
                env = CB.write_gain_wav(os.path.join(work, 'duck.wav'), CB.envelope_curve(spans, T, depth_db=float(cfg.get('duck_db', -10.0))))
            opts = cfg.get('carve_opts') if isinstance(cfg.get('carve_opts'), dict) else {}
            carve = CB.carve_fragment(voice, bed_label, 'vsc', 'b', mode=mode, gain_label='2:a' if env else None, json_out=None, verbose=False,
                                      bed_path=bed['path'], bed_gain_db=float(bed['db']), **opts)
            said.append('bed carved around the new voice (%s), as in the film' % mode)
        except Exception as e:                                        # an option the carve refuses must not stop the cut
            carve, env = None, None
            said.append('the film\'s carve could not be applied (%s: %s); the bed is ducked by a plain sidechain' % (type(e).__name__, str(e)[:60]))
    elif bed:
        said.append('bed ducked by a plain sidechain (audio/carve_bed.py did not load)')

    def mixdown(dest, pre_db=0.0, limit_db=None):
        ins, fc, n = ['-i', voice], [], 1
        if vfx:
            fc += ['[0:a]%s,apad=whole_dur=%.3f[v0]' % (fmt, T), vfx, '[v1]asplit=2[v][vsc]']
        else:
            fc.append('[0:a]%s,apad=whole_dur=%.3f,asplit=2[v][vsc]' % (fmt, T))
        mixes = ['[v]']
        if bed:
            fo = min(float(bed['fade_out']), max(0.0, T / 2.0))
            fi = min(float(bed['fade_in']), max(0.0, T / 2.0))
            ins += ['-ss', '%.3f' % float(bed['offset']), '-stream_loop', '-1', '-i', bed['path']]
            fc.append('[%d:a]%s,atrim=0:%.3f,asetpts=N/SR/TB,volume=%.1fdB,afade=t=in:st=0:d=%.2f,afade=t=out:st=%.3f:d=%.2f[bed]'
                      % (n, fmt, T, float(bed['db']), fi, max(0.0, T - fo), fo))
            n += 1
            if bfx:
                fc.append(bfx)
            if carve:
                if env:
                    ins += ['-i', env]; n += 1                         # input 2, the label the fragment was made with
                fc.append(carve)
            else:                                                     # both legs re-framed alike: an unaligned sidechain can hang ffmpeg
                align_ = getattr(CB, 'SC_ALIGN', None) or 'asetnsamples=n=1024:p=0'
                fc += ['[%s]%s[bda]' % (bed_label, align_), '[vsc]%s[vsca]' % align_,
                       '[bda][vsca]sidechaincompress=threshold=0.04:ratio=4:attack=20:release=500[b]']
            mixes.append('[b]')
        else:
            fc.append('[vsc]anullsink')
        if effects:
            ins += ['-i', effects['path']]
            fc.append('[%d:a]%s,volume=%.1fdB[%s]' % (n, fmt, effects['db'], 'k0' if kfx else 'k'))
            if kfx:
                fc.append(kfx)
            n += 1
            mixes.append('[k]')
        chain = ';'.join(fc) + ';' + ''.join(mixes) + 'amix=inputs=%d:duration=first:normalize=0:dropout_transition=0[m];[m]volume=%.2fdB' % (len(mixes), pre_db)
        if limit_db is not None:
            chain += ',alimiter=limit=%.5f:attack=5:release=80:level=false,atrim=start=%.6f,asetpts=PTS-STARTPTS' % (10 ** (limit_db / 20.0), LIMITER_LATENCY_S)
        chain += ',atrim=0:%.3f,asetpts=N/SR/TB[out]' % T
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y'] + ins + ['-filter_complex', chain, '-map', '[out]', '-c:a', 'pcm_s24le', '-ar', str(SR), dest])
    raw, mix = os.path.join(work, 'raw.wav'), os.path.join(work, 'mix.wav')
    mixdown(raw)
    raw_i = float(_measure(raw)['input_i'])
    pre, ceil = (LUFS_I + 0.45) - raw_i, LUFS_TP - 0.8
    mixdown(mix, pre_db=pre, limit_db=ceil)
    st = _measure(mix)
    af = ('loudnorm=I=%.1f:TP=%.1f:LRA=%.1f:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true:print_format=json'
          % (LUFS_I, LUFS_TP, lra, st['input_i'], st['input_tp'], st['input_lra'], st['input_thresh'], st['target_offset']))
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-y', '-i', mix, '-af', af, '-ar', str(SR), '-c:a', 'pcm_s24le', master],
                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3600)
    got = re.findall(r'\{[^{}]*"normalization_type"[\s\S]*?\}', r.stderr)
    if r.returncode != 0 or not got:
        raise RuntimeError('the master pass failed: %s' % r.stderr[-300:])
    rep = json.loads(got[-1])
    if rep['normalization_type'].lower() != 'linear':
        raise RuntimeError('REFUSING: loudnorm fell back to %s. Lower the bed ("bed": {"db": ...}) and build again' % rep['normalization_type'])
    for p in (raw, mix):
        os.remove(p)
    return {'raw_lufs': round(raw_i, 2), 'pre_db': round(pre, 2), 'type': rep['normalization_type'], 'out_i': float(rep['output_i']),
            'out_tp': float(rep['output_tp']), 'notes': said}


# ------------------------------------------------------------------------------------------------ build: captions
def _wrap(text, width=42):
    """Lines of at most `width` characters. Two lines are made as even as the words allow, so no line is one word."""
    words = text.split()
    text = ' '.join(words)
    if len(text) <= width or len(words) < 2:
        return [text] if text else []
    even = [(abs(len(' '.join(words[:k])) - len(' '.join(words[k:]))), k) for k in range(1, len(words))
            if len(' '.join(words[:k])) <= width and len(' '.join(words[k:])) <= width]
    if even:
        k = min(even)[1]
        return [' '.join(words[:k]), ' '.join(words[k:])]
    lines, cur = [], ''
    for w in words:
        if cur and len(cur) + 1 + len(w) > width:
            lines.append(cur); cur = w
        else:
            cur = (cur + ' ' + w) if cur else w
    return lines + ([cur] if cur else [])


def _pieces(text, limit=84):
    """A text of more than `limit` characters as the fewest pieces that fit, cut between words and as even as they allow."""
    words = text.split()
    text = ' '.join(words)
    if len(text) <= limit:
        return [text] if text else []
    k = -(-len(text) // limit)
    ends, pos = [], 0
    for w in words:
        pos += len(w) + 1
        ends.append(pos - 1)
    out, start = [], 0
    for i in range(1, k):
        want = len(text) * i / float(k)
        cut = min(range(start + 1, len(words)), key=lambda j: abs(ends[j - 1] - want), default=None)
        if cut is None:
            break
        out.append(' '.join(words[start:cut])); start = cut
    out.append(' '.join(words[start:]))
    return out if all(len(p) <= limit for p in out) else [' '.join(x) for x in _halves(words)]


def cut_groups(P, doc):
    """The film's caption groups (out/caption_groups.json) on the cut's clock, as a document the caption tools read
    like the film's own. A group whose words are all kept moves as it is, with its own lines. A group the list cuts
    in two becomes one group for each kept part, its lines made again from its display words. Groups of sentences
    that were cut are left out. One group is on screen at a time."""
    segs, out = P['segments'], []
    for g in doc.get('groups') or []:
        if not isinstance(g, dict) or not isinstance(g.get('words'), list) or not g['words']:
            continue
        by = {}
        for w in g['words']:
            sg = next((s for s in segs if s['src_in'] - 1e-6 <= float(w['start']) < s['src_out']), None) if isinstance(w, dict) and _num(w.get('start')) else None
            if sg:
                by.setdefault(sg['n'], []).append(w)
        for k, n in enumerate(sorted(by)):
            sg, ws = segs[n - 1], by[n]
            move = sg['at'] - sg['src_in']
            whole = len(ws) == len(g['words'])
            end_of = lambda w: float(w['end']) if _num(w.get('end')) else float(w['start']) + 0.3
            a = float(g['in']) if whole and _num(g.get('in')) else float(ws[0]['start']) - 0.08
            b = float(g['out']) if whole and _num(g.get('out')) else end_of(ws[-1]) + 0.6
            a, b = max(a, sg['src_in']), min(b, sg['src_out'])
            lines = [str(x) for x in g['lines']] if whole and isinstance(g.get('lines'), list) and g['lines'] else \
                _wrap(' '.join(str(w.get('display') or w.get('w') or '') for w in ws))
            new = dict(g, id='%s%s' % (g.get('id', 'cg'), '' if len(by) == 1 else '.%d' % (k + 1)), lines=lines,
                       words=[dict(w, start=round(float(w['start']) + move, 3), end=round(min(end_of(w), sg['src_out']) + move, 3)) for w in ws])
            new['text'] = g.get('text', ' '.join(lines)) if whole else ' '.join(lines)
            new['in'], new['out'] = round(a + move, 3), round(b + move, 3)
            out.append(new)
    out.sort(key=lambda g: g['in'])
    kept, prev = [], 0.0
    for g in out:
        if g.get('fate') == 'drop':                                   # never drawn: it rides along and holds no place
            kept.append(g); continue
        g['in'] = round(min(max(g['in'], prev), g['words'][0]['start']), 3)
        g['out'] = round(min(g['out'], P['length_s']), 3)
        if g['out'] - g['in'] >= 0.05:
            kept.append(g); prev = g['out'] + 0.02
    return dict(doc, groups=kept, total=P['length_s'], end=P['length_s'])


def cut_cues(F, P, groups=None):
    """[(start, end, text)] on the cut's clock. From the film's own caption groups when there are any (the same display
    words the lane draws), else one cue per kept sentence, a long sentence shared out by its characters."""
    segs, cues = P['segments'], []
    if isinstance(groups, dict) and isinstance(groups.get('groups'), list):
        cues = [(g['in'], g['out'], '\n'.join(g['lines'])) for g in cut_groups(P, groups)['groups'] if g.get('fate') != 'drop']
    else:
        for s in P['sentences']:
            a, b = s['at']
            if a is None or b is None:
                continue
            sg = segs[s['segment'] - 1]
            a, b = max(sg['at'], a - 0.08), min(sg['at'] + sg['len'], b + 0.35)
            chunks, cur = [], ''
            for piece in re.split(r'(?<=[,;:—–])\s+', s['text']):
                for part in _pieces(piece):
                    if cur and len(cur) + 1 + len(part) > 84:
                        chunks.append(cur); cur = part
                    else:
                        cur = (cur + ' ' + part) if cur else part
            chunks += [cur] if cur else []
            total, t = float(sum(len(c) for c in chunks)) or 1.0, a
            for c in chunks:
                d = (b - a) * len(c) / total
                cues.append((t, t + d, '\n'.join(_wrap(c)))); t += d
    cues.sort(key=lambda c: c[0])
    out, prev = [], 0.0
    for a, b, text in cues:
        a, b = max(a, prev), min(b, P['length_s'])
        if b - a >= 0.05 and text.strip():
            out.append((round(a, 3), round(b, 3), text)); prev = b + 0.02
    return out


def _halves(words):
    """A long run of words split into pieces of at most 84 characters."""
    out, cur = [], []
    for w in words:
        if cur and len(' '.join(cur + [w])) > 84:
            out.append(cur); cur = [w]
        else:
            cur.append(w)
    return out + ([cur] if cur else [])


def _ts(x, sep=','):
    ms = int(round(max(0.0, float(x)) * 1000))
    return '%02d:%02d:%02d%s%03d' % (ms // 3600000, ms % 3600000 // 60000, ms % 60000 // 1000, sep, ms % 1000)


def write_captions(cues, srt, vtt=None):
    with open(srt, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write('\n'.join('%d\n%s --> %s\n%s\n' % (i + 1, _ts(a), _ts(b), t) for i, (a, b, t) in enumerate(cues)))
    if vtt:
        with open(vtt, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write('WEBVTT\n\n' + '\n'.join('%d\n%s --> %s\n%s\n' % (i + 1, _ts(a, '.'), _ts(b, '.'), t) for i, (a, b, t) in enumerate(cues)))


# ------------------------------------------------------------------------------------------------ build
def _credit(project):
    """credit.py of the project or of the plugin, or None: not there, or it did not load (it draws with Pillow).
    Beside this tool it is one folder up in a project (tools/ sits in the project) and two up in the plugin."""
    for d in (project, os.path.normpath(os.path.join(HERE, '..')), os.path.normpath(os.path.join(HERE, '..', '..'))):
        if os.path.exists(os.path.join(d, 'credit.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                return importlib.import_module('credit')
            except Exception:
                return None
    return None


def _sheet(film, joins, fps, dest):
    """The frame before and the frame after every join, in join order, six frames (three joins) to a row."""
    if not joins:
        return None
    want = sorted({f for j in joins for f in (j['frame'] - 1, j['frame'])})
    expr = '+'.join('eq(n\\,%d)' % f for f in want)
    rows = (len(want) + 5) // 6
    err = None
    for sync in (['-fps_mode', 'passthrough'], ['-vsync', '0']):      # the second spelling is for an ffmpeg older than 5.1
        try:
            _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', film, '-an', '-vf', "select='%s',scale=320:-2,tile=6x%d:padding=4:margin=4" % (expr, rows),
                  '-frames:v', '1'] + sync + ['-q:v', '3', dest])
            return dest
        except RuntimeError as e:
            err = e
    raise err


def build(project, name, force=False, sheet=True, keep_work=False, log=print):
    """Cut, mix, master, credit, captions, check. Returns the exit code."""
    F = load_film(project)
    spec = read_spec(os.path.join(F['project'], 'cuts', name + '.json'))
    P = plan(F, spec, name)
    for line in render(P, F):
        log(line)
    bad = failures(P)
    if bad and not force:
        log('NOT BUILT: the plan has %d finding%s that would fail the cut. Put the list right, or pass --force to build it for a look.'
            % (len(bad), '' if len(bad) == 1 else 's'))
        return 1
    if not P['segments']:
        raise CutError('the list resolves to no segment')
    if not F['picture']:
        raise CutError('the clean picture out/seg_%s.mp4 is missing: build the film (python build_film.py) before it is cut' % F['name'])
    if not F['voice']:
        raise CutError('out/stem_vo_%s.wav and vo_%s.mp3 are both missing: build the film before it is cut' % (F['name'], F['name']))
    cfg, fps = F['cfg'], F['fps']
    out_rel = output_path(F, spec, name)
    out = os.path.join(F['project'], out_rel)
    film_rel = str(cfg.get('output') or 'out/%s.mp4' % F['name']).replace('\\', '/')
    taken = {os.path.normcase(os.path.abspath(p)) for p in (os.path.join(F['project'], film_rel), F['picture'], F['voice'])}
    if os.path.normcase(os.path.abspath(out)) in taken:
        raise CutError('the cut would be written over %s: give the list an "output" of its own' % out_rel)
    film_stem = os.path.splitext(os.path.basename(film_rel))[0]
    if os.path.normcase(os.path.basename(out_rel)) in {os.path.normcase('%s_%s.mp4' % (film_stem, p)) for p in EXPORT_NAMES}:
        raise CutError('%s is the name tools/export.py gives the film\'s own export of that preset, and each tool would write over the other\'s file: '
                       'name the cut otherwise, or give the list an "output" of its own' % out_rel)
    home = cut_dir(F['project'], name)
    prior = _json(os.path.join(home, 'cut.json'))
    mine = isinstance(prior, dict) and isinstance(prior.get('output'), str) and \
        os.path.normcase(os.path.abspath(os.path.join(F['project'], prior['output']))) == os.path.normcase(os.path.abspath(out))
    if os.path.exists(out) and not mine:                              # an export of the film, a recording, a file of another tool
        raise CutError('%s is already there and is not on record as an earlier build of this cut: another tool wrote it, or out/cuts/%s/cut.json '
                       'is gone. Give the list an "output" of its own, or remove the file' % (out_rel, name))
    bed, effects = bed_of(F, spec), effects_of(F)
    credit_on = cfg.get('creator_credit', True) is not False
    CR = _credit(F['project'])
    if CR is None and credit_on:
        raise CutError('credit.py is not in the project or beside the plugin scripts, or it did not load (it needs Pillow), and film.json asks for the credit')
    work = os.path.join(home, 'work')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work, exist_ok=True)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    segs = [(g['k0'], g['k1']) for g in P['segments']]
    T, replaced = P['length_s'], False
    try:
        log('  [1/5] picture   %d segment%s, %d frames' % (len(segs), '' if len(segs) == 1 else 's', P['frames']))
        pic = _cut_picture(F, segs, work, not credit_on, log)
        got = _frames_of(pic)
        if got != P['frames']:
            raise RuntimeError('the cut picture has %d frames and the plan has %d' % (got, P['frames']))
        log('  [2/5] sound     voice%s on the same list, %g ms fade at every join' % (' and effects' if effects else '', P['fade'] * 1000))
        voice = _cut_audio(F['voice'], segs, fps, F['end'], F['frames'], os.path.join(work, 'voice.wav'), P['fade'])
        fx_cut = dict(effects, path=_cut_audio(effects['path'], segs, fps, F['end'], F['frames'], os.path.join(work, 'effects.wav'), P['fade'])) if effects else None
        log('  [3/5] mix       %s' % ('bed %s at %.1f dB, laid once under %s' % (bed['rel'], float(bed['db']), clock(T)) if bed else 'no bed'))
        master = os.path.join(work, 'master.wav')
        loud = _mix(F, P, voice, fx_cut, bed, work, master)
        for n in loud['notes']:
            log('        ' + n)
        log('        master %s, I %.2f LUFS, TP %.2f dBTP' % (loud['type'], loud['out_i'], loud['out_tp']))
        log('  [4/5] mux%s' % (', credit' if credit_on else ' (credit off in film.json)'))
        pre = os.path.join(work, 'pre.mp4')
        _run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', pic, '-i', master, '-map', '0:v:0', '-map', '1:a:0', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '256k',
              '-ar', str(SR), '-ac', '2', '-t', '%.6f' % T, '-metadata', 'comment=cut-down of a finished film, %g fps' % fps, '-movflags', '+faststart', pre])
        if _frames_of(pre) != P['frames']:
            raise RuntimeError('the mux changed the frame count of the cut')
        os.remove(pic)
        if os.path.exists(out):
            os.remove(out)                                            # a player that has it open stops the build here: the earlier cut and its record stay
        replaced = True                                               # from here on an earlier build of this cut is gone
        kept = os.path.join(home, 'master.wav')                       # kept: an export of the cut is made from it, never from the film's master
        os.replace(master, kept)
        master = kept
        if credit_on:
            said = io.StringIO()                                      # credit.py prints its own receipt, with the full path: pass on the fact
            with contextlib.redirect_stdout(said):
                CR.stamp(pre, out)
            receipt = said.getvalue().strip().split('  ->  ')[0]
            if receipt:
                log('        ' + receipt)
            if _frames_of(out) != P['frames']:
                raise RuntimeError('the credit stamp changed the frame count of the cut')
        else:
            os.replace(pre, out)
        log('  [5/5] captions, record, checks')
        base = os.path.splitext(out)[0]
        film_base = os.path.splitext(os.path.join(F['project'], film_rel))[0]
        cap = cfg.get('captions') if isinstance(cfg.get('captions'), dict) else {}
        groups = _json(os.path.join(F['project'], 'out', 'caption_groups.json'))
        cues = cut_cues(F, P, groups)
        vtt = (base + '.vtt') if (cap.get('vtt') or os.path.exists(film_base + '.vtt')) else None
        ass = None
        for stale in (base + '.ass', base + '.vtt'):                  # sidecars of an earlier build of this cut
            if os.path.exists(stale):
                os.remove(stale)
        if isinstance(groups, dict) and isinstance(groups.get('groups'), list):
            gpath = os.path.join(home, 'caption_groups.json')         # the film's groups on the cut's clock, for the caption tools
            with open(gpath, 'w', encoding='utf-8', newline='\n') as fh:
                json.dump(cut_groups(P, groups), fh, indent=1, ensure_ascii=False); fh.write('\n')
            tool = os.path.join(HERE, 'captions_ass.py')
            if cap.get('ass') and os.path.exists(tool) and not cap.get('translation'):
                try:                                                  # the film's own word-timed sidecar, for the cut
                    r = subprocess.run([sys.executable, tool, gpath, '--out', base + '.ass', '--srt', base + '.srt'] + (['--vtt', vtt] if vtt else []),
                                       capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=600)
                    if r.returncode in (0, 1) and os.path.exists(base + '.ass') and os.path.exists(base + '.srt'):
                        ass = base + '.ass'
                except (OSError, subprocess.TimeoutExpired):
                    ass = None
                if not ass:
                    log('        tools/captions_ass.py did not write the word-timed sidecar: the cut gets .srt%s only' % (' and .vtt' if vtt else ''))
            if cap.get('translation'):
                log('        the translated captions are not carried over: the cut\'s sidecars are in the language of the narration')
        if not ass:
            write_captions(cues, base + '.srt', vtt)
        sheet_path = None
        if sheet:
            try:
                sheet_path = _sheet(out, P['joins'], fps, os.path.join(home, 'joins.jpg'))
            except RuntimeError as e:
                log('        the join sheet was not written (%s)' % str(e)[:100])
        rec = {'cut': name, 'title': cut_title(F, spec, name), 'recipe': P['recipe'], 'target_s': P['target_s'], 'length_s': T, 'frames': P['frames'], 'fps': fps,
               'open': P['open'],
               'film': film_rel, 'output': out_rel, 'sha256': _sha_file(out), 'built': datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
               'picture': _rel(F['picture'], F['project']), 'voice': _rel(F['voice'], F['project']),
               'effects': _rel(effects['path'], F['project']) if effects else None, 'bed': bed['rel'] if bed else None,
               'credit': 'on' if credit_on else 'off', 'signature': _signature(F, spec),
               'segments': [{k: g[k] for k in ('n', 'k0', 'k1', 'src_in', 'src_out', 'at', 'len', 'what', 'how')} for g in P['segments']],
               'joins': P['joins'], 'sentences': P['sentences'], 'loudness': {k: loud[k] for k in ('raw_lufs', 'pre_db', 'type', 'out_i', 'out_tp')},
               'mix_notes': loud['notes'], 'master': _rel(master, F['project']),
               'captions': {'srt': _rel(base + '.srt', F['project']), 'vtt': _rel(vtt, F['project']) if vtt else None,
                            'ass': _rel(ass, F['project']) if ass else None, 'cues': len(cues)},
               'sheet': _rel(sheet_path, F['project']) if sheet_path else None, 'forced': bool(bad),
               'findings': [f for f in P['findings'] if f['level'] != 'note']}
        with open(os.path.join(home, 'cut.json'), 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(rec, fh, indent=1, ensure_ascii=False); fh.write('\n')
        _ledger(F, rec, bed)
    except (RuntimeError, OSError, subprocess.CalledProcessError) as e:      # a step that failed: say which, leave no half-made record
        log('STOPPED: %s' % (str(e)[:400] or type(e).__name__))
        if isinstance(e, PermissionError):
            log('         if a player has %s open, close it and build again' % out_rel)
        gone = [os.path.join(home, f) for f in ('cut.json', 'qa_report.json', 'master.wav', 'joins.jpg')] + \
               [out] + [os.path.splitext(out)[0] + e for e in ('.srt', '.vtt', '.ass')]
        for p in (gone if replaced else ()):                          # the build that was just replaced is gone: its record, master, sheet
            try:                                                      # and captions go with it, and so does a half-written cut
                if os.path.exists(p):
                    os.remove(p)
            except OSError:
                pass
        if not keep_work:
            shutil.rmtree(work, ignore_errors=True)
        return 1
    if not keep_work:
        shutil.rmtree(work, ignore_errors=True)
    rows = check(F['project'], name, F=F, log=log)
    failed = [r[0] for r in rows if not r[1]]
    log('\n%s  %s  %s (%.1f s)%s' % ('CUT BUILT' if not failed else 'CUT BUILT, CHECKS FAIL: ' + ', '.join(failed), out_rel, clock(T), T,
                                    ('  joins: ' + _rel(os.path.join(home, 'joins.jpg'), F['project'])) if sheet_path else ''))
    if not failed:
        log('next: look at every pair on the join sheet and listen to the cut once; then it is released like any film:')
        log('  python tools/release_check.py --film %s' % out_rel)
        log('  python tools/deliver.py --film %s --title "%s" --approved-by "<the owner\'s words>"' % (out_rel, cut_title(F, spec, name) or '<the cut\'s title>'))
    return 1 if failed else 0


def _ledger(F, rec, bed):
    """One deliverable record in the media ledger when the project keeps one; the bed is marked as used by the cut."""
    try:
        LG = importlib.import_module('ledger')
        L = LG.Ledger(F['project'], F['cfg'].get('ledger') or LG.LEDGER_FILE)
        if not L.exists():
            return
        if bed and bed['rel'] not in L.current():
            L.add(bed['rel'])
        if bed:
            L.mark_used(bed['rel'], rec['output'])
        L.add(rec['output'], kind='deliverable', description='cut-down %s of %s' % (rec['cut'], os.path.basename(rec['film'])), added_by='cutdown.py',
              source={'kind': 'derived', 'provider': 'tools/cutdown.py', 'preset': 'cutdown', 'from': rec['film'], 'lufs_target': LUFS_I,
                      'lufs': rec['loudness']['out_i'], 'tp': rec['loudness']['out_tp']}, force=True)
    except Exception:
        pass                                                          # the ledger is a record, not a condition of the cut


# ------------------------------------------------------------------------------------------------ checks
def source_state(F):
    """(ok, sentence): did the film this cut is made from pass its gates? The picture and the voice of a cut are the
    film's own, so the film's QA report stands for them; the cut's own rows cover what cutting adds."""
    project, cfg = F['project'], F['cfg']
    film_rel = str(cfg.get('output') or 'out/%s.mp4' % F['name']).replace('\\', '/')
    film = os.path.join(project, film_rel)
    rp = os.path.join(project, 'out', 'qa_report.json')
    rep = _json(rp)
    sent = [d for d in ((_json(os.path.join(project, 'out', 'delivery.json'), {}) or {}).get('deliveries') or []) if isinstance(d, dict)]
    done = next((d for d in reversed(sent) if d.get('draft') == os.path.basename(film_rel)), None)
    if not isinstance(rep, dict):
        if done:
            return True, 'the film was delivered on %s; its QA report is no longer in out/' % str(done.get('date'))[:10]
        return False, 'there is no QA report for the film (out/qa_report.json): run python qa_film.py on it before it is cut'
    rep_film = str(rep.get('film', '')).replace('\\', '/')
    if rep_film != film_rel:
        # after a delivery film.json may already name the next draft: the picture in out/ is still the delivered film's
        done = next((d for d in reversed(sent) if rep_film and d.get('draft') == os.path.basename(rep_film)), None)
        if not done:
            return False, 'the QA report on file is for %s, not for %s, the film this cut is made from' % (rep_film or 'another file', film_rel)
        film_rel, film = rep_film, os.path.join(project, rep_film)
    failing = [x for x in (rep.get('failed') or []) if x != GATE_NAME]      # that row judges the lists in cuts/, not the film; a cut has its own
    if failing:
        return False, 'the film fails %d gate%s (%s): a cut carries the same picture and voice' % (
            len(failing), '' if len(failing) == 1 else 's', ', '.join(str(x) for x in failing[:6]))
    if rep.get('profile') not in (None, 'full'):
        return False, 'the film\'s QA report is a "%s" profile run: run python qa_film.py with the full profile' % rep.get('profile')
    if F['picture'] and os.path.getmtime(F['picture']) > os.path.getmtime(rp) + 2:
        return False, 'the clean picture is newer than the film\'s QA report: the gates ran on an earlier render'
    if os.path.exists(film) and os.path.getmtime(rp) + 2 < os.path.getmtime(film):
        return False, 'the film\'s QA report is older than the film: run python qa_film.py again'
    n = len([g for g in rep.get('gates') or [] if not (isinstance(g, dict) and g.get('name') == GATE_NAME and g.get('ok') is False)])
    return True, '%d gate%s on %s%s' % (n, ' passes' if n == 1 else 's pass', film_rel, (', delivered %s' % str(done.get('date'))[:10]) if done else '')


def joins_row(F, spec, name, P=None, strict=False, pv=None):
    """(ok, detail, plan) for the row 'cutdown joins' of one list: no join where the voice sounds, none inside a
    declared seam window, the length within the target. A built cut is also judged by its own file. `strict` is the
    cut's own check: the file has to be the one this list describes, byte for byte the one that was built, and built
    from the picture and the narration the project holds now. The film's row says the same as a `warn:`."""
    P = P or plan(F, spec, name)
    bad = failures(P, GATE_KINDS)
    notes = []
    rec = _json(os.path.join(cut_dir(F['project'], name), 'cut.json'))
    out = os.path.join(F['project'], rec['output']) if isinstance(rec, dict) and rec.get('output') else None
    if out and os.path.exists(out):
        pv = pv or _probe_video(out)
        if pv and P['target_s'] and pv['dur'] > P['target_s'] + OVER_S + 0.1:
            bad.append({'kind': 'length', 'text': 'the built cut %s runs %.1f s, over its target of %g s' % (rec['output'], pv['dur'], P['target_s'])})
        built = [(g.get('k0'), g.get('k1')) for g in rec.get('segments') or [] if isinstance(g, dict)]
        same = [(g['k0'], g['k1']) for g in P['segments']] == built
        changed = _changed(F, spec, rec) if same else None            # the same segments, cut from another render or another take
        if not same:
            stale = verify([(a, b) for a, b in built if _num(a) and _num(b)], F, P['fade'])
            if any(f['level'] == 'fail' for f in stale):
                bad.append({'kind': 'word', 'text': 'the built cut %s was cut from an earlier narration or list and its joins no longer sit in '
                                                    'pauses: build it again' % rec['output']})
            else:
                changed = 'the list or the film changed'
        if changed and strict:
            bad.append({'kind': 'spec', 'text': '%s since this file was built, so it is not the cut the list describes: build it again' % changed})
        elif changed:
            notes.append('%s since %s was built: build it again' % (changed, rec['output']))
        elif same and strict and rec.get('sha256') != _sha_file(out):
            bad.append({'kind': 'spec', 'text': '%s is not the file this tool built (its sha256 differs from the record)' % rec['output']})
    if not F['measured']:
        notes.append('pauses estimated, not measured')
    if bad:
        return False, '%s: %s' % (name, '; '.join(_clip(f['text'], 150) for f in bad[:3]) + (' (+%d more)' % (len(bad) - 3) if len(bad) > 3 else '')), P
    return True, '%s %s of %g s, %d join%s in pauses%s%s' % (name, clock(P['length_s']), P['target_s'], len(P['joins']), '' if len(P['joins']) == 1 else 's',
                                                           ', built' if out and os.path.exists(out) else '',
                                                           ('; warn: ' + '; '.join(notes)) if notes else ''), P


def gate_row(project, ctx=None):
    """(ok, detail) for the QA row 'cutdown joins' over every list in cuts/. No list: not configured."""
    project = os.path.abspath(project)
    files = spec_files(project)
    if not files:
        return True, 'not configured - skipped (no cuts/*.json)'
    try:
        # on a second-language run (qa_film.py --variant) ctx['phases'] is the variant's script, while load_film() takes the
        # clock, the word marks and the cut lists of the source film from film.json: read the source script as well
        F = load_film(project, phases=None if (ctx or {}).get('variant') else (ctx or {}).get('phases'))
    except CutError as e:
        return False, 'cuts/ holds %d list%s and %s' % (len(files), '' if len(files) == 1 else 's', e)
    if not F['voice']:                                                # configured, and what the row measures is not there
        return False, ('cuts/ holds %d list%s and the narration sound is missing (out/stem_vo_%s.wav or vo_%s.mp3): whether a join sits in a '
                       'pause cannot be judged' % (len(files), '' if len(files) == 1 else 's', F['name'], F['name']))
    oks, parts, full = [], [], {}
    for path in files:
        name = os.path.splitext(os.path.basename(path))[0]
        if not NAME_RE.fullmatch(name):                               # a list no command can plan, build or check has not been judged
            ok, detail = False, ('%s: a list is named with letters, digits and hyphens, so that the commands can address it. Rename cuts/%s, or park it as _%s'
                                 % (name, os.path.basename(path), os.path.basename(path)))
            full[name] = {'ok': False, 'error': detail}
            oks.append(ok); parts.append(detail)
            continue
        try:
            ok, detail, P = joins_row(F, read_spec(path), name)
            full[name] = {'ok': ok, 'length_s': P['length_s'], 'target_s': P['target_s'], 'joins': P['joins'], 'findings': P['findings']}
        except CutError as e:
            ok, detail = False, '%s: %s' % (name, e)
            full[name] = {'ok': False, 'error': str(e)}
        oks.append(ok); parts.append(detail)
    try:                                                              # every finding in full, like the other gates
        os.makedirs(os.path.join(project, 'out', 'qa'), exist_ok=True)
        with open(os.path.join(project, 'out', 'qa', 'cutdown_joins.json'), 'w', encoding='utf-8', newline='\n') as fh:
            json.dump(full, fh, indent=1, ensure_ascii=False); fh.write('\n')
    except OSError:
        pass
    failed = [p for p, ok in zip(parts, oks) if not ok]
    if failed:                                                        # a voice with room tone fails every join: say what to change first
        hint = ('fewer than half of the pauses were found in the voice at %g dB; a recorded voice with room tone needs a higher '
                'qa.json "cutdown": {"silence_db"} | ' % F['silence_db']) if F.get('few_pauses') else ''
        return False, (hint + ' | '.join(failed))[:600]
    return True, ('%d list%s: ' % (len(parts), '' if len(parts) == 1 else 's') + ' | '.join(parts))[:600]


def captions_row(project, name, rec):
    """(ok, detail) for the row 'captions' of a built cut: its .srt is there and holds a cue, the cues are in order
    and none ends after the cut. One caption file with no cue passes: that of a cut whose kept sentences all belong
    to phases the film drops from its lane (out/caption_groups.json). The film shows none of those lines on purpose,
    so the cut has none to show; the detail says so and names the command that writes every kept line from the
    cut's own groups file. In every other case no cue fails: a film with no lane gives a cue for each kept sentence,
    and a kept sentence of a phase the lane shows gives one too."""
    srt = os.path.splitext(os.path.join(project, rec['output']))[0] + '.srt'
    if not os.path.exists(srt):
        return False, 'missing ' + _rel(srt, project)
    ts = re.findall(r'(\d\d):(\d\d):(\d\d),(\d\d\d) --> (\d\d):(\d\d):(\d\d),(\d\d\d)', open(srt, encoding='utf-8').read())
    secs = [(int(a) * 3600 + int(b) * 60 + int(c) + int(d) / 1000.0, int(e) * 3600 + int(f) * 60 + int(g) + int(h) / 1000.0) for a, b, c, d, e, f, g, h in ts]
    okc = bool(secs) and all(secs[k][1] <= secs[k + 1][0] + 0.001 for k in range(len(secs) - 1)) and secs[-1][1] <= rec.get('length_s', 0) + 0.05
    if not secs:
        lane = _json(os.path.join(project, 'out', 'caption_groups.json'))
        groups = [g for g in lane['groups'] if isinstance(g, dict)] if isinstance(lane, dict) and isinstance(lane.get('groups'), list) else []
        gone = {str(g.get('phase')) for g in groups if g.get('fate') == 'drop'} - {str(g.get('phase')) for g in groups if g.get('fate') != 'drop'}
        kept = {str(s.get('phase')) for s in rec.get('sentences') or [] if isinstance(s, dict)}
        mine = os.path.join(cut_dir(project, name), 'caption_groups.json')      # the film's groups on the cut's clock, the dropped ones too
        own = _json(mine)                                                       # the command below reads it: gone, unreadable or empty, it has nothing to write
        if kept and kept <= gone and isinstance(own, dict) and isinstance(own.get('groups'), list) and own['groups']:
            arg = lambda p: '"%s"' % p if re.search(r'[^\w./-]', p) else p      # a path with a space in it is quoted, so the command runs as printed
            return True, ('0 cues: the film drops every phase this cut keeps from its lane (python tools/captions_srt.py %s %s --all writes every kept line)'
                          % (arg(_rel(mine, project)), arg(_rel(os.path.splitext(srt)[0] + '.all.srt', project))))
    return okc, '%d cues on the cut\'s clock' % len(secs)


def check(project, name, F=None, log=print):
    """The checks on a built cut: [(row, ok, detail)], also written to out/cuts/<name>/qa_report.json in the shape of
    the film's own QA report."""
    F = F or load_film(project)
    project = F['project']
    home = cut_dir(project, name)
    spec = read_spec(os.path.join(project, 'cuts', name + '.json'))
    rec = _json(os.path.join(home, 'cut.json'))
    if not isinstance(rec, dict) or not rec.get('output'):
        raise CutError('%s has not been built: python tools/cutdown.py build %s' % (name, name))
    out = os.path.join(project, rec['output'])
    if not os.path.exists(out):
        raise CutError('the built cut %s is no longer there (delivered, or deleted): build it again to check it' % rec['output'])
    cfg = F['cfg']
    P = plan(F, spec, name)
    rows = []
    rows.append(('source film',) + source_state(F))
    pv, src = _probe_video(out), F['video']
    ok, detail, _ = joins_row(F, spec, name, P, strict=True, pv=pv)
    rows.append((GATE_NAME, ok, detail))
    if pv is None:
        rows.append(('container', False, 'the cut could not be read'))
    else:
        want = '%dx%d %s' % (src['w'], src['h'], src['rate']) if src else None
        got = '%dx%d %s' % (pv['w'], pv['h'], pv['rate'])
        rows.append(('container', pv['cfr'] and (want is None or got == want), '%s%s%s' % (got, '' if pv['cfr'] else ', not a constant frame rate',
                                                                                         '' if want in (None, got) else ' (the film\'s picture is %s)' % want)))
        n = _frames_of(out, decode=True)
        rows.append(('duration', n == rec.get('frames') and (not P['target_s'] or n / pv['fps'] <= P['target_s'] + OVER_S),
                     '%d frames = %s%s%s' % (n, clock(n / pv['fps']), '' if n == rec.get('frames') else ' (the record says %s frames)' % rec.get('frames'),
                                              (' of %g s' % P['target_s']) if P['target_s'] else '')))
    try:
        r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', out, '-af', 'loudnorm=I=-16:TP=-1:print_format=json', '-f', 'null', '-'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=3600)
        st = json.loads(re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)[-1])
        i_, tp = float(st['input_i']), float(st['input_tp'])
        rows.append(('loudness', -17.0 <= i_ <= -15.0 and tp <= -1.0, 'I %.2f LUFS  TP %.2f dBTP' % (i_, tp)))
    except (IndexError, ValueError, KeyError, OSError, subprocess.TimeoutExpired):
        rows.append(('loudness', False, 'the sound of the cut could not be measured'))
    missing = [f['text'] for f in P['findings'] if f['kind'] == 'required']
    req = spec.get('required_phrases') if isinstance(spec.get('required_phrases'), list) else (F['qa'].get('required_phrases') or [])
    rows.append(('required lines', not missing, missing[0] if missing else '%d present in the kept sentences' % len(req)))
    rows.append(('captions',) + captions_row(project, name, rec))
    if rec.get('open') == 'poster':
        try:
            PO = importlib.import_module('poster')
            okp, dp = PO.open_frame(out, cfg=cfg, qa=F['qa'], fps=pv['fps'] if pv else None)
            rows.append((PO.GATE_NAME, okp, dp))
        except ImportError:
            rows.append(('open frame', True, 'warn: tools/poster.py is not in this project, so the first frame was not judged'))
    CR = _credit(project)
    if CR is None:
        rows.append(('CREDIT', cfg.get('creator_credit', True) is False, 'credit.py not found, so the end screen was not read'))
    elif cfg.get('creator_credit', True) is False:
        rows.append(('CREDIT', not CR.check(out, verbose=False), 'creator attribution omitted per film configuration'))
    else:
        rows.append(('CREDIT', bool(CR.check(out, verbose=False)), '"%s" on the end screen' % CR.CREDIT_TEXT))
    log('CHECK  %s' % rec['output'])
    for nm, okr, d in rows:
        log('  %-18s %s  %s' % (nm, 'PASS' if okr else 'FAIL', d))
    for f in P['findings']:
        if f['level'] == 'warn':
            log('  WARN  ' + f['text'])
    failed = [nm for nm, okr, _ in rows if not okr]
    try:
        with open(os.path.join(home, 'qa_report.json'), 'w', encoding='utf-8', newline='\n') as fh:
            json.dump({'film': rec['output'], 'profile': 'cutdown', 'cut': name, 'source_film': rec.get('film'),
                       'gates': [{'name': nm, 'ok': bool(okr), 'detail': str(d)} for nm, okr, d in rows], 'failed': failed,
                       'warnings': [f['text'] for f in P['findings'] if f['level'] == 'warn']}, fh, indent=1, ensure_ascii=False)
            fh.write('\n')
    except OSError as e:
        log('  (qa_report.json not written: %s)' % e)
    log('%s  (%d failed)' % ('ALL CUT CHECKS PASS' if not failed else 'FAILED: ' + ', '.join(failed), len(failed)))
    return rows


# ------------------------------------------------------------------------------------------------ selftest
_FIX = [
    ('hook', 'narrator', 'Every Monday the operations lead at Acme asks which regions missed their delivery target. The answer takes a full day to come back.'),
    ('name', 'narrator', 'Acme Console answers it where the data lives. Acme is a fictional company and the data is synthetic.'),
    ('nb', 'analyst', 'My notebook loads the orders. It counts the late deliveries by region. Three regions are over target.'),
    ('ask', 'lead', 'Which regions missed their target last week?'),
    ('answer', 'narrator', 'The console names three regions. It shows the row that proves each one. The lead approves the follow-up.'),
    ('again', 'analyst', 'My notebook loads the orders and counts the late deliveries again.'),
    ('close', 'narrator', 'On Monday morning the operations lead knows which regions missed their target. That is before the review starts.'),
]
_STEP, _PAUSE, _LEADIN, _TRAIL, _GAP, _PAD = 0.45, 0.5, 0.08, 0.35, 0.4, 0.1      # the fixture's voice: seconds a word, a sentence pause, ...


def _fix_script(rows):
    return ('VOICES = {"narrator": ("voice-a", "+0%%"), "analyst": ("voice-b", "+0%%"), "lead": ("voice-c", "+0%%")}\n'
            'SCENES = {"film": {"gap": %r, "pad": %r, "phases": %r}}\nPLACED = {}\n' % (_GAP, _PAD, [{'name': n, 'voice': v, 'text': x} for n, v, x in rows]))


def _fixture(root, audio=False, picture=False, cfg=None, size=(320, 180), rows=None):
    """A synthetic finished film in `root`: the script, its word times, the timeline, a passing QA report; with
    `audio` the voice, effects and bed files; with `picture` the clean picture, whose frames carry their own number.
    `rows` replaces the narration (the same seven phase names)."""
    import array, wave
    rows = rows or _FIX
    t, phases, words, spans, P = 0.0, [], {}, {}, {}
    for name, _, text in rows:
        t = round(t + _PAD, 3)
        local, marks = _LEADIN, []
        for n, s in enumerate(sentences(text), 1):
            first = local
            for w in s.split():
                marks.append({'t': round(local, 3), 'w': w.strip('.,?!')}); local += _STEP
            spans[(name, n)] = (round(t + first, 3), round(t + local - 0.03, 3))
            local = local - 0.03 + _PAUSE
        dur = round(local - _PAUSE + _TRAIL, 3)
        phases.append({'name': name, 'start': t, 'dur': dur}); words[name] = marks; P[name] = t
        t = round(t + dur + _GAP, 3)
    total, fps = round(t - _GAP, 3), 30
    frames = int(round((total + 3.6) * fps))
    end = frames / float(fps)
    voiced, sil, at = sorted(spans.values()), [], 0.0
    for a, b in voiced:
        if a - at >= 0.02:
            sil.append((at, a))
        at = b
    sil.append((at, end))

    def put(rel, data):
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data, indent=1))
    put('vo_script.py', _fix_script(rows))
    put('vo/film_phases.json', {'total': total, 'phases': phases})
    put('vo/film_words.json', words)
    c = round(P['nb'] - 0.15, 3)                                      # a seam across the start of "nb", a dissolve just before "ask"
    seam = {'id': 'title→nb', 'cut': c, 't0': round(c - 0.34, 3), 't1': round(c + 0.42, 3), 'type': 'cut', 'technique': 'cut-the-curve'}
    dissolve = [round(P['ask'] - 0.30, 3), round(P['ask'] - 0.05, 3)]
    cuts = [round(P['name'] - 0.3, 3), c, round(P['answer'] - 0.3, 3), round(P['again'] - 0.3, 3), P['close']]
    put('out/timeline.json', {'total': total, 'cuts': cuts, 'seams': [seam], 'shots': []})
    put('qa.json', {'required_phrases': ['fictional'], 'shot_edges': {'dissolves': [dissolve]}})
    put('film.json', dict({'name': 'film', 'output': 'out/Acme_Monday.mp4', 'fps': fps, 'bed': 'music/bed.wav' if audio else None, 'bed_db': -14.0,
                           'sfx': {'auto': True}}, **(cfg or {})))

    def tone(n, hz, amp):
        period = SR // hz
        tbl = array.array('h', [int(amp * math.sin(2 * math.pi * i / period)) for i in range(period)])
        a = (tbl * (n // period + 1))[:n]
        ramp = min(240, n // 2)
        for i in range(ramp):
            a[i] = int(a[i] * i / ramp); a[n - 1 - i] = int(a[n - 1 - i] * i / ramp)
        return a

    def wav(rel, dur, bursts, hz, amp):
        n = int(round(dur * SR))
        mono = array.array('h', bytes(2 * n))
        for a, b in bursts:
            i0, i1 = int(round(a * SR)), min(n, int(round(b * SR)))
            if i1 > i0:
                mono[i0:i1] = tone(i1 - i0, hz, amp)
        st = array.array('h', bytes(4 * n))
        st[0::2] = mono; st[1::2] = mono
        os.makedirs(os.path.dirname(os.path.join(root, rel)), exist_ok=True)
        with wave.open(os.path.join(root, rel), 'wb') as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(st.tobytes())
    if audio:
        wav('out/stem_vo_film.wav', end, voiced, 200, 9000)
        wav('out/sfx_film.wav', end, [(x, x + 0.04) for x in cuts], 800, 5000)
        wav('music/bed.wav', 12.0, [(0.0, 12.0)], 100, 6000)
    if picture:
        w, h = size
        p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '%dx%d' % (w, h), '-r', str(fps), '-i', '-',
                              '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '16', '-pix_fmt', 'yuv420p', os.path.join(root, 'out', 'seg_film.mp4')], stdin=subprocess.PIPE)
        rest, third = bytes([40]) * (w * (h - h // 3)), w // 3
        for k in range(frames):                                       # three grey blocks spell the frame number in base 25, 8 levels a step
            row = bytes([16 + 8 * (k % 25)]) * third + bytes([16 + 8 * ((k // 25) % 25)]) * third + bytes([16 + 8 * ((k // 625) % 25)]) * (w - 2 * third)
            p.stdin.write(row * (h // 3) + rest)
        p.stdin.close(); p.wait()
    put('out/Acme_Monday.mp4', 'a stand-in for the finished film: the cut tool never opens it\n')
    put('out/qa_report.json', {'film': 'out/Acme_Monday.mp4', 'profile': 'full', 'gates': [{'name': 'duration', 'ok': True, 'detail': ''}], 'failed': []})
    return {'sil': sil, 'P': P, 'spans': spans, 'total': total, 'end': end, 'frames': frames, 'fps': fps, 'seam': seam, 'dissolve': dissolve, 'cuts': cuts}


def _frame_numbers(path, size=(320, 180)):
    """The frame numbers a cut of the fixture picture shows, read back from its three grey blocks."""
    w, h = size
    raw = b''
    for sync in (['-fps_mode', 'passthrough'], ['-vsync', '0']):
        raw = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-an', '-vf', 'format=gray'] + sync + ['-f', 'rawvideo', '-'], capture_output=True).stdout
        if raw:
            break
    n, third = len(raw) // (w * h), w // 3
    digit = lambda i, b: int(round((raw[i * w * h + 10 * w + b * third + third // 2] - 16) / 8.0))
    return [digit(i, 0) + 25 * digit(i, 1) + 625 * digit(i, 2) for i in range(n)]


def selftest():
    import contextlib, io, time, wave
    started, ok = time.time(), True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', label)); ok = ok and bool(cond)

    def K(*ids):
        return [{'phase': x.split(':')[0], 'sentence': int(x.split(':')[1])} if ':' in x else {'phase': x} for x in ids]

    def has(P, kind, word='', level=None):
        return any(f['kind'] == kind and word in f['text'] and (level is None or f['level'] == level) for f in P['findings'])

    def in_pauses(F, P):
        """every segment edge that is a join sits inside the pause beside its sentence"""
        for g in P['segments']:
            if g['keeps'] and g['k0'] > 0:
                q, x = F['bounds'][g['keeps'][0]], g['k0'] / F['fps']
                if not (q and q['q0'] <= x <= q['q1'] - P['fade']):
                    return False
            if g['keeps'] and g['k1'] < F['frames']:
                q, x = F['bounds'][g['keeps'][-1] + 1], g['k1'] / F['fps']
                if not (q and q['q0'] + P['fade'] <= x <= q['q1']):
                    return False
        return True

    # ---- sentences and word marks
    mk = lambda s: [{'w': w, 't': i * 0.4} for i, w in enumerate(s.split())]
    t(sentences('A b. C d? E!') == ['A b.', 'C d?', 'E!'], 'a sentence ends at . ! or ?')
    t(align(['Twenty three regions are late.', 'It is five past nine.'], mk('Twenty-three regions are late It is five past nine')) == ([(0, 3), (4, 8)], None),
      'word marks are matched by their letters: a number that arrives as one hyphenated mark still lands in its sentence')
    t(align(['Acme Console answers it in ten seconds.', 'The lead approves.'], mk('Acme Console answers it in 10 seconds The lead approves'))[0] == [(0, 6), (7, 9)],
      'a figure the voice engine wrote as digits does not stop the match')
    bad, why = align(['Acme Console answers it.', 'The lead approves.'], mk('Something else entirely was voiced here today'))
    t(bad is None and 'other words' in why, 'word marks of another take are refused (%s)' % why)

    root = tempfile.mkdtemp(prefix='cutdown [selftest] ')            # a folder with a space and brackets in its name, as a project may have
    try:
        fx = _fixture(root)
        before = sorted(os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs)
        F = load_film(root, sil=fx['sil'])
        fps, last = F['fps'], F['frames']
        t(len(F['sents']) == 14 and [s['of'] for s in F['sents'] if s['n'] == 1] == [2, 2, 3, 1, 3, 1, 2] and all(F['bounds']) and F['measured'],
          'the fixture narration is 14 sentences in 7 phases, each with a measured pause before and after it')
        t(abs(F['sents'][0]['first'] - fx['spans'][('hook', 1)][0]) < 1e-6 and abs(F['bounds'][1]['q0'] - fx['spans'][('hook', 1)][1]) < 1e-6
          and len(F['windows']) == 2 and len(F['cuts']) == 4,
          'a sentence starts on its first word mark and ends where its sound ends; two seam windows and four plain cuts are read (the seam\'s own cut is not a plain cut)')

        # ---- the whole film, then a cut
        whole = plan(F, {'target_s': 100, 'keep': K('hook', 'name', 'nb', 'ask', 'answer', 'again', 'close')}, 'whole')
        t(len(whole['segments']) == 1 and (whole['segments'][0]['k0'], whole['segments'][0]['k1']) == (0, last) and not whole['joins']
          and not failures(whole) and abs(whole['length_s'] - F['end']) < 1e-6, 'every sentence kept is one segment, the film itself: no join, the same length')
        spec = {'target_s': 45, 'recipe': 'executive', 'keep': K('hook:1', 'name:2', 'nb:3', 'ask:1', 'answer:1', 'close:1', 'close:2')}
        P = plan(F, spec, 'exec')
        segs = P['segments']
        t([g['what'] for g in segs] == ['hook:1', 'name:2', 'nb:3, ask:1, answer:1', 'close:1-2'] and len(P['joins']) == 3,
          'sentences that follow each other in the script stay one segment, across phases too: 7 sentences, 4 segments, 3 joins')
        t(segs[0]['k0'] == 0 and segs[-1]['k1'] == last and segs[0]['how'][0] == 'head' and segs[-1]['how'][1] == 'end',
          'a list that starts with the first sentence starts on the film\'s first frame; one that ends with the last sentence runs to its last frame')
        t(in_pauses(F, P) and not failures(P) and all(isinstance(g['k0'], int) and isinstance(g['k1'], int) for g in segs),
          'every join is on the frame grid and inside the measured pause beside its sentence; the plan has no failing finding')
        q_in, q_out = F['bounds'][3], F['bounds'][1]                  # before name:2, after hook:1
        t(abs(segs[1]['k0'] / fps - (q_in['q1'] - LEAD_S)) <= 0.5 / fps + 1e-9 and abs(segs[0]['k1'] / fps - (q_out['q0'] + HOLD_S)) <= 0.5 / fps + 1e-9
          and abs(P['joins'][0]['pause'] - (LEAD_S + HOLD_S)) < 1.0 / fps,
          'a join keeps 0.15 s of pause before a sentence and 0.25 s after one: the pause at a join is 0.40 s (%.2f s)' % P['joins'][0]['pause'])
        t(P['frames'] == sum(g['k1'] - g['k0'] for g in segs) and abs(P['length_s'] - P['frames'] / fps) < 1e-4
          and [g['at'] for g in segs] == sorted(g['at'] for g in segs) and all(a['at'][0] < a['at'][1] <= b['at'][0] for a, b in zip(P['sentences'], P['sentences'][1:])),
          'the new clock adds up: %d frames, %s, and every kept sentence has its new time in order' % (P['frames'], clock(P['length_s'])))
        t(plan(F, spec, 'exec') == P, 'the plan is a pure function: the same film and list give the same plan')

        # ---- seam windows
        Pn = plan(F, {'target_s': 30, 'keep': K('nb:1')}, 'x')
        nb = Pn['segments'][0]
        t(nb['how'][0] == 'seam title→nb, played in full' and fx['seam']['t0'] - 1.0 / fps < nb['k0'] / fps <= fx['seam']['t0'] + 1e-6
          and has(Pn, 'seam', 'its first frames show the shot before it', 'note') and not has(Pn, 'seam', level='fail') and not has(P, 'seam'),
          'an in-point inside a seam window moves in front of the seam when the pause ends too soon after it, and the plan notes it (%.2f, the seam opens at %.2f)'
          % (nb['k0'] / fps, fx['seam']['t0']))
        q4 = F['bounds'][4]                                           # the long pause after name:2; a seam over its first half
        early = dict(F, windows=[(q4['q0'] - 0.1, q4['q0'] + 0.5, 'seam early')])
        t(has(plan(early, {'target_s': 30, 'keep': K('name:2')}, 'x'), 'seam', 'ends at', 'fail')
          and not has(plan(early, {'target_s': 30, 'keep': K('nb:1')}, 'x'), 'seam', level='fail'),
          'a segment never ends after a seam: an out-point with a seam over the start of its pause fails, the in-point at the far end of the same pause does not')
        ask = plan(F, {'target_s': 30, 'keep': K('ask:1')}, 'x')
        t(ask['segments'][0]['how'][0] == 'dissolve' and fx['dissolve'][1] - 1e-6 <= ask['segments'][0]['k0'] / fps < fx['dissolve'][1] + 1.0 / fps
          and not has(ask, 'seam'), 'an in-point inside a declared dissolve starts after it when the pause allows (%.2f, the dissolve ends at %.2f)'
          % (ask['segments'][0]['k0'] / fps, fx['dissolve'][1]))
        q = F['bounds'][7]                                            # the pause before ask:1
        wide = dict(F, windows=[(q['q0'] - 0.2, q['q1'] + 0.2, 'seam wide')])
        Pw = plan(wide, {'target_s': 30, 'keep': K('ask:1')}, 'x')
        t(has(Pw, 'seam', 'seam wide', 'fail') and has(Pw, 'seam', 'Keep the sentence before ask:1'),
          'a pause that lies wholly inside a seam window cannot take a join: the plan fails and says which sentence to keep as well')
        k_in = int(round((fx['seam']['t0'] + 0.2) * fps))
        t([f['kind'] for f in verify([(k_in, k_in + 60)], F) if f['level'] == 'fail' and f['side'] == 'in'] == ['seam']
          and not [f for f in verify([(g['k0'], g['k1']) for g in segs], F) if f['level'] == 'fail'],
          'verify() fails a hand-made segment that starts inside the seam window and passes the planner\'s own segments')

        # ---- words
        a2, a3 = fx['spans'][('answer', 2)], fx['spans'][('answer', 3)]
        glued = load_film(root, sil=[s for s in fx['sil'] if not (abs(s[0] - a2[1]) < 1e-6 and abs(s[1] - a3[0]) < 1e-6)])
        Pg = plan(glued, {'target_s': 30, 'keep': K('answer:2')}, 'x')
        t(glued['bounds'][10] is None and has(Pg, 'word', 'no pause after answer:2 to cut in (the voice runs on)', 'fail') and len(failures(Pg, ('word',))) == 1
          and not has(plan(glued, {'target_s': 30, 'keep': K('answer:2', 'answer:3')}, 'x'), 'word'),
          'two sentences spoken without a pause cannot be parted: keeping one fails, keeping both passes')
        tight = load_film(root, sil=[(s[0], s[0] + 0.03) if abs(s[0] - a2[1]) < 1e-6 else s for s in fx['sil']])
        t(has(plan(tight, {'target_s': 30, 'keep': K('answer:2')}, 'x'), 'word', level='fail')
          and not has(plan(F, {'target_s': 30, 'keep': K('answer:2')}, 'x'), 'word'),
          'a pause of 30 ms is too short for a join; the same list on the 0.5 s pause of the fixture passes')
        w0 = fx['spans'][('nb', 2)][0]
        inside = verify([(int(round((w0 + 1.5) * fps)), int(round((w0 + 2.5) * fps)))], F)
        t([f['kind'] for f in inside if f['level'] == 'fail'] == ['word', 'word'] and 'the word "late" of nb' in inside[0]['text'],
          'verify() fails a segment cut through speech and names the word (%s)' % _clip(inside[0]['text'], 70))

        # ---- a film whose script, word times and voice no longer belong together
        script_path, words_path = os.path.join(root, 'vo_script.py'), os.path.join(root, 'vo', 'film_words.json')
        with open(script_path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(_fix_script([r for r in _FIX if r[0] != 'again']))
        lost = load_film(root, sil=fx['sil'])
        Pl = plan(lost, {'target_s': 30, 'keep': K('answer:3')}, 'x')
        with open(script_path, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(_fix_script(_FIX))
        t(has(Pl, 'source', 'the voiced film has the phase "again" and vo_script.py does not', 'fail') and has(Pl, 'source', 'after the last word mark of answer:3', 'warn')
          and not has(P, 'source'),
          'a phase that was voiced and is no longer in the script fails the plan, and its sound after the sentence before it is reported; the fixture has neither')
        marks = _json(words_path)
        with open(words_path, 'w', encoding='utf-8') as fh:
            json.dump(dict(marks, nb=[dict(m, w='3') if m['w'] == 'Three' else m for m in marks['nb']]), fh)
        digits = load_film(root, sil=fx['sil'])
        Pd = plan(digits, {'target_s': 30, 'keep': K('nb:3')}, 'x')
        with open(words_path, 'w', encoding='utf-8') as fh:
            json.dump(marks, fh)
        t(not failures(Pd, GATE_KINDS) and has(Pd, 'source', 'word marks of nb do not spell the script letter for letter', 'warn')
          and [s['exact'] for s in digits['sents'] if s['phase'] == 'nb'] == [False] * 3,
          'word marks that differ from the script by a figure still place the sentence, with a warning that names the phase')
        t(any('fewer than half of the sentence pauses' in n for n in load_film(root, sil=[])['notes']) and not any('fewer than half' in n for n in F['notes']),
          'a voice in which no pause is found at -45 dB gets a note that points at qa.json "cutdown": {"silence_db"}')

        # ---- declared cuts at a segment edge
        cl = plan(F, {'target_s': 30, 'keep': K('close')}, 'x')['segments'][0]
        t(cl['how'][0] == 'cut' and cl['k0'] == int(math.ceil(fx['P']['close'] * fps - 1e-6)),
          'a declared cut 0.07 s after the natural in-point takes the in-point: the segment starts on the first frame of the new shot')
        flash = dict(F, cuts=[round(fx['spans'][('close', 1)][0] + 0.12, 3)])
        t(has(plan(flash, {'target_s': 30, 'keep': K('close')}, 'x'), 'flash', 'opens with', 'warn')
          and not has(plan(dict(F, cuts=[]), {'target_s': 30, 'keep': K('close')}, 'x'), 'flash'),
          'a cut that falls inside the first word leaves a short shot at the segment\'s start: a warning; with no cut near the edge there is none')

        # ---- length
        L = P['length_s']
        t(has(plan(F, dict(spec, target_s=20), 'x'), 'length', 'over its target of 20 s', 'fail')
          and not has(plan(F, dict(spec, target_s=L), 'x'), 'length') and not has(plan(F, dict(spec, target_s=round(L - 0.04, 3)), 'x'), 'length')
          and has(plan(F, dict(spec, target_s=round(L - 0.06, 3)), 'x'), 'length'),
          'the target is a ceiling: %.1f s against 20 s fails, a cut exactly at its target passes, 0.05 s is the tolerance' % L)

        # ---- the film's end and its start
        mid = plan(F, {'target_s': 30, 'keep': K('nb:3')}, 'x')
        tail = mid['segments'][-1]
        t(len(mid['segments']) == 2 and tail['what'] == 'the closing hold' and tail['k1'] == last and 3.5 < tail['len'] <= CLOSING_HOLD_S + 1.0 / fps
          and tail['k0'] / fps >= F['bounds'][14]['q0'] and has(mid, 'open', level='note'),
          'a list that stops before the last sentence gets the film\'s closing hold appended (%.2f s); a list that starts later says so' % tail['len'])
        bare = plan(F, {'target_s': 30, 'keep': K('nb:3'), 'tail': False}, 'x')
        t(len(bare['segments']) == 1 and has(bare, 'close', 'credit', 'note')
          and not has(plan(dict(F, cfg=dict(F['cfg'], creator_credit=False)), {'target_s': 30, 'keep': K('nb:3'), 'tail': False}, 'x'), 'close'),
          '"tail": false ends the cut after its last sentence and says where the credit will sit; with the credit off there is nothing to say')
        swap = plan(F, {'target_s': 40, 'keep': K('ask:1', 'hook:1')}, 'x')
        t([g['what'] for g in swap['segments']] == ['ask:1', 'hook:1', 'the closing hold'] and has(swap, 'order', level='note') and not failures(swap, GATE_KINDS)
          and not has(P, 'order'), 'the list\'s order is the cut\'s order: a sentence may play earlier than in the film, and the plan notes it')
        t(has(swap, 'flash', 'inside its head fade', 'warn') and swap['segments'][1]['src_in'] < HEAD_FADE_S and not has(P, 'flash', 'head fade')
          and not has(plan(dict(F, cfg=dict(F['cfg'], open='poster')), {'target_s': 40, 'keep': K('ask:1', 'hook:1')}, 'x'), 'flash', 'head fade'),
          'the film\'s first sentence played later in the cut starts inside the film\'s head fade (%.2f s): a warning; a film that opens on a poster has no head fade'
          % swap['segments'][1]['src_in'])
        held = plan(F, {'target_s': 30, 'keep': [{'phase': 'name', 'sentence': 2, 'hold_s': 0.35, 'lead_s': 0.3}]}, 'x')['segments'][0]
        t(abs(held['k1'] / fps - (F['bounds'][4]['q0'] + 0.35)) <= 0.5 / fps + 1e-9 and abs(held['k0'] / fps - (F['bounds'][3]['q1'] - 0.3)) <= 0.5 / fps + 1e-9,
          '"lead_s" and "hold_s" on an entry replace the breath kept before and after it')

        # ---- the list itself
        def probs(keep=None, **kw):
            return [f['text'] for f in plan(F, dict({'target_s': 45, 'keep': keep if keep is not None else K('hook:1')}, **kw), 'x')['findings'] if f['level'] == 'fail' and f['kind'] == 'spec']
        t(any('names the phase "intro"' in x for x in probs(K('intro:1'))) and any('sentence 4 of "nb", which has 3' in x for x in probs(K('nb:4')))
          and any('in the list twice' in x for x in probs(K('nb:1', 'nb:1'))) and any('"keep" is empty' in x for x in probs([])),
          'an unknown phase, a sentence that does not exist, a sentence listed twice and an empty list fail the plan')
        t(any('the script changed after this list was written' in x for x in probs([{'phase': 'ask', 'sentence': 1, 'text': 'Which regions were late?'}]))
          and not probs([{'phase': 'ask', 'sentence': 1, 'text': 'which regions missed their target last week'}]),
          'a quoted sentence that no longer matches the script fails; the same words in another case and without the question mark pass')
        t(any('"target_s" "45" is not a positive number' in x for x in probs(target_s='45')) and any('"recipe" is "teaser"' in x for x in probs(recipe='teaser'))
          and any('no "target_s" and no "recipe"' in x for x in [f['text'] for f in plan(F, {'keep': K('hook:1')}, 'x')['findings']])
          and plan(F, {'recipe': 'social', 'keep': K('ask:1')}, 'x')['target_s'] == 60.0,
          'a target written as a string and an unknown recipe fail; a list with neither has no target; a recipe alone gives its own (social: 60 s)')
        t(has(plan(F, dict(spec, targets=40), 'x'), 'spec', 'targets', 'warn') and not has(P, 'spec'),
          'a key this tool does not read is a warning, so a misspelt "target_s" is seen')
        t([s['i'] for s in F['sents'] if s['phase'] == 'nb'] == resolve({'keep': [{'phase': 'nb'}]}, F)[0] == resolve({'keep': [{'phase': 'nb', 'sentence': [1, 2, 3]}]}, F)[0],
          '"sentence" may be left out for the whole phase, or be a list of numbers')

        # ---- required lines, recipes, lines that lost their lead-in
        noline = plan(F, dict(spec, keep=K('hook:1', 'close:1', 'close:2')), 'x')
        t(has(noline, 'required', '"fictional"', 'fail') and not failures(noline, GATE_KINDS) and not has(P, 'required')
          and not has(plan(F, dict(spec, keep=K('hook:1', 'close:1', 'close:2'), required_phrases=[]), 'x'), 'required'),
          'a cut that drops the required line fails its own check (not the join row); "required_phrases" in the list replaces qa.json for that cut')
        ev = lambda *ids: plan(F, {'recipe': 'event', 'target_s': 80, 'keep': K(*ids)}, 'x')
        t(has(ev('hook:1', 'name:2', 'nb:1', 'ask:1', 'answer:1', 'close:1'), 'recipe', 'nothing is kept of again', 'warn')
          and not has(ev('hook:1', 'name:2', 'nb:1', 'ask:1', 'answer:1', 'again:1', 'close:1'), 'recipe'),
          'event: a phase with no kept sentence is a warning; one sentence of every phase is not')
        ex = lambda *ids: plan(F, {'recipe': 'executive', 'target_s': 80, 'keep': K(*ids)}, 'x')
        t(has(ex('name:2', 'ask:1', 'close:2'), 'recipe', 'opening sentence') and has(ex('hook:1', 'name:2', 'ask:1'), 'recipe', 'of the close')
          and not has(ex('hook:1', 'name:2', 'ask:1', 'close:2'), 'recipe'), 'executive: the opening sentence and a sentence of the close are expected')
        sa = lambda *ids: plan(F, {'recipe': 'sales', 'target_s': 80, 'keep': K(*ids)}, 'x')
        t(has(sa('hook:1', 'name:2', 'nb:1', 'nb:2', 'again:1', 'close:2'), 'recipe', 'again:1 says earlier words again')
          and not has(sa('hook:1', 'name:2', 'nb:1', 'nb:2', 'close:1', 'close:2'), 'recipe'),
          'sales: a sentence that tells an earlier point again is a warning; a close that returns to the words of the opening is not')
        burned = dict(F, cfg=dict(F['cfg'], captions={'config': 'scenes/captions.json', 'burn': True}))
        so = lambda G, *ids: plan(G, {'recipe': 'social', 'keep': K(*ids)}, 'x')
        t(has(so(burned, 'hook:1', 'name:2'), 'recipe', 'first sentence ends at 6.') and has(so(burned, 'ask:1', 'nb:1', 'nb:3', 'name:2'), 'recipe', 'one line per beat; nb keeps more')
          and has(so(F, 'ask:1', 'name:2'), 'recipe', 'no burned-in captions') and not has(so(burned, 'ask:1', 'name:2', 'close:2'), 'recipe'),
          'social: a first sentence that ends after 6 s, two lines of one beat and a picture without captions are warnings; a list that keeps to all three has none')
        film_as = lambda **kw: dict(burned, cfg=dict(burned['cfg'], **kw))
        t(has(so(burned, 'hook:1', 'ask:1'), 'open', 'the plate of its head fade', 'warn') and has(plan(F, dict(spec, open='poster'), 'x'), 'open', level='warn')
          and has(so(film_as(genre='social', open='fade'), 'hook:1', 'ask:1'), 'open', level='warn')
          and not has(plan(burned, {'recipe': 'social', 'open': 'fade', 'keep': K('hook:1', 'ask:1')}, 'x'), 'open')
          and not has(so(film_as(open='poster'), 'hook:1', 'ask:1'), 'open') and not has(so(film_as(genre='social', open='poster'), 'hook:1', 'ask:1'), 'open')
          and has(so(film_as(genre='social'), 'hook:1', 'ask:1'), 'open', 'the plate of its head fade', 'warn')
          and has(so(burned, 'ask:1', 'name:2'), 'open', level='note') and not has(so(burned, 'ask:1', 'name:2'), 'open', level='warn') and not has(P, 'open'),
          'a cut that opens on a poster and starts on the film\'s first frame is warned about the head fade; with "open": "fade", on a film that opens '
          'on a poster itself, or with a list that starts later there is no warning')
        t(has(plan(F, {'target_s': 30, 'keep': K('nb:2')}, 'x'), 'opener', 'nb:2 opens with "It"', 'note')
          and not has(plan(F, {'target_s': 30, 'keep': K('nb:1', 'nb:2')}, 'x'), 'opener'),
          'a kept sentence that opens with "It" after a sentence that was cut is noted; after its own lead-in it is not')
        with open(os.path.join(root, 'glossary.json'), 'w', encoding='utf-8') as fh:
            json.dump({'terms': [{'name': 'Acme Console', 'short': 'Console', 'after_first': ['the console'], 'never': ['AC']}]}, fh)
        G = load_film(root, sil=fx['sil'])
        t(has(plan(G, {'target_s': 30, 'keep': K('answer:1')}, 'x'), 'terms', 'says "Console" (answer:1) before it has said "Acme Console"', 'warn')
          and not has(plan(G, {'target_s': 30, 'keep': K('name:1', 'answer:1')}, 'x'), 'terms') and not has(plan(F, {'target_s': 30, 'keep': K('answer:1')}, 'x'), 'terms'),
          'with a glossary, a short form said before the full name is a warning; with the naming sentence kept, or without a glossary, it is not')
        os.remove(os.path.join(root, 'glossary.json'))

        # ---- a first list for each recipe
        for recipe, target in (('event', 50), ('executive', 32), ('sales', 40), ('social', 26)):
            first = propose(F, recipe, target)
            Pp = plan(F, first, recipe)
            per = {}
            for e in first['keep']:
                per[e['phase']] = per.get(e['phase'], 0) + 1
            mine = [f['text'] for f in Pp['findings'] if f['kind'] == 'recipe' and 'captions' not in f['text']]
            t(not failures(Pp) and Pp['length_s'] <= target + OVER_S and {'phase': 'name', 'sentence': 2} in [{k: e[k] for k in ('phase', 'sentence')} for e in first['keep']]
              and first['keep'][-1]['phase'] == 'close' and all('text' in e for e in first['keep']) and not mine and not has(Pp, 'opener')
              and (recipe != 'social' or max(per.values()) == 1),
              'new --recipe %s --target %d: %d sentences that plan without a failure at %s, with the required line and the close, and none of the recipe\'s own warnings'
              % (recipe, target, len(first['keep']), clock(Pp['length_s'])))
        t(len(propose(F, 'event')['keep']) == 14 and len(plan(F, propose(F, 'event'), 'x')['segments']) == 1,
          'a recipe whose default target is longer than the film keeps the whole film')
        brief = tempfile.mkdtemp(prefix='cutdown_brief_')             # the same film with an opening sentence of 3 s, so the six-second rule lets it in
        try:
            fb = _fixture(brief, rows=[('hook', 'narrator', 'Acme asks one question every Monday. The answer takes a full day to come back.')] + _FIX[1:])
            B = load_film(brief, sil=fb['sil'])
            firsts = lambda G: [(e['phase'], e['sentence']) for e in propose(G, 'social', 26)['keep']]
            fade_list, poster_list = firsts(B), firsts(dict(B, cfg=dict(B['cfg'], open='poster')))
            t(fade_list and ('hook', 1) not in fade_list and poster_list[0] == ('hook', 1) and not has(plan(B, propose(B, 'social', 26), 'x'), 'open', level='warn'),
              'new --recipe social leaves the film\'s opening sentence out of a film that opens on a head fade (the cut would start on the plate), '
              'and takes it from a film that opens on a poster')
        finally:
            shutil.rmtree(brief, ignore_errors=True)

        # ---- no measurement, names, captions, the source film
        est = load_film(root, measure=False)
        Pe = plan(est, {'target_s': 45, 'keep': K('hook:1', 'hook:2', 'ask:1', 'close:1', 'close:2')}, 'x')
        t(not est['measured'] and has(Pe, 'voice', 'estimated', 'note') and len(Pe['segments']) == 3 and not failures(Pe, ('word', 'seam'))
          and all(e and m and e['q0'] >= m['q0'] - 1e-6 for e, m in zip(est['bounds'][1:], F['bounds'][1:])),
          'without a measured voice the word ends are estimated from the word marks, never earlier than the real ones on the fixture, and the plan says so')
        film_json = open(os.path.join(root, 'film.json'), 'rb').read()
        with open(os.path.join(root, 'vo_film.mp3'), 'wb') as fh:      # a stand-in: with `sil` given the file is only looked for, never opened
            fh.write(b'a stand-in for the narration track')
        plain = load_film(root, sil=fx['sil'])['notes']
        with open(os.path.join(root, 'film.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(json.loads(film_json.decode('utf-8')), voice_preset='warm'), fh)
        preset = load_film(root, sil=fx['sil'])['notes']
        with open(os.path.join(root, 'film.json'), 'wb') as fh:
            fh.write(film_json)
        os.remove(os.path.join(root, 'vo_film.mp3'))
        t(any('voice_preset' in n for n in preset) and not any('voice_preset' in n for n in plain) and not any('voice_preset' in n for n in F['notes']),
          'a film with a "voice_preset" and no voice stem: the plan says that the narration track is the voice before the preset; without a preset it says nothing')
        t(output_path(F, {}, 'exec') == 'out/Acme_Monday_exec.mp4'
          and output_path(dict(F, cfg=dict(F['cfg'], output='out/Acme_Monday_Film_DRAFT_v3.mp4', delivery={'dir': '../deliveries', 'title': 'Acme Monday Film'})), {}, 'exec')
          == 'out/Acme_Monday_Film_exec_DRAFT_v1.mp4'
          and output_path(dict(F, cfg=dict(F['cfg'], delivery={'dir': 'd', 'title': 'Acme Monday Film'})), {'title': 'Acme Monday: the short cut', 'version': 2}, 'exec')
          == 'out/Acme_Monday_the_short_cut_DRAFT_v2.mp4' and output_path(F, {'output': 'out/mine.mp4'}, 'exec') == 'out/mine.mp4',
          'the cut is out/<film>_<name>.mp4; with a delivery block it carries a draft name of its own title and version')
        cues = cut_cues(F, P)
        t(len(cues) == 8 and cues[0][2] == 'Every Monday the operations\nlead at Acme asks' and cues[1][2] == 'which regions missed\ntheir delivery target.'
          and all(len(ln) <= 42 and len(ln.split()) > 1 for c in cues for ln in c[2].split('\n')) and all(a < b <= c for (a, b, _), (c, _, _) in zip(cues, cues[1:]))
          and cues[-1][1] <= P['length_s'] and abs(cues[2][0] - (P['sentences'][1]['at'][0] - 0.08)) < 0.002,
          'captions on the new clock: a cue for each kept sentence (two even ones for a sentence of 89 characters), lines of 42 characters at most '
          'and never one word, in order, inside the cut')
        t(_wrap('Acme is fictional.') == ['Acme is fictional.'] and _pieces('one two') == ['one two'] and [len(p) <= 84 for p in _pieces(' '.join(['regions'] * 40))] == [True] * 4,
          'a short line stays one line; a text of 319 characters becomes four pieces of 84 characters at most')
        nm = fx['spans'][('name', 2)]
        groups = {'groups': [{'fate': 'rail', 'in': nm[0] - 0.08, 'out': nm[0] + 1.6, 'lines': ['Acme is a fictional', 'company'],
                              'words': [{'w': 'Acme', 'display': 'Acme', 'start': nm[0], 'end': nm[0] + 0.3}, {'w': 'fictional', 'display': 'fictional', 'start': nm[0] + 1.35, 'end': nm[0] + 1.6}]},
                             {'fate': 'drop', 'in': 1.0, 'out': 2.0, 'lines': ['hidden'], 'words': [{'w': 'x', 'start': 1.0, 'end': 1.2}]},
                             {'fate': 'rail', 'in': 20.0, 'out': 21.0, 'lines': ['from a sentence that was cut'], 'words': [{'w': 'x', 'start': fx['spans'][('nb', 1)][0], 'end': 1.0}]}]}
        groups['groups'].append({'id': 'cg-9', 'fate': 'rail', 'in': nm[1] - 0.5, 'out': nm[1] + 1.2, 'lines': ['synthetic. My'],     # half kept, half cut
                                 'words': [{'w': 'synthetic', 'display': 'synthetic.', 'start': nm[1] - 0.42, 'end': nm[1]},
                                           {'w': 'My', 'display': 'My', 'start': fx['spans'][('nb', 1)][0], 'end': fx['spans'][('nb', 1)][0] + 0.3}]})
        gc, gd = cut_cues(F, P, groups), cut_groups(P, groups)
        shown = [g for g in gd['groups'] if g.get('fate') != 'drop']
        moved = P['segments'][1]['at'] - P['segments'][1]['src_in']
        t(len(gc) == 2 and gc[0][2] == 'Acme is a fictional\ncompany' and abs(gc[0][0] - (P['sentences'][1]['at'][0] - 0.08)) < 0.002 and gc[1][2] == 'synthetic.',
          'with the film\'s caption groups, a kept group keeps its own lines and moves to the new clock; a dropped group and a cut sentence give no cue; '
          'a group the list cuts in two keeps its kept words only')
        t(gd['end'] == P['length_s'] and [w['w'] for w in shown[1]['words']] == ['synthetic'] and abs(shown[0]['words'][1]['start'] - (nm[0] + 1.35 + moved)) < 0.002
          and shown[1]['out'] <= P['segments'][1]['at'] + P['segments'][1]['len'] + 0.001 and all(a['out'] < b['in'] for a, b in zip(shown, shown[1:])),
          'the groups written for the caption tools carry every kept word at its new time, end inside their segment, and never overlap')
        t(source_state(F) == (True, '1 gate passes on out/Acme_Monday.mp4'), 'the source film: a passing QA report for the film stands for the cut\'s picture and voice')
        rp = os.path.join(root, 'out', 'qa_report.json')
        keep_rep = open(rp, encoding='utf-8').read()
        with open(rp, 'w', encoding='utf-8') as fh:
            json.dump({'film': 'out/Acme_Monday.mp4', 'profile': 'full', 'gates': [], 'failed': ['leaks']}, fh)
        failing = source_state(F)
        with open(rp, 'w', encoding='utf-8') as fh:
            json.dump({'film': 'out/Other.mp4', 'profile': 'full', 'gates': [], 'failed': []}, fh)
        other = source_state(F)
        with open(os.path.join(root, 'out', 'delivery.json'), 'w', encoding='utf-8') as fh:      # the report's film was delivered; film.json names the next draft
            json.dump({'deliveries': [{'draft': 'Other.mp4', 'date': '2026-11-30 09:00'}]}, fh)
        earlier = source_state(F)
        os.remove(os.path.join(root, 'out', 'delivery.json'))
        os.remove(rp)
        none = source_state(F)
        with open(os.path.join(root, 'out', 'delivery.json'), 'w', encoding='utf-8') as fh:
            json.dump({'deliveries': [{'draft': 'Acme_Monday.mp4', 'date': '2026-12-01 10:00'}]}, fh)
        delivered = source_state(F)
        os.remove(os.path.join(root, 'out', 'delivery.json'))
        with open(rp, 'w', encoding='utf-8') as fh:                   # the film's QA failed on a list in cuts/ and on nothing else
            json.dump({'film': 'out/Acme_Monday.mp4', 'profile': 'full', 'failed': [GATE_NAME],
                       'gates': [{'name': 'duration', 'ok': True, 'detail': ''}, {'name': GATE_NAME, 'ok': False, 'detail': ''}]}, fh)
        lists_only = source_state(F)
        with open(rp, 'w', encoding='utf-8') as fh:
            fh.write(keep_rep)
        t(not failing[0] and 'fails 1 gate (leaks)' in failing[1] and not other[0] and 'is for out/Other.mp4' in other[1] and not none[0] and 'no QA report' in none[1]
          and delivered == (True, 'the film was delivered on 2026-12-01; its QA report is no longer in out/')
          and earlier == (True, '0 gates pass on out/Other.mp4, delivered 2026-11-30'),
          'the source film: a failing gate, a report for another file and no report fail the cut; a film already delivered passes on its delivery record, '
          'also when film.json already names the next draft')
        t(lists_only == (True, '1 gate passes on out/Acme_Monday.mp4'),
          'the source film: its own row "cutdown joins" judges the lists, not the film, so a list that failed there does not fail every cut')

        # ---- the QA row, and a project that has no cut
        t(gate_row(root) == (True, 'not configured - skipped (no cuts/*.json)') and sorted(os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs) == before,
          'a project with no cuts/ folder: the row passes as not configured, and planning wrote nothing into the project')
        os.makedirs(os.path.join(root, 'cuts'))

        def put(name, data):
            with open(os.path.join(root, 'cuts', name), 'w', encoding='utf-8') as fh:
                fh.write(data if isinstance(data, str) else json.dumps(data))
        spec = dict(spec, keep=K('hook:1', 'name:2', 'nb:1', 'nb:3', 'ask:1', 'answer:1', 'close:1', 'close:2'))      # holds with a measured voice and with estimated word ends: no join in the pause against the seam into "nb"
        put('exec.json', spec)
        g_silent = gate_row(root)                                     # lists, and no voice file to measure them on
        _fixture(root, audio=True)
        heard = bool(shutil.which('ffmpeg'))
        g_ok = gate_row(root)
        other = [{'name': 'ja01', 'voice': 'narrator', 'text': 'A line of the second-language script.'}]      # what a --variant run hands over as ctx['phases']
        g_variant, g_foreign = gate_row(root, {'variant': 'ja', 'phases': other}), gate_row(root, {'variant': None, 'phases': other})
        with open(os.path.join(root, 'cuts', 'exec.json'), 'wb') as fh:      # the same list as an editor saves it with a byte-order mark
            fh.write(b'\xef\xbb\xbf' + json.dumps(spec).encode('utf-8'))
        os.makedirs(os.path.join(root, 'cuts', 'folder.json'))        # a folder named like a list is not a list
        g_odd = gate_row(root)
        os.rmdir(os.path.join(root, 'cuts', 'folder.json'))
        put('exec.json', spec)
        put('exec_v2.json', spec)                                     # a name no command accepts
        g_name = gate_row(root)
        os.remove(os.path.join(root, 'cuts', 'exec_v2.json'))
        qa_keep = open(os.path.join(root, 'qa.json'), encoding='utf-8').read()
        with open(os.path.join(root, 'qa.json'), 'w', encoding='utf-8') as fh:      # no pause of the fixture lasts 30 s: as if room tone filled every one
            json.dump(dict(json.loads(qa_keep), cutdown={'min_silence_s': 30}), fh)
        g_tone = gate_row(root)
        with open(os.path.join(root, 'qa.json'), 'w', encoding='utf-8') as fh:
            fh.write(qa_keep)
        put('_parked.json', dict(spec, target_s=5))
        g_parked = gate_row(root)
        put('long.json', dict(spec, target_s=20))
        g_long = gate_row(root)
        os.remove(os.path.join(root, 'cuts', 'long.json'))
        put('broken.json', '{"target_s": 45, "keep": [')
        g_broken = gate_row(root)
        os.remove(os.path.join(root, 'cuts', 'broken.json'))
        put('inword.json', dict(spec, keep=K('answer:2')))
        os.rename(os.path.join(root, 'out', 'timeline.json'), os.path.join(root, 'out', 'timeline.keep'))
        with open(os.path.join(root, 'out', 'timeline.json'), 'w', encoding='utf-8') as fh:
            b10 = est['bounds'][10]                                    # the pause after answer:2, wholly inside a seam
            json.dump({'total': fx['total'], 'cuts': [], 'seams': [{'id': 'a→b', 'cut': b10['q0'], 't0': b10['q0'] - 0.5, 't1': b10['q1'] + 0.5}]}, fh)
        g_seam = gate_row(root)
        os.remove(os.path.join(root, 'out', 'timeline.json')); os.rename(os.path.join(root, 'out', 'timeline.keep'), os.path.join(root, 'out', 'timeline.json'))
        os.remove(os.path.join(root, 'cuts', 'inword.json'))
        os.rename(os.path.join(root, 'vo', 'film_phases.json'), os.path.join(root, 'vo', 'film_phases.keep'))
        g_missing = gate_row(root)
        os.rename(os.path.join(root, 'vo', 'film_phases.keep'), os.path.join(root, 'vo', 'film_phases.json'))
        t(g_ok[0] and '1 list: exec ' in g_ok[1] and '3 joins in pauses' in g_ok[1] and ('warn: pauses estimated' in g_ok[1]) == (not heard) and g_parked == g_ok,
          'the row passes a list whose joins sit in pauses and whose length is within its target; a list parked as _name.json is not read (%s)' % _clip(g_ok[1], 60))
        t(g_variant == g_ok and not g_foreign[0] and 'no sentence of vo_script.py has a timing' in g_foreign[1],
          'on a second-language run the row reads the source script, whose clock and lists it judges, and gives the same verdict; '
          'without a variant the phases the runner hands over are the script')
        t(g_odd == g_ok and ((not g_tone[0] and g_tone[1].startswith('fewer than half of the pauses were found in the voice at -45 dB')) if heard else g_tone[0])
          and not g_name[0] and 'exec_v2: a list is named with letters, digits and hyphens' in g_name[1] and 'exec 0:' not in g_name[1],
          'a list saved with a byte-order mark is read, a folder named like a list is not; a voice in which no pause is found fails the row, '
          'and the row names the setting to change before it lists the joins; a list whose name no command accepts fails the row')
        t(not g_long[0] and 'over its target of 20 s' in g_long[1] and not g_broken[0] and 'not valid JSON' in g_broken[1]
          and not g_seam[0] and 'inside the seam a→b' in g_seam[1] and not g_missing[0] and 'film_phases.json is missing' in g_missing[1]
          and not g_silent[0] and 'the narration sound is missing' in g_silent[1],
          'the row fails a list over its target, a list that is not JSON, a join inside a seam window, and lists in a project whose word clock '
          'or whose voice file is missing')
        with contextlib.redirect_stdout(io.StringIO()) as buf, contextlib.redirect_stderr(io.StringIO()) as errs:
            rc_list, rc_plan, rc_none = main(['list', '--project', root]), main(['plan', 'exec', '--project', root]), main(['plan', 'nolist', '--project', root])
            rc_new, rc_again = main(['new', 'soc', '--recipe', 'social', '--target', '26', '--project', root]), main(['new', 'soc', '--recipe', 'social', '--project', root])
            rc_bad = main(['plan', '../exec', '--project', root])
        text = buf.getvalue()
        t((rc_list, rc_plan, rc_none, rc_new, rc_again, rc_bad) == (0, 0, 2, 0, 2, 2) and 'hook:1' in text and 'length 0:' in text
          and 'there is no list at' in errs.getvalue() and 'is already there' in errs.getvalue()
          and os.path.exists(os.path.join(root, 'cuts', 'soc.json')) and not failures(plan(load_film(root), read_spec(os.path.join(root, 'cuts', 'soc.json')), 'soc'), GATE_KINDS),
          'command line: list and plan exit 0, a missing list and a name with a path in it exit 2, new writes a list once and refuses to write over it')
        # ---- --project: a path that is not a folder is refused, and the film around it is never the one that is cut
        missing = os.path.join(root, 'copies', 'acme-generik')
        held = lambda: sorted((p, os.path.getsize(p), os.path.getmtime(p)) for p in (os.path.join(r, f) for r, _, fs in os.walk(root) for f in fs))
        was = held()
        with contextlib.redirect_stdout(io.StringIO()) as buf, contextlib.redirect_stderr(io.StringIO()) as errs:
            codes = (main(['list', '--project', missing]), main(['plan', 'exec', '--project', missing]), main(['new', 'wrong', '--recipe', 'social', '--project', missing]),
                     main(['list', '--project', os.path.join(root, 'out')]))
        t(codes == (2, 2, 2, 0) and errs.getvalue().count('is not a folder (--project DIR)') == 3 and 'hook:1' in buf.getvalue() and held() == was,
          'a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its out/ for example, stands for the film')
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # ---- the build, on a synthetic film (ffmpeg)
    if not (shutil.which('ffmpeg') and shutil.which('ffprobe')):
        print('  note  ffmpeg is not on the path: the build part of the selftest was skipped')
    elif _credit(HERE) is None:
        print('  note  credit.py is not beside this tool or did not load (it draws with Pillow): the build part of the selftest was skipped')
    else:
        root = tempfile.mkdtemp(prefix='cutdown [build] ')
        try:
            fx = _fixture(root, audio=True, picture=True)
            stem = os.path.join(root, 'out', 'stem_vo_film.wav')
            got = silences(stem)
            t(got is not None and len(got[0]) == len(fx['sil']) and all(abs(a - c) < 0.005 and abs(b - d) < 0.005 for (a, b), (c, d) in zip(got[0], fx['sil'])),
              'the pauses measured on the voice stem are the fixture\'s own pauses, within 5 ms (%d pauses)' % len(fx['sil']))
            os.makedirs(os.path.join(root, 'cuts'))
            spec = {'target_s': 30, 'recipe': 'executive', 'keep': K('hook:1', 'name:2', 'ask:1', 'close:2')}      # four segments, three joins, 22 s
            with open(os.path.join(root, 'cuts', 'exec.json'), 'w', encoding='utf-8') as fh:
                json.dump(spec, fh)
            track = os.path.join(root, 'vo_film.mp3')                 # a build that wrote no stem leaves only the narration track
            made = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', stem, '-ac', '1', '-ar', '24000', '-c:a', 'libmp3lame', '-b:a', '96k', track],
                                  capture_output=True)
            if made.returncode == 0 and os.path.exists(track):
                by_stem = plan(load_film(root), spec, 'exec')
                os.rename(stem, stem + '.keep')
                try:
                    Ft = load_film(root)
                    by_track = plan(Ft, spec, 'exec')
                    cut_track = _cut_audio(track, [(g['k0'], g['k1']) for g in by_track['segments']], Ft['fps'], Ft['end'], Ft['frames'],
                                           os.path.join(root, 'out', 'track_cut.wav'), by_track['fade'])
                    with wave.open(cut_track) as w:
                        n_track, ch_track = w.getnframes(), w.getnchannels()
                    os.remove(cut_track)
                finally:
                    os.rename(stem + '.keep', stem)
                    os.remove(track)
                off = max([abs(a[k] - b[k]) for a, b in zip(by_track['segments'], by_stem['segments']) for k in ('k0', 'k1')] or [99])
                t(Ft['voice'] == track and Ft['measured'] and all(Ft['bounds']) and not failures(by_track) and len(by_track['segments']) == len(by_stem['segments'])
                  and off <= 2 and n_track == by_track['frames'] * SR // 30 and ch_track == 2,
                  'without a voice stem the narration track (a mono mp3 at 24 kHz) is measured and cut: every join within %d frame%s of the stem\'s, '
                  'stereo, to the sample' % (off, '' if off == 1 else 's'))
            else:
                print('  note  this ffmpeg has no mp3 encoder: the narration-track case was skipped')
            sources = [os.path.join(root, p) for p in ('out/seg_film.mp4', 'out/stem_vo_film.wav', 'out/sfx_film.wav', 'music/bed.wav', 'out/Acme_Monday.mp4', 'film.json')]
            shas = [_sha_file(p) for p in sources]
            listing = sorted(_rel(os.path.join(r, f), root) for r, _, fs in os.walk(root) for f in fs)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = build(root, 'exec', keep_work=True)
            if rc:
                print(buf.getvalue())
            home = cut_dir(root, 'exec')
            rec = _json(os.path.join(home, 'cut.json')) or {}
            out = os.path.join(root, 'out', 'Acme_Monday_exec.mp4')
            t(rc == 0 and os.path.exists(out) and rec.get('output') == 'out/Acme_Monday_exec.mp4' and rec.get('sha256') == _sha_file(out),
              'build: the cut is written beside the film under its own name, with a record that names its sha256')
            want = [k for g in rec.get('segments', []) for k in range(g['k0'], g['k1'])]
            shown = _frame_numbers(out)
            t(shown == want and len(shown) == rec.get('frames'), 'picture: the cut shows exactly the frames of the list, %d of them, in order (read back from the frame numbers in the picture)' % len(shown))
            with wave.open(os.path.join(home, 'work', 'voice.wav')) as w:
                n_samples = w.getnframes()
            starts = [a for a, _ in sorted((s[1], s[0]) for s in (silences(os.path.join(home, 'work', 'voice.wav')) or ([], 0))[0])]
            said_at = [s['at'][0] for s in rec.get('sentences', [])]
            t(n_samples == rec.get('frames', 0) * SR // 30 and len(starts) >= len(said_at) and all(any(abs(x - y) < 0.01 for y in starts) for x in said_at),
              'sound: the voice is cut on the same list, to the sample (%d samples), and every kept sentence starts where the plan says' % n_samples)
            rep = _json(os.path.join(home, 'qa_report.json')) or {}
            names = [g['name'] for g in rep.get('gates', [])]
            t(rep.get('film') == 'out/Acme_Monday_exec.mp4' and rep.get('failed') == [] and rep.get('profile') == 'cutdown'
              and names == ['source film', GATE_NAME, 'container', 'duration', 'loudness', 'required lines', 'captions', 'CREDIT']
              and qa_report_for(root, 'out/Acme_Monday_exec.mp4') == os.path.join(home, 'qa_report.json') and qa_report_for(root, 'out/Acme_Monday.mp4') is None,
              'checks: source film, joins, container, duration, loudness, required lines, captions and credit all pass, in a report of the cut\'s own')
            loud = rec.get('loudness', {})
            t(loud.get('type') == 'linear' and -16.6 <= loud.get('out_i', 0) <= -15.4 and loud.get('out_tp', 0) <= -1.0 and rec.get('bed') == 'music/bed.wav'
              and 'laid once under' in buf.getvalue() and any('carved' in n or 'sidechain' in n for n in rec.get('mix_notes', [])),
              'master: linear, I %.2f LUFS, TP %.2f dBTP; the bed is laid once under the whole cut and ducked by the new voice' % (loud.get('out_i', 0), loud.get('out_tp', 0)))
            srt = open(os.path.splitext(out)[0] + '.srt', encoding='utf-8').read()
            t(srt.count(' --> ') == 5 and 'Acme is a fictional company' in srt and os.path.exists(os.path.join(home, 'joins.jpg')),
              'captions for the cut and the join sheet are written')
            new = sorted(set(_rel(os.path.join(r, f), root) for r, _, fs in os.walk(root) for f in fs) - set(listing))
            t([_sha_file(p) for p in sources] == shas and all(n.startswith(('out/cuts/exec/', 'out/Acme_Monday_exec.')) for n in new),
              'the film is not touched: picture, stems, bed, the film file and film.json keep their bytes; new files are the cut and out/cuts/exec/ only')
            shutil.rmtree(os.path.join(home, 'work'), ignore_errors=True)
            Fb = load_film(root)
            edited = dict(spec, keep=K('hook:1', 'name:2', 'close:2'))
            size = {'dur': rec.get('length_s', 0)}                    # what a probe of the cut would say; no need to start one
            built_ok = joins_row(Fb, spec, 'exec', pv=size)
            strict_ok = joins_row(Fb, spec, 'exec', strict=True, pv=size)
            loose = joins_row(Fb, edited, 'exec', pv=size)
            strict = joins_row(Fb, edited, 'exec', strict=True, pv=size)
            with open(out, 'ab') as fh:
                fh.write(b'\0')
            touched = joins_row(Fb, spec, 'exec', strict=True, pv=size)
            with open(out, 'rb+') as fh:
                fh.truncate(os.path.getsize(out) - 1)
            t(built_ok[0] and ', built' in built_ok[1] and 'warn:' not in built_ok[1] and strict_ok[0] and loose[0]
              and 'warn: the list or the film changed since out/Acme_Monday_exec.mp4 was built' in loose[1]
              and not strict[0] and 'changed since this file was built' in strict[1] and not touched[0] and 'sha256 differs' in touched[1]
              and rec.get('sha256') == _sha_file(out),
              'a list edited after the build: the cut\'s own check fails until it is built again, and the film\'s row says so as a warning; '
              'a file changed after the build fails the cut\'s check too')
            seg = os.path.join(root, 'out', 'seg_film.mp4')
            st = os.stat(seg)
            os.utime(seg, ns=(st.st_atime_ns, st.st_mtime_ns + 5 * 10 ** 9))      # the picture written again with the same bytes: a build with no change
            rewritten = joins_row(Fb, spec, 'exec', strict=True, pv=size)
            os.utime(seg, ns=(st.st_atime_ns, st.st_mtime_ns))
            again = dict(Fb, picture=out)                             # the film rendered again: another clean picture stands where the cut's was
            rendered, rendered_strict = joins_row(again, spec, 'exec', pv=size), joins_row(again, spec, 'exec', strict=True, pv=size)
            no_bed = joins_row(Fb, dict(spec, bed=False), 'exec', strict=True, pv=size)
            t(rewritten[0] and 'warn' not in rewritten[1] and rendered[0]
              and 'warn: the film\'s picture was rendered again since out/Acme_Monday_exec.mp4 was built' in rendered[1]
              and not rendered_strict[0] and 'picture was rendered again since this file was built' in rendered_strict[1]
              and not no_bed[0] and 'the list\'s settings changed since this file was built' in no_bed[1],
              'the film rendered again after the cut was built: the cut\'s own check fails until it is built again and the film\'s row warns; '
              'a picture only written again with the same bytes changes nothing; a list that now asks for no bed is not the list this file was built from')
            t(master_for(root, 'out/Acme_Monday_exec.mp4') == os.path.join(home, 'master.wav') and master_for(root, 'out/Acme_Monday.mp4') is None
              and gate_row(root)[0], 'the cut keeps its own master for exports, and the film\'s QA row passes with the cut built')
            state = cut_state(root, 'out/Acme_Monday_exec.mp4')       # what tools/deliver.py asks: the checks, run again now
            again_rep = _json(os.path.join(home, 'qa_report.json')) or {}
            t(state is not None and state[0] and '8 checks pass on the cut-down "exec", run now' in state[1] and again_rep.get('failed') == []
              and cut_state(root, 'out/Acme_Monday.mp4') is None,
              'cut_state() runs the cut\'s checks again for a tool that delivers it, and is None for the film itself (%s)' % _clip((state or ('', ''))[1], 50))
            taken = os.path.join(root, 'out', 'Acme_Monday_sales.mp4')      # a file this tool did not build, under the name a cut would take
            with open(taken, 'w', encoding='utf-8') as fh:
                fh.write('a stand-in for a file this tool did not build\n')
            refused = {}
            for cut_name in ('sales', 'linkedin'):                    # the second: the name of an export preset of the film
                with open(os.path.join(root, 'cuts', cut_name + '.json'), 'w', encoding='utf-8') as fh:
                    json.dump(spec, fh)
                try:
                    with contextlib.redirect_stdout(io.StringIO()):
                        build(root, cut_name)
                    refused[cut_name] = ''
                except CutError as e:
                    refused[cut_name] = str(e)
                os.remove(os.path.join(root, 'cuts', cut_name + '.json'))
            t('is already there and is not on record as an earlier build of this cut' in refused['sales'] and open(taken, encoding='utf-8').read().startswith('a stand-in')
              and 'is the name tools/export.py gives the film\'s own export' in refused['linkedin']
              and not os.path.exists(cut_dir(root, 'sales')) and not os.path.exists(cut_dir(root, 'linkedin')),
              'a cut whose output name is held by a file this tool did not build is refused, and so is a cut that would take the name of the film\'s own '
              'export of a preset: the file stays as it is, nothing is written')
            os.remove(taken)
            cfg = _json(os.path.join(root, 'film.json'))
            with open(os.path.join(root, 'film.json'), 'w', encoding='utf-8') as fh:
                json.dump(dict(cfg, creator_credit=False, carve='full', captions={'config': 'scenes/captions.json', 'burn': True, 'ass': True, 'vtt': True}), fh)
            marks, lane = _json(os.path.join(root, 'vo', 'film_words.json')), []
            for (ph, n), (a, b) in sorted(fx['spans'].items(), key=lambda x: x[1]):      # the film's caption lane: one group for each sentence
                ws = [{'w': m['w'], 'display': m['w'], 'start': round(fx['P'][ph] + m['t'], 3), 'end': round(fx['P'][ph] + m['t'] + 0.4, 3), 'em': False, 'i': i}
                      for i, m in enumerate(marks[ph]) if a - 1e-6 <= fx['P'][ph] + m['t'] <= b]
                lane.append({'id': 'cg-%d' % len(lane), 'phase': ph, 'fate': 'rail', 'style': 'anchor', 'in': round(a - 0.08, 3), 'out': round(b + 0.3, 3),
                             'text': ' '.join(w['w'] for w in ws), 'lines': _wrap(' '.join(w['w'] for w in ws)), 'words': ws})
            with open(os.path.join(root, 'out', 'caption_groups.json'), 'w', encoding='utf-8') as fh:
                json.dump({'style': 'anchor', 'mode': 'rail', 'burn': True, 'total': fx['total'], 'end': fx['end'], 'stage': [1280, 720], 'groups': lane}, fh)
            with open(os.path.join(root, 'cuts', 'ask.json'), 'w', encoding='utf-8') as fh:
                json.dump({'target_s': 20, 'recipe': 'social', 'bed': False, 'tail': False, 'required_phrases': [], 'keep': K('ask:1', 'answer:1', 'nb:3')}, fh)
            qa = _json(os.path.join(root, 'qa.json'))
            with open(os.path.join(root, 'qa.json'), 'w', encoding='utf-8') as fh:
                json.dump(dict(qa, open_frame={'backend': 'none'}), fh)       # the pixel estimate: the same verdict with or without a text engine
            buf2 = io.StringIO()
            with contextlib.redirect_stdout(buf2):
                rc2 = build(root, 'ask', sheet=False)
            if rc2:
                print(buf2.getvalue())
            rec2 = _json(os.path.join(cut_dir(root, 'ask'), 'cut.json')) or {}
            rep2 = {g['name']: g for g in (_json(os.path.join(cut_dir(root, 'ask'), 'qa_report.json')) or {}).get('gates', [])}
            out2 = os.path.join(root, 'out', 'Acme_Monday_ask.mp4')
            t(rc2 == 0 and rec2.get('credit') == 'off' and rec2.get('bed') is None and 'omitted' in rep2.get('CREDIT', {}).get('detail', '')
              and _frame_numbers(out2) == [k for g in rec2.get('segments', []) for k in range(g['k0'], g['k1'])]
              and [g['what'] for g in rec2.get('segments', [])] == ['ask:1, answer:1', 'nb:3'] and not os.path.exists(os.path.join(cut_dir(root, 'ask'), 'work')),
              'a second cut with the credit off, no bed, no closing hold and a sentence moved later: frames exact, the credit row passes as omitted, no work files left')
            t(rec2.get('open') == 'poster' and 'open frame' in rep2 and rep2['open frame']['ok'] and 'frame 0 is a picture' in rep2['open frame']['detail']
              and 'open frame' not in names,
              'a social cut opens on a poster: its check carries the row "open frame" (tools/poster.py); the executive cut has no such row')
            base2 = os.path.splitext(out2)[0]
            srt2 = ' '.join(open(base2 + '.srt', encoding='utf-8').read().split()) if os.path.exists(base2 + '.srt') else ''
            ass2 = rec2.get('captions', {}).get('ass')
            t('Which regions missed their target' in srt2 and 'Three regions are over target' in srt2 and 'notebook' not in srt2 and os.path.exists(base2 + '.vtt')
              and os.path.exists(os.path.join(cut_dir(root, 'ask'), 'caption_groups.json'))
              and (('Dialogue:' in open(os.path.join(root, ass2), encoding='utf-8-sig').read()) if ass2 else 'did not write the word-timed sidecar' in buf2.getvalue()),
              'a film with a caption lane: the cut gets the lane\'s groups on its own clock, .srt and .vtt, and %s'
              % ('the word-timed .ass from tools/captions_ass.py' if ass2 else 'a note that tools/captions_ass.py did not write the .ass'))
            with open(os.path.join(root, 'cuts', 'bad.json'), 'w', encoding='utf-8') as fh:
                json.dump({'target_s': 5, 'keep': K('hook:1', 'close:2')}, fh)
            with contextlib.redirect_stdout(io.StringIO()) as b3:
                rc3 = build(root, 'bad')
            t(rc3 == 1 and 'NOT BUILT' in b3.getvalue() and not os.path.exists(cut_dir(root, 'bad')) and not os.path.exists(os.path.join(root, 'out', 'Acme_Monday_bad.mp4')),
              'a plan that fails is not built (exit 1, nothing written)')
            # ---- the row 'captions' when the film drops phases from its lane (the second cut keeps ask:1, answer:1 and nb:3)
            lane_path, mine = os.path.join(root, 'out', 'caption_groups.json'), os.path.join(cut_dir(root, 'ask'), 'caption_groups.json')
            lane_doc = _json(lane_path) or {'groups': []}
            cut2 = dict({'output': 'out/Acme_Monday_ask.mp4', 'segments': [], 'length_s': 0.0}, **rec2)      # the record; without one the rows below fail and nothing stops

            def captions_when(dropped, cues=True):
                """The row, once the film's lane drops these phases and the cut's caption files are what a build writes from that lane."""
                doc = dict(lane_doc, groups=[dict(g, fate='drop' if g.get('phase') in dropped else 'rail') for g in lane_doc['groups']])
                with open(lane_path, 'w', encoding='utf-8') as fh:
                    json.dump(doc, fh)
                with open(mine, 'w', encoding='utf-8') as fh:
                    json.dump(cut_groups(cut2, doc), fh)
                write_captions(cut_cues(Fb, cut2, doc) if cues else [], base2 + '.srt')
                return captions_row(root, 'ask', cut2)
            said = ('0 cues: the film drops every phase this cut keeps from its lane (python tools/captions_srt.py out/cuts/ask/caption_groups.json '
                    'out/Acme_Monday_ask.all.srt --all writes every kept line)')
            every = captions_when(('ask', 'answer', 'nb'))
            write_captions([], os.path.join(root, 'out', 'Acme Monday ask.srt'))
            spaced = captions_row(root, 'ask', dict(cut2, output='out/Acme Monday ask.mp4'))
            state = cut_state(root, 'out/Acme_Monday_ask.mp4')        # the cut's checks, run again as a delivery asks for them
            rep3 = {g['name']: g for g in (_json(os.path.join(cut_dir(root, 'ask'), 'qa_report.json')) or {}).get('gates', [])}
            t(every == (True, said) and spaced == (True, said.replace('out/Acme_Monday_ask.all.srt', '"out/Acme Monday ask.all.srt"'))
              and state is not None and state[0] and rep3.get('captions') == {'name': 'captions', 'ok': True, 'detail': said},
              'a cut that keeps only sentences of phases the film drops from its lane has no cue: its row "captions" passes, says so and names the command '
              'that writes every kept line (a path with a space in it in quotes), and the cut passes its checks')
            tool = os.path.join(HERE, 'captions_srt.py')
            if os.path.exists(tool):
                m = re.search(r'\(python tools/captions_srt\.py (\S+) (\S+) --all writes every kept line\)', every[1])
                ran = subprocess.run([sys.executable, tool, m.group(1), m.group(2), '--all'], cwd=root, capture_output=True) if m else None
                lines = open(base2 + '.all.srt', encoding='utf-8').read() if os.path.exists(base2 + '.all.srt') else ''
                at = [int(a) * 3600 + int(b) * 60 + int(c) + int(d) / 1000.0 for a, b, c, d in re.findall(r'(\d\d):(\d\d):(\d\d),(\d\d\d) -->', lines)]
                flat = ' '.join(lines.split())
                t(ran is not None and ran.returncode == 0 and len(at) == 3 == len(cut2.get('sentences', []))
                  and all(abs(a - (s['at'][0] - 0.08)) < 0.002 for a, s in zip(at, cut2['sentences']))
                  and -1 < flat.find('Which regions missed their target last week') < flat.find('The console names three regions') < flat.find('Three regions are over target'),
                  'that command, run in the project folder, writes the three kept lines in the cut\'s order, each 0.08 s before its sentence on the cut\'s clock')
            else:
                print('  note  tools/captions_srt.py is not beside this tool: the command the row names was not run')
            one, lost = captions_when(('ask', 'answer')), captions_when(('ask', 'answer'), cues=False)      # nb:3 is of a phase the lane shows
            captions_when(('ask', 'answer', 'nb'))
            part = _json(lane_path) or {'groups': []}
            for g in [g for g in part['groups'] if g.get('phase') == 'answer'][-1:]:      # the lane shows another sentence of "answer" than the kept one
                g['fate'] = 'rail'
            with open(lane_path, 'w', encoding='utf-8') as fh:
                json.dump(part, fh)
            in_part = captions_row(root, 'ask', cut2)
            t(one == (True, '1 cues on the cut\'s clock') and lost == in_part == (False, '0 cues on the cut\'s clock'),
              'a cut that keeps one sentence of a phase the lane shows has its cue and passes as before; the same cut with no cue fails, '
              'and so does a cut with no cue when the lane shows a kept phase in part')
            captions_when(('ask', 'answer', 'nb'))
            os.remove(mine)
            no_groups = [captions_row(root, 'ask', cut2)]
            for text in ('', '{"groups": []}'):                       # the file is there and the command would find nothing in it
                with open(mine, 'w', encoding='utf-8') as fh:
                    fh.write(text)
                no_groups.append(captions_row(root, 'ask', cut2))
            captions_when(('ask', 'answer', 'nb'))
            os.remove(lane_path)
            no_lane = captions_row(root, 'ask', cut2)
            t(no_groups == [no_lane] * 3 and no_lane == (False, '0 cues on the cut\'s clock') and captions_row(root, 'exec', rec) == (True, '5 cues on the cut\'s clock'),
              'a film with no lane is judged as before: the first cut passes on its five cues, and a caption file with no cue fails; '
              'no cue fails too when the cut\'s own groups file is gone, cannot be read or holds no group')
            captions_when(('ask', 'answer', 'nb'))
            write_captions([(1.0, 2.0, 'later'), (0.2, 0.8, 'earlier')], base2 + '.srt')
            unordered = captions_row(root, 'ask', cut2)
            write_captions([(0.5, cut2['length_s'] + 1.0, 'too long')], base2 + '.srt')
            late = captions_row(root, 'ask', cut2)
            os.remove(base2 + '.srt')
            t(unordered == (False, '2 cues on the cut\'s clock') and late == (False, '1 cues on the cut\'s clock')
              and captions_row(root, 'ask', cut2) == (False, 'missing out/Acme_Monday_ask.srt'),
              'a caption file that is out of order, runs past the end of the cut or is missing still fails, also where the lane drops every kept phase')
        finally:
            shutil.rmtree(root, ignore_errors=True)
    print('\ncutdown.py selftest: %s  (%.0f s)' % ('PASS' if ok else 'FAIL', time.time() - started))
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if '--selftest' in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog='cutdown.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('cmd', choices=('list', 'new', 'plan', 'build', 'check'))
    ap.add_argument('name', nargs='?')
    ap.add_argument('--project')
    ap.add_argument('--recipe', choices=sorted(RECIPES)); ap.add_argument('--target', type=float)
    ap.add_argument('--force', action='store_true', help='new: overwrite the list · build: build a plan that fails, for a look')
    ap.add_argument('--no-sheet', action='store_true'); ap.add_argument('--keep-work', action='store_true'); ap.add_argument('--json', action='store_true')
    try:
        ns = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if ns.project and not os.path.isdir(ns.project):           # a mistyped path is never looked up in the folders above it: that would be another film
        print('cutdown.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    project = find_project(ns.project)
    try:
        if ns.cmd == 'list':
            F = load_film(project)
            print('SENTENCES  %s  (%d, narration %s, film %s)' % (F['name'], len(F['sents']), clock(F['total']), clock(F['end'])))
            for s in F['sents']:
                b = F['bounds'][s['i'] + 1]
                endt = b['q0'] if b else s['est_end']
                print('  %-16s %s  %s  "%s"' % ('%s:%d' % (s['phase'], s['n']),
                                              ('%7.2f - %7.2f' % (s['first'], endt)) if s['first'] is not None and endt is not None else '  (inside the phase)',
                                              ('%5.1f s' % (endt - s['first'])) if s['first'] is not None and endt is not None else '       ', _clip(s['text'], 70)))
            for n in F['notes']:
                print('  note  ' + n)
            return 0
        if not ns.name or not NAME_RE.fullmatch(ns.name):
            print('cutdown.py: give the cut a name of letters, digits and hyphens (it names cuts/NAME.json and the output file)', file=sys.stderr)
            return 2
        path = os.path.join(project, 'cuts', ns.name + '.json')
        if ns.cmd == 'new':
            if not ns.recipe:
                print('cutdown.py: new needs --recipe (%s)' % ', '.join(sorted(RECIPES)), file=sys.stderr); return 2
            if ns.target is not None and not ns.target > 0:
                print('cutdown.py: --target takes a positive number of seconds', file=sys.stderr); return 2
            if os.path.exists(path) and not ns.force:
                print('cutdown.py: cuts/%s.json is already there (--force writes over it)' % ns.name, file=sys.stderr); return 2
            F = load_film(project)
            spec = propose(F, ns.recipe, ns.target)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                json.dump(spec, fh, indent=1, ensure_ascii=False); fh.write('\n')
            P = plan(F, spec, ns.name)
            print('\n'.join(render(P, F)))
            print('written: cuts/%s.json, a first list for "%s" (%s). It is a starting point: read it as a story, then take out and put in.'
                  % (ns.name, ns.recipe, RECIPES[ns.recipe]['keeps']))
            return 1 if failures(P) else 0
        if ns.cmd == 'plan':
            F = load_film(project)
            P = plan(F, read_spec(path), ns.name)
            print(json.dumps(P, indent=1, ensure_ascii=False) if ns.json else '\n'.join(render(P, F)))
            return 1 if failures(P) else 0
        if ns.cmd == 'build':
            return build(project, ns.name, force=ns.force, sheet=not ns.no_sheet, keep_work=ns.keep_work)
        rows = check(project, ns.name)
        return 1 if any(not r[1] for r in rows) else 0
    except CutError as e:
        print('cutdown.py: %s' % e, file=sys.stderr)
        return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
