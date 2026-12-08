# -*- coding: utf-8 -*-
"""export.py — delivery presets derived from the MASTERED film (v4, media area). Never a second render.

    python tools/export.py [--project DIR] [--film out/X.mp4] --preset linkedin,booth_loop [--all] [--seconds 12]
                           [--fill band|crop|reflow|auto] [--burn-ass] [--with-source] [--json]
    python tools/export.py --selftest
    python tools/export.py --selftest-honesty       only the rows that need no film (a few seconds): the v5.3 DELIVERY.md
                                                    section and sentence, what a share pack never carries, --project
    --project names the film's folder or a folder inside it. A --project that is not a folder is refused (exit 2): it
    is never looked up in the folders above it, in the working folder or beside this tool.

Every preset reads build_film.py's outputs — the credited film, out/master_<name>.wav (24-bit, -16 LUFS) and the
.srt — and writes next to the film as  <stem>_<preset>_<YYYY-MM-DD>_<HH-MM-SS>.<ext>  plus a stable  <stem>_<preset>.<ext>
copy. Every MP4 goes through credit.check and a loudness probe before it is kept; the ledger (media.jsonl, when
present) gets one `deliverable` record per output with the preset, target LUFS and measured values.

  booth_loop     film + 1.0 s loop pad (last frame held, dipping to black over the final 0.6 s) so a looping booth player
                 restarts on the scene's own head fade; audio padded with silence. Also writes *_silent.mp4 (no audio
                 stream) for booth screens that run muted. CRF 17, AAC 192k, faststart. -16 LUFS.
  linkedin       1080p H.264 High CRF 18, AAC 192k, faststart, -16 LUFS (narration target); WARNS when > 10 min.
  youtube        the CRF 17 master picture (stream-copied when it already is H.264 — no generation loss), audio
                 re-mastered from the WAV to -14 LUFS / TP -1.5 (two-pass linear, refuses dynamic), AAC 256k.
  vertical_9x16  1080x1920. --fill band (default): the 16:9 picture at 1080 px wide (1080x608) centred inside
                 title-safe over a blurred, darkened fill of itself; --fill crop: a smart 9:16 crop whose x-centre is
                 where the picture's edge energy lives; --fill reflow: the crop window FOLLOWS the camera — the per-frame
                 rects lib/stage.js wrote to out/stage_reflow_9x16.json (node scenes/lib/stage.js --reflow 9:16 --track
                 out/camera_curves.json --total <END> --out out/stage_reflow_9x16.json) drive ffmpeg's crop filter through a
                 sendcmd table (one line per frame whose rect moved), then scale to the canvas; --fill auto: reflow when
                 that file exists, band otherwise. The credit is re-stamped for the new canvas and checked; a *.captions.md
                 note says where burned-in text now sits and where to re-place the SRT.
                 WHY SENDCMD: a zoompan expression table for a 100 s film is ~3000 terms and overruns the Windows command
                 line (and zoompan re-times frames); a second render pass on a crop lane would break "never a second
                 render" — the mastered film is the only picture source. sendcmd + crop is one pass, frame-exact, and the
                 table is a file. Rects are stage px (1280x720) x 1.5 for the 1080p master; widths are rounded even.
  square_1x1     1080x1080, same fill modes (reflow reads out/stage_reflow_1x1.json), credit re-stamped and checked.
  burn_ass       the film with the .ass sidecar (tools/captions_ass.py: per-word karaoke timing, kinetic alpha ramps) burned
                 in by libass — for players without subtitle support when the film was rendered with captions.burn false.
                 Same crf 17 picture, -16 LUFS, credit checked. --burn-ass adds it to any preset list.
  booth_loop     dips to the skin's head-fade plate (film.json "skin" → the `black` token) instead of pure black, so a
                 light-skin film loops through its own paper; both seam frames are measured and recorded.
                 --closure hardcut (v5.1): instead of a dip, find the frame near the end and the frame near the start whose
                 strongest vertical edges line up — the Sobel column profile (sum of |horizontal gradient| per column) of every
                 candidate last frame (final 1.0 s) correlated with every candidate first frame (opening 1.0 s) — and cut the loop
                 there: the film is trimmed to [first, last) with no pad and no dip, so a looping player restarts on a
                 picture that matches. The match score (0–1) is reported; under --closure-min (0.6) the dip is kept as the
                 fallback and the record says why.
  gif_teaser     first N s (default 12) + a 1.5 s hold on the credit frame; 15 fps, 960 px wide, two-pass palette
                 (palettegen → paletteuse), no audio.
  share_pack     <stem>_share_<date>.zip: film, preset variants present, .srt / .vtt / .ass sidecars, out/chapters.vtt +
                 chapters_youtube.txt + timeline.md (tools/chapters.py), media_index.md, claims.json, out/review/review_notes.json,
                 generated DELIVERY.md (duration, size, loudness, credit, the YouTube chapters block to paste into the
                 description, the reviewer-notes table — every whole-cut note with accepted / rejected and why — and what
                 feedback is wanted); --with-source adds the authored set. NEVER recording.mp4, broll/, vo/, .history/, out/seg_*,
                 nor the events file of the recording session (events*.jsonl, *.events.jsonl) and its copy for the scene,
                 scenes/events_data.js: it holds what was typed. DELIVERY.md says when that copy was left out.
                 Refuses on a licence UNKNOWN or a hygiene regex hit (qa.json) in any included text file. A pattern that
                 lists names matches its own text in qa.json: the qa.json in a --with-source pack is written without
                 the "hygiene_patterns" entries that match their own text (packed_qa), the scan reads that copy with
                 every pattern, and DELIVERY.md gives the number left out. The project's qa.json is not rewritten.
                 v5.3: DELIVERY.md carries the section "What is real, rebuilt and synthetic" (honesty_section): which
                 beats are recorded on the product and which are built for the film, the third-party footage with what
                 it shows and stands for, the voices and who they may be shown to, the data label, the status of the
                 figures, the invented names. Its closing sentence follows film.json "labels" (labels_sentence); a
                 project without "labels" keeps the 5.2.6 sentence word for word. Third-party footage with a licence
                 UNKNOWN refuses the pack like any other UNKNOWN licence, and a media.jsonl that still holds a speech
                 provider's configuration from 5.2.6 goes into a --with-source pack scrubbed (tools/ledger.py scrub_text).
                 The pack also carries out/sound_sheet.txt and out/wording_sheet.md when they exist; DELIVERY.md gets
                 the table "Standing preferences" when tools/prefs.py applied any (ids, kinds and keys only) and, in a
                 project with audio/sound_sheet.py, the section "Sound" and a `listening` row among the decisions:
                 measured, not auditioned, unless a person confirmed listening to this build. --with-source also
                 packs grade_groups.json and looks/ (the grade groups and the project's own recipes).

A CUT-DOWN (--film <a file tools/cutdown.py built>) takes its sound from its own master, out/cuts/<name>/master.wav,
never from out/master_<name>.wav, which is the long film's; without that file the sound inside the cut is used.
--fill reflow is refused for it and --fill auto means band, because out/stage_reflow_*.json is on the long film's
clock; its share pack leaves out the chapters, the timeline, the sound sheet and the wording sheet for the same reason.
A SECOND-LANGUAGE CUT (--film <the output of a film.json "variants" entry>) takes its sound from its own master,
out/master_<its name>.wav (build_film.py --variant writes it), never from the source film's; without that file the
sound inside the variant is used. Its share pack leaves out the same files: they are the source film's. The reflow
table in out/ follows the camera of the film built last, so reframe a variant straight after its own build.
A SPAN or a review patch (tools/span.py) is refused: an export is made from the film of one full render.
A FILM WITH THE DRAFT MARK is exported, with a warning. When the build's record says the scene drew the Draft mark on
the film's pictures (tools/takes.py film_mark: the newest take of the file, or the render receipt of its picture when
a build stopped before its take; for a cut-down, the record of the film it was cut from), every preset prints
'warn: this export carries the Draft mark; export again after the approved render' and its record in
<stem>_exports.json carries "draft_mark": true. Nothing is refused: a draft export is review material, not the film
to deliver. The closing sentence of DELIVERY.md names the draft tag only while film.json still asks for it ("labels":
{"draft": true} and a "status" other than approved, read trimmed and without regard to capitals, as the scene reads it).
An export made after the status was set to approved and before the approved render still shows the mark, and the
closing sentence no longer names a tag: DELIVERY.md in its share pack then says 'The pictures of this export carry the
Draft mark: it was rendered before the film was approved.' (draft_note).

Measured rules kept: GIF two-pass palette at 15 fps and no audio; -14 LUFS / TP -1.5 / LRA 11 for socials, -16 for
narration; two-pass LINEAR loudnorm with the build's pre-gain + limiter two-stage trick and its REFUSE rule; timestamped
output names so runs never clobber; no 4K (1080p product recordings gain nothing). Re-master from the WAV, never the AAC.
"""
import argparse, datetime, importlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.path[:1] != [HERE]:
    sys.path.insert(0, HERE)                         # this folder first: `import colour` must take tools/colour.py, never an installed package of that name
import colour as COL                                 # the delivery colour policy: every encode below takes its filter and arguments from it
PRESETS = ('booth_loop', 'linkedin', 'youtube', 'vertical_9x16', 'square_1x1', 'gif_teaser', 'burn_ass', 'share_pack')
REFLOW_FILES = {'vertical_9x16': 'stage_reflow_9x16.json', 'square_1x1': 'stage_reflow_1x1.json'}
REFLOW_FORMATS = {'vertical_9x16': '9:16', 'square_1x1': '1:1'}
DEFAULT_PLATE = '#000000'                           # booth-loop dip when film.json names no skin (v4 behaviour)
LUFS_NARRATION, LUFS_SOCIAL, TP, LRA = -16.0, -14.0, -1.5, 11.0
LOOP_PAD, LOOP_DIP = 1.0, 0.6                       # booth loop: pad after the credit frame, dip-to-black inside the pad
CLOSURE_WINDOW, CLOSURE_MIN, CLOSURE_FPS = 1.0, 0.6, 10   # hard-cut closure: search window at both ends, minimum column-profile correlation, candidate rate
GIF_FPS, GIF_WIDTH, GIF_SECONDS, GIF_CREDIT_HOLD = 15, 960, 12.0, 1.5
LINKEDIN_MAX_MIN = 10.0
TITLE_SAFE = 0.10                                   # 10 % inset per edge (80 % title-safe box)
CREDIT_BAND_1080 = 120                              # bottom px reserved for the credit on a 1080-line canvas

# share pack: what never leaves the project. A folder stands for everything below it. The events file of a recording
# session (tools/record_events.py: the pointer and the keys, typed text included) and scenes/events_data.js, the copy
# of it that export_timeline.js writes for the scene, are as confidential as the recording.
EVENTS_LOG = re.compile(r'^(.*/)?(events[^/]*\.jsonl|[^/]*\.events\.jsonl|events_data\.js)$')
SHARE_NEVER = re.compile(r'^(recording\.mp4|(.*/)?events[^/]*\.jsonl|.*\.events\.jsonl|(.*/)?events_data\.js|broll/.*|vo/.*|\.history/.*|out/seg_.*'
                         r'|out/.*\.part\d+\.mp4|out/(raw|mix|master)_.*\.wav|.*\.lock)$')
SOURCE_SET = ('film.json', 'qa.json', 'clips.json', 'claims.json', 'vo_script.py', 'media.jsonl', 'scenes/', 'grade_groups.json', 'looks/')
OUT_NOTES = ('chapters.vtt', 'chapters_youtube.txt', 'timeline.md', 'sound_sheet.txt', 'wording_sheet.md')      # files of out/ packed when they exist; all are about the long film


def sh(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise RuntimeError('%s failed:\n%s' % (os.path.basename(str(cmd[0])), (r.stderr or r.stdout)[-1500:]))
    return r


def probe(path):
    r = sh(['ffprobe', '-v', 'error', '-show_entries', 'stream=codec_type,codec_name,width,height,r_frame_rate:format=duration,size',
            '-of', 'json', path])
    j = json.loads(r.stdout)
    v = next((s for s in j.get('streams', []) if s.get('codec_type') == 'video'), {})
    a = next((s for s in j.get('streams', []) if s.get('codec_type') == 'audio'), None)
    return {'w': int(v.get('width', 0)), 'h': int(v.get('height', 0)), 'vcodec': v.get('codec_name'), 'has_audio': a is not None,
            'dur': float(j['format'].get('duration', 0)), 'bytes': int(j['format'].get('size', 0))}


def measure_loudness(path, I=LUFS_NARRATION):
    """Integrated loudness and true peak of a file's audio via a loudnorm measurement pass; None without audio."""
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-i', path, '-af', 'loudnorm=I=%.1f:TP=%.1f:LRA=%.1f:print_format=json' % (I, TP, LRA),
                        '-f', 'null', '-'], capture_output=True, text=True)
    m = re.findall(r'\{[^{}]*"input_i"[\s\S]*?\}', r.stderr)
    if not m:
        return None
    st = json.loads(m[-1])
    return {'I': float(st['input_i']), 'TP': float(st['input_tp']), 'raw': st}


def remaster(src_wav, dst_wav, I, tp=TP, lra=LRA):
    """Two-stage re-master to a new target: pre-gain + sample-peak limiter land the mix ~0.45 LU above target with
    headroom, then two-pass loudnorm with linear=true. Refuses (raises) if loudnorm reports dynamic."""
    st = measure_loudness(src_wav, I)
    if not st:
        raise RuntimeError('loudnorm measurement failed on ' + src_wav)
    pre, ceil = (I + 0.45) - st['I'], tp - 0.8
    tmp = dst_wav + '.pre.wav'
    sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', src_wav, '-af',
        'volume=%.2fdB,alimiter=limit=%.5f:attack=5:release=80:level=false' % (pre, 10 ** (ceil / 20.0)), '-c:a', 'pcm_s24le', '-ar', '48000', tmp])
    s2 = measure_loudness(tmp, I)['raw']
    af = ('loudnorm=I=%.1f:TP=%.1f:LRA=%.1f:measured_I=%s:measured_TP=%s:measured_LRA=%s:measured_thresh=%s:offset=%s:linear=true:print_format=json'
          % (I, tp, lra, s2['input_i'], s2['input_tp'], s2['input_lra'], s2['input_thresh'], s2['target_offset']))
    r = subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-y', '-i', tmp, '-af', af, '-ar', '48000', '-c:a', 'pcm_s24le', dst_wav],
                       capture_output=True, text=True)
    os.remove(tmp)
    rep = json.loads(re.findall(r'\{[^{}]*"normalization_type"[\s\S]*?\}', r.stderr)[-1])
    if rep['normalization_type'].lower() != 'linear':
        raise RuntimeError('REFUSING: loudnorm fell back to %s re-mastering to %.0f LUFS' % (rep['normalization_type'], I))
    return {'type': rep['normalization_type'], 'out_I': float(rep['output_i']), 'out_TP': float(rep['output_tp']), 'pre_db': pre}


