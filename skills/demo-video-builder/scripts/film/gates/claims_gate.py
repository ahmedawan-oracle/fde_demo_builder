# -*- coding: utf-8 -*-
"""claims_gate.py - every figure the film speaks or shows is a listed, sourced claim.  (qa_film.py plug-in, v5.3)

The built-in `claims traced` gate checks one direction: every phrase somebody listed is spoken and has a source. This
module checks the other one: everything the film says or shows is listed.

The four rows run when claims.json uses a v5.3 key: "numbers", "words" or "not_claims" at the top, or "status",
"zero_point", "runs", "range", "shown_run", "conditions", "basis", "source_url" or "quoted_words" on an entry. A
claims.json without any of them passes every row with "not configured - skipped", so a 5.2 project behaves as before.

  claims listed    every number, in digits or in words, in the narration, the captions and the authored on-screen text is
                   covered by claims.json: it sits inside a claim phrase, a "numbers", "words" or "not_claims" wording, or
                   it equals a "values" entry (its value, runs or range) or a listed bare figure. "forty", "40" and "40.0"
                   are one figure; "B2B", "v2" and "Q3" are names; a caption is covered by what covers its spoken line.
  claims sourced   every "numbers" entry is found again at its "file" and "line" ("contains" is on that line); every
                   "words" entry has a "source" (or a file and line); an entry with "basis": "public-source" has
                   "source_url" and "quoted_words", one with "customer-stated" has "quoted_words". WARN when the listed
                   figure is not among the cited words, when a cited file lies outside the project, when the cited
                   file is the film's own script or scene, and when a "values" entry has no source.
  absolutes        a claim to stand above everything else - best, fastest, the most ..., guarantee, zero, instantly, in
                   real time, in seconds, one hundred percent, "first" where it claims to be ahead of everybody ("the
                   world's first", "the first to", "the first platform to") and "only" where it claims to be the one
                   of its kind ("the only", "Only Acme ...") - spoken or shown, sits inside a claim phrase, a "words"
                   or a "numbers" wording that has a source, a glossary name or the film's own label tag. Outside
                   one it FAILS the row. "not_claims" does not cover an absolute, and neither does a listed wording
                   that is the absolute word alone.
                   A sweeping word - every, all, never, always, nobody, nothing - outside a sourced wording is a
                   WARNING that names its line, because only a person can tell a claim about the world from a
                   statement of scope the film shows ("every plan is approved by the duty manager", "every
                   Monday"). A sourced wording clears it. qa.json "absolutes": {"sweeping": "fail"} is the strict
                   reading: such a word then fails the row like every other absolute.
                   Not counted: "first" as an ordinal or an adverb ("the first alert", "what do I check first?"),
                   "only" as a limit ("it only reads"), "zero" as a digit of a spoken number ("dock zero nine"),
                   "all" before a count ("all seven systems"), a figure above one hundred percent ("two hundred
                   percent") and idioms ("at all", "best practice", "all week").
                   The word lists (ABSOLUTES, ABSOLUTE_IDIOMS, SWEEPING) and the switch (sweeping_mode) live in
                   tools/wording_sheet.py; this gate takes both from there.
  latency sourced  a "values" entry with a time unit (ms, s, min, h, days ...) has a "status" (measured | chosen |
                   modelled | illustrative) and a "zero_point"; a measured one also has "runs", "range" and "shown_run",
                   its value lies inside its range, and one run has no spread. WARN when it gives no "conditions".

The reading and the checks live in tools/wording_sheet.py; `python tools/wording_sheet.py` prints the same findings
before the render. On-screen text is read from the authored sources, not from the rendered frame: text a script
builds while it runs and text inside recorded footage are not seen (references/claims-and-wording.md).

Reads: qa.json "claims" (default claims.json), "authored" and "absolutes"; film.json "name", "scene", "captions", "output".

    python gates/claims_gate.py --selftest        synthetic projects in a temporary folder, no render, no browser
    python gates/claims_gate.py <project>         exit 1 when a row fails
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['claims listed', 'claims sourced', 'absolutes', 'latency sourced']
V53_TOP = ('numbers', 'words', 'not_claims')
V53_ENTRY = ('status', 'zero_point', 'runs', 'range', 'shown_run', 'conditions', 'basis', 'source_url', 'quoted_words')


def _tool(project):
    """tools/wording_sheet.py beside this gate, or the project's copy."""
    for d in (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'wording_sheet.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('wording_sheet')
    raise ImportError('tools/wording_sheet.py not found')


def _uses_v53(ctx):
    """Does claims.json use a v5.3 key? Only asked when the tool cannot be loaded."""
    project = ctx.get('project') or '.'
    path = ctx.get('claims_json') or os.path.join(project, (ctx.get('qa') or {}).get('claims') or 'claims.json')
    try:
        doc = json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        return False
    if not isinstance(doc, dict):
        return False
    entries = [v for v in (doc.get('values') or {}).values()] + list(doc.get('claims') or [])
    return any(k in doc for k in V53_TOP) or any(isinstance(e, dict) and any(k in e for k in V53_ENTRY) for e in entries)


def run(ctx):
    project = ctx.get('project') or '.'
    try:
        WS = _tool(project)
    except ImportError as e:
        if not _uses_v53(ctx):
            return [(n, True, 'not configured - skipped') for n in GATE_NAMES]
        return [(n, False, str(e)) for n in GATE_NAMES]
    try:
        return WS.claims_rows(project, ctx)
    except Exception as e:                                       # a broken gate is a failed gate, one row per name
        return [(n, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])) for n in GATE_NAMES]


