# -*- coding: utf-8 -*-
"""brief.py — validate a BRIEF.md (the intake brief written before any pixel) and seed the QA files from it.

    python tools/brief.py [BRIEF.md]                 validate: required fields, banned claims, the credit; gaps as questions
    python tools/brief.py BRIEF.md --summary         the hand-off: what the requester STATED vs what was INFERRED
    python tools/brief.py BRIEF.md --seed-qa [qa.json] [--write]
                                                     qa.json additions: required_phrases += honesty_line, banned_phrases += Bans,
                                                     brief/design/hook_banned_tokens keys (prints JSON; --write merges)
    python tools/brief.py BRIEF.md --seed-claims [claims.json] [--write]
                                                     claims.json skeleton with the honesty line as the first traced claim
    python tools/brief.py BRIEF.md --seed-film [film.json] [--write]
                                                     (v5.3) film.json keys the brief answers: genre, register, product_camera,
                                                     max_length_s, destination (from release), labels, delivery; status draft
    python tools/brief.py BRIEF.md --json            manifest
    python tools/brief.py --selftest

A brief is YAML frontmatter (one key per confirmed field) plus prose sections: Intent, Stated, Inferred, Must-haves,
Deferred asks, Assets, Bans, Notes (templates/BRIEF.example.md). The question protocol it encodes:
one field per message, recommended option first with its receipt, inference is not an answer, the two run-shape
questions (review with-me|drive-it, storyboard yes|no) last, one integration check, stated and inferred shown as two
groups, and a revision to the summary is not a confirmation. Render stays user-gated unless end-to-end production was explicitly delegated.

v5.3 story keys (references/story-structure.md). A brief that carries any of them is a v5.3 brief and is asked all of
them; a brief with none is validated exactly as on 5.2.6:
  frontmatter  genre (walkthrough|proof|pitch|executive|social), register (boardroom|product|showreel),
               release (internal|customer|public; film.json calls it "destination"), max_length_s (the hard cap),
               outcome (one sentence in the customer's terms), proof_metric, product_camera (locked|establish-push),
               labels: (synthetic_data, rebuilt_interface, close_small_print = tag text | false; time_lapse, draft =
               true | false; optional forbid: [word, word] in place of the four default words) and delivery: (dir,
               title), both written as one level of indented keys
  sections     ## Today (statement, source, date per line), ## Already covered, ## Surfaces, ## Never on screen,
               ## Must show
The labels have no default: each of the five is answered in the brief or the brief is incomplete, and --seed-film
writes no labels object until all five are there.
Exit codes: 0 ok, 1 the brief is incomplete, 2 usage. Stdlib only; never raises on a malformed brief — it reports.
"""
import json, os, re, sys

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

HERE = os.path.dirname(os.path.abspath(__file__))
TEMPLATES = os.path.normpath(os.path.join(HERE, '..', 'templates'))
CREDIT = 'Crafted with FDE Demo Builder · by Ahmed Awan'           # default, verbatim when enabled (credit.py stamps and checks it)

DESTINATIONS = {
    #  name       aspects accepted (first = derived default)   length_s range   receipt
    'booth':    (['1920x1080'], (30, 180), 'a booth film is glanced at from 2–4 m: biggest type, 30 s trailer to 3 min loop'),
    'session':  (['1920x1080'], (120, 240), 'a session clip plays once on a projector with a speaker beside it'),
    'linkedin': (['1080x1080', '1920x1080'], (30, 90), 'a feed fights for its first second and plays small: ×1.5 type, under 90 s'),
    'youtube':  (['1920x1080'], (60, 300), 'full-screen viewing; a longer read is fine'),
    'vertical': (['1080x1920'], (15, 60), 'stories/shorts: vertical, fast'),
    'internal': (['1920x1080'], (60, 600), 'a team review; length follows the material'),
}
NARRATION = ('verbatim', 'restructured')
REVIEW = ('with-me', 'drive-it')
YESNO = ('yes', 'no')
# cliché / over-claim defaults; qa.json banned_phrases and the brief's ## Bans are added on top.
# ONE list: qa.example.json ships exactly these eleven, in this order (the selftest compares the two).
BANNED_DEFAULT = ['plain english', 'generally available', 'available now', 'guaranteed', '100% accurate', 'instantly',
                  'seamless', 'unlock the power', 'streamline your workflow', 'revolutionary', 'game-changing']
# subject-internal vocabulary has no place in the ONE claim (value-first spine)
INTERNAL = [r'\b[a-z]+_[a-z_]+\b', r'\b\w+\.\w+\(', r'\bgroupBy\b', r'\bSELECT\b', r'\bimport\b', r'\bAPI\b', r'\bSQL\b',
            r'\bJSON\b', r'\b\d+ (?:files?|tables?|lines?|rows?) ']
HOOK_BANNED_TOKENS = [r'\b[a-z]+_[a-z_]+\b', r'\b\w+\.\w+\(', r'\bgroupBy\b', r'\bSELECT\b', r'\bimport\b', r'\bspark\.\w+',
                      r'\bAPI\b', r'\bJSON\b', r'\bSQL\b']

# (field, question with the recommended option first and its receipt)
QUESTIONS = [
    ('message', 'What is the ONE claim this film makes, as a sentence? Recommended: write it in outcome language — what the '
                'audience gains or stops losing — not what the product does; the hook and the close both have to say it.'),
    ('audience', 'Who watches? Recommended: the role that asks the on-screen question, plus whoever approves their tooling.'),
    ('destination', 'Where does it play — booth | session | linkedin | youtube | vertical | internal? Recommended: booth — it '
                    'sets the loudest room and the smallest readable type; aspect is derived from it.'),
    ('length_s', 'Target length in seconds? Recommended: 30–45 for a booth trailer or 120–180 for a booth loop — '
                 'product beats need 8–20 s each, and usable screen time in the recording is the ceiling.'),
    ('angle', 'Which telling? Recommended: run the pitch round (five tellings, three lines each) and pick by reaction; '
              'record the two rejected alternatives under ## Notes.'),
    ('narration', 'Narration mode — verbatim (the recording\'s own words) | restructured (rewritten around the message)? '
                  'Recommended: restructured — the honesty audit usually drops what the screen contradicts.'),
    ('voices', 'How many voices? Recommended: 3–4 — a narrator, first-person persona voices, the product\'s own voice.'),
    ('honesty_line', 'What is the truthfulness line? Recommended: "Acme is fictional, and so is its data." — spoken once '
                     'and shown as the title-card caption; it becomes a required phrase in qa.json.'),
    ('storyboard', 'Review a storyboard first — yes | no? Recommended: yes for anything beyond two beats (plan in chat, '
                   'sketch sheet, then build).'),
    ('review', 'Review with me, or drive it? Recommended: with-me — ask at each pass; drive-it posts the same decisions '
               'with reasons and keeps going. Rendering waits for you unless end-to-end production was delegated.'),
    ('placeholders', 'May a placeholder beat ship — yes | no? Recommended: no — a placeholder holds a slot in the plan, '
                     'never a frame in the film.'),
    ('name', 'What is the film called in film.json / vo_script.py? Recommended: "film" — the sample uses it.'),
    ('credit', 'The default credit line, verbatim: "%s". If omission was requested, use none and set '
               'film.json creator_credit=false; otherwise reserve its closing space.' % CREDIT),
]
REQUIRED = [q[0] for q in QUESTIONS]

# ------------------------------------------------------------------------------------------------ v5.3 story keys
# A brief that carries any of these is a v5.3 brief and is asked all of them. A brief with none of them is validated
# exactly as on 5.2.6: the thirteen fields above and nothing else (references/story-structure.md).
GENRES = {
    #  name          usual ceiling s   what it is
    'walkthrough': (180, 'two or three features of one product, a chapter each, for the people who will use them'),
    'proof':       (150, 'one question answered on the recorded product, with the evidence on screen'),
    'pitch':       (120, 'a case for a decision maker: hook, gap, name, how it works, three measured results, how it starts'),
    'executive':   (150, 'the problem, the experience and a short how, for a viewer who gives it two minutes'),
    'social':      (60, 'a feed cut: the point in the first six seconds, one line per beat'),
}
PITCH_CAP_S = 120
REGISTERS = ('boardroom', 'product', 'showreel')
CAMERAS = ('locked', 'establish-push')
RELEASES = ('internal', 'customer', 'public')
LABEL_TEXT = ('synthetic_data', 'rebuilt_interface', 'close_small_print')     # the tag text, or false
LABEL_BOOL = ('time_lapse', 'draft')                                          # true or false
LABEL_KEYS = ('synthetic_data', 'rebuilt_interface', 'time_lapse', 'draft', 'close_small_print')
FORBID_DEFAULT = ['recreated', 'simulated', 'mockup', 'mock-up']             # applies only while rebuilt_interface is false
BOOL_WORDS = ('true', 'false', 'yes', 'no', 'none', 'on', 'off')              # never a tag text (see _bool_word)
# the outcome is what the customer gains; a response time in seconds or minutes is proof and belongs in proof_metric
OUTCOME_SPEED = re.compile(r'\b(?:milli)?seconds\b|\bminutes\b|\b(?:a|one)\s+minute\b|\bfaster\b|\breal[- ]time\b', re.I)
DELIVERY_KEYS = ('dir', 'title')
NESTED = ('labels', 'delivery')                    # the two frontmatter keys written as one level of indented keys
STORY_KEYS = ('genre', 'register', 'release', 'max_length_s', 'outcome', 'proof_metric', 'product_camera', 'labels',
              'delivery', 'must_show')