def smart_crop_center(film, dur, crop_w, src_w, src_h, samples=12):
    """x-centre (source px) of the crop window with the most horizontal edge energy over `samples` grey frames at 192x108."""
    import numpy as np
    W, H = 192, 108
    acc = np.zeros(W - 1)
    for k in range(samples):
        t = dur * (k + 0.5) / samples
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % t, '-i', film, '-frames:v', '1', '-vf',
                            'scale=%d:%d,format=gray' % (W, H), '-f', 'rawvideo', '-'], capture_output=True)
        if len(r.stdout) < W * H:
            continue
        g = np.frombuffer(r.stdout[:W * H], dtype=np.uint8).reshape(H, W).astype(np.float32)
        acc += np.abs(np.diff(g, axis=1)).sum(axis=0)
    win = max(1, int(round(crop_w / src_w * W)))
    if win >= len(acc):
        return src_w / 2.0
    sums = np.convolve(acc, np.ones(win), mode='valid')
    x0 = int(np.argmax(sums))
    return (x0 + win / 2.0) / W * src_w


# ----------------------------------------------------------------------------------------------- v5.3: what is real, rebuilt and synthetic
LEGACY_HONESTY = 'Fictional company and synthetic data unless the ledger says otherwise.'      # the 5.2.6 sentence, kept for a project without "labels"


def _tool(name):
    """A sibling tool module (tools/<name>.py), or None when it is absent or does not load."""
    if not os.path.exists(os.path.join(HERE, name + '.py')):
        return None
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        return importlib.import_module(name)
    except Exception:
        return None


# The characters JavaScript's trim() removes, by code point: export_timeline.js trims film.json "status" with it before
# the scene reads it, and the hand-off notes must read the same value. (Python's own strip() takes five more characters
# and leaves the byte order mark.)
_JS_TRIM = ''.join(map(chr, (9, 10, 11, 12, 13, 32, 0xA0, 0x1680) + tuple(range(0x2000, 0x200B)) + (0x2028, 0x2029, 0x202F, 0x205F, 0x3000, 0xFEFF)))
DRAFT_WARN = 'warn: this export carries the Draft mark; export again after the approved render'
DRAFT_NOTE = 'The pictures of this export carry the Draft mark: it was rendered before the film was approved.'      # in the notes of a share pack (draft_note)


def film_status(cfg):
    """film.json "status" as the scene data carries it and as build_film.py and tools/deliver.py read it: trimmed and in
    lower case, so "Approved" is approved. Absent or empty is "draft"."""
    return str((cfg.get('status') if isinstance(cfg, dict) else None) or 'draft').strip(_JS_TRIM).lower()


def draft_mark_on_record(project, cfg, film, cut=None, own=True):
    """True when the build's record says the pictures of `film` carry the Draft mark (tools/takes.py film_mark): the
    newest take of the file says so, or the render receipt of its picture does when a build stopped before its take.
    `own` says that `film` is the film itself, whose rendered picture is out/seg_<name>.mp4; a second-language cut or
    any other file is answered by its own takes alone. The picture of a cut-down (`cut`, its record) is the film's, so
    the record of the film it was cut from is asked. False when nothing on record says the mark was drawn: a film
    built before the record existed, a project without tools/takes.py, a ledger that cannot be read."""
    TK = _tool('takes')
    if TK is None or not hasattr(TK, 'film_mark'):
        return False
    cfg = cfg if isinstance(cfg, dict) else {}
    seg = 'out/seg_%s.mp4' % (cfg.get('name') or 'film')
    if isinstance(cut, dict):
        made_from = cut['film'] if isinstance(cut.get('film'), str) and cut['film'].strip() else cfg.get('output') or 'out/%s.mp4' % (cfg.get('name') or 'film')
        picture = cut['picture'] if isinstance(cut.get('picture'), str) and cut['picture'].strip() else seg
    else:
        made_from, picture = film, (seg if own else None)
    try:
        return TK.film_mark(os.path.abspath(project), made_from, picture)[0] is True
    except Exception:
        return False


def labels_sentence(cfg):
    """The closing sentence of DELIVERY.md about what the film labels on screen. It follows film.json "labels"; a project
    that has no "labels" object keeps the 5.2.6 sentence word for word. The draft tag is named only while the scene
    draws it: "draft": true and a status other than approved (film_status)."""
    labels = (cfg or {}).get('labels')
    if not isinstance(labels, dict):
        return LEGACY_HONESTY
    said = lambda v: isinstance(v, str) and v.strip()
    quoted = lambda v: '"%s"%s' % (v.strip(), '' if v.strip()[-1] in '.!?' else '.')      # a quoted text that ends its own sentence gets no second full stop
    out = []
    sd, ri, sp = labels.get('synthetic_data'), labels.get('rebuilt_interface'), labels.get('close_small_print')
    out.append('The data is synthetic and the film says so on screen: ' + quoted(sd) if said(sd) else 'The film carries no synthetic-data label.')
    out.append('Rebuilt interfaces are labelled ' + quoted(ri) if said(ri) else 'Rebuilt interfaces carry no label on screen; the table above lists them.')
    if labels.get('time_lapse'):
        out.append('Shortened waits carry a time-lapse tag.')
    if labels.get('draft') is True and film_status(cfg) != 'approved':
        out.append('The film carries a draft tag.')
    if said(sp):
        out.append('Small print at the close: ' + quoted(sp))
    return ' '.join(out)


def draft_note(cfg, draft_mark):
    """One more sentence for the closing paragraph of DELIVERY.md, with its leading space, or ''. `draft_mark` is what the
    build has on record for the pictures of this export (draft_mark_on_record). While film.json still asks for the tag,
    labels_sentence names it. Once the status says approved it no longer does, and an export made before the approved
    render still shows the mark: the notes in the pack then say so, as the console and the export's record do."""
    return ' ' + DRAFT_NOTE if draft_mark and film_status(cfg) == 'approved' else ''


def honesty_section(project, cfg=None, ledger=None, level=2):
    """Markdown lines of the DELIVERY.md section "What is real, rebuilt and synthetic": one table row per kind of
    material, each with where it is on record. It states what the project files say and nothing more; a row whose
    source is absent says so. `ledger` is a tools/ledger.py Ledger or None."""
    project = os.path.abspath(project)
    if cfg is None:
        try:
            cfg = json.load(open(os.path.join(project, 'film.json'), encoding='utf-8'))
        except (OSError, ValueError):
            cfg = {}
    labels = cfg.get('labels') if isinstance(cfg.get('labels'), dict) else None
    said = lambda v: isinstance(v, str) and v.strip()
    plural = lambda n, w: '%d %s%s' % (n, w, '' if n == 1 else 's')
    LG, RC = _tool('ledger'), _tool('release_check')
    recs = [r for r in ledger.current().values() if os.path.exists(os.path.join(project, r['path']))] if ledger is not None else None
    sb = os.path.join(project, cfg.get('storyboard') or 'STORYBOARD.md')
    beats = RC.storyboard_beats(sb) if RC is not None and os.path.exists(sb) else None
    name = lambda b: '%02d %s' % (b.get('number') or 0, b.get('title') or '')
    rows = []
    # 1. recorded on the product
    rec = [b for b in beats or [] if b['real'] == 'recorded']
    own = [r['path'] for r in recs or [] if r.get('kind') == 'footage' and LG is not None and not LG.is_third_party(r) and not LG.is_unclassified(r)]
    what = (plural(len(rec), 'beat') + ': ' + '; '.join(name(b) for b in rec)) if beats is not None else 'the storyboard was not read'
    if own:
        what += '. Recordings on file: ' + ', '.join(own[:6]) + (' (+%d)' % (len(own) - 6) if len(own) > 6 else '')
    rows.append(('recorded on the product', what, 'STORYBOARD.md `real: recorded`' + ('; media ledger' if own else '')))
    # 2. built for the film
    reb = [b for b in beats or [] if b['real'] == 'recreated']
    if beats is None:
        what = 'the storyboard was not read'
    else:
        what = (plural(len(reb), 'beat') + ' built for the film, not recorded: ' + '; '.join(name(b) for b in reb)) if reb else 'no beat is built for the film'
        if reb:
            ri = (labels or {}).get('rebuilt_interface')
            what += '. ' + ('On screen they carry the tag "%s"' % ri.strip() if said(ri) else
                            ('They carry no tag on screen (film.json labels.rebuilt_interface: false)' if labels is not None else 'No label decision is on file (film.json has no "labels")'))
    rows.append(('rebuilt for the film', what, 'STORYBOARD.md `real: recreated`; film.json `labels`'))
    # 3. third-party footage
    if recs is None or LG is None:
        rows.append(('third-party footage', 'no media ledger, so nothing is on record', '`python tools/ledger.py adopt`'))
    else:
        third = [r for r in recs if LG.is_third_party(r)]
        old = [r['path'] for r in recs if LG.is_unclassified(r)]
        bits = []
        for r in third:
            vet, ppl = r.get('vetting') or {}, r.get('people') or {}
            bits.append('%s (%s; licence: %s; shows: %s; stands for: %s; people: %s)' % (
                r['path'], (r.get('source') or {}).get('third_party') or 'kind not recorded', (r.get('licence') or {}).get('name') or 'UNKNOWN',
                vet.get('shows') or 'not recorded', vet.get('stands_for') or 'not recorded', ppl.get('status') or 'unreviewed'))
        what = '; '.join(bits) if bits else 'none on record'
        if old:
            what += '. Not yet classed (written by an earlier version): ' + ', '.join(old[:4])
        rows.append(('third-party footage', what, 'media ledger (`ledger.py footage`, `ledger.py people`)'))
    # 4. voices
    if recs is None or LG is None:
        rows.append(('voices', 'no media ledger, so nothing is on record', '`python tools/ledger.py adopt`'))
    else:
        voices, seen = [r for r in recs if r.get('kind') == 'voice'], []
        for r in voices:
            for part in LG.voice_label(r).split(' + '):
                if part not in seen:
                    seen.append(part)
        auds = None
        for r in voices:
            a = LG.voice_audiences(r)
            auds = a if auds is None else [x for x in auds if x in a]
        made = 'recorded' if voices and all((r.get('source') or {}).get('kind') == 'recording' for r in voices) else 'generated speech'
        # "cleared" is said only where a person read the terms and every record names who and which terms (`ledger.py voice`);
        # a voice nobody has confirmed has the default audiences, and the row says that this is all it has
        confirmed = lambda r: all(str((r.get('licence') or {}).get(k) or '').strip() for k in ('confirmed_by', 'terms_url'))
        if voices and all(confirmed(r) for r in voices):
            reach = 'cleared for %s' % (', '.join(auds or []) or 'nothing')
        else:
            reach = (('may be shown to %s audiences by default' % ' and '.join(auds)) if auds else 'no audience on record') + '; publishing terms not confirmed'
        rows.append(('voices', ('%s: %s; %s' % (made, ', '.join(seen), reach)) if voices else 'no narration on record',
                     'media ledger (`ledger.py voice` records a confirmation)'))
    # 5. data
    if labels is None:
        rows.append(('data', 'film.json has no "labels", so the film\'s data label is not on record', 'film.json `labels.synthetic_data`'))
    else:
        sd = labels.get('synthetic_data')
        rows.append(('data', 'synthetic; labelled on screen "%s"' % sd.strip() if said(sd) else 'no synthetic-data label on screen (labels.synthetic_data: false)', 'film.json `labels.synthetic_data`'))
    # 6. figures
    claims = None
    try:
        claims = json.load(open(os.path.join(project, 'claims.json'), encoding='utf-8'))
    except (OSError, ValueError):
        claims = None
    if not isinstance(claims, dict):
        rows.append(('figures', 'no claims.json', 'claims.json'))
    else:
        vals = claims.get('values') if isinstance(claims.get('values'), dict) else {}
        said_claims = claims.get('claims') if isinstance(claims.get('claims'), list) else []
        st = {}
        for e in vals.values():
            k = str((e.get('status') if isinstance(e, dict) else None) or 'no status recorded')
            st[k] = st.get(k, 0) + 1
        order = [k for k in ('measured', 'chosen', 'modelled', 'illustrative', 'no status recorded') if k in st] + sorted(k for k in st if k not in ('measured', 'chosen', 'modelled', 'illustrative', 'no status recorded'))
        rows.append(('figures', ('%s on screen: %s' % (plural(len(vals), 'value'), ', '.join('%d %s' % (st[k], k) for k in order)) if vals else 'no value listed')
                     + '; %s traced to a source' % plural(len(said_claims), 'spoken claim'), 'claims.json `values[].status`, `claims[]`'))
    # 7. time
    if labels is not None:
        rows.append(('time', 'shortened waits carry a time-lapse tag' if labels.get('time_lapse') else 'no time-lapse tag (labels.time_lapse: false)', 'film.json `labels.time_lapse`'))
    # 8. invented names
    if ledger is not None and hasattr(ledger, 'names'):
        names = ledger.names()
        if names:
            rows.append(('invented names', '; '.join('%s (%s)' % (n.get('name'), ('register check: %s, %s' % ((n.get('check') or {}).get('result'), (n.get('check') or {}).get('date')))
                                                               if LG.name_check_ok(n) else 'no register check on file') for n in names), 'media ledger (`ledger.py name`)'))
    esc = lambda s: str(s).replace('|', '/').replace('\n', ' ')
    return ['#' * level + ' What is real, rebuilt and synthetic', '', 'What the project files say about the film\'s material. A row whose source is missing says so.', '',
            '| part | what it is | on record in |', '|---|---|---|'] + ['| %s | %s | %s |' % (esc(a), esc(b), esc(c)) for a, b, c in rows]


def packed_qa(qa):
    """qa.json as a share pack carries it -> (the text, the names of the patterns left out), or (None, []) when the
    file goes into the pack as it is. A hygiene pattern that lists what must not leave the project (customer names)
    matches its own text in qa.json, so a pack that carries qa.json was refused by its own check list. The packed copy
    leaves out every entry of "hygiene_patterns" that matches its own text. The scan then reads that copy with every
    pattern of the project, so the same name under any other key of qa.json still refuses the pack. The project's
    qa.json is never rewritten."""
    pats = qa.get('hygiene_patterns') if isinstance(qa, dict) else None
    if not isinstance(pats, dict):
        return None, []
    own = []
    for k, p in pats.items():
        try:
            if isinstance(p, str) and re.search(p, json.dumps({k: p}, ensure_ascii=False), re.I):
                own.append(k)
        except re.error:
            pass                                            # a pattern that does not compile is reported by the scan, as before
    if not own:
        return None, []
    doc = dict(qa)
    doc['hygiene_patterns'] = {k: p for k, p in pats.items() if k not in own}
    return json.dumps(doc, indent=1, ensure_ascii=False) + '\n', own


