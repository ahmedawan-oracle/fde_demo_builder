# -*- coding: utf-8 -*-
"""deliver.py — a film is a draft until its owner approves it; then ONE copy moves to the delivery folder (v5.3, release area).

    python tools/deliver.py draft  [--project DIR] [--next] [--write]      the draft output name for this version
    python tools/deliver.py --approved-by "<the owner's words>" [--project DIR] [--film PATH] [--dir DIR] [--title T]
                            [--supersede] [--also DIR ...] [--dry]         move the approved film to the delivery folder
    python tools/deliver.py status [--project DIR]                         what is a draft, what was delivered, which copies exist
    python tools/deliver.py --selftest
    exit 0 done · 1 refused (the reason is printed) · 2 usage
    --project names the film's folder or a folder inside it (its out/). A --project that is not a folder is refused,
    exit 2: a mistyped path is never looked up in the folders above it, where it would find another film.

CONFIGURED BY film.json (a project with no "delivery" block keeps its own output name and is not touched):
    "delivery": {"dir": "../deliveries", "title": "Acme Monday Film"}      the one folder, and the clean title: no version,
                                                                            no DRAFT ("{v}" in the title becomes the version)
    "status": "draft" | "approved"                                         absent = draft; read trimmed and without regard to
                                                                            capitals, so "Approved" is approved here, in the
                                                                            build and in the scene's data alike
    "labels": {"draft": true}                                              the scene draws a Draft mark while the status is not
                                                                            approved; a film rendered that way is not delivered

DRAFT. While the status is draft, the film's file is  out/<Title>_DRAFT_v<N>.mp4  (the title with underscores).
N is STORYBOARD.md's `version`; without a storyboard it is the highest draft already in out/, or 1. `draft --write`
sets film.json "output" to that name, so the build, QA and export all work on the draft. `draft --next` takes the
next number for a new round. A draft is sent for review from out/; it is never copied into the delivery folder.

DELIVER. `--approved-by` carries the owner's own words of approval, quoted as given. The tool then
    0. refuses a span or a review patch (tools/span.py): review material is never delivered. Refuses a film whose picture
       carries the Draft mark. The scene draws the mark while film.json says "labels": {"draft": true} and "status" is
       not "approved", and the build records whether a picture has it: with every take (out/takes.jsonl "draft_mark",
       tools/takes.py; a build with --skip-render keeps the value of the picture it reuses) and, the moment a render
       ends, in the receipt beside the picture (out/seg_<name>.render.json). A film whose newest take says the mark
       was drawn is refused whatever film.json says now, and so is a cut-down made from it: a status changed by hand
       does not take the mark out of the picture, and neither does a later take that records nothing about it (a
       picture rendered outside the build); a new render does. When a build stopped before it wrote its take, the
       receipt of its render is the latest record: a film that no take says anything about, and one whose picture
       was rendered again with the mark after the take that said no mark, are refused. While film.json still asks
       for the mark the film is not delivered, whatever is on record. With no record at all (a film rendered before
       the build kept one) film.json alone decides. The tool reads the record; it does not look at the frames. The
       order is: review the draft with the mark, get the approval, set "status": "approved" in film.json, render and
       check the film once more (python build_film.py, not --skip-render: the mark is then not drawn), deliver;
    1. refuses while a gate fails: out/qa_report.json must be for this film, not older than it, a full-profile run, with
       no failing gate. A cut-down (--film <a file tools/cutdown.py built>) is let through on its own checks, which
       are run again at that moment;
    2. for a public film, refuses unless the release check on file is about this exact file (same sha256) and its "fix
       first" part is empty (tools/release_check.py writes out/release_check.json for the film and
       out/cuts/<name>/release_check.json for a cut-down);
    3. MOVES the film and its captions (.srt, .vtt, .ass) to <dir>/<title>.<ext>: a rename on the same volume; on another
       volume the bytes are copied to a .part file, the sha256 is compared, and only then is the source removed. It is
       never left in two places. A caption file that will not move stays beside the draft and is named in the notes;
       the film is delivered all the same. The poster frames tools/poster.py wrote beside the draft
       (<draft>_poster_<W>x<H>.png or .jpg) move with it as "<title> poster <W>x<H>.<ext>";
    4. verifies the sha256 of the delivered file against the draft's;
    5. appends the approval to <dir>/DELIVERY.md: the file, its sha256, the words of approval, the date, the QA and
       release-check state, every camera push the owner allowed on a locked film with its reason (shots.js
       `allow_push`, read from out/camera_curves.json), the section "What is real, rebuilt and synthetic"
       (tools/export.py; its sentence about a draft tag is left out, a delivered film being no draft, and when
       film.json asks for the mark and no take records whether the picture carries it, the notes say that instead),
       the standing preferences in effect (tools/prefs.py, when any were applied), the section
       "Sound" (audio/sound_sheet.py, when the project has that tool), and every other copy;
    6. records the delivery in out/delivery.json and sets film.json "status": "approved" when the delivered file is
       the film itself (film.json "output"; without that key, the draft name or out/<name>.mp4). Delivering a
       cut-down or any other file leaves "status" as it is: the long film may still be a draft. A cut-down is
       delivered under its own title (the title in its list, else the film's delivery title and the cut's name);
    7. lists every other copy of the deliverable it can find (same bytes: out/, .history/, the delivery folder, --also
       folders), the drafts left in out/, and the exports made from the draft. It lists; it deletes nothing. A copy
       in the project or in the delivery folder is named from there. A copy in an --also folder is named
       "<name of that folder>/<path inside it>" and marked as lying in such a folder, in DELIVERY.md and in the
       record ("copies_in_also_folders"); "~/<path>" when the --also folder is the home folder or lies above it. Its
       whole path holds the user's name and is printed on the console only.
A file of the same title already in the folder refuses the delivery. `--supersede` moves the older one, with its
captions, into "<dir>/Older versions (superseded <date>)/" first; when the new film then will not move (a player has it
open), the older one goes back under its title. Nothing is ever deleted.

A RUN THAT IS STOPPED (the keyboard, a crash, the power). What the notes only read is read before anything moves: the
other copies, the drafts and exports left in the project, the length, the sections. Then the delivery is written to
out/delivery.json as "pending": the file, its sha256, the words of approval, the date, the QA and release-check
sentences, what was moved aside. Then the film moves, the captions and posters follow, the record goes into
"deliveries", the status is set, the notes are written, and only then does "pending" leave the file. The same command,
run again, goes by what it finds:
    no film in out/, and the file of the pending record in the delivery folder (the same sha256): it says that an
        earlier run stopped and finishes that delivery from the record; the approval is written once;
    the draft and the delivered file both hold the bytes of the pending record (a move to another volume that stopped
        before the draft was removed): the checks run again, the draft is removed, the delivery is finished;
    no film in out/, and a file under the title that no record names: refused, with how to move it back so that the
        checks run on it. Such a file is never adopted;
    the film still in out/: an ordinary delivery.
`status` names a pending delivery. An out/delivery.json that is not a record (not JSON, or "deliveries" is not a list)
refuses a delivery before anything moves. One delivery can be pending at a time.

AFTER A DELIVERY film.json "output" still names the draft, which is no longer in out/. Exports and share packs are
made from the draft before it is delivered. The next round starts with `deliver.py draft --next --write`.
"""
import argparse, datetime, errno, hashlib, json, os, re, shutil, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
CAPTION_EXT = ('.srt', '.vtt', '.ass')
DRAFT_RE = re.compile(r'^(?P<stem>.+)_DRAFT_v(?P<n>\d+)$')
NOTES = 'DELIVERY.md'


class Refused(Exception):
    """A delivery that must not happen as things stand. The message is the reason, in one plain sentence."""


def _json(path, default=None):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def sha256_file(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''):
            h.update(b)
    return h.hexdigest()


def _rel(path, start):
    """`path` relative to `start` with forward slashes; the path itself when it is on another drive (no relative path exists)."""
    try:
        return os.path.relpath(path, start).replace('\\', '/')
    except ValueError:
        return str(path).replace('\\', '/')


def clean_title(title, version=None):
    """The delivered file's name without its extension: the title as people say it. Characters a file system refuses are
    dropped, "{v}" becomes the version, and a title that says DRAFT is refused."""
    t = str(title or '').replace('{v}', str(version) if version is not None else '').strip()
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', t)
    t = re.sub(r'\s+', ' ', t).strip(' .')
    if not t:
        raise Refused('film.json "delivery.title" is empty: the delivered file needs a title')
    if re.search(r'(?<![A-Za-z])draft(?![A-Za-z])', t, re.I):      # the word itself: "Overdraft Alerts" is a title, "Acme Film DRAFT" is not
        raise Refused('the delivery title "%s" says DRAFT: a delivered film carries its clean title' % t)
    return t


def draft_name(title, n):
    """<Title>_DRAFT_v<N>: the title with every run of other characters as one underscore (a "v{v}" in the title is left out)."""
    stem = re.sub(r'[^A-Za-z0-9]+', '_', re.sub(r'\s*\bv?\{v\}', '', str(title))).strip('_') or 'Film'
    return '%s_DRAFT_v%d' % (stem, int(n))


