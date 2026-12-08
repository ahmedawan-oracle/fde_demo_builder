# -*- coding: utf-8 -*-
"""doctor.py — environment pre-flight for the film pipeline. One command that says what will break before the
first ten-minute render does.

    python tools/doctor.py [--project .] [--fast] [--offline] [--json]
    python tools/doctor.py --selftest

  human mode   prints ok / WARN / FAIL per check with a one-line hint, exits 1 on any FAIL
  --json       {ok, platform, checks:[{name, ok, level, detail, hint}]} — ALWAYS exits 0 (gate on payload.ok);
               the home directory is redacted to ~ and nothing secret is ever printed
  --fast       the render subset only (ffmpeg, node + puppeteer, Chrome launch) — build_film.py runs this
  --offline    skip the edge-tts voice-list probe (it needs the network)
  --selftest   the v5.3 rows on a throwaway project, with ffmpeg's answers canned and the helper tools replaced by
               stand-ins: starts no program and needs no network (the rows that launch Chrome are not run)

Checks (minimum versions are the ones the render path has been verified on):
  python >= 3.10; pillow, numpy, scipy, edge_tts importable (faster_whisper and sklearn optional)
  ffmpeg / ffprobe found AND start (`-version` with a 5 s timeout — a binary that exists but cannot start is
    'cannot start'); major >= 6; libx264 + aac encoders; filters loudnorm, sidechaincompress, alimiter,
    acrossover, lut3d, psnr, colorspace, setparams (FFMPEG_PATH / FFPROBE_PATH env overrides are honoured; a
    configured path that does not exist is a FAIL). v5.3: the build the encode numbers were measured on is named
    (tools/colour.py; another major version is a WARN), and the filters camera footage needs (bwdif, framerate,
    waveform, vectorscope, histogram, xstack: tools/ingest.py and `grade.py scopes`) are a WARN when missing
  node >= 18; `require('puppeteer')` resolved from the project dir upward (and NODE_PATH) — prints where;
    gsap / three / d3-delaunay must exist in the project's own node_modules because the browser loads relative files
  Chrome: PUPPETEER_EXECUTABLE_PATH -> puppeteer.executablePath() -> Program Files (the same order as
    render_frames.js), then a `--version` launch probe (5 s); Windows exit 3221225595 / 0xC0000409 means
    STATUS_STACK_BUFFER_OVERRUN -> point PUPPETEER_EXECUTABLE_PATH at the system Chrome
  edge-tts: `python -m edge_tts --list-voices` (10 s, warn-only: offline is not a build failure)
  voice check (v5.3): only for a project whose qa.json has a "voice_check" block: the speech recogniser is installed
    and a local model folder is set (warn-only; a model is never downloaded). A tiny or a base model is named as
    one that lists what it hears and does not fail voice heard, unless "trust_model" is set; voice sync is judged
    with any model
  fonts: credit.py's FONT_CANDIDATES present; every font-family the scene uses is declared or on this machine
  disk >= 2048 MB free at project/out and at %TEMP% (< 1024 MB is a FAIL, < 2048 MB a WARN)
  disk budget: what this film's next build writes against the free space (tools/clean.py --estimate); FAIL when short, with what clean.py can free
  memory >= 2048 MB available
  project path: UNC (\\\\server\\share) -> WARN (Chrome may not launch from a network share); OneDrive-synced
    -> WARN (sync can lock part files mid-render)
  recording.mp4 present -> ffprobe decodable, 1920x1080 recommended
  footage sources (v5.3): only for a project with a working copy made by tools/ingest.py (a <copy>.ingest.json beside
    a source of clips.json): `ingest.py check` reads every source from its container (warn-only)
"""
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile

HOME = os.path.expanduser('~')
HERE = os.path.dirname(os.path.abspath(__file__))
FILM_DIR = os.path.dirname(HERE)
MIN_FREE_FAIL_MB, MIN_FREE_WARN_MB, MIN_MEM_MB = 1024, 2048, 2048
TOOL_TIMEOUT = 5
REQUIRED_FILTERS = ['loudnorm', 'sidechaincompress', 'alimiter', 'acrossover', 'lut3d', 'psnr', 'colorspace', 'setparams']
BROLL_FILTERS = ['bwdif', 'framerate', 'setparams', 'waveform', 'vectorscope', 'histogram', 'xstack']      # camera footage only: a warning when one is missing
CHROME_CANDIDATES = ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
                     '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium-browser', '/usr/bin/chromium']
WINDOWS_CRASH = ('3221225595', '0xC0000409', 'STATUS_STACK_BUFFER_OVERRUN')


def redact(s):
    return str(s).replace(HOME, '~').replace(HOME.replace('\\', '/'), '~') if s else s


