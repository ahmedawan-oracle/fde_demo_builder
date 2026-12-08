# -*- coding: utf-8 -*-
"""storyboard.py — STORYBOARD.md: lenient parser → manifest, arithmetic/plan checks, and the review sheet.

    python tools/storyboard.py parse  [STORYBOARD.md] [--json]
    python tools/storyboard.py check  [STORYBOARD.md] [--phases vo/<name>_phases.json] [--clips clips.json]
                                      [--qa qa.json] [--brief BRIEF.md] [--autonomous] [--build]
                                      [--require-approvals [out/review/approvals.json]] [--no-require-approvals]
                                      [--timeline out/timeline.json]   (hold: per beat vs FILM.holds / shots.js, > 0.05 fails)
                                      [--script vo_script.py] [--proofmap PROOFMAP.md]      (v5.3 story rules, below)
    python tools/storyboard.py sheet  [STORYBOARD.md] [--out out/storyboard.html] [--design design.md] [--mobile]
                                      [--truth --film out/<film>.mp4] [--phases ...] [--timeline out/timeline.json]
    python tools/storyboard.py set    STORYBOARD.md NN key value          (in-place bullet rewrite)
    python tools/storyboard.py --selftest

The storyboard is the plan layer between the shot log (pixels) and vo_script.py (the clock). One beat per
idea; every beat carries the same field set (see templates/STORYBOARD.example.md). The parser never raises:
anything surprising becomes a warning, unknown keys are kept under `extra`.

Measured rules enforced here (references/brief-storyboard-review.md):
  * beat arithmetic: t0/t1 contiguous, durations sum to the frontmatter `duration`, and — once the narration
    exists — each beat's planned span is compared with vo/<name>_phases.json (drift > 10 % fails, 5-10 % warns)
  * narration pace per beat: words / measured seconds; WARN outside 1.8-3.0 w/s, FAIL above 3.4; WARN > 24 words
  * recreated beats 1.5-9 s (promo grammar 1.5-3.5 s, read beats ~3 s); product beats 4-20 s — advisory
  * why: and constraint: on every beat; callbacks point backwards; exactly one breather; the hero prop's
    quoted text is identical wherever it appears; the value claim lands by beat 2; no subject-internal
    vocabulary (identifiers, table/function names) in the first two beats
  * truthfulness: real: recorded|recreated|placeholder — recorded beats name a clip in clips.json, recreated
    beats' quoted on-screen strings must exist in the authored files at --build, placeholders fail at --build
    unless BRIEF.md allows them
  * first and last frame (v5.1): `start:` and `end:` describe the first and the last moment of a beat in one
    sentence each. `end:` is mandatory on recreated beats (`--build` fails without it; `check` warns before that);
    `start:` is advised everywhere. The end frame matters more than the start: it is what the next cut lands on.
  * approvals (v5.1): when out/review/approvals.json exists (review_pack.py "Approve start / Approve end"), or
    --require-approvals is given, `--build` refuses while any beat's END frame is unapproved
  * review loop: build only after '## Locked' (unless --autonomous); version == number of '## Changes from'
    blocks + 1
  * TTS spelling: digits, %, $, multipliers, abbreviations and domains in a vo: line are flagged with the spoken form.
    An abbreviation is not spaced by rule: how a voice reads it is tested and the spelling that was heard right is kept
    in pronunciation.json (references/voice-check.md). A form listed there under "say" is not flagged, because the
    generator sends its spoken spelling; one that only glossary.json "spoken" lists is flagged with that spelling.

Story rules (v5.3, references/story-structure.md). They run only when the project is configured for them: BRIEF.md
carries a v5.3 key (genre, outcome, ## Surfaces ...) or film.json carries `genre`. Without that the check prints
"story rules: not configured - skipped" and behaves as on 5.2.6. The length cap runs whenever max_length_s is set.
  * a recorded product beat carries `problem:`, `capability:`, `proof:`, `result:` and `surface:`. At --build a
    product beat without a problem and a result fails (a beat that only continues an earlier product beat says
    `continues: NN` and inherits them); a missing capability, proof or surface warns. `picture: real` marks a
    recorded beat that is camera footage, not the product, and exempts it.
  * `surface:` must be a line of BRIEF.md `## Surfaces`; a beat that types or clicks (`verbatim: yes` or
    `interactive: yes`) on a surface listed as "show only" fails at --build
  * `setup: <id>` needs a later `payoff: <id>` (fails at --build); a payoff with no earlier setup warns
  * `vo:` must equal the vo_script.py text of the same phase, word for word (fails at --build); `vo: @script`
    takes the line from vo_script.py, so the script is the single source; `vo: silent`, with or without a reason
    after it, is a beat without narration and is not compared
  * the plan end plus the tail (and, once it exists, the narration total plus the tail) must fit in max_length_s
    (fails at --build); a film.json max_length_s that is not a positive number fails too
  * a beat tagged `picture: real` or `picture: 3d` is camera footage or a 3D scene: the advisories written for cards
    (1.5-9 s, quoted on-screen words) and for product screens (4-20 s, a camera: line) are not given to it
  * warnings: the last narrated beat before the lock-up carries fewer than half of the content words of the
    brief's `outcome`; cards and chat fill more than a third of a story film (`picture: real | 3d | product |
    card`; a story film has a `real` or `3d` beat and is not a pitch or a social cut); an item of the brief's
    `## Must show` maps to no recorded beat (by a PROOFMAP.md row, else by its words in the beat's on-screen fields)
Before --build each of the failing rules is a warning that says "(fails at --build)".
Exit codes: 0 ok, 1 findings, 2 usage. Stdlib only.
"""
import contextlib, io, json, math, os, re, subprocess, sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.normpath(os.path.join(HERE, '..', 'templates'))

REAL_TAGS = ('recorded', 'recreated', 'placeholder')
ALIASES = {
    'voiceover': 'vo', 'voice_over': 'vo', 'narration': 'vo', 'line': 'vo',
    'on_screen': 'screen', 'onscreen': 'screen', 'scene': 'screen', 'description': 'screen', 'summary': 'screen',
    'seam_out': 'seam', 'transition': 'seam', 'transition_out': 'seam', 'cut': 'seam',
    'truth': 'real', 'truthfulness': 'real', 'footage': 'real',
    'job': 'why', 'purpose': 'why',
    'cam': 'camera', 'move': 'camera',
    'cap': 'caption', 'subtitle': 'caption',
    'no': 'constraint', 'constraints': 'constraint', 'ban': 'constraint',
    'prop': 'hero_prop', 'hero': 'hero_prop',
    'callback_to': 'callback', 'answers': 'callback',
    'emotion': 'beat', 'feel': 'beat',
    'device': 'persuasion',
    'dur': 'duration', 'length': 'duration',
    'sfx': 'audio', 'sound': 'audio', 'music': 'audio',
    'start_frame': 'start', 'first_frame': 'start', 'first': 'start', 'opens_on': 'start',
    'end_frame': 'end', 'last_frame': 'end', 'last': 'end', 'end_state': 'end', 'ends_on': 'end',
}
# physical motion vocabulary — a recreated beat must name a verb (impact / directional / build / organic / mechanical)
VERBS = ('SLAMS', 'STAMPS', 'DROPS', 'LANDS', 'SLIDES', 'PUSHES', 'WIPES', 'CUTS', 'RISES', 'PANS', 'DRAWS', 'FILLS',
         'GROWS', 'COUNTS', 'REVEALS', 'UNCOVERS', 'FLOATS', 'DRIFTS', 'BREATHES', 'TYPES', 'CLICKS', 'LOCKS', 'SCROLLS',
         'HOLDS', 'FADES', 'INVERTS', 'SETTLES')
LAZY_VERBS = ('FLOATS', 'DRIFTS', 'BREATHES')           # sanctioned only when the beat says so (screensaver failure)
STOP = set('a an the and or of to in on for with at by from as is are was were be it its this that these those we you '
           'they our your their one same every any all can will into than then there here what which who whom how'.split())
HOOK_BANNED = [r'\b[a-z]+_[a-z_]+\b', r'\b\w+\.\w+\(', r'\bgroupBy\b', r'\bSELECT\b', r'\bimport\b', r'\bspark\.\w+',
               r'\bAPI\b', r'\bJSON\b', r'\bSQL\b']
TTS_RULES = [
    (r'\$\s?\d[\d,.]*\s*[kKmMbBtT]?\b', 'spell money the way the voice should say it ("nearly two trillion dollars")'),
    (r'\d+(?:\.\d+)?\s?%', 'spell the percent ("ninety nine point nine percent")'),
    (r'\b\d+(?:\.\d+)?x\b', 'say the multiplier ("ten times")'),
    (r'\b\d[\d,]*\+', 'say the floor ("more than one hundred thirty five")'),
    (r'\b\d{2,}(?:[.,]\d+)?\b', 'spell numbers of two digits or more ("twenty three point two"); the screen keeps the exact figure'),
    (r'\b[\w-]+\.(?:com|io|ai|org|net)\b', 'say the domain ("acme dot com")'),
    (r'\b[A-Z]{2,5}\b', 'test how the voice reads this abbreviation and keep the spelling that was heard right in pronunciation.json (references/voice-check.md)'),
]
DEFAULT_TOKENS = {'ground': '#082A34', 'ink': '#E9F3F9', 'accent': '#E56B5E', 'muted': '#81A9AB',
                  'display': 'Georgia, serif', 'sans': '"Helvetica Neue", Arial, sans-serif', 'mono': 'Consolas, monospace'}
# ---- v5.3 story rules (references/story-structure.md)
PRODUCT_FIELDS = ('problem', 'capability', 'proof', 'result', 'surface')      # on every recorded product beat
PICTURES = ('real', '3d', 'product', 'card')                                  # what a beat's picture is made of
CARD_SHARE = 1 / 3.0                 # cards and chat may fill at most a third of a story film
CARD_LED = ('pitch', 'social')       # genres whose medium is the card: the third rule does not apply to them
OUTCOME_COVERAGE = 0.5               # share of the outcome's content words the last narrated beat has to carry
MUST_SHOW_COVERAGE = 2 / 3.0         # share of a must-show item's content words a recorded beat has to show
DEFAULT_TAIL = 3.6                   # build_film.py TAIL: seconds the film holds after the last word
LOCKUP = re.compile(r'lock-?\s?up|end\s?card', re.I)
PLACEHOLDER = re.compile(r'<[^<>]+>')                                         # a template field nobody has filled yet
NOT_AN_ANSWER = ('n/a', 'na', 'none', 'tbd', 'tba', 'todo', 'yes', 'no', 'ok', 'same', 'ditto', 'see above', 'as above', 'x')  # a product field that says nothing
SILENT = re.compile(r'silent\b\s*(?:[(\[—–:;,-].*)?', re.I)                    # `vo: silent`, `vo: silent (the picture carries it)`
PHOTO = ('real', '3d')               # pictures a camera or a 3D scene makes: the card and product-screen advisories do not apply


def picture_of(b):
    """The `picture:` tag of a beat when it is one of PICTURES, else ''."""
    p = (b['fields'].get('picture') or '').strip().lower()
    p = p.split()[0].strip('.,;') if p else ''
    return p if p in PICTURES else ''


def is_silent(v):
    """Is this `vo:` value a beat with no narration: empty, `silent`, or `silent` followed by a reason?"""
    s = (v or '').strip()
    return not s or bool(SILENT.fullmatch(s))


def positive_seconds(v):
    """A JSON number above zero (not a boolean, not infinite) as a float, else None."""
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    return float(v) if 0 < v < float('inf') else None


# ------------------------------------------------------------------------------------------------ frontmatter (YAML-lite)
def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        return v[1:-1].replace('\\"', '"').replace("\\'", "'")
    if v.startswith('[') and v.endswith(']'):
        return [_scalar(x) for x in _split_commas(v[1:-1]) if x.strip()]
    if v.startswith('{') and v.endswith('}'):
        d = {}
        for part in _split_commas(v[1:-1]):
            if ':' in part:
                k, x = part.split(':', 1)
                d[k.strip().strip('"\'')] = _scalar(x)
        return d
    if re.fullmatch(r'-?\d+', v):
        return int(v)
    if re.fullmatch(r'-?\d*\.\d+', v):
        return float(v)
    if v.lower() in ('true', 'false'):
        return v.lower() == 'true'
    return v


def _split_commas(s):
    out, cur, q = [], '', None
    for ch in s:
        if q:
            cur += ch
            if ch == q:
                q = None
        elif ch in '"\'':
            q = ch; cur += ch
        elif ch == ',':
            out.append(cur); cur = ''
        else:
            cur += ch
    out.append(cur)
    return out


def _strip_comment(line):
    out, q = '', None
    for ch in line:
        if q:
            out += ch
            if ch == q:
                q = None
        elif ch in '"\'':
            q = ch; out += ch
        elif ch == '#':
            break
        else:
            out += ch
    return out.rstrip()


def frontmatter(text):
    """'---' block at the top → (dict, body, warnings). Handles key: value, one level of indented maps/lists,
    inline [a, b] and {k: v}. Unknown shapes are kept as strings; never raises."""
    warnings = []
    if not text.startswith('---'):
        return {}, text, warnings
    end = re.search(r'(?m)^---\s*$', text[3:])
    if not end:
        warnings.append('frontmatter opened with --- but never closed')
        return {}, text, warnings
    block, body = text[3:3 + end.start()], text[3 + end.end():]
    fm, key = {}, None
    for raw in block.splitlines():
        line = _strip_comment(raw)
        if not line.strip():
            continue
        if line.startswith((' ', '\t')) and key is not None:
            s = line.strip()
            if s.startswith('- '):
                if not isinstance(fm.get(key), list):
                    fm[key] = [] if fm.get(key) in (None, '') else [fm[key]]
                fm[key].append(_scalar(s[2:]))
            elif ':' in s:
                if not isinstance(fm.get(key), dict):
                    fm[key] = {}
                k, v = s.split(':', 1)
                fm[key][k.strip().strip('"\'')] = _scalar(v)
            else:
                warnings.append('frontmatter: cannot read "%s"' % s)
            continue
        if ':' not in line:
            warnings.append('frontmatter: cannot read "%s"' % line.strip())
            continue
        key, v = line.split(':', 1)
        key = key.strip().lower()
        fm[key] = _scalar(v) if v.strip() else ''
    return fm, body, warnings


# ------------------------------------------------------------------------------------------------ storyboard parser
HEAD = re.compile(r'^(#{2,3})\s*(?:Beat|Frame|Scene|Shot)?\s*(\d{1,3})\s*(?:[-–—:.·]+\s*)?(.*?)\s*$', re.I)
SECT = re.compile(r'^(#{2,3})\s*(.+?)\s*$')
BULLET = re.compile(r'^\s*[-*]\s*([A-Za-z_][\w ]*?)\s*:\s*(.*)$')
SPAN = re.compile(r'\(([^()]*)\)\s*$')
QUOTES = re.compile(r'"([^"\n]+)"|“([^”\n]+)”')


def _times(s):
    """'0.0–6.5, ~6.5 s' → (t0, t1, dur) with None for the parts that are absent."""
    t0 = t1 = dur = None
    m = re.search(r'(\d+(?:\.\d+)?)\s*(?:[-–—]|to)\s*(\d+(?:\.\d+)?)', s)
    if m:
        t0, t1 = float(m.group(1)), float(m.group(2))
    m = re.search(r'~\s*(\d+(?:\.\d+)?)', s)
    if m:
        dur = float(m.group(1))
    return t0, t1, dur


def _seconds(v):
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r'(\d+(?:\.\d+)?)', str(v))
    return float(m.group(1)) if m else None


def quotes(s):
    """Every on-screen string written verbatim in quotes ("..." or “...”)."""
    return [a or b for a, b in QUOTES.findall(s or '')]


def parse(text):
    """STORYBOARD.md → manifest dict: globals, sections, beats[], warnings[]. Lenient: never raises."""
    fm, body, warnings = frontmatter(text)
    man = {'globals': fm, 'sections': {'direction': [], 'decisions': [], 'changes': [], 'still_open': [], 'locked': [],
                                       'other': {}},
           'beats': [], 'warnings': warnings}
    cur, sect, sect_depth = None, None, 0
    for ln, raw in enumerate(body.splitlines(), 1):
        hm = HEAD.match(raw)
        if hm:
            n, title = int(hm.group(2)), hm.group(3)
            t0 = t1 = dur = None
            sm = SPAN.search(title)
            if sm:
                t0, t1, dur = _times(sm.group(1))
                title = title[:sm.start()].strip()
            cur = {'index': len(man['beats']), 'number': n, 'title': title.strip(' -–—'), 't0': t0, 't1': t1,
                   'dur': dur, 'fields': {}, 'extra': {}, 'narrative': [], 'line': ln}
            man['beats'].append(cur); sect = None
            if dur is None and t0 is not None and t1 is not None:
                cur['dur'] = round(t1 - t0, 3)
            if n != len(man['beats']):
                warnings.append('beat %02d at line %d is out of order (expected %02d)' % (n, ln, len(man['beats'])))
            continue
        sm = SECT.match(raw)
        if sm and not raw.startswith('#' * 4):
            cur = None
            name = sm.group(2).lower()
            if name.startswith('video direction') or name == 'direction':
                sect = 'direction'
            elif name.startswith('decision'):
                sect = 'decisions'
            elif name.startswith('changes from'):
                man['sections']['changes'].append({'from': sm.group(2), 'notes': []}); sect = 'changes'
            elif name.startswith('still open'):
                sect = 'still_open'
            elif name.startswith('locked'):
                sect = 'locked'
            else:
                sect = 'other:' + sm.group(2)
                man['sections']['other'][sm.group(2)] = []
            continue
        if cur is not None:
            bm = BULLET.match(raw)
            if bm:
                key = re.sub(r'\s+', '_', bm.group(1).strip().lower())
                key = ALIASES.get(key, key)
                val = bm.group(2).strip()
                cur['_last'] = key
                cur['fields'][key] = val
            elif raw.startswith((' ', '\t')) and raw.strip() and cur.get('_last'):
                cur['fields'][cur['_last']] += ' ' + raw.strip()          # continuation line
            elif raw.strip():
                cur['narrative'].append(raw.rstrip()); cur['_last'] = None
            continue
        if sect and raw.strip():
            item = raw.strip()
            if item.startswith(('- ', '* ')):
                item = item[2:]
            if sect == 'changes':
                man['sections']['changes'][-1]['notes'].append(item)
            elif sect.startswith('other:'):
                man['sections']['other'][sect[6:]].append(item)
            else:
                man['sections'][sect].append(item)
    for b in man['beats']:
        b.pop('_last', None)
        f = b['fields']
        if 'duration' in f and b['dur'] is None:
            b['dur'] = _seconds(f['duration'])
        if 't0' in f and b['t0'] is None:
            b['t0'] = _seconds(f['t0'])
        if b['t0'] is not None and b['dur'] is not None and b['t1'] is None:
            b['t1'] = round(b['t0'] + b['dur'], 3)
        b['quotes'] = quotes(f.get('screen', ''))
        b['real'] = (f.get('real') or '').strip().lower().split()[0] if f.get('real') else ''
        if f.get('real') and b['real'] not in REAL_TAGS:
            warnings.append('beat %02d: real: "%s" is not one of %s' % (b['number'], f['real'], '|'.join(REAL_TAGS)))
        b['narrative'] = '\n'.join(b['narrative']).strip()
    return man