# ------------------------------------------------------------------------------------------------ selftest
VO = '''SCENES = {"film": {"gap": 0.4, "phases": [
    {"name": "hook", "voice": "narrator", "text": "Every Monday, the operations lead at Acme asks which regions ran late."},
    {"name": "nb", "voice": "analyst", "text": "%(nb)s",
     "caption": "%(cap)s"},
    {"name": "wait", "voice": "narrator", "text": "The answer came back in forty seconds, and that is not at all slow."},
]}}
PLACED = {}
'''
NB = 'The notebook counts forty-one late orders. Three regions are over target.'
CAP = 'The notebook counts 41 late orders. 3 regions are over target.'
HTML = '<!doctype html><html><head><title>film 9</title></head><body><div class="cap">Acme Console</div><script src="shots.js"></script></body></html>\n'
SHOTS = "window.FILM = { kpiLabel: 'regions over target', kpiSub: 'Part 3 \\u00b7 synthetic data', big: '41', note: 'All regions'%s };\n"
CLAIMS = {
    'claims': [{'phrase': 'Three regions are over target', 'source': 'notebook Part 3 output'},
               {'phrase': 'Every Monday, the operations lead at Acme asks which regions ran late', 'source': 'the premise in BRIEF.md; Acme is fictional'}],
    'values': {'regions_over_target': {'value': 3, 'unit': '', 'source': 'notebook Part 3 output'},
               'on_time': {'value': 92, 'unit': '%', 'source': 'notebook Part 2 output'},
               'answer_wait': {'value': 40, 'unit': 's', 'source': 'runs/take2.log line 3', 'status': 'measured', 'zero_point': 'the send click',
                               'runs': 3, 'range': [38, 47], 'shown_run': 'take2', 'conditions': 'a script typed the question'}},
    'numbers': [{'text': '41', 'file': 'runs/notebook.txt', 'line': 2, 'contains': 'late orders: 41'}],
    'words': [{'text': 'All regions', 'source': 'the filter label of the recorded notebook'}],
    'not_claims': ['Part 3'],
}
NOTEBOOK = 'filter: All regions\nlate orders: 41\nreopened: 42\n'


def _write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text if isinstance(text, str) else json.dumps(text, indent=1))


def _project(root, claims=CLAIMS, nb=NB, cap=CAP, shots_extra='', notebook=NOTEBOOK):
    _write(root, 'vo_script.py', VO % {'nb': nb, 'cap': cap})
    _write(root, 'scenes/film.html', HTML)
    _write(root, 'scenes/shots.js', SHOTS % shots_extra)
    _write(root, 'film.json', {'name': 'film', 'scene': 'scenes/film.html'})
    _write(root, 'qa.json', {'claims': 'claims.json'})
    if claims is not None:
        _write(root, 'claims.json', claims)
    elif os.path.exists(os.path.join(root, 'claims.json')):
        os.remove(os.path.join(root, 'claims.json'))
    if notebook is not None:
        _write(root, 'runs/notebook.txt', notebook)
    elif os.path.exists(os.path.join(root, 'runs', 'notebook.txt')):
        os.remove(os.path.join(root, 'runs', 'notebook.txt'))


