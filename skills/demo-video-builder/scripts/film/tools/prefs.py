# -*- coding: utf-8 -*-
"""prefs.py - a person's standing rules for their films: one private file, applied to a project on request (v5.3).

    python tools/prefs.py list   [--scope all|register:<name>|customer:<slug>] [--json]
    python tools/prefs.py add    "<the rule, in your own words>" [--scope ...] [--rule kind=value]
    python tools/prefs.py remove <id>
    python tools/prefs.py apply  --project DIR [--scope customer:<slug>] [--replace] [--write] [--json]
    python tools/prefs.py path
    python tools/prefs.py --selftest
    exit 0 ok · 1 refused, or a project file could not be read (the reason is printed) · 2 usage

WHERE THE RULES LIVE. One JSON file in the person's own configuration folder:
    ~/.config/fde-demo-builder/preferences.json       ($XDG_CONFIG_HOME/fde-demo-builder/ when that variable is set)
    FDE_DEMO_BUILDER_PREFS=<file>                      names another file
The file is never inside a film project or a git repository: `add` and `remove` refuse such a path, and `list` says so.
Nothing in this tool opens a network connection. A share pack is made of project files only, so it cannot hold the file.

AN ITEM is {id, text, date, scope, rule}. `text` is the rule in the person's own words (500 characters at most). An
item with no `rule` is for the film's maker to read and follow. `scope` is `all` (the default), `register:<boardroom|
product|showreel>` (films in that motion register) or `customer:<slug>` (films for that customer; named when applying).
Adding the same item twice changes nothing. A second value for the same key in the same scope is refused.

RULE KINDS (--rule kind=value) and the project key each one stands for:
    ban=<phrase>                       qa.json "banned_phrases"            (the brief and the narration lint read it)
    require=<phrase>                   qa.json "required_phrases"
    budget=<device>=<n>                qa.json "narration"."budgets"       devices: fragment_run slogan contrast_pair
                                                                           triad self_question stacked_close echo_line
                                                                           run_up hype_word
    term=<Name>; never=A, B; short=S; after_first=x, y; say=...; display=...
                                       glossary.json "terms"               ("never ADC, say Acme Data Cloud" is
                                                                           term=Acme Data Cloud; never=ADC)
    spoken=<written> -> <as spoken>    glossary.json "spoken"              (SQL -> S Q L)
    retire=<word or phrase>            glossary.json "retired"
    camera=locked|establish-push       film.json "product_camera"
    register=boardroom|product|showreel  film.json "register"
    label=<key>=<tag text|false|true>  film.json "labels".<key>            keys: synthetic_data rebuilt_interface
                                                                           close_small_print (tag text or false),
                                                                           time_lapse draft (true or false)
    tag_ban=<word>                     film.json "labels"."forbid"
    captions=burn|sidecar              film.json "captions"."burn"
    music=none                         film.json "bed"                     (checked only: a bed is never removed)

APPLY reads the project's film.json, qa.json and glossary (film.json "glossary", else glossary.json) and prints, for
every item in scope, what it would do, then a diff of each file. Nothing is written without --write.
    add      the project does not say; the key is proposed
    same     the project already says so
    kept     the project says otherwise: the film's own answer stays, and the item is reported as overridden
    set      (--replace) the project has another value and BRIEF.md does not answer the key: the rule takes its place
    held     not written as things stand (the reason is printed)
    covered  another standing rule with a narrower scope decides this key
Scope order: customer beats register beats all. Lists (phrases, terms, words) are merged, never replaced.
The brief decides. Where BRIEF.md answers a key (register, product_camera, the labels and their forbidden words), that
answer is the film's, with or without --replace, and tools/brief.py --seed-film is the tool that writes it: apply
reports `same` or `kept` and leaves the key alone. Answer the brief first, seed, then apply.
--replace is for the moment after scaffolding, when film.json still holds a template's suggestions: values the brief
does not answer (captions.burn, a narration budget, a glossary field) give way to the standing rule.
Labels: with no "labels" object in film.json and no label answers in the brief, apply writes one only when the
standing rules answer all five; a partial object is never written. A brief that answers some of the five keeps the
labels: a standing answer to a question the brief leaves open is held until the brief answers it.
A budget written into a qa.json with no "narration" block creates that block, and the narration rows of QA then run
on the film; apply says so before anything is written.
With --write the result is also kept in out/prefs_applied.json (item ids, kinds and keys; never the words of a rule),
which delivery notes can quote (delivery_lines). A written file keeps its indent and line endings; it is written one
value per line, as the other tools write it. Stdlib only.
"""
import argparse, copy, datetime, difflib, json, os, re, sys, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_VAR = 'FDE_DEMO_BUILDER_PREFS'
FOLDER, FILE_NAME = 'fde-demo-builder', 'preferences.json'
FORMAT = 1
MAX_TEXT = 500
RECORD = 'out/prefs_applied.json'

# The keys and values below are the ones tools/brief.py seeds and the gates read. The selftest compares them with
# brief.py when it is beside this file, so the two cannot drift apart unnoticed.
REGISTERS = ('boardroom', 'product', 'showreel')
CAMERAS = ('locked', 'establish-push')
LABEL_TEXT = ('synthetic_data', 'rebuilt_interface', 'close_small_print')     # the tag text, or false
LABEL_BOOL = ('time_lapse', 'draft')                                          # true or false
LABEL_KEYS = ('synthetic_data', 'rebuilt_interface', 'time_lapse', 'draft', 'close_small_print')
FORBID_DEFAULT = ['recreated', 'simulated', 'mockup', 'mock-up']
DEVICES = ('fragment_run', 'slogan', 'contrast_pair', 'triad', 'self_question', 'stacked_close', 'echo_line', 'run_up', 'hype_word')
TERM_TEXT, TERM_LIST = ('short', 'say', 'display'), ('after_first', 'never')
TERM_ORDER = ('name', 'short', 'after_first', 'never', 'say', 'display')
KINDS = ('ban', 'require', 'budget', 'term', 'spoken', 'retire', 'camera', 'register', 'label', 'tag_ban', 'captions', 'music')
TRUE_WORDS, FALSE_WORDS = ('true', 'yes', 'on'), ('false', 'no', 'none', 'off')
SCOPE_RANK = {'all': 0, 'register': 1, 'customer': 2}


class Refused(Exception):
    """Something that must not happen as things stand. The message is the reason, in one plain sentence."""


class Usage(Exception):
    """A command line that cannot be read. The message says what to write instead."""


# ----------------------------------------------------------------------------------------------- the private file
def prefs_path(env=None):
    """Where the standing rules live for this person: the named file, else the configuration folder under the home."""
    env = os.environ if env is None else env
    if env.get(ENV_VAR):
        return os.path.abspath(os.path.expanduser(env[ENV_VAR]))
    base = env.get('XDG_CONFIG_HOME') or os.path.join(os.path.expanduser('~'), '.config')
    return os.path.join(os.path.abspath(os.path.expanduser(base)), FOLDER, FILE_NAME)


def tidy(path):
    """A path with the home folder written as ~, for messages."""
    home = os.path.expanduser('~')
    p = str(path)
    for h in (home, home.replace('\\', '/')):
        if h and h != '~' and p.startswith(h):
            p = '~' + p[len(h):]
    return p.replace('\\', '/')


def _why(e):
    """The reason a file could not be read, without the full path a system error carries (the path holds the user's name)."""
    if isinstance(e, OSError):
        return e.strerror or type(e).__name__
    return str(e)[:80] or type(e).__name__


_STOP_AT = None      # the selftest sets this to its own temporary folder, so that folders above it are not read


def shared_place(path):
    """('project' | 'repository', folder) when the file sits inside a film project or a git repository, else None."""
    d = os.path.dirname(os.path.abspath(path))
    while True:
        if os.path.exists(os.path.join(d, 'film.json')):
            return 'project', d
        if os.path.exists(os.path.join(d, '.git')):
            return 'repository', d
        nd = os.path.dirname(d)
        if nd == d or (_STOP_AT and os.path.normcase(d) == os.path.normcase(_STOP_AT)):
            return None
        d = nd


def load(path):
    """The rules document. A missing file is an empty list; a file that cannot be read is refused, never replaced."""
    if not os.path.exists(path):
        return {'format': FORMAT, 'next_id': 1, 'items': []}
    try:
        with open(path, encoding='utf-8-sig') as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        raise Refused('%s cannot be read as JSON (%s). Repair it by hand or move it away; nothing was changed' % (tidy(path), _why(e)))
    if not isinstance(doc, dict) or not isinstance(doc.get('items'), list):
        raise Refused('%s is not a preferences file (no "items" list). Nothing was changed' % tidy(path))
    if doc.get('format', FORMAT) != FORMAT:
        raise Refused('%s was written by a newer version of this tool (format %s). Nothing was changed' % (tidy(path), doc.get('format')))
    items, seen = doc['items'], set()
    for n, it in enumerate(items, 1):                           # an entry that is not an item is never dropped in silence: the file is refused
        if not (isinstance(it, dict) and isinstance(it.get('id'), int) and not isinstance(it.get('id'), bool) and it['id'] > 0 and isinstance(it.get('text'), str)):
            raise Refused('entry %d of "items" in %s is not an item (it needs a whole-number id and a text). Repair the file by hand; nothing was changed' % (n, tidy(path)))
        if it['id'] in seen:
            raise Refused('two items in %s carry the id %d. Repair the file by hand; nothing was changed' % (tidy(path), it['id']))
        seen.add(it['id'])
    for it in items:                                            # a file edited by hand: what cannot be read is kept as written and not guessed
        as_written = {}
        try:
            scope = parse_scope(it.get('scope') or 'all')
        except Usage:
            as_written['scope'], scope = it.get('scope'), 'unread'          # in no scope: it applies to no film until it is repaired
        if it.get('rule') is not None and not valid_rule(it['rule']):
            as_written['rule'], it['rule'] = it['rule'], None
        it['scope'] = scope
        it['rule'] = it.get('rule')
        if as_written:
            it['unread'] = as_written
    nxt = doc.get('next_id')
    doc['next_id'] = max([nxt if isinstance(nxt, int) and not isinstance(nxt, bool) else 1] + [it['id'] + 1 for it in items])
    return doc


def save(path, doc):
    """Write the file whole, then swap it in. The folder and the file are made private where the system allows it."""
    where = shared_place(path)
    if where:
        raise Refused('%s is inside a %s (%s). Standing rules are private and must not travel with a film or be committed: '
                      'set %s to a file outside it' % (tidy(path), 'film project' if where[0] == 'project' else 'git repository', tidy(where[1]), ENV_VAR))
    folder = os.path.dirname(path)
    tmp = path + '.tmp'
    items = [dict({k: v for k, v in it.items() if k != 'unread'}, **(it.get('unread') or {})) for it in doc['items']]      # what could not be read goes back as it was
    try:
        if not os.path.isdir(folder):
            os.makedirs(folder, exist_ok=True)
            try:
                os.chmod(folder, 0o700)
            except OSError:
                pass
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            json.dump({'format': FORMAT, 'next_id': doc['next_id'], 'items': items}, f, indent=1, ensure_ascii=False)
            f.write('\n')
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
    except OSError as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise Refused('%s could not be written (%s); nothing was changed' % (tidy(path), e.strerror or type(e).__name__))


# ----------------------------------------------------------------------------------------------- scopes and rules
def norm_text(s):
    return ' '.join(str(s or '').split())


def parse_scope(s):
    """'all' | 'register:<name>' | 'customer:<slug>' in its stored form."""
    s = unicodedata.normalize('NFC', norm_text(s)).lower() or 'all'      # one spelling of an accented name, however it was typed
    if s == 'all':
        return 'all'
    kind, _, val = s.partition(':')
    val = val.strip()
    if kind == 'register':
        if val not in REGISTERS:
            raise Usage('scope register:%s is not one of %s' % (val or '?', ', '.join('register:' + r for r in REGISTERS)))
        return 'register:' + val
    if kind == 'customer':
        slug = re.sub(r'[\W_]+', '-', val).strip('-')           # letters and digits of any script stay; every other run is one hyphen
        if not slug:
            raise Usage('scope customer:<slug> needs a name, for example customer:acme-air')
        return 'customer:' + slug
    raise Usage('scope "%s" is not all, register:<name> or customer:<slug>' % s)


