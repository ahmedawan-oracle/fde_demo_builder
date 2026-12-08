# -*- coding: utf-8 -*-
"""ingest.py - camera footage in, an SDR working copy out (v5.3, b-roll kit).

    python tools/ingest.py probe <clip> [--frames 600] [--json]
    python tools/ingest.py normalise <clip> [--out PATH] [--project DIR] [--size 1920x1080] [--fps 30]
                                     [--fit cover|contain] [--crop x,y,w,h] [--from S] [--to S]
                                     [--cadence nearest|conform|dedupe|blend] [--rolloff soft|firm]
                                     [--product] [--no-ledger] [--force]
    python tools/ingest.py preview <clip> [--t S] [--out PNG]      an HDR frame three ways: as it is, soft, firm
    python tools/ingest.py still <image> [--out PATH]
    python tools/ingest.py check [--project DIR] [--json]
    python tools/ingest.py --selftest
    exit 0 ok, 1 findings (probe: the clip needs a working copy; check: a clip is not ready; normalise: refused, or the
    copy failed its own check), 2 usage (a --project that is not a folder is refused: it is never looked up in the
    folders above it)

WHY. extract_clips.py reads a 1920x1080, constant-rate, upright SDR recording. A phone or camera clip is often none of
these: HLG or PQ, 29.97 or 60 frames a second with a variable rate, stored sideways, 10 bits, sometimes a "60 fps" file
that holds 20 pictures a second. Extraction then garbles the frames or shows a grey, flat picture beside the product
screens. This tool says what a clip is, and makes the one copy the film reads.

PROBE. Read from the container and from the first --frames frames (600; 0 = as many as it reads at most, 3600), each
finding as a sentence with its fix:
  displayed size (rotation and pixel shape applied) - nominal and average frame rate - variable rate, from the
  intervals between timestamps - true cadence (which frames repeat the one before) - field order - bit depth -
  primaries, transfer and matrix from the stream and from the first frames - HDR (PQ or HLG) - a single-layer
  proprietary HDR profile (refused) - probably log-encoded (a warning) - whether the sound decodes - packet duration -
  where the first keyframe is - hard cuts inside the clip.
  A finding is `fix` (make a working copy before extraction), `refuse` (this tool cannot convert it) or `note`.
  A still picture is refused here and by normalise: `still` prepares a photograph.

NORMALISE. One working copy: constant rate, progressive, upright, square pixels, 8-bit 4:2:0, BT.709 matrix, primaries
and transfer, limited range, a keyframe every second, no sound, no metadata. Same input and settings give the same
bytes. Beside it <copy stem>.ingest.json records the source (sha256), what was found, the settings, the filter chain,
the ffmpeg version and the copy's sha256. When the project has a media ledger, the copy is recorded as derived from its
source and takes the source's kind, licence, vetting and conditions (third-party-footage.md); the copy of a plate the
ledger records as made for the film stays the film's own.
  One copy, one source. Without --out the copy is named after the source's file name without its extension
  (footage/work/<stem>.mp4, or <stem>_work.mp4 beside a product take), so two sources of that name (press/room.mp4
  and stock/room.mp4, raw/quay.mov and raw/quay.mp4) share one path. A file at the copy's path is replaced only
  when its record says it was made from this source: the same path, or the same bytes under another path. Refused
  before anything is written, with --out or --force as the way on: a file there that is the working copy of another
  source, and a file there that this tool has no record of making.
  The copy is encoded as <copy stem>.part<ext> beside its place and moved there once it passes its own check, so a
  run that is stopped, or a copy that fails the check, leaves an earlier copy as it was and no file of its own.
  HDR to SDR, by a 65-point table this tool computes (ffmpeg's scale and lut3d only):
      signal -> light       HLG: inverse OETF, then the reference OOTF (1000 cd/m2, gamma 1.2); PQ: the ST 2084 EOTF
      reference white       203 cd/m2 (75 % HLG signal, 58 % PQ signal) is scaled to 1.0, the SDR white
      roll-off              on the largest channel: unchanged to the knee k, then k + (1 - k)(1 - exp(-(x - k)/(1 - k)))
                            --rolloff soft (k 0.6: reference white lands at 94 % signal) or firm (k 0.8: 97 %)
      gamut                 BT.2020 (or P3) to BT.709 in linear light; a colour outside BT.709 is moved toward its own
                            grey just far enough to fit, then clipped
      SDR                   gamma 1/2.4, dithered to 8 bits by the scaler
  Cadence, one explicit policy per clip (--cadence):
      nearest   (default) the frame nearest in time; frames are dropped or repeated
      conform   every source frame once at the film rate; the speed changes by the ratio of the rates and is reported;
                refused above 4 %
      dedupe    the unique frames of a duplicated cadence, once each. The copy runs at the film rate when the unique
                rate is within 4 % of it, else at the nearest whole rate (the clip then needs "fps" in clips.json)
      blend     neighbouring frames mixed to the film rate (after dedupe when the cadence is duplicated); never on a
                product recording
  A product recording (the ledger's own rule, or --product) is never tone-mapped and never blended.
  --from / --to are snapped down to a source frame (frame / rate, six decimals). --fit cover fills the frame and crops
  the rest; contain shows the whole picture with bars. --crop picks the window first, in displayed pixels.

STILL. A photograph for the film: orientation applied, converted from its embedded colour profile to sRGB, saved as an
8-bit PNG with no profile and no metadata. HEIC and HEIF are read with pillow-heif when it is installed, else by ffmpeg.

CHECK. Every clip of clips.json against its source, read from the container and its first three packets: a b-roll
source that is HDR, variable-rate, stored sideways, interlaced or non-square and is not a working copy; a working copy
that changed after it was made; a seq clip whose source is not the film size; a crop that does not fit the picture; a
window past the end of the source; an extracted frame count that differs from the plan. A product recording with a
variable rate is a note (extraction samples it by time), an HDR one a finding.
"""
import argparse, json, math, os, re, shutil, subprocess, sys, tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
if sys.path[:1] != [HERE]:
    sys.path.insert(0, HERE)                                # this folder first: `import colour` below must take tools/colour.py, never an installed package
from grade import ffmpeg_path, file_sha256, _font          # one definition of each, shared with tools/grade.py
try:
    import colour as COL                                    # the delivery colour policy (tools/colour.py)
    if not (hasattr(COL, 'enc') and hasattr(COL, 'finish')):
        COL = None                                          # another module of that name: not the policy helper
except Exception:                                           # a tree without the helper: the same strings are kept below
    COL = None

FILM_SIZE, FILM_FPS = (1920, 1080), 30
LW, LH = 160, 90                                            # the analysis pass: every frame at this size
HDR_TRANSFERS = {'smpte2084': 'PQ', 'arib-std-b67': 'HLG'}
WIDE_PRIMARIES = ('bt2020', 'smpte432', 'smpte431')         # BT.2020, P3-D65, P3-DCI: converted to BT.709 by the table
POLICY = {'color_space': 'bt709', 'color_transfer': 'bt709', 'color_primaries': 'bt709', 'color_range': 'tv'}
REF_WHITE = 203.0                                           # cd/m2: HDR reference white, the SDR white of the copy
ROLLOFF = {'soft': 0.6, 'firm': 0.8}                        # knee of the highlight roll-off, in SDR-white units
CONFORM_MAX = 0.04                                          # the largest speed change conform and dedupe make
TABLE_SIZE = 65
SIDECAR_EXT = '.ingest.json'
CADENCES = ('nearest', 'conform', 'dedupe', 'blend')
COMMON_RATES = (12.0, 15.0, 20.0, 24000 / 1001.0, 24.0, 25.0, 30000 / 1001.0, 30.0, 48.0, 50.0, 60000 / 1001.0, 60.0, 100.0, 120.0)
SCALE_FLAGS = 'flags=lanczos+accurate_rnd+full_chroma_int'
STILL_CODECS = ('mjpeg', 'png', 'bmp', 'webp', 'tiff', 'gif', 'jpeg2000', 'jpegls')     # one packet of these is a photograph, not a clip
PROBE_MAX = 3600                                            # frames the analysis pass reads at most (--frames 0): 155 MB at 160x90

HLG_A, HLG_B, HLG_C = 0.17883277, 0.28466892, 0.55991073
PQ_M1, PQ_M2, PQ_C1, PQ_C2, PQ_C3 = 2610.0 / 16384.0, 2523.0 / 4096.0 * 128.0, 3424.0 / 4096.0, 2413.0 / 4096.0 * 32.0, 2392.0 / 4096.0 * 32.0
LUMA_2020 = np.array([0.2627, 0.6780, 0.0593])
LUMA_709 = np.array([0.2126, 0.7152, 0.0722])
TO_709 = {'bt2020': np.array([[1.660491, -0.587641, -0.072850], [-0.124550, 1.132900, -0.008349], [-0.018151, -0.100579, 1.118730]]),
          'smpte432': np.array([[1.224940, -0.224940, 0.0], [-0.042057, 1.042057, 0.0], [-0.019638, -0.078636, 1.098274]])}
TO_709['smpte431'] = TO_709['smpte432']


class Refused(Exception):
    """The clip or the request cannot be honoured; the message is a sentence for the person."""


def encode_tail(fps, lossless=False):
    """(the end of the filter chain, the encoder arguments) of every file this kit writes: a working copy (CRF 12) or a
    loop (lossless). Square pixels, progressive, then the delivery colour policy of tools/colour.py: 8-bit 4:2:0, the
    BT.709 matrix, primaries and transfer and the limited range tagged on the frames and named to the encoder, a pinned
    thread count. A keyframe every second, no metadata, bit-exact container flags: the same input gives the same bytes.
    A tree without tools/colour.py gets the same strings from here."""
    tail = 'setsar=1,setparams=field_mode=prog,' + (COL.finish() if COL is not None else 'format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv')
    args = ['-c:v', 'libx264', '-preset', 'medium'] + (['-qp', '0'] if lossless else ['-crf', '12']) + ['-sc_threshold', '0', '-g', str(fps), '-keyint_min', str(fps)] + \
        (COL.enc() if COL is not None else ['-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-color_range', 'tv', '-threads', '4']) + \
        ['-map_metadata', '-1', '-map_chapters', '-1', '-fflags', '+bitexact', '-flags:v', '+bitexact']
    return tail, args


# ----------------------------------------------------------------------------------------------- small helpers
def _ffmpeg(cmd, **kw):
    """Run ffmpeg; an older build that does not know -fps_mode is given -vsync instead."""
    r = subprocess.run(cmd, capture_output=True, **kw)
    if r.returncode != 0 and b'fps_mode' in (r.stderr if isinstance(r.stderr, bytes) else r.stderr.encode()) and '-fps_mode' in cmd:
        old = list(cmd); old[old.index('-fps_mode')] = '-vsync'
        old[old.index('-vsync') + 1] = {'passthrough': '0', 'cfr': '1', 'vfr': '2'}.get(old[old.index('-vsync') + 1], '0')
        r = subprocess.run(old, capture_output=True, **kw)
    return r


def _probe_json(args):
    r = subprocess.run(['ffprobe', '-v', 'error'] + args, capture_output=True, text=True, encoding='utf-8', errors='replace')
    try:
        return json.loads(r.stdout or '{}')
    except ValueError:
        return {}


def _rate(s):
    try:
        a, _, b = str(s).partition('/')
        return float(a) / float(b or 1) if float(b or 1) else 0.0
    except ValueError:
        return 0.0


def _ratio(s):
    try:
        a, _, b = str(s).partition(':')
        return float(a) / float(b) if float(a) > 0 and float(b) > 0 else 1.0
    except ValueError:
        return 1.0


def _bits(pix):
    m = re.search(r'p(\d\d)(?:le|be)?$', str(pix or ''))
    return int(m.group(1)) if m else 8


def best_rate(measured, average, nominal):
    """The clip's frame rate. The container's own figure (an exact fraction) when the timestamps agree with it within
    0.2 %; else the measured rate, as the common rate it is within 0.05 % of (29.97 and 30 are 0.1 % apart), else as it is."""
    if measured:
        for c in (average, nominal):
            if c and abs(c / measured - 1.0) <= 0.002:
                return c
        for c in COMMON_RATES:
            if abs(measured / c - 1.0) <= 0.0005:
                return c
        return measured
    return average or nominal or 0.0


def _floor6(x):
    """A time floored to six decimals, as text: a seek never lands after the frame it names."""
    return '%.6f' % (math.floor(float(x) * 1e6 + 1e-6) / 1e6)


def _fps_text(r):
    return ('%.3f' % r).rstrip('0').rstrip('.')


_VERSION = []


def ffmpeg_version():
    """The ffmpeg build on PATH (asked once a run)."""
    if not _VERSION:
        r = subprocess.run(['ffmpeg', '-hide_banner', '-version'], capture_output=True, text=True, errors='replace')
        m = re.match(r'ffmpeg version (\S+)', r.stdout or '')
        _VERSION.append(m.group(1) if m else 'unknown')
    return _VERSION[0]


def sidecar_path(copy):
    return os.path.splitext(copy)[0] + SIDECAR_EXT


def read_sidecar(copy):
    """The record this tool wrote beside a working copy, or None when the file is not one (no record, or not ours)."""
    p = sidecar_path(copy)
    if not os.path.exists(p):
        return None
    try:
        with open(p, encoding='utf-8') as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return None
    return doc if isinstance(doc, dict) and doc.get('tool') == 'ingest.py' and isinstance(doc.get('copy'), dict) else None


def find_project(start=None):
    """The nearest folder with film.json: upwards from --project when it is given (the command line refuses a --project
    that is not a folder, so a mistyped path never resolves to the film around it), else from the working directory
    and from this file. None when there is none (a clip can be probed and normalised outside a project)."""
    for base in ((start,) if start else (os.getcwd(), HERE)):
        d = os.path.abspath(base)
        for _ in range(6):
            if os.path.exists(os.path.join(d, 'film.json')):
                return d
            nd = os.path.dirname(d)
            if nd == d:
                break
            d = nd
    return os.path.abspath(start) if start else None


def _rel(project, path):
    """Project-relative POSIX path, or None when the file is outside the project (or there is no project)."""
    if not project:
        return None
    try:
        rel = os.path.relpath(os.path.abspath(path), os.path.abspath(project)).replace('\\', '/')
    except ValueError:
        return None
    return None if rel.startswith('../') or os.path.isabs(rel) else rel