def selftest():
    import copy
    import importlib.util
    import shutil
    import tempfile
    import time
    t0 = time.time()
    ok = [True]
    tmp = tempfile.mkdtemp(prefix='claims_gate_')

    def t(cond, label, detail=''):
        ok[0] = ok[0] and bool(cond)
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:150]) if detail and not cond else ''))

    def rows(qa=None, **kw):
        _project(tmp, **kw)
        ctx = {'project': tmp, 'cfg': {'name': 'film', 'scene': 'scenes/film.html'}, 'qa': dict({'claims': 'claims.json'}, **(qa or {})), 'name': 'film',
               'claims_json': os.path.join(tmp, 'claims.json'), 'timeline': {}}
        out = run(ctx)
        return {n: (o, d) for n, o, d in out}, [n for n, _, _ in out]
    strict = {'absolutes': {'sweeping': 'fail'}}                 # the strict reading: a sweeping word fails like every other absolute

    def edit(fn):
        c = copy.deepcopy(CLAIMS)
        fn(c)
        return c
    try:
        R, names = rows()
        t(names == GATE_NAMES and all(len(n) <= 18 for n in GATE_NAMES), 'one row per name, in order, each name 18 characters or fewer')
        t(all(o for o, _ in R.values()) and not any('warn:' in d for _, d in R.values()), 'an honest film passes all four rows with no warning', R)
        t(R['claims listed'][1] == '7 numbers in 3 phases, 1 caption rows, 5 on-screen strings, each one listed', 'claims listed says what it read', R['claims listed'][1])

        # ---- claims listed: a spoken number nobody listed, and the five ways to list it
        R, _ = rows(nb=NB.replace('forty-one', 'forty-two'))
        t(not R['claims listed'][0] and '"forty-two" in nb#1' in R['claims listed'][1] and R['claims sourced'][0] and R['absolutes'][0],
          'a spoken number that is not listed fails claims listed, and only that row', R['claims listed'][1])
        for label, fn in [('a claim phrase', lambda c: c['claims'].append({'phrase': 'counts forty-two late orders', 'source': 'notebook Part 1'})),
                          ('a values entry', lambda c: c['values'].update(reopened={'value': 42, 'unit': '', 'source': 'notebook'})),
                          ('a numbers entry', lambda c: c['numbers'].append({'text': '42', 'file': 'runs/notebook.txt', 'line': 3, 'contains': 'reopened: 42'})),
                          ('a words entry', lambda c: c['words'].append({'text': 'forty-two late orders', 'source': 'counted in runs/notebook.txt'})),
                          ('not_claims', lambda c: c['not_claims'].append('forty-two late orders'))]:
            R, _ = rows(nb=NB.replace('forty-one', 'forty-two'), claims=edit(fn))
            t(all(o for o, _ in R.values()), 'listed by %s: passes' % label, R)
        R, _ = rows(shots_extra=", stat: '57%'")
        t(not R['claims listed'][0] and '"57%" in shots.js:1' in R['claims listed'][1], 'a number on screen that is not listed fails', R['claims listed'][1])
        R, _ = rows(shots_extra=", stat: '92%', transition: 'opacity 0.3s ease', ease: 'power2.out'")
        t(R['claims listed'][0], 'a listed value on screen passes; style strings beside it are not read as text', R['claims listed'][1])
        R, _ = rows(cap=CAP.replace('41 late orders', '41 late orders in 12 depots'))
        t(not R['claims listed'][0] and '"12" in caption of nb' in R['claims listed'][1], 'a number only the caption shows fails', R['claims listed'][1])
        R, _ = rows(cap='The notebook counts 41 late orders. Three of the regions are over target.')
        t(R['claims listed'][0], 'a caption that rewords its line is covered by what covers the line', R['claims listed'][1])
        R, _ = rows(nb=NB + ' No one had counted them one by one, in version v2 of the B2B feed.')
        t(R['claims listed'][0], '"no one", "one by one", "v2" and "B2B" are not numbers', R['claims listed'][1])
        R, _ = rows(claims=edit(lambda c: c['not_claims'].append('41')))
        t(not R['claims listed'][0] and 'is only a number' in R['claims listed'][1], 'a not_claims entry that is only a number fails: it would hide that number everywhere', R['claims listed'][1])
        R, _ = rows(claims=edit(lambda c: c.update(numbers={'text': '41'})))
        t(not any(o for o, _ in R.values()) and '"numbers" that is not a list' in R['claims listed'][1], 'a section of the wrong type fails every row', R['claims listed'][1])

        # ---- claims sourced
        R, _ = rows(notebook=NOTEBOOK.replace('late orders: 41', 'late orders: 39'))
        t(not R['claims sourced'][0] and 'not on notebook.txt line 2 any more' in R['claims sourced'][1] and R['claims listed'][0],
          'a citation whose line changed fails claims sourced', R['claims sourced'][1])
        R, _ = rows(notebook=None)
        t(not R['claims sourced'][0] and 'not found' in R['claims sourced'][1], 'a cited file that is gone fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'].append({'text': 'Part 3', 'note': 'a label'})))
        t(not R['claims sourced'][0] and 'cites no file and line' in R['claims sourced'][1], 'a numbers entry with no file fails and is pointed to not_claims', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'][0].update(line='2')))
        t(R['claims sourced'][0], 'a line written as "2" is read as 2', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'][0].update(line=9)))
        t(not R['claims sourced'][0] and 'has 3 lines, not 9' in R['claims sourced'][1], 'a line past the end of the file fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c.update(words=['All regions'])))
        t(not R['claims sourced'][0] and 'has no source' in R['claims sourced'][1], 'a words entry with no source fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['values']['on_time'].update(basis='public-source')))
        t(not R['claims sourced'][0] and 'source_url and quoted_words' in R['claims sourced'][1], 'a public-source entry with no quoted source fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['values']['on_time'].update(basis='public-source', source_url='https://example.com/report', quoted_words='92 percent of orders shipped on time')))
        t(R['claims sourced'][0], 'a public-source entry with its link and its quoted words passes', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['values']['on_time'].update(basis='customer-stated')))
        t(not R['claims sourced'][0] and 'customer-stated' in R['claims sourced'][1], 'a customer-stated entry with no quoted words fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['values']['on_time'].update(basis='hearsay', status='guessed')))
        t(not R['claims sourced'][0] and 'basis "hearsay"' in R['claims sourced'][1] and 'status "guessed"' in R['claims sourced'][1], 'an unknown basis or status fails', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'][0].update(contains='late orders')))
        t(R['claims sourced'][0] and 'warn:' in R['claims sourced'][1] and 'not in the cited words' in R['claims sourced'][1],
          'a citation that does not hold the figure passes with a warning', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'].append({'text': 'forty late orders', 'file': 'runs/notebook.txt', 'line': 2, 'contains': 'late orders: 41'})))
        t('not in the cited words' in R['claims sourced'][1], 'forty is not a rounding of 41: warned', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['values'].update(reopened=42)))
        t(R['claims sourced'][0] and 'warn:' in R['claims sourced'][1] and '1 values entry has no source: reopened' in R['claims sourced'][1],
          'a values entry with no source passes with a warning', R['claims sourced'][1])
        R, _ = rows(claims=edit(lambda c: c['numbers'].append({'text': 'forty-one late orders', 'file': 'vo_script.py', 'line': 3, 'contains': 'forty-one late orders'})))
        t(R['claims sourced'][0] and "the film's own script" in R['claims sourced'][1], 'a citation of the film\'s own script is warned: it says what the film says, not where it comes from',
          R['claims sourced'][1])

        # ---- absolutes: a sweeping word outside a sourced claim is a warning, and fails in the strict reading
        R, _ = rows(claims=edit(lambda c: c['claims'].pop()))
        t(R['absolutes'][0] and 'warn:' in R['absolutes'][1] and '1 sweeping word outside a sourced wording: "Every" in hook#1' in R['absolutes'][1] and R['claims listed'][0],
          'a spoken sweeping word outside a sourced claim passes absolutes with a warning that names its line', R['absolutes'][1])
        R, _ = rows(qa=strict, claims=edit(lambda c: c['claims'].pop()))
        t(not R['absolutes'][0] and '"Every" in hook#1' in R['absolutes'][1] and R['claims listed'][0],
          'with qa.json "absolutes": {"sweeping": "fail"} the same word fails absolutes', R['absolutes'][1])
        R, _ = rows(nb=NB + ' Nobody waits, and nothing is lost.')
        t(R['absolutes'][0] and '2 sweeping words' in R['absolutes'][1] and '"Nobody" in nb#3' in R['absolutes'][1] and '"nothing" in nb#3' in R['absolutes'][1],
          '"nobody" and "nothing" are sweeping words too', R['absolutes'][1])
        R, _ = rows(qa={'absolutes': {'sweeping': 'sometimes'}})
        t(not R['absolutes'][0] and 'it is "warn" or "fail"' in R['absolutes'][1] and R['claims listed'][0], 'a value of the switch that is neither fails absolutes and says so', R['absolutes'][1])
        R, _ = rows(qa=strict, claims=edit(lambda c: c['claims'][1].update(source='')))
        t(not R['absolutes'][0], 'a claim phrase with no source does not cover an absolute', R['absolutes'][1])
        R, _ = rows(qa=strict, claims=edit(lambda c: (c.update(words=[]), c['not_claims'].append('All regions'))))
        t(not R['absolutes'][0] and '"All" in shots.js:1' in R['absolutes'][1], 'an absolute on screen fails, and not_claims does not cover it', R['absolutes'][1])
        R, _ = rows(claims=edit(lambda c: (c.update(words=[]), c['not_claims'].append('All regions'))))
        t(R['absolutes'][0] and '"All" in shots.js:1' in R['absolutes'][1] and 'warn:' in R['absolutes'][1], 'without the key the same on-screen word is a warning', R['absolutes'][1])
        R, _ = rows(shots_extra=", chip: 'Read-only', line: 'Best practice, first of all'")
        t(R['absolutes'][0], 'idioms that claim nothing are not absolutes', R['absolutes'][1])
        R, _ = rows(shots_extra=", chip: '100% accurate'")
        t(not R['absolutes'][0] and '"100%"' in R['absolutes'][1], '"100%" on screen is an absolute', R['absolutes'][1])
        R, _ = rows(nb=NB + ' What do I check first? Flight two zero seven left ninety seconds after the first alert.',
                    shots_extra=", chip: 'Read only, all 3 regions', line: 'It only reads the orders'",
                    claims=edit(lambda c: (c['not_claims'].append('Flight two zero seven'),
                                           c['values'].update(left={'value': 90, 'unit': 's', 'source': 'runs/take2.log line 5', 'status': 'chosen', 'zero_point': 'the first alert'}))))
        t(all(o for o, _ in R.values()) and not any('warn:' in d for _, d in R.values()),
          'an ordinal or adverbial "first", "only" as a limit, the "zero" of a spoken identifier and "all" before a count are not absolutes', R)
        R, _ = rows(nb=NB + ' Acme is the first platform to do it, and the only one.')
        t(not R['absolutes'][0] and '"first" in nb#3' in R['absolutes'][1] and '"only" in nb#3' in R['absolutes'][1] and R['claims listed'][0],
          '"the first platform to" and "the only" are absolutes', R['absolutes'][1])
        R, _ = rows(shots_extra=", chip: 'The fastest answer, guaranteed', line: 'The most advanced console'")
        t(not R['absolutes'][0] and all(w in R['absolutes'][1] for w in ('"fastest"', '"guaranteed"', '"most"')), 'superlatives and guarantees on screen are absolutes', R['absolutes'][1])
        R, _ = rows(qa=strict, claims=edit(lambda c: (c['claims'].pop(), c['words'].append({'text': 'every', 'source': 'the premise'}))))
        t(not R['absolutes'][0] and 'only an absolute word' in R['absolutes'][1] and '"Every" in hook#1' in R['absolutes'][1],
          'a words entry that is the absolute word alone covers nothing, and the row says so', R['absolutes'][1])
        R, _ = rows(nb=NB + ' Demand rose two hundred percent.', claims=edit(lambda c: c['words'].append({'text': 'Demand rose two hundred percent', 'source': 'the order book, runs/notebook.txt'})))
        t(all(o for o, _ in R.values()) and not any('warn:' in d for _, d in R.values()), 'a figure above one hundred percent is a number to list, not an absolute', R['absolutes'][1])

        # ---- latency sourced
        lat = lambda **kw: rows(claims=edit(lambda c: (c['values']['answer_wait'].clear(), c['values']['answer_wait'].update(dict({'value': 40, 'unit': 's', 'source': 'x'}, **kw)))))[0]['latency sourced']
        o, d = lat()
        t(not o and 'no status' in d and 'no zero_point' in d, 'a time value with no status and no zero point fails', d)
        o, d = lat(status='chosen', zero_point='the send click')
        t(o and '1 time values' in d, 'a chosen time value with its zero point passes', d)
        o, d = lat(status='measured', zero_point='the send click')
        t(not o and 'no runs' in d and 'no range' in d and 'no shown_run' in d, 'a measured time value with no runs, range or shown run fails', d)
        o, d = lat(status='measured', zero_point='the send click', runs=3, range=[41, 47], shown_run='take2')
        t(not o and 'outside its range' in d, 'a value outside its own range fails (a run was left out of the range)', d)
        o, d = lat(status='measured', zero_point='the send click', runs=1, range=[38, 47], shown_run='take2')
        t(not o and 'one run cannot span' in d, 'one run with a spread fails', d)
        o, d = lat(status='measured', zero_point='the send click', runs=['take1', 'take2'], range=[38, 47], shown_run='take9')
        t(not o and 'not one of the runs' in d, 'a shown run that is not among the runs fails', d)
        o, d = lat(status='measured', zero_point='the send click', runs=['take1', 'take2'], range=[38, 47], shown_run='take2')
        t(o and 'warn:' in d and 'no conditions' in d, 'a complete measured value with no conditions passes with a warning', d)
        o, d = lat(status='timed', zero_point='the send click')
        t(not o and 'status "timed"' in d, 'an unknown status fails', d)
        R, _ = rows(claims=edit(lambda c: c['values'].pop('answer_wait') and c['values'].update(wait_words={'value': 40, 'unit': 'orders'})))
        t(R['latency sourced'][0] and 'no value carries a time unit' in R['latency sourced'][1], 'a value with another unit is not a latency', R['latency sourced'][1])

        # ---- backward compatibility: a project with none of the new keys behaves as before
        legacy = {'claims': CLAIMS['claims'][:1], 'values': {'regions_over_target': {'value': 3, 'unit': '', 'source': 'x'}, 'wait': {'value': 40, 'unit': 's', 'source': 'x'}}}
        R, _ = rows(claims=legacy, nb=NB + ' Seventy teams always win.')
        t(all(o and 'not configured - skipped' in d for o, d in R.values()), 'a claims.json with none of the v5.3 keys: every row passes as not configured', R)
        R, _ = rows(claims=None)
        t(all(o and 'not configured - skipped' in d for o, d in R.values()), 'no claims.json: every row passes as not configured', R)
        R, _ = rows(qa=strict, claims=dict(legacy, not_claims=[]))
        t(not R['claims listed'][0] and not R['absolutes'][0] and not R['latency sourced'][0], 'the same project with one v5.3 key ("not_claims": []) is checked', R)
        R, _ = rows(claims=dict(legacy, not_claims=[]))
        t(not R['claims listed'][0] and R['absolutes'][0] and 'warn:' in R['absolutes'][1] and not R['latency sourced'][0],
          'and without the strict key its sweeping words are a warning on absolutes', R['absolutes'][1])
        _write(tmp, 'claims.json', '{"claims": [')
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'cfg': {'name': 'film'}, 'qa': {}, 'claims_json': os.path.join(tmp, 'claims.json')})}
        t(not any(o for o, _ in R.values()) and 'not valid JSON' in R['claims listed'][1], 'a claims.json that cannot be parsed fails every row', R['claims listed'][1])

        # ---- the narration cannot be read
        _project(tmp)
        os.remove(os.path.join(tmp, 'vo_script.py'))
        base = {'project': tmp, 'cfg': {'name': 'film', 'scene': 'scenes/film.html'}, 'qa': {}, 'claims_json': os.path.join(tmp, 'claims.json')}
        R = {n: (o, d) for n, o, d in run(dict(base))}
        t(not R['claims listed'][0] and not R['absolutes'][0] and 'no vo_script.py' in R['claims listed'][1], 'configured and no narration to read: claims listed and absolutes fail', R['claims listed'][1])
        R = {n: (o, d) for n, o, d in run(dict(base, phases=[{'name': 'nb', 'voice': 'a', 'text': 'Seventy teams asked.'}]))}
        t(not R['claims listed'][0] and '"Seventy" in nb#1' in R['claims listed'][1], 'the phases a gate context carries are read when the script cannot be', R['claims listed'][1])
        _write(tmp, 'vo_script.py', 'raise RuntimeError("broken script")\n')
        R = {n: (o, d) for n, o, d in run(dict(base))}
        t(not R['claims listed'][0] and 'could not be loaded' in R['claims listed'][1] and not os.path.exists(os.path.join(tmp, '__pycache__')),
          'a script that raises is reported, and no .pyc is left in the project', R['claims listed'][1])

        # ---- the shipped Acme example must pass its own claims rows
        film = os.path.dirname(HERE)
        ex = {'vo_script.py': 'vo_script.example.py', 'claims.json': 'claims.example.json', 'scenes/film.html': 'film.example.html',
              'scenes/shots.js': 'shots.example.js', 'scenes/captions.json': 'templates/captions.example.json'}
        rec_py = os.path.join(film, 'make_sample_recording.py')
        if all(os.path.exists(os.path.join(film, v)) for v in ex.values()) and os.path.exists(rec_py):
            ex_dir = os.path.join(tmp, 'acme')
            for dst, src in ex.items():
                _write(ex_dir, dst, open(os.path.join(film, src), encoding='utf-8').read())
            # claims.example.json cites the run text that make_sample_recording.py writes beside the recording. That script
            # is the one place that knows the text, so it is loaded by path and writes the file into the copy itself
            keep, path0, unread = sys.dont_write_bytecode, list(sys.path), ''
            sys.dont_write_bytecode = True                       # no .pyc beside the example files
            try:
                spec = importlib.util.spec_from_file_location('_acme_recording', rec_py)
                rec = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(rec)
                rec.write_run_text(ex_dir)
            except ImportError as e:                             # the recording script draws with PIL; without it there is no run text to cite
                unread = str(e)[:80] or 'ImportError'
            finally:
                sys.dont_write_bytecode, sys.path[:] = keep, path0
            if unread:
                print('  note  make_sample_recording.py could not be loaded (%s): the check of the shipped example was skipped' % unread)
            else:
                R = {n: (o, d) for n, o, d in run({'project': ex_dir, 'cfg': {'name': 'film', 'scene': 'scenes/film.html'}, 'name': 'film',
                                                  'qa': {'authored': ['scenes/film.html', 'scenes/shots.js', 'scenes/captions.json']}})}
                t(all(o for o, _ in R.values()) and 'not configured' not in R['claims listed'][1], 'the shipped Acme example passes its own claims rows',
                  [(n, d) for n, (o, d) in R.items() if not o or 'not configured' in d])
        else:
            print('  note  the shipped example files are not beside this gate: that check was skipped')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nclaims_gate.py selftest: %s  (%.1f s)' % ('PASS' if ok[0] else 'FAIL', time.time() - t0))
    return 0 if ok[0] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if not args or not os.path.isdir(args[0]):
        print(__doc__)
        sys.exit(2)
    bad = 0
    for name, ok_, detail in run({'project': os.path.abspath(args[0])}):
        print('  %-18s %s  %s' % (name, 'PASS' if ok_ else 'FAIL', detail))
        bad += 0 if ok_ else 1
    sys.exit(1 if bad else 0)
