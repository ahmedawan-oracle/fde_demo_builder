# -*- coding: utf-8 -*-
"""lang_clock.py - a second-language cut on the same edit: every word cue of the source narration, re-timed onto
the target-language narration.  (v5.3)

    python tools/lang_clock.py --lang ja                    make the clock of film.json variants[lang = ja]
    python tools/lang_clock.py --lang ja --scene            and the variant's scene file, scenes/<scene>_ja.html
    python tools/lang_clock.py --lang ja --check            report only, write nothing
    python tools/lang_clock.py --lang ja --list [PHASE]     the source words and the target tokens, with their times
    python tools/lang_clock.py --lang ja --template         add an anchors row for every cue word the picture uses
    python tools/lang_clock.py --lang ja --captions scenes/captions_ja.json    write the phase texts for the caption lane
    python tools/lang_clock.py --selftest
    options: --project DIR  --anchors FILE  --source NAME  --target NAME  --json

WHAT IT DOES. The picture (scenes/shots.js, the scene, seams.json) is keyed to words of the source narration:
wt('risk', 'nine'), cue: ['risk', 'hospital']. The target-language script keeps the source script's phase names and
is voiced as the scene <name>_<lang>, so it has its own clock: vo/<name>_<lang>_phases.json and _words.json. This
tool writes a third thing, the picture's clock for that language: the SOURCE words, in their order, with times on
the TARGET narration. A scene that loads it needs no new cue: every wt() and every highlight resolves as before
and lands where the target voice says the same thing.

HOW A WORD IS PLACED. Inside its phase, by a piecewise-linear map from source seconds to target seconds:
    no anchor      the word keeps its relative position:  t' = t * target duration / source duration
    anchors        a source cue word pinned to the moment the target voice starts the text that says the same thing
                   (a figure, a name, an item). Between two anchors, and from the phase edges to the nearest anchor,
                   the map is linear.
Languages order a sentence differently, so a figure the picture marks needs an anchor; a proportional guess can
land a second early or late. Write the target line so its figures and items come in the source order.

ANCHORS (anchors.json, one section per language; or anchors_<lang>.json or --anchors FILE holding one section):
    {"ja": {"risk": [["Forty-two", 1, "四十二台", 1], ["nine", 1, "九台", 1]],
            "plan": [["approves", "承認"]]}}
A row is [source word, n, target text, n], or [source word, target text] for the first occurrence of both.
  source word   one token of the source phase, compared the way wt() compares (letters and digits, any script)
  target text   compared with the phase's spoken tokens, letters and digits only: whole tokens, one or several in a
                row ("八件" is the token 八件, not the end of 二十八件). n counts those. --list shows the tokens.
                Only when the text is nowhere a whole token, and the script is written without spaces (Japanese,
                Chinese, Thai), is it looked for inside tokens; the moment is then taken inside the token by its
                share of the characters, and the report says so.
A row with an empty target text is not filled in yet and is skipped. --template writes such rows for every cue word
the picture uses (it runs check_cues.js, so it needs node).

WHAT IT REPORTS (each is a finding, exit 1; the files are still written from the anchors that hold):
  missing         the source word, or the target text, is not spoken that often in the phase
  out of order    the target says two pinned things in the other order. The largest set of anchors that keeps the
                  order is used and the rest are dropped by name. A cue cannot be kept ahead of another cue and
                  behind it at once: rewrite the target line, or remove one anchor.
  duplicate       one source word pinned twice
  unknown phase, bad row
Phases that differ between the two narrations (a name missing on either side, another order) stop the tool: nothing
is written, because a cue on a missing phase has no time at all.
It also notes, without failing: the cue words of the picture that no anchor pins (read by check_cues.js), rows that
are not filled in, anchors that fall inside a token, seam or reveal rows whose time is typed in seconds, which stay
where the source film had them while everything keyed to a word moves with the clock, and a variant scene made
earlier that the scene has since left behind.
Before the target narration is voiced the tool can only compare the two scripts: it says whether the target script
keeps the source phase names, then stops with exit 2, because there is no clock to make yet.

FILES. Reads film.json (name, variants: [{lang, script, output}] plus the optional keys name and anchors),
vo/<name>_phases.json, vo/<name>_words.json, vo/<name>_<lang>_phases.json, vo/<name>_<lang>_words.json and the
anchors. Writes vo/<name>_<lang>_cues.json ({phase: [{t, w}]}, the source words on the target clock),
scenes/timing_<name>_<lang>.js (window.PHASES / window.WORDS) and its node twin scenes/timing_<name>_<lang>_data.js.
The generator writes that timing file too when it voices <name>_<lang>, with the target tokens; this tool replaces
it, and gates/variant_gate.py fails when the two have been run in the wrong order. vo/<name>_<lang>_words.json is
left alone: it is what the voice really says, and the sound tools and same-language captions read it.
--scene (and variant_scene() for the build) also writes the variant's scene, scenes/<scene>_<lang>.html: the source
scene with one thing changed, the timing file it loads, so the scene must load scenes/timing_<name>.js in exactly one
script tag. It is a generated file; make it again when the scene changes (scene_on_disk() tells when it is behind).

Exit codes: 0 ok, 1 findings, 2 usage (no --lang, a narration file that is missing, a file that cannot be read).
Stdlib only; no network; --template and the cue listing run node check_cues.js when node is on the path.
Reference: references/second-language.md.
"""
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))

# scripts written without spaces between words: kana, Han, half-width kana, Thai and Lao, Khmer, Myanmar
UNSPACED = ((0x3040, 0x30FF), (0x31F0, 0x31FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xF900, 0xFAFF), (0xFF66, 0xFF9F),
            (0x20000, 0x3134F), (0x0E00, 0x0EFF), (0x1780, 0x17FF), (0x1000, 0x109F))
TOKEN_DUR_CAP = 0.6          # a token with no duration is taken to last until the next token, this long at most
LAST_TOKEN_DUR = 0.3         # and the last token of a phase this long
TOL = 0.0015                 # two clocks are the same when no time differs by more than this (files hold 3 decimals)


# ---------------------------------------------------------------------------------------------- words
def _keep(text):
    return ''.join(c for c in text if unicodedata.category(c)[0] in 'LMN')


def norm_word(s):
    """The comparison form of a word: the Python twin of norm() in lib/timeline.js. Letters, their combining marks
    and digits of any script; full-width and half-width forms folded; lower case. Symbols are dropped first, so a
    trademark sign never turns into letters."""
    return _keep(unicodedata.normalize('NFKC', _keep(str(s))).lower())


def find_word(words, word, n=1):
    """The index of the n-th token that is `word`, or -1: the twin of TX.find() in lib/timeline.js."""
    want, raw, k = norm_word(word), str(word).strip(), 0
    for i, x in enumerate(words or []):
        w = x.get('w', '') if isinstance(x, dict) else ''
        hit = (norm_word(w) == want) if want else (raw != '' and str(w).strip() == raw)
        if hit:
            k += 1
            if k == (n or 1):
                return i
    return -1


def is_unspaced(text):
    """True when most letters of the text belong to a script written without spaces between words."""
    inside = total = 0
    for c in str(text):
        if unicodedata.category(c)[0] != 'L':
            continue
        total += 1
        o = ord(c)
        if any(a <= o <= b for a, b in UNSPACED):
            inside += 1
    return total > 0 and inside * 2 >= total


def _token_dur(tokens, k):
    d = tokens[k].get('d')
    if isinstance(d, (int, float)) and not isinstance(d, bool) and d > 0:
        return float(d)
    if k + 1 < len(tokens):
        return max(0.02, min(float(tokens[k + 1]['t']) - float(tokens[k]['t']), TOKEN_DUR_CAP))
    return LAST_TOKEN_DUR


def target_hits(tokens, text):
    """Every moment the target voice starts saying `text` in a phase: [{'t', 'k', 'inside', 'token'}], in order.
    t is seconds from the phase start, k the token the text starts in. The text is looked for as whole tokens (one
    or several in a row). Only when it is nowhere a whole token, and the script is written without spaces, is it
    looked for inside tokens; inside is then True and the moment is taken by the share of the token's characters."""
    want = norm_word(text)
    if not want or not tokens:
        return []
    spans, parts = [], []                                       # per normalised character: (token, index in token, token length)
    for k, tok in enumerate(tokens):
        u = norm_word(tok.get('w', ''))
        parts.append(u)
        spans.extend((k, j, len(u)) for j in range(len(u)))
    spoken = ''.join(parts)

    def scan(any_place):
        hits, pos = [], 0
        while True:
            i = spoken.find(want, pos)
            if i < 0:
                return hits
            k, j, m = spans[i]
            ke, je, me = spans[i + len(want) - 1]
            whole = j == 0 and je == me - 1
            if whole or any_place:
                t = float(tokens[k]['t']) + (_token_dur(tokens, k) * j / m if j else 0.0)
                hits.append({'t': round(t, 4), 'k': k, 'inside': not whole, 'token': tokens[k].get('w', '')})
                pos = i + len(want)
            else:
                pos = i + 1
    hits = scan(False)                                          # whole tokens first: "八件" is the token, not the end of "二十八件"
    return hits if hits or not is_unspaced(spoken) else scan(True)


# ---------------------------------------------------------------------------------------------- inputs
def _read_json(path):
    with open(path, encoding='utf-8-sig') as fh:                # a byte-order mark from an editor is not an error
        return json.load(fh)


def _check_words(doc, what):
    """A words file is {phase: [{'t': seconds, 'w': token}, ...]}; anything else raises ValueError."""
    if not isinstance(doc, dict):
        raise ValueError('%s is not {phase: [words]}' % what)
    for name, ws in doc.items():
        if not isinstance(ws, list) or not all(isinstance(w, dict) and isinstance(w.get('t'), (int, float)) and not isinstance(w.get('t'), bool) and 'w' in w for w in ws):
            raise ValueError('%s: the words of phase %s are not [{"t": seconds, "w": token}]' % (what, name))


def film_config(project):
    """film.json as a dict ({} when there is none). Raises ValueError when the file is there and cannot be read."""
    p = os.path.join(project, 'film.json')
    if not os.path.exists(p):
        return {}
    try:
        doc = _read_json(p)
    except (OSError, ValueError) as e:
        raise ValueError('film.json cannot be read: %s' % e)
    if not isinstance(doc, dict):
        raise ValueError('film.json is not a JSON object')
    return doc


def variants(cfg):
    """The variant entries of film.json that name a language: [{'lang', ...}]. A "variants" that is not a list gives none."""
    raw = cfg.get('variants') if isinstance(cfg, dict) else None
    out = []
    for v in raw if isinstance(raw, list) else []:
        if isinstance(v, dict) and isinstance(v.get('lang'), str) and v['lang'].strip():
            out.append(v)
    return out


def _rel(path, project):
    """The path as the project would write it (forward slashes); left whole when it is on another drive."""
    try:
        return os.path.relpath(path, project).replace('\\', '/')
    except ValueError:
        return str(path).replace('\\', '/')


