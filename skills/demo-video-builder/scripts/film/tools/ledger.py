# -*- coding: utf-8 -*-
"""ledger.py — media.jsonl, the per-film ledger of every asset that goes into a film (v4, media area; v5.3 release).

A booth or customer film ships music, SFX, fonts, b-roll stills and a product recording. The ledger answers
"where did that track / font / clip come from, and can we show it?" in one command, and lets the QA gate
`gates/ledger_gate.py` refuse a film whose bed has no licence on file.

    python tools/ledger.py adopt  [--project DIR] [--by NAME]           bulk-register existing assets (ffprobe facts,
                                  [--recording PATH ...]                 sha256); music/sfx/font/image start UNKNOWN
    python tools/ledger.py add    <path> --kind music --licence "..." [--licence-url U] [--attribution A]
                                  [--commercial-ok yes|no] [--source licensed|recording|extracted|generated|bundled|existing]
                                  [--url SRC] [--description D] [--by NAME] [--used-in FILM]
    python tools/ledger.py list   [--kind K] [--unknown] [--json]
    python tools/ledger.py index                                         regenerate media_index.md
    python tools/ledger.py used   <path> <film>                          mark an asset as used in a deliverable
    python tools/ledger.py check                                         exit 1 on any UNKNOWN licence or stale sha256
    python tools/ledger.py voice   --confirmed-by NAME --terms-url URL [--audiences internal,customer,public]
                                   [--provider P] [--voice ID]           a person read the speech service's terms (v5.3)
    python tools/ledger.py footage <path> --third-party stock|press|public-domain|customer-supplied
                                   [--licence "..." --licence-url U --attribution A --commercial-ok yes|no] [--url SRC]
                                   [--shows "..." --stands-for "..." --legible-text "..." --checked-by NAME [--date D]]
                                   [--credit "..." | --no-credit] [--no-endorsement yes|no] [--people-condition "..."]
    python tools/ledger.py people  <path> --status none|behind|distant|identifiable|unreviewed --by NAME
                                   [--clean-window A-B] [--crop "..."] [--permission "..."]
    python tools/ledger.py name    "<invented name>" [--type organisation] [--register "..." --result clear|match
                                   --checked-by NAME [--date D]] [--note "..."] [--retire]
    python tools/ledger.py --selftest
    exit 0 ok · 1 findings (check) · 2 usage

Record (one JSON object per line; `path` is POSIX-relative to the project):

    {"id": "music_001", "kind": "music", "path": "music/bed.mp3", "sha256": "…", "bytes": 1234567,
     "probe": {"duration": 92.3, "sample_rate": 48000, "channels": 2, "codec": "mp3"},
     "source": {"kind": "licensed", "url": "https://…", "recording": null, "window": null, "provider": null},
     "licence": {"name": "Acme Library Licence", "url": "https://…", "attribution": "", "commercial_ok": true},
     "description": "bed", "added_by": "a.author", "date": "2026-10-01T12:00:00Z", "used_in": ["out/Acme_Film.mp4"]}

Rules:
  * append-only and keyed by path. A path can have several records; the newest one counts (the one lowest in the
    file: no dates are compared). History survives rejections;
  * ids are <kind>_NNN (zero-padded to 3); duration is stored rounded to 0.1 s (QA keeps using vo/<name>_phases.json);
  * writes are serialised by a lock file beside the ledger: 15 s stale-steal, 20 s acquire timeout;
  * malformed lines are skipped, never fatal; media_index.md is regenerated after every write;
  * kinds: music | sfx | footage | image | font | voice | deliverable (the last one is written by tools/export.py);
  * music / sfx / font / image need a licence;
  * adopt is idempotent (skips paths already registered unless the file changed) and never matches by fuzzy words.

v5.3: nothing is cleared before a person has looked (records written from now on carry "format": 2).
  * voice. `source` holds {provider, voice, model} read from the NORMALISED VOICES entry of vo_script.py
    (tts_providers.normalize_voice) and nothing else: never the raw entry, never a profile name or a config path. The
    assembled track lists its voices under `source.voices`. `licence` gains {terms_url, audiences, confirmed_by}. A
    generated voice starts with audiences internal + customer. `public` is added only by `ledger.py voice`, which records
    who read the service's terms and where they are. A free consumer read-aloud client gives no publishing licence by
    itself, so a public film either records that confirmation or is voiced with a licensed engine.
  * footage. The product recording is recording.mp4, any file or folder named with `adopt --recording`, and any file a
    clip in clips.json names with "file", unless one of the folders on its path is a media folder (vo, broll, music,
    assets, sfx, fonts, images, img, logo) or a folder kept for other people's material (footage, stock, press,
    third-party, third_party, thirdparty, downloads, reels). A broll/<clip>/ folder that clips.json traces to a product
    recording is extracted from it. Every other video, and every broll folder or image clips.json does not trace, is
    THIRD-PARTY: `source.kind` "third-party", `source.third_party` stock | press | public-domain | customer-supplied
    (null until recorded), licence UNKNOWN until recorded, plus three blocks:
        vetting    {shows, stands_for, legible_text, checked_by, date}    what the clip really shows, what the film uses
                                                                          it as, which signs or screens can be read
        conditions {credit, no_endorsement, people}                       what the source asks for
        people     {status, clean_window, crop, permission, reviewed_by, date}
                   status none | behind | distant | identifiable | unreviewed. A clip starts unreviewed, and a clip
                   that changes after its review is unreviewed again. tools/people_check.py makes the sheets a person
                   reviews; only `ledger.py people` records the result, and a status that clears a clip counts only
                   beside the name of the person who looked (reviewed_by).
    Frames the film made itself (a rendered plate, an animation) are neither the product recording nor third-party. A
    person says so once: `ledger.py add <path> --kind footage --source generated --licence "Rendered for this film"`.
    A record a person or 5.3 wrote keeps its class. A 5.2.6 record is read again by these rules on the next adopt.
  * names. An invented organisation name is recorded with `ledger.py name`, with the register it was checked against,
    the result, who checked and when. A name is not a file, so its record has no `path`: records(), current(), the asset
    counts and every other reader that keys on path (5.2.6 tools, the review pack) pass over it. names() returns them.
  * the leak gate reads this file as authored text: keep the terms on the never-on-screen list out of every note.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys, time
from contextlib import contextmanager

KINDS = ('music', 'sfx', 'footage', 'image', 'font', 'voice', 'deliverable')
LICENSABLE = ('music', 'sfx', 'font', 'image')          # kinds that must carry a real licence before QA passes
UNKNOWN = 'UNKNOWN'
LOCK_STALE_S, LOCK_TIMEOUT_S = 15.0, 20.0
LEDGER_FILE, INDEX_FILE = 'media.jsonl', 'media_index.md'

AUDIO_EXT = {'.mp3', '.wav', '.ogg', '.m4a', '.aac', '.flac'}
IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico', '.bmp'}
VIDEO_EXT = {'.mp4', '.webm', '.mov', '.mkv'}
FONT_EXT = {'.ttf', '.otf', '.woff', '.woff2'}
SCAN_DIRS = ('vo', 'broll', 'music', 'assets', 'sfx', 'fonts', 'images', 'img', 'logo')
# v5.3: folders people keep other people's material in. A clips.json source under one of them (or under a media folder)
# is never taken for the product recording by its place alone; `adopt --recording PATH` says otherwise.
THIRD_PARTY_DIRS = ('footage', 'stock', 'press', 'third-party', 'third_party', 'thirdparty', 'downloads', 'reels')
SKIP_DIRS = {'out', 'node_modules', '.history', '__pycache__', '.git', '.media', 'snap', '.cache'}
SKIP_NAMES = {'clips.js', 'meta.json'}

# v5.3 release fields
FORMAT = 2                                              # "format": 2 marks a record written by 5.3 (its class is kept as recorded)
AUDIENCES = ('internal', 'customer', 'public')          # film.json "destination": what a voice can be cleared for
DEFAULT_AUDIENCES = ('internal', 'customer')            # a generated voice until a person confirms the service's terms
THIRD_PARTY = 'third-party'                             # source.kind of footage that is not the product recording
THIRD_PARTY_KINDS = ('stock', 'press', 'public-domain', 'customer-supplied')
OWN_FOOTAGE = ('recording', 'extracted')                # source.kind of the product recording and of what is extracted from it
VETTING_KEYS = ('shows', 'stands_for', 'legible_text', 'checked_by', 'date')
PEOPLE_STATUS = ('none', 'behind', 'distant', 'identifiable', 'unreviewed')
PEOPLE_CLEAR = ('none', 'behind', 'distant')            # what a public film may show without anybody's permission
BLOCKS = ('vetting', 'conditions', 'people')            # per-record blocks that survive a re-registration
NAME_KIND, NAME_RESULTS = 'name', ('clear', 'match')    # an invented name and its register check (no file behind it)
VOICE_PROVIDERS = {                                     # provider id -> (what kind of service it is, what that means for publishing)
    'edge': ('a free consumer read-aloud client', 'it gives no licence to publish what it speaks'),
    'oci_speech': ('a cloud speech service', 'its terms decide what may be published'),
}
PRIVATE_VOICE_KEYS = ('profile', 'config_file', 'region', 'auth')     # provider configuration that never enters the ledger

DEFAULT_LICENCE = {
    'footage': {'name': 'Own recording', 'url': '', 'attribution': '', 'commercial_ok': True},      # the product recording only
    'deliverable': {'name': 'Derived from this film', 'url': '', 'attribution': '', 'commercial_ok': True},
}


# ----------------------------------------------------------------------------------------------- helpers
def posix_rel(project, path):
    """Project-relative POSIX path (the ledger never stores backslashes or absolute paths). Directories end with '/'."""
    rel = os.path.relpath(os.path.abspath(path), os.path.abspath(project)).replace('\\', '/')
    return rel + '/' if os.path.isdir(os.path.join(project, rel)) and not rel.endswith('/') else rel


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def sha256_dir(path):
    """Digest of a footage directory (broll/<clip>/): sha256 over sorted "relname sha256" lines. Returns (hex, bytes, n)."""
    h, total, n = hashlib.sha256(), 0, 0
    for root, dirs, files in os.walk(path):
        dirs.sort()
        for f in sorted(files):
            p = os.path.join(root, f)
            rel = os.path.relpath(p, path).replace('\\', '/')
            h.update(('%s %s\n' % (rel, sha256_file(p))).encode('utf-8'))
            total += os.path.getsize(p); n += 1
    return h.hexdigest(), total, n


def ffprobe_facts(path):
    """Container/stream facts via ffprobe: duration (0.1 s), width, height, codec, sample_rate, channels. Images fall
    back to Pillow; fonts and unknown files return {}. Never raises."""
    facts = {}
    try:
        r = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                            'format=duration,format_name:stream=codec_type,codec_name,width,height,sample_rate,channels',
                            '-of', 'json', path], capture_output=True, text=True, timeout=60)
        j = json.loads(r.stdout or '{}')
        fmt = j.get('format', {})
        if fmt.get('duration') not in (None, 'N/A'):
            facts['duration'] = round(float(fmt['duration']), 1)
        if fmt.get('format_name'):
            facts['container'] = fmt['format_name'].split(',')[0]
        for s in j.get('streams', []):
            if s.get('codec_type') == 'video' and 'width' not in facts:
                facts['width'], facts['height'], facts['codec'] = int(s.get('width', 0)), int(s.get('height', 0)), s.get('codec_name')
            elif s.get('codec_type') == 'audio' and 'sample_rate' not in facts:
                facts['sample_rate'] = int(s.get('sample_rate', 0)); facts['channels'] = int(s.get('channels', 0))
                facts.setdefault('codec', s.get('codec_name'))
    except Exception:
        pass
    if 'width' not in facts and os.path.splitext(path)[1].lower() in IMAGE_EXT:
        try:
            from PIL import Image
            with Image.open(path) as im:
                facts['width'], facts['height'] = im.size
        except Exception:
            pass
    return facts


def infer_kind(rel):
    """Kind from folder + extension (POSIX-relative path). None = not a media asset (configs, scripts, renders)."""
    low = rel.lower()
    base, ext = os.path.basename(low), os.path.splitext(low)[1]
    if base in SKIP_NAMES or re.search(r'\.part\d+\.mp4$', low) or low.startswith('out/'):
        return None
    if ext in FONT_EXT:
        return 'font'
    if ext in AUDIO_EXT:
        if low.startswith('vo/') or '/voice/' in low or '/narrat' in low or re.match(r'^vo_[^/]+\.mp3$', low):
            return 'voice'
        if low.startswith('sfx/') or '/sfx/' in low or '/sound' in low:
            return 'sfx'
        return 'music'                                  # music/, bgm/, assets/… default for audio
    if ext in VIDEO_EXT:
        return 'footage'
    if ext in IMAGE_EXT:
        if low.startswith('broll/') or '/broll/' in low:
            return 'footage'                            # extracted real pixels
        return 'image'
    return None


def voice_licence(source=None):
    """What a voice is on record for before anybody has read the speech service's terms: internal and customer showings.
    `public` is added only by a recorded confirmation (Ledger.confirm_voice). Nothing here says a voice may be published."""
    s = source or {}
    name = 'Own recording' if s.get('kind') == 'recording' else 'Generated speech (%s)' % (s.get('provider') or 'provider not recorded')
    return {'name': name, 'url': '', 'attribution': '', 'commercial_ok': None, 'terms_url': '', 'audiences': list(DEFAULT_AUDIENCES),
            'confirmed_by': None}


def default_licence(kind, source=None):
    """The licence a new record starts with. Only the product recording, what is extracted from it and the film's own
    exports start cleared; a voice starts with its default audiences; everything else starts UNKNOWN."""
    if kind == 'voice':
        return voice_licence(source)
    if kind == 'footage' and (source or {}).get('kind') not in OWN_FOOTAGE:
        return {'name': UNKNOWN, 'url': '', 'attribution': '', 'commercial_ok': None}
    return dict(DEFAULT_LICENCE.get(kind) or {'name': UNKNOWN, 'url': '', 'attribution': '', 'commercial_ok': None})


def licence_ok(rec):
    """A record is cleared when its licence name is present and not UNKNOWN, and commercial use is not refused."""
    lic = rec.get('licence') or {}
    name = (lic.get('name') or '').strip()
    return bool(name) and name.upper() != UNKNOWN and lic.get('commercial_ok') is not False


def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).replace(microsecond=0).isoformat().replace('+00:00', 'Z')


def today():
    return datetime.date.today().isoformat()


# ----------------------------------------------------------------------------------------------- v5.3: voices
def voice_audiences(rec):
    """The audiences a voice record is cleared for. A record without the field (written by 5.2.6) reads as the default:
    internal and customer, never public. `public` counts only beside the name of the person who confirmed it and the
    terms they read: a list edited by hand is not a confirmation."""
    lic = rec.get('licence') or {}
    a = lic.get('audiences')
    if not isinstance(a, (list, tuple)):
        return list(DEFAULT_AUDIENCES)
    confirmed = bool(str(lic.get('confirmed_by') or '').strip()) and bool(str(lic.get('terms_url') or '').strip())
    return [x for x in AUDIENCES if x in a and (x != 'public' or confirmed)]


def voice_parts(rec):
    """[(provider, voice id, model)] of a voice record: one entry for a phase take, several for an assembled track. A record
    5.2.6 wrote with the whole VOICES entry as its voice is read through scrub_record, so no message, gate detail or report
    ever repeats a profile name or a config path."""
    s = scrub_record(rec)[0].get('source') or {}
    if isinstance(s.get('voices'), list) and s['voices']:
        return [(v.get('provider'), v.get('voice'), v.get('model')) for v in s['voices'] if isinstance(v, dict)]
    return [(s.get('provider'), s.get('voice') if isinstance(s.get('voice'), str) else None, s.get('model'))]


def voice_label(rec):
    """'edge AcmeVoice' for one voice, 'edge AcmeVoice + oci_speech AcmeGuide' for a track, for messages. A narrator the
    team recorded (source.kind "recording") reads 'own recording', not 'provider not recorded'."""
    parts, unnamed = [], 'own recording' if (rec.get('source') or {}).get('kind') == 'recording' else 'provider not recorded'
    for p, v, _ in voice_parts(rec):
        t = ' '.join(x for x in (p or unnamed, v) if x)
        if t not in parts:
            parts.append(t)
    return ' + '.join(parts)


def provider_note(provider):
    """One clause about a speech provider for a report: what kind of service it is and what that means for publishing."""
    kind, means = VOICE_PROVIDERS.get(provider, ('a speech service this tool has no note on', 'its terms decide what may be published'))
    return '%s is %s: %s' % (provider or 'the provider (not on record)', kind, means)


def _tts_module(project):
    """tts_providers.py, loaded by path from the project (a scaffold copies it there) or from the plugin tree; None when absent."""
    here = os.path.dirname(os.path.abspath(__file__))
    for d in (project, os.path.join(here, '..'), os.path.join(here, '..', '..')):
        p = os.path.join(d, 'tts_providers.py')
        if os.path.exists(p):
            dwb, sys.dont_write_bytecode = sys.dont_write_bytecode, True
            try:
                import importlib.util
                spec = importlib.util.spec_from_file_location('_fde_ledger_tts_providers', p)
                mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
                return mod
            except Exception:
                continue
            finally:
                sys.dont_write_bytecode = dwb
    return None


def safe_voice(raw, tts=None):
    """{'provider', 'voice', 'model'} of one VOICES entry, read through tts_providers.normalize_voice when it is available.
    Only these three values leave this function: no rate, no profile name, no config path, no region, no raw entry."""
    norm = None
    if tts is not None:
        try:
            norm = tts.normalize_voice(raw)
        except Exception:
            norm = None
    if norm is None:                                        # the same two shapes, read without the provider module
        if isinstance(raw, (list, tuple)) and raw:
            norm = {'provider': 'edge', 'voice': raw[0]}
        elif isinstance(raw, dict):
            norm = {'provider': str(raw.get('provider', 'edge')).lower(), 'voice': raw.get('voice'), 'model': raw.get('model')}
        else:
            norm = {}
    clean = lambda v: str(v) if isinstance(v, (str, int, float)) and str(v).strip() else None
    return {'provider': clean(norm.get('provider')), 'voice': clean(norm.get('voice')), 'model': clean(norm.get('model'))}


def _load_vo_script(project, rel='vo_script.py'):
    """vo_script.py (or another script file of the project, `rel`) imported by path under a private name (no sys.modules
    entry, no bytecode file); None when it cannot be read."""
    p = os.path.join(project, rel)
    if not os.path.exists(p):
        return None
    import importlib.util
    cwd, dwb = os.getcwd(), sys.dont_write_bytecode
    sys.path.insert(0, project); sys.dont_write_bytecode = True
    try:
        os.chdir(project)
        spec = importlib.util.spec_from_file_location('_fde_ledger_vo_script', p)
        mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
        return mod
    except (Exception, SystemExit):                         # a script that exits or raises on import: provenance stays unrecorded
        return None
    finally:
        os.chdir(cwd); sys.dont_write_bytecode = dwb
        if project in sys.path:
            sys.path.remove(project)


def variant_scripts(project):
    """The script files of the film's second-language cuts: film.json variants[].script, each once, vo_script.py left
    out. [] for a film with no variants, and on any error reading film.json."""
    try:
        with open(os.path.join(project, 'film.json'), encoding='utf-8-sig') as f:
            cfg = json.load(f)
    except (OSError, ValueError):
        return []
    out = []
    for v in cfg.get('variants') if isinstance(cfg, dict) and isinstance(cfg.get('variants'), list) else []:
        s = v.get('script') if isinstance(v, dict) else None
        if isinstance(s, str) and s.strip() and os.path.normcase(os.path.normpath(s)) != os.path.normcase('vo_script.py') and s not in out:
            out.append(s)
    return out


def voice_map(project):
    """{'files': {'<scene>_<phase>': {provider, voice, model, phase}}, 'tracks': {'<scene>': [{provider, voice, model}]}}
    from vo_script.py VOICES + SCENES + PLACED, then from every script file a film.json variant names (a second
    language is voiced from its own file, with its own VOICES; vo_script.py keeps an entry both files define).
    Both are empty when no script can be read."""
    files, tracks, tts = {}, {}, []
    for rel in ['vo_script.py'] + variant_scripts(project):
        mod = _load_vo_script(project, rel)
        if mod is None:
            continue
        if not tts:
            tts.append(_tts_module(project))
        voices, seen = getattr(mod, 'VOICES', None) or {}, {}

        def info(key, voices=voices, seen=seen):
            if key not in seen:
                seen[key] = safe_voice(voices[key], tts[0]) if key in voices else {'provider': None, 'voice': None, 'model': None}
            return seen[key]
        for group, items in ((getattr(mod, 'SCENES', None) or {}, 'phases'), (getattr(mod, 'PLACED', None) or {}, 'beats')):
            if not isinstance(group, dict):
                continue
            for scene, body in group.items():
                for p in (body or {}).get(items) or []:
                    if not isinstance(p, dict) or not p.get('name'):
                        continue
                    i = info(p.get('voice'))
                    key = '%s_%s' % (scene, p['name'])
                    if rel == 'vo_script.py' or key not in files:      # a variant never replaces an entry of vo_script.py
                        files[key] = dict(i, phase=str(p['name']))
                    lst = tracks.setdefault(str(scene), [])
                    if i not in lst:
                        lst.append(i)
    return {'files': files, 'tracks': tracks}


def scrub_record(rec):
    """(record, changed). A voice record written by 5.2.6 can hold the whole VOICES entry as text in source.voice, with
    the provider's profile name and config path. Keep the voice id and drop the rest."""
    src = rec.get('source') if isinstance(rec, dict) else None
    if not isinstance(src, dict) or rec.get('kind') != 'voice':
        return rec, False
    changed, v = False, src.get('voice')
    if isinstance(v, str) and v.lstrip()[:1] in ('{', '(', '['):
        m = re.search(r"""['"]voice['"]\s*:\s*['"]([^'"]+)['"]""", v)
        src = dict(src, voice=m.group(1) if m else None); changed = True
    if any(k in src for k in PRIVATE_VOICE_KEYS):
        src = {k: x for k, x in src.items() if k not in PRIVATE_VOICE_KEYS}; changed = True
    return (dict(rec, source=src), True) if changed else (rec, False)


