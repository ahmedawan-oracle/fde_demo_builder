# -*- coding: utf-8 -*-
"""labels_gate.py - what the film labels on screen is a decision in the brief, and the film keeps to it.  (qa_film.py plug-in, v5.3)

  labels policy   film.json "labels" (written from the brief):
                      {"synthetic_data": "<tag text>" | false, "rebuilt_interface": "<tag text>" | false,
                       "time_lapse": true | false, "draft": true | false, "close_small_print": "<text>" | false,
                       "forbid": ["recreated", "simulated", "mockup", "mock-up"]}
                  A tag text must be in the scene sources (the scene file, shots.js, the files in qa.json "authored",
                  the scene's own local scripts and style sheets, or a content slot of the film's skin). Words are compared, in order;
                  case, dots and dashes do not matter, and a tag built from two neighbouring strings is found. A tag in
                  any script is found. A string that is never drawn does not count: one side of a comparison, an
                  argument of a lookup, an id, a class, a style, a line marked `not on screen`.
                  time_lapse: true   a shot that declares `time_lapse: true` needs a time-lapse tag in the scene sources.
                                     Declared shots are read from the timeline, out/camera_curves.json and the scripts;
                                     the camera lint, not this row, says when a fast shot should have declared it.
                  draft: true        while film.json "status" is draft (the default) (read trimmed and without regard to
                                     capitals; absent or null is draft) a Draft tag is in the scene sources:
                                     the word Draft or DRAFT. 'draft' in lower case is a status value or product wording
                                     ("Save as draft"). A build that stamps the mark itself sets ctx["draft_stamped"] =
                                     True. Once the film is approved the row asks for nothing: whether the mark is gone
                                     is a question for the frames, and the wording sheet lists a Draft string that is
                                     still authored.
                  forbid             applies only when rebuilt_interface is false: none of the words is spoken, captioned
                                     or on screen (whole words; "mock-up", "mock up" and "mockup" are one word; a plural
                                     counts). Default list as above. A one-word string that a script may draw is read
                                     too, under any key, when it is written as a label is ("RECREATED", "Recreated");
                                     'recreated' in lower case is a value and is not read.
                  A film.json that cannot be read FAILS this row: the labels are unknown, not absent.
                  Without a labels object: "not configured - skipped". Nothing new is checked on a 5.2 project.
  screen terms    the glossary (film.json "glossary", else glossary.json when it exists): no "never" form of a term and
                  no "retired" word in a caption, in authored on-screen text or in a one-word string a script may draw.
                  Whole words, any case; a short "never" form is also looked for letter by letter ("A D C"); a "never"
                  form inside the term's full name is the name. The spoken line belongs to the narration lint. A
                  glossary that film.json names and that is missing, unreadable or of the wrong shape FAILS. Without a
                  glossary: "not configured - skipped".

The reading and the checks live in tools/wording_sheet.py; `python tools/wording_sheet.py` prints the same findings
before the render. The gate reads sources, not frames: it shows that a tag is authored, not where or how long it is
on screen (references/claims-and-wording.md).

    python gates/labels_gate.py --selftest        synthetic projects in a temporary folder, no render, no browser
    python gates/labels_gate.py <project>         exit 1 when a row fails
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['labels policy', 'screen terms']


def _tool(project):
    """tools/wording_sheet.py beside this gate, or the project's copy."""
    for d in (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'wording_sheet.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('wording_sheet')
    raise ImportError('tools/wording_sheet.py not found')


def _configured(ctx):
    """Is there a labels object or a glossary? Only asked when the tool cannot be loaded."""
    project = ctx.get('project') or '.'
    cfg = ctx.get('cfg')
    if not isinstance(cfg, dict):
        try:
            cfg = json.load(open(os.path.join(project, 'film.json'), encoding='utf-8'))
        except (OSError, ValueError):
            cfg = {}
    return cfg.get('labels') is not None or bool(cfg.get('glossary')) or os.path.exists(os.path.join(project, 'glossary.json'))


def run(ctx):
    project = ctx.get('project') or '.'
    try:
        WS = _tool(project)
    except ImportError as e:
        if not _configured(ctx):
            return [(n, True, 'not configured - skipped') for n in GATE_NAMES]
        return [(n, False, str(e)) for n in GATE_NAMES]
    try:
        return WS.labels_rows(project, ctx)
    except Exception as e:                                       # a broken gate is a failed gate, one row per name
        return [(n, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])) for n in GATE_NAMES]


