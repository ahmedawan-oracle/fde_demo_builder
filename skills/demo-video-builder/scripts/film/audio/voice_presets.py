# -*- coding: utf-8 -*-
"""voice_presets.py — ffmpeg chains for the TTS cast, plus per-phase level matching.

    python audio/voice_presets.py clean                         # prints the chain
    python audio/voice_presets.py broadcast --evenness 0.5 --deess --job add_clarity
    python audio/voice_presets.py --list
    python audio/voice_presets.py --level-match vo film          # per-phase LUFS → gains to a common target
    python audio/voice_presets.py --selftest

Presets (always in the order  subtractive EQ → dynamics → tone → character → ceiling):
  clean      HP 80 Hz 12 dB/oct → 250 Hz −3 dB Q1.2 → comp −20 dB 3:1 12/180 ms +3 → 3 kHz +2.5 Q1 → limiter −1 dBFS
  broadcast  HP 90 → 400 Hz −3 Q1.4 → comp −24 4:1 8/150 +5 → 2.5 kHz +3 Q0.9 → highshelf 8 kHz +2 → tanh −12 → limiter −1
  warm       HP 70 → lowshelf 180 Hz +2 → comp −18 2.5:1 20/250 +2 → 3 kHz +1.5 Q0.8 → limiter −1.5
  telephone  HP 300 ×2 + LP 3400 ×2 (24 dB/oct), 1200 Hz +6 Q1.2 honk, 550 Hz −4 Q1, tanh drive, −2 dB out
  pa         HP 250 ×2, LP 5000 ×2, 2400 Hz +9 Q2, tanh −10, short echo instead of a room (ffmpeg has no IR reverb)
  intercom   gate −40 dB / range −30, HP 500 ×2, LP 3000 ×2, 2000 Hz +6 Q2, 11-bit crush mix 0.3
  radio      HP 220, LP 2200, 1200 Hz −5 Q0.9 (IF droop), lowshelf 500 +4, tanh −8/−1, 8-bit crush mix 0.45
Costumes (telephone / pa / intercom / radio) carry a measured `trim_db` so a costumed line lands within ~1 dB
of the untreated voice (measured once on the synthetic −20 LUFS voice with --calibrate: telephone +4.4, pa +8.2,
intercom +1.2, radio +2.1 dB). The non-costume presets are NOT trimmed: `clean` lifts a −20 LUFS stem about +5.6 dB
(makeup + compression), `warm` +4.5, `broadcast` +0.8 — the two-pass master absorbs it; use threshold='auto' in
carve_bed so the sidechain key follows the new level. Never stack two costumes; keep
them on lines ≤ 3 s and never on the voice that explains the product.

Jobs (one-band fixes, never stacked on a preset that already contains the same band — that is −6 where −3 was
meant): tame_boominess 200 Hz −4 Q1.4 · reduce_mud 250 Hz −3 Q1.2 · reduce_boxiness 400 Hz −3 Q1.4 ·
add_clarity 3 kHz +2.5 Q1 · soften_harshness 3.2 kHz −3 Q1.6.

Evenness knob 0..1 (replaces the preset compressor): threshold −12 − 18·s dB, ratio 2 + 4·s, attack 25 − 20·s ms,
release 300 − 210·s ms, makeup 9.5·s² dB (level-matched; a linear 1/3/7 dB left the track −2.5 dB at full).
De-ess: ffmpeg has a real `deesser` (i=0.3 m=0.5 f=0.5), inserted right after the compressor.

Rules for TTS: neural voices are already clean and compressed — apply at most `clean`, once, to the assembled
bus (vo_<name>.mp3) after pads/pauses are in, never per phrase (per-phrase loudnorm pumps).

Per-phase level match (static, TTS-friendly version of a leveller): measure each vo/<name>_<phase>.mp3 with
ebur128/loudnorm, compute one `volume=<delta>dB` so every phase lands at a common target (−20 LUFS stem
default). Phrases under 3 s under-read on integrated LUFS, so they are measured as speaking-window RMS
(400 ms windows within 42 dB of the peak) and re-based onto LUFS with the offset observed on the long phrases.
Not a dynamic leveller: a 5–6 dB prosody decline across a sentence is the voice, not a defect.

The 1.2 s spread of a phrase has two readings. `spread_db` (since 5.2) is the fixed grid: windows that do not
overlap, anchored at the first sample, with the silence inside a window counted, so it follows where the grid
falls on the pauses. `spread_speech_db` (v5.3) is speech-only: the window slides a thousandth of a second at a
time and counts only when speech fills 60 % of it (0.72 s), its level is the RMS of that speech, and a take whose
counted windows cover less than 0.2 s of positions is not judged (None). Speech is the take's word marks when at
least one of them carries a length. A take with no marks, or with marks none of which carries a length (a film
voiced before v5.3), is read from its level: a sample is speech when the 50 ms around it are within 42 dB of the
loudest 400 ms of the take, and both windows slide by the sample, so the reading does not follow where the take
starts. The step is that small for the same reason: a quiet phrase shorter than the window may be read with a
little of the louder words beside it, and at a step of 0.1 s how much of them a window held changed with the
silence before the take (the selftest reads such a take at ten starts: 11.00 dB at each, where a step of 0.1 s
read 10.25 to 11.00 dB). The two readings are on different scales, so each has its own limit in the row
`voices even` of gates/audio_gate.py (8 dB for the fixed grid, 12 dB for the speech-only reading), and that row
says which reading decides for a film.

Band vocabulary: Rumble 20–80 · Weight 80–250 · Mud 250–600 · Middle 600–2k · Presence 2–5k · Edge 5–10k · Air 10–20k.
Order rule: subtract before you add, level after you filter, relationships (duck/carve) after level, ceiling last.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from typing import Sequence

import numpy as np

LUFS_TARGET_STEM = -20.0           # per-phase stem target (the master lifts the whole mix later)
SHORT_PHRASE_S = 3.0               # under this, integrated LUFS under-reads → speaking-window RMS
WINDOW_S, RMS_FLOOR_DB = 0.4, 42.0 # speaking windows: 400 ms, within 42 dB of the peak
SPREAD_WINDOW_S = 1.2              # prosody spread window (on the fixed grid: 4–6 dB normal, ≥ 12 dB defect)
# v5.3 speech-only spread: the same window slides in steps of a thousandth of a second and counts when speech fills
# 60 % of it (0.72 s); a take whose counted windows cover less than 0.2 s of positions (what three windows a tenth of
# a second apart cover) is not judged. On this reading about 5 dB is normal prosody, and a phrase end that the voice
# drops by about 11 dB reads 13 dB (measured on 472 synthesized takes without a dropped phrase, of more than twenty
# voices: median 5.3 dB, nine in ten under 8.1, 99 in 100 under 9.6, the highest 11.1). Speech is the word marks of
# the take when one of them carries a length; a mark with no length among them ends 0.03 s before the next word,
# 0.35 s at most. With no marks, or with marks none of which carries a length, a sample is speech when the 50 ms
# around it are within 42 dB of the loudest 400 ms of the take.
SPREAD_STEP_S, SPREAD_FILL, SPREAD_MIN_SLIDE_S = 0.001, 0.6, 0.2
WORD_GAP_S, WORD_MAX_S, SPEECH_FRAME_S = 0.03, 0.35, 0.05
_LIM = lambda db: 'alimiter=limit=%.3f:attack=5:release=50:level=false' % (10 ** (db / 20.0))   # limit is LINEAR


def _eq(f, g, q):
    return 'equalizer=f=%d:width_type=q:w=%.1f:g=%s' % (f, q, ('%+.1f' % g).replace('+', ''))


def _comp(thr, ratio, att, rel, makeup):
    return 'acompressor=threshold=%ddB:ratio=%s:attack=%s:release=%s:makeup=%s' % (thr, ratio, att, rel, makeup)


# Each preset is five ordered stages; stages are lists of ffmpeg nodes. (type, f, g) tuples under 'eq_bands' let
# the job-collision check see which bands a preset already touches.
PRESETS: dict[str, dict] = {
    'clean': {
        'sub': ['highpass=f=80:poles=2', _eq(250, -3, 1.2)],
        'dyn': [_comp(-20, 3, 12, 180, 3)],
        'tone': [_eq(3000, 2.5, 1)],
        'char': [],
        'ceil': [_LIM(-1)],
        'eq_bands': [(250, -3), (3000, 2.5)], 'costume': False, 'trim_db': 0.0,
        'use': 'the bus default: evens the cast, consonant presence for a loud booth'},
    'broadcast': {
        'sub': ['highpass=f=90:poles=2', _eq(400, -3, 1.4)],
        'dyn': [_comp(-24, 4, 8, 150, 5)],
        'tone': [_eq(2500, 3, 0.9), 'highshelf=f=8000:g=2'],
        'char': ['asoftclip=type=tanh:threshold=0.251'],          # −12 dBFS
        'ceil': [_LIM(-1)],
        'eq_bands': [(400, -3), (2500, 3), (8000, 2)], 'costume': False, 'trim_db': 0.0,
        'use': 'denser, brighter announcer read; only when the bed is thick'},
    'warm': {
        'sub': ['highpass=f=70:poles=2'],
        'dyn': [_comp(-18, 2.5, 20, 250, 2)],
        'tone': ['lowshelf=f=180:g=2', _eq(3000, 1.5, 0.8)],
        'char': [],
        'ceil': [_LIM(-1.5)],
        'eq_bands': [(180, 2), (3000, 1.5)], 'costume': False, 'trim_db': 0.0,
        'use': 'softer narrator for a calm, dark-palette film'},
    'telephone': {
        'sub': ['highpass=f=300:poles=2', 'highpass=f=300:poles=2', 'lowpass=f=3400:poles=2', 'lowpass=f=3400:poles=2'],
        'dyn': [],
        'tone': [_eq(1200, 6, 1.2), _eq(550, -4, 1)],
        'char': ['asoftclip=type=tanh:threshold=0.355', 'volume=-2dB'],   # drive −9 dBFS, out −2
        'ceil': [],
        'eq_bands': [(1200, 6), (550, -4)], 'costume': True, 'trim_db': 4.4,
        'use': 'a caller; one or two vivid lines'},
    'pa': {
        'sub': ['highpass=f=250:poles=2', 'highpass=f=250:poles=2', 'lowpass=f=5000:poles=2', 'lowpass=f=5000:poles=2'],
        'dyn': [],
        'tone': [_eq(2400, 9, 2)],
        'char': ['asoftclip=type=tanh:threshold=0.316', 'aecho=0.8:0.6:40|70:0.25|0.18', 'volume=-1dB'],  # drive −10, concourse
        'ceil': [],
        'eq_bands': [(2400, 9)], 'costume': True, 'trim_db': 8.2,
        'use': 'an announcement in a concourse'},
    'intercom': {
        'sub': ['agate=threshold=0.01:range=0.0316:attack=1:release=120',                   # −40 dB, range −30
                'highpass=f=500:poles=2', 'highpass=f=500:poles=2', 'lowpass=f=3000:poles=2', 'lowpass=f=3000:poles=2'],
        'dyn': [],
        'tone': [_eq(2000, 6, 2)],
        'char': ['acrusher=bits=11:mix=0.3'],
        'ceil': [],
        'eq_bands': [(2000, 6)], 'costume': True, 'trim_db': 1.2,
        'use': 'a dispatcher / door intercom'},
    'radio': {
        'sub': ['highpass=f=220:poles=2', 'lowpass=f=2200:poles=2', _eq(1200, -5, 0.9)],
        'dyn': [],
        'tone': ['lowshelf=f=500:g=4'],
        'char': ['asoftclip=type=tanh:threshold=0.398', 'volume=-1dB', 'acrusher=bits=8:mix=0.45'],    # drive −8, out −1
        'ceil': [],
        'eq_bands': [(1200, -5), (500, 4)], 'costume': True, 'trim_db': 2.1,
        'use': 'AM / handheld radio (replaces the old 320–3300 Hz radioize)'},
}

JOBS: dict[str, tuple[int, float, float]] = {           # name: (Hz, dB, Q)
    'tame_boominess': (200, -4, 1.4),
    'reduce_mud': (250, -3, 1.2),
    'reduce_boxiness': (400, -3, 1.4),
    'add_clarity': (3000, 2.5, 1.0),
    'soften_harshness': (3200, -3, 1.6),
}

DEESSER = 'deesser=i=0.3:m=0.5:f=0.5'


def evenness_compressor(s: float) -> str:
    """One-knob compressor (0 = barely there, 1 = broadcast-dense), level-matched by the makeup curve."""
    s = min(1.0, max(0.0, float(s)))
    return 'acompressor=threshold=%.1fdB:ratio=%.2f:attack=%.1f:release=%.0f:makeup=%.2f' % (
        -12 - 18 * s, 2 + 4 * s, 25 - 20 * s, 300 - 210 * s, 9.5 * s * s)


def _collides(preset: dict, job: tuple[int, float, float]) -> bool:
    """A job collides when the preset already moves a band within a third octave of it in the same direction."""
    f, g, _ = job
    return any(abs(math.log2(pf / f)) <= 1 / 3 and (pg < 0) == (g < 0) for pf, pg in preset['eq_bands'])


def preset_chain(name: str, evenness: float | None = None, deess: bool = False, jobs: Sequence[str] = (),
                 trim: bool = True) -> str:
    """ffmpeg -af chain for a preset.  evenness replaces the preset compressor (or adds one to a costume);
    deess inserts the deesser after dynamics; jobs add one-band fixes (ValueError on a collision — never stack
    a job on a preset that already contains it); trim applies the costume's measured level trim."""
    if name not in PRESETS:
        raise KeyError('unknown preset %r (have %s)' % (name, ', '.join(PRESETS)))
    p = PRESETS[name]
    sub, dyn, tone, char, ceil = (list(p[k]) for k in ('sub', 'dyn', 'tone', 'char', 'ceil'))
    for j in jobs:
        if j not in JOBS:
            raise KeyError('unknown job %r (have %s)' % (j, ', '.join(JOBS)))
        if _collides(p, JOBS[j]):
            raise ValueError('job %s stacks on a band preset %s already moves (would double the cut/boost)' % (j, name))
        f, g, q = JOBS[j]
        (sub if g < 0 else tone).append(_eq(f, g, q))
    if evenness is not None:
        dyn = [evenness_compressor(evenness)]
    if deess:
        dyn.append(DEESSER)
    if trim and p['costume'] and abs(p['trim_db']) >= 0.05:
        char.append('volume=%.1fdB' % p['trim_db'])
    return ','.join(sub + dyn + tone + char + ceil)


