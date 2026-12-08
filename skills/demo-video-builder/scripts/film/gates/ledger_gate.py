# -*- coding: utf-8 -*-
"""ledger_gate.py — QA gates for media provenance (v4, media area). Loaded by qa_film.py via gates/*.py.

    media ledger    every asset the film mixes in or draws from has a CURRENT record in media.jsonl: the bed and sfx
                    named in film.json, the assembled narration vo_<name>.mp3, every broll/<clip>/ folder and source
                    recording in clips.json, every local @font-face / <img>/<video> file the scene loads. A record
                    whose sha256 no longer matches the file is "stale" (re-add it; never hand-edit the ledger).
    licences        every music / sfx / font / image record carries a licence that is not UNKNOWN and does not refuse
                    commercial use (a booth is commercial use). Voices and footage have their own rows below.
    voice licence   (v5.3) every narration file on record may be shown to film.json "destination" (internal | customer |
                    public; absent = internal). A generated voice is allowed by default for internal and customer
                    showings, and the row says that its publishing terms are not confirmed: nobody has cleared it. It
                    is cleared for public only after `python tools/ledger.py voice --confirmed-by NAME --terms-url URL`
                    has recorded that a person read the speech service's terms, so this row FAILS on a public film
                    whose voices carry no such record: confirm it, or voice the film with a licensed engine. A public
                    film with no ledger fails too (nothing is on record).
    footage vetted  (v5.3) every third-party footage record (any video that is not the product recording or extracted
                    from it) has its kind (stock | press | public-domain | customer-supplied), a licence, and a vetting
                    block: what the clip really shows, what the film uses it as, which text in it can be read, who
                    checked and when (`python tools/ledger.py footage <path> ...`). Any other footage record needs a
                    licence that is not UNKNOWN and does not refuse commercial use. A footage record that 5.2.6 wrote
                    with no origin is listed with `warn:` until the next `ledger.py adopt` classifies it. One that
                    5.2.6 wrote without such a licence is listed with `warn:` as well: 5.2.6 judged no footage licence,
                    so it fails a public film only, and any film once adopt has classed the clip as third-party.
    people cleared  (v5.3) on a public film no footage record has a people status of `unreviewed`, or of `identifiable`
                    without a recorded permission; a clip that changed after its review counts as unreviewed, and so
                    does a status with no reviewer named. Other destinations pass and list what is open with `warn:`. `python tools/people_check.py <clip>` makes
                    the sheets; a person records the result with `python tools/ledger.py people <clip> --status ... --by NAME`.
                    A file that frames were extracted from is judged through those frames (the broll folder carries the
                    review), unless the scene loads the file itself.
    no remote refs  the authored scene, shots and scenes/lib/*.js load nothing over the network: no http(s):// or
                    protocol-relative // inside src= / href= / url( / @import / fetch( / import( (comments stripped,
                    so a licence URL in a comment is fine). A render on a booth laptop without network must not differ.
    frozen local    every relative file the scene references resolves to an existing file INSIDE the project.
    credit font     at least one font credit.py can draw the mandatory end-screen credit with exists on this machine.

A project without a ledger: `media ledger` and `licences` still pass when nothing licensable is referenced (no bed, no
sfx, no local fonts/images) so the shipped sample keeps passing, with the detail telling you to run
`python tools/ledger.py adopt` to record footage and voice provenance. The moment a bed or sfx is configured, the ledger
becomes mandatory. The three v5.3 rows pass with "not configured, skipped" without a ledger, except `voice licence`
on a public film. They judge only records whose file is still in the project, and they never fail on a ledger that
5.2.6 wrote for a film that is not public, with one exception: a footage record that itself names its source
third-party is judged as third-party footage on every film.

    python gates/ledger_gate.py --selftest
"""
import importlib, json, os, re, sys

GATE_NAMES = ['media ledger', 'licences', 'voice licence', 'footage vetted', 'people cleared', 'no remote refs', 'frozen local', 'credit font']
RELEASE_ROWS = GATE_NAMES[2:5]

HERE = os.path.dirname(os.path.abspath(__file__))
# http(s) or protocol-relative URLs where the scene would load something: attributes, CSS url(), @import, fetch/import()
REMOTE_RE = re.compile(r"""(?:\b(?:src|href|poster|data-src)\s*=\s*["']?\s*(?:https?:)?//[^\s"'>]+)"""
                       r"""|(?:url\(\s*["']?\s*(?:https?:)?//[^)"']+)"""
                       r"""|(?:@import\s+(?:url\()?\s*["']?\s*(?:https?:)?//[^\s"')]+)"""
                       r"""|(?:\b(?:fetch|import)\(\s*["'](?:https?:)?//[^"']+)""", re.I)
LOCAL_REF_RE = re.compile(r"""(?:\b(?:src|href|poster)\s*=\s*["']([^"'<>:]+?)["'])|(?:url\(\s*["']?([^)"':]+?)["']?\s*\))""", re.I)
FONT_FACE_RE = re.compile(r'@font-face\s*\{[^}]*\}', re.I | re.S)


