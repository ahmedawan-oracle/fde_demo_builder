# -*- coding: utf-8 -*-
"""budget.py — will the narration fit under the hard cap? Words, pauses, gaps and tail against max_length_s.

    python tools/budget.py [--project DIR] [--name NAME] [--script FILE] [--cap SECONDS] [--tail SECONDS] [--json]
    python tools/budget.py --selftest

Reads vo_script.py (SCENES[name]: gap, pad, and per phase voice, text and an optional pause), film.json (name,
max_length_s, tail) and, when they exist, vo/<name>_phases.json and vo/<name>_words.json. It synthesizes nothing,
writes nothing and sends nothing anywhere, so it can run on every draft of the script. --script FILE reads another
script file of the project, for a second-language cut kept in its own file:
`python tools/budget.py --script vo_script_ja.py --name film_ja`.

How long a phase is taken to be:
  * its words are the words that were voiced            its measured file duration (vo/<name>_phases.json)
  * changed or new, by a voice that has measured phases  words / that voice's measured words per second
  * otherwise                                            words / 2.4 words per second + 0.35 s per sentence break
The clock is the generator's own: `pad` before every phase, `gap` between phases, each phase's `pause` after it.
The film is that narration plus the tail the build will use: TAIL in the project's build_film.py, 3.6 s by default.

The cap is film.json max_length_s, else BRIEF.md max_length_s, else --cap. Under it the tool prints the headroom.
Over it, it lists the cheapest cuts in the fit order of the narration standard (references/narration-writing.md):
  1  cut or merge lines           two neighbouring phases of one voice merged into one save a gap and a pad and lose
                                  no word; then sentences: the ones that say earlier words again, then the shortest
                                  one that closes the overrun alone, then the longest
  2  move a line to the screen    a sentence that lists more than three things, or carries more than two figures
  3  shorten pauses and the tail  pauses down to 0.3 s, the gap down to 0.2 s, the tail down to 2.0 s
  4  raise the rate               by 5 percent at most
Steps 3 and 4 are bounded, so the report says how much of the overrun they can take and how much has to be cut.

Exit codes: 0 the film fits (or no cap is set), 1 it is over the cap, 2 usage (no vo_script.py, unknown scene, a
film.json that is not a JSON object, a film.json max_length_s that is not a positive number).
The assumed rate counts words separated by spaces. A line in a script written without spaces (Japanese, Chinese;
tools/lang_clock.py is_unspaced) is taken at 5.5 spoken characters a second instead, until its take is measured.
Stdlib only; imports tools/storyboard.py for the script reader and tools/brief.py for the brief's cap.
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import storyboard as SB                                   # load_script, film_tail, STOP, norm (one reader for vo_script.py)

RATE_WPS = 2.4               # words a second for a voice with no measured timing
RATE_CPS = 5.5               # spoken characters a second for such a line in a script written without spaces between words
SENTENCE_BREAK_S = 0.35      # added per sentence break inside a phase when the rate is assumed
GAP_FLOOR_S = 0.2            # the gap between phases is not shortened below this
PAUSE_FLOOR_S = 0.3          # a declared pause is not shortened below this
TAIL_FLOOR_S = 2.0           # the tail is not shortened below this
MAX_RATE_GAIN = 0.05         # the rate is raised by 5 percent at most
LIST_ITEMS = 3               # a spoken list of more than three items goes on screen
FIGURES_PER_LINE = 2         # one figure pair per spoken line
REPEAT_SHARE = 0.6           # a sentence "says earlier words again" at this share of its content words (three or more)
NUMBER_WORDS = set('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen '
                   'seventeen eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand '
                   'million billion'.split())


def wordlist(s):
    """Spoken words: a letter or a digit of any script starts one; an apostrophe or a hyphen stays inside it."""
    return re.findall(r"[^\W_][\w'’-]*", s or '')


def sentences(s):
    """A sentence ends at . ! or ? (the narration standard's definition)."""
    return [x.strip() for x in re.split(r'(?<=[.!?])\s+', (s or '').strip()) if x.strip()]


def unspaced(text):
    """True for a line in a script written without spaces between words (tools/lang_clock.py is_unspaced): its words
    cannot be counted, so its length is taken from its characters. False when that tool is not beside this file."""
    try:
        import lang_clock as LC
        return bool(LC.is_unspaced(text))
    except Exception:
        return False


def spoken_chars(text):
    """The letters and digits of a line: what is counted where words cannot be."""
    return sum(1 for c in str(text or '') if c.isalnum())


def _key(tokens):
    """One comparable string for a run of words, whatever the tokenisation: letters and digits only, lower case."""
    return ''.join(re.sub(r'[\W_]+', '', str(t).lower()) for t in tokens)


def figures(sentence):
    """How many figures a sentence speaks: each run of number words or digits counts once ("one hundred and eighty"
    is one figure)."""
    n, run = 0, False
    toks = [t.lower() for t in re.findall(r"[^\W_]+", sentence or '')]
    for i, t in enumerate(toks):
        num = t in NUMBER_WORDS or t.isdigit()
        joiner = run and t in ('and', 'point') and i + 1 < len(toks) and (toks[i + 1] in NUMBER_WORDS or toks[i + 1].isdigit())
        if num and not run:
            n += 1
        run = num or joiner
    return n


def list_items(sentence):
    """Items of a spoken list: "A, B, C and D" has four. A list is comma-separated, closes with "and" or "or", and its
    middle items are short (five words at most); a sentence with commas but no such close is not a list (0)."""
    parts = [p for p in re.split(r',\s*', sentence or '') if p.strip()]
    if len(parts) < 2 or not re.search(r'\b(?:and|or)\b', parts[-1]) or any(len(wordlist(p)) > 5 for p in parts[1:-1]):
        return 0
    return len(parts) + (0 if re.match(r'\s*(?:and|or)\b', parts[-1]) else 1)


def plan(script, timing=None, marks=None, cap=None, tail=SB.DEFAULT_TAIL, cap_from=''):
    """→ the budget report (a dict). script: storyboard.load_script(); timing: vo/<name>_phases.json or None;
    marks: vo/<name>_words.json or None. Pure: the same inputs give the same report."""
    gap, pad = float(script.get('gap', 0.4)), float(script.get('pad', 0.0))
    measured = {}
    for p in (timing or {}).get('phases', []) if isinstance(timing, dict) else []:
        if isinstance(p, dict) and p.get('name') and isinstance(p.get('dur'), (int, float)) and not isinstance(p.get('dur'), bool):
            measured[p['name']] = float(p['dur'])
    marks = marks if isinstance(marks, dict) else {}
    voiced, per_voice = {}, {}
    for p in script['phases']:
        name, voice, w = p['name'], str(p.get('voice', '')), wordlist(p.get('text', ''))
        if name not in measured or measured[name] <= 0:
            continue
        if isinstance(marks.get(name), list):
            toks = [m.get('w', '') for m in marks[name] if isinstance(m, dict)]
            voiced[name] = _key(toks) == _key(w)
            count = len(wordlist(' '.join(str(t) for t in toks)))
        else:
            voiced[name], count = True, len(w)        # no word marks: take the text to be what was voiced
        if count:
            acc = per_voice.setdefault(voice, [0, 0.0])
            acc[0] += count; acc[1] += measured[name]
    rate = {v: a[0] / a[1] for v, a in per_voice.items() if a[1] > 0}
    rows = []
    for p in script['phases']:
        name, voice, text = p['name'], str(p.get('voice', '')), p.get('text', '')
        w, sents = wordlist(text), sentences(text)
        chars = None
        if voiced.get(name):
            sec, how = measured[name], 'measured'
        elif voice in rate:
            sec, how = len(w) / rate[voice], 'voice rate'
        elif unspaced(text):                           # no spaces between words: the line is measured in characters
            chars = spoken_chars(text)
            sec, how = chars / RATE_CPS + SENTENCE_BREAK_S * max(0, len(sents) - 1), 'assumed'
        else:
            sec, how = len(w) / RATE_WPS + SENTENCE_BREAK_S * max(0, len(sents) - 1), 'assumed'
        try:
            pause = float(p.get('pause', 0) or 0)
        except (TypeError, ValueError):                # a pause that is not a number is no pause (the generator would stop on it)
            pause = 0.0
        rows.append({'name': name, 'voice': voice, 'words': len(w), 'sentences': len(sents), 'seconds': round(sec, 3), 'how': how,
                     'pause': pause, 'text': text})
        if chars is not None:
            rows[-1]['characters'] = chars
    n = len(rows)
    speech, pauses = sum(r['seconds'] for r in rows), sum(r['pause'] for r in rows)
    gaps, pads = gap * max(0, n - 1), pad * n
    narration = speech + pauses + gaps + pads
    film = narration + tail
    rep = {'phases': [{k: v for k, v in r.items() if k != 'text'} for r in rows],
           'voices': {v: {'words_per_second': round(rate[v], 3), 'measured_words': per_voice[v][0], 'measured_seconds': round(per_voice[v][1], 3)}
                      for v in sorted(rate)},
           'assumed_voices': sorted({r['voice'] for r in rows if r['how'] == 'assumed'}),
           'gap': gap, 'pad': pad, 'speech': round(speech, 3), 'pauses': round(pauses, 3), 'gaps': round(gaps, 3), 'pads': round(pads, 3),
           'narration': round(narration, 3), 'tail': round(float(tail), 3), 'film': round(film, 3), 'words': sum(r['words'] for r in rows),
           'cap': cap, 'cap_from': cap_from, 'headroom': None, 'over': False, 'cuts': None}
    if cap:
        rep['headroom'] = round(cap - film, 3)
        rep['over'] = film > cap + 0.05
        if rep['over']:
            rep['cuts'] = _cuts(rows, gap, pad, float(tail), speech, film - cap)
    return rep


def _cuts(rows, gap, pad, tail, speech, need):
    """The four steps of the fit order, each with what it saves in seconds."""
    n = len(rows)
    merges = []
    if gap + pad > 0:
        for a, b in zip(rows, rows[1:]):
            if a['voice'] == b['voice'] and a['pause'] <= 0:
                merges.append({'phases': [a['name'], b['name']], 'voice': a['voice'], 'saves': round(gap + pad, 3)})
    lines, earlier = [], ''
    for r in rows:
        sents = sentences(r['text'])
        for i, s in enumerate(sents):
            w = len(wordlist(s))
            if len(sents) == 1:
                saves = r['seconds'] + r['pause'] + pad + (gap if n > 1 else 0)
            else:
                saves = r['seconds'] * w / max(1, r['words'])
            cw = [x for x in SB.norm(s).split() if x not in SB.STOP and len(x) > 3]
            before = set(SB.norm(earlier).split())
            again = len(cw) >= 3 and sum(1 for x in cw if x in before) / float(len(cw)) >= REPEAT_SHARE
            lines.append({'phase': r['name'], 'sentence': i + 1, 'of': len(sents), 'words': w, 'saves': round(saves, 3),
                          'repeats': again, 'items': list_items(s), 'figures': figures(s), 'text': s})
            earlier += ' ' + s
    again = sorted([x for x in lines if x['repeats']], key=lambda x: -x['saves'])
    rest = [x for x in lines if not x['repeats']]
    enough = sorted([x for x in rest if x['saves'] >= need], key=lambda x: x['saves'])
    longest = sorted([x for x in rest if x['saves'] < need], key=lambda x: -x['saves'])
    cut = (again + enough + longest)[:6]
    screen = [x for x in lines if x['items'] > LIST_ITEMS or x['figures'] > FIGURES_PER_LINE]
    pause_rows = [{'phase': r['name'], 'from': r['pause'], 'to': PAUSE_FLOOR_S, 'saves': round(r['pause'] - PAUSE_FLOOR_S, 3)}
                  for r in rows if r['pause'] > PAUSE_FLOOR_S + 1e-9]
    gap_saves = round(max(0.0, gap - GAP_FLOOR_S) * max(0, n - 1), 3)
    tail_saves = round(max(0.0, tail - TAIL_FLOOR_S), 3)
    quiet = round(sum(p['saves'] for p in pause_rows) + gap_saves + tail_saves, 3)
    faster = round(speech * (1 - 1 / (1 + MAX_RATE_GAIN)), 3)
    merged = round(sum(m['saves'] for m in merges), 3)
    return {'need': round(need, 3), 'merge': merges, 'merge_saves': merged, 'cut': cut, 'screen': screen,
            'pauses': pause_rows, 'gap': {'from': gap, 'to': min(gap, GAP_FLOOR_S), 'saves': gap_saves},
            'tail': {'from': tail, 'to': min(tail, TAIL_FLOOR_S), 'saves': tail_saves}, 'quiet_saves': quiet,
            'rate': {'gain_percent': int(round(MAX_RATE_GAIN * 100)), 'saves': faster},
            'bounded_saves': round(quiet + faster, 3), 'must_cut': round(max(0.0, need - merged - quiet - faster), 3)}


def render(rep, name='film'):
    """The report as plain lines."""
    L = ['BUDGET  %s  (%d phases, %d words)' % (name, len(rep['phases']), rep['words'])]
    for v, d in rep['voices'].items():
        L.append('  voice %-10s %.2f words/s, measured on %d words in %.1f s' % (v, d['words_per_second'], d['measured_words'], d['measured_seconds']))
    for v in rep['assumed_voices']:
        L.append('  voice %-10s no timing yet: %.1f words/s + %.2f s per sentence break (assumed)' % (v, RATE_WPS, SENTENCE_BREAK_S))
    L.append('  %-12s %-10s %5s %4s %8s  %-10s %s' % ('phase', 'voice', 'words', 'sent', 'seconds', 'from', 'pause'))
    for r in rep['phases']:
        L.append('  %-12s %-10s %5d %4d %8.2f  %-10s %s' % (r['name'][:12], r['voice'][:10], r['words'], r['sentences'], r['seconds'], r['how'],
                                                           ('%.2f' % r['pause']) if r['pause'] else '')
                 + (('   %d characters at %.1f a second (a script written without spaces)' % (r['characters'], RATE_CPS)) if r.get('characters') else ''))
    L.append('  speech %.1f s + pauses %.1f s + gaps %.1f s + pads %.1f s = narration %.1f s; tail %.1f s; film %.1f s'
             % (rep['speech'], rep['pauses'], rep['gaps'], rep['pads'], rep['narration'], rep['tail'], rep['film']))
    if not rep['cap']:
        L.append('  no max_length_s in film.json or BRIEF.md - nothing to hold the film to (pass --cap SECONDS to try one)')
        return L
    src = (' (%s)' % rep['cap_from']) if rep['cap_from'] else ''
    if not rep['over']:
        L.append('  cap %g s%s: the film fits, headroom %.1f s' % (rep['cap'], src, rep['headroom']))
        return L
    c = rep['cuts']
    L.append('  cap %g s%s: OVER by %.1f s. Fit it in this order (references/narration-writing.md):' % (rep['cap'], src, c['need']))
    L.append('  1 cut or merge lines')
    for m in c['merge']:
        L.append('      merge  %s + %s (both %s): saves %.2f s and loses no word; re-point the cues of the second phase'
                 % (m['phases'][0], m['phases'][1], m['voice'], m['saves']))
    for x in c['cut']:
        L.append('      cut    %s, sentence %d of %d: saves %.1f s%s  "%s"' % (x['phase'], x['sentence'], x['of'], x['saves'],
                                                                             ' (says earlier words again)' if x['repeats'] else '', _clip(x['text'])))
    L.append('  2 move a line to the screen')
    for x in c['screen']:
        why = ('lists %d things' % x['items']) if x['items'] > LIST_ITEMS else ('speaks %d figures' % x['figures'])
        L.append('      screen %s, sentence %d: %s, saves %.1f s  "%s"' % (x['phase'], x['sentence'], why, x['saves'], _clip(x['text'])))
    if not c['screen']:
        L.append('      no sentence lists more than %d things or speaks more than %d figures' % (LIST_ITEMS, FIGURES_PER_LINE))
    L.append('  3 shorten pauses and the tail: at most %.1f s' % c['quiet_saves'])
    for p in c['pauses']:
        L.append('      pause after %s %.2f -> %.2f s: saves %.2f s' % (p['phase'], p['from'], p['to'], p['saves']))
    if c['gap']['saves']:
        L.append('      gap %.2f -> %.2f s between phases: saves %.2f s' % (c['gap']['from'], c['gap']['to'], c['gap']['saves']))
    if c['tail']['saves']:
        L.append('      tail %.1f -> %.1f s: saves %.2f s' % (c['tail']['from'], c['tail']['to'], c['tail']['saves']))
    L.append('  4 raise the rate by %d percent at most: saves %.1f s' % (c['rate']['gain_percent'], c['rate']['saves']))
    if c['must_cut'] > 0:
        L.append('  Merging, steps 3 and 4 together take %.1f s of the %.1f s. At least %.1f s of lines has to be cut or moved to the screen.'
                 % (c['merge_saves'] + c['bounded_saves'], c['need'], c['must_cut']))
    else:
        L.append('  Merging, steps 3 and 4 together could take the whole %.1f s (%.1f s available). Cut or move a line first all the '
                 'same: shorter pauses and a faster voice take their time from the picture.' % (c['need'], c['merge_saves'] + c['bounded_saves']))
    return L


def _clip(s, n=64):
    s = ' '.join(s.split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '…'


# ------------------------------------------------------------------------------------------------ CLI
def _load(path):
    """The parsed JSON file, or None when it is absent or cannot be read (the budget then runs without it)."""
    if path and os.path.exists(path):
        try:
            with open(path, encoding='utf-8') as fh:
                return json.load(fh)
        except (OSError, ValueError):
            return None
    return None


def _opt(args, flag, default=None):
    if flag in args:
        i = args.index(flag)
        return args[i + 1] if i + 1 < len(args) else default
    return default


def _seconds(v):
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def project_cap(project, film):
    """(cap, where it comes from): film.json max_length_s, else BRIEF.md max_length_s, else (None, '')."""
    v = SB.positive_seconds((film or {}).get('max_length_s'))
    if v is not None:
        return v, 'film.json'
    bp = os.path.join(project, 'BRIEF.md')
    if os.path.exists(bp):
        try:
            import brief as BR
            with open(bp, encoding='utf-8') as fh:
                n = BR._num(BR.parse(fh.read())['fields'].get('max_length_s'))
            if n:
                return float(n), 'BRIEF.md'
        except Exception:
            pass
    return None, ''


def main(argv):
    if '--selftest' in argv:
        return selftest()
    known = ('--project', '--name', '--script', '--cap', '--tail', '--json')
    bad = [a for a in argv if a.startswith('--') and a not in known]
    if bad or '--help' in argv or '-h' in argv:
        print(__doc__)
        if bad:
            print('budget: unknown option %s' % ' '.join(bad))
        return 2
    project = os.path.abspath(_opt(argv, '--project', '.'))
    fp = os.path.join(project, 'film.json')
    film = _load(fp)
    if os.path.exists(fp) and not isinstance(film, dict):      # a film.json that cannot be read is not "no cap"
        print('budget: film.json in %s is not a JSON object — the cap and the film name are read from it' % project)
        return 2
    film = film or {}
    if film.get('max_length_s') is not None and SB.positive_seconds(film['max_length_s']) is None and '--cap' not in argv:
        print('budget: film.json max_length_s %s is not a positive number of seconds — write the number, without quotes'
              % json.dumps(film['max_length_s'], ensure_ascii=False)[:40])
        return 2
    name = _opt(argv, '--name', film.get('name', 'film'))
    spath = None
    if '--script' in argv:                                     # a second-language cut kept in its own script file
        given = _opt(argv, '--script')
        if not given or given.startswith('--'):
            print('budget: --script takes a script file of the project, for example vo_script_ja.py'); return 2
        spath = given if os.path.isabs(given) else os.path.join(project, given)
    script, why = SB.load_script(project, name, spath)
    if script is None:
        sname = os.path.basename(spath) if spath else 'vo_script.py'
        print('budget: %s in %s — the budget is taken from the SCENES narration of %s' % (why.replace('vo_script.py', sname), project, sname))
        return 2
    cap, cap_from = project_cap(project, film)
    if '--cap' in argv:
        cap, cap_from = _seconds(_opt(argv, '--cap')), '--cap'
        if cap is None:
            print('budget: --cap takes a positive number of seconds'); return 2
    tail = SB.film_tail(project, film)
    if '--tail' in argv:
        try:
            tail = float(_opt(argv, '--tail'))
        except (TypeError, ValueError):
            print('budget: --tail takes a number of seconds'); return 2
        if tail < 0:
            print('budget: --tail takes a number of seconds'); return 2
    rep = plan(script, timing=_load(os.path.join(project, 'vo', name + '_phases.json')),
               marks=_load(os.path.join(project, 'vo', name + '_words.json')), cap=cap, tail=tail, cap_from=cap_from)
    if '--json' in argv:
        print(json.dumps(rep, indent=1, ensure_ascii=False))
    else:
        print('\n'.join(render(rep, name)))
    return 1 if rep['over'] else 0


# ------------------------------------------------------------------------------------------------ selftest
def selftest():
    import contextlib, io, shutil, tempfile
    ok = True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', label)); ok = ok and bool(cond)

    def near(a, b, tol=0.005):
        return abs(a - b) <= tol

    def ph(name, voice, text, **kw):
        return dict({'name': name, 'voice': voice, 'text': text}, **kw)

    # a fictional script: 24 + 12 + 12 + 19 words
    A = 'Every Monday the operations lead at Acme asks which regions missed their target. The answer takes a full day to come back to her.'
    B = 'My notebook loads the orders and counts the late ones by region.'
    C = 'My notebook loads the orders and counts the late deliveries again here.'
    D = 'The console shows four things: the orders, the late deliveries, the regions, and the target for each of them.'
    script = {'gap': 0.4, 'pad': 0.1, 'phases': [ph('hook', 'narrator', A), ph('nb', 'analyst', B, pause=1.2), ph('nb2', 'analyst', C),
                                                ph('list', 'narrator', D)]}
    t([len(wordlist(x)) for x in (A, B, C, D)] == [24, 12, 12, 19] and len(sentences(A)) == 2,
      'counting: 24, 12, 12 and 19 words; two sentences in the first phase')
    t(len(wordlist('Ελληνικά δύο λέξεις')) == 3 and len(wordlist("the team's on-time rate")) == 4,
      'counting: words of any script count; an apostrophe or a hyphen stays inside its word')

    # ---- no timing: 2.4 words a second plus 0.35 s per sentence break
    r = plan(script)
    rows = {x['name']: x for x in r['phases']}
    t(near(rows['hook']['seconds'], 24 / 2.4 + 0.35) and near(rows['nb']['seconds'], 5.0) and rows['hook']['how'] == 'assumed',
      'no timing: 24 words in two sentences = 10.35 s, 12 words in one = 5.00 s')
    t(near(r['speech'], 10.35 + 5.0 + 5.0 + 19 / 2.4) and near(r['pauses'], 1.2) and near(r['gaps'], 1.2) and near(r['pads'], 0.4)
      and near(r['narration'], r['speech'] + 2.8) and near(r['film'], r['narration'] + 3.6),
      'clock: speech + pauses 1.2 + three gaps 1.2 + four pads 0.4 = narration; + 3.6 s tail = film %.2f s' % r['film'])
    t(r['cap'] is None and r['headroom'] is None and not r['over'] and r['cuts'] is None and any('no max_length_s' in x for x in render(r)),
      'no cap: the estimate is printed and nothing is checked')

    # ---- measured timing: unchanged phases keep their duration, a changed line follows its voice, a new voice is assumed
    timing = {'total': 0, 'phases': [{'name': 'hook', 'start': 0.1, 'dur': 9.0}, {'name': 'nb', 'start': 9.6, 'dur': 4.0},
                                     {'name': 'nb2', 'start': 14.0, 'dur': 4.0}]}
    marks = {'hook': [{'t': i * 0.3, 'w': w} for i, w in enumerate(A.split())],
             'nb': [{'t': i * 0.3, 'w': w} for i, w in enumerate(B.split())],
             'nb2': [{'t': i * 0.3, 'w': w} for i, w in enumerate('My notebook loads the orders and counts them.'.split())]}
    m = plan(script, timing=timing, marks=marks)
    mrows = {x['name']: x for x in m['phases']}
    t(mrows['hook']['how'] == 'measured' and near(mrows['hook']['seconds'], 9.0) and mrows['nb']['how'] == 'measured' and near(mrows['nb']['seconds'], 4.0),
      'timing: a phase whose words were voiced keeps its measured 9.00 s and 4.00 s')
    t(mrows['nb2']['how'] == 'voice rate' and near(m['voices']['analyst']['words_per_second'], (12 + 8) / 8.0, 0.001)
      and near(mrows['nb2']['seconds'], 12 / 2.5), 'timing: a rewritten line is re-estimated from its voice: 20 words in 8 s = 2.50 words/s, so 12 words = 4.80 s')
    t(mrows['list']['how'] == 'voice rate' and near(m['voices']['narrator']['words_per_second'], 24 / 9.0, 0.001),
      'timing: a new line by a measured voice uses that voice (narrator 2.67 words/s)')
    solo = plan({'gap': 0.4, 'pad': 0.0, 'phases': [ph('hook', 'narrator', A), ph('q', 'lead', B)]}, timing=timing, marks=marks)
    t({x['name']: x['how'] for x in solo['phases']} == {'hook': 'measured', 'q': 'assumed'} and solo['assumed_voices'] == ['lead'],
      'timing: a voice with no measured phase falls back to 2.4 words/s')
    nomarks = plan(script, timing=timing)
    t({x['name']: x['how'] for x in nomarks['phases']}['nb2'] == 'measured', 'timing without word marks: the text is taken to be what was voiced')
    odd = plan(script, timing={'phases': [{'name': 'hook'}, {'name': 'nb', 'dur': 'long'}, 'x']}, marks={'hook': 'x', 'nb': None})
    t({x['how'] for x in odd['phases']} == {'assumed'} and near(odd['film'], r['film']), 'a timing file with missing or wrong fields is ignored, not a crash')
    ja = '毎週月曜日に、担当者は遅れた地域を尋ねます。'      # a line in a script written without spaces
    if unspaced(ja):
        jr = plan({'gap': 0.4, 'pad': 0.0, 'phases': [ph('a', 'narrator', ja), ph('b', 'narrator', B)]})
        ja_row, en_row = jr['phases']
        t(ja_row['characters'] == spoken_chars(ja) == 20 and near(ja_row['seconds'], 20 / RATE_CPS) and 'characters' not in en_row and near(en_row['seconds'], 5.0)
          and '20 characters at 5.5 a second' in '\n'.join(render(jr)) and not any('characters' in x for x in r['phases']),
          'no timing, a line written without spaces: 20 characters at 5.5 a second = %.2f s, not one "word"; a spaced line is counted in words as before' % ja_row['seconds'])
    else:
        print('  note  tools/lang_clock.py is not beside this file: a line written without spaces is counted in words')

    # ---- under the cap, at the cap, over the cap
    film = r['film']
    under = plan(script, cap=round(film + 5, 3))
    edge = plan(script, cap=round(film, 3))
    over = plan(script, cap=round(film - 6, 3), cap_from='film.json')
    t(not under['over'] and near(under['headroom'], 5.0) and not edge['over'] and edge['cuts'] is None,
      'cap: 5 s of headroom passes; a film exactly at its cap passes')
    c = over['cuts']
    t(over['over'] and near(c['need'], 6.0) and near(over['headroom'], -6.0), 'cap: 6 s over is reported as over by 6.0 s')
    t(c['merge'] == [] or all(x['phases'] != ['nb', 'nb2'] for x in c['merge']),
      'fit 1: two phases of one voice with a declared pause between them are not offered as a merge')
    script2 = {'gap': 0.4, 'pad': 0.1, 'phases': [ph('hook', 'narrator', A), ph('nb', 'analyst', B), ph('nb2', 'analyst', C, pause=1.2),
                                                 ph('list', 'narrator', D)]}
    over2 = plan(script2, cap=round(film - 6, 3))
    c2 = over2['cuts']
    t(c2['merge'] == [{'phases': ['nb', 'nb2'], 'voice': 'analyst', 'saves': 0.5}], 'fit 1: neighbouring phases of one voice merge and save gap + pad = 0.50 s')
    first = c2['cut'][0]
    t(first['phase'] == 'nb2' and first['repeats'] and not any(x['repeats'] for x in c2['cut'][1:]),
      'fit 1: the sentence that says earlier words again is the first cut offered; no other sentence is marked')
    c5 = plan(script2, cap=round(film - 5, 3))['cuts']['cut']
    t([x['phase'] for x in c5] == ['nb2', 'nb', 'hook', 'list', 'hook'] and c5[1]['saves'] >= 5.0 > c5[4]['saves'],
      'fit 1: then the sentences that close a 5 s overrun alone, shortest first (%.1f, %.1f, %.1f s), then the rest'
      % (c5[1]['saves'], c5[2]['saves'], c5[3]['saves']))
    t([(x['phase'], x['items']) for x in c2['screen']] == [('list', 4)], 'fit 2: the sentence that lists four things goes to the screen; no other does')
    t(list_items('the orders, the regions and the target') == 3 and list_items('the orders, the late ones, and the target') == 3
      and list_items('orders, regions, carriers and depots') == 4
      and list_items('On Monday, when the review starts, the lead, who runs six regions, knows the answer.') == 0
      and figures('one hundred and eighty one thousand against nineteen thousand two hundred') == 2
      and figures('As planned one hundred, protect ninety, optimised nineteen.') == 3 and figures('The console answers the lead.') == 0,
      'fit 2: three items or two figures stay spoken; four items or three figures go on screen; clauses with commas are not a list')
    t(c2['pauses'] == [{'phase': 'nb2', 'from': 1.2, 'to': 0.3, 'saves': 0.9}] and near(c2['gap']['saves'], 0.2 * 3)
      and near(c2['tail']['saves'], 1.6) and near(c2['quiet_saves'], 0.9 + 0.6 + 1.6),
      'fit 3: pause 1.2 -> 0.3 s, gap 0.4 -> 0.2 s over three gaps, tail 3.6 -> 2.0 s: 3.10 s at most')
    t(near(c2['rate']['saves'], over2['speech'] * (1 - 1 / 1.05)) and c2['rate']['gain_percent'] == 5,
      'fit 4: five percent faster saves %.2f s of %.1f s of speech' % (c2['rate']['saves'], over2['speech']))
    far, small = plan(script2, cap=20.0), plan(script2, cap=round(film - 3, 3))
    t(far['cuts']['must_cut'] > 0 and near(far['cuts']['must_cut'], far['cuts']['need'] - far['cuts']['merge_saves'] - far['cuts']['bounded_saves'])
      and small['cuts']['must_cut'] == 0 and 'has to be cut' in '\n'.join(render(far)) and 'could take the whole' in '\n'.join(render(small)),
      'fit: a large overrun says how many seconds of lines must go (%.1f s); a 3 s overrun says the bounded steps could cover it'
      % far['cuts']['must_cut'])
    text = '\n'.join(render(over2))
    order = [text.index(x) for x in ('1 cut or merge lines', '2 move a line to the screen', '3 shorten pauses and the tail', '4 raise the rate')]
    t(order == sorted(order) and 'OVER by 6.0 s' in text and 'says earlier words again' in text, 'report: the four steps are printed in the fit order')
    tight = plan({'gap': 0.2, 'pad': 0.0, 'phases': [ph('a', 'narrator', B)]}, cap=3.0, tail=2.0)
    t(tight['over'] and tight['cuts']['quiet_saves'] == 0 and tight['cuts']['merge'] == [] and tight['cuts']['screen'] == [],
      'floors: a gap of 0.2 s, a tail of 2.0 s and no pause leave nothing to shorten')

    # ---- the command line, in a temporary project that is deleted afterwards
    tmp = tempfile.mkdtemp(prefix='budget_')
    try:
        def cli(args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(args + ['--project', tmp])
            return rc, buf.getvalue()

        rc, out = cli([])
        t(rc == 2 and 'no vo_script.py' in out, 'cli: a project without vo_script.py is a usage error (exit 2)')
        with open(os.path.join(tmp, 'vo_script.py'), 'w', encoding='utf-8') as fh:
            fh.write('VOICES = {"narrator": ("voice-a", "+0%%"), "analyst": ("voice-b", "+0%%")}\nSCENES = {"film": %r}\nPLACED = {}\n' % script2)
        before = sorted(os.listdir(tmp))
        rc, out = cli([])
        t(rc == 0 and 'no max_length_s' in out, 'cli: no cap anywhere passes with a note (exit 0)')
        json.dump({'name': 'film', 'max_length_s': 60}, open(os.path.join(tmp, 'film.json'), 'w'))
        rc, out = cli([])
        t(rc == 0 and 'cap 60 s (film.json): the film fits' in out, 'cli: film.json max_length_s 60 fits (exit 0)')
        rc, out = cli(['--cap', '30'])
        t(rc == 1 and 'cap 30 s (--cap): OVER by' in out, 'cli: --cap 30 is over (exit 1)')
        rc, out = cli(['--cap', '30', '--json'])
        t(rc == 1 and json.loads(out)['cuts']['merge'][0]['phases'] == ['nb', 'nb2'], 'cli --json: the same report as data')
        json.dump({'name': 'film', 'max_length_s': '30'}, open(os.path.join(tmp, 'film.json'), 'w'))
        rc, out = cli([])
        rc1, out1 = cli(['--cap', '60'])
        with open(os.path.join(tmp, 'film.json'), 'w') as fh:
            fh.write('{"name": "film", "max_length_s": 3')
        rc2, out2 = cli([])
        t(rc == 2 and 'film.json max_length_s "30" is not a positive number of seconds' in out and rc1 == 0 and 'cap 60 s (--cap)' in out1
          and rc2 == 2 and 'is not a JSON object' in out2,
          'cli: a cap written as a string, or a film.json that cannot be parsed, is a usage error (exit 2), never "no cap"; --cap still tries one')
        json.dump({'name': 'film'}, open(os.path.join(tmp, 'film.json'), 'w'))
        with open(os.path.join(tmp, 'BRIEF.md'), 'w', encoding='utf-8') as fh:
            fh.write('---\nname: film\ngenre: proof\nmax_length_s: 34\n---\n')
        rc, out = cli([])
        t(rc == 1 and 'cap 34 s (BRIEF.md): OVER by' in out, 'cli: without film.json max_length_s the brief\'s cap is used')
        os.remove(os.path.join(tmp, 'BRIEF.md'))
        t(SB.film_tail(tmp, {}) == 3.6 and SB.film_tail(tmp, {'tail': 2.5}) == 3.6,
          'tail: 3.6 s by default; film.json "tail" is not read while the build does not read it')
        with open(os.path.join(tmp, 'build_film.py'), 'w', encoding='utf-8') as fh:
            fh.write('TAIL = 1.8        # a project that shortened its tail\n')
        rc, out = cli(['--cap', '60'])
        t(SB.film_tail(tmp, {'tail': 2.5}) == 1.8 and 'tail 1.8 s' in out, 'tail: the number after TAIL = in the project\'s build_film.py is read')
        with open(os.path.join(tmp, 'build_film.py'), 'w', encoding='utf-8') as fh:
            fh.write("C = {}\nTAIL = float(C.get('tail', 3.6))\n")
        t(SB.film_tail(tmp, {'tail': 2.5}) == 2.5 and SB.film_tail(tmp, {}) == 3.6 and SB.film_tail(tmp, {'tail': 'long'}) == 3.6,
          'tail: a build that takes TAIL from film.json gets film.json "tail", else the build\'s own default')
        rc, out = cli(['--cap', '60', '--tail', '4'])
        t(rc == 0 and 'tail 4.0 s' in out, 'cli: --tail overrides it')
        rc, out = cli(['--name', 'opener'])
        rc2, out2 = cli(['--cap', 'soon'])
        rc3, out3 = cli(['--speed', '2'])
        t(rc == 2 and 'SCENES["opener"]' in out and rc2 == 2 and rc3 == 2 and 'unknown option --speed' in out3,
          'cli: an unknown scene, a cap that is not a number and an unknown option are usage errors (exit 2)')
        with open(os.path.join(tmp, 'vo_script_ja.py'), 'w', encoding='utf-8') as fh:
            fh.write('VOICES = {"narrator": ("voice-ja", "+0%%")}\nSCENES = {"film_ja": {"gap": 0.4, "phases": [{"name": "hook", "voice": "narrator", "text": %r}]}}\nPLACED = {}\n' % ja)
        rc, out = cli(['--script', 'vo_script_ja.py', '--name', 'film_ja', '--cap', '60'])
        rc2, out2 = cli(['--script', 'vo_script_de.py', '--name', 'film_de'])
        rc3, out3 = cli(['--script', 'vo_script_ja.py'])
        t(rc == 0 and 'BUDGET  film_ja  (1 phases' in out and rc2 == 2 and 'no vo_script_de.py' in out2 and rc3 == 2 and 'vo_script_ja.py has no SCENES["film"]' in out3,
          'cli: --script reads a second-language cut kept in its own file; a file that is not there, or a scene it does not hold, is a usage error that names the file')
        os.remove(os.path.join(tmp, 'vo_script_ja.py'))
        os.remove(os.path.join(tmp, 'build_film.py')); os.remove(os.path.join(tmp, 'film.json'))
        t(sorted(os.listdir(tmp)) == before, 'the tool wrote nothing into the project (no report file, no bytecode folder)')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nbudget.py selftest: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