# ----------------------------------------------------------------------------------------------- measurement
def measure_lufs(path: str) -> dict:
    """Integrated loudness / true peak / LRA of a file via loudnorm's measurement pass (what the master uses)."""
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', path, '-af', 'loudnorm=I=-16:TP=-1.5:LRA=11:print_format=json',
                        '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)
    if not m:
        raise RuntimeError('loudnorm measurement failed for %s' % path)
    d = json.loads(m[-1])
    return {'lufs': float(d['input_i']), 'tp': float(d['input_tp']), 'lra': float(d['input_lra'])}


def _decode(path: str, sr: int = 48000) -> np.ndarray:
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                       capture_output=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode('utf-8', 'replace')[-300:])
    return np.frombuffer(r.stdout, dtype=np.float32)


def window_db(x: np.ndarray, sr: int = 48000, win_s: float = WINDOW_S) -> np.ndarray:
    """RMS in dBFS per non-overlapping window."""
    n = int(sr * win_s)
    k = x.size // n
    if k == 0:
        return np.array([20 * math.log10(max(1e-9, float(np.sqrt((x.astype(np.float64) ** 2).mean()))))]) if x.size else np.array([])
    rms = np.sqrt((x[:k * n].reshape(k, n).astype(np.float64) ** 2).mean(axis=1))
    return 20 * np.log10(np.maximum(rms, 1e-9))