def resolve(project, lang, cfg=None, source=None, target=None, anchors=None):
    """Names and paths of one variant → {'lang', 'source', 'target', 'entry', 'anchors' (path or None), 'paths'}."""
    cfg = film_config(project) if cfg is None else cfg
    entry = next((v for v in variants(cfg) if v['lang'] == lang), {})
    src = source or cfg.get('name') or 'film'
    tgt = target or entry.get('name') or '%s_%s' % (src, lang)
    if anchors:
        a = anchors if os.path.isabs(anchors) else os.path.join(project, anchors)
    elif entry.get('anchors'):
        a = os.path.join(project, str(entry['anchors']))
    else:
        a = next((p for p in (os.path.join(project, 'anchors_%s.json' % lang), os.path.join(project, 'anchors.json')) if os.path.exists(p)), None)
    vo, sc = os.path.join(project, 'vo'), os.path.join(project, 'scenes')
    paths = {'source_phases': os.path.join(vo, src + '_phases.json'), 'source_words': os.path.join(vo, src + '_words.json'),
             'target_phases': os.path.join(vo, tgt + '_phases.json'), 'target_words': os.path.join(vo, tgt + '_words.json'),
             'cues': os.path.join(vo, tgt + '_cues.json'), 'timing': os.path.join(sc, 'timing_%s.js' % tgt),
             'timing_data': os.path.join(sc, 'timing_%s_data.js' % tgt)}
    return {'lang': lang, 'source': src, 'target': tgt, 'entry': entry, 'anchors': a, 'paths': paths, 'explicit_anchors': bool(anchors or entry.get('anchors'))}


def read_anchors(path, lang):
    """→ ({phase: [raw rows]}, findings). A file with a section per language, or one section on its own."""
    if not path:
        return {}, []
    if not os.path.exists(path):
        return {}, ['anchors file %s is missing' % os.path.basename(path)]
    try:
        doc = _read_json(path)
    except (OSError, ValueError) as e:
        return {}, ['anchors file %s cannot be read: %s' % (os.path.basename(path), e)]
    if not isinstance(doc, dict):
        return {}, ['anchors file %s is not a JSON object' % os.path.basename(path)]
    body = {k: v for k, v in doc.items() if not str(k).startswith('_')}
    if isinstance(body.get(lang), dict):
        section = body[lang]
    elif body and all(isinstance(v, list) for v in body.values()):
        section = body
    elif not body or all(isinstance(v, dict) for v in body.values()):
        return {}, []                                           # sections for other languages only: this one has no anchors yet
    else:
        return {}, ['anchors file %s: expected {"%s": {phase: [rows]}} or {phase: [rows]}' % (os.path.basename(path), lang)]
    out, findings = {}, []
    for phase, rows in section.items():
        if str(phase).startswith('_'):
            continue
        if not isinstance(rows, list):
            findings.append('anchors %s: the rows of a phase are a list' % phase)
            continue
        out[str(phase)] = rows
    return out, findings


def _row(raw):
    """[source, n, target, n] or [source, target] → (source, n, target, m) or None."""
    if isinstance(raw, (list, tuple)):
        if len(raw) == 2 and all(isinstance(x, str) for x in raw):
            return raw[0], 1, raw[1], 1
        if len(raw) == 4 and isinstance(raw[0], str) and isinstance(raw[2], str) and all(
                isinstance(x, int) and not isinstance(x, bool) and x >= 1 for x in (raw[1], raw[3])):
            return raw[0], raw[1], raw[2], raw[3]
    return None


# ---------------------------------------------------------------------------------------------- the map
def _keep_in_order(cands):
    """The longest run of anchors whose target times do not go backwards (source times already ascending)."""
    n = len(cands)
    if n < 2:
        return list(range(n))
    best, prev = [1] * n, [-1] * n
    for i in range(n):
        for j in range(i):
            if cands[j]['tgt_t'] <= cands[i]['tgt_t'] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    end = max(range(n), key=lambda i: (best[i], -i))
    keep = []
    while end >= 0:
        keep.append(end)
        end = prev[end]
    return keep[::-1]


def remap_phase(name, sp, tp, sw, tw, raw_rows):
    """One phase → (cue words on the target clock, rows, findings).
    sp / tp: the phase records {name, start, dur}; sw / tw: its source words and target tokens."""
    ds, dt = float(sp['dur']), float(tp['dur'])
    rows, findings, cands, seen = [], [], [], {}
    for raw in raw_rows or []:
        r = _row(raw)
        if r is None:
            rows.append({'phase': name, 'status': 'bad row', 'raw': raw})
            findings.append('%s: anchor row %s is not [source word, n, target text, n] or [source word, target text]' % (name, json.dumps(raw, ensure_ascii=False)))
            continue
        src, n, tgt, m = r
        row = {'phase': name, 'src': src, 'n': n, 'tgt': tgt, 'm': m}
        rows.append(row)
        if not tgt.strip():
            row['status'] = 'not filled'
            continue
        label = "%s: '%s'%s -> '%s'%s" % (name, src, ' #%d' % n if n > 1 else '', tgt, ' #%d' % m if m > 1 else '')
        i = find_word(sw, src, n)
        if i < 0:
            row['status'] = 'missing'
            said = 0
            while find_word(sw, src, said + 1) >= 0:
                said += 1
            findings.append("%s is missing: the source says '%s' %d time%s in this phase" % (label, src, said, '' if said == 1 else 's'))
            continue
        hits = target_hits(tw, tgt)
        if len(hits) < m:
            row['status'] = 'missing'
            findings.append("%s is missing: the target says '%s' %d time%s in this phase%s" % (
                label, tgt, len(hits), '' if len(hits) == 1 else 's',
                '' if is_unspaced(''.join(str(x.get('w', '')) for x in tw)) or not tw else ' (in a script written with spaces the text must be whole tokens)'))
            continue
        hit = hits[m - 1]
        row.update(src_i=i, src_t=round(float(sw[i]['t']), 4), tgt_t=hit['t'], inside=hit['inside'], token=hit['token'], label=label)
        if i in seen:
            row['status'] = 'duplicate'
            if abs(seen[i]['tgt_t'] - hit['t']) > TOL:
                findings.append("%s is a duplicate: '%s' is already pinned to '%s'" % (label, src, seen[i]['tgt']))
            continue
        seen[i] = row
        cands.append(row)
    cands.sort(key=lambda r: r['src_t'])
    kept = set(_keep_in_order(cands))
    for k, row in enumerate(cands):
        if k in kept:
            row['status'] = 'ok'
            continue
        row['status'] = 'out of order'
        other = next((cands[j] for j in sorted(kept) if (cands[j]['src_t'] < row['src_t']) != (cands[j]['tgt_t'] <= row['tgt_t'])), None)
        findings.append("%s is out of order and was dropped: the source says it %s '%s', the target says '%s' %s '%s'" % (
            row['label'], 'after' if other and other['src_t'] < row['src_t'] else 'before', other['src'] if other else '?',
            row['tgt'], 'before' if other and other['src_t'] < row['src_t'] else 'after', other['tgt'] if other else '?'))
    knots = [(r['src_t'], r['tgt_t']) for r in cands if r['status'] == 'ok']
    if not knots or knots[0][0] > 1e-6:
        knots.insert(0, (0.0, 0.0))
    if knots[-1][0] < ds - 1e-6:
        knots.append((ds, max(dt, knots[-1][1])))

    def remap(t):
        if t <= knots[0][0]:
            return knots[0][1]
        for (a0, b0), (a1, b1) in zip(knots, knots[1:]):
            if t <= a1:
                return b0 + (t - a0) * (b1 - b0) / max(1e-9, a1 - a0)
        return knots[-1][1]

    out, last = [], 0.0
    for w in sw or []:
        t = float(w['t'])
        rec = dict(w)
        rec['t'] = round(min(max(remap(t), last), max(dt, last)), 3)
        last = rec['t']
        d = w.get('d')
        if isinstance(d, (int, float)) and not isinstance(d, bool):
            rec['d'] = round(max(0.02, remap(min(t + float(d), ds)) - remap(t)), 3)
        out.append(rec)
    return out, rows, findings


def make(project, lang, source=None, target=None, anchors=None, cfg=None):
    """The clock of one variant, computed from what is on disk; nothing is written.
    → {'lang', 'source', 'target', 'paths', 'anchors_file', 'phases', 'cues', 'rows', 'findings', 'notes', 'stats', 'fatal'}
    Raises FileNotFoundError when a narration file is missing and ValueError when one cannot be read."""
    R = resolve(project, lang, cfg=cfg, source=source, target=target, anchors=anchors)
    P = R['paths']
    for key, what in (('source_phases', 'the source narration'), ('source_words', 'the source narration'),
                      ('target_phases', 'the %s narration' % lang), ('target_words', 'the %s narration' % lang)):
        if not os.path.exists(P[key]):
            raise FileNotFoundError('%s is missing (%s): voice the %s first' % (
                _rel(P[key], project), what, 'scene %s' % (R['source'] if key.startswith('source') else R['target'])))
    try:
        SP, SW, TP, TW = (_read_json(P[k]) for k in ('source_phases', 'source_words', 'target_phases', 'target_words'))
        sps, tps = list(SP['phases']), list(TP['phases'])
        s_total, t_total = float(SP['total']), float(TP['total'])
        for p in sps + tps:
            p['name'], float(p['start']), float(p['dur'])
        _check_words(SW, os.path.basename(P['source_words']))
        _check_words(TW, os.path.basename(P['target_words']))
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise ValueError('a narration timing file cannot be read: %s' % e)
    res = {'lang': lang, 'source': R['source'], 'target': R['target'], 'paths': P, 'fatal': False, 'cues': {}, 'rows': [], 'findings': [], 'notes': [],
           'anchors_file': _rel(R['anchors'], project) if R['anchors'] else None,
           'phases': {'total': round(t_total, 3), 'phases': [{'name': p['name'], 'start': p['start'], 'dur': p['dur']} for p in tps]}}
    sn, tn = [p['name'] for p in sps], [p['name'] for p in tps]
    missing, extra = [n for n in sn if n not in tn], [n for n in tn if n not in sn]
    if missing:
        res['findings'].append('the %s narration has no phase %s: the target script keeps every phase name of the source script' % (lang, ', '.join(missing)))
    if extra:
        res['findings'].append('the %s narration has phases the source does not: %s' % (lang, ', '.join(extra)))
    if not missing and not extra and sn != tn:
        res['findings'].append('the phases come in another order in the %s narration (%s; the source has %s)' % (lang, ' '.join(tn), ' '.join(sn)))
    bad = [p['name'] for p in sps + tps if float(p['dur']) <= 0]
    if bad:
        res['findings'].append('phase %s has no duration' % ', '.join(sorted(set(bad))))
    if res['findings']:
        res['fatal'] = True
        res['stats'] = {'source_total': round(s_total, 3), 'target_total': round(t_total, 3)}
        return res
    raw, af = read_anchors(R['anchors'], lang)
    if R['explicit_anchors'] or not (af and 'is missing' in af[0]):
        res['findings'] += af
    tp_by = {p['name']: p for p in tps}
    stretch, loose = {}, []
    for p in sps:
        name = p['name']
        sw, tw = SW.get(name) or [], TW.get(name) or []
        cues, rows, findings = remap_phase(name, p, tp_by[name], sw, tw, raw.get(name))
        res['cues'][name] = cues
        res['rows'] += rows
        res['findings'] += findings
        stretch[name] = round(float(tp_by[name]['dur']) / float(p['dur']), 3)
        if sw and not any(r.get('status') == 'ok' for r in rows):
            loose.append(name)
    for name in raw:
        if name not in tp_by:
            res['findings'].append('anchors name a phase the narration does not have: %s' % name)
            res['rows'].append({'phase': name, 'status': 'unknown phase'})
    ok = [r for r in res['rows'] if r.get('status') == 'ok']
    blank = [r for r in res['rows'] if r.get('status') == 'not filled']
    if blank:
        res['notes'].append('%d anchor row%s not filled in yet (an empty target text) and skipped' % (len(blank), ' is' if len(blank) == 1 else 's are'))
    inside = [r for r in ok if r.get('inside')]
    if inside:
        res['notes'].append('%d anchor%s inside a token: %s' % (len(inside), ' starts or ends' if len(inside) == 1 else 's start or end',
                                                               ', '.join("%s '%s' in '%s'" % (r['phase'], r['tgt'], r['token']) for r in inside[:6])))
    res['stats'] = {'source_total': round(s_total, 3), 'target_total': round(t_total, 3), 'ratio': round(t_total / s_total, 3) if s_total > 0 else None,
                    'phases': len(sps), 'words': sum(len(v) for v in res['cues'].values()), 'anchors': len([r for r in res['rows'] if r.get('status') != 'not filled']),
                    'pinned': len(ok), 'proportional': loose, 'stretch': stretch}
    return res


