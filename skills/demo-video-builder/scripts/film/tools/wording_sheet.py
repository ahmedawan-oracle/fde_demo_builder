# -*- coding: utf-8 -*-
"""wording_sheet.py - every sentence the film speaks and every string it draws, on one sheet, checked before a long render.

    python tools/wording_sheet.py [project] [--scene NAME] [--out DIR] [--strict] [--json] [--no-write]
    python tools/wording_sheet.py --selftest

What it reads (nothing is rendered and nothing is sent anywhere)
  narration   vo_script.py: every phase of the film's scene (SCENES[film.json "name"]; every SCENES and PLACED entry
              when the name is not a scene), split into sentences. Times come from vo/<scene>_phases.json and
              vo/<scene>_words.json once the voice exists.
  captions    a phase's "caption" (the display form of a spoken line), the "display" overrides of the captions
              config, captions_overrides.json, and the .srt beside the film when it is not older than vo_script.py.
              An older .srt holds the captions of an earlier wording and is left out: the sheet notes it, and the
              gate rows that read captions (claims listed, absolutes, screen terms, and labels policy when it looks
              for forbidden label words) judge the rest and carry `warn:` with the name of the file.
  on screen   the scene file, scenes/shots.js, every file in qa.json "authored" and every local script or style
              sheet the scene loads that is neither a library nor generated data: HTML text, CSS content strings
              and the string literals a script draws ("What counts as on-screen text" in
              references/claims-and-wording.md). A line that carries the comment `not on screen` is left out,
              and the sheet says how many strings that took away.

What it flags
  fix first   what QA fails after the render (gates/claims_gate.py and gates/labels_gate.py call this module)
    number      a number, in digits or in words, that claims.json does not list
    absolute    a claim to stand above everything else: best, fastest, the most ..., guarantee, zero, instantly, in
                real time, in seconds, one hundred percent; first where it claims to be ahead of everybody ("the
                first to", "the world's first") and only where it claims to be the one of its kind ("the only") -
                outside a claim that has a source. "The first alert", "check this first" and "it only reads" are
                wording. With qa.json "absolutes": {"sweeping": "fail"} the sweeping words below are listed here too.
    source      a numbers entry that is not found again at its file and line (the cited file is read as UTF-8, or as
                UTF-16 when it opens with a byte order mark, which is what a redirect in PowerShell 5.1 writes); a
                words entry with no source; a public-source or customer-stated entry with no quoted words
    latency     a value with a time unit that says neither what it is nor where its clock starts
    label       a tag the film.json "labels" object asks for and the scene does not carry; a forbidden label word
    term        a glossary "never" form or a "retired" word in a caption or on screen
  The number words and the absolute words are English. Digits, captions, tags and terms are read in any script.
  to check    a person decides; --strict makes them count
    absolute    a sweeping word - every, all, never, always, nobody, nothing - outside a claim that has a source. It
                is either a claim about the world, which needs a sourced wording, or a statement of scope the film
                shows ("every plan is approved by the duty manager", "every Monday"), which may stay. QA lists
                these as a warning on the row `absolutes`; narration_lint.py warns on the same words.
    external    a sentence that reads as a fact from outside the film, under no claim that names its basis
    recording   a sentence about a recording, a run or a measurement, with no run reference
    measured    a measured value that names no shown run; a from_take that is not a clip
    latency     a duration ("in forty seconds") that a listed wording covers and no values entry does: only a
                values entry is held to a status and a zero point
  A claims.json with none of the v5.3 keys is not enforced by QA, so its number, absolute, source and latency
  findings are listed under "to check".

Writes out/wording_sheet.md and out/wording_sheet.json (same content, no timestamp: two runs give the same bytes).
Exit codes: 0 nothing to fix (with --strict: nothing to check either), 1 findings, 2 usage.
Standard library only. No network.
"""
import html
import importlib.util
import json
import os
import re
import sys
from html.parser import HTMLParser

STATUSES = ('measured', 'chosen', 'modelled', 'illustrative')
BASES = ('public-source', 'customer-stated', 'hypothesis')
V53_TOP = ('numbers', 'words', 'not_claims')
V53_VALUE = ('status', 'zero_point', 'runs', 'range', 'shown_run', 'conditions', 'basis', 'source_url', 'quoted_words')
V53_ENTRY = ('basis', 'source_url', 'quoted_words', 'shown_run')
FORBID_DEFAULT = ('recreated', 'simulated', 'mockup', 'mock-up')
LABEL_TEXT = (('synthetic_data', 'synthetic-data tag'), ('rebuilt_interface', 'rebuilt-interface tag'),
              ('close_small_print', 'close small print'))
_JS_TRIM = ''.join(map(chr, (9, 10, 11, 12, 13, 32, 0xA0, 0x1680) + tuple(range(0x2000, 0x200B)) + (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))   # what JavaScript's trim() removes: the status as the scene data carries it


# ------------------------------------------------------------------------------------------------ numbers
# This is the one number reader of the film. narration_lint.py holds a copy of it (find_numbers and atomize with what they
# use; it cannot import from tools/), and scripts/test_wording_readers.py holds the two against the same lines: a change
# here needs the same change in the mirrored block of narration_lint.py.
_UNITS = {w: i for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen '
                                     'fifteen sixteen seventeen eighteen nineteen'.split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())}
_SCALES = {'thousand': 1e3, 'million': 1e6, 'billion': 1e9, 'trillion': 1e12}
_ORD = {w: i + 1 for i, w in enumerate('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth '
                                       'thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth'.split())}
_ORD.update({'twentieth': 20, 'thirtieth': 30, 'fortieth': 40, 'fiftieth': 50, 'sixtieth': 60, 'seventieth': 70,
             'eightieth': 80, 'ninetieth': 90})
# quantities with no single value: only a listed wording covers them, never a listed value
_VAGUE = set('hundreds thousands millions billions trillions dozens tens twice thrice half double doubles doubled doubling '
             'triple triples tripled tripling halve halves halved halving quadruple quadruples quadrupled'.split())
# "twelve's", "twenty-two's": the possessive of a spelled number is that number. The token ends before the 's, as the
# token of "12's" does, so both spellings leave the same s behind. A bare "one's" is the pronoun and stays a word.
_POSSESSIVE_OF = set(_UNITS) | set(_TENS) | set(_SCALES) | set(_ORD) | {'hundred', 'dozen'}
_WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)?")
_GAP_RE = re.compile(r'\s+|\s*-\s*')
_DIGIT_RE = re.compile(
    r'(?<![A-Za-z0-9_.:])(?P<clock>\d{1,3}:[0-5]\d(?::[0-5]\d)?)(?![\d:A-Za-z])'
    r'|(?<![A-Za-z0-9_.])(?P<cur>[$\u20ac\u00a3]\s?)?(?P<int>\d{1,3}(?:,\d{3})+(?!\d)|\d+)(?P<dec>\.\d+)?'
    r'(?P<suf>\s?%|(?:bn|[kKMBT])(?![A-Za-z0-9])|\s?[x\u00d7](?![A-Za-z0-9]))?')
_SUFFIX_SCALE = {'k': 1e3, 'K': 1e3, 'M': 1e6, 'B': 1e9, 'bn': 1e9, 'T': 1e12}
_SCALE_AFTER = re.compile(r'\s+(thousand|million|billion|trillion)\b', re.I)
# A capital B, M, K or T straight after digits is a scale ("$12B", "3.2M"), except in the name of a place or an asset:
# "Stand 12B", "Unit 7M". It is read as part of a name only when the word in front of the number is one of these labels,
# on the same line with nothing but blanks between, and the number has no currency sign and no decimal point. The label
# may open a list of names: every further number joined to the one before by a comma, "and", "or" or "to" is read the
# same way ("Stand 12B or 14B", "Gates 3A, 4B and 5M", "Bays 7K to 9K"). A label in the plural counts only with such a
# list of two or more: one figure after a plural ("Units 7M") is a count. In every other case the scale reading stays:
# a missed figure is worse for the claims rows than a figure the author has to list.
_ID_LABELS = frozenset('stand gate bay dock unit room platform zone level block building row seat flight line track pier '
                       'terminal hall aisle shelf rack lane'.split())
_ID_PLURALS = frozenset(w + 's' for w in _ID_LABELS if w != 'shelf') | {'shelves'}
_ID_LETTERS = ('B', 'M', 'K', 'T')
_ID_BLANKS = ' \t' + chr(0xa0) + chr(0x202f)                    # a space, a tab, a no-break space (wide or narrow)
_ID_JOIN = re.compile(r'[{b}]*,[{b}]*(?:(?:and|or)[{b}]+)?|[{b}]+(?:and|or|to)[{b}]+'.format(b=_ID_BLANKS), re.I)   # what joins two items of a list
# "one" as a pronoun and "double-click" are wording, not quantities
_ONE_IDIOM = re.compile(r"\bno one\b|\bone another\b|\bone by one\b|\bone of\b|\bone at a time\b"
                        r"|\bone after (?:another|the other)\b|\b(?:which|this|that|each|any|another|every) one\b"
                        r"|\bthe one (?:that|who|which|we|you|they|it|to)\b"
                        r"|\b(?:a|an|the|this|that)\s+[\w-]+\s+one(?=\s*(?:[.,;:!?)\u2026]|$))", re.I)
_VAGUE_IDIOM = re.compile(r'\bdouble[- ]?(?:click|check|tap)\w*', re.I)
_FRACTION_RE = re.compile(r'\b(?:a|one)\s+(third|quarter|fifth|sixth|seventh|eighth|ninth|tenth)\s+of\b', re.I)   # "a third of the orders"
_HAS_TEXT = re.compile(r'[^\W_]')                               # a letter or a digit, in any script
# scripts written without spaces between words (kana, Han, Hangul): there one character is one word. A character class body.
_CJK = ''.join('%s-%s' % (chr(a), chr(b)) for a, b in ((0x3040, 0x30FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xAC00, 0xD7AF)))


def _fmt(v):
    """One spelling for a value, so 'forty', '40' and '40.0' compare equal."""
    if v == int(v) and abs(v) < 1e15:
        return str(int(v))
    return ('%.6f' % v).rstrip('0').rstrip('.')


def _close(a, b):
    return abs(a - b) <= 1e-9 * max(1.0, abs(a), abs(b))


def _tok(text, s, e, vals, kind, step=1.0):
    return {'s': s, 'e': e, 'raw': text[s:e], 'vals': tuple(vals), 'kind': kind, 'step': step}


def _after_label(text, s):
    """The place or asset label in front of position s, on the same line with nothing but blanks between: 1 for a label
    in the singular ("Stand"), 2 for its plural ("Stands"), 0 for any other word."""
    j = s
    while j and text[j - 1] in _ID_BLANKS:
        j -= 1
    i = j
    while i and (text[i - 1].isalnum() or text[i - 1] == '_'):
        i -= 1
    w = text[i:j].lower() if j < s else ''
    return 1 if w in _ID_LABELS else 2 if w in _ID_PLURALS else 0


def _item_end(text, m):
    """Where a number that can stand in a list of names ends, or 0 when it cannot stand in one. It can when it has no
    currency sign and no decimal point and is written alone ("12") or with capital letters straight after it: a B, M, K
    or T ("12B"), or one or two other letters ("3A"). A clock time, a percent sign, "x", "bn", "k" or anything else that
    runs on after the digits ("12pm", "3rd") is no item."""
    if m.group('clock') or m.group('cur') or m.group('dec'):
        return 0
    suf, e = (m.group('suf') or '').strip(), m.end()
    if suf:
        return e if suf in _ID_LETTERS else 0
    while e < len(text) and e - m.end() < 2 and 'A' <= text[e] <= 'Z':
        e += 1
    return 0 if e < len(text) and (text[e].isalnum() or text[e] == '_') else e


def _name_items(text, ms):
    """Which of the digit matches ms are items of a list of names that a place or asset label opens: a set of indexes.
    The list is the number straight after the label and every further number joined to the item before it by a comma,
    "and", "or" or "to" with nothing but blanks around, on the same line. Anything else between two numbers ends the
    list, and so does a number that is no item (_item_end). A number with a thousands comma ("1,284") is a count: it
    joins no list and none goes on after it. A label in the plural opens a list of two items or more."""
    names, run, kind, end = set(), [], 0, 0
    for k, m in enumerate(list(ms) + [None]):
        e = _item_end(text, m) if m is not None else 0
        lab = _after_label(text, m.start()) if e else 0
        count = bool(e) and ',' in m.group('int')
        if e and not lab and not count and end and _ID_JOIN.fullmatch(text, end, m.start()):
            run.append(k); end = e                                # the next item of the list being read
            continue
        if run and (kind == 1 or len(run) > 1):
            names.update(run)
        run, kind, end = ([k], lab, 0 if count else e) if lab else ([], 0, 0)    # a label opens a new list; anything else ends the one before
    return names


def _digit_tokens(text):
    out, ms = [], list(_DIGIT_RE.finditer(text))
    names = _name_items(text, ms)
    for k, m in enumerate(ms):
        if m.group('clock'):
            parts = [int(x) for x in m.group('clock').split(':')]
            secs = parts[0] * 60 + parts[1] if len(parts) == 2 else parts[0] * 3600 + parts[1] * 60 + parts[2]
            out.append(_tok(text, m.start(), m.end(), (float(secs),), 'digit'))
            continue
        base = float(m.group('int').replace(',', '') + (m.group('dec') or ''))
        step = 10.0 ** -(len(m.group('dec')) - 1) if m.group('dec') else 1.0
        suf, e, vals = (m.group('suf') or '').strip(), m.end(), [base]
        if suf in _ID_LETTERS and k in names:
            out.append(_tok(text, m.start(), m.start('suf'), vals, 'digit', step))      # "Stand 12B": the number 12, and the letter of a name
            continue
        if suf in _SUFFIX_SCALE:
            vals.append(base * _SUFFIX_SCALE[suf]); step *= _SUFFIX_SCALE[suf]
        else:
            sc = _SCALE_AFTER.match(text, e)                     # "3 million": the scale word belongs to the number
            if sc:
                e = sc.end(); vals.append(base * _SCALES[sc.group(1).lower()]); step *= _SCALES[sc.group(1).lower()]
        out.append(_tok(text, m.start(), e, vals, 'digit', step))
    return out


def _word_tokens(text, taken):
    ws, poss = [], set()
    for m in _WORD_RE.finditer(text):
        w, e = m.group(0).lower().replace('\u2019', "'"), m.end()
        if w.endswith("'s") and w[:-2] in _POSSESSIVE_OF:        # "twelve's": the number word, ending before the 's, so that
            w, e = w[:-2], e - 2                                 # nothing after it joins the number
            poss.add(m.start())
        ws.append((m.start(), e, w))
    out, i, n = [], 0, len(ws)
    while i < n:
        s, e, w = ws[i]
        if any(a <= s < b for a, b in taken) or (s and (text[s - 1].isdigit() or text[s - 1] == '_')):
            i += 1; continue                                     # inside a digit token, or letters glued to digits ("3D")
        if w == 'one' and s in poss:
            i += 1; continue                                     # "one's own": the pronoun
        if w in _VAGUE:
            out.append(_tok(text, s, e, (), 'vague')); i += 1; continue
        if w == 'dozen':
            out.append(_tok(text, s, e, (12.0,), 'word')); i += 1; continue
        if not (w in _UNITS or w in _TENS or w == 'hundred' or w in _SCALES):
            i += 1; continue
        total, cur, last, j, end, dec, step, alt = 0.0, 0.0, None, i, e, '', 1.0, None
        while j < n:
            w2 = ws[j][2]
            if j > i and not _GAP_RE.fullmatch(text[ws[j - 1][1]:ws[j][0]]):
                break
            if w2 in _UNITS:
                v = _UNITS[w2]
                if last in (None, 'hundred', 'scale', 'and') or (last == 'tens' and 1 <= v <= 9):
                    cur += v; last = 'unit'; step = 1.0
                else:
                    break
            elif w2 in _TENS:
                if last in (None, 'hundred', 'scale', 'and'):
                    cur += _TENS[w2]; last = 'tens'; step = 1.0
                else:
                    break
            elif w2 == 'hundred':
                if last is None:
                    cur = 100.0
                elif last in ('unit', 'tens') and 0 < cur < 100:
                    cur *= 100.0
                else:
                    break
                last = 'hundred'; step = 100.0
            elif w2 in _SCALES:
                if last in ('scale', 'and'):
                    break
                total += (cur if last is not None else 1.0) * _SCALES[w2]; cur = 0.0; last = 'scale'; step = _SCALES[w2]
            elif w2 == 'and':
                nx = ws[j + 1][2] if j + 1 < n else ''
                if last in ('hundred', 'scale') and (nx in _UNITS or nx in _TENS or nx in _ORD) and text[ws[j][1]:ws[j + 1][0]].isspace():
                    last = 'and'
                else:
                    break
            elif w2 == 'point' and last in ('unit', 'tens', 'hundred'):
                k, digs = j + 1, ''
                while k < n and ws[k][2] in _UNITS and _UNITS[ws[k][2]] <= 9 and text[ws[k - 1][1]:ws[k][0]].isspace():
                    digs += str(_UNITS[ws[k][2]]); k += 1
                if not digs:
                    break
                dec, end, j, step = digs, ws[k - 1][1], k, 10.0 ** -len(digs)
                if j < n and ws[j][2] in _SCALES and text[ws[j - 1][1]:ws[j][0]].isspace():   # "three point two million"
                    sc = _SCALES[ws[j][2]]
                    total, cur, dec, step, end = (total + cur + float('0.' + dec)) * sc, 0.0, '', step * sc, ws[j][1]
                    j += 1
                break
            elif w2 in _ORD and last in ('tens', 'hundred', 'scale', 'and'):             # "seventy-third", "three hundred and fifth"
                v = _ORD[w2]
                if last == 'tens' and not 1 <= v <= 9:
                    break
                if w2 == 'second' and last != 'and':             # "a forty-second clip" is forty seconds as often as the 42nd
                    alt = total + cur
                cur += v; end = ws[j][1]; j += 1; step = 1.0
                break
            else:
                break
            end = ws[j][1]; j += 1
        val = total + cur + (float('0.' + dec) if dec else 0.0)
        out.append(_tok(text, s, end, (val,) if alt is None else (alt, val), 'word', step))
        i = max(j, i + 1)
    return out


def find_numbers(text):
    """Every number in a text, in digits or in words: [{s, e, raw, vals, kind, step}] in reading order.

    Digits glued to letters on their left ("B2B", "v2", "Q3", "MP4") are names and are left out. vals holds the value
    (two candidates for "3.2M": 3.2 and 3200000, and for "forty-second": 40 and 42; seconds for a clock such as 2:51);
    it is empty for a quantity with no single value ("thousands", "twice", "half", "a third of"), which only a listed
    wording can cover. The possessive of a spelled number is that number: "twelve's" is 12 and the token ends before
    the 's ("one's" stays a word). After a place or asset label a capital B, M, K or T belongs to the name: "Stand 12B"
    is 12 and the token ends before the letter, and so is every item of a list the label opens ("Stands 12B and 14B",
    "Gates 3A, 4B and 5M", "Bays 7K to 9K"); "$12B", "3.5B", "worth 12B" and one figure after a plural ("Units 7M")
    keep the scale."""
    text = text or ''
    dig = _digit_tokens(text)
    toks = dig + _word_tokens(text, [(t['s'], t['e']) for t in dig])
    toks += [_tok(text, m.start(1), m.end(1), (), 'vague') for m in _FRACTION_RE.finditer(text)]
    idiom = [m.span() for m in _ONE_IDIOM.finditer(text)]
    vidiom = [m.span() for m in _VAGUE_IDIOM.finditer(text)]
    keep = []
    for t in toks:
        if t['kind'] == 'word' and t['raw'].lower() == 'one' and any(a <= t['s'] and t['e'] <= b for a, b in idiom):
            continue
        if t['kind'] == 'vague' and any(a <= t['s'] and t['e'] <= b for a, b in vidiom):
            continue
        keep.append(t)
    return sorted(keep, key=lambda t: t['s'])


# ------------------------------------------------------------------------------------------------ absolutes
# The word lists below are the one definition of an absolute for the film. narration_lint.py cannot import from tools/, so
# it holds a copy of ABSOLUTES, ABSOLUTE_IDIOMS and SWEEPING, of find_absolutes() with its `kind` and its guard for a
# figure above one hundred percent, and of _sweeping_extra(); it reads the qa.json switch as sweeping_mode() does, in its
# load_config(). Its selftest and scripts/test_narration_lint.py compare all of them. So a change to one of them here
# needs the same change in narration_lint.py, between the line '# The block below mirrors tools/wording_sheet.py' and
# _sweeping_extra(), and in load_config() for the switch. A pattern may name the word it reports with the group `w`;
# the rest of the pattern is the wording around it that makes the word a claim.
_ABS_NOT_A_VERB = r'(?:the|a|an|our|your|their|his|her|its|this|that|these|those|each|every|all|any|one|me|you|us|them|him|it|last)\b'
_ABS_RIVAL = (r'(?:platform|product|company|vendor|provider|solution|technology|software|database|cloud|bank|airline|airport|operator|'
              r'utility|carrier|retailer|insurer|hospital|manufacturer|organi[sz]ation|business|firm|enterprise|country|city)s?')
ABSOLUTES = (
    # "first" counts where it claims to be ahead of everybody else. As an ordinal ("the first alert") or an adverb
    # ("what do I check first?") it is plain wording and is not counted.
    ('first', r"\b(?:world|industry|market|sector|nation|country)(?:['’]s)?[\s-]+(?P<w>first)\b"),
    ('first', r'\b(?P<w>first)[\s-]+(?:ever\b|of[\s-]+(?:its|a|their)[\s-]+kind\b'
              r'|in\s+(?:the|its|our|their)\s+(?:world|industry|market|sector|region|country|class|category|field)\b)'),
    ('first', r'(?:\bthe\s+|\b(?:is|are|was|were|be|been|being|becomes?|became)\s+|^\s*|[.!?:;]\s+)(?P<w>first)\s+to\s+(?!' + _ABS_NOT_A_VERB + r'|\d)'),
    ('first', r'\b(?P<w>first)(?:\s+[A-Za-z][\w\'’-]*){0,3}?\s+' + _ABS_RIVAL + r'\s+to\s+(?!' + _ABS_NOT_A_VERB + r'|\d)'),
    # "only" counts where it claims to be the one of its kind ("the only platform", "Only Acme ..."). "It only reads"
    # and "only after approval" limit what is said and are not counted.
    ('only', r'\bthe\s+(?P<w>only)\b'), ('only', r'\bone\s+and\s+(?P<w>only)\b'),
    ('only', r'(?:^\s*|[.!?]\s+)(?P<w>only)\s+(?:we\b|our\b|(?-i:[A-Z])[a-z])'),
    ('best', r'\bbest\b'), ('fastest', r'\bfastest\b'),
    ('most', r'\bthe\s+(?P<w>most)\s+(?!recent\b|recently\b|likely\b|part\b|of\b)[a-z]'), ('most', r'\b(?P<w>most)\s+advanced\b'),
    ('guarantee', r'\bguarantee[ds]?\b'),
    ('never', r'\bnever\b'), ('always', r'\balways\b'), ('every', r'\bevery\b'), ('all', r'\ball\b'),
    ('zero', r'\bzero\b'),                                       # not inside a spoken identifier or a decimal: see find_absolutes
    ('instantly', r'\binstant(?:ly|aneous|aneously)?\b'),
    ('in real time', r'\b(?:in\s+)?real[- ]?time\b'),
    ('in seconds', r'\b(?:with)?in\s+seconds\b'),
    ('one hundred percent', r'\b(?:(?:one|a)\s+)?hundred\s+(?:percent|per\s+cent)\b|(?<![\d.,])100\s?(?:%|percent\b|per\s+cent\b)'),
)
# the same words where they claim nothing
ABSOLUTE_IDIOMS = (r'\bat all\b', r'\bafter all\b', r'\ball right\b', r'\babove all\b', r'\ball in all\b', r'\bin all\b', r'\bfirst of all\b',
                   r'\bonce and for all\b', r'\ball[- ](?:day|night|week|month|year|morning|evening)\b',
                   # "all seven systems": the count is the claim, and the count is listed as a number
                   r'\ball\s+(?:\d+|' + '|'.join(w for w in list(_UNITS) + list(_TENS) if w not in ('zero', 'one')) + r')\b',
                   r'\bat best\b', r'\bbest practices?\b', r'\bnext[- ]best\b', r'\binstant[- ]payments?\b')