def grid_spread_db(x: np.ndarray, sr: int = 48000) -> float:
    """The 1.2 s spread as measured since 5.2: RMS of the windows that do not overlap, anchored at the first
    sample; loudest minus quietest of those within 42 dB of the loudest. The silence inside a window counts, so
    the value follows where the grid falls on the pauses of the take."""
    w12 = window_db(x, sr, SPREAD_WINDOW_S)
    sp = w12[w12 > w12.max() - RMS_FLOOR_DB] if w12.size else w12
    return float(sp.max() - sp.min()) if sp.size > 1 else 0.0


def _word_marks(words, dur: float) -> list[tuple[float, float | None]]:
    """The usable word marks [{'t', 'd', 'w'}] of a take as [(t, length or None)] in time order. A mark whose time is
    not a finite number is left out, and so is one whose time or length cannot be read as a number at all; a length
    that is not a finite number above zero is no length. Marks of which one starts after the take has ended belong to
    another take: none of them is used."""
    marks = []
    for w in words if isinstance(words, (list, tuple)) else ():
        if not isinstance(w, dict):
            continue
        try:
            t = float(w.get('t'))
            d = float(w['d']) if w.get('d') is not None else None
        except (TypeError, ValueError, OverflowError):            # OverflowError: a whole number too large for a float
            continue
        if math.isfinite(t):
            marks.append((t, d if d is not None and math.isfinite(d) and d > 0 else None))
    if any(t > dur + 0.05 for t, _ in marks):
        return []
    marks.sort(key=lambda m: m[0])
    return marks