def set_field(text, n, key, value):
    """Rewrite one '- key: value' bullet of beat n in place (or insert it after the beat's last bullet).
    Multi-line values collapse to one line; the rest of the document is untouched."""
    value = ' '.join(str(value).split())
    lines = text.splitlines(keepends=True)
    start = end = None
    for i, raw in enumerate(lines):
        hm = HEAD.match(raw.rstrip('\n'))
        if hm and int(hm.group(2)) == n and start is None:
            start = i
        elif start is not None and (hm or (SECT.match(raw.rstrip('\n')) and not raw.startswith('####'))):
            end = i; break
    if start is None:
        raise KeyError('beat %02d not found' % n)
    end = end if end is not None else len(lines)
    last_bullet = start
    for i in range(start + 1, end):
        bm = BULLET.match(lines[i].rstrip('\n'))
        if bm:
            last_bullet = i
            k = ALIASES.get(re.sub(r'\s+', '_', bm.group(1).strip().lower()), re.sub(r'\s+', '_', bm.group(1).strip().lower()))
            if k == ALIASES.get(key, key):
                lines[i] = '- %s: %s\n' % (bm.group(1).strip(), value)
                return ''.join(lines)
    lines.insert(last_bullet + 1, '- %s: %s\n' % (key, value))
    return ''.join(lines)


# ------------------------------------------------------------------------------------------------ helpers for check
def words(s):
    return [w for w in re.findall(r"[A-Za-z0-9][\w'’-]*", s or '')]


def norm(s):
    return ' '.join(re.sub(r'[^\w\s]', ' ', re.sub(r"['’]", '', (s or '').lower())).split())


def load_json(path):
    if path and os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    return None


def strip_code_comments(s):
    return re.sub(r'(?m)//[^\n]*', ' ', re.sub(r'/\*.*?\*/|<!--.*?-->', ' ', s, flags=re.S))


def phase_spans(phases):
    """phases.json → {name: (start, end)} where end = next phase start (or total): the beat the phase owns."""
    out, ph = {}, phases.get('phases', [])
    for i, p in enumerate(ph):
        end = ph[i + 1]['start'] if i + 1 < len(ph) else float(phases.get('total', p['start'] + p['dur']))
        out[p['name']] = (float(p['start']), float(end), float(p['dur']))
    return out


# ------------------------------------------------------------------------------------------------ v5.3 story rules
def vo_line(v):
    """The spoken words of a `vo:` bullet: the text inside its outer quotes (a note after the closing quote is dropped)."""
    s = (v or '').strip()
    if s and s[0] in '"“':
        end = max(s.rfind('"'), s.rfind('”'))
        if end > 0:
            return s[1:end].strip()
    return s


def load_script(project, name='film', path=None):
    """vo_script.py → ({'gap', 'pad', 'phases': [{name, voice, text, ...}], 'voices': {...}}, None), or (None, why).
    The file is imported by path under a private module name, with the project on sys.path for its own imports,
    its prints swallowed and no bytecode written. Phase text is whitespace-normalised."""
    path = path or os.path.join(project or '.', 'vo_script.py')
    if not os.path.exists(path):
        return None, 'no vo_script.py'
    import importlib.util
    root = os.path.dirname(os.path.abspath(path))
    flag, added = sys.dont_write_bytecode, False
    sys.dont_write_bytecode = True
    try:
        if root not in sys.path:
            sys.path.insert(0, root); added = True
        spec = importlib.util.spec_from_file_location('_vo_script_for_storyboard', path)
        mod = importlib.util.module_from_spec(spec)
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
        scene = (getattr(mod, 'SCENES', None) or {}).get(name)
        if not isinstance(scene, dict) or not isinstance(scene.get('phases'), list):
            return None, 'vo_script.py has no SCENES["%s"]' % name
        phases = [dict(p, text=' '.join(str(p.get('text') or '').split())) for p in scene['phases'] if isinstance(p, dict) and p.get('name')]
        return {'gap': float(scene.get('gap', 0.4)), 'pad': float(scene.get('pad', 0.0)), 'phases': phases,
                'voices': dict(getattr(mod, 'VOICES', None) or {})}, None
    except (Exception, SystemExit) as e:
        return None, 'vo_script.py could not be read (%s: %s)' % (type(e).__name__, str(e)[:80])
    finally:
        sys.dont_write_bytecode = flag
        if added and root in sys.path:
            sys.path.remove(root)


def film_tail(project, film=None):
    """Seconds the build holds the film after the last word: the tail the project's own build_film.py will use.
    `TAIL = 3.6` there gives 3.6; a project that edited the number gets its number; a build that takes it from
    film.json (`TAIL = float(C.get('tail', 3.6))`) gets film.json "tail", else that default. film.json "tail" is
    read in that case only, so this never differs from the build. Without a build_film.py: 3.6."""
    bf = os.path.join(project or '.', 'build_film.py')
    if os.path.exists(bf):
        try:
            with open(bf, encoding='utf-8', errors='replace') as fh:
                src = fh.read()
        except OSError:
            return DEFAULT_TAIL
        m = re.search(r'''(?m)^TAIL\s*=\s*(?:float\(\s*)?C\.get\(\s*['"]tail['"]\s*,\s*([0-9]+(?:\.[0-9]+)?)''', src)
        if m:
            v = (film or {}).get('tail')
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else float(m.group(1))
        m = re.search(r'(?m)^TAIL\s*=\s*([0-9]+(?:\.[0-9]+)?)', src)
        if m:
            return float(m.group(1))
    return DEFAULT_TAIL


def parse_proofmap(text):
    """PROOFMAP.md → [{thing, beat, status, proof}] from its table. The header row names the columns ("named thing",
    "beat", "status", "proof on screen"); rows that still hold a template placeholder are skipped. A further table in
    the file is read by its own header, so one without a "thing" column adds nothing."""
    rows, cols = [], None
    for raw in re.sub(r'<!--.*?-->', '', text or '', flags=re.S).splitlines():
        s = raw.strip()
        if not s.startswith('|'):
            cols = None                               # the table has ended; the next one brings its own header
            continue
        cells = [c.strip() for c in s.strip('|').split('|')]
        if all(re.fullmatch(r':?-{2,}:?', c) for c in cells if c):
            continue
        if cols is None:
            low = [c.lower() for c in cells]
            cols = {k: next((i for i, c in enumerate(low) if any(x in c for x in names)), None)
                    for k, names in (('thing', ('thing', 'named')), ('beat', ('beat',)), ('status', ('status',)), ('proof', ('proof',)))}
            continue
        row = {k: (cells[i] if i is not None and i < len(cells) else '') for k, i in cols.items()}
        if row['thing'] and not PLACEHOLDER.fullmatch(row['thing']):
            rows.append(row)
    return rows


def spoken_forms(project, film=None):
    """(say, spoken) for the TTS spelling hints: `say` is the sorted written forms that a pronunciation.json "say"
    block covers (the `all` block and every voice's), which the generator sends in their spoken spelling; `spoken` is
    glossary.json "spoken" {written form: spoken spelling}, which the generator does not apply. Both empty for a
    project with neither file, so a 5.2.6 project is hinted exactly as before."""
    def read(rel):
        try:
            with open(os.path.join(project or '.', rel), encoding='utf-8-sig') as fh:
                doc = json.load(fh)
            return doc if isinstance(doc, dict) else {}
        except (OSError, ValueError):
            return {}
    pron = read('pronunciation.json')
    blocks = [pron.get('all')] + (list(pron['voices'].values()) if isinstance(pron.get('voices'), dict) else [])
    say = sorted({str(k) for b in blocks if isinstance(b, dict) and isinstance(b.get('say'), dict) for k in b['say']})
    g = (film or {}).get('glossary')
    gl = read(g if isinstance(g, str) and g.strip() else 'glossary.json').get('spoken')
    return say, ({str(k): str(v) for k, v in gl.items()} if isinstance(gl, dict) else {})


def story_context(project, man=None, film=None, name=None, brief_path=None, script_path=None, proofmap_path=None,
                  read_script=True):
    """Gather what the story rules read besides STORYBOARD.md: BRIEF.md (through tools/brief.py), film.json,
    vo_script.py and PROOFMAP.md. `on` says whether the project is configured for the rules (BRIEF.md carries a v5.3
    key, or film.json names a genre) and `why` says how. vo_script.py is imported only when the rules are on or a
    beat says `vo: @script`, so a 5.2.6 project is read exactly as before (read_script=False never imports it)."""
    film = film or {}
    name = name or film.get('name', 'film')
    ctx = {'on': False, 'why': '', 'notes': [], 'brief': None, 'genre': str(film.get('genre') or '').strip().lower(),
           'outcome': '', 'surfaces': None, 'must_show': [], 'cap': None, 'cap_from': '', 'tail': film_tail(project, film),
           'camera': str(film.get('product_camera') or '').strip().lower(), 'script': None, 'script_order': [],
           'script_note': '', 'proofmap': None, 'cap_error': ''}
    why, bcap = [], None
    brief_path = brief_path or os.path.join(project or '.', 'BRIEF.md')
    if os.path.exists(brief_path):
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import brief as BR
            with open(brief_path, encoding='utf-8') as fh:
                b = BR.parse(fh.read())
            ctx['brief'] = b
            if BR.is_story(b):
                f = b['fields']
                why.append('BRIEF.md carries v5.3 keys')
                ctx['outcome'] = str(f.get('outcome', '')).strip()
                ctx['genre'] = ctx['genre'] or str(f.get('genre', '')).strip().lower()
                ctx['camera'] = ctx['camera'] or str(f.get('product_camera', '')).strip().lower()
                ctx['surfaces'] = BR.surfaces(b) if BR._has_section(b, 'surfaces') else None
                ctx['must_show'] = BR.must_show(b)
                bcap = BR._num(f.get('max_length_s'))
        except Exception as e:
            ctx['notes'].append('BRIEF.md could not be read through tools/brief.py (%s) — the rules that need the brief are skipped' % type(e).__name__)
    if str(film.get('genre') or '').strip():                         # "genre": null or "" names no genre
        why.append('film.json names a genre')
    fcap = positive_seconds(film.get('max_length_s'))
    if film.get('max_length_s') is not None and fcap is None:        # a cap that is set and cannot be read is not "no cap"
        ctx['cap_error'] = ('film.json max_length_s %s is not a positive number of seconds — write the number, without quotes '
                            '(python tools/brief.py BRIEF.md --seed-film --write does)' % json.dumps(film.get('max_length_s'), ensure_ascii=False)[:40])
    if fcap is not None:
        ctx['cap'], ctx['cap_from'] = fcap, 'film.json'
    elif bcap is not None:
        ctx['cap'], ctx['cap_from'] = float(bcap), 'BRIEF.md'
    if fcap is not None and bcap is not None and abs(fcap - float(bcap)) > 1e-6:
        ctx['notes'].append('max_length_s is %g in film.json and %g in BRIEF.md — run brief.py --seed-film --write' % (fcap, float(bcap)))
    ctx['on'], ctx['why'] = bool(why), ' and '.join(why)
    ctx['say'], ctx['spoken'] = spoken_forms(project, film)
    uses_script = any((b['fields'].get('vo') or '').strip().lower() == '@script' for b in (man or {}).get('beats', []))
    if read_script and (ctx['on'] or uses_script or script_path):
        sc, note = load_script(project, name, script_path)
        if sc is not None:
            ctx['script'] = {p['name']: p['text'] for p in sc['phases']}
            ctx['script_order'] = [p['name'] for p in sc['phases']]
        ctx['script_note'] = note or ''
    pm = proofmap_path or os.path.join(project or '.', 'PROOFMAP.md')
    if ctx['on'] and os.path.exists(pm):
        try:
            with open(pm, encoding='utf-8', errors='replace') as fh:      # a file saved in another encoding is still a table
                ctx['proofmap'] = parse_proofmap(fh.read())
        except OSError as e:
            ctx['notes'].append('PROOFMAP.md could not be read (%s) — must-show items are matched against the beats only' % type(e).__name__)
    return ctx


def resolve_vo(man, story=None):
    """→ ({beat index: narration}, {beat index: why it could not be resolved}). A beat that says `vo: @script`
    takes the vo_script.py text of its phase (its `phase:` field, else the phase at its own position); every other
    beat keeps the line it carries."""
    script, order = (story or {}).get('script'), (story or {}).get('script_order') or []
    out, miss = {}, {}
    for b in man['beats']:
        raw = b['fields'].get('vo') or ''
        if raw.strip().lower() != '@script':
            out[b['index']] = raw
            continue
        ph = b['fields'].get('phase') or (order[b['index']] if b['index'] < len(order) else None)
        out[b['index']] = ''
        if script is None:
            miss[b['index']] = (story or {}).get('script_note') or 'vo_script.py was not read'
        elif ph not in script:
            miss[b['index']] = 'vo_script.py has no phase "%s"' % ph
        else:
            out[b['index']] = script[ph]
    return out, miss


def _content(s):
    """Content words of a sentence, in order, once each: lower-cased, no stop words, longer than three letters."""
    out = []
    for w in norm(s).split():
        if w not in STOP and len(w) > 3 and w not in out:
            out.append(w)
    return out


def _same_word(a, b):
    """safe / safety, protect / protected, region / regions: equal, or a shared stem of four letters or more that
    leaves at most two letters of the shorter word over."""
    if a == b:
        return True
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n >= 4 and n >= min(len(a), len(b)) - 2


def _found(words_, text):
    """The words of `words_` that occur in `text` (by _same_word)."""
    have = norm(text).split()
    return [w for w in words_ if any(_same_word(w, h) for h in have)]


