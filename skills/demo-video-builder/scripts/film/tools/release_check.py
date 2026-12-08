# -*- coding: utf-8 -*-
"""release_check.py — what stands between a finished film and its release (v5.3, release area).

    python tools/release_check.py [--project DIR] [--film PATH] [--destination internal|customer|public]
                                  [--post FILE] [--no-scan] [--scan-fps 1.0] [--scan-budget 900]
                                  [--backend auto|winocr|rapidocr|none] [--json]
    python tools/release_check.py --selftest
    exit 0 nothing to fix first · 1 "fix first" is not empty · 2 usage (no project, no film, a span or a review patch)

Reads the media ledger, claims.json, the finished film, the review sign-offs and, when given, the text of the post that
will carry the film. Writes out/RELEASE_CHECK.md and out/release_check.json. Both name the film's sha256: the report is
about that one file and no other. A cut-down (--film <a file tools/cutdown.py built>) gets its own record in
out/cuts/<name>/, so checking a cut never replaces the long film's record. A span or a review patch (tools/span.py)
is refused: a release check reads the film of one full render. The report has three parts and never says the film
is safe:

    No blocker                   what was checked and found in order, with what it was checked against
    Fix first                    what would be wrong to release as it is, each with the way to put it right
    Only the owner can confirm   what a tool cannot know: a permission, a judgement, an approval given elsewhere

WHAT IS CHECKED (the destination is film.json "destination", or --destination to ask "what if this went public?")
  voice licence      every narration file on record may be shown to the destination (tools/ledger.py: a generated voice is
                     on record for internal and customer showings until a person has recorded that the service's terms
                     allow publishing; only then does the line under "No blocker" call it cleared). Provider
                     configuration left in the ledger by 5.2.6 is reported too.
  footage            third-party footage has its kind, licence and vetting on record; what each clip really shows is
                     printed beside what the film uses it as; a credit the source asks for is looked for in the film's
                     text and in the post.
  people             on a public film no clip is unreviewed, and none shows identifiable people without a recorded
                     permission; a clip that changed after its review counts as unreviewed.
  text on screen     one frame a second of the FINISHED film is read with the leak gate's text engine and matched against
                     the never-on-screen list (qa.json "never_on_screen", BRIEF.md "## Never on screen", the leak gate's
                     deny terms) and the glossary's `never` forms and `retired` words. The matcher is the one of the QA
                     row `name scan` (gates/name_scan_gate.py), so the two read a name alike: a never-on-screen term
                     counts as a whole word, inside a longer word (five characters or more) and one character away
                     (six or more); qa.json name_scan.allow clears a look-alike word. Glossary forms and retired words
                     count as whole words (a `never` form also letter-spaced), and from eight characters with one
                     wrong character in eight. Letters match through the look-alike characters a text engine mixes up
                     (l/1/I, O/0, S/5); a term of three characters or fewer must match exactly; a code may be
                     followed by its number (GH123); diacritics are folded on both sides. A term in a script other
                     than Latin is searched as written, anywhere in a line, and is also listed for the owner, because
                     the engine may not read that script. The credit line the build stamps on the end screen is not
                     counted. A frame keeps the text of the frame before it only when the two are the same picture
                     down to a 480 x 270 grey copy (no cell 8 levels apart), so a small name that appears on a held
                     screen is read. Never-on-screen terms are printed as the row prints them, the first character
                     and the length ("G… (13)"), so the report does not become the leak. No engine, --no-scan, or a
                     scan that ran out of its time budget (15 minutes; one of the two engines needs 25 to 40 s a
                     frame): the scan is listed under "only the owner can confirm", never passed silently.
  the post           every number in the post is in claims.json: a `values` entry, a claim phrase, a `numbers` entry
                     or `not_claims`. The numbers are read by tools/wording_sheet.py, the one reader of figures (digits,
                     number words, a dozen); on top of that reading twice, thrice and words such as tenfold count,
                     and years, dates, list numbers, versions, links and the names of picture and network formats
                     such as 3D, 4K, 5G and 1080p are left out. A number that only equals a claim after rounding to
                     the post's precision is accepted and noted. When the post quotes a measured time that is the
                     fastest of several runs (`runs`, `range`), the same sentence must say so or give the range. A
                     number is compared by its value, not by what it counts. For a cut-down, a figure of the post that
                     none of the cut's kept sentences says goes to the owner: the cut may no longer carry it.
  sweeping words     on a public film: every, all, never, always, nobody and nothing outside a sourced wording of
                     claims.json, in the narration, the captions and the authored on-screen text (the reading of
                     tools/wording_sheet.py). They go to the owner, who knows whether each is a claim about the world
                     or a statement of scope the film shows; with qa.json "absolutes": {"sweeping": "fail"} they are
                     "fix first". For a cut-down only the sentences the cut keeps are read, not the whole script.
  sound              when the project has audio/sound_sheet.py: whether a person confirmed listening to this build.
                     A film is never held for it; without a matching record the owner is told that the sound was
                     measured and not heard.
  sign-offs          the sign-off in STORYBOARD.md "## Locked" is not older than the film or the narration script (the lock
                     holds a date, so the same day counts as covered). A lock that names the film or the script by
                     sha256 (tools/review_pack.py --lock writes both when the files exist) is compared with that file
                     exactly, and a file it does not name is still compared by date; the read-aloud sign-off of the script
                     (vo/script_approval.json) still matches the script, and one recorded by a delegated run goes to
                     the owner, because nobody read the script aloud; reviewer notes are all decided.
  rebuilt interface  on a public film: the tag film.json labels.rebuilt_interface asks for is in the scene sources; a
                     rebuilt product screen shown with no label, or no decision at all, goes to the owner.
  invented names     every invented organisation name on file (tools/ledger.py name) has a register check; a name that
                     matched a real organisation is "fix first" (the owner's call when the film says on screen that its
                     company is fictional); a film that says its company is fictional and has no name on file is asked
                     for the list. The brief's own list is read too (BRIEF.md "## Invented names", one name a line): a
                     name on it that the ledger holds no entry for goes to the owner as not checked against real
                     companies and products. The list alone never puts anything under "fix first", and a brief
                     without that section changes nothing.
  QA                 out/qa_report.json is for this film, not older than it, a full-profile run, with no failing gate.
                     A cut-down is judged by its own checks, run again now (tools/cutdown.py cut_state).

Not covered, and said so in every report: any disclosure line your organisation requires in a post, where the idea for
the film came from, patents and trade marks, and every claim in the post that is not a number.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
DESTINATIONS = ('internal', 'customer', 'public')
OK, FIX, OWNER = 'no_blocker', 'fix_first', 'owner'
PART_TITLES = ((OK, 'No blocker'), (FIX, 'Fix first'), (OWNER, 'Only the owner can confirm'))
SCAN_FPS = 1.0                                             # frames a second read from the finished film
SCAN_BUDGET_S = 900                                        # the scan stops after 15 minutes of work and says how far it got
SWEEPING_SHOWN = 12                                        # sweeping words named in one report item; the rest are counted
NOT_COVERED = ('Not covered by this check: a disclosure line your organisation requires in a post, where the idea for the film came from, '
               'patents and trade marks, and every claim in the post that is not a number.')


# ----------------------------------------------------------------------------------------------- small helpers
def _json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _read(path):
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return f.read()
    except OSError:
        return ''


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def clock(t):
    t = int(round(float(t)))
    return '%d:%02d' % (t // 60, t % 60)


def spans(times, step=1.0):
    """[12, 13, 14, 62] -> '0:12-0:14, 1:02' (times a `step` apart are one stretch)."""
    out, run = [], []
    for t in sorted(set(times)):
        if run and t - run[-1] <= step * 1.5:
            run.append(t)
        else:
            if run:
                out.append(run)
            run = [t]
    if run:
        out.append(run)
    return ', '.join(clock(r[0]) if len(r) == 1 else '%s-%s' % (clock(r[0]), clock(r[-1])) for r in out)


def _day(path):
    try:
        return datetime.date.fromtimestamp(os.path.getmtime(path))
    except OSError:
        return None


def fold(s):
    """Text without its diacritics (é -> e, ü -> u). A text engine often drops them, so a term and the line it is looked
    for in are both folded before they are compared."""
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s)) if not unicodedata.combining(c))


def _norm(s):
    """Lower case, diacritics folded, every run of other characters as one space. Letters and digits of every script are
    kept: a tag or a credit written in another alphabet must not compare as an empty text, which is found everywhere."""
    return ' '.join(re.sub(r'[\W_]+', ' ', fold(s).lower()).split())


def _within(needle, hay):
    """Is the normalised `needle` inside the normalised text `hay`? An empty needle is never found."""
    n = _norm(needle)
    return bool(n) and n in hay


def _module(name, *dirs):
    """A sibling module imported by path order: the first directory that holds <name>.py wins. None when absent or broken."""
    import importlib
    for d in dirs:
        if d and os.path.exists(os.path.join(d, name + '.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            try:
                return importlib.import_module(name)
            except Exception:
                return None
    return None


def _reader():
    """tools/wording_sheet.py: the one reader of figures and of absolute words (the claims rows of QA and the wording
    sheet use it). This check keeps no number parser of its own. RuntimeError when the tool is not beside this file."""
    WS = _module('wording_sheet', HERE)
    if WS is None or not hasattr(WS, 'find_numbers'):
        raise RuntimeError('tools/wording_sheet.py, the reader of figures, is not beside this tool or did not load')
    return WS


def _name_scan(project=None):
    """gates/name_scan_gate.py: the matcher (Term), the redaction form (mask_text) and the test for two frames being
    one picture (Frames.sig, Frames.same) of the QA row `name scan`. This check uses them as they are, so the row and
    the release check cannot read a name differently. None when the gate is not beside this tool nor in the project."""
    NS = _module('name_scan_gate', os.path.join(HERE, '..', 'gates'), os.path.join(project, 'gates') if project else None)
    return NS if NS is not None and hasattr(NS, 'Term') and hasattr(NS, 'mask_text') else None


def redact(s):
    """A never-on-screen term as the report prints it, in the form of the row `name scan`: its first character and how
    many letters and digits it has ("G… (13)"). Enough to know which entry of the list is meant, not enough to read it."""
    NS = _name_scan()
    if NS is not None:
        return NS.mask_text(s)
    s = ' '.join(str(s).split())
    return (s[:1] + '…') if s else ''


# ----------------------------------------------------------------------------------------------- the report
class Report(object):
    """Findings in three parts. An item is {part, topic, text, fix}; nothing here ever reads as "safe to release"."""

    def __init__(self):
        self.items, self.method = [], []

    def add(self, part, topic, text, fix=None):
        self.items.append({'part': part, 'topic': topic, 'text': ' '.join(str(text).split()), 'fix': ' '.join(str(fix).split()) if fix else None})

    def ok(self, topic, text):
        self.add(OK, topic, text)

    def fix(self, topic, text, fix):
        self.add(FIX, topic, text, fix)

    def owner(self, topic, text):
        self.add(OWNER, topic, text)

    def note(self, text):
        self.method.append(' '.join(str(text).split()))

    def part(self, part):
        return [i for i in self.items if i['part'] == part]

    def verdict(self):
        f, o, k = len(self.part(FIX)), len(self.part(OWNER)), len(self.part(OK))
        return 'Fix first: %d. Only the owner can confirm: %d. No blocker: %d.' % (f, o, k)

    def markdown(self, head):
        out = ['# Release check: %s' % head['film_name'], '', '| | |', '|---|---|']
        out += ['| %s | %s |' % (k, str(v).replace('|', '/')) for k, v in head['rows']]
        out += ['', '**%s** This report is about the file with the sha256 above and no other. It lists what was found; it does not say the film is safe to release.' % self.verdict()]
        for part, title in PART_TITLES:
            items = self.part(part)
            out += ['', '## ' + title, '']
            if not items:
                out.append({OK: 'Nothing was checked and found in order.', FIX: 'Nothing.', OWNER: 'Nothing.'}[part])
            for n, i in enumerate(items, 1):
                lead = '-' if part == OK else '%d.' % n
                out.append('%s **%s.** %s%s' % (lead, i['topic'], i['text'], (' *Fix:* ' + i['fix']) if i['fix'] else ''))
        out += ['', '## How this was checked', ''] + ['- ' + m for m in self.method] + ['- ' + NOT_COVERED]
        return '\n'.join(out) + '\n'


# ----------------------------------------------------------------------------------------------- numbers in a text
# The numbers themselves are read by tools/wording_sheet.py find_numbers(): one reader for the QA rows, the wording sheet
# and this check, so "forty-second", a clock or "3.2M" cannot be read two ways. What stays here is what only a post
# needs: what is blanked before the reading, what running prose writes that is not a figure, and words for a multiple.
_MONTH = (r'(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|'
          r'nov(?:ember)?|dec(?:ember)?)')
_QUANTITY_NOUN = re.compile(r'^\s*(?:milli)?(?:second|minute|hour|day|week|month|year|percent|click|step|run|quer(?:y|ies)|point)s?\b', re.I)
_TIME_UNIT = re.compile(r'^(?:s|sec|secs|second|seconds|ms|millisecond|milliseconds|min|mins|minute|minutes|h|hr|hrs|hour|hours)$', re.I)
_STRIP = [re.compile(p, re.I) for p in (r'https?://\S+|www\.\S+', r'[\w.+-]+@[\w-]+\.[\w.]+', r'(?<!\w)[#@][\w-]+', r'\b\d{4}-\d{2}-\d{2}\b',
                                         r'\b\d{1,2}/\d{1,2}/\d{2,4}\b', r'\b24/7\b', r'\bv(?:ersion)?\s?\d+(?:\.\d+)*\b')]
_FOLD = re.compile(r'\b([A-Za-z]+)-?fold\b', re.I)             # "tenfold", "three-fold": the number in front is read by the shared reader
_VAGUE_VALUE = {'twice': 2.0, 'thrice': 3.0}                   # the reader gives these no single value; in a post they are a multiple
_SCALE_WORDS = ('thousand', 'million', 'billion', 'trillion')
_SCALE_END = re.compile(r'^(.*\S)\s+(?:%s)$' % '|'.join(_SCALE_WORDS), re.I)
_CLOCK = re.compile(r'^\d{1,3}:\d{2}(?::\d{2})?$')
_AMPM = re.compile(r'\s?(?:am|pm|a\.m\.|p\.m\.)(?![\w])', re.I)


# names of picture and network formats: digits that are part of a word, not a figure the film must carry (case matters:
# "3D" is a format, "3d" may be three days; "4K" is left out only where it reads as a picture format, never after a currency sign)
_FORMATS = [re.compile(p) for p in (r'(?<![\w.,$€£])\d{1,2}D\b', r'(?<![\w.,$€£])[2-6]G\b', r'(?<![\w.,$€£])\d{3,4}p\b',
                                    r'(?<![\w.,$€£])\d{2,3} ?(?:fps|FPS)\b',
                                    r'(?<![\w.,$€£])[48]K\b(?=\s*(?:\Z|[.,;:!?)]|(?:video|film|render|resolution|footage|screen|display|monitor|picture|master|export|UHD|HDR)\b))')]


def _blank(text):
    """Links, addresses, handles, hashtags, ISO dates, version numbers and the names of picture and network formats (2D, 3D,
    4K, 5G, 1080p, 30 fps) replaced by spaces of the same length."""
    for rx in _STRIP + _FORMATS:
        text = rx.sub(lambda m: ' ' * len(m.group(0)), text)
    return text


def _whole_value(WS, words):
    """The value of a text that is one number from its first to its last character ("ten", "two point five"), or None."""
    toks = WS.find_numbers(words)
    if len(toks) == 1 and toks[0]['s'] == 0 and toks[0]['e'] == len(words) and toks[0]['vals']:
        return float(toks[0]['vals'][-1])
    return None


def numbers_in(text, post=True):
    """Every number of a text as {'raw', 'values': [candidates], 'decimals', 'start', 'end', 'kind'}.

    The reading is tools/wording_sheet.py find_numbers(). On top of it: links, handles, ISO dates, versions and format
    names are blanked first; a lone "one" or "zero" counts only in front of a quantity ("one second"); "twice",
    "thrice" and "tenfold" count as a multiple; a quantity with no single value ("thousands", "half", "a third of") is
    left out; a number that ends in a scale word is tried bare and scaled ("two point five million": 2.5 and
    2500000), and an m:ss clock is tried as h:mm too. `post` leaves out what is not a figure in running prose: years,
    days of the month, list numbers, a time of day and a fraction written with a slash."""
    WS = _reader()
    src = _blank(text)
    found = []
    for t in WS.find_numbers(src):
        a, b, raw = t['s'], t['e'], t['raw']
        before, after = src[max(0, a - 16):a], src[b:b + 16]
        if t['kind'] == 'vague':
            if raw.lower() in _VAGUE_VALUE:
                found.append({'raw': raw, 'values': [_VAGUE_VALUE[raw.lower()]], 'decimals': 0, 'start': a, 'end': b, 'kind': 'words'})
            continue
        vals = [float(v) for v in t['vals']]
        month = post and bool(re.search(r'\b' + _MONTH + r'\.?,?\s*$', before, re.I) or re.match(r'\s*(?:of\s+)?' + _MONTH + r'\b', after, re.I))
        if t['kind'] == 'word':
            if month or (raw.lower() in ('one', 'zero') and not _QUANTITY_NOUN.match(src[b:])):
                continue                                        # a day of the month; "one" as a pronoun
            sc = _SCALE_END.match(raw)
            bare = _whole_value(WS, sc.group(1)) if sc else None
            pt = re.search(r'\bpoint\b(.*)$', raw, re.I)
            dec = len([w for w in re.findall(r'[A-Za-z]+', pt.group(1)) if w.lower() not in _SCALE_WORDS]) if pt else 0
            found.append({'raw': raw, 'values': ([bare] if bare is not None and bare not in vals else []) + vals, 'decimals': dec,
                          'start': a, 'end': b, 'kind': 'words'})
            continue
        if (a and src[a - 1] in ',:/') or re.search(r'[A-Za-z]-$', before) or re.match(r'(?:st|nd|rd|th)\b', after, re.I):
            continue                                            # the tail of another token, part of a name ("Form-7"), an ordinal ("3rd")
        if _CLOCK.match(raw):
            if post and _AMPM.match(after):
                continue                                        # a time of day, not a duration
            parts = [int(x) for x in raw.split(':')]
            found.append({'raw': raw, 'values': vals + ([float(parts[0] * 3600 + parts[1] * 60)] if len(parts) == 2 else []), 'decimals': 0,
                          'start': a, 'end': b, 'kind': 'clock'})
            continue
        shown = re.sub(r'\s*[%x×]$', '', raw)             # the figure without its percent or times sign
        if post:
            if re.fullmatch(r'(?:19|20)\d{2}', shown) or month:
                continue                                        # a year, a day of the month
            if re.search(r'(?:^|\n)[ \t]*$', before) and re.match(r'[.)]\s', after):
                continue                                        # "1." at the start of a line
            if re.match(r'/\d', after) or _AMPM.match(after):
                continue                                        # "1/3", "9 am"
        m = re.search(r'\.(\d+)', shown)
        found.append({'raw': shown, 'values': vals, 'decimals': len(m.group(1)) if m else 0, 'start': a, 'end': b, 'kind': 'digits'})
    taken = {f['start'] for f in found}
    for m in _FOLD.finditer(src):                               # "tenfold": a figure with no digit and no number word of its own
        v = _whole_value(WS, m.group(1))
        if v and m.start() not in taken:
            found.append({'raw': m.group(0), 'values': [v], 'decimals': 0, 'start': m.start(), 'end': m.end(), 'kind': 'words'})
    return sorted(found, key=lambda x: x['start'])


def _floats(x):
    """Every number inside a claims.json value: a number, a string with numbers in it, or a list of either."""
    if isinstance(x, bool) or x is None:
        return []
    if isinstance(x, (int, float)):
        return [float(x)]
    if isinstance(x, (list, tuple)):
        return [v for y in x for v in _floats(y)]
    if isinstance(x, dict):
        return _floats(x.get('text') if 'text' in x else x.get('value'))
    return [v for n in numbers_in(str(x), post=False) for v in n['values']]


def claim_numbers(claims):
    """What claims.json knows: {'known': [(value, where)], 'runs': [facts of each measured value with several runs]}."""
    known, runs = [], []
    doc = claims if isinstance(claims, dict) else {}
    for vid, e in (doc.get('values') or {}).items():
        entry = e if isinstance(e, dict) else {'value': e}
        for v in _floats(entry.get('value')):
            known.append((v, 'values.%s' % vid))
        rng = _floats(entry.get('range'))
        n = entry.get('runs')
        n = len(n) if isinstance(n, (list, tuple)) else (int(_floats(n)[0]) if _floats(n) else None)
        for v in rng + ([float(n)] if n else []):
            known.append((v, 'values.%s (runs)' % vid))
        if n and n > 1 and len(rng) >= 2 and max(rng) > min(rng):
            runs.append({'id': vid, 'value': (_floats(entry.get('value')) or [None])[0], 'unit': str(entry.get('unit') or ''), 'runs': n, 'lo': min(rng),
                         'hi': max(rng), 'status': entry.get('status'), 'timed': bool(_TIME_UNIT.match(str(entry.get('unit') or '').strip())) or 'zero_point' in entry})
    for key, field in (('claims', 'phrase'), ('numbers', 'text'), ('words', 'text'), ('not_claims', 'text')):
        for k, c in enumerate(doc.get(key) or []):
            for v in _floats(c.get(field) if isinstance(c, dict) else c):
                known.append((v, '%s[%d]' % (key, k)))
    return {'known': known, 'runs': runs}


def _same(a, b):
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def cover(number, known):
    """(state, where): 'listed' | 'rounded' | None for one number of the post against what claims.json knows. Rounded:
    the claim carries more decimals than the post and rounds to the post's figure (69.6 for "70"). A whole number is
    never rounded further, so 1,500 is not accepted for 1,512."""
    for c in number['values']:
        for v, where in known:
            if _same(c, v):
                return 'listed', where
    d = number['decimals']
    for c in number['values']:
        for v, where in known:
            if not _same(v, round(v, d)) and _same(round(v, d), c):
                return 'rounded', '%g in %s' % (v, where)
    return None, None


def sentence_at(text, pos):
    """The sentence of `text` around position `pos` (a full stop between two digits does not end a sentence)."""
    a = b = pos
    while a > 0 and not (text[a - 1] in '!?\n' or (text[a - 1] == '.' and not (a - 2 >= 0 and text[a - 2].isdigit() and a < len(text) and text[a].isdigit()))):
        a -= 1
    while b < len(text) and not (text[b] in '!?\n' or (text[b] == '.' and not (b - 1 >= 0 and text[b - 1].isdigit() and b + 1 < len(text) and text[b + 1].isdigit()))):
        b += 1
    return text[a:b].strip()


_QUALIFIER = re.compile(r'\b(?:fastest|quickest|shortest|best|range|ranged?|between|median|average|typical(?:ly)?|slowest|as (?:fast|quick|little) as|up to|at best)\b'
                        r'|\b(?:of|in|across|over|out of)\s+(?:the\s+)?(?:\w+\s+)?(?:runs|takes|tries|attempts)\b', re.I)


def check_post_numbers(post, claims):
    """-> {'numbers': n, 'unlisted': [(raw, sentence)], 'rounded': [(raw, where)], 'fastest': [(raw, facts, sentence)]}."""
    facts = claim_numbers(claims)
    nums = numbers_in(post)
    out = {'numbers': len(nums), 'unlisted': [], 'rounded': [], 'fastest': []}
    for n in nums:
        state, where = cover(n, facts['known'])
        sent = sentence_at(post, n['start'])
        if state is None:
            out['unlisted'].append((n['raw'], sent))
            continue
        if state == 'rounded':
            out['rounded'].append((n['raw'], where))
        for r in facts['runs']:
            if r['timed'] and r['status'] in (None, 'measured') and any(_same(c, r['lo']) for c in n['values']):
                said = _QUALIFIER.search(sent) or any(any(_same(c, r['hi']) for c in o['values']) for o in numbers_in(sent, post=False))
                if not said:
                    out['fastest'].append((n['raw'], r, sent))
    return out


# ----------------------------------------------------------------------------------------------- text on screen
_TERMS = {}


def _matcher(NS, term, spaced=False):
    """The name scan's Term for one term, built once. `spaced`: the term with its letters apart, which that pattern
    reads run together and letter-spaced alike ("ADC", "A D C", "A.D.C")."""
    key = (id(NS), str(term), bool(spaced))
    if key not in _TERMS:
        text = ' '.join(str(term).split())
        _TERMS[key] = NS.Term(' '.join(' '.join(w) for w in text.split()) if spaced else text)
    return _TERMS[key]


def find_term(term, line, spaced=False, names=True, allow=(), NS=None):
    """(fragment, level) for the first place one recognised line shows `term`, or None. The matching is done by the
    Term of gates/name_scan_gate.py, the matcher of the QA row `name scan`.
      names=True   a never-on-screen term: the row's three levels (a whole word; inside a longer word from five
                   characters; one character away from six), and `allow` clears a look-alike word the way qa.json
                   name_scan.allow does for the row. A whole-word finding is never cleared.
      names=False  a glossary `never` form or a retired word: a whole word only, and from eight characters also one
                   wrong character in eight; `spaced` accepts the letter-spaced spelling too."""
    NS = NS or _name_scan()
    if NS is None:
        raise RuntimeError('gates/name_scan_gate.py, the matcher of the row `name scan`, is not beside this tool')
    T = _matcher(NS, term, spaced)
    levels = NS.LEVELS if names else (('word', 'near') if T.k >= 8 else ('word',))
    hits = T.find(line, levels, allow if names else ())
    if not hits:
        return None
    a, b, level = hits[0]
    return line[a:b], level


def unreadable_terms(terms):
    """The terms a Latin-script text engine may not recognise: those with a letter outside the basic Latin alphabet once
    diacritics are folded (another script). The scan cannot vouch for them."""
    return [t for t in terms if any(c.isalpha() and not c.isascii() for c in fold(t['term']))]


def never_in_brief(text):
    """The terms a brief lists under "## Never on screen", for a project that has this tool and not the leak gate. It is
    the reading of gates/leak_gate.py load_denylist(), so the same brief gives the same terms with the gate and without
    it: one term a line, with or without a leading "- " or "* "; a line that starts with "#" is no term, nor is a single
    character; sorted, each once. A comment (<!-- ... -->) is not a term, also when it wraps over several lines: a
    wrapped comment is taken out of the section first (its opener, the first closer after it, no other opener between
    the two), and what stands before it and what stands after it stay on their own lines. <!--> or <!--->, an opener
    that is closed at once, opens no wrapped comment."""
    terms, cur, body = [], None, []
    for raw in str(text).splitlines() + ['## end']:            # the added heading closes the last section
        m = re.match(r'^#{2,3}\s+(.+?)\s*$', raw)
        if m:
            kept = re.sub(r'<!--(?!-?>)(?:(?!<!--).)*?-->', lambda c: '\n' if '\n' in c.group(0) else c.group(0), '\n'.join(body), flags=re.S)
            for line in kept.splitlines():
                s = re.sub(r'<!--.*?-->', '', line).strip()
                if s.startswith(('- ', '* ')):
                    s = s[2:].strip()
                if s and not s.startswith('#'):
                    terms.append(s)
            cur, body = m.group(1).strip().lower(), []
            continue
        if cur and cur.startswith('never on screen'):
            body.append(raw)
    return sorted(set(t for t in terms if len(t.strip()) >= 2))


def scan_terms(project, cfg, qa, LG=None, NS=None):
    """[{'term', 'kind': 'never' | 'glossary' | 'retired', 'secret', 'spaced'}] from the never-on-screen list and the glossary.
    With `NS` (gates/name_scan_gate.py) the never-on-screen list is read as the row `name scan` reads it: a list written
    as one string is one term, a term needs two letters or digits, and two spellings are one term when the row matches
    them alike. Without it, two spellings are one term when they have the same letters and digits."""
    raw = qa.get('never_on_screen')
    raw = [raw] if isinstance(raw, str) else (list(raw) if isinstance(raw, (list, tuple)) else [])
    never = [str(t) for t in raw if str(t).strip()]
    if LG is not None:
        try:
            never += LG.load_denylist(project, qa)
        except Exception:
            pass
    else:                                                      # no leak gate beside this tool: the brief, read the way that gate reads it
        never += never_in_brief(_read(os.path.join(project, qa.get('brief') or 'BRIEF.md')))
    terms, seen = [], set()

    def add(term, kind, secret, spaced):
        key = (kind, _norm(term))
        if kind == 'never' and NS is not None:                 # the row's own rule for what is a term and what is the same term
            T = NS.Term(term)
            if T.k < 2:
                return
            key = (kind, T.ident)
        if _norm(term) and key not in seen:
            seen.add(key); terms.append({'term': ' '.join(str(term).split()), 'kind': kind, 'secret': secret, 'spaced': spaced})
    for t in never:
        add(t, 'never', True, False)
    gp = cfg.get('glossary') or 'glossary.json'
    gl = _json(os.path.join(project, gp)) if os.path.exists(os.path.join(project, gp)) else None
    gl = gl if isinstance(gl, dict) else None
    for e in (gl or {}).get('terms') or []:
        for f in (e.get('never') or []) if isinstance(e, dict) else []:
            add(f, 'glossary', False, True)
    for w in (gl or {}).get('retired') or []:
        add(w, 'retired', False, False)
    return terms, bool(gl)


def film_frames(film, fps=SCAN_FPS):
    """Yield (t seconds, PIL RGB frame) at `fps` frames a second of film time, from one ffmpeg pipe. One frame is held at a time."""
    from PIL import Image
    r = subprocess.run(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height', '-of', 'csv=p=0:s=x', film],
                       capture_output=True, text=True)
    m = re.match(r'^(\d+)x(\d+)', (r.stdout or '').strip())
    if not m:
        raise RuntimeError('ffprobe could not read the picture size of %s' % film)
    w, h = int(m.group(1)), int(m.group(2))
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', film, '-vf', 'fps=%g' % fps, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        k, size = 0, w * h * 3
        while True:
            buf = p.stdout.read(size)
            if len(buf) < size:
                break
            yield k / float(fps), Image.frombytes('RGB', (w, h), buf)
            k += 1
    finally:
        p.stdout.close(); p.kill(); p.wait()


def scan_film(film, terms, backend, LG, fps=SCAN_FPS, frames=None, budget=SCAN_BUDGET_S, own_line=None, allow=(), NS=None):
    """Read the finished film at `fps` frames a second and match every recognised line against `terms`.
    -> {'frames', 'passes', 'reused', 'credit', 'stopped', 'hits': [{'term', 'kind', 'secret', 'times': [...], 'seen', 'level'}]}.
    `frames` replaces the film reader (the selftest feeds it). A frame keeps the text of the frame read before it only
    when the two are one picture by the test of the row `name scan` (no cell of their 480 x 270 grey copies 8 levels
    apart): a coarser test takes a frame with a small name on it for the held screen before it and never reads the
    name. `own_line(t, line, size)` says whether a recognised line is the credit line the build stamps on the end
    screen; such a line is left out and counted in `credit`. `allow` is qa.json name_scan.allow. After `budget`
    seconds of work the scan stops and `stopped` holds the film time it reached: a slow engine (25 to 40 s a frame is
    measured for one of the two) must not run for hours unnoticed."""
    import time
    NS = NS or _name_scan()
    if NS is None:
        raise RuntimeError('gates/name_scan_gate.py, the matcher of the row `name scan`, is not beside this tool')
    hits, stats, last_sig, last_lines = {}, {'frames': 0, 'passes': 0, 'reused': 0, 'credit': 0, 'stopped': None}, None, []
    t0 = time.time()
    for t, im in (frames if frames is not None else film_frames(film, fps)):
        if budget and time.time() - t0 > budget:
            stats['stopped'] = round(t, 2)
            break
        stats['frames'] += 1
        sig = NS.Frames.sig(im)
        if last_sig is not None and NS.Frames.same(last_sig, sig):
            lines = last_lines; stats['reused'] += 1
        else:
            read = LG.ocr_image(backend, im, 1920)
            mine = [ln for ln in read if own_line and own_line(t, ln, im.size)]
            stats['credit'] += len(mine)
            lines = [str(ln.get('text', '')) for ln in read if not any(ln is m for m in mine)]
            last_sig, last_lines = sig, lines; stats['passes'] += 1
        for k, term in enumerate(terms):
            for line in lines:
                got = find_term(term['term'], line, term['spaced'], term['kind'] == 'never', allow, NS)
                if got:
                    h = hits.setdefault(k, dict(term, times=[], seen=got[0], level=got[1]))
                    h['times'].append(round(t, 2))
                    break
    return dict(stats, hits=[hits[k] for k in sorted(hits)])


# ----------------------------------------------------------------------------------------------- loading a project
def _decoded(text):
    """Source text with \\uXXXX and \\xXX escapes and HTML entities turned into the characters a viewer sees: a tag written
    as 'Fictional company \\u00b7 synthetic data' or with &middot; is the same tag."""
    import html
    text = re.sub(r'\\u([0-9a-fA-F]{4})', lambda m: chr(int(m.group(1), 16)), text)
    text = re.sub(r'\\x([0-9a-fA-F]{2})', lambda m: chr(int(m.group(1), 16)), text)
    return html.unescape(text)


def _sheet_strings(project):
    """The captions and on-screen strings tools/wording_sheet.py reads from the scene sources (collect(): the scene, its
    scripts and style sheets, with escapes decoded), as one text. Empty when that tool is absent or cannot read this
    project: the raw sources are searched all the same."""
    WS = _module('wording_sheet', HERE)
    if WS is None or not hasattr(WS, 'collect'):
        return ''
    try:
        return '\n'.join(str(r.get('text') or '') for r in WS.collect(project) if isinstance(r, dict) and r.get('kind') in ('screen', 'caption'))
    except Exception:
        return ''


def load(project, film=None, destination=None, post=None):
    """Everything the checks read, in one dict. Raises RuntimeError for a missing film."""
    project = os.path.abspath(project)
    cfg, qa = _json(os.path.join(project, 'film.json')), _json(os.path.join(project, 'qa.json'))
    cfg, qa = cfg if isinstance(cfg, dict) else {}, qa if isinstance(qa, dict) else {}      # a config file of another shape is read as an empty one
    name = cfg.get('name', 'film')
    fpath = os.path.abspath(os.path.join(project, film or cfg.get('output', 'out/%s.mp4' % name)))
    if not os.path.isfile(fpath):
        raise RuntimeError('no finished film at %s' % fpath)
    _SPAN = _module('span', HERE, os.path.join(project, 'tools'))      # v5.3: a span or an assembled review patch is not checked for release
    _why = _SPAN.review_only(fpath) if _SPAN is not None and hasattr(_SPAN, 'review_only') else None
    if _why:
        raise RuntimeError('%s is %s: a release check reads the film of one full render' % (os.path.basename(fpath), _why))
    CD = _module('cutdown', HERE, os.path.join(project, 'tools'))      # v5.3: a cut-down has its own checks, its own record and its own sentences
    cut_home, cut = None, None
    if CD is not None and hasattr(CD, 'record_for'):
        try:
            cut_home, cut = CD.record_for(project, fpath)
        except Exception:
            cut_home, cut = None, None
    dest_cfg = str(cfg.get('destination') or 'internal').lower()
    dest = (destination or dest_cfg).lower()
    LGR = _module('ledger', HERE, os.path.join(project, 'tools'))
    L = None
    if LGR is not None:
        cand = LGR.Ledger(project, cfg.get('ledger') or qa.get('ledger') or LGR.LEDGER_FILE)
        L = cand if cand.exists() else None
    authored = [os.path.join(project, a) for a in (qa.get('authored') or ['scenes/film.html', 'scenes/shots.js'])]
    srt = os.path.splitext(fpath)[0] + '.srt'
    raw = '\n'.join(_read(p) for p in authored + [srt] if os.path.exists(p))
    try:
        film_rel = os.path.relpath(fpath, project).replace('\\', '/')
    except ValueError:                                         # a film on another drive than the project
        film_rel = fpath.replace('\\', '/')
    return {'project': project, 'cfg': cfg, 'qa': qa, 'name': name, 'film': fpath, 'film_rel': film_rel,
            'dest': dest, 'dest_from': '--destination' if destination and destination.lower() != dest_cfg else ('film.json' if cfg.get('destination') else 'film.json has none: internal'),
            'dest_cfg': dest_cfg, 'LGR': LGR, 'L': L, 'claims': _json(os.path.join(project, qa.get('claims') or 'claims.json')),
            'post': post, 'post_text': _read(post) if post else None, 'CD': CD, 'cut': cut if isinstance(cut, dict) else None,
            'cut_home': cut_home if isinstance(cut, dict) else None,
            'screen_text': raw + '\n' + _decoded(raw) + '\n' + _sheet_strings(project),
            'storyboard': os.path.join(project, qa.get('storyboard') or cfg.get('storyboard') or 'STORYBOARD.md')}


def _recs(C, kind=None):
    """Current ledger records whose file is still in the project (a record whose file is gone is history)."""
    if C['L'] is None:
        return []
    return [r for r in C['L'].current().values() if (kind is None or r.get('kind') == kind) and os.path.exists(os.path.join(C['project'], r['path']))]


# ----------------------------------------------------------------------------------------------- the checks
def cut_name(C):
    """The name of the cut-down this check is about, or None for the film itself."""
    return str(C['cut'].get('cut') or os.path.basename(C['cut_home'])) if C.get('cut') else None


def kept_sentences(C):
    """[{'phase', 'text'}] the sentences a cut-down keeps (out/cuts/<name>/cut.json "sentences"); [] for the film itself."""
    out = []
    for s in (C['cut'].get('sentences') or []) if C.get('cut') else []:
        if isinstance(s, dict) and str(s.get('text') or '').strip():
            out.append({'phase': str(s.get('phase') or ''), 'text': ' '.join(str(s['text']).split())})
    return out


def check_qa(C, R):
    if C.get('cut') is not None:                               # a cut-down is let through on its own checks, run again now
        CD, name = C.get('CD'), cut_name(C)
        try:
            state = CD.cut_state(C['project'], C['film']) if CD is not None and hasattr(CD, 'cut_state') else None
        except Exception as e:
            state = (False, 'the cut-down "%s" could not be checked (%s)' % (name, str(e)[:120] or type(e).__name__))
        if state is not None:
            text = state[1][:1].upper() + state[1][1:] + '.'
            if state[0]:
                R.ok('QA', text)
            else:
                R.fix('QA', text, 'Put the list or the film right and build the cut again: `python tools/cutdown.py build %s`.' % name)
            return
    rp = os.path.join(C['project'], 'out', 'qa_report.json')
    rep = _json(rp)
    if not isinstance(rep, dict):
        R.owner('QA', 'No QA report (out/qa_report.json) is on file, so nothing here shows that this film passed its gates.')
        return
    n = len(rep.get('gates') or [])
    if str(rep.get('film', '')).replace('\\', '/') != C['film_rel']:
        R.owner('QA', 'The QA report on file is for %s, not for this film.' % (rep.get('film') or 'another file'))
    elif os.path.getmtime(rp) + 2 < os.path.getmtime(C['film']):
        R.owner('QA', 'The QA report is older than the film: the gates ran on an earlier build.')
    elif rep.get('failed'):
        R.fix('QA', 'QA has %d failing gate%s: %s.' % (len(rep['failed']), '' if len(rep['failed']) == 1 else 's', ', '.join(str(x) for x in rep['failed'][:8])),
              'Put them right and run `python qa_film.py` again.')
    elif rep.get('profile') not in (None, 'full'):
        text = 'The QA report is a "%s" profile run: the ledger, leak and sound gates did not run.' % rep.get('profile')
        if C['dest'] == 'public':
            R.fix('QA', text, 'Run `python qa_film.py` with the full profile.')
        else:
            R.owner('QA', text)
    else:
        R.ok('QA', '%d gate%s in the full profile, on this film.' % (n, ' passes' if n == 1 else 's pass'))


def check_voices(C, R):
    LGR, L, dest = C['LGR'], C['L'], C['dest']
    if LGR is None:
        R.owner('Voice licence', 'tools/ledger.py is not in this project, so the media ledger was not read.')
        return
    if L is None:
        text = 'There is no media ledger (media.jsonl), so the provider and licence of the narration voices are not on record.'
        if dest == 'public':
            R.fix('Voice licence', text, 'Run `python tools/ledger.py adopt`, then record the licence: `python tools/ledger.py voice --confirmed-by NAME --terms-url URL`.')
        else:
            R.note('voices: no media ledger; a %s film does not need one for its voices.' % dest)
        return
    if any(LGR.scrub_record(r)[1] for r in L.records()):
        R.fix('Ledger', 'media.jsonl holds a speech provider\'s configuration (a profile name or a config path) in a voice record written by an earlier version.',
              'Run `python tools/ledger.py adopt`: it removes it from the file.')
    voices = _recs(C, 'voice')
    if not voices:
        R.note('voices: no narration file on record.')
        return
    short, labels, by = {}, [], set()
    for r in voices:
        for part in LGR.voice_label(r).split(' + '):
            if part not in labels:
                labels.append(part)
        if dest not in LGR.voice_audiences(r):
            short.setdefault(LGR.voice_label(r), []).append(r['path'])
        if (r.get('licence') or {}).get('confirmed_by'):
            by.add('%s (%s)' % (r['licence']['confirmed_by'], r['licence'].get('terms_url') or 'no terms recorded'))
    # "cleared" is said only where a person read the terms and the record names who and which terms (`ledger.py voice`)
    said = lambda r: all(str((r.get('licence') or {}).get(k) or '').strip() for k in ('confirmed_by', 'terms_url'))
    if short:
        who = '; '.join('%s (%d file%s: %s%s)' % (k, len(v), '' if len(v) == 1 else 's', v[0], ' ...' if len(v) > 1 else '') for k, v in short.items())
        held = [r for r in voices if dest not in LGR.voice_audiences(r)]
        provs = []
        for r in held:
            for p, _, _ in LGR.voice_parts(r):
                if p not in provs:
                    provs.append(p)

        def reach(group, confirmed, one=False):
            """What is on record for these voices. A voice nobody confirmed is not called cleared: the sentence says who it
            may be shown to, in the words of the line under "No blocker" below and of the hand-off table (tools/export.py).
            A voice whose terms a person read, and found to stop short of this film's audience, is cleared for what they allow."""
            have = sorted({a for r in group for a in LGR.voice_audiences(r)}, key=LGR.AUDIENCES.index)
            if confirmed:
                names = '; '.join(sorted({'%s (%s)' % (r['licence']['confirmed_by'], r['licence']['terms_url']) for r in group}))
                return '%s cleared for %s, confirmed by %s' % ('is' if one else 'are', ('%s audiences only' % ' and '.join(have)) if have else 'no audience', names)
            return ('may be shown to %s audiences by default' % ' and '.join(have)) if have else ('has' if one else 'have') + ' no audience listed'
        unread, read = [r for r in held if not said(r)], [r for r in held if said(r)]
        if unread and read:
            on_record = '%d of these files %s, publishing terms not confirmed, and %d %s' % (len(unread), reach(unread, False, len(unread) == 1),
                                                                                           len(read), reach(read, True, len(read) == 1))
        else:
            on_record = 'these voices ' + (reach(read, True) if read else reach(unread, False) + '; publishing terms not confirmed')
        R.fix('Voice licence', 'The narration uses %s. On record, %s. This film is %s. %s. A person has to read the '
              'terms; this is not legal advice.' % (who, on_record, dest, '; '.join(LGR.provider_note(p) for p in provs)),
              'Either record that the terms allow it (`python tools/ledger.py voice --confirmed-by NAME --terms-url URL`), or voice the film with a licensed engine and build '
              'again. A narration file the film no longer uses can be deleted.')
    else:
        # A voice nobody has confirmed passes for an internal or a customer film because that is the default, and the line
        # says so, as the QA row `voice licence` does.
        n = '%d narration file%s (%s)' % (len(voices), '' if len(voices) == 1 else 's', ', '.join(labels))
        if all(said(r) for r in voices):
            R.ok('Voice licence', '%s cleared for %s; confirmed by %s.' % (n, dest, '; '.join(sorted(by))))
        else:
            R.ok('Voice licence', '%s may be shown to %s audiences by default; publishing terms not confirmed.' % (n, dest))