def _words(v, what):
    out = []
    for x in (v if isinstance(v, list) else str(v).split(',')):
        x = norm_text(x)
        if x and x.lower() not in [y.lower() for y in out]:
            out.append(x)
    if not out:
        raise Usage('%s needs at least one value' % what)
    return out


def _parse_term(val):
    if val.lstrip().startswith('{'):
        try:
            raw = json.loads(val)
        except ValueError as e:
            raise Usage('term: the JSON object cannot be read (%s)' % str(e)[:60])
        if not isinstance(raw, dict):
            raise Usage('term: a JSON value must be an object with a "name"')
    else:
        parts = [p.strip() for p in val.split(';')]
        raw = {'name': parts[0]}
        for p in parts[1:]:
            if not p:
                continue
            k, sep, v = p.partition('=')
            if not sep:
                raise Usage('term: "%s" is not field=value (fields: %s)' % (p, ', '.join(TERM_TEXT + TERM_LIST)))
            k = k.strip().lower()
            if k in raw and k in TERM_LIST:
                raw[k] = '%s, %s' % (raw[k], v)                 # a list field written twice is one list: nothing a person banned is dropped
            elif k in raw:
                raise Usage('term: "%s" is given twice; write it once' % k)
            else:
                raw[k] = v
    unknown = [k for k in raw if k not in TERM_ORDER]
    if unknown:
        raise Usage('term: unknown field %s (fields: name, %s)' % (', '.join(sorted(unknown)), ', '.join(TERM_TEXT + TERM_LIST)))
    name = norm_text(raw.get('name')) if isinstance(raw.get('name'), str) else ''
    if not name:
        raise Usage('term needs the full name first: term=Acme Data Cloud; never=ADC')
    out = {'name': name}
    for k in TERM_ORDER[1:]:
        if k not in raw:
            continue
        if k in TERM_LIST:
            out[k] = _words(raw[k], 'term %s' % k)
        else:
            if not isinstance(raw[k], str) or not norm_text(raw[k]):
                raise Usage('term %s needs a text value' % k)
            out[k] = norm_text(raw[k])
    low = name.lower()
    if low in [x.lower() for x in out.get('never', [])]:
        raise Usage('term: "%s" is the name itself and cannot be one of its never forms' % name)
    allowed = [out.get('short', '').lower()] + [x.lower() for x in out.get('after_first', [])]
    clash = [x for x in out.get('never', []) if x.lower() in allowed]
    if clash:
        raise Usage('term: "%s" is both a never form and an allowed short form' % clash[0])
    return out


def parse_rule(text):
    """'kind=value' as typed -> {'kind', 'value'} in its stored form. Raises Usage with what to write instead."""
    kind, sep, val = str(text or '').partition('=')
    kind, val = kind.strip().lower(), val.strip()
    if not sep or kind not in KINDS:
        raise Usage('--rule is kind=value; kinds: %s' % ', '.join(KINDS))
    if not val:
        raise Usage('--rule %s= needs a value' % kind)
    if kind in ('ban', 'require', 'retire', 'tag_ban'):
        v = norm_text(val)
        if len(v) > 120:
            raise Usage('%s: a phrase of 120 characters at most' % kind)
        if kind == 'tag_ban' and not re.fullmatch(r'[^\s]+(?:[ -][^\s]+)?', v):
            raise Usage('tag_ban takes one word, such as recreated (two words joined by a space or a hyphen count as one)')
        return {'kind': kind, 'value': v}
    if kind == 'camera':
        if val.lower() not in CAMERAS:
            raise Usage('camera is %s' % ' or '.join(CAMERAS))
        return {'kind': kind, 'value': val.lower()}
    if kind == 'register':
        if val.lower() not in REGISTERS:
            raise Usage('register is one of %s' % ', '.join(REGISTERS))
        return {'kind': kind, 'value': val.lower()}
    if kind == 'captions':
        if val.lower() not in ('burn', 'sidecar'):
            raise Usage('captions is burn (drawn into the picture) or sidecar (caption files only)')
        return {'kind': kind, 'value': val.lower()}
    if kind == 'music':
        if val.lower() != 'none':
            raise Usage('music takes one value, none: a film with no music bed. A bed is chosen per film, in film.json "bed"')
        return {'kind': kind, 'value': 'none'}
    if kind == 'budget':
        dev, sep2, n = val.partition('=')
        dev = dev.strip().lower()
        if not sep2 or dev not in DEVICES or not re.fullmatch(r'\d{1,3}', n.strip()):
            raise Usage('budget is <device>=<whole number>, for example budget=slogan=0; devices: %s' % ', '.join(DEVICES))
        return {'kind': kind, 'value': {'device': dev, 'n': int(n)}}
    if kind == 'spoken':
        written, sep2, spoken = val.partition('->')
        written, spoken = norm_text(written), norm_text(spoken)
        if not sep2 or not written or not spoken:
            raise Usage('spoken is <written> -> <as the voice reads it>, for example spoken=SQL -> S Q L')
        return {'kind': kind, 'value': {'written': written, 'spoken': spoken}}
    if kind == 'label':
        key, sep2, v = val.partition('=')
        key, v = key.strip().lower(), v.strip()
        if not sep2 or key not in LABEL_KEYS or not v:
            raise Usage('label is <key>=<value>; keys: %s (tag text or false), %s (true or false)' % (', '.join(LABEL_TEXT), ', '.join(LABEL_BOOL)))
        if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
            v = v[1:-1].strip()
        low = v.lower()
        if key in LABEL_BOOL:
            if low not in TRUE_WORDS + FALSE_WORDS:
                raise Usage('label %s is true or false' % key)
            return {'kind': kind, 'value': {'key': key, 'value': low in TRUE_WORDS}}
        if low in TRUE_WORDS:
            raise Usage('label %s is the tag text or false: write the words the tag shows' % key)
        return {'kind': kind, 'value': {'key': key, 'value': False if low in FALSE_WORDS else norm_text(v)}}
    return {'kind': 'term', 'value': _parse_term(val)}


def valid_rule(rule):
    """Is this stored rule one parse_rule could have written? A file edited by hand can hold anything."""
    text = lambda x: isinstance(x, str) and bool(x.strip())
    if not isinstance(rule, dict) or rule.get('kind') not in KINDS:
        return False
    k, v = rule['kind'], rule.get('value')
    if k in ('ban', 'require', 'retire', 'tag_ban'):
        return text(v)
    if k in ('camera', 'register', 'captions', 'music'):
        return v in {'camera': CAMERAS, 'register': REGISTERS, 'captions': ('burn', 'sidecar'), 'music': ('none',)}[k]
    if not isinstance(v, dict):
        return False
    if k == 'budget':
        return v.get('device') in DEVICES and isinstance(v.get('n'), int) and not isinstance(v.get('n'), bool) and v['n'] >= 0
    if k == 'spoken':
        return text(v.get('written')) and text(v.get('spoken'))
    if k == 'label':
        val = v.get('value')
        return (v.get('key') in LABEL_BOOL and isinstance(val, bool)) or (v.get('key') in LABEL_TEXT and (val is False or text(val)))
    return text(v.get('name')) and all(text(v[f]) for f in TERM_TEXT if f in v) and not [f for f in v if f not in TERM_ORDER] \
        and all(isinstance(v[f], list) and v[f] and all(text(x) for x in v[f]) for f in TERM_LIST if f in v)


def rule_text(rule):
    """The rule as it is typed: kind=value."""
    if not rule:
        return '-'
    k, v = rule['kind'], rule['value']
    if k == 'budget':
        return 'budget=%s=%d' % (v['device'], v['n'])
    if k == 'spoken':
        return 'spoken=%s -> %s' % (v['written'], v['spoken'])
    if k == 'label':
        return 'label=%s=%s' % (v['key'], ('true' if v['value'] else 'false') if isinstance(v['value'], bool) else v['value'])
    if k == 'term':
        return 'term=' + '; '.join([v['name']] + ['%s=%s' % (f, ', '.join(v[f]) if f in TERM_LIST else v[f]) for f in TERM_ORDER[1:] if f in v])
    return '%s=%s' % (k, v)


def rule_keys(rule):
    """{project key: value} for the parts of a rule that can hold one value only. Lists have no such key."""
    if not rule:
        return {}
    k, v = rule['kind'], rule['value']
    if k == 'camera':
        return {'film.json product_camera': v}
    if k == 'register':
        return {'film.json register': v}
    if k == 'captions':
        return {'film.json captions.burn': v == 'burn'}
    if k == 'music':
        return {'film.json bed': v}
    if k == 'label':
        return {'film.json labels.%s' % v['key']: v['value']}
    if k == 'budget':
        return {'qa.json narration.budgets.%s' % v['device']: v['n']}
    if k == 'spoken':
        return {'glossary spoken.%s' % v['written'].lower(): v['spoken']}
    if k == 'term':
        return {'glossary terms.%s.%s' % (v['name'].lower(), f): v[f] for f in TERM_TEXT if f in v}
    return {}


def _same_rule(a, b):
    return json.dumps(a, sort_keys=True, ensure_ascii=False).lower() == json.dumps(b, sort_keys=True, ensure_ascii=False).lower()


def add(doc, text, scope='all', rule=None, today=None):
    """Add one item. Returns (item, sentence, changed). A duplicate changes nothing; a contradiction is refused."""
    text = norm_text(text)
    if not text:
        raise Usage('add needs the rule in words: python tools/prefs.py add "Product screens are shown whole, no zoom." --rule camera=locked')
    if len(text) > MAX_TEXT:
        raise Usage('a rule is %d characters at most (this one is %d): say it shorter' % (MAX_TEXT, len(text)))
    scope = parse_scope(scope)
    if rule and rule['kind'] == 'register' and scope.startswith('register:'):
        raise Usage('a register rule cannot be scoped to a register: give it scope all or customer:<slug>')
    peers = [it for it in doc['items'] if it['scope'] == scope]
    for it in peers:
        if it['text'].lower() == text.lower() and ((it['rule'] is None and rule is None) or (it['rule'] and rule and _same_rule(it['rule'], rule))):
            return it, 'already there (item %d); nothing changed' % it['id'], False
    if rule:
        for it in peers:
            if it['rule'] and _same_rule(it['rule'], rule):
                return it, 'item %d already carries %s for scope %s; nothing changed' % (it['id'], rule_text(rule), scope), False
        mine = rule_keys(rule)
        for it in peers:
            for key, val in rule_keys(it['rule']).items():
                if key in mine and mine[key] != val:
                    raise Refused('item %d already says %s for scope %s. Remove it first (python tools/prefs.py remove %d) or give this rule another scope'
                                  % (it['id'], rule_text(it['rule']), scope, it['id']))
            if it['rule'] and {it['rule']['kind'], rule['kind']} == {'ban', 'require'} and it['rule']['value'].lower() == rule['value'].lower():
                raise Refused('item %d already says %s for scope %s: one phrase cannot be both banned and required' % (it['id'], rule_text(it['rule']), scope))
        for it in peers:                                        # the same words, so far with no key: the rule joins them
            if it['text'].lower() == text.lower() and it['rule'] is None:
                it['rule'] = rule
                (it.get('unread') or {}).pop('rule', None)
                return it, 'item %d now carries %s' % (it['id'], rule_text(rule)), True
    item = {'id': doc['next_id'], 'text': text, 'date': today or datetime.date.today().isoformat(), 'scope': scope, 'rule': rule}
    doc['items'].append(item)
    doc['next_id'] += 1
    return item, 'added item %d (scope %s%s)' % (item['id'], scope, ', ' + rule_text(rule) if rule else ', no key: for the maker to follow'), True


def remove(doc, item_id):
    for i, it in enumerate(doc['items']):
        if it['id'] == item_id:
            return doc['items'].pop(i)
    raise Refused('there is no item %s (python tools/prefs.py list shows the ids)' % item_id)


def in_scope(item, scopes):
    return item['scope'] == 'all' or item['scope'] in scopes


def table(items, path=None):
    """The list as text: id, scope, rule, date and the person's own words."""
    if not items:
        return 'no standing preferences%s' % (' in ' + tidy(path) if path else '')
    w1 = max(5, max(len(it['scope']) for it in items))
    w2 = min(64, max(4, max(len(rule_text(it['rule'])) for it in items)))
    L = ['%4s  %-*s  %-*s  %-10s  %s' % ('id', w1, 'scope', w2, 'rule', 'since', 'in the person\'s words')]
    for it in items:
        rt = rule_text(it['rule'])
        L.append('%4d  %-*s  %-*s  %-10s  %s' % (it['id'], w1, it['scope'], w2, rt if len(rt) <= w2 else rt[:w2 - 1] + '…', str(it.get('date') or '')[:10], it['text']))
    return '\n'.join(L)