def story_checks(man, story, build=False, phases=None, vo=None):
    """The v5.3 story rules → (errors, warnings); `story` comes from story_context(). Rules that fail at --build warn
    before it. With story['on'] false only the length cap runs, and only when a cap is set."""
    E, W = [], []
    beats = man['beats']
    late = E if build else W
    note = '' if build else ' (fails at --build)'
    vo = vo or {}
    by_no = {b['number']: b for b in beats}

    # ---- the hard cap: the plan (and the measured narration) plus the tail must fit
    cap, tail = story.get('cap'), float(story.get('tail', DEFAULT_TAIL))
    if story.get('cap_error'):           # a cap that is set and cannot be read: configured and broken, so it fails
        late.append('%s%s' % (story['cap_error'], note))
    if cap:
        end = max([b['t1'] or 0 for b in beats] + [0])
        if end and end + tail > cap + 0.05:
            late.append('the plan ends at %.1f s; with the %.1f s tail the film runs %.1f s, over max_length_s %g (%s) — cut or '
                        'merge lines first (python tools/budget.py)%s' % (end, tail, end + tail, cap, story.get('cap_from', ''), note))
        tot = float((phases or {}).get('total') or 0)
        if tot and tot + tail > cap + 0.05:
            late.append('the narration runs %.1f s; with the %.1f s tail the film runs %.1f s, over max_length_s %g (%s) — '
                        'python tools/budget.py lists what to cut%s' % (tot, tail, tot + tail, cap, story.get('cap_from', ''), note))
    if not story.get('on'):
        return E, W
    W.extend(story.get('notes') or [])

    def pic(b):
        return picture_of(b) or ('product' if b['real'] == 'recorded' else 'card')

    def unfilled(v):
        return bool(PLACEHOLDER.fullmatch((v or '').strip()))

    def has(b, k):                       # a template placeholder counts in a plan and not at --build; "tbd" never counts
        v = (b['fields'].get(k) or '').strip()
        if unfilled(v):
            return not build
        # an answer carries a letter or a digit (of any script) and is not one of the words that say nothing
        return bool(re.search(r'[^\W_]', v)) and v.lower().strip(' .!?…') not in NOT_AN_ANSWER

    def yes(b, k):
        return str(b['fields'].get(k, '')).strip().lower().startswith(('y', 'true'))

    for b in beats:
        p = (b['fields'].get('picture') or '').strip()
        if p and not unfilled(p) and p.lower().split()[0].strip('.,;') not in PICTURES:
            W.append('beat %02d: picture: "%s" is not one of %s' % (b['number'], p[:24], '|'.join(PICTURES)))

    # ---- problem, capability, proof, result on every recorded product beat
    product = [b for b in beats if b['real'] == 'recorded' and pic(b) == 'product']
    head = {}                            # beat number → the product beat whose problem and result it carries
    for b in product:
        f, n = b['fields'], b['number']
        c = (f.get('continues') or '').strip()
        if c and not unfilled(c):
            m = re.search(r'\d+', c)
            tgt = int(m.group()) if m else None
            if tgt in head:
                head[n] = head[tgt]
                continue
            late.append('beat %02d: continues: %s must name an earlier recorded product beat%s' % (n, c[:24], note))
        head[n] = n
        missing = [k for k in PRODUCT_FIELDS if not has(b, k)]
        if 'problem' in missing or 'result' in missing:
            late.append('beat %02d: a product beat needs "problem:" and "result:" (missing: %s) — what the viewer cannot do '
                        'before this beat, and what the screen shows to be true after it; a beat that only continues an '
                        'earlier one says "continues: NN", and camera footage that is not the product says "picture: real"%s'
                        % (n, ', '.join(missing), note))
        elif missing:
            W.append('beat %02d: no "%s:" line — a product beat also names the one capability it shows, what on the recorded '
                     'screen proves the result, and the surface it is recorded on' % (n, ':", "'.join(missing)))

    # ---- the surface a product beat is recorded on must be one the brief lists
    def surface_of(b):
        own = (b['fields'].get('surface') or '').strip()
        return own or (by_no[head[b['number']]]['fields'].get('surface') or '').strip()

    listed, unlisted = story.get('surfaces'), []
    for b in product:
        n, s = b['number'], surface_of(b)
        if not s or unfilled(s):                  # missing (reported above), or a plan that still holds the placeholder
            continue
        if listed is None:
            unlisted.append(n)
        else:
            hit = next((x for x in listed if norm(x['name']) == norm(s)), None)
            if hit is None:
                late.append('beat %02d: surface "%s" is not in BRIEF.md ## Surfaces (%s)%s'
                            % (n, s, ', '.join(x['name'] for x in listed) or 'the list is empty', note))
            elif hit['show_only'] and (yes(b, 'verbatim') or yes(b, 'interactive')):
                late.append('beat %02d: types or clicks on "%s", which BRIEF.md lists as show only — an interactive beat is '
                            'recorded on a surface the end user works in%s' % (n, s, note))
    if unlisted:
        late.append('beat%s %s name%s a surface but BRIEF.md has no "## Surfaces" list to check it against%s'
                    % ('s' if len(unlisted) > 1 else '', ', '.join('%02d' % n for n in unlisted), '' if len(unlisted) > 1 else 's', note))

    # ---- a setup is paid off later
    def ids(v):
        return [norm(x) for x in re.split(r'[;,]', v or '') if norm(x) and not unfilled(x)]

    setups, payoffs = {}, {}
    for b in beats:
        for i in ids(b['fields'].get('setup')):
            setups.setdefault(i, b['number'])
        for i in ids(b['fields'].get('payoff')):
            payoffs.setdefault(i, []).append(b['number'])
    for i, n in setups.items():
        if not any(p > n for p in payoffs.get(i, [])):
            late.append('beat %02d: setup "%s" is never paid off — a later beat needs "payoff: %s"%s' % (n, i, i, note))
    for i, ns in payoffs.items():
        if i not in setups:
            W.append('beat %02d: payoff "%s" has no earlier "setup: %s"' % (ns[0], i, i))

    # ---- the storyboard's narration is the script's narration
    script, order = story.get('script'), story.get('script_order') or []
    if script is None and story.get('script_note') and story['script_note'] != 'no vo_script.py':
        W.append('%s — the narration lines cannot be compared with the script' % story['script_note'])
    if script is not None:
        diffs, compared = [], 0
        for b in beats:
            raw = (b['fields'].get('vo') or '').strip()
            if is_silent(raw) or raw.lower() == '@script' or (not build and PLACEHOLDER.search(raw)):
                continue
            ph = b['fields'].get('phase') or (order[b['index']] if b['index'] < len(order) else None)
            if ph not in script:
                W.append('beat %02d: phase "%s" is not in vo_script.py — its line cannot be compared with the script' % (b['number'], ph))
                continue
            compared += 1
            a, c = norm(vo_line(raw)).split(), norm(script[ph]).split()
            if a != c:
                i = next((k for k in range(min(len(a), len(c))) if a[k] != c[k]), min(len(a), len(c)))
                diffs.append((b['number'], ph, i + 1, a[i] if i < len(a) else '(the line ends)', c[i] if i < len(c) else '(the line ends)'))
        if not build and len(diffs) > 2 and len(diffs) * 2 > compared:
            W.append('vo_script.py does not carry this plan yet: %d of %d narration lines differ (beats %s) — write them into '
                     'the script, or use "vo: @script"%s' % (len(diffs), compared, ', '.join('%02d' % d[0] for d in diffs), note))
        else:
            for n, ph, i, x, y in diffs:
                late.append('beat %02d: vo: differs from vo_script.py phase "%s" at word %d ("%s" here, "%s" in the script) — the '
                            'script is what gets voiced: make the two equal, or write "vo: @script"%s' % (n, ph, i, x, y, note))

    # ---- the film ends on the outcome, in the customer's terms
    def spoken(b):
        return not is_silent(vo.get(b['index']))

    def lockup(b):
        return bool(LOCKUP.search(b['fields'].get('type') or '') or LOCKUP.search(b['title'] or ''))

    outcome = story.get('outcome') or ''
    ow = _content(outcome)
    if ow:
        locks = [b for b in beats if lockup(b)]
        pool = [b for b in beats if spoken(b) and not lockup(b) and (not locks or b['index'] < locks[-1]['index'])]
        if pool and not PLACEHOLDER.search(vo.get(pool[-1]['index']) or ''):      # a close nobody has written yet is not read
            last = pool[-1]
            hit = _found(ow, vo_line(vo.get(last['index'], '')))
            need = max(1, int(math.ceil(OUTCOME_COVERAGE * len(ow))))
            if len(hit) < need:
                gone = [w for w in ow if w not in hit]
                W.append('beat %02d (the last narrated beat%s) carries %d of the %d outcome words (missing: %s%s) — end on the '
                         'outcome in the customer\'s terms: "%s"' % (last['number'], ' before the lock-up' if locks else '', len(hit), len(ow),
                                                                     ', '.join(gone[:6]), ' …' if len(gone) > 6 else '', outcome))

    # ---- a story film is told with pictures: cards and chat fill at most a third of it
    def chat(b):
        return yes(b, 'chat') or bool(re.search(r'\bchat\b', surface_of(b) if b['number'] in head else (b['fields'].get('surface') or ''), re.I))

    if any(picture_of(b) in PHOTO for b in beats) and story.get('genre') not in CARD_LED:
        timed = [b for b in beats if b['t0'] is not None and b['t1'] is not None]
        total = sum(b['t1'] - b['t0'] for b in timed)
        cc = [b for b in timed if not lockup(b) and (pic(b) == 'card' or chat(b))]
        used = sum(b['t1'] - b['t0'] for b in cc)
        if total > 0 and used / total > CARD_SHARE + 1e-9:
            W.append('cards and chat fill %.0f %% of this story film (%.1f of %.1f s: beats %s) — over a third; give the time to '
                     'the place, the product and the result' % (100 * used / total, used, total, ', '.join('%02d' % b['number'] for b in cc)))

    # ---- every must-show item has a recorded beat that shows it
    recorded = [b for b in beats if b['real'] == 'recorded']
    pm = story.get('proofmap') or []

    def shown_text(b):
        f = b['fields']
        return ' '.join([b['title'] or ''] + [f.get(k) or '' for k in ('screen', 'proof', 'capability', 'start', 'end')])

    def beats_of(row):
        return [by_no[int(x)] for x in re.findall(r'\d+', row.get('beat') or '') if int(x) in by_no]

    for row in pm:
        st = (row.get('status') or '').strip().lower()
        if st.startswith('shown') and not any(x['real'] == 'recorded' for x in beats_of(row)):
            W.append('PROOFMAP.md: "%s" is marked shown in beat "%s", which is not a recorded beat of this storyboard'
                     % (row['thing'][:50], (row.get('beat') or '').strip() or '?'))
    for item in story.get('must_show') or []:
        cw = [w for w in norm(item).split() if w not in STOP and len(w) > 2]
        if not cw:
            continue
        need = max(1, int(math.ceil(MUST_SHOW_COVERAGE * len(cw) - 1e-9)))
        row = (next((r for r in pm if norm(r['thing']) == norm(item)), None)                   # the same words first,
               or next((r for r in pm if len(_found(cw, r['thing'])) >= need), None))           # then a row that carries most of them
        if row is not None:
            st = (row.get('status') or '').strip().lower()
            if not st.startswith('shown'):
                W.append('must show "%s" is "%s" in PROOFMAP.md — record the take that shows it, or take it out of the brief'
                         % (item[:60], st or 'without a status'))
            continue                     # a shown row with a wrong beat was reported above
        if not any(len(_found(cw, shown_text(b))) >= need for b in recorded):
            W.append('must show "%s" maps to no recorded beat — show it on a recorded screen and name it in that beat\'s '
                     'proof: or screen: line (or add its row to PROOFMAP.md), or take it out of BRIEF.md ## Must show' % item[:60])
    return E, W


# ------------------------------------------------------------------------------------------------ check
def _sentences(s):
    """How many sentences a start:/end: line carries (a terminal . ! ? followed by a space and a capital)."""
    s = QUOTES.sub('"x"', (s or '').strip())        # quoted on-screen strings carry their own punctuation
    if not s:
        return 0
    return 1 + len(re.findall(r'[.!?]\s+(?=[A-Z"“])', s))


def load_approvals(path):
    """out/review/approvals.json -> {beat: {'start': bool, 'end': bool, 'by': str, 'at': str}}; {} when absent/unreadable."""
    d = load_json(path)
    out = {}
    for a in (d or {}).get('approvals', []) if isinstance(d, dict) else []:
        try:
            n = int(a.get('beat'))
        except (TypeError, ValueError):
            continue
        cur = out.setdefault(n, {'start': False, 'end': False})
        for k in ('start', 'end'):
            if a.get(k) is True:
                cur[k] = True
            elif a.get(k) is False:
                cur[k] = False
        for k in ('by', 'at'):
            if a.get(k):
                cur[k] = a[k]
    return out


def load_holds(timeline_path):
    """out/timeline.json → [{id, t0, t1, hold}] (holds[] + shots[] carrying `hold`); [] when absent."""
    tl = load_json(timeline_path) or {}
    rows = [dict(h) for h in tl.get('holds', []) or [] if isinstance(h, dict) and all(isinstance(h.get(k), (int, float)) for k in ('t0', 't1', 'hold'))]
    seen = {(r['t0'], r['t1']) for r in rows}
    rows += [{'id': sh.get('clip') or 'shot', 't0': sh['t0'], 't1': sh['t1'], 'hold': sh['hold']} for sh in tl.get('shots', []) or []
             if isinstance(sh.get('hold'), (int, float)) and sh.get('t0') is not None and sh.get('t1') is not None and (sh['t0'], sh['t1']) not in seen]
    return rows