# ----------------------------------------------------------------------------------------------- the media ledger
def _ledger():
    """tools/ledger.py when it is the v5.3 one (it knows third-party footage), else None."""
    try:
        import ledger as LG
    except ImportError:
        return None
    return LG if hasattr(LG, 'people_state') and hasattr(LG, 'media_folder') else None


def source_class(project, path):
    """'product' | 'third-party' | 'generated' | None: what the media ledger records for a file, or what its own rule
    says when the file has no record yet (a file with no media folder on its path is a product recording; one under
    footage/, assets/ and the like is other people's material). None: no ledger tool, or the file is outside the project."""
    LG, rel = _ledger(), _rel(project, path)
    if LG is None or rel is None:
        return None
    L = LG.ledger_for(project)
    rec = L.current().get(rel) if L.exists() else None
    if rec and rec.get('kind') == 'footage' and rec.get('format') == LG.FORMAT:
        kind = (rec.get('source') or {}).get('kind')
    else:
        kind = 'recording' if LG.media_folder(rel) is None else LG.THIRD_PARTY
    return {'recording': 'product', 'extracted': 'product', LG.THIRD_PARTY: 'third-party', 'generated': 'generated'}.get(kind)


def ledger_derived(project, copy, source, provider, derived, product=False, description=None):
    """Record `copy` in the project's media ledger as derived from `source`: a product recording stays a product
    recording; a plate the ledger records as made for the film (`--source generated`) stays one and keeps its licence
    statement; anything else is third-party and takes the kind, licence, vetting and conditions its source has on record.
    The people review is not copied: the frames the film shows carry it. -> (state, sentence); state is 'recorded',
    'no ledger' (the project has none: nothing is written), 'outside' or 'no tool'."""
    LG, rel = _ledger(), _rel(project, copy)
    if LG is None:
        return 'no tool', 'not recorded: tools/ledger.py of v5.3 is not beside this tool'
    if rel is None:
        return 'outside', 'not recorded: the copy is outside the project, so the ledger cannot name it'
    L = LG.ledger_for(project)
    if not L.exists():
        return 'no ledger', 'not recorded: the project has no media ledger yet (python tools/ledger.py adopt records the copy as third-party footage)'
    src_rel = _rel(project, source)
    src = {'recording': src_rel, 'provider': provider, 'derived': derived}
    lic = blocks = None
    parent = L.current().get(src_rel) if src_rel else None
    made = bool(parent is not None and parent.get('kind') == 'footage' and parent.get('format') == LG.FORMAT
                and (parent.get('source') or {}).get('kind') == 'generated')
    if product:
        src['kind'] = 'recording'
    elif made:                                              # a plate the film rendered itself: its copy is the film's own as well
        src['kind'] = 'generated'
        lic = dict(parent.get('licence') or {})
    else:
        src['kind'] = LG.THIRD_PARTY
        if parent is not None and LG.is_third_party(parent):
            src.update(third_party=(parent.get('source') or {}).get('third_party'), url=(parent.get('source') or {}).get('url'))
            lic = dict(parent.get('licence') or {})
            blocks = {'vetting': dict(parent.get('vetting') or {}), 'conditions': dict(parent.get('conditions') or {})}
    rec = L.add(rel, kind='footage', source=src, licence=lic, description=description or ('working copy of ' + os.path.basename(source)),
                added_by=provider, force=True, blocks=blocks)
    if product:
        return 'recorded', '%s recorded as a product recording, derived from %s' % (rel, src_rel or os.path.basename(source))
    if made:
        return 'recorded', '%s recorded as footage made for this film, derived from %s (its licence statement is the source\'s)' % (rel, src_rel)
    miss = LG.vetting_missing(rec)
    return 'recorded', '%s recorded as third-party footage derived from %s%s' % (
        rel, src_rel or os.path.basename(source),
        ('; still to record: %s (python tools/ledger.py footage %s ...)' % (', '.join(miss), src_rel or rel)) if miss else ': kind, licence and vetting taken from the source')


# ----------------------------------------------------------------------------------------------- probe
def stream_facts(path):
    """What the container and its first frames say about the first video stream, in one ffprobe call. The frames add
    what a stream header can lack: a transfer signalled per frame, the interlace flag, side data. No picture is decoded
    beyond those three packets."""
    if not os.path.isfile(path):
        raise RuntimeError('no such file: %s' % path)
    d = _probe_json(['-select_streams', 'v:0', '-show_streams', '-show_format', '-show_frames', '-read_intervals', '%+#3', '-of', 'json', path])
    st = (d.get('streams') or [None])[0]
    if not st or not st.get('width'):
        raise RuntimeError('%s has no video stream that ffprobe can read' % path)
    fm = d.get('format') or {}
    known = lambda v: v if v not in (None, '', 'unknown', 'unspecified', 'reserved') else None
    rot, dovi, side = 0, None, []
    for sd in st.get('side_data_list') or []:
        side.append(sd.get('side_data_type'))
        if 'rotation' in sd:
            rot = int(round(float(sd['rotation'])))
        if sd.get('side_data_type') == 'DOVI configuration record':
            dovi = {'profile': sd.get('dv_profile'), 'compatibility': sd.get('dv_bl_signal_compatibility_id')}
    if not rot and str((st.get('tags') or {}).get('rotate', '')).lstrip('-').isdigit():
        rot = int(st['tags']['rotate'])
    rot %= 360
    sar = _ratio(st.get('sample_aspect_ratio'))
    w, h = int(st['width']), int(st['height'])
    shown = [int(round(w * sar)), h]
    if rot in (90, 270):
        shown.reverse()
    pix = st.get('pix_fmt') or ''
    dur = st.get('duration') if st.get('duration') not in (None, 'N/A') else fm.get('duration')
    F = {'codec': st.get('codec_name'), 'profile': st.get('profile'), 'width': w, 'height': h, 'sar': round(sar, 4), 'rotation': rot, 'shown': shown,
         'pix_fmt': pix, 'bits': int(st.get('bits_per_raw_sample') or 0) or _bits(pix), 'field_order': known(st.get('field_order')),
         'nominal_fps': round(_rate(st.get('r_frame_rate')), 4), 'average_fps': round(_rate(st.get('avg_frame_rate')), 4),
         'start': round(float(st.get('start_time') or 0.0), 6), 'duration': round(float(dur), 6) if dur not in (None, 'N/A') else None,
         'frames': int(st['nb_frames']) if str(st.get('nb_frames') or '').isdigit() else None,
         'range': known(st.get('color_range')), 'matrix': known(st.get('color_space')), 'transfer': known(st.get('color_transfer')),
         'primaries': known(st.get('color_primaries')), 'dovi': dovi, 'audio': None}
    flagged = False
    for fr in d.get('frames') or []:
        if fr.get('media_type', 'video') != 'video':
            continue
        flagged = flagged or bool(int(fr.get('interlaced_frame') or 0))
        for k, src in (('transfer', 'color_transfer'), ('primaries', 'color_primaries'), ('matrix', 'color_space'), ('range', 'color_range')):
            F[k] = F[k] or known(fr.get(src))
        side += [sd.get('side_data_type') for sd in fr.get('side_data_list') or []]
    F['side_data'] = sorted(set(s for s in side if s))
    F['interlaced'] = flagged or F['field_order'] not in (None, 'progressive')
    F['hdr'] = HDR_TRANSFERS.get(F['transfer'])
    F['needs_table'] = bool(F['hdr']) or F['primaries'] in WIDE_PRIMARIES
    return F


def audio_codec(path):
    """The codec of the first audio stream, or None."""
    d = _probe_json(['-select_streams', 'a:0', '-show_entries', 'stream=codec_name', '-of', 'json', path])
    return ((d.get('streams') or [{}])[0] or {}).get('codec_name')


def packet_times(path, n=600):
    """[(pts seconds, duration seconds | None, is keyframe)] of the first n packets, in the order they are stored."""
    args = ['-select_streams', 'v:0'] + (['-read_intervals', '%%+#%d' % n] if n else []) + ['-show_entries', 'packet=pts_time,duration_time,flags', '-of', 'csv=p=0', path]
    r = subprocess.run(['ffprobe', '-v', 'error'] + args, capture_output=True, text=True, errors='replace')
    rows = []
    for line in (r.stdout or '').splitlines():
        p = line.strip().split(',')
        try:
            rows.append((float(p[0]), float(p[1]) if len(p) > 1 and p[1] not in ('', 'N/A') else None, len(p) > 2 and 'K' in p[2]))
        except (ValueError, IndexError):
            continue
    return rows


def timing(rows):
    """Variable rate, gaps, measured rate, packet duration and the first keyframe, from packet timestamps."""
    out = {'vfr_share': 0.0, 'gaps': 0, 'measured_fps': None, 'packet_ms': None, 'interval_ms': None, 'keyframe_offset': None, 'packets': len(rows)}
    first_keys = [r[0] for r in rows if r[2]]
    if rows and first_keys:                                 # also for a clip of one or two frames, which has no rate to measure
        out['keyframe_offset'] = round(min(first_keys) - min(r[0] for r in rows), 6)
    if len(rows) < 3:
        return out
    pts = np.array(sorted(r[0] for r in rows))
    d = np.diff(pts)
    med = float(np.median(d))
    if med <= 0:
        return out
    tol = max(0.0015, 0.1 * med)                            # a 1 ms container clock makes 33 / 34 ms intervals: that is not a variable rate
    out['vfr_share'] = round(float((np.abs(d - med) > tol).mean()), 4)
    out['gaps'] = int((d > 1.8 * med).sum())
    out['measured_fps'] = round((len(pts) - 1) / float(pts[-1] - pts[0]), 4)
    out['interval_ms'] = round(med * 1000.0, 3)
    durs = [r[1] for r in rows if r[1]]
    out['packet_ms'] = round(float(np.median(durs)) * 1000.0, 3) if durs else None
    keys = [r[0] for r in rows if r[2]]
    out['keyframe_offset'] = round(min(keys) - float(pts[0]), 6) if keys else None
    return out