class Exporter:
    """One mastered film and the presets derived from it. `Exporter(project).run(['linkedin', 'gif_teaser'])`."""

    def __init__(self, project, film=None, verbose=True):
        self.project = os.path.abspath(project)
        self.cfg = json.load(open(os.path.join(self.project, 'film.json'), encoding='utf-8')) if os.path.exists(os.path.join(self.project, 'film.json')) else {}
        self.name = self.cfg.get('name', 'film')
        self.film = os.path.abspath(os.path.join(self.project, film or self.cfg.get('output', 'out/%s.mp4' % self.name)))
        if not os.path.exists(self.film):
            raise FileNotFoundError(self.film)
        try:                                                # v5.3: a span or an assembled review patch is never exported
            import span as _SPAN
            _why = _SPAN.review_only(self.film)
        except ImportError:
            _why = None
        if _why:
            raise RuntimeError('REFUSING: %s is %s. An export is made from the film of one full render.' % (os.path.basename(self.film), _why))
        self.dir, self.stem = os.path.dirname(self.film), os.path.splitext(os.path.basename(self.film))[0]
        self.srt = os.path.splitext(self.film)[0] + '.srt'
        self.vtt, self.ass = os.path.splitext(self.film)[0] + '.vtt', os.path.splitext(self.film)[0] + '.ass'
        self.master = os.path.join(self.project, 'out', 'master_%s.wav' % self.name)
        self.cut = None                                     # the record of a cut-down (tools/cutdown.py), when the film is one
        self.variant = None                                 # the language of a second-language cut (film.json "variants"), when the film is one
        self._own_master = 'out/master_%s.wav' % self.name  # the name of the master this film should have, for the message when it is missing
        own = os.path.abspath(os.path.join(self.project, self.cfg.get('output', 'out/%s.mp4' % self.name)))
        if os.path.normcase(self.film) != os.path.normcase(own):
            try:
                import cutdown as CD
                self.cut = CD.record_for(self.project, self.film)[1]
                cut_master = CD.master_for(self.project, self.film)
            except Exception:                               # a project without tools/cutdown.py, or a copy that does not load
                self.cut, cut_master = None, None
            if self.cut is not None:                        # a cut-down never takes the long film's sound: its own master, else the sound in its file
                self.master, self._own_master = cut_master or self.master + '.absent', 'the cut-down\'s own master.wav (out/cuts/<name>/)'
            else:                                           # nor does a second-language cut: build_film.py --variant masters it as out/master_<its name>.wav
                for v in self.cfg['variants'] if isinstance(self.cfg.get('variants'), list) else []:
                    lang = v.get('lang') if isinstance(v, dict) else None
                    if not (isinstance(lang, str) and lang.strip()):
                        continue
                    target = str(v.get('name') or '%s_%s' % (self.cfg.get('name') or 'film', lang))      # the names tools/lang_clock.py resolve() gives
                    if os.path.normcase(os.path.abspath(os.path.join(self.project, str(v.get('output') or 'out/%s.mp4' % target)))) == os.path.normcase(self.film):
                        mine = os.path.join(self.project, 'out', 'master_%s.wav' % target)
                        self.variant, self._own_master = lang, 'out/master_%s.wav (the master of the %s cut)' % (target, lang)
                        self.master = mine if os.path.exists(mine) else self.master + '.absent'
                        break
        self.skin = self._skin()
        self.plate = self._plate()
        self.info = probe(self.film)
        self.stamp = datetime.datetime.now().strftime('%Y-%m-%d_%H-%M-%S')
        self.verbose, self.outputs, self._tmp = verbose, [], tempfile.TemporaryDirectory(prefix='fde_export_')
        self.CR = self._credit()
        self.ledger = self._ledger()
        # v5.3: when the build's record says these pictures carry the Draft mark, every preset warns and its record says so
        self.draft_mark = draft_mark_on_record(self.project, self.cfg, self.film, self.cut, own=os.path.normcase(self.film) == os.path.normcase(own))

    # ---- plumbing
    def log(self, *a):
        if self.verbose: print(*a)

    def _mark(self, rec):
        """v5.3: the record of an export whose pictures carry the Draft mark says so, and the run warns under the line of
        that preset. Nothing is refused, and the record of any other film gets no key."""
        if self.draft_mark:
            rec['draft_mark'] = True
            self.log('  ' + DRAFT_WARN)
        return rec

    def _credit(self):
        for d in (self.project, os.path.join(HERE, '..', '..')):
            if os.path.exists(os.path.join(d, 'credit.py')):
                sys.path.insert(0, d); return importlib.import_module('credit')
        raise ImportError('credit.py not found (project or plugin scripts/)')

    def _ledger(self):
        for d in (HERE, os.path.join(self.project, 'tools')):
            if os.path.exists(os.path.join(d, 'ledger.py')):
                if d not in sys.path: sys.path.insert(0, d)
                LG = importlib.import_module('ledger')
                L = LG.Ledger(self.project, self.cfg.get('ledger') or LG.LEDGER_FILE)
                return L if L.exists() else None
        return None

    def _skin(self):
        """film.json "skin" → the skin document (tokens for the head-fade plate); None when the film has no skin."""
        rel = self.cfg.get('skin')
        p = os.path.join(self.project, rel) if rel else None
        if p and os.path.exists(p):
            try:
                return json.load(open(p, encoding='utf-8'))
            except ValueError:
                return None
        return None

    def _plate(self):
        """The colour the film opens from: the skin's `black` token (= paper on light skins), else black."""
        tok = (self.skin or {}).get('tokens', {})
        for k in ('black', 'paper'):
            v = tok.get(k, {}).get('default') if isinstance(tok.get(k), dict) else tok.get(k)
            if isinstance(v, str) and re.match(r'^#[0-9A-Fa-f]{6}$', v):
                return v.upper()
        return DEFAULT_PLATE

    @staticmethod
    def plate_luma(hexc):
        """Full-range BT.601 luma of a flat plate — what a format=gray probe of such a frame reports (#05161C -> 17, #F4F1EA -> 241)."""
        h = hexc.lstrip('#'); r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return 0.299 * r + 0.587 * g + 0.114 * b

    def _ass_filter(self):
        """The libass burn filter for the sidecar — tools/captions_ass.burn_filter when it is beside us, else the same escaping."""
        fonts_dir = (self.cfg.get('captions') or {}).get('fonts_dir')
        fonts_dir = os.path.join(self.project, fonts_dir) if fonts_dir else None
        try:
            if HERE not in sys.path: sys.path.insert(0, HERE)
            import captions_ass as CA
            return CA.burn_filter(self.ass, fonts_dir)
        except ImportError:
            ass = os.path.abspath(self.ass).replace('\\', '/').replace(':', '\\:')
            if fonts_dir:
                fonts = os.path.abspath(fonts_dir).replace('\\', '/').replace(':', '\\:')
                return "ass=filename='%s':fontsdir='%s'" % (ass, fonts)
            return "ass='%s'" % ass

    def _reflow_graph(self, preset, W, H):
        """Per-frame crop that follows the camera, from lib/stage.js --reflow (out/stage_reflow_<fmt>.json): a sendcmd table drives
        crop@rf's x/y, then the crop scales to the canvas. Returns (ffmpeg args, band record) or None when no reflow file exists."""
        cands = [os.path.join(self.project, 'out', REFLOW_FILES[preset]), os.path.join(self.project, 'out', 'stage_reflow.json')]
        rf = None
        for p in cands:
            if os.path.exists(p):
                d = json.load(open(p, encoding='utf-8'))
                if d.get('format') == REFLOW_FORMATS[preset] and d.get('rects'):
                    rf = (p, d); break
        if not rf:
            return None
        path, d = rf
        sw, shh = self.info['w'], self.info['h']
        kx, ky = sw / float(d['stage'][0]), shh / float(d['stage'][1])
        cw = min(sw, int(round(d['crop'][0] * kx / 2.0) * 2)); ch = min(shh, int(round(d['crop'][1] * ky / 2.0) * 2))
        rects = sorted(d['rects'], key=lambda r: r['t'])
        lines, last = [], None
        for r in rects:
            x = int(max(0, min(sw - cw, round(r['x'] * kx)))); y = int(max(0, min(shh - ch, round(r['y'] * ky))))
            if last is None or (x, y) != last:
                lines.append('%.4f crop@rf x %d, crop@rf y %d;' % (max(0.0, float(r['t'])), x, y)); last = (x, y)
        cmd = os.path.join(self._tmp.name, preset + '_reflow.cmd')
        open(cmd, 'w', encoding='utf-8', newline='\n').write('\n'.join(lines) + '\n')
        x0, y0 = [int(v) for v in re.findall(r'x (\d+), crop@rf y (\d+)', lines[0])[0]]
        esc = os.path.abspath(cmd).replace('\\', '/').replace(':', '\\:')
        vf = ','.join([COL.head('video', src=self.film), "sendcmd=f='%s'" % esc, 'crop@rf=%d:%d:%d:%d' % (cw, ch, x0, y0), COL.scale(W, H), COL.finish()])
        band = {'mode': 'reflow', 'reflow': os.path.relpath(path, self.project).replace('\\', '/'), 'rects': len(rects), 'moves': len(lines),
                'crop': [cw, ch], 'follow': {'tau': d.get('tau'), 'dead': d.get('dead')}}
        return ['-vf', vf, '-map', '0:v:0'], band

    def out_path(self, preset, ext='mp4', suffix=''):
        return os.path.join(self.dir, '%s_%s%s_%s.%s' % (self.stem, preset, suffix, self.stamp, ext))

    def audio_wav(self, I):
        """A WAV at the target loudness: the master itself at -16, a re-master otherwise; the film's AAC only as a last resort."""
        src = self.master
        if not os.path.exists(src):
            src = os.path.join(self._tmp.name, 'from_aac.wav')
            self.log('  WARN  %s missing — re-mastering from the film\'s AAC (lossy source)' % self._own_master)
            sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-vn', '-c:a', 'pcm_s24le', '-ar', '48000', src])
        if abs(I - LUFS_NARRATION) < 0.01 and src == self.master:
            return src, None
        dst = os.path.join(self._tmp.name, 'master_%+.0f.wav' % I)
        if not os.path.exists(dst):
            rep = remaster(src, dst, I)
            self.log('  re-master -> %.0f LUFS: %s, out I %.2f TP %.2f (pre %+.2f dB)' % (I, rep['type'], rep['out_I'], rep['out_TP'], rep['pre_db']))
        return dst, I

    def finish(self, path, preset, lufs, check_credit=True, extra=None):
        """credit.check + loudness probe + stable copy + ledger record. Deletes and raises when the credit is missing."""
        info = probe(path)
        wants_credit = self.cfg.get('creator_credit', True) is not False
        credit_present = self.CR.check(path, verbose=False) if check_credit else None
        credit_ok = (credit_present if wants_credit else not credit_present) if check_credit else None
        if check_credit and not credit_ok:
            os.remove(path)
            raise RuntimeError('REFUSING %s: creator attribution does not match film.json' % os.path.basename(path))
        loud = measure_loudness(path, lufs or LUFS_NARRATION) if info['has_audio'] else None
        latest = re.sub(r'_\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(\.\w+)$', r'\1', path)
        shutil.copyfile(path, latest)
        rec = {'preset': preset, 'file': os.path.relpath(path, self.project).replace('\\', '/'), 'latest': os.path.relpath(latest, self.project).replace('\\', '/'),
               'dur': round(info['dur'], 2), 'size_mb': round(info['bytes'] / 1e6, 2), 'w': info['w'], 'h': info['h'],
               'credit': ('PRESENT' if wants_credit else 'OMITTED') if credit_ok else ('n/a' if credit_ok is None else 'MISMATCH'),
               'lufs_target': lufs, 'lufs': round(loud['I'], 2) if loud else None, 'tp': round(loud['TP'], 2) if loud else None}
        rec.update(extra or {})
        self.outputs.append(rec)
        self.log('  %-14s %s  %.2f s  %.1f MB  %sx%s  credit %s%s' % (preset, rec['file'], rec['dur'], rec['size_mb'], rec['w'], rec['h'], rec['credit'],
                                                                    ('  I %.2f LUFS TP %.2f' % (loud['I'], loud['TP'])) if loud else '  (no audio)'))
        self._mark(rec)
        if self.ledger:
            try:
                self.ledger.add(rec['latest'], kind='deliverable', description='%s export of %s' % (preset, os.path.basename(self.film)), added_by='export.py',
                                source={'kind': 'derived', 'provider': 'tools/export.py', 'preset': preset, 'from': os.path.relpath(self.film, self.project).replace('\\', '/'),
                                        'lufs_target': lufs, 'lufs': rec['lufs'], 'tp': rec['tp']}, force=True)
            except Exception as e:
                self.log('  WARN  ledger record failed: %s' % e)
        return rec

    # ---- hard-cut loop closure (v5.1)
    def _column_profiles(self, t0, dur):
        """[(t, profile)] for frames at CLOSURE_FPS inside [t0, t0 + dur): the Sobel column profile (sum |dx| per column), unit-normalised."""
        import numpy as np
        w, h = 320, 180
        raw = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % max(0.0, t0), '-i', self.film, '-t', '%.3f' % dur,
                              '-vf', 'fps=%d,scale=%d:%d:flags=area,format=gray' % (CLOSURE_FPS, w, h), '-f', 'rawvideo', '-'], capture_output=True).stdout
        n = len(raw) // (w * h)
        fr = np.frombuffer(raw[:n * w * h], dtype=np.uint8).reshape(n, h, w).astype(np.float32)
        out = []
        for k in range(n):
            g = np.abs(np.diff(fr[k], axis=1)).sum(axis=0)
            g = g - g.mean()
            nrm = float(np.sqrt((g ** 2).sum())) or 1.0
            out.append((max(0.0, t0) + k / float(CLOSURE_FPS), g / nrm))
        return out

    def closure_point(self, window=CLOSURE_WINDOW):
        """best (t_first, t_last, score): the last-frame / first-frame pair whose column profiles correlate most."""
        dur = self.info['dur']
        heads = self._column_profiles(0.0, window)
        tails = self._column_profiles(max(0.0, dur - window), window)
        best = (0.0, dur, -1.0)
        for tl, pl in tails:
            for th, ph in heads:
                sc = float((pl * ph).sum())
                if sc > best[2] and tl - th > 1.0:
                    best = (th, tl, sc)
        return best

    # ---- presets
    def booth_loop(self, closure='dip', closure_min=CLOSURE_MIN):
        dur, pad = self.info['dur'], LOOP_PAD
        wav, _ = self.audio_wav(LUFS_NARRATION)
        if closure == 'hardcut':
            t_first, t_last, score = self.closure_point()
            if score >= closure_min:
                out = self.out_path('booth_loop')
                # trim to [first, last): the loop restarts on the frame whose edges match the one it left
                sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-ss', '%.3f' % t_first, '-to', '%.3f' % t_last, '-i', self.film, '-ss', '%.3f' % t_first, '-to', '%.3f' % t_last, '-i', wav,
                    '-map', '0:v:0', '-map', '1:a:0', '-vf', COL.vf('video', src=self.film), '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc() +
                   ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', out])
                seam = self._luma(out, 0.02), self._luma(out, (t_last - t_first) - 0.05)
                rec = self.finish(out, 'booth_loop', LUFS_NARRATION, extra={'closure': 'hardcut', 'closure_score': round(score, 3), 'cut_at': [round(t_first, 2), round(t_last, 2)],
                                                                             'loop_seam_luma': [round(seam[0], 1), round(seam[1], 1)], 'loop_plate': None})
                silent = self.out_path('booth_loop', suffix='_silent')
                sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', out, '-an', '-c:v', 'copy', '-movflags', '+faststart', silent])
                self.finish(silent, 'booth_loop_silent', None)
                self.log('  loop closure: HARD CUT at %.2f → %.2f s (column-profile match %.2f)' % (t_last, t_first, score))
                return rec
            self.log('  loop closure: no matching edge pair (best %.2f < %.2f) — falling back to the dip' % (score, closure_min))
            closure_note = {'closure': 'dip (hardcut fallback: best match %.2f < %.2f)' % (score, closure_min), 'closure_score': round(score, 3)}
        else:
            closure_note = {'closure': 'dip'}
        # the dip lands on the film's own head-fade plate (the skin's black token; light skins loop through their paper)
        vf = ','.join([COL.head('video', src=self.film), 'tpad=stop_mode=clone:stop_duration=%.3f,fade=t=out:st=%.3f:d=%.3f:color=0x%s' % (pad, dur + pad - LOOP_DIP, LOOP_DIP, self.plate.lstrip('#')),
                       COL.finish()])
        out = self.out_path('booth_loop')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', wav, '-map', '0:v:0', '-map', '1:a:0', '-vf', vf,
            '-af', 'apad=whole_dur=%.3f' % (dur + pad), '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc() +
           ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', out])
        seam = self._luma(out, 0.02), self._luma(out, dur + pad - 0.05)
        if abs(seam[0] - seam[1]) > 24:
            self.log('  WARN  loop seam: first-frame luma %.1f vs last-frame %.1f — the film does not open on its skin plate %s' % (seam[0], seam[1], self.plate))
        rec = self.finish(out, 'booth_loop', LUFS_NARRATION, extra=dict(closure_note, loop_seam_luma=[round(seam[0], 1), round(seam[1], 1)], loop_plate=self.plate))
        silent = self.out_path('booth_loop', suffix='_silent')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', out, '-an', '-c:v', 'copy', '-movflags', '+faststart', silent])
        self.finish(silent, 'booth_loop_silent', None)
        self.log('  loop seam: first-frame luma %.1f, last-frame luma %.1f (plate %s, Y %.0f = seamless restart)' % (seam[0], seam[1], self.plate, self.plate_luma(self.plate)))
        return rec

    def burn_ass(self):
        """The film with its .ass sidecar burned in by libass (per-word timing survives) — for players without subtitle support."""
        if not os.path.exists(self.ass):
            raise RuntimeError('burn_ass: %s missing — build with "captions": {"ass": true} (tools/captions_ass.py)' % os.path.relpath(self.ass, self.project))
        wav, _ = self.audio_wav(LUFS_NARRATION)
        out = self.out_path('burn_ass')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', wav, '-map', '0:v:0', '-map', '1:a:0',
            '-vf', ','.join([COL.head('video', src=self.film), self._ass_filter(), COL.finish()]),
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc() + ['-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-shortest',
            '-movflags', '+faststart', out])
        return self.finish(out, 'burn_ass', LUFS_NARRATION, extra={'subtitles': os.path.relpath(self.ass, self.project).replace('\\', '/')})

    def _luma(self, path, t):
        r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-ss', '%.3f' % t, '-i', path, '-frames:v', '1', '-vf', 'scale=32:18,format=gray',
                            '-f', 'rawvideo', '-'], capture_output=True)
        return sum(r.stdout) / max(1, len(r.stdout))

    def linkedin(self):
        if self.info['dur'] > LINKEDIN_MAX_MIN * 60:
            self.log('  WARN  %.1f min exceeds the %.0f-minute LinkedIn limit — cut down before posting' % (self.info['dur'] / 60, LINKEDIN_MAX_MIN))
        wav, _ = self.audio_wav(LUFS_NARRATION)
        out = self.out_path('linkedin')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', wav, '-map', '0:v:0', '-map', '1:a:0',
            '-vf', COL.vf('video', 1920, 1080, src=self.film), '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'medium', '-crf', '18'] + COL.enc() +
           ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', out])
        return self.finish(out, 'linkedin', LUFS_NARRATION)

    def youtube(self):
        wav, _ = self.audio_wav(LUFS_SOCIAL)
        out = self.out_path('youtube')
        # a stream copy keeps the colour tags it finds, so only a film that is already on the policy is copied
        copy = self.info['vcodec'] == 'h264' and not COL.check(COL.probe(self.film))
        vargs = ['-c:v', 'copy'] if copy else ['-vf', COL.vf('video', src=self.film), '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc()
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', wav, '-map', '0:v:0', '-map', '1:a:0'] + vargs +
           ['-c:a', 'aac', '-b:a', '256k', '-ar', '48000', '-shortest', '-movflags', '+faststart', out])
        return self.finish(out, 'youtube', LUFS_SOCIAL, extra={'video': 'stream copy (crf 17 master)' if copy else 'libx264 crf 17'})

    def _reframe(self, preset, W, H, fill):
        """Re-aspect to W x H (band = letterbox on a blurred fill of itself; crop = smart crop), then re-stamp + check the credit."""
        sw, shh, dur = self.info['w'], self.info['h'], self.info['dur']
        if self.cut is not None and fill == 'reflow':       # out/stage_reflow_*.json is on the long film's clock
            raise RuntimeError('%s: --fill reflow follows the long film\'s camera and cannot be used on a cut-down: use --fill band or crop' % preset)
        if self.cut is not None and fill == 'auto':
            fill = 'band'
        wav, _ = self.audio_wav(LUFS_NARRATION)
        reflow = self._reflow_graph(preset, W, H) if fill in ('reflow', 'auto') else None
        if fill == 'reflow' and not reflow:
            raise RuntimeError('%s: --fill reflow needs out/%s (node scenes/lib/stage.js --reflow %s --track out/camera_curves.json --total <END> --out out/%s)'
                               % (preset, REFLOW_FILES[preset], REFLOW_FORMATS[preset], REFLOW_FILES[preset]))
        if fill == 'auto':
            fill = 'reflow' if reflow else 'band'
        if reflow:
            graph, band = reflow
            self.log('  %s: crop follows the camera — %d rects, %d moves from %s' % (preset, band['rects'], band['moves'], band['reflow']))
        elif fill == 'crop':
            cw = int(round(shh * W / H)); cx = smart_crop_center(self.film, dur, cw, sw, shh)
            x0 = int(max(0, min(sw - cw, round(cx - cw / 2.0))))
            graph = ['-vf', ','.join([COL.head('video', src=self.film), 'crop=%d:%d:%d:0' % (cw, shh, x0), COL.scale(W, H), COL.finish()]), '-map', '0:v:0']
            band = {'mode': 'crop', 'crop_x': x0, 'crop_w': cw}
        else:
            bh = int(round(W * shh / sw / 2.0) * 2); by = (H - bh) // 2
            graph = ['-filter_complex', '[0:v]%s,split[a][b];[a]%s,crop=%d:%d,gblur=sigma=28,'
                     'eq=brightness=-0.18:saturation=0.8[bg];[b]%s[fg];[bg][fg]overlay=0:%d,%s[v]'
                     % (COL.head('video', src=self.film), COL.scale(W, H, extra='force_original_aspect_ratio=increase'), W, H, COL.scale(W, bh), by, COL.finish()), '-map', '[v]']
            band = {'mode': 'band', 'band_y': [by, by + bh], 'scale': round(W / sw, 3)}
        pre = os.path.join(self._tmp.name, preset + '_pre.mp4')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', wav] + graph + ['-map', '1:a:0',
            '-c:v', 'libx264', '-preset', 'medium', '-crf', '17'] + COL.enc() + ['-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-shortest', '-movflags', '+faststart', pre])
        out = self.out_path(preset)
        if self.cfg.get('creator_credit', True) is False:
            shutil.copyfile(pre, out)
        else:
            self.CR.stamp(pre, out)
        rec = self.finish(out, preset, LUFS_NARRATION, extra=band)
        stable = os.path.splitext(os.path.join(self.project, rec['latest']))[0]      # note + srt beside the stable copy
        rec['captions_note'] = os.path.relpath(self._caption_note(stable + '.mp4', W, H, band), self.project).replace('\\', '/')
        if os.path.exists(self.srt):
            shutil.copyfile(self.srt, stable + '.srt')
        return rec

    def _caption_note(self, out, W, H, band):
        ts, cb = int(H * TITLE_SAFE), int(round(CREDIT_BAND_1080 * H / 1080.0))
        if band['mode'] == 'band':
            y0, y1 = band['band_y']
            where = ('The 16:9 picture sits in the band y %d-%d at %.0f%% scale, so any text burned into the film (title caption, '
                     'lower-thirds, the small original credit) is inside that band and %.0f%% smaller.' % (y0, y1, band['scale'] * 100, (1 - band['scale']) * 100))
            place = 'Re-place captions from the .srt in the free zone below the band: y %d-%d (inside title-safe, above the credit band).' % (y1 + 24, H - cb - 24)
        elif band['mode'] == 'reflow':
            where = ('The crop window follows the camera (%d rects, %d moves, crop %dx%d source px from %s); text burned into the film is '
                     'inside the window only while the camera is on it — re-place captions from the .srt rather than relying on the burn-in.'
                     % (band['rects'], band['moves'], band['crop'][0], band['crop'][1], band['reflow']))
            place = 'Re-place captions from the .srt in the lower title-safe zone: y %d-%d (inside lib/stage.js safe.text for this format).' % (int(H * 0.72), H - cb - 24)
        else:
            where = ('Smart crop kept source columns x %d-%d; anything burned into the film outside that window is gone — check lower-thirds and '
                     'the title caption.' % (band['crop_x'], band['crop_x'] + band['crop_w']))
            place = 'Re-place captions from the .srt in the lower title-safe zone: y %d-%d.' % (int(H * 0.72), H - cb - 24)
        txt = ['# %s — caption and text placement' % os.path.basename(out), '', 'Canvas %dx%d. Title-safe box: x %d-%d, y %d-%d. The bottom %d px (y >= %d) is the credit band — keep it clear.'
               % (W, H, int(W * TITLE_SAFE), W - int(W * TITLE_SAFE), ts, H - ts, cb, H - cb), '', where, '', place, '',
               'The mandatory FDE Demo Builder credit was re-stamped for this canvas by credit.py and verified (credit.check).']
        note = os.path.splitext(out)[0] + '.captions.md'
        if self.cfg.get('creator_credit', True) is False:
            txt = [line.replace('the small original credit', 'other text')
                   .replace('above the credit band', 'above the bottom safe margin')
                   .replace('is the credit band — keep it clear', 'is a bottom safe margin')
                   for line in txt]
            txt[-1] = 'Creator attribution is omitted as configured in film.json.'
        open(note, 'w', encoding='utf-8').write('\n'.join(txt) + '\n')
        return note

    def vertical_9x16(self, fill='band'):
        return self._reframe('vertical_9x16', 1080, 1920, fill)

    def square_1x1(self, fill='band'):
        return self._reframe('square_1x1', 1080, 1080, fill)

    def gif_teaser(self, seconds=GIF_SECONDS):
        dur = self.info['dur']; n = min(seconds, max(0.5, dur - GIF_CREDIT_HOLD))
        pal = os.path.join(self._tmp.name, 'palette.png')
        hd = COL.head('video', src=self.film)
        chain = ('[0:v]%s,trim=0:%.3f,setpts=PTS-STARTPTS[a];[0:v]%s,trim=start=%.3f,setpts=PTS-STARTPTS[b];[a][b]concat=n=2:v=1:a=0,fps=%d,%s'
                 % (hd, n, hd, max(0.0, dur - GIF_CREDIT_HOLD), GIF_FPS, COL.scale(GIF_WIDTH, -2)))
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-filter_complex', chain + ',palettegen=stats_mode=diff', pal])
        out = self.out_path('gif_teaser', 'gif')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', self.film, '-i', pal, '-filter_complex',
            chain + '[g];[g][1:v]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle', '-loop', '0', out])
        return self.finish(out, 'gif_teaser', None, check_credit=False, extra={'seconds': round(n, 2), 'credit_hold': GIF_CREDIT_HOLD, 'fps': GIF_FPS})

    def _honesty(self):
        """The DELIVERY.md section "What is real, rebuilt and synthetic" (v5.3). A project file the section cannot follow
        must not cost the share pack, which 5.2.6 made without reading it: the section then says it was not written."""
        try:
            return honesty_section(self.project, self.cfg, self.ledger)
        except Exception as e:
            return ['## What is real, rebuilt and synthetic', '', 'Not written: a project file could not be read (%s: %s).' % (type(e).__name__, str(e)[:100])]

    def _prefs(self):
        """The DELIVERY.md table of the maker's standing preferences in effect or overridden in this project (tools/prefs.py
        writes out/prefs_applied.json: ids, kinds and keys only). [] when no rule was ever applied here."""
        PF = _tool('prefs')
        try:
            lines = PF.delivery_lines(self.project) if PF is not None else []
        except Exception:
            lines = []
        return ([''] + lines) if lines else []

    def _sound_tool(self):
        """audio/sound_sheet.py of this project (v5.3); None when the project has none (no Sound section, as on 5.2.6); False when it is there and will not import."""
        d = os.path.join(self.project, 'audio')
        if not os.path.exists(os.path.join(d, 'sound_sheet.py')):
            return None
        if d not in sys.path:
            sys.path.insert(0, d)
        try:
            return importlib.import_module('sound_sheet')
        except Exception:
            return False

    def _sound(self):
        """The DELIVERY.md section "Sound": measured, not auditioned, unless a person confirmed listening to this build."""
        SS = self._sound_tool()
        if SS is None:
            return []
        try:
            return SS.delivery_lines(self.project, self.film) + ['']
        except Exception as e:
            return ['## Sound', '', 'Not written: audio/sound_sheet.py could not be used (%s). Treat the sound as measured, not auditioned.' % type(e).__name__, '']

    def share_pack(self, with_source=False):
        qa = json.load(open(os.path.join(self.project, 'qa.json'), encoding='utf-8')) if os.path.exists(os.path.join(self.project, 'qa.json')) else {}
        if self.ledger and self.ledger.unknown():
            raise RuntimeError('REFUSING share pack: licence UNKNOWN on %s' % [r['path'] for r in self.ledger.unknown()])
        if self.ledger and hasattr(self.ledger, 'unlicensed_footage'):          # v5.3: third-party footage is licensable too
            loose = [r['path'] for r in self.ledger.unlicensed_footage() if os.path.exists(os.path.join(self.project, r['path']))]
            if loose:
                raise RuntimeError('REFUSING share pack: licence UNKNOWN on third-party footage %s — record it with `python tools/ledger.py footage`' % loose)
        files = [self.film] + ([self.srt] if os.path.exists(self.srt) else [])
        for f in sorted(os.listdir(self.dir)):                  # stable preset copies beside the film
            if f.startswith(self.stem + '_') and re.search(r'_(%s)(_silent)?\.(mp4|gif)$' % '|'.join(PRESETS), f) and not re.search(r'_\d{4}-\d{2}-\d{2}_', f):
                files.append(os.path.join(self.dir, f))
            if f.startswith(self.stem + '_') and f.endswith(('.captions.md', '.srt')) and os.path.join(self.dir, f) not in files and not re.search(r'_\d{4}-\d{2}-\d{2}_', f):
                files.append(os.path.join(self.dir, f))
        for f in (self.vtt, self.ass):                          # the sidecars captions_ass.py wrote from the same groups as the burn-in
            if os.path.exists(f) and f not in files: files.append(f)
        chapters_block = None
        # tools/chapters.py outputs, the sound sheet and the wording sheet; a cut-down and a second-language cut carry none of them:
        # they are on the long film's clock and in the source film's words
        for f in (OUT_NOTES if self.cut is None and self.variant is None else ()):
            p = os.path.join(self.project, 'out', f)
            if os.path.exists(p):
                files.append(p)
                if f == 'chapters_youtube.txt':
                    chapters_block = open(p, encoding='utf-8').read().strip()
        for f in ('media_index.md', 'claims.json'):
            if os.path.exists(os.path.join(self.project, f)): files.append(os.path.join(self.project, f))
        # the whole-cut review ledger (tools/review_notes.py): every note the reviewer proposed, with the editor's decision and why
        notes_md = ''
        notes_p = os.path.join(self.project, 'out', 'review', 'review_notes.json')
        if os.path.exists(notes_p):
            try:
                sys.path.insert(0, HERE); RN = importlib.import_module('review_notes')
                notes_md = RN.table(json.load(open(notes_p, encoding='utf-8')))
                if notes_md: files.append(notes_p)
            except Exception as e:
                self.log('  note: review_notes.json not read (%s)' % e)
        if self.ledger: self.ledger.write_index()
        if with_source:
            for s in SOURCE_SET:
                p = os.path.join(self.project, s)
                if os.path.isdir(p):
                    for r, _, fs in os.walk(p):
                        files += [os.path.join(r, x) for x in fs if not x.endswith(('.mp3', '.wav', '.mp4'))]
                elif os.path.exists(p): files.append(p)
        rel = lambda p: os.path.relpath(p, self.project).replace('\\', '/')
        files = list(dict.fromkeys(files))
        held = [rel(f) for f in files if EVENTS_LOG.match(rel(f))]      # the events file and its scene twin stay in the project, and the notes say so
        files = [f for f in files if not SHARE_NEVER.match(rel(f))]
        pats = qa.get('hygiene_patterns', {})
        # qa.json travels in a --with-source pack, where a pattern that lists names matches its own text. The packed copy
        # leaves such entries out (packed_qa) and the scan reads the copy that is packed, with every pattern of the project.
        qa_file = os.path.normcase(os.path.abspath(os.path.join(self.project, 'qa.json')))
        is_qa = lambda f: os.path.normcase(os.path.abspath(f)) == qa_file
        qa_text, own = packed_qa(qa) if any(is_qa(f) for f in files) else (None, [])
        for f in files:
            if f.endswith(('.md', '.json', '.srt', '.vtt', '.ass', '.py', '.js', '.html', '.txt', '.jsonl')):
                body = qa_text if qa_text is not None and is_qa(f) else open(f, encoding='utf-8', errors='replace').read()
                for k, p in pats.items():
                    m = re.search(p, body, re.I)
                    if m: raise RuntimeError('REFUSING share pack: hygiene pattern "%s" matched %r in %s' % (k, m.group(0)[:40], rel(f)))
        aside = []                                              # what the list of files in DELIVERY.md does not say by itself
        if held:
            aside += ['', 'Not in this pack: %s. The pointer and key log of the recording session holds what was typed, and stays in the project with the recording.' % ', '.join(held)]
            self.log('  share_pack: %s left out (the pointer and key log of the recording session stays in the project)' % ', '.join(held))
        if own:
            aside += ['', 'qa.json is packed without %d hygiene pattern%s that %s own text: a pattern that lists what must not leave the project does. The qa.json of the project is unchanged.'
                      % (len(own), '' if len(own) == 1 else 's', 'matches its' if len(own) == 1 else 'match their')]
            self.log('  share_pack: qa.json is packed without %d hygiene pattern%s that %s own text' % (len(own), '' if len(own) == 1 else 's', 'matches its' if len(own) == 1 else 'match their'))
        loud = measure_loudness(self.film)
        manual = self._decisions_table()
        d = ['# DELIVERY — %s' % os.path.basename(self.film), '', '| | |', '|---|---|', '| duration | %.2f s |' % self.info['dur'],
             '| picture | %dx%d %s |' % (self.info['w'], self.info['h'], self.info['vcodec']), '| size | %.1f MB |' % (self.info['bytes'] / 1e6),
             '| loudness | I %.2f LUFS, TP %.2f dBTP (target -16 / -1.5) |' % (loud['I'], loud['TP']) if loud else '| loudness | no audio |',
             '| credit | %s |' % ('OMITTED' if self.cfg.get('creator_credit', True) is False else ('PRESENT' if self.CR.check(self.film, verbose=False) else 'MISSING')),
             '| ledger | %s |' % ('%d assets, 0 licence UNKNOWN (media_index.md)' % len(self.ledger.current()) if self.ledger else 'none'),
             '| QA | run `python qa_film.py` in the project; attach its output when sharing for approval |', '',
             '## In this pack', ''] + ['- ' + rel(f) for f in files] + aside + (['', '## YouTube chapters', '', 'Paste into the video description (tools/chapters.py, starts snapped to the cuts):', '', '```', chapters_block, '```'] if chapters_block else []) + ['',
             ] + (['## Reviewer notes — proposed, decided', '', 'Whole-cut notes snapped to the nearest edit boundary (tools/review_notes.py). Rejections are kept on purpose: the reviewer proposes, the editor decides.', '', notes_md, ''] if notes_md else []) + [
             '## Decisions kept manual', '', 'What no gate decided — a person did, and here is the record.', '', manual, ''] + self._honesty() + self._prefs() + [''] + self._sound() + [
             '## Feedback wanted', '', 'Say which: story · visuals · timing · facts (claims.json lists every spoken figure and where it is on screen) · approval.', '',
             labels_sentence(self.cfg) + draft_note(self.cfg, self.draft_mark) +
             (' Crafted with FDE Demo Builder · by Ahmed Awan.' if self.cfg.get('creator_credit', True) is not False else '')]
        delivery = os.path.join(self._tmp.name, 'DELIVERY.md'); open(delivery, 'w', encoding='utf-8').write('\n'.join(d) + '\n')
        out = os.path.join(self.dir, '%s_share_%s.zip' % (self.stem, self.stamp))
        LGM = _tool('ledger')
        with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(delivery, 'DELIVERY.md')
            for f in files:
                if qa_text is not None and is_qa(f):            # qa.json without the patterns that match their own text: the copy the scan read
                    z.writestr(rel(f), qa_text); continue
                if self.ledger and LGM is not None and hasattr(LGM, 'scrub_text') and os.path.abspath(f) == os.path.abspath(self.ledger.path):
                    with open(f, encoding='utf-8', newline='') as fh:
                        text, n = LGM.scrub_text(fh.read())
                    if n:                                       # a ledger 5.2.6 wrote can hold a speech provider's profile name and config path
                        z.writestr(rel(f), text); self.log('  share_pack: %d voice record%s scrubbed of provider configuration in the packed %s' % (n, '' if n == 1 else 's', rel(f)))
                        continue
                z.write(f, rel(f))
        latest = os.path.join(self.dir, '%s_share.zip' % self.stem); shutil.copyfile(out, latest)
        rec = {'preset': 'share_pack', 'file': rel(out), 'latest': rel(latest), 'files': len(files) + 1, 'size_mb': round(os.path.getsize(out) / 1e6, 2), 'with_source': with_source}
        self.outputs.append(rec); self.log('  %-14s %s  %d files  %.1f MB' % ('share_pack', rec['file'], rec['files'], rec['size_mb']))
        self._mark(rec)
        return rec

    def _decisions_table(self):
        """the decisions a person made and the artefact that records each: cut points, speeds, the take, reviewer notes, approvals, length."""
        P = self.project
        def J(rel, default=None):
            try:
                return json.load(open(os.path.join(P, rel), encoding='utf-8'))
            except (OSError, ValueError):
                return default
        tl = J('out/timeline.json', {}) or {}
        rows = [('final length', '%.2f s (%d frames at 30 fps)' % (self.info['dur'], int(round(self.info['dur'] * 30))), 'the narration clock + the %s tail' % ('closing' if tl.get('total') else '')),
                ('cut points', '%d cuts, %d seam rows%s' % (len(tl.get('cuts', [])), len(tl.get('seams', [])), ' (%s current)' % tl['current'] if tl.get('current') else ''), 'seams.json · out/timeline.json')]
        shots = tl.get('shots', [])
        rated = [(s.get('clip'), s['play'].get('rate')) for s in shots if isinstance(s.get('play'), dict) and isinstance(s['play'].get('rate'), (int, float))]
        rows.append(('speeds', ', '.join('%s %.2fx%s' % (c, r, ' reversed' if next((s for s in shots if s.get('clip') == c), {}).get('play', {}).get('reverse') else '') for c, r in rated) or 'no real-motion clip re-timed', 'cutlist.txt · shots.js play{}'))
        holds = tl.get('holds', [])
        rows.append(('holds', ', '.join('%s %.0f %%' % (h.get('id'), 100 * float(h.get('hold', 0))) for h in holds) or 'none declared', 'FILM.holds · STORYBOARD.md hold:'))
        takes = []
        tp = os.path.join(P, 'out', 'takes.jsonl')
        if os.path.exists(tp):
            for ln in open(tp, encoding='utf-8'):
                try:
                    takes.append(json.loads(ln))
                except ValueError:
                    pass
        if takes:
            last = takes[-1]
            rows.append(('take', 'take %d of %d (%.0f s wall, scene %s%s)' % (last['take'], len(takes), last['wall_s'], last['scene_md5'], (', gates %d/%d' % (last['gates']['pass'], last['gates']['pass'] + last['gates']['fail'])) if last.get('gates') else ''), 'out/takes.jsonl · .history/takes/'))
        else:
            rows.append(('take', 'no take ledger', 'out/takes.jsonl'))
        notes = J('out/review/review_notes.json', {}) or {}
        N = notes.get('notes', [])
        if N:
            rows.append(('reviewer notes', '%d accepted, %d rejected, %d pending' % (sum(1 for x in N if x.get('accepted') is True), sum(1 for x in N if x.get('accepted') is False), sum(1 for x in N if x.get('accepted') is None)), 'out/review/review_notes.json (table above)'))
        ap = J('out/review/approvals.json', {}) or {}
        A = ap.get('approvals', [])
        rows.append(('frame approvals', '%d START, %d END approved' % (sum(1 for a in A if a.get('start')), sum(1 for a in A if a.get('end'))) if A else 'none recorded', 'out/review/approvals.json · out/pairs/pairs.jpg'))
        sb = os.path.join(P, 'STORYBOARD.md')
        who = None
        if os.path.exists(sb):
            m = re.search(r'^\s*-\s*signed off by:\s*(\S.*)$', open(sb, encoding='utf-8', errors='replace').read(), re.M | re.I)
            who = m.group(1).strip() if m else None
        SS = self._sound_tool()
        if SS:
            try:
                state, rec = SS.listened(P, self.film)
            except Exception:
                state, rec = 'none', None
            rows.append(('listening', ('%s%s' % (rec['by'], ': %s' % rec['note'] if rec.get('note') else '')) if state == 'confirmed'
                         else 'nobody has confirmed listening to this build (the sound was measured, not auditioned)',
                         'out/review/sound_listened.json · out/sound_sheet.txt'))
        rows.append(('sign-off', who or 'not signed', 'STORYBOARD.md ## Locked'))
        esc = lambda s: str(s).replace('|', '/')
        return '\n'.join(['| decision | what was chosen | where it is recorded |', '|---|---|---|'] + ['| %s | %s | %s |' % (esc(a), esc(b), esc(c)) for a, b, c in rows])

    # ---- driver
    def run(self, presets, seconds=GIF_SECONDS, fill='band', with_source=False, closure='dip', closure_min=CLOSURE_MIN):
        self.log('EXPORT  %s  (%.2f s, %dx%d, master wav %s)' % (os.path.relpath(self.film, self.project), self.info['dur'], self.info['w'], self.info['h'],
                                                               'present' if os.path.exists(self.master) else 'MISSING'))
        for p in presets:
            if p not in PRESETS: raise SystemExit('unknown preset %r (choose from %s)' % (p, ', '.join(PRESETS)))
        order = [p for p in PRESETS if p in presets]            # share_pack last so it can pick up the variants
        for p in order:
            if p == 'gif_teaser': self.gif_teaser(seconds)
            elif p in ('vertical_9x16', 'square_1x1'): getattr(self, p)(fill)
            elif p == 'share_pack': self.share_pack(with_source)
            elif p == 'booth_loop': self.booth_loop(closure, closure_min)
            else: getattr(self, p)()
        man = os.path.join(self.dir, '%s_exports.json' % self.stem)
        json.dump({'film': os.path.relpath(self.film, self.project).replace('\\', '/'), 'when': self.stamp, 'outputs': self.outputs}, open(man, 'w', encoding='utf-8'), indent=1)
        self._tmp.cleanup()
        return self.outputs


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given, and from nowhere else, because the
    working folder and the project this tool lies in may hold another film; without --project upwards from the
    working folder, then from this file. The command line refuses a --project that is not a folder."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base or os.getcwd())
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')): return d
            nd = os.path.dirname(d)
            if nd == d: break
            d = nd
    return os.path.abspath(start or os.getcwd())


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--project'); ap.add_argument('--film', help='film path relative to the project (default: film.json output)')
    ap.add_argument('--preset', default='', help='comma-separated: ' + ','.join(PRESETS)); ap.add_argument('--all', action='store_true')
    ap.add_argument('--seconds', type=float, default=GIF_SECONDS, help='gif_teaser length (default 12)')
    ap.add_argument('--fill', choices=('band', 'crop', 'reflow', 'auto'), default='band',
                    help='vertical/square framing: band (default) | crop (edge energy) | reflow (follow the camera from out/stage_reflow_*.json) | auto')
    ap.add_argument('--burn-ass', action='store_true', help='add the burn_ass preset (the .ass sidecar burned in by libass)')
    ap.add_argument('--closure', choices=('dip', 'hardcut'), default='dip', help='booth_loop: dip to the plate (default) or a hard cut where the first/last frames\' edges align')
    ap.add_argument('--closure-min', type=float, default=CLOSURE_MIN, help='booth_loop --closure hardcut: minimum column-profile match (default 0.6; below it the dip is kept)')
    ap.add_argument('--with-source', action='store_true', help='share_pack: include the authored scene set')
    ap.add_argument('--json', action='store_true'); ap.add_argument('--selftest', action='store_true')
    ap.add_argument('--selftest-honesty', action='store_true', help='only the rows that need no film: the v5.3 DELIVERY.md section and sentence, what a share pack never carries, --project (a few seconds)')
    ns = ap.parse_args(argv)
    if ns.selftest_honesty:
        print('export honesty selftest OK: ' + ' / '.join(_selftest_honesty())); return 0
    if ns.selftest: return selftest()
    if ns.project and not os.path.isdir(ns.project):            # a mistyped path is never looked up in the folders above it: that would be another film
        print('export.py: %s is not a folder (--project DIR)' % ns.project, file=sys.stderr); return 2
    presets = list(PRESETS) if ns.all else [p.strip() for p in ns.preset.split(',') if p.strip()]
    if ns.burn_ass and 'burn_ass' not in presets: presets.append('burn_ass')
    if not presets: ap.print_help(); return 2
    ex = Exporter(find_project(ns.project), ns.film, verbose=not ns.json)
    outs = ex.run(presets, ns.seconds, ns.fill, ns.with_source, ns.closure, ns.closure_min)
    if ns.json: print(json.dumps(outs, indent=1))
    return 0


