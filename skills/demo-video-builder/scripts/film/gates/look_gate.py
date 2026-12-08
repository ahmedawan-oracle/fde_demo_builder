# -*- coding: utf-8 -*-
"""look_gate.py — one look per SHOT TYPE, and every beat checked against the look of its type.  (qa_film.py plug-in)

A film does not have one look; it has one look per kind of shot. Product footage is shown as it was recorded;
recreated cards carry the house identity; a title may spend an effect a card may not; people (b-roll of a
presenter) take a soft treatment and never a glitch. design.md declares the looks, every beat names its type, and
this gate reads the authored CSS / effects against the type's rules.

design.md frontmatter:
    looks:
      product:   { forbid: [haze, grain, vignette, bloom, blur, filter, blend, recolour], selectors: ["#clipWrap", "#clipImg", "#camera"] }
      recreated: { forbid: [glitch], selectors: [".card"] }
      title:     { forbid: [], selectors: ["#titleCard", "#closeCard"] }
      people:    { forbid: [glitch, sharpen, chromatic], selectors: [".people"] }
Without a `looks:` block the defaults above apply (product forbids every cosmetic effect — the footage rule the
grade gate already enforces, now by beat). v5.3: the default product selectors also name the incoming layer of a
dissolve (#clipWrapIn, #clipImgIn, #pageViewIn, #pageImgIn), so an effect call that names one of them is a hit.
v5.3: a comment after `looks:` on the same line is allowed; the block under it is read.
v5.3: in a line of the block a `#` that opens a colour (three to eight hex digits, as in `ground: #0b1b22`) belongs
to the line, which is read whole; a `#` after a blank that opens no colour starts a comment; a `#` straight after a
double quote or a letter (a quoted selector such as "#clipWrap") is never one. A `#` after the closing brace of a
look is a comment whatever follows it, also a first word that reads as a colour (`#add the close card`, `#2026 rule`).

Beat type: `look: product|recreated|title|people` in STORYBOARD.md; `type:` is read when it names a look; else
recorded → product, recreated → title when the phase is title/open/close, recreated otherwise. In the scene an
element can carry data-look="product" to join a look's selector set.

Gates (GATE_NAMES):
  look types     every beat resolves to a declared look (FAIL on an unknown look name); the note lists the counts
  look effects   (a) authored CSS: a rule on one of a look's selectors (or a data-look element) that applies a
                 forbidden effect — filter (other than none), backdrop-filter, mix-blend-mode, a VFX.<effect>( or
                 GL.pass/chain( call whose arguments name the selector; (b) the storyboard: a beat's motion:/screen:
                 names a forbidden effect for its type without a negation ("no haze" is a constraint, not a use).
                 Product footage is never graded — a filter on the lane is a FAIL whatever the beat says.
                 v5.3: the marker highlight is the one sanctioned blend on the product look: `mix-blend-mode: multiply`
                 on a rule whose selector ends in `.hl.mark` (the footage lane's highlight layer, lib/footage.js; an
                 element of its own, not the lane itself) is not a hit, and neither is a storyboard line that names
                 the multiply blend of a marker ("a marker (multiply blend) on the output row").
  look register  (v5.3) film.json "register" says how much motion the audience accepts; the row reads the device
                 calls of the authored scene files (qa.json `authored`) and the shader rows of the seam ledger:
                   boardroom   forbids the showreel devices (REEL.hud, stinger, streaks, rings, voxel, blob, slam,
                               marquee, smear, decode), slam and scramble titles (TYPO.slam, TYPO.scramble), particle
                               reveals (REVEAL.assemble), GL accents (GL.cutTransition / transition / pass / chain, a
                               gl row of the seam ledger, the 3D titles T3D.shardTitle / portalTitle / depthStack),
                               and everything `product` forbids
                   product     forbids effects over footage: a reveal that puts a real still through a device
                               (REVEAL.assemble, irisFrom, lightWipe, heroDive, pullBack), a focus pull (CAM.applyFocus),
                               a dressed freeze (BL.freezeDress), a GL, LIGHT, REEL, T3D or flash call whose arguments
                               name the footage lane, a LIGHT.leak hosted on the stage, and a gl seam of the ledger
                               whose window crosses a footage shot
                   showreel    allows the full kit
                 A block called in its long form (BL.freezeDress.build(host, ...), BL.flash.build($('#clipWrap')),
                 .draw(...), .calc(...)) is the same device as the short call, and is judged by its own arguments.
                 A GL.cutTransition fed from SEAM.glSeams() is judged by the ledger's rows (out/timeline.json
                 glSeams, else seams.json), not by the call: a scene that keeps the loop and has no gl row draws no
                 shader seam. Without the key the row passes with 'not configured - skipped'. What it cannot read: when
                 a device drawn on its own canvas (a HUD, a stinger) is on screen, and what a script builds at run time.

qa.json (optional): "look_register": {"allow": [{"device": "REVEAL.heroDive", "reason": "<why, in words>"},
                                                {"seam": "<ledger row id>", "reason": "<why, in words>"}]}
    An allowed device or seam is not a finding and is listed in the row.

    python gates/look_gate.py --selftest
    python gates/look_gate.py <project>            exit 0 pass, 1 a row failed
"""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['look types', 'look effects', 'look register']
LOOKS = ('product', 'recreated', 'title', 'people')
DEFAULT_LOOKS = {
    'product': {'forbid': ['haze', 'grain', 'vignette', 'bloom', 'blur', 'filter', 'blend', 'recolour', 'recolor', 'glitch', 'chromatic', 'sharpen'],
                # v5.3: the In ids are the incoming layer lib/footage.js draws during a dissolve; it is product footage too
                'selectors': ['#clipWrap', '#clipImg', '#camera', '#pageView', '#pageImg', '#clipWrapIn', '#clipImgIn', '#pageViewIn', '#pageImgIn']},
    'recreated': {'forbid': ['glitch'], 'selectors': ['.card']},
    'title': {'forbid': [], 'selectors': ['#titleCard', '#closeCard', '#title', '#close']},
    'people': {'forbid': ['glitch', 'sharpen', 'chromatic'], 'selectors': ['.people']},
}
EFFECT_WORDS = {'haze': r'\bhaz[ey]\b', 'grain': r'\bgrain', 'vignette': r'\bvignett', 'bloom': r'\bbloom', 'blur': r'\bblur', 'filter': r'(?:\bcss\s+)?\bfilter\s*(?:\(|:)|\b(?:a|the|no|any)\s+filter\b|\bfilter\s+(?:on|over|across)\b|\bfiltered\b',
                'blend': r'\b(?:mix-)?blend', 'recolour': r'\brecolou?r', 'recolor': r'\brecolor', 'glitch': r'\bglitch', 'chromatic': r'\bchromatic', 'sharpen': r'\bsharpen'}
NEG = re.compile(r'\b(?:no|never|without|not|zero)\b(?:\s+\w+){0,2}\s*$', re.I)
VFX_CALL = re.compile(r'\b(?:VFX\s*\.\s*(\w+)|GL\s*\.\s*(pass|chain))\s*\(([^;]*)')


def _split_top(s):
    """split on commas outside [] {} and quotes."""
    out, cur, depth, q = [], '', 0, None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in '"\'':
            q = ch; cur += ch
        elif ch in '[{':
            depth += 1; cur += ch
        elif ch in ']}':
            depth -= 1; cur += ch
        elif ch == ',' and depth == 0:
            out.append(cur); cur = ''
        else:
            cur += ch
    if cur.strip():
        out.append(cur)
    return out


def _inline(v):
    """a YAML-lite inline value: "str" | [a, b] | {k: v} (nested) | number | word."""
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        return v[1:-1]
    if v.startswith('[') and v.endswith(']'):
        return [_inline(x) for x in _split_top(v[1:-1]) if x.strip()]
    if v.startswith('{') and v.endswith('}'):
        d = {}
        for part in _split_top(v[1:-1]):
            if ':' in part:
                k, x = part.split(':', 1); d[k.strip().strip('"\'')] = _inline(x)
        return d
    try:
        return float(v) if '.' in v else int(v)
    except ValueError:
        return v