# '## Never on screen' is older than v5.3 (the leak gate reads it), so it is asked in a v5.3 brief but does not make one
STORY_SECTIONS = ('today', 'already covered', 'surfaces', 'must show')

STORY_QUESTIONS = [
    ('genre', 'Which kind of film is it — walkthrough | proof | pitch | executive | social? Recommended: proof when the '
              'film exists to show one result on the recorded product. walkthrough = two or three features, a chapter '
              'each; pitch = a case for a decision maker; executive = problem, experience, a short how; social = a feed '
              'cut of about a minute.'),
    ('release', 'Who may see the finished film — internal | customer | public? Recommended: internal until the owner '
                'approves a wider release. It is written to film.json as "destination"; a public film needs voices '
                'licensed for public use, no identifiable person in real footage and a decision on every label.'),
    ('max_length_s', 'What is the hard cap in seconds? Recommended: the slot you were given or the usual ceiling of the '
                     'genre (walkthrough 180, proof 150, pitch 120, executive 150, social 60), whichever is shorter. A cap '
                     'is not a target: the storyboard check, tools/budget.py and the length gate refuse a longer film.'),
    ('register', 'How much motion does this audience accept — boardroom | product | showreel? Recommended: product — cuts '
                 'and quiet highlights, nothing over the product. boardroom for finance, public-sector and executive '
                 'rooms; showreel only for an event screen or a pitch reel.'),
    ('outcome', 'What does the customer gain, in one sentence in their own terms? Recommended: say what they can now do '
                'or no longer risk (the Monday review starts with the answer; the late order is caught before it '
                'ships), not how fast the product is — a measured time is proof and goes in proof_metric. The last '
                'narrated beat has to say it.'),
    ('proof_metric', 'Which measurement proves the outcome, and on which recorded take? Recommended: one figure the '
                     'recording itself shows, with its unit and the take it comes from; list it as a claim in claims.json '
                     'with a status (measured, chosen, modelled or illustrative).'),
    ('product_camera', 'How are product screens framed — locked | establish-push? Recommended: locked — the whole recorded '
                       'screen at its own size; marker highlights on the product\'s own words and the page\'s own scroll '
                       'lead the eye. establish-push (full screen, then one push) only when the owner asks for a push.'),
    ('labels.synthetic_data', 'Is any figure or name on screen synthetic or fictional? Answer with the tag text, or false. '
                              'Recommended: a short tag such as "Fictional company · synthetic data", shown where the '
                              'figures appear; false only when every figure is real and cleared.'),
    ('labels.rebuilt_interface', 'Is a product interface that was rebuilt rather than recorded labelled on screen? Answer '
                                 'with the tag text, or false. Recommended: a visible tag when release is public, because a '
                                 'public viewer cannot ask which screens were recorded. false = no tag: the words recreated, '
                                 'simulated and mockup then stay out of the narration and off the screen, and the delivery '
                                 'notes still list every rebuilt screen. This answer has no default.'),
    ('labels.time_lapse', 'Does a shortened wait carry a time-lapse tag — true | false? Recommended: true whenever the '
                          'edit shortens a wait the product really took, so the film never implies a response time it did '
                          'not record; false only when no wait is shortened.'),
    ('labels.draft', 'Does a build show a DRAFT mark on screen while film.json status is draft — true | false? '
                     'Recommended: true when a draft leaves the team; false when only its makers see the film before '
                     'approval (the file name already says DRAFT).'),
    ('labels.close_small_print', 'Is there small print on the closing card? Answer with the text, or false. Recommended: '
                                 'false; add a line only when legal or the event asks for one, once, on the close.'),
    ('## Today', 'How is this work done today? One line per statement: "statement — source — date". Recommended: one '
                 'sentence the customer would agree with, from a public source (a link or a publication); otherwise write '
                 'customer-stated (who, when) or hypothesis as the source. Never an unsourced duration.'),
    ('## Already covered', 'What do the customer\'s existing systems and people already do well? One line each. '
                           'Recommended: list them before the storyboard, so the film concedes them and claims only the '
                           'gap that is left.'),
    ('## Surfaces', 'On which product surfaces may a beat be recorded? One line each: "name — who works there — '
                    'interactive | show only". Recommended: every question and click happens on the surface the end user '
                    'works in (interactive); a builder or admin surface is show only.'),
    ('## Never on screen', 'Which names must never be readable in the film? One term per line (customers, colleagues, '
                           'workspaces). Recommended: list them before recording; a section with only a comment is the '
                           'answer "none". The leak gate and the name scan read this list.'),
    ('## Must show', 'Which named things must the film show working? One line each (a capability, an agent by name, a '
                     'screen). Recommended: only what a recorded take can show; each one needs a recorded beat, and '
                     'PROOFMAP.md records where.'),
    ('delivery.dir', 'Which one folder does the approved film move to? Recommended: a folder outside the project, so '
                     'exactly one copy of each deliverable exists.'),
    ('delivery.title', 'What is the clean title of the delivered file? Recommended: what the audience would call it, with '
                       'no version number and no DRAFT; the tools add those while the film is a draft.'),
]
STORY_FIELDS = [q[0] for q in STORY_QUESTIONS]
# the order a v5.3 brief is asked in: what and for whom, how long, the telling, the proof, the screen, then the run shape
ORDER_V53 = ['message', 'audience', 'genre', 'destination', 'release', 'length_s', 'max_length_s', 'register', 'angle',
             'outcome', 'proof_metric', 'narration', 'voices', 'honesty_line', 'product_camera', 'labels.synthetic_data',
             'labels.rebuilt_interface', 'labels.time_lapse', 'labels.draft', 'labels.close_small_print', '## Today',
             '## Already covered', '## Surfaces', '## Never on screen', '## Must show', 'delivery.dir', 'delivery.title',
             'storyboard', 'review', 'placeholders', 'name', 'credit']


# ------------------------------------------------------------------------------------------------ parsing
def _nested_value(v, parent):
    """One value under labels: / delivery: — quoted text stays text; under labels, true/false words become booleans."""
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
        return v[1:-1]
    if parent == 'labels':
        if v.lower() in ('true', 'yes', 'on'):
            return True
        if v.lower() in ('false', 'no', 'none', 'off'):
            return False
        if v.startswith('[') and v.endswith(']'):
            return [x.strip().strip('"\'') for x in v[1:-1].split(',') if x.strip()]
    return v


def _frontmatter(text):
    """Minimal YAML-lite: key: value lines (quotes stripped, '#' comments outside quotes dropped). v5.3: the keys in
    NESTED (labels, delivery) may be followed by one level of indented `key: value` lines and are read as a map; every
    other indented line is ignored, as before."""
    if not text.startswith('---'):
        return {}, text
    end = re.search(r'(?m)^---\s*$', text[3:])
    if not end:
        return {}, text
    fm, nest = {}, None
    for raw in text[3:3 + end.start()].splitlines():
        line, q = '', None
        for ch in raw:
            if q:
                line += ch
                if ch == q:
                    q = None
            elif ch in '"\'':
                q = ch; line += ch
            elif ch == '#':
                break
            else:
                line += ch
        if line.startswith((' ', '\t')):
            if nest and ':' in line:
                k, v = line.split(':', 1)
                fm[nest][k.strip().lower()] = _nested_value(v, nest)
            continue
        if ':' not in line:
            continue
        k, v = line.split(':', 1)
        v = v.strip()
        key, nest = k.strip().lower(), None
        if key in NESTED and not v:
            fm[key] = {}; nest = key
            continue
        if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
            v = v[1:-1]
        fm[key] = v
    return fm, text[3 + end.end():]


def parse(text):
    """BRIEF.md → {'fields': {...}, 'sections': {name: [items]}, 'prose': {name: text}}."""
    fm, body = _frontmatter(text)
    body = re.sub(r'<!--.*?-->', '', body, flags=re.S)
    sections, prose, cur = {}, {}, None
    for raw in body.splitlines():
        m = re.match(r'^#{2,3}\s+(.+?)\s*$', raw)
        if m:
            cur = m.group(1).strip().lower(); sections[cur] = []; prose[cur] = ''
            continue
        if cur is None or not raw.strip():
            continue
        if raw.lstrip().startswith(('- ', '* ')):
            sections[cur].append(raw.strip()[2:].strip())
        else:
            prose[cur] += raw.strip() + ' '
    return {'fields': fm, 'sections': sections, 'prose': {k: v.strip() for k, v in prose.items()}}


