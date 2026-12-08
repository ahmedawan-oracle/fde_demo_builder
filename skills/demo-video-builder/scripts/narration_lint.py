#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""narration_lint.py - the narration script, checked before any speech is synthesized.  (v5.3)

    python narration_lint.py [vo_script.py] [--scene NAME] [--register R] [--lang CODE] [--project DIR] [--json]
    python narration_lint.py --against OLD_vo_script.py [--scenes-dir scenes] [--project DIR] [--json]
    python narration_lint.py approve [vo_script.py] --by "<name>" [--delegated] [--note TEXT] [--project DIR]
    python narration_lint.py --selftest

Exit codes: 0 clean, 1 findings, 2 usage. Standard library only. Nothing is sent anywhere and no speech is made.
The writing standard these checks come from is references/narration-writing.md.

What it reads
  vo_script.py   SCENES phases and PLACED beats, loaded by path (no bytecode written, prints swallowed)
  qa.json        "narration": {"mode": "draft" | "locked", "budgets": {device: n}, "verbatim_voices": [...],
                 "waive": [{"rule", "phase", "reason"}], "require_signoff": "warn" | "require" | "off",
                 "keep_sentences": true}, "banned_phrases", and "absolutes": {"sweeping": "fail"}
  film.json      "register" (boardroom | product | showreel; product when absent), "genre" (the two pitch warnings
                 run when it is "pitch"), "glossary", "labels", "status", and "variants" (the "lang" of the variant
                 whose script is being checked)
  glossary.json, pronunciation.json, claims.json   when they exist; one that is there in the wrong shape is a finding

The sign-off (approve) is kept per script file: vo/script_approval.json for vo_script.py, and
vo/script_approval.<stem>.json for any other script file (vo/script_approval.vo_script_ja.json), so signing a
second-language script leaves the sign-off of the source script in place.