def _no_tail_comment(v):
    """a look written as { ... } with a `#` after its closing brace: the text from that `#` on is a comment, also when its
    first word reads as a colour (`#add the close card`, `#2026 rule`) and the comment rule of load_looks left it in.
    Any other value, and a look followed by other text, is returned as it is."""
    if not v.startswith('{'):
        return v
    depth, q = 0, None
    for i, ch in enumerate(v):
        if q:
            q = None if ch == q else q
        elif ch in '"\'':
            q = ch
        elif ch in '[{':
            depth += 1
        elif ch in ']}':
            depth -= 1
            if depth == 0:
                return v[:i + 1] if v[i + 1:].lstrip().startswith('#') else v
    return v


def load_looks(design_path):
    """design.md looks: → {name: {forbid: [...], selectors: [...]}} (defaults fill the gaps). (looks, note)"""
    looks = {k: {'forbid': list(v['forbid']), 'selectors': list(v['selectors'])} for k, v in DEFAULT_LOOKS.items()}
    if not design_path or not os.path.exists(design_path):
        return looks, 'default looks (no design.md)'
    text = open(design_path, encoding='utf-8', errors='replace').read()
    m = re.search(r'(?ms)^looks:[ \t]*(?:#[^\n]*)?\n((?:[ \t]+\S[^\n]*\n?)+)', text)      # v5.3: a comment may follow `looks:` on its line
    if not m:
        return looks, 'default looks (design.md has no looks:)'
    blk = {}
    for line in m.group(1).splitlines():
        line = re.sub(r'(?<!["\w])#(?![0-9a-fA-F]{3,8}\b).*$', '', line).strip()
        if ':' in line:
            k, v = line.split(':', 1)
            blk[k.strip().strip('"\'')] = _inline(_no_tail_comment(v.strip()))
    for name, spec in blk.items():
        if not isinstance(spec, dict):
            continue
        cur = looks.setdefault(name, {'forbid': [], 'selectors': []})
        if 'forbid' in spec:
            cur['forbid'] = [str(x).lower() for x in (spec['forbid'] if isinstance(spec['forbid'], list) else [spec['forbid']])]
        if 'selectors' in spec:
            cur['selectors'] = [str(x) for x in (spec['selectors'] if isinstance(spec['selectors'], list) else [spec['selectors']])]
    return looks, 'looks from %s: %s' % (os.path.basename(design_path), ', '.join(sorted(blk)))


def beat_look(b):
    f = b['fields']
    for key in ('look', 'type'):
        v = (f.get(key) or '').strip().lower().split()
        if v and v[0] in LOOKS:
            return v[0]
    if (f.get('look') or '').strip():
        return (f.get('look') or '').strip().lower().split()[0]          # unknown name → 'look types' fails it
    if b.get('real') == 'recorded':
        return 'product'
    if b.get('real') == 'recreated':
        return 'title' if (f.get('phase') or '').lower() in ('title', 'open', 'opener', 'close', 'closing', 'end') else 'recreated'
    return 'recreated'


def _css_rules(src):
    css = ' '.join(re.findall(r'<style[^>]*>(.*?)</style>', src, re.S | re.I)) or (src if '<' not in src[:200] else '')
    css = re.sub(r'/\*.*?\*/', ' ', css, flags=re.S)
    return [(sel.strip(), body) for sel, body in re.findall(r'([^{}]+)\{([^{}]*)\}', css)]


def _effects_in_css(body):
    out = []
    for m in re.finditer(r'(backdrop-filter|filter|mix-blend-mode)\s*:\s*([^;]+)', body, re.I):
        prop, val = m.group(1).lower(), m.group(2).strip().lower()
        if val in ('none', 'normal', 'inherit', 'initial', 'unset'):
            continue
        out.append('blend' if 'blend' in prop else ('blur' if 'blur(' in val else 'filter'))
        if 'blur(' in val and 'filter' not in out:
            out.append('filter')
    return out


def _data_look_selectors(src):
    out = {}
    for m in re.finditer(r'<(\w+)[^>]*\bdata-look\s*=\s*"(\w+)"[^>]*>', src, re.I):
        tag = m.group(0)
        idm = re.search(r'\bid\s*=\s*"([^"]+)"', tag)
        clm = re.search(r'\bclass\s*=\s*"([^"]+)"', tag)
        sels = (['#' + idm.group(1)] if idm else []) + (['.' + c for c in clm.group(1).split()] if clm else [])
        out.setdefault(m.group(2).lower(), []).extend(sels)
    return out


MARKER_SEL = re.compile(r'\.hl\.mark(?:\.[\w-]+)*\s*$')
MARKER_NEAR = re.compile(r'\bmarker\b[^.;]{0,40}$', re.I)
MULTIPLY = re.compile(r'\bmultipl', re.I)


def _marker_blend(sel, sels, body):
    """True when a CSS rule does nothing to the look but multiply the marker highlight: every selector of the rule that
    touches the look ends in `.hl.mark` (the footage lane's highlight layer, lib/footage.js), on an element of its own
    (`#clipWrap .hl.mark`, not the lane itself classed `#clipWrap.hl.mark`), and its blend mode is multiply."""
    parts = [p.strip() for p in sel.split(',') if any(s and s in p for s in sels)]
    modes = [(m.group(1).split() or [''])[0].lower() for m in re.finditer(r'mix-blend-mode\s*:\s*([^;]+)', body, re.I)]

    def mark(p):
        last = re.split(r'[\s>+~]+', p)[-1]                          # the element the rule styles: the last compound selector
        return bool(MARKER_SEL.search(p)) and not any(s and s in last for s in sels)
    return bool(parts) and all(mark(p) for p in parts) and bool(modes) and all(m == 'multiply' for m in modes)


def _marker_words(txt, m):
    """True when a storyboard line names the multiply blend of a marker at match m: `marker` stands in the same clause at
    most 40 characters before the word, and `multiply` stands between the two or right after ("a marker (multiply
    blend)", "the marker multiplies over the row"). Another blend named after a marker is still a blend."""
    k = MARKER_NEAR.search(txt[:m.start()])
    if not k:
        return False
    after = re.split(r'[.;,]', txt[m.end():m.end() + 30])[0]
    return bool(MULTIPLY.search(txt[k.start():m.start()] + ' ' + after))