# ----------------------------------------------------------------------------------------------- selftest
def selftest():
    """A synthetic 6 s 1920x1080 'film' (testsrc2 + tone at -16 LUFS, credit stamped) in a temp project; every preset runs;
    outputs are probed for dimensions, duration, loudness, credit, and the share pack for its contents and refusals."""
    with tempfile.TemporaryDirectory(prefix='fde_export_selftest_') as td:
        out = os.path.join(td, 'out'); os.makedirs(out)
        json.dump({'name': 'film', 'output': 'out/Acme_Test_Film.mp4', 'bed': None}, open(os.path.join(td, 'film.json'), 'w'))
        json.dump({'hygiene_patterns': {'email': r'[\w.+-]+@[\w-]+\.[a-z]{2,}'}}, open(os.path.join(td, 'qa.json'), 'w'))
        json.dump({'claims': []}, open(os.path.join(td, 'claims.json'), 'w'))
        master, tone = os.path.join(out, 'master_film.wav'), os.path.join(td, 'tone.wav')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=330:sample_rate=48000', '-t', '6',
            '-af', 'tremolo=f=0.5:d=0.6', '-ac', '2', '-c:a', 'pcm_s24le', tone])
        gain = LUFS_NARRATION - measure_loudness(tone)['I']        # a realistic master sits at -16 LUFS like build_film.py's
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', tone, '-af', 'volume=%.2fdB' % gain, '-c:a', 'pcm_s24le', master])
        raw = os.path.join(td, 'pre.mp4')                         # a dark scene with movement, fading from black like the film template
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'testsrc2=size=1920x1080:rate=30', '-i', master, '-t', '6',
            '-vf', 'eq=brightness=-0.35,fade=t=in:st=0:d=0.3', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '256k', '-shortest', raw])
        sys.path.insert(0, os.path.join(HERE, '..', '..')); CR = importlib.import_module('credit')
        film = os.path.join(out, 'Acme_Test_Film.mp4'); CR.stamp(raw, film)
        open(os.path.join(out, 'Acme_Test_Film.srt'), 'w').write('1\n00:00:00,100 --> 00:00:02,000\nAcme is fictional.\n')
        open(os.path.join(out, 'Acme_Test_Film.vtt'), 'w').write('WEBVTT\n\n1\n00:00:00.100 --> 00:00:02.000\nAcme is fictional.\n')
        # a minimal .ass sidecar (the shape tools/captions_ass.py writes) for the burn_ass preset; libass must be in this ffmpeg
        has_libass = ' ass ' in subprocess.run(['ffmpeg', '-hide_banner', '-filters'], capture_output=True, text=True).stdout.replace('\t', ' ')
        open(os.path.join(out, 'Acme_Test_Film.ass'), 'w', encoding='utf-8-sig').write(
            '[Script Info]\nScriptType: v4.00+\nPlayResX: 1920\nPlayResY: 1080\nWrapStyle: 2\nScaledBorderAndShadow: yes\n\n[V4+ Styles]\n'
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, '
            'Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
            'Style: Default,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,0,0,0,0,100,100,0,0,1,1.5,2.5,2,192,192,112,1\n\n[Events]\n'
            'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'
            'Dialogue: 0,0:00:00.50,0:00:03.00,Default,,0,0,0,,{\\k50}Acme {\\k60}is {\\k80}fictional.\n')
        # tools/chapters.py outputs the share pack carries, and a stage reflow table for the camera-following square crop
        open(os.path.join(out, 'chapters.vtt'), 'w').write('WEBVTT\n\n1\n00:00:00.000 --> 00:00:03.000\nOpen\n\n2\n00:00:03.000 --> 00:00:06.000\nClose\n')
        open(os.path.join(out, 'chapters_youtube.txt'), 'w').write('00:00 Open\n00:03 Close\n')
        os.makedirs(os.path.join(out, 'review'), exist_ok=True)
        json.dump({'film': 'film', 'timeline': 'out/timeline.json', 'notes': [
            {'n': 1, 't': 2.9, 'shot': {'t': 3.0, 'label': 'cut 1', 'delta': 0.1}, 'note': 'the cut lands a hair early', 'kind': 'cut', 'by': 'R', 'accepted': True, 'why': 'moved it onto the word'},
            {'n': 2, 't': 5.5, 'shot': {'t': 6.0, 'label': 'tail', 'delta': 0.5}, 'note': 'hold the close longer', 'kind': 'rhythm', 'by': 'R', 'accepted': False, 'why': 'the credit needs the 3.6 s tail as is'}]},
            open(os.path.join(out, 'review', 'review_notes.json'), 'w', encoding='utf-8'))
        json.dump({'format': '1:1', 'out': [1080, 1080], 'stage': [1280, 720], 'crop': [720, 720], 'fps': 30, 'tau': 0.6, 'dead': 0.18,
                   'rects': [{'t': round(i / 30.0, 4), 'x': round(min(560.0, i * 4.0), 2), 'y': 0, 'w': 720, 'h': 720} for i in range(181)]},
                  open(os.path.join(out, 'stage_reflow_1x1.json'), 'w'))
        ex = Exporter(td, verbose=True)
        presets = list(PRESETS) if has_libass else [p for p in PRESETS if p != 'burn_ass']
        outs = ex.run(presets, seconds=2.0, fill='band')
        by = {o['preset']: o for o in outs}
        assert set(by) == set(presets) | {'booth_loop_silent'}, sorted(by)
        if has_libass:
            assert by['burn_ass']['w'] == 1920 and by['burn_ass']['credit'] == 'PRESENT' and by['burn_ass']['subtitles'].endswith('.ass'), by['burn_ass']
        else:
            print('  note: this ffmpeg has no libass — burn_ass skipped')
        assert by['booth_loop']['loop_plate'] == DEFAULT_PLATE, by['booth_loop']
        assert abs(by['booth_loop']['dur'] - (6.0 + LOOP_PAD)) < 0.15 and by['booth_loop']['credit'] == 'PRESENT', by['booth_loop']
        assert by['booth_loop']['loop_seam_luma'][0] < 20 and by['booth_loop']['loop_seam_luma'][1] < 20, by['booth_loop']
        assert by['booth_loop_silent']['lufs'] is None and by['booth_loop_silent']['credit'] == 'PRESENT'
        assert by['linkedin']['w'] == 1920 and -17 <= by['linkedin']['lufs'] <= -15, by['linkedin']
        assert -15 <= by['youtube']['lufs'] <= -13 and by['youtube']['tp'] <= -1.0 and by['youtube']['video'].startswith('stream copy'), by['youtube']
        assert (by['vertical_9x16']['w'], by['vertical_9x16']['h']) == (1080, 1920) and by['vertical_9x16']['credit'] == 'PRESENT'
        assert (by['square_1x1']['w'], by['square_1x1']['h']) == (1080, 1080) and by['square_1x1']['credit'] == 'PRESENT'
        assert os.path.exists(os.path.join(out, 'Acme_Test_Film_vertical_9x16.captions.md'))
        assert by['gif_teaser']['w'] == 960 and abs(by['gif_teaser']['dur'] - (2.0 + GIF_CREDIT_HOLD)) < 0.3, by['gif_teaser']
        with zipfile.ZipFile(os.path.join(td, by['share_pack']['latest'])) as zf:
            names = zf.namelist(); delivery = zf.read('DELIVERY.md').decode('utf-8')
        assert 'DELIVERY.md' in names and 'out/Acme_Test_Film.mp4' in names and 'out/Acme_Test_Film.srt' in names and 'out/Acme_Test_Film_linkedin.mp4' in names, names
        assert 'out/Acme_Test_Film.vtt' in names and 'out/Acme_Test_Film.ass' in names and 'out/chapters.vtt' in names and 'out/chapters_youtube.txt' in names, names
        assert '## YouTube chapters' in delivery and '00:03 Close' in delivery and 'Crafted with FDE Demo Builder · by Ahmed Awan' in delivery, delivery[-600:]
        assert '## Reviewer notes' in delivery and '**accepted**' in delivery and '**rejected**' in delivery and '1 accepted, 1 rejected, 0 pending' in delivery and 'out/review/review_notes.json' in names, delivery[-900:]
        assert '## Decisions kept manual' in delivery and '| final length |' in delivery and '| cut points |' in delivery and '| reviewer notes | 1 accepted, 1 rejected, 0 pending' in delivery and '| sign-off | not signed' in delivery, delivery[-1500:]
        assert not any(n.startswith(('vo/', 'broll/')) or 'seg_' in n or n.endswith('.wav') for n in names), names
        # v5.3: the new section is there, and a project without "labels" keeps the 5.2.6 closing sentence word for word
        assert delivery.rstrip().endswith(LEGACY_HONESTY + ' Crafted with FDE Demo Builder · by Ahmed Awan.'), delivery[-200:]
        assert delivery.index('## Decisions kept manual') < delivery.index('## What is real, rebuilt and synthetic') < delivery.index('## Feedback wanted'), delivery[-1500:]
        assert '| data | film.json has no "labels"' in delivery and '| third-party footage | no media ledger' in delivery, delivery[-1500:]
        # v5.3: a project without prefs, a sound sheet or a camera policy gets none of the new sections (the notes are as on 5.2.6)
        assert '## Standing preferences' not in delivery and '## Sound' not in delivery and '| listening |' not in delivery, delivery[-1500:]
        # v5.3: the Draft mark. A film whose record says nothing about it is exported as before: no key in any record. One whose take
        # says the scene drew the mark is exported too; every preset warns and its record says so
        assert ex.draft_mark is False and not any('draft_mark' in o for o in outs), outs
        TKM = _tool('takes')
        if TKM is not None and hasattr(TKM, 'film_mark'):
            import contextlib, io
            TKM.record(td, 60, 180, 1, film='out/Acme_Test_Film.mp4', draft_mark=True, picture='out/seg_film.mp4')
            said = io.StringIO()
            with contextlib.redirect_stdout(said):
                marked = Exporter(td, verbose=True).run(['youtube', 'share_pack'])
            listed = json.load(open(os.path.join(out, 'Acme_Test_Film_exports.json'), encoding='utf-8'))['outputs']
            assert [o['preset'] for o in marked] == ['youtube', 'share_pack'] and all(o.get('draft_mark') is True for o in marked + listed) \
                and said.getvalue().count('  ' + DRAFT_WARN + '\n') == 2, said.getvalue()
            # the notes in the pack. While the status is not approved they hold no sentence about a late render. Once film.json says
            # approved and the pictures on record still carry the mark, the closing paragraph says so, before the credit
            def notes_of(rec):
                with zipfile.ZipFile(os.path.join(td, rec['latest'])) as zf:
                    return zf.read('DELIVERY.md').decode('utf-8')
            assert DRAFT_NOTE not in notes_of(marked[1]), notes_of(marked[1])[-300:]
            cfg_draft = open(os.path.join(td, 'film.json')).read()
            json.dump(dict(json.loads(cfg_draft), status=' Approved '), open(os.path.join(td, 'film.json'), 'w'))
            late = Exporter(td, verbose=False); late.run(['share_pack'])
            assert late.draft_mark is True and (LEGACY_HONESTY + ' ' + DRAFT_NOTE + ' Crafted with FDE Demo Builder') in notes_of(late.outputs[0]), notes_of(late.outputs[0])[-400:]
            os.remove(os.path.join(out, 'takes.jsonl'))
            assert Exporter(td, verbose=False).draft_mark is False
            clean = Exporter(td, verbose=False); clean.run(['share_pack'])           # approved, and nothing on record says the pictures carry the mark
            assert DRAFT_NOTE not in notes_of(clean.outputs[0]), notes_of(clean.outputs[0])[-300:]
            open(os.path.join(td, 'film.json'), 'w').write(cfg_draft)
        # v5.3: a span or a review patch (tools/span.py) is never exported
        if _tool('span') is not None:
            json.dump({'kind': 'span', 'range': {'from': 1.0, 'to': 3.0}}, open(os.path.join(out, 'Acme_Test_Film.json'), 'w'))
            try:
                Exporter(td, verbose=False); raise AssertionError('a span must be refused')
            except RuntimeError as e:
                assert str(e).startswith('REFUSING: Acme_Test_Film.mp4 is a span') and 'one full render' in str(e), e
            os.remove(os.path.join(out, 'Acme_Test_Film.json'))
        # hard-cut loop closure: a film whose only vertical edge travels across the frame has no matching (last, first) pair, so the
        # dip must be kept and say why; a film whose head and tail repeat the same frames must cut
        drift_raw, drift = os.path.join(td, 'drift_raw.mp4'), os.path.join(out, 'Drift_Film.mp4')
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'lavfi', '-i', "color=c=0x202020:s=1920x1080:r=30,drawbox=x='100+t*250':y=200:w=40:h=600:c=white:t=fill",
            '-i', master, '-t', '6', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-shortest', drift_raw])
        CR.stamp(drift_raw, drift)
        exh = Exporter(td, film='out/Drift_Film.mp4', verbose=False); exh.run(['booth_loop'], closure='hardcut')
        rh = exh.outputs[0]
        assert rh['closure'].startswith('dip (hardcut fallback') and rh['closure_score'] < CLOSURE_MIN and abs(rh['dur'] - (6.0 + LOOP_PAD)) < 0.15, rh
        loopy = os.path.join(out, 'Loopy_Film.mp4')
        # a film whose opening 0.5 s repeats its final 0.5 s (head = tail frames of the synthetic picture): the hard cut must find it
        sh(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-i', raw, '-filter_complex',
            "[0:v]trim=start=5.5:end=6,setpts=PTS-STARTPTS[h];[0:v]trim=start=0.5:end=6,setpts=PTS-STARTPTS[b];[h][b]concat=n=2:v=1:a=0[v]", '-map', '[v]', '-map', '0:a', '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', '-c:a', 'copy', '-shortest', os.path.join(td, 'loopy_raw.mp4')])
        CR.stamp(os.path.join(td, 'loopy_raw.mp4'), loopy)
        exl = Exporter(td, film='out/Loopy_Film.mp4', verbose=False); exl.run(['booth_loop'], closure='hardcut')
        rl = exl.outputs[0]
        assert rl['closure'] == 'hardcut' and rl['closure_score'] >= CLOSURE_MIN and rl['cut_at'][1] - rl['cut_at'][0] > 1.0 and rl['dur'] < 6.0 + 0.1 and rl['credit'] == 'PRESENT', rl
        assert exh.cut is None and exl.cut is None and os.path.normcase(os.path.abspath(exl.master)) == os.path.normcase(os.path.abspath(master)), \
            'a film that is not a cut-down keeps the master it had on 5.2.6'
        # v5.3: a cut-down (tools/cutdown.py) takes its own master, refuses the long film's reflow table and packs no chapters
        if _tool('cutdown') is not None:
            cut_home = os.path.join(out, 'cuts', 'short'); os.makedirs(cut_home)
            shutil.copyfile(master, os.path.join(cut_home, 'master.wav'))
            json.dump({'cut': 'short', 'film': 'out/Acme_Test_Film.mp4', 'output': 'out/Loopy_Film.mp4', 'sentences': []}, open(os.path.join(cut_home, 'cut.json'), 'w'))
            exc = Exporter(td, film='out/Loopy_Film.mp4', verbose=False)
            assert exc.cut and exc.cut['cut'] == 'short' and os.path.normcase(exc.master) == os.path.normcase(os.path.join(cut_home, 'master.wav')), exc.master
            try:
                exc.run(['square_1x1'], fill='reflow'); raise AssertionError('--fill reflow must be refused on a cut-down')
            except RuntimeError as e:
                assert 'cannot be used on a cut-down' in str(e), e
            exc = Exporter(td, film='out/Loopy_Film.mp4', verbose=False); exc.run(['share_pack'])
            with zipfile.ZipFile(os.path.join(td, exc.outputs[0]['latest'])) as zf:
                cut_names = zf.namelist()
            assert 'out/Loopy_Film.mp4' in cut_names and 'out/chapters.vtt' not in cut_names and 'out/chapters_youtube.txt' not in cut_names, cut_names
            os.remove(os.path.join(cut_home, 'master.wav'))
            exc = Exporter(td, film='out/Loopy_Film.mp4', verbose=False)
            assert exc.cut and not os.path.exists(exc.master) and exc.master != master, 'a cut-down with no master of its own never takes the long film\'s'
            shutil.rmtree(os.path.join(out, 'cuts'))
        # v5.3: a second-language cut (film.json "variants") takes the master of its own build, never the source film's, and packs none of
        # the source film's notes; the source film, and a film.json with no "variants", are read as before
        cfg_was = open(os.path.join(td, 'film.json')).read()
        json.dump(dict(json.loads(cfg_was), variants=[{'lang': 'ja', 'script': 'vo_script_ja.py', 'name': 'film_nihongo', 'output': 'out/Loopy_Film.mp4'}, {'lang': 'de'}, 'de', {'lang': ''}]),
                  open(os.path.join(td, 'film.json'), 'w'))
        shutil.copyfile(os.path.join(out, 'Loopy_Film.mp4'), os.path.join(out, 'film_de.mp4')); shutil.copyfile(master, os.path.join(out, 'master_film_de.wav'))
        exv = Exporter(td, film='out/film_de.mp4', verbose=False)                  # named by the default: out/<name>_<lang>.mp4, with out/master_<name>_<lang>.wav
        assert exv.variant == 'de' and exv.cut is None and os.path.normcase(exv.master) == os.path.normcase(os.path.join(out, 'master_film_de.wav')), exv.master
        exv = Exporter(td, film='out/Loopy_Film.mp4', verbose=False)               # named by its "output"; out/master_film_nihongo.wav is not there
        assert exv.variant == 'ja' and not os.path.exists(exv.master) and exv.master != master and 'master_film_nihongo.wav' in exv._own_master, \
            'a second-language cut with no master of its own never takes the source film\'s'
        exv.run(['share_pack'])
        with zipfile.ZipFile(os.path.join(td, exv.outputs[0]['latest'])) as zf:
            var_names = zf.namelist()
        assert 'out/Loopy_Film.mp4' in var_names and 'out/chapters.vtt' not in var_names and 'out/chapters_youtube.txt' not in var_names, var_names
        exo = Exporter(td, verbose=False)
        assert exo.variant is None and exo.cut is None and os.path.normcase(os.path.abspath(exo.master)) == os.path.normcase(os.path.abspath(master)), 'the source film keeps its own master'
        open(os.path.join(td, 'film.json'), 'w').write(cfg_was)
        for f in ('film_de.mp4', 'master_film_de.wav'):
            os.remove(os.path.join(out, f))
        # smart crop path + hygiene refusal
        ex2 = Exporter(td, verbose=False); ex2.run(['square_1x1'], fill='crop')
        assert ex2.outputs[0]['mode'] == 'crop' and 0 <= ex2.outputs[0]['crop_x'] <= 1920 - 1080
        # camera-following crop from the stage reflow table: one pass through sendcmd + crop, 1080x1080, credit present
        ex3 = Exporter(td, verbose=False); ex3.run(['square_1x1'], fill='reflow')
        r3 = ex3.outputs[0]
        assert r3['mode'] == 'reflow' and r3['rects'] == 181 and r3['moves'] > 100 and r3['crop'] == [1080, 1080] and (r3['w'], r3['h']) == (1080, 1080) and r3['credit'] == 'PRESENT', r3
        assert os.path.exists(os.path.join(td, 'out', 'Acme_Test_Film_square_1x1.captions.md'))
        ex3b = Exporter(td, verbose=False); ex3b.run(['vertical_9x16'], fill='auto')      # no 9:16 table -> auto falls back to band
        assert ex3b.outputs[0]['mode'] == 'band', ex3b.outputs[0]
        # a light skin: the booth loop dips to the skin's paper, not to black
        skin_src = os.path.join(HERE, '..', 'skins', 'paper.json')
        if os.path.exists(skin_src):
            os.makedirs(os.path.join(td, 'skins'), exist_ok=True); shutil.copyfile(skin_src, os.path.join(td, 'skins', 'paper.json'))
            json.dump({'name': 'film', 'output': 'out/Acme_Test_Film.mp4', 'bed': None, 'skin': 'skins/paper.json'}, open(os.path.join(td, 'film.json'), 'w'))
            ex4 = Exporter(td, verbose=False); ex4.run(['booth_loop'])
            r4 = ex4.outputs[0]
            assert r4['loop_plate'] == '#F4F1EA' and r4['loop_seam_luma'][1] > 180, r4     # last frame on the paper (the synthetic film still opens from black)
            json.dump({'name': 'film', 'output': 'out/Acme_Test_Film.mp4', 'bed': None}, open(os.path.join(td, 'film.json'), 'w'))
        open(os.path.join(td, 'claims.json'), 'w').write('{"claims": [{"phrase": "mail someone@example.com"}]}')
        try:
            Exporter(td, verbose=False).run(['share_pack']); raise AssertionError('share pack must refuse a hygiene hit')
        except RuntimeError as e:
            assert 'hygiene' in str(e)
        # v5.3: a ledger 5.2.6 wrote goes into a --with-source pack scrubbed, and unlicensed third-party footage refuses the pack
        json.dump({'claims': []}, open(os.path.join(td, 'claims.json'), 'w'))
        # the check list of a scaffolded project: one pattern that cannot match its own text, and one that lists names and does
        qa5 = {'hygiene_patterns': {'OCI OCID': 'ocid1[.][a-z]+[.]oc1', 'customer names (add yours)': '(ExampleCustomerA|ExampleCustomerB)'}}
        json.dump(qa5, open(os.path.join(td, 'qa.json'), 'w'))
        # the authored scene, and beside it the copy of the events file that export_timeline.js writes for the scene
        os.makedirs(os.path.join(td, 'scenes'), exist_ok=True)
        open(os.path.join(td, 'scenes', 'film.html'), 'w').write('<html><body><div id="stage"></div><script src="events_data.js"></script></body></html>\n')
        open(os.path.join(td, 'scenes', 'events_data.js'), 'w').write('/* generated by export_timeline.js from events.jsonl */\nwindow.EVENTS = [{"type": "key", "t": 1.2, "key": "a"}];\n')
        raw = "{'provider': 'oci_speech', 'voice': 'AcmeGuide', 'profile': 'PRIVATEPROFILE', 'config_file': 'C:/Users/someone/.acme/config'}"
        old = {'id': 'voice_001', 'kind': 'voice', 'path': 'vo/film_hook.mp3', 'sha256': '0' * 64, 'bytes': 1, 'probe': {}, 'description': 'narration phase hook',
               'source': {'kind': 'generated', 'url': None, 'recording': None, 'window': None, 'provider': 'edge-tts', 'voice': raw},
               'licence': {'name': 'Generated speech (edge-tts)', 'url': '', 'attribution': '', 'commercial_ok': True}, 'added_by': 'adopt', 'used_in': []}
        open(os.path.join(td, 'media.jsonl'), 'w', encoding='utf-8').write(json.dumps(old) + '\n')
        # v5.3: what a project with grade groups, its own looks, standing preferences and the sound sheet adds to the pack and to DELIVERY.md
        open(os.path.join(td, 'grade_groups.json'), 'w').write('{"groups": []}\n')
        os.makedirs(os.path.join(td, 'looks'), exist_ok=True); open(os.path.join(td, 'looks', 'acme_night.json'), 'w').write('{"name": "acme_night"}\n')
        open(os.path.join(out, 'sound_sheet.txt'), 'w').write('SOUND SHEET  Acme_Test_Film.mp4\n')
        open(os.path.join(out, 'wording_sheet.md'), 'w').write('# Wording sheet: film\n')
        json.dump({'written': '2026-12-07 09:00', 'in_effect': [{'kind': 'ban', 'target': 'qa.json banned_phrases'}], 'overridden': [], 'held': [], 'text_only': 1},
                  open(os.path.join(out, 'prefs_applied.json'), 'w'))
        os.makedirs(os.path.join(td, 'audio'), exist_ok=True)
        open(os.path.join(td, 'audio', 'sound_sheet.py'), 'w').write(
            'def listened(project, film):\n    return "none", None\n\n\ndef delivery_lines(project, film=None, level=2):\n'
            '    return ["#" * level + " Sound", "", "The sound was measured, not auditioned: nobody has confirmed listening to this film."]\n')
        ex5 = Exporter(td, verbose=False); ex5.run(['share_pack'], with_source=True)
        with zipfile.ZipFile(os.path.join(td, ex5.outputs[0]['latest'])) as zf:
            packed = zf.read('media.jsonl').decode('utf-8'); names5 = zf.namelist(); delivery5 = zf.read('DELIVERY.md').decode('utf-8')
            qa_packed = zf.read('qa.json').decode('utf-8')
        assert all(n in names5 for n in ('grade_groups.json', 'looks/acme_night.json', 'out/sound_sheet.txt', 'out/wording_sheet.md')) and 'out/prefs_applied.json' not in names5, names5
        # v5.3: the scene goes into a source pack and the copy of the events file beside it does not; the notes say so
        assert 'scenes/film.html' in names5 and 'scenes/events_data.js' not in names5 and 'Not in this pack: scenes/events_data.js.' in delivery5, names5
        # v5.3: a pattern that lists names matches its own text in qa.json. The pack is made, its qa.json holds neither that
        # pattern nor a name, the notes give the number, and the project's file is as it was
        assert list(json.loads(qa_packed)['hygiene_patterns']) == ['OCI OCID'] and 'ExampleCustomer' not in qa_packed, qa_packed
        assert 'qa.json is packed without 1 hygiene pattern that matches its own text' in delivery5 and '- qa.json' in delivery5, delivery5[:1500]
        assert json.load(open(os.path.join(td, 'qa.json'))) == qa5, 'export never rewrites the qa.json of the project'
        assert delivery5.index('## What is real, rebuilt and synthetic') < delivery5.index('## Standing preferences') < delivery5.index('## Sound') < delivery5.index('## Feedback wanted'), delivery5[-1800:]
        assert '| in effect | 1: ban (1) |' in delivery5 and 'measured, not auditioned' in delivery5 and '| listening | nobody has confirmed listening to this build' in delivery5, delivery5[-1800:]
        assert 'PRIVATEPROFILE' not in packed and '.acme/config' not in packed and '"voice": "AcmeGuide"' in packed, packed[:300]
        assert 'PRIVATEPROFILE' in open(os.path.join(td, 'media.jsonl'), encoding='utf-8').read(), 'export never rewrites the project ledger (ledger.py adopt does)'
        # the same name under another key of qa.json still refuses the pack: the scan reads the packed copy with every pattern
        json.dump(dict(qa5, never_on_screen=['ExampleCustomerB']), open(os.path.join(td, 'qa.json'), 'w'))
        try:
            Exporter(td, verbose=False).run(['share_pack'], with_source=True); raise AssertionError('a listed name under another key of qa.json must refuse the pack')
        except RuntimeError as e:
            assert 'hygiene pattern "customer names (add yours)"' in str(e) and 'ExampleCustomerB' in str(e) and str(e).endswith('in qa.json'), e
        json.dump({}, open(os.path.join(td, 'qa.json'), 'w'))
        os.makedirs(os.path.join(td, 'assets'), exist_ok=True); open(os.path.join(td, 'assets', 'stock_city.mp4'), 'wb').write(b'stock')
        ex5.ledger.add('assets/stock_city.mp4', kind='footage')
        try:
            Exporter(td, verbose=False).run(['share_pack']); raise AssertionError('share pack must refuse third-party footage with no licence')
        except RuntimeError as e:
            assert 'third-party footage' in str(e) and 'stock_city' in str(e), e
    honesty = _selftest_honesty()
    print('export selftest OK: booth_loop(+silent, seam, skin plate) / linkedin / youtube(-14 linear, stream copy) / vertical_9x16(band, auto) / '
          'square_1x1(band+crop+reflow sendcmd table) / gif_teaser / burn_ass(%s) / share_pack(+.vtt/.ass/chapters/YouTube block/reviewer notes, +refusal) / booth_loop --closure hardcut (fallback + cut)' % ('libass' if has_libass else 'skipped'))
    print('export selftest OK (v5.3): DELIVERY.md section and closing sentence / 5.2.6 sentence kept without labels / scrubbed ledger in a source pack / '
          'unlicensed third-party footage refused / a span refused / a cut-down takes its own master, no reflow table and no chapters / '
          'a second-language cut takes its own master and no chapters / '
          'a film with the Draft mark on record is exported with a warning for every preset and the key in its record / '
          'DELIVERY.md in its share pack names the mark once the status says approved, and at no other time / '
          'standing preferences, the sound section and the listening row in DELIVERY.md / grade groups, looks and the two sheets packed / '
          'the copy of the events file stays out of a source pack and the notes say so / qa.json is packed without a pattern that matches its own text, '
          'and the same name under another key still refuses the pack / ' + ' / '.join(honesty))
    return 0