def _sect(brief, *names):
    for n in names:
        for k, v in brief['sections'].items():
            if k.startswith(n):
                return v
    return []


def words(s):
    return re.findall(r"[A-Za-z0-9][\w'’-]*", s or '')


# ------------------------------------------------------------------------------------------------ v5.3 story accessors
def _is(key, name):
    """Is the heading `key` the section `name`? "## Surfaces" and "## Surfaces (product)" are; "## Today's plan" is not Today."""
    return key == name or key.startswith((name + ' ', name + ':', name + '('))


def _has_section(brief, name):
    return any(_is(k, name) for k in brief['sections'])


def _story_sect(brief, name):
    """The bullets of a v5.3 section, by its exact heading (see _is)."""
    return next((v for k, v in brief['sections'].items() if _is(k, name)), [])


def is_story(brief):
    """True when the brief carries any v5.3 story key or section. Then every one of them is asked; without one the
    brief is a 5.2.6 brief and nothing new is asked or checked."""
    f = brief['fields']
    if any(f.get(k) not in (None, '') for k in STORY_KEYS):
        return True
    return any(_has_section(brief, s) for s in STORY_SECTIONS)


def _answered(brief, field):
    """Is this field answered? `false` under labels is an answer; an empty section is the answer "none"."""
    f = brief['fields']
    if field.startswith('## '):
        return _has_section(brief, field[3:].lower())
    if '.' in field:
        parent, key = field.split('.', 1)
        d = f.get(parent)
        return isinstance(d, dict) and d.get(key) not in (None, '')
    return bool(str(f.get(field, '')).strip())


def questions_for(brief):
    """[(field, question)] this brief has to answer, in asking order: the thirteen 5.2.6 fields, or the v5.3 order."""
    if not is_story(brief):
        return list(QUESTIONS)
    table = dict(QUESTIONS + STORY_QUESTIONS)
    return [(k, table[k]) for k in ORDER_V53]


def _parts(item):
    """'statement — source — date' → the parts. A long dash separates when the line has one; else ' - ' does."""
    sep = r'\s+[—–]\s+' if re.search(r'\s[—–]\s', item) else r'\s+-\s+'
    return [p.strip() for p in re.split(sep, item) if p.strip()]


def today(brief):
    """## Today → [{statement, source, date, basis, named}]; basis is public-source, customer-stated or hypothesis.
    named: the parts after the statement say where it comes from in words; a year or a date alone names no source."""
    out = []
    for item in _story_sect(brief, 'today'):
        p = _parts(item)
        src = p[1] if len(p) > 1 else ''
        rest = ' '.join(p[1:])
        m = re.search(r'\b(?:19|20)\d{2}\b', rest)
        basis = ('hypothesis' if re.search(r'\bhypothes[ie]s\b', rest, re.I)
                 else 'customer-stated' if re.search(r'\bcustomer[- ]stated\b', rest, re.I) else 'public-source')
        named = bool(re.search(r'[^\W\d_]{2,}', re.sub(r'\d[\d./:-]*', ' ', rest)))
        out.append({'statement': p[0] if p else '', 'source': src, 'date': m.group() if m else '', 'basis': basis, 'named': named})
    return out


def surfaces(brief):
    """## Surfaces → [{name, show_only}]. A line that says "show only" may be shown but hosts no interactive beat."""
    out = []
    for item in _story_sect(brief, 'surfaces'):
        p = _parts(item)
        name = re.sub(r'\(\s*show[- ]only\s*\)', '', p[0] if p else '', flags=re.I).strip()
        if name:
            out.append({'name': name, 'show_only': bool(re.search(r'\bshow[- ]only\b', item, re.I))})
    return out


def must_show(brief):
    """## Must show (one per line), or the frontmatter key must_show: [a, b] / "a; b"."""
    if _has_section(brief, 'must show'):
        return [x for x in _story_sect(brief, 'must show') if x]
    v = str(brief['fields'].get('must_show', '')).strip()
    if v.startswith('[') and v.endswith(']'):
        v = v[1:-1]
    return [x.strip().strip('"\'') for x in re.split(r'[;,]', v) if x.strip().strip('"\'')]


def never_on_screen(brief):
    return [x for x in _story_sect(brief, 'never on screen') if x]


def _num(v):
    """A positive, finite number of seconds, or None."""
    try:
        n = float(str(v).strip().rstrip('sS').strip())
    except (TypeError, ValueError):
        return None
    if not (0 < n < float('inf')):                  # nan, inf, zero and negative numbers are not a length
        return None
    return int(n) if n == int(n) else n


def _bool_word(v):
    """A label text that is only a yes/no word. `rebuilt_interface: "false"` in quotes would be read as the tag text
    "false"; the answer for no tag is false without quotes."""
    return isinstance(v, str) and v.strip().lower() in BOOL_WORDS


def _show(v):
    return ('true' if v else 'false') if isinstance(v, bool) else str(v)


def _validate_story(brief, qa, film, E, W):
    """The v5.3 keys of a v5.3 brief: allowed values, the cap against the target, the outcome sentence, the five label
    answers, the sourced today lines. Appends to E and W; never raises."""
    f = brief['fields']
    for field, allowed in (('genre', tuple(GENRES)), ('register', REGISTERS), ('product_camera', CAMERAS), ('release', RELEASES)):
        v = str(f.get(field, '')).strip().lower()
        if v and v not in allowed:
            E.append('%s "%s" must be one of %s' % (field, v, '|'.join(allowed)))
    genre, release = str(f.get('genre', '')).strip().lower(), str(f.get('release', '')).strip().lower()
    raw_cap = str(f.get('max_length_s', '')).strip()
    cap = _num(raw_cap)
    if raw_cap and cap is None:
        E.append('max_length_s "%s" is not a positive number of seconds' % raw_cap)
    if cap is not None:
        target = _num(f.get('length_s'))
        if target is not None and target > cap:
            E.append('length_s %s is above max_length_s %s — the target has to fit under the hard cap' % (target, cap))
        if genre == 'pitch' and cap > PITCH_CAP_S:
            W.append('max_length_s %s for a pitch — a pitch runs %d s at most; keep the long technical cut as a separate film'
                     % (cap, PITCH_CAP_S))
    out = str(f.get('outcome', '')).strip()
    if out:
        if len(re.findall(r'[.!?](\s|$)', out)) > 1:
            W.append('outcome has more than one sentence — one sentence, in the customer\'s terms')
        if len(words(out)) > 25:
            W.append('outcome is %d words — one sentence the last narrated beat can say (≤ 25 words)' % len(words(out)))
        for p in INTERNAL:
            if p == r'\bimport\b':                  # a customer in trade or logistics says "import" in their own terms
                continue
            m = re.search(p, out)
            if m:
                E.append('outcome contains product vocabulary "%s" — write what the customer gains, in their terms' % m.group())
                break
        banned = [b.lower() for b in BANNED_DEFAULT] + [b.lower() for b in (qa or {}).get('banned_phrases', [])] \
            + [b.lower() for b in _sect(brief, 'bans', 'banned')]
        hit = [b for b in banned if b in out.lower()]
        if hit:
            E.append('outcome uses a banned claim: %s' % hit)
        m = OUTCOME_SPEED.search(out)
        if m:
            W.append('outcome names a response time ("%s") — a measured time is proof and goes in proof_metric; say what the '
                     'customer can now do, or no longer risks' % m.group())
        pm = ' '.join(str(f.get('proof_metric', '')).lower().split())
        if pm and ' '.join(out.lower().split()).rstrip('.') == pm.rstrip('.'):
            W.append('outcome and proof_metric are the same sentence — the outcome is what the customer gains, the '
                     'proof metric is the measurement that shows it')
    lab = f.get('labels')
    if lab not in (None, '') and not isinstance(lab, dict):
        E.append('labels must be five indented answers (synthetic_data, rebuilt_interface, time_lapse, draft, '
                 'close_small_print), not "%s"' % lab)
    elif isinstance(lab, dict):
        for k in LABEL_TEXT:
            v = lab.get(k)
            if v in (None, '') or v is False:
                continue
            if v is True or not isinstance(v, str):
                E.append('labels.%s must be the tag text or false (found %s)' % (k, _show(v)))
            elif _bool_word(v):
                E.append('labels.%s "%s" is in quotes, so it is read as the tag text "%s" — write false without quotes for '
                         'no tag, or the words the tag shows' % (k, v, v))
        for k in LABEL_BOOL:
            v = lab.get(k)
            if v not in (None, '') and not isinstance(v, bool):
                E.append('labels.%s must be true or false (found "%s")' % (k, v))
        if 'forbid' in lab and not isinstance(lab['forbid'], list):
            E.append('labels.forbid must be a list such as [recreated, simulated]')
        unknown = [k for k in lab if k not in LABEL_KEYS + ('forbid',)]
        if unknown:
            W.append('labels has keys the tools do not read: %s' % ', '.join(sorted(unknown)))
        decided = any(re.match(r'\s*label decision\b', n, re.I) for n in _sect(brief, 'notes'))
        if release == 'public' and lab.get('rebuilt_interface') is False and not decided:
            W.append('labels.rebuilt_interface is false on a public film — recommended: a visible tag on any rebuilt '
                     'interface. If no screen is rebuilt, or the owner decided against a tag, write a "Label decision: ..." '
                     'line under ## Notes with the reason, and this warning goes')
    dl = f.get('delivery')
    if dl not in (None, '') and not isinstance(dl, dict):
        E.append('delivery must be two indented answers (dir, title), not "%s"' % dl)
    elif isinstance(dl, dict):
        title = str(dl.get('title', '')).strip()
        if title and re.search(r'[\\/:*?"<>|]', title):
            E.append('delivery.title "%s" has a character a file name cannot carry (\\ / : * ? " < > |)' % title)
        if title and re.search(r'(?i)\bdraft\b|(?:^|[ _-])v\d+\b', title):
            W.append('delivery.title "%s" carries a version or DRAFT — write the clean title; the tools add those while '
                     'the film is a draft' % title)
    if _has_section(brief, 'today'):
        rows = today(brief)
        if not rows:
            W.append('## Today is empty — the film cannot say how the work is done now; one sourced sentence is the baseline '
                     'every result is read against')
        for r in rows:
            head = '## Today "%s…"' % r['statement'][:40]
            if r['basis'] == 'hypothesis':
                (E if release == 'public' else W).append(
                    '%s is a hypothesis — %s' % (head, 'a public film states only a sourced baseline: find the source or cut the line'
                                                 if release == 'public' else 'have the customer confirm it, or find a public source, before it is narrated'))
                continue
            if not r['source'] or not r['named']:           # a year or a date alone is not a source
                E.append('%s has no source — write "statement — source — date" (a link or a publication, customer-stated, '
                         'or hypothesis)' % head)
            elif not r['date']:
                E.append('%s has no date — add the year or the day the source is from' % head)
    if _has_section(brief, 'already covered') and not _story_sect(brief, 'already covered'):
        W.append('## Already covered is empty — list what the existing systems and people already do, so the film does '
                 'not claim a gap they cover')
    if _has_section(brief, 'surfaces'):
        sf = surfaces(brief)
        if not sf:
            W.append('## Surfaces is empty — a recorded product beat has to name a surface from this list')
        elif all(s['show_only'] for s in sf):
            W.append('## Surfaces lists only show-only surfaces — no beat can host a typed question or a click')
    if film is not None:
        _, changed, _ = seed_film(brief, film)
        keys = [c[0] for c in changed if c[0] != 'status']
        if keys:
            W.append('film.json differs from the brief in: %s — the brief is the source: answer it there (a template\'s '
                     'film.json carries suggestions), then run brief.py --seed-film --write' % ', '.join(keys))