def check(man, phases=None, clips=None, qa=None, brief=None, authored_text='', autonomous=False, build=False,
          pace=None, approvals=None, holds=None, pair_beats=None, story=None):
    """Return (errors, warnings, rows). rows = per-beat table for the plan echo (number, name, span, real, why).
    approvals: {beat: {'start','end'}} from load_approvals(); when given (not None) and build=True, every beat's END
    frame must be approved.
    story (v5.3): the dict from story_context(). None (every caller before v5.3) runs no story rule at all."""
    E, W, rows = [], [], []
    qa = qa or {}
    VO, vo_missing = resolve_vo(man, story)                 # `vo: @script` → the script's line; any other beat → its own
    locked = (story or {}).get('camera') == 'locked'        # only the wording of two hints depends on it
    # on a v5.3 project a beat tagged `picture: real` or `picture: 3d` is camera footage or a 3D scene: the advisories written
    # for cards (length, quoted words) and for product screens (length, camera line) do not apply to it
    photo = {b['index'] for b in man['beats'] if picture_of(b) in PHOTO} if (story or {}).get('on') else set()
    pace = pace or qa.get('pace') or {}
    warn_lo, warn_hi = pace.get('warn', [1.8, 3.0])
    fail_hi, max_words = pace.get('fail', 3.4), pace.get('max_words', 24)
    g, beats = man['globals'], man['beats']
    W.extend(man['warnings'])
    if not beats:
        return ['no beats found (headings look like "## Beat 01 — Name (t0–t1, ~dur s)")'], W, rows
    if not g.get('message'):
        E.append('frontmatter: message is empty — the film has to say one thing')
    target = _seconds(g.get('duration')) if g.get('duration') not in (None, '') else None

    # --- review loop: version and lock
    ver = g.get('version', 1)
    try:
        ver = int(str(ver).lstrip('vV'))
    except ValueError:
        W.append('frontmatter: version "%s" is not a number' % g.get('version')); ver = None
    nchg = len(man['sections']['changes'])
    if ver is not None and ver != nchg + 1:
        E.append('version is v%s but there are %d "## Changes from" blocks (expected v%d)' % (ver, nchg, nchg + 1))
    if not man['sections']['locked'] and not autonomous:
        E.append('no "## Locked" section — build only after the lock (or pass --autonomous for a drive-it run)')

    # --- arithmetic
    total_planned = 0.0
    for i, b in enumerate(beats):
        if b['t0'] is None or b['t1'] is None:
            E.append('beat %02d: heading needs absolute times "(t0–t1, ~dur s)"' % b['number']); continue
        d = b['t1'] - b['t0']
        if b['dur'] is not None and abs(b['dur'] - d) > 0.15:
            E.append('beat %02d: ~%.1f s stated but %.1f–%.1f is %.1f s' % (b['number'], b['dur'], b['t0'], b['t1'], d))
        if i and beats[i - 1]['t1'] is not None and abs(beats[i - 1]['t1'] - b['t0']) > 0.15:
            E.append('beat %02d starts at %.1f but beat %02d ends at %.1f (beats must be contiguous)'
                     % (b['number'], b['t0'], beats[i - 1]['number'], beats[i - 1]['t1']))
        total_planned = max(total_planned, b['t1'])
        if b['real'] == 'recreated' and not (1.5 <= d <= 9.0) and b['index'] not in photo:
            W.append('beat %02d: recreated beat runs %.1f s (measured 1.5–3.5 s for promo cards, up to ~9 s for a two-reveal read)' % (b['number'], d))
        if b['real'] == 'recorded' and not (4.0 <= d <= 20.0) and b['index'] not in photo:
            W.append(('beat %02d: product beat runs %.1f s (a locked product shot wants 4–20 s: time to read the screen and one or two highlights)' if locked else
                      'beat %02d: product beat runs %.1f s (establish 0.9–1.6 → push 1.0–1.4 → hold 2–2.5 wants 4–20 s)') % (b['number'], d))
    if target and total_planned:
        drift = abs(total_planned - target) / target
        (E if drift > 0.10 else W if drift > 0.05 else []).append(
            'beats sum to %.1f s, frontmatter duration is %.0f s (%.0f %% drift)' % (total_planned, target, drift * 100))

    # --- per-beat fields
    breathers, hero_texts, numbers = [], {}, {b['number'] for b in beats}
    for b in beats:
        f, n = b['fields'], b['number']
        if not b['real']:
            E.append('beat %02d: real: recorded|recreated|placeholder is required' % n)
        for key in ('why', 'constraint', 'screen', 'seam'):
            if not f.get(key):
                E.append('beat %02d: "%s:" is required' % (n, key))
        if not f.get('vo') and not f.get('silent'):
            E.append('beat %02d: "vo:" is required (write "vo: silent" for a beat the visual carries alone)' % n)
        if f.get('why') and not any(w in norm(g.get('message', '')) for w in norm(f['why']).split() if w not in STOP and len(w) > 3):
            W.append('beat %02d: why: shares no content word with the message — trace it or cut the beat' % n)
        # first / last frame: the storyboard is a contract on where a beat opens and where it leaves the viewer
        for key in ('start', 'end'):
            v = f.get(key)
            if v and _sentences(v) > 1:
                W.append('beat %02d: %s: is %d sentences — one sentence: what the viewer sees at that instant' % (n, key, _sentences(v)))
            if v and len(words(v)) > 40:
                W.append('beat %02d: %s: runs %d words — name the elements and their state, not the motion between' % (n, key, len(words(v))))
        if b['real'] == 'recreated' and not f.get('end'):
            (E if build else W).append('beat %02d: recreated beats need an "end:" line (the last frame, one sentence) — the next cut lands on it%s'
                                       % (n, '' if build else ' (fails at --build)'))
        if b['real'] in ('recreated', 'recorded') and not f.get('start'):
            W.append('beat %02d: no "start:" line — say what is on screen on the first frame' % n)
        # move first, then hold (gates/hold_gate.py): a recreated beat declares the fraction after which only the background moves,
        # or writes a waiver with its reason — `hold: none (…)`; a footage match-cut must not carry one
        hv = (f.get('hold') or '').strip()
        if b['real'] == 'recreated':
            if not hv:
                W.append('beat %02d: recreated beat has no "hold:" (fraction, e.g. 0.6 — or "none (reason)"); hold_gate requires one at QA' % n)
            elif re.fullmatch(r'0?\.\d+|1(\.0+)?', hv.split()[0]):
                hf = float(hv.split()[0])
                if not (0.3 <= hf <= 0.95):
                    E.append('beat %02d: hold: %.2f is outside 0.3–0.95' % (n, hf))
                # the plan and the scene must say one number: FILM.holds / shots.js hold (out/timeline.json) vs this line
                if holds is not None and b['t0'] is not None and b['t1'] is not None:
                    s0, e0 = b.get('actual') or (b['t0'], b['t1'])
                    mid = (s0 + e0) / 2.0
                    row = next((r for r in holds if float(r['t0']) <= mid < float(r['t1'])), None)
                    if row is None:
                        W.append('beat %02d: hold: %.2f in the plan but no FILM.holds / shots.js hold row covers %.1f–%.1f s in out/timeline.json (hold_gate fails at QA)' % (n, hf, s0, e0))
                    elif abs(float(row['hold']) - hf) > 0.05:
                        E.append('beat %02d: hold: %.2f in the plan but the scene declares %.2f (%s in out/timeline.json) — one number, change the one that is wrong' % (n, hf, float(row['hold']), row.get('id', '?')))
            elif holds is not None and hv.lower().startswith(('none', 'no')) and b['t0'] is not None and b['t1'] is not None:
                s0, e0 = b.get('actual') or (b['t0'], b['t1'])
                mid = (s0 + e0) / 2.0
                row = next((r for r in holds if float(r['t0']) <= mid < float(r['t1'])), None)
                if row is not None:
                    W.append('beat %02d waives its hold but the scene declares one (%s, %.2f) — drop the waiver or the row' % (n, row.get('id', '?'), float(row['hold'])))
            elif not hv.lower().startswith(('none', 'no')):
                W.append('beat %02d: hold: "%s" is neither a fraction nor "none (reason)"' % (n, hv[:30]))
            elif '(' not in hv and len(hv.split()) < 3:
                W.append('beat %02d: hold: none — say why in brackets; the gate prints the reason' % n)
        elif b['real'] == 'recorded' and hv and re.search(r'match', f.get('seam', ''), re.I):
            E.append('beat %02d: hold: on a footage match-cut — motion must carry through that cut (hold is for recreated beats)' % n)
        if approvals is not None and build and (pair_beats is None or n in pair_beats):
            ap = approvals.get(n) or {}
            if not ap.get('end'):
                E.append('beat %02d: END frame not approved (approvals.json) — approve it in the review pack or pass --no-require-approvals' % n)
        if b['real'] == 'recreated':
            mo = (f.get('motion') or '').upper()
            if not f.get('motion'):
                E.append('beat %02d: recreated beats need a "motion:" line (VERB + ease + duration)' % n)
            else:
                if not any(re.search(r'\b%s\b' % v, mo) for v in VERBS):
                    E.append('beat %02d: motion: names no verb (%s …) — an element without a verb is not designed' % (n, ', '.join(VERBS[:6])))
                if not re.search(r'\d+(\.\d+)?\s*s\b', mo, re.I):
                    W.append('beat %02d: motion: has no duration (e.g. "0.5 s")' % n)
                if not re.search(r'(SINE|POWER|EXPO|CUBIC|LINEAR|EASE)', mo):
                    W.append('beat %02d: motion: has no ease (sine-out for entrances, sine-in-out for moves)' % n)
                lazy = [v for v in LAZY_VERBS if re.search(r'\b%s\b' % v, mo)]
                if lazy and not str(f.get('breather', '')).lower().startswith('y'):
                    W.append('beat %02d: motion: uses %s — ambient drift reads as a screensaver; reveal on words instead' % (n, '/'.join(lazy)))
            if not b['quotes'] and b['index'] not in photo:
                W.append('beat %02d: recreated beat quotes no on-screen words — every word that renders must be in quotes' % n)
        if b['real'] == 'recorded':
            if not f.get('clip'):
                E.append('beat %02d: recorded beats must name the clip (clip: <id in clips.json>)' % n)
            elif clips is not None and f['clip'] not in {c.get('name') for c in clips}:
                E.append('beat %02d: clip "%s" is not in clips.json' % (n, f['clip']))
            if not f.get('camera') and b['index'] not in photo:
                W.append(('beat %02d: recorded beat has no camera: line (locked: say which highlight and which scroll step lead the eye)' if locked else
                          'beat %02d: recorded beat has no camera: line (establish → push → hold)') % n)
        if b['real'] == 'placeholder' and build:
            allowed = str((brief or {}).get('placeholders', 'no')).lower().startswith('y')
            (W if allowed else E).append('beat %02d is a placeholder%s' % (n, ' (allowed by BRIEF.md)' if allowed else ' — supply the capture or cut it before building'))
        if str(f.get('breather', '')).lower().startswith(('y', 'true')):
            breathers.append(n)
        if f.get('callback'):
            m = re.search(r'\d+', f['callback'])
            tgt = int(m.group()) if m else None
            if tgt not in numbers:
                E.append('beat %02d: callback: %s names a beat that does not exist' % (n, f['callback']))
            elif tgt >= n:
                E.append('beat %02d: callback: %02d must point backwards (plant first, return later)' % (n, tgt))
        if f.get('hero_prop') and f['hero_prop'].strip('—-– ') :
            q = quotes(f['hero_prop'])
            if q:
                hero_texts.setdefault(norm(q[0]), []).append(n)
        if len(b['quotes']) > qa.get('max_text_blocks', 4):
            W.append('beat %02d: %d on-screen strings at once (budget %d — fewer words, larger type)' % (n, len(b['quotes']), qa.get('max_text_blocks', 4)))
        for q in b['quotes']:
            if len(words(q)) > 9:
                W.append('beat %02d: on-screen string "%s…" is %d words — motion-graphics copy is a hero word, a stat, a one-word emphasis' % (n, q[:28], len(words(q))))
            if len(words(q)) >= 8 and VO[b['index']] and norm(q) in norm(VO[b['index']]):
                W.append('beat %02d: "%s…" is a narration sentence on screen — captions already print it (double-print)' % (n, q[:28]))
        if b['real'] == 'recreated' and build and authored_text:
            for q in b['quotes']:
                if norm(q) not in norm(authored_text):
                    E.append('beat %02d: on-screen string "%s" is not in the authored scene/shots files' % (n, q))
        # TTS spelling (skip verbatim beats: the typed question must stay word for word)
        if VO[b['index']] and not str(f.get('verbatim', '')).lower().startswith('y'):
            say, spoken = set((story or {}).get('say') or ()), (story or {}).get('spoken') or {}
            for pat, hint in TTS_RULES:
                for m in re.finditer(pat, VO[b['index']]):
                    if m.group().upper() in set(qa.get('tts_ok', ['OK', 'TV', 'US', 'UK', 'AI'])) or m.group() in say:
                        continue                                   # a form pronunciation.json "say" covers: the generator sends its spoken spelling
                    if m.group() in spoken:                        # the glossary knows how it is said, and the generator does not apply the glossary
                        hint = 'the glossary gives its spoken form ("%s"): write that in the line, or list the form under pronunciation.json "say"' % spoken[m.group()]
                    W.append('beat %02d: vo "%s" — %s' % (n, m.group(), hint))
                    break
        rows.append((n, b['title'], '%s–%s' % (b['t0'], b['t1']), b['real'], f.get('why', '')))
    if len(breathers) != 1:
        E.append('exactly one beat must be the breather (breather: yes) — found %s' % (breathers or 'none'))
    if len(hero_texts) > 1:
        E.append('the hero prop is quoted differently across beats: %s' % '; '.join('"%s" in %s' % (k[:40], v) for k, v in hero_texts.items()))

    # --- value-first spine: hook vocabulary and message by beat 2
    hooks = [b for b in beats[:2] if b['real'] != 'recorded']
    pats = qa.get('hook_banned_tokens', HOOK_BANNED)
    for b in hooks:
        txt = (VO[b['index']] + ' ' + b['fields'].get('screen', ''))
        for p in pats:
            m = re.search(p, txt)
            if m and not str(b['fields'].get('verbatim', '')).lower().startswith('y'):
                E.append('beat %02d (hook): "%s" is subject-internal vocabulary — the hook speaks outcome language' % (b['number'], m.group()))
                break
        # 5.2.6 looked at the raw bullet, so a quoted line slipped through; the quote is skipped only on a v5.3 project
        # (the same holds for the advice: a 5.2.6 project keeps the sentence it always printed)
        on = bool((story or {}).get('on'))
        if re.match(r'\s*["“]?\s*(welcome to|introducing)\b' if on else r'\s*(welcome to|introducing)\b', VO[b['index']], re.I):
            E.append('beat %02d: "Welcome to / Introducing" openings restart — %s' % (
                b['number'], 'open on the problem, in the audience\'s own terms' if on else 'open on tension, a question or a contrast'))
    types = [(b['number'], (b['fields'].get('type') or '').lower()) for b in beats]
    if not any(t in ('value', 'claim', 'promise', 'thesis', 'message') for n, t in types[:2]):
        W.append('no beat in the first two is tagged type: value|claim — the value claim lands by beat 2, everything after is evidence')
    if types and all(t not in ('value', 'claim', 'promise', 'thesis', 'message') for n, t in types):
        W.append('delete-test: no value beat at all — a film that still works without one is a feature tour')

    # --- narration: phases.json arithmetic + pace
    if phases:
        spans = phase_spans(phases)
        seen = set()
        for b in beats:
            ph = b['fields'].get('phase') or (phases['phases'][b['index']]['name'] if b['index'] < len(phases['phases']) else None)
            if ph not in spans:
                E.append('beat %02d: phase "%s" is not in phases.json' % (b['number'], ph)); continue
            seen.add(ph)
            s, e, d = spans[ph]
            b['actual'] = (round(s, 2), round(e, 2))
            if b['t0'] is not None:
                plan = b['t1'] - b['t0']
                drift = abs((e - s) - plan) / max(plan, 0.1)
                if drift > 0.10 and abs((e - s) - plan) > 0.5:
                    E.append('beat %02d: planned %.1f s, narration gives %.1f s (%.0f %% drift) — re-plan or re-write' % (b['number'], plan, e - s, drift * 100))
                elif drift > 0.05:
                    W.append('beat %02d: planned %.1f s vs %.1f s measured' % (b['number'], plan, e - s))
            nw = len(words(VO[b['index']]))
            raw_vo = (b['fields'].get('vo') or '').strip()       # a template's example line still followed by its <…> note
            noted = ('; the count includes the <…> note after the quoted line: delete the note'
                     if raw_vo[:1] in '"“' and PLACEHOLDER.search(raw_vo[max(raw_vo.rfind('"'), raw_vo.rfind('”')) + 1:]) else '')
            if nw and d > 0:
                r = nw / d
                if r > fail_hi:
                    E.append('beat %02d: %d words in %.1f s = %.1f w/s — too fast to follow (fail > %.1f)' % (b['number'], nw, d, r, fail_hi) + noted)
                elif not (warn_lo <= r <= warn_hi):
                    W.append('beat %02d: %.1f w/s (%d words / %.1f s; natural 1.8–3.0)' % (b['number'], r, nw, d) + noted)
                if nw > max_words:
                    W.append('beat %02d: %d spoken words — 1–2 sentences, 6–20 words per beat' % (b['number'], nw) + noted)
        for name in spans:
            if name not in seen:
                E.append('phase "%s" has no beat — every phase of the narration is planned' % name)
        tot = float(phases.get('total', 0))
        if target and tot and abs(tot - target) / target > 0.10:
            E.append('narration total %.1f s vs storyboard duration %.0f s (> 10 %%) — update the plan, the clock does not move' % (tot, target))

    # --- v5.3: `vo: @script` that found no line, then the story rules (only with a story context; see story_context)
    for i, why in sorted(vo_missing.items()):
        (E if build else W).append('beat %02d: vo: @script has no line to take — %s%s' % (beats[i]['number'], why, '' if build else ' (fails at --build)'))
    if story is not None:
        Es, Ws = story_checks(man, story, build=build, phases=phases, vo=VO)
        E.extend(Es); W.extend(Ws)
    return E, W, rows


# ------------------------------------------------------------------------------------------------ sheet (storyboard.html)
def _esc(s):
    return (str(s).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;').replace('"', '&quot;'))


def load_design(path):
    tok = dict(DEFAULT_TOKENS)
    if not path or not os.path.exists(path):
        return tok, {}
    with open(path, encoding='utf-8') as fh:
        fm, _, _ = frontmatter(fh.read())
    for k, v in (fm.get('colors') or {}).items():
        if isinstance(v, str):
            tok[k] = v
    for role, spec in (fm.get('type') or {}).items():
        if isinstance(spec, dict) and spec.get('family'):
            tok[role] = spec['family']
    return tok, fm


def _fit(q):
    """Fit-to-measure: ≤ 3 words → h1, 4–6 → h2, 7+ → h3."""
    n = len(words(q))
    return 'h1' if n <= 3 else 'h2' if n <= 6 else 'h3'


def _rel(path, sheet_dir):
    return os.path.relpath(path, sheet_dir).replace('\\', '/')


def sheet(man, out_path, project, design=None, truth_dir=None, timeline=None, broll='broll', mobile=False, story=False):
    """Write the script-free, asset-free review sheet. Recreated beats are drawn as HTML sketches from their
    quoted on-screen strings; recorded beats show broll/<clip>/median.jpg (relative) with the establish→push
    frame when the beat gives push: [x, y, w, h] in source px; truth frames (out/storyboard/NN.jpg) win.
    story=True (a v5.3 project): a recorded beat's problem: and result: lines are printed under its frame."""
    tok, dfm = load_design(design)
    g, beats = man['globals'], man['beats']
    sheet_dir = os.path.dirname(os.path.abspath(out_path)); os.makedirs(sheet_dir, exist_ok=True)
    total = max([b['t1'] or 0 for b in beats] + [0])
    actual = max([b.get('actual', (0, 0))[1] for b in beats] + [0])
    ver = g.get('version', 1)
    head = ['<header><h1>%s <span class="v">v%s%s</span></h1>' % (_esc(g.get('title', 'Storyboard')), _esc(ver), ' · truth pass' if truth_dir else ''),
            '<p class="dek">%s</p>' % _esc(g.get('message', '')),
            '<p class="tag">%s · %s · %d beats%s · %s</p>' % (_esc(g.get('format', '1920x1080')), '%.1f s planned' % total,
                                                              len(beats), (' · %.1f s actual' % actual) if actual else '',
                                                              _esc(g.get('arc', '')))]
    for title, items in (('Changes', [n for c in man['sections']['changes'] for n in ['<b>%s</b>' % _esc(c['from'])] + [_esc(x) for x in c['notes']]]),
                         ('Still open', [_esc(x) for x in man['sections']['still_open']]),
                         ('Locked', [_esc(x) for x in man['sections']['locked']])):
        if items:
            head.append('<div class="notes"><h3>%s</h3><ul>%s</ul></div>' % (title, ''.join('<li>%s</li>' % x for x in items)))
    head.append('</header>')
    cells, act = [], None
    for b in beats:
        f, n = b['fields'], b['number']
        if f.get('act') and f['act'] != act:
            act = f['act']; cells.append('<div class="act">%s</div>' % _esc(act))
        badge = {'recorded': 'REAL', 'recreated': 'RECREATED', 'placeholder': 'PLACEHOLDER'}.get(b['real'], '?')
        img = None
        if truth_dir and os.path.exists(os.path.join(truth_dir, '%02d.jpg' % n)):
            img = os.path.join(truth_dir, '%02d.jpg' % n)
        elif f.get('sketch') and os.path.exists(os.path.join(project, f['sketch'])):
            img = os.path.join(project, f['sketch'])
        elif b['real'] == 'recorded' and f.get('clip') and os.path.exists(os.path.join(project, broll, f['clip'], 'median.jpg')):
            img = os.path.join(project, broll, f['clip'], 'median.jpg')
        inner = ''
        if img:
            inner = '<img src="%s" alt="">' % _esc(_rel(img, sheet_dir))
        elif b['real'] == 'recorded':
            inner = '<div class="plate"><span>REAL · clip %s</span></div>' % _esc(f.get('clip', '?'))
        elif b['real'] == 'placeholder':
            inner = '<div class="plate ph"><span>— placeholder —</span><small>%s</small></div>' % _esc(f.get('screen', '')[:90])
        else:
            qs = b['quotes'] or ['— figure —']
            inner = '<div class="sk">' + ''.join('<%s>%s</%s>' % (_fit(q) if i == 0 else 'p', _esc(q), _fit(q) if i == 0 else 'p')
                                                   for i, q in enumerate(qs[:4])) + '</div>'
        if f.get('push') and b['real'] == 'recorded':
            m = re.findall(r'\d+(?:\.\d+)?', f['push'])
            if len(m) >= 4:
                x, y, w, h = (float(v) for v in m[:4])
                # full original screen (outer box) → push target (dashed): the "full screen, then zoom" rule, in source px
                inner += ('<svg class="push" viewBox="0 0 1920 1080" preserveAspectRatio="none"><rect x="8" y="8" width="1904" height="1064"/>'
                          '<rect class="tgt" x="%.0f" y="%.0f" width="%.0f" height="%.0f"/></svg>' % (x, y, w, h))
        span = b.get('actual') or (b['t0'], b['t1'])
        # bold lead: what moves first — the first VERB clause of motion:, or the first camera segment
        mo = f.get('motion') or ''
        vm = re.search(r'^(.*?\b(?:%s)\b[^,;]*)' % '|'.join(VERBS), mo, re.I)
        first = (vm.group(1) if vm else (f.get('camera') or mo).split('→')[0]).strip()[:80]
        frames = ''.join('<p class="se %s"><b>%s</b> %s</p>' % (k, k.upper(), _esc(f[k])) for k in ('start', 'end') if f.get(k))
        if story and b['real'] == 'recorded':       # v5.3: what the product beat solves and what it leaves true, under the frame
            frames += ''.join('<p class="se %s"><b>%s</b> %s</p>' % (k, k.upper(), _esc(f[k])) for k in ('problem', 'result') if f.get(k))
        cells.append(
            '<figure class="cell" id="frame-%02d"><div class="frame" tabindex="0">%s<span class="badge %s">%s</span><i class="keepout"></i></div>'
            '<figcaption><div class="lab"><span>%02d · %s</span><span>%s · %s–%s</span></div>'
            '<p class="note"><b>%s</b> %s</p>%s<div class="chips"><span class="chip">seam: %s</span>%s</div></figcaption></figure>'
            % (n, inner, b['real'] or 'unknown', badge, n, _esc(b['title'].upper()), _esc(f.get('phase', 'beat')), span[0], span[1],
               _esc(first), _esc(f.get('why', '')), frames, _esc(f.get('seam', '—')),
               ('<span class="chip">%s</span>' % _esc(f['caption'])) if f.get('caption') else ''))
    seams = ''.join('<span>%02d</span><em>%s</em>' % (b['number'], _esc(re.split(r'[,(;—]', b['fields'].get('seam') or '→')[0].strip()[:26])) for b in beats)
    swatches = ''.join('<span class="sw" style="background:%s"><small>%s</small></span>' % (_esc(tok[k]), k) for k in ('ground', 'ink', 'accent', 'muted') if k in tok)
    bans = [x for x in man['sections']['direction'] if re.match(r'(no|never|ban|negative)\b', x, re.I)]
    cells.append('<figure class="cell wide" id="seam-map"><div class="strip">%s</div><figcaption><div class="lab"><span>SEAM MAP</span><span>one direction rule for the whole film</span></div></figcaption></figure>' % seams)
    cells.append('<figure class="cell" id="tokens"><div class="tokens">%s<p class="type">display · %s<br>sans · %s<br>mono · %s</p>%s</div>'
                 '<figcaption><div class="lab"><span>TOKENS</span><span>%s</span></div></figcaption></figure>'
                 % (swatches, _esc(tok.get('display', '')), _esc(tok.get('sans', '')), _esc(tok.get('mono', '')),
                    ('<ul class="bans">%s</ul>' % ''.join('<li>%s</li>' % _esc(x[:80]) for x in bans[:8])) if bans else '',
                    _esc(os.path.basename(design) if design else 'default tokens')))
    css = '''
:root{--ground:%(ground)s;--ink:%(ink)s;--accent:%(accent)s;--muted:%(muted)s;--display:%(display)s;--sans:%(sans)s;--mono:%(mono)s}
html,body{margin:0;background:#f4f1ea;color:#1b1b1b;font:15px/1.45 var(--sans)}
header{padding:28px 36px 12px}header h1{font:400 32px/1.1 var(--display);margin:0}header .v{font:600 13px var(--mono);color:var(--accent);margin-left:10px;vertical-align:middle}
.dek{font-size:17px;margin:8px 0 2px}.tag{font:12px var(--mono);color:#666;margin:0 0 10px}
.notes{display:inline-block;vertical-align:top;margin:6px 24px 6px 0;max-width:420px}.notes h3{font:600 12px var(--mono);margin:0 0 4px;letter-spacing:.08em}.notes ul{margin:0;padding-left:18px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:22px 20px;padding:12px 36px 40px}
.act{grid-column:1/-1;font:600 12px var(--mono);letter-spacing:.14em;color:#555;border-top:2px solid #1b1b1b;padding-top:8px;margin-top:8px}
.cell{margin:0;container-type:inline-size}.cell.wide{grid-column:1/-1}
.frame{position:relative;aspect-ratio:16/9;background:var(--ground);color:var(--ink);overflow:hidden;border:2px solid #1b1b1b}
.frame img{position:absolute;inset:0;width:100%%;height:100%%;object-fit:cover;display:block}
.sk{position:absolute;left:7cqw;top:12cqw;right:7cqw;bottom:17%%;display:flex;flex-direction:column;justify-content:center;gap:1.4cqw}
.sk h1{font:400 5cqw/1.1 var(--display);margin:0;letter-spacing:-.02em;max-width:78%%}.sk h2{font:400 3.5cqw/1.15 var(--display);margin:0;max-width:78%%}.sk h3{font:400 2.6cqw/1.25 var(--sans);margin:0;max-width:78%%}
.sk p{font:1.6cqw/1.3 var(--sans);margin:0;color:var(--muted);letter-spacing:.08em;text-transform:uppercase}
.sk p:nth-child(2){color:var(--ink);font-size:2cqw;text-transform:none;letter-spacing:0}
.plate{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;background:#d9d9d2;color:#333;font:600 2.2cqw var(--mono)}
.plate.ph{background:repeating-linear-gradient(45deg,#e8e4da 0 12px,#d9d4c8 12px 24px)}.plate small{font:1.6cqw var(--sans);margin-top:1cqw;padding:0 6cqw;text-align:center}
.push{position:absolute;inset:0;width:100%%;height:100%%;fill:none;stroke:var(--accent);stroke-width:10}.push .tgt{stroke-dasharray:28 18}
.badge{position:absolute;top:2.2cqw;right:2.2cqw;font:600 1.5cqw/1 var(--mono);letter-spacing:.1em;padding:.8cqw 1.2cqw;border:1px solid}
.badge.recorded{background:#1b1b1b;color:#fff}.badge.recreated{background:var(--accent);color:#fff;border-color:var(--accent)}.badge.placeholder{background:#fff;color:#1b1b1b}
.keepout{position:absolute;left:0;right:0;top:83%%;border-top:1px dashed rgba(255,255,255,.35)}
figcaption{padding:8px 2px 0}.lab{display:flex;justify-content:space-between;font:600 12px var(--mono);letter-spacing:.06em}
.note{margin:6px 0 4px;font-size:13.5px}.chips .chip{display:inline-block;font:11px var(--mono);border:1px solid #999;padding:2px 7px;margin:2px 4px 0 0;border-radius:2px}
.strip{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:14px;border:2px solid #1b1b1b;background:#fff;font:12px var(--mono)}.strip span{font-weight:700}.strip em{font-style:normal;color:#555}.strip em:after{content:" →"}
.tokens{aspect-ratio:16/9;border:2px solid #1b1b1b;background:#fff;padding:4cqw 5cqw;box-sizing:border-box;font:2.4cqw/1.4 var(--mono)}
.sw{display:inline-block;width:16cqw;height:10cqw;margin:0 1.6cqw 1.6cqw 0;border:1px solid #999;vertical-align:top;position:relative}.sw small{position:absolute;left:.8cqw;bottom:.6cqw;font-size:1.8cqw;color:#fff;mix-blend-mode:difference}
.type{margin:1cqw 0}.bans{margin:1cqw 0 0;padding-left:3cqw;font-size:2cqw;color:#555}
.se{margin:4px 0;font-size:12.5px;color:#333}.se b{font:600 10px var(--mono);letter-spacing:.1em;margin-right:6px;color:#555}.se.end b{color:var(--accent)}
''' % tok
    if mobile:
        # phone review: one column, type that reads on a 390 px screen, and a tap on a frame zooms it edge to edge (CSS only:
        # the frame takes focus; a tap elsewhere or Escape drops it) — no scripts, still offline
        css += '''
@media (max-width:480px){
  header{padding:18px 16px 8px}header h1{font-size:24px}.grid{grid-template-columns:1fr;gap:18px;padding:10px 14px 30px}
  .notes{display:block;max-width:none;margin:6px 0}.note{font-size:15px}.se{font-size:14px}.lab{font-size:12px}
  .frame{cursor:zoom-in}.frame:focus{position:fixed;left:0;right:0;top:50%;transform:translateY(-50%);z-index:9;aspect-ratio:16/9;border-width:0;outline:0;cursor:zoom-out;box-shadow:0 0 0 100vmax rgba(0,0,0,.82)}
  .frame:focus .badge{font-size:11px;padding:4px 7px}
}'''
    html = ('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>%s — storyboard v%s</title><style>%s</style></head>'
            '<body>%s<main class="grid">%s</main><footer style="padding:0 36px 30px;font:12px var(--mono);color:#777">'
            'generated by tools/storyboard.py from STORYBOARD.md%s — never hand-edit the sheet; it is not a source of timing truth.</footer></body></html>'
            % (_esc(g.get('title', 'Storyboard')), _esc(ver), css, ''.join(head), ''.join(cells),
               ' + vo/<name>_phases.json' if actual else ''))
    with open(out_path, 'w', encoding='utf-8') as fh:
        fh.write(html)
    return out_path


def truth_frames(man, film, out_dir, width=480):
    """Pull one frame per beat midpoint from the finished film (ffmpeg -ss) into out_dir/NN.jpg."""
    os.makedirs(out_dir, exist_ok=True)
    for b in man['beats']:
        s, e = b.get('actual') or (b['t0'], b['t1'])
        if s is None or e is None:
            continue
        mid = (s + e) / 2.0
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', '%.3f' % mid, '-i', film, '-frames:v', '1',
                        '-vf', 'scale=%d:-2' % width, os.path.join(out_dir, '%02d.jpg' % b['number'])], check=False)
    return out_dir


