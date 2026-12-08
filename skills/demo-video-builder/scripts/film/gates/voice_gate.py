# -*- coding: utf-8 -*-
"""voice_gate.py - the finished film is transcribed and held against the script.  (qa_film.py plug-in, v5.3)

The other audio gates measure levels. None of them knows what the voice said: a take that reads "three" as "free", a
name read with the wrong vowel and a master mixed with an older narration pass all of them. These two rows transcribe
the audio of the finished film with a local speech recogniser and compare what was heard with vo_script.py, word by
word, on the film clock.

  voice heard    the script's words against the heard words.
                   per phase   a match under 0.75 fails (`per_phase`). A line is not failed on one or two differing
                               words: it fails when three or more differ, or when nothing was heard in its window.
                   overall     a match under 0.90 fails (`overall`).
                   figures     a figure of the script that was not heard as written fails. So does a figure that was
                               heard where the script has none, unless it sits in a wordless stretch.
                   names       a glossary name (terms: name, short, say), a glossary `spoken` abbreviation or a
                               pronunciation.json spelling that was not heard as written fails.
                 Match = (script words heard as written + heard words that are in the script) / (script words + heard
                 words). It falls when words are missing and when words are heard that the script does not have.
                 Words the recogniser wrote into silence (see `silence` below) are not heard words: they are left
                 out of the match of the film and of every line.
                 Every difference is listed with its film time: that list is the "worth your ear" list of the delivery
                 notes. Up to five words heard in a wordless stretch of a second or more are a `warn:`, not a failure:
                 a recogniser can invent a word or two. Six or more are treated as a sentence, and fail where the
                 film sounds, until a person has listened there and an `accept` row records what the recogniser wrote.
                 The narration track's transcript is a second witness: a difference in the film that the same model
                 hears as written on the track is marked so in that list and in the report. The verdict is the same.
                 Four things were added after a calibration on finished films (references/voice-check.md):
                   silence     before words heard where the script has none can fail, the film's level under them is
                               read. Words that sit in silence (35 dB under the film's own speech level) are a
                               `warn:`: the recogniser wrote them, nobody spoke them. They count neither as heard
                               words of the film nor against a line. The level is read as well for the few words of
                               a wordless stretch before the film fails on its overall match: over sound they count.
                   heard end   a wordless stretch is counted from the heard end of the scripted word before it and to
                               the heard start of the one after it, not from a word mark plus a fixed length. It
                               has to be wordless in the script too: a second of speech between two words that the
                               script puts side by side belongs to the line. Up to five words that run straight on
                               from the word before are in the stretch only when the film is silent under them:
                               over sound the voice went on speaking, and they are words of the line (they count
                               against it, and a figure among them fails).
                   re-read     before a phase fails on missing words, its own window is transcribed once more on its
                               own, and the better of the two readings counts. A figure or a name that the first
                               reading heard another way stays in the list of places worth an ear.
                   model size  a finding fails only with a model of the small size or larger. With a tiny or a base
                               model the same findings are a `warn:` (`trust_model` makes them fail).
  voice sync     the median of (heard word time - scripted word time) over the words that matched: every equal word and
                 the first word of every reconciled stretch. A recogniser has a lag of its own: three local models read
                 narration that sat exactly on its word times between 112 ms early and 131 ms late, each model its own
                 figure. So the film is not held to the bare median. The same narration is transcribed on its own track,
                 vo_<name>.mp3, the file the word times were written with; what the recogniser reads off them there is
                 its lag, and the film's offset is what is left, word by word. That offset fails over 50 ms either way
                 (`offset_ms`): every cut, highlight and caption keyed to a word is that far off its word. A track that
                 itself reads more than 250 ms off its word times fails: the timing files are not from that track.
                 Without the track (or when the track itself is checked) the bare median is held to 250 ms and the row
                 says that the 50 ms limit was not applied. A phase that sits more than three times the limit (at least
                 150 ms, at least six words) off the rest of the film is a `warn:`. The phase starts are narration
                 times; `lead_s` is the film time at which the narration clock starts (0 by default). An offset of
                 more than 250 ms that is about the same in every phase is reported as a likely lead-in, with the key.

What "heard as written" means. Both sides are read by tools/wording_sheet.py (find_numbers, atomize), the reader the
claims rows use, so "forty-one", "41" and "41 %" are one figure on both sides. That reader leaves out a currency sign
and the word that says it (a dollar, euro or pound sign; "dollars", "euros", "pounds"), so a pound sign in front of 40
and "forty pounds" are one figure, and the currency itself is not compared. On top of that reading:
  - digits said one by one or in groups join:  "six eighteen" = 618, "zero four" = 04, "nine thirty" = 9:30 = 9.30
  - a number word and its homophone are one sound:  four / for, two / to / too, one / won, eight / ate
  - "a hundred" = 100, "1st" = first, and "forty-second" = 42nd = 40-second (they sound the same)
  - the ordinal of a hundred, a thousand or a million is the figure:  "hundredth" = 100th, "two hundredth" = 200th,
    "five thousandth" = 5,000th, "fifty millionth" = 50 millionth (a figure, so one that is misheard fails)
  - an amount said in two parts is one figure:  "five dollars and fifty cents" = $5.50, "five dollars and five
    cents" = $5.05 (dollars, euros or pounds, then cents or pence)
  - "thirty to sixty" = 30-60, "the nineties" = the 90s
  - the plural of a spelled number is the figure plus s:  "twelves" = 12s (the reader itself reads the possessive: "twelve's" = 12's)
  - a tens figure and a digit sound after it are one number:  "20 to" = "twenty to" = twenty-two
  - an ordinal is a day of the month beside a month:  "the fourteenth of March" = "14 March"
  - a decimal that starts "0.0" is the digits said one by one:  "0.09" = "zero nine"
  - British and American spellings are one word:  colour / color, organisations / organizations, centre / center
  - an accent is not a difference:  "caf\u00e9" = "cafe"
  - compounds and letter-spaced abbreviations join:  "check-in" = "check in", "S Q L" = SQL
  - a name is heard in any of its listed forms; a recogniser spelling listed in `accept` counts as the script wording
"Three" heard as "free", "fifteen" as "50" and "Acme Data Cloud" as "Acme Data Crowd" are differences, and they fail.
The number words, the homophones and the spellings are English; with another `language` the words are compared as
they are written and figures are read from digits. `language` takes "en", a tag such as "en-GB" (its first part goes
to the recogniser) or "auto" (the recogniser decides, and its answer selects the reading).

The recogniser. The rows run when qa.json has a "voice_check" block, the speech-recognition package (faster-whisper) is
installed and a local model folder is configured: `voice_check.model`, else the environment variable
FDE_WHISPER_MODEL_PATH. A model is never downloaded: the path must be a folder that holds model.bin (the folder of a
model cache with one snapshot inside is accepted). Without the package or without a path both rows pass with
`warn: not run`. A configured path that is not a model folder fails. So does a glossary.json or a pronunciation.json
that is there and cannot be read, and a glossary that film.json names and that is not there: the names could not be
held. The transcripts are kept in out/qa/voice_heard.json (the film, with the second readings of single phases) and
out/qa/voice_heard_track.json (the narration track) and reused while the file, the model, the language and the
speech-filter setting are the same. The size of the model is read from the model folder (model_size()).

qa.json (defaults; `"voice_check": false` switches both rows off; no block = 'not configured - skipped'):
    "voice_check": {"model": "", "per_phase": 0.75, "overall": 0.90, "offset_ms": 50, "language": "en", "beam": 5,
                    "lead_s": 0, "speech_filter": false, "trust_model": false,
                    "accept": [["Acme", "Akmi", "listened on 7 May: the name is clear"],
                               ["", "Thank you for watching.", "listened on 7 May: music only at 1:04"]]}
An `accept` row is [script wording, the recogniser's spelling, reason]: a person listened and the voice is right. Write
the words that differ; a row for one word of a name covers every glossary name that holds the word. A row whose script
wording is "" names words the recogniser writes where nobody speaks. `lead_s` is the film time at which the narration
clock starts. `speech_filter` switches the recogniser's own speech filter on (off by default). `trust_model` lets a
tiny or a base model fail the row.
Reads: vo_script.py (ctx['phases'] when the caller passes it), vo/<name>_phases.json, vo/<name>_words.json,
vo_<name>.mp3 (the narration track, for the sync row and as a second witness of the words), glossary.json (film.json
"glossary"), pronunciation.json, and the sound of the film once more when a level has to be read.
The word times are the voice's own tokens: ctx['spoken'] when the caller passes it, else ctx['words']. On a
second-language run of qa_film.py (--variant) ctx['words'] are the source words on the variant's clock, so only
ctx['spoken'] is read there, beside the variant's script; the language is the one that the "voice_check" block
under qa.json "variants": {"<lang>": {...}} names.
Writes: out/qa/voice_check.json (every phase, every difference, the offsets, the lexicon spellings the film used, the
sha256 of the audio that was checked) and out/qa/voice_check.txt (the paragraph and the list for the delivery notes).

    python gates/voice_gate.py --selftest [--model DIR]     synthetic projects and a test double for the recogniser;
                                                            with --model, one pass through the real recogniser too
    python gates/voice_gate.py <project> [audio] [--model DIR] [--language en] [--phases] [--fresh] [--json]
                                                            both rows on a project. `audio` is the film by default;
                                                            name vo_<name>.mp3 to check the narration before a render
    python gates/voice_gate.py <project> --scene audition --phases [--model DIR]
                                                            another scene of vo_script.py against its own track
                                                            vo_<scene>.mp3: how a spelling is tested for the lexicon
    --phases lists what was heard for each phase; --fresh transcribes again
    exit 0 pass, 1 findings, 2 usage
"""
import array
import bisect
import contextlib
import difflib
import gc
import glob
import hashlib
import importlib
import importlib.util
import json
import math
import operator
import os
import re
import statistics
import subprocess
import sys
import tempfile
import unicodedata
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
GATE_NAMES = ['voice heard', 'voice sync']
DEFAULTS = {'model': '', 'per_phase': 0.75, 'overall': 0.90, 'offset_ms': 50.0, 'language': 'en', 'beam': 5, 'accept': [],
            'lead_s': 0.0, 'speech_filter': False, 'trust_model': False}
MODEL_ENV = 'FDE_WHISPER_MODEL_PATH'
SLIPS = 3                                 # a line is not failed on fewer differing words than this
GAP_S, GAP_EDGE = 1.0, 0.15               # a wordless stretch: this long, and the heard words this far inside it (the
                                          # margin applies to an edge taken from the script; a heard edge needs none)
GAP_WORDS = 6                             # this many words heard in one wordless stretch are a sentence, not a slip
PHASE_PAD = 0.25                          # a phase window is read this much wider when asking whether anything was heard
PHASE_X, PHASE_MS, PHASE_WORDS = 3.0, 150.0, 6      # one phase off the rest of the film: a warn: past max(3 x limit, 150 ms)
LAG_MS = 250.0                            # a recogniser's own lag stays inside this: three local models read narration that
                                          # was on its word times between 112 ms early and 131 ms late (references/voice-check.md)
WIN_S, LEVEL_RATE = 0.02, 8000            # the film's level is read in windows of 20 ms, on mono sound at 8 kHz
SILENT_DBFS = -120.0                      # the level written for digital silence, and for any time after the file ends
SILENCE_DB = 35.0                         # a window this far under the film's own speech level is silence. Measured on four
                                          # finished films: digital silence sat 98 dB under the speech level and a music bed 1
                                          # to 16 dB under it. audio/sound_sheet.py uses the same 35 dB to tell a voice window.
SILENCE_AFTER_S = 0.5                     # the silence has to last this long after the words: a recogniser times the first
                                          # word of a line early (0.14 s before its sound in one measured case), and a word
                                          # that is followed by its own sound was spoken
TAIL_S = 0.4                              # words that follow a scripted word directly may start on that word's tail: a
                                          # recogniser ends the last word of a line early (up to 0.34 s on 60 line ends read
                                          # by a small model). This much sound at their start is not counted, when the last
                                          # of the words starts after that sound has ended: a recogniser that goes on writing
                                          # ends up in silence. One word that lies on sound was spoken, tail or not
REREAD_MAX = 6                            # at most this many phases are transcribed a second time in one run
SIZES = ('tiny', 'base', 'small', 'medium', 'large')
DECIDES = 'small'                         # a model of this size or larger fails the row; a smaller one lists and warns
SKIP = 'not configured - skipped ("voice_check" in qa.json switches it on)'
HINT = ('listen at those times; re-voice the line with a spelling that reads right (pronunciation.json), put another word '
        'first, or record the recogniser\'s spelling in qa.json voice_check.accept with the reason')
HINT_SYNC = ('regenerate the narration timing from the take that is in the film, or rebuild the film from the current '
             'narration; an offset that is the same on every word is a delay in the mix or the mux')
HINT_TRACK = 'run the narration generator again so that the track, vo/<name>_phases.json and vo/<name>_words.json are from one run'

SUFFIX = ('st', 'nd', 'rd', 'th')
ORDINAL = dict(enumerate('first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth '
                         'fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth'.split(), 1))
ORDINAL.update({20: 'twentieth', 30: 'thirtieth', 40: 'fortieth', 50: 'fiftieth', 60: 'sixtieth', 70: 'seventieth',
                80: 'eightieth', 90: 'ninetieth'})
ARTICLE_SCALES = ('hundred', 'thousand', 'million', 'billion', 'trillion', 'dozen')     # "a hundred" is one number
DECADES = {'twent': 20, 'thirt': 30, 'fort': 40, 'fift': 50, 'sixt': 60, 'sevent': 70, 'eight': 80, 'ninet': 90}
DECADE = re.compile(r'(%s)ies' % '|'.join(DECADES))
SOUND = {'one': '1', 'won': '1', 'two': '2', 'to': '2', 'too': '2', 'four': '4', 'for': '4', 'fore': '4',
         'eight': '8', 'ate': '8', 'oh': '0'}                                            # words that sound like a digit
ORDINAL_DAY = {w: n for n, w in ORDINAL.items()}                 # "fourteenth" -> 14: a day of the month beside a month
_ORDINAL_END = re.compile(r'(?:%s)$|\d(?:st|nd|rd|th)$' % '|'.join(sorted(ORDINAL_DAY, key=len, reverse=True)))
MONTHS = 'january february march april may june july august september october november december'
_MONTH_AFTER = re.compile(r'(?:st|nd|rd|th)?,?\s+(?:of\s+)?(?:%s)\b' % MONTHS.replace(' ', '|'), re.I)
_MONTH_BEFORE = re.compile(r'\b(?:%s),?\s+(?:the\s+)?$' % MONTHS.replace(' ', '|'), re.I)
# the plural of a spelled number, as fold() leaves it: "twelves" is 12 and an s (tools/wording_sheet.py reads the possessive
# "twelve's" itself). "one's" is a pronoun and stays a word; "twenties" is a decade and is read below; "tens" and "hundreds"
# have no single value.
_SPELLED = ('two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen '
            'eighteen nineteen').split()
NUMBER_S = dict([(w + 's', n) for n, w in enumerate(_SPELLED, 2)] + [('sixes', 6)]
                + [(w + 's', 10 * n) for n, w in enumerate('twenty thirty forty fifty sixty seventy eighty ninety'.split(), 2)])
_TENS_WORD = re.compile(r'(?:twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)$', re.I)
TENS = (20.0, 30.0, 40.0, 50.0, 60.0, 70.0, 80.0, 90.0)
# the ordinals of the scales, which tools/wording_sheet.py does not read (its ordinals end at "ninetieth"): a recogniser
# writes "100th", "200th", "5,000th" and "50 millionth" for them
ORD_SCALE = {'hundredth': 100, 'thousandth': 1000, 'millionth': 1000000}
CENT_WORDS = ('cents', 'cent', 'pence')                          # "five dollars and fifty cents": the recogniser writes $5.50
_CUR_GAP = re.compile(r'\s+(?:dollars?|euros?|pounds?)(?:\s+and)?\s+', re.I)     # what stands between the two figures of such an amount
POUND = chr(0xa3)                                                # the pound sign (the selftest writes it); the reader drops it with "pounds"

# one spelling for the words British and American English write differently (the recogniser writes the American one)
_PAIRS = dict(p.split('>') for p in (
    'tyre>tire tyres>tires grey>gray greys>grays licence>license licences>licenses practise>practice practised>practiced '
    'practising>practicing defence>defense defences>defenses offence>offense offences>offenses pretence>pretense '
    'programme>program programmes>programs aluminium>aluminum aeroplane>airplane aeroplanes>airplanes cheque>check '
    'cheques>checks plough>plow sceptical>skeptical sceptic>skeptic kerb>curb draught>draft mould>mold ageing>aging '
    'judgement>judgment acknowledgement>acknowledgment fulfil>fulfill fulfils>fulfills fulfilment>fulfillment '
    'skilful>skillful wilful>willful enrol>enroll enrols>enrolls enrolment>enrollment instalment>installment '
    'instalments>installments artefact>artifact artefacts>artifacts cosy>cozy manoeuvre>maneuver manoeuvres>maneuvers '
    'jewellery>jewelry storey>story storeys>stories okay>ok towards>toward afterwards>afterward backwards>backward '
    'forwards>forward upwards>upward downwards>downward onwards>onward learnt>learned spelt>spelled burnt>burned '
    'dreamt>dreamed leant>leaned maths>math speciality>specialty enquiry>inquiry enquiries>inquiries enquire>inquire '
    'disc>disk discs>disks').split())
_RE_WORDS = re.compile(r'^(cent|met|lit|theat|fib|calib|kilomet|centimet|millimet|nanomet|lust|somb|spect|sab|meag)re(s|d)?$')
_LL_WORDS = re.compile(r'^(travel|model|label|cancel|signal|fuel|level|channel|total|dial|panel|tunnel|marvel|counsel|equal|'
                       r'initial|rival|shovel|towel|pedal|quarrel|funnel|barrel|libel|swivel|duel|revel)l(ed|ing|er|ers|or|ors|ous)$')
_ISE = re.compile(r'is(e|es|ed|er|ers|ing|ation|ations)$')
_YSE = re.compile(r'ys(e|es|ed|er|ers|ing)$')
_OUR = re.compile(r'(?<=[a-z]{3})our(?=(?:s|ed|ing|ful|less|ite|ites|able|ably|hood|hoods|al|ally|er|ers|ly|y)?$)')
_OGUE = re.compile(r'(?<=[a-z]{3})ogu(e|es|ed|ing)$')


def fold(word):
    """One spelling for a lower-case word, so that "organisations" and "organizations" compare equal. Apostrophes go
    ("it's" and "its" sound the same) and so do accents (a recogniser writes "cafe" for "caf\u00e9" as often as not).
    The rules are applied to both sides, so a rule that also bends a word neither side spells differently ("promise")
    changes nothing."""
    w = word.replace("'", '').replace('\u2019', '')
    if not w.isascii():
        w = ''.join(c for c in unicodedata.normalize('NFKD', w) if not unicodedata.combining(c))
    if w in _PAIRS:
        return _PAIRS[w]
    if len(w) < 5:
        return w
    m = _RE_WORDS.match(w)
    if m:
        return m.group(1) + 'er' + {'s': 's', 'd': 'ed', None: ''}[m.group(2)]
    m = _LL_WORDS.match(w)
    if m:
        return m.group(1) + m.group(2)
    w = _ISE.sub(r'iz\1', w)
    w = _YSE.sub(r'yz\1', w)
    w = _OUR.sub('or', w)
    return _OGUE.sub(lambda g: 'og' + {'e': '', 'es': 's', 'ed': 'ed', 'ing': 'ing'}[g.group(1)], w)


