# -*- coding: utf-8 -*-
"""narration_gate.py - the narration script holds to the writing standard.  (qa_film.py plug-in, v5.3)

The same checks that run before any speech is synthesized (narration_lint.py, beside the voice generator), run
again on the script the finished film was built from. The reading and the rules live in narration_lint.py; this
module turns its findings into four rows. references/narration-writing.md is the standard they come from.

The rows run when qa.json carries a "narration" block. Without one every row passes with "not configured -
skipped", so a 5.2 project behaves as before. One exception: a project that has a glossary (film.json "glossary",
or a glossary.json) gets its spoken lines checked against it in `narration terms`, because the glossary gate for
captions and on-screen text leaves the spoken line to this one.

  narration lint     what cannot be spoken (digits, symbols, brackets, a slash, a dash as punctuation, a web address,
                     an abbreviation in its display form, a phase that starts with a word its voice garbles), a
                     sentence of more than 26 words, a phase with no text or no voice, two phases with one name,
                     and a draft phase left in a film whose film.json "status" is "approved". The memo-cadence
                     and number-load warnings ride on this row as `warn:`: they are about the ear, and a person
                     settles them.
  narration devices  the advert-cadence devices against the budget of the film's register (film.json "register",
                     product when absent; qa.json narration "budgets" overrides a number). Over a budget, every
                     instance is listed, so the author chooses which to keep.
  narration terms    a glossary "never" form, a short form before the first full name, a "retired" word, a banned
                     phrase, and a superlative or a guarantee outside a claim that has a source. Sweeping words
                     (every, always, never, all ...) outside a sourced claim are a `warn:` here; the claims row
                     `absolutes` lists them as a warning too, and qa.json "absolutes": {"sweeping": "fail"} makes
                     them fail in both rows.
  narration signoff  the read-aloud sign-off (vo/script_approval.json, written by `python narration_lint.py approve
                     --by "<name>"`) against the script as it is now. qa.json narration "require_signoff": "off"
                     passes; "warn" (the default once the block exists) passes with `warn:` when the sign-off is
                     missing, stale or delegated; "require" fails in those three cases.

A finding waived in qa.json narration "waive" ({"rule", "phase", "reason"}) is a `warn:` with its reason.

A second-language cut (the gate context carries "variant", as `python qa_film.py --variant <lang>` sets it): the
rules are English, so on a configured project `narration lint`, `narration devices` and `narration terms` pass with
a note that says so and that a fluent reader reviews the script. `python narration_lint.py <script> --lang <code>`
still checks that script for structure, sentence length, the glossary, banned phrases and the pronunciation lists.
`narration signoff` is judged on such a run as on the film itself: it reads the sign-off of the variant's own
script, the file film.json "variants" names for that language (vo/script_approval.<stem>.json, written by `python
narration_lint.py approve <script> --by "<name>"`), holds it against that script as it is now, and applies
"require_signoff". The sign-off of the source script does not sign a second-language script.

Reads: vo_script.py (the scene named by film.json "name" when it is a scene, else every scene and placed segment;
the phases a gate context carries when the script cannot be loaded); qa.json "narration", "banned_phrases",
"claims"; film.json "name", "register", "glossary", "labels", "status", "variants"; glossary.json,
pronunciation.json, claims.json; vo/script_approval.json, and on a second-language run the variant's script and
its vo/script_approval.<stem>.json.

    python gates/narration_gate.py --selftest      synthetic projects in a temporary folder, no render, no voice
    python gates/narration_gate.py <project>       exit 1 when a row fails
"""
import importlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['narration lint', 'narration devices', 'narration terms', 'narration signoff']
NOT_CONFIGURED = 'not configured - skipped'
VARIANT_NOTE = 'second-language narration (%s): the English rules are not applied (a fluent reader reviews it, references/second-language.md)'
LINT_RULES = ('unspeakable', 'breath', 'structure', 'draft', 'config')
TERM_RULES = ('glossary', 'absolute')


def _lint_module(project, dirs=None):
    """narration_lint.py: the project's copy (beside the voice generator), or the one two folders up in the plugin."""
    if dirs is None and 'narration_lint' in sys.modules:
        return sys.modules['narration_lint']
    for d in dirs if dirs is not None else (project, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'narration_lint.py')):
            keep = sys.dont_write_bytecode
            sys.dont_write_bytecode = True                       # no .pyc in the project
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                return importlib.import_module('narration_lint')
            finally:
                sys.dont_write_bytecode = keep
    raise ImportError('narration_lint.py not found beside the voice generator: copy it from the plugin scripts folder')


def _list(items, n=4):
    items = list(items)
    return '; '.join(items[:n]) + (' (+%d more)' % (len(items) - n) if len(items) > n else '')


def _brief(f, text=True):
    quoted = (' "%s"' % (f['text'] if len(f['text']) <= 60 else f['text'][:59].rstrip() + '\u2026')) if text and f.get('text') else ''
    return '%s %s%s: %s' % (f['rule'], f['where'], quoted, f['why'] if len(f['why']) <= 110 else f['why'][:109].rstrip() + '\u2026')


