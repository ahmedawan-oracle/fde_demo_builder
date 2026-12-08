# -*- coding: utf-8 -*-
"""sound_sheet.py - the film's sound on one sheet, measured from the project's own stems and word times.  (v5.3)

    python audio/sound_sheet.py [project] [--out DIR] [--json] [--no-write] [--pause 0.4]
    python audio/sound_sheet.py confirm --by "<name>" [--note "<what was listened to>"] [project]
    python audio/sound_sheet.py --selftest

Nobody can listen during an unattended build. This tool reads what the build left behind and writes down, line by line,
what a listener would meet: every narration sentence, every pause, every effect and every part of the music bed. The
sheet is headed "measured, not heard", because that is what it is.

What it reads (all inside the project; nothing is sent anywhere)
  clock      out/timeline.json "phases", else vo/<name>_phases.json: the narration phases {name, start, dur}
  words      vo/<name>_words.json: {phase: [{t, w}]}, with the word's length d when the generator wrote it
  script     vo_script.py: the text of each phase (for the sentences), its voice, a "silent" declaration
  voice      out/stem_vo_<name>.wav, else the narration track vo_<name>.mp3 (same clock, said in the sheet)
  bed        out/stem_bed_<name>.wav when film.json names a bed: the bed as mixed (gain, carve, duck, envelope)
  effects    out/sfx_<name>.wav and out/cues_<name>.json (film.json "sfx": {"auto": true}), or the hand-made stem
             film.json "sfx" names (its events are found on the stem and "sfx_db" is added)
  mix        out/master_<name>.wav, else the film's own audio: what is delivered

What it writes: out/sound_sheet.txt and out/sound_sheet.json (same content, no clock time: two runs give the same bytes)
  NARRATION  one line per sentence: start, end, words, words a second and the difference from the film's mean, the
             voice's loudness, the bed's loudness under it and the margin between them. Loudness is momentary LUFS
             read the way gates/audio_gate.py reads it (the median over the sentence's voiced 100 ms frames), so the
             margin is in the unit of the `voice over bed` row. A sentence under that row's floor (9 LU) is a finding.
             Without that module the levels are dBFS, the sheet says so, and no sentence is held to the floor.
  PAUSES     one line per wordless stretch of 0.4 s or more, measured word to word on the voice: from the last 20 ms
             in which the word before is still sounding to the next word's time. It says what plays through it: the
             bed and its level, the effects that sound in it, and the level of the mix. A pause whose mix stays
             under -55 dBFS is silent.
  PHASE GAPS every gap between two narration phases with the arithmetic of the `wordless hold` row (the end of a
             phase's audio file to the start of the next phase) and that row's verdict. gates/shot_edges_gate.py is
             imported for it; if it cannot be, a mirror of its gaps() is used and the sheet says which. A gap is
             shorter than the pause it sits in: the audio file of a phase ends after its last word.
  EFFECTS    one line per effect: its time, its peak, its level over the bed in the second before it, its tail.
  BED        where the bed enters, breaks, returns and goes out, its level between lines and under speech.
  FINDINGS   a gap the `wordless hold` row fails; a sentence under the margin floor; a stem that should be there and is
             not, or that cannot be read as audio; a voice or a mix that ends before the narration does; a voice that
             is silent at most of the word marks (the audio and the word times do not belong together).

Levels are read on the stems the build wrote before the master. The master applies one gain to the whole mix, so every
difference on the sheet is the difference in the film; the sheet prints that gain once.

`confirm` records that a person listened to this build: out/review/sound_listened.json holds the name, the note and the
sha256 of the film, so a rebuilt film is unconfirmed again. delivery_lines(project) returns the "Sound" section of the
delivery notes: measured and not auditioned, unless that record matches the film. The JSON sheet carries the sha256
of the film it was made for; a sheet of an earlier build, like a narration check of another file
(out/qa/voice_check.json), is named in that section and not quoted. delivery_lines() never raises.

Exit codes: 0 no finding, 1 findings, 2 usage (no project, no narration clock, a project file that cannot be read).
Needs numpy and ffmpeg. No network.
"""
import hashlib
import json
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
SR, HOP = 48000, 0.02
PAUSE_S = 0.4                              # a wordless stretch this long gets a line
SILENT_DBFS = -55.0                        # a pause whose mix stays under this is silent
BED_FLOOR_DBFS = -60.0                     # the bed is out under this
VOICE_RANGE_DB = 35.0                      # a voice window this far under the loud ones is not speech
WORD_EDGE_S = 0.06                         # a word is looked for from this long after its mark to this long before the next
MARGIN_FAIL_LU, MARGIN_LU = 9.0, 12.0      # the `voice over bed` row's floor and target (qa.json voice_over_bed_fail_lu / _lu)
HEADING = 'measured, not heard'


class SheetError(Exception):
    """The sheet cannot be made (usage: exit 2)."""


# ---------------------------------------------------------------- the other modules this sheet reads through
def _import(folder, name):
    d = os.path.normpath(os.path.join(HERE, '..', folder))
    if not os.path.exists(os.path.join(d, name + '.py')):
        return None
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        return __import__(name)
    except Exception:
        return None


def hold_gate():
    """gates/shot_edges_gate.py when it can be imported and still has the four names this sheet uses: the `wordless
    hold` row's own gaps(), check_hold(), silent_phases() and defaults. None otherwise."""
    SE = _import('gates', 'shot_edges_gate')
    return SE if SE is not None and all(hasattr(SE, k) for k in ('gaps', 'check_hold', 'silent_phases', 'D_HOLD')) else None


def gaps_mirror(phases):
    """A mirror of gates/shot_edges_gate.gaps(), used only when that module cannot be imported: [{after, before, t0,
    t1, gap}] between consecutive narration phases, from the end of everything said so far (start + dur of the phase
    that ends last) to the start of the next phase. The selftest holds the two against each other."""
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


def _json(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:             # a file saved with a byte-order mark is still the file
            return json.load(fh)
    except (OSError, ValueError):
        return None


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _rel(path, project):
    return os.path.relpath(path, project).replace('\\', '/')


# ---------------------------------------------------------------- measuring
_CHANNELS = {}


def _wav_channels(path):
    """The channel count in the header of a RIFF WAVE file (any sample format), or None."""
    try:
        with open(path, 'rb') as fh:
            head = fh.read(4096)
    except OSError:
        return None
    if head[:4] != b'RIFF' or head[8:12] != b'WAVE':
        return None
    pos = 12
    while pos + 8 <= len(head):
        size = int.from_bytes(head[pos + 4:pos + 8], 'little')
        if head[pos:pos + 4] == b'fmt ' and pos + 12 <= len(head):
            return int.from_bytes(head[pos + 10:pos + 12], 'little') or None
        pos += 8 + size + (size & 1)
    return None


def channels(path):
    """How many channels the first audio stream of a file has: from the header of a WAV, else through ffprobe. The
    answer is kept for the file as it is now (its size and its time of change), not for the path."""
    try:
        st = os.stat(path)
    except OSError:
        raise RuntimeError('no audio could be read from %s' % os.path.basename(path))
    key = (path, st.st_size, st.st_mtime_ns)
    if key not in _CHANNELS:
        n = _wav_channels(path)
        if n is None:
            r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0', '-show_entries', 'stream=channels', '-of', 'json', path],
                               capture_output=True, text=True)
            try:
                n = max(1, int(json.loads(r.stdout)['streams'][0]['channels']))
            except (ValueError, KeyError, IndexError, TypeError):
                raise RuntimeError('no audio could be read from %s' % os.path.basename(path))
        _CHANNELS[key] = n
    return _CHANNELS[key]


def envelope(path, gain_db=0.0):
    """{rms, peak, n}: the level of every 20 ms of an audio file in dBFS, the mean square over its channels and the
    largest sample, plus `gain_db`. The file is streamed through ffmpeg in its own channel layout (a forced stereo
    upmix of a mono file loses 3 dB); only the two short arrays are kept."""
    ch = channels(path)
    win = int(round(HOP * SR))
    step = win * ch * 4
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-vn', '-map', '0:a:0', '-ar', str(SR), '-f', 'f32le', '-'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    ms, pk, rest = [], [], b''
    while True:
        buf = p.stdout.read(step * 50)
        if not buf:
            break
        buf = rest + buf
        use = len(buf) - len(buf) % step
        rest = buf[use:]
        if use:
            x = np.frombuffer(buf[:use], dtype='<f4').reshape(-1, win * ch).astype(np.float64)
            ms.append((x * x).mean(axis=1))
            pk.append(np.abs(x).max(axis=1))
    p.stdout.close()
    p.wait()
    if not ms:
        raise RuntimeError('no audio could be read from %s' % os.path.basename(path))
    ms, pk = np.concatenate(ms), np.concatenate(pk)
    return {'rms': 10.0 * np.log10(np.maximum(ms, 1e-12)) + gain_db, 'peak': 20.0 * np.log10(np.maximum(pk, 1e-6)) + gain_db, 'n': int(ms.size)}


def _slice(env, t0, t1):
    a, b = max(0, int(math.floor(t0 / HOP + 1e-6))), min(env['n'], int(math.ceil(t1 / HOP - 1e-6)))
    return a, max(a, b)


def mean_db(env, t0, t1):
    """The level over [t0, t1]: the mean of the power, in dBFS. None when the stretch holds no window."""
    a, b = _slice(env, t0, t1)
    return float(10.0 * np.log10(np.mean(10.0 ** (env['rms'][a:b] / 10.0)))) if b > a else None


def max_db(env, t0, t1, key='rms'):
    a, b = _slice(env, t0, t1)
    return float(env[key][a:b].max()) if b > a else None