def word_spans(words, dur: float) -> list[tuple[float, float]]:
    """Speech spans (seconds on the take's own clock, clipped to the take) from its word marks [{'t', 'd', 'w'}]:
    a word runs from t to t + d; a mark with no length runs to 0.03 s before the next word, 0.35 s at most. A mark
    whose time is not a finite number is left out. Marks of which one starts after the take has ended belong to
    another take: none of them is used."""
    marks = _word_marks(words, dur)
    spans = []
    for i, (t, d) in enumerate(marks):
        if d is not None:
            end = t + d
        else:
            end = min(t + WORD_MAX_S, marks[i + 1][0] - WORD_GAP_S) if i + 1 < len(marks) else t + WORD_MAX_S
        a, b = max(0.0, t), min(end, dur)
        if b > a:
            spans.append((a, b))
    return spans


def speech_mask(x: np.ndarray, sr: int = 48000, words=None) -> tuple[np.ndarray, str]:
    """Which samples of a take are speech, and how that was decided. 'word marks': the spans of word_spans, when at
    least one mark of the take carries a length. 'level': a take with no usable marks, or with marks none of which
    carries a length (5.2 wrote them so; 0.35 s a word at most leaves out the rest of a long word, and a quiet phrase
    with it). There a sample is speech when the 50 ms around it are within 42 dB of the loudest 400 ms of the take.
    Both windows slide by the sample, so the mask moves with the take when the take starts later."""
    mask = np.zeros(x.size, dtype=bool)
    dur = x.size / float(sr)
    timed = bool(words) and any(d is not None for _, d in _word_marks(words, dur))
    spans = word_spans(words, dur) if timed else []
    if spans:
        for a, b in spans:
            mask[int(round(a * sr)):int(round(b * sr))] = True
        return mask, 'word marks'
    if not x.size:
        return mask, 'level'
    power = np.concatenate(([0.0], np.cumsum(x.astype(np.float64) ** 2)))
    n = min(x.size, int(sr * WINDOW_S))             # the loudest 400 ms wherever they start; a shorter take is one window
    with np.errstate(invalid='ignore'):             # a sample that is not a finite number: no speech, and no warning
        top = float((power[n:] - power[:-n]).max()) / n
    if not top > 1e-17:                             # nothing but digital silence (-170 dB): no speech
        return mask, 'level'
    floor, half = top * 10 ** (-RMS_FLOOR_DB / 10.0), max(1, int(round(sr * SPEECH_FRAME_S / 2)))
    if x.size > 2 * half:                           # away from the two ends of the take the 50 ms around a sample are whole
        mask[half:x.size - half + 1] = power[2 * half:] - power[:x.size + 1 - 2 * half] > floor * 2 * half
        ends = np.concatenate((np.arange(half), np.arange(x.size - half + 1, x.size)))
    else:
        ends = np.arange(x.size)
    a, b = np.maximum(ends - half, 0), np.minimum(ends + half, x.size)
    mask[ends] = power[b] - power[a] > floor * (b - a)
    return mask, 'level'


def speech_spread(x: np.ndarray, sr: int = 48000, words=None, step_s: float = SPREAD_STEP_S) -> dict:
    """The speech-only 1.2 s spread (v5.3). The window slides a thousandth of a second at a time and counts only when
    speech fills at least 60 % of it; its level is the RMS of the speech inside it, so a pause does not lower a
    window, and the step is too small for the reading to follow where the steps fall. Spread = loudest counted
    window minus quietest. `step_s` is there for the selftests, which read a take at a coarser step to show what
    the small one is for. Returns
    {'spread_speech_db': dB, or None when the counted windows cover less than 0.2 s of positions (the take is not
     judged on spread), 'speech_windows': how many window positions counted (a thousandth of a second apart),
     'speech_basis': 'word marks' | 'level' (see speech_mask),
     'speech_quiet_t': where the quietest counted window starts, in seconds, or None}."""
    n, h = int(round(sr * SPREAD_WINDOW_S)), max(1, int(round(sr * step_s)))
    mask, basis = speech_mask(x, sr, words)
    out = {'spread_speech_db': None, 'speech_windows': 0, 'speech_basis': basis, 'speech_quiet_t': None}
    if x.size < n or not mask.any():
        return out
    energy = np.concatenate(([0.0], np.cumsum(np.where(mask, x.astype(np.float64) ** 2, 0.0))))
    filled = np.concatenate(([0], np.cumsum(mask, dtype=np.int64)))
    start = np.arange(0, x.size - n + 1, h)
    count = filled[start + n] - filled[start]
    ok = count >= int(math.ceil(SPREAD_FILL * n - 1e-9))
    out['speech_windows'] = int(ok.sum())
    if (out['speech_windows'] - 1) * h >= int(round(sr * SPREAD_MIN_SLIDE_S)):      # the counted positions cover 0.2 s or more
        level = 10 * np.log10(np.maximum((energy[start + n] - energy[start])[ok] / count[ok], 1e-18))
        out['spread_speech_db'] = float(level.max() - level.min())
        out['speech_quiet_t'] = float(start[ok][int(level.argmin())]) / sr
    return out


def speaking_rms_db(path: str, words=None) -> dict:
    """Mean RMS (dBFS) of the speaking windows (within 42 dB of the loudest window) plus the 1.2 s spread —
    plain RMS, not LUFS. Returns {'rms_db', 'spread_db', 'dur'} as before ('spread_db' is the fixed-grid reading
    of grid_spread_db) and, since v5.3, the four keys of speech_spread(), measured with the take's word marks
    `words` when one of them carries a length, else from the level."""
    x = _decode(path)
    w = window_db(x)
    if w.size == 0:
        return dict({'rms_db': float('-inf'), 'spread_db': 0.0, 'dur': 0.0}, **speech_spread(x, words=words))
    speaking = w[w > w.max() - RMS_FLOOR_DB]
    return dict({'rms_db': float(speaking.mean()), 'spread_db': grid_spread_db(x), 'dur': x.size / 48000.0},
                **speech_spread(x, words=words))