def _strip_comments(s):
    s = re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', s, flags=re.S)
    return re.sub(r'''(?m)(?<![:\w"'(])//[^\n]*''', ' ', s)           # keep '://' and url(//cdn…) refs inside strings


def _ledger_module(project):
    """tools/ledger.py from the project (scaffolded copy) or from the plugin tree beside this gate."""
    for d in (os.path.join(project, 'tools'), os.path.join(HERE, '..', 'tools')):
        if os.path.exists(os.path.join(d, 'ledger.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('ledger')
    raise ImportError('tools/ledger.py not found')


def _credit_module(project):
    for d in (project, os.path.join(HERE, '..', '..')):
        if os.path.exists(os.path.join(d, 'credit.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('credit')
    return None


def _read(p):
    try:
        return open(p, encoding='utf-8', errors='replace').read()
    except OSError:
        return ''


def authored_files(ctx):
    """Scene HTML, shots.js, the files qa.json lists under "authored", and scenes/lib/*.js (deduplicated, existing)."""
    project, files = ctx['project'], []
    for f in [ctx.get('scene_html'), ctx.get('shots_js')] + [os.path.join(project, a) for a in (ctx.get('qa') or {}).get('authored', [])]:
        if f and os.path.exists(f) and f not in files:
            files.append(f)
    libdir = os.path.join(os.path.dirname(ctx.get('scene_html') or os.path.join(project, 'scenes', 'x')), 'lib')
    if os.path.isdir(libdir):
        files += sorted(os.path.join(libdir, x) for x in os.listdir(libdir) if x.endswith('.js'))
    return files


def referenced_assets(ctx):
    """[(project-relative POSIX path, kind)] of everything the film draws from or mixes in."""
    project, cfg, refs = ctx['project'], ctx.get('cfg') or {}, []
    name = cfg.get('name', 'film')
    add = lambda rel, kind: refs.append((rel.replace('\\', '/'), kind)) if (rel and (rel.replace('\\', '/'), kind) not in refs) else None
    if cfg.get('bed'): add(cfg['bed'], 'music')
    if isinstance(cfg.get('sfx'), str) and cfg['sfx']: add(cfg['sfx'], 'sfx')     # "sfx": {"auto": true} synthesizes its stem at build time: nothing to licence
    if os.path.exists(os.path.join(project, 'vo_%s.mp3' % name)): add('vo_%s.mp3' % name, 'voice')
    cj = os.path.join(project, 'clips.json')
    if os.path.exists(cj):
        try:
            clips = json.load(open(cj, encoding='utf-8'))
            for c in clips if isinstance(clips, list) else []:
                if not isinstance(c, dict):
                    continue                                    # a note in the list is not a clip
                if c.get('name'): add('broll/%s/' % c['name'], 'footage')
                src = c.get('file') or 'recording.mp4'
                if os.path.exists(os.path.join(project, src)): add(src, 'footage')
        except ValueError:
            pass
    scene = ctx.get('scene_html')
    if scene and os.path.exists(scene):
        html, sdir = _strip_comments(_read(scene)), os.path.dirname(scene)
        for block in FONT_FACE_RE.findall(html):
            for m in LOCAL_REF_RE.finditer(block):
                rel = m.group(1) or m.group(2)
                if rel and not rel.startswith(('data:', '#')):
                    add(os.path.relpath(os.path.normpath(os.path.join(sdir, rel)), project), 'font')
        for m in re.finditer(r"""<(?:img|video|source|audio)\b[^>]*\bsrc\s*=\s*["']([^"'<>:]+?)["']""", html, re.I):
            rel = m.group(1)
            if rel and os.path.splitext(rel)[1].lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.svg', '.mp4', '.webm', '.mp3', '.wav'):
                add(os.path.relpath(os.path.normpath(os.path.join(sdir, rel)), project), 'image')
    return refs


def _plural(n, word):
    return '%d %s%s' % (n, word, '' if n == 1 else 's')


def voice_pass_text(LG, voices, dest):
    """What `voice licence` says when every narration file may be shown to `dest`. A voice is 'cleared' only where a
    person has recorded that they read the service's terms (`ledger.py voice`: who, and where the terms are). A voice
    with no such record passes for internal and customer showings because that is the default, and the row says so:
    nobody has confirmed its publishing terms."""
    said = lambda r: all(str((r.get('licence') or {}).get(k) or '').strip() for k in ('confirmed_by', 'terms_url'))
    names = lambda recs: ', '.join(dict.fromkeys(part for r in recs for part in LG.voice_label(r).split(' + ')))
    cleared, default = [r for r in voices if said(r)], [r for r in voices if not said(r)]
    parts = []
    if default:
        parts.append('%s allowed by default for %s showings, publishing terms not confirmed (%s)' % (_plural(len(default), 'narration file'), dest, names(default)))
    if cleared:
        by = sorted({str(r['licence']['confirmed_by']).strip() for r in cleared})
        parts.append('%s cleared for %s (%s), confirmed by %s' % (_plural(len(cleared), 'narration file'), dest, names(cleared), ', '.join(by)))
    return '; '.join(parts)


def release_rows(LG, L, cfg, states, direct=()):
    """voice licence / footage vetted / people cleared (v5.3) from the ledger's current records. L is None when the project
    has no ledger. `states` caches check_path() results the `media ledger` row already paid for. `direct` = the media
    files the scene loads itself: a file that frames were extracted from is judged for people only when it is one of them."""
    if not hasattr(LG, 'voice_audiences'):                 # a project that still carries the 5.2.6 tools/ledger.py
        return [(n, True, 'tools/ledger.py in this project predates v5.3 — copy the new tools/ to judge voices and footage') for n in RELEASE_ROWS]
    dest = str(cfg.get('destination') or 'internal').lower()
    wrong = None if dest in LG.AUDIENCES else 'film.json "destination": "%s" is not one of %s' % (dest, ' | '.join(LG.AUDIENCES))
    if L is None:
        skipped = 'no %s — not configured, skipped' % LG.LEDGER_FILE
        voice = ('voice licence', True, skipped)
        if wrong:
            voice = ('voice licence', False, wrong)
        elif dest == 'public':
            voice = ('voice licence', False, 'destination public and no media ledger: no voice licence is on record — run `python tools/ledger.py adopt`, '
                                             'then `python tools/ledger.py voice --confirmed-by NAME --terms-url URL`')
        return [voice, ('footage vetted', True, skipped), ('people cleared', not wrong, wrong or skipped)]
    project = L.project
    recs = [r for r in L.current().values() if os.path.exists(os.path.join(project, r['path']))]     # a record whose file is gone is history
    rows = []
    # voice licence
    voices, short = [r for r in recs if r.get('kind') == 'voice'], {}
    for r in voices:
        if dest not in LG.voice_audiences(r):
            short.setdefault(LG.voice_label(r), []).append(r['path'])
    if wrong:
        rows.append(('voice licence', False, wrong))
    elif not voices:
        rows.append(('voice licence', True, 'no narration on record'))
    elif short:
        who = '; '.join('%s (%s: %s%s)' % (k, _plural(len(v), 'file'), v[0], ' ...' if len(v) > 1 else '') for k, v in short.items())
        rows.append(('voice licence', False, ('destination %s: %s not cleared for it — a person records that the terms allow it (`python tools/ledger.py voice '
                                              '--confirmed-by NAME --terms-url URL`) or the film is voiced with a licensed engine; a narration file the film no '
                                              'longer uses can be deleted' % (dest, who))[:500]))
    else:
        rows.append(('voice licence', True, voice_pass_text(LG, voices, dest)[:300]))
    # footage vetted
    foot = [r for r in recs if r.get('kind') == 'footage']
    third = [r for r in foot if LG.is_third_party(r)]
    lacking = [(r['path'], LG.vetting_missing(r)) for r in third if LG.vetting_missing(r)]
    # A record 5.2.6 wrote (no "format") keeps the verdict 5.2.6 gave it while the film is not public: 5.2.6 passed footage
    # whatever its licence said. It is listed with `warn:`. A public film fails on it, and so does any film once adopt has
    # classed the clip as third-party (the product recording and a file adopt does not walk stay as they are).
    old = lambda r: r.get('format') != LG.FORMAT and dest != 'public'
    unlicensed = [r['path'] for r in foot if not LG.is_third_party(r) and not LG.licence_ok(r) and old(r)]
    lacking += [(r['path'], ['licence']) for r in foot if not LG.is_third_party(r) and not LG.licence_ok(r) and not old(r)]
    legacy = [r['path'] for r in foot if LG.is_unclassified(r)]
    if lacking:
        d = ('; '.join('%s lacks %s' % (p, ', '.join(m)) for p, m in lacking[:4]) + (' (+%d)' % (len(lacking) - 4) if len(lacking) > 4 else '')
             + ' — `python tools/ledger.py footage <path> --third-party KIND --licence ... --shows ... --stands-for ... --legible-text ... --checked-by NAME`')
    elif third:
        d = '%s: kind, licence and vetting on record' % _plural(len(third), 'third-party clip')
    else:
        d = 'no third-party footage on record'
    if legacy:
        d += '; warn: %s without a recorded origin (%s) — run `python tools/ledger.py adopt`' % (_plural(len(legacy), 'footage record'), ', '.join(legacy[:3]))
    if unlicensed:
        d += ('; warn: %s recorded before v5.3 with a licence that is UNKNOWN or refuses commercial use (%s): a public film fails on that, and so does '
              'any film once `python tools/ledger.py adopt` has classed the clip as third-party' % (_plural(len(unlicensed), 'footage record'), ', '.join(unlicensed[:3])))
    rows.append(('footage vetted', not lacking, d[:500]))
    # people cleared
    need, sources = [], LG.extraction_sources(recs)
    for r in recs:
        st, ok, note = LG.people_state(r)
        if st is None or (r['path'] in sources and r['path'] not in direct):
            continue                                            # no review needed, or shown only through its extracted frames, which carry the review
        if ok:
            if r['path'] not in states:
                states[r['path']] = L.check_path(r['path'])[0]
            if states[r['path']] == 'stale':
                st, ok, note = 'unreviewed', False, 'the clip changed after its review'
        need.append((r['path'], st, ok, note))
    held, clear = [x for x in need if not x[2]], [x for x in need if x[2]]
    listed = '; '.join('%s (%s%s)' % (p, st, (': ' + note) if note else '') for p, st, ok, note in held[:4]) + (' (+%d)' % (len(held) - 4) if len(held) > 4 else '')
    counts = ', '.join('%s %d%s' % (s, sum(1 for x in clear if x[1] == s), ' (permission on record)' if s == 'identifiable' else '')
                       for s in LG.PEOPLE_STATUS if any(x[1] == s for x in clear))
    if wrong:
        rows.append(('people cleared', False, wrong))
    elif dest == 'public' and held:
        rows.append(('people cleared', False, ('a public film cannot use %s — `python tools/people_check.py <clip>` makes the sheets, then a person records '
                                               '`python tools/ledger.py people <clip> --status ... --by NAME`' % listed)[:500]))
    elif not need:
        rows.append(('people cleared', True, 'no footage with people to review'))
    else:
        d = ('%s reviewed for people: %s' % (_plural(len(clear), 'clip'), counts)) if clear else 'no clip reviewed for people yet'
        if held:
            d += '; warn: not cleared for a public film: %s' % listed
        rows.append(('people cleared', True, d[:500]))
    return rows


def run(ctx):
    project, cfg, qa, out = ctx['project'], ctx.get('cfg') or {}, ctx.get('qa') or {}, []
    LG = _ledger_module(project)
    L = LG.Ledger(project, cfg.get('ledger') or qa.get('ledger') or LG.LEDGER_FILE)
    refs = referenced_assets(ctx)
    licensable = [r for r, k in refs if k in LG.LICENSABLE]
    # 1 + 2 — the ledger and its licences
    if not L.exists():
        hint = 'no %s — run `python tools/ledger.py adopt` to record %d asset%s' % (os.path.basename(L.path), len(refs), '' if len(refs) == 1 else 's')
        out.append(('media ledger', not licensable, hint if not licensable else hint + '; REQUIRED: licensable %s' % licensable))
        out.append(('licences', not licensable, 'nothing licensable referenced' if not licensable else 'unrecorded %s' % licensable))
        out += release_rows(LG, None, cfg, {})
    else:
        cur, problems, states = L.current(), [], {}
        for rel, kind in refs:
            st = states[rel] = L.check_path(rel)[0]
            if st == 'missing': problems.append('missing ' + rel)
            elif st == 'stale': problems.append('stale ' + rel)
            elif st == 'absent': problems.append('file gone ' + rel)
        out.append(('media ledger', not problems, '; '.join(problems)[:200] if problems else '%d referenced assets recorded, sha256 current' % len(refs)))
        bad = [r['path'] for r in L.unknown()]                                    # any licensable record in the ledger
        for rel in licensable:                                                      # referenced but unrecorded counts too
            if rel not in cur and rel not in bad: bad.append(rel)
        out.append(('licences', not bad, 'UNKNOWN / refused: %s' % bad[:6] if bad else
                    '%d licensable (music/sfx/font/image) cleared' % len([r for r in cur.values() if r.get('kind') in LG.LICENSABLE])))
        out += release_rows(LG, L, cfg, states, direct={rel for rel, kind in refs if kind == 'image'})
    # 3 — no remote refs
    hits = []
    for f in authored_files(ctx):
        for i, line in enumerate(_strip_comments(_read(f)).splitlines(), 1):
            m = REMOTE_RE.search(line)
            if m:
                hits.append('%s:%d %s' % (os.path.relpath(f, project).replace('\\', '/'), i, m.group(0).strip()[:60]))
    out.append(('no remote refs', not hits, hits[0] + (' (+%d)' % (len(hits) - 1) if len(hits) > 1 else '') if hits else 'scene and libs load local files only'))
    # 4 — frozen local: every relative reference resolves inside the project
    broken, n = [], 0
    scene = ctx.get('scene_html')
    if scene and os.path.exists(scene):
        sdir, html = os.path.dirname(scene), _strip_comments(_read(scene))
        for m in LOCAL_REF_RE.finditer(html):
            rel = m.group(1) or m.group(2)
            if not rel or rel.startswith(('data:', '#', '?')) or re.match(r'^[a-z][a-z0-9+.-]*:', rel, re.I):
                continue
            ap = os.path.normpath(os.path.join(sdir, rel.split('?')[0]))
            n += 1
            if not ap.startswith(os.path.abspath(project)): broken.append('outside project: ' + rel)
            elif not os.path.exists(ap): broken.append('not found: ' + rel)
    out.append(('frozen local', not broken, '; '.join(broken)[:200] if broken else '%d local references resolve inside the project' % n))
    # 5 — credit font
    CR = _credit_module(project)
    fonts = [f for f in (getattr(CR, 'FONT_CANDIDATES', []) if CR else []) if os.path.exists(f)]
    if cfg.get('creator_credit', True) is not False:
        out.append(('credit font', bool(fonts), os.path.basename(fonts[0]) if fonts else 'none of credit.py FONT_CANDIDATES exists — install a system font'))
    return out


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    import tempfile, wave
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'scenes', 'lib')); os.makedirs(os.path.join(td, 'music')); os.makedirs(os.path.join(td, 'broll', 'q'))
        open(os.path.join(td, 'scenes', 'lib', 'grammar.js'), 'w').write('// see https://example.com/licence (comment is fine)\nwindow.G={};\n')
        open(os.path.join(td, 'scenes', 'shots.js'), 'w').write('window.SHOTS=[];\n')
        open(os.path.join(td, 'broll', 'q', 'f_001.jpg'), 'wb').write(b'\xff\xd8\xff\xd9')
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}], open(os.path.join(td, 'clips.json'), 'w'))
        scene_ok = ('<html><head><style>@font-face{font-family:X;src:url("../fonts/x.woff2")}</style></head><body>'
                    '<script src="lib/grammar.js"></script><script src="shots.js"></script></body></html>')
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write(scene_ok.replace('<style>@font-face{font-family:X;src:url("../fonts/x.woff2")}</style>', ''))
        ctx = {'project': td, 'cfg': {'name': 'film', 'bed': None, 'sfx': None}, 'qa': {'authored': ['scenes/film.html', 'scenes/shots.js']},
               'scene_html': os.path.join(td, 'scenes', 'film.html'), 'shots_js': os.path.join(td, 'scenes', 'shots.js')}
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert [n for n, _, _ in run(ctx)] == GATE_NAMES
        assert r['media ledger'][0] and r['licences'][0], ('no ledger + nothing licensable must pass', r)
        assert r['no remote refs'][0] and r['frozen local'][0] and r['credit font'][0], r
        # a bed with no ledger → the ledger becomes mandatory
        with wave.open(os.path.join(td, 'music', 'bed.wav'), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000); w.writeframes(b'\0' * 16000)
        ctx['cfg']['bed'] = 'music/bed.wav'
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert not r['media ledger'][0] and not r['licences'][0], r
        # adopt → recorded but UNKNOWN → licences fails, ledger passes
        LG = _ledger_module(td); L = LG.Ledger(td); L.adopt(verbose=False)
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert r['media ledger'][0] and not r['licences'][0], r
        L.add('music/bed.wav', licence={'name': 'Acme Library Licence', 'url': 'https://example.com/l', 'commercial_ok': True})
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert r['licences'][0], r
        # a re-trimmed bed → stale
        with open(os.path.join(td, 'music', 'bed.wav'), 'ab') as f: f.write(b'\0\0')
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert not r['media ledger'][0] and 'stale' in r['media ledger'][1], r
        # remote refs and a missing local file
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write(
            '<link href="https://fonts.example.com/css2?family=Inter" rel="stylesheet"><style>@import url(//cdn.example.com/x.css);'
            '#a{background:url("../assets/missing.png")}</style><script src="lib/grammar.js"></script>')
        r = dict((n, (ok, d)) for n, ok, d in run(ctx))
        assert not r['no remote refs'][0] and 'film.html:1' in r['no remote refs'][1], r
        assert not r['frozen local'][0] and 'missing.png' in r['frozen local'][1], r
    done = _selftest_release()
    print('ledger_gate selftest OK: ' + ' / '.join(GATE_NAMES) + ' (pass, mandatory-with-bed, UNKNOWN, cleared, stale, remote, missing-local)')
    print('ledger_gate selftest OK (v5.3 rows), %d checks:' % len(done))
    for d in done:
        print('  - ' + d)
    return 0


