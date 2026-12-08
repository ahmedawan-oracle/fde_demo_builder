# -*- coding: utf-8 -*-
"""name_scan_gate.py - a name on the never-on-screen list cannot be read in the finished film.  (qa_film.py plug-in, v5.3)

Row `name scan`. A film made for one customer is often shown again without that customer's name: a generic cut. The
name is then on the never-on-screen list, tools/name_scrub.py blurs it in the footage, and this row reads the finished
film to say whether it is gone. It reads pixels, so it also sees a name that a title card, a lower third or a burned-in
caption draws.

WHAT IS READ
  Frames       one frame every `every` seconds (3.5; the first at 1.0 s), and for every footage shot of
               out/timeline.json its first and its last frame, and its first and last settled frame when a seam
               window owns that end. Each frame goes once to the text engine the leak gate uses (the fast one first).
               A frame keeps the text of one already read only when the two are the same picture down to a 480 x 270
               grey copy: no cell 8 levels apart. A coarser test is not enough here. Measured on 12 to 16 px text: a
               frame whose name is blurred and the same frame with the name sharp are 2 to 4 levels apart at 64 x 36
               and 70 to 96 at 480 x 270; two frames of one held screen are 3 apart.
  Captions     the .srt beside the film, cue by cue, and each cue together with the one that follows it within
               1.5 s (a name of two words can end one caption and start the next). Tags are taken out first.
  Terms        qa.json "never_on_screen", BRIEF.md "## Never on screen" and the leak gate's deny terms.
  Not counted  the credit line the build stamps on the end screen (credit.py: its text, its place, its last
               seconds). A listed name that is part of that line, such as the creator's own name, listed because the
               recordings show it, is the plugin's signature and not a leak; the detail says when this was applied.
               A film with "creator_credit": false has no such line, and nothing is left out.

WHEN A TERM COUNTS AS READABLE (the same three levels tools/name_scrub.py blurs)
  word         the term as a whole word: any case, diacritics folded, the look-alike characters a text engine mixes up
               taken as equal (l 1 I |, O 0, S 5, B 8, Z 2), its words run together or split by space . _ - a dash or
               a sign the term itself has ("Acme Air", "acme_air", "ACME-AIR", "AcmeAir", "Acme A1r"). A digit or an
               underscore may touch it, a letter may not. A term of three characters or fewer matches only as written.
               An apostrophe is one sign however it is written (plain, typographic, a turned comma, a prime, an
               accent): a name listed with one form is found where a frame or a caption has another. The sign
               is not one of the term's characters; only a turned comma or a modifier apostrophe, which an engine
               may read as a letter, is counted as one for the `near` level below.
               Write a name with its words apart: "Acme Air" also finds "AcmeAir" and "acme_air", while "AcmeAir"
               finds only the one word. Two spellings that are matched differently are two terms and may both be
               listed ("AAX" and "aax"; "AcmeAir" and "Acme Air").
  inside       five characters or more: the same letters inside a longer word ("myacmeair", "acmeairport").
  near         six characters or more: a whole word one character away from the term, because an engine misreads a
               letter now and then: one character wrong ("Acme Aar"), or one missing or one extra inside the term
               ("Acme Ar", "Acme Aiir"). A word that is the term without its first or its last character is not
               counted ("Acme AI" is not "Acme Air"). Eight characters or more: also one wrong character in eight
               anywhere in the line, as tools/release_check.py counts it.
  A word that only looks like the term ("Acme Aid" beside "Acme Air") is listed in `allow`. `allow` clears `inside` and
  `near` findings whose whole word is on the list; it never clears a `word` finding. Captions are exact text, so only
  `word` and `inside` are looked for there.

The row FAILS on any finding. It passes with a `warn:` when no text engine is installed, when the frame budget left
frames unread (a slow engine: 25 to 40 s a frame is measured for one of the two), and for a term in a script the
engine may not read. A film that is configured and missing FAILS.

WHAT THE ROW DOES NOT SEE. A name that is on screen for less than `every` seconds, between two samples and away from
the ends of a footage shot. A logo, or any name that is a picture and not text. Text the engine cannot read: very
small, very low in contrast, in a script it does not know. A name that is only spoken. A clean row lowers the risk;
it does not replace watching the film.

qa.json (the row runs when "never_on_screen" or "name_scan" is present, or when film.json carries `product_camera`;
`"name_scan": false` switches it off; with neither it passes as 'not configured - skipped' and the film is not opened):
    "never_on_screen": ["Acme Air"],
    "name_scan": {"every": 3.5,                 seconds between frames
                  "allow": ["Acme Aid"],        look-alike words that are fine
                  "shot_edges": true,           also read the first and last frame of every footage shot
                  "captions": true,             also read the .srt
                  "max_ocr_frames": 600,        frames the engine reads in one run (12 when the first one takes over 10 s)
                  "backend": "auto"}            auto | fast | winocr | rapidocr | none

Report: out/qa/name_scan.json {film, sha256, frames, every, engine, terms, sampled, read, unread, shots, hits, allowed,
captions, credit_line, other_script, problem}. It is bound to the film by its sha256, has no date in it, and never
holds a term or the words the engine read: a term is written as its first character and its length ("A… (7)"). What
was found on each frame is kept in out/qa/name_scan_cache.json under the same sha256, engine, term list (as written)
and allow list, so a second run on the same film reads nothing again and a changed list reads everything again.

    python gates/name_scan_gate.py --selftest                        synthetic films in a temporary folder
    python gates/name_scan_gate.py <project> [film.mp4] [--full-text]  run the row (--full-text prints the terms and
                                                                     what was read, on the console only)
    exit 0 pass, 1 findings, 2 usage
"""
import hashlib, json, os, re, sys, time, unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['name scan']
VERSION = 1
DEFAULTS = {'every': 3.5, 'allow': [], 'shot_edges': True, 'captions': True, 'max_ocr_frames': 600, 'slow_ms': 10000, 'slow_frames': 12,
            'backend': 'auto'}
LEVELS = ('word', 'inside', 'near')
ELLIPSIS = chr(0x2026)
SAME = 8                                             # grey levels: two frames are one picture when no cell of their 480 x 270 copies is this far apart
KEEP = 12                                            # pictures a new frame is compared with (the last ones read)
CUE_GAP = 1.5                                        # seconds: two captions closer than this are also read as one text
SKIP = 'not configured - skipped ("never_on_screen" or "name_scan" in qa.json, or film.json product_camera, switches it on)'
HINT = 'blur the name where the footage shows it (python tools/name_scrub.py), reword what the film draws, or list a look-alike in qa.json name_scan.allow'


# ---------------------------------------------------------------- matching a term on a line of text
_LOOK = {'l': 'lL1I|', 'i': 'iIl1|', 'o': 'oO0', 's': 'sS5', 'b': 'bB8', 'z': 'zZ2', '1': '1lI|', '0': '0oO', '5': '5sS', '8': '8B', '2': '2zZ'}
_ANY = r'[^\W_]'                                   # one letter or digit of any script
_SEPS = r'\s._\-' + '%s-%s%s' % (chr(0x2010), chr(0x2015), chr(0x2212))    # space, dot, underscore, hyphen, and the dashes (U+2010 to U+2015, U+2212) a caption or an engine may write for one
_SEP = '[%s]*' % _SEPS                             # what may stand between two words of a term
# the signs that are written for an apostrophe: the two single quotation marks and the reversed one, the turned comma
# and the modifier apostrophe of some names, a prime, an acute and a grave accent. A text engine writes the plain one
# for all of them, a caption or a brief often the typographic one: one sign to the matcher.
_APOS = dict.fromkeys((0x2018, 0x2019, 0x201B, 0x02BB, 0x02BC, 0x2032, 0x00B4, 0x0060), "'")
_APOS_LETTERS = (0x02BB, 0x02BC)                   # the two of them that are letters to Unicode (Term: the reading of one as a letter)
_APOS_SIGNS = dict((c, "'") for c in _APOS if c not in _APOS_LETTERS)


def fold_map(s, apos=_APOS):
    """(text without diacritics, index of each of its characters in `s`). An engine often drops an accent, so a term
    and the line it is looked for in are both folded before they are compared. Every form of the apostrophe becomes
    the plain one first (one character for one, so the places stay right)."""
    out, idx = [], []
    for i, ch in enumerate(str(s).translate(apos)):
        for d in unicodedata.normalize('NFKD', ch):
            if not unicodedata.combining(d):
                out.append(d); idx.append(i)
    return ''.join(out), idx


def fold(s):
    return fold_map(s)[0]


def _cased(c):
    return c.lower() != c.upper()


def _letters(s):
    """the letters and digits of a text, lower case, diacritics folded."""
    return re.sub(r'[\W_]+', '', fold(s)).lower()


def mask_text(s):
    """A term, or what an engine read, as a report may print it: its first character and how many letters and digits
    it has. Enough to know which entry of the list is meant, not enough to read the name."""
    s = ' '.join(str(s).split())
    return (s[:1] + ELLIPSIS + ' (%d)' % len(_letters(s))) if s else ''