def _warned(detail, warns, n=3):
    return detail + ('  warn: ' + _list(warns, n) if warns else '')


def _tally(findings):
    """'flat_run 2, backfill 1' for a list of findings."""
    c = {}
    for f in findings:
        c[f['rule']] = c.get(f['rule'], 0) + 1
    return ', '.join('%s %d' % kv for kv in sorted(c.items()))


def _rows(NL, ctx, project, cfg, script='vo_script.py'):
    """(rows, note): the spoken lines of the film, and what was read when it was not the script file. `script` is
    vo_script.py, or the script file a second-language cut names."""
    name = str(ctx.get('name') or (ctx.get('cfg') or {}).get('name') or cfg.get('name') or 'film')
    path = os.path.join(project, script)
    if os.path.exists(path):
        try:
            rows = NL.load_rows(path)
            mine = [r for r in rows if r['scene'] == name and r['kind'] == 'scene']
            return (mine or rows), ''
        except ValueError as e:
            err = str(e)
    else:
        err = 'no %s' % script
    if isinstance(ctx.get('phases'), list):                      # the gate context's own list when the script cannot be loaded
        rows = [{'scene': name, 'phase': str(p.get('name', '')), 'voice': str(p.get('voice') or ''), 'text': ' '.join(str(p.get('text') or '').split()),
                 'caption': None, 'draft': bool(p.get('draft')), 'silent': None, 'kind': 'scene'} for p in ctx['phases'] if isinstance(p, dict)]
        return rows, err + '; narration read from the gate context'
    return None, err


def _variant_script(cfg, lang):
    """The script file of a second-language cut: the "script" of the film.json "variants" entry for that language,
    vo_script.py when the entry names none (as qa_film.py --variant reads it)."""
    entry = next((v for v in cfg.get('variants') or [] if isinstance(v, dict) and v.get('lang') == lang), {})
    return str(entry.get('script') or 'vo_script.py')


def _signoff(NL, project, cfg, rows, script=None):
    """(ok, detail) of `narration signoff` for the spoken lines `rows`. `script` names the script file of a
    second-language cut: its sign-off is a record of its own, signed with `narration_lint.py approve <script>`."""
    want = cfg['require_signoff']
    if want not in ('off', 'warn', 'require'):
        return False, 'qa.json narration.require_signoff is "%s": use off, warn or require' % want
    if want == 'off':
        return True, 'require_signoff is off'
    if script is None:
        state, detail = NL.check_approval(project, rows)
        mode = NL.approval_mode(project)
    else:
        state, detail = NL.check_approval(project, rows, script=script)
        mode = NL.approval_mode(project, script=script)
    if state == 'signed' and mode != 'delegated':
        return True, detail
    if script is None:
        how = '%s. A person reads the script aloud, then: python narration_lint.py approve --by "<name>"' % detail
    else:                                                        # a path with a space is quoted, so the command can be pasted
        how = '%s. A fluent reader reads %s aloud, then: python narration_lint.py approve %s --by "<name>"' % (
            detail, script, '"%s"' % script if ' ' in script else script)
    return want == 'warn', ('warn: ' if want == 'warn' else '') + how