# ---------------------------------------------------------------------------------------------- files
def _put(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)
    os.replace(tmp, path)


def render_files(res):
    """{path: text} of the three files, exactly as write() puts them (the timing files in the generator's own shape)."""
    P = res['paths']
    return {P['cues']: json.dumps(res['cues'], indent=1, ensure_ascii=False) + '\n',
            P['timing']: 'window.PHASES=%s;\nwindow.WORDS=%s;\n' % (json.dumps(res['phases']), json.dumps(res['cues'])),
            P['timing_data']: 'module.exports=' + json.dumps({'PHASES': res['phases'], 'WORDS': res['cues']}) + ';\n'}


def write(res):
    """Write the cues and the two timing files; → the paths written. Refuses a clock whose phases do not match."""
    if res.get('fatal'):
        raise ValueError('the phases of the two narrations differ: nothing to write')
    files = render_files(res)
    for path, text in files.items():
        _put(path, text)
    return list(files)


def variant_scene(project, lang, cfg=None, write_file=True):
    """The variant's scene: the source scene with one thing changed, the timing file it loads
    (timing_<name>.js -> timing_<name>_<lang>.js). Written beside the source scene as <scene>_<lang>.html, so every
    tool that reads or renders a scene file works on it unchanged. → its path as film.json would give it
    ('scenes/film_ja.html', with the source scene's query if it has one).
    Raises ValueError when the scene does not load timing_<name>.js in exactly one script tag."""
    cfg = film_config(project) if cfg is None else cfg
    rel, query, dest_rel = _scene_paths(lang, cfg)
    text = _variant_scene_text(project, lang, cfg, rel)
    if write_file:
        dest = os.path.join(project, dest_rel)
        tmp = dest + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='') as fh:
            fh.write(text)
        os.replace(tmp, dest)
    return dest_rel.replace('\\', '/') + ('?' + query if query else '')


def _scene_paths(lang, cfg):
    """→ (the source scene, its query, the variant's scene), all as film.json writes them, the query apart."""
    rel, _, query = str(cfg.get('scene') or 'scenes/film.html').partition('?')
    stem, ext = os.path.splitext(rel)
    return rel, query, '%s_%s%s' % (stem, lang, ext)


def _variant_scene_text(project, lang, cfg, rel):
    """What the variant's scene holds: the source scene, read as it is, with the timing file changed. ValueError as variant_scene()."""
    R = resolve(project, lang, cfg=cfg)
    try:
        with open(os.path.join(project, rel), encoding='utf-8', newline='') as fh:     # line endings are kept as they are
            text = fh.read()
    except OSError as e:
        raise ValueError('the scene %s cannot be read: %s' % (rel, e))
    old, new = 'timing_%s.js' % R['source'], 'timing_%s.js' % R['target']
    pat = re.compile(r'''(<script\b[^>]*\bsrc\s*=\s*["'][^"']*?)''' + re.escape(old) + r'''(["'])''')
    hits = len(pat.findall(text))
    if hits != 1:
        raise ValueError('%s loads %s in %d script tags; the variant scene needs exactly one <script src="%s">' % (rel, old, hits, old))
    return pat.sub(lambda m: m.group(1) + new + m.group(2), text)


def scene_on_disk(project, lang, cfg=None):
    """What is wrong with the variant's scene file, or None when it is current or was never made. It is a generated
    file: it must be the source scene with the timing file changed, so it is out of date as soon as the scene is edited."""
    cfg = film_config(project) if cfg is None else cfg
    rel, _, dest_rel = _scene_paths(lang, cfg)
    dest = os.path.join(project, dest_rel)
    if not os.path.exists(dest):
        return None
    name = dest_rel.replace('\\', '/')
    try:
        want = _variant_scene_text(project, lang, cfg, rel)
        with open(dest, encoding='utf-8', newline='') as fh:
            have = fh.read()
    except (OSError, ValueError) as e:
        return '%s cannot be compared with the scene: %s' % (name, e)
    return None if have == want else '%s is not the scene %s as it is now (the scene was edited after it was made, or it was edited by hand)' % (name, rel.replace('\\', '/'))


def _same_words(a, b):
    if not isinstance(a, dict) or not isinstance(b, dict) or list(a) != list(b):
        return 'the phases differ'
    for name in a:
        x, y = a[name], b[name]
        if not isinstance(x, list) or not isinstance(y, list) or len(x) != len(y):
            return '%s holds %s words, the clock %s' % (name, len(x) if isinstance(x, list) else '?', len(y) if isinstance(y, list) else '?')
        for u, v in zip(x, y):
            if not isinstance(u, dict) or u.get('w') != v.get('w'):
                return "%s holds '%s' where the clock has '%s'" % (name, u.get('w') if isinstance(u, dict) else u, v.get('w'))
            if not isinstance(u.get('t'), (int, float)) or abs(float(u['t']) - float(v['t'])) > TOL:
                return "%s '%s' is at %s s, the clock puts it at %.3f s" % (name, v.get('w'), u.get('t'), v['t'])
    return None


def _same_phases(a, b):
    try:
        if abs(float(a['total']) - float(b['total'])) > TOL or [p['name'] for p in a['phases']] != [p['name'] for p in b['phases']]:
            return 'the phases or the total differ'
        for p, q in zip(a['phases'], b['phases']):
            if abs(float(p['start']) - float(q['start'])) > TOL or abs(float(p['dur']) - float(q['dur'])) > TOL:
                return 'phase %s starts or ends elsewhere' % p['name']
    except (KeyError, TypeError, ValueError):
        return 'the phases cannot be read'
    return None


def on_disk(res):
    """What is wrong with the three files on disk, compared with the clock just computed: [] when they are current."""
    P, out = res['paths'], []
    rel = lambda p: '/'.join(p.replace('\\', '/').split('/')[-2:])
    for key in ('cues', 'timing', 'timing_data'):
        if not os.path.exists(P[key]):
            out.append('%s is missing' % rel(P[key]))
    if out:
        return out
    try:
        why = _same_words(_read_json(P['cues']), res['cues'])
        if why:
            out.append('%s is stale: %s' % (rel(P['cues']), why))
    except (OSError, ValueError) as e:
        out.append('%s cannot be read: %s' % (rel(P['cues']), e))
    for key in ('timing_data', 'timing'):
        try:
            with open(P[key], encoding='utf-8') as fh:
                txt = fh.read()
            if key == 'timing_data':
                m = re.search(r'=\s*(\{.*\})\s*;?\s*$', txt, re.S)
                doc = json.loads(m.group(1)) if m else None
                ph, wd = (doc or {}).get('PHASES'), (doc or {}).get('WORDS')
            else:
                m1 = re.search(r'window\.PHASES\s*=\s*(\{.*?\});\s*$', txt, re.M | re.S)
                m2 = re.search(r'window\.WORDS\s*=\s*(\{.*?\});\s*$', txt, re.M | re.S)
                ph, wd = (json.loads(m1.group(1)) if m1 else None), (json.loads(m2.group(1)) if m2 else None)
        except (OSError, ValueError) as e:
            out.append('%s cannot be read: %s' % (rel(P[key]), e))
            continue
        why = (_same_phases(ph, res['phases']) if isinstance(ph, dict) else 'no PHASES') or (_same_words(wd, res['cues']) if isinstance(wd, dict) else 'no WORDS')
        if why:
            out.append('%s does not hold this clock: %s' % (rel(P[key]), why))
    return out


# ---------------------------------------------------------------------------------------------- the picture's cues
def scene_files(project, cfg=None, qa=None):
    """The files that hold the picture's cues: the scene, scenes/shots.js, seams.json, reveals.json, qa.json authored."""
    cfg = film_config(project) if cfg is None else cfg
    if qa is None:
        try:
            qa = _read_json(os.path.join(project, 'qa.json'))
        except (OSError, ValueError):
            qa = {}
    rels = [str(cfg.get('scene') or 'scenes/film.html').split('?')[0], 'scenes/shots.js', str((qa or {}).get('seams') or 'seams.json'), 'reveals.json']
    rels += [str(f) for f in ((qa or {}).get('authored') or []) if str(f).lower().endswith(('.js', '.html', '.htm'))]
    out = []
    for r in rels:
        p = os.path.normpath(os.path.join(project, r))
        if os.path.isfile(p) and p not in out:
            out.append(p)
    return out