class Term(object):
    """One never-on-screen term and the patterns that find it on a line of recognised or written text."""

    def __init__(self, text, apos=_APOS):
        self.text = ' '.join(str(text).split())
        folded = fold_map(self.text, apos)[0]
        self.words = re.findall(r'[^\W_]+', folded)
        self.flat = [c for w in self.words for c in w]
        self.k = len(self.flat)
        self.key = ''.join(self.flat).lower()
        self.short = self.k <= 3
        self.has_letter = any(c.isalpha() for c in self.flat)
        self.masked = mask_text(self.text)
        self.other_script = any(c.isalpha() and not c.isascii() for c in self.flat)
        self._word = self._inside = self._core = None
        self._near = []
        own = sorted(set(c for c in folded if not c.isalnum() and not c.isspace() and c not in '._-'))
        self._sep = ('[%s%s]*' % (_SEPS, re.escape(''.join(own)))) if own else _SEP    # a term's own sign may stand between its words too ("Acme & Sons")
        # a turned comma or a modifier apostrophe is a letter to Unicode, and an engine now and then reads one as a
        # letter ("Acmeis" for a name written with that sign before its s). With the sign counted as a letter of the
        # term, that reading is one wrong character: it is looked for when the term then has six characters or more
        as_letter = Term(self.text, _APOS_SIGNS) if apos is _APOS and any(ord(c) in _APOS_LETTERS for c in self.text) else None
        as_letter = as_letter if as_letter is not None and as_letter.k >= 6 else None
        # what makes two spellings one term: the same words (in the same case when the term is short and is matched
        # as written) and the same signs between them. "AcmeAir" and "Acme Air" are matched differently: two terms.
        self.ident = (tuple(w if self.short else w.lower() for w in self.words), self._sep) + ((True,) if as_letter is not None else ())
        if not self.k:
            return
        self._word = re.compile(self._edge(True) + self._body() + self._edge(False))
        self._core = re.compile(self._body(loose=True))
        if self.k >= 5:
            self._inside = re.compile(self._body())
        lb, la = r'(?<![^\W\d_])', r'(?![^\W\d_])'
        if self.k >= 6:
            # one wrong character anywhere; one missing or one extra inside the term only: the term without its first
            # or last character is too often a word of its own
            alts = [self._body(sub=p) for p in range(self.k)] + [self._body(drop=p) for p in range(1, self.k - 1)] + [self._body(ins=p) for p in range(1, self.k)]
            self._near = [re.compile(lb + a + la) for a in alts]
        if as_letter is not None:
            self._near += [re.compile(lb + as_letter._body(sub=p) + la) for p, c in enumerate(as_letter.flat) if ord(c) in _APOS_LETTERS]

    def _cls(self, c):
        if self.short:
            return re.escape(c)
        cls = (_LOOK.get(c.lower()) if c.isascii() else None) or ((c.lower() + c.upper()) if _cased(c) else c)
        return '[%s]' % re.escape(cls)

    def _body(self, sub=None, drop=None, ins=None, loose=False):
        """the term's characters as a pattern. sub / drop / ins change one position (a wrong, a missing, an extra
        character); `loose` lets a space stand between any two characters (an engine that reads a crop splits words)."""
        parts, p = [], 0
        for w in self.words:
            cs = []
            for c in w:
                if ins == p:
                    cs.append(_ANY)
                if drop != p:
                    cs.append(_ANY if sub == p else self._cls(c))
                p += 1
            if cs:
                parts.append((r'\s?' if loose else '').join(cs))
        return self._sep.join(parts)

    def _edge(self, before):
        c = self.flat[0] if before else self.flat[-1]
        if c.isdigit():                              # a term that starts or ends with a digit: no letter and no digit may touch it
            return r'(?<![^\W_])' if before else r'(?![^\W_])'
        if _cased(c):                                # with a letter: no letter may touch it, a digit may (a code and its number)
            return r'(?<![^\W\d_])' if before else r'(?![^\W\d_])'
        return ''                                    # a script with no upper and lower case: found anywhere

    def _plausible(self, folded, a, b, level):
        frag = folded[a:b]
        if self.has_letter and not re.search(r'[^\W\d_]', frag):
            return False                             # digits that only look like the term's letters
        beside = (a > 0 and folded[a - 1].isdigit()) or (b < len(folded) and folded[b].isdigit())
        if beside and (level == 'near' or _letters(frag) != self.key):
            return False                             # beside a digit only the term's own characters count
        return True

    def find(self, line, levels=LEVELS, allow=(), allowed=None):
        """[(a, b, level)] where the term can be read on `line` (character positions in `line`, no two overlapping,
        the surest level kept). A finding whose whole word is in `allow` is left out (and appended to `allowed`)."""
        if not self.k or not line:
            return []
        folded, idx = fold_map(line)
        ok = set(_letters(w) for w in allow or ())
        found = []
        for level, pats in (('word', [self._word]), ('inside', [self._inside]), ('near', self._near)):
            if level not in levels:
                continue
            for pat in pats:
                for m in (pat.finditer(folded) if pat is not None else ()):
                    a, b = m.start(), m.end()
                    if b > a and self._plausible(folded, a, b, level):
                        found.append((a, b, level))
        if 'near' in levels and self.k >= 8 and not found:
            found += self._fuzzy(folded)
        out, taken = [], []
        for a, b, level in sorted(found, key=lambda f: (LEVELS.index(f[2]), f[0], f[1] - f[0])):
            if any(a < d and c < b for c, d in taken):
                continue
            taken.append((a, b))
            if level != 'word' and ok:
                wa, wb = a, b
                while wa > 0 and re.match(_ANY, folded[wa - 1]):
                    wa -= 1
                while wb < len(folded) and re.match(_ANY, folded[wb]):
                    wb += 1
                if _letters(folded[wa:wb]) in ok or _letters(folded[a:b]) in ok:
                    if allowed is not None:
                        allowed.append((idx[a], idx[b - 1] + 1, level))
                    continue
            out.append((idx[a], idx[b - 1] + 1, level))
        return sorted(out)

    def _fuzzy(self, folded):
        """a term of eight characters or more with one wrong character in eight, anywhere in the line (the rule of
        tools/release_check.py, through the leak gate's approximate search)."""
        try:
            fuzzy = _sibling('leak_gate').fuzzy_find
        except Exception:
            return []
        pos = [i for i, c in enumerate(folded) if re.match(_ANY, c)]
        text = ''.join(folded[i] for i in pos).lower()
        d, j = fuzzy(self.key, text, self.k // 8)
        if d is None:
            return []
        return [(pos[max(0, j - self.k)], pos[j - 1] + 1, 'near')]

    def core(self, text):
        """True when the term's own characters are in `text`, whatever touches them and with spaces tolerated inside:
        the question tools/name_scrub.py asks of a narrow crop it reads again."""
        return bool(self._core is not None and self._core.search(fold(text)))


def find_terms(terms, line, levels=LEVELS, allow=(), allowed=None):
    """[(a, b, level, term)] for every term on one line, no two findings overlapping: where two terms claim the same
    letters the longer term keeps them."""
    out = []
    for t in sorted(terms, key=lambda t: -t.k):
        for a, b, level in t.find(line, levels, allow, allowed):
            if not any(a < d and c < b for c, d, _l, _t in out):
                out.append((a, b, level, t))
    return sorted(out, key=lambda f: f[:2])


def _sibling(name):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import importlib
    return importlib.import_module(name)


def load_terms(project, qa, extra=()):
    """([Term, ...] longest first, problem | None): qa.json "never_on_screen", BRIEF.md "## Never on screen" and the
    leak gate's deny terms (gates/leak_gate.py load_denylist reads the last two), plus `extra`. A term needs two
    letters or digits. Two spellings that are matched alike are one term ("Acme Air", "acme air"); two that are
    matched differently are both kept ("AcmeAir" beside "Acme Air", "AAX" beside "aax")."""
    qa = qa if isinstance(qa, dict) else {}
    raw = qa.get('never_on_screen')
    if isinstance(raw, str):
        raw = [raw]
    if raw not in (None, False) and not (isinstance(raw, (list, tuple)) and all(isinstance(t, str) for t in raw)):
        return [], 'qa.json never_on_screen must be a list of terms, each a string'
    texts = list(raw or [])
    try:
        texts += _sibling('leak_gate').load_denylist(project, qa)
    except Exception:
        pass                                         # no leak gate beside this file: the qa.json list alone
    texts += [str(t) for t in extra or ()]
    terms, seen = [], set()
    for t in texts:
        term = Term(t)
        if term.k >= 2 and term.ident not in seen:
            seen.add(term.ident); terms.append(term)
    return sorted(terms, key=lambda t: (-t.k, t.key, t.text)), None


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def clock(t):
    t = int(float(t))
    return '%d:%02d' % (t // 60, t % 60)


# ---------------------------------------------------------------- which frames, and what is on them
def switch(ctx):
    """('on' | 'off' | 'absent', block): the rule the shot hygiene rows use (gates/edge_gate.py switch)."""
    try:
        return _sibling('edge_gate').switch(ctx, 'name_scan', 'never_on_screen')
    except Exception:                                # no edge gate beside this file: the same rule, read here
        qa, cfg = ctx.get('qa') or {}, ctx.get('cfg') or {}
        if qa.get('name_scan') is False or qa.get('never_on_screen') is False:
            return 'off', {}
        if 'name_scan' in qa or 'never_on_screen' in qa:
            return 'on', dict(qa['name_scan']) if isinstance(qa.get('name_scan'), dict) else {}
        return ('on', {}) if 'product_camera' in cfg else ('absent', {})


def frame_plan(ctx, every, n, fps, shot_edges=True):
    """{frame index: [why, ...]}: the cadence (gates/leak_gate.py film_times: one frame every `every` seconds, the
    first at 1.0 s) and the first and last frame of every footage shot, as cut and as settled (outside the seam
    window that owns that end: gates/shot_edges_gate.py shot_rows)."""
    SE, LG = _sibling('shot_edges_gate'), _sibling('leak_gate')
    plan = {}
    for t in LG.film_times(n / float(fps), every):
        plan.setdefault(max(0, min(n - 1, SE.kf(t, fps))), []).append('every %g s' % every)
    shots = 0
    if shot_edges:
        for r in SE.shot_rows(ctx, SE.windows(ctx), n, fps, SE.film_edge(ctx)):
            shots += 1
            first, last = r['ks'], r['kz'] - 1
            for k, why, cut in ((first, 'first frame', None), (last, 'last frame', None), (r['ka'], 'first settled frame', first), (r['ke'] - 1, 'last settled frame', last)):
                if 0 <= k < n and (cut is None or abs(k - cut) > 1):         # a settled frame is read when a seam window moved it away from the cut
                    plan.setdefault(k, []).append("%s of '%s'" % (why, r['clip']))
    return plan, shots


def _lines(raw):
    """[{text, box}] the engine's lines as it gives them (a line it is unsure of, or one with fewer than two letters
    or digits, is left out). They are not split at wide gaps: a name whose two words stand apart is still one name."""
    out = []
    for ln in raw or []:
        if not isinstance(ln, dict) or not isinstance(ln.get('text'), str) or not ln.get('box') or float(ln.get('conf', 1.0)) < 0.5:
            continue
        text = ' '.join(ln['text'].split())
        if sum(1 for ch in text if ch.isalnum()) >= 2:
            out.append({'text': text, 'box': [int(round(v)) for v in ln['box'][:4]]})
    return out


class Frames(object):
    """The text of film frames: one engine pass per distinct picture, within a frame budget. Two frames are the same
    picture when no cell of their 480 x 270 grey copies is SAME levels apart; a new frame is compared with the last
    KEEP pictures read. gates/shot_edges_gate.py has a reader of the same shape that compares 64 x 36 copies. That
    is enough to find a loading line and too coarse here: it takes a frame whose name is blurred and the same frame
    with the name sharp for one picture, which is the very case this row is for (a blur that ends a frame early)."""

    def __init__(self, film, fps, backend, reader, cfg):
        self.SE = _sibling('shot_edges_gate')
        self.film, self.fps, self.be, self.reader = film, fps, backend, reader or self.SE.EG.read_box
        self.budget, self.slow_ms, self.slow_frames = int(cfg['max_ocr_frames']), float(cfg['slow_ms']), int(cfg['slow_frames'])
        self.cache, self.sigs, self.read, self.unread, self.slow, self.size = {}, [], 0, 0, None, None

    def segs(self, k):
        """text lines of frame k; None when the frame could not be read (budget spent, frame not decoded)."""
        if k in self.cache:
            return self.cache[k]
        im = self.SE.grab(self.film, k, self.fps)
        if im is None:
            self.cache[k] = None
            return None
        self.size = im.size
        sig = self.sig(im)
        for s, v in self.sigs:                                           # the same picture again: reuse its text
            if self.same(s, sig):
                self.cache[k] = v
                return v
        if self.read >= self.budget:
            self.unread += 1
            self.cache[k] = None
            return None
        t = time.perf_counter()
        v = _lines(self.reader(self.be, im))
        ms = (time.perf_counter() - t) * 1000.0
        self.read += 1
        if self.read == 1 and ms > self.slow_ms:                         # a slow engine: keep the run finite and say so
            self.slow, self.budget = ms, min(self.budget, self.slow_frames)
        self.sigs = (self.sigs + [(sig, v)])[-KEEP:]
        self.cache[k] = v
        return v

    @staticmethod
    def sig(im):
        """the grey 480 x 270 copy two frames are compared by."""
        import numpy as np
        from PIL import Image
        return np.asarray(im.convert('L').resize((480, 270), Image.BOX), dtype=np.int16)

    @staticmethod
    def same(a, b):
        return int(abs(a - b).max()) < SAME


# ---------------------------------------------------------------- the credit line the build stamps on the end screen
def credit_line(ctx, dur):
    """gates/leak_gate.py credit_line(): {'t0', 'letters', 'box'} of the line the build stamps on the end screen
    (credit.py: one line, centred in the footer, for the last seconds of the film), or None when the film carries
    none (film.json "creator_credit": false) or credit.py is not found. The line is drawn by the plugin and names
    its creator: a listed name that is part of it is not a leak of the footage. One implementation serves this row,
    the leak gate's film cadence and any other reader of the finished film."""
    try:
        return _sibling('leak_gate').credit_line(ctx, dur)
    except Exception:                                 # no leak gate beside this file: no line is left out
        return None


def on_credit(seg, cred, size):
    """gates/leak_gate.py on_credit(): is this recognised line the credit line, by its place on a frame of `size`
    and by its letters?"""
    try:
        return bool(_sibling('leak_gate').on_credit(seg, cred, size))
    except Exception:
        return False


def frame_hits(segs, terms, allow, keep_text=False):
    """(hits, allowed) on the recognised lines of one frame. A hit holds no term and no recognised text: the term as
    mask_text() writes it, the level, the box of the line it is on."""
    hits, ok = [], []
    for s in segs or []:
        text = s.get('text') if isinstance(s, dict) else None
        if not isinstance(text, str):
            continue
        allowed = []
        for a, b, level, term in find_terms(terms, text, LEVELS, allow, allowed):
            h = {'term': term.masked, 'level': level, 'seen': mask_text(text[a:b]), 'box': [int(v) for v in (s.get('box') or [0, 0, 0, 0])[:4]]}
            if keep_text:
                h['_text'], h['_term'] = text[a:b], term.text
            hits.append(h)
        ok += [{'level': level, 'seen': mask_text(text[a:b])} for a, b, level in allowed]
    return hits, ok


_STAMP = r'(\d\d):(\d\d):(\d\d)[,.](\d\d\d)'


def _cues(body):
    """[(number, start, end, text)] of the cues of an .srt, in file order. The text is one line: line breaks become
    spaces, formatting tags (<i>, {\\an8}) are taken out."""
    secs = lambda g: int(g[0]) * 3600 + int(g[1]) * 60 + int(g[2]) + int(g[3]) / 1000.0
    out = []
    for block in re.split(r'\n\s*\n', body.replace('\r\n', '\n').replace('\r', '\n').replace(chr(0xfeff), '')):
        m = re.search(_STAMP + r'\s*-->\s*' + _STAMP, block)
        if not m:
            continue
        num = re.match(r'\s*(\d+)\s*\n', block)
        text = ' '.join(block[m.end():].split('\n', 1)[1:]) if '\n' in block[m.end():] else ''
        text = re.sub(r'</?[A-Za-z][^<>]{0,40}>|\{\\[^{}]{0,40}\}', '', text)
        out.append((int(num.group(1)) if num else len(out) + 1, secs(m.groups()[:4]), secs(m.groups()[4:]), ' '.join(text.split())))
    return out


def caption_hits(path, terms, allow):
    """[{cue, t, term, level[, into]}] for the cues of an .srt that show a term (`word` and `inside`: captions are
    exact text). A term that ends one cue and starts the next, less than CUE_GAP seconds later, is found too and
    carries `into`, the number of the second cue."""
    try:
        body = open(path, encoding='utf-8', errors='replace').read()
    except OSError:
        return None
    cues, out = _cues(body), []
    for i, (num, t0, t1, text) in enumerate(cues):
        for a, b, level, term in find_terms(terms, text, ('word', 'inside'), allow):
            out.append({'cue': num, 't': t0, 'term': term.masked, 'level': level})
        if i + 1 < len(cues) and text and cues[i + 1][3] and cues[i + 1][1] - t1 < CUE_GAP:
            for a, b, level, term in find_terms(terms, text + ' ' + cues[i + 1][3], ('word', 'inside'), allow):
                if a < len(text) < b:                # it runs over the join: neither cue shows it alone
                    out.append({'cue': num, 't': t0, 'term': term.masked, 'level': level, 'into': cues[i + 1][0]})
    return out


def _load_cache(path, sha, engine, key):
    try:
        c = json.load(open(path, encoding='utf-8'))
    except (OSError, ValueError):
        c = None
    if isinstance(c, dict) and c.get('version') == VERSION and c.get('sha256') == sha and c.get('engine') == engine and c.get('key') == key \
            and isinstance(c.get('frames'), dict):
        return c
    return {'version': VERSION, 'sha256': sha, 'engine': engine, 'key': key, 'frames': {}}


def _write(path, doc):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(doc, f, indent=1, sort_keys=True, ensure_ascii=False)
            f.write('\n')
    except (OSError, TypeError, ValueError):
        pass


def scan(ctx, terms, cfg, backend, reader=None, full_text=False):
    """Read the finished film and its captions. -> the report dict (see the module docstring), plus `problem` when the
    film could not be read at all."""
    LG = _sibling('leak_gate')
    project, film, fps = ctx.get('project') or '.', ctx['film'], int(ctx.get('fps') or 30)
    dur = float(ctx.get('dur') or 0) or LG._film_dur(film)
    n = int(round(dur * fps))
    sha = sha256_file(film)
    try:
        rel = os.path.relpath(film, project).replace('\\', '/')
    except ValueError:                                # a film on another drive than the project
        rel = film.replace('\\', '/')
    engine = ('%s %s' % (getattr(backend, 'name', 'engine'), getattr(backend, 'version', ''))).strip() if backend is not None else None
    allow = [str(a) for a in cfg.get('allow') or []]
    R = {'version': VERSION, 'film': rel, 'sha256': sha, 'frames': n, 'every': float(cfg['every']), 'engine': engine, 'terms': [t.masked for t in terms],
         'sampled': 0, 'read': 0, 'unread': 0, 'shots': 0, 'hits': [], 'allowed': [], 'captions': None, 'credit_line': 0,
         'other_script': sum(1 for t in terms if t.other_script),
         'problem': None, '_slow_ms': None, '_engine_reads': 0, '_over_budget': 0}     # keys that start with _ belong to this run and are not written
    if cfg.get('captions'):
        srt = ctx.get('srt') or (os.path.splitext(film)[0] + '.srt')
        R['captions'] = caption_hits(srt, terms, allow) if srt and os.path.exists(srt) else None
    if n < 1:
        R['problem'] = 'the film could not be measured (no duration)'
        return R
    plan, R['shots'] = frame_plan(ctx, float(cfg['every']), n, fps, bool(cfg.get('shot_edges')))
    R['sampled'] = len(plan)
    if backend is None:
        R['unread'] = len(plan)
        return R
    cred = credit_line(ctx, dur)
    # what a frame's findings depend on, beside the film and the engine: the terms as they are written (two spellings
    # of the same letters are matched differently), the allow list, and whether a credit line is left out
    key = hashlib.sha256(json.dumps([VERSION, sorted(t.text for t in terms), sorted(allow), cred and [cred['letters'], round(cred['t0'], 2)]]).encode('utf-8')).hexdigest()[:16]
    cpath = os.path.join(project, 'out', 'qa', 'name_scan_cache.json')
    cache = {'frames': {}} if full_text else _load_cache(cpath, sha, engine, key)
    rd = Frames(film, fps, backend, reader, {'max_ocr_frames': int(cfg['max_ocr_frames']), 'slow_ms': float(cfg['slow_ms']), 'slow_frames': int(cfg['slow_frames'])})
    for k in sorted(plan):
        got = cache['frames'].get(str(k))
        if got is None:
            segs = rd.segs(k)
            if segs is None:                          # the frame budget is spent, or the frame did not decode
                R['unread'] += 1
                continue
            own = [s for s in segs if on_credit(s, cred, rd.size)] if cred and k / float(fps) >= cred['t0'] else []
            hits, ok = frame_hits([s for s in segs if s not in own], terms, allow, full_text)
            got = cache['frames'][str(k)] = {'hits': hits, 'allowed': ok, 'credit': len(frame_hits(own, terms, allow)[0])}
        R['read'] += 1
        R['credit_line'] += int(got.get('credit') or 0)
        for h in got['hits']:
            R['hits'].append(dict(h, frame=k, t=round(k / float(fps), 2), why=plan[k]))
        for a in got['allowed']:
            R['allowed'].append(dict(a, frame=k, t=round(k / float(fps), 2)))
    R['_engine_reads'], R['_slow_ms'], R['_over_budget'] = rd.read, (round(rd.slow) if rd.slow else None), rd.unread
    if not R['read'] and not rd.unread:
        R['problem'] = 'no frame of the film could be decoded (%d tried)' % len(plan)
    if not full_text:
        _write(cpath, cache)
    return R


def _config(block):
    """(cfg, problem | None) from the qa.json block."""
    cfg = dict(DEFAULTS)
    cfg.update(block if isinstance(block, dict) else {})
    num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    if not (num(cfg['every']) and cfg['every'] > 0):
        return cfg, 'qa.json name_scan.every must be a number of seconds above 0'
    if not (num(cfg['max_ocr_frames']) and cfg['max_ocr_frames'] >= 1):
        return cfg, 'qa.json name_scan.max_ocr_frames must be a number of 1 or more'
    if isinstance(cfg['allow'], str):
        cfg['allow'] = [cfg['allow']]
    if not (isinstance(cfg['allow'], (list, tuple)) and all(isinstance(a, str) for a in cfg['allow'])):
        return cfg, 'qa.json name_scan.allow must be a list of words'
    return cfg, None


def _times(hits, limit=4):
    """'0:12 (first frame of 'nb'), 0:14, 1:02 (+3 more)' for the hits of one term."""
    seen, out = set(), []
    for h in sorted(hits, key=lambda h: h['frame']):
        if h['frame'] in seen:
            continue
        seen.add(h['frame'])
        edge = next((w for w in h.get('why') or [] if ' of ' in w), None)
        out.append(clock(h['t']) + (' (%s)' % edge if edge else ''))
    return ', '.join(out[:limit]) + (' (+%d more)' % (len(out) - limit) if len(out) > limit else '')


def row(ctx, backend='auto', reader=None, full_text=False):
    """(ok, detail, report | None) for `name scan`."""
    state, block = switch(ctx)
    if state == 'absent':
        return True, SKIP, None
    if state == 'off':
        return True, 'switched off in qa.json', None
    cfg, bad = _config(block)
    if bad:
        return False, bad, None
    project = ctx.get('project') or '.'
    terms, bad = load_terms(project, ctx.get('qa'))
    if bad:
        return False, bad, None
    if not terms:
        return True, 'no never-on-screen term is listed (qa.json never_on_screen, BRIEF.md "## Never on screen") - nothing to look for', None
    film = ctx.get('film')
    if not film or not os.path.exists(film):
        return False, 'configured but the film is missing: %s' % film, None
    be, note = backend, ''
    if isinstance(backend, str):
        pref = cfg.get('backend') if backend == 'auto' else backend
        try:
            be, note = (None, 'text engine switched off') if pref in ('none', False) else _sibling('leak_gate').pick_backend(pref or 'auto', fastest=True)
        except Exception as e:                        # a missing package, a DLL that does not load
            be, note = None, 'text engine not loaded (%s)' % type(e).__name__
    R = scan(ctx, terms, cfg, be, reader, full_text)
    shown = {k: v for k, v in R.items() if k != 'hits' and not k.startswith('_')}
    shown['hits'] = [{k: v for k, v in h.items() if not k.startswith('_')} for h in R['hits']]
    _write(os.path.join(project, 'out', 'qa', 'name_scan.json'), shown)
    if R['problem']:
        return False, 'configured but an input is missing: %s' % R['problem'], R
    fails = []
    by = {}
    for h in R['hits']:
        by.setdefault((h['term'], h['level']), []).append(h)
    for (term, level), hs in sorted(by.items(), key=lambda kv: kv[1][0]['frame']):
        fails.append('"%s" can be read at %s%s' % (term, _times(hs), '' if level == 'word' else ' (%s)' % ('inside a longer word' if level == 'inside' else 'one character off')))
    for c in R['captions'] or []:
        where = 'runs from caption %d into caption %d' % (c['cue'], c['into']) if c.get('into') is not None else 'is in caption %d' % c['cue']
        fails.append('"%s" %s (%s)' % (c['term'], where, clock(c['t'])))
    warns = []
    if be is None:
        warns.append('no text engine (%s): the frames of the film were not read' % (note or 'none installed')[:90])
    elif R['unread']:
        if R['_over_budget']:
            warns.append('%d of %d frames not read (frame budget %d%s); run again to read the rest, or use the fast engine' % (
                R['_over_budget'], R['sampled'], int(cfg['max_ocr_frames']) if not R['_slow_ms'] else int(cfg['slow_frames']),
                ', the engine took %.0f s on the first frame' % (R['_slow_ms'] / 1000.0) if R['_slow_ms'] else ''))
        if R['unread'] > R['_over_budget']:
            warns.append('%d of %d frames could not be decoded' % (R['unread'] - R['_over_budget'], R['sampled']))
    if R['other_script']:
        warns.append('%d term%s in a script the text engine may not read: watch the film for %s' % (
            R['other_script'], ' is' if R['other_script'] == 1 else 's are', 'it' if R['other_script'] == 1 else 'them'))
    tail = ('; %d look-alike%s allowed' % (len(R['allowed']), '' if len(R['allowed']) == 1 else 's') if R['allowed'] else '') + \
        ('; the credit line of the end screen holds a listed term and is not counted' if R['credit_line'] else '') + \
        ('  warn: ' + ' | '.join(warns)[:300] if warns else '')
    if fails:
        more = ' (+%d more in out/qa/name_scan.json)' % (len(fails) - 4) if len(fails) > 4 else ''
        return False, ('; '.join(fails[:4]) + more)[:420] + ' -> ' + HINT + tail[:200], R
    caps = '' if R['captions'] is None else ' and the captions'
    return True, '%d frames of the finished film (one every %g s%s)%s: none of %d never-on-screen term%s readable (%s); sha256 %s%s' % (
        R['read'], R['every'], ', the first and last frame of %d footage shot%s' % (R['shots'], '' if R['shots'] == 1 else 's') if cfg.get('shot_edges') else '',
        caps, len(terms), '' if len(terms) == 1 else 's', R['engine'] or 'no text engine', R['sha256'][:12], tail), R


def run(ctx, backend='auto', reader=None):
    try:
        ok, detail, _ = row(ctx, backend, reader)
    except Exception as e:                            # a broken row is a failed row
        ok, detail = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160])
    return [('name scan', bool(ok), detail)]