def lowres(path, n=600, ss=None, dur=None):
    """Up to n consecutive frames (0 = all) at 160x90 RGB, in presentation order with no rate change: uint8 (k, 90, 160, 3)."""
    cmd = ['ffmpeg', '-nostdin', '-v', 'error'] + (['-ss', _floor6(ss)] if ss else []) + (['-t', _floor6(dur)] if dur else []) + ['-i', path, '-map', '0:v:0',
           '-fps_mode', 'passthrough'] + (['-frames:v', str(n)] if n else []) + ['-vf', 'scale=%d:%d:flags=area' % (LW, LH), '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    r = _ffmpeg(cmd)
    k = len(r.stdout) // (LW * LH * 3)
    if not k:
        raise RuntimeError('no frame of %s could be decoded (%s)' % (os.path.basename(path), (r.stderr or b'').decode('utf-8', 'replace').strip()[-120:]))
    return np.frombuffer(r.stdout[:k * LW * LH * 3], np.uint8).reshape(k, LH, LW, 3)


def frame_diffs(frames):
    """Mean absolute luma difference of each frame from the one before (levels); d[0] is 0. Worked through in blocks of
    256 frames, so that a long read does not hold every frame a second time as floats."""
    w = np.array([0.299, 0.587, 0.114], np.float32)
    d = np.zeros(len(frames), np.float32)
    last = None
    for i in range(0, len(frames), 256):
        g = frames[i:i + 256].astype(np.float32) @ w
        if last is not None:
            d[i] = np.abs(g[0] - last).mean()
        if len(g) > 1:
            d[i + 1:i + len(g)] = np.abs(g[1:] - g[:-1]).reshape(len(g) - 1, -1).mean(axis=1)
        last = g[-1]
    return d


def cadence(d):
    """Which frames repeat the one before. -> {'dup_share', 'period', 'unique' (offsets of the new frames in a period), 'threshold'}.
    period is None when the repeats follow no regular pattern (a picture that simply stands still, or none at all). A
    period counts only when the frames read hold it three times over: one or two rounds are not a pattern."""
    out = {'dup_share': 0.0, 'period': None, 'unique': [], 'threshold': 0.0}
    n = len(d)
    if n < 12:
        return out
    top = np.sort(d[1:])[(n - 1) // 2:]
    thr = float(min(0.5, max(0.03, 0.25 * float(np.median(top)))))
    dup = d < thr
    dup[0] = False
    out['threshold'] = round(thr, 3)
    out['dup_share'] = round(float(dup[1:].mean()), 4)
    if out['dup_share'] < 0.15:
        return out
    idx = np.arange(n)
    for p in range(2, 13):
        if n < 3 * p:
            break
        share = [float(dup[idx % p == o].mean()) for o in range(p)]
        if all(s <= 0.1 or s >= 0.9 for s in share) and any(s <= 0.1 for s in share) and any(s >= 0.9 for s in share):
            out['period'], out['unique'] = p, [o for o, s in enumerate(share) if s <= 0.1]
            break
    return out


def hard_cuts(d, thr_dup=0.03):
    """Indices of frames that open a new picture: a difference of 18 levels or more that is at least five times its neighbourhood."""
    cuts = []
    for i in range(1, len(d)):
        if d[i] < 18.0:
            continue
        near = [v for v in list(d[max(1, i - 8):i]) + list(d[i + 1:i + 9]) if v > thr_dup]
        if d[i] >= 5.0 * max(float(np.median(near)) if near else 0.0, 0.5):
            cuts.append(i)
    return cuts


def log_suspect(frames):
    """True when most frames have lifted blacks, held-back highlights, little contrast and little colour: probably log-encoded."""
    step = max(1, len(frames) // 24)
    hits = total = 0
    for f in frames[::step]:
        a = f.astype(np.float32)
        y = a @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        total += 1
        hits += int(np.percentile(y, 1) >= 8 and np.percentile(y, 99) <= 200 and float(y.std()) <= 42 and float((a.max(axis=-1) - a.min(axis=-1)).mean()) <= 20)
    return total > 0 and hits / float(total) >= 0.8


def probe(path, frames=600, size=FILM_SIZE, fps=FILM_FPS, deep=True, ss=None, dur=None, facts=None):
    """Everything extraction needs to know about a clip -> {'file', 'facts': {...}, 'findings': [{id, level, text, fix}]}.
    level: 'fix' (make a working copy before extraction), 'refuse' (this tool cannot convert the clip), 'note'.
    deep=False reads the container only: the cadence, hidden cuts, the log check and the sound are left out.
    `facts` = stream_facts(path) when the caller already has them."""
    F = dict(facts) if facts else stream_facts(path)
    asked = frames
    frames = PROBE_MAX if not frames or frames > PROBE_MAX else frames      # every frame read is kept in memory at 160x90
    T = timing(packet_times(path, frames))
    F.update(vfr_share=T['vfr_share'], gaps=T['gaps'], packet_ms=T['packet_ms'], interval_ms=T['interval_ms'], keyframe_offset=T['keyframe_offset'])
    F['fps'] = round(best_rate(T['measured_fps'], F['average_fps'], F['nominal_fps']), 4) or None
    F['vfr'] = T['vfr_share'] > 0.01 or bool(F['nominal_fps'] and F['average_fps'] and abs(F['nominal_fps'] / F['average_fps'] - 1.0) > 0.005 and T['vfr_share'] > 0)
    F.update(cadence=None, cuts=[], log_suspect=False, frames_read=0, audio_decodes=None)
    out = []
    add = lambda i, level, text, fix='': out.append({'id': i, 'level': level, 'text': text, 'fix': fix})
    name = os.path.basename(path)
    copy = 'python tools/ingest.py normalise "%s"' % path.replace('\\', '/')
    if F['codec'] in STILL_CODECS and T['packets'] <= 1 and (F['frames'] or 1) <= 1:
        add('still-image', 'refuse', 'A still picture (%s, %dx%d), not a clip: there is no rate, cadence or sound to read.' % (F['codec'], F['shown'][0], F['shown'][1]),
            'Prepare a photograph with: python tools/ingest.py still "%s"' % path.replace('\\', '/'))
        return {'file': path.replace('\\', '/'), 'name': name, 'facts': F, 'findings': out}
    if F['dovi'] and str(F['dovi'].get('profile')) == '5':
        add('single-layer-hdr', 'refuse', 'Dolby Vision profile 5: one proprietary layer with no standard picture under it. This tool cannot convert it.',
            'Export the clip from the camera or the editor as HLG, HDR10 or SDR.')
    if F['hdr']:
        add('hdr', 'fix', 'HDR picture (%s, %s primaries, %d bits). Shown as it is, it looks grey and flat beside SDR product screens.' % (F['hdr'], F['primaries'] or 'unstated', F['bits']),
            'Make an SDR working copy: ' + copy)
    elif F['primaries'] in WIDE_PRIMARIES:
        add('wide-gamut', 'fix', 'Wide-gamut SDR (%s primaries): its colours are more saturated than BT.709 shows.' % F['primaries'], 'The working copy converts them: ' + copy)
    if F['vfr']:
        add('variable-rate', 'fix', 'Variable frame rate: %.0f %% of the frame intervals differ from the usual %.1f ms (nominal %s, average %s frames a second).'
            % (100 * F['vfr_share'], F['interval_ms'] or 0, _fps_text(F['nominal_fps']), _fps_text(F['average_fps'])), 'The working copy has a constant rate: ' + copy)
    elif F['gaps']:
        add('gaps', 'note', '%d gap%s in the timestamps (a dropped frame each): the frame before is held there.' % (F['gaps'], '' if F['gaps'] == 1 else 's'))
    if F['rotation']:
        add('rotated', 'fix', 'Stored sideways: a rotation of %d degrees is applied on display (%dx%d shown, %dx%d stored).' % (F['rotation'], F['shown'][0], F['shown'][1], F['width'], F['height']),
            'The working copy is upright: ' + copy)
    if abs(F['sar'] - 1.0) > 0.001:
        add('pixel-shape', 'fix', 'The pixels are not square (%.3f wide): the picture is %d px wide when shown, %d stored.' % (F['sar'], F['shown'][0], F['width']),
            'The working copy has square pixels: ' + copy)
    if F['interlaced']:
        add('interlaced', 'fix', 'Interlaced picture (%s).' % (F['field_order'] or 'flagged on its frames'), 'The working copy is deinterlaced: ' + copy)
    if tuple(F['shown']) != tuple(size):
        add('size', 'fix', 'The picture is %dx%d; extraction reads %dx%d.' % (F['shown'][0], F['shown'][1], size[0], size[1]),
            'The working copy is %dx%d (--fit cover fills the frame, contain shows the whole picture): %s' % (size[0], size[1], copy))
    if F['bits'] > 8 and not F['hdr']:
        add('bit-depth', 'note', '%d bits a channel: the working copy is dithered to 8.' % F['bits'])
    if not F['matrix'] and not F['hdr']:
        add('untagged', 'note', 'No colour tags: taken as %s.' % ('BT.709' if F['shown'][1] >= 720 else 'BT.601 (a standard-definition picture)'))
    if F['start'] and abs(F['start']) > 0.0005:
        add('start-offset', 'note', 'The first frame is stamped %.3f s, not 0: times given to --from and --to count from the first frame.' % F['start'])
    if F['keyframe_offset'] is None and T['packets']:
        add('keyframe', 'note', 'No keyframe among the first %d packets: the opening frames may not decode. Re-export the clip, or start later with --from.' % T['packets'])
    elif F['keyframe_offset'] and F['keyframe_offset'] > 0.001:
        add('keyframe', 'note', 'The first keyframe is %.2f s in (a segment cut without re-encoding): frames before it may not decode.' % F['keyframe_offset'],
            'Start the copy there: --from %.6f' % F['keyframe_offset'])
    if F['packet_ms'] and F['interval_ms'] and abs(F['packet_ms'] / F['interval_ms'] - 1.0) > 0.1:
        add('packet-duration', 'note', 'Packets say %.1f ms a frame, timestamps say %.1f ms: the timestamps are used.' % (F['packet_ms'], F['interval_ms']))
    if deep:
        fr = lowres(path, frames, ss, dur)
        d = frame_diffs(fr)
        C = cadence(d)
        F['cadence'], F['frames_read'] = C, len(fr)
        if (not asked or asked > PROBE_MAX) and len(fr) >= PROBE_MAX:
            add('probe-limit', 'note', 'The first %d frames were read (the most this tool reads): the cadence, the cuts and the log test are from that stretch.' % PROBE_MAX)
        F['cuts'] = [round(i / float(F['fps'] or fps) + (ss or 0.0), 3) for i in hard_cuts(d, C['threshold'] or 0.03)]
        F['log_suspect'] = (not F['hdr']) and log_suspect(fr)
        if C['period']:
            uniq = F['fps'] * len(C['unique']) / C['period'] if F['fps'] else 0.0
            F['unique_fps'] = round(uniq, 4)
            add('cadence', 'fix', 'Duplicated cadence: %d of every %d frames repeat the one before, so the %s fps file holds %s pictures a second.'
                % (C['period'] - len(C['unique']), C['period'], _fps_text(F['fps']), _fps_text(uniq)), 'Keep the unique frames (--cadence dedupe) or mix them to the film rate (--cadence blend): ' + copy)
        elif C['dup_share'] >= 0.3:
            add('stillness', 'note', 'The picture does not change in %.0f %% of the frames, in no regular pattern: a still shot, not a duplicated cadence.' % (100 * C['dup_share']))
        if F['cuts']:
            add('hard-cut', 'note', 'A hard cut at %s s%s: a b-roll clip with a cut in it is two clips.' % (', '.join('%.2f' % t for t in F['cuts'][:4]), ' (and more)' if len(F['cuts']) > 4 else ''),
                'Give each side its own copy with --from and --to.')
        if F['log_suspect']:
            add('log', 'note', 'Lifted blacks, held-back highlights and little colour: the clip is probably log-encoded (a warning; a hazy scene looks the same to this test).',
                'Convert it with the camera maker\'s own table first. A look made for standard footage gives wrong colour on log footage.')
        F['audio'] = audio_codec(path)
        if F['audio']:
            a = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-t', '3', '-i', path, '-vn', '-map', '0:a:0', '-f', 'null', '-'], capture_output=True, text=True, errors='replace')
            F['audio_decodes'] = a.returncode == 0 and not (a.stderr or '').strip()
            add('audio', 'note', 'Sound: %s, %s. The working copy carries no sound: the film\'s sound is its narration, effects and bed.'
                % (F['audio'], 'decodes' if F['audio_decodes'] else 'does not decode cleanly'))
    if F['fps'] and not F['vfr'] and abs(F['fps'] - fps) > 0.001 and not (F['cadence'] or {}).get('period'):
        ratio = fps / F['fps']
        if abs(ratio - 1.0) <= CONFORM_MAX:
            how = '--cadence conform plays every frame once, %.2f %% %s' % (100 * abs(ratio - 1.0), 'faster' if ratio > 1 else 'slower')
        elif abs(F['fps'] / fps - round(F['fps'] / fps)) < 0.01:
            how = 'the default (nearest) keeps one frame in %d, evenly' % int(round(F['fps'] / fps))
        else:
            how = 'the default (nearest) repeats or drops frames unevenly; --cadence blend mixes neighbours instead (b-roll only)'
        add('rate', 'fix', 'The clip runs at %s frames a second, the film at %d.' % (_fps_text(F['fps']), fps), 'Choose the cadence for the copy: %s. %s' % (how, copy))
    return {'file': path.replace('\\', '/'), 'name': name, 'facts': F, 'findings': out}


def needs_copy(P):
    return [f['id'] for f in P['findings'] if f['level'] in ('fix', 'refuse')]


# ----------------------------------------------------------------------------------------------- HDR to SDR table
def hlg_inverse_oetf(e):
    e = np.asarray(e, np.float64)
    return np.where(e <= 0.5, e * e / 3.0, (np.exp((np.maximum(e, 0.5) - HLG_C) / HLG_A) + HLG_B) / 12.0)


def hlg_nits(rgb, peak=1000.0, gamma=1.2):
    """HLG signal (BT.2020 R'G'B', 0..1) -> display light in cd/m2 on the reference display (peak 1000, system gamma 1.2)."""
    s = hlg_inverse_oetf(rgb)
    ys = np.maximum(s @ LUMA_2020, 1e-12)
    return peak * (ys ** (gamma - 1.0))[..., None] * s


def pq_nits(rgb):
    """PQ signal (ST 2084, 0..1) -> display light in cd/m2."""
    p = np.power(np.clip(np.asarray(rgb, np.float64), 0.0, 1.0), 1.0 / PQ_M2)
    return 10000.0 * np.power(np.maximum(p - PQ_C1, 0.0) / (PQ_C2 - PQ_C3 * p), 1.0 / PQ_M1)


def rolloff(x, knee):
    """Unchanged to the knee, then an exponential shoulder that approaches 1 (slope 1 at the knee)."""
    x = np.asarray(x, np.float64)
    return np.where(x <= knee, x, knee + (1.0 - knee) * (1.0 - np.exp(-(np.maximum(x, knee) - knee) / (1.0 - knee))))


def to_sdr(rgb, transfer, primaries, knee=ROLLOFF['soft']):
    """Signal R'G'B' of an HDR or wide-gamut picture -> BT.709 SDR R'G'B' (0..1, gamma 1/2.4). The whole conversion of
    the module docstring, for any array of colours; the table is this function at its lattice points."""
    rgb = np.asarray(rgb, np.float64)
    if transfer == 'arib-std-b67':
        x = hlg_nits(rgb) / REF_WHITE
    elif transfer == 'smpte2084':
        x = pq_nits(rgb) / REF_WHITE
    else:                                                   # SDR with wide primaries: display light of a gamma 2.4 screen
        x = np.power(np.clip(rgb, 0.0, 1.0), 2.4)
    if transfer in HDR_TRANSFERS:
        m = x.max(axis=-1)
        x = x * np.where(m > 1e-9, rolloff(m, knee) / np.maximum(m, 1e-9), 1.0)[..., None]
    M = TO_709.get(primaries)
    if M is not None:
        x = x @ (M / M.sum(axis=1, keepdims=True)).T        # rows sum to 1: grey stays grey
    y = np.clip(x @ LUMA_709, 0.0, 1.0)[..., None]
    lo, hi = x.min(axis=-1, keepdims=True), x.max(axis=-1, keepdims=True)
    with np.errstate(divide='ignore', invalid='ignore'):
        a = np.maximum(np.where(lo < 0.0, lo / (lo - y), 0.0), np.where(hi > 1.0, (hi - 1.0) / (hi - y), 0.0))
    x = y + (x - y) * (1.0 - np.clip(np.nan_to_num(a), 0.0, 1.0))       # toward its own grey, just far enough to fit
    return np.power(np.clip(x, 0.0, 1.0), 1.0 / 2.4)


_TABLES = {}


def write_table(path, transfer, primaries, knee, size=TABLE_SIZE):
    """The conversion as a .cube (red fastest, six decimals, LF line ends). The text of a table is computed once a run."""
    key = (transfer, primaries, round(float(knee), 6), size)
    if key not in _TABLES:
        g = np.linspace(0.0, 1.0, size)
        b, gg, r = np.meshgrid(g, g, g, indexing='ij')
        out = to_sdr(np.stack([r, gg, b], axis=-1).reshape(-1, 3), transfer, primaries, knee)
        _TABLES[key] = ('TITLE "FDE Demo Builder ingest %s %s"\nLUT_3D_SIZE %d\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n' % (transfer or 'sdr', primaries or 'bt709', size)
                        + '\n'.join(map('%.6f %.6f %.6f'.__mod__, map(tuple, out.tolist()))) + '\n')
    with open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(_TABLES[key])
    return path


# ----------------------------------------------------------------------------------------------- normalise
def _matrix_in(F):
    m = F.get('matrix')
    if m in ('bt2020nc', 'bt2020c'):
        return 'bt2020'
    if m in ('smpte170m', 'bt470bg', 'bt601'):
        return 'bt601'
    if m == 'bt709':
        return 'bt709'
    if m in ('gbr', 'rgb') or str(F.get('pix_fmt', '')).startswith(('gbr', 'rgb', 'bgr')):
        return None
    if F.get('hdr') or F.get('primaries') == 'bt2020':
        return 'bt2020'
    return 'bt709' if F['shown'][1] >= 720 else 'bt601'


def _range_in(F):
    if str(F.get('pix_fmt', '')).startswith(('gbr', 'rgb', 'bgr')):
        return None                                         # RGB has no limited range to declare
    return 'pc' if F.get('range') == 'pc' or str(F.get('pix_fmt', '')).startswith('yuvj') else 'tv'


def plan(F, size=FILM_SIZE, fps=FILM_FPS, fit='cover', crop=None, cadence_mode='nearest', product=False):
    """The filter chain for one working copy, from the probed facts and the request ->
    {'vf' (with <table> where the table file goes), 'copy_fps', 'speed' (ratio; 1.0 = real time), 'table', 'notes'}.
    Raises Refused with a sentence when the request cannot be honoured."""
    if cadence_mode not in CADENCES:
        raise Refused('--cadence is one of %s' % ', '.join(CADENCES))
    if F.get('dovi') and str(F['dovi'].get('profile')) == '5':
        raise Refused('Dolby Vision profile 5 has no standard picture under its proprietary layer: export the clip as HLG, HDR10 or SDR')
    if product and F.get('needs_table'):
        raise Refused('a product recording is never tone-mapped or gamut-converted: record the product in SDR (%s found)' % (F.get('hdr') or F.get('primaries')))
    if product and cadence_mode == 'blend':
        raise Refused('a product recording is never blended: a mixed frame shows a screen that never existed (use nearest, conform or dedupe)')
    W, H = size
    R, C = F.get('fps') or float(fps), F.get('cadence') or {}
    parts, notes, copy_fps, speed = [], [], fps, 1.0
    if F.get('interlaced'):
        parts.append('bwdif=mode=send_frame:parity=auto:deint=all')
    select = ''
    if C.get('period'):
        select = "select='%s'" % '+'.join('eq(mod(n\\,%d)\\,%d)' % (C['period'], o) for o in C['unique'])
    U = R * len(C['unique']) / C['period'] if C.get('period') else R
    if cadence_mode != 'nearest' and F.get('vfr'):
        raise Refused('--cadence %s needs a constant source rate; this clip has a variable one, so its frames are taken by time (nearest)' % cadence_mode)
    if cadence_mode == 'nearest':
        parts.append('fps=%d:round=near' % fps)
        if abs(R - fps) > 0.001:
            notes.append('nearest: %s -> %d frames a second by the frame nearest in time' % (_fps_text(R), fps))
    elif cadence_mode == 'conform':
        if abs(fps / R - 1.0) > CONFORM_MAX + 1e-9:
            raise Refused('conform would play the clip %.1f %% %s (%s -> %d frames a second); the limit is %.0f %%. Use nearest, or blend for b-roll'
                          % (100 * abs(fps / R - 1.0), 'faster' if fps > R else 'slower', _fps_text(R), fps, 100 * CONFORM_MAX))
        parts.append('setpts=N/%d/TB' % fps); speed = fps / R
        notes.append('conform: every frame once; the clip plays %.2f %% %s' % (100 * abs(speed - 1.0), 'faster' if speed > 1 else 'slower') if abs(speed - 1.0) > 1e-6 else 'conform: the clip already runs at the film rate')
    elif cadence_mode == 'dedupe':
        if not select:
            raise Refused('no regular duplicated cadence was found (%.0f %% of the frames repeat the one before): dedupe has nothing to remove, use nearest'
                          % (100 * C.get('dup_share', 0.0)))
        copy_fps = fps if abs(fps / U - 1.0) <= CONFORM_MAX else int(round(U))
        if abs(copy_fps / U - 1.0) > CONFORM_MAX + 1e-9:
            raise Refused('the unique frames run at %s a second, which is not within %.0f %% of a whole rate: use blend' % (_fps_text(U), 100 * CONFORM_MAX))
        parts += [select, 'setpts=N/%d/TB' % copy_fps]; speed = copy_fps / U
        notes.append('dedupe: %s unique frames a second kept, once each, at %d' % (_fps_text(U), copy_fps)
                     + ('' if abs(speed - 1.0) < 1e-6 else ' (%.2f %% %s)' % (100 * abs(speed - 1.0), 'faster' if speed > 1 else 'slower')))
        if copy_fps != fps:
            notes.append('the copy runs at %d frames a second, the film at %d: give its seq clip "fps": %d; each picture is then held for one or two film frames' % (copy_fps, fps, copy_fps))
    else:                                                   # blend
        if select:
            parts += [select, 'setpts=N/%.6f/TB' % U]
        if abs(U - fps) > 0.001:
            parts.append('framerate=fps=%d' % fps)
            notes.append('blend: %s %sframes a second mixed to %d' % (_fps_text(U), 'unique ' if select else '', fps))
        else:
            parts.append('fps=%d:round=near' % fps)
            notes.append('blend: the %sframes already run at the film rate, nothing is mixed' % ('unique ' if select else ''))
    if abs(F.get('sar', 1.0) - 1.0) > 0.001:
        parts.append('scale=trunc(iw*sar/2)*2:ih,setsar=1')
    sw, sh = F['shown']
    if crop:
        x, y, w, h = [int(v) for v in crop]
        if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > sw or y + h > sh:
            raise Refused('--crop %d,%d,%d,%d does not fit the %dx%d picture (displayed pixels, after rotation)' % (x, y, w, h, sw, sh))
        parts.append('crop=%d:%d:%d:%d' % (w, h, x, y)); sw, sh = w, h
    k = max(W / float(sw), H / float(sh)) if fit == 'cover' else min(W / float(sw), H / float(sh))
    if k > 1.0005:
        notes.append('the picture is enlarged x%.2f to fill %dx%d: it will look soft' % (k, W, H))
    if fit == 'cover' and abs(sw / float(sh) - W / float(H)) > 0.002:
        notes.append('cover: the picture is %dx%d, so %s is cropped away (use --crop to choose the window, or --fit contain)' % (sw, sh, 'its top and bottom' if sw / float(sh) < W / float(H) else 'its left and right'))
    colour_in = ''.join(':%s=%s' % (k2, v) for k2, v in (('in_color_matrix', _matrix_in(F)), ('in_range', _range_in(F))) if v)
    place = 'crop=%d:%d' % (W, H) if fit == 'cover' else 'pad=%d:%d:(ow-iw)/2:(oh-ih)/2:color=black' % (W, H)
    aspect = 'increase' if fit == 'cover' else 'decrease:force_divisible_by=2'
    if F.get('needs_table'):
        parts += ['scale=%d:%d:force_original_aspect_ratio=%s:%s%s' % (W, H, aspect, SCALE_FLAGS, colour_in), 'format=gbrp16le', place,
                  'lut3d=file=<table>:interp=tetrahedral', 'scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int', 'format=yuv420p']
    else:
        parts += ['scale=%d:%d:force_original_aspect_ratio=%s:%s%s:out_color_matrix=bt709:out_range=tv' % (W, H, aspect, SCALE_FLAGS, colour_in), place, 'format=yuv420p']
    parts.append(encode_tail(copy_fps)[0])
    return {'vf': ','.join(parts), 'copy_fps': copy_fps, 'speed': round(speed, 6), 'table': bool(F.get('needs_table')), 'notes': notes}


def verify_copy(path, size, fps):
    """What is wrong with a working copy, as sentences ([] = it is what the film reads)."""
    try:
        F = stream_facts(path)
    except RuntimeError as e:
        return [str(e)], None
    bad = []
    if tuple(F['shown']) != tuple(size) or F['rotation'] or abs(F['sar'] - 1.0) > 0.001:
        bad.append('the picture is %dx%d (rotation %d, pixel shape %.3f), not an upright %dx%d' % (F['shown'][0], F['shown'][1], F['rotation'], F['sar'], size[0], size[1]))
    if abs(F['nominal_fps'] - fps) > 0.001 or abs(F['average_fps'] - fps) > 0.001:
        bad.append('the rate reads %s nominal, %s average, not a constant %d' % (_fps_text(F['nominal_fps']), _fps_text(F['average_fps']), fps))
    got = {'color_space': F['matrix'], 'color_transfer': F['transfer'], 'color_primaries': F['primaries'], 'color_range': F['range']}
    if got != POLICY:
        bad.append('the colour tags read %s, not %s' % ('/'.join(str(got[k]) for k in POLICY), '/'.join(POLICY[k] for k in POLICY)))
    if F['pix_fmt'] != 'yuv420p' or F['field_order'] not in (None, 'progressive'):
        bad.append('the picture is %s, %s; it should be yuv420p, progressive' % (F['pix_fmt'], F['field_order']))
    return bad, F


def default_out(path, project, product=False):
    """Where the copy goes when --out is not given. Other people's footage: <project>/footage/work/<stem>.mp4 (beside
    raw/ when the source is in a raw/ folder). A product recording, or a clip outside any project: <stem>_work.mp4
    beside the source, so that a product take stays where the ledger's folder rule takes it for a product take."""
    stem, d = os.path.splitext(os.path.basename(path))[0], os.path.dirname(os.path.abspath(path))
    if product or not project or _rel(project, path) is None:
        return os.path.join(d, stem + '_work.mp4')
    if os.path.basename(d).lower() == 'raw':
        return os.path.join(os.path.dirname(d), 'work', stem + '.mp4')
    return os.path.join(project, 'footage', 'work', stem + '.mp4')


def normalise(path, out=None, project=None, size=FILM_SIZE, fps=FILM_FPS, fit='cover', crop=None, t_from=None, t_to=None, cadence_mode='nearest',
              rolloff_name='soft', product=None, ledger=True, force=False, frames=600, say=None):
    """Make the working copy of one clip and its record. -> the record (also written beside the copy as .ingest.json).
    Raises Refused for a clip or a request this tool does not honour, RuntimeError when ffmpeg fails or the copy does not
    pass its own check."""
    say = say or (lambda s: None)
    path = os.path.abspath(path)
    if not os.path.isfile(path):
        raise Refused('no such file: %s' % path)
    if rolloff_name not in ROLLOFF:
        raise Refused('--rolloff is soft or firm')
    if fit not in ('cover', 'contain'):
        raise Refused('--fit is cover or contain')
    if len(size) != 2 or min(int(size[0]), int(size[1])) < 2 or int(size[0]) % 2 or int(size[1]) % 2:
        raise Refused('--size needs an even width and an even height (the copy is 4:2:0 video), for example 1920x1080')
    if int(fps) < 1:
        raise Refused('--fps is a whole number of frames a second, 1 or more')
    if (t_from is not None and float(t_from) < 0) or (t_to is not None and float(t_to) < 0):
        raise Refused('--from and --to are seconds counted from the first frame: 0 or more')
    project = project or find_project()
    inferred = product is None                              # not said on the command line: the ledger's rule decides
    if inferred:
        product = source_class(project, path) == 'product'
    quick = stream_facts(path)
    rate = best_rate(None, quick['average_fps'], quick['nominal_fps']) or float(fps)
    snap = lambda t: None if t is None else math.floor(float(t) * rate + 1e-9) / rate
    ss, to = snap(t_from), snap(t_to)
    if ss is not None and to is not None and to <= ss:
        raise Refused('--to %.6f is not after --from %.6f' % (to, ss))
    if ss and quick['duration'] and ss >= quick['duration']:
        raise Refused('--from %.3f is at or past the end of the clip, which is %.3f s long' % (ss, quick['duration']))
    if quick['codec'] in STILL_CODECS and (quick['frames'] or 1) <= 1 and not (quick['duration'] and quick['duration'] > 0.2):
        raise Refused('%s is a still picture, not a clip: prepare a photograph with `python tools/ingest.py still`' % os.path.basename(path))
    dur = (to - (ss or 0.0)) if to is not None else None
    out = os.path.abspath(out or default_out(path, project, product))
    part = os.path.splitext(out)[0] + '.part' + os.path.splitext(out)[1]      # the copy is encoded under this name and moved into place once it passes its own check
    if os.path.normcase(path) in (os.path.normcase(out), os.path.normcase(part)):
        raise Refused('the copy would overwrite its source: give --out another path')
    settings = {'size': list(size), 'fps': fps, 'fit': fit, 'crop': [int(v) for v in crop] if crop else None, 'from': None if ss is None else round(ss, 6),
                'to': None if to is None else round(to, 6), 'cadence': cadence_mode, 'rolloff': rolloff_name if quick['hdr'] else None, 'product': bool(product)}
    src_sha = file_sha256(path)
    old = read_sidecar(out)
    if os.path.exists(out) and not force:
        # The default path keeps only the file name, so two sources called the same (press/room.mp4 and stock/room.mp4,
        # raw/quay.mov and raw/quay.mp4) share one copy. A copy is replaced only when its record says it was made from
        # this source: the same path, or the same bytes under another path. Anything else is refused before a byte is written.
        shown = _rel(project, out) or out.replace('\\', '/')
        if old is None:
            raise Refused('%s exists and this tool has no record of making it: give --out another path, or --force to replace it' % shown)
        was = old.get('source') or {}
        if was.get('sha256') != src_sha and os.path.normcase(str(was.get('path') or '')) != os.path.normcase(_rel(project, path) or os.path.basename(path)):
            raise Refused('%s is the working copy of %s: give --out another path, or --force to replace it' % (shown, was.get('path')))
    if old and not force and os.path.exists(out) and (old.get('source') or {}).get('sha256') == src_sha and old.get('settings') == settings \
            and (old.get('copy') or {}).get('bytes') == os.path.getsize(out) and old.get('ffmpeg') == ffmpeg_version():
        say('unchanged: %s was made from this source with these settings' % out)
        return dict(old, unchanged=True)
    P = probe(path, frames, size, fps, deep=True, ss=ss, dur=dur, facts=quick)
    F = P['facts']
    try:
        pl = plan(F, size, fps, fit, crop, cadence_mode, product)
    except Refused as e:
        if inferred and product and 'product recording' in str(e):
            raise Refused('%s. %s is taken for a product take because the ledger records it as one, or because no folder on its path is a media folder; '
                          'other people\'s footage belongs under footage/' % (e, _rel(project, path) or os.path.basename(path)))
        raise
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp = tempfile.mkdtemp(prefix='ingest_')
    try:
        vf, table = pl['vf'], None
        if pl['table']:
            tp = os.path.join(tmp, 'table.cube')
            write_table(tp, F['transfer'] if F.get('hdr') else None, F['primaries'] if F['primaries'] in WIDE_PRIMARIES else ('bt2020' if F.get('hdr') else None), ROLLOFF[rolloff_name])
            table = {'transfer': F['transfer'] if F.get('hdr') else 'sdr', 'primaries': F['primaries'], 'rolloff': settings['rolloff'], 'size': TABLE_SIZE, 'sha256': file_sha256(tp)}
            vf = vf.replace('<table>', ffmpeg_path(tp))
        cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y'] + (['-ss', _floor6(ss)] if ss else []) + (['-t', _floor6(dur)] if dur else []) + \
              ['-i', path, '-map', '0:v:0', '-an', '-sn', '-dn', '-vf', vf, '-r', str(pl['copy_fps']), '-fps_mode', 'cfr'] + encode_tail(pl['copy_fps'])[1] + [part]
        r = _ffmpeg(cmd, text=True, errors='replace')
        if r.returncode != 0 or not os.path.exists(part):
            raise RuntimeError('ffmpeg could not make the copy: %s' % (r.stderr or '').strip()[-300:])
        bad, CF = verify_copy(part, size, pl['copy_fps'])
        if bad:
            raise RuntimeError('the copy is not what the film reads: ' + '; '.join(bad))
        os.replace(part, out)                               # only now does an earlier copy give way: a run that stops, or a copy that fails, leaves it as it was
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            if os.path.exists(part):
                os.remove(part)
        except OSError:
            pass
    n = CF['frames'] or int(round((CF['duration'] or 0.0) * pl['copy_fps']))
    proj_rel = _rel(project, out)
    hint = {'name': re.sub(r'[^a-z0-9_]+', '_', os.path.splitext(os.path.basename(out))[0].lower()).strip('_') or 'clip', 'kind': 'seq',
            'file': proj_rel or out.replace('\\', '/'), 't0': 0, 't1': math.floor(n / float(pl['copy_fps']) * 1e6) / 1e6, 'crop': [0, 0, size[0], size[1]], 'broll': not product}
    if pl['copy_fps'] != fps:
        hint['fps'] = pl['copy_fps']
    keep = ('codec', 'shown', 'width', 'height', 'rotation', 'sar', 'pix_fmt', 'bits', 'field_order', 'interlaced', 'fps', 'nominal_fps', 'average_fps', 'vfr', 'vfr_share',
            'gaps', 'range', 'matrix', 'transfer', 'primaries', 'hdr', 'dovi', 'cadence', 'unique_fps', 'cuts', 'log_suspect', 'duration', 'frames_read', 'audio')
    rec = {'tool': 'ingest.py', 'version': 1, 'ffmpeg': ffmpeg_version(),
           'source': {'path': _rel(project, path) or os.path.basename(path), 'sha256': src_sha, 'bytes': os.path.getsize(path),
                      'probe': {k: F.get(k) for k in keep}, 'findings': [f['id'] for f in P['findings']]},
           'settings': settings, 'filters': pl['vf'], 'table': table, 'speed': pl['speed'], 'notes': pl['notes'],
           'copy': {'path': proj_rel or os.path.basename(out), 'sha256': file_sha256(out), 'bytes': os.path.getsize(out), 'frames': n, 'fps': pl['copy_fps'],
                    'size': list(size), 'duration': round(n / float(pl['copy_fps']), 6), 'tags': dict(POLICY)},
           'clip': hint}
    with open(sidecar_path(out), 'w', encoding='utf-8', newline='\n') as fh:
        json.dump(rec, fh, indent=1, sort_keys=True); fh.write('\n')
    rec['ledger'] = None
    if ledger and project:
        try:
            derived = {'from_sha256': src_sha, 'settings': settings, 'ffmpeg': rec['ffmpeg'], 'record': os.path.basename(sidecar_path(out))}
            state, sentence = ledger_derived(project, out, path, 'ingest.py', derived, product)
        except Exception as e:                              # the copy is made; a ledger that cannot be written is said, not hidden
            state, sentence = 'failed', 'ledger entry not written (%s: %s)' % (type(e).__name__, str(e)[:120])
        rec['ledger'] = {'state': state, 'detail': sentence}
    return rec


# ----------------------------------------------------------------------------------------------- preview, still
def _frame_png(path, t, vf):
    cmd = ['ffmpeg', '-nostdin', '-v', 'error'] + (['-ss', '%.3f' % t] if t else []) + ['-i', path, '-frames:v', '1', '-vf', vf, '-f', 'image2pipe', '-vcodec', 'png', '-']
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError('no frame at %.2f s in %s (%s)' % (t or 0, os.path.basename(path), (r.stderr or b'').decode('utf-8', 'replace').strip()[-120:]))
    from io import BytesIO
    from PIL import Image
    return Image.open(BytesIO(r.stdout)).convert('RGB')


def preview(path, t=None, out=None, width=640):
    """One frame of an HDR (or wide-gamut) clip three ways, side by side: as a player with no tone mapping shows it, and
    through the soft and the firm roll-off. The tone curve is a matter of taste per camera: this is the sheet to approve.
    -> (out, labels), or (None, sentence) when the clip needs no conversion."""
    from PIL import Image, ImageDraw
    F = stream_facts(path)
    if not F['needs_table']:
        return None, '%s is SDR with BT.709 colours: nothing is converted, so there is nothing to compare' % os.path.basename(path)
    if t is None:
        t = (F['duration'] or 0.0) / 2.0
    h = int(round(width * F['shown'][1] / float(F['shown'][0]) / 2.0)) * 2
    base = 'scale=%d:%d:%s:in_color_matrix=%s:in_range=%s' % (width, h, SCALE_FLAGS, _matrix_in(F) or 'bt2020', _range_in(F))
    cells = [('as it is (no conversion)', _frame_png(path, t, base + ',format=rgb24'))]
    tmp = tempfile.mkdtemp(prefix='ingest_')
    try:
        for name in ('soft', 'firm'):
            tp = os.path.join(tmp, name + '.cube')
            write_table(tp, F['transfer'] if F['hdr'] else None, F['primaries'] if F['primaries'] in WIDE_PRIMARIES else 'bt2020', ROLLOFF[name])
            cells.append(('--rolloff %s (knee %.1f)' % (name, ROLLOFF[name]), _frame_png(path, t, base + ',format=gbrp16le,lut3d=file=%s:interp=tetrahedral,format=rgb24' % ffmpeg_path(tp))))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    pad, lab = 12, 28
    sheet = Image.new('RGB', (pad + len(cells) * (width + pad), pad * 2 + lab + h), (24, 24, 24))
    d, f = ImageDraw.Draw(sheet), _font(15)
    for i, (label, im) in enumerate(cells):
        x = pad + i * (width + pad)
        d.text((x + 4, pad + 5), label, font=f, fill=(235, 235, 235))
        sheet.paste(im, (x, pad + lab))
    out = out or os.path.splitext(path)[0] + '_ingest_preview.png'
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    sheet.save(out)
    return out, [c[0] for c in cells]


def still(path, out=None):
    """A photograph as the film reads it: upright, sRGB, 8 bits, no embedded profile and no metadata. -> (out, notes)."""
    from io import BytesIO
    from PIL import Image, ImageOps
    notes, src = [], path
    if path.lower().endswith(('.heic', '.heif', '.avif')):
        try:
            import pillow_heif
            pillow_heif.register_heif_opener()
        except ImportError:
            r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-frames:v', '1', '-f', 'image2pipe', '-vcodec', 'png', '-'], capture_output=True)
            if r.returncode != 0 or not r.stdout:
                raise Refused('%s could not be read: pillow-heif is not installed and ffmpeg did not decode it' % os.path.basename(path))
            src = BytesIO(r.stdout)
            notes.append('read by ffmpeg (pillow-heif is not installed): an embedded colour profile and the orientation tag are not seen this way; check the picture')
    try:
        im = Image.open(src)
        im.load()
    except Exception as e:
        raise Refused('%s could not be read as an image (%s)' % (os.path.basename(path), str(e)[:80]))
    turned = ImageOps.exif_transpose(im)
    if turned is not None and turned.size != im.size:
        notes.append('orientation applied (%dx%d -> %dx%d)' % (im.size + turned.size))
    elif im.getexif().get(0x0112, 1) not in (1, None):
        notes.append('orientation applied')
    icc = im.info.get('icc_profile')
    im = turned if turned is not None else im
    if im.mode in ('I;16', 'I;16L', 'I;16B', 'I'):
        a = np.asarray(im, np.float64)
        im = Image.fromarray(np.clip(np.rint(a / 257.0 if a.max() > 255 else a), 0, 255).astype(np.uint8), 'L')     # 65535 -> 255: the scale of the format, not of this picture
        notes.append('16 bits a channel reduced to 8')
    if icc:
        try:
            from PIL import ImageCms
            prof = ImageCms.ImageCmsProfile(BytesIO(icc))
            name = (ImageCms.getProfileDescription(prof) or '').strip() or 'unnamed profile'
            if im.mode not in ('RGB', 'CMYK', 'L'):
                im = im.convert('RGB')
            im = ImageCms.profileToProfile(im, prof, ImageCms.createProfile('sRGB'), outputMode='RGB')
            notes.append('converted from the embedded profile (%s) to sRGB' % name)
        except Exception as e:
            notes.append('the embedded profile could not be used (%s): the pixels are kept as they are' % str(e)[:60])
    else:
        notes.append('no embedded colour profile: taken as sRGB')
    im = im.convert('RGB')
    clean = Image.new('RGB', im.size)
    clean.paste(im)                                         # a new image: no profile, no EXIF, no text chunks ride along
    out = out or os.path.splitext(path)[0] + '_srgb.png'
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if out.lower().endswith(('.jpg', '.jpeg')):
        clean.save(out, quality=95, subsampling=0)
    else:
        clean.save(out)
    return out, notes


# ----------------------------------------------------------------------------------------------- check
def check(project, size=FILM_SIZE, fps=FILM_FPS):
    """Every clip of clips.json against its source, read from the container only -> {'findings': [...], 'notes': [...],
    'clips': n, 'sources': n}. A finding is something extraction would get wrong; a note is something to know."""
    project = os.path.abspath(project)
    out = {'project': project, 'findings': [], 'notes': [], 'clips': 0, 'sources': 0}
    cj = os.path.join(project, 'clips.json')
    if not os.path.exists(cj):
        out['notes'].append('no clips.json in %s' % project)
        return out
    with open(cj, encoding='utf-8') as fh:
        doc = json.load(fh)
    clips = [c for c in (doc if isinstance(doc, list) else []) if isinstance(c, dict) and c.get('name')]
    recording = 'recording.mp4'
    try:
        with open(os.path.join(project, 'film.json'), encoding='utf-8') as fh:
            recording = json.load(fh).get('recording') or recording
    except (OSError, ValueError):
        pass
    seen = {}
    for c in clips:
        out['clips'] += 1
        name, src = c['name'], str(c.get('file') or recording)
        ap = src if os.path.isabs(src) else os.path.join(project, src)
        if not os.path.isfile(ap):
            out['findings'].append('%s: its source %s is not in the project' % (name, src)); continue
        if ap not in seen:
            try:
                P = probe(ap, 600, size, fps, deep=False)
            except RuntimeError as e:
                seen[ap] = None; out['findings'].append('%s: %s' % (src, e)); continue
            side = read_sidecar(ap)
            cls = source_class(project, ap)
            prod = cls == 'product' or (cls is None and not c.get('broll'))
            ids = {f['id']: f for f in P['findings']}
            seen[ap] = (P, side, prod)
            out['sources'] += 1
            if side is not None:
                if side['copy'].get('bytes') != os.path.getsize(ap):
                    out['findings'].append('%s changed after tools/ingest.py made it: make the copy again' % src)
                if (side.get('settings') or {}).get('product') and (side.get('table') or (side.get('settings') or {}).get('cadence') == 'blend'):
                    out['findings'].append('%s is a product recording that was tone-mapped or blended: a product screen is shown as it was recorded' % src)
            else:
                must = ('hdr', 'wide-gamut', 'rotated', 'pixel-shape', 'interlaced', 'single-layer-hdr') + (() if prod else ('variable-rate',))
                for i in must:
                    if i in ids:
                        fix = 'record the product in SDR' if prod and i in ('hdr', 'wide-gamut') else 'python tools/ingest.py normalise %s%s' % (src, ' --product' if prod else '')
                        out['findings'].append('%s: %s Not a working copy - %s' % (src, ids[i]['text'], fix))
                if prod and 'variable-rate' in ids:
                    out['notes'].append('%s: %s Extraction samples it by time.' % (src, ids['variable-rate']['text']))
        if seen[ap] is None:
            continue
        P, side, prod = seen[ap]
        F = P['facts']
        sw, sh = F['shown']
        box = c.get('crop') or (c.get('band') if c.get('kind') == 'page' else None)
        if box and len(box) >= 4 and (box[0] < 0 or box[1] < 0 or box[0] + box[2] > sw or box[1] + box[3] > sh):
            out['findings'].append('%s: its %s %s does not fit the %dx%d picture of %s' % (name, 'crop' if c.get('crop') else 'band', list(box[:4]), sw, sh, src))
        if c.get('kind') == 'seq':
            if (sw, sh) != tuple(size):
                out['findings'].append('%s: a seq clip reads a %dx%d source and %s is %dx%d: the frames would be garbled - python tools/ingest.py normalise %s%s'
                                       % (name, size[0], size[1], src, sw, sh, src, ' --product' if prod else ''))
            try:
                t0, t1, cf = float(c['t0']), float(c['t1']), int(c.get('fps', fps))
            except (KeyError, TypeError, ValueError):
                out['findings'].append('%s: a seq clip needs t0 and t1' % name); continue
            if F['duration'] and t1 > F['duration'] + 1.0 / cf + 1e-6:
                out['findings'].append('%s: its window ends at %.3f s and %s is %.3f s long' % (name, t1, src, F['duration']))
            if F['fps'] and abs(F['fps'] - cf) > 0.001 and not F['vfr']:
                out['notes'].append('%s: %s runs at %s frames a second and the clip is read at %d: frames are taken by the nearest time' % (name, src, _fps_text(F['fps']), cf))
            meta = os.path.join(project, 'broll', name, 'meta.json')
            if os.path.exists(meta):
                try:
                    with open(meta, encoding='utf-8') as fh:
                        got = json.load(fh).get('frames')
                except ValueError:
                    got = None
                want = int(round((t1 - t0) * cf))
                if got is not None and got != want:
                    out['findings'].append('%s: %d frames were extracted and %d were planned (%.3f s at %d a second): extract again, or shorten the window to the source' % (name, got, want, t1 - t0, cf))
    return out


# ----------------------------------------------------------------------------------------------- selftest
def _counter_frame(k, w=320, h=180):
    """A frame that carries its own index: eight blocks along the top (most significant first) and a bar that moves."""
    f = np.full((h, w, 3), 40, np.uint8)
    for b in range(8):
        if (k >> (7 - b)) & 1:
            f[8:40, 8 + b * 38:38 + b * 38] = 230
    x = 20 + (k * 3) % 250
    f[70:150, x:x + 40] = (200, 120, 60)
    return f


def _read_counter(frame):
    h, w = frame.shape[:2]
    v = 0
    for b in range(8):
        v = (v << 1) | int(frame[int(24 * h / 180.0), int((23 + b * 38) * w / 320.0)].mean() > 128)
    return v


def _encode(frames, path, rate='30', size=(320, 180), pre=(), vf='', post=()):
    """Synthetic frames (uint8 RGB) -> a small H.264 clip tagged BT.709."""
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '%dx%d' % size, '-r', rate] + list(pre) + ['-i', '-',
           '-vf', (vf + ',' if vf else '') + 'format=yuv420p,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv',
           '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '14'] + list(post) + [path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f, np.uint8).tobytes())
    p.stdin.close()
    err = p.stderr.read().decode('utf-8', 'replace')
    if p.wait() != 0:
        raise RuntimeError('fixture %s: %s' % (os.path.basename(path), err[-200:]))
    return path


def _decode(path, size=(320, 180)):
    r = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', path, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.uint8).reshape(-1, size[1], size[0], 3)


def selftest():
    td = tempfile.mkdtemp(prefix='ingest_selftest_')
    ok = True

    def t(cond, msg):
        nonlocal ok
        print('  %s  %s' % ('PASS' if cond else 'FAIL', msg)); ok = ok and bool(cond)

    def refused(fn, *words):
        try:
            fn()
        except Refused as e:
            return all(w in str(e) for w in words), str(e)
        return False, 'not refused'
    S = (320, 180)
    J = lambda p, doc: json.dump(doc, open(p, 'w', encoding='utf-8'))
    P_ = lambda *a: os.path.join(td, *a)
    try:
        # ---- the conversion maths (no ffmpeg)
        grey = np.linspace(0, 1, 1001)[:, None].repeat(3, axis=1)
        hlg, pq = to_sdr(grey, 'arib-std-b67', 'bt2020'), to_sdr(grey, 'smpte2084', 'bt2020')
        t(abs(float(hlg_nits(np.array([[0.75] * 3]))[0, 0]) - 203.0) < 1.0 and abs(float(pq_nits(np.array([[0.5807] * 3]))[0, 0]) - 203.0) < 2.0,
          'reference white: 75 %% HLG signal is %.1f cd/m2 on the reference display, 58 %% PQ signal is %.1f' % (hlg_nits(np.array([[0.75] * 3]))[0, 0], pq_nits(np.array([[0.5807] * 3]))[0, 0]))
        soft, firm = to_sdr(np.array([[0.75] * 3]), 'arib-std-b67', 'bt2020', ROLLOFF['soft'])[0, 0], to_sdr(np.array([[0.75] * 3]), 'arib-std-b67', 'bt2020', ROLLOFF['firm'])[0, 0]
        t(abs(soft - 0.9358) < 0.002 and abs(firm - 0.9687) < 0.002 and (np.diff(hlg[:, 0]) >= -1e-12).all() and (np.diff(pq[:, 0]) >= -1e-12).all()
          and np.abs(hlg.max(axis=1) - hlg.min(axis=1)).max() < 1e-9 and hlg[-1, 0] > 0.999 and hlg[0, 0] == 0.0,
          'roll-off: reference white lands at %.1f %% signal (soft) or %.1f %% (firm); grey stays grey; the curve never turns back' % (100 * soft, 100 * firm))
        sat = to_sdr(np.array([[0.1, 0.9, 0.1], [0.9, 0.1, 0.1], [0.6, 0.6, 0.6]]), 'arib-std-b67', 'bt2020')
        t(sat.min() >= 0.0 and sat.max() <= 1.0 and sat[0, 1] > sat[0, 0] and sat[1, 0] > sat[1, 1] and abs(to_sdr(np.array([[0.5] * 3]), None, 'bt2020')[0, 0] - 0.5) < 1e-9,
          'gamut: a BT.2020 green and red land inside BT.709 with their hue; wide-gamut SDR grey is left where it was')
        tail, eargs = encode_tail(30)
        same = COL is None or ((COL.POLICY['matrix'], COL.POLICY['transfer'], COL.POLICY['primaries'], COL.POLICY['range']) == tuple(POLICY[k] for k in ('color_space', 'color_transfer', 'color_primaries', 'color_range'))
                               and tail.endswith(COL.finish()) and all(a in eargs for a in COL.enc()))
        t(same and 'bt709' in tail and '-threads' in eargs and eargs[eargs.index('-g') + 1] == '30' and '-qp' in encode_tail(30, lossless=True)[1],
          'the encode follows the delivery colour policy (%s): BT.709 tags on the frames and to the encoder, a pinned thread count, a keyframe every second'
          % ('taken from tools/colour.py' if COL is not None else 'tools/colour.py is not here, the same strings are used'))
        # ---- fixtures
        sdr = _encode((_counter_frame(k) for k in range(30)), P_('sdr30.mp4'))
        ntsc = _encode((_counter_frame(k) for k in range(60)), P_('ntsc.mp4'), rate='30000/1001')
        trip = _encode((_counter_frame(k // 3) for k in range(90)), P_('trip60.mp4'), rate='60')
        subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-display_rotation', '90', '-i', sdr, '-c', 'copy', P_('rot.mp4')], check=True)
        vfr = _encode((_counter_frame(k) for k in range(60)), P_('vfr.mp4'), vf="select='not(eq(mod(n\\,5)\\,3))'", post=('-fps_mode', 'vfr'))
        chk = (np.indices((180, 320)).sum(axis=0) // 20 % 2 * 180 + 40).astype(np.uint8)[..., None].repeat(3, axis=2)
        cut = _encode([_counter_frame(k) for k in range(15)] + [chk] * 15, P_('cut.mp4'))
        flat = np.full((180, 320, 3), 0, np.uint8); flat[...] = (np.linspace(60, 150, 320)[None, :, None] + np.array([4, 0, -4])[None, None, :]).astype(np.uint8)
        logc = _encode([np.roll(flat, k * 2, axis=1) for k in range(24)], P_('flat.mp4'))
        from PIL import Image
        squeeze = lambda f: np.asarray(Image.fromarray(f).resize((240, 180), Image.BILINEAR))       # a 320-wide picture stored 240 wide
        wide = _encode((squeeze(_counter_frame(k)) for k in range(24)), P_('anam.mp4'), size=(240, 180), vf='setsar=4/3', post=('-flags', '+ildct+ilme', '-x264opts', 'tff=1'))
        ramp = np.round(64 + 876 * np.linspace(0, 1, 320)[None, :].repeat(180, axis=0)).astype('<u2')
        hfile = P_('hlg.mkv')
        p = subprocess.Popen(['ffmpeg', '-nostdin', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'yuv420p10le', '-s', '320x180', '-r', '30', '-i', '-',
                              '-vf', 'setparams=color_primaries=bt2020:color_trc=arib-std-b67:colorspace=bt2020nc:range=tv', '-c:v', 'ffv1', '-pix_fmt', 'yuv420p10le', hfile], stdin=subprocess.PIPE)
        for k in range(30):
            p.stdin.write(ramp.tobytes() + np.full((90, 160), 512, '<u2').tobytes() * 2)
        p.stdin.close(); p.wait()
        # ---- probe: what must be found, and what must not
        Ps = probe(sdr, size=S)
        t(needs_copy(Ps) == [] and Ps['facts']['fps'] == 30.0 and not Ps['facts']['vfr'] and not Ps['facts']['cuts'] and not Ps['facts']['log_suspect'] and Ps['facts']['cadence']['period'] is None,
          'a constant-rate, upright, BT.709 clip at the film size needs no copy (findings: %s)' % ([f['id'] for f in Ps['findings']] or 'none'))
        Ph = probe(hfile, size=S)
        t(Ph['facts']['hdr'] == 'HLG' and Ph['facts']['bits'] == 10 and 'hdr' in needs_copy(Ph) and 'normalise' in [f for f in Ph['findings'] if f['id'] == 'hdr'][0]['fix'],
          'an HLG-tagged 10-bit clip: ' + [f for f in Ph['findings'] if f['id'] == 'hdr'][0]['text'])
        Pn = probe(ntsc, size=S)
        rate = [f for f in Pn['findings'] if f['id'] == 'rate']
        t(abs(Pn['facts']['fps'] - 30000 / 1001.0) < 1e-3 and rate and 'conform' in rate[0]['fix'] and '0.10 %' in rate[0]['fix'], '29.97 against a 30 fps film: ' + (rate[0]['fix'][:92] if rate else 'no finding'))
        Pt = probe(trip, size=S)
        C = Pt['facts']['cadence']
        t(C['period'] == 3 and C['unique'] == [0] and abs(Pt['facts']['unique_fps'] - 20.0) < 1e-6 and 'cadence' in needs_copy(Pt) and 'rate' not in needs_copy(Pt),
          'a 60 fps file that holds 20 pictures a second: ' + [f for f in Pt['findings'] if f['id'] == 'cadence'][0]['text'])
        Pr = probe(P_('rot.mp4'), size=S)
        t(Pr['facts']['rotation'] == 90 and Pr['facts']['shown'] == [180, 320] and {'rotated', 'size'} <= set(needs_copy(Pr)), 'a clip stored sideways: ' + [f for f in Pr['findings'] if f['id'] == 'rotated'][0]['text'])
        Pv = probe(vfr, size=S)
        t(Pv['facts']['vfr'] and 'variable-rate' in needs_copy(Pv) and 0.2 < Pv['facts']['vfr_share'] < 0.3, 'a variable rate: ' + [f for f in Pv['findings'] if f['id'] == 'variable-rate'][0]['text'])
        Pc = probe(cut, size=S)
        t(Pc['facts']['cuts'] == [0.5] and any(f['id'] == 'hard-cut' and f['level'] == 'note' for f in Pc['findings']), 'a cut hidden inside a clip is found at %s s (a note)' % Pc['facts']['cuts'])
        beat = np.array([4.0] + [0.0] * 11, np.float32)         # one new picture in twelve frames
        t(Pc['facts']['cadence']['period'] is None and any(f['id'] == 'stillness' for f in Pc['findings']) and 'cadence' not in needs_copy(Pc)
          and cadence(np.zeros(12, np.float32))['period'] is None and cadence(np.zeros(600, np.float32))['period'] is None
          and cadence(np.tile(beat, 2))['period'] is None and cadence(np.tile(beat, 3))['period'] == 12,
          'a picture that stands still is a note, not a duplicated cadence, however short the clip; a period counts once it is seen three times')
        Pl = probe(logc, size=S)
        t(Pl['facts']['log_suspect'] and any(f['id'] == 'log' and f['level'] == 'note' for f in Pl['findings']) and 'log' not in needs_copy(Pl), 'a flat, lifted, colourless clip is flagged as probably log-encoded (a warning only)')
        Pw = probe(wide, size=S)
        t(Pw['facts']['shown'] == [320, 180] and needs_copy(Pw) == ['pixel-shape', 'interlaced'] and Pw['facts']['field_order'] == 'tt',
          'a broadcast-style clip, interlaced (top field first) with pixels that are not square: ' + [f for f in Pw['findings'] if f['id'] == 'pixel-shape'][0]['text'])
        # ---- normalise: HDR to SDR, the tags, the same bytes twice
        r1 = normalise(hfile, P_('w', 'hlg.mp4'), size=S, ledger=False)
        row = _decode(P_('w', 'hlg.mp4'))[5][90].astype(float)[:, 0]
        cols = [(s, int(round(s * 319))) for s in (0.2, 0.38, 0.5, 0.75)]
        want = [float(to_sdr(np.array([[c / 319.0] * 3]), 'arib-std-b67', 'bt2020')[0, 0]) * 255 for _, c in cols]
        got = [row[c] for _, c in cols]
        t(all(abs(g - w) <= 2.0 for g, w in zip(got, want)) and r1['table']['rolloff'] == 'soft' and r1['copy']['tags'] == POLICY and r1['copy']['frames'] == 30,
          'HLG to SDR: signal 20/38/50/75 %% reads %s, the maths says %s; tagged bt709/bt709/bt709/tv' % ([int(g) for g in got], [round(w, 1) for w in want]))
        side1 = open(sidecar_path(P_('w', 'hlg.mp4')), 'rb').read()
        r2 = normalise(hfile, P_('w', 'hlg.mp4'), size=S, ledger=False)
        r3 = normalise(hfile, P_('w', 'hlg.mp4'), size=S, ledger=False, force=True)
        t(r2.get('unchanged') and not r3.get('unchanged') and r3['copy']['sha256'] == r1['copy']['sha256'] and open(sidecar_path(P_('w', 'hlg.mp4')), 'rb').read() == side1 and b'\r' not in side1,
          'the same clip and settings give the same bytes: copy sha256 %s twice, the record too; an unchanged copy is not made again' % r1['copy']['sha256'][:12])
        rf = normalise(hfile, P_('w', 'hlg_firm.mp4'), size=S, rolloff_name='firm', ledger=False)
        firm_row = _decode(P_('w', 'hlg_firm.mp4'))[5][90].astype(float)[:, 0]
        t(firm_row[239] > row[239] + 4 and abs(firm_row[121] - row[121]) <= 1 and rf['table']['rolloff'] == 'firm', 'the firm roll-off keeps the mid-tones and lifts reference white (%d against %d)' % (firm_row[239], row[239]))
        # ---- cadence policies
        rn = normalise(ntsc, P_('w', 'ntsc_near.mp4'), size=S, ledger=False)
        rc = normalise(ntsc, P_('w', 'ntsc_conf.mp4'), size=S, cadence_mode='conform', ledger=False)
        cn, cc = [_read_counter(f) for f in _decode(P_('w', 'ntsc_near.mp4'))], [_read_counter(f) for f in _decode(P_('w', 'ntsc_conf.mp4'))]
        t(rn['copy']['fps'] == 30 and abs(len(cn) - 60) <= 1 and cn == sorted(cn) and cc == list(range(60)) and abs(rc['speed'] - 1.001) < 1e-5 and 'faster' in rc['notes'][0],
          'nearest takes %d frames by time; conform plays all 60 once, %s' % (len(cn), rc['notes'][0]))
        rd = normalise(trip, P_('w', 'trip_dedupe.mp4'), size=S, cadence_mode='dedupe', ledger=False)
        rb = normalise(trip, P_('w', 'trip_blend.mp4'), size=S, cadence_mode='blend', ledger=False)
        cd = [_read_counter(f) for f in _decode(P_('w', 'trip_dedupe.mp4'))]
        t(rd['copy']['fps'] == 20 and cd == list(range(30)) and rd['clip'].get('fps') == 20 and rb['copy']['fps'] == 30 and abs(rb['copy']['frames'] - 45) <= 1
          and "select='eq(mod(n\\,3)\\,0)'" in rd['filters'] and 'framerate=fps=30' in rb['filters'],
          'dedupe keeps the 30 unique frames at 20 a second (the clip is given "fps": 20); blend mixes them to %d frames at 30' % rb['copy']['frames'])
        rv = normalise(vfr, P_('w', 'vfr.mp4'), size=S, ledger=False)
        t(rv['copy']['fps'] == 30 and 'variable-rate' in rv['source']['findings'] and abs(rv['copy']['frames'] - 60) <= 1, 'a variable-rate clip becomes %d frames at a constant 30' % rv['copy']['frames'])
        # ---- geometry
        rr = normalise(P_('rot.mp4'), P_('w', 'rot.mp4'), size=S, fit='contain', ledger=False)
        fr = _decode(P_('w', 'rot.mp4'))[3].astype(float)
        t(fr[:, :100].mean() < 6 and fr[:, 220:].mean() < 6 and fr[:, 112:208].mean() > 30 and any('enlarged' in n for n in rr['notes']) is False,
          'a sideways clip comes out upright: the whole picture 101 px wide between black bars (--fit contain)')
        cov = plan(Pr['facts'], S, 30)['notes']
        t(any('cropped away' in n for n in cov) and any('enlarged x1.78' in n for n in cov), 'cover on a portrait clip says what it costs: ' + '; '.join(cov)[:110])
        rw = normalise(wide, P_('w', 'anam.mp4'), size=S, ledger=False)
        cw = [_read_counter(f) for f in _decode(P_('w', 'anam.mp4'))]
        t(cw == list(range(24)) and rw['copy']['size'] == [320, 180] and rw['filters'].startswith('bwdif=') and {'pixel-shape', 'interlaced'} <= set(rw['source']['findings']),
          'it becomes a progressive, square-pixel 320x180 picture: deinterlaced first, all %d frames in order' % len(cw))
        rt = normalise(sdr, P_('w', 'trim.mp4'), size=S, t_from=0.34, t_to=0.71, ledger=False)
        ct = [_read_counter(f) for f in _decode(P_('w', 'trim.mp4'))]
        t(rt['settings']['from'] == round(10 / 30.0, 6) and rt['settings']['to'] == round(21 / 30.0, 6) and ct == list(range(10, 21)), '--from 0.34 --to 0.71 are snapped down to frames 10 and 21: frames %d to %d' % (ct[0], ct[-1]))
        # ---- what is refused
        Fs, Fh = Ps['facts'], Ph['facts']
        rs = [refused(lambda: plan(dict(Fs, fps=25.0), S, 30, cadence_mode='conform'), '20.0 %', 'limit'), refused(lambda: plan(Fs, S, 30, cadence_mode='dedupe'), 'no regular duplicated cadence'),
              refused(lambda: plan(Fh, S, 30, product=True), 'never tone-mapped'), refused(lambda: plan(Fs, S, 30, cadence_mode='blend', product=True), 'never blended'),
              refused(lambda: plan(dict(Fh, dovi={'profile': 5}), S, 30), 'profile 5'), refused(lambda: plan(Pv['facts'], S, 30, cadence_mode='conform'), 'variable'),
              refused(lambda: plan(Fs, S, 30, crop=[200, 0, 200, 180]), 'does not fit'), refused(lambda: normalise(sdr, sdr, size=S, ledger=False), 'overwrite'),
              refused(lambda: normalise(sdr, P_('w', 'x.mp4'), size=(321, 181), ledger=False), 'even width'), refused(lambda: normalise(sdr, P_('w', 'x.mp4'), size=S, fps=0, ledger=False), '--fps'),
              refused(lambda: normalise(sdr, P_('w', 'x.mp4'), size=S, t_from=-1.0, ledger=False), '0 or more'), refused(lambda: normalise(sdr, P_('w', 'x.mp4'), size=S, t_from=5.0, ledger=False), 'past the end')]
        t(all(r[0] for r in rs) and not os.path.exists(P_('w', 'x.mp4')), 'refused with a sentence: conform over 4 %, dedupe with nothing to remove, a tone-mapped or blended product recording, a single-layer HDR profile, '
          'conform on a variable rate, a crop that does not fit, a copy over its source, an odd size, a rate of 0, a negative --from, a --from past the end' + ''.join(' [%s]' % r[1][:60] for r in rs if not r[0]))
        t(timing([(0.0, 1 / 30.0, True)])['keyframe_offset'] == 0.0 and timing([(0.0, None, False), (0.5, None, True)])['keyframe_offset'] == 0.5 and timing([])['keyframe_offset'] is None,
          'the first keyframe is found in a clip of one or two frames too: no false note that its opening frames may not decode')
        # ---- the media ledger: derived from, with the source's kind, licence and vetting
        LG = _ledger()
        if LG is None:
            t(True, 'tools/ledger.py of v5.3 is not beside this tool: the ledger part is skipped')
        else:
            pr = P_('film'); os.makedirs(P_('film', 'footage', 'raw')); os.makedirs(P_('film', 'takes'))
            J(P_('film', 'film.json'), {'name': 'film'}); J(P_('film', 'clips.json'), [])
            shutil.copy(ntsc, P_('film', 'footage', 'raw', 'reel.mp4')); shutil.copy(sdr, P_('film', 'takes', 'take2.mp4'))
            rq = normalise(P_('film', 'footage', 'raw', 'reel.mp4'), project=pr, size=S)
            t(rq['ledger']['state'] == 'no ledger' and not os.path.exists(P_('film', 'media.jsonl')) and rq['copy']['path'] == 'footage/work/reel.mp4',
              'a project with no media ledger gets the copy and its record, and no ledger is started behind its back')
            L = LG.Ledger(pr)
            L.record_footage('footage/raw/reel.mp4', third_party='press', licence={'name': 'Acme Press Office media terms', 'url': 'https://press.example.com/terms', 'commercial_ok': True},
                             url='https://press.example.com/reels/harbour', vetting={'shows': 'a harbour control room at night', 'stands_for': 'the operations room of the Acme Freight harbour',
                                                                                    'legible_text': 'none readable', 'checked_by': 'A. Reviewer'}, conditions={'credit': 'Footage: Acme Press Office'})
            rq = normalise(P_('film', 'footage', 'raw', 'reel.mp4'), project=pr, size=S, cadence_mode='conform')
            rec = LG.Ledger(pr).get('footage/work/reel.mp4')
            t(rq['ledger']['state'] == 'recorded' and LG.is_third_party(rec) and rec['source']['recording'] == 'footage/raw/reel.mp4' and rec['source']['third_party'] == 'press'
              and LG.vetting_missing(rec) == [] and rec['conditions']['credit'] == 'Footage: Acme Press Office' and rec['people']['status'] == 'unreviewed'
              and rec['source']['derived']['from_sha256'] == file_sha256(P_('film', 'footage', 'raw', 'reel.mp4')) and rec['source']['derived']['settings']['cadence'] == 'conform',
              'the copy of a press reel is recorded as derived from it, with its kind, licence, vetting and conditions; its people review starts open')
            rp = normalise(P_('film', 'takes', 'take2.mp4'), project=pr, size=S)
            rec = LG.Ledger(pr).get('takes/take2_work.mp4')
            t(rp['settings']['product'] and rp['clip']['broll'] is False and rec['source']['kind'] == 'recording' and rec['licence']['name'] == 'Own recording' and not LG.is_third_party(rec),
              'a take with no media folder on its path is a product recording: its copy stays one (%s), beside the take' % rp['copy']['path'])
            rz = refused(lambda: normalise(P_('film', 'takes', 'take2.mp4'), project=pr, size=S, cadence_mode='blend'), 'never blended')
            t(rz[0], 'the ledger\'s own rule decides what a product recording is: ' + rz[1][:70])
            os.makedirs(P_('film', 'plates')); shutil.copy(sdr, P_('film', 'plates', 'harbour.mp4'))
            L.add('plates/harbour.mp4', kind='footage', source={'kind': 'generated'}, licence={'name': 'Rendered for this film', 'url': '', 'attribution': '', 'commercial_ok': True}, force=True)
            rg = normalise(P_('film', 'plates', 'harbour.mp4'), project=pr, size=S)
            rec = LG.Ledger(pr).get(rg['copy']['path'])
            t(source_class(pr, P_('film', 'plates', 'harbour.mp4')) == 'generated' and rec['source']['kind'] == 'generated' and rec['source']['recording'] == 'plates/harbour.mp4'
              and rec['licence']['name'] == 'Rendered for this film' and not LG.is_third_party(rec) and 'people' not in rec and 'made for this film' in rg['ledger']['detail'],
              'the copy of a plate the film rendered itself stays the film\'s own: no vetting or people review is asked of it (%s)' % rg['copy']['path'])
            os.makedirs(P_('film', 'footage', 'press')); shutil.copy(sdr, P_('film', 'footage', 'press', 'reel.mp4'))      # another source with the file name of the first
            lines = open(L.path, 'rb').read()
            rz = refused(lambda: normalise(P_('film', 'footage', 'press', 'reel.mp4'), project=pr, size=S), 'is the working copy of footage/raw/reel.mp4')
            t(rz[0] and open(L.path, 'rb').read() == lines and LG.Ledger(pr).get('footage/work/reel.mp4')['source']['recording'] == 'footage/raw/reel.mp4',
              'a second source with the same file name does not take over the copy: the ledger still records it as derived from the first')
        # ---- one copy, one source: the default path keeps only the file name
        sm = P_('same')
        for sub in ('press', 'stock', 'raw'):
            os.makedirs(P_('same', 'footage', sub))
        J(P_('same', 'film.json'), {'name': 'film'})
        press, stock, work = P_('same', 'footage', 'press', 'room.mp4'), P_('same', 'footage', 'stock', 'room.mp4'), P_('same', 'footage', 'work', 'room.mp4')
        shutil.copy(sdr, press); shutil.copy(cut, stock)
        state = lambda: (file_sha256(work), open(sidecar_path(work), 'rb').read(), sorted(os.listdir(P_('same', 'footage', 'work'))))
        first = normalise(press, project=sm, size=S)
        made = state()
        clash = refused(lambda: normalise(stock, project=sm, size=S), 'footage/work/room.mp4 is the working copy of footage/press/room.mp4', '--out', '--force')
        t(first['copy']['path'] == 'footage/work/room.mp4' and clash[0] and state() == made,
          'two sources with the same file name share the default path: the second is refused before anything is written, and the first copy and its record are as they were'
          + ('' if clash[0] else ' [%s]' % clash[1][:90]))
        other = normalise(stock, P_('same', 'footage', 'work', 'room_stock.mp4'), project=sm, size=S)
        forced = normalise(stock, project=sm, size=S, force=True)
        t(other['copy']['path'] == 'footage/work/room_stock.mp4' and forced['source']['path'] == 'footage/stock/room.mp4' and file_sha256(work) == other['copy']['sha256'] != made[0],
          '--out gives the second source a copy of its own, and --force replaces the copy of the first')
        shutil.copy(trip, stock)                                # the source replaced in place: the same path, other bytes
        again = normalise(stock, project=sm, size=S)
        shutil.copy(stock, P_('same', 'footage', 'raw', 'room.mp4'))      # the same clip moved into raw/: another path, the same bytes
        moved = normalise(P_('same', 'footage', 'raw', 'room.mp4'), project=sm, size=S)
        t(not again.get('unchanged') and again['source']['sha256'] == file_sha256(stock) and moved.get('unchanged') and file_sha256(work) == again['copy']['sha256'],
          'a source replaced in place gets its copy made again; the same clip under another path finds its copy unchanged')
        with open(P_('same', 'footage', 'work', 'hand.mp4'), 'wb') as fh:
            fh.write(b'a conversion made by hand')
        shutil.copy(sdr, P_('same', 'footage', 'raw', 'hand.mp4'))
        stray = refused(lambda: normalise(P_('same', 'footage', 'raw', 'hand.mp4'), project=sm, size=S), 'footage/work/hand.mp4 exists', 'no record of making it', '--force')
        by_hand = open(P_('same', 'footage', 'work', 'hand.mp4'), 'rb').read() == b'a conversion made by hand'
        normalise(P_('same', 'footage', 'raw', 'hand.mp4'), project=sm, size=S, force=True)
        t(stray[0] and by_hand and read_sidecar(P_('same', 'footage', 'work', 'hand.mp4')) is not None,
          'a file at the copy path that this tool has no record of making is refused and left alone; --force replaces it')
        encode = globals()['_ffmpeg']

        def stopped(cmd, **kw):                                 # the encode is stopped at the keyboard after it wrote part of the copy; the analysis pass runs as it is
            if '-crf' not in cmd:
                return encode(cmd, **kw)
            with open(cmd[-1], 'wb') as fh:
                fh.write(b'half a copy')
            raise KeyboardInterrupt
        halted, before = [], state()
        try:
            globals()['_ffmpeg'] = stopped
            for call in (lambda: normalise(press, P_('same', 'footage', 'work', 'new.mp4'), project=sm, size=S), lambda: normalise(stock, project=sm, size=S, fit='contain')):
                try:
                    call(); halted.append(False)
                except KeyboardInterrupt:
                    halted.append(True)
        finally:
            globals()['_ffmpeg'] = encode
        t(halted == [True, True] and state() == before, 'a run that is stopped leaves no file at the copy path, and an earlier copy with its record as it was')
        # ---- a photograph
        from PIL import Image, ImageCms
        im = Image.fromarray(np.dstack([np.full((40, 60), v, np.uint8) for v in (200, 120, 60)])); im.putpixel((0, 0), (255, 255, 255))
        ex = Image.Exif(); ex[0x0112] = 6
        im.save(P_('photo.png'), exif=ex, icc_profile=ImageCms.ImageCmsProfile(ImageCms.createProfile('sRGB')).tobytes())
        so, notes = still(P_('photo.png'))
        with Image.open(so) as o:
            t(o.size == (40, 60) and o.getpixel((39, 0)) == (255, 255, 255) and o.getpixel((20, 30)) == (200, 120, 60) and not o.info.get('icc_profile') and len(o.getexif()) == 0
              and any('orientation' in n for n in notes) and any('embedded profile' in n for n in notes), 'a photograph: ' + '; '.join(notes))
        im.convert('RGB').save(P_('plain.jpg'), quality=95)
        _, notes = still(P_('plain.jpg'), P_('plain_out.png'))
        t(notes == ['no embedded colour profile: taken as sRGB'], 'a photograph with no profile: ' + '; '.join(notes))
        Pj = probe(P_('plain.jpg'), size=S)
        rj = refused(lambda: normalise(P_('plain.jpg'), P_('w', 'x.mp4'), size=S, ledger=False), 'still picture', 'ingest.py still')
        try:
            probe(P_('no such clip.mp4')); gone = ''
        except RuntimeError as e:
            gone = str(e)
        t([f['id'] for f in Pj['findings']] == ['still-image'] and Pj['findings'][0]['level'] == 'refuse' and rj[0] and gone.startswith('no such file'),
          'a photograph given as a clip is sent to `still`, with no finding about a rate or a keyframe; a missing file is called missing')
        # ---- check: every clip against its source
        pc = P_('chk'); os.makedirs(P_('chk', 'footage', 'raw')); os.makedirs(P_('chk', 'footage', 'work')); os.makedirs(P_('chk', 'broll', 'room2'))
        J(P_('chk', 'film.json'), {'name': 'film'})
        shutil.copy(hfile, P_('chk', 'footage', 'raw', 'room.mkv')); shutil.copy(vfr, P_('chk', 'recording.mp4'))
        normalise(P_('chk', 'footage', 'raw', 'room.mkv'), project=pc, size=S)
        good = [{'name': 'room2', 'kind': 'seq', 'file': 'footage/work/room.mp4', 't0': 0, 't1': 1.0, 'crop': [0, 0, 320, 180], 'broll': True},
                {'name': 'ui', 'kind': 'still', 't': 0.2, 'crop': [0, 0, 320, 180]}, 'a note in the list']
        J(P_('chk', 'clips.json'), good); J(P_('chk', 'broll', 'room2', 'meta.json'), {'kind': 'seq', 'frames': 30})
        c0 = check(pc, S)
        t(c0['findings'] == [] and c0['clips'] == 2 and any('recording.mp4' in n and 'Variable' in n for n in c0['notes']),
          'check: a working copy and a variable-rate product recording raise nothing (the rate is a note)')
        J(P_('chk', 'clips.json'), good + [{'name': 'room', 'kind': 'seq', 'file': 'footage/raw/room.mkv', 't0': 0, 't1': 1.0, 'crop': [0, 0, 320, 180], 'broll': True},
                                           {'name': 'wide', 'kind': 'still', 'file': 'footage/work/room.mp4', 't': 0.2, 'crop': [100, 0, 400, 180], 'broll': True},
                                           {'name': 'long', 'kind': 'seq', 'file': 'footage/work/room.mp4', 't0': 0, 't1': 5.0, 'crop': [0, 0, 320, 180], 'broll': True},
                                           {'name': 'gone', 'kind': 'still', 'file': 'footage/missing.mp4', 't': 0.0, 'crop': [0, 0, 320, 180]}])
        J(P_('chk', 'broll', 'room2', 'meta.json'), {'kind': 'seq', 'frames': 25})
        c1 = check(pc, S)
        f1 = ' | '.join(c1['findings'])
        t(len(c1['findings']) == 5 and 'HDR picture' in f1 and 'Not a working copy' in f1 and 'does not fit' in f1 and 'window ends at 5.000' in f1 and '25 frames were extracted and 30 were planned' in f1
          and 'missing.mp4 is not in the project' in f1, 'check finds: an HDR source that is not a working copy, a crop that does not fit, a window past the end, a frame count off plan, a missing source')
        J(P_('chk', 'clips.json'), good); J(P_('chk', 'broll', 'room2', 'meta.json'), {'kind': 'seq', 'frames': 30})
        # ---- the preview sheet and the command line
        po, labels = preview(hfile, out=P_('preview.png'))
        with Image.open(po) as o:
            t(o.size[0] == 12 + 3 * 652 and len(labels) == 3 and preview(sdr)[0] is None, 'preview: an HDR frame as it is, soft and firm, side by side; an SDR clip has nothing to compare')
        import contextlib, io
        os.makedirs(P_('hd'))                                   # a film-size project for the command line: 1920x1080, six frames
        J(P_('hd', 'film.json'), {'name': 'film'}); J(P_('hd', 'clips.json'), [{'name': 'send', 'kind': 'seq', 't0': 0, 't1': 0.2, 'crop': [0, 0, 1920, 1080]}])
        _encode((np.full((1080, 1920, 3), 60 + k, np.uint8) for k in range(6)), P_('hd', 'recording.mp4'), size=(1920, 1080))
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            codes = [main(['probe', hfile]), main(['normalise', sdr, '--out', P_('w', 'cli.mp4'), '--size', '320x180', '--no-ledger']),
                     main(['normalise', sdr, '--out', P_('w', 'cli2.mp4'), '--size', '320x180', '--cadence', 'dedupe', '--no-ledger']),
                     main(['normalise', sdr, '--size', 'wide']), main(['check', '--project', P_('hd')]), main(['check', '--project', pc]), main(['check', '--project', P_('nowhere')]), main([])]
        said = buf.getvalue()
        t(codes == [1, 0, 1, 2, 0, 1, 2, 2] and 'make a working copy before extraction' in said and 'clips.json' in said and 'no regular duplicated cadence' in said and 'every clip can be extracted' in said
          and 'a seq clip reads a 1920x1080 source' in said,
          'exit codes: probe of a clip that needs a copy 1, normalise 0, a refusal 1, bad usage 2, a clean check 0, a seq clip on a small source 1 (%s)' % codes)
        inside, held, buf = P_('same', 'copies', 'acme-generik'), sorted(os.listdir(sm)), io.StringIO()      # a mistyped --project that lies inside a film's folder
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(buf):
            wrong = [main(['check', '--project', inside]),
                     main(['normalise', press, '--project', inside, '--size', '320x180', '--out', P_('same', 'footage', 'work', 'wrong.mp4')])]
        t(wrong == [2, 2] and buf.getvalue().count('is not a folder (--project DIR)') == 2 and sorted(os.listdir(sm)) == held and state() == before,
          'a --project that is not a folder is refused (exit 2) and nothing is written: the film around a mistyped path is not taken for it')
        with open(P_('chk', 'footage', 'work', 'room.mp4'), 'ab') as fh:
            fh.write(b'\0')
        t(any('changed after' in x for x in check(pc, S)['findings']) and read_sidecar(P_('chk', 'footage', 'work', 'room.mp4')) is not None and read_sidecar(sdr) is None,
          'check: a working copy that changed after it was made is a finding; a clip with no record is not taken for a working copy')
    finally:
        shutil.rmtree(td, ignore_errors=True)
    print('ingest selftest %s' % ('PASS' if ok else 'FAIL'))
    return 0 if ok else 1


# ----------------------------------------------------------------------------------------------- CLI
def _print_probe(P):
    F = P['facts']
    print('ingest probe  %s' % P['file'])
    print('  picture   %dx%d shown (%dx%d stored, rotation %d, pixel shape %.3f), %s %d-bit, %s' % (
        F['shown'][0], F['shown'][1], F['width'], F['height'], F['rotation'], F['sar'], F['pix_fmt'], F['bits'], 'interlaced' if F['interlaced'] else 'progressive'))
    print('  rate      %s frames a second (nominal %s, average %s), %s%s' % (
        _fps_text(F['fps'] or 0), _fps_text(F['nominal_fps']), _fps_text(F['average_fps']), 'variable' if F['vfr'] else 'constant',
        (', %s unique' % _fps_text(F.get('unique_fps', 0))) if (F.get('cadence') or {}).get('period') else ''))
    print('  colour    primaries %s, transfer %s, matrix %s, range %s%s' % (F['primaries'] or 'unstated', F['transfer'] or 'unstated', F['matrix'] or 'unstated',
                                                                              F['range'] or 'unstated', (' -> ' + F['hdr']) if F['hdr'] else ''))
    order = {'refuse': 0, 'fix': 1, 'note': 2}
    for f in sorted(P['findings'], key=lambda x: order[x['level']]):
        print('  %-6s    %s%s' % (f['level'], f['text'], ('\n            ' + f['fix']) if f['fix'] else ''))
    need = needs_copy(P)
    refused = [f['id'] for f in P['findings'] if f['level'] == 'refuse']
    print('  result    %s' % ('this tool cannot convert it (%s)' % ', '.join(refused) if refused else
                              'make a working copy before extraction (%s)' % ', '.join(need) if need else 'extraction can read this clip as it is'))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--selftest', action='store_true')
    sub = ap.add_subparsers(dest='cmd')
    p = sub.add_parser('probe'); p.add_argument('clip'); p.add_argument('--frames', type=int, default=600); p.add_argument('--json', action='store_true')
    n = sub.add_parser('normalise', aliases=['normalize']); n.add_argument('clip'); n.add_argument('--out'); n.add_argument('--project')
    n.add_argument('--size', default='%dx%d' % FILM_SIZE); n.add_argument('--fps', type=int, default=FILM_FPS); n.add_argument('--fit', default='cover', choices=('cover', 'contain'))
    n.add_argument('--crop'); n.add_argument('--from', dest='t_from', type=float); n.add_argument('--to', dest='t_to', type=float)
    n.add_argument('--cadence', default='nearest', choices=CADENCES); n.add_argument('--rolloff', default='soft', choices=sorted(ROLLOFF))
    n.add_argument('--product', action='store_true'); n.add_argument('--no-ledger', action='store_true'); n.add_argument('--force', action='store_true')
    n.add_argument('--frames', type=int, default=600); n.add_argument('--json', action='store_true')
    v = sub.add_parser('preview'); v.add_argument('clip'); v.add_argument('--t', type=float); v.add_argument('--out')
    s = sub.add_parser('still'); s.add_argument('image'); s.add_argument('--out')
    c = sub.add_parser('check'); c.add_argument('--project'); c.add_argument('--json', action='store_true')
    ns = ap.parse_args(argv)
    if ns.selftest:
        return selftest()
    if not ns.cmd:
        ap.print_help(); return 2
    if getattr(ns, 'project', None) and not os.path.isdir(ns.project):      # a mistyped path is never looked up in the folders above it: that would be another film
        print('ingest.py %s: %s is not a folder (--project DIR)' % (ns.cmd, ns.project), file=sys.stderr); return 2
    try:
        if ns.cmd == 'probe':
            P = probe(ns.clip, ns.frames)
            if ns.json:
                print(json.dumps(P, indent=1))
            else:
                _print_probe(P)
            return 1 if needs_copy(P) else 0
        if ns.cmd in ('normalise', 'normalize'):
            m = re.match(r'^(\d+)x(\d+)$', ns.size)
            if not m:
                print('ingest.py normalise: --size is WIDTHxHEIGHT, for example 1920x1080', file=sys.stderr); return 2
            crop = None
            if ns.crop:
                crop = [int(x) for x in ns.crop.split(',')] if re.match(r'^\d+,\d+,\d+,\d+$', ns.crop) else None
                if crop is None:
                    print('ingest.py normalise: --crop is x,y,w,h in displayed pixels', file=sys.stderr); return 2
            rec = normalise(ns.clip, ns.out, find_project(ns.project), (int(m.group(1)), int(m.group(2))), ns.fps, ns.fit, crop, ns.t_from, ns.t_to, ns.cadence, ns.rolloff,
                            True if ns.product else None, not ns.no_ledger, ns.force, ns.frames, say=(lambda t: None) if ns.json else print)
            if ns.json:
                print(json.dumps(rec, indent=1)); return 0
            cp = rec['copy']
            print('ingest normalise  %s -> %s' % (rec['source']['path'], cp['path']))
            print('  found     %s' % (', '.join(rec['source']['findings']) or 'nothing that needs a copy'))
            for t in rec['notes']:
                print('  note      %s' % t)
            if rec.get('table'):
                print('  colour    %s to SDR by a %d-point table%s' % (rec['table']['transfer'], rec['table']['size'], (', roll-off ' + rec['table']['rolloff']) if rec['table']['rolloff'] else ''))
            print('  copy      %dx%d, %d frames at %d a second (%.3f s), BT.709 limited range, sha256 %s' % (cp['size'][0], cp['size'][1], cp['frames'], cp['fps'], cp['duration'], cp['sha256'][:16]))
            print('  record    %s' % sidecar_path(cp['path']))
            if rec.get('ledger'):
                print('  ledger    %s' % rec['ledger']['detail'])
            print('  clips.json  %s' % json.dumps(rec['clip']))
            return 0
        if ns.cmd == 'preview':
            out, labels = preview(ns.clip, ns.t, ns.out)
            print(('wrote %s  (%s)' % (out, ' | '.join(labels))) if out else labels)
            return 0
        if ns.cmd == 'still':
            out, notes = still(ns.image, ns.out)
            print('ingest still  %s -> %s' % (ns.image, out))
            for t in notes:
                print('  %s' % t)
            print('  a photograph needs a licence on record like any other image: python tools/ledger.py add %s --kind image --licence "..."' % out.replace('\\', '/'))
            return 0
        if ns.cmd == 'check':
            project = find_project(ns.project)
            if not project or not os.path.exists(os.path.join(project, 'film.json')):
                print('ingest.py check: no film.json found%s' % ((' in ' + ns.project) if ns.project else ' (run it in a film project, or give --project)'), file=sys.stderr); return 2
            rep = check(project)
            if ns.json:
                print(json.dumps(rep, indent=1))
            else:
                print('ingest check  %d clip%s, %d source%s' % (rep['clips'], '' if rep['clips'] == 1 else 's', rep['sources'], '' if rep['sources'] == 1 else 's'))
                for t in rep['findings']:
                    print('  FINDING  ' + t)
                for t in rep['notes']:
                    print('  note     ' + t)
                print('  result   %s' % ('%d finding%s: extraction would get these wrong' % (len(rep['findings']), '' if len(rep['findings']) == 1 else 's') if rep['findings'] else 'every clip can be extracted'))
            return 1 if rep['findings'] else 0
    except Refused as e:
        print('ingest.py %s: %s' % (ns.cmd, e), file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError) as e:        # ValueError: a clips.json or a record that is not valid JSON
        print('ingest.py %s: %s' % (ns.cmd, e), file=sys.stderr)
        return 1
    return 2


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())