def check_footage(C, R):
    LGR, L, dest = C['LGR'], C['L'], C['dest']
    if LGR is None or L is None:
        return
    foot = _recs(C, 'footage')
    third = [r for r in foot if LGR.is_third_party(r)]
    legacy = [r['path'] for r in foot if LGR.is_unclassified(r)]
    own = [r['path'] for r in foot if not LGR.is_third_party(r) and not LGR.is_unclassified(r)]
    for r in third:
        miss = LGR.vetting_missing(r)
        if miss:
            R.fix('Footage', 'Third-party footage %s has nothing on record for: %s.' % (r['path'], ', '.join(m.replace('_', ' ') for m in miss)),
                  '`python tools/ledger.py footage %s --third-party stock|press|public-domain|customer-supplied --licence "..." --shows "..." --stands-for "..." '
                  '--legible-text "..." --checked-by NAME`, after reading the source\'s terms and looking at what the clip really shows.' % r['path'])
    for r in foot:
        if not LGR.is_third_party(r) and not LGR.licence_ok(r):
            R.fix('Footage', '%s has no licence on record.' % r['path'], '`python tools/ledger.py add %s --kind footage --licence "..."`.' % r['path'])
    if legacy:
        text = '%d footage record%s written before origins were recorded: %s. Such a record says "own recording" whatever the file is.' % (
            len(legacy), ' was' if len(legacy) == 1 else 's were', ', '.join(legacy[:5]))
        if dest == 'public':
            R.fix('Footage', text, 'Run `python tools/ledger.py adopt`: it classes each one, and third-party clips then need their licence and vetting.')
        else:
            R.owner('Footage', text + ' Run `python tools/ledger.py adopt` before this film goes further.')
    done = [r for r in third if not LGR.vetting_missing(r)]
    if done:
        R.ok('Footage', '%d third-party clip%s with kind, licence and vetting on record. Read each pair: %s.' % (len(done), '' if len(done) == 1 else 's', '; '.join(
            '%s (%s, %s) shows "%s" and stands for "%s", legible text: %s' % (r['path'], r['source'].get('third_party'), (r.get('licence') or {}).get('name'),
                                                                               (r.get('vetting') or {}).get('shows'), (r.get('vetting') or {}).get('stands_for'),
                                                                               (r.get('vetting') or {}).get('legible_text')) for r in done)))
    if own:
        R.ok('Own footage', '%d record%s for the product recording and what is extracted from it: %s%s. If one of these is not your own recording, record it with `ledger.py footage`.'
             % (len(own), '' if len(own) == 1 else 's', ', '.join(own[:8]), ' (+%d)' % (len(own) - 8) if len(own) > 8 else ''))
    elif not third and not legacy:
        R.note('footage: no footage on record.')
    # what the sources ask for
    hay = _norm(C['screen_text'] + '\n' + (C['post_text'] or '') + '\n' + str((C['cfg'].get('labels') or {}).get('close_small_print') or ''))
    for r in third:
        con = r.get('conditions') or {}
        credit = con.get('credit')
        if isinstance(credit, str) and credit.strip():
            if _within(credit, hay):
                R.ok('Footage credit', 'The credit "%s" asked for by the source of %s is in the film\'s text or in the post.' % (credit, r['path']))
            else:
                R.owner('Footage credit', 'The source of %s asks for the credit "%s". It is not in the film\'s on-screen text or captions%s. Say where it goes.'
                        % (r['path'], credit, ', nor in the post' if C['post_text'] else ' (no post text was given)'))
        if con.get('no_endorsement') and dest == 'public':
            R.owner('Footage', 'The source of %s asks that no endorsement by it is implied. Read the post and the film\'s wording with that in mind.' % r['path'])