def scan_scene(src, looks):
    """[(look, selector, effect, where)] forbidden effects applied to a look's selectors in authored CSS / effect calls."""
    hits = []
    extra = _data_look_selectors(src)
    sel_of = {name: list(spec['selectors']) + extra.get(name, []) for name, spec in looks.items()}
    for sel, body in _css_rules(src):
        effs = _effects_in_css(body)
        if not effs:
            continue
        for name, sels in sel_of.items():
            if any(s and s in sel for s in sels):
                marker = name == 'product' and _marker_blend(sel, sels, body)      # v5.3: the marker highlight may multiply
                for e in effs:
                    if e == 'blend' and marker:
                        continue
                    if e in looks[name]['forbid'] or (e == 'blur' and 'filter' in looks[name]['forbid']):
                        hits.append((name, sel, e, 'css'))
    code = re.sub(r'(?m)//[^\n]*', ' ', re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', src, flags=re.S))
    for m in VFX_CALL.finditer(code):
        eff = (m.group(1) or m.group(2) or '').lower()
        args = m.group(3)
        effs = [eff] + re.findall(r'["\'](vignette|grain|bloom|haze|blur|glitch|chromatic\w*|sharpen)["\']', args, re.I)
        for name, sels in sel_of.items():
            if any(s and (s in args or s.lstrip('#.') in re.findall(r'\b(\w+)\b', args)) for s in sels):
                for e in effs:
                    key = e.lower().replace('applybloomghost', 'bloom').replace('chromaticsplit', 'chromatic')
                    key = next((k for k in EFFECT_WORDS if key.startswith(k) or k.startswith(key)), key)
                    if key in looks[name]['forbid']:
                        hits.append((name, sels[0], key, 'VFX/GL call'))
    return hits


def scan_beats(beats, looks):
    """[(beat, look, effect, field)] a beat's motion:/screen: naming a forbidden effect for its look (negations skipped)."""
    hits = []
    for b in beats:
        name = beat_look(b)
        spec = looks.get(name)
        if not spec:
            continue
        for field in ('motion', 'screen'):
            txt = b['fields'].get(field) or ''
            for eff in spec['forbid']:
                pat = EFFECT_WORDS.get(eff, r'\b' + re.escape(eff))
                for m in re.finditer(pat, txt, re.I):
                    if NEG.search(txt[:m.start()]):
                        continue
                    if eff == 'blend' and name == 'product' and _marker_words(txt, m):
                        continue                                       # v5.3: "a marker (multiply blend) on the row" is the sanctioned highlight
                    hits.append((b['number'], name, eff, field)); break
    return hits


def _beats(ctx):
    project = ctx.get('project') or '.'
    sb = os.path.join(project, ((ctx.get('cfg') or {}).get('storyboard') or 'STORYBOARD.md'))
    if not os.path.exists(sb):
        return None
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))
    import storyboard as SB
    return SB.parse(open(sb, encoding='utf-8').read())['beats']


def run(ctx):
    project = ctx.get('project') or '.'
    looks, note = load_looks(os.path.join(project, (ctx.get('qa') or {}).get('design', 'design.md')))
    beats = _beats(ctx)
    res = []
    if beats is None:
        res.append(('look types', True, 'no STORYBOARD.md — %s, beats not typed' % note))
    else:
        unknown = [(b['number'], beat_look(b)) for b in beats if beat_look(b) not in looks]
        counts = {}
        for b in beats:
            counts[beat_look(b)] = counts.get(beat_look(b), 0) + 1
        res.append(('look types', not unknown, ('unknown look on beat %s' % unknown[:4]) if unknown else '%s; %s' % (', '.join('%s %d' % kv for kv in sorted(counts.items())), note)))
    hits = []
    for f in (ctx.get('qa') or {}).get('authored', ['scenes/film.html', 'scenes/shots.js']):
        p = os.path.join(project, f)
        if os.path.exists(p):
            hits += [('%s: %s on %s (%s, %s)' % (look, eff, sel, f, where)) for look, sel, eff, where in scan_scene(open(p, encoding='utf-8', errors='replace').read(), looks)]
    if beats:
        hits += ['beat %02d (%s): %s: names %s' % (n, look, field, eff) for n, look, eff, field in scan_beats(beats, looks)]
    res.append(('look effects', not hits, '; '.join(sorted(set(hits)))[:400] if hits else 'no forbidden effect on any look (%d looks)' % len(looks)))
    try:
        ok, detail = gate_register(ctx)
    except Exception as e:                                       # this row's own failure never takes the two rows above with it
        ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:140])
    res.append(('look register', ok, detail))
    return res


# ---------------------------------------------------------------- the motion register (v5.3)
REGISTERS = ('boardroom', 'product', 'showreel')
SKIP_REG = 'not configured - skipped (film.json has no register)'
F_REEL, F_TITLE, F_PARTICLE, F_GL, F_FOOTAGE = 'showreel device', 'slam or scramble title', 'particle reveal', 'GL accent', 'effect over footage'
FORBID = {'boardroom': (F_REEL, F_TITLE, F_PARTICLE, F_GL, F_FOOTAGE), 'product': (F_FOOTAGE,), 'showreel': ()}
REEL_DEVICES = ('hud', 'stinger', 'streaks', 'rings', 'voxel', 'blob', 'slam', 'marquee', 'smear', 'decode')
T3D_TITLES = ('shardTitle', 'portalTitle', 'depthStack')
GL_DRAWS = ('cutTransition', 'transition', 'pass', 'chain')
# (namespace, names, family, when)   'call': the call itself is the device   'footage': only when its arguments name the footage lane
DEVICES = (
    ('REEL', REEL_DEVICES, F_REEL, 'call'),
    ('TYPO', ('slam', 'scramble'), F_TITLE, 'call'),
    ('REVEAL', ('assemble',), F_PARTICLE, 'call'),
    ('GL', GL_DRAWS, F_GL, 'call'),
    ('T3D', T3D_TITLES, F_GL, 'call'),
    ('REVEAL', ('assemble', 'irisFrom', 'lightWipe', 'heroDive', 'pullBack'), F_FOOTAGE, 'call'),
    ('CAM', ('applyFocus',), F_FOOTAGE, 'call'),
    ('BL', ('freezeDress',), F_FOOTAGE, 'call'),
    ('GL', GL_DRAWS + ('texture', 'snapshotToCanvas'), F_FOOTAGE, 'footage'),
    ('LIGHT', ('leak', 'bloom', 'sweep', 'rim'), F_FOOTAGE, 'footage'),
    ('REEL', REEL_DEVICES, F_FOOTAGE, 'footage'),
    ('T3D', T3D_TITLES, F_FOOTAGE, 'footage'),
    ('BL', ('flash', 'hardCut'), F_FOOTAGE, 'footage'),
    ('BL2', ('flash',), F_FOOTAGE, 'footage'),
)
# NS.fn( and the long form of a block, NS.fn.build( / NS.fn.draw( / NS.fn.calc(: lib/blocks.js mounts a block with build and draws it with draw
DEVICE_CALL = re.compile(r'(?<![\w$])(%s)\s*\.\s*(\w+)(?:\s*\.\s*(?:build|draw|calc))?\s*\(' % '|'.join(sorted(set(d[0] for d in DEVICES), key=len, reverse=True)))
LEDGER_EACH = re.compile(r'SEAM\s*\.\s*glSeams\s*\(\s*\)[^;{}]{0,80}?\.\s*(?:forEach|map)\s*\(')
LEDGER_FOR = re.compile(r'\bfor\s*\(\s*(?:const|let|var)\s+\w+\s+of\b[^;{}]{0,80}?SEAM\s*\.\s*glSeams\s*\(\s*\)[^;{}]{0,40}?\)\s*\{')
LEDGER_ROW = re.compile(r'\bat\s*:\s*\w+\s*\.\s*at\b')