# ------------------------------------------------------------------------------------------------ selftest
VO = '''SCENES = {"film": {"gap": 0.4, "phases": [
    {"name": "open", "voice": "narrator", "text": "%(open)s"},
    {"name": "ask", "voice": "lead", "text": "Which regions missed their target last week?"%(cap)s},
]}}
PLACED = {}
'''
OPEN = 'Acme Data Cloud keeps the orders where the team works.'
HTML = ('<!doctype html><html><head><title>a recreated draft, simulated</title></head><body><div id="stage">%s</div>\n'
        '<!-- a mockup note in a comment --><script src="shots.js"></script></body></html>\n')
SHOTS = ("/* recreated cards sit beside real footage */\n"
         "window.FILM = { title: 'Monday, answered.', caption: 'Fictional company \\u00b7 synthetic data', closePrint: 'Figures are illustrative'%s };\n"
         "window.SHOTS = [ { clip: 'nb'%s, spec: { forbidden: ['simulated', 'TODO'] } } ];\n")
LABELS = {'synthetic_data': 'Fictional company \u00b7 synthetic data', 'rebuilt_interface': False, 'time_lapse': False, 'draft': False,
          'close_small_print': False, 'forbid': ['recreated', 'simulated', 'mockup', 'mock-up']}
GLOSSARY = {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'after_first': ['the platform'], 'never': ['ADC', 'Acme DC', 'Data Cloud'],
                       'say': 'Acme Data Cloud', 'display': 'Acme Data Cloud'}],
            'spoken': {'SQL': 'S Q L'}, 'retired': ['instantly', 'plain English']}


def _write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text if isinstance(text, str) else json.dumps(text, indent=1))