def _run(cmd, timeout=TOOL_TIMEOUT, **kw):
    """subprocess with a list (never a shell), returning (code, stdout+stderr) or (None, reason)."""
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, **kw)
        return r.returncode, (r.stdout or '') + (r.stderr or '')
    except FileNotFoundError:
        return None, 'not found'
    except subprocess.TimeoutExpired:
        return None, 'cannot start (timeout %ds)' % timeout
    except OSError as e:
        return None, 'cannot start (%s)' % type(e).__name__


class Doctor(object):
    def __init__(self, project=None, offline=False):
        self.project = os.path.abspath(project or os.getcwd())
        self.offline = offline
        self.checks = []

    def add(self, name, ok, detail='', hint='', level=None):
        level = level or ('ok' if ok else 'fail')
        self.checks.append({'name': name, 'ok': bool(ok) or level == 'warn', 'level': level, 'detail': redact(detail), 'hint': hint})

    # ---- python
    def python(self):
        v = sys.version_info
        self.add('python', v >= (3, 10), '%d.%d.%d' % v[:3], 'install Python 3.10 or newer')
        # scipy is a hard import of audio/sfx_synth.py, tools/cursor_track.py and tools/idle_detect.py (soft in fx_chain / leak_gate / brand_kit)
        for mod, pip, req in (('PIL', 'pillow', True), ('numpy', 'numpy', True), ('scipy', 'scipy', True), ('edge_tts', 'edge-tts', True),
                              ('faster_whisper', 'faster-whisper', False), ('sklearn', 'scikit-learn', False)):
            try:
                m = __import__(mod)
                self.add('pip ' + pip, True, getattr(m, '__version__', 'ok'))
            except Exception as e:
                self.add('pip ' + pip, not req, 'missing (%s)' % type(e).__name__, 'pip install %s' % pip, level=None if req else 'warn')

    # ---- ffmpeg
    def ffmpeg(self):
        for tool, env in (('ffmpeg', 'FFMPEG_PATH'), ('ffprobe', 'FFPROBE_PATH')):
            exe = os.environ.get(env) or tool
            if os.environ.get(env) and not os.path.exists(os.environ[env]):
                self.add(tool, False, '%s points to a missing file' % env, 'fix or unset %s' % env); continue
            code, out = _run([exe, '-version'])
            if code is None:
                self.add(tool, False, out, 'install ffmpeg >= 6 and put it on PATH (or set %s)' % env); continue
            m = re.search(r'version\s+(?:n)?(\d+)(?:\.(\d+))?', out)
            major = int(m.group(1)) if m else 0
            self.add(tool, major >= 6, 'v%s' % (m.group(0).split()[-1] if m else '?') + (' at ' + shutil.which(exe) if shutil.which(exe) else ''),
                     'ffmpeg >= 6 is needed for linear loudnorm + sidechaincompress')
            if tool == 'ffmpeg' and major:
                code, enc = _run([exe, '-hide_banner', '-encoders'], timeout=15)
                have = {e for e in ('libx264', 'aac') if re.search(r'\s%s\s' % e, enc or '')}
                self.add('ffmpeg encoders', have == {'libx264', 'aac'}, ', '.join(sorted(have)) or 'none', 'use a full ffmpeg build (libx264 + aac)')
                code, flt = _run([exe, '-hide_banner', '-filters'], timeout=15)
                missing = [f for f in REQUIRED_FILTERS if not re.search(r'\s%s\s' % f, flt or '')]
                self.add('ffmpeg filters', not missing, 'missing: ' + ', '.join(missing) if missing else ', '.join(REQUIRED_FILTERS),
                         'a full ffmpeg build ships every filter the mix/master/QA use')
                extra = [f for f in BROLL_FILTERS if not re.search(r'\s%s\s' % f, flt or '')]
                self.add('ffmpeg b-roll filters', not extra, ('missing: ' + ', '.join(extra)) if extra else ', '.join(BROLL_FILTERS),
                         'tools/ingest.py (deinterlace, blend, colour tags) and `grade.py scopes` need them; a film with no camera footage does not',
                         level='warn' if extra else None)
                if os.path.exists(os.path.join(HERE, 'colour.py')):      # the build the encode numbers were measured on (tools/colour.py)
                    if sys.path[:1] != [HERE]:
                        sys.path.insert(0, HERE)                         # this folder first: the module named colour must be tools/colour.py
                    import colour as COL
                    if hasattr(COL, 'build_note'):                       # (a module of that name loaded earlier by another program is not the helper)
                        same, note = COL.build_note()
                        self.add('ffmpeg build', True, note, 'run python gates/colour_gate.py --selftest once on this build', level='ok' if same else 'warn')

    # ---- node / puppeteer / chrome
    def node(self):
        code, out = _run(['node', '--version'])
        if code is None:
            self.add('node', False, out, 'install Node 18+ (https://nodejs.org)'); return None
        major = int(re.sub(r'\D', '', out.split('.')[0]) or 0)
        self.add('node', major >= 18, out.strip(), 'Node 18 or newer')
        probe = ("(async()=>{try{const p=require.resolve('puppeteer');const pp=require('puppeteer');let ex='';"
                 "try{ex=await pp.executablePath()}catch(e){ex=''}console.log(JSON.stringify({p,ex}))}"
                 "catch(e){console.log(JSON.stringify({err:e.message.split('\\n')[0]}))}})()")
        code, out = _run(['node', '-e', probe], timeout=20, cwd=self.project)
        try:
            info = json.loads(out.strip().splitlines()[-1])
        except Exception:
            info = {'err': out.strip()[:120]}
        if info.get('err'):
            self.add('puppeteer', False, info['err'][:120], 'cd into the film project and run npm install --prefix . puppeteer'); return None
        self.add('puppeteer', True, 'resolved from ' + info['p'])
        # Browser scenes use ../node_modules/<package> from scenes/film.html. Node's normal upward resolution can pass
        # while that file: URL still 404s, so require the project's physical node_modules here.
        probe = ("const p=require('path'),r={};for(const m of ['gsap','three','d3-delaunay']){try{r[m]=require.resolve(p.resolve('node_modules',m))}catch(e){r[m]=''}}console.log(JSON.stringify(r))")
        code, out = _run(['node', '-e', probe], timeout=20, cwd=self.project)
        try:
            libs = json.loads(out.strip().splitlines()[-1])
        except Exception:
            libs = {}
        missing = [m for m in ('gsap', 'three', 'd3-delaunay') if not libs.get(m)]
        self.add('node libs', not missing, ('all of gsap, three, d3-delaunay resolve' if not missing else 'missing: ' + ', '.join(missing)),
                 'cd into the film project and run npm install --prefix . gsap three d3-delaunay (parent/hoisted modules are not visible to file: scenes)' if missing else '')
        return info.get('ex') or ''

    def chrome(self, bundled):
        path = os.environ.get('PUPPETEER_EXECUTABLE_PATH')
        source = 'PUPPETEER_EXECUTABLE_PATH'
        if path and not os.path.exists(path):
            self.add('chrome', False, 'PUPPETEER_EXECUTABLE_PATH points to a missing file', 'fix or unset it'); return
        if not path and bundled and os.path.exists(bundled):
            path, source = bundled, 'puppeteer bundled browser'
        if not path:
            path = next((c for c in CHROME_CANDIDATES if os.path.exists(c)), None); source = 'system install'
        if not path:
            self.add('chrome', False, 'no Chrome found', 'npx puppeteer browsers install chrome, or install Google Chrome, or set PUPPETEER_EXECUTABLE_PATH'); return
        # On Windows `chrome.exe --version` detaches and prints nothing, so the launch probe goes through puppeteer
        # exactly like render_frames.js does: launch headless, read browser.version(), close.
        # The launch uses the render's own GL path (software rasteriser unless RENDER_GL=hardware) and reports the
        # WebGL2 renderer string, so a film that uses lib/shaders.js or lib/title3d.js knows before the render
        # whether its frames will match the canary and other machines.
        gl_flags = "[]" if os.environ.get('RENDER_GL') == 'hardware' else "['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--disable-gpu']"
        probe = ("const pp=require('puppeteer');(async()=>{const b=await pp.launch({headless:'new',executablePath:process.argv[1],"
                 "args:['--no-sandbox'].concat(" + gl_flags + ")});const v=await b.version();const p=await b.newPage();"
                 "const gl=await p.evaluate(()=>{const g=document.createElement('canvas').getContext('webgl2');if(!g)return 'no webgl2';"
                 "const d=g.getExtension('WEBGL_debug_renderer_info');return d?g.getParameter(d.UNMASKED_RENDERER_WEBGL):'webgl2'}).catch(()=>'probe failed');"
                 "await b.close();console.log(JSON.stringify({v,gl}))})()"
                 ".catch(e=>{console.error(String(e&&e.message||e).split('\\n')[0]);process.exit(4)})")
        code, out = _run(['node', '-e', probe, path], timeout=TOOL_TIMEOUT * 6, cwd=self.project)
        if code is None or code != 0:
            hint = 'set PUPPETEER_EXECUTABLE_PATH to the system Chrome (chrome-headless-shell crashed with STATUS_STACK_BUFFER_OVERRUN)' \
                if any(w in str(out) for w in WINDOWS_CRASH) else 'the browser exists but cannot start headless; reinstall it or point PUPPETEER_EXECUTABLE_PATH elsewhere'
            self.add('chrome', False, '%s (%s) exit %s %s' % (path, source, code, str(out).strip()[:100]), hint); return
        try:
            info = json.loads(out.strip().splitlines()[-1])
        except Exception:
            info = {'v': out.strip().splitlines()[-1] if out.strip() else '?', 'gl': '?'}
        self.add('chrome', True, '%s launches (%s: %s)' % (info.get('v', '?'), source, path))
        gl = str(info.get('gl', '?'))
        soft = 'swiftshader' in gl.lower()
        self.add('webgl', gl != 'no webgl2', gl[:110] + (' [software — frames machine-independent]' if soft else ' [hardware GL — frames differ between machines; RENDER_GL=hardware]'),
                 'WebGL2 unavailable: lib/shaders.js, lib/title3d.js and lib/world3d.js scenes cannot render; check the Chrome build / flags' if gl == 'no webgl2' else '')

    # ---- edge-tts
    def edge_tts(self):
        if self.offline:
            self.add('edge-tts', True, 'skipped (--offline)', level='warn'); return
        code, out = _run([sys.executable, '-m', 'edge_tts', '--list-voices'], timeout=15)
        if code == 0 and 'Neural' in out:
            self.add('edge-tts', True, '%d voices reachable' % len(re.findall(r'Neural', out)))
        else:
            self.add('edge-tts', True, 'voice list unavailable (offline?) %s' % str(out).strip()[:60], 'narration needs the network; cached vo/*.mp3 still build', level='warn')

    # ---- voice check (v5.3): the recogniser and its local model, only for a project that switched the rows on
    def voice_check(self):
        try:
            with open(os.path.join(self.project, 'qa.json'), encoding='utf-8-sig') as fh:
                qa = json.load(fh)
        except (OSError, ValueError):
            return
        block = qa.get('voice_check') if isinstance(qa, dict) else None
        gates = next((d for d in (os.path.join(self.project, 'gates'), os.path.join(FILM_DIR, 'gates'))
                      if os.path.exists(os.path.join(d, 'voice_gate.py'))), None)
        if not isinstance(block, dict) or gates is None:
            return
        if gates not in sys.path:
            sys.path.insert(0, gates)
        try:
            import voice_gate as VG
            cfg = dict(VG.DEFAULTS); cfg.update(block)
            folder, label, _configured = VG.model_dir(cfg, self.project)
            if not VG.have_engine():
                self.add('voice check', True, 'the speech-recognition package (faster-whisper) is not installed',
                         'pip install faster-whisper; until then the rows voice heard and voice sync pass with warn: not run', level='warn')
            elif folder is None:
                self.add('voice check', True, label, 'set FDE_WHISPER_MODEL_PATH or qa.json voice_check.model to a local model folder (the small size or larger is '
                         'recommended); a model is never downloaded', level='warn')
            else:
                # a tiny or a base model lists what it hears and does not fail voice heard (gates/voice_gate.py decides): say so
                # here, so that the author does not learn it from the QA row after a build. voice sync is judged with any model
                size = VG.model_size(folder, label)[0] if hasattr(VG, 'model_size') else None
                if size is not None and hasattr(VG, 'decides') and not VG.decides(size, cfg):
                    self.add('voice check', True, 'recogniser installed, model %s: a %s model lists what it hears and does not fail voice heard; '
                             'voice sync is judged with any model' % (label, size),
                             'a model of the small size or larger decides voice heard; qa.json voice_check "trust_model": true lets this one fail it', level='warn')
                else:
                    self.add('voice check', True, 'recogniser installed, model %s' % label)
        except Exception as e:
            self.add('voice check', True, 'could not be checked (%s)' % type(e).__name__, level='warn')

    # ---- fonts
    def fonts(self):
        try:
            sys.path.insert(0, os.path.dirname(FILM_DIR)); sys.path.insert(0, self.project)
            import credit as CR
            present = [f for f in CR.FONT_CANDIDATES if os.path.exists(f)]
            self.add('credit font', bool(present), present[0] if present else 'none of FONT_CANDIDATES present', 'credit.py falls back to PIL default (ugly); install Segoe UI / Arial / DejaVu Sans')
        except Exception as e:
            self.add('credit font', True, 'credit.py not importable here (%s)' % type(e).__name__, level='warn')
        scene = os.path.join(self.project, 'scenes', 'film.html')
        if not os.path.exists(scene):
            return
        try:
            sys.path.insert(0, HERE)
            import fonts_localize as FL
            info = FL.scan_scene(open(scene, encoding='utf-8').read())
            unresolved, system = [], []
            for stack in info['stacks']:
                for fam in stack:
                    if fam.lower() in info['declared']:
                        continue
                    (system if FL.locate_family(fam) else unresolved).append(fam)
            unresolved, system = sorted(set(unresolved)), sorted(set(system))
            if unresolved:
                self.add('scene fonts', True, 'not on this machine: ' + ', '.join(unresolved), 'put the font you see first in the stack, or tools/fonts_localize.py', level='warn')
            elif system:
                self.add('scene fonts', True, 'OS fonts (not localized): ' + ', '.join(system), 'python tools/fonts_localize.py scenes/film.html for cross-machine reproducibility', level='warn')
            else:
                self.add('scene fonts', True, 'every family declared via @font-face')
        except Exception as e:
            self.add('scene fonts', True, 'font scan skipped (%s)' % type(e).__name__, level='warn')

    # ---- disk / memory / paths
    def disk(self):
        for label, p in (('disk project/out', os.path.join(self.project, 'out')), ('disk temp', tempfile.gettempdir())):
            q = p
            while not os.path.exists(q) and os.path.dirname(q) != q:
                q = os.path.dirname(q)
            try:
                free_mb = shutil.disk_usage(q).free // (1024 * 1024)
            except OSError as e:
                self.add(label, False, 'cannot stat %s (%s)' % (p, type(e).__name__)); continue
            level = 'fail' if free_mb < MIN_FREE_FAIL_MB else ('warn' if free_mb < MIN_FREE_WARN_MB else 'ok')
            self.add(label, level != 'fail', '%d MB free at %s' % (free_mb, q),
                     'a 3-worker render + wavs needs ~2 GB headroom; python tools/clean.py lists what this project can give back (a dry run)', level=level)

    def budget(self):
        """v5.3: what this film's next build writes, against the free space (tools/clean.py --estimate)."""
        if not os.path.exists(os.path.join(HERE, 'clean.py')) or not os.path.exists(os.path.join(self.project, 'film.json')):
            return
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import clean as CL
            E = CL.estimate(self.project)
        except Exception as e:
            self.add('disk budget', True, 'not estimated (%s)' % type(e).__name__, level='warn'); return
        self.add('disk budget', E['level'] != 'fail', E['summary'], E.get('hint') or 'python tools/clean.py lists what this project can give back (a dry run)', level=E['level'])

    def memory(self):
        avail = None
        try:
            if sys.platform.startswith('win'):
                import ctypes
                class MS(ctypes.Structure):
                    _fields_ = [('dwLength', ctypes.c_ulong), ('dwMemoryLoad', ctypes.c_ulong), ('ullTotalPhys', ctypes.c_ulonglong), ('ullAvailPhys', ctypes.c_ulonglong),
                                ('ullTotalPageFile', ctypes.c_ulonglong), ('ullAvailPageFile', ctypes.c_ulonglong), ('ullTotalVirtual', ctypes.c_ulonglong),
                                ('ullAvailVirtual', ctypes.c_ulonglong), ('ullAvailExtendedVirtual', ctypes.c_ulonglong)]
                ms = MS(); ms.dwLength = ctypes.sizeof(MS)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms)):
                    avail = ms.ullAvailPhys // (1024 * 1024)
            elif os.path.exists('/proc/meminfo'):
                m = re.search(r'MemAvailable:\s+(\d+)', open('/proc/meminfo').read())
                avail = int(m.group(1)) // 1024 if m else None
            else:
                code, out = _run(['sysctl', '-n', 'hw.memsize'])
                avail = int(out.strip()) // (1024 * 1024) if code == 0 else None
        except Exception:
            avail = None
        if avail is None:
            self.add('memory', True, 'could not measure', level='warn')
        else:
            self.add('memory', avail >= MIN_MEM_MB, '%d MB available' % avail, 'close other apps or render with "workers": 1 in film.json')

    def paths(self):
        p = self.project.replace('/', '\\') if sys.platform.startswith('win') else self.project
        if p.startswith('\\\\'):
            self.add('project path', True, 'UNC path', 'Chrome may not launch from a network share; copy the project to a local disk', level='warn')
        elif re.search(r'onedrive|dropbox|google drive|icloud', self.project, re.I):
            self.add('project path', True, 'inside a synced folder', 'sync clients lock part files mid-render; pause sync or move the project', level='warn')
        else:
            self.add('project path', True, 'local disk')
        rec = os.path.join(self.project, 'recording.mp4')
        if os.path.exists(rec):
            code, out = _run([os.environ.get('FFPROBE_PATH') or 'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=width,height,codec_name', '-of', 'json', rec], timeout=15)
            try:
                s = json.loads(out)['streams'][0]
            except Exception:
                s = None
            if code == 0 and s:
                wh = '%sx%s' % (s.get('width'), s.get('height'))
                self.add('recording.mp4', True, '%s %s' % (wh, s.get('codec_name', '')), '1920x1080 is the expected capture size' if wh != '1920x1080' else '', level='ok' if wh == '1920x1080' else 'warn')
            else:
                self.add('recording.mp4', False, 'not decodable: ' + str(out).strip()[:80], 're-export the capture as H.264 MP4')
        self.footage()

    def footage(self):
        """v5.3: `ingest.py check` on a project that has a working copy made by tools/ingest.py (a <copy>.ingest.json beside
        a source of clips.json). A project with no such record is not read: it behaves as on 5.2.6. Warn-only."""
        try:
            with open(os.path.join(self.project, 'clips.json'), encoding='utf-8-sig') as fh:
                clips = json.load(fh)
        except (OSError, ValueError):
            return
        files = {str(c['file']) for c in (clips if isinstance(clips, list) else []) if isinstance(c, dict) and isinstance(c.get('file'), str) and c['file'].strip()}
        if not any(os.path.exists(os.path.splitext(f if os.path.isabs(f) else os.path.join(self.project, f))[0] + '.ingest.json') for f in files):
            return
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import ingest as IG                         # tools/ingest.py, beside this file
            rep = IG.check(self.project)
            n = len(rep['findings'])
            self.add('footage sources', True, ('%d finding%s: %s' % (n, '' if n == 1 else 's', rep['findings'][0][:120])) if n else '%d clips read their sources' % rep['clips'],
                     'python tools/ingest.py check lists them; python tools/ingest.py normalise <clip> makes the working copy' if n else '', level='warn' if n else 'ok')
        except Exception as e:
            self.add('footage sources', True, 'not checked (%s)' % type(e).__name__, level='warn')

    def run(self, fast=False):
        if fast:
            self.ffmpeg(); bundled = self.node(); self.chrome(bundled)
        else:
            self.python(); self.ffmpeg(); bundled = self.node(); self.chrome(bundled); self.edge_tts(); self.voice_check(); self.fonts()
            self.disk(); self.budget(); self.memory(); self.paths()
        ok = all(c['level'] != 'fail' for c in self.checks)
        return {'ok': ok, 'platform': '%s %s / python %s' % (platform.system(), platform.release(), platform.python_version()),
                'project': redact(self.project), 'checks': self.checks}