def scrub_text(text):
    """(text, n): ledger text with every such voice record scrubbed. Every other line is kept byte for byte."""
    out, n = [], 0
    for line in text.splitlines(True):
        body = line.strip()
        if body.startswith('{'):
            try:
                rec, changed = scrub_record(json.loads(body))
            except ValueError:
                rec, changed = None, False
            if changed:
                line = json.dumps(rec, ensure_ascii=False) + line[len(line.rstrip('\r\n')):]; n += 1
        out.append(line)
    return ''.join(out), n


# ----------------------------------------------------------------------------------------------- v5.3: footage, people, names
def media_folder(path):
    """The folder on a path that marks a file as media or as other people's material (SCAN_DIRS, THIRD_PARTY_DIRS), or
    None. Every folder of the path counts, also for a file outside the project: 'footage/raw/reel.mp4' -> 'footage'."""
    for part in str(path).replace('\\', '/').lower().split('/')[:-1]:
        if part in SCAN_DIRS or part in THIRD_PARTY_DIRS:
            return part
    return None


def is_third_party(rec):
    return rec.get('kind') == 'footage' and (rec.get('source') or {}).get('kind') == THIRD_PARTY


def is_unclassified(rec):
    """A footage record written by 5.2.6 whose origin was never recorded: neither the recording, nor extracted from it,
    nor third-party. The next adopt classifies it."""
    return (rec.get('kind') == 'footage' and rec.get('format') != FORMAT
            and (rec.get('source') or {}).get('kind') not in OWN_FOOTAGE + (THIRD_PARTY,))


def vetting_missing(rec):
    """What a third-party footage record still lacks before the `footage vetted` gate passes; [] when complete."""
    src, vet = rec.get('source') or {}, rec.get('vetting') or {}
    miss = [] if src.get('third_party') in THIRD_PARTY_KINDS else ['kind']
    if not licence_ok(rec):
        miss.append('licence')
    return miss + [k for k in VETTING_KEYS if not str(vet.get(k) or '').strip()]


def people_state(rec):
    """(status, cleared, note) of a footage record's people review. status is None when the record needs no review (the
    product recording without a people block). `cleared` is what a PUBLIC film needs: nobody in the picture, people seen
    from behind, people too distant to recognise, or identifiable people with a recorded permission. Any of these counts
    only beside the name of the person who looked (reviewed_by): a status written by hand or by a tool is not a review."""
    p = rec.get('people')
    if not isinstance(p, dict):
        if not is_third_party(rec):
            return None, True, ''
        p = {}
    st = str(p.get('status') or 'unreviewed').lower()
    if st in PEOPLE_CLEAR + ('identifiable',) and not str(p.get('reviewed_by') or '').strip():
        return 'unreviewed', False, 'status "%s" is on record with no reviewer named' % st
    if st in PEOPLE_CLEAR:
        return st, True, ''
    if st == 'identifiable':
        perm = str(p.get('permission') or '').strip()
        return st, bool(perm), ('permission on record: ' + perm) if perm else 'identifiable people and no permission on record'
    if st == 'unreviewed':
        return st, False, str(p.get('note') or 'not reviewed by a person')
    return st, False, 'status %r is not one of %s' % (st, ' | '.join(PEOPLE_STATUS))


def extraction_sources(records):
    """Paths that other footage records were extracted from. Such a file reaches the film through its extracted frames,
    so the people review belongs to the frames (unless the scene also loads the file itself)."""
    return {(r.get('source') or {}).get('recording') for r in records if r.get('kind') == 'footage' and (r.get('source') or {}).get('recording')}


def name_slug(name):
    return re.sub(r'[^a-z0-9]+', '-', str(name).lower()).strip('-') or 'name'


def name_check_ok(rec):
    """An invented name has a register check on file when the record says where it was checked, the result, who and when."""
    c = rec.get('check') or {}
    return bool(str(c.get('register') or '').strip()) and c.get('result') in NAME_RESULTS and bool(str(c.get('checked_by') or '').strip()) \
        and bool(str(c.get('date') or '').strip())