def run(ctx):
    project = os.path.abspath(ctx.get('project') or '.')
    qa = ctx.get('qa') if isinstance(ctx.get('qa'), dict) else None
    film = ctx.get('cfg') if isinstance(ctx.get('cfg'), dict) else None
    try:
        try:
            NL = _lint_module(project, ctx.get('_narration_lint_dirs'))
        except ImportError as e:
            raw = qa
            if raw is None:
                try:
                    raw = json.load(open(os.path.join(project, 'qa.json'), encoding='utf-8'))
                except (OSError, ValueError):
                    raw = {}
            if not (isinstance(raw, dict) and raw.get('narration') is not None):
                return [(n, True, NOT_CONFIGURED + ' (qa.json has no "narration" block)') for n in GATE_NAMES]
            return [(n, False, str(e)) for n in GATE_NAMES]
        cfg = NL.load_config(project, None, film, qa)
        on = cfg['configured']
        gloss_err = [e for e in cfg['errors'] if 'glossary' in e]
        other_err = [e for e in cfg['errors'] if 'glossary' not in e]
        terms_on = on or cfg['glossary'] is not None or bool(gloss_err)
        skipped = NOT_CONFIGURED + ' (qa.json has no "narration" block)'
        if not on and not terms_on:
            # a qa.json that cannot be read is said, not passed over: the block may be in it
            return [(n, not other_err, _list(other_err) if other_err else skipped) for n in GATE_NAMES]
        if ctx.get('variant'):                                   # a second-language cut under test (qa_film.py --variant)
            # the English rules stand down; the read-aloud sign-off does not: it is the variant's own record that counts
            out = [(n, True, VARIANT_NOTE % ctx['variant']) for n in GATE_NAMES[:3]]
            if not on:
                return out + [('narration signoff', True, skipped)]
            script = _variant_script(cfg, ctx['variant'])
            rows, note = _rows(NL, ctx, project, cfg, script)
            if rows is None and cfg['require_signoff'] in ('warn', 'require'):
                return out + [('narration signoff', False, 'the narration of the %s cut was not read (%s)' % (ctx['variant'], note))]
            return out + [('narration signoff',) + _signoff(NL, project, cfg, rows, script)]
        rows, note = _rows(NL, ctx, project, cfg)
        if rows is None:
            return [(n, False, 'the narration was not read (%s)' % note) if (on or n == 'narration terms') else (n, True, skipped) for n in GATE_NAMES]
        res = NL.lint(rows, cfg)
        fails, warns, b = res['fails'], res['warns'], res['budget']
        read = '%d phases, %d sentences, %d words%s' % (res['counts']['phases'], res['counts']['sentences'], res['counts']['words'],
                                                        (' (%s)' % note) if note else '')
        out = []
        # ---- narration lint
        if on:
            bad = [f for f in fails if f['rule'] in LINT_RULES]
            w = [f for f in warns if f['rule'] not in TERM_RULES and f['rule'] not in NL.DEVICES]
            parts = list(other_err) + [_brief(f) for f in bad]
            detail = _list(parts) if parts else '%s: every line can be spoken, no sentence over %d words' % (read, NL.BREATH_MAX)
            out.append(('narration lint', not parts, _warned(detail, ['%d to look at (%s)' % (len(w), _tally(w))] + [_brief(f) for f in w] if w else [], 3)))
        else:
            out.append(('narration lint', not other_err, _list(other_err) if other_err else skipped))
        # ---- narration devices
        if on:
            over = [d for d in NL.DEVICES if any(f['rule'] == d for f in fails)]
            waived = [f for f in warns if f['rule'] in NL.DEVICES]
            if over:
                parts = []
                for d in over:
                    inst = [f for f in fails if f['rule'] == d]
                    parts.append('%s %d, the %s budget is %d: %s' % (d, b[d]['count'], res['register'], b[d]['limit'],
                                                                   _list(('%s "%s"' % (f['where'], f['text'] if len(f['text']) <= 70 else f['text'][:69] + '\u2026') for f in inst), 4)))
                detail = '; '.join(parts) + '. Rewrite, or choose which to keep and waive it in qa.json narration.waive'
            else:
                used = ', '.join('%s %d/%d' % (d, b[d]['count'], b[d]['limit']) for d in NL.DEVICES if b[d]['count'])
                detail = '%s register, narrator %s: %s' % (res['register'], ', '.join(res['narrator']) or 'none', used or 'no device found')
            out.append(('narration devices', not over, _warned(detail, ['%s %s waived: %s' % (f['rule'], f['where'], f.get('waived', '')) for f in waived])))
        else:
            out.append(('narration devices', True, skipped))
        # ---- narration terms
        bad = [f for f in fails if f['rule'] in TERM_RULES]
        w = [f for f in warns if f['rule'] in TERM_RULES]
        if not on:                                               # a glossary and no narration block: the glossary only
            bad = [f for f in bad if f.get('kind') in ('never', 'retired', 'first_mention')]
            w = [f for f in w if f.get('kind') in ('never', 'retired', 'first_mention')]
        parts = list(gloss_err) + [_brief(f, text=False) for f in bad]
        if parts:
            detail = _list(parts)
        elif on:
            detail = '%s: no never form, retired word or banned phrase is spoken, and no superlative stands outside a sourced claim' % read
        else:
            detail = '%s: no never form or retired word is spoken (the other narration rows are not configured)' % read
        sweeping = [f for f in w if f['rule'] == 'absolute' and not f.get('waived')]
        notes = (['%d sweeping word%s for the owner of the facts to confirm (%s)' % (
            len(sweeping), '' if len(sweeping) == 1 else 's', _list(sorted({'"%s" in %s' % (f.get('word', ''), f['where']) for f in sweeping}), 4))] if sweeping else [])
        notes += [_brief(f, text=False) for f in w if f not in sweeping]
        out.append(('narration terms', not parts, _warned(detail, notes)))
        # ---- narration signoff
        if not on:
            out.append(('narration signoff', True, skipped))
        else:
            out.append(('narration signoff',) + _signoff(NL, project, cfg, rows))
        return out
    except Exception as e:                                       # a broken gate is a failed gate, one row per name
        return [(n, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])) for n in GATE_NAMES]