_ABS_RE = [(w, re.compile(p, re.I)) for w, p in ABSOLUTES]
_ABS_IDIOM_RE = re.compile('|'.join(ABSOLUTE_IDIOMS), re.I)
# An absolute is one of two kinds. A claim to stand above everything else (first, only, best, fastest, most, guarantee,
# zero, instant, one hundred percent) fails the row `absolutes` outside a sourced wording. A sweeping quantifier is
# listed with its line for a person to judge, because it is either a claim about the world or a statement of scope
# the film shows: a warning, unless qa.json says "absolutes": {"sweeping": "fail"}. A sourced wording clears both.
SWEEPING = ('every', 'all', 'never', 'always', 'nobody', 'nothing')
# "nobody" and "nothing" are not in ABSOLUTES (narration_lint.py mirrors that tuple and adds the two words itself, with
# its own copy of this pattern and of _sweeping_extra()); _sweep() adds them to what cover() found, so find_absolutes()
# and cover() read exactly as their mirrors do. sweeping_mode() below has its twin in load_config() of narration_lint.py.
_SWEEPING_EXTRA = re.compile(r'\b(?P<w>nobody|nothing)\b', re.I)
SWEEPING_MODES = ('warn', 'fail')


def sweeping_mode(qa):
    """(mode, problem): how a sweeping quantifier outside a sourced wording is judged. 'warn' unless qa.json says
    "absolutes": {"sweeping": "fail"}. `problem` names a value that is neither, and the mode is then 'warn'."""
    block = qa.get('absolutes') if isinstance(qa, dict) else None
    if block is None:
        return 'warn', None
    if not isinstance(block, dict):
        return 'warn', 'qa.json "absolutes" is not an object: write {"sweeping": "warn"} or {"sweeping": "fail"}'
    v = block.get('sweeping', 'warn')
    if isinstance(v, str) and v.strip().lower() in SWEEPING_MODES:
        return v.strip().lower(), None
    return 'warn', 'qa.json absolutes.sweeping is %s: it is "warn" or "fail"' % json.dumps(v)


def _zero_is_a_digit(text, s, e, toks):
    """Is this "zero" one digit of a longer spoken number ("dock zero nine left", "zero point seven one")?"""
    for k, t in enumerate(toks):
        if t['s'] <= s and e <= t['e']:
            if t['s'] < s or t['e'] > e:
                return True
            before, after = toks[k - 1] if k else None, toks[k + 1] if k + 1 < len(toks) else None
            return bool((before and _GAP_RE.fullmatch(text[before['e']:s])) or (after and _GAP_RE.fullmatch(text[e:after['s']])))
    return False


def find_absolutes(text):
    """[{s, e, word, raw, kind}]: the absolute words of the narration standard, minus the idioms that claim nothing.
    `kind` is 'sweeping' for a quantifier in SWEEPING and 'claim' for every other word."""
    text = text or ''
    idiom = [m.span() for m in _ABS_IDIOM_RE.finditer(text)]
    out, seen, toks = [], set(), None
    for word, rx in _ABS_RE:
        for m in rx.finditer(text):
            s, e = m.span('w') if 'w' in rx.groupindex else m.span()
            if (s, e) in seen or any(a <= s and e <= b for a, b in idiom):
                continue
            if word == 'zero':
                toks = find_numbers(text) if toks is None else toks
                if _zero_is_a_digit(text, s, e, toks):
                    continue
            if word == 'one hundred percent':                    # "two hundred percent" is a figure, not the absolute
                toks = find_numbers(text) if toks is None else toks
                if any(t['s'] < s < t['e'] and t['vals'] and not any(_close(v, 100.0) for v in t['vals']) for t in toks):
                    continue
            seen.add((s, e))
            out.append({'s': s, 'e': e, 'word': word, 'raw': text[s:e], 'kind': 'sweeping' if word in SWEEPING else 'claim'})
    return sorted(out, key=lambda a: a['s'])


def _only_absolutes(text):
    """True for a wording that holds an absolute word and nothing else ("every", "the only", "the first to"). Listed
    with a source it would cover that word wherever the film uses it, so it covers nothing."""
    absl = find_absolutes(text) or find_absolutes(text + ' do')  # "the first to" is a claim once a verb follows
    if not absl:
        return False
    return not [a for a in atomize(text) if a[0] not in ('the', 'a', 'an', 'to') and not any(ab['s'] <= a[1] and a[2] <= ab['e'] for ab in absl)]


# ------------------------------------------------------------------------------------------------ atoms and the ledger
_LETTER = r'(?:(?![%s])[^\W_])' % _CJK                         # a letter or a digit of a script that is written with spaces
_ATOM_RE = re.compile(r"[%s]|%s+(?:['\u2019]%s+)*|[%%$\u20ac\u00a3\u00d7]" % (_CJK, _LETTER, _LETTER))
# a sign and the word that says it are one thing, so neither is an atom: a pound sign in front of 40, "40 pounds" and
# "forty pounds" read alike, as "$40" and "forty dollars" do, and "10x" as "ten times". A word of this set is dropped
# wherever it stands.
_ATOM_DROP = {'percent', '%', '$', '\u20ac', '\u00a3', 'dollars', 'dollar', 'euros', 'euro', 'pounds', 'pound', 'times', 'x', '\u00d7'}
_ATOM_CANON = {'seconds': 's', 'second': 's', 'secs': 's', 'sec': 's', 'milliseconds': 'ms', 'millisecond': 'ms',
               'minutes': 'min', 'minute': 'min', 'mins': 'min', 'hours': 'h', 'hour': 'h', 'hrs': 'h', 'hr': 'h'}
_BARE_UNITS = {'s', 'ms', 'min', 'h', 'day', 'days', 'week', 'weeks', 'month', 'months', 'year', 'years', 'km', 'm', 'cm',
               'mm', 'kg', 'g'}


def atomize(text, toks=None):
    """The text as comparable atoms [(atom, s, e, token index or -1)]: lower-case words, one atom per number
    ('#40' for forty, 40 and 40.0), no punctuation, no percent or currency sign and no word that says one ("percent",
    "dollars", "euros", "pounds"), time units in one spelling, and an abbreviation spelled for the voice ("S Q L") as
    the one word a caption shows ("SQL")."""
    text = text or ''
    toks = find_numbers(text) if toks is None else toks
    out, pos = [], 0

    def one(m):
        w = m.group(0).lower().replace('\u2019', "'")
        w = _ATOM_CANON.get(w, w)
        if w == 'cent' and out and out[-1][0] == 'per' and out[-1][3] == -1:
            out.pop(); return
        if w not in _ATOM_DROP:
            out.append((w, m.start(), m.end(), -1))

    def words(a, b):
        run = []                                                 # capital letters said one by one

        def flush():
            if len(run) >= 2:
                out.append((''.join(m.group(0) for m in run).lower(), run[0].start(), run[-1].end(), -1))
            else:
                for m in run:
                    one(m)
            del run[:]
        for m in _ATOM_RE.finditer(text, a, b):
            g = m.group(0)
            if len(g) == 1 and g.isalpha() and g.isupper():
                if run and text[run[-1].end():m.start()] not in (' ', '.', '. '):
                    flush()
                run.append(m)
            else:
                flush(); one(m)
        flush()
    for ti, t in enumerate(toks):
        words(pos, t['s'])
        out.append(('#' + _fmt(t['vals'][-1]) if t['vals'] else t['raw'].lower(), t['s'], t['e'], ti))
        pos = t['e']
    words(pos, len(text))
    return out


def on_schema(doc):
    """True when claims.json uses any v5.3 key: that is what switches the claims rows on."""
    if not isinstance(doc, dict):
        return False
    if any(k in doc for k in V53_TOP):
        return True
    if any(isinstance(v, dict) and any(k in v for k in V53_VALUE) for v in (doc.get('values') or {}).values()):
        return True
    return any(isinstance(c, dict) and any(k in c for k in V53_ENTRY) for c in doc.get('claims') or [])