# ----------------------------------------------------------------------------------------------- one project file
class ProjectFile(object):
    """One JSON file of a project: what it holds, what is proposed, and how to write it back the way it was written."""

    def __init__(self, project, rel):
        self.rel, self.path = rel, os.path.normpath(os.path.join(project, rel))
        self.exists, self.error, self.bom, self.text, self.orig = os.path.isfile(self.path), None, False, '', {}
        if os.path.isdir(self.path):
            self.error = 'is a folder, not a file'
        elif self.exists:
            try:
                with open(self.path, 'rb') as f:
                    raw = f.read()
                self.bom = raw.startswith(b'\xef\xbb\xbf')
                self.text = raw.decode('utf-8-sig')
                self.orig = json.loads(self.text)
                if not isinstance(self.orig, dict):
                    self.error, self.orig = 'is not a JSON object', {}
            except (OSError, ValueError) as e:
                self.error, self.orig = 'cannot be read as JSON (%s)' % _why(e), {}
        self.obj = copy.deepcopy(self.orig)

    def want(self, obj, key, typ, what):
        """A value that is present must have the shape the tools read. Returns it (or None) and records what is wrong."""
        v = obj.get(key) if isinstance(obj, dict) else None
        if v is not None and not isinstance(v, typ) and not self.error:
            self.error = 'has a "%s" that is not %s' % (what, 'an object' if typ is dict else 'a list')
        return v if isinstance(v, typ) else None

    @property
    def changed(self):
        return not self.error and self.obj != self.orig

    def _dump(self, obj):
        m = re.search(r'\n([ \t]+)"', self.text)
        indent = (m.group(1) if '\t' in m.group(1) else len(m.group(1))) if m else 1
        return json.dumps(obj, indent=indent, ensure_ascii=False)

    def diff(self):
        """Unified diff of the proposal, both sides written one value per line so that only real changes show."""
        if not self.changed:
            return []
        old = self._dump(self.orig).split('\n') if self.exists else []
        return list(difflib.unified_diff(old, self._dump(self.obj).split('\n'), self.rel if self.exists else self.rel + ' (not there yet)',
                                         self.rel + (' (proposed)' if self.exists else ' (new file)'), n=2, lineterm=''))

    def reflows(self):
        """True when writing will also re-lay the file out (it holds values written on one line)."""
        return self.exists and not self.error and self.text.replace('\r\n', '\n').strip() != self._dump(self.orig)

    def write(self):
        nl = '\r\n' if '\r\n' in self.text else '\n'
        body = self._dump(self.obj).replace('\n', nl) + (nl if (not self.exists or self.text.endswith('\n')) else '')
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.tmp'
        try:
            with open(tmp, 'wb') as f:
                f.write((b'\xef\xbb\xbf' if self.bom else b'') + body.encode('utf-8'))
            os.replace(tmp, self.path)
        except OSError:
            if os.path.exists(tmp):
                os.remove(tmp)
            raise


def _has(lst, value):
    return any(isinstance(x, str) and norm_text(x).lower() == norm_text(value).lower() for x in lst or [])


def _show(v):
    return json.dumps(v, ensure_ascii=False)


# ----------------------------------------------------------------------------------------------- apply
def brief_answers(project, qa_doc):
    """The film.json keys BRIEF.md answers, as tools/brief.py --seed-film would write them: ({key: value}, file name).
    ({}, None) when the project has no brief, the brief answers none of them, or brief.py is not beside this file.
    A brief that answers some of the five labels and not all of them gets no labels object from brief.py; its answers
    are returned under 'labels_some', because the labels are still the brief's to decide."""
    rel = qa_doc.get('brief') if isinstance(qa_doc.get('brief'), str) and qa_doc['brief'].strip() else 'BRIEF.md'
    path = os.path.join(project, rel)
    if not os.path.isfile(path) or not os.path.exists(os.path.join(HERE, 'brief.py')):
        return {}, None
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import brief as BR
        with open(path, encoding='utf-8') as f:
            parsed = BR.parse(f.read())
        seeded = BR.seed_film(parsed, {})[0]
    except Exception:
        return {}, None
    got = {k: seeded[k] for k in ('register', 'product_camera', 'labels', 'destination') if k in seeded}
    lab = parsed['fields'].get('labels') if isinstance(parsed, dict) and isinstance(parsed.get('fields'), dict) else None
    if 'labels' not in got and isinstance(lab, dict):
        some = {k: v for k, v in lab.items() if v not in (None, '')}
        if any(k in some for k in LABEL_KEYS):
            got['labels_some'] = some
    return got, (rel if got else None)


def plan(doc, project, customers=(), replace=False):
    """What the standing rules would do to this project. Returns {rows, files, text_only, warnings, errors, scopes,
    brief}. Nothing is written here."""
    project = os.path.abspath(project)
    film = ProjectFile(project, 'film.json')
    if not film.exists:
        raise Usage('there is no film.json in %s: apply works on a film project (--project DIR)' % tidy(project))
    qa = ProjectFile(project, 'qa.json')
    g = film.orig.get('glossary')
    grel = g.strip().replace('\\', '/') if isinstance(g, str) and g.strip() else 'glossary.json'
    gl = ProjectFile(project, grel)
    gl_outside = not os.path.normcase(gl.path).startswith(os.path.normcase(project) + os.sep)
    if not gl_outside:
        gl.rel = os.path.relpath(gl.path, project).replace('\\', '/')        # the path as the project sees it, without dots
    brief, brief_rel = brief_answers(project, qa.orig)
    bl = brief.get('labels') if isinstance(brief.get('labels'), dict) else None
    bsome = brief.get('labels_some') if bl is None and isinstance(brief.get('labels_some'), dict) else None     # some of the five, not all
    out = {'project': project, 'rows': [], 'text_only': [], 'warnings': [], 'errors': [], 'files': [film, qa, gl], 'brief': brief_rel, 'replace': bool(replace)}

    # which items are in scope: all, the film's register, and the customers named on the command line
    cust = ['customer:' + c.split(':', 1)[-1] for c in customers]
    base = [it for it in doc['items'] if in_scope(it, cust)]
    # the film's register: the brief's answer, else film.json's (unless --replace lets a standing rule take its place),
    # else a standing rule's, else the register a film has when nothing says otherwise
    cand = sorted((it for it in base if it['rule'] and it['rule']['kind'] == 'register'), key=lambda it: (SCOPE_RANK[it['scope'].split(':')[0]], it['id']))
    reg = str(brief.get('register') or '').strip().lower()
    if reg not in REGISTERS:
        reg = str(film.orig.get('register') or '').strip().lower()
        if reg not in REGISTERS or (replace and cand):
            reg = cand[-1]['rule']['value'] if cand else (reg if reg in REGISTERS else 'product')
    scopes = ['all', 'register:' + reg] + cust
    out['scopes'] = scopes
    items = sorted((it for it in doc['items'] if in_scope(it, scopes)), key=lambda it: it['id'])
    out['text_only'] = [it for it in items if not it['rule']]
    ruled = [it for it in items if it['rule']]
    out['warnings'] += ['item %d has a %s this version cannot read; it is treated as words only' % (it['id'], ' and a '.join(sorted(it['unread'])))
                        for it in items if it.get('unread')]

    # one value per key: the narrowest scope decides, then the newest item
    rank = lambda it: (SCOPE_RANK[it['scope'].split(':')[0]], it['id'])
    winner = {}
    for it in ruled:
        for key in rule_keys(it['rule']):
            if key not in winner or rank(it) > rank(winner[key]):
                winner[key] = it

    # the shapes the tools read; a value of another shape stops every change to that file
    qa.want(qa.obj, 'banned_phrases', list, 'banned_phrases')
    qa.want(qa.obj, 'required_phrases', list, 'required_phrases')
    nar = qa.want(qa.obj, 'narration', dict, 'narration')
    if nar is not None:
        qa.want(nar, 'budgets', dict, 'narration.budgets')
    labels = film.want(film.obj, 'labels', dict, 'labels')
    film.want(film.obj, 'captions', dict, 'captions')
    if labels is not None:
        film.want(labels, 'forbid', list, 'labels.forbid')
    gl.want(gl.obj, 'terms', list, 'terms')
    gl.want(gl.obj, 'spoken', dict, 'spoken')
    gl.want(gl.obj, 'retired', list, 'retired')
    for f in (film, qa, gl):
        if f.error:
            out['errors'].append('%s %s' % (f.rel, f.error))

    label_rules = {k: winner['film.json labels.' + k] for k in LABEL_KEYS if 'film.json labels.' + k in winner}
    make_labels = bl is None and not bsome and not film.error and film.obj.get('labels') is None and len(label_rules) == len(LABEL_KEYS)
    if make_labels:
        labels = film.obj['labels'] = {k: label_rules[k]['rule']['value']['value'] for k in LABEL_KEYS}
        labels['forbid'] = list(FORBID_DEFAULT)

    def under(holder, key, empty):
        """The list or map under a key, made when the project has none. Later items see what earlier ones added."""
        if holder.get(key) is None:
            holder[key] = empty
        return holder[key]

    def alike(a, b, fold=False):
        return (str(a).strip().lower() == str(b).strip().lower()) if fold and isinstance(a, str) and isinstance(b, str) else (a == b and type(a) is type(b))

    def scalar(holder, key, value, where, fold=False):
        """Propose one value where the project has none; keep the project's own value where it has one (--replace: take
        the standing rule instead)."""
        cur = holder.get(key)
        if cur is None:
            holder[key] = value
            return 'add', '%s: %s' % (where, _show(value))
        if alike(cur, value, fold):
            return 'same', '%s is already %s' % (where, _show(cur))
        if replace:
            holder[key] = value
            return 'set', '%s: %s -> %s' % (where, _show(cur), _show(value))
        return 'kept', '%s is %s: the film\'s own answer stays' % (where, _show(cur))

    by_brief = [False]

    def briefed(answer, value, key, fold=False):
        """A key BRIEF.md answers is the brief tool's to write: say whether the standing rule agrees, and change nothing."""
        by_brief[0] = True
        if alike(answer, value, fold):
            return 'same', '%s answers %s %s, as the rule says' % (brief_rel, key, _show(answer))
        return 'kept', '%s answers %s %s: the brief decides for this film' % (brief_rel, key, _show(answer))

    def one(it):
        kind, v = it['rule']['kind'], it['rule']['value']
        lost = [(key, w) for key, w in ((k, winner[k]) for k in rule_keys(it['rule'])) if w is not it]
        if lost and len(lost) == len(rule_keys(it['rule'])) and kind != 'term':
            w = lost[0][1]
            return 'covered', 'item %d (scope %s) decides %s' % (w['id'], w['scope'], lost[0][0])
        target = {'ban': qa, 'require': qa, 'budget': qa, 'term': gl, 'spoken': gl, 'retire': gl}.get(kind, film)
        if target.error:
            return 'held', '%s %s' % (target.rel, target.error)
        if target is gl and gl_outside:
            return 'held', 'the glossary film.json names (%s) is outside the project: add it there by hand' % grel
        if kind in ('ban', 'require'):
            key, okey = ('banned_phrases', 'required_phrases') if kind == 'ban' else ('required_phrases', 'banned_phrases')
            if _has(qa.obj.get(key), v):
                return 'same', 'qa.json %s already has it' % key
            if _has(qa.obj.get(okey), v):
                return 'kept', 'qa.json %s has this phrase: the film\'s own list stays' % okey
            under(qa.obj, key, []).append(v)
            return 'add', 'qa.json %s + %s' % (key, _show(v))
        if kind == 'budget':
            return scalar(under(under(qa.obj, 'narration', {}), 'budgets', {}), v['device'], v['n'], 'qa.json narration.budgets.%s' % v['device'])
        if kind == 'retire':
            if _has(gl.obj.get('retired'), v):
                return 'same', '%s retired already has it' % gl.rel
            under(gl.obj, 'retired', []).append(v)
            return 'add', '%s retired + %s' % (gl.rel, _show(v))
        if kind == 'spoken':
            hit = next((k for k in gl.obj.get('spoken') or {} if isinstance(k, str) and k.lower() == v['written'].lower()), None)
            if hit is None:
                under(gl.obj, 'spoken', {})[v['written']] = v['spoken']
                return 'add', '%s spoken.%s: %s' % (gl.rel, v['written'], _show(v['spoken']))
            return scalar(gl.obj['spoken'], hit, v['spoken'], '%s spoken.%s' % (gl.rel, hit))
        if kind == 'term':
            cur = next((t for t in gl.obj.get('terms') or [] if isinstance(t, dict) and norm_text(t.get('name')).lower() == v['name'].lower()), None)
            lst = under(gl.obj, 'terms', []) if cur is None else None
            if cur is None:
                lst.append({f: (list(v[f]) if f in TERM_LIST else v[f]) for f in TERM_ORDER if f in v and (f == 'name' or f in TERM_LIST
                                                                                                           or winner.get('glossary terms.%s.%s' % (v['name'].lower(), f)) is it)})
                return 'add', '%s terms + %s' % (gl.rel, _show(v['name']))
            added, kept = [], []
            for f in TERM_TEXT:
                if f in v and winner.get('glossary terms.%s.%s' % (v['name'].lower(), f)) is it:
                    st, _ = scalar(cur, f, v[f], f)
                    (added if st in ('add', 'set') else kept if st == 'kept' else []).append(f)
            allowed = [norm_text(cur.get('short')).lower()] + [norm_text(x).lower() for x in (cur.get('after_first') if isinstance(cur.get('after_first'), list) else [])]
            for f in TERM_LIST:
                have = cur.get(f)
                have = [have] if isinstance(have, str) else list(have) if isinstance(have, list) else []
                new = [x for x in v.get(f, []) if not _has(have, x)]
                if f == 'never':
                    kept += ['never "%s" (the film uses it as a short form)' % x for x in new if x.lower() in allowed]
                    new = [x for x in new if x.lower() not in allowed]
                if new:
                    cur[f] = have + new
                    added.append('%s + %s' % (f, ', '.join(new)))
            name = _show(cur.get('name'))
            if added:
                return 'add', '%s term %s: %s%s' % (gl.rel, name, '; '.join(added), ('; kept as the film has it: ' + ', '.join(kept)) if kept else '')
            if kept:
                return 'kept', '%s term %s keeps its own %s' % (gl.rel, name, ', '.join(kept))
            return 'same', '%s term %s already says so' % (gl.rel, name)
        if kind == 'camera':
            if 'product_camera' in brief:
                return briefed(brief['product_camera'], v, 'product_camera', fold=True)
            return scalar(film.obj, 'product_camera', v, 'film.json product_camera', fold=True)
        if kind == 'register':
            if 'register' in brief:
                return briefed(brief['register'], v, 'register', fold=True)
            return scalar(film.obj, 'register', v, 'film.json register', fold=True)
        if kind == 'captions':
            burn = v == 'burn'
            caps = film.obj.get('captions')
            if burn and (caps is None or caps.get('burn') is None):
                return 'same', 'film.json has no captions.burn, and burning is what a build does then'
            return scalar(under(film.obj, 'captions', {}), 'burn', burn, 'film.json captions.burn')
        if kind == 'music':
            bed = film.obj.get('bed')
            return ('same', 'film.json names no music bed') if not bed else ('kept', 'film.json bed is %s: the film has a music bed, and it is not removed' % _show(bed))
        if kind == 'label':
            if bl is not None:
                return briefed(bl.get(v['key']), v['value'], 'labels.%s' % v['key'])
            if bsome:                                           # the brief answers some of the five: the labels are the brief's to finish
                if v['key'] in bsome:
                    return briefed(bsome[v['key']], v['value'], 'labels.%s' % v['key'])
                by_brief[0] = True
                return 'held', ('%s answers some of the five label questions and not labels.%s: the brief decides the labels. Answer it there, then run '
                                'python tools/brief.py %s --seed-film --write' % (brief_rel, v['key'], brief_rel))
            if make_labels:
                return 'add', 'film.json labels.%s: %s (a complete labels object, written from five standing answers)' % (v['key'], _show(v['value']))
            if labels is None:
                missing = [k for k in LABEL_KEYS if k not in label_rules]
                return 'held', ('film.json has no labels object and your standing rules answer %d of the %d label questions (not %s). A partial object is '
                                'never written: answer them in BRIEF.md and run python tools/brief.py BRIEF.md --seed-film --write'
                                % (len(label_rules), len(LABEL_KEYS), ', '.join(missing)))
            return scalar(labels, v['key'], v['value'], 'film.json labels.%s' % v['key'])
        if kind == 'tag_ban':
            if bl is not None or bsome:
                said = (bl if bl is not None else bsome).get('forbid')
                said = [x for x in said if isinstance(x, str)] if isinstance(said, list) else None
                if _has(said, v):
                    return 'same', '%s already forbids it' % brief_rel
                by_brief[0] = True
                return 'held', ('%s decides the labels and their forbidden words: under `labels:` there, write `forbid: [%s]`, then run '
                                'python tools/brief.py %s --seed-film --write' % (brief_rel, ', '.join(list(said or FORBID_DEFAULT) + [v]), brief_rel))
            if labels is None:
                return 'held', 'film.json has no labels object, so there is no forbid list to add to (the label answers come from BRIEF.md)'
            own = labels.get('forbid')                          # with no list of its own a film is held to the four default words
            lst = own if own is not None else list(FORBID_DEFAULT)
            if _has(lst, v):
                return 'same', 'film.json labels.forbid already has it' if own is not None else 'it is one of the default forbidden label words'
            lst.append(v)
            labels['forbid'] = lst
            idle = '' if labels.get('rebuilt_interface') is False else ' (the list is read only while labels.rebuilt_interface is false)'
            return 'add', 'film.json labels.forbid + %s%s' % (_show(v), idle)
        return 'held', 'this version does not know the rule kind "%s"' % kind

    for it in ruled:
        by_brief[0] = False
        state, detail = one(it)
        out['rows'].append({'id': it['id'], 'kind': it['rule']['kind'], 'rule': rule_text(it['rule']), 'scope': it['scope'], 'state': state,
                            'detail': detail, 'target': _target(it['rule'], gl.rel), 'brief': by_brief[0]})
    mine = any(r['target'] == 'film.json labels.rebuilt_interface' and r['state'] in ('add', 'set') for r in out['rows'])
    if mine and labels is not None and labels.get('rebuilt_interface') is False \
            and str(brief.get('destination') or film.orig.get('destination') or '').lower() == 'public':
        out['warnings'].append('this film is public and a standing rule sets labels.rebuilt_interface to false: for a public film a visible '
                               'label on a rebuilt interface is the recommendation, and the release check will ask')
    if qa.changed and qa.orig.get('narration') is None and isinstance(qa.obj.get('narration'), dict):
        out['warnings'].append('qa.json gets its first "narration" block: with it the four narration rows of QA check this film\'s script '
                               '(without the block they are skipped)')
    if qa.changed:
        out['warnings'].append('qa.json travels in a share pack made with --with-source: keep a name that must stay private in a glossary term, not in a banned phrase')
    return out