# ------------------------------------------------------------------------------------------------ validation
def validate(brief, qa=None, film=None):
    """→ (errors, warnings, questions). Questions are the gaps, phrased for the one-field-per-message protocol.
    film (v5.3, optional): the parsed film.json, to warn when a key the brief seeds has drifted from the brief."""
    E, W, Q = [], [], []
    f = brief['fields']
    for field, question in questions_for(brief):
        if not _answered(brief, field):
            Q.append((field, question))
    if Q:
        E.append('missing fields: %s' % ', '.join(k for k, _ in Q))
    msg = str(f.get('message', '')).strip()
    if msg:
        n = len(words(msg))
        if n > 25:
            E.append('message is %d words — one sentence, one claim (≤ 25 words)' % n)
        if len(re.findall(r'[.!?](\s|$)', msg)) > 1:
            W.append('message has more than one sentence — the film says one thing')
        if re.match(r'\s*(welcome to|introducing)\b', msg, re.I):
            E.append('message opens with "Welcome to / Introducing" — that is a restart, not a claim')
        for p in INTERNAL:
            m = re.search(p, msg)
            if m:
                E.append('message contains subject-internal vocabulary "%s" — write the claim in outcome language' % m.group())
                break
        banned = [b.lower() for b in BANNED_DEFAULT] + [b.lower() for b in (qa or {}).get('banned_phrases', [])] \
            + [b.lower() for b in _sect(brief, 'bans', 'banned')]
        hit = [b for b in banned if b in msg.lower()]
        if hit:
            E.append('message uses a banned claim: %s' % hit)
    dest = str(f.get('destination', '')).lower()
    if dest and dest not in DESTINATIONS:
        E.append('destination "%s" is not one of %s' % (dest, '|'.join(DESTINATIONS)))
    elif dest:
        aspects, (lo, hi), receipt = DESTINATIONS[dest]
        asp = str(f.get('aspect', '')).lower()
        if asp and asp not in aspects:
            E.append('aspect %s does not follow from destination %s (expected %s)' % (asp, dest, ' or '.join(aspects)))
        try:
            L = float(f.get('length_s', 0))
            if L and not (lo <= L <= hi):
                W.append('length_s %.0f is outside the %s range %d–%d s (%s)' % (L, dest, lo, hi, receipt))
        except ValueError:
            E.append('length_s "%s" is not a number of seconds' % f.get('length_s'))
    for field, allowed in (('narration', NARRATION), ('review', REVIEW), ('storyboard', YESNO), ('placeholders', YESNO)):
        v = str(f.get(field, '')).lower()
        if v and v not in allowed:
            E.append('%s "%s" must be one of %s' % (field, v, '|'.join(allowed)))
    cr = ' '.join(str(f.get('credit', '')).split())
    if cr and cr.lower() not in ('none', 'omit', 'false') and cr != CREDIT:
        E.append('credit must read exactly "%s" (found "%s") — use the default verbatim, or none for an explicit omission' % (CREDIT, cr))
    hl = str(f.get('honesty_line', '')).strip()
    if hl and qa is not None and hl.lower() not in [p.lower() for p in qa.get('required_phrases', [])]:
        W.append('honesty_line is not in qa.json required_phrases — run brief.py --seed-qa --write')
    if hl and len(words(hl)) > 14:
        W.append('honesty_line is %d words — one short sentence the narrator can say in ~3 s' % len(words(hl)))
    if not _sect(brief, 'stated'):
        W.append('no "## Stated" section — list what the requester actually said, one field per line, with where it was said')
    if not _sect(brief, 'inferred'):
        W.append('no "## Inferred" section — list the defaults you chose with their receipts; corrections live there')
    if not _sect(brief, 'must-have', 'must have'):
        W.append('no "## Must-haves" — name what the film cannot ship without')
    if not brief['prose'].get('intent') and not _sect(brief, 'intent'):
        W.append('no "## Intent" prose — the chosen telling and tone in the requester\'s own words')
    if not any('integration' in n.lower() for n in _sect(brief, 'notes')):
        W.append('no integration check in ## Notes — look for the consequence the combined answers create that no single answer showed')
    if is_story(brief):
        _validate_story(brief, qa, film, E, W)
    return E, W, Q


def _flat(fields):
    """Frontmatter fields with the two nested maps (labels, delivery) flattened to dotted keys, in file order."""
    out = {}
    for k, v in fields.items():
        if isinstance(v, dict):
            for kk, vv in v.items():
                out['%s.%s' % (k, kk)] = _show(vv)
        else:
            out[k] = v
    return out


def summary(brief):
    """Stated vs inferred, as two groups. Stated = fields named in ## Stated; everything else in the frontmatter is inferred
    unless ## Inferred claims it (then its receipt is printed)."""
    f = _flat(brief['fields'])
    stated = {}
    for item in _sect(brief, 'stated'):
        k = re.split(r'\s[—–-]\s', item, maxsplit=1)[0].strip().lower().replace(' ', '_')
        stated[k] = item
    inferred_notes = {}
    for item in _sect(brief, 'inferred'):
        k = item.split()[0].strip().lower() if item.split() else ''
        inferred_notes[k] = item
    out_s, out_i = [], []
    for k, v in f.items():
        if k in stated:
            out_s.append('%-14s %s   ← %s' % (k, v, stated[k].split('—', 2)[-1].strip() if '—' in stated[k] else 'stated'))
        else:
            out_i.append('%-14s %s   ← %s' % (k, v, inferred_notes.get(k, 'default').split('—', 1)[-1].strip() if k in inferred_notes else 'default'))
    if 'aspect' not in f and str(f.get('destination', '')).lower() in DESTINATIONS:
        out_i.append('%-14s %s   ← derived from destination %s' % ('aspect', DESTINATIONS[f['destination'].lower()][0][0], f['destination']))
    return out_s, out_i


