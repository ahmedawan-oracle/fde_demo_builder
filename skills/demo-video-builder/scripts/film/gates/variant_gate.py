# -*- coding: utf-8 -*-
"""variant_gate.py - a second-language cut keeps every cue of the picture, in the picture's order.  (qa_film.py plug-in, v5.3)

  variant cues    film.json "variants": [{"lang": "ja", "script": "vo_script_ja.py", "output": "out/<title>_JA.mp4"}].
                  For every variant the row recomputes the language clock from what is on disk (tools/lang_clock.py)
                  and FAILS when
                    * the two narrations do not have the same phases, in the same order
                    * an anchor does not hold: its source word or its target text is not spoken that often, it pins
                      one word twice, or it would turn the order of two cues round (the row names it)
                    * the files are missing or stale: vo/<name>_<lang>_cues.json, scenes/timing_<name>_<lang>.js and
                      its _data.js twin must hold exactly this clock. They go stale when either narration is voiced
                      again, when the anchors change, and when the generator rewrites the timing file with the
                      target tokens. The fix is one command: python tools/lang_clock.py --lang <lang>
                    * a cue of the picture does not resolve on the target clock, or two cues change places
                    * the target script does not keep the source script's phase names
                  The clock holds the source words in their source order with times that never go backwards, so
                  every cue that resolves in the source film resolves in the variant, and no two cues can change
                  places. The row checks that property on the files, then names the cues it read from the scene
                  sources (check_cues.js, through node) so a failure points at a word.
                  warn:  a highlight cue (cue: / until: [phase, word]) with no anchor is placed by its relative
                         position in the line, which can be a second early or late in another language.
                         qa.json "variant_cues": {"unpinned": "warn" | "fail" | "off"} (default "warn").
                  warn:  a variant that has no narration at all yet, while another film is under test. When the
                         variant itself is under test (the film's name is <name>_<lang>) that is a FAIL.
                         qa.json "variant_cues": {"unvoiced": "fail"} makes it a FAIL for every film of the project.
                  warn:  the variant's generated scene, scenes/<scene>_<lang>.html, is not the scene as it is now
                         (the scene was edited after it was made, or it was edited by hand). A FAIL when the variant
                         itself is under test: its film was rendered from that file. A scene never made is not checked.
                  warn:  a seam or reveal row whose time is typed in seconds ("cut": 12.4). A cue expression moves
                         with the language clock; a typed number stays where the source film had it.
                  Without node the cues are not named; the clock itself is still checked and the detail says so.
                  qa.json "variant_cues": false switches the row off; {"files": [...]} names the files to read
                  for cues (default: the scene, scenes/shots.js, seams.json, reveals.json, qa.json "authored").
                  No "variants" in film.json: "not configured - skipped". A 5.2 project is not touched.
                  A film.json that cannot be read FAILS: the variants are unknown, not absent.

    python gates/variant_gate.py --selftest        synthetic two-language projects in a temporary folder
    python gates/variant_gate.py <project>         exit 1 when the row fails
Reference: references/second-language.md.
"""
import importlib
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['variant cues']
ROW = GATE_NAMES[0]