def gather_cues(project, source=None, files=None, cfg=None, qa=None):
    """The cue calls of the picture, read by check_cues.js against the SOURCE narration.
    → (doc, note): doc is its --json report ({'cues': [{file, line, kind, phase, word, n, ok}], 'unread': [...]}),
    or None with the reason (no node, no check_cues.js, no source file)."""
    cfg = film_config(project) if cfg is None else cfg
    src = source or cfg.get('name') or 'film'
    files = scene_files(project, cfg, qa) if files is None else list(files)
    if not files:
        return None, 'no scene file to read'
    script = next((p for p in (os.path.join(project, 'check_cues.js'), os.path.normpath(os.path.join(HERE, '..', 'check_cues.js'))) if os.path.exists(p)), None)
    if script is None:
        return None, 'check_cues.js not found'
    if not shutil.which('node'):
        return None, 'node is not on the path'
    timing, tmp = os.path.join(project, 'scenes', 'timing_%s_data.js' % src), None
    try:
        if not os.path.exists(timing):
            ph, wd = _read_json(os.path.join(project, 'vo', src + '_phases.json')), _read_json(os.path.join(project, 'vo', src + '_words.json'))
            tmp = tempfile.mkdtemp(prefix='lang_clock_')
            timing = os.path.join(tmp, 'timing_data.js')
            _put(timing, 'module.exports=' + json.dumps({'PHASES': {'total': ph['total'], 'phases': ph['phases']}, 'WORDS': wd}) + ';\n')
        film = os.path.join(project, 'film.json')
        cmd = ['node', script, timing] + files + ['--json'] + (['--film', film] if os.path.exists(film) else [])
        r = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        doc = json.loads(r.stdout)
        if not isinstance(doc, dict) or not isinstance(doc.get('cues'), list):
            return None, 'check_cues.js gave no cue list'
        return doc, ''
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as e:
        return None, 'the cue scan did not run: %s' % str(e)[:120]
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def cue_view(res, doc, source_words):
    """How each cue of the picture fares on the target clock.
    → {'cues': [{'phase', 'word', 'n', 'kind', 'file', 'line', 'pinned', 'src_t', 'tgt_t'}], 'unresolved': [...],
       'inversions': [(earlier, later)], 'loose': [cues with no anchor]}  (times are film seconds)."""
    pinned = {(r['phase'], r['src_i']) for r in res['rows'] if r.get('status') == 'ok'}
    start = {p['name']: float(p['start']) for p in res['phases']['phases']}
    seen, cues, unresolved = set(), [], []
    for c in doc.get('cues') or []:
        if c.get('comment'):                                    # a call inside a comment is not a cue the picture uses
            continue
        ph, word, n = c.get('phase'), c.get('word'), c.get('n') or 1
        key = (ph, norm_word(word) or str(word).strip(), n, c.get('kind') in ('cue', 'until'))
        if key in seen:
            continue
        seen.add(key)
        item = {'phase': ph, 'word': word, 'n': n, 'kind': c.get('kind'), 'file': os.path.basename(str(c.get('file', ''))), 'line': c.get('line')}
        i = find_word(source_words.get(ph), word, n)
        j = find_word(res['cues'].get(ph), word, n)
        if i < 0 or j < 0 or ph not in start:
            if i >= 0:
                item['why'] = 'not on the %s clock' % res['lang']
            elif n > 1 and find_word(source_words.get(ph), word, 1) >= 0:
                item['why'] = 'not spoken %d times in the source narration' % n
            else:
                item['why'] = 'not spoken in the source narration'
            unresolved.append(item)
            continue
        item.update(pinned=(ph, i) in pinned, src_i=i, order=(list(start).index(ph), i), tgt_t=round(start[ph] + float(res['cues'][ph][j]['t']), 3))
        cues.append(item)
    cues.sort(key=lambda x: x['order'])
    inv = [(a, b) for a, b in zip(cues, cues[1:]) if b['tgt_t'] < a['tgt_t'] - TOL]
    return {'cues': cues, 'unresolved': unresolved, 'inversions': inv, 'loose': [c for c in cues if not c['pinned']]}


def typed_seconds(project, qa=None):
    """Seam and reveal rows whose time is typed in seconds ("cut": 12.4). A cue expression (P.ask, wt('nb','counts') - 0.3)
    moves with the language clock; a typed number stays where the source film had it. → ['seams.json <id>', ...]"""
    if qa is None:
        try:
            qa = _read_json(os.path.join(project, 'qa.json'))
        except (OSError, ValueError):
            qa = {}
    out = []
    for rel, section, keys in ((str((qa or {}).get('seams') or 'seams.json'), 'seams', ('cut',)), ('reveals.json', 'reveals', ('at', 'land'))):
        try:
            doc = _read_json(os.path.join(project, rel))
        except (OSError, ValueError):
            continue
        rows = doc.get(section) if isinstance(doc, dict) else doc
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict) and any(isinstance(r.get(k), (int, float)) and not isinstance(r.get(k), bool) for k in keys):
                out.append('%s %s' % (os.path.basename(rel), r.get('id', '?')))
    return out


# ---------------------------------------------------------------------------------------------- the scripts
def load_script(path):
    """A vo_script file as a dict of its names, run by path; the script's own folder is on the module path while it runs, so
    a second-language script may build on the source script (`from vo_script import ...`). None when it cannot be run."""
    dwb = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    root, added, before = os.path.dirname(os.path.abspath(path)), False, set(sys.modules)
    try:
        if root not in sys.path:
            sys.path.insert(0, root)
            added = True
        return runpy.run_path(path, run_name='vo_script_read')
    except Exception:
        return None
    finally:
        sys.dont_write_bytecode = dwb
        if added and root in sys.path:
            sys.path.remove(root)
        for name, mod in list(sys.modules.items()):     # a module the script pulled in from its own folder is not kept
            if name not in before and os.path.dirname(os.path.abspath(getattr(mod, '__file__', None) or os.devnull)) == root:
                del sys.modules[name]


def script_phases(project, R):
    """→ (source phases, target phases, note) from the two scripts; a side is None when its script or scene cannot be read."""
    src_mod = load_script(os.path.join(project, 'vo_script.py')) if os.path.exists(os.path.join(project, 'vo_script.py')) else None
    tpath = os.path.join(project, str(R['entry'].get('script') or 'vo_script.py'))
    tgt_mod = src_mod if os.path.abspath(tpath) == os.path.abspath(os.path.join(project, 'vo_script.py')) else (load_script(tpath) if os.path.exists(tpath) else None)

    def phases(mod, scene):
        sc = ((mod or {}).get('SCENES') or {}).get(scene) if isinstance((mod or {}).get('SCENES'), dict) else None
        return [p for p in (sc or {}).get('phases') or [] if isinstance(p, dict) and p.get('name')] if isinstance(sc, dict) else None
    sp, tp = phases(src_mod, R['source']), phases(tgt_mod, R['target'])
    note = ''
    if tgt_mod is not None and tp is None:
        scenes = sorted(((tgt_mod.get('SCENES') or {}) if isinstance(tgt_mod.get('SCENES'), dict) else {}).keys())
        note = '%s has no scene named %s (it has %s): name the scene %s, so its narration never overwrites the source film\'s' % (
            os.path.basename(tpath), R['target'], ', '.join(scenes) or 'none', R['target'])
    return sp, tp, note


def script_findings(project, R):
    """The script-level check, before any voice exists: the target scene has the source scene's phase names, in order."""
    sp, tp, note = script_phases(project, R)
    out = [note] if note else []
    if sp is not None and tp is not None:
        a, b = [p['name'] for p in sp], [p['name'] for p in tp]
        if a != b:
            lack, more = [n for n in a if n not in b], [n for n in b if n not in a]
            out.append('the %s script does not keep the source phase names%s%s%s' % (
                R['lang'], ': missing ' + ', '.join(lack) if lack else '', ('; ' if lack else ': ') + 'extra ' + ', '.join(more) if more else '',
                '' if lack or more else ': the same names in another order'))
    return out


def caption_texts(project, R):
    """{phase: the display text of the target line} (its caption, else its text), or None when the script cannot be read."""
    _, tp, _ = script_phases(project, R)
    if tp is None:
        return None
    return {p['name']: ' '.join(str(p.get('caption') or p.get('text') or '').split()) for p in tp}


# ---------------------------------------------------------------------------------------------- reports
def render(res, view=None, scan_note=''):
    S = res.get('stats') or {}
    L = ['LANG CLOCK  %s -> %s (%s)' % (res['source'], res['target'], res['lang'])]
    if S.get('ratio'):
        L.append('  source %.1f s, target %.1f s: the target runs %.0f%% %s' % (
            S['source_total'], S['target_total'], abs(S['ratio'] - 1) * 100, 'longer' if S['ratio'] >= 1 else 'shorter'))
    if not res['fatal']:
        L.append('  %d phases, %d source words re-timed, %d of %d anchor%s pinned%s' % (
            S['phases'], S['words'], S['pinned'], S['anchors'], '' if S['anchors'] == 1 else 's',
            ' (%s)' % res['anchors_file'] if res['anchors_file'] else ' (no anchors file: every word keeps its relative position)'))
        st = S['stretch']
        if st:
            lo, hi = min(st, key=st.get), max(st, key=st.get)
            L.append('  phase stretch %.2f (%s) to %.2f (%s)' % (st[lo], lo, st[hi], hi))
    for f in res['findings']:
        L.append('  FINDING  ' + f)
    for n in res['notes']:
        L.append('  note     ' + n)
    if view is not None:
        for c in view['unresolved']:
            L.append("  FINDING  %s:%s  the cue '%s'%s in %s is %s" % (c['file'], c['line'], c['word'], ' #%d' % c['n'] if c['n'] > 1 else '', c['phase'], c['why']))
        for a, b in view['inversions']:
            L.append("  FINDING  the cue '%s' (%s) now comes after '%s' (%s)" % (a['word'], a['phase'], b['word'], b['phase']))
        loose = {}
        for c in view['loose']:
            loose.setdefault(c['phase'], []).append(c['word'] + (' (highlight)' if c['kind'] in ('cue', 'until') else ''))
        L.append('  the picture uses %d cue%s; %d pinned by an anchor, %d placed by position' % (
            len(view['cues']), '' if len(view['cues']) == 1 else 's', len(view['cues']) - len(view['loose']), len(view['loose'])))
        for ph, ws in loose.items():
            L.append('    %-10s no anchor: %s' % (ph, ', '.join(ws)))
    elif scan_note:
        L.append('  note     the picture\'s cues were not listed: %s' % scan_note)
    return '\n'.join(L)


def listing(project, lang, phase=None, **kw):
    R = resolve(project, lang, **kw)
    P = R['paths']
    SP, SW, TW = _read_json(P['source_phases']), _read_json(P['source_words']), _read_json(P['target_words'])
    L = []
    for p in SP['phases']:
        if phase and p['name'] != phase:
            continue
        L.append(p['name'])
        L.append('  source  ' + '  '.join('%s@%.2f' % (w.get('w'), w.get('t', 0)) for w in SW.get(p['name']) or []))
        L.append('  target  ' + '  '.join('%s@%.2f' % (w.get('w'), w.get('t', 0)) for w in TW.get(p['name']) or []))
    return '\n'.join(L) if L else 'no phase named %s' % phase