def seed_qa(brief, qa=None):
    """qa.json additions derived from the brief (merge, never replace)."""
    qa = dict(qa or {})
    f = brief['fields']
    req = list(qa.get('required_phrases', []))
    if f.get('honesty_line') and f['honesty_line'] not in req:
        req.append(f['honesty_line'])
    ban = list(qa.get('banned_phrases', []))
    for b in _sect(brief, 'bans', 'banned') + BANNED_DEFAULT:
        if b.lower() not in [x.lower() for x in ban]:
            ban.append(b)
    qa.update({'required_phrases': req, 'banned_phrases': ban, 'brief': qa.get('brief', 'BRIEF.md'),
               'design': qa.get('design', 'design.md'), 'storyboard': qa.get('storyboard', 'STORYBOARD.md'),
               'hook_banned_tokens': qa.get('hook_banned_tokens', HOOK_BANNED_TOKENS)})
    return qa


def seed_claims(brief, claims=None):
    """A first claims.json, or the one given with the honesty line added. For a v5.3 brief the new file carries the
    keys "numbers", "words" and "not_claims", which switch the four claims rows of QA on; a 5.2.6 brief gets the
    file it got before."""
    fresh = {'_comment': 'Every figure or claim the narration makes, with where it is visible on screen. '
                         "'phrase' must appear verbatim in vo_script.py.", 'claims': []}
    if is_story(brief):
        fresh.update({'numbers': [], 'words': [], 'not_claims': []})
    fresh['dropped_from_the_original_narration'] = []
    claims = dict(claims or fresh)
    hl = brief['fields'].get('honesty_line')
    if hl and not any(c.get('phrase') == hl for c in claims['claims']):
        claims['claims'].insert(0, {'phrase': hl, 'source': 'title card caption (shown while it is spoken)'})
    return claims


def seed_film(brief, film=None):
    """(v5.3) film.json keys the brief answers → (film, changed, held). Merge, never replace: only genre, register,
    product_camera, max_length_s, destination (the brief's release), labels, delivery and a first `status: draft` are
    touched. changed = [(key, old, new)]. held = [(field, why)] for answers that are missing or not valid: they are not
    written, and labels is written only when all five answers are there (no partial object, no default)."""
    film = dict(film or {})
    f = brief['fields']
    changed, held = [], []
    if not is_story(brief):
        return film, changed, held

    def put(key, value):
        if film.get(key) != value:
            changed.append((key, film.get(key), value)); film[key] = value

    for key, src, allowed in (('genre', 'genre', tuple(GENRES)), ('register', 'register', REGISTERS),
                              ('product_camera', 'product_camera', CAMERAS), ('destination', 'release', RELEASES)):
        v = str(f.get(src, '')).strip().lower()
        if not v:
            held.append((src, 'not answered'))
        elif v not in allowed:
            held.append((src, '"%s" is not one of %s' % (v, '|'.join(allowed))))
        else:
            put(key, v)
    cap = _num(f.get('max_length_s'))
    if cap is None:
        held.append(('max_length_s', 'not answered' if not str(f.get('max_length_s', '')).strip() else 'not a positive number'))
    else:
        put('max_length_s', cap)
    lab = f.get('labels')
    bad = []
    for k in LABEL_KEYS:
        v = lab.get(k) if isinstance(lab, dict) else None
        if v in (None, ''):
            bad.append((k, 'not answered'))
        elif k in LABEL_BOOL and not isinstance(v, bool):
            bad.append((k, 'must be true or false'))
        elif k in LABEL_TEXT and (v is True or not isinstance(v, (str, bool)) or _bool_word(v)):
            bad.append((k, 'must be the tag text or false'))
    if bad:
        held += [('labels.' + k, why) for k, why in bad]
    else:
        out = {k: lab[k] for k in LABEL_KEYS}
        out['forbid'] = list(lab['forbid']) if isinstance(lab.get('forbid'), list) else list(FORBID_DEFAULT)
        put('labels', out)
    dl = f.get('delivery')
    miss = [k for k in DELIVERY_KEYS if not isinstance(dl, dict) or not str(dl.get(k, '')).strip()]
    if miss:
        held += [('delivery.' + k, 'not answered') for k in miss]
    elif re.search(r'[\\/:*?"<>|]', str(dl['title'])):
        held.append(('delivery.title', 'has a character a file name cannot carry'))
    else:
        put('delivery', {k: str(dl[k]).strip() for k in DELIVERY_KEYS})
    if 'status' not in film:
        put('status', 'draft')
    return film, changed, held


# ------------------------------------------------------------------------------------------------ CLI
def _load(path):
    if path and os.path.exists(path):
        with open(path, encoding='utf-8') as fh:
            return json.load(fh)
    return None