def _selftest_release():
    """voice licence / footage vetted / people cleared: fixtures that must fail and fixtures that must not."""
    import tempfile
    done = []

    def touch(root, rel, data):
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'scenes'))
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write('<html><body><script src="shots.js"></script></body></html>')
        open(os.path.join(td, 'scenes', 'shots.js'), 'w').write('window.SHOTS=[];\n')
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(
            'VOICES = {"narrator": ("en-US-AcmeNeural", "+3%")}\n'
            'SCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", "text": "Acme is fictional, and so is its data."}]}}\nPLACED = {}\n')
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}], open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('recording.mp4', b'rec'), ('vo/film_hook.mp3', b'hook take 1'), ('vo_film.mp3', b'track 1'), ('broll/q/f_001.jpg', b'\xff\xd8\xff\xd9')):
            touch(td, rel, data)
        cfg = {'name': 'film', 'bed': None, 'sfx': None}
        ctx = {'project': td, 'cfg': cfg, 'qa': {}, 'scene_html': os.path.join(td, 'scenes', 'film.html'), 'shots_js': os.path.join(td, 'scenes', 'shots.js')}

        def rows(**over):
            cfg.pop('destination', None); cfg.update(over)
            got = run(ctx)
            assert [n for n, _, _ in got] == GATE_NAMES, [n for n, _, _ in got]
            return {n: (ok, d) for n, ok, d in got}
        # no ledger: nothing new is judged; only a public film needs one
        r = rows()
        assert all(r[n][0] and 'skipped' in r[n][1] for n in RELEASE_ROWS), r
        r = rows(destination='public')
        assert not r['voice licence'][0] and 'ledger.py adopt' in r['voice licence'][1] and r['footage vetted'][0] and r['people cleared'][0], r
        done.append('no ledger: the three rows are skipped; a public film is told to record its voices')
        LG = _ledger_module(td); L = LG.Ledger(td); L.adopt(verbose=False)
        # an honest film with nothing but its own recording: passes for internal and customer with no warning
        for dest in (None, 'internal', 'customer'):
            r = rows(**({'destination': dest} if dest else {}))
            assert all(r[n][0] and 'warn:' not in r[n][1] for n in RELEASE_ROWS), (dest, r)
        assert 'no third-party footage' in r['footage vetted'][1] and 'no footage with people' in r['people cleared'][1], r
        # a generated voice that nobody has confirmed is allowed by default; the row does not call it cleared
        assert '2 narration files allowed by default for customer showings, publishing terms not confirmed (edge en-US-AcmeNeural)' in r['voice licence'][1] \
            and 'cleared' not in r['voice licence'][1], r['voice licence']
        r = rows(destination='public')
        assert not r['voice licence'][0] and 'edge en-US-AcmeNeural' in r['voice licence'][1] and 'licensed engine' in r['voice licence'][1], r
        assert r['footage vetted'][0] and r['people cleared'][0], r
        L.confirm_voice('A. Author', 'https://speech.example.com/terms')
        r = rows(destination='public')
        assert all(r[n][0] and 'warn:' not in r[n][1] for n in RELEASE_ROWS) and 'confirmed by A. Author' in r['voice licence'][1], r
        # once a person has confirmed the terms the voice is cleared, for a public film and for a customer one alike
        assert r['voice licence'][1] == '2 narration files cleared for public (edge en-US-AcmeNeural), confirmed by A. Author', r['voice licence']
        r = rows(destination='customer')
        assert r['voice licence'][0] and r['voice licence'][1] == '2 narration files cleared for customer (edge en-US-AcmeNeural), confirmed by A. Author', r['voice licence']
        take = lambda by: {'kind': 'voice', 'path': 'vo/x.mp3', 'source': {'provider': 'edge', 'voice': 'en-US-AcmeNeural' if by else 'en-GB-AcmeTwoNeural'},
                           'licence': {'audiences': ['internal', 'customer', 'public'], 'confirmed_by': by, 'terms_url': 'https://speech.example.com/terms' if by else ''}}
        mixed = voice_pass_text(LG, [take('A. Author'), take(None), take(None)], 'internal')
        assert mixed == ('2 narration files allowed by default for internal showings, publishing terms not confirmed (edge en-GB-AcmeTwoNeural); '
                         '1 narration file cleared for internal (edge en-US-AcmeNeural), confirmed by A. Author'), mixed
        r = rows(destination='linkedin')
        assert not r['voice licence'][0] and not r['people cleared'][0] and 'not one of' in r['voice licence'][1] and r['footage vetted'][0], r
        done.append('own recording only: internal and customer pass as allowed by default, publishing terms not confirmed; public fails until a person '
                    'confirms the voice terms, and only then does the row say cleared; a wrong destination fails')
        # a stock clip arrives
        touch(td, 'assets/stock_city.mp4', b'stock'); L.adopt(verbose=False)
        r = rows()
        assert not r['footage vetted'][0] and 'assets/stock_city.mp4 lacks kind, licence, shows' in r['footage vetted'][1], r
        assert r['people cleared'][0] and 'warn:' in r['people cleared'][1] and r['voice licence'][0], r
        L.record_footage('assets/stock_city.mp4', 'stock', {'name': 'Acme Stock Standard Licence', 'commercial_ok': True}, None,
                         {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable',
                          'checked_by': 'A. Reviewer'})
        r = rows(destination='public')
        assert r['footage vetted'][0] and '1 third-party clip' in r['footage vetted'][1], r
        assert not r['people cleared'][0] and 'unreviewed' in r['people cleared'][1] and 'people_check.py' in r['people cleared'][1], r
        L.record_people('assets/stock_city.mp4', 'identifiable', 'A. Reviewer')
        assert not rows(destination='public')['people cleared'][0]
        r = rows(destination='customer')
        assert r['people cleared'][0] and 'warn:' in r['people cleared'][1] and 'identifiable' in r['people cleared'][1], r
        L.record_people('assets/stock_city.mp4', 'identifiable', 'A. Reviewer', permission='release form filed with the project')
        r = rows(destination='public')
        assert r['people cleared'][0] and 'identifiable 1 (permission on record)' in r['people cleared'][1], r      # passes, and the row says on what ground
        L.record_people('assets/stock_city.mp4', 'behind', 'A. Reviewer', [61, 174], 'enlarged 8 % from the right edge')
        r = rows(destination='public')
        assert all(r[n][0] and 'warn:' not in r[n][1] for n in RELEASE_ROWS) and 'behind 1' in r['people cleared'][1], r
        done.append('a stock clip: unrecorded fails footage vetted; unreviewed or identifiable people fail a public film only; a recorded review passes')
        touch(td, 'assets/stock_city.mp4', b'stock, graded again')        # the clip changes and nobody runs adopt
        r = rows(destination='public')
        assert not r['people cleared'][0] and 'changed after its review' in r['people cleared'][1], r
        L.adopt(verbose=False)                                             # adopt resets the review itself
        r = rows(destination='public')
        assert not r['people cleared'][0] and 'unreviewed' in r['people cleared'][1], r
        os.remove(os.path.join(td, 'assets', 'stock_city.mp4'))            # the clip leaves the film: its record is history
        r = rows(destination='public')
        assert all(r[n][0] for n in RELEASE_ROWS) and 'no third-party footage' in r['footage vetted'][1], r
        done.append('a clip that changes after its review is unreviewed again; a record whose file is gone is not judged')
        # footage the film made itself, registered with the v5.3 tools and no licence: that record is judged on every film
        touch(td, 'assets/title_plate.mp4', b'plate'); L.add('assets/title_plate.mp4', kind='footage', source={'kind': 'generated'})
        for dest in (None, 'customer', 'public'):
            r = rows(**({'destination': dest} if dest else {}))
            assert not r['footage vetted'][0] and 'assets/title_plate.mp4 lacks licence' in r['footage vetted'][1] and 'warn:' not in r['footage vetted'][1], (dest, r)
        L.add('assets/title_plate.mp4', kind='footage', source={'kind': 'generated'}, licence={'name': 'Rendered for this film', 'commercial_ok': True})
        r = rows()
        assert r['footage vetted'][0] and 'no third-party footage' in r['footage vetted'][1] and 'warn:' not in r['footage vetted'][1], r
        done.append('footage that is not third-party, recorded with the v5.3 tools: an UNKNOWN licence fails on every film, with no warning in its place')
    # a press reel that reaches the film through frames extracted with clips.json: one record of its source, one people review of the frames
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'scenes'))
        scene = os.path.join(td, 'scenes', 'film.html')
        open(scene, 'w').write('<html><body></body></html>')
        open(os.path.join(td, 'scenes', 'shots.js'), 'w').write('window.SHOTS=[];\n')
        json.dump([{'name': 'harbour', 'kind': 'seq', 'file': 'assets/press_reel.mp4', 't0': 2.0, 't1': 9.0}], open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('assets/press_reel.mp4', b'the downloaded segment'), ('broll/harbour/f_001.jpg', b'\xff\xd8\xff\xd9')):
            touch(td, rel, data)
        cfg = {'name': 'film', 'bed': None, 'sfx': None, 'destination': 'public'}
        ctx = {'project': td, 'cfg': cfg, 'qa': {}, 'scene_html': scene, 'shots_js': os.path.join(td, 'scenes', 'shots.js')}
        LG = _ledger_module(td); L = LG.Ledger(td); L.adopt(verbose=False)
        L.record_footage('assets/press_reel.mp4', 'press', {'name': 'Acme Press Office media terms', 'commercial_ok': True}, 'https://press.example.com/reels/harbour',
                         {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable', 'checked_by': 'A. Reviewer'})
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert r['footage vetted'][0] and '2 third-party clips' in r['footage vetted'][1], r
        assert not r['people cleared'][0] and 'broll/harbour/' in r['people cleared'][1] and 'press_reel.mp4' not in r['people cleared'][1], r
        L.record_people('broll/harbour/', 'distant', 'A. Reviewer')
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert r['people cleared'][0] and 'distant 1' in r['people cleared'][1], r
        open(scene, 'w').write('<html><body><video src="../assets/press_reel.mp4"></video></body></html>')      # the scene now plays the file itself
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert not r['people cleared'][0] and 'assets/press_reel.mp4 (unreviewed' in r['people cleared'][1], r
        done.append('a source file is recorded once and judged for people through its extracted frames, unless the scene plays the file itself')
    # third-party clips kept in a footage/ folder and run through clips.json (in a path with a space), and a people status nobody signed
    with tempfile.TemporaryDirectory(prefix='ledger gate é ') as td:
        os.makedirs(os.path.join(td, 'scenes'))
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write('<html><body></body></html>')
        open(os.path.join(td, 'scenes', 'shots.js'), 'w').write('window.SHOTS=[];\n')
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}, 'a note, not a clip', {'name': 'harbour', 'kind': 'seq', 'file': 'footage/raw/press_reel.mp4', 't0': 2.0, 't1': 9.0}],
                  open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('recording.mp4', b'rec'), ('footage/raw/press_reel.mp4', b'reel'), ('broll/q/f_001.jpg', b'\xff\xd8\xff\xd9'), ('broll/harbour/f_001.jpg', b'\xff\xd8\xff\xd9')):
            touch(td, rel, data)
        cfg = {'name': 'film', 'bed': None, 'sfx': None}
        ctx = {'project': td, 'cfg': cfg, 'qa': {}, 'scene_html': os.path.join(td, 'scenes', 'film.html'), 'shots_js': os.path.join(td, 'scenes', 'shots.js')}
        LG = _ledger_module(td); L = LG.Ledger(td); L.adopt(verbose=False)
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert r['media ledger'][0] and not r['footage vetted'][0] and 'footage/raw/press_reel.mp4 lacks' in r['footage vetted'][1], r
        L.record_footage('footage/raw/press_reel.mp4', 'press', {'name': 'Acme Press Office media terms', 'commercial_ok': True}, None,
                         {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable', 'checked_by': 'A. Reviewer'})
        L.amend('broll/harbour/', people={'status': 'none', 'reviewed_by': None})
        cfg['destination'] = 'public'
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert r['footage vetted'][0] and not r['people cleared'][0] and 'no reviewer named' in r['people cleared'][1], r
        L.record_people('broll/harbour/', 'none', 'A. Reviewer')
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert r['media ledger'][0] and r['footage vetted'][0] and r['people cleared'][0] and 'none 1' in r['people cleared'][1], r
        done.append('a clip kept in footage/ and run through clips.json is third-party; a people status with no reviewer named clears nothing; a note in clips.json is passed over')
    # a ledger written by 5.2.6: a pre-cleared stock clip, two clips recorded with a licence that clears nothing, and a voice with no audiences
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'scenes'))
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write('<html><body></body></html>')
        open(os.path.join(td, 'scenes', 'shots.js'), 'w').write('window.SHOTS=[];\n')
        for rel, data in (('recording.mp4', b'rec'), ('vo_film.mp3', b'track 1'), ('assets/stock_city.mp4', b'stock'),
                          ('assets/press_clip.mp4', b'press'), ('assets/phone_clip.mp4', b'phone')):
            touch(td, rel, data)
        LG = _ledger_module(td); L = LG.Ledger(td)
        own = {'name': 'Own recording', 'url': '', 'attribution': '', 'commercial_ok': True}
        for path, k, src, lic in (('recording.mp4', 'footage', {'kind': 'recording'}, own), ('assets/stock_city.mp4', 'footage', {'kind': 'existing'}, own),
                                  # what `ledger.py add --kind footage` of 5.2.6 wrote with `--commercial-ok no`, and with `--licence UNKNOWN`
                                  ('assets/press_clip.mp4', 'footage', {'kind': 'licensed'},
                                   dict(own, name='Acme Press Office media terms (editorial use)', commercial_ok=False)),
                                  ('assets/phone_clip.mp4', 'footage', {'kind': 'existing'}, dict(own, name='UNKNOWN')),
                                  ('vo_film.mp3', 'voice', {'kind': 'generated', 'provider': 'edge-tts'},
                                   {'name': 'Generated speech (edge-tts)', 'url': '', 'attribution': '', 'commercial_ok': True})):
            sha, nbytes, probe, _ = L.describe(path, k)
            L.append({'kind': k, 'path': path, 'sha256': sha, 'bytes': nbytes, 'probe': probe, 'source': src, 'licence': lic, 'description': path, 'added_by': 'adopt'})
        cfg = {'name': 'film', 'bed': None, 'sfx': None}
        ctx = {'project': td, 'cfg': cfg, 'qa': {}, 'scene_html': os.path.join(td, 'scenes', 'film.html'), 'shots_js': os.path.join(td, 'scenes', 'shots.js')}
        for dest in (None, 'internal', 'customer'):
            cfg.pop('destination', None); cfg.update({'destination': dest} if dest else {})
            r = {n: (ok, d) for n, ok, d in run(ctx)}
            assert all(r[n][0] for n in GATE_NAMES), (dest, r)              # exactly as on 5.2.6: nothing new fails
            assert 'warn:' in r['footage vetted'][1] and 'assets/stock_city.mp4' in r['footage vetted'][1] and 'ledger.py adopt' in r['footage vetted'][1], (dest, r)
            assert 'UNKNOWN or refuses commercial use (assets/press_clip.mp4, assets/phone_clip.mp4)' in r['footage vetted'][1], (dest, r)
        cfg['destination'] = 'public'
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert not r['voice licence'][0] and not r['footage vetted'][0] and r['people cleared'][0], r
        assert 'assets/press_clip.mp4 lacks licence' in r['footage vetted'][1] and 'assets/phone_clip.mp4 lacks licence' in r['footage vetted'][1], r
        assert 'assets/stock_city.mp4 lacks' not in r['footage vetted'][1] and 'refuses commercial use' not in r['footage vetted'][1], r
        L.adopt(verbose=False)
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert not r['footage vetted'][0] and not r['people cleared'][0] and 'warn:' not in r['footage vetted'][1], r
        del cfg['destination']                                              # what adopt has classed as third-party fails a film that is not public too
        r = {n: (ok, d) for n, ok, d in run(ctx)}
        assert not r['footage vetted'][0] and all(p + ' lacks kind, licence' in r['footage vetted'][1]
                                                  for p in ('assets/stock_city.mp4', 'assets/press_clip.mp4', 'assets/phone_clip.mp4')), r
        done.append('a 5.2.6 ledger: nothing new fails while the film is not public; the pre-cleared stock clip and two clips recorded with a licence that '
                    'clears nothing are listed; a public film fails on those two; all three fail on any film once adopt has classed them as third-party')
    return done


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(selftest() if '--selftest' in sys.argv else (print(__doc__) or 2))