# ---------------------------------------------------------------- a test double that reads pixels
# The selftests of this gate and of tools/name_scrub.py need a text engine that behaves the same on every machine. This
# one reads a 5 x 7 pixel font that the selftests draw themselves: it finds the lines by their ink, cuts each line into
# glyphs at the empty columns and compares every glyph with the font. A crop that cuts a glyph, or a blur, gives '?'.
_FONT = {
    'A': '.###. #...# #...# ##### #...# #...# #...#', 'B': '####. #...# #...# ####. #...# #...# ####.', 'C': '.###. #...# #.... #.... #.... #...# .###.',
    'D': '####. #...# #...# #...# #...# #...# ####.', 'E': '##### #.... #.... ####. #.... #.... #####', 'F': '##### #.... #.... ####. #.... #.... #....',
    'G': '.###. #...# #.... #.### #...# #...# .###.', 'H': '#...# #...# #...# ##### #...# #...# #...#', 'I': '### .#. .#. .#. .#. .#. ###',
    'J': '..### ...#. ...#. ...#. ...#. #..#. .##..', 'K': '#...# #..#. #.#.. ##... #.#.. #..#. #...#', 'L': '#.... #.... #.... #.... #.... #.... #####',
    'M': '#...# ##.## #.#.# #...# #...# #...# #...#', 'N': '#...# ##..# #.#.# #..## #...# #...# #...#', 'O': '.###. #...# #...# #...# #...# #...# .###.',
    'P': '####. #...# #...# ####. #.... #.... #....', 'Q': '.###. #...# #...# #...# #.#.# #..#. .##.#', 'R': '####. #...# #...# ####. #.#.. #..#. #...#',
    'S': '.#### #.... #.... .###. ....# ....# ####.', 'T': '##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..', 'U': '#...# #...# #...# #...# #...# #...# .###.',
    'V': '#...# #...# #...# #...# #...# .#.#. ..#..', 'W': '#...# #...# #...# #.#.# #.#.# ##.## #...#', 'X': '#...# #...# .#.#. ..#.. .#.#. #...# #...#',
    'Y': '#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..', 'Z': '##### ....# ...#. ..#.. .#... #.... #####',
    '0': '.###. #...# #..## #.#.# ##..# #...# .###.', '1': '.#. ##. .#. .#. .#. .#. ###', '2': '.###. #...# ....# ...#. ..#.. .#... #####',
    '3': '####. ....# ....# .###. ....# ....# ####.', '4': '...#. ..##. .#.#. #..#. ##### ...#. ...#.', '5': '##### #.... ####. ....# ....# #...# .###.',
    '6': '.###. #.... #.... ####. #...# #...# .###.', '7': '##### ....# ...#. ..#.. ..#.. ..#.. ..#..', '8': '.###. #...# #...# .###. #...# #...# .###.',
    '9': '.###. #...# #...# .#### ....# ....# .###.', '_': '..... ..... ..... ..... ..... ..... #####', '-': '..... ..... ..... ##### ..... ..... .....',
    '.': '.. .. .. .. .. ## ##', ':': '.. ## ## .. .. ## ##', '/': '....# ....# ...#. ..#.. .#... #.... #....',
}
_GLYPHS = {ch: [[c == '#' for c in row] for row in rows.split()] for ch, rows in _FONT.items()}
_SPACE = 4                                           # cells a space advances; glyphs stand one cell apart