def _selftest_honesty():
    """labels_sentence() and honesty_section() on synthetic projects: no film, no ffmpeg. Also run alone by --selftest-honesty."""
    done = []
    assert labels_sentence({}) == LEGACY_HONESTY and labels_sentence({'labels': None}) == LEGACY_HONESTY and labels_sentence(None) == LEGACY_HONESTY
    full = labels_sentence({'labels': {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': 'Rebuilt for this film', 'time_lapse': True, 'draft': True,
                                       'close_small_print': 'Figures from a test run in November.'}})
    assert full == ('The data is synthetic and the film says so on screen: "Fictional company · synthetic data". Rebuilt interfaces are labelled "Rebuilt for this film". '
                    'Shortened waits carry a time-lapse tag. The film carries a draft tag. Small print at the close: "Figures from a test run in November."'), full
    assert 'draft tag' not in labels_sentence({'labels': {'synthetic_data': False, 'draft': True}, 'status': 'Approved'})
    # the draft tag is named only while the scene draws it: "draft": true and a status other than approved, read as the scene reads it
    bom, nel = chr(0xFEFF), chr(0x85)                       # JavaScript's trim() removes the first and leaves the second
    tagged = lambda status, draft=True: 'draft tag' in labels_sentence({'labels': {'synthetic_data': False, 'draft': draft}, 'status': status})
    assert not tagged(' Approved ') and not tagged('APPROVED\n') and not tagged(bom + 'approved') and tagged('approved' + nel) and tagged('draft') and tagged('') and tagged(None) \
        and not tagged('draft', 'yes') and not tagged(None, 1) and not tagged('draft', False)
    assert [film_status({'status': s}) for s in ('Approved', '  APPROVED\n', bom + 'approved', 'approved' + nel, 'Draft ', '', None, 5)] \
        == ['approved', 'approved', 'approved', 'approved' + nel, 'draft', 'draft', 'draft', '5'] and film_status({}) == 'draft' and film_status([]) == 'draft'
    done.append('the draft tag is named only while the scene draws it: the status is read trimmed and without regard to capitals')
    bare = labels_sentence({'labels': {'synthetic_data': False, 'rebuilt_interface': False, 'time_lapse': False, 'draft': False, 'close_small_print': False}})
    assert bare == 'The film carries no synthetic-data label. Rebuilt interfaces carry no label on screen; the table above lists them.' and 'Fictional company' not in bare, bare
    done.append('the closing sentence follows film.json labels')
    LG = _tool('ledger')
    with tempfile.TemporaryDirectory(prefix='fde_export_honesty_') as td:
        def put(rel, data):
            p = os.path.join(td, rel); os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, 'wb' if isinstance(data, bytes) else 'w', **({} if isinstance(data, bytes) else {'encoding': 'utf-8'})) as f:
                f.write(data)
        # as 5.2.6 left it: nothing new on record, and every row says so instead of guessing
        put('film.json', json.dumps({'name': 'film'}))
        legacy = '\n'.join(honesty_section(td))
        assert legacy.startswith('## What is real, rebuilt and synthetic') and '| recorded on the product | the storyboard was not read |' in legacy \
            and '| third-party footage | no media ledger' in legacy and '| voices | no media ledger' in legacy and '| data | film.json has no "labels"' in legacy \
            and '| figures | no claims.json |' in legacy and '| time |' not in legacy and '| invented names |' not in legacy, legacy
        done.append('a project with no labels, ledger, storyboard or claims gets rows that say what is missing')
        for odd in ([], {'values': [{'id': 'a', 'value': 3}], 'claims': 'text'}, {'values': {'a': None, 'b': {'status': 5}, 'c': {'status': 'weird'}}}, 'text'):
            put('claims.json', json.dumps(odd))
            assert '| figures |' in '\n'.join(honesty_section(td)), odd
        os.remove(os.path.join(td, 'claims.json'))
        done.append('a claims.json of an unexpected shape costs the figures row its detail, never the section')
        cfg = {'name': 'film', 'labels': {'synthetic_data': 'Fictional company · synthetic data', 'rebuilt_interface': False, 'time_lapse': False, 'draft': False, 'close_small_print': False}}
        put('film.json', json.dumps(cfg))
        put('STORYBOARD.md', '---\ntitle: Acme Monday\nversion: 1\n---\n\n## Beat 01 — The old way (0.0–7.4, ~7.4 s)\n- real: recreated\n- picture: product\n\n'
                             '## Beat 02 — The notebook (7.4–20.0, ~12.6 s)\n- real: recorded\n- clip: nb\n')
        put('claims.json', json.dumps({'claims': [{'phrase': 'Three regions are over target', 'source': 'notebook Part 3'}],
                                       'values': {'a': {'value': 3, 'status': 'measured'}, 'b': {'value': 18, 'status': 'measured'}, 'c': {'value': 40, 'status': 'modelled'}, 'd': 7}}))
        put('vo_script.py', 'VOICES = {"narrator": ("en-US-AcmeNeural", "+3%")}\nSCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", "text": "Acme is fictional."}]}}\nPLACED = {}\n')
        for rel, data in (('recording.mp4', b'rec'), ('vo/film_hook.mp3', b'hook'), ('assets/stock_city.mp4', b'stock')):
            put(rel, data)
        text = '\n'.join(honesty_section(td, cfg))
        assert '| recorded on the product | 1 beat: 02 The notebook |' in text and '1 beat built for the film, not recorded: 01 The old way. They carry no tag on screen' in text, text
        assert '| data | synthetic; labelled on screen "Fictional company · synthetic data" |' in text and '| time | no time-lapse tag' in text, text
        assert '| figures | 4 values on screen: 2 measured, 1 modelled, 1 no status recorded; 1 spoken claim traced to a source |' in text, text
        if LG is not None:
            L = LG.Ledger(td); L.adopt(verbose=False)
            L.record_footage('assets/stock_city.mp4', 'stock', {'name': 'Acme Stock Standard Licence', 'commercial_ok': True}, None,
                             {'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour', 'legible_text': 'none readable', 'checked_by': 'A. Reviewer'})
            L.record_people('assets/stock_city.mp4', 'behind', 'A. Reviewer')
            L.record_name('Acme Freight', register='national company register', result='clear', checked_by='A. Author', date='2026-12-01'); L.record_name('Acme Air')
            text = '\n'.join(honesty_section(td, cfg, L, level=3))
            assert text.startswith('### What is real') and 'Recordings on file: recording.mp4' in text, text
            assert ('| third-party footage | assets/stock_city.mp4 (stock; licence: Acme Stock Standard Licence; shows: a harbour control room at night; stands for: '
                    'the operations room of the Acme Freight harbour; people: behind) |') in text, text
            assert '| voices | generated speech: edge en-US-AcmeNeural; may be shown to internal and customer audiences by default; publishing terms not confirmed |' in text, text
            assert '| invented names | Acme Freight (register check: clear, 2026-12-01); Acme Air (no register check on file) |' in text, text
            done.append('with labels, a storyboard, claims and a ledger each row states what is on record')
            # the voices row says "cleared" only once a person has recorded who read the terms and where they are
            assert 'cleared for' not in [ln for ln in text.splitlines() if ln.startswith('| voices |')][0], text
            L.confirm_voice('A. Author', 'https://speech.acme.example/terms')
            text = '\n'.join(honesty_section(td, cfg, L, level=3))
            assert '| voices | generated speech: edge en-US-AcmeNeural; cleared for internal, customer, public |' in text and 'publishing terms not confirmed' not in text, text
            done.append('a voice nobody confirmed "may be shown to" its default audiences; "cleared for" needs the recorded confirmation')
        # the Draft mark on record (tools/takes.py): asked for the film, for a cut-down of it and for any other file of the project
        TK = _tool('takes')
        if TK is not None and hasattr(TK, 'film_mark'):
            mine, own_cfg = 'out/Acme_Film_DRAFT_v1.mp4', {'name': 'film', 'output': 'out/Acme_Film_DRAFT_v1.mp4'}
            assert draft_mark_on_record(td, own_cfg, mine) is False, 'a film with no take says nothing about the mark'
            TK.record(td, 60, 900, 3, film=mine, draft_mark=True, picture='out/seg_film.mp4')
            assert draft_mark_on_record(td, own_cfg, os.path.join(td, 'out', 'Acme_Film_DRAFT_v1.mp4')) is True
            assert draft_mark_on_record(td, own_cfg, 'out/film_ja.mp4', own=False) is False, 'another file of the project is answered by its own takes'
            assert draft_mark_on_record(td, own_cfg, 'out/cuts/exec/Acme_exec.mp4', cut={'cut': 'exec', 'film': mine}, own=False) is True, 'a cut-down has the pictures of its film'
            TK.record(td, 60, 900, 3, film=mine, draft_mark=False, picture='out/seg_film.mp4')         # rendered again once the film was approved
            assert draft_mark_on_record(td, own_cfg, mine) is False and draft_mark_on_record(td, own_cfg, 'out/cuts/exec/Acme_exec.mp4', cut={'cut': 'exec'}, own=False) is False
            put('out/seg_film.mp4', b'the picture of a later render, with the mark'); TK.render_receipt(td, 'out/seg_film.mp4', True)
            assert draft_mark_on_record(td, own_cfg, mine) is True, 'a render that ended after the last take is on record in its receipt'
            done.append('the Draft mark is read from the take record: the film, a cut-down of it, another file, a render newer than the last take')
        else:
            done.append('tools/takes.py keeps no record of the Draft mark here: that reader was not exercised')
    # what a preset does with the answer: the key in its record and one warning line, or neither
    import contextlib, io
    ex, said = Exporter.__new__(Exporter), io.StringIO()
    ex.verbose = True
    with contextlib.redirect_stdout(said):
        ex.draft_mark = True; marked = ex._mark({'preset': 'linkedin'})
        ex.draft_mark = False; plain = ex._mark({'preset': 'linkedin'})
    assert marked == {'preset': 'linkedin', 'draft_mark': True} and plain == {'preset': 'linkedin'} and said.getvalue() == '  ' + DRAFT_WARN + '\n', (marked, plain, said.getvalue())
    assert DRAFT_WARN == 'warn: this export carries the Draft mark; export again after the approved render'
    done.append('a preset of a film with the mark on record warns once and its record says "draft_mark": true; any other film gets neither')
    # the same answer in the notes of a share pack: one sentence, only once the status says approved while the pictures still carry the mark
    asks = {'labels': {'synthetic_data': False, 'draft': True}}
    approved = dict(asks, status=' Approved ')
    assert draft_note(approved, True) == ' ' + DRAFT_NOTE and 'draft tag' not in labels_sentence(approved), 'approved by hand, rendered before: the notes name the mark'
    assert draft_note(approved, False) == '' and draft_note(asks, True) == '' and 'draft tag' in labels_sentence(asks) \
        and draft_note({}, True) == '' and draft_note(None, True) == '' and draft_note({'status': 'approved' + nel}, True) == ''
    assert DRAFT_NOTE == 'The pictures of this export carry the Draft mark: it was rendered before the film was approved.'
    done.append('the notes of a share pack say that the pictures carry the Draft mark once the status says approved and no render followed; no other export gets the sentence')
    # what a share pack never carries: a folder with everything below it, and the events file of the recording with its copy for the scene
    never = ('recording.mp4', 'events.jsonl', 'events_aligned.jsonl', 'takes/take2.events.jsonl', 'scenes/events_data.js', 'broll/answer/0001.jpg', 'vo/film_words.json',
             '.history/takes/001/out/film.mp4', 'out/seg_film.mp4', 'out/seg_film.part0.mp4', 'out/master_film.wav', 'scenes/film.lock')
    goes = ('scenes/film.html', 'scenes/shots.js', 'scenes/claims_data.js', 'scenes/lib/events.js', 'media.jsonl', 'media_index.md', 'qa.json', 'vo_script.py',
            'out/Acme_Film.mp4', 'out/Acme_Film.srt', 'looks/acme_night.json')
    assert all(SHARE_NEVER.match(p) for p in never) and not any(SHARE_NEVER.match(p) for p in goes), \
        ([p for p in never if not SHARE_NEVER.match(p)], [p for p in goes if SHARE_NEVER.match(p)])
    assert [p for p in never + goes if EVENTS_LOG.match(p)] == ['events.jsonl', 'events_aligned.jsonl', 'takes/take2.events.jsonl', 'scenes/events_data.js']
    done.append('a share pack never carries the recording, the events file or its copy for the scene, or anything under broll/, vo/, .history/ and out/seg_')
    # qa.json in a pack: without the hygiene patterns that match their own text; everything else stays, for the scan to read
    names = '(ExampleCustomerA|ExampleCustomerB)'
    qa = {'authored': ['scenes/film.html'], 'hygiene_patterns': {'OCI OCID': 'ocid1[.][a-z]+[.]oc1', 'customer names (add yours)': names}}
    text, left = packed_qa(qa)
    assert left == ['customer names (add yours)'] and json.loads(text) == {'authored': ['scenes/film.html'], 'hygiene_patterns': {'OCI OCID': 'ocid1[.][a-z]+[.]oc1'}} \
        and not re.search(names, text, re.I), text
    assert packed_qa({'hygiene_patterns': {'OCI OCID': 'ocid1[.][a-z]+[.]oc1'}}) == (None, []) and packed_qa({}) == (None, []) and packed_qa({'hygiene_patterns': ['x']}) == (None, []) \
        and packed_qa(None) == (None, []), 'a qa.json with no pattern that matches its own text goes into the pack as it is'
    assert re.search(names, packed_qa(dict(qa, never_on_screen=['ExampleCustomerB']))[0], re.I), 'a listed name under another key stays in the packed copy, where the scan finds it'
    odd = 'Globex Caf' + chr(0xE9)                           # a name with a letter outside ASCII is written as it is, not as an escape the pattern would miss
    assert odd in packed_qa({'never_on_screen': [odd], 'hygiene_patterns': {'names': odd}})[0]
    assert packed_qa({'hygiene_patterns': {'broken': '(', 'names': names}})[1] == ['names'], 'a pattern that does not compile is left for the scan to report'
    done.append('qa.json goes into a pack without the hygiene patterns that match their own text; a listed name under another key stays in it for the scan to find')
    # --project: a path that is not a folder is refused. It is never looked up in the folders above it, in the working folder or beside this tool
    with tempfile.TemporaryDirectory(prefix='fde_export_project_') as td:
        os.makedirs(os.path.join(td, 'film', 'out')); os.makedirs(os.path.join(td, 'elsewhere'))
        json.dump({'name': 'film'}, open(os.path.join(td, 'film', 'film.json'), 'w'))
        said = io.StringIO()
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(io.StringIO()):
            code = main(['--project', os.path.join(td, 'film', 'copies', 'acme-generik'), '--preset', 'share_pack'])
        assert code == 2 and 'is not a folder (--project DIR)' in said.getvalue() and sorted(os.listdir(os.path.join(td, 'film'))) == ['film.json', 'out'], (code, said.getvalue())
        found = find_project(os.path.join(td, 'elsewhere'))     # a folder with no film: itself (or a folder above it), never the working folder or this tool's project
        assert find_project(os.path.join(td, 'film', 'out')) == os.path.abspath(os.path.join(td, 'film')) \
            and os.path.normcase(os.path.abspath(os.path.join(td, 'elsewhere'))).startswith(os.path.normcase(found)), found
    done.append('a --project that is not a folder is refused and nothing is written; a folder that holds no film is not replaced by the working folder or by the project of this tool')
    return done


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