def _num(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def fmt_num(v):
    """One spelling for a value: '40' for forty and 40.0, '3.5' for three point five."""
    return str(int(v)) if v == int(v) and abs(v) < 1e15 else ('%.6f' % v).rstrip('0').rstrip('.')


def clock(t):
    return '?' if t is None else '%d:%02d' % (int(t) // 60, int(t) % 60)


def signed(ms):
    """A number of milliseconds with its sign: '+12', '-4', and '+0' for anything that rounds to nothing."""
    return '%+d' % int(round(ms))


def _tool(project):
    """tools/wording_sheet.py beside this gate, or the project's copy: the reader of figures the claims rows use."""
    for d in (os.path.join(HERE, '..', 'tools'), os.path.join(project, 'tools')):
        d = os.path.normpath(d)
        if os.path.exists(os.path.join(d, 'wording_sheet.py')):
            if d not in sys.path:
                sys.path.insert(0, d)
            return importlib.import_module('wording_sheet')
    raise ImportError('tools/wording_sheet.py not found')


def _json(path):
    try:
        with open(path, encoding='utf-8-sig') as fh:             # a file saved with a byte-order mark is still the file
            return json.load(fh)
    except (OSError, ValueError):
        return None


def names_file(project, rel, named):
    """(document or None, problem or None): glossary.json or pronunciation.json. A file that is not there is no problem
    unless film.json names it. A file that is there and is not a JSON object is one: the names in it could not be
    held, and a row that passed without them would say more than it measured."""
    path = os.path.join(project, rel)
    if not os.path.exists(path):
        return None, ('the glossary %s that film.json names' % rel) if named else None
    doc = _json(path)
    if not isinstance(doc, dict):
        return None, 'a readable %s (the file is there and is not a JSON object, so its names cannot be held)' % rel
    return doc, None


# ---------------------------------------------------------------- configuration
def settings(ctx):
    """('absent' | 'off' | 'on', cfg): the rows run only when qa.json holds a "voice_check" block."""
    qa = ctx.get('qa') or {}
    if 'voice_check' not in qa:
        return 'absent', dict(DEFAULTS)
    v = qa['voice_check']
    if v is False or v is None:
        return 'off', dict(DEFAULTS)
    cfg = dict(DEFAULTS)
    if isinstance(v, dict):
        cfg.update(v)
    return 'on', cfg


def bad_config(cfg):
    """A sentence naming the first value of the block that cannot be used, or None."""
    for k in ('per_phase', 'overall'):
        if not _num(cfg.get(k)) or not 0.0 <= cfg[k] <= 1.0:
            return 'qa.json voice_check.%s must be a number from 0 to 1' % k
    if not _num(cfg.get('offset_ms')) or cfg['offset_ms'] < 0:
        return 'qa.json voice_check.offset_ms must be a number of milliseconds, 0 or more'
    if not _num(cfg.get('beam')) or int(cfg['beam']) < 1:
        return 'qa.json voice_check.beam must be a whole number, 1 or more'
    if not isinstance(cfg.get('language'), str) or not re.fullmatch(r'(?i)auto|[a-z]{2,3}(?:[-_][a-z0-9]+)*', cfg['language'].strip()):
        return 'qa.json voice_check.language must be a language code such as "en" or "en-GB", or "auto"'
    if cfg.get('model') is not None and not isinstance(cfg.get('model'), str):
        return 'qa.json voice_check.model must be the path of a local model folder'
    if not _num(cfg.get('lead_s')) or cfg['lead_s'] < 0:
        return 'qa.json voice_check.lead_s must be a number of seconds, 0 or more: the film time at which the narration clock starts'
    for k in ('speech_filter', 'trust_model'):
        if not isinstance(cfg.get(k), bool):
            return 'qa.json voice_check.%s must be true or false' % k
    rows = cfg.get('accept')
    if rows is not None and not (isinstance(rows, (list, tuple)) and all(
            isinstance(r, (list, tuple)) and len(r) >= 2 and isinstance(r[0], str) and isinstance(r[1], str) and r[1].strip() for r in rows)):
        return ('qa.json voice_check.accept: each row is ["script wording", "what the recogniser writes", "reason"]; the script '
                'wording is "" for words the recogniser writes where nobody speaks')
    return None


def engine_language(language):
    """The code the recogniser takes: the first part of the tag ("en-GB" -> "en"); None for "auto" (it decides)."""
    code = re.split(r'[-_]', language.strip().lower())[0]
    return None if code == 'auto' else code


def model_dir(cfg, project):
    """(folder or None, label or reason, configured): the local model folder. `configured` says a path was given, so
    a folder that is not there is a missing input and not an idle gate. Nothing is ever downloaded."""
    own = isinstance(cfg.get('model'), str) and cfg['model'].strip()
    raw = cfg['model'].strip() if own else (os.environ.get(MODEL_ENV) or '').strip()
    if not raw:
        return None, 'no local model path (qa.json voice_check.model, or the environment variable %s); a model is never downloaded' % MODEL_ENV, False
    path = os.path.expanduser(raw)
    if not os.path.isabs(path):
        path = os.path.join(project, path)
    if not os.path.isfile(os.path.join(path, 'model.bin')):
        snaps = sorted(glob.glob(os.path.join(glob.escape(os.path.join(path, 'snapshots')), '*', 'model.bin')))
        path = os.path.dirname(snaps[0]) if len(snaps) == 1 else None
    if path is None:
        return None, '%s names a path that is not a local model folder (no model.bin in it)' % ('qa.json voice_check.model' if own else MODEL_ENV), True
    return path, model_label(path), True


def model_label(path):
    """A short name for a model folder that carries no user path: the folder's own name, or the cache entry's."""
    parts = os.path.normpath(path).replace('\\', '/').split('/')
    if len(parts) >= 3 and parts[-2] == 'snapshots':
        return parts[-3].replace('models--', '').replace('--', '/')
    return parts[-1]


def model_size(path, label=''):
    """(size, how): 'tiny' | 'base' | 'small' | 'medium' | 'large', and what told it; (None, None) when nothing does.
    The speech-recognition package does not say what size a loaded model is. The model says it itself: its config.json
    lists the decoder layers its word timing reads (`alignment_heads`), and the deepest of them tells a tiny model (4
    layers) and a base model (6) from a small one (12) or a larger one. A model with a short decoder whose folder is
    named for a larger size (a distilled or a turbo model keeps the large encoder) is taken at its name. Without that
    list the folder's name decides. `path` is the model folder or None; `label` is its short name."""
    named = None
    for w in re.findall(r'[a-z]+', (label or '').lower()):       # the last size word: the model's name stands last in a label
        named = w if w in SIZES else 'large' if w == 'turbo' else named
    doc = _json(os.path.join(path, 'config.json')) if path else None
    heads = doc.get('alignment_heads') if isinstance(doc, dict) else None
    layers = [h[0] for h in heads if isinstance(h, (list, tuple)) and h and _num(h[0])] if isinstance(heads, list) else []
    if layers:
        deep = int(max(layers)) + 1
        if deep > 6:
            return ('small' if deep <= 12 else 'medium' if deep <= 24 else 'large'), 'its alignment heads'
        if named in (None, 'tiny', 'base'):
            return ('tiny' if deep <= 4 else 'base'), 'its alignment heads'
    return named, ("its folder's name" if named else None)


def decides(size, cfg):
    """Does a model of this size fail the row? One of the small size or larger does, and so does one whose size is
    not known. A tiny or a base model lists what it finds and warns, unless qa.json says "trust_model": true."""
    return bool(cfg.get('trust_model')) or size not in SIZES or SIZES.index(size) >= SIZES.index(DECIDES)


# ---------------------------------------------------------------- the recogniser
def have_engine():
    try:
        return importlib.util.find_spec('faster_whisper') is not None
    except (ImportError, ValueError):
        return False


def load_engine(path):
    """The recogniser on a local model folder, on the CPU. `local_files_only` keeps the package off the network."""
    from faster_whisper import WhisperModel
    return WhisperModel(path, device='cpu', compute_type='int8', local_files_only=True)


def words_of(segments):
    """[[word as the engine wrote it, start, end, probability]] from the engine's segments."""
    out = []
    for seg in segments:
        for w in getattr(seg, 'words', None) or []:
            text = str(getattr(w, 'word', '') or '')
            if text.strip():
                out.append([text, round(float(w.start), 3), round(float(w.end), 3), round(float(getattr(w, 'probability', 0.0) or 0.0), 3)])
    return out


def engine_args(language, beam, speech_filter=False):
    """What every call of the recogniser is made with. Its own speech filter is off unless qa.json asks for it: the
    argument is left out then, so the call is the one the measurements in the reference were made with."""
    args = {'language': engine_language(language), 'word_timestamps': True, 'beam_size': int(beam)}
    if speech_filter:
        args['vad_filter'] = True
    return args


def transcribe(wav, model, language, beam, speech_filter=False):
    """(words, language): the words of an audio file and the language the recogniser read it in. The model is loaded
    for this one call and let go again: the other gates of a QA run should not have to share the machine's memory
    with it."""
    engine = load_engine(model)
    try:
        segments, info = engine.transcribe(wav, **engine_args(language, beam, speech_filter))
        words = words_of(segments)                               # the segments are produced as they are read: read them all here
        return words, str(getattr(info, 'language', None) or engine_language(language) or '')
    finally:
        del engine
        gc.collect()


def cut_wav(src, dest, t0, t1):
    """The stretch t0..t1 of a PCM file as a file of its own: what a second reading of one phase is made from."""
    with contextlib.closing(wave.open(src, 'rb')) as r:
        rate, total = r.getframerate(), r.getnframes()
        a = min(total, max(0, int(round(t0 * rate))))
        r.setpos(a)
        frames = r.readframes(max(0, min(total - a, int(round((t1 - t0) * rate)))))
        shape = (r.getnchannels(), r.getsampwidth(), rate)
    with contextlib.closing(wave.open(dest, 'wb')) as w:
        w.setnchannels(shape[0])
        w.setsampwidth(shape[1])
        w.setframerate(shape[2])
        w.writeframes(frames)
    return dest


def transcribe_windows(film, model, language, beam, speech_filter, parts):
    """{name: words on the film clock}: each stretch (name, t0, t1) of the film transcribed on its own. The model is
    loaded once for all of them."""
    out = {}
    with tempfile.TemporaryDirectory(prefix='voice_gate_') as work:
        wav = extract_wav(film, os.path.join(work, 'film.wav'))
        engine = load_engine(model)
        try:
            for name, t0, t1 in parts:
                part = cut_wav(wav, os.path.join(work, 'part.wav'), t0, t1)
                segments, _info = engine.transcribe(part, **engine_args(language, beam, speech_filter))
                out[name] = [[w[0], round(w[1] + t0, 3), round(w[2] + t0, 3), w[3]] for w in words_of(segments)]
        finally:
            del engine
            gc.collect()
    return out


class Levels(object):
    """The level of a sound file, one figure for every 20 ms: the root mean square of the window in dBFS, and
    SILENT_DBFS for digital silence. `speech` is the level the film's own words are spoken at; judge() sets it."""

    def __init__(self, db, win=WIN_S):
        self.db, self.win, self.speech = list(db), float(win), None

    def under(self, t0, t1):
        """The windows from t0 to t1, at least one. A time after the end of the file is silence: nothing sounds there."""
        i0 = max(0, int(t0 / self.win + 1e-6))
        i1 = max(i0 + 1, int(math.ceil(t1 / self.win - 1e-6)))
        return [self.db[i] if i < len(self.db) else SILENT_DBFS for i in range(i0, i1)]

    def median(self, spans):
        lv = [x for t0, t1 in spans for x in self.under(t0, t1)]
        return statistics.median(lv) if lv else None

    def silent(self, t0, t1, follows=False, last=None):
        """(silent, how far under the speech level the loudest window is): is the film silent from t0 until
        SILENCE_AFTER_S after t1? `follows` says the stretch starts where a scripted word was heard to end: the sound
        at its start, up to TAIL_S of it, is then the tail of that word and is not counted. `last` is where the last
        of the heard words starts. When it starts before that sound has ended, the sound lies under the words
        themselves and is counted: a recogniser that goes on writing ends up in silence, and one word that lies on
        sound was spoken. (None, None) when the film's speech level is not known."""
        if self.speech is None:
            return None, None
        floor = self.speech - SILENCE_DB
        lv = self.under(t0, t1 + SILENCE_AFTER_S)
        k = 0
        while follows and k < len(lv) and (k + 1) * self.win <= TAIL_S + 1e-9 and lv[k] >= floor:
            k += 1
        if k and last is not None and (int(t0 / self.win + 1e-6) + k) * self.win > last + 1e-6:
            k = 0                                                # the last word starts on that sound: it is no tail
        loudest = max(lv[k:]) if lv[k:] else SILENT_DBFS
        return loudest < floor, round(self.speech - loudest, 1)


def film_levels(film):
    """Levels of the first audio stream of a file, or None when it cannot be decoded. The sound is read from the
    decoder a second at a time, so an hour of film costs an hour of figures and not an hour of samples."""
    n = int(LEVEL_RATE * WIN_S)
    try:
        proc = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-i', film, '-map', '0:a:0', '-vn', '-ac', '1', '-ar', str(LEVEL_RATE),
                                 '-f', 's16le', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return None
    db, rest = [], b''
    try:
        while True:
            block = proc.stdout.read(2 * n * 50)
            if not block:
                break
            raw = rest + block
            whole = len(raw) // (2 * n) * (2 * n)
            rest = raw[whole:]
            a = array.array('h')
            a.frombytes(raw[:whole])
            if sys.byteorder == 'big':
                a.byteswap()
            for i in range(0, len(a), n):
                w = a[i:i + n]
                ms = sum(map(operator.mul, w, w)) / float(n)
                db.append(SILENT_DBFS if ms < 1e-3 else max(SILENT_DBFS, 10.0 * math.log10(ms / 1073741824.0)))
    finally:
        proc.stdout.close()
        proc.wait()
    return Levels(db) if proc.returncode == 0 and db else None


class NoAudio(RuntimeError):
    """The film has no audio stream that can be decoded."""


def extract_wav(film, dest):
    """The first audio stream of the film as 16 kHz mono PCM: what the recogniser reads."""
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', film, '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '16000',
                        '-c:a', 'pcm_s16le', dest], capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(dest) or os.path.getsize(dest) < 1000:
        raise NoAudio('no audio could be read from %s (%s)' % (os.path.basename(film), ' '.join((r.stderr or '').split())[-120:]))
    return dest


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for block in iter(lambda: fh.read(1 << 20), b''):
            h.update(block)
    return h.hexdigest()


def heard_words(film, project, cfg, model=None, transcriber=None, fresh=False, store='voice_heard.json'):
    """(words, meta): an audio file as the recogniser heard it. `transcriber(film)` replaces the real engine (the
    selftest's test double). The transcript is kept in out/qa/<store> and reused while the file's sha256, the model
    and the language are unchanged; `fresh` ignores the stored one. meta['detected'] is the language it was read in."""
    label = getattr(transcriber, 'name', 'test double') if transcriber else model_label(model)
    size = 0 if transcriber else os.path.getsize(os.path.join(model, 'model.bin'))
    key = {'sha256': sha256_of(film), 'model': label, 'model_bytes': size, 'language': cfg['language'], 'beam': int(cfg['beam']),
           'speech_filter': bool(cfg.get('speech_filter'))}
    store = os.path.join(project, 'out', 'qa', store)
    old = None if fresh else _json(store)
    if isinstance(old, dict) and all(old.get(k, False if k == 'speech_filter' else None) == v for k, v in key.items()) and isinstance(old.get('words'), list):
        return old['words'], dict(key, reused=True, audio_s=old.get('audio_s'), detected=old.get('detected'))
    audio_s = getattr(transcriber, 'audio_s', None)
    detected = getattr(transcriber, 'language', None) or engine_language(cfg['language'])
    if transcriber:
        words = transcriber(film)
    else:
        with tempfile.TemporaryDirectory(prefix='voice_gate_') as work:
            wav = extract_wav(film, os.path.join(work, 'film.wav'))
            audio_s = round((os.path.getsize(wav) - 44) / 32000.0, 3)
            words, detected = transcribe(wav, model, cfg['language'], cfg['beam'], bool(cfg.get('speech_filter')))
    words = [[str(w[0]), float(w[1]), float(w[2]), float(w[3]) if len(w) > 3 else 0.0] for w in words]
    try:
        os.makedirs(os.path.dirname(store), exist_ok=True)
        with open(store, 'w', encoding='utf-8') as fh:
            json.dump(dict(key, film=os.path.basename(film), audio_s=audio_s, detected=detected, words=words), fh, ensure_ascii=False)
            fh.write('\n')
    except OSError:
        pass
    return words, dict(key, reused=False, audio_s=audio_s, detected=detected)


def heard_again(film, project, cfg, model=None, transcriber=None, parts=(), language=None):
    """{name: words}: the stretches (name, t0, t1) of the film transcribed once more, each on its own. They are kept
    beside the film's transcript (out/qa/voice_heard.json, "windows") and reused while that transcript is: a film that
    is transcribed again loses them. A test double answers through its `window(film, t0, t1)`; one without it has no
    second reading to give. `language` is the language the film was read in."""
    path = os.path.join(project, 'out', 'qa', 'voice_heard.json')
    doc = _json(path)
    kept = doc.get('windows') if isinstance(doc, dict) and isinstance(doc.get('windows'), dict) else {}
    out, todo = {}, []
    for name, t0, t1 in parts:
        old = kept.get(name)
        if (isinstance(old, dict) and _num(old.get('from')) and _num(old.get('to')) and abs(old['from'] - t0) < 0.002
                and abs(old['to'] - t1) < 0.002 and isinstance(old.get('words'), list)):
            out[name] = old['words']
        else:
            todo.append((name, t0, t1))
    if not todo:
        return out
    if transcriber is not None:
        read = getattr(transcriber, 'window', None)
        new = {name: read(film, t0, t1) for name, t0, t1 in todo} if read else {}
    else:
        new = transcribe_windows(film, model, language or cfg['language'], cfg['beam'], bool(cfg.get('speech_filter')), todo)
    for name, t0, t1 in todo:
        if name in new:
            out[name] = [[str(w[0]), float(w[1]), float(w[2]), float(w[3]) if len(w) > 3 else 0.0] for w in new[name]]
            kept[name] = {'from': round(t0, 3), 'to': round(t1, 3), 'words': out[name]}
    if isinstance(doc, dict) and new:
        try:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(dict(doc, windows=kept), fh, ensure_ascii=False)
                fh.write('\n')
        except OSError:
            pass
    return out


# ---------------------------------------------------------------- the script and its word times
def spoken_words(ctx):
    """{phase: [{t, w}]}: the voice's own tokens with their times. qa_film.py passes them as ctx['spoken']. On its
    second-language run (ctx['variant']) ctx['words'] holds the source words on the variant's clock, which the cues of
    the picture resolve against: they are not what the voice says and are never read here. A caller that passes no
    `spoken` (the command line, a runner from before the key) is read from ctx['words'], as before."""
    if ctx.get('variant'):
        return ctx.get('spoken')
    return ctx.get('spoken') or ctx.get('words')


def script_rows(ctx, WS):
    """(rows, voices, note): [{name, voice, text}] of the film's narration in script order, and {role: engine voice}.
    ctx['phases'] is used when the caller passes it; else vo_script.py is read (the module qa_film.py imported is
    reused). On a second-language run the script is the variant's own, which qa_film.py registered as vo_script: its
    VOICES name the engine voices. A film whose script cannot be read is compared against its word timings and the
    note says so."""
    project = ctx.get('project') or '.'
    name = str(ctx.get('name') or (ctx.get('cfg') or {}).get('name') or 'film')
    mod, note = WS.load_vo(project)
    registered = sys.modules.get('vo_script') if ctx.get('variant') else None
    if registered is not None and isinstance(getattr(registered, 'VOICES', None), dict):
        mod, note = registered, ''
    voices = {}
    V = getattr(mod, 'VOICES', None) if mod is not None else None
    for role, v in (V.items() if isinstance(V, dict) else []):
        if isinstance(v, (tuple, list)) and v:
            voices[str(role)] = str(v[0])
        elif isinstance(v, dict) and v.get('voice'):
            voices[str(role)] = str(v['voice'])
    raw = ctx.get('phases') if isinstance(ctx.get('phases'), (list, tuple)) and ctx.get('phases') else None
    if raw is None and mod is not None:
        scenes, placed = getattr(mod, 'SCENES', None), getattr(mod, 'PLACED', None)
        spec = (scenes.get(name) if isinstance(scenes, dict) else None) or (placed.get(name) if isinstance(placed, dict) else None) or {}
        raw = (spec.get('phases') or spec.get('beats') or []) if isinstance(spec, dict) else []
    rows = [{'name': str(p['name']), 'voice': str(p.get('voice') or ''), 'text': ' '.join(str(p.get('text') or '').split())}
            for p in (raw or []) if isinstance(p, dict) and p.get('name') is not None and str(p.get('text') or '').strip()]
    words = spoken_words(ctx)
    if not rows and isinstance(words, dict) and words:
        order = [str(p.get('name')) for p in (ctx.get('vo_phases') or {}).get('phases') or [] if isinstance(p, dict)] or list(words)
        rows = [{'name': n, 'voice': '', 'text': ' '.join(str(w.get('w') or '') for w in words.get(n) or [] if isinstance(w, dict))} for n in order]
        rows = [r for r in rows if r['text'].strip()]
        note = 'the script was read from the word timings (%s)' % (note or 'no phases for "%s" in vo_script.py' % name)
    elif note == 'no vo_script.py':
        note = None
    return rows, voices, note


def _find(low, w, pos):
    m = re.compile(r'(?<![^\W_])' + re.escape(w) + r'(?![^\W_])').search(low, pos)
    return m.start() if m else low.find(w, pos)


def locate(text, marks, start):
    """([(s, e, t0, t1)], found, total): where each word mark of a phase sits in the phase text, in order, with its
    film times. A mark has {t, w} and, when the generator wrote it, the word's length d; without d the word is taken
    to end 0.35 s later or just before the next mark, the rule the caption lane uses."""
    low = text.lower().replace('\u2019', "'")
    M = [m for m in marks or [] if isinstance(m, dict) and _num(m.get('t')) and str(m.get('w') or '').strip()]
    spans, pos, found = [], 0, 0
    for i, m in enumerate(M):
        t = float(m['t'])
        if _num(m.get('d')) and m['d'] > 0:
            end = t + float(m['d'])
        else:
            end = min(t + 0.35, float(M[i + 1]['t']) - 0.03) if i + 1 < len(M) else t + 0.35
        w = str(m['w']).strip().lower().replace('\u2019', "'")
        k = _find(low, w, pos)
        if k < 0 or k - pos > 60:                                # not in the text here: the line was edited after it was voiced
            continue
        spans.append((k, k + len(w), start + t, start + max(end, t + 0.05)))
        pos, found = k + len(w), found + 1
    return spans, found, len(M)


def _when(spans, starts, s, e):
    """(t0, t1, tl) of the characters s..e: the mark that holds the first character (else the next one), to the last
    mark that starts before e; tl is where that last mark starts."""
    if not spans:
        return None, None, None
    k = bisect.bisect_right(starts, s) - 1
    if k < 0 or spans[k][1] <= s:
        k = min(k + 1, len(spans) - 1)
    k2 = max(k, bisect.bisect_left(starts, e) - 1)
    return spans[k][2], spans[k2][3], spans[k2][2]


def atoms_of(WS, text, spans, phase=None, english=True):
    """The text as timed, comparable atoms: one per word, one per figure, read by tools/wording_sheet.py. An atom is
    {k, raw, s, e, t, t1, tl, phase, n, fig, dig, val, src, term, kind, est, date}: k is what is compared, n the words
    it stands for, fig marks a figure, dig is the digit string a figure (or a word that sounds like a digit) joins
    with, date marks one or two digits that stand beside the name of a month. t and t1 are where it starts and ends,
    tl where the last of its words starts.
    The reading of tools/wording_sheet.py is not changed here; what a recogniser writes another way is read on top of
    it: "12s" for "twelves", "the 90s" for "the nineties", the day of a date in digits, "100th" for "hundredth",
    "$5.50" for "five dollars and fifty cents"."""
    text = text or ''
    toks = WS.find_numbers(text)
    starts = [sp[0] for sp in spans]
    key = (lambda w: fold(w)) if english else (lambda w: w.replace("'", '').replace('\u2019', ''))
    out = []
    for atom, s, e, ti in WS.atomize(text, toks):
        tok = toks[ti] if ti >= 0 else None
        t0, t1, tl = _when(spans, starts, s, e)
        a = {'k': None, 'raw': text[s:e], 's': s, 'e': e, 't': t0, 't1': t1, 'tl': tl, 'est': False, 'phase': phase, 'n': 1, 'fig': False,
             'dig': None, 'val': None, 'src': None, 'term': None, 'kind': None, 'date': False}
        if tok is not None and tok['vals']:
            vals = tok['vals']
            if tok['kind'] == 'word' and len(vals) == 2:         # "forty-second": 40 seconds and the 42nd sound the same
                out.append(dict(a, k='#' + fmt_num(vals[0]), fig=True, dig=fmt_num(vals[0]), val=vals[0], src='word'))
                out.append(dict(a, k='s', raw=''))
                continue
            a.update(k='#' + fmt_num(vals[-1]), fig=True, val=vals[-1], src=tok['kind'], dig=fmt_num(vals[-1]))
            if tok['kind'] == 'digit' and len(vals) == 1:        # "04", "2:51" and "9.30" keep their digits: they join with
                bare = re.sub(r'[^\d.:]', '', tok['raw']).strip('.:')    # "zero four", "two fifty-one" and "nine thirty"
                if re.fullmatch(r'\d+(?::\d+)*|\d+\.\d+', bare):
                    a['dig'] = bare.replace(':', '')
                if re.fullmatch(r'0\d+', bare):                   # "04" is not the number four: it is "zero four"
                    a['k'] = '#' + bare
                if english and re.fullmatch(r'\d{1,2}', tok['raw']) and 1 <= vals[0] <= 31 and (
                        _MONTH_AFTER.match(text, e) or _MONTH_BEFORE.search(text, 0, s)):
                    a['date'] = True                             # "14 March", "March 14": a day of the month
            first = (tok['raw'].lower().split() or [''])[0]
            if first in ARTICLE_SCALES and out and out[-1]['k'] in ('a', 'an') and not text[out[-1]['e']:s].strip():
                art = out.pop()                                  # "a hundred": the article is part of the number
                a.update(raw=text[art['s']:e], s=art['s'], t=art['t'], n=2)
            out.append(a)
            continue
        k = key(atom)
        prev = out[-1] if out else None
        if tok is None and k in SUFFIX and prev and prev['src'] == 'digit' and prev['e'] == s and prev['val'] == int(prev['val']):
            n = int(prev['val'])                                 # "42nd", "1st": the recogniser's way to write an ordinal
            prev.update(raw=text[prev['s']:e], e=e, t1=t1 if t1 is not None else prev['t1'], tl=tl if tl is not None else prev['tl'])
            if k == 'nd' and 20 < n < 100 and n % 10 == 2:
                prev.update(k='#%d' % (n - 2), dig=str(n - 2), val=float(n - 2))
                out.append(dict(a, k='s', raw=''))
            elif n in ORDINAL:
                kk = key(WS.atomize(ORDINAL[n])[0][0])
                prev.update(k=kk, fig=False, val=None, src=None, dig=SOUND.get(kk) if english else None)
            continue
        if english and tok is None and k in ORD_SCALE:           # "hundredth": the recogniser writes "100th"
            v = ORD_SCALE[k]
            if (prev and prev['fig'] and prev['src'] in ('word', 'digit') and prev['val'] is not None and prev['val'] == int(prev['val'])
                    and 1 <= prev['val'] < 1000 and text[prev['e']:s] in ('-', ' ')):
                v *= int(out.pop()['val'])                       # "two hundredth", "50 millionth": the whole number in front belongs to it
                a.update(raw=text[prev['s']:e], s=prev['s'], t=prev['t'])
            out.append(dict(a, k='#%d' % v, fig=True, dig=str(v), val=float(v), src='word'))
            continue
        if english and tok is None and k in CENT_WORDS and len(out) >= 2 and out[-1]['fig'] and text[out[-1]['e']:s].isspace():
            m_at, n_i = out[-1], len(out) - 2                    # "N dollars [and] M cents": one amount, N + M/100
            if out[n_i]['k'] == 'and' and not out[n_i]['fig'] and n_i >= 1:
                n_i -= 1
            n_at = out[n_i]
            whole = lambda x: x['val'] is not None and x['val'] == int(x['val']) and x['src'] in ('word', 'digit')
            if n_at['fig'] and whole(n_at) and whole(m_at) and 0 <= m_at['val'] < 100 and _CUR_GAP.fullmatch(text[n_at['e']:m_at['s']]):
                val = n_at['val'] + m_at['val'] / 100.0
                del out[n_i:]
                out.append(dict(a, k='#' + fmt_num(val), fig=True, dig='%d.%02d' % (int(n_at['val']), int(m_at['val'])), val=val, src='word',
                                raw=text[n_at['s']:e], s=n_at['s'], t=n_at['t']))
                continue
        decade = DECADE.fullmatch(k) if english and tok is None else None
        if decade:                                               # "the nineties": the recogniser writes "the 90s"
            v = DECADES[decade.group(1)]
            out.append(dict(a, k='#%d' % v, fig=True, dig=str(v), val=float(v), src='word'))
            out.append(dict(a, k='s', raw=''))
            continue
        if english and tok is None and k in NUMBER_S:            # "twelves": the recogniser writes 12s
            v = NUMBER_S[k]
            if (v < 10 and prev and prev['fig'] and prev['src'] == 'word' and prev['val'] in TENS and _TENS_WORD.search(prev['raw'])
                    and text[prev['e']:s] in ('-', ' ')):
                v += int(out.pop()['val'])                       # "twenty-two's": the tens word in front belongs to it
                a.update(raw=text[prev['s']:e], s=prev['s'], t=prev['t'])
            out.append(dict(a, k='#%d' % v, fig=True, dig=str(v), val=float(v), src='word'))
            out.append(dict(a, k='s', raw=''))
            continue
        a['k'] = k
        if english:
            a['dig'] = SOUND.get(k)
        if a['dig'] is None and k.isdigit():
            a['dig'] = k
        out.append(a)
    return out


def script_atoms(WS, rows, vo_phases, words, english=True, lead=0.0):
    """(atoms, info): the script as atoms on the film clock, and per phase {start, end, marks, located, voice, first}.
    A phase with no word marks gets times spread over its length; they are marked `est` and never feed the sync row.
    The phases are read in clock order; one the clock does not list (a line that was never voiced) stays behind the
    phase it follows in the script. `lead` is the film time at which the narration clock starts: a phase start is a
    narration time, and the film time of a word is the lead plus the phase start plus its mark."""
    listed = (vo_phases or {}).get('phases')
    P = {str(p.get('name')): p for p in (listed if isinstance(listed, list) else []) if isinstance(p, dict)}
    keys, last = [], float('-inf')
    for i, r in enumerate(rows):
        if _num((P.get(r['name']) or {}).get('start')):
            last = float(P[r['name']]['start'])
        keys.append((last, i))
    order = sorted(range(len(rows)), key=lambda i: keys[i])
    atoms, info = [], {}
    for i in order:
        r = rows[i]
        ph = P.get(r['name']) or {}
        start = float(ph['start']) + lead if _num(ph.get('start')) else None
        dur = float(ph['dur']) if _num(ph.get('dur')) else None
        marks = words.get(r['name']) if isinstance(words, dict) else None
        spans, found, total = locate(r['text'], marks, start) if start is not None else ([], 0, 0)
        A = atoms_of(WS, r['text'], spans, r['name'], english)
        if not spans and start is not None and dur:
            for a in A:
                a.update(t=start + dur * a['s'] / max(1, len(r['text'])), t1=start + dur * a['e'] / max(1, len(r['text'])), est=True)
        first = re.findall(r"[^\W_]+(?:['\u2019-][^\W_]+)*", r['text'])
        info[r['name']] = {'start': start, 'end': start + dur if start is not None and dur is not None else None, 'marks': total,
                           'located': found, 'voice': r['voice'], 'first': first[0].lower() if first else ''}
        atoms += A
    return atoms, info


def heard_text(words):
    """(text, spans): the heard words joined the way the engine wrote them (a word carries its own leading space, so
    " 2" and ",340" read as 2,340), with the character span and the times of each word."""
    parts, spans, pos = [], [], 0
    for w in words:
        raw = str(w[0])
        if not parts:
            raw = raw.lstrip()
        elif raw[:1].isalnum():                                  # an engine that writes its words without the leading space
            raw = ' ' + raw
        lead = len(raw) - len(raw.lstrip())
        spans.append((pos + lead, pos + len(raw), float(w[1]), float(w[2])))
        parts.append(raw)
        pos += len(raw)
    return ''.join(parts), spans


# ---------------------------------------------------------------- names and spellings
def _plain(a):
    return a['dig'] if a['fig'] else a['k'].lstrip('=')


def _soft(a):
    return a['dig'] if a['dig'] is not None else _plain(a)


def lexicon_blocks(lexicon, voices):
    """[(voice id or 'all', block)] of pronunciation.json that apply to this film: "all", and every entry of "voices"
    whose id is an engine voice of the film or one of its role names."""
    out = []
    if isinstance(lexicon, dict):
        if isinstance(lexicon.get('all'), dict):
            out.append(('all', lexicon['all']))
        ids = set(voices) | set(voices.values())
        for vid, block in (lexicon.get('voices') or {}).items() if isinstance(lexicon.get('voices'), dict) else []:
            if isinstance(block, dict) and (not ids or str(vid) in ids):
                out.append((str(vid), block))
    return out


def term_groups(WS, glossary, lexicon, voices, english=True):
    """[{label, kind, key, joins}]: the wordings that must be heard as written. kind 'name' is a glossary name (its
    `say` and `display` forms are the same name), kind 'spelling' a written form and the spelling the voice reads
    (glossary `spoken`, pronunciation.json `say`). `joins` are the forms as joined atoms, longest first."""
    raw = []
    G = glossary if isinstance(glossary, dict) else {}
    for t in G.get('terms') if isinstance(G.get('terms'), list) else []:
        if not isinstance(t, dict):
            continue
        if isinstance(t.get('name'), str) and t['name'].strip():
            raw.append((t['name'].strip(), 'name', [t['name']] + [t[k] for k in ('say', 'display') if isinstance(t.get(k), str) and t[k].strip()]))
        if isinstance(t.get('short'), str) and t['short'].strip():
            raw.append((t['short'].strip(), 'name', [t['short']]))
    for written, said in (G.get('spoken') or {}).items() if isinstance(G.get('spoken'), dict) else []:
        if isinstance(written, str) and isinstance(said, str):
            raw.append((written.strip(), 'spelling', [written, said]))
    for _vid, block in lexicon_blocks(lexicon, voices):
        for written, said in (block.get('say') or {}).items() if isinstance(block.get('say'), dict) else []:
            if isinstance(written, str) and isinstance(said, str):
                raw.append((written.strip(), 'spelling', [written, said]))
    groups, seen = [], {}
    for label, kind, forms in raw:
        joins, words = [], []
        for f in forms:
            w = [_plain(a) for a in atoms_of(WS, f, [], None, english)]
            j = ''.join(w)
            if len(j) >= 2 and j not in joins:
                joins.append(j)
                words.append(w)
        if not joins:
            continue
        if joins[0] in seen:                                     # the same wording listed twice (glossary and lexicon)
            g = groups[seen[joins[0]]]
            g['words'] += [w for j, w in zip(joins, words) if j not in g['joins']]
            g['joins'] += [j for j in joins if j not in g['joins']]
            continue
        seen[joins[0]] = len(groups)
        groups.append({'label': label, 'kind': kind, 'key': '=' + joins[0], 'joins': joins, 'words': words})
    return groups


def collapse(atoms, groups):
    """The atoms with every occurrence of a listed wording folded into one atom that carries the group's key, so that
    "Acme Data Cloud", "Acme Datacloud" and the `say` form compare equal, and so that a difference inside a name is
    known to touch a name. A possessive or plural s on the last word is still the name. Longest wording first; a
    wording never crosses a phase boundary."""
    forms = sorted({(j, gi) for gi, g in enumerate(groups) for j in g['joins']}, key=lambda f: (-len(f[0]), f[1]))
    if not forms:
        return atoms
    out, i, n = [], 0, len(atoms)
    while i < n:
        hit = None
        for join, gi in forms:
            s, j = '', i
            while j < n and atoms[j]['phase'] == atoms[i]['phase'] and len(s) < len(join):
                s += _plain(atoms[j])
                j += 1
                if not (join.startswith(s) or s == join + 's'):
                    break
            if s == join or (len(join) >= 4 and s == join + 's'):
                hit = (j, gi)
                break
        if hit is None:
            out.append(atoms[i])
            i += 1
            continue
        j, g = hit[0], groups[hit[1]]
        out.append(dict(atoms[i], k=g['key'], raw=' '.join(a['raw'] for a in atoms[i:j] if a['raw']), e=atoms[j - 1]['e'],
                        t1=atoms[j - 1]['t1'], tl=atoms[j - 1]['tl'], fig=False, dig=None, val=None, src=None, n=sum(a['n'] for a in atoms[i:j]),
                        term=g['label'], kind=g['kind']))
        i = j
    return out


def accept_rows(WS, cfg, english=True, groups=()):
    """(rows, unspoken) of qa.json voice_check.accept.
    rows: [(script join, heard join, reason, script wording, heard wording)]. A row is tried as it is written; without
    the words both sides share at its two ends, so ["the check-in colour", "the chicken color", ...] also covers a
    stretch where only "check-in" / "chicken" differ; and inside every listed name that holds its script wording, so
    ["Acme", "Akmi", ...] covers "Acme Console" heard as "Akmi console" and nothing else that is wrong in the name.
    unspoken: [(heard join, reason, heard wording)] of the rows whose script wording is empty: words the recogniser
    writes where nobody speaks."""
    out, unspoken = [], []

    def add(xs, ys, row):
        if xs and ys and xs != ys and (xs, ys) not in [(o[0], o[1]) for o in out]:
            out.append((xs, ys) + row)
    for r in cfg.get('accept') or []:
        x_atoms = atoms_of(WS, r[0], [], None, english)
        xa = [_plain(a) for a in x_atoms]
        ya = [_plain(a) for a in atoms_of(WS, r[1], [], None, english)]
        why = str(r[2]) if len(r) > 2 and str(r[2]).strip() else 'no reason given'
        if not ya:
            continue
        if not xa:
            unspoken.append((''.join(ya), why, r[1]))
            continue
        row = (why, r[0], r[1])
        add(''.join(xa), ''.join(ya), row)
        add(''.join(_plain(a) for a in collapse(x_atoms, groups)), ''.join(ya), row)    # a plural name reads as the name
        a, b = 0, 0
        while a < min(len(xa), len(ya)) and xa[a] == ya[a]:
            a += 1
        while b < min(len(xa), len(ya)) - a and xa[-1 - b] == ya[-1 - b]:
            b += 1
        if a or b:
            add(''.join(xa[a:len(xa) - b]), ''.join(ya[a:len(ya) - b]), row)
        for g in groups:
            for w in g['words']:
                for k in range(len(w) - len(xa) + 1) if len(w) > len(xa) else []:
                    if w[k:k + len(xa)] == xa:
                        heard = ''.join(w[:k] + ya + w[k + len(xa):])
                        add(''.join(w), heard, row)
                        if len(''.join(w)) >= 4:
                            add(''.join(w), heard + 's', row)                             # the name in the plural
    return out, unspoken


# ---------------------------------------------------------------- the comparison
def _join(X, idx, soft=False):
    return ''.join((_soft(X[i]) if soft else _plain(X[i])) for i in idx)


def _day(X, idx):
    """(day, digits): the day of the month these atoms name, and whether it stands in digits beside a month. "the
    fourteenth of", "fourteenth", "14th", "twenty-first" and the digits of "14 March" all name a day; a plain number
    away from a month does not: (None, False)."""
    atoms = [X[i] for i in idx]
    if len(atoms) > 1 and atoms[0]['k'] == 'the':
        atoms = atoms[1:]
    if len(atoms) > 1 and atoms[-1]['k'] == 'of':
        atoms = atoms[:-1]
    add = 0
    if len(atoms) == 2 and atoms[0]['fig'] and atoms[1]['k'] == 's' and not atoms[1]['raw']:
        atoms, add = atoms[:1], 2                                # "twenty-second" and "22nd" are read as 20 and an s
    if len(atoms) != 1:
        return None, False
    a = atoms[0]
    word = a['k'] if a['k'] in ORDINAL_DAY else a['raw'].lower()     # "second" is keyed as the unit of time
    if not a['fig'] and word in ORDINAL_DAY and not add:
        return ORDINAL_DAY[word], bool(a.get('date'))
    if a['fig'] and a['val'] is not None and a['val'] == int(a['val']) and 1 <= a['val'] + add <= 31 and (
            a.get('date') or add or _ORDINAL_END.search(a['raw'].lower())):
        return int(a['val']) + add, bool(a.get('date'))
    return None, False


def _same(A, ia, B, ib):
    """Do these script atoms and these heard atoms read the same once compounds, digits and number sounds are joined?
    A day of the month is the same day in words and in the digits a recogniser writes beside a month."""
    if not ia or not ib:
        return False
    if _join(A, ia) == _join(B, ib) or _join(A, ia, True) == _join(B, ib, True):
        return True
    day, digits = _day(A, ia)
    if day is None:
        return False
    heard, heard_digits = _day(B, ib)
    return heard == day and (digits or heard_digits)


def _span(X, idx, p, want):
    """q so that the atoms idx[p:q] join to `want`, or None."""
    s = ''
    for q in range(p, len(idx)):
        s += _plain(X[idx[q]])
        if s == want:
            return q + 1
        if not want.startswith(s):
            return None
    return None


def _find_span(X, idx, lo, want):
    for r in range(lo, len(idx)):
        q = _span(X, idx, r, want)
        if q is not None:
            return r, q
    return None


def _digits(B, ib, lo, want, loose):
    """(r, s): the first run of heard atoms from `lo` on that all carry digits and whose digits join to `want`.
    `loose` (a script run of several plain numbers) also takes a heard "9.30" for "nine thirty", and a heard "0.09"
    for "zero nine": a recogniser writes digits said one by one as a decimal. A tens figure and a single digit after
    it also join as one number: "20 to" and "twenty to" are how "twenty-two" gets written."""
    for r in range(lo, len(ib)):
        runs = {('', False)}                                     # (the digits so far, the last of them is a tens figure)
        for s in range(r, len(ib)):
            b = B[ib[s]]
            d = b['dig']
            if d is None:
                break
            forms = [d.replace('.', '') if loose else d]
            if loose and re.fullmatch(r'0\.0\d*', d):
                forms.append(d[2:])
            tens = bool(b['fig'] and re.fullmatch(r'[2-9]0', d))
            new = {(acc + f, tens) for acc, _t in runs for f in forms}
            if len(d) == 1 and d in '123456789':
                new |= {(acc[:-1] + d, False) for acc, t in runs if t}
            runs = {(acc, t) for acc, t in new if want.startswith(acc) or (t and want.startswith(acc[:-1]))}
            if any(acc == want for acc, _t in runs):
                return r, s + 1
            if not runs:
                break
    return None


def _peel(A, ia, B, ib):
    """[(same, script atoms, heard atoms, position)]: a stretch split into the parts that read the same once joined (up
    to three atoms a side: "dockside" = "dock side", "to" = "too") and the differences between them. `position`
    is where a difference starts among the script atoms. The split with the fewest differing atoms is taken."""
    if _same(A, ia, B, ib):
        return [(True, ia, ib, 0)]
    m, n = len(ia), len(ib)
    if not m or not n or m * n > 40000:
        return [(False, ia, ib, 0)]
    INF = float('inf')
    cost = [[INF] * (n + 1) for _ in range(m + 1)]
    back = [[None] * (n + 1) for _ in range(m + 1)]
    cost[0][0] = 0
    for i in range(m + 1):
        for j in range(n + 1):
            c = cost[i][j]
            if c == INF:
                continue
            for da in (1, 2, 3):
                for db in (1, 2, 3):
                    if i + da <= m and j + db <= n and c < cost[i + da][j + db] and _same(A, ia[i:i + da], B, ib[j:j + db]):
                        cost[i + da][j + db], back[i + da][j + db] = c, (i, j)
            if i < m and c + 1 < cost[i + 1][j]:
                cost[i + 1][j], back[i + 1][j] = c + 1, (i, j)
            if j < n and c + 1 < cost[i][j + 1]:
                cost[i][j + 1], back[i][j + 1] = c + 1, (i, j)
    steps, i, j = [], m, n
    while (i, j) != (0, 0):
        pi, pj = back[i][j]
        steps.append((pi, pj, i, j))
        i, j = pi, pj
    out, xa, xb, pos = [], [], [], 0
    for pi, pj, i, j in reversed(steps):
        if i > pi and j > pj:                                    # the same wording
            if xa or xb:
                out.append((False, xa, xb, pos))
                xa, xb = [], []
            out.append((True, ia[pi:i], ib[pj:j], pi))
        else:
            if not xa and not xb:
                pos = pi
            xa, xb = xa + ia[pi:i], xb + ib[pj:j]
    if xa or xb:
        out.append((False, xa, xb, pos))
    return out


def _repair(A, B, i1, i2, j1, j2, accept, C):
    """One stretch the first alignment left unequal: script atoms i1..i2 against heard atoms j1..j2. Accepted
    spellings and the script's figures are looked for first; what lies between them is the same wording joined
    differently, or a difference."""
    ia, ib = list(range(i1, i2)), list(range(j1, j2))

    def mark(xa, xb, how):
        for i in xa:
            C['sa'][i] = how
        for j in xb:
            C['sb'][j] = how
            C['own'][j] = xa[0]
        if xb:                                                   # the same sound starts both: it carries an offset too
            first = xa[1] if len(xa) > 1 and A[xa[0]]['k'] == 'the' and B[xb[0]]['date'] else xa[0]    # "the" of a date has none
            C['pairs'].append((first, xb[0]))

    if _same(A, ia, B, ib):
        return mark(ia, ib, 'joined')
    if not ib and all(A[i]['k'] == 'to' for i in ia) and 0 < i1 and i2 < len(A) and A[i1 - 1]['fig'] and A[i2]['fig']:
        return mark(ia, ib, 'joined')                            # "thirty to sixty" written 30-60
    if not ib and len(ia) == 1 and A[i1]['k'] in ('the', 'of'):  # "the twenty-first of May" written "21 May"
        i, j = (i2, j1) if A[i1]['k'] == 'the' else (i1 - 1, j1 - 1)
        if 0 <= i < len(A) and 0 <= j < len(B) and B[j]['date'] and A[i]['k'] == B[j]['k'] and _day(A, [i])[0] is not None:
            return mark(ia, ib, 'joined')
    anchors, p, lo = [], 0, 0
    while p < len(ia):
        hit = None
        for xs, ys, why, x_text, y_text in accept:
            q = _span(A, ia, p, xs)
            w = _find_span(B, ib, lo, ys) if q is not None else None
            if w:
                hit = (p, q, w[0], w[1], 'accepted', (why, x_text, y_text))
                break
        if hit is None and A[ia[p]]['fig']:
            q = p
            while q < len(ia) and A[ia[q]]['fig']:
                q += 1
            for end in range(q, p, -1):                          # the whole run of figures, then its longest beginning
                want = ''.join(A[i]['dig'] for i in ia[p:end])
                w = _digits(B, ib, lo, want, end - p > 1 and '.' not in want)
                if w:
                    hit = (p, end, w[0], w[1], 'read', None)
                    break
        if hit:
            anchors.append(hit)
            p, lo = hit[1], hit[3]
        else:
            p += 1
    pa = pb = 0
    for p, q, r, s, how, why in anchors + [(len(ia), len(ia), len(ib), len(ib), None, None)]:
        seg_a, seg_b = ia[pa:p], ib[pb:r]
        after = ia[p] if p < len(ia) else i2
        for same, xa, xb, pos in _peel(A, seg_a, B, seg_b) if seg_a or seg_b else []:
            if same:
                mark(xa, xb, 'joined')
            else:
                C['diffs'].append({'a': xa, 'b': xb, 'at': xa[0] if xa else (seg_a[pos] if pos < len(seg_a) else after)})
        if how:
            mark(ia[p:q], ib[r:s], how)
            if how == 'accepted':
                C['accepted'].append({'script': why[1], 'heard': why[2], 'reason': why[0], 't': A[ia[p]]['t'], 'phase': A[ia[p]]['phase']})
        pa, pb = q, s


def compare(A, B, accept=()):
    """{sa, sb, own, pairs, diffs, accepted}: how each script atom and each heard atom was accounted for. sa / sb hold
    'equal', 'joined' (the same wording, split or spelled another way), 'read' (a figure heard in another format),
    'accepted' (an `accept` row) or None (a difference). pairs are (script atom, heard atom) that start on the same
    sound: every equal word and the first atom of every reconciled stretch. They carry the offsets."""
    C = {'sa': [None] * len(A), 'sb': [None] * len(B), 'own': {}, 'pairs': [], 'diffs': [], 'accepted': []}
    sm = difflib.SequenceMatcher(None, [a['k'] for a in A], [b['k'] for b in B], autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for i, j in zip(range(i1, i2), range(j1, j2)):
                C['sa'][i] = C['sb'][j] = 'equal'
                C['own'][j] = i
                C['pairs'].append((i, j))
        else:
            _repair(A, B, i1, i2, j1, j2, accept, C)
    return C


def _words(X, idx):
    return ' '.join(X[i]['raw'].strip() for i in idx if X[i]['raw'].strip())


def _shown(X, idx):
    """These atoms as they are written. An atom that has no text of its own (the s of "twelves", of "the nineties") is
    shown by what it is compared as, so that a difference never reads as two empty quotes."""
    return _words(X, idx) or ' '.join(X[i]['k'].lstrip('#=') for i in idx)


def offsets_of(A, B, C):
    """{script atom: heard time - scripted time, in seconds} for the words that started on the same sound and carry a
    word mark of their own."""
    return {i: B[j]['t'] - A[i]['t'] for i, j in C['pairs'] if A[i]['t'] is not None and not A[i]['est'] and B[j]['t'] is not None}


def _ending(x, y):
    """Do two words differ only by a final -s or -ed? ("signed" and "sign", "customers" and "customer", "scanned" and
    "scan", "carries" and "carry": a recogniser drops or adds such an ending where fluent speech runs it into the
    next word.)"""
    long, short = (x, y) if len(x) > len(y) else (y, x)
    if len(short) < 3:                                           # "an" and "and", "it" and "its" are two words
        return False
    return (long in (short + 's', short + 'es', short + 'ed', short + short[-1] + 'ed')
            or (short.endswith('e') and long == short + 'd')
            or (short.endswith('y') and long in (short[:-1] + 'ies', short[:-1] + 'ied')))


def _said(text, B, idx):
    """These heard atoms in the recogniser's own wording: every run of neighbouring atoms as it stands in the heard
    text, up to the next atom, so that a word the reader drops ("times" after a number, a currency word) is shown."""
    out, run = [], []
    for j in list(idx) + [None]:
        if run and j != run[-1] + 1:
            nxt = run[-1] + 1
            end = max(B[run[-1]]['e'], B[nxt]['s']) if nxt < len(B) else len(text)
            out.append(text[B[run[0]]['s']:end])
            run = []
        if j is not None:
            run.append(j)
    return ' '.join(' '.join(out).split())


def judge(A, B, C, info, cfg, bad_initial=None, unspoken=(), text=None, sound=None):
    """Everything the two rows report, from the comparison: per-phase and overall match, the differences with their
    verdicts, the offsets. `unspoken` are the accepted wordings the recogniser writes where nobody speaks. `text` is
    the heard text, for the listing of what was heard in each phase. `sound()` gives the Levels of the film, or None:
    it is called only when words heard where the script has none are about to fail."""
    sa, sb = C['sa'], C['sb']
    first_of = {}
    for i, a in enumerate(A):
        first_of.setdefault(a['phase'], i)
    names = list(info)
    hp = [A[C['own'][j]]['phase'] if C['own'].get(j) is not None else None for j in range(len(B))]
    levels = []

    def in_silence(hB, follows):
        """(silent, dB under the speech level, on a tail): do these heard words sit where the film is silent? `on a
        tail` says they do only because the sound at their start was taken for the tail of the word before them."""
        if not levels:
            L = sound() if sound else None
            if L is not None:                                    # the film's own speech level: under the words heard as written
                L.speech = L.median([(b['t'], b['t1']) for j, b in enumerate(B) if sb[j] == 'equal' and b['t'] is not None and b['t1'] is not None])
            levels.append(L)
        if levels[0] is None:
            return None, None, None
        t0, t1 = hB[0]['t'], max(b['t1'] if b['t1'] is not None else b['t'] for b in hB)
        quiet, under = levels[0].silent(t0, t1, follows, hB[-1]['tl'] if hB[-1].get('tl') is not None else hB[-1]['t'])
        return quiet, under, bool(quiet) and follows and not levels[0].silent(t0, t1)[0]

    def near(t, phases):
        if t is None or len(phases) == 1:
            return phases[0]
        def dist(p):
            s, e = info[p]['start'], info[p]['end']
            return 0.0 if s is None or e is None or s <= t <= e else min(abs(t - s), abs(t - e))
        return min(phases, key=dist)

    diffs, ghost = [], set()
    for d in C['diffs']:
        ia, ib = d['a'], list(d['b'])
        if not ia:                                               # heard where the script has nothing: a person may have
            for ys, why, y_text in unspoken:                     # listened there and recorded what the recogniser writes
                w = _find_span(B, ib, 0, ys)
                while w:
                    for j in ib[w[0]:w[1]]:
                        sb[j] = 'accepted'
                    C['accepted'].append({'script': '', 'heard': y_text, 'reason': why, 't': B[ib[w[0]]]['t'], 'phase': None})
                    ib = ib[:w[0]] + ib[w[1]:]
                    w = _find_span(B, ib, 0, ys)
            if not ib:
                continue
        sA, hB = [A[i] for i in ia], [B[j] for j in ib]
        phases = []
        for a in sA:
            if a['phase'] not in phases:
                phases.append(a['phase'])
        gap = follows = runs_on = False
        silent = under = tail = None
        if ia:
            for j in ib:
                hp[j] = near(B[j]['t'], phases)
        else:
            prev = A[d['at'] - 1] if d['at'] > 0 else None
            nxt = A[d['at']] if d['at'] < len(A) else None
            t0, t1 = hB[0]['t'], hB[-1]['t']
            lo = (prev['t1'] if prev['t1'] is not None else prev['t']) if prev else float('-inf')
            hi = nxt['t'] if nxt else float('inf')
            edge_lo = edge_hi = GAP_EDGE
            before, after = ib[0] - 1, ib[-1] + 1
            # Where the scripted word on either side was heard, the wordless stretch runs from its heard end and to its
            # heard start. The script only estimates where a line's last word ends (its mark plus a fixed length), and a
            # recogniser that goes on writing after that word starts where it heard the word end.
            if prev and sa[d['at'] - 1] and before >= 0 and sb[before] and B[before]['t1'] is not None:
                lo, edge_lo = B[before]['t1'], 0.0
                if t0 is not None:                               # they start where that word was heard to end (its tail may
                    follows, runs_on = t0 - lo <= 0.05, t0 - lo < GAP_EDGE    # still sound); they run straight on from it
            if nxt and sa[d['at']] and after < len(B) and sb[after] and B[after]['t'] is not None:
                hi, edge_hi = B[after]['t'], 0.0
            timed = t0 is not None and (prev is None or lo is not None) and (nxt is None or hi is not None)
            # The stretch has to be wordless in the script as well. Two words that the script puts side by side and the film
            # a second apart are where the voice said something else: what was heard between them belongs to the line.
            said = (prev['tl'] if prev.get('tl') is not None else prev['t']) if prev else None    # where the script starts that word
            scripted = said is None or nxt is None or nxt['t'] is None or nxt['t'] - said >= GAP_S
            if timed and scripted and hi - lo >= GAP_S and t0 >= lo + edge_lo and t1 <= hi - edge_hi:
                gap = True                                       # heard where the script is silent
                if runs_on and sum(b['n'] for b in hB) < GAP_WORDS:
                    # A few words that run straight on from a scripted word: a recogniser that goes on writing after the
                    # last word of a line and a voice that goes on speaking look the same in a transcript. The film's
                    # level tells them apart. Over sound, or when the level cannot be read, they are words of the line,
                    # as they were when the stretch was counted from the script's word end with a margin.
                    silent, under, tail = in_silence(hB, follows)
                    gap = bool(silent)
            if gap:
                pass
            elif prev and nxt and prev['phase'] == nxt['phase']:
                phases = [prev['phase']]
            elif prev and (t0 is None or info[prev['phase']]['end'] is None or t0 <= info[prev['phase']]['end'] + PHASE_PAD):
                phases = [prev['phase']]
            elif nxt:
                phases = [nxt['phase']]
            elif prev:
                phases = [prev['phase']]
            for j in ib:
                hp[j] = None if gap else (phases[0] if phases else None)
        figs = [a for a in sA if a['fig']]
        terms = [a for a in sA if a['term']]
        hfigs = [b for b in hB if b['fig']]
        touches = 'figure' if figs else terms[0]['kind'] if terms else 'figure' if hfigs else None
        sentence = gap and sum(b['n'] for b in hB) >= GAP_WORDS      # that many words where the script is silent were spoken
        # the rule a difference fails by: a figure or a name of the script, a figure heard where the script has none, a sentence
        rule = 'figure' if figs else terms[0]['kind'] if terms else 'extra figure' if hfigs and not gap else 'sentence' if sentence else None
        verdict = 'fail' if rule else 'warn' if gap else 'listed'
        if not ia and rule and silent is None and hB[0]['t'] is not None:    # words where the script has none are about to
            silent, under, tail = in_silence(hB, follows)        # fail: was anything said there? Words written into silence
        if silent and verdict == 'fail':                         # never fail
            verdict = 'warn'
        if not ia and silent:                                    # nobody spoke them: no line and no film is charged with them
            ghost.update(ib)
            for j in ib:
                hp[j] = None
        ending = (verdict == 'listed' and len(sA) == len(hB) and bool(sA)
                  and all(a['k'] == b['k'] or _ending(a['k'], b['k']) for a, b in zip(sA, hB)))
        t = sA[0]['t'] if sA else hB[0]['t']
        phase = phases[0] if phases else None
        lo_i = max(first_of.get(phase, 0), (ia[0] if ia else d['at']) - 2)
        hi_i = (ia[-1] + 1 if ia else d['at']) + 2
        context = _words(A, [i for i in range(lo_i, min(hi_i, len(A))) if A[i]['phase'] == phase]) if phase is not None else ''
        diffs.append({'t': None if t is None else round(t, 2), 'clock': clock(t), 'phase': phase, 'kind': 'replace' if ia and ib else 'missing' if ia else 'extra',
                      'script': _shown(A, ia), 'heard': _shown(B, ib), 'context': context, 'touches': touches, 'verdict': verdict, 'rule': rule,
                      'figure': _words(A, [i for i in ia if A[i]['fig']]),
                      'start': any(first_of.get(a['phase']) == i for i, a in zip(ia, sA)), 'wordless': gap,
                      'silent': silent, 'under_speech_db': under, 'on_tail': tail, 'ending': ending, 'held': False, 'on_track': None,
                      'name': terms[0]['term'] if terms else None, 'n': max(sum(a['n'] for a in sA), sum(b['n'] for b in hB)),
                      '_a': list(ia), '_b': list(ib), '_at': d['at']})
    # per phase and overall
    off = offsets_of(A, B, C)
    offs = list(off.values())
    centre = statistics.median(offs) if offs else None
    rows, tot = [], {'a': 0, 'am': 0, 'b': 0, 'bm': 0}
    for name in names:
        ai = [i for i, a in enumerate(A) if a['phase'] == name]
        bi = [j for j in range(len(B)) if hp[j] == name]
        a_w, a_m = sum(A[i]['n'] for i in ai), sum(A[i]['n'] for i in ai if sa[i])
        b_w, b_m = sum(B[j]['n'] for j in bi), sum(B[j]['n'] for j in bi if sb[j])
        st, en = info[name]['start'], info[name]['end']
        silent = bool(ai) and a_m == 0 and st is not None and en is not None and not any(     # no word of it matched, and nothing
            b['t'] is not None and st - PHASE_PAD <= b['t'] <= en + PHASE_PAD for b in B)    # at all was heard while it runs
        own = [off[i] for i in ai if i in off]
        match = (a_m + b_m) / float(a_w + b_w) if a_w + b_w else 1.0
        slips = max(a_w - a_m, b_w - b_m)
        rows.append({'name': name, 'voice': info[name]['voice'], 'start': st, 'end': en, 'words': a_w, 'heard_as_written': a_m, 'heard': b_w,
                     'match': round(match, 3), 'differ': slips, 'silent': silent, 'held': False,
                     'heard_text': _said(text, B, bi) if text is not None else _words(B, bi),
                     'fails': silent or (match < float(cfg['per_phase']) - 1e-9 and slips >= SLIPS),
                     'offset_ms': round(1000.0 * statistics.median(own), 1) if own else None, 'offset_words': len(own),
                     'apart_ms': round(1000.0 * (statistics.median(own) - centre), 1) if own else None})    # against the rest of the film
        tot['a'] += a_w; tot['am'] += a_m
    tot['bm'] = sum(B[j]['n'] for j in range(len(B)) if sb[j])

    def film_match():
        tot['b'] = sum(b['n'] for j, b in enumerate(B) if j not in ghost)     # words written into silence are not heard words
        return (tot['am'] + tot['bm']) / float(tot['a'] + tot['b']) if tot['a'] + tot['b'] else 1.0
    overall = film_match()
    if overall < float(cfg['overall']) - 1e-9:                   # the film is about to fail on its match: the few words in a
        for x in diffs:                                          # wordless stretch whose level was not read yet - was anything said?
            if x['kind'] == 'extra' and x['wordless'] and x['silent'] is None and x['t'] is not None:
                quiet, under, tail = in_silence([B[j] for j in x['_b']], False)
                x.update(silent=quiet, under_speech_db=under, on_tail=tail)
                if quiet:
                    ghost.update(x['_b'])
        overall = film_match()
    stale = [n for n in names if info[n]['marks'] >= 3 and info[n]['located'] < 0.8 * info[n]['marks']]
    starts = []
    for n in names:
        if bad_initial and info[n]['first'] in bad_initial.get(n, ()):
            starts.append({'phase': n, 't': info[n]['start'], 'clock': clock(info[n]['start']), 'word': info[n]['first']})
    how = [x for x in sa if x]
    return {'phases': rows, 'overall': round(overall, 3), 'words': tot['a'], 'heard_as_written': tot['am'], 'heard': tot['b'],
            'differences': sorted(diffs, key=lambda d: (d['t'] is None, d['t'] or 0.0)), 'accepted': C['accepted'],
            'reconciled': sum(1 for x in how if x in ('joined', 'read')),
            'figures': {'script': sum(1 for a in A if a['fig']), 'heard_as_written': sum(1 for i, a in enumerate(A) if a['fig'] and sa[i])},
            'names': {'script': sum(1 for a in A if a['term']), 'heard_as_written': sum(1 for i, a in enumerate(A) if a['term'] and sa[i])},
            'sync': {'n': len(offs), 'median_ms': round(1000.0 * centre, 1) if offs else None,
                     'p95_ms': round(1000.0 * sorted(abs(o - centre) for o in offs)[min(len(offs) - 1, int(len(offs) * 0.95))], 1) if offs else None,
                     'timed': sum(1 for a in A if a['t'] is not None and not a['est']),
                     'reference': None, 'track': None, 'lag_ms': None, 'lag_n': 0, 'offset_ms': None, 'offset_n': 0, 'why': None},
            'stale_timing': stale, 'bad_starts': starts,
            'unvoiced': [n for n in names if info[n]['start'] is None]}


def lexicon_report(A, sa, groups, info, voices):
    """[{written, uses, heard_as_written, voices}]: every listed spelling the film speaks, and whether it was heard."""
    out = []
    for g in groups:
        if g['kind'] != 'spelling':
            continue
        hit = [i for i, a in enumerate(A) if a['term'] == g['label'] and a['k'] == g['key']]
        if hit:
            roles = sorted({info[A[i]['phase']]['voice'] for i in hit if A[i]['phase'] in info})
            out.append({'written': g['label'], 'uses': len(hit), 'heard_as_written': sum(1 for i in hit if sa[i]),
                        'voices': [voices.get(r, r) for r in roles if r]})
    return out


def bad_initials(lexicon, voices, rows):
    """{phase: set of words}: the words pronunciation.json says the phase's voice garbles at the start of a line."""
    blocks = dict(lexicon_blocks(lexicon, voices))
    out = {}
    for r in rows:
        words = set()
        for vid in ('all', r['voice'], voices.get(r['voice'])):
            b = blocks.get(vid) if vid else None
            if isinstance(b, dict) and isinstance(b.get('bad_initial'), list):
                words |= {str(w).lower() for w in b['bad_initial'] if isinstance(w, str)}
        if words:
            out[r['name']] = words
    return out


# ---------------------------------------------------------------- the check
def enough(words):
    """How many words have to carry an offset before a median over them is reported."""
    return min(8, max(1, (words + 1) // 2))


def against_track(project, name, cfg, WS, A, off, groups, accept, english, model, transcriber, fresh, need, lead=0.0, is_track=False):
    """(sync, witness). sync is what the sync row holds the film against: the same narration heard on its own track,
    vo_<name>.mp3. The word times were written with that track, so what the recogniser reads off them there is its own
    lag for this voice, and the film's offset is what is left when that is taken out, word by word. The track starts at
    narration time zero, so its words are moved by `lead` onto the film clock first.
    {reference: 'track' | 'self' | None, track, lag_ms, lag_n, offset_ms, offset_n, why}.
    witness is the same transcript as a second hearing of the words: {sa: how each script atom was heard on the track,
    extra: the places where the track has words the script does not}; None when the track was not read."""
    rel = 'vo_%s.mp3' % name
    path = os.path.join(project, rel)
    out = {'reference': None, 'track': rel, 'lag_ms': None, 'lag_n': 0, 'offset_ms': None, 'offset_n': 0, 'why': None}
    if not os.path.isfile(path):
        return dict(out, why='%s is not in the project' % rel), None
    if is_track:                                                 # the track itself was checked: there is nothing to take out
        return dict(out, reference='self'), None
    try:
        words, _meta = heard_words(path, project, cfg, model, transcriber, fresh, 'voice_heard_track.json')
    except NoAudio:
        return dict(out, why='%s could not be read' % rel), None
    text, spans = heard_text([[w[0], w[1] + lead, w[2] + lead] + list(w[3:]) for w in words] if lead else words)
    B = collapse(atoms_of(WS, text, spans, None, english), groups)
    Ct = compare(A, B, accept)
    witness = {'sa': Ct['sa'], 'extra': set(d['at'] for d in Ct['diffs'] if not d['a'])}
    on_track = offsets_of(A, B, Ct)
    both = [off[i] - on_track[i] for i in off if i in on_track]
    out.update(lag_ms=round(1000.0 * statistics.median(on_track.values()), 1) if on_track else None, lag_n=len(on_track), offset_n=len(both))
    if len(both) < need:
        return dict(out, why='too few words of %s matched the script (%d)' % (rel, len(both))), witness
    return dict(out, reference='track', offset_ms=round(1000.0 * statistics.median(both), 1)), witness


def second_reading(R, info):
    """[(phase, t0, t1)]: the phases to transcribe once more on their own, before they fail on missing words. A phase
    is one of them when nothing was heard in it, when it is under the limit and fewer words were heard in it than it
    has, or when a figure or a name of it was not heard at all. A recogniser reads the film in windows of 30 seconds
    and can drop the words of a line that lies across the end of one; read on its own the line is whole. The window
    is the phase, a quarter of a second wider on each side, kept clear of the phases next to it. At most REREAD_MAX
    phases, those with the most words missing first: a film with more is not a film with a dropped line."""
    by_name = {p['name']: p for p in R['phases']}
    want = [p['name'] for p in R['phases'] if p['silent'] or (p['fails'] and p['heard'] < p['words'])]
    for d in R['differences']:
        if d['verdict'] == 'fail' and d['kind'] == 'missing' and d['phase'] not in want:
            want.append(d['phase'])
    want = [n for n in want if n in by_name and by_name[n]['start'] is not None and by_name[n]['end'] is not None]
    want = sorted(want, key=lambda n: by_name[n]['heard'] - by_name[n]['words'])[:REREAD_MAX]
    spans = sorted((info[n]['start'], info[n]['end']) for n in info if info[n]['start'] is not None and info[n]['end'] is not None)
    out = []
    for n in sorted(want, key=lambda n: by_name[n]['start']):
        st, en = by_name[n]['start'], by_name[n]['end']
        before = [e for s, e in spans if s < st and e <= en]
        after = [s for s, e in spans if s > st]
        t0 = max(0.0, st - PHASE_PAD, max(before) if before and max(before) < st else 0.0)
        t1 = min([en + PHASE_PAD] + ([min(after)] if after and min(after) > en else []))
        if t1 - t0 >= 0.3:
            out.append((n, round(t0, 3), round(t1, 3)))
    return out


def word_phases(spans, A, B, C):
    """[phase or None] for every heard word: the phase of the script wording it was matched to."""
    starts = [sp[0] for sp in spans]
    out = [None] * len(spans)
    for j, b in enumerate(B):
        i = C['own'].get(j)
        if C['sb'][j] and i is not None:
            k = max(0, bisect.bisect_right(starts, b['s']) - 1)
            while k < len(spans) and spans[k][0] < b['e']:
                if spans[k][1] > b['s']:
                    out[k] = A[i]['phase']
                k += 1
    return out


def spliced(words, parts, owner=None, order=None):
    """The heard words with those of each stretch (phase, t0, t1, new words) replaced by its second reading. A word
    that the first reading timed inside the stretch and matched to another phase stays: a recogniser that drops part
    of a line can put the last word of the line before it there. It is moved to the edge of the stretch it came
    from, so that it does not land between the words of the second reading."""
    out = []
    for k, w in enumerate(words):
        hit = [p for p in parts if p[1] <= w[1] < p[2]]
        if not hit:
            out.append(w)
        elif owner and owner[k] is not None and owner[k] != hit[0][0]:
            edge = hit[0][1] - 0.001 if (order or {}).get(owner[k], 0) < (order or {}).get(hit[0][0], 0) else hit[0][2]
            out.append([w[0], edge, edge] + list(w[3:]))
    for _name, _t0, _t1, new in parts:
        out += new
    return sorted(out, key=lambda w: w[1])


def phase_score(R, name):
    """How well one phase was read: fewer failing items first, then the higher match."""
    p = [x for x in R['phases'] if x['name'] == name][0]
    fails = sum(1 for d in R['differences'] if d['phase'] == name and d['verdict'] == 'fail') + (1 if p['fails'] else 0)
    return (-fails, p['match'])


def check(ctx, transcriber=None, fresh=False):
    """{state, ...}: 'absent' | 'off' | 'bad' | 'none' | 'idle' | 'missing' | 'done'. Only 'done' carries findings."""
    state, cfg = settings(ctx)
    if state != 'on':
        return {'state': state}
    why = bad_config(cfg)
    if why:
        return {'state': 'bad', 'why': why}
    project = ctx.get('project') or '.'
    name = str(ctx.get('name') or (ctx.get('cfg') or {}).get('name') or 'film')
    vo = ctx.get('vo_phases') if isinstance(ctx.get('vo_phases'), dict) else None
    marks = spoken_words(ctx)                                    # the voice's own tokens: ctx['spoken'] when the runner gives it
    marks = marks if isinstance(marks, dict) else None
    ctx = dict(ctx, vo_phases=vo, words=marks, spoken=marks)
    try:
        WS = _tool(project)
    except ImportError:
        return {'state': 'missing', 'why': 'tools/wording_sheet.py (the reader of figures)'}
    rows, voices, note = script_rows(ctx, WS)
    if not rows:
        if note and 'could not be loaded' in note:               # a script that is there and cannot be read is not a silent film
            return {'state': 'missing', 'why': 'a readable vo_script.py (%s)' % note}
        return {'state': 'none', 'why': 'no narration in this film (%s)' % (note or 'vo_script.py has no phases for "%s"' % name)}
    film = ctx.get('film')
    if not film or not os.path.exists(film):
        return {'state': 'missing', 'why': 'the film (%s)' % (os.path.basename(str(film)) if film else 'no path')}
    named = (ctx.get('cfg') or {}).get('glossary')
    named = named.strip() if isinstance(named, str) and named.strip() else None
    glossary, bad = names_file(project, named or 'glossary.json', bool(named))
    lexicon, bad2 = names_file(project, 'pronunciation.json', False)
    if bad or bad2:
        return {'state': 'missing', 'why': bad or bad2}
    model = None
    if transcriber is None:
        if not have_engine():
            return {'state': 'idle', 'why': 'the speech-recognition package (faster-whisper) is not installed'}
        model, label, configured = model_dir(cfg, project)
        if model is None:
            return {'state': 'missing' if configured else 'idle', 'why': label}
        size, size_from = model_size(model, label)
    else:                                                        # a test double says its size, or is named for one
        size, size_from = (transcriber.size, 'the test double') if getattr(transcriber, 'size', None) else model_size(None, getattr(transcriber, 'name', ''))
    cfg = dict(cfg, language=cfg['language'].strip().lower())
    try:
        words, meta = heard_words(film, project, cfg, model, transcriber, fresh)
    except NoAudio as e:
        return {'state': 'missing', 'why': 'the sound of the film (%s)' % e}
    except ValueError as e:                                      # the recogniser does not take this language code
        return {'state': 'bad', 'why': 'qa.json voice_check.language "%s": %s' % (cfg['language'], ' '.join(str(e).split())[:110])}
    except (ImportError, RuntimeError) as e:
        if not cfg['speech_filter']:
            raise
        return {'state': 'missing', 'why': "the recogniser's speech filter, which qa.json voice_check.speech_filter switches on (%s)" % ' '.join(str(e).split())[:110]}
    track = os.path.join(project, 'vo_%s.mp3' % name)
    is_track = os.path.isfile(track) and (os.path.abspath(track) == os.path.abspath(film) or sha256_of(track) == meta['sha256'])
    lead = 0.0 if is_track else float(cfg['lead_s'])             # the narration track itself starts at narration time zero
    english = (engine_language(cfg['language']) or str(meta.get('detected') or '')).startswith('en')
    A, info = script_atoms(WS, rows, vo, marks, english, lead)
    groups = term_groups(WS, glossary, lexicon, voices, english)
    A = collapse(A, groups)
    accept, unspoken = accept_rows(WS, cfg, english, groups)
    bad_start = bad_initials(lexicon, voices, rows)
    kept = []

    def sound():
        """The film's levels, read once and only when a finding needs them."""
        if not kept:
            read = getattr(transcriber, 'levels', None) if transcriber is not None else film_levels
            kept.append(read(film) if read else None)
        return kept[0]

    def reading(heard):
        text, spans = heard_text(heard)
        B = collapse(atoms_of(WS, text, spans, None, english), groups)
        C = compare(A, B, accept)
        return text, B, C, judge(A, B, C, info, cfg, bad_start, unspoken, text, sound), spans

    text, B, C, R, spans = reading(words)
    again = []
    parts = second_reading(R, info)
    if parts:                                                    # before a phase fails on missing words: once more, on its own
        got = heard_again(film, project, cfg, model, transcriber, parts, meta.get('detected'))
        parts = [(n, t0, t1, got[n]) for n, t0, t1 in parts if n in got]
        if parts:
            owner, order = word_phases(spans, A, B, C), {n: k for k, n in enumerate(info)}
            trial = reading(spliced(words, parts, owner, order))
            better = [p[0] for p in parts if phase_score(trial[3], p[0]) > phase_score(R, p[0])]
            again = [{'phase': n, 'from': t0, 'to': t1, 'counts': n in better, 'first_heard': []} for n, t0, t1, _new in parts]
            if better:
                first = R
                words = spliced(words, [p for p in parts if p[0] in better], owner, order)
                text, B, C, R, spans = trial if len(better) == len(parts) else reading(words)
                # A figure or a name that the first reading heard as something else and the second as written: the two
                # readings disagree about the voice, not about dropped words. The better one counts and the other stays
                # on record, for the list of places worth an ear.
                for x in again:
                    if x['counts']:
                        now = {(d['script'], d['rule']) for d in R['differences'] if d['phase'] == x['phase'] and d['verdict'] == 'fail'}
                        x['first_heard'] = [{k: d[k] for k in ('t', 'clock', 'script', 'heard', 'rule')} for d in first['differences']
                                            if d['phase'] == x['phase'] and d['verdict'] == 'fail' and d['kind'] == 'replace' and (d['script'], d['rule']) not in now]
    R.update(state='done', film=os.path.basename(film), sha256=meta['sha256'], name=name, model=meta['model'], language=cfg['language'],
             reused=meta['reused'], audio_s=meta.get('audio_s'), limits={k: cfg[k] for k in ('per_phase', 'overall', 'offset_ms')}, script_note=note,
             lexicon=lexicon_report(A, C['sa'], groups, info, voices), heard_text=' '.join(text.split()),
             have_times=bool(vo) and bool(marks), second_reading=again, speech_filter=cfg['speech_filter'],
             model_size=size or 'unknown', model_size_from=size_from, decides=decides(size, cfg), trust_model=cfg['trust_model'])
    R['sync']['lead_s'] = lead
    witness = None
    if R['have_times'] and R['sync']['n'] >= enough(R['words']):
        sync, witness = against_track(project, name, cfg, WS, A, offsets_of(A, B, C), groups, accept, english, model, transcriber, fresh,
                                      enough(R['words']), lead, is_track)
        R['sync'].update(sync)
    for d in R['differences']:                                   # the narration track as a second witness of the words
        ia, at = d.pop('_a'), d.pop('_at')
        d.pop('_b', None)
        if witness is not None:
            sa = witness['sa']
            as_written = all(sa[i] for i in ia) if ia else (at not in witness['extra'] and (at == 0 or sa[at - 1]) and (at >= len(sa) or sa[at]))
            d['on_track'] = 'as written' if as_written else 'differs'
    if not R['decides']:                                         # a tiny or a base model lists what it finds and does not fail
        for d in R['differences']:
            if d['verdict'] == 'fail':
                d.update(verdict='warn', held=True)
        for p in R['phases']:
            if p['fails']:
                p.update(fails=False, held=True)
    last = max([a['t'] for a in A if a['t'] is not None] or [0.0])
    R['short_audio'] = bool(meta.get('audio_s')) and meta['audio_s'] < last - 0.5
    R['note'] = note_text(R)
    _report(ctx, R)
    return R


def ear_list(R):
    """The places worth a person's ear: every difference that is not a format, a spelling or a compound, then every
    line that starts on a word its voice is known to garble."""
    out = []
    for d in R['differences']:
        if d['kind'] == 'extra':
            what = '"%s" %s' % (d['heard'], 'was written by the recogniser where the film is silent' + (' after the tail of the word before it' if d['on_tail'] else '')
                                if d['silent'] else 'was heard in a wordless stretch' if d['wordless']
                                else 'was heard and is not in the script (after "%s")' % d['context'] if d['context'] else 'was heard and is not in the script')
        elif d['kind'] == 'missing':
            what = '"%s" was not heard (in "%s")' % (d['script'], d['context'])
        else:
            what = ('"%s" was heard as "%s"' % (d['script'], d['heard']) + (': only the ending differs' if d['ending'] else '')
                    + (' (in "%s")' % d['context'] if d['context'] and d['context'] != d['script'] else ''))
        if d['start'] and d['kind'] != 'extra':
            what += ', at the start of the line'
        if d['on_track'] == 'as written':                        # the same model heard the script's wording on the narration track
            what += '; the narration track has no such words' if d['kind'] == 'extra' else '; heard as written on the narration track'
        out.append({'t': d['t'], 'clock': d['clock'], 'phase': d['phase'], 'what': what, 'verdict': d['verdict'], 'ending': d['ending'],
                    'on_track': d['on_track']})
    for x in R.get('second_reading') or []:                      # the better of two readings counts; where they disagreed on a
        for f in x.get('first_heard') or []:                     # figure or a name, a person's ear settles it
            out.append({'t': f['t'], 'clock': f['clock'], 'phase': x['phase'], 'verdict': 'listed', 'ending': False, 'on_track': None,
                        'what': '"%s" was heard as "%s" in the first reading of the line, and as written when the line was read again on its own' % (
                            f['script'], f['heard'])})
    for s in R['bad_starts']:
        out.append({'t': s['t'], 'clock': s['clock'], 'phase': s['phase'], 'verdict': 'listed', 'ending': False, 'on_track': None,
                    'what': 'the line starts on "%s", a word pronunciation.json lists as garbled at the start of a line' % s['word']})
    return sorted(out, key=lambda e: (e['ending'], e['t'] is None, e['t'] or 0.0))      # a dropped or added ending is the least of them


def note_text(R):
    """The paragraph for the delivery notes."""
    s = R['sync']
    if s['reference'] == 'track':
        sync = ', median offset %s ms against the narration track over %d words' % (signed(s['offset_ms']), s['offset_n'])
    elif s['median_ms'] is not None:
        sync = ', median offset %s ms over %d words (the recogniser\'s own lag is in that figure)' % (signed(s['median_ms']), s['n'])
    else:
        sync = ''
    lines = ['Narration transcribed from the finished film and compared with the script (measured, not heard by a person): '
             '%d of %d words heard as written, match %.2f%s.' % (R['heard_as_written'], R['words'], R['overall'], sync)]
    if R['reconciled'] or R['accepted']:
        lines.append('%d differences of number format, spelling or compounding were reconciled%s.' % (
            R['reconciled'], '; %d recogniser spellings were accepted by a person (qa.json voice_check.accept)' % len(R['accepted']) if R['accepted'] else ''))
    if not R['decides']:
        lines.append('The recogniser model is of the %s size. Such a model mishears more than a larger one, so what it found is listed '
                     'here and fails nothing; a model of at least the %s size decides.' % (R['model_size'], DECIDES))
    ears = ear_list(R)
    if ears:
        lines.append('%d %s worth your ear:' % (len(ears), 'place is' if len(ears) == 1 else 'places are'))
        lines += ['- %s %s' % (e['clock'], e['what']) for e in ears]
    else:
        lines.append('No wording needs a listen. Delivery, warmth and emphasis are not measured by a transcript.')
    return '\n'.join(lines)


def _report(ctx, R):
    try:
        d = os.path.join(ctx.get('project') or '.', 'out', 'qa')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'voice_check.json'), 'w', encoding='utf-8') as fh:
            json.dump(dict(R, worth_your_ear=ear_list(R)), fh, indent=1, sort_keys=True, ensure_ascii=False)
            fh.write('\n')
        with open(os.path.join(d, 'voice_check.txt'), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(R['note'] + '\n')
    except (OSError, TypeError, ValueError):
        pass


def _cut(items, n, width):
    s = ' | '.join(items[:n])
    more = len(items) - n
    return (s if len(s) <= width else s[:width - 3] + '...') + (' (+%d more in out/qa/voice_check.json)' % more if more > 0 else '')


def finding(d):
    """The sentence for a difference that fails, or that would with a model that decides."""
    where = "%s '%s'" % (d['clock'], d['phase']) if d['phase'] else d['clock']
    if d['rule'] == 'sentence':
        return '%s %d words were heard where the script is silent: "%s"' % (d['clock'], d['n'], d['heard'][:60])
    if d['rule'] == 'figure':
        return '%s the figure "%s" %s' % (where, d['figure'], 'was heard as "%s"' % d['heard'] if d['heard'] else 'was not heard')
    if d['rule'] == 'extra figure':
        return '%s "%s" was heard%s and the script has no figure there' % (where, d['heard'], ' for "%s"' % d['script'] if d['script'] else '')
    return '%s the %s "%s" %s' % (where, 'name' if d['rule'] == 'name' else 'spelling of', d['name'],
                                  'was heard as "%s"' % d['heard'] if d['heard'] else 'was not heard')


def row_heard(R):
    """(ok, detail). `fails` fail the row. `held` are the same findings made by a model that does not decide: they are
    listed in a warn:. A finding the film's sound contradicts (words written into silence) is a warn: too."""
    L, fails, held, warns = R['limits'], [], [], []
    for d in R['differences']:
        if d['verdict'] == 'fail':
            fails.append(finding(d))
        elif d['held']:
            held.append(finding(d))
        elif d['silent']:
            warns.append('%s the recogniser wrote "%s" where the film is silent%s (%.0f dB under its speech level): nobody spoke it' % (
                d['clock'], d['heard'][:60], ' after the tail of the word before it' if d['on_tail'] else '', d['under_speech_db']))
        elif d['verdict'] == 'warn':
            warns.append('%s "%s" was heard in a wordless stretch' % (d['clock'], d['heard']))
    for p in R['phases']:
        if p['fails'] or p['held']:
            (fails if p['fails'] else held).append(
                "'%s': nothing was heard between %.1f and %.1f s" % (p['name'], p['start'], p['end']) if p['silent'] else
                "'%s' match %.2f, under %.2f (%d of %d words differ)" % (p['name'], p['match'], L['per_phase'], p['differ'], p['words']))
    if R['overall'] < float(L['overall']) - 1e-9:
        (fails if R['decides'] else held).append('overall match %.2f, under %.2f (%d of %d words heard as written, %d heard)' % (
            R['overall'], L['overall'], R['heard_as_written'], R['words'], R['heard']))
    if held:
        warns.insert(0, '%d finding%s of a %s model, which lists and does not fail (a model of at least the %s size decides; qa.json voice_check '
                        '"trust_model": true makes these fail): %s' % (len(held), '' if len(held) == 1 else 's', R['model_size'], DECIDES, _cut(held, 4, 420)))
    if R['stale_timing']:
        warns.append('the word timings of %s do not match vo_script.py: the line was edited after it was voiced' % ', '.join("'%s'" % n for n in R['stale_timing'][:4]))
    if R['have_times'] and R['unvoiced'] and len(R['unvoiced']) < len(R['phases']):
        warns.append('%s in vo_script.py and %s no start on the narration clock (vo/%s_phases.json): a line that was added after the narration was made' % (
            ', '.join("'%s'" % n for n in R['unvoiced'][:4]) + (' is' if len(R['unvoiced']) == 1 else ' are'), 'has' if len(R['unvoiced']) == 1 else 'have', R['name']))
    if R['short_audio']:
        warns.append('the audio is %.1f s long and ends before the narration does' % R['audio_s'])
    if R['script_note']:
        warns.append(R['script_note'])
    tail = '  warn: ' + _cut(warns, 3, 300 + (len(warns[0]) if held else 0)) if warns else ''
    src = '[%s%s%s; out/qa/voice_check.json]' % (
        R['model'], '' if R['decides'] else ', %s size: lists, does not fail; a model of at least the %s size decides' % (R['model_size'], DECIDES),
        ', stored transcript' if R['reused'] else '')
    if fails:
        return False, _cut(fails, 4, 420) + ' -> ' + HINT + tail[:240] + ' ' + src
    low = min(R['phases'], key=lambda p: p['match'])
    ears = [e for e in ear_list(R) if e['verdict'] == 'listed']
    twice = [x['phase'] for x in R['second_reading'] if x['counts']]
    detail = '%d of %d words heard as written, match %.2f (limit %.2f); %d phases, lowest \'%s\' %.2f (limit %.2f); %d of %d figures and %d of %d names heard as written' % (
        R['heard_as_written'], R['words'], R['overall'], L['overall'], len(R['phases']), low['name'], low['match'], L['per_phase'],
        R['figures']['heard_as_written'], R['figures']['script'], R['names']['heard_as_written'], R['names']['script'])
    if R['reconciled']:
        detail += '; %d formats, spellings and compounds reconciled' % R['reconciled']
    if R['accepted']:
        detail += '; %d accepted in qa.json: %s' % (len(R['accepted']), _cut([('"%s" for "%s" (%s)' % (a['heard'], a['script'], a['reason'])) if a['script'] else
                                                                            ('"%s" where nobody speaks (%s)' % (a['heard'], a['reason'])) for a in R['accepted']], 2, 160))
    if twice:
        detail += '; %s read a second time on %s own: the first reading had dropped words' % (
            ', '.join("'%s'" % n for n in twice[:4]) + (' was' if len(twice) == 1 else ' were'), 'its' if len(twice) == 1 else 'their')
    if ears:
        detail += '; %d worth your ear: %s' % (len(ears), _cut(['%s %s' % (e['clock'], e['what']) for e in ears], 3, 260))
    return True, detail + tail + ' ' + src


def row_sync(R, name):
    """The film's narration against its word times. A recogniser has a lag of its own, larger than the limit and
    different for every model, so the film is held to the limit against its own narration track, where that lag was
    measured; without the track the bare offset is held to LAG_MS and the row says so."""
    s, limit = R['sync'], float(R['limits']['offset_ms'])
    if not R['have_times'] or not s['timed']:
        return False, 'configured but an input is missing: the scripted word times (vo/%s_phases.json and vo/%s_words.json)' % (name, name)
    if s['n'] < enough(R['words']):
        return False, 'not measurable: %d of %d scripted words matched a heard word one to one (the voice heard row says why)' % (s['n'], R['words'])
    apart = [(p['name'], p['apart_ms'], p['offset_words']) for p in R['phases']
             if p['apart_ms'] is not None and p['offset_words'] >= PHASE_WORDS and abs(p['apart_ms']) > max(PHASE_X * limit, PHASE_MS)]
    warns = []
    if apart:
        warns.append(_cut(["'%s' sits %s ms off the rest of the film (%d words)" % (n, signed(v), k) for n, v, k in apart], 3, 240) + ': its timing may be older than its take')
    lands = lambda v: 'early' if v > 0 else 'late'
    side = lambda v: 'later' if v > 0 else 'earlier'
    secs = lambda v: ('%.2f' % v).rstrip('0').rstrip('.')
    clock_note = ', on a narration clock that starts %s s into the film (lead_s)' % secs(s['lead_s']) if s['lead_s'] else ''

    def lead_in(ms, against):
        """The sentence for an offset that looks like a lead-in: the narration comes later than its clock says by more
        than any recogniser lags, and by about the same in every phase. The row still fails: it cannot know whether
        the pictures were built on the later clock. It names the key that says so. None for any other offset."""
        if ms <= LAG_MS or apart:
            return None
        return ('the narration is heard %.0f ms later %s, and by about the same in every phase: the film seems to have a lead-in, a stretch '
                'before its narration clock starts. If the pictures were built on that later clock, set qa.json voice_check.lead_s to %s (the film '
                'time at which the narration clock starts) and run again. If they were not, the narration sits that late in the mix -> %s' % (
                    ms, against, secs(s['lead_s'] + round(ms / 1000.0, 2)), HINT_SYNC))
    if s['reference'] == 'track':
        if abs(s['lag_ms']) > LAG_MS + 1e-9:
            return False, ('the narration track %s is heard %.0f ms %s than its own word times say (median over %d words): no recogniser lags that '
                           'far (%.0f ms is the most this row allows one), so the timing files are not from this track -> %s' % (
                               s['track'], abs(s['lag_ms']), side(s['lag_ms']), s['lag_n'], LAG_MS, HINT_TRACK))
        if abs(s['offset_ms']) > limit + 1e-9:
            return False, lead_in(s['offset_ms'], 'in the film than on its own track %s (median over %d words)' % (s['track'], s['offset_n'])) or (
                'the narration is heard %.0f ms %s in the film than on its own track %s (median over %d words, limit %.0f ms; the '
                'recogniser\'s own lag of %s ms is taken out): every word-keyed cut, highlight and caption lands %s -> %s%s' % (
                    abs(s['offset_ms']), side(s['offset_ms']), s['track'], s['offset_n'], limit, signed(s['lag_ms']), lands(s['offset_ms']), HINT_SYNC,
                    '  warn: ' + warns[0] if warns else ''))
        return True, ('median offset %s ms against the narration track %s over %d words (limit %.0f ms)%s; the recogniser reads this voice '
                      '%s ms off its word times, measured on the track and taken out%s' % (
                          signed(s['offset_ms']), s['track'], s['offset_n'], limit, clock_note, signed(s['lag_ms']), '  warn: ' + warns[0] if warns else ''))
    if abs(s['median_ms']) > LAG_MS + 1e-9:
        return False, lead_in(s['median_ms'], 'than its word times say (median over %d words)' % s['n']) or (
            'the narration is heard %.0f ms %s than its word times say (median over %d words): more than a recogniser\'s own lag '
            '(%.0f ms is the most this row allows one): every word-keyed cut, highlight and caption lands %s -> %s%s' % (
                abs(s['median_ms']), side(s['median_ms']), s['n'], LAG_MS, lands(s['median_ms']), HINT_SYNC, '  warn: ' + warns[0] if warns else ''))
    if s['reference'] == 'self':
        return True, ('median offset %s ms over %d matched words on the narration track itself: that is the recogniser\'s own lag for this '
                      'voice (held to %.0f ms; 95 %% of the words within %.0f ms of it). The film is held to %.0f ms against this track%s' % (
                          signed(s['median_ms']), s['n'], LAG_MS, s['p95_ms'], limit, '  warn: ' + warns[0] if warns else ''))
    warns.insert(0, 'held to %.0f ms and not to %.0f: %s, so the recogniser\'s own lag could not be measured and taken out' % (
        LAG_MS, limit, s['why'] or 'vo_%s.mp3 was not read' % name))
    return True, 'median offset %s ms over %d matched words (95 %% of the words within %.0f ms of it)  warn: %s' % (
        signed(s['median_ms']), s['n'], s['p95_ms'], ' | '.join(warns))


def run(ctx, transcriber=None, fresh=False):
    try:
        R = check(ctx, transcriber, fresh)
        st = R['state']
        if st == 'absent':
            return [(n, True, SKIP) for n in GATE_NAMES]
        if st == 'off':
            return [(n, True, 'switched off in qa.json') for n in GATE_NAMES]
        if st == 'bad':
            return [(n, False, R['why']) for n in GATE_NAMES]
        if st == 'none':
            return [(n, True, R['why'] + ' - skipped') for n in GATE_NAMES]
        if st == 'idle':
            return [(n, True, 'warn: not run - %s. The narration was measured, not heard' % R['why']) for n in GATE_NAMES]
        if st == 'missing':
            return [(n, False, 'configured but an input is missing: %s' % R['why']) for n in GATE_NAMES]
        return [('voice heard',) + row_heard(R), ('voice sync',) + row_sync(R, R['name'])]
    except Exception as e:                                       # a broken gate is a failed gate, one row per name
        return [(n, False, 'gate crashed: %s: %s' % (type(e).__name__, str(e)[:160])) for n in GATE_NAMES]


# ---------------------------------------------------------------- selftest
VO = '''VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%%"), "analyst": ("en-GB-AcmeTwoNeural", "+0%%"),
          "lead": ("en-GB-AcmeOneNeural", "+0%%")}
SCENES = {"film": {"gap": 0.45, "phases": [
%s]}}
PLACED = {}
'''
LINES = [
    ('hook', 'narrator', 'Three depots send their late orders to Acme Console before nine thirty. Order six eighteen left gate zero four a hundred minutes late.'),
    ('nb', 'analyst', 'The notebook counts forty-one late orders, ninety-two percent of them on one route. The route is twenty-three hundred and forty metres of dockside lanes.'),
    ('ask', 'lead', 'Which carriers passed the colour limit first?'),
    ('answer', 'analyst', 'Acme Data Cloud runs the S Q L in three point five seconds. Order four two six is the forty-second row, and the check-in colour is grey.'),
    ('close', 'narrator', 'Depots report every night.'),
]
HEARD_OK = {
    'hook': 'Three depots send their late orders to Acme Console before 9.30. Order 618 left gate 04 100 minutes late.',
    'nb': 'The notebook counts 41 late orders, 92% of them on one route. The route is 2,340 meters of dock side lanes.',
    'ask': 'Which carriers past the color limit 1st?',
    'answer': 'Acme Datacloud runs the SQL in 3.5 seconds. Order for 26 is the 42nd row, and the check in color is gray.',
    'close': 'Depot support every night.',
}
GLOSSARY = {'terms': [{'name': 'Acme Data Cloud', 'short': 'Data Cloud', 'after_first': ['the platform'], 'never': ['ADC'],
                       'say': 'Acme Data Cloud', 'display': 'Acme Data Cloud'},
                      {'name': 'Acme Console'}],
            'spoken': {'API': 'A P I'}, 'retired': []}
LEXICON = {'all': {'say': {'SQL': 'S Q L'}, 'bad_initial': ['three']}, 'voices': {'en-GB-AcmeTwoNeural': {'say': {}, 'bad_initial': ['gate']}}}


def _toks(text):
    return [w for w in text.split() if re.search(r'[^\W_]', w)]


def _fixture(root, lines=None, qa=None, glossary=GLOSSARY, lexicon=LEXICON, gap=0.45, gaps=None, marks=True, track=True):
    """A project in `root`: vo_script.py, the narration clock (a word every 0.38 s from 0.1 s into its phase), film.json,
    qa.json, the glossary, the lexicon, a stand-in film file and a stand-in narration track. Returns the gate's ctx."""
    lines = LINES if lines is None else lines
    os.makedirs(os.path.join(root, 'vo'), exist_ok=True)
    os.makedirs(os.path.join(root, 'out'), exist_ok=True)
    phases, words, t = [], {}, 0.7
    for name, voice, text in lines:
        toks = _toks(text)
        words[name] = [{'t': round(0.1 + i * 0.38, 3), 'w': w.strip('.,?!:;')} for i, w in enumerate(toks)]
        dur = round(0.1 + len(toks) * 0.38 + 0.4, 3)
        phases.append({'name': name, 'start': round(t, 3), 'dur': dur})
        t += dur + (gaps or {}).get(name, gap)
    vo = {'total': round(t, 3), 'phases': phases}
    body = ''.join('    {"name": %r, "voice": %r, "text": %r},\n' % ln for ln in lines)
    files = {'vo_script.py': VO % body, 'film.json': json.dumps({'name': 'film', 'output': 'out/Acme_Film.mp4'}),
             'qa.json': json.dumps(qa if qa is not None else {'voice_check': {}})}
    if marks:
        files['vo/film_phases.json'] = json.dumps(vo)
        files['vo/film_words.json'] = json.dumps(words)
    if glossary is not None:
        files['glossary.json'] = json.dumps(glossary)
    if lexicon is not None:
        files['pronunciation.json'] = json.dumps(lexicon)
    for rel, text in files.items():
        with open(os.path.join(root, rel), 'w', encoding='utf-8', newline='\n') as fh:
            fh.write(text)
    film = os.path.join(root, 'out', 'Acme_Film.mp4')
    with open(film, 'wb') as fh:
        fh.write(b'acme stand-in film ' + json.dumps(vo).encode())
    if track:
        with open(os.path.join(root, 'vo_film.mp3'), 'wb') as fh:
            fh.write(b'acme stand-in narration track ' + json.dumps(vo).encode())
    return {'project': root, 'film': film, 'cfg': {'name': 'film'}, 'qa': json.load(open(os.path.join(root, 'qa.json'), encoding='utf-8')),
            'name': 'film', 'vo_phases': vo if marks else None, 'words': words if marks else None}


class _Double(object):
    """The test double for the recogniser: it "hears" a text per phase and times each heard word on the script's own
    clock (a heard line with more or fewer words is spread over the same stretch). `lag` is the double's own lag: it
    is in every file it reads. `offset` is a delay of the narration in the film: it is in every file but the narration
    track vo_<name>.mp3. `shift` moves one phase in the film and on the track alike (a take whose timing is older).
    `track` is what it hears on the narration track where that differs from the film. `size` is the model size it
    stands for. `quiet` lists the stretches (t0, t1) of the film that are digital silence; the rest of the film is at
    speech level, and without `quiet` the film's level cannot be read. `hum` lists stretches (t0, t1, dBFS) at a
    level of their own: a quiet voice, a room. `second` is what it hears in a phase when that phase's window is read
    again on its own."""
    name = 'test double'

    def __init__(self, ctx, heard=None, offset=0.0, shift=None, extra=(), drop=(), lag=0.0, track=None, size=None, quiet=None, second=None, hum=()):
        self.ctx, self.heard, self.offset, self.shift, self.extra, self.drop, self.calls = ctx, heard or {}, offset, shift or {}, extra, drop, 0
        self.lag, self.files, self.track, self.size, self.quiet, self.second, self.windows, self.hum = lag, [], track, size, quiet, second or {}, [], hum

    def __call__(self, film):
        self.calls += 1
        self.files.append(os.path.basename(film))
        on_track = os.path.basename(film).startswith('vo_')
        out = self._say(self.track if on_track and self.track is not None else self.heard, self.drop, on_track)
        if not on_track:
            out += [[' ' + w, t, t + 0.3, 0.4] for w, t in self.extra]
        return sorted(out, key=lambda w: w[1])

    def window(self, film, t0, t1):
        """One stretch of the film read again on its own: the words of `second` where it names the phase."""
        self.windows.append((round(t0, 2), round(t1, 2)))
        out = self._say(dict(self.heard, **self.second), [n for n in self.drop if n not in self.second], False)
        return sorted((w for w in out if t0 <= w[1] < t1), key=lambda w: w[1])

    def levels(self, film):
        if self.quiet is None:
            return None
        db = [-20.0] * int((self.ctx['vo_phases']['total'] + 10.0) / WIN_S)
        for t0, t1, level in [(a, b, SILENT_DBFS) for a, b in self.quiet] + list(self.hum):
            for i in range(max(0, int(round(t0 / WIN_S))), min(len(db), int(round(t1 / WIN_S)))):
                db[i] = level
        return Levels(db)

    def _say(self, heard, drop, on_track):
        out = []
        for p in self.ctx['vo_phases']['phases']:
            if p['name'] in drop:
                continue
            marks = (self.ctx.get('spoken') or self.ctx['words'])[p['name']]
            toks = _toks(heard.get(p['name'], ' '.join(m['w'] for m in marks)))
            at = lambda i: marks[i]['t'] if i < len(marks) else marks[-1]['t'] + 0.38
            sm = difflib.SequenceMatcher(None, [m['w'].lower() for m in marks], [w.strip('.,?!:;').lower() for w in toks], autojunk=False)
            for _tag, i1, i2, j1, j2 in sm.get_opcodes():       # a word the script has keeps the script's time; the others sit between
                for j in range(j1, j2):
                    t = (p['start'] + at(i1) + (at(i2) - at(i1)) * (j - j1) / float(j2 - j1) + self.lag + (0.0 if on_track else self.offset)
                         + self.shift.get(p['name'], 0.0))
                    out.append([' ' + toks[j], round(t, 3), round(t + 0.3, 3), 0.9])
        return out


def _os_voice(text, wav):
    """A line spoken by the operating system's own offline voice, for the pass through the real recogniser. False when
    this machine has none."""
    try:
        if sys.platform.startswith('win'):
            ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$s.SetOutputToWaveFile('%s'); $s.Speak('%s'); $s.Dispose()" % (wav.replace("'", "''"), text.replace("'", "''")))
            subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', ps], capture_output=True, timeout=60)
        elif sys.platform == 'darwin':
            subprocess.run(['say', '-o', wav + '.aiff', text], capture_output=True, timeout=60)
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', wav + '.aiff', wav], capture_output=True, timeout=60)
        else:
            subprocess.run(['espeak-ng', '-w', wav, text], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return False
    return os.path.exists(wav) and os.path.getsize(wav) > 20000


def selftest(model=None):
    import contextlib, io, shutil, time
    ok = [True]

    def t(cond, msg):
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg))
        ok[0] = ok[0] and bool(cond)

    def rows(ctx, **kw):
        return {n: (o, d) for n, o, d in run(ctx, **kw)}
    root = tempfile.mkdtemp(prefix='voice_gate_')
    WS = _tool(root)
    env = os.environ.pop(MODEL_ENV, None)
    try:
        # ---- the reading: spellings, figures, ordinals
        print('-- reading')
        t(fold('organisations') == fold('organizations') == 'organizations' and fold('grey') == 'gray' and fold('centre') == 'center'
          and fold('colour') == 'color' and fold('travelling') == 'traveling' and fold('catalogue') == 'catalog' and fold("it's") == 'its',
          'British and American spellings fold to one word')
        t(fold('four') == 'four' and fold('hour') == 'hour' and fold('more') == 'more' and fold('called') == 'called' and fold('filled') != fold('filed'),
          'the fold leaves "four", "hour", "more" and "called" alone and keeps "filled" apart from "filed"')
        ks = lambda s: [a['k'] for a in atoms_of(WS, s, [])]
        t(ks('forty-one percent') == ks('41%') == ['#41'] and ks('S Q L') == ks('SQL') == ['sql'] and ks('a hundred rows') == ks('100 rows'),
          'one atom per figure and per letter-spaced abbreviation; "a hundred" is 100')
        t(ks('the forty-second row') == ks('the 42nd row') == ks('the 40-second row') and ks('1st') == ks('first') and ks('the 21st') == ks('the twenty-first'),
          '"forty-second" = "42nd" = "40-second"; "1st" = "first"; "21st" = "twenty-first"')
        figs = [(a['k'], a['dig']) for a in atoms_of(WS, 'gate 04 at 2:51 and 9.30, 2,340 metres, 3.5 s', []) if a['fig']]
        t(figs == [('#04', '04'), ('#171', '251'), ('#9.3', '9.30'), ('#2340', '2340'), ('#3.5', '3.5')],
          'digit strings keep a leading zero, a clock and a time written 9.30, and drop the thousands comma: %s' % figs)
        txt, sp = heard_text([[' 2', 1.0, 1.2, 1], [',340', 1.2, 1.6, 1], [' meters.', 1.6, 2.0, 1], ['Next', 2.4, 2.6, 1]])
        hb = atoms_of(WS, txt, sp)
        t(txt == '2,340 meters. Next' and [a['k'] for a in hb] == ['#2340', 'meters', 'next'] and hb[0]['t'] == 1.0 and hb[0]['t1'] == 1.6 and hb[2]['t'] == 2.4,
          'heard words join as the engine wrote them (" 2" + ",340" = 2,340) and keep their times')
        spans, found, total = locate("It's the check-in's queue: forty-one orders.", [{'t': 0.1, 'w': 'It\u2019s'}, {'t': 0.4, 'w': 'the'},
                                     {'t': 0.6, 'w': "check-in's", 'd': 0.5}, {'t': 1.2, 'w': 'queue'}, {'t': 1.6, 'w': 'forty-one'}, {'t': 2.1, 'w': 'orders'}], 10.0)
        t(found == total == 6 and spans[2][2:] == (10.6, 11.1) and abs(spans[0][3] - 10.37) < 1e-6,
          'word marks are found in the phase text in order; a mark with a length d ends there, one without ends before the next')
        segs = [type('S', (), {'words': [type('W', (), {'word': ' Acme', 'start': 0.5, 'end': 0.9, 'probability': 0.99})(), type('W', (), {'word': ' ', 'start': 1, 'end': 1, 'probability': 0})()]})(),
                type('S', (), {'words': None})()]
        t(words_of(segs) == [[' Acme', 0.5, 0.9, 0.99]], 'the engine\'s segments become [word, start, end, probability]; empty words are dropped')

        def left(script, heard):
            """[(script words, heard words, verdict)] left between a script line and a heard line."""
            A, B = atoms_of(WS, script, [], 'p'), atoms_of(WS, heard, [])
            R = judge(A, B, compare(A, B), {'p': {'start': None, 'end': None, 'marks': 0, 'located': 0, 'voice': '', 'first': ''}}, DEFAULTS)
            return [(d['script'], d['heard'], d['verdict']) for d in R['differences']]
        same = [('Order seven fifty, three two eight.', 'Order 750, 3 to 8.'), ('In twenty twenty-six, seventeen teams.', 'In 2026, 17 teams.'),
                ('One of the regions is too late for that.', '1 of the regions is to late 4 that.'), ('Flight four oh seven.', 'Flight 407.'),
                ("It's a B two B route.", 'Its a B2B route.'), ('A dozen crews, twice a day.', 'A dozen crews twice a day.'),
                ('Three million dollars, ten times over.', '$3 million, 10x over.'), ('The twentieth order.', 'The 20th order.'),
                ('In the nineteen nineties, thirty to sixty crews.', 'In the 1990s, 30-60 crews.'), ('Stand B seven opens at nine a.m.', 'Stand B7 opens at 9am.'),
                ('An e-mail to two thousand and five agents, twenty-four seven.', 'An email to 2,005 agents, 24/7.')]
        bad = [x for x in same if left(*x)]
        t(not bad, '%d lines the recogniser writes another way leave no difference%s' % (len(same), ': %s' % [(x, left(*x)) for x in bad] if bad else ''))
        got = left('They arrive. Four two six can wait.', 'They arrived. For 26, can\'t wait.')
        t(got == [('arrive', 'arrived', 'listed'), ('can', "can't", 'listed')], 'a figure between two slips is still heard as written: %s' % got)
        got = left('The dockside lanes wait.', 'The dock side lines wait.')
        t(got == [('lanes', 'lines', 'listed')], 'a compound beside a slip is not part of the difference: %s' % got)
        got = left('Seventeen crews, fifteen trucks.', '70 crews, 15 trucks.') + left('Gate nine.', 'Gate 9 9.') + left('Some crews.', 'Sum 3 crews.')
        t([g[2] for g in got] == ['fail', 'fail', 'fail'], 'seventeen heard as 70, a figure heard twice and a figure heard for a word fail: %s' % got)
        t(fold('caf\u00e9') == 'cafe' and fold('na\u00efve') == 'naive' and not left('The caf\u00e9\u2019s na\u00efve orders.', "The cafe's naive orders."),
          'an accent is not a difference: "caf\u00e9" = "cafe"')
        t(engine_language('en-GB') == engine_language(' EN ') == 'en' and engine_language('auto') is None and engine_language('pt_BR') == 'pt'
          and bad_config(dict(DEFAULTS, language='en-GB')) is None and bad_config(dict(DEFAULTS, language='auto')) is None
          and 'language' in bad_config(dict(DEFAULTS, language='english please')),
          'the recogniser gets the first part of a language tag ("en-GB" -> "en"); "auto" leaves it to decide; a value that is no code is refused')

        # ---- number forms a recogniser writes (measured on finished films): each one joined, and each one's near miss kept apart
        print('-- number forms the recogniser writes')
        fails = lambda script, heard: [g for g in left(script, heard) if g[2] == 'fail']
        t(not left("Bay twelve's lights stay on overnight.", "Bay 12's lights stay on overnight.")
          and not left("The twelves stay, and twenty-two's a crowd.", "The 12s stay, and 22's a crowd.") and ks("twelve's") == ks("12's") == ['#12', 's'],
          'the possessive or plural of a spelled number is the figure plus s: "twelve\'s" = "12\'s", "twenty-two\'s" = "22\'s"')
        got = fails("Bay twelve's lights stay on.", "Bay 20's lights stay on.")
        t(len(got) == 1 and ks("one's own") == ['ones', 'own'] and ks('tens of orders')[0] == 'tens',
          'and "twelve\'s" heard as "20\'s" fails; "one\'s" and "tens" stay words: %s' % got)
        t(not left('Twenty-two crates left the dock.', '20 to crates left the dock.') and not left('Twenty-two crates left the dock.', 'Twenty to crates left the dock.')
          and not left('Forty-four crews wait.', '40 for crews wait.'),
          'a tens figure and a digit sound after it are one number: "20 to" = "Twenty to" = "Twenty-two"')
        got = (fails('Twenty-two crates.', '20 for crates.') + fails('Thirty-two crates.', '20 to crates.') + fails('Twenty-two crates.', '20 crates.')
               + fails('Twelve crates.', '15 2 crates.'))
        t(len(got) == 4 and not left('From twenty to eight crews.', 'From 20 to 8 crews.'),
          'and "20 for", "20 to" for thirty-two, a bare "20" and "15 2" for twelve fail (only a tens figure takes a digit); "twenty to eight" stays three words')
        t(not left('Due on the fourteenth of March.', 'Due on 14 March.') and not left('Due on the twenty-first of May.', 'Due on 21 May.')
          and not left('Due on October the third.', 'Due on October 3.') and not left('Due on the twenty-second of June.', 'Due on 22 June.')
          and not left('Due on the second of May.', 'Due on 2 May.') and not left('Due on the fourteenth of March.', 'Due on 14th March.'),
          'an ordinal is the day of a date in digits: "the fourteenth of March" = "14 March", "October the third" = "October 3"')
        got = fails('Due on the fourteenth of March.', 'Due on 40 March.') + fails('The fourteenth order is late.', 'The 14 order is late.')
        t(len(got) == 2 and not left('Thirteen may arrive late.', '13 may arrive late.') and not left('Due on the fourteenth of March.', 'Due on the 14th of March.'),
          'and another day fails, an ordinal away from a month is not joined with digits, and "13 may arrive" stays the number thirteen')
        t(not left('It costs four hundred and twelve thousand pounds more.', 'It costs %s412,000 more.' % POUND)
          and not left('One pound a day.', '%s1 a day.' % POUND) and not left('Forty pounds of cargo.', '40 pounds of cargo.'),
          'a pound sign is the word "pounds", as a dollar sign is "dollars"')
        got = left('It costs forty pounds more.', 'It costs $40 more.') + left('It costs forty dollars more.', 'It costs %s40 more.' % POUND)
        t(got == [] and len(fails('It costs forty pounds more.', 'It costs %s14 more.' % POUND)) == 1,
          'the currency itself is not compared, for pounds as for dollars and euros (the reader leaves out the sign and the word); the figure is: %s' % got)
        got = left("Bay twelve's lights stay on.", 'Bay 12 lights stay on.') + left('The twelves stay on.', 'The 12 stay on.')
        t(got == [('s', '', 'listed'), ('s', '', 'listed')] and left('Bay twelve lights stay on.', 'Bay 12 lights stay on.') == [],
          'a part of a word that differs is named by what it stands for, never by two empty quotes: the s of "twelve\'s" and of "twelves": %s' % got)
        t(not left('Gate zero nine opens at noon.', 'Gate 0.09 opens at noon.') and not left('Gate zero nine opens at noon.', 'Gate 09 opens at noon.'),
          'a decimal that starts "0.0" is the digits said one by one: "0.09" = "zero nine"')
        got = (fails('Gate nine opens at noon.', 'Gate 0.09 opens at noon.') + fails('Bay nine nine is open.', 'Bay 9 0.9 is open.')
               + fails('Gate 09 opens at noon.', 'Gate 0.09 opens at noon.'))
        t(len(got) == 3, 'and "0.09" for a single "nine" fails, as do "9 0.9" for "nine nine" and "0.09" for a "09" the script writes in digits '
                         '(the reading is for digits the script spells out): %s' % [g[:2] for g in got])
        t(not left('It is the hundredth order this week.', 'It is the 100th order this week.') and not left('It is the two hundredth order.', 'It is the 200th order.')
          and not left('It is the five thousandth order.', 'It is the 5,000th order.') and not left('It is the fifty millionth order.', 'It is the 50 millionth order.')
          and not left('It is the two millionth order.', 'It is the 2,000,000th order.') and ks('the three hundredth') == ks('the 300th') == ks('the 3 hundredth') == ['the', '#300'],
          'the ordinal of a hundred, a thousand or a million is the figure the recogniser writes: "hundredth" = "100th", "two hundredth" = "200th", "fifty millionth" = "50 millionth"')
        got = fails('It is the three hundredth order.', 'It is the 400th order.') + fails('It is the hundredth order.', 'It is the hundreds order.')
        t(len(got) == 2 and not left('It is the hundred and first order.', 'It is the 101st order.') and ks('two hundredths of a second')[:2] == ['#2', 'hundredths'],
          'and "three hundredth" heard as "400th" fails; so does "hundredth" heard as "hundreds", now that it is a figure; "hundredths" stays a word: %s' % [g[:2] for g in got])
        t(not left('It costs five dollars and fifty cents.', 'It costs $5.50.') and not left('It costs five dollars and five cents.', 'It costs $5.05.')
          and not left('It costs twelve dollars and fifty cents.', 'It costs $12.50.') and not left('It costs five pounds and fifty pence.', 'It costs %s5.50.' % POUND)
          and not left('It costs five dollars and fifty cents.', 'It costs 5 dollars and 50 cents.'),
          'an amount said in two parts is one figure: "five dollars and fifty cents" = "$5.50", "five dollars and five cents" = "$5.05"')
        got = fails('It costs five dollars and fifty cents.', 'It costs $5.15.')
        t(len(got) == 1 and ks('Five orders and fifty cents were lost.') == ['#5', 'orders', 'and', '#50', 'cents', 'were', 'lost'] and ks('It costs fifty cents.') == ['it', 'costs', '#50', 'cents'],
          'and "$5.15" for five dollars and fifty cents fails; without a currency word between the two figures nothing is joined: %s' % [g[:2] for g in got])
        t(_ending('signed', 'sign') and _ending('scan', 'scanned') and _ending('customers', 'customer') and _ending('release', 'released') and _ending('carries', 'carry')
          and not _ending('passed', 'past') and not _ending('an', 'and') and not _ending('it', 'its') and not _ending('report', 'support'),
          'an ending: "signed" / "sign", "scanned" / "scan", "customers" / "customer"; not "passed" / "past", "an" / "and", "it" / "its"')
        t((DEFAULTS['per_phase'], DEFAULTS['overall'], DEFAULTS['offset_ms'], SLIPS, GAP_WORDS, LAG_MS, PHASE_MS) == (0.75, 0.90, 50.0, 3, 6, 250.0, 150.0)
          and DEFAULTS['lead_s'] == 0.0 and DEFAULTS['speech_filter'] is False and DEFAULTS['trust_model'] is False,
          'the limits stand: 0.75 a phase with a floor of three words, 0.90 overall, 50 ms, 250 ms without the track, 150 ms a phase, six words')

        tpl = _json(os.path.join(HERE, '..', 'templates', 'pronunciation.example.json'))
        if tpl is None:
            print('  SKIP  templates/pronunciation.example.json is not beside this gate (a scaffolded project): the template was not read')
        else:
            film_voices = {'narrator': 'en-GB-AcmeOneNeural'}
            groups = term_groups(WS, None, tpl, film_voices)
            t([b[0] for b in lexicon_blocks(tpl, film_voices)] == ['all'] and sorted(g['label'] for g in groups) == ['API', 'SQL']
              and all(g['kind'] == 'spelling' and len(g['joins']) == 1 for g in groups) and bad_initials(tpl, film_voices, [{'name': 'p', 'voice': 'narrator'}]) == {'p': {'three'}},
              'the shipped template reads as a lexicon: its "all" block applies, its "<voice id>" block applies to no film, its notes are ignored')
            t(term_groups(WS, None, tpl, {'narrator': '<voice id>'})[-1]['label'] == 'Acme DX2' and ks('Acme DX2') != ks('Acme D X two')
              and [a['k'] for a in collapse(atoms_of(WS, 'Acme D X two', []), term_groups(WS, None, tpl, {'narrator': '<voice id>'}))] == ['=acmedx2'],
              'a written form and its spoken spelling are one wording: "Acme DX2" = "Acme D X two"')

        # ---- nothing configured, nothing opened
        print('-- not configured, off, idle, missing')
        ctx = _fixture(os.path.join(root, 'legacy'), qa={})
        os.remove(ctx['film'])
        d = _Double(ctx)
        R = rows(ctx, transcriber=d)
        t(all(o and 'not configured - skipped' in x for o, x in R.values()) and d.calls == 0 and not os.path.exists(os.path.join(ctx['project'], 'out', 'qa')),
          'a project without "voice_check" passes both rows as not configured: no film opened, nothing transcribed, nothing written')
        ctx = _fixture(os.path.join(root, 'off'), qa={'voice_check': False})
        t(all(o and 'switched off' in x for o, x in rows(ctx, transcriber=_Double(ctx)).values()), '"voice_check": false switches both rows off')
        ctx = _fixture(os.path.join(root, 'idle'))
        R = rows(ctx)
        t(all(o and 'warn: not run' in x and 'measured, not heard' in x for o, x in R.values()),
          'configured, no model path: both rows pass with warn: not run (%s)' % R['voice heard'][1][:70])
        G = globals()
        keep = G['have_engine']
        G['have_engine'] = lambda: False
        R = rows(ctx)
        t(all(o and 'warn: not run' in x and 'not installed' in x for o, x in R.values()), 'configured, no speech-recognition package: both rows pass with warn: not run')
        G['have_engine'] = lambda: True
        ctx['qa'] = {'voice_check': {'model': 'models/none'}}
        R = rows(ctx)
        G['have_engine'] = keep
        t(all(not o and 'configured but an input is missing' in x and 'model.bin' in x for o, x in R.values()), 'a configured model path that is not a model folder fails')
        fake = os.path.join(root, 'cache', 'snapshots', 'abc')
        os.makedirs(fake)
        open(os.path.join(fake, 'model.bin'), 'wb').write(b'0')
        p, label, conf = model_dir({'model': os.path.join(root, 'cache')}, root)
        t(p == fake and conf and model_label(os.path.join(root, 'models--acme--speech-small', 'snapshots', 'abc')) == 'acme/speech-small',
          'the folder of a model cache with one snapshot is accepted; the label carries no user path')
        odd = os.path.join(root, 'Acme [cut 2] film')                # [ and ] are characters of the path, not a pattern
        snap = os.path.join(odd, 'models', 'speech', 'snapshots', 'abc')
        os.makedirs(snap)
        open(os.path.join(snap, 'model.bin'), 'wb').write(b'0')
        t(model_dir({'model': os.path.join('models', 'speech')}, odd) == (snap, 'speech', True),
          'a model cache under a project folder named with square brackets is found by its relative path')
        os.environ[MODEL_ENV] = fake
        t(model_dir({'model': ''}, root)[0] == fake, 'without voice_check.model the path comes from %s' % MODEL_ENV)
        os.environ.pop(MODEL_ENV)
        ctx = _fixture(os.path.join(root, 'nofilm'))
        os.remove(ctx['film'])
        t(all(not o and 'the film' in x for o, x in rows(ctx, transcriber=_Double(ctx)).values()), 'configured and the film is missing: both rows fail')
        ctx = _fixture(os.path.join(root, 'badcfg'), qa={'voice_check': {'overall': 90}})
        t(all(not o and 'voice_check.overall' in x for o, x in rows(ctx, transcriber=_Double(ctx)).values()), 'a limit that is not a share from 0 to 1 fails with the key named')
        ctx = _fixture(os.path.join(root, 'silentfilm'), lines=[])
        t(all(o and 'no narration' in x for o, x in rows(ctx, transcriber=_Double(ctx)).values()), 'a film with no narration passes with a note')

        def spoil(ctx, rel, data):
            with open(os.path.join(ctx['project'], rel), 'wb') as fh:
                fh.write(data)
        crowd = dict(HEARD_OK, answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Acme Data Crowd'))
        ctx = _fixture(os.path.join(root, 'bom'))
        spoil(ctx, 'glossary.json', b'\xef\xbb\xbf' + json.dumps(GLOSSARY).encode())
        spoil(ctx, 'pronunciation.json', b'\xef\xbb\xbf' + json.dumps(LEXICON).encode())
        R = rows(ctx, transcriber=_Double(ctx, crowd))
        t(not R['voice heard'][0] and 'the name "Acme Data Cloud" was heard as "Acme Data Crowd"' in R['voice heard'][1],
          'a glossary and a lexicon saved with a byte-order mark are read: a name heard wrong still fails')
        for label, rel, data, want in (('a glossary that is not JSON', 'glossary.json', b'{"terms": [', 'a readable glossary.json'),
                                       ('a lexicon that is a list', 'pronunciation.json', b'["three"]', 'a readable pronunciation.json')):
            ctx = _fixture(os.path.join(root, 'spoilt_' + rel.split('.')[0]))
            spoil(ctx, rel, data)
            d = _Double(ctx, crowd)
            R = rows(ctx, transcriber=d)
            t(all(not o and 'configured but an input is missing' in x and want in x for o, x in R.values()) and d.calls == 0,
              '%s fails both rows before anything is transcribed: its names could not be held' % label)
        ctx = _fixture(os.path.join(root, 'named'), glossary=None)
        ctx['cfg'] = {'name': 'film', 'glossary': 'names/glossary.json'}
        R = rows(ctx, transcriber=_Double(ctx, crowd))
        t(all(not o and 'the glossary names/glossary.json that film.json names' in x for o, x in R.values()), 'a glossary that film.json names and that is not there fails')
        ctx = _fixture(os.path.join(root, 'noscript'), marks=False)
        spoil(ctx, 'vo_script.py', b'raise RuntimeError("broken")\n')
        R = rows(ctx, transcriber=_Double(_fixture(os.path.join(root, 'noscript_ref'))))
        t(all(not o and 'a readable vo_script.py' in x for o, x in R.values()), 'a vo_script.py that cannot be loaded is a missing input, not a film without narration')
        ctx = _fixture(os.path.join(root, 'shapes'))
        R = rows(dict(ctx, vo_phases=[1, 2], words='junk'), transcriber=_Double(ctx, HEARD_OK))
        t(R['voice heard'][0] and not R['voice sync'][0] and 'film_words.json' in R['voice sync'][1], 'timing files of another shape are treated as absent, not as a crash')

        # ---- an honest film
        print('-- an honest film: formats, spellings, compounds and three slips of the recogniser')
        ctx = _fixture(os.path.join(root, 'honest'))
        d = _Double(ctx, HEARD_OK, offset=0.012)
        R = rows(ctx, transcriber=d)
        rep = json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
        print('     ' + R['voice heard'][1][:400])
        t(R['voice heard'][0] and R['voice sync'][0], 'both rows pass')
        got = [(x['script'], x['heard']) for x in rep['differences']]
        t(got == [('passed', 'past'), ('Depots report', 'Depot support')], 'the only differences left are the recogniser\'s slips: %s' % got)
        t(rep['figures']['script'] == rep['figures']['heard_as_written'] == 17 and rep['names']['script'] == rep['names']['heard_as_written'] == 3,
          'all %d figures and all %d names are heard as written (9.30, 618, 04, 100, 41, 92%%, 2,340, 3.5, "for 26", 42nd; Acme Datacloud, SQL)' % (rep['figures']['script'], rep['names']['script']))
        t(rep['reconciled'] == 10 and 'warn:' not in R['voice heard'][1] and '3 worth your ear' in R['voice heard'][1],
          'the ten words reconciled across formats are counted (nine thirty, six eighteen, zero four, dockside, four two six), nothing warns')
        t(rep['words'] == 79 and rep['heard_as_written'] == 76 and rep['overall'] == 0.961, 'match = (76 + 73) / (79 + 76) = %.3f' % rep['overall'])
        t(rep['lexicon'] == [{'written': 'SQL', 'uses': 1, 'heard_as_written': 1, 'voices': ['en-GB-AcmeTwoNeural']}], 'the lexicon spelling the film used is reported as heard: %s' % rep['lexicon'])
        t([e['what'][:40] for e in rep['worth_your_ear']][0].startswith('the line starts on "three"') and len(rep['worth_your_ear']) == 3,
          'worth your ear: the two slips and the line that starts on a word the lexicon lists as garbled')
        t('+12 ms against the narration track vo_film.mp3' in R['voice sync'][1] and 'warn:' not in R['voice sync'][1], 'voice sync: %s' % R['voice sync'][1])
        note = open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.txt'), encoding='utf-8').read()
        t('measured, not heard by a person' in note and '"passed" was heard as "past"' in note and '0:2' in note and '+12 ms against the narration track' in note,
          'the paragraph for the delivery notes is written')
        t(rep['sha256'] == sha256_of(ctx['film']) and d.files == ['Acme_Film.mp4', 'vo_film.mp3'],
          'the report carries the sha256 of the audio it checked; the film and its narration track were transcribed once each')
        calls = d.calls
        R2 = rows(ctx, transcriber=d)
        t(d.calls == calls and 'stored transcript' in R2['voice heard'][1] and R2['voice heard'][1].replace(', stored transcript', '') == R['voice heard'][1]
          and R2['voice sync'] == R['voice sync'], 'a second run reuses both stored transcripts and reports the same')
        open(ctx['film'], 'ab').write(b'x')
        rows(ctx, transcriber=d)
        t(d.calls == calls + 1 and d.files[-1] == 'Acme_Film.mp4', 'a changed film is transcribed again; the transcript of the unchanged track is kept')

        # ---- what must fail
        print('-- what must fail')

        def heard_with(**changes):
            return dict(HEARD_OK, **changes)
        ctx = _fixture(os.path.join(root, 'free'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(hook=HEARD_OK['hook'].replace('Three depots', 'Free depots'))))
        t(not R['voice heard'][0] and 'the figure "Three" was heard as "Free"' in R['voice heard'][1] and R['voice sync'][0], '"Three" heard as "Free" fails: %s' % R['voice heard'][1][:80])
        ctx = _fixture(os.path.join(root, 'fifty'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(nb=HEARD_OK['nb'].replace('41', '14'))))
        t(not R['voice heard'][0] and 'the figure "forty-one" was heard as "14"' in R['voice heard'][1], 'a figure heard with another value fails')
        ctx = _fixture(os.path.join(root, 'decimal'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('3.5', '35'))))
        t(not R['voice heard'][0] and '"three point five" was heard as "35"' in R['voice heard'][1], '"three point five" heard as "35" fails (the point is not dropped for one number)')
        ctx = _fixture(os.path.join(root, 'nofigure'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(nb=HEARD_OK['nb'].replace('41 late', 'late'))))
        t(not R['voice heard'][0] and 'the figure "forty-one" was not heard' in R['voice heard'][1], 'a figure that is not heard fails')
        ctx = _fixture(os.path.join(root, 'crowd'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Acme Data Crowd'))))
        t(not R['voice heard'][0] and 'the name "Acme Data Cloud" was heard as "Acme Data Crowd"' in R['voice heard'][1], 'a glossary name heard as another word fails')
        ctx = _fixture(os.path.join(root, 'sequel'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('SQL', 'sequel'))))
        t(not R['voice heard'][0] and 'the spelling of "SQL" was heard as "sequel"' in R['voice heard'][1], 'a lexicon spelling that reads as another word fails')
        ctx = _fixture(os.path.join(root, 'extrafig'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(ask='Which 3 carriers passed the color limit first?')))
        t(not R['voice heard'][0] and '"3" was heard and the script has no figure there' in R['voice heard'][1], 'a figure heard where the script has none fails')
        ctx = _fixture(os.path.join(root, 'stale'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(ask='Where did the late trucks go this week?')))
        t(not R['voice heard'][0] and "'ask' match 0.13, under 0.75 (7 of 7 words differ)" in R['voice heard'][1], 'a line from another take fails its phase: %s' % R['voice heard'][1][:60])
        ctx = _fixture(os.path.join(root, 'threeslips'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(close='Depot support every knight.')))
        t(not R['voice heard'][0] and "'close' match 0.25, under 0.75 (3 of 4 words differ)" in R['voice heard'][1] and 'overall' not in R['voice heard'][1],
          'three differing words in a four-word line fail the line, and only the line')
        ctx = _fixture(os.path.join(root, 'dropped'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, drop=('close',)))
        t(not R['voice heard'][0] and "'close': nothing was heard" in R['voice heard'][1], 'a line that is not in the film fails, however short it is')
        ctx = _fixture(os.path.join(root, 'mush'))
        mush = {n: ' '.join('mm' if w.strip('.,') in ('send', 'left', 'counts', 'lanes', 'runs', 'row', 'limit') else w for w in _toks(HEARD_OK[n])) for n in HEARD_OK}
        R = rows(ctx, transcriber=_Double(ctx, mush))
        rep = json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
        t(not R['voice heard'][0] and rep['overall'] < 0.90 and not any(d['verdict'] == 'fail' for d in rep['differences']) and not any(p['fails'] for p in rep['phases'])
          and R['voice heard'][1].startswith('overall match 0.87, under 0.90'),
          'seven more plain words garbled across the film, no figure and no name touched, no line with three: only the overall match fails (%.2f)' % rep['overall'])
        ctx = _fixture(os.path.join(root, 'sentence'), gaps={'nb': 4.0})
        nb_end = [p['start'] + p['dur'] for p in ctx['vo_phases']['phases'] if p['name'] == 'nb'][0]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=[(w, nb_end + 0.8 + 0.3 * i) for i, w in enumerate('And the depot at Acme closed early.'.split())]))
        t(not R['voice heard'][0] and '7 words were heard where the script is silent' in R['voice heard'][1], 'a sentence heard where the script is silent fails: %s' % R['voice heard'][1][:90])

        # ---- what must not fail
        print('-- what must not fail')
        ctx = _fixture(os.path.join(root, 'short'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK))
        rep = json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
        close = [p for p in rep['phases'] if p['name'] == 'close'][0]
        t(R['voice heard'][0] and close['match'] == 0.5 and close['differ'] == 2 and not close['fails'], 'a four-word line with two slips is under 0.75 and is listed, not failed (match %.2f)' % close['match'])
        ctx = _fixture(os.path.join(root, 'music'), gaps={'nb': 3.0})
        nb_end = [p['start'] + p['dur'] for p in ctx['vo_phases']['phases'] if p['name'] == 'nb'][0]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=[('Thank', nb_end + 1.0), ('you.', nb_end + 1.3), ('40', nb_end + 1.6), ('Bye.', ctx['vo_phases']['total'] + 2.0)]))
        t(R['voice heard'][0] and 'warn:' in R['voice heard'][1] and 'wordless stretch' in R['voice heard'][1], 'words heard in a wordless stretch and after the last line are a warn:, even a number: %s' % R['voice heard'][1].split('warn:')[1][:70])
        ctx = _fixture(os.path.join(root, 'accept'), qa={'voice_check': {'accept': [['Acme Data Cloud', 'Acne Data Cloud', 'listened: the name is clear']]}})
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Acne Data Cloud'))))
        t(R['voice heard'][0] and '1 accepted in qa.json' in R['voice heard'][1] and 'listened: the name is clear' in R['voice heard'][1], 'a recogniser spelling listed in accept passes and is named in the detail')
        ctx = _fixture(os.path.join(root, 'noaccept'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Acne Data Cloud'))))
        t(not R['voice heard'][0], 'the same spelling without the accept row fails')
        ctx = _fixture(os.path.join(root, 'accept2'), qa={'voice_check': {'accept': [['the check-in colour', 'the chicken color', 'listened: "check-in" is clear'], ['Depots report', 'Depot support']]}})
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('check in', 'chicken'))))
        rep = json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
        t(R['voice heard'][0] and len(rep['accepted']) == 2 and [x['script'] for x in rep['differences']] == ['passed'] and 'no reason given' in R['voice heard'][1],
          'an accept row written with the words around the slip covers the slip; a row without a reason says so')
        ctx = _fixture(os.path.join(root, 'accept3'), qa={'voice_check': {'accept': [['forty-one', '14', 'not a reason to accept']]}})
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK))
        t(R['voice heard'][0] and '0 accepted' not in R['voice heard'][1] and 'accepted in qa.json' not in R['voice heard'][1], 'an accept row the film does not need changes nothing')
        akmi = heard_with(hook=HEARD_OK['hook'].replace('Acme Console', 'Akmi console'), answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Akmi data cloud'))
        ctx = _fixture(os.path.join(root, 'accept4'), qa={'voice_check': {'accept': [['Acme', 'Akmi', 'listened: the name is clear']]}})
        R = rows(ctx, transcriber=_Double(ctx, akmi))
        rep = json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
        t(R['voice heard'][0] and len(rep['accepted']) == 2 and rep['names']['heard_as_written'] == rep['names']['script'] == 3,
          'one accept row for one word of a name covers every glossary name that holds it ("Acme Console", "Acme Data Cloud")')
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Akmi data crowd'))), fresh=True)
        t(not R['voice heard'][0] and 'the name "Acme Data Cloud" was heard as "Akmi data crowd"' in R['voice heard'][1], 'and does not excuse another wrong word in the name')
        ctx = _fixture(os.path.join(root, 'noaccept4'))
        t(not rows(ctx, transcriber=_Double(ctx, akmi))['voice heard'][0], 'the same two names without the row fail')
        said = 'And the depot at Acme closed early.'
        ctx = _fixture(os.path.join(root, 'unspoken'), gaps={'nb': 4.0}, qa={'voice_check': {'accept': [['', said, 'listened: nothing is said there']]}})
        nb_end = [p['start'] + p['dur'] for p in ctx['vo_phases']['phases'] if p['name'] == 'nb'][0]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=[(w, nb_end + 0.8 + 0.3 * i) for i, w in enumerate(said.split())]))
        t(R['voice heard'][0] and 'where nobody speaks (listened: nothing is said there)' in R['voice heard'][1] and 'warn:' not in R['voice heard'][1],
          'an accept row with an empty script wording covers words the recogniser writes where nobody speaks: %s' % R['voice heard'][1].split('accepted in qa.json: ')[-1][:80])
        ctx = _fixture(os.path.join(root, 'clock'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(hook=HEARD_OK['hook'].replace('9.30', '9:30').replace('100 minutes', 'a hundred minutes').replace('618', '6 18'))))
        t(R['voice heard'][0], '"nine thirty" heard as "9:30" and "six eighteen" as "6 18" pass')
        ctx = _fixture(os.path.join(root, 'firstword'), lines=[('first', 'narrator', 'Monday.'), ('rest', 'narrator', 'The depot sends its late orders to Acme Console.')])
        R = rows(ctx, transcriber=_Double(ctx, shift={'first': -0.7}))
        t(R['voice heard'][0] and R['voice sync'][0], 'a one-word line that the recogniser times 0.7 s early (it starts a film\'s first word at zero) was heard: its word matched')
        ctx = _fixture(os.path.join(root, 'cut'))
        d = _Double(ctx, HEARD_OK)
        d.audio_s = 12.0
        R = rows(ctx, transcriber=d)
        t(R['voice heard'][0] and 'warn: the audio is 12.0 s long and ends before the narration does' in R['voice heard'][1], 'a sound track shorter than the narration is said in a warn:')
        d.audio_s = ctx['vo_phases']['total'] + 3.6
        R = rows(ctx, transcriber=d, fresh=True)
        t(R['voice heard'][0] and 'warn:' not in R['voice heard'][1], 'a sound track as long as the film is not')
        ctx = _fixture(os.path.join(root, 'plain'), glossary=None, lexicon=None)
        R = rows(ctx, transcriber=_Double(ctx, heard_with(answer=HEARD_OK['answer'].replace('Acme Datacloud', 'Acme Data Crowd'))))
        t(R['voice heard'][0] and '"Cloud" was heard as "Crowd"' in R['voice heard'][1], 'without a glossary the same slip is a listed difference, not a failure')

        def report(ctx):
            return json.load(open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.json'), encoding='utf-8'))

        def ends(ctx, name):
            """(where a phase ends on the clock, where its last word was heard to end): the double's words are 0.3 s long."""
            p = [p for p in ctx['vo_phases']['phases'] if p['name'] == name][0]
            return p['start'] + p['dur'], p['start'] + ctx['words'][name][-1]['t'] + 0.3

        # ---- words written into silence: the film's level decides, not the transcript
        print('-- words the recogniser writes into silence')
        said = 'And the depot at Acme closed early.'
        ctx = _fixture(os.path.join(root, 'hush'), gaps={'nb': 4.0})
        nb_end, nb_heard = ends(ctx, 'nb')
        sentence = [(w, nb_end + 0.8 + 0.3 * i) for i, w in enumerate(said.split())]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=sentence, quiet=[(nb_heard + 0.1, nb_end + 3.9)]))
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(R['voice heard'][0] and 'warn: ' in R['voice heard'][1] and 'the recogniser wrote "And the depot at Acme closed early" where the film is silent (100 dB under its speech level)' in R['voice heard'][1]
          and dd['rule'] == 'sentence' and dd['silent'] is True and dd['verdict'] == 'warn',
          'a sentence written where the film is silent is a warn:, not a failure: %s' % R['voice heard'][1].split('warn: ')[-1][:96])
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=sentence, quiet=[]), fresh=True)
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and '7 words were heard where the script is silent' in R['voice heard'][1] and dd['silent'] is False and dd['under_speech_db'] == 0.0,
          'the same sentence where the film sounds at speech level fails, as it did')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=sentence, quiet=[], hum=[(nb_heard + 0.1, nb_end + 3.9, -50.0)]), fresh=True)
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and '7 words were heard where the script is silent' in R['voice heard'][1] and dd['silent'] is False and dd['under_speech_db'] == 30.0,
          'a sentence spoken quietly, 30 dB under the film\'s speech level, is not silence and fails: the margin is %.0f dB' % SILENCE_DB)
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=sentence, quiet=[], hum=[(nb_heard + 0.1, nb_end + 3.9, -60.0)]), fresh=True)
        t(R['voice heard'][0] and 'where the film is silent (40 dB under its speech level)' in R['voice heard'][1],
          'the same words where the film is 40 dB under its speech level were written into silence: a warn:')
        ctx = _fixture(os.path.join(root, 'hush_figure'), gaps={'hook': 0.32})
        hook_end, hook_heard = ends(ctx, 'hook')
        figure = [('40', hook_heard + 0.03)]                     # in a pause of 0.9 s: too short to be a wordless stretch
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=figure, quiet=[(hook_heard + 0.01, hook_end + 0.40)]))
        t(R['voice heard'][0] and 'the recogniser wrote "40" where the film is silent' in R['voice heard'][1], 'a figure written into a silent pause between two lines is a warn: too')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=figure, quiet=[]), fresh=True)
        t(not R['voice heard'][0] and '"40" was heard and the script has no figure there' in R['voice heard'][1], 'the same figure over sound fails')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=figure, quiet=[(hook_heard + 0.01, hook_end - 0.10)]), fresh=True)
        t(not R['voice heard'][0] and '"40" was heard and the script has no figure there' in R['voice heard'][1],
          'and so does one with silence under it and sound straight after it: a recogniser times a spoken word early, so the half second after it must be silent too')
        ctx = _fixture(os.path.join(root, 'hush_spoken_figure'), gaps={'hook': 0.40})
        hook_end, hook_heard = ends(ctx, 'hook')                 # a pause of 0.98 s: still no wordless stretch
        lone, pair = [('40', hook_heard)], [('40', hook_heard), ('1.', hook_heard + 0.14)]
        tail = [(hook_heard + 0.1, hook_end + 0.49)]             # 0.1 s of sound where the words start, then silence
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=lone, quiet=tail))
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and '"40" was heard and the script has no figure there' in R['voice heard'][1] and dd['silent'] is False,
          'one figure that starts on sound straight after a scripted word was spoken, however short the sound and however silent the film after it: it fails')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=pair, quiet=tail), fresh=True)
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(R['voice heard'][0] and 'the recogniser wrote "40 1" where the film is silent after the tail of the word before it' in R['voice heard'][1] and dd['on_tail'] is True,
          'two figures of which the last starts after that sound has ended were written on from the tail of the word before them: a warn:')
        ctx = _fixture(os.path.join(root, 'hush_tail'))
        _end, last_heard = ends(ctx, 'close')
        trailing = [(w, last_heard + 0.12 * i) for i, w in enumerate(said.split())]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=trailing, quiet=[(last_heard + 0.3, 1e6)]))
        t(R['voice heard'][0] and 'where the film is silent' in R['voice heard'][1],
          'a sentence that starts where the last word was heard to end may start on the tail of that word (0.3 s of sound here, 0.4 s allowed)')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=trailing, quiet=[(last_heard + 0.6, 1e6)]), fresh=True)
        t(not R['voice heard'][0] and '7 words were heard where the script is silent' in R['voice heard'][1], 'with 0.6 s of sound at its start it was spoken, and fails')
        brief = [('hook', 'narrator', 'Every Monday the operations lead at Acme asks which regions missed their target.'),
                 ('answer', 'analyst', 'Three regions missed their target last week, and the answer is on the screen before the first meeting.')]
        ctx = _fixture(os.path.join(root, 'hush_short'), lines=brief, glossary=None, lexicon=None)
        film_end = max(p['start'] + p['dur'] for p in ctx['vo_phases']['phases'])
        eight = [(w, film_end + 1.2 + 0.3 * i) for i, w in enumerate('Please subscribe to our channel for more videos.'.split())]
        R = rows(ctx, transcriber=_Double(ctx, extra=eight, quiet=[(film_end + 0.45, film_end + 30.0)]))
        rep = report(ctx)
        t(R['voice heard'][0] and rep['overall'] == 1.0 and rep['heard'] == rep['words'] == 31 and 'nobody spoke it' in R['voice heard'][1],
          'eight words written into the silent tail of a film of 31 words are not heard words of the film: it matches %.2f, and the warn: stays' % rep['overall'])
        R = rows(ctx, transcriber=_Double(ctx, extra=eight, quiet=[]), fresh=True)
        rep = report(ctx)
        t(not R['voice heard'][0] and rep['heard'] == 39 and '8 words were heard where the script is silent' in R['voice heard'][1]
          and 'overall match 0.89, under 0.90' in R['voice heard'][1],
          'the same eight words over sound are heard words: the sentence fails, and so does the film at %.2f' % rep['overall'])
        ctx = _fixture(os.path.join(root, 'hush_few'), lines=[brief[0], ('answer', 'analyst', 'The answer is on the screen now.')], glossary=None, lexicon=None)
        film_end = max(p['start'] + p['dur'] for p in ctx['vo_phases']['phases'])
        five = [(w, film_end + 1.2 + 0.3 * i) for i, w in enumerate('Please subscribe to our channel.'.split())]
        R = rows(ctx, transcriber=_Double(ctx, extra=five, quiet=[(film_end + 0.45, film_end + 30.0)]))
        t(R['voice heard'][0] and report(ctx)['overall'] == 1.0 and 'the recogniser wrote "Please subscribe to our channel" where the film is silent' in R['voice heard'][1],
          'five words that stand clear of the script are held against the level of the film before it fails on its match: written into silence, they do not count')
        R = rows(ctx, transcriber=_Double(ctx, extra=five, quiet=[]), fresh=True)
        t(not R['voice heard'][0] and 'overall match 0.89, under 0.90' in R['voice heard'][1] and '"Please subscribe to our channel" was heard in a wordless stretch' in R['voice heard'][1],
          'over sound the same five words count, and a film of 20 words is under its limit')
        ctx = _fixture(os.path.join(root, 'hush_line'), gaps={'first': 0.32}, glossary=None, lexicon=None,
                       lines=[('first', 'narrator', 'Depots report every night.'), ('rest', 'narrator', 'The depot sends its late orders to the console before the first meeting.')])
        first_end, first_heard = ends(ctx, 'first')
        three = [(w, first_heard + 0.03 + 0.02 * i) for i, w in enumerate(['40', '17', '9.'])]
        R = rows(ctx, transcriber=_Double(ctx, extra=three, quiet=[(first_heard + 0.01, first_end + 0.40)]))
        t(R['voice heard'][0] and [p['heard'] for p in report(ctx)['phases'] if p['name'] == 'first'] == [4]
          and 'the recogniser wrote "40 17 9" where the film is silent' in R['voice heard'][1],
          'three figures written into a silent pause after a line of four words are not charged to that line')

        # ---- the wordless stretch starts where the last word was heard to end
        print('-- the heard end of a line')
        ctx = _fixture(os.path.join(root, 'heard_end'), gaps={'nb': 4.0})
        nb_end, nb_heard = ends(ctx, 'nb')
        three = [('3', nb_heard), ('0', nb_heard + 0.2), ('5.', nb_heard + 0.4)]     # they start 0.05 s before the scripted end (mark + 0.35 s)
        after = [(nb_heard + 0.28, nb_end + 3.9)]                # the first digit lies on 0.28 s of the last word's tail, the rest in silence
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=three, quiet=after))
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(R['voice heard'][0] and 'warn: ' in R['voice heard'][1] and 'the recogniser wrote "3 0 5" where the film is silent after the tail of the word before it' in R['voice heard'][1]
          and dd['wordless'] and dd['on_tail'] and dd['rule'] is None,
          'three digits written on from the heard end of a line\'s last word, into silence, are in the wordless stretch after it: a warn:, though they start before the scripted end')
        named = [('40', nb_heard), ('Acme', nb_heard + 0.2), ('Console.', nb_heard + 0.4)]     # the name is one unit of two words
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=named, quiet=after), fresh=True)
        t(R['voice heard'][0] and 'the recogniser wrote "40 Acme Console" where the film is silent after the tail of the word before it' in R['voice heard'][1],
          'the last of the words is the last word the recogniser wrote, also when the reading joins it with the one before into a name')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=three, quiet=[]), fresh=True)
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and "'nb' \"3 0 5\" was heard and the script has no figure there" in R['voice heard'][1] and not dd['wordless'],
          'the same digits where the film sounds under them were spoken on from the last word: they are words of the line, and a figure fails')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=three), fresh=True)
        t(not R['voice heard'][0] and '"3 0 5" was heard and the script has no figure there' in R['voice heard'][1],
          'and when the film\'s level cannot be read nothing is taken for silence: they fail')
        R = rows(ctx, transcriber=_Double(ctx, heard_with(nb=HEARD_OK['nb'].replace(' lanes.', '')), extra=three), fresh=True)
        t(not R['voice heard'][0] and '"3 0 5" was heard for "lanes" and the script has no figure there' in R['voice heard'][1],
          'when the last word was not heard there is no heard end to count from, and the digits fail')
        ctx = _fixture(os.path.join(root, 'runs_on'), gaps={'ask': 3.0})
        ask_end, ask_heard = ends(ctx, 'ask')
        more = [(w, ask_heard + 0.3 * i) for i, w in enumerate('in the north again'.split())]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=more, quiet=[]))
        t(not R['voice heard'][0] and "'ask' match 0.67, under 0.75 (5 of 7 words differ)" in R['voice heard'][1] and [p['heard'] for p in report(ctx)['phases'] if p['name'] == 'ask'] == [11],
          'four words spoken on from the last word of a line, before a pause, are words of that line and count against it: %s' % R['voice heard'][1][:52])
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=more, quiet=[(ask_heard + 0.2, ask_end + 2.9)]), fresh=True)
        t(R['voice heard'][0] and 'the recogniser wrote "in the north again" where the film is silent after the tail of the word before it' in R['voice heard'][1]
          and [p['heard'] for p in report(ctx)['phases'] if p['name'] == 'ask'] == [7],
          'the same four words written on into silence are in the wordless stretch: a warn:, and the line is not charged with them')
        later = [(w, ask_heard + 0.5 + 0.3 * i) for i, w in enumerate('in the north again'.split())]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=later, quiet=[]), fresh=True)
        t(R['voice heard'][0] and '"in the north again" was heard in a wordless stretch' in R['voice heard'][1],
          'words that start half a second after the last word do not run on from it: up to five of them in a wordless stretch are a warn:, as before')
        ctx = _fixture(os.path.join(root, 'clause'), gaps={'ask': 3.0})
        plain = _Double(ctx, HEARD_OK)

        def with_clause(film):
            """The film as the double hears it, with four words spoken into the middle of the 'ask' line after a breath,
            and the last word of that line 1.6 s later than its clock says."""
            words = plain(film)
            if os.path.basename(film).startswith('vo_'):
                return words
            k = [i for i, w in enumerate(words) if w[0].strip() == 'limit'][0]
            at = words[k][2] + 0.2
            clause = [[' ' + w, round(at + 0.3 * i, 3), round(at + 0.3 * i + 0.3, 3), 0.9] for i, w in enumerate('or even the 40'.split())]
            return words[:k + 1] + clause + [[words[k + 1][0], words[k + 1][1] + 1.6, words[k + 1][2] + 1.6, 0.9]] + words[k + 2:]
        R = rows(ctx, transcriber=with_clause)
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and "'ask' \"or even the 40\" was heard and the script has no figure there" in R['voice heard'][1] and not dd['wordless'],
          'a second of speech between two words that the script puts side by side is no wordless stretch: a figure spoken there fails')
        yard = [('yard', 'narrator', 'The yard holds twenty-three hundred and forty crates today.'), ('rest', 'narrator', 'The depot sends its late orders to Acme Console.')]
        ctx = _fixture(os.path.join(root, 'clause_number'), lines=yard, glossary=None, lexicon=None)
        at = ctx['vo_phases']['phases'][0]['start'] + [m['t'] for m in ctx['words']['yard'] if m['w'] == 'twenty-three'][0]     # where "2,340" is heard to start
        R = rows(ctx, transcriber=_Double(ctx, {'yard': 'The yard holds 2,340 crates today.'}, extra=[('40', at + 0.6)]))
        dd = [d for d in report(ctx)['differences'] if d['kind'] == 'extra'][0]
        t(not R['voice heard'][0] and '"40" was heard and the script has no figure there' in R['voice heard'][1] and not dd['wordless'],
          'nor is the second and a half that a long number takes to say: a figure heard between "2,340" and the next word fails')

        # ---- a second reading of one phase, before it fails on missing words
        print('-- a second reading of one phase')
        ctx = _fixture(os.path.join(root, 'seam'))
        d = _Double(ctx, heard_with(nb='The notebook counts 41 late'), second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=d)
        rep = report(ctx)
        nb = [p for p in rep['phases'] if p['name'] == 'nb'][0]
        t(R['voice heard'][0] and "'nb' was read a second time on its own: the first reading had dropped words" in R['voice heard'][1] and len(d.windows) == 1
          and rep['second_reading'][0]['phase'] == 'nb' and rep['second_reading'][0]['counts'] and nb['match'] == 1.0 and nb['heard_text'].endswith('dock side lanes.')
          and d.windows[0] == (round(nb['start'] - PHASE_PAD, 2), round(nb['end'] + PHASE_PAD, 2)) and rep['second_reading'][0]['first_heard'] == [],
          'a line whose words the first reading dropped is read again on its own window (%.2f to %.2f s, the line and a quarter of a second each side), and the better reading counts' % d.windows[0])
        R2 = rows(ctx, transcriber=d)
        t(len(d.windows) == 1 and R2['voice heard'][0] and "'nb' was read a second time" in R2['voice heard'][1], 'a second run reuses the stored second reading')
        ctx = _fixture(os.path.join(root, 'seam_other_take'))
        d = _Double(ctx, heard_with(ask='Where did the late trucks go this week?'), second={'ask': HEARD_OK['ask']})
        R = rows(ctx, transcriber=d)
        t(not R['voice heard'][0] and d.windows == [] and "'ask' match 0.13" in R['voice heard'][1],
          'a line from another take has its words, only other ones: it is not read again, and fails')
        ctx = _fixture(os.path.join(root, 'seam_gone'))
        d = _Double(ctx, HEARD_OK, drop=('close',))
        R = rows(ctx, transcriber=d)
        t(not R['voice heard'][0] and "'close': nothing was heard" in R['voice heard'][1] and len(d.windows) == 1 and report(ctx)['second_reading'][0]['counts'] is False,
          'a line that is not in the film is read again, is still not there, and fails')
        ctx = _fixture(os.path.join(root, 'seam_two'))
        d = _Double(ctx, heard_with(nb='The notebook counts 41 late'), drop=('close',), second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=d)
        rep = report(ctx)
        t(not R['voice heard'][0] and R['voice heard'][1].startswith("'close': nothing was heard") and "'nb'" not in R['voice heard'][1].split(' -> ')[0] and len(d.windows) == 2
          and [(x['phase'], x['counts']) for x in rep['second_reading']] == [('nb', True), ('close', False)] and [p['match'] for p in rep['phases'] if p['name'] == 'nb'] == [1.0],
          'of two lines read again, the one whose second reading is better counts and the other fails as it did')
        half = heard_with(nb='The notebook counts 41 late orders, 92% of them on one route.')      # match 0.75: the line does not fail, its figure does
        ctx = _fixture(os.path.join(root, 'seam_figure'))
        d = _Double(ctx, half, second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=d)
        t(R['voice heard'][0] and "'nb' was read a second time" in R['voice heard'][1] and len(d.windows) == 1,
          'a figure of a line that was not heard at all sends the line to a second reading too')
        ctx = _fixture(os.path.join(root, 'seam_worse'))
        d = _Double(ctx, half, second={'nb': 'The notebook'})
        R = rows(ctx, transcriber=d)
        t(not R['voice heard'][0] and 'the figure "twenty-three hundred and forty" was not heard' in R['voice heard'][1] and len(d.windows) == 1
          and report(ctx)['second_reading'][0]['counts'] is False and [p['heard'] for p in report(ctx)['phases'] if p['name'] == 'nb'] == [12],
          'a second reading that is worse than the first does not count: the first one stands, and fails')
        ctx = _fixture(os.path.join(root, 'seam_disagree'))
        d = _Double(ctx, heard_with(nb='The notebook counts 14 late'), second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=d)
        rep = report(ctx)
        t(R['voice heard'][0] and rep['second_reading'][0]['counts'] and [(f['script'], f['heard']) for f in rep['second_reading'][0]['first_heard']] == [('forty-one', '14')]
          and [e['verdict'] for e in rep['worth_your_ear'] if e['what'].startswith('"forty-one" was heard as "14" in the first reading of the line')] == ['listed']
          and '4 worth your ear' in R['voice heard'][1],
          'a figure the first reading heard another way and the second as written: the better reading counts, and the place stays on the list for a person\'s ear')
        R = rows(ctx, transcriber=_Double(ctx, heard_with(nb='The notebook counts 14 late'), second={'nb': HEARD_OK['nb'].replace('41', '14')}), fresh=True)
        rep = report(ctx)
        t(not R['voice heard'][0] and 'the figure "forty-one" was heard as "14"' in R['voice heard'][1] and rep['second_reading'][0]['counts'] and rep['second_reading'][0]['first_heard'] == [],
          'when both readings hear the other figure it fails, and it is not listed as a disagreement of the two')
        ctx = _fixture(os.path.join(root, 'seam_close'), gaps={'hook': 0.1, 'nb': 0.1})
        d = _Double(ctx, heard_with(nb='The notebook counts 41 late'), second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=d)
        P = {p['name']: p for p in report(ctx)['phases']}
        t(R['voice heard'][0] and d.windows == [(round(P['hook']['end'], 2), round(P['ask']['start'], 2))] and P['nb']['start'] - P['hook']['end'] < PHASE_PAD,
          'the window keeps clear of the lines next to it: where they are closer than a quarter of a second it starts where one ends and ends where the other starts')

        class _Early(object):
            """The double, with one word of the film timed somewhere else and without a length: a recogniser that drops
            part of a line was measured to put the last word of the line before it inside that line's window."""
            name = 'test double'

            def __init__(self, double, word, at):
                self.double, self.word, self.at, self.window = double, word, at, double.window

            def __call__(self, film):
                words = self.double(film)
                if not os.path.basename(film).startswith('vo_'):
                    k = max(i for i, w in enumerate(words) if w[0].strip() == self.word)
                    words[k] = [words[k][0], self.at, self.at, 0.9]
                return sorted(words, key=lambda w: w[1])
        ctx = _fixture(os.path.join(root, 'seam_neighbour'))
        nb_start = [p['start'] for p in ctx['vo_phases']['phases'] if p['name'] == 'nb'][0]
        d = _Double(ctx, heard_with(nb='The notebook counts 41 late'), second={'nb': HEARD_OK['nb']})
        R = rows(ctx, transcriber=_Early(d, 'late.', nb_start + 0.02))
        P = {p['name']: p for p in report(ctx)['phases']}
        t(R['voice heard'][0] and "'nb' was read a second time" in R['voice heard'][1] and P['hook']['heard_as_written'] == P['hook']['words'] and P['nb']['match'] == 1.0,
          'the last word of the line before, which the first reading timed inside the window, is kept when the window is read again')
        eight = [('p%d' % i, 'narrator', s) for i, s in enumerate((
            'The red van leaves at dawn.', 'A blue truck waits by the gate.', 'Green crates fill the yard.', 'The yellow lift is slow today.',
            'White lorries queue on the ramp.', 'A black car blocks the lane.', 'Grey pallets lean on the wall.', 'The pink trolley needs a charge.'))]
        ctx = _fixture(os.path.join(root, 'seam_many'), lines=eight, glossary=None, lexicon=None)
        d = _Double(ctx, {}, drop=tuple(n for n, _voice, _text in eight[1:]))
        R = rows(ctx, transcriber=d)
        t(not R['voice heard'][0] and 'nothing was heard' in R['voice heard'][1] and len(d.windows) == REREAD_MAX == 6 and len(report(ctx)['second_reading']) == 6,
          'a film with seven lines missing is not a film with a dropped line: six of them are read again, no more')

        # ---- the narration track as a second witness
        print('-- the narration track as a second witness')
        ctx = _fixture(os.path.join(root, 'witness'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, track=heard_with(close='Depots report every night.')))
        rep = report(ctx)
        note = open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.txt'), encoding='utf-8').read()
        t(R['voice heard'][0] and dict((d['script'], d['on_track']) for d in rep['differences']) == {'passed': 'differs', 'Depots report': 'as written'}
          and 'at the start of the line; heard as written on the narration track' in note and 'colour"); heard as written' not in note
          and [e['on_track'] for e in rep['worth_your_ear']] == [None, 'differs', 'as written'],
          'a difference in the film that the same model hears as written on the narration track says so, in the ear list and in the report; one heard on both does not')
        R = rows(ctx, transcriber=_Double(ctx, heard_with(hook=HEARD_OK['hook'].replace('Three depots', 'Free depots')), track=HEARD_OK), fresh=True)
        dd = [d for d in report(ctx)['differences'] if d['figure'] == 'Three'][0]
        t(not R['voice heard'][0] and 'the figure "Three" was heard as "Free"' in R['voice heard'][1] and dd['on_track'] == 'as written' and dd['verdict'] == 'fail',
          'the verdict does not change: a figure misheard in the film fails, whatever the track says')
        ctx = _fixture(os.path.join(root, 'witness_extra'), gaps={'nb': 3.0})
        nb_end, _heard = ends(ctx, 'nb')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, extra=[('Thank', nb_end + 1.0), ('you.', nb_end + 1.3)]))
        note = open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.txt'), encoding='utf-8').read()
        t('"Thank you" was heard in a wordless stretch; the narration track has no such words' in note, 'words heard in the film that the track does not have say so too')

        # ---- the size of the model: a tiny or a base model lists, a small one decides
        print('-- the size of the model')

        def folder(name, heads):
            path = os.path.join(root, 'models', name)
            os.makedirs(path, exist_ok=True)
            open(os.path.join(path, 'model.bin'), 'wb').write(b'0')
            if heads is not None:
                with open(os.path.join(path, 'config.json'), 'w', encoding='utf-8') as fh:
                    json.dump({'alignment_heads': heads}, fh)
            return path
        t(model_size(folder('acme-speech-a', [[1, 0], [3, 4]]), 'acme-speech-a') == ('tiny', 'its alignment heads')
          and model_size(folder('acme-speech-b', [[3, 3], [5, 7]]), 'acme-speech-b')[0] == 'base' and model_size(folder('acme-speech-c', [[6, 6], [11, 4]]), 'acme-speech-c')[0] == 'small'
          and model_size(folder('acme-speech-d', [[13, 1], [23, 4]]), 'acme-speech-d')[0] == 'medium' and model_size(folder('acme-speech-e', [[10, 1], [31, 4]]), 'acme-speech-e')[0] == 'large',
          'the size is read from the model itself: the deepest decoder layer among the alignment heads in its config.json')
        t(model_size(folder('speech-base', None), 'speech-base') == ('base', "its folder's name") and model_size(None, 'acme/faster-speech-small.en')[0] == 'small'
          and model_size(folder('distil-large-v3', [[1, 0]]), 'distil-large-v3')[0] == 'large' and model_size(folder('acme-turbo', [[3, 0]]), 'acme-turbo')[0] == 'large'
          and model_size(folder('small-talk', [[3, 3], [5, 7]]), 'small-talk')[0] == 'small' and model_size(folder('database', None), 'database') == (None, None)
          and model_size(folder('speech-base-v2', [[6, 6], [11, 4]]), 'speech-base-v2') == ('small', 'its alignment heads'),
          'without that list the folder\'s name says it; a short decoder named for a larger size is taken at its name; "database" names no size; '
          'a deep decoder is a small model or larger whatever its folder is called')
        t(not decides('tiny', DEFAULTS) and not decides('base', DEFAULTS) and decides('small', DEFAULTS) and decides('large', DEFAULTS) and decides(None, DEFAULTS)
          and decides('base', dict(DEFAULTS, trust_model=True)),
          'a tiny and a base model do not decide; a small one and larger ones do; an unknown size counts as small; "trust_model" lets a smaller model decide')
        free = heard_with(hook=HEARD_OK['hook'].replace('Three depots', 'Free depots'))
        ctx = _fixture(os.path.join(root, 'size_base'))
        R = rows(ctx, transcriber=_Double(ctx, free, size='base'))
        rep = report(ctx)
        dd = [d for d in rep['differences'] if d['figure'] == 'Three'][0]
        note = open(os.path.join(ctx['project'], 'out', 'qa', 'voice_check.txt'), encoding='utf-8').read()
        t(R['voice heard'][0] and 'warn: 1 finding of a base model, which lists and does not fail (a model of at least the small size decides' in R['voice heard'][1]
          and 'the figure "Three" was heard as "Free"' in R['voice heard'][1] and dd['verdict'] == 'warn' and dd['held'] and rep['decides'] is False and rep['model_size'] == 'base'
          and 'model is of the base size' in note and 'base size: lists, does not fail' in R['voice heard'][1],
          'with a base model a misheard figure is a warn:, and the row says a model of at least the small size decides')
        ctx = _fixture(os.path.join(root, 'size_small'))
        R = rows(ctx, transcriber=_Double(ctx, free, size='small'))
        t(not R['voice heard'][0] and 'the figure "Three" was heard as "Free"' in R['voice heard'][1] and 'does not fail' not in R['voice heard'][1] and report(ctx)['decides'] is True,
          'the same finding with a small model fails')
        ctx = _fixture(os.path.join(root, 'size_base_clean'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, size='base'))
        t(R['voice heard'][0] and 'warn:' not in R['voice heard'][1] and 'base size: lists, does not fail; a model of at least the small size decides' in R['voice heard'][1],
          'a base model that found nothing passes too, and the row still says that a model of at least the small size decides')
        ctx = _fixture(os.path.join(root, 'size_trust'), qa={'voice_check': {'trust_model': True}})
        R = rows(ctx, transcriber=_Double(ctx, free, size='base'))
        t(not R['voice heard'][0] and 'the figure "Three" was heard as "Free"' in R['voice heard'][1], 'and with a base model whose project says "trust_model": true')
        ctx = _fixture(os.path.join(root, 'size_name'))
        d = _Double(ctx, dict(mush, ask='Where did the late trucks go this week?'), offset=0.08)
        d.name = 'acme-speech-tiny'
        R = rows(ctx, transcriber=d)
        t(R['voice heard'][0] and '2 findings of a tiny model' in R['voice heard'][1] and "'ask' match 0.13, under 0.75" in R['voice heard'][1] and 'overall match' in R['voice heard'][1]
          and [p['name'] for p in report(ctx)['phases'] if p['held']] == ['ask'] and not R['voice sync'][0] and '80 ms later in the film' in R['voice sync'][1],
          'a line and a film under their limits are held the same way (the size came from the name); voice sync is held to its limit with every size')

        # ---- the ear list and the listing of what was heard
        print('-- the ear list, the listing')
        ctx = _fixture(os.path.join(root, 'endings'))
        R = rows(ctx, transcriber=_Double(ctx, heard_with(hook=HEARD_OK['hook'].replace('Three depots send', 'Three depot send'))))
        ears = report(ctx)['worth_your_ear']
        t(R['voice heard'][0] and ears[-1]['what'].startswith('"depots" was heard as "depot": only the ending differs (in "Three depots send their")')
          and ears[-1]['clock'] == '0:01' and [e['ending'] for e in ears] == [False, False, False, True] and ears[1]['what'].startswith('"passed" was heard as "past" (in'),
          'a difference that is only a final -s or -ed is named as an ending and listed last, though it is the earliest; "passed" heard as "past" is not one')
        times = [('count', 'narrator', 'The pallets came back thirty-four times out of ninety.'), ('rest', 'narrator', 'The depot sends its late orders to Acme Console.')]
        ctx = _fixture(os.path.join(root, 'times'), lines=times, glossary=None, lexicon=None)
        R = rows(ctx, transcriber=_Double(ctx, {'count': 'The pallets came back 34 times out of 90.'}))
        count = report(ctx)['phases'][0]
        t(R['voice heard'][0] and count['heard_text'] == 'The pallets came back 34 times out of 90.' and count['match'] == 1.0,
          'the listing of what was heard in a phase is the recogniser\'s own wording: it keeps the "times" the reader drops after a number')
        R = rows(ctx, transcriber=_Double(ctx, {'count': 'The pallets came back 34 out of 90.'}), fresh=True)
        t(report(ctx)['phases'][0]['heard_text'] == 'The pallets came back 34 out of 90.', 'and it does not show a word that was not heard')

        # ---- voice sync
        print('-- voice sync')
        ctx = _fixture(os.path.join(root, 'late'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=0.08))
        t(R['voice heard'][0] and not R['voice sync'][0] and '80 ms later in the film than on its own track vo_film.mp3' in R['voice sync'][1] and 'lands early' in R['voice sync'][1],
          'a narration that sits 80 ms late in the film fails voice sync and passes voice heard')
        ctx = _fixture(os.path.join(root, 'early'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=-0.2))
        t(not R['voice sync'][0] and '200 ms earlier in the film' in R['voice sync'][1] and 'lands late' in R['voice sync'][1], 'a narration 200 ms early fails')
        ctx = _fixture(os.path.join(root, 'edge'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=0.049))
        t(R['voice sync'][0], 'an offset of 49 ms passes')
        for lag in (0.131, -0.112):                              # the two ends of what three local models read on true narration
            ctx = _fixture(os.path.join(root, 'lag%+d' % round(1000 * lag)))
            R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, lag=lag))
            t(R['voice sync'][0] and '+0 ms against the narration track' in R['voice sync'][1] and '%+.0f ms off its word times' % (1000 * lag) in R['voice sync'][1]
              and 'warn:' not in R['voice sync'][1], 'a recogniser that reads every word %+.0f ms off does not fail a film that is on its word times' % (1000 * lag))
        ctx = _fixture(os.path.join(root, 'lag_and_late'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, lag=-0.112, offset=0.08))
        t(not R['voice sync'][0] and '80 ms later in the film' in R['voice sync'][1] and 'lag of -112 ms is taken out' in R['voice sync'][1],
          'and does not hide a film that is 80 ms late: the bare median reads -32 ms, the film fails at +80')
        ctx = _fixture(os.path.join(root, 'oldtiming'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, lag=0.4))
        t(not R['voice sync'][0] and 'the narration track vo_film.mp3 is heard 400 ms later than its own word times' in R['voice sync'][1] and 'not from this track' in R['voice sync'][1],
          'a track that reads 400 ms off its own word times fails: no recogniser lags that far')
        ctx = _fixture(os.path.join(root, 'notrack'), track=False)
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=0.08))
        t(R['voice sync'][0] and 'warn: held to 250 ms and not to 50: vo_film.mp3 is not in the project' in R['voice sync'][1],
          'without the narration track the bare offset is held to 250 ms and the row says the 50 ms limit was not applied')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=-0.3), fresh=True)
        t(not R['voice sync'][0] and '300 ms earlier than its word times say' in R['voice sync'][1] and 'more than a recogniser' in R['voice sync'][1], 'and 300 ms fails there too')
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=0.3), fresh=True)
        t(not R['voice sync'][0] and '300 ms later than its word times say' in R['voice sync'][1] and 'seems to have a lead-in' in R['voice sync'][1]
          and 'voice_check.lead_s to 0.3' in R['voice sync'][1], '300 ms later in every phase fails as well, and is named as a likely lead-in')
        ctx = _fixture(os.path.join(root, 'trackitself'))
        d = _Double(ctx, HEARD_OK, lag=0.131)
        R = rows(dict(ctx, film=os.path.join(ctx['project'], 'vo_film.mp3')), transcriber=d)
        t(R['voice sync'][0] and '+131 ms' in R['voice sync'][1] and 'on the narration track itself' in R['voice sync'][1] and 'warn:' not in R['voice sync'][1] and d.calls == 1,
          'checking the narration track itself reports the recogniser\'s lag and transcribes the file once')
        ctx = _fixture(os.path.join(root, 'onephase'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=0.01, shift={'answer': 0.4}))
        t(R['voice sync'][0] and "warn: 'answer' sits +400 ms off the rest of the film (21 words)" in R['voice sync'][1] and '+10 ms against' in R['voice sync'][1],
          'one phase 400 ms off the rest of the film is a warn: %s' % R['voice sync'][1].split('warn: ')[-1])
        ctx = _fixture(os.path.join(root, 'unvoiced'))
        ctx['vo_phases'] = {'total': ctx['vo_phases']['total'], 'phases': [p for p in ctx['vo_phases']['phases'] if p['name'] != 'ask']}
        ctx['words'] = {k: v for k, v in ctx['words'].items() if k != 'ask'}
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK))
        t(not R['voice heard'][0] and "'ask' match 0.00" in R['voice heard'][1] and "'ask' is in vo_script.py and has no start on the narration clock" in R['voice heard'][1]
          and 'where the script is silent' not in R['voice heard'][1], 'a line of the script that was never voiced fails as that line, and the detail says it is not on the clock')
        ctx = _fixture(os.path.join(root, 'notimes'), marks=False)
        R = rows(ctx, transcriber=_Double(_fixture(os.path.join(root, 'notimes_ref')), HEARD_OK))
        t(R['voice heard'][0] and not R['voice sync'][0] and 'film_words.json' in R['voice sync'][1], 'without the scripted word times voice heard still runs and voice sync fails as a missing input')
        ctx = _fixture(os.path.join(root, 'unmeasurable'))
        R = rows(ctx, transcriber=_Double(ctx, {n: 'mm mm mm mm' for n in HEARD_OK}))
        t(not R['voice sync'][0] and 'not measurable' in R['voice sync'][1] and not R['voice heard'][0], 'a film whose words do not match cannot be timed: both rows fail')
        ctx = _fixture(os.path.join(root, 'edited'))
        ctx['phases'] = [{'name': n, 'voice': v, 'text': tx if n != 'ask' else 'Which carriers were late on the northern route this week?'} for n, v, tx in LINES]
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK))
        t(not R['voice heard'][0] and "word timings of 'ask' do not match" in R['voice heard'][1], 'a line edited after it was voiced fails its phase and the detail says the timing is older than the script')

        # ---- a film with a lead-in: the narration clock starts some way into the film
        print('-- a lead-in')
        ctx = _fixture(os.path.join(root, 'lead'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=1.5))
        t0_passed = [d['t'] for d in report(ctx)['differences'] if d['script'] == 'passed'][0]
        t(not R['voice sync'][0] and 'heard 1500 ms later in the film than on its own track vo_film.mp3' in R['voice sync'][1] and 'the film seems to have a lead-in' in R['voice sync'][1]
          and 'set qa.json voice_check.lead_s to 1.5' in R['voice sync'][1] and 'lands early' not in R['voice sync'][1],
          'a narration that is 1.5 s later in every phase is named as a likely lead-in, with the key: %s' % R['voice sync'][1][70:150])
        ctx = _fixture(os.path.join(root, 'lead_set'), qa={'voice_check': {'lead_s': 1.5}})
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=1.5))
        rep = report(ctx)
        t(R['voice sync'][0] and R['voice heard'][0] and '+0 ms against the narration track' in R['voice sync'][1] and 'starts 1.5 s into the film (lead_s)' in R['voice sync'][1]
          and rep['sync']['lead_s'] == 1.5 and abs([d['t'] for d in rep['differences'] if d['script'] == 'passed'][0] - t0_passed - 1.5) < 0.011,
          'with "lead_s": 1.5 the same film reads +0 ms, and the times in the ear list are film times')
        ctx = _fixture(os.path.join(root, 'lead_uneven'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=1.5, shift={'answer': 0.4}))
        t(not R['voice sync'][0] and 'lead-in' not in R['voice sync'][1] and 'lands early' in R['voice sync'][1] and "'answer' sits +400 ms off" in R['voice sync'][1],
          'an offset that is not the same in every phase is not called a lead-in')
        ctx = _fixture(os.path.join(root, 'lead_early'))
        R = rows(ctx, transcriber=_Double(ctx, HEARD_OK, offset=-0.52))
        t(not R['voice sync'][0] and 'lead-in' not in R['voice sync'][1] and '520 ms earlier in the film' in R['voice sync'][1] and 'lands late' in R['voice sync'][1],
          'nor is a narration that comes early, nor one that is 80 ms late (above)')
        ctx = _fixture(os.path.join(root, 'lead_track'), qa={'voice_check': {'lead_s': 1.5}})
        R = rows(dict(ctx, film=os.path.join(ctx['project'], 'vo_film.mp3')), transcriber=_Double(ctx, HEARD_OK))
        t(R['voice sync'][0] and '+0 ms over' in R['voice sync'][1] and 'on the narration track itself' in R['voice sync'][1],
          'the narration track itself is read on its own clock: the lead is not added to it')
        t('voice_check.lead_s' in bad_config(dict(DEFAULTS, lead_s=-1)) and 'voice_check.lead_s' in bad_config(dict(DEFAULTS, lead_s='1.5'))
          and 'voice_check.speech_filter' in bad_config(dict(DEFAULTS, speech_filter='yes')) and 'voice_check.trust_model' in bad_config(dict(DEFAULTS, trust_model=1))
          and bad_config(dict(DEFAULTS, lead_s=1.5, speech_filter=True, trust_model=True)) is None,
          'a lead that is no number of seconds, and a speech_filter or trust_model that is not true or false, are refused with the key named')

        # ---- the recogniser's own speech filter: off unless asked for
        print('-- the speech filter')
        asked = []

        class _Engine(object):
            def transcribe(self, wav, **kw):
                asked.append(kw)
                return [], type('I', (), {'language': 'en'})()
        G = globals()
        keep_engine = G['load_engine']
        G['load_engine'] = lambda path: _Engine()
        try:
            transcribe('film.wav', 'model', 'en-GB', 5)
            transcribe('film.wav', 'model', 'en', 5, True)
        finally:
            G['load_engine'] = keep_engine
        t(asked[0] == {'language': 'en', 'word_timestamps': True, 'beam_size': 5} and asked[1] == dict(asked[0], vad_filter=True),
          'the recogniser is called without its speech filter by default, and with it when "speech_filter" is true')
        ctx = _fixture(os.path.join(root, 'filter'))
        d = _Double(ctx, HEARD_OK)
        rows(ctx, transcriber=d)
        rows(ctx, transcriber=d)
        made = d.calls
        ctx['qa'] = {'voice_check': {'speech_filter': True}}
        R = rows(ctx, transcriber=d)
        t(made == 2 and d.calls == 4 and report(ctx)['speech_filter'] is True and 'stored transcript' not in R['voice heard'][1],
          'a transcript made without the filter is not reused with it: the film and the track are read again')

        def no_filter(film):
            raise RuntimeError('the speech filter needs a package that is not installed')
        ctx = _fixture(os.path.join(root, 'filter_missing'), qa={'voice_check': {'speech_filter': True}})
        R = rows(ctx, transcriber=no_filter)
        t(all(not o and "configured but an input is missing: the recogniser's speech filter" in x for o, x in R.values()),
          'a speech filter that is asked for and cannot be used is a missing input, and the rows say which')
        ctx['qa'] = {'voice_check': {}}
        R = rows(ctx, transcriber=no_filter)
        t(all(not o and 'gate crashed: RuntimeError' in x for o, x in R.values()), 'the same error without the key is a crash of the gate, as any other')

        # ---- other languages, the crash path, the CLI
        print('-- another language, a crash, the command line')
        de = [('eins', 'narrator', 'Die Acme Konsole zeigt 41 versp\u00e4tete Auftr\u00e4ge in drei Regionen.')]
        ctx = _fixture(os.path.join(root, 'de'), lines=de, qa={'voice_check': {'language': 'de'}}, glossary=None, lexicon=None)
        R = rows(ctx, transcriber=_Double(ctx, {'eins': 'Die Acme Konsole zeigt 41 versp\u00e4tete Auftr\u00e4ge in drei Regionen.'}))
        t(R['voice heard'][0] and R['voice sync'][0], 'a narration in another language is compared word for word')
        R = rows(ctx, transcriber=_Double(ctx, {'eins': 'Die Acme Konsole zeigt 14 versp\u00e4tete Auftr\u00e4ge in drei Regionen.'}), fresh=True)
        t(not R['voice heard'][0] and 'the figure "41" was heard as "14"' in R['voice heard'][1], 'and a figure in digits is still held')
        # a second-language run of qa_film.py: `words` are the source words on the variant's clock (here each one 0.6 s after the
        # translated word in its place), `spoken` is what the voice says
        cues = {'eins': [{'t': round(m['t'] + 0.6, 3), 'w': w}
                         for m, w in zip(ctx['words']['eins'], 'Acme Console shows forty-one late orders in three regions'.split())]}
        vctx = dict(ctx, variant='de', spoken=ctx['words'], words=cues)
        R = rows(vctx, transcriber=_Double(vctx, {'eins': de[0][2]}), fresh=True)
        rep = report(vctx)
        t(R['voice heard'][0] and R['voice sync'][0] and 'warn:' not in R['voice heard'][1] and rep['stale_timing'] == [] and rep['have_times']
          and spoken_words(vctx) is vctx['spoken'] and spoken_words(ctx) is ctx['words'],
          'a second-language run: the rows read the voice\'s own word times (ctx["spoken"]) and pass; a caller that passes none is read from ctx["words"]')
        R = rows(dict(vctx, variant=None, spoken=None), transcriber=_Double(vctx, {'eins': de[0][2]}), fresh=True)
        t(not R['voice sync'][0] and 'is heard 600 ms earlier than its own word times say' in R['voice sync'][1]
          and "word timings of 'eins' do not match" in R['voice heard'][1],
          'the same film held against the source words fails voice sync and warns of stale timings: the false alarm that the key stops')
        R = rows(dict(vctx, spoken=None), transcriber=_Double(vctx, {'eins': de[0][2]}), fresh=True)
        t(R['voice heard'][0] and not R['voice sync'][0] and 'configured but an input is missing: the scripted word times' in R['voice sync'][1]
          and 'do not match' not in R['voice heard'][1],
          'a second-language run with no word times of its own never falls back on the source words: voice sync names the missing input')
        registered = type(sys)('vo_script')                      # what qa_film.py --variant registers: the variant's own script
        registered.VOICES = {'narrator': ('de-DE-AcmeDreiNeural', '+0%')}
        registered.SCENES = {'film': {'phases': [{'name': 'eins', 'voice': 'narrator', 'text': de[0][2]}]}}
        kept = sys.modules.get('vo_script')
        sys.modules['vo_script'] = registered
        try:
            of_variant, of_film = script_rows(vctx, WS), script_rows(ctx, WS)
        finally:
            if kept is None:
                sys.modules.pop('vo_script', None)
            else:
                sys.modules['vo_script'] = kept
        t(of_variant[1] == {'narrator': 'de-DE-AcmeDreiNeural'} and [r['name'] for r in of_variant[0]] == ['eins'] and of_film[1].get('narrator') == 'en-GB-AcmeOneNeural',
          'a second-language run takes the engine voices from the script registered as vo_script, the variant\'s own; the film itself reads vo_script.py as before')
        R = run(ctx, transcriber=lambda film: 1 // 0, fresh=True)
        t([n for n, _o, _d in R] == GATE_NAMES and all(not o and 'gate crashed: ZeroDivisionError' in x for _n, o, x in R), 'a run that breaks fails one row per name')
        def cli(*args):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                return main(list(args)), buf.getvalue()
        t(cli()[0] == 2 and cli(os.path.join(root, 'nowhere'))[0] == 2 and cli(os.path.join(root, 'honest'), '--nope')[0] == 2,
          'the command line: no project, a folder that is not one, an unknown option: usage, exit 2')
        _fixture(os.path.join(root, 'cli'), qa={})
        code, out = cli(os.path.join(root, 'cli'))
        t(code == 0 and out.count('warn: not run') == 2 and 'voice heard' in out and 'voice sync' in out,
          'the command line runs the rows on a project that has no "voice_check" block (asked for by name); with no model they say so and exit 0')
        code, out = cli(os.path.join(root, 'honest'), '--scene', 'audition')
        t(code == 0 and 'no narration in this film' in out and '"audition"' in out, '--scene reads another scene of vo_script.py; one that is not there is said')
        with open(os.path.join(root, 'cli', 'qa.json'), 'w', encoding='utf-8') as fh:
            fh.write('{"voice_check": {"model": ')
        t(cli(os.path.join(root, 'cli'))[0] == 2, 'a qa.json that cannot be read is a usage error: nothing is checked on settings nobody chose')

        # ---- the audio path
        print('-- the audio path')
        wav = os.path.join(root, 'tone.wav')
        try:
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=220:duration=1.5', '-ar', '48000', '-ac', '2', wav], check=True, capture_output=True)
            out = extract_wav(wav, os.path.join(root, 'tone16.wav'))
            t(abs((os.path.getsize(out) - 44) / 32000.0 - 1.5) < 0.05, 'the film\'s audio is extracted as 16 kHz mono')
            try:
                extract_wav(os.path.join(root, 'honest', 'film.json'), os.path.join(root, 'none.wav'))
                t(False, 'a file with no audio raises')
            except RuntimeError as e:
                t('no audio could be read' in str(e), 'a file with no audio is reported, not transcribed')
            ctx = _fixture(os.path.join(root, 'mute'), qa={'voice_check': {'model': fake}})
            G['have_engine'] = lambda: True
            R = rows(ctx)
            G['have_engine'] = keep
            t(all(not o and 'configured but an input is missing: the sound of the film' in x for o, x in R.values()),
              'a film whose sound cannot be decoded fails both rows as a missing input, before any model is loaded')
            mix = os.path.join(root, 'tone_then_silence.wav')    # one second of tone at -15 dBFS, then one second of digital silence
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', "aevalsrc='if(lt(t,1),0.25*sin(2*PI*220*t),0)':d=2:s=48000", mix],
                           check=True, capture_output=True)
            L = film_levels(mix)
            L.speech = L.median([(0.1, 0.9)])
            t(len(L.db) == 100 and abs(L.speech + 15.05) < 0.5 and L.under(1.5, 1.6) == [SILENT_DBFS] * 5 and L.under(1.99, 2.5)[-1] == SILENT_DBFS,
              'the level of a film is read in 20 ms windows: %.1f dBFS under the tone, %.0f in digital silence and after the end of the file' % (L.speech, SILENT_DBFS))
            t(L.silent(1.2, 1.4) == (True, round(L.speech - SILENT_DBFS, 1)) and L.silent(0.2, 0.4)[0] is False and L.silent(1.6, 1.8)[0] is True and L.silent(5.0, 5.2)[0] is True,
              'words over silence, and words after the end of the file, sit in silence (%.0f dB under the speech level); words over the tone do not' % (L.speech - SILENT_DBFS))
            t(L.silent(0.3, 0.45)[0] is False and L.silent(0.3, 0.45, True)[0] is False and L.silent(0.7, 1.4)[0] is False and L.silent(0.7, 1.4, True)[0] is True
              and L.silent(0.5, 1.4, True)[0] is False and Levels([-20.0] * 10).silent(0.0, 0.1) == (None, None),
              'silence has to last half a second after the words; 0.3 s of sound at the start is the tail of the word before when the words follow it, 0.5 s is not; '
              'without a speech level nothing is called silent')
            t(L.silent(0.7, 1.4, True, 1.0)[0] is True and L.silent(0.7, 1.4, True, 0.98)[0] is False and L.silent(0.7, 1.4, True, 0.7)[0] is False,
              'that sound is a tail only when the last of the words starts after it has ended: a word that starts on it was spoken')
            t(film_levels(os.path.join(root, 'honest', 'film.json')) is None, 'a file whose sound cannot be decoded has no levels: nothing in it is called silent')
            part = cut_wav(extract_wav(mix, os.path.join(root, 'mix16.wav')), os.path.join(root, 'part.wav'), 0.5, 1.5)
            P = film_levels(part)
            t(os.path.getsize(part) == 44 + 32000 and len(P.db) == 50 and P.db[10] > -20.0 and P.db[40] == SILENT_DBFS,
              'one stretch of the film is cut out as a file of its own for a second reading: 0.5 to 1.5 s is 1.0 s, half tone and half silence')
        except (OSError, subprocess.CalledProcessError):
            print('  SKIP  ffmpeg not found: the extraction was not run')
        model = model or env
        if not model:
            print('  SKIP  the real recogniser (pass --model <local model folder>, or set %s)' % MODEL_ENV)
        elif not have_engine():
            print('  SKIP  the real recogniser (the speech-recognition package is not installed)')
        else:
            line = 'The Acme Console shows forty one late orders in three regions. The answer comes back from the same data in nine seconds.'
            spoken = os.path.join(root, 'spoken.wav')
            if not _os_voice(line, spoken):
                print('  SKIP  the real recogniser (this machine has no offline system voice to speak the test line)')
            else:
                eng = os.path.join(root, 'engine')
                ctx = _fixture(eng, lines=[('line', 'narrator', line)], qa={'voice_check': {'model': model}}, glossary=None, lexicon=None)
                track = os.path.join(eng, 'vo_film.mp3')
                shutil.copyfile(spoken, track)                   # the narration track: the decoder reads the content, not the name
                folder, label, _conf = model_dir({'model': model}, eng)
                t0 = time.perf_counter()
                first, meta = heard_words(track, eng, dict(DEFAULTS), folder, store='voice_heard_track.json')
                took = time.perf_counter() - t0
                t(len(first) >= 15 and all(a[1] <= b[1] for a, b in zip(first, first[1:])) and first[-1][2] < 30,
                  'the real recogniser (%s) returns %d timed words for %.1f s of speech in %.1f s, model load included' % (label, len(first), meta['audio_s'], took))
                # This voice gives no word times, so the recogniser's reading of the track stands in for them: the track
                # then sits on its word times by construction, and the two films below are held against it.
                text = ''.join(w[0] for w in first).strip()
                ctx['words'] = {'line': [{'t': w[1], 'w': w[0].strip().strip('.,?!')} for w in first]}
                ctx['vo_phases'] = {'total': first[-1][2], 'phases': [{'name': 'line', 'start': 0.0, 'dur': first[-1][2]}]}
                ctx['phases'] = [{'name': 'line', 'voice': 'narrator', 'text': text}]
                for rel, doc in (('vo/film_phases.json', ctx['vo_phases']), ('vo/film_words.json', ctx['words'])):
                    with open(os.path.join(eng, rel), 'w', encoding='utf-8') as fh:
                        json.dump(doc, fh)
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', spoken, '-af', 'volume=0.5', ctx['film']], check=True, capture_output=True)
                R = rows(ctx)
                rep = json.load(open(os.path.join(eng, 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
                t(R['voice heard'][0] and R['voice sync'][0] and rep['sync']['reference'] == 'track' and abs(rep['sync']['offset_ms']) <= 30,
                  'the film (the narration 6 dB lower, encoded as the mux encodes it) against its narration track: %s' % R['voice sync'][1][:64])
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', spoken, '-af', 'volume=0.5,adelay=500:all=1', ctx['film']], check=True, capture_output=True)
                R = rows(ctx)
                rep = json.load(open(os.path.join(eng, 'out', 'qa', 'voice_check.json'), encoding='utf-8'))
                t(not R['voice sync'][0] and abs(rep['sync']['offset_ms'] - 500) < 60 and 'ms later in the film than on its own track' in R['voice sync'][1],
                  'the same narration laid 500 ms late in the film is measured %+.0f ms against the track and fails voice sync' % rep['sync']['offset_ms'])
                t(rep['model_size'] in SIZES and rep['model_size_from'] in ('its alignment heads', "its folder's name") and rep['decides'] == decides(rep['model_size'], DEFAULTS),
                  'the size of this model is told from %s: %s, which %s' % (rep['model_size_from'], rep['model_size'], 'decides' if rep['decides'] else 'lists and does not fail'))
                half = round(first[len(first) // 2][1] + 0.5 - 0.15, 3)      # the second half of the line, in the film that is 500 ms late
                got = heard_again(ctx['film'], eng, dict(DEFAULTS), folder, None, [('line', half, round(first[-1][2] + 1.0, 3))], 'en').get('line') or []
                t(abs(len(got) - (len(first) - len(first) // 2)) <= 3 and all(w[1] >= half - 0.05 for w in got)
                  and 'line' in (_json(os.path.join(eng, 'out', 'qa', 'voice_heard.json')) or {}).get('windows', {}),
                  'one stretch of the film read again on its own: %d words from %.2f s on, on the film clock, kept beside the transcript' % (len(got), half))
                wav16 = extract_wav(spoken, os.path.join(root, 'spoken16.wav'))
                plain, _lang = transcribe(wav16, folder, 'en', 5)
                try:
                    filtered, _lang = transcribe(wav16, folder, 'en', 5, True)
                    t(abs(len(filtered) - len(plain)) <= 2, 'with its own speech filter switched on the recogniser returns %d words for the same line (%d without)' % (len(filtered), len(plain)))
                except (ImportError, RuntimeError) as e:
                    print('  SKIP  the speech filter of this package cannot be used here (%s)' % ' '.join(str(e).split())[:80])
                code, out = cli(eng, '--model', model, '--phases')
                t(code in (0, 1) and 'voice heard' in out and 'voice sync' in out and '  phase         match  words  heard' in out and 'Narration transcribed from the finished film' in out,
                  'the command line on the project: both rows, what was heard for each phase, the paragraph for the delivery notes')
                spoken_as = atoms_of(WS, line, [])
                C = compare(spoken_as, atoms_of(WS, *heard_text(first)))
                print('     the test line as the recogniser wrote it: %s (%d of %d words as written)' % (text[:110], sum(1 for x in C['sa'] if x), len(spoken_as)))
    finally:
        if env is not None:
            os.environ[MODEL_ENV] = env
        shutil.rmtree(root, ignore_errors=True)
    print('voice_gate selftest %s' % ('PASS' if ok[0] else 'FAIL'))
    return 0 if ok[0] else 1


# ---------------------------------------------------------------- command line
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts, pos, i = {}, [], 0
    while i < len(argv):
        a = argv[i]
        if a in ('--model', '--language', '--scene') and i + 1 < len(argv):
            opts[a[2:]] = argv[i + 1]
            i += 1
        elif a in ('--fresh', '--json', '--phases', '--selftest'):
            opts[a[2:]] = True
        elif a.startswith('--'):
            print('unknown option %s\n%s' % (a, __doc__.split('\n\n')[-1]), file=sys.stderr)
            return 2
        else:
            pos.append(a)
        i += 1
    if opts.get('selftest'):
        return selftest(opts.get('model'))
    if not pos or not os.path.exists(os.path.join(pos[0], 'film.json')):
        print('usage: python gates/voice_gate.py <project> [audio] [--scene NAME] [--model DIR] [--language en] [--phases] [--fresh] [--json]'
              '   (the project folder holds film.json)', file=sys.stderr)
        return 2
    proj = os.path.abspath(pos[0])
    cfg, qa = _json(os.path.join(proj, 'film.json')), _json(os.path.join(proj, 'qa.json'))
    for rel, doc in (('film.json', cfg), ('qa.json', qa)):
        if not isinstance(doc, dict) and (rel == 'film.json' or os.path.exists(os.path.join(proj, rel))):
            print('%s cannot be read as a JSON object: nothing was checked' % rel, file=sys.stderr)
            return 2
    qa = qa or {}
    name = opts.get('scene') or cfg.get('name', 'film')
    block = dict(qa['voice_check']) if isinstance(qa.get('voice_check'), dict) else {}       # asked for by name: the rows run
    block.update({k: opts[k] for k in ('model', 'language') if k in opts})
    audio = pos[1] if len(pos) > 1 else 'vo_%s.mp3' % name if opts.get('scene') else cfg.get('output', 'out/%s.mp4' % name)
    audio = audio if len(pos) > 1 and os.path.exists(audio) else os.path.join(proj, audio)      # a path as typed, else inside the project
    ctx = {'project': proj, 'cfg': cfg, 'qa': dict(qa, voice_check=block), 'name': name, 'film': os.path.abspath(audio),
           'vo_phases': _json(os.path.join(proj, 'vo', name + '_phases.json')), 'words': _json(os.path.join(proj, 'vo', name + '_words.json'))}
    res = run(ctx, fresh=bool(opts.get('fresh')))
    ran = any('out/qa/voice_check.json' in d for _n, _o, d in res)
    if opts.get('json'):
        print(json.dumps([{'name': n, 'ok': o, 'detail': d} for n, o, d in res], indent=1, ensure_ascii=False))
    else:
        for n, o, d in res:
            print('  %-18s %s  %s' % (n, 'PASS' if o else 'FAIL', d))
        rep = _json(os.path.join(proj, 'out', 'qa', 'voice_check.json')) if ran else None
        if rep and opts.get('phases'):
            print('\n  phase         match  words  heard')
            for p in rep['phases']:
                print('  %-12s  %5.2f  %2d/%-2d  %s' % (p['name'][:12], p['match'], p['heard_as_written'], p['words'], p['heard_text']))
        if rep:
            print('\n' + rep['note'])
    return 0 if all(o for _n, o, _d in res) else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