def template(project, lang, path=None, **kw):
    """Add a row [word, n, "", 1] for every cue word the picture uses and no row covers. → (path, added, unfilled, note)."""
    R = resolve(project, lang, **kw)
    doc, note = gather_cues(project, source=R['source'])
    if doc is None:
        return None, 0, 0, note
    SP, SW = _read_json(R['paths']['source_phases']), _read_json(R['paths']['source_words'])
    dest = (path if os.path.isabs(path) else os.path.join(project, path)) if path else (R['anchors'] or os.path.join(project, 'anchors.json'))
    whole = {}
    if os.path.exists(dest):
        whole = _read_json(dest)
        if not isinstance(whole, dict):
            raise ValueError('%s is not a JSON object' % os.path.basename(dest))
    flat = bool(whole) and all(isinstance(v, list) for k, v in whole.items() if not str(k).startswith('_')) and lang not in whole
    section = whole if flat else whole.setdefault(lang, {})
    if not isinstance(section, dict):
        raise ValueError('%s: the %s section is not an object' % (os.path.basename(dest), lang))
    added, order = 0, {p['name']: k for k, p in enumerate(SP['phases'])}
    want = {}
    for c in doc['cues']:
        if c.get('comment'):                                    # a call inside a comment is not a cue the picture uses
            continue
        i = find_word(SW.get(c.get('phase')), c.get('word'), c.get('n') or 1)
        if i >= 0:
            want.setdefault(c['phase'], {})[i] = (SW[c['phase']][i]['w'], c.get('n') or 1)
    for ph in sorted(want, key=lambda n: order.get(n, 1e9)):
        rows = section.setdefault(ph, [])
        have = set()
        for raw in rows:
            r = _row(raw)
            if r:
                have.add(find_word(SW.get(ph), r[0], r[1]))
        for i in sorted(want[ph]):
            if i not in have:
                word, n = want[ph][i]
                rows.append([re.sub(r'^\W+|\W+$', '', word) or word, n, '', 1])
                added += 1
        rows.sort(key=lambda raw: (find_word(SW.get(ph), _row(raw)[0], _row(raw)[1]) if _row(raw) else 1e9))
    unfilled = sum(1 for rows in section.values() if isinstance(rows, list) for raw in rows if _row(raw) and not _row(raw)[2].strip())
    lines = ['{']
    keys = list(whole)
    for a, key in enumerate(keys):
        val, end = whole[key], ',' if a + 1 < len(keys) else ''
        if isinstance(val, dict) and all(isinstance(v, list) for v in val.values()):
            lines.append(' %s: {' % json.dumps(key, ensure_ascii=False))
            ph = list(val)
            for b, name in enumerate(ph):
                lines.append('  %s: [' % json.dumps(name, ensure_ascii=False))
                lines += ['   %s%s' % (json.dumps(raw, ensure_ascii=False), ',' if c + 1 < len(val[name]) else '') for c, raw in enumerate(val[name])]
                lines.append('  ]%s' % (',' if b + 1 < len(ph) else ''))
            lines.append(' }%s' % end)
        elif isinstance(val, list) and flat:
            lines.append(' %s: [' % json.dumps(key, ensure_ascii=False))
            lines += ['  %s%s' % (json.dumps(raw, ensure_ascii=False), ',' if c + 1 < len(val) else '') for c, raw in enumerate(val)]
            lines.append(' ]%s' % end)
        else:
            lines.append(' %s: %s%s' % (json.dumps(key, ensure_ascii=False), json.dumps(val, ensure_ascii=False), end))
    lines.append('}')
    _put(dest, '\n'.join(lines) + '\n')
    return dest, added, unfilled, ''


def write_caption_texts(project, lang, path, **kw):
    """Put the target lines' display texts into a caption config ("text": {phase: line}); other keys are kept."""
    R = resolve(project, lang, **kw)
    texts = caption_texts(project, R)
    if texts is None:
        return None
    dest = path if os.path.isabs(path) else os.path.join(project, path)
    doc = {'style': 'anchor', 'mode': 'rail', 'burn': False, 'stage': [1280, 720]}
    if os.path.exists(dest):
        doc = _read_json(dest)
        if not isinstance(doc, dict):
            raise ValueError('%s is not a JSON object' % os.path.basename(dest))
    doc['text'] = texts
    _put(dest, json.dumps(doc, indent=1, ensure_ascii=False) + '\n')
    return dest


# ---------------------------------------------------------------------------------------------- CLI
def _opt(args, flag, default=None):
    if flag in args:
        i = args.index(flag)
        if i + 1 < len(args) and not args[i + 1].startswith('--'):
            return args[i + 1]
    return default


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if '--help' in argv or '-h' in argv:
        print(__doc__)
        return 0
    project = os.path.abspath(_opt(argv, '--project', '.'))
    lang = _opt(argv, '--lang')
    if not lang or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*', lang):
        print('usage: python tools/lang_clock.py --lang <code> [--scene] [--check] [--list [PHASE]] [--template [FILE]] [--captions FILE] [--project DIR] '
              '[--anchors FILE] [--source NAME] [--target NAME] [--json]   (the code is letters, digits and hyphens: ja, pt-BR)')
        return 2
    kw = {'source': _opt(argv, '--source'), 'target': _opt(argv, '--target'), 'anchors': _opt(argv, '--anchors')}
    try:
        cfg = film_config(project)
        if '--list' in argv:
            print(listing(project, lang, _opt(argv, '--list'), cfg=cfg, **kw))
            return 0
        if '--template' in argv:
            dest, added, unfilled, note = template(project, lang, _opt(argv, '--template'), cfg=cfg, **kw)
            if dest is None:
                print('lang_clock: the picture\'s cues cannot be listed: %s' % note)
                return 2
            print('lang_clock: %d row%s added to %s; %d row%s to fill in (the target text that says the same thing)' % (
                added, '' if added == 1 else 's', _rel(dest, project), unfilled, ' waits' if unfilled == 1 else 's wait'))
            return 0
        if '--captions' in argv:
            path = _opt(argv, '--captions')
            if not path:
                print('usage: --captions <caption config to write, e.g. scenes/captions_%s.json>' % lang)
                return 2
            dest = write_caption_texts(project, lang, path, cfg=cfg, **kw)
            if dest is None:
                print('lang_clock: the %s script or its scene cannot be read (film.json variants[].script, scene <name>_<lang>)' % lang)
                return 2
            print('lang_clock: phase texts -> %s' % _rel(dest, project))
            return 0
        R = resolve(project, lang, cfg=cfg, **kw)
        early = script_findings(project, R)
        res = make(project, lang, cfg=cfg, **kw)
    except FileNotFoundError as e:
        try:                                                    # no voice yet: the two scripts can still be compared
            R = resolve(project, lang, **kw)
            early = script_findings(project, R)
            for f in early:
                print('  FINDING  ' + f)
            sp, tp, _ = script_phases(project, R)
            if not early and sp is not None and tp is not None:
                print('  the %s script keeps the %d phase name%s of the source script, in order' % (lang, len(sp), '' if len(sp) == 1 else 's'))
        except ValueError:
            pass
        print('lang_clock: %s' % e)
        return 2
    except ValueError as e:
        print('lang_clock: %s' % e)
        return 2
    res['findings'] = early + res['findings']
    view, note = None, ''
    if not res['fatal']:
        doc, note = gather_cues(project, source=res['source'], cfg=cfg)
        if doc is not None:
            view = cue_view(res, doc, _read_json(res['paths']['source_words']))
    typed = typed_seconds(project)
    if typed and not res['fatal']:
        res['notes'].append('%d cut%s typed in seconds and will not move with this clock (%s): key %s to a word or a phase' % (
            len(typed), ' is' if len(typed) == 1 else 's are', ', '.join(typed[:4]) + (', ...' if len(typed) > 4 else ''), 'it' if len(typed) == 1 else 'them'))
    wrote = []
    if not res['fatal'] and '--check' not in argv:
        wrote = write(res)
        if '--scene' in argv:
            try:
                wrote.append(os.path.join(project, variant_scene(project, lang, cfg=cfg).split('?')[0]))
            except ValueError as e:
                res['findings'].append('the variant scene was not written: %s' % e)
    if not res['fatal'] and ('--scene' not in argv or '--check' in argv):
        old = scene_on_disk(project, lang, cfg=cfg)             # a variant scene made earlier and left behind by an edit
        if old:
            res['notes'].append('%s: make it again with --scene, or build the variant' % old)
    bad = bool(res['findings']) or bool(view and (view['unresolved'] or view['inversions']))
    if '--json' in argv:
        print(json.dumps({'lang': res['lang'], 'source': res['source'], 'target': res['target'], 'anchors_file': res['anchors_file'], 'stats': res.get('stats'),
                          'rows': [{k: v for k, v in r.items() if k != 'label'} for r in res['rows']], 'findings': res['findings'], 'notes': res['notes'],
                          'cues': None if view is None else {'used': len(view['cues']), 'loose': [[c['phase'], c['word'], c['n'], c['kind']] for c in view['loose']],
                                                             'unresolved': [[c['phase'], c['word'], c['n']] for c in view['unresolved']]},
                          'wrote': [_rel(p, project) for p in wrote], 'ok': not bad}, indent=1, ensure_ascii=False))
    else:
        print(render(res, view, note))
        if wrote:
            print('  wrote    ' + ', '.join(_rel(p, project) for p in wrote))
        elif res['fatal']:
            print('  nothing written: the two narrations do not have the same phases')
        else:
            print('  nothing written (--check)')
    return 1 if bad else 0