def _short(s, n=44):
    s = ' '.join(str(s).split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '\u2026'


def _entry_text(e):
    return str(e.get('text') or '') if isinstance(e, dict) else (e if isinstance(e, str) else '')


def build_ledger(doc, glossary=None, labels=None):
    """claims.json as something a text can be held against.

    spans   wordings that cover what sits inside them: claim phrases, numbers, words, not_claims, glossary names and
            the tag texts of the film.json "labels" object (a tag covers the absolute words in it, never a number)
    values  bare figures that cover an equal number anywhere: every "values" entry (its value, runs and range) and
            every numbers / words entry that is only a figure ("9", "15.2 %", "70 s")"""
    L = {'spans': [], 'values': []}
    doc = doc if isinstance(doc, dict) else {}

    def add(kind, label, text, abs_ok, entry):
        toks = find_numbers(text)
        atoms = [a[0] for a in atomize(text, toks)]
        if not atoms:
            return
        sp = {'kind': kind, 'label': label, 'text': text, 'atoms': atoms, 'abs_ok': abs_ok, 'entry': entry, 'used': 0, 'bare_abs': False}
        if abs_ok and _only_absolutes(text):                     # "every" on its own would cover that word everywhere
            sp['abs_ok'], sp['bare_abs'] = False, True
        L['spans'].append(sp)
        if kind in ('number', 'word') and any(a[0] == '#' for a in atoms) and all(a[0] == '#' or a in _BARE_UNITS for a in atoms):
            for t in toks:
                L['values'] += [(v, label, entry) for v in t['vals']]
    for c in doc.get('claims') or []:
        if isinstance(c, dict) and str(c.get('phrase') or '').strip():
            add('claim', 'claim "%s"' % _short(c['phrase']), str(c['phrase']), bool(str(c.get('source') or '').strip()), c)
    for e in doc.get('numbers') or []:
        if _entry_text(e).strip():
            add('number', 'numbers "%s"' % _short(_entry_text(e)), _entry_text(e), isinstance(e, dict) and bool(e.get('file')), e if isinstance(e, dict) else {})
    for e in doc.get('words') or []:
        if _entry_text(e).strip():
            src = isinstance(e, dict) and bool(str(e.get('source') or '').strip() or e.get('file'))
            add('word', 'words "%s"' % _short(_entry_text(e)), _entry_text(e), src, e if isinstance(e, dict) else {})
    for e in doc.get('not_claims') or []:
        if _entry_text(e).strip():
            add('not_claim', 'not_claims "%s"' % _short(_entry_text(e)), _entry_text(e), False, e if isinstance(e, dict) else {})
    for cid, v in (doc.get('values') or {}).items():
        ent = v if isinstance(v, dict) else {'value': v}
        nums = [(ent.get('value'), 'values.%s' % cid)]
        if isinstance(ent.get('runs'), (int, float)) and not isinstance(ent.get('runs'), bool):
            nums.append((ent['runs'], 'values.%s runs' % cid))
        elif isinstance(ent.get('runs'), list):                  # the runs by name: their count is the figure
            nums.append((len(ent['runs']), 'values.%s runs' % cid))
        if isinstance(ent.get('range'), (list, tuple)):
            nums += [(x, 'values.%s range' % cid) for x in ent['range']]
        for x, label in nums:
            try:
                L['values'].append((float(x), label, ent))
            except (TypeError, ValueError):
                pass
    names = []                                                   # a product name with a number or an absolute word in it is a name
    glossary = glossary if isinstance(glossary, dict) else {}
    for t in glossary.get('terms') if isinstance(glossary.get('terms'), list) else []:
        if isinstance(t, dict):
            names += [t.get('name'), t.get('short'), t.get('say'), t.get('display')]
            names += list(t['after_first']) if isinstance(t.get('after_first'), list) else []
    spoken = glossary.get('spoken')
    if isinstance(spoken, dict):                                 # and so is an abbreviation spelled for the voice ("B two B")
        names += list(spoken.keys()) + list(spoken.values())
    for nm in names:
        if isinstance(nm, str) and nm.strip() and (find_numbers(nm) or find_absolutes(nm)):
            add('glossary', 'glossary name "%s"' % _short(nm), nm, True, {})
    for key, human in LABEL_TEXT if isinstance(labels, dict) else ():   # the film's own tag is a decision of the brief, not a claim
        if isinstance(labels.get(key), str) and labels[key].strip() and find_absolutes(labels[key]):
            add('label', 'the %s' % human, labels[key], True, {})
    return L


_KIND_RANK = {'claim': 0, 'number': 1, 'word': 2, 'glossary': 3, 'not_claim': 4, 'label': 5}


def cover(text, L):
    """Hold one text against the ledger. Returns {toks, abs, atoms, occ}: every number carries `by` (the entry that
    covers it, or None) and every absolute carries `by` (a covering entry that has a source) and `weak` (a covering
    entry without one)."""
    toks = find_numbers(text)
    atoms = atomize(text, toks)
    seq = [a[0] for a in atoms]
    first = {}
    for sp in L['spans']:
        first.setdefault(sp['atoms'][0], []).append(sp)
    occ = []
    for i, a in enumerate(seq):
        for sp in first.get(a, ()):
            n = len(sp['atoms'])
            if seq[i:i + n] == sp['atoms']:
                occ.append((i, i + n - 1, sp)); sp['used'] += 1
    occ.sort(key=lambda o: _KIND_RANK[o[2]['kind']])
    at = {a[3]: i for i, a in enumerate(atoms) if a[3] >= 0}
    for ti, t in enumerate(toks):
        t['by'] = next((sp for a0, a1, sp in occ if a0 <= at[ti] <= a1 and sp['kind'] != 'label'), None)
        if t['by'] is None:
            hit = next(((label, ent) for v in t['vals'] for lv, label, ent in L['values'] if _close(v, lv)), None)
            if hit:
                t['by'] = {'kind': 'value', 'label': hit[0], 'entry': hit[1], 'abs_ok': False}
    absl = find_absolutes(text)
    for ab in absl:
        idx = [i for i, a in enumerate(atoms) if a[1] < ab['e'] and a[2] > ab['s']]
        inside = [sp for a0, a1, sp in occ if idx and a0 <= idx[0] and idx[-1] <= a1]
        ab['by'] = next((sp for sp in inside if sp['abs_ok']), None)
        ab['weak'] = next((sp for sp in inside if not sp['abs_ok'] and sp['kind'] != 'not_claim'), None)
    return {'toks': toks, 'abs': absl, 'atoms': atoms, 'occ': occ}


def _covering(cv, s, e):
    """Ledger wordings whose occurrence in the text contains the characters s..e."""
    A = cv['atoms']
    return [sp for a0, a1, sp in cv['occ'] if A[a0][1] <= s and e <= A[a1][2]]


# ------------------------------------------------------------------------------------------------ script strings
_JS_RE_OK_AFTER = {'return', 'typeof', 'case', 'in', 'of', 'do', 'else', 'void', 'delete', 'throw', 'new', 'instanceof',
                   'yield', 'await'}
_JS_CONTROL = {'if', 'for', 'while', 'switch', 'catch', 'with', 'function'}
_JS_P3 = ('===', '!==', '**=', '<<=', '>>=', '...', '&&=', '||=', '??=')
_JS_P2 = ('=>', '==', '!=', '<=', '>=', '&&', '||', '??', '?.', '++', '--', '+=', '-=', '*=', '/=', '%=', '<<', '>>', '**')
_JS_ESC = {'n': '\n', 't': ' ', 'r': '', 'b': '', 'f': '', 'v': '', '0': '', '\n': ''}
_JS_ID = re.compile(r'[A-Za-z_$][\w$]*')
_JS_NUM = re.compile(r'\d[\w.]*|\.\d[\w.]*')


def _js_string(src, i, quote):
    """Read a quoted string that starts at src[i]. Returns (value, index after the closing quote)."""
    j, n, buf = i + 1, len(src), []
    while j < n and src[j] != quote:
        c = src[j]
        if c == '\\' and j + 1 < n:
            d = src[j + 1]
            if d == 'u' and re.match(r'[0-9a-fA-F]{4}', src[j + 2:j + 6]):
                buf.append(chr(int(src[j + 2:j + 6], 16))); j += 6; continue
            if d == 'x' and re.match(r'[0-9a-fA-F]{2}', src[j + 2:j + 4]):
                buf.append(chr(int(src[j + 2:j + 4], 16))); j += 4; continue
            buf.append(_JS_ESC.get(d, d)); j += 2; continue
        if c == '\n' and quote != '`':
            break                                                # an unterminated string ends with its line
        if quote == '`' and c == '$' and j + 1 < n and src[j + 1] == '{':
            depth, j = 1, j + 2
            while j < n and depth:
                d = src[j]
                if d in '\'"`':
                    j = _js_string(src, j, d)[1]; continue
                depth += (d == '{') - (d == '}'); j += 1
            buf.append('\u2026'); continue                      # what a script computes is not on the sheet
        buf.append(c); j += 1
    return ''.join(buf), min(j + 1, n)


def js_tokens(src, line0=1):
    """A small JavaScript tokenizer: [(kind, value, line)], kind in id | num | str | re | p | cmt."""
    out, i, n, line, prev = [], 0, len(src), line0, None
    while i < n:
        c = src[i]
        if c == '\n':
            line += 1; i += 1; continue
        if c.isspace() or c == '\ufeff':
            i += 1; continue
        two = src[i:i + 2]
        if two == '//':
            j = src.find('\n', i); j = n if j < 0 else j
            out.append(('cmt', src[i:j], line)); i = j; continue
        if two == '/*':
            j = src.find('*/', i + 2); j = n if j < 0 else j + 2
            out.append(('cmt', src[i:j], line)); line += src.count('\n', i, j); i = j; continue
        if c in '\'"`':
            val, j = _js_string(src, i, c)
            out.append(('str', val, line)); prev = ('str', val); line += src.count('\n', i, j); i = j; continue
        if c == '/' and (prev is None or (prev[0] == 'p' and prev[1] not in (')', ']', '}')) or (prev[0] == 'id' and prev[1] in _JS_RE_OK_AFTER)):
            j, cls = i + 1, False
            while j < n and src[j] != '\n':
                d = src[j]
                if d == '\\':
                    j += 2; continue
                if d == '[':
                    cls = True
                elif d == ']':
                    cls = False
                elif d == '/' and not cls:
                    break
                j += 1
            if j < n and src[j] == '/':
                j += 1
                while j < n and src[j].isalpha():
                    j += 1
                out.append(('re', src[i:j], line)); prev = ('re', ''); i = j; continue
        m = _JS_ID.match(src, i)
        if m:
            out.append(('id', m.group(0), line)); prev = ('id', m.group(0)); i = m.end(); continue
        m = _JS_NUM.match(src, i)
        if m:
            out.append(('num', m.group(0), line)); prev = ('num', m.group(0)); i = m.end(); continue
        p = src[i:i + 3] if src[i:i + 3] in _JS_P3 else two if two in _JS_P2 else c
        out.append(('p', p, line)); prev = ('p', p); i += len(p)
    return out


def js_literals(src, line0=1):
    """Every string literal of a script with where it stands: [{value, line, ctx, marked}].

    ctx is one of ('key', name) the value of an object key, ('assign', name) what is assigned to a name or property,
    ('call', name, n) the n-th argument of a call, ('cmp',) one side of a comparison, ('index',) a property name,
    ('none',). An array or a grouping hands its own context to what is inside it. marked = the line carries the
    comment `not on screen`. arr = the literal is an entry of an array; grp = a number shared by the literals of one
    array or one argument list."""
    toks = js_tokens(src, line0)
    marked = set()
    for k, v, ln in toks:
        if k == 'cmt' and 'not on screen' in v.lower():
            marked.update(range(ln, ln + v.count('\n') + 1))
    sig = [t for t in toks if t[0] != 'cmt']
    frames = [{'b': None, 'obj': False, 'key': None, 'assign': None, 'owner': ('none',), 'arg': 0, 'expect': False, 'id': 0}]
    out, opened = [], [0]

    def ctx_of(f):
        if f['b'] == '{' and f['obj'] and f['key'] is not None:
            return ('key', f['key'])
        if f['assign'] is not None:
            return ('assign', f['assign'])
        if f['b'] == '(' and f['owner'][0] == 'call':
            return ('call', f['owner'][1], f['arg'])
        return f['owner'] if f['b'] else ('none',)

    def push(b, owner, obj=False):
        opened[0] += 1
        frames.append({'b': b, 'obj': obj, 'key': None, 'assign': None, 'owner': owner, 'arg': 0, 'expect': obj, 'id': opened[0]})

    CMP = ('===', '!==', '==', '!=')
    for i, (kind, val, line) in enumerate(sig):
        f = frames[-1]
        prev = sig[i - 1] if i else None
        nxt = sig[i + 1] if i + 1 < len(sig) else None
        colon_next = nxt is not None and nxt[0] == 'p' and nxt[1] == ':'
        if kind == 'str':
            if f['b'] == '{' and f['obj'] and f['expect'] and colon_next:
                f['key'] = val; f['expect'] = False; continue          # a quoted key, not a value
            cmp_ = (prev is not None and ((prev[0] == 'p' and prev[1] in CMP) or (prev[0] == 'id' and prev[1] == 'case'))) \
                or (nxt is not None and nxt[0] == 'p' and nxt[1] in CMP)
            out.append({'value': val, 'line': line, 'ctx': ('cmp',) if cmp_ else ctx_of(f), 'marked': line in marked, 'arr': f['b'] == '[',
                        'grp': f['id'] if f['b'] in ('[', '(') else None})
            f['expect'] = False
            continue
        if kind == 'id':
            if f['b'] == '{' and f['obj'] and f['expect'] and colon_next:
                f['key'] = val
            f['expect'] = False
            continue
        if kind != 'p':
            f['expect'] = False
            continue
        if val == '(':
            if prev is not None and prev[0] == 'id' and prev[1] not in _JS_RE_OK_AFTER:
                push('(', ('ctl',) if prev[1] in _JS_CONTROL else ('call', prev[1]))
            else:
                push('(', ctx_of(f))                                    # a grouping: what is inside stands where it stands
        elif val == '[':
            index = prev is not None and (prev[0] in ('str', 'num') or (prev[0] == 'id' and prev[1] not in _JS_RE_OK_AFTER)
                                          or (prev[0] == 'p' and prev[1] in (')', ']')))
            push('[', ('index',) if index else ctx_of(f))
        elif val == '{':
            obj = prev is not None and ((prev[0] == 'p' and prev[1] in ('(', ',', '=', ':', '[', '?', '+', '||', '&&', '??'))
                                        or (prev[0] == 'id' and prev[1] == 'return'))
            push('{', ctx_of(f) if obj else ('none',), obj)
        elif val in (')', ']', '}'):
            if len(frames) > 1:
                frames.pop()
            frames[-1]['expect'] = False
        elif val == ',':
            if f['b'] == '{' and f['obj']:
                f['key'] = None; f['expect'] = True
            elif f['b'] == '(':
                f['arg'] += 1; f['assign'] = None
            elif f['b'] != '[':
                f['assign'] = None
        elif val == ';':
            f['assign'] = None
        elif val in ('=', '+=', '||=', '??='):
            name = prev[1] if prev is not None and prev[0] == 'id' else ''
            if name and i >= 3 and sig[i - 2][1] == '.' and sig[i - 3][1] == 'style':
                name = 'style.' + name
            f['assign'] = name
        if val not in ('{', ','):
            frames[-1]['expect'] = frames[-1]['expect'] if val in ('(', '[') else False
    return out


# a literal in one of these places is never drawn
_NON_DISPLAY_CALLS = set(
    '$ $$ wt tok require querySelector querySelectorAll getElementById getElementsByClassName getElementsByTagName '
    'getPropertyValue setProperty removeProperty createElement createElementNS setAttribute setAttributeNS getAttribute '
    'removeAttribute hasAttribute addEventListener removeEventListener add remove toggle contains includes startsWith '
    'endsWith indexOf lastIndexOf split join replace replaceAll match matchAll test search matches closest has get set '
    'delete load preload imageFor block resolve offset getContext addColorStop mk svg fetch open setItem getItem padStart '
    'padEnd localeCompare toLocaleString log warn error info debug assert ok Error TypeError RangeError SyntaxError '
    'define registerPlugin use install'.split())
_NON_DISPLAY_KEYS = set(
    'id ids kind clip clips phase phases cue cues sync ease easing variant mode exit enter fate type anchor build bg '
    'background backgroundcolor color colour colors colours fill stroke font fontfamily family face src href url file path '
    'still class classname cls sel selector el host target wallpaper bezel key claim claims look grade lut shader seam '
    'axis dir direction align textalign pos position origin transformorigin format locale blend mixblendmode ref refs '
    'transform filter opacity visibility display overflow width height minwidth maxwidth minheight maxheight left top '
    'right bottom inset margin padding border borderradius borderleft zindex csstext style cursor pointerevents '
    'whitespace lineheight letterspacing fontsize fontweight texttransform boxshadow textshadow clippath mask transition '
    'animation d points viewbox lang voice provider model profile engine codec preset skin scene output event events '
    'role context forbidden references spec allow_push reason why doc allow_doc comment description desc shows run '
    'surface words word x y z w h dx dy cx cy r rx ry x1 y1 x2 y2 size gap flex order scale rotate rotation alpha offset '
    'radius rgb rgba tint fillstyle strokestyle shadowcolor linewidth xpercent ypercent'.split())
_DISPLAY_KEY_RE = re.compile(r'(?:title|subtitle|caption|label|text|kicker|heading|headline|badge|chip|legend|question|'
                             r'answer|reply|tagline|disclaimer|stat|figure|metric|amount|prefix|suffix|unit|print|tag|sub|'
                             r'big|kpi|value|number|count)s?$')
_DOM_TEXT = {'textcontent', 'innertext', 'innerhtml', 'nodevalue'}
_FIGURE_UNIT_RE = re.compile(r'[~<>\u2264\u2265+\-\u2212]?(?:\d{1,3}:[0-5]\d(?::[0-5]\d)?|[$\u20ac\u00a3]\s?\d[\d,]*(?:\.\d+)?\s?(?:bn|[kKmMbBT])?'
                             r'|\d[\d,]*(?:\.\d+)?\s?%|\d+(?:\.\d+)?\s?(?:ms|s|min|h))\+?')
_FIGURE_ONLY_RE = re.compile(r'[~<>\u2264\u2265+\-\u2212]?[$\u20ac\u00a3]?\d[\d,]*(?:\.\d+)?\s?(?:%|[kKMBT]|bn|x|\u00d7|s|ms|min|h|pp)?\+?')
_CSS_WORDS = set(
    'auto none solid dashed dotted ease ease-in ease-out ease-in-out linear infinite center left right top bottom inset '
    'normal bold italic both forwards backwards alternate round butt square opacity transform all color background width '
    'height visible hidden absolute relative fixed block inline flex grid nowrap wrap row column transparent currentColor '
    'inherit initial unset uppercase lowercase capitalize pointer default middle start end baseline stretch cover contain '
    'repeat no-repeat x y z'.split())
_CSS_NUM = re.compile(r'-?(?:\d+\.?\d*|\.\d+)(?:%|px|s|ms|em|rem|deg|fr)?')
_CODE_RE = re.compile(
    r'\d(?:px|em|rem|vh|vw|vmin|vmax|deg|rad|turn|fr|cqw|cqh|pt)\b'      # a CSS length
    r'|[{};=\\<>]|&&|\|\||://'                                           # code, markup left over, a URL
    r'|[A-Za-z_$][\w$-]*\('                                              # a call: rgba(, translate(, back.out(
    r'|(?:^|\s)--[\w-]'                                                  # a CSS variable or a command-line flag
    r'|\.(?:js|css|json|html?|png|jpe?g|webp|gif|svg|mp4|webm|mp3|wav|woff2?|ttf|otf|py|md|srt|vtt|ass)\b'
    r'|(?:^|[\s,])(?:sans-serif|serif|monospace|system-ui)\s*$')
_SELECTOR_RE = re.compile(r'\s*(?:[#.][A-Za-z_]|\[|\.\.?/|/\w|@\w|>|\*)')
_CSS_DECL_RE = re.compile(r'\s*([a-z]+(?:-[a-z]+)*)\s*:\s*(?:([-.\d])|#|var\(|none\b|auto\b|inherit\b|transparent\b)')
# "left: 50%" is a declaration; "late: 12" and "west: 412" are labels. A number after the colon is CSS only for a known property.
_CSS_PROPS = set(
    'left top right bottom width height min-width max-width min-height max-height opacity color background background-color font '
    'font-size font-weight font-family line-height letter-spacing word-spacing margin margin-left margin-right margin-top '
    'margin-bottom padding padding-left padding-right padding-top padding-bottom border border-width border-radius border-left '
    'border-right border-top border-bottom outline outline-width outline-offset transform transform-origin transition animation '
    'display position z-index order overflow visibility filter backdrop-filter fill fill-opacity stroke stroke-width stroke-opacity '
    'stroke-dasharray stroke-dashoffset gap row-gap column-gap columns flex flex-grow flex-shrink flex-basis grid grid-column '
    'grid-row inset cursor content box-shadow text-shadow text-align text-indent text-transform white-space clip-path mask '
    'pointer-events will-change scale rotate translate zoom aspect-ratio perspective tab-size x y z r rx ry cx cy dx dy x1 y1 x2 y2 '
    'delay duration stagger repeat'.split())
_ENTITY_RE = re.compile(r'&(?:[A-Za-z][A-Za-z0-9]{1,30}|#\d{1,7}|#[xX][0-9A-Fa-f]{1,6});')
_CMP_FIGURE_RE = re.compile(r'[<>]=?\s*(?=[$€£]?\d)')    # "< 2 min", ">90%": a comparison sign in front of a figure is wording
_ARROW_RE = re.compile(r'\s->\s')                               # "Notebook -> answer"
_PATH_DATA_RE = re.compile(r'\s*(?:[MmLlHhVvCcSsQqTtAa]\s*-?\.?\d[\d\s,.\-eE]*|[Zz]\s*)+$')   # SVG path data: a letter, then numbers
_EASE_RE = re.compile(r'(?:power[1-4]|sine|expo|circ|back|elastic|bounce|none|linear)(?:\.(?:in|out|inOut))?$')
_TAG_RE = re.compile(r'</?[A-Za-z][^<>]*>')
_PHRASING = {'b', 'i', 'em', 'strong', 'u', 'small', 'sub', 'sup', 'mark', 's', 'abbr', 'cite', 'q', 'var', 'kbd', 'code'}
_NOT_TEXT = {'use strict'}


def looks_like_code(s):
    """True for a string that is CSS, a selector, a path, markup or script rather than words for a viewer."""
    s = _ARROW_RE.sub(' ', _CMP_FIGURE_RE.sub(' ', s))
    if 0 < s.count(';') <= 2 and not re.search(r'[:={}()]|;\S|;\s*$', s):   # "Fictional company; synthetic data" is a sentence;
        s = s.replace(';', ',')                                              # "varying vec2 vUv; uniform float uT;" is not
    decl = _CSS_DECL_RE.match(s)
    if _CODE_RE.search(s) or _SELECTOR_RE.match(s) or _EASE_RE.fullmatch(s.strip()) or (decl and (decl.group(2) is None or decl.group(1) in _CSS_PROPS)):
        return True
    parts = s.split()
    if parts and all(p in _CSS_WORDS or _CSS_NUM.fullmatch(p.rstrip(',')) for p in parts) and (len(parts) > 1 or parts[0] in _CSS_WORDS):
        return True                                              # '0 0', '50% 50%', '0.3s ease', 'opacity 0.3s ease'
    if len(parts) > 1 and all(re.fullmatch(r'[a-z][A-Za-z0-9_-]*', p) for p in parts) and any(re.search(r'[a-z][A-Z]|_', p) for p in parts):
        return True                                              # a list of class names: 'hbRow done'
    if not re.search(r'[A-Za-z]{2}', s) and re.search(r'(?:^|[\s\d])[MmLlHhVvCcSsQqTtAaZz]-(?:[\s\d.]|$)', s):
        return True                                              # a piece of SVG path data: '0 v-'
    return bool(_PATH_DATA_RE.match(s))


def _ctx_name(ctx):
    return ctx[1] if len(ctx) > 1 else ''


def _dead_context(ctx, marked=False):
    """True where a literal is never drawn: a comparison, a lookup, a control test, a style, an id, a line marked `not on screen`."""
    if marked or ctx[0] in ('cmp', 'index', 'ctl'):
        return True
    name = _ctx_name(ctx)
    low = name.lower()
    if ctx[0] == 'call' and name in _NON_DISPLAY_CALLS:
        return True
    return ctx[0] in ('key', 'assign') and (low in _NON_DISPLAY_KEYS or low.rstrip('s') in _NON_DISPLAY_KEYS or low.startswith('style.'))


def _one_word(value, ctx, marked=False):
    """The text of a one-word literal that may be drawn although nothing says so ("RECREATED" under a key the reader does
    not know), or None. The label and term checks read these; the number and absolute checks do not."""
    text = ' '.join(value.split())
    if _dead_context(ctx, marked) or not re.search(r'[^\W\d_]', text) or text in _NOT_TEXT or _TAG_RE.search(value) or looks_like_code(text):
        return None
    return text


def _plain(value):
    """A literal with its character references read as a browser reads them ("&nbsp;", "&middot;")."""
    return html.unescape(value) if '&' in value and _ENTITY_RE.search(value) else value


def _display_pieces(value, ctx, marked=False, in_array=False, beside_prose=0):
    """The pieces of one literal that a viewer would read: [] when the literal is code, a lookup or a comparison.
    beside_prose: 1 = the literal stands in a list or a call that also holds a sentence, 2 = most of that list is sentences."""
    if _dead_context(ctx, marked):
        return []
    low = _ctx_name(ctx).lower()
    value = _plain(value)
    text = ' '.join(value.split())
    if not _HAS_TEXT.search(text) or text in _NOT_TEXT:
        return []
    if _TAG_RE.search(value):                                    # markup in a string: its text is what is drawn
        return [p for p in (' '.join(x.split()) for x in _TAG_RE.sub(_tag_break, value).split('\n'))
                if _HAS_TEXT.search(p) and not looks_like_code(p)]
    if looks_like_code(text):
        return []
    if len([w for w in text.split() if _HAS_TEXT.search(w)]) >= 2 or re.search('[%s]{2}' % _CJK, text):
        return [text]
    # one word is drawn only where the name says so: a label-like key, or the text of an element
    if ctx[0] in ('key', 'assign') and (_DISPLAY_KEY_RE.search(low) or (low in _DOM_TEXT and not in_array)):
        return [text]
    if in_array and _FIGURE_ONLY_RE.fullmatch(text):             # a table cell that holds only a figure
        return [text]
    if in_array and (beside_prose == 2 or (beside_prose and not text[:1].islower())):
        return [text]                                            # a one-word entry of a list of sentences; a capitalised word beside a sentence.
                                                                 # 'ro' in ['ro', 'Repair orders'] is an id and is not read
    if (in_array or ctx[0] in ('key', 'assign')) and _FIGURE_UNIT_RE.fullmatch(text):
        return [text]                                            # a clock, a sum of money, a percent or a duration says what it is
    if beside_prose and ctx[0] == 'call' and (_FIGURE_ONLY_RE.fullmatch(text) or _FIGURE_UNIT_RE.fullmatch(text)):
        return [text]                                            # a figure handed over beside its label: kpi('412', 'late orders')
    return []


def _tag_break(m):
    """What a tag does to the sentence around it: emphasis stays inside it, a line break is a space, anything else ends it."""
    tag = re.match(r'</?\s*([A-Za-z0-9]+)', m.group(0)).group(1).lower()
    return '' if tag in _PHRASING else ' ' if tag in ('br', 'wbr') else '\n'


class _SceneHTML(HTMLParser):
    """Text, inline scripts, style blocks and script sources of a scene file, each with its line. Text that only an
    emphasis tag or a line break divides is one string: "Checked <b>3</b> regions" is read as a viewer reads it."""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.texts, self.scripts, self.styles, self.srcs = [], [], [], []
        self._in, self._buf, self._line, self._skip, self._run, self._run_line = None, [], 1, 0, [], 0

    def _flush(self):
        text = ' '.join(''.join(self._run).split())
        if _HAS_TEXT.search(text):
            self.texts.append((text, self._run_line))
        self._run = []

    def handle_starttag(self, tag, attrs):
        if tag in _PHRASING:
            return
        if tag in ('br', 'wbr'):
            self._run.append(' '); return
        self._flush()
        if tag == 'script':
            src = dict(attrs).get('src')
            if src:
                self.srcs.append(src)
            self._in, self._buf, self._line = 'script', [], self.getpos()[0]
        elif tag == 'style':
            self._in, self._buf, self._line = 'style', [], self.getpos()[0]
        elif tag == 'link':
            a = dict(attrs)
            if 'stylesheet' in str(a.get('rel') or '').lower() and a.get('href'):
                self.srcs.append(a['href'])                      # a style sheet can draw text too (content:)
        elif tag in ('head', 'title', 'template', 'noscript'):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in _PHRASING or tag in ('br', 'wbr'):
            return
        self._flush()
        if tag in ('script', 'style') and self._in == tag:
            (self.scripts if tag == 'script' else self.styles).append((''.join(self._buf), self._line))
            self._in = None
        elif tag in ('head', 'title', 'template', 'noscript') and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._in:
            if not self._buf:
                self._line = self.getpos()[0]
            self._buf.append(data)
        elif not self._skip:
            if data.strip() and not ''.join(self._run).strip():   # the line of the first word, not of the tag before it
                self._run_line = self.getpos()[0] + data.count('\n', 0, len(data) - len(data.lstrip()))
            self._run.append(data)

    def close(self):
        HTMLParser.close(self)
        self._flush()


def _css_content(css, line0):
    """The strings a style sheet draws through `content:` (comments keep their line breaks, so lines stay true)."""
    css = re.sub(r'/\*.*?\*/', lambda k: '\n' * k.group(0).count('\n'), css, flags=re.S)
    out = []
    for m in re.finditer(r'content\s*:\s*([\'"])((?:(?!\1).)*)\1', css):
        if _HAS_TEXT.search(m.group(2)) and '\\' not in m.group(2):
            out.append((' '.join(m.group(2).split()), line0 + css.count('\n', 0, m.start())))
    return out


def _read(path):
    with open(path, encoding='utf-8-sig', errors='replace') as fh:
        return fh.read()


def _read_cited(path):
    """The text of a file a numbers entry cites. Such a file is captured outside the film, and on Windows a redirect
    in PowerShell 5.1 writes it as UTF-16 with a byte order mark: a file that opens with that mark is read as UTF-16,
    any other as UTF-8. The project's own files are read as UTF-8 only (_read), as everywhere else in the kit."""
    with open(path, 'rb') as fh:
        head = fh.read(2)
    enc = 'utf-16' if head in (bytes((0xFF, 0xFE)), bytes((0xFE, 0xFF))) else 'utf-8-sig'
    with open(path, encoding=enc, errors='replace') as fh:
        return fh.read()


def _read_json(path):
    try:
        return json.loads(_read(path)), None
    except OSError as e:
        return None, 'cannot be read (%s)' % e.__class__.__name__
    except ValueError as e:
        return None, 'is not valid JSON (%s)' % str(e)[:60]


def strings_of_file(path):
    """(display, every, srcs, loose, marked) for one authored file.

    display  [(text, line, via)]  what a viewer would read: via html | script | css | json
    every    [(text, line)]       every text node and every literal that stands where text can be drawn (label tags are
                                  looked up here; a comparison, a lookup, an id and a marked line are left out)
    srcs     the scripts and style sheets an HTML file loads
    loose    [(text, line)]       one-word literals that may be drawn although no key says so
    marked   [(text, line)]       what a `not on screen` comment took off the sheet"""
    return _strings_of(_read(path), os.path.splitext(path)[1].lower())


def _strings_of(src, ext):
    """strings_of_file() for a source text and its file extension."""
    display, every, srcs, loose, marked = [], [], [], [], []

    def script(code, line0):
        lits = js_literals(code, line0)
        first = [_display_pieces(l['value'], l['ctx'], l['marked'], l['arr']) for l in lits]
        size, sentences = {}, {}                                 # per array or argument list: its literals, and how many are sentences
        for l, got in zip(lits, first):
            if l['grp'] is not None:
                size[l['grp']] = size.get(l['grp'], 0) + 1
                sentences[l['grp']] = sentences.get(l['grp'], 0) + (1 if any(' ' in p for p in got) else 0)
        for lit, got in zip(lits, first):
            n = sentences.get(lit['grp'], 0)
            beside = 0 if not n else 2 if 2 * n > size[lit['grp']] else 1
            if lit['marked']:
                marked.extend((p, lit['line']) for p in _display_pieces(lit['value'], lit['ctx'], False, lit['arr'], beside))
                continue
            if _dead_context(lit['ctx']):
                continue
            every.append((' '.join(_TAG_RE.sub(' ', _plain(lit['value'])).split()), lit['line']))
            pieces = got or _display_pieces(lit['value'], lit['ctx'], False, lit['arr'], beside)
            for piece in pieces:
                display.append((piece, lit['line'], 'script'))
            if not pieces and _one_word(lit['value'], lit['ctx']):
                loose.append((_one_word(lit['value'], lit['ctx']), lit['line']))
    if ext in ('.html', '.htm'):
        P = _SceneHTML()
        P.feed(src); P.close()
        srcs = P.srcs
        for text, line in P.texts:
            every.append((text, line)); display.append((text, line, 'html'))
        for css, line0 in P.styles:
            for text, line in _css_content(css, line0):
                every.append((text, line)); display.append((text, line, 'css'))
        for code, line0 in P.scripts:
            script(code, line0)
    elif ext in ('.js', '.mjs'):
        script(src, 1)
    elif ext == '.css':
        for text, line in _css_content(src, 1):
            every.append((text, line)); display.append((text, line, 'css'))
    elif ext == '.json':
        try:
            doc = json.loads(src)
        except ValueError:
            doc = None
        if doc is not None and not _is_captions_config(doc):      # a captions config is read as captions, not as a scene

            def walk(node, key, arr=False):
                if isinstance(node, dict):
                    for k, v in node.items():
                        if not str(k).startswith('_'):
                            walk(v, str(k))
                elif isinstance(node, list):
                    for v in node:
                        walk(v, key, True)
                elif isinstance(node, str) and not _dead_context(('key', key)):
                    every.append((' '.join(node.split()), 0))
                    pieces = _display_pieces(node, ('key', key), False, arr)
                    for piece in pieces:
                        display.append((piece, 0, 'json'))
                    if not pieces and _one_word(node, ('key', key)):
                        loose.append((_one_word(node, ('key', key)), 0))
            walk(doc, '')
    display.sort(key=lambda r: r[1]); every.sort(key=lambda r: r[1])
    return display, every, srcs, loose, marked


def _is_captions_config(doc):
    return isinstance(doc, dict) and ('overrides' in doc or 'grouping' in doc) and any(k in doc for k in ('style', 'mode', 'phases'))


def _count_key_true(path, key):
    """How many times the scripts of a file set `key: true` (a comment or a string does not count)."""
    src = _read(path)
    codes = [src]
    if os.path.splitext(path)[1].lower() in ('.html', '.htm'):
        P = _SceneHTML()
        P.feed(src); P.close()
        codes = [c for c, _ in P.scripts]
    n = 0
    for code in codes:
        sig = [t for t in js_tokens(code) if t[0] != 'cmt']
        n += sum(1 for i in range(len(sig) - 2) if sig[i][0] in ('id', 'str') and sig[i][1] == key
                 and sig[i + 1][:2] == ('p', ':') and sig[i + 2][:2] == ('id', 'true'))
    return n


# ------------------------------------------------------------------------------------------------ project sources
def load_context(project, ctx=None):
    """film.json, qa.json, claims.json and the glossary of a project (or what a gate's ctx already holds)."""
    ctx = ctx or {}
    project = os.path.abspath(project)
    errors = {}

    def config(name):                                            # a config file that is there and cannot be used is said, not passed over
        if isinstance(ctx.get('cfg' if name == 'film.json' else 'qa'), dict):
            return ctx['cfg' if name == 'film.json' else 'qa']
        path = os.path.join(project, name)
        if not os.path.exists(path):
            return {}
        doc, err = _read_json(path)
        if err is None and not isinstance(doc, dict):
            err = 'is not a JSON object'
        if err:
            errors[name] = '%s %s' % (name, err)
        return doc if isinstance(doc, dict) else {}
    cfg, qa = config('film.json'), config('qa.json')
    C = {'project': project, 'cfg': cfg, 'qa': qa, 'name': str(ctx.get('name') or cfg.get('name') or 'film'), 'ctx': ctx, 'config_errors': errors}
    C['claims_path'] = ctx.get('claims_json') or os.path.join(project, qa['claims'] if isinstance(qa.get('claims'), str) and qa['claims'].strip() else 'claims.json')
    C['claims'], C['claims_error'] = (None, None)
    if os.path.exists(C['claims_path']):
        C['claims'], C['claims_error'] = _read_json(C['claims_path'])
        if C['claims'] is not None and not isinstance(C['claims'], dict):
            C['claims'], C['claims_error'] = None, 'is not a JSON object'
        for key, typ in (('claims', list), ('values', dict), ('numbers', list), ('words', list), ('not_claims', list)):
            if C['claims'] is not None and C['claims'].get(key) is not None and not isinstance(C['claims'][key], typ):
                C['claims'], C['claims_error'] = None, 'has a "%s" that is not %s' % (key, 'an object' if typ is dict else 'a list')
    C['configured'] = on_schema(C['claims'])
    g = cfg.get('glossary')
    C['glossary_set'] = isinstance(g, str) and bool(g.strip())
    gp = os.path.join(project, g if C['glossary_set'] else 'glossary.json')
    C['glossary_path'], C['glossary'], C['glossary_error'] = gp, None, None
    if os.path.exists(gp):
        C['glossary'], C['glossary_error'] = _read_json(gp)
        if C['glossary'] is not None and not isinstance(C['glossary'], dict):
            C['glossary'], C['glossary_error'] = None, 'is not a JSON object'
        for key, typ in (('terms', list), ('retired', list), ('spoken', dict)):
            if C['glossary'] is not None and C['glossary'].get(key) is not None and not isinstance(C['glossary'][key], typ):
                C['glossary'], C['glossary_error'] = None, 'has a "%s" that is not %s' % (key, 'an object' if typ is dict else 'a list')
    elif C['glossary_set']:
        C['glossary_error'] = 'not found'
    return C


def load_vo(project):
    """vo_script.py as a module, loaded by path. No .pyc is left behind. Returns (module or None, note)."""
    path = os.path.join(project, 'vo_script.py')
    if not os.path.exists(path):
        return None, 'no vo_script.py'
    loaded = sys.modules.get('vo_script')                        # qa_film.py has it already: do not run the script twice
    if loaded is not None and os.path.normcase(os.path.abspath(getattr(loaded, '__file__', None) or '')) == os.path.normcase(os.path.abspath(path)):
        return loaded, ''
    keep, added, out = sys.dont_write_bytecode, project not in sys.path, sys.stdout
    sys.dont_write_bytecode = True
    if added:
        sys.path.insert(0, project)
    try:
        spec = importlib.util.spec_from_file_location('_wording_sheet_vo_script', path)
        mod = importlib.util.module_from_spec(spec)
        sys.stdout = sys.stderr                                  # what the script prints must not end up in the --json output
        spec.loader.exec_module(mod)
        return mod, ''
    except (Exception, SystemExit) as e:                         # the script is the author's code: report, never crash
        return None, 'vo_script.py could not be loaded (%s: %s)' % (type(e).__name__, str(e)[:80])
    finally:
        sys.dont_write_bytecode, sys.stdout = keep, out
        if added and project in sys.path:
            sys.path.remove(project)


_SENT_SPLIT = re.compile(r'(?<=[.!?\u2026])["\'\u201d\u2019)\]]*\s+(?=["\'\u201c\u2018(\[]?[A-Z0-9])')


def split_sentences(text):
    """[(start, end)] of the sentences of a spoken line."""
    out, pos = [], 0
    for m in _SENT_SPLIT.finditer(text):
        out.append((pos, m.start())); pos = m.end()
    if text[pos:].strip():
        out.append((pos, len(text)))
    return out


def _windows(text, sents, start, dur, words):
    """Film time of each sentence of a phase, from the word marks when they exist: [(t0, t1, approx)]."""
    if start is None:
        return [None] * len(sents)
    marks = [w for w in (words or []) if isinstance(w, dict) and isinstance(w.get('t'), (int, float))]
    ntext = len(text.split())
    if not marks or not ntext:
        return [(round(start, 2), round(start + (dur or 0.0), 2), len(sents) > 1)] * len(sents)
    out, done = [], 0
    for a, b in sents:
        k = len(text[a:b].split())
        i0 = done if len(marks) == ntext else int(round(done * len(marks) / float(ntext)))
        i1 = done + k if len(marks) == ntext else int(round((done + k) * len(marks) / float(ntext)))
        i0, i1 = min(i0, len(marks) - 1), min(max(i1, i0 + 1), len(marks))
        t1 = marks[i1]['t'] if i1 < len(marks) else (dur if dur is not None else marks[-1]['t'])
        out.append((round(start + marks[i0]['t'], 2), round(start + t1, 2), len(marks) != ntext))
        done += k
    return out


def _srt_cues(path):
    cues = []
    for block in re.split(r'\r?\n\s*\r?\n', _read(path)):
        m = re.search(r'(\d\d):(\d\d):(\d\d)[,.](\d\d\d)\s*-->\s*(\d\d):(\d\d):(\d\d)[,.](\d\d\d)[^\n]*\n(.*)', block, re.S)
        if m:
            g = [int(x) for x in m.groups()[:8]]
            text = ' '.join(re.sub(r'<[^>]+>|\{\\[^}]*\}', ' ', m.group(9)).split())
            if text:
                cues.append((g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000.0, g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000.0, text))
    return cues


def _rel(path, project):
    try:
        return os.path.relpath(path, project).replace('\\', '/')
    except ValueError:                                           # a file on another drive has no path relative to the project
        return str(path).replace('\\', '/')


def authored_files(C):
    """(files, missing): the scene file, the shots file, qa.json "authored" and the scene's own local scripts and style sheets."""
    project, cfg, qa, ctx = C['project'], C['cfg'], C['qa'], C['ctx']
    scene = str(ctx.get('scene_html') or os.path.join(project, str(cfg.get('scene') or 'scenes/film.html'))).split('?')[0]
    shots = ctx.get('shots_js') or os.path.join(project, 'scenes', 'shots.js')
    listed = [os.path.join(project, a) for a in (qa.get('authored') if isinstance(qa.get('authored'), list) else []) if isinstance(a, str) and a.strip()]
    files, missing, seen = [], [], set()

    def add(p):
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen and os.path.isfile(p):
            seen.add(key); files.append(os.path.abspath(p))
    for p in [scene, shots] + listed:
        if p:
            add(p)
    missing = [_rel(p, project) for p in listed if not os.path.isfile(p)]
    if scene and os.path.isfile(scene):                          # a partial the scene loads carries text too
        sdir = os.path.dirname(os.path.abspath(scene))
        try:
            srcs = strings_of_file(scene)[2]
        except Exception:
            srcs = []
        for s in srcs:
            s = s.split('?')[0]
            base = os.path.basename(s)
            if re.match(r'(?:[a-z]+:)?//', s) or s.startswith('..') or 'node_modules' in s or re.match(r'(?:.*/)?lib/', s):
                continue
            if base.endswith('_data.js') or base.startswith('timing_') or base.endswith('.min.js') or base == 'clips.js':
                continue
            add(os.path.join(sdir, s))
    return files, missing


def _sources(project, ctx=None, scenes=None, C=None):
    """Everything the checks read. rows is what collect() returns."""
    C = C or load_context(project, ctx)
    project, cfg, ctx = C['project'], C['cfg'], C['ctx']
    S = {'rows': [], 'unit_text': {}, 'unit_kind': {}, 'twin': {}, 'every': {}, 'skin': [], 'files': [], 'missing': [], 'notes': [],
         'warns': [], 'vo_error': None, 'phases': [], 'C': C, 'loose': [], 'marked': []}

    def unit(uid, kind, text, twin=None):
        S['unit_text'][uid] = text; S['unit_kind'][uid] = kind
        if twin:
            S['twin'][uid] = twin                                # the spoken line a caption stands for ('*' = the whole narration)

    def line_of(phase):                                          # the narration unit of a phase named in a captions file
        return next(('n:%s/%s' % (sc, ph['name']) for sc, ph in plist if str(ph['name']) == str(phase)), None)

    # ---- narration
    mod, note = load_vo(project)
    plist = []
    if mod is not None:
        SC, PL = getattr(mod, 'SCENES', None) or {}, getattr(mod, 'PLACED', None) or {}
        if not isinstance(SC, dict) or not isinstance(PL, dict):
            S['vo_error'] = 'vo_script.py: %s is not a dictionary' % ('SCENES' if not isinstance(SC, dict) else 'PLACED')
            SC, PL = SC if isinstance(SC, dict) else {}, PL if isinstance(PL, dict) else {}
        pick = list(scenes) if scenes else ([C['name']] if C['name'] in SC else list(SC) + [k for k in PL if k not in SC])
        for sc in pick:
            spec = SC.get(sc) if sc in SC else PL.get(sc)
            if not isinstance(spec, dict):
                S['warns'].append('scene "%s" is not in vo_script.py' % sc); continue
            phases = spec.get('phases') or spec.get('beats') or []
            for ph in phases if isinstance(phases, (list, tuple)) else []:
                if isinstance(ph, dict) and ph.get('name') is not None:
                    plist.append((sc, ph))
    elif isinstance(ctx.get('phases'), list):                    # the gate's own list when the script cannot be loaded
        plist = [(C['name'], ph) for ph in ctx['phases'] if isinstance(ph, dict) and ph.get('name') is not None]
        S['notes'].append(note + '; narration read from the gate context')
    elif ctx.get('script'):
        plist = [(C['name'], {'name': 'script', 'voice': '', 'text': ctx['script']})]
        S['notes'].append(note + '; narration read as one block from the gate context')
    else:
        S['vo_error'] = note
    many = len({sc for sc, _ in plist}) > 1
    timing = {}
    for sc in {sc for sc, _ in plist}:
        ph = ctx.get('vo_phases') if sc == C['name'] and ctx.get('vo_phases') else _read_json(os.path.join(project, 'vo', '%s_phases.json' % sc))[0]
        wd = ctx.get('words') if sc == C['name'] and ctx.get('words') else _read_json(os.path.join(project, 'vo', '%s_words.json' % sc))[0]
        timing[sc] = ({p.get('name'): p for p in (ph or {}).get('phases', []) if isinstance(p, dict)} if isinstance(ph, dict) else {},
                      wd if isinstance(wd, dict) else {})
    for sc, ph in plist:
        text = ' '.join(str(ph.get('text') or '').split())
        name = str(ph['name'])
        uid = 'n:%s/%s' % (sc, name)
        tp = timing[sc][0].get(ph['name']) or {}
        start = tp.get('start') if isinstance(tp.get('start'), (int, float)) else (ph.get('at') if isinstance(ph.get('at'), (int, float)) else None)
        dur = tp.get('dur') if isinstance(tp.get('dur'), (int, float)) else None
        if start is not None and dur is None and not tp:
            start = None                                         # a planned offset is not a measured time
        info = {'scene': sc, 'phase': name, 'voice': str(ph.get('voice') or ''), 'text': text, 'draft': bool(ph.get('draft')),
                'from_take': ph.get('from_take') or None, 'window': [round(start, 2), round(start + dur, 2)] if start is not None and dur is not None else None}
        S['phases'].append(info)
        if not text:
            continue
        unit(uid, 'narration', text)
        sents = split_sentences(text)
        wins = _windows(text, sents, start, dur, timing[sc][1].get(ph['name']))
        for k, (a, b) in enumerate(sents):
            w = wins[k]
            S['rows'].append({'id': '%s#%d' % (uid, k + 1), 'kind': 'narration', 'text': text[a:b], 'file': 'vo_script.py', 'line': None,
                              'window': [w[0], w[1]] if w else None, 'approx': bool(w and w[2]), 'unit': uid, 'off': [a, b],
                              'scene': sc, 'phase': name, 'voice': info['voice'], 'sentence': k + 1, 'draft': info['draft'],
                              'from_take': info['from_take'], 'where': ('%s/' % sc if many else '') + '%s#%d' % (name, k + 1)})
        cap = ph.get('caption')
        if isinstance(cap, str) and ' '.join(cap.split()) and ' '.join(cap.split()) != text:
            cid = 'c:%s/%s' % (sc, name)
            cap = ' '.join(cap.split())
            unit(cid, 'caption', cap, uid)
            S['rows'].append({'id': cid, 'kind': 'caption', 'text': cap, 'file': 'vo_script.py', 'line': None, 'window': info['window'],
                              'unit': cid, 'off': [0, len(cap)], 'scene': sc, 'phase': name, 'where': 'caption of %s' % name})

    # ---- captions: display overrides, hand overrides, the delivered sidecar
    caps = cfg.get('captions') if isinstance(cfg.get('captions'), dict) else {}
    cpath = os.path.join(project, str(caps.get('config') or 'scenes/captions.json'))
    if os.path.isfile(cpath):
        doc, err = _read_json(cpath)
        if err:
            S['warns'].append('%s %s' % (_rel(cpath, project), err))
        for n, o in enumerate((doc or {}).get('overrides') or [] if isinstance(doc, dict) else []):
            if isinstance(o, dict) and isinstance(o.get('display'), str) and o['display'].strip() and o['display'].strip() != str(o.get('word', '')).strip():
                cid = 'c:display/%s/%s#%d' % (o.get('phase', ''), o.get('word', ''), n + 1)
                unit(cid, 'caption', o['display'].strip(), line_of(o.get('phase')))
                S['rows'].append({'id': cid, 'kind': 'caption', 'text': o['display'].strip(), 'file': _rel(cpath, project), 'line': None,
                                  'window': None, 'unit': cid, 'off': [0, len(o['display'].strip())],
                                  'where': 'caption display for "%s" in %s' % (o.get('word', ''), o.get('phase', ''))})
    opath = os.path.join(project, str(caps.get('overrides') or 'captions_overrides.json'))
    if os.path.isfile(opath):
        doc, err = _read_json(opath)
        for k, o in sorted((doc or {}).items()) if isinstance(doc, dict) else []:
            if isinstance(o, dict) and isinstance(o.get('text'), str) and o['text'].strip():
                cid = 'c:override/%s' % k
                unit(cid, 'caption', o['text'].strip(), line_of(str(k).split(':')[0]) or '*')
                S['rows'].append({'id': cid, 'kind': 'caption', 'text': o['text'].strip(), 'file': _rel(opath, project), 'line': None,
                                  'window': None, 'unit': cid, 'off': [0, len(o['text'].strip())], 'where': 'caption override %s' % k})
    srt = ctx.get('srt') or os.path.splitext(os.path.join(project, str(cfg.get('output') or 'out/%s.mp4' % C['name'])))[0] + '.srt'
    if os.path.isfile(srt):
        vo = os.path.join(project, 'vo_script.py')
        if os.path.exists(vo) and os.path.getmtime(srt) < os.path.getmtime(vo) - 1.0:
            S['notes'].append('%s is older than vo_script.py and was not read' % _rel(srt, project))
        else:
            joined, pos = [], 0
            for n, (t0, t1, text) in enumerate(_srt_cues(srt)):
                S['rows'].append({'id': 'c:srt#%d' % (n + 1), 'kind': 'caption', 'text': text, 'file': _rel(srt, project), 'line': None,
                                  'window': [round(t0, 2), round(t1, 2)], 'unit': 'c:srt', 'off': [pos, pos + len(text)],
                                  'where': 'srt cue %d' % (n + 1)})
                joined.append(text); pos += len(text) + 1
            if joined:
                unit('c:srt', 'caption', ' '.join(joined), '*')  # one text: a claim may run across two cues

    # ---- on screen
    files, S['missing'] = authored_files(C)
    S['warns'] += ['authored file not found: %s' % m for m in S['missing']]
    for path in files:
        rel = _rel(path, project)
        if os.path.normcase(path) == os.path.normcase(os.path.abspath(cpath)):
            continue                                             # the captions config was read above, as captions
        try:
            display, every, _, loose, marked = strings_of_file(path)
        except Exception as e:                                   # a file the reader cannot follow is said, not skipped silently
            S['warns'].append('%s could not be read for on-screen text (%s)' % (rel, type(e).__name__)); continue
        S['files'].append(rel)
        S['every'][rel] = every
        base = os.path.basename(rel)
        S['marked'] += ['%s:%d' % (base, line) for _, line in marked]
        # a one-word string that may be drawn: read for label words and glossary terms only, and only when it is written
        # as a label would be (a capital first, or a script without capitals); 'recreated' in lower case is a value
        S['loose'] += [{'id': 'w:%s:%d#%d' % (rel, line, k + 1), 'kind': 'loose', 'text': text, 'file': rel, 'line': line or None,
                        'where': '%s:%d' % (base, line) if line else base}
                       for k, (text, line) in enumerate(loose) if text[:1].isupper() or (text[:1].isalpha() and not text[:1].islower())]
        seen = {}
        for text, line, via in display:
            seen[line] = seen.get(line, 0) + 1
            sid = 's:%s:%d' % (rel, line) + ('#%d' % seen[line] if seen[line] > 1 else '')
            unit(sid, 'screen', text)
            S['rows'].append({'id': sid, 'kind': 'screen', 'text': text, 'file': rel, 'line': line or None, 'window': None, 'unit': sid,
                              'off': [0, len(text)], 'via': via, 'where': '%s:%d' % (os.path.basename(rel), line) if line else os.path.basename(rel)})
    skin = cfg.get('skin')
    if isinstance(skin, str) and os.path.isfile(os.path.join(project, skin)):   # content slots a scene may bind (tags only)
        doc = _read_json(os.path.join(project, skin))[0]
        doc = doc if isinstance(doc, dict) else {}
        for tk in doc['tokens'].values() if isinstance(doc.get('tokens'), dict) else []:
            if isinstance(tk, dict) and tk.get('type') == 'string' and isinstance(tk.get('default'), str) and tk['default'].strip():
                S['skin'].append(tk['default'].strip())
    return S


def collect(project, ctx=None, scenes=None):
    """Every narration sentence, every caption and every authored on-screen string of a project.

    Each row: id, kind (narration | caption | screen), text, file, line, window ([t0, t1] in film seconds, or None when
    the time is not known). Narration rows also carry scene, phase, voice, sentence, draft and from_take."""
    return _sources(project, ctx, scenes)['rows']


# ------------------------------------------------------------------------------------------------ checks
def _finding(sev, kind, what, row=None, raw=''):
    return {'sev': sev, 'kind': kind, 'what': what, 'row': row['id'] if row else None, 'where': row['where'] if row else '',
            'raw': raw, 'text': _short(row['text'], 90) if row else ''}


def _row_at(S, uid, pos):
    rows = S['_by_unit'].get(uid) or []
    for r in rows:
        if r['off'][0] <= pos < r['off'][1]:
            return r
    return rows[-1] if rows else None


def _sweeping_extra(text, cv):
    """The sweeping words "nobody" and "nothing" of a text, in the shape cover() gives an absolute. A sourced wording
    of more than that one word covers them, as it covers every other absolute."""
    out = []
    for m in _SWEEPING_EXTRA.finditer(text or ''):
        ab = {'s': m.start('w'), 'e': m.end('w'), 'word': m.group('w').lower(), 'raw': m.group('w'), 'kind': 'sweeping'}
        idx = [i for i, a in enumerate(cv['atoms']) if a[1] < ab['e'] and a[2] > ab['s']]
        inside = [sp for a0, a1, sp in cv['occ'] if idx and a0 <= idx[0] and idx[-1] <= a1 and len(sp['atoms']) > 1]
        ab['by'] = next((sp for sp in inside if sp['abs_ok']), None)
        ab['weak'] = next((sp for sp in inside if not sp['abs_ok'] and sp['kind'] != 'not_claim'), None)
        out.append(ab)
    return out


def _sweep(S, L):
    """Hold every unit against the ledger once. Keeps the result per unit and notes what each row carries."""
    S['_by_unit'] = {}
    for r in S['rows']:
        S['_by_unit'].setdefault(r['unit'], []).append(r)
        r['figures'], r['absolutes'] = [], []
    S['cover'] = {uid: cover(text, L) for uid, text in S['unit_text'].items()}
    for uid, cv in S['cover'].items():
        extra = _sweeping_extra(S['unit_text'][uid], cv)
        if extra:
            cv['abs'] = sorted(cv['abs'] + extra, key=lambda a: a['s'])
    # a caption is the display twin of a spoken line: what the line's claims cover, they cover in its caption too
    spoken = {}
    for uid, cv in S['cover'].items():
        if S['unit_kind'][uid] == 'narration':
            spoken[uid] = ([v for t in cv['toks'] if t['by'] for v in t['vals']],
                           {t['raw'].lower() for t in cv['toks'] if t['by'] and not t['vals']},
                           {a['word'] for a in cv['abs']} - {a['word'] for a in cv['abs'] if a['by'] is None})
    loose = {a['word'] for uid, cv in S['cover'].items() if S['unit_kind'][uid] == 'narration' for a in cv['abs'] if a['by'] is None}
    spoken['*'] = ([v for s in spoken.values() for v in s[0]], {w for s in spoken.values() for w in s[1]},
                   {w for s in spoken.values() for w in s[2]} - loose)
    as_spoken = {'kind': 'spoken', 'label': 'as spoken', 'entry': {}, 'abs_ok': False}
    for uid, cv in S['cover'].items():
        src = spoken.get(S['twin'].get(uid)) if S['unit_kind'][uid] == 'caption' else None
        if src:
            for t in cv['toks']:
                if t['by'] is None and (any(_close(v, x) for v in t['vals'] for x in src[0]) if t['vals'] else t['raw'].lower() in src[1]):
                    t['by'] = as_spoken
            for ab in cv['abs']:
                if ab['by'] is None and ab['word'] in src[2]:
                    ab['by'] = as_spoken
    for uid, cv in S['cover'].items():
        for t in cv['toks']:
            row = _row_at(S, uid, t['s'])
            if row is not None:
                st = (t['by'].get('entry') or {}).get('status') if t['by'] else None
                row['figures'].append({'raw': t['raw'], 'by': (t['by']['label'] + (' (%s)' % st if st else '')) if t['by'] else None})
                t['row'] = row
        for ab in cv['abs']:
            row = _row_at(S, uid, ab['s'])
            if row is not None:
                row['absolutes'].append({'raw': ab['raw'], 'by': ab['by']['label'] if ab['by'] else None})
                ab['row'] = row


def check_listed(S, sev='fail'):
    out = []
    for uid, cv in S['cover'].items():
        for t in cv['toks']:
            if t['by'] is None and t.get('row') is not None:
                out.append(_finding(sev, 'number', '"%s" is not listed in claims.json' % t['raw'], t['row'], t['raw']))
    return out


def check_absolutes(S, sev='fail', sweeping='warn'):
    """An absolute outside a sourced wording. A claim to stand above everything else is a finding of level `sev`. A
    sweeping quantifier is one too when `sweeping` is 'fail'; otherwise it is listed to check, for a person to judge.
    Every finding for a sweeping word carries 'sweeping': True."""
    out = []
    for uid, cv in S['cover'].items():
        for ab in cv['abs']:
            if ab['by'] is None and ab.get('row') is not None:
                weak = ab['weak']
                why = ('is under no claim that has a source' if not weak else
                       'is listed only as %s, the absolute word alone' % weak['label'] if weak['bare_abs'] else
                       'sits in %s, which has no source' % weak['label'])
                if ab.get('kind') == 'sweeping' and sweeping != 'fail':
                    f = _finding('check', 'absolute', '"%s" is a sweeping word and %s: a claim about the world needs a sourced wording, a statement of scope '
                                 'the film shows may stay' % (ab['raw'], why), ab['row'], ab['raw'])
                else:
                    f = _finding(sev, 'absolute', '"%s" %s' % (ab['raw'], why), ab['row'], ab['raw'])
                if ab.get('kind') == 'sweeping':
                    f['sweeping'] = True
                out.append(f)
    return out


def _figure_in(text, contains):
    """Is every figure of a listed wording among the figures of the words it cites (allowing the film to round)?"""
    cited = [v for t in find_numbers(contains) for v in t['vals']]
    cited += [v * 100.0 for v in cited if 0 < abs(v) < 1]        # a ratio cited for a percent shown
    for t in find_numbers(text):
        if t['vals'] and not any(_close(v, c) or abs(v - c) <= 0.5 * t['step'] + 1e-9 for v in t['vals'] for c in cited):
            return False
    return True


def _cite(e, project, label):
    """Re-read one file-and-line citation. Returns (problem or None, warning or None, outside the project)."""
    f, line, contains = e.get('file'), e.get('line'), e.get('contains')
    if isinstance(line, str) and line.strip().isdigit():
        line = int(line)
    if not isinstance(f, str) or not f.strip() or not isinstance(line, int) or isinstance(line, bool) or not isinstance(contains, str) or not contains:
        return '%s needs file, line and contains' % label, None, False
    path = os.path.normpath(os.path.join(project, f))
    try:
        outside = os.path.isabs(f) or os.path.relpath(path, project).startswith('..')
    except ValueError:                                           # another drive
        outside = True
    if not os.path.isfile(path):
        return '%s: %s not found' % (label, f), None, outside
    lines = _read_cited(path).split('\n')
    if lines and lines[-1] == '':
        lines.pop()                                              # the line break that ends the file is not a line
    if not 0 < line <= len(lines):
        return '%s: %s has %d lines, not %d' % (label, os.path.basename(f), len(lines), line), None, outside
    got = lines[line - 1].rstrip('\r')
    if contains not in got and ' '.join(contains.split()) not in ' '.join(got.split()):
        return '%s is not on %s line %d any more' % (label, os.path.basename(f), line), None, outside
    warn = None if _figure_in(_entry_text(e), contains) else '%s: its figure is not in the cited words "%s"' % (label, _short(contains, 30))
    return None, warn, outside


def check_sources(C, sev='fail'):
    """(findings, warnings, counts): numbers at their file and line, words with a source, a basis with its quote."""
    doc, project = C['claims'] or {}, C['project']
    out, warns, n_num, n_word, outside = [], [], 0, 0, 0
    own = {os.path.normcase(os.path.abspath(p)) for p in [C['claims_path'], os.path.join(project, 'vo_script.py')] + authored_files(C)[0]}

    def bad(what):
        out.append({'sev': sev, 'kind': 'source', 'what': what, 'row': None, 'where': 'claims.json', 'raw': '', 'text': ''})

    def circular(e, label):                                      # the film's own script says what the film says, not where it comes from
        try:
            if os.path.normcase(os.path.abspath(os.path.join(project, str(e.get('file'))))) in own:
                warns.append('%s cites %s, the film\'s own script or scene: cite the file the figure comes from' % (label, e.get('file')))
        except (TypeError, ValueError):
            pass
    for i, e in enumerate(doc.get('numbers') or []):
        label = 'numbers "%s"' % _short(_entry_text(e), 30) if _entry_text(e).strip() else 'numbers[%d]' % i
        if not isinstance(e, dict) or not _entry_text(e).strip():
            bad('%s has no text' % label); continue
        if not e.get('file'):
            bad('%s cites no file and line (wording that is not a figure belongs under not_claims)' % label); continue
        prob, warn, out_ = _cite(e, project, label)
        outside += 1 if out_ else 0
        if prob:
            bad(prob)
        else:
            n_num += 1
            circular(e, label)
            if warn:
                warns.append(warn)
    for i, e in enumerate(doc.get('words') or []):
        label = 'words "%s"' % _short(_entry_text(e), 30) if _entry_text(e).strip() else 'words[%d]' % i
        if not _entry_text(e).strip():
            bad('%s has no text' % label); continue
        if isinstance(e, dict) and e.get('file'):
            prob, warn, out_ = _cite(e, project, label)
            outside += 1 if out_ else 0
            if prob:
                bad(prob); continue
            circular(e, label)
            if warn:
                warns.append(warn)
        elif not (isinstance(e, dict) and str(e.get('source') or '').strip()):
            bad('%s has no source (give {"text", "source"}, or move it to not_claims when it is not a figure)' % label); continue
        n_word += 1
    entries = [('values.%s' % k, v) for k, v in (doc.get('values') or {}).items() if isinstance(v, dict)]
    entries += [('claim "%s"' % _short(c.get('phrase', ''), 30), c) for c in doc.get('claims') or [] if isinstance(c, dict)]
    entries += [('words "%s"' % _short(_entry_text(e), 30), e) for e in doc.get('words') or [] if isinstance(e, dict)]
    entries += [('numbers "%s"' % _short(_entry_text(e), 30), e) for e in doc.get('numbers') or [] if isinstance(e, dict)]
    for label, e in entries:
        b = e.get('basis')
        if b is not None:
            if b not in BASES:
                bad('%s basis "%s" is not one of %s' % (label, b, ', '.join(BASES)))
            elif b == 'public-source' and not (str(e.get('source_url') or '').strip() and str(e.get('quoted_words') or '').strip()):
                bad('%s is public-source and needs source_url and quoted_words (the words the source itself uses)' % label)
            elif b == 'customer-stated' and not str(e.get('quoted_words') or '').strip():
                bad('%s is customer-stated and needs quoted_words (what the customer said)' % label)
        if label.startswith('values.') and e.get('status') is not None and e['status'] not in STATUSES and not _time_unit(e.get('unit')):
            bad('%s status "%s" is not one of %s' % (label, e['status'], ', '.join(STATUSES)))
    if outside:
        warns.append('%d cited file%s outside the project folder and will not travel with a share pack' % (outside, ' is' if outside == 1 else 's are'))
    bare = [str(k) for k, v in (doc.get('values') or {}).items() if not (isinstance(v, dict) and str(v.get('source') or '').strip())]
    if bare:                                                     # a value covers its number wherever it stands: say where it comes from
        warns.append('%d values entr%s no source: %s' % (len(bare), 'y has' if len(bare) == 1 else 'ies have', _list(bare, 4)))
    return out, warns, (n_num, n_word)


_TIME_UNIT = re.compile(r'\s*(?:ms|msec|milliseconds?|s|sec|secs|seconds?|min|mins|minutes?|h|hr|hrs|hours?|days?|weeks?|months?|years?)(?![A-Za-z])', re.I)


_SPAN_UNIT = re.compile(r'\s*-?\s*(?:milliseconds?|ms|seconds?|secs?|s|minutes?|mins?|min|hours?|hrs?|h)\b', re.I)   # the unit after a spoken duration


def _time_unit(unit):
    return isinstance(unit, str) and bool(_TIME_UNIT.match(unit))


def check_latency(C, sev='fail'):
    """(findings, warnings, (time values, measured)): a duration says what it is and where its clock starts."""
    out, warns, n, n_meas = [], [], 0, 0
    for cid, e in ((C['claims'] or {}).get('values') or {}).items():
        if not isinstance(e, dict) or not _time_unit(e.get('unit')):
            continue
        n += 1
        probs = []
        st = e.get('status')
        if st is None:
            probs.append('no status (%s)' % ' | '.join(STATUSES))
        elif st not in STATUSES:
            probs.append('status "%s" is not one of %s' % (st, ', '.join(STATUSES)))
        if not str(e.get('zero_point') or '').strip():
            probs.append('no zero_point (the event its clock starts at)')
        if st == 'measured':
            n_meas += 1
            runs, rng, shown = e.get('runs'), e.get('range'), e.get('shown_run')
            nruns = len(runs) if isinstance(runs, list) else runs if isinstance(runs, int) and not isinstance(runs, bool) else None
            if not nruns or nruns < 1:
                probs.append('no runs (how many complete runs were counted)')
            ok_rng = isinstance(rng, (list, tuple)) and len(rng) == 2 and all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in rng)
            if not ok_rng:
                probs.append('no range ([fastest, slowest] over those runs)')
            if shown is None or not str(shown).strip():
                probs.append('no shown_run (the run the film shows)')
            if ok_rng:
                try:
                    v = float(e.get('value'))
                    if rng[0] > rng[1]:
                        probs.append('range %s is not [lowest, highest]' % list(rng))
                    elif not (rng[0] - 1e-9 <= v <= rng[1] + 1e-9):
                        probs.append('value %s is outside its range %s' % (_fmt(v), list(rng)))
                    elif nruns == 1 and rng[0] != rng[1]:
                        probs.append('one run cannot span %s' % list(rng))
                except (TypeError, ValueError):
                    pass
            if isinstance(runs, list) and shown is not None and str(shown).strip() and str(shown) not in [str(r) for r in runs]:
                probs.append('shown_run "%s" is not one of the runs' % shown)
            if not probs and not str(e.get('conditions') or '').strip():
                warns.append('values.%s is measured with no conditions (who typed, what was left out)' % cid)
        if probs:
            out.append({'sev': sev, 'kind': 'latency', 'what': 'values.%s: %s' % (cid, '; '.join(probs)), 'row': None, 'where': 'claims.json', 'raw': '', 'text': ''})
    return out, warns, (n, n_meas)