How the text is read
  A sentence ends at . ! or ? Consecutive phases by one voice are one text: a phase that ends on a colon, a comma
  or a semicolon runs on into the next one. The narrator is every voice not listed in "verbatim_voices"; when
  that key is absent, the voice with the most words is the narrator and every other voice is verbatim (people
  in the film, typed questions, the product's own answers). Verbatim lines are outside the device counts and
  the cadence warnings (label_colon is the one warning that reads them), and inside the speakable, breath,
  glossary and absolute checks.
  A beat is a narrator sentence of three words or fewer, or one of four to twelve words with no verb. A
  sentence of four words or more with a subject and a verb is never a beat. "No verb" is decided from a
  built-in list of auxiliaries and about six hundred common verbs with their forms, read with the words around
  them; the regular past of a verb the list does not hold is read from its ending. A rare verb can be missed
  in the present tense, and a noun that is also a verb can be misread: a waiver is the remedy.
  A bare product name that ends the film is the sign-off: it is not a beat and not a slogan, it counts as a
  line after the outcome sentence, and it gets a warning that the end card can carry the name.
  The cadence rules, the verb list, the number words and the absolute words are English. The script is read as
  English unless there is evidence that it is not: most of its letters are not Latin letters; or, in thirty words
  or more, fewer than one word in twenty marks English while one in twenty or more is a small word of French,
  Spanish, Portuguese, Italian, German or Dutch or carries a letter English does not use. --lang, the "lang" of
  a film.json variant, or cfg["lang"] from a caller settles it. A script that is not English is checked for
  structure, breath, the glossary, banned phrases and the pronunciation lists only, and the result says so.

Advert cadence: devices with a budget per register (boardroom / product / showreel). Over the budget every
instance is a FAIL, so the author chooses which to keep.
  fragment_run   1 / 2 / 2   two or more beats in a row; a run of more than three always fails
  slogan         0 / 0 / 1   a verbless line that carries a claim: it opens with no, not, never, zero, just, only,
                             same, one, every, all, fewer, more, less, better, faster or smarter; "From X, to Y";
                             it ends ", not <one to three words>"; or it is a count, then "one ..." ("Nine
                             stations, one console."). A showreel may keep one as its signature. A line that
                             opens with a time is not one ("One in the morning, ...", "Just before six, ...")
  contrast_pair  1 / 2 / 2   a sentence with not, isn't, no longer or never, followed by one that starts It is,
                             This is, That is, They or Now; "not just", "not only", "not merely", "more than
                             just", "rather than", "instead of"; a full sentence that ends ", not <one to three
                             words>"; a statement of who decides ("X does not decide. Y approves."); a
                             concession ("still ... But now ..."). Two in neighbouring phases always fail
  triad          0 / 1 / 1   three beats in a row of three words or fewer each ("We connect. We predict. We
                             deliver."); or a verbless "A, B and C" with no figure in it
  self_question  0 / 0 / 0   one narrator question that the narrator answers in the same phase or the next.
                             Two or more questions in a row, and a question the line says somebody asks or
                             types, are real questions and do not count
  stacked_close  1 / 1 / 2   sentences after the last full sentence of the close (the sign-off is one of them)
  echo_line      0 / 0 / 1   six words or fewer, "It is ...", "That is ...", "And that matters.", right after a
                             longer sentence, with no name and no figure in it
  run_up         0 / 0 / 0   a sentence that opens with imagine, picture this, what if, here is the thing, meet,
                             enter, let's, now watch, welcome to, introducing or now for
  hype_word      0 / 0 / 0   seamless, effortless, powerful, robust, revolutionary, game-changing, cutting-edge,
                             next-generation, world-class, unlock, unleash, supercharge, transform (never
                             "transformer"), reimagine, empower, elevate, harness, leverage, journey, magic, at
                             your fingertips, single pane of glass, breakthrough, stunning, incredible, amazing

Memo cadence and writing for the mouth: always a warning, because only a person reading aloud can settle them.
  same_start          three or more narrator sentences in a row open with the same pronoun: It, This, That, They,
                      There, He, She or We. A parallel list ("The first ... The second ...") is not counted
  flat_run            four or more narrator sentences in a row of five to twelve words, none with a joining word
                      or a colon
  backfill            a narrator sentence that opens "It also", "That happened", "This happened", "That was",
                      "There is also", "There are also" or "Also,"
  comma_chain         a narrator sentence of more than twenty words that joins three or more actions with
                      commas and "and"
  page_syntax         "in which", "of which", "whereby", "the former", "the latter", "Alongside them are", or
                      three "that" clauses in one sentence
  label_colon         a line of a verbatim voice made of a label, a colon and a value, with no verb ("Likely
                      cause: a worn bearing."): an answer read aloud gets verbs. A question is never touched
  third_person_pitch  a pitch only (film.json "genre": "pitch"): the narrator says "the customer" or "customers"
                      three times or more and never "you" or "your"; or the narrator never says "we", "our" or
                      "us", so the team does not speak in its own voice
  no_ask              a pitch only: the last narrator phase holds no invitation (book, talk, meet, call, ask,
                      see, try, start, contact, visit)
  close_on_stopwatch  the last narrator sentence before any sign-off holds a measured time or a speed: a figure
                      in milliseconds, seconds, minutes or hours, or one in days, weeks, months or years that a
                      measuring word brings in (in, within, inside, under, from, down to, takes, took; "to" when
                      a "from" stands before it) or a comparison follows (faster, sooner, earlier). A named
                      period is left alone: "the ninety days", "four weeks on one site", "for six weeks",
                      "after ninety days"
  few_joiners         eight or more narrator sentences, and fewer than one in four holds a joining word

Always checked, every voice
  breath (fail)       a sentence of more than 26 words
  number_load (warn)  more than three figures in a sentence; "nine of forty-six" is one figure
  unspeakable (fail)  digits, symbols, brackets, a slash, a dash used as punctuation, a web address, an
                      abbreviation written in its display form, a phase that starts with a "bad_initial" word.
                      The line is read as the generator sends it: a written form that pronunciation.json "say"
                      lists for the voice of the line (its "all" block, or the block of that voice) is replaced
                      by its spoken spelling first, so it is not a finding and the captions keep the written
                      form. A form that only the glossary lists ("spoken", or a term's "say") still fails,
                      because the generator does not apply the glossary: write the spoken spelling in the line,
                      or list the form under pronunciation.json "say"
  glossary (fail)     a "never" form, a short form before the first full name, a "retired" word, a banned phrase
  absolute            a claim to stand above everything else - best, fastest, the most ..., the first to, the
                      only, guarantee, zero, instantly, in real time, in seconds, one hundred percent - outside a
                      claim that has a source: fail. A sweeping word - every, all, never, always, nobody, nothing -
                      outside a sourced claim: warn, because it is either a claim about the world or a statement
                      of scope the film shows; qa.json "absolutes": {"sweeping": "fail"} makes it fail. The word
                      lists, the two kinds and the lookup are those of tools/wording_sheet.py, which
                      gates/claims_gate.py uses after the render, so the early check and the final one agree;
                      this file holds a copy because it cannot import from tools/.
  structure (fail)    a phase with no word to speak or no voice, two phases of one scene with the same name
  draft               a phase marked draft: warn; fail once film.json "status" is "approved"
  config              a register, a budget, a waiver, a glossary, a claims.json or a banned list in the wrong shape:
                      fail. A waiver that matches no finding: warn

Locked mode (compare): the picture is keyed to spoken words, so a revision is checked against the script it
replaces. A cue word that is gone, that moved relative to the other cue words of its phase or whose occurrence
number changed; a phase whose word count moved by more than 10 percent (more than 2 words under 20 words), with
an estimated change in seconds; a changed number of sentences when "keep_sentences" is true; a figure added,
dropped or changed; a glossary term changed; a phase added, removed or reordered; a speaker changed. In the
figure check a bare "one" is ignored, because it is usually a pronoun. The cue words are read from the scene
sources (gather_cues). With "mode": "locked" in qa.json a plain run also checks that every cue word is still
spoken in its phase. A second-language script (one given with --lang, or a script file other than vo_script.py
that a film.json variant names) is not checked that way, and the run says so in one line: its cues are placed by
its language clock (tools/lang_clock.py), not by its words. A variant that keeps its scene in vo_script.py and
names that file does not make the film's own script a second-language script.
"""
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import re
import sys
from difflib import SequenceMatcher

HERE = os.path.dirname(os.path.abspath(__file__))
REGISTERS = ('boardroom', 'product', 'showreel')
# device -> the most a film may hold in a boardroom, a product and a showreel film
BUDGETS = {
    'fragment_run': (1, 2, 2),
    'slogan': (0, 0, 1),
    'contrast_pair': (1, 2, 2),
    'triad': (0, 1, 1),
    'self_question': (0, 0, 0),
    'stacked_close': (1, 1, 2),
    'echo_line': (0, 0, 1),
    'run_up': (0, 0, 0),
    'hype_word': (0, 0, 0),
}
DEVICES = ('fragment_run', 'slogan', 'contrast_pair', 'triad', 'self_question', 'stacked_close', 'echo_line', 'run_up',
           'hype_word')
MEMO = ('same_start', 'flat_run', 'backfill', 'comma_chain', 'page_syntax', 'label_colon', 'third_person_pitch', 'no_ask',
        'close_on_stopwatch', 'few_joiners')
# what only a revision check (compare, or the cue check of locked mode) can find: a waiver for one of these is not
# reported as unused by a plain run
REVISION_RULES = ('cue', 'cue_gone', 'cue_order', 'cue_occurrence', 'cue_unknown', 'length', 'sentences', 'figure', 'glossary_term',
                  'phase_added', 'phase_removed', 'phase_order', 'speaker')
SAME_START = ('it', 'this', 'that', 'they', 'there', 'he', 'she', 'we')      # the pronouns same_start counts
INVITATIONS = ('book', 'talk', 'meet', 'call', 'ask', 'see', 'try', 'start', 'contact', 'visit')
BREATH_MAX = 26                       # words in one sentence
FIGURES_MAX = 3                       # figures in one sentence
RUN_MAX = 3                           # beats in one run, whatever the budget says
JOINERS = ('and', 'but', 'so', 'because', 'which', 'when', 'while', 'as', 'although', 'since', 'then', 'or', 'if')
# the pause-aware length estimate: seconds a letter, a sentence end and a comma take at a normal narration rate
LETTER_S, SENTENCE_PAUSE_S, COMMA_PAUSE_S = 0.065, 0.38, 0.15
APPROVAL = os.path.join('vo', 'script_approval.json')
_JS_TRIM = ''.join(map(chr, (9, 10, 11, 12, 13, 32, 0xA0, 0x1680) + tuple(range(0x2000, 0x200B)) + (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))   # what JavaScript's trim() removes: the status as the scene data carries it


# ================================================================================================ the script
def _load_script(path):
    """vo_script.py as a module, loaded by path under a private name. Its prints are swallowed and no .pyc is left."""
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise ValueError('no narration script at %s' % path)
    loaded = sys.modules.get('vo_script')                        # the generator and qa_film.py have it already: do not run it twice
    if loaded is not None and os.path.normcase(os.path.abspath(getattr(loaded, '__file__', None) or '')) == os.path.normcase(path):
        return loaded
    root = os.path.dirname(path)
    keep, added = sys.dont_write_bytecode, False
    sys.dont_write_bytecode = True
    try:
        if root not in sys.path:
            sys.path.insert(0, root)
            added = True
        spec = importlib.util.spec_from_file_location('_vo_script_for_narration_lint', path)
        mod = importlib.util.module_from_spec(spec)
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
        return mod
    except (Exception, SystemExit) as e:                         # the script is the author's code: report, never crash
        raise ValueError('%s could not be loaded (%s: %s)' % (os.path.basename(path), type(e).__name__, str(e)[:120]))
    finally:
        sys.dont_write_bytecode = keep
        if added and root in sys.path:
            sys.path.remove(root)


def _squash(text):
    return ' '.join(str(text or '').split())


def load_rows(vo_script_path, scenes=None):
    """The spoken lines of a vo_script.py, in file order: SCENES phases, then PLACED beats.

    -> [{scene, phase, voice, text, caption, draft, silent, kind}]; kind is 'scene' or 'placed', text has its white
    space collapsed, caption is the display form of the line or None, silent is the reason for a deliberate
    wordless stretch after the phase or None. `scenes` limits the list to those scene or segment names.
    Raises ValueError when the script cannot be read or a named scene is not in it."""
    mod = _load_script(vo_script_path)
    SC, PL = getattr(mod, 'SCENES', None) or {}, getattr(mod, 'PLACED', None) or {}
    if not isinstance(SC, dict) or not isinstance(PL, dict):
        raise ValueError('%s: %s is not a dictionary' % (os.path.basename(str(vo_script_path)), 'SCENES' if not isinstance(SC, dict) else 'PLACED'))
    if isinstance(scenes, str):
        scenes = [scenes]
    if scenes is not None:
        unknown = [s for s in scenes if s not in SC and s not in PL]
        if unknown:
            raise ValueError('scene not in %s: %s (it has: %s)' % (os.path.basename(str(vo_script_path)), ', '.join(map(str, unknown)),
                                                                   ', '.join(map(str, list(SC) + [k for k in PL if k not in SC])) or 'none'))
    rows = []
    for kind, table, key in (('scene', SC, 'phases'), ('placed', PL, 'beats')):
        for name, spec in table.items():
            if scenes is not None and name not in scenes:
                continue
            items = spec.get(key) if isinstance(spec, dict) else None
            if not isinstance(items, (list, tuple)):
                raise ValueError('%s: %s["%s"] has no list of %s' % (os.path.basename(str(vo_script_path)), 'SCENES' if kind == 'scene' else 'PLACED', name, key))
            for ph in items:
                if not isinstance(ph, dict):
                    continue
                cap = _squash(ph.get('caption')) if isinstance(ph.get('caption'), str) else ''
                sil = ph.get('silent')
                rows.append({'scene': str(name), 'phase': str(ph.get('name') if ph.get('name') is not None else ''),
                             'voice': str(ph.get('voice') if ph.get('voice') is not None else ''), 'text': _squash(ph.get('text')),
                             'caption': cap or None, 'draft': bool(ph.get('draft')),
                             'silent': (_squash(sil) or 'yes') if sil else None, 'kind': kind})
    return rows


def load_voices(vo_script_path):
    """{role: the voice id its VOICES entry names}, for the per-voice lists of pronunciation.json. {} when unreadable."""
    try:
        V = getattr(_load_script(vo_script_path), 'VOICES', None) or {}
    except ValueError:
        return {}
    out = {}
    for role, raw in V.items() if isinstance(V, dict) else []:
        if isinstance(raw, (tuple, list)) and raw:
            out[str(role)] = str(raw[0])
        elif isinstance(raw, dict) and raw.get('voice'):
            out[str(role)] = str(raw['voice'])
    return out


# ================================================================================================ configuration
def _read_json(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:
            return json.load(fh), None
    except (OSError, ValueError) as e:
        return None, 'is not valid JSON (%s)' % str(e)[:60] if isinstance(e, ValueError) else 'cannot be read'


def load_config(project, register=None, film=None, qa=None):
    """What lint() and compare() need from a project, as one flat dictionary.

    qa.json "narration" (mode, budgets, verbatim_voices, waive, require_signoff, keep_sentences), "banned_phrases"
    and "absolutes"; film.json "register", "genre", "labels", "status", "variants" and "glossary"; glossary.json;
    pronunciation.json; claims.json. `configured` is True when qa.json carries a "narration" block: that is what
    switches the QA rows on. `errors` lists a file that is named and missing, or present and unreadable. A caller
    that has film.json or qa.json parsed already (a QA gate) passes them as `film` and `qa`."""
    project = os.path.abspath(project or '.')
    errors = []

    def doc(name, given):
        if isinstance(given, dict):
            return given
        path = os.path.join(project, name)
        if not os.path.exists(path):
            return {}
        d, err = _read_json(path)
        if err is None and not isinstance(d, dict):
            err = 'is not a JSON object'
        if err:
            errors.append('%s %s' % (name, err))
        return d if isinstance(d, dict) else {}
    film, qa = doc('film.json', film), doc('qa.json', qa)
    nar = qa.get('narration')
    configured = isinstance(nar, dict)
    if nar is not None and not configured:
        errors.append('qa.json "narration" is not an object')
    nar = nar if configured else {}
    cfg = {'project': project, 'configured': configured, 'errors': errors, 'name': str(film.get('name') or 'film'),
           'register': register or film.get('register') or 'product',
           'genre': film['genre'].strip().lower() if isinstance(film.get('genre'), str) and film['genre'].strip() else None,
           'mode': nar.get('mode') or 'draft', 'budgets': nar.get('budgets') or {},
           'verbatim_voices': nar.get('verbatim_voices'), 'waive': nar.get('waive') or [],
           'require_signoff': str(nar.get('require_signoff') or ('warn' if configured else 'off')).lower(),
           'keep_sentences': bool(nar.get('keep_sentences')),
           'banned_phrases': qa.get('banned_phrases') if isinstance(qa.get('banned_phrases'), list) else [],
           # the strict reading of sweeping words that tools/wording_sheet.py and gates/claims_gate.py take from the same key,
           # read as sweeping_mode() reads it there: "fail" in any case, with or without spaces around it
           'sweeping': 'fail' if isinstance(qa.get('absolutes'), dict) and isinstance(qa['absolutes'].get('sweeping'), str)
                       and qa['absolutes']['sweeping'].strip().lower() == 'fail' else 'warn',
           'labels': film.get('labels') if isinstance(film.get('labels'), dict) else None,
           'seams': qa['seams'] if isinstance(qa.get('seams'), str) and qa['seams'].strip() else 'seams.json',
           'status': str(film.get('status') or 'draft'),
           'variants': [v for v in film.get('variants') or [] if isinstance(v, dict)] if isinstance(film.get('variants'), list) else [],
           'glossary': None, 'pronunciation': None, 'claims': None}
    g = film.get('glossary')
    named = isinstance(g, str) and bool(g.strip())
    gp = os.path.join(project, g if named else 'glossary.json')
    if os.path.exists(gp):
        d, err = _read_json(gp)
        if err is None and not isinstance(d, dict):
            err = 'is not a JSON object'
        for key, typ in (('terms', list), ('retired', list), ('spoken', dict)):
            if err is None and d.get(key) is not None and not isinstance(d[key], typ):
                err = 'has a "%s" that is not %s' % (key, 'an object' if typ is dict else 'a list')
        if err:
            errors.append('the glossary %s %s' % (os.path.basename(gp), err))
        else:
            cfg['glossary'] = d
    elif named:
        errors.append('the glossary %s is named in film.json and not found' % g)
    cfg['glossary_named'] = named
    pp = os.path.join(project, 'pronunciation.json')
    if os.path.exists(pp):
        d, err = _read_json(pp)
        if err is None and not isinstance(d, dict):
            err = 'is not a JSON object'
        if err:
            errors.append('pronunciation.json %s' % err)
        else:
            cfg['pronunciation'] = d
    cp = os.path.join(project, qa['claims'] if isinstance(qa.get('claims'), str) and qa['claims'].strip() else 'claims.json')
    if os.path.exists(cp):
        d, err = _read_json(cp)
        if err is None and not isinstance(d, dict):
            err = 'is not a JSON object'
        if err:
            errors.append('%s %s' % (os.path.basename(cp), err))
        else:
            cfg['claims'] = d
    vo = os.path.join(project, 'vo_script.py')
    cfg['voice_ids'] = load_voices(vo) if os.path.exists(vo) else {}
    return cfg


# ================================================================================================ words and sentences
WORD_RE = re.compile(r"[^\W_]+(?:['\u2019\-][^\W_]+)*")
_CLOSERS = "\"'\u201d\u2019)]}"
_ABBREV = ('mr', 'mrs', 'ms', 'dr', 'prof', 'vs', 'e.g', 'i.e')
_TERMINAL = re.compile(r'[.!?\u2026]+["\'\u201d\u2019)\]}]*$')
_CONTINUES = re.compile(r'[:,;]["\'\u201d\u2019)\]}]*$')


def count_words(text):
    """Spoken words: "don't", "forty-six" and "low-coolant" are one word each, "A I" is two."""
    return len(WORD_RE.findall(text or ''))


def split_sentences(text):
    """[(start, end)] of the sentences of a text. A sentence ends at . ! or ? followed by white space and a capital,
    a digit or a quote, or by the end of the text. A colon does not end a sentence."""
    spans, n, i, start = [], len(text), 0, None
    while i < n:
        ch = text[i]
        if start is None:
            if ch.isspace():
                i += 1
                continue
            start = i
        if ch in '.!?\u2026':
            j = i
            while j < n and text[j] in '.!?\u2026':
                j += 1
            k = j
            while k < n and text[k] in _CLOSERS:
                k += 1
            if k >= n or text[k].isspace():
                m = k
                while m < n and text[m].isspace():
                    m += 1
                word = (text[start:i].split() or [''])[-1].lower().lstrip('"\'\u201c\u2018([{')
                lower_next = m < n and text[m].islower()
                if (ch == '.' and j == i + 1 and word in _ABBREV and m < n) or lower_next:
                    i = k
                    continue
                spans.append((start, k))
                start, i = None, k
                continue
            i = j
            continue
        i += 1
    if start is not None:
        end = n
        while end > start and text[end - 1].isspace():
            end -= 1
        if end > start:
            spans.append((start, end))
    return [(a, b) for a, b in spans if WORD_RE.search(text[a:b])]


def _is_question(text):
    m = _TERMINAL.search(text.rstrip())
    return bool(m and '?' in m.group(0))


def _where(scene, phase, k, many):
    return ('%s/' % scene if many else '') + '%s#%d' % (phase, k)


def _clip(s, n=140):
    s = _squash(s)
    return s if len(s) <= n else s[:n - 1].rstrip() + '\u2026'


def _runs(rows):
    """Voice runs. Consecutive rows of one scene by one voice are one continuous text; a phase that ends on a colon,
    a comma or a semicolon runs on into the next. -> [[sentence, ...], ...]; a sentence is a dictionary with text,
    n (words), row (index of the phase it starts in), scene, phase, voice, k (its number inside that phase)."""
    out, cur, key = [], None, None
    many = len({r['scene'] for r in rows}) > 1

    def flush(run, carry):
        if carry:
            run.append(carry)
        if run:
            for idx, s in enumerate(run):
                s['run'], s['pos'] = len(out), idx
            out.append(run)
    carry = None
    for ri, r in enumerate(rows):
        if not r['text']:
            continue
        k2 = (r['scene'], r['kind'], r['voice'])
        if k2 != key:
            if cur is not None:
                flush(cur, carry)
            cur, key, carry = [], k2, None
        text = r['text']
        spans = split_sentences(text)
        runs_on = bool(_CONTINUES.search(text))
        nth = 0
        for si, (a, b) in enumerate(spans):
            piece = text[a:b]
            last = si == len(spans) - 1
            if carry is not None and si == 0:
                carry['text'] += ' ' + piece
                s, carry = carry, None
            else:
                nth += 1
                s = {'text': piece, 'row': ri, 'scene': r['scene'], 'phase': r['phase'], 'voice': r['voice'], 'k': nth}
                s['where'] = _where(r['scene'], r['phase'], nth, many)
            if last and runs_on:
                carry = s
            else:
                cur.append(s)
    if cur is not None:
        flush(cur, carry)
    for run in out:
        for s in run:
            s['n'] = count_words(s['text'])
            s['q'] = _is_question(s['text'])
    return out


# ================================================================================================ is there a verb?
# A few hundred common verbs. Their -s, -ed and -ing forms are built below; the irregular forms are listed.
_BASE = set('''accept add adjust agree aim alert allow analyse analyze answer appear apply approve arrive ask assemble
assign assume attach avoid balance become begin belong book break bring build buy call cancel capture carry catch
cause change charge chart chase check choose cite claim classify clean clear click climb close collect combine come
compare complete compute confirm connect consider contain continue control convert copy correct cost count cover
crack crash create cross cut deal decide declare decline decrease defer define delay deliver demand depart depend
deploy describe design detect develop diagnose die differ direct discover dispatch display divert doubt draft draw
drift drive drop earn edit emerge enable end enter escalate estimate exist expect expire explain export extend
extract face fail fall feed feel fetch file fill filter find finish fire fit fix flag flow fly follow forecast form
forward gain gather generate get give go govern grant group grow guess guide hand handle hang happen head hear help
hide highlight hit hold hope identify import improve include increase indicate inspect install join jump keep kick
know label lack land last launch lead leak learn leave lend let lift light like limit link list listen live load
lock log look lose love lower maintain make manage map mark match matter mean measure meet merge miss model monitor
move name need note notice notify occur offer open operate order organise organize overheat overload own pass pause
pay peak perform pick place plan play point post predict prepare present press prevent print process produce
promise protect prove provide publish pull push put query queue raise rank reach read rebuild receive recognise
recognize recommend record recover reduce refer refuse register reject release rely remain remember remind remove
repair repeat replace replan reply report represent request require reserve reset resolve respond rest restart
restore result resume retrieve return reveal review ring rise roll route rule run save say scan schedule score
scroll search see seem select sell send serve set settle share shed shift ship show shrink shut sign sit skip sleep
slip slow solve sort sound speak spend spike split spot spread stage stall stand start state stay steer step stick
stop store stream stretch study submit suffer suggest supply support switch take talk teach tell tend test thank
think tie track train transfer travel treat trigger trim trip trust try turn type understand update upload use
validate vary verify view visit wait wake walk want warn watch wear weigh win wish wonder work worry write
catalog catalogue quote audit paste optimise optimize prioritise prioritize reconcile automate reason tap zoom render
synthesise synthesize narrate summarise summarize translate calculate ingest refresh sync consist burst park descend
reroute rebook refund owe dial rain imagine picture suppose welcome introduce
account adapt adopt advise affect allocate announce anticipate appoint arrange assess assist attend authorise authorize
borrow calibrate collaborate commit communicate compile comply conclude conduct configure consolidate consult consume
contribute coordinate delegate delete demonstrate deny derive determine disable disagree disappear disconnect discuss
dismiss distribute duplicate eliminate employ encourage enforce engage ensure equip establish evaluate evolve examine
exceed exclude execute expand expose forget hire ignore illustrate implement imply impose incur inform insert instruct
integrate intend interpret interrupt invest investigate invite involve isolate justify locate migrate modify multiply
negotiate obtain occupy omit oversee participate persist postpone prefer proceed propose purchase pursue qualify react
realise realize recall recruit redirect refine reflect regulate reinforce relate relocate rename renew reopen reorder
replicate resist restrict retain retire reuse revise rewrite rotate satisfy seek simplify simulate specify strengthen
substitute succeed surge survive suspend tighten tolerate trace transmit undo unload vanish weaken widen withdraw'''.split())
# words whose base form is far more often an adjective, an adverb or a preposition; they still count as an order
# ("Open the valve.") and in their other forms ("opens", "closed", "lasted")
_NOT_BASE = set('like last live open close own mean present light lower clean clear correct direct complete slow sound rest '
                'even back right second'.split())
_AUX = set('''is are was were am has have had does do did will would can could shall should may might must cannot'''.split())
_CAP_NOT_AUX = set('is are may will can do has am'.split())      # capitalised inside a sentence these are names: "A P Is", "May"
_PRON_VERB = set('''it's that's there's here's what's who's he's she's where's how's let's i'm we're they're you're i've
we've they've you've i'll we'll they'll you'll it'll that'll he'll she'll i'd we'd they'd you'd he'd she'd it'd'''.split())
_PAST = set('''went came saw took gave knew began became fell grew wrote ran rose drove broke chose spoke flew drew threw
wore ate drank rang forgot stole woke tore shook hid blew got shrank sank froze withdrew overcame undertook underwent rode
slid arose fled'''.split())                                                                 # a past tense, never a participle
_SAME = set('''found held kept left sent built made paid told lost caught bought brought taught thought said read set put
cut hit shut met led fed felt heard meant sold spent stood understood won sat let dealt lent bent fought sought
slept swept hung stuck struck spun lit shot spread'''.split())                              # past tense and participle
_INTRANS = set('''failed arrived landed happened worked dropped stopped started changed ended opened closed moved returned
appeared disappeared improved increased decreased stalled crashed expired waited stayed remained existed emerged occurred
passed finished continued agreed answered replied responded called asked looked listened departed climbed slowed doubled
tripled halved slipped missed leaked cracked overheated tripped dipped peaked spiked drifted recovered restarted resumed
paused shifted turned rolled walked talked lasted mattered counted followed suffered differed died lived travelled
traveled flowed rested settled loaded updated connected cleared fired matched held paid stood sat won lost said spread
shut left met led slept dealt sold jumped surged switched relied depended belonged vanished'''.split())         # -ed forms that stand without an object
_CLAUSE_S = set('''knows says shows means checks finds explains tells asks decides confirms ensures sees thinks reports records
flags notes states proves predicts suggests indicates reveals assumes expects learns remembers understands wonders guesses
hopes'''.split())                                                                           # verbs that take "that ...", "which ..."
_DET = set('a an the this that these those my your our their its his her no some any each every either neither another such '
           'what which whose both all half more less fewer much enough several many few most'.split())
_DET_STRICT = set('a an the this that my your our their its his her'.split())
_DEFINITE = set('the this that these those their its his her'.split())  # "the model learned from ..."; not "your data governed in ..."
_AMOUNT = set('a an half twice double about around almost nearly roughly over more up'.split())   # "by a third", "than half"
_HALF_LEAD = set('than about over nearly almost roughly around under only just'.split())           # "more than half arrive"
_DET_MOD = set('a an the my your our their its his her no every such whose one'.split())  # before a participle used as an adjective
# adjectives that often stand before a plural noun ("the same pumps"): the -s word after one is a noun
_ADJ = set('''same other new old more fewer less most many several such late early open own whole full main key real right wrong
big small large long short high low good bad better best daily weekly final total extra single different similar various
certain further private public local smart electric digital faster smarter safer simpler quicker easier cleaner clearer
stronger cheaper higher lower shorter longer bigger smaller greater'''.split())
_ARTICLE = set('a an the my your our their its his her'.split())
_ORDER_NEXT = set('a an the my your our their its his her this that these those every each'.split())
_CLEAR_OBJ = set('a an the this that my your our their its his her every each all them it him us'.split())
# -s forms that are never a plural noun
_VERB_S = set('''goes says makes takes gives gets comes brings sends keeps tells asks becomes begins belongs remains exists
happens appears seems arrives occurs depends differs suffers lets puts sits knows means includes contains requires
provides allows enables describes explains reads writes speaks hears feels thinks wants receives chooses decides
confirms connects creates delivers expects finds follows generates identifies improves learns loses predicts prepares
prevents produces protects proves raises reaches recommends reduces refers refuses relies remembers removes replaces
resolves reveals saves sees sells serves solves spends stays suggests tends understands verifies waits warns lands
emerges applies shows opens closes'''.split())
_QPRON = set('some others many most few both all'.split())      # a quantity that stands for the people or things: "Some run hot"
# a time of day, a day or a stretch of time: after one, a pronoun opens the main clause ("Last year it took a week."), and
# "before six" or "after noon" is a time, not the start of a clause
_TIME_NOUN = set('''year years month months week weeks day days morning mornings afternoon afternoons evening evenings night
nights weekend weekends monday tuesday wednesday thursday friday saturday sunday mondays tuesdays wednesdays thursdays fridays
saturdays sundays january february april june july august september october november december quarter season winter spring
summer autumn shift shifts hour hours minute minutes time moment today tonight tomorrow yesterday noon midnight dawn dusk
lunch'''.split())
# -ed forms that take an object when they are a past tense: before a preposition they describe the noun ("the route
# planned for Friday", "an answer grounded in the records") and are no verb of the sentence
_PARTICIPLE = set('''grounded delivered governed trusted tracked designed planned powered optimised optimized tailored
engineered crafted backed secured protected unified simplified automated managed monitored measured tested verified
validated certified approved sealed packed stored shared linked tied sorted ranked scored flagged marked mapped cited
sourced explained handled covered fixed repaired replaced booked scheduled dispatched assigned routed received ordered
reserved requested recorded captured collected extracted generated created produced prepared refreshed synced installed
configured deployed filed trained needed wanted required expected added removed selected named called listed
described defined based stranded parked'''.split())
# words that end in -ed and are not the past of a verb
_NOT_PAST = set('hundred indeed kindred hatred sacred naked wicked rugged ragged jagged crooked beloved infrared'.split())
_ORDINAL = set('first second third fourth fifth sixth seventh eighth ninth tenth last next'.split())
_PREP = set('of in on at by for from with without into onto over under per via across through between during about against among '
            'around behind beside beyond inside outside toward towards upon within near off to after before since until as than '
            'like'.split())
_CONJ = set('and or but yet so then nor'.split())
_ADVERB = set('now here usually already still just only also once again always never often soon later first next finally today '
              'yesterday tomorrow tonight not too even ever almost nearly really simply alone'.split())
_SUBJ3 = set('it he she this that who which what everyone everybody someone somebody anyone anybody nobody nothing something '
             'everything each'.split())
_SUBJPL = set('i we you they who which that these those some others many most few both all people'.split())
_IMPLICIT = set('i we you they he she it nobody'.split())        # "the pumps [that] it watches": a clause with no "that"
_OBJ = set('it them him her us me you this that these those itself themselves himself herself yourself ourselves myself something '
           'everything nothing anything someone everyone anyone'.split())
_PARTICLE = set('out off up down back over away together ahead forward'.split())
_QUANT_PL = set('several many few both all most some'.split())
_SUB_START = set('when while where if because although though unless whether what how why who which as wherever whenever '
                 'whatever whoever whichever whereas'.split())
_SUB_MID = _SUB_START | set('that whose whom than until after before since'.split())
_NUMW = set('''zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen
eighteen nineteen twenty thirty forty fifty sixty seventy eighty ninety hundred thousand million billion trillion dozen'''.split())
_IRREG_PLURAL = set('people men women children staff police data media'.split())


def _build_forms():
    F = {}

    def add(w, kind):
        F.setdefault(w, set()).add(kind)
    vowels = 'aeiou'
    for b in _BASE:
        add(b, 'base')
        cvc = len(b) >= 3 and b[-1] not in vowels + 'wxy' and b[-2] in vowels and b[-3] not in vowels
        if b.endswith(('s', 'x', 'z', 'ch', 'sh', 'o')):
            add(b + 'es', 's')
        elif b.endswith('y') and b[-2] not in vowels:
            add(b[:-1] + 'ies', 's')
        else:
            add(b + 's', 's')
        if b.endswith('e'):
            add(b + 'd', 'ed')
            add((b[:-2] + 'ying') if b.endswith('ie') else (b + 'ing' if b.endswith('ee') else b[:-1] + 'ing'), 'ing')
        elif b.endswith('y') and b[-2] not in vowels:
            add(b[:-1] + 'ied', 'ed')
            add(b + 'ing', 'ing')
        else:
            add(b + 'ed', 'ed')
            add(b + 'ing', 'ing')
            if cvc:
                add(b + b[-1] + 'ed', 'ed')
                add(b + b[-1] + 'ing', 'ing')
    for w in _AUX:
        add(w, 'aux')
    for w in _PRON_VERB:
        add(w, 'aux')
    for w in _PAST:
        add(w, 'past')
    for w in _SAME:
        add(w, 'same')
    for w in ('goes', 'does', 'has'):
        add(w, 's' if w == 'goes' else 'aux')
    return F


_FORMS = _build_forms()


def _forms(low):
    f = _FORMS.get(low)
    if f is None and low.endswith("n't"):
        return {'aux'}
    if f is None and '-' in low:
        f = _FORMS.get(low.rsplit('-', 1)[-1])
        if f:
            f = f - {'aux'}
    if f is None and len(low) > 4 and low.endswith('ed') and not low.endswith('eed') and low.isalpha() and low not in _NOT_PAST:
        return {'ed'}                                            # the regular past of a verb this file does not list: "discussed"
    return f or ()


def _is_num(low):
    return bool(re.fullmatch(r'\d[\d,.]*', low)) or all(p in _NUMW for p in low.split('-'))


def _is_adverb(low):
    return low in _ADVERB or (len(low) > 4 and low.endswith('ly'))


def _plural_like(low):
    return low in _IRREG_PLURAL or (len(low) > 3 and low.endswith('s') and not low.endswith(('ss', 'us', 'is', "'s")))


def _possessive(low):
    return low.endswith("'s") or low.endswith("s'")


def _tokens(text):
    """The words of one sentence with what the verb test needs: low, cap (starts with a capital), first (the first
    word of the sentence), brk (a comma, a colon, a semicolon or a dash follows it) and ltr (one of two or more
    capital letters said one by one, as in "A I": part of a name, never the article or the pronoun)."""
    out = []
    ms = list(re.finditer(r"[^\W_]+(?:['\u2019\-][^\W_]+)*['\u2019]?", text))
    for n, m in enumerate(ms):
        raw = m.group(0).replace('\u2019', "'")
        gap = text[m.end():ms[n + 1].start()] if n + 1 < len(ms) else ''
        out.append({'low': raw.lower(), 'raw': raw, 'cap': raw[:1].isupper(), 'first': n == 0, 'ltr': False,
                    'brk': bool(re.search(r'[,;:\u2014\u2013]|\s-\s', gap))})
    single = [len(t['raw']) == 1 and t['raw'].isupper() for t in out]
    for n, t in enumerate(out):
        if single[n] and ((n and single[n - 1] and not out[n - 1]['brk']) or (n + 1 < len(out) and single[n + 1] and not t['brk'])):
            t['ltr'], t['low'] = True, '\x00' + t['low']         # a letter of a name: it matches no word list
    return out


def _segments(T):
    segs, cur = [], []
    for i, t in enumerate(T):
        cur.append(i)
        if t['brk']:
            segs.append(cur)
            cur = []
    if cur:
        segs.append(cur)
    return segs


def _finite_at(T, seg, k, relaxed=False):
    """Is the word at place k of this comma-bounded segment a verb with a subject (or an order)? `relaxed` also
    takes a verb form that opens the segment, which is how a second or third clause of a chain begins."""
    def L(p):
        return T[seg[p]]['low'] if 0 <= p < len(seg) else None
    tok = T[seg[k]]
    low = tok['low']
    forms = _forms(low)
    if forms and low not in _FORMS and low.isalpha() and tok['cap'] and not tok['first']:
        forms = ()                                               # a name that ends in -ed ("Alfred") is not a past tense
    pl, nl, nl2 = L(k - 1), L(k + 1), L(k + 2)
    j = k - 1
    while j >= 0 and _is_adverb(L(j)):
        j -= 1
    pc = L(j) if j >= 0 else None                                # the word before, adverbs skipped
    objectish = nl is not None and (nl in _DET or nl in _OBJ or nl in _PARTICLE or _is_num(nl) or _possessive(nl))
    pc_name = j >= 0 and T[seg[j]]['cap'] and not T[seg[j]]['first']       # a name inside the sentence: "Acme Works checks"

    def ident(p):
        """Is the number at place p part of a name ("pump nine", "van twenty-four sixteen") and not a count?"""
        b = p
        while b >= 0 and _is_num(L(b)):
            b -= 1
        if b < 0 or b == p:
            return False
        w = L(b)
        return not (w in _DET or w in _PREP or w in _CONJ or w in _ADJ or w in _ORDINAL or _is_adverb(w) or _plural_like(w))

    def counted():
        """A count or a plural quantity in the three words before: "three night crews", "many open orders", "no more
        night calls"."""
        return any((_is_num(L(p)) and L(p) not in ('one', 'a') and not ident(p)) or L(p) in _QUANT_PL
                   or (L(p) == 'more' and L(p - 1) == 'no') for p in range(max(0, k - 3), k))
    pc_num = pc is not None and _is_num(pc) and pc not in ('one', 'a') and not ident(j)   # a count just before: "three orders"

    def own_subject():
        """Is the word before a noun with a definite determiner of its own, or a name, that hangs off no preposition and
        no verb? "The model learned from ...", "Last week the team switched to ...", "Acme Freight moved to ...". Not
        "with its cause stated in ...", not "a route planned in minutes", not a bare count ("two crews booked for") and
        not a form that describes the noun ("the answer grounded in ...")."""
        if low in _PARTICIPLE or pc is None or pc in _DET or pc in _PREP or pc in _CONJ or pc in _SUB_MID or set(_forms(pc)) - {'base', 's'}:
            return False
        if pc_name:
            b = j
            while b >= 1 and T[seg[b - 1]]['cap']:
                b -= 1
            return b == 0 or L(b - 1) not in _PREP
        d = j - 1
        while d >= 0 and j - d <= 3:
            w = L(d)
            if w in _DEFINITE:
                return d == 0 or not (L(d - 1) in _PREP or L(d - 1) == 'to' or set(_forms(L(d - 1))) - {'base'})
            if w in _PREP or w in _CONJ or w in _SUB_MID or w in _DET:
                return False
            d -= 1
        return False
    if not forms:
        if (k == 0 and tok['first'] and len(low) > 3 and nl in _ORDER_NEXT and not (
                low in _PREP or low in _CONJ or low in _DET or low in _SUBJ3 or low in _SUBJPL or low in _SUB_MID or _is_adverb(low)
                or _is_num(low) or _plural_like(low))):
            return True                                          # an order with a verb this file does not list: "Suppose the pump fails"
        # a verb this file does not list, in the one shape that is safe to read: "the valve caps the flow"
        return bool(len(low) > 3 and low.endswith('s') and not low.endswith(('ss', 'us', 'is', "'s")) and pc is not None
                    and nl in _CLEAR_OBJ and not (pc in _DET or pc in _PREP or pc in _ADJ or pc in _CONJ or _possessive(pc)
                                                  or _is_num(pc) or (_plural_like(pc) and not pc_name)) and not counted())
    if 'aux' in forms:
        if tok['cap'] and not tok['first'] and low in _CAP_NOT_AUX:
            return False
        if low in ('do', 'have', 'can', 'will', 'may', 'might', 'must') and (pl in _DET_STRICT or pl == 'to'):
            return False
        return True
    if 'past' in forms and pl not in _ARTICLE:
        return True
    if 'ed' in forms or 'same' in forms:
        before = [L(p) for p in range(k) if not _is_adverb(L(p)) and L(p) not in _CONJ]
        if low == 'used' and nl == 'to' and before and pc not in _AUX:
            return True                                          # "The crew used to walk the hall"
        amount = nl == 'by' and nl2 is not None and (_is_num(nl2) or nl2 in _AMOUNT)       # "dropped by a third": not "signed by a lead"
        if (before or (relaxed and nl is not None)) and (nl != 'by' or amount) and pc not in _AUX:
            modifier = pc in _DET_MOD or (pc in _PREP and pc != 'to') or (pc is not None and _possessive(pc))
            alone = nl is None or nl in _PREP or nl in _CONJ or _is_adverb(nl)
            if not alone and not objectish and (pc in _ADJ or pc in _QUANT_PL) and _plural_like(nl):
                modifier = True                                  # "several damaged pumps", "more advanced tools"
            if not modifier:
                if alone:
                    # a verb that stands without an object, or a regular past after its own subject: "the team switched to ..."
                    if (low in _INTRANS and (before or not relaxed)) or (
                            'ed' in forms and before and nl in _PREP and nl != 'by' and own_subject()):
                        return True
                elif not pc_num or objectish:
                    return True
    if 's' in forms:
        if low in _VERB_S and (pc is not None or relaxed):
            return True                                          # "goes", "keeps", "says": never a plural noun
        if pc is None:
            if relaxed and nl is not None and len(seg) >= 2:
                return True
        elif pc in _CONJ:
            if objectish or nl in _PREP or relaxed:
                return True
        elif pc in _SUBJ3:
            return True
        elif not (pc in _DET or pc in _PREP or pc in _ADJ or _possessive(pc) or pc_num
                  or (len(pc) > 4 and pc.endswith('ed') and not pc_name)                    # "missed alarms"
                  or (_plural_like(pc) and pc not in _IRREG_PLURAL and not pc_name and not objectish)):
            named = _is_num(pc) and pc != 'one'                  # "pump nine leaks": the number is part of the name
            after_prep = k >= 2 and L(k - 2) in _PREP and not objectish and not named
            if not counted() and not after_prep:
                led = named or any(L(p) in _DET or L(p) in _SUBJ3 or _possessive(L(p))
                                   or (T[seg[p]]['cap'] and not T[seg[p]]['first']) for p in range(k))
                if nl is None or nl in _CONJ:
                    if led:
                        return True
                elif nl in _AUX:
                    pass                                         # "the pumps are ...": a plural noun and its verb
                elif nl in _IMPLICIT and nl2 is not None and _forms(nl2):
                    pass                                         # "the pumps it watches"
                elif nl in _SUB_MID and nl not in _DET_STRICT:
                    if low in _CLAUSE_S:
                        return True
                else:
                    return True
    if 'base' in forms:
        order = nl is not None and (nl in _DET or nl in _OBJ or nl in _PARTICLE or _is_num(nl) or _possessive(nl)
                                    or 'ing' in _forms(nl) or nl in _SUB_START)
        if pc is None or pc in _CONJ:
            opener = nl is not None and low not in _NOT_BASE and ((pc is None and k > 0) or (pc in _CONJ and j == 0 and seg[0] == 0))
            if order or opener or (relaxed and pc is None and nl is not None and low not in _NOT_BASE):
                return True                                      # "Open nine work orders", "Now check flow and pressure", "... and send a crew"
        elif pc in ('i', 'we', 'you', 'they'):
            return True                                          # "they leave", "You keep the plans"
        elif pc in ('them', 'us', 'these', 'those') and j >= 1 and L(j - 1) == 'of':
            return True                                          # "Twelve of them need a visit"
        elif pc == 'half' and nl is not None and low not in _NOT_BASE and (j == 0 or L(j - 1) in _HALF_LEAD):
            return True                                          # "More than half arrive late"
        elif pc in _QPRON and low not in _NOT_BASE and not (nl is not None and ('s' in _forms(nl) or 'aux' in _forms(nl))):
            return True                                          # "Some run hot"; not "some work remains"
        elif pc == 'to' or pc == 'one' or pc in _DET or pc in _PREP or _possessive(pc) or 'aux' in _forms(pc):
            pass                                                 # "to match", "can plan", "in one place": no verb of its own
        elif pc in _SUBJPL or (_is_num(pc) and pc not in ('one', 'a')) or _plural_like(pc):
            return True                                          # "Three wait", "the crews check", "the records live"
        elif low not in _NOT_BASE:
            two = L(j - 1) if j >= 1 else None
            compound = nl != 'of' and any(L(p) == 'and' for p in range(j))     # "the planner and the night lead agree"
            if compound or not (two is not None and (two in _DET or _is_num(two) or _possessive(two))):
                if compound or any(_plural_like(L(p)) or L(p) in _SUBJPL for p in range(j)):
                    return True                                  # "Pumps marked for repair stay off the rota"
    return False


_WH = set('what how why who which where when whose whom'.split())


def has_verb(text):
    """Does this sentence have a main verb: a verb with its subject, or an order? A verb that only sits in a clause
    opened by where, when, that, which ... does not count ("Built where the crews already work.")."""
    T = _tokens(text)
    if not T:
        return False
    question = _is_question(text)
    for seg in _segments(T):
        def L(p):
            return T[seg[p]]['low'] if 0 <= p < len(seg) else None
        ev = [k for k in range(len(seg)) if _finite_at(T, seg, k)]
        if not ev:
            continue
        lead = L(0)

        def verbish(p):
            """Is the word at p a verb form that takes the pronoun after it as its object ("finding it", "to move it")?"""
            f = _forms(L(p) or '')
            if not f:
                return False
            if f & {'ing', 'ed', 'same', 'past', 'aux'}:
                return True
            before = L(p - 1)
            return 'base' in f and (before == 'to' or before in _IMPLICIT or 'aux' in _forms(before or ''))
        subs = []
        for k in range(len(seg)):
            low, prev, nxt = L(k), L(k - 1), L(k + 1)
            if question and low in _WH:
                continue                                         # "What does the log show?": a question word, not a clause
            if k == 0:
                if low in _SUB_START:
                    subs.append(k)
            elif low == 'that':
                clause = nxt is not None and (nxt in _DET or nxt in _IMPLICIT or nxt in _SUBJ3 or _is_num(nxt) or _possessive(nxt))
                after_noun = not (_is_adverb(prev) or prev in _PREP or prev in _CONJ or (k - 1) in ev)
                if clause or after_noun:                         # "checks that the order ...", "the plan that ..."; not "that repair"
                    subs.append(k)
            elif low in _SUB_MID and not (low in ('which', 'what') and k in ev):
                if low == 'than' and nxt is not None and (_is_num(nxt) or nxt in _AMOUNT):
                    continue                                     # "more than half", "fewer than ten orders": an amount, not a clause
                if low in ('before', 'after', 'until', 'since') and nxt is not None and (_is_num(nxt) or nxt in _TIME_NOUN):
                    continue                                     # "just before six", "shortly after noon": a time, not a clause
                subs.append(k)
            elif (low in _IMPLICIT and k not in ev and (k - 1) not in ev and lead not in _PREP and not _is_adverb(lead)
                  and lead not in _CONJ and lead not in _SUB_START and prev not in _CONJ and not _is_adverb(prev)
                  and prev not in _PREP and prev not in _SUB_MID and prev not in _DET and prev not in _TIME_NOUN
                  and not verbish(k - 1)):
                subs.append(k)                                   # "a list [that] you can work from"; not "Last year it took a week"
        # "after", "before", "since", "until", "than", "as" open a clause only when a subject stands between them and a verb
        subs = [k for k in subs if not (k and L(k) in _PREP and (k + 1) in ev)]
        if not subs:
            return True
        if any(e < subs[0] for e in ev):
            return True
        bounds = subs + [len(seg)]
        for a, b in zip(bounds, bounds[1:]):
            if sum(1 for e in ev if a <= e < b) >= 2:
                return True
    return False


# ================================================================================================ figures and absolutes
# The block below mirrors tools/wording_sheet.py (find_numbers, find_absolutes, atomize, build_ledger, cover) so that this
# early warning and the claims gate read a figure, an absolute word and a claim the same way. This file is copied by name
# into a project and cannot import from tools/; the selftest holds the two readers against the same lines.
_UNITS = {w: i for i, w in enumerate('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen '
                                     'fifteen sixteen seventeen eighteen nineteen'.split())}
_TENS = {w: 10 * (i + 2) for i, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split())}
_SCALES = {'thousand': 1e3, 'million': 1e6, 'billion': 1e9, 'trillion': 1e12}
_ORD = {w: i + 1 for i, w in enumerate('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth '
                                       'thirteenth fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth'.split())}
_ORD.update({'twentieth': 20, 'thirtieth': 30, 'fortieth': 40, 'fiftieth': 50, 'sixtieth': 60, 'seventieth': 70,
             'eightieth': 80, 'ninetieth': 90})
_VAGUE = set('hundreds thousands millions billions trillions dozens tens twice thrice half double doubles doubled doubling '
             'triple triples tripled tripling halve halves halved halving quadruple quadruples quadrupled'.split())
# "twelve's", "twenty-two's": the possessive of a spelled number is that number. The token ends before the 's, as the
# token of "12's" does. A bare "one's" is the pronoun and stays a word.
_POSSESSIVE_OF = set(_UNITS) | set(_TENS) | set(_SCALES) | set(_ORD) | {'hundred', 'dozen'}
_NWORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)?")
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
# list of two or more: one figure after a plural ("Units 7M") is a count.
_ID_LABELS = frozenset('stand gate bay dock unit room platform zone level block building row seat flight line track pier '
                       'terminal hall aisle shelf rack lane'.split())
_ID_PLURALS = frozenset(w + 's' for w in _ID_LABELS if w != 'shelf') | {'shelves'}
_ID_LETTERS = ('B', 'M', 'K', 'T')
_ID_BLANKS = ' \t' + chr(0xa0) + chr(0x202f)                    # a space, a tab, a no-break space (wide or narrow)
_ID_JOIN = re.compile(r'[{b}]*,[{b}]*(?:(?:and|or)[{b}]+)?|[{b}]+(?:and|or|to)[{b}]+'.format(b=_ID_BLANKS), re.I)   # what joins two items of a list
_ONE_IDIOM = re.compile(r"\bno one\b|\bone another\b|\bone by one\b|\bone of\b|\bone at a time\b"
                        r"|\bone after (?:another|the other)\b|\b(?:which|this|that|each|any|another|every) one\b"
                        r"|\bthe one (?:that|who|which|we|you|they|it|to)\b"
                        r"|\b(?:a|an|the|this|that)\s+[\w-]+\s+one(?=\s*(?:[.,;:!?)\u2026]|$))", re.I)
_VAGUE_IDIOM = re.compile(r'\bdouble[- ]?(?:click|check|tap)\w*', re.I)
_FRACTION_RE = re.compile(r'\b(?:a|one)\s+(third|quarter|fifth|sixth|seventh|eighth|ninth|tenth)\s+of\b', re.I)
_CJK = ''.join('%s-%s' % (chr(a), chr(b)) for a, b in ((0x3040, 0x30FF), (0x3400, 0x4DBF), (0x4E00, 0x9FFF), (0xAC00, 0xD7AF)))


def _fmt(v):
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
            vals.append(base * _SUFFIX_SCALE[suf])
            step *= _SUFFIX_SCALE[suf]
        else:
            sc = _SCALE_AFTER.match(text, e)
            if sc:
                e = sc.end()
                vals.append(base * _SCALES[sc.group(1).lower()])
                step *= _SCALES[sc.group(1).lower()]
        out.append(_tok(text, m.start(), e, vals, 'digit', step))
    return out


def _word_tokens(text, taken):
    ws, poss = [], set()
    for m in _NWORD_RE.finditer(text):
        w, e = m.group(0).lower().replace('\u2019', "'"), m.end()
        if w.endswith("'s") and w[:-2] in _POSSESSIVE_OF:        # "twelve's": the number word, ending before the 's, so that
            w, e = w[:-2], e - 2                                 # nothing after it joins the number
            poss.add(m.start())
        ws.append((m.start(), e, w))
    out, i, n = [], 0, len(ws)
    while i < n:
        s, e, w = ws[i]
        if any(a <= s < b for a, b in taken) or (s and (text[s - 1].isdigit() or text[s - 1] == '_')):
            i += 1
            continue
        if w == 'one' and s in poss:                             # "one's own": the pronoun
            i += 1
            continue
        if w in _VAGUE:
            out.append(_tok(text, s, e, (), 'vague'))
            i += 1
            continue
        if w == 'dozen':
            out.append(_tok(text, s, e, (12.0,), 'word'))
            i += 1
            continue
        if not (w in _UNITS or w in _TENS or w == 'hundred' or w in _SCALES):
            i += 1
            continue
        total, cur, last, j, end, dec, step, alt = 0.0, 0.0, None, i, e, '', 1.0, None
        while j < n:
            w2 = ws[j][2]
            if j > i and not _GAP_RE.fullmatch(text[ws[j - 1][1]:ws[j][0]]):
                break
            if w2 in _UNITS:
                v = _UNITS[w2]
                if last in (None, 'hundred', 'scale', 'and') or (last == 'tens' and 1 <= v <= 9):
                    cur += v
                    last = 'unit'
                    step = 1.0
                else:
                    break
            elif w2 in _TENS:
                if last in (None, 'hundred', 'scale', 'and'):
                    cur += _TENS[w2]
                    last = 'tens'
                    step = 1.0
                else:
                    break
            elif w2 == 'hundred':
                if last is None:
                    cur = 100.0
                elif last in ('unit', 'tens') and 0 < cur < 100:
                    cur *= 100.0
                else:
                    break
                last = 'hundred'
                step = 100.0
            elif w2 in _SCALES:
                if last in ('scale', 'and'):
                    break
                total += (cur if last is not None else 1.0) * _SCALES[w2]
                cur = 0.0
                last = 'scale'
                step = _SCALES[w2]
            elif w2 == 'and':
                nx = ws[j + 1][2] if j + 1 < n else ''
                if last in ('hundred', 'scale') and (nx in _UNITS or nx in _TENS or nx in _ORD) and text[ws[j][1]:ws[j + 1][0]].isspace():
                    last = 'and'
                else:
                    break
            elif w2 == 'point' and last in ('unit', 'tens', 'hundred'):
                k, digs = j + 1, ''
                while k < n and ws[k][2] in _UNITS and _UNITS[ws[k][2]] <= 9 and text[ws[k - 1][1]:ws[k][0]].isspace():
                    digs += str(_UNITS[ws[k][2]])
                    k += 1
                if not digs:
                    break
                dec, end, j, step = digs, ws[k - 1][1], k, 10.0 ** -len(digs)
                if j < n and ws[j][2] in _SCALES and text[ws[j - 1][1]:ws[j][0]].isspace():
                    sc = _SCALES[ws[j][2]]
                    total, cur, dec, step, end = (total + cur + float('0.' + dec)) * sc, 0.0, '', step * sc, ws[j][1]
                    j += 1
                break
            elif w2 in _ORD and last in ('tens', 'hundred', 'scale', 'and'):
                v = _ORD[w2]
                if last == 'tens' and not 1 <= v <= 9:
                    break
                if w2 == 'second' and last != 'and':
                    alt = total + cur
                cur += v
                end = ws[j][1]
                j += 1
                step = 1.0
                break
            else:
                break
            end = ws[j][1]
            j += 1
        val = total + cur + (float('0.' + dec) if dec else 0.0)
        out.append(_tok(text, s, end, (val,) if alt is None else (alt, val), 'word', step))
        i = max(j, i + 1)
    return out


def find_numbers(text):
    """Every number in a text, in digits or in words: [{s, e, raw, vals, kind, step}] in reading order. The same
    reading as tools/wording_sheet.py find_numbers."""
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


_ABS_NOT_A_VERB = r'(?:the|a|an|our|your|their|his|her|its|this|that|these|those|each|every|all|any|one|me|you|us|them|him|it|last)\b'
_ABS_RIVAL = (r'(?:platform|product|company|vendor|provider|solution|technology|software|database|cloud|bank|airline|airport|operator|'
              r'utility|carrier|retailer|insurer|hospital|manufacturer|organi[sz]ation|business|firm|enterprise|country|city)s?')
ABSOLUTES = (
    ('first', r"\b(?:world|industry|market|sector|nation|country)(?:['’]s)?[\s-]+(?P<w>first)\b"),
    ('first', r'\b(?P<w>first)[\s-]+(?:ever\b|of[\s-]+(?:its|a|their)[\s-]+kind\b'
              r'|in\s+(?:the|its|our|their)\s+(?:world|industry|market|sector|region|country|class|category|field)\b)'),
    ('first', r'(?:\bthe\s+|\b(?:is|are|was|were|be|been|being|becomes?|became)\s+|^\s*|[.!?:;]\s+)(?P<w>first)\s+to\s+(?!' + _ABS_NOT_A_VERB + r'|\d)'),
    ('first', r'\b(?P<w>first)(?:\s+[A-Za-z][\w\'’-]*){0,3}?\s+' + _ABS_RIVAL + r'\s+to\s+(?!' + _ABS_NOT_A_VERB + r'|\d)'),
    ('only', r'\bthe\s+(?P<w>only)\b'), ('only', r'\bone\s+and\s+(?P<w>only)\b'),
    ('only', r'(?:^\s*|[.!?]\s+)(?P<w>only)\s+(?:we\b|our\b|(?-i:[A-Z])[a-z])'),
    ('best', r'\bbest\b'), ('fastest', r'\bfastest\b'),
    ('most', r'\bthe\s+(?P<w>most)\s+(?!recent\b|recently\b|likely\b|part\b|of\b)[a-z]'), ('most', r'\b(?P<w>most)\s+advanced\b'),
    ('guarantee', r'\bguarantee[ds]?\b'),
    ('never', r'\bnever\b'), ('always', r'\balways\b'), ('every', r'\bevery\b'), ('all', r'\ball\b'),
    ('zero', r'\bzero\b'),
    ('instantly', r'\binstant(?:ly|aneous|aneously)?\b'),
    ('in real time', r'\b(?:in\s+)?real[- ]?time\b'),
    ('in seconds', r'\b(?:with)?in\s+seconds\b'),
    ('one hundred percent', r'\b(?:(?:one|a)\s+)?hundred\s+(?:percent|per\s+cent)\b|(?<![\d.,])100\s?(?:%|percent\b|per\s+cent\b)'),
)
ABSOLUTE_IDIOMS = (r'\bat all\b', r'\bafter all\b', r'\ball right\b', r'\babove all\b', r'\ball in all\b', r'\bin all\b', r'\bfirst of all\b',
                   r'\bonce and for all\b', r'\ball[- ](?:day|night|week|month|year|morning|evening)\b',
                   r'\ball\s+(?:\d+|' + '|'.join(w for w in list(_UNITS) + list(_TENS) if w not in ('zero', 'one')) + r')\b',
                   r'\bat best\b', r'\bbest practices?\b', r'\bnext[- ]best\b', r'\binstant[- ]payments?\b')
_ABS_RE = [(w, re.compile(p, re.I)) for w, p in ABSOLUTES]
_ABS_IDIOM_RE = re.compile('|'.join(ABSOLUTE_IDIOMS), re.I)
# Two kinds of absolute, as tools/wording_sheet.py and gates/claims_gate.py judge them after the render. A claim to
# stand above everything else (first, only, best, fastest, most, guarantee, zero, instant, in real time, in seconds,
# one hundred percent) fails outside a sourced wording. A sweeping quantifier is either a claim about the world or
# a statement of scope the film shows: a warning, unless qa.json says "absolutes": {"sweeping": "fail"}.
SWEEPING = ('every', 'all', 'never', 'always', 'nobody', 'nothing')
# "nobody" and "nothing" are not patterns of ABSOLUTES: they are read here, as the wording sheet reads them apart
_SWEEPING_EXTRA = re.compile(r'\b(?P<w>nobody|nothing)\b', re.I)


def _zero_is_a_digit(text, s, e, toks):
    for k, t in enumerate(toks):
        if t['s'] <= s and e <= t['e']:
            if t['s'] < s or t['e'] > e:
                return True
            before, after = toks[k - 1] if k else None, toks[k + 1] if k + 1 < len(toks) else None
            return bool((before and _GAP_RE.fullmatch(text[before['e']:s])) or (after and _GAP_RE.fullmatch(text[e:after['s']])))
    return False


def find_absolutes(text):
    """[{s, e, word, raw, kind}]: the absolute words of the narration standard, minus the idioms that claim nothing.
    `kind` is 'sweeping' for a quantifier in SWEEPING and 'claim' for every other word. The same reading as
    tools/wording_sheet.py find_absolutes."""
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
    absl = find_absolutes(text) or find_absolutes(text + ' do')
    if not absl:
        return False
    return not [a for a in atomize(text) if a[0] not in ('the', 'a', 'an', 'to') and not any(ab['s'] <= a[1] and a[2] <= ab['e'] for ab in absl)]


_LETTER = r'(?:(?![%s])[^\W_])' % _CJK
_ATOM_RE = re.compile(r"[%s]|%s+(?:['\u2019]%s+)*|[%%$\u20ac\u00a3\u00d7]" % (_CJK, _LETTER, _LETTER))
_ATOM_DROP = {'percent', '%', '$', '\u20ac', '\u00a3', 'dollars', 'dollar', 'euros', 'euro', 'pounds', 'pound', 'times', 'x', '\u00d7'}
_ATOM_CANON = {'seconds': 's', 'second': 's', 'secs': 's', 'sec': 's', 'milliseconds': 'ms', 'millisecond': 'ms',
               'minutes': 'min', 'minute': 'min', 'mins': 'min', 'hours': 'h', 'hour': 'h', 'hrs': 'h', 'hr': 'h'}
_BARE_UNITS = {'s', 'ms', 'min', 'h', 'day', 'days', 'week', 'weeks', 'month', 'months', 'year', 'years', 'km', 'm', 'cm',
               'mm', 'kg', 'g'}
_LABEL_TEXT = (('synthetic_data', 'synthetic-data tag'), ('rebuilt_interface', 'rebuilt-interface tag'),
               ('close_small_print', 'close small print'))


def atomize(text, toks=None):
    """The text as comparable atoms [(atom, s, e, token index or -1)]: lower-case words, one atom per number, no
    punctuation, time units in one spelling, and letters said one by one ("S Q L") as the one word a caption shows."""
    text = text or ''
    toks = find_numbers(text) if toks is None else toks
    out, pos = [], 0

    def one(m):
        w = m.group(0).lower().replace('\u2019', "'")
        w = _ATOM_CANON.get(w, w)
        if w == 'cent' and out and out[-1][0] == 'per' and out[-1][3] == -1:
            out.pop()
            return
        if w not in _ATOM_DROP:
            out.append((w, m.start(), m.end(), -1))

    def words(a, b):
        run = []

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
                flush()
                one(m)
        flush()
    for ti, t in enumerate(toks):
        words(pos, t['s'])
        out.append(('#' + _fmt(t['vals'][-1]) if t['vals'] else t['raw'].lower(), t['s'], t['e'], ti))
        pos = t['e']
    words(pos, len(text))
    return out


def _short(s, n=44):
    s = ' '.join(str(s).split())
    return s if len(s) <= n else s[:n - 1].rstrip() + '\u2026'


def _entry_text(e):
    return str(e.get('text') or '') if isinstance(e, dict) else (e if isinstance(e, str) else '')


def build_ledger(doc, glossary=None, labels=None):
    """claims.json as something a text can be held against: wordings that cover what sits inside them, and bare
    values. The same ledger as tools/wording_sheet.py build_ledger."""
    L = {'spans': [], 'values': []}
    doc = doc if isinstance(doc, dict) else {}

    def add(kind, label, text, abs_ok, entry):
        toks = find_numbers(text)
        atoms = [a[0] for a in atomize(text, toks)]
        if not atoms:
            return
        sp = {'kind': kind, 'label': label, 'text': text, 'atoms': atoms, 'abs_ok': abs_ok, 'entry': entry, 'used': 0, 'bare_abs': False}
        if abs_ok and _only_absolutes(text):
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
    for cid, v in (doc.get('values') or {}).items() if isinstance(doc.get('values'), dict) else []:
        ent = v if isinstance(v, dict) else {'value': v}
        nums = [(ent.get('value'), 'values.%s' % cid)]
        if isinstance(ent.get('runs'), (int, float)) and not isinstance(ent.get('runs'), bool):
            nums.append((ent['runs'], 'values.%s runs' % cid))
        elif isinstance(ent.get('runs'), list):
            nums.append((len(ent['runs']), 'values.%s runs' % cid))
        if isinstance(ent.get('range'), (list, tuple)):
            nums += [(x, 'values.%s range' % cid) for x in ent['range']]
        for x, label in nums:
            try:
                L['values'].append((float(x), label, ent))
            except (TypeError, ValueError):
                pass
    names = []
    glossary = glossary if isinstance(glossary, dict) else {}
    for t in glossary.get('terms') if isinstance(glossary.get('terms'), list) else []:
        if isinstance(t, dict):
            names += [t.get('name'), t.get('short'), t.get('say'), t.get('display')]
            names += list(t['after_first']) if isinstance(t.get('after_first'), list) else []
    spoken = glossary.get('spoken')
    if isinstance(spoken, dict):
        names += list(spoken.keys()) + list(spoken.values())
    for nm in names:
        if isinstance(nm, str) and nm.strip() and (find_numbers(nm) or find_absolutes(nm)):
            add('glossary', 'glossary name "%s"' % _short(nm), nm, True, {})
    for key, human in _LABEL_TEXT if isinstance(labels, dict) else ():
        if isinstance(labels.get(key), str) and labels[key].strip() and find_absolutes(labels[key]):
            add('label', 'the %s' % human, labels[key], True, {})
    return L


_KIND_RANK = {'claim': 0, 'number': 1, 'word': 2, 'glossary': 3, 'not_claim': 4, 'label': 5}


def cover(text, L):
    """Hold one text against the ledger: every number carries `by` (the entry that covers it, or None) and every
    absolute carries `by` (a covering entry that has a source) and `weak` (a covering entry without one). The same
    lookup as tools/wording_sheet.py cover."""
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
                occ.append((i, i + n - 1, sp))
                sp['used'] += 1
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
# ---- end of the mirrored block


def _sweeping_extra(text, cv):
    """The sweeping words "nobody" and "nothing" of a text, in the shape cover() gives an absolute. A sourced wording
    of more than that one word covers them, as it covers every other absolute. The same reading as
    tools/wording_sheet.py _sweeping_extra."""
    out = []
    for m in _SWEEPING_EXTRA.finditer(text or ''):
        ab = {'s': m.start('w'), 'e': m.end('w'), 'word': m.group('w').lower(), 'raw': m.group('w'), 'kind': 'sweeping'}
        idx = [i for i, a in enumerate(cv['atoms']) if a[1] < ab['e'] and a[2] > ab['s']]
        inside = [sp for a0, a1, sp in cv['occ'] if idx and a0 <= idx[0] and idx[-1] <= a1 and len(sp['atoms']) > 1]
        ab['by'] = next((sp for sp in inside if sp['abs_ok']), None)
        ab['weak'] = next((sp for sp in inside if not sp['abs_ok'] and sp['kind'] != 'not_claim'), None)
        out.append(ab)
    return out


def figure_groups(text, pairs=True):
    """The figures of a text as the ear counts them: [(start, end, spoken form)]. Number words that follow each
    other are one figure ("two zero six", "one minute ten"), and so is a pair such as "nine of
    forty-six" or "eight in ten" (not with pairs=False). A bare "one" is left out: it is usually a pronoun."""
    toks = [t for t in find_numbers(text) if t['vals'] and t['raw'].lower() not in ('one', 'a')]
    groups = []
    for t in toks:
        gap = text[groups[-1][1]:t['s']] if groups else None
        if gap is not None and re.fullmatch(r'[\s-]*|\s+(?:minutes?|hours?|point)\s+', gap, re.I):
            groups[-1][1] = t['e']
        elif pairs and gap is not None and not groups[-1][2] and re.fullmatch(
                r'\s+(?:(?:out\s+)?of|in)(?:\s+(?:the|their|its|our|those|these|all))?\s+', gap, re.I):
            groups[-1][1], groups[-1][2] = t['e'], True
        else:
            groups.append([t['s'], t['e'], False])
    return [(a, b, re.sub(r'[\s-]+', ' ', text[a:b].lower())) for a, b, _ in groups]


# ================================================================================================ glossary patterns
def _word_rx(term):
    """A whole-word, case-blind pattern for a word or phrase; a space or a hyphen in it may be either, or neither."""
    parts = [re.escape(p) for p in re.split(r'[\s\-]+', str(term).strip()) if p]
    return re.compile(r'(?<![A-Za-z0-9])' + r'[\s\-]*'.join(parts) + r's?(?![A-Za-z0-9])', re.I) if parts else None


def _spaced_rx(form):
    """The same letters said one by one ("A D C"), for a short form made of letters only. None otherwise."""
    f = str(form).strip()
    if not re.fullmatch(r'[A-Za-z]{2,8}', f):
        return None
    two = len(f) == 2                                            # two letters: capitals only, "a I" is prose
    return re.compile(r'(?<![A-Za-z0-9])' + r'[\s.]+'.join(f.upper() if two else f) + r'(?![A-Za-z0-9])', 0 if two else re.I)


def _name_rx(name):
    """A product name as it may be written for the voice: letters of an abbreviation together or one by one."""
    words = [w for w in re.split(r'[\s\-]+', re.sub(r'\b([A-Z])\s+(?=[A-Z]\b)', r'\1', str(name).strip())) if w]
    parts = [r'[\s.]*'.join(re.escape(c) for c in w) if re.fullmatch(r'[A-Z]{2,6}', w) else re.escape(w) for w in words]
    return re.compile(r'(?<![A-Za-z0-9])' + r'[\s\-]+'.join(parts) + r'(?![A-Za-z0-9])', re.I) if parts else None


def _strs(v):
    return [x for x in (v if isinstance(v, list) else [v] if isinstance(v, str) else []) if isinstance(x, str) and x.strip()]


def _glossary_names(glossary):
    out = []
    for t in (glossary or {}).get('terms') or []:
        if isinstance(t, dict):
            out += _strs(t.get('name')) + _strs(t.get('say')) + _strs(t.get('display')) + _strs(t.get('short')) + _strs(t.get('after_first'))
    return out


# ================================================================================================ the checks
_SLOGAN_OPEN = ('no', 'not', 'never', 'zero', 'just', 'only', 'same', 'one', 'every', 'all', 'fewer', 'more', 'less', 'better',
                'faster', 'smarter')
_SLOGAN_LATER = ('one', 'same', 'zero', 'no', 'not', 'never')    # "Nine stations, one console."
_NEG_RE = re.compile(r"\b(?:not|no\s+longer|never|cannot)\b|\b\w+n['\u2019]t\b", re.I)
_NEXT_RE = re.compile(r"^[\W_]*(?:it\s+is|it['\u2019]s|this\s+is|that\s+is|that['\u2019]s|they|now)\b", re.I)
_PHRASE_RE = re.compile(r'\b(?:not\s+just|not\s+only|not\s+merely|more\s+than\s+just|rather\s+than|instead\s+of)\b', re.I)
_W = r"[^\W_][\w'\u2019\-]*"
_TAIL_RE = re.compile(r',\s*not\s+(' + _W + r'(?:\s+' + _W + r'){0,2})\s*[.!?\u2026]*["\'\u201d\u2019)\]}]*\s*$', re.I)
_RUNUP_RE = re.compile(
    r"^(?:imagine|picture\s+(?:this|that|the|a|an|your|it)|what\s+if|here['\u2019]s\s+the\s+thing|here\s+is\s+the\s+thing"
    r"|meet|enter|let['\u2019]s|let\s+us|now\s+watch|welcome\s+to|introducing|now\s+for)(?![\w'\u2019\-])", re.I)
_HYPE = (
    r'seamless(?:ly)?', r'effortless(?:ly)?', r'powerful(?:ly)?', r'robust(?:ly|ness)?', r'revolutionary',
    r'revolutioni[sz](?:e|es|ed|ing)', r'game[\s\-]?chang(?:ing|er|ers)', r'cutting[\s\-]edge', r'next[\s\-]gen(?:eration)?',
    r'world[\s\-]class', r'unlock(?:s|ed|ing)?', r'unleash(?:es|ed|ing)?', r'supercharg(?:e|es|ed|ing)',
    r'transform(?:s|ed|ing|ation|ations|ative|ational)?', r're\-?imagin(?:e|es|ed|ing)', r'empower(?:s|ed|ing|ment)?',
    r'elevat(?:e|es|ing)', r'harness(?:es|ed|ing)?', r'leverag(?:e|es|ed|ing)', r'journeys?', r'magic(?:al|ally)?',
    r'at\s+your\s+fingertips', r'single\s+pane\s+of\s+glass', r'breakthroughs?', r'stunning(?:ly)?', r'incredibl[ey]',
    r'amazing(?:ly)?')
_HYPE_RE = re.compile(r'(?<![\w])(?:' + '|'.join(_HYPE) + r')(?![\w])', re.I)
_HARNESS_NOUN = re.compile(r'\b(?:a|an|the|this|that|each|every|its|their|wiring|safety|cable|seat|test)\s+$', re.I)
_ECHO_RE = re.compile(
    r"^[\W_]*(?:and\s+)?(?:it|that|this)(?:['\u2019]s\b|\s+(?:(?:really|still|just|simply|all|also|now|truly|alone)\s+)?"
    r"(?:is|are|was|were|isn['\u2019]t|aren['\u2019]t|wasn['\u2019]t|weren['\u2019]t|matters|works|changes|counts)\b)(?P<rest>.*)$", re.I | re.S)
_BACKFILL_RE = re.compile(r'^[\W_]*(?:it\s+also|that\s+happened|this\s+happened|that\s+was|there\s+is\s+also|there\s+are\s+also|also,)(?![\w])', re.I)
_PAGE_RE = re.compile(r'\b(?:in\s+which|of\s+which|whereby|the\s+former|the\s+latter)\b|^[\W_]*(?:alongside|among|beside)\s+(?:them|these|those)\s+(?:is|are|was|were)\b', re.I)
_ASK_CUE = re.compile(r'\b(?:questions?|asks?|asked|asking|types?|typed|typing|enters?|entered|query|queries|prompts?)\b', re.I)
_TIME_UNIT = r'(?:milliseconds?|seconds?|minutes?|hours?|days?|weeks?|months?|years?)'
_SPEED_RE = re.compile(r'\b(?:twice|\w+\s+times|\w+\s+percent)\s+(?:as\s+)?(?:fast|faster|quick|quicker|sooner|earlier)\b'
                       r'|\b(?:with)?in\s+(?:seconds|minutes|hours)\b|\b(?:an?|half\s+an?)\s+(?:minute|hour)\b'
                       # "a second", the time; not "a second crew", the ordinal
                       r'|\b(?:a|half\s+a)\s+second\b(?!\s+(?!(?:of|or|and|later|earlier|sooner|faster|before|after|to|at|per|each|every|on|in|from|too)\b)[A-Za-z])',
                       re.I)
_NUMBER_WORD = '(?:%s)' % '|'.join(sorted(_NUMW, key=len, reverse=True))
# a verbless line that opens with a time or a count of two words or more, and not with a claim: "One in the morning, ...",
# "One fifteen at the east gate.", "Only forty minutes before the first train.", "Just before six, the east gate."
_STAMP_RE = re.compile(
    r"(?:one|zero)[\s-]+%(n)s\b"
    r"|one\s+(?:in\s+the\s+(?:morning|afternoon|evening)|at\s+night|o['\u2019]clock|a\s?m\b|p\s?m\b)"
    r"|(?:(?:just|only)\s+)?(?:(?:more|less|fewer)\s+than\s+)?(?:an?|%(n)s)(?:[\s-]+(?:and\s+)?(?:%(n)s|a\s+half))*\s+%(u)s"
    r"(?:[\s-]+(?:and\s+)?(?:%(n)s|a\s+half))*\s+(?:before|after|later|earlier|into|past|to|from|since|until|ago)\b"
    r"|(?:just|only)\s+(?:before|after|past)\b" % {'n': _NUMBER_WORD, 'u': _TIME_UNIT}, re.I)
_DASH_RE = re.compile(r'[\u2012\u2013\u2014\u2015\u2212]+|-{2,}|(?<!\S)-(?!\S)|(?<=[^\s\-])-(?=\s|$)|(?<!\S)-(?=[^\s\-])')
_SYMBOL_RE = re.compile(r'[^\w\s.,;:!?\'"\u2018\u2019\u201c\u201d\u2026\-()\[\]{}<>/\\\u2012\u2013\u2014\u2015\u2212]|_')
_DOMAIN_RE = re.compile(r'\b[\w-]+\.(?:com|io|ai|org|net|dev|app|co)\b', re.I)
_CONNECT = set('on with and by the of for in from at'.split())
_AP = "['%s]" % chr(0x2019)                                     # a straight or a curly apostrophe
# who decides: "Acme Assistant does not decide.", "The model never approves an order.", "The agent does not make the call."
_DECIDES_RE = re.compile(
    r'\b(?:(?:do|does|did|will|would|can|could)\s+not|(?:don|doesn|didn|won|wouldn|can|couldn)' + _AP + r't|cannot|never)\s+'
    r'(?:(?:itself|ever|actually|really|simply|just|yet|alone)\s+|(?:get|have|need)\s+to\s+)?'
    r'(?:decides?|decided|approves?|approved|authori[sz]es?|chooses?|releases?|signs?\s+off|(?:makes?|takes?)\s+(?:the|that|this|any|a)\s+(?:decision|call))\b',
    re.I)
_STILL_RE = re.compile(r'\bstill\b', re.I)
_BUT_RE = re.compile(r'^[\W_]*but\b', re.I)
_STILL_BUT_RE = re.compile(r'\bstill\b[^.!?]*,\s*but\s+now\b', re.I)
# a label, a colon and a value: "Likely cause: a worn bearing."
_LABEL_RE = re.compile(r"^[\W_]*(?:[^\W_][\w\-%s]*\s+){0,4}[^\W_][\w\-%s]*:\s+\S" % ("'" + chr(0x2019), "'" + chr(0x2019)))
_THIRD_RE = re.compile(r'\bthe\s+customer\b|\bcustomers\b', re.I)
_YOU_RE = re.compile(r'\b(?:you|your|yours|yourself|yourselves)\b', re.I)
# the team speaking for itself; "us" in capitals is a country, not the team
_WE_RE = re.compile(r'\b(?:[Ww]e|WE|[Oo]ur|OUR|[Oo]urs|[Oo]urselves|[Uu]s)\b')
_INVITE_RE = re.compile(r'\b(?:%s)\b' % '|'.join(INVITATIONS), re.I)


def _finding(rule, level, s=None, text=None, why='', **more):
    """One finding. `s` is a sentence or a row; a film-wide finding has neither."""
    f = {'rule': rule, 'level': level, 'scene': (s or {}).get('scene'), 'phase': (s or {}).get('phase'),
         'voice': (s or {}).get('voice'), 'where': (s or {}).get('where') or (s or {}).get('phase') or 'the film',
         'text': _squash(text if text is not None else (s or {}).get('text') or ''), 'why': why}
    f.update(more)
    return f


def _row(r):
    """One spoken line with every key present and every value a string, whatever the caller handed in."""
    return {'scene': str(r.get('scene') if r.get('scene') is not None else 'film'), 'phase': str(r.get('phase') if r.get('phase') is not None else ''),
            'voice': str(r.get('voice') if r.get('voice') is not None else ''), 'text': _squash(r.get('text')),
            'caption': r.get('caption') or None, 'draft': bool(r.get('draft')), 'silent': r.get('silent') or None,
            'kind': str(r.get('kind') or 'scene')}


# small words that mark English and are not small words of French, Spanish, Portuguese, Italian, German or Dutch
_ENGLISH = set('''the and to it for with that this are at by from have not its their they you she can which when what were been
there than then but if each about into after before would could should does did how who our your his them these
those'''.split())
# the commonest small words of those six languages that English does not use
_NOT_ENGLISH = set('''les une dans que qui avec nous vous sont aux cette
el los las una para por del pero como cuando
os uma com dos das mais quando ele ela
il gli che della delle degli nella sono anche questo questa
der das und ist nicht ein eine einer f\u00fcr auf dem von zu wird sie auch sich bei nach wir aber oder
het een voor niet dat ze naar ook aan zijn wordt maar deze bij'''.split())


def reads_as_english(rows, lang=None):
    """Is this script English, the language the cadence rules, the verb list and the number words are written for?
    `lang` settles it when given ("en", "en-GB", "ja"). Otherwise the script is read as English unless there is
    evidence that it is not: most of its letters are not Latin letters; or, in a script of thirty words or more,
    fewer than one word in twenty is a small word that marks English while at least one word in twenty is a small
    word of another language or carries a letter English does not use. A terse English script with few small words
    is still English: the rules are never switched off for want of evidence."""
    if lang:
        return str(lang).lower().startswith('en')
    text = ' '.join(str(r.get('text') or '') for r in rows or [] if isinstance(r, dict))
    letters = [c for c in text if c.isalpha()]
    if letters and sum(1 for c in letters if c.isascii()) * 2 < len(letters):
        return False
    words = [w.lower() for w in WORD_RE.findall(text)]
    if len(words) < 30:
        return True
    english = sum(1 for w in words if w in _ENGLISH)
    other = sum(1 for w in words if w in _NOT_ENGLISH or not w.isascii())
    return english * 20 >= len(words) or other * 20 < len(words)


def narrators(rows, cfg=None):
    """(narrating voices, verbatim voices, how they were told apart). Listed in qa.json "verbatim_voices", or else
    the voice with the most words narrates and every other voice is verbatim. A list that names no voice of this
    script (one copied from another film) is not followed: the voice with the most words narrates, and lint() says so."""
    cfg = cfg or {}
    words = {}
    for r in rows:
        words[r['voice']] = words.get(r['voice'], 0) + count_words(r['text'])
    voices = list(words)
    listed = cfg.get('verbatim_voices')
    stale = False
    if isinstance(listed, (list, tuple)):
        verb = [v for v in voices if v in set(map(str, listed))]
        if verb or not listed or not voices:
            return [v for v in voices if v not in verb], verb, 'listed in qa.json'
        stale = True
    if not voices:
        return [], [], 'no voice'
    top = max(voices, key=lambda v: (words[v], -voices.index(v)))
    return [top], [v for v in voices if v != top], 'the voice with the most words' + ('; qa.json lists none of this script\'s voices' if stale else '')


def _name_line(text, glossary=None):
    """Is this sentence only a product name ("Acme Console.", "On Acme Data Cloud.")?"""
    toks = re.findall(r"[^\W_]+(?:['\u2019\-][^\W_]+)*", text)
    if not toks or len(toks) > 10:
        return False
    body = re.sub(r'^[\W_]*(?:(?:on|with|by|from)\s+)?', '', _squash(text), flags=re.I).rstrip('.!?\u2026 ')
    for nm in _glossary_names(glossary):
        rx = _name_rx(nm)
        if rx is not None and rx.fullmatch(body):
            return True
    named = [t for t in toks if any(c.isupper() for c in t)]
    return len(named) >= 2 and all(any(c.isupper() for c in t) or t.lower() in _CONNECT for t in toks)


def _triple(text):
    """The three items of a verbless "A, B and C" or "A, B, C." when each has one or two words, else None."""
    body = text.rsplit(':', 1)[-1].strip().rstrip('.!?\u2026"\'\u201d\u2019 ')
    parts = [p.strip() for p in body.split(',') if p.strip()]
    if len(parts) == 2:
        m = re.match(r'(.+?)\s+(?:and|or)\s+(.+)$', parts[1], re.I)
        if m:
            parts = [parts[0], m.group(1), m.group(2)]
    if len(parts) != 3:
        return None
    parts[2] = re.sub(r'^(?:and|or)\s+', '', parts[2], flags=re.I)
    return parts if all(1 <= count_words(p) <= 2 for p in parts) else None


def _chain_parts(text):
    """How many clauses of a sentence stand side by side, joined by commas and "and", each with its own verb. What
    follows a colon or a semicolon is an explanation, not one more link, so each side is counted alone."""
    best = 0
    for piece in re.split(r'[:;]', text):
        T = _tokens(piece)
        parts, cur, joined = [], [], False
        for i, t in enumerate(T):
            if t['low'] == 'and':
                if cur:
                    parts.append(cur)
                    cur = []
                joined = joined or bool(parts)
                continue
            cur.append(i)
            if t['brk']:
                parts.append(cur)
                cur = []
        if cur:
            parts.append(cur)
        n = 0
        for pi, seg in enumerate(parts):
            lead = T[seg[0]]['low']
            if pi and (lead in _SUB_MID or lead in ('so', 'but', 'because') or lead in _PREP):
                continue                                         # a cause, a condition or a place, not one more action
            if any(_finite_at(T, seg, k, relaxed=True) for k in range(len(seg))):
                n += 1
        best = max(best, n if joined else 0)
    return best


def _has_joiner(text):
    nums = [(t['s'], t['e']) for t in find_numbers(text)]
    for m in re.finditer(r"[^\W_]+", text):
        if m.group(0).lower() in JOINERS and not any(a <= m.start() < b for a, b in nums):
            return True
    return False


_CLOCK_UNIT = re.compile(r'(?:milliseconds?|seconds?|minutes?|hours?)$', re.I)
# a period the film names, not a time it measured: "the ninety days", "those first six weeks", "every four hours"
_PERIOD_LEAD = re.compile(r'\b(?:the|this|that|these|those|its|their|our|your|his|her|every|each|all|both)\s+'
                          r'(?:(?:first|last|next|past|coming|same|whole|full|entire|following|previous|final|opening)\s+)?$', re.I)
# what brings a measured time in: "in two days", "within four weeks", "took nine days", "from three weeks", "down to two days"
_MEASURE_LEAD = re.compile(r'\b(?:in|within|inside|under|from|down\s+to|takes?|took|taken|taking)\s+'
                           r'(?:(?:just|only|about|around|roughly|nearly|almost|barely)\s+)?'
                           r'(?:(?:under|over|less\s+than|more\s+than|fewer\s+than)\s+)?$', re.I)
_TO_LEAD = re.compile(r'\bto\s+(?:(?:just|only|about|around|roughly|nearly|almost|barely|under|over)\s+)?$', re.I)
_SOONER = re.compile(r'\s+(?:faster|sooner|earlier|quicker|shorter|less|ahead|early)\b', re.I)


def _stopwatch(text):
    """Does the sentence hold a measured time or a speed? A figure in milliseconds, seconds, minutes or hours; a
    figure in days, weeks, months or years that a measuring word brings in ("in two days", "took nine days", "from
    three weeks to two days") or a comparison follows ("two days sooner"); or a speed ("twice as fast", "in
    seconds"). A named period is not one: "the ninety days", "four weeks on one site", "we stay for six weeks"."""
    for t in find_numbers(text):
        if not t['vals']:
            continue
        m = re.match(r'(?:[\s-]+[A-Za-z-]+){0,1}[\s-]+(' + _TIME_UNIT + r')\b', text[t['e']:], re.I)
        if not m:
            continue
        before = text[:t['s']]
        if _PERIOD_LEAD.search(before):
            continue                                             # "the ninety days": a period, whatever its unit
        if _CLOCK_UNIT.match(m.group(1)) or _MEASURE_LEAD.search(before) or _SOONER.match(text[t['e'] + m.end():]) \
                or (_TO_LEAD.search(before) and re.search(r'\bfrom\b', before, re.I)):
            return True
    return bool(_SPEED_RE.search(text))


def _clean_glossary(g):
    """(the glossary with every key in the shape the checks read, what was wrong with it). A glossary that is not an
    object is dropped; a "terms" or "retired" that is not a list, or a "spoken" that is not an object, is emptied."""
    if g is None:
        return None, []
    if not isinstance(g, dict):
        return None, ['the glossary is not an object']
    out, bad = dict(g), []
    for key, typ in (('terms', list), ('retired', list), ('spoken', dict)):
        if out.get(key) is not None and not isinstance(out[key], typ):
            bad.append('the glossary "%s" is not %s' % (key, 'an object' if typ is dict else 'a list'))
            out[key] = typ()
    if isinstance(out.get('spoken'), dict):
        out['spoken'] = {str(k): v for k, v in out['spoken'].items() if isinstance(v, str)}
    return out, bad


def _clean_claims(doc):
    """(claims.json with every key in the shape the ledger reads, what was wrong with it): a list where a list is
    read, an object for "values"."""
    if not isinstance(doc, dict):
        return None, ([] if doc is None else ['claims.json is not an object'])
    out, bad = dict(doc), []
    for key in ('claims', 'numbers', 'words', 'not_claims'):
        if out.get(key) is not None and not isinstance(out[key], list):
            bad.append('claims.json "%s" is not a list' % key)
            out[key] = []
    if out.get('values') is not None and not isinstance(out['values'], dict):
        bad.append('claims.json "values" is not an object')
        out['values'] = {}
    return out, bad


def _waiver_for(f, waive):
    for w in waive:
        if w.get('_bad'):
            continue
        ph = w['phase']
        if w['rule'] == f['rule'] and (ph == '*' or ph == f.get('phase') or ph == '%s/%s' % (f.get('scene'), f.get('phase'))):
            w['_used'] = True
            return w
    return None


def waive_findings(findings, waive, res=None):
    """qa.json narration.waive applied to findings that lint() did not make itself: those of check_cues().

    -> (fails, warns). A finding that a waiver covers (the same rule, and the phase as "name", "scene/name" or "*")
    becomes a warning that carries the waiver's reason; the others stay failures. A waiver that is not
    {rule, phase, reason} with three non-empty strings is passed over, as lint() passes over it. Given a lint()
    result as `res`, the two lists are added to it and its counts are brought up to date."""
    good = [dict(w, _bad=False) for w in (waive if isinstance(waive, (list, tuple)) else [])
            if isinstance(w, dict) and all(isinstance(w.get(k), str) and w[k].strip() for k in ('rule', 'phase', 'reason'))]
    fails, warns = [], []
    for f in findings or []:
        w = _waiver_for(f, good)
        if w:
            warns.append(dict(f, level='warn', waived=w['reason'], why='%s (waived: %s)' % (f['why'], w['reason'])))
        else:
            fails.append(f)
    if isinstance(res, dict):
        res.setdefault('fails', []).extend(fails)
        res.setdefault('warns', []).extend(warns)
        counts = res.setdefault('counts', {})
        counts['waived'] = counts.get('waived', 0) + len(warns)
        counts['fails'], counts['warns'] = len(res['fails']), len(res['warns'])
        rules = counts.setdefault('rules', {})
        for f in fails + warns:
            rules[f['rule']] = rules.get(f['rule'], 0) + 1
    return fails, warns


def spoken_form(text, say):
    """A line as the generator sends it to the voice: each whole-word use of a written form of pronunciation.json
    "say" replaced by its spoken spelling. A written form that already stands inside its spoken spelling is left
    alone ("Data Cloud" in "Acme Data Cloud"). The rule is the one of gen_vo_multivoice.spoken_form; this file cannot
    import the generator, so it holds its own copy and a repo test compares the two."""
    forms = {w: s for w, s in (say.items() if isinstance(say, dict) else [])
             if isinstance(w, str) and isinstance(s, str) and w.strip() and s.strip() and w != s}
    if not forms:
        return text
    edge = r'(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])'
    standing = [m.span() for w, s in forms.items() if w in s for m in re.finditer(edge % re.escape(s), text)]
    out, at = [], 0
    for m in re.finditer(edge % '|'.join(re.escape(w) for w in sorted(forms, key=len, reverse=True)), text):
        if any(a <= m.start() and m.end() <= b for a, b in standing):
            continue
        out.append(text[at:m.start()] + forms[m.group(0)])
        at = m.end()
    return ''.join(out) + text[at:]


def lint(rows, cfg=None):
    """Check the spoken lines against the narration standard.

    -> {"fails": [...], "warns": [...], "counts": {...}, "budget": {device: {limit, count, over, instances}},
        "register", "narrator", "verbatim", "notes"}. Every finding names its scene, phase, rule and the
    offending text. A waived finding is reported under "warns" with the reason and is counted."""
    cfg = dict(cfg or {})
    rows = [_row(r) for r in rows or [] if isinstance(r, dict)]
    fails, warns, notes = [], [], []
    many = len({r['scene'] for r in rows}) > 1
    for r in rows:
        r['where'] = ('%s/' % r['scene'] if many else '') + r['phase']
    english = reads_as_english(rows, cfg.get('lang'))
    if not english:
        notes.append('the script does not read as English: the cadence rules, the verb test, the figure and absolute words and the '
                     'symbol rules were not applied; structure, breath, the glossary, banned phrases and the pronunciation lists were')
    register = cfg.get('register') or 'product'
    if register not in REGISTERS:
        fails.append(_finding('config', 'fail', None, str(register), 'unknown register: use boardroom, product or showreel'))
        register = 'product'
    limits = {d: BUDGETS[d][REGISTERS.index(register)] for d in DEVICES}
    for key, typ in (('budgets', dict), ('waive', list), ('verbatim_voices', list)):
        if cfg.get(key) is not None and not isinstance(cfg[key], typ):
            fails.append(_finding('config', 'fail', None, '%s: %r' % (key, cfg[key]), 'qa.json narration.%s must be %s' % (key, 'an object' if typ is dict else 'a list')))
            cfg[key] = None
    for d, n in (cfg.get('budgets') or {}).items():
        if d in limits and isinstance(n, int) and not isinstance(n, bool) and n >= 0:
            limits[d] = n
        else:
            fails.append(_finding('config', 'fail', None, '%s: %r' % (d, n), 'qa.json narration.budgets takes a device name and a whole number'))
    waive = []
    for w in cfg.get('waive') or []:
        ok = isinstance(w, dict) and all(isinstance(w.get(k), str) and w[k].strip() for k in ('rule', 'phase', 'reason'))
        if not ok:
            fails.append(_finding('config', 'fail', None, json.dumps(w, ensure_ascii=False)[:120], 'a waiver needs a rule, a phase and a reason'))
        waive.append(dict(w, _bad=not ok) if isinstance(w, dict) else {'_bad': True})
    glossary, bad_shape = _clean_glossary(cfg.get('glossary'))
    claims, more = _clean_claims(cfg.get('claims'))
    if cfg.get('banned_phrases') is not None and not isinstance(cfg['banned_phrases'], (list, tuple)):
        more = more + ['qa.json "banned_phrases" is not a list']
        cfg['banned_phrases'] = None
    for why in bad_shape + more:
        fails.append(_finding('config', 'fail', None, why, 'not in the shape the check reads: nothing in it was applied'))
    narr, verbatim, how = narrators(rows, cfg)
    listed = [str(v) for v in cfg.get('verbatim_voices') or []] if isinstance(cfg.get('verbatim_voices'), (list, tuple)) else []
    if listed and rows and not any(v in {r['voice'] for r in rows} for v in listed):
        warns.append(_finding('config', 'warn', None, 'verbatim_voices: %s' % ', '.join(listed),
                              'qa.json narration.verbatim_voices names no voice of this script (it has %s): the voice with the most words '
                              'was taken as the narrator; list the voices that do not narrate' % (', '.join(sorted({r['voice'] for r in rows if r['voice']})) or 'none')))
    else:
        for v in listed:
            if v not in {r['voice'] for r in rows}:
                notes.append('verbatim voice "%s" speaks no line of this script' % v)
    if rows and not narr:
        notes.append('every voice is listed as verbatim: the device counts and the cadence warnings have nothing to read')
    runs = _runs(rows)
    sents = sorted((s for run in runs for s in run), key=lambda s: (s['row'], s['k']))
    for s in sents:
        s['narr'] = s['voice'] in narr
        s['verb'] = has_verb(s['text']) if s['n'] <= 12 else True
        s['signoff'] = False
    nsents = [s for s in sents if s['narr']]
    if nsents and not nsents[-1]['verb'] and _name_line(nsents[-1]['text'], glossary):
        nsents[-1]['signoff'] = True
    for s in sents:
        s['beat'] = s['narr'] and not s['signoff'] and (s['n'] <= 3 or (s['n'] <= 12 and not s['verb']))
        s['full'] = not s['signoff'] and s['n'] >= 4 and (s['verb'] or s['n'] > 12)
    nruns = [[s for s in run] for run in runs if run and run[0]['voice'] in narr] if english else []
    if not english:
        nsents = []
        for s in sents:
            s['signoff'] = s['beat'] = False
    dev = {d: [] for d in DEVICES}                               # device -> instances
    hard = []                                                    # instances that fail whatever the budget says

    # ---- structure, drafts
    seen = {}
    final = str(cfg.get('status') or 'draft').strip(_JS_TRIM).lower() == 'approved'
    for r in rows:
        if not WORD_RE.search(r['text']):
            fails.append(_finding('structure', 'fail', r, r['text'], 'the phase has no text' if not r['text'] else 'the phase holds no word to speak'))
        if not r['voice']:
            fails.append(_finding('structure', 'fail', r, r['text'], 'the phase names no voice'))
        key = (r['scene'], r['kind'], r['phase'])
        if key in seen:
            fails.append(_finding('structure', 'fail', r, r['text'], 'two phases of "%s" are named "%s": the second would overwrite the first' % (r['scene'], r['phase'])))
        seen[key] = True
        if not re.fullmatch(r'[A-Za-z0-9_]+', r['phase'] or ''):
            warns.append(_finding('structure', 'warn', r, r['phase'], 'a phase name of letters, digits and underscores is what the picture can key to'))
        if r['draft']:
            (fails if final else warns).append(_finding('draft', 'fail' if final else 'warn', r, r['text'],
                                                        'a draft line in an approved film: write it from its take, then remove "draft"' if final
                                                        else 'marked draft: written before its take exists'))

    # ---- advert cadence (the narrator only)
    for run in nruns:
        seq = []
        for s in run + [None]:
            if s is not None and s['beat']:
                seq.append(s)
                continue
            if len(seq) >= 2:
                f = _finding('fragment_run', 'fail', seq[0], ' '.join(x['text'] for x in seq), '%d beats in a row' % len(seq), size=len(seq))
                dev['fragment_run'].append(f)
                if len(seq) > RUN_MAX:
                    f['why'] += ': a run of more than %d always fails' % RUN_MAX
                    hard.append(f)
            short = []
            for x in seq + [None]:
                if x is not None and x['n'] <= 3:
                    short.append(x)
                    continue
                if len(short) >= 3:
                    dev['triad'].append(_finding('triad', 'fail', short[0], ' '.join(y['text'] for y in short),
                                                 '%d beats of three words or fewer in a row' % len(short)))
                short = []
            seq = []
    contrast_second = set()
    for run in nruns:
        for i, s in enumerate(run):
            text = s['text']
            # slogan
            if not s['signoff'] and not s['verb'] and s['n'] <= 12:
                segs = [re.sub(r'^(?:and|or|but|so)\s+', '', p.strip(), flags=re.I) for p in re.split(r'[,;:]', text) if p.strip()]
                # "Nine stations, one console.": a count, then "one ..." (not "one minute ten", not "one of them")
                later = [p for p in segs[1:] if figure_groups(segs[0]) and re.match(r'(?:one|same|zero|no)\s+(?!of\b)[^\W\d_]', p, re.I)
                         and not figure_groups(p)]
                lead = re.sub(r'^[\W_]*(?:(?:and|or|but|so)\s+)?', '', text, flags=re.I)
                lead_w = WORD_RE.search(lead).group(0).lower() if WORD_RE.search(lead) else ''
                why = None
                if lead_w in _SLOGAN_OPEN and not _STAMP_RE.match(lead):     # "One in the morning, ..." is a time, not a claim
                    why = 'a verbless line that opens with "%s"' % lead_w
                elif re.match(r'^[\W_]*from\b.+\bto\b', text, re.I):
                    why = 'a verbless "From X, to Y"'
                elif _TAIL_RE.search(text):
                    why = 'a verbless line that ends ", not ..."'
                elif later:
                    why = 'a verbless "many, one" line'
                if why:
                    dev['slogan'].append(_finding('slogan', 'fail', s, text, why + ': a short line that carries a claim'))
            # contrast
            used_not = False
            for m in _PHRASE_RE.finditer(text):
                used_not = used_not or m.group(0).lower().startswith('not')
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text, '"%s"' % _squash(m.group(0).lower())))
            m = _TAIL_RE.search(text)
            if m and s['verb'] and not find_numbers(m.group(1)):
                used_not = True
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text, 'ends ", not %s"' % m.group(1)))
            elif m:
                used_not = True
            nxt = run[i + 1] if i + 1 < len(run) else None
            if not used_not and _NEG_RE.search(text) and nxt is not None and _NEXT_RE.match(nxt['text']):
                contrast_second.add(id(nxt))
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text + ' ' + nxt['text'], '"not X. It is Y."', row2=nxt['row']))
            elif not used_not and _DECIDES_RE.search(text):
                # "Acme Assistant does not decide. The planner books the crew.": who decides, with the sentence that says who does
                pair = nxt is not None and not nxt['q'] and nxt['verb'] and not _NEG_RE.search(nxt['text'])
                if pair:
                    contrast_second.add(id(nxt))
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text + (' ' + nxt['text'] if pair else ''),
                                                     'a statement of who decides: earned, and counted as a contrast',
                                                     **({'row2': nxt['row']} if pair else {})))
            elif not used_not and nxt is not None and _STILL_RE.search(text) and _BUT_RE.match(nxt['text']):
                contrast_second.add(id(nxt))
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text + ' ' + nxt['text'],
                                                     'a concession, "still ... But ...": earned when it is honest, and counted as a contrast', row2=nxt['row']))
            elif not used_not and _STILL_BUT_RE.search(text):
                dev['contrast_pair'].append(_finding('contrast_pair', 'fail', s, text,
                                                     'a concession, "still ..., but now ...": earned when it is honest, and counted as a contrast'))
            # triad as a list; a time and a place hold a figure ("Tuesday, six ten, depot four.") and are not one
            if not s['signoff'] and not s['verb'] and s['n'] <= 12 and _triple(text) and not figure_groups(text):
                dev['triad'].append(_finding('triad', 'fail', s, text, 'a verbless list of three'))
            # a question the narrator answers
            if s['q'] and not (i and run[i - 1]['q']) and i + 1 < len(run) and not run[i + 1]['q'] and run[i + 1]['row'] - s['row'] <= 1:
                # a question the line says somebody asks or types: before a colon, earlier in the phase, or in the sentence before
                relayed = bool(_ASK_CUE.search(text.rsplit(':', 1)[0]) if ':' in text else False) or any(
                    _ASK_CUE.search(x['text']) for x in run[:i] if x['row'] == s['row']) or bool(i and _ASK_CUE.search(run[i - 1]['text']))
                if not relayed:
                    dev['self_question'].append(_finding('self_question', 'fail', s, text + ' ' + run[i + 1]['text'],
                                                         'the narrator asks and answers; say it as a statement, or give the question to a person in the film'))
            # run-up
            m = _RUNUP_RE.match(re.sub(r'^[\W_]+', '', text))
            if m:
                dev['run_up'].append(_finding('run_up', 'fail', s, text, 'opens with "%s": it announces instead of telling' % _squash(m.group(0).lower())))
            # hype
            names = [(x.start(), x.end()) for nm in _glossary_names(glossary) for rx in [_name_rx(nm)] if rx for x in rx.finditer(text)]
            for m in _HYPE_RE.finditer(text):
                if any(a <= m.start() and m.end() <= b for a, b in names):
                    continue                                     # part of a product name in the glossary
                if m.group(0).lower() == 'harness' and _HARNESS_NOUN.search(text[:m.start()]):
                    continue                                     # "the wiring harness" is a part, not a promise
                if m.group(0).lower() == 'leverage' and re.match(r'\s+ratios?\b', text[m.end():], re.I):
                    continue                                     # "the leverage ratio" is a bank's figure, not a promise
                dev['hype_word'].append(_finding('hype_word', 'fail', s, text, '"%s": say what it does, in plain words' % _squash(m.group(0).lower()), word=m.group(0).lower()))
    # echo lines (after the contrast pairs are known)
    for run in nruns:
        for i, s in enumerate(run):
            if i == 0 or s['n'] > 6 or id(s) in contrast_second or run[i - 1]['n'] <= s['n']:
                continue
            m = _ECHO_RE.match(s['text'])
            if not m or count_words(m.group('rest')) > 2:
                continue                                         # "This is the station map." names a thing
            if find_numbers(s['text']) or any(t['cap'] and not t['first'] for t in _tokens(s['text'])):
                continue                                         # a definition: it holds a name or a figure
            dev['echo_line'].append(_finding('echo_line', 'fail', s, s['text'], 'a short line that tells the viewer what to think of the fact before it'))
    # the close
    if nsents:
        tail, k = [], len(nsents) - 1
        while k >= 0 and not nsents[k]['full']:
            if tail and tail[0]['row'] - nsents[k]['row'] > 1:
                break                                            # another voice spoke in between: the close starts after it
            tail.insert(0, nsents[k])
            k -= 1
        for s in tail:
            dev['stacked_close'].append(_finding('stacked_close', 'fail', s, s['text'],
                                                 'the sign-off, after the outcome sentence' if s['signoff'] else 'a line after the outcome sentence'))
        if nsents[-1]['signoff']:
            warns.append(_finding('signoff_name', 'warn', nsents[-1], nsents[-1]['text'],
                                  'a bare product name is the last spoken line: the end card can carry the name'))
    # two contrasts in neighbouring phases
    cp = sorted(dev['contrast_pair'], key=lambda f: rows_index(rows, f))
    for a, b in zip(cp, cp[1:]):
        if rows_index(rows, b) - max(rows_index(rows, a), a.get('row2', -1)) <= 1:
            for f in (a, b):
                if f not in hard:
                    f['why'] += '; two contrasts in neighbouring phases always fail'
                    hard.append(f)

    # ---- memo cadence and writing for the mouth (the narrator only, always a warning)
    for run in nruns:
        def key(s):
            """The pronoun a sentence opens with ("It's" opens with "it"), or '' when it opens with another word."""
            m = WORD_RE.search(s['text'])
            w = re.split(_AP, m.group(0).lower())[0] if m else ''
            return w if w in SAME_START else ''
        grp = []
        for s in run + [None]:
            if s is not None and grp and key(s) == key(grp[-1]) and key(s):
                grp.append(s)
                continue
            if len(grp) >= 3:
                warns.append(_finding('same_start', 'warn', grp[0], ' '.join(x['text'] for x in grp),
                                      '%d sentences in a row open with "%s": vary the shape, or name the thing' % (len(grp), key(grp[0]).capitalize())))
            grp = [s] if s is not None else []
        flat = []
        for s in run + [None]:
            if s is not None and 5 <= s['n'] <= 12 and ':' not in s['text'] and not _has_joiner(s['text']) and not s['q']:
                flat.append(s)
                continue
            if len(flat) >= 4:
                ordinal = sum(1 for x in flat if any(w.lower() in _ORDINAL for w in WORD_RE.findall(x['text'])[:3]))
                if ordinal < 3:                                  # "The first ... The second ... The third ...": parallel actions, told as asked
                    warns.append(_finding('flat_run', 'warn', flat[0], ' '.join(x['text'] for x in flat),
                                          '%d short sentences in a row, one fact each and nothing joining them: join a cause to its effect, or let two facts share a sentence' % len(flat)))
            flat = []
        for s in run:
            text = s['text']
            if _BACKFILL_RE.match(text):
                warns.append(_finding('backfill', 'warn', s, text, 'a fact added after the sentence it belongs to: lead with it, or join the two'))
            if s['n'] > 20 and _chain_parts(text) >= 3:
                warns.append(_finding('comma_chain', 'warn', s, text, 'three or more actions in one sentence of %d words: give each action its own sentence' % s['n']))
            thats = len(re.findall(r'\bthat\b', re.sub(r'^[\W_]*that\b', '', text, flags=re.I), re.I))
            m = _PAGE_RE.search(text)
            if m or thats >= 3:
                warns.append(_finding('page_syntax', 'warn', s, text, ('"%s" is written syntax' % _squash(m.group(0).lower())) if m else 'three "that" clauses in one sentence'))
    if nsents:
        body = [s for s in nsents if not s['signoff']]
        if body and _stopwatch(body[-1]['text']):
            warns.append(_finding('close_on_stopwatch', 'warn', body[-1], body[-1]['text'],
                                  'the last line holds a measured time: say the time where the answer appears, and end on what changed'))
        if len(body) >= 8:
            joined = sum(1 for s in body if _has_joiner(s['text']))
            if joined * 4 < len(body):
                warns.append(_finding('few_joiners', 'warn', None, '%d of %d narrator sentences hold a joining word' % (joined, len(body)),
                                      'fewer than one sentence in four joins two things (and, but, so, because, which, when, while ...)'))
    # an answer read aloud gets verbs: a label, a colon and a value are for the eye (the verbatim voices; never a question)
    for s in sents if english else []:
        if s['narr'] or s['q'] or s['n'] > 20 or not _LABEL_RE.match(s['text']):
            continue
        if not (s['verb'] if s['n'] <= 12 else has_verb(s['text'])):
            warns.append(_finding('label_colon', 'warn', s, s['text'],
                                  'a label, a colon and a value with no verb: read aloud, an answer gets a verb ("The likely cause is ...")'))
    # a pitch is a team speaking in its own voice to the person watching, and it ends on a plain invitation.
    # Read when film.json "genre" is "pitch", in any register: a showreel that is not a pitch is left alone.
    if english and str(cfg.get('genre') or '').strip().lower() == 'pitch' and narr:
        nrows = [r for r in rows if r['voice'] in narr and r['text']]
        said = ' '.join(r['text'] for r in nrows)
        third = len(_THIRD_RE.findall(said))
        if third >= 3 and not _YOU_RE.search(said):
            warns.append(_finding('third_person_pitch', 'warn', None, '"the customer" or "customers" %d times, "you" or "your" never' % third,
                                  'a pitch speaks to the person watching: say "you" and "your"'))
        if nrows and not _WE_RE.search(said):
            warns.append(_finding('third_person_pitch', 'warn', None, '"we", "our" or "us" never',
                                  'the team does not speak in its own voice: a pitch says "we" and "our", not the name of the team from a distance'))
        if nrows:
            close = nrows[-1]['text']
            first = split_sentences(close)[:1]
            if len(nrows) > 1 and (_name_line(close, glossary) or (first and _name_line(close[first[0][0]:first[0][1]], glossary))):
                close = nrows[-2]['text'] + ' ' + close           # a phase that is, or opens with, the sign-off is not the whole close
            if not _INVITE_RE.search(close):
                warns.append(_finding('no_ask', 'warn', nrows[-1], nrows[-1]['text'],
                                      'the last narrator phase holds no invitation (%s): a pitch ends on what the viewer keeps and a plain invitation'
                                      % ', '.join(INVITATIONS)))

    # ---- every voice: breath, figures
    for s in sents:
        if s['n'] > BREATH_MAX:
            fails.append(_finding('breath', 'fail', s, s['text'], '%d words in one sentence (the limit is %d): split it at a joint' % (s['n'], BREATH_MAX)))
        g = figure_groups(s['text']) if english else []
        if len(g) > FIGURES_MAX:
            warns.append(_finding('number_load', 'warn', s, s['text'], '%d figures in one sentence (%s): three are the limit the ear can hold'
                                  % (len(g), ', '.join(x[2] for x in g))))

    # ---- every voice: speakable, glossary, absolutes (phase by phase)
    pron = cfg.get('pronunciation') if isinstance(cfg.get('pronunciation'), dict) else {}
    ids = cfg.get('voice_ids') if isinstance(cfg.get('voice_ids'), dict) else {}

    def voice_lists(voice, key):
        out = []
        per_voice = pron.get('voices') if isinstance(pron.get('voices'), dict) else {}
        blocks = [pron.get('all')] + [per_voice.get(k) for k in (voice, ids.get(voice)) if k]
        for b in blocks:
            if isinstance(b, dict) and b.get(key):
                out.append(b[key])
        return out
    spoken = dict((glossary or {}).get('spoken') or {}) if isinstance((glossary or {}).get('spoken'), dict) else {}
    for t in (glossary or {}).get('terms') or []:
        if isinstance(t, dict) and isinstance(t.get('say'), str) and isinstance(t.get('name'), str) and t['say'].strip() \
                and _squash(t['say']) != _squash(t['name']):
            spoken.setdefault(_squash(t['name']), _squash(t['say']))
    L = build_ledger(claims, glossary, cfg.get('labels'))
    strict_sweeping = str(cfg.get('sweeping') or 'warn').strip().lower() == 'fail'     # qa.json "absolutes": {"sweeping": "fail"}
    banned = [str(b) for b in cfg.get('banned_phrases') or [] if isinstance(b, str) and b.strip()]
    banned_atoms = [(b, [a[0] for a in atomize(b)]) for b in banned]
    for r in rows:
        text = r['text']
        if not text:
            continue
        bad = []
        # what the voice receives: the generator sends each written form that pronunciation.json "say" lists for this
        # voice (the "all" block, then the block of its role, then of its voice id) in its spoken spelling, so such a
        # form is not a finding. The checks below read the line as it is sent; the finding quotes it as it is written.
        lexicon = {}
        for d in voice_lists(r['voice'], 'say'):
            if isinstance(d, dict):
                lexicon.update({k: v for k, v in d.items() if isinstance(k, str) and isinstance(v, str)})
        sent = spoken_form(text, lexicon)
        if english and re.search(r'\d', sent):
            bad.append('digits (%s): write numbers as they are said' % ', '.join(sorted(set(re.findall(r'[\w.,]*\d[\w.,%]*', sent)))[:4]))
        sym = sorted(set(_SYMBOL_RE.findall(sent))) if english else []
        if sym:
            bad.append('symbols (%s)' % ' '.join(sym[:6]))
        if english and re.search(r'[()\[\]{}<>]', sent):
            bad.append('brackets')
        if english and re.search(r'[/\\]', sent):
            bad.append('a slash')
        if english and _DASH_RE.search(sent):
            bad.append('a dash used as punctuation')
        dm = _DOMAIN_RE.search(sent) if english else None
        if dm:
            bad.append('a web address ("%s"): say it, or put it on screen' % dm.group(0))
        # a form that only the glossary lists ("spoken", or a term's "say") still reaches the voice as it is written:
        # the generator does not apply the glossary
        for written, form in sorted(spoken.items()):
            if written.strip() and written != form and re.search(r'(?<![A-Za-z0-9])' + re.escape(written) + r'(?![A-Za-z0-9])', sent) \
                    and not (written in form and re.search(r'(?<![A-Za-z0-9])' + re.escape(form) + r'(?![A-Za-z0-9])', sent)):
                bad.append('"%s" in its display form, which the glossary spells "%s" for the voice: write that spelling in the line, or list '
                           '"%s" under pronunciation.json "say" so that the generator sends it' % (written, form, written))
        first = (WORD_RE.search(sent).group(0).lower() if WORD_RE.search(sent) else '')
        initial = {str(w).lower() for lst in voice_lists(r['voice'], 'bad_initial') if isinstance(lst, list) for w in lst}
        if first and first in initial:
            bad.append('the phase starts with "%s", which this voice garbles at the start of an utterance: put another word first' % first)
        if bad:
            fails.append(_finding('unspeakable', 'fail', r, text, '; '.join(bad)))
        # glossary: never forms, retired words, banned phrases
        for t in (glossary or {}).get('terms') or []:
            if not isinstance(t, dict):
                continue
            ok = [m.span() for f in (_strs(t.get('name')) + _strs(t.get('display')) + _strs(t.get('say'))) for rx in [_name_rx(f)] if rx for m in rx.finditer(text)]
            for nv in _strs(t.get('never')):
                for rx, how2 in ((_word_rx(nv), ''), (_spaced_rx(nv), ', letter by letter')):
                    for m in rx.finditer(text) if rx is not None else []:
                        if not any(a <= m.start() and m.end() <= b for a, b in ok):
                            fails.append(_finding('glossary', 'fail', r, text, '"%s" is a never form of %s%s' % (m.group(0), t.get('name', 'a glossary term'), how2), word=m.group(0), kind='never'))
        for w in _strs((glossary or {}).get('retired')):
            for rx in (_word_rx(w), _spaced_rx(w) if w.isupper() else None):
                for m in rx.finditer(text) if rx is not None else []:
                    fails.append(_finding('glossary', 'fail', r, text, '"%s" is a retired word' % m.group(0), word=m.group(0), kind='retired'))
        low, atoms = text.lower(), [a[0] for a in atomize(text)]
        for b, batoms in banned_atoms:
            n = len(batoms)
            if b.lower() in low or (n and any(atoms[i:i + n] == batoms for i in range(len(atoms) - n + 1))):
                fails.append(_finding('glossary', 'fail', r, text, '"%s" is a banned phrase (qa.json banned_phrases)' % b, word=b, kind='banned'))
        # absolutes
        cv = cover(text, L) if english else {'abs': [], 'atoms': [], 'occ': []}
        extra = _sweeping_extra(text, cv) if english else []
        spans, said = split_sentences(text), set()
        for ab in sorted(cv['abs'] + extra, key=lambda a: a['s']):
            if ab['by'] is not None:
                continue
            k = next((n for n, (a, b) in enumerate(spans) if a <= ab['s'] < b), 0)
            if (k, ab['raw'].lower()) in said:
                continue                                         # "every month ... and every month": said once
            said.add((k, ab['raw'].lower()))
            s = dict(r, where='%s#%d' % (r['where'], k + 1), text=text[spans[k][0]:spans[k][1]] if spans else text)
            weak = ab.get('weak')
            listed = (' (it sits in %s, which has no source)' % weak['label']) if weak else ''
            if ab.get('kind') != 'sweeping':
                fails.append(_finding('absolute', 'fail', s, s['text'], '"%s" is under no claim that has a source%s: list the wording in claims.json with its source, or say what the film shows'
                                      % (ab['raw'], listed), word=ab['raw']))
            elif strict_sweeping:
                fails.append(_finding('absolute', 'fail', s, s['text'], '"%s" is a sweeping word under no sourced claim%s, and qa.json "absolutes" makes a sweeping word fail: '
                                      'list the wording in claims.json with its source, or say what the film shows' % (ab['raw'], listed), word=ab['raw'], sweeping=True))
            else:
                warns.append(_finding('absolute', 'warn', s, s['text'], '"%s" is a sweeping word under no sourced claim%s: the owner of the facts confirms it, or the line says what the film shows'
                                      % (ab['raw'], listed), word=ab['raw'], sweeping=True))
    # first mention of a glossary name
    partial = bool(cfg.get('partial'))
    for t in (glossary or {}).get('terms') or []:
        if not isinstance(t, dict) or not _strs(t.get('name')):
            continue
        fulls = [rx for f in (_strs(t.get('name')) + _strs(t.get('say')) + _strs(t.get('display'))) for rx in [_name_rx(f)] if rx]
        shorts = [(f, rx) for f in (_strs(t.get('short')) + _strs(t.get('after_first'))) for rx in [_name_rx(f)] if rx]
        first_full, early = None, []
        for ri, r in enumerate(rows):
            spans = [m.span() for rx in fulls for m in rx.finditer(r['text'])]
            hits = sorted((m.start(), f) for f, rx in shorts for m in rx.finditer(r['text'])
                          if not any(a <= m.start() and m.end() <= b for a, b in spans))
            start = min([a for a, _ in spans]) if spans else None
            for pos, f in hits:
                if first_full is None and (start is None or pos < start):
                    early.append((r, f))
            if spans and first_full is None:
                first_full = r
        for r, f in early:
            why = ('"%s" before the first full "%s" (first said in %s)' % (f, t['name'], first_full['where']) if first_full
                   else '"%s" is used and the full name "%s" is never said' % (f, t['name']))
            if partial:
                warns.append(_finding('glossary', 'warn', r, r['text'], why + '; only part of the script was read', kind='first_mention'))
            else:
                fails.append(_finding('glossary', 'fail', r, r['text'], why, word=f, kind='first_mention'))

    # ---- waivers and budgets
    def settle(items):
        kept, waived = [], []
        for f in items:
            w = _waiver_for(f, waive)
            if w:
                f = dict(f, level='warn', waived=w['reason'], why='%s (waived: %s)' % (f['why'], w['reason']))
                waived.append(f)
            else:
                kept.append(f)
        return kept, waived
    n_waived = 0
    fails, w1 = settle(fails)
    warns2, w2 = settle(warns)
    warns = warns2 + w1 + w2
    n_waived += len(w1) + len(w2)
    budget = {}
    for d in DEVICES:
        kept, waived = settle(dev[d])
        n_waived += len(waived)
        warns += waived
        over = len(kept) > limits[d]
        budget[d] = {'limit': limits[d], 'count': len(kept), 'over': over, 'instances': kept}
        for f in kept:
            forced = any(f is h for h in hard) or any(f.get('text') == h.get('text') and f['rule'] == h['rule'] and f['where'] == h['where'] for h in hard)
            if over:
                fails.append(dict(f, why='%s (%d in the film, the %s budget is %d: choose which to keep)' % (f['why'], len(kept), register, limits[d])))
            elif forced:
                fails.append(dict(f))
    for w in waive:
        if not w.get('_bad') and not w.get('_used') and w['rule'] not in REVISION_RULES:
            warns.append(_finding('config', 'warn', None, '%s in %s' % (w['rule'], w['phase']), 'this waiver matches no finding: remove it'))
    fails.sort(key=lambda f: rows_index(rows, f))                # in film order; what belongs to the whole film comes last
    warns.sort(key=lambda f: rows_index(rows, f))
    rules = {}
    for f in fails + warns:
        rules[f['rule']] = rules.get(f['rule'], 0) + 1
    counts = {'phases': len(rows), 'sentences': len(sents), 'narrator_sentences': len(nsents),
              'words': sum(count_words(r['text']) for r in rows), 'fails': len(fails), 'warns': len(warns), 'waived': n_waived,
              'rules': rules}
    if cfg.get('mode') == 'locked':
        notes.append('locked mode: the picture is keyed to this script; check a revision with --against OLD_vo_script.py')
    return {'fails': fails, 'warns': warns, 'counts': counts, 'budget': budget, 'register': register, 'narrator': narr,
            'verbatim': verbatim, 'narrator_how': how, 'notes': notes, 'english': english}