def selftest():
    """The v5.3 rows on a throwaway project. ffmpeg's answers are canned and the helper tools (colour, clean, ingest,
    the voice gate) are stand-ins, so the test starts no program and needs no network. The rows that launch Chrome
    or ask the voice service are not run."""
    import types
    state = {'ok': True}

    def t(cond, msg, got=None):
        state['ok'] = state['ok'] and bool(cond)
        print('  %s  %s%s' % ('PASS' if cond else 'FAIL', msg, '' if cond or got is None else '  [%r]' % (got,)))

    def row(d, name):
        return next((c for c in d.checks if c['name'] == name), None)

    def put(rel, text):
        p = os.path.join(tmp, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, 'w', encoding='utf-8') as fh:
            fh.write(text)

    names = ('colour', 'clean', 'ingest', 'voice_gate')
    saved = {'run': globals()['_run'], 'path': list(sys.path), 'mods': {n: sys.modules.get(n) for n in names},
             'env': {k: os.environ.pop(k, None) for k in ('FFMPEG_PATH', 'FFPROBE_PATH')}}
    tmp = tempfile.mkdtemp(prefix='doctor_selftest_')
    try:
        # ---- ffmpeg: a filter every film needs fails, a filter only camera footage needs warns, the build is named
        def canned(missing):
            flt = ''.join(' T.. %-18s V->V       stand-in\n' % f for f in sorted(set(REQUIRED_FILTERS + BROLL_FILTERS)) if f not in missing)

            def run(cmd, timeout=TOOL_TIMEOUT, **kw):
                if '-version' in cmd:
                    return 0, '%s version 8.1.1 Copyright (c) the FFmpeg developers' % os.path.basename(str(cmd[0]))
                if '-encoders' in cmd:
                    return 0, ' V....D libx264              H.264\n A....D aac                  AAC\n'
                return (0, flt) if '-filters' in cmd else (None, 'not found')
            return run

        def ffmpeg_rows(missing=(), helper=True):
            globals()['_run'] = canned(missing)
            sys.modules['colour'] = (types.SimpleNamespace(build_note=lambda: (True, 'ffmpeg 8.1.1; the encode numbers were measured on 8.1.1'))
                                     if helper else types.SimpleNamespace())
            d = Doctor(project=tmp)
            d.ffmpeg()
            return d

        have_col = os.path.exists(os.path.join(HERE, 'colour.py'))
        sys.path.insert(0, tmp)                                  # something else in front, as another tool leaves the path
        d = ffmpeg_rows()
        t(all(c['level'] == 'ok' for c in d.checks) and row(d, 'ffmpeg b-roll filters') is not None and row(d, 'ffmpeg filters') is not None,
          'ffmpeg, a full build: every row is ok, the filters camera footage needs have a row of their own', d.checks)
        if have_col:
            t(sys.path[:1] == [HERE], 'this folder is first on the path before the module named colour is taken', sys.path[:2])
            t((row(d, 'ffmpeg build') or {}).get('detail', '').startswith('ffmpeg 8.1.1'), 'ffmpeg: the build the encode numbers were measured on is named', row(d, 'ffmpeg build'))
            d = ffmpeg_rows(helper=False)
            t(row(d, 'ffmpeg build') is None and row(d, 'ffmpeg filters')['level'] == 'ok', 'ffmpeg: a module named colour that is not the delivery colour helper adds no row and stops nothing', d.checks)
        else:
            print('  note  tools/colour.py is not beside this file: the build row was not checked')
        d = ffmpeg_rows(missing=('bwdif', 'xstack'))
        b = row(d, 'ffmpeg b-roll filters')
        t(b['level'] == 'warn' and b['ok'] and b['detail'] == 'missing: bwdif, xstack' and all(c['level'] != 'fail' for c in d.checks),
          'ffmpeg, a build without two filters camera footage needs: a warning that names them, and no failure', b)
        d = ffmpeg_rows(missing=('colorspace',))
        f = row(d, 'ffmpeg filters')
        t(f['level'] == 'fail' and not f['ok'] and 'colorspace' in f['detail'] and row(d, 'ffmpeg b-roll filters')['level'] == 'ok',
          'ffmpeg, a build without the colorspace filter: a failure, because the first encode needs it', f)

        # ---- voice check: only for a project that switched the rows on, and never a failure
        d = Doctor(project=tmp)
        d.voice_check()
        put('qa.json', '{"legible": {}}')
        d.voice_check()
        t(not d.checks, 'voice check: a project without qa.json, or without a voice_check block, gets no row', d.checks)
        put('qa.json', '{"voice_check": {}}')
        put('gates/voice_gate.py', 'import json, os\nDEFAULTS = {"model": ""}\n\n\n'
            'def _state():\n    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json"), encoding="utf-8") as fh:\n        return json.load(fh)\n\n\n'
            'def have_engine():\n    return _state()["engine"]\n\n\n'
            'def model_dir(cfg, project):\n    s = _state()\n    if s.get("broken"):\n        raise RuntimeError("stand-in")\n    return s["folder"], s["label"], False\n\n\n'
            'def model_size(path, label=""):\n    return next((w for w in ("tiny", "base", "small", "medium", "large") if w in label), None), "its folder\'s name"\n\n\n'
            'def decides(size, cfg):\n    return bool(cfg.get("trust_model")) or size not in ("tiny", "base")\n')
        sys.modules.pop('voice_gate', None)

        def voice(**s):
            put('gates/state.json', json.dumps(s))
            d = Doctor(project=tmp)
            d.voice_check()
            return d.checks

        c = voice(engine=False, folder=None, label='')
        t(len(c) == 1 and c[0]['name'] == 'voice check' and c[0]['level'] == 'warn' and c[0]['ok'] and 'is not installed' in c[0]['detail'], 'voice check: no recogniser is a warning', c)
        c = voice(engine=True, folder=None, label='no model folder is set')
        t(len(c) == 1 and c[0]['level'] == 'warn' and c[0]['detail'] == 'no model folder is set' and 'a model is never downloaded' in c[0]['hint'],
          'voice check: no local model is a warning, and the hint says a model is never downloaded', c)
        c = voice(engine=True, folder='models/small', label='small (models/small)')
        t(len(c) == 1 and c[0]['level'] == 'ok' and c[0]['detail'] == 'recogniser installed, model small (models/small)', 'voice check: the recogniser and a local model are named', c)
        c = voice(engine=True, folder='models/base', label='base')
        t(len(c) == 1 and c[0]['level'] == 'warn' and c[0]['ok'] and 'small size or larger decides voice heard' in c[0]['hint']
          and c[0]['detail'] == 'recogniser installed, model base: a base model lists what it hears and does not fail voice heard; voice sync is judged with any model',
          'voice check: a tiny or a base model is named as one that lists and does not fail voice heard; voice sync is judged with any model', c)
        put('qa.json', '{"voice_check": {"trust_model": true}}')
        c = voice(engine=True, folder='models/base', label='base')
        t(len(c) == 1 and c[0]['level'] == 'ok' and c[0]['detail'] == 'recogniser installed, model base', 'voice check: with "trust_model" a base model decides, and the row says nothing more', c)
        put('qa.json', '{"voice_check": {}}')
        c = voice(engine=True, folder='models/acme-speech', label='acme-speech')
        t(len(c) == 1 and c[0]['level'] == 'ok', 'voice check: a model whose size is not known is taken for one that decides', c)
        c = voice(engine=True, folder=None, label='', broken=True)
        t(len(c) == 1 and c[0]['level'] == 'warn' and c[0]['ok'] and c[0]['detail'] == 'could not be checked (RuntimeError)', 'voice check: a gate that cannot be asked is a warning, not a crash', c)

        # ---- disk budget: what the next build writes against the free space; a build that does not fit fails (the full doctor only)
        d = Doctor(project=tmp)
        d.budget()
        t(not d.checks, 'disk budget: a folder without film.json gets no row', d.checks)
        put('film.json', '{"name": "film"}')
        if os.path.exists(os.path.join(HERE, 'clean.py')):
            def budget(est):
                sys.modules['clean'] = types.SimpleNamespace(estimate=est)
                d = Doctor(project=tmp)
                d.budget()
                return d.checks

            def broken(p):
                raise ValueError('stand-in')

            c = budget(lambda p: {'level': 'fail', 'summary': 'the build writes 3.0 GB, 300 MB are free', 'hint': 'python tools/clean.py --delete gives back 1.2 GB'})
            t(len(c) == 1 and c[0]['name'] == 'disk budget' and c[0]['level'] == 'fail' and not c[0]['ok'] and c[0]['hint'] == 'python tools/clean.py --delete gives back 1.2 GB',
              'disk budget: a build that does not fit is a FAIL, with what clean.py can free', c)
            c = budget(lambda p: {'level': 'ok', 'summary': 'the build writes 1.1 GB, 80 GB are free', 'hint': ''})
            t(len(c) == 1 and c[0]['level'] == 'ok' and c[0]['detail'] == 'the build writes 1.1 GB, 80 GB are free' and 'python tools/clean.py lists' in c[0]['hint'], 'disk budget: a build that fits is ok', c)
            c = budget(broken)
            t(len(c) == 1 and c[0]['level'] == 'warn' and c[0]['ok'] and c[0]['detail'] == 'not estimated (ValueError)', 'disk budget: an estimate that cannot be made is a warning', c)
            sys.modules.pop('clean', None)
            d = Doctor(project=tmp)
            d.budget()
            t(len(d.checks) == 1 and d.checks[0]['name'] == 'disk budget' and d.checks[0]['level'] in ('ok', 'warn', 'fail') and d.checks[0]['detail'],
              'disk budget: with the real tools/clean.py the row carries its level and its sentence', d.checks)
        else:
            print('  note  tools/clean.py is not beside this file: the disk budget row was not checked')

        # ---- footage sources: only a project with a working copy made by tools/ingest.py is read
        d = Doctor(project=tmp)
        d.footage()
        put('clips.json', json.dumps([{'name': 'quay', 'file': 'footage/work/quay.mp4', 't0': 0, 't1': 4}]))
        d.footage()
        t(not d.checks, 'footage sources: without clips.json, or without an ingest record beside a source, nothing is read (as on 5.2.6)', d.checks)
        put('footage/work/quay.ingest.json', '{}')

        def footage(chk):
            sys.modules['ingest'] = types.SimpleNamespace(check=chk)
            d = Doctor(project=tmp)
            d.footage()
            return d.checks

        def stopped(p):
            raise RuntimeError('stand-in')

        c = footage(lambda p: {'findings': ['quay: the source is interlaced and the copy is not'], 'clips': 1})
        t(len(c) == 1 and c[0]['name'] == 'footage sources' and c[0]['level'] == 'warn' and c[0]['ok'] and c[0]['detail'].startswith('1 finding: quay: the source')
          and 'python tools/ingest.py check' in c[0]['hint'], 'footage sources: a finding of `ingest.py check` is a warning that quotes the first one', c)
        c = footage(lambda p: {'findings': [], 'clips': 1})
        t(len(c) == 1 and c[0]['level'] == 'ok' and c[0]['detail'] == '1 clips read their sources', 'footage sources: nothing found is ok', c)
        c = footage(stopped)
        t(len(c) == 1 and c[0]['level'] == 'warn' and c[0]['ok'] and c[0]['detail'] == 'not checked (RuntimeError)', 'footage sources: a check that cannot run is a warning', c)
    finally:
        globals()['_run'] = saved['run']
        sys.path[:] = saved['path']
        for n in names:
            if saved['mods'][n] is None:
                sys.modules.pop(n, None)
            else:
                sys.modules[n] = saved['mods'][n]
        for k, v in saved['env'].items():
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    print('doctor selftest %s' % ('PASS' if state['ok'] else 'FAIL'))
    return 0 if state['ok'] else 1


def main(argv):
    def opt(name, default=None):
        return argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else default
    if '--selftest' in argv:
        return selftest()
    rep = Doctor(project=opt('--project'), offline='--offline' in argv).run(fast='--fast' in argv)
    if '--json' in argv:
        print(json.dumps(rep, indent=1)); return 0            # always 0: callers gate on payload.ok
    print('doctor  %s  project %s' % (rep['platform'], rep['project']))
    for c in rep['checks']:
        tag = {'ok': 'ok  ', 'warn': 'WARN', 'fail': 'FAIL'}[c['level']]
        print('  %s  %-16s %s' % (tag, c['name'], c['detail']))
        if c['hint'] and c['level'] != 'ok':
            print('        -> ' + c['hint'])
    print('\n' + ('READY' if rep['ok'] else 'NOT READY: fix the FAIL lines above'))
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