def level_match(paths: Sequence[str], target_lufs: float = LUFS_TARGET_STEM, short_s: float = SHORT_PHRASE_S,
                words: Sequence | None = None) -> list[dict]:
    """Per-phase gains to land every phrase at `target_lufs`. Long phrases: integrated LUFS. Short phrases: speaking
    RMS re-based with the LUFS−RMS offset observed on the long ones (RMS as-is when there are no long phrases).
    `words` (v5.3, optional) holds the word marks of each path in the same order (None where a take has none).
    Returns [{'path', 'dur', 'method', 'measured', 'gain_db', 'spread_db'}] in input order; since v5.3 each row
    also carries 'spread_speech_db' (None = not judged), 'speech_windows', 'speech_basis' and 'speech_quiet_t'."""
    rows = []
    for i, p in enumerate(paths):
        r = speaking_rms_db(p, words[i] if words is not None and i < len(words) else None)
        row = {'path': p, 'dur': round(r['dur'], 2), 'spread_db': round(r['spread_db'], 1), 'rms_db': r['rms_db'],
               'spread_speech_db': None if r['spread_speech_db'] is None else round(r['spread_speech_db'], 1),
               'speech_windows': r['speech_windows'], 'speech_basis': r['speech_basis'],
               'speech_quiet_t': None if r['speech_quiet_t'] is None else round(r['speech_quiet_t'], 1)}
        if r['dur'] >= short_s:
            row.update(method='lufs', measured=measure_lufs(p)['lufs'])
        rows.append(row)
    long_rows = [r for r in rows if r.get('method') == 'lufs']
    offset = float(np.median([r['measured'] - r['rms_db'] for r in long_rows])) if long_rows else 0.0
    for r in rows:
        if r.get('method') != 'lufs':
            r.update(method='rms+%.1f' % offset if long_rows else 'rms', measured=r['rms_db'] + offset)
        r['measured'] = round(r['measured'], 2)
        r['gain_db'] = round(target_lufs - r['measured'], 2)
        r.pop('rms_db', None)
    return rows


def phase_gains(vo_dir: str, name: str, target_lufs: float = LUFS_TARGET_STEM) -> dict[str, dict]:
    """level_match() over vo/<name>_<phase>.mp3 in phases.json order → {phase: row}. The word marks of
    vo/<name>_words.json, when that file is there, go to the speech-only spread of each phase; with a words file that
    is missing, empty or not readable, and for a phase whose marks carry no length, the level decides what is speech."""
    ph = json.load(open(os.path.join(vo_dir, name + '_phases.json'), encoding='utf-8'))['phases']
    paths = [os.path.join(vo_dir, '%s_%s.mp3' % (name, p['name'])) for p in ph]
    try:
        marks = json.load(open(os.path.join(vo_dir, name + '_words.json'), encoding='utf-8'))
    except (OSError, ValueError):
        marks = None
    marks = marks if isinstance(marks, dict) else {}
    return {p['name']: r for p, r in zip(ph, level_match(paths, target_lufs, words=[marks.get(p['name']) for p in ph]))}


def gain_chain(delta_db: float) -> str:
    """The single static gain a phase gets (snap moves under 0.4 dB to nothing, cap lift/cut at 12 dB)."""
    d = max(-12.0, min(12.0, delta_db))
    return 'anull' if abs(d) < 0.4 else 'volume=%.2fdB' % d


# ----------------------------------------------------------------------------------------------- calibration / selftest
def _synth_voice_wav(path: str, sr: int = 48000, dur: float = 5.0, level_db: float = -20.0) -> str:
    t = np.arange(int(sr * dur)) / sr
    f0 = 140 * (1 + 0.04 * np.sin(2 * np.pi * 2.3 * t))
    ph = np.cumsum(2 * np.pi * f0 / sr)
    x = np.zeros_like(t)
    for k in range(1, 40):
        f = 140 * k
        tilt = (f / 400.0) if f < 400 else (400.0 / f)
        x += tilt * (1 + 2.0 * math.exp(-((f - 500) / 180) ** 2) + 2.5 * math.exp(-((f - 1800) / 350) ** 2)) * np.sin(k * ph)
    gate = ((np.sin(2 * np.pi * 1.4 * t) > -0.2) & (t > 0.3) & (t < dur - 0.4)).astype(np.float64)
    x = x * gate
    x *= 10 ** (level_db / 20) / math.sqrt(float((x[gate > 0] ** 2).mean()))
    raw = path + '.f32'
    open(raw, 'wb').write(x.astype(np.float32).tobytes())
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(sr), '-ac', '1', '-i', raw, path], check=True)
    os.remove(raw)
    return path


def calibrate(verbose: bool = True) -> dict[str, float]:
    """Measure the trim each costume needs to land a −20 LUFS synthetic voice back at −20 LUFS (trim=False)."""
    import tempfile
    tmp = tempfile.mkdtemp(prefix='vpres_')
    src = _synth_voice_wav(os.path.join(tmp, 'voice.wav'))
    base = measure_lufs(src)['lufs']
    out = {}
    for name, p in PRESETS.items():
        dst = os.path.join(tmp, name + '.wav')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-af', preset_chain(name, trim=False), dst], check=True)
        got = measure_lufs(dst)['lufs']
        out[name] = round(base - got, 1)
        if verbose:
            print('  %-10s in %.1f -> out %.1f LUFS   trim needed %+.1f dB%s' % (name, base, got, out[name], '' if p['costume'] else '  (not a costume: left as is)'))
    return out