def rows_index(rows, f):
    """Where the phase of a finding sits in the script; the number of rows for a finding about the whole film."""
    return next((i for i, r in enumerate(rows) if r['scene'] == f.get('scene') and r['phase'] == f.get('phase')), len(rows))


# ================================================================================================ the read-aloud sign-off
def fingerprint(rows):
    """sha256 of the spoken lines: (scene, phase, voice, text) in order, white space collapsed."""
    data = [[str(r.get('scene', '')), str(r.get('phase', '')), str(r.get('voice', '')), _squash(r.get('text'))]
            for r in rows or [] if isinstance(r, dict)]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode('utf-8')).hexdigest()


def _scene_prints(rows):
    out = {}
    for r in rows or []:
        if isinstance(r, dict):
            out.setdefault(str(r.get('scene', '')), []).append(r)
    return {k: fingerprint(v) for k, v in out.items()}


def approval_file(script=None):
    """Where the sign-off of a script file is kept, relative to the project: vo/script_approval.json for vo_script.py
    (and when no script is named), vo/script_approval.<stem>.json for any other script file
    (vo/script_approval.vo_script_ja.json). One record per script file: signing a second-language script leaves
    the sign-off of the source script in place."""
    stem = os.path.splitext(os.path.basename(str(script)))[0] if script else ''
    if not stem or os.path.normcase(stem) == os.path.normcase('vo_script'):
        return APPROVAL
    return os.path.join('vo', 'script_approval.%s.json' % stem)