def _lint():
    """gates/lint_scene.py: its comment and string strippers, its balanced-argument reader and its footage pattern."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import lint_scene as LS
    return LS


def scene_scripts(ctx):
    """[(file, code)] for the authored .html and .js files (qa.json `authored`): comments blanked, and in an .html file
    everything outside its <script> blocks blanked. Every character keeps its line, so a finding can say file:line."""
    LS = _lint()
    project, qa = ctx.get('project') or '.', ctx.get('qa') or {}
    out = []
    for f in qa.get('authored', ['scenes/film.html', 'scenes/shots.js']):
        if not isinstance(f, str) or not f.lower().endswith(('.html', '.htm', '.js')):
            continue
        p = os.path.join(project, f)
        if not os.path.exists(p):
            continue
        with open(p, encoding='utf-8', errors='replace') as fh:
            src = fh.read()
        if not f.lower().endswith('.js'):
            buf = [ch if ch == '\n' else ' ' for ch in src]
            for _, body, start in LS._blocks(src, 'script'):
                buf[start:start + len(body)] = body
            src = ''.join(buf)
        out.append((f, LS.strip_js_comments(src)))
    return out


def scan_devices(files):
    """Every device call of the authored scripts that a register can forbid:
    [{device: 'NS.fn', families, file, line, footage (its arguments name the footage lane), ledger (a GL.cutTransition
    fed from SEAM.glSeams(): the seam ledger decides whether it draws)}]. A call inside a string is not a call."""
    LS = _lint()
    lane = re.compile(LS.FOOTAGE_RE.pattern + r'|#camera\b', re.I)
    out = []
    for f, code in files:
        bare = LS.strip_js_strings(code)
        spans = [(m.end(), m.end() + len(LS._call_args(bare, m.end(), 20000))) for rx in (LEDGER_EACH, LEDGER_FOR) for m in rx.finditer(bare)]
        fed = bool(re.search(r'SEAM\s*\.\s*glSeams\s*\(', bare))
        for m in DEVICE_CALL.finditer(bare):
            ns, fn = m.group(1), m.group(2)
            args = code[m.end():m.end() + len(LS._call_args(bare, m.end()))]
            on_lane = bool(lane.search(args)) or (ns == 'LIGHT' and fn == 'leak' and bool(re.search(r'#stage\b|\bwindow\s*:', args)))
            fams = [fam for dns, names, fam, when in DEVICES if dns == ns and fn in names and (when == 'call' or on_lane)]
            if not fams:
                continue
            ledger = ns == 'GL' and fn == 'cutTransition' and (any(a <= m.start() < b for a, b in spans) or (fed and bool(LEDGER_ROW.search(args))))
            out.append({'device': '%s.%s' % (ns, fn), 'families': fams, 'file': f, 'line': code.count('\n', 0, m.start()) + 1, 'footage': on_lane, 'ledger': ledger})
    return out


def ledger_gl(ctx):
    """[{id, name, t0, t1}] the shader rows of the seam ledger: out/timeline.json `glSeams` (with their windows) when the
    timeline carries the key, else the rows of seams.json whose type is gl (no window: t0 and t1 are None)."""
    tl = ctx.get('timeline') or {}
    if isinstance(tl.get('glSeams'), list):
        return [{'id': str(g.get('id')), 'name': str(g.get('name') or g.get('technique') or 'gl'), 't0': float(g['at']), 't1': float(g['at']) + float(g['dur'])}
                for g in tl['glSeams'] if isinstance(g, dict) and isinstance(g.get('at'), (int, float)) and isinstance(g.get('dur'), (int, float))]
    p = os.path.join(ctx.get('project') or '.', (ctx.get('qa') or {}).get('seams', 'seams.json'))
    try:
        with open(p, encoding='utf-8') as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return []
    rows = doc.get('seams') if isinstance(doc, dict) else None
    return [{'id': str(r.get('id')), 'name': str(r.get('technique') or 'gl'), 't0': None, 't1': None} for r in (rows or []) if isinstance(r, dict) and r.get('type') == 'gl']


def register_allow(qa):
    """({'device': {name: reason}, 'seam': {id: reason}}, error) from qa.json look_register.allow."""
    out, blk = {'device': {}, 'seam': {}}, (qa or {}).get('look_register')
    if blk is None:
        return out, ''
    if not isinstance(blk, dict) or not isinstance(blk.get('allow', []), list):
        return out, 'qa.json look_register is not {"allow": [...]}'
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    from camera_policy_gate import reason_of                       # the one rule for a written reason (allow_push uses it)
    for r in blk.get('allow', []):
        key = next((k for k in ('device', 'seam') if isinstance(r, dict) and r.get(k)), None)
        reason = reason_of(r.get('reason')) if key else ''
        if not key or not reason:
            return out, 'qa.json look_register.allow: each row is {"device": "NS.fn"} or {"seam": "<ledger row id>"} with "reason": "<why, in words>"'
        out[key][str(r[key])] = reason
    return out, ''


def gate_register(ctx):
    """(ok, detail) of `look register`."""
    cfg, qa = ctx.get('cfg') or {}, ctx.get('qa') or {}
    reg = cfg.get('register')
    if reg is None:
        return True, SKIP_REG
    if reg not in REGISTERS:
        return False, 'film.json register is %r (boardroom | product | showreel)' % (reg,)
    allow, err = register_allow(qa)
    if err:
        return False, err
    files = scene_scripts(ctx)
    if not files:
        return False, 'none of the authored scene files exists (%s)' % ', '.join(str(f) for f in qa.get('authored', ['scenes/film.html', 'scenes/shots.js']))
    calls = scan_devices(files)
    fed = [c for c in calls if c['ledger']]
    rows = ledger_gl(ctx) if fed else []                           # a ledger row is drawn only when the scene feeds the ledger to GL.cutTransition
    shots = [(float(s['t0']), float(s['t1']) if isinstance(s.get('t1'), (int, float)) else 1e9) for s in (ctx.get('timeline') or {}).get('shots') or []
             if isinstance(s, dict) and isinstance(s.get('t0'), (int, float))]
    forbid, hits, allowed, used = FORBID[reg], {}, [], set()

    def judge(name, families, where, key, kind):
        fam = next((x for x in forbid if x in families), None)
        if fam is None:
            return
        if key in allow[kind]:
            used.add((kind, key))
            if (kind, key) not in [a[:2] for a in allowed]:
                allowed.append((kind, key, '%s "%s"' % (name, allow[kind][key])))
            return
        hits.setdefault((name, fam), []).append(where)
    for c in calls:
        if not c['ledger']:
            judge(c['device'], c['families'], '%s:%d' % (os.path.basename(str(c['file'])), c['line']), c['device'], 'device')
    for g in rows:
        if g['t0'] is None:                                        # no timeline: the call's own sides say whether the lane is in it
            over, where = any(c['footage'] for c in fed), 'seam ledger'
        else:
            over, where = any(min(g['t1'], b) - max(g['t0'], a) > 1e-6 for a, b in shots), 'seam ledger, %.2f-%.2f s' % (g['t0'], g['t1'])
        judge('gl seam %s (%s)' % (g['id'], g['name']), [F_GL] + ([F_FOOTAGE] if over else []), where + (', over a footage shot' if over else ''), g['id'], 'seam')
    tail = ''
    if allowed:
        tail += '; %d allowed: %s' % (len(allowed), '; '.join(a[2] for a in allowed)[:200])
    stale = [k for kind in ('device', 'seam') for k in allow[kind] if (kind, k) not in used]
    if stale and reg != 'showreel':
        tail += '; warn: allow row(s) that match nothing in the scene: %s' % ', '.join(stale)[:120]
    read = '%d device call(s)%s read in %d file(s)' % (len(calls), (' and %d gl seam(s)' % len(rows)) if rows else '', len(files))
    if hits:
        items = ['%s%s (%s, %s)' % (name, ' x%d' % len(w) if len(w) > 1 else '', fam, w[0]) for (name, fam), w in hits.items()]
        return False, ('%s forbids: %s' % (reg, '; '.join(items)))[:420] + tail
    what = {'showreel': 'the full kit is allowed', 'product': 'no effect over footage',
            'boardroom': 'no showreel device, slam or scramble title, particle reveal, GL accent or effect over footage'}[reg]
    return True, '%s: %s (%s)' % (reg, what, read) + tail


def selftest():
    import tempfile, shutil
    d = tempfile.mkdtemp(prefix='look_gate_')
    os.makedirs(os.path.join(d, 'scenes'))
    open(os.path.join(d, 'design.md'), 'w', encoding='utf-8').write('---\nname: t\nlooks:\n  product: { forbid: [haze, grain, vignette, filter, blend], selectors: ["#clipWrap", "#clipImg"] }\n'
                                                                   '  recreated: { forbid: [glitch, grain], selectors: [".card"] }\n  title: { forbid: [], selectors: ["#titleCard"] }\n---\n')
    sb = ('---\ntitle: t\nversion: 1\nduration: 10s\nmessage: "m"\n---\n## Locked\n- x\n\n## Beat 01 — T (0.0–3.0, ~3.0 s)\n- phase: title\n- real: recreated\n- vo: a\n- motion: grain SETTLES over the title 0.4 s\n'
          '## Beat 02 — P (3.0–7.0, ~4.0 s)\n- phase: nb\n- real: recorded\n- clip: nb\n- vo: b\n- screen: the notebook filters the late deliveries, no haze, no grain\n- camera: push\n'
          '## Beat 03 — C (7.0–10.0, ~3.0 s)\n- phase: card\n- real: recreated\n- look: recreated\n- vo: c\n- motion: the card GLITCHES in 0.3 s\n'
          '## Beat 04 — X (10.0–11.0, ~1.0 s)\n- phase: x\n- real: recreated\n- look: neon\n- vo: d\n')
    open(os.path.join(d, 'STORYBOARD.md'), 'w', encoding='utf-8').write(sb)
    good = '<style>#clipWrap{position:absolute;filter:none}.card{filter:blur(0)}#titleCard{filter:blur(8px)}</style><script>VFX.grain(titleCtx, t, {amount:.1}); /* VFX.haze(clipWrap) */</script>'
    bad = '<style>#clipImg{filter:saturate(1.2)} .card{mix-blend-mode:screen}</style><script>VFX.haze(ctx, $("#clipWrap"), t); GL.chain(glx, lane.imageFor("q"), [["grain", {}]], "#clipImg");</script>'
    open(os.path.join(d, 'scenes', 'film.html'), 'w', encoding='utf-8').write(good)
    ctx = {'project': d, 'cfg': {}, 'qa': {}}
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)
    looks, note = load_looks(os.path.join(d, 'design.md'))
    t(looks['product']['forbid'] == ['haze', 'grain', 'vignette', 'filter', 'blend'] and looks['title']['forbid'] == [] and 'people' in looks, 'design.md looks: parsed, defaults fill the rest (%s)' % note)
    # v5.3: the same file with a comment after `looks:` on its line is read the same way (the block used to be skipped)
    open(os.path.join(d, 'design_c.md'), 'w', encoding='utf-8').write(open(os.path.join(d, 'design.md'), encoding='utf-8').read().replace('looks:\n', 'looks:  \t# one look per shot type: what each kind of shot may never carry\n'))
    looks_c, note_c = load_looks(os.path.join(d, 'design_c.md'))
    t(looks_c == looks and looks_c != load_looks(None)[0] and note_c == note.replace('design.md', 'design_c.md'), 'design.md looks: a comment after `looks:` on its line does not hide the block (%s)' % note_c)
    # v5.3: a `#` in a line of the block. A colour that is not quoted (#0b1b22) is part of the line, which is read whole (it used
    # to be cut there, and the look fell back to its defaults); a `#` after a blank that opens no colour starts a comment; a
    # quoted selector is read as before
    open(os.path.join(d, 'design_h.md'), 'w', encoding='utf-8').write(
        '---\nname: t\nlooks:\n'
        '  product: { forbid: [haze, grain], selectors: ["#clipWrap", "#camera"] }   # the footage lane, shown as recorded\n'
        '  title: { ground: #0b1b22, forbid: [glitch], selectors: ["#titleCard"] }\n'
        '  people: { forbid: [sharpen], selectors: [".people"], tint: #fff }  # soft, never a glitch\n---\n')
    looks_h, note_h = load_looks(os.path.join(d, 'design_h.md'))
    t(looks_h['title'] == {'forbid': ['glitch'], 'selectors': ['#titleCard']} and looks_h['people'] == {'forbid': ['sharpen'], 'selectors': ['.people']},
      'design.md looks: a line with a colour that is not quoted (ground: #0b1b22, tint: #fff) is read whole (title %s)' % looks_h['title'])
    t(looks_h['product'] == {'forbid': ['haze', 'grain'], 'selectors': ['#clipWrap', '#camera']} and looks_h['recreated'] == load_looks(None)[0]['recreated'],
      'design.md looks: a `#` after a blank that opens no colour still starts a comment, and a quoted selector is read as before (product %s)' % looks_h['product'])
    # a `#` after the closing brace of a look is a comment whatever its first word is. `#add ...` and `#2026 ...` read as a
    # colour to the rule above, which left them in the line, and the look fell back to its defaults. Other text after the
    # brace still leaves the look to its defaults, as it always did
    open(os.path.join(d, 'design_t.md'), 'w', encoding='utf-8').write(
        '---\nname: t\nlooks:\n'
        '  recreated: { forbid: [glitch, grain], selectors: [".card"] }   #add the lower third later\n'
        '  title: { ground: #0b1b22, forbid: [glitch], selectors: ["#titleCard"] }  #2026 rule: no glitch on a title\n'
        '  people: { forbid: [sharpen], selectors: [".people"] } and more\n---\n')
    looks_t, _ = load_looks(os.path.join(d, 'design_t.md'))
    t(looks_t['recreated'] == {'forbid': ['glitch', 'grain'], 'selectors': ['.card']} and looks_t['title'] == {'forbid': ['glitch'], 'selectors': ['#titleCard']}
      and looks_t['people'] == load_looks(None)[0]['people'],
      'design.md looks: a `#` after the closing brace of a look is a comment also when its first word reads as a colour (#add, #2026); '
      'other text there leaves the look to its defaults, as before (recreated %s)' % looks_t['recreated'])
    sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools')); import storyboard as SB
    beats = SB.parse(sb)['beats']
    t([beat_look(b) for b in beats] == ['title', 'product', 'recreated', 'neon'], 'beat look: phase title → title, recorded → product, look: wins (%s)' % [beat_look(b) for b in beats])
    R = {n: (o, dd) for n, o, dd in run(ctx)}
    t(not R['look types'][0] and 'neon' in R['look types'][1], 'look types: an unknown look name fails')
    hb = scan_beats(beats, looks)
    t([(n, e) for n, _, e, _ in hb] == [(3, 'glitch')], 'storyboard: "GLITCHES" on a recreated beat is a hit; "no haze, no grain" on product is a negation; grain on the title is allowed (%s)' % hb)
    t(scan_scene(good, looks) == [], 'scene (good): filter:none, blur(8px) on the title, grain on the title canvas, a commented haze — no hits')
    hs = scan_scene(bad, looks)
    kinds = sorted(set((l, e) for l, s, e, w in hs))
    t(kinds == [('product', 'filter'), ('product', 'grain'), ('product', 'haze')], 'scene (bad): saturate, VFX.haze and GL grain on the lane are hits; blend on a card is allowed by this design (%s)' % kinds)
    open(os.path.join(d, 'scenes', 'film.html'), 'w', encoding='utf-8').write(bad)
    R2 = {n: (o, dd) for n, o, dd in run(ctx)}
    t(not R2['look effects'][0] and 'beat 03' in R2['look effects'][1] and 'product: filter on' in R2['look effects'][1], 'run(): look effects FAIL lists scene and storyboard hits')
    os.remove(os.path.join(d, 'design.md')); open(os.path.join(d, 'scenes', 'film.html'), 'w', encoding='utf-8').write(good)
    sb2 = sb.replace('- look: neon\n', '').replace('- motion: the card GLITCHES in 0.3 s\n', '- motion: the card SLIDES in 0.3 s\n')
    open(os.path.join(d, 'STORYBOARD.md'), 'w', encoding='utf-8').write(sb2)
    R3 = {n: (o, dd) for n, o, dd in run(ctx)}
    t(R3['look types'][0] and R3['look effects'][0] and 'default looks' in R3['look types'][1], 'no design.md: default looks, clean project passes')
    # ---- v5.3: a project with no register key gets the two 5.2.6 rows as they were, and the new row skipped
    old = lambda R_: [R_[n_] for n_ in GATE_NAMES[:2]]
    t(old(R) == ROWS_526['good'] and old(R2) == ROWS_526['bad'] and old(R3) == ROWS_526['default'], 'no register key: `look types` and `look effects` return what 5.2.6 returned on the three fixtures above')
    t(all(x['look register'] == (True, SKIP_REG) for x in (R, R2, R3)) and GATE_NAMES == ['look types', 'look effects', 'look register'] and all(len(x) <= 18 for x in GATE_NAMES),
      'no register key: `look register` passes as not configured, whatever the scene calls')
    shutil.rmtree(d, ignore_errors=True)
    _selftest_v53(t, SB)
    print('look_gate selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


# the two rows 5.2.6 returned on the selftest's three fixtures (taken from the 5.2.6 gate)
ROWS_526 = {
    'good': [(False, "unknown look on beat [(4, 'neon')]"), (False, 'beat 03 (recreated): motion: names glitch')],
    'bad': [(False, "unknown look on beat [(4, 'neon')]"),
            (False, 'beat 03 (recreated): motion: names glitch; product: filter on #clipImg (scenes/film.html, css); product: grain on #clipWrap (scenes/film.html, VFX/GL call); '
                    'product: haze on #clipWrap (scenes/film.html, VFX/GL call)')],
    'default': [(True, 'product 1, recreated 2, title 1; default looks (no design.md)'), (True, 'no forbidden effect on any look (4 looks)')],
}
# three fictional scenes (Acme Console). CALM is what a film on the locked camera looks like: type that builds on its words,
# a lamp behind a title, a count-up, a hand-drawn mark, a plate, and the template's loop that feeds the ledger's shader seams.
_CALM = """
const lane = FOOT.create({ T: T, CL: window.CLIPS, HL: window.HL, els: {} });
MOTION.block('title', (tl, el) => { TYPO.centerBuild(tl, $('#tTitle'), { text: F.title }); TYPO.lockup(tl, $('#closeInner'), {}); LIGHT.bloom(tl, $('#tTitle'), 0.2, {}); });
BL2.countUp(kpiBody, { id: 'kpi' }); ANNOTATE.circle(tl, F.marks.figure, 0.4, {});
OVL.plate($('#ovl'), t, { id: 'cap-a', t0: 12, dur: 6, kicker: 'GOVERNED DATA', text: 'One answer from the notebook the team trusts' });
// REEL.stinger(hud, t, { cuts: [P.fix] }) was tried and taken out
/* TYPO.scramble(tl, el, {}) too */
const note = 'TYPO.slam( is named in a string, it is not called';
(HAS_SEAMS ? SEAM.glSeams() : []).forEach(g => { const row = rows.find(r => r.id === g.id) || {};
  GL.cutTransition(glx, { at: g.at, dur: g.dur, name: g.name, split: row.split, from: () => lane.imageFor('answer'), to: () => closeCanvas, params: g.opts }); });