# ------------------------------------------------------------------------------------------------ selftest
VO = '''VOICES = {"N": ("voice-a", "+0%%"), "P": ("voice-b", "+0%%"), "G": ("voice-c", "+0%%")}
SCENES = {"film": {"gap": 0.4, "phases": [
    {"name": "today", "voice": "N", "text": "At Acme Rail, a late train is usually spotted when the concourse is already full."},
    {"name": "board", "voice": "N", "text": "This is the departure board in Acme Console, with the six ten to the coast marked amber."},
    {"name": "ask", "voice": "P", "text": "Which trains will leave late tonight?"},
    {"name": "answer", "voice": "G", "text": "Two trains will leave late, and the six ten is the first of them."},
    {"name": "decide", "voice": "N", "text": "%(decide)s"%(flag)s},
    {"name": "close", "voice": "N", "text": "%(close)s"},
]}%(more)s}
PLACED = {}
'''
VO_DE = '''VOICES = {"N": ("voice-d", "+0%%")}
SCENES = {"film_de": {"gap": 0.4, "phases": [
    {"name": "today", "voice": "N", "text": "Bei Acme Rail faellt ein verspaeteter Zug meist erst auf, wenn die Halle schon voll ist."},
    {"name": "close", "voice": "N", "text": "%s"},
]}}
PLACED = {}
'''
DECIDE = 'Acme Assistant does not decide. The duty manager holds the train for four minutes.'
CLOSE = 'Tonight both trains left on time, and the last riders were home by midnight.'
QA = {'narration': {'verbatim_voices': ['P', 'G'], 'require_signoff': 'off'}}
GLOSSARY = {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'after_first': ['the platform'], 'never': ['ADC']}],
            'spoken': {'SQL': 'S Q L'}, 'retired': ['instantly']}


def _write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text if isinstance(text, str) else json.dumps(text, indent=1))


def _project(root, decide=DECIDE, close=CLOSE, qa=QA, film=None, glossary=None, flag='', more='', claims=None):
    for rel in ('vo_script.py', 'qa.json', 'film.json', 'glossary.json', 'claims.json'):
        if os.path.exists(os.path.join(root, rel)):
            os.remove(os.path.join(root, rel))
    _write(root, 'vo_script.py', VO % {'decide': decide, 'close': close, 'flag': flag, 'more': more})
    _write(root, 'film.json', dict({'name': 'film'}, **(film or {})))
    if qa is not None:
        _write(root, 'qa.json', qa)
    if glossary is not None:
        _write(root, 'glossary.json', glossary)
    if claims is not None:
        _write(root, 'claims.json', claims)


