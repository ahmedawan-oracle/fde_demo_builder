# -*- coding: utf-8 -*-
"""audio_gate.py — qa_film.py plug-in: does the voice actually sit over the bed, and does the duck behave?

    python gates/audio_gate.py --selftest

Gate 8 measures the integrated loudness of the finished file; a bed that buries the voice still passes if the
sum is −16 LUFS. These gates read the pre-master STEMS build_film.py writes (out/stem_vo_<name>.wav and
out/stem_bed_<name>.wav — the master applies one linear gain, so every difference below is preserved) and the
narration's own word times, so they need no detector and are fully deterministic.

  voice over bed   median over speech windows of (voice_M − bed_M) in LU: target ≥ 12, FAIL below 9
                   (momentary LUFS every 100 ms via ebur128; a relationship gate, never an absolute target)
  duck depth       bed_M under speech vs the bed's recovered level in gaps ≥ 0.8 s: 3 … 12 dB
                   (0 = the duck is not working, > 12 = a limp bed). Measured in the CARVED band (the split from
                   out/carve_<name>.json, default 250–2500 Hz) when the film uses the carve, full-band otherwise.
  duck breathes    in every gap ≥ 1.5 s the bed recovers ≥ 60 % of the duck depth (a slow release must still
                   come back between sentences)
  voices even      per-phase stems vo/<name>_<phase>.mp3 within ±1.5 LU of the cast median (phrases < 3 s are
                   measured as speaking-window RMS re-based onto LUFS), and the 1.2 s spread of each phase within
                   its limit. The spread has two readings (v5.3, audio/voice_presets.py) on different scales,
                   each with its own limit. Fixed grid, as since 5.2: windows that do not overlap, anchored at
                   the first sample, the silence inside a window counted, so the value follows where the grid
                   falls on a pause; limit 8 dB (4–6 dB is normal prosody, 12 dB is a defect). Speech-only: the
                   window slides a thousandth of a second at a time, so that the reading does not follow where
                   its steps fall, and counts only when speech fills 60 % of it (0.72 s); its level is the RMS
                   of that speech; a take whose counted windows cover less than 0.2 s of positions is not judged
                   on spread; limit 12 dB (on synthesized narration about 5 dB is normal prosody, one take in
                   ten reads over 8 dB and one in a hundred over 9.6; a phrase end that the voice drops by
                   about 11 dB reads 13 dB). Speech is the take's word marks in vo/<name>_words.json when at
                   least one of them carries a length (a word runs from t to t + d; a mark with no d among
                   them, to 0.03 s before the next word and 0.35 s at most). A take with no marks, or with marks
                   none of which carries a length (a film voiced before v5.3), is read from its level: a sample
                   is speech when the 50 ms around it are within 42 dB of the loudest 400 ms of the take. On a
                   film with a v5.3 key (film.json "product_camera", or a qa.json "narration" block) the
                   speech-only reading decides; the fixed grid is not judged there (it is printed beside a take
                   that fails), and where qa.json sets voice_spread_db the detail says that it does not decide
                   there and names the limit used. On any other film a take fails on spread only when both
                   readings are over their limits, so 5.3 fails no take that 5.2.6 passed; where only the
                   speech-only one is, the row passes with a `warn:` that names the take and both readings.
                   The detail says which reading decided. What the speech-only reading does not see whole: a
                   quiet phrase shows its whole drop only in a window that holds none of the louder words
                   beside it, so a phrase with less than 0.72 s of speech never does, and one shorter than the
                   window needs a pause beside it (in the selftest a 0.68 s phrase 17 dB and more under the
                   start of its sentence reads 13.9 to 14.0 dB). Read from the level, a breath or room tone
                   within 42 dB of the loudest 400 ms counts as speech.
                   Beside an audio/voice_presets.py from before v5.3 (gates/ copied into a project, audio/ not)
                   there is no speech-only reading: the fixed grid alone decides, as on 5.2, and the row
                   carries a `warn:` that says to copy audio/ too.
  true peak        out/master_<name>.wav ≤ −1.4 dBTP (build target −1.5) and the voice stem is not clipped (≤ −0.1)
  mono upmix       the voice stem is stereo with L = R and sits within 0.7 dB of the mono source: the default
                   mono→stereo rematrix (aformat / -ac 2) loses 3 dB and this catches it

qa.json keys (defaults): voice_over_bed_lu 12, voice_over_bed_fail_lu 9, duck_min_db 3, duck_max_db 12,
duck_recover_frac 0.6, voices_even_lu 1.5, voice_spread_db 8, voice_spread_speech_db 12, tp_max_dbtp -1.4,
upmix_tol_db 0.7. voice_spread_db is the limit of the fixed-grid reading of the 1.2 s spread, as on 5.2;
voice_spread_speech_db (v5.3) is the limit of the speech-only reading. A voice_spread_db that qa.json sets is
never used for the speech-only reading: on a film with no v5.3 key it loosens or tightens what 5.2 judged, so 5.3
is never the stricter of the two there, and on a film with a v5.3 key it does not decide.
Gates whose inputs legitimately do not exist (no bed configured, no per-phase stems) PASS with a 'skipped'
detail; inputs that are configured but missing (bed set, stems absent) FAIL with the hook to add.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'audio'))
import carve_bed                                  # noqa: E402  (speech_spans, decode)
import voice_presets                              # noqa: E402  (level_match, measure_lufs)

GATE_NAMES = ['voice over bed', 'duck depth', 'duck breathes', 'voices even', 'true peak', 'mono upmix']
DEFAULTS = {'voice_over_bed_lu': 12.0, 'voice_over_bed_fail_lu': 9.0, 'duck_min_db': 3.0, 'duck_max_db': 12.0,
            'duck_recover_frac': 0.6, 'voices_even_lu': 1.5, 'voice_spread_db': 8.0, 'voice_spread_speech_db': 12.0,
            'tp_max_dbtp': -1.4, 'upmix_tol_db': 0.7}
GAP_DEPTH_S, GAP_BREATHE_S, SPEAK_RANGE_DB, SILENCE_LUFS, TAIL = 0.8, 1.5, 30.0, -70.0, 1.2
STEMS_HINT = 'add the stems hook to build_film.mixdown (see references/audio-carve-and-beats.md)'


# ----------------------------------------------------------------------------------------------- measurement
def momentary_lufs(path: str, band: tuple[float, float] | None = None) -> np.ndarray:
    """Momentary loudness (LUFS) every 100 ms, index k ↔ t = 0.1·k. `band` = (lo, hi) Hz measures a band-passed copy
    (4th-order Linkwitz-Riley split, the same acrossover the carve uses, keeping the middle band)."""
    pre = 'acrossover=split=%d %d:order=4th[a][b][c];[a]anullsink;[c]anullsink;[b]' % band if band else ''
    af = pre + 'ebur128=metadata=1,ametadata=mode=print:key=lavfi.r128.M:file=-'
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-i', path]
    cmd += ['-filter_complex', '[0:a]' + af + '[o]', '-map', '[o]'] if band else ['-map', '0:a:0', '-af', af]
    r = subprocess.run(cmd + ['-f', 'null', '-'], check=True, capture_output=True, text=True)
    vals = [float(v) for v in re.findall(r'lavfi\.r128\.M=([^\s]+)', r.stdout)]
    if not vals:
        raise RuntimeError('ebur128 produced no momentary values for %s: %s' % (path, r.stderr[-200:]))
    values = np.asarray(vals)
    invalid = np.flatnonzero(~np.isfinite(values))
    if invalid.size:
        # Some FFmpeg builds emit NaN for digital silence. Preserve the 100 ms
        # slots only after checking PCM; dropping them shifts every later gate.
        probe = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'a:0',
                                '-show_entries', 'stream=channels', '-of', 'json', path],
                               check=True, capture_output=True, text=True)
        channels = int(json.loads(probe.stdout)['streams'][0]['channels'])
        decode = ['ffmpeg', '-nostdin', '-v', 'error', '-i', path]
        decode += (['-filter_complex', '[0:a]' + pre + 'anull[o]', '-map', '[o]']
                   if band else ['-map', '0:a:0'])
        pcm = subprocess.run(decode + ['-ar', '48000', '-f', 'f32le', '-'],
                             check=True, capture_output=True).stdout
        samples = np.frombuffer(pcm, dtype=np.float32).reshape(-1, channels)
        for index in invalid:
            window = samples[max(0, (index - 3) * 4800):(index + 1) * 4800]
            partial_tail = (index == len(values) - 1 and index * 4800 < len(samples) < (index + 1) * 4800)
            if (not (np.isnan(values[index]) or values[index] == -np.inf) or not window.size
                    or (not partial_tail and len(window) != min(index + 1, 4) * 4800)
                    or not np.isfinite(window).all()
                    or np.any(np.sqrt(np.mean(window.astype(np.float64) ** 2, axis=0)) > 1e-8)):
                raise RuntimeError('non-finite loudness on a non-silent window at %.1fs' % (index / 10))
            values[index] = -120.0
    return values


def frames_in(spans, n: int, total: float) -> np.ndarray:
    """Boolean mask over 100 ms frames that fall inside any span (clipped to the narration clock)."""
    m = np.zeros(n, dtype=bool)
    for s, e in spans:
        a, b = int(math.floor(max(0.0, s) * 10)), int(math.ceil(min(e, total) * 10))
        m[a:min(b, n)] = True
    return m


def gaps_between(spans, total: float, min_len: float):
    """Gaps between consecutive speech spans (head and tail excluded) at least `min_len` long."""
    out = []
    for (s0, e0), (s1, e1) in zip(spans, spans[1:]):
        if s1 - e0 >= min_len and e0 < total:
            out.append((e0, min(s1, total)))
    return out


def true_peak(path: str) -> float:
    return voice_presets.measure_lufs(path)['tp']


def channel_rms_db(path: str, pre: str = '') -> list[float]:
    """Per-channel RMS (dBFS) via astats, optionally after a filter chain `pre` (e.g. the voice preset)."""
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', path, '-af', (pre + ',' if pre else '') + 'astats=measure_perchannel=RMS_level:measure_overall=none',
                        '-f', 'null', '-'], capture_output=True, text=True)
    return [float(l.split(':')[-1]) for l in r.stderr.splitlines() if 'RMS level dB' in l]


# ----------------------------------------------------------------------------------------------- the 1.2 s spread
def is_v53_film(cfg, qa) -> bool:
    """A film on the v5.3 keys: film.json carries "product_camera", or qa.json a "narration" block."""
    return bool((isinstance(cfg, dict) and cfg.get('product_camera') is not None)
                or (isinstance(qa, dict) and qa.get('narration') is not None))


def spread_verdict(takes, grid_limit: float, speech_limit: float, v53: bool, grid_set: bool = False) -> tuple[bool, str]:
    """Judge the 1.2 s spread of the takes of a cast. `takes` = [(label, fixed-grid dB, speech-only dB or None when the
    take's speech-only windows cover less than 0.2 s, start of its quietest such window in seconds or None)], the two
    readings of audio/voice_presets.py. The readings are on different scales and each has its own limit: `grid_limit`
    (qa.json voice_spread_db) for the fixed grid, `speech_limit` (voice_spread_speech_db) for the speech-only reading.
    On a v5.3 film the speech-only reading decides and the fixed grid is not judged (it is printed beside a take that
    fails); `grid_set` says that qa.json sets voice_spread_db, and the text then says that it does not decide on this
    film. On any other film a take fails only when both readings are over their limits, and a take over on the
    speech-only reading alone is a warning. Returns (ok, the text for the row's detail); the text names the reading
    that decided."""
    def over(v, limit):
        return v is not None and v > limit

    def both(t):
        new = 'not judged' if t[2] is None else '%.1f dB' % t[2]
        where = ', quietest from %.1f s' % t[3] if over(t[2], speech_limit) and t[3] is not None else ''
        return '%s (fixed grid %.1f, speech-only %s%s)' % (t[0], t[1], new, where)

    lim = '%g' % speech_limit
    if v53:
        fails = [t for t in takes if over(t[2], speech_limit)]
        judged = [t for t in takes if t[2] is not None]
        text = '  1.2 s spread judged on speech-only windows (v5.3 film): '
        if fails:
            text += 'over %s dB in %s' % (lim, ', '.join(both(t) for t in fails[:4]))
        elif judged:
            widest = max(judged, key=lambda t: t[2])
            text += 'widest %.1f dB in %s (limit %s)' % (widest[2], widest[0], lim)
        else:
            text += 'no take is over %s dB' % lim
        if grid_set:
            text += '; voice_spread_db in qa.json limits the fixed grid, which is not judged on this film: the limit used is voice_spread_speech_db, %s dB' % lim
    else:
        fails = [t for t in takes if over(t[1], grid_limit) and over(t[2], speech_limit)]
        warns = [t for t in takes if over(t[2], speech_limit) and not over(t[1], grid_limit)]
        grid_only = [t for t in takes if over(t[1], grid_limit) and not over(t[2], speech_limit)]
        limits = 'both limits (fixed grid %g dB, speech-only %s dB)' % (grid_limit, lim)
        text = '  1.2 s spread judged on the fixed grid and on speech-only windows together (no v5.3 key): '
        text += ('over %s in %s' % (limits, ', '.join(both(t) for t in fails[:4]))) if fails else 'no take is over %s' % limits
        if grid_only:
            text += '; over on the fixed grid alone in %s' % ', '.join(both(t) for t in grid_only[:4])
        if warns:
            text += ('  warn: over on speech-only windows alone in %s - it passes here and fails on a film with a v5.3 key'
                     % ', '.join(both(t) for t in warns[:4]))
    unjudged = [t[0] for t in takes if t[2] is None]
    if unjudged:
        text += '  not judged on spread (under 0.2 s of speech-only windows): %s' % ', '.join(unjudged[:6])
    return not fails, text


# ----------------------------------------------------------------------------------------------- gate
def run(ctx: dict) -> list[tuple[str, bool, str]]:
    cfg, qa, proj = ctx.get('cfg', {}), ctx.get('qa', {}), ctx['project']
    Q = {k: float(qa.get(k, v)) for k, v in DEFAULTS.items()}
    name = cfg.get('name', 'film')
    out = os.path.join(proj, 'out')
    stem_vo, stem_bed = os.path.join(out, 'stem_vo_%s.wav' % name), os.path.join(out, 'stem_bed_%s.wav' % name)
    master, vo_src = os.path.join(out, 'master_%s.wav' % name), os.path.join(proj, 'vo_%s.mp3' % name)
    # v5.3: on a second-language cut ctx['words'] is the picture's clock (the source words on the target narration) and
    # ctx['spoken'] holds what the voice says; the speech spans are measured on the voice. Without a variant the two are one
    ph, wd = ctx.get('vo_phases'), ctx.get('spoken') or ctx.get('words')
    total = float(ph['total']) if ph else float(ctx.get('dur', 0.0)) - TAIL
    spans = carve_bed.speech_spans(ph, wd or {}) if ph else []
    res: list[tuple[str, bool, str]] = []
    has_bed = bool(cfg.get('bed'))

    # -- voice over bed / duck depth / duck breathes --------------------------------------------------------------
    if not has_bed:
        res += [(n, True, 'skipped: no bed configured') for n in GATE_NAMES[:3]]
    elif not (os.path.exists(stem_vo) and os.path.exists(stem_bed)):
        res += [(n, False, 'stems missing: ' + STEMS_HINT) for n in GATE_NAMES[:3]]
    elif not spans:
        res += [(n, False, 'no speech spans: vo/<name>_phases.json missing') for n in GATE_NAMES[:3]]
    else:
        band = None
        cj = os.path.join(out, 'carve_%s.json' % name)
        if cfg.get('carve') or os.path.exists(cj):
            band = tuple(json.load(open(cj, encoding='utf-8'))['split']) if os.path.exists(cj) else (250, 2500)
            band = (int(band[0]), int(band[1]))
        v, b = momentary_lufs(stem_vo), momentary_lufs(stem_bed)
        bb = momentary_lufs(stem_bed, band) if band else b
        n = min(v.size, b.size, bb.size)
        v, b, bb = v[:n], b[:n], bb[:n]
        speech = frames_in(spans, n, total)
        voiced = speech & (v > max(v[speech].max() if speech.any() else SILENCE_LUFS, SILENCE_LUFS + 1) - SPEAK_RANGE_DB) & (b > SILENCE_LUFS)
        if voiced.sum() < 5:
            res.append(('voice over bed', False, 'too few voiced frames (%d) to compare' % int(voiced.sum())))
        else:
            diff = float(np.median(v[voiced] - b[voiced]))
            okv = diff >= Q['voice_over_bed_fail_lu']
            res.append(('voice over bed', okv, 'voice - bed median %.1f LU over %d frames (target >= %.0f, fail < %.0f)%s'
                        % (diff, int(voiced.sum()), Q['voice_over_bed_lu'], Q['voice_over_bed_fail_lu'],
                           '' if diff >= Q['voice_over_bed_lu'] else '  BELOW TARGET')))
        under = float(np.mean(bb[voiced])) if voiced.sum() else float('nan')
        gaps = gaps_between(spans, total, GAP_DEPTH_S)
        gap_levels = [float(bb[a:c].max()) for a, c in ((int(s * 10), int(e * 10)) for s, e in gaps) if c > a and (bb[a:c] > SILENCE_LUFS).any()]
        where = 'band %d-%d Hz' % band if band else 'full band'
        if not gap_levels:
            res.append(('duck depth', True, 'skipped: no gaps >= %.1f s to compare against (%s)' % (GAP_DEPTH_S, where)))
            depth = 0.0
        else:
            depth = float(np.mean(gap_levels)) - under
            okd = Q['duck_min_db'] <= depth <= Q['duck_max_db']
            res.append(('duck depth', okd, '%s: bed %.1f under speech vs %.1f recovered in %d gaps = %.1f dB duck (want %.0f..%.0f)'
                        % (where, under, float(np.mean(gap_levels)), len(gap_levels), depth, Q['duck_min_db'], Q['duck_max_db'])))
        long_gaps = gaps_between(spans, total, GAP_BREATHE_S)
        if depth < 0.5 or not long_gaps:
            res.append(('duck breathes', True, 'skipped: %s' % ('no duck to recover from' if depth < 0.5 else 'no gaps >= %.1f s' % GAP_BREATHE_S)))
        else:
            rec = []
            for s, e in long_gaps:
                a, c = int(s * 10), int(e * 10)
                seg = bb[a:c]
                rec.append((round(s, 1), round((float(seg.max()) - under) / depth, 2) if seg.size else 0.0))
            bad = [(t, f) for t, f in rec if f < Q['duck_recover_frac']]
            res.append(('duck breathes', not bad, ('%d gaps >= %.1f s all recover >= %.0f%% of the %.1f dB duck' % (len(rec), GAP_BREATHE_S, Q['duck_recover_frac'] * 100, depth))
                        if not bad else 'bed stays down in gaps at %s (recovered fraction)' % bad[:4]))

    # -- voices even ----------------------------------------------------------------------------------------------
    vo_dir = os.path.join(proj, 'vo')
    stems = [(p['name'], os.path.join(vo_dir, '%s_%s.mp3' % (name, p['name']))) for p in (ph['phases'] if ph else [])]
    stems = [(n, f) for n, f in stems if os.path.exists(f)]
    if len(stems) < 2:
        res.append(('voices even', True, 'skipped: fewer than two per-phase stems in vo/'))
    else:
        label = lambda r: os.path.basename(r['path']).replace(name + '_', '').replace('.mp3', '')
        # v5.3: the word marks of each take (what the voice says) go to the speech-only reading of the 1.2 s spread. An
        # audio/voice_presets.py from before v5.3 beside this gate (gates/ copied into a project, audio/ not) has no such
        # reading: the fixed grid alone decides, as on 5.2, and the row says so
        marks = wd if isinstance(wd, dict) else {}
        two = hasattr(voice_presets, 'speech_spread')
        rows = voice_presets.level_match([f for _, f in stems], **({'words': [marks.get(n) for n, _ in stems]} if two else {}))
        lv = np.array([r['measured'] for r in rows])
        med = float(np.median(lv))
        off = [(label(r), round(r['measured'] - med, 1)) for r in rows if abs(r['measured'] - med) > Q['voices_even_lu']]
        if two:                                     # each reading against its own limit; voice_spread_db stays the fixed grid's, as on 5.2
            ok_spread, spread_text = spread_verdict([(label(r), r['spread_db'], r['spread_speech_db'], r['speech_quiet_t']) for r in rows],
                                                    Q['voice_spread_db'], Q['voice_spread_speech_db'], is_v53_film(cfg, qa),
                                                    grid_set='voice_spread_db' in qa)
        else:
            wide = [(label(r), r['spread_db']) for r in rows if r['spread_db'] > Q['voice_spread_db']]
            ok_spread, spread_text = not wide, ('  1.2 s spread > %.0f dB: %s' % (Q['voice_spread_db'], wide[:4]) if wide else '') + (
                '  warn: audio/voice_presets.py in this project is from before v5.3, so the 1.2 s spread was read on the fixed grid alone - copy audio/ from the plugin too')
        detail = '%d phases, median %.1f LUFS, spread %.1f..%.1f' % (len(rows), med, lv.min() - med, lv.max() - med)
        if off:
            detail += '  OFF by > %.1f LU: %s' % (Q['voices_even_lu'], off[:4])
        res.append(('voices even', not off and ok_spread, detail + spread_text))

    # -- true peak ------------------------------------------------------------------------------------------------
    target = master if os.path.exists(master) else ctx.get('film')
    try:
        tp = true_peak(target)
        parts = ['%s %.2f dBTP (max %.1f)' % (os.path.basename(target), tp, Q['tp_max_dbtp'])]
        okt = tp <= Q['tp_max_dbtp']
        if os.path.exists(stem_vo):
            tpv = true_peak(stem_vo)
            parts.append('voice stem %.2f dBTP' % tpv)
            okt &= tpv <= -0.1
        res.append(('true peak', okt, '  '.join(parts)))
    except Exception as e:
        res.append(('true peak', False, 'measurement failed: %s' % e))

    # -- mono upmix -----------------------------------------------------------------------------------------------
    if not os.path.exists(stem_vo):                         # before the stems hook exists: L = R sanity on the film only
        ch = channel_rms_db(ctx['film']) if ctx.get('film') and os.path.exists(ctx['film']) else []
        oku = len(ch) == 2 and abs(ch[0] - ch[1]) <= 0.2
        res.append(('mono upmix', oku, 'film L %.1f R %.1f dBFS; level check skipped (no voice stem): %s' % (ch[0], ch[1], STEMS_HINT) if len(ch) == 2
                    else 'film audio has %d channels (want stereo)' % len(ch)))
    elif not os.path.exists(vo_src):
        res.append(('mono upmix', False, 'narration %s missing' % os.path.basename(vo_src)))
    else:
        ch = channel_rms_db(stem_vo)
        vp = cfg.get('voice_preset')                            # the stem is tapped AFTER the preset: measure the source through it too
        pre = voice_presets.preset_chain(vp, cfg.get('voice_evenness'), cfg.get('voice_deess', False), cfg.get('voice_jobs', [])) if vp else ''
        src = channel_rms_db(vo_src, pre)
        if len(ch) != 2 or not src:
            res.append(('mono upmix', False, 'voice stem has %d channels (want stereo)' % len(ch)))
        else:
            loss = src[0] - ch[0]
            oku = abs(loss) <= Q['upmix_tol_db'] and abs(ch[0] - ch[1]) <= 0.2
            res.append(('mono upmix', oku, 'stem L %.1f R %.1f vs mono source%s %.1f dBFS (loss %.1f dB, tol %.1f)%s'
                        % (ch[0], ch[1], ' via preset %s' % vp if vp else '', src[0], loss, Q['upmix_tol_db'],
                           '' if oku else '  -> upmix with pan=stereo|FL=FL+FC|FR=FR+FC, not aformat/-ac 2')))
    return res


# ----------------------------------------------------------------------------------------------- selftest
_ST_DUR = (0.24, 0.38, 0.16, 0.42, 0.30, 0.20, 0.34, 0.26)        # the word lengths (s) and the word levels (dB) that a
_ST_LEV = (0.0, -2.0, -4.0, 1.0, -1.0, -3.0, 1.0, -2.0)           # synthetic take cycles through


def _st_carrier(sr: int, dur: float) -> np.ndarray:
    """A 130 Hz harmonic stack with a slow vibrato, RMS 1: the sound every word of a synthetic take is cut from."""
    t = np.arange(int(sr * dur)) / sr
    ph = np.cumsum(2 * np.pi * 130 * (1 + 0.03 * np.sin(2 * np.pi * 2.1 * t)) / sr)
    x = np.zeros(t.size)
    for k in range(1, 13):
        f = 130.0 * k
        x += ((f / 400.0) if f < 400 else (400.0 / f)) * np.sin(k * ph)
    return x / math.sqrt(float((x ** 2).mean()))


def _st_sentence(n_words: int, shift: int) -> list[tuple[float, float]]:
    """(seconds, dB) for each word of a synthetic sentence: the first word 2 dB down and the last 4 dB down, the way a
    voice declines toward a full stop."""
    return [(_ST_DUR[(i + shift) % 8], _ST_LEV[(i + shift) % 8] - (2.0 if i == 0 else 0.0) - (4.0 if i == n_words - 1 else 0.0))
            for i in range(n_words)]


def _st_take(carrier: np.ndarray, sentences, lead: float = 0.0, tempo: float = 1.0, pause: float = 0.9, tail: float = 0.1, sr: int = 48000):
    """A take made by code, no speech service: every word is a burst of `carrier` at its own level around -20 dBFS,
    words 0.02 s apart, sentences `pause` apart, after `lead` seconds of silence. Returns (samples, word marks
    [{'t', 'd', 'w'}] as the voice generator writes them)."""
    marks, t = [], lead
    for si, sent in enumerate(sentences):
        for d, lv in sent:
            marks.append({'t': round(t, 3), 'd': round(d / tempo, 3), 'w': 'acme%d' % len(marks), 'db': lv})
            t = marks[-1]['t'] + marks[-1]['d'] + 0.02
        if si + 1 < len(sentences):
            t += pause - 0.02
    env = np.zeros(int(round((t - 0.02 + tail) * sr)))
    for m in marks:
        a, b = int(round(m['t'] * sr)), int(round((m['t'] + m['d']) * sr))
        r = min(int(0.015 * sr), (b - a) // 2)
        ramp = 0.5 - 0.5 * np.cos(np.pi * np.arange(r) / r)
        e = np.ones(b - a)
        e[:r], e[b - a - r:] = ramp, ramp[::-1]
        env[a:b] = e * 10 ** ((m['db'] - 20.0) / 20.0)
    return (carrier[:env.size] * env).astype(np.float32), [{'t': m['t'], 'd': m['d'], 'w': m['w']} for m in marks]


def _st_even(carrier: np.ndarray, lead: float, tempo: float):
    """An even voice: three sentences 0.9 s apart, nothing but the word-to-word prosody of _ST_LEV."""
    return _st_take(carrier, [_st_sentence(9, 0), _st_sentence(8, 3), _st_sentence(10, 5)], lead=lead, tempo=tempo)


def _st_dropped(carrier: np.ndarray, lead: float, drop: float = 11.0):
    """The same voice with its last phrase `drop` dB under: five words that follow the second sentence without a pause,
    and the take ends on them."""
    body = _st_sentence(7, 3)
    body[-1] = (body[-1][0], body[-1][1] + 4.0)                    # not a full stop: the quiet phrase runs straight on
    return _st_take(carrier, [_st_sentence(9, 0), body + [(d, lv - drop) for d, lv in _st_sentence(5, 6)]], lead=lead)


def _st_slow(carrier: np.ndarray, lead: float):
    """A slow voice, every word 0.62 to 0.8 s long: one sentence, a 0.9 s pause, and a second sentence whose last three
    words are 12 dB under."""
    durs, levs = (0.70, 0.78, 0.62, 0.74, 0.66, 0.80, 0.64, 0.72), (0.0, -2.0, -1.0, 1.0, -3.0, 0.0, -2.0, 1.0)
    word = lambda i, under=0.0: (durs[i % 8], levs[i % 8] - under)
    return _st_take(carrier, [[word(i) for i in range(5)], [word(i) for i in range(3, 7)] + [word(i, 12.0) for i in range(6, 9)]], lead=lead)


def _st_later(x: np.ndarray, marks, s: float, sr: int = 48000):
    """The same take started `s` seconds later: silence put before it, its word marks moved with it."""
    k = int(round(s * sr))
    return np.concatenate((np.zeros(k, dtype=np.float32), x)), [dict(m, t=m['t'] + k / float(sr)) for m in marks]


def _selftest() -> int:
    import shutil
    import tempfile
    SR = 48000
    tmp = tempfile.mkdtemp(prefix='agate_')
    os.makedirs(os.path.join(tmp, 'out')); os.makedirs(os.path.join(tmp, 'vo'))
    name = 'film'
    # a 14 s narration of three phrases with a 2.2 s gap and a 1.0 s gap; words every ~0.45 s
    phases, words, t = [], {}, 0.6
    for pname, dur, gap in (('open', 3.2, 2.2), ('mid', 3.6, 1.0), ('close', 2.8, 0.0)):
        n_w = int(dur / 0.45)
        words[pname] = [{'t': round(0.1 + i * 0.45, 3), 'w': 'acme%d' % i} for i in range(n_w)]
        phases.append({'name': pname, 'start': round(t, 3), 'dur': dur}); t += dur + gap
    total = round(t, 3)
    ph = {'total': total, 'phases': phases}
    json.dump(ph, open(os.path.join(tmp, 'vo', name + '_phases.json'), 'w')); json.dump(words, open(os.path.join(tmp, 'vo', name + '_words.json'), 'w'))
    # per-phase stems: synthetic voice at -20 dB RMS (one deliberately quiet copy for the negative test)
    voice = carve_bed._synth_voice(SR, 4.0)
    for p in phases:
        seg = voice[:int(p['dur'] * SR)]
        raw = os.path.join(tmp, 'seg.f32'); open(raw, 'wb').write(seg.tobytes())
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', raw, '-c:a', 'libmp3lame', '-q:a', '2',
                        os.path.join(tmp, 'vo', '%s_%s.mp3' % (name, p['name']))], check=True)
    # the assembled mono narration on the film clock
    args = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-t', str(total + 0.6), '-i', 'anullsrc=r=44100:cl=mono']
    fc, labels = '', ['[0:a]']
    for i, p in enumerate(phases):
        args += ['-i', os.path.join(tmp, 'vo', '%s_%s.mp3' % (name, p['name']))]
        fc += '[%d:a]adelay=%d:all=1[d%d];' % (i + 1, int(p['start'] * 1000), i); labels.append('[d%d]' % i)
    fc += ''.join(labels) + 'amix=inputs=%d:normalize=0[a]' % len(labels)
    vo_mp3 = os.path.join(tmp, 'vo_%s.mp3' % name)
    subprocess.run(args + ['-filter_complex', fc, '-map', '[a]', '-c:a', 'libmp3lame', '-q:a', '2', vo_mp3], check=True)
    # stems through the real carve fragment (dynamic + level match) over a pink bed at -14 dB; then a master
    frag = carve_bed.carve_fragment(vo_mp3, 'bed', 'vsc', 'bedc', mode='dynamic', threshold='auto', level_match=True,
                                    json_out=os.path.join(tmp, 'out', 'carve_%s.json' % name), verbose=False)
    T = total + TAIL

    def build(upmix, bed_db, suffix=''):
        graph = ('[0:a]%s,apad=whole_dur=%.3f,asplit=3[v][vsc][vst];[1:a]%s,atrim=0:%.3f,asetpts=N/SR/TB,volume=%.1fdB[bed];%s;'
                 '[bedc]asplit=2[b][bst];[v][b]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.7:attack=5:release=80:level=false,atrim=0:%.3f,asetpts=N/SR/TB[out]'
                 % (upmix, T, carve_bed.STEREO_FMT, T, bed_db, frag, T))
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', vo_mp3, '-f', 'lavfi', '-i', 'anoisesrc=c=pink:r=48000:d=%.1f:a=0.2:s=3' % (T + 1),
                        '-filter_complex', graph, '-map', '[out]', '-c:a', 'pcm_s24le', os.path.join(tmp, 'out', 'master_%s.wav' % name),
                        '-map', '[vst]', '-c:a', 'pcm_s24le', os.path.join(tmp, 'out', 'stem_vo_%s.wav' % name),
                        '-map', '[bst]', '-c:a', 'pcm_s24le', os.path.join(tmp, 'out', 'stem_bed_%s.wav' % name)], check=True)

    ctx = {'project': tmp, 'cfg': {'name': name, 'bed': 'bed.wav', 'carve': True}, 'qa': {}, 'vo_phases': ph, 'words': words,
           'film': os.path.join(tmp, 'out', 'master_%s.wav' % name), 'dur': T}
    ok = True
    print('-- good build (pan upmix, bed -14 dB, carve dynamic + level match)')
    build(carve_bed.VO_UPMIX, -14.0)
    good = run(ctx)
    for n, o, d in good:
        print('  %-16s %s  %s' % (n, 'PASS' if o else 'FAIL', d))
    ok &= all(o for _, o, _ in good) and [n for n, _, _ in good] == GATE_NAMES
    print('-- a second-language cut: words on the picture clock, the voice tokens in ctx["spoken"]')
    crowded = {k: [dict(w, t=round(w['t'] * 0.2, 3)) for w in v] for k, v in words.items()}      # every cue word early in its phase: not where the voice speaks
    variant = run(dict(ctx, spoken=words, words=crowded))
    same = variant == good and carve_bed.speech_spans(ph, crowded) != carve_bed.speech_spans(ph, words)
    print('  %-16s %s  the rows are measured on what the voice says, not on the picture clock' % ('spoken tokens', 'PASS' if same else 'FAIL'))
    ok &= same
    print('-- bad build (aformat upmix = -3 dB voice, bed +8 dB, one phase stem -8 dB)')
    quiet = os.path.join(tmp, 'vo', '%s_mid.mp3' % name)
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', quiet, '-af', 'volume=-8dB', '-c:a', 'libmp3lame', '-q:a', '2', quiet + '.tmp.mp3'], check=True)
    os.replace(quiet + '.tmp.mp3', quiet)
    build('aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo', 8.0)
    bad = dict((n, (o, d)) for n, o, d in run(ctx))
    for n, (o, d) in bad.items():
        print('  %-16s %s  %s' % (n, 'PASS' if o else 'FAIL', d))
    ok &= not bad['mono upmix'][0] and not bad['voices even'][0] and not bad['voice over bed'][0]

    # v5.3: the 1.2 s spread behind `voices even` has two readings, each with its own limit, and the keys of the film say
    # which one decides
    if not hasattr(voice_presets, 'speech_spread'):          # gates/ copied into a project, audio/ not: the rows below have nothing to read
        shutil.rmtree(tmp, ignore_errors=True)
        print('-- the 1.2 s spread: audio/voice_presets.py beside this gate is from before v5.3 and has no speech-only reading, so the rows that follow '
              'cannot run - copy audio/ from the plugin too')
        print('SELFTEST FAIL')
        return 1
    print('-- the 1.2 s spread, two readings: the fixed grid and speech-only windows (takes made by code, no speech service)')
    car, glimit, limit = _st_carrier(SR, 16.0), DEFAULTS['voice_spread_db'], DEFAULTS['voice_spread_speech_db']

    def readings(x, marks):                      # (fixed grid, speech-only or None, start of the quietest window), rounded as level_match() rounds
        r = voice_presets.speech_spread(x, SR, marks)
        return (round(voice_presets.grid_spread_db(x, SR), 1), None if r['spread_speech_db'] is None else round(r['spread_speech_db'], 1), r['speech_quiet_t'])

    def row(label, good, text):
        print('  %-16s %s  %s' % (label, 'PASS' if good else 'FAIL', text))
        return bool(good)

    def verdict(take, v53, **more):              # one take against the two default limits
        return spread_verdict([take], glimit, limit, v53, **more)

    tempos, leads = (0.8, 0.9, 1.0, 1.1, 1.25), (0.0, 0.17, 0.41, 0.66, 0.93, 1.12)
    even = [readings(*_st_even(car, lead, tempo)) for tempo in tempos for lead in leads]
    grid, speech = [e[0] for e in even], [e[1] if e[1] is not None else float('inf') for e in even]
    with_key = [verdict(('even',) + e, True) for e in even]
    without = [verdict(('even',) + e, False) for e in even]
    ok &= row('even voice', all(o and 'judged on speech-only windows (v5.3 film)' in d for o, d in with_key)
              and all(o and 'warn:' not in d and 'together (no v5.3 key)' in d for o, d in without)
              and max(speech) <= limit - 2 and min(grid) < glimit < max(grid),
              '0.9 s pauses, %d tempos x %d offsets of the grid: speech-only %.1f..%.1f dB, passes at every one with and without a v5.3 key; '
              'the fixed grid reads %.1f..%.1f dB on the same takes (over %g on %d of %d)'
              % (len(tempos), len(leads), min(speech), max(speech), min(grid), max(grid), glimit, sum(g > glimit for g in grid), len(grid)))

    # the speech-only limit, on both sides of it: the last phrase 11 dB under fails, 9.5 dB under passes
    leads = (0.0, 0.15, 0.48, 0.63, 0.78, 1.05)
    drop = [readings(*_st_dropped(car, lead)) for lead in leads]
    speech = [d[1] if d[1] is not None else float('-inf') for d in drop]
    with_key = [verdict(('close',) + d, True) for d in drop]
    ok &= row('dropped phrase', all(not o and 'over %g dB in close (fixed grid %.1f, speech-only %.1f dB, quietest from ' % (limit, d[0], s) in t
                                    for (o, t), d, s in zip(with_key, drop, speech)),
              'the last phrase 11 dB under, %d offsets: speech-only %.1f..%.1f dB, fails at every one on a v5.3 film (the fixed grid reads %.1f..%.1f dB)'
              % (len(leads), min(speech), max(speech), min(d[0] for d in drop), max(d[0] for d in drop)))
    mild = [readings(*_st_dropped(car, lead, drop=9.5)) for lead in leads]
    quiet = [d[1] if d[1] is not None else float('inf') for d in mild]
    ok &= row('under the limit', limit - 1 < min(quiet) and max(quiet) <= limit
              and all(o and 'widest %.1f dB in close (limit %g)' % (s, limit) in t for (o, t), s in zip((verdict(('close',) + d, True) for d in mild), quiet))
              and all(o and 'warn:' not in t for o, t in (verdict(('close',) + d, False) for d in mild)),
              'the last phrase 9.5 dB under, %d offsets: speech-only %.1f..%.1f dB, passes at every one on a v5.3 film (limit %g) and, with no key, without a warning'
              % (len(leads), min(quiet), max(quiet), limit))
    without = [verdict(('close',) + d, False) for d in drop]
    failed = [d[0] for (o, _), d in zip(without, drop) if not o]
    warned = [d[0] for (o, t), d in zip(without, drop) if o and 'warn: over on speech-only windows alone in close (fixed grid %.1f, speech-only %.1f dB' % (d[0], d[1]) in t]
    ok &= row('no v5.3 key', failed and warned and len(failed) + len(warned) == len(drop) and min(failed) > glimit >= max(warned)
              and all(('over both limits (fixed grid %g dB, speech-only %g dB) in close (' % (glimit, limit) in t) == (not o) for o, t in without),
              'the same takes: fails at the %d offsets where the fixed grid is over %g dB too (%s), warns at the other %d and names the take and both readings (fixed grid %s)'
              % (len(failed), glimit, ', '.join('%.1f' % g for g in failed), len(warned), ', '.join('%.1f' % g for g in warned)))

    # each reading against its own limit, a tenth of a dB either side. voice_spread_db is the fixed grid's limit and is
    # never used for the speech-only reading, whatever qa.json sets it to
    at = lambda g, s, v53, **more: verdict(('close', g, s, 1.0), v53, **more)
    said = at(4.0, limit, True, grid_set=True)[1]
    tight = spread_verdict([('one', 9.6, 2.1, None)], 2.0, limit, False)             # qa.json voice_spread_db 2: the fixed grid is over, the speech is not
    ok &= row('two limits', at(4.0, limit, True)[0] and not at(4.0, limit + 0.1, True)[0] and at(30.0, limit, True)[0]
              and at(glimit + 0.1, limit, False)[0] and at(glimit, limit + 0.1, False)[0] and not at(glimit + 0.1, limit + 0.1, False)[0]
              and 'over on the fixed grid alone in close (' in at(glimit + 0.1, limit, False)[1] and 'warn: over on speech-only windows alone in close (' in at(glimit, limit + 0.1, False)[1]
              and 'voice_spread_db' not in at(4.0, limit, True)[1] and tight[0] and 'over on the fixed grid alone in one (' in tight[1]
              and said.endswith('; voice_spread_db in qa.json limits the fixed grid, which is not judged on this film: the limit used is voice_spread_speech_db, %g dB' % limit),
              'a v5.3 film: speech-only %g dB passes and %g fails, whatever the fixed grid reads; no key: a take fails only over %g on the fixed grid and over %g on '
              'speech-only windows, is named when over on the fixed grid alone and warned of when over on speech-only windows alone; a voice_spread_db of 2 in qa.json '
              'does not fail a take whose speech reads 2.1 dB' % (limit, limit + 0.1, glimit, limit))

    # a quiet phrase with less speech than a window needs (0.72 s), before a pause. A window that counts holds it and some
    # of the louder words beside it; how much must not depend on where the window's steps fall, so the take reads the same
    # wherever it starts. One take, started at ten places 0.0111 s apart (silence put before it)
    falling = [(_ST_DUR[i], 0.5 * _ST_LEV[i] - 3.0 * i / 7.0) for i in range(8)]      # a sentence that falls 3 dB toward its end
    hushed = [(0.30, -17.0), (0.38, -18.0)]                                           # its last 0.68 s, 17 dB and more under its start
    takes = [_st_later(*_st_take(car, [falling + hushed, _st_sentence(8, 3)], lead=0.03, pause=0.45), s=0.0111 * i) for i in range(10)]
    fine = [voice_presets.speech_spread(x, SR, m)['spread_speech_db'] for x, m in takes]
    tenth = [voice_presets.speech_spread(x, SR, m, step_s=0.1)['spread_speech_db'] for x, m in takes]
    ok &= row('short phrase', max(fine) - min(fine) <= 0.2 and min(fine) > limit + 0.5 and max(tenth) - min(tenth) >= 0.5 and min(tenth) <= limit < max(tenth)
              and all(not verdict(('close', 0.0, round(f, 1), None), True)[0] for f in fine),
              '0.68 s of quiet words before a 0.45 s pause, 10 starts 0.0111 s apart: speech-only %.1f..%.1f dB, fails at every one on a v5.3 film; '
              'windows a tenth of a second apart would read %.1f..%.1f dB on the same takes, on both sides of %g'
              % (min(fine), max(fine), min(tenth), max(tenth), limit))

    x, m = _st_take(car, [_st_sentence(4, 0)], lead=0.05, tail=0.05)
    short = readings(x, m)
    o_key, t_key = verdict(('ask',) + short, True)
    o_old, t_old = verdict(('ask', 12.0, None, None), False)                          # nor can the fixed grid fail it alone
    ok &= row('short take', short[1] is None and o_key and o_old and all('not judged on spread (under 0.2 s of speech-only windows): ask' in t for t in (t_key, t_old)),
              '%.2f s: its speech-only windows cover %.2f s, under 0.2 s, so it is not judged on spread, on any film'
              % (x.size / SR, max(0, voice_presets.speech_spread(x, SR, m)['speech_windows'] - 1) * voice_presets.SPREAD_STEP_S))

    # word marks are used when one of them carries a length. Marks as 5.2 wrote them, none with a length, are not: the
    # take is read from its level, as a take with no marks is
    x, m = _st_even(car, 0.41, 1.0)
    nolen = [{'t': w['t'], 'w': w['w']} for w in m]
    bare = voice_presets.speech_spread(x, SR, nolen)
    level = voice_presets.speech_spread(x, SR, None)
    mixed = voice_presets.speech_spread(x, SR, nolen[:-1] + m[-1:])
    spans = [(round(a, 3), round(b, 3)) for a, b in voice_presets.word_spans([{'t': 0.0}, {'t': 0.2}, {'t': 1.0}, {'t': float('nan')}, {'t': 2.0, 'd': 0.5}], 2.2)]
    ok &= row('word marks', spans == [(0.0, 0.17), (0.2, 0.55), (1.0, 1.35), (2.0, 2.2)] and bare['speech_basis'] == 'level' == level['speech_basis']
              and mixed['speech_basis'] == 'word marks' and bare['spread_speech_db'] is not None and bare['spread_speech_db'] == level['spread_speech_db']
              and all(r['spread_speech_db'] is not None and r['spread_speech_db'] <= limit - 2 for r in (bare, level, mixed)),
              'marks none of which carries a length are not used: the even take is read from its level, %s dB, the same as with no marks at all; with one length among '
              'them the marks are used (%s dB), and a mark with no length then ends 0.03 s before the next word, after 0.35 s at most'
              % tuple('%.1f' % r['spread_speech_db'] if r['spread_speech_db'] is not None else 'no' for r in (bare, mixed)))

    # marks with no length on a slow voice. 0.35 s a word at most would fill less of every window than a window needs,
    # so the quiet phrase would not be read at all; the level reads it, and reads the same wherever the take starts
    x, m = _st_slow(car, 0.63)
    nolen = [{'t': w['t'], 'w': w['w']} for w in m]
    held = np.zeros(x.size, dtype=np.int64)
    for a, b in voice_presets.word_spans(nolen, x.size / SR):
        held[int(round(a * SR)):int(round(b * SR))] = 1
    held, n12 = np.concatenate(([0], np.cumsum(held))), int(round(SR * voice_presets.SPREAD_WINDOW_S))
    most = float((held[n12:] - held[:-n12]).max()) / n12
    later = [_st_later(x, nolen, s) for s in (0.0, 0.0073, 0.0171, 0.0262, 0.0355, 0.0449, 0.0547, 0.0638, 0.0731, 0.0829, 0.0917, 0.1)]
    speech = [voice_presets.speech_spread(a, SR, b)['spread_speech_db'] for a, b in later]
    speech = [v if v is not None else float('-inf') for v in speech]
    slow = [('close', round(voice_presets.grid_spread_db(a, SR), 1), round(v, 1), None) for (a, _), v in zip(later, speech)]
    ok &= row('marks, no length', most < voice_presets.SPREAD_FILL and voice_presets.speech_spread(x, SR, nolen)['speech_basis'] == 'level'
              and min(speech) > limit + 0.5 and max(speech) - min(speech) <= 0.05 and min(s[1] for s in slow) > glimit
              and all(not verdict(s, True)[0] and not verdict(s, False)[0] for s in slow),
              'a slow voice (words of 0.62 to 0.8 s), the last phrase 12 dB under, marks with no length: read from the level, %.2f..%.2f dB at %d starts within 0.1 s; '
              'it fails at every one on a v5.3 film and, the fixed grid being over %g dB too (%.1f..%.1f), on a film with no key. 0.35 s a word would fill %.0f %% '
              'of a window at most, under the %.0f %% a window needs'
              % (min(speech), max(speech), len(slow), glimit, min(s[1] for s in slow), max(s[1] for s in slow), most * 100, voice_presets.SPREAD_FILL * 100))

    print('-- voices even through run(): three per-phase stems, the third with its last phrase 11 dB under')
    proj2 = os.path.join(tmp, 'spread')
    os.makedirs(os.path.join(proj2, 'vo'))

    def put(pname, samples):                     # `close` is lifted 0.6 dB, so the level half of the row stays well inside its 1.5 LU
        raw2 = os.path.join(proj2, 'seg.f32'); open(raw2, 'wb').write((samples * (1.07 if pname == 'close' else 1.0)).astype(np.float32).tobytes())
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'f32le', '-ar', str(SR), '-ac', '1', '-i', raw2, '-c:a', 'libmp3lame', '-q:a', '2',
                        os.path.join(proj2, 'vo', '%s_%s.mp3' % (name, pname))], check=True)

    ph2, w2, t = {'phases': []}, {}, 0.5
    for pname, (x, m) in (('one', _st_even(car, 0.0, 1.0)), ('two', _st_even(car, 0.17, 0.9)), ('close', _st_dropped(car, 0.63))):
        put(pname, x)
        w2[pname] = m
        ph2['phases'].append({'name': pname, 'start': round(t, 3), 'dur': round(x.size / SR, 3)})
        t += x.size / SR + 0.6
    ph2['total'] = round(t, 3)
    ctx2 = {'project': proj2, 'cfg': {'name': name}, 'qa': {}, 'vo_phases': ph2, 'words': w2, 'dur': t + TAIL}
    even_row = lambda c: dict((n, (o, d)) for n, o, d in run(c))['voices even']
    for label, c in (('product_camera', dict(ctx2, cfg={'name': name, 'product_camera': 'locked'})), ('narration block', dict(ctx2, qa={'narration': {'mode': 'draft'}}))):
        o, d = even_row(c)
        ok &= row(label, not o and 'judged on speech-only windows (v5.3 film): over 12 dB in close (fixed grid ' in d and 'OFF by' not in d and 'voice_spread_db' not in d,
                  'FAIL as it must: ' + d)
    o, d = even_row(ctx2)
    ok &= row('no v5.3 key', o and 'no take is over both limits (fixed grid 8 dB, speech-only 12 dB)' in d and 'warn: over on speech-only windows alone in close (fixed grid ' in d, d)
    o, d = even_row(dict(ctx2, words=None, cfg={'name': name, 'product_camera': 'locked'}))
    ok &= row('no word marks', not o and 'over 12 dB in close (' in d, 'FAIL as it must, read from the level alone: ' + d)
    # the word marks of a take reach the reading through run(): the same take with no mark on its quiet last phrase (a sound
    # that is not a word, as a breath is) passes, where the level alone (the row above) takes that phrase for speech
    o, d = even_row(dict(ctx2, words=dict(w2, close=w2['close'][:-5]), cfg={'name': name, 'product_camera': 'locked'}))
    ok &= row('marks decide', o and 'judged on speech-only windows (v5.3 film): widest ' in d and 'over ' not in d,
              'the same take with no mark on its last phrase passes, so the marks of the take are what run() reads: ' + d)
    # qa.json: voice_spread_speech_db is the limit of the speech-only reading, on both sides of the take's 13.1 dB; a
    # voice_spread_db beside it does not decide on a v5.3 film, and the detail says so
    o, d = even_row(dict(ctx2, qa={'narration': {'mode': 'draft'}, 'voice_spread_speech_db': 14, 'voice_spread_db': 3}))
    ok &= row('qa.json: 14 dB', o and 'judged on speech-only windows (v5.3 film): widest ' in d and ' dB in close (limit 14); voice_spread_db in qa.json limits the '
              'fixed grid, which is not judged on this film: the limit used is voice_spread_speech_db, 14 dB' in d, d)
    o, d = even_row(dict(ctx2, qa={'narration': {'mode': 'draft'}, 'voice_spread_speech_db': 12.5}))
    ok &= row('qa.json: 12.5 dB', not o and 'judged on speech-only windows (v5.3 film): over 12.5 dB in close (fixed grid ' in d and 'voice_spread_db' not in d,
              'FAIL as it must: ' + d)
    x, m = _st_dropped(car, 0.06)
    put('close', x)
    o, d = even_row(dict(ctx2, words=dict(w2, close=m)))
    ok &= row('both over', not o and 'over both limits (fixed grid 8 dB, speech-only 12 dB) in close (fixed grid ' in d and 'warn:' not in d, 'FAIL as it must: ' + d)
    # no v5.3 key and a voice_spread_db in qa.json: it moves the fixed grid's limit, as on 5.2, and never the speech-only one
    o, d = even_row(dict(ctx2, words=dict(w2, close=m), qa={'voice_spread_db': 20}))
    ok &= row('grid limit 20', o and 'no take is over both limits (fixed grid 20 dB, speech-only 12 dB)' in d and 'over on the fixed grid alone' not in d
              and 'warn: over on speech-only windows alone in close (fixed grid ' in d, 'the same takes pass, as on 5.2 with that limit, and the speech-only limit stays 12 dB: ' + d)
    o, d = even_row(dict(ctx2, words=dict(w2, close=m), qa={'voice_spread_db': 2}))
    ok &= row('grid limit 2', not o and 'over both limits (fixed grid 2 dB, speech-only 12 dB) in close (fixed grid ' in d and 'over on the fixed grid alone in one (fixed grid ' in d,
              'FAIL as it must, in close alone; the even takes, whose speech-only reading is over 2 dB, are named and pass: ' + d)
    # gates/ copied into a project whose audio/voice_presets.py is from before v5.3: no speech-only reading, and no crash
    new, keys_52 = voice_presets, ('path', 'dur', 'method', 'measured', 'gain_db', 'spread_db')
    globals()['voice_presets'] = type('voice_presets_52', (), {'measure_lufs': staticmethod(new.measure_lufs), 'preset_chain': staticmethod(new.preset_chain),
                                                              'level_match': staticmethod(lambda paths: [{k: r[k] for k in keys_52} for r in new.level_match(paths)])})
    try:
        o, d = even_row(dict(ctx2, cfg={'name': name, 'product_camera': 'locked'}))
    finally:
        globals()['voice_presets'] = new
    ok &= row('older audio/', not o and "1.2 s spread > 8 dB: [('one', " in d and 'speech-only' not in d and 'warn: audio/voice_presets.py in this project is from before v5.3' in d,
              'FAIL as on 5.2, on the fixed grid alone: ' + d)
    shutil.rmtree(tmp, ignore_errors=True)
    print('SELFTEST %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(_selftest() if '--selftest' in sys.argv else 0)
