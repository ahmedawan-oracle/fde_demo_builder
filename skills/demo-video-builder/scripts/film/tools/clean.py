# -*- coding: utf-8 -*-
"""clean.py - what a film project can give back to the disk, and what the next build needs from it (v5.3).

    python tools/clean.py [--project DIR] [--older-than 7d] [--keep GLOB ...] [--takes N] [--global] [--json]
                                    list what is safe to delete: path, size, age, why it is safe, how it comes back
    python tools/clean.py --delete [the same options] [--confirm-outside N] [--include drafts,takes]
                                    delete what the list shows and can be made again, and log it; what cannot be made
                                    again goes only when --include names its category
    python tools/clean.py --estimate [--project DIR] [--json]
                                    the bytes the next build writes, against the free space on its volumes
    python tools/clean.py --selftest
    exit 0 ok · 1 something could not be deleted, or the disk is too small for the build · 2 usage

A DRY RUN IS THE DEFAULT: nothing is deleted without --delete. The tool lists only what it knows by name:

  render leftovers   out/**/*.partN.mp4 and concat_parts.txt (a render that did not finish), out/precredit_*.mp4 (a build
                     that stopped before the credit), out/taps/tap_f*.mp4, out/shots_dump_*.js
  canary frames      out/canary/                 rendered again by the preflight of every build
  studio taps        out/taps/tap_f*.png, out/taps/_shim.html   (beat frames you put there, NN_*.jpg, are left alone)
  span clips         out/spans/                  review clips of a range (tools/span.py)
  QA scratch         out/qa/legible/, out/qa/spec/, out/qa/capbg/, out/qa/platebg/, out/qa/colour/, out/qa/blank/,
                     out/leak_frames/   a gate's or a tool's own frames and crops
  recognition caches a file or folder under out/ named cache, *_cache or *_cache.json, such as out/leak_ocr_cache.json:
                     a scan gives the same result without it; and out/qa/voice_heard.json, out/qa/voice_heard_track.json,
                     the transcripts of the spoken-word check: without them the next QA run transcribes once more
  unreferenced clips broll/<name>/ written by extract_clips.py (its meta.json says so) when no clip list in the project
                     names the clip, no scene, storyboard, cut list or broll/clips.js names it, and nobody has put a
                     kind, a licence or a review on record for it in the media ledger
  temp leftovers     (--global) in the system temp folder: the renderer's throwaway browser profiles and the work
                     folders of the export and speech tools, when no program is using them
 and, listed apart because THEY CANNOT BE MADE AGAIN:
  older takes        .history/takes/NNN/ beyond the newest --takes (default 1)
  older drafts       out/<Title>_DRAFT_vN.mp4 beyond the newest --takes: the film's, each language variant's, each
                     cut-down's
                     Both are listed only once STORYBOARD.md is signed off (the rule of tools/takes.py prune
                     --after-lock). --delete alone never removes them: `--include takes`, `--include drafts` or
                     `--include drafts,takes` names what goes. Everything else on the list comes back with a build, a
                     QA run or an extraction.

NEVER LISTED, whatever the options: the recording and any other source, vo/ and the narration track, the silent render
out/seg_<name>.mp4, the mastered sound and the stems, the current film, the current film of each language variant and
of each cut-down (film.json "output" and "variants"; out/cuts/<name>/cut.json "output") with their exports, captions
(.srt .vtt .ass), claims, the media ledger, licence files, golden/, out/review/, out/pairs/, out/qa/people/,
out/cuts/, the QA report, the take ledger, the delivery and release records, the reports of the name scrub and the
name scan (out/name_scrub.json, out/name_scrub_verify.json, out/qa/name_scan.json), anything in clean_keep.txt,
anything a --keep pattern matches. A link or a junction is never followed and never removed; a folder that holds
one is left alone. Outside Windows a browser keeps its lock entries in its profile as links, so a profile that
still has them is named in a note and left for a person to remove.

SAFETY RULES
  age        nothing written in the last ten minutes is listed (a build or a QA run may still be at work);
             --older-than 2h | 7d | 30m raises that floor
  at work    render leftovers are listed only when nothing under out/ has changed for ten minutes: until then a
             build may be running, and its credit pass reads out/precredit_*.mp4 for minutes
  in use     a file another program holds open is left alone (asked from the system on Windows; elsewhere the two
             rules above are the test)
  keep list  clean_keep.txt in the project (one path or pattern a line, # for a comment) and --keep PATTERN protect
             what a reviewer still wants: out/spans/intro*  .history/takes/003  (relative to the project; ./ in front,
             backslashes, capitals and a full path inside the project all work; "." keeps everything)
  outside    --global only lists. Deleting outside the project needs --confirm-outside N, where N is the number of
             outside items the list shows: ask the person first.
  the log    every deletion is appended to out/clean_log.jsonl, and a retained take that goes is marked "removed" in
             its own record of out/takes.jsonl

--estimate adds up what the next build writes (frames x bytes per frame measured on the last take, else 64 kB a
frame; the sound files; canary frames; exports; clips still to extract), takes off what it overwrites, and compares
the rest plus a margin (a fifth, at least 512 MB) with the free space. Too little: exit 1, with what clean.py can free
and what else makes room. estimate(project) returns the same as a dict, for tools/doctor.py and build_film.py.
Stdlib only; no network; no program is started.
"""
import argparse, datetime, fnmatch, json, os, re, shutil, stat, sys, tempfile, time

HERE = os.path.dirname(os.path.abspath(__file__))
FLOOR_S = 600.0                   # nothing younger than ten minutes is ever listed
KEEP_FILE, LOG = 'clean_keep.txt', 'out/clean_log.jsonl'
DRAFT_FILE_RE = re.compile(r'^(?P<stem>.+)_DRAFT_v(?P<n>\d+)\.mp4$', re.I)        # tools/deliver.py names a draft <Title>_DRAFT_v<N>
PART_RE = re.compile(r'\.part\d+\.mp4$', re.I)                                    # render_frames.js: one part per worker
CACHE_RE = re.compile(r'^(?:.+[_-])?cache(?:\.json)?$', re.I)                     # leak_ocr_cache.json, ocr_cache/, cache/
QA_SCRATCH = ('out/qa/legible', 'out/qa/spec', 'out/qa/capbg', 'out/qa/platebg', 'out/qa/colour', 'out/qa/blank', 'out/leak_frames')
HEARD = ('out/qa/voice_heard.json', 'out/qa/voice_heard_track.json')             # gates/voice_gate.py: the transcripts it reuses
EXPLICIT = ('takes', 'drafts')                                                    # what cannot be made again: deleted only when --include names it
TEMP_PREFIXES = (('puppeteer_dev_chrome_profile-', 'a throwaway browser profile that a render, or another program driving a browser the same way, made for one run and did not remove'),
                 ('fde_export_', 'a work folder of tools/export.py that an interrupted export left behind'),
                 ('fde-oci-speech-', 'a work folder of the speech client that an interrupted run left behind'))
CATEGORIES = (('render', 'render leftovers'), ('canary', 'canary frames'), ('taps', 'studio taps'), ('spans', 'span clips'), ('qa', 'QA scratch'),
              ('cache', 'recognition caches'), ('clips', 'unreferenced clips'), ('takes', 'older takes'), ('drafts', 'older drafts'),
              ('temp', 'temp leftovers'))
LABEL = dict(CATEGORIES)
WHY = {
    'render': ('left by a render or a build that did not finish; one that finishes removes it', 'the next build writes its own'),
    'canary': ('frames the determinism canary rendered to compare two runs; every build renders them again', 'python build_film.py, or python gates/canary.py'),
    'taps': ('stills the studio rendered on request', 'python tools/studio.py --tap <seconds>'),
    'spans': ('review clips of a range of the film; never shipped', 'python tools/span.py renders the range again'),
    'qa': ('frames and crops a QA gate wrote for its own reading; the gate writes them again at every run', 'python qa_film.py'),
    'cache': ('text-recognition results kept to save time; a scan gives the same result without them', 'the next scan reads the frames again, once'),
    'heard': ('the transcript the spoken-word check keeps of the film; the check gives the same result without it', 'the next QA run transcribes the film again, once'),
    'clips': ('frames of a clip that clips.json no longer lists and that no scene, storyboard or cut list names',
              'put the clip back into clips.json and run python extract_clips.py <name>'),
}
# What is never listed, as project-relative paths. A pattern that matches protects the path whatever else matched it.
PROTECTED = [re.compile(p, re.I) for p in (
    r'^recording\.[a-z0-9]+$',                                                       # the product recording
    r'^vo/', r'^vo_[^/]+\.mp3$',                                                     # narration takes, word times, approvals, the track
    r'^out/(?:master|mix|raw|stem_[a-z]+|sfx|bedenv|duck)_[^/]+\.wav$',              # the mastered sound and the stems
    r'^out/seg_(?![^/]*\.part\d+\.mp4$)[^/]+\.mp4$',                                 # the silent render (a .partN.mp4 is a leftover)
    r'\.(?:srt|vtt|ass)$',                                                           # captions
    r'(?:^|/)claims[^/]*\.json$', r'(?:^|/)media\.jsonl$', r'(?:^|/)media_index\.md$',
    r'^golden/', r'^out/review/', r'^out/pairs/', r'^out/qa/people/', r'^out/cuts/',  # goldens, approvals, review material, cut-downs
    r'^out/(?:takes\.jsonl|delivery\.json|release_check\.json|RELEASE_CHECK\.md|qa_report\.json|prefs_applied\.json|clean_log\.jsonl)$',
    r'^out/(?:name_scrub|name_scrub_verify)\.json$', r'^out/qa/name_scan\.json$',     # what the name scrub and the name scan found: reports, kept
    r'^(?:scenes|cuts|music|assets|sfx|fonts|images|img|logo|footage|stock|press|skins|audio|tools|gates|studio|node_modules|\.git)/',
    r'(?:^|/)[^/]*licen[cs]e[^/]*$',
)]
# the disk estimate
TAIL_S = 3.6                      # the closing hold build_film.py adds after the last word
WAV_BPS = 48000 * 2 * 3           # the build's sound files: 48 kHz, stereo, 24-bit = 288 kB a second
ENV_BPS = 48000 * 4               # the bed's gain curve: mono, 32-bit float
DEFAULT_BPF, FLOOR_BPF = 65536, 6000      # bytes per 1080p frame at crf 17: the default until a take is measured; the least seen (a still interface)
CANARY_BYTES = 64 << 20           # up to six times, three passes and their difference images, as PNG
GIF_BYTES = 24 << 20
JPEG_BPP = 0.12                   # bytes per pixel of an extracted frame (measured 0.03 to 0.10 on interface recordings)
MARGIN_MIN, MARGIN_SHARE = 512 << 20, 0.20


# ----------------------------------------------------------------------------------------------- small helpers
def tidy(path):
    """A path with the home folder written as ~, for messages and the log."""
    home, p = os.path.expanduser('~'), str(path)
    for h in (home, home.replace('\\', '/')):
        if h and h != '~' and p.startswith(h):
            p = '~' + p[len(h):]
    return p.replace('\\', '/')


def _json(path, default=None):
    try:
        with open(path, encoding='utf-8-sig') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def _rel(project, path):
    return os.path.relpath(path, project).replace('\\', '/')


def _inside(path, root):
    a, b = os.path.normcase(os.path.abspath(path)), os.path.normcase(os.path.abspath(root))
    return a == b or a.startswith(b.rstrip('\\/') + os.sep)


def size_text(n):
    n = float(n)
    for unit, k in (('GB', 1 << 30), ('MB', 1 << 20), ('kB', 1 << 10)):
        if n >= k:
            return ('%.2f %s' if unit == 'GB' else '%.1f %s') % (n / k, unit)
    return '%d B' % n