def selftest():
    import shutil
    import tempfile
    import time
    t0 = time.time()
    ok = [True, 0]
    tmp = tempfile.mkdtemp(prefix='narration_gate_')

    def t(cond, label, detail=''):
        ok[0], ok[1] = ok[0] and bool(cond), ok[1] + 1
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:260]) if detail and not cond else ''))

    def rows(ctx_extra=None, **kw):
        _project(tmp, **kw)
        ctx = {'project': tmp, 'name': 'film'}
        ctx.update(ctx_extra or {})
        out = run(ctx)
        return {n: (o, d) for n, o, d in out}, [n for n, _, _ in out]

    def nar(**kw):
        return {'narration': dict(QA['narration'], **kw)}
    try:
        NL = _lint_module(tmp)
        R, names = rows()
        t(names == GATE_NAMES and all(len(n) <= 18 for n in GATE_NAMES), 'one row per name, in order, each name 18 characters or fewer')
        t(all(o for o, _ in R.values()) and not any('warn:' in d for _, d in R.values()), 'an honest film passes all four rows with no warning', R)
        t('6 phases' in R['narration lint'][1] and 'product register, narrator N: contrast_pair 1/2' in R['narration devices'][1]
          and R['narration signoff'][1] == 'require_signoff is off',
          'the rows say what they read: the phases, the register, the narrator, and the statement of who decides as its one contrast', R)

        # ---- backward compatibility: a project with none of the new keys or files behaves as before
        R, _ = rows(qa={'banned_phrases': ['guaranteed']}, close='One platform. Zero delays. The best console, guaranteed, at 100%.')
        t(all(o and NOT_CONFIGURED in d for o, d in R.values()), 'no "narration" block and no glossary: every row passes as not configured, whatever the script says', R)
        R, _ = rows(qa=None, close='One platform. Zero delays.')
        t(all(o and NOT_CONFIGURED in d for o, d in R.values()), 'no qa.json at all: every row passes as not configured')
        t(not os.path.exists(os.path.join(tmp, 'vo', 'script_approval.json')) and not os.path.exists(os.path.join(tmp, '__pycache__')),
          'the gate writes nothing into the project')

        # ---- a second-language cut under test: the rules are English, so the rows stand down and say so
        loud = 'One platform. Zero delays. The best console, guaranteed, at 100%.'
        R, names = rows(ctx_extra={'variant': 'ja'}, close=loud)
        t(names == GATE_NAMES and all(R[n] == (True, VARIANT_NOTE % 'ja') for n in GATE_NAMES[:3]) and R['narration signoff'] == (True, 'require_signoff is off'),
          'a variant under test: the three rows of English rules pass with the second-language note; the sign-off row is judged (here it is switched off)', R)
        R, _ = rows(ctx_extra={'variant': None}, close=loud)
        t(not R['narration lint'][0] and not R['narration devices'][0] and not R['narration terms'][0], 'the same script as the film itself (no variant) fails as before', R)
        R, _ = rows(ctx_extra={'variant': 'ja'}, qa={'banned_phrases': ['guaranteed']}, close=loud)
        t(all(o and NOT_CONFIGURED in d for o, d in R.values()), 'a variant of a project with no "narration" block and no glossary: not configured, as for the film itself')

        # ---- narration lint
        R, _ = rows(decide='The duty manager holds train 610 for 4 minutes.')
        t(not R['narration lint'][0] and 'unspeakable decide' in R['narration lint'][1] and 'digits' in R['narration lint'][1] and R['narration devices'][0],
          'digits in a line fail narration lint, and only that row', R['narration lint'][1])
        R, _ = rows(decide='The duty manager ' + ' '.join(['holds the train and'] * 6) + ' then calls the driver.')
        t(not R['narration lint'][0] and 'breath' in R['narration lint'][1], 'a sentence of more than 26 words fails narration lint', R['narration lint'][1])
        R, _ = rows(decide='It holds the train at the east gate. It calls the driver on the radio. It tells the duty manager.')
        t(R['narration lint'][0] and 'warn:' in R['narration lint'][1] and 'same_start' in R['narration lint'][1], 'a memo-cadence finding rides on narration lint as a warning',
          R['narration lint'][1])
        R, _ = rows(decide='Held train: the six ten.', qa={'narration': {'verbatim_voices': ['N', 'G'], 'require_signoff': 'off'}})
        t(R['narration lint'][0] and 'label_colon decide' in R['narration lint'][1], 'a label and a colon in a verbatim line is a warning on the same row', R['narration lint'][1])
        R, _ = rows(film={'register': 'showreel', 'genre': 'pitch'})
        t(all(o for o, _ in R.values()) and 'no_ask close' in R['narration lint'][1], 'a pitch that ends with no invitation passes with a warning', R['narration lint'][1])
        R, _ = rows(film={'register': 'showreel'})
        t(all(o for o, _ in R.values()) and 'no_ask' not in R['narration lint'][1], 'a showreel that is not a pitch is not asked for an invitation: the two pitch warnings follow film.json "genre"',
          R['narration lint'][1])
        R, _ = rows(claims={'claims': [], 'not_claims': 5})
        t(not R['narration lint'][0] and 'claims.json "not_claims" is not a list' in R['narration lint'][1] and R['narration devices'][0],
          'a claims.json of the wrong shape fails narration lint and names the key: a finding, not a crashed gate', R['narration lint'][1])
        R, _ = rows(qa={'narration': {'verbatim_voices': ['analyst', 'lead'], 'require_signoff': 'off'}})
        t(all(o for o, _ in R.values()) and 'warn:' in R['narration lint'][1] and 'names no voice of this script' in R['narration lint'][1]
          and 'narrator N:' in R['narration devices'][1],
          'a list of verbatim voices copied from another film passes with a warning: the voice with the most words narrates', R['narration lint'][1])
        R, _ = rows(flag=', "draft": True')
        t(R['narration lint'][0] and 'warn:' in R['narration lint'][1] and 'draft' in R['narration lint'][1], 'a draft phase in a draft film is a warning')
        R, _ = rows(flag=', "draft": True', film={'status': 'approved'})
        t(not R['narration lint'][0] and 'draft' in R['narration lint'][1], 'a draft phase left in an approved film fails', R['narration lint'][1])

        # ---- narration devices
        R, _ = rows(close=CLOSE + ' No guesswork.')
        t(not R['narration devices'][0] and 'slogan 1, the product budget is 0' in R['narration devices'][1] and 'close#2 "No guesswork."' in R['narration devices'][1]
          and R['narration lint'][0] and R['narration terms'][0], 'a slogan fails narration devices with its phase and its words, and only that row', R['narration devices'][1])
        R, _ = rows(close=CLOSE + ' No guesswork.', film={'register': 'showreel'})
        t(R['narration devices'][0] and 'showreel register' in R['narration devices'][1] and 'slogan 1/1' in R['narration devices'][1],
          'the same line is the one slogan a showreel may keep', R['narration devices'][1])
        R, _ = rows(close=CLOSE + ' No guesswork. No delays.', film={'register': 'showreel'})
        t(not R['narration devices'][0] and 'slogan 2, the showreel budget is 1' in R['narration devices'][1], 'a second slogan is over the showreel budget', R['narration devices'][1])
        R, _ = rows(close=CLOSE + ' No guesswork.', qa=nar(budgets={'slogan': 1}))
        t(R['narration devices'][0], 'qa.json narration.budgets overrides a number')
        R, _ = rows(close=CLOSE + ' No guesswork.', qa=nar(waive=[{'rule': 'slogan', 'phase': 'close', 'reason': 'the owner asked for this line'}]))
        t(R['narration devices'][0] and 'warn:' in R['narration devices'][1] and 'the owner asked for this line' in R['narration devices'][1],
          'a waived device passes with a warning that carries the reason', R['narration devices'][1])
        R, _ = rows(decide='No guesswork. The duty manager holds the train.', qa={'narration': {'verbatim_voices': ['N', 'G'], 'require_signoff': 'off'}})
        t(R['narration devices'][0], 'a line by a voice listed as verbatim is outside the device counts')
        R, _ = rows(more=', "extra": {"phases": [{"name": "x", "voice": "N", "text": "One platform. Zero delays."}]}')
        t(R['narration devices'][0] and '6 phases' in R['narration lint'][1], 'only the scene named by film.json "name" is read when it is a scene')
        R, _ = rows(more=', "extra": {"phases": [{"name": "x", "voice": "N", "text": "The board is clear. One platform. Zero delays."}]}', film={'name': 'other'},
                    ctx_extra={'name': 'other'})
        t(not R['narration devices'][0] and '7 phases' in R['narration lint'][1], 'every scene is read when the film name is not a scene', R['narration devices'][1])

        # ---- narration terms
        R, _ = rows(glossary=GLOSSARY, decide='The ADC shows the hold, and Acme Data Cloud records it.')
        t(not R['narration terms'][0] and '"ADC" is a never form' in R['narration terms'][1] and R['narration devices'][0], 'a glossary never form in a spoken line fails narration terms',
          R['narration terms'][1])
        R, _ = rows(glossary=GLOSSARY, decide='Data Cloud shows the hold, and Acme Data Cloud records it.')
        t(not R['narration terms'][0] and 'before the first full' in R['narration terms'][1], 'a short form before the first full name fails', R['narration terms'][1])
        R, _ = rows(glossary=GLOSSARY, decide='Acme Data Cloud shows the hold, and the platform records it.')
        t(R['narration terms'][0], 'the full name first and "the platform" after it passes', R['narration terms'][1])
        R, _ = rows(glossary=GLOSSARY, decide='The board updates instantly.')
        t(not R['narration terms'][0] and 'retired word' in R['narration terms'][1], 'a retired word fails', R['narration terms'][1])
        R, _ = rows(qa=dict(QA, banned_phrases=['generally available']), decide='The feature is generally available.')
        t(not R['narration terms'][0] and 'banned phrase' in R['narration terms'][1], 'a banned phrase of qa.json fails', R['narration terms'][1])
        R, _ = rows(decide='Acme Console is the fastest way to hold a train.')
        t(not R['narration terms'][0] and '"fastest"' in R['narration terms'][1], 'a superlative with no sourced claim fails', R['narration terms'][1])
        R, _ = rows(decide='Acme Console is the fastest way to hold a train.',
                    claims={'claims': [{'phrase': 'the fastest way to hold a train', 'source': 'runs/bench.log, three runs'}]})
        t(R['narration terms'][0] and 'warn:' not in R['narration terms'][1], 'the same line inside a claim that has a source passes', R['narration terms'][1])
        R, _ = rows(decide='Every train is held by the duty manager.')
        t(R['narration terms'][0] and 'warn:' in R['narration terms'][1] and '1 sweeping word' in R['narration terms'][1] and '"Every" in decide#1' in R['narration terms'][1],
          'a sweeping word passes with a warning for the owner of the facts', R['narration terms'][1])
        R, _ = rows(film={'glossary': 'terms.json'})
        t(not R['narration terms'][0] and 'terms.json' in R['narration terms'][1] and R['narration lint'][0], 'a glossary that film.json names and that is missing fails narration terms',
          R['narration terms'][1])
        R, _ = rows(qa={}, glossary=GLOSSARY, decide='The ADC shows the hold. One platform. Zero delays. It is the best console.')
        t(not R['narration terms'][0] and '"ADC"' in R['narration terms'][1] and 'best' not in R['narration terms'][1]
          and all(R[n][0] and NOT_CONFIGURED in R[n][1] for n in GATE_NAMES if n != 'narration terms'),
          'a glossary and no "narration" block: the spoken lines are held to the glossary, and nothing else is checked', R)
        R, _ = rows(qa={}, glossary=GLOSSARY)
        t(all(o for o, _ in R.values()) and 'not configured' in R['narration terms'][1], 'the same project with clean lines passes')

        # ---- narration signoff
        R, _ = rows(qa=nar(require_signoff='warn'))
        t(R['narration signoff'][0] and R['narration signoff'][1].startswith('warn: no vo/script_approval.json') and 'approve --by' in R['narration signoff'][1],
          'require_signoff warn and no sign-off: passes with a warning and the command', R['narration signoff'][1])
        R, _ = rows(qa={'narration': {'verbatim_voices': ['P', 'G']}})
        t(R['narration signoff'][0] and 'warn:' in R['narration signoff'][1], 'a "narration" block with no require_signoff key warns')
        R, _ = rows(qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'no vo/script_approval.json' in R['narration signoff'][1], 'require_signoff require and no sign-off: fails', R['narration signoff'][1])
        NL.approve(tmp, 'A. Reviewer', 'human', 'read aloud')
        signed = open(os.path.join(tmp, 'vo', 'script_approval.json'), encoding='utf-8').read()
        R, _ = rows(qa=nar(require_signoff='require'))
        t(R['narration signoff'] == (True, 'signed off by A. Reviewer'), 'a sign-off of the script as it is passes', R['narration signoff'])
        R, _ = rows(qa=nar(require_signoff='require'), close=CLOSE.replace('last', 'late'))
        t(not R['narration signoff'][0] and 'changed after the sign-off' in R['narration signoff'][1], 'a word changed after the sign-off: stale, and require fails', R['narration signoff'][1])
        R, _ = rows(qa=nar(require_signoff='warn'), close=CLOSE.replace('last', 'late'))
        t(R['narration signoff'][0] and 'warn:' in R['narration signoff'][1], 'the same stale sign-off under warn passes with a warning')
        _project(tmp)
        NL.approve(tmp, 'the build agent', 'delegated')
        R, _ = rows(qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'delegated' in R['narration signoff'][1], 'a delegated sign-off does not satisfy require: nobody read the script aloud', R['narration signoff'][1])
        R, _ = rows(qa=nar(require_signoff='warn'))
        t(R['narration signoff'][0] and 'warn:' in R['narration signoff'][1] and 'delegated' in R['narration signoff'][1], 'and passes with a warning under warn')
        R, _ = rows(qa=nar(require_signoff='always'))
        t(not R['narration signoff'][0] and 'use off, warn or require' in R['narration signoff'][1], 'an unknown require_signoff value fails')
        shutil.rmtree(os.path.join(tmp, 'vo'), ignore_errors=True)
        t(json.loads(signed)['by'] == 'A. Reviewer' and json.loads(signed)['mode'] == 'human', 'the sign-off on file names who signed and how')

        # ---- narration signoff on a second-language run: the variant's own script and its own record
        de = {'variants': [{'lang': 'de', 'script': 'vo_script_de.py'}]}
        var = {'variant': 'de', 'name': 'film_de'}
        _write(tmp, 'vo_script_de.py', VO_DE % 'Heute Abend fuhren beide Zuege puenktlich ab.')
        _project(tmp, film=de)
        NL.approve(tmp, 'A. Reviewer', 'human', 'read aloud')                       # the source script is signed; the German one is not
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'no vo/script_approval.vo_script_de.json' in R['narration signoff'][1]
          and 'narration_lint.py approve vo_script_de.py --by' in R['narration signoff'][1] and all(R[n] == (True, VARIANT_NOTE % 'de') for n in GATE_NAMES[:3]),
          'a variant under test and require: the sign-off of the source script does not sign the second-language script, and the row names the command',
          R['narration signoff'][1])
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='warn'))
        t(R['narration signoff'][0] and R['narration signoff'][1].startswith('warn: no vo/script_approval.vo_script_de.json'), 'the same under warn passes with a warning',
          R['narration signoff'][1])
        NL.approve(tmp, 'A. Reader', 'human', 'read aloud in German', script='vo_script_de.py')
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='require'))
        t(R['narration signoff'][0] and R['narration signoff'][1].startswith('signed off by A. Reader') and 'warn:' not in R['narration signoff'][1],
          'the variant\'s own sign-off passes require', R['narration signoff'][1])
        R, _ = rows(ctx_extra=dict(var, cfg=dict(de, name='film_de'), phases=[{'name': 'x', 'voice': 'N', 'text': 'never read'}]), film=de, qa=nar(require_signoff='require'))
        t(R['narration signoff'][0], 'the film.json a gate context carries names the variant\'s script, and the script file is read before the context\'s phases')
        _write(tmp, 'vo_script_de.py', VO_DE % 'Heute Abend fuhren beide Zuege verspaetet ab.')
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'changed after the sign-off by A. Reader' in R['narration signoff'][1], 'a word of the variant changed after its sign-off: stale, and require fails',
          R['narration signoff'][1])
        NL.approve(tmp, 'the build agent', 'delegated', script='vo_script_de.py')
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'delegated' in R['narration signoff'][1], 'a delegated sign-off of the variant does not satisfy require', R['narration signoff'][1])
        spaced = {'variants': [{'lang': 'de', 'script': 'second cut/vo script de.py'}]}
        _write(tmp, 'second cut/vo script de.py', VO_DE % 'Heute Abend fuhren beide Zuege puenktlich ab.')
        R, _ = rows(ctx_extra=var, film=spaced, qa=nar(require_signoff='require'))
        t(not R['narration signoff'][0] and 'no vo/script_approval.vo script de.json' in R['narration signoff'][1]
          and 'approve "second cut/vo script de.py" --by' in R['narration signoff'][1],
          'a variant script in a folder with a space: its record is named after the file, and the command the row names quotes the path', R['narration signoff'][1])
        shutil.rmtree(os.path.join(tmp, 'second cut'), ignore_errors=True)
        os.remove(os.path.join(tmp, 'vo_script_de.py'))
        R, _ = rows(ctx_extra=var, film=de, qa=nar(require_signoff='warn'))
        t(not R['narration signoff'][0] and 'the narration of the de cut was not read (no vo_script_de.py)' in R['narration signoff'][1],
          'a variant whose script is not there fails the sign-off row as a missing input', R['narration signoff'][1])
        R, _ = rows(ctx_extra=var, film=de, qa={}, glossary=GLOSSARY)
        t(R['narration signoff'][0] and NOT_CONFIGURED in R['narration signoff'][1], 'a variant of a project with a glossary and no "narration" block: the sign-off row is not configured')
        R, _ = rows(qa=nar(require_signoff='require'))
        t(R['narration signoff'][0] and R['narration signoff'][1] == 'signed off by A. Reviewer', 'and the film itself still reads vo/script_approval.json', R['narration signoff'])
        shutil.rmtree(os.path.join(tmp, 'vo'), ignore_errors=True)

        # ---- inputs that are configured and cannot be read
        _project(tmp)
        os.remove(os.path.join(tmp, 'vo_script.py'))
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film'})}
        t(not any(o for o, _ in R.values()) and 'no vo_script.py' in R['narration lint'][1], 'configured and no narration to read: every row fails', R['narration lint'][1])
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film', 'phases': [{'name': 'a', 'voice': 'N', 'text': 'Train 610 is held.'}]})}
        t(not R['narration lint'][0] and 'unspeakable a' in R['narration lint'][1] and 'read from the gate context' in R['narration terms'][1],
          'the phases a gate context carries are read when the script cannot be', R['narration lint'][1])
        _write(tmp, 'vo_script.py', 'raise RuntimeError("broken script")\n')
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film'})}
        t(not R['narration devices'][0] and 'could not be loaded' in R['narration devices'][1] and not os.path.exists(os.path.join(tmp, '__pycache__')),
          'a script that raises is reported, and no .pyc is left in the project', R['narration devices'][1])
        _project(tmp)
        _write(tmp, 'qa.json', '{"narration": ')
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film'})}
        t(not R['narration lint'][0] and 'qa.json' in R['narration lint'][1], 'a qa.json that cannot be parsed fails: the block may be in it', R['narration lint'][1])
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film', 'qa': {'narration': {'require_signoff': 'off'}}, 'cfg': {'name': 'film', 'register': 'boardroom'}})}
        t(all(o for o, _ in R.values()) and 'boardroom register' in R['narration devices'][1], 'the qa.json and film.json a gate context carries are the ones that count', R)
        _project(tmp)
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film', '_narration_lint_dirs': [os.path.join(tmp, 'nowhere')]})}
        t(not any(o for o, _ in R.values()) and 'narration_lint.py not found' in R['narration lint'][1], 'configured and no narration_lint.py: every row fails and says what to copy')
        _project(tmp, qa={})
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film', '_narration_lint_dirs': [os.path.join(tmp, 'nowhere')]})}
        t(all(o and NOT_CONFIGURED in d for o, d in R.values()), 'not configured and no narration_lint.py: skipped, as on 5.2')
        R = {n: (o, d) for n, o, d in run({'project': tmp, 'name': 'film', 'qa': {'narration': {'waive': 7}}})}
        t(len(R) == 4 and all(isinstance(o, bool) for o, _ in R.values()), 'a malformed block gives four rows, never an exception', R)

        # ---- the shipped Acme example, as a note only: vo_script.example.py and qa.example.json have other owners
        film_dir = os.path.dirname(HERE)
        ex = {'vo_script.py': 'vo_script.example.py', 'film.json': 'film.example.json', 'claims.json': 'claims.example.json',
              'glossary.json': 'templates/glossary.example.json'}
        if all(os.path.exists(os.path.join(film_dir, v)) for v in ex.values()):
            ex_dir = os.path.join(tmp, 'acme')
            for dst, src in ex.items():
                _write(ex_dir, dst, open(os.path.join(film_dir, src), encoding='utf-8').read())
            for n, o, d in run({'project': ex_dir, 'name': 'film', 'qa': {'narration': {'require_signoff': 'off'}}}):
                print('  note  the shipped Acme example %s %s (not counted here): %s' % ('keeps to' if o else 'does not yet keep to', n, d[:170]))
        else:
            print('  note  the shipped example files are not beside this gate: that look was skipped')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nnarration_gate.py selftest: %s  (%d checks, %.1f s)' % ('PASS' if ok[0] else 'FAIL', ok[1], time.time() - t0))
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