def _skeleton(s):
    """The words of a text in order, lower case, nothing else: what two spellings of one tag have in common."""
    return ' ' + ' '.join(re.findall('[%s]|%s+' % (_CJK, _LETTER), str(s).lower())) + ' '


def _tag_present(tag, S):
    """Where a tag text is found: a file of the scene sources, 'the skin', or None. Words only, in order."""
    want = _skeleton(tag)
    if not want.strip():
        return None
    for rel, every in S['every'].items():
        if want in _skeleton(' '.join(t for t, _ in every)):
            return rel
    return 'the skin' if any(want in _skeleton(t) for t in S['skin']) else None


def _word_rx(term):
    """A whole-word, case-blind pattern for a word or phrase; a space or a hyphen in it may be either, or neither."""
    parts = [re.escape(p) for p in re.split(r'[\s\-]+', str(term).strip()) if p]
    return re.compile(r'(?<![A-Za-z0-9])' + r'[\s\-]*'.join(parts) + r's?(?![A-Za-z0-9])', re.I) if parts else None


def check_labels(S, sev='fail'):
    """(findings, warnings, notes, things to check) for the film.json "labels" object. None when the film has none."""
    C = S['C']
    labels = C['cfg'].get('labels')
    if labels is None:
        return None
    out, warns, notes, checks = [], [], [], []

    def bad(what, row=None, raw=''):
        out.append(_finding(sev, 'label', what, row, raw) if row else {'sev': sev, 'kind': 'label', 'what': what, 'row': None, 'where': 'film.json', 'raw': raw, 'text': ''})
    if not isinstance(labels, dict):
        bad('film.json labels must be an object'); return out, warns, notes, checks
    for key, human in LABEL_TEXT:
        v = labels.get(key)
        if v is None or v is False:
            notes.append('%s off' % human); continue
        if not isinstance(v, str) or not v.strip():
            bad('labels.%s must be the tag text or false' % key); continue
        where = _tag_present(v, S)
        if where:
            notes.append('%s in %s' % (human, os.path.basename(where)))
        else:
            bad('the %s "%s" is in no scene source' % (human, _short(v, 40)))
    screen = [r for r in S['rows'] if r['kind'] == 'screen']
    # where a tag can stand: text nodes, literals that can be drawn, skin slots. A selector such as '#timelapse' is not a tag.
    everything = [t for every in S['every'].values() for t, _ in every if not _SELECTOR_RE.match(t)] + S['skin']
    # time-lapse: the tag is asked for when a shot says it is shortened
    tl = labels.get('time_lapse')
    if tl is True:
        # which shots are shortened: the timeline, the camera lint's curves, or the scripts themselves (the camera lint,
        # not this check, says when a fast shot should have declared it)
        declared = sum(1 for s in ((C['ctx'].get('timeline') or {}).get('shots') or []) if isinstance(s, dict) and s.get('time_lapse') is True)
        curves = _read_json(os.path.join(C['project'], 'out', 'camera_curves.json'))[0]
        if isinstance(curves, dict):
            declared = max(declared, sum(1 for s in curves.get('shots') or [] if isinstance(s, dict) and s.get('time_lapse') is True))
        declared = max(declared, sum(_count_key_true(os.path.join(C['project'], rel), 'time_lapse') for rel in S['files']
                                     if rel.endswith(('.js', '.mjs', '.html', '.htm'))))
        if declared:
            if any(re.search(r'\btime[\s\-]?lapse\b', t, re.I) for t in everything):
                notes.append('time-lapse tag present for %d shortened shot%s' % (declared, '' if declared == 1 else 's'))
            else:
                bad('%d shot%s time_lapse and no time-lapse tag is in the scene sources' % (declared, ' declares' if declared == 1 else 's declare'))
        else:
            notes.append('time-lapse on, no shot declares time_lapse')
    elif tl in (None, False):
        notes.append('time-lapse tag off')
    else:
        bad('labels.time_lapse must be true or false')
    # draft: a Draft tag while the film is a draft. Whether it is gone from an approved film is a question for the frames;
    # the sheet lists a Draft string that is still authored as something to check.
    dr, status = labels.get('draft'), str(C['cfg'].get('status') or 'draft').strip(_JS_TRIM).lower()
    if dr is True:
        if status == 'draft':
            if C['ctx'].get('draft_stamped'):
                notes.append('draft tag stamped by the build')
            elif any(re.search(r'\b(?:Draft|DRAFT)\b', t) for t in everything):   # 'draft' in lower case is a status value or product wording
                notes.append('draft tag present')
            else:
                bad('the film is a draft and no Draft tag (the word Draft or DRAFT) is in the scene sources')
        elif status == 'approved':
            notes.append('approved, no Draft tag is asked for')
            for r in screen:
                if re.match(r'\W*draft\b', r['text'], re.I):
                    checks.append(_finding('check', 'label', 'the film is approved and a Draft tag is still authored: confirm it is not drawn', r, r['text']))
        else:
            bad('film.json status "%s" is neither draft nor approved' % status)
    elif dr in (None, False):
        notes.append('draft tag off')
    else:
        bad('labels.draft must be true or false')
    # the label words the owner ruled out
    if labels.get('rebuilt_interface') is False:
        forbid = labels.get('forbid', list(FORBID_DEFAULT))
        if not isinstance(forbid, list) or not all(isinstance(w, str) for w in forbid):
            bad('labels.forbid must be a list of words')
        else:
            said = set()                                         # "mockup" is on the default list twice (mockup, mock-up): name it once
            how = {'narration': 'spoken', 'caption': 'in a caption', 'screen': 'on screen', 'loose': 'in a one-word string a script may draw'}
            for w in forbid:
                rx = _word_rx(w)
                if rx is None:
                    continue
                for uid, text in S['unit_text'].items():
                    for m in rx.finditer(text):
                        row = _row_at(S, uid, m.start())
                        if row is not None and (uid, m.span()) not in said:
                            said.add((uid, m.span()))
                            bad('"%s" is a forbidden label word (%s)' % (m.group(0), how[row['kind']]), row, m.group(0))
                for row in S['loose']:
                    for m in rx.finditer(row['text']):
                        if (row['id'], m.span()) not in said:
                            said.add((row['id'], m.span()))
                            bad('"%s" is a forbidden label word (%s)' % (m.group(0), how['loose']), row, m.group(0))
            if not said:
                notes.append('none of %d forbidden label words is spoken, captioned or on screen' % len(forbid))
    return out, warns, notes, checks