def age_text(s):
    s = max(0.0, float(s))
    return '%d d' % (s // 86400) if s >= 2 * 86400 else '%d h' % (s // 3600) if s >= 2 * 3600 else '%d min' % (s // 60)


def parse_age(text):
    """'30m', '2h', '7d', '2w' or a bare number of days -> seconds."""
    m = re.fullmatch(r'\s*(\d+(?:\.\d+)?)\s*([mhdw]?)\s*', str(text).lower())
    if not m:
        raise ValueError('--older-than takes a number with m, h, d or w (30m, 2h, 7d); a bare number is days')
    return float(m.group(1)) * {'m': 60, 'h': 3600, 'd': 86400, 'w': 604800, '': 86400}[m.group(2)]


def is_link(path):
    """A symbolic link, a junction, or any other entry that stands for a place elsewhere. Never followed, never removed.
    An entry that cannot be read counts as one. (A cloud-synced file is marked by the system in a similar way but is a
    file of this folder: it does not count.)"""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    if getattr(st, 'st_file_attributes', 0) & getattr(stat, 'FILE_ATTRIBUTE_REPARSE_POINT', 0x400):
        tag = getattr(st, 'st_reparse_tag', None)
        return tag is None or bool(tag & 0x20000000)             # the "name surrogate" bit: links and junctions carry it
    return False


def measure(root):
    """(bytes, files, newest change, links, [file paths]) of a folder, without following a link."""
    total, n, newest, links, files, stack = 0, 0, 0.0, 0, [], [root]
    while stack:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError:
            links += 1
            continue
        for e in entries:
            if is_link(e.path):
                links += 1
            elif e.is_dir(follow_symlinks=False):
                stack.append(e.path)
            else:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue                                    # gone while the folder was being read
                total += st.st_size; n += 1; newest = max(newest, st.st_mtime); files.append(e.path)
    return total, n, newest, links, files


_K32 = []


def in_use(path):
    """True when another program has the file open. Windows answers: the file is opened with no sharing, which fails
    while anyone else holds it. Elsewhere this is not known and the answer is False (the age rules still apply)."""
    if os.name != 'nt':
        return False
    try:
        import ctypes
        if not _K32:
            k = ctypes.WinDLL('kernel32', use_last_error=True)
            k.CreateFileW.restype = ctypes.c_void_p
            k.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
            k.CloseHandle.argtypes = [ctypes.c_void_p]
            _K32.append(k)
        k = _K32[0]
        p = os.path.abspath(path)
        if len(p) > 240 and not p.startswith('\\\\'):
            p = '\\\\?\\' + p
        h = k.CreateFileW(p, 0x80000000, 0, None, 3, 0x80, None)          # read, share with nobody, open existing
        if h is None or h == ctypes.c_void_p(-1).value:
            return ctypes.get_last_error() not in (2, 3)                  # not found is not "in use"; anything else is
        k.CloseHandle(h)
        return False
    except Exception:
        return False


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given (the working folder is not tried
    then, and the command line refuses a --project that is not a folder), else upwards from the working folder and then
    from this file. None when there is none."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base)
        for _ in range(6):
            if os.path.isfile(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return None


def _keep_pattern(project, p):
    """One keep line as a project-relative pattern with forward slashes. 'out/x', './out/x', '/out/x', 'out\\x\\' and
    the full path of out/x inside this project all name the same thing; '.' is the project itself, so everything stays."""
    p = str(p).strip()
    if os.path.isabs(p) and _inside(p, project):
        p = os.path.relpath(os.path.abspath(p), os.path.abspath(project))
    p = re.sub(r'/{2,}', '/', p.replace('\\', '/'))
    if p.rstrip('/') == '.':
        return '*'
    while p.startswith('./'):
        p = p[2:]
    return p.strip('/')


def load_keep(project, extra=()):
    pats = [str(p) for p in extra or ()]
    try:
        with open(os.path.join(project, KEEP_FILE), encoding='utf-8-sig', errors='replace') as f:
            pats += [ln.split('#', 1)[0].strip() for ln in f]
    except OSError:
        pass
    return [q for q in (_keep_pattern(project, p) for p in pats if p and p.strip()) if q]


def kept_by(rel, patterns):
    """Does the keep list protect this path? A pattern protects what it names, what matches it and everything below."""
    r = rel.strip('/').lower()
    for p in patterns:
        q = p.lower()
        if r == q or r.startswith(q + '/') or fnmatch.fnmatchcase(r, q) or fnmatch.fnmatchcase(r, q + '/*'):
            return True
    return False


def protected(rel):
    return any(rx.search(rel) for rx in PROTECTED)


def signed_off(project, cfg):
    """True when the plan is signed off, as tools/takes.py reads it; None when takes.py is not beside this file."""
    if not os.path.exists(os.path.join(HERE, 'takes.py')):
        return None
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import takes as TK
        return bool(TK.locked(project, str(cfg.get('storyboard') or 'STORYBOARD.md')))
    except Exception:
        return None


# ----------------------------------------------------------------------------------------------- what can go
def _file(category, path, why, back, outside=False):
    st = os.lstat(path)
    return {'category': category, 'kind': 'file', 'abs': path, 'members': [path], 'bytes': st.st_size, 'files': 1, 'mtime': st.st_mtime,
            'links': 0, 'why': why, 'back': back, 'outside': outside, 'keep_root': True}


def _folder(category, path, why, back, keep_root=True, outside=False):
    total, n, newest, links, files = measure(path)
    return {'category': category, 'kind': 'dir', 'abs': path, 'members': files, 'bytes': total, 'files': n, 'mtime': newest,
            'links': links, 'why': why, 'back': back, 'outside': outside, 'keep_root': keep_root}


def _group(category, label, files, why, back):
    sizes = [os.lstat(f) for f in files]
    return {'category': category, 'kind': 'group', 'abs': label, 'members': list(files), 'bytes': sum(s.st_size for s in sizes), 'files': len(files),
            'mtime': max(s.st_mtime for s in sizes), 'links': 0, 'why': why, 'back': back, 'outside': False, 'keep_root': True}


def _under_out(project, out, depth=3):
    """(path, is a folder, depth) for everything under out/ down to `depth` levels, never through a link and never
    into a folder that is protected as a whole (out/review/, out/pairs/, out/qa/people/)."""
    stack = [(out, 0)]
    while stack:
        d, lvl = stack.pop()
        try:
            with os.scandir(d) as it:
                entries = sorted(it, key=lambda e: e.name)
        except OSError:
            continue
        for e in entries:
            if is_link(e.path):
                continue
            isdir = e.is_dir(follow_symlinks=False)
            if isdir and protected(_rel(project, e.path) + '/.'):
                continue
            yield e.path, isdir, lvl + 1
            if isdir and lvl + 1 < depth:
                stack.append((e.path, lvl + 1))


def _out_items(project, notes, now):
    out = os.path.join(project, 'out')
    if not os.path.isdir(out):
        return []
    if is_link(out):
        notes.append('out/ is a link to another folder and is not followed: run clean.py with --project on the folder it points to')
        return []
    found, taps, newest = [], [], [0.0, '']
    for path, isdir, lvl in _under_out(project, out):
        rel, name = _rel(project, path), os.path.basename(path)
        if not isdir:
            try:
                mt = os.lstat(path).st_mtime
            except OSError:
                mt = 0.0
            if mt > newest[0]:
                newest[:] = [mt, rel]
        try:
            if isdir:
                if rel == 'out/canary':
                    found.append(_folder('canary', path, *WHY['canary']))
                elif rel == 'out/spans':
                    found.append(_folder('spans', path, *WHY['spans']))
                elif rel in QA_SCRATCH:
                    found.append(_folder('qa', path, *WHY['qa']))
                elif lvl <= 2 and CACHE_RE.match(name):
                    found.append(_folder('cache', path, *WHY['cache']))
            elif PART_RE.search(name) or name == 'concat_parts.txt' or (lvl == 1 and re.match(r'^(?:precredit_.+\.mp4|shots_dump_.+\.js)$', name, re.I)) \
                    or re.match(r'^out/taps/tap_f\d+\.mp4$', rel, re.I):
                found.append(_file('render', path, *WHY['render']))
            elif re.match(r'^out/taps/(?:tap_f\d+\.png|_shim\.html)$', rel, re.I):
                taps.append(path)
            elif rel in HEARD:
                found.append(_file('cache', path, *WHY['heard']))
            elif lvl <= 2 and CACHE_RE.match(name):
                found.append(_file('cache', path, *WHY['cache']))
        except OSError:
            continue                                            # gone while it was being read: nothing to list
    taps = [p for p in taps if os.path.lexists(p)]
    if taps:                                                    # the list names every kind of file the group holds
        kinds = [k for k, hit in (('tap_f*.png', any(p.lower().endswith('.png') for p in taps)), ('_shim.html', any(p.lower().endswith('.html') for p in taps))) if hit]
        found.append(_group('taps', os.path.join(out, 'taps', ' + '.join(kinds)), taps, *WHY['taps']))
    # A leftover of a render exists only when no render is at work. While anything under out/ is still changing, a build
    # may be running (its credit pass reads out/precredit_*.mp4 for minutes), so the render leftovers wait.
    left = [c for c in found if c['category'] == 'render']
    if left and now - newest[0] < FLOOR_S:
        notes.append('%d render leftover%s (%s) stay%s for now: %s changed %s ago, so a build may be at work. Run again in ten minutes'
                     % (len(left), '' if len(left) == 1 else 's', size_text(sum(c['bytes'] for c in left)), 's' if len(left) == 1 else '', newest[1], age_text(now - newest[0])))
        found = [c for c in found if c['category'] != 'render']
    return found


def _ledger(project, cfg):
    """{path: last record} of the media ledger, read as plain lines (no lock is taken, nothing is written)."""
    cur = {}
    try:
        with open(os.path.join(project, str(cfg.get('ledger') or 'media.jsonl')), encoding='utf-8') as f:
            for line in f:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if isinstance(rec, dict) and isinstance(rec.get('path'), str):
                    cur[rec['path']] = rec
    except OSError:
        pass
    return cur


def _ledger_holds(rec):
    """Has a person put something on record for this footage: a kind, a licence, a vetting note, a people review?
    Frames the ledger knows as extracted from the product recording carry none of that."""
    src = rec.get('source') or {}
    lic = str((rec.get('licence') or {}).get('name') or '').strip()
    # what the ledger writes by itself: no licence yet, or "Own recording" on frames it took for extracted (5.2.6 gave it to every folder)
    by_default = lic.upper() in ('', 'UNKNOWN') or (lic == 'Own recording' and src.get('kind') in (None, 'existing', 'extracted'))
    if not by_default or src.get('third_party') or src.get('url'):
        return True
    if any(str(v or '').strip() for v in (rec.get('vetting') or {}).values()):
        return True
    return bool(str((rec.get('people') or {}).get('reviewed_by') or '').strip())


def _clip_items(project, cfg, notes):
    broll = os.path.join(project, 'broll')
    clips = _json(os.path.join(project, 'clips.json'))
    if not os.path.isdir(broll) or is_link(broll) or not isinstance(clips, list):
        return []
    named = set()
    for f in sorted(os.listdir(project)):                       # clips.json and any other clip list beside it (a second cut, a second language)
        if f.lower().endswith('.json') and os.path.isfile(os.path.join(project, f)) and os.path.getsize(os.path.join(project, f)) < (4 << 20):
            doc = _json(os.path.join(project, f))
            if isinstance(doc, list) and any(isinstance(c, dict) and 'name' in c and 'kind' in c for c in doc):
                named |= {str(c['name']) for c in doc if isinstance(c, dict) and 'name' in c}       # a note or an unfinished entry in the list protects nothing less
    text = []
    scenes = os.path.join(project, 'scenes')
    refs = [os.path.join(scenes, f) for f in (sorted(os.listdir(scenes)) if os.path.isdir(scenes) else []) if f.lower().endswith(('.js', '.html', '.htm', '.json'))]
    refs += [os.path.join(project, f) for f in sorted(os.listdir(project)) if re.match(r'^(?:storyboard.*\.md|cutlist.*\.txt|shots.*\.js)$', f, re.I)]
    listed = ''
    for p in refs + [os.path.join(broll, 'clips.js')]:
        try:
            with open(p, encoding='utf-8', errors='replace') as f:
                body = f.read()
        except OSError:
            continue
        if p.endswith(os.path.join('broll', 'clips.js')):
            listed = body
        else:
            text.append(body)
    text = '\n'.join(text)
    ledger = _ledger(project, cfg)
    found = []
    for e in sorted(os.listdir(broll)):
        p = os.path.join(broll, e)
        if is_link(p) or not os.path.isdir(p) or e in named:
            continue
        meta = _json(os.path.join(p, 'meta.json'))
        if not (isinstance(meta, dict) and meta.get('kind') in ('still', 'seq', 'page') and 'frames' in meta):
            continue                                            # not written by extract_clips.py: somebody's footage
        word = r'(?<![A-Za-z0-9_-])' + re.escape(e) + r'(?![A-Za-z0-9_-])'
        if re.search(word, text):
            continue                                            # a scene, the storyboard or a cut list still names it
        rec = ledger.get('broll/%s/' % e)
        if rec is not None and _ledger_holds(rec):
            continue
        if re.search(word, listed):
            notes.append('broll/%s is no longer in clips.json but broll/clips.js still lists it: run python extract_clips.py, then clean again' % e)
            continue
        found.append(_folder('clips', p, *WHY['clips'], keep_root=False))
    return found


def _take_items(project, cfg, keep_n, notes):
    root = os.path.join(project, '.history', 'takes')
    dirs = []
    if os.path.isdir(root) and not is_link(os.path.join(project, '.history')) and not is_link(root):
        dirs = sorted((d for d in os.listdir(root) if re.fullmatch(r'\d{3,}', d) and os.path.isdir(os.path.join(root, d)) and not is_link(os.path.join(root, d))), key=int)
    out = os.path.join(project, 'out')
    drafts = {}
    if os.path.isdir(out) and not is_link(out):
        for f in sorted(os.listdir(out)):
            m = DRAFT_FILE_RE.match(f)
            if m and os.path.isfile(os.path.join(out, f)) and not is_link(os.path.join(out, f)):
                drafts.setdefault(m.group('stem').lower(), []).append((int(m.group('n')), os.path.join(out, f)))
    keep_n = max(0, int(keep_n))
    old_takes = dirs[:max(0, len(dirs) - keep_n)]
    old_drafts = []
    for stem, vs in drafts.items():
        vs.sort()
        newest = vs[-1][0]
        old_drafts += [(n, p, newest) for n, p in vs[:max(0, len(vs) - keep_n)] if n != newest or keep_n == 0]
    if not old_takes and not old_drafts:
        return []
    state = signed_off(project, cfg)
    if not state:
        size = sum(measure(os.path.join(root, d))[0] for d in old_takes) + sum(os.path.getsize(p) for _, p, _ in old_drafts)
        notes.append('%d older take%s and %d older draft%s (%s) stay until the plan is signed off%s' % (
            len(old_takes), '' if len(old_takes) == 1 else 's', len(old_drafts), '' if len(old_drafts) == 1 else 's', size_text(size),
            ': python tools/review_pack.py --lock --by "Name"' if state is False else ' (tools/takes.py is not beside this tool, so the sign-off cannot be read)'))
        return []
    found = []
    stays = 'no take is kept (--takes 0)' if keep_n == 0 else 'the newest stays' if keep_n == 1 else 'the newest %d stay' % keep_n
    for d in old_takes:
        c = _folder('takes', os.path.join(root, d), 'the copy kept of an earlier take; the plan is signed off and %s' % stays,
                    'it does not come back; its line stays in out/takes.jsonl. Deleted only with --include takes', keep_root=False)
        c['take'] = int(d)
        found.append(c)
    for n, p, newest in old_drafts:
        found.append(_file('drafts', p, 'a draft that version %d replaced; the plan is signed off' % newest if n != newest else 'a draft; the plan is signed off and no draft is kept (--takes 0)',
                           'it does not come back: build again for the film as the project has it now. Deleted only with --include drafts'))
    return found


def _temp_items(temp_root):
    found = []
    try:
        names = sorted(os.listdir(temp_root))
    except OSError:
        return found
    for name in names:
        p = os.path.join(temp_root, name)
        for prefix, why in TEMP_PREFIXES:
            if name.startswith(prefix) and os.path.isdir(p) and not is_link(p):
                c = _folder('temp', p, why, 'nothing needs it: the tool makes a new one at every run', keep_root=False, outside=True)
                c['profile'] = prefix.startswith('puppeteer')
                found.append(c)
    return found


def parse_include(values):
    """--include drafts,takes -> ['drafts', 'takes']. ValueError for a name that is not a category --include governs."""
    out = []
    for v in values or ():
        for name in str(v).replace(',', ' ').split():
            if name.lower() not in EXPLICIT:
                raise ValueError('--include names what cannot be made again and may go all the same: %s (not "%s")' % (' or '.join(EXPLICIT), name))
            if name.lower() not in out:
                out.append(name.lower())
    return out


def scan(project, older_than=0.0, keep=(), takes=1, with_global=False, temp_root=None, now=None, include=()):
    """Everything that may be deleted, as {'items': [...], 'notes': [...], 'bytes': n, ...}. Reads; changes nothing.
    An item whose category is in EXPLICIT (older takes, older drafts) cannot be made again: it carries 'explicit': True
    and 'waits': True unless `include` names its category, delete() leaves a waiting item alone, and 'bytes' counts
    only what delete() would remove ('explicit_bytes' is what waits)."""
    project = os.path.abspath(project)
    include = [c for c in include or () if c in EXPLICIT]
    now = time.time() if now is None else now
    floor = max(FLOOR_S, float(older_than or 0))
    cfg = _json(os.path.join(project, 'film.json'))
    cfg = cfg if isinstance(cfg, dict) else {}
    notes = []
    raw = _out_items(project, notes, now) + _clip_items(project, cfg, notes) + _take_items(project, cfg, takes, notes)
    if with_global:
        raw += _temp_items(temp_root or tempfile.gettempdir())
    # a file or a folder that sits inside a folder on the list is counted once, with that folder
    roots = [c['abs'] for c in raw if c['kind'] == 'dir']
    raw = [c for c in raw if not (c['kind'] == 'dir' and any(r != c['abs'] and _inside(c['abs'], r) for r in roots))]
    for c in raw:
        if c['kind'] != 'dir':
            c['members'] = [m for m in c['members'] if not any(_inside(m, r) for r in roots)]
    patterns = load_keep(project, keep)
    outs = [str(cfg.get('output') or 'out/%s.mp4' % (cfg.get('name') or 'film'))]     # the film, and the film of each language variant
    outs += [v['output'] for v in (cfg['variants'] if isinstance(cfg.get('variants'), list) else []) if isinstance(v, dict) and isinstance(v.get('output'), str) and v['output'].strip()]
    cuts_dir = os.path.join(project, 'out', 'cuts')             # a cut-down is written beside the film; out/cuts/<name>/ holds its record
    for n in (sorted(os.listdir(cuts_dir)) if os.path.isdir(cuts_dir) and not is_link(cuts_dir) else []):
        rec = _json(os.path.join(cuts_dir, n, 'cut.json'))
        o = rec.get('output') if isinstance(rec, dict) else None
        if isinstance(o, str) and o.strip():
            outs.append(o)
    films = {os.path.normcase(os.path.abspath(os.path.join(project, o))) for o in outs}
    stems = [os.path.splitext(f)[0] for f in films]
    clips = _json(os.path.join(project, 'clips.json'))
    sources = {os.path.normcase(os.path.abspath(os.path.join(project, str(c['file'])))) for c in (clips if isinstance(clips, list) else [])
               if isinstance(c, dict) and isinstance(c.get('file'), str)}

    def guarded(path):
        """Never listed: a protected name, a current film (the output and each variant's) with its exports and captions,
        a source a clip is cut from."""
        n = os.path.normcase(os.path.abspath(path))
        return protected(_rel(project, path)) or n in films or any(n.startswith(s + '.') or n.startswith(s + '_') for s in stems) or n in sources

    items, young, held, kept_n, kept_b = [], 0, 0, 0, 0
    for c in raw:
        if not c['members']:
            continue
        label = tidy(c['abs']) if c['outside'] else _rel(project, c['abs'])
        if c['links']:
            # Outside Windows a browser keeps its lock entries in the profile as links, and a killed one leaves them there.
            # Whether that browser still runs is not asked here: the profile is left alone either way, and the note says so.
            notes.append(('%s still holds its browser\'s lock entries (links) and is left alone: remove it by hand once no render is running' % label)
                         if c.get('profile') and os.path.lexists(os.path.join(c['abs'], 'SingletonLock'))
                         else '%s holds a link to another folder and is left alone' % label)
            continue
        folder = c['kind'] == 'dir'
        try:
            if not c['outside']:
                if not _inside(os.path.realpath(c['abs'] if c['kind'] != 'group' else os.path.dirname(c['abs'])), os.path.realpath(project)):
                    notes.append('%s is reached through a link and is left alone' % label)
                    continue
                bad = {m for m in c['members'] if guarded(m)}
                if bad and folder:
                    notes.append('%s holds %s, which is never deleted: the folder is left alone' % (label, _rel(project, sorted(bad)[0])))
                    continue
                c['members'] = [m for m in c['members'] if m not in bad]
                whole = c['kind'] != 'group' and kept_by(_rel(project, c['abs']), patterns)
                keepers = {m for m in c['members'] if whole or kept_by(_rel(project, m), patterns)}
                if keepers:
                    kept_n += len(keepers); kept_b += sum(os.lstat(m).st_size for m in keepers)
                    c['members'] = [m for m in c['members'] if m not in keepers]
                    if folder:                                  # the folder stays, with what the keep list names
                        c['kind'], c['keep_root'], c['spared'] = 'group', True, len(keepers)
                if not c['members']:
                    continue
                if not folder or keepers:
                    st = [os.lstat(m) for m in c['members']]
                    c['bytes'], c['files'], c['mtime'] = sum(s.st_size for s in st), len(st), max(s.st_mtime for s in st)
            if now - c['mtime'] < floor:
                young += 1
                continue
            probe = c['members'] if (c['category'] in ('render', 'temp') or len(c['members']) <= 8) else sorted(c['members'], key=lambda m: -os.lstat(m).st_mtime)[:8]
            if any(in_use(m) for m in probe):
                held += 1
                continue
        except OSError:
            continue                                            # it changed while it was being read: a build is at work, leave it
        c['path'], c['age_s'] = label + ('/' if folder else ''), now - c['mtime']
        c['explicit'] = c['category'] in EXPLICIT
        c['waits'] = c['explicit'] and c['category'] not in include
        items.append(c)
    if young:
        notes.append('%d item%s changed in the last %s and stay%s (a build or a QA run may still be writing)' % (
            young, '' if young == 1 else 's', age_text(floor) if floor > FLOOR_S else 'ten minutes', 's' if young == 1 else ''))
    if held:
        notes.append('%d item%s in use by another program and stay%s' % (held, ' is' if held == 1 else 's are', 's' if held == 1 else ''))
    if kept_n:
        notes.append('%d file%s (%s) kept by clean_keep.txt or --keep' % (kept_n, '' if kept_n == 1 else 's', size_text(kept_b)))
    order = [k for k, _ in CATEGORIES]
    items.sort(key=lambda c: (c['outside'], order.index(c['category']), c['path']))
    return {'project': project, 'floor_s': floor, 'items': items, 'notes': notes, 'include': include,
            'bytes': sum(c['bytes'] for c in items if not c['outside'] and not c['waits']),
            'explicit_bytes': sum(c['bytes'] for c in items if c['waits']), 'outside_bytes': sum(c['bytes'] for c in items if c['outside'])}


# ----------------------------------------------------------------------------------------------- deleting
def _remove(c):
    """Delete one listed item. Returns (bytes freed, files removed, [what could not be removed])."""
    freed, n, errs = 0, 0, []
    for m in c['members']:
        try:
            if not os.path.lexists(m):
                continue                                        # gone since the list was made: nothing to do
            if is_link(m):
                raise OSError('it is a link')
            size = os.lstat(m).st_size
            os.remove(m)
            freed += size; n += 1
        except FileNotFoundError:
            continue
        except OSError as e:
            errs.append('%s (%s)' % (os.path.basename(m), e.strerror or str(e) or type(e).__name__))
    if c['kind'] == 'dir':
        for r, dirs, _ in os.walk(c['abs'], topdown=False):      # empty folders, deepest first; a link is never touched
            for d in dirs:
                p = os.path.join(r, d)
                if not is_link(p):
                    try:
                        os.rmdir(p)
                    except OSError:
                        pass
        if not c.get('keep_root'):
            try:
                os.rmdir(c['abs'])
            except OSError as e:
                if not errs:
                    errs.append('%s is not empty (%s)' % (os.path.basename(c['abs']), e.strerror or type(e).__name__))
    return freed, n, errs


def _mark_takes(project, gone, when):
    """A retained take that was deleted is marked in its own record of the take ledger. Other lines are left as they are."""
    path = os.path.join(project, 'out', 'takes.jsonl')
    if not gone or not os.path.isfile(path):
        return 0
    with open(path, encoding='utf-8', newline='') as f:
        lines = f.read().split('\n')
    n = 0
    for i, ln in enumerate(lines):
        try:
            rec = json.loads(ln)
        except ValueError:
            continue
        if isinstance(rec, dict) and isinstance(rec.get('take'), int) and not isinstance(rec['take'], bool) and rec['take'] in gone:
            rec['removed'] = {'when': when, 'by': 'tools/clean.py', 'bytes': gone[rec['take']]}
            lines[i] = json.dumps(rec, ensure_ascii=False) + ('\r' if ln.endswith('\r') else '')
            n += 1
    if n:
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8', newline='') as f:
            f.write('\n'.join(lines))
        os.replace(tmp, path)
    return n


def delete(R, confirm_outside=None, now=None):
    """Delete what a scan lists and can be made again. Items outside the project go only when confirm_outside equals
    their number. An item that cannot be made again (an older take, an older draft) goes only when the scan was made
    with its category in `include`; otherwise it is returned under 'kept_back' and nothing of it is touched.
    Returns {'removed', 'failed', 'waiting', 'kept_back', 'freed'} and writes the log."""
    project = R['project']
    outside = [c for c in R['items'] if c['outside']]
    go_outside = bool(outside) and confirm_outside is not None and int(confirm_outside) == len(outside)
    when = (now or datetime.datetime.now()).isoformat(timespec='seconds')
    removed, failed, waiting, kept_back, gone = [], [], [], [], {}
    for c in R['items']:
        if c.get('waits') or (c['category'] in EXPLICIT and c['category'] not in (R.get('include') or ())):
            kept_back.append(c)                                 # it does not come back: the author names the category, or it stays
            continue
        if c['outside'] and not go_outside:
            waiting.append(c)
            continue
        freed, n, errs = _remove(c)
        if n or (c['kind'] == 'dir' and not errs):
            removed.append({'path': c['path'], 'bytes': freed, 'files': n, 'category': c['category']})
        if errs:
            failed.append({'path': c['path'], 'error': '; '.join(errs[:3]) + (' (+%d more)' % (len(errs) - 3) if len(errs) > 3 else '')})
        elif c.get('take') is not None and not os.path.lexists(c['abs']):     # a take the keep list holds a part of is still there: not marked
            gone[c['take']] = freed
    out = {'removed': removed, 'failed': failed, 'waiting': waiting, 'kept_back': kept_back, 'freed': sum(r['bytes'] for r in removed), 'when': when}
    if removed or failed:
        try:
            os.makedirs(os.path.join(project, 'out'), exist_ok=True)
            with open(os.path.join(project, LOG.replace('/', os.sep)), 'a', encoding='utf-8', newline='\n') as f:
                f.write(json.dumps({'when': when, 'by': 'tools/clean.py', 'freed_bytes': out['freed'], 'removed': removed, 'failed': failed}, ensure_ascii=False) + '\n')
            out['takes_marked'] = _mark_takes(project, gone, when)
        except OSError as e:
            out['log_error'] = e.strerror or type(e).__name__
    return out


# ----------------------------------------------------------------------------------------------- the disk estimate
def _bytes_per_frame(project, name):
    """(bytes per frame, what it was measured on) from the last take, or (None, None)."""
    last = None
    try:
        with open(os.path.join(project, 'out', 'takes.jsonl'), encoding='utf-8') as f:
            for ln in f:
                try:
                    rec = json.loads(ln)
                except ValueError:
                    continue
                if isinstance(rec, dict) and isinstance(rec.get('frames'), int) and rec['frames'] > 0:
                    last = rec
    except OSError:
        return None, None
    if not last:
        return None, None
    film = last.get('film') if isinstance(last.get('film'), str) else ''
    take = last['take'] if isinstance(last.get('take'), int) and not isinstance(last['take'], bool) else 0
    for rel in ('out/seg_%s.mp4' % name, film, ('.history/takes/%03d/%s' % (take, film)) if film else ''):
        p = os.path.join(project, rel.replace('/', os.sep)) if rel else ''
        if p and os.path.isfile(p) and os.path.getsize(p) > 0:
            return os.path.getsize(p) / float(last['frames']), 'take %s (%s, %d frames)' % (last.get('take'), rel, last['frames'])
    return None, None


def _clips_to_extract(project):
    """Bytes of the frames extract_clips.py still has to write: clips in clips.json with no folder yet."""
    clips = _json(os.path.join(project, 'clips.json'))
    total = 0
    for c in clips if isinstance(clips, list) else []:
        if not isinstance(c, dict) or os.path.exists(os.path.join(project, 'broll', str(c.get('name')), 'meta.json')):
            continue
        try:
            if c.get('kind') == 'seq':
                w, h = c['crop'][2], c['crop'][3]
                frames = max(1, int(round((float(c['t1']) - float(c['t0'])) * int(c.get('fps', 30)))))
            elif c.get('kind') == 'page':
                w, h = c['band'][2], c['band'][3] + max(int(l.get('off', 0)) for l in c['layers'])
                frames = 1
                total += (len(c['layers']) * 1920 * 1080 * JPEG_BPP) if 'chrome' in c else 0
            else:
                w, h, frames = c['crop'][2], c['crop'][3], 1
            if c.get('width'):
                h, w = h * float(c['width']) / w, float(c['width'])
            size = frames * w * h * JPEG_BPP
            if not 0 <= size < float('inf'):                   # a negative crop, or a value that is not a number
                raise ValueError(size)
            total += size
        except (KeyError, IndexError, TypeError, ValueError, ZeroDivisionError, AttributeError, OverflowError):
            total += 1920 * 1080 * JPEG_BPP                     # an entry that cannot be read counts as one full frame
    return int(total)


def _same_volume(a, b):
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return os.path.splitdrive(os.path.abspath(a))[0].lower() == os.path.splitdrive(os.path.abspath(b))[0].lower()


def _nearest(path):
    while not os.path.exists(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    return path


def estimate(project, free=None, temp=None):
    """What the next build writes and whether the disk has room: {'level': ok|warn|fail, 'ok', 'summary', 'hint',
    'need', 'margin', 'parts', 'volumes', 'reclaimable', 'lean', ...}. `free` ({'project': bytes, 'temp': bytes}) and
    `temp` stand in for the real volumes in a test."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    cfg = cfg if isinstance(cfg, dict) else {}
    name = str(cfg.get('name') or 'film')
    try:
        fps = max(1, int(cfg.get('fps') or 30))
    except (TypeError, ValueError):
        fps = 30
    ph = _json(os.path.join(project, 'vo', name + '_phases.json'))
    seconds, basis = None, ''
    length = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and 0 < x < 1e7      # a number of seconds; never true, nan or infinity
    if isinstance(ph, dict) and length(ph.get('total')):
        seconds, basis = float(ph['total']) + TAIL_S, 'the narration plus its closing hold'
    elif length(cfg.get('max_length_s')):
        seconds, basis = float(cfg['max_length_s']), 'film.json max_length_s (there is no narration timing yet)'
    if seconds is None:
        return {'ok': True, 'level': 'ok', 'estimated': False, 'project': project, 'hint': '',
                'summary': 'not estimated: no narration timing (vo/%s_phases.json) and no max_length_s in film.json' % name}
    frames = int(round(seconds * fps))
    bpf, on = _bytes_per_frame(project, name)
    measured = bpf is not None
    bpf = bpf if measured else DEFAULT_BPF
    out = os.path.join(project, 'out')
    film = os.path.join(project, str(cfg.get('output') or 'out/%s.mp4' % name).replace('/', os.sep))

    def have(*paths):
        return sum(os.path.getsize(p) for p in paths if os.path.isfile(p))

    def gross(per_frame):
        P = frames * per_frame
        wavs = ['raw', 'mix', 'master', 'stem_vo'] + (['stem_bed'] if cfg.get('bed') else []) + (['sfx'] if isinstance(cfg.get('sfx'), dict) and cfg['sfx'].get('auto') else []) \
            + (['duck'] if cfg.get('bed') and cfg.get('carve') == 'envelope' else [])
        sound = len(wavs) * WAV_BPS * seconds + (ENV_BPS * seconds if cfg.get('bed') and cfg.get('bed_env') else 0)
        exports = cfg.get('exports') if isinstance(cfg.get('exports'), list) else []
        mp4s = [e for e in exports if e not in ('gif_teaser', 'share_pack')]
        exp = sum(4 * P if e == 'booth_loop' else 2 * P for e in mp4s) + (2 * GIF_BYTES if 'gif_teaser' in exports else 0) \
            + (2 * P * (1 + len(mp4s)) if 'share_pack' in exports else 0)
        canary = CANARY_BYTES if cfg.get('canary', True) is not False else 0
        parts = [('picture', 3 * P, 'the silent render, the film, and a third copy: first the film before its credit, then the take kept under .history/'),
                 ('sound', sound, '%d WAV files (24-bit, 48 kHz, stereo)' % len(wavs)),
                 ('canary', canary, 'the frames of the determinism check, at most'),
                 ('exports', exp, ('film.json "exports": %s (a dated file and a stable copy each)' % ', '.join(str(e) for e in exports)) if exports else 'film.json "exports": none'),
                 ('clips', _clips_to_extract(project), 'frames extract_clips.py has still to write')]
        reuse = min(P, have(os.path.join(out, 'seg_%s.mp4' % name))) + min(P, have(film)) \
            + min(sound, have(*[os.path.join(out, '%s_%s.wav' % (w, name)) for w in wavs])) \
            + (min(canary, measure(os.path.join(out, 'canary'))[0]) if os.path.isdir(os.path.join(out, 'canary')) else 0)
        temp_need = (P + WAV_BPS * seconds) if exports else 0       # the export tool's work folder
        return [(k, int(b), note) for k, b, note in parts], int(reuse), int(temp_need), int(exp)

    parts, reuse, temp_need, exp = gross(bpf)
    need = max(0, sum(b for _, b, _ in parts) - reuse)
    low_parts, low_reuse, low_temp, _ = gross(FLOOR_BPF) if not measured else (parts, reuse, temp_need, exp)
    need_low = max(0, sum(b for _, b, _ in low_parts) - low_reuse)
    tmp = temp or tempfile.gettempdir()
    one = _same_volume(_nearest(out), _nearest(tmp))
    spaces = [('project', _nearest(out), need + (temp_need if one else 0), need_low + (low_temp if one else 0))]
    if not one and temp_need:
        spaces.append(('temp', _nearest(tmp), temp_need, low_temp))
    vols, level = [], 'ok'
    for key, path, n, n_low in spaces:
        try:
            fr = int(free[key]) if isinstance(free, dict) and key in free else shutil.disk_usage(path).free
        except OSError:
            continue
        margin = max(MARGIN_MIN, int(n * MARGIN_SHARE))
        lv = 'ok' if fr >= n + margin else ('fail' if (measured or fr < n_low + max(MARGIN_MIN, int(n_low * MARGIN_SHARE))) else 'warn')
        vols.append({'what': key, 'path': path, 'free': fr, 'need': n, 'margin': margin, 'level': lv, 'short': max(0, n + margin - fr)})
        level = 'fail' if 'fail' in (level, lv) else ('warn' if 'warn' in (level, lv) else 'ok')
    R = scan(project)
    reclaim = R['bytes']
    waiting = next((n for n in R['notes'] if 'stay until the plan is signed off' in n), None)
    lean = []
    if reclaim:
        lean.append('python tools/clean.py --delete frees %s now (python tools/clean.py lists it first)' % size_text(reclaim))
    if waiting:
        lean.append(waiting)
    if exp:
        lean.append('the exports need %s: build with "exports": [] in film.json and export once the film is approved' % size_text(exp))
    worst = max(vols, key=lambda v: v['short']) if vols else None
    rate = '%s a frame, measured on %s' % (size_text(bpf), on) if measured else '%s a frame, the default until a take is measured' % size_text(bpf)
    if worst is None:
        summary = 'the build needs about %s; the free space could not be read' % size_text(need)
    elif level == 'ok':
        summary = 'the build needs about %s and %s is free at %s' % (size_text(worst['need']), size_text(worst['free']), tidy(worst['path']))
    else:
        summary = '%s by %s at %s: %s free, the build needs about %s plus a margin of %s%s' % (
            'SHORT' if level == 'fail' else 'may be short', size_text(worst['short']), tidy(worst['path']), size_text(worst['free']), size_text(worst['need']),
            size_text(worst['margin']), '' if measured else ' (no take is measured yet, so this uses the default frame size)')
    return {'ok': level != 'fail', 'level': level, 'estimated': True, 'project': project, 'seconds': round(seconds, 2), 'fps': fps, 'frames': frames,
            'bytes_per_frame': int(bpf), 'measured': measured, 'rate': rate, 'basis': basis, 'parts': [{'what': k, 'bytes': b, 'note': n} for k, b, n in parts],
            'overwritten': reuse, 'need': need, 'volumes': vols, 'reclaimable': reclaim, 'lean': lean, 'summary': summary,
            'hint': '; '.join(lean) if level != 'ok' else ''}


# ----------------------------------------------------------------------------------------------- printing
def listing(R, done=None, deleting=False):
    L = ['clean  %s   %s' % (tidy(R['project']), 'deleting what is listed' if deleting else 'dry run: nothing is deleted')]
    last = None
    for c in R['items']:
        head = (c['category'], c['why'], c['back'], c['outside'])
        if head != last:
            L.append('  %s%s: %s. Back: %s.' % (LABEL[c['category']], ' (outside the project)' if c['outside'] else '', c['why'], c['back']))
            last = head
        count = ('%d files' % c['files']) if c['files'] > 1 else ('1 file' if c.get('spared') else '')
        spared = ('all but the %d the keep list protects' % c['spared']) if c.get('spared') else ''
        L.append('    %10s  %7s  %s%s' % (size_text(c['bytes']), age_text(c['age_s']), c['path'], (' (%s)' % ', '.join(x for x in (count, spared) if x)) if count or spared else ''))
    for n in R['notes']:
        L.append('  note: ' + n)
    waits = [c for c in R['items'] if c.get('waits')]
    inside = [c for c in R['items'] if not c['outside'] and not c.get('waits')]
    outside = [c for c in R['items'] if c['outside']]
    names = ','.join(k for k in EXPLICIT if any(c['category'] == k for c in waits))
    if done is None:
        if not R['items']:
            L.append('nothing to delete')
        else:
            L.append('%d item%s, %s in the project%s%s. Nothing was deleted: run again with --delete' % (
                len(inside), '' if len(inside) == 1 else 's', size_text(R['bytes']),
                ('; %d more, %s, cannot be made again (--delete leaves %s; --delete --include %s deletes %s too)'
                 % (len(waits), size_text(R.get('explicit_bytes', 0)), 'it' if len(waits) == 1 else 'them', names, 'it' if len(waits) == 1 else 'them')) if waits else '',
                ('; %d outside it, %s (deleting those also needs --confirm-outside %d: ask the person first)' % (len(outside), size_text(R['outside_bytes']), len(outside))) if outside else ''))
    else:
        L.append('deleted %d item%s, %s freed%s' % (len(done['removed']), '' if len(done['removed']) == 1 else 's', size_text(done['freed']),
                                                    ('. Log: ' + LOG) if done['removed'] or done['failed'] else ''))
        for f in done['failed']:
            L.append('  FAIL  %s could not be deleted: %s' % (f['path'], f['error']))
        kept = done.get('kept_back') or []
        if kept:
            L.append('  %d item%s (%s) cannot be made again and %s not deleted: --delete --include %s deletes %s'
                     % (len(kept), '' if len(kept) == 1 else 's', size_text(sum(c['bytes'] for c in kept)), 'was' if len(kept) == 1 else 'were',
                        ','.join(k for k in EXPLICIT if any(c['category'] == k for c in kept)), 'it' if len(kept) == 1 else 'them'))
        if done['waiting']:
            L.append('  %d item%s outside the project were not deleted: that needs --confirm-outside %d, after the person has seen this list'
                     % (len(done['waiting']), '' if len(done['waiting']) == 1 else 's', len(done['waiting'])))
    return '\n'.join(L)


def budget(E):
    if not E.get('estimated'):
        return 'disk budget  %s\n  %s' % (tidy(E['project']), E['summary'])
    L = ['disk budget  %s   %.1f s at %d fps = %d frames, %s' % (tidy(E['project']), E['seconds'], E['fps'], E['frames'], E['rate']),
         '  length from %s' % E['basis']]
    for p in E['parts']:
        L.append('  %-8s %10s  %s' % (p['what'], size_text(p['bytes']) if p['bytes'] else '-', p['note']))
    L.append('  %-8s %10s  files of the last build that this one writes over' % ('less', size_text(E['overwritten']) if E['overwritten'] else '-'))
    for v in E['volumes']:
        L.append('  %s: needs about %s plus a margin of %s; %s free at %s -> %s' % (
            'the project' if v['what'] == 'project' else 'the temp folder', size_text(v['need']), size_text(v['margin']), size_text(v['free']), tidy(v['path']),
            {'ok': 'enough', 'warn': 'may be short by ' + size_text(v['short']), 'fail': 'SHORT by ' + size_text(v['short'])}[v['level']]))
    if E['level'] != 'ok':
        if not E['volumes']:
            L.append('  ' + E['summary'])
        if not E['measured']:
            L.append('  no take is measured yet, so this uses the default frame size; a film of still screens needs far less')
        L += ['  to make room: ' + x for x in E['lean']] or ['  nothing in this project can be freed by clean.py: make room elsewhere on the volume']
    elif E['reclaimable']:
        L.append('  clean.py could free %s here (python tools/clean.py)' % size_text(E['reclaimable']))
    return '\n'.join(L)


# ----------------------------------------------------------------------------------------------- CLI
def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--selftest' in argv:
        return selftest()
    ap = argparse.ArgumentParser(prog='clean.py', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project', help='the film project (default: the nearest folder with film.json)')
    ap.add_argument('--older-than', default=None, help='list only what has not changed for this long: 30m, 2h, 7d (never less than ten minutes)')
    ap.add_argument('--keep', action='append', default=[], help='a path or pattern to protect, relative to the project (repeatable; clean_keep.txt holds the lasting ones)')
    ap.add_argument('--takes', type=int, default=1, help='how many of the newest takes and drafts stay once the plan is signed off (default 1)')
    ap.add_argument('--global', dest='with_global', action='store_true', help='also list leftovers in the system temp folder')
    ap.add_argument('--delete', action='store_true', help='delete what the list shows and can be made again')
    ap.add_argument('--include', action='append', default=[], metavar='drafts,takes',
                    help='with --delete: also delete what cannot be made again, by category: drafts (older draft films), takes (older retained takes)')
    ap.add_argument('--confirm-outside', type=int, default=None, help='with --delete --global: the number of outside items the list shows')
    ap.add_argument('--estimate', action='store_true', help='the bytes the next build writes, against the free space')
    ap.add_argument('--json', action='store_true')
    ns = ap.parse_args(argv)
    if ns.project and not os.path.isdir(ns.project):            # a mistyped path is an error, never a reason to look further up
        print('clean.py: %s is not a folder (--project DIR)' % tidy(os.path.abspath(ns.project)), file=sys.stderr)
        return 2
    project = find_project(ns.project)
    if project is None:
        print('clean.py: no film.json in %s: this tool works on a film project (--project DIR)' % (ns.project or 'this folder or the ones above it'), file=sys.stderr)
        return 2
    if ns.estimate:
        if ns.delete:
            print('clean.py: --estimate only reads; run --delete on its own', file=sys.stderr); return 2
        E = estimate(project)
        if ns.json:                                             # printed paths carry ~ for the home folder, as everywhere else
            doc = dict(E, project=tidy(E['project']), volumes=[dict(v, path=tidy(v['path'])) for v in E.get('volumes', [])])
            print(json.dumps(doc, indent=1, ensure_ascii=False))
        else:
            print(budget(E))
        return 0 if E['ok'] else 1
    try:
        older = parse_age(ns.older_than) if ns.older_than else 0.0
    except ValueError as e:
        print('clean.py: %s' % e, file=sys.stderr); return 2
    if ns.takes < 0:
        print('clean.py: --takes is 0 or more', file=sys.stderr); return 2
    if ns.confirm_outside is not None and not (ns.delete and ns.with_global):
        print('clean.py: --confirm-outside goes with --delete --global', file=sys.stderr); return 2
    try:
        include = parse_include(ns.include)
    except ValueError as e:
        print('clean.py: %s' % e, file=sys.stderr); return 2
    if include and not ns.delete:
        print('clean.py: --include goes with --delete (the list shows older takes and drafts without it)', file=sys.stderr); return 2
    R = scan(project, older, ns.keep, ns.takes, ns.with_global, include=include)
    done = delete(R, ns.confirm_outside) if ns.delete else None
    if ns.json:
        doc = {'project': tidy(R['project']), 'dry_run': not ns.delete, 'floor_s': R['floor_s'], 'bytes': R['bytes'], 'explicit_bytes': R['explicit_bytes'],
               'outside_bytes': R['outside_bytes'], 'notes': R['notes'],
               'items': [{k: c[k] for k in ('category', 'path', 'bytes', 'files', 'why', 'back', 'outside', 'explicit', 'waits')} | {'age_s': int(c['age_s']), 'kept_inside': c.get('spared', 0)}
                         for c in R['items']]}
        if done is not None:
            doc.update({'removed': done['removed'], 'failed': done['failed'], 'freed': done['freed'], 'waiting': [c['path'] for c in done['waiting']],
                        'kept_back': [c['path'] for c in done['kept_back']]})
        print(json.dumps(doc, indent=1, ensure_ascii=False))
    else:
        print(listing(R, done, ns.delete))
    return 1 if done is not None and done['failed'] else 0


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """A synthetic project in a temporary folder that is deleted afterwards: every category with a file that must be
    listed and a neighbour that must not, the safety rules, a deletion with its log, the temp folder, the estimate."""
    import contextlib, hashlib, io
    t0 = time.time()
    ok = [True]

    def t(cond, label, detail=''):
        ok[0] = ok[0] and bool(cond)
        print('  %s  %s%s' % ('ok  ' if cond else 'FAIL', label, ('  [%s]' % str(detail)[:300]) if detail and not cond else ''))

    td = tempfile.mkdtemp(prefix='clean_selftest_')
    now = time.time()
    OLD, YOUNG = now - 3 * 86400, now - 120

    def put(root, rel, size=1000, when=OLD, text=None):
        p = os.path.join(root, rel.replace('/', os.sep)); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'wb') as f:
            f.write(text.encode('utf-8') if text is not None else b'\x01' * size)
        os.utime(p, (when, when))
        return p

    def tree(root):
        h = hashlib.sha256()
        for r, dirs, files in os.walk(root):
            dirs.sort()
            for f in sorted(files):
                p = os.path.join(r, f)
                h.update(_rel(root, p).encode('utf-8')); h.update(str(os.path.getsize(p)).encode())
        return h.hexdigest()

    def paths(R, cat=None):
        return sorted(c['path'] for c in R['items'] if cat is None or c['category'] == cat)

    def cli(*args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            try:
                rc = main(list(args))
            except SystemExit as e:
                rc = e.code
        return rc, buf.getvalue()

    try:
        t(parse_age('30m') == 1800 and parse_age('2h') == 7200 and parse_age('7d') == 604800 and parse_age('3') == 259200 and parse_age(' 1.5 H ') == 5400,
          '--older-than reads 30m, 2h, 7d and a bare number of days')
        try:
            parse_age('soon'); bad = False
        except ValueError:
            bad = True
        t(bad and size_text(41.2 * (1 << 20)) == '41.2 MB' and size_text(3 << 30) == '3.00 GB' and age_text(3 * 86400) == '3 d' and age_text(660) == '11 min', 'sizes and ages print plainly; a word is not an age')

        # ---- a project after a few builds: everything a build and a QA run leave, plus what must never go
        P = os.path.join(td, 'acme')
        film_json = {'name': 'film', 'output': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'storyboard': 'STORYBOARD.md', 'fps': 30, 'exports': [],
                     'delivery': {'dir': '../deliveries', 'title': 'Acme Monday Film'}}
        put(P, 'film.json', text=json.dumps(film_json))
        put(P, 'STORYBOARD.md', text='---\ntitle: Acme Monday\nversion: 3\n---\n\n## Locked\n- beat order\n')
        put(P, 'clips.json', text=json.dumps([{'name': 'nb', 'kind': 'page'}, 'a note somebody left in the list', {'name': 'reel', 'kind': 'seq', 'file': 'footage/harbour.mp4'}]))
        put(P, 'clips_second_cut.json', text=json.dumps([{'name': 'second', 'kind': 'still'}]))
        put(P, 'scenes/shots.js', text="window.SHOTS = [ { clip: 'nb' }, { clip: 'used' } ];\n")
        put(P, 'scenes/film.html', text='<html></html>')
        must_go = {
            'render': ['out/seg_film.part0.mp4', 'out/seg_film.part2.mp4', 'out/concat_parts.txt', 'out/precredit_film.mp4', 'out/shots_dump_k3x.js', 'out/taps/tap_f00120.mp4'],
            'canary': ['out/canary/'], 'taps': ['out/taps/tap_f*.png + _shim.html'], 'spans': ['out/spans/'],
            'qa': ['out/leak_frames/', 'out/qa/blank/', 'out/qa/capbg/', 'out/qa/colour/', 'out/qa/legible/', 'out/qa/platebg/', 'out/qa/spec/'],
            'cache': ['out/leak_ocr_cache.json', 'out/ocr_cache/', 'out/qa/name_scan_cache.json', 'out/qa/voice_heard.json', 'out/qa/voice_heard_track.json'],
            'clips': ['broll/old/', 'broll/old526/'],
        }
        for rel in must_go['render'] + ['out/leak_ocr_cache.json', 'out/qa/name_scan_cache.json', 'out/qa/voice_heard.json', 'out/qa/voice_heard_track.json']:
            put(P, rel, 5000)
        for rel in ('out/canary/cold1_13.00.png', 'out/canary/cold2_13.00.png', 'out/canary/diff_runs_13.00.png', 'out/taps/tap_f00120.png', 'out/taps/tap_f00300.png',
                    'out/taps/_shim.html', 'out/spans/intro_0-12.mp4', 'out/spans/close_30-39.mp4', 'out/leak_frames/film_001.png', 'out/qa/capbg/c1.jpg',
                    'out/qa/legible/claim_1.png', 'out/qa/platebg/00_plate_001.000.png', 'out/qa/spec/shot_2.png', 'out/qa/colour/chart.mp4', 'out/qa/blank/sheet_01.png',
                    'out/ocr_cache/take1.json', 'broll/old/f_001.jpg', 'broll/old/f_002.jpg', 'broll/old526/f_001.jpg'):
            put(P, rel, 2000)
        put(P, 'broll/old/meta.json', text=json.dumps({'kind': 'seq', 'frames': 2, 'fps': 30}))
        put(P, 'broll/old526/meta.json', text=json.dumps({'kind': 'still', 'frames': 1, 'fps': 30}))
        never = ['recording.mp4', 'footage/harbour.mp4', 'vo/film_hook.mp3', 'vo/film_phases.json', 'vo/script_approval.json', 'vo_film.mp3', 'out/seg_film.mp4',
                 'out/master_film.wav', 'out/mix_film.wav', 'out/raw_film.wav', 'out/stem_vo_film.wav', 'out/sfx_film.wav', 'out/Acme_Monday_Film_DRAFT_v3.mp4',
                 'out/Acme_Monday_Film_DRAFT_v3.srt', 'out/Acme_Monday_Film_DRAFT_v3_linkedin.mp4', 'out/Acme_Monday_Film_DRAFT_v3_share.zip', 'claims.json', 'media.jsonl',
                 'media_index.md', 'golden/nb.jpg', 'out/review/approvals.json', 'out/review/index.html', 'out/pairs/pairs.jpg', 'out/pairs/pairs.json',
                 'out/qa/people/reel/sheet_01.jpg', 'out/qa/camera_measured.json', 'out/qa/shot_edges.json', 'out/qa/motion_nb_13.87.png', 'out/taps/03_answer.jpg',
                 'out/qa_report.json', 'out/takes.jsonl', 'out/delivery.json', 'out/release_check.json', 'out/prefs_applied.json', 'out/timeline.json', 'out/caption_groups.json',
                 'out/storyboard/01.jpg', 'out/snapshots/contact.jpg', 'out/pilot.mp4', 'out/caches_explained.md', 'out/Acme_Monday_Film_DRAFT_v2.srt', 'LICENSES/bed_licence.txt',
                 'out/qa/name_scan.json', 'out/name_scrub.json', 'out/name_scrub_verify.json', 'out/qa/voice_check.json', 'out/sound_sheet.txt',
                 'out/cuts/exec/cut.json', 'out/cuts/exec/master.wav', 'out/cuts/exec/work.part0.mp4', 'out/cuts/exec/cache/x.json', 'cuts/exec.json',
                 'out/Acme_Monday_Film_exec_DRAFT_v1.mp4', 'out/Acme_Monday_Film_exec_DRAFT_v1.srt', 'out/Acme_Monday_Film_exec_DRAFT_v1_linkedin.mp4',
                 'music/bed.mp3', 'broll/nb/page.jpg', 'broll/nb/meta.json', 'broll/stock/f_001.jpg', 'broll/used/f_001.jpg', 'broll/used/meta.json', 'broll/licensed/f_001.jpg',
                 'broll/licensed/meta.json', 'broll/listed/f_001.jpg', 'broll/listed/meta.json', 'broll/second/f_001.jpg', 'broll/second/meta.json',
                 'broll/declared/f_001.jpg', 'broll/declared/meta.json', 'broll/reel/f_001.jpg', 'broll/reel/meta.json', 'broll/clips.js',
                 'node_modules/puppeteer/cache/x.bin', 'tools/clean.py',
                 'glossary.json', 'qa.json', 'BRIEF.md']
        for rel in never:
            if rel.endswith('meta.json'):
                put(P, rel, text=json.dumps({'kind': 'still', 'frames': 1, 'fps': 30}))
            elif rel == 'media.jsonl':
                put(P, rel, text='\n'.join(json.dumps(r) for r in (
                    {'kind': 'footage', 'path': 'broll/licensed/', 'source': {'kind': 'third-party', 'third_party': 'stock'}, 'licence': {'name': 'Acme Library Licence'}},
                    {'kind': 'footage', 'path': 'broll/old/', 'source': {'kind': 'third-party', 'third_party': None}, 'licence': {'name': 'UNKNOWN'},
                     'vetting': {'shows': '', 'stands_for': '', 'legible_text': '', 'checked_by': '', 'date': ''}, 'people': {'status': 'unreviewed'}},
                    {'kind': 'footage', 'path': 'broll/old526/', 'source': {'kind': 'existing'}, 'licence': {'name': 'Own recording'}},
                    {'kind': 'footage', 'path': 'broll/declared/', 'format': 2, 'source': {'kind': 'recording'}, 'licence': {'name': 'Own recording'}})) + '\n')
            elif rel == 'broll/clips.js':
                put(P, rel, text='window.CLIPS = {"nb": {}, "listed": {}};\n')
            elif rel == 'out/cuts/exec/cut.json':               # a cut-down is written beside the film; this folder holds its record
                put(P, rel, text=json.dumps({'cut': 'exec', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'output': 'out/Acme_Monday_Film_exec_DRAFT_v1.mp4'}))
            elif rel == 'out/takes.jsonl':
                put(P, rel, text=''.join(json.dumps({'take': n, 'when': '2026-01-0%dT09:00:00' % n, 'scene_md5': 'abc', 'wall_s': 60.0, 'frames': 1171, 'workers': 3,
                                                     'gl': 'software', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'gates': None}) + '\n' for n in (1, 2, 3)) + 'not json\n')
            else:
                put(P, rel, 3000)
        for n in (1, 2, 3):
            put(P, '.history/takes/%03d/out/Acme_Monday_Film_DRAFT_v%d.mp4' % (n, n), 7000)
            put(P, '.history/takes/%03d/take.json' % n, text='{}')
        put(P, 'out/Acme_Monday_Film_DRAFT_v1.mp4', 9000); put(P, 'out/Acme_Monday_Film_DRAFT_v2.mp4', 9000)
        h0 = tree(P)
        R = scan(P, now=now)
        got = {k: paths(R, k) for k, _ in CATEGORIES}
        t(all(got[k] == sorted(v) for k, v in must_go.items()), 'every category lists its leftovers: render, canary, taps, spans, QA scratch, caches, an unreferenced clip',
          {k: (got[k], sorted(v)) for k, v in must_go.items() if got[k] != sorted(v)})
        listed = set()
        for c in R['items']:
            listed |= {_rel(P, m) for m in c['members']}
        t(not (listed & set(never)) and tree(P) == h0, 'none of %d files that must stay is listed (sources, narration, the silent render, sound, the film and its exports, captions, claims, '
          'ledger, goldens, approvals, people sheets, reports, a beat frame in out/taps, hand-placed footage, licensed footage, a clip in use, a clip of a second clip list, '
          'a clip named in a clip list that also holds a note), and a scan changes nothing' % len(never), sorted(listed & set(never)))
        t(got['takes'] == [] and got['drafts'] == [] and any('2 older takes and 2 older drafts' in n and 'stay until the plan is signed off' in n for n in R['notes'])
          and any('broll/listed is no longer in clips.json but broll/clips.js still lists it' in n for n in R['notes']),
          'before the sign-off no take and no draft is listed, and the list says why; a clip that broll/clips.js still lists waits for the next extraction', R['notes'])
        c0 = next(c for c in R['items'] if c['path'] == 'out/canary/')
        t(c0['bytes'] == 6000 and c0['files'] == 3 and 259100 < c0['age_s'] < 259300 and 'canary' in c0['why'] and 'build_film.py' in c0['back'],
          'an item carries its path, size, file count, age, the reason it is safe and how it comes back')

        # ---- the safety rules
        put(P, 'out/seg_film.part1.mp4', 5000)
        put(P, 'out/canary/step_13.00.png', 2000, when=YOUNG)
        R = scan(P, now=now)
        t('out/canary/' not in paths(R) and paths(R, 'render') == [] and paths(R, 'spans') == ['out/spans/'] and any('1 item changed in the last ten minutes' in n for n in R['notes'])
          and any('7 render leftovers' in n and 'out/canary/step_13.00.png changed 2 min ago, so a build may be at work' in n for n in R['notes']),
          'age: a canary folder with a two-minute-old frame is not listed; and while anything under out/ is that fresh, no render leftover is listed either '
          '(a build may be running), though older scratch still is', R['notes'])
        os.utime(os.path.join(P, 'out', 'canary', 'step_13.00.png'), (OLD, OLD))
        t(len(paths(scan(P, now=now), 'render')) == 7, 'ten minutes after the last change under out/, the render leftovers are listed again')
        t(paths(scan(P, older_than=parse_age('7d'), now=now)) == [] and len(paths(scan(P, older_than=parse_age('2d'), now=now))) == len(paths(scan(P, now=now))),
          '--older-than 7d hides what is three days old; --older-than 2d does not')
        if os.name == 'nt':
            with open(os.path.join(P, 'out', 'seg_film.part1.mp4'), 'ab') as fh:
                held = scan(P, now=now)
                t(in_use(fh.name) and 'out/seg_film.part1.mp4' not in paths(held) and any('in use by another program' in n for n in held['notes']),
                  'in use: a part file that a program holds open is not listed')
            t(not in_use(os.path.join(P, 'out', 'seg_film.part1.mp4')) and not in_use(os.path.join(P, 'no_such_file')), 'in use: a closed file and a missing file are not')
        else:
            print('  note  the open-file test is asked from Windows only; on this system the age rule is the guard')
        put(P, KEEP_FILE, text='# the reviewer still wants the intro span\nout/spans/intro*\n.history/takes/002\n')
        R = scan(P, keep=['out/canary'], now=now)
        span = next(c for c in R['items'] if c['category'] == 'spans')
        t('out/canary/' not in paths(R) and [os.path.basename(m) for m in span['members']] == ['close_30-39.mp4'] and span['bytes'] == 2000
          and any('kept by clean_keep.txt or --keep' in n for n in R['notes']), 'keep list: --keep protects a whole folder; a pattern in clean_keep.txt protects one file inside a listed folder', R['notes'])
        try:
            import _winapi
            _winapi.CreateJunction(os.path.join(P, 'music'), os.path.join(P, 'out', 'canary', 'linked'))
            linked = True
        except Exception:
            try:
                os.symlink(os.path.join(P, 'music'), os.path.join(P, 'out', 'canary', 'linked'), target_is_directory=True)
                linked = True
            except (OSError, NotImplementedError, AttributeError):
                linked = False
        if linked:
            R = scan(P, now=now)
            t('out/canary/' not in paths(R) and any('out/canary holds a link to another folder and is left alone' in n for n in R['notes']) and os.path.isfile(os.path.join(P, 'music', 'bed.mp3')),
              'links: a folder that holds a link or a junction is left alone, and the link is not followed', R['notes'])
            os.rmdir(os.path.join(P, 'out', 'canary', 'linked')) if os.name == 'nt' else os.unlink(os.path.join(P, 'out', 'canary', 'linked'))
        else:
            print('  note  this account cannot make a link or a junction - the link test is skipped')
        t(all(protected(p) for p in ('out/seg_film.mp4', 'vo/film_hook.mp3', 'out/Film.srt', 'golden/a.jpg', 'out/review/approvals.json', 'media.jsonl', 'out/master_film.wav', 'LICENSE.txt'))
          and not any(protected(p) for p in ('out/seg_film.part0.mp4', 'out/canary/cold1_1.png', 'out/leak_ocr_cache.json', '.history/takes/001/take.json', 'broll/old/f_001.jpg')),
          'the never-delete patterns hold the silent render and let its part files go')

        # ---- after the sign-off: older takes and drafts
        with open(os.path.join(P, 'STORYBOARD.md'), 'a', encoding='utf-8') as fh:
            fh.write('- signed off by: Reviewer\n- signed off date: 2026-01-04\n')
        R = scan(P, now=now)
        once = [c for c in R['items'] if c['category'] in EXPLICIT]
        t(paths(R, 'takes') == ['.history/takes/001/'] and paths(R, 'drafts') == ['out/Acme_Monday_Film_DRAFT_v1.mp4', 'out/Acme_Monday_Film_DRAFT_v2.mp4']
          and all('does not come back' in c['back'] and '--include %s' % c['category'] in c['back'] for c in once),
          'signed off: takes and drafts older than the newest are listed (take 002 is on the keep list, the current draft v3 never goes), and each says it does not come back',
          (paths(R, 'takes'), paths(R, 'drafts')))
        t(all(c['explicit'] and c['waits'] for c in once) and not any(c['explicit'] or c['waits'] for c in R['items'] if c['category'] not in EXPLICIT)
          and R['explicit_bytes'] == sum(c['bytes'] for c in once) == 7002 + 18000 and R['bytes'] == sum(c['bytes'] for c in R['items'] if c['category'] not in EXPLICIT)
          and 'cannot be made again (--delete leaves them; --delete --include takes,drafts deletes them too)' in listing(R),
          'what cannot be made again is listed apart: it is not counted in what --delete frees, and the list says how it goes')
        named = scan(P, now=now, include=['drafts'])
        t([c['path'] for c in named['items'] if c['waits']] == ['.history/takes/001/'] and named['bytes'] == R['bytes'] + 18000 and parse_include(['drafts,takes', 'Takes']) == ['drafts', 'takes'],
          '--include drafts names the older drafts for deletion and leaves the older takes waiting')
        t(paths(scan(P, takes=3, now=now), 'takes') == [] and paths(scan(P, takes=3, now=now), 'drafts') == [] and paths(scan(P, takes=2, now=now), 'takes') == ['.history/takes/001/']
          and paths(scan(P, takes=2, now=now), 'drafts') == ['out/Acme_Monday_Film_DRAFT_v1.mp4'], '--takes N keeps the newest N')
        t(paths(scan(P, takes=0, now=now), 'drafts') == ['out/Acme_Monday_Film_DRAFT_v1.mp4', 'out/Acme_Monday_Film_DRAFT_v2.mp4'],
          'a cut-down written beside the film (out/cuts/<name>/cut.json names it) is a current film: its draft name is never listed, even with --takes 0',
          paths(scan(P, takes=0, now=now), 'drafts'))
        os.remove(os.path.join(P, KEEP_FILE))
        forms = ['out/spans/intro*', './out/spans/intro*', '/out/spans/intro*', 'out\\spans\\intro*', 'OUT/Spans/INTRO*', os.path.join(P, 'out', 'spans', 'intro_0-12.mp4')]
        pats = load_keep(P, forms + ['.', P + os.sep, '../spans', 'spans/intro*', '  ', '/'])
        span = [os.path.basename(m) for c in scan(P, keep=['./out/spans/intro*'], now=now)['items'] if c['category'] == 'spans' for m in c['members']]
        t(pats[:4] == ['out/spans/intro*'] * 4 and pats[5] == 'out/spans/intro_0-12.mp4' and pats[6:] == ['*', '*', '../spans', 'spans/intro*']
          and all(kept_by('out/spans/intro_0-12.mp4', [p]) for p in pats[:8]) and not kept_by('out/spans/intro_0-12.mp4', pats[8:])
          and span == ['close_30-39.mp4'] and paths(scan(P, keep=['.'], now=now)) == [],
          'keep list: a line protects the same file written plainly, with ./ or / in front, with backslashes, in capitals or as its full path; "." or the project\'s own '
          'path keeps everything; a line that names nothing in the project protects nothing', (pats, span))

        # ---- a film with a language variant: the variant's current film stays, whatever --takes says
        V = os.path.join(td, 'variant')
        put(V, 'film.json', text=json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film_DRAFT_v3.mp4',
                                              'variants': [{'lang': 'ja', 'script': 'vo_script_ja.py', 'output': 'out/Acme_Monday_JA_DRAFT_v3.mp4'}, 'a note', {'lang': 'de'}]}))
        put(V, 'STORYBOARD.md', text='## Locked\n- signed off by: Reviewer\n')
        for rel in ('out/Acme_Monday_Film_DRAFT_v2.mp4', 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'out/Acme_Monday_JA_DRAFT_v2.mp4', 'out/Acme_Monday_JA_DRAFT_v3.mp4',
                    'out/Acme_Monday_JA_DRAFT_v3.srt', 'out/Acme_Monday_JA_DRAFT_v3_linkedin.mp4'):
            put(V, rel, 4000)
        t(paths(scan(V, now=now)) == paths(scan(V, takes=0, now=now)) == ['out/Acme_Monday_Film_DRAFT_v2.mp4', 'out/Acme_Monday_JA_DRAFT_v2.mp4'],
          'a language variant (film.json "variants"): its older draft is listed with the film\'s; its current film, captions and exports never are, even with --takes 0',
          (paths(scan(V, now=now)), paths(scan(V, takes=0, now=now))))

        # ---- a take the keep list holds a file of is not marked as removed; a ledger line of another shape is passed over
        K = os.path.join(td, 'kept take')
        put(K, 'film.json', text=json.dumps({'name': 'film'})); put(K, 'STORYBOARD.md', text='## Locked\n- signed off by: Reviewer\n')
        put(K, 'out/takes.jsonl', text='{"take": [1], "frames": 10}\n{"take": 1, "frames": 10}\n{"take": 2, "frames": 10}\n{"take": 3, "frames": 10}\n')
        for n in (1, 2, 3):
            put(K, '.history/takes/%03d/take.json' % n, text='{}'); put(K, '.history/takes/%03d/out/film.mp4' % n, 5000)
        hk = tree(K)
        d0 = delete(scan(K, keep=['.history/takes/002/take.json'], now=now))
        t(not d0['removed'] and len(d0['kept_back']) == 2 and tree(K) == hk and not os.path.exists(os.path.join(K, 'out', 'clean_log.jsonl')),
          'a deletion that does not name the category leaves every older take where it is, and writes no log')
        dk = delete(scan(K, keep=['.history/takes/002/take.json'], now=now, include=['takes']))
        with open(os.path.join(K, 'out', 'takes.jsonl'), encoding='utf-8') as fh:
            marks = [(r.get('take'), 'removed' in r) for r in (json.loads(ln) for ln in fh if ln.strip())]
        t(not dk['failed'] and marks == [([1], False), (1, True), (2, False), (3, False)] and os.path.isfile(os.path.join(K, '.history', 'takes', '002', 'take.json'))
          and not os.path.exists(os.path.join(K, '.history', 'takes', '001')) and not os.path.exists(os.path.join(K, '.history', 'takes', '002', 'out', 'film.mp4')),
          'the take ledger: a take that is wholly deleted is marked removed; a take the keep list holds a file of is not; a line of another shape is passed over', (dk['failed'], marks))

        # ---- the command line: a dry run, then --delete with its log
        h1 = tree(P)
        rc, out = cli('--project', P)
        t(rc == 0 and tree(P) == h1 and 'dry run: nothing is deleted' in out and 'Nothing was deleted: run again with --delete' in out
          and 'render leftovers: left by a render or a build that did not finish' in out and 'out/canary/ (4 files)' in out, 'the default run lists and deletes nothing', out)
        rc, out = cli('--project', P, '--json')
        doc = json.loads(out)
        t(rc == 0 and doc['dry_run'] is True and tree(P) == h1 and {'category', 'path', 'bytes', 'files', 'age_s', 'why', 'back', 'outside', 'explicit', 'waits'} <= set(doc['items'][0])
          and doc['bytes'] == sum(i['bytes'] for i in doc['items'] if not i['waits']) and doc['explicit_bytes'] == sum(i['bytes'] for i in doc['items'] if i['waits']) > 0,
          '--json gives the same list with the same fields, and says which items wait for --include')
        before = scan(P, now=now)
        rebuilt = [c for c in before['items'] if not c['waits']]
        once = [m for c in before['items'] if c['waits'] for m in c['members']]
        rc, out = cli('--project', P, '--delete')
        left = [rel for rel in never if not os.path.isfile(os.path.join(P, rel.replace('/', os.sep)))]
        gone = [m for c in rebuilt for m in c['members'] if os.path.exists(m)]
        t(rc == 0 and not left and not gone and 'deleted %d items' % len(rebuilt) in out and os.path.isdir(os.path.join(P, 'out', 'canary')) and not os.listdir(os.path.join(P, 'out', 'canary'))
          and not os.path.exists(os.path.join(P, 'broll', 'old')),
          '--delete removes what was listed and can be made again: every file that must stay is still there, emptied work folders stay for the next run, the clip folder is gone',
          (left, gone, out))
        t(len(once) == 6 and all(os.path.isfile(m) for m in once) and before['explicit_bytes'] == 2 * 7002 + 18000
          and '4 items (%s) cannot be made again and were not deleted: --delete --include takes,drafts deletes them' % size_text(before['explicit_bytes']) in out,
          '--delete alone never removes what cannot be made again: the two older takes and the two older drafts are still there, and the output says how they go', out)
        log = [json.loads(ln) for ln in open(os.path.join(P, 'out', 'clean_log.jsonl'), encoding='utf-8')]
        t(len(log) == 1 and log[0]['freed_bytes'] == before['bytes'] and len(log[0]['removed']) == len(rebuilt) and not any(r['category'] in EXPLICIT for r in log[0]['removed']),
          'the log holds the run, and no take or draft is in it', log)
        rc, out = cli('--project', P, '--delete', '--include', 'drafts')
        t(rc == 0 and 'deleted 2 items' in out and not os.path.exists(os.path.join(P, 'out', 'Acme_Monday_Film_DRAFT_v1.mp4')) and not os.path.exists(os.path.join(P, 'out', 'Acme_Monday_Film_DRAFT_v2.mp4'))
          and os.path.isfile(os.path.join(P, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')) and os.path.isfile(os.path.join(P, 'out', 'Acme_Monday_Film_exec_DRAFT_v1.mp4'))
          and os.path.isdir(os.path.join(P, '.history', 'takes', '001')) and '--delete --include takes deletes them' in out,
          '--delete --include drafts removes the older drafts and nothing else: the current film, the cut-down and the older takes stay', out)
        rc, out = cli('--project', P, '--delete', '--include', 'takes')
        takes_txt = open(os.path.join(P, 'out', 'takes.jsonl'), encoding='utf-8').read()
        recs = [json.loads(ln) for ln in takes_txt.split('\n') if ln.startswith('{')]
        t(rc == 0 and not os.path.exists(os.path.join(P, '.history', 'takes', '001')) and not os.path.exists(os.path.join(P, '.history', 'takes', '002'))
          and os.path.isfile(os.path.join(P, '.history', 'takes', '003', 'take.json')) and recs[0].get('removed', {}).get('bytes') == 7002
          and recs[1].get('removed', {}).get('by') == 'tools/clean.py' and 'removed' not in recs[2] and takes_txt.endswith('not json\n') and [r['take'] for r in recs] == [1, 2, 3],
          '--delete --include takes removes the two older takes; they are marked removed in the take ledger, take 3 and the line that is not a record are untouched', (out, takes_txt))
        rc, out = cli('--project', P, '--delete')
        t(rc == 0 and 'nothing to delete' not in out and 'deleted 0 items' in out and len(open(os.path.join(P, 'out', 'clean_log.jsonl')).read().splitlines()) == 3, 'another --delete finds nothing and logs nothing', out)
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        try:
            import takes as TK
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rows = TK.read(P); tb = TK.table(rows); nxt = TK.record(P, 10.0, 100, 3, 'software', 'x', 'out/Acme_Monday_Film_DRAFT_v3.mp4', when='2026-01-05T09:00:00')
            t(len(rows) == 3 and 'take' in tb and nxt['take'] == 4, 'tools/takes.py still reads the ledger, prints its table and numbers the next take')
        except ImportError:
            print('  note  tools/takes.py is not beside this file - its reading of the marked ledger is not checked')
        try:
            import deliver as DV
            t(DRAFT_FILE_RE.pattern.lower().startswith(DV.DRAFT_RE.pattern.lower().rstrip('$')), 'a draft is named as tools/deliver.py names it')
        except ImportError:
            print('  note  tools/deliver.py is not beside this file - the draft name is not compared')

        # ---- a deletion that fails says so
        put(P, 'out/seg_film.part0.mp4', 5000)
        R = scan(P, now=now + 3600)                             # an hour later: the log and the take ledger were written a moment ago
        real_remove = os.remove
        try:
            os.remove = lambda p: (_ for _ in ()).throw(PermissionError(13, 'Permission denied'))
            done = delete(R)
        finally:
            os.remove = real_remove
        t(len(done['failed']) == 1 and 'Permission denied' in done['failed'][0]['error'] and not done['removed'] and os.path.isfile(os.path.join(P, 'out', 'seg_film.part0.mp4')),
          'a file that cannot be deleted is reported as failed and stays')
        R = scan(P, now=now + 3600)
        os.remove(os.path.join(P, 'out', 'seg_film.part0.mp4'))
        done = delete(R)
        t(not done['failed'] and not done['removed'], 'a listed file that is gone by the time of the deletion is not a failure')

        # ---- outside the project: listed with --global, deleted only with the confirmation
        T = os.path.join(td, 'systemp')
        for rel, when in (('puppeteer_dev_chrome_profile-AbC123/Default/Cache/data_1', OLD), ('puppeteer_dev_chrome_profile-live99/Default/History', YOUNG),
                          ('fde_export_k2j9/vertical_pre.mp4', OLD), ('chrome-recorder-profile/Default/Login Data', OLD), ('pip-unpack-zz/x.whl', OLD), ('fde_notes.txt', OLD)):
            put(T, rel, 4000, when=when)
        R = scan(P, with_global=True, temp_root=T, now=now)
        outside = [c for c in R['items'] if c['outside']]
        t(sorted(os.path.basename(c['abs']) for c in outside) == ['fde_export_k2j9', 'puppeteer_dev_chrome_profile-AbC123'] and R['outside_bytes'] == 8000 and not [c for c in scan(P, now=now)['items'] if c['outside']],
          '--global lists the renderer\'s old browser profile and the export tool\'s work folder; a recent profile, another program\'s profile and other temp files are not; without --global nothing outside is read')
        d1 = delete(R)
        t(len(d1['waiting']) == 2 and all(os.path.isdir(c['abs']) for c in outside), '--delete without --confirm-outside leaves everything outside the project where it is')
        R = scan(P, with_global=True, temp_root=T, now=now)
        d2 = delete(R, confirm_outside=5)
        d3 = delete(scan(P, with_global=True, temp_root=T, now=now), confirm_outside=2)
        t(len(d2['waiting']) == 2 and not d3['waiting'] and not os.path.exists(os.path.join(T, 'fde_export_k2j9')) and not os.path.exists(os.path.join(T, 'puppeteer_dev_chrome_profile-AbC123'))
          and os.path.isfile(os.path.join(T, 'chrome-recorder-profile', 'Default', 'Login Data')) and os.path.isfile(os.path.join(T, 'puppeteer_dev_chrome_profile-live99', 'Default', 'History')),
          'a wrong count deletes nothing outside; the right count deletes the two listed folders and nothing else')
        t(cli('--project', P, '--confirm-outside', '2')[0] == 2 and cli('--project', os.path.join(td, 'nowhere'))[0] == 2 and cli('--project', P, '--older-than', 'soon')[0] == 2
          and cli('--project', P, '--estimate', '--delete')[0] == 2, 'usage: --confirm-outside without --delete --global, a folder with no film.json, a bad age, --estimate with --delete')
        t(cli('--project', P, '--include', 'drafts')[0] == 2 and cli('--project', P, '--delete', '--include', 'clips')[0] == 2,
          'usage: --include without --delete, and --include with a category that can be made again')

        # ---- a project that has nothing to give back (5.2.6 style): nothing listed, nothing written
        Z = os.path.join(td, 'legacy')
        for rel in ('film.json', 'qa.json', 'recording.mp4', 'vo/film_phases.json', 'out/Acme_Monday_Film.mp4', 'out/seg_film.mp4', 'out/master_film.wav', 'out/timeline.json',
                    'out/qa_report.json', 'scenes/film.html', 'broll/nb/page.jpg'):
            put(Z, rel, text=json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film.mp4'}) if rel == 'film.json' else None)
        hz = tree(Z)
        rc, out = cli('--project', Z, '--delete')
        t(rc == 0 and 'deleted 0 items' in out and tree(Z) == hz and not os.path.exists(os.path.join(Z, 'out', 'clean_log.jsonl')), 'a project with no leftovers: --delete removes nothing and writes no log', out)

        # ---- the estimate
        E0 = estimate(Z, free={'project': 50 << 30})
        t(E0['ok'] and E0['estimated'] is False and 'not estimated' in E0['summary'], 'estimate: no narration timing and no cap -> not estimated, and that is not a failure')
        Q = os.path.join(td, 'budget')
        put(Q, 'film.json', text=json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film.mp4', 'fps': 30, 'sfx': {'auto': True}, 'exports': []}))
        put(Q, 'vo/film_phases.json', text=json.dumps({'total': 35.418}))
        E1 = estimate(Q, free={'project': 50 << 30})
        P1 = {p['what']: p['bytes'] for p in E1['parts']}
        t(E1['frames'] == 1171 and not E1['measured'] and P1['picture'] == 3 * 1171 * DEFAULT_BPF and abs(P1['sound'] - 5 * 288000 * 39.018) < 10 and E1['level'] == 'ok'
          and E1['need'] == sum(P1.values()), 'estimate: 35.418 s of narration + 3.6 s = 1171 frames; with no take measured the default of 64 kB a frame; five WAV files', E1)
        put(Q, 'out/takes.jsonl', text=json.dumps({'take': 1, 'frames': 1171, 'film': 'out/Acme_Monday_Film.mp4'}) + '\n')
        put(Q, 'out/seg_film.mp4', 7949033); put(Q, 'out/Acme_Monday_Film.mp4', 7324676)
        for w in ('raw', 'mix', 'master', 'stem_vo', 'sfx'):
            put(Q, 'out/%s_film.wav' % w, 11237184)
        E2 = estimate(Q, free={'project': 50 << 30})
        P2 = {p['what']: p['bytes'] for p in E2['parts']}
        t(E2['measured'] and E2['bytes_per_frame'] == 6788 and abs(P2['picture'] - 3 * 7949033) < 4000 and abs(E2['overwritten'] - (7949033 + 7324676 + 5 * 11237184)) < 4000
          and abs(E2['need'] - (7949033 + CANARY_BYTES)) < 700000, 'estimate: measured on the last take (6788 bytes a frame); a rebuild needs the third picture copy and the canary frames, '
          'because it writes over the render, the film and the sound it already has', (E2['bytes_per_frame'], E2['overwritten'], E2['need']))
        put(Q, 'out/canary/cold1_1.png', 3 << 20)
        short = estimate(Q, free={'project': 300 << 20})
        roomy = estimate(Q, free={'project': 700 << 20})
        t(short['level'] == 'fail' and not short['ok'] and 'SHORT by' in short['summary'] and 'python tools/clean.py --delete frees 3.0 MB now' in short['hint'] and roomy['level'] == 'ok',
          'estimate: 300 MB free is short for a need of about 69 MB plus the 512 MB margin, and the message names what clean.py frees; 700 MB is enough', short['summary'])
        os.remove(os.path.join(Q, 'out', 'takes.jsonl'))
        for f in os.listdir(os.path.join(Q, 'out')):
            if f.endswith(('.wav', '.mp4')):
                os.remove(os.path.join(Q, 'out', f))
        put(Q, 'film.json', text=json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film.mp4', 'fps': 30, 'exports': ['linkedin', 'share_pack']}))
        put(Q, 'vo/film_phases.json', text=json.dumps({'total': 296.4}))
        unk = estimate(Q, free={'project': 2500 << 20}, temp=os.path.join(Q, 'out'))
        low = estimate(Q, free={'project': 600 << 20}, temp=os.path.join(Q, 'out'))
        t(unk['level'] == 'warn' and unk['ok'] and 'may be short' in unk['summary'] and 'default frame size' in unk['summary'] and low['level'] == 'fail'
          and any('the exports need' in x for x in unk['lean']), 'estimate: a five-minute film with no take measured warns where the default frame size does not fit, '
          'and fails only where even a still interface would not fit; the exports are named as a way to make room', (unk['summary'], low['summary']))
        rc, out = cli('--project', Q, '--estimate')
        t(rc in (0, 1) and 'disk budget' in out and '9000 frames' in out and 'picture' in out, 'the command prints the budget', out)
        rc, out = cli('--project', Q, '--estimate', '--json')
        t(json.loads(out)['frames'] == 9000, '--estimate --json gives the same as a document')
        O = os.path.join(td, 'odd values')
        put(O, 'film.json', text='{"name": "film", "fps": 30, "max_length_s": 60}')
        put(O, 'clips.json', text='[{"name": "nb", "kind": "page", "band": [0, 0, 100, 100], "layers": [1, 2]}, '
                                  '{"name": "x", "kind": "seq", "crop": [0, 0, 1920, 1080], "t0": 0, "t1": Infinity}, "a note"]')
        put(O, 'out/takes.jsonl', text='{"take": "one", "frames": 100, "film": 5}\n')
        Eo = estimate(O, free={'project': 50 << 30})
        put(O, 'film.json', text='{"name": "film", "max_length_s": Infinity}')
        t(Eo['estimated'] and not Eo['measured'] and abs({p['what']: p['bytes'] for p in Eo['parts']}['clips'] - 2 * 1920 * 1080 * JPEG_BPP) <= 1
          and not estimate(O, free={'project': 50 << 30})['estimated'],
          'estimate: a clip entry that cannot be read counts as one full frame, a take record of another shape is passed over, and a length that is not a finite number is no length')

        src = open(os.path.abspath(__file__), encoding='utf-8').read()
        mods = {part.strip().split(' ')[0].split('.')[0] for m in re.finditer(r'^[ \t]*(?:import|from)[ \t]+([^\n]+)', src, re.M) for part in m.group(1).split(' import ')[0].split(',')}
        t(mods and not mods & {'socket', 'urllib', 'http', 'requests', 'subprocess', 'asyncio'}, 'this file starts no program and opens no connection')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('\nclean.py selftest: %s  (%.1f s)' % ('PASS' if ok[0] else 'FAIL', time.time() - t0))
    return 0 if ok[0] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if hasattr(sys.stderr, 'reconfigure'):
        sys.stderr.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