def _advance(text, s):
    return sum((_SPACE if ch == ' ' else len(_GLYPHS[ch.upper()][0]) + 1) * s for ch in text)


def fix_width(text, s=2):
    """pixels a line of the test font takes at scale `s`."""
    return _advance(text, s) - (s if text and text[-1] != ' ' else 0)


def fix_span(x, text, a, b, s=2):
    """(x0, x1): the columns the ink of characters [a, b) takes when `text` is drawn in the test font at x."""
    return x + _advance(text[:a], s), x + _advance(text[:b - 1], s) + len(_GLYPHS[text[b - 1].upper()][0]) * s


def fix_draw(a, x, y, text, s=2, ink=30):
    """draw `text` in the test font into a 2-D uint8 array, its top left corner at (x, y). Returns the box
    [x, y, w, h] of the ink. Letters are drawn as capitals; the reader gives lower case back."""
    x0 = x
    for ch in text:
        if ch == ' ':
            x += _SPACE * s
            continue
        g = _GLYPHS[ch.upper()]
        for r, line in enumerate(g):
            for c, on in enumerate(line):
                if on:
                    a[y + r * s:y + (r + 1) * s, x + c * s:x + (c + 1) * s] = ink
        x += (len(g[0]) + 1) * s
    return [x0, y, x - s - x0, 7 * s]