# ----------------------------------------------------------------------------------------------- the ledger
class Ledger:
    """Append-only JSONL ledger. `Ledger(project)` reads <project>/media.jsonl (or the path film.json names)."""

    def __init__(self, project, path=None):
        self.project = os.path.abspath(project)
        self.path = os.path.join(self.project, path or LEDGER_FILE)
        self.index_path = os.path.join(os.path.dirname(self.path), INDEX_FILE)

    # ---- reading
    def exists(self):
        return os.path.exists(self.path)

    def records(self):
        """Every record in file order; malformed lines are skipped (also a line whose `path` or `kind` is not text)."""
        if not self.exists():
            return []
        out = []
        with open(self.path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                    if isinstance(rec, dict) and rec.get('path') and isinstance(rec['path'], str) and isinstance(rec.get('kind'), str):
                        out.append(rec)
                except ValueError:
                    continue
        return out

    def current(self):
        """{path: record} with only the last record per path, in first-seen order. Media only: an invented name has no
        file and its record has no `path`, so records() and every other reader that keys on path never see it; names()
        returns those."""
        cur = {}
        for r in self.records():
            cur[r['path']] = r
        return cur

    def get(self, path):
        return self.current().get(path if '/' in path or not os.path.isabs(path) else posix_rel(self.project, path))

    def unknown(self):
        """Current records of licensable kinds without a cleared licence."""
        return [r for r in self.current().values() if r.get('kind') in LICENSABLE and not licence_ok(r)]

    def unlicensed_footage(self):
        """Current third-party footage records without a cleared licence (v5.3)."""
        return [r for r in self.current().values() if is_third_party(r) and not licence_ok(r)]

    def voices(self):
        return [r for r in self.current().values() if r.get('kind') == 'voice']

    def names(self, retired=False):
        """Current invented-name records, in first-seen order (v5.3): lines of kind "name" with no `path`, the last one
        for each name. Retired names are left out unless asked for."""
        cur = {}
        if self.exists():
            with open(self.path, encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line.startswith('{'):
                        continue
                    try:
                        r = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(r, dict) and r.get('kind') == NAME_KIND and r.get('name') and not r.get('path'):
                        cur[name_slug(r['name'])] = r
        return [r for r in cur.values() if retired or not r.get('retired')]

    def rel(self, path):
        """The ledger key of a path given on the command line: project-relative POSIX, a folder with its trailing slash."""
        ap = path if os.path.isabs(path) else os.path.join(self.project, path)
        return posix_rel(self.project, ap) if os.path.exists(ap) else path.replace('\\', '/')

    def next_id(self, kind, records=None):
        n = 0
        for r in (records if records is not None else self.records()):
            m = re.match(r'^%s_(\d+)$' % re.escape(kind), str(r.get('id', '')))
            if m:
                n = max(n, int(m.group(1)))
        return '%s_%03d' % (kind, n + 1)

    # ---- writing
    @contextmanager
    def _lock(self):
        lock, t0 = self.path + '.lock', time.time()
        while True:
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)); break
            except FileExistsError:
                try:
                    if time.time() - os.stat(lock).st_mtime > LOCK_STALE_S:
                        os.remove(lock); continue             # steal a stale lock from a dead holder
                except FileNotFoundError:
                    continue
                if time.time() - t0 > LOCK_TIMEOUT_S:
                    raise RuntimeError('timed out acquiring ' + lock)
                time.sleep(0.05)
        try:
            yield
        finally:
            try:
                os.remove(lock)
            except OSError:
                pass

    def append(self, rec):
        """Append one record (id/date filled in if missing) under the lock, then regenerate the index."""
        with self._lock():
            recs = self.records()
            rec = dict(rec)
            rec.setdefault('id', self.next_id(rec['kind'], recs))
            rec.setdefault('date', now_iso())
            rec.setdefault('used_in', [])
            os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            self.write_index(recs + [rec])
        return rec

    def describe(self, path, kind=None):
        """sha256 + probe facts for a file or a footage directory. Returns (sha, bytes, probe, kind)."""
        ap = os.path.join(self.project, path)
        rel = posix_rel(self.project, ap)
        if os.path.isdir(ap):
            sha, nbytes, n = sha256_dir(ap)
            probe, k = {'files': n}, kind or 'footage'
            meta = os.path.join(ap, 'meta.json')
            if os.path.exists(meta):
                try:
                    m = json.load(open(meta, encoding='utf-8'))
                    probe.update({x: m[x] for x in ('kind', 'frames', 'fps', 'w', 'h', 'dur') if x in m})
                    if 'dur' in m:
                        probe['duration'] = round(float(m['dur']), 1)
                except ValueError:
                    pass
            return sha, nbytes, probe, k
        return sha256_file(ap), os.path.getsize(ap), ffprobe_facts(ap), kind or infer_kind(rel)

    def add(self, path, kind=None, licence=None, source=None, description=None, added_by=None, used_in=None, force=False, blocks=None):
        """Register (or re-register) one asset. Returns the record, or the existing one when nothing changed and not force.
        v5.3: footage is classed by footage_source() (nothing but the product recording starts cleared); `blocks` may carry
        {'vetting': {...}, 'conditions': {...}, 'people': {...}}, which otherwise carry over from the last record."""
        ap = os.path.join(self.project, path)
        if not os.path.exists(ap):
            raise FileNotFoundError(ap)
        if os.path.isfile(ap) and os.path.getsize(ap) == 0:
            raise ValueError('refusing a 0-byte asset: ' + path)
        rel = posix_rel(self.project, ap)
        sha, nbytes, probe, k = self.describe(rel, kind)
        if k not in KINDS:
            raise ValueError('kind %r is not one of %s' % (k, '/'.join(KINDS)))
        prev = self.current().get(rel)
        src = {'kind': 'existing', 'url': None, 'recording': None, 'window': None, 'provider': None}; src.update(source or {})
        if k == 'footage':
            src = self.footage_source(rel, src, prev)
        elif k == 'voice' and src.get('kind') == 'existing':
            src = self.voice_source(rel, src, prev)         # the caller states no origin (build_film.py registers the track this way)
        if k == 'voice' and licence is None:
            same = prev is not None and prev.get('format') == FORMAT and prev.get('source') == src
            lic = dict(prev.get('licence') or {}) if same else self._voice_licence_for(src)   # a confirmation on file is not lost by a re-registration
        else:
            lic = dict(default_licence(k, src)); lic.update(licence or {})
        rec = {'kind': k, 'path': rel, 'sha256': sha, 'bytes': nbytes, 'probe': probe, 'source': src, 'licence': lic,
               'description': description or (prev or {}).get('description') or os.path.basename(rel.rstrip('/')),
               'added_by': added_by or (prev or {}).get('added_by') or 'ledger', 'used_in': list(used_in or (prev or {}).get('used_in') or [])}
        rec.update(self._blocks(k, src, prev, sha, blocks))
        if prev and not force and prev.get('sha256') == sha and prev.get('licence') == lic and prev.get('kind') == k \
                and prev.get('source') == src and prev.get('used_in') == rec['used_in'] and all(prev.get(b) == rec.get(b) for b in BLOCKS):
            return prev
        rec['format'] = FORMAT
        if prev:
            rec['id'] = prev['id']                          # the same asset keeps its id across re-registrations
        return self.append(rec)

    # ---- v5.3: the class of a footage record
    def declared_recordings(self, windows=None, extra=()):
        """The product recordings: recording.mp4, the paths given with `adopt --recording`, every file a 5.3 record already
        calls a recording (a person said so), and every file a clip in clips.json names unless a folder on its path is a
        media folder or one kept for other people's material (media_folder): a video inside assets/ or footage/ is media
        until somebody records what it is."""
        windows = self._clip_windows() if windows is None else windows
        cur = self.current()
        out = {'recording.mp4'} | {str(x).replace('\\', '/') for x in (extra or ())}
        for rel, r in cur.items():
            if r.get('kind') == 'footage' and r.get('format') == FORMAT and (r.get('source') or {}).get('kind') == 'recording':
                out.add(rel)
        for srcf, _ in windows.values():
            prev = cur.get(srcf)
            if prev is not None and prev.get('format') == FORMAT:
                continue                                    # a 5.3 record decides (it is in `out` already when it is a recording)
            if media_folder(srcf) is None:
                out.add(srcf)
        return out

    def classify_footage(self, rel, windows=None, declared=None):
        """The source fields of a footage path by the v5.3 rules: the product recording, extracted from it, or third-party."""
        windows = self._clip_windows() if windows is None else windows
        declared = self.declared_recordings(windows) if declared is None else declared
        if rel in declared:
            return {'kind': 'recording'}
        m = re.match(r'^broll/([^/]+)/$', rel)
        if m and m.group(1) in windows:
            srcf, win = windows[m.group(1)]
            return {'kind': 'extracted' if srcf in declared else THIRD_PARTY, 'recording': srcf, 'window': win, 'provider': 'extract_clips.py'}
        return {'kind': THIRD_PARTY}

    def footage_source(self, rel, src, prev=None):
        """The source of a footage record about to be written. A class the caller states is kept (`licensed` means
        third-party); with none stated, a 5.3 record keeps the class it has and anything else is classed by the rules."""
        kind = src.get('kind')
        if kind == 'licensed':
            return dict(src, kind=THIRD_PARTY)
        if kind != 'existing':
            return src
        ps = (prev or {}).get('source') or {}
        if prev and prev.get('format') == FORMAT and ps.get('kind') not in (None, 'existing'):
            keep = {k: v for k, v in ps.items() if src.get(k) is None or k == 'kind'}
            return dict(src, **keep)
        return dict(src, **self.classify_footage(rel))

    def _blocks(self, kind, src, prev, sha, given=None):
        """vetting / conditions / people for a record about to be written: what the caller gives, else what the last record
        held. Third-party footage always carries all three. A people review does not survive a change of the clip."""
        out = {}
        for b in BLOCKS:
            if given and isinstance(given.get(b), dict):
                out[b] = dict(given[b])
            elif prev and isinstance(prev.get(b), dict):
                out[b] = dict(prev[b])
        blank = {'status': 'unreviewed', 'clean_window': None, 'crop': None}
        if kind == 'footage' and src.get('kind') == THIRD_PARTY:
            out.setdefault('vetting', {k: '' for k in VETTING_KEYS})
            out.setdefault('conditions', {'credit': None, 'no_endorsement': None, 'people': None})
            out.setdefault('people', dict(blank))
        else:                                               # not third-party (any more): keep only what somebody put there on purpose
            if out.get('people') == blank:
                out.pop('people')
            if 'vetting' in out and not any(str(out['vetting'].get(k) or '').strip() for k in VETTING_KEYS):
                out.pop('vetting')
            if 'conditions' in out and not any(v not in (None, '') for v in out['conditions'].values()):
                out.pop('conditions')
        p = out.get('people')
        if p and prev and prev.get('sha256') != sha and not (given and given.get('people')) and p.get('status') not in (None, 'unreviewed'):
            out['people'] = {'status': 'unreviewed', 'clean_window': None, 'crop': None,
                             'note': 'the clip changed after the review recorded by %s' % (p.get('reviewed_by') or 'an earlier record')}
        return out

    def amend(self, path, **changes):
        """Append a copy of the current record of `path` with `changes` merged in: a dict value is merged key by key into
        the record's dict of that name, anything else replaces it. The file is hashed again, so what is recorded now is
        bound to the file as it is now. KeyError when the path has no record."""
        rel = self.rel(path)
        prev = self.current().get(rel)
        if not prev:
            raise KeyError(rel)
        new = json.loads(json.dumps(prev)); new.pop('date', None)
        ap = os.path.join(self.project, rel)
        sha = prev.get('sha256')
        if os.path.exists(ap):
            sha = sha256_dir(ap)[0] if os.path.isdir(ap) else sha256_file(ap)
            if sha != prev.get('sha256'):
                sha, nbytes, probe, _ = self.describe(rel, prev.get('kind'))
                new.update({'sha256': sha, 'bytes': nbytes, 'probe': probe})
        for k, v in changes.items():
            new[k] = dict(new[k], **v) if isinstance(v, dict) and isinstance(new.get(k), dict) else v
        if new.get('kind') == 'footage':
            src = dict(new.get('source') or {})
            if src.get('kind') in (None, 'existing', 'licensed'):
                src = self.footage_source(rel, dict(src, kind='licensed' if src.get('kind') == 'licensed' else 'existing'), None)
            if src.get('kind') == THIRD_PARTY and (prev.get('source') or {}).get('kind') != THIRD_PARTY \
                    and 'licence' not in changes and new.get('licence') == DEFAULT_LICENCE['footage']:
                new['licence'] = default_licence('footage', src)   # the 5.2.6 default cleared it before anybody had looked
            new['source'] = src
        blocks = self._blocks(new.get('kind'), new.get('source') or {}, prev, sha, {b: new.get(b) for b in BLOCKS if b in changes})
        for b in BLOCKS:
            new.pop(b, None)
        new.update(blocks)
        new['format'] = FORMAT
        return self.append(new)

    # ---- v5.3: what a person records
    def confirm_voice(self, confirmed_by, terms_url, audiences=None, provider=None, voice=None):
        """A person read a speech service's terms. Every current voice record of that provider (and voice id, when given)
        gets the audiences the terms allow, where the terms are and who confirmed; an assembled track gets what ALL of
        its voices are cleared for. Returns the records written."""
        bad = [a for a in (audiences or []) if a not in AUDIENCES]
        if bad:
            raise ValueError('audiences %s are not among %s' % (bad, ' / '.join(AUDIENCES)))
        if not str(confirmed_by or '').strip() or not str(terms_url or '').strip():
            raise ValueError('a confirmation names who read the terms and where the terms are (confirmed_by, terms_url)')
        auds = [a for a in AUDIENCES if a in (audiences or AUDIENCES)]
        match = lambda p, v: (provider is None or p == provider) and (voice is None or v == voice)
        fields = {'audiences': auds, 'terms_url': str(terms_url).strip(), 'confirmed_by': str(confirmed_by).strip(),
                  'commercial_ok': True if 'public' in auds else None}
        out, clear = [], {}
        recs = self.voices()
        for r in recs:
            if (r.get('source') or {}).get('voices'):
                continue
            p, v, _ = voice_parts(r)[0]
            if match(p, v):
                r = self.amend(r['path'], licence=fields); out.append(r)
            clear[(p, v)] = voice_audiences(r)
        for r in recs:
            if not (r.get('source') or {}).get('voices'):
                continue
            mine, a, touched = voice_audiences(r), None, False
            for p, v, _ in voice_parts(r):
                va = clear.get((p, v))
                if va is None:
                    va = auds if match(p, v) else mine
                touched = touched or match(p, v)
                a = list(va) if a is None else [x for x in a if x in va]
            if touched and a is not None:
                out.append(self.amend(r['path'], licence=dict(fields, audiences=a, commercial_ok=True if 'public' in a else None)))
        return out

    def _voice_licence_for(self, src):
        """The licence of a voice record about to be written: a confirmation already on file for the same provider, voice
        and model carries over to a new take; an assembled track gets what all of its voices are cleared for."""
        lic, singles = voice_licence(src), {}
        for r in self.voices():
            if not (r.get('source') or {}).get('voices'):
                key, l = voice_parts(r)[0], r.get('licence') or {}
                if key not in singles or l.get('confirmed_by'):
                    singles[key] = l
        parts = voice_parts({'source': src})
        if src.get('voices'):
            auds, conf = None, []
            for part in parts:
                l = singles.get(part)
                va = voice_audiences({'licence': l}) if l else list(DEFAULT_AUDIENCES)
                auds = va if auds is None else [x for x in auds if x in va]
                if l and l.get('confirmed_by'):
                    conf.append(l)
            if auds is not None:
                lic['audiences'] = auds
            if conf and len(conf) == len(parts):
                lic.update(confirmed_by=conf[0].get('confirmed_by'), terms_url=conf[0].get('terms_url') or '', commercial_ok=True if 'public' in lic['audiences'] else None)
            return lic
        l = singles.get(parts[0])
        if l and l.get('confirmed_by'):
            lic.update({k: l.get(k) for k in ('audiences', 'terms_url', 'confirmed_by', 'commercial_ok')})
            lic['audiences'] = voice_audiences({'licence': l})
        return lic

    def record_footage(self, path, third_party=None, licence=None, url=None, vetting=None, conditions=None, added_by=None):
        """Record what a person found out about third-party footage: its kind, licence, source, the vetting block and the
        source's conditions. Folders extracted from the same file take its kind, licence and conditions, and its vetting
        when they have none of their own. Returns the record."""
        if third_party is not None and third_party not in THIRD_PARTY_KINDS:
            raise ValueError('third-party kind %r is not one of %s' % (third_party, ' | '.join(THIRD_PARTY_KINDS)))
        rel = self.rel(path)
        prev = self.current().get(rel)
        if not prev:
            prev = self.add(rel, kind='footage', source={'kind': THIRD_PARTY}, added_by=added_by, force=True)
        if prev.get('kind') != 'footage':
            raise ValueError('%s is recorded as %s, not footage' % (rel, prev.get('kind')))
        src = dict(prev.get('source') or {}, kind=THIRD_PARTY)
        if third_party:
            src['third_party'] = third_party
        src.setdefault('third_party', None)
        if url:
            src['url'] = url
        was_tp = is_third_party(prev)
        lic = dict(prev.get('licence') or {}) if was_tp or prev.get('licence') != DEFAULT_LICENCE['footage'] else default_licence('footage', src)
        lic.update(licence or {})
        changes = {'source': src, 'licence': lic}
        vet = {k: v for k, v in (vetting or {}).items() if k in VETTING_KEYS and v is not None}
        if vet:
            if not vet.get('date') and not ((prev.get('vetting') or {}).get('date')):
                vet['date'] = today()
            changes['vetting'] = vet
        cond = {k: v for k, v in (conditions or {}).items() if k in ('credit', 'no_endorsement', 'people')}
        if cond:
            changes['conditions'] = cond
        rec = self.amend(rel, **changes)
        # What was made from this file is the same material, however many steps away: a working copy made from the
        # source, and the frames extracted from that copy (footage/raw/quay.mov -> footage/work/quay.mp4 -> broll/quay/).
        todo, done = [rel], {rel}
        while todo:
            parent = todo.pop(0)
            for child in list(self.current().values()):
                cs = child.get('source') or {}
                if child.get('kind') == 'footage' and child['path'] not in done and cs.get('recording') == parent:
                    ch = {'source': dict(cs, kind=THIRD_PARTY, third_party=rec['source'].get('third_party'), url=rec['source'].get('url')),
                          'licence': dict(rec['licence']), 'conditions': dict(rec.get('conditions') or {})}
                    if not any(str((child.get('vetting') or {}).get(k) or '').strip() for k in VETTING_KEYS):
                        ch['vetting'] = dict(rec.get('vetting') or {})
                    self.amend(child['path'], **ch)
                    done.add(child['path']); todo.append(child['path'])
        return rec

    def record_people(self, path, status, by=None, clean_window=None, crop=None, permission=None, note=None):
        """Record a person's review of who is in a clip. `by` is required for every status but `unreviewed`: a tool never
        clears a clip. clean_window = [first, last] frame of the clip that the film may use; crop = how the picture is
        reframed to keep people out; permission = where an identifiable person's consent is filed."""
        status = str(status or '').lower()
        if status not in PEOPLE_STATUS:
            raise ValueError('status %r is not one of %s' % (status, ' | '.join(PEOPLE_STATUS)))
        if status != 'unreviewed' and not str(by or '').strip():
            raise ValueError('a people review names the person who looked (by)')
        rel = self.rel(path)
        if not self.current().get(rel):
            self.add(rel, force=True)                       # the kind the file has: a clip is footage, a still photo stays an image
        people = {'status': status, 'clean_window': list(clean_window) if clean_window else None, 'crop': crop or None,
                  'permission': permission or None, 'reviewed_by': str(by).strip() if by else None, 'date': today(), 'note': note or None}
        return self.amend(rel, people=people)

    def record_name(self, name, type=None, register=None, result=None, checked_by=None, date=None, note=None, retire=False, added_by=None):
        """Record an invented name (an organisation, a code, a product) and, when given, the register check: where it was
        looked up, `clear` or `match`, who looked and when. Returns the record."""
        name = ' '.join(str(name or '').split())
        if not name:
            raise ValueError('a name record needs the name')
        every = self.names(retired=True)
        prev = next((r for r in every if name_slug(r['name']) == name_slug(name)), None)
        check = dict((prev or {}).get('check') or {})
        if register or result or checked_by:
            if not (str(register or '').strip() and result in NAME_RESULTS and str(checked_by or '').strip()):
                raise ValueError('a register check records the register, the result (%s) and who checked' % ' | '.join(NAME_RESULTS))
            check = {'register': str(register).strip(), 'result': result, 'checked_by': str(checked_by).strip(), 'date': date or today()}
        numbers = [int(m.group(1)) for m in (re.match(r'^name_(\d+)$', str(r.get('id', ''))) for r in every) if m]
        # no `path`: a name is not a file, and every reader that keys on path (5.2.6 tools, the review pack) passes over it
        rec = {'id': prev['id'] if prev else 'name_%03d' % (max(numbers + [0]) + 1), 'kind': NAME_KIND, 'name': name,
               'type': type or (prev or {}).get('type') or 'organisation', 'check': check, 'note': note if note is not None else (prev or {}).get('note'),
               'retired': bool(retire), 'added_by': added_by or (prev or {}).get('added_by') or 'ledger', 'date': now_iso(), 'format': FORMAT}
        with self._lock():
            os.makedirs(os.path.dirname(self.path) or '.', exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        self.write_index()
        return rec

    def scrub(self):
        """Remove provider configuration that 5.2.6 wrote into voice records (scrub_record). This is the one place the
        ledger is rewritten instead of appended to: a profile name or a config path must not stay in a file that a share
        pack can carry. Returns the number of records changed."""
        if not self.exists():
            return 0
        with self._lock():
            with open(self.path, encoding='utf-8', newline='') as f:
                text = f.read()
            new, n = scrub_text(text)
            if n:
                with open(self.path, 'w', encoding='utf-8', newline='') as f:
                    f.write(new)
        return n

    def mark_used(self, path, film):
        rec = self.current().get(path)
        if not rec:
            raise KeyError(path)
        film = film.replace('\\', '/')
        if film in rec.get('used_in', []):
            return rec
        new = dict(rec); new['used_in'] = rec.get('used_in', []) + [film]; new.pop('date', None)
        return self.append(new)

    # ---- adopt
    def _clip_windows(self):
        """clips.json → {clip name: (source file, "a-b s" window text)} so extracted footage records carry their origin."""
        out, cj = {}, os.path.join(self.project, 'clips.json')
        if not os.path.exists(cj):
            return out
        try:
            clips = json.load(open(cj, encoding='utf-8'))
        except ValueError:
            return out
        for c in clips if isinstance(clips, list) else []:
            if not isinstance(c, dict) or not c.get('name'):
                continue                                    # not a clip: a note, a clip with no name (there is no broll folder to trace)
            win = None
            try:
                if 't' in c: win = '%.2f s' % float(c['t'])
                elif 'win' in c: win = '%.2f-%.2f s (median n=%s)' % (c['win'][0], c['win'][1], c.get('n', 1))
                elif 't0' in c and 't1' in c: win = '%.2f-%.2f s' % (c['t0'], c['t1'])
                elif 'layers' in c:
                    ws = ['%.2f-%.2f' % tuple(l['win']) if 'win' in l else '%.2f' % l.get('t', 0) for l in c['layers']]
                    win = 'layers ' + ', '.join(ws) + ' s'
            except (TypeError, ValueError, IndexError, KeyError, AttributeError):
                win = None                                  # a window this tool cannot print does not hide where the clip comes from
            out[str(c['name'])] = (self._clip_file(c.get('file') or 'recording.mp4'), win)
        return out

    def _clip_file(self, f):
        """A clip's source file as the ledger names it: project-relative POSIX, with no "./" and no absolute path into the
        project, so that "./assets/x.mp4" and "assets/x.mp4" are one file to every rule that reads the folder name."""
        f = str(f).replace('\\', '/')
        if os.path.isabs(f):
            try:
                rel = os.path.relpath(f, self.project).replace('\\', '/')
            except ValueError:                              # another drive: there is no relative path, the file is outside the project
                return f
            return f if rel.startswith('../') else rel
        import posixpath
        return posixpath.normpath(f)

    @staticmethod
    def _voice_source(stem, vmap, track=False):
        """(source, description) of a narration file: provider, voice id and model from the normalised VOICES entry.
        `stem` is '<scene>_<phase>' for a phase take and '<scene>' for the assembled track."""
        if track:
            voices = [dict(v) for v in vmap['tracks'].get(stem, [])]
            provs = sorted({v['provider'] for v in voices if v.get('provider')})
            one = voices[0] if len(voices) == 1 else {}
            src = {'kind': 'generated', 'provider': provs[0] if len(provs) == 1 else ('mixed' if provs else None),
                   'voice': one.get('voice'), 'model': one.get('model'), 'voices': voices}
            return src, 'assembled narration track' + (' (%d voices)' % len(voices) if len(voices) > 1 else '')
        info = vmap['files'].get(stem)
        if info:
            return {'kind': 'generated', 'provider': info['provider'], 'voice': info['voice'], 'model': info['model']}, 'narration phase ' + info['phase']
        m = re.match(r'^(.+?)_(.+)$', stem)                # not in the script: the provider is not known, and is not guessed
        return {'kind': 'generated', 'provider': None, 'voice': None, 'model': None}, 'narration phase ' + (m.group(2) if m else stem)

    def voice_source(self, rel, src, prev=None, vmap=None):
        """The source of a voice record about to be written when the caller states no origin. A 5.3 record keeps the origin
        it has (a narrator the team recorded, a provider on record). Otherwise the origin is read from vo_script.py by the
        file's name: vo_<scene>.mp3 beside film.json is the assembled track, vo/<scene>_<phase>.* a phase take. A file the
        script does not name stays as it is: nothing is guessed."""
        ps = (prev or {}).get('source') or {}
        if prev and prev.get('format') == FORMAT and (ps.get('kind') == 'recording' or ps.get('provider') or ps.get('voices')):
            return dict(src, **ps)
        vmap = voice_map(self.project) if vmap is None else vmap
        m = re.match(r'^vo_([^/]+)\.mp3$', rel)
        stem = m.group(1) if m else os.path.splitext(os.path.basename(rel))[0]
        if (stem in vmap['tracks']) if m else (stem in vmap['files']):
            return dict(src, **self._voice_source(stem, vmap, track=bool(m))[0])
        return src

    def adopt(self, by='adopt', verbose=True, recordings=()):
        """Walk the project for media, register what is unregistered or changed, regenerate the index. Returns new records.
        v5.3: `recordings` names further product recordings; records written by 5.2.6 are read again by the rules in the
        module docstring (a voice gets the provider the script really used, a video that is not the product recording
        becomes third-party), and provider configuration an old voice record may hold is removed from the file."""
        n = self.scrub()
        if n and verbose:
            print('  scrubbed %d voice record%s that held a provider configuration' % (n, '' if n == 1 else 's'))
        cur, new, windows, vmap = self.current(), [], self._clip_windows(), voice_map(self.project)
        given = set()                                           # named on the command line: a person's statement, stronger than any record
        for x in recordings or ():
            g = self._clip_file(x)
            gp = os.path.join(self.project, g)
            if os.path.isfile(gp):
                given.add(g)
            elif verbose:                                       # said aloud: a declaration that names nothing must not look like one that worked
                print('  --recording %s: %s' % (x, 'a folder of frames is not a recording. If the film made these frames itself, say so with '
                                                '`ledger.py add <folder> --kind footage --source generated --licence "..."`' if os.path.isdir(gp)
                                                else 'no such file in the project; nothing was declared'))
        declared = self.declared_recordings(windows, given)
        cands = []                                              # (rel, kind, source, description)
        # the product recording(s), and any other file clips.json reads from
        for s in sorted({w[0] for w in windows.values()} | declared):
            if os.path.isfile(os.path.join(self.project, s)):
                src = self.classify_footage(s, windows, declared)
                cands.append((s, 'footage', src, 'product screen recording' if src['kind'] == 'recording' else 'third-party footage: ' + os.path.basename(s)))
        # the assembled narration track(s)
        for f in sorted(os.listdir(self.project)):
            m = re.match(r'^vo_([^/]+)\.mp3$', f)
            if m:
                cands.append((f, 'voice') + self._voice_source(m.group(1), vmap, track=True))
        for d in SCAN_DIRS:
            root = os.path.join(self.project, d)
            if not os.path.isdir(root):
                continue
            if d == 'broll':
                for e in sorted(os.listdir(root)):
                    p = os.path.join(root, e)
                    if os.path.isdir(p):
                        if e in SKIP_DIRS:
                            continue
                        src = self.classify_footage('broll/%s/' % e, windows, declared)
                        cands.append(('broll/%s/' % e, 'footage', src, ('extracted real pixels: ' if src['kind'] == 'extracted' else 'third-party footage: ') + e))
                    elif infer_kind('broll/' + e):
                        cands.append(('broll/' + e, 'footage', self.classify_footage('broll/' + e, windows, declared), e))
                continue
            for r, dirs, files in os.walk(root):
                dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
                for f in sorted(files):
                    rel = posix_rel(self.project, os.path.join(r, f))
                    k = infer_kind(rel)
                    if not k:
                        continue
                    if os.path.getsize(os.path.join(r, f)) == 0:
                        if verbose: print('  skip 0-byte asset %s' % rel)
                        continue
                    src = {'kind': 'existing'}
                    desc = os.path.splitext(f)[0]
                    if k == 'voice':
                        src, desc = self._voice_source(desc, vmap)
                    elif k == 'footage':
                        src = self.classify_footage(rel, windows, declared)
                    cands.append((rel, k, src, desc))
        seen = set()
        for rel, k, src, desc in cands:
            if rel in seen:
                continue                                        # a clips.json source inside a scanned folder is found twice
            seen.add(rel)
            try:
                sha = self.describe(rel, k)[0]
            except Exception as e:
                if verbose: print('  skip %s (%s)' % (rel, e))
                continue
            prev = cur.get(rel)
            mine = prev is not None and prev.get('format') == FORMAT          # written by 5.3: its class stays as recorded
            ps = (prev or {}).get('source') or {}
            # `adopt --recording PATH` on a file (or on the file a folder was extracted from) that is on record as something else
            said = k == 'footage' and (rel in given or (src.get('kind') == 'extracted' and src.get('recording') in given)) and ps.get('kind') != src.get('kind')
            # a 5.3 voice record with no provider on it (registered before the script could be read) and a script that now names one
            bare = mine and k == 'voice' and ps.get('kind') != 'recording' and not ps.get('provider') and not ps.get('voices') \
                and bool(src.get('provider') or src.get('voices'))
            if mine and prev.get('sha256') == sha and not said and not bare:
                continue                                        # idempotent: known and unchanged
            if said:
                pass                                            # the class the rules give with the declaration in force
            elif mine and k == 'footage' and ps.get('kind') not in (None, 'existing'):
                src = {x: ps.get(x) for x in ps}
            elif mine and k == 'voice' and ps.get('kind') == 'recording':
                src = {x: ps.get(x) for x in ps}                 # a narrator recorded by the team, declared by hand
            elif prev is not None and not mine and k == 'footage' and src.get('kind') == THIRD_PARTY and not src.get('recording') \
                    and ps.get('kind') == 'extracted' and ps.get('window') and ps.get('recording') in declared:
                src = {x: ps.get(x) for x in ps}                 # 5.2.6 traced this folder to a product recording; its clip has since left clips.json
            s = {'kind': 'existing', 'url': None, 'recording': None, 'window': None, 'provider': None}; s.update(src)
            if prev is not None and not mine and prev.get('sha256') == sha and not self._legacy_differs(prev, k, s):
                continue                                        # a 5.2.6 record the rules agree with: left as it is
            lic, blocks = (prev or {}).get('licence') if prev else None, None
            if k == 'voice':
                if bare and (lic or {}).get('confirmed_by'):    # a person's confirmation stays; only the name follows the provider now on record
                    lic = dict(lic, name=voice_licence(s)['name'])
                else:
                    lic = self._voice_licence_for(s)
            elif said:
                lic = None                                      # declared the product recording: "Own recording", not what the old class carried
            elif k == 'footage' and s.get('kind') == THIRD_PARTY:
                if prev and not is_third_party(prev) and lic == DEFAULT_LICENCE['footage']:
                    lic = None                                  # 5.2.6 cleared it before anybody had looked
                parent = self.current().get(s.get('recording') or '')
                if parent and is_third_party(parent) and not (prev and is_third_party(prev)):
                    s.update(third_party=parent['source'].get('third_party'), url=parent['source'].get('url'))
                    lic = dict(parent.get('licence') or {})      # extracted from a third-party file: the same material
                    blocks = {'vetting': dict(parent.get('vetting') or {}), 'conditions': dict(parent.get('conditions') or {})}
            rec = self.add(rel, kind=k, source=s, description=desc if not prev else None, added_by=by, licence=lic, force=True, blocks=blocks)
            new.append(rec)
            if verbose:
                flag = ''
                if is_third_party(rec) and vetting_missing(rec):
                    flag = '   <- third-party footage: record its source with `ledger.py footage`, or `adopt --recording` if it is your own'
                elif not licence_ok(rec):
                    flag = '   <- licence %s: fill it in with `ledger.py add`' % UNKNOWN
                print('  %-12s %-9s %s%s' % (rec['id'], rec['kind'], rel, flag))
        self.write_index()
        return new

    @staticmethod
    def _legacy_differs(prev, kind, src):
        """Does a record written by 5.2.6 disagree with what the v5.3 rules say about the same, unchanged file?"""
        if kind == 'voice':
            return True                                         # it names a fixed provider and has no audiences
        if kind == 'footage':
            was = (prev.get('source') or {}).get('kind')
            return (was in OWN_FOOTAGE) != (src.get('kind') in OWN_FOOTAGE) or was not in OWN_FOOTAGE + (THIRD_PARTY,)
        return False

    # ---- the index
    def write_index(self, records=None):
        recs = records if records is not None else self.records()
        cur = {}
        for r in recs:
            cur[r['path']] = r
        rows = list(cur.values())
        unknown = [r for r in rows if (r.get('kind') in LICENSABLE or is_third_party(r)) and not licence_ok(r)]
        lines = ['# media ledger · %d asset%s · %d licence %s' % (len(rows), '' if len(rows) == 1 else 's', len(unknown), UNKNOWN), '',
                 'Generated by tools/ledger.py from %s — do not edit; re-run `ledger.py index`.' % os.path.basename(self.path), '',
                 '| id | kind | dur | dims | licence | commercial | path | source | used in | description |',
                 '|---|---|---|---|---|---|---|---|---|---|']
        for r in rows:
            p, lic, src = r.get('probe') or {}, r.get('licence') or {}, r.get('source') or {}
            dur = ('%.1f s' % p['duration']) if p.get('duration') is not None else ('%d frames' % p['frames'] if p.get('frames') else '—')
            dims = '%sx%s' % (p.get('width') or p.get('w'), p.get('height') or p.get('h')) if (p.get('width') or p.get('w')) else '—'
            com = {True: 'yes', False: 'NO', None: '?'}[lic.get('commercial_ok') if lic.get('commercial_ok') in (True, False) else None]
            s = src.get('kind') or '—'
            if src.get('window'): s += ' ' + src['window']
            if src.get('url'): s += ' ' + src['url']
            cell = lambda x: str(x if x is not None else '').replace('|', '\\|')
            lines.append('| %s |' % ' | '.join(cell(x) for x in (r.get('id'), r.get('kind'), dur, dims, lic.get('name') or UNKNOWN, com,
                                                                   r.get('path'), s, ', '.join(r.get('used_in') or []) or '—', r.get('description'))))
        lines += self._release_sections(rows, self.names())
        os.makedirs(os.path.dirname(self.index_path) or '.', exist_ok=True)
        open(self.index_path, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
        return self.index_path

    @staticmethod
    def _release_sections(rows, names):
        """The v5.3 tables of the index: the audiences each voice may be shown to, third-party footage with its vetting and people
        review, invented names with their register check. A table appears only when the ledger holds such records, so the
        index of a ledger written by 5.2.6 reads as before."""
        cell = lambda x: str(x if x not in (None, '') else '—').replace('|', '\\|').replace('\n', ' ')
        row = lambda *xs: '| %s |' % ' | '.join(cell(x) for x in xs)
        out = []
        voices = [r for r in rows if r.get('kind') == 'voice' and isinstance((r.get('licence') or {}).get('audiences'), list)]
        if voices:
            groups = {}
            for r in voices:
                if (r.get('source') or {}).get('voices'):
                    continue
                own = (r.get('source') or {}).get('kind') == 'recording'          # a narrator the team recorded: no provider to name
                g = groups.setdefault(voice_parts(r)[0] + (own,), {'n': 0, 'aud': None, 'by': None, 'terms': None})
                a, lic = voice_audiences(r), r.get('licence') or {}
                g['n'] += 1
                g['aud'] = a if g['aud'] is None else [x for x in g['aud'] if x in a]
                g['by'], g['terms'] = g['by'] or lic.get('confirmed_by'), g['terms'] or lic.get('terms_url')
            out += ['', '## Voices', '', 'A voice is cleared for `public` only after a person has recorded the confirmation (`ledger.py voice`).', '',
                    '| voice | files | may be shown to | confirmed by | terms |', '|---|---|---|---|---|']
            for (p, v, m, own), g in groups.items():
                label = ' '.join(x for x in (p or ('own recording' if own else 'provider not recorded'), v, ('(model %s)' % m) if m else None) if x)
                out.append(row(label, g['n'], ', '.join(g['aud'] or []), g['by'], g['terms']))
            for r in voices:
                if (r.get('source') or {}).get('voices'):
                    lic = r.get('licence') or {}
                    out.append(row('track %s: %s' % (r['path'], voice_label(r)), 1, ', '.join(voice_audiences(r)), lic.get('confirmed_by'), lic.get('terms_url')))
        third = [r for r in rows if is_third_party(r)]
        if third:
            out += ['', '## Third-party footage', '', 'Licence, vetting and the people review are recorded by a person (`ledger.py footage`, `ledger.py people`).', '',
                    '| path | kind | licence | shows | stands for | legible text | conditions | people | checked |', '|---|---|---|---|---|---|---|---|---|']
            for r in third:
                src, lic, vet, con, ppl = r.get('source') or {}, r.get('licence') or {}, r.get('vetting') or {}, r.get('conditions') or {}, r.get('people') or {}
                cond = '; '.join(x for x in (('credit: ' + str(con['credit'])) if con.get('credit') else None,
                                             'no endorsement implied' if con.get('no_endorsement') else None,
                                             ('people: ' + str(con['people'])) if con.get('people') else None) if x)
                who = ppl.get('status') or 'unreviewed'
                if ppl.get('clean_window'):
                    who += ', frames %s to %s' % tuple(ppl['clean_window'][:2])
                who += ''.join(', %s: %s' % (k, ppl[k]) for k in ('crop', 'permission') if ppl.get(k))
                if ppl.get('reviewed_by'):
                    who += ' (%s, %s)' % (ppl['reviewed_by'], ppl.get('date') or '?')
                out.append(row(r.get('path'), src.get('third_party') or 'not recorded', lic.get('name') or UNKNOWN, vet.get('shows'), vet.get('stands_for'),
                               vet.get('legible_text'), cond, who, ' '.join(x for x in (vet.get('checked_by'), vet.get('date')) if x)))
        if names:
            out += ['', '## Invented names', '', '| name | type | register checked | result | checked by | date |', '|---|---|---|---|---|---|']
            for r in names:
                c = r.get('check') or {}
                out.append(row(r.get('name'), r.get('type'), c.get('register'), c.get('result') or 'no check on file', c.get('checked_by'), c.get('date')))
        return out

    # ---- verification
    def check_path(self, rel):
        """('ok' | 'stale' | 'missing' | 'absent', record) for a project-relative path (absent = file not on disk)."""
        rec = self.current().get(rel)
        ap = os.path.join(self.project, rel)
        if not os.path.exists(ap):
            return 'absent', rec
        if not rec:
            return 'missing', None
        return ('ok' if self.describe(rel, rec.get('kind'))[0] == rec.get('sha256') else 'stale'), rec


# ----------------------------------------------------------------------------------------------- CLI
def find_project(start=None):
    """Nearest directory holding film.json: upwards from `start` when it is given (v5.3: a --project that is not a folder
    is refused by the command line), else upwards from cwd and from this file; falls back to cwd."""
    for base in ((start,) if start else (os.getcwd(), os.path.dirname(os.path.abspath(__file__)))):
        d = os.path.abspath(base or os.getcwd())
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return os.path.abspath(start or os.getcwd())


def ledger_for(project, path=None):
    """The ledger film.json names ("ledger": "media.jsonl"), or the default beside film.json."""
    if path is None:
        try:
            path = json.load(open(os.path.join(project, 'film.json'), encoding='utf-8')).get('ledger')
        except (OSError, ValueError):
            path = None
    return Ledger(project, path)


def _yesno(v):
    return None if v is None else str(v).lower() in ('1', 'yes', 'y', 'true')


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', help='film project dir (default: nearest film.json)')
    ap.add_argument('--ledger', help='ledger path relative to the project (default: film.json "ledger" or media.jsonl)')
    ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    a = sub.add_parser('adopt'); a.add_argument('--by', default='adopt'); a.add_argument('--json', action='store_true')
    a.add_argument('--recording', action='append', default=[], help='a further product recording (repeatable); recording.mp4 needs no flag')
    b = sub.add_parser('add'); b.add_argument('path'); b.add_argument('--kind', choices=KINDS); b.add_argument('--licence')
    b.add_argument('--licence-url', default=''); b.add_argument('--attribution', default=''); b.add_argument('--commercial-ok')
    b.add_argument('--source', default=None); b.add_argument('--url'); b.add_argument('--description'); b.add_argument('--by')
    b.add_argument('--used-in', action='append')
    c = sub.add_parser('list'); c.add_argument('--kind'); c.add_argument('--unknown', action='store_true'); c.add_argument('--json', action='store_true')
    sub.add_parser('index')
    u = sub.add_parser('used'); u.add_argument('path'); u.add_argument('film')
    sub.add_parser('check')
    v = sub.add_parser('voice', help='record that a person read the speech service\'s terms')
    v.add_argument('--confirmed-by', required=True); v.add_argument('--terms-url', required=True)
    v.add_argument('--audiences', default=','.join(AUDIENCES), help='comma-separated, among ' + ', '.join(AUDIENCES))
    v.add_argument('--provider'); v.add_argument('--voice')
    f = sub.add_parser('footage', help='record the source, licence, vetting and conditions of third-party footage')
    f.add_argument('path'); f.add_argument('--third-party', choices=THIRD_PARTY_KINDS)
    f.add_argument('--licence'); f.add_argument('--licence-url'); f.add_argument('--attribution'); f.add_argument('--commercial-ok')
    f.add_argument('--url'); f.add_argument('--shows'); f.add_argument('--stands-for'); f.add_argument('--legible-text')
    f.add_argument('--checked-by'); f.add_argument('--date'); f.add_argument('--credit'); f.add_argument('--no-credit', action='store_true')
    f.add_argument('--no-endorsement'); f.add_argument('--people-condition'); f.add_argument('--by')
    p = sub.add_parser('people', help='record a person\'s review of who is in a clip')
    p.add_argument('path'); p.add_argument('--status', required=True, choices=PEOPLE_STATUS); p.add_argument('--by')
    p.add_argument('--clean-window', help='first-last frame of the clip the film may use, e.g. 61-174')
    p.add_argument('--crop'); p.add_argument('--permission'); p.add_argument('--note')
    n = sub.add_parser('name', help='record an invented name and its register check')
    n.add_argument('name'); n.add_argument('--type'); n.add_argument('--register'); n.add_argument('--result', choices=NAME_RESULTS)
    n.add_argument('--checked-by'); n.add_argument('--date'); n.add_argument('--note'); n.add_argument('--retire', action='store_true'); n.add_argument('--by')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if not ns.cmd:
        ap.print_help(); return 2
    if ns.project and not os.path.isdir(ns.project):            # a mistyped path is never looked up in the folders above it: that would be another film
        print('ledger.py %s: %s is not a folder (--project DIR)' % (ns.cmd, ns.project), file=sys.stderr); return 2
    L = ledger_for(find_project(ns.project), ns.ledger)
    if ns.cmd in ('voice', 'footage', 'people', 'name'):
        try:
            return _release_cmd(L, ns)
        except (ValueError, KeyError, FileNotFoundError) as e:
            print('ledger.py %s: %s' % (ns.cmd, e), file=sys.stderr); return 2
    if ns.cmd == 'adopt':
        new = L.adopt(by=ns.by, verbose=not ns.json, recordings=ns.recording)
        if ns.json:
            print(json.dumps({'ledger': posix_rel(L.project, L.path), 'added': new, 'unknown': [r['path'] for r in L.unknown()],
                              'unvetted': [r['path'] for r in L.current().values() if is_third_party(r) and vetting_missing(r)]}, indent=1))
        else:
            print('%d record%s added -> %s ; %d licence %s' % (len(new), '' if len(new) == 1 else 's', posix_rel(L.project, L.path),
                                                                len(L.unknown()) + len(L.unlicensed_footage()), UNKNOWN))
            tp = [r for r in L.current().values() if is_third_party(r) and vetting_missing(r)]
            if tp:
                print('%d third-party clip%s still to record (source, licence, what it shows): %s' % (len(tp), '' if len(tp) == 1 else 's', ', '.join(r['path'] for r in tp[:6])))
        return 0
    if ns.cmd == 'add':
        lic = None
        if ns.licence is not None:
            lic = {'name': ns.licence, 'url': ns.licence_url, 'attribution': ns.attribution,
                   'commercial_ok': _yesno(ns.commercial_ok) if ns.commercial_ok is not None else True}
        src = {}
        if ns.source: src['kind'] = ns.source
        if ns.url: src['url'] = ns.url
        rec = L.add(ns.path, kind=ns.kind, licence=lic, source=src or None, description=ns.description, added_by=ns.by,
                    used_in=ns.used_in, force=bool(lic or ns.description or ns.used_in))
        print(json.dumps(rec, ensure_ascii=False, indent=1)); return 0
    if ns.cmd == 'list':
        if ns.kind == NAME_KIND:                                # invented names have no file and no licence
            rows = [r for r in L.names() if not ns.unknown or not name_check_ok(r)]
            if ns.json:
                print(json.dumps(rows, ensure_ascii=False, indent=1))
            else:
                for r in rows:
                    c = r.get('check') or {}
                    print('%-14s %-11s %-44s %s' % (r['id'], r.get('type') or '', r.get('name'), ('%s, %s (%s, %s)' % (c.get('result'), c.get('register'), c.get('checked_by'), c.get('date')))
                                                    if name_check_ok(r) else 'no register check on file'))
                print('%d name%s' % (len(rows), '' if len(rows) == 1 else 's'))
            return 0
        rows = [r for r in L.current().values() if (not ns.kind or r['kind'] == ns.kind) and (not ns.unknown or not licence_ok(r))]
        if ns.json:
            print(json.dumps(rows, ensure_ascii=False, indent=1))
        else:
            for r in rows:
                flag = '' if licence_ok(r) or r['kind'] not in LICENSABLE else '  <- needs a licence'
                if is_third_party(r) and vetting_missing(r):
                    flag = '  <- third-party: still to record ' + ', '.join(vetting_missing(r))
                print('%-14s %-11s %-44s %s%s' % (r['id'], r['kind'], r['path'], (r.get('licence') or {}).get('name') or UNKNOWN, flag))
            print('%d record%s' % (len(rows), '' if len(rows) == 1 else 's'))
        return 0
    if ns.cmd == 'index':
        print('wrote ' + L.write_index()); return 0
    if ns.cmd == 'used':
        print(json.dumps(L.mark_used(ns.path.replace('\\', '/'), ns.film), indent=1)); return 0
    if ns.cmd == 'check':
        bad = []
        for rel, r in L.current().items():
            st = L.check_path(rel)[0]
            if st in ('stale', 'absent'):
                bad.append('%s %s' % (st, rel))
            if r['kind'] in LICENSABLE and not licence_ok(r):
                bad.append('licence %s %s' % (UNKNOWN, rel))
            if is_third_party(r) and st != 'absent' and vetting_missing(r):
                bad.append('third-party footage %s: still to record %s' % (rel, ', '.join(vetting_missing(r))))
        if any(scrub_record(r)[1] for r in L.records()):
            bad.append('a voice record holds provider configuration: run `ledger.py adopt` to remove it')
        bad += ['no register check on file for the invented name "%s"' % r.get('name') for r in L.names() if not name_check_ok(r)]
        print('\n'.join(bad) if bad else 'ledger clean: %d assets, licences present, sha256 current' % len(L.current()))
        return 1 if bad else 0
    return 2


def _release_cmd(L, ns):
    """The four v5.3 commands a person runs to put what they found on record."""
    if ns.cmd == 'voice':
        auds = [x.strip() for x in ns.audiences.split(',') if x.strip()]
        out = L.confirm_voice(ns.confirmed_by, ns.terms_url, auds, ns.provider, ns.voice)
        if not out:
            print('no voice record matches%s: run `ledger.py adopt` first, or check --provider / --voice' % (' provider %s' % ns.provider if ns.provider else ''))
            return 1
        print('%d voice record%s cleared for %s (confirmed by %s, terms %s)' % (len(out), '' if len(out) == 1 else 's', ', '.join(auds), ns.confirmed_by, ns.terms_url))
        return 0
    if ns.cmd == 'footage':
        lic = None
        if ns.licence is not None or ns.licence_url or ns.attribution or ns.commercial_ok is not None:
            lic = {k: x for k, x in (('name', ns.licence), ('url', ns.licence_url), ('attribution', ns.attribution)) if x is not None}
            if ns.commercial_ok is not None:
                lic['commercial_ok'] = _yesno(ns.commercial_ok)
            elif ns.licence is not None:
                lic['commercial_ok'] = True
        vet = {'shows': ns.shows, 'stands_for': ns.stands_for, 'legible_text': ns.legible_text, 'checked_by': ns.checked_by, 'date': ns.date}
        cond = {}
        if ns.credit is not None or ns.no_credit:
            cond['credit'] = False if ns.no_credit else ns.credit
        if ns.no_endorsement is not None:
            cond['no_endorsement'] = _yesno(ns.no_endorsement)
        if ns.people_condition is not None:
            cond['people'] = ns.people_condition
        rec = L.record_footage(ns.path, ns.third_party, lic, ns.url, vet, cond, ns.by)
        miss = vetting_missing(rec)
        print('%s recorded as third-party footage%s' % (rec['path'], ('; still to record: ' + ', '.join(miss)) if miss else ': licence and vetting complete'))
        return 0
    if ns.cmd == 'people':
        win = None
        if ns.clean_window:
            m = re.match(r'^\s*(\d+)\s*[-:,]\s*(\d+)\s*$', ns.clean_window)
            if not m or int(m.group(1)) > int(m.group(2)):
                raise ValueError('--clean-window is first-last, e.g. 61-174')
            win = [int(m.group(1)), int(m.group(2))]
        rec = L.record_people(ns.path, ns.status, ns.by, win, ns.crop, ns.permission, ns.note)
        st, ok, note = people_state(rec)
        print('%s: people %s%s%s' % (rec['path'], st, (' (%s)' % note) if note else '', '' if ok else ' — a public film cannot use this clip as it is'))
        return 0
    rec = L.record_name(ns.name, ns.type, ns.register, ns.result, ns.checked_by, ns.date, ns.note, ns.retire, ns.by)
    c = rec.get('check') or {}
    print('%s "%s": %s' % (rec['id'], rec['name'], 'retired' if rec.get('retired') else
                           ('%s in %s (%s, %s)' % (c['result'], c['register'], c['checked_by'], c['date'])) if name_check_ok(rec) else 'no register check on file yet'))
    return 0


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """Synthetic project in a temp dir: adopt, idempotence, UNKNOWN flagging, add licence, stale detection, lock, index."""
    import tempfile, wave, struct
    with tempfile.TemporaryDirectory() as td:
        os.makedirs(os.path.join(td, 'music')); os.makedirs(os.path.join(td, 'vo')); os.makedirs(os.path.join(td, 'broll', 'nb'))
        json.dump({'name': 'film', 'bed': 'music/bed.wav'}, open(os.path.join(td, 'film.json'), 'w'))
        json.dump([{'name': 'nb', 'kind': 'page', 'layers': [{'win': [0.1, 3.9], 'n': 5, 'off': 0}]}], open(os.path.join(td, 'clips.json'), 'w'))
        with wave.open(os.path.join(td, 'music', 'bed.wav'), 'wb') as w:                         # 1.0 s of silence
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(struct.pack('<%dh' % 96000, *([0] * 96000)))
        with wave.open(os.path.join(td, 'vo', 'film_hook.wav'), 'wb') as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b'\0' * 48000)
        open(os.path.join(td, 'music', 'empty.mp3'), 'wb').close()                             # 0-byte → skipped loudly
        from PIL import Image
        Image.new('RGB', (64, 32), '#fff').save(os.path.join(td, 'broll', 'nb', 'page.jpg'))
        json.dump({'kind': 'page', 'frames': 1, 'w': 64, 'h': 32}, open(os.path.join(td, 'broll', 'nb', 'meta.json'), 'w'))
        L = Ledger(td)
        new = L.adopt(by='selftest')
        assert {r['path'] for r in new} == {'music/bed.wav', 'vo/film_hook.wav', 'broll/nb/'}, [r['path'] for r in new]
        assert L.get('music/bed.wav')['probe']['duration'] == 1.0 and L.get('music/bed.wav')['probe']['sample_rate'] == 48000
        assert L.get('vo/film_hook.wav')['kind'] == 'voice' and licence_ok(L.get('vo/film_hook.wav'))
        assert L.get('broll/nb/')['source']['window'] == 'layers 0.10-3.90 s' and L.get('broll/nb/')['probe']['files'] == 2
        assert [r['path'] for r in L.unknown()] == ['music/bed.wav'], 'bed must start UNKNOWN'
        assert L.adopt(verbose=False) == [], 'adopt must be idempotent'
        rec = L.add('music/bed.wav', licence={'name': 'Acme Library Licence', 'url': 'https://example.com/licence', 'commercial_ok': True},
                    source={'kind': 'licensed', 'url': 'https://example.com/bed'})
        assert rec['id'] == 'music_001' and L.unknown() == [] and len(L.records()) == 4, 'same id, appended not rewritten'
        with open(os.path.join(td, 'music', 'bed.wav'), 'ab') as f: f.write(b'\0' * 4)
        assert L.check_path('music/bed.wav')[0] == 'stale'
        assert L.check_path('broll/nb/')[0] == 'ok' and L.check_path('nope.mp3')[0] == 'absent'
        with open(L.path, 'a', encoding='utf-8') as f: f.write('{not json\n')
        assert len(L.records()) == 4, 'malformed line skipped'
        L.mark_used('music/bed.wav', 'out/Acme.mp4'); assert L.get('music/bed.wav')['used_in'] == ['out/Acme.mp4']
        idx = open(L.index_path, encoding='utf-8').read()
        assert '# media ledger · 3 assets · 0 licence UNKNOWN' in idx and '| music_001 | music | 1.0 s |' in idx, idx[:200]
        # lock: a fresh lock file blocks; a stale one (mtime 16 s ago) is stolen
        lock = L.path + '.lock'; open(lock, 'w').close(); os.utime(lock, (time.time() - 16, time.time() - 16))
        L.append({'kind': 'sfx', 'path': 'sfx/click.wav', 'sha256': '0' * 64, 'bytes': 1, 'probe': {}, 'source': {}, 'licence': default_licence('sfx')})
        assert not os.path.exists(lock) and L.next_id('sfx') == 'sfx_002'
        assert infer_kind('out/seg_film.mp4') is None and infer_kind('broll/clips.js') is None and infer_kind('fonts/Inter.woff2') == 'font'
        assert infer_kind('vo_film.mp3') == 'voice' and infer_kind('assets/logo.png') == 'image' and infer_kind('sfx/key.wav') == 'sfx'
        # 5.2.6 behaviour kept: a project with none of the 5.3 records has no 5.3 table in its index and no name records
        assert '## Third-party footage' not in idx and '## Invented names' not in idx and L.names() == []
    done = _selftest_release()
    print('ledger selftest OK: adopt / idempotent / UNKNOWN flag / add keeps id / stale sha / malformed skip / used_in / index / lock steal / kinds')
    print('ledger selftest OK (v5.3 release fields), %d checks:' % len(done))
    for d in done:
        print('  - ' + d)
    return 0


def _selftest_release():
    """v5.3 fixtures: what must be recorded as it is, what must be flagged, and what must NOT be flagged. Returns what was proven."""
    import contextlib, io, tempfile
    from PIL import Image
    done = []

    def touch(root, rel, data):
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(data)

    def frame(root, rel, colour='#345566'):
        p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
        Image.new('RGB', (64, 36), colour).save(p)

    def refused(fn, *a, **kw):
        try:
            fn(*a, **kw)
        except ValueError:
            return True
        return False

    script = ('VOICES = {\n'
              '    "narrator": ("en-US-AcmeNeural", "+3%"),\n'
              '    "guide": {"provider": "oci_speech", "voice": "AcmeGuide", "model": "ACME_TTS_1", "tempo": 1.0,\n'
              '              "profile": "PRIVATEPROFILE", "config_file": "C:/Users/someone/.acme/config", "region": "acme-region-1"},\n'
              '}\n'
              'SCENES = {"film": {"gap": 0.4, "phases": [\n'
              '    {"name": "hook", "voice": "narrator", "text": "Acme is fictional, and so is its data."},\n'
              '    {"name": "nb", "voice": "guide", "text": "The notebook loads the orders."},\n'
              ']}}\n'
              'PLACED = {}\n')
    own = dict(DEFAULT_LICENCE['footage'])

    # ---- A. a new project: one product recording, a second take, a stock clip run through clips.json, loose third-party media
    with tempfile.TemporaryDirectory() as td:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(script)
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}, {'name': 'open', 'kind': 'still', 'file': 'takes/open.mp4', 't': 3.0},
                   {'name': 'city', 'kind': 'seq', 'file': './assets/stock_city.mp4', 't0': 2.0, 't1': 8.0}], open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('recording.mp4', b'rec'), ('takes/open.mp4', b'take'), ('assets/stock_city.mp4', b'stock'), ('assets/overlay.mp4', b'overlay'),
                          ('vo/film_hook.mp3', b'hook take 1'), ('vo/film_nb.mp3', b'nb take 1'), ('vo_film.mp3', b'track 1'), ('vo/.cache/0a1b.mp3', b'cached take')):
            touch(td, rel, data)
        for rel in ('broll/q/f_001.jpg', 'broll/open/f_001.jpg', 'broll/city/f_001.jpg', 'broll/city/f_002.jpg', 'broll/loose/f_001.jpg'):
            frame(td, rel)
        L = Ledger(td)
        L.adopt(by='selftest', verbose=False)
        cur = L.current()
        kind = lambda p: (L.get(p).get('source') or {}).get('kind')
        assert kind('recording.mp4') == 'recording' and kind('takes/open.mp4') == 'recording' and L.get('recording.mp4')['licence'] == own
        assert kind('broll/q/') == 'extracted' and kind('broll/open/') == 'extracted' and L.get('broll/open/')['source']['recording'] == 'takes/open.mp4'
        assert not any(is_third_party(cur[p]) or 'people' in cur[p] for p in ('recording.mp4', 'takes/open.mp4', 'broll/q/', 'broll/open/')), 'the product recording is never third-party'
        for p in ('assets/stock_city.mp4', 'assets/overlay.mp4', 'broll/city/', 'broll/loose/'):
            assert is_third_party(cur[p]) and not licence_ok(cur[p]) and people_state(cur[p])[:2] == ('unreviewed', False), p
        assert cur['broll/city/']['source']['recording'] == 'assets/stock_city.mp4' and 'vo/.cache/0a1b.mp3' not in cur
        assert [r['path'] for r in L.unlicensed_footage()] and L.unknown() == [], 'the licences row stays about music / sfx / font / image'
        done.append('a video that is not the product recording starts third-party, licence UNKNOWN, people unreviewed (a second take and its stills do not)')

        h, nb, tr = cur['vo/film_hook.mp3'], cur['vo/film_nb.mp3'], cur['vo_film.mp3']
        assert (h['source']['provider'], h['source']['voice'], h['source']['model']) == ('edge', 'en-US-AcmeNeural', None), h['source']
        assert (nb['source']['provider'], nb['source']['voice'], nb['source']['model']) == ('oci_speech', 'AcmeGuide', 'ACME_TTS_1'), nb['source']
        assert tr['source']['provider'] == 'mixed' and len(tr['source']['voices']) == 2 and voice_label(tr) == 'edge en-US-AcmeNeural + oci_speech AcmeGuide'
        text = open(L.path, encoding='utf-8').read() + open(L.index_path, encoding='utf-8').read()
        assert not any(x in text for x in ('PRIVATEPROFILE', '.acme/config', 'acme-region-1', 'tempo', 'edge-tts')), 'no provider configuration, no guessed provider'
        assert all(voice_audiences(r) == ['internal', 'customer'] and r['licence']['confirmed_by'] is None for r in (h, nb, tr))
        forged = dict(nb, licence=dict(nb['licence'], audiences=['internal', 'customer', 'public']))
        assert voice_audiences(forged) == ['internal', 'customer'], 'public counts only beside who confirmed it and the terms they read'
        assert L.adopt(verbose=False) == [], 'adopt stays idempotent'
        done.append('voice records hold provider, voice id and model from the normalised entry and nothing else; no voice starts cleared for public')

        L.confirm_voice('A. Author', 'https://speech.example.com/terms', provider='edge')
        assert 'public' in voice_audiences(L.get('vo/film_hook.mp3')) and 'public' not in voice_audiences(L.get('vo/film_nb.mp3'))
        assert 'public' not in voice_audiences(L.get('vo_film.mp3')), 'a track is cleared for what ALL of its voices are cleared for'
        L.confirm_voice('A. Author', 'https://cloud.example.com/speech-terms', provider='oci_speech')
        assert all('public' in voice_audiences(r) for r in L.voices()) and L.get('vo/film_nb.mp3')['licence']['terms_url'].endswith('speech-terms')
        assert refused(L.confirm_voice, '', 'https://speech.example.com/terms') and refused(L.confirm_voice, 'A. Author', '') \
            and refused(L.confirm_voice, 'A. Author', 'https://speech.example.com/terms', ['everyone'])
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(
            script.replace(']}}', '    {"name": "close", "voice": "narrator", "text": "Three regions are over target."},\n]}}'))
        touch(td, 'vo/film_close.mp3', b'close take 1')
        L.adopt(verbose=False)
        c = L.get('vo/film_close.mp3')
        assert 'public' in voice_audiences(c) and c['licence']['confirmed_by'] == 'A. Author', 'a new take of a confirmed voice keeps the confirmation'
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(
            script.replace('("en-US-AcmeNeural", "+3%")', '{"provider": "oci_speech", "voice": "AcmeNarrator", "model": "ACME_TTS_1"}'))
        touch(td, 'vo/film_hook.mp3', b'hook take 2')
        L.adopt(verbose=False)
        h = L.get('vo/film_hook.mp3')
        assert h['source']['voice'] == 'AcmeNarrator' and voice_audiences(h) == ['internal', 'customer'] and h['licence']['confirmed_by'] is None, \
            'a line voiced again with another voice is not covered by the old confirmation'
        done.append('public is added only by a recorded confirmation; it follows new takes of the same voice and not a re-voice with another')

        assert vetting_missing(L.get('assets/stock_city.mp4')) == ['kind', 'licence'] + list(VETTING_KEYS)
        assert refused(L.record_footage, 'assets/stock_city.mp4', 'archive')
        L.record_footage('assets/stock_city.mp4', 'stock', {'name': 'Acme Stock Standard Licence', 'url': 'https://stock.example.com/licence', 'commercial_ok': True},
                         'https://stock.example.com/clip/4417',
                         {'shows': 'a harbour control room at night, a wall of quay cameras', 'stands_for': 'the operations room of the Acme Freight harbour',
                          'legible_text': 'none readable', 'checked_by': 'A. Reviewer'},
                         {'credit': 'Footage: Acme Stock', 'no_endorsement': True, 'people': 'recognisable people need their permission'})
        for p in ('assets/stock_city.mp4', 'broll/city/'):
            r = L.get(p)
            assert vetting_missing(r) == [] and r['source']['third_party'] == 'stock' and r['conditions']['credit'] == 'Footage: Acme Stock' and r['vetting']['date'] == today(), (p, r)
        assert vetting_missing(L.get('broll/loose/')) and people_state(L.get('broll/city/'))[0] == 'unreviewed', 'a licence never clears the people in a clip'
        done.append('licence, vetting and conditions are recorded once on the source file and reach the frames extracted from it')

        assert refused(L.record_people, 'broll/city/', 'behind') and refused(L.record_people, 'broll/city/', 'cleared', 'A. Reviewer')
        L.record_people('broll/city/', 'behind', 'A. Reviewer', [61, 174], 'enlarged 8 % from the right edge')
        r = L.get('broll/city/')
        assert people_state(r) == ('behind', True, '') and r['people']['clean_window'] == [61, 174] and r['people']['reviewed_by'] == 'A. Reviewer'
        frame(td, 'broll/city/f_002.jpg', '#665544')                    # the clip is extracted again: the review does not cover the new frames
        L.adopt(verbose=False)
        r = L.get('broll/city/'); st = people_state(r)
        assert st[0] == 'unreviewed' and not st[1] and 'changed' in st[2] and vetting_missing(r) == [], r
        L.record_people('broll/city/', 'identifiable', 'A. Reviewer')
        assert people_state(L.get('broll/city/'))[1] is False
        L.record_people('broll/city/', 'identifiable', 'A. Reviewer', permission='release form of 2026-11-30, filed with the project')
        assert people_state(L.get('broll/city/'))[1] is True and people_state(L.get('recording.mp4')) == (None, True, '')
        done.append('a people review needs a named person, is lost when the clip changes, and identifiable people need a recorded permission')

        touch(td, 'assets/take2.mp4', b'second take kept in assets'); frame(td, 'broll/two/f_001.jpg')
        clips = json.load(open(os.path.join(td, 'clips.json')))
        json.dump(clips + [{'name': 'two', 'kind': 'still', 'file': 'assets\\take2.mp4', 't': 1.0}], open(os.path.join(td, 'clips.json'), 'w'))
        L.adopt(verbose=False)
        assert is_third_party(L.get('assets/take2.mp4')) and is_third_party(L.get('broll/two/')), 'a video in a media folder is media until somebody says what it is'
        L.adopt(verbose=False, recordings=['assets/take2.mp4'])                               # the person says: this one is my own take
        assert kind('assets/take2.mp4') == 'recording' and L.get('assets/take2.mp4')['licence'] == own and 'people' not in L.get('assets/take2.mp4')
        assert kind('broll/two/') == 'extracted' and L.get('broll/two/')['licence'] == own and 'vetting' not in L.get('broll/two/'), 'its extracted frames follow'
        touch(td, 'assets/take2.mp4', b'second take, trimmed'); L.adopt(verbose=False)       # a later adopt without the flag
        assert kind('assets/take2.mp4') == 'recording' and kind('broll/two/') == 'extracted', 'a class a person recorded is kept'
        assert L.adopt(verbose=False, recordings=['assets/take2.mp4']) == [], 'saying it twice changes nothing'
        L.add('assets/overlay.mp4', kind='footage', source={'kind': 'recording'})             # the same statement through `add --source recording`
        assert kind('assets/overlay.mp4') == 'recording' and people_state(L.get('assets/overlay.mp4')) == (None, True, '') and L.get('assets/overlay.mp4')['licence'] == own
        done.append('a take kept in a media folder is the product recording once a person says so, and stays so')

        n1 = L.record_name('Acme Air')
        assert n1['id'] == 'name_001' and not name_check_ok(n1) and 'path' not in n1 and [r['name'] for r in L.names()] == ['Acme Air']
        assert all(r.get('kind') != NAME_KIND for r in L.records()) and '"kind": "name"' in open(L.path, encoding='utf-8').read(), \
            'a name is on file and is not media: a reader that keys on path does not see it'
        n2 = L.record_name('Acme Air', register='national company register and a web search', result='clear', checked_by='A. Author', date='2026-12-01')
        assert n2['id'] == 'name_001' and name_check_ok(n2) and len(L.names()) == 1 and refused(L.record_name, 'Acme Rail', register='a web search')
        L.record_name('Acme Rail'); L.record_name('Acme Rail', retire=True)
        assert [r['name'] for r in L.names()] == ['Acme Air'] and len(L.names(retired=True)) == 2
        idx = open(L.index_path, encoding='utf-8').read()
        assert all(x in idx for x in ('## Voices', '## Third-party footage', '## Invented names', '| Acme Air | organisation |', '· %d assets ·' % len(L.current()))), idx[:300]
        assert '| voice | files | may be shown to | confirmed by | terms |' in idx and '| cleared for |' not in idx, \
            'the Voices table lists audiences under "may be shown to": the column holds voices nobody has confirmed'
        done.append('an invented name is on file with or without its register check, and is not counted as media')

        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            assert main(['--project', td, 'check']) == 1, 'broll/loose/ is still unrecorded'
            assert main(['--project', td, 'people', 'broll/loose', '--status', 'none']) == 2, 'no --by'
            assert main(['--project', td, 'footage', 'broll/loose', '--third-party', 'press', '--licence', 'Acme Press Office terms', '--shows', 'a quay at dawn',
                         '--stands-for', 'the Acme Freight harbour', '--legible-text', 'none readable', '--checked-by', 'A. Reviewer', '--no-credit']) == 0
            assert main(['--project', td, 'people', 'broll/loose', '--status', 'none', '--by', 'A. Reviewer']) == 0
            assert main(['--project', td, 'voice', '--confirmed-by', 'A. Author', '--terms-url', 'https://cloud.example.com/speech-terms', '--provider', 'oci_speech']) == 0
            assert main(['--project', td, 'name', 'Acme Freight', '--register', 'national company register', '--result', 'clear', '--checked-by', 'A. Author']) == 0
            assert main(['--project', td, 'check']) == 0, quiet.getvalue()[-400:]
        r = L.get('broll/loose/')
        assert vetting_missing(r) == [] and r['conditions']['credit'] is False and people_state(r) == ('none', True, '')
        done.append('the four commands record what a person found, and `check` is clean afterwards')

    # ---- B. a ledger written by 5.2.6: read as it is until the next adopt, then put right
    with tempfile.TemporaryDirectory() as td:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(script)
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}], open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('recording.mp4', b'rec'), ('assets/stock_city.mp4', b'stock'), ('vo/film_nb.mp3', b'nb take 1')):
            touch(td, rel, data)
        for rel in ('broll/q/f_001.jpg', 'broll/old/f_001.jpg', 'broll/loose/f_001.jpg'):
            frame(td, rel)
        L = Ledger(td)
        raw = "{'provider': 'oci_speech', 'voice': 'AcmeGuide', 'profile': 'PRIVATEPROFILE', 'config_file': 'C:/Users/someone/.acme/config'}"

        def legacy(path, k, source, licence):
            sha, nbytes, probe, _ = L.describe(path, k)
            src = {'kind': 'existing', 'url': None, 'recording': None, 'window': None, 'provider': None}; src.update(source)
            return L.append({'kind': k, 'path': path, 'sha256': sha, 'bytes': nbytes, 'probe': probe, 'source': src, 'licence': dict(licence),
                             'description': path, 'added_by': 'adopt'})
        ex = {'kind': 'extracted', 'recording': 'recording.mp4', 'provider': 'extract_clips.py'}
        legacy('recording.mp4', 'footage', {'kind': 'recording'}, own)
        legacy('broll/q/', 'footage', dict(ex, window='1.00 s'), own)
        legacy('broll/old/', 'footage', dict(ex, window='4.00 s'), own)             # traced by 5.2.6; its clip has since left clips.json
        legacy('broll/loose/', 'footage', dict(ex, window=None), own)               # never traced: 5.2.6 assumed the recording
        legacy('assets/stock_city.mp4', 'footage', {'kind': 'existing'}, own)
        vid = legacy('vo/film_nb.mp3', 'voice', {'kind': 'generated', 'provider': 'edge-tts', 'voice': raw},
                     {'name': 'Generated speech (edge-tts)', 'url': '', 'attribution': '', 'commercial_ok': True})['id']
        assert voice_audiences(L.get('vo/film_nb.mp3')) == ['internal', 'customer'], 'a 5.2.6 voice record never reads as cleared for public'
        assert is_unclassified(L.get('assets/stock_city.mp4')) and not is_third_party(L.get('assets/stock_city.mp4')) and not is_unclassified(L.get('broll/q/'))
        assert scrub_record(L.get('vo/film_nb.mp3'))[1] and not scrub_record(L.get('recording.mp4'))[1]
        assert voice_label(L.get('vo/film_nb.mp3')) == 'edge-tts AcmeGuide', 'a message about the old record names the voice id, never the profile or the config path'
        kept = 'not json {profile: PRIVATE}\n'
        assert scrub_text(kept + json.dumps({'kind': 'music', 'path': 'm.mp3', 'source': {'profile': 'x'}}) + '\n')[1] == 0, 'only voice records are touched'
        new = L.adopt(verbose=False)
        text = open(L.path, encoding='utf-8').read()
        assert 'PRIVATEPROFILE' not in text and '.acme/config' not in text, 'the provider configuration is gone from the whole file, history included'
        assert sorted(r['path'] for r in new) == ['assets/stock_city.mp4', 'broll/loose/', 'vo/film_nb.mp3'], sorted(r['path'] for r in new)
        assert is_third_party(L.get('assets/stock_city.mp4')) and not licence_ok(L.get('assets/stock_city.mp4')) and is_third_party(L.get('broll/loose/'))
        v = L.get('vo/film_nb.mp3')
        assert v['id'] == vid and (v['source']['provider'], v['source']['voice']) == ('oci_speech', 'AcmeGuide') and v['licence']['name'] == 'Generated speech (oci_speech)'
        assert all(L.get(p).get('format') is None for p in ('recording.mp4', 'broll/q/', 'broll/old/')), 'records the rules agree with are left as they are'
        assert L.adopt(verbose=False) == []
        done.append('a 5.2.6 ledger: the wrong provider, the provider configuration and the pre-cleared stock clip are put right by adopt; honest records are untouched')

    # ---- C. layouts and records that must not slip through: a footage/ folder, a status with no reviewer, a narrator the team
    #         recorded, the track the build registers, a plate the film rendered, odd clips.json entries, a path with a space
    with tempfile.TemporaryDirectory(prefix='ledger selftest \u00e9 ') as td:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(script)
        json.dump([{'name': 'q', 'kind': 'still', 't': 1.0}, 'a note, not a clip', {'kind': 'still', 't': 2.0}, {'name': 'odd', 'kind': 'seq', 'win': 'soon'},
                   {'name': 'harbour', 'kind': 'seq', 'file': 'footage/raw/press_reel.mp4', 't0': 2.0, 't1': 9.0},
                   {'name': 'city', 'kind': 'seq', 'file': 'takes\\stock\\city.mp4', 't0': 0.0, 't1': 4.0},
                   {'name': 'open', 'kind': 'still', 'file': 'takes/open.mp4', 't': 3.0}], open(os.path.join(td, 'clips.json'), 'w'))
        for rel, data in (('recording.mp4', b'rec'), ('footage/raw/press_reel.mp4', b'reel'), ('takes/stock/city.mp4', b'city'), ('takes/open.mp4', b'take'),
                          ('vo_film.mp3', b'track 1')):
            touch(td, rel, data)
        for rel in ('broll/q/f_001.jpg', 'broll/odd/f_001.jpg', 'broll/harbour/f_001.jpg', 'broll/city/f_001.jpg', 'broll/open/f_001.jpg', 'broll/world/f_001.jpg'):
            frame(td, rel)
        L = Ledger(td)
        tr = L.add('vo_film.mp3')                                # what build_film.py does before anybody runs adopt
        assert tr['source']['kind'] == 'generated' and tr['source']['provider'] == 'mixed' and len(tr['source']['voices']) == 2, tr['source']
        L.adopt(by='selftest', verbose=False)
        kind = lambda p: (L.get(p).get('source') or {}).get('kind')
        assert media_folder('footage/raw/press_reel.mp4') == 'footage' and media_folder('takes/stock/city.mp4') == 'stock' and media_folder('takes/open.mp4') is None \
            and media_folder('C:/Users/someone/Downloads/clip.mp4') == 'downloads' and media_folder('footage.mp4') is None
        for p in ('footage/raw/press_reel.mp4', 'broll/harbour/', 'takes/stock/city.mp4', 'broll/city/', 'broll/world/'):
            assert is_third_party(L.get(p)) and not licence_ok(L.get(p)), 'a clip kept in footage/ or stock/ is never own footage by its place: ' + p
        assert kind('takes/open.mp4') == 'recording' and kind('broll/open/') == 'extracted' and kind('broll/q/') == 'extracted' and kind('broll/odd/') == 'extracted'
        assert L.adopt(verbose=False) == []
        done.append('a clips.json source under footage/, stock/ or downloads/ is third-party, a take under takes/ is not; entries that are not clips are passed over')

        L.record_footage('broll/harbour/', 'press', {'name': 'Acme Press Office media terms', 'commercial_ok': True}, None,
                         {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable',
                          'checked_by': 'A. Reviewer'})
        L.amend('broll/harbour/', people={'status': 'none', 'reviewed_by': None})          # a status nobody signed, as a hand edit or another tool would leave it
        st = people_state(L.get('broll/harbour/'))
        assert st[:2] == ('unreviewed', False) and 'no reviewer' in st[2], st
        L.record_people('broll/harbour/', 'none', 'A. Reviewer')
        assert people_state(L.get('broll/harbour/')) == ('none', True, '')
        frame(td, 'assets/crew_photo.jpg')
        L.record_people('assets/crew_photo.jpg', 'distant', 'A. Reviewer')                 # a still photo with no record yet
        assert L.get('assets/crew_photo.jpg')['kind'] == 'image' and people_state(L.get('assets/crew_photo.jpg'))[1] is True
        done.append('a people status with no reviewer named clears nothing; a still photo reviewed before adopt stays an image')

        L.add('broll/world', kind='footage', source={'kind': 'generated'}, licence={'name': 'Rendered for this film', 'commercial_ok': True})
        w = L.get('broll/world/')
        assert kind('broll/world/') == 'generated' and not is_third_party(w) and licence_ok(w) and not any(b in w for b in BLOCKS) and people_state(w) == (None, True, '')
        frame(td, 'broll/world/f_002.jpg'); L.adopt(verbose=False)
        assert kind('broll/world/') == 'generated' and licence_ok(L.get('broll/world/')), 'the statement survives a new render'
        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet):
            L.adopt(recordings=['nowhere.mp4', 'broll/world'])
        assert 'no such file' in quiet.getvalue() and 'not a recording' in quiet.getvalue() and kind('broll/world/') == 'generated', quiet.getvalue()
        done.append('a plate the film rendered is declared once (`add --source generated --licence ...`); `--recording` on a missing file or a folder says so')

        touch(td, 'vo/film_hook.mp3', b'read by a colleague')
        L.add('vo/film_hook.mp3', kind='voice', source={'kind': 'recording'})
        assert voice_label(L.get('vo/film_hook.mp3')) == 'own recording' and L.get('vo/film_hook.mp3')['licence']['name'] == 'Own recording'
        L.confirm_voice('A. Author', 'consent form filed with the project')
        L.add('vo/film_hook.mp3', description='read by a colleague', force=True)          # registered again with no source and no licence stated
        h = L.get('vo/film_hook.mp3')
        assert h['source']['kind'] == 'recording' and 'public' in voice_audiences(h) and h['licence']['confirmed_by'] == 'A. Author', h
        assert '| own recording |' in open(L.index_path, encoding='utf-8').read()
        done.append('a narrator the team recorded reads "own recording"; a confirmation on file survives a re-registration')

    with tempfile.TemporaryDirectory() as td:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        touch(td, 'vo_film.mp3', b'track 1')
        L = Ledger(td)
        t0 = L.add('vo_film.mp3')                                # no script to read yet: nothing is guessed
        assert t0['source']['kind'] == 'existing' and t0['source'].get('provider') is None and voice_audiences(t0) == ['internal', 'customer'], t0
        L.confirm_voice('A. Author', 'https://speech.example.com/terms')
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(script)
        new = L.adopt(verbose=False)
        t1 = L.get('vo_film.mp3')
        assert [r['path'] for r in new] == ['vo_film.mp3'] and t1['source']['provider'] == 'mixed' and t1['licence']['confirmed_by'] == 'A. Author' \
            and 'public' in voice_audiences(t1) and t1['licence']['name'] == 'Generated speech (mixed)', t1
        assert L.adopt(verbose=False) == []
        done.append('a track registered before the script could be read gets its provider on the next adopt and keeps a confirmation already given')

    # ---- a second language voiced from its own script file (film.json variants[].script), and a source two steps away from its frames
    with tempfile.TemporaryDirectory() as td:
        json.dump({'name': 'film', 'variants': [{'lang': 'ja', 'script': 'vo_script_ja.py', 'output': 'out/film_ja.mp4'}, {'lang': 'de', 'script': 'vo_script.py'}, 'a note',
                                                {'lang': 'fr', 'script': 'vo_script_fr.py'}]}, open(os.path.join(td, 'film.json'), 'w'))
        open(os.path.join(td, 'vo_script.py'), 'w', encoding='utf-8').write(script)
        open(os.path.join(td, 'vo_script_ja.py'), 'w', encoding='utf-8').write(
            'VOICES = {"narrator": ("ja-JP-AcmeNeural", "+0%")}\n'
            'SCENES = {"film_ja": {"phases": [{"name": "hook", "voice": "narrator", "text": "x"}]}, "film": {"phases": [{"name": "hook", "voice": "narrator", "text": "x"}]}}\nPLACED = {}\n')
        vm = voice_map(td)
        assert variant_scripts(td) == ['vo_script_ja.py', 'vo_script_fr.py'] and vm['files']['film_ja_hook'] == {'provider': 'edge', 'voice': 'ja-JP-AcmeNeural', 'model': None, 'phase': 'hook'} \
            and vm['files']['film_hook']['voice'] == 'en-US-AcmeNeural' and vm['files']['film_nb']['voice'] == 'AcmeGuide' and [v['voice'] for v in vm['tracks']['film_ja']] == ['ja-JP-AcmeNeural'], vm
        os.remove(os.path.join(td, 'film.json'))
        assert variant_scripts(td) == [] and 'film_ja_hook' not in voice_map(td)['files'] and not os.path.exists(os.path.join(td, '__pycache__'))
        done.append('the voices of a second-language cut are read from its own script file; a script that is missing is passed over, and vo_script.py keeps its own entries')
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        touch(td, 'footage/raw/quay.mov', b'the source'); touch(td, 'footage/work/quay.mp4', b'the working copy'); frame(td, 'broll/quay/f_001.jpg')
        L = Ledger(td)
        L.add('footage/raw/quay.mov', kind='footage', source={'kind': THIRD_PARTY}, force=True)
        L.add('footage/work/quay.mp4', kind='footage', source={'kind': THIRD_PARTY, 'recording': 'footage/raw/quay.mov'}, force=True)
        L.add('broll/quay/', kind='footage', source={'kind': THIRD_PARTY, 'recording': 'footage/work/quay.mp4'}, force=True)
        assert vetting_missing(L.get('broll/quay/')) and vetting_missing(L.get('footage/work/quay.mp4'))
        L.record_footage('footage/raw/quay.mov', 'press', {'name': 'Acme Press Office media terms', 'commercial_ok': True}, None,
                         {'shows': 'a quay at dawn', 'stands_for': 'the Acme Freight quay', 'legible_text': 'none readable', 'checked_by': 'A. Reviewer'})
        for p in ('footage/work/quay.mp4', 'broll/quay/'):
            r = L.get(p)
            assert vetting_missing(r) == [] and r['source']['third_party'] == 'press' and r['licence']['name'] == 'Acme Press Office media terms', (p, r)
        done.append('a source recorded after its working copy and its frames reaches both: the hand-down follows every step')

    # ---- --project: a path that is not a folder is refused, and the ledger of the film around it is never the one that is written
    with tempfile.TemporaryDirectory() as td:
        json.dump({'name': 'film'}, open(os.path.join(td, 'film.json'), 'w'))
        touch(td, 'recording.mp4', b'rec'); os.makedirs(os.path.join(td, 'out'))
        L = Ledger(td)
        L.adopt(by='selftest', verbose=False)
        held = lambda: (sorted(os.listdir(td)), os.listdir(os.path.join(td, 'out')), open(L.path, 'rb').read(), open(L.index_path, 'rb').read())
        was, missing, quiet = held(), os.path.join(td, 'copies', 'acme-generik'), io.StringIO()
        with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            codes = [main(['--project', missing, 'name', 'Acme Rail']), main(['--project', missing, 'adopt']), main(['--project', missing, 'check']),
                     main(['--project', os.path.join(td, 'out'), 'check'])]
        assert codes == [2, 2, 2, 0] and quiet.getvalue().count('is not a folder (--project DIR)') == 3 and held() == was, (codes, quiet.getvalue()[-400:])
        done.append('a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its out/ for example, stands for the film')

    assert default_licence('footage', {'kind': 'recording'}) == own and default_licence('footage')['name'] == UNKNOWN and default_licence('sfx')['name'] == UNKNOWN
    assert safe_voice({'provider': 'oci_speech', 'voice': 'AcmeGuide', 'profile': 'P', 'config_file': 'C:/x'}) == {'provider': 'oci_speech', 'voice': 'AcmeGuide', 'model': None}
    assert safe_voice(('en-US-AcmeNeural', '+3%')) == {'provider': 'edge', 'voice': 'en-US-AcmeNeural', 'model': None} and safe_voice(None)['provider'] is None
    return done


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