def check_people(C, R):
    LGR, L, dest = C['LGR'], C['L'], C['dest']
    if LGR is None or L is None:
        return
    clear, held = [], []
    sources = LGR.extraction_sources(_recs(C))                # a file shown only through its extracted frames: the frames carry the review
    for r in _recs(C):
        st, ok, note = LGR.people_state(r)
        if st is None or (r['path'] in sources and os.path.basename(r['path']) not in C['screen_text']):
            continue                                            # (a source file the scene names is played as it is, and is judged itself)
        if ok and L.check_path(r['path'])[0] == 'stale':
            st, ok, note = 'unreviewed', False, 'the clip changed after its review'
        (clear if ok else held).append((r, st, note))
    for r, st, note in held:
        text = '%s: people %s (%s).' % (r['path'], st, note)
        if dest == 'public':
            R.fix('People in footage', text + ' A public film cannot use the clip as it is.',
                  '`python tools/people_check.py %s`, look at every sheet, then record what you saw: `python tools/ledger.py people %s --status none|behind|distant|identifiable '
                  '--by NAME [--clean-window A-B] [--crop "..."]`. Use only a stretch with nobody recognisable, or record a permission.' % (r['path'], r['path']))
    if held and dest != 'public':
        R.ok('People in footage', '%d clip%s not cleared for a public film (%s). That does not block a %s film; it would block a public one.'
             % (len(held), ' is' if len(held) == 1 else 's are', ', '.join('%s: %s' % (r['path'], st) for r, st, _ in held), dest))
    for r, st, note in clear:
        p = r.get('people') or {}
        if st == 'identifiable' and dest == 'public':
            R.owner('People in footage', '%s shows identifiable people. The permission on record is "%s" (recorded by %s on %s). Confirm that it covers a public release.'
                    % (r['path'], p.get('permission'), p.get('reviewed_by') or '?', p.get('date') or '?'))
    plain = [(r, st) for r, st, _ in clear if not (st == 'identifiable' and dest == 'public')]
    if plain:
        R.ok('People in footage', '%d clip%s reviewed by a person: %s. The check read the records; it did not look at the pictures.' % (len(plain), '' if len(plain) == 1 else 's', '; '.join(
            '%s: %s%s%s (%s, %s)' % (r['path'], st, (', frames %s to %s' % tuple(r['people']['clean_window'][:2])) if (r.get('people') or {}).get('clean_window') else '',
                                    (', ' + str(r['people']['crop'])) if (r.get('people') or {}).get('crop') else '',
                                    (r.get('people') or {}).get('reviewed_by') or '?', (r.get('people') or {}).get('date') or '?') for r, st in plain)))
    if not clear and not held:
        R.note('people: no footage record carries a people review, and none is third-party.')