def _script_path(project, script):
    """The script file a sign-off is about: vo_script.py of the project unless another file is named."""
    if not script:
        return os.path.join(project, 'vo_script.py')
    return script if os.path.isabs(str(script)) else os.path.join(project, str(script))


def approve(project, by, mode='human', note='', rows=None, script=None):
    """Record that the narration was read aloud and signed off: {fingerprint, by, mode, note, scenes} in the file
    approval_file(script) names (vo/script_approval.json for vo_script.py). `mode` is "human" (a person read it
    aloud) or "delegated" (an agent ran under a delegated brief and nobody read it aloud). `scenes` holds one
    fingerprint per scene, so a later check of one scene still matches. `script` names a script file other than
    vo_script.py (a second language): its record is a file of its own and also carries "script", its file name."""
    if mode not in ('human', 'delegated'):
        raise ValueError('mode is "human" or "delegated"')
    if not str(by or '').strip():
        raise ValueError('a sign-off names who signed: --by "<name>"')
    project = os.path.abspath(project or '.')
    if rows is None:
        rows = load_rows(_script_path(project, script))
    doc = {'fingerprint': fingerprint(rows), 'by': str(by).strip(), 'mode': mode, 'note': str(note or '').strip(),
           'scenes': _scene_prints(rows)}
    rel = approval_file(script)
    if rel != APPROVAL:
        doc['script'] = os.path.basename(str(script))
    path = os.path.join(project, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(doc, fh, indent=1, ensure_ascii=False)
        fh.write('\n')
    return doc


def approval_mode(project, script=None):
    """The mode of the sign-off on file for a script (vo_script.py unless one is named): "human", "delegated", or
    None when there is none."""
    doc, err = _read_json(os.path.join(os.path.abspath(project or '.'), approval_file(script)))
    return str(doc.get('mode') or 'human') if not err and isinstance(doc, dict) and doc.get('fingerprint') else None


def check_approval(project, rows, script=None):
    """-> (state, detail); state is "signed", "stale" or "missing". Signed means the lines given here are the lines
    that were signed off: the whole script, or every scene among them. `script` names the script file the lines
    come from when it is not vo_script.py: its sign-off is a file of its own (approval_file)."""
    rel = approval_file(script).replace(os.sep, '/')
    path = os.path.join(os.path.abspath(project or '.'), approval_file(script))
    if not os.path.exists(path):
        return 'missing', 'no %s' % rel
    doc, err = _read_json(path)
    if err or not isinstance(doc, dict) or not doc.get('fingerprint'):
        return 'missing', '%s cannot be read as a sign-off' % rel
    who = '%s%s' % (doc.get('by') or 'somebody', ' (delegated: nobody read it aloud)' if doc.get('mode') == 'delegated' else '')
    if doc['fingerprint'] == fingerprint(rows):
        return 'signed', 'signed off by %s' % who
    mine, theirs = _scene_prints(rows), doc.get('scenes') if isinstance(doc.get('scenes'), dict) else {}
    if mine and all(theirs.get(k) == v for k, v in mine.items()):
        return 'signed', 'signed off by %s (%s)' % (who, ', '.join(sorted(mine)))
    changed = sorted(k for k, v in mine.items() if theirs.get(k) != v)
    return 'stale', 'the words changed after the sign-off by %s%s' % (who, (': ' + ', '.join(changed)) if theirs and changed else '')


# ================================================================================================ locked mode
def _norm_word(w):
    return re.sub(r'[\W_]', '', str(w).lower())


def _cue_tokens(text, split_hyphen=False):
    """The spoken tokens of a phase the way the film kit matches them: lower case, no punctuation."""
    if split_hyphen:
        text = re.sub(r'[-\u2010\u2011]', ' ', text or '')
    return [t for t in (_norm_word(x) for x in (text or '').split()) if t]


def _cue_list(cues, scene, phase):
    """The cues of one phase as [(word, nth)]. An entry may be [word, nth], [word] or the word alone; a key may be the
    phase name or "scene/phase"."""
    out = []
    cues = cues if isinstance(cues, dict) else {}
    for key in dict.fromkeys((phase, '%s/%s' % (scene, phase))):
        items = cues.get(key)
        for item in [items] if isinstance(items, str) else items if isinstance(items, (list, tuple)) else []:
            word, nth = (item, 1) if isinstance(item, str) else ((list(item) + [1])[:2] if isinstance(item, (list, tuple)) and item else (None, 1))
            if isinstance(word, (list, tuple, dict)):
                continue
            try:
                nth = max(1, int(nth or 1))
            except (TypeError, ValueError):
                nth = 1
            if word is not None and _cue_tokens(str(word)) and (str(word), nth) not in out:
                out.append((str(word), nth))
    return out


def _starts(toks, seq):
    k = len(seq)
    return [i for i in range(len(toks) - k + 1) if toks[i:i + k] == seq] if k else []


def estimate_seconds(text):
    """A pause-aware estimate of how long a line takes to say: letters spoken plus a fixed pause per sentence end and
    per comma. An estimate only: the synthesized clip against its slot is the real test."""
    letters = sum(len(re.sub(r'[\W_]', '', w)) for w in WORD_RE.findall(text or ''))
    return (LETTER_S * letters + SENTENCE_PAUSE_S * len(re.findall(r'[.!?\u2026]+', text or ''))
            + COMMA_PAUSE_S * len(re.findall(r'[,;:]', text or '')))


def _lis(seq):
    """Indices of a longest strictly increasing run of seq."""
    n = len(seq)
    if not n:
        return []
    best, prev = [1] * n, [-1] * n
    for i in range(n):
        for j in range(i):
            if seq[j] < seq[i] and best[j] + 1 > best[i]:
                best[i], prev[i] = best[j] + 1, j
    i = max(range(n), key=lambda x: (best[x], -x))
    out = []
    while i >= 0:
        out.append(i)
        i = prev[i]
    return out[::-1]


def compare(old_rows, new_rows, cues=None, cfg=None):
    """A revision of a script whose picture is already cut, checked against the script it replaces.

    cues = {phase: [[word, nth], ...]} (gather_cues builds it; a key may also be "scene/phase"; a word may be
    several words in a row). -> {"fails": [...], "warns": [...], "counts": {...}, "changed": [phase, ...]}.
    A bare "one" is ignored in the figure check, because it is usually a pronoun."""
    cfg = dict(cfg or {})
    cues = cues if isinstance(cues, dict) else {}
    old_rows, new_rows = [_row(r) for r in old_rows or [] if isinstance(r, dict)], [_row(r) for r in new_rows or [] if isinstance(r, dict)]
    fails, warns = [], []
    glossary = _clean_glossary(cfg.get('glossary'))[0]
    many = len({r['scene'] for r in list(old_rows) + list(new_rows)}) > 1

    def keyed(rows):
        out = {}
        for r in rows:
            out.setdefault((r['scene'], r['phase']), dict(r, where=('%s/' % r['scene'] if many else '') + r['phase']))
        return out
    O, N = keyed(old_rows), keyed(new_rows)
    for k, r in O.items():
        if k not in N:
            fails.append(_finding('phase_removed', 'fail', r, r['text'], 'the phase is gone: every later cut moves, and its cues have nothing to land on'))
    for k, r in N.items():
        if k not in O:
            fails.append(_finding('phase_added', 'fail', r, r['text'], 'a new phase: every later cut moves'))
    common_old = [k for k in O if k in N]
    common_new = [k for k in N if k in O]
    if common_old != common_new:
        keep = set(_lis([common_old.index(k) for k in common_new]))
        for i, k in enumerate(common_new):
            if i not in keep:
                fails.append(_finding('phase_order', 'fail', N[k], N[k]['text'], 'the phase changed place'))
    terms = []                                                   # (form, pattern, patterns of the full names it may sit inside)
    for t in (glossary or {}).get('terms') or []:
        if isinstance(t, dict):
            fulls = [rx for f in dict.fromkeys(_strs(t.get('name')) + _strs(t.get('say'))) for rx in [_name_rx(f)] if rx]
            for f in dict.fromkeys(_strs(t.get('name')) + _strs(t.get('say'))):
                if _name_rx(f) is not None and not any(f == x[0] for x in terms):
                    terms.append((f, _name_rx(f), []))
            for f in dict.fromkeys(_strs(t.get('short')) + _strs(t.get('after_first'))):
                if _name_rx(f) is not None and not any(f == x[0] for x in terms):
                    terms.append((f, _name_rx(f), fulls))

    def said(text, rx, inside):
        spans = [m.span() for x in inside for m in x.finditer(text)]
        return sum(1 for m in rx.finditer(text) if not any(a <= m.start() and m.end() <= b for a, b in spans))
    changed = []
    n_cues = 0
    for k in common_new:
        o, n = O[k], N[k]
        if o['voice'] != n['voice']:
            fails.append(_finding('speaker', 'fail', n, n['text'], 'the speaker changed from "%s" to "%s"' % (o['voice'], n['voice'])))
        if o['text'] == n['text']:
            continue
        changed.append(n['where'])
        # cue words
        placed = []
        for word, nth in _cue_list(cues, k[0], k[1]):
            seq = _cue_tokens(word)
            ot, nt = _cue_tokens(o['text']), _cue_tokens(n['text'])
            if len(_starts(ot, seq)) < nth and len(_starts(_cue_tokens(o['text'], True), seq)) >= nth:
                ot, nt = _cue_tokens(o['text'], True), _cue_tokens(n['text'], True)
            occ_o, occ_n = _starts(ot, seq), _starts(nt, seq)
            label = '"%s"%s' % (word, (' (occurrence %d)' % nth) if nth > 1 else '')
            if len(occ_o) < nth:
                warns.append(_finding('cue_unknown', 'warn', n, str(word), 'the cue %s is not spoken in the old line either: the cue list and the old script do not match' % label))
                continue
            n_cues += 1
            if not occ_n:
                fails.append(_finding('cue_gone', 'fail', n, str(word), 'the cue word %s is no longer spoken in this phase: the picture falls back to the start of the phase' % label))
                continue
            p_old = occ_o[nth - 1]
            amap = {}
            for a, b, size in SequenceMatcher(None, ot, nt, autojunk=False).get_matching_blocks():
                for d in range(size):
                    amap[a + d] = b + d
            mapped = amap.get(p_old)
            if mapped is not None and mapped not in occ_n:
                mapped = None
            if mapped is not None:
                now = occ_n.index(mapped) + 1
                if now != nth:
                    fails.append(_finding('cue_occurrence', 'fail', n, str(word),
                                          'the cue word %s is now occurrence %d of %d in this phase (%s): the picture lands on another place'
                                          % (label, now, len(occ_n), 'the word is also spoken earlier' if now > nth else 'an earlier one was removed')))
                    continue
                placed.append((p_old, mapped, label, word))
            elif len(occ_n) == len(occ_o):
                placed.append((p_old, occ_n[nth - 1], label, word))
            elif len(occ_n) < nth:
                fails.append(_finding('cue_gone', 'fail', n, str(word), 'occurrence %d of the cue word "%s" is gone: the phase now says it %d time%s'
                                      % (nth, word, len(occ_n), '' if len(occ_n) == 1 else 's')))
            else:
                fails.append(_finding('cue_occurrence', 'fail', n, str(word),
                                      'the cue word %s is said %d time%s now and %d before: check which one the picture lands on'
                                      % (label, len(occ_n), '' if len(occ_n) == 1 else 's', len(occ_o))))
        placed.sort(key=lambda x: x[0])
        keep = set(_lis([p[1] for p in placed]))
        for i, (_, _, label, word) in enumerate(placed):
            if i not in keep:
                fails.append(_finding('cue_order', 'fail', n, str(word), 'the cue word %s changed place relative to the other cue words of this phase' % label))
        # length
        wo, wn = count_words(o['text']), count_words(n['text'])
        allowed = 2 if wo < 20 else 0.10 * wo
        if abs(wn - wo) > allowed + 1e-9:
            d = estimate_seconds(n['text']) - estimate_seconds(o['text'])
            fails.append(_finding('length', 'fail', n, n['text'],
                                  '%d words, %d before (%+.0f%%): about %+.1f s by a pause-aware estimate; an estimate only, the synthesized clip against its slot is the real test'
                                  % (wn, wo, 100.0 * (wn - wo) / max(1, wo), d), seconds=round(d, 2)))
        # sentences
        so, sn = len(split_sentences(o['text'])), len(split_sentences(n['text']))
        if cfg.get('keep_sentences') and so != sn:
            fails.append(_finding('sentences', 'fail', n, n['text'], '%d sentence%s, %d before: this film builds one subtitle line per sentence' % (sn, '' if sn == 1 else 's', so)))
        # figures
        fo, fn = [g[2] for g in figure_groups(o['text'], False)], [g[2] for g in figure_groups(n['text'], False)]
        gone, added = list(fo), []
        for g in fn:
            if g in gone:
                gone.remove(g)
            else:
                added.append(g)
        if gone or added:
            fails.append(_finding('figure', 'fail', n, n['text'], '; '.join(
                ([('no longer said: %s' % ', '.join(gone))] if gone else []) + ([('new: %s' % ', '.join(added))] if added else []))
                + ': a figure and the way it is spoken do not change once the picture is cut'))
        # glossary terms
        for f, rx, inside in terms:
            co, cn = said(o['text'], rx, inside), said(n['text'], rx, inside)
            if co != cn:
                fails.append(_finding('glossary_term', 'fail', n, n['text'], '"%s" is said %d time%s, %d before' % (f, cn, '' if cn == 1 else 's', co)))
    kept, waived = waive_findings(fails, cfg.get('waive'))
    rules = {}
    for f in kept:
        rules[f['rule']] = rules.get(f['rule'], 0) + 1
    return {'fails': kept, 'warns': warns + waived, 'changed': changed,
            'counts': {'phases': len(N), 'changed': len(changed), 'cues_checked': n_cues, 'fails': len(kept), 'warns': len(warns) + len(waived),
                       'rules': rules}}


def check_cues(rows, cues):
    """Does every cue still have a spoken word to land on? -> findings for a cue whose word, at its occurrence, is not
    in the text of its phase. A check on the words as written, before any speech exists; after synthesis
    check_cues.js reads the real word marks."""
    out = []
    rows = [_row(r) for r in rows or [] if isinstance(r, dict)]
    many = len({r['scene'] for r in rows}) > 1
    for r in rows:
        for word, nth in _cue_list(cues, r['scene'], r['phase']):
            seq = _cue_tokens(word)
            if max(len(_starts(_cue_tokens(r['text']), seq)), len(_starts(_cue_tokens(r['text'], True), seq))) < nth:
                out.append(_finding('cue', 'fail', dict(r, where=('%s/' % r['scene'] if many else '') + r['phase']), str(word),
                                    'the picture is keyed to %s"%s" and the phase does not say it' % (('occurrence %d of ' % nth) if nth > 1 else '', word)))
    return out


def _blank_comments(src):
    """A script with its comments blanked out and every other character where it was."""
    out, i, n = list(src), 0, len(src)
    while i < n:
        c = src[i]
        if c in '"\'`':
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == '\\':
                    j += 1
                elif src[j] == '\n' and c != '`':
                    break
                j += 1
            i = j + 1
        elif src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            out[i:j] = ' ' * (j - i)
            i = j
        elif src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out[i:j] = [ch if ch == '\n' else ' ' for ch in src[i:j]]
            i = j
        else:
            i += 1
    return ''.join(out)


_Q = r"""\\?(?P<q%d>['"])"""
_WT_RE = re.compile(r'(?<![\w$])(?:[\w$]+\.)?wt\(\s*' + (_Q % 1) + r'(?P<ph>[^\'"\\\n]+?)\\?(?P=q1)\s*,\s*' + (_Q % 2)
                    + r'(?P<w>[^\n]*?)\\?(?P=q2)\s*(?:,\s*(?P<rest>[^)\n]*?))?\s*\)')
_WT_BARE_RE = re.compile(r'(?<![\w$])wt\(\s*(?P<ph>[A-Za-z_][A-Za-z0-9_]*)\s*,\s*' + (_Q % 2) + r'(?P<w>[^\n]*?)\\?(?P=q2)\s*(?:,\s*(?P<rest>\d+))?\s*\)')
_CUE_RE = re.compile(r'(?<![\w$])\\?["\']?(?:cue|until)\\?["\']?\s*:\s*\[\s*' + (_Q % 1) + r'(?P<ph>[^\'"\\\n]+?)\\?(?P=q1)\s*,\s*' + (_Q % 2)
                     + r'(?P<w>[^\n]*?)\\?(?P=q2)\s*(?:,\s*(?P<rest>[^\]\n]*?))?\s*\]')
_WT_ANY_RE = re.compile(r'(?<![\w$])(?:[\w$]+\.)?wt\(\s*(?=[\'"\\A-Za-z_$])')


def gather_cues(scenes_dir, extra_files=(), unread=None):
    """The word cues of a film's scene sources: {phase: [[word, nth], ...]}, in the order they are met.

    Every call shape of the film kit with a literal phase and word is read: wt('phase', 'word'),
    wt("phase", "word", 2), TX.wt(...), cue: ['phase', 'word'], until: ['phase', 'word', 2], and the same calls
    inside the strings of a JSON file (seams.json, reveals.json). The folders lib/ and node_modules/ and the
    generated timing files are not read. A call whose phase, word or occurrence is not a literal cannot be read;
    pass a list as `unread` to receive (file, line, text) for each."""
    files = []
    if scenes_dir and os.path.isdir(scenes_dir):
        for root, dirs, names in os.walk(scenes_dir):
            dirs[:] = sorted(d for d in dirs if d not in ('lib', 'node_modules', 'vendor'))
            for nm in sorted(names):
                low = nm.lower()
                if low.endswith(('.html', '.htm', '.js', '.mjs', '.json')) and not (
                        low.startswith('timing_') or low.endswith('_data.js') or low.endswith('.min.js')):
                    files.append(os.path.join(root, nm))
    files += [f for f in extra_files or () if f and os.path.isfile(f)]
    cues, seen = {}, set()

    def add(ph, word, nth):
        if (ph, word, nth) not in seen:
            seen.add((ph, word, nth))
            cues.setdefault(ph, []).append([word, nth])
    for path in files:
        try:
            with open(path, encoding='utf-8', errors='replace') as fh:
                src = fh.read()
        except OSError:
            continue
        low = path.lower()
        is_json = low.endswith('.json')
        if low.endswith(('.html', '.htm')):
            keep = [' ' if ch != '\n' else '\n' for ch in src]
            for m in re.finditer(r'(?is)<script\b[^>]*>(.*?)</script\s*>', src):
                keep[m.start(1):m.end(1)] = list(_blank_comments(m.group(1)))
            src = ''.join(keep)
        elif not is_json:
            src = _blank_comments(src)
        taken = []
        for rx in (_WT_RE, _CUE_RE) + ((_WT_BARE_RE,) if is_json else ()):
            for m in rx.finditer(src):
                rest = (m.group('rest') or '').strip()
                if rest and not rest.isdigit():
                    continue                                     # the occurrence is computed: this call cannot be read
                taken.append(m.span())
                add(m.group('ph'), m.group('w').replace('\\', ''), int(rest) if rest else 1)
        if unread is not None:
            for m in _WT_ANY_RE.finditer(src):
                if any(a <= m.start() < b for a, b in taken) or src[max(0, m.start() - 9):m.start()].strip().endswith('function'):
                    continue
                unread.append((path, src.count('\n', 0, m.start()) + 1, _clip(src[m.start():m.start() + 70].split('\n')[0], 70)))
    return cues


# ================================================================================================ the command line
USAGE = '''usage: python narration_lint.py [vo_script.py] [--scene NAME] [--register R] [--lang CODE] [--project DIR] [--json]
       python narration_lint.py --against OLD_vo_script.py [vo_script.py] [--scenes-dir scenes] [--project DIR] [--json]
       python narration_lint.py approve [vo_script.py] --by "<name>" [--delegated] [--note TEXT] [--project DIR]
       python narration_lint.py --selftest'''


def _line(f):
    return '  %-4s  %-18s %-16s %s\n        "%s"' % (f['level'].upper() if f['level'] == 'fail' else 'warn', f['rule'], f['where'], f['why'], _clip(f['text'], 160))


def report(res, signoff=None):
    """The lint result as plain lines."""
    out = ['narration lint: register %s; narrator %s (%s)%s' % (
        res['register'], ', '.join(res['narrator']) or 'none', res['narrator_how'],
        ('; verbatim ' + ', '.join(res['verbatim'])) if res['verbatim'] else '')]
    out += [_line(f) for f in res['fails']] + [_line(f) for f in res['warns']]
    out.append('  devices (%s): %s' % (res['register'], ', '.join(
        '%s %d/%d%s' % (d, res['budget'][d]['count'], res['budget'][d]['limit'], ' OVER' if res['budget'][d]['over'] else '') for d in DEVICES)))
    out += ['  note  %s' % n for n in res['notes']]
    if signoff:
        out.append('  sign-off: %s (%s)' % signoff)
    c = res['counts']
    out.append('%d fail%s, %d warning%s in %d phases, %d sentences, %d words%s' % (
        c['fails'], '' if c['fails'] == 1 else 's', c['warns'], '' if c['warns'] == 1 else 's', c['phases'], c['sentences'], c['words'],
        ('; %d waived' % c['waived']) if c['waived'] else ''))
    if not c['fails']:
        out.append('A clean lint counts devices and catches what cannot be spoken. It cannot hear: a person reads the script aloud before sign-off.')
    return '\n'.join(out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--selftest' in argv:
        return selftest()
    if '-h' in argv or '--help' in argv:
        print(__doc__)
        return 0
    opts, pos, i = {'scene': []}, [], 0
    takes = {'--scene': 'scene', '--register': 'register', '--project': 'project', '--against': 'against', '--scenes-dir': 'scenes_dir',
             '--by': 'by', '--note': 'note', '--lang': 'lang'}
    flags = {'--json': 'json', '--delegated': 'delegated'}
    while i < len(argv):
        a = argv[i]
        name, _, val = a.partition('=')
        if name in takes:
            if not val:
                i += 1
                if i >= len(argv):
                    print('%s needs a value\n%s' % (name, USAGE), file=sys.stderr)
                    return 2
                val = argv[i]
            if takes[name] == 'scene':
                opts['scene'].append(val)
            else:
                opts[takes[name]] = val
        elif a in flags:
            opts[flags[a]] = True
        elif a.startswith('--'):
            print('unknown option %s\n%s' % (a, USAGE), file=sys.stderr)
            return 2
        else:
            pos.append(a)
        i += 1
    sub = None
    if pos and pos[0] == 'approve':
        sub, pos = 'approve', pos[1:]
    if len(pos) > 1:
        print(USAGE, file=sys.stderr)
        return 2
    script = os.path.abspath(pos[0]) if pos else None
    project = os.path.abspath(opts.get('project') or (os.path.dirname(script) if script else '.'))
    script = script or os.path.join(project, 'vo_script.py')
    if opts.get('register') and opts['register'] not in REGISTERS:
        print('unknown register "%s": use boardroom, product or showreel' % opts['register'], file=sys.stderr)
        return 2
    cfg = load_config(project, opts.get('register'))
    if cfg['register'] not in REGISTERS:
        print('film.json register "%s" is not boardroom, product or showreel' % cfg['register'], file=sys.stderr)
        return 2
    try:
        rows = load_rows(script, opts['scene'] or None)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        return 2
    cfg['partial'] = bool(opts['scene'])
    own = os.path.normcase(script) == os.path.normcase(os.path.join(project, 'vo_script.py'))
    if not own:
        cfg['voice_ids'] = load_voices(script)                   # the per-voice lists of pronunciation.json follow the voices of the script in hand
    # the language: --lang, or the "lang" of the film.json variant whose script this is. A variant that names vo_script.py
    # itself keeps its scene in the film's own file: that does not make the film's script a second-language script
    lang = opts.get('lang') or (None if own else next((str(v['lang']) for v in cfg['variants'] if v.get('lang') and isinstance(v.get('script'), str)
                                                       and os.path.normcase(os.path.abspath(os.path.join(project, v['script']))) == os.path.normcase(script)), None))
    if lang:
        cfg['lang'] = lang
    for e in cfg['errors']:
        print('  config  %s' % e, file=sys.stderr)

    if sub == 'approve':
        if not str(opts.get('by') or '').strip():
            print('approve needs --by "<name>"\n%s' % USAGE, file=sys.stderr)
            return 2
        rows = load_rows(script)                                 # a sign-off covers the whole script, whatever --scene says
        res = lint(rows, dict(cfg, partial=False))
        if res['fails'] or cfg['errors']:
            print(report(res))
            print('NOT SIGNED: fix or waive the findings above first.')
            return 1
        try:
            doc = approve(project, opts['by'], 'delegated' if opts.get('delegated') else 'human', opts.get('note') or
                          ('a delegated run: nobody read the script aloud' if opts.get('delegated') else 'read aloud, in order'), rows,
                          script=script)
        except OSError as e:
            print('the sign-off could not be written: %s' % e, file=sys.stderr)
            return 2
        print('signed: %s by %s (%s), fingerprint %s' % (approval_file(script).replace(os.sep, '/'), doc['by'], doc['mode'], doc['fingerprint'][:12]))
        if res['warns']:
            print('%d warning%s stand; each is a line to listen to again.' % (len(res['warns']), '' if len(res['warns']) == 1 else 's'))
        return 0

    if opts.get('against'):
        try:
            old = load_rows(os.path.abspath(opts['against']), opts['scene'] or None)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        sd = opts.get('scenes_dir')
        sd = (sd if os.path.isabs(sd) else os.path.join(project, sd)) if sd else os.path.join(project, 'scenes')
        if opts.get('scenes_dir') and not os.path.isdir(sd):
            print('no scenes folder at %s' % sd, file=sys.stderr)
            return 2
        unread = []
        cues = gather_cues(sd, [os.path.join(project, f) for f in (cfg['seams'], 'reveals.json')], unread)
        res = compare(old, rows, cues, cfg)
        res['cues'] = sum(len(v) for v in cues.values())
        res['unread'] = ['%s:%d %s' % (os.path.relpath(p, project), ln, t) for p, ln, t in unread]
        if opts.get('json'):
            print(json.dumps(res, indent=1, ensure_ascii=False))
        else:
            print('narration revision against %s: %d of %d phases changed, %d cue words read from the scene sources, %d of them in changed phases'
                  % (os.path.basename(opts['against']), res['counts']['changed'], res['counts']['phases'], res['cues'], res['counts']['cues_checked']))
            for f in res['fails'] + res['warns']:
                print(_line(f))
            for u in res['unread'][:8]:
                print('  note  a word-time call that could not be read (its phase, word or occurrence is not a literal): %s' % u)
            c = res['counts']
            print('%d fail%s, %d warning%s. Lengths are estimates: the synthesized clip against its slot is the real test.'
                  % (c['fails'], '' if c['fails'] == 1 else 's', c['warns'], '' if c['warns'] == 1 else 's'))
        return 1 if res['fails'] else 0

    res = lint(rows, cfg)
    if cfg.get('mode') == 'locked' and lang:
        # a second-language script: its cues are placed by its language clock, not by its words, and the picture is
        # keyed to the source script. The generator leaves the cue check out for such a script too.
        res['notes'] = [n for n in res['notes'] if not n.startswith('locked mode:')] + [
            'locked mode: this is a second-language script (%s), so the cue words of the picture were not checked against it: '
            'its cues are placed by its language clock (python tools/lang_clock.py --lang %s --check)' % (lang, lang)]
    elif cfg.get('mode') == 'locked' and os.path.isdir(os.path.join(project, 'scenes')):
        # a finding a waiver covers becomes a warning with its reason, and is counted
        waive_findings(check_cues(rows, gather_cues(os.path.join(project, 'scenes'), [os.path.join(project, f) for f in (cfg['seams'], 'reveals.json')])),
                       cfg['waive'], res)
    state = check_approval(project, rows, script=script)
    res['signoff'] = {'state': state[0], 'detail': state[1], 'require': cfg['require_signoff']}
    res['config_errors'] = cfg['errors']
    if opts.get('json'):
        print(json.dumps(res, indent=1, ensure_ascii=False))
    else:
        print(report(res, state))
    return 1 if (res['fails'] or cfg['errors']) else 0


# ================================================================================================ selftest
def _st_rows(*lines, **kw):
    """Rows for a test: each line is (voice, text) or (voice, text, phase). Phases are p1, p2, ... unless named."""
    out = []
    for i, ln in enumerate(lines):
        out.append({'scene': kw.get('scene', 'film'), 'phase': ln[2] if len(ln) > 2 else 'p%d' % (i + 1), 'voice': ln[0], 'text': _squash(ln[1]),
                    'caption': None, 'draft': False, 'silent': None, 'kind': 'scene'})
    return out


_ST_HONEST = '''# a fictional film: Acme Water, a pump found before it failed
import sys
print("this script prints when it is loaded")          # must not reach the lint's own output
VOICES = {"N": ("voice-a", "+0%"), "P": ("voice-b", "+0%"), "G": {"provider": "edge", "voice": "voice-c"}}
SCENES = {"film": {"gap": 0.4, "phases": [
    {"name": "today", "voice": "N", "text": "At Acme Water, a pump that is about to fail is usually found when the pressure drops."},
    {"name": "cost", "voice": "N", "text": "Last year each of those failures left a district on low pressure for about four hours."},
    {"name": "map", "voice": "N", "text": "This is the station map in Acme Console, with three hundred pumps and their vibration sensors."},
    {"name": "pump", "voice": "N", "text": "Take pump forty-one. Its vibration has risen for six days, so the console marks it amber.",
     "caption": "Take pump 41. Its vibration has risen for 6 days, so the console marks it amber."},
    {"name": "intro", "voice": "N", "text": "The maintenance planner types her question into Acme Assistant, the console's chat."},
    {"name": "ask", "voice": "P", "text": "Which pumps are likely to fail this month?"},
    {"name": "answer", "voice": "G", "text": "Nine pumps are at high risk this month, and pump forty-one is first on the list."},
    {"name": "decide", "voice": "N", "text": "Acme Assistant does not decide. The planner books a crew for Thursday.", "silent": "the crew drives out"},
    {"name": "after", "voice": "N", "text": "Back on the station map, pump forty-one has a new bearing, and its vibration is back in the green band."},
    {"name": "close", "voice": "N", "text": "This time the pump was repaired as planned work, and the district kept its pressure."},
]}}
PLACED = {"walk": {"length": 20.0, "beats": [
    {"name": "b1", "voice": "N", "at": 0.5, "budget": 8.0, "text": "The work order opens on the crew's tablet.", "draft": True},
]}}
'''


def _selftest():
    import shutil
    import tempfile
    import time
    t0 = time.time()
    state = {'ok': True, 'n': 0}

    def t(cond, label, detail=''):
        state['n'] += 1
        state['ok'] = state['ok'] and bool(cond)
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:260]) if detail and not cond else ''))

    def dev(res, d):
        return res['budget'][d]['count']

    def nrule(res, rule, level=None):
        return sum(1 for f in res['fails'] + res['warns'] if f['rule'] == rule and (level is None or f['level'] == level))

    def failed(res, rule):
        return any(f['rule'] == rule for f in res['fails'])
    R = _st_rows
    V = {'verbatim_voices': ['P', 'G']}                          # N narrates; P is a person, G the product's answer

    # ---- reading the text
    s = 'One. Two? Three! Four: five. Use the A P I. Then ask.'
    t([s[a:b] for a, b in split_sentences(s)] == ['One.', 'Two?', 'Three!', 'Four: five.', 'Use the A P I.', 'Then ask.'],
      'a sentence ends at . ! or ?; a colon does not end one', [s[a:b] for a, b in split_sentences(s)])
    s = 'The planner said no. Dr. Acme of the works team agreed, e.g. on pump four. It was 3.5 metres deep... and dry.'
    t([s[a:b] for a, b in split_sentences(s)] == ['The planner said no.', 'Dr. Acme of the works team agreed, e.g. on pump four.', 'It was 3.5 metres deep... and dry.'],
      'a title, "e.g.", a decimal point and an ellipsis inside a sentence do not end it', [s[a:b] for a, b in split_sentences(s)])
    t(count_words("The low-coolant crew doesn't wait for thirty-one spares, A I or not.") == 12, 'words: a hyphenated word and a contraction are one word each')
    runs = _runs(R(('N', 'The agent lists six names:'), ('N', 'pumps, valves and meters.'), ('G', 'Done.'), ('N', 'The crew rolls')))
    t(len(runs) == 3 and len(runs[0]) == 1 and runs[0][0]['n'] == 9 and runs[0][0]['phase'] == 'p1' and runs[2][0]['text'] == 'The crew rolls',
      'phases of one voice are one text: a phase that ends on a colon runs on, and a change of voice ends the run', [[s['text'] for s in r] for r in runs])
    verbs = {'The second orders the part.': 1, 'Built where the crews already work.': 0, 'Nine stations, one console.': 0,
             'Two crews booked, four hours at most.': 0, 'A list you can work from.': 0, 'The pump still failed.': 1,
             'Six leak patterns emerge.': 1, 'Three wait, and no slot is free.': 1, 'One extra night crew.': 0,
             'Usually seen when it leaks.': 0, 'Enough to find the valve.': 0, 'Open nine work orders.': 1,
             'Now check flow and pressure.': 1, 'Pumps marked for repair stay off the rota.': 1,
             'What does the log show?': 1, 'The A I was wrong.': 1, 'Acme Works checks the order against the stock.': 1,
             'Today that repair takes about three hours.': 1, "The records live in the depot's own database.": 1,
             'First sorting goes from hours to minutes.': 1, 'Dusk at the reservoir.': 0, 'Signed by the night lead, two minutes after the alarm.': 0,
             'The valve caps the flow to the district.': 1, 'Pump nine leaks.': 1, 'Weekly valve checks, in half the time.': 0,
             'You keep the plans they draw.': 1, 'What happens next is slower.': 1, 'Same crew, same shift.': 0,
             # a past tense before a preposition, a verb this file does not list, a time before the subject, an amount
             'The truck left at six.': 1, 'The order shipped on Friday.': 1, 'The team switched to the new list.': 1,
             'The cost dropped by a third.': 1, 'The board discussed the plan.': 1, 'Last year it took a week.': 1,
             'Every Monday it takes a day to answer.': 1, 'More than half arrive late.': 1, 'All four trucks left before six.': 1,
             'Fewer than ten orders were late that week.': 1, 'Just before six the first truck leaves.': 1,
             'Twelve of them need a visit this week.': 1, 'The crew used to walk the hall each night.': 1,
             'Every figure traces back to a ledger line.': 1, 'Faster answers for the whole team.': 0,
             'No more night calls at the depot.': 0, 'All of it in one place.': 0, 'A route planned in minutes.': 0,
             'Two crews booked for Thursday.': 0, 'Several damaged pumps.': 0, 'Lessons learned in March.': 0,
             'Signed by the night lead.': 0, 'With its cause stated in plain words.': 0}
    wrong = [s for s, want in verbs.items() if int(has_verb(s)) != want]
    t(not wrong, 'the verb test tells %d sentences with a subject and a verb from verbless lines' % len(verbs), wrong)

    # ---- an honest film passes, in every register, with no waiver
    tmp = tempfile.mkdtemp(prefix='narration_lint_')
    try:
        def put(rel, text):
            path = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w', encoding='utf-8', newline='\n') as fh:
                fh.write(text if isinstance(text, str) else json.dumps(text, indent=1))
            return path
        script = put('vo_script.py', _ST_HONEST)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rows = load_rows(script)
        t(len(rows) == 11 and rows[0]['scene'] == 'film' and rows[-1] == {'scene': 'walk', 'phase': 'b1', 'voice': 'N', 'text': "The work order opens on the crew's tablet.",
                                                                        'caption': None, 'draft': True, 'silent': None, 'kind': 'placed'}
          and rows[3]['caption'].startswith('Take pump 41') and rows[7]['silent'] == 'the crew drives out',
          'load_rows reads SCENES phases, then PLACED beats, with caption, draft and silent', rows[-1])
        t(buf.getvalue() == '' and not os.path.exists(os.path.join(tmp, '__pycache__')) and '_vo_script_for_narration_lint' not in sys.modules,
          'the script is loaded by path: its prints are swallowed, no .pyc is written, no module is left behind')
        t([r['phase'] for r in load_rows(script, ['walk'])] == ['b1'] and load_rows(script, 'film')[0]['phase'] == 'today', 'load_rows can be limited to named scenes')
        try:
            load_rows(script, ['nope'])
            t(False, 'an unknown scene raises')
        except ValueError as e:
            t('nope' in str(e) and 'film' in str(e), 'an unknown scene raises, and the message lists the scenes there are', e)
        bad = put('broken/vo_script.py', 'raise RuntimeError("broken")\n')
        try:
            load_rows(bad)
            t(False, 'a script that raises is reported')
        except ValueError as e:
            t('could not be loaded' in str(e), 'a script that raises is reported as a ValueError', e)
        t(load_voices(script) == {'N': 'voice-a', 'P': 'voice-b', 'G': 'voice-c'}, 'the voice ids are read from VOICES, tuple or dictionary')
        other = put('second/vo_script.py', "SCENES = {'film': {'phases': [{'name': 'two', 'voice': 'N', 'text': 'The crew rolls.'}]}}\n")
        before, held = sys.modules.get('vo_script'), type(sys)('vo_script')
        held.__file__, held.SCENES = script, {'film': {'phases': [{'name': 'held', 'voice': 'N', 'text': 'The crew rolls.'}]}}
        sys.modules['vo_script'] = held
        try:
            t([r['phase'] for r in load_rows(script)] == ['held'] and [r['phase'] for r in load_rows(other)] == ['two'],
              'a vo_script the calling process has imported from the same path is used as it is; one from another path is not')
        finally:
            if before is None:
                del sys.modules['vo_script']
            else:
                sys.modules['vo_script'] = before
        film = [r for r in rows if r['scene'] == 'film']
        for reg in REGISTERS:
            res = lint(film, dict(V, register=reg))
            t(not res['fails'] and not res['warns'] and res['narrator'] == ['N'] and dev(res, 'contrast_pair') == 1,
              'the honest film passes as a %s film: its one statement of who decides is inside every budget, and there is no warning' % reg,
              [(f['rule'], f['where'], f['why'][:60]) for f in res['fails'] + res['warns']])
        res = lint(film, dict(V, register='showreel', genre='pitch'))
        t(not res['fails'] and sorted(f['rule'] for f in res['warns']) == ['no_ask', 'third_person_pitch'],
          'the same film read as a pitch (film.json "genre": "pitch") is asked for the team\'s own voice and for an invitation',
          [(f['rule'], f['why'][:60]) for f in res['fails'] + res['warns']])
        res = lint(film, {})
        t(not res['fails'] and res['narrator'] == ['N'] and sorted(res['verbatim']) == ['G', 'P'] and res['register'] == 'product',
          'with no configuration at all: product register, and the voice with the most words narrates', (res['narrator'], res['fails']))
        res = lint(rows, {})
        t(nrule(res, 'draft', 'warn') == 1 and not res['fails'], 'a draft phase is a warning while the film is a draft')
        res = lint(rows, {'status': 'approved'})
        t(nrule(res, 'draft', 'fail') == 1, 'a draft phase left in an approved film fails')
        # the status is read as the scene data carries it: in any capitals, trimmed of what JavaScript's trim() removes.
        # chr(0xFEFF) is a byte order mark, which that trim removes and Python's own strip() leaves; chr(0x85) and chr(0x1F)
        # are characters that Python's strip() removes and that trim leaves, so the scene does not read them as approved
        def levels(status):
            found = lint(rows, {'status': status})
            return [f['level'] for f in found['fails'] + found['warns'] if f['rule'] == 'draft']
        approved = ['Approved', '  APPROVED ', chr(9) + 'approved' + chr(10), chr(0xFEFF) + 'approved', 'approved' + chr(0x3000)]
        t(all(levels(s) == ['fail'] for s in approved), 'the status is approved in any capitals, with spaces, a line end or a byte order mark around it',
          [(s, levels(s)) for s in approved])
        drafts = ['approved' + chr(0x85), chr(0x1F) + 'approved', 'draft', 'Draft ', 'final', '', None]
        t(all(levels(s) == ['warn'] for s in drafts), 'a status that the scene does not read as approved leaves the film a draft', [(s, levels(s)) for s in drafts])

        # ---- advert cadence
        res = lint(R(('N', 'The valve failed. Same seal. Fourth callout. The crew drove out to the station again that night.')), {})
        t(dev(res, 'fragment_run') == 1 and not failed(res, 'fragment_run'), 'three beats in a row are one fragment run, inside the product budget of two')
        t(dev(lint(R(('N', 'The valve failed. The crew drove out to the station again that night.')), {}), 'fragment_run') == 0, 'one beat alone is not a run')
        t(dev(lint(R(('N', 'The valve failed.'), ('N', 'Same seal.')), {}), 'fragment_run') == 1, 'a run continues across phases of one voice')
        t(dev(lint(R(('N', 'The valve failed in the night, and the crew drove out.'), ('N', 'Same seal.'), ('P', 'Fourth callout.'), ('N', 'No luck.')), V), 'fragment_run') == 0,
          'a line by a person in the film breaks the run and is not counted itself')
        res = lint(R(('N', 'The station ran all night without a single alarm. No leak. No heat. No noise. No smell.')), {'register': 'showreel', 'budgets': {'slogan': 9}})
        t(failed(res, 'fragment_run') and 'always fails' in [f for f in res['fails'] if f['rule'] == 'fragment_run'][0]['why'],
          'a run of more than three beats fails in every register', [f['why'] for f in res['fails']])
        res = lint(R(('N', 'The first agent logs the fault. The second orders the part. The third books the crew.')), {})
        t(dev(res, 'fragment_run') == 0 and dev(res, 'triad') == 0 and not res['warns'], 'short sentences with a subject and a verb are not beats: parallel actions, told one each',
          [(f['rule'], f['why'][:50]) for f in res['warns']])
        t(dev(lint(R(('N', 'Six in the morning, forty minutes before the first train. The depot gate opens for the early crew.')), {}), 'fragment_run') == 0,
          'a time stamp before a sentence is a beat, not a run')
        three = R(('N', 'The valve failed in the night and nobody saw it. Same seal. Fourth callout.'), ('N', 'The crew drove out to the station again. Third trip. Cold night.'),
                  ('N', 'The planner looked at the log for the week. Nine alarms. Nine resets.'))
        res = lint(three, {'budgets': {'slogan': 9}})
        t(dev(res, 'fragment_run') == 3 and sum(1 for f in res['fails'] if f['rule'] == 'fragment_run') == 3 and 'choose which to keep' in res['fails'][0]['why'],
          'over the budget every instance is listed as a fail, so the author chooses which to keep', [f['why'] for f in res['fails']])
        t(failed(lint(three, {'register': 'showreel', 'budgets': {'slogan': 9}}), 'fragment_run')
          and not failed(lint(three[:2], {'register': 'showreel', 'budgets': {'slogan': 9}}), 'fragment_run')
          and failed(lint(three[:2], {'register': 'boardroom', 'budgets': {'slogan': 9}}), 'fragment_run'),
          'three runs are over the showreel budget too; two are inside it, and over the boardroom budget of one')

        for text, why in (('The station kept its pressure all week. No guesswork.', 'opens with no'),
                          ('The alarm reached the crew in a minute. From alarm to repair, on one screen.', 'From X, to Y'),
                          ('The planner has what she needs now. Answers, not dashboards.', 'ends ", not ..."'),
                          ('The planner has what she needs now. Nine stations, one console.', 'a count, then "one ..."'),
                          ('The planner has what she needs now. Just one click.', 'opens with just'),
                          ('The planner has what she needs now. Faster answers for the whole team.', 'opens with faster'),
                          ('The planner has what she needs now. No more night calls.', 'opens with no, before a plural noun')):
            res = lint(R(('N', text)), {})
            t(dev(res, 'slogan') == 1 and failed(res, 'slogan'), 'slogan: %s' % why, [(f['rule'], f['text']) for f in res['fails']])
        for text, why in (('No order goes out until the planner approves.', 'a rule the product enforces, said as a sentence'),
                          ('The crew left the depot. On the road at six, one minute ten after the call.', '"one minute ten" is a time, not "many, one"'),
                          ('One of the nine pumps is running hot.', 'a sentence that opens with "one"'),
                          ('The planner booked the crew. Nine pumps, one of them critical.', '"one of them" is a count'),
                          ('The planner booked the crew. Then fourteen more.', 'a beat that opens with another word'),
                          ('Every Monday it takes a day to answer.', 'a sentence that opens with "every" and a day'),
                          ('More than half of the trucks arrive late.', 'a sentence that opens with "more than half"'),
                          ('All four trucks left before six.', 'a sentence in the past tense that opens with "all"'),
                          ('The depot is quiet. One in the morning, two hours before the first train.', 'a time of day that opens with "one"'),
                          ('The depot is quiet. Only forty minutes before the first train.', 'a time before an event that opens with "only"'),
                          ('The depot is quiet. Just before six, at the east gate.', '"just before six" is a time')):
            t(dev(lint(R(('N', text)), {}), 'slogan') == 0, 'not a slogan: %s' % why)
        t(dev(lint(R(('N', 'The crew is on its way to the station.'), ('P', 'No leak. No heat.')), V), 'slogan') == 0, 'a person in the film may speak in short lines')
        res = lint(R(('N', 'The station kept its pressure all week. No guesswork.')), {'register': 'showreel'})
        t(dev(res, 'slogan') == 1 and not failed(res, 'slogan'), 'a showreel may keep one slogan as its signature')
        res = lint(R(('N', 'The station kept its pressure all week. No guesswork. No surprises.')), {'register': 'showreel'})
        t(dev(res, 'slogan') == 2 and failed(res, 'slogan'), 'two slogans are over the showreel budget')

        res = lint(R(('N', 'The result the district wants is not speed. It is a dry street.')), {})
        t(dev(res, 'contrast_pair') == 1 and dev(res, 'echo_line') == 0 and not res['fails'], '"not X. It is Y." is one contrast, and its second half is not also an echo', res['budget'])
        t(dev(lint(R(('N', 'This is not just a dashboard for the depot.')), {}), 'contrast_pair') == 1, 'contrast: "not just"')
        t(dev(lint(R(('N', 'The crew gets the part in a day, not a week.')), {}), 'contrast_pair') == 1, 'contrast: a full sentence that ends ", not a week"')
        res = lint(R(('N', 'The team reads the manual rather than guessing. They call the depot instead of the driver.')), {'register': 'showreel'})
        t(dev(res, 'contrast_pair') == 2 and failed(res, 'contrast_pair') and 'neighbouring' in res['fails'][0]['why'], 'two contrasts in one phase fail in every register')
        res = lint(R(('N', 'The crew gets the part in a day, not a week.'), ('N', 'The team reads the manual rather than guessing.')), {'register': 'showreel'})
        t(failed(res, 'contrast_pair'), 'two contrasts in neighbouring phases fail in every register')
        res = lint(R(('N', 'The crew gets the part in a day, not a week.'), ('N', 'The map shows nine stations and their pumps.'), ('N', 'The team reads the manual rather than guessing.')), {})
        t(dev(res, 'contrast_pair') == 2 and not failed(res, 'contrast_pair'), 'two contrasts two phases apart are inside the product budget')
        res = lint(R(('N', 'Acme Assistant does not decide. The planner books the crew.')), {'register': 'boardroom'})
        t(dev(res, 'contrast_pair') == 1 and not res['fails'] and 'who decides' in res['budget']['contrast_pair']['instances'][0]['why'],
          'a statement of who decides is earned, and it is the one contrast a boardroom film may hold', res['budget']['contrast_pair'])
        t(dev(lint(R(('N', 'The model never approves an order. The planner signs each one.')), {}), 'contrast_pair') == 1
          and dev(lint(R(('N', "The agent doesn't make the call."), ('P', 'Send the crew.')), V), 'contrast_pair') == 1,
          'who decides: "never approves", and "doesn\'t make the call" with no narrator sentence after it')
        t(dev(lint(R(('N', 'The pump still failed that week. But now the log says why.')), {}), 'contrast_pair') == 1
          and dev(lint(R(('N', 'The pump still failed that week, but now the log says why.')), {}), 'contrast_pair') == 1,
          'a concession, "still ... But now ...", counts as a contrast, in two sentences or in one')
        res = lint(R(('N', 'Acme Assistant does not decide. The planner books the crew.'), ('N', 'The pump still failed that week. But now the log says why.')), {})
        t(failed(res, 'contrast_pair') and 'neighbouring' in res['fails'][0]['why'], 'who decides and a concession in neighbouring phases fail like any two contrasts')
        for text, why in (('A vibration alarm is not a failure.', 'a plain negative statement of fact'),
                          ('In the recorded run it took fifty seconds, not twenty minutes.', 'a before and after with figures is a baseline'),
                          ('The crew did not get the long answer they wanted that day.', 'a negative in the middle of a sentence'),
                          ('The log does not say who approved the order that night.', 'a negative about a record, not about who decides'),
                          ('The pump is still running. The crew goes out on Thursday.', '"still" with no "But" after it')):
            t(dev(lint(R(('N', text)), {}), 'contrast_pair') == 0, 'not a contrast: %s' % why)
        t(dev(lint(R(('N', 'The pump is not broken.'), ('G', 'It is fine for today.')), V), 'contrast_pair') == 0, 'an answer from another voice does not make a contrast')

        t(dev(lint(R(('N', 'Meters read. Crews plan. Taps run. The district takes it from there.')), {}), 'triad') == 1, 'triad: three beats of three words or fewer')
        t(dev(lint(R(('N', 'The new console has three virtues. Faster, safer, simpler.')), {}), 'triad') == 1, 'triad: a verbless "A, B, C."')
        t(dev(lint(R(('N', 'The new console has three virtues. Fast, safe and simple.')), {}), 'triad') == 1, 'triad: a verbless "A, B and C."')
        t(dev(lint(R(('N', 'It links pumps, valves and meters.')), {}), 'triad') == 0, 'a list of three inside a sentence with a verb is not a triad')
        t(dev(lint(R(('N', 'The map has four layers. Pumps, valves, meters and gauges.')), {}), 'triad') == 0, 'a list of four is not a triad')
        t(dev(lint(R(('N', 'Tuesday, six ten, depot four. The first crew is already at the gate.')), {'register': 'boardroom'}), 'triad') == 0,
          'a day, a time and a place hold a figure: a time stamp, not a triad')
        t(failed(lint(R(('N', 'Meters read. Crews plan. Taps run. The district takes it from there.')), {'register': 'boardroom'}), 'triad'), 'a boardroom film holds no triad')

        t(dev(lint(R(('N', 'So what changed? The crew saw the fault early.')), {}), 'self_question') == 1, 'a narrator question answered by the narrator')
        t(dev(lint(R(('N', 'So what changed for the crew that night?'), ('N', 'They saw the fault early.')), {}), 'self_question') == 1, 'the answer may sit in the next phase')
        t(dev(lint(R(('P', 'Which pumps are at risk?'), ('G', 'Nine pumps are at risk.')), {'verbatim_voices': ['P', 'G']}), 'self_question') == 0, 'a question a person asks and the product answers')
        t(dev(lint(R(('N', 'Which pump is failing? Why? Can the crew reach it by noon? The console has the three answers.')), {}), 'self_question') == 0,
          'two or more questions in a row are a list of real questions')
        t(dev(lint(R(('N', 'The planner types one question. Which pumps will fail this month? Nine are at risk.')), {}), 'self_question') == 0,
          'a question the line says somebody types is a real question, also when one voice reads it')
        t(dev(lint(R(('N', "The planner's first question of the day: which pumps will fail this month? Nine are at risk.")), {}), 'self_question') == 0, 'a question introduced as a question, before a colon')
        t(dev(lint(R(('N', 'The planner types her question into the console.'), ('N', 'Which pumps will fail this month?'), ('N', 'Nine are at risk.')), {}), 'self_question') == 0,
          'a typed question in a phase of its own, announced by the phase before it')
        t(all(failed(lint(R(('N', 'So what changed? The crew saw the fault early.')), {'register': reg}), 'self_question') for reg in REGISTERS),
          'a narrator question answered by the narrator fails in every register')

        res = lint(R(('N', 'The street stayed dry, and the repair was planned work. Planned. Calm. Acme Console.')), {})
        t(dev(res, 'stacked_close') == 3 and failed(res, 'stacked_close') and dev(res, 'slogan') == 0,
          'three stops after the outcome sentence, the sign-off among them, are a stacked close', res['budget']['stacked_close'])
        res = lint(R(('N', 'The street stayed dry, and the repair was planned work.'), ('N', 'Acme Console.')), {})
        t(dev(res, 'stacked_close') == 1 and not res['fails'] and nrule(res, 'signoff_name', 'warn') == 1 and dev(res, 'fragment_run') == 0,
          'a bare product name that ends the film is one line after the outcome: inside the budget, with a warning that the end card can carry it',
          [(f['rule'], f['why'][:40]) for f in res['fails'] + res['warns']])
        res = lint(R(('N', 'The street stayed dry, and the repair was planned work.')), {})
        t(dev(res, 'stacked_close') == 0 and nrule(res, 'signoff_name') == 0, 'a close that ends on the outcome sentence has nothing stacked')
        res = lint(R(('N', 'The street stayed dry.'), ('P', 'Thank you.'), ('N', 'On Acme Data Cloud.')), dict(V, glossary={'terms': [{'name': 'Acme Data Cloud'}]}))
        t(dev(res, 'stacked_close') == 1 and nrule(res, 'signoff_name') == 1, 'the sign-off is found after a line by another voice, and with a leading "On"')
        t(nrule(lint(R(('N', 'The street stayed dry, and the repair was planned work.'), ('N', 'Approved.')), {}), 'signoff_name') == 0, 'one capitalised word is not a product name')

        for text, why in (('The crew fixed the pump before the first train left the depot. And that matters.', '"And that matters."'),
                          ('The crew fixed the pump before the first train left the depot. It is that simple.', '"It is that simple."'),
                          ("The crew fixed the pump before the first train left the depot. That's the point.", '"That\'s the point."')):
            res = lint(R(('N', text)), {})
            t(dev(res, 'echo_line') == 1 and failed(res, 'echo_line'), 'echo line: %s' % why)
        for text, why in (('The crew fixed the pump before the first train left the depot. It took two hours.', 'another verb, and a figure'),
                          ('The planner opens the first station on the list. This is pump station forty-one.', 'a definition with a figure'),
                          ('The planner opens the tool she uses every day. This is Acme Console.', 'a definition with a name'),
                          ('The planner opens the page the whole team works from. This is the station map.', 'a line that names the screen'),
                          ('The night shift still starts with a walk round the pump hall. That has not changed.', 'a turn in the scene'),
                          ('The night shift still starts with a walk round the pump hall. That part stays the same.', '"That part ..." names a thing'),
                          ('Done. It is ready.', 'not after a longer sentence')):
            t(dev(lint(R(('N', text)), {}), 'echo_line') == 0, 'not an echo: %s' % why)
        t(not failed(lint(R(('N', 'The crew fixed the pump before the first train left the depot. And that matters.')), {'register': 'showreel'}), 'echo_line'), 'a showreel may hold one echo line')

        for text in ('Imagine a depot with no surprises.', "Let's run the morning shift in the console.", 'Picture the yard at night.', 'Now for the clever part.',
                     'What if the pump fails at night?', 'Welcome to the new control room.', 'Meet the planner who runs the night shift.'):
            res = lint(R(('N', text)), {'register': 'showreel'})
            t(dev(res, 'run_up') == 1 and failed(res, 'run_up'), 'run-up, in every register: "%s"' % text)
        for text in ('The crew can imagine a better morning.', 'Meeting the driver took an hour.', 'Enterprise data stays in place.', 'Picture quality is checked on every frame.',
                     'Back on the station map, the pump is green.', 'Take one pump.'):
            t(dev(lint(R(('N', text)), {}), 'run_up') == 0, 'not a run-up: "%s"' % text)
        t(dev(lint(R(('N', 'The crew is ready.'), ('P', "Let's go.")), V), 'run_up') == 0, 'a person in the film may say "Let\'s go."')

        res = lint(R(('N', 'A powerful engine unlocks seamless insight.')), {'register': 'showreel'})
        t(dev(res, 'hype_word') == 3 and failed(res, 'hype_word'), 'three hype words, in every register')
        for text in ('Sixty transformers feed the grid.', 'The crew locked the gate and powered the pump.', 'The wiring harness was replaced on Tuesday.',
                     'The reading stayed elevated for six days.', 'The leverage ratio rose to five percent.'):
            t(dev(lint(R(('N', text)), {}), 'hype_word') == 0, 'not hype: "%s"' % text)
        t(dev(lint(R(('N', 'Acme Journey Planner shows the route.')), {}), 'hype_word') == 1
          and dev(lint(R(('N', 'Acme Journey Planner shows the route.')), {'glossary': {'terms': [{'name': 'Acme Journey Planner'}]}}), 'hype_word') == 0,
          'a hype word inside a product name of the glossary is the name')

        # ---- memo cadence: warnings only
        res = lint(R(('N', 'It moves the train to platform two. It books a crew for the night. It tells the driver.')), {})
        t(nrule(res, 'same_start', 'warn') == 1 and not res['fails'], 'three sentences in a row that open with "It": a warning, never a fail')
        t(nrule(lint(R(('N', "It's the first console the crew opens. It lists the pumps by risk. It marks the worst one red.")), {}), 'same_start') == 1
          and nrule(lint(R(('N', 'They log the fault at the gate. They order the part that night. They book the crew for Thursday.')), {}), 'same_start') == 1,
          'same start: "It\'s ... It ... It ...", "They ... They ... They ..."')
        t(nrule(lint(R(('N', 'It moves the train to platform two. It books a crew for the night. The driver hears it on the radio.')), {}), 'same_start') == 0,
          'two in a row are not a same start')
        for text, why in (('The first agent logs the fault. The second orders the part. The third books the crew. The fourth tells the customer.',
                           '"The first ... The second ... The third ..."'),
                          ('Some riders pay at the gate. Some riders pay on the train. Some riders pay at the kiosk.', '"Some ... Some ... Some ..."'),
                          ('The plan holds the train. The plan books a crew. The plan tells the driver.', 'a noun said three times is not one of the counted pronouns')):
            t(nrule(lint(R(('N', text)), {}), 'same_start') == 0, 'not a same start: %s' % why)
        flat = 'The station map shows nine pumps in red. Pump four has run hot for two days. Its vibration rose again on Thursday night. The planner opens the work order screen.'
        t(nrule(lint(R(('N', flat)), {}), 'flat_run', 'warn') == 1, 'four short sentences in a row with nothing joining them are a flat run')
        t(nrule(lint(R(('N', flat.replace('Pump four has run hot for two days.', 'Pump four has run hot for two days, so the console marks it.'))), {}), 'flat_run') == 0,
          'one joined sentence breaks the flat run')
        t(nrule(lint(R(('N', flat.rsplit('. ', 1)[0] + '.')), {}), 'flat_run') == 0, 'three short sentences in a row are not a flat run')
        t(nrule(lint(R(('N', 'The first agent logs the fault. The second orders the part. The third books the crew. The fourth tells the customer.')), {}), 'flat_run') == 0,
          'parallel actions counted off one by one are not a flat run')
        t(nrule(lint(R(('N', 'The map shows three hundred pumps. It also shows two hundred valves.')), {}), 'backfill', 'warn') == 1
          and nrule(lint(R(('N', 'Its load passed the limit. That happened on nine evenings.')), {}), 'backfill') == 1, 'back-fill: "It also ...", "That happened ..."')
        t(nrule(lint(R(('N', 'The map shows three hundred pumps and two hundred valves.')), {}), 'backfill') == 0, 'a list kept in one sentence is not back-fill')
        chain = 'The first agent logs the fault, and the second orders the part, and the third books the crew, and the fourth tells the customer.'
        t(nrule(lint(R(('N', chain)), {}), 'comma_chain', 'warn') == 1, 'four actions chained with "and" in one sentence of 24 words')
        t(nrule(lint(R(('N', 'The plan holds the train for six minutes, so the crew can reach platform two before the doors close, which keeps the connection.')), {}), 'comma_chain') == 0,
          'a cause joined to its effect is not a chain')
        t(nrule(lint(R(('N', 'The console brings together the pumps, the valves, the meters and the gauges, the crews and their shifts, and the work orders of the week.')), {}), 'comma_chain') == 0,
          'a long list with one verb is not a chain')
        for text in ('It builds a model in which every pump is tied to its station.', 'Alongside them are the meters and the valves.',
                     'The log shows that the pump ran hot, that the valve stuck, and that the alarm fired.'):
            t(nrule(lint(R(('N', text)), {}), 'page_syntax', 'warn') == 1, 'page syntax: "%s"' % text[:44])
        t(nrule(lint(R(('N', 'That part stays the same. The planner knows that the pump failed.')), {}), 'page_syntax') == 0, 'one "that" is speech')
        t(nrule(lint(R(('N', 'The planner asks the console. In the recorded run the plan was ready in forty seconds.'), ('N', 'Acme Console.')), {}), 'close_on_stopwatch', 'warn') == 1,
          'the last line before the sign-off holds a measured time')
        t(nrule(lint(R(('N', 'In the recorded run the plan was ready in forty seconds. This time the pump was repaired as planned work.')), {}), 'close_on_stopwatch') == 0
          and nrule(lint(R(('N', 'The six ten leaves on time, with the crew on board.')), {}), 'close_on_stopwatch') == 0, 'a close on what changed, and a time of day, are not a stopwatch')
        t(nrule(lint(R(('N', 'This time a second crew was already on its way to the station.')), {}), 'close_on_stopwatch') == 0
          and nrule(lint(R(('N', 'This time the alarm reached the crew in under a second.')), {}), 'close_on_stopwatch') == 1,
          '"a second crew" is an ordinal, "under a second" is a measured time')
        for text in ('At the end of the ninety days the crew runs the rota alone.', 'We start with four weeks on one site.',
                     'We stay for six weeks, and you keep the rota.', 'The crew checks the pump every four hours.'):
            t(nrule(lint(R(('N', text)), {}), 'close_on_stopwatch') == 0, 'a named period is not a stopwatch: "%s"' % text[:44])
        for text in ('The audit that took nine days is now done in two.', 'The close is ready in two days.', 'The order ships two days sooner.',
                     'The wait fell from three weeks to two days.', 'The crew reaches the pump forty minutes after the alarm.'):
            t(nrule(lint(R(('N', text)), {}), 'close_on_stopwatch', 'warn') == 1, 'a measured time is one, also in days or weeks: "%s"' % text[:44])
        eight =' '.join(['The pump at station %s runs hot today.' % w for w in 'two three four five six seven eight nine'.split()])
        t(nrule(lint(R(('N', eight)), {}), 'few_joiners', 'warn') == 1, 'eight narrator sentences and none joins two things')
        t(nrule(lint(R(('N', eight.replace('runs hot today.', 'runs hot, so the crew checks it.', 3))), {}), 'few_joiners') == 0, 'three joined sentences in eight are enough')
        t(not lint(R(('P', chain + ' ' + eight + ' It also shows two hundred valves.')), {'verbatim_voices': ['P']})['warns'], 'a verbatim voice gets no cadence warning')
        asked = ('N', 'The planner asks which pump is leaking tonight.')
        res = lint(R(asked, ('G', 'Likely cause: a worn bearing. Held for the planner: two orders.')), V)
        t(nrule(res, 'label_colon', 'warn') == 2 and not res['fails'], 'a label, a colon and a value in an answer read aloud: one warning each',
          [f['rule'] for f in res['warns']])
        for text, why in (('The likely cause is a worn bearing.', 'the same answer with a verb'), ('Next step: the planner approves the order.', 'a value that is a sentence'),
                          ('One thing first: which pump is it?', 'a question is never touched')):
            t(nrule(lint(R(asked, ('G', text)), V), 'label_colon') == 0, 'not a label and a colon: %s' % why)
        t(nrule(lint(R(('N', 'The planner reads the answer on the screen. Likely cause: a worn bearing.')), V), 'label_colon') == 0,
          'label_colon reads the verbatim voices only: a verbless narrator line is a beat')
        pitch = R(('N', "Acme planners sit with the customer's dispatchers for six weeks."), ('N', 'The rota they build is handed to the customer.'),
                  ('N', 'When the planners go, the customer runs the rota alone.'))
        PITCH = {'register': 'showreel', 'genre': 'pitch'}       # film.json "genre": "pitch" switches the two pitch warnings on
        res = lint(pitch, PITCH)
        t(nrule(res, 'third_person_pitch', 'warn') == 2 and nrule(res, 'no_ask', 'warn') == 1 and not res['fails'],
          'a pitch that says "the customer" three times and never "you", never says "we", and ends with no invitation: three warnings',
          [f['rule'] for f in res['warns']])
        t(not lint(pitch, {})['warns'] and not lint(pitch, {'register': 'showreel'})['warns'] and not lint(pitch, {'register': 'showreel', 'genre': 'social'})['warns'],
          'the pitch warnings are read when the genre is "pitch": a showreel that is not a pitch gets none')
        t(nrule(lint(pitch, {'register': 'product', 'genre': 'pitch'}), 'no_ask', 'warn') == 1 and nrule(lint(pitch, {'genre': 'Pitch'}), 'third_person_pitch') == 2,
          'and a pitch gets them in any register')
        ask = R(('N', 'We sit with your dispatchers for six weeks.'), ('N', 'You run the rota we build with you, and you keep it when we go.'),
                ('N', 'If you want to see it on your own routes, ask for a trial week.'))
        res = lint(ask, PITCH)
        t(not res['fails'] and not res['warns'], 'a pitch in which the team says "we", speaks to "you" and ends on a plain invitation has no finding',
          [f['rule'] for f in res['fails'] + res['warns']])
        aloof = R(('N', 'Acme planners sit with your dispatchers for six weeks.'), ('N', 'You run the rota they build, and you keep it when they go.'),
                  ('N', 'If you want to see it on your own routes, ask for a trial week.'))
        res = lint(aloof, PITCH)
        t([f['rule'] for f in res['warns']] == ['third_person_pitch'] and 'own voice' in res['warns'][0]['why'] and not res['fails'],
          'a pitch whose narrator never says "we", "our" or "us": the team does not speak in its own voice', [(f['rule'], f['why'][:50]) for f in res['warns']])
        t(nrule(lint(R(('N', 'Acme planners work across the US. Ask for a trial week on your own routes.')), PITCH), 'third_person_pitch') == 1
          and nrule(lint(R(('N', 'Acme planners work across the US. Ask us for a trial week on your own routes.')), PITCH), 'third_person_pitch') == 0,
          '"US" in capitals is a country, "us" is the team')
        res = lint(ask + R(('N', 'Acme Yard Service.', 'signoff')), PITCH)
        t(nrule(res, 'no_ask') == 0 and nrule(res, 'signoff_name') == 1, 'an invitation in the phase before a bare sign-off counts')
        res = lint(ask + R(('N', 'Acme Yard Service. The link is on the screen.', 'lockup')), PITCH)
        t(nrule(res, 'no_ask') == 0, 'and so does one in the phase before a lock-up that opens with the name')
        res = lint(pitch + R(('N', 'Ask us for a trial week, and bring your own routes.', 'p4')), PITCH)
        t(nrule(res, 'third_person_pitch') == 0 and nrule(res, 'no_ask') == 0, 'one "your", one "us" and one invitation are enough')

        # ---- always checked, every voice
        long_ = 'The crew ' + ' '.join(['checks the pump and'] * 5) + ' then goes home to rest.'
        t(count_words(long_) == 27 and nrule(lint(R(('N', long_)), {}), 'breath', 'fail') == 1, 'a sentence of 27 words fails the breath check')
        t(count_words(long_.replace(' then', '')) == 26 and nrule(lint(R(('N', long_.replace(' then', ''))), {}), 'breath') == 0, 'a sentence of 26 words passes')
        t(nrule(lint(R(('N', 'The crew is ready.'), ('P', long_)), V), 'breath', 'fail') == 1, 'a verbatim line is inside the breath check')
        res = lint(R(('N', 'On five nights in two weeks the flow fell below sixty percent at four of the nine pumps.')), {})
        t(nrule(res, 'number_load', 'warn') == 1 and not res['fails'], 'four figures in one sentence: a warning')
        t(nrule(lint(R(('N', 'Seven of the thirty riders make the train, and so do eleven of their forty bags.')), {}), 'number_load') == 0, '"seven of thirty" is one figure')
        t(nrule(lint(R(('N', 'Van twenty-four sixteen leaves at six ten with forty riders.')), {}), 'number_load') == 0, 'a spoken identifier and a time of day are one figure each')
        for text, what in (('Pump 41 runs hot.', 'digits'), ('Flow is at sixty percent (peak).', 'brackets'), ('The crew - all four - left.', 'a dash'),
                           ('The fix \u2014 a new seal \u2014 held.', 'a dash'), ('Use the read/write path.', 'a slash'), ('The flow is at sixty %.', 'symbols'),
                           ('Go to acme.com for the report.', 'a web address'), ('Pumps & valves are checked.', 'symbols')):
            res = lint(R(('P', text)), {'verbatim_voices': ['P']})
            t(nrule(res, 'unspeakable', 'fail') == 1 and what in res['fails'][0]['why'], 'unspeakable, also in a verbatim line: %s' % what, [f['why'] for f in res['fails']])
        t(not lint(R(('N', "The crew's lead asks one thing: is the low-coolant code on pump forty-six cleared? The answer is on the well-lit screen.")), {})['fails'],
          'hyphenated words, apostrophes, colons and question marks are speakable')
        G = {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'after_first': ['the platform'], 'never': ['ADC', 'Acme DC'],
                        'say': 'Acme Data Cloud', 'display': 'Acme Data Cloud'}], 'spoken': {'SQL': 'S Q L', 'API': 'A P I'}, 'retired': ['instantly']}
        res = lint(R(('N', 'Acme Data Cloud runs the SQL for her.')), {'glossary': G})
        t(nrule(res, 'unspeakable', 'fail') == 1 and '"S Q L"' in res['fails'][0]['why'], 'an abbreviation written in its display form', [f['why'] for f in res['fails']])
        t(not lint(R(('N', 'Acme Data Cloud runs the S Q L for her.')), {'glossary': G})['fails'], 'the same abbreviation spelled for the voice passes')
        res = lint(R(('N', 'Acme AI Console shows it.')), {'glossary': {'terms': [{'name': 'Acme AI Console', 'say': 'Acme A I Console'}]}})
        t(nrule(res, 'unspeakable', 'fail') == 1 and not lint(R(('N', 'Acme A I Console shows it.')), {'glossary': {'terms': [{'name': 'Acme AI Console', 'say': 'Acme A I Console'}]}})['fails'],
          'a product name whose "say" differs is written the way the voice says it')
        P = {'all': {'bad_initial': ['three'], 'say': {'OCR': 'O C R'}}, 'voices': {'voice-b': {'bad_initial': ['bus']}}}
        t(nrule(lint(R(('N', 'Three pumps run hot.')), {'pronunciation': P}), 'unspeakable', 'fail') == 1, 'a phase that starts with a bad_initial word')
        t(not lint(R(('N', 'Today three pumps run hot.')), {'pronunciation': P})['fails'], 'the same word after another word passes')
        t(nrule(lint(R(('N', 'Bus forty leaves.'), ('G', 'Bus forty leaves at six.')), {'pronunciation': P, 'voice_ids': {'G': 'voice-b'}, 'verbatim_voices': ['G']}), 'unspeakable') == 1,
          'a bad_initial word of one voice applies to that voice only')
        t(nrule(lint(R(('N', 'The OCR reads the scan.')), {'pronunciation': P}), 'unspeakable') == 0
          and not lint(R(('N', 'The OCR reads the scan.')), {'pronunciation': P, 'glossary': {'spoken': {'OCR': 'O C R'}}})['fails'],
          'a written form that pronunciation.json "say" lists for the voice of the line is not a finding: the generator sends its spoken spelling')
        res = lint(R(('N', 'The OCR reads the scan.')), {'glossary': {'spoken': {'OCR': 'O C R'}}})
        t(nrule(res, 'unspeakable', 'fail') == 1 and 'write that spelling in the line' in res['fails'][0]['why'] and 'pronunciation.json "say"' in res['fails'][0]['why'],
          'a form that only the glossary lists still fails, and the finding names both ways out', [f['why'] for f in res['fails']])
        PV = {'voices': {'voice-b': {'say': {'OCR': 'O C R'}}, 'N': {'say': {'kWh': 'kilowatt hours', '3': 'three'}}}}
        res = lint(R(('N', 'The OCR reads the scan.'), ('G', 'The OCR reads the scan.')),
                   {'glossary': {'spoken': {'OCR': 'O C R'}}, 'pronunciation': PV, 'voice_ids': {'G': 'voice-b'}, 'verbatim_voices': ['G']})
        t(nrule(res, 'unspeakable', 'fail') == 1 and res['fails'][0]['voice'] == 'N',
          'the "say" block of a voice covers the lines of that voice only: the same line by another voice still fails on the glossary form',
          [(f['voice'], f['why'][:60]) for f in res['fails']])
        t(not lint(R(('N', 'The depot uses 3 kWh a day.')), {'pronunciation': PV})['fails']
          and nrule(lint(R(('G', 'The depot uses 3 kWh a day.')), {'pronunciation': PV}), 'unspeakable', 'fail') == 1,
          'the line is read as it is sent: a digit that "say" spells out for this voice is not a finding, for another voice it is')
        res = lint(R(('N', '3 pumps run hot.')), {'pronunciation': {'all': {'say': {'3': 'three'}, 'bad_initial': ['three']}}})
        t(nrule(res, 'unspeakable', 'fail') == 1 and 'starts with "three"' in res['fails'][0]['why'] and 'digits' not in res['fails'][0]['why'],
          'a bad_initial word is looked for in the line as it is sent: a "3" that is said "three" opens the line on it', [f['why'] for f in res['fails']])
        t(spoken_form('The SQL view. NoSQL, SQL2 and sql stay. Acme Data Cloud, and Data Cloud.', {'SQL': 'S Q L', 'Data Cloud': 'Acme Data Cloud', 'x': 'x', '': 'y'})
          == 'The S Q L view. NoSQL, SQL2 and sql stay. Acme Data Cloud, and Acme Data Cloud.' and spoken_form('Use the API.', None) == 'Use the API.',
          'spoken_form: whole words only, and a form that already stands inside its spoken spelling is left alone')

        for text, why in (('The ADC shows the map of Acme Data Cloud.', 'a never form'), ('The A D C shows the map of Acme Data Cloud.', 'a never form, letter by letter'),
                          ('Acme Data Cloud answers instantly.', 'a retired word')):
            res = lint(R(('N', text)), {'glossary': G})
            t(nrule(res, 'glossary', 'fail') >= 1, 'glossary: %s' % why, [f['why'] for f in res['fails']])
        res = lint(R(('N', 'Data Cloud shows the map.'), ('N', 'Acme Data Cloud keeps the list.')), {'glossary': G})
        t(nrule(res, 'glossary', 'fail') == 1 and 'before the first full' in res['fails'][0]['why'], 'the short form before the first full name fails', [f['why'] for f in res['fails']])
        t(not lint(R(('N', 'Acme Data Cloud shows the map.'), ('G', 'Data Cloud keeps the list, and the platform sorts it.')), {'glossary': G})['fails'],
          'the full name first, then the short form and "the platform": passes, whoever says them')
        res = lint(R(('N', 'The platform shows the map.')), {'glossary': G})
        t(nrule(res, 'glossary', 'fail') == 1 and 'never said' in res['fails'][0]['why'], 'an after_first form with the full name never said fails')
        res = lint(R(('N', 'The platform shows the map.')), {'glossary': G, 'partial': True})
        t(not res['fails'] and nrule(res, 'glossary', 'warn') == 1, 'when only one scene is read, the first-mention rule is a warning')
        res = lint(R(('N', 'The answer is one hundred percent accurate.')), {'banned_phrases': ['100% accurate', 'generally available']})
        t(nrule(res, 'glossary', 'fail') == 1 and 'banned' in [f for f in res['fails'] if f['rule'] == 'glossary'][0]['why'],
          'a banned phrase written with digits is found in its spoken spelling', [f['why'] for f in res['fails']])
        t(nrule(lint(R(('N', 'The answer is accurate.')), {'banned_phrases': ['100% accurate']}), 'glossary') == 0, 'a banned phrase that is not said passes')

        res = lint(R(('N', 'Acme Console is the fastest way to find a leak.')), {})
        t(nrule(res, 'absolute', 'fail') == 1, 'a superlative with no sourced claim fails')
        claims = {'claims': [{'phrase': 'the fastest way to find a leak', 'source': 'benchmark run three, runs/bench.log'}],
                  'words': [{'text': 'Every pump reports', 'source': 'the station configuration'}], 'not_claims': []}
        t(not lint(R(('N', 'Acme Console is the fastest way to find a leak. Every pump reports each minute.')), {'claims': claims})['fails']
          and nrule(lint(R(('N', 'Acme Console is the fastest way to find a leak. Every pump reports each minute.')), {'claims': claims}), 'absolute') == 0,
          'a superlative and a sweeping word inside sourced wordings pass with no finding')
        res = lint(R(('N', 'Acme Console is the fastest way to find a leak.')), {'claims': {'claims': [{'phrase': 'the fastest way to find a leak', 'source': ''}]}})
        t(nrule(res, 'absolute', 'fail') == 1 and 'has no source' in res['fails'][0]['why'], 'a claim phrase with no source does not cover a superlative')
        res = lint(R(('N', 'Every pump reports each minute, and nobody reads the log.')), {})
        t(nrule(res, 'absolute', 'warn') == 2 and not res['fails'], 'sweeping words with no claim are warnings: the owner of the facts confirms', [f['why'][:40] for f in res['warns']])
        res = lint(R(('N', 'Every pump reports each minute, and nobody reads the log.')), {'sweeping': 'fail'})
        t(nrule(res, 'absolute', 'fail') == 2 and nrule(res, 'absolute', 'warn') == 0,
          'with qa.json "absolutes": {"sweeping": "fail"} a sweeping word fails here as it fails the claims gate', [f['why'][:60] for f in res['fails']])
        switch = lambda qa: load_config(os.path.join(HERE, 'no-such-project'), None, {}, qa)['sweeping']
        t([switch({'absolutes': {'sweeping': v}}) for v in ('fail', 'Fail', ' FAIL ', 'warn', 'error', True, None)] == ['fail', 'fail', 'fail', 'warn', 'warn', 'warn', 'warn']
          and switch({}) == 'warn' and switch({'absolutes': 'fail'}) == 'warn',
          'the switch is read as the wording sheet reads it: "fail" in any case makes a sweeping word fail, anything else leaves it a warning')
        res = lint(R(('N', 'The answer arrives instantly, in real time, with zero delay.')), {})
        t(nrule(res, 'absolute', 'fail') == 3 and nrule(res, 'absolute', 'warn') == 0,
          'a claim to be instant, in real time or at zero is not a sweeping word: with no sourced claim it fails, as the claims gate fails it',
          [(f['level'], f.get('word')) for f in res['fails'] + res['warns']])
        t(nrule(lint(R(('N', 'Demand rose two hundred percent in a year.')), {}), 'absolute') == 0
          and nrule(lint(R(('N', 'The answer is one hundred percent accurate.')), {}), 'absolute', 'fail') == 1,
          '"two hundred percent" is a figure; "one hundred percent" is the absolute')
        t(nrule(lint(R(('N', 'Today nobody reads the log by hand.')), {'claims': {'words': [{'text': 'nobody reads the log by hand', 'source': 'the operations lead'}]}}), 'absolute') == 0
          and nrule(lint(R(('N', 'Today nobody reads the log by hand.')), {'claims': {'words': [{'text': 'nobody', 'source': 'the operations lead'}]}}), 'absolute', 'warn') == 1,
          '"nobody" inside a sourced wording of more than that word is covered, as every other absolute is')
        t(nrule(lint(R(('N', 'The first alarm came at six. It only reads the log. Pump zero nine is fine, and all nine pumps run. It is not slow at all.')), {}), 'absolute') == 0,
          'an ordinal "first", "only" as a limit, the "zero" of an identifier, "all nine" and "at all" are not absolutes')
        res = lint(R(('N', 'It is the only console of its kind, guaranteed.'), ('P', 'It is the best tool we have.')), V)
        t(nrule(res, 'absolute', 'fail') == 3, 'absolutes are read in every voice, like the claims gate reads them', [f['why'][:30] for f in res['fails']])

        res = lint([dict(R(('N', ''))[0]), dict(R(('', 'The crew rolls.'))[0], phase='p2'), dict(R(('N', 'One.'))[0], phase='p3'), dict(R(('N', 'Two.'))[0], phase='p3'),
                    dict(R(('N', 'Fine.'))[0], phase='my-phase')], {})
        t(nrule(res, 'structure', 'fail') == 3 and nrule(res, 'structure', 'warn') == 1, 'structure: no text, no voice, a duplicate name fail; an odd phase name warns',
          [(f['level'], f['why'][:40]) for f in res['fails'] + res['warns'] if f['rule'] == 'structure'])

        # ---- registers, budgets, waivers, narrators
        slog = R(('N', 'The station kept its pressure all week. No guesswork.'))
        res = lint(slog, {'waive': [{'rule': 'slogan', 'phase': 'p1', 'reason': 'the owner asked for this line'}]})
        t(not res['fails'] and dev(res, 'slogan') == 0 and res['counts']['waived'] == 1 and any('waived: the owner asked' in f['why'] for f in res['warns']),
          'a waived finding is a warning with its reason, and it is counted', [f['why'] for f in res['warns']])
        t(not lint(slog, {'waive': [{'rule': 'slogan', 'phase': '*', 'reason': 'x'}]})['fails'] and not lint(slog, {'waive': [{'rule': 'slogan', 'phase': 'film/p1', 'reason': 'x'}]})['fails'],
          'a waiver may name "*" or "scene/phase"')
        res = lint(slog, {'waive': [{'rule': 'slogan', 'phase': 'p1'}]})
        t(failed(res, 'config') and failed(res, 'slogan'), 'a waiver with no reason is refused and waives nothing')
        res = lint(slog, {'waive': [{'rule': 'slogan', 'phase': 'p1', 'reason': 'x'}, {'rule': 'triad', 'phase': 'p9', 'reason': 'y'}]})
        t(nrule(res, 'config', 'warn') == 1, 'a waiver that matches nothing is reported')
        t(not lint(slog, {'budgets': {'slogan': 1}})['fails'] and failed(lint(slog, {'budgets': {'slogan': 'two'}}), 'config'), 'qa.json budgets overrides a number; a bad value is refused')
        t(failed(lint(slog, {'register': 'cinema'}), 'config'), 'an unknown register is a finding')
        two = R(('A', 'The first voice tells most of the story of the night shift at the depot.'), ('B', 'No guesswork.'))
        t(dev(lint(two, {}), 'slogan') == 0 and dev(lint(two, {'verbatim_voices': []}), 'slogan') == 1 and lint(two, {'verbatim_voices': []})['narrator'] == ['A', 'B'],
          'with "verbatim_voices": [] every voice narrates and is counted together')
        res = lint(two, {'verbatim_voices': ['analyst', 'lead']})
        t(res['narrator'] == ['A'] and nrule(res, 'config', 'warn') == 1 and dev(res, 'slogan') == 0 and not res['fails'],
          'a list that names no voice of this script (copied from another film) is not followed: the voice with the most words narrates, with a warning',
          (res['narrator'], [f['why'][:60] for f in res['warns']]))
        res = lint(two, {'verbatim_voices': ['A', 'B', 'C']})
        t(not res['narrator'] and len(res['notes']) == 2, 'every voice listed as verbatim, and a listed voice that never speaks, are noted', res['notes'])
        t(lint([], {})['counts']['phases'] == 0 and not lint(None, None)['fails'], 'an empty script is not an error')
        res = lint([{'phase': 'a', 'text': None, 'voice': None}, {'text': 'The crew rolls out at six.'}, 'not a row'], {})
        t(nrule(res, 'structure', 'fail') >= 2 and res['counts']['phases'] == 2, 'a row with missing keys is reported, never a crash')
        t(nrule(lint(R(('N', '... ?!')), {}), 'structure', 'fail') == 1, 'a phase of punctuation alone holds no word to speak')
        res = lint(R(('N', 'The crew rolls out at six.')), {'claims': {'not_claims': 5, 'values': [1]}, 'glossary': {'terms': 5, 'spoken': {'SQL': 5}}, 'banned_phrases': 5})
        t(nrule(res, 'config', 'fail') == 4 and nrule(res, 'structure') == 0, 'a claims.json, a glossary or a banned list of the wrong shape is a finding, never a crash',
          [f['text'] for f in res['fails']])
        res = compare(R(('N', 'The crew rolls out at six.')), R(('N', 'The crew rolls out at seven.')), 'six', {'waive': 5, 'glossary': 'terms.json'})
        t(res['counts']['rules'] == {'figure': 1} and len(check_cues(R(('N', 'The crew rolls out.')), {'p1': 'six'})) == 1 and len(fingerprint(['x', None])) == 64,
          'compare, check_cues and fingerprint take a cue list, a waiver list or a row of the wrong shape without a crash', res['counts']['rules'])

        # ---- a script in another language: the English rules stand down, the rest still runs
        french = ('\u00c0 Acme Eau, une pompe qui va tomber en panne est souvent trouv\u00e9e quand la pression chute dans une rue. La planificatrice ouvre '
                  'la carte des stations. Neuf pompes sont en rouge. Elle envoie une \u00e9quipe jeudi, et la rue garde sa pression.')
        res = lint(R(('N', french)), {})
        t(res['english'] is False and not res['fails'] and not res['warns'] and any('does not read as English' in n for n in res['notes']),
          'a script that does not read as English gets no cadence, verb, figure or symbol finding, and the result says so', res['fails'] + res['warns'])
        res = lint(R(('N', '\u5348\u524d\u516d\u6642\u3001\u6700\u521d\u306e\u5217\u8eca\u304c\u51fa\u767a\u3057\u307e\u3059\u3002'), ('N', '\u30a2\u30af\u30e1\u9244\u9053\u306e\u753b\u9762\u3067\u3059\u3002')), {})
        t(res['english'] is False and not res['fails'], 'a script written without Latin letters is read the same way', res['fails'])
        res = lint(R(('N', french.replace('souvent', 'imm\u00e9diatement'))), {'glossary': {'retired': ['imm\u00e9diatement']}, 'banned_phrases': ['garde sa pression']})
        t(nrule(res, 'glossary', 'fail') == 2, 'its glossary and its banned phrases are still enforced', [f['why'] for f in res['fails']])
        t(lint(R(('N', french)), {'lang': 'en'})['english'] is True and lint(R(('N', 'The crew rolls out at six. No guesswork.')), {'lang': 'ja'})['english'] is False
          and lint(R(('N', 'Pump nine. Same alarm.')), {})['english'] is True, 'a language the caller names settles it; a short script is read as English')
        german = ('In der Stadt ist die Pumpe an der Station alt. Der Druck in der Stra\u00dfe war an diesem Tag zu niedrig. Die Planerin sieht neun Pumpen '
                  'in Rot. Kurze S\u00e4tze. Neun Pumpen. Ein Team. Sie schickt das Team am Donnerstag an die Station, und die Stra\u00dfe beh\u00e4lt ihren Druck.')
        dutch = ('Bij Acme Water is een pomp in de wijk bijna kapot. De druk in de straat is laag, en dat is in de winter een probleem. De planner ziet '
                 'negen pompen in het rood. Korte zinnen. Negen pompen. Een ploeg. Ze stuurt de ploeg op donderdag naar het station, en de straat houdt zijn druk.')
        t(all(lint(R(('N', x)), {})['english'] is False and not lint(R(('N', x)), {})['fails'] for x in (german, dutch)),
          'German and Dutch share small words with English ("in", "an", "is") and are still not read as English')
        terse = ('Nine depots. Forty crews. Zero late trucks. Faster routes. Smarter rosters. Happier drivers. Plan. Dispatch. Deliver. No spreadsheets. '
                 'No phone calls. No surprises. Fewer empty miles. Lower fuel bills. Better mornings. Acme Console.')
        res = lint(R(('N', terse)), {})
        t(count_words(terse) >= 30 and res['english'] is True and failed(res, 'slogan') and failed(res, 'fragment_run'),
          'a terse English script with none of the small words is still read as English: its slogans and its run of beats are found',
          (res['english'], sorted({f['rule'] for f in res['fails']})))

        # ---- the sign-off
        fp = fingerprint(film)
        t(len(fp) == 64 and fp == fingerprint([dict(r, text='  ' + r['text'].replace(' ', '   '), caption='x', draft=True) for r in film])
          and fp != fingerprint([dict(r, voice='X') for r in film]) and fp != fingerprint(film[:-1]),
          'the fingerprint covers scene, phase, voice and text; white space, captions and flags do not change it')
        t(check_approval(tmp, rows)[0] == 'missing', 'no approval on file: missing')
        doc = approve(tmp, 'A. Reviewer', 'human', 'read aloud on a call')
        saved = json.load(open(os.path.join(tmp, 'vo', 'script_approval.json'), encoding='utf-8'))
        t(saved == doc and sorted(saved) == ['by', 'fingerprint', 'mode', 'note', 'scenes'] and saved['mode'] == 'human' and saved['fingerprint'] == fingerprint(rows),
          'approve writes vo/script_approval.json with the fingerprint, who signed, the mode and the note', saved)
        t(check_approval(tmp, rows) == ('signed', 'signed off by A. Reviewer'), 'the script as signed: signed')
        st = check_approval(tmp, film)
        t(st[0] == 'signed' and 'film' in st[1], 'one scene of a signed script is still signed', st)
        st = check_approval(tmp, [dict(r, text=r['text'] + ' Again.') if r['phase'] == 'close' else r for r in rows])
        t(st[0] == 'stale' and 'film' in st[1], 'a changed word makes the sign-off stale, and the scene is named', st)
        approve(tmp, 'the build agent', 'delegated')
        t('delegated' in check_approval(tmp, rows)[1], 'a delegated sign-off says that nobody read the script aloud')
        try:
            approve(tmp, '', 'human')
            t(False, 'a sign-off with no name is refused')
        except ValueError:
            t(True, 'a sign-off with no name is refused')
        put('vo/script_approval.json', '{"fingerprint": ')
        t(check_approval(tmp, rows)[0] == 'missing', 'an approval file that cannot be read counts as missing')
        os.remove(os.path.join(tmp, 'vo', 'script_approval.json'))
        # one record per script file: signing a second-language script leaves the sign-off of the source script in place
        ja = put('vo_script_ja.py', "SCENES = {'film_ja': {'phases': [{'name': 'today', 'voice': 'N', 'text': 'The crew rolls out at six.'}]}}\n")
        t(approval_file() == approval_file('vo_script.py') == approval_file(script) == APPROVAL
          and approval_file(ja).replace(os.sep, '/') == 'vo/script_approval.vo_script_ja.json',
          'the sign-off of vo_script.py is vo/script_approval.json; any other script file has a record of its own')
        approve(tmp, 'A. Reviewer', 'human', 'read aloud on a call')
        rows_ja = load_rows(ja)
        t(check_approval(tmp, rows_ja, script=ja) == ('missing', 'no vo/script_approval.vo_script_ja.json') and approval_mode(tmp, script=ja) is None,
          'a second-language script is not signed by the sign-off of the source script')
        doc = approve(tmp, 'a fluent reader', 'delegated', script=ja)
        saved = json.load(open(os.path.join(tmp, 'vo', 'script_approval.vo_script_ja.json'), encoding='utf-8'))
        t(saved == doc and saved['script'] == 'vo_script_ja.py' and saved['fingerprint'] == fingerprint(rows_ja)
          and check_approval(tmp, rows_ja, script=ja)[0] == 'signed' and approval_mode(tmp, script=ja) == 'delegated',
          'approve with a script signs that script in its own file, and the record names the script', saved)
        t(check_approval(tmp, rows) == ('signed', 'signed off by A. Reviewer') and approval_mode(tmp) == 'human'
          and 'script' not in json.load(open(os.path.join(tmp, 'vo', 'script_approval.json'), encoding='utf-8')),
          'signing the second-language script left the sign-off of vo_script.py as it was')
        for name in ('script_approval.json', 'script_approval.vo_script_ja.json'):
            os.remove(os.path.join(tmp, 'vo', name))
        os.remove(ja)

        # ---- locked mode
        old = R(('N', 'The pump is down again. Same seal. Second callout.', 'back'), ('N', 'Shut the east valve. Ring the depot, and the depot will ring the crew.', 'steps'),
                ('N', 'The plan protects seventy of ninety riders.', 'plan'), ('G', 'Acme Data Cloud lists nine pumps, one for each station.', 'list'),
                ('N', 'The crew fixed the pump. The street stayed dry.', 'end'))
        cues = {'back': [['Same', 1], ['Second', 1]], 'steps': [['Shut', 1], ['ring', 2]], 'plan': [['of', 1], ['riders', 1]], 'end': [['street', 1]]}
        t(not compare(old, old, cues, {})['fails'] and compare(old, old, cues, {})['counts']['changed'] == 0, 'a script compared with itself has no finding')

        def new(**change):
            return [dict(r, **({'text': change[r['phase']]} if r['phase'] in change else {})) for r in old]
        res = compare(old, new(back='The pump is down again for a second callout, with the same seal.'), cues, {})
        rules = res['counts']['rules']
        t(rules.get('cue_order') == 1 and rules.get('length') == 1 and 'estimate' in [f for f in res['fails'] if f['rule'] == 'length'][0]['why'],
          'merged fragments: the cue words swap places, and the line grows past its allowance with an estimate in seconds', rules)
        res = compare(old, new(steps='The planner shuts the east valve and rings the depot, and the depot will ring the crew.'), cues, {})
        rules = res['counts']['rules']
        t(rules.get('cue_gone') == 1 and rules.get('cue_occurrence') == 1, 'a cue word that is gone, and a cue on a second occurrence whose first one is gone', [(f['rule'], f['why'][:70]) for f in res['fails']])
        res = compare(old, new(plan='The plan holds two of the late trains, and protects seventy of ninety riders.'), cues, {})
        rules = res['counts']['rules']
        t(rules.get('cue_occurrence') == 1 and 'also spoken earlier' in [f for f in res['fails'] if f['rule'] == 'cue_occurrence'][0]['why'] and rules.get('figure') == 1,
          'the cue word now also occurs earlier, and a figure is new', [(f['rule'], f['why'][:60]) for f in res['fails']])
        res = compare(old, new(end='The crew repaired the pump. The street stayed dry.'), cues, {'keep_sentences': True})
        t(not res['fails'] and res['changed'] == ['end'], 'a reworded line that keeps its cue words, its length, its figures and its sentences passes', res['fails'])
        res = compare(old, new(end='The crew fixed the pump, and the street stayed dry.'), cues, {'keep_sentences': True})
        t(res['counts']['rules'] == {'sentences': 1}, 'a changed number of sentences fails when subtitles are built one per sentence', res['counts']['rules'])
        t(not compare(old, new(end='The crew fixed the pump, and the street stayed dry.'), cues, {})['fails'], 'and passes when "keep_sentences" is not set')
        res = compare(old, new(list='Acme Data Cloud lists ten pumps, and one more for each station.'), cues, {})
        t(res['counts']['rules'] == {'figure': 1} and 'nine' in res['fails'][0]['why'] and 'ten' in res['fails'][0]['why'], 'a changed figure fails; a bare "one" is ignored', [f['why'] for f in res['fails']])
        res = compare(old, new(list='The platform lists nine pumps, one for each station.'), cues, {'glossary': G})
        t(res['counts']['rules'].get('glossary_term') == 2, 'a glossary term that is gone, and one that is new', [f['why'] for f in res['fails']])
        res = compare(old, [old[1], old[0]] + [dict(old[2], voice='G')] + old[4:] + R(('N', 'One more line.', 'extra')), cues, {})
        rules = res['counts']['rules']
        t(rules.get('phase_order') == 1 and rules.get('speaker') == 1 and rules.get('phase_removed') == 1 and rules.get('phase_added') == 1,
          'a phase that moved, a changed speaker, a removed phase and an added phase', rules)
        res = compare(old, new(back='The pump is down again for a second callout, with the same seal.'), cues,
                      {'waive': [{'rule': 'length', 'phase': 'back', 'reason': 'the next pause takes up the difference'}]})
        t(res['counts']['rules'] == {'cue_order': 1} and len(res['warns']) == 1, 'a waiver applies to a revision finding too')
        res = compare(old, new(end='The crew fixed the pump. The road stayed dry.'), {'end': [['street', 1], ['harbour', 1]]}, {})
        t(res['counts']['rules'] == {'cue_gone': 1} and any(f['rule'] == 'cue_unknown' for f in res['warns']), 'a cue that the old script never said is reported as a mismatch of the cue list, not as a break')
        res = compare(old, new(plan='The plan protects seventy of the ninety riders.'), {'plan': [['Riders.', 1], ['OF', 1], ['seventy', 1]]}, {})
        t(not res['fails'] and not res['warns'] and res['counts']['cues_checked'] == 3, 'cue words are matched without case or punctuation, as the film kit matches them', res['fails'] + res['warns'])
        t(abs(estimate_seconds('The plan was ready in forty seconds, and the crew left.') - (0.065 * 43 + 0.38 + 0.15)) < 1e-9, 'the length estimate is letters plus a pause per sentence end and per comma')
        t(len(check_cues(old, {'back': [['Same', 1], ['Third', 1]], 'steps': [['ring', 3]]})) == 2 and not check_cues(old, cues), 'check_cues: a cue word, or an occurrence, the phase does not say')
        t(len(check_cues(old, {'back': ['Same', ['Second'], ['seal', 'x'], [], None, ['Third', 1]], 'film/steps': [['Shut', 1]]})) == 1,
          'a cue list may hold a word alone or [word], and a key may be scene/phase; an occurrence that is not a number is read as 1')
        found = check_cues(old, {'back': [['Same', 1], ['Third', 1]], 'steps': [['ring', 3]]})
        res = {'fails': [], 'warns': [], 'counts': {'fails': 0, 'warns': 0, 'waived': 0, 'rules': {}}}
        kept, waived = waive_findings(found, [{'rule': 'cue', 'phase': 'back', 'reason': 'the shot is re-keyed next'}, {'rule': 'cue', 'phase': 'steps'}, 'not a waiver'], res)
        t([f['phase'] for f in kept] == ['steps'] and len(waived) == 1 and waived[0]['level'] == 'warn' and waived[0]['waived'] == 'the shot is re-keyed next'
          and 'waived: the shot is re-keyed next' in waived[0]['why'] and res['fails'] == kept and res['warns'] == waived
          and res['counts'] == {'fails': 1, 'warns': 1, 'waived': 1, 'rules': {'cue': 2}},
          'waive_findings: a cue finding that a waiver covers becomes a warning with its reason, a waiver with no reason is passed over, '
          'and a result that is handed in is brought up to date', res['counts'])
        t(waive_findings(found, None) == (found, []) and waive_findings(found, [{'rule': 'cue', 'phase': '*', 'reason': 'x'}])[0] == []
          and [f['phase'] for f in waive_findings(found, [{'rule': 'cue', 'phase': 'film/back', 'reason': 'x'}])[0]] == ['steps']
          and waive_findings(found, [{'rule': 'length', 'phase': 'back', 'reason': 'x'}])[0] == found,
          'a waiver names its rule and a phase, scene/phase or "*"; with no waiver every finding stays a failure')

        # ---- the cues of the scene sources
        put('scenes/film.html', '''<!doctype html><html><body><p>wt('body', 'text') is not script</p><script>
  // wt('gone', 'comment')
  const A = wt('back', 'Same'), B = TX.wt("steps", "ring", 2) - 0.1;   /* wt('gone', 'block') */
  const C = T.wt('plan', "riders"), D = wt('end', w, n), E = wt('end', 'street', i + 1);
  const url = 'http://example.test/x';  const F = wt( 'back' , 'Second' );
</script></body></html>''')
        put('scenes/shots.js', "window.HL = { nb: [ { id: 'a', kind: 'mark', r: [1, 2, 3, 4], cue: ['plan', 'of'], until: ['plan', 'riders', 1] },\n"
                               "  { id: 'b', cue: [\"steps\", \"Shut\"] } ] };\nfunction wt(phase, word) { return 0; }\n")
        put('scenes/lib/kit.js', "const X = wt('kit', 'never');\n")
        put('scenes/timing_film.js', "window.WORDS = {}; wt('timing', 'never');\n")
        put('seams.json', {'_comment': 'cut = wt(<phase>,<word>[,n])', 'seams': [{'id': 's1', 'cut': "wt('end','street') - 0.9"}, {'id': 's2', 'cut': 'wt(back, "pump") + 0.1'}]})
        unread = []
        got = gather_cues(os.path.join(tmp, 'scenes'), [os.path.join(tmp, 'seams.json')], unread)
        t(got == {'back': [['Same', 1], ['Second', 1], ['pump', 1]], 'steps': [['ring', 2], ['Shut', 1]], 'plan': [['riders', 1], ['of', 1]], 'end': [['street', 1]]},
          'gather_cues reads wt() with single or double quotes and an occurrence, cue and until arrays, and the calls inside a JSON file; comments, lib/ and timing files are left out', got)
        t(len(unread) == 2 and all('film.html' in u[0] and u[1] == 4 for u in unread), 'calls whose word or occurrence is not a literal are listed as unread', unread)
        t(gather_cues(os.path.join(tmp, 'no_such_folder')) == {}, 'a scenes folder that does not exist gives no cues')

        # ---- configuration and backward compatibility
        cfg = load_config(tmp)
        t(cfg['configured'] is False and cfg['register'] == 'product' and cfg['require_signoff'] == 'off' and cfg['glossary'] is None and not cfg['errors']
          and cfg['voice_ids']['G'] == 'voice-c', 'a project with none of the new keys or files: not configured, product register, no sign-off asked', cfg['errors'])
        put('film.json', {'name': 'film', 'register': 'boardroom', 'glossary': 'terms.json', 'status': 'draft', 'labels': {'synthetic_data': 'All names fictional'}})
        put('qa.json', {'banned_phrases': ['generally available'], 'narration': {'mode': 'locked', 'verbatim_voices': ['P', 'G'], 'require_signoff': 'require',
                                                                                  'budgets': {'stacked_close': 2}, 'keep_sentences': True}})
        cfg = load_config(tmp)
        t(cfg['configured'] and cfg['register'] == 'boardroom' and cfg['mode'] == 'locked' and cfg['require_signoff'] == 'require' and cfg['keep_sentences']
          and cfg['banned_phrases'] == ['generally available'] and cfg['labels'] and any('terms.json' in e and 'not found' in e for e in cfg['errors']),
          'the configuration is read from film.json and qa.json, and a glossary that is named and missing is an error', cfg['errors'])
        put('terms.json', G)
        put('pronunciation.json', P)
        put('claims.json', claims)
        cfg = load_config(tmp, 'showreel')
        t(not cfg['errors'] and cfg['register'] == 'showreel' and cfg['glossary'] == G and cfg['pronunciation'] == P and cfg['claims'] == claims,
          'the glossary film.json names, pronunciation.json and claims.json are loaded; --register overrides film.json')
        put('qa.json', {'narration': {'verbatim_voices': ['P', 'G'], 'require_signoff': 'warn'}})

        # ---- the command line
        def cli(*args):
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(list(args))
            return code, out.getvalue(), err.getvalue()
        code, out, _ = cli('--project', tmp, '--scene', 'film')
        t(code == 0 and '0 fails' in out and 'sign-off: missing' in out and 'cannot hear' in out, 'a clean script: exit 0, and the report says that a clean lint cannot hear', out[-400:])
        code, out, _ = cli(script, '--json', '--scene', 'film')
        t(code == 0 and json.loads(out)['signoff']['state'] == 'missing' and json.loads(out)['register'] == 'boardroom', '--json prints the result; the project is the folder of the script')
        put('vo_script.py', _ST_HONEST.replace('and the district kept its pressure.', 'and the district kept its pressure. No guesswork. Acme Console."}, {"name": "x", "voice": "N", "text": "'
                                               'It is the best console.'))
        code, out, _ = cli('--project', tmp, '--scene', 'film')
        t(code == 1 and 'FAIL' in out and 'slogan' in out and 'absolute' in out, 'findings: exit 1, each with its rule and its phase', out[:600])
        t(cli('--project', tmp, '--scene', 'film', '--register', 'showreel')[0] == 1, 'the best console still fails as a showreel')
        code, out, _ = cli('approve', '--by', 'A. Reviewer', '--project', tmp)
        t(code == 1 and 'NOT SIGNED' in out and not os.path.exists(os.path.join(tmp, 'vo', 'script_approval.json')), 'approve refuses a script with findings and writes nothing')
        put('vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False'))
        code, out, _ = cli('approve', '--by', 'A. Reviewer', '--project', tmp)
        t(code == 0 and 'signed' in out and check_approval(tmp, load_rows(script))[0] == 'signed', 'approve signs a clean script', out)
        t('sign-off: signed' in cli('--project', tmp)[1], 'the next run reports the sign-off')
        code, out, _ = cli('approve', '--by', 'the build agent', '--delegated', '--project', tmp)
        t(code == 0 and json.load(open(os.path.join(tmp, 'vo', 'script_approval.json'), encoding='utf-8'))['mode'] == 'delegated', 'approve --delegated records a delegated run')
        t(cli('approve', '--project', tmp)[0] == 2 and cli('--project', tmp, '--scene', 'nope')[0] == 2 and cli('--project', tmp, '--register', 'cinema')[0] == 2
          and cli('--project', os.path.join(tmp, 'no_such'))[0] == 2 and cli('--frobnicate')[0] == 2 and cli('a.py', 'b.py')[0] == 2,
          'usage errors exit 2: no --by, an unknown scene, an unknown register, no script, an unknown option, two scripts')
        oldp = put('old/vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False'))
        put('scenes/film.html', "<script>const A = wt('pump', 'amber'), B = wt('close', 'planned');</script>")
        put('scenes/shots.js', '')
        os.remove(os.path.join(tmp, 'seams.json'))
        put('vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False').replace('so the console marks it amber.', 'so the console flags it.'))
        code, out, _ = cli('--against', oldp, '--project', tmp)
        t(code == 1 and 'cue_gone' in out and '"amber"' in out and '1 of 11 phases changed' in out, '--against: a revision that drops a cue word exits 1 and names the word', out[:500])
        t(cli('--against', oldp, '--project', tmp, '--scenes-dir', 'nowhere')[0] == 2, '--against with a scenes folder that does not exist is a usage error')
        put('qa.json', {'narration': {'mode': 'locked', 'verbatim_voices': ['P', 'G']}})
        code, out, _ = cli('--project', tmp)
        t(code == 1 and 'cue' in out and 'amber' in out and 'locked mode' in out, 'in locked mode a plain run also checks that every cue word is still in the script', out[:500])
        put('qa.json', {'narration': {'mode': 'locked', 'verbatim_voices': ['P', 'G'], 'waive': [{'rule': 'cue', 'phase': 'pump', 'reason': 'the shot is re-keyed next'},
                                                                                              {'rule': 'length', 'phase': 'close', 'reason': 'kept for the next revision'}]}})
        code, out, _ = cli('--project', tmp)
        t(code == 0 and 'waived: the shot is re-keyed next' in out and 'matches no finding' not in out,
          'that finding can be waived with a reason: it is then a warning, and a waiver for a revision finding is not called unused', out[:700])
        put('qa.json', {'narration': {'mode': 'locked', 'verbatim_voices': ['P', 'G']}})
        put('vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False'))
        t(cli('--against', oldp, '--project', tmp)[0] == 0 and cli('--project', tmp)[0] == 0, 'the script the picture was cut to passes both')
        fr = put('vo_script_fr.py', "SCENES = {'film': {'phases': [{'name': 'a', 'voice': 'N', 'text': 'Neuf pompes. Une carte. Deux equipes.'}]}}\n")
        code, out, _ = cli(fr, '--lang', 'fr')
        t(cli(fr)[0] == 1 and code == 0 and 'does not read as English' in out,
          '--lang names the language of a script too short to tell: the English rules stand down', out[:300])
        put('film.json', {'name': 'film', 'variants': [{'lang': 'fr', 'script': 'vo_script_fr.py', 'output': 'out/film_fr.mp4'}]})
        t(cli(fr)[0] == 0 and cli('--project', tmp)[0] == 0, 'a script that film.json lists as a variant is read in the language of that variant')
        # locked mode: the cue words of the picture are not looked for in a second-language script, and the run says so
        put('vo_script_fr.py', "SCENES = {'film_fr': {'phases': [{'name': 'pump', 'voice': 'N', 'text': 'Prenez la pompe quarante et un.'},\n"
                               "    {'name': 'close', 'voice': 'N', 'text': 'Cette fois, la pompe est reparee.'}]}}\n")
        code, out, _ = cli(fr)
        t(code == 0 and 'second-language script (fr)' in out and 'the picture is keyed to' not in out and 'no vo/script_approval.vo_script_fr.json' in out,
          'locked mode: a script that a film.json variant names is not checked against the cue words, the run says so, and its sign-off is its own file', out[:600])
        put('film.json', {'name': 'film'})
        code, out, _ = cli(fr, '--lang', 'fr')
        t(code == 0 and 'second-language script (fr)' in out and 'the picture is keyed to' not in out, 'and neither is a script given with --lang', out[:600])
        code, out, _ = cli(fr)
        t(code == 1 and 'the picture is keyed to "amber"' in out and 'second-language' not in out,
          'the same script with no language named is checked as the source script is', out[:600])
        put('film.json', {'name': 'film', 'variants': [{'lang': 'fr', 'script': 'vo_script_fr.py'}]})
        with open(os.path.join(tmp, 'vo', 'script_approval.json'), 'rb') as fh:
            source_signoff = fh.read()
        code, out, _ = cli('approve', fr, '--by', 'a fluent reader')
        with open(os.path.join(tmp, 'vo', 'script_approval.json'), 'rb') as fh:
            unchanged = fh.read() == source_signoff
        t(code == 0 and 'signed: vo/script_approval.vo_script_fr.json' in out and unchanged and 'sign-off: signed' in cli(fr)[1],
          'approve <script> signs that script in its own file and leaves vo/script_approval.json as it was', out)
        # a variant may keep its scene in vo_script.py and name that file: the film's own script is still the source script
        put('film.json', {'name': 'film', 'variants': [{'lang': 'fr', 'script': 'vo_script.py'}]})
        put('vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False').replace('so the console marks it amber.', 'so the console flags it.'))
        code, out, _ = cli('--project', tmp)
        put('vo_script.py', _ST_HONEST.replace('"draft": True', '"draft": False'))
        t(code == 1 and 'the picture is keyed to "amber"' in out and 'second-language' not in out and 'does not read as English' not in out,
          'a variant that names vo_script.py as its script does not make the film\'s own script a second-language script: it is read and its cue words are checked as before',
          out[:600])
        put('film.json', {'name': 'film', 'variants': [{'lang': 'fr', 'script': 'vo_script_fr.py'}]})
        put('glossary.json', {'spoken': {'OCR': 'O C R'}})
        put('pronunciation.json', {'voices': {'voice-z': {'say': {'OCR': 'O C R'}}}})
        extra = put('vo_script_extra.py', "VOICES = {'N': ('voice-z', '+0%')}\nSCENES = {'extra': {'phases': [{'name': 'a', 'voice': 'N', 'text': 'The OCR reads the scan.'}]}}\n")
        code = cli(extra)[0]
        os.remove(os.path.join(tmp, 'pronunciation.json'))
        t(code == 0 and cli(extra)[0] == 1, 'a "say" block under a voice id covers the lines of the script in hand, whose own VOICES give the id')
        os.remove(os.path.join(tmp, 'glossary.json'))
        t(not os.path.exists(os.path.join(tmp, '__pycache__')) and not os.path.exists(os.path.join(tmp, 'old', '__pycache__')), 'no run leaves a __pycache__ in the project')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    t(not os.path.exists(tmp), 'the temporary project is deleted')

    # ---- three readings of the number reader, as tools/wording_sheet.py reads them: a possessive, a letter in a name, "pounds"
    nv = lambda s: [x['vals'][-1] if x['vals'] else None for x in find_numbers(s)]
    na = lambda s: [a[0] for a in atomize(s)]
    t(nv("Bay twelve's lights, and twenty-two's a crowd") == [12, 22] and na("twelve's") == na("12's") == ['#12', 's'] and not find_numbers("one's own answer"),
      'the possessive of a spelled number is that number: "twelve\'s" reads as "12\'s" does, and "one\'s" stays a word', nv("Bay twelve's lights, and twenty-two's a crowd"))
    t(nv('Stand 12B, Unit 7M and Level 2K') == [12, 7, 2] and na('Stand 12B') == na('Stand twelve B') == ['stand', '#12', 'b']
      and nv('It cost $12B, 3.5B more, worth 12B, at Stand 12k') == [12e9, 3.5e9, 12e9, 12000] and nv('Stand\n12B, Stand 12B plus 14B') == [12e9, 12, 14e9],
      'after a place or asset label a capital B, M, K or T is the letter of a name; with a currency sign, a decimal point or no label it is a scale',
      nv('Stand 12B, Unit 7M and Level 2K'))
    t(nv('Stands 12B and 14B, Gates 3A, 4B and 5M, Bays 7K to 9K') == [12, 14, 3, 4, 5, 7, 9] and nv('Stand 12B or 14B') == [12, 14]
      and na('Stands 12B and 14B') == na('Stands twelve B and fourteen B') == ['stands', '#12', 'b', 'and', '#14', 'b']
      and nv('Units 7M') == [7e6] and nv('Stand 12B and $14B, then 3.5B') == [12, 14e9, 3.5e9] and nv('Stands 12B; 14B, worth 12B and 14B') == [12e9, 14e9, 12e9, 14e9],
      'a label, in the singular or the plural, opens a list of names joined by commas, "and", "or" or "to"; one figure after a plural, a currency sign, '
      'a decimal point or no list keeps the scale', nv('Stands 12B and 14B, Gates 3A, 4B and 5M, Bays 7K to 9K'))
    t(na('forty pounds a month') == na(chr(0xa3) + '40 a month') == ['#40', 'a', 'month'] and na('forty kilos a month') == ['#40', 'kilos', 'a', 'month'],
      '"pounds" is read like "dollars" and "euros": the word and the sign are dropped, another unit stays', na('forty pounds a month'))

    # ---- this file reads figures, absolutes and claims the way tools/wording_sheet.py does
    ws_path = next((p for p in (os.path.join(HERE, 'film', 'tools', 'wording_sheet.py'), os.path.join(HERE, 'tools', 'wording_sheet.py')) if os.path.exists(p)), None)
    if ws_path is None:
        print('  note  tools/wording_sheet.py is not beside this file: the agreement of the two readers was not checked here')
    else:
        keep = sys.dont_write_bytecode
        sys.dont_write_bytecode = True
        try:
            spec = importlib.util.spec_from_file_location('_wording_sheet_for_narration_lint', ws_path)
            WS = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(WS)
        finally:
            sys.dont_write_bytecode = keep
        lines = ['Seven of the thirty pumps ran hot, and one hundred and seven homes lost pressure for 1:04.',
                 'The plan was ready in forty seconds, about 3.2M litres and $2k later, at station zero nine.',
                 'It is the first platform to do it, the only one, and the fastest; every pump, all nine of them, always.',
                 'No one counted them one by one; a third of the orders came twice, in the forty-second minute.',
                 'Three point two million, 15.2 %, B2B, v2, 10x, twenty-three, a hundred and five, 1,284 orders.',
                 'At best it is best practice: instantly, in real time, within seconds, one hundred percent, 100% sure.',
                 "What do I check first? It only reads. Only Acme does this. The world's first, first of its kind.",
                 'Pump zero nine, zero point seven one, zero copies; all week, at all, the most recent, the most advanced.',
                 'Acme Data Cloud runs the S Q L: seventy seconds, 70 s, a dozen crews, thousands of rows, half the time.',
                 'A three hundred and fifth run, eight eighty, six forty-two, twenty twenty-six, and one better one.']
        doc = {'claims': [{'phrase': 'It is the first platform to do it', 'source': 'a public register, read in March'},
                          {'phrase': 'every pump, all nine of them', 'source': ''}],
               'values': {'ready': {'value': 40, 'unit': 's', 'runs': 3, 'range': [38, 47]}, 'homes': 107},
               'numbers': [{'text': '1,284 orders', 'file': 'runs/a.txt', 'line': 1, 'contains': '1284'}, {'text': '70 s', 'file': 'runs/a.txt', 'line': 2, 'contains': '70'}],
               'words': [{'text': 'within seconds', 'source': 'the recorded run'}, {'text': 'always'}], 'not_claims': ['one by one', 'forty-second minute']}
        gl = {'terms': [{'name': 'Acme Instant Pay', 'short': 'Instant Pay'}], 'spoken': {'B2B': 'B two B'}}
        lab = {'synthetic_data': 'All names fictional', 'rebuilt_interface': False}
        lines += ['Demand rose two hundred percent, then three hundred per cent; the answer is a hundred percent sure.',
                  'Nobody reads the log by hand, nothing is lost, and every order is always checked.']
        doc['words'].append({'text': 'Nobody reads the log by hand', 'source': 'the operations lead'})
        lines += ["Bay twelve's lights stay on, twenty-two's a crowd, and one's own nine's are off.",
                  'The truck waits at Stand 12B and Unit 7M; the fund holds $12B, 3.5B more, and Level 2k.',
                  'Stands 12B and 14B are closed, Gates 3A, 4B and 5M are open, and Units 7M ship from Bays 7K to 9K or Stand 12B and $14B.',
                  'It costs forty pounds a month, %s40 a month, 12 dollars and 9 euros.' % chr(0xa3)]      # with a pound sign
        doc['numbers'].append({'text': 'forty pounds a month', 'file': 'runs/a.txt', 'line': 3, 'contains': '40'})
        doc['not_claims'] += ['Stand 12B', "Bay twelve's lights"]
        same = WS.ABSOLUTES == ABSOLUTES and WS.ABSOLUTE_IDIOMS == ABSOLUTE_IDIOMS and getattr(WS, 'SWEEPING', None) == SWEEPING
        ws_extra = getattr(WS, '_sweeping_extra', lambda text, cv: [])       # an older copy of the tool shows as a difference, not a crash
        diff = []
        L1, L2 = build_ledger(doc, gl, lab), WS.build_ledger(doc, gl, lab)
        seen = lambda xs: [(x['raw'], x.get('kind'), (x['by'] or {}).get('label'), (x['weak'] or {}).get('label')) for x in xs]
        for ln in lines:
            a = [(x['s'], x['e'], x['vals'], x['kind'], x['step']) for x in find_numbers(ln)]
            b = [(x['s'], x['e'], x['vals'], x['kind'], x['step']) for x in WS.find_numbers(ln)]
            c = [(x['s'], x['e'], x['word'], x.get('kind')) for x in find_absolutes(ln)]
            d = [(x['s'], x['e'], x['word'], x.get('kind')) for x in WS.find_absolutes(ln)]
            c1, c2 = cover(ln, L1), WS.cover(ln, L2)
            e = [(x['raw'], (x['by'] or {}).get('label')) for x in c1['toks']] + seen(c1['abs']) + seen(_sweeping_extra(ln, c1))
            f = [(x['raw'], (x['by'] or {}).get('label')) for x in c2['toks']] + seen(c2['abs']) + seen(ws_extra(ln, c2))
            if a != b or c != d or e != f or atomize(ln) != WS.atomize(ln):
                diff.append(ln)
        t(same and not diff, 'figures, absolute words, their two kinds and the claims lookup are read exactly as tools/wording_sheet.py reads them, on %d lines' % len(lines),
          diff or 'the word lists differ')
        if hasattr(WS, 'sweeping_mode'):
            blocks = [{}, {'absolutes': {}}, {'absolutes': 'fail'}] + [{'absolutes': {'sweeping': v}} for v in ('fail', 'Fail', ' FAIL ', 'warn', 'Warn', 'error', True, None)]
            ours = [load_config(os.path.join(HERE, 'no-such-project'), None, {}, q)['sweeping'] for q in blocks]
            t(ours == [WS.sweeping_mode(q)[0] for q in blocks], 'qa.json "absolutes" switches the sweeping words to fail here exactly when it does in tools/wording_sheet.py',
              (ours, [WS.sweeping_mode(q)[0] for q in blocks]))
        if hasattr(WS, '_JS_TRIM'):
            t(WS._JS_TRIM == _JS_TRIM, 'the status of the film is trimmed of the same characters here and in tools/wording_sheet.py')
    print('\nnarration_lint.py selftest: %s  (%d checks, %.1f s)' % ('PASS' if state['ok'] else 'FAIL', state['n'], time.time() - t0))
    return 0 if state['ok'] else 1


def selftest():
    """Every rule on a line that must trigger it and a line that must not, the sign-off, locked mode, the cue reader
    and the command line, on fictional lines in a temporary folder. No speech, no network. -> 0 or 1."""
    return _selftest()


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