def _target(rule, glossary_rel='glossary.json'):
    """The project key a rule stands for, with no value in it."""
    k, v = rule['kind'], rule['value']
    return {'ban': 'qa.json banned_phrases', 'require': 'qa.json required_phrases', 'retire': glossary_rel + ' retired', 'term': glossary_rel + ' terms',
            'spoken': glossary_rel + ' spoken', 'camera': 'film.json product_camera', 'register': 'film.json register', 'tag_ban': 'film.json labels.forbid',
            'captions': 'film.json captions.burn', 'music': 'film.json bed'}.get(k) or \
        ('qa.json narration.budgets.' + v['device'] if k == 'budget' else 'film.json labels.' + v['key'])


def skill_folder(project):
    """The plugin's own skill folder when `project` is inside one (a template, a sample), else None."""
    d = os.path.abspath(project)
    while True:
        if os.path.isfile(os.path.join(d, 'SKILL.md')) and os.path.isdir(os.path.join(d, 'scripts', 'film')):
            return d
        nd = os.path.dirname(d)
        if nd == d or (_STOP_AT and os.path.normcase(d) == os.path.normcase(_STOP_AT)):
            return None
        d = nd


def write(P, now=None):
    """Write the proposed files and the record of what is in effect. Refuses while a project file cannot be read, and
    refuses a folder that belongs to the plugin itself: its templates are public, the rules are private."""
    if P['errors']:
        raise Refused('nothing was written: ' + '; '.join(P['errors']))
    inside = skill_folder(P['project'])
    if inside:
        raise Refused('%s is inside the plugin\'s own skill folder (%s). Its templates and samples are public and standing rules are private: '
                      'apply them to a film project' % (tidy(P['project']), tidy(inside)))
    done = []
    for f in P['files']:
        if f.changed:
            try:
                f.write()
            except OSError as e:
                raise Refused('%s could not be written (%s)%s' % (f.rel, e.strerror or type(e).__name__,
                                                                 ('; already written: ' + ', '.join(done)) if done else '; nothing was written'))
            done.append(f.rel)
    rec = {'written': (now or datetime.datetime.now()).isoformat(timespec='seconds'), 'scopes': P['scopes'], 'by': 'tools/prefs.py',
           'in_effect': [], 'overridden': [], 'held': [], 'text_only': len(P['text_only'])}
    for r in P['rows']:
        slot = {'add': 'in_effect', 'set': 'in_effect', 'same': 'in_effect', 'kept': 'overridden', 'held': 'held'}.get(r['state'])
        if slot:
            rec[slot].append({'id': r['id'], 'kind': r['kind'], 'target': r['target']})
    path = os.path.join(P['project'], RECORD.replace('/', os.sep))
    if P['rows'] or P['text_only'] or os.path.exists(path):     # a person with no rule in scope leaves no trace in the project
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                json.dump(rec, fh, indent=1, ensure_ascii=False)
                fh.write('\n')
        except OSError as e:
            raise Refused('%s could not be written (%s); the project files were written: %s' % (RECORD, e.strerror or type(e).__name__, ', '.join(done) or 'none needed a change'))
    return done


def delivery_lines(project, level=2):
    """Markdown lines for delivery notes: how many standing rules are in effect, overridden or held in this project.
    Ids, kinds and keys only. [] when no rule was ever applied here."""
    try:
        with open(os.path.join(project, RECORD.replace('/', os.sep)), encoding='utf-8') as f:
            rec = json.load(f)
    except (OSError, ValueError):
        return []
    if not isinstance(rec, dict):
        return []

    def cell(rows, with_key=False):
        rows = [r for r in rows or [] if isinstance(r, dict)]
        if not rows:
            return 'none'
        kinds = {}
        for r in rows:
            kinds[str(r.get('kind'))] = kinds.get(str(r.get('kind')), 0) + 1
        s = '%d: %s' % (len(rows), ', '.join('%s (%d)' % (k, n) for k, n in sorted(kinds.items())))
        return s + ('; ' + ', '.join(sorted({'`%s`' % r.get('target') for r in rows})) if with_key else '')
    esc = lambda s: str(s).replace('|', '/')
    return ['#' * level + ' Standing preferences', '',
            'The maker\'s standing rules as applied to this project on %s (tools/prefs.py). The rules themselves are private and are not in this pack.'
            % str(rec.get('written') or '')[:10], '', '| | |', '|---|---|',
            '| in effect | %s |' % esc(cell(rec.get('in_effect'))),
            '| overridden by this film | %s |' % esc(cell(rec.get('overridden'), True)),
            '| not applied | %s |' % esc(cell(rec.get('held'), True)),
            '| followed by hand | %d rule%s with no key |' % (int(rec.get('text_only') or 0), '' if rec.get('text_only') == 1 else 's')]