# ---------------------------------------------------------------------------------------------- selftest
def _fixture(root, anchors=None, ja_shift=None):
    """A fictional two-language project (Acme Utilities): three phases, English source, Japanese target."""
    def words(spec, t0=0.1):
        out, t = [], t0
        for w, gap in spec:
            out.append({'t': round(t, 3), 'w': w})
            t += gap
        return out, t
    en = {'open': [('At', .2), ('six', .35), ('this', .2), ('morning,', .6), ('Acme', .35), ('Utilities', .5), ('had', .2), ('one', .3), ('question.', .5)],
          'risk': [('Forty-two', .5), ('transformers', .7), ('ran', .25), ('above', .3), ('their', .2), ('rating', .45), ('last', .3), ('week,', .6), ('and', .2),
                   ('nine', .35), ('of', .15), ('them', .25), ('serve', .35), ('a', .1), ('hospital.', .6)],
          'plan': [('The', .15), ('planner', .45), ('approves', .5), ('the', .12), ('list,', .55), ('and', .2), ('the', .12), ('crews', .4), ('replace', .45),
                   ('them', .2), ('before', .35), ('they', .2), ('fail.', .5)]}
    ja = {'open': [('今朝', .4), ('六時', .75), ('アクメ', .45), ('電力', .4), ('に', .12), ('は', .3), ('一つ', .4), ('の', .12), ('問い', .35), ('が', .12), ('あり', .25), ('まし', .2), ('た', .3)],
          'risk': [('先週', .8), ('四十二台', .7), ('の', .12), ('変圧器', .55), ('が', .12), ('定格', .42), ('を', .12), ('超え', .32), ('て', .12), ('運転', .38), ('し', .6),
                   ('そのうち', .6), ('九台', .45), ('は', .28), ('病院', .47), ('に', .12), ('電力', .43), ('を', .12), ('送っ', .34), ('て', .11), ('い', .1), ('ます', .4)],
          'plan': [('計画', .35), ('担当者', .5), ('が', .12), ('リスト', .42), ('を', .12), ('承認', .4), ('し', .55), ('作業班', .5), ('は', .3), ('故障', .4), ('する', .22),
                   ('前', .2), ('に', .3), ('交換', .4), ('し', .12), ('ます', .4)]}
    os.makedirs(os.path.join(root, 'vo'), exist_ok=True)
    os.makedirs(os.path.join(root, 'scenes'), exist_ok=True)
    for name, table, gap in (('film', en, 0.45), ('film_ja', ja, 0.4)):
        phases, W, t = [], {}, 0.0
        for ph in ('open', 'risk', 'plan'):
            ws, end = words(table[ph])
            if name == 'film_ja' and ja_shift and ph in ja_shift:
                ws = [dict(w, t=round(w['t'] + ja_shift[ph], 3)) for w in ws]
                end += ja_shift[ph]
            W[ph] = ws
            phases.append({'name': ph, 'start': round(t, 3), 'dur': round(end + 0.25, 3)})
            t += end + 0.25 + gap
        json.dump({'total': round(t - gap, 3), 'phases': phases}, open(os.path.join(root, 'vo', name + '_phases.json'), 'w'), indent=1)
        json.dump(W, open(os.path.join(root, 'vo', name + '_words.json'), 'w'), indent=1)
    json.dump({'name': 'film', 'scene': 'scenes/film.html', 'product_camera': 'locked',
               'variants': [{'lang': 'ja', 'script': 'vo_script_ja.py', 'output': 'out/Acme_Utilities_JA.mp4'}]},
              open(os.path.join(root, 'film.json'), 'w', encoding='utf-8'), indent=1)
    if anchors is not None:
        json.dump(anchors, open(os.path.join(root, 'anchors.json'), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    _put(os.path.join(root, 'scenes', 'shots.js'),
         "window.SHOTS = [{ t0: wt('open', 'six') - 0.2, clip: 'map' }, { t0: wt(\"risk\", \"Forty-two\") - 0.3, clip: 'list', scroll: [{ t0: wt('risk', 'serve'), dur: 1, y: 300 }] },\n"
         "  { t0: wt('plan', 'planner'), clip: 'plan' }];\n"
         "window.HL = { list: [{ id: 'n', kind: 'mark', r: [10, 10, 80, 20], cue: ['risk', 'nine'], until: ['risk', 'hospital'] }],\n"
         "  plan: [{ id: 'a', kind: 'mark', r: [10, 40, 80, 20], cue: ['plan', 'approves'] }] };\n")
    _put(os.path.join(root, 'scenes', 'film.html'), '<!doctype html><html><head><script src="timing_film.js"></script><script src="lib/timeline.js"></script></head><body>\n'
         "<script>const T = window.TX, wt = T.wt; const land = wt('plan', 'crews') + 0.1, again = wt('plan', 'the', 2);</script></body></html>\n")
    _put(os.path.join(root, 'vo_script.py'), 'VOICES = {"n": ("en-US-Test", "+0%")}\nSCENES = {"film": {"phases": [\n'
         ' {"name": "open", "voice": "n", "text": "At six this morning, Acme Utilities had one question."},\n'
         ' {"name": "risk", "voice": "n", "text": "Forty-two transformers ran above their rating last week, and nine of them serve a hospital."},\n'
         ' {"name": "plan", "voice": "n", "text": "The planner approves the list, and the crews replace them before they fail."}]}}\nPLACED = {}\n')
    _put(os.path.join(root, 'vo_script_ja.py'), 'VOICES = {"n": ("ja-JP-Test", "+0%")}\nSCENES = {"film_ja": {"phases": [\n'
         ' {"name": "open", "voice": "n", "text": "今朝六時、アクメ電力には一つの問いがありました。"},\n'
         ' {"name": "risk", "voice": "n", "text": "先週、四十二台の変圧器が定格を超えて運転し、そのうち九台は病院に電力を送っています。", "caption": "先週、42台の変圧器が定格を超えて運転し、そのうち9台は病院に電力を送っています。"},\n'
         ' {"name": "plan", "voice": "n", "text": "計画担当者がリストを承認し、作業班は故障する前に交換します。"}]}}\nPLACED = {}\n')


GOOD_ANCHORS = {'_doc': 'fictional', 'ja': {'open': [['six', 1, '六時', 1], ['Acme', 'アクメ'], ['one', 1, '一つ', 1]],
                                            'risk': [['Forty-two', 1, '四十二台', 1], ['nine', 1, '九台', 1], ['hospital', 1, '病院', 1]],
                                            'plan': [['approves', '承認'], ['crews', 1, '作業班', 1], ['replace', 1, '交換', 1]]}}


def selftest():
    ok = True
    count = [0]

    def t(cond, msg):
        nonlocal ok
        count[0] += 1
        ok = ok and bool(cond)
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))

    root = tempfile.mkdtemp(prefix='lang_clock_self_')
    try:
        # ---- the comparison form of a word, and its twin in lib/timeline.js
        samples = ['Twenty-three,', "that's", 'Q&A-style', 'Ａｃｍｅ™', 'ＡＩ', 'café', '四十二台', 'データ・ウェア', 'กิน', 'กัน', 'محولات', '½', '&', '—', '  ', 'İstanbul', '３']
        t([norm_word(s) for s in samples[:7]] == ['twentythree', 'thats', 'qastyle', 'acme', 'ai', 'café', '四十二台'] and norm_word('&') == '' and norm_word('กิน') != norm_word('กัน'),
          'a word is compared by its letters and digits in any script; symbols and spaces do not count')
        tl = os.path.normpath(os.path.join(HERE, '..', 'lib', 'timeline.js'))
        if not os.path.exists(tl):
            tl = os.path.normpath(os.path.join(HERE, '..', 'scenes', 'lib', 'timeline.js'))
        if shutil.which('node') and os.path.exists(tl):
            js = "const TL=require(%s);const T=TL.build({total:1,phases:[]},{});process.stdout.write(JSON.stringify(%s.map(T.norm)));" % (json.dumps(tl), json.dumps(samples))
            r = subprocess.run(['node', '-e', js], capture_output=True, text=True, encoding='utf-8', timeout=30)
            t(r.returncode == 0 and json.loads(r.stdout) == [norm_word(s) for s in samples], 'norm_word() gives what lib/timeline.js norm() gives on %d sample words' % len(samples))
        else:
            t(True, 'node or lib/timeline.js not found: the twin of norm() was not compared (skipped)')
        W = [{'t': 0.1, 'w': 'One'}, {'t': 0.5, 'w': 'notebook.'}, {'t': 1.0, 'w': 'One'}, {'t': 1.4, 'w': '&'}, {'t': 1.8, 'w': '問い'}]
        t(find_word(W, 'one') == 0 and find_word(W, 'ONE', 2) == 2 and find_word(W, 'one', 3) == -1 and find_word(W, 'notebook') == 1 and find_word(W, '&') == 3
          and find_word(W, '%') == -1 and find_word(W, '') == -1 and find_word(W, '問い') == 4 and find_word(W, '答え') == -1, 'find_word() counts occurrences and never matches an empty comparison')
        t(is_unspaced('先週、四十二台の変圧器') and is_unspaced('กินข้าว') and not is_unspaced('Neun davon versorgen') and not is_unspaced('تسعة منها') and not is_unspaced('한국어 자막')
          and is_unspaced('Acme の変圧器が定格を超えて') and not is_unspaced('42'), 'scripts written without spaces are recognised; Latin, Arabic and Korean are not')
        t(variants({'variants': 3}) == [] and variants({'variants': True}) == [] and variants({'variants': {'ja': {}}}) == [] and variants(None) == [] and variants({}) == []
          and [v['lang'] for v in variants({'variants': [{'lang': 'ja'}, {'lang': ' '}, {'script': 'x.py'}, 'ja', None]})] == ['ja'], 'a "variants" that is not a list, or an entry with no language, gives no variant')

        # ---- the target text of an anchor
        ja = [{'t': 0.1, 'w': '先週'}, {'t': 0.9, 'w': '四十二', 'd': 0.4}, {'t': 1.3, 'w': '台'}, {'t': 1.6, 'w': 'の'}, {'t': 1.8, 'w': '変圧器が'}, {'t': 2.6, 'w': '九台'}, {'t': 3.1, 'w': '承認'},
              {'t': 3.6, 'w': '承認エージェント', 'd': 0.8}, {'t': 4.6, 'w': '承認'}, {'t': 5.0, 'w': 'ＡＩ'}]
        h = target_hits(ja, '四十二台')
        t(len(h) == 1 and h[0]['t'] == 0.9 and not h[0]['inside'], 'a target text that spans two tokens starts with the first of them')
        h = target_hits(ja, '変圧器')
        t(len(h) == 1 and h[0]['t'] == 1.8 and h[0]['inside'], 'in an unspaced script a text may end inside a token')
        h = target_hits(ja, '承認')
        t([x['t'] for x in h] == [3.1, 4.6] and not any(x['inside'] for x in h), 'a text that is a token somewhere counts whole tokens only: the one inside a longer token is not an occurrence')
        fig = [{'t': 0.2, 'w': '二十八件'}, {'t': 1.4, 'w': 'の'}, {'t': 1.6, 'w': '通知'}, {'t': 2.9, 'w': '八件'}]
        t([x['t'] for x in target_hits(fig, '八件')] == [2.9] and [x['t'] for x in target_hits(fig, '二十八件')] == [0.2], '"八件" is the token 八件, not the end of 二十八件')
        h = target_hits(ja, 'エージェント')
        t(len(h) == 1 and abs(h[0]['t'] - (3.6 + 0.8 * 2 / 8)) < 1e-6 and h[0]['inside'], 'a text that starts inside a token is timed by its share of the token')
        t(target_hits(ja, 'AI')[0]['t'] == 5.0 and target_hits(ja, '東京') == [] and target_hits(ja, '、') == [] and target_hits([], '九台') == [], 'full-width forms fold; absent or empty texts give nothing')
        de = [{'t': 0.1, 'w': 'Neun'}, {'t': 0.5, 'w': 'davon'}, {'t': 0.9, 'w': 'versorgen'}, {'t': 1.5, 'w': 'ein'}, {'t': 1.7, 'w': 'Krankenhaus,'}, {'t': 2.5, 'w': 'eine'}, {'t': 2.8, 'w': 'Klinik.'}]
        t([x['t'] for x in target_hits(de, 'ein')] == [1.5] and [x['t'] for x in target_hits(de, 'ein Krankenhaus')] == [1.5] and target_hits(de, 'Kranken') == []
          and [x['t'] for x in target_hits(de, 'KLINIK')] == [2.8], 'in a script written with spaces a target text is whole tokens: "ein" is not found inside "eine"')

        # ---- no anchors: every word keeps its relative position
        _fixture(root)
        res = make(root, 'ja')
        sp = {p['name']: p for p in json.load(open(os.path.join(root, 'vo', 'film_phases.json')))['phases']}
        tp = {p['name']: p for p in json.load(open(os.path.join(root, 'vo', 'film_ja_phases.json')))['phases']}
        SW = json.load(open(os.path.join(root, 'vo', 'film_words.json')))
        prop = all(abs(c['t'] - w['t'] * tp[ph]['dur'] / sp[ph]['dur']) <= 0.0006 and c['w'] == w['w'] for ph in SW for c, w in zip(res['cues'][ph], SW[ph]))
        t(not res['findings'] and not res['fatal'] and prop and res['stats']['pinned'] == 0 and res['stats']['proportional'] == ['open', 'risk', 'plan'] and res['anchors_file'] is None,
          'without anchors each source word keeps its relative position inside its phase, and its spelling')
        t(res['phases']['total'] == json.load(open(os.path.join(root, 'vo', 'film_ja_phases.json')))['total'] and [p['name'] for p in res['phases']['phases']] == ['open', 'risk', 'plan'],
          'the clock carries the target phases and total')

        # ---- anchors pin a word to the moment the target voice says the same thing
        _fixture(root, GOOD_ANCHORS)
        res = make(root, 'ja')
        TW = json.load(open(os.path.join(root, 'vo', 'film_ja_words.json')))
        at = lambda ph, w, n=1: res['cues'][ph][find_word(res['cues'][ph], w, n)]['t']
        tok = lambda ph, w: TW[ph][find_word(TW[ph], w)]['t']
        pins = [('open', 'six', '六時'), ('open', 'Acme', 'アクメ'), ('open', 'one', '一つ'), ('risk', 'Forty-two', '四十二台'), ('risk', 'nine', '九台'), ('risk', 'hospital', '病院'),
                ('plan', 'approves', '承認'), ('plan', 'crews', '作業班'), ('plan', 'replace', '交換')]
        t(not res['findings'] and res['stats']['pinned'] == 9 and all(abs(at(ph, w) - tok(ph, j)) < 0.0006 for ph, w, j in pins), 'nine anchors: each pinned word lands on the onset of its target token')
        mono = all(a['t'] <= b['t'] for ph in res['cues'] for a, b in zip(res['cues'][ph], res['cues'][ph][1:]))
        inside = all(0 <= c['t'] <= tp[ph]['dur'] for ph in res['cues'] for c in res['cues'][ph])
        t(mono and inside, 'the map never goes backwards and every word stays inside its phase')
        w0, w1, mid = SW['risk'][0]['t'], SW['risk'][9]['t'], SW['risk'][4]['t']
        want = tok('risk', '四十二台') + (mid - w0) * (tok('risk', '九台') - tok('risk', '四十二台')) / (w1 - w0)
        t(abs(at('risk', 'their') - want) < 0.0011, 'a word between two anchors is placed on the straight line between them (%.3f s)' % at('risk', 'their'))
        shift = at('risk', 'Forty-two') - SW['risk'][0]['t'] * tp['risk']['dur'] / sp['risk']['dur']
        t(shift > 0.5, 'the anchor moves "Forty-two" %.2f s later than its relative position: the target line opens with "last week"' % shift)

        # ---- the files
        wrote = write(res)
        t(len(wrote) == 3 and not on_disk(res), 'three files are written and read back as the current clock')
        js = open(os.path.join(root, 'scenes', 'timing_film_ja.js'), encoding='utf-8').read()
        dj = open(os.path.join(root, 'scenes', 'timing_film_ja_data.js'), encoding='utf-8').read()
        m1, m2 = re.search(r'window\.PHASES\s*=\s*(\{.*?\});\s*$', js, re.M | re.S), re.search(r'window\.WORDS\s*=\s*(\{.*?\});\s*$', js, re.M | re.S)
        m3 = re.search(r'=\s*(\{.*\})\s*;?\s*$', dj, re.S)
        t(bool(m1 and m2 and m3) and json.loads(m1.group(1)) == res['phases'] and json.loads(m2.group(1)) == res['cues'] and json.loads(m3.group(1)) == {'PHASES': res['phases'], 'WORDS': res['cues']}
          and js.count('\n') == 2 and dj.startswith('module.exports='), 'the timing files keep the generator\'s shape (window.PHASES / window.WORDS, module.exports)')
        before = {p: open(p, 'rb').read() for p in wrote}
        write(make(root, 'ja'))
        t(all(open(p, 'rb').read() == b for p, b in before.items()), 'a second run writes the same bytes')
        t(json.load(open(os.path.join(root, 'vo', 'film_ja_words.json')))['risk'][1]['w'] == '四十二台', 'the target tokens (vo/film_ja_words.json) are left alone')

        # ---- stale and overwritten files are seen
        json.dump(TW, open(os.path.join(root, 'vo', 'film_ja_cues.json'), 'w'))
        t(any('film_ja_cues.json is stale' in x for x in on_disk(res)), 'a cues file that holds other words is reported as stale')
        write(res)
        _put(os.path.join(root, 'scenes', 'timing_film_ja_data.js'), 'module.exports=' + json.dumps({'PHASES': res['phases'], 'WORDS': TW}) + ';\n')
        t(any('timing_film_ja_data.js does not hold this clock' in x for x in on_disk(res)), 'a timing file the generator wrote again (target tokens) is reported')
        write(res)
        os.remove(os.path.join(root, 'scenes', 'timing_film_ja.js'))
        t(on_disk(res) == ['scenes/timing_film_ja.js is missing'], 'a missing timing file is reported')
        write(res)

        # ---- findings
        bad = {'ja': {'open': [['six', 1, '六時', 1], ['seven', 1, '七時', 1], ['one', 2, '一つ', 1], ['Acme', 1, '東京', 1], ['Acme', 1, 'アクメ', 2]],
                      'risk': [['Forty-two', 1, '四十二台', 1], ['Forty-two', 1, '九台', 1], ['nine', 3], ['hospital', 1, '', 1]],
                      'plan': [['approves', '承認'], ['replace', 1, '交換', 1], ['fail', 1, '故障', 1], ['crews', 1, '作業班', 1]],
                      'outro': [['x', 'y']]}}
        _fixture(root, bad)
        res = make(root, 'ja')
        F = '\n'.join(res['findings'])
        t("'seven' -> '七時' is missing: the source says 'seven' 0 times" in F and "'one' #2 -> '一つ' is missing: the source says 'one' 1 time " in F, 'a source word that is not spoken that often is reported')
        t("'Acme' -> '東京' is missing: the target says '東京' 0 times" in F and "'Acme' -> 'アクメ' #2 is missing: the target says 'アクメ' 1 time " in F, 'a target text that is not spoken that often is reported')
        t("'Forty-two' -> '九台' is a duplicate: 'Forty-two' is already pinned to '四十二台'" in F and 'anchor row ["nine", 3] is not' in F and 'anchors name a phase the narration does not have: outro' in F,
          'a word pinned twice, a malformed row and an unknown phase are reported')
        t("plan: 'fail' -> '故障' is out of order and was dropped: the source says it after 'replace', the target says '故障' before '交換'" in F
          and [r['status'] for r in res['rows'] if r['phase'] == 'plan'] == ['ok', 'ok', 'out of order', 'ok'], 'an anchor that would turn the order round is dropped by name; the other three hold')
        t(any('1 anchor row is not filled in yet' in n for n in res['notes']) and "'hospital'" not in F, 'a row with an empty target text is skipped without a finding')
        t(abs(at('plan', 'replace') - tok('plan', '交換')) < 0.0006 and all(a['t'] <= b['t'] for a, b in zip(res['cues']['plan'], res['cues']['plan'][1:])), 'the clock is still made from the anchors that hold')
        _fixture(root, {'de': {'open': [['six', 'sechs']]}})
        res = make(root, 'ja')
        t(not res['findings'] and res['stats']['anchors'] == 0, 'an anchors file with sections for other languages only is not a finding')
        flat = {'open': [['six', '六時']]}
        json.dump(flat, open(os.path.join(root, 'anchors_ja.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        res = make(root, 'ja')
        t(res['anchors_file'] == 'anchors_ja.json' and res['stats']['pinned'] == 1, 'anchors_<lang>.json with one section on its own is read first')
        os.remove(os.path.join(root, 'anchors_ja.json'))

        # ---- phases that differ stop the tool
        _fixture(root, GOOD_ANCHORS)
        tpj = os.path.join(root, 'vo', 'film_ja_phases.json')
        doc = json.load(open(tpj))
        gone = dict(doc, phases=doc['phases'][:2])
        json.dump(gone, open(tpj, 'w'))
        res = make(root, 'ja')
        refused = False
        try:
            write(res)
        except ValueError:
            refused = True
        t(res['fatal'] and 'has no phase plan' in res['findings'][0] and refused, 'a phase missing from the target narration stops the tool; nothing is written')
        json.dump(dict(doc, phases=[doc['phases'][1], doc['phases'][0], doc['phases'][2]]), open(tpj, 'w'))
        res = make(root, 'ja')
        t(res['fatal'] and 'another order' in res['findings'][0], 'phases in another order stop the tool')
        json.dump(dict(doc, phases=doc['phases'] + [{'name': 'extra', 'start': 99, 'dur': 1}]), open(tpj, 'w'))
        t(make(root, 'ja')['fatal'], 'a phase the source does not have stops the tool')
        os.remove(tpj)
        raised = False
        try:
            make(root, 'ja')
        except FileNotFoundError as e:
            raised = 'vo/film_ja_phases.json is missing' in str(e)
        t(raised, 'a narration that was never voiced is named')
        _fixture(root, GOOD_ANCHORS)
        with open(os.path.join(root, 'vo', 'film_ja_words.json'), 'w') as fh:
            fh.write('{"open": [{"w": "x"}]}')
        refused = False
        try:
            make(root, 'ja')
        except ValueError as e:
            refused = 'are not [{"t": seconds, "w": token}]' in str(e)
        t(refused, 'a words file of another shape is refused by name')
        _fixture(root, None)
        with open(os.path.join(root, 'anchors.json'), 'w', encoding='utf-8-sig') as fh:
            fh.write(json.dumps(GOOD_ANCHORS, ensure_ascii=False))
        t(make(root, 'ja')['stats']['pinned'] == 9, 'an anchors file saved with a byte-order mark is read')

        # ---- word durations ride along when the generator wrote them
        _fixture(root, GOOD_ANCHORS)
        swp = os.path.join(root, 'vo', 'film_words.json')
        SWd = json.load(open(swp))
        for ph in SWd:
            for w in SWd[ph]:
                w['d'] = 0.2
        json.dump(SWd, open(swp, 'w'))
        res = make(root, 'ja')
        t(all('d' in c and c['d'] >= 0.02 for ph in res['cues'] for c in res['cues'][ph]) and abs(res['cues']['risk'][3]['d'] - 0.2 * (tok('risk', '九台') - tok('risk', '四十二台')) / (w1 - w0)) < 0.002,
          'a word duration is stretched by the same map as its start')

        # ---- the variant's scene
        _fixture(root, GOOD_ANCHORS)
        sp_ = os.path.join(root, 'scenes', 'film.html')
        src_html = open(sp_, encoding='utf-8', newline='').read().replace('\n', '\r\n')
        with open(sp_, 'w', encoding='utf-8', newline='') as fh:
            fh.write(src_html)
        rel = variant_scene(root, 'ja')
        made = open(os.path.join(root, 'scenes', 'film_ja.html'), encoding='utf-8', newline='').read()
        t(rel == 'scenes/film_ja.html' and made == src_html.replace('src="timing_film.js"', 'src="timing_film_ja.js"') and made != src_html and '\r\n' in made,
          'the variant scene is the source scene with one thing changed, the timing file it loads; line endings are kept')
        cfgq = dict(film_config(root), scene='scenes/film.html?nocap')
        t(variant_scene(root, 'ja', cfg=cfgq, write_file=False) == 'scenes/film_ja.html?nocap', 'a query on the scene path stays on the variant scene')
        t(scene_on_disk(root, 'ja') is None and scene_on_disk(root, 'ja', cfg=cfgq) is None, 'a variant scene just made is current')
        with open(sp_, 'a', encoding='utf-8', newline='') as fh:
            fh.write('<!-- one more shot -->\r\n')
        t('scenes/film_ja.html is not the scene scenes/film.html as it is now' in (scene_on_disk(root, 'ja') or ''), 'a scene edited after the variant scene was made: the variant scene is reported as behind')
        variant_scene(root, 'ja')
        t(scene_on_disk(root, 'ja') is None, 'making it again brings it up to date')
        with open(os.path.join(root, 'scenes', 'film_ja.html'), 'a', encoding='utf-8', newline='') as fh:
            fh.write('<!-- a hand edit -->')
        t('as it is now' in (scene_on_disk(root, 'ja') or ''), 'a variant scene edited by hand is reported too')
        os.remove(os.path.join(root, 'scenes', 'film_ja.html'))
        t(scene_on_disk(root, 'ja') is None, 'a variant scene that was never made is not reported')
        errs = []
        for body in ('<html><script src="lib/timeline.js"></script></html>', '<script src="timing_film.js"></script><script src=\'../x/timing_film.js\'></script>'):
            with open(sp_, 'w', encoding='utf-8') as fh:
                fh.write(body)
            try:
                variant_scene(root, 'ja')
                errs.append('')
            except ValueError as e:
                errs.append(str(e))
        t('in 0 script tags' in errs[0] and 'in 2 script tags' in errs[1], 'a scene that does not load the clock in exactly one script tag is refused')

        # ---- the scripts
        R = resolve(root, 'ja')
        t(script_findings(root, R) == [], 'two scripts with the same phase names pass the script check')
        _put(os.path.join(root, 'vo_script_ja.py'), 'SCENES = {"film": {"phases": [{"name": "open", "voice": "n", "text": "x"}]}}\n')
        sf = script_findings(root, R)
        t(len(sf) == 1 and 'has no scene named film_ja (it has film)' in sf[0], 'a target script whose scene is not named <name>_<lang> is reported: its narration would overwrite the source')
        _put(os.path.join(root, 'vo_script_ja.py'), 'SCENES = {"film_ja": {"phases": [{"name": "open", "voice": "n", "text": "x"}, {"name": "close", "voice": "n", "text": "y"}]}}\n')
        sf = script_findings(root, R)
        t(len(sf) == 1 and 'missing risk, plan' in sf[0] and 'extra close' in sf[0], 'a target script that drops or adds a phase is reported before any voice exists')
        _fixture(root, GOOD_ANCHORS)
        dest = write_caption_texts(root, 'ja', 'scenes/captions_ja.json')
        cap = json.load(open(dest, encoding='utf-8'))
        t(cap['text']['risk'].startswith('先週、42台') and cap['text']['open'] == '今朝六時、アクメ電力には一つの問いがありました。' and cap['burn'] is False, '--captions writes each line\'s display text (its caption, else its text) into the caption config')
        json.dump({'style': 'ink', 'text': {'old': 'x'}, 'unspaced': {'lineChars': 14}}, open(dest, 'w', encoding='utf-8'))
        write_caption_texts(root, 'ja', 'scenes/captions_ja.json')
        cap = json.load(open(dest, encoding='utf-8'))
        t(cap['style'] == 'ink' and cap['unspaced'] == {'lineChars': 14} and 'old' not in cap['text'] and len(cap['text']) == 3, 'an existing caption config keeps its other keys')

        # ---- the command line
        cli = lambda *a: subprocess.run([sys.executable, os.path.abspath(__file__), '--project', root] + list(a), capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=120)
        for f in ('film_ja_cues.json',):
            if os.path.exists(os.path.join(root, 'vo', f)):
                os.remove(os.path.join(root, 'vo', f))
        r = cli('--lang', 'ja', '--check')
        t(r.returncode == 0 and 'nothing written (--check)' in r.stdout and not os.path.exists(os.path.join(root, 'vo', 'film_ja_cues.json')), '--check reports and writes nothing (exit 0)')
        r = cli('--lang', 'ja')
        t(r.returncode == 0 and 'wrote    vo/film_ja_cues.json, scenes/timing_film_ja.js, scenes/timing_film_ja_data.js' in r.stdout and '9 of 9 anchors pinned (anchors.json)' in r.stdout,
          'the default run writes the three files and says how many anchors hold (exit 0)')
        have_node = bool(shutil.which('node'))
        if have_node:
            t('the picture uses 9 cues; 6 pinned by an anchor, 3 placed by position' in r.stdout and 'no anchor: serve' in r.stdout and 'planner, the' in r.stdout, 'it lists the cue words of the picture that no anchor pins')
        else:
            t("the picture's cues were not listed: node is not on the path" in r.stdout, 'without node the cue listing is skipped with a note')
        json.dump(bad, open(os.path.join(root, 'anchors.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        r = cli('--lang', 'ja')
        t(r.returncode == 1 and 'FINDING' in r.stdout and 'wrote' in r.stdout, 'findings exit 1; the files are still written from the anchors that hold')
        r = cli('--lang', 'ja', '--scene')
        t(r.returncode == 1 and 'scenes/timing_film_ja_data.js, scenes/film_ja.html' in r.stdout and os.path.exists(os.path.join(root, 'scenes', 'film_ja.html')), '--scene also writes the variant scene')
        with open(os.path.join(root, 'scenes', 'film.html'), 'a', encoding='utf-8', newline='') as fh:
            fh.write('<!-- the edit moved on -->\n')
        r, r_again = cli('--lang', 'ja'), cli('--lang', 'ja', '--scene')
        t('note     scenes/film_ja.html is not the scene scenes/film.html as it is now' in r.stdout and 'make it again with --scene' in r.stdout and 'as it is now' not in r_again.stdout,
          'a run without --scene notes a variant scene the scene has left behind; --scene makes it again')
        r = cli('--lang', 'ja', '--json')
        try:
            jd = json.loads(r.stdout)
        except ValueError:
            jd = {}
        t(r.returncode == 1 and jd.get('ok') is False and len(jd.get('findings', [])) == 8 and jd.get('stats', {}).get('pinned') == 5 and len(jd.get('rows', [])) == 14,
          '--json carries the rows, the findings and the statistics')
        json.dump({'seams': [{'id': 'open->risk', 'cut': 'P.risk'}, {'id': 'risk->plan', 'cut': 9.4}, {'id': 'x', 'cut': "wt('plan','crews') - 0.2"}]}, open(os.path.join(root, 'seams.json'), 'w'))
        r = cli('--lang', 'ja', '--check')
        t(typed_seconds(root) == ['seams.json risk->plan'] and '1 cut is typed in seconds and will not move with this clock (seams.json risk->plan)' in r.stdout,
          'a seam cut typed in seconds is pointed out: it stays where the source film had it')
        os.remove(os.path.join(root, 'seams.json'))
        t(typed_seconds(root) == [], 'cue expressions are not')
        r = cli('--lang', 'ja', '--list', 'risk')
        t(r.returncode == 0 and 'source  Forty-two@0.10' in r.stdout and '四十二台@0.90' in r.stdout and 'open' not in r.stdout, '--list prints the source words and the target tokens of a phase')
        r1, r2, r3 = cli(), cli('--lang', 'ja!'), cli('--lang', 'fr')
        t(r1.returncode == 2 and r2.returncode == 2 and r3.returncode == 2 and 'vo/film_fr_phases.json is missing' in r3.stdout, 'no language, a malformed code and a narration that does not exist are usage errors (exit 2)')
        os.remove(os.path.join(root, 'anchors.json'))
        if have_node:
            with open(os.path.join(root, 'scenes', 'shots.js'), 'a', encoding='utf-8') as fh:
                fh.write("// wt('open', 'question.') was the cue before the re-cut\n")
            r = cli('--lang', 'ja', '--template')
            A = json.load(open(os.path.join(root, 'anchors.json'), encoding='utf-8'))
            t(r.returncode == 0 and '9 rows added to anchors.json; 9 rows wait' in r.stdout and A['ja']['risk'] == [['Forty-two', 1, '', 1], ['nine', 1, '', 1], ['serve', 1, '', 1], ['hospital', 1, '', 1]]
              and A['ja']['plan'][0] == ['planner', 1, '', 1] and ['the', 2, '', 1] in A['ja']['plan'] and A['ja']['open'] == [['six', 1, '', 1]],
              '--template writes a row for every cue word the picture uses, in spoken order, and none for a call inside a comment')
            A['ja']['risk'][1] = ['nine', 1, '九台', 1]
            json.dump(A, open(os.path.join(root, 'anchors.json'), 'w', encoding='utf-8'), ensure_ascii=False)
            r = cli('--lang', 'ja', '--template')
            B = json.load(open(os.path.join(root, 'anchors.json'), encoding='utf-8'))
            t(r.returncode == 0 and '0 rows added' in r.stdout and '8 rows wait' in r.stdout and B['ja']['risk'][1] == ['nine', 1, '九台', 1], 'a second --template adds nothing and keeps the rows that are filled in')
            r = cli('--lang', 'ja')
            t(r.returncode == 0 and '1 of 1 anchor pinned' in r.stdout and '8 anchor rows are not filled in yet' in r.stdout, 'rows that are not filled in are skipped by the next run')
            r = cli('--lang', 'ja', '--template', 'pins/ja.json')
            C2 = json.load(open(os.path.join(root, 'pins', 'ja.json'), encoding='utf-8')) if os.path.exists(os.path.join(root, 'pins', 'ja.json')) else {}
            t(r.returncode == 0 and '9 rows added to pins/ja.json' in r.stdout and len(C2.get('ja', {}).get('risk', [])) == 4, '--template FILE writes the rows to a file of its own, in a folder it makes')
        else:
            t(True, 'node not found: --template not exercised (skipped)')

        # ---- before the target narration is voiced: the scripts are compared, and nothing else can be said
        for f in ('film_ja_phases.json', 'film_ja_words.json'):
            os.remove(os.path.join(root, 'vo', f))
        r = cli('--lang', 'ja', '--check')
        t(r.returncode == 2 and 'the ja script keeps the 3 phase names of the source script, in order' in r.stdout and 'vo/film_ja_phases.json is missing' in r.stdout and 'FINDING' not in r.stdout,
          'before any voice exists --check says the target script keeps the source phase names, then stops (exit 2)')
        _put(os.path.join(root, 'vo_script_ja.py'), 'SCENES = {"film_ja": {"phases": [{"name": "open", "voice": "n", "text": "x"}]}}\n')
        r = cli('--lang', 'ja', '--check')
        t(r.returncode == 2 and 'FINDING  the ja script does not keep the source phase names: missing risk, plan' in r.stdout and 'keeps the' not in r.stdout,
          'and names the phases a target script dropped')
        other = (('Y:' if os.path.splitdrive(root)[0].upper() == 'Z:' else 'Z:') + '\\pins\\ja.json') if os.name == 'nt' else None
        t(_rel(os.path.join(root, 'vo', 'x.json'), root) == 'vo/x.json' and (other is None or _rel(other, root) == other.replace('\\', '/')),
          'a path inside the project is written from its root; a file on another drive keeps its whole path')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    t(not os.path.exists(root), 'the temporary project is removed')
    print('lang_clock selftest %s (%d checks)' % ('PASS' if ok else 'FAIL', count[0]))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