def main(argv):
    if '--selftest' in argv:
        return selftest()
    pos = [a for a in argv if not a.startswith('--')]
    path = next((a for a in pos if a.lower().endswith('.md')), 'BRIEF.md')
    if not os.path.exists(path):
        print('missing %s — scaffold it from templates/BRIEF.example.md and answer the questions one at a time' % path)
        table = dict(QUESTIONS + STORY_QUESTIONS)                 # a new brief is a v5.3 brief: it is asked everything
        for field in ORDER_V53:
            print('  ? %-13s %s' % (field, table[field]))
        return 2
    proj = os.path.dirname(os.path.abspath(path))
    brief = parse(open(path, encoding='utf-8').read())
    if '--json' in argv:
        print(json.dumps(brief, indent=1, ensure_ascii=False)); return 0
    if '--seed-qa' in argv:
        qp = next((a for a in pos if a.endswith('.json')), os.path.join(proj, 'qa.json'))
        qa = seed_qa(brief, _load(qp))
        if '--write' in argv:
            json.dump(qa, open(qp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); print('merged into ' + qp)
        else:
            print(json.dumps(qa, indent=1, ensure_ascii=False))
        return 0
    if '--seed-claims' in argv:
        cp = next((a for a in pos if a.endswith('.json')), os.path.join(proj, 'claims.json'))
        cl = seed_claims(brief, _load(cp))
        if '--write' in argv:
            json.dump(cl, open(cp, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); print('merged into ' + cp)
        else:
            print(json.dumps(cl, indent=1, ensure_ascii=False))
        return 0
    if '--seed-film' in argv:
        fp = next((a for a in pos if a.endswith('.json')), os.path.join(proj, 'film.json'))
        if not is_story(brief):
            print('no v5.3 story key in %s — nothing to seed (film.json is left as it is)' % path)
            return 0
        fl, changed, held = seed_film(brief, _load(fp))
        if '--write' in argv:
            with open(fp, 'w', encoding='utf-8') as fh:
                json.dump(fl, fh, indent=1, ensure_ascii=False)
            print('merged into ' + fp)
        else:
            print(json.dumps(fl, indent=1, ensure_ascii=False))
        out = sys.stdout if '--write' in argv else sys.stderr       # keep the printed JSON clean for a pipe
        for key, old, new in changed:
            print('  set   %s: %s -> %s' % (key, json.dumps(old, ensure_ascii=False), json.dumps(new, ensure_ascii=False)), file=out)
        for field, why in held:
            print('  HELD  %s — %s; not written (answer it in %s)' % (field, why, os.path.basename(path)), file=out)
        if '--write' in argv and any(c[0] == 'delivery' for c in changed) and os.path.exists(os.path.join(HERE, 'deliver.py')):
            print('  next  python tools/deliver.py draft --write   (names the draft output from the delivery title)')
        return 1 if held else 0
    if '--summary' in argv:
        s, i = summary(brief)
        print('STATED by the requester'); print('\n'.join('  ' + x for x in s) or '  (nothing — every field is inferred)')
        print('INFERRED or defaulted (corrections live here)'); print('\n'.join('  ' + x for x in i) or '  (nothing)')
        print('\nRevision is not confirmation: after any correction, present this summary again and wait for a yes.')
        return 0
    qa = _load(os.path.join(proj, 'qa.json'))
    story = is_story(brief)
    E, W, Q = validate(brief, qa, film=_load(os.path.join(proj, 'film.json')) if story else None)
    f = brief['fields']
    print('BRIEF  %s  v%s' % (path, f.get('version', 1)))
    if f.get('message'):
        print('This film tells %s that %s' % (f.get('audience', '[audience]'), f['message']))
    if story:
        print('  v5.3 story keys: %s film%s, cap %s s, release %s; %d today line(s), %d surface(s), %d never-on-screen term(s), '
              '%d must-show item(s)' % (f.get('genre') or '[genre]', (' in the %s register' % f['register']) if f.get('register') else '',
                                        f.get('max_length_s') or '[none]', f.get('release') or '[release]', len(today(brief)),
                                        len(surfaces(brief)), len(never_on_screen(brief)), len(must_show(brief))))
    else:
        print('  v5.3 story keys: not configured - skipped (a brief that names a genre is asked the v5.3 questions: '
              'references/story-structure.md)')
    for w in W:
        print('  WARN  ' + w)
    for e in E:
        print('  FAIL  ' + e)
    if Q:
        print('\nGaps, as questions (ask one per message; recommended option first):')
        for field, q in Q:
            print('  ? %-13s %s' % (field, q))
    print('\n%s  (%d errors, %d warnings, %d open questions)' % ('BRIEF OK' if not E else 'BRIEF INCOMPLETE', len(E), len(W), len(Q)))
    return 1 if E else 0


# ------------------------------------------------------------------------------------------------ selftest
# A 5.2.6 brief, frozen: it carries no v5.3 key (## Never on screen predates v5.3). The fingerprint was taken from the
# 5.2.6 tool on this exact text, so the selftest fails if a 5.2.6 project is ever asked, warned or seeded differently.
_LEGACY_BRIEF = '''---
name: film
version: 1
message: "A question that took a day now takes a minute, on data the team already trusts."
audience: "operations leads and the analysts who serve them"
destination: booth
aspect: 1920x1080
length_s: 150
angle: "one Monday, two people, one question"
  note: an indented line under a plain key was ignored on 5.2.6 and still is
narration: restructured
voices: 4
honesty_line: "Acme is fictional, and so is its data."
review: with-me
storyboard: yes
placeholders: no
credit: "Crafted with FDE Demo Builder · by Ahmed Awan"
---

## Intent
One Monday, two people, one question.

## Stated
- message — "a question that took a day now takes a minute" — the request
- review — with me — "show me the plan first"

## Inferred
- aspect 1920x1080 — derived from destination: booth
- voices 4 — narrator, analyst, operations lead, the product's own voice

## Must-haves
- the on-screen question spoken verbatim

## Never on screen
- Acme Air

## Bans
- plain English
- instantly

## Notes
- Integration check: four voices leave about two seconds between acts.
'''
_LEGACY_FINGERPRINT = 'fd7f14fbb8c0e6ab'

# A v5.3 brief (fictional): every story key answered. The rule fixtures below change one line of it at a time.
_V53_BRIEF = '''---
name: film
version: 1
message: "A question that took a day now takes a minute, on data the team already trusts."
audience: "operations leads"
genre: proof
destination: session
release: customer
aspect: 1920x1080
length_s: 120
max_length_s: 150
register: boardroom
angle: "one Monday, one question"
outcome: "The operations lead knows which regions missed their delivery target before the Monday review starts."
proof_metric: "three regions over target on the answer card, on recorded take 2"
narration: restructured
voices: 2
honesty_line: "Acme is fictional, and so is its data."
product_camera: locked
labels:                                 # five answers
  synthetic_data: "Fictional company · synthetic data"   # the tag text
  rebuilt_interface: false
  time_lapse: true
  draft: true
  close_small_print: "For discussion only"
delivery:
  dir: "../deliveries"
  title: "Acme Monday Review"
review: with-me
storyboard: yes
placeholders: no
credit: "Crafted with FDE Demo Builder · by Ahmed Awan"
---

## Intent
One Monday, one question.

## Stated
- message — "a question that took a day now takes a minute" — the request

## Inferred
- genre proof — one question answered on the recorded console

## Must-haves
- the question typed word for word

## Today
- The Monday question goes to an analyst and comes back the next day — Acme Operations Review 2026, page 14 — 2026
- Two analysts cover six regions — customer-stated (operations lead, planning call) — 2026-09-28

## Already covered
- the weekly report already carries the figure, one day later

## Surfaces
- Acme Console chat — where the operations lead asks — interactive
- Acme Console notebook — where the analyst builds — show only

## Never on screen
<!-- the recording is synthetic: nothing to list -->

## Must show
- the answer card with its figure
- the notebook's output row

## Bans
- single source of truth

## Notes
- Integration check: two voices and a boardroom register leave no room for a second story.
'''


def _fingerprint(text):
    """What a 5.2.6 project gets from this tool: the parse, the findings with and without qa.json, the questions, the
    summary and both seeds, as one short hash."""
    import hashlib
    qa = {'required_phrases': ['fictional'], 'banned_phrases': ['guaranteed']}
    b = parse(text)
    E1, W1, Q1 = validate(parse(text))
    E2, W2, Q2 = validate(parse(text), qa)
    obj = {'parse': b, 'noqa': [E1, W1, [k for k, _ in Q1]], 'qa': [E2, W2, [k for k, _ in Q2]],
           'summary': [list(x) for x in summary(b)], 'seed_qa': seed_qa(b, qa), 'seed_claims': seed_claims(b)}
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()[:16]


def selftest():
    import contextlib, io, shutil, tempfile
    ok = True

    def t(cond, label):
        nonlocal ok
        print('  %s  %s' % ('ok  ' if cond else 'FAIL', label)); ok = ok and bool(cond)

    def has(rows, needle):
        return any(needle in r for r in rows)

    # ---- the shipped example (only inside the plugin tree: a scaffolded project has no templates/ folder)
    tpl = os.path.join(TEMPLATES, 'BRIEF.example.md')
    if os.path.exists(tpl):
        text = open(tpl, encoding='utf-8').read()
        b = parse(text)
        E, W, Q = validate(b, {'required_phrases': ['fictional'], 'banned_phrases': []})
        for e in E:
            print('      unexpected: ' + e)
        t(not E and not Q, 'template brief validates (%d warnings)' % len(W))
        t(any('honesty_line is not in qa.json' in w for w in W), 'warns when the honesty line is not yet a required phrase')
        # each field is replaced by its key, whatever the example says there: a reworded example needs no edit here
        bad, hits = text, []
        for key, value in (('message', '"Introducing spark.table() for the groupBy in plain English"'), ('credit', '"Made with FDE Demo Builder"'),
                           ('destination', 'linkedin'), ('aspect', '1080x1920'), ('honesty_line', '')):
            bad, n = re.subn(r'(?m)^%s:.*$' % key, ('%s: %s' % (key, value)).rstrip(), bad)
            hits.append(n)
        t(hits == [1] * len(hits), 'the example brief has one line for each field the next rows change (message, credit, destination, aspect, honesty_line)')
        E2, W2, Q2 = validate(parse(bad))
        t(any('Welcome to / Introducing' in e for e in E2), 'rejects a "Introducing" message')
        t(any('subject-internal' in e for e in E2), 'rejects identifiers in the one claim')
        t(any('banned claim' in e for e in E2), 'rejects a banned claim in the message')
        t(any('credit must read exactly' in e for e in E2), 'rejects a reworded credit')
        t(any('aspect' in e for e in E2), 'checks the aspect against the destination')
        t([k for k, _ in Q2] == ['honesty_line'], 'prints the missing field as a question: %s' % [k for k, _ in Q2])
        s, i = summary(b)
        # the fields the example's own ## Stated section names, and the frontmatter fields in file order (labels and delivery by their dotted names)
        named = {re.split(r'\s[—–-]\s', x, maxsplit=1)[0].strip().lower().replace(' ', '_') for x in _sect(b, 'stated')}
        flat = list(_flat(b['fields']))
        t(named and [x.split()[0] for x in s] == [k for k in flat if k in named] and [x.split()[0] for x in i] == [k for k in flat if k not in named],
          'summary splits stated (%d) from inferred (%d) as the example\'s ## Stated names them; a label answer is listed by its own name' % (len(s), len(i)))
        honesty, own_bans = b['fields']['honesty_line'], _sect(b, 'bans', 'banned')
        qa = seed_qa(b, {'required_phrases': ['fictional'], 'banned_phrases': ['guaranteed']})
        t(honesty and honesty in qa['required_phrases'] and own_bans and all(x in qa['banned_phrases'] for x in own_bans)
          and all(x in qa['banned_phrases'] for x in BANNED_DEFAULT) and qa['banned_phrases'][0] == 'guaranteed' and qa['brief'] == 'BRIEF.md',
          'seed_qa merges the honesty line, the brief\'s own bans and the standard list into qa.json')
        cl = seed_claims(b)
        t(cl['claims'][0]['phrase'] == honesty, 'seed_claims puts the honesty line first')
        qx = _load(os.path.normpath(os.path.join(TEMPLATES, '..', 'qa.example.json')))
        t(qx is not None and qx.get('banned_phrases') == BANNED_DEFAULT,
          'one banned-phrase list: qa.example.json ships the same %d phrases as BANNED_DEFAULT, in the same order' % len(BANNED_DEFAULT))
        fx = _load(os.path.normpath(os.path.join(TEMPLATES, '..', 'film.example.json')))
        _, chg, held = seed_film(b, fx)
        t(fx is not None and not chg and not held, 'film.example.json already carries every key the example brief seeds (changed %s, held %s)'
          % ([c[0] for c in chg], [h[0] for h in held]))
    else:
        print('  note  templates/BRIEF.example.md is not here (a scaffolded project) - the example checks are skipped')

    # ---- 5.2.6 behaviour is unchanged for a brief without a v5.3 key
    lb = parse(_LEGACY_BRIEF)
    t(not is_story(lb) and questions_for(lb) == QUESTIONS and 'note' not in lb['fields'],
      '5.2.6 brief: no story key (## Never on screen does not make one), the thirteen legacy questions, indented lines ignored')
    t(_fingerprint(_LEGACY_BRIEF) == _LEGACY_FINGERPRINT,
      '5.2.6 brief: parse, findings, questions, summary and seeds equal the 5.2.6 tool (fingerprint %s)' % _fingerprint(_LEGACY_BRIEF))
    El, Wl, Ql = validate(parse(re.sub(r'(?m)^voices:.*$', 'voices:', _LEGACY_BRIEF)))
    t([k for k, _ in Ql] == ['voices'], '5.2.6 brief with one gap is asked that one field and no v5.3 question: %s' % [k for k, _ in Ql])
    fl, chg, held = seed_film(lb, {'name': 'film', 'fps': 30})
    t(fl == {'name': 'film', 'fps': 30} and not chg and not held, '5.2.6 brief: --seed-film changes nothing')
    near_miss = parse(_LEGACY_BRIEF.replace('## Must-haves', "## Today's plan\n- ship the booth film\n\n## Surfacing notes\n- none\n\n## Must-haves"))
    t(not is_story(near_miss) and today(near_miss) == [] and is_story(parse(_LEGACY_BRIEF + '\n## Surfaces (product)\n- Acme Console chat\n')),
      'a 5.2.6 heading that only starts like a new one (## Today\'s plan, ## Surfacing notes) does not make a v5.3 brief; ## Surfaces (product) does')

    # ---- a complete v5.3 brief
    def v(text, qa=None, film=None):
        return validate(parse(text), qa, film)

    vb = parse(_V53_BRIEF)
    t(all(seed_claims(vb).get(k) == [] for k in ('numbers', 'words', 'not_claims')) and not any(k in seed_claims(lb) for k in ('numbers', 'words', 'not_claims'))
      and seed_claims(vb, {'claims': []}) == seed_claims(lb, {'claims': []}) and list(seed_claims(vb))[-1] == 'dropped_from_the_original_narration',
      'seed_claims: a new claims.json of a v5.3 brief carries "numbers", "words" and "not_claims" (the claims rows are then on); a 5.2.6 brief and an existing file do not gain them')
    E, W, Q = v(_V53_BRIEF)
    for x in E + W:
        print('      unexpected: ' + x)
    t(is_story(vb) and not E and not W and not Q, 'v5.3 brief: complete, 0 errors, 0 warnings, 0 open questions')
    lab = vb['fields']['labels']
    t(lab == {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False, 'time_lapse': True, 'draft': True,
              'close_small_print': 'For discussion only'} and vb['fields']['delivery'] == {'dir': '../deliveries', 'title': 'Acme Monday Review'},
      'frontmatter: labels and delivery read as maps; false and true are booleans, tag text stays text, comments are dropped')
    t([q[0] for q in questions_for(vb)] == ORDER_V53 and set(ORDER_V53) == set(REQUIRED) | set(STORY_FIELDS),
      'v5.3 brief is asked %d fields: the thirteen legacy ones plus %d story ones, run-shape questions last' % (len(ORDER_V53), len(STORY_FIELDS)))

    # ---- allowed values
    for field, good, wrong in (('genre', 'proof', 'trailer'), ('register', 'boardroom', 'loud'), ('product_camera', 'locked', 'handheld'),
                               ('release', 'customer', 'everyone')):
        Ex = v(_V53_BRIEF.replace('%s: %s' % (field, good), '%s: %s' % (field, wrong)))[0]
        t(has(Ex, '%s "%s" must be one of' % (field, wrong)) and not has(E, field + ' "'), '%s: "%s" fails, "%s" passes' % (field, wrong, good))

    # ---- the cap
    t(has(v(_V53_BRIEF.replace('max_length_s: 150', 'max_length_s: soon'))[0], 'not a positive number'), 'max_length_s: a word fails')
    t(all(has(v(_V53_BRIEF.replace('max_length_s: 150', 'max_length_s: ' + x))[0], 'not a positive number') for x in ('inf', 'nan', '0', '-5'))
      and _num('inf') is None and _num('150s') == 150 and _num(92.5) == 92.5,
      'max_length_s: inf, nan, zero and a negative number are reported, not raised; "150s" is read as 150')
    Ec = v(_V53_BRIEF.replace('max_length_s: 150', 'max_length_s: 100'))[0]
    Ee = v(_V53_BRIEF.replace('max_length_s: 150', 'max_length_s: 120'))[0]
    t(has(Ec, 'length_s 120 is above max_length_s 100') and not has(Ee, 'above max_length_s'),
      'cap: a target of 120 s above a cap of 100 s fails; a target equal to the cap passes')
    pitch = _V53_BRIEF.replace('genre: proof', 'genre: pitch')
    Wp = v(pitch)[1]
    Wq = v(pitch.replace('\nlength_s: 120\n', '\nlength_s: 110\n').replace('max_length_s: 150', 'max_length_s: 120'))[1]
    t(has(Wp, 'a pitch runs 120 s at most') and not has(Wq, 'a pitch runs'), 'pitch: a cap of 150 s warns, a cap of 120 s does not')

    # ---- the outcome sentence
    o = 'outcome: "The operations lead knows which regions missed their delivery target before the Monday review starts."'
    W1 = v(_V53_BRIEF.replace(o, 'outcome: "The lead knows the late regions. The review starts on time."'))[1]
    E2 = v(_V53_BRIEF.replace(o, 'outcome: "Late regions are found, guaranteed."'))[0]
    E3 = v(_V53_BRIEF.replace(o, 'outcome: "One SQL query names the late regions."'))[0]
    W4 = v(_V53_BRIEF.replace(o, 'outcome: "Three regions over target on the answer card, on recorded take 2."'))[1]
    t(has(W1, 'outcome has more than one sentence') and has(E2, 'outcome uses a banned claim') and has(E3, 'outcome contains product vocabulary')
      and has(W4, 'outcome and proof_metric are the same sentence'),
      'outcome: two sentences warn, a banned claim fails, product vocabulary fails, a copy of the proof metric warns')
    W5 = v(_V53_BRIEF.replace(o, 'outcome: "The operations lead gets her answer in under a minute."'))[1]
    W6 = v(_V53_BRIEF.replace(o, 'outcome: "Planners decide faster with the figures in one place."'))[1]
    E7, W7, _ = v(_V53_BRIEF.replace(o, 'outcome: "The yard clears import containers a day sooner, before the second shift starts."'))
    t(has(W5, 'outcome names a response time ("a minute")') and has(W6, 'outcome names a response time ("faster")') and not has(W, 'response time')
      and not has(E7, 'product vocabulary') and not has(W7, 'response time'),
      'outcome: a response time in seconds or minutes warns (it is proof, not the outcome); "a day sooner", "the second shift" and the '
      'word "import" in a trade customer\'s own terms do not')

    # ---- the five label answers
    Em, _, Qm = v(_V53_BRIEF.replace('  draft: true\n', ''))
    t([k for k, _ in Qm] == ['labels.draft'] and has(Em, 'missing fields: labels.draft'),
      'labels: a missing answer is an open question (labels.draft); rebuilt_interface: false counts as answered')
    En, _, Qn = v(_V53_BRIEF.replace('labels:                                 # five answers', 'labels: none'))
    t(has(En, 'labels must be five indented answers') and [k for k, _ in Qn] == ['labels.' + k for k in LABEL_KEYS],
      'labels: a one-word answer is refused and all five are asked')
    t(has(v(_V53_BRIEF.replace('time_lapse: true', 'time_lapse: sometimes'))[0], 'labels.time_lapse must be true or false')
      and has(v(_V53_BRIEF.replace('synthetic_data: "Fictional company · synthetic data"', 'synthetic_data: true'))[0],
              'labels.synthetic_data must be the tag text or false'),
      'labels: time_lapse takes true or false, synthetic_data takes the tag text or false')
    quoted = _V53_BRIEF.replace('rebuilt_interface: false', 'rebuilt_interface: "false"')
    flq, _, heldq = seed_film(parse(quoted), {})
    t(has(v(quoted)[0], 'labels.rebuilt_interface "false" is in quotes') and 'labels' not in flq and ('labels.rebuilt_interface', 'must be the tag text or false') in heldq
      and parse(_V53_BRIEF.replace('rebuilt_interface: false', 'rebuilt_interface: No'))['fields']['labels']['rebuilt_interface'] is False,
      'labels: "false" in quotes is refused (it would be seeded as the tag text "false"); false, no and none without quotes mean no tag')
    pub = _V53_BRIEF.replace('release: customer', 'release: public')
    Wpub = v(pub)[1]
    Wtag = v(pub.replace('rebuilt_interface: false', 'rebuilt_interface: "Rebuilt interface"'))[1]
    Wdec = v(pub.replace('## Notes\n', '## Notes\n- Label decision: no screen in this film is rebuilt; every product beat is a recording.\n'))[1]
    t(has(Wpub, 'labels.rebuilt_interface is false on a public film') and not has(Wtag, 'rebuilt_interface') and not has(W, 'rebuilt_interface')
      and not has(Wdec, 'rebuilt_interface'),
      'labels: no tag on a public film warns with the recommendation; a tag, a customer film, or a written label decision does not')

    # ---- delivery
    Ed = v(_V53_BRIEF.replace('title: "Acme Monday Review"', 'title: "Acme: Monday Review"'))[0]
    Wd = v(_V53_BRIEF.replace('title: "Acme Monday Review"', 'title: "Acme Monday Review v2"'))[1]
    t(has(Ed, 'delivery.title') and has(Wd, 'carries a version or DRAFT') and not has(W, 'delivery'),
      'delivery: a title with a colon fails, a title with a version warns, a clean title passes')

    # ---- ## Today
    line = '- Two analysts cover six regions — customer-stated (operations lead, planning call) — 2026-09-28'
    Et = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions'))[0]
    Eu = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions — the operations handbook'))[0]
    Wh = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions — hypothesis'))
    Eh = v(pub.replace(line, '- Two analysts cover six regions — hypothesis'))[0]
    We = v(re.sub(r'(?s)## Today\n.*?\n\n', '## Today\n\n', _V53_BRIEF))[1]
    t(has(Et, 'has no source') and has(Eu, 'has no date') and has(Wh[1], 'is a hypothesis') and not has(Wh[0], 'hypothesis')
      and has(Eh, 'is a hypothesis') and has(We, '## Today is empty'),
      'today: no source fails, no date fails, a hypothesis warns and fails on a public film, an empty section warns')
    Ey = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions — 2024'))[0]
    Ez = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions — 2026-09-28 — customer-stated (operations lead)'))[0]
    Ea = v(_V53_BRIEF.replace(line, '- Two analysts cover six regions - Acme annual report, p. 12 - 2025'))[0]
    t(has(Ey, 'has no source') and not has(Ez, '## Today') and not has(Ea, '## Today'),
      'today: a year alone is not a source; the date may come before the source; " - " separates as well as a long dash')
    rows = today(vb)
    t([r['basis'] for r in rows] == ['public-source', 'customer-stated'] and [r['date'] for r in rows] == ['2026', '2026']
      and rows[0]['source'] == 'Acme Operations Review 2026, page 14', 'today: source, date and basis are read from each line')

    # ---- the other sections
    Wa = v(re.sub(r'(?s)## Already covered\n.*?\n\n', '## Already covered\n\n', _V53_BRIEF))[1]
    Ws = v(re.sub(r'(?s)## Surfaces\n.*?\n\n', '## Surfaces\n\n', _V53_BRIEF))[1]
    Wo = v(_V53_BRIEF.replace('where the operations lead asks — interactive', 'where the operations lead asks — show only'))[1]
    t(has(Wa, '## Already covered is empty') and has(Ws, '## Surfaces is empty') and has(Wo, 'only show-only surfaces'),
      'sections: an empty Already covered warns, an empty Surfaces warns, a list of show-only surfaces warns')
    _, _, Qs = v(re.sub(r'(?s)## Surfaces\n.*?\n\n', '', _V53_BRIEF))
    t([k for k, _ in Qs] == ['## Surfaces'] and not has([k for k, _ in Q], 'Never on screen'),
      'sections: a missing ## Surfaces is an open question; ## Never on screen with only a comment is the answer "none"')
    t(surfaces(vb) == [{'name': 'Acme Console chat', 'show_only': False}, {'name': 'Acme Console notebook', 'show_only': True}]
      and must_show(vb) == ['the answer card with its figure', "the notebook's output row"] and never_on_screen(vb) == []
      and never_on_screen(lb) == ['Acme Air'], 'accessors: surfaces (with show only), must show, never on screen')
    inline = parse(re.sub(r'(?s)## Must show\n.*?\n\n', '', _V53_BRIEF).replace('product_camera: locked', 'product_camera: locked\nmust_show: [the answer card, the notebook row]'))
    t(must_show(inline) == ['the answer card', 'the notebook row'] and _answered(inline, '## Must show') is False,
      'must_show: the frontmatter list form is read when the section is absent (the section is then still asked)')

    # ---- --seed-film
    fl, chg, held = seed_film(vb, {'name': 'film', 'fps': 30})
    t(fl == {'name': 'film', 'fps': 30, 'genre': 'proof', 'register': 'boardroom', 'product_camera': 'locked', 'destination': 'customer',
             'max_length_s': 150, 'labels': dict(lab, forbid=FORBID_DEFAULT), 'delivery': {'dir': '../deliveries', 'title': 'Acme Monday Review'},
             'status': 'draft'} and not held and len(chg) == 8,
      'seed_film: genre, register, product_camera, max_length_s, destination (from release), labels with forbid, delivery, status draft')
    fl2, chg2, _ = seed_film(vb, dict(fl, status='approved'))
    t(fl2['status'] == 'approved' and not chg2, 'seed_film: a second run changes nothing and never resets status: approved')
    fl3, _, held3 = seed_film(parse(_V53_BRIEF.replace('  draft: true\n', '').replace('genre: proof', 'genre: trailer')), {})
    t('labels' not in fl3 and 'genre' not in fl3 and ('labels.draft', 'not answered') in held3 and any(h[0] == 'genre' for h in held3)
      and fl3.get('register') == 'boardroom', 'seed_film: an incomplete labels answer and an invalid genre are held, not written; the rest is')
    t(not has(v(_V53_BRIEF, None, fl)[1], 'film.json differs') and has(v(_V53_BRIEF, None, dict(fl, genre='pitch'))[1], 'film.json differs from the brief in: genre'),
      'validate: a film.json that drifted from the brief warns; a seeded one does not')

    # ---- the command line, in a temporary project that is deleted afterwards
    tmp = tempfile.mkdtemp(prefix='brief_')
    try:
        bp, fp = os.path.join(tmp, 'BRIEF.md'), os.path.join(tmp, 'film.json')

        def cli(args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
                rc = main(args)
            return rc, buf.getvalue()

        open(bp, 'w', encoding='utf-8').write(_V53_BRIEF)
        json.dump({'name': 'film'}, open(fp, 'w', encoding='utf-8'))
        rc, out = cli([bp, '--seed-film', '--write'])
        t(rc == 0 and _load(fp)['destination'] == 'customer' and 'set   genre' in out, 'cli --seed-film --write: exit 0, film.json merged')
        rc, out = cli([bp])
        t(rc == 0 and 'BRIEF OK' in out and 'v5.3 story keys: proof film in the boardroom register, cap 150 s, release customer' in out
          and 'film.json differs' not in out, 'cli: a complete v5.3 brief prints its story line and BRIEF OK')
        open(bp, 'w', encoding='utf-8').write(_V53_BRIEF.replace('  draft: true\n', ''))
        rc, out = cli([bp, '--seed-film'])
        t(rc == 1 and 'HELD  labels.draft' in out, 'cli --seed-film: exit 1 while an answer is held')
        rc, out = cli([bp])
        t(rc == 1 and 'BRIEF INCOMPLETE' in out and '? labels.draft' in out, 'cli: the missing label answer is printed as a question, exit 1')
        open(bp, 'w', encoding='utf-8').write(_LEGACY_BRIEF)
        json.dump({'name': 'film'}, open(fp, 'w', encoding='utf-8'))
        rc, out = cli([bp, '--seed-film', '--write'])
        rc2, out2 = cli([bp])
        t(rc == 0 and _load(fp) == {'name': 'film'} and rc2 == 0 and 'not configured - skipped' in out2 and '0 open questions' in out2,
          'cli: a 5.2.6 brief passes with the "not configured - skipped" note and its film.json is left alone')
        rc, out = cli([os.path.join(tmp, 'NONE.md')])
        t(rc == 2 and '? genre' in out and '? labels.rebuilt_interface' in out, 'cli: no brief yet prints every question, exit 2')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nbrief.py selftest: %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