# ------------------------------------------------------------------------------------------------ CLI
def _project_paths(sb_path, args):
    proj = os.path.dirname(os.path.abspath(sb_path))
    film = load_json(os.path.join(proj, 'film.json')) or {}
    name = film.get('name', 'film')
    return proj, name, film


def _opt(args, flag, default=None):
    if flag in args:
        i = args.index(flag)
        return args[i + 1] if i + 1 < len(args) else default
    return default


def main(argv):
    if '--selftest' in argv:
        return selftest()
    if not argv or argv[0] not in ('parse', 'check', 'sheet', 'set'):
        print(__doc__); return 2
    cmd, args = argv[0], argv[1:]
    sb = next((a for a in args if not a.startswith('--') and a.lower().endswith('.md')), 'STORYBOARD.md')
    if not os.path.exists(sb):
        print('missing ' + sb); return 2
    text = open(sb, encoding='utf-8').read()
    man = parse(text)
    proj, name, film = _project_paths(sb, args)
    if cmd == 'parse':
        if '--json' in args:
            print(json.dumps(man, indent=1, ensure_ascii=False))
        else:
            print('%s v%s — %d beats, %d warnings' % (man['globals'].get('title', sb), man['globals'].get('version', 1), len(man['beats']), len(man['warnings'])))
            for b in man['beats']:
                print('  %02d %-28s %6s–%-6s %-11s %s' % (b['number'], b['title'][:28], b['t0'], b['t1'], b['real'], (b['fields'].get('why') or '')[:60]))
            for w in man['warnings']:
                print('  warn: ' + w)
        return 0
    if cmd == 'set':
        pos = [a for a in args if not a.startswith('--')]
        n, key, value = int(pos[1]), pos[2], ' '.join(pos[3:])
        open(sb, 'w', encoding='utf-8').write(set_field(text, n, key, value))
        print('beat %02d: %s = %s' % (n, key, value)); return 0
    phases = load_json(_opt(args, '--phases', os.path.join(proj, 'vo', name + '_phases.json')))
    if cmd == 'check':
        clips = load_json(_opt(args, '--clips', os.path.join(proj, 'clips.json')))
        qa = load_json(_opt(args, '--qa', os.path.join(proj, 'qa.json'))) or {}
        brief = {}
        bp = _opt(args, '--brief', os.path.join(proj, 'BRIEF.md'))
        if os.path.exists(bp):
            brief = frontmatter(open(bp, encoding='utf-8').read())[0]
        authored = ''
        for f in qa.get('authored', ['scenes/film.html', 'scenes/shots.js']):
            p = os.path.join(proj, f)
            if os.path.exists(p):
                authored += strip_code_comments(open(p, encoding='utf-8').read())
        approvals = None
        ap_path = os.path.join(proj, 'out', 'review', 'approvals.json')
        if '--require-approvals' in args:
            i = args.index('--require-approvals')
            if i + 1 < len(args) and not args[i + 1].startswith('--') and args[i + 1].lower().endswith('.json'):
                ap_path = args[i + 1]
            approvals = load_approvals(ap_path)
        elif '--no-require-approvals' not in args and os.path.exists(ap_path):
            approvals = load_approvals(ap_path)            # default on once the review pack has written approvals
        tl_path = _opt(args, '--timeline', os.path.join(proj, 'out', 'timeline.json'))
        holds = load_holds(tl_path) if os.path.exists(tl_path) else None
        pair_beats = None
        if approvals is not None:
            try:
                import review_pack as RP                      # the beats that own an END frame (a shared segment gives it to its last beat)
                pr = RP.read_pairs(proj, man['beats'])
                if pr is not None:
                    pair_beats = {n for n, v in pr.items() if n != 'unmapped' and v.get('end')}
            except Exception:
                pair_beats = None
        story = story_context(proj, man, film=film, name=name, brief_path=bp, script_path=_opt(args, '--script'),
                              proofmap_path=_opt(args, '--proofmap'))
        E, W, rows = check(man, phases=phases, clips=clips, qa=qa, brief=brief, authored_text=authored,
                           autonomous='--autonomous' in args, build='--build' in args, approvals=approvals, holds=holds, pair_beats=pair_beats,
                           story=story)
        if approvals is not None and '--build' in args:
            print('approvals  %s (%d beats, %d END approved)' % (ap_path, len(approvals), sum(1 for a in approvals.values() if a.get('end'))))
        print('STORYBOARD  %s v%s  (%d beats%s)' % (sb, man['globals'].get('version', 1), len(man['beats']), ', narration measured' if phases else ', no phases.json yet'))
        print('This film tells %s that %s' % (man['globals'].get('audience', '[audience]'), man['globals'].get('message', '[message]')))
        for r in rows:
            print('  %02d  %-26s %-12s %-11s %s' % (r[0], r[1][:26], r[2], r[3], r[4][:58]))
        if story['on']:
            print('  story rules: on (%s)%s%s%s' % (
                story['why'],
                ('; cap %g s with a %.1f s tail' % (story['cap'], story['tail'])) if story['cap']
                else '; max_length_s cannot be read' if story['cap_error'] else '; no max_length_s',
                '; narration compared with vo_script.py' if story['script'] is not None else '; no vo_script.py to compare yet',
                ('; PROOFMAP.md read (%d rows)' % len(story['proofmap'])) if story['proofmap'] is not None else ''))
        else:
            print('  story rules: not configured - skipped (BRIEF.md carries no v5.3 key and film.json names no genre%s)'
                  % ('; the length cap is checked' if story['cap'] else '; max_length_s cannot be read' if story['cap_error'] else ''))
        for w in W:
            print('  WARN  ' + w)
        for e in E:
            print('  FAIL  ' + e)
        print('\n%s  (%d errors, %d warnings)' % ('STORYBOARD OK' if not E else 'STORYBOARD FAILED', len(E), len(W)))
        return 1 if E else 0
    if cmd == 'sheet':
        out = _opt(args, '--out', os.path.join(proj, 'out', 'storyboard.html'))
        design = _opt(args, '--design', os.path.join(proj, 'design.md'))
        truth_dir = None
        if phases:
            check(man, phases=phases, autonomous=True)              # fills beat['actual'] from the clock
        if '--truth' in args:
            filmp = _opt(args, '--film', os.path.join(proj, film.get('output', 'out/%s.mp4' % name)))
            if not os.path.exists(filmp):
                print('missing film ' + filmp); return 2
            truth_dir = truth_frames(man, filmp, os.path.join(os.path.dirname(os.path.abspath(out)), 'storyboard'))
        p = sheet(man, out, proj, design=design if os.path.exists(design) else None, truth_dir=truth_dir, mobile='--mobile' in args,
                  story=story_context(proj, None, film=film, name=name, brief_path=_opt(args, '--brief', os.path.join(proj, 'BRIEF.md')),
                                      read_script=False)['on'])
        print('wrote ' + p + '  (open it from file://; no scripts, no external assets)')
        return 0


# ------------------------------------------------------------------------------------------------ selftest
# A 5.2.6 storyboard, frozen. It even carries free-form bullets that v5.3 gives a meaning to (setup:, problem:, result:,
# surface:) and a quoted "Welcome to" line: without a v5.3 brief or a genre none of that may change a finding. The
# fingerprint was taken from the 5.2.6 tool on this exact text.
_LEGACY_SB = '''---
title: The late regions
version: 1
name: film
format: 1920x1080
duration: 30s
message: "A question that took a day now takes a minute, on data the team already trusts."
audience: operations leads
arc: Demo Loop
---

## Video direction
- no slideshow

## Locked
- beat order

## Beat 01 — The old way (0.0–7.0, ~7.0 s)
- phase: hook
- real: recreated
- voice: narrator
- vo: "Welcome to a Monday where the same question takes a day to answer."
- screen: a card: "Every Monday" and "On it. I will have it by tomorrow."
- start: the dark ground with the kicker "Every Monday"
- end: the card with both lines, still
- motion: the reply RISES 12 px 0.5 s sine-out on wt(hook, "day")
- hold: 0.6
- camera: static
- seam: cut → 02, leftward
- constraint: no product pixels yet
- why: a question that costs a day, before any product word
- type: value
- setup: the analyst's desk at night
- problem: none on this card

## Beat 02 — The notebook (7.0–15.0, ~8.0 s)
- phase: nb
- real: recorded
- clip: nb
- voice: analyst
- vo: "My notebook counts the late deliveries by region. Three regions are over target."
- screen: the notebook page; the output row "regions over target: 3"
- start: the notebook window, whole
- end: the output row in the upper third
- camera: establish 0.9 s → push ×1.5 1.2 s → hold
- push: [480, 760, 1400, 140]
- seam: cut → 03 on "Which"
- constraint: no repainted code
- why: the day of work the question used to cost
- type: evidence
- result: the figure is on screen

## Beat 03 — The question and the answer (15.0–24.0, ~9.0 s)
- phase: ask
- real: recorded
- clip: q
- voice: lead
- vo: "Which regions missed their on-time delivery target last week?"
- verbatim: yes
- screen: the chat screen; the typed question; the answer card
- start: the chat screen, composer empty
- end: the answer card on the whole screen
- hero_prop: "Which regions missed their on-time delivery target last week?"
- seam: cut → 04
- callback: 01
- constraint: no paraphrase
- why: the same question, now asked in a minute
- type: proof
- surface: the chat

## Beat 04 — Close (24.0–30.0, ~6.0 s)
- phase: close
- real: recreated
- voice: narrator
- vo: "One answer the whole team can trust."
- screen: closing card "One answer the whole team can trust."
- start: the dark ground
- end: the full card, still
- breather: yes
- motion: the title RISES 16 px 0.5 s sine-out; then HOLDS
- hold: 0.55
- camera: static
- seam: end
- constraint: no glow
- why: the team already trusts the answer
- type: close
'''
_LEGACY_SB_FINGERPRINT = '75600a1bf61329be'
_LEGACY_SB_PHASES = {'total': 30.3, 'phases': [{'name': 'hook', 'start': 0.1, 'dur': 6.6}, {'name': 'nb', 'start': 7.45, 'dur': 7.6},
                                                {'name': 'ask', 'start': 15.45, 'dur': 8.6}, {'name': 'close', 'start': 24.45, 'dur': 5.5}]}

# A v5.3 storyboard (fictional) that follows every story rule. The rule fixtures change one line of it at a time.
_STORY_SB = '''---
title: The late regions
version: 1
name: film
format: 1920x1080
duration: 57s
message: "The operations lead knows which regions missed their delivery target before the Monday review starts."
audience: operations leads
arc: Proof: the Monday problem, the notebook, the question, the answer, Monday morning, lock-up
---

## Locked
- beat order

## Beat 01 — The Monday problem (0.0–8.0, ~8.0 s)
- phase: hook
- real: recreated
- picture: card
- voice: narrator
- vo: "Every Monday the operations lead waits a day to learn which regions missed their delivery target."
- screen: a card: "Monday, 08:00" then "the answer arrives on Tuesday"
- start: the dark ground with "Monday, 08:00"
- end: both lines on the card, still
- motion: the second line RISES 12 px 0.5 s sine-out on wt(hook, "day")
- hold: 0.6
- camera: static
- seam: cut → 02
- constraint: no product pixels yet
- why: the delivery target question and the day it costs
- type: value
- setup: late-regions

## Beat 02 — The notebook (8.0–22.0, ~14.0 s)
- phase: nb
- real: recorded
- clip: nb
- picture: product
- surface: Acme Console notebook
- voice: analyst
- vo: "My notebook already counts the late deliveries by region."
- screen: the whole notebook page; the output row "regions over target: 3"
- start: the notebook page, whole
- end: the output row marked
- camera: locked; a marker on the output row on wt(nb, "region")
- seam: cut → 03
- constraint: no repainted code
- why: the delivery figure exists already; the film shows where
- type: evidence
- problem: the figure exists, but only the analyst can reach it
- capability: the notebook's output is governed data the console reads
- proof: the notebook's output row "regions over target: 3" on the recorded page
- result: the figure the answer repeats is on screen, with its source

## Beat 03 — The question (22.0–30.0, ~8.0 s)
- phase: ask
- real: recorded
- clip: q
- surface: Acme Console chat
- voice: lead
- vo: "Which regions missed their on-time delivery target last week?"
- verbatim: yes
- screen: the whole chat screen; the question typed word for word
- start: the chat screen, composer empty
- end: the question complete in the composer
- camera: locked; the whole recorded screen
- seam: hand-off → 04
- constraint: no paraphrase
- why: the delivery target question, asked where the work is
- type: evidence
- problem: the lead cannot ask her own question without an analyst
- capability: a question in her own words, answered from governed data
- proof: the typed question and, in beat 04, the answer card
- result: the question is sent in the lead's own words

## Beat 04 — The answer (30.0–44.0, ~14.0 s)
- phase: answer
- real: recorded
- clip: send
- continues: 03
- voice: assistant
- vo: "Three regions missed the target last week: north, coast and valley."
- screen: the answer card with its figure "3" and the three region names
- start: the chat screen as the question is sent
- end: the answer card whole, its figure marked
- camera: locked; a marker on the figure on wt(answer, "Three")
- seam: cut → 05
- constraint: the marker sits on the product's own text
- why: the delivery target answer, on the recorded screen
- type: proof
- payoff: late-regions

## Beat 05 — Monday morning (44.0–52.0, ~8.0 s)
- phase: close
- real: recreated
- picture: card
- voice: narrator
- vo: "On Monday morning the operations lead knows which regions missed their delivery target, before the review starts."
- screen: a card: "Monday, 08:01" and "three regions, named"
- start: the dark ground with "Monday, 08:01"
- end: both lines on the card, still
- motion: the second line RISES 12 px 0.5 s sine-out on wt(close, "knows")
- hold: 0.6
- camera: static
- seam: cut → 06
- constraint: no new figure
- why: the outcome: the delivery target answer before the review starts
- type: close

## Beat 06 — Lock-up (52.0–57.0, ~5.0 s)
- phase: lockup
- real: recreated
- picture: card
- voice: narrator
- vo: "Acme Console."
- screen: lock-up "Acme Console"
- start: the dark ground
- end: the name, still
- breather: yes
- motion: the name RISES 12 px 0.5 s sine-out; then HOLDS
- hold: 0.6
- camera: static
- seam: end
- constraint: no glow
- why: the product named once, where the delivery target answer came from
- type: lockup
'''
_STORY_BRIEF = '''---
name: film
message: "The operations lead knows which regions missed their delivery target before the Monday review starts."
genre: proof
release: customer
max_length_s: 70
outcome: "The operations lead knows which regions missed their delivery target before the Monday review starts."
product_camera: locked
placeholders: no
---

## Surfaces
- Acme Console chat — where the operations lead asks — interactive
- Acme Console notebook — where the analyst builds — show only

## Must show
- the answer card with its figure
- the notebook's output row
'''