def selftest():
    import shutil
    import tempfile
    import time
    t0 = time.time()
    ok = [True]
    tmp = tempfile.mkdtemp(prefix='labels_gate_')

    def t(cond, label, detail=''):
        ok[0] = ok[0] and bool(cond)
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:170]) if detail and not cond else ''))

    def rows(labels=None, glossary=None, film=None, open_=OPEN, cap=None, body='', extra='', shot='', timeline=None, skin=None, srt=None, curves=None, ctx=None):
        for name in ('glossary.json', 'terms.json', 'skin.json'):
            if os.path.exists(os.path.join(tmp, name)):
                os.remove(os.path.join(tmp, name))
        if os.path.isdir(os.path.join(tmp, 'out')):
            shutil.rmtree(os.path.join(tmp, 'out'))
        if curves is not None:
            _write(tmp, 'out/camera_curves.json', curves)
        _write(tmp, 'vo_script.py', VO % {'open': open_, 'cap': (', "caption": "%s"' % cap) if cap else ''})
        _write(tmp, 'scenes/film.html', HTML % body)
        _write(tmp, 'scenes/shots.js', SHOTS % (extra, shot))
        cfg = {'name': 'film', 'scene': 'scenes/film.html', 'output': 'out/film.mp4'}
        if labels is not None:
            cfg['labels'] = labels
        if skin is not None:
            _write(tmp, 'skin.json', skin); cfg['skin'] = 'skin.json'
        cfg.update(film or {})
        if glossary is not None:
            _write(tmp, cfg.get('glossary') or 'glossary.json', glossary)
        if srt is not None:
            _write(tmp, 'out/film.srt', srt)
        out = run(dict({'project': tmp, 'cfg': cfg, 'qa': {}, 'name': 'film', 'timeline': timeline or {}}, **(ctx or {})))
        return {n: (o, d) for n, o, d in out}, [n for n, _, _ in out]

    L = lambda **kw: dict(LABELS, **kw)
    try:
        R, names = rows()
        t(names == GATE_NAMES and all(len(n) <= 18 for n in GATE_NAMES), 'one row per name, in order, each name 18 characters or fewer')
        t(all(o and 'not configured - skipped' in d for o, d in R.values()), 'no labels object and no glossary: both rows pass as not configured', R)

        # ---- labels policy: the tags the brief asks for
        R, _ = rows(labels=L())
        d = R['labels policy'][1]
        t(R['labels policy'][0] and 'synthetic-data tag in shots.js' in d and 'none of 4 forbidden label words' in d and 'warn:' not in d
          and 'not configured' in R['screen terms'][1], 'a film that keeps to its labels passes; the title element, comments and a shot spec list are not on-screen text', d)
        R, _ = rows(labels=L(synthetic_data='Illustrative scenario \u00b7 synthetic data'))
        t(not R['labels policy'][0] and 'synthetic-data tag "Illustrative scenario' in R['labels policy'][1], 'a tag the brief asks for and no scene source carries fails', R['labels policy'][1])
        R, _ = rows(labels=L(synthetic_data='FICTIONAL COMPANY - Synthetic data'))
        t(R['labels policy'][0], 'case, dots and dashes do not matter when a tag is looked up', R['labels policy'][1])
        R, _ = rows(labels=L(synthetic_data='Illustrative scenario \u00b7 synthetic data'), extra=", tagA: 'Illustrative scenario', tagB: 'synthetic data'")
        t(R['labels policy'][0], 'a tag built from two neighbouring strings is found', R['labels policy'][1])
        R, _ = rows(labels=L(synthetic_data='Demo data only'), skin={'tokens': {'caption': {'type': 'string', 'default': 'Demo data only', 'role': 'content'}}})
        t(R['labels policy'][0] and 'in the skin' in R['labels policy'][1], 'a tag that a content slot of the skin carries is found', R['labels policy'][1])
        R, _ = rows(labels=L(synthetic_data=True))
        t(not R['labels policy'][0] and 'must be the tag text or false' in R['labels policy'][1], 'true is not a tag text', R['labels policy'][1])
        R, _ = rows(labels=L(close_small_print='Figures are illustrative'))
        t(R['labels policy'][0] and 'close small print in shots.js' in R['labels policy'][1], 'the close small print that is asked for and authored passes', R['labels policy'][1])
        R, _ = rows(labels=L(close_small_print='No order was changed'))
        t(not R['labels policy'][0] and 'close small print "No order was changed"' in R['labels policy'][1], 'the close small print that is asked for and missing fails', R['labels policy'][1])
        R, _ = rows(labels='all of them')
        t(not R['labels policy'][0] and 'must be an object' in R['labels policy'][1], 'labels that is not an object fails', R['labels policy'][1])

        # ---- the forbidden label words (only when rebuilt_interface is false)
        R, _ = rows(labels=L(), extra=", hookLabel: 'recreated \\u00b7 fictional'")
        t(not R['labels policy'][0] and '"recreated" is a forbidden label word (on screen)' in R['labels policy'][1] and 'shots.js:2' in R['labels policy'][1],
          'a forbidden label word on screen fails, with its file and line', R['labels policy'][1])
        R, _ = rows(labels=L(), open_='This is a simulated interface of Acme Data Cloud.')
        t(not R['labels policy'][0] and '"simulated" is a forbidden label word (spoken)' in R['labels policy'][1], 'a forbidden label word in the narration fails', R['labels policy'][1])
        for form in ('mock-up', 'mock up', 'Mockups'):
            R, _ = rows(labels=L(), cap='Which regions missed their target in the %s?' % form)
            t(not R['labels policy'][0] and '(in a caption)' in R['labels policy'][1], 'a forbidden label word in a caption fails: %r' % form, R['labels policy'][1])
        R, _ = rows(labels=L(), body='<div class="note">A simulation of the route, re-created from logs</div>')
        t(R['labels policy'][0], 'only the listed words count: "simulation" and "re-created" are not on the list', R['labels policy'][1])
        R, _ = rows(labels=L(forbid=['prototype']), body='<div class="tag">Prototype view</div>', extra=", hookLabel: 'recreated \\u00b7 fictional'")
        t(not R['labels policy'][0] and '"Prototype"' in R['labels policy'][1] and 'recreated' not in R['labels policy'][1], 'the film\'s own forbid list replaces the default one', R['labels policy'][1])
        R, _ = rows(labels=L(rebuilt_interface='Rebuilt screen'), body='<div class="tag">Rebuilt screen</div>', extra=", hookLabel: 'recreated \\u00b7 fictional'")
        t(R['labels policy'][0] and 'rebuilt-interface tag in film.html' in R['labels policy'][1], 'with a rebuilt-interface tag the forbid list does not apply', R['labels policy'][1])
        R, _ = rows(labels=L(rebuilt_interface='Rebuilt screen'))
        t(not R['labels policy'][0] and 'rebuilt-interface tag "Rebuilt screen"' in R['labels policy'][1], 'and the tag itself has to be there', R['labels policy'][1])
        R, _ = rows(labels={k: v for k, v in LABELS.items() if k != 'forbid'}, extra=", hookLabel: 'A mockup of the console'")
        t(not R['labels policy'][0] and R['labels policy'][1].count('"mockup"') == 1, 'with no forbid key the four default words apply, and one hit is named once', R['labels policy'][1])
        R, _ = rows(labels=L(), extra=", mark: 'RECREATED', stamp: ['Simulated']")
        t(not R['labels policy'][0] and R['labels policy'][1].count('in a one-word string a script may draw') == 2 and 'shots.js:2' in R['labels policy'][1],
          'a forbidden label word drawn as one word, under a key that does not say it is a label, fails', R['labels policy'][1])
        R, _ = rows(labels=L(), extra=", real: 'recreated', kind: 'Recreated'", shot=", layer: 'simulated'")
        t(R['labels policy'][0], 'the same word in lower case, or under a key that is never drawn, is a value and passes', R['labels policy'][1])
        R, _ = rows(labels=L(synthetic_data='Demo data only'), body='<script>if (el.dataset.tag === "Demo data only") { hide(el); }  const OLD = "Demo data only";   // not on screen</script>')
        t(not R['labels policy'][0] and 'synthetic-data tag "Demo data only"' in R['labels policy'][1], 'a tag text that only a comparison or a marked line holds is not a tag', R['labels policy'][1])
        ja = '架空の会社・合成データ'
        R, _ = rows(labels=L(synthetic_data=ja), body='<div class="tag">これは%sです</div>' % ja)
        R0, _ = rows(labels=L(synthetic_data=ja))
        t(R['labels policy'][0] and 'synthetic-data tag in film.html' in R['labels policy'][1] and not R0['labels policy'][0],
          'a tag in a script that is written without spaces is found when it is there, and missed when it is not', (R['labels policy'][1], R0['labels policy'][1]))

        # ---- time-lapse
        R, _ = rows(labels=L(time_lapse=True))
        t(R['labels policy'][0] and 'no shot declares time_lapse' in R['labels policy'][1], 'time_lapse on and no shortened shot: passes', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), shot=', time_lapse: true')
        t(not R['labels policy'][0] and '1 shot declares time_lapse and no time-lapse tag' in R['labels policy'][1], 'a shot that declares time_lapse with no tag in the scene fails', R['labels policy'][1])
        for tag in ('Time-lapse', 'time lapse \u00d74', 'TIMELAPSE'):
            R, _ = rows(labels=L(time_lapse=True), shot=', time_lapse: true', body='<div class="tag">%s</div>' % tag)
            t(R['labels policy'][0] and 'time-lapse tag present for 1 shortened shot' in R['labels policy'][1], 'with the tag %r it passes' % tag, R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), shot=", note: 'time_lapse: true'  // time_lapse: true")
        t('no shot declares time_lapse' in R['labels policy'][1], 'the key inside a string or a comment is not a declaration', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), timeline={'shots': [{'clip': 'nb', 't0': 0, 't1': 4, 'play': {'rate': 1.4}}, {'clip': 'q', 't0': 4, 't1': 8, 'play': {'rate': 1.0}}]})
        t(R['labels policy'][0] and 'warn:' not in R['labels policy'][1], 'a shot that only plays faster is the camera lint\'s to judge: no finding here', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), timeline={'shots': [{'clip': 'nb', 't0': 0, 't1': 4, 'time_lapse': True}]})
        t(not R['labels policy'][0], 'a time_lapse flag carried by the timeline counts as a declaration', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), curves={'policy': 'locked', 'shots': [{'clip': 'nb', 'time_lapse': True}, {'clip': 'q', 'time_lapse': False}]})
        t(not R['labels policy'][0] and '1 shot declares time_lapse' in R['labels policy'][1], 'and so does one in out/camera_curves.json', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=True), shot=', time_lapse: true', body='<script>show("#timelapse"); el.className = "timelapse";</script>')
        t(not R['labels policy'][0] and 'no time-lapse tag' in R['labels policy'][1], 'a selector or a class named after the tag is not the tag', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse=False), shot=', time_lapse: true')
        t(R['labels policy'][0] and 'time-lapse tag off' in R['labels policy'][1], 'time_lapse off: nothing is asked for', R['labels policy'][1])
        R, _ = rows(labels=L(time_lapse='yes'))
        t(not R['labels policy'][0] and 'labels.time_lapse must be true or false' in R['labels policy'][1], 'time_lapse has to be true or false', R['labels policy'][1])

        # ---- draft
        R, _ = rows(labels=L(draft=True))
        t(not R['labels policy'][0] and 'the film is a draft and no Draft tag' in R['labels policy'][1], 'a draft with no Draft tag in the scene fails', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), body='<div class="tag">Draft v2</div>')
        t(R['labels policy'][0] and 'draft tag present' in R['labels policy'][1] and 'warn:' not in R['labels policy'][1], 'a draft with its Draft tag passes', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), extra=", status: 'draft', save: 'Save as draft'", body='<script>if (F.status === "draft") { show(); }</script>')
        t(not R['labels policy'][0] and 'no Draft tag' in R['labels policy'][1], 'a status value, a comparison and product wording in lower case are not a Draft tag', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), extra=", mark: 'DRAFT'")
        t(R['labels policy'][0] and 'draft tag present' in R['labels policy'][1], 'a one-word DRAFT mark under any key is a Draft tag', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), ctx={'draft_stamped': True})
        t(R['labels policy'][0] and 'stamped by the build' in R['labels policy'][1], 'a Draft mark that the build stamps counts as present', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), body='<div class="tag">Draft v2</div>', film={'status': 'approved'})
        t(R['labels policy'][0] and 'warn:' not in R['labels policy'][1] and 'approved, no Draft tag is asked for' in R['labels policy'][1],
          'an approved film is asked for no Draft tag (the sheet lists one that is still authored)', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), body='<div class="tag">Draft v2</div>', film={'status': ' Approved '})
        t(R['labels policy'][0] and 'approved, no Draft tag is asked for' in R['labels policy'][1], 'a status written with a capital or outer spaces is the same status', R['labels policy'][1])
        R, _ = rows(labels=L(draft=True), film={'status': 'final'})
        t(not R['labels policy'][0] and 'neither draft nor approved' in R['labels policy'][1], 'an unknown status fails', R['labels policy'][1])
        R, _ = rows(labels=L(draft=False))
        t(R['labels policy'][0] and 'draft tag off' in R['labels policy'][1], 'draft off: nothing is asked for', R['labels policy'][1])

        # ---- screen terms
        R, _ = rows(glossary=GLOSSARY)
        t(R['screen terms'][0] and R['screen terms'][1] == '3 never forms and 2 retired words: none in 0 caption rows and 3 on-screen strings'
          and 'not configured' in R['labels policy'][1], 'a clean film passes screen terms; the two rows are configured apart', R)
        R, _ = rows(glossary=GLOSSARY, extra=", hookLabel: 'Powered by ADC'")
        t(not R['screen terms'][0] and '"ADC" is a never form of Acme Data Cloud (shots.js:2)' in R['screen terms'][1], 'a never form on screen fails', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, extra=", mark: 'ADC', kind: 'ADC'")
        t(not R['screen terms'][0] and R['screen terms'][1].count('"ADC"') == 1 and 'shots.js:2' in R['screen terms'][1],
          'a never form drawn as one word under a key that does not say it is a label fails; under a key that is never drawn it passes', R['screen terms'][1])
        R, _ = rows(glossary=dict(GLOSSARY, retired='instantly'))
        t(not R['screen terms'][0] and 'has a "retired" that is not a list' in R['screen terms'][1] and 'not configured' in R['labels policy'][1],
          'a glossary of the wrong shape fails screen terms and says why', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, body='<div class="tag">the a d c console</div>')
        t(not R['screen terms'][0] and 'letter by letter' in R['screen terms'][1], 'a never form spelled letter by letter fails', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, cap='Which regions missed their target? Instantly.')
        t(not R['screen terms'][0] and '"Instantly" is a retired word (caption of ask)' in R['screen terms'][1], 'a retired word in a caption fails', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, body='<div class="tag">In plain   English</div>')
        t(not R['screen terms'][0] and 'retired' in R['screen terms'][1], 'a retired phrase on screen fails, whatever its spacing', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, open_='ADC answers instantly.')
        t(R['screen terms'][0], 'the spoken line is the narration lint\'s: a never form only in the narration passes here', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, body='<div class="tag">Acme Data Cloud</div>')
        t(R['screen terms'][0], 'a never form inside the full name is the name', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, body='<div class="tag">Open the Data Cloud</div>')
        t(not R['screen terms'][0] and '"Data Cloud"' in R['screen terms'][1], 'the same words without the full name fail', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, body='<div class="tag">Broadcast cadence</div>')
        t(R['screen terms'][0], 'a never form is a whole word: "ADC" inside another word passes', R['screen terms'][1])
        two = {'terms': [{'name': 'Acme Insight', 'never': ['AI']}]}
        R, _ = rows(glossary=two, body='<div class="tag">Ask the A I</div>')
        t(not R['screen terms'][0] and 'letter by letter' in R['screen terms'][1], 'a two-letter never form spelled in capitals fails', R['screen terms'][1])
        R, _ = rows(glossary=two, body='<div class="tag">It gave a. I asked again</div>')
        t(R['screen terms'][0], 'and the same two letters in a sentence ("a. I asked") pass', R['screen terms'][1])
        R, _ = rows(glossary=GLOSSARY, srt='1\n00:00:01,000 --> 00:00:03,000\nThe platform answers\n\n2\n00:00:03,000 --> 00:00:05,000\ninstantly, every time.\n')
        t(not R['screen terms'][0] and 'srt cue 2' in R['screen terms'][1], 'a retired word in the delivered captions fails, with its cue', R['screen terms'][1])
        R, _ = rows(film={'glossary': 'terms.json'})
        t(not R['screen terms'][0] and 'terms.json not found' in R['screen terms'][1], 'a glossary that film.json names and that is missing fails', R['screen terms'][1])
        R, _ = rows(film={'glossary': 'terms.json'}, glossary='{"terms": [')
        t(not R['screen terms'][0] and 'not valid JSON' in R['screen terms'][1], 'a glossary that cannot be parsed fails', R['screen terms'][1])
        R, _ = rows(film={'glossary': 'terms.json'}, glossary=GLOSSARY, extra=", hookLabel: 'Powered by ADC'")
        t(not R['screen terms'][0] and '"ADC"' in R['screen terms'][1], 'the glossary film.json names is the one that is read', R['screen terms'][1])
        R, _ = rows(labels=L(), glossary=GLOSSARY, extra=", hookLabel: 'recreated by ADC'")
        t(not R['labels policy'][0] and not R['screen terms'][0], 'both rows fail on their own finding', R)

        # ---- the shipped Acme example, as a note only: film.example.json and shots.example.js have other owners
        film = os.path.dirname(HERE)
        ex = {'vo_script.py': 'vo_script.example.py', 'film.json': 'film.example.json', 'scenes/film.html': 'film.example.html',
              'scenes/shots.js': 'shots.example.js', 'scenes/captions.json': 'templates/captions.example.json',
              'glossary.json': 'templates/glossary.example.json'}
        if all(os.path.exists(os.path.join(film, v)) for k, v in ex.items() if k != 'glossary.json'):
            ex_dir = os.path.join(tmp, 'acme')
            for dst, src in ex.items():
                if os.path.exists(os.path.join(film, src)):
                    _write(ex_dir, dst, open(os.path.join(film, src), encoding='utf-8').read())
            for n, o, d in run({'project': ex_dir, 'qa': {'authored': ['scenes/film.html', 'scenes/shots.js', 'scenes/captions.json']}}):
                print('  note  the shipped Acme example %s %s (not counted here): %s' % ('keeps to' if o else 'does not yet keep to', n, d[:180]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nlabels_gate.py selftest: %s  (%.1f s)' % ('PASS' if ok[0] else 'FAIL', time.time() - t0))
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