def check_terms(S, sev='fail'):
    """(findings, counts) for glossary never forms and retired words in captions and on screen. None without a glossary."""
    C = S['C']
    G = C['glossary']
    if G is None:
        return None
    pats = []
    for t in G.get('terms') or []:
        if not isinstance(t, dict):
            continue
        full = [_word_rx(x) for x in (t.get('name'), t.get('display')) if isinstance(x, str) and x.strip()]
        for nv in t['never'] if isinstance(t.get('never'), list) else [t['never']] if isinstance(t.get('never'), str) else []:
            if isinstance(nv, str) and nv.strip():
                why = 'a never form of %s' % t.get('name', 'a glossary term')
                pats.append((_word_rx(nv), nv, why, full))
                if re.fullmatch(r'[A-Za-z]{2,8}', nv.strip()):  # the same letters, spaced out (two letters: capitals only, "a I" is prose)
                    two = len(nv.strip()) == 2
                    pats.append((re.compile(r'(?<![A-Za-z0-9])' + r'[\s.]+'.join(nv.strip().upper() if two else nv.strip()) + r'(?![A-Za-z0-9])',
                                            0 if two else re.I), nv, why + ', letter by letter', full))
    n_never = len({p[1] for p in pats})
    retired = [w for w in G.get('retired') or [] if isinstance(w, str) and w.strip()]
    pats += [(_word_rx(w), w, 'a retired word', []) for w in retired]
    out = []
    # captions and on-screen strings, and the one-word strings a script may draw (the narration lint owns the spoken line)
    texts = [(uid, text, None) for uid, text in S['unit_text'].items() if S['unit_kind'][uid] != 'narration']
    texts += [(None, row['text'], row) for row in S['loose']]
    for uid, text, loose in texts:
        for rx, form, why, full in pats:
            if rx is None:
                continue
            ok = [m.span() for f in full if f is not None for m in f.finditer(text)]
            for m in rx.finditer(text):
                if any(a <= m.start() and m.end() <= b for a, b in ok):
                    continue                                     # inside the full name: that is the name, not the short cut
                row = loose or _row_at(S, uid, m.start())
                if row is not None:
                    out.append(_finding(sev, 'term', '"%s" is %s' % (m.group(0), why), row, m.group(0)))
    return out, (n_never, len(retired))


_EXTERNAL_CUE = re.compile(r'\btoday\b(?!\s+at\s+\d)|\bcurrently\b|\bat present\b|\bnowadays\b|\bon average\b|\btypically\b|\busually\b'
                           r'|\baccording to\b|\b(?:studies|research|surveys?|reports?|analysts?|benchmarks?)\s+(?:shows?|found|finds?|says?|suggests?|estimates?|puts?)\b'
                           r'|\bindustry\s+(?:average|standard|norm|benchmark|data|figures?)\b', re.I)
_NUMWORD = '|'.join(list(_UNITS) + list(_TENS))
_RUNS_CUE = r'\bmeasur(?:ed|ement|ements)\b|\btimed\b|\b(?:\d+|' + _NUMWORD + r'|each|every|this|all|several|complete|recorded|test)\s+(?:\w+\s+){0,2}runs?\b'
_RECORD_CUE = re.compile(r'\brecord(?:ed|ing|ings)\b|' + _RUNS_CUE, re.I)      # a spoken sentence about a recording
_RECORD_CUE_SCREEN = re.compile(_RUNS_CUE, re.I)                               # on screen "Recorded" is usually a label


def check_advisory(S):
    """What a person should look at: outside facts with no basis, statements about a recording with no run."""
    C, out = S['C'], []
    doc = C['claims'] or {}
    clips = set()
    cj = _read_json(os.path.join(C['project'], 'clips.json'))[0]
    if isinstance(cj, list):
        clips = {str(c.get('name')) for c in cj if isinstance(c, dict) and c.get('name')}
    for ph in S['phases']:
        if ph['from_take'] and clips and str(ph['from_take']) not in clips:
            out.append({'sev': 'check', 'kind': 'measured', 'what': 'phase %s: from_take "%s" is not a clip in clips.json' % (ph['phase'], ph['from_take']),
                        'row': None, 'where': 'vo_script.py', 'raw': '', 'text': ''})
    for uid, cv in S['cover'].items():
        kind, text = S['unit_kind'][uid], S['unit_text'][uid]
        if kind == 'caption':
            continue                                             # captions repeat the narration
        for rx, flag in ((_EXTERNAL_CUE, 'external'), (_RECORD_CUE if kind == 'narration' else _RECORD_CUE_SCREEN, 'recording')):
            for m in rx.finditer(text):
                row = _row_at(S, uid, m.start())
                if row is None:
                    continue
                spans = _covering(cv, m.start(), m.end())
                near = [t['by'] for t in cv['toks'] if t.get('row') is row and t['by']]
                ents = [sp['entry'] for sp in spans] + [b['entry'] for b in near]
                if any(sp['kind'] == 'not_claim' for sp in spans):
                    continue
                if flag == 'external':
                    if any(e.get('basis') in BASES for e in ents):
                        continue
                    what = '"%s" reads as a fact from outside the film: no claim with a basis covers it' % m.group(0)
                else:
                    if row.get('from_take') or any(e.get('shown_run') is not None or e.get('runs') is not None for e in ents) \
                            or any(sp['kind'] == 'number' and sp['abs_ok'] for sp in spans) or any(b.get('kind') == 'number' and b.get('abs_ok') for b in near):
                        continue
                    what = '"%s" speaks of a recording or a run: no run reference (from_take on the phase, or a claim with shown_run or a file and line)' % m.group(0)
                out.append(_finding('check', flag, what, row, m.group(0)))
    for cid, e in (doc.get('values') or {}).items():
        if isinstance(e, dict) and e.get('status') == 'measured' and not _time_unit(e.get('unit')) and (e.get('shown_run') is None or not str(e['shown_run']).strip()):
            out.append({'sev': 'check', 'kind': 'measured', 'what': 'values.%s is measured and names no shown_run' % cid, 'row': None,
                        'where': 'claims.json', 'raw': '', 'text': ''})
    # a duration that a wording covers and no value does: latency sourced reads "values" only, so it would never see it
    timed = [v for v, _, ent in S['L']['values'] if isinstance(ent, dict) and _time_unit(ent.get('unit'))]
    for uid, cv in S['cover'].items():
        if S['unit_kind'][uid] == 'caption':
            continue
        for t in cv['toks']:
            by, text = t.get('by'), S['unit_text'][uid]
            if by and by['kind'] in ('claim', 'number', 'word') and t['vals'] and t.get('row') is not None and _SPAN_UNIT.match(text, t['e']) \
                    and not any(_close(v, x) for v in t['vals'] for x in timed):
                out.append(_finding('check', 'latency', '"%s" is a duration that %s covers and no values entry does: list it under values with a status '
                                    'and a zero_point' % (text[t['s']:_SPAN_UNIT.match(text, t['e']).end()], by['label']), t['row'], t['raw']))
    return out


# ------------------------------------------------------------------------------------------------ the review
def review(project, ctx=None, scenes=None):
    """Read a project and check its wording. Returns {rows, findings, configured, counts, unused, notes, context}."""
    C = load_context(project, ctx)
    S = _sources(project, ctx, scenes, C)
    L = build_ledger(C['claims'], C['glossary'], C['cfg'].get('labels'))
    S['L'] = L
    _sweep(S, L)
    sev = 'fail' if C['configured'] else 'check'                 # an unconfigured project is shown, not enforced
    F = []
    if 'film.json' in C['config_errors']:                        # the labels cannot be read: that is a failure, not "no labels"
        F.append({'sev': 'fail', 'kind': 'label', 'what': C['config_errors']['film.json'], 'row': None, 'where': 'film.json', 'raw': '', 'text': ''})
    if 'qa.json' in C['config_errors']:
        S['warns'].append('%s: the scene file and scenes/shots.js were read, its "authored" list was not' % C['config_errors']['qa.json'])
    if S['marked']:                                              # say what the `not on screen` comments took off the sheet
        S['notes'].append('%d string%s on lines marked `not on screen` %s left out: %s' % (
            len(S['marked']), '' if len(S['marked']) == 1 else 's', 'was' if len(S['marked']) == 1 else 'were', _list(S['marked'], 6)))
    if C['claims_error']:
        F.append({'sev': 'fail', 'kind': 'source', 'what': '%s %s' % (_rel(C['claims_path'], C['project']), C['claims_error']), 'row': None,
                  'where': 'claims.json', 'raw': '', 'text': ''})
    if S['vo_error'] and C['configured']:
        F.append({'sev': 'fail', 'kind': 'number', 'what': S['vo_error'], 'row': None, 'where': 'vo_script.py', 'raw': '', 'text': ''})
    for sp in L['spans']:                                        # "not_claims": ["one"] would hide every 1 in the film
        if sp['kind'] == 'not_claim' and all(a[0] == '#' or a in _VAGUE for a in sp['atoms']):
            F.append({'sev': sev, 'kind': 'number', 'what': '%s is only a number and would hide that number everywhere: write the wording it stands in' % sp['label'],
                      'row': None, 'where': 'claims.json', 'raw': '', 'text': ''})
        if sp['bare_abs'] and sp['kind'] in ('claim', 'number', 'word'):   # and "words": ["every"] would cover every "every"
            F.append({'sev': sev, 'kind': 'absolute', 'what': '%s is only an absolute word and would cover that word everywhere: write the wording it stands in' % sp['label'],
                      'row': None, 'where': 'claims.json', 'raw': '', 'text': ''})
    sweeping, sweeping_problem = sweeping_mode(C['qa'])
    if sweeping_problem:                                         # a switch that cannot be read is said, not taken for "warn" in silence
        F.append({'sev': sev, 'kind': 'absolute', 'what': sweeping_problem, 'row': None, 'where': 'qa.json', 'raw': '', 'text': ''})
    F += check_listed(S, sev) + check_absolutes(S, sev, sweeping)
    src, src_warn, src_n = check_sources(C, sev)
    lat, lat_warn, lat_n = check_latency(C, sev)
    F += src + lat
    lab = check_labels(S)
    terms = check_terms(S)
    if C['glossary_error']:
        F.append({'sev': 'fail', 'kind': 'term', 'what': 'the glossary %s %s' % (_rel(C['glossary_path'], C['project']), C['glossary_error']),
                  'row': None, 'where': 'film.json', 'raw': '', 'text': ''})
    F += (lab[0] if lab else []) + (terms[0] if terms else [])
    F += check_advisory(S) + (lab[3] if lab else [])
    unused = [sp['label'] for sp in L['spans'] if not sp['used'] and sp['kind'] in ('number', 'word', 'not_claim')]
    rows = S['rows']
    counts = {'narration': sum(1 for r in rows if r['kind'] == 'narration'), 'caption': sum(1 for r in rows if r['kind'] == 'caption'),
              'screen': sum(1 for r in rows if r['kind'] == 'screen'), 'phases': len([p for p in S['phases'] if p['text']]),
              'numbers': sum(len(r['figures']) for r in rows), 'absolutes': sum(len(r['absolutes']) for r in rows),
              'fail': sum(1 for f in F if f['sev'] == 'fail'), 'check': sum(1 for f in F if f['sev'] == 'check')}
    doc = C['claims'] or {}
    ledger = {'path': _rel(C['claims_path'], C['project']), 'present': C['claims'] is not None, 'error': C['claims_error'],
              'claims': len(doc.get('claims') or []), 'values': len(doc.get('values') or {}), 'numbers': len(doc.get('numbers') or []),
              'words': len(doc.get('words') or []), 'not_claims': len(doc.get('not_claims') or [])}
    return {'film': C['name'], 'rows': rows, 'findings': F, 'counts': counts, 'unused': unused, 'ledger': ledger, 'sweeping': sweeping,
            'configured': {'claims': C['configured'], 'labels': C['cfg'].get('labels') is not None, 'glossary': C['glossary'] is not None,
                           'glossary_error': bool(C['glossary_error'])},
            'notes': S['notes'], 'warns': S['warns'], 'files': S['files'], 'marked': S['marked'],
            '_': {'C': C, 'S': S, 'L': L, 'src': (src, src_warn, src_n), 'lat': (lat, lat_warn, lat_n), 'labels': lab, 'terms': terms}}