def _sb_fingerprint(text, phases):
    """What a 5.2.6 project gets from parse and check for this storyboard, over the flag combinations, as one hash."""
    import hashlib
    clips = [{'name': 'nb'}, {'name': 'q'}]
    obj = {'parse': json.loads(json.dumps(parse(text), ensure_ascii=False, default=str))}
    for build in (False, True):
        for auto in (False, True):
            for ph in (None, phases):
                E, W, rows = check(parse(text), phases=ph, clips=clips, qa={}, brief={'placeholders': 'no'}, autonomous=auto, build=build)
                obj['%s|%s|%s' % (build, auto, bool(ph))] = [E, W, [list(r) for r in rows]]
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def _selftest_story(t):
    """The v5.3 story rules: every rule on a fixture that must trigger it and on one that must not."""
    import tempfile, shutil
    script = {'hook': 'Every Monday the operations lead waits a day to learn which regions missed their delivery target.',
              'nb': 'My notebook already counts the late deliveries by region.',
              'ask': 'Which regions missed their on-time delivery target last week?',
              'answer': 'Three regions missed the target last week: north, coast and valley.',
              'close': 'On Monday morning the operations lead knows which regions missed their delivery target, before the review starts.',
              'lockup': 'Acme Console.'}
    base = {'on': True, 'why': 'selftest', 'notes': [], 'genre': 'proof', 'tail': 3.6, 'camera': 'locked', 'cap': 70.0, 'cap_from': 'film.json',
            'outcome': 'The operations lead knows which regions missed their delivery target before the Monday review starts.',
            'surfaces': [{'name': 'Acme Console chat', 'show_only': False}, {'name': 'Acme Console notebook', 'show_only': True}],
            'must_show': ['the answer card with its figure', "the notebook's output row"],
            'script': script, 'script_order': list(script), 'script_note': '', 'proofmap': None}
    clips = [{'name': 'nb'}, {'name': 'q'}, {'name': 'send'}]

    def run(text=_STORY_SB, build=True, phases=None, **over):
        st = dict(base, **over)
        return check(parse(text), phases=phases, clips=clips, qa={}, brief={'placeholders': 'no'}, build=build, story=st)[:2]

    def has(rows, needle):
        return any(needle in r for r in rows)

    # ---- backward compatibility first
    t(_sb_fingerprint(_LEGACY_SB, _LEGACY_SB_PHASES) == _LEGACY_SB_FINGERPRINT,
      '5.2.6 storyboard: parse and check equal the 5.2.6 tool over eight flag combinations (fingerprint %s)' % _sb_fingerprint(_LEGACY_SB, _LEGACY_SB_PHASES))
    plain = check(parse(_LEGACY_SB), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True)[:2]
    idle = dict(base, on=False, cap=None, surfaces=None, must_show=[], outcome='', script=None, script_order=[], camera='')
    off = check(parse(_LEGACY_SB), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True, story=idle)[:2]
    t(plain == off and not has(plain[0] + plain[1], 'setup') and not has(plain[0], 'Welcome'),
      'story rules off: free-form setup:/problem:/result:/surface: bullets and a quoted "Welcome to" line change nothing')
    bare = _LEGACY_SB.replace('- vo: "Welcome to a Monday where the same question takes a day to answer."', '- vo: Welcome to a Monday where the same question takes a day to answer.')
    t(check(parse(bare), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True, story=idle)[0]
      == ['beat 01: "Welcome to / Introducing" openings restart — open on tension, a question or a contrast'],
      'story rules off: an unquoted "Welcome to" line fails with the sentence 5.2.6 printed')
    cam = check(parse(_LEGACY_SB), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True, story=dict(idle, camera='locked'))[:2]
    t(cam[0] == plain[0] and len(cam[1]) == len(plain[1]) and [a for a, b in zip(plain[1], cam[1]) if a != b] == ['beat 03: recorded beat has no camera: line (establish → push → hold)'],
      'film.json product_camera: locked on an otherwise 5.2.6 project changes one hint\'s wording and no verdict')
    on = check(parse(_LEGACY_SB), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True, story=base)[0]
    t(has(on, 'beat 02: a product beat needs "problem:" and "result:" (missing: problem') and has(on, 'surface "the chat" is not in BRIEF.md')
      and has(on, 'setup "the analysts desk at night" is never paid off') and has(on, 'beat 01: "Welcome to / Introducing"'),
      'the same storyboard on a v5.3 project fails on each of them (%d errors against %d)' % (len(on), len(plain[0])))

    # ---- a film that follows the rules passes without a story finding
    E, W = run()
    for x in E + W:
        print('      unexpected: ' + x)
    t(not E and not W, 'v5.3 storyboard that follows the rules: 0 errors, 0 warnings at --build')
    Ep, Wp = run(build=False)
    t(not Ep and not Wp, 'the same storyboard as a plan: 0 errors, 0 warnings')

    # ---- problem and result on every recorded product beat
    noprob = _STORY_SB.replace('- problem: the figure exists, but only the analyst can reach it\n', '')
    Eb, Wb = run(noprob)
    Ea, Wa = run(noprob, build=False)
    t(has(Eb, 'beat 02: a product beat needs "problem:" and "result:" (missing: problem)') and not Ea
      and has(Wa, 'beat 02: a product beat needs') and has(Wa, '(fails at --build)'),
      'product beat without problem: fails at --build, warns (and says so) before it')
    nores = _STORY_SB.replace('- result: the question is sent in the lead\'s own words\n', '')
    t(has(run(nores)[0], 'beat 03: a product beat needs "problem:" and "result:" (missing: result)'), 'product beat without result: fails at --build')
    nocap = _STORY_SB.replace('- capability: the notebook\'s output is governed data the console reads\n', '')
    Ec, Wc = run(nocap)
    t(not Ec and has(Wc, 'beat 02: no "capability:" line'), 'product beat without capability: warns, does not fail')
    ph_ = _STORY_SB.replace('- problem: the figure exists, but only the analyst can reach it', '- problem: <what the viewer cannot do before this beat>')
    t(not run(ph_, build=False)[1] and has(run(ph_)[0], 'beat 02: a product beat needs'), 'a template placeholder passes as a plan and fails at --build')
    tbd = _STORY_SB.replace('- problem: the figure exists, but only the analyst can reach it', '- problem: TBD')
    t(has(run(tbd)[0], 'beat 02: a product beat needs "problem:" and "result:" (missing: problem)') and has(run(tbd, build=False)[1], '(missing: problem)'),
      'a problem: that says "TBD", "n/a" or "none" is not an answer: it warns as a plan and fails at --build')
    dot = _STORY_SB.replace('- problem: the figure exists, but only the analyst can reach it', '- problem: .').replace(
        "- result: the question is sent in the lead's own words", '- result: yes')
    Edot = run(dot)[0]
    other = _STORY_SB.replace('- problem: the figure exists, but only the analyst can reach it', '- problem: 数字はあるが、分析担当者しか見られない')
    t(has(Edot, 'beat 02: a product beat needs "problem:" and "result:" (missing: problem)') and has(Edot, 'beat 03: a product beat needs "problem:" and "result:" (missing: result)')
      and not run(other)[0], 'a problem: that is only a full stop, or a result: that only says "yes", is not an answer; a sentence in another script is')
    broll = _STORY_SB.replace('- picture: product\n- surface: Acme Console notebook\n', '- picture: real\n')
    for k in ('problem', 'capability', 'proof', 'result'):
        broll = re.sub(r'(?m)^- %s: .*notebook.*\n|^- %s: the figure .*\n' % (k, k), '', broll)
    Er, Wr = run(broll, must_show=[])
    t(not has(Er + Wr, 'beat 02'), 'a recorded beat tagged picture: real is camera footage: it needs none of the product fields')
    t(not has(E + W, 'beat 04') and has(run(_STORY_SB.replace('- continues: 03', '- continues: 05'))[0], 'beat 04: continues: 05 must name an earlier recorded product beat'),
      'continues: NN inherits the problem and the result of an earlier product beat; a later or a card beat is refused')
    t(has(run(_STORY_SB.replace('- picture: product', '- picture: screencast'))[1], 'picture: "screencast" is not one of real|3d|product|card'),
      'picture: an unknown value warns')

    # ---- surfaces
    Es = run(_STORY_SB.replace('- surface: Acme Console chat', '- surface: Acme Console flow editor'))
    t(has(Es[0], 'beat 03: surface "Acme Console flow editor" is not in BRIEF.md ## Surfaces') and
      has(run(_STORY_SB.replace('- surface: Acme Console chat', '- surface: Acme Console flow editor'), build=False)[1], 'is not in BRIEF.md ## Surfaces'),
      'surface not in the brief: fails at --build, warns before it')
    Ei = run(_STORY_SB.replace('- surface: Acme Console chat', '- surface: acme console NOTEBOOK'))[0]
    t(has(Ei, 'beat 03: types or clicks on "acme console NOTEBOOK", which BRIEF.md lists as show only') and not has(E, 'show only'),
      'a typed question on a show-only surface fails; the notebook shown without interaction passes; names match without case')
    t(has(run(_STORY_SB.replace('- clip: nb\n', '- clip: nb\n- interactive: yes\n'))[0], 'beat 02: types or clicks on "Acme Console notebook"'),
      'interactive: yes marks a click: the same notebook beat then fails on its show-only surface')
    t(not has(E + W, 'beat 04') and has(run(_STORY_SB.replace('- continues: 03', '- continues: 03\n- surface: Acme Console admin'))[0], 'beat 04: surface "Acme Console admin"'),
      'a continuing beat inherits the surface of its head beat, and its own surface is still checked')
    En = run(surfaces=None)[0]
    t(has(En, 'beats 02, 03, 04 name a surface but BRIEF.md has no "## Surfaces" list'), 'a surface with no list in the brief to check it against fails at --build')
    Wm = run(_STORY_SB.replace('- surface: Acme Console notebook\n', ''))
    t(not Wm[0] and has(Wm[1], 'beat 02: no "surface:" line'), 'a product beat without a surface line warns')

    # ---- setup and payoff
    Eu = run(_STORY_SB.replace('- payoff: late-regions\n', ''))
    t(has(Eu[0], 'beat 01: setup "late regions" is never paid off') and has(run(_STORY_SB.replace('- payoff: late-regions\n', ''), build=False)[1], 'is never paid off'),
      'setup without a later payoff: fails at --build, warns before it')
    swap = _STORY_SB.replace('- setup: late-regions', '- payoff: late-regions').replace('- payoff: late-regions\n\n## Beat 05', '- setup: late-regions\n\n## Beat 05')
    t(has(run(swap)[0], 'beat 04: setup "late regions" is never paid off'), 'a payoff that comes before its setup does not pay it')
    t(has(run(_STORY_SB.replace('- payoff: late-regions', '- payoff: late-regions, the-fork'))[1], 'beat 04: payoff "the fork" has no earlier "setup: the fork"'),
      'a payoff with no setup warns')

    # ---- the storyboard's narration is the script's narration
    drift = _STORY_SB.replace('already counts the late deliveries', 'already counts the late orders')
    Ed = run(drift)[0]
    t(has(Ed, 'beat 02: vo: differs from vo_script.py phase "nb" at word 7 ("orders" here, "deliveries" in the script)') and not has(E, 'differs'),
      'a narration line that differs from the script fails at --build and names the word; equal lines pass')
    punct = _STORY_SB.replace('"Three regions missed the target last week: north, coast and valley."', '"three regions missed the target last week - north, coast, and valley"')
    t(not has(run(punct)[0], 'differs'), 'punctuation and case are not a difference')
    atscript = _STORY_SB.replace('- vo: "My notebook already counts the late deliveries by region."', '- vo: @script')
    Eq, Wq = run(atscript, script=dict(script, nb='My notebook already counts the late orders by region, every single Monday morning.'))
    t(not Eq and not has(Wq, 'differs'), 'vo: @script takes the line from vo_script.py, so the two cannot drift')
    ph14 = {'total': 57.3, 'phases': [{'name': 'hook', 'start': 0.1, 'dur': 7.6}, {'name': 'nb', 'start': 8.45, 'dur': 1.0},
                                      {'name': 'ask', 'start': 22.45, 'dur': 7.6}, {'name': 'answer', 'start': 30.45, 'dur': 13.6},
                                      {'name': 'close', 'start': 44.45, 'dur': 7.6}, {'name': 'lockup', 'start': 52.45, 'dur': 4.5}]}
    t(has(run(atscript, phases=ph14)[0], 'beat 02: 9 words in 1.0 s'), 'vo: @script: the pace check counts the script\'s nine words, not the word "@script"')
    Em = run(atscript, script={k: v for k, v in script.items() if k != 'nb'}, script_order=[k for k in script if k != 'nb'])
    t(has(Em[0], 'beat 02: vo: @script has no line to take — vo_script.py has no phase "nb"')
      and has(check(parse(atscript), clips=clips, qa={}, build=False)[1], 'beat 02: vo: @script has no line to take'),
      'vo: @script with no such phase, or with no script read, fails at --build and warns before it')
    many = _STORY_SB
    for a, b in (('waits a day to learn', 'waits a whole day to learn'), ('already counts', 'counts'), ('last week?"', 'this week?"'), ('north, coast and valley', 'north and coast')):
        many = many.replace(a, b)
    Wy = run(many, build=False)[1]
    t(has(Wy, 'vo_script.py does not carry this plan yet: 4 of 6 narration lines differ (beats 01, 02, 03, 04)') and not has(Wy, 'at word')
      and sum(1 for e in run(many)[0] if 'differs from vo_script.py' in e) == 4,
      'a plan whose script is not written yet gets one warning, not one per beat; at --build each line fails')

    # ---- the hard cap
    Ecap = run(cap=60.0)
    t(has(Ecap[0], 'the plan ends at 57.0 s; with the 3.6 s tail the film runs 60.6 s, over max_length_s 60 (film.json)')
      and has(run(cap=60.0, build=False)[1], 'over max_length_s 60') and not has(run(cap=60.6)[0], 'max_length_s') and not has(run(cap=None)[0], 'max_length_s'),
      'a plan that runs over the cap with its tail fails at --build, warns before it; at the cap, or with no cap, nothing')
    t(not has(run(cap=60.0, tail=2.0)[0], 'max_length_s'), 'the tail is the project\'s own: with a 2.0 s tail the same plan fits')
    ph_ok = {'total': 57.3, 'phases': [{'name': 'hook', 'start': 0.1, 'dur': 7.6}, {'name': 'nb', 'start': 8.45, 'dur': 13.6},
                                       {'name': 'ask', 'start': 22.45, 'dur': 7.6}, {'name': 'answer', 'start': 30.45, 'dur': 13.6},
                                       {'name': 'close', 'start': 44.45, 'dur': 7.6}, {'name': 'lockup', 'start': 52.45, 'dur': 4.5}]}
    long_ = dict(ph_ok, total=58.2)
    t(has(run(phases=long_, cap=61.0)[0], 'the narration runs 58.2 s; with the 3.6 s tail the film runs 61.8 s, over max_length_s 61')
      and not has(run(phases=ph_ok, cap=61.0)[0], 'max_length_s'), 'once the narration is measured, its total plus the tail is held to the cap too')
    Eoff = check(parse(_STORY_SB), clips=clips, qa={}, build=True, story=dict(base, on=False, cap=60.0))[0]
    t(has(Eoff, 'over max_length_s 60') and not has(Eoff, 'product beat'), 'max_length_s is checked on its own: a project with only that key gets the cap and no other story rule')

    # ---- the last narrated beat carries the outcome
    slogan = _STORY_SB.replace('"On Monday morning the operations lead knows which regions missed their delivery target, before the review starts."',
                               '"One console. One question. One answer the whole team can trust."')
    Wo = run(slogan)[1]
    t(has(Wo, 'beat 05 (the last narrated beat before the lock-up) carries 0 of the 11 outcome words') and not has(W, 'outcome words'),
      'a close that does not say the outcome warns; the lock-up line is not the one that is read')
    close = '"On Monday morning the operations lead knows which regions missed their delivery target, before the review starts."'
    six = _STORY_SB.replace(close, '"On Monday the lead knows the late regions before her review."')
    five = _STORY_SB.replace(close, '"The lead knows the late regions before her review."')
    t(not has(run(six)[1], 'outcome words') and has(run(five)[1], 'carries 5 of the 11 outcome words (missing: operations, missed, delivery, target, monday, starts)'),
      'six of the eleven outcome words are enough; five warn and the missing ones are listed')
    nolock = re.sub(r'(?s)\n## Beat 06.*$', '\n', slogan).replace('- type: close', '- type: close\n- breather: yes').replace('duration: 57s', 'duration: 52s')
    t(has(run(nolock)[1], 'beat 05 (the last narrated beat) carries 0 of the 11 outcome words'), 'without a lock-up beat the last narrated beat is read')
    skel = _STORY_SB.replace(close, '"<the outcome in the customer\'s terms>"')
    t(not has(run(skel, build=False)[1], 'outcome words'), 'a close that still holds its template placeholder is not read (nor is the beat before it)')
    atclose = _STORY_SB.replace('- vo: ' + close, '- vo: @script')
    t(not has(run(atclose)[1], 'outcome words') and has(run(atclose, script=dict(script, close='One console. One question. One answer.'))[1], 'carries 0 of the 11 outcome words'),
      'a close that says vo: @script is read from vo_script.py: the outcome there passes, three slogans there warn')
    t(_same_word('safe', 'safety') and _same_word('protect', 'protected') and _same_word('regions', 'region') and not _same_word('decides', 'decision')
      and not _same_word('morning', 'more') and not _same_word('lead', 'late'), 'outcome words match by stem: safe/safety, protect/protected; not morning/more')
    quiet = _STORY_SB.replace('- vo: ' + close, '- vo: silent (the card is read without a line)')
    Wq_ = run(quiet)[1]
    t(has(Wq_, 'beat 04 (the last narrated beat before the lock-up) carries') and not has(Wq_, 'beat 05') and not has(run(quiet)[0], 'beat 05')
      and is_silent('silent') and is_silent('Silent — the picture carries it') and is_silent('') and not is_silent('"Silent failures cost the most."')
      and not is_silent('silently, the figure changes'),
      'vo: silent (with a reason after it) is a beat without narration: it is not compared with the script and is not the last narrated beat')

    # ---- cards and chat in a story film
    real = _STORY_SB.replace('- real: recreated\n- picture: card\n- voice: narrator\n- vo: "Every Monday', '- real: recorded\n- clip: nb\n- picture: real\n- voice: narrator\n- vo: "Every Monday')
    Wk = run(real, must_show=[])[1]
    t(has(Wk, 'cards and chat fill 53 % of this story film (30.0 of 57.0 s: beats 03, 04, 05)'),
      'story film (one picture: real beat): two chat beats and a card fill 53 %, over a third, and warn; the lock-up is not counted')
    t(not has(run(real, must_show=[], genre='pitch')[1], 'cards and chat') and not has(W, 'cards and chat'),
      'the same film as a pitch does not warn; a film with no real or 3d beat is not a story film')
    three_d = _STORY_SB.replace('- phase: close\n- real: recreated\n- picture: card', '- phase: close\n- real: recreated\n- picture: 3d')
    t(has(run(three_d)[1], 'cards and chat fill 53 % of this story film (30.0 of 57.0 s: beats 01, 03, 04)'),
      'a picture: 3d beat makes a story film too, and is itself not counted as a card')
    lean = real.replace('- surface: Acme Console chat', '- surface: Acme Console workspace')
    t(not has(run(lean, must_show=[], surfaces=[{'name': 'Acme Console workspace', 'show_only': False}, {'name': 'Acme Console notebook', 'show_only': True}])[1], 'cards and chat'),
      'with the product beats on a surface that is not a chat the card alone fills 14 % and nothing warns')
    t(has(run(lean.replace('- continues: 03', '- continues: 03\n- chat: yes'), must_show=[],
              surfaces=[{'name': 'Acme Console workspace', 'show_only': False}, {'name': 'Acme Console notebook', 'show_only': True}])[1], 'cards and chat fill 39 %'),
      'chat: yes marks a chat beat whose surface name does not say so')

    # ---- camera footage and 3D scenes are judged neither as cards nor as product screens
    scene3d = (_STORY_SB.replace('(0.0–8.0, ~8.0 s)', '(0.0–11.0, ~11.0 s)').replace('(8.0–22.0, ~14.0 s)', '(11.0–22.0, ~11.0 s)')
               .replace('- real: recreated\n- picture: card\n- voice: narrator\n- vo: "Every Monday', '- real: recreated\n- picture: 3d\n- voice: narrator\n- vo: "Every Monday')
               .replace('- screen: a card: "Monday, 08:00" then "the answer arrives on Tuesday"', '- screen: a 3D view of the depot at night, no words on screen'))
    W3on = run(scene3d)[1]
    W3off = check(parse(scene3d), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True)[1]
    t(not has(W3on, 'beat 01') and has(W3off, 'beat 01: recreated beat runs 11.0 s') and has(W3off, 'beat 01: recreated beat quotes no on-screen words'),
      'picture: 3d on a v5.3 project: an 11 s scene without words gets no card advisory; without the story rules the 5.2.6 advisories stand')
    broll3 = (_STORY_SB.replace('(0.0–8.0, ~8.0 s)', '(0.0–3.0, ~3.0 s)').replace('(8.0–22.0, ~14.0 s)', '(3.0–22.0, ~19.0 s)')
              .replace('- real: recreated\n- picture: card\n- voice: narrator\n- vo: "Every Monday', '- real: recorded\n- clip: nb\n- picture: real\n- voice: narrator\n- vo: "Every Monday')
              .replace('- hold: 0.6\n- camera: static\n- seam: cut → 02', '- seam: cut → 02'))
    Wbon = run(broll3)[1]
    Wboff = check(parse(broll3), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True)[1]
    t(not has(Wbon, 'beat 01') and has(Wboff, 'beat 01: product beat runs 3.0 s') and has(Wboff, 'beat 01: recorded beat has no camera: line'),
      'picture: real on a v5.3 project: a 3 s shot of camera footage is not held to the product-screen length or asked for a camera line')

    # ---- must show
    Wms = run(must_show=['the answer card with its figure', "the notebook's output row", 'the forecast for next week'])[1]
    t(has(Wms, 'must show "the forecast for next week" maps to no recorded beat') and len([w for w in Wms if 'must show' in w]) == 1,
      'a must-show item no recorded beat shows warns; the two that are shown do not')
    pm = parse_proofmap('| named thing | where it is named | proof on screen | beat | status |\n|---|---|---|---|---|\n'
                        '| the forecast for next week | narration, beat 04 | the forecast panel | 04 | shown |\n'
                        '| <a capability> | | | | pending |\n| write-back to the order system | brief | | | not built |\n'
                        '\n## Status\n\n| status | meaning |\n|---|---|\n| shown | a recorded take shows it |\n')
    t(pm == [{'thing': 'the forecast for next week', 'beat': '04', 'status': 'shown', 'proof': 'the forecast panel'},
             {'thing': 'write-back to the order system', 'beat': '', 'status': 'not built', 'proof': ''}],
      'PROOFMAP.md: the table is read by its header names; a placeholder row is skipped; a second table without a thing column adds nothing')
    t(not has(run(must_show=['the forecast for next week'], proofmap=pm)[1], 'must show'), 'a PROOFMAP.md row marked shown in a recorded beat maps the item')
    Wpm = run(must_show=['write-back to the order system'], proofmap=pm)[1]
    Wbad = run(must_show=[], proofmap=[{'thing': 'the forecast', 'beat': '05', 'status': 'shown', 'proof': ''}])[1]
    t(has(Wpm, 'must show "write-back to the order system" is "not built" in PROOFMAP.md') and has(Wbad, 'PROOFMAP.md: "the forecast" is marked shown in beat "05", which is not a recorded beat'),
      'a must-show item that is not built warns; a row marked shown in a card beat warns')

    # ---- hints follow the camera policy; the sheet shows what a product beat solves
    nocam = _STORY_SB.replace('- camera: locked; the whole recorded screen\n', '')
    t(has(run(nocam)[1], 'beat 03: recorded beat has no camera: line (locked:') and has(run(nocam, camera='establish-push')[1], '(establish → push → hold)'),
      'hint wording: a locked film is asked for highlights and scroll steps, an establish-push film for the push')
    t(vo_line('"She asks: "which regions?"" (lead, first person)') == 'She asks: "which regions?"' and vo_line('silent') == 'silent' and vo_line('“One line.”') == 'One line.',
      'vo_line: the words inside the outer quotes; a note after the closing quote is dropped')
    t(vo_line('"A plain line." <example: what the line has to do>') == 'A plain line.' and bool(PLACEHOLDER.search('"A plain line." <example: what the line has to do>')),
      'a quoted example line followed by a <...> note, as the film templates write it: the line is what is read, and the note keeps the beat a plan')

    # ---- the project files: story_context, the command line, the sheet (a temporary project, deleted afterwards)
    tmp = tempfile.mkdtemp(prefix='sb_story_')
    try:
        def put(name, text):
            with open(os.path.join(tmp, name), 'w', encoding='utf-8') as fh:
                fh.write(text)

        def cli(args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(args)
            return rc, buf.getvalue()

        sbp = os.path.join(tmp, 'STORYBOARD.md')
        marker = os.path.join(tmp, 'imported.txt')
        vo_py = ('open(%r, "w").write("x")\nVOICES = {}\nSCENES = {"film": {"gap": 0.4, "phases": [%s]}}\nPLACED = {}\n'
                 % (marker, ', '.join('{"name": %r, "voice": "narrator", "text": %r}' % kv for kv in script.items())))
        put('STORYBOARD.md', _LEGACY_SB); put('vo_script.py', vo_py)
        put('film.json', json.dumps({'name': 'film'})); put('clips.json', json.dumps(clips))
        put('BRIEF.md', '---\nname: film\nmessage: "x"\nplaceholders: no\n---\n\n## Never on screen\n- Acme Air\n')
        st = story_context(tmp, parse(_LEGACY_SB), film={'name': 'film'})
        rc, out = cli(['check', sbp, '--build'])
        t(not st['on'] and st['script'] is None and not os.path.exists(marker) and rc == 0 and 'story rules: not configured - skipped' in out,
          '5.2.6 project: story rules off, vo_script.py is not even imported, the check passes with the "not configured - skipped" note')
        put('film.json', json.dumps({'name': 'film', 'max_length_s': 30}))
        rc, out = cli(['check', sbp, '--build'])
        t(rc == 1 and 'over max_length_s 30 (film.json)' in out and 'the length cap is checked' in out and not os.path.exists(marker),
          'a project with only max_length_s in film.json: the cap fails the 33.6 s plan, nothing else is switched on')
        put('STORYBOARD.md', _STORY_SB); put('BRIEF.md', _STORY_BRIEF)
        put('film.json', json.dumps({'name': 'film', 'genre': 'proof', 'product_camera': 'locked', 'max_length_s': 75}))
        put('build_film.py', 'TAIL = 3.0        # this project shortened its tail\n')
        put('PROOFMAP.md', '| named thing | beat | status |\n|---|---|---|\n| the answer card with its figure | 04 | shown |\n')
        st = story_context(tmp, parse(_STORY_SB), film=json.load(open(os.path.join(tmp, 'film.json'))))
        t(st['on'] and st['why'] == 'BRIEF.md carries v5.3 keys and film.json names a genre' and st['cap'] == 75.0 and st['cap_from'] == 'film.json'
          and st['tail'] == 3.0 and st['camera'] == 'locked' and [s['name'] for s in st['surfaces']] == ['Acme Console chat', 'Acme Console notebook']
          and st['script'] == script and len(st['proofmap']) == 1 and has(st['notes'], 'max_length_s is 75 in film.json and 70 in BRIEF.md')
          and os.path.exists(marker) and not os.path.exists(os.path.join(tmp, '__pycache__')),
          'v5.3 project: story_context reads the brief, film.json (cap, camera), build_film.py (the tail), vo_script.py (no bytecode written) and PROOFMAP.md')
        st70 = story_context(tmp, parse(_STORY_SB), film={'name': 'film', 'tail': 9.0}, read_script=False)
        t(st70['on'] and st70['cap'] == 70.0 and st70['cap_from'] == 'BRIEF.md' and st70['tail'] == 3.0 and st70['script'] is None and not st70['notes'],
          'without max_length_s in film.json the brief\'s cap is used; a film.json "tail" the build does not read is ignored; read_script=False leaves vo_script.py alone')
        # an abbreviation in a vo: line: not flagged when pronunciation.json "say" covers it, flagged with the glossary's spelling
        # when only glossary.json "spoken" knows it, flagged with the plain hint otherwise
        put('pronunciation.json', json.dumps({'all': {'say': {'SQL': 'sequel'}}, 'voices': {'voice-a': {'say': {'KPI': 'K P I'}}}}))
        put('glossary.json', json.dumps({'terms': [], 'spoken': {'API': 'A P I'}}))
        sf = story_context(tmp, parse(_LEGACY_SB), film={'name': 'film'}, read_script=False)
        first_vo = re.search(r'(?m)^- vo: .*$', _LEGACY_SB).group(0)
        hints = lambda line, story: [w for w in check(parse(_LEGACY_SB.replace(first_vo, '- vo: "%s"' % line, 1)), clips=clips, qa={}, brief={'placeholders': 'no'},
                                                      story=story)[1] if ' vo "' in w]
        t((sf['say'], sf['spoken']) == (['KPI', 'SQL'], {'API': 'A P I'}) and spoken_forms(os.path.join(tmp, 'nowhere')) == ([], {})
          and hints('We read it in SQL and watch the KPI.', dict(idle, say=sf['say'], spoken=sf['spoken'])) == []
          and has(hints('We read it in SQL, then wait for the ETA.', dict(idle, say=sf['say'], spoken=sf['spoken'])), 'vo "ETA" — test how the voice reads this abbreviation')
          and has(hints('We call the API.', dict(idle, say=sf['say'], spoken=sf['spoken'])), 'vo "API" — the glossary gives its spoken form ("A P I")')
          and has(hints('We read it in SQL.', idle), 'vo "SQL" — test how the voice reads this abbreviation') and not has(hints('We read it in SQL.', idle), 'space the acronym'),
          'an abbreviation in a vo: line: covered by pronunciation.json "say" it is not flagged; known to the glossary only it is flagged with that spelling; '
          'otherwise the hint says to test the voice, not to space the letters')
        for rel in ('pronunciation.json', 'glossary.json'):
            os.remove(os.path.join(tmp, rel))
        bad = story_context(tmp, parse(_STORY_SB), film={'name': 'film', 'genre': None, 'max_length_s': '75'}, read_script=False)
        Ebad = check(parse(_STORY_SB), clips=clips, qa={}, build=True, story=dict(bad, script=script, script_order=list(script)))[0]
        Wbad = check(parse(_STORY_SB), clips=clips, qa={}, build=False, story=dict(bad, script=script, script_order=list(script)))[1]
        Eonly = check(parse(_LEGACY_SB), clips=clips, qa={}, brief={'placeholders': 'no'}, build=True, story=dict(idle, cap_error=bad['cap_error']))[0]
        t(bad['why'] == 'BRIEF.md carries v5.3 keys' and bad['cap'] == 70.0 and bad['cap_from'] == 'BRIEF.md'
          and has(Ebad, 'film.json max_length_s "75" is not a positive number of seconds') and len(Ebad) == 1
          and has(Wbad, 'is not a positive number of seconds') and has(Wbad, '(fails at --build)') and len(Eonly) == 1 and has(Eonly, 'max_length_s "75"')
          and positive_seconds(75) == 75.0 and positive_seconds(True) is None and positive_seconds(float('inf')) is None and positive_seconds(0) is None,
          'film.json max_length_s written as a string (or true, zero, infinity) is not "no cap": it fails at --build, also on a project with no other v5.3 key; '
          '"genre": null names no genre')
        with open(os.path.join(tmp, 'PROOFMAP.md'), 'wb') as fh:               # saved by an editor in another encoding
            fh.write('| named thing | beat | status |\n|---|---|---|\n| the answer card — with its figure | 04 | shown |\n'.encode('cp1252'))
        stp = story_context(tmp, parse(_STORY_SB), film={'name': 'film', 'genre': 'proof'}, read_script=False)
        put('PROOFMAP.md', '| named thing | beat | status |\n|---|---|---|\n| the answer card with its figure | 04 | shown |\n')
        put('vo_none.py', 'SCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", "text": None}, {"name": "nb", "voice": "analyst"}]}}\n')
        sc_none = load_script(tmp, 'film', os.path.join(tmp, 'vo_none.py'))[0]
        os.remove(os.path.join(tmp, 'vo_none.py'))
        t(stp['proofmap'] is not None and len(stp['proofmap']) == 1 and stp['proofmap'][0]['beat'] == '04'
          and [p['text'] for p in sc_none['phases']] == ['', ''],
          'a PROOFMAP.md that is not UTF-8 is still read as a table; a phase with no text (or text None) has an empty line, not the word "None"')
        rc, out = cli(['check', sbp, '--build'])
        t(rc == 0 and 'story rules: on (BRIEF.md carries v5.3 keys and film.json names a genre); cap 75 s with a 3.0 s tail; narration compared with vo_script.py; PROOFMAP.md read (1 rows)' in out
          and 'WARN  max_length_s is 75 in film.json and 70 in BRIEF.md' in out and 'STORYBOARD OK  (0 errors, 1 warnings)' in out,
          'cli: the v5.3 project passes check --build; the one warning is the cap that differs between film.json and the brief')
        put('STORYBOARD.md', noprob)
        rc, out = cli(['check', sbp, '--build'])
        rc2, out2 = cli(['check', sbp])
        t(rc == 1 and 'FAIL  beat 02: a product beat needs' in out and rc2 == 0 and 'WARN  beat 02: a product beat needs' in out2,
          'cli: a product beat without a problem exits 1 at --build and 0 (with the warning) before it')
        put('vo_script.py', 'raise SystemExit("a script that stops on import")\n')
        st = story_context(tmp, parse(_STORY_SB), film={'name': 'film', 'genre': 'proof'})
        t(st['script'] is None and 'could not be read (SystemExit' in st['script_note']
          and has(check(parse(_STORY_SB), clips=clips, qa={}, build=True, story=dict(base, script=None, script_order=[], script_note=st['script_note']))[1], 'could not be read'),
          'a vo_script.py that cannot be imported is reported as a warning, never a crash')
        os.remove(os.path.join(tmp, 'BRIEF.md')); os.remove(os.path.join(tmp, 'vo_script.py'))
        st = story_context(tmp, parse(_STORY_SB), film={'name': 'film', 'genre': 'proof'})
        Ex = check(parse(_STORY_SB), clips=clips, qa={}, build=True, story=st)[0]
        t(st['on'] and st['surfaces'] is None and st['script_note'] == 'no vo_script.py' and has(Ex, 'BRIEF.md has no "## Surfaces" list') and len(Ex) == 1,
          'film.json with a genre and no BRIEF.md: the rules are on and the missing surface list is the one failure')
        out_html = os.path.join(tmp, 'out', 'storyboard.html')
        sheet(parse(_STORY_SB), out_html, tmp, story=True)
        html = open(out_html, encoding='utf-8').read()
        sheet(parse(_LEGACY_SB), out_html, tmp)
        old = open(out_html, encoding='utf-8').read()
        t('<p class="se problem"><b>PROBLEM</b> the lead cannot ask her own question without an analyst</p>' in html and html.count('class="se result"') == 2
          and 'class="se result"' not in old and 'class="se problem"' not in old,
          'sheet: on a v5.3 project a product beat shows its problem and result under the frame; a 5.2.6 sheet is unchanged even with a result: bullet')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def selftest():
    import tempfile, shutil
    ok = True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', label)); ok = ok and bool(cond)

    _selftest_story(t)                 # the v5.3 story rules and 5.2.6 compatibility, on fixtures of their own
    tpl = os.path.join(TEMPLATES, 'STORYBOARD.example.md')
    if not os.path.exists(tpl):        # a scaffolded project has tools/ and no templates/ folder
        print('  note  templates/STORYBOARD.example.md is not here - the checks on the shipped sample are skipped')
        print('\nstoryboard.py selftest: %s' % ('PASS' if ok else 'FAIL'))
        return 0 if ok else 1
    text = open(tpl, encoding='utf-8').read()
    man = parse(text)
    # Everything the rows below need is read from the template: its beat numbers, which beats are cards and which are
    # recordings, its lines, its holds, its version. A sample that is re-timed or reworded needs no edit here.
    nums = [b['number'] for b in man['beats']]
    recs = [b for b in man['beats'] if b['real'] == 'recreated']       # the cards
    shot = next((b for b in man['beats'] if b['real'] == 'recorded'), None)
    spoken = [len(words(vo_line(b['fields'].get('vo') or ''))) for b in man['beats']]
    t(nums and nums == [int(n) for n in re.findall(r'(?m)^## Beat (\d+)\b', text)] and len(recs) >= 2 and shot is not None,
      'parse: %d beats in the template, one for each "## Beat" heading; at least two cards and a recording among them' % len(nums))
    # the end is read from the sample's own last heading, so a re-timed sample needs no edit here
    last_head = re.findall(r'(?m)^## Beat \d+ .*\(\d+(?:\.\d+)?\s*[–-]\s*(\d+(?:\.\d+)?)', text)
    t(man['beats'][0]['t0'] == 0.0 and last_head and man['beats'][-1]['t1'] == float(last_head[-1])
      and abs(sum(b['dur'] for b in man['beats']) - man['beats'][-1]['t1']) < 0.2,
      'parse: heading arithmetic read (0.0 … %s; the beat lengths add up to it)' % (last_head[-1] if last_head else '?'))
    if not (len(recs) >= 2 and shot is not None):
        print('\nstoryboard.py selftest: FAIL (the rows that follow are made from the template\'s cards and its first recording)')
        return 1
    verb = [b['number'] for b in man['beats'] if b['fields'].get('verbatim', '').lower().startswith('y')]
    t(len(verb) == len(re.findall(r'(?mi)^- verbatim:\s*y', text)),
      'parse: alias/field handling (verbatim read on %s)' % (', '.join('beat %02d' % n for n in verb) or 'no beat: the template marks none'))
    ver = re.search(r'(?m)^version:\s*(\d+)', text)
    t(man['sections']['locked'] and ver and man['globals'].get('version') == int(ver.group(1)), 'parse: ## Locked + version')
    # synthetic narration clock (≈ 2.5 words/s + 0.45 s gap + 0.1 s pad) that matches the plan within 5 %. It is derived from
    # the template's own beats, so a new beat length needs no edit here: the first phase starts 0.10 s in, every later one
    # 0.45 s after its cut; a phase runs 0.4 s shorter than its beat (0.1 s for the first and the last); 0.3 s after the last
    nb = len(man['beats'])
    phases = {'phases': [{'name': b['fields'].get('phase') or 'p%02d' % b['number'],
                          'start': round(b['t0'] + (0.10 if i == 0 else 0.45), 3),
                          'dur': round(b['t1'] - b['t0'] - (0.1 if i in (0, nb - 1) else 0.4), 3)} for i, b in enumerate(man['beats'])]}
    phases['total'] = round(phases['phases'][-1]['start'] + phases['phases'][-1]['dur'] + 0.3, 3)
    clips = [{'name': c} for c in dict.fromkeys(b['fields']['clip'] for b in man['beats'] if b['fields'].get('clip'))]
    E, W, rows = check(man, phases=phases, clips=clips, qa={}, brief={'placeholders': 'no'})
    for e in E:
        print('      unexpected: ' + e)
    t(not E, 'check: template passes with a matching clock (%d warnings)' % len(W))
    bad = set_field(text, nums[len(nums) // 2], 'why', '')
    bad = set_field(bad, nums[-1], 'callback', '%02d' % (max(nums) + 1))      # a beat that does not exist
    for b in man['beats']:
        if b['fields'].get('breather', '').lower().startswith('y'):
            bad = set_field(bad, b['number'], 'breather', 'no')
    bad = bad.replace('## Locked', '## Nearly locked')
    E2, W2, _ = check(parse(bad), phases=phases, clips=clips)
    t(any('why' in e for e in E2), 'check: missing why: fails')
    t(any('callback' in e for e in E2), 'check: dangling callback fails')
    t(any('breather' in e for e in E2), 'check: no breather fails')
    t(any('Locked' in e for e in E2), 'check: missing lock fails (and --autonomous waives it: %s)' % (not any('Locked' in e for e in check(parse(bad), phases=phases, clips=clips, autonomous=True)[0])))
    # the beat with the longest line, squeezed into a fifth of a second a word
    k = max(range(nb), key=lambda i: spoken[i])
    slow = json.loads(json.dumps(phases)); slow['phases'][k]['dur'] = round(spoken[k] / 5.0, 2)
    E3, _, _ = check(man, phases=slow, clips=clips, autonomous=True)
    t(any('beat %02d' % nums[k] in e and 'w/s' in e for e in E3), 'check: %d words in %.1f s fails the pace gate (> 3.4 w/s)' % (spoken[k], spoken[k] / 5.0))
    # a template's example line that still carries its <…> note is counted with the note: the pace message says so
    line_k = vo_line(man['beats'][k]['fields'].get('vo') or '')
    E3n, _, _ = check(parse(set_field(text, nums[k], 'vo', '"%s" <example: what the line has to do>' % line_k)), phases=slow, clips=clips, autonomous=True)
    hint = 'the count includes the <…> note after the quoted line: delete the note'
    t(any('beat %02d' % nums[k] in e and 'w/s' in e and e.endswith(hint) for e in E3n) and not any(hint in e for e in E3),
      'check: a quoted line still followed by its <…> note fails on pace with the reason (the note is counted); a line without one gets no such hint')
    # a clock a third longer than the plan, with a last phase far longer than its beat
    drift = json.loads(json.dumps(phases)); drift['total'] = round(phases['total'] * 1.3, 2)
    drift['phases'][-1]['dur'] = round(phases['phases'][-1]['dur'] * 1.6 + 1.0, 2)
    E4, _, _ = check(man, phases=drift, clips=clips, autonomous=True)
    t(any('drift' in e or '> 10' in e for e in E4), 'check: > 10 % drift against the clock fails')
    E5, _, _ = check(parse(set_field(text, shot['number'], 'real', 'placeholder')), phases=phases, clips=clips, build=True)
    t(any('placeholder' in e for e in E5), 'check --build: placeholder beat fails unless BRIEF allows it')
    t('- why: ' in set_field(text, nums[0], 'status', 'sketched') and 'status: sketched' in set_field(text, nums[0], 'status', 'sketched'), 'set_field: inserts a new bullet in place')
    # v5.1 first / last frame contract
    t(all(b['fields'].get('end') for b in recs) and recs[0]['fields'].get('start'), 'parse: start:/end: read on the recreated beats')
    noend = set_field(text, recs[-1]['number'], 'end', '')
    E6, W6, _ = check(parse(noend), phases=phases, clips=clips, autonomous=True)
    E7, _, _ = check(parse(noend), phases=phases, clips=clips, autonomous=True, build=True)
    t(not any('"end:"' in e for e in E6) and any('"end:"' in w for w in W6) and any('"end:"' in e for e in E7), 'check: recreated beat without end: warns, fails at --build')
    two = set_field(text, recs[0]['number'], 'end', 'The title sits. The caption sits below it.')
    t(any('2 sentences' in w for w in check(parse(two), phases=phases, clips=clips, autonomous=True)[1]), 'check: a two-sentence end: warns')
    aps = {n: {'end': True} for n in nums[:-1]}                # every END approved but the last beat's
    aps[nums[0]]['start'] = True
    E8, _, _ = check(man, phases=phases, clips=clips, autonomous=True, build=True, approvals=aps)
    E9, _, _ = check(man, phases=phases, clips=clips, autonomous=True, build=True, approvals={**aps, nums[-1]: {'end': True}})
    t(any('beat %02d: END frame not approved' % nums[-1] in e for e in E8) and not any('approved' in e for e in E9), 'check --build: an unapproved END frame refuses the build; all approved passes')
    # hold: in the plan vs the scene's declared rows (out/timeline.json). The rows are made from the template: the last card
    # that states a hold fraction (the close, whose row runs on through the tail the film holds after it) with its own
    # fraction, the same row with another fraction, and a row over the first card that waives its hold
    fraction = lambda b: re.fullmatch(r'0?\.\d+|1(\.0+)?', ((b['fields'].get('hold') or '').split() or [''])[0])
    cb = next((b for b in reversed(recs) if fraction(b)), None)
    wv = next((b for b in recs if (b['fields'].get('hold') or '').lower().startswith(('none', 'no'))), None)
    t(cb is not None and wv is not None, 'the template shows both forms of "hold:" on a card: a fraction (beat %s) and a written waiver (beat %s)'
      % ('%02d' % cb['number'] if cb else 'missing', '%02d' % wv['number'] if wv else 'missing'))
    if cb is not None and wv is not None:
        hf = float(cb['fields']['hold'].split()[0])
        off = round(hf + 0.15 if hf <= 0.8 else hf - 0.15, 2)
        H_ok = [{'id': 'close', 't0': cb['t0'], 't1': cb['t1'] + (DEFAULT_TAIL if cb is man['beats'][-1] else 0.0), 'hold': hf}]
        Eh, Wh, _ = check(man, phases=phases, clips=clips, autonomous=True, holds=H_ok)
        Eh2, _, _ = check(man, phases=phases, clips=clips, autonomous=True, holds=[dict(H_ok[0], hold=off)])
        _, Wh3, _ = check(man, phases=phases, clips=clips, autonomous=True, holds=[])
        _, Wh4, _ = check(man, phases=phases, clips=clips, autonomous=True, holds=H_ok + [{'id': 'waived', 't0': wv['t0'], 't1': wv['t1'], 'hold': 0.6}])
        t(not any('hold' in e for e in Eh) and any('the scene declares %.2f' % off in e for e in Eh2), 'check: hold: %.2f vs scene %.2f passes; vs %.2f fails (> 0.05)' % (hf, hf, off))
        t(any('no FILM.holds' in w for w in Wh3) and any('waives its hold but the scene declares' in w for w in Wh4), 'check: a plan hold without a scene row warns; a waived beat with a scene row warns')
    tmpa = tempfile.mkdtemp(prefix='sb_ap_')
    try:
        apf = os.path.join(tmpa, 'approvals.json')
        json.dump({'pack': 'x', 'approvals': [{'beat': 3, 'end': True, 'by': 'R'}, {'beat': '4', 'start': True}, {'beat': 'zz'}]}, open(apf, 'w'))
        la = load_approvals(apf)
        t(la == {3: {'start': False, 'end': True, 'by': 'R'}, 4: {'start': True, 'end': False}}, 'load_approvals: tolerant reader (%s)' % la)
    finally:
        shutil.rmtree(tmpa, ignore_errors=True)
    tmp = tempfile.mkdtemp(prefix='sb_')
    try:
        out = os.path.join(tmp, 'out', 'storyboard.html')
        check(man, phases=phases, autonomous=True)
        sheet(man, out, tmp, design=os.path.join(TEMPLATES, 'design.example.md'))
        html = open(out, encoding='utf-8').read()
        t('<script' not in html and 'http' not in html.replace('http-equiv', ''), 'sheet: no scripts, no external assets')
        t(all('id="frame-%02d"' % n in html for n in nums) and html.count('id="frame-') == len(nums) and 'id="seam-map"' in html and 'id="tokens"' in html,
          'sheet: %d cells + seam map + tokens' % len(nums))
        t('RECREATED' in html and 'REAL' in html and 'keepout' in html, 'sheet: truthfulness badges + keep-out guide')
        word = next((q for b in man['beats'] if b['real'] == 'recreated' for q in b['quotes']), None)      # the template's own first card word
        ground = load_design(os.path.join(TEMPLATES, 'design.example.md'))[0]['ground']             # and the ground of the template's own design
        t(word is not None and _esc(word) in html and ground in html, 'sheet: quoted words drawn in design tokens')
        t('class="se end"' in html and '@media (max-width:480px)' not in html, 'sheet: start/end lines under the frame; desktop sheet has no phone block')
        print('  sheet %d bytes → %s' % (len(html), out))
        outm = os.path.join(tmp, 'out', 'storyboard_mobile.html')
        sheet(man, outm, tmp, design=os.path.join(TEMPLATES, 'design.example.md'), mobile=True)
        hm = open(outm, encoding='utf-8').read()
        t('@media (max-width:480px)' in hm and 'grid-template-columns:1fr' in hm and '.frame:focus{position:fixed' in hm and '<script' not in hm and 'name="viewport"' in hm,
          'sheet --mobile: single column under 480 px, tap-to-zoom without scripts')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # the film templates (v5.3): each skeleton passes as a plan, cannot be built while its product beats hold placeholders,
    # ends on the outcome and fits under its own cap with the tail
    films = os.path.join(TEMPLATES, 'films')
    for tname in sorted(os.listdir(films)) if os.path.isdir(films) else []:
        d = os.path.join(films, tname)
        if not os.path.exists(os.path.join(d, 'STORYBOARD.md')):
            continue
        ttext = open(os.path.join(d, 'STORYBOARD.md'), encoding='utf-8').read()
        tfilm = load_json(os.path.join(d, 'film.json')) or {}
        tman = parse(ttext)
        st = story_context(d, tman, film=tfilm)
        tclips = load_json(os.path.join(d, 'clips.json'))
        Ep, Wp, _ = check(parse(ttext), clips=tclips, qa={}, story=st)
        Eb = check(parse(ttext), clips=tclips, qa={}, story=st, build=True)[0]
        other = [w for w in Wp if 'why: shares no content word' not in w]      # a placeholder message shares no word with a why: line
        close = [b for b in tman['beats'] if (b['fields'].get('type') or '').lower() == 'close'][-1]
        end = max(b['t1'] for b in tman['beats'])
        # a locked film shows the product screen whole: no seam of the template's ledger scales the footage lane through a cut
        zoomed = [s.get('id') for s in (load_json(os.path.join(d, 'seams.json')) or {}).get('seams', [])
                  if any(isinstance(s.get(k), dict) and str(s[k].get('selector', '')).startswith('#camera') and s[k].get('axis') == 'z' for k in ('exit', 'entry'))]
        for x in Ep + other + ['seam %s zooms the footage lane' % z for z in zoomed]:
            print('      unexpected (%s): %s' % (tname, x))
        t(st['on'] and tfilm.get('product_camera') == 'locked' and tfilm.get('status') == 'draft' and tfilm.get('glossary') == 'glossary.json'
          and not Ep and not other and any('a product beat needs' in e for e in Eb) and 'antithesis' not in ttext.lower()
          and 'outcome' in close['fields'].get('vo', '') and st['cap'] and end + st['tail'] <= st['cap'] and not zoomed
          and 'zoom-through' not in ttext,
          'template %s: passes as a plan, refuses --build on its placeholders, closes on the outcome, %.0f s + tail under the %g s cap, '
          'no seam zooms the product screen' % (tname, end, st['cap'] or 0))
        if tname == 'pitch':
            t([b['fields'].get('phase') for b in tman['beats']] == ['hook', 'gap', 'name', 'how', 'r1', 'r2', 'r3', 'start', 'close', 'lockup']
              and tfilm.get('genre') == 'pitch' and tfilm.get('max_length_s') == 120 and [b['real'] for b in tman['beats']].count('recorded') == 1
              and LOCKUP.search(tman['beats'][-1]['fields'].get('type', '')),
              'template pitch: hook, gap, name, how it works, three results, how it starts, close, lock-up; one recorded beat; cap 120 s')
    # the example proof map and the example brief are one set: every must-show item has a row, and the row is marked shown
    pmx, brx = os.path.join(TEMPLATES, 'PROOFMAP.example.md'), os.path.join(TEMPLATES, 'BRIEF.example.md')
    if os.path.exists(pmx) and os.path.exists(brx):
        import brief as BR
        ptext = open(pmx, encoding='utf-8').read()
        prow = parse_proofmap(ptext)
        lines = [ln for ln in re.sub(r'<!--.*?-->', '', ptext, flags=re.S).splitlines() if ln.strip().startswith('|')]      # the table: a header, a rule, the rows
        items = BR.must_show(BR.parse(open(brx, encoding='utf-8').read()))
        shown = {norm(r['thing']) for r in prow if r['status'].lower() == 'shown'}
        t(prow and len(prow) == len(lines) - 2 and {r['status'] for r in prow} == {'shown', 'stated', 'pending', 'not built'} and items
          and all(norm(i) in shown for i in items) and all(re.fullmatch(r'\d{2}', r['beat']) for r in prow if r['status'] == 'shown'),
          'PROOFMAP.example.md: every row of its table is read (%d), the four statuses are there, and each must-show item of BRIEF.example.md has a shown row with its beat'
          % len(prow))
    print('\nstoryboard.py selftest: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