def _runs(mask):
    """[(a, b)] index runs where a 1-D boolean array is True, b exclusive."""
    import numpy as np
    m = np.concatenate(([0], np.asarray(mask, dtype=np.int8), [0]))
    edges = np.flatnonzero(np.diff(m))
    return [(int(a), int(b)) for a, b in zip(edges[0::2], edges[1::2])]


_BY_WIDTH = {}


def _glyph_table(w):
    """(characters, their bitmaps as one (n, 7, w) array, {bitmap bytes: character}) for the glyphs of the test font
    that are `w` cells wide."""
    import numpy as np
    if w not in _BY_WIDTH:
        chars = [k for k, g in _GLYPHS.items() if len(g[0]) == w]
        table = np.array([_GLYPHS[k] for k in chars], dtype=bool).reshape(len(chars), 7, w)
        _BY_WIDTH[w] = (chars, table, {table[i].tobytes(): chars[i] for i in range(len(chars))})
    return _BY_WIDTH[w]


class FixReader(object):
    """The test double. recognize(image) -> lines as the leak gate's backends give them (with word boxes when `words`
    is true, as the fast engine does; without, as the other one); read_line(crop) -> the text of one line. `flaky`
    makes the first reading of a crop whose width is a multiple of it come back empty, the way a real engine now and
    then misreads one crop and reads the next. `reads` counts whole pictures, `line_reads` crops."""
    version, upscale = '1', 1

    def __init__(self, scale=2, words=True, flaky=0, name='fixreader'):
        self.s, self.words, self.flaky, self.name, self.reads, self.line_reads = int(scale), bool(words), int(flaky), name, 0, 0

    def _grey(self, im):
        import numpy as np
        return np.asarray(im.convert('L'), dtype=np.int16)

    def _line(self, ink, x0, y0):
        """one band of ink (rows of one text line) -> (text, box, words); None when it holds no glyph."""
        import numpy as np
        s = self.s
        segs = _runs(ink.any(axis=0))
        if not segs:
            return None
        chars = []
        for a, b in segs:
            w = int(round((b - a) / float(s)))
            ch = '?'
            if 1 <= w <= 5 and abs((b - a) - w * s) <= max(1, s // 2):
                cell = ink[:7 * s, a:a + w * s]
                names, table, exact = _glyph_table(w)
                if cell.shape == (7 * s, w * s) and names:
                    bits = np.ascontiguousarray(cell[s // 2::s, s // 2::s])   # the middle pixel of every cell
                    ch = exact.get(bits.tobytes())
                    if ch is None:                                       # not a glyph as drawn: one cell off is still that glyph
                        if s > 1:
                            bits = cell.reshape(7, s, w, s).mean(axis=(1, 3)) > 0.5
                        off = (table != bits).sum(axis=(1, 2))
                        k = int(off.argmin())
                        ch = names[k] if off[k] <= 1 else '?'
                    ch = ch.lower()
            chars.append((a, b, ch))
        words, cur = [], [chars[0]]
        for c in chars[1:]:
            if c[0] - cur[-1][1] >= 3 * s:
                words.append(cur); cur = [c]
            else:
                cur.append(c)
        words.append(cur)
        ws = [{'text': ''.join(c[2] for c in w), 'box': [x0 + w[0][0], y0, w[-1][1] - w[0][0], ink.shape[0]]} for w in words]
        return ' '.join(w['text'] for w in ws), [x0 + chars[0][0], y0, chars[-1][1] - chars[0][0], ink.shape[0]], ws

    def recognize(self, im):
        import numpy as np
        self.reads += 1
        g, s = self._grey(im), self.s
        ink = np.abs(g - np.median(g, axis=1, keepdims=True)) > 70          # ink against the ground of its own row
        out = []
        for r0, r1 in _runs(ink.any(axis=1)):
            if not 7 * s - 1 <= r1 - r0 <= 7 * s + 16:
                continue                                                     # not a line of the test font: a rule, a pointer
            # a blur on the line makes its rows a little taller than the glyphs: the line is where most glyphs start
            tops = [int(np.argmax(ink[r0:r1, a:b].any(axis=1))) for a, b in _runs(ink[r0:r1].any(axis=0))
                    if 7 * s - 1 <= int(ink[r0:r1, a:b].any(axis=1).sum()) <= 7 * s + 1]
            if not tops:
                continue
            y0 = r0 + max(set(tops), key=tops.count)
            y1 = min(r1, y0 + 7 * s)
            band = ink[y0:y1]
            cols = _runs(band.any(axis=0))
            groups, cur = [], [cols[0]]
            for c in cols[1:]:                                               # words more than 14 cells apart are two lines, as two table columns are
                if c[0] - cur[-1][1] > 14 * s:
                    groups.append(cur); cur = [c]
                else:
                    cur.append(c)
            groups.append(cur)
            for grp in groups:
                a, b = grp[0][0], grp[-1][1]
                got = self._line(band[:, a:b], a, y0)
                if got and re.search(r'[^\W_?]', got[0]):
                    out.append({'text': got[0], 'box': got[1], 'conf': 1.0, 'words': got[2] if self.words else None})
        return out

    def read_line(self, im, variant=0):
        self.line_reads += 1
        if self.flaky and not variant and im.width % self.flaky == 0:
            return ''
        g = self._grey(im)
        if g.size == 0 or int(g.max()) - int(g.min()) < 60:
            return ''
        dark = g < (int(g.max()) + int(g.min())) / 2.0
        ink = dark if dark.mean() < 0.5 else ~dark                           # the ink is the smaller part of a line
        rows = _runs(ink.any(axis=1))
        if not rows:
            return ''
        y0 = rows[0][0]
        got = self._line(ink[y0:y0 + 7 * self.s], 0, y0) if rows[-1][1] - y0 >= 7 * self.s - 1 else None
        return got[0] if got else ''


# ---------------------------------------------------------------- selftest
def _frame(lines, size=(640, 360), s=3, band=True):
    """a product page in the test font: a dark header band with the product's name, lines of dark text on a light page.
    lines = [(x, y, text)]."""
    import numpy as np
    W, H = size
    a = np.full((H, W), 236, np.uint8)
    if band:
        a[0:40, :] = 44
        fix_draw(a, 16, 9, 'ACME CONSOLE', s, 232)
    for x, y, text in lines:
        fix_draw(a, x, y, text, s, 30)
    return a


def _encode(path, frames, size=(640, 360), fps=15):
    import subprocess
    p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'gray', '-s', '%dx%d' % size, '-r', str(fps), '-i', '-',
                          '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12', '-pix_fmt', 'yuv420p', '-g', '30', path], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(f.tobytes())
    p.stdin.close()
    return p.wait() == 0


def _film(path, events, total=12.0, fps=15):
    """a 12 s film: a card, footage shot 'orders' (2-6 s), footage shot 'answer' (6-10 s), a card.
    events = [(t0, t1, text)]: a line that is on screen from t0 to t1."""
    import numpy as np
    card = np.full((360, 640), 52, np.uint8)
    fix_draw(card, 150, 160, 'ACME CONSOLE', 3, 228)
    made, out = {}, []
    for k in range(int(total * fps)):
        t = k / float(fps)
        if t < 2.0 or t >= 10.0:
            out.append(card)
            continue
        base = [(30, 70, 'ORDERS BY REGION'), (30, 110, 'WEST 412 NORTH 388')] if t < 6.0 else [(30, 70, 'THREE REGIONS MISSED'), (30, 110, 'THE TARGET LAST WEEK')]
        extra = tuple((30, 170 + 40 * i, text) for i, (a, b, text) in enumerate(events) if a <= t < b)
        key = (t < 6.0, extra)
        if key not in made:
            made[key] = _frame(base + list(extra))
        out.append(made[key])
    return _encode(path, out, fps=fps)


def selftest():
    import shutil, tempfile, time
    t0 = time.time()
    tmp = tempfile.mkdtemp(prefix='name_scan_gate_')
    fails = [0]

    def t(cond, label, detail=''):
        fails[0] += 0 if cond else 1
        print('  %s  %s%s' % ('PASS' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:300]) if detail and not cond else ''))

    try:
        # ---- the matcher
        air = Term('Acme Air')
        lv = lambda term, line, **kw: [f[2] for f in term.find(line, **kw)]
        for line in ('Workspace: Acme Air', 'acme_air_orders', 'ACME-AIR', 'catalog acme.air.sales', 'AcmeAir console', 'Acme  Air', 'Acme A1r', 'ACME AlR', 'acme air2', "Acme Air's fleet"):
            t(lv(air, line) == ['word'], 'word: %r' % line, lv(air, line))
        for line in ('myacmeair', 'acmeairport', 'user at acmeairlines.example', 'Acme Airs'):
            t(lv(air, line) == ['inside'], 'inside a longer word: %r' % line, lv(air, line))
        for line in ('Acme Aar', 'Acme Ar orders', 'Acme Aiir', 'Acne Air', 'Acm Air'):
            t(lv(air, line) == ['near'], 'one character off: %r' % line, lv(air, line))
        for line in ('Acme Console', 'Acme Data Cloud', 'Air quality', 'acme', 'Acme Utilities air units', 'Acne Aid', 'came fair', 'a c m e', 'Achme Aire', '4cm3 41r',
                     'the Acme AI assistant', 'cme air', 'Acme Fairs'):
            t(lv(air, line) == [], 'not the term: %r' % line, lv(air, line))
        t(lv(air, 'Acme Aid desk') == ['near'] and lv(air, 'Acme Aid desk', allow=['Acme Aid']) == [] and lv(air, 'Acme Air desk', allow=['Acme Air']) == ['word'],
          'allow clears a look-alike word and never the term itself')
        got = []
        t(air.find('the Acme Aid desk', allow=['acme aid'], allowed=got) == [] and got == [(4, 12, 'near')], 'an allowed look-alike is reported apart', got)
        t(air.find('x Acme Air y acme_air') == [(2, 10, 'word'), (13, 21, 'word')], 'two findings on a line, with their places')
        short = Term('AAX')
        t(lv(short, 'flight AAX') == ['word'] and lv(short, 'AAX123') == ['word'] and lv(short, 'aax') == [] and lv(short, 'AAXB') == [] and lv(short, 'AA X') == []
          and lv(short, 'MAAX') == [], 'a term of three characters matches only as written, as a whole word (a number may follow)')
        four = Term('Acme')
        t(lv(four, 'acme.orders') == ['word'] and lv(four, 'Acmes') == [] and lv(four, 'acne') == [] and lv(four, 'came') == [] and lv(four, 'place') == [],
          'a term of four characters: whole word only, no look-alike word')
        bill = Term('Bill')
        t(lv(bill, 'Bill 2') == ['word'] and lv(bill, 'Bill2') == ['word'] and lv(bill, '8111') == [] and lv(bill, 'B1112') == [] and lv(bill, 'bi11') == ['word'],
          'digits: a number may follow a name, digits alone are not the name')
        t(lv(Term('Société Acme'), 'societe acme') == ['word'] and lv(Term('Societe Acme'), 'Société  Acme') == ['word'], 'diacritics are folded on both sides')
        sons = Term('Acme & Sons')
        t(lv(sons, 'by Acme & Sons') == ['word'] and lv(sons, 'ACME&SONS') == ['word'] and lv(sons, 'acme_sons') == ['word'] and lv(sons, 'Acme and Sons') == []
          and lv(air, 'Acme & Air') == [], 'a sign inside a term may stand between its words where the term has it, and only there')
        ja = Term('架空航空')
        t(lv(ja, 'これは架空航空です') == ['word'] and ja.other_script and not air.other_script, 'a term in a script without cases is found anywhere, and is marked')
        long_ = Term('Acme Airlines')
        t(lv(long_, 'the Acrne Airlinez group') == [] and lv(long_, 'Acme Airlinez group') == ['near'] and lv(long_, 'xxAcmeAirlimesxx') == ['near'],
          'twelve characters: one wrong character anywhere in the line, not two')
        t(air.core('"acme. air")') and air.core('ac me air') and air.core('xxACMEAIRxx') and not air.core('acme') and not air.core('cme air'), 'core: the letters, whatever touches them')
        t(mask_text('Acme Air') == 'A… (7)' and mask_text('') == '' and 'cme' not in mask_text('Acme Air'), 'a term is printed as its first character and its length')
        t([f[3].text for f in find_terms([Term('Acme'), air], 'Acme Air and Acme')] == ['Acme Air', 'Acme'], 'the longer term wins where two overlap')
        dashes = [chr(c) for c in (0x2011, 0x2013, 0x2014, 0x2212)]          # a hyphen that does not break, an en dash, an em dash, a minus sign
        t(all(lv(air, 'Acme%sAir' % c) == ['word'] and lv(air, 'Acme %s Air' % c) == ['word'] for c in dashes) and lv(air, 'Acme: Air') == [],
          'a dash between the words of a term is a separator like a hyphen; a colon is not')
        apos = [chr(c) for c in (0x2018, 0x2019, 0x201B, 0x02BB, 0x02BC, 0x2032, 0x00B4, 0x0060)]       # the signs written for an apostrophe
        plain = Term("Acme's")
        t(all(lv(plain, 'Acme%ss fleet' % c) == ['word'] and lv(Term('Acme%ss' % c), "Acme's fleet") == ['word'] for c in apos) and lv(plain, 'Acme"s fleet') == [],
          'an apostrophe is one sign however it is written: a name listed with the plain one is found written with another, and the reverse',
          [(hex(ord(c)), lv(plain, 'Acme%ss fleet' % c), lv(Term('Acme%ss' % c), "Acme's fleet")) for c in apos])
        mixed = '%srst Soci%st%s Acme%ss fleet' % (chr(0xfb01), chr(0xe9), chr(0xe9), chr(0x2019))        # a ligature that folds to two letters, two accents, a typographic apostrophe
        t(plain.find('x Acme%ss y' % chr(0x2019)) == [(2, 8, 'word')] and Term("Societe Acme's").find(mixed) == [(5, 19, 'word')],
          'the places stay right on a line that mixes the signs with accents and a ligature', Term("Societe Acme's").find(mixed))
        one, _bad = load_terms(tmp, {'never_on_screen': ["Acme's", 'Acme%ss' % chr(0x2019)]})
        t(len(one) == 1, 'a name listed with the plain and with the typographic apostrophe is one term', [x.text for x in one])
        turned = Term('Acme%ss' % chr(0x2bb))                # five letters and a turned comma, which is a letter to Unicode
        t(lv(turned, 'Acmeis fleet') == ['near'] and lv(turned, "Acme's fleet") == ['word'] and lv(turned, 'Acmes fleet') == ['word'] and lv(turned, 'Acme is here') == []
          and lv(plain, 'Acmeis fleet') == [] and lv(Term('Acme%ss' % chr(0x2019)), 'Acmeis fleet') == [] and lv(Term('Ac%ss' % chr(0x2bb)), 'Acis') == []
          and len(load_terms(tmp, {'never_on_screen': ["Acme's", turned.text]})[0]) == 2,
          'a turned comma that an engine reads as a letter is one wrong character of a name that has six with the sign counted; a plain or typographic apostrophe has no such reading',
          [lv(turned, x) for x in ('Acmeis fleet', "Acme's fleet", 'Acmes fleet', 'Acme is here')])
        asrt = os.path.join(tmp, 'apostrophe.srt')
        open(asrt, 'w', encoding='utf-8').write(chr(10).join(['1', '00:00:01,000 --> 00:00:03,000', 'Acme%ss fleet is late.' % chr(0x2019), '']))
        t(caption_hits(asrt, [plain], ()) == [{'cue': 1, 't': 1.0, 'term': mask_text("Acme's"), 'level': 'word'}],
          'a caption that writes the typographic apostrophe shows a name listed with the plain one', caption_hits(asrt, [plain], ()))
        both, _bad = load_terms(tmp, {'never_on_screen': ['AcmeAir', 'Acme Air', 'acme air', 'AAX', 'aax', 'AAX']})
        t([x.text for x in both] == ['Acme Air', 'AcmeAir', 'AAX', 'aax'], 'two spellings that are matched alike are one term; two that are matched differently are both kept', [x.text for x in both])
        t(lv(Term('AcmeAir'), 'Workspace: Acme Air') == [] and find_terms(both, 'Workspace: Acme Air') and lv(short, 'run aax_orders') == [] and find_terms(both, 'run aax_orders'),
          'so a list with both spellings finds what one of them alone does not ("Acme Air" beside "AcmeAir", "aax" beside "AAX")')
        RC, tools = None, os.path.join(os.path.dirname(HERE), 'tools')
        if os.path.exists(os.path.join(tools, 'release_check.py')):
            if tools not in sys.path:
                sys.path.insert(0, tools)
            try:
                import importlib
                RC = importlib.import_module('release_check')
            except Exception:
                RC = None
        if RC is not None and hasattr(RC, 'find_term'):
            lines = ['Workspace: Acme Air', 'acme_air_orders', 'AcmeAir', 'Acme A1r', 'acme air2', 'Acme Console', 'AAX123', 'aax', 'B1112', 'Bill2', 'the Acme Airlinez group',
                     'myacmeair', 'Acme Aar', 'societe acme', 'これは架空航空です', 'acme.orders', 'Acmes', '8111']
            miss = [(tm.text, ln) for tm in (air, short, four, bill, long_, ja, Term('Société Acme')) for ln in lines if bool(RC.find_term(tm.text, ln)) != bool(tm.find(ln))]
            hits = sum(1 for tm in (air, short, four, bill, long_, ja, Term('Société Acme')) for ln in lines if tm.find(ln))
            t(not miss and hits >= 10, 'tools/release_check.py reads a line exactly as this matcher does (%d lines x 7 terms)' % len(lines), miss or hits)
        else:
            print('  note  tools/release_check.py not loaded: the cross-check with its matcher was skipped')

        # ---- the test double reads its own font, and nothing else
        t(all(len(set(len(r) for r in g)) == 1 and len(g) == 7 and all(any(row[c] for row in g) for c in range(len(g[0]))) for g in _GLYPHS.values()),
          'test font: every glyph is 7 rows high and has no empty column')
        from PIL import Image, ImageFilter
        rd = FixReader(3)
        pg = Image.fromarray(_frame([(30, 70, 'ORDERS FOR ACME AIR'), (30, 110, 'ACME_AIR_ORDERS 2026'), (30, 150, 'WEST 412'), (400, 150, 'NORTH 388')]))
        got = rd.recognize(pg)
        t([ln['text'] for ln in got] == ['acme console', 'orders for acme air', 'acme_air_orders 2026', 'west 412', 'north 388'], 'the double reads the page, light on dark and dark on light', [ln['text'] for ln in got])
        x, y, w, h = got[1]['box']
        t(rd.read_line(pg.crop((x, y, x + w, y + h))) == 'orders for acme air' and '?' in rd.read_line(pg.crop((x + 4, y, x + w, y + h))), 'a crop on a glyph boundary reads; a crop through a glyph gives ?')
        soft = pg.copy(); soft.paste(soft.crop((x, y - 4, x + w, y + h + 4)).filter(ImageFilter.GaussianBlur(9)), (x, y - 4))
        t('acme' not in ' '.join(ln['text'] for ln in rd.recognize(soft) if ln['box'][1] > 60 and ln['box'][1] < 100), 'a blurred line is not read')

        # ---- the row: when it runs
        tl = {'total': 12.0, 'cuts': [2.0, 6.0, 10.0], 'seams': [], 'shots': [{'clip': 'orders', 't0': 2.0, 't1': 6.0}, {'clip': 'answer', 't0': 6.0, 't1': 10.0}]}
        films = {}
        for name, events in (('clean', []), ('edge', [(2.0, 2.6, 'ORDERS FOR ACME AIR')]), ('cadence', [(7.5, 8.5, 'ACME_AIR_ORDERS 2026')]),
                             ('between', [(5.0, 5.8, 'ORDERS FOR ACME AIR')]), ('alike', [(4.0, 5.0, 'CALL THE ACME AID DESK')])):
            films[name] = os.path.join(tmp, name + '.mp4')
            if not _film(films[name], events):
                raise RuntimeError('ffmpeg could not encode the fixture film')
        rdr = FixReader(3)
        reader = lambda backend, im, box=None: rdr.recognize(im.crop(tuple(int(v) for v in box)) if box else im)
        proj = [0]

        def go(film, qa=None, cfg=None, brief=None, backend=None, srt=None, at=None, **kw):
            if at is None:                                # a fresh project folder, unless the run is to go into an earlier one
                proj[0] += 1
            P = os.path.join(tmp, 'p%d' % (at or proj[0]))
            os.makedirs(P, exist_ok=True)
            if brief is not None:
                open(os.path.join(P, 'BRIEF.md'), 'w', encoding='utf-8').write(brief)
            ctx = dict({'project': P, 'film': films.get(film, film), 'fps': 15, 'dur': 12.0, 'timeline': tl, 'qa': qa or {}, 'cfg': cfg or {}, 'srt': srt}, **kw)
            out = run(ctx, backend if backend is not None else rdr, reader)
            rep = os.path.join(P, 'out', 'qa', 'name_scan.json')
            return out[0][1], out[0][2], (json.load(open(rep, encoding='utf-8')) if os.path.exists(rep) else None), P

        on = {'never_on_screen': ['Acme Air']}
        ok, d, rep, _ = go('edge')
        t(ok and 'not configured - skipped' in d and rep is None and rdr.reads == 0, 'a project with no new key: skipped, the film is not opened', d)
        ok, d, rep, _ = go('edge', brief='## Never on screen\n- Acme Air\n')
        t(ok and 'not configured - skipped' in d and rdr.reads == 0, 'a 5.2.6 project whose brief has the section and no new key: skipped as well', d)
        ok, d, rep, _ = go('edge', qa={'never_on_screen': ['Acme Air'], 'name_scan': False})
        t(ok and 'switched off' in d and rdr.reads == 0, '"name_scan": false switches the row off', d)
        ok, d, rep, _ = go('edge', cfg={'product_camera': 'locked'})
        t(ok and 'nothing to look for' in d and rdr.reads == 0, 'a v5.3 film with no term listed: nothing to look for', d)
        ok, d, rep, _ = go('missing.mp4', qa=on)
        t(not ok and 'film is missing' in d, 'configured and no film: fails', d)
        films['broken'] = os.path.join(tmp, 'broken.mp4')
        open(films['broken'], 'wb').write(b'not a film at all' * 40)
        ok, d, rep, _ = go('broken', qa=dict(on, name_scan={'shot_edges': False}))
        t(not ok and 'no frame of the film could be decoded' in d, 'configured and a film that does not decode: fails', d)
        for bad, word in (({'never_on_screen': [7]}, 'never_on_screen must be'), ({'never_on_screen': ['Acme Air'], 'name_scan': {'every': 0}}, 'every must be'),
                          ({'never_on_screen': ['Acme Air'], 'name_scan': {'allow': 7}}, 'allow must be')):
            ok, d, rep, _ = go('clean', qa=bad)
            t(not ok and word in d, 'a malformed block fails and says which key: %s' % word, d)

        # ---- the row: what it finds
        ok, d, rep, P = go('clean', qa=on)
        clean_p = proj[0]
        t(ok and 'warn:' not in d and 'none of 1 never-on-screen term readable' in d and rep['sha256'][:12] in d and rep['read'] == rep['sampled'] == 8 and rep['shots'] == 2,
          'a clean film passes with no warning; "Acme Console" is not "Acme Air" (4 cadence frames, 2 frames of each of 2 footage shots)', d)
        n0 = rdr.reads
        ok2, d2, rep2, _ = go('clean', qa=on, at=clean_p)
        t(ok2 and rdr.reads == n0 and rep2 == rep, 'a second run on the same film reads nothing again and writes the same report')
        t(rep['sha256'] == sha256_file(films['clean']) and rep['film'].endswith('clean.mp4'), 'the report names the film and its sha256')
        ok, d, rep, P = go('edge', qa=on)
        edge_p = proj[0]
        t(not ok and '"A… (7)" can be read at 0:02 (first frame of \'orders\')' in d and 'tools/name_scrub.py' in d and [h['frame'] for h in rep['hits']] == [30], 'a name on the first frame of a footage shot fails', d)
        blob = open(os.path.join(P, 'out', 'qa', 'name_scan.json'), encoding='utf-8').read() + open(os.path.join(P, 'out', 'qa', 'name_scan_cache.json'), encoding='utf-8').read()
        t('acme air' not in (d + blob).lower() and 'orders for' not in blob.lower(), 'the detail, the report and the cache hold no term and no recognised text')
        ok, d, rep, _ = go('edge', qa=dict(on, name_scan={'shot_edges': False}), at=edge_p)
        t(ok and rep['sampled'] == 4, 'the same film with the shot ends not read passes: the cadence alone does not see 0.6 s of a name', d)
        ok, d, rep, _ = go('cadence', qa=on)
        cad_p = proj[0]
        t(not ok and 'can be read at 0:08' in d and rep['hits'][0]['level'] == 'word' and rep['hits'][0]['why'] == ['every 3.5 s'], 'a name inside an identifier on a cadence frame fails', d)
        ok, d, rep, _ = go('between', qa=on)
        t(ok, 'a name shown for 0.8 s between two samples and away from the shot ends is not seen (the documented limit)', d)
        ok, d, rep, _ = go('between', qa=dict(on, name_scan={'every': 2.0}), at=proj[0])
        t(not ok and 'can be read at 0:05' in d, 'a shorter cadence sees it', d)
        ok, d, rep, _ = go('alike', qa=dict(on, name_scan={'shot_edges': False}))
        t(not ok and 'one character off' in d, 'a look-alike word fails as "one character off"', d)
        ok, d, rep, _ = go('alike', qa=dict(on, name_scan={'allow': ['Acme Aid'], 'shot_edges': False}))
        t(ok and '1 look-alike allowed' in d and len(rep['allowed']) == 1, 'and passes once it is listed in allow', d)
        ok, d, rep, _ = go('cadence', cfg={'product_camera': 'locked'}, qa={'leak': {'deny_terms': ['Acme Air']}}, at=cad_p)
        t(not ok and 'can be read at 0:08' in d, 'the leak gate\'s deny terms are terms of this row too, on a v5.3 film', d)
        ok, d, rep, _ = go('cadence', qa={'name_scan': {}}, at=cad_p, brief='# Brief\n\n## Never on screen\n<!-- one per line -->\n- Acme Air\n')
        t(not ok and 'can be read at 0:08' in d, 'and so is the brief\'s "## Never on screen" section, once the row is on', d)

        # ---- a list in another spelling is another question: nothing is taken from what the first list found
        quick = {'shot_edges': False}                     # the four cadence frames are enough here
        ok, d, rep, _ = go('cadence', qa={'never_on_screen': ['AcmeAir'], 'name_scan': quick})
        ok2, d2, rep2, _ = go('cadence', qa={'never_on_screen': ['Acme Air'], 'name_scan': quick}, at=proj[0])
        t(ok and not ok2 and 'can be read at 0:08' in d2, 'a list that changes its spelling is read again: "AcmeAir" does not find acme_air_orders, "Acme Air" on the same film and project does', (d, d2))
        ok, d, rep, _ = go('cadence', qa={'never_on_screen': ['AcmeAir', 'Acme Air'], 'name_scan': quick})
        t(not ok and rep['terms'] == [mask_text('Acme Air')] * 2, 'both spellings may be listed: the film fails on the one that is there', d)

        # ---- a blur that ends before the shot does: the same screen, but for the name
        import numpy as np
        card = np.full((360, 640), 52, np.uint8)
        fix_draw(card, 150, 160, 'ACME CONSOLE', 3, 228)
        page = [(30, 70, 'ORDERS BY REGION'), (30, 110, 'WEST 412 NORTH 388')]
        sharp = _frame(page + [(30, 170, 'ORDERS FOR ACME AIR')])
        x0, x1 = fix_span(30, 'ORDERS FOR ACME AIR', 11, 19, 3)
        im = Image.fromarray(sharp)
        im.paste(im.crop((x0 - 4, 164, x1 + 4, 197)).filter(ImageFilter.GaussianBlur(10)), (x0 - 4, 164))
        soft = np.asarray(im)
        answer = _frame([(30, 70, 'THREE REGIONS MISSED'), (30, 110, 'THE TARGET LAST WEEK')])
        films['early'] = os.path.join(tmp, 'early.mp4')
        _encode(films['early'], [card] * 30 + [soft] * 54 + [sharp] * 6 + [answer] * 60 + [card] * 30)        # the name is blurred from 2.0 to 5.6 s and sharp to the cut at 6.0 s
        t(not any(air.find(ln['text']) for ln in rdr.recognize(Image.fromarray(soft))) and any(air.find(ln['text']) for ln in rdr.recognize(Image.fromarray(sharp))),
          'fixture: the blurred frame shows no term, the sharp one does')
        noisy = Image.fromarray(np.clip(sharp.astype(np.int16) + (np.indices(sharp.shape).sum(axis=0) % 5 - 2), 0, 255).astype(np.uint8))
        sg = Frames.sig
        t(not Frames.same(sg(Image.fromarray(soft)), sg(Image.fromarray(sharp))) and Frames.same(sg(Image.fromarray(sharp)), sg(noisy)),
          'a frame with the name blurred and the same frame with the name sharp are two pictures; a frame and its copy with 2 levels of noise are one')
        ok, d, rep, _ = go('early', qa=on)
        t(not ok and "last frame of 'orders'" in d and [h['frame'] for h in rep['hits']] == [89], 'a blur that ends six frames before the cut: the last frame of the shot is read, and fails', d)
        # at 1080p a name 7 px high is a small part of a 30 px cell: a 64 x 36 copy cannot tell its blurred frame from its sharp one
        big = np.full((1080, 1920), 240, np.uint8)
        big[0:56, :] = 44
        fix_draw(big, 24, 20, 'ACME CONSOLE', 1, 232)
        fix_draw(big, 300, 200, 'ORDERS BY REGION', 1, 30)
        fix_draw(big, 317, 421, 'ORDERS FOR ACME AIR', 1, 60)
        bx0, bx1 = fix_span(317, 'ORDERS FOR ACME AIR', 11, 19, 1)
        hd_sharp = Image.fromarray(big)
        hd_soft = hd_sharp.copy()
        hd_soft.paste(hd_soft.crop((bx0 - 3, 418, bx1 + 3, 431)).filter(ImageFilter.GaussianBlur(4)), (bx0 - 3, 418))
        coarse = lambda p: np.asarray(p.convert('L').resize((64, 36)), dtype=np.float32)
        small = FixReader(1)

        class _Stills(object):                            # two pictures handed over as frames 0 and 1: no film to decode
            def grab(self, film, k, fps):
                return (hd_soft, hd_sharp)[k]
        fr = Frames('stills', 15, small, lambda backend, im, box=None: small.recognize(im), {'max_ocr_frames': 9, 'slow_ms': 10000, 'slow_frames': 9})
        fr.SE = _Stills()
        first, second = fr.segs(0), fr.segs(1)
        apart = float(np.abs(coarse(hd_soft) - coarse(hd_sharp)).max())
        t(apart < 3.0 and fr.read == 2 and not any(air.find(s['text']) for s in first) and any(air.find(s['text']) for s in second),
          'a 1080p frame with a small name blurred, then the same frame with it sharp: %.0f level apart on a 64 x 36 copy, and read as two pictures' % apart, (apart, fr.read))

        # ---- the credit line the build stamps on the end screen is the plugin's own
        credit = [(60, 309, 'MADE WITH THE ACME FILM KIT')]
        end = card.copy()
        fix_draw(end, 60, 309, credit[0][2], 3, 228)
        other = card.copy()
        fix_draw(other, 60, 309, 'ACME FILM KIT ORDERS', 3, 228)
        for name, frames in (('credit', [card] * 30 + [answer] * 120 + [end] * 30), ('credit_early', [card] * 30 + [answer] * 75 + [end] * 30 + [answer] * 45),
                             ('credit_other', [card] * 30 + [answer] * 120 + [other] * 30)):
            films[name] = os.path.join(tmp, name + '.mp4')
            _encode(films[name], frames)

        def with_credit(film, cfg=None):                  # a project that carries its own credit.py, as a scaffolded film does
            proj[0] += 1
            P = os.path.join(tmp, 'p%d' % proj[0])
            os.makedirs(P)
            open(os.path.join(P, 'credit.py'), 'w', encoding='utf-8').write('CREDIT_TEXT = "Made with the Acme Film Kit"\nCREDIT_SECS = 2.0\n\n\ndef box(w, h):\n    return (40, 300, 560, 40)\n')
            return go(film, qa={'never_on_screen': ['Acme Film Kit'], 'name_scan': {'shot_edges': False}}, cfg=cfg, at=proj[0])
        ok, d, rep, _ = with_credit('credit')
        t(ok and 'credit line of the end screen holds a listed term and is not counted' in d and rep['credit_line'] == 1 and rep['hits'] == [],
          'a listed term inside the credit line of the end screen is not counted, and the detail says so', d)
        ok, d, rep, _ = with_credit('credit', cfg={'creator_credit': False})
        t(not ok and 'can be read at 0:11' in d, 'a film that is built without the credit has no such line: the same frame fails', d)
        ok, d, rep, _ = with_credit('credit_early')
        t(not ok and 'can be read at 0:08' in d, 'the same line before the last seconds of the film is not the credit: it fails', d)
        ok, d, rep, _ = with_credit('credit_other')
        t(not ok and 'can be read at 0:11' in d, 'another line at the credit\'s place and time is not the credit: it fails', d)

        # ---- no engine, a slow engine, another script
        ok, d, rep, _ = go('cadence', qa=dict(on, name_scan={'backend': 'none'}), backend='auto')
        t(ok and 'warn: no text engine' in d and rep['unread'] == rep['sampled'], 'no text engine: a pass with a warn:, never a silent one', d)
        ok, d, rep, _ = go('cadence', qa=dict(on, name_scan={'max_ocr_frames': 2}))
        t(ok and 'warn:' in d and 'frames not read' in d and rep['unread'] > 0, 'a frame budget that runs out: the unread frames are a warn:', d)
        ok, d, rep, _ = go('clean', qa={'never_on_screen': ['Acme Air', '架空航空'], 'name_scan': {'shot_edges': False}})
        t(ok and 'warn: 1 term is in a script the text engine may not read' in d, 'a term in another script is a warn:', d)

        # ---- captions
        srt = os.path.join(tmp, 'film.srt')
        open(srt, 'w', encoding='utf-8').write('1\n00:00:01,000 --> 00:00:03,000\nMonday, at the console.\n\n2\n00:00:03,200 --> 00:00:05,000\nAcme Air asks which\nregions missed.\n')
        ok, d, rep, _ = go('clean', qa=on, srt=srt, at=clean_p)
        t(not ok and '"A… (7)" is in caption 2 (0:03)' in d and rep['captions'][0]['cue'] == 2, 'a name in a caption fails, with its cue', d)
        ok, d, rep, _ = go('clean', qa=dict(on, name_scan={'captions': False}), srt=srt, at=clean_p)
        t(ok, 'captions: false leaves the captions out', d)
        open(srt, 'w', encoding='utf-8').write('1\n00:00:01,000 --> 00:00:03,000\nThe Acme Console answers.\n')
        ok, d, rep, _ = go('clean', qa=on, srt=srt, at=clean_p)
        t(ok and 'and the captions' in d, 'clean captions pass and are named in the detail', d)
        two = '1\r\n00:00:01,000 --> 00:00:03,000\r\nThis week Acme\r\n\r\n2\r\n%s --> 00:00:07,000\r\nAir asks which\r\nregions missed.\r\n'
        open(srt, 'w', encoding='utf-8', newline='').write(chr(0xfeff) + two % '00:00:03,100')
        ok, d, rep, _ = go('clean', qa=on, srt=srt, at=clean_p)
        t(not ok and 'runs from caption 1 into caption 2 (0:01)' in d and rep['captions'] == [{'cue': 1, 'into': 2, 'level': 'word', 't': 1.0, 'term': mask_text('Acme Air')}],
          'a name that ends one caption and starts the next fails, with both cues (a file with CRLF and a byte order mark)', d)
        open(srt, 'w', encoding='utf-8').write(two.replace('\r\n', '\n') % '00:00:05,000')
        ok, d, rep, _ = go('clean', qa=on, srt=srt, at=clean_p)
        t(ok, 'two captions two seconds apart are not read as one text', d)
        open(srt, 'w', encoding='utf-8').write('1\n00:00:01,000 --> 00:00:03,000\n<i>Acme</i> <b>Air</b> asks {\\an8}which regions missed.\n')
        ok, d, rep, _ = go('clean', qa=on, srt=srt, at=clean_p)
        t(not ok and 'is in caption 1' in d, 'formatting tags inside a caption do not hide a name', d)

        # ---- the real engine, when one is installed: the test double is not the only reader this row was run on
        try:
            be, note = _sibling('leak_gate').pick_backend('auto', fastest=True)
        except Exception as e:
            be, note = None, type(e).__name__
        if be is None:
            print('  note  no text engine on this machine (%s): the row was exercised on the test double only' % str(note)[:60])
        else:
            from PIL import ImageDraw
            fnt = _sibling('leak_gate')._font(22)

            def page(extra):
                im = Image.new('RGB', (640, 360), (246, 247, 249)); dr = ImageDraw.Draw(im)
                dr.rectangle((0, 0, 640, 44), fill=(29, 39, 51)); dr.text((16, 10), 'Acme Console', font=fnt, fill=(232, 238, 245))
                dr.text((30, 80), 'Orders by region', font=fnt, fill=(28, 36, 48)); dr.text((30, 120), extra, font=fnt, fill=(28, 36, 48))
                import numpy as np
                return np.asarray(im.convert('L'))
            real = {}
            for name, extra in (('real_clean', 'West 412   North 388'), ('real_name', 'workspace acme_air_orders')):
                real[name] = os.path.join(tmp, name + '.mp4')
                _encode(real[name], [page(extra)] * 30)
            films.update(real)
            tl2 = {'total': 2.0, 'cuts': [], 'seams': [], 'shots': [{'clip': 'orders', 't0': 0.0, 't1': 2.0}]}
            o1 = run({'project': os.path.join(tmp, 'r1'), 'film': real['real_clean'], 'fps': 15, 'dur': 2.0, 'timeline': tl2, 'qa': on, 'cfg': {}}, be)[0]
            o2 = run({'project': os.path.join(tmp, 'r2'), 'film': real['real_name'], 'fps': 15, 'dur': 2.0, 'timeline': tl2, 'qa': on, 'cfg': {}}, be)[0]
            t(o1[1] and 'warn:' not in o1[2] and not o2[1] and 'can be read at' in o2[2], 'with %s: a clean page passes, a page that shows the name inside an identifier fails' % be.name, (o1[2], o2[2]))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nname_scan_gate.py selftest: %s  (%.1f s)' % ('PASS' if not fails[0] else 'FAIL (%d)' % fails[0], time.time() - t0))
    return 0 if not fails[0] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if '--selftest' in sys.argv:
        sys.exit(selftest())
    if not args or not os.path.isdir(args[0]):
        print(__doc__)
        sys.exit(2)
    P = os.path.abspath(args[0])

    def _json(name, default):
        try:
            return json.load(open(os.path.join(P, name), encoding='utf-8'))
        except (OSError, ValueError):
            return default
    cfg_ = _json('film.json', {})
    film_ = os.path.abspath(args[1]) if len(args) > 1 else os.path.join(P, cfg_.get('output', 'out/%s.mp4' % cfg_.get('name', 'film')))
    full = '--full-text' in sys.argv
    try:
        ok_, detail_, R_ = row({'project': P, 'film': film_, 'fps': int(cfg_.get('fps') or 30), 'cfg': cfg_, 'qa': _json('qa.json', {}), 'timeline': _json('out/timeline.json', {}),
                                'srt': os.path.splitext(film_)[0] + '.srt'}, full_text=full)
    except Exception as e:
        ok_, detail_, R_ = False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160]), None
    print('  %-18s %s  %s' % ('name scan', 'PASS' if ok_ else 'FAIL', detail_))
    if full and R_:
        for h_ in R_['hits']:
            print('    %s  frame %d  %s  "%s" read as "%s"  box %s' % (clock(h_['t']), h_['frame'], h_['level'], h_.get('_term', h_['term']), h_.get('_text', h_['seen']), h_['box']))
    sys.exit(0 if ok_ else 1)