def _list(items, n=4):
    items = list(items)
    return '; '.join(items[:n]) + (' (+%d more)' % (len(items) - n) if len(items) > n else '')


def _warned(detail, warns):
    return detail + ('  warn: ' + _list(warns, 3) if warns else '')


def _left_out(R):
    """The notes of a review that say an input was not read. A gate row that reads the captions says so when the
    .srt beside the film was left out (it is older than vo_script.py: the captions of an earlier wording), so a row
    that passes without that file does not read as if it had judged it."""
    return [n for n in R['notes'] if n.endswith('was not read')]


NOT_CONFIGURED = 'not configured - skipped'


def _shared_review(project, ctx):
    """One reading per QA run: qa_film.py hands the same ctx to both gate modules."""
    if not isinstance(ctx, dict):
        return review(project, ctx)
    if '_wording_review' not in ctx:
        ctx['_wording_review'] = review(project, ctx)
    return ctx['_wording_review']


def _brief(f):
    return '"%s" in %s' % (f['raw'], f['where']) if f['row'] else f['what']


def claims_rows(project, ctx=None):
    """The four rows of gates/claims_gate.py: claims listed, claims sourced, absolutes, latency sourced."""
    names = ('claims listed', 'claims sourced', 'absolutes', 'latency sourced')
    C = load_context(project, ctx)
    if C['claims'] is None and C['claims_error']:
        return [(n, False, '%s %s' % (_rel(C['claims_path'], C['project']), C['claims_error'])) for n in names]
    if C['claims'] is None:
        return [(n, True, NOT_CONFIGURED + ' (no claims.json)') for n in names]
    if not C['configured']:
        return [(n, True, NOT_CONFIGURED + ' (claims.json has none of numbers, words, not_claims or the v5.3 value keys)') for n in names]
    R = _shared_review(project, ctx)
    S = R['_']['S']
    F = R['findings']
    c = R['counts']
    out = []
    unread = ('the narration was not read (%s)' % S['vo_error']) if S['vo_error'] else ''
    num = [f for f in F if f['kind'] == 'number' and f['sev'] == 'fail' and f['where'] != 'vo_script.py']
    read = '%d phases, %d caption rows, %d on-screen strings' % (c['phases'], c['caption'], c['screen'])
    if R['marked']:
        read += ' (%d more marked `not on screen` and left out)' % len(R['marked'])
    parts = ([unread] if unread else []) + ([
        'not listed: %s. List each one in claims.json (a claim phrase, values, numbers, words) or under not_claims; '
        'python tools/wording_sheet.py shows them all' % _list(_brief(f) for f in num)] if num else [])
    skipped = _left_out(R)                                       # the .srt beside the film, when it is older than the script: this row and `absolutes` read the captions
    out.append(('claims listed', not parts, _warned('; '.join(parts) if parts else '%d numbers in %s, each one listed' % (c['numbers'], read), skipped + R['warns'])))
    src, src_warn, (n_num, n_word) = R['_']['src']
    bits = (['%d numbers entries found again at their file and line' % n_num] if n_num else []) + (['%d words entries with a source' % n_word] if n_word else [])
    out.append(('claims sourced', not src, _warned(_list(f['what'] for f in src) if src else (', '.join(bits) or 'no numbers or words entries to re-read'), src_warn)))
    ab = [f for f in F if f['kind'] == 'absolute' and f['sev'] == 'fail' and f['where'] != 'qa.json']
    sw = [f for f in F if f['kind'] == 'absolute' and f['sev'] == 'check' and f.get('sweeping')]   # listed for a person: a warning, not a failure
    parts = ([unread] if unread else []) + [f['what'] for f in F if f['kind'] == 'absolute' and f['sev'] == 'fail' and f['where'] == 'qa.json'] + ([
        'no sourced claim around: %s. Put each one inside a claim phrase or a words entry that has a source' % _list(_brief(f) for f in ab)] if ab else [])
    sw_warn = (['%d sweeping word%s outside a sourced wording: %s. A person judges each one: a claim about the world needs a claim phrase or a words entry '
                'with a source, a statement of scope the film shows may stay (qa.json "absolutes": {"sweeping": "fail"} makes these fail)'
                % (len(sw), '' if len(sw) == 1 else 's', _list((_brief(f) for f in sw), 6))] if sw else [])
    out.append(('absolutes', not parts, _warned('; '.join(parts) if parts else
                ('%d absolute words, %d of them inside a sourced claim' % (c['absolutes'], c['absolutes'] - len(sw)) if sw else
                 '%d absolute words, each inside a sourced claim' % c['absolutes'] if c['absolutes'] else 'no absolute word is spoken or shown'), skipped + sw_warn)))
    lat, lat_warn, (n_time, n_meas) = R['_']['lat']
    out.append(('latency sourced', not lat, _warned(
        _list(f['what'] for f in lat) if lat else
        ('%d time values carry a status and a zero point (%d measured, with runs, range and shown run)' % (n_time, n_meas) if n_time
         else 'no value carries a time unit'), lat_warn)))
    return out


def labels_rows(project, ctx=None):
    """The two rows of gates/labels_gate.py: labels policy, screen terms."""
    C = load_context(project, ctx)
    has_labels = C['cfg'].get('labels') is not None
    has_gloss = C['glossary'] is not None or bool(C['glossary_error'])
    unread = C['config_errors'].get('film.json')                 # a film.json that cannot be read: the labels are unknown, not absent
    if not has_labels and not has_gloss:
        return [('labels policy', not unread, unread or NOT_CONFIGURED + ' (film.json has no labels object)'),
                ('screen terms', True, NOT_CONFIGURED + ' (no glossary.json)')]
    R = _shared_review(project, ctx)
    c = R['counts']
    at = lambda f: ('%s (%s)' % (f['what'], f['where'])) if f['row'] else f['what']
    out = []
    lab = R['_']['labels']
    if lab is None:
        out.append(('labels policy', not unread, unread or NOT_CONFIGURED + ' (film.json has no labels object)'))
    else:
        bad, warns, notes = lab[:3]
        labels = C['cfg'].get('labels')
        reads_captions = isinstance(labels, dict) and labels.get('rebuilt_interface') is False      # the forbidden label words are looked for in the captions too
        out.append(('labels policy', not bad, _warned(_list(at(f) for f in bad) if bad else _list(notes, 8), (_left_out(R) if reads_captions else []) + warns)))
    if C['glossary_error']:
        out.append(('screen terms', False, 'the glossary %s %s' % (_rel(C['glossary_path'], C['project']), C['glossary_error'])))
    elif R['_']['terms'] is None:
        out.append(('screen terms', True, NOT_CONFIGURED + ' (no glossary.json)'))
    else:
        bad, (n_never, n_ret) = R['_']['terms']
        out.append(('screen terms', not bad, _warned(_list(at(f) for f in bad) if bad else
                    '%d never forms and %d retired words: none in %d caption rows and %d on-screen strings' % (n_never, n_ret, c['caption'], c['screen']), _left_out(R))))
    return out