def report(P, written=None):
    """The proposal as text: one line per item, then the diff of each file."""
    tag = ('add', 'set', 'same', 'kept', 'held', 'covered')
    L = ['prefs apply  %s   scope: %s%s' % (tidy(P['project']), ', '.join(P['scopes']), ('   brief: ' + P['brief']) if P.get('brief') else '')]
    if not P['rows'] and not P['text_only']:
        L.append('  no standing preference is in scope: nothing to apply')
    if P['rows']:
        w = min(44, max(len(r['rule']) for r in P['rows']))
        L.append('  %4s  %-*s  %-7s  %s' % ('item', w, 'rule', 'result', 'what'))
        for r in P['rows']:
            L.append('  %4d  %-*s  %-7s  %s' % (r['id'], w, r['rule'] if len(r['rule']) <= w else r['rule'][:w - 1] + '…', r['state'], r['detail']))
    if P['text_only']:
        L.append('  rules with no key, for the film\'s maker to follow:')
        L += ['  %4d  %s' % (it['id'], it['text']) for it in P['text_only']]
    for e in P['errors']:
        L.append('  FAIL  %s: fix the file first; nothing is written while it cannot be read' % e)
    for w_ in P['warnings']:
        L.append('  warn: ' + w_)
    changed = [f for f in P['files'] if f.changed]
    for f in changed:
        L += [''] + f.diff()
        if f.reflows():
            L.append('  note: %s holds values written on one line; writing lays it out one value per line' % f.rel)
    n = {s: sum(1 for r in P['rows'] if r['state'] == s) for s in tag}
    L.append('')
    counts = '%d to add, %s%d already so, %d kept as the film has it, %d held, %d covered by a narrower rule' % (
        n['add'], ('%d to replace, ' % n['set']) if n['set'] else '', n['same'], n['kept'], n['held'], n['covered'])
    if not P.get('replace') and any(r['state'] == 'kept' and not r.get('brief') and r['kind'] not in ('music', 'ban', 'require') for r in P['rows']):
        counts += ' (--replace takes the standing rule where the brief does not decide)'
    if written is not None:
        L.append('%s. Written: %s%s' % (counts, ', '.join(written) or 'no project file needed a change',
                                        ('. Record: ' + RECORD) if (P['rows'] or P['text_only']) else ''))
    elif P['errors']:
        L.append('%s. Nothing can be written until the file above is repaired' % counts)
    elif changed:
        L.append('%s. Nothing is written yet: run again with --write' % counts)
    else:
        L.append('%s. No project file needs a change' % counts)
    return '\n'.join(L)