def momentary(path):
    """Momentary loudness (LUFS) every 100 ms, through gates/audio_gate.py so the sheet and the `voice over bed` row
    read the same numbers. None when that module is not there."""
    AG = _import('gates', 'audio_gate')
    if AG is None or not hasattr(AG, 'momentary_lufs'):
        return None
    try:
        return AG.momentary_lufs(path)
    except Exception:
        return None


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------- the narration clock
def load(project):
    """The project as this sheet needs it: configuration, the clock, the script, the paths of the stems."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    if not isinstance(cfg, dict):
        raise SheetError('%s holds no film.json' % project)
    qa = _json(os.path.join(project, 'qa.json'))
    qa = qa if isinstance(qa, dict) else {}
    name = str(cfg.get('name') or 'film')
    out = os.path.join(project, 'out')
    tl = _json(os.path.join(out, 'timeline.json'))
    vo = _json(os.path.join(project, 'vo', name + '_phases.json'))
    clock = None
    if isinstance(tl, dict) and isinstance(tl.get('phases'), list) and tl['phases']:
        phases, clock = tl['phases'], 'out/timeline.json'
    elif isinstance(vo, dict) and isinstance(vo.get('phases'), list) and vo['phases']:
        phases, clock = vo['phases'], 'vo/%s_phases.json' % name
    else:
        raise SheetError('no narration clock: neither out/timeline.json nor vo/%s_phases.json lists the phases' % name)
    phases = sorted([p for p in phases if isinstance(p, dict) and _num(p.get('start')) and _num(p.get('dur')) and p.get('name') is not None],
                    key=lambda p: float(p['start']))
    words = _json(os.path.join(project, 'vo', name + '_words.json'))
    words = words if isinstance(words, dict) else {}
    P = {'project': project, 'cfg': cfg, 'qa': qa, 'name': name, 'phases': phases, 'clock': clock, 'words': words,
         'have_words': bool(words), 'texts': {}, 'voices': {}, 'sentences_by': 'one line per phase (tools/wording_sheet.py was not found)'}
    WS = _import('tools', 'wording_sheet')
    P['WS'] = WS if WS is not None and hasattr(WS, 'split_sentences') and hasattr(WS, 'load_vo') else None
    if P['WS'] is not None:
        P['sentences_by'] = 'tools/wording_sheet.split_sentences'
        mod, note = P['WS'].load_vo(project)
        scenes, placed = getattr(mod, 'SCENES', None), getattr(mod, 'PLACED', None)
        spec = (scenes.get(name) if isinstance(scenes, dict) else None) or (placed.get(name) if isinstance(placed, dict) else None) or {}
        for p in (spec.get('phases') or spec.get('beats') or []) if isinstance(spec, dict) else []:
            if isinstance(p, dict) and p.get('name') is not None and str(p.get('text') or '').strip():
                P['texts'][str(p['name'])] = ' '.join(str(p['text']).split())
                P['voices'][str(p['name'])] = str(p.get('voice') or '')
        if not P['texts']:
            P['sentences_by'] = 'one line per phase (%s)' % (note or 'vo_script.py has no phases for "%s"' % name)
    f = lambda rel: os.path.join(project, rel)
    P['stem_vo'], P['track'] = f('out/stem_vo_%s.wav' % name), f('vo_%s.mp3' % name)
    P['stem_bed'] = f('out/stem_bed_%s.wav' % name)
    P['master'] = f('out/master_%s.wav' % name)
    P['film'] = f(cfg.get('output') or 'out/%s.mp4' % name)
    sfx = cfg.get('sfx')
    P['sfx_auto'] = isinstance(sfx, dict) and bool(sfx.get('auto'))
    P['sfx_stem'] = f('out/sfx_%s.wav' % name) if P['sfx_auto'] else (f(sfx) if isinstance(sfx, str) and sfx.strip() else None)
    P['sfx_gain'] = 0.0 if P['sfx_auto'] else (float(cfg['sfx_db']) if _num(cfg.get('sfx_db')) else -5.0)
    P['cues'] = f('out/cues_%s.json' % name)
    return P


def word_list(P):
    """[{t, d, w, phase, k}] every word mark on the film clock, in time order."""
    out = []
    for p in P['phases']:
        for k, m in enumerate(P['words'].get(str(p['name'])) or []):
            if isinstance(m, dict) and _num(m.get('t')) and str(m.get('w') or '').strip():
                out.append({'t': float(p['start']) + float(m['t']), 'd': float(m['d']) if _num(m.get('d')) and m['d'] > 0 else None,
                            'w': str(m['w']).strip(), 'phase': str(p['name']), 'k': k})
    return sorted(out, key=lambda w: (w['t'], w['phase'], w['k']))


def word_ends(W, voice, limit):
    """([end of each word], how, (looked, sounding)): 'voice' = the last 20 ms window in which the voice is still
    sounding before the next word's time (a window counts when it is within 35 dB of the voice's loud windows);
    'marks' = the mark's own length d; 'estimate' = 0.35 s after the mark, or just before the next one (the caption
    lane's rule). `looked` counts the words that had a window to look in, `sounding` those in which the voice was
    found: a voice file that belongs to these word times sounds at nearly all of them."""
    ends, how, looked, sounding = [], 'estimate', 0, 0
    thr = None
    if voice is not None:
        loud = voice['rms'][voice['rms'] > -70.0]
        thr = max((float(np.percentile(loud, 95)) if loud.size else -20.0) - VOICE_RANGE_DB, -75.0)
        how = 'voice'
    elif W and all(w['d'] is not None for w in W):
        how = 'marks'
    for i, w in enumerate(W):
        nxt = W[i + 1]['t'] if i + 1 < len(W) else None
        if voice is not None:
            stop = min(nxt - WORD_EDGE_S if nxt is not None else limit, w['t'] + 4.0)
            a, b = _slice(voice, w['t'] + WORD_EDGE_S, stop)
            hit = np.flatnonzero(voice['rms'][a:b] >= thr) if b > a else np.array([], dtype=int)
            end = (a + int(hit[-1]) + 1) * HOP if hit.size else w['t'] + WORD_EDGE_S
            looked += 1 if stop - (w['t'] + WORD_EDGE_S) >= 2 * HOP else 0
            sounding += 1 if hit.size and stop - (w['t'] + WORD_EDGE_S) >= 2 * HOP else 0
        elif w['d'] is not None:
            end = w['t'] + w['d']
        else:
            end = w['t'] + 0.35 if nxt is None else min(w['t'] + 0.35, nxt - 0.03)
        ends.append(max(w['t'], min(end, nxt) if nxt is not None else end))
    return ends, how, (looked, sounding)


_WORD = re.compile(r"[^\W_][\w'\u2019-]*")


def sentences(P, W, ends):
    """[{n, phase, voice_name, text, t0, t1, words, wps, approx, w0, w1}]: one row per sentence of every phase that has word
    marks. The sentences come from tools/wording_sheet.split_sentences; a sentence's words are counted the way the
    pace gate counts them, and its times are those of its first and last word mark. When the marks of a phase are not
    one per written word the sentence times are spread by share and marked approximate."""
    rows = []
    by = {}
    for i, w in enumerate(W):
        by.setdefault(w['phase'], []).append(i)
    for p in P['phases']:
        name = str(p['name'])
        idx = by.get(name) or []
        if not idx:
            continue
        text = P['texts'].get(name) or ' '.join(W[i]['w'] for i in idx)
        spans = P['WS'].split_sentences(text) if P['WS'] is not None and name in P['texts'] else [(0, len(text))]
        spans = [(a, b) for a, b in spans if _WORD.search(text[a:b])] or [(0, len(text))]
        ntext = sum(len([t for t in text[a:b].split() if _WORD.search(t)]) for a, b in spans)
        exact = ntext == len(idx)
        done = 0
        for a, b in spans:
            k = len([t for t in text[a:b].split() if _WORD.search(t)])
            if exact:
                i0, i1 = done, done + k
            else:
                i0, i1 = int(round(done * len(idx) / float(max(1, ntext)))), int(round((done + k) * len(idx) / float(max(1, ntext))))
            i0 = min(i0, len(idx) - 1)
            i1 = min(max(i1, i0 + 1), len(idx))
            done += k
            t0, t1 = W[idx[i0]]['t'], ends[idx[i1 - 1]]
            n = len(_WORD.findall(text[a:b]))
            rows.append({'phase': name, 'voice_name': P['voices'].get(name, ''), 'text': text[a:b].strip(), 't0': t0, 't1': max(t1, t0 + 0.02),
                         'words': n, 'approx': not exact, 'w0': idx[i0], 'w1': idx[i1 - 1]})
    rows.sort(key=lambda r: r['t0'])
    for n, r in enumerate(rows, 1):
        r['n'], r['wps'] = n, r['words'] / (r['t1'] - r['t0'])
    return rows


# ---------------------------------------------------------------- pauses, effects, bed
def through(a, b, bed, sfx, mix, events):
    """What plays through the wordless stretch [a, b]: the bed's level, the effects that sound in it, the mix."""
    r = {'bed_db': None, 'effects': [], 'mix_db': None, 'silent': None}
    if bed is not None:
        v = mean_db(bed, a, b)
        r['bed_db'] = None if v is None or v < BED_FLOOR_DBFS else round(v, 1)
    r['effects'] = [{'id': e['id'], 'sound': e['sound'], 't': round(e['t'], 2)} for e in events if e['t0'] < b and e['t1'] > a]
    inner = (a + WORD_EDGE_S, b - WORD_EDGE_S) if b - a > 4 * WORD_EDGE_S else (a, b)
    if mix is not None:
        r['mix_db'] = max_db(mix, *inner)
    else:
        parts = [10.0 ** (max_db(e, *inner) / 10.0) for e in (bed, sfx) if e is not None and max_db(e, *inner) is not None]
        r['mix_db'] = 10.0 * math.log10(sum(parts)) if parts else None
    if r['mix_db'] is not None:
        r['mix_db'] = round(max(r['mix_db'], -120.0), 1)
        r['silent'] = r['mix_db'] < SILENT_DBFS
    else:
        r['silent'] = bed is None and sfx is None                # a film with no bed and no effects is silent between words
    return r