def _selftest() -> int:
    import shutil
    import tempfile
    ok = True
    tmp = tempfile.mkdtemp(prefix='vpres_')
    # 1. every preset (with and without evenness / deess) parses and runs
    src = _synth_voice_wav(os.path.join(tmp, 'v.wav'))
    for name in PRESETS:
        for kw in ({}, {'evenness': 0.5, 'deess': True}):
            ch = preset_chain(name, **kw)
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-af', ch, '-f', 'null', '-'], capture_output=True, text=True)
            ok &= r.returncode == 0
            print('%-10s %-22s %s' % (name, 'evenness+deess' if kw else '', 'RUNS' if r.returncode == 0 else 'FAILED ' + r.stderr[-200:]))
    # 2. evenness formulas at the anchors
    e0, e1 = evenness_compressor(0), evenness_compressor(1)
    ok &= 'threshold=-12.0dB:ratio=2.00:attack=25.0:release=300:makeup=0.00' in e0 and 'threshold=-30.0dB:ratio=6.00:attack=5.0:release=90:makeup=9.50' in e1
    print('evenness 0: %s\nevenness 1: %s' % (e0, e1))
    # 3. jobs: a collision is refused, a non-colliding one is placed in the right stage
    try:
        preset_chain('clean', jobs=['add_clarity']); ok = False; print('collision NOT refused')
    except ValueError as e:
        print('collision refused: %s' % e)
    ch = preset_chain('telephone', jobs=['reduce_boxiness', 'add_clarity'], evenness=0.3)   # cut → sub stage, boost → tone stage
    ok &= ch.index('equalizer=f=400') < ch.index('acompressor') < ch.index('equalizer=f=3000:width_type=q:w=1.0:g=2.5') < ch.index('asoftclip')
    print('telephone + jobs: %s' % ch)
    # 4. costumes land within 1.5 dB of the source with their trims
    base = measure_lufs(src)['lufs']
    for name, p in PRESETS.items():
        if not p['costume']:
            continue
        dst = os.path.join(tmp, name + '.wav')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src, '-af', preset_chain(name), dst], check=True)
        got = measure_lufs(dst)['lufs']
        ok &= abs(got - base) <= 1.5
        print('%-10s trimmed: %.1f -> %.1f LUFS (delta %+.1f)' % (name, base, got, got - base))
    # 5. level match: three phrases at -14 / -20 / -26 dB (one short) come back to the target within 1 dB
    paths = [_synth_voice_wav(os.path.join(tmp, 'p%d.wav' % i), dur=d, level_db=lv) for i, (d, lv) in enumerate(((4.0, -14), (5.0, -20), (2.0, -26)))]
    rows = level_match(paths)
    for r in rows:
        dst = r['path'].replace('.wav', '_m.wav')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', r['path'], '-af', gain_chain(r['gain_db']), dst], check=True)
        after = speaking_rms_db(dst)['rms_db'] + (LUFS_TARGET_STEM - r['measured'] - r['gain_db'])
        after_l = measure_lufs(dst)['lufs'] if r['dur'] >= SHORT_PHRASE_S else None
        print('%s dur %.1f %-9s measured %.1f gain %+.1f -> %s' % (os.path.basename(r['path']), r['dur'], r['method'], r['measured'], r['gain_db'],
                                                                   ('%.1f LUFS' % after_l) if after_l is not None else 'short (rms path)'))
        if after_l is not None:
            ok &= abs(after_l - LUFS_TARGET_STEM) <= 1.0
    gains = [r['gain_db'] for r in rows]
    ok &= gains[0] < gains[1] < gains[2] and abs(gains[2] - gains[1] - 6) < 1.5 and abs(gains[1] - gains[0] - 6) < 1.0
    # 6. the 1.2 s spread has two readings (v5.3). A steady tone with one 0.9 s pause, started at four places: the
    #    fixed grid follows where its windows fall on the pause, the speech-only windows read the same every time.
    #    The 5.2 keys keep their meaning and every row of level_match() carries the new ones.
    grid, speech = [], []
    for lead in (0.0, 0.3, 0.6, 0.9):
        t = np.arange(int(48000 * (lead + 7.1))) / 48000.0
        on = ((t >= lead) & (t < lead + 3.0)) | ((t >= lead + 3.9) & (t < lead + 6.9))
        x = (0.1 * np.sin(2 * np.pi * 220 * t) * on).astype(np.float32)
        marks = [{'t': lead, 'd': 3.0, 'w': 'acme'}, {'t': lead + 3.9, 'd': 3.0, 'w': 'data'}]
        got = [speech_spread(x, 48000, m) for m in (marks, None)]
        ok &= [g['speech_basis'] for g in got] == ['word marks', 'level'] and all(g['spread_speech_db'] is not None and g['spread_speech_db'] < 0.5 for g in got)
        grid.append(grid_spread_db(x)); speech.append(got[0]['spread_speech_db'])
    ok &= max(grid) - min(grid) > 2.0 and [round(g, 1) for g in grid] == [3.0, 3.0, 6.0, 6.0]
    #    The fixed grid keeps its 5.2 rule, on both sides of it: a window counts when it is within 42 dB of the loudest one.
    t = np.arange(int(48000 * 7.2)) / 48000.0
    kept, left = (grid_spread_db((0.1 * np.sin(2 * np.pi * 220 * t) * np.where((t >= 2.4) & (t < 4.8), 10 ** (-under / 20.0), 1.0)).astype(np.float32))
                  for under in (41.0, 43.0))
    ok &= abs(kept - 41.0) < 0.05 and left < 0.05
    brief = speech_spread(np.ones(int(48000 * 1.35), dtype=np.float32) * 0.1)                 # 1.35 s: the window can slide 0.15 s
    whole = speech_spread(np.ones(int(48000 * 1.45), dtype=np.float32) * 0.1)                 # 1.45 s: 0.25 s, enough to be judged
    ok &= brief['spread_speech_db'] is None and brief['speech_windows'] == 151 and whole['spread_speech_db'] is not None and whole['spread_speech_db'] < 0.01
    stale = speech_spread(x, 48000, marks + [{'t': 60.0, 'd': 0.4, 'w': 'late'}])              # a mark after the end of the take: another take's marks
    ok &= stale['speech_basis'] == 'level' and word_spans('acme', 5.0) == [] and word_spans([{'t': 0.2, 'd': 0.3}, 'data', {'t': 'soon'}], 5.0) == [(0.2, 0.5)]
    ok &= word_spans([{'t': 10 ** 400}, {'t': 0.4, 'd': 10 ** 400}, {'t': 0.2, 'd': 0.3}], 5.0) == [(0.2, 0.5)]            # a number too large for a float: no mark
    nolen = [{'t': m['t'], 'w': m['w']} for m in marks]                                        # marks as 5.2 wrote them: none carries a length, the level is read
    ok &= speech_spread(x, 48000, nolen)['speech_basis'] == 'level' and speech_spread(x, 48000, nolen[:1] + marks[1:])['speech_basis'] == 'word marks'
    ok &= all(set(r) >= {'path', 'dur', 'method', 'measured', 'gain_db', 'spread_db', 'spread_speech_db', 'speech_windows', 'speech_basis', 'speech_quiet_t'}
              and r['speech_basis'] == 'level' for r in rows)
    print('1.2 s spread of a steady tone with one 0.9 s pause, four starts: fixed grid %s dB, speech-only %s dB; in a 1.35 s take the window can slide %.2f s, '
          'under %.1f s, so the take is not judged; the fixed grid of a tone with a 2.4 s stretch 41 dB under it reads %.1f dB, and %.1f dB with the stretch 43 dB '
          'under: a window more than 42 dB under the loudest is left out, as on 5.2'
          % (' '.join('%.1f' % g for g in grid), ' '.join('%.1f' % (s if s is not None else float('nan')) for s in speech),
             (brief['speech_windows'] - 1) * SPREAD_STEP_S, SPREAD_MIN_SLIDE_S, kept, left))
    # 7. the speech-only reading does not follow where its steps fall. A tone that falls 3 dB, a 0.8 s stretch 11 dB under
    #    the start, a 0.45 s pause and the tone again, started at ten places a hundredth of a second apart. The windows
    #    that hold the quiet stretch and nothing of the tone beside it start within 0.05 s of each other: a step of 0.1 s
    #    finds one of them or steps over them all, as the start falls, and the reading changes with it.
    fine, coarse = [], []
    for i in range(10):
        lead = 0.03 + 0.01 * i
        t = np.arange(int(48000 * (lead + 7.0))) / 48000.0 - lead
        amp = np.select([t < 0.0, t < 2.0, t < 2.5, t < 3.3, t < 3.75, t < 6.75], [0.0, 1.0, 10 ** (-3 / 20.0), 10 ** (-11 / 20.0), 0.0, 1.0], 0.0)
        x = (0.1 * np.sin(2 * np.pi * 220 * t) * amp).astype(np.float32)
        marks = [{'t': lead + a, 'd': d, 'w': 'acme'} for a, d in ((0.0, 2.0), (2.0, 0.5), (2.5, 0.8), (3.75, 3.0))]
        fine.append(speech_spread(x, 48000, marks)['spread_speech_db'])
        coarse.append(speech_spread(x, 48000, marks, step_s=0.1)['spread_speech_db'])
    ok &= all(v is not None for v in fine + coarse) and max(fine) - min(fine) < 0.1 and max(coarse) - min(coarse) > 0.5
    print('a 0.8 s stretch 11 dB under, before a pause, at ten starts 0.01 s apart: speech-only %.2f..%.2f dB (at a step of 0.1 s it would read %.2f..%.2f dB)'
          % (min(fine), max(fine), min(coarse), max(coarse)))
    # 8. the fill, on both sides of it: a stretch 13 dB under between two 0.3 s pauses. 0.72 s long it fills 60 % of a
    #    window by itself and reads its whole drop; 0.70 s long no window that counts holds it without the tone beside it.
    def hushed(quiet_s, lead=0.0):
        q0, q1 = 2.3, 2.3 + quiet_s
        t = np.arange(int(48000 * (lead + q1 + 2.7))) / 48000.0 - lead
        amp = np.select([t < 0.0, t < 2.0, t < q0, t < q1, t < q1 + 0.3, t < q1 + 2.3], [0.0, 1.0, 0.0, 10 ** (-13 / 20.0), 0.0, 1.0], 0.0)
        return (0.1 * np.sin(2 * np.pi * 220 * t) * amp).astype(np.float32), [{'t': lead + a, 'd': d, 'w': 'acme'} for a, d in ((0.0, 2.0), (q0, quiet_s), (q1 + 0.3, 2.0))]

    alone, beside = (speech_spread(take, 48000, words)['spread_speech_db'] for take, words in (hushed(0.72), hushed(0.70)))
    ok &= alone is not None and beside is not None and abs(alone - 13.0) < 0.05 and 10.9 < beside < 11.4
    flat = np.ones(int(48000 * 1.5), dtype=np.float32) * 0.1      # a window that speech fills 60 % exactly counts: one position holds a 0.72 s word whole
    exact, short = (speech_spread(flat, 48000, [{'t': 0.0, 'd': d, 'w': 'acme'}])['speech_windows'] for d in (0.72, 0.719))
    ok &= exact == 1 and short == 0
    print('a stretch 13 dB under between two 0.3 s pauses: 0.72 s long it fills %d %% of a window by itself and reads %.2f dB; 0.70 s long it is read with the tone '
          'beside it, %.2f dB; a window that a 0.72 s word fills to %d %% exactly counts (%d position), a 0.719 s word fills none (%d)'
          % (round(SPREAD_FILL * 100), alone if alone is not None else float('nan'), beside if beside is not None else float('nan'), round(SPREAD_FILL * 100), exact, short))
    # 9. read from the level, the reading does not follow where the take starts. The same take with marks that carry no
    #    length, started at twelve places within 0.1 s: a sample is speech by the 50 ms around it, not by a frame counted
    #    from the first sample, so the mask of the later take is the same mask moved, and the reading stays.
    x, marks = hushed(0.72, lead=0.2)
    nolen = [{'t': m['t'], 'w': m['w']} for m in marks]
    first, basis = speech_mask(x, 48000, nolen)
    moved, level = [], [speech_spread(x, 48000, nolen)['spread_speech_db']]
    for s in (0.0073, 0.0171, 0.0262, 0.0355, 0.0449, 0.0547, 0.0638, 0.0731, 0.0829, 0.0917, 0.1):
        k = int(round(48000 * s))
        later = np.concatenate((np.zeros(k, dtype=np.float32), x))
        mask = speech_mask(later, 48000, [dict(m, t=m['t'] + k / 48000.0) for m in nolen])[0]
        moved.append(bool(np.array_equal(mask[k:], first)) and not mask[:k].any())
        level.append(speech_spread(later, 48000)['spread_speech_db'])
    ok &= basis == 'level' and all(moved) and all(v is not None for v in level) and max(level) - min(level) < 0.05 and abs(level[0] - 13.0) < 0.6
    print('the same take read from the level (marks with no length), twelve starts within 0.1 s: %.2f..%.2f dB; the mask moved with the take at %d of %d starts'
          % (min(v for v in level if v is not None), max(v for v in level if v is not None), sum(moved), len(moved)))
    # 10. what the level calls speech, on both sides of its floor. The loudest 400 ms of the take are a burst 10 dB over
    #     the tone that follows it; a 0.8 s stretch 41 dB under that burst is speech, the same stretch 43 dB under it is not.
    def faint(under):
        t = np.arange(int(48000 * 6.0)) / 48000.0
        amp = np.select([t < 0.4, t < 2.4, t < 2.7, t < 3.5, t < 3.8, t < 5.8], [10 ** 0.5, 1.0, 0.0, 10 ** ((10.0 - under) / 20.0), 0.0, 1.0], 0.0)
        return (0.05 * np.sin(2 * np.pi * 220 * t) * amp).astype(np.float32)

    stretch = slice(int(48000 * 2.7), int(48000 * 3.5))
    heard, unheard = (speech_mask(faint(under), 48000)[0][stretch] for under in (41.0, 43.0))
    ok &= heard.mean() > 0.9 and not unheard.any()
    print('read from the level, a 0.8 s stretch 41 dB under the loudest 400 ms of the take is speech (%.0f %% of its samples), '
          'the same stretch 43 dB under them is not (%.0f %%)' % (heard.mean() * 100, unheard.mean() * 100))
    # 11. phase_gains() (--level-match) hands the word marks of vo/<name>_words.json to the speech-only reading; a phase
    #     whose marks carry no length (p2) is read from the level; a words file that is empty is no marks, not a crash,
    #     and the gains are the same either way
    vo = os.path.join(tmp, 'vo')
    os.makedirs(vo)
    for i, p in enumerate(paths):
        shutil.copyfile(p, os.path.join(vo, 'acme_p%d.mp3' % i))                # the name the function builds; ffmpeg reads the WAV by its content
    with open(os.path.join(vo, 'acme_phases.json'), 'w', encoding='utf-8') as f:
        json.dump({'phases': [{'name': 'p%d' % i} for i in range(len(paths))]}, f)
    with open(os.path.join(vo, 'acme_words.json'), 'w', encoding='utf-8') as f:
        json.dump({'p1': [{'t': 0.4, 'd': 4.0, 'w': 'acme'}], 'p2': [{'t': 0.4, 'w': 'acme'}, {'t': 0.9, 'w': 'data'}]}, f)
    marked = phase_gains(vo, 'acme')
    open(os.path.join(vo, 'acme_words.json'), 'w').close()
    bare = phase_gains(vo, 'acme')
    ok &= [marked[k]['speech_basis'] for k in ('p0', 'p1', 'p2')] == ['level', 'word marks', 'level'] and all(r['speech_basis'] == 'level' for r in bare.values())
    ok &= [r['gain_db'] for r in marked.values()] == gains == [r['gain_db'] for r in bare.values()]
    print('--level-match: the marks of vo/<name>_words.json reach the speech-only reading (no marks: %s, marks with a length: %s, marks with no length: %s); '
          'an empty words file is read as no marks (%s)'
          % (tuple(marked[k]['speech_basis'] for k in ('p0', 'p1', 'p2')) + (', '.join(sorted({r['speech_basis'] for r in bare.values()})),)))
    shutil.rmtree(tmp, ignore_errors=True)
    print('SELFTEST %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='ffmpeg voice preset chains + per-phase level match', formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('preset', nargs='?', help=' | '.join(PRESETS))
    ap.add_argument('--evenness', type=float); ap.add_argument('--deess', action='store_true')
    ap.add_argument('--job', action='append', default=[], help=' | '.join(JOBS))
    ap.add_argument('--no-trim', action='store_true', help='omit the costume level trim')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--level-match', nargs=2, metavar=('VO_DIR', 'NAME'), help='print per-phase gains for vo/<name>_<phase>.mp3')
    ap.add_argument('--target', type=float, default=LUFS_TARGET_STEM)
    ap.add_argument('--calibrate', action='store_true'); ap.add_argument('--selftest', action='store_true')
    a = ap.parse_args(argv)
    if a.selftest:
        return _selftest()
    if a.calibrate:
        print(json.dumps(calibrate(), indent=1)); return 0
    if a.list:
        for n, p in PRESETS.items():
            print('%-10s %-8s trim %+.1f dB  %s' % (n, 'costume' if p['costume'] else 'preset', p['trim_db'], p['use']))
        for n, (f, g, q) in JOBS.items():
            print('job %-18s %d Hz %+.1f dB Q%.1f' % (n, f, g, q))
        return 0
    if a.level_match:
        rows = phase_gains(a.level_match[0], a.level_match[1], a.target)
        for ph, r in rows.items():                  # 'spread' is the fixed-grid reading, 'speech-only' the v5.3 one
            so = 'not judged' if r['spread_speech_db'] is None else '%4.1f dB' % r['spread_speech_db']
            print('%-14s dur %5.2f  %-9s %6.1f  gain %+5.1f dB  spread %4.1f dB  speech-only %s  -> %s'
                  % (ph, r['dur'], r['method'], r['measured'], r['gain_db'], r['spread_db'], so, gain_chain(r['gain_db'])))
        return 0
    if not a.preset:
        ap.error('preset name required (or --list / --level-match / --selftest)')
    print(preset_chain(a.preset, a.evenness, a.deess, a.job, trim=not a.no_trim))
    return 0


if __name__ == '__main__':
    sys.exit(main())