# ----------------------------------------------------------------------------------------------- CLI
def main(argv=None, env=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--selftest' in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog='prefs.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('list'); p.add_argument('--scope', action='append', default=[]); p.add_argument('--json', action='store_true')
    p = sub.add_parser('add'); p.add_argument('text', nargs='+'); p.add_argument('--scope', default='all'); p.add_argument('--rule')
    p = sub.add_parser('remove'); p.add_argument('id')
    p = sub.add_parser('apply'); p.add_argument('--project', default=None); p.add_argument('--scope', action='append', default=[])
    p.add_argument('--replace', action='store_true'); p.add_argument('--write', action='store_true'); p.add_argument('--json', action='store_true')
    sub.add_parser('path')
    ns = ap.parse_args(argv)
    if not ns.cmd:
        ap.print_help(); return 2
    path = prefs_path(env)
    try:
        if ns.cmd == 'path':
            print(path); return 0
        doc = load(path)
        if ns.cmd == 'list':
            scopes = [parse_scope(s) for s in ns.scope]
            items = [it for it in doc['items'] if not scopes or in_scope(it, scopes)]
            where = shared_place(path) if os.path.exists(path) else None
            if ns.json:
                print(json.dumps({'file': tidy(path), 'items': items, 'warning': ('the file is inside a %s' % where[0]) if where else None}, indent=1, ensure_ascii=False))
                return 0
            if not doc['items']:
                print('no standing preferences yet (%s)\n  add one: python tools/prefs.py add "<the rule, in your own words>" [--rule kind=value]' % tidy(path))
                return 0
            print('standing preferences  %s  (%d of %d item%s%s)' % (tidy(path), len(items), len(doc['items']), '' if len(doc['items']) == 1 else 's',
                                                                   (', scope ' + ', '.join(['all'] + [s for s in scopes if s != 'all'])) if scopes else ''))
            print(table(items) if items else '  none in this scope')
            for it in items:
                if it.get('unread'):
                    print('  warn: item %d has a %s this version cannot read (the file was edited by hand?). It is kept as written and treated as words only; '
                          'add the rule again with --rule to give it a key' % (it['id'], ' and a '.join(sorted(it['unread']))))
            if where:
                print('  warn: this file is inside a %s (%s). Move it out, or set %s to a file outside it' % (
                    'film project' if where[0] == 'project' else 'git repository', tidy(where[1]), ENV_VAR))
            return 0
        if ns.cmd == 'add':
            rule = parse_rule(ns.rule) if ns.rule else None
            item, msg, changed = add(doc, ' '.join(ns.text), ns.scope, rule)
            if changed:
                save(path, doc)
            print(msg)
            return 0
        if ns.cmd == 'remove':
            if not re.fullmatch(r'\d+', ns.id):
                raise Usage('remove takes the id that list shows, a number')
            it = remove(doc, int(ns.id))
            save(path, doc)
            print('removed item %d: %s' % (it['id'], it['text']))
            return 0
        if ns.cmd == 'apply':
            project = os.path.abspath(ns.project or os.getcwd())
            cust = []
            for s in ns.scope:
                s = parse_scope(s)
                if s.startswith('register:'):
                    raise Usage('apply reads the register from the film (film.json "register"); --scope names a customer here: --scope customer:<slug>')
                if s != 'all':
                    cust.append(s)
            P = plan(doc, project, cust, replace=ns.replace)
            written = write(P) if ns.write else None
            if ns.json:
                print(json.dumps({'project': tidy(P['project']), 'scopes': P['scopes'], 'brief': P['brief'], 'rows': P['rows'], 'warnings': P['warnings'], 'errors': P['errors'],
                                  'text_only': [{'id': it['id'], 'text': it['text'], 'scope': it['scope']} for it in P['text_only']],
                                  'files': [{'file': f.rel, 'changed': f.changed, 'new': f.changed and not f.exists} for f in P['files']],
                                  'written': written}, indent=1, ensure_ascii=False))
            else:
                print(report(P, written))
            return 1 if P['errors'] else 0
    except Usage as e:
        print('prefs.py: %s' % e, file=sys.stderr); return 2
    except Refused as e:
        print('REFUSED: %s' % e, file=sys.stderr); return 1
    return 2


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """Synthetic rules and projects in a temporary folder that is deleted afterwards. The person's own file is never
    opened: every call names a file inside that folder."""
    import contextlib, hashlib, io, shutil, tempfile, time
    t0 = time.time()
    ok = [True]

    def t(cond, label, detail=''):
        ok[0] = ok[0] and bool(cond)
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:260]) if detail and not cond else ''))

    def bad(fn, *a, **kw):
        try:
            fn(*a, **kw)
        except (Usage, Refused) as e:
            return '%s: %s' % (type(e).__name__, e)
        return ''

    def tree(root):
        h = hashlib.sha256()
        for r, dirs, files in os.walk(root):
            dirs.sort()
            for f in sorted(files):
                p = os.path.join(r, f)
                h.update(os.path.relpath(p, root).replace('\\', '/').encode('utf-8'))
                with open(p, 'rb') as fh:
                    h.update(fh.read())
        return h.hexdigest()

    def put(root, rel, data):
        p = os.path.join(root, rel.replace('/', os.sep)); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='') as fh:
            fh.write(data if isinstance(data, str) else json.dumps(data, indent=1, ensure_ascii=False))
        return p

    def J(root, rel):
        with open(os.path.join(root, rel.replace('/', os.sep)), encoding='utf-8') as fh:
            return json.load(fh)

    global _STOP_AT
    td = tempfile.mkdtemp(prefix='prefs_selftest_')
    _STOP_AT = td
    cwd0 = os.getcwd()
    try:
        home = os.path.join(td, 'home', '.config', FOLDER, FILE_NAME)
        env = {ENV_VAR: home}

        def cli(*args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                try:
                    rc = main(list(args), env)
                except SystemExit as e:                          # argparse: a usage error
                    rc = e.code
            return rc, buf.getvalue()

        # ---- where the file lives
        t(prefs_path({}).replace('\\', '/').endswith('/.config/%s/%s' % (FOLDER, FILE_NAME))
          and prefs_path({'XDG_CONFIG_HOME': os.path.join(td, 'xdg')}) == os.path.join(td, 'xdg', FOLDER, FILE_NAME) and prefs_path(env) == home,
          'the file: ~/.config/%s/%s, $XDG_CONFIG_HOME when set, or the file %s names' % (FOLDER, FILE_NAME, ENV_VAR))
        rc, out = cli('list')
        t(rc == 0 and 'no standing preferences yet' in out and not os.path.exists(os.path.dirname(home)), 'list with no file says so, exits 0 and creates nothing')
        W = os.path.join(td, 'workdir')                          # add, list and remove run from inside a film project and must leave it alone
        put(W, 'film.json', {'name': 'film'}); put(W, 'qa.json', {'banned_phrases': []}); put(W, 'BRIEF.md', '---\nname: film\n---\n')
        hw = tree(W)
        os.chdir(W)

        # ---- rule kinds: values that must parse, and values that must not
        good = {'ban=single pane of glass': {'kind': 'ban', 'value': 'single pane of glass'},
                'require=Acme is fictional, and so is its data.': {'kind': 'require', 'value': 'Acme is fictional, and so is its data.'},
                'budget=slogan=0': {'kind': 'budget', 'value': {'device': 'slogan', 'n': 0}},
                'term=Acme Data Cloud; never=ADC, Acme DC; short=Data Cloud; after_first=the platform':
                    {'kind': 'term', 'value': {'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'after_first': ['the platform'], 'never': ['ADC', 'Acme DC']}},
                'term={"name": "Acme Console", "never": ["AC"]}': {'kind': 'term', 'value': {'name': 'Acme Console', 'never': ['AC']}},
                'term=Acme Rail; never=AR; never=Acme R': {'kind': 'term', 'value': {'name': 'Acme Rail', 'never': ['AR', 'Acme R']}},
                'spoken=SQL -> S Q L': {'kind': 'spoken', 'value': {'written': 'SQL', 'spoken': 'S Q L'}},
                'retire=instantly': {'kind': 'retire', 'value': 'instantly'}, 'camera=Locked': {'kind': 'camera', 'value': 'locked'},
                'register=boardroom': {'kind': 'register', 'value': 'boardroom'},
                'label=rebuilt_interface=false': {'kind': 'label', 'value': {'key': 'rebuilt_interface', 'value': False}},
                'label=synthetic_data=Fictional company · synthetic data': {'kind': 'label', 'value': {'key': 'synthetic_data', 'value': 'Fictional company · synthetic data'}},
                'label=time_lapse=yes': {'kind': 'label', 'value': {'key': 'time_lapse', 'value': True}},
                'tag_ban=prototype': {'kind': 'tag_ban', 'value': 'prototype'}, 'captions=sidecar': {'kind': 'captions', 'value': 'sidecar'},
                'music=none': {'kind': 'music', 'value': 'none'}}
        wrong = [r for r, want in good.items() if parse_rule(r) != want]
        t(not wrong and {parse_rule(r)['kind'] for r in good} == set(KINDS), 'every rule kind parses to its stored form (%d forms, %d kinds)' % (len(good), len(KINDS)), wrong)
        t(all(parse_rule(rule_text(parse_rule(r))) == parse_rule(r) for r in good), 'a rule printed by list reads back as the same rule')
        refused = ['camera=handheld', 'register=loud', 'budget=slogans=0', 'budget=slogan=few', 'label=draft=maybe', 'label=synthetic_data=true', 'label=colour=red',
                   'music=loud', 'captions=big', 'spoken=SQL', 'term=; never=ADC', 'term=Acme Data Cloud; never=acme data cloud', 'term=Acme; colour=red',
                   'term=Acme Data Cloud; short=ADC; never=ADC', 'term=Acme Data Cloud; short=Data Cloud; short=the Cloud', 'tag_ban=one two three', 'zoom=never',
                   'ban=', 'camera']
        missed = [r for r in refused if not bad(parse_rule, r).startswith('Usage')]
        t(not missed, 'a value outside the allowed ones is a usage error (%d forms); a never form written twice is one list, a short form written twice is refused'
          % len(refused), missed)
        t(parse_scope('customer:Acme Air') == 'customer:acme-air' and parse_scope(' Customer: ACME_Air 2 ') == 'customer:acme-air-2'
          and parse_scope('customer:Åcme Über') == parse_scope('customer:Åcme Über') == 'customer:åcme-über'
          and parse_scope('customer:架空航空') == 'customer:架空航空'
          and bad(parse_scope, 'customer: - ').startswith('Usage'), 'a customer scope is a slug of letters and digits in any script; a name with none of them is a usage error')

        # ---- add, list, remove; duplicates; contradictions
        codes = [cli('add', 'Say Acme Data Cloud in full; never ADC.', '--rule', 'term=Acme Data Cloud; never=ADC; short=Data Cloud')[0],
                 cli('add', 'Product screens are shown whole, with no zoom.', '--rule', 'camera=locked')[0],
                 cli('add', 'Never the phrase single pane of glass.', '--rule', 'ban=single pane of glass')[0],
                 cli('add', 'Quiet motion only in a boardroom film.', '--scope', 'register:boardroom')[0],
                 cli('add', 'No slogans at all in a boardroom film.', '--scope', 'register:boardroom', '--rule', 'budget=slogan=0')[0],
                 cli('add', 'Acme Air films are boardroom films.', '--scope', 'customer:Acme Air', '--rule', 'register=boardroom')[0],
                 cli('add', 'Acme Air wants the push-in.', '--scope', 'customer:acme-air', '--rule', 'camera=establish-push')[0]]
        doc = load(home)
        t(codes == [0] * 7 and [it['id'] for it in doc['items']] == [1, 2, 3, 4, 5, 6, 7] and doc['items'][5]['scope'] == 'customer:acme-air'
          and doc['items'][3]['rule'] is None and re.fullmatch(r'\d{4}-\d\d-\d\d', doc['items'][0]['date']), 'add: seven items, ids 1 to 7, a date, a scope, an optional rule')
        before = open(home, 'rb').read()
        rc1, o1 = cli('add', '  Product screens are shown whole,   with no zoom. ', '--rule', 'camera=locked')
        rc2, o2 = cli('add', 'Lock the camera.', '--rule', 'camera=locked')
        rc3, o3 = cli('add', 'Quiet motion only in a boardroom film.', '--scope', 'register:boardroom')
        t((rc1, rc2, rc3) == (0, 0, 0) and 'already there (item 2)' in o1 and 'item 2 already carries camera=locked' in o2 and 'already there (item 4)' in o3
          and open(home, 'rb').read() == before, 'a duplicate (same words, or the same rule in the same scope) changes nothing: the file is byte-identical')
        rc, out = cli('add', 'Push in on product screens.', '--rule', 'camera=establish-push')
        rc_b, out_b = cli('add', 'We always say single pane of glass.', '--rule', 'require=single pane of glass')
        t(rc == 1 and 'item 2 already says camera=locked' in out and rc_b == 1 and 'both banned and required' in out_b and open(home, 'rb').read() == before,
          'a second value for one key in one scope, and a phrase both banned and required, are refused')
        rc, out = cli('add', 'Quiet motion only in a boardroom film.', '--scope', 'register:boardroom', '--rule', 'tag_ban=preview')
        t(rc == 0 and 'item 4 now carries tag_ban=preview' in out and len(load(home)['items']) == 7, 'the same words with a rule added later join the existing item')
        t(cli('add', 'x' * 501)[0] == 2 and cli('add', '   ')[0] == 2 and cli('add', 'ok', '--scope', 'team:blue')[0] == 2
          and cli('add', 'Boardroom films are boardroom films.', '--scope', 'register:boardroom', '--rule', 'register=boardroom')[0] == 2
          and cli('add', 'y' * 500, '--scope', 'customer:acme-rail')[0] == 0, 'add refuses 501 characters, empty words, an unknown scope and a register rule scoped to a register; 500 characters pass')
        rc, out = cli('list')
        t(rc == 0 and '(8 of 8 items)' in out and 'term=Acme Data Cloud; short=Data Cloud; never=ADC' in out and 'register:boardroom' in out, 'list shows every item with its scope and rule', out)
        ids = lambda o: [it['id'] for it in json.loads(o)['items']]
        t(ids(cli('list', '--json')[1]) == [1, 2, 3, 4, 5, 6, 7, 8] and ids(cli('list', '--scope', 'all', '--json')[1]) == [1, 2, 3]
          and ids(cli('list', '--scope', 'register:boardroom', '--json')[1]) == [1, 2, 3, 4, 5] and ids(cli('list', '--scope', 'customer:acme-air', '--json')[1]) == [1, 2, 3, 6, 7]
          and ids(cli('list', '--scope', 'register:showreel', '--json')[1]) == [1, 2, 3], 'scope filter: all; all + one register; all + one customer')
        rc, out = cli('remove', '8')
        rc2, out2 = cli('remove', '8')
        cli('add', 'A later rule.')
        t(rc == 0 and rc2 == 1 and 'there is no item 8' in out2 and [it['id'] for it in load(home)['items']][-1] == 9 and cli('remove', 'two')[0] == 2,
          'remove takes an id; a removed id is never given to a later item')
        cli('remove', '9')
        os.chdir(cwd0)
        t(tree(W) == hw and sorted(os.listdir(os.path.dirname(home))) == [FILE_NAME], 'add, list and remove, run from inside a film project, wrote nothing under it: '
          'the one file they touch is the rules file')

        # ---- never in a project or a repository
        repo = os.path.join(td, 'repo'); os.makedirs(os.path.join(repo, '.git')); os.makedirs(os.path.join(repo, 'cfg'))
        proj0 = os.path.join(td, 'film0'); put(proj0, 'film.json', {'name': 'film'})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            r1 = main(['add', 'A rule.'], {ENV_VAR: os.path.join(repo, 'cfg', 'p.json')})
            r2 = main(['add', 'A rule.'], {ENV_VAR: os.path.join(proj0, 'p.json')})
        t(r1 == 1 and r2 == 1 and 'inside a git repository' in buf.getvalue() and 'inside a film project' in buf.getvalue()
          and not os.path.exists(os.path.join(repo, 'cfg', 'p.json')) and not os.path.exists(os.path.join(proj0, 'p.json')),
          'a file inside a git repository or a film project is refused, and nothing is written there')
        put(repo, 'cfg/q.json', {'format': 1, 'next_id': 2, 'items': [{'id': 1, 'text': 'A rule.', 'date': '2026-01-05', 'scope': 'all', 'rule': None}]})
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            r3 = main(['list'], {ENV_VAR: os.path.join(repo, 'cfg', 'q.json')})
        t(r3 == 0 and 'warn: this file is inside a git repository' in buf.getvalue(), 'list still reads such a file and warns')
        put(td, 'broken.json', '{"items": [')
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            r4 = main(['add', 'A rule.'], {ENV_VAR: os.path.join(td, 'broken.json')})
        t(r4 == 1 and 'cannot be read as JSON' in buf.getvalue() and open(os.path.join(td, 'broken.json')).read() == '{"items": [', 'a file that cannot be read is refused, never replaced')
        os.makedirs(os.path.join(td, 'a folder.json'))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            r5 = main(['list'], {ENV_VAR: os.path.join(td, 'a folder.json')})
        t(r5 == 1 and 'cannot be read as JSON' in buf.getvalue() and '[Errno' not in buf.getvalue() and os.path.isdir(os.path.join(td, 'a folder.json')),
          'a path that is a folder is refused with the reason alone: the system\'s own message, which carries the full path, is not printed', buf.getvalue())
        hand = {'format': 1, 'next_id': 5, 'items': [
            {'id': 1, 'text': 'Lock the camera.', 'date': '2026-01-05', 'scope': 'all', 'rule': {'kind': 'camera', 'value': 'sideways'}},
            {'id': 2, 'text': 'No slogans.', 'date': '2026-01-05', 'scope': 'all', 'rule': {'kind': 'budget', 'value': {'device': 'slogan', 'n': 0}}},
            {'id': 3, 'text': 'For the blue team.', 'date': '2026-01-05', 'scope': 'team:blue', 'rule': {'kind': 'ban', 'value': 'synergy'}},
            {'id': 4, 'text': 'A label.', 'date': '2026-01-05', 'scope': 'all', 'rule': {'kind': 'label', 'value': {'key': 'draft', 'value': 'maybe'}}}]}
        put(td, 'hand.json', hand)
        dh = load(os.path.join(td, 'hand.json'))
        Ph = os.path.join(td, 'handfilm'); put(Ph, 'film.json', {'name': 'film'})
        rows_h = plan(dh, Ph)['rows']
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            main(['list'], {ENV_VAR: os.path.join(td, 'hand.json')}); main(['add', 'One more.'], {ENV_VAR: os.path.join(td, 'hand.json')})
        back = J(td, 'hand.json')['items']
        t([r['id'] for r in rows_h] == [2] and [it['rule'] for it in dh['items']][0] is None and dh['items'][2]['scope'] == 'unread' and buf.getvalue().count('warn: item') == 3
          and back[:4] == hand['items'] and back[4]['id'] == 5, 'a file edited by hand: a rule or a scope this tool cannot read is never applied, is named by list, and is written back as it was', (rows_h, back))
        t(all(valid_rule(parse_rule(r)) for r in good) and not valid_rule({'kind': 'term', 'value': {'name': 'Acme', 'never': 'AC'}}) and not valid_rule({'kind': 'zoom', 'value': 1}),
          'every rule this tool writes is one it reads back; a shape it would not write is not')
        put(td, 'odd.json', {'format': 1, 'next_id': 'soon', 'items': [{'id': 4, 'text': 'A rule.'}]})
        put(td, 'lossy.json', {'format': 1, 'items': [{'id': 1, 'text': 'A rule.'}, {'id': 2}]})
        put(td, 'twice.json', {'format': 1, 'items': [{'id': 1, 'text': 'A rule.'}, {'id': 1, 'text': 'Another.'}]})
        t(load(os.path.join(td, 'odd.json'))['next_id'] == 5 and 'entry 2 of "items"' in bad(load, os.path.join(td, 'lossy.json')) and 'carry the id 1' in bad(load, os.path.join(td, 'twice.json')),
          'a next_id that is not a number is worked out again; an entry that is not an item, or an id used twice, refuses the file rather than dropping anything')

        # ---- apply: a project that says nothing (5.2.6 style)
        FILM = {'name': 'film', 'scene': 'scenes/film.html', 'output': 'out/Acme_Monday_Film.mp4', 'fps': 30, 'bed': None,
                'captions': {'config': 'scenes/captions.json', 'burn': True}}
        QA = {'max_hold': 5.0, 'required_phrases': ['fictional'], 'banned_phrases': ['plain english', 'Single Pane of Glass'], 'motion': {'allow': [[26.55, 27.15]]}}
        A = os.path.join(td, 'acme')
        put(A, 'film.json', FILM); put(A, 'qa.json', json.dumps(QA, indent=1).replace('[\n   [\n    26.55,\n    27.15\n   ]\n  ]', '[[26.55, 27.15]]'))
        put(A, 'BRIEF.md', '---\nname: film\n---\n')
        h0 = tree(A)
        rc, out = cli('apply', '--project', A)
        t(rc == 0 and tree(A) == h0 and 'Nothing is written yet' in out and '+++ film.json (proposed)' in out and '+ "product_camera": "locked"' in out
          and '+++ glossary.json (new file)' in out and '--- qa.json' not in out, 'apply without --write prints the diff and changes nothing in the project', out)
        rows = {r['id']: r for r in json.loads(cli('apply', '--project', A, '--json')[1])['rows']}
        t([rows[i]['state'] for i in (1, 2, 3)] == ['add', 'add', 'same'] and set(rows) == {1, 2, 3} and tree(A) == h0,
          'scope: only the rules for all films apply to a film with no register (boardroom and customer rules stay out); a phrase the film already bans, in any case, is the same',
          [(i, r['state'], r['detail']) for i, r in rows.items()])
        rc, out = cli('apply', '--project', A, '--write')
        film, qa, gl = J(A, 'film.json'), J(A, 'qa.json'), J(A, 'glossary.json')
        t(rc == 0 and film == dict(FILM, product_camera='locked') and qa == QA and list(film)[:6] == list(FILM)[:6]
          and gl == {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'never': ['ADC']}]},
          'apply --write: the camera policy is added to film.json after its own keys, the glossary is created with the term, qa.json is left as it was', (film, gl))
        rec = J(A, RECORD)
        t([r['id'] for r in rec['in_effect']] == [1, 2, 3] and rec['overridden'] == [] and rec['scopes'] == ['all', 'register:product']
          and 'Acme' not in json.dumps(rec) and 'pane' not in json.dumps(rec), 'the record in out/ holds ids, kinds and keys, and none of a rule\'s words', rec)
        raws = [open(os.path.join(A, rel), 'rb').read() for rel in ('film.json', 'qa.json', 'glossary.json')]
        rc, out = cli('apply', '--project', A, '--write')
        t(rc == 0 and 'no project file needed a change' in out and '0 to add, 3 already so' in out
          and raws == [open(os.path.join(A, rel), 'rb').read() for rel in ('film.json', 'qa.json', 'glossary.json')], 'a second apply --write leaves every project file byte-identical', out)
        words = [it['text'] for it in load(home)['items']]
        leaked = [w for w in words for rel in ('film.json', 'qa.json', 'glossary.json', RECORD) if w in open(os.path.join(A, rel.replace('/', os.sep)), encoding='utf-8').read()]
        t(not leaked, 'the person\'s own words are in no project file', leaked)

        # ---- apply: register and customer scopes, kept answers, covered rules
        B = os.path.join(td, 'bank')
        put(B, 'film.json', dict(FILM, register='boardroom', product_camera='establish-push', bed='music/bed.mp3'))
        put(B, 'qa.json', {'banned_phrases': [], 'narration': {'mode': 'draft', 'budgets': {'slogan': 1}}})
        cli('add', 'Narration only.', '--rule', 'music=none')
        P = plan(load(home), B)
        st = {r['id']: (r['state'], r['detail']) for r in P['rows']}
        t(P['scopes'] == ['all', 'register:boardroom'] and st[2][0] == 'kept' and 'the film\'s own answer stays' in st[2][1] and st[5][0] == 'kept' and st[4][0] == 'held'
          and st[10][0] == 'kept' and 'not removed' in st[10][1] and st[3][0] == 'add' and [it['id'] for it in P['text_only']] == []
          and not any('first "narration" block' in w for w in P['warnings']),
          'a boardroom film gets the boardroom rules; where film.json or qa.json already says otherwise the film\'s answer is kept: camera, budget, music bed', st)
        write(P)
        rec = J(B, RECORD)
        t(J(B, 'film.json')['product_camera'] == 'establish-push' and J(B, 'film.json')['bed'] == 'music/bed.mp3' and J(B, 'qa.json')['narration'] == {'mode': 'draft', 'budgets': {'slogan': 1}}
          and sorted(r['id'] for r in rec['overridden']) == [2, 5, 10] and [r['id'] for r in rec['held']] == [4],
          'kept answers are not written and are recorded as overridden', rec)
        md = '\n'.join(delivery_lines(B))
        t('## Standing preferences' in md and '| overridden by this film | 3: budget (1), camera (1), music (1); `film.json bed`, `film.json product_camera`, `qa.json narration.budgets.slogan` |' in md
          and 'single pane' not in md and delivery_lines(os.path.join(td, 'nowhere')) == [], 'delivery_lines names what is in effect and what the film overrode, by kind and key', md)
        C = os.path.join(td, 'air')
        put(C, 'film.json', {'name': 'film'}); put(C, 'qa.json', {})
        P = plan(load(home), C, ['customer:acme-air'])
        st = {r['id']: (r['state'], r['detail']) for r in P['rows']}
        t(P['scopes'] == ['all', 'register:boardroom', 'customer:acme-air'] and st[6][0] == 'add' and st[7][0] == 'add' and st[2][0] == 'covered' and 'item 7 (scope customer:acme-air)' in st[2][1]
          and st[5][0] == 'add' and [it['id'] for it in P['text_only']] == [] and P['files'][0].obj == {'name': 'film', 'register': 'boardroom', 'product_camera': 'establish-push'},
          'a customer rule sets the register, the register brings its own rules, and the customer\'s camera beats the general one', st)
        t(P['files'][1].obj == {'banned_phrases': ['single pane of glass'], 'narration': {'budgets': {'slogan': 0}}} and any('first "narration" block' in w for w in P['warnings']),
          'a budget written into a qa.json with no narration block creates the block, and apply warns that the narration rows of QA then run on the film', P['warnings'])
        t(cli('apply', '--project', C, '--scope', 'register:showreel')[0] == 2 and cli('apply', '--project', os.path.join(td, 'nowhere'))[0] == 2,
          'apply: a register scope on the command line and a folder with no film.json are usage errors')

        # ---- apply: glossary merge
        G = os.path.join(td, 'gloss')
        put(G, 'film.json', {'name': 'film', 'glossary': 'terms/glossary.json'})
        put(G, 'terms/glossary.json', {'terms': [{'name': 'acme data cloud', 'short': 'the Cloud', 'after_first': ['ADC'], 'never': 'Acme DC'}], 'spoken': {'sql': 'sequel'}, 'retired': ['Instantly']})
        hg = os.path.join(td, 'g.json')
        d = load(hg)
        for text, rule in (('Name rule.', 'term=Acme Data Cloud; never=ADC, Acme DC, A.D.C.; short=Data Cloud; say=Acme Data Cloud'), ('Spell it out.', 'spoken=SQL -> S Q L'),
                           ('Spell this too.', 'spoken=API -> A P I'), ('Old word.', 'retire=instantly'), ('Another old word.', 'retire=seamless')):
            add(d, text, 'all', parse_rule(rule))
        P = plan(d, G)
        st = {r['id']: (r['state'], r['detail']) for r in P['rows']}
        write(P)
        gg = J(G, 'terms/glossary.json')
        t(gg == {'terms': [{'name': 'acme data cloud', 'short': 'the Cloud', 'after_first': ['ADC'], 'never': ['Acme DC', 'A.D.C.'], 'say': 'Acme Data Cloud'}],
                 'spoken': {'sql': 'sequel', 'API': 'A P I'}, 'retired': ['Instantly', 'seamless']} and not os.path.exists(os.path.join(G, 'glossary.json'))
          and st[1][0] == 'add' and 'kept as the film has it: short, never "ADC" (the film uses it as a short form)' in st[1][1] and st[2][0] == 'kept' and st[4][0] == 'same',
          'glossary: the file film.json names is the one merged; lists grow, the film\'s own short form and spoken form stay, a never form the film allows is not added', (gg, st))
        put(G, 'film.json', {'name': 'film', 'glossary': '../shared/glossary.json'})
        P = plan(d, G)
        t(all(r['state'] == 'held' and 'outside the project' in r['detail'] for r in P['rows']) and not any(f.changed for f in P['files']), 'a glossary outside the project is never written')

        # ---- apply: labels
        hl = os.path.join(td, 'l.json')
        d = load(hl)
        add(d, 'Rebuilt screens carry no label.', 'all', parse_rule('label=rebuilt_interface=false'))
        add(d, 'Never the word prototype on screen.', 'all', parse_rule('tag_ban=prototype'))
        L = os.path.join(td, 'labels')
        put(L, 'film.json', {'name': 'film', 'destination': 'public'})
        P = plan(d, L)
        t(all(r['state'] == 'held' for r in P['rows']) and 'answer 1 of the 5 label questions' in P['rows'][0]['detail'] and not P['files'][0].changed,
          'labels: with no labels object and one standing answer of five, nothing is written (no partial object)', [r['detail'] for r in P['rows']])
        full = {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': 'Rebuilt screen', 'time_lapse': True, 'draft': False, 'close_small_print': False}
        put(L, 'film.json', {'name': 'film', 'destination': 'public', 'labels': dict(full)})
        P = plan(d, L)
        t(P['rows'][0]['state'] == 'kept' and P['rows'][1]['state'] == 'add' and P['files'][0].obj['labels'] == dict(full, forbid=FORBID_DEFAULT + ['prototype']) and not P['warnings'],
          'labels: the film\'s own answer is kept; a forbidden word is added after the four default ones, which a bare list would have replaced', P['files'][0].obj)
        add(d, 'Data tag.', 'all', parse_rule('label=synthetic_data=Fictional company · synthetic data'))
        add(d, 'Time-lapse tag.', 'all', parse_rule('label=time_lapse=true'))
        add(d, 'No draft mark.', 'all', parse_rule('label=draft=false'))
        add(d, 'No small print.', 'all', parse_rule('label=close_small_print=false'))
        put(L, 'film.json', {'name': 'film', 'destination': 'public'})
        P = plan(d, L)
        want = {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False, 'time_lapse': True, 'draft': False, 'close_small_print': False,
                'forbid': FORBID_DEFAULT + ['prototype']}
        t(all(r['state'] == 'add' for r in P['rows']) and P['files'][0].obj['labels'] == want and list(P['files'][0].obj['labels']) == list(LABEL_KEYS) + ['forbid']
          and any('public' in w for w in P['warnings']), 'labels: five standing answers make a complete object, in the brief\'s key order; no label on a public film warns', P['warnings'])

        # ---- apply: captions, required phrases
        hc = os.path.join(td, 'c.json')
        d = load(hc)
        add(d, 'Caption files only.', 'all', parse_rule('captions=sidecar'))
        add(d, 'Always say it is fictional.', 'all', parse_rule('require=Acme is fictional, and so is its data.'))
        add(d, 'Never plain English.', 'all', parse_rule('ban=fictional'))
        K = os.path.join(td, 'caps')
        put(K, 'film.json', {'name': 'film'}); put(K, 'qa.json', {'required_phrases': ['fictional']})
        P = plan(d, K)
        st = [(r['state'], r['detail']) for r in P['rows']]
        t(st[0][0] == 'add' and P['files'][0].obj['captions'] == {'burn': False} and st[1][0] == 'add' and st[2][0] == 'kept' and 'required_phrases has this phrase' in st[2][1]
          and P['files'][1].obj == {'required_phrases': ['fictional', 'Acme is fictional, and so is its data.']} and any('share pack' in w for w in P['warnings']),
          'captions=sidecar adds captions.burn false; a required phrase is added; a ban on a phrase the film requires is kept out; a changed qa.json carries the share-pack note', st)
        put(K, 'film.json', dict(FILM))
        t(plan(d, K)['rows'][0]['state'] == 'kept', 'captions: a film that burns its captions by its own setting keeps it')
        d2 = load(os.path.join(td, 'c2.json')); add(d2, 'Burn the captions.', 'all', parse_rule('captions=burn'))
        put(K, 'film.json', {'name': 'film'})
        t(plan(d2, K)['rows'][0]['state'] == 'same' and not plan(d2, K)['files'][0].changed, 'captions=burn on a film with no setting writes nothing: burning is what a build does then')

        # ---- apply --replace: a template's suggestions give way; a film with no such value is untouched by the flag
        R = os.path.join(td, 'fresh')
        put(R, 'film.json', dict(FILM, register='product', product_camera='establish-push', bed='music/bed.mp3'))
        put(R, 'qa.json', {'narration': {'budgets': {'slogan': 2}}})
        put(R, 'glossary.json', {'terms': [{'name': 'Acme Data Cloud', 'short': 'the Cloud'}], 'spoken': {'SQL': 'sequel'}})
        dr = load(os.path.join(td, 'r.json'))
        for text, rule in (('c', 'camera=locked'), ('r', 'register=boardroom'), ('cap', 'captions=sidecar'), ('b', 'budget=slogan=0'), ('m', 'music=none'),
                           ('t', 'term=Acme Data Cloud; short=Data Cloud; never=ADC'), ('s', 'spoken=SQL -> S Q L')):
            add(dr, text, 'all', parse_rule(rule))
        P0, P1 = plan(dr, R), plan(dr, R, replace=True)
        s0, s1 = [r['state'] for r in P0['rows']], [r['state'] for r in P1['rows']]
        t(s0 == ['kept', 'kept', 'kept', 'kept', 'kept', 'add', 'kept'] and s1 == ['set', 'set', 'set', 'set', 'kept', 'add', 'set']
          and P1['files'][0].obj == dict(FILM, register='boardroom', product_camera='locked', bed='music/bed.mp3', captions={'config': 'scenes/captions.json', 'burn': False})
          and P1['files'][1].obj == {'narration': {'budgets': {'slogan': 0}}}
          and P1['files'][2].obj == {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'never': ['ADC']}], 'spoken': {'SQL': 'S Q L'}}
          and 'film.json captions.burn: true -> false' in report(P1) and '--replace takes the standing rule' in report(P0) and '--replace takes' not in report(P1),
          'without --replace every answer the film already has is kept; with it the standing rule takes its place, except the music bed, which is never removed', (s0, s1))
        t([r['state'] for r in plan(dr, K, replace=True)['rows']] == [r['state'] for r in plan(dr, K)['rows']] == ['add', 'add', 'add', 'add', 'same', 'add', 'add'],
          'on a film that says none of this, --replace changes nothing about the proposal')

        # ---- project files that cannot be read; the layout a written file keeps
        X = os.path.join(td, 'broken')
        put(X, 'film.json', {'name': 'film'}); put(X, 'qa.json', '{"banned_phrases": "seamless"}')
        hx = tree(X)
        rc, out = cli('apply', '--project', X, '--write')
        t(rc == 1 and 'qa.json has a "banned_phrases" that is not a list' in out and tree(X) == hx, 'a project file of the wrong shape stops the whole apply: exit 1, nothing written', out)
        put(X, 'qa.json', '{"banned_phrases": [')
        rc, out = cli('apply', '--project', X, '--write')
        t(rc == 1 and 'cannot be read as JSON' in out and open(os.path.join(X, 'qa.json')).read() == '{"banned_phrases": [', 'a project file that is not JSON is left as it is')
        Y = os.path.join(td, 'layout')
        put(Y, 'film.json', '{\r\n    "name": "film",\r\n    "fps": 30\r\n}\r\n')
        put(Y, 'qa.json', '\ufeff{\n\t"banned_phrases": []\n}')
        cli('apply', '--project', Y, '--write')
        raw_f, raw_q = open(os.path.join(Y, 'film.json'), 'rb').read(), open(os.path.join(Y, 'qa.json'), 'rb').read()
        t(raw_f == b'{\r\n    "name": "film",\r\n    "fps": 30,\r\n    "product_camera": "locked"\r\n}\r\n'
          and raw_q == b'\xef\xbb\xbf{\n\t"banned_phrases": [\n\t\t"single pane of glass"\n\t]\n}', 'a written file keeps its indent, its line endings, its byte-order mark and its last line', (raw_f, raw_q))
        rc, out = cli('apply', '--project', A)
        t('note:' not in out and 'holds values written on one line' in report(plan(d, A)), 'the note about re-laying a file out appears only when that file changes')

        # ---- the plugin's own templates are public: nothing private is written into them
        tpl = os.path.join(td, 'plugin', 'skills', 'demo-video-builder', 'scripts', 'film', 'templates', 'films', 'pitch')
        put(tpl, 'film.json', {'name': 'film'}); put(os.path.join(td, 'plugin', 'skills', 'demo-video-builder'), 'SKILL.md', '# skill\n')
        ht = tree(os.path.join(td, 'plugin'))
        rc_d, out_d = cli('apply', '--project', tpl)
        rc_w, out_w = cli('apply', '--project', tpl, '--write')
        t(rc_d == 0 and 'Nothing is written yet' in out_d and rc_w == 1 and 'inside the plugin\'s own skill folder' in out_w and tree(os.path.join(td, 'plugin')) == ht,
          'apply --write into a template of the plugin itself is refused (the dry run still shows the proposal)', out_w)

        # ---- backward compatibility: no standing rules, nothing happens
        Z = os.path.join(td, 'legacy')
        put(Z, 'film.json', dict(FILM)); put(Z, 'qa.json', dict(QA))
        hz = tree(Z)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rz = main(['apply', '--project', Z, '--write'], {ENV_VAR: os.path.join(td, 'none', 'p.json')})
        t(rz == 0 and 'nothing to apply' in buf.getvalue() and tree(Z) == hz and not os.path.exists(os.path.join(td, 'none')),
          'a person with no standing rules: apply --write leaves the project byte-identical (no glossary, no record, no out/ folder) and creates no rules file', buf.getvalue())

        # ---- the same names and shapes as the tools that read them
        if os.path.exists(os.path.join(HERE, 'brief.py')):
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                import brief as BR
            t((BR.REGISTERS, BR.CAMERAS, BR.LABEL_TEXT, BR.LABEL_BOOL, BR.LABEL_KEYS, BR.FORBID_DEFAULT) == (REGISTERS, CAMERAS, LABEL_TEXT, LABEL_BOOL, LABEL_KEYS, FORBID_DEFAULT),
              'registers, camera policies, label keys and the default forbidden words equal the ones in tools/brief.py')
            seeded, _, held = BR.seed_film(BR.parse(BR._V53_BRIEF), {'name': 'film'})
            d = load(os.path.join(td, 'b.json'))
            lab = seeded['labels']
            for text, rule in [('r', 'register=%s' % seeded['register']), ('c', 'camera=%s' % seeded['product_camera'])] + \
                    [('l ' + k, 'label=%s=%s' % (k, ('true' if lab[k] else 'false') if isinstance(lab[k], bool) else lab[k])) for k in LABEL_KEYS] + \
                    [('t ' + w, 'tag_ban=' + w) for w in lab['forbid']]:
                add(d, text, 'all', parse_rule(rule))
            S = os.path.join(td, 'seeded'); put(S, 'film.json', seeded)
            P = plan(d, S)
            t(not held and all(r['state'] == 'same' for r in P['rows']) and not P['files'][0].changed, 'a film.json seeded by brief.py --seed-film already equals the same answers kept as standing rules (same keys, same value shapes)',
              [(r['rule'], r['state']) for r in P['rows'] if r['state'] != 'same'])
            S2 = os.path.join(td, 'bare'); put(S2, 'film.json', {'name': 'film'})
            P2 = plan(d, S2)
            made = P2['files'][0].obj
            _, changed, _ = BR.seed_film(BR.parse(BR._V53_BRIEF), dict(made))
            t([c[0] for c in changed] == ['genre', 'destination', 'max_length_s', 'delivery', 'status'] and made['labels'] == seeded['labels'],
              'and written by apply into an empty film.json, they leave brief.py nothing to change in register, camera or labels', [c[0] for c in changed])
            qa_seed = BR.seed_qa(BR.parse(BR._V53_BRIEF), {})
            Q = os.path.join(td, 'q'); put(Q, 'film.json', {'name': 'film'}); put(Q, 'qa.json', qa_seed)
            d = load(os.path.join(td, 'q.json')); add(d, 'b', 'all', parse_rule('ban=Seamless')); add(d, 'b2', 'all', parse_rule('ban=at your fingertips'))
            P = plan(d, Q)
            t([r['state'] for r in P['rows']] == ['same', 'add'] and P['files'][1].obj['banned_phrases'] == qa_seed['banned_phrases'] + ['at your fingertips'],
              'banned phrases go into the list brief.py --seed-qa writes, after its phrases')
            # the brief decides the keys it answers: apply reports, brief.py writes
            V = os.path.join(td, 'briefed')
            put(V, 'BRIEF.md', BR._V53_BRIEF)
            put(V, 'film.json', BR.seed_film(BR.parse(BR._V53_BRIEF), {'name': 'film', 'captions': {'burn': True}})[0]); put(V, 'qa.json', qa_seed)
            dv = load(os.path.join(td, 'v.json'))
            for text, rule, scope in (('r', 'register=product', 'all'), ('c', 'camera=locked', 'all'), ('l1', 'label=rebuilt_interface=false', 'all'), ('l2', 'label=draft=false', 'all'),
                                      ('tb', 'tag_ban=prototype', 'all'), ('tb2', 'tag_ban=simulated', 'all'), ('cap', 'captions=sidecar', 'all'), ('rb', 'budget=slogan=0', 'register:boardroom')):
                add(dv, text, scope, parse_rule(rule))
            Pv = plan(dv, V, replace=True)
            sv = [r['state'] for r in Pv['rows']]
            t(Pv['brief'] == 'BRIEF.md' and Pv['scopes'] == ['all', 'register:boardroom'] and sv == ['kept', 'same', 'same', 'kept', 'held', 'same', 'set', 'add']
              and 'BRIEF.md answers register "boardroom": the brief decides' in Pv['rows'][0]['detail'] and 'forbid: [recreated, simulated, mockup, mock-up, prototype]' in Pv['rows'][4]['detail'],
              'a key BRIEF.md answers is the brief\'s, even with --replace: register and a label are kept, a forbidden word is held with the line to write in the brief; '
              'the brief\'s register brings the boardroom rules into scope', [(r['rule'], r['state'], r['detail']) for r in Pv['rows']])
            write(Pv)
            fv = J(V, 'film.json')
            Wv = BR.validate(BR.parse(BR._V53_BRIEF), J(V, 'qa.json'), film=fv)[1]
            t(fv['captions'] == {'burn': False} and fv['register'] == 'boardroom' and fv['labels']['draft'] is True and fv['labels']['forbid'] == FORBID_DEFAULT
              and not any('film.json differs' in w for w in Wv), 'after apply --replace --write, brief.py finds film.json in step with the brief: the two tools do not undo each other', Wv)
            os.remove(os.path.join(V, 'BRIEF.md'))
            Pn = plan(dv, V, replace=True)
            t(Pn['brief'] is None and Pn['scopes'] == ['all', 'register:product'] and [r['state'] for r in Pn['rows']] == ['set', 'same', 'same', 'set', 'add', 'same', 'same']
              and [r['state'] for r in plan(dv, V)['rows']] == ['kept', 'same', 'same', 'kept', 'add', 'same', 'same', 'same'],
              'the same film with no brief: film.json holds the only answers; --replace takes the standing register, and the rules of the register it leaves fall out of scope',
              [(r['rule'], r['state']) for r in Pn['rows']])
            # a brief that answers three of the five labels: brief.py writes no labels object yet, and the labels are still the brief's
            some = BR._V53_BRIEF.replace('  time_lapse: true\n', '  time_lapse:\n').replace('  draft: true\n', '')
            Vp = os.path.join(td, 'three of five')
            put(Vp, 'BRIEF.md', some); put(Vp, 'film.json', {'name': 'film'})
            dp = load(os.path.join(td, 'vp.json'))
            for text, rule in (('p1', 'label=synthetic_data=Synthetic data'), ('p2', 'label=rebuilt_interface=false'), ('p3', 'label=time_lapse=false'),
                               ('p4', 'label=draft=false'), ('p5', 'label=close_small_print=false'), ('p6', 'tag_ban=prototype')):
                add(dp, text, 'all', parse_rule(rule))
            Pp = plan(dp, Vp, replace=True)
            t(some != BR._V53_BRIEF and 'labels' not in BR.seed_film(BR.parse(some), {})[0] and [r['state'] for r in Pp['rows']] == ['kept', 'same', 'held', 'held', 'kept', 'held']
              and 'labels' not in Pp['files'][0].obj and not Pp['files'][0].changed and 'not labels.time_lapse' in Pp['rows'][2]['detail'] and 'forbid: [' in Pp['rows'][5]['detail'],
              'a brief that answers three of the five labels keeps them: five standing answers write no labels object, the brief\'s three answers stand, '
              'and the two open questions are held for the brief', [(r['rule'], r['state'], r['detail']) for r in Pp['rows']])
        else:
            print('  note  tools/brief.py is not beside this file - the comparison with its keys is skipped')
        lint = next((os.path.join(d_, 'narration_lint.py') for d_ in (os.path.join(HERE, '..', '..'), os.path.join(HERE, '..')) if os.path.exists(os.path.join(d_, 'narration_lint.py'))), None)
        ids_ = None
        if lint:
            src = open(lint, encoding='utf-8').read()
            m = re.search(r'^(?:DEVICES|DEVICE_IDS)\s*=\s*[\(\[]([^\)\]]*)[\)\]]', src, re.M)       # the tuple may run over two lines
            ids_ = tuple(re.findall(r'[\'"]([a-z_]+)[\'"]', m.group(1))) if m else None
        if ids_:
            t(set(ids_) == set(DEVICES), 'the narration devices a budget may name equal DEVICES in narration_lint.py (%d)' % len(ids_), (ids_, DEVICES))
        else:
            print('  note  narration_lint.py (or its DEVICES tuple) is not here - the device ids are checked against the nine this tool lists')

        # ---- the tool itself: no network, and the person's file was never touched
        src = open(os.path.abspath(__file__), encoding='utf-8').read()
        mods = {part.strip().split(' ')[0].split('.')[0] for m in re.finditer(r'^[ \t]*(?:import|from)[ \t]+([^\n]+)', src, re.M)
                for part in m.group(1).split(' import ')[0].split(',')}
        t(mods and not mods & {'socket', 'urllib', 'http', 'requests', 'ftplib', 'smtplib', 'ssl', 'subprocess', 'asyncio', 'webbrowser'},
          'this file imports nothing that can open a connection or start a program (%s)' % ', '.join(sorted(mods)))
    finally:
        _STOP_AT = None
        os.chdir(cwd0)
        shutil.rmtree(td, ignore_errors=True)
    print('\nprefs.py selftest: %s  (%.1f s)' % ('PASS' if ok[0] else 'FAIL', time.time() - t0))
    return 0 if ok[0] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