def effect_rows(P, sfx, bed, notes):
    """[{id, sound, kind, t, t0, t1, peak_db, over_bed_db, tail_s, detected}]: the placed cues (out/cues_<name>.json) read
    on the effects stem, or, for a hand-made stem, the events found on it (a stretch over -60 dBFS, 0.25 s apart)."""
    rows = []
    if sfx is None:
        return rows
    doc = _json(P['cues']) if P['sfx_auto'] else None
    if isinstance(doc, dict) and isinstance(doc.get('cues'), list):
        for c in doc['cues']:
            if isinstance(c, dict) and _num(c.get('start')) and _num(c.get('t')):
                rows.append({'id': str(c.get('id', '')), 'sound': str(c.get('sfx') or c.get('kind') or ''), 'kind': str(c.get('kind') or ''),
                             't': float(c['t']), 't0': float(c['start']), 't1': float(c['start']) + (float(c['dur']) if _num(c.get('dur')) else 1.0), 'detected': False})
    else:
        if P['sfx_auto']:
            notes.append('out/cues_%s.json was not found: the effects were found on the stem' % P['name'])
        on = sfx['rms'] > BED_FLOOR_DBFS
        k, n = 0, sfx['n']
        gap = int(round(0.25 / HOP))
        while k < n:
            if not on[k]:
                k += 1
                continue
            e = k
            while e < n and (on[e] or on[e:e + gap].any()):
                e += 1
            rows.append({'id': 'event %d' % (len(rows) + 1), 'sound': '', 'kind': '', 't': k * HOP, 't0': k * HOP, 't1': e * HOP, 'detected': True})
            k = e
    rows.sort(key=lambda r: (r['t0'], r['id']))
    for i, r in enumerate(rows):
        stop = min(r['t1'], rows[i + 1]['t0']) if i + 1 < len(rows) and rows[i + 1]['t0'] > r['t0'] else r['t1']
        a, b = _slice(sfx, r['t0'], max(stop, r['t0'] + HOP))
        if b <= a:
            r.update(peak_db=None, over_bed_db=None, tail_s=None)
            continue
        kp = a + int(np.argmax(sfx['peak'][a:b]))
        loud = float(sfx['rms'][a:b].max())                      # its loudest 20 ms
        r['peak_db'] = round(float(sfx['peak'][kp]), 1)
        if r['detected']:
            r['t'] = kp * HOP
        under = mean_db(bed, max(0.0, r['t'] - 1.0), r['t']) if bed is not None else None
        r['over_bed_db'] = round(loud - under, 1) if under is not None and under >= BED_FLOOR_DBFS else None
        floor = max(float(sfx['rms'][kp]) - 40.0, -70.0)
        live = np.flatnonzero(sfx['rms'][kp:b] >= floor)
        r['tail_s'] = round((int(live[-1]) + 1) * HOP, 2) if live.size else 0.0
    return rows


def bed_parts(bed, speech):
    """{enters, near_level_at, breaks, down_6db_at, out, between_db, under_speech_db}: the bed read in 0.2 s blocks. It
    is in while a block is over -60 dBFS; a way out shorter than half a second is not a break. `between_db` is its
    median level outside the spoken sentences, `under_speech_db` inside them. near_level_at is the first block within
    6 dB of the between-lines level, down_6db_at the end of the last such block."""
    k = int(round(0.2 / HOP))
    n = bed['n'] // k
    if n < 2:
        return None
    lvl = 10.0 * np.log10(np.mean((10.0 ** (bed['rms'][:n * k] / 10.0)).reshape(n, k), axis=1))
    on = lvl > BED_FLOOR_DBFS
    if not on.any():
        return {'enters': None, 'out': None, 'breaks': [], 'between_db': None, 'under_speech_db': None, 'near_level_at': None, 'down_6db_at': None}
    runs, i = [], 0
    while i < n:
        if on[i]:
            j = i
            while j < n and on[j]:
                j += 1
            runs.append([i, j])
            i = j
        else:
            i += 1
    merged = [runs[0]]
    for a, b in runs[1:]:
        if (a - merged[-1][1]) * 0.2 < 0.5 - 1e-9:
            merged[-1][1] = b
        else:
            merged.append([a, b])
    def comes(block):                                            # the first 20 ms over the floor in the block where a run starts
        hit = np.flatnonzero(bed['rms'][block * k:(block + 1) * k] > BED_FLOOR_DBFS)
        return (block * k + (int(hit[0]) if hit.size else 0)) * HOP

    def goes(block):                                             # the end of the last 20 ms over the floor in the block where a run ends
        hit = np.flatnonzero(bed['rms'][(block - 1) * k:block * k] > BED_FLOOR_DBFS)
        return ((block - 1) * k + (int(hit[-1]) + 1 if hit.size else k)) * HOP
    enters, out = comes(merged[0][0]), goes(merged[-1][1])
    t = (np.arange(n) + 0.5) * 0.2
    spoken = np.zeros(n, dtype=bool)
    for a, b in speech:
        spoken |= (t >= a - 0.1) & (t <= b + 0.1)
    live = np.zeros(n, dtype=bool)
    for a, b in merged:
        live[a:b] = True
    between = lvl[live & ~spoken]
    under = lvl[live & spoken]
    ref = float(np.median(between)) if between.size else float(np.percentile(lvl[live], 75))
    near = np.flatnonzero(live & (lvl >= ref - 6.0))
    return {'enters': round(enters, 2), 'out': round(out, 2),
            'breaks': [[round(goes(merged[i][1]), 2), round(comes(merged[i + 1][0]), 2)] for i in range(len(merged) - 1)],
            'between_db': round(float(np.median(between)), 1) if between.size else None,
            'under_speech_db': round(float(np.median(under)), 1) if under.size else None,
            'near_level_at': round(float(near[0]) * 0.2, 2) if near.size else None,
            'down_6db_at': round(float(near[-1] + 1) * 0.2, 2) if near.size else None}


# ---------------------------------------------------------------- a person listened
def listened(project, film):
    """('confirmed' | 'stale' | 'none', record): whether a person confirmed listening to this very build."""
    rec = _json(os.path.join(project, 'out', 'review', 'sound_listened.json'))
    if not isinstance(rec, dict) or not str(rec.get('by') or '').strip():
        return 'none', None
    if not os.path.exists(film) or rec.get('sha256') != sha256_of(film):
        return 'stale', rec
    return 'confirmed', rec