def _tool(project):
    """tools/lang_clock.py beside this gate, or the project's copy."""
    for d in (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'lang_clock.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('lang_clock')
    raise ImportError('tools/lang_clock.py not found')


def _film(ctx):
    """film.json from the project (the variants and the source name live there), else ctx['cfg'].
    → (cfg, error). A variant build may hand over a cfg whose name is already <name>_<lang>; the file is the source."""
    project = ctx.get('project') or '.'
    p = os.path.join(project, 'film.json')
    if os.path.exists(p):
        try:
            with open(p, encoding='utf-8') as fh:
                doc = json.load(fh)
        except (OSError, ValueError) as e:
            return None, 'film.json cannot be read (%s): the variants are unknown' % str(e)[:80]
        if not isinstance(doc, dict):
            return None, 'film.json is not a JSON object: the variants are unknown'
        return doc, ''
    cfg = ctx.get('cfg')
    return (cfg if isinstance(cfg, dict) else {}), ''


def _clip(items, n=3):
    items = list(items)
    return '; '.join(items[:n]) + (' (+%d more)' % (len(items) - n) if len(items) > n else '')


def check_variant(LC, project, cfg, entry, ctx, opts):
    """One variant → (ok, text, warns)."""
    lang = entry['lang']
    fix = 'run python tools/lang_clock.py --lang %s' % lang
    R = LC.resolve(project, lang, cfg=cfg)
    P = R['paths']
    under_test = ctx.get('name') == R['target'] or ctx.get('variant') == lang
    script = entry.get('script')
    if script and not os.path.exists(os.path.join(project, str(script))):
        return False, 'script %s is missing' % script, []
    early = LC.script_findings(project, R)
    if not any(os.path.exists(P[k]) for k in ('target_phases', 'target_words', 'cues', 'timing', 'timing_data')):
        why = 'not voiced yet (vo/%s_phases.json)' % R['target']
        if early:
            return False, _clip(early, 2), []
        if under_test or opts.get('unvoiced', 'warn') == 'fail':
            return False, why, []
        return True, '', [why]
    try:
        res = LC.make(project, lang, cfg=cfg)
    except (FileNotFoundError, ValueError) as e:
        return False, str(e)[:200], []
    if res['fatal']:
        return False, _clip(res['findings'], 2), []
    problems = list(early) + list(res['findings'])
    stale = LC.on_disk(res)
    if stale:
        problems.append('%s%s: %s' % (stale[0], ' (and %d more file%s)' % (len(stale) - 1, '' if len(stale) == 2 else 's') if len(stale) > 1 else '', fix))
    try:
        with open(P['source_words'], encoding='utf-8-sig') as fh:
            SW = json.load(fh)
    except (OSError, ValueError):
        SW = {}
    SW = SW if isinstance(SW, dict) else {}
    dur = {p['name']: float(p['dur']) for p in res['phases']['phases']}
    for ph, cues in res['cues'].items():                        # the property the row stands on, asserted on the clock itself
        src = SW.get(ph) or []
        if [c.get('w') for c in cues] != [w.get('w') for w in src]:
            problems.append('%s: the clock does not hold the source words in their order' % ph)
        elif any(b['t'] < a['t'] for a, b in zip(cues, cues[1:])) or any(not (0 <= c['t'] <= dur[ph] + 0.002) for c in cues):
            problems.append('%s: a word goes backwards or leaves its phase' % ph)
    warns, said = [], '%d phases, %d words' % (res['stats']['phases'], res['stats']['words'])
    behind = LC.scene_on_disk(project, lang, cfg=cfg)           # the generated scene of the variant, when one was made
    if behind:
        (problems if under_test else warns).append('%s: %s --scene, or build the variant again' % (behind, fix))
    doc, note = LC.gather_cues(project, source=res['source'], files=opts.get('files'), cfg=cfg, qa=ctx.get('qa'))
    if doc is None:
        said += ', %d of %d anchors pinned; cues not named (%s)' % (res['stats']['pinned'], res['stats']['anchors'], note)
    else:
        view = LC.cue_view(res, doc, SW)
        for c in view['unresolved']:
            problems.append("cue '%s'%s in %s (%s:%s) is %s" % (c['word'], ' #%d' % c['n'] if c['n'] > 1 else '', c['phase'], c['file'], c['line'], c['why']))
        for a, b in view['inversions']:
            problems.append("cue '%s' (%s) now comes after '%s' (%s)" % (a['word'], a['phase'], b['word'], b['phase']))
        said += ', %d cues in order, %d of %d anchors pinned' % (len(view['cues']), res['stats']['pinned'], res['stats']['anchors'])
        loose = [c for c in view['loose'] if c['kind'] in ('cue', 'until')]
        mode = opts.get('unpinned', 'warn')
        if loose and mode != 'off':
            names = ['%s:%s' % (c['phase'], c['word']) for c in loose]
            text = '%d highlight cue%s with no anchor (%s%s): placed by position, check the frame or pin %s' % (
                len(loose), '' if len(loose) == 1 else 's', ', '.join(names[:4]), ', +%d more' % (len(names) - 4) if len(names) > 4 else '', 'it' if len(loose) == 1 else 'them')
            if mode == 'fail':
                problems.append(text)
            else:
                warns.append(text)
    if problems:
        return False, _clip(problems, 3), warns
    return True, said, warns


def run(ctx):
    project = ctx.get('project') or '.'
    cfg, err = _film(ctx)
    if cfg is None:
        return [(ROW, False, err)]
    raw = cfg.get('variants')
    if raw is None or raw == []:
        return [(ROW, True, 'not configured - skipped (film.json has no variants)')]
    opts = (ctx.get('qa') or {}).get('variant_cues')
    if opts is False:
        return [(ROW, True, 'switched off in qa.json (variant_cues: false)')]
    opts = opts if isinstance(opts, dict) else {}
    if opts.get('unpinned', 'warn') not in ('warn', 'fail', 'off'):
        return [(ROW, False, 'qa.json variant_cues.unpinned is "%s": use warn, fail or off' % opts.get('unpinned'))]
    if opts.get('unvoiced', 'warn') not in ('warn', 'fail'):
        return [(ROW, False, 'qa.json variant_cues.unvoiced is "%s": use warn or fail' % opts.get('unvoiced'))]
    if opts.get('files') is not None:
        if not isinstance(opts['files'], list):
            return [(ROW, False, 'qa.json variant_cues.files is a list of paths')]
        opts = dict(opts, files=[os.path.join(project, str(f)) for f in opts['files'] if os.path.isfile(os.path.join(project, str(f)))])
    if not isinstance(raw, list) or not all(isinstance(v, dict) and isinstance(v.get('lang'), str) and v['lang'].strip() for v in raw):
        return [(ROW, False, 'film.json variants is a list of {"lang", "script", "output"}: an entry has no "lang"')]
    langs = [v['lang'] for v in raw]
    odd = [x for x in langs if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*', x)]
    if odd:
        return [(ROW, False, 'film.json variants: the language code "%s" is not letters, digits and hyphens (ja, pt-BR)' % odd[0][:20])]
    twice = sorted(set(x for x in langs if langs.count(x) > 1))
    if twice:
        return [(ROW, False, 'film.json variants lists %s twice' % ', '.join(twice))]
    try:
        LC = _tool(project)
    except ImportError as e:
        return [(ROW, False, '%s: the variants cannot be checked' % e)]
    ok, parts, warns, made = True, [], [], False
    for entry in raw:
        good, text, w = check_variant(LC, project, cfg, entry, ctx, opts)
        ok = ok and good
        if text:
            parts.append('%s%s: %s' % ('' if good or len(raw) == 1 else 'FAIL ', entry['lang'], text))   # with several variants, say which one fails
        warns += ['%s %s' % (entry['lang'], x) for x in w]
        made = made or bool(text)                               # this variant has a narration, so its clock matters
    typed = LC.typed_seconds(project, ctx.get('qa')) if made else []
    if typed:
        warns.append('%d cut%s typed in seconds (%s%s) will not move with a language clock: key %s to a word or a phase' % (
            len(typed), '' if len(typed) == 1 else 's', ', '.join(typed[:3]), ', ...' if len(typed) > 3 else '', 'it' if len(typed) == 1 else 'them'))
    detail = ' | '.join(parts)
    if warns:
        detail += ('; ' if detail else '') + 'warn: ' + '; '.join(warns)
    return [(ROW, ok, detail[:600])]


# ---------------------------------------------------------------- selftest
def selftest():
    import shutil
    import tempfile
    root = tempfile.mkdtemp(prefix='variant_gate_')
    ok = True
    count = [0]

    def t(cond, msg):
        nonlocal ok
        count[0] += 1
        ok = ok and bool(cond)
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))

    def row(project, **ctx):
        base = {'project': project, 'name': 'film', 'qa': {}}
        base.update(ctx)
        r = run(base)
        return r[0][1], r[0][2]

    try:
        LC = _tool(root)
        have_node = bool(shutil.which('node'))
        fresh = lambda name: os.path.join(root, name)

        def build(name, anchors=LC.GOOD_ANCHORS, make=True):
            d = fresh(name)
            LC._fixture(d, anchors)
            if make:
                LC.write(LC.make(d, 'ja'))
            return d

        # ---- not configured: a 5.2 project is left alone
        empty = fresh('empty')
        os.makedirs(empty)
        good, d = row(empty)
        t(good and d.startswith('not configured - skipped'), 'no film.json: not configured - skipped')
        json.dump({'name': 'film', 'scene': 'scenes/film.html', 'captions': {'config': 'scenes/captions.json'}}, open(os.path.join(empty, 'film.json'), 'w'))
        good, d = row(empty, cfg={'name': 'film'}, timeline={'total': 30, 'shots': []}, words=None, vo_phases=None)
        t(good and d.startswith('not configured - skipped') and os.listdir(empty) == ['film.json'], 'a 5.2 film.json with no variants: skipped, nothing read, nothing written')
        json.dump({'name': 'film', 'variants': []}, open(os.path.join(empty, 'film.json'), 'w'))
        t(row(empty)[1].startswith('not configured - skipped'), 'an empty variants list: skipped')
        open(os.path.join(empty, 'film.json'), 'w').write('{"name": "film", "variants": [')
        good, d = row(empty)
        t(not good and 'cannot be read' in d, 'a film.json that cannot be read FAILS: the variants are unknown, not absent')
        json.dump({'name': 'film', 'variants': [{'script': 'vo_script_ja.py'}]}, open(os.path.join(empty, 'film.json'), 'w'))
        good, d = row(empty)
        t(not good and 'has no "lang"' in d, 'a variant with no language FAILS')
        json.dump({'name': 'film', 'variants': [{'lang': 'ja'}, {'lang': 'ja'}]}, open(os.path.join(empty, 'film.json'), 'w'))
        t(not row(empty)[0] and 'lists ja twice' in row(empty)[1], 'a language listed twice FAILS')
        json.dump({'name': 'film', 'variants': [{'lang': '../ja'}]}, open(os.path.join(empty, 'film.json'), 'w'))
        t(not row(empty)[0] and 'is not letters, digits and hyphens' in row(empty)[1], 'a language code that is not letters, digits and hyphens FAILS')

        # ---- a variant that follows the rules passes, without a warning
        p = build('good')
        good, d = row(p)
        want = 'ja: 3 phases, 37 words, 9 cues in order, 9 of 9 anchors pinned' if have_node else 'ja: 3 phases, 37 words, 9 of 9 anchors pinned; cues not named (node is not on the path)'
        t(good and d == want, 'a clock made from anchors that hold passes with no warning: %s' % d)
        good, d = row(p, name='film_ja')
        t(good and 'warn:' not in d, 'the same when the variant itself is the film under test')
        t(row(p, qa={'variant_cues': False}) == (True, 'switched off in qa.json (variant_cues: false)'), 'qa.json variant_cues: false switches the row off')
        json.dump({'seams': [{'id': 'open->risk', 'cut': 'P.risk'}, {'id': 'risk->plan', 'cut': "wt('plan','planner') - 0.2"}]}, open(os.path.join(p, 'seams.json'), 'w'))
        good, d = row(p)
        t(good and 'warn:' not in d, 'seam cuts keyed to a phase or a word: no warning')
        json.dump({'seams': [{'id': 'open->risk', 'cut': 'P.risk'}, {'id': 'risk->plan', 'cut': 9.4}]}, open(os.path.join(p, 'seams.json'), 'w'))
        good, d = row(p)
        t(good and d.endswith('warn: 1 cut typed in seconds (seams.json risk->plan) will not move with a language clock: key it to a word or a phase'),
          'a seam cut typed in seconds: a warning, since it stays where the source film had it')
        os.remove(os.path.join(p, 'seams.json'))

        # ---- highlight cues with no anchor: a warning by default
        p = build('loose', anchors=None)
        good, d = row(p)
        if have_node:
            t(good and 'warn: ja 3 highlight cues with no anchor (risk:nine, risk:hospital, plan:approves)' in d and '0 of 0 anchors pinned' in d,
              'no anchors: the highlight cues are placed by position and the row warns, naming them')
            good, d = row(p, qa={'variant_cues': {'unpinned': 'off'}})
            t(good and 'warn:' not in d, 'unpinned: off drops the warning')
            good, d = row(p, qa={'variant_cues': {'unpinned': 'fail'}})
            t(not good and d.startswith('ja: 3 highlight cues with no anchor'), 'unpinned: fail turns it into a failure')
            good, d = row(p, qa={'variant_cues': {'files': ['scenes/film.html']}})
            t(good and 'warn:' not in d and '2 cues in order' in d, 'variant_cues.files names the files to read: the scene alone has no highlight')
        else:
            t(good and 'cues not named' in d, 'node not found: the highlight warning is not exercised (skipped)')
        good, d = row(p, qa={'variant_cues': {'unpinned': 'maybe'}})
        t(not good and 'use warn, fail or off' in d, 'an unknown unpinned setting FAILS instead of being ignored')
        orig = LC.gather_cues
        LC.gather_cues = lambda *a, **k: (None, 'node is not on the path')
        try:
            good, d = row(build('nonode'))
        finally:
            LC.gather_cues = orig
        t(good and d == 'ja: 3 phases, 37 words, 9 of 9 anchors pinned; cues not named (node is not on the path)', 'without node the clock is still checked and the detail says the cues were not named')

        # ---- not voiced yet
        p = build('unvoiced', make=False)
        for f in ('film_ja_phases.json', 'film_ja_words.json'):
            os.remove(os.path.join(p, 'vo', f))
        good, d = row(p)
        t(good and d == 'warn: ja not voiced yet (vo/film_ja_phases.json)', 'a variant with no narration yet is a warning while the source film is under test')
        good, d = row(p, name='film_ja')
        t(not good and d == 'ja: not voiced yet (vo/film_ja_phases.json)', 'and a FAIL when the variant itself is under test')
        good, d = row(p, qa={'variant_cues': {'unvoiced': 'fail'}})
        t(not good and d == 'ja: not voiced yet (vo/film_ja_phases.json)', 'unvoiced: fail makes it a FAIL for the source film too')
        good, d = row(p, qa={'variant_cues': {'unvoiced': 'later'}})
        t(not good and 'use warn or fail' in d, 'an unknown unvoiced setting FAILS instead of being ignored')
        os.remove(os.path.join(p, 'vo_script_ja.py'))
        good, d = row(p)
        t(not good and 'script vo_script_ja.py is missing' in d, 'a variant whose script file is missing FAILS')
        p = build('unvoiced2', make=False)
        for f in ('film_ja_phases.json', 'film_ja_words.json'):
            os.remove(os.path.join(p, 'vo', f))
        LC._put(os.path.join(p, 'vo_script_ja.py'), 'SCENES = {"film_ja": {"phases": [{"name": "open", "voice": "n", "text": "x"}]}}\n')
        good, d = row(p)
        t(not good and 'does not keep the source phase names' in d and 'missing risk, plan' in d, 'a target script that drops phases FAILS before any voice exists')

        # ---- missing and stale files
        p = build('nofiles', make=False)
        good, d = row(p)
        t(not good and 'vo/film_ja_cues.json is missing' in d and 'run python tools/lang_clock.py --lang ja' in d, 'a voiced variant with no clock FAILS and names the command')
        p = build('half')
        os.remove(os.path.join(p, 'vo', 'film_ja_words.json'))
        good, d = row(p)
        t(not good and 'vo/film_ja_words.json is missing' in d, 'a clock whose target narration has gone FAILS')
        p = build('stale_anchor')
        A = json.load(open(os.path.join(p, 'anchors.json'), encoding='utf-8'))
        A['ja']['risk'][1] = ['nine', 1, '病院', 1]
        A['ja']['risk'].pop()
        json.dump(A, open(os.path.join(p, 'anchors.json'), 'w', encoding='utf-8'), ensure_ascii=False)
        good, d = row(p)
        t(not good and "film_ja_cues.json is stale: risk 'transformers' is at 1.479 s, the clock puts it at 1.583 s (and 2 more files): run python tools/lang_clock.py --lang ja" in d,
          'anchors changed after the clock was made: stale, with the first word that moved and the command that fixes it')
        p = build('stale_source')
        sw = os.path.join(p, 'vo', 'film_words.json')
        W = json.load(open(sw))
        W['plan'].insert(5, {'t': 1.9, 'w': 'then'})
        json.dump(W, open(sw, 'w'))
        good, d = row(p)
        t(not good and 'stale' in d and 'plan holds 13 words, the clock 14' in d, 'the source narration voiced again: stale')
        p = build('stale_target')
        tw = os.path.join(p, 'vo', 'film_ja_words.json')
        W = json.load(open(tw, encoding='utf-8'))
        for w in W['risk'][12:]:
            w['t'] = round(w['t'] + 0.4, 3)
        json.dump(W, open(tw, 'w'))
        good, d = row(p)
        t(not good and 'stale' in d, 'the target narration voiced again: stale')
        p = build('overwritten')
        W = json.load(open(os.path.join(p, 'vo', 'film_ja_words.json'), encoding='utf-8'))
        PH = json.load(open(os.path.join(p, 'vo', 'film_ja_phases.json')))
        LC._put(os.path.join(p, 'scenes', 'timing_film_ja.js'), 'window.PHASES=%s;\nwindow.WORDS=%s;\n' % (json.dumps(PH), json.dumps(W)))
        LC._put(os.path.join(p, 'scenes', 'timing_film_ja_data.js'), 'module.exports=' + json.dumps({'PHASES': PH, 'WORDS': W}) + ';\n')
        good, d = row(p)
        t(not good and "scenes/timing_film_ja_data.js does not hold this clock: open holds 13 words, the clock 9 (and 1 more file)" in d,
          'the generator wrote the timing files again (target tokens): the row FAILS and says what the file holds')

        # ---- the generated scene of the variant
        p = build('scene')
        LC.variant_scene(p, 'ja')
        good, d = row(p, name='film_ja', variant='ja')
        t(good and 'warn:' not in d, 'a variant scene that is the scene with the timing file changed passes, also under test')
        with open(os.path.join(p, 'scenes', 'film.html'), 'a', encoding='utf-8', newline='') as fh:
            fh.write('<!-- one more shot -->\n')
        good, d = row(p)
        t(good and 'warn: ja scenes/film_ja.html is not the scene scenes/film.html as it is now' in d and 'run python tools/lang_clock.py --lang ja --scene' in d,
          'the scene edited after the variant scene was made: a warning while the source film is under test, with the command')
        good, d = row(p, variant='ja')
        t(not good and d.startswith('ja: scenes/film_ja.html is not the scene scenes/film.html as it is now'), 'and a FAIL when the variant is under test: its film was rendered from that file')
        LC.variant_scene(p, 'ja')
        t(row(p, variant='ja') == (True, 'ja: 3 phases, 37 words, 9 cues in order, 9 of 9 anchors pinned' if have_node else 'ja: 3 phases, 37 words, 9 of 9 anchors pinned; cues not named (node is not on the path)'),
          'making the variant scene again clears it')

        # ---- anchors that do not hold
        bad = json.loads(json.dumps(LC.GOOD_ANCHORS))
        bad['ja']['risk'][1] = ['nine', 1, '十台', 1]
        p = build('missing_anchor', anchors=bad)
        good, d = row(p)
        t(not good and "risk: 'nine' -> '十台' is missing: the target says '十台' 0 times" in d, 'an anchor whose target text is not spoken FAILS, even though the clock on disk is current')
        bad = json.loads(json.dumps(LC.GOOD_ANCHORS))
        bad['ja']['plan'].append(['fail', 1, '故障', 1])
        p = build('order_anchor', anchors=bad)
        good, d = row(p)
        t(not good and "plan: 'fail' -> '故障' is out of order and was dropped" in d, 'an anchor that would turn two cues round FAILS and is named')

        # ---- phases and cues
        p = build('phase_gone')
        tp = os.path.join(p, 'vo', 'film_ja_phases.json')
        doc = json.load(open(tp))
        json.dump(dict(doc, phases=doc['phases'][:2]), open(tp, 'w'))
        good, d = row(p)
        t(not good and 'has no phase plan' in d, 'a phase missing from the target narration FAILS')
        if have_node:
            p = build('bad_cue')
            with open(os.path.join(p, 'scenes', 'shots.js'), 'a', encoding='utf-8') as fh:
                fh.write("// wt('risk', 'ward') was the cue before the re-take; cue: ['risk', 'ward'] too\n")
            good, d = row(p)
            t(good and '9 cues in order' in d, 'a cue that only stands in a comment is not a cue of the picture: the row passes')
            with open(os.path.join(p, 'scenes', 'shots.js'), 'r+', encoding='utf-8') as fh:
                lines = fh.read().splitlines()[:-1]
                fh.seek(0); fh.truncate(); fh.write('\n'.join(lines) + '\n')
            with open(os.path.join(p, 'scenes', 'shots.js'), 'a', encoding='utf-8') as fh:
                fh.write("window.EXTRA = wt('risk', 'ward') + wt('risk', 'nine', 2);\n")
            good, d = row(p)
            t(not good and "cue 'ward' in risk (shots.js:5) is not spoken in the source narration" in d and "cue 'nine' #2 in risk (shots.js:5) is not spoken 2 times in the source narration" in d,
              'a cue word the source does not say, or not that often, FAILS by name')
        else:
            t(True, 'node not found: the cue naming is not exercised (skipped)')

        # ---- two variants
        p = build('two')
        cfg = json.load(open(os.path.join(p, 'film.json'), encoding='utf-8'))
        cfg['variants'].append({'lang': 'de', 'script': 'vo_script_de.py', 'output': 'out/Acme_Utilities_DE.mp4'})
        json.dump(cfg, open(os.path.join(p, 'film.json'), 'w', encoding='utf-8'))
        LC._put(os.path.join(p, 'vo_script_de.py'), 'SCENES = {}\n')
        good, d = row(p)
        t(not good and 'FAIL de:' in d and 'has no scene named film_de' in d and d.startswith('ja: 3 phases'), 'two variants: the good one is reported, the one whose script has no scene FAILS')
        LC._put(os.path.join(p, 'vo_script_de.py'), open(os.path.join(p, 'vo_script.py'), encoding='utf-8').read().replace('"film"', '"film_de"'))
        good, d = row(p)
        t(good and d.startswith('ja: 3 phases') and d.endswith('warn: de not voiced yet (vo/film_de_phases.json)'), 'the second variant, written but not voiced, is a warning beside the first')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    t(not os.path.exists(root), 'the temporary folder is removed')
    print('variant_gate selftest %s (%d checks)' % ('PASS' if ok else 'FAIL', count[0]))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    a = [x for x in sys.argv[1:] if not x.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if not a:
        print(__doc__)
        sys.exit(2)
    proj = os.path.abspath(a[0])
    qa = {}
    if os.path.exists(os.path.join(proj, 'qa.json')):
        try:
            qa = json.load(open(os.path.join(proj, 'qa.json'), encoding='utf-8'))
        except (OSError, ValueError):
            qa = {}
    name = a[1] if len(a) > 1 else None
    bad = 0
    for row_name, good, detail in run({'project': proj, 'qa': qa if isinstance(qa, dict) else {}, 'name': name}):
        print('  %-18s %s  %s' % (row_name, 'PASS' if good else 'FAIL', detail))
        bad += 0 if good else 1
    sys.exit(1 if bad else 0)