def check_scan(C, R, scan=True, fps=SCAN_FPS, backend='auto', engine=None, frames=None, budget=SCAN_BUDGET_S):
    """`engine` = (backend object, leak-gate module) replaces the engine loader; `frames` replaces the film reader (selftest)."""
    LG = engine[1] if engine else _module('leak_gate', os.path.join(HERE, '..', 'gates'), os.path.join(C['project'], 'gates'))
    NS = _name_scan(C['project'])
    terms, has_glossary = scan_terms(C['project'], C['cfg'], C['qa'], LG, NS)
    C['terms'] = terms
    count = {k: sum(1 for t in terms if t['kind'] == k) for k in ('never', 'glossary', 'retired')}
    listing = ', '.join('%d %s%s' % (count[k], word, '' if count[k] == 1 else 's') for k, word in (('never', 'never-on-screen term'), ('glossary', 'glossary `never` form'),
                                                                                              ('retired', 'retired word')) if count[k])
    if not terms:
        R.note('text on screen: not configured, skipped (no never-on-screen list and no glossary).')
        return None
    if not scan:
        R.owner('Text on screen', 'The text scan was switched off (--no-scan). Watch the film for %s.' % listing)
        return None
    if NS is None:
        R.owner('Text on screen', 'The text scan did not run: gates/name_scan_gate.py, whose matcher this check uses, is not in this project. Watch the film for %s.' % listing)
        return None
    be, why = (engine[0], '') if engine else (None, 'the leak gate could not be loaded (it needs numpy and Pillow)')
    if not engine and LG is not None:
        be, why = LG.pick_backend(backend, fastest=True)
    if be is None:
        R.owner('Text on screen', 'The text scan did not run: %s. Watch the film for %s.' % ((why or 'no text recognition engine')[:160], listing))
        return None
    block = C['qa'].get('name_scan')
    allow = [str(a) for a in ([block['allow']] if isinstance(block.get('allow'), str) else block.get('allow') or [])] if isinstance(block, dict) else []
    try:
        # the credit line the build stamps on the end screen names the plugin's creator: it is not a leak of the footage
        own = LG.own_line({'cfg': C['cfg'], 'project': C['project']}, LG._film_dur(C['film'])) if frames is None and hasattr(LG, 'own_line') and hasattr(LG, '_film_dur') else None
        res = scan_film(C['film'], terms, be, LG, fps, frames, budget, own, allow, NS)
    except Exception as e:
        R.owner('Text on screen', 'The text scan stopped (%s: %s). Watch the film for %s.' % (type(e).__name__, str(e)[:120], listing))
        return None
    if own:
        R.note('text on screen: the credit line the build stamps on the end screen is not counted.')
    if res['stopped'] is not None:
        R.owner('Text on screen', 'The text scan read the film up to %s and stopped there: the text engine on this machine (%s) is too slow to read the whole film in %d minutes. '
                'Watch the rest for %s, or run the check with a lower --scan-fps or on a machine with the faster engine.'
                % (clock(res['stopped']), getattr(be, 'name', 'engine'), int(budget // 60), listing))
    for h in res['hits']:
        shown = redact(h['term']) if h['secret'] else h['term']
        if h['kind'] == 'never':
            how = {'inside': ' inside a longer word', 'near': ' with one character different (a look-alike word, or a letter the engine misread)'}.get(h.get('level'), '')
            R.fix('Text on screen', 'A never-on-screen term ("%s") can be read%s at %s (%d frame%s of the scan).' % (shown, how, spans(h['times'], 1.0 / fps), len(h['times']),
                                                                                                                   '' if len(h['times']) == 1 else 's'),
                  'Blur the name in the source frames (python tools/name_scrub.py --apply, extract the clips again, python tools/name_scrub.py --verify) or change the shot, '
                  'then build and check again.' + (' A word that only looks like the name is listed in qa.json name_scan.allow.' if how else ''))
        else:
            R.fix('Text on screen', 'The %s "%s" can be read at %s (%d frame%s of the scan).' % ('retired word' if h['kind'] == 'retired' else 'glossary `never` form', shown,
                                                                                               spans(h['times'], 1.0 / fps), len(h['times']), '' if len(h['times']) == 1 else 's'),
                  'Change the wording where the film draws it; where the product itself shows it, choose another moment of the recording or mask it.')
    odd = unreadable_terms(terms)
    if odd:                                                    # said once, without the terms themselves: a never-on-screen term is not printed
        R.owner('Text on screen', '%d of the %d terms %s written in a script other than Latin. The text engine used here may not recognise such text, so the scan '
                'says nothing about %s: watch the film for %s.' % (len(odd), len(terms), 'is' if len(odd) == 1 else 'are', 'it' if len(odd) == 1 else 'them',
                                                                    'it' if len(odd) == 1 else 'them'))
    if not res['hits'] and res['stopped'] is None:
        R.ok('Text on screen', 'Looked for %s on %d frames of the finished film (%g a second): none was read.' % (listing, res['frames'], fps))
    R.note('text on screen: %d frames at %g a second, %d recognition passes with %s (%d unchanged frames kept their text). A word shown for less than %.1f s between two '
           'samples can be missed, and recognition is not perfect: a clean scan lowers the risk and does not replace watching the film.'
           % (res['frames'], fps, res['passes'], getattr(be, 'name', 'the engine'), res['reused'], 1.0 / fps))
    return res


def check_post(C, R):
    post, dest = C['post_text'], C['dest']
    if post is None:
        if dest == 'public':
            R.owner('Post', 'No post text was given (--post FILE), so the figures in the post were not compared with the film\'s claims.')
        return None
    if dest != 'public':
        R.owner('Post', 'A post text was given and the destination is "%s". If the post is public, run the check again with --destination public: voices and people are judged more strictly.' % dest)
    try:
        _reader()
    except RuntimeError as e:                                  # no reader of figures: said, never a silent pass
        R.owner('Post', 'The figures in the post were not compared with claims.json: %s. Compare them by hand.' % e)
        return None
    if not isinstance(C['claims'], dict):
        res = {'numbers': len(numbers_in(post)), 'unlisted': [], 'rounded': [], 'fastest': []}
        if res['numbers']:
            R.fix('Post', 'The post has %d number%s and the project has no claims.json to trace them to.' % (res['numbers'], '' if res['numbers'] == 1 else 's'),
                  'List every figure with its source in claims.json, or take the figures out of the post.')
        else:
            R.ok('Post', 'The post contains no number.')
        return res
    res = check_post_numbers(post, C['claims'])
    for raw, sent in res['unlisted']:
        R.fix('Post', 'The post says "%s" (in: "%s"). claims.json lists no such figure.' % (raw, sent[:140]),
              'Use the figure the film shows and claims.json lists, or add the figure to claims.json with its source. A number that is not a claim goes under `not_claims`.')
    for raw, r, sent in res['fastest']:
        R.fix('Post', 'The post quotes "%s" (in: "%s"). claims.json records %d runs of %s, from %g to %g %s, and %g is the fastest.'
              % (raw, sent[:140], r['runs'], r['id'], r['lo'], r['hi'], r['unit'], r['lo']),
              'Say so in the same sentence ("the fastest of %d runs") or give the range.' % r['runs'])
    if not res['unlisted'] and not res['fastest']:
        R.ok('Post', '%s.%s' % (('All %d numbers in the post are in claims.json' % res['numbers']) if res['numbers'] else 'The post contains no number',
                                (' Rounded in the post: %s.' % ', '.join('%s from %s' % x for x in res['rounded'])) if res['rounded'] else ''))
    if C.get('cut') is not None:                               # a cut says less than the film: a listed figure it no longer speaks goes to the owner
        kept = kept_sentences(C)
        said = [(v, 'a kept sentence') for n in numbers_in(' '.join(s['text'] for s in kept), post=False) for v in n['values']]
        facts = claim_numbers(C['claims'])
        res['unsaid'] = [(n['raw'], sentence_at(post, n['start'])) for n in numbers_in(post) if cover(n, facts['known'])[0] and not cover(n, said)[0]]
        for raw, sent in res['unsaid']:
            R.owner('Post', 'The post says "%s" (in: "%s"). claims.json lists the figure, and the cut-down "%s" does not say it in the %d sentence%s it keeps. Confirm '
                    'that the cut still shows it on screen, or take it out of the post.' % (raw, sent[:140], cut_name(C), len(kept), '' if len(kept) == 1 else 's'))
    R.note('post: %d characters, %d numbers compared with claims.json (values, claim phrases, numbers, not_claims). A number is compared by its value, not by '
           'what it counts: "3 times faster" is covered by a claim of three regions. Read the post against the film all the same.' % (len(post), res['numbers']))
    return res


def check_wording(C, R):
    """Sweeping words of a public film (every, all, never, always, nobody, nothing) that stand outside a sourced
    wording of claims.json, as tools/wording_sheet.py reads them. QA only warns on them, so they are said here: under
    "only the owner can confirm", or under "fix first" when qa.json says "absolutes": {"sweeping": "fail"}. For a
    cut-down the narration is the sentences the cut keeps, and the long film's caption rows are left out."""
    if C['dest'] != 'public':
        return None
    try:
        rev = _reader().review(C['project'])
    except Exception as e:
        R.owner('Wording', 'The narration and the on-screen text were not read for sweeping words (%s: %s). Read the script for every, all, never, always, '
                'nobody and nothing: each one is a claim about the world or a statement of scope the film shows.' % (type(e).__name__, str(e)[:120]))
        return None
    rows = {r.get('id'): r for r in rev.get('rows') or [] if isinstance(r, dict)}
    items = [f for f in rev.get('findings') or [] if f.get('kind') == 'absolute' and f.get('sweeping')]
    scope = 'the narration, the captions and the authored on-screen text'
    if C.get('cut') is not None:
        kept = [(s['phase'], _norm(s['text'])) for s in kept_sentences(C)]

        def in_cut(f):
            r = rows.get(f.get('row')) or {}
            if r.get('kind') == 'caption':
                return False                                    # the long film's captions; the cut's own repeat its kept sentences
            if r.get('kind') != 'narration':
                return True                                     # an on-screen string: the cut shows parts of the same picture
            said = _norm(r.get('text') or '')
            return any(ph == str(r.get('phase') or '') and said and (said in text or text in said) for ph, text in kept)
        items = [f for f in items if in_cut(f)]
        scope = 'the %d sentence%s the cut-down "%s" keeps and the authored on-screen text' % (len(kept), '' if len(kept) == 1 else 's', cut_name(C))
    if not items:
        R.ok('Wording', 'No sweeping word (every, all, never, always, nobody, nothing) stands outside a sourced wording in %s.' % scope)
        return rev
    listing = '; '.join('"%s" in %s' % (f.get('raw'), f.get('where') or '?') for f in items[:SWEEPING_SHOWN]) + (
        ' (+%d more, all in out/wording_sheet.md)' % (len(items) - SWEEPING_SHOWN) if len(items) > SWEEPING_SHOWN else '')
    text = '%d sweeping word%s outside a sourced wording, in %s: %s.' % (len(items), ' stands' if len(items) == 1 else 's stand', scope, listing)
    if rev.get('sweeping') == 'fail':
        R.fix('Wording', text + ' qa.json "absolutes": {"sweeping": "fail"} asks for each one to sit in a sourced wording.',
              'Put each one inside a claim phrase or a `words` entry of claims.json that has a source, or say what the film shows; `python tools/wording_sheet.py` lists them.')
    else:
        R.owner('Wording', text + ' Each one is either a claim about the world, which needs a source, or a statement of scope the film shows. Confirm each one for a public release.')
    return rev


def check_sound(C, R):
    """Whether a person confirmed listening to this build (audio/sound_sheet.py, v5.3). A project without that tool gets
    no item, as on 5.2.6. A film is never held for it: without a matching record the owner is told."""
    folder = os.path.join(C['project'], 'audio')
    SS = _module('sound_sheet', folder) if os.path.exists(os.path.join(folder, 'sound_sheet.py')) else None
    if SS is None or not hasattr(SS, 'listened'):
        return
    try:
        state, rec = SS.listened(C['project'], C['film'])
    except Exception:
        state, rec = 'none', None
    if state == 'confirmed' and isinstance(rec, dict):
        R.ok('Sound', '%s confirmed listening to this build of the film%s.' % (rec.get('by'), (': ' + str(rec['note'])) if rec.get('note') else ''))
    else:
        R.owner('Sound', 'The sound has not been confirmed by listening%s. The gates measure the sound; they do not hear it. Listen to this build, then record it: '
                '`python audio/sound_sheet.py confirm --by NAME`.' % ((': %s confirmed an earlier build, not this one' % rec.get('by')) if state == 'stale' and isinstance(rec, dict) else ''))


def read_lock(path):
    """{'by', 'date', 'film_sha', 'script_sha'} from the sign-off bullets of STORYBOARD.md "## Locked", or None when there
    is no sign-off. The two sha256 prefixes are read from optional bullets
        - film: <file> · sha256 <hex>        - script: vo_script.py · sha256 <hex>
    which bind a sign-off to exact files; a lock without them is compared by date."""
    m = re.search(r'^##\s+Locked\b(.*?)(?=^##\s|\Z)', _read(path), re.M | re.S | re.I)
    if not m:
        return None
    by = re.search(r'^\s*-\s*signed off by:\s*(\S.*)$', m.group(1), re.M | re.I)
    if not by:
        return None
    d = re.search(r'^\s*-\s*signed off date:\s*(\d{4})-(\d{2})-(\d{2})', m.group(1), re.M | re.I)
    date = None
    if d:
        try:
            date = datetime.date(int(d.group(1)), int(d.group(2)), int(d.group(3)))
        except ValueError:
            date = None
    sha = lambda key: (re.search(r'^\s*-\s*%s:.*?\bsha256\s+([0-9a-f]{8,64})\b' % key, m.group(1), re.M | re.I) or [None, None])[1]
    return {'by': by.group(1).strip(), 'date': date, 'film_sha': sha('film'), 'script_sha': sha('script')}


def check_signoff(C, R, sha):
    project = C['project']
    lock = read_lock(C['storyboard'])
    script = os.path.join(project, 'vo_script.py')
    days = [('the film', _day(C['film']))] + ([('the narration script', _day(script))] if os.path.exists(script) else [])
    delivered = _json(os.path.join(project, 'out', 'delivery.json'))
    for d in (delivered.get('deliveries') or []) if isinstance(delivered, dict) else []:
        if isinstance(d, dict) and d.get('sha256') == sha:
            R.ok('Sign-off', 'Approved for delivery by "%s" on %s; the approval names this exact file.' % (d.get('approved_by'), str(d.get('date'))[:10]))
    if lock is None:
        R.owner('Sign-off', 'No sign-off is on record (%s has no "signed off by" line). Say who approved this version, or sign it: `python tools/review_pack.py --lock --by NAME`.'
                % os.path.basename(C['storyboard']))
    elif lock['film_sha'] or lock['script_sha']:                # a lock that names exact files: those need no dates
        other = []
        if lock['film_sha'] and not sha.startswith(lock['film_sha'].lower()):
            other.append(('names the film it was given for (sha256 %s), not this cut-down (%s)' if C.get('cut') is not None else
                          'names another build of the film (sha256 %s, this file is %s)') % (lock['film_sha'][:12], sha[:12]))
        if lock['script_sha'] and os.path.exists(script) and not sha256_file(script).startswith(lock['script_sha'].lower()):
            other.append('names an earlier narration script')
        # A lock can name one of the two files only (signed before the first build, it names the script and no film).
        # The file it does not name is held to the lock's date, as under a lock that names neither.
        named = {'the film': lock['film_sha'], 'the narration script': lock['script_sha']}
        loose = [(what, day) for what, day in days if not named[what]]
        newer = ['%s (%s)' % (what, day.isoformat()) for what, day in loose if day and lock['date'] and day > lock['date']]
        if newer:
            other.append('does not name %s, changed after it' % ' and '.join(newer))
        elif loose and lock['date'] is None:
            other.append('does not name %s and has no readable date to compare %s with' % (' and '.join(w for w, _ in loose), 'it' if len(loose) == 1 else 'them'))
        if other:
            R.owner('Sign-off', 'The sign-off by %s%s %s. Ask whether it covers this version, or sign again.'
                    % (lock['by'], (' on ' + lock['date'].isoformat()) if lock['date'] else '', ' and '.join(other)))
        else:
            R.ok('Sign-off', 'Signed off by %s%s; the lock names %s by sha256%s.'
                 % (lock['by'], (' on ' + lock['date'].isoformat()) if lock['date'] else '',
                    ' and '.join(x for x in ('this exact film' if lock['film_sha'] else '', 'this narration script' if lock['script_sha'] else '') if x),
                    (', and %s not newer than its date' % ' and '.join('%s (%s) is' % (w, d.isoformat()) for w, d in loose if d)) if any(d for _, d in loose) else ''))
    elif lock['date'] is None:
        R.owner('Sign-off', 'Signed off by %s with no readable date, so it cannot be compared with the film. Ask whether the sign-off covers this version.' % lock['by'])
    else:
        newer = ['%s (%s)' % (what, day.isoformat()) for what, day in days if day and day > lock['date']]
        if newer:
            R.owner('Sign-off', 'The sign-off by %s is dated %s. Changed after it: %s. Ask whether it covers this version, or sign again.' % (lock['by'], lock['date'].isoformat(), ', '.join(newer)))
        else:
            R.ok('Sign-off', 'Signed off by %s on %s; %s not newer. The lock records a date, not a time, and file dates can be wrong after a copy.'
                 % (lock['by'], lock['date'].isoformat(), ' and '.join('%s (%s)' % (w, d.isoformat()) for w, d in days if d) + (' is' if len([1 for _, d in days if d]) == 1 else ' are')))
    # the read-aloud sign-off of the narration script (narration_lint.py approve)
    ap = os.path.join(project, 'vo', 'script_approval.json')
    want = str(((C['qa'].get('narration') or {}).get('require_signoff')) or '').lower()
    if os.path.exists(ap) and os.path.exists(script):
        doc, state = _json(ap, {}) or {}, None
        NL = _module('narration_lint', project, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..'))
        if NL is not None:
            try:
                state = NL.check_approval(project, NL.load_rows(script))[0]
            except Exception:
                state = None
        if state is None:
            state = 'stale' if os.path.getmtime(script) > os.path.getmtime(ap) + 2 else 'signed'
        if state == 'stale':
            R.owner('Script sign-off', 'The read-aloud sign-off of the narration by %s covers an earlier script: the words changed after it.' % (doc.get('by') or 'somebody'))
        elif state == 'signed' and doc.get('mode') == 'delegated':   # the QA row `narration signoff` does not take this for a sign-off either
            R.owner('Script sign-off', 'The narration script was signed off by a delegated run (%s): nobody read it aloud.' % (doc.get('by') or 'somebody'))
        elif state == 'signed':
            R.ok('Script sign-off', 'The narration script as it is now was read aloud and signed off by %s.' % (doc.get('by') or 'somebody'))
    elif want in ('warn', 'require') and os.path.exists(script):
        R.owner('Script sign-off', 'qa.json asks for a read-aloud sign-off of the narration and none is on file (vo/script_approval.json).')
    notes = (_json(os.path.join(project, 'out', 'review', 'review_notes.json'), {}) or {}).get('notes') or []
    pending = sum(1 for n in notes if isinstance(n, dict) and n.get('accepted') is None)
    if pending:
        R.owner('Review notes', '%d reviewer note%s still undecided (out/review/review_notes.json).' % (pending, ' is' if pending == 1 else 's are'))


def storyboard_beats(path):
    """[{'number', 'title', 'real', 'picture'}] from STORYBOARD.md, through tools/storyboard.py when it loads, else by a plain read."""
    text = _read(path)
    if not text:
        return None
    SB = _module('storyboard', HERE)
    if SB is not None:
        try:
            man = SB.parse(text)
            return [{'number': b.get('number'), 'title': b.get('title') or '', 'real': str(b.get('real') or (b.get('fields') or {}).get('real') or '').split(' ')[0].lower(),
                     'picture': str((b.get('fields') or {}).get('picture') or '').split(' ')[0].lower()} for b in man.get('beats', [])]
        except Exception:
            pass
    beats = []
    for m in re.finditer(r'^#{2,3}\s*(?:Beat|Frame|Scene|Shot)?\s*(\d{1,3})\s*[-\u2013\u2014:.\u00b7]*\s*(.*?)\s*$(.*?)(?=^#{2,3}\s|\Z)', text, re.M | re.S | re.I):
        f = dict((k.strip().lower(), v.strip()) for k, v in re.findall(r'^\s*[-*]\s*([A-Za-z_]+)\s*:\s*(.*)$', m.group(3), re.M))
        if 'real' in f:
            beats.append({'number': int(m.group(1)), 'title': re.sub(r'\s*\([^()]*\)\s*$', '', m.group(2)), 'real': f['real'].split(' ')[0].lower(),
                          'picture': f.get('picture', '').split(' ')[0].lower()})
    return beats


def check_labels(C, R):
    if C['dest'] != 'public':
        return
    labels = C['cfg'].get('labels')
    beats = storyboard_beats(C['storyboard'])
    name = lambda b: '%02d %s' % (b['number'] or 0, b['title'])
    rebuilt = [b for b in beats or [] if b['real'] == 'recreated']
    typed = any(b['picture'] for b in beats or [])
    screens = [b for b in rebuilt if b['picture'] == 'product'] if typed else None
    if not isinstance(labels, dict):
        if beats is None:
            R.owner('Rebuilt interface', 'film.json has no "labels" decision and there is no storyboard to read. Say whether the film shows a rebuilt product screen, and whether it carries a label.')
        elif rebuilt:
            R.owner('Rebuilt interface', 'film.json has no "labels" decision, and %d beat%s rebuilt for the film (%s). If one of them rebuilds a product screen, decide whether it carries a '
                    'label before a public release: film.json labels.rebuilt_interface is the tag text, or false.' % (len(rebuilt), ' is' if len(rebuilt) == 1 else 's are', '; '.join(name(b) for b in rebuilt[:6])))
        return
    tag = labels.get('rebuilt_interface')
    if isinstance(tag, str) and tag.strip():
        if _within(tag, _norm(C['screen_text'])):
            R.ok('Rebuilt interface', 'The tag "%s" that film.json asks for on rebuilt interfaces is in the scene sources.' % tag)
        else:
            R.fix('Rebuilt interface', 'film.json asks for the on-screen tag "%s" on rebuilt interfaces, and the scene sources do not contain it.' % tag,
                  'Draw the tag on the rebuilt beats, or change the decision in film.json labels.')
        return
    shown = screens if screens is not None else rebuilt
    if beats is None:
        R.owner('Rebuilt interface', 'film.json says rebuilt interfaces carry no label, and there is no storyboard to say whether the film shows one. Confirm for a public release.')
    elif shown:
        R.owner('Rebuilt interface', '%d beat%s rebuilt for the film and shown with no label, by the decision in film.json (labels.rebuilt_interface: false): %s.%s '
                'A viewer may take a rebuilt screen for the product. Confirm the decision for a public release.'
                % (len(shown), ' is' if len(shown) == 1 else 's are', '; '.join(name(b) for b in shown[:6]),
                   '' if screens is not None else ' The storyboard does not say which of them are product screens (`picture:`).'))
    else:
        R.ok('Rebuilt interface', 'The storyboard has no rebuilt product screen, so no label is owed.')


def invented_names(text):
    """The names a brief lists under "## Invented names": one bullet a name, each once, in the order written. A spaced
    long dash ends the name and starts a note, and a comment is not a name. None when the brief has no such section,
    so a project without it is reported as before; a section that lists nothing gives []."""
    names, seen, inside, found = [], set(), False, False
    for raw in re.sub(r'<!--.*?-->', '', text or '', flags=re.S).splitlines():
        m = re.match(r'^#{2,3}\s+(.+?)\s*$', raw)
        if m:
            head = m.group(1).strip().lower()
            inside = head == 'invented names' or head.startswith(('invented names ', 'invented names:', 'invented names('))
            found = found or inside
            continue
        s = raw.strip()
        if not (inside and s.startswith(('- ', '* '))):
            continue
        name = ' '.join(re.split(r'\s+[—–]\s+', s[2:].strip())[0].split())
        if len(name) > 1 and name[0] == name[-1] and name[0] in '"`':
            name = name[1:-1].strip()
        if name and name.casefold() not in seen:
            seen.add(name.casefold()); names.append(name)
    return names if found else None


def _name_key(LGR, name):
    """What makes two spellings one invented name: the ledger's own key (letters and digits, case ignored). A name with
    no Latin letter or digit has an empty key there, so it is compared as written."""
    slug = re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-')
    if LGR is not None and hasattr(LGR, 'name_slug'):
        return (LGR.name_slug(name), '' if slug else ' '.join(str(name).split()).casefold())
    return (slug or 'name', '' if slug else ' '.join(str(name).split()).casefold())


def check_names(C, R):
    LGR, L, dest = C['LGR'], C['L'], C['dest']
    names = L.names() if L is not None else []
    cfg, qa = C['cfg'], C['qa']
    brief_text = _read(os.path.join(C['project'], qa.get('brief') or 'BRIEF.md'))
    brief = re.search(r'^honesty_line:\s*(.+)$', brief_text, re.M)
    says = ' '.join([str((cfg.get('labels') or {}).get('synthetic_data') or '') if isinstance(cfg.get('labels'), dict) else '', ' '.join(str(x) for x in qa.get('required_phrases') or []),
                     brief.group(1) if brief else ''])
    fictional = bool(re.search(r'\bfiction', says, re.I))
    good = []
    for n in names:
        c = n.get('check') or {}
        if not LGR.name_check_ok(n):
            text = 'No register check is on file for the invented name "%s".' % n.get('name')
            how = ('Look the name up in a company register and on the web, then `python tools/ledger.py name "%s" --register "..." --result clear|match --checked-by NAME`.' % n.get('name'))
            if dest == 'public':
                R.fix('Invented names', text, how)
            else:
                R.owner('Invented names', text + ' ' + how)
        elif c.get('result') == 'match':
            text = 'The invented name "%s" matched a real organisation in %s (checked by %s on %s).' % (n.get('name'), c.get('register'), c.get('checked_by'), c.get('date'))
            tag = (cfg.get('labels') or {}).get('synthetic_data') if isinstance(cfg.get('labels'), dict) else None
            if isinstance(tag, str) and re.search(r'\bfiction', tag, re.I):
                R.owner('Invented names', text + ' The film says on screen that the company is fictional ("%s"). Confirm that the tag is enough, or rename it.' % tag.strip())
            else:
                R.fix('Invented names', text + ' Nothing on screen says the company is fictional.',
                      'Rename it before more data and recordings carry it, or label the film (film.json labels.synthetic_data). If it is meant to be the real organisation, retire '
                      'the entry (`ledger.py name "%s" --retire`) and treat it as a real name.' % n.get('name'))
        else:
            good.append('%s (%s, %s, %s)' % (n.get('name'), c.get('register'), c.get('checked_by'), c.get('date')))
    if good:
        R.ok('Invented names', '%d invented name%s with a clear register check on file: %s.' % (len(good), '' if len(good) == 1 else 's', '; '.join(good)))
    # v5.3: the brief's own list. A name on it that the ledger has an entry for was reported above from that entry; one
    # the ledger does not know goes to the owner. The list alone never adds a point to fix first.
    listed = invented_names(brief_text) or []
    if listed:
        entries = dict((_name_key(LGR, r.get('name')), r) for r in (L.names(retired=True) if L is not None else []))
        known = 0
        for name in listed:
            rec = entries.get(_name_key(LGR, name))
            if rec is None:
                R.owner('Invented names', 'The invented name "%s" has not been checked against real companies and products. BRIEF.md lists it under "## Invented names", and the media '
                        'ledger holds no register check for it. Look the name up in a company register and on the web, then `python tools/ledger.py name "%s" --register "..." '
                        '--result clear|match --checked-by NAME`.' % (name, name))
            elif rec.get('retired'):
                R.owner('Invented names', 'BRIEF.md lists "%s" under "## Invented names", and its entry in the media ledger is retired, so the name is treated as a real one. Take it '
                        'off the list, or record it again as an invented name with its register check.' % name)
            else:
                known += 1
        R.note('invented names: the %d name%s BRIEF.md lists under "## Invented names" %s looked up in the media ledger (%d on file).'
               % (len(listed), '' if len(listed) == 1 else 's', 'was' if len(listed) == 1 else 'were', known))
    elif not names:
        if fictional and dest == 'public':
            R.owner('Invented names', 'The film says its company is fictional, and no invented name is on file. List each invented organisation name and check it against a company register '
                    'and the web: `python tools/ledger.py name "<name>" --register "..." --result clear|match --checked-by NAME`. An invented name can turn out to be somebody\'s real one.')
        else:
            R.note('invented names: none on file.')


# ----------------------------------------------------------------------------------------------- the run
def run(project, film=None, destination=None, post=None, scan=True, fps=SCAN_FPS, backend='auto', write=True, engine=None, frames=None, now=None,
        budget=SCAN_BUDGET_S):
    """Run every check and (with `write`) write RELEASE_CHECK.md and release_check.json: into out/ for the film, into
    out/cuts/<name>/ for a cut-down, so the record of a cut never replaces the film's. Returns (report, doc); doc
    "written" names the two files, relative to the project."""
    if destination and destination.lower() not in DESTINATIONS:
        raise RuntimeError('--destination is one of %s' % ', '.join(DESTINATIONS))
    C = load(project, film, destination, post)
    if post and C['post_text'] == '' and not os.path.exists(post):
        raise RuntimeError('no post text at %s' % post)
    R = Report()
    if C['dest'] not in DESTINATIONS:
        R.fix('Destination', 'film.json "destination" is "%s". It must be one of %s.' % (C['dest'], ', '.join(DESTINATIONS)), 'Correct it; this check then judged the film as public.')
        C['dest'] = 'public'
    sha = sha256_file(C['film'])
    check_voices(C, R); check_footage(C, R); check_people(C, R)
    scan_res = check_scan(C, R, scan, fps, backend, engine, frames, budget)
    post_res = check_post(C, R)
    check_wording(C, R); check_sound(C, R)
    check_signoff(C, R, sha); check_labels(C, R); check_names(C, R); check_qa(C, R)
    dur = None
    try:
        dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', C['film']], capture_output=True, text=True).stdout.strip().split(',')[0])
    except (ValueError, OSError):
        dur = None
    when = now or datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    name = cut_name(C)
    if name:
        R.note('cut-down: this report is about the cut "%s" (it keeps %d sentence%s). Its QA is the cut\'s own checks, the sweeping words and the post are held against '
               'what it keeps, and the record is written to %s, beside the cut\'s other records.'
               % (name, len(kept_sentences(C)), '' if len(kept_sentences(C)) == 1 else 's', record_dir(C)[1]))
    head = {'film_name': os.path.basename(C['film']),
            'rows': [('film', '`%s`' % C['film_rel'])] + ([('cut-down', '`%s` of `%s`' % (name, C['cut'].get('film') or 'the film'))] if name else [])
            + [('sha256', '`%s`' % sha), ('length', ('%s (%.1f s)' % (clock(dur), dur)) if dur else 'not read (ffprobe)'),
               ('destination', '%s (%s)' % (C['dest'], C['dest_from'])),
               ('post text', ('%s, %d characters' % (os.path.basename(post), len(C['post_text']))) if post else 'none given'), ('checked', when)]}
    out, out_rel = record_dir(C)
    doc = {'film': C['film_rel'], 'sha256': sha, 'destination': C['dest'], 'checked': when, 'post': os.path.basename(post) if post else None,
           'verdict': R.verdict(), 'fix_first': R.part(FIX), 'owner': R.part(OWNER), 'no_blocker': R.part(OK), 'method': R.method,
           'scan': ({k: scan_res[k] for k in ('frames', 'passes', 'reused')} if scan_res else None),
           'post_numbers': ({'numbers': post_res['numbers'], 'unlisted': len(post_res['unlisted']), 'fastest': len(post_res['fastest'])} if post_res else None),
           'written': ['%s/RELEASE_CHECK.md' % out_rel, '%s/release_check.json' % out_rel] if write else []}
    if name:
        doc['cut'] = name
    if write:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, 'RELEASE_CHECK.md'), 'w', encoding='utf-8', newline='\n') as f:
            f.write(R.markdown(head))
        with open(os.path.join(out, 'release_check.json'), 'w', encoding='utf-8', newline='\n') as f:
            json.dump(doc, f, indent=1, ensure_ascii=False); f.write('\n')
    return R, doc


def record_dir(C):
    """(folder, the same relative to the project) where the record of this check is written: out/ for the film,
    out/cuts/<name>/ for a cut-down."""
    if C.get('cut') is not None and C.get('cut_home'):
        try:
            return C['cut_home'], os.path.relpath(C['cut_home'], C['project']).replace('\\', '/')
        except ValueError:
            pass
    return os.path.join(C['project'], 'out'), 'out'


def record_path(project, film=None):
    """Where release_check.json of a film is, or would be: out/release_check.json, or out/cuts/<name>/release_check.json
    when `film` is a cut-down of this project. For a tool that needs the record of one file (tools/deliver.py reads
    the same two places before it moves a public film)."""
    project = os.path.abspath(project)
    CD = _module('cutdown', HERE, os.path.join(project, 'tools'))
    home = None
    if film and CD is not None and hasattr(CD, 'record_for'):
        try:
            home = CD.record_for(project, film)[0]
        except Exception:
            home = None
    return os.path.join(home or os.path.join(project, 'out'), 'release_check.json')


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given, else upwards from the working
    directory and from this file. A --project that is not a folder is refused: the command line stops it before it
    comes here, because a mistyped path that lies inside a film's folder would resolve to that film, whose record this
    check would then replace. A --project that is a folder with no film.json of its own, the film's out/ for example,
    stands for the film around it."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base or os.getcwd())
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return os.path.abspath(start or os.getcwd())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project'); ap.add_argument('--film', help='film path relative to the project (default: film.json output)')
    ap.add_argument('--destination', choices=DESTINATIONS, help='judge the film for this audience instead of film.json "destination"')
    ap.add_argument('--post', help='a text file with the post or description that will carry the film')
    ap.add_argument('--no-scan', action='store_true', help='do not read the film\'s frames (the scan is then listed for the owner)')
    ap.add_argument('--scan-fps', type=float, default=SCAN_FPS, help='frames a second read from the finished film (default 1)')
    ap.add_argument('--scan-budget', type=float, default=SCAN_BUDGET_S, help='seconds of work after which the scan stops and says how far it got (default 900)')
    ap.add_argument('--backend', default='auto', choices=('auto', 'winocr', 'rapidocr', 'none'))
    ap.add_argument('--json', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if ns.project and not os.path.isdir(ns.project):           # never looked up in the folders above it: that would be another film
        print('release_check.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    project = find_project(ns.project)
    if not os.path.exists(os.path.join(project, 'film.json')):
        print('release_check.py: no film.json in %s' % project, file=sys.stderr); return 2
    if ns.scan_fps <= 0:
        print('release_check.py: --scan-fps is above 0', file=sys.stderr); return 2
    post = os.path.abspath(ns.post) if ns.post else None
    try:
        R, doc = run(project, ns.film, ns.destination, post, not ns.no_scan, ns.scan_fps, ns.backend, budget=ns.scan_budget)
    except RuntimeError as e:
        print('release_check.py: %s' % e, file=sys.stderr); return 2
    if ns.json:
        print(json.dumps(doc, indent=1, ensure_ascii=False))
    else:
        print('RELEASE CHECK  %s  sha256 %s  destination %s' % (doc['film'], doc['sha256'][:12], doc['destination']))
        for part, title in PART_TITLES:
            items = R.part(part)
            print('\n%s (%d)' % (title, len(items)))
            for i in items:
                print('  - %s: %s%s' % (i['topic'], i['text'], ('  Fix: ' + i['fix']) if i['fix'] else ''))
        print('\n%s  Written: %s' % (doc['verdict'], ', '.join(doc.get('written') or [])))
    return 1 if doc['fix_first'] else 0


# ----------------------------------------------------------------------------------------------- selftest
class _StubLeakGate(object):
    """The two functions of gates/leak_gate.py the scan calls, for a selftest with no engine: text is read from a table.
    The matching itself is not stubbed: it is the real Term of gates/name_scan_gate.py."""

    def __init__(self, by_time):
        self.by_time = by_time

    def ocr_image(self, backend, im, width):
        return [{'text': t} for t in self.by_time.get(im.info.get('t'), [])]

    @staticmethod
    def load_denylist(project, qa):
        return []


def selftest():
    """Synthetic projects in a temporary folder: a film that must be stopped, the same film made honest, and a 5.2.6 project."""
    import shutil, tempfile
    from PIL import Image
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    # ---- the pure parts: numbers, cover, terms
    post = ('We cut the Monday report from a day to 18 seconds.\n1. Three regions were over target on 6 December 2026.\n2. The agent answered 1,512 orders in 2:51, '
            'about 70% faster than v5.3.\nNo one waits. Read more: https://example.com/2026/12/report-42 #Acme2026 @acme_team\nIt took one second to start and twenty-three steps to finish.')
    raws = [n['raw'] for n in numbers_in(post)]
    t(raws == ['18', 'Three', '1,512', '2:51', '70', 'one', 'twenty-three'], 'numbers of a post: figures kept; a list number, a day, a year, a version, a link, a hashtag and "no one" left out (%s)' % raws)
    t([n['values'][0] for n in numbers_in('two point five million, 3.5x, $2M, one hundred and five, 40 thousand')] == [2.5, 3.5, 2.0, 105.0, 40.0]
      and numbers_in('$2M')[0]['values'] == [2.0, 2e6] and numbers_in('40 thousand')[0]['values'] == [40.0, 40000.0], 'number words, decimals and magnitudes are read')
    claims = {'claims': [{'phrase': 'Three regions are over target', 'source': 'notebook Part 3'}],
              'values': {'report_s': {'value': 18, 'unit': 's', 'source': 'run log', 'status': 'measured', 'zero_point': 'the question is sent', 'runs': 5, 'range': [18, 31], 'shown_run': 'run 3'},
                         'faster_pct': {'value': 69.6, 'unit': '%', 'source': 'run log'}, 'steps': {'value': 23, 'unit': 'steps', 'source': 'the agent trace'}},
              'numbers': [{'text': '1,512 orders', 'file': 'data/orders.csv', 'line': 1, 'contains': '1512'}, {'text': 'answered in 2:51', 'file': 'out/run.log', 'line': 9, 'contains': '171'}],
              'not_claims': ['one second to start']}
    res = check_post_numbers(post, claims)
    t(res['unlisted'] == [] and [r[0] for r in res['rounded']] == ['70'], 'every figure of an honest post is found in claims.json; 70 is accepted as 69.6 rounded (%s)' % res['rounded'])
    t(len(res['fastest']) == 1 and res['fastest'][0][0] == '18', 'a post that quotes the fastest of five runs without saying so is caught')
    t(check_post_numbers('The fastest of five runs took 18 seconds.', claims)['fastest'] == [] and check_post_numbers('Between 18 and 31 seconds.', claims)['fastest'] == []
      and check_post_numbers('A typical run takes 24 seconds.', dict(claims, values=dict(claims['values'], typical={'value': 24, 'unit': 's'})))['fastest'] == [],
      'said in the same sentence, given as a range, or not the fastest run: not flagged')
    bad = check_post_numbers('Four regions were over target, in 12 seconds, at 1,500 orders.', claims)
    t([u[0] for u in bad['unlisted']] == ['Four', '12', '1,500'], 'figures the film does not carry are listed (%s); 1,500 is not accepted for 1,512' % [u[0] for u in bad['unlisted']])
    WS, NS = _reader(), _name_scan()
    t([(n['raw'], n['values']) for n in numbers_in('a forty-second clip, a dozen crews, 3.2M rows, half the time and thousands more')]
      == [(x['raw'], [float(v) for v in x['vals']]) for x in WS.find_numbers('a forty-second clip, a dozen crews, 3.2M rows, half the time and thousands more') if x['vals']]
      and not any(hasattr(sys.modules[__name__], n) for n in ('_UNITS', '_TENS', '_word_numbers')),
      'the numbers are read by tools/wording_sheet.py and by nothing else: "forty-second" is 40 or 42, a dozen is 12, 3.2M is 3.2 or 3200000')
    t(NS is not None and find_term('ADC', 'Open the ADC console', names=False) and find_term('ADC', 'A D C', spaced=True, names=False) and not find_term('ADC', 'broadcast loaded', names=False)
      and not find_term('ADC', 'adc', names=False) and not find_term('ADC', 'A D C', names=False),
      'a short form matches as a whole word, exactly, and letter-spaced only where asked')
    t(find_term('Globex', 'G1obex Industries') and find_term('Globex Harbour', 'GlobexHarbour ltd') and not find_term('Globex', 'a globe in the hall') and not find_term('Soil', 'room 5011')
      and find_term('Soil', 'S0il report'), 'look-alike characters and run-together words still match; a near word and bare digits do not')
    line = 'Welcome to Acme Aid, the myacmeair desk'

    def by_the_row(term, ln, allow):                           # what the row `name scan` finds first on a line
        found = NS.Term(term).find(ln, NS.LEVELS, allow)
        return (ln[found[0][0]:found[0][1]], found[0][2]) if found else None
    t(all(find_term(term, ln, allow=allow) == by_the_row(term, ln, allow)
          for term in ('Acme Air', 'Globex Harbour', 'GH') for ln in (line, 'Harbor of Globex Harbuor', 'Flight GH123') for allow in ((), ('Acme Aid',)))
      and find_term('Acme Air', line) == ('Acme Aid', 'near') and find_term('Acme Air', line, allow=['Acme Aid']) == ('acmeair', 'inside'),
      'a never-on-screen term is matched by the Term of gates/name_scan_gate.py, level for level; name_scan.allow clears a look-alike word')
    t(find_term('Northwind Freight', 'Nortwind Freight Co') and not find_term('Northwind Freight', 'Southwind Flight Co') and find_term('Harbour', 'Harbor') == ('Harbor', 'near')
      and not find_term('Harbour', 'Harbor', allow=['Harbor']) and not find_term('Harbour', 'Harbor', names=False) and find_term('instantly', 'answers instantiy', names=False),
      'a name one character away is a finding, as for the row; a glossary form or a retired word tolerates one wrong character only from eight characters')
    t(spans([12, 13, 14, 62]) == '0:12-0:14, 1:02' and redact('Globex Harbour') == 'G\u2026 (13)' == NS.mask_text('Globex Harbour'),
      'times are printed as stretches; a never-on-screen term is printed in the redaction form of the row `name scan`')
    listed = lambda value: [x['term'] for x in scan_terms(os.path.join(HERE, 'no-such-project'), {}, {'never_on_screen': value}, _StubLeakGate({}), NS)[0]]
    t(listed('Globex Harbour') == ['Globex Harbour'] and listed(['AAX', 'aax', 'Acme Air', 'acme  air', 'X', 7, '']) == ['AAX', 'aax', 'Acme Air']
      and listed(None) == [] and listed({'Globex': 1}) == [],
      'the never-on-screen list is read as the row reads it: one string is one term, a term needs two letters or digits, two spellings matched alike are one term')
    t(sentence_at('It took 18.5 seconds. Then it stopped.', 9) == 'It took 18.5 seconds', 'a decimal point does not end a sentence')
    t([(n['raw'], n['values'][0]) for n in numbers_in('Twice as fast, a tenfold gain for a hundred teams; three-fold in places. The manifold is unfolded.')]
      == [('Twice', 2.0), ('tenfold', 10.0), ('hundred', 100.0), ('three', 3.0)], 'figures with no digit are read too: twice, tenfold, a hundred (and "manifold" is not one)')
    t([n['raw'] for n in numbers_in('Rendered in 3D, delivered in 4K. A 2D card on a 5G link at 1080p, 30 fps.')] == []
      and [n['raw'] for n in numbers_in('It saves $4K a year across 8K orders, in 3 days.')] == ['$4K', '8K', '3'],
      'the names of picture and network formats are not figures of the post; "$4K" and "8K orders" are')
    t(find_term('GH', 'Flight GH123 departs') and find_term('GH', 'GH 123') and not find_term('GH', 'GHX123') and not find_term('Bill', 'part B1112')
      and find_term('Globex', 'Globex2026') and redact('GH') == 'G… (2)' and redact('Acme') == 'A… (4)',
      'a code may be followed by its number; beside a digit only the term\'s own letters count; a short term is printed as its first letter and its length')
    port, greeting, airport = 'アクメ港', 'ようこそアクメ港へ', 'アクメ空港'      # an invented name in a script without spaces
    t(find_term('Globex Häfen', 'Welcome to Globex Hafen') and find_term('Globex Hafen', 'GLOBEX HÄFEN') and find_term(port, greeting) and not find_term(port, airport)
      and [x['term'] for x in unreadable_terms([{'term': 'Globex Häfen'}, {'term': port}, {'term': 'Globex'}])] == [port],
      'diacritics are folded on both sides; a term in another script is found anywhere in a line, and is one the engine may not read')
    hay = _norm(_decoded("caption: 'Rebuilt \\u00b7 for this film' <div>Fictional company &middot; synthetic data</div> <b>%s</b>" % port))
    t(_within('Rebuilt · for this film', hay) and _within('Fictional company · synthetic data', hay) and _within(port, hay) and not _within(airport, hay)
      and not _within('·', hay) and not _within('', hay), 'a tag is found through \\uXXXX escapes and HTML entities, in any script; an empty tag is never found')

    td = tempfile.mkdtemp(prefix='release_check_')
    try:
        LGR = _module('ledger', HERE)

        def touch(root, rel, data):
            p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb' if isinstance(data, bytes) else 'w', **({} if isinstance(data, bytes) else {'encoding': 'utf-8'})) as f:
                f.write(data)
            return p

        def project(name, film_cfg):
            P = os.path.join(td, name); os.makedirs(P)
            cfg = {'name': 'film', 'output': 'out/Acme_Monday_DRAFT_v3.mp4'}; cfg.update(film_cfg)
            touch(P, 'film.json', json.dumps(cfg))
            touch(P, 'out/Acme_Monday_DRAFT_v3.mp4', b'not a real film: the checks read its bytes, the scan is fed frames')
            touch(P, 'out/Acme_Monday_DRAFT_v3.srt', '1\n00:00:00,100 --> 00:00:02,000\nAcme is fictional, and so is its data.\n')
            touch(P, 'vo_script.py', 'VOICES = {"narrator": ("en-US-AcmeNeural", "+3%")}\nSCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", '
                                     '"text": "Acme is fictional, and so is its data."}]}}\nPLACED = {}\n')
            touch(P, 'vo/film_hook.mp3', b'hook take 1'); touch(P, 'vo_film.mp3', b'track 1'); touch(P, 'recording.mp4', b'rec')
            touch(P, 'assets/stock_city.mp4', b'stock')
            touch(P, 'scenes/film.html', '<html><body><div id="tCap">Fictional company \u00b7 synthetic data</div></body></html>')
            touch(P, 'scenes/shots.js', 'window.SHOTS=[];\n')
            touch(P, 'claims.json', json.dumps(claims))
            touch(P, 'STORYBOARD.md', '---\ntitle: Acme Monday\nversion: 3\n---\n\n## Locked\n- beat order\n\n## Beat 01 \u2014 The old way (0.0\u20137.4, ~7.4 s)\n- real: recreated\n- picture: product\n'
                                      '- vo: "Every Monday."\n\n## Beat 02 \u2014 The notebook (7.4\u201320.0, ~12.6 s)\n- real: recorded\n- picture: product\n- clip: nb\n')
            touch(P, 'out/qa_report.json', json.dumps({'film': 'out/Acme_Monday_DRAFT_v3.mp4', 'profile': 'full', 'gates': [{'name': 'duration', 'ok': True, 'detail': ''}], 'failed': []}))
            return P
        frames = lambda: iter((float(k), _frame(Image, k)) for k in range(6))
        stub_be = type('StubEngine', (), {'name': 'stub'})()

        # ---- A. a film that must be stopped: public, nothing recorded, a name on screen, a post that overstates
        A = project('stop', {'destination': 'public', 'labels': {'synthetic_data': 'Fictional company \u00b7 synthetic data', 'rebuilt_interface': 'Rebuilt for this film'},
                             'glossary': 'glossary.json'})
        touch(A, 'qa.json', json.dumps({'never_on_screen': ['Globex Harbour'], 'authored': ['scenes/film.html', 'scenes/shots.js']}))
        touch(A, 'glossary.json', json.dumps({'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'never': ['ADC']}], 'retired': ['instantly']}))
        touch(A, 'post.txt', 'Four regions were over target. The report now takes 18 seconds.')
        LA = LGR.Ledger(A); LA.adopt(verbose=False); LA.record_name('Acme Air')
        seen = {2.0: ['Welcome to G1obex Harbour', 'Orders'], 3.0: ['Welcome to G1obex Harbour'], 4.0: ['ADC workspace', 'Answers instantly']}
        R, doc = run(A, post=os.path.join(A, 'post.txt'), engine=(stub_be, _StubLeakGate(seen)), frames=frames(), now='2026-12-07 10:00')
        topics = lambda part: sorted(i['topic'] for i in R.part(part))
        fx = ' | '.join(i['text'] for i in R.part(FIX))
        t(doc['fix_first'] and all(x in topics(FIX) for x in ('Voice licence', 'Footage', 'People in footage', 'Text on screen', 'Post', 'Rebuilt interface', 'Invented names')),
          'a film that must be stopped: %d things to fix first (%s)' % (len(doc['fix_first']), ', '.join(sorted(set(topics(FIX))))))
        voice_fix = ' '.join(i['text'] for i in R.part(FIX) if i['topic'] == 'Voice licence')
        t('edge en-US-AcmeNeural' in voice_fix and 'these voices may be shown to internal and customer audiences by default; publishing terms not confirmed. This film is public.' in voice_fix
          and 'cleared' not in voice_fix, 'voice: a voice with no recorded confirmation stops a public film, and the sentence says who it may be shown to without calling it cleared')
        t('assets/stock_city.mp4 has nothing on record for: kind, licence, shows' in fx and 'assets/stock_city.mp4: people unreviewed' in fx, 'footage: an unrecorded stock clip and its unreviewed people are both listed')
        t('("G\u2026 (13)") can be read at 0:02-0:03 (2 frames' in fx and 'python tools/name_scrub.py --apply' in ' '.join(str(i['fix']) for i in R.part(FIX))
          and 'Globex' not in open(os.path.join(A, 'out', 'RELEASE_CHECK.md'), encoding='utf-8').read(),
          'text scan: a never-on-screen name is found on two seconds of film, printed redacted, and the fix names the scrub tool')
        t('glossary `never` form "ADC" can be read at 0:04' in fx and 'retired word "instantly" can be read at 0:04' in fx, 'text scan: a glossary never-form and a retired word are found')
        t('The post says "Four"' in fx and 'the fastest' in fx, 'post: a figure the film does not carry, and the fastest of five runs quoted bare')
        t('the scene sources do not contain it' in fx and 'No register check is on file for the invented name "Acme Air"' in fx, 'a label that was asked for and not drawn; an invented name with no register check')
        t(topics(OWNER) == ['Sign-off'] and 'No sign-off is on record' in R.part(OWNER)[0]['text'], 'the missing sign-off goes to the owner (%s)' % topics(OWNER))
        md = open(os.path.join(A, 'out', 'RELEASE_CHECK.md'), encoding='utf-8').read()
        t(all(('## ' + title) in md for _, title in PART_TITLES) and md.index('## No blocker') < md.index('## Fix first') < md.index('## Only the owner can confirm')
          and doc['sha256'] == sha256_file(os.path.join(A, 'out', 'Acme_Monday_DRAFT_v3.mp4')) and doc['sha256'] in md and 'does not say the film is safe' in md and NOT_COVERED in md,
          'RELEASE_CHECK.md: three parts in order, the film\'s sha256, no "safe" verdict, what is not covered')
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            code = main(['--project', A, '--no-scan', '--json'])
        t(code == 1, 'exit 1 while "fix first" is not empty')
        # --project: a path that is not a folder is refused, and the film around it is not the one whose record is written
        held = lambda: [(n, os.stat(os.path.join(A, n)).st_mtime_ns) for n in sorted(os.listdir(A))] + [
            (n, open(os.path.join(A, 'out', n), 'rb').read(), os.stat(os.path.join(A, 'out', n)).st_mtime_ns) for n in sorted(os.listdir(os.path.join(A, 'out')))]
        was = held()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            codes = (main(['--project', os.path.join(A, 'copies', 'acme-generik'), '--no-scan', '--json']), main(['--project', os.path.join(A, 'film.json'), '--no-scan']))
        untouched = held() == was
        with contextlib.redirect_stdout(io.StringIO()):
            inside = main(['--project', os.path.join(A, 'out'), '--no-scan', '--json'])
        t(codes == (2, 2) and err.getvalue().count('is not a folder (--project DIR)') == 2 and untouched and inside == 1,
          'a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its out/ for example, stands for the film')
        Rc, _ = run(A, destination='customer', scan=False, write=False)
        said_ok = [i['text'] for i in Rc.part(OK) if i['topic'] == 'Voice licence']
        t(said_ok == ['2 narration files (edge en-US-AcmeNeural) may be shown to customer audiences by default; publishing terms not confirmed.'],
          'voice: asked as a customer film, a voice nobody confirmed may be shown by default, and the line does not call it cleared (%s)' % said_ok)
        LA.confirm_voice('A. Owner', 'https://speech.example.com/terms', audiences=['internal', 'customer'])      # a person read the terms: they stop short of publishing
        Rl, _ = run(A, scan=False, write=False)
        voice_read = ' '.join(i['text'] for i in Rl.part(FIX) if i['topic'] == 'Voice licence')
        t('these voices are cleared for internal and customer audiences only, confirmed by A. Owner (https://speech.example.com/terms). This film is public.' in voice_read
          and 'by default' not in voice_read and 'not confirmed' not in voice_read,
          'voice: terms that a person read and that stop short of publishing are named as read (cleared for those audiences only), and the public film is still stopped')

        # ---- B. the same film made honest: everything recorded by a person, the post corrected
        B = project('honest', {'destination': 'public', 'labels': {'synthetic_data': 'Fictional company \u00b7 synthetic data', 'rebuilt_interface': False}, 'glossary': 'glossary.json'})
        touch(B, 'qa.json', json.dumps({'never_on_screen': ['Globex Harbour'], 'authored': ['scenes/film.html', 'scenes/shots.js']}))
        touch(B, 'glossary.json', json.dumps({'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'never': ['ADC']}], 'retired': ['instantly']}))
        touch(B, 'post.txt', 'Three regions were over target. The fastest of five runs took 18 seconds. Footage: Acme Stock.')
        touch(B, 'STORYBOARD.md', open(os.path.join(B, 'STORYBOARD.md'), encoding='utf-8').read().replace('- beat order\n', '- beat order\n- signed off by: A. Owner\n- signed off date: 2999-01-01\n'))
        LB = LGR.Ledger(B); LB.adopt(verbose=False)
        LB.confirm_voice('A. Owner', 'https://speech.example.com/terms')
        LB.record_footage('assets/stock_city.mp4', 'stock', {'name': 'Acme Stock Standard Licence', 'commercial_ok': True}, 'https://stock.example.com/clip/4417',
                          {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable', 'checked_by': 'A. Reviewer'},
                          {'credit': 'Footage: Acme Stock', 'no_endorsement': False})
        LB.record_people('assets/stock_city.mp4', 'behind', 'A. Reviewer', [61, 174], 'enlarged 8 % from the right edge')
        LB.record_name('Acme Air', register='national company register and a web search', result='clear', checked_by='A. Owner', date='2026-12-01')
        clean = {2.0: ['Welcome to Acme Console', 'Orders'], 4.0: ['Data Cloud workspace', 'broadcast loaded', 'Answers in 18 seconds']}
        R, doc = run(B, post=os.path.join(B, 'post.txt'), engine=(stub_be, _StubLeakGate(clean)), frames=frames(), now='2026-12-07 10:00')
        t(doc['fix_first'] == [], 'the same film made honest has nothing to fix first (%s)' % [i['topic'] + ': ' + i['text'][:60] for i in doc['fix_first']])
        t(topics(OWNER) == ['Rebuilt interface'] and '01 The old way' in R.part(OWNER)[0]['text'] and '02' not in R.part(OWNER)[0]['text'],
          'the one thing left for the owner is a decision already taken: a rebuilt screen shown with no label (%s)' % topics(OWNER))
        okp = ' | '.join(i['topic'] + ': ' + i['text'] for i in R.part(OK))
        t(all(x in okp for x in ('Voice licence: 2 narration files', 'confirmed by A. Owner', 'shows "a harbour control room at night" and stands for', 'behind, frames 61 to 174',
                                 'Footage credit: The credit "Footage: Acme Stock"', 'Text on screen: Looked for 1 never-on-screen term, 1 glossary `never` form, 1 retired word on 6 frames', 'All 3 numbers in the post',
                                 'Signed off by A. Owner on 2999-01-01', 'Acme Air (national company register', 'QA: 1 gate passes')), 'each check that passed says what it was checked against')
        t('Voice licence: 2 narration files (edge en-US-AcmeNeural) cleared for public; confirmed by A. Owner (https://speech.example.com/terms).' in okp,
          'voice: "cleared" is said where a person confirmed the terms and the record names them')
        t(doc['scan'] == {'frames': 6, 'passes': 3, 'reused': 3}, 'an unchanged frame keeps its text: 6 frames, %d recognition passes' % doc['scan']['passes'])
        R, _ = run(B, post=os.path.join(B, 'post.txt'), engine=(stub_be, _StubLeakGate(clean)), frames=frames(), write=False, budget=1e-9)
        t(any(i['topic'] == 'Text on screen' and 'stopped there' in i['text'] for i in R.part(OWNER)) and not any(i['topic'] == 'Text on screen' for i in R.part(OK)),
          'a scan that runs out of its time budget says how far it got and is not reported as clean')
        # the same honest film, three ways to go stale
        touch(B, 'STORYBOARD.md', open(os.path.join(B, 'STORYBOARD.md'), encoding='utf-8').read().replace('2999-01-01', '2020-01-01'))
        touch(B, 'assets/stock_city.mp4', b'stock, graded again')
        touch(B, 'out/qa_report.json', json.dumps({'film': 'out/Acme_Monday_DRAFT_v3.mp4', 'profile': 'full', 'gates': [], 'failed': ['voice licence', 'edges clean']}))
        R, doc = run(B, post=os.path.join(B, 'post.txt'), scan=False, now='2026-12-07 10:00')
        own = ' | '.join(i['topic'] + ': ' + i['text'] for i in R.part(OWNER)); fx = ' | '.join(i['topic'] + ': ' + i['text'] for i in R.part(FIX))
        t('The sign-off by A. Owner is dated 2020-01-01. Changed after it: the film' in own and 'the narration script' in own, 'a sign-off older than the film and the script goes to the owner')
        t('the clip changed after its review' in fx and 'QA has 2 failing gates: voice licence, edges clean' in fx, 'a clip changed after its review, and failing gates, are things to fix first')
        t('Text on screen: The text scan was switched off' in own and '1 never-on-screen term' in own, 'a scan that did not run is the owner\'s to do, never a silent pass')
        t(run(B, destination='internal', scan=False, write=False)[1]['fix_first'] == [i for i in doc['fix_first'] if i['topic'] in ('QA',)],
          'asked as an internal film, only the failing gates remain to fix: voices and people are judged for the destination')
        # a lock that names the film and the script by sha256 is compared exactly, whatever its date
        sbp, script = os.path.join(B, 'STORYBOARD.md'), os.path.join(B, 'vo_script.py')
        touch(B, 'STORYBOARD.md', open(sbp, encoding='utf-8').read().replace('- signed off date: 2020-01-01\n', '- signed off date: 2020-01-01\n- film: Acme_Monday_DRAFT_v3.mp4 · sha256 %s\n'
              '- script: vo_script.py · sha256 %s\n' % (sha256_file(os.path.join(B, 'out', 'Acme_Monday_DRAFT_v3.mp4'))[:12], sha256_file(script)[:12])))
        R, _ = run(B, scan=False, write=False)
        t(any(i['topic'] == 'Sign-off' and 'names this exact film and this narration script by sha256' in i['text'] for i in R.part(OK)) and 'Sign-off' not in topics(OWNER),
          'a sign-off that names the film and the script by sha256 stands, although its date is old')
        touch(B, 'vo_script.py', open(script, encoding='utf-8').read().replace('so is its data', 'so are its figures'))
        R, _ = run(B, scan=False, write=False)
        t(any(i['topic'] == 'Sign-off' and 'an earlier narration script' in i['text'] and 'another build' not in i['text'] for i in R.part(OWNER)),
          'one changed line of narration and the same sign-off goes back to the owner')
        # a lock signed before the first build names the script and no film: the film is then held to the lock's date
        only_script = re.sub(r'- film: [^\n]*\n', '', re.sub(r'- script: [^\n]*\n', '- script: vo_script.py · sha256 %s\n' % sha256_file(script)[:12], open(sbp, encoding='utf-8').read()))
        touch(B, 'STORYBOARD.md', only_script)
        R, _ = run(B, scan=False, write=False)
        early = [i['text'] for i in R.part(OWNER) if i['topic'] == 'Sign-off']
        touch(B, 'STORYBOARD.md', only_script.replace('2020-01-01', '2999-01-01'))
        R, _ = run(B, scan=False, write=False)
        t(len(early) == 1 and 'does not name the film (' in early[0] and 'changed after it' in early[0] and 'names an earlier' not in early[0]
          and any(i['topic'] == 'Sign-off' and 'names this narration script by sha256, and the film (' in i['text'] and 'is not newer than its date' in i['text'] for i in R.part(OK))
          and 'Sign-off' not in topics(OWNER),
          'a sign-off that names the script and no film: a film built after its date goes to the owner; one that is not newer stands')

        # a never-on-screen term in another script: searched as written, handed to the owner as well, never printed
        S = project('script', {'destination': 'internal'})
        touch(S, 'qa.json', json.dumps({'never_on_screen': ['Globex Harbour', port]}))
        R, doc = run(S, engine=(stub_be, _StubLeakGate({2.0: [greeting]})), frames=frames(), write=False)
        t(any(i['topic'] == 'Text on screen' and 'can be read at 0:02' in i['text'] for i in R.part(FIX))
          and any(i['topic'] == 'Text on screen' and '1 of the 2 terms is written in a script other than Latin' in i['text'] for i in R.part(OWNER))
          and port[:2] not in json.dumps(doc, ensure_ascii=False), 'a term in another script is found where the engine reads it, is the owner\'s to watch for, and is not printed')
        # the brief's own list, read without the leak gate and with it: a comment that wraps over lines is not a term;
        # <!---> is closed at once and opens none, so the name between it and a later closer stays a term
        touch(td, 'terms/BRIEF.md', '---\nname: film\n---\n\n## Never on screen\n<!-- one term per line: names the recording may show.\n     none yet -->\n- Globex Harbour <!-- the partner\n'
                                    '     of record -->\n<!-- a comment on one line -->\n<!--->\n* Acme Air\n-->\n#### not a term\n- X\n\n## Notes\n- a note, not a name\n')
        gate = _module('leak_gate', os.path.join(HERE, '..', 'gates'))
        if gate is None:
            print('  note  gates/leak_gate.py is not beside this tool or did not load: the brief was read without it only')
        alone, beside, bare = [[x['term'] for x in scan_terms(os.path.join(td, 'terms'), {}, {}, lg, ns)[0]] for lg, ns in ((None, NS), (gate, NS), (None, None))]
        t(alone == ['Acme Air', 'Globex Harbour'] == bare and beside == alone,
          'a comment that wraps over two lines under "## Never on screen" is not a term: the brief lists %d terms%s'
          % (len(alone), ', the same without the leak gate and with it' if gate is not None else ', read without the leak gate'))

        # ---- C. a project as 5.2.6 left it: no ledger, no labels, no destination, no post
        C = project('legacy', {})
        touch(C, 'qa.json', json.dumps({'required_phrases': ['fictional']}))
        os.remove(os.path.join(C, 'out', 'qa_report.json')); os.remove(os.path.join(C, 'assets', 'stock_city.mp4'))
        R, doc = run(C, now='2026-12-07 10:00')
        t(doc['fix_first'] == [] and doc['destination'] == 'internal' and topics(OWNER) == ['QA', 'Sign-off'] and any('not configured, skipped' in m for m in doc['method']),
          'a 5.2.6 project: nothing to fix first, the scan is "not configured, skipped", two points for the owner (%s)' % topics(OWNER))
        R, doc = run(C, destination='public', write=False)
        t(sorted(set(i['topic'] for i in doc['fix_first'])) == ['Voice licence'] and 'Invented names' in topics(OWNER) and 'Post' in topics(OWNER) and 'Rebuilt interface' in topics(OWNER),
          'asked "what if this went public": the voices must be recorded, and the owner is asked about names, labels and the post')
        try:
            run(C, film='out/missing.mp4'); t(False, 'a missing film must be refused')
        except RuntimeError as e:
            t('no finished film' in str(e), 'a missing film is refused')
        # an invented name that turns out to be somebody's real one: fix first, unless the film says on screen that its company is fictional
        LC = LGR.Ledger(C); LC.adopt(verbose=False)
        LC.record_name('Acme Air', register='national company register', result='match', checked_by='A. Owner', date='2026-12-01')
        R, doc = run(C, scan=False, write=False)
        t(any(i['topic'] == 'Invented names' and 'matched a real organisation' in i['text'] for i in R.part(FIX)), 'an invented name that matched a real organisation is to fix first')
        touch(C, 'film.json', json.dumps({'name': 'film', 'output': 'out/Acme_Monday_DRAFT_v3.mp4', 'labels': {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False}}))
        R, doc = run(C, scan=False, write=False)
        t(not any(i['topic'] == 'Invented names' for i in R.part(FIX)) and any(i['topic'] == 'Invented names' and 'Confirm that the tag is enough' in i['text'] for i in R.part(OWNER)),
          'the same match under an on-screen "fictional" tag is the owner\'s call')

        # ---- D. the brief's own list of invented names: a listed name the ledger does not know goes to the owner, never to "fix first"
        brief_of = lambda section: ('---\nname: film\nhonesty_line: "Acme is a fictional company."\n---\n\n## Never on screen\n- Globex Harbour\n\n%s## Notes\n- a note, not a name\n' % section)
        section = ('## Invented names\n<!-- one name per line: organisations, codes and products the film makes up.\n     - Acme Comment -->\n- Acme\n* "Acme Air" — the airline of the story\n'
                   '- acme\nnot a bullet\n\n')
        t(invented_names(brief_of(section)) == ['Acme', 'Acme Air'] and invented_names(brief_of('')) is None and invented_names('') is None
          and invented_names(brief_of('## Invented names\n<!-- none -->\n\n')) == [] and invented_names('### Invented names (checked in May)\n- Acme Rail\n## Notes\n- Acme Sea\n') == ['Acme Rail'],
          'the brief\'s "## Invented names" is read one bullet a name: a comment, a note after a long dash and a second spelling add none; no section is None')
        N = project('names', {'destination': 'public', 'labels': {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False}})
        LN = LGR.Ledger(N); LN.adopt(verbose=False)
        LN.record_name('Acme Air', register='national company register', result='clear', checked_by='A. Owner', date='2026-12-01')
        names_of = lambda R, part: [i['text'] for i in R.part(part) if i['topic'] == 'Invented names']
        about = lambda R: ([(i['part'], i['text'], i['fix']) for i in R.items if i['topic'] == 'Invented names'], [m for m in R.method if m.startswith('invented names')])
        R0, _ = run(N, scan=False, write=False)                                         # no brief at all
        touch(N, 'BRIEF.md', brief_of(''))
        R1, doc1 = run(N, scan=False, write=False)                                      # a brief without the section
        t(about(R1) == about(R0) and names_of(R1, OWNER) == [] and len(names_of(R1, OK)) == 1,
          'a brief with no "## Invented names" section: what the report says about invented names is what it says with no brief')
        touch(N, 'BRIEF.md', brief_of(section))
        R, doc = run(N, scan=False, write=False)
        own = names_of(R, OWNER)
        t(len(own) == 1 and own[0].startswith('The invented name "Acme" has not been checked against real companies and products.') and 'ledger.py name "Acme" --register' in own[0]
          and names_of(R, FIX) == [] and doc['fix_first'] == doc1['fix_first'],
          'a name the brief lists and the ledger does not know goes to the owner, with the command that records its check; nothing is added to fix first (%s)' % [x[:44] for x in own])
        t(names_of(R, OK) == ['1 invented name with a clear register check on file: Acme Air (national company register, A. Owner, 2026-12-01).']
          and any('the 2 names BRIEF.md lists under "## Invented names" were looked up in the media ledger (1 on file)' in m for m in R.method),
          'a listed name with a register check is under "No blocker" with who checked it')
        Ri, _ = run(N, destination='internal', scan=False, write=False)
        t(names_of(Ri, OWNER) == own and names_of(Ri, FIX) == [], 'asked as an internal film, the same name is still the owner\'s to confirm')
        LN.record_name('Acme', register='national company register and a web search', result='clear', checked_by='A. Owner', date='2026-12-02')
        R, _ = run(N, scan=False, write=False)
        t(names_of(R, OWNER) == [] and names_of(R, FIX) == [] and len(names_of(R, OK)) == 1 and names_of(R, OK)[0].startswith('2 invented names with a clear register check on file: ')
          and 'Acme (national company register and a web search, A. Owner, 2026-12-02)' in names_of(R, OK)[0], 'once its check is recorded the name leaves the owner\'s list')
        touch(N, 'BRIEF.md', brief_of('## Invented names\n- Acme\n- Acme Air\n- Acme Rail\n- Acme Sea\n\n'))
        LN.record_name('Acme Rail'); LN.record_name('Acme Sea', retire=True)
        R, _ = run(N, scan=False, write=False)
        t(names_of(R, FIX) == ['No register check is on file for the invented name "Acme Rail".'] and len(names_of(R, OWNER)) == 1
          and names_of(R, OWNER)[0].startswith('BRIEF.md lists "Acme Sea" under "## Invented names", and its entry in the media ledger is retired'),
          'a listed name whose ledger entry has no check is reported once, from that entry, as before; a listed name whose entry is retired is the owner\'s to settle')
        Q = project('names_no_ledger', {})
        touch(Q, 'BRIEF.md', brief_of(section)); os.remove(os.path.join(Q, 'assets', 'stock_city.mp4'))
        R, doc = run(Q, scan=False, write=False)
        t([x[:27] for x in names_of(R, OWNER)] == ['The invented name "Acme" ha', 'The invented name "Acme Air'] and names_of(R, FIX) == [] and doc['fix_first'] == [],
          'a project with no media ledger: every listed name goes to the owner, and nothing is to fix first')
        t(_name_key(LGR, 'ACME-air') == _name_key(LGR, 'Acme Air') and _name_key(None, 'acme  air') == _name_key(LGR, 'Acme Air') and _name_key(LGR, port) != _name_key(LGR, airport),
          'two spellings are one name as the ledger keys them; two names in a script without Latin letters stay two')

        # ---- E. sweeping words, a delegated script sign-off, the listening record, a span, a cut-down
        public = {'destination': 'public', 'labels': {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False}}
        script_of = lambda hook: ('VOICES = {"narrator": ("en-US-AcmeNeural", "+3%%")}\nSCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"},\n'
                                  '    {"name": "close", "voice": "narrator", "text": "The answer came back in eighteen seconds."}]}}\nPLACED = {}\n' % hook)
        W = project('wording', public)
        touch(W, 'vo_script.py', script_of('Every plan is approved by the duty manager. Nobody waits for a report.'))
        R, doc = run(W, scan=False, write=False)
        t(any(i['topic'] == 'Wording' and '2 sweeping words stand outside a sourced wording' in i['text'] and '"Every" in hook#1' in i['text'] and '"Nobody" in hook#2' in i['text']
              for i in R.part(OWNER)) and 'Wording' not in topics(FIX), 'sweeping words of a public film go to the owner, each with its line')
        touch(W, 'qa.json', json.dumps({'absolutes': {'sweeping': 'fail'}}))
        R, doc = run(W, scan=False, write=False)
        t(any(i['topic'] == 'Wording' and '"Every" in hook#1' in i['text'] for i in R.part(FIX)) and 'Wording' not in topics(OWNER),
          'with qa.json "absolutes": {"sweeping": "fail"} the same words are things to fix first')
        R, doc = run(W, destination='internal', scan=False, write=False)
        t(not any(i['topic'] in ('Wording', 'Sound') for i in R.items), 'a film that is not public is not read for sweeping words; a project without the sound sheet gets no sound item')
        os.remove(os.path.join(W, 'qa.json'))
        NL = _module('narration_lint', W, os.path.join(HERE, '..'), os.path.join(HERE, '..', '..'))
        if NL is not None and hasattr(NL, 'approve'):
            NL.approve(W, 'the build agent', mode='delegated')
        else:
            touch(W, 'vo/script_approval.json', json.dumps({'fingerprint': 'f', 'by': 'the build agent', 'mode': 'delegated'}))
        R, doc = run(W, scan=False, write=False)
        t(any(i['topic'] == 'Script sign-off' and 'delegated run (the build agent): nobody read it aloud' in i['text'] for i in R.part(OWNER)) and 'Script sign-off' not in topics(OK),
          'a script sign-off recorded by a delegated run goes to the owner: nobody read the script aloud')
        touch(W, 'audio/sound_sheet.py', 'import json, os\n\n\ndef listened(project, film):\n    try:\n        rec = json.load(open(os.path.join(project, "out", "review", '
                                         '"sound_listened.json"), encoding="utf-8"))\n    except (OSError, ValueError):\n        return "none", None\n'
                                         '    return ("confirmed" if rec.get("bytes") == os.path.getsize(film) else "stale"), rec\n')
        R, doc = run(W, scan=False, write=False)
        t(any(i['topic'] == 'Sound' and 'has not been confirmed by listening' in i['text'] for i in R.part(OWNER)) and 'Sound' not in topics(FIX),
          'no listening record for this build: the owner is told, and the film is not held for it')
        touch(W, 'out/review/sound_listened.json', json.dumps({'by': 'A. Owner', 'bytes': os.path.getsize(os.path.join(W, 'out', 'Acme_Monday_DRAFT_v3.mp4'))}))
        R, doc = run(W, scan=False, write=False)
        t(any(i['topic'] == 'Sound' and 'A. Owner confirmed listening' in i['text'] for i in R.part(OK)) and 'Sound' not in topics(OWNER), 'a listening record of this build is reported as checked')
        if _module('span', HERE) is not None:
            touch(W, 'out/Acme_Monday_DRAFT_v3.json', json.dumps({'kind': 'span', 'range': {'from': 2.0, 'to': 6.0}}))
            try:
                run(W, scan=False, write=False); t(False, 'a span must be refused')
            except RuntimeError as e:
                t('is a span' in str(e) and 'the film of one full render' in str(e), 'a span rendered for review is refused: a release check reads the film of one full render')
            os.remove(os.path.join(W, 'out', 'Acme_Monday_DRAFT_v3.json'))
        else:
            print('  note  tools/span.py is not beside this tool: the refusal of a span was not exercised')
        if _module('cutdown', HERE) is not None:
            K = project('cut', public)
            touch(K, 'vo_script.py', script_of('Every plan is approved by the duty manager. Three regions are over target.'))
            touch(K, 'post.txt', 'Three regions were over target. The report takes 18 seconds on the fastest run.')
            touch(K, 'out/Acme_Monday_exec.mp4', b'a cut-down of the film: the checks read its bytes')
            touch(K, 'out/cuts/exec/cut.json', json.dumps({'cut': 'exec', 'film': 'out/Acme_Monday_DRAFT_v3.mp4', 'output': 'out/Acme_Monday_exec.mp4',
                                                           'sentences': [{'phase': 'close', 'n': 1, 'text': 'The answer came back in eighteen seconds.'}]}))
            R, doc = run(K, post=os.path.join(K, 'post.txt'), scan=False, now='2026-12-07 10:00')
            long_sha = doc['sha256']
            t(any(i['topic'] == 'Wording' and '"Every" in hook#1' in i['text'] for i in R.part(OWNER)) and doc['written'] == ['out/RELEASE_CHECK.md', 'out/release_check.json']
              and 'cut' not in doc and not any('the cut-down' in i['text'] for i in R.items), 'the long film: its sweeping word goes to the owner and its record is written to out/')
            R, doc = run(K, film='out/Acme_Monday_exec.mp4', post=os.path.join(K, 'post.txt'), scan=False, now='2026-12-07 10:05')
            kept_rec = _json(os.path.join(K, 'out', 'cuts', 'exec', 'release_check.json'), {})
            t(doc.get('cut') == 'exec' and doc['written'] == ['out/cuts/exec/RELEASE_CHECK.md', 'out/cuts/exec/release_check.json'] and kept_rec.get('sha256') == doc['sha256'] != long_sha
              and _json(os.path.join(K, 'out', 'release_check.json'), {}).get('sha256') == long_sha and os.path.isfile(os.path.join(K, 'out', 'cuts', 'exec', 'RELEASE_CHECK.md'))
              and record_path(K, 'out/Acme_Monday_exec.mp4') == os.path.join(K, 'out', 'cuts', 'exec', 'release_check.json') and record_path(K) == os.path.join(K, 'out', 'release_check.json'),
              'a cut-down: its record is written to out/cuts/<name>/ and the long film\'s record in out/ is left as it was')
            t(any(i['topic'] == 'Wording' and 'the 1 sentence the cut-down "exec" keeps' in i['text'] for i in R.part(OK)) and 'Wording' not in topics(OWNER),
              'a cut-down is read for sweeping words in the sentences it keeps: the "Every" of a sentence it dropped is not listed')
            t([i['text'][:26] for i in R.part(OWNER) if i['topic'] == 'Post'] == ['The post says "Three" (in:']
              and any('the cut-down "exec" does not say it in the 1 sentence it keeps' in i['text'] for i in R.part(OWNER)),
              'a figure of the post that claims.json lists and the cut no longer says goes to the owner; the figure it still says does not')
            t(any(i['topic'] == 'QA' and 'cut-down "exec"' in i['text'] for i in R.items) and not any(i['topic'] == 'QA' and 'The QA report on file is for' in i['text'] for i in R.items),
              'a cut-down is judged by its own checks, run again now, not by the long film\'s QA report')
            touch(K, 'STORYBOARD.md', open(os.path.join(K, 'STORYBOARD.md'), encoding='utf-8').read().replace(
                '- beat order\n', '- beat order\n- signed off by: A. Owner\n- signed off date: 2999-01-01\n- film: Acme_Monday_DRAFT_v3.mp4 · sha256 %s\n' % long_sha[:12]))
            R, _ = run(K, film='out/Acme_Monday_exec.mp4', scan=False, write=False)
            t(any(i['topic'] == 'Sign-off' and 'names the film it was given for' in i['text'] and 'not this cut-down' in i['text'] for i in R.part(OWNER))
              and any(i['topic'] == 'Sign-off' and 'names this exact film' in i['text'] for i in run(K, scan=False, write=False)[0].part(OK)),
              'a sign-off that names the long film by sha256 stands for that film and does not cover a cut-down of it: the owner is asked')
        else:
            print('  note  tools/cutdown.py is not beside this tool: the cut-down cases were not exercised')
        # the film scan: the credit line is not a hit, and a small name on a held screen is read
        from PIL import ImageDraw
        air = [{'term': 'Acme Air', 'kind': 'never', 'secret': True, 'spaced': False}]
        credit = {4.0: ['Made with Acme Air tools']}
        with_credit = scan_film('', air, stub_be, _StubLeakGate(credit), frames=frames(), own_line=lambda sec, ln, size: sec >= 4.0 and ln['text'].startswith('Made with'))
        t(with_credit['hits'] == [] and with_credit['credit'] == 1 and len(scan_film('', air, stub_be, _StubLeakGate(credit), frames=frames())['hits']) == 1,
          'the credit line the build stamps on the end screen is left out of the scan; the same words anywhere else are a hit')

        def held(k):                                            # a held screen; from the second frame a small dark mark, the size of a 13 px name
            im = Image.new('RGB', (1280, 720), (240, 240, 236))
            if k:
                ImageDraw.Draw(im).rectangle([600, 300, 640, 308], fill=(40, 44, 52))
            im.info['t'] = float(k)
            return im
        res = scan_film('', air, stub_be, _StubLeakGate({0.0: ['Orders'], 1.0: ['Orders', 'Acme Air']}), frames=iter((float(k), held(k)) for k in range(3)))
        t(res['passes'] == 2 and res['reused'] == 1 and [h['times'] for h in res['hits']] == [[1.0, 2.0]],
          'a small name that appears on a held screen is read: that frame is not taken for the one before it (%d passes, %d reused)' % (res['passes'], res['reused']))

        # ---- D. the real engine on a real file, when both are on this machine (the stub above proves the logic without them)
        LG = _module('leak_gate', os.path.join(HERE, '..', 'gates'))
        be, why = LG.pick_backend('auto', fastest=True) if LG is not None else (None, 'leak gate not loaded')
        if be is not None and shutil.which('ffmpeg') and shutil.which('ffprobe'):
            fr = os.path.join(td, 'fr'); os.makedirs(fr)
            for k in range(4):
                _frame(Image, k, big=True, words=('Acme Console', 'Welcome to Globex Harbour' if k in (1, 2) else 'Orders this week')).save(os.path.join(fr, 'f_%03d.png' % k))
            film = os.path.join(A, 'out', 'Acme_Monday_DRAFT_v3.mp4')
            enc = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-framerate', '1', '-i', os.path.join(fr, 'f_%03d.png'), '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-r', '10', film],
                                 capture_output=True)
            if enc.returncode == 0:
                res = scan_film(film, [{'term': 'Globex Harbour', 'kind': 'never', 'secret': True, 'spaced': False}], be, LG)
                t(res['frames'] in (4, 5) and len(res['hits']) == 1 and res['hits'][0]['times'] == [1.0, 2.0],
                  'with %s on a real 4 s file: the name is read on seconds 1 and 2 and nowhere else (%s)' % (be.name, [h['times'] for h in res['hits']]))
            else:
                print('  note  ffmpeg could not encode the fixture: the real-engine scan was not run')
        else:
            print('  note  no text engine or no ffmpeg on this machine (%s): the real-engine scan was skipped; the stub scan above ran' % (why or 'ffmpeg missing')[:80])
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('release_check selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


def _frame(Image, k, big=False, words=None):
    """A synthetic film frame. Frames 0-1, 2-3 and 4-5 are identical pairs, so the scan must reuse text three times; `t` rides in im.info."""
    from PIL import ImageDraw, ImageFont
    im = Image.new('RGB', (1280, 720) if big else (320, 180), (240, 240, 236))
    d = ImageDraw.Draw(im)
    if big:
        font = None
        for p in ('C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/segoeui.ttf', '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf', '/System/Library/Fonts/Supplemental/Arial.ttf'):
            if os.path.exists(p):
                font = ImageFont.truetype(p, 54); break
        for i, w in enumerate(words or ()):
            d.text((80, 120 + 180 * i), w, fill=(20, 24, 30), font=font or ImageFont.load_default())
    else:
        d.rectangle([20 + 90 * (k // 2), 40, 80 + 90 * (k // 2), 140], fill=(30, 40, 60))
    im.info['t'] = float(k)
    return im


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