# The characters JavaScript's trim() removes, by code point: export_timeline.js trims the status with it, and this tool
# must read the same value. (Python's own strip() takes five more characters and leaves the byte order mark.)
JS_TRIM = ''.join(map(chr, (9, 10, 11, 12, 13, 32, 0xA0, 0x1680) + tuple(range(0x2000, 0x200B)) + (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))


def film_status(cfg):
    """film.json "status" as export_timeline.js hands it to the scene and as build_film.py reads it: trimmed and in
    lower case, so "Approved" and "approved" are one value in all three places. Absent or empty is "draft"."""
    return str((cfg.get('status') if isinstance(cfg, dict) else None) or 'draft').strip(JS_TRIM).lower()


def storyboard_version(project, cfg):
    text = ''
    try:
        with open(os.path.join(project, cfg.get('storyboard') or 'STORYBOARD.md'), encoding='utf-8', errors='replace') as f:
            text = f.read(4000)
    except OSError:
        return None
    m = re.match(r'^---\s*\n(.*?)\n---', text, re.S)
    v = re.search(r'^version:\s*(\d+)', m.group(1), re.M) if m else None
    return int(v.group(1)) if v else None


def plan(project, title=None, ddir=None, bump=False):
    """Everything the commands need to know about a project's delivery, or None when film.json has no "delivery" block
    and none is given: a 5.2.6 project keeps its own output name."""
    project = os.path.abspath(project)
    cfg = _json(os.path.join(project, 'film.json'))
    cfg = cfg if isinstance(cfg, dict) else {}                 # a film.json of another shape is read as an empty one
    d = cfg.get('delivery') if isinstance(cfg.get('delivery'), dict) else {}
    title, ddir = title or d.get('title'), ddir or d.get('dir')
    if not title or not ddir:
        return None
    stem = draft_name(title, 1)[:-len('_DRAFT_v1')]
    out = os.path.join(project, 'out')
    drafts = sorted(int(m.group('n')) for m in (DRAFT_RE.match(os.path.splitext(f)[0]) for f in (os.listdir(out) if os.path.isdir(out) else []) if f.lower().endswith('.mp4'))
                    if m and m.group('stem') == stem)
    record, record_problem = _record(project)                  # a record that cannot be read counts as empty here; a delivery is refused on it
    done = [x for x in (record or {}).get('deliveries', []) if isinstance(x, dict)]
    pending = (record or {}).get('pending') if isinstance((record or {}).get('pending'), dict) else None
    sbv = storyboard_version(project, cfg)
    cur = DRAFT_RE.match(os.path.splitext(os.path.basename(str(cfg.get('output') or '')))[0])
    cur_n = int(cur.group('n')) if cur and cur.group('stem') == stem else None
    highest = max(drafts + [int(x.get('version') or 0) for x in done] + [0])
    version = max(sbv or 0, cur_n or 0) or (drafts[-1] if drafts else 1)      # the storyboard's round, or a number taken by hand with --next
    if bump:
        version = max(highest, sbv or 0, cur_n or 0) + 1
    return {'project': project, 'cfg': cfg, 'title': title, 'dir': os.path.abspath(os.path.join(project, ddir)), 'dir_as_given': ddir,
            'status': film_status(cfg), 'version': version, 'drafts': drafts, 'delivered': done, 'pending': pending, 'record_problem': record_problem,
            'draft_output': 'out/%s.mp4' % draft_name(title, version), 'clean': clean_title(title, version),
            'destination': str(cfg.get('destination') or 'internal').lower()}


def draft_output(project, bump=False):
    """The output path a draft film carries: out/<Title>_DRAFT_v<N>.mp4. None when the project has no "delivery" block or
    the film is approved. build_film.py can call this to name its output; film.json "output" stays the one source."""
    p = plan(project, bump=bump)
    return None if p is None or p['status'] == 'approved' else p['draft_output']


def ensure_draft_output(project):
    """For build_film.py, before it reads film.json "output": when the film is a draft with a delivery block, make
    "output" the draft name of this version and return it. Otherwise return None and change nothing."""
    out = draft_output(project)
    if out is None:
        return None
    if (_json(os.path.join(os.path.abspath(project), 'film.json'), {}) or {}).get('output') != out:
        _write_cfg(os.path.abspath(project), {'output': out})
    return out


def _write_cfg(project, changes):
    """Set keys of film.json and write it back with the indent and the line endings it had."""
    path = os.path.join(project, 'film.json')
    with open(path, encoding='utf-8', newline='') as f:
        text = f.read()
    cfg = json.loads(text)
    cfg.update(changes)
    m = re.search(r'\n( +)"', text)
    with open(path, 'w', encoding='utf-8', newline='\r\n' if '\r\n' in text else '\n') as f:
        json.dump(cfg, f, indent=len(m.group(1)) if m else 1, ensure_ascii=False); f.write('\n')


# ----------------------------------------------------------------------------------------------- what stops a delivery
def _cutdown():
    """tools/cutdown.py, or None in a project without it (or with a copy that does not load)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import cutdown as CD
        return CD
    except Exception:
        return None


def cut_of(project, film):
    """(folder, record) of the cut-down whose output is `film`: out/cuts/<name>/ and its cut.json (tools/cutdown.py
    record_for). (None, None) for the film itself and for a project without that tool."""
    CD = _cutdown()
    if CD is None or not film or not hasattr(CD, 'record_for'):
        return None, None
    try:
        home, rec = CD.record_for(os.path.abspath(project), film)
    except Exception:
        return None, None
    return (home, rec) if isinstance(rec, dict) else (None, None)


def _takes():
    """tools/takes.py when it keeps the record of the Draft mark (film_mark), else None: a project without that tool, or
    with a copy from before the record existed, is judged by film.json alone."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import takes as TK
        return TK if hasattr(TK, 'film_mark') else None
    except Exception:
        return None


def mark_on_record(project, film, picture=None):
    """What is on record about the Draft mark in the picture of `film`, a file of the project: True when the newest
    take that built it says the scene drew the mark, False when it says the scene did not, None when there is no such
    record (the film was rendered before the build kept one). A later take that records nothing does not clear a mark
    an earlier take of the file recorded. `picture` is the rendered picture the film is made from, when the caller
    knows it. Its render receipt is the latest record when a build stopped before it wrote its take: a film that no
    take says anything about, and one whose picture was rendered again with the mark after the take that said no
    mark, are answered True (tools/takes.py film_mark)."""
    TK = _takes()
    if TK is None:
        return None
    try:
        try:
            return TK.film_mark(os.path.abspath(project), film, picture)[0]
        except TypeError:                                      # a copy of tools/takes.py that asks the takes only
            return TK.film_mark(os.path.abspath(project), film)[0]
    except Exception:                                          # a ledger that cannot be read is no record
        return None


def qa_state(project, film):
    """(ok, sentence). The gates decide: a delivery needs a QA report for this film, newer than it, full profile, nothing
    failing. A cut-down is let through on its own checks, run again now (tools/cutdown.py cut_state): qa_film.py
    cannot run on a cut, and a report on file can be older than a new render of the film."""
    CD = _cutdown()
    cut = None
    if CD is not None and hasattr(CD, 'cut_state'):
        try:
            cut = CD.cut_state(project, film)
        except Exception as e:                                 # a check that cannot run has not passed
            cut = (False, 'the cut-down could not be checked (%s)' % (str(e)[:120] or type(e).__name__)) if cut_of(project, film)[1] else None
    if cut is not None:
        return cut
    rp = os.path.join(project, 'out', 'qa_report.json')
    rep = _json(rp)
    rel = _rel(film, project)
    if not isinstance(rep, dict):
        return False, 'there is no QA report (out/qa_report.json): run `python qa_film.py` on this film first'
    if str(rep.get('film', '')).replace('\\', '/') != rel:
        return False, 'the QA report on file is for %s, not for %s: run `python qa_film.py` on this film' % (rep.get('film') or 'another file', rel)
    if os.path.getmtime(rp) + 2 < os.path.getmtime(film):
        return False, 'the QA report is older than the film: the gates ran on an earlier build, run `python qa_film.py` again'
    if rep.get('failed'):
        return False, '%d gate%s: %s' % (len(rep['failed']), ' fails' if len(rep['failed']) == 1 else 's fail', ', '.join(str(x) for x in rep['failed'][:10]))
    if rep.get('profile') not in (None, 'full'):
        return False, 'the QA report is a "%s" profile run, which leaves out the ledger, leak and sound gates: run `python qa_film.py` with the full profile' % rep.get('profile')
    n = len(rep.get('gates') or [])
    return True, '%d gate%s, full profile, report of %s' % (n, ' passes' if n == 1 else 's pass', datetime.datetime.fromtimestamp(os.path.getmtime(rp)).strftime('%Y-%m-%d %H:%M'))


def release_state(project, sha, destination, home=None, film=None):
    """(ok, sentence). A public film needs a release check of this exact file with nothing left to fix first. `home` is
    the folder that holds the record: out/ for the film, out/cuts/<name>/ for a cut-down, whose record the release
    check keeps apart so that it never replaces the film's. `film` names the file in the command the sentence gives."""
    doc = _json(os.path.join(home or os.path.join(project, 'out'), 'release_check.json'))
    cmd = '`python tools/release_check.py%s`' % ((' --film ' + film) if film else '')
    if not isinstance(doc, dict):
        return (destination != 'public'), ('no release check on file' + ('' if destination != 'public' else ': a public film needs one, run %s' % cmd))
    if doc.get('sha256') != sha:
        return (destination != 'public'), 'the release check on file is about another build of the film' + ('' if destination != 'public' else ': run %s on this one' % cmd)
    fix, own = len(doc.get('fix_first') or []), len(doc.get('owner') or [])
    dest = str(doc.get('destination') or '')
    line = 'release check of %s for %s %s film, same file: fix first %d, only the owner can confirm %d' % (
        doc.get('checked'), 'an' if dest[:1].lower() in ('a', 'e', 'i', 'o', 'u') else 'a', dest, fix, own)
    if destination == 'public':
        if doc.get('destination') != 'public':
            return False, 'the release check on file judged the film as %s, and it is being delivered as public: run `python tools/release_check.py` again' % doc.get('destination')
        if fix:
            return False, 'the release check has %d thing%s to fix first: %s' % (fix, '' if fix == 1 else 's', '; '.join('%s' % (i.get('topic')) for i in doc['fix_first'][:8]))
    return True, line


# ----------------------------------------------------------------------------------------------- moving, never copying
def move_verified(src, dst, sha):
    """Move one file and prove it arrived whole. Same volume: a rename, so there is never a second copy. Another volume:
    the bytes go to dst.part, the sha256 is compared, the part becomes dst, and only then is the source removed."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst):
        raise Refused('%s is already there' % dst)
    try:
        os.rename(src, dst)
    except OSError as e:
        if e.errno != errno.EXDEV and getattr(e, 'winerror', None) != 17:      # anything but "another volume": a locked or protected file
            raise Refused('%s could not be moved (%s). If a player or an editor has it open, close it and run again; nothing was moved'
                          % (os.path.basename(src), e.strerror or type(e).__name__))
        part = dst + '.part'
        shutil.copyfile(src, part)
        if sha256_file(part) != sha:
            os.remove(part)
            raise Refused('the copy of %s did not match its sha256; nothing was moved' % os.path.basename(src))
        os.replace(part, dst)
        try:
            os.remove(src)
        except OSError:
            pass                                               # still in use: it stays, and the copies report names it
    if sha256_file(dst) != sha:
        raise Refused('%s does not have the sha256 of the draft after the move: check the file before using it' % dst)


def find_copies(sha, size, roots, skip=()):
    """Every file under `roots` with the same bytes as the deliverable (same size first, then sha256), except `skip`."""
    skip = {os.path.normcase(os.path.abspath(s)) for s in skip}
    found, seen = [], set()
    for root in roots:
        if not root or not os.path.isdir(root):
            continue
        for r, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in ('node_modules', '.git', '__pycache__')]
            for f in files:
                p = os.path.join(r, f)
                key = os.path.normcase(os.path.abspath(p))
                if key in skip or key in seen:
                    continue
                seen.add(key)
                try:
                    if os.path.getsize(p) == size and sha256_file(p) == sha:
                        found.append(p)
                except OSError:
                    continue
    return found


def _honesty(p, level=3, drawn=None):
    """The section "What is real, rebuilt and synthetic" from tools/export.py, or one line saying why it is not there.
    `drawn` is what is on record about the Draft mark in the delivered picture (mark_on_record)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import export as EX
        L = None
        try:
            import ledger as LG
            cand = LG.ledger_for(p['project'])
            L = cand if cand.exists() else None
        except Exception:
            L = None
        cfg = p['cfg']
        labels = cfg.get('labels')
        asked = isinstance(labels, dict) and bool(labels.get('draft'))
        # A delivered film is not a draft, and one whose picture has the Draft mark on record is refused. The sentence of
        # tools/export.py about a draft tag is for a draft that goes out for review, so these notes leave it out and say
        # only what the record does not know.
        said = EX.labels_sentence(dict(cfg, labels=dict(labels, draft=False)) if asked else cfg)
        if asked and labels.get('draft') is True and drawn is None:
            said += ' A Draft mark is asked for while the film is a draft (film.json "labels"); no take records whether this picture carries it.'
        return EX.honesty_section(p['project'], cfg, L, level) + ['', said]
    except Exception as e:
        return ['#' * level + ' What is real, rebuilt and synthetic', '', 'Not written: tools/export.py did not load (%s).' % type(e).__name__]


def _prefs(p, level=3):
    """The table of standing preferences in effect or overridden in this project (tools/prefs.py), or nothing."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import prefs as PF
        lines = PF.delivery_lines(p['project'], level)
    except Exception:
        lines = []
    return ([''] + lines) if lines else []


def _sound(p, film, level=3):
    """The section "Sound" from audio/sound_sheet.py (v5.3) for the delivered file; nothing for a project without that tool."""
    d = os.path.join(p['project'], 'audio')
    if not os.path.exists(os.path.join(d, 'sound_sheet.py')):
        return []
    if d not in sys.path:
        sys.path.insert(0, d)
    try:
        import sound_sheet as SS
        return [''] + SS.delivery_lines(p['project'], film, level)
    except Exception as e:
        return ['', '#' * level + ' Sound', '', 'Not written: audio/sound_sheet.py could not be used (%s). Treat the sound as measured, not auditioned.' % type(e).__name__]


def allowed_pushes(project):
    """[(shot, reason)] for every camera push the owner allowed on a locked film: the shots of out/camera_curves.json
    that carry `allow_push` with a reason (lib/camera.js writes the key when film.json sets a camera policy). []
    for a film that is not locked (every push is allowed there, so the key says nothing), for one with no curves
    file and for one with no allowed push."""
    doc = _json(os.path.join(project, 'out', 'camera_curves.json'))
    out = []
    for sh in (doc.get('shots') or []) if isinstance(doc, dict) and doc.get('policy') == 'locked' else []:
        reason = sh.get('allow_push') if isinstance(sh, dict) else None
        if isinstance(reason, str) and reason.strip():
            out.append((str(sh.get('shot') or sh.get('clip') or '?'), ' '.join(reason.split())))
    return out


def own_film(project, cfg, src, draft=None):
    """Is `src` the film itself? film.json "output" names that file. A film.json with no "output" builds to
    out/<name>.mp4, or to the draft name (`draft`) once a delivery title is known. A cut-down, an export and a
    language variant are other files."""
    out = cfg.get('output')
    names = [out] if isinstance(out, str) and out.strip() else [n for n in (draft, 'out/%s.mp4' % (cfg.get('name') or 'film')) if n]
    at = os.path.normcase(os.path.abspath(src))
    return any(at == os.path.normcase(os.path.abspath(os.path.join(project, n))) for n in names)


def _posters(src):
    """[(path, '<W>x<H>', ext)] the poster frames tools/poster.py wrote beside a film: <stem>_poster_<W>x<H>.png or .jpg."""
    folder, stem, out = os.path.dirname(src), os.path.splitext(os.path.basename(src))[0], []
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        m = re.match(r'^%s_poster_(\d+x\d+)\.(png|jpg|jpeg)$' % re.escape(stem), f, re.I)
        if m:
            out.append((os.path.join(folder, f), m.group(1), m.group(2).lower()))
    return out


def _duration(path):
    try:
        v = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip().split(',')[0])
        return '%d:%02d (%.1f s)' % (int(v) // 60, int(v) % 60, v)
    except (ValueError, OSError):
        return 'not read'


def _record(project):
    """(out/delivery.json, None): the record as an object with a list of deliveries, an empty one when the file is not
    there. (None, why) when the file is there and is not such a record: a delivery is then refused before anything
    moves, because the approval could not be put on record afterwards."""
    path = os.path.join(project, 'out', 'delivery.json')
    if not os.path.exists(path):
        return {'deliveries': []}, None
    doc = _json(path)
    if not isinstance(doc, dict) or not isinstance(doc.get('deliveries', []), list):
        return None, 'out/delivery.json is not a record this tool can add to (it is not JSON, or its "deliveries" is not a list)'
    doc.setdefault('deliveries', [])
    return doc, None


def _save(path, doc):
    """Write a JSON record through a temporary file: a run that is stopped during the write leaves the record as it was.
    On Windows a scanner or an indexer can hold the record for a moment, so the last step is tried for a second."""
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(doc, f, indent=1, ensure_ascii=False); f.write('\n')
    for attempt in range(5):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == 4:
                raise
            time.sleep(0.25)


def _noted(folder, sha, when):
    """The notes file of the delivery folder (DELIVERY.md, or a dated one written while that was locked) that already
    holds the approval of this file given at `when`, or None."""
    for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        if f.startswith('DELIVERY') and f.lower().endswith('.md'):
            try:
                with open(os.path.join(folder, f), encoding='utf-8') as fh:
                    text = fh.read()
            except (OSError, ValueError):
                continue
            if any('| sha256 | `%s` |' % sha in part and '| approved on | %s |' % when in part for part in re.split(r'(?m)^## ', text)):
                return os.path.join(folder, f)
    return None


def _copy_name(path, project, ddir, also=()):
    """A copy of the delivered film as DELIVERY.md and out/delivery.json name it, and where it lies: ('out/x.mp4',
    'project'), (a path from the delivery folder, 'delivery') or ('<name of the --also folder>/<path inside it>',
    'also'). Never the whole path of a file elsewhere: it holds the user's name, and DELIVERY.md lies beside the film
    that is handed over. A copy under the home folder, found through an --also folder that is the home folder or lies
    above it, is written '~/<path under home>'."""
    seps = '/' + os.sep
    full = os.path.abspath(path)
    key = os.path.normcase(full)

    def inside(root, k=None):
        r = os.path.normcase(os.path.abspath(root)).rstrip(seps)
        return (k or key).startswith(r + os.sep)
    if inside(project):
        return _rel(full, project), 'project'
    if inside(ddir):
        return _rel(full, ddir), 'delivery'
    home = os.path.abspath(os.path.expanduser('~'))
    for root in sorted({os.path.abspath(a) for a in also if a}, key=len, reverse=True):      # the innermost folder first
        if not inside(root):
            continue
        hk = os.path.normcase(home)
        if (hk.rstrip(seps) == os.path.normcase(root).rstrip(seps) or inside(root, hk)) and inside(home):
            return '~/' + _rel(full, home), 'also'             # the home folder or a folder above it: its name, or the path inside it, would hold the user's name
        name = os.path.basename(root.rstrip(seps))
        return (name + '/' if name else '') + _rel(full, root), 'also'
    return os.path.basename(full), 'also'


def _cleared(p, src, cut, cut_home):
    """Everything that stops a delivery of the film at `src`, asked in this order: review material, the Draft mark, the
    gates, the release check. Raises Refused with the reason. Returns (what is on record about the Draft mark, the QA
    sentence, the sha256, the size in bytes, the release-check sentence). Nothing is written and nothing moves."""
    project, cfg = p['project'], p['cfg']
    try:                                                    # v5.3: review material is never delivered
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import span as _SPAN
        _why = _SPAN.review_only(src)
    except ImportError:
        _why = None
    if _why:
        raise Refused('%s is %s: it is not delivered. Build the film (python build_film.py) and deliver that' % (os.path.basename(src), _why))
    if os.path.normcase(os.path.dirname(src)) == os.path.normcase(p['dir']):
        raise Refused('the film is already in the delivery folder')
    # v5.3: the scene draws the Draft mark while labels.draft is true and the status is not approved. The build stamps
    # nothing; it records whether the picture has the mark, with every take (out/takes.jsonl "draft_mark") and in the
    # receipt it writes beside the picture when a render ends. The picture of a cut-down is the film's, so the record of
    # the film it was cut from decides for the cut.
    labels = cfg.get('labels')
    asks = isinstance(labels, dict) and labels.get('draft') is True and p['status'] != 'approved'
    seg = 'out/seg_%s.mp4' % (cfg.get('name') or 'film')      # the rendered picture of the film itself (build_film.py)
    if cut is not None:
        made_from = cut['film'] if isinstance(cut.get('film'), str) and cut['film'].strip() else cfg.get('output') or 'out/%s.mp4' % (cfg.get('name') or 'film')
        picture = cut['picture'] if isinstance(cut.get('picture'), str) and cut['picture'].strip() else seg
    else:                                                      # a variant or an export has a picture or a source of its own: its takes alone are asked
        made_from, picture = src, (seg if own_film(project, cfg, src, p['draft_output']) else None)
    drawn = mark_on_record(project, made_from, picture)
    if asks:
        # film.json asks for the mark and the film is not approved: not delivered, whatever is on record
        if drawn is False:                                     # the status was set back, or the label added, after a render without the mark
            raise Refused('film.json says "labels": {"draft": true} and "status" is not "approved": the film is still a draft%s. The take on '
                          'record says its picture was rendered without the Draft mark, and a render made now would draw it: once the film is '
                          'approved, set "status": "approved" in film.json, then deliver' % (', and so is this cut-down of it' if cut is not None else ''))
        raise Refused('film.json says "labels": {"draft": true} and "status" is not "approved": the film was built as a draft, so the Draft '
                      'mark is in its picture%s. Set "status": "approved" in film.json, build the film again (python build_film.py, not '
                      '--skip-render)%s, run the checks again, then deliver' % ((' and in this cut-down', ' and the cut-down after it') if cut is not None else ('', '')))
    if drawn is True:
        # film.json no longer asks for the mark (the status was changed by hand, or the label taken out) and no render
        # followed, or only a build with --skip-render: the mark is still in the picture
        raise Refused(('this cut-down\'s pictures carry the Draft mark: the film it was cut from was rendered while labels.draft was true and '
                       'the status was not approved. Render the film again (python build_film.py, not --skip-render), build the cut-down '
                       'again, check both, then deliver') if cut is not None else
                      ('this film\'s pictures carry the Draft mark: it was rendered while labels.draft was true and the status was not '
                       'approved. Render it again (python build_film.py, not --skip-render), check it, then deliver'))
    ok, qa = qa_state(project, src)
    if not ok:
        raise Refused('the film is not delivered while a gate fails: ' + qa)
    sha, size = sha256_file(src), os.path.getsize(src)
    ok, rel = release_state(project, sha, p['destination'], cut_home, _rel(src, project) if cut is not None else None)
    if not ok:
        raise Refused(rel)
    return drawn, qa, sha, size, rel


def deliver(project, approved_by, film=None, ddir=None, title=None, supersede=False, also=(), dry=False, verbose=True):
    """Move the approved film to the delivery folder. Returns the delivery record. Raises Refused with the reason.
    A run can be stopped at any point. Before the film moves, the delivery is written to out/delivery.json as
    "pending"; it leaves that place when the record, the status and the notes are written. A run that finds the film
    gone from out/ and the file of the pending record in the delivery folder finishes that delivery."""
    words = ' '.join(str(approved_by or '').split())
    if not words:
        raise Refused('a delivery needs the owner\'s words of approval: --approved-by "..."')
    cut_home, cut = cut_of(project, film) if film else (None, None)
    if cut is not None and not title:                          # a cut-down goes out under its own title, never the long film's
        base = (_json(os.path.join(os.path.abspath(project), 'film.json'), {}) or {}).get('delivery')
        base = base.get('title') if isinstance(base, dict) else None
        title = cut.get('title') or (('%s %s' % (base, cut.get('cut') or os.path.basename(cut_home))) if base else None)
    p = plan(project, title, ddir)
    if p is None:
        raise Refused('film.json has no "delivery": {"dir", "title"} and none was given (--dir, --title): there is nowhere to deliver to')
    project, cfg = p['project'], p['cfg']
    src = os.path.abspath(os.path.join(project, film or cfg.get('output') or p['draft_output']))
    dst = os.path.join(p['dir'], p['clean'] + '.mp4')
    log = (lambda *a: print(*a)) if verbose else (lambda *a: None)
    out = os.path.join(project, 'out')
    record = os.path.join(out, 'delivery.json')
    doc, problem = _record(project)
    if problem:                                                # said before anything moves: after the move the approval could not be put on record
        raise Refused('%s. Nothing was moved: look at the file, or move it aside, and run again' % problem)
    pend = doc.get('pending') if isinstance(doc.get('pending'), dict) and doc['pending'].get('file') == os.path.basename(dst) else None
    resume, twice = None, False                                # the pending record of a delivery that an earlier run left half-way
    if not os.path.isfile(src):
        at = sha256_file(dst) if os.path.isfile(dst) else None
        if at and pend and pend.get('sha256') == at:
            resume = pend                                      # the film moved and that run stopped before its notes were written: this run finishes it
        elif at and any(x.get('file') == os.path.basename(dst) and x.get('sha256') == at for x in p['delivered']):
            log('already delivered: %s' % dst)
            return next(x for x in p['delivered'] if x.get('file') == os.path.basename(dst) and x.get('sha256') == at)
        elif at:
            # A file under this title with no record: a delivery made by hand, or one whose record is lost. It is never
            # adopted: nothing ties the gates, the Draft mark or the release check to these bytes until they run on them.
            raise Refused('there is no film at %s, and %s is in the delivery folder with no delivery of it on record in this project. If it is this film, '
                          'move it and its captions back to %s as %s and run again: the checks then run on it and the approval is written'
                          % (src, dst, _rel(os.path.dirname(src), project) + '/', os.path.basename(src)))
        else:
            raise Refused('there is no film at %s' % src)
    if resume is None:
        drawn, qa, sha, size, rel = _cleared(p, src, cut, cut_home)
        # another volume: an earlier run proved the copy and stopped before it removed the draft, so both hold the bytes of the pending record
        twice = bool(pend and pend.get('sha256') == sha and os.path.isfile(dst) and os.path.getsize(dst) == size and sha256_file(dst) == sha)
        if twice:
            resume = dict(pend, approved_by=words, qa=qa, release_check=rel)
    else:                                                      # the checks passed before the film moved; what they said is on the pending record
        sha, size, qa, rel = resume['sha256'], os.path.getsize(dst), str(resume.get('qa') or ''), str(resume.get('release_check') or '')
        words, drawn = ' '.join(str(resume.get('approved_by') or words).split()), resume.get('draft_mark')
    caps = [(os.path.splitext(src)[0] + e, os.path.join(p['dir'], p['clean'] + e)) for e in CAPTION_EXT if os.path.isfile(os.path.splitext(src)[0] + e)]
    posters = [(path, os.path.join(p['dir'], '%s poster %s.%s' % (p['clean'], dims, ext))) for path, dims, ext in _posters(src)]
    pushes = allowed_pushes(project)
    old_posters = [os.path.join(p['dir'], f) for f in (sorted(os.listdir(p['dir'])) if os.path.isdir(p['dir']) else [])
                   if re.match(r'^%s poster \d+x\d+\.(png|jpg|jpeg)$' % re.escape(p['clean']), f, re.I)]      # the poster frames of an older version of this title
    clash = [d for d in [dst] + [c[1] for c in caps] if os.path.exists(d)] + old_posters
    if resume is not None:
        clash = []                                             # what stands in the folder under this title is this delivery's own
    if clash and not supersede:
        same = os.path.exists(dst) and os.path.getsize(dst) == size and sha256_file(dst) == sha
        raise Refused('%s is already in the delivery folder%s. Give the new version its own title, or pass --supersede to move the older file into "Older versions"'
                      % (os.path.basename(clash[0]), ' with the same bytes: the draft in out/ is a second copy of it' if same else ''))
    today = datetime.date.today().isoformat()
    older = os.path.join(p['dir'], 'Older versions (superseded %s)' % today)
    if dry:
        log('DRY RUN: nothing is moved')
        if resume is not None:
            log('  an earlier run moved the film to %s and stopped before the delivery was on record: this run would finish it' % dst)
        else:
            log('  film      %s  ->  %s' % (_rel(src, project), dst))
        for a, b in caps:
            log('  captions  %s  ->  %s' % (os.path.basename(a), os.path.basename(b)))
        for a, b in posters:
            log('  poster    %s  ->  %s' % (os.path.basename(a), os.path.basename(b)))
        for c in clash:
            log('  superseded  %s  ->  %s' % (os.path.basename(c), older))
        log('  approved by  "%s"   sha256 %s   QA: %s   %s' % (words, sha[:12], qa, rel))
        return {'dry': True, 'file': os.path.basename(dst), 'sha256': sha}
    # Everything the notes say that is only read is read now, before anything moves: the other copies, the drafts and
    # the exports left in the project, the length and the three sections. After the move only renames and the records
    # follow, so a run that is stopped leaves little undone, and the pending record says what.
    stem = os.path.splitext(os.path.basename(src))[0]
    here = src if os.path.isfile(src) else dst                 # where the film's bytes are while the notes are prepared
    copies = find_copies(sha, size, [out, os.path.join(project, '.history'), p['dir']] + list(also or ()), skip=[src, dst] + clash)
    drafts = sorted(f for f in (os.listdir(out) if os.path.isdir(out) else []) if DRAFT_RE.match(os.path.splitext(f)[0]) and f.lower().endswith('.mp4')
                    and os.path.normcase(os.path.abspath(os.path.join(out, f))) != os.path.normcase(src))      # the film itself is on its way out
    same = {os.path.normcase(os.path.abspath(c)) for c in copies}
    derived = sorted(f for f in (os.listdir(os.path.dirname(src)) if os.path.isdir(os.path.dirname(src)) else [])
                     if f.startswith(stem + '_') and f.lower().endswith(('.mp4', '.gif', '.zip')) and f not in drafts
                     and os.path.normcase(os.path.abspath(os.path.join(os.path.dirname(src), f))) not in same)
    length, sections = _duration(here), _honesty(p, drawn=drawn) + _prefs(p) + _sound(p, here)
    m = DRAFT_RE.match(stem)
    version = int(m.group('n')) if m else p['version']
    show = lambda path: _copy_name(path, project, p['dir'], also or ())[0]                     # a copy as the notes and the record name it
    elsewhere = lambda path: _copy_name(path, project, p['dir'], also or ())[1] == 'also'       # it lies in a folder given with --also
    prior = resume or (pend if pend and pend.get('sha256') == sha else None)      # an earlier run of this delivery, stopped before or after the film moved
    when = (resume or {}).get('date') or datetime.datetime.now().strftime('%Y-%m-%d %H:%M')
    moved_old = [x for x in ((prior or {}).get('superseded') or []) if isinstance(x, str) and os.path.exists(os.path.join(p['dir'], x))]      # what that run had moved aside
    aside = []

    def put_back():                                            # a delivery that fails half-way leaves the folder as it found it
        for was, now in reversed(aside):
            try:
                os.rename(now, was)
            except OSError:
                pass
        try:
            if aside and not os.listdir(older):
                os.rmdir(older)
        except OSError:
            pass
    for c in clash:                                            # the older version steps aside; it is never deleted
        target = os.path.join(older, os.path.basename(c))
        k = 2
        while os.path.exists(target):
            target = os.path.join(older, '%s_%d%s' % (os.path.splitext(os.path.basename(c))[0], k, os.path.splitext(c)[1])); k += 1
        os.makedirs(older, exist_ok=True)
        try:
            os.rename(c, target)
        except OSError as e:
            put_back()
            raise Refused('the older %s could not be moved aside (%s). If a player has it open, close it and run again; the new film was not moved'
                          % (os.path.basename(c), e.strerror or type(e).__name__))
        aside.append((c, target)); moved_old.append(_rel(target, p['dir']))
    if resume is None:
        # The record of intent, written before the film moves. From here until the notes are written, a run that is
        # stopped is finished by the next one, which knows the delivered file by its sha256.
        had_record, before = os.path.exists(record), doc.get('pending')
        doc['pending'] = {'title': p['clean'], 'file': os.path.basename(dst), 'dir': p['dir_as_given'], 'sha256': sha, 'bytes': size, 'approved_by': words, 'date': when,
                          'draft': os.path.basename(src), 'version': version, 'destination': p['destination'], 'qa': qa, 'release_check': rel,
                          'superseded': moved_old, 'draft_mark': drawn}
        try:
            os.makedirs(out, exist_ok=True)
            _save(record, doc)
        except OSError as e:
            put_back()
            raise Refused('out/delivery.json could not be written (%s): the film was not moved' % (e.strerror or type(e).__name__))
        try:
            move_verified(src, dst, sha)
        except Refused:
            if before is None:                                 # nothing moved: the record is as it was before this run
                doc.pop('pending', None)
            else:
                doc['pending'] = before
            try:
                if had_record:
                    _save(record, doc)
                else:
                    os.remove(record)
            except OSError:
                pass
            put_back()                                         # the older version goes back under its title: the folder is as it was
            raise
        if os.path.isfile(src):                                # another volume, and the draft could not be removed: it is a second copy
            copies.insert(0, src)
        for was, now in aside:                                 # an older version with the same bytes is a copy too, where it now stands
            try:
                if os.path.getsize(now) == size and sha256_file(now) == sha:
                    copies.append(now)
            except OSError:
                pass
    else:
        if twice:
            try:
                os.remove(src)                                 # the delivered file is proven: the draft is the second copy
            except OSError:
                copies.insert(0, src)                          # still in use: it stays, and the copies list names it
        log('an earlier run stopped after the film had moved to %s: this run finishes that delivery (approved by "%s" on %s)' % (dst, words, when))
    left = []                                                  # the film is delivered from here on: a caption file that will not move is said, not fatal
    left_posters = []
    for group, stays in ((caps, left), (posters, left_posters)):   # the poster frames travel like the captions
        for a, b in list(group):
            try:
                move_verified(a, b, sha256_file(a))
            except (Refused, OSError) as e:
                group.remove((a, b)); stays.append('%s (%s)' % (os.path.basename(a), str(e)[:120] or type(e).__name__))
    if resume is not None:                                     # what the earlier run had already moved counts too
        caps = [(None, b) for b in (os.path.join(p['dir'], p['clean'] + e) for e in CAPTION_EXT) if os.path.isfile(b)]
        posters = [(None, os.path.join(p['dir'], f)) for f in sorted(os.listdir(p['dir'])) if re.match(r'^%s poster \d+x\d+\.(png|jpg|jpeg)$' % re.escape(p['clean']), f, re.I)]
    rec = {'title': p['clean'], 'file': os.path.basename(dst), 'dir': p['dir_as_given'], 'sha256': sha, 'bytes': size, 'approved_by': words, 'date': when,
           'draft': os.path.basename(src), 'version': version, 'captions': [os.path.basename(b) for _, b in caps], 'destination': p['destination'],
           'qa': qa, 'release_check': rel, 'superseded': moved_old, 'other_copies': [show(c) for c in copies], 'captions_left': left}
    if any(elsewhere(c) for c in copies):                      # which of them lie in a folder given with --also: named from that folder, never by a whole path
        rec['copies_in_also_folders'] = [show(c) for c in copies if elsewhere(c)]
    if posters or left_posters:
        rec.update(posters=[os.path.basename(b) for _, b in posters], posters_left=left_posters)
    if pushes:
        rec['allowed_pushes'] = [{'shot': shot, 'reason': reason} for shot, reason in pushes]
    if cut is not None:
        rec['cut'] = str(cut.get('cut') or os.path.basename(cut_home))
    # the approval, in the delivery folder
    lines = ['## %s: approved %s' % (p['clean'], when[:10]), '', '| | |', '|---|---|',
             '| file | `%s` |' % rec['file'], '| sha256 | `%s` |' % sha, '| size | %.1f MB |' % (size / 1e6), '| length | %s |' % length,
             '| captions | %s |' % (', '.join('`%s`' % c for c in rec['captions']) or 'none'),
             '| approved by | "%s" (the owner\'s words, as given) |' % words.replace('|', '/'), '| approved on | %s |' % when,
             '| draft | `%s` (version %s) from the project `%s` |' % (rec['draft'], version, os.path.basename(project)),
             '| destination | %s |' % p['destination'], '| QA | %s |' % qa.replace('|', '/'), '| release check | %s |' % rel.replace('|', '/')]
    if moved_old:
        lines.append('| superseded | %s |' % ', '.join('`%s`' % m for m in moved_old))
    if left:
        lines.append('| captions not moved | %s: still beside the draft in the project, move them by hand |' % '; '.join(x.replace('|', '/') for x in left))
    if posters:
        lines.append('| poster | %s |' % ', '.join('`%s`' % os.path.basename(b) for _, b in posters))
    if left_posters:
        lines.append('| poster not moved | %s: still beside the draft in the project, move it by hand |' % '; '.join(x.replace('|', '/') for x in left_posters))
    if cut is not None:
        lines.append('| cut-down | `%s` of `%s`; the long film\'s status in film.json is left as it is |' % (rec['cut'], str(cut.get('film') or 'the film').replace('|', '/')))
    if pushes:                                                 # a locked film shows the screen whole; each push the owner asked for is on record with its reason
        lines.append('| allowed camera pushes | %s |' % '; '.join('`%s`: %s' % (shot.replace('|', '/'), reason.replace('|', '/')) for shot, reason in pushes))
    lines += [''] + sections + ['', '### Other copies', '']
    lines += (['Files with the same bytes as the delivered film. One copy is the rule: decide what happens to these.', '']
              + ['- `%s`%s' % (show(c), ' (in a folder given with --also)' if elsewhere(c) else '') for c in copies]) if copies else \
        ['None found in the project\'s out/ and .history/ folders, the delivery folder%s.' % (' and %d more folder%s' % (len(also), '' if len(also) == 1 else 's') if also else '')]
    if drafts or derived:
        lines += ['', 'Left in the project (not copies of the delivered file): ' + ', '.join('`%s`' % f for f in drafts + derived) + '.']
    # the film has moved: the project's own record comes first, then the notes beside the film
    if resume is not None:                                     # a run that stopped at the notes had put its record on file already: it is kept once
        doc['deliveries'] = [x for x in doc['deliveries'] if not (isinstance(x, dict) and x.get('file') == rec['file'] and x.get('sha256') == sha and x.get('date') == when)]
    doc['deliveries'].append(rec)
    os.makedirs(out, exist_ok=True)
    _save(record, doc)                                         # "pending" stays on file until the notes are written
    if cut is None and own_film(project, cfg, src, p['draft_output']):
        _write_cfg(project, {'status': 'approved'})            # the film itself; a cut-down or another file leaves the film's status alone
    notes = _noted(p['dir'], sha, when) if resume is not None else None      # the run that stopped may have got as far as the notes
    if notes is None:
        notes = os.path.join(p['dir'], NOTES)
        head = '# Delivery notes\n\nOne section for each approved film in this folder, newest last. Written by tools/deliver.py.\n'
        try:
            with open(notes, 'a', encoding='utf-8', newline='\n') as f:
                f.write(('' if f.tell() else head) + '\n' + '\n'.join(lines) + '\n')
        except OSError:                                        # DELIVERY.md is open in a program that locks it: the approval still gets written
            notes = os.path.join(p['dir'], 'DELIVERY (%s).md' % datetime.datetime.now().strftime('%Y-%m-%d %H-%M-%S'))
            with open(notes, 'w', encoding='utf-8', newline='\n') as f:
                f.write(head + '\n' + '\n'.join(lines) + '\n')
            log('  NOTE  %s could not be written to (is it open?): this delivery\'s notes are in %s' % (NOTES, os.path.basename(notes)))
    doc.pop('pending', None)                                   # record, status and notes are written: the delivery is no longer pending
    _save(record, doc)
    log('DELIVERED  %s' % dst)
    log('  sha256 %s  (verified after the move)   approved by "%s"' % (sha, words))
    for _, b in caps:
        log('  captions  %s' % os.path.basename(b))
    for x in left:
        log('  NOTE  captions not moved: %s. The film is delivered; move this file by hand' % x)
    for _, b in posters:
        log('  poster    %s' % os.path.basename(b))
    for x in left_posters:
        log('  NOTE  poster not moved: %s. The film is delivered; move this file by hand' % x)
    for shot, reason in pushes:
        log('  allowed camera push  %s: %s' % (shot, reason))
    for m in moved_old:
        log('  superseded  %s' % m)
    log('  notes  %s' % notes)
    if copies:
        log('  OTHER COPIES of the delivered film (same bytes), listed, not deleted:')
        for c in copies:
            log('    %s' % (os.path.abspath(c) if elsewhere(c) else show(c)))      # on the console the whole path of a copy elsewhere; the notes and the record name it from its --also folder
    else:
        log('  no other copy found')
    if drafts or derived:
        log('  left in the project: %s' % ', '.join(drafts + derived))
    return rec


def status(project):
    p = plan(project)
    if p is None:
        print('no "delivery" in film.json: the film keeps the output name film.json gives it, and there is no delivery folder')
        return 0
    cur = p['cfg'].get('output')
    print('title      %s  ->  %s' % (p['title'], os.path.join(p['dir'], p['clean'] + '.mp4')))
    print('status     %s, version %s' % (p['status'], p['version']))
    print('output     %s%s' % (cur, '' if cur and os.path.isfile(os.path.join(p['project'], cur)) else '  (not built)'))
    print('draft name %s%s' % (p['draft_output'], '' if cur == p['draft_output'] or p['status'] == 'approved' else '  <- film.json "output" differs: python tools/deliver.py draft --write'))
    print('drafts     %s' % (', '.join('v%d' % n for n in p['drafts']) or 'none in out/'))
    for d in p['delivered']:
        there = os.path.isfile(os.path.join(p['dir'], d.get('file') or ''))
        print('delivered  %s  sha256 %s  %s  approved by "%s"%s' % (d.get('file'), str(d.get('sha256'))[:12], str(d.get('date'))[:10], d.get('approved_by'), '' if there else '  (no longer in the folder)'))
        copies = find_copies(d.get('sha256'), d.get('bytes'), [os.path.join(p['project'], 'out'), os.path.join(p['project'], '.history'), p['dir']], skip=[os.path.join(p['dir'], d.get('file') or '')]) if there else []
        for c in copies:
            print('           other copy: %s' % c)
    if not p['delivered']:
        print('delivered  nothing yet')
    pend = p['pending']
    if pend:                                                   # a delivery that a run left half-way: say so, and how it is finished
        at = os.path.join(p['project'], str(pend.get('dir') or ''), str(pend.get('file') or ''))
        moved = os.path.isfile(at) and sha256_file(at) == pend.get('sha256')
        print('pending    %s  sha256 %s  approved by "%s": %s' % (pend.get('file'), str(pend.get('sha256'))[:12], pend.get('approved_by'),
              'an earlier run moved the film and stopped before the delivery was on record; run the same delivery again to finish it' if moved else
              'an earlier run stopped before the film moved; run the delivery again'))
    if p['record_problem']:
        print('record     %s: a delivery is refused until the file is repaired or moved aside' % p['record_problem'])
    return 0


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given, else upwards from the working
    directory and from this file. The command line refuses a --project that is not a folder before it comes here: a
    mistyped path that lies inside a film's folder would otherwise resolve to that film, which would then be the one
    that moves. A --project that is a folder with no film.json of its own, the film's out/ for example, stands for
    the film around it."""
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
    ap.add_argument('cmd', nargs='?', choices=('draft', 'status'))
    ap.add_argument('--project'); ap.add_argument('--approved-by', help='the owner\'s words of approval, quoted as given')
    ap.add_argument('--film', help='the film to deliver, relative to the project (default: film.json output)')
    ap.add_argument('--dir', help='the delivery folder (default: film.json delivery.dir)'); ap.add_argument('--title', help='the clean title (default: film.json delivery.title)')
    ap.add_argument('--supersede', action='store_true', help='move a delivered file of the same title into "Older versions" first')
    ap.add_argument('--also', action='append', default=[], help='another folder to search for copies (repeatable)')
    ap.add_argument('--dry', action='store_true', help='print what would happen; move nothing')
    ap.add_argument('--next', action='store_true', help='draft: take the next version number'); ap.add_argument('--write', action='store_true', help='draft: set film.json "output" and "status"')
    ap.add_argument('--selftest', action='store_true')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if ns.project and not os.path.isdir(ns.project):           # never looked up in the folders above it: that would be another film
        print('deliver.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    project = find_project(ns.project)
    if not os.path.exists(os.path.join(project, 'film.json')):
        print('deliver.py: no film.json in %s' % project, file=sys.stderr); return 2
    try:
        if ns.cmd == 'status':
            return status(project)
        if ns.cmd == 'draft':
            p = plan(project, ns.title, ns.dir, bump=ns.next)
            if p is None:
                print('no "delivery" in film.json: the output name stays as film.json gives it'); return 0
            print(p['draft_output'])
            if ns.write:
                _write_cfg(project, {'output': p['draft_output'], 'status': 'draft'})
                print('film.json: "output": "%s", "status": "draft"' % p['draft_output'])
            return 0
        if not ns.approved_by:
            ap.print_help(); return 2
        title = ns.title or ((cut_of(project, ns.film)[1] or {}).get('title') if ns.film else None)      # a cut-down carries its own title
        if plan(project, title, ns.dir) is None:
            print('deliver.py: film.json has no "delivery": {"dir", "title"} and none was given (--dir, --title)', file=sys.stderr); return 2
        deliver(project, ns.approved_by, ns.film, ns.dir, ns.title, ns.supersede, ns.also, ns.dry)
        return 0
    except Refused as e:
        print('REFUSED: %s' % e, file=sys.stderr); return 1


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """Synthetic projects in a temporary folder: names, every refusal, one delivery, a superseded one, the copies report,
    runs that are stopped and finished by the next run, copies under an --also folder, a --project that is not a folder."""
    import contextlib, io, tempfile, time
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    def refused(fn, *a, **kw):
        try:
            fn(*a, **kw)
        except Refused as e:
            return str(e)
        return ''
    t(draft_name('Acme Monday Film', 3) == 'Acme_Monday_Film_DRAFT_v3' and draft_name('Acme: Monday / Film v{v}', 12) == 'Acme_Monday_Film_DRAFT_v12',
      'a draft is <Title>_DRAFT_v<N> (%s)' % draft_name('Acme Monday Film', 3))
    t(clean_title('  Acme Monday: "From a Question to an Answer" v{v}. ', 5) == 'Acme Monday From a Question to an Answer v5' and 'DRAFT' in refused(clean_title, 'Acme Film DRAFT')
      and 'empty' in refused(clean_title, ' '), 'the clean title: no characters a file system refuses, {v} = the version, never DRAFT')
    t(clean_title('Acme Overdraft Alerts') == 'Acme Overdraft Alerts' and 'DRAFT' in refused(clean_title, 'Acme Film draft 2') and 'DRAFT' in refused(clean_title, 'Acme_Film_DRAFT_v3'),
      'only the word itself is refused: "Overdraft" is part of a title, "draft 2" and "_DRAFT_v3" are not')
    td = tempfile.mkdtemp(prefix='deliver_')
    try:
        def put(root, rel, data):
            p = os.path.join(root, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb' if isinstance(data, bytes) else 'w', **({} if isinstance(data, bytes) else {'encoding': 'utf-8'})) as f:
                f.write(data)
            return p

        def project(name, cfg, film=b'the approved picture and sound'):
            P = os.path.join(td, name)
            base = {'name': 'film', 'output': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'delivery': {'dir': '../deliveries_' + name, 'title': 'Acme Monday Film'}, 'status': 'draft'}
            base.update(cfg)
            put(P, 'film.json', json.dumps(base, indent=1))
            put(P, 'STORYBOARD.md', '---\ntitle: Acme Monday\nversion: 3\n---\n\n## Locked\n- beat order\n')
            if film is not None:
                put(P, 'out/Acme_Monday_Film_DRAFT_v3.mp4', film)
                put(P, 'out/Acme_Monday_Film_DRAFT_v3.srt', '1\n00:00:00,100 --> 00:00:02,000\nAcme is fictional, and so is its data.\n')
            return P

        def qa(P, failed=(), profile='full', film='out/Acme_Monday_Film_DRAFT_v3.mp4'):
            put(P, 'out/qa_report.json', json.dumps({'film': film, 'profile': profile, 'gates': [{'name': 'duration', 'ok': True, 'detail': ''}], 'failed': list(failed)}))

        # ---- names and versions
        A = project('a', {})
        p = plan(A)
        t(p['draft_output'] == 'out/Acme_Monday_Film_DRAFT_v3.mp4' and p['version'] == 3 and p['clean'] == 'Acme Monday Film' and draft_output(A) == p['draft_output'],
          'the version is the storyboard\'s: %s' % p['draft_output'])
        t(plan(A, bump=True)['draft_output'] == 'out/Acme_Monday_Film_DRAFT_v4.mp4', '--next takes the number after the highest draft')
        L = os.path.join(td, 'legacy'); put(L, 'film.json', json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film.mp4'}))
        before = open(os.path.join(L, 'film.json'), 'rb').read()
        t(plan(L) is None and draft_output(L) is None and ensure_draft_output(L) is None and open(os.path.join(L, 'film.json'), 'rb').read() == before,
          'a project with no "delivery" block is left alone: its output name stays and film.json is not touched')
        S = os.path.join(td, 'scaffold'); put(S, 'film.json', json.dumps({'name': 'film', 'output': 'out/Acme_Monday_Film.mp4', 'status': 'draft',
                                                                         'delivery': {'dir': '../deliveries', 'title': 'Acme Monday Film'}}, indent=1))
        t(ensure_draft_output(S) == 'out/Acme_Monday_Film_DRAFT_v1.mp4' and _json(os.path.join(S, 'film.json'))['output'] == 'out/Acme_Monday_Film_DRAFT_v1.mp4'
          and ensure_draft_output(S) == 'out/Acme_Monday_Film_DRAFT_v1.mp4', 'a new draft film with a delivery block builds to <Title>_DRAFT_v1 (ensure_draft_output, for the build)')
        _write_cfg(S, {'status': 'approved'})
        t(ensure_draft_output(S) is None, 'an approved film is not renamed')
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            codes = (main(['draft', '--project', L]), main(['--project', L, '--approved-by', 'Approved']), main(['--project', A]),
                     main(['draft', '--project', A, '--next', '--write']))
        t(codes == (0, 2, 2, 0) and _json(os.path.join(A, 'film.json'))['output'] == 'out/Acme_Monday_Film_DRAFT_v4.mp4' and _json(os.path.join(A, 'film.json'))['status'] == 'draft',
          'draft --next --write sets film.json "output"; no delivery block or no approval is a usage error (%s)' % (codes,))
        _write_cfg(A, {'output': 'out/Acme_Monday_Film_DRAFT_v3.mp4'})

        # ---- every refusal leaves the draft where it is
        film = os.path.join(A, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')
        t('words of approval' in refused(deliver, A, '  ', verbose=False), 'no approval words: refused')
        t('no QA report' in refused(deliver, A, 'Approved, move it', verbose=False), 'no QA report: refused')
        qa(A, failed=['voice licence', 'edges clean'])
        t('2 gates fail: voice licence, edges clean' in refused(deliver, A, 'Approved, move it', verbose=False), 'a failing gate: refused, and the gates are named')
        qa(A, profile='picture')
        t('"picture" profile' in refused(deliver, A, 'Approved, move it', verbose=False), 'a picture-profile QA run: refused')
        qa(A, film='out/Other.mp4')
        t('not for out/Acme_Monday_Film_DRAFT_v3.mp4' in refused(deliver, A, 'Approved, move it', verbose=False), 'a QA report for another file: refused')
        qa(A); os.utime(os.path.join(A, 'out', 'qa_report.json'), (time.time() - 600, time.time() - 600))
        t('older than the film' in refused(deliver, A, 'Approved, move it', verbose=False), 'a QA report older than the film: refused')
        t(os.path.isfile(film) and not os.path.exists(os.path.join(td, 'deliveries_a')) and _json(os.path.join(A, 'film.json'))['status'] == 'draft', 'after six refusals the draft is where it was and nothing was written')
        P = project('public', {'destination': 'public'}); qa(P)
        sha = sha256_file(os.path.join(P, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4'))
        t('public film needs one' in refused(deliver, P, 'Approved', verbose=False), 'a public film with no release check: refused')
        rc = {'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'sha256': '0' * 64, 'destination': 'public', 'checked': '2026-12-07 10:00', 'fix_first': [], 'owner': []}
        put(P, 'out/release_check.json', json.dumps(rc))
        t('another build' in refused(deliver, P, 'Approved', verbose=False), 'a release check of another build: refused')
        put(P, 'out/release_check.json', json.dumps(dict(rc, sha256=sha, fix_first=[{'topic': 'Voice licence', 'text': '...'}])))
        t('1 thing to fix first: Voice licence' in refused(deliver, P, 'Approved', verbose=False), 'a release check with something to fix first: refused')
        put(P, 'out/release_check.json', json.dumps(dict(rc, sha256=sha, destination='internal')))
        t('judged the film as internal' in refused(deliver, P, 'Approved', verbose=False), 'a release check that judged the film for another audience: refused')
        put(P, 'out/release_check.json', json.dumps(dict(rc, sha256=sha, owner=[{'topic': 'Sign-off', 'text': '...'}])))
        r = deliver(P, 'Approved for the public post', verbose=False)
        t(r['file'] == 'Acme Monday Film.mp4' and 'only the owner can confirm 1' in r['release_check'], 'a public film with a clean release check of the same file is delivered; what is left for the owner is recorded')

        # ---- review material is never delivered (tools/span.py)
        try:
            import span as _span_tool
        except ImportError:
            _span_tool = None
        if _span_tool is not None:
            SP = project('span', {}); qa(SP)
            put(SP, 'out/Acme_Monday_Film_DRAFT_v3.json', json.dumps({'kind': 'assembled', 'range': {'from': 2.0, 'to': 6.0}}))
            msg = refused(deliver, SP, 'Approved', verbose=False)
            t('is a review patch' in msg and 'it is not delivered' in msg and os.path.isfile(os.path.join(SP, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4'))
              and not os.path.exists(os.path.join(td, 'deliveries_span')), 'a review patch is refused, although its QA report passes: nothing moved')
        else:
            print('  note  tools/span.py is not beside this tool: the refusal of review material was not exercised')

        # ---- a film whose picture carries the Draft mark is not delivered (labels.draft true while the status is not approved)
        M = project('mark', {'labels': {'synthetic_data': 'fictional · synthetic data', 'draft': True}}); qa(M)
        mfilm = os.path.join(M, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')
        msg = refused(deliver, M, 'Approved, move it', verbose=False)
        t('Draft mark is in its picture' in msg and 'cut-down' not in msg
          and 'Set "status": "approved" in film.json, build the film again (python build_film.py, not --skip-render), run the checks again, then deliver' in msg
          and os.path.isfile(mfilm) and not os.path.exists(os.path.join(td, 'deliveries_mark')) and _json(os.path.join(M, 'film.json'))['status'] == 'draft',
          'a film built with the Draft mark is refused although its QA report passes, and the reason says what to do: approve, build again with a render, check again, deliver')
        t('Draft mark' in refused(deliver, M, 'Approved, move it', dry=True, verbose=False) and os.path.isfile(mfilm), 'a dry run of that delivery is refused in the same words')
        _write_cfg(M, {'status': 'approved'})                  # the owner approved; the build after that draws no mark (the fixture keeps its bytes)
        r = deliver(M, 'Approved, move it', verbose=False)
        t(r['file'] == 'Acme Monday Film.mp4' and os.path.isfile(os.path.join(td, 'deliveries_mark', 'Acme Monday Film.mp4')) and not os.path.exists(mfilm),
          'a film with no take on record is judged by film.json: once it says approved, the film is delivered')
        notes_m = open(os.path.join(td, 'deliveries_mark', NOTES), encoding='utf-8').read()
        t('The film carries a draft tag' not in notes_m and ('no take records whether this picture carries it' in notes_m or 'Not written: tools/export.py' in notes_m),
          'the notes of that delivery do not say the film carries a draft tag: they say that no take records whether its picture carries the mark')
        for i, lab in enumerate(({'synthetic_data': 'fictional · synthetic data', 'draft': False}, {'synthetic_data': 'fictional · synthetic data'})):
            Q = project('nomark%d' % i, {'labels': lab}); qa(Q)
            deliver(Q, 'Approved', verbose=False)
        t(all(os.path.isfile(os.path.join(td, 'deliveries_nomark%d' % i, 'Acme Monday Film.mp4')) for i in range(2)),
          'a draft whose labels ask for no Draft mark is delivered as before: "draft": false, and no "draft" key')

        # ---- the status in any capitals, and the take record of the Draft mark (tools/takes.py): the record wins over film.json
        bom, nel = chr(0xFEFF), chr(0x85)                      # a byte order mark, which JavaScript trims, and a next-line character, which it does not
        t([film_status({'status': s}) for s in ('Approved', '  APPROVED\n', bom + 'approved', 'approved' + nel, 'Draft ', '', None, 5)]
          == ['approved', 'approved', 'approved', 'approved' + nel, 'draft', 'draft', 'draft', '5'] and film_status({}) == 'draft' and film_status([]) == 'draft',
          'the status is read trimmed, with the trim of the scene data, and without regard to capitals: "Approved" is approved')
        TK = _takes()
        if TK is not None:
            def take(P, mark, render=True, film='out/Acme_Monday_Film_DRAFT_v3.mp4'):
                """One build on record, as build_film.py leaves it. A render says what the scene drew, in the receipt beside the
                picture and in the take (mark None: a build script from before the record); a build with --skip-render
                (render=False) keeps the value of the picture it reuses."""
                if render:
                    put(P, 'out/seg_film.mp4', b'the picture of take %d' % (len(TK.read(P)) + 1))
                    if mark is not None and hasattr(TK, 'render_receipt'):
                        TK.render_receipt(P, 'out/seg_film.mp4', mark)
                else:
                    mark = TK.picture_mark(P, 'out/seg_film.mp4')[0]
                return TK.record(P, 60, 900, 3, film=film, draft_mark=mark, picture='out/seg_film.mp4' if mark is not None or not render else None)

            E = project('edit', {'labels': {'draft': True}}); qa(E); take(E, True)
            efilm = os.path.join(E, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')
            msg0 = refused(deliver, E, 'Approved', verbose=False)
            _write_cfg(E, {'status': 'approved'})              # the status changed by hand; nothing was rendered
            msg1 = refused(deliver, E, 'Approved', verbose=False)
            t('Set "status": "approved" in film.json, build the film again (python build_film.py, not --skip-render), run the checks again' in msg0
              and "this film's pictures carry the Draft mark" in msg1
              and 'Render it again (python build_film.py, not --skip-render), check it, then deliver' in msg1 and os.path.isfile(efilm)
              and not os.path.exists(os.path.join(td, 'deliveries_edit')),
              'a status changed by hand with no new render: refused on the take record, whatever film.json says now, and told to render again')
            kept = take(E, None, render=False)
            msg2 = refused(deliver, E, 'Approved', verbose=False)
            _write_cfg(E, {'labels': {'synthetic_data': 'fictional · synthetic data'}})
            msg3 = refused(deliver, E, 'Approved', dry=True, verbose=False)
            t(kept['draft_mark'] is True and 'pictures carry the Draft mark' in msg2 and 'pictures carry the Draft mark' in msg3 and os.path.isfile(efilm),
              'a build with --skip-render keeps the picture and its record: still refused; so is a dry run after the label was taken out of film.json')
            _write_cfg(E, {'labels': {'draft': True}})
            take(E, False)                                     # rendered again under status approved: the scene drew no mark
            r = deliver(E, 'Approved, move it', verbose=False)
            notes_e = open(os.path.join(td, 'deliveries_edit', NOTES), encoding='utf-8').read()
            t(r['file'] == 'Acme Monday Film.mp4' and os.path.isfile(os.path.join(td, 'deliveries_edit', 'Acme Monday Film.mp4')) and not os.path.exists(efilm)
              and 'draft tag' not in notes_e and 'no take records' not in notes_e,
              'after a new render under status approved the newest take says no mark was drawn, and the film is delivered; its notes say nothing of a Draft mark')
            C1 = project('capital', {'labels': {'draft': True}, 'status': 'Approved'}); qa(C1); take(C1, False)
            C2 = project('capital2', {'labels': {'draft': True}, 'status': ' APPROVED '}); qa(C2)      # no take on record: film.json alone
            named = (plan(C1)['status'], draft_output(C1), ensure_draft_output(C1), _json(os.path.join(C1, 'film.json'))['status'])
            deliver(C1, 'Approved', verbose=False); deliver(C2, 'Approved', verbose=False)
            t(named == ('approved', None, None, 'Approved') and all(os.path.isfile(os.path.join(td, 'deliveries_' + n, 'Acme Monday Film.mp4')) for n in ('capital', 'capital2'))
              and _json(os.path.join(C1, 'film.json'))['status'] == 'approved',
              '"Approved" with a capital is an approved film: not named as a draft, delivered with and without a take on record')
            for i, mark in enumerate((False, None)):
                Q = project('plain%d' % i, {}); qa(Q); take(Q, mark)
                deliver(Q, 'Approved', verbose=False)
            t(all(os.path.isfile(os.path.join(td, 'deliveries_' + n, 'Acme Monday Film.mp4')) for n in ('plain0', 'plain1')),
              'a film with no "labels" key is delivered as before, whether its take says no mark or is from before the record')
            W = project('clean', {'labels': {'draft': True}}); qa(W); take(W, False)      # the label was added, or the status set back, after a render without the mark
            msgw = refused(deliver, W, 'Approved', verbose=False)
            _write_cfg(W, {'status': 'approved'})
            deliver(W, 'Approved', verbose=False)
            t('the film is still a draft. The take on record says its picture was rendered without the Draft mark' in msgw and 'mark is in its picture' not in msgw
              and 'set "status": "approved" in film.json, then deliver' in msgw and os.path.isfile(os.path.join(td, 'deliveries_clean', 'Acme Monday Film.mp4')),
              'while film.json asks for the mark the film is not delivered, also when its take says no mark was drawn: the reason says so, '
              'and once the status says approved that take stands and the film is delivered')
            U = project('unknown', {'labels': {'draft': True}, 'status': 'approved'}); qa(U); take(U, True)
            put(U, 'out/seg_film.mp4', b'a picture that was rendered outside the build')
            blank = take(U, None, render=False)                # --skip-render on a picture no take vouches for: this take records nothing
            msg = refused(deliver, U, 'Approved', verbose=False)
            take(U, False)
            r = deliver(U, 'Approved', verbose=False)
            t('draft_mark' not in blank and 'pictures carry the Draft mark' in msg and r['file'] == 'Acme Monday Film.mp4',
              'a take that records nothing does not clear a mark an earlier take recorded: refused until the film is rendered again')
            if hasattr(TK, 'render_receipt'):
                # a build that stops before its take (an export that fails after the credit) leaves the film and the receipt of its render
                H = project('stopped', {'labels': {'draft': True}, 'status': 'approved'}); qa(H)
                put(H, 'out/seg_film.mp4', b'a picture with the mark'); TK.render_receipt(H, 'out/seg_film.mp4', True)
                put(H, 'out/Acme_Monday_Film_DRAFT_v3_square.mp4', b'an export of the film')
                msg = refused(deliver, H, 'Approved', verbose=False)
                msg_export = refused(deliver, H, 'Approved', film='out/Acme_Monday_Film_DRAFT_v3_square.mp4', verbose=False)
                TK.render_receipt(H, 'out/seg_film.mp4', False)      # rendered again, the status being approved (the fixture keeps its bytes)
                r = deliver(H, 'Approved', verbose=False)
                t("this film's pictures carry the Draft mark" in msg and 'Draft mark' not in msg_export and 'QA report on file is for' in msg_export
                  and r['file'] == 'Acme Monday Film.mp4',
                  'a film that no take names is refused when the receipt of its picture says the mark was drawn, and delivered after a new render; '
                  'a file that is not the film itself has no picture on record and is judged as before')
                L2 = project('later', {'labels': {'draft': True}, 'status': 'approved'}); qa(L2); take(L2, False)      # take 1: rendered as approved, no mark
                put(L2, 'out/seg_film.mp4', b'the picture of a later render, with the mark'); TK.render_receipt(L2, 'out/seg_film.mp4', True)
                msg = refused(deliver, L2, 'Approved', verbose=False)      # that render's build stopped before its take; the status was set by hand again
                kept = take(L2, None, render=False)
                t("this film's pictures carry the Draft mark" in msg and kept['draft_mark'] is True and 'Draft mark' in refused(deliver, L2, 'Approved', verbose=False),
                  'a picture rendered again with the mark after the take that said no mark: the receipt is the latest record, and the film is refused')
            else:
                print('  note  tools/takes.py beside this tool keeps no render receipt: the case of a build that stops before its take was not exercised')
            build_script = os.path.join(os.path.dirname(HERE), 'build_film.py')
            if os.path.isfile(build_script):
                # the same, with the record written by the build script beside this folder: its plan step, a render that is
                # stood in for (nothing is rendered, no browser starts) and its take, each in a project of its own
                import importlib.util
                made = [0]

                def built(name, cfg):
                    """A project that holds the build script and the tools/takes.py of this tree."""
                    G = project(name, cfg); qa(G)
                    shutil.copy2(build_script, os.path.join(G, 'build_film.py')); put(G, 'vo/film_phases.json', json.dumps({'total': 0.4}))
                    os.makedirs(os.path.join(G, 'tools')); shutil.copy2(os.path.join(HERE, 'takes.py'), os.path.join(G, 'tools', 'takes.py'))
                    return G

                def build(G, render, stops=False):
                    """(the take the build wrote, what it printed). render=False is a build with --skip-render. stops=True is a
                    build that stops after its render, as one does whose mix fails: it writes no take, and None stands for it."""
                    spec = importlib.util.spec_from_file_location('deliver_selftest_build', os.path.join(G, 'build_film.py'))
                    B, path = importlib.util.module_from_spec(spec), list(sys.path)
                    try:
                        with contextlib.redirect_stdout(io.StringIO()) as said:
                            spec.loader.exec_module(B)
                            B.run = B.run_receipt = B.head_fade_check = lambda *a, **k: None
                            B.plan()
                            if render:
                                made[0] += 1
                                put(G, 'out/seg_film.mp4', b'the picture of render ' + b'.' * made[0])
                                B.render()
                            if not stops:
                                B.take_ledger()
                    finally:
                        sys.path[:] = path                     # the build script puts its own folders on the module path
                    return (None if stops else TK.read(G)[-1]), said.getvalue()

                G = built('built', {'labels': {'draft': True}})
                first, said1 = build(G, True)                  # rendered while film.json says draft
                _write_cfg(G, {'status': 'Approved'})          # approved by hand, in capitals
                msg1 = refused(deliver, G, 'Approved', verbose=False)
                second, said2 = build(G, False)
                msg2 = refused(deliver, G, 'Approved', verbose=False)
                third, said3 = build(G, True)                  # rendered again: the build reads "Approved" as approved
                r = deliver(G, 'Approved', verbose=False)
                t(first.get('draft_mark') is True and 'Draft mark: the scene draws it' in said1 and first.get('picture', {}).get('file') == 'out/seg_film.mp4'
                  and second.get('draft_mark') is True and 'nothing was rendered' in said2 and 'the mark is in the picture' in said2
                  and third.get('draft_mark') is False and 'Draft mark' not in said3
                  and all('pictures carry the Draft mark' in m for m in (msg1, msg2)) and r['file'] == 'Acme Monday Film.mp4',
                  'the build script writes that record: true on a draft render, kept and said by a build with --skip-render, false on a render '
                  'under "Approved"; the delivery is refused twice and then made')
                if hasattr(TK, 'render_receipt'):
                    G2 = built('halted', {'labels': {'draft': True}})
                    build(G2, True, stops=True)                # the picture is rendered with the mark, then the build stops: no take
                    receipt = _json(os.path.join(G2, 'out', 'seg_film.render.json')) or {}
                    _write_cfg(G2, {'status': 'approved'})     # approved by hand before the film is finished
                    msg1 = refused(deliver, G2, 'Approved', verbose=False)
                    finished, said1 = build(G2, False)         # the build is finished with --skip-render
                    msg2 = refused(deliver, G2, 'Approved', verbose=False)
                    build(G2, True, stops=True)                # rendered again as approved; this build stops too
                    again, said2 = build(G2, False)
                    r = deliver(G2, 'Approved', verbose=False)
                    t(receipt.get('draft_mark') is True and receipt.get('picture', {}).get('file') == 'out/seg_film.mp4' and not TK.read(G2)[:-2]
                      and finished.get('draft_mark') is True and 'keeps what the render of' in said1 and 'the mark is in the picture' in said1
                      and all('pictures carry the Draft mark' in m for m in (msg1, msg2))
                      and again.get('draft_mark') is False and 'Draft mark' not in said2 and r['file'] == 'Acme Monday Film.mp4',
                      'a build that stops after its render leaves the receipt of that render: the film is refused before and after the build is '
                      'finished with --skip-render, and delivered once a new render, finished the same way, says no mark was drawn')
            else:
                print('  note  build_film.py is not beside this folder: the record was exercised with takes written by the selftest only')
        else:
            print('  note  tools/takes.py is not beside this tool: the take record of the Draft mark was not exercised')

        # ---- a cut-down: its own checks, its own title, its own release record; the long film's status is left alone
        CD = _cutdown()
        if CD is not None and hasattr(CD, 'cut_state'):
            K = project('cut', {'destination': 'public'}); qa(K)
            cut_rel = 'out/Acme_Monday_Film_exec_DRAFT_v1.mp4'
            cut_file = put(K, cut_rel, b'the cut-down of the film'); put(K, 'out/Acme_Monday_Film_exec_DRAFT_v1.srt', 'captions of the cut\n')
            put(K, 'out/cuts/exec/cut.json', json.dumps({'cut': 'exec', 'title': 'Acme Monday Film exec', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'output': cut_rel}))
            msg = refused(deliver, K, 'Approved', film=cut_rel, verbose=False)
            t('cut-down "exec"' in msg and 'QA report on file is for' not in msg, 'a cut-down is judged by its own checks, run again now: one that does not pass them is refused')
            KD = project('cutmark', {'labels': {'draft': True}}); qa(KD)      # a cut-down made from a picture that carries the Draft mark
            put(KD, cut_rel, b'the cut-down of a draft picture')
            put(KD, 'out/cuts/exec/cut.json', json.dumps({'cut': 'exec', 'title': 'Acme Monday Film exec', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'output': cut_rel}))
            msg = refused(deliver, KD, 'Approved', film=cut_rel, verbose=False)
            _write_cfg(KD, {'status': 'approved'})
            msg2 = refused(deliver, KD, 'Approved', film=cut_rel, verbose=False)
            t('Draft mark is in its picture and in this cut-down' in msg and 'Draft mark' not in msg2
              and 'build the film again (python build_film.py, not --skip-render) and the cut-down after it, run the checks again, then deliver' in msg
              and 'cut-down "exec"' in msg2 and os.path.isfile(os.path.join(KD, cut_rel)),
              'a cut-down made from a draft picture is refused in the same way; once the film is approved the cut is judged by its own checks')
            if TK is not None:
                KR = project('cutrec', {'labels': {'draft': True}, 'status': 'approved'}); qa(KR)
                take(KR, True)                                 # the film was rendered as a draft; the status was set by hand afterwards
                put(KR, cut_rel, b'the cut-down of a picture that carries the mark')
                put(KR, 'out/cuts/exec/cut.json', json.dumps({'cut': 'exec', 'title': 'Acme Monday Film exec', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4', 'output': cut_rel}))
                msg = refused(deliver, KR, 'Approved', film=cut_rel, verbose=False)
                take(KR, False)                                # the film rendered again as approved: the cut is now judged by its own checks
                msg2 = refused(deliver, KR, 'Approved', film=cut_rel, verbose=False)
                _write_cfg(KR, {'status': 'draft'})            # the status set back with no render: the cut is not delivered either
                msg3 = refused(deliver, KR, 'Approved', film=cut_rel, verbose=False)
                t("this cut-down's pictures carry the Draft mark" in msg and 'Render the film again (python build_film.py, not --skip-render), build the cut-down again' in msg
                  and 'Draft mark' not in msg2 and 'cut-down "exec"' in msg2 and 'the film is still a draft, and so is this cut-down of it' in msg3
                  and os.path.isfile(os.path.join(KR, cut_rel)),
                  'a cut-down of a film whose take says the mark was drawn is refused the same way, whatever film.json says now')
                if hasattr(TK, 'render_receipt'):
                    KS = project('cutstop', {'labels': {'draft': True}, 'status': 'approved'}); qa(KS)      # the film's build stopped before its take
                    put(KS, 'out/seg_film.mp4', b'a picture with the mark'); TK.render_receipt(KS, 'out/seg_film.mp4', True)
                    put(KS, cut_rel, b'the cut-down of that picture')
                    put(KS, 'out/cuts/exec/cut.json', json.dumps({'cut': 'exec', 'title': 'Acme Monday Film exec', 'film': 'out/Acme_Monday_Film_DRAFT_v3.mp4',
                                                                  'picture': 'out/seg_film.mp4', 'output': cut_rel}))
                    msg = refused(deliver, KS, 'Approved', film=cut_rel, verbose=False)
                    t("this cut-down's pictures carry the Draft mark" in msg and os.path.isfile(os.path.join(KS, cut_rel)),
                      'a cut-down of a film that no take names is refused when the receipt of the picture it was cut from says the mark was drawn')
            real_state = CD.cut_state
            try:
                CD.cut_state = lambda project, film: (True, '9 checks pass on the cut-down "exec", run now') if CD.record_for(project, film)[1] else None
                put(K, 'out/release_check.json', json.dumps(dict(rc, sha256=sha256_file(cut_file))))      # the place of the long film's record
                msg = refused(deliver, K, 'Approved', film=cut_rel, verbose=False)
                t('no release check on file' in msg and '--film ' + cut_rel in msg, 'a public cut-down needs its own release check: the record in out/ is the long film\'s')
                put(K, 'out/cuts/exec/release_check.json', json.dumps(dict(rc, sha256=sha256_file(cut_file))))
                r = deliver(K, 'The short cut is approved', film=cut_rel, verbose=False)
                # a cut-down of a film with no delivery block: the cut's own title and --dir are enough, and the film's status stays
                KN = os.path.join(td, 'cut_plain'); put(KN, 'film.json', json.dumps({'name': 'film'}, indent=1)); put(KN, 'out/film.mp4', b'the long film')
                put(KN, 'out/Acme_Short_DRAFT_v1.mp4', b'a cut-down that carries the draft name of its own title')
                put(KN, 'out/cuts/short/cut.json', json.dumps({'cut': 'short', 'title': 'Acme Short', 'film': 'out/film.mp4', 'output': 'out/Acme_Short_DRAFT_v1.mp4'}))
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = main(['--project', KN, '--approved-by', 'Approved', '--film', 'out/Acme_Short_DRAFT_v1.mp4', '--dir', '../deliveries_cut_plain'])
                t(code == 0 and os.path.isfile(os.path.join(td, 'deliveries_cut_plain', 'Acme Short.mp4')) and 'status' not in _json(os.path.join(KN, 'film.json')),
                  'a cut-down of a film with no delivery block is delivered with --dir alone, under its own title, and film.json gains no "status" (exit %s)' % code)
            finally:
                CD.cut_state = real_state
            DK = os.path.join(td, 'deliveries_cut')
            t(r['file'] == 'Acme Monday Film exec.mp4' and r['cut'] == 'exec' and r['version'] == 1 and os.path.isfile(os.path.join(DK, 'Acme Monday Film exec.mp4'))
              and os.path.isfile(os.path.join(DK, 'Acme Monday Film exec.srt')) and not os.path.exists(os.path.join(DK, 'Acme Monday Film.mp4')),
              'a cut-down is delivered under its own title, with its captions')
            t(os.path.isfile(os.path.join(K, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')) and _json(os.path.join(K, 'film.json'))['status'] == 'draft'
              and '| cut-down | `exec` of `out/Acme_Monday_Film_DRAFT_v3.mp4`' in open(os.path.join(DK, NOTES), encoding='utf-8').read(),
              'delivering a cut-down leaves the long film in out/ and its "status" as it was')
        else:
            print('  note  tools/cutdown.py is not beside this tool: the cut-down cases were not exercised')

        # ---- which file is the film: only its delivery sets "status": "approved"
        N = os.path.join(td, 'plain'); put(N, 'film.json', json.dumps({'name': 'film'}, indent=1)); put(N, 'out/film.mp4', b'a film under the output name of 5.2.6')
        qa(N, film='out/film.mp4')
        r = deliver(N, 'Approved', film='out/film.mp4', ddir='../deliveries_plain', title='Acme Plain Film', verbose=False)
        t(r['file'] == 'Acme Plain Film.mp4' and _json(os.path.join(N, 'film.json'))['status'] == 'approved',
          'a film.json with no "output": the film named by --film is the film itself (out/<name>.mp4), and its delivery sets the status')
        t(own_film(N, {}, os.path.join(N, 'out', 'T_DRAFT_v1.mp4'), 'out/T_DRAFT_v1.mp4') and not own_film(N, {'name': 'film', 'output': 'out/a.mp4'}, os.path.join(N, 'out', 'film.mp4'), 'out/film.mp4')
          and not own_film(N, {'name': 'film'}, os.path.join(N, 'out', 'film_ja.mp4')) and not own_film(N, {'name': 'film'}, os.path.join(N, 'out', 'film_linkedin.mp4')),
          'the film itself is film.json "output", else the draft name or out/<name>.mp4; a variant and an export are other files')
        put(N, 'out/camera_curves.json', json.dumps({'policy': 'establish-push', 'shots': [{'shot': 'q@14.00', 'allow_push': 'the owner asked to see the composer closer'}]}))
        t(allowed_pushes(N) == [] and allowed_pushes(os.path.join(td, 'nowhere')) == [], 'allowed pushes are listed for a locked film only: on any other film every push is allowed')

        # ---- one delivery
        qa(A)
        dup1 = put(A, 'out/Acme_Monday_Film_DRAFT_v3_copy.mp4', b'the approved picture and sound')
        dup2 = put(A, '.history/takes/003/Acme_Monday_Film_DRAFT_v3.mp4', b'the approved picture and sound')
        put(A, 'out/Acme_Monday_Film_DRAFT_v2.mp4', b'an earlier draft'); put(A, 'out/Acme_Monday_Film_DRAFT_v3_linkedin.mp4', b'an export made from the draft')
        sha = sha256_file(film)
        # what a v5.3 project adds to the notes: allowed pushes, standing preferences, the sound section, the poster frames
        put(A, 'out/camera_curves.json', json.dumps({'policy': 'locked', 'shots': [{'shot': 'nb@7.40', 'allow_push': None}, {'shot': 'q@14.00', 'allow_push': 'the owner asked to see the composer closer'}]}))
        put(A, 'out/prefs_applied.json', json.dumps({'written': '2026-12-07 09:00', 'in_effect': [{'kind': 'term', 'target': 'glossary.json terms'}], 'overridden': [], 'held': [], 'text_only': 0}))
        put(A, 'audio/sound_sheet.py', 'def delivery_lines(project, film=None, level=2):\n    return ["#" * level + " Sound", "", "The sound was measured, not auditioned: nobody has confirmed listening to this film."]\n')
        put(A, 'out/Acme_Monday_Film_DRAFT_v3_poster_1920x1080.png', b'poster, large'); put(A, 'out/Acme_Monday_Film_DRAFT_v3_poster_1280x720.png', b'poster, small')
        dry = deliver(A, 'Approved, move it', dry=True, verbose=False)
        t(dry.get('dry') and os.path.isfile(film) and not os.path.exists(os.path.join(td, 'deliveries_a')), '--dry moves nothing')
        r = deliver(A, 'Approved, move it', verbose=False)
        D = os.path.join(td, 'deliveries_a')
        t(not os.path.exists(film) and os.path.isfile(os.path.join(D, 'Acme Monday Film.mp4')) and sha256_file(os.path.join(D, 'Acme Monday Film.mp4')) == sha == r['sha256'],
          'the film MOVED under its clean title: gone from out/, in the delivery folder with the same sha256')
        t(os.path.isfile(os.path.join(D, 'Acme Monday Film.srt')) and not os.path.exists(os.path.join(A, 'out', 'Acme_Monday_Film_DRAFT_v3.srt')) and r['captions'] == ['Acme Monday Film.srt'], 'its captions moved with it')
        notes = open(os.path.join(D, NOTES), encoding='utf-8').read()
        t(all(x in notes for x in ('# Delivery notes', '## Acme Monday Film: approved', '| approved by | "Approved, move it"', '| sha256 | `%s` |' % sha, '| draft | `Acme_Monday_Film_DRAFT_v3.mp4` (version 3)',
                                   '| QA | 1 gate passes, full profile', '### What is real, rebuilt and synthetic', '### Other copies')), 'DELIVERY.md records the approval, the sha256, the QA state and what is real')
        t(sorted(r['other_copies']) == ['.history/takes/003/Acme_Monday_Film_DRAFT_v3.mp4', 'out/Acme_Monday_Film_DRAFT_v3_copy.mp4'] and all(os.path.isfile(x) for x in (dup1, dup2))
          and 'out/Acme_Monday_Film_DRAFT_v3_copy.mp4' in notes and 'Acme_Monday_Film_DRAFT_v2.mp4' in notes and 'Acme_Monday_Film_DRAFT_v3_linkedin.mp4' in notes,
          'two other copies with the same bytes are listed and left alone; the older draft and the export are named as left in the project')
        doc = _json(os.path.join(A, 'out', 'delivery.json'))
        t(_json(os.path.join(A, 'film.json'))['status'] == 'approved' and len(doc['deliveries']) == 1 and doc['deliveries'][0]['approved_by'] == 'Approved, move it' and draft_output(A) is None,
          'film.json says approved; out/delivery.json holds the record')
        t('| allowed camera pushes | `q@14.00`: the owner asked to see the composer closer |' in notes and 'nb@7.40' not in notes
          and r['allowed_pushes'] == [{'shot': 'q@14.00', 'reason': 'the owner asked to see the composer closer'}],
          'DELIVERY.md and the record list every camera push the owner allowed on a locked film, with its reason')
        t('### Standing preferences' in notes and '| in effect | 1: term (1) |' in notes and '### Sound' in notes and 'measured, not auditioned' in notes
          and notes.index('### What is real') < notes.index('### Standing preferences') < notes.index('### Sound') < notes.index('### Other copies'),
          'DELIVERY.md carries the standing preferences applied and the section "Sound", after what is real and before the other copies')
        t(sorted(os.listdir(D)) == sorted(['Acme Monday Film.mp4', 'Acme Monday Film.srt', 'Acme Monday Film poster 1920x1080.png', 'Acme Monday Film poster 1280x720.png', NOTES])
          and not [f for f in os.listdir(os.path.join(A, 'out')) if '_poster_' in f] and r['posters'] == ['Acme Monday Film poster 1280x720.png', 'Acme Monday Film poster 1920x1080.png']
          and '| poster | `Acme Monday Film poster 1280x720.png`, `Acme Monday Film poster 1920x1080.png` |' in notes,
          'the poster frames beside the draft moved with the film, under its title')
        for stale in ('out/camera_curves.json', 'out/prefs_applied.json', 'audio/sound_sheet.py'):
            os.remove(os.path.join(A, stale))
        t(deliver(A, 'Approved, move it', verbose=False)['sha256'] == sha, 'run again with the film already delivered: it says so and changes nothing')

        # ---- the next version: same title
        _write_cfg(A, {'output': 'out/Acme_Monday_Film_DRAFT_v4.mp4', 'status': 'draft'})
        put(A, 'out/Acme_Monday_Film_DRAFT_v4.mp4', b'version four'); put(A, 'out/Acme_Monday_Film_DRAFT_v4.srt', 'v4 captions\n'); qa(A, film='out/Acme_Monday_Film_DRAFT_v4.mp4')
        t('--supersede' in refused(deliver, A, 'v4 approved', verbose=False) and os.path.isfile(os.path.join(A, 'out', 'Acme_Monday_Film_DRAFT_v4.mp4')), 'a file of the same title is in the folder: refused until --supersede')
        r = deliver(A, 'v4 approved', supersede=True, verbose=False)
        old = os.path.join(D, 'Older versions (superseded %s)' % datetime.date.today().isoformat())
        t(sha256_file(os.path.join(D, 'Acme Monday Film.mp4')) == r['sha256'] and sha256_file(os.path.join(old, 'Acme Monday Film.mp4')) == sha and os.path.isfile(os.path.join(old, 'Acme Monday Film.srt'))
          and open(os.path.join(D, NOTES), encoding='utf-8').read().count('## Acme Monday Film: approved') == 2, '--supersede moves the older film and its captions into "Older versions"; nothing is deleted; the notes keep both approvals')
        t(os.path.isfile(os.path.join(old, 'Acme Monday Film poster 1920x1080.png')) and not [f for f in os.listdir(D) if ' poster ' in f] and 'posters' not in r,
          'the poster frames of the older version step aside with it: none is left beside a film it was not taken from')

        # ---- another volume: the bytes travel, and the source goes only after the copy is proven
        X = project('x', {}); qa(X)
        DX = os.path.join(td, 'deliveries_x')
        os.makedirs(os.path.join(DX, NOTES))                   # DELIVERY.md cannot be written to (here: it is a folder; in life: open in an editor that locks it)
        real_rename = os.rename
        try:
            os.rename = lambda a, b: (_ for _ in ()).throw(OSError(errno.EXDEV, 'another volume'))
            r = deliver(X, 'Approved', verbose=False)
        finally:
            os.rename = real_rename
        t(os.path.isfile(os.path.join(DX, 'Acme Monday Film.mp4')) and not os.path.exists(os.path.join(X, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')) and not [f for f in os.listdir(DX) if f.endswith('.part')]
          and sha256_file(os.path.join(DX, 'Acme Monday Film.mp4')) == r['sha256'], 'across volumes the film still ends in one place, verified, with no .part left')
        other = [f for f in os.listdir(DX) if f.startswith('DELIVERY (') and f.endswith('.md')]
        t(len(other) == 1 and '"Approved"' in open(os.path.join(DX, other[0]), encoding='utf-8').read() and _json(os.path.join(X, 'out', 'delivery.json'))['deliveries'][0]['sha256'] == r['sha256'],
          'when DELIVERY.md cannot be written the approval goes into a dated notes file and the project still has its record')
        Y = project('y', {}); qa(Y)
        try:
            os.rename = lambda a, b: (_ for _ in ()).throw(PermissionError(errno.EACCES, 'Permission denied'))
            msg = refused(deliver, Y, 'Approved', verbose=False)
        finally:
            os.rename = real_rename
        t('could not be moved' in msg and os.path.isfile(os.path.join(Y, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')) and not os.path.exists(os.path.join(td, 'deliveries_y', 'Acme Monday Film.mp4'))
          and _json(os.path.join(Y, 'film.json'))['status'] == 'draft', 'a draft that another program holds open is not copied: refused, nothing moved, still a draft')
        t(open(os.path.join(D, NOTES), encoding='utf-8').read().count('# Delivery notes') == 1, 'DELIVERY.md carries its heading once, however many films are approved')
        # ---- a delivery that fails half-way leaves the folder as it found it; a caption file that will not move does not undo a delivery
        Z = project('z', {}); qa(Z)
        DZ = os.path.join(td, 'deliveries_z'); put(DZ, 'Acme Monday Film.mp4', b'the version delivered last month'); put(DZ, 'Acme Monday Film.srt', 'last month\'s captions\n')
        zfilm, zsrt = os.path.join(Z, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4'), os.path.join(Z, 'out', 'Acme_Monday_Film_DRAFT_v3.srt')
        held = lambda path: (lambda a, b: (_ for _ in ()).throw(PermissionError(errno.EACCES, 'Permission denied')) if os.path.abspath(a) == os.path.abspath(path) else real_rename(a, b))
        try:
            os.rename = held(zfilm)
            msg = refused(deliver, Z, 'Approved', supersede=True, verbose=False)
        finally:
            os.rename = real_rename
        t('could not be moved' in msg and open(os.path.join(DZ, 'Acme Monday Film.mp4'), 'rb').read() == b'the version delivered last month' and os.path.isfile(os.path.join(DZ, 'Acme Monday Film.srt'))
          and not [d for d in os.listdir(DZ) if d.startswith('Older versions')] and os.path.isfile(zfilm) and _json(os.path.join(Z, 'film.json'))['status'] == 'draft',
          '--supersede with a draft that will not move: the older film is back under its title, and nothing else changed')
        try:
            os.rename = held(zsrt)
            r = deliver(Z, 'Approved', supersede=True, verbose=False)
        finally:
            os.rename = real_rename
        t(r['captions'] == [] and len(r['captions_left']) == 1 and os.path.isfile(zsrt) and sha256_file(os.path.join(DZ, 'Acme Monday Film.mp4')) == r['sha256']
          and _json(os.path.join(Z, 'film.json'))['status'] == 'approved' and 'captions not moved' in open(os.path.join(DZ, NOTES), encoding='utf-8').read(),
          'a caption file that will not move is named in the notes; the film is delivered and on record')

        # ---- a run that is stopped: the delivery is on record as pending before the film moves, and the next run finishes it
        g, real_move = globals(), move_verified

        def stop_after_film(src, dst, sha):                    # the run is stopped at the keyboard the moment the film has moved
            real_move(src, dst, sha)
            raise KeyboardInterrupt

        def stopped_run(Q, words, fn_name, stub):
            """One delivery with a function of this tool replaced by `stub`; True when the run was stopped at the keyboard."""
            real = g[fn_name]
            try:
                g[fn_name] = stub
                try:
                    deliver(Q, words, verbose=False)
                except KeyboardInterrupt:
                    return True
            finally:
                g[fn_name] = real
            return False
        STOP = project('stop', {}); qa(STOP)
        put(STOP, 'out/Acme_Monday_Film_DRAFT_v3_poster_1280x720.png', b'poster')
        DI, ifilm = os.path.join(td, 'deliveries_stop'), os.path.join(STOP, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4')
        isha = sha256_file(ifilm)
        stopped = stopped_run(STOP, 'Approved, ship it', 'move_verified', stop_after_film)
        doc = _json(os.path.join(STOP, 'out', 'delivery.json'))
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            status(STOP)
        t(stopped and not os.path.exists(ifilm) and sha256_file(os.path.join(DI, 'Acme Monday Film.mp4')) == isha and os.path.isfile(os.path.join(STOP, 'out', 'Acme_Monday_Film_DRAFT_v3.srt'))
          and doc['deliveries'] == [] and doc['pending']['sha256'] == isha and doc['pending']['approved_by'] == 'Approved, ship it' and not os.path.exists(os.path.join(DI, NOTES))
          and _json(os.path.join(STOP, 'film.json'))['status'] == 'draft' and 'pending    Acme Monday Film.mp4' in buf.getvalue() and 'run the same delivery again' in buf.getvalue(),
          'a run that is stopped after the film has moved leaves the delivery on record as pending, and status says so')
        dry = deliver(STOP, 'Approved again', dry=True, verbose=False)
        still = _json(os.path.join(STOP, 'out', 'delivery.json'))
        r = deliver(STOP, 'Approved again', verbose=False)
        doc = _json(os.path.join(STOP, 'out', 'delivery.json'))
        notes_i = open(os.path.join(DI, NOTES), encoding='utf-8').read()
        t(dry.get('dry') and 'pending' in still and still['deliveries'] == [] and r['sha256'] == isha and r['approved_by'] == 'Approved, ship it' and r['captions'] == ['Acme Monday Film.srt']
          and r['posters'] == ['Acme Monday Film poster 1280x720.png'] and os.path.isfile(os.path.join(DI, 'Acme Monday Film.srt')) and 'pending' not in doc and len(doc['deliveries']) == 1
          and _json(os.path.join(STOP, 'film.json'))['status'] == 'approved' and notes_i.count('## Acme Monday Film: approved') == 1 and '| approved by | "Approved, ship it"' in notes_i,
          'the next run finishes that delivery from the pending record: the captions and the poster follow, and the approval is written once, in the words given when the film moved')
        again = deliver(STOP, 'Approved again', verbose=False)
        t(again['sha256'] == isha and len(_json(os.path.join(STOP, 'out', 'delivery.json'))['deliveries']) == 1 and open(os.path.join(DI, NOTES), encoding='utf-8').read() == notes_i,
          'a third run says the film is already delivered and changes nothing')

        def stop_in(name, fn_name, nth):
            """A delivery of a new project, stopped at the keyboard at the nth call of one of this tool's functions, then
            run again. -> (what the stopped run left, what the second run left)."""
            Q = project(name, {}); qa(Q)
            real, calls = g[fn_name], []

            def stub(*a, **kw):
                calls.append(1)
                if len(calls) == nth:
                    raise KeyboardInterrupt
                return real(*a, **kw)
            halted = stopped_run(Q, 'Approved', fn_name, stub)
            mid, notes_q = _json(os.path.join(Q, 'out', 'delivery.json')), os.path.join(td, 'deliveries_' + name, NOTES)
            left = (halted, 'pending' in mid, len(mid['deliveries']), os.path.exists(notes_q), _json(os.path.join(Q, 'film.json'))['status'])
            deliver(Q, 'Approved', verbose=False)
            end = _json(os.path.join(Q, 'out', 'delivery.json'))
            return left, ('pending' in end, len(end['deliveries']), open(notes_q, encoding='utf-8').read().count('## Acme Monday Film: approved'),
                          _json(os.path.join(Q, 'film.json'))['status'], os.path.isfile(os.path.join(td, 'deliveries_' + name, 'Acme Monday Film.srt')))
        whole = (False, 1, 1, 'approved', True)
        s1, s2, s3 = stop_in('stop_record', '_save', 2), stop_in('stop_status', '_write_cfg', 1), stop_in('stop_last', '_save', 3)
        t(s1 == ((True, True, 0, False, 'draft'), whole) and s2 == ((True, True, 1, False, 'draft'), whole) and s3 == ((True, True, 1, True, 'approved'), whole),
          'stopped before the record is written, before the status is set, or after the notes: the next run finishes the delivery, with one record and one approval in the notes')
        T2 = project('twice', {}); qa(T2)
        tfilm, DT = os.path.join(T2, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4'), os.path.join(td, 'deliveries_twice')
        stopped_run(T2, 'Approved', 'move_verified', stop_after_film)
        shutil.copyfile(os.path.join(DT, 'Acme Monday Film.mp4'), tfilm); qa(T2)      # as a move to another volume leaves it when it stops before the draft is removed
        r = deliver(T2, 'Approved, second run', verbose=False)
        doc = _json(os.path.join(T2, 'out', 'delivery.json'))
        t(not os.path.exists(tfilm) and r['approved_by'] == 'Approved, second run' and r['other_copies'] == [] and len(doc['deliveries']) == 1 and 'pending' not in doc
          and open(os.path.join(DT, NOTES), encoding='utf-8').read().count('## Acme Monday Film: approved') == 1,
          'a draft and a delivered file that both hold the bytes of the pending record: the checks run again, the draft is removed and the delivery is finished')
        LOST = project('orphan', {}, film=None); qa(LOST)
        put(os.path.join(td, 'deliveries_orphan'), 'Acme Monday Film.mp4', b'a film that was moved here by hand')
        msg = refused(deliver, LOST, 'Approved', verbose=False)
        t('no delivery of it on record' in msg and 'move it and its captions back to out/ as Acme_Monday_Film_DRAFT_v3.mp4' in msg and not os.path.exists(os.path.join(LOST, 'out', 'delivery.json'))
          and _json(os.path.join(LOST, 'film.json'))['status'] == 'draft' and not os.path.exists(os.path.join(td, 'deliveries_orphan', NOTES)),
          'a file in the delivery folder that no record names is never adopted: refused, with how to put it back so that the checks run on it')
        B = project('badrecord', {}); qa(B)
        put(B, 'out/delivery.json', '{"deliveries": {"a": 1}}')
        msg = refused(deliver, B, 'Approved', verbose=False)
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            status(B)
        t('not a record this tool can add to' in msg and 'Nothing was moved' in msg and os.path.isfile(os.path.join(B, 'out', 'Acme_Monday_Film_DRAFT_v3.mp4'))
          and not os.path.exists(os.path.join(td, 'deliveries_badrecord')) and 'record     out/delivery.json is not a record' in buf.getvalue(),
          'an out/delivery.json that cannot take a record refuses the delivery before anything moves, and status names it')

        # ---- a copy in a folder given with --also is named from that folder, never by its whole path
        W2 = project('also', {}); qa(W2)
        outside, other_out = os.path.join(td, 'outside media'), os.path.join(td, 'another film', 'out')
        found = [put(outside, 'review copy.mp4', b'the approved picture and sound'), put(outside, 'nested/deeper/second copy.mp4', b'the approved picture and sound'),
                 put(other_out, 'Acme_Monday_Film_DRAFT_v3.mp4', b'the approved picture and sound')]
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            r = deliver(W2, 'Approved', also=[outside + os.sep, other_out])
        notes_w = open(os.path.join(td, 'deliveries_also', NOTES), encoding='utf-8').read()
        record_w = open(os.path.join(W2, 'out', 'delivery.json'), encoding='utf-8').read()
        t(sorted(r['other_copies']) == ['out/Acme_Monday_Film_DRAFT_v3.mp4', 'outside media/nested/deeper/second copy.mp4', 'outside media/review copy.mp4']
          and sorted(r['copies_in_also_folders']) == sorted(r['other_copies']) and all('- `%s` (in a folder given with --also)' % c in notes_w for c in r['other_copies'])
          and os.path.basename(td) not in notes_w and os.path.basename(td) not in record_w and all(os.path.abspath(c) in buf.getvalue() for c in found),
          'copies under an --also folder are named <that folder>/<path inside it> in DELIVERY.md and in the record and marked as lying there: no whole path in either; the console prints the whole path')
        home = os.path.abspath(os.path.expanduser('~'))
        named = lambda path, also: _copy_name(path, os.path.join(td, 'p'), os.path.join(td, 'd'), also)
        t(named(os.path.join(home, 'Desktop', 'review', 'x.mp4'), [home]) == ('~/Desktop/review/x.mp4', 'also')
          and named(os.path.join(home, 'Desktop', 'x.mp4'), [os.path.dirname(home)]) == ('~/Desktop/x.mp4', 'also')
          and named(os.path.join(home, 'Desktop', 'rev', 'x.mp4'), [os.path.join(home, 'Desktop')]) == ('Desktop/rev/x.mp4', 'also')
          and named(os.path.join(td, 'a', 'b', 'c', 'x.mp4'), [os.path.join(td, 'a'), os.path.join(td, 'a', 'b') + os.sep]) == ('b/c/x.mp4', 'also')
          and named(os.path.join(td, 'p', 'out', 'x.mp4'), [os.path.join(td, 'p', 'out')]) == ('out/x.mp4', 'project')
          and named(os.path.join(td, 'd', 'Older versions', 'x.mp4'), []) == ('Older versions/x.mp4', 'delivery')
          and named(os.path.join(td, 'elsewhere', 'x.mp4'), []) == ('x.mp4', 'also'),
          'the home folder, or a folder above it, given with --also is written ~; the innermost --also folder names the copy; a copy inside the project or the delivery folder is named from there')

        # ---- --project: a path that is not a folder is refused, and the film around it is never the one that moves
        missing, held = os.path.join(A, 'copies', 'acme-generik'), lambda: (sorted(os.listdir(A)), sorted(os.listdir(os.path.join(A, 'out'))), open(os.path.join(A, 'film.json'), 'rb').read())
        was = held()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            codes = (main(['--project', missing, '--approved-by', 'Approved', '--dry']), main(['status', '--project', missing]), main(['draft', '--project', missing, '--next', '--write']),
                     main(['status', '--project', os.path.join(A, 'out')]))
        t(codes == (2, 2, 2, 0) and err.getvalue().count('is not a folder (--project DIR)') == 3 and held() == was,
          'a --project that is not a folder is refused (exit 2) and nothing is written; a folder inside the film, its out/ for example, stands for the film')
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            code = status(A)
        t(code == 0 and 'delivered  Acme Monday Film.mp4' in buf.getvalue() and 'approved' in buf.getvalue(), 'status lists what was delivered')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('deliver selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