const glx = GL.create($('#glx'), {}); GL.drive(glx, t);
"""
_REEL = _CALM + """
REEL.hud(hud, t, { chapters: [[0, 'The problem']] }); REEL.stinger(hud, t, { cuts: [P.fix] });
REEL.stinger(hud, t, { cuts: [P.close] });
TYPO.slam(tl, $('#tTitle'), {}); TYPO.scramble(tl, $('#tSub'), {});
REVEAL.assemble(tl, { el: hero, land: 4.2 });
T3D.shardTitle(host, { text: 'Monday' });
GL.cutTransition(glx, { at: 9.0, dur: 0.4, name: 'iris', from: () => cardA, to: () => cardB });
"""
_FOOTAGE = _CALM + """
REVEAL.heroDive(tl, { el: hero, land: wt('nb', 'notebook') });
CAM.applyFocus(focusEls, sh.focus && CAM.focus(t, sh.focus), hlRectStage);
LIGHT.leak(tl, $('#stage'), 0.0, { window: [0, 0.5], host: $('#stage') });
LIGHT.sweep(tl, $('#kpiCard'), 1.2);
GL.cutTransition(glx, { at: 20.0, dur: 0.4, name: 'lightLeak', from: () => lane.imageFor('answer'), to: () => closeCanvas });
BL.flash(t, 12.0); REEL.streaks(ctx2d, 640, 360, u, {});
"""


def _selftest_v53(t, SB):
    """v5.3 checks: the marker allowance and the motion register. t(cond, msg) records a check. -> True (t() keeps the verdict)"""
    import tempfile, shutil
    DL = load_looks(None)[0]
    css = lambda s, looks=DL: sorted(set((l, e) for l, _, e, _ in scan_scene('<style>' + s + '</style>', looks)))
    # ---- the marker highlight
    t(css('.hl.mark,.hl.line{position:absolute;pointer-events:none}.hl.mark{background:var(--hl-mark,#FFCD46);mix-blend-mode:multiply;border-radius:3px}') == [], 'marker: the lane\'s own rules (lib/footage.js HL_CSS) are no hit')
    t(css('#clipWrap .hl.mark{mix-blend-mode:multiply}') == [] and css('#pageView .hl.mark.tone-accent{mix-blend-mode: multiply !important}') == []
      and css('#clipWrap .hl.mark, #pageView .hl.mark{background:#F6B8AE;mix-blend-mode:multiply}') == [], 'marker: a multiply blend on .hl.mark under a lane selector is allowed, with a tone class and in a group')
    t(css('#clipWrap{mix-blend-mode:multiply}') == [('product', 'blend')] and css('#clipWrap, #clipWrap .hl.mark{mix-blend-mode:multiply}') == [('product', 'blend')],
      'marker: a blend on the lane itself is still a hit, alone or grouped with the marker')
    t(css('#clipWrap .hl.mark{mix-blend-mode:screen}') == [('product', 'blend')] and css('#clipWrap .hl.box{mix-blend-mode:multiply}') == [('product', 'blend')],
      'marker: another blend mode on the marker, or multiply on another highlight, is still a hit')
    t(css('#clipWrap.hl.mark{mix-blend-mode:multiply}') == [('product', 'blend')] and css('#clipWrap > .hl.mark{mix-blend-mode:multiply}') == []
      and css('#pageView .hl.mark::after{mix-blend-mode:multiply}') == [('product', 'blend')],
      'marker: the lane itself classed as a marker, or a part of the marker, is still a hit; a child marker is not')
    t(css('#clipWrap .hl.mark{mix-blend-mode:multiply;filter:saturate(1.2)}') == [('product', 'filter')] and ('product', 'blur') in css('#clipWrap .hl.mark{filter:blur(2px)}'),
      'marker: a filter on the marker is still a hit')
    strict = dict(DL, recreated={'forbid': ['blend'], 'selectors': ['.card']})
    t(css('.card .hl.mark{mix-blend-mode:multiply}', strict) == [('recreated', 'blend')], 'marker: the allowance belongs to the product look only')
    # ---- the incoming layer of a dissolve (the lane's ids with the In suffix) carries the product look
    call = lambda s: sorted(set((l, e) for l, _, e, _ in scan_scene('<script>' + s + '</script>', DL)))
    t(call("VFX.grain(ctx, document.getElementById('clipImgIn'), t);") == [('product', 'grain')] and call("GL.pass(glx, 'vignette', pageViewIn, {});") == [('product', 'vignette')]
      and ('product', 'filter') in css('#clipWrapIn{filter:saturate(1.2)}') and css('#clipWrapIn .hl.mark{mix-blend-mode:multiply}') == []
      and call("VFX.grain(ctx, document.getElementById('titleCardIn'), t);") == [],
      'incoming layer: an effect call that names #clipImgIn or #pageViewIn by its id is a hit, a filter on #clipWrapIn too; the marker inside it may multiply')
    head = '---\ntitle: t\nversion: 1\nduration: 10s\nmessage: "m"\n---\n## Locked\n- x\n\n'
    beat = lambda n_, line: '## Beat %02d — P (0.0–4.0, ~4.0 s)\n- phase: nb\n- real: recorded\n- clip: nb\n- vo: b\n- screen: %s\n- camera: locked\n' % (n_, line)
    sbm = head + beat(1, 'the notebook whole; a marker (multiply blend) draws over the output row') + beat(2, 'the two screens blend into one') + beat(3, 'a marker on the row; then a screen blend over the page')
    hb = [(n_, e) for n_, _, e, _ in scan_beats(SB.parse(sbm)['beats'], DL)]
    t(hb == [(2, 'blend'), (3, 'blend')], 'storyboard: "a marker (multiply blend)" on a product beat is no hit; a blend of two screens, or one named after the marker\'s clause has ended, is (%s)' % hb)
    sbn = head + beat(1, 'the marker multiplies over the row (mix-blend-mode)') + beat(2, 'the marker fades and the two pages blend') + beat(3, 'a marker on the row, then a screen blend over the page')
    hb = [(n_, e) for n_, _, e, _ in scan_beats(SB.parse(sbn)['beats'], DL)]
    t(hb == [(2, 'blend'), (3, 'blend')], 'storyboard: only the multiply blend of the marker is allowed; another blend in the same clause as the word marker is a hit (%s)' % hb)

    # ---- the motion register
    root = tempfile.mkdtemp(prefix='look_gate_reg_')
    try:
        k = [0]

        def film(scene, reg, shots_js='', seams=None, tl=None, qa=None, html_extra=''):
            k[0] += 1
            p = os.path.join(root, 'p%02d' % k[0])
            os.makedirs(os.path.join(p, 'scenes'))
            with open(os.path.join(p, 'scenes', 'film.html'), 'w', encoding='utf-8') as fh:
                fh.write('<!doctype html><html><head>\n<style>\n#clipWrap{position:absolute}\n</style>\n</head><body>\n<div id="ovl"></div>%s\n<script src="lib/overlays.js"></script>\n<script>\n%s\n</script></body></html>\n' % (html_extra, scene))
            with open(os.path.join(p, 'scenes', 'shots.js'), 'w', encoding='utf-8') as fh:
                fh.write(shots_js or "window.SHOTS = [{ t0: 4, t1: 20, clip: 'nb' }];\n")
            if seams is not None:
                with open(os.path.join(p, 'seams.json'), 'w', encoding='utf-8') as fh:
                    json.dump({'seams': seams}, fh)
            return {'project': p, 'cfg': {'register': reg} if reg is not None else {}, 'qa': qa or {}, 'timeline': tl or {}}
        row = lambda ctx_: [(o, dd) for n_, o, dd in run(ctx_) if n_ == 'look register'][0]
        TL0 = {'glSeams': [], 'shots': [{'clip': 'nb', 't0': 4.0, 't1': 22.2}, {'clip': 'answer', 't0': 22.2, 't1': 31.3}]}
        for reg in REGISTERS:
            o, dd = row(film(_CALM, reg, tl=TL0))
            t(o and 'warn' not in dd and not re.search(r'\d allowed:', dd), 'calm scene, register %s: passes with no waiver (%s)' % (reg, dd))
        o, dd = row(film(_CALM, 'boardroom', tl=TL0))
        t(dd == 'boardroom: no showreel device, slam or scramble title, particle reveal, GL accent or effect over footage (1 device call(s) read in 2 file(s))',
          'calm scene: a call in a comment or in a string is not a call, and the ledger loop with no gl row draws nothing (%s)' % dd)
        o, dd = row(film(_REEL, 'boardroom', tl=TL0))
        want = ['REEL.hud (showreel device, film.html:', 'REEL.stinger x2 (showreel device, film.html:', 'TYPO.slam (slam or scramble title, film.html:', 'TYPO.scramble (slam or scramble title, film.html:',
                'REVEAL.assemble (particle reveal, film.html:', 'T3D.shardTitle (GL accent, film.html:', 'GL.cutTransition (GL accent, film.html:']
        t(not o and dd.startswith('boardroom forbids: ') and all(w in dd for w in want) and dd.count(';') == 6, 'boardroom: the reel devices, the slam and scramble titles, the particle reveal, the 3D title and a hand-written shader cut are each named once (%s)' % dd)
        src = open(os.path.join(root, 'p%02d' % k[0], 'scenes', 'film.html'), encoding='utf-8').read()
        line = src[:src.index('REEL.hud(hud')].count('\n') + 1
        t('REEL.hud (showreel device, film.html:%d)' % line in dd, 'a finding names the line of the call in the .html file (line %d)' % line)
        o, dd = row(film(_REEL, 'product', tl=TL0))
        t(not o and dd == 'product forbids: REVEAL.assemble (effect over footage, film.html:%d)' % (src[:src.index('REVEAL.assemble(')].count('\n') + 1),
          'product: of the same scene only the reveal of the real still is a finding; reel devices on their own canvas and a card-to-card shader cut are allowed (%s)' % dd)
        o, dd = row(film(_REEL, 'showreel', tl=TL0))
        t(o and dd == 'showreel: the full kit is allowed (9 device call(s) read in 2 file(s))', 'showreel: the full kit passes (%s)' % dd)
        o, dd = row(film(_FOOTAGE, 'product', tl=TL0))
        want = ['REVEAL.heroDive (effect over footage', 'CAM.applyFocus (effect over footage', 'LIGHT.leak (effect over footage', 'GL.cutTransition (effect over footage']
        t(not o and all(w in dd for w in want) and dd.count(';') == 3 and 'LIGHT.sweep' not in dd and 'BL.flash' not in dd and 'REEL.streaks' not in dd,
          'product: a hero dive, a focus pull, a leak on the stage and a shader cut with the lane on one side are findings; a sweep on a card, a flash and a burst on their own layers are not (%s)' % dd)
        o, dd = row(film(_FOOTAGE, 'boardroom', tl=TL0))
        t(not o and 'GL.cutTransition (GL accent' in dd and 'REEL.streaks (showreel device' in dd and 'REVEAL.heroDive (effect over footage' in dd and dd.count(';') == 4, 'boardroom also forbids what product forbids (%s)' % dd)
        # a block in its long form (lib/blocks.js: build mounts it, draw draws it) is the same device as the short call
        long_form = _CALM + "const fz = BL.freezeDress.build($('#ovl'), { at: 12.0, rect: [220, 140, 480, 64], badge: 'Monday' });\nconst fl = BL.flash.build($('#clipWrap'));\nBL.freezeDress.draw(fz, t); BL.flash.draw(fl, t);\n"
        short_form = _CALM + "const fz = BL.freezeDress(t, { at: 12.0, rect: [220, 140, 480, 64] });\nconst fl = BL.flash($('#clipWrap'), 12.0);\n"
        found = []
        for scene in (long_form, short_form):
            o, dd = row(film(scene, 'product', tl=TL0))
            src = open(os.path.join(root, 'p%02d' % k[0], 'scenes', 'film.html'), encoding='utf-8').read()
            found.append((o, dd, src[:src.index('BL.freezeDress')].count('\n') + 1))
        (ol, dl, nl), (os_, ds, ns) = found
        t(not ol and dl == 'product forbids: BL.freezeDress x2 (effect over footage, film.html:%d); BL.flash (effect over footage, film.html:%d)' % (nl, nl + 1),
          'product: a dressed freeze and a flash over the lane built in the long form (BL.freezeDress.build, BL.flash.build) are findings; the draw call of the flash names no lane (%s)' % dl)
        t(not os_ and ds == 'product forbids: BL.freezeDress (effect over footage, film.html:%d); BL.flash (effect over footage, film.html:%d)' % (ns, ns + 1),
          'product: the short form of the same two calls fails as before (%s)' % ds)
        t(not row(film(long_form, 'boardroom', tl=TL0))[0] and row(film(long_form, 'showreel', tl=TL0))[0], 'the long form fails a boardroom film too and passes a showreel film')
        longs = [(c['device'], c['families']) for c in scan_devices([('x.js', "BL.freezeDress.calc(t, o); REEL.hud.draw(st, t); BL.flash.build($('#titleCard')); BL.flash.draw(fl, t); REEL.hud.drawn(st);")])]
        t(longs == [('BL.freezeDress', [F_FOOTAGE]), ('REEL.hud', [F_REEL])], 'the long form is read by its own arguments: .calc( and .draw( count, a flash built on a card is no effect over footage, and .drawn( is another name (%s)' % longs)
        # the seam ledger
        over = dict(TL0, glSeams=[{'id': 'answer->close', 'at': 31.24, 'dur': 0.4, 'name': 'lightLeak'}])
        cards = dict(TL0, glSeams=[{'id': 'hook->title', 'at': 2.9, 'dur': 0.3, 'name': 'flashWhite'}])
        o, dd = row(film(_CALM, 'product', tl=over))
        t(not o and dd == 'product forbids: gl seam answer->close (lightLeak) (effect over footage, seam ledger, 31.24-31.64 s, over a footage shot)', 'ledger: a shader seam whose window crosses a footage shot fails a product film (%s)' % dd)
        o, dd = row(film(_CALM, 'product', tl=cards))
        t(o and '1 gl seam(s)' in dd, 'ledger: a shader seam between two cards passes a product film (%s)' % dd)
        o, dd = row(film(_CALM, 'boardroom', tl=cards))
        t(not o and dd == 'boardroom forbids: gl seam hook->title (flashWhite) (GL accent, seam ledger, 2.90-3.20 s)', 'ledger: any shader seam fails a boardroom film (%s)' % dd)
        o, dd = row(film(_CALM, 'showreel', tl=over))
        t(o, 'ledger: a showreel film may leak into its close (%s)' % dd)
        gl_row = [{'id': 'hook->title', 'cut': 'P.title', 'technique': 'cut-the-curve'}, {'id': 'answer->close', 'type': 'gl', 'technique': 'lightLeak', 'cut': 'P.close', 'dur': 0.4}]
        o, dd = row(film(_CALM, 'product', seams=gl_row))
        t(not o and dd == 'product forbids: gl seam answer->close (lightLeak) (effect over footage, seam ledger, over a footage shot)', 'ledger: with no timeline the rows come from seams.json, and the loop\'s own lane side says it is over footage (%s)' % dd)
        o, dd = row(film(_CALM, 'boardroom', seams=gl_row[:1]))
        t(o, 'ledger: seams.json with no gl row draws no shader seam (%s)' % dd)
        o, dd = row(film(_CALM.replace("from: () => lane.imageFor('answer')", 'from: () => cardA'), 'product', seams=gl_row))
        t(o, 'ledger: with no timeline a loop that feeds two cards is not over footage (%s)' % dd)
        loop = "for (const g of SEAM.glSeams()) { GL.cutTransition(glx, { at: g.at, dur: g.dur, name: g.name, from: () => lane.imageFor('answer'), to: () => closeCanvas }); }"
        held = "const gs = SEAM.glSeams();\ngs.forEach(g => GL.cutTransition(glx, { at: g.at, dur: g.dur, name: g.name, from: () => lane.imageFor('answer'), to: () => closeCanvas }));"
        t(row(film(loop, 'boardroom', tl=TL0))[0] and row(film(held, 'boardroom', tl=TL0))[0] and not row(film(loop, 'boardroom', tl=cards))[0], 'ledger: a for-of loop, and a loop over a variable that holds the rows, are read as fed from the ledger')
        # shots.js, markup and strings
        o, dd = row(film(_CALM, 'boardroom', shots_js="window.SHOTS = [];\nconst tag = REEL.decode('ACME', u, 7);\n", tl=TL0))
        t(not o and dd == 'boardroom forbids: REEL.decode (showreel device, shots.js:2)', 'shots.js is read too (%s)' % dd)
        o, dd = row(film(_CALM, 'boardroom', tl=TL0, html_extra='<p>REEL.hud(x) was the old opener</p>'))
        t(o, 'markup outside a <script> block is not read for calls (%s)' % dd)
        plain = "OVL.plate($('#ovl'), t, { id: 'cap-a', t0: 12, dur: 6, text: 'One answer' });"
        o, dd = row(film(plain, 'boardroom', tl=cards))
        t(o and 'gl seam' not in dd, 'ledger: a shader row is judged only when the scene feeds the ledger to GL.cutTransition; a scene that never does draws none (%s)' % dd)
        # the allow list
        dive = _CALM + "REVEAL.heroDive(tl, { el: hero, land: 4.2 });\n"
        why = 'the owner asked for the dive at the open'
        o, dd = row(film(dive, 'product', tl=TL0, qa={'look_register': {'allow': [{'device': 'REVEAL.heroDive', 'reason': why}]}}))
        t(o and dd.endswith('; 1 allowed: REVEAL.heroDive "%s"' % why), 'allow: an allowed device passes and is listed with its reason (%s)' % dd)
        o, dd = row(film(dive, 'product', tl=TL0))
        t(not o and 'REVEAL.heroDive' in dd, 'allow: without the row the same scene fails (%s)' % dd)
        o, dd = row(film(dive, 'product', tl=TL0, qa={'look_register': {'allow': [{'device': 'REVEAL.heroDive', 'reason': 'ok'}]}}))
        t(not o and 'look_register.allow: each row is' in dd, 'allow: a reason of two letters is not a reason (%s)' % dd)
        o, dd = row(film(_CALM, 'product', tl=over, qa={'look_register': {'allow': [{'seam': 'answer->close', 'reason': 'the owner asked for the leak into the close'}, {'device': 'REEL.hud', 'reason': 'kept from an earlier cut'}]}}))
        t(o and '1 allowed: gl seam answer->close (lightLeak) "the owner asked for the leak into the close"' in dd and 'warn: allow row(s) that match nothing in the scene: REEL.hud' in dd, 'allow: a ledger row is allowed by its id; a row that matches nothing is a warning (%s)' % dd)
        # the key itself
        o, dd = row(film(_REEL, None))
        t(o and dd == SKIP_REG, 'no register key: skipped, even on a scene full of reel devices')
        o, dd = row(film(_CALM, 'calm'))
        t(not o and "register is 'calm' (boardroom | product | showreel)" in dd, 'an unknown register fails (%s)' % dd)
        ctx = film(_CALM, 'product')
        ctx['qa'] = {'authored': ['scenes/missing.html', 'scenes/captions.json']}
        o, dd = row(ctx)
        t(not o and 'none of the authored scene files exists' in dd, 'a register with no scene to read fails (%s)' % dd)
        fams = dict((c['device'], c) for c in scan_devices([('x.js', "LIGHT.bloom(tl, $('#clipWrap'), 0.2); T3D.depthStack(host, { cards: [lane.imageFor('q')] }); GL.texture(glx, $('#clipImg')); BL2.flash(lane.el, {}); GL.pass(glx, card, 'grain');")]))
        t(fams['LIGHT.bloom']['families'] == [F_FOOTAGE] and F_FOOTAGE in fams['T3D.depthStack']['families'] and fams['GL.texture']['families'] == [F_FOOTAGE] and fams['BL2.flash']['families'] == [F_FOOTAGE]
          and fams['GL.pass']['families'] == [F_GL], 'a lamp, a 3D stack, a texture or a flash that takes the lane is an effect over footage; a pass on a card is a GL accent only')
    finally:
        shutil.rmtree(root, ignore_errors=True)
    t(not os.path.exists(root), 'the temporary folder is removed')
    return True


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--selftest' in sys.argv or len(sys.argv) < 2:
        sys.exit(selftest())
    proj = os.path.abspath(sys.argv[1])

    def _load(rel):                                              # film.json carries the register, out/timeline.json the ledger's shader rows
        p = os.path.join(proj, rel)
        try:
            with open(p, encoding='utf-8') as fh:
                doc = json.load(fh)
            return doc if isinstance(doc, dict) else {}
        except (OSError, ValueError):
            return {}
    qa = _load('qa.json')
    bad = 0
    for name, ok, d in run({'project': proj, 'cfg': _load('film.json'), 'qa': qa, 'timeline': _load(os.path.join('out', 'timeline.json'))}):
        print('  %-18s %s  %s' % (name, 'PASS' if ok else 'FAIL', d)); bad += 0 if ok else 1
    sys.exit(1 if bad else 0)