# ------------------------------------------------------------------------------------------------ the sheet
def _clock(t):
    return '%d:%04.1f' % (int(t // 60), t - 60 * int(t // 60))


def _win(w):
    return '%s-%s' % (_clock(w[0]), _clock(w[1])) if w else ''


def _cell(s):
    return str(s).replace('|', '\\|').replace('\n', ' ')


def _marks(row, strict=False):
    """What a row carries, for the sheet. `strict`: sweeping words are findings like every other absolute."""
    bits = []
    for f in row.get('figures') or []:
        bits.append('%s: %s' % (f['raw'], f['by'] or 'NOT LISTED'))
    for a in row.get('absolutes') or []:
        judged = a['raw'].lower() in SWEEPING and not strict
        bits.append('%s: %s' % (a['raw'], a['by'] or ('no sourced claim (a sweeping word: to judge)' if judged else 'NO SOURCED CLAIM')))
    return '; '.join(bits)


def render_md(R):
    """The sheet as Markdown. No timestamp, so the same project gives the same file."""
    c, cfgd = R['counts'], R['configured']
    strict = R.get('sweeping') == 'fail'
    out = ['# Wording sheet: %s' % R['film'], '',
           'Read every line before a long render. The checks read the script and the authored sources, not the rendered',
           'frame: text a script builds while it runs and text inside recorded footage are not on this sheet.', '',
           '- narration: %d sentences in %d phases' % (c['narration'], c['phases']),
           '- on screen: %d strings from %s' % (c['screen'], ', '.join(R['files']) or 'no authored file'),
           '- captions: %d rows that differ from the spoken line' % c['caption'],
           '- %s: %s' % (R['ledger']['path'], ('%d claims, %d values, %d numbers, %d words, %d not_claims' % tuple(
               R['ledger'][k] for k in ('claims', 'values', 'numbers', 'words', 'not_claims'))) if R['ledger']['present'] else 'not found'),
           '- enforced by QA: claims %s, labels %s, glossary %s' % ('yes' if cfgd['claims'] else 'no', 'yes' if cfgd['labels'] else 'no',
                                                                    'yes' if cfgd['glossary'] else 'named in film.json and not readable' if cfgd['glossary_error'] else 'no')]
    if not cfgd['claims']:
        out.append('- claims.json has none of the v5.3 keys (numbers, words, not_claims), so its findings are listed under "To check"')
    out += ['- warning: %s' % n for n in R['warns']] + ['- note: %s' % n for n in R['notes']]
    for title, sev in (('Fix before the render', 'fail'), ('To check', 'check')):
        items = [f for f in R['findings'] if f['sev'] == sev]
        out += ['', '## %s (%d)' % (title, len(items)), '']
        if not items:
            out.append('Nothing.')
            continue
        out += ['| kind | where | finding | text |', '|---|---|---|---|']
        out += ['| %s | %s | %s | %s |' % (f['kind'], _cell(f['where']), _cell(f['what']), _cell(f['text'])) for f in items]
    out += ['', '## Narration']
    last = None
    for r in [r for r in R['rows'] if r['kind'] == 'narration']:
        head = (r['scene'], r['phase'])
        if head != last:
            last = head
            tags = [x for x in (r['voice'], 'draft' if r.get('draft') else '', 'from_take: %s' % r['from_take'] if r.get('from_take') else '') if x]
            out += ['', '### %s / %s%s' % (r['scene'], r['phase'], (' (%s)' % ', '.join(tags)) if tags else ''), '']
        w = _win(r['window'])
        out.append('%d. %s%s%s' % (r['sentence'], ('`%s%s` ' % ('~' if r.get('approx') else '', w)) if w else '', r['text'],
                                   ('  \n   - ' + _marks(r, strict)) if _marks(r, strict) else ''))
    scr = [r for r in R['rows'] if r['kind'] == 'screen']
    out += ['', '## On screen (%d)' % len(scr), '']
    if scr:
        out += ['| where | text | figures and absolutes |', '|---|---|---|']
        out += ['| %s | %s | %s |' % (_cell(r['where']), _cell(r['text']), _cell(_marks(r, strict))) for r in scr]
    else:
        out.append('No authored on-screen string was found.')
    cap = [r for r in R['rows'] if r['kind'] == 'caption']
    out += ['', '## Captions (%d)' % len(cap), '', 'A caption prints the spoken line unless a row below says otherwise.', '']
    if cap:
        out += ['| where | time | text | figures and absolutes |', '|---|---|---|---|']
        out += ['| %s | %s | %s | %s |' % (_cell(r['where']), _win(r['window']), _cell(r['text']), _cell(_marks(r, strict))) for r in cap]
    if R['unused']:
        out += ['', '## Listed and not found in the film (%d)' % len(R['unused']), '',
                'These claims.json entries match no sentence, caption or on-screen string. Remove them, or correct their wording.', '']
        out += ['- %s' % u for u in R['unused']]
    return '\n'.join(out) + '\n'


def to_json(R):
    keep = ('id', 'kind', 'text', 'file', 'line', 'window', 'where', 'scene', 'phase', 'voice', 'sentence', 'draft', 'from_take',
            'approx', 'via', 'figures', 'absolutes')
    return {'film': R['film'], 'configured': R['configured'], 'counts': R['counts'], 'ledger': R['ledger'], 'notes': R['notes'], 'sweeping': R.get('sweeping', 'warn'),
            'warnings': R['warns'], 'files': R['files'], 'findings': R['findings'], 'unused': R['unused'], 'marked_not_on_screen': R['marked'],
            'rows': [{k: r[k] for k in keep if k in r} for r in R['rows']]}


def write(project, R=None, out_dir=None):
    """Write out/wording_sheet.md and out/wording_sheet.json. Returns (md path, json path, review)."""
    R = R or review(project)
    out_dir = out_dir or os.path.join(os.path.abspath(project), 'out')
    os.makedirs(out_dir, exist_ok=True)
    md, js = os.path.join(out_dir, 'wording_sheet.md'), os.path.join(out_dir, 'wording_sheet.json')
    with open(md, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(render_md(R))
    with open(js, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(to_json(R), fh, indent=1, ensure_ascii=False, sort_keys=True)
        fh.write('\n')
    return md, js, R


# ------------------------------------------------------------------------------------------------ selftest
def _mk(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text if isinstance(text, str) else json.dumps(text, indent=1))


_ST_VO = '''VOICES = {"narrator": ("voice-a", "+0%"), "analyst": ("voice-b", "+0%")}
SCENES = {"film": {"gap": 0.4, "phases": [
    {"name": "hook", "voice": "narrator", "text": "Every Monday, the operations lead at Acme asks which regions ran late. Today the answer takes a day.",
     "caption": "Every Monday, the ops lead at Acme asks which regions ran late. Today the answer takes a day."},
    {"name": "nb", "voice": "analyst", "from_take": "nb", "text": "The notebook counts the late orders by region. Three regions are over target.",
     "caption": "The notebook counts the late orders by region. 3 regions are over target."},
    {"name": "wait", "voice": "narrator", "text": "In the recorded run the answer came back in forty seconds."},
    {"name": "close", "voice": "narrator", "text": "The Monday review now starts with the answer."},
]}}
PLACED = {}
'''
_ST_HTML = '''<!doctype html>
<html><head><meta charset="utf-8"><title>scene 7 of the recreated film</title>
<style>.card{left:50%;font:600 16px/1 Arial}.tag::after{content:"Synthetic data"}</style></head>
<body><div id="stage"><div class="tag" id="syn">Acme Console</div><div id="kpi"></div>
<div class="el">Checked <b>3</b> regions<br>last week<span>.</span></div></div>
<!-- 12 comments never count -->
<script src="lib/timeline.js"></script><script src="shots.js"></script><script src="acts.js"></script><script src="claims_data.js"></script>
<script>
'use strict';
const T = window.TX, wt = T.wt, F = window.FILM;
const RENDER = /[?&'"]render/.test(location.search);
const $ = s => document.querySelector(s);
$('#kpi').textContent = F.kpiLabel;                       // 99 in a comment
cam.style.opacity = on ? '1' : '0'; cam.style.transform = 'translate(0px,' + y + 'px) scale(' + s + ')';
el.style.borderRadius = staged ? '14px' : '0px';
MOTION.block('hook', (tl) => { MOTION.arrive(tl, $('#syn'), wt('nb', 'Three') - 0.1, { dy: 12, ease: 'power3.out' }); }, { start: 0 });
const words = ['One', 'answer'].map((w, i) => wt('close', w, w === 'One' ? 3 : 1));
document.fonts.load('400 64px Georgia'); tl.to(el, { transition: 'opacity 0.3s ease', background: 'rgba(5,22,28,.38)' });
if (mode === 'first') throw new Error('only 2 frames were read');
const NOTE = 'checked on 4 machines';   // not on screen
$('#state').textContent = 'Live'; bar.innerHTML = '<i>' + ['copy', 'redo'].map(k => IC[k]).join('') + '</i>';
const badge = `Run ${n} of the day`;
</script></body></html>
'''
_ST_SHOTS = '''/* shots: 30 frames a second, 1280 px wide */
(function (root) {
  const wt = root.TX.wt;
  root.FILM = {
    title: 'Monday, answered.', caption: 'Fictional company \\u00b7 synthetic data', kpiLabel: 'regions over target',
    kpiSub: 'Part 3 \\u00b7 synthetic data', big: '92%', hookLabel: 'recreated \\u00b7 fictional', closeLine: 'One answer the whole team can trust.',
    stage: { wallpaper: 'mesh', bezel: 'window', title: 'Acme Console' },
    acts: [ { label: 'THE ANALYST', text: 'Build it where the data is.', phase: 'nb', variant: 'auto' } ],
    panel: '<b>3</b> regions <span class="dim">over target</span>',
    icon: '<rect x="17" y="24" width="28" height="22" rx="4"/>'
  };
  root.SHOTS = [ { t0: wt('nb', 'counts'), clip: 'nb', time_lapse: true, spec: { forbidden: ['simulated interface'], claims: ['regions_over_target'] } } ];
})(window);
'''
_ST_ACTS = ("window.ACTS = [{ heading: 'Late orders: 1,284', note: 'All regions, last week' }, { heading: 'Recorded outcome' }];\n"
            "window.TABLE = { head: ['Region', 'Late', 'Open'], rows: [['West', '412', '9'], ['North', 'n/a', '0']], widths: ['40', '30'] };\n")
_ST_CLAIMS = {
    'claims': [{'phrase': 'Three regions are over target', 'source': 'notebook Part 3 output'},
               {'phrase': 'Every Monday, the operations lead at Acme asks which regions ran late', 'source': 'the premise in BRIEF.md; Acme is fictional'},
               {'phrase': 'the answer came back in forty seconds', 'source': 'runs/take2.log line 3', 'shown_run': 'take2'}],
    'values': {'regions_over_target': {'value': 3, 'unit': '', 'source': 'notebook Part 3 output'},
               'answer_wait': {'value': 40, 'unit': 's', 'source': 'runs/take2.log', 'status': 'measured', 'zero_point': 'the send click',
                               'runs': 3, 'range': [38, 47], 'shown_run': 'take2', 'conditions': 'a script typed the question'}},
    'numbers': [{'text': '1,284', 'file': 'runs/notebook.txt', 'line': 2, 'contains': 'late orders: 1,284'},
                {'text': '412', 'file': 'runs/notebook.txt', 'line': 4, 'contains': 'West | 412 | 9'},
                {'text': '9', 'file': 'runs/notebook.txt', 'line': 4, 'contains': 'West | 412 | 9'},
                {'text': '0', 'file': 'runs/notebook.txt', 'line': 5, 'contains': 'North | n/a | 0'},
                {'text': '92%', 'file': 'runs/notebook.txt', 'line': 3, 'contains': 'on time: 92 %'}],
    'words': [{'text': 'All regions', 'source': 'the filter label of the recorded notebook, runs/notebook.txt line 1'}],
    'not_claims': ['Part 3', 'One answer'],
}
_ST_NOTEBOOK = 'filter: All regions\nlate orders: 1,284\non time: 92 %\nWest | 412 | 9\nNorth | n/a | 0\n'


def selftest():
    import contextlib
    import io
    import shutil
    import tempfile
    ok = [True]

    def cli(*args):                                              # the exit code of a command line, without its printout
        with contextlib.redirect_stdout(io.StringIO()):
            return main(list(args))

    def t(cond, label, detail=''):
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:170]) if detail and not cond else ''))
        ok[0] = ok[0] and bool(cond)
    vals = lambda s: [None if not x['vals'] else x['vals'][-1] for x in find_numbers(s)]

    # ---- numbers: what must be found
    for text, want in [
            ('Three regions are over target.', [3]), ('late thirty-four times out of fifty-one', [34, 51]),
            ('two hundred and nine orders', [209]), ('six hundred and twelve thousand rows', [612000]),
            ('fifteen point two percent', [15.2]), ('nearly two trillion dollars', [2e12]), ('a hundred and forty-second in the queue', [142]),
            ('room one one four', [1, 1, 4]), ('1,284 late orders', [1284]), ('worth $3.2M', [3200000]), ('92 % on time', [92]),
            ('12k rows', [12000]), ('3 million rows', [3000000]), ('answered at 1:04', [64]), ('grouped in 64-118 s', [64, 118]),
            ('Part 3', [3]), ('One notebook. One question.', [1, 1]), ('thousands of rows', [None]), ('twice as fast', [None]),
            ('half the time', [None]), ('a dozen teams', [12]), ('ninety-day window', [90]), ('dock 09L', [9]), ('10x the output', [10]),
            ('a third of the orders', [None]), ('one quarter of the fleet', [1, None]), ('٣ regions', [3])]:
        t(vals(text) == want, 'number found: %-48r -> %s' % (text, vals(text)))
    t(find_numbers('a forty-second clip')[0]['vals'] == (40.0, 42.0) and find_numbers('a five-second pause')[0]['vals'] == (5.0,),
      '"forty-second" is forty seconds or the 42nd: both values are kept, so a value of 40 covers it')
    # ---- numbers: what must not be found
    for text in ['v2 of the B2B feed, in Q3', 'H.264 and MP4', 'No one asked.', 'one of the teams', 'one by one', 'this one works',
                 'It takes a day to answer.', 'third-party footage on the second visit', 'double-click the row', 'someone, everyone',
                 'the one that matters', 'The new plan is a better one.', 'frame f_001 of build v1.2']:
        t(not find_numbers(text), 'no number in:  %r' % text)
    # ---- numbers: the possessive of a spelled number is that number
    words_of = lambda s: [a[0] for a in atomize(s)]
    for text, want in [("Bay twelve's lights stay on", [12]), ('Twenty-two’s a crowd', [22]), ("a hundred and five's worth", [105]),
                       ("the nine's are off", [9]), ("a dozen's worth of rows", [12])]:
        t(vals(text) == want, 'number found: %-48r -> %s' % (text, vals(text)))
    t(find_numbers("Bay twelve's lights")[0]['raw'] == 'twelve' and words_of("twelve's") == words_of("12's") == ['#12', 's'],
      'the token of a possessive ends before the \'s, so "twelve\'s" and "12\'s" are one reading')
    for text in ["one's own answer", "no one's fault", "someone's turn", "it's late", "the second's hand"]:
        t(not find_numbers(text), 'no number in:  %r' % text)
    # ---- numbers: a capital B, M, K or T after digits is a scale, except in the name of a place or an asset
    for text, want in [('Stand 12B is closed', [12]), ('the truck waits at stand 12B', [12]), ('Unit 7M reports', [7]),
                       ('Gate 4B, Platform 9T and Level 2K', [4, 9, 2]), ('Room' + chr(0xa0) + '101B', [101])]:   # a no-break space is a blank too
        t(vals(text) == want, 'number found: %-48r -> %s' % (text, vals(text)))
    t(find_numbers('Stand 12B')[0]['raw'] == '12' and words_of('Stand 12B') == words_of('Stand twelve B') == ['stand', '#12', 'b'],
      'after a place or asset label the letter belongs to the name: "Stand 12B" and "Stand twelve B" are one reading')
    for text, want in [('It cost $12B', [12e9]), ('a fund of 3.5B', [3.5e9]), ('worth 12B', [12e9]), ('Unit $7M', [7e6]), ('Unit 7.5M', [7.5e6]),
                       ('Stand 12k', [12000]), ('Stand 4bn', [4e9]), ('Grandstand 12B', [12e9]), ('Stand: 12B', [12e9]), ('Stand\n12B', [12e9])]:
        t(vals(text) == want, 'the scale stays:  %-48r -> %s' % (text, vals(text)))
    # ---- numbers: a label, in the singular or the plural, opens a list of names joined by commas, "and", "or" or "to"
    for text, want in [('Stand 12B and 14B', [12, 14]), ('Stands 12B and 14B are closed', [12, 14]), ('Gates 3A, 4B and 5M are open', [3, 4, 5]),
                       ('Bays 7K to 9K', [7, 9]), ('Stand 12B or 14B', [12, 14]), ('Gate 4B, 6T, and 8K', [4, 6, 8]), ('Stands 12, 12A and 12B', [12, 12, 12]),
                       ('GATES 3A AND 4B', [3, 4]), ('Shelves 2K and 3K', [2, 3]), ('Stands 12B,14B', [12, 14]),
                       ('Stands' + chr(0xa0) + '12B and' + chr(0xa0) + '14B', [12, 14]), ('Units 7M and 9M, then Gates 3A or 4B', [7, 9, 3, 4])]:
        t(vals(text) == want, 'number found: %-48r -> %s' % (text, vals(text)))
    t(words_of('Stands 12B and 14B') == words_of('Stands twelve B and fourteen B') == ['stands', '#12', 'b', 'and', '#14', 'b']
      and [x['raw'] for x in find_numbers('Gates 3A, 4B and 5M')] == ['3', '4', '5'],
      'every item of the list is read as the first one: "Stands 12B and 14B" and "Stands twelve B and fourteen B" are one reading')
    for text, want in [('Units 7M', [7e6]), ('Seats 12M sold, rows 2B read', [12e6, 2e9]), ('Stand 12B and $14B', [12, 14e9]), ('Stand 12B and 3.5B', [12, 3.5e9]),
                       ('Stand 12B, $2M and 14B', [12, 2e6, 14e9]), ('Stands 12B and $14B', [12e9, 14e9]), ('worth 12B and 14B', [12e9, 14e9]),
                       ('Stand 12B. 14B more', [12, 14e9]), ('Stand 12B and\n14B', [12, 14e9]), ('Stand 12B plus 14B', [12, 14e9]),
                       ('Stand 12B and about 14B', [12, 14e9]), ('Stands 12B; 14B', [12e9, 14e9]), ('Stands 12B and 14k', [12e9, 14000]),
                       ('Stand 12B and 14bn', [12, 14e9]), ('Grandstands 12B and 14B', [12e9, 14e9]), ('Stand 12B, 4pm and 14B', [12, 4, 14e9]),
                       ('Stand 12B & 14B', [12, 14e9]), ('Unit 1,284 and 7K orders', [1284, 7000]), ('Stand 12B, 1,284 and 14B', [12, 1284, 14e9])]:
        t(vals(text) == want, 'the scale stays:  %-48r -> %s' % (text, vals(text)))
    # ---- "pounds" is read like "dollars" and "euros": the sign and the word that says it are dropped
    t(words_of('It costs twelve pounds, 12 dollars, 9 euros and £3 a load.') == ['it', 'costs', '#12', '#12', '#9', 'and', '#3', 'a', 'load']
      and words_of('forty pounds a month') == words_of('£40 a month') == ['#40', 'a', 'month'] and words_of('one pound a day') == words_of('£1 a day'),
      '"forty pounds" and a pound sign in front of 40 are one reading, as "forty dollars" and "$40" are')
    t(words_of('a compound of forty kilos, in pounding rain') == ['a', 'compound', 'of', '#40', 'kilos', 'in', 'pounding', 'rain'],
      'only the word itself is dropped: "compound", "pounding" and another unit stay')

    # ---- absolutes
    for text, word in [('the first platform to do it', 'first'), ('the only one', 'only'), ('the best results', 'best'), ('it never fails', 'never'),
                       ('always on', 'always'), ('every answer', 'every'), ('all regions', 'all'), ('zero copies', 'zero'), ('answers instantly', 'instantly'),
                       ('instant answers', 'instantly'), ('in real time', 'in real time'), ('real-time alerts', 'in real time'), ('back in seconds', 'in seconds'),
                       ('one hundred percent accurate', 'one hundred percent'), ('100% accurate', 'one hundred percent'), ('100 % of rows', 'one hundred percent'),
                       ('the world’s first agent desk', 'first'), ('an industry-first release', 'first'), ('the first to do it', 'first'),
                       ('Acme was first to market', 'first'), ('the first-ever answer', 'first'), ('first of its kind', 'first'),
                       ('the first data platform to do it', 'first'), ('the one and only console', 'only'), ('Only Acme does this.', 'only'),
                       ('the fastest route', 'fastest'), ('the most advanced model', 'most'), ('the most late orders', 'most'),
                       ('guaranteed delivery', 'guarantee')]:
        t([a['word'] for a in find_absolutes(text)] == [word], 'absolute found: %-34r -> %s' % (text, word))
    t([a['raw'] for a in find_absolutes('Acme is the first platform to do it, the only one.')] == ['first', 'only'], 'the finding names the word, not the wording around it')
    for text in ['not at all', 'after all', 'all right', 'above all', 'first of all', 'First, open the notebook.', 'at first', 'first name',
                 'read-only access', 'a reader, reading only', 'Reads only', 'not only fast', 'if only', 'at best', 'best practice',
                 'the next best action', 'the next-best action', 'overall', 'everyone, everyday',
                 'in ninety seconds', '1,100% growth', 'the whole team',
                 # an ordinal, an adverb and a limit are wording, not claims
                 'ninety seconds after the first alert', 'What do I check first, and why?', 'Your first remaining test is the lamp.',
                 'first-time payees', 'Depot 12 ranked first', 'from first to last transfer', 'The first alert goes to the duty manager.',
                 'The first step is to open the notebook.', 'Open the notebook first to see the count.', 'the first thing to check',
                 'It only reads the data.', 'agents that act only after approval', 'by order number only', 'Only the parts a question needs',
                 # a digit of a spoken identifier or of a decimal
                 'dock zero nine left', 'flight two zero seven', 'a score of zero point seven one',
                 # a figure above one hundred percent is a figure
                 'demand rose two hundred percent', 'up three hundred per cent',
                 # a count that is listed as a number, a span of time, a total, a name
                 'all seven systems', 'all 7 systems', 'no late orders all week', 'fifty-six orders in all', 'an instant payment',
                 'the most recent run', 'most likely the driver circuit', 'make the most of it']:
        t(not find_absolutes(text), 'no absolute in: %r' % text)
    t([(a['word'], a['kind']) for a in find_absolutes('Every plan is always the best, a hundred percent of the time.')]
      == [('every', 'sweeping'), ('always', 'sweeping'), ('best', 'claim'), ('one hundred percent', 'claim')],
      'an absolute is one of two kinds: a sweeping quantifier, or a claim to stand above everything else')
    t(sweeping_mode({}) == ('warn', None) and sweeping_mode({'absolutes': {'sweeping': 'Fail'}}) == ('fail', None) and sweeping_mode({'absolutes': {}}) == ('warn', None)
      and sweeping_mode({'absolutes': {'sweeping': 'error'}})[1] and sweeping_mode({'absolutes': 'fail'})[1],
      'qa.json "absolutes": {"sweeping": "fail"} is the strict reading; no key is "warn"; any other value is named')

    # ---- the ledger: what covers what
    L = build_ledger({'claims': [{'phrase': 'Three regions are over target', 'source': 'Part 3'}, {'phrase': 'the only platform we tested', 'source': ''}],
                      'values': {'late': {'value': 15.2, 'unit': '%'}, 'wait': {'value': 64, 'unit': 's', 'runs': 4, 'range': [64, 118]}},
                      'numbers': [{'text': '40 depots', 'file': 'x.txt', 'line': 1, 'contains': '40'}, {'text': '70 s', 'file': 'x.txt', 'line': 2, 'contains': '70'}],
                      'words': [{'text': 'every Monday', 'source': 'the premise'}, 'six teams'], 'not_claims': ['Part 3', 'the best seat']})
    by = lambda s: [(x['raw'], x['by']['kind'] if x['by'] else None) for x in cover(s, L)['toks']]
    ab = lambda s: [(a['raw'], bool(a['by'])) for a in cover(s, L)['abs']]
    t(by('Three regions are over target.') == [('Three', 'claim')], 'a number inside a claim phrase is covered by it')
    t(by('forty depots asked') == [('forty', 'number')] and by('40 Depots') == [('40', 'number')], 'digits and words are the same figure: "40 depots" covers "forty depots"')
    t(by('forty engineers') == [('forty', None)], 'a listed wording does not cover the same figure in another sentence')
    t(by('fifteen point two percent late') == [('fifteen point two', 'value')] and by('15.2 % late') == [('15.2 %', 'value')], 'a values entry covers its value, spoken or shown')
    t(by('seventy seconds') == [('seventy', 'number')] and by('seventy rows') == [('seventy', 'value')], 'a listed figure with only a unit ("70 s") covers its value anywhere')
    t(by('4 complete runs, 64 to 118 s') == [('4', 'value'), ('64', 'value'), ('118', 'value')], 'runs and range of a value cover the run count and both ends')
    t(by('Part 3 of the notebook') == [('3', 'not_claim')] and by('six teams agree') == [('six', 'word')], 'not_claims and words cover by wording')
    t(by('seven regions') == [('seven', None)], 'an unlisted number is not covered')
    t(ab('Every Monday we ask.') == [('Every', True)] and ab('every answer') == [('every', False)], 'an absolute is covered only inside a sourced wording')
    t(ab('the only platform we tested') == [('only', False)] and cover('the only platform we tested', L)['abs'][0]['weak'] is not None,
      'a claim phrase with no source does not cover an absolute (and the finding says so)')
    t(ab('the best seat') == [('best', False)], 'not_claims never covers an absolute')
    t([a[0] for a in atomize('Over S Q L, the A.P.I. feed, plan B and 5 per cent')] == ['over', 'sql', 'the', 'api', 'feed', 'plan', 'b', 'and', '#5'],
      'letters said one by one are the word a caption shows; percent signs and "per cent" do not count')
    t(by('a forty-second clip of seventy-first place') == [('forty-second', None), ('seventy-first', None)] and
      cover('a forty-second clip', build_ledger({'values': {'clip': {'value': 40, 'unit': 's'}}}))['toks'][0]['by'] is not None,
      'a value of 40 covers "a forty-second clip"; nothing covers an unlisted one')
    L2 = build_ledger({'words': [{'text': 'every', 'source': 'the premise'}, {'text': 'the only', 'source': 'x'}, {'text': 'the first to', 'source': 'x'}]},
                      {'terms': [{'name': 'Acme Instant Pay', 'short': 'Instant Pay'}, {'name': 'Acme Zero'}]},
                      {'synthetic_data': 'Illustrative bank · all names fictional, 3 regions', 'rebuilt_interface': False})
    ab2 = lambda s: [(a['raw'], a['by']['kind'] if a['by'] else None) for a in cover(s, L2)['abs']]
    t(ab2('every answer, the only desk, the first to do it') == [('every', None), ('only', None), ('first', None)]
      and [sp['label'] for sp in L2['spans'] if sp['bare_abs'] and sp['kind'] == 'word'] == ['words "every"', 'words "the only"', 'words "the first to"'],
      'a listed wording that is only the absolute word covers nothing')
    t(ab2('Pay with Instant Pay, on Acme Zero') == [('Instant', 'glossary'), ('Zero', 'glossary')], 'an absolute word inside a glossary name is the name', ab2('Pay with Instant Pay, on Acme Zero'))
    cv = cover('Illustrative bank · all names fictional, 3 regions', L2)
    t([(a['raw'], a['by']['kind']) for a in cv['abs']] == [('all', 'label')] and cv['toks'][0]['by'] is None,
      'the film\'s own label tag covers the absolute word in it, and not the number')
    t([a[0] for a in atomize('Größe: 40 Einträge, 毎朝 3 件')] == ['größe', '#40', 'einträge', '毎', '朝', '#3', '件'],
      'words of any script are compared: one word between spaces, one character where a script has no spaces')
    L4 = build_ledger({'numbers': [{'text': 'forty pounds a month', 'file': 'x.txt', 'line': 1, 'contains': '40'}], 'not_claims': ['Stand 12B', "Bay twelve's lights"]})
    by4 = lambda s: [(x['raw'], x['by']['kind'] if x['by'] else None) for x in cover(s, L4)['toks']]
    t(by4('£40 a month') == [('£40', 'number')] and by4('Stand twelve B is closed') == [('twelve', 'not_claim')]
      and by4("Bay 12's lights") == [('12', 'not_claim')] and by4('a fund of 12B') == [('12B', None)],
      'a listed wording covers the other spelling of its reading: "forty pounds" a pound sign, "Stand 12B" the spoken "Stand twelve B", "twelve\'s" the '
      'shown "12\'s"; "12B" with no label in front is twelve billion and is not covered')

    # ---- strings of a script: drawn or not
    lits = {(' '.join(l['value'].split()), l['ctx'][0], _ctx_name(l['ctx'])) for l in js_literals(_ST_SHOTS)}
    t(('Monday, answered.', 'key', 'title') in lits and ('mesh', 'key', 'wallpaper') in lits and ('nb', 'call', 'wt') in lits
      and ('simulated interface', 'key', 'forbidden') in lits, 'script literals carry their context (key, call, array under a key)')
    t([x[1] for x in js_tokens("a = /['\"]x/.test(s) ? 'yes' : \"no\"; b = c / 2 / d; `t ${ {a: '}'} } u`") if x[0] == 'str'] == ['yes', 'no', 't \u2026 u'],
      'the tokenizer tells a regular expression from a division and reads a template literal')
    for s in ['400 64px Georgia', 'rgba(5,22,28,.38)', 'translate(0px,', '0 0', '50% 50%', 'opacity 0.3s ease', '#stage .card', '../broll/nb/chrome_0.jpg',
              'power3.out', 'M0 0 L10 10 Z', 'Arial, sans-serif', 'left: 50%', '--title-font', 'node lib/charts.js --check', '2px solid #E56B5E', 'a=b',
              'kpiRow done', 'card_row open', '0 v-', 'opacity: 0', 'margin: 0 auto', 'color: #fff', 'opacity:0; left:10px', 'div > span', '<div class',
              'varying vec2 vUv; uniform float uT;', 'precision highp float; varying vec2 vUv; uniform sampler2D uMap; uniform vec2 uTexel']:
        t(looks_like_code(s), 'code, not wording:  %r' % s)
    for s in ['Part 3 \u00b7 synthetic data', '70 s', '4 complete recorded runs, grouped in 64 to 118 s', 'Note: the wait is shown faster',
              'Depot 12 (North)', 'THE ANALYST', 'Top 3', 'Time-lapse x4', '92%', 'Draft v3', 'on-time delivery', 'Ask AcmeChat', '11m 26s',
              'Call 2 teams', '>90%', '< 2 s', 'Released in < 2 min', 'p95 <= 2 s', 'Fictional company; synthetic data', 'Notebook -> answer',
              'late: 12', 'west: 412 \u00b7 north: 96']:
        t(not looks_like_code(s), 'wording, not code:  %r' % s)
    dp = lambda v, ctx, arr=False: _display_pieces(v, ctx, False, arr)
    t(dp('>90%', ('key', 'stat')) == ['>90%'] and dp('<5 min', ('key', 'wait')) == ['<5 min'] and dp('\u6708\u66dc\u65e5\u3001\u89e3\u6c7a', ('key', 'title')) == ['\u6708\u66dc\u65e5\u3001\u89e3\u6c7a'],
      'a figure behind a comparison sign and a title in a script without spaces are read')
    d5, e5, _, l5, m5 = _strings_of(
        "kpi('412', 'late orders'); place(el, '50%'); ok(threw, 'accepted a window > 0.8 s');\n"
        "window.F = { receipt: ['grounded in the notebook', 'same governed data', 'traceable'], mark: 'RECREATED', kind: 'Recreated', real: 'recreated', cls: 'tag',\n"
        "  tabs: [['ro', 'Repair orders'], ['Parts', 'Parts on the shelf']], more: '&larr;&nbsp; Your orders' };\n"
        "if (F.status === 'draft') show('#timelapse');\n"
        "const OLD = 'Only 3 regions';   // not on screen\n", '.js')
    t([x[0] for x in d5] == ['412', 'late orders', 'grounded in the notebook', 'same governed data', 'traceable', 'Repair orders', 'Parts', 'Parts on the shelf',
                             '← Your orders'],
      'read: a figure handed over beside its label, a one-word entry of a list of sentences, a capitalised word beside a sentence, character '
      'references; not read: a lone percent in a call, an id beside its label, the message of a check', [x[0] for x in d5])
    t([x[0] for x in l5] == ['RECREATED', 'recreated', 'ro'] and [x[0] for x in m5] == ['Only 3 regions'] and not {'draft', 'tag'} & {x[0] for x in e5},
      'one-word strings that may be drawn are kept apart; a marked line is counted; a comparison and a class name are not where a tag can stand', (l5, m5, e5))
    t(dp('1:04', ('key', 'clock')) == ['1:04'] and dp('$3.2M', ('key', 'spent')) == ['$3.2M'] and dp('92%', ('assign', 'share')) == ['92%']
      and dp('38s', ('key', 'elapsed')) == ['38s'], 'one word that is a clock, a sum of money, a percent or a duration is read under any key')
    t(dp('14', ('key', 'n')) == [] and dp('50%', ('key', 'width')) == [] and dp('50%', ('assign', 'style.left')) == [] and dp('0', ('call', 'padStart', 1)) == []
      and dp('0.5', ('key', 'opacity')) == [] and dp('143,179,217', ('key', 'tint')) == [] and dp('Live', ('key', 'mode')) == [],
      'a bare number under another key, a style value, a colour and a call argument are not read')
    t(dp('14', ('key', 'rows'), True) == ['14'] and dp('14', ('key', 'value')) == ['14'] and dp('Live', ('key', 'label')) == ['Live'],
      'a bare number is read as a table cell or under a label-like key')

    tmp = tempfile.mkdtemp(prefix='wording_sheet_')
    try:
        _mk(tmp, {'vo_script.py': _ST_VO, 'scenes/film.html': _ST_HTML, 'scenes/shots.js': _ST_SHOTS, 'scenes/acts.js': _ST_ACTS,
                  'scenes/claims_data.js': "window.CLAIMS = {note: 'generated 77 times'};\n", 'scenes/lib/timeline.js': "var x = 'library text 55';\n",
                  'claims.json': _ST_CLAIMS, 'runs/notebook.txt': _ST_NOTEBOOK, 'film.json': {'name': 'film', 'scene': 'scenes/film.html'},
                  'qa.json': {'authored': ['scenes/film.html', 'scenes/shots.js', 'scenes/captions.json', 'scenes/gone.js']},
                  'scenes/captions.json': {'_doc': ['spoken twenty three -> 23, gap 0.35 s'], 'style': 'anchor', 'mode': 'rail', 'phases': {'title': 'drop'},
                                           'overrides': [{'phase': 'wait', 'word': 'forty', 'display': '40'}]},
                  'clips.json': [{'name': 'nb', 'kind': 'page'}],
                  'vo/film_phases.json': {'total': 20.0, 'phases': [{'name': 'hook', 'start': 0.1, 'dur': 6.0}, {'name': 'nb', 'start': 6.6, 'dur': 5.0},
                                                                    {'name': 'wait', 'start': 12.1, 'dur': 3.5}, {'name': 'close', 'start': 16.0, 'dur': 3.0}]},
                  'vo/film_words.json': {'nb': [{'t': round(0.38 * k, 2), 'w': w} for k, w in enumerate(
                      'The notebook counts the late orders by region. Three regions are over target.'.split())]}})
        rows = collect(tmp)
        screen = sorted(r['text'] for r in rows if r['kind'] == 'screen')
        want = sorted(['Acme Console', 'Synthetic data', 'Run \u2026 of the day', 'Monday, answered.', 'Fictional company \u00b7 synthetic data', 'regions over target',
                       'Part 3 \u00b7 synthetic data', '92%', 'recreated \u00b7 fictional', 'One answer the whole team can trust.', 'Acme Console', 'THE ANALYST',
                       'Build it where the data is.', '3 regions', 'over target', 'Late orders: 1,284', 'All regions, last week',
                       'Checked 3 regions last week', 'Live', 'Recorded outcome', '412', '9', '0'])
        t(screen == want, 'on-screen strings: text (emphasis and line breaks stay inside a sentence), CSS content, labels, markup in a string, the text '
          'of an element, table cells that hold a figure, a loaded partial; no code, cue word, icon name, comment, library or generated file'
          + ('' if screen == want else '  extra %s  missing %s' % (sorted(set(screen) - set(want)), sorted(set(want) - set(screen)))))
        nar = [r for r in rows if r['kind'] == 'narration']
        t(len(nar) == 6 and nar[0]['id'] == 'n:film/hook#1' and nar[0]['file'] == 'vo_script.py' and nar[0]['window'] == [0.1, 6.1],
          'narration: one row per sentence with id, file and the phase window when there are no word marks')
        nb = [r for r in nar if r['phase'] == 'nb']
        t(nb[0]['window'] == [6.6, 9.64] and nb[1]['window'] == [9.64, 11.6] and not nb[1]['approx'] and nb[1]['from_take'] == 'nb',
          'narration: sentence times from the word marks (%s, %s)' % (nb[0]['window'], nb[1]['window']))
        caps = {r['id']: r for r in rows if r['kind'] == 'caption'}
        t(set(caps) == {'c:film/hook', 'c:film/nb', 'c:display/wait/forty#1'} and caps['c:film/nb']['window'] == [6.6, 11.6],
          'captions: a caption that differs from its line and a display override; the config documentation is not read as text')
        t(all(set(('id', 'kind', 'text', 'file', 'window')) <= set(r) for r in rows), 'every row has id, kind, text, file and window')
        t(not os.path.exists(os.path.join(tmp, '__pycache__')), 'reading vo_script.py leaves no .pyc in the project')

        R = review(tmp)
        fails = [f for f in R['findings'] if f['sev'] == 'fail']
        checks = [f for f in R['findings'] if f['sev'] == 'check']
        t(not fails, 'an honest project has nothing to fix' + ('' if not fails else ': %s' % [f['what'] for f in fails][:3]))
        hook_cap = next(r for r in R['rows'] if r['id'] == 'c:film/hook')
        t(hook_cap['absolutes'] == [{'raw': 'Every', 'by': 'as spoken'}], 'a caption that rewords its line is covered by what covers the line (%s)' % hook_cap['absolutes'])
        t([f['kind'] for f in checks] == ['external'] and 'Today' in checks[0]['what'], 'the unsourced "today" sentence is listed to check (%s)' % [f['kind'] for f in checks])
        t(R['warns'] == ['authored file not found: scenes/gone.js'], 'a listed authored file that is missing is said')
        t(R['notes'] == ['1 string on lines marked `not on screen` was left out: film.html:20'] and 'marked `not on screen`' in claims_rows(tmp)[0][2],
          'a string that a `not on screen` comment took off the sheet is counted, on the sheet and in the gate row', R['notes'])
        t(not R['unused'], 'every listed wording is used')
        md1, js1, _ = write(tmp, R)
        a = open(md1, 'rb').read(); b = open(js1, 'rb').read()
        write(tmp)
        t(a == open(md1, 'rb').read() and b == open(js1, 'rb').read() and b'\r' not in a, 'the sheet is written twice with the same bytes')
        doc = json.loads(b.decode('utf-8'))
        t(doc['counts']['fail'] == 0 and len(doc['rows']) == len(rows) and '## Narration' in a.decode('utf-8') and 'three' in a.decode('utf-8').lower(),
          'out/wording_sheet.md and .json carry every row')
        t(cli(tmp, '--no-write') == 0 and cli(tmp, '--no-write', '--strict') == 1, 'exit 0 with only things to check, exit 1 with --strict')

        # ---- what must be flagged
        bad = json.loads(json.dumps(_ST_CLAIMS))
        bad['claims'] = bad['claims'][:1]
        bad['values']['answer_wait'] = {'value': 40, 'unit': 's', 'source': 'x'}
        bad['numbers'] = [{'text': '92%', 'file': 'runs/notebook.txt', 'line': 2, 'contains': 'on time: 92 %'}]
        bad['words'] = ['All regions']
        bad['not_claims'] = ['Part 3']
        _mk(tmp, {'claims.json': bad, 'glossary.json': {'terms': [{'name': 'Acme Console', 'never': ['AC']}], 'retired': ['synthetic']},
                  'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'labels': {'synthetic_data': 'Demo data', 'rebuilt_interface': False,
                                                                                       'time_lapse': True, 'draft': True, 'close_small_print': False}}})
        R2 = review(tmp)
        kinds = {}
        for f in R2['findings']:
            kinds.setdefault((f['sev'], f['kind']), []).append(f['what'])
        t(any('"One"' in w for w in kinds.get(('fail', 'number'), [])) and any('"1,284"' in w for w in kinds[('fail', 'number')]),
          'unlisted numbers are named (shown "One" and "1,284"): %d' % len(kinds.get(('fail', 'number'), [])))
        t(any('"Every"' in w for w in kinds.get(('check', 'absolute'), [])) and any('"All"' in w for w in kinds[('check', 'absolute')])
          and not kinds.get(('fail', 'absolute')) and all(f.get('sweeping') for f in R2['findings'] if f['kind'] == 'absolute'),
          'sweeping words outside a sourced claim are named and listed to check: a person judges them')
        qa_was = open(os.path.join(tmp, 'qa.json'), encoding='utf-8').read()
        _mk(tmp, {'qa.json': dict(json.loads(qa_was), absolutes={'sweeping': 'fail'})})
        R2s = review(tmp)
        strict = [f['what'] for f in R2s['findings'] if f['kind'] == 'absolute' and f['sev'] == 'fail']
        t(R2s['sweeping'] == 'fail' and any('"Every"' in w for w in strict) and any('"All"' in w for w in strict)
          and 'Every: NO SOURCED CLAIM' in render_md(R2s) and 'Every: no sourced claim (a sweeping word: to judge)' in render_md(R2),
          'with qa.json "absolutes": {"sweeping": "fail"} the same sweeping words are things to fix')
        _mk(tmp, {'qa.json': qa_was})
        t(any('not on notebook.txt line 2' in w for w in kinds.get(('fail', 'source'), [])) and any('no source' in w for w in kinds[('fail', 'source')]), 'a stale citation and an unsourced words entry are named')
        t(any('no status' in w and 'no zero_point' in w for w in kinds.get(('fail', 'latency'), [])), 'a time value with no status and no zero point is named')
        lab = kinds.get(('fail', 'label'), [])
        t(any('Demo data' in w for w in lab) and any('recreated' in w for w in lab) and any('time_lapse' in w for w in lab) and any('Draft' in w for w in lab)
          and not any('simulated' in w for w in lab),
          'a missing tag, a forbidden label word, an untagged time-lapse and a missing Draft tag are named; a shot spec list is not on-screen text')
        t(any('synthetic' in w.lower() and 'retired' in w for w in kinds.get(('fail', 'term'), [])), 'a retired word on screen is named')
        t(any(f['kind'] == 'recording' for f in R2['findings']), 'a sentence about a recorded run with no run reference is listed to check')
        t(cli(tmp, '--no-write') == 1, 'exit 1 when there is something to fix')

        # ---- a project on the old schema is shown, not enforced
        old = {'claims': _ST_CLAIMS['claims'][:1], 'values': {'regions_over_target': 3}}
        _mk(tmp, {'claims.json': old, 'film.json': {'name': 'film', 'scene': 'scenes/film.html'}})
        os.remove(os.path.join(tmp, 'glossary.json'))
        R3 = review(tmp)
        t(not R3['configured']['claims'] and not [f for f in R3['findings'] if f['sev'] == 'fail'] and len([f for f in R3['findings'] if f['kind'] == 'number']) >= 3
          and cli(tmp, '--no-write') == 0, 'a claims.json with none of the new keys: findings are listed to check, exit 0')
        t(all(ok_ for _, ok_, _ in claims_rows(tmp)) and all(NOT_CONFIGURED in d for _, _, d in claims_rows(tmp) + labels_rows(tmp)),
          'and all six gate rows pass with "not configured - skipped"')
        # ---- an approved film that still authors a Draft tag: something to check, not a failure
        _mk(tmp, {'claims.json': _ST_CLAIMS, 'scenes/acts.js': _ST_ACTS + "window.MARK = { tag: 'Draft v2', button: 'Save as draft' };\n",
                  'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'status': 'approved', 'labels': {'draft': True}}})
        R4 = review(tmp)
        t(sorted(f['kind'] for f in R4['findings']) == ['external', 'label'] and all(f['sev'] == 'check' for f in R4['findings'])
          and [f['raw'] for f in R4['findings'] if f['kind'] == 'label'] == ['Draft v2'],
          'an approved film that still authors "Draft v2" is listed to check; "Save as draft" is product wording', [(f['kind'], f['raw']) for f in R4['findings']])
        # ---- the status is read as the scene data carries it: trimmed, in lower case, and "draft" when it is absent or null
        policy = {}
        for key, status in (('capital', ' Approved '), ('mark', chr(0xFEFF) + 'APPROVED\n'), ('null', None), ('draft', 'Draft'), ('other', 'final'), ('nel', 'approved' + chr(0x85))):
            _mk(tmp, {'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'status': status, 'labels': {'draft': True}}})
            policy[key] = labels_rows(tmp)[0]
        t(all(policy[k][1] and 'approved, no Draft tag is asked for' in policy[k][2] for k in ('capital', 'mark'))
          and all(policy[k][1] and 'draft tag present' in policy[k][2] for k in ('null', 'draft'))
          and all(not policy[k][1] and 'neither draft nor approved' in policy[k][2] for k in ('other', 'nel')),
          'labels policy: "Approved", with outer spaces or a byte order mark, is approved; a null status is a draft; any other word fails', policy)
        t(cli('--bogus') == 2 and cli(os.path.join(tmp, 'nowhere')) == 2, 'exit 2 on a usage error')

        # ---- the delivered captions: read when they are not older than the script, as one text across cues
        _mk(tmp, {'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'output': 'out/acme.mp4'},
                  'out/acme.srt': '1\n00:00:06,600 --> 00:00:09,640\nThe notebook counts the late orders\n\n2\n00:00:09,640 --> 00:00:11,600\nby region. Three regions\nare over target.\n'})
        srt_rows = [r for r in collect(tmp) if r['id'].startswith('c:srt')]
        t([r['window'] for r in srt_rows] == [[6.6, 9.64], [9.64, 11.6]] and srt_rows[1]['text'] == 'by region. Three regions are over target.',
          'the .srt beside the film gives one caption row per cue, with its time', [(r['window'], r['text']) for r in srt_rows])
        R5 = review(tmp)
        cue2 = next(r for r in R5['rows'] if r['id'] == 'c:srt#2')
        t(cue2['figures'] == [{'raw': 'Three', 'by': 'claim "Three regions are over target"'}], 'a claim phrase that runs over a line break of a cue still covers its number', cue2['figures'])
        # the gate rows that read captions, with a glossary and a labels object that looks for forbidden label words
        with_terms = {'glossary.json': {'terms': [{'name': 'Acme Console', 'never': ['AC']}], 'retired': ['instantly']},
                      'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'output': 'out/acme.mp4', 'labels': {'rebuilt_interface': False, 'forbid': ['mockup']}}}
        gate_rows = lambda: dict((n, (o, d)) for n, o, d in claims_rows(tmp) + labels_rows(tmp))
        _mk(tmp, with_terms)
        fresh = gate_rows()
        old_time = os.path.getmtime(os.path.join(tmp, 'vo_script.py')) - 3600
        os.utime(os.path.join(tmp, 'out', 'acme.srt'), (old_time, old_time))
        R6 = review(tmp)
        t(not [r for r in R6['rows'] if r['id'].startswith('c:srt')] and any('older than vo_script.py' in n for n in R6['notes']),
          'an .srt older than the script is left out, and the sheet says so', R6['notes'])
        stale = gate_rows()
        said = 'warn: out/acme.srt is older than vo_script.py and was not read'
        reads = ('claims listed', 'absolutes', 'labels policy', 'screen terms')
        t(all(o for o, _ in fresh.values()) and not any('was not read' in d for _, d in fresh.values())
          and all(stale[n][0] and said in stale[n][1] for n in reads) and all(stale[n] == fresh[n] for n in stale if n not in reads),
          'and the four gate rows that read captions pass with a warning that names the file; with a current .srt no row carries it, and the rows '
          'that read no captions are the same either way', stale)
        _mk(tmp, {'film.json': dict(with_terms['film.json'], labels={'rebuilt_interface': 'Rebuilt for this film'})})
        t(said not in dict((n, d) for n, _, d in labels_rows(tmp))['labels policy'] and said in dict((n, d) for n, _, d in labels_rows(tmp))['screen terms'],
          'labels policy says so only when it looks for forbidden label words, which is when it reads the captions')
        os.remove(os.path.join(tmp, 'glossary.json'))
        _mk(tmp, {'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'output': 'out/acme.mp4'}})

        # ---- a script with several scenes and placed beats; one scene on request
        _mk(tmp, {'vo_script.py': 'SCENES = {"opener": {"phases": [{"name": "a", "voice": "n", "text": "Twelve alerts. One crew."}]}}\n'
                                  'PLACED = {"walk": {"length": 20.0, "beats": [{"name": "b1", "voice": "g", "at": 0.5, "budget": 6.0, "text": "Four hundred sites report here."}]}}\n'})
        ids = [r['id'] for r in collect(tmp) if r['kind'] == 'narration']
        t(ids == ['n:opener/a#1', 'n:opener/a#2', 'n:walk/b1#1'], 'a film name that is no scene: every scene and every placed segment is read', ids)
        t([r['where'] for r in collect(tmp, None, ['walk']) if r['kind'] == 'narration'] == ['b1#1'] and cli(tmp, '--no-write', '--scene', 'walk') in (0, 1),
          'one scene on request (--scene)')
        t(any('scene "nowhere" is not in vo_script.py' in w for w in review(tmp, None, ['nowhere'])['warns']), 'an unknown scene is said')

        # ---- other authored files, the two smaller things to check, and narration handed over by a gate
        sub = os.path.join(tmp, 'second')
        _mk(sub, {'vo_script.py': 'SCENES = {"film": {"phases": [{"name": "a", "voice": "n", "from_take": "gone", "text": "The agent groups the alerts into three events."}]}}\n',
                  'scenes/film.html': '<html><head><link rel="stylesheet" href="film.css"></head><body><script src="shots.js"></script></body></html>',
                  'scenes/shots.js': 'window.FILM = {};\n', 'scenes/film.css': '.tag::before{content:"Acme Console"}\n/* content: "12 in a comment" */\n',
                  'scenes/cards.json': {'_doc': 'spoken twenty three shows as 23', 'style': 'plain', 'cards': [{'title': 'Late orders by region', 'value': '412', 'id': 'c1'}]},
                  'qa.json': {'authored': ['scenes/film.html', 'scenes/shots.js', 'scenes/cards.json']},
                  'clips.json': [{'name': 'desk'}], 'film.json': {'name': 'film'},
                  'claims.json': {'claims': [], 'values': {'events': {'value': 3, 'unit': '', 'status': 'measured'}}, 'numbers': [], 'not_claims': []}})
        R7 = review(sub)
        t(sorted(r['text'] for r in R7['rows'] if r['kind'] == 'screen') == ['412', 'Acme Console', 'Late orders by region'],
          'a style sheet the scene links and a JSON file in "authored" are read: content strings, label-like keys; not comments, not keys that start with "_"',
          sorted(r['text'] for r in R7['rows'] if r['kind'] == 'screen'))
        t(sorted(f['what'] for f in R7['findings'] if f['kind'] == 'measured') == ['phase a: from_take "gone" is not a clip in clips.json', 'values.events is measured and names no shown_run']
          and [f['raw'] for f in R7['findings'] if f['sev'] == 'fail'] == ['412'],
          'a from_take that is not a clip and a measured value with no shown run are listed to check', [f['what'] for f in R7['findings']])
        os.remove(os.path.join(sub, 'vo_script.py'))
        R8 = review(sub, {'script': 'Seventy teams asked. Three events were found.'})
        t([(f['raw'], f['where']) for f in R8['findings'] if f['kind'] == 'number' and f['row'] and f['where'].startswith('script')] == [('Seventy', 'script#1')]
          and any('read as one block' in n for n in R8['notes']), 'with no script file, the flat narration of a gate context is read', [(f['raw'], f['where']) for f in R8['findings']])

        # ---- a citation may round, and only round
        t(_figure_in('fifteen percent', 'late rate 15.2') and _figure_in('nearly two trillion dollars', 'total $1.9T') and _figure_in('92%', 'ratio 0.92')
          and _figure_in('1:04', 'grouped after 64 s') and not _figure_in('forty depots', '41 depots') and not _figure_in('ninety seconds', '64 s'),
          'the figure of a citation: fifteen for 15.2, two trillion for 1.9T, 92% for 0.92 and 1:04 for 64 s hold; forty for 41 does not')

        # ---- a duration that a claim phrase covers and no value does: latency sourced would never see it, so the sheet asks
        lat = os.path.join(tmp, 'latency')
        _mk(lat, {'vo_script.py': 'SCENES = {"film": {"phases": [{"name": "a", "voice": "n", "text": "The answer came back in forty seconds."}]}}\n',
                  'claims.json': {'claims': [{'phrase': 'The answer came back in forty seconds', 'source': 'runs/take2.log line 3'}], 'not_claims': []}})
        R11 = review(lat)
        t([(f['sev'], f['kind']) for f in R11['findings']] == [('check', 'latency')] and '"forty seconds"' in R11['findings'][0]['what'],
          'a spoken duration listed only as a claim phrase is listed to check: it belongs under values', [(f['kind'], f['what']) for f in R11['findings']])
        _mk(lat, {'claims.json': {'claims': [{'phrase': 'The answer came back in forty seconds', 'source': 'runs/take2.log line 3'}], 'not_claims': [],
                                  'values': {'wait': {'value': 40, 'unit': 's', 'source': 'runs/take2.log line 3', 'status': 'chosen', 'zero_point': 'the send click'}}}})
        t(not review(lat)['findings'], 'with its values entry there is nothing to check')

        # ---- the two kinds of absolute: a sweeping quantifier warns, a claim to stand above everything else fails
        swp = os.path.join(tmp, 'sweeping')
        say = lambda text: 'SCENES = {"film": {"phases": [{"name": "a", "voice": "n", "text": "%s"}]}}\n' % text
        _mk(swp, {'vo_script.py': say('Every plan is approved by the duty manager. Nobody waits for a report.'), 'claims.json': {'claims': [], 'not_claims': []}})
        row = lambda: dict((n, (o, d)) for n, o, d in claims_rows(swp))['absolutes']
        o, d = row()
        t(o and 'warn:' in d and '2 sweeping words outside a sourced wording' in d and '"Every" in a#1' in d and '"Nobody" in a#2' in d and cli(swp, '--no-write') == 0
          and cli(swp, '--no-write', '--strict') == 1, 'a sweeping word with no sourced claim passes `absolutes` with a warning that names its line; --strict counts it', d)
        _mk(swp, {'qa.json': {'absolutes': {'sweeping': 'fail'}}})
        o, d = row()
        t(not o and '"Every" in a#1' in d and '"Nobody" in a#2' in d and cli(swp, '--no-write') == 1, 'qa.json "absolutes": {"sweeping": "fail"}: the same words fail the row', d)
        _mk(swp, {'claims.json': {'claims': [{'phrase': 'Every plan is approved by the duty manager', 'source': 'the approval rule, shown in the recording'}],
                                  'words': [{'text': 'Nobody waits for a report', 'source': 'the premise in BRIEF.md'}], 'not_claims': []}})
        o, d = row()
        t(o and 'warn:' not in d and '2 absolute words, each inside a sourced claim' in d, 'a sourced wording clears a sweeping word, in the strict reading too', d)
        _mk(swp, {'qa.json': {'absolutes': {'sweeping': 'never'}}})
        o, d = row()
        t(not o and 'it is "warn" or "fail"' in d, 'a value of the switch that is neither is named and fails the row', d)
        _mk(swp, {'qa.json': {}, 'vo_script.py': say('It is the fastest route, and all of it is checked.'), 'claims.json': {'claims': [], 'not_claims': []}})
        o, d = row()
        t(not o and '"fastest" in a#1' in d and 'warn:' in d and '"all" in a#1' in d,
          'a claim to be the fastest fails the row by default; the sweeping word beside it stays a warning', d)

        # ---- files as an editor on another system leaves them, and config files that cannot be used
        odd = os.path.join(tmp, 'odd folder')
        crlf = lambda s: s.replace('\n', '\r\n').encode('utf-8')
        files = {'vo_script.py': crlf(_ST_VO), 'scenes/film.html': crlf(_ST_HTML), 'scenes/shots.js': crlf(_ST_SHOTS), 'scenes/acts.js': crlf(_ST_ACTS),
                 'claims.json': b'\xef\xbb\xbf' + crlf(json.dumps(_ST_CLAIMS, indent=1)), 'runs/notebook.txt': crlf(_ST_NOTEBOOK),
                 'film.json': b'\xef\xbb\xbf' + crlf(json.dumps({'name': 'film', 'scene': 'scenes/film.html'}))}
        for rel, data in files.items():
            os.makedirs(os.path.dirname(os.path.join(odd, rel)), exist_ok=True)
            with open(os.path.join(odd, rel), 'wb') as fh:
                fh.write(data)
        R9 = review(odd)
        t(R9['configured']['claims'] and not [f for f in R9['findings'] if f['sev'] == 'fail'] and R9['counts']['screen'] == len(want),
          'CRLF line ends, a byte order mark and a folder name with a space change nothing', [f['what'] for f in R9['findings'] if f['sev'] == 'fail'][:3])
        # ---- a cited run log as a redirect in PowerShell 5.1 writes it: UTF-16 with a byte order mark
        sourced = lambda: dict((n, (o, d)) for n, o, d in claims_rows(odd))['claims sourced']
        marks = {'little-endian': (bytes((0xFF, 0xFE)), 'utf-16-le'), 'big-endian': (bytes((0xFE, 0xFF)), 'utf-16-be')}

        def cited(text, order):                                  # the notebook output with CRLF line ends, in UTF-16 behind its byte order mark
            with open(os.path.join(odd, 'runs', 'notebook.txt'), 'wb') as fh:
                fh.write(marks[order][0] + crlf(text).decode('utf-8').encode(marks[order][1]))
            return sourced()
        plain = sourced()
        wide = [cited(_ST_NOTEBOOK, order) for order in sorted(marks)]
        moved = cited(_ST_NOTEBOOK.replace('1,284', '1,301'), 'little-endian')      # the same log after a new run: the figure on line 2 is another one
        with open(os.path.join(odd, 'runs', 'notebook.txt'), 'wb') as fh:
            fh.write(files['runs/notebook.txt'])
        t(plain[0] and 'warn:' not in plain[1] and wide == [plain, plain] and not moved[0] and 'is not on notebook.txt line 2 any more' in moved[1],
          'a cited file saved as UTF-16 with a byte order mark, in either byte order, is read like the same text in UTF-8; a figure that changed in it still fails',
          (plain, wide, moved))
        _mk(odd, {'film.json': '[1, 2]'})
        R10 = review(odd)
        t([f['what'] for f in R10['findings'] if f['kind'] == 'label'] == ['film.json is not a JSON object'] and not labels_rows(odd)[0][1] and cli(odd, '--no-write') == 1,
          'a film.json that cannot be used fails labels policy: the labels are unknown, not absent')
        _mk(odd, {'film.json': {'name': 'film', 'scene': 'scenes/film.html', 'skin': 'skin.json'}, 'skin.json': '[1]', 'qa.json': '{"authored": "scenes/film.html", "claims": 5}',
                  'glossary.json': {'terms': [{'name': 'Acme Console', 'never': 'AC'}], 'retired': 'instantly'}})
        rows10 = dict((n, (o, d)) for n, o, d in claims_rows(odd) + labels_rows(odd))
        t(all(o for n, (o, d) in rows10.items() if n != 'screen terms') and not rows10['screen terms'][0] and 'has a "retired" that is not a list' in rows10['screen terms'][1],
          'a glossary of the wrong shape fails screen terms and no other row; a skin and a qa.json of the wrong shape crash nothing', rows10)
        _mk(odd, {'vo_script.py': 'SCENES = [1, 2]\n'})
        os.remove(os.path.join(odd, 'glossary.json'))
        t('SCENES is not a dictionary' in claims_rows(odd)[0][2] and not claims_rows(odd)[0][1], 'a script whose SCENES is not a dictionary is reported, not a crash', claims_rows(odd)[0][2])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print('\nwording_sheet.py selftest: %s' % ('PASS' if ok[0] else 'FAIL'))
    return 0 if ok[0] else 1


# ------------------------------------------------------------------------------------------------ CLI
USAGE = 'usage: python tools/wording_sheet.py [project] [--scene NAME] [--out DIR] [--strict] [--json] [--no-write] | --selftest'


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--selftest' in argv:
        return selftest()
    if '-h' in argv or '--help' in argv:
        print(__doc__); return 0
    project, scenes, out_dir, flags, i = None, [], None, set(), 0
    while i < len(argv):
        a = argv[i]
        if a in ('--scene', '--out'):
            if i + 1 >= len(argv):
                print(USAGE); return 2
            if a == '--scene':
                scenes.append(argv[i + 1])
            else:
                out_dir = argv[i + 1]
            i += 2; continue
        if a in ('--strict', '--json', '--no-write'):
            flags.add(a)
        elif a.startswith('-') or project is not None:
            print(USAGE); return 2
        else:
            project = a
        i += 1
    project = os.path.abspath(project or '.')
    if not os.path.isdir(project):
        print('%s is not a folder\n%s' % (project, USAGE)); return 2
    R = review(project, None, scenes or None)
    c = R['counts']
    if '--no-write' not in flags:
        md, js, _ = write(project, R, out_dir)
    if '--json' in flags:
        print(json.dumps(to_json(R), indent=1, ensure_ascii=False, sort_keys=True))
    else:
        print('wording sheet: %d sentences, %d on-screen strings, %d caption rows; %d numbers, %d absolutes' % (
            c['narration'], c['screen'], c['caption'], c['numbers'], c['absolutes']))
        for title, sev in (('fix before the render', 'fail'), ('to check', 'check')):
            items = [f for f in R['findings'] if f['sev'] == sev]
            print('  %s: %d' % (title, len(items)))
            for f in items[:12]:
                print('    %-9s %s%s' % (f['kind'], (f['where'] + '  ') if f['where'] else '', f['what']))
            if len(items) > 12:
                print('    ... %d more in the sheet' % (len(items) - 12))
        for n in R['warns']:
            print('  warning: %s' % n)
        for n in R['notes']:
            print('  note: %s' % n)
        if '--no-write' not in flags:
            print('  -> %s' % _rel(md, project))
    return 1 if c['fail'] or ('--strict' in flags and c['check']) else 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