def confirm(project, by, note=''):
    """Record that `by` listened to the film as it is built now. Returns the record."""
    P = load(project)
    if not str(by or '').strip():
        raise SheetError('confirm needs --by "<name>"')
    if not os.path.exists(P['film']):
        raise SheetError('there is no film to confirm: %s' % _rel(P['film'], P['project']))
    rec = {'by': str(by).strip(), 'note': ' '.join(str(note or '').split()), 'film': _rel(P['film'], P['project']), 'sha256': sha256_of(P['film'])}
    d = os.path.join(P['project'], 'out', 'review')
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, 'sound_listened.json'), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(rec, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    return rec


# ---------------------------------------------------------------- the sheet
def build(project, pause_min=PAUSE_S):
    """The whole sheet as one dict. Nothing in it depends on when it was made."""
    P = load(project)
    name, proj = P['name'], P['project']
    notes, findings = [], []
    W = word_list(P)
    if not W:
        raise SheetError('no word times: vo/%s_words.json holds no word of the phases on the clock' % name)
    has_bed = bool(P['cfg'].get('bed'))

    def read(path, what, gain_db=0.0):
        """The levels of an audio file, or None and a finding when the file is there and cannot be decoded."""
        try:
            return envelope(path, gain_db)
        except RuntimeError:
            findings.append('%s is there and could not be read as audio: %s was not measured' % (_rel(path, proj), what))
            return None
    voice_path = P['stem_vo'] if os.path.exists(P['stem_vo']) else P['track'] if os.path.exists(P['track']) else None
    voice = read(voice_path, 'the voice') if voice_path else None
    if voice is None and voice_path:
        voice_path = None
    if voice_path == P['track']:
        notes.append('out/stem_vo_%s.wav was not found: the voice was read on the narration track vo_%s.mp3' % (name, name))
    elif voice is None:
        notes.append('no voice audio was read: word ends and pauses come from the word marks alone')
    bed = None
    if has_bed and os.path.exists(P['stem_bed']):
        bed = read(P['stem_bed'], 'the bed')
    elif has_bed:
        findings.append('film.json names a bed and out/stem_bed_%s.wav is missing: the bed was not measured (build the film first)' % name)
    sfx = None
    if P['sfx_stem'] and os.path.exists(P['sfx_stem']):
        sfx = read(P['sfx_stem'], 'the effects', P['sfx_gain'])
    elif P['sfx_stem']:
        findings.append('film.json asks for effects and %s is missing: the effects were not measured (build the film first)' % _rel(P['sfx_stem'], proj))
    mix_path = P['master'] if os.path.exists(P['master']) else P['film'] if os.path.exists(P['film']) else None
    mix = read(mix_path, 'the mix') if mix_path else None
    if mix is None:
        mix_path = None
    narration_end = max(float(p['start']) + float(p['dur']) for p in P['phases'])
    total = (mix['n'] if mix is not None else voice['n'] if voice is not None else 0) * HOP or narration_end
    for env, path, what in ((voice, voice_path, 'the voice'), (mix, mix_path, 'the mix')):
        if env is not None and env['n'] * HOP < narration_end - 0.5:     # a stem from another build, or a build that stopped early
            findings.append('%s (%s) is %.2f s long and the narration runs to %.2f s: what the sheet says past %.2f s was not measured' % (
                what, _rel(path, proj), env['n'] * HOP, narration_end, env['n'] * HOP))
    ends, ends_by, (looked, sounding) = word_ends(W, voice, total)
    if voice is not None and looked >= 4 and sounding < 0.5 * looked:
        findings.append('%s is silent at %d of the %d word marks it was read at: the voice audio and the word times do not belong together, so '
                        'the pauses on this sheet cannot be relied on' % (_rel(voice_path, proj), looked - sounding, looked))
    S = sentences(P, W, ends)
    speaking = sum(s['t1'] - s['t0'] for s in S)
    n_words = sum(s['words'] for s in S)
    mean_wps = n_words / speaking if speaking > 0 else 0.0
    # loudness of each sentence, read like the `voice over bed` row reads the film
    V = momentary(voice_path) if voice_path else None
    B = momentary(P['stem_bed']) if bed is not None else None
    if voice_path and V is None:
        notes.append('gates/audio_gate.py could not be used: sentence loudness is dBFS RMS on the 20 ms windows, not LUFS')
    unit = 'LUFS' if V is not None else 'dBFS'
    floor_lu = float(P['qa'].get('voice_over_bed_fail_lu', MARGIN_FAIL_LU)) if _num(P['qa'].get('voice_over_bed_fail_lu', MARGIN_FAIL_LU)) else MARGIN_FAIL_LU
    target_lu = float(P['qa'].get('voice_over_bed_lu', MARGIN_LU)) if _num(P['qa'].get('voice_over_bed_lu', MARGIN_LU)) else MARGIN_LU
    top = None
    if V is not None:
        frames = np.concatenate([V[int(s['t0'] * 10):int(math.ceil(s['t1'] * 10))] for s in S]) if S else np.array([])
        top = float(frames.max()) if frames.size else None
    for s in S:
        s.update(voice=None, bed=None, margin=None)
        if V is not None and top is not None:
            a, b = int(math.floor(s['t0'] * 10)), min(int(math.ceil(s['t1'] * 10)), V.size, B.size if B is not None else V.size)
            v = V[a:b]
            keep = v > top - 30.0                                # the voiced frames, as the `voice over bed` row picks them
            both = keep & (B[a:b] > -70.0) if B is not None else None
            if both is not None and both.sum() >= 2:             # the bed sounds under this sentence
                keep = both
                s['bed'] = round(float(np.median(B[a:b][keep])), 1)
                s['margin'] = round(float(np.median(v[keep] - B[a:b][keep])), 1)
            if keep.any():
                s['voice'] = round(float(np.median(v[keep])), 1)
        elif voice is not None:
            s['voice'] = None if mean_db(voice, s['t0'], s['t1']) is None else round(mean_db(voice, s['t0'], s['t1']), 1)
            if bed is not None and mean_db(bed, s['t0'], s['t1']) is not None and mean_db(bed, s['t0'], s['t1']) >= BED_FLOOR_DBFS:
                s['bed'] = round(mean_db(bed, s['t0'], s['t1']), 1)
                s['margin'] = round(s['voice'] - s['bed'], 1) if s['voice'] is not None else None
        s['vs_mean'] = round(100.0 * (s['wps'] / mean_wps - 1.0)) if mean_wps > 0 else 0
        if s['margin'] is not None and unit == 'LUFS':
            if s['margin'] < floor_lu - 1e-9:
                findings.append('sentence %d (%s, %.2f s): the voice is %.1f LU over the bed, under the floor of %.0f LU the `voice over bed` row holds the film to' % (
                    s['n'], s['phase'], s['t0'], s['margin'], floor_lu))
            elif s['margin'] < target_lu - 1e-9:
                notes.append('sentence %d (%s): margin %.1f LU, under the target of %.0f LU' % (s['n'], s['phase'], s['margin'], target_lu))
    # effects first: the pauses name the ones that sound in them
    E = effect_rows(P, sfx, bed, notes)
    # the gaps between phases, as the `wordless hold` row measures and judges them
    SE = hold_gate()
    gaps_by = 'gates/shot_edges_gate.gaps (imported)' if SE is not None else 'a mirror of gates/shot_edges_gate.gaps (that module could not be imported)'
    G = [dict(g, declared=None, verdict=None) for g in (SE.gaps(P['phases']) if SE is not None else gaps_mirror(P['phases']))]
    judged = False
    if SE is None:
        notes.append('gates/shot_edges_gate.py could not be imported: the phase gaps are listed without the verdict of the `wordless hold` row')
    if SE is not None:
        block = P['qa'].get('wordless_hold')
        hold = dict(SE.D_HOLD)
        hold.update(block if isinstance(block, dict) else {})
        ctx = {'project': proj, 'name': name, 'cfg': P['cfg'], 'qa': P['qa']}
        try:
            silent, _note = SE.silent_phases(ctx)
            G = SE.check_hold(P['phases'], hold, P['cfg'].get('bed'), silent)['gaps']
            judged = True
        except Exception as e:                                   # a qa.json block the row itself would refuse
            notes.append('the `wordless hold` verdicts could not be computed (%s): the gaps are listed without them' % type(e).__name__)
        try:                                                     # the sheet judges every film; the row only one that switches it on
            row_on = SE.EG.switch(ctx, 'wordless_hold')[0] == 'on'
        except Exception:
            row_on = True
        off = '' if row_on else ' That row is not switched on in this project (qa.json "wordless_hold").'
        for g in G:
            if g.get('verdict') == 'fail':
                findings.append("%.2f s between '%s' and '%s' (%.2f-%.2f s) with no music bed: over the %.1f s the `wordless hold` row allows. Shorten the pause, or declare the hold.%s" % (
                    g['gap'], g['after'], g['before'], g['t0'], g['t1'], float(hold['fail']), off))
            elif g.get('verdict') == 'warn':
                notes.append("%.2f s between '%s' and '%s' with no music bed: over the %.1f s at which the `wordless hold` row warns" % (g['gap'], g['after'], g['before'], float(hold['warn'])))
    # pauses, word to word
    pauses = []
    for i in range(len(W) - 1):
        a, b = ends[i], W[i + 1]['t']
        if b - a < pause_min - 1e-9:
            continue
        row = {'t0': a, 't1': b, 'len': b - a, 'after': W[i]['w'], 'after_phase': W[i]['phase'], 'before': W[i + 1]['w'], 'before_phase': W[i + 1]['phase'], 'gap': None}
        if W[i]['phase'] != W[i + 1]['phase']:
            row['gap'] = next((g for g in G if g['before'] == W[i + 1]['phase']), None)
        row.update(through(a, b, bed, sfx, mix, E))
        pauses.append(row)
    head = dict({'t0': 0.0, 't1': W[0]['t'], 'len': W[0]['t']}, **through(0.0, W[0]['t'], bed, sfx, mix, E))
    tail = dict({'t0': ends[-1], 't1': max(total, ends[-1]), 'len': max(total, ends[-1]) - ends[-1]}, **through(ends[-1], max(total, ends[-1]), bed, sfx, mix, E))
    BP = bed_parts(bed, [(s['t0'], s['t1']) for s in S]) if bed is not None else None
    gain = None
    if os.path.exists(P['master']) and voice_path == P['stem_vo'] and mix is not None:
        # the master's one gain: the mix against the voice stem in the windows where the voice is at its loudest and
        # everything else is far under it
        m = min(voice['n'], mix['n'])
        loud = voice['rms'][:m]
        if (loud > -70.0).any():
            sel = loud > float(np.percentile(loud[loud > -70.0], 95)) - 6.0
            gain = round(float(np.median(mix['rms'][:m][sel] - loud[sel])), 1) if sel.any() else None
    state, rec = listened(proj, P['film'])
    return {
        'sheet': 'sound', 'heading': HEADING, 'name': name, 'film': _rel(P['film'], proj) if os.path.exists(P['film']) else None,
        'film_sha256': sha256_of(P['film']) if os.path.isfile(P['film']) else None,      # which build the sheet was made for
        'listened': {'state': state, 'by': rec.get('by') if rec else None, 'note': rec.get('note') if rec else None},
        'inputs': {'clock': P['clock'], 'phases': len(P['phases']), 'narration_s': round(narration_end, 2),
                   'words': 'vo/%s_words.json' % name, 'word_ends': ends_by, 'sentences': P['sentences_by'],
                   'voice': _rel(voice_path, proj) if voice_path else None, 'bed': _rel(P['stem_bed'], proj) if bed is not None else None,
                   'effects': _rel(P['sfx_stem'], proj) if sfx is not None else None,
                   'cues': _rel(P['cues'], proj) if sfx is not None and P['sfx_auto'] and os.path.exists(P['cues']) else None,
                   'mix': _rel(mix_path, proj) if mix_path else None, 'gaps': gaps_by, 'master_gain_db': gain, 'loudness_unit': unit,
                   'bed_configured': has_bed, 'effects_configured': bool(P['sfx_stem']), 'length_s': round(total, 2)},
        'narration': {'sentences': [{'n': s['n'], 'phase': s['phase'], 'voice_name': s['voice_name'],
                                     't0': round(s['t0'], 2), 't1': round(s['t1'], 2), 'words': s['words'], 'wps': round(s['wps'], 2), 'vs_mean_pct': s['vs_mean'],
                                     'voice': s['voice'], 'bed': s['bed'], 'margin': s['margin'], 'approx': s['approx'], 'text': s['text']} for s in S],
                      'words': n_words, 'speaking_s': round(speaking, 2), 'mean_wps': round(mean_wps, 2)},
        'pauses': [dict(p, t0=round(p['t0'], 2), t1=round(p['t1'], 2), len=round(p['len'], 2),
                        gap=None if p['gap'] is None else {k: p['gap'].get(k) for k in ('after', 'before', 't0', 't1', 'gap', 'declared', 'verdict')}) for p in pauses],
        'head': dict(head, t0=0.0, t1=round(head['t1'], 2), len=round(head['len'], 2)),
        'tail': dict(tail, t0=round(tail['t0'], 2), t1=round(tail['t1'], 2), len=round(tail['len'], 2)),
        'phase_gaps': [{k: g.get(k) for k in ('after', 'before', 't0', 't1', 'gap', 'declared', 'verdict')} for g in G],
        'phase_gaps_judged': judged,
        'effects': [{'id': e['id'], 'sound': e['sound'], 't': round(e['t'], 2), 'peak_db': e.get('peak_db'), 'over_bed_db': e.get('over_bed_db'),
                     'tail_s': e.get('tail_s'), 'detected': e['detected']} for e in E],
        'bed': BP, 'findings': findings, 'notes': notes,
    }


def _db(v, unit=''):
    return '-' if v is None else '%.1f%s' % (v, unit)


def _plays(r, has_bed, has_fx):
    """One phrase for what plays through a wordless stretch."""
    parts = []
    if r['bed_db'] is not None:
        parts.append('bed %.1f dBFS' % r['bed_db'])
    elif has_bed:
        parts.append('bed out')
    for e in r['effects'][:3]:
        parts.append('%s at %.2f' % (e['sound'] or e['id'], e['t']))
    if len(r['effects']) > 3:
        parts.append('+%d more effects' % (len(r['effects']) - 3))
    if r['silent']:
        why = ('no bed and no effect%s' % ('' if not has_bed and not has_fx else ' was measured') if r['mix_db'] is None else
               'digital silence' if r['mix_db'] <= -100.0 else 'mix %.1f dBFS, under %.0f' % (r['mix_db'], SILENT_DBFS))
        return 'silent (%s)' % why if not parts else ', '.join(parts) + '; silent (%s)' % why
    if r['mix_db'] is not None:
        parts.append('mix %.1f dBFS' % r['mix_db'])
    return ', '.join(parts) if parts else 'not measured'


def render(S):
    """The sheet as text."""
    I, N = S['inputs'], S['narration']
    L = ['SOUND SHEET  %s%s%s' % (S['film'] or S['name'], ' ' * max(4, 62 - len(S['film'] or S['name'])), S['heading']),
         'Computed from the stems the build wrote and from the narration\'s word times. Nobody listened to make it.']
    st = S['listened']
    L.append('listened   ' + ('%s confirmed listening to this build%s' % (st['by'], ': %s' % st['note'] if st['note'] else '') if st['state'] == 'confirmed'
                              else 'a confirmation by %s is for an earlier build of the film' % st['by'] if st['state'] == 'stale'
                              else 'nobody has confirmed listening to this film'))
    L += ['', 'INPUTS',
          '  clock     %s (%d phases, narration ends at %.2f s, the sound runs %.2f s)' % (I['clock'], I['phases'], I['narration_s'], I['length_s']),
          '  words     %s; word ends from %s' % (I['words'], {'voice': 'the voice', 'marks': 'the marks\' own lengths', 'estimate': 'an estimate (0.35 s after the mark)'}[I['word_ends']]),
          '  sentences %s' % I['sentences'],
          '  voice     %s' % (I['voice'] or 'not found'),
          '  bed       %s' % (I['bed'] or ('configured, stem not found' if I['bed_configured'] else 'none (film.json "bed" is empty)')),
          '  effects   %s' % ((I['effects'] + (', ' + I['cues'] if I['cues'] else '')) if I['effects'] else ('configured, stem not found' if I['effects_configured'] else 'none')),
          '  mix       %s%s' % (I['mix'] or 'not found', '; the master is %+.1f dB over the stems' % I['master_gain_db'] if I['master_gain_db'] is not None else ''),
          '  gaps      %s' % I['gaps']]
    u = I['loudness_unit']
    L += ['', 'NARRATION  %d sentences, %d words, %.2f words a second while speaking' % (len(N['sentences']), N['words'], N['mean_wps']),
          '    #  phase       voice        start      end  words   w/s  vs mean  voice %-4s  bed %-4s  margin  text' % (u, u)]
    for s in N['sentences']:
        L.append('  %3d  %-10s  %-10s %7.2f %s%7.2f  %5d  %4.2f  %+5d %%  %10s  %8s  %6s  %s' % (
            s['n'], s['phase'][:10], s['voice_name'][:10], s['t0'], '~' if s['approx'] else ' ', s['t1'], s['words'], s['wps'], s['vs_mean_pct'],
            _db(s['voice']), _db(s['bed']), _db(s['margin']), s['text'] if len(s['text']) <= 64 else s['text'][:61] + '...'))
    has_bed, has_fx = I['bed'] is not None, I['effects'] is not None
    L += ['', 'PAUSES  %d of %.2f s or more, word to word' % (len(S['pauses']), PAUSE_S if not S.get('pause_min') else S['pause_min']),
          '     from       to  length  between                                   through it']
    h, tl = S['head'], S['tail']
    L.append('  %7.2f  %7.2f  %6.2f  %-40s  %s' % (h['t0'], h['t1'], h['len'], 'the start and the first word', _plays(h, has_bed, has_fx)))
    for p in S['pauses']:
        where = '"%s" and "%s"' % (p['after'], p['before']) + ('' if p['after_phase'] == p['before_phase'] else ' (%s | %s)' % (p['after_phase'], p['before_phase']))
        L.append('  %7.2f  %7.2f  %6.2f  %-40s  %s' % (p['t0'], p['t1'], p['len'], where if len(where) <= 40 else where[:37] + '...', _plays(p, has_bed, has_fx)))
    L.append('  %7.2f  %7.2f  %6.2f  %-40s  %s' % (tl['t0'], tl['t1'], tl['len'], 'the last word and the end', _plays(tl, has_bed, has_fx)))
    L += ['', 'PHASE GAPS  %d, as the `wordless hold` row measures them: the end of a phase\'s audio to the start of the next' % len(S['phase_gaps']),
          '  after       before         from       to     gap  verdict']
    for g in S['phase_gaps']:
        v = g.get('verdict')
        verdict = ('declared: %s' % g['declared']) if v == 'declared' else 'a music bed plays: not judged' if v == 'bed' else v if v else ('-' if S['phase_gaps_judged'] else 'not judged')
        L.append('  %-10s  %-10s  %7.2f  %7.2f  %6.2f  %s' % (str(g['after'])[:10], str(g['before'])[:10], g['t0'], g['t1'], g['gap'], verdict))
    if S['effects']:
        L += ['', 'EFFECTS  %d%s' % (len(S['effects']), ' found on the stem' if S['effects'][0]['detected'] else ' placed'),
              '     time  sound         id                    peak dBFS  over the bed  tail s']
        for e in S['effects']:
            L.append('  %7.2f  %-12s  %-20s  %9s  %12s  %6s' % (e['t'], e['sound'][:12] or '-', e['id'][:20], _db(e['peak_db']),
                                                              '-' if e['over_bed_db'] is None else '%+.1f dB' % e['over_bed_db'], '-' if e['tail_s'] is None else '%.2f' % e['tail_s']))
    else:
        L += ['', 'EFFECTS  %s' % ('none measured' if I['effects_configured'] else 'none')]
    b = S['bed']
    if b is None:
        L += ['', 'BED  %s' % ('not measured' if I['bed_configured'] else 'none')]
    elif b['enters'] is None:
        L += ['', 'BED  the stem is silent (under %.0f dBFS throughout)' % BED_FLOOR_DBFS]
    else:
        L += ['', 'BED',
              '  enters   %.2f s%s' % (b['enters'], ', within 6 dB of its level between lines at %.2f s' % b['near_level_at'] if b['near_level_at'] is not None else ''),
              '  level    %s dBFS between lines, %s dBFS under speech%s' % (_db(b['between_db']), _db(b['under_speech_db']),
                                                                         ' (%.1f dB down)' % (b['between_db'] - b['under_speech_db']) if b['between_db'] is not None and b['under_speech_db'] is not None else '')]
        for x, y in b['breaks']:
            L.append('  breaks   %.2f s, returns %.2f s (%.2f s under %.0f dBFS)' % (x, y, y - x, BED_FLOOR_DBFS))
        if b['down_6db_at'] is not None and b['out'] - b['down_6db_at'] >= 0.3:
            L.append('  fades    6 dB down from %.2f s, out at %.2f s' % (b['down_6db_at'], b['out']))
        else:
            L.append('  goes out %.2f s' % b['out'])
    L += ['', 'FINDINGS  %d' % len(S['findings'])] + ['  - ' + f for f in S['findings']]
    if S['notes']:
        L += ['', 'NOTES'] + ['  - ' + n for n in S['notes']]
    return '\n'.join(L) + '\n'


def write(project, S=None, out_dir=None):
    """Write out/sound_sheet.txt and out/sound_sheet.json. Returns (S, [paths])."""
    S = build(project) if S is None else S
    d = out_dir or os.path.join(os.path.abspath(project), 'out')
    os.makedirs(d, exist_ok=True)
    paths = [os.path.join(d, 'sound_sheet.txt'), os.path.join(d, 'sound_sheet.json')]
    with open(paths[0], 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(render(S))
    with open(paths[1], 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(S, fh, indent=1, sort_keys=True, ensure_ascii=False)
        fh.write('\n')
    return S, paths


def delivery_lines(project, film=None, level=2):
    """The "Sound" section of the delivery notes, as Markdown lines: whether a person listened, what the sheet counted,
    its findings, and the transcript paragraph of the voice gate when that ran (out/qa/voice_check.txt). `film` is
    the file the notes are about (default: film.json "output"; a delivery passes the delivered file, which has the
    draft's bytes under another name); `level` is the depth of the heading. It never raises: a sheet it cannot
    follow is a sheet that was not made. A sheet or a transcript that was made for another build of the film (their
    sha256 says so) is named and not quoted."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    cfg = cfg if isinstance(cfg, dict) else {}
    film = os.path.abspath(film) if film else os.path.join(project, str(cfg.get('output') or 'out/%s.mp4' % (cfg.get('name') or 'film')))
    try:
        sha = sha256_of(film) if os.path.isfile(film) else None
        state, rec = listened(project, film)
    except OSError:
        sha, state, rec = None, 'none', None
    L = ['#' * max(1, int(level)) + ' Sound', '']
    if state == 'confirmed':
        L.append('%s listened to this build of the film%s.' % (rec['by'], ': %s' % rec['note'] if rec.get('note') else ''))
    elif state == 'stale':
        L.append('The sound of this build was measured, not auditioned. %s confirmed listening to an earlier build; this one has not been listened to.' % rec['by'])
    else:
        L.append('The sound was measured, not auditioned: nobody has confirmed listening to this film.')
    S = _json(os.path.join(project, 'out', 'sound_sheet.json'))
    try:
        if not isinstance(S, dict) or S.get('sheet') != 'sound':
            raise KeyError('sheet')
        if sha and S.get('film_sha256') and S['film_sha256'] != sha:
            sheet = ['The sound sheet in `out/` was made for an earlier build of the film and is not quoted here (`python audio/sound_sheet.py` makes it again).']
        else:
            N, P = S['narration'], S['pauses']
            longest = max(P, key=lambda p: p['len']) if P else None
            sheet = ['Sound sheet (`out/sound_sheet.txt`): %d narration sentences at %.2f words a second; %d pauses of 0.4 s or more%s; %d effects; %s.' % (
                len(N['sentences']), N['mean_wps'], len(P), ' (the longest %.2f s, after "%s")' % (longest['len'], longest['after']) if longest else '', len(S['effects']),
                'no music bed' if S['bed'] is None or S['bed'].get('enters') is None else 'the bed plays from %.2f to %.2f s' % (S['bed']['enters'], S['bed']['out']))]
            sheet += ['', 'Findings: %s' % ('none.' if not S['findings'] else '')] + ['- ' + str(f) for f in S['findings']]
    except (KeyError, TypeError, ValueError, AttributeError):
        sheet = ['No sound sheet was made for this build (`python audio/sound_sheet.py`).']
    L += [''] + sheet
    V = _json(os.path.join(project, 'out', 'qa', 'voice_check.json'))
    try:
        with open(os.path.join(project, 'out', 'qa', 'voice_check.txt'), encoding='utf-8') as fh:
            heard = fh.read().rstrip().split('\n')
    except (OSError, ValueError):
        heard = None
    if not heard or not ''.join(heard).strip():
        L += ['', 'The narration was not transcribed (the `voice heard` row did not run).']
    elif sha and isinstance(V, dict) and V.get('sha256') and V['sha256'] != sha:
        L += ['', 'The narration check in `out/qa/` was made on another file or on an earlier build of the film and is not quoted here (run QA again).']
    else:
        L += [''] + heard
    return L


# ---------------------------------------------------------------- selftest
def _wav(path, x, sr=SR):
    """Write float samples (N,) or (N, 2) as 16-bit PCM."""
    import wave
    x = np.asarray(x, dtype=np.float64)
    ch = 1 if x.ndim == 1 else x.shape[1]
    data = np.round(np.clip(x, -1.0, 1.0) * 32767.0).astype('<i2')
    with wave.open(path, 'wb') as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())


VO = '''VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%%"), "analyst": ("en-GB-AcmeTwoNeural", "+0%%")}
SCENES = {"film": {"gap": 0.45, "phases": [
    {"name": "hook", "voice": "narrator", "text": "Every Monday, Acme Air counts its late bags. The count takes a day."},
    {"name": "title", "voice": "narrator", "text": "This film shows the count on the Acme Console."%s},
    {"name": "nb", "voice": "analyst", "text": "The notebook loads the bags and counts the late ones by airport. Three airports are over target."},
]}}
PLACED = {}
'''
WORDS = {'hook': 'Every Monday Acme Air counts its late bags The count takes a day'.split(),
         'title': 'This film shows the count on the Acme Console'.split(),
         'nb': 'The notebook loads the bags and counts the late ones by airport Three airports are over target'.split()}
GAPS = {'hook': 0.45, 'title': 3.0}


def _project(root, bed=True, sfx=True, silent='', d=False, stems=True, v53=True, bed_db=-34.0):
    """A small project with synthetic stems. Every word is a 0.24 s burst of a 220 Hz tone at -18 dBFS starting on its
    mark; the two sentence ends inside a phase are followed by 0.6 s more silence; the gap after `title` is 3.0 s. The
    bed is a 110 + 165 Hz hum at -34 dBFS from 0.5 s, out for 1.2 s inside the 3 s gap, fading over the last 3 s. Two
    effects: a tick inside the long gap and one under the last sentence."""
    for sub in ('vo', 'out'):
        os.makedirs(os.path.join(root, sub), exist_ok=True)
    phases, words, t = [], {}, 0.7
    for name in ('hook', 'title', 'nb'):
        marks, at = [], 0.1
        for w in WORDS[name]:
            m = {'t': round(at, 3), 'w': w}
            if d:
                m['d'] = 0.24
            marks.append(m)
            at += 0.36 + (0.6 if (name, w) in (('hook', 'bags'), ('nb', 'airport')) else 0.0)
        dur = round(at - 0.36 + 0.24 + 0.4, 3)                   # the take ends 0.4 s after its last word
        words[name] = marks
        phases.append({'name': name, 'start': round(t, 3), 'dur': dur})
        t += dur + GAPS.get(name, 0.0)
    total = round(t, 3)
    T = total + 3.6
    n = int(round(T * SR))
    ts = np.arange(n) / float(SR)
    voice = np.zeros(n)
    for p in phases:
        for m in words[p['name']]:
            a = int(round((p['start'] + m['t']) * SR))
            k = int(0.24 * SR)
            voice[a:a + k] += 10 ** (-18 / 20.0) * math.sqrt(2) * np.sin(2 * np.pi * 220 * ts[:k]) * np.hanning(k) ** 0.25
    gap0 = phases[1]['start'] + phases[1]['dur']
    hum = 10 ** (bed_db / 20.0) * (np.sin(2 * np.pi * 110 * ts) + np.sin(2 * np.pi * 165 * ts))
    env = np.clip((ts - 0.5) / 1.5, 0, 1) * np.clip((T - ts) / 3.0, 0, 1)
    env[(ts >= gap0 + 1.0) & (ts < gap0 + 2.2)] = 0.0
    bedx = hum * env
    cues = [{'id': 'seam 1', 'kind': 'cut', 'sfx': 'tick', 't': round(gap0 + 0.5, 3), 'start': round(gap0 + 0.5, 3), 'dur': 0.3, 'file': 'tick.wav', 'gain_db': -14},
            {'id': 'kpi:land', 'kind': 'land', 'sfx': 'tick', 't': round(phases[2]['start'] + 6.0, 3), 'start': round(phases[2]['start'] + 6.0, 3), 'dur': 0.3, 'file': 'tick.wav', 'gain_db': -14}]
    fx = np.zeros(n)
    for c in cues:
        a, k = int(round(c['start'] * SR)), int(0.3 * SR)
        fx[a:a + k] += 10 ** (-20 / 20.0) * np.sin(2 * np.pi * 1800 * ts[:k]) * np.exp(-ts[:k] * 25)
    cfg = {'name': 'film', 'output': 'out/Acme_Air_Film.mp4', 'bed': 'music/bed.wav' if bed else None}
    if sfx:
        cfg['sfx'] = {'auto': True}
    if v53:
        cfg.update(product_camera='locked', register='product')
    files = {'film.json': json.dumps(cfg), 'qa.json': json.dumps({'wordless_hold': {}} if v53 else {}), 'vo_script.py': VO % silent,
             'vo/film_phases.json': json.dumps({'total': total, 'phases': phases}), 'vo/film_words.json': json.dumps(words)}
    for rel, text in files.items():
        with open(os.path.join(root, rel), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
    if stems:
        _wav(os.path.join(root, 'out', 'stem_vo_film.wav'), np.stack([voice, voice], axis=1))
        mixed = voice.copy()
        if bed:
            _wav(os.path.join(root, 'out', 'stem_bed_film.wav'), np.stack([bedx, bedx], axis=1))
            mixed += bedx
        if sfx:
            _wav(os.path.join(root, 'out', 'sfx_film.wav'), np.stack([fx, fx], axis=1))
            with open(os.path.join(root, 'out', 'cues_film.json'), 'w', encoding='utf-8') as fh:
                json.dump({'cues': cues, 'total': T}, fh)
            mixed += fx
        _wav(os.path.join(root, 'out', 'master_film.wav'), np.stack([mixed, mixed], axis=1) * 10 ** (3 / 20.0))
        with open(os.path.join(root, 'out', 'Acme_Air_Film.mp4'), 'wb') as fh:
            fh.write(b'acme stand-in film, bed %s sfx %s' % (str(bed).encode(), str(sfx).encode()))
    return {'phases': phases, 'words': words, 'gap0': gap0, 'T': T}


def selftest():
    import contextlib, io, shutil, tempfile
    ok = [True]

    def t(cond, msg):
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))
        ok[0] = ok[0] and bool(cond)

    def cli(*args):
        """main() with what it prints kept off the selftest's output."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return main(list(args))
    root = tempfile.mkdtemp(prefix='sound_sheet_')
    try:
        # ---- the gaps: the gate's own function, and the mirror against it
        SE = hold_gate()
        fixtures = [[{'name': 'a', 'start': 0.6, 'dur': 3.2}, {'name': 'b', 'start': 6.0, 'dur': 3.6}, {'name': 'c', 'start': 10.6, 'dur': 2.8}],
                    [{'name': 'b', 'start': 6.0, 'dur': 1.0}, {'name': 'a', 'start': 0.0, 'dur': 9.0}, {'name': 'c', 'start': 9.5, 'dur': 1}, {'name': 'x'}, 'junk', {'name': 'd', 'start': '3', 'dur': 1}],
                    [{'name': 'only', 'start': 1.0, 'dur': 2.0}], [], None]
        if SE is None:
            print('  SKIP  gates/shot_edges_gate.py could not be imported: the mirror was not held against it')
        else:
            t(all(gaps_mirror(f) == SE.gaps(f) for f in fixtures), 'the mirror of gaps() gives what gates/shot_edges_gate.gaps gives on five phase lists (overlaps, disorder, bad rows)')
        t(gaps_mirror(fixtures[0]) == [{'after': 'a', 'before': 'b', 't0': 3.8, 't1': 6.0, 'gap': 2.2}, {'after': 'b', 'before': 'c', 't0': 9.6, 't1': 10.6, 'gap': 1.0}],
          'a gap runs from the end of a phase\'s audio to the start of the next')
        if shutil.which('ffmpeg') is None or shutil.which('ffprobe') is None:
            print('  SKIP  ffmpeg and ffprobe are not on the PATH: no sheet was built')
            print('sound_sheet selftest %s' % ('PASS' if ok[0] else 'FAIL'))
            return 0 if ok[0] else 1

        # ---- a film with a bed and effects
        print('-- voice, bed and effects')
        A = os.path.join(root, 'full')
        F = _project(A)
        before = sorted(os.listdir(A)) + sorted(os.listdir(os.path.join(A, 'out')))
        S, paths = write(A)
        full = S
        text = open(paths[0], encoding='utf-8').read()
        print('\n'.join('     ' + ln for ln in text.split('\n')[:80]))
        t(text.split('\n')[0].startswith('SOUND SHEET') and text.split('\n')[0].endswith('measured, not heard'), 'the sheet is headed "measured, not heard"')
        N = S['narration']
        t(len(N['sentences']) == 5 and [s['words'] for s in N['sentences']] == [8, 5, 9, 12, 5] and N['words'] == 39,
          'one line per sentence: five sentences, 8 + 5 + 9 + 12 + 5 words')
        s0 = N['sentences'][0]
        t(abs(s0['t0'] - 0.8) < 0.011 and abs(s0['t1'] - (0.8 + 7 * 0.36 + 0.24)) < 0.03 and not s0['approx'], 'a sentence runs from its first word\'s mark to the end of its last word on the voice (%.2f-%.2f s)' % (s0['t0'], s0['t1']))
        t(all(s['voice'] is not None and -30 < s['voice'] < -15 and s['bed'] is not None and 8 < s['margin'] < 22 for s in N['sentences']) and S['inputs']['loudness_unit'] == 'LUFS',
          'voice, bed and margin are read per sentence in LUFS (voice %s, bed %s, margin %s LU)' % (s0['voice'], s0['bed'], s0['margin']))
        P = S['pauses']
        lens = [p['len'] for p in P]
        t(len(P) == 4 and all(abs(a - b) < 0.05 for a, b in zip(lens, [0.72, 0.95, 3.5, 0.72])), 'four pauses of 0.4 s or more, word to word: %s' % lens)
        long = P[2]
        t(long['after'] == 'Console' and long['before'] == 'The' and long['gap'] is not None and long['gap']['gap'] == 3.0 and long['gap']['verdict'] == 'bed',
          'the long pause sits between "Console" and "The"; its phase gap is the 3.00 s the `wordless hold` row measures, and that row does not judge it under a bed')
        t([e['sound'] for e in long['effects']] == ['tick'] and long['bed_db'] is not None and not long['silent'] and 'tick at' in text and 'bed -' in text,
          'the sheet says what plays through it: the bed at %.1f dBFS and the tick' % long['bed_db'])
        t(S['phase_gaps'] == [{k: g.get(k) for k in ('after', 'before', 't0', 't1', 'gap', 'declared', 'verdict')} for g in SE.check_hold(F['phases'], dict(SE.D_HOLD), 'bed', {})['gaps']] if SE else True,
          'the phase gaps are the rows of the gate, number for number')
        E = S['effects']
        t(len(E) == 2 and abs(E[0]['t'] - (F['gap0'] + 0.5)) < 0.011 and abs(E[0]['peak_db'] - -20.0) < 1.0 and E[0]['over_bed_db'] is not None and 4 < E[0]['over_bed_db'] < 12 and 0.1 < E[0]['tail_s'] <= 0.3,
          'one line per effect: time %.2f s, peak %.1f dBFS, %+.1f dB over the bed in the second before, tail %.2f s' % (E[0]['t'], E[0]['peak_db'], E[0]['over_bed_db'], E[0]['tail_s']))
        B = S['bed']
        t(B is not None and abs(B['enters'] - 0.5) < 0.2 and len(B['breaks']) == 1 and abs(B['breaks'][0][0] - (F['gap0'] + 1.0)) < 0.25 and abs(B['breaks'][0][1] - (F['gap0'] + 2.2)) < 0.25
          and abs(B['out'] - F['T']) < 0.4 and B['down_6db_at'] is not None and 1.0 < B['out'] - B['down_6db_at'] < 2.2,
          'the bed: enters %.2f s, breaks %.2f s, returns %.2f s, 6 dB down from %.2f s, out %.2f s' % (B['enters'], B['breaks'][0][0], B['breaks'][0][1], B['down_6db_at'], B['out']))
        t(S['findings'] == [] and S['inputs']['master_gain_db'] is not None and abs(S['inputs']['master_gain_db'] - 3.0) < 0.6 and S['listened']['state'] == 'none',
          'no finding; the master reads %+.1f dB over the stems; nobody has confirmed listening' % S['inputs']['master_gain_db'])
        raw = [open(p, 'rb').read() for p in paths]
        write(A)
        t(raw == [open(p, 'rb').read() for p in paths], 'a second run writes the same bytes, text and JSON')
        after = sorted(os.listdir(A)) + sorted(os.listdir(os.path.join(A, 'out')))
        t(sorted(set(after) - set(before)) == ['sound_sheet.json', 'sound_sheet.txt'], 'the tool adds its two files to out/ and touches nothing else')

        # ---- narration only: the 3 s gap is dead air
        print('-- narration only')
        Bp = os.path.join(root, 'bare')
        _project(Bp, bed=False, sfx=False)
        S = build(Bp)
        long = S['pauses'][2]
        t(long['silent'] and long['mix_db'] is not None and long['mix_db'] < SILENT_DBFS and long['gap']['verdict'] == 'fail' and len(S['findings']) == 1 and 'wordless hold' in S['findings'][0]
          and "3.00 s between 'title' and 'nb'" in S['findings'][0], 'with no bed the 3 s gap is silent and is a finding: %s' % (S['findings'] or [''])[0][:90])
        t('silent (digital silence)' in render(S) and 'BED  none' in render(S) and 'EFFECTS  none' in render(S) and all(s['bed'] is None and s['margin'] is None and s['voice'] is not None for s in S['narration']['sentences']),
          'the sheet says silent, no bed, no effects; sentences carry the voice level only')
        with open(os.path.join(Bp, 'vo_script.py'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(VO % ', "silent": "the title holds on the Acme Console"')
        S = build(Bp)
        t(S['findings'] == [] and S['pauses'][2]['gap']['verdict'] == 'declared' and 'declared: the title holds' in render(S), 'a hold declared with "silent" on the phase is listed with its reason and is no finding')
        Xp = os.path.join(root, 'fx_only')
        _project(Xp)
        cfg = json.load(open(os.path.join(Xp, 'film.json')))
        with open(os.path.join(Xp, 'film.json'), 'w') as fh:
            json.dump(dict(cfg, bed=None), fh)
        S = build(Xp)
        long = S['pauses'][2]
        t(not long['silent'] and [e['sound'] for e in long['effects']] == ['tick'] and long['gap']['verdict'] == 'fail' and S['effects'][0]['over_bed_db'] is None and S['bed'] is None,
          'an effect in the gap makes it not silent; the `wordless hold` row still fails it (it reads the narration clock) and the sheet shows both')

        # ---- a 5.2.6 project, and what is missing
        print('-- an older project, missing inputs')
        Lp = os.path.join(root, 'legacy')
        _project(Lp, bed=False, sfx=False, stems=False, v53=False)
        before = sorted(os.listdir(Lp)) + sorted(os.listdir(os.path.join(Lp, 'out')))
        S = build(Lp)
        t(S['inputs']['voice'] is None and S['inputs']['word_ends'] == 'estimate' and len(S['pauses']) == 4 and S['pauses'][2]['len'] > 3.0 and S['pauses'][2]['silent']
          and any('word marks alone' in n for n in S['notes']) and len(S['findings']) == 1 and 'not switched on in this project' in S['findings'][0],
          'a project with no stems and no v5.3 key still gets a sheet, from the word marks (%d pauses, estimated word ends); the finding says the row is not switched on there' % len(S['pauses']))
        t(cli(Lp, '--no-write') == 1 and sorted(os.listdir(Lp)) + sorted(os.listdir(os.path.join(Lp, 'out'))) == before, 'exit 1 with a finding; --no-write leaves the project as it was')
        G = globals()
        keep = G['hold_gate']
        G['hold_gate'] = lambda: None
        S = build(Lp)
        G['hold_gate'] = keep
        t(S['inputs']['gaps'].startswith('a mirror of') and [g['gap'] for g in S['phase_gaps']] == [0.45, 3.0] and not S['phase_gaps_judged'] and S['findings'] == []
          and any('without the verdict' in n for n in S['notes']) and 'not judged' in render(S),
          'without the gate module the mirror lists the same gaps, without verdicts, and the sheet says so')
        Mp = os.path.join(root, 'marks')
        _project(Mp, bed=False, sfx=False, stems=False, d=True, silent=', "silent": "the title holds on the Acme Console"')
        S = build(Mp)
        t(S['inputs']['word_ends'] == 'marks' and [round(p['len'], 2) for p in S['pauses']] == [0.72, 0.95, 3.5, 0.72], 'with word lengths in the marks the pauses are exact without any audio: %s' % [p['len'] for p in S['pauses']])
        t(cli(Mp, '--json') == 0 and os.path.exists(os.path.join(Mp, 'out', 'sound_sheet.txt')), 'exit 0 without a finding')
        with open(os.path.join(Xp, 'film.json'), 'w') as fh:
            json.dump(cfg, fh)
        os.remove(os.path.join(Xp, 'out', 'stem_bed_film.wav'))
        os.remove(os.path.join(Xp, 'out', 'sfx_film.wav'))
        S = build(Xp)
        t(len(S['findings']) == 2 and 'stem_bed_film.wav is missing' in S['findings'][0] and 'sfx_film.wav is missing' in S['findings'][1], 'a bed and effects that are configured and not there are findings')
        Ep = os.path.join(root, 'empty')
        os.makedirs(Ep)
        t(cli(Ep) == 2 and cli(os.path.join(root, 'nowhere')) == 2 and cli('--nope') == 2, 'no film.json, no folder, an unknown option: usage, exit 2')
        with open(os.path.join(Ep, 'film.json'), 'w') as fh:
            fh.write('{"name": "film"}')
        t(cli(Ep) == 2, 'a project with no narration clock: exit 2')
        t(cli(Mp, '--pause', '0') == 2 and cli(Mp, '--pause', 'soon') == 2, '--pause takes a number of seconds over 0')

        # ---- stems that cannot be read, or that are not this film's
        print('-- stems that cannot be read or do not belong to the film')
        Up = os.path.join(root, 'unreadable')
        _project(Up)
        with open(os.path.join(Up, 'out', 'stem_bed_film.wav'), 'wb') as fh:
            fh.write(b'not audio at all')
        _wav(os.path.join(Up, 'out', 'master_film.wav'), np.zeros(SR * 2))               # mono where a stereo file was: the header is read again
        S = build(Up)
        t(any('out/stem_bed_film.wav is there and could not be read as audio: the bed was not measured' in f for f in S['findings'])
          and any('the mix (out/master_film.wav) is 2.00 s long and the narration runs to' in f for f in S['findings']) and S['bed'] is None
          and cli(Up, '--no-write') == 1, 'a stem that is not audio and a mix that ends before the narration are findings, not a traceback')
        _wav(os.path.join(Up, 'out', 'stem_vo_film.wav'), np.zeros(SR * 25))
        S = build(Up)
        t(any('out/stem_vo_film.wav is silent at' in f and 'do not belong together' in f for f in S['findings']),
          'a voice stem that is silent at the word marks is a finding: the pauses of such a sheet are not to be relied on')

        # ---- a person listened
        print('-- a person listened')
        film = os.path.join(A, 'out', 'Acme_Air_Film.mp4')
        lines = '\n'.join(delivery_lines(A))
        t('measured, not auditioned: nobody has confirmed listening' in lines and '5 narration sentences' in lines and 'Findings: none.' in lines and 'was not transcribed' in lines,
          'the delivery section says measured, not auditioned')
        t(cli('confirm', A) == 2, 'confirm without --by is a usage error')
        t(cli('confirm', '--by', 'A. Reviewer', '--note', 'whole film, on headphones', A) == 0 and listened(A, film)[0] == 'confirmed'
          and 'A. Reviewer confirmed listening to this build: whole film, on headphones' in render(dict(full, listened={'state': 'confirmed', 'by': 'A. Reviewer', 'note': 'whole film, on headphones'})),
          'confirm records who listened, bound to the film\'s sha256')
        lines = '\n'.join(delivery_lines(A))
        t('A. Reviewer listened to this build of the film: whole film, on headphones.' in lines and 'not auditioned' not in lines, 'the delivery section then names the listener')
        moved = os.path.join(root, 'delivered', 'Acme Air Film.mp4')
        os.makedirs(os.path.dirname(moved))
        shutil.copyfile(film, moved)
        lines = delivery_lines(A, moved, 3)
        t(lines[0] == '### Sound' and 'A. Reviewer listened to this build of the film' in lines[2] and any('5 narration sentences' in ln for ln in lines),
          'a delivery passes the delivered file: the same bytes under another name are the build that was listened to')
        with open(film, 'ab') as fh:
            fh.write(b' rebuilt')
        t(listened(A, film)[0] == 'stale' and 'confirmed listening to an earlier build' in '\n'.join(delivery_lines(A)), 'a rebuilt film is unconfirmed again')
        lines = '\n'.join(delivery_lines(A))
        t('The sound sheet in `out/` was made for an earlier build of the film and is not quoted here' in lines and '5 narration sentences' not in lines,
          'the sheet of an earlier build is named in the delivery section, not quoted')
        sheet = json.load(open(paths[1], encoding='utf-8'))
        with open(paths[1], 'w', encoding='utf-8') as fh:
            json.dump(dict(sheet, film_sha256=sha256_of(film)), fh)
        t(full['film_sha256'] != sha256_of(film) and '5 narration sentences' in '\n'.join(delivery_lines(A)), 'and quoted again when the sheet is the one of this build')
        os.makedirs(os.path.join(A, 'out', 'qa'), exist_ok=True)
        with open(os.path.join(A, 'out', 'qa', 'voice_check.txt'), 'w', encoding='utf-8') as fh:
            fh.write('Narration transcribed from the finished film: 39 of 39 words heard as written.\n')
        t('39 of 39 words heard as written' in '\n'.join(delivery_lines(A)), 'the delivery section carries the voice gate\'s paragraph when it ran')
        with open(os.path.join(A, 'out', 'qa', 'voice_check.json'), 'w', encoding='utf-8') as fh:
            json.dump({'sha256': 'the narration track, or an earlier film'}, fh)
        lines = '\n'.join(delivery_lines(A))
        t('made on another file or on an earlier build of the film and is not quoted here' in lines and '39 of 39' not in lines,
          'a transcript of another file or of an earlier build is named, not quoted')
        with open(os.path.join(A, 'out', 'qa', 'voice_check.json'), 'w', encoding='utf-8') as fh:
            json.dump({'sha256': sha256_of(film)}, fh)
        t('39 of 39 words heard as written' in '\n'.join(delivery_lines(A)), 'and quoted when it is the transcript of this film')
        with open(paths[1], 'w', encoding='utf-8') as fh:
            fh.write('{"sheet": "sound", "narration": 3}')
        lines = '\n'.join(delivery_lines(A))
        t('No sound sheet was made for this build' in lines and lines.startswith('## Sound') and 'measured, not auditioned' in lines
          and delivery_lines(os.path.join(root, 'nowhere'))[2].startswith('The sound was measured, not auditioned'),
          'a sheet the section cannot follow, or no project at all, still gives the section and its first sentence')
        with open(paths[1], 'w', encoding='utf-8') as fh:
            json.dump(sheet, fh)

        # ---- the margin floor and target, the pause option
        print('-- margins, the pause option')
        margins = sorted(s['margin'] for s in full['narration']['sentences'])
        floor, target = round((margins[-1] + margins[-2]) / 2.0, 2), margins[-1] + 1.0      # between the two widest margins: one note, four findings
        with open(os.path.join(A, 'qa.json'), 'w') as fh:
            json.dump({'wordless_hold': {}, 'voice_over_bed_fail_lu': floor, 'voice_over_bed_lu': target}, fh)
        S = build(A, 1.0)
        t(len(S['findings']) == 4 and all('LU over the bed, under the floor of %.0f LU' % floor in f for f in S['findings']) and sum(1 for n in S['notes'] if 'under the target of %.0f LU' % target in n) == 1,
          'a sentence under the floor of the `voice over bed` row is a finding, one between floor and target a note (qa.json sets them to %.1f and %.1f; margins %s)' % (floor, target, margins))
        t([round(p['len'], 1) for p in S['pauses']] == [3.5] and S['listened']['state'] == 'stale' and 'earlier build' in render(S), '--pause 1.0 keeps the one pause of a second or more; the sheet says the confirmation is for an earlier build')

        # ---- a hand-made effects stem
        print('-- a hand-made effects stem')
        Hp = os.path.join(root, 'hand')
        _project(Hp)
        cfg = json.load(open(os.path.join(Hp, 'film.json')))
        cfg.update(sfx='audio/my_effects.wav', sfx_db=-6.0)
        os.makedirs(os.path.join(Hp, 'audio'))
        shutil.move(os.path.join(Hp, 'out', 'sfx_film.wav'), os.path.join(Hp, 'audio', 'my_effects.wav'))
        with open(os.path.join(Hp, 'film.json'), 'w') as fh:
            json.dump(cfg, fh)
        S = build(Hp)
        E = S['effects']
        t(len(E) == 2 and E[0]['detected'] and abs(E[0]['peak_db'] - -26.0) < 1.0 and 'found on the stem' in render(S), 'its two events are found on the stem and read with sfx_db added (peak %.1f dBFS)' % E[0]['peak_db'])

        # ---- no voice stem, and no loudness reader
        print('-- the narration track in place of the voice stem, dBFS in place of LUFS')
        stem = os.path.join(Hp, 'out', 'stem_vo_film.wav')
        made = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', stem, '-ac', '1', '-c:a', 'libmp3lame', '-q:a', '2', os.path.join(Hp, 'vo_film.mp3')], capture_output=True)
        if made.returncode != 0:
            print('  SKIP  this ffmpeg has no MP3 encoder: the narration-track fallback was not run')
        else:
            os.remove(stem)
            keep = G['momentary']
            G['momentary'] = lambda path: None
            S = build(Hp)
            G['momentary'] = keep
            s0 = S['narration']['sentences'][0]
            t(S['inputs']['voice'] == 'vo_film.mp3' and any('read on the narration track' in n for n in S['notes']) and all(abs(a - b) < 0.06 for a, b in zip([p['len'] for p in S['pauses']], [0.72, 0.95, 3.5, 0.72]))
              and S['inputs']['master_gain_db'] is None, 'without the voice stem the voice is read on vo_<name>.mp3, and the sheet says so; the pauses are the same')
            t(S['inputs']['loudness_unit'] == 'dBFS' and any('not LUFS' in n for n in S['notes']) and 'voice dBFS' in render(S) and s0['voice'] is not None and -24 < s0['voice'] < -16
              and s0['margin'] is not None and S['findings'] == [], 'without gates/audio_gate.py the sentence levels are dBFS and are not held to the LU floor (voice %s, margin %s dB)' % (s0['voice'], s0['margin']))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print('sound_sheet selftest %s' % ('PASS' if ok[0] else 'FAIL'))
    return 0 if ok[0] else 1


# ---------------------------------------------------------------- command line
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--selftest' in argv:
        return selftest()
    opts, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a in ('--out', '--by', '--note', '--pause') and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 1
        elif a in ('--json', '--no-write'):
            opts[a[2:]] = True
        elif a.startswith('--'):
            print('unknown option %s\n\n%s' % (a, __doc__.split('\n\n')[0] + '\n\n' + __doc__.split('\n\n')[1]), file=sys.stderr)
            return 2
        else:
            pos.append(a)
        i += 1
    try:
        if pos and pos[0] == 'confirm':
            rec = confirm(pos[1] if len(pos) > 1 else '.', opts.get('by'), opts.get('note', ''))
            print('recorded: %s listened to %s (out/review/sound_listened.json)' % (rec['by'], rec['film']))
            return 0
        project = pos[0] if pos else '.'
        pause = float(opts['pause']) if 'pause' in opts else PAUSE_S
        if not 0.0 < pause < 1e6:
            raise ValueError('--pause takes a number of seconds over 0')
        S = build(project, pause)
        if pause != PAUSE_S:
            S['pause_min'] = pause
        if not opts.get('no-write'):
            write(project, S, opts.get('out'))
        print(json.dumps(S, indent=1, sort_keys=True, ensure_ascii=False) if opts.get('json') else render(S), end='' if not opts.get('json') else '\n')
        return 1 if S['findings'] else 0
    except (SheetError, ValueError, RuntimeError, OSError) as e:    # usage, or a file that cannot be read: said, not traced
        print('sound_sheet: %s' % e, file=sys.stderr)
        return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
