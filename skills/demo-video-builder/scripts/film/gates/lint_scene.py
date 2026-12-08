# -*- coding: utf-8 -*-
"""lint_scene.py — static determinism / seekability / font / media / markup scan of frame(t) scenes.

A v3 film is one HTML scene whose only input is the clock t. Anything the seek cannot drive (a CSS
transition, Date.now(), a rAF outside the preview loop, Math.random()) silently makes the multi-worker
render differ chunk to chunk and makes stills lie. This scan runs in milliseconds and refuses the
exact classes of bug that only show up after a ten-minute render.

    python gates/lint_scene.py scenes/film.html [more.html ...] [--project .] [--profile v3|v2]
                               [--strict | --strict=all] [--tweens] [--json] [--verbose] [--selftest]
    python gates/lint_scene.py --rules                        the v5.3 rules, one line each
    python gates/lint_scene.py --seek-proof [--gsap <gsap/dist/gsap.js>] [--project .]
                                                              the timeline rules proven under Node with gsap, no browser
    python gates/lint_scene.py --prove-dir [--project .]      renders three frames in a browser: does dir on <html> go black?

  exit 0  clean (or warnings only)        exit 1  errors (with --strict also warnings)        exit 2  usage

Every finding carries: code, severity (error | warning | info), file, line, message, hint. Findings are
deduplicated on (code, severity, file, line, message). Matches inside JS comments and string literals are
ignored (a displayed code snippet containing "Math.random" is inert). CSS comments are stripped before the
font scan (a "}" inside a comment would otherwise truncate an @font-face block).

Rule groups and ids (severity for the v3 profile; `--profile v2` downgrades the seekability rules to info
because v2 b-roll scenes use CSS transitions and __start() by design):

  determinism   clock_or_random_in_scene (E)  wall_clock_scheduler (E)  fetch_mid_render (E)
                missing_render_contract (E)  seeded_random_helper (I)  scene_over_line_limit (W > 300 lines)
  css           transition_declared_in_css (E)  css_animation_present (E)  whole_frame_cover_at_load (E/I)
                missing_opaque_stage_background (E)  transform_set_twice (W)  layout_property_motion (W/I)
  media         video_or_audio_tag_in_scene (E)  img_loading_lazy (E)  media_load_switched_off (W)
                example_url_in_scene (E)  remote_ref (E)  base64_media (E audio/video, W image > 50 KB)
                crossorigin_attr (W)  img_without_decode (W)  media_driven_by_script (E)
  fonts         font_family_unresolved (E: no @font-face, not on this machine, no resolvable fallback)
                font_family_system_only (W: renders from this machine's OS font — localize it)
                font_fallback_in_use (W: first choice missing here, a later family will render)
                font_family_unverified (W: no @font-face, and tools/fonts_localize.py is not in the project, so the
                fonts of this machine could not be checked for the family)
                font_source_installed_only (I)  font_face_remote_src (E)
  markup        style_tags_do_not_pair (E)  script_tags_do_not_pair (E)  comment_shows_as_text (E)
                tag_left_open (E)  media_tag_self_closed (E)  html_dir_attribute (E)
                root_css_zoom (E)  js_syntax_error (E)  z_index_below_zero (W)  id_starts_with_digit (W)
                stage_size_differs_from_capture (W)  css_brace_balance (W)
  perf          heavy_overlay_count (W >= 25)  large_image_asset (W: > 3840x4320, seq frames > 1920x1080)
  project       asset_file_not_found (E)  shot_clip_unknown (E)  timing_total_mismatch (E)
                (film.json "sfx" may be a path to a hand-made stem or {"auto": true} — the auto stem is built into out/)
  motion        timeline_autoplay (E: gsap.to/from/set on the global timeline, gsap.ticker.add, repeat:-1, tl.play/resume/
                restart/reverse — every timeline is mounted paused by lib/motion.js and set from the clock)
                third_party_library (I: gsap / three / d3-delaunay loaded from node_modules are left unlinted)
                third_party_runtime (E: any other node_modules script — an extra animation runtime brings its own scheduler)
                will_change_layer (E: `will-change:` / `.willChange =` / `willChange:` in a scene or a lib, 'auto' excepted —
                a promoted layer rasters at a scale the compositor picks from how its transform changed, so a cold seek
                and a stepped run, or two renders under load, raster its glyphs differently)
                sync_push_in_frame (E: window.__sync.push inside frame()/__seek/__step — sync points are published at mount)
                dash_nonscaling_stroke (E: a file that draws a stroke on through stroke-dashoffset also sets vector-effect:
                non-scaling-stroke — the dash is measured in user units, so on a scaled path the draw-on stops part-way
                or overshoots)
  gl            gl_context_owner (E: getContext('webgl'|'webgl2') anywhere but lib/shaders.js, lib/title3d.js, lib/reel.js (REEL.blob),
                lib/world3d.js and lib/filmback.js (the 3D world kit, v5.3) — one GL owner per scene; GL.create/texture/
                transition/pass/chain/cutTransition/drive/show/cardCanvas/textCard/snapshotToCanvas/frameIndex are the
                sanctioned calls and need no allowance)
                finishing_on_footage (E: GL.pass / GL.chain whose texture is the footage lane — #clipImg, #pageImg,
                #clipWrap, lane.*, FOOT.*, data-footage: 'finishing on the footage lane'; v5.3: also FILMBACK.create
                whose host or source is the lane — the film back of lib/filmback.js develops a 3D world, never footage)
                gl_transition_over_footage (E: GL.cutTransition with dur > 0.5 s — explicit, or the effect's default
                (lightLeak 0.7, iris 0.6) — whose from/to resolves to the footage lane)
                dynamic_import (E: import() of a non-literal or an http(s) URL; a relative node_modules path is fine —
                three is ESM-only and lib/title3d.js loads it that way, resolving its literal default against
                document.baseURI, so the two GL owners are exempt; `<script type="module">` imports follow the same rule)
  allowed       function-valued tween vars (typoPaint, b2num, b2txt, claimText plugins: `tl.to({}, {typoPaint: fn})`) are the
                seek-safe way to paint per frame and are never flagged; canvas.getContext('2d') is fine anywhere;
                KIT.load() on an upper-case library namespace is a loader, not a media control (a name the same script
                uses as a media element, VID.src = … or VID.play(), or binds to an element with new Audio, createElement,
                querySelector, querySelectorAll or getElementById, still fails)

The v5.3 pack (27 rules, `--rules` lists them). Every one is a WARNING and none fails a project that passed 5.2.6:
`--strict` and "lint_strict": true keep failing on the 5.2.6 warnings only; `--strict=all` / "lint_strict": "all" fail on
these too. One line is waived by a comment on that line or the line above:  lint-allow: <code>[, <code>]  (a reason may
follow each code; a 5.2.6 error cannot be waived). The rules read text, so a computed time or a value held in a variable
is not judged.
  shader        the shading-language text of a file: string literals that follow one another and hold a shader's furniture
                (an entry point, a built-in, a uniform or precision line, a function definition), and
                <script type="x-shader/..."> blocks, which are no longer parsed as JavaScript.
                shader_pow_signed_base   pow() of a subtraction nothing keeps at or above zero (1.0 - max(dot(n, v), 0.0):
                                         the max bounds one side only); pow is undefined there. A square is written x * x
                shader_root_log_domain   sqrt of such a subtraction; inversesqrt / log of a length, a dot product, a
                                         unit-range value or a uniform with no floor
                shader_trig_unclamped    acos / asin of anything but clamp(…, -1.0, 1.0)
                shader_normalize_zero    normalize of a zero vector or of an offset from a screen coordinate (zero at one pixel)
                shader_divide_unfloored  division by length(…), dot(…), the sqrt of one, or a uniform, unless floored
                                         (max(…, 1e-6)) or guarded in the same statement (l > 1e-4 ? d / l : …). A uniform
                                         that carries the canvas size is exempt: one whose name has the word res, resolution,
                                         aspect, size, texel, pixel, viewport or dims (uRes, texelSize; not uProgress), or
                                         one used with gl_FragCoord
                shader_smoothstep_edges  smoothstep with literal edges that are equal or reversed, or the same edge twice
                shader_mod_zero          mod by a literal zero or by an unfloored uniform
  draw-on       draw_on_end_cap          a round- or square-capped stroke whose dash and gap equal its length and whose
                                         hidden offset equals the dash: the cap shows as a dot before the draw. Silent when
                                         the gap is longer, when the same object or line hides the stroke (opacity 0), and
                                         when the code switches the cap (butt while drawing). The cap must be in the same
                                         attribute object, on the same variable, or in markup / a CSS class within 12 lines.
                                         A shape written as markup (<path stroke-dasharray="90" stroke-dashoffset="90"
                                         stroke-linecap="round">, in the page or in a script's string) is read the same way
  timeline      tweens added through tl.to / from / fromTo / set / call (a receiver named tl, …Tl or …timeline), one
                timeline per MOTION.block builder. Each rule was measured with gsap 3.15 three ways (`--seek-proof`):
                tl_overlap_same_property    a tween still running, by at most 0.25 s, when a later one starts on the
                                            same target and property (a jump back shows the earlier one)
                tl_set_inside_tween         a zero-duration write inside a running tween of the same property
                tl_relative_overlap         a relative value ('+=40') while another tween writes the property
                tl_repeat_reads_start_again repeatRefresh with a relative or random value
                tl_hidden_end_no_opacity    a fromTo whose from-values hide the target and whose to-values never bring it back
                tl_zero_time_hide           a zero-duration hide at time 0 (not rendered on the first visit to time 0)
                tl_unstable_baseline        a from / fromTo without immediateRender: false after another tween of the property
                                            (its from-values are written at build); a to() / from() that starts mid-flight
                tl_repeat_count             a negative or fractional repeat; repeats that run past the block's end
                tl_child_visibility_order   a child (a selector under its ancestor's) hidden at or after the ancestor appears
                tl_layout_read_in_callback  a layout read inside onUpdate / onStart / onComplete / tl.call: a callback never
                                            runs under MOTION.seek
                tl_library_before_load      gsap or MOTION used in a script above the tag that loads it; lib/motion.js above
                                            gsap; async / defer on a kit script
                Two tweens that meet on one instant do not overlap: an overlap under a millionth of a second (the
                floating-point sum of a start and a duration) is read as none by every rule above.
                `--tweens` (qa.json "lint_tweens": true) adds one in-browser pass that reads every MOUNTED tween, with its
                real times, through the same rules (needs puppeteer like the other browser gates)
  scene         random_uuid (crypto.randomUUID, nanoid, uuidv4)  server_root_path (src / href / url() starting with /)
                stylesheet_url_unresolved (a url() in a linked stylesheet is looked up from that stylesheet's folder)
                footage_slot_exceeds_source (out/timeline.json: a seq shot more than 0.1 s longer than its frames last at
                its rate, with no loop and no declared hold)  transform_3d_oversize (a 3D transform on more than 4 stages)
                selector_matches_style_text ([style*=…] in CSS or querySelector)  window_never_visible (start/end or t0/t1
                literals that end at or before their start, in authored files; a shot whose t1 <= t0)
                The two shot findings point at the shot's own line in scenes/shots.js when that file writes its shots one
                `clip: '<name>'` after another in the timeline's order (a lint-allow comment there waives one), else at
                out/timeline.json. For a seq that is meant to hold its settled last frame the hint names the `hold` to write.
                world_one_worker (an authored file calls WORLD3D.create( and film.json "workers" is above 1, or absent,
                which renders with 3: every worker page builds its own world and GL context. It points at the call; a
                film that builds its world on the first frame inside its beat waives it there with a lint-allow comment)
                The report ends with one line naming the linked files that were not linted (libraries from node_modules,
                generated data, module imports, and stylesheets, which are read for this pack only); JSON key "unread".

QA gates (qa_film.py loads this module): GATE_NAMES = ['lint', 'text layout', 'contrast']
  lint          PASS when the scene, its lib/*.js and the project assets produce zero errors
                (qa.json "lint_strict": true also fails on the 5.2.6 warnings, "all" on every warning; "lint_profile": "v2"
                for b-roll scenes; "lint_tweens": true runs the in-browser tween pass). Warnings of the v5.3 pack ride on
                this row as `warn:`; a film with none reads exactly as it did
  text layout   tools/audit_text.js at the scene's own sample times: no text issue held >= 2 consecutive samples
  contrast      WCAG AA on every visible text block; warning-only unless qa.json "contrast": "error"
                (qa.json "audit_text": false skips both browser gates)
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import unquote

MAX_SCENE_LINES = 300           # beyond this a scene is hard to review in one sitting
HEAVY_OVERLAY_LIMIT = 25         # blur / backdrop-filter / radial-gradient / clip-path declarations
LARGE_IMAGE_W, LARGE_IMAGE_H = 3840, 4320      # 2x a 1080p delivery frame; taller stitched pages are legitimate
SEQ_FRAME_W, SEQ_FRAME_H = 1920, 1080
BASE64_IMAGE_WARN_BYTES = 50 * 1024
STAGE_W, STAGE_H = 1280, 720

GENERIC_FAMILIES = {'serif', 'sans-serif', 'monospace', 'cursive', 'fantasy', 'system-ui', 'ui-serif',
                    'ui-sans-serif', 'ui-monospace', 'ui-rounded', 'math', 'emoji', 'fangsong',
                    '-apple-system', 'blinkmacsystemfont', 'inherit', 'initial', 'unset', 'revert'}
PLACEHOLDER_HOSTS = ('placehold.co', 'placeholder.com', 'placekitten.com', 'picsum.photos', 'example.com',
                     'via.placeholder.com', 'dummyimage.com', 'loremflickr.com', 'placehold.it')

SEV_ORDER = {'error': 0, 'warning': 1, 'info': 2}
_SYNTAX_SEEN, _FONT_SEEN = {}, {}       # per run: the answer of `node --check` for a script text, of the font look-up for a family

# the GL layer: one owner per scene, finishing never on the footage lane, transitions over footage <= 0.5 s
GL_OWNERS = ('lib/shaders.js', 'lib/title3d.js', 'lib/reel.js', 'lib/world3d.js', 'lib/filmback.js')   # world3d + filmback: the 3D world kit (v5.3)
GL_OWNER_FILES = tuple(p.split('/')[-1] for p in GL_OWNERS)
GL_ALLOWED_CALLS = ('GL.create', 'GL.texture', 'GL.transition', 'GL.pass', 'GL.chain', 'GL.cutTransition', 'GL.drive', 'GL.show',
                    'GL.cardCanvas', 'GL.textCard', 'GL.snapshotToCanvas', 'GL.frameIndex', 'GL.destroy')
GL_DUR = {'chromaSplit': 0.35, 'warpDissolve': 0.5, 'lightLeak': 0.7, 'flashWhite': 0.28, 'iris': 0.6, 'slitScan': 0.45, 'crossWarp': 0.5}
GL_FOOTAGE_MAX_S = 0.5
FOOTAGE_RE = re.compile(r'clipWrap|clipImg|pageImg|pageDoc|pageView|revealHost|\bFOOT\s*\.|\blane\s*\.|data-footage', re.I)


def _call_args(txt, pos, limit=4000):
    """The balanced argument list that starts at txt[pos] (just after the opening paren)."""
    depth, i = 1, pos
    while i < len(txt) and i - pos < limit:
        ch = txt[i]
        if ch in '([{':
            depth += 1
        elif ch in ')]}':
            depth -= 1
            if depth == 0:
                break
        i += 1
    return txt[pos:i]


# ----------------------------------------------------------------------------------------------------- helpers
def _line_of(src, idx):
    return src.count('\n', 0, max(0, idx)) + 1


def strip_js_comments(src):
    """Blank out // and /* */ comments, keeping every newline (line numbers stay valid). String, template and
    regex literals are skipped so a '//' inside them is not mistaken for a comment."""
    out, i, n = [], 0, len(src)
    prev_sig = ''                                         # last significant char, decides regex vs division
    while i < n:
        c = src[i]
        if c in '\'"`':
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == '\\':
                    j += 1
                elif c == '`' and src[j] == '\n':
                    pass
                elif c != '`' and src[j] == '\n':
                    break
                j += 1
            out.append(src[i:j + 1]); i = j + 1; prev_sig = c
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '/':
            j = src.find('\n', i)
            j = n if j < 0 else j
            out.append(' ' * (j - i)); i = j
            continue
        if c == '/' and i + 1 < n and src[i + 1] == '*':
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r'[^\n]', ' ', src[i:j])); i = j
            continue
        if c == '/' and prev_sig in '(,=:[!&|?{};+-*%<>~^' or (c == '/' and prev_sig == ''):
            j = i + 1                                       # regex literal: skip to the closing slash
            in_class = False
            while j < n and src[j] != '\n':
                if src[j] == '\\':
                    j += 1
                elif src[j] == '[':
                    in_class = True
                elif src[j] == ']':
                    in_class = False
                elif src[j] == '/' and not in_class:
                    break
                j += 1
            out.append(src[i:j + 1]); i = j + 1; prev_sig = '/'
            continue
        out.append(c)
        if not c.isspace():
            prev_sig = c
        i += 1
    return ''.join(out)


def strip_js_strings(src):
    """Replace the contents of string / template literals with spaces (quotes stay, newlines stay)."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if c in '\'"`':
            j = i + 1
            while j < n and src[j] != c:
                if src[j] == '\\':
                    j += 1
                j += 1
            body = re.sub(r'[^\n]', ' ', src[i + 1:j])
            out.append(c + body + (src[j] if j < n else '')); i = j + 1
            continue
        out.append(c); i += 1
    return ''.join(out)


def strip_css_comments(css):
    return re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), css, flags=re.S)


def _blocks(html, tag):
    """[(attrs, content, content_start_index)] for every <tag ...>...</tag>."""
    res = []
    for m in re.finditer(r'<%s\b([^>]*)>(.*?)</%s\s*>' % (tag, tag), html, flags=re.S | re.I):
        res.append((m.group(1), m.group(2), m.start(2)))
    return res


def _brace_block(src, start):
    """Index just past the '}' that closes the first '{' at/after start (-1 when unbalanced)."""
    i = src.find('{', start)
    if i < 0:
        return -1
    depth = 0
    for j in range(i, len(src)):
        if src[j] == '{':
            depth += 1
        elif src[j] == '}':
            depth -= 1
            if depth == 0:
                return j + 1
    return -1


def split_font_families(value):
    """Top-level comma split honouring quotes and parentheses; returns bare family names (no quotes)."""
    parts, cur, depth, q = [], '', 0, None
    for ch in value:
        if q:
            cur += ch
            if ch == q:
                q = None
            continue
        if ch in '\'"':
            q = ch; cur += ch
        elif ch == '(':
            depth += 1; cur += ch
        elif ch == ')':
            depth -= 1; cur += ch
        elif ch == ',' and depth == 0:
            parts.append(cur); cur = ''
        else:
            cur += ch
    parts.append(cur)
    out = []
    for p in parts:
        p = p.strip().rstrip(';').strip()
        if not p or p.startswith('var('):
            continue
        p = p.strip('\'"').strip()
        if p and p.lower().rstrip('!important').strip() not in GENERIC_FAMILIES:
            out.append(p)
    return out


def _font_shorthand_families(decl_value):
    """`font: 400 64px/1.1 Georgia, serif` → the family list after the size token."""
    m = re.search(r'(?:^|\s)[\d.]+(?:px|em|rem|%|pt|vw|vh)(?:\s*/\s*[\d.]+[a-z%]*)?\s+(.+)$', decl_value.strip())
    return split_font_families(m.group(1)) if m else []


# ================================================================================== the v5.3 rule pack
# Every code in PACK is new in 5.3 and is a WARNING. A project that passed 5.2.6 still passes: `--strict` and qa.json
# "lint_strict": true keep failing on the 5.2.6 warnings only, `--strict=all` / "lint_strict": "all" also fails on these.
# One line is waived by a comment on that line or on the line above it:   lint-allow: <code>[, <code>]
PACK = {
    'shader_pow_signed_base': 'shader: pow() of a base that is a subtraction not kept at or above zero',
    'shader_root_log_domain': 'shader: sqrt / inversesqrt / log of an expression that can reach zero or go below it',
    'shader_trig_unclamped': 'shader: acos / asin of an argument that is not clamped to -1 .. 1',
    'shader_normalize_zero': 'shader: normalize() of a vector that is zero somewhere on the frame',
    'shader_divide_unfloored': 'shader: division by a length, a dot product or a uniform with no floor',
    'shader_smoothstep_edges': 'shader: smoothstep() with equal or reversed edges',
    'shader_mod_zero': 'shader: mod() by zero or by a uniform with no floor',
    'draw_on_end_cap': 'a round- or square-capped stroke whose dash, gap and hidden offset all equal its length',
    'tl_overlap_same_property': 'timeline: a tween still running when a later one starts on the same target and property',
    'tl_set_inside_tween': 'timeline: a zero-duration write inside a running tween of the same property',
    'tl_relative_overlap': 'timeline: a relative value (+=, -=) on a property another tween is writing',
    'tl_repeat_reads_start_again': 'timeline: repeatRefresh with a relative or random value',
    'tl_hidden_end_no_opacity': 'timeline: a fromTo that hides its target and never brings it back',
    'tl_zero_time_hide': 'timeline: an initial hide written at the timeline\'s time 0',
    'tl_unstable_baseline': 'timeline: a from / to whose start value is read while another tween owns the property',
    'tl_repeat_count': 'timeline: a repeat count that is negative, fractional or runs past its block',
    'tl_child_visibility_order': 'timeline: a child is hidden at or after the moment its ancestor appears',
    'tl_library_before_load': 'the animation library is used before the script that loads it',
    'tl_layout_read_in_callback': 'timeline: a layout measurement inside a timeline callback',
    'random_uuid': 'a random identifier (crypto.randomUUID and the like)',
    'server_root_path': 'a path that starts at the server root (/…), which a file: page resolves from the drive root',
    'stylesheet_url_unresolved': 'a url() in a linked stylesheet that does not resolve from that stylesheet\'s folder',
    'footage_slot_exceeds_source': 'a seq shot that runs longer than its source lasts at its rate',
    'transform_3d_oversize': 'a 3D-transformed element larger than four stages',
    'selector_matches_style_text': 'a selector that matches on the inline style attribute',
    'window_never_visible': 'a time window that ends at or before its start',
    'world_one_worker': 'a scene that holds a 3D world while film.json renders with more than one worker',
}
ALLOW_RE = re.compile(r'lint-allow\s*:\s*([\w\- ,]+)')
TL_OVERLAP_S = 0.25              # a tween that ends within this long after a later one starts on the same property
TL_TOUCH_S = 1e-6                # an overlap shorter than this is none: one tween ends on the instant the next starts (0.1 + 0.2 is not 0.3 in floating point)
STAGE_AREA_X = 4                 # a 3D-transformed layer above this many stage areas is rastered in tiles or at a lower scale
SLOT_TOLERANCE_S = 0.1           # a seq may outlast its source by three frames (rounding) before the held tail is reported
LAYOUT_READ = re.compile(r'getBoundingClientRect|\boffset(?:Width|Height|Left|Top)\b|\bclient(?:Width|Height)\b|\bscroll(?:Width|Height)\b|getComputedStyle|\bgetBBox\b|getTotalLength|getComputedTextLength')

# ---- shading-language text inside JavaScript
# a text is read as a shader when it holds a whole shader's furniture: an entry point, a built-in, a precision or a uniform
# line, or a function definition. One statement in a string ('float f = pow(1.0 - x, 5.0);', as a test fixture has it) is not.
GLSL_HINT = re.compile(r'\b(?:gl_FragColor|gl_Position|gl_FragCoord|void\s+main\s*\(|precision\s+(?:highp|mediump|lowp)\b|uniform\s+(?:float|int|bool|vec[234]|mat[234]|sampler2D|samplerCube)\b'
                       r'|varying\s+(?:float|vec[234]|mat[234])\b|(?:float|vec[234]|mat[234]|void)\s+[A-Za-z_]\w*\s*\([^()]*\)\s*\{)')
GLSL_TYPE = r'(?:const\s+)?(?:(?:highp|mediump|lowp)\s+)?(?:float|int|bool|vec[234]|ivec[234]|mat[234])'
SWIZZLE = r'(?:\.[xyzwrgbastpq]{1,4})?'
NUM_RE = re.compile(r'^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?[fFuU]?$')
UNIT_FUNCS = ('smoothstep', 'fract', 'step', 'saturate')
NONNEG_FUNCS = UNIT_FUNCS + ('abs', 'length', 'distance', 'exp', 'exp2', 'sqrt', 'pow', 'texture', 'texture2D')
SIZE_WORDS = ('res', 'resolution', 'aspect', 'size', 'texel', 'pixel', 'pixels', 'px', 'viewport', 'dim', 'dims', 'dimensions')


def _size_name(name):
    """True when a uniform is named for the canvas size: one of its words (uRes, u_resolution, texelSize) is a size word.
    The words are compared whole, so uProgress, uThreshold and uFresnel are not size uniforms."""
    return any(w.lower() in SIZE_WORDS for w in re.findall(r'[A-Z]?[a-z]+|[A-Z]+(?![a-z])', name))


COORD =re.compile(r'\b(?:gl_FragCoord|[vV]?[uU][vV]\d?|st|fragCoord|[vV]?[tT]ex[cC]oord\w*|coords?)\b')


def _string_literals(js):
    """[(start, end)] of the contents of every string and template literal in comment-stripped JS (regex literals are skipped)."""
    out, i, n, prev = [], 0, len(js), ''
    while i < n:
        c = js[i]
        if c in '\'"`':
            j = i + 1
            while j < n and js[j] != c:
                if js[j] == '\\':
                    j += 1
                elif c != '`' and js[j] == '\n':
                    break
                j += 1
            out.append((i + 1, min(j, n))); i = j + 1; prev = c
            continue
        if c == '/' and (prev == '' or prev in '(,=:[!&|?{};+-*%<>~^'):
            j, in_class = i + 1, False
            while j < n and js[j] != '\n':
                if js[j] == '\\':
                    j += 1
                elif js[j] == '[':
                    in_class = True
                elif js[j] == ']':
                    in_class = False
                elif js[j] == '/' and not in_class:
                    break
                j += 1
            i = j + 1; prev = '/'
            continue
        if not c.isspace():
            prev = c
        i += 1
    return out


def _glsl_units(js):
    """The shading-language texts in comment-stripped JS. String literals that follow one another (the lines of an array, pieces
    joined with +) are read as one text. -> [(text, [(text_offset, source_offset, length)])]"""
    units, cur, last = [], [], None
    for a, b in _string_literals(js):
        if cur and not re.match(r'^[\'"`]\s*[,+]?\s*[\'"`]$', js[last:a]):
            units.append(cur); cur = []
        cur.append((a, b)); last = b
    if cur:
        units.append(cur)
    out = []
    for segs in units:
        text, parts, off = [], [], 0
        for a, b in segs:
            text.append(re.sub(r'\$\{[^{}]*\}', lambda m: 'X' * len(m.group(0)), js[a:b]))
            parts.append((off, a, b - a)); off += (b - a) + 1
        full = '\n'.join(text)
        if GLSL_HINT.search(full):
            out.append((full, parts))
    return out


def _unit_pos(parts, off):
    for uo, so, ln in parts:
        if uo <= off <= uo + ln:
            return so + (off - uo)
    return parts[-1][1]


def _blank_glsl_comments(s):
    s = re.sub(r'/\*.*?\*/', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), s, flags=re.S)
    return re.sub(r'//[^\n]*', lambda m: ' ' * len(m.group(0)), s)


def _split_top(s, seps, braces=False):
    """Split at the separators that sit outside every bracket. -> [(piece, offset)]"""
    out, depth, a = [], 0, 0
    opens, closes = ('([{', ')]}') if braces else ('([', ')]')
    for i, ch in enumerate(s):
        if ch in opens:
            depth += 1
        elif ch in closes:
            depth -= 1
        elif ch in seps and depth == 0:
            out.append((s[a:i], a)); a = i + 1
    out.append((s[a:], a))
    return out


def _close(s, i):
    """Index of the bracket that closes the one at s[i] (len(s) - 1 when it never closes)."""
    depth = 0
    for j in range(i, len(s)):
        if s[j] in '([{':
            depth += 1
        elif s[j] in ')]}':
            depth -= 1
            if depth == 0:
                return j
    return len(s) - 1


def _num(s):
    s = re.sub(r'^([+-])\s+', r'\1', s.strip())                      # `- 1.0` is a number too
    if NUM_RE.match(s):
        try:
            return float(s.rstrip('fFuU'))
        except ValueError:
            return None
    return None


def _strip_parens(e):
    e = e.strip()
    while e.startswith('(') and e.endswith(')') and _close(e, 0) == len(e) - 1:
        e = e[1:-1].strip()
    return e


def _single_call(e):
    """(name, [args]) when the whole expression is one call (a swizzle may follow it), else None."""
    m = re.match(r'^([A-Za-z_]\w*)\s*\(', e)
    if not m:
        return None
    end = _close(e, m.end() - 1)
    if e[end + 1:].strip() and not re.match(r'^\.[xyzwrgbastpq]{1,4}$', e[end + 1:].strip()):
        return None
    return m.group(1), [a.strip() for a, _ in _split_top(e[m.end():end], ',', True)]


def _top_ops(e, ops):
    """Offsets of the binary operators in `ops` outside every bracket (a sign and the minus of an exponent are not operators)."""
    out, depth = [], 0
    for i, ch in enumerate(e):
        if ch in '([':
            depth += 1
        elif ch in ')]':
            depth -= 1
        elif depth == 0 and ch in ops:
            prev = e[:i].rstrip()
            if not prev or prev[-1] in '+-*/(,=<>!&|?:':
                continue
            if ch in '+-' and re.search(r'(?:^|[^\w.])(?:\d+\.?\d*|\.\d+)[eE]$', prev):
                continue
            out.append(i)
    return out


def _glsl_env(text):
    """name -> the expression it is first given, for every declaration and plain assignment of a shading-language text."""
    env = {}
    for st, _ in _split_top(text, ';{}'):
        m = re.match(r'\s*%s\s+(.*)$' % GLSL_TYPE, st, flags=re.S)
        for d, _ in (_split_top(m.group(1), ',') if m else [(st, 0)]):
            dm = re.match(r'\s*([A-Za-z_]\w*)\s*=(?!=)\s*(.+)$', d, flags=re.S)
            if dm and dm.group(1) not in env:
                env[dm.group(1)] = dm.group(2).strip()
    return env


def _glsl_name(e):
    m = re.match(r'^([A-Za-z_]\w*)%s$' % SWIZZLE, e)
    return m.group(1) if m else None


def _glsl_range(e, env, depth=2):
    """(lo, hi) when the expression is known to stay inside a closed range, else None."""
    e = _strip_parens(e)
    v = _num(e)
    if v is not None:
        return (v, v)
    c = _single_call(e)
    if c:
        if c[0] in UNIT_FUNCS:
            return (0.0, 1.0)
        if c[0] == 'clamp' and len(c[1]) == 3 and _num(c[1][1]) is not None and _num(c[1][2]) is not None:
            return (_num(c[1][1]), _num(c[1][2]))
        return None
    name = _glsl_name(e)
    if name and depth > 0 and name in env:
        return _glsl_range(env[name], env, depth - 1)
    return None


def _glsl_signed(e, env, depth=2):
    """True when the expression is a subtraction, or a product or sum that holds one, that nothing keeps at or above zero."""
    e = _strip_parens(e)
    c = _single_call(e)
    if c:
        name, args = c
        if name in NONNEG_FUNCS:
            return False
        if name == 'max':
            return not any(_num(a) is not None and _num(a) >= 0 for a in args) and all(_glsl_signed(a, env, depth) for a in args)
        if name == 'clamp' and len(args) == 3:
            return _num(args[1]) is not None and _num(args[1]) < 0
        if name == 'min':
            return any(_glsl_signed(a, env, depth) for a in args)
        return False
    minus = _top_ops(e, '-')
    if minus:
        a, b = _num(e[:minus[0]]), e[minus[0] + 1:]
        rng = None if (_top_ops(b, '+-')) else _glsl_range(b, env, depth)
        return not (a is not None and rng is not None and rng[1] <= a)
    for ops in ('+', '*/'):
        cut = _top_ops(e, ops)
        if cut:
            pieces = [e[i + 1:j] for i, j in zip([-1] + cut, cut + [len(e)])]
            return any(_glsl_signed(p, env, depth) for p in pieces)
    name = _glsl_name(e)
    if name and depth > 0 and name in env:
        return _glsl_signed(env[name], env, depth - 1)
    return False


def _glsl_floored(e, env, depth=2):
    """True when the expression is known to stay above zero."""
    e = _strip_parens(e)
    v = _num(e)
    if v is not None:
        return v > 0
    c = _single_call(e)
    if c:
        name, args = c
        if name == 'max':
            return any(_num(a) is not None and _num(a) > 0 for a in args)
        if name == 'clamp' and len(args) == 3:
            return _num(args[1]) is not None and _num(args[1]) > 0
        return name in ('exp', 'exp2')
    plus = _top_ops(e, '+')
    if plus and not _top_ops(e, '-'):
        return any(_num(p) is not None and _num(p) > 0 for p in [e[i + 1:j] for i, j in zip([-1] + plus, plus + [len(e)])])
    name = _glsl_name(e)
    if name and depth > 0 and name in env:
        return _glsl_floored(env[name], env, depth - 1)
    return False


def _glsl_reaches_zero(e, env, uniforms, res, depth=2):
    """True when the expression is of a kind that reaches zero: a length, a dot product, an absolute value, a unit-range
    function, a clamp or max whose floor is zero, a subtraction, or a uniform that is not the canvas size."""
    if _glsl_floored(e, env):
        return False
    e = _strip_parens(e)
    c = _single_call(e)
    if c:
        return c[0] in ('length', 'dot', 'abs', 'distance', 'max', 'clamp') + UNIT_FUNCS
    if _glsl_signed(e, env):
        return True
    name = _glsl_name(e)
    if name in uniforms:
        return name not in res
    if name and depth > 0 and name in env:
        return _glsl_reaches_zero(env[name], env, uniforms, res, depth - 1)
    return False


def _glsl_zero_divisor(d, env, uniforms, res, depth=1):
    d = _strip_parens(d)
    c = _single_call(d)
    if c:
        if c[0] == 'sqrt' and c[1]:                                  # 1.0 / sqrt(dot(v, v)) divides by a length
            return _glsl_zero_divisor(c[1][0], env, uniforms, res, depth)
        return c[0] in ('length', 'dot', 'distance')
    name = _glsl_name(d)
    if name:
        if name in uniforms:
            return name not in res
        return bool(depth > 0 and name in env and _glsl_zero_divisor(env[name], env, uniforms, res, depth - 1))
    cut = _top_ops(d, '*')
    if cut and not _top_ops(d, '+-'):
        return any(_glsl_zero_divisor(p, env, uniforms, res, depth) for p in [d[i + 1:j] for i, j in zip([-1] + cut, cut + [len(d)])])
    return False


def _glsl_vanishes(e, env, depth=1):
    """True when a vector is zero somewhere on the frame: built from zeros, or an offset from a screen coordinate."""
    e = _strip_parens(e)
    c = _single_call(e)
    if c:
        return bool(re.match(r'^[ib]?vec[234]$', c[0]) and c[1] and all(_num(a) == 0 for a in c[1]))
    if _top_ops(e, '-'):
        if COORD.search(e):
            return True
        return any(n in env and COORD.search(env[n]) for n in re.findall(r'[A-Za-z_]\w*', e)) if depth > 0 else False
    cut = _top_ops(e, '*')
    if cut:
        return any(_glsl_vanishes(p, env, depth) for p in [e[i + 1:j] for i, j in zip([-1] + cut, cut + [len(e)])])
    name = _glsl_name(e)
    if name and depth > 0 and name in env:
        return _glsl_vanishes(env[name], env, depth - 1)
    return False


def _right_operand(s, i):
    """The operand that starts at s[i]: a bracketed group, a call, a name with a swizzle, or a number."""
    j = i
    while j < len(s) and s[j] in ' \t\n':
        j += 1
    k = j + 1 if j < len(s) and s[j] in '+-' else j
    if k < len(s) and s[k] == '(':
        return s[j:_close(s, k) + 1]
    m = re.match(r'[A-Za-z_][\w.]*', s[k:])
    if m:
        e = k + m.end()
        if e < len(s) and s[e] == '(':
            e = _close(s, e) + 1
            sw = re.match(r'\.[xyzwrgbastpq]{1,4}', s[e:])
            e += sw.end() if sw else 0
        return s[j:e]
    m = re.match(r'(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?', s[k:])
    return s[j:k + m.end()] if m else ''


def _glsl_calls(text, name):
    for m in re.finditer(r'(?<![\w.])%s\s*\(' % name, text):
        end = _close(text, m.end() - 1)
        yield m.start(), [a.strip() for a, _ in _split_top(text[m.end():end], ',', True)]


def glsl_uniforms(texts):
    """(every uniform name, the ones that carry the canvas size or aspect) over the shading-language texts of one file. A
    size uniform is named like one (res, aspect, size, texel, pixel) or shares a statement with gl_FragCoord: it is never
    zero in a render, so dividing by it is not reported."""
    names, res = set(), set()
    for t in texts:
        for m in re.finditer(r'\buniform\s+(?:(?:highp|mediump|lowp)\s+)?\w+\s+([^;]+);', t):
            names.update(re.sub(r'\[.*?\]', '', n).strip() for n in m.group(1).split(','))
    for t in texts:
        for st, _ in _split_top(t, ';{}'):
            if 'gl_FragCoord' in st:
                res.update(n for n in names if re.search(r'\b%s\b' % re.escape(n), st))
    res.update(n for n in names if _size_name(n))
    return names, res


def glsl_findings(text, uniforms=(), res=()):
    """[(offset, code, message, hint)] for one shading-language text whose comments are already blanked."""
    env, out = _glsl_env(text), []
    short = lambda s: ' '.join(s.split())[:48]
    for off, args in _glsl_calls(text, 'pow'):
        if args and _glsl_signed(args[0], env):
            square = len(args) > 1 and _num(args[1]) is not None and _num(args[1]) % 2 == 0
            out.append((off, 'shader_pow_signed_base', 'pow(%s, …): the base is a subtraction that can go below zero, where pow is undefined' % short(args[0]),
                        'write the square as a product (x * x)' if square else 'keep the base at or above zero: clamp both sides of a cosine (clamp(dot(n, v), 0.0, 1.0)) or wrap the base in max(…, 0.0)'))
    for off, args in _glsl_calls(text, 'sqrt'):
        if args and _glsl_signed(args[0], env):
            out.append((off, 'shader_root_log_domain', 'sqrt(%s): the argument is a subtraction that can go below zero' % short(args[0]), 'sqrt(max(…, 0.0))'))
    for fn in ('inversesqrt', 'log', 'log2'):
        for off, args in _glsl_calls(text, fn):
            if args and _glsl_reaches_zero(args[0], env, uniforms, res):
                out.append((off, 'shader_root_log_domain', '%s(%s): the argument can reach zero' % (fn, short(args[0])), 'give it a floor: %s(max(…, 1e-6))' % fn))
    for fn in ('acos', 'asin'):
        for off, args in _glsl_calls(text, fn):
            rng = _glsl_range(args[0], env) if args else None
            if args and not (rng and rng[0] >= -1 and rng[1] <= 1):
                out.append((off, 'shader_trig_unclamped', '%s(%s): the argument is not clamped to -1 .. 1' % (fn, short(args[0])), '%s(clamp(…, -1.0, 1.0)): a dot product of unit vectors can leave the range by rounding' % fn))
    for off, args in _glsl_calls(text, 'normalize'):
        if args and _glsl_vanishes(args[0], env):
            out.append((off, 'shader_normalize_zero', 'normalize(%s): the vector is zero somewhere on the frame' % short(args[0]),
                        'add a floor to its length (v / max(length(v), 1e-6)) or keep the centre pixel out'))
    for m in re.finditer(r'/(?![/*])=?', text):
        d = _right_operand(text, m.end())
        if d and _glsl_zero_divisor(d, env, uniforms, res):
            name = _glsl_name(_strip_parens(d))
            stmt = text[max(text.rfind(';', 0, m.start()), text.rfind('{', 0, m.start())) + 1:m.start()]
            if name and re.search(r'\b%s\s*>=?\s*[\d.]|[\d.eE+-]\s*<=?\s*%s\b|\b%s\s*[!=]=\s*0|\bif\s*\(\s*%s\s*\)' % ((re.escape(name),) * 4), stmt):
                continue                                             # guarded in the same statement: l > 1e-4 ? d / l : vec2(0.0)
            out.append((m.start(), 'shader_divide_unfloored', 'division by %s, which can be zero' % short(d), 'divide by max(…, 1e-6)'))
    for off, args in _glsl_calls(text, 'smoothstep'):
        if len(args) >= 2:
            a, b = _num(args[0]), _num(args[1])
            if (a is not None and b is not None and a >= b) or (a is None and ' '.join(args[0].split()) == ' '.join(args[1].split())):
                out.append((off, 'shader_smoothstep_edges', 'smoothstep(%s, %s, …): the edges are equal or reversed' % (short(args[0]), short(args[1])),
                            'the first edge must be below the second; for a falling ramp write 1.0 - smoothstep(lo, hi, x)'))
    for off, args in _glsl_calls(text, 'mod'):
        if len(args) >= 2 and (_num(args[1]) == 0 or (_glsl_name(_strip_parens(args[1])) in uniforms and _glsl_name(_strip_parens(args[1])) not in res)):
            out.append((off, 'shader_mod_zero', 'mod(…, %s): the divisor is zero or a uniform with no floor' % short(args[1]), 'mod(x, max(…, 1e-6))'))
    return out


# ---- draw-on strokes
_NORM = lambda s: re.sub(r'\s+', '', s or '').strip('()')
_HIDE = r'''(?:opacity|autoAlpha)['"]?\s*[:,=]\s*['"]?0(?:\.0+)?['"]?(?![\w.])|visibility['"]?\s*[:,=]\s*['"]?hidden|display['"]?\s*[:,=]\s*['"]?none'''
_CAP = r'''stroke-?[lL]inecap['"]?\s*[:,=]\s*\\?['"]?\s*(round|square)\b'''


def _dash_gap(v):
    """(dash, gap) as normalised text for a stroke-dasharray value: one value repeats, two are joined by a space."""
    v = v.strip()
    m = re.match(r'^(.+?)\s*\+\s*[\'"`]\s+[\'"`]\s*\+\s*(.+)$', v, flags=re.S)
    if m:
        return _NORM(m.group(1)), _NORM(m.group(2))
    q = re.match(r'^[\'"`]([^\'"`]*)[\'"`]$', v)
    if q:
        parts = q.group(1).replace(',', ' ').split()
        return (_NORM(parts[0]), _NORM(parts[-1])) if 0 < len(parts) <= 2 else (None, None)
    parts = v.replace(',', ' ').split()
    if len(parts) == 2 and all(re.match(r'^[\w.$(){}\-]+$', p) for p in parts) and not re.search(r'[+*/]', v):
        return _NORM(parts[0]), _NORM(parts[1])                       # a CSS value: `120 120`
    return _NORM(v), _NORM(v)


def _dash_root(e):
    """The name a dash length hangs on: `ringLen` for ringLen.toFixed(2), `L` for f2(V.L)."""
    names = [n for n in re.findall(r'[A-Za-z_$][\w$]*', e) if n not in ('toFixed', 'Math', 'String', 'Number', 'round', 'f2', 'px', 'style')]
    return names[-1] if names else None


def draw_on_sites(txt, css_caps=()):
    """[(index, what)] — every stroke in `txt` (comment-stripped JS, CSS, or page markup) that is set up to be drawn on by its
    dash offset with a round or square cap, a gap as long as the dash and a hidden offset equal to the dash, and that nothing
    hides. css_caps: class names whose CSS rule, in another text, carries the cap (the page's style blocks for its markup)."""
    out, lines = [], txt.split('\n')
    line_of = lambda i: txt.count('\n', 0, i)
    caps = [(m.start(), line_of(m.start())) for m in re.finditer(_CAP, txt)]
    # a class whose CSS rule carries the cap is as good as the cap itself when the class is named beside the stroke
    cap_classes = set()
    for m in re.finditer(r'\.([A-Za-z_][\w-]*)\s*\{[^{}]*stroke-linecap\s*:\s*(?:round|square)', re.sub(r'\$\{[^{}]*\}', lambda t: 'X' * len(t.group(0)), txt)):
        cap_classes.add(m.group(1))                                 # (a `${token}` inside a CSS template is read as a word)

    def capped_near(ln):
        if any(abs(cl - ln) <= 12 for _, cl in caps):
            return True
        window = '\n'.join(lines[max(0, ln - 12):ln + 13])
        return any(re.search(r'[.\'" ]%s\b' % re.escape(c), window) for c in cap_classes)
    hidden_line = lambda ln: bool(re.search(_HIDE, lines[ln] if ln < len(lines) else ''))
    seen = set()
    # A: one object literal (attributes or tween vars) carries the dash and the offset
    for m in re.finditer(r'''['"]?(?:stroke-dasharray|strokeDasharray)['"]?\s*:\s*''', txt):
        a = txt.rfind('{', 0, m.start())
        while a >= 0:                                              # the innermost literal that holds the key
            end = _close(txt, a)
            if end >= m.end():
                break
            a = txt.rfind('{', 0, a)
        if a < 0:
            continue
        obj = txt[a:_close(txt, a) + 1]
        pairs = dict((k.strip().strip('\'"'), v.strip()) for k, v in (p.split(':', 1) for p, _ in _split_top(obj[1:-1], ',', True) if ':' in p))
        da = pairs.get('stroke-dasharray', pairs.get('strokeDasharray'))
        off = pairs.get('stroke-dashoffset', pairs.get('strokeDashoffset'))
        if da is None or off is None:
            continue
        dash, gap = _dash_gap(da)
        if not dash or dash != gap or _NORM(off) != dash or _NORM(off) in ('0', ''):
            continue
        cap = pairs.get('stroke-linecap', pairs.get('strokeLinecap'))
        ln = line_of(m.start())
        # the cap is in the same literal, or the literal names a class whose CSS rule carries it; with neither the cap is butt
        capped = bool(re.match(r'^[\'"](round|square)[\'"]$', cap)) if cap is not None else any(c in str(pairs.get('class', pairs.get('className', ''))) for c in cap_classes)
        if capped and not re.search(_HIDE, obj) and not hidden_line(ln) and ln not in seen:
            seen.add(ln); out.append((m.start(), 'dash %s, gap %s, offset %s' % (da.strip()[:24], 'the same', off.strip()[:24])))
    # B: the dash is written once and the offset is driven per frame as length * (1 - progress)
    sets = [(m.start(), m.group(1) or m.group(2)) for m in re.finditer(r'''\.style\.strokeDasharray\s*=\s*([^;\n]+)|setAttribute\(\s*['"]stroke-dasharray['"]\s*,\s*([^;\n]+?)\)\s*;''', txt)]
    offs = [(m.start(), m.group(1) or m.group(2)) for m in re.finditer(r'''\.style\.strokeDashoffset\s*=\s*([^;\n]+)|setAttribute\(\s*['"]stroke-dashoffset['"]\s*,\s*([^;\n]+?)\)\s*;''', txt)]
    # here the cap is the element's own: written on the same variable, or carried by the markup or the CSS class beside it
    # (another element's attribute object nearby does not count). A cap the code switches (butt while drawing) is the fix.
    markup_caps = [line_of(m.start()) for m in re.finditer(r'stroke-linecap\s*(?:=\s*\\?["\']|:)\s*(?:round|square)\b', txt)]

    def own_cap(si, ln):
        rm = re.search(r'([A-Za-z_$][\w$]*)\s*\.?\s*$', txt[:si])      # `p` of p.style.strokeDasharray = … and of p.setAttribute(…)
        recv = rm.group(1) if rm else None
        if recv:
            w = r'\b%s\s*\.\s*(?:setAttribute\(\s*[\'"]stroke-linecap[\'"]\s*,|style\.strokeLinecap\s*=)\s*' % re.escape(recv)
            if re.search(w + r'[\'"](?:round|square)[\'"]\s*[);]', txt):
                return True
            if re.search(w, txt):
                return False
        if any(abs(cl - ln) <= 12 for cl in markup_caps):
            return True
        window = '\n'.join(lines[max(0, ln - 12):ln + 13])
        return any(re.search(r'[.\'" ]%s\b' % re.escape(c), window) for c in cap_classes)
    for si, sv in sets:
        dash, gap = _dash_gap(sv)
        root = _dash_root(sv)
        if not root or dash != gap:
            continue
        for oi, ov in offs:
            if root not in re.findall(r'[A-Za-z_$][\w$]*', ov) or not (re.search(r'\(\s*1\s*-', ov) or _NORM(ov) == dash):
                continue
            ls, lo = line_of(si), line_of(oi)
            if own_cap(si, ls) and not hidden_line(ls) and not hidden_line(lo) and ls not in seen:
                seen.add(ls); out.append((si, 'dash and gap %s, offset %s' % (sv.strip()[:24], ov.strip()[:32])))
            break
    # C: a CSS rule
    for m in re.finditer(r'\{([^{}]*stroke-dasharray\s*:[^{}]*)\}', txt):
        body = m.group(1)
        da, off = re.search(r'stroke-dasharray\s*:\s*([^;}]+)', body), re.search(r'stroke-dashoffset\s*:\s*([^;}]+)', body)
        if not da or not off or not re.search(r'stroke-linecap\s*:\s*(round|square)', body) or re.search(_HIDE, body):
            continue
        dash, gap = _dash_gap(da.group(1))
        ln = line_of(m.start())
        if dash and dash == gap and _NORM(off.group(1)) == dash and dash != '0' and ln not in seen:
            seen.add(ln); out.append((m.start(), 'CSS dash %s, offset %s' % (da.group(1).strip()[:24], off.group(1).strip()[:24])))
    # D: a shape written as markup (in the page, or in a string a script turns into markup) whose own attributes carry it all
    attr = lambda tag, name: re.search(r'''(?<![\w-])%s\s*=\s*\\?(["'])(.*?)\\?\1''' % name, tag, flags=re.S)
    bare = lambda v: re.sub(r'''^['"`]\s*\+\s*|\s*\+\s*['"`]$''', '', v.strip())      # the value of x="' + len + '" is len
    for m in re.finditer(r'<(?:path|line|polyline|polygon|circle|ellipse|rect)\b[^<>]*>', txt):
        tag = m.group(0)
        da, off = attr(tag, 'stroke-dasharray'), attr(tag, 'stroke-dashoffset')
        if not da or not off:
            continue
        dash, gap = _dash_gap(bare(da.group(2)))
        cap, cls = attr(tag, 'stroke-linecap'), attr(tag, 'class')
        capped = bool(cap and cap.group(2).strip() in ('round', 'square')) or bool(re.search(r'stroke-linecap\s*:\s*(?:round|square)', tag)) \
            or any(c in (cls.group(2).split() if cls else []) for c in cap_classes | set(css_caps))
        ln = line_of(m.start())
        if capped and dash and dash == gap and _NORM(bare(off.group(2))) == dash and dash != '0' and not re.search(_HIDE, tag) and ln not in seen:
            seen.add(ln); out.append((m.start(), 'markup dash %s, offset %s' % (bare(da.group(2))[:24], bare(off.group(2))[:24])))
    return out


# ---- timelines on the film clock
TL_METHODS = ('to', 'from', 'fromTo', 'set', 'call')
TL_SPECIAL = ('duration', 'ease', 'delay', 'repeat', 'repeatDelay', 'repeatRefresh', 'yoyo', 'yoyoEase', 'immediateRender', 'stagger', 'overwrite', 'lazy',
              'startAt', 'paused', 'id', 'data', 'onUpdate', 'onStart', 'onComplete', 'onRepeat', 'onReverseComplete', 'onInterrupt', 'callbackScope',
              'onUpdateParams', 'onStartParams', 'onCompleteParams', 'onRepeatParams', 'keyframes', 'inherit', 'defaults', 'force3D', 'transformOrigin')
TL_CALLBACKS = ('onUpdate', 'onStart', 'onComplete', 'onRepeat', 'onReverseComplete')
VIS_PROPS = ('opacity', 'autoAlpha', 'visibility', 'display')
_TL_RECEIVER = re.compile(r'^(?:tl\d*|tl[A-Z_]\w*|[A-Za-z_$][\w$]*Tl\d*|\w*[tT]imeline\w*)$')
_REL = re.compile(r'''^['"`]?\s*(?:[+\-*/]=|random\()''')


def _obj_pairs(s):
    """{key: value text} of an object literal, with attr: {…} and css: {…} flattened; None when `s` is not a literal."""
    s = s.strip()
    if not (s.startswith('{') and s.endswith('}')):
        return None
    out = {}
    for p, _ in _split_top(s[1:-1], ',', True):
        if ':' not in p:
            k = p.strip()
            if re.match(r'^[A-Za-z_$][\w$]*$', k):
                out[k] = k                                          # shorthand {x}
            continue
        k, v = p.split(':', 1)
        k, v = k.strip().strip('\'"'), v.strip()
        if k in ('attr', 'css') and v.startswith('{'):
            out.update(_obj_pairs(v) or {})
        else:
            out[k] = v
    return out


def _hides(vals):
    """The keys of a vars object that hide the target."""
    out = []
    for k, v in (vals or {}).items():
        t = str(v).strip().strip('\'"`')
        if (k in ('opacity', 'autoAlpha') and _num(t) == 0) or (k == 'visibility' and t == 'hidden') or (k == 'display' and t == 'none'):
            out.append(k)
    return out


def tl_records(code, nostr, line_of):
    """Every tween a script adds to a timeline through tl.to / from / fromTo / set / call, grouped by timeline.
    `code` has strings blanked (so nothing inside a string is read as a call), `nostr` keeps them (targets and values).
    -> [[record, …], …]; a record is what tween_hazards() reads. Positions and durations are numbers only when the source
    writes numbers: an expression leaves them None and the time rules skip the tween."""
    blocks = []                                                     # (start, end, window) of every MOTION.block(...) call
    for m in re.finditer(r'\bMOTION\s*\.\s*block\s*\(', code):
        end = _close(code, m.end() - 1)
        args = _split_top(nostr[m.end():end], ',', True)
        win = _obj_pairs(args[-1][0]) if len(args) >= 3 else None
        s, e = (_num(win.get('start', '0')), _num(win['end']) if 'end' in win else None) if win else (None, None)
        blocks.append((m.start(), end, [s, e] if win is not None and s is not None else None))
    groups, order, chain = {}, [], {}
    for m in re.finditer(r'\.\s*(%s)\s*\(' % '|'.join(TL_METHODS), code):
        j = m.start() - 1
        while j >= 0 and code[j].isspace():
            j -= 1
        if j >= 0 and code[j] == ')' and j in chain:                 # tl.to(…).to(…): the call before it was on a timeline
            recv = chain[j]
        else:
            rm = re.search(r'([A-Za-z_$][\w$]*)$', code[max(0, j - 80):j + 1])
            if not rm or not _TL_RECEIVER.match(rm.group(1)):
                continue
            recv = rm.group(1)
        end = _close(code, m.end() - 1)
        chain[end] = recv
        blk = next((b for b in blocks if b[0] <= m.start() <= b[1]), None)
        if blk is None:                                              # outside MOTION.block: the innermost function body
            a = code.rfind('{', 0, m.start())
            while a >= 0 and _close(code, a) < m.start():
                a = code.rfind('{', 0, a)
            key = (recv, 'fn', a)
        else:
            key = (recv, 'block', blk[0])
        if key not in groups:
            groups[key] = {'recs': [], 'cursor': 0.0, 'win': blk[2] if blk else None}; order.append(key)
        G = groups[key]
        args = [a.strip() for a, _ in _split_top(nostr[m.end():end], ',', True)]
        kind = m.group(1)
        vi = 2 if kind == 'fromTo' else 1
        if kind == 'call':
            rec = {'kind': 'call', 'target': '(call)', 'props': {}, 'dur': 0.0, 'callbacks': {'call': args[0] if args else ''}, 'vars': {}}
            pos = args[2] if len(args) > 2 else None
        else:
            if len(args) <= vi:
                continue
            to = _obj_pairs(args[vi])
            frm = _obj_pairs(args[1]) if kind == 'fromTo' else None
            if to is None or (kind == 'fromTo' and frm is None):
                G['cursor'] = None                                   # vars held in a variable: this tween and the cursor are unknown
                continue
            props = {}
            for k, v in (frm or {}).items():
                if k not in TL_SPECIAL:
                    props.setdefault(k, {})['from'] = v
            for k, v in to.items():
                if k not in TL_SPECIAL:
                    props.setdefault(k, {})['from' if kind == 'from' else 'to'] = v
            dur = 0.0 if kind == 'set' else None if 'keyframes' in to else (0.5 if 'duration' not in to else _num(to['duration']))
            rep = _num(to['repeat']) if 'repeat' in to else 0.0
            rec = {'kind': kind, 'target': ' '.join(args[0].split()), 'props': props, 'dur': dur, 'repeat': rep, 'repeat_delay': _num(to.get('repeatDelay', '0')) or 0.0, 'keyframes': 'keyframes' in to,
                   'refresh': to.get('repeatRefresh') == 'true', 'irf': to.get('immediateRender') == 'false', 'callbacks': dict((k, to[k]) for k in TL_CALLBACKS if k in to), 'vars': to}
            pos = args[vi + 1] if len(args) > vi + 1 else None
        prev = G['recs'][-1] if G['recs'] else None
        start = None
        if pos is None:
            start = G['cursor']
        elif _num(pos) is not None:
            start = _num(pos)
        else:
            pm = re.match(r'''^['"`]\s*(<|>|\+=|-=)\s*([\d.]*)\s*['"`]$''', pos)
            if pm and prev is not None:
                off = 0.0 if pm.group(2) == '' else _num(pm.group(2))          # '<' alone is an offset of 0; '+=1.2.3' is not a number
                base = {'<': prev.get('start'), '>': prev.get('end'), '+=': G['cursor'], '-=': G['cursor']}[pm.group(1)]
                start = None if base is None or off is None else base + (-off if pm.group(1) == '-=' else off)
        rec.update({'start': start, 'win': G['win'], 'line': line_of(m.start()), 'first': prev is None, 'implicit': pos is None})
        rec['end'] = tween_end(rec)
        G['cursor'] = None if (G['cursor'] is None or rec['end'] is None) else max(G['cursor'], rec['end'])
        G['recs'].append(rec)
    return [groups[k]['recs'] for k in order]


def tween_end(r):
    """When a tween stops writing (its own timeline's seconds), None when its start, duration or repeat is not a number."""
    if r.get('start') is None or r.get('dur') is None:
        return None
    rep = r.get('repeat') or 0.0
    if rep < 0:
        return None
    return r['start'] + r['dur'] * (rep + 1) + (r.get('repeat_delay') or 0.0) * rep


def tween_hazards(recs):
    """Seek-order hazards among the tweens of ONE timeline -> [(record, code, message, hint)].
    A record: {kind: to|from|fromTo|set|call, target, props: {name: {from, to}}, start, dur, end, repeat, refresh, irf,
    win: [block start, block end] | None, first, callbacks: {name: source}, anc: [ancestor targets], hidden_css}.
    Measured with gsap 3.15 on a paused timeline set by totalTime(t, true), three ways (a cold seek, stepping from zero, a
    jump back from the end): each rule below names the difference that was measured."""
    out, flagged = [], set()
    timed = [r for r in recs if r.get('start') is not None and r.get('end') is not None]
    shared = lambda a, b: a['target'] == b['target'] and [p for p in a['props'] if p in b['props']]
    rel = lambda r: [p for p, v in r['props'].items() if _REL.match(str(v.get('to') if v.get('to') is not None else v.get('from') or ''))]

    def add(r, code, msg, hint):
        if (id(r), code) not in flagged:
            flagged.add((id(r), code)); out.append((r, code, msg, hint))
    for r in recs:
        if r['kind'] == 'call' or any(LAYOUT_READ.search(str(v)) for v in (r.get('callbacks') or {}).values()):
            cb = [k for k, v in (r.get('callbacks') or {}).items() if LAYOUT_READ.search(str(v))]
            if cb:
                add(r, 'tl_layout_read_in_callback', 'a layout measurement inside %s' % ', '.join(cb),
                    'a timeline callback never runs when the film clock sets the timeline (events are suppressed), and a layout read at the playhead depends on the frame before: measure once at build and draw from MOTION.onSeek')
        if r['kind'] == 'call':
            continue
        if r.get('refresh') and rel(r):
            add(r, 'tl_repeat_reads_start_again', 'repeatRefresh with a relative value on %s' % ', '.join(rel(r)),
                'each repeat reads its start again, so the value depends on how many repeats the seek passed (measured: 10 after a cold seek, 20 after stepping): give explicit values, or compute the cycle from t')
        rep = r.get('repeat')
        if rep is not None and rep != 0 and (rep != int(rep) or (rep < 0 and rep != -1)):
            add(r, 'tl_repeat_count', 'repeat: %g is %s' % (rep, 'negative' if rep < 0 else 'not a whole number'), 'a repeat is a whole number of extra cycles; any negative value never ends')
        elif rep and rep > 0 and r.get('win') and r['win'][1] is not None and r.get('end') is not None and r['end'] > r['win'][1] - r['win'][0] + 1e-6:
            add(r, 'tl_repeat_count', '%d repeats run to %.2f s, the block is %.2f s long' % (rep, r['end'], r['win'][1] - r['win'][0]), 'the block is hidden at its end: lower the count or lengthen the block')
        if r['kind'] == 'fromTo' and not r.get('keyframes'):       # keyframes carry their own end values
            lost = [k for k in _hides(dict((p, v.get('from')) for p, v in r['props'].items() if v.get('from') is not None))
                    if not (r['props'][k].get('to') is not None or (k in ('opacity', 'autoAlpha', 'visibility') and any(r['props'].get(x, {}).get('to') is not None for x in ('opacity', 'autoAlpha'))))]
            if lost:
                add(r, 'tl_hidden_end_no_opacity', 'the from-values hide %s (%s) and the to-values never bring it back' % (r['target'][:32], ', '.join(lost)),
                    'a property that is only in the from-values is set once and stays (measured: opacity 0 from the start of the tween on): put it in the to-values too')
        hide_now = (r['kind'] == 'set' or r.get('dur') == 0) and _hides(dict((p, v.get('to')) for p, v in r['props'].items()))
        if r.get('start') == 0 and hide_now:
            add(r, 'tl_zero_time_hide', 'an initial hide (%s) is a zero-duration write at time 0 of its timeline' % ', '.join(hide_now),
                'at time 0 a timeline that was never played has rendered nothing (measured: visible on the first visit, hidden after a jump back): author the hidden state in CSS or with MOTION.set at build')
    for b in timed:
        if b['kind'] == 'call':
            continue
        for a in timed:
            if a is b or a['kind'] == 'call' or not shared(a, b):
                continue
            props = ', '.join(shared(a, b))
            inside = a['start'] < b['start'] < a['end'] - TL_TOUCH_S and a['dur'] > 0   # b starts while a is writing
            if b['dur'] == 0:
                if inside:
                    add(b, 'tl_set_inside_tween', 'a zero-duration write of %s at %.2f s sits inside a tween that runs %.2f - %.2f s' % (props, b['start'], a['start'], a['end']),
                        'the write lasts one frame when stepping and wins on a cold seek (measured): move it to the end of the tween, or make the tween end there')
                continue
            if rel(b) and any(p in rel(b) for p in shared(a, b)) and a['start'] < b['end'] - TL_TOUCH_S and b['start'] < a['end'] - TL_TOUCH_S:
                add(b, 'tl_relative_overlap', 'a relative value on %s while another tween writes it (%.2f - %.2f s)' % (props, a['start'], a['end']),
                    'a relative value starts from whatever the property holds when the tween first renders (measured: 90 after a cold seek, 88.6 after stepping): write the end value itself')
            elif inside and b['kind'] in ('to', 'from'):
                add(b, 'tl_unstable_baseline', 'a %s() on %s starts at %.2f s, inside a tween that runs to %.2f s' % (b['kind'], props, b['start'], a['end']),
                    'its start value is read from the element at its first render, mid-flight of the other tween (measured: 59.2 after a cold seek, 58.4 after stepping): use fromTo with explicit values, after the other tween ends')
            elif inside and a['end'] <= b['start'] + TL_OVERLAP_S + 1e-9:
                add(b, 'tl_overlap_same_property', 'a tween on %s is still running (to %.2f s) when this one starts at %.2f s' % (props, a['end'], b['start']),
                    'for %.2f s two tweens write one property and the frame shows whichever rendered last (measured: a jump back shows the earlier one): start this one when the other ends' % (a['end'] - b['start']))
            if b['kind'] in ('from', 'fromTo') and not b.get('irf') and a['start'] < b['start'] and b['start'] > 0:
                add(b, 'tl_unstable_baseline', 'the from-values of this %s() on %s are written at build, before the tween that starts at %.2f s has run' % (b['kind'], props, a['start']),
                    'the first frame shows the later tween\'s start (measured: 50 where 0 belongs, and 0 after a jump back): add immediateRender: false')
    for c in timed:
        hidden_late = (c['kind'] == 'set' and _hides(dict((p, v.get('to')) for p, v in c['props'].items()))) or \
                      (c['kind'] in ('from', 'fromTo') and c.get('irf') and not c.get('hidden_css') and _hides(dict((p, v.get('from')) for p, v in c['props'].items() if v.get('from') is not None)))
        if not hidden_late:
            continue
        for a in timed:
            sel_a, sel_c = a['target'].strip('\'"`'), c['target'].strip('\'"`')
            child = (a['target'] in (c.get('anc') or [])) or (a['target'][:1] in '\'"`' and c['target'][:1] in '\'"`' and sel_a != sel_c and re.match(re.escape(sel_a) + r'\s*[ >]', sel_c))
            if a is c or not child or not any(p in VIS_PROPS for p in a['props']) or c['start'] < a['start'] or (c['kind'] == 'set' and c['start'] == a['start'] == 0):
                continue
            add(c, 'tl_child_visibility_order', '%s is hidden at %.2f s, its ancestor %s appears from %.2f s' % (c['target'][:32], c['start'], a['target'][:32], a['start']),
                'until its own tween starts the child shows in its authored state inside the visible ancestor: author it hidden (CSS, MOTION.set at build) or drop immediateRender: false on its entrance')
    return out


class _Pack(object):
    """The v5.3 rules. Mixed into Linter: every method here adds warnings through add()."""

    def _pack_js(self, js, rel, scene, line0=0):
        nostr = strip_js_comments(js)
        code = strip_js_strings(nostr)
        L = lambda idx: line0 + _line_of(nostr, idx)
        units = _glsl_units(nostr)
        clean = [(_blank_glsl_comments(t), parts) for t, parts in units]
        names, res = glsl_uniforms([t for t, _ in clean])
        for text, parts in clean:
            for off, c, msg, hint in glsl_findings(text, names, res):
                self.add(c, 'warning', rel, L(_unit_pos(parts, off)), msg, hint)
        self._draw_on(nostr, rel, L)
        for m in re.finditer(r'\bcrypto\s*\.\s*randomUUID\s*\(|\b(?:uuidv[1457]|nanoid)\s*\(', code):
            self.add('random_uuid', 'warning', rel, L(m.start()), '%s) gives every page load another identifier' % m.group(0).strip(),
                     'a random id changes every hash, sort and seed built on it (MOTION.block seeds its random numbers from the id): write the id, or derive it from an index')
        for m in re.finditer(r'''(?:\.(?:src|href)\s*=\s*|setAttribute\(\s*['"](?:src|href)['"]\s*,\s*|url\(\s*)(['"`])/(?!/)[^'"`\n]*\1''', nostr):
            self.add('server_root_path', 'warning', rel, L(m.start()), 'a path from the server root: %s' % m.group(0)[-48:],
                     'a file: page resolves /x from the drive root, so the asset is missing in the render: write the path relative to the scene (../broll/x.jpg)')
        for m in re.finditer(r'''(?:querySelector(?:All)?|matches|closest)\s*\(\s*(['"`])((?:(?!\1)[^\n])*)\1''', nostr):
            if not re.search(r'\[\s*style\s*(?:[*^$~|]?=|\])', m.group(2)):
                continue
            self.add('selector_matches_style_text', 'warning', rel, L(m.start()), 'a selector on the inline style attribute: %s' % ' '.join(m.group(0).split())[:60],
                     'frame(t) writes the style attribute again on each frame and the browser rewrites its text, so what the selector matches depends on the frame before: select by class, id or a data- attribute')
        # a 3D world built by an authored file (lib/world3d.js): the project pass holds it against film.json "workers"
        for m in ([] if getattr(self, '_in_lib', False) else re.finditer(r'(?<![\w$.])WORLD3D\s*\.\s*create\s*\(', code)):
            self._worlds.append((rel, L(m.start())))
        # an object literal with a literal start/end or t0/t1 pair, in an authored file (a kit's own selftest may hold a bad one)
        for m in ([] if getattr(self, '_in_lib', False) else re.finditer(r'\{[^{}]*\}', code)):
            body = nostr[m.start():m.end()]
            for a, b in (('start', 'end'), ('t0', 't1')):
                va, vb = re.search(r'(?<![\w.])%s\s*:\s*(-?[\d.]+)\s*[,}]' % a, body), re.search(r'(?<![\w.])%s\s*:\s*(-?[\d.]+)\s*[,}]' % b, body)
                if va and vb and _num(va.group(1)) is not None and _num(vb.group(1)) is not None and _num(vb.group(1)) <= _num(va.group(1)):
                    self.add('window_never_visible', 'warning', rel, L(m.start()), 'a window that ends at or before its start (%s: %s, %s: %s)' % (a, va.group(1), b, vb.group(1)),
                             'nothing with this window is ever drawn: swap the two times or remove the entry')
        for recs in tl_records(code, nostr, L):
            for r in recs:                                             # a child the scene's CSS already hides is hidden before its tween
                r['hidden_css'] = r['target'].strip('\'"`') in self._hidden_css
            for r, c, msg, hint in tween_hazards(recs):
                self.add(c, 'warning', rel, r['line'], msg, hint)

    def _draw_on(self, txt, rel, L, css_caps=()):
        for idx, what in draw_on_sites(txt, css_caps):
            self.add('draw_on_end_cap', 'warning', rel, L(idx), 'a capped stroke is hidden by its own dash offset (%s)' % what,
                     'the cap of the dash that begins where the path ends can show as a dot before the draw: give the dash a gap of the path plus two cap pads and a hidden offset of the path plus one pad, hide the stroke until its draw starts, or use a butt cap')

    def _pack_css(self, css, rel, L, base_dir=None, linked=None):
        """css: comments blanked. L(index) -> line. linked: the stylesheet's own folder when it is a linked file."""
        for m in re.finditer(r'\[\s*style\s*(?:[*^$~|]?=|\])', css):
            self.add('selector_matches_style_text', 'warning', rel, L(m.start()), 'a CSS selector on the inline style attribute: %s' % css[max(0, m.start() - 16):m.end() + 24].split('{')[0].strip()[:60],
                     'frame(t) writes the style attribute again on each frame and the browser rewrites its text: select by class, id or a data- attribute')
        for m in re.finditer(r'url\(\s*(?:([\'"])(/(?!/)[^\'"\n]*)\1|(/(?!/)[^\'")\s]*))\s*\)', css):      # a quoted path may hold spaces
            self.add('server_root_path', 'warning', rel, L(m.start()), 'a url() from the server root: %s' % (m.group(2) or m.group(3))[:60],
                     'a file: page resolves /x from the drive root: write the path relative to this file')
        for m in re.finditer(r'([^{}]*)\{([^{}]*)\}', css):
            body = m.group(2)
            if not re.search(r'(?:rotate(?:X|Y|3d)|translateZ|translate3d|scaleZ|scale3d|matrix3d|perspective)\s*\(|transform-style\s*:\s*preserve-3d', body):
                continue
            w, h = re.search(r'(?<![-\w])width\s*:\s*(\d+(?:\.\d+)?|\.\d+)px', body), re.search(r'(?<![-\w])height\s*:\s*(\d+(?:\.\d+)?|\.\d+)px', body)
            if w and h and float(w.group(1)) * float(h.group(1)) > STAGE_AREA_X * STAGE_W * STAGE_H:
                self.add('transform_3d_oversize', 'warning', rel, L(m.start(2)), '%s is %sx%s px under a 3D transform (more than %d stages)' % (' '.join(m.group(1).split())[-40:] or 'an inline style', w.group(1), h.group(1), STAGE_AREA_X),
                         'a 3D layer this large is rastered in tiles or at a lower scale, and software GL may drop tiles: shrink the element or move the 3D transform to a smaller wrapper')
        if linked:
            for m in re.finditer(r'url\(\s*(?:([\'"])([^\'"\n]+)\1|([^\'")\s]+))\s*\)', css):                 # a quoted path may hold spaces
                u = (m.group(2) or m.group(3)).strip()
                if not u or re.match(r'(?:[a-z][a-z0-9+.-]*:|#|/)', u, re.I):                                   # another scheme, a fragment, a root path
                    continue
                name = unquote(u.split('?')[0].split('#')[0])                                                   # my%20file.png is the file "my file.png"
                here, scene = os.path.normpath(os.path.join(linked, name)), os.path.normpath(os.path.join(base_dir or linked, name))
                if not os.path.exists(here):
                    hint = 'check the path relative to the stylesheet'
                    if os.path.exists(scene) and scene != here:
                        try:
                            hint = 'it exists beside the scene, but a url() in a stylesheet resolves from the stylesheet\'s own folder: move the file or write %s' % os.path.relpath(scene, linked).replace('\\', '/')
                        except ValueError:                           # another drive: there is no relative path to offer
                            hint = 'it exists beside the scene, but a url() in a stylesheet resolves from the stylesheet\'s own folder: move the file'
                    self.add('stylesheet_url_unresolved', 'warning', rel, L(m.start()), 'url(%s) is not found from the stylesheet\'s folder' % u[:60], hint)
        self._draw_on(css, rel, L)

    def _pack_html(self, html, rel, base_dir, css_all, inline_styles):
        self._hidden_css = set(' '.join(sel.split()) for m in re.finditer(r'([^{}]+)\{[^{}]*(?:opacity\s*:\s*0(?:\.0+)?\s*[;}]|visibility\s*:\s*hidden|display\s*:\s*none)', css_all + '}')
                               for sel in m.group(1).split(','))
        for attrs, content, start in _blocks(html, 'style'):
            self._pack_css(strip_css_comments(content), rel, lambda i, s=start: _line_of(html, s + i))
        for idx, st in inline_styles:
            self._pack_css('inline-style{%s}' % st, rel, lambda i, s=idx: _line_of(html, s))
        # shapes written in the page's own markup (scripts, style blocks and comments are read elsewhere, or not at all)
        blank = lambda m: re.sub(r'[^\n]', ' ', m.group(0))
        markup = re.sub(r'<(script|style)\b[^>]*>.*?</\1\s*>', blank, re.sub(r'<!--.*?-->', blank, html, flags=re.S), flags=re.S | re.I)
        self._draw_on(markup, rel, lambda i: _line_of(markup, i),
                      css_caps=[m.group(1) for m in re.finditer(r'\.([A-Za-z_][\w-]*)\s*\{[^{}]*stroke-linecap\s*:\s*(?:round|square)', css_all)])
        for m in re.finditer(r'<(?:img|script|link|source|image|use)\b[^>]*?\s(?:src|href|xlink:href)\s*=\s*["\'](/(?!/)[^"\']*)["\']', html, flags=re.I):
            self.add('server_root_path', 'warning', rel, _line_of(html, m.start()), 'a path from the server root: %s' % m.group(1)[:60],
                     'a file: page resolves /x from the drive root, so the asset is missing in the render: write the path relative to the scene')
        # linked stylesheets: read for the rules of this pack; a url() inside one resolves from the stylesheet's own folder
        for m in re.finditer(r'<link\b[^>]*>', html, flags=re.I):
            tag = m.group(0)
            href = re.search(r'\bhref\s*=\s*["\']([^"\']+)["\']', tag, re.I)
            if 'stylesheet' not in tag.lower() or not href or re.match(r'(?:https?:)?//', href.group(1)):
                continue
            p = os.path.normpath(os.path.join(base_dir, href.group(1).split('?')[0]))
            if not os.path.isfile(p):
                continue
            raw = open(p, encoding='utf-8', errors='replace').read()
            css = strip_css_comments(raw)
            try:
                srel = os.path.relpath(p, self.project) if self.project else os.path.basename(p)
            except ValueError:                                       # a stylesheet on another drive than the project
                srel = os.path.basename(p)
            self._lines[srel] = raw.split('\n')
            self._pack_css(css, srel, lambda i, c=css: _line_of(c, i), base_dir=base_dir, linked=os.path.dirname(p))
            self.unread.append((href.group(1), 'stylesheet: read for url(), root paths, style selectors, 3D size and draw-on only'))
            for im in re.finditer(r'@import\s+(?:url\(\s*)?["\']?([^"\')\s;]+)', css):
                self.unread.append((im.group(1), 'imported by %s' % href.group(1)))
        # the animation library must be loaded before anything uses it
        tags = [(m.start(), m.group(1), m.group(2)) for m in re.finditer(r'<script\b([^>]*)>(.*?)</script\s*>', html, flags=re.S | re.I)]
        gsap_at = next((i for i, (_, a, _) in enumerate(tags) if re.search(r'\bsrc\s*=\s*["\'][^"\']*\bgsap\b[^"\']*["\']', a)), None)
        motion_at = next((i for i, (_, a, _) in enumerate(tags) if re.search(r'\bsrc\s*=\s*["\'][^"\']*lib/motion\.js', a)), None)
        for i, (pos, attrs, body) in enumerate(tags):
            src = re.search(r'\bsrc\s*=\s*["\']([^"\']+)["\']', attrs)
            line = _line_of(html, pos)
            if src and re.search(r'\bgsap\b|lib/[\w-]+\.js', src.group(1)) and re.search(r'\b(?:async|defer)\b', attrs):
                self.add('tl_library_before_load', 'warning', rel, line, '%s is loaded with async or defer' % src.group(1)[-40:],
                         'the scripts of a scene run in document order, each finished before the next: drop the attribute')
            if src and gsap_at is not None and i < gsap_at and re.search(r'lib/motion\.js', src.group(1)):
                self.add('tl_library_before_load', 'warning', rel, line, 'lib/motion.js is loaded before gsap', 'put the gsap script first: motion.js stops with an error when gsap is not there')
            if not src and body.strip() and re.match(r'^\s*(?:type\s*=\s*["\']text/javascript["\'])?\s*$', re.sub(r'\b(?:id|nonce)\s*=\s*["\'][^"\']*["\']', '', attrs)):
                used = strip_js_strings(strip_js_comments(body))
                for name, at in (('gsap', gsap_at), ('MOTION', motion_at)):
                    um = re.search(r'(?<![\w.$])%s\s*\.' % name, used)
                    if um and at is not None and i < at:
                        self.add('tl_library_before_load', 'warning', rel, line + used.count('\n', 0, um.start()), '%s is used %d script(s) before the one that loads it' % (name, at - i),
                                 'move this script below the library, as the scene template has it')

    def _pack_project(self, clips):
        """A seq shot longer than its source, and shot windows that can never be seen: read from out/timeline.json, which the
        plan stage writes before the lint runs. Absent file: nothing to check."""
        tp = os.path.join(self.project, 'out', 'timeline.json')
        if not os.path.exists(tp):
            return
        try:
            tl = json.load(open(tp, encoding='utf-8'))
        except ValueError:
            return
        shots = [s for s in (tl.get('shots') if isinstance(tl, dict) else None) or [] if isinstance(s, dict)]
        where = self._shot_lines([s.get('clip') for s in shots])
        for i, s in enumerate(shots):
            t0, t1, name = s.get('t0'), s.get('t1'), s.get('clip')
            # the shot's own line in scenes/shots.js when it can be found (a lint-allow comment there waives it), else the timeline
            file, line = ('scenes/shots.js', where[i]) if where else ('out/timeline.json', 1)
            if not typeof_number(t0) or not typeof_number(t1):
                continue
            if t1 <= t0:
                self.add('window_never_visible', 'warning', file, line, 'shot %d (%s) runs %.2f - %.2f s: it ends at or before its start' % (i + 1, name, t0, t1), 'nothing of this shot is ever drawn: fix its t0 / t1 in scenes/shots.js')
                continue
            c = (clips or {}).get(name) or {}
            p = s.get('play') if isinstance(s.get('play'), dict) else {}
            if not isinstance(c, dict) or c.get('kind') != 'seq' or p.get('map') or p.get('loop') or isinstance(p.get('rate'), list) or typeof_number(s.get('hold')):
                continue
            try:
                frames, fps, rate = int(c.get('frames') or 0), float(c.get('fps') or 30), float(p.get('rate') or 1)
                n = min(frames, int(p.get('to') or frames)) - int(p.get('from') or 1) + 1
                at = float(p['at'] if p.get('at') is not None else t0)
            except (TypeError, ValueError):
                continue
            if n <= 0 or fps <= 0 or rate <= 0:
                continue
            source, slot = n / fps / rate, t1 - at
            if slot - source > SLOT_TOLERANCE_S:
                # the hold fraction that starts where the frames run out (gates/hold_gate.py takes 0.3 to 0.95)
                frac = min(0.95, max(0.3, int((at + source - t0) / (t1 - t0) * 100 + 0.999) / 100.0))
                self.add('footage_slot_exceeds_source', 'warning', file, line, 'shot %d plays seq %s for %.2f s; its %d frames last %.2f s at x%g, so the last frame is held %.2f s' % (i + 1, name, slot, n, source, rate, slot - source),
                         'when the last frame is a settled screen that is meant to hold, say so on the shot (hold: %.2f); a frame that stops mid-action reads as a freeze: end the shot when the source ends, slow the rate, or loop a settled stretch (play.loop)' % frac)

    def _shot_lines(self, names):
        """The line of every shot in scenes/shots.js, when the file writes its shots one `clip: '<name>'` after another in the
        timeline's order (the usual hand-written edit): a finding then points at its shot and a lint-allow comment there
        waives it. Else None, and the findings point at line 1."""
        p = os.path.join(self.project, 'scenes', 'shots.js')
        if not names or not os.path.isfile(p):
            return None
        raw = open(p, encoding='utf-8', errors='replace').read()
        src = strip_js_comments(raw)
        found = [(m.group(1), _line_of(src, m.start())) for m in re.finditer(r'\bclip\s*:\s*[\'"]([^\'"\n]+)[\'"]', src)]
        if [n for n, _ in found] != list(names):
            return None
        self._lines['scenes/shots.js'] = raw.split('\n')
        return [ln for _, ln in found]


def typeof_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ---------------------------------------------------------------------------------------------- the linter
class Linter(_Pack):
    def __init__(self, profile='v3', project=None, verbose=False):
        self.profile = profile
        self.project = os.path.abspath(project) if project else None
        self.verbose = verbose
        self.findings = []
        self._seen = set()
        self._lines = {}                 # file -> its source lines, for the lint-allow comments of the v5.3 pack
        self._hidden_css = set()
        self._worlds = []                # (file, line) of every WORLD3D.create( in an authored file, for the project pass
        self.unread = []                 # (linked file, why it was not linted)

    # ---- emit
    def add(self, code, sev, file, line, message, hint, snippet=''):
        key = (code, sev, file, line, message)
        if key in self._seen:
            return
        self._seen.add(key)
        f = {'code': code, 'severity': sev, 'file': file, 'line': line, 'message': message, 'hint': hint, 'snippet': snippet.strip()[:120]}
        if code in PACK and sev == 'warning':
            f['pack'] = '5.3'
            src = self._lines.get(file) or []
            for ln in (line, line - 1):
                m = ALLOW_RE.search(src[ln - 1]) if 0 < ln <= len(src) else None
                if m and code in [c.split()[0] for c in m.group(1).split(',') if c.split()]:      # the first word of each entry: a reason may follow
                    f['severity'], f['message'] = 'info', message + ' (allowed by a lint-allow comment)'
                    break
        self.findings.append(f)

    def seek_sev(self, default):
        """v2 b-roll scenes use transitions and __start() by design: downgrade seekability rules to info."""
        return 'info' if self.profile == 'v2' else default

    # ---- entry points
    def lint_file(self, path):
        src = open(path, encoding='utf-8', errors='replace').read()
        rel = os.path.relpath(path, self.project) if self.project else os.path.basename(path)
        self._lines[rel] = src.split('\n')
        is_html = path.lower().endswith(('.html', '.htm'))
        self._in_lib = not is_html and bool(re.search(r'[\\/]lib[\\/][^\\/]+$', os.path.abspath(path)))   # a kit file, not an authored one
        if is_html:
            self.lint_html(src, rel, os.path.dirname(os.path.abspath(path)))
        else:
            self.lint_js(src, rel, scene=False)
        self._will_change(src, rel, is_html)

    def _will_change(self, src, rel, is_html):
        """will_change_layer: a layer promoted by `will-change` rasters at a scale the compositor picks from how its
        transform changed, so a cold seek and a stepped run (or two renders under load) raster its glyphs differently.
        Measured on the fictional sample: a frosted panel's text 46/76 frames apart run to run, a gliding title line
        at 43 dB, a call-out circle composited as its own transform layer. Blur, backdrop-filter and canvases get a
        surface anyway; nothing in a frame(t) scene needs the hint. Clearing it (`auto`, empty) is allowed. Comments
        are stripped first; strings stay because a lib may build its CSS in a template string."""
        if is_html:
            txt = re.sub(r'<!--.*?-->', lambda m: re.sub(r'[^\n]', ' ', m.group(0)), src, flags=re.S)
            for tag, strip in (('style', strip_css_comments), ('script', strip_js_comments)):
                for _, content, start in _blocks(txt, tag):
                    txt = txt[:start] + strip(content) + txt[start + len(content):]
        else:
            txt = strip_js_comments(src)
        Q = r"""'[^'\n]*'|"[^"\n]*"|`[^`\n]*`"""
        for m in re.finditer(r"""will-change\s*:\s*([^;}"'`\n]*)|\.willChange\s*=\s*(%s|[^;,}\n]*)|\bwillChange\s*:\s*(%s|[^,}\n]*)""" % (Q, Q), txt):
            val = (m.group(1) or m.group(2) or m.group(3) or '').strip().strip('\'"` ').strip().lower()
            if val in ('', 'auto'):
                continue
            self.add('will_change_layer', 'error', rel, _line_of(txt, m.start()), 'will-change (%s) promotes a layer whose raster scale depends on history' % val[:40],
                     'delete the hint: blur, backdrop-filter and canvases are composited anyway, and a promoted layer rasters its glyphs differently after a cold seek than after thirty steps')

    def _dash_stroke(self, txt, rel):
        """dash_nonscaling_stroke: a path drawn on by animating stroke-dashoffset must not carry vector-effect: non-scaling-stroke.
        The dash length is measured in user units and the dashoffset is animated in the same units; non-scaling-stroke makes
        the browser scale the stroke pattern by the inverse of the path's transform, so on any scaled path the dash no
        longer equals the measured length and the draw-on stops part-way (or overshoots). Seen on an icon draw-on: the
        stroke froze at ~70 %. Judged per authored file: both tokens live, outside comments."""
        dash = re.search(r'stroke-dashoffset|strokeDashoffset', txt)
        nss = re.search(r'vector-effect\s*[:=]\s*["\']?\s*non-scaling-stroke|vectorEffect\s*=\s*["\']non-scaling-stroke|setAttribute\(\s*["\']vector-effect["\']\s*,\s*["\']non-scaling-stroke', txt)
        if dash and nss:
            self.add('dash_nonscaling_stroke', 'error', rel, _line_of(txt, nss.start()),
                     'a stroke-dashoffset draw-on shares the file with vector-effect: non-scaling-stroke',
                     'drop non-scaling-stroke on every path that draws on (or scale the dash length by the path transform): the dash is in user units and stops part-way otherwise')

    def lint_html(self, html, rel, base_dir):
        lines = html.count('\n') + 1
        if lines > MAX_SCENE_LINES:
            self.add('scene_over_line_limit', 'warning', rel, 1,
                     '%d lines (> %d)' % (lines, MAX_SCENE_LINES),
                     'move shared helpers into lib/*.js; a scene should be a short frame(t) over the libraries')
        self._markup(html, rel)
        styles = _blocks(html, 'style')
        css_all = '\n'.join(strip_css_comments(c) for _, c, _ in styles)
        inline_styles = [(m.start(1), m.group(1)) for m in re.finditer(r'\sstyle\s*=\s*"([^"]*)"', html)]
        self._css_rules(html, rel, styles, inline_styles)
        self._media_markup(html, rel, base_dir)
        self._pack_html(html, rel, base_dir, css_all, inline_styles)
        scripts = _blocks(html, 'script')
        inline_js = []
        for attrs, content, start in scripts:
            if re.search(r'\btype\s*=\s*["\'][^"\']*(?:shader|glsl|x-vertex|x-fragment)', attrs, re.I):
                # a shading-language block (v5.3): read as a shader, never as JavaScript
                text = _blank_glsl_comments(content)
                names, res = glsl_uniforms([text])
                for off, c, msg, hint in glsl_findings(text, names, res):
                    self.add(c, 'warning', rel, _line_of(html, start + off), msg, hint)
                continue
            m = re.search(r'\bsrc\s*=\s*["\']([^"\']+)["\']', attrs)
            if m:
                src_path = m.group(1)
                if re.match(r'https?://', src_path):
                    self.add('remote_ref', 'error', rel, _line_of(html, start), '<script src> loads from the network: ' + src_path,
                             'npm i the library and load it from node_modules by relative path — a render must not depend on the network')
                else:
                    p = os.path.normpath(os.path.join(base_dir, src_path.split('?')[0]))
                    if not os.path.exists(p):
                        # a file the kit generates is named with the command that writes it (v5.3): before the first build a
                        # scene's data files are not there yet, and "check the path" sends the reader the wrong way
                        name = os.path.basename(p)
                        maker = ('npm install --prefix . puppeteer gsap three d3-delaunay, in the project folder' if 'node_modules' in src_path
                                 else 'python tools/skin_apply.py <the skin film.json names> (the build runs it)' if name == 'skin_data.js'
                                 else 'python gen_vo_multivoice.py' if name.startswith('timing_')
                                 else 'python extract_clips.py' if name == 'clips.js'
                                 else 'node export_timeline.js scenes/timing_<name>_data.js scenes/shots.js (the build runs it)'
                                 if name in ('events_data.js', 'claims_data.js', 'blank_areas_data.js', 'film_cfg_data.js', 'seams_data.js')
                                 else 'node scenes/lib/captions.js scenes/timing_<name>_data.js scenes/captions.json --out out/caption_groups.json '
                                      '--js scenes/captions_data.js (the build runs it)' if name == 'captions_data.js'
                                 else None)
                        self.add('asset_file_not_found', 'error', rel, _line_of(html, start), 'script not found: ' + src_path,
                                 'not made yet, it is written by: %s. If the file is there, check the path relative to the scene file' % maker
                                 if maker else 'check the path relative to the scene file')
                continue
            if content.strip():
                inline_js.append((content, _line_of(html, start) - 1))
        joined = '\n'.join(c for c, _ in inline_js)
        self._render_contract(joined, rel)
        for content, line0 in inline_js:
            self.lint_js(content, rel, scene=True, line0=line0)
            self._js_syntax(content, rel, line0)
        self._fonts(html, rel, css_all, inline_styles, base_dir)
        self._dash_stroke(css_all + '\n' + ' '.join(v for _, v in inline_styles) + '\n' + strip_js_strings(strip_js_comments(joined)) + '\n' + strip_js_comments(joined), rel)
        self._transform_conflicts(css_all, joined, rel)
        self._perf(css_all, inline_styles, rel)

    # ---- JS rules (scene inline scripts and lib/*.js)
    def lint_js(self, js, rel, scene, line0=0):
        code = strip_js_strings(strip_js_comments(js))
        if not scene:
            self._dash_stroke(strip_js_comments(js), rel)
        L = lambda idx: line0 + _line_of(code, idx)
        for pat, label in ((r'\bMath\.random\s*\(', 'Math.random()'), (r'\bDate\.now\s*\(', 'Date.now()'),
                           (r'\bnew\s+Date\s*\(\s*\)', 'new Date()'), (r'\bperformance\.now\s*\(', 'performance.now()'),
                           (r'\bcrypto\.getRandomValues\s*\(', 'crypto.getRandomValues()')):
            for m in re.finditer(pat, code):
                self.add('clock_or_random_in_scene', 'error', rel, L(m.start()), label + ' makes frames depend on something other than t',
                         'derive every value from t; for noise use a seeded generator (see lib/vfx.js seeded noise) — new Date(fixedTimestamp) is fine')
        if re.search(r'\bfunction\s+(rnd|rand|seed\w*|mulberry32|lcg|xorshift\w*)\s*\(|\b(rnd|seeded\w*)\s*=\s*\(?\w*\)?\s*=>', code):
            self.add('seeded_random_helper', 'info', rel, line0 + 1, 'a seeded random helper is defined (fine: same seed, same frames)', '')
        for m in re.finditer(r'\b(fetch|XMLHttpRequest|WebSocket|navigator\.sendBeacon|importScripts)\s*\(', code):
            self.add('fetch_mid_render', 'error', rel, L(m.start()), m.group(1) + '() during a render is a race the frame cannot wait for',
                     'load every asset through <script src>, <img src> or the footage lane (decode Promises) before frame 0')
        allowed = self._preview_ranges(code) if scene else []
        for m in re.finditer(r'\b(setTimeout|setInterval|requestAnimationFrame)\s*\(', code):
            if any(a <= m.start() < b for a, b in allowed):
                continue
            self.add('wall_clock_scheduler', self.seek_sev('error'), rel, L(m.start()),
                     m.group(1) + ' runs on wall-clock time, not on the film clock',
                     'only the preview branch `if (!RENDER) { ... requestAnimationFrame(loop) }` may schedule; everything else is frame(t)')
        # animation-library timelines must be mounted paused and driven by the clock (lib/motion.js MOTION.block + MOTION.seek);
        # a tween created on the global timeline, a ticker callback or an endless repeat advances on wall time, not on t
        for pat, label, hint in ((r'\bgsap\.(to|from|fromTo|set|delayedCall)\s*\(', 'a tween on the global timeline',
                                  'build tweens on the block timeline: MOTION.block(id, (tl, el) => tl.fromTo(...), {start, end})'),
                                 (r'\bgsap\.ticker\.add\s*\(', 'a ticker callback', 'the ticker never runs a film; every value comes from MOTION.seek(t)'),
                                 (r'\brepeat\s*:\s*-1\b', 'an endless repeat', 'give the loop a finite count and a start/end window, or compute the cycle from t'),
                                 (r'\b(tl|timeline|tween|master)\w*\.(play|resume|restart|reverse)\s*\(', 'a timeline play control', 'timelines are set with totalTime(t, true) by MOTION.seek; never played')):
            for m in re.finditer(pat, code):
                self.add('timeline_autoplay', 'error', rel, L(m.start()), label + ' (%s) is not driven by the film clock' % m.group(0).strip(), hint)
        for m in re.finditer(r'\.(play|pause|load)\s*\(\s*\)|\.currentTime\s*=', code):
            if re.search(r'\w*(tl|timeline|block|tween|anim)\w*\.(play|pause)\s*\(\s*\)$', code[max(0, m.start() - 32):m.end()], re.I):
                continue   # tl.pause() / globalTimeline.pause() create paused timelines; tl.play() is caught above as autoplay
            if re.search(r'\.fonts\.load\s*\($', code[max(0, m.start() - 24):m.start() + len(m.group(0).split('(')[0]) + 1]):
                continue   # document.fonts.load('400 22px Body') settles glyph metrics before mount: a font request, not media control
            ns = re.search(r'(?<![\w$.])([A-Z][A-Z0-9_]*)$', code[max(0, m.start() - 24):m.start()]) if m.group(1) == 'load' else None
            if ns and not re.search(r'(?<![\w$.])%s\s*\.\s*(?:src|currentTime|play|pause|volume|muted|playbackRate)\b' % re.escape(ns.group(1)), code) \
                    and not re.search(r'(?<![\w$.])%s\s*=\s*(?:new\s+Audio\b|(?:[\w$]+\s*\.\s*)+(?:createElement|querySelector|querySelectorAll|getElementById)\s*\()' % re.escape(ns.group(1)), code):
                continue   # KIT.load(): a library's own loader on its upper-case namespace (v5.3). A name the same script uses as a
                           # media element (VID.src = …, VID.play()) or binds to an element (VID = new Audio(…), VID =
                           # document.createElement(…), and the same with querySelector, querySelectorAll or getElementById)
                           # is not a namespace and still fails
            self.add('media_driven_by_script', 'error', rel, L(m.start()), 'the script drives a media element (%s), which the film clock cannot set' % m.group(0).strip(),
                     'use extracted JPEG frames via lib/footage.js (seq clips) — sound is mixed by build_film.py')
        for m in re.finditer(r'(\.src\s*=|\.setAttribute\s*\(\s*[\'"]src[\'"])[^;\n]*', code):
            stmt = code[m.start():m.end()]
            nxt = code[m.end():m.end() + 160]
            if 'decode(' not in stmt and 'decode(' not in nxt.split('}')[0]:
                self.add('img_without_decode', 'warning', rel, L(m.start()), 'an image src is set without awaiting img.decode()',
                         'push img.decode() into the pending list that __seek/__step return (lib/footage.js setSrc does this)')
        frame_body = self._function_body(code, 'frame')
        for m in re.finditer(r'\.style\.(width|height|top|left)\s*=', code):
            in_frame = frame_body and frame_body[0] <= m.start() < frame_body[1]
            sev = 'warning' if (in_frame and m.group(1) in ('width', 'height')) else 'info'
            self.add('layout_property_motion', sev, rel, L(m.start()), 'per-frame .style.%s assignment' % m.group(1),
                     'prefer transform: translate()/scale() for sub-pixel smooth motion (G.applyCam, rise); layout properties reflow')
        self._gl_rules(strip_js_comments(js), code, rel, L, frame_body)
        self._pack_js(js, rel, scene, line0)

    def _gl_rules(self, nostr, code, rel, L, frame_body):
        """GL layer + mount-time publishing rules. `nostr` keeps string contents (selectors, effect names), `code` does not."""
        owner = rel.replace('\\', '/').endswith(GL_OWNERS) or os.path.basename(rel) in GL_OWNER_FILES
        if not owner:
            for m in re.finditer(r'getContext\s*\(\s*[\'"](webgl2?|experimental-webgl)[\'"]', nostr):
                self.add('gl_context_owner', 'error', rel, L(m.start()), 'a %s context outside %s' % (m.group(1), ' / '.join(GL_OWNERS)),
                         'one GL owner per scene: draw through GL.* (lib/shaders.js), T3D.* (lib/title3d.js), REEL.blob (lib/reel.js) or the 3D world kit (lib/world3d.js with lib/filmback.js); hand three.js output to GL.texture as a canvas')
        for m in re.finditer(r'\bGL\s*\.\s*(pass|chain)\s*\(', nostr):
            args = _call_args(nostr, m.end())
            if FOOTAGE_RE.search(args):
                self.add('finishing_on_footage', 'error', rel, L(m.start()), 'finishing on the footage lane: GL.%s(%s)' % (m.group(1), ' '.join(args.split())[:50]),
                         'vignette / grain / bloom / aberration belong to recreated cards only; product pixels are evidence (GL.pass throws on a footage texture at run time too)')
        for m in re.finditer(r'\bFILMBACK\s*\.\s*create\s*\(', nostr):       # v5.3: the film back of the 3D world kit (lib/filmback.js)
            args = _call_args(nostr, m.end())
            if FOOTAGE_RE.search(args):
                self.add('finishing_on_footage', 'error', rel, L(m.start()), 'finishing on the footage lane: FILMBACK.create(%s)' % ' '.join(args.split())[:50],
                         'the film back develops a 3D world or a drawn canvas; grain, bloom and blur do not go on product pixels (FILMBACK.create throws on a source inside the lane at run time too)')
        for m in re.finditer(r'\bGL\s*\.\s*cutTransition\s*\(', nostr):
            args = _call_args(nostr, m.end())
            dm = re.search(r'\bdur\s*:\s*([\d.]+)', args)
            nm = re.search(r'\bname\s*:\s*[\'"](\w+)[\'"]', args)
            dur = float(dm.group(1)) if dm else GL_DUR.get(nm.group(1) if nm else '', GL_FOOTAGE_MAX_S)
            sides = re.findall(r'\b(?:from|to)\s*:\s*((?:(?!\bfrom\s*:|\bto\s*:|\bparams\s*:|\bpasses\s*:).)*)', args, flags=re.S)
            over_footage = any(FOOTAGE_RE.search(s) for s in sides)
            if over_footage and dur > GL_FOOTAGE_MAX_S + 1e-9:
                self.add('gl_transition_over_footage', 'error', rel, L(m.start()), 'GL.cutTransition %s%.2f s passes over the footage lane (max %.1f s)' %
                         ((nm.group(1) + ' ') if nm else '', dur, GL_FOOTAGE_MAX_S),
                         'a transition may pass over product pixels only inside a declared seam window <= 0.5 s: shorten dur or put the leak/iris between recreated cards')
        for m in re.finditer(r'__sync\s*\.\s*push\s*\(', code):
            in_frame = frame_body and frame_body[0] <= m.start() < frame_body[1]
            head = code[max(0, m.start() - 400):m.start()]
            in_seek = bool(re.search(r'window\.__(seek|step)\s*=[^;]*$', head, flags=re.S))
            if in_frame or in_seek:
                self.add('sync_push_in_frame', 'error', rel, L(m.start()), 'window.__sync.push inside %s' % ('frame(t)' if in_frame else '__seek/__step'),
                         'publish sync points once at mount (block.sync(), publishSync) so export_timeline.js sees the same list every run')
        for m in re.finditer(r'\bimport\s*\(\s*([^)]*)\)', nostr):
            arg = m.group(1).strip()
            if re.match(r'[\'"]https?://', arg):
                self.add('remote_ref', 'error', rel, L(m.start()), 'dynamic import from the network: ' + arg[:70], 'npm i the library and import it from node_modules by relative path')
            elif not re.match(r'[\'"][^\'"]+[\'"]$', arg) and not owner:      # lib/title3d.js resolves its literal default against document.baseURI itself
                self.add('dynamic_import', 'error', rel, L(m.start()), 'import(%s) is not a string literal' % arg[:40],
                         "import('../node_modules/three/build/three.module.js') — a fixed relative path the renderer can resolve from file://")
        for m in re.finditer(r'^\s*import\b[^;\n]*\bfrom\s+[\'"](https?://[^\'"]+)[\'"]', nostr, flags=re.M):
            self.add('remote_ref', 'error', rel, L(m.start()), 'module import from the network: ' + m.group(1)[:70], 'import from node_modules by relative path')

    def _function_body(self, code, name):
        m = re.search(r'\bfunction\s+%s\s*\([^)]*\)\s*\{' % re.escape(name), code)
        if not m:
            return None
        end = _brace_block(code, m.end() - 1)
        return (m.start(), end if end > 0 else len(code))

    def _preview_ranges(self, code):
        """Regions where wall-clock scheduling is legitimate: the body of function loop() and `if (!RENDER)` blocks."""
        ranges = []
        fb = self._function_body(code, 'loop')
        if fb:
            ranges.append(fb)
        for m in re.finditer(r'\bif\s*\(\s*!\s*RENDER\s*\)', code):
            rest = code[m.end():]
            if re.match(r'\s*\{', rest):
                end = _brace_block(code, m.end())
                ranges.append((m.start(), end if end > 0 else len(code)))
            else:
                semi = code.find(';', m.end())
                ranges.append((m.start(), semi if semi > 0 else len(code)))
        return ranges

    def _render_contract(self, js, rel):
        if self.profile == 'v2':
            need = {'window.__start': r'window\.__start\s*=', '?render test': r'\[\?&\]render|[?&]render|location\.search'}
        else:
            need = {'window.__seek': r'window\.__seek\s*=', 'window.__step': r'window\.__step\s*=',
                    'window.__total': r'window\.__total\s*=', "body 'pre' class gate": r"classList\.(add|remove)\(\s*['\"]pre['\"]",
                    '?render test': r'\[\?&\]render|[?&]render'}
        miss = [k for k, p in need.items() if not re.search(p, js)]
        if miss:
            self.add('missing_render_contract', 'error', rel, 1, 'render contract incomplete: missing ' + ', '.join(miss),
                     'copy the contract block from film.example.html (RENDER flag, __seek/__step/__total, body.pre)')

    def _js_syntax(self, js, rel, line0):
        fd, tmp = tempfile.mkstemp(suffix='.js', prefix='lint_')
        try:
            if js in _SYNTAX_SEEN:                           # the same script text was checked in this run: same answer
                code, err = _SYNTAX_SEEN[js]
            else:
                with os.fdopen(fd, 'w', encoding='utf-8') as f:
                    f.write(js)
                fd = None
                r = subprocess.run(['node', '--check', tmp], capture_output=True, text=True, timeout=20)
                code, err = _SYNTAX_SEEN.setdefault(js, (r.returncode, r.stderr))
            if code != 0:
                m = re.search(r':(\d+)\n', err)
                line = line0 + (int(m.group(1)) if m else 1)
                msg = [l for l in err.splitlines() if l.startswith('SyntaxError')]
                self.add('js_syntax_error', 'error', rel, line, (msg[0] if msg else 'node --check failed'), 'fix the script; a parse error blanks the whole scene')
        except (OSError, subprocess.TimeoutExpired) as e:
            self.add('js_syntax_error', 'info', rel, line0 + 1, 'node --check skipped: %s' % type(e).__name__, 'install node to enable syntax checks')
        finally:
            try:
                if fd is not None:
                    os.close(fd)
                os.remove(tmp)
            except OSError:
                pass

    # ---- CSS rules
    def _css_rules(self, html, rel, styles, inline_styles):
        for attrs, content, start in styles:
            css = strip_css_comments(content)
            L = lambda idx: _line_of(html, start + idx)
            for m in re.finditer(r'(?<![-\w])transition(?:-property|-duration)?\s*:\s*([^;}]+)', css):
                if m.group(1).strip().lower() not in ('none', '0s', 'none 0s'):
                    self.add('transition_declared_in_css', self.seek_sev('error'), rel, L(m.start()), 'CSS transition is not seekable: ' + m.group(0).strip()[:60],
                             'drive the property from t with G.rmp / G.EZ / G.EIO / G.fadeInOut inside frame(t)')
            for m in re.finditer(r'(?<![-\w])animation(?:-name)?\s*:\s*([^;}]+)|@keyframes\b', css):
                if m.group(1) is None or m.group(1).strip().lower() != 'none':
                    self.add('css_animation_present', self.seek_sev('error'), rel, L(m.start()), 'CSS animation / @keyframes runs on wall-clock time',
                             'express the motion as a function of t (frame(t)); the renderer steps frames, it never waits')
            for m in re.finditer(r'(html|body|#stage)\s*(?:,\s*(?:html|body|#stage)\s*)*\{([^}]*)\}', css):
                body = m.group(2)
                z = re.search(r'(?<![-\w])zoom\s*:\s*([^;]+)', body)
                if z and z.group(1).strip() not in ('1', 'normal', '100%'):
                    self.add('root_css_zoom', 'error', rel, L(m.start()), 'CSS zoom on %s paints outside the 1280x720 capture' % m.group(1),
                             'scale with transform on an inner element; keep html/body/#stage at 1280x720')
                w = re.search(r'(?<![-\w])width\s*:\s*(\d+)px', body); h = re.search(r'(?<![-\w])height\s*:\s*(\d+)px', body)
                if (w and int(w.group(1)) != STAGE_W) or (h and int(h.group(1)) != STAGE_H):
                    self.add('stage_size_differs_from_capture', 'warning', rel, L(m.start()),
                             '%s is %sx%s, the renderer captures %dx%d' % (m.group(1), w.group(1) if w else '?', h.group(1) if h else '?', STAGE_W, STAGE_H),
                             'author at 1280x720 (DPR 1.5 → 1920x1080); render_frames.js clips to that stage')
            self._stage_background(css, rel, L)
            self._fullframe_overlays(css, html, rel, L)
            for m in re.finditer(r'z-index\s*:\s*-\d+', css):
                self.add('z_index_below_zero', 'warning', rel, L(m.start()), m.group(0) + ' hides the element behind an opaque root', 'stack with positive z-index inside #stage')
            opens, closes = css.count('{'), css.count('}')
            if opens != closes:
                self.add('css_brace_balance', 'warning', rel, L(0), 'unbalanced braces in <style> (%d { vs %d })' % (opens, closes), 'a stray brace silently drops every later rule')
        for idx, st in inline_styles:
            L = _line_of(html, idx)
            if re.search(r'(?<![-\w])transition\s*:\s*(?!none)', st):
                self.add('transition_declared_in_css', self.seek_sev('error'), rel, L, 'inline transition is not seekable', 'drive it from t')
            if re.search(r'(?<![-\w])animation\s*:\s*(?!none)', st):
                self.add('css_animation_present', self.seek_sev('error'), rel, L, 'inline animation runs on wall-clock time', 'drive it from t')

    def _stage_background(self, css, rel, L):
        """White-flash hazard: the stage is hidden until the first seek (body.pre), so html/body must be opaque."""
        def opaque(body):
            m = re.search(r'(?<![-\w])background(?:-color)?\s*:\s*([^;}]+)', body)
            if not m:
                return False
            v = m.group(1).strip().lower()
            if v in ('none', 'transparent') or re.search(r'rgba?\([^)]*,\s*0(\.0+)?\s*\)$', v) or re.search(r'#[0-9a-f]{6}00\b', v):
                return False
            return True
        roots = {}
        for m in re.finditer(r'((?:html|body|#stage)(?:\s*,\s*(?:html|body|#stage))*)\s*\{([^}]*)\}', css):
            for sel in re.split(r'\s*,\s*', m.group(1)):
                roots[sel.strip()] = roots.get(sel.strip(), False) or opaque(m.group(2))
        if not (roots.get('html') or roots.get('body')):
            self.add('missing_opaque_stage_background', 'error', rel, L(0),
                     'html/body have no opaque background — pre-seek and seam frames flash white',
                     'add `html,body{background:#082A34}` (your darkest stage colour); #stage may layer a gradient on top')
        elif '#stage' in css and not roots.get('#stage') and not re.search(r'#stage\s*\{[^}]*background', css):
            self.add('missing_opaque_stage_background', 'warning', rel, L(0), '#stage has no background of its own (inherits body — fine if body is opaque)',
                     'give #stage an explicit background so a repositioned stage never shows the page behind it')

    def _fullframe_overlays(self, css, html, rel, L):
        """A full-frame element with a background whose authored opacity is not 0 covers frame 0 unless frame(t) drives it."""
        scripts = ' '.join(c for _, c, _ in _blocks(html, 'script'))
        for m in re.finditer(r'(#[\w-]+)\s*\{([^}]*)\}', css):
            sel, body = m.group(1), m.group(2)
            if sel == '#stage':
                continue
            full = re.search(r'(?<![-\w])inset\s*:\s*0', body) or (re.search(r'width\s*:\s*(100%%|%dpx)' % STAGE_W, body) and re.search(r'height\s*:\s*(100%%|%dpx)' % STAGE_H, body))
            if not full or not re.search(r'(?<![-\w])background', body) or re.search(r'display\s*:\s*none', body):
                continue
            op = re.search(r'(?<![-\w])opacity\s*:\s*([\d.]+)', body)
            if op and float(op.group(1)) == 0:
                continue
            driven = re.search(r"['\"#]%s['\"]|getElementById\(\s*['\"]%s['\"]" % (re.escape(sel[1:]), re.escape(sel[1:])), scripts)
            self.add('whole_frame_cover_at_load', 'info' if driven else self.seek_sev('error'), rel, L(m.start()),
                     '%s covers the whole frame with an opaque background and authored opacity %s' % (sel, op.group(1) if op else '1'),
                     'author `opacity:0` and let frame(t) raise it (op(el, G.rmp(...))) — a cover that starts visible is the "first second is black/white" bug')

    def _transform_conflicts(self, css_all, js, rel):
        static = {m.group(1) for m in re.finditer(r'(#[\w-]+)\s*\{[^}]*(?<![-\w])transform\s*:\s*(?!none)[^;}]+', css_all)}
        code = strip_js_strings(strip_js_comments(js))
        for sel in static:
            ident = re.escape(sel[1:])
            if re.search(r"(\$\(\s*'#%s'\s*\)|getElementById\(\s*'%s'\s*\)|\b%s\b)[^;\n]*\.style\.transform\s*=" % (ident, ident, ident), js) \
               or re.search(r"\b%s\.style\.transform\s*=" % ident, code):
                self.add('transform_set_twice', 'warning', rel, 1, '%s has a static CSS transform AND the script assigns .style.transform' % sel,
                         'the script owns the full transform (it overwrites the CSS one, losing e.g. translate(-50%)); move the static part into the script')

    # ---- media / markup
    def _media_markup(self, html, rel, base_dir):
        for m in re.finditer(r'<(video|audio)\b[^>]*>', html, flags=re.I):
            tag = m.group(0)
            if tag.rstrip().endswith('/>'):
                self.add('media_tag_self_closed', 'error', rel, _line_of(html, m.start()), '<%s/> is not self-closing in HTML: everything after it disappears' % m.group(1),
                         'remove the tag — v3 scenes draw extracted frames, sound is mixed by build_film.py')
            self.add('video_or_audio_tag_in_scene', self.seek_sev('error'), rel, _line_of(html, m.start()), '<%s> cannot be frame-stepped' % m.group(1),
                     'extract the motion with extract_clips.py (seq clip) and play it on the clock via lib/footage.js')
            if re.search(r'preload\s*=\s*["\']none', tag, re.I):
                self.add('media_load_switched_off', 'warning', rel, _line_of(html, m.start()), 'preload="none" tells the browser not to fetch the file, so a frame is drawn without it',
                         'take the preload attribute out')
        for m in re.finditer(r'<(img|video|audio|source|link|script|iframe)\b[^>]*>', html, flags=re.I):
            tag, line = m.group(0), _line_of(html, m.start())
            if re.search(r'loading\s*=\s*["\']lazy', tag, re.I):
                self.add('img_loading_lazy', 'error', rel, line, 'loading="lazy" images load only when shown — blank on first frames', 'remove loading="lazy"')
            if re.search(r'\scrossorigin\b', tag, re.I):
                self.add('crossorigin_attr', 'warning', rel, line, 'crossorigin on a file:// asset breaks the render', 'remove the crossorigin attribute')
            for a in re.finditer(r'\b(src|href)\s*=\s*["\']([^"\']+)["\']', tag, re.I):
                url = a.group(2).strip()
                if any(h in url.lower() for h in PLACEHOLDER_HOSTS):
                    self.add('example_url_in_scene', 'error', rel, line, 'a stand-in web address is still in the scene: ' + url[:80],
                             'put the real file in the project and point at it by its path')
                elif re.match(r'https?://', url, re.I):
                    if re.search(r'fonts\.googleapis|fonts\.gstatic|\.woff2?\b|\.ttf\b|\.otf\b', url, re.I):
                        self.add('remote_ref', 'error', rel, line, 'remote font: ' + url[:80], 'run tools/fonts_localize.py — fonts must be local for a reproducible render')
                    elif 'icon' in tag.lower() and 'rel=' in tag.lower():
                        continue
                    else:
                        self.add('remote_ref', 'error', rel, line, 'remote asset: ' + url[:80], 'copy it into the project; a render must not depend on the network')
                elif url.lower().startswith('data:'):
                    self._base64(url, rel, line)
                elif url and not url.startswith('#') and not url.startswith('javascript:') and m.group(1).lower() in ('img', 'source', 'video', 'audio', 'link'):
                    p = os.path.normpath(os.path.join(base_dir, url.split('?')[0]))
                    if 'stylesheet' in tag.lower() or m.group(1).lower() != 'link':
                        if not os.path.exists(p):
                            self.add('asset_file_not_found', 'error', rel, line, '%s not found: %s' % (m.group(1), url), 'check the path relative to the scene file')
        for m in re.finditer(r'url\(\s*["\']?(https?://[^"\')]+)', html, flags=re.I):
            self.add('remote_ref', 'error', rel, _line_of(html, m.start()), 'remote url() in CSS: ' + m.group(1)[:80], 'copy the asset into the project')
        for m in re.finditer(r'url\(\s*["\']?(data:[^"\')]{0,64})', html, flags=re.I):
            full = re.search(r'url\(\s*["\']?(data:[^"\')]+)', html[m.start():m.start() + 4_000_000])
            if full:
                self._base64(full.group(1), rel, _line_of(html, m.start()))

    def _base64(self, url, rel, line):
        kind = re.match(r'data:(\w+)/', url)
        kind = kind.group(1) if kind else ''
        payload = url.split(',', 1)[1] if ',' in url else ''
        size = len(payload) * 3 // 4
        uniq = len(set(payload[:4000]))
        if kind in ('audio', 'video'):
            self.add('base64_media', 'error', rel, line, 'base64 %s (%d KB) in the scene' % (kind, size // 1024), 'media is pre-extracted to broll/ and mixed by ffmpeg, never inlined')
        elif kind == 'image' and (size > BASE64_IMAGE_WARN_BYTES or (uniq < 15 and size > 1024)):
            self.add('base64_media', 'warning', rel, line, 'base64 image %d KB%s' % (size // 1024, ' (likely fabricated: < 15 unique chars)' if uniq < 15 else ''),
                     'save it as a file in broll/ or scenes/ and reference it by path')

    def _markup(self, html, rel):
        for tag in ('style', 'script'):
            o, c = len(re.findall(r'<%s\b' % tag, html, re.I)), len(re.findall(r'</%s\s*>' % tag, html, re.I))
            if o != c:
                self.add('%s_tags_do_not_pair' % tag, 'error', rel, 1, '%d <%s> vs %d </%s>' % (o, tag, c, tag),
                         'a <%s> left open takes the rest of the page as its own content, so that part is not drawn; one </%s> too many ends the block '
                         'before its time and the text after it is printed on the frame' % (tag, tag))
        if re.search(r'<html\b[^>]*\sdir\s*=', html, re.I):
            self.add('html_dir_attribute', 'error', rel, 1, '<html dir=...> previews fine but renders a black video', 'remove dir from <html>; set direction on an inner element')
        for m in re.finditer(r'\sid\s*=\s*["\'](\d[^"\']*)', html):
            self.add('id_starts_with_digit', 'warning', rel, _line_of(html, m.start()), 'id="%s" breaks querySelector("#...")' % m.group(1), 'start ids with a letter')
        # visible /* */ outside style/script/pre/code/textarea/template blocks and outside tags
        text = re.sub(r'<!--.*?-->', ' ', html, flags=re.S)
        text = re.sub(r'<(style|script|pre|code|textarea|template)\b[^>]*>.*?</\1\s*>', ' ', text, flags=re.S | re.I)
        no_tags = re.sub(r'<[^>]*>', ' ', text)
        for m in re.finditer(r'/\*', no_tags):
            self.add('comment_shows_as_text', 'error', rel, 1, '"/* ... */" in the markup is not a comment there: the viewer reads it on the frame',
                     'write it as <!-- --> or delete it')
        for m in re.finditer(r'<[a-zA-Z][^>]*>', re.sub(r'<(script|style)\b[^>]*>.*?</\1\s*>', ' ', html, flags=re.S | re.I)):
            inner = re.sub(r'(["\']).*?\1', '', m.group(0)[1:])
            if '<' in inner:
                self.add('tag_left_open', 'error', rel, _line_of(html, m.start()), 'a "<" sits inside a tag that was not ended with ">": the element it should open is taken as part of that tag and is not drawn: ' + m.group(0)[:50],
                         'end the tag with ">"')

    # ---- fonts
    def _fonts(self, html, rel, css_all, inline_styles, base_dir):
        declared, local_only = set(), set()
        for m in re.finditer(r'@font-face\s*\{([^}]*)\}', css_all, flags=re.I):
            body = m.group(1)
            fam = re.search(r'font-family\s*:\s*([^;]+)', body)
            if fam:
                for f in split_font_families(fam.group(1)):
                    declared.add(f.lower())
                src = re.search(r'src\s*:\s*([^;]+)', body)
                if src and 'url(' not in src.group(1) and 'local(' in src.group(1):
                    local_only.add(fam.group(1).strip().strip('\'"'))
                if src and re.search(r'url\(\s*["\']?https?://', src.group(1)):
                    self.add('font_face_remote_src', 'error', rel, 1, '@font-face loads from the network', 'run tools/fonts_localize.py')
                if src:
                    for u in re.finditer(r'url\(\s*["\']?([^"\')]+)', src.group(1)):
                        if not re.match(r'(https?:|data:)', u.group(1)) and not os.path.exists(os.path.normpath(os.path.join(base_dir, u.group(1)))):
                            self.add('asset_file_not_found', 'error', rel, 1, 'font file not found: ' + u.group(1), 'check the url() path relative to the scene')
        for m in re.finditer(r'fonts\.googleapis\.com/css2?\?[^"\')\s]*', html):
            for fam in re.findall(r'family=([^&:"\']+)', m.group(0)):
                declared.add(fam.replace('+', ' ').lower())
        for f in local_only:
            self.add('font_source_installed_only', 'info', rel, 1, "@font-face for '%s' uses local() only — renders only where that OS font exists" % f,
                     'fine for OS fonts you may not redistribute; otherwise copy the file (tools/fonts_localize.py)')
        stacks = []
        for m in re.finditer(r'(?<![-\w])font-family\s*:\s*([^;}]+)', css_all):
            stacks.append((split_font_families(m.group(1)), _line_of(css_all, m.start())))
        for m in re.finditer(r'(?<![-\w])font\s*:\s*([^;}]+)', css_all):
            fams = _font_shorthand_families(m.group(1))
            if fams:
                stacks.append((fams, _line_of(css_all, m.start())))
        for idx, st in inline_styles:
            for m in re.finditer(r'(?<![-\w])font-family\s*:\s*([^;]+)', st):
                stacks.append((split_font_families(m.group(1)), _line_of(html, idx)))
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools'))
            import fonts_localize as FL
            locate = lambda fam: bool(FL.locate_family(fam))
        except Exception:
            locate = None                       # tools/fonts_localize.py absent: OS fonts cannot be verified
        cache = _FONT_SEEN                      # one look-up per family for the whole run: the machine's fonts do not change in it
        def resolvable(fam):
            k = fam.lower()
            if k in declared:
                return 'declared'
            if locate is None:
                return 'unverified'
            if k not in cache:
                cache[k] = locate(fam)
            return 'system' if cache[k] else None
        reported = set()
        for fams, line in stacks:
            states = [(f, resolvable(f)) for f in fams]
            if not states:
                continue
            any_ok = any(s for _, s in states)
            for i, (f, s) in enumerate(states):
                if (f.lower(), s) in reported:
                    continue
                reported.add((f.lower(), s))
                if s == 'declared':
                    continue
                if s == 'unverified':
                    self.add('font_family_unverified', 'warning', rel, line, "'%s' has no @font-face and tools/fonts_localize.py is not available to check the OS fonts" % f,
                             'copy scripts/film/tools/ into the project, or declare the font with @font-face')
                elif s == 'system':
                    self.add('font_family_system_only', 'warning', rel, line, "'%s' has no @font-face; it renders from this machine's OS font" % f,
                             "python tools/fonts_localize.py scenes/film.html  (copies it to scenes/fonts/ + @font-face) or add src: local('%s')" % f)
                elif any_ok:
                    nxt = next((g for g, t in states[i + 1:] if t), None)
                    self.add('font_fallback_in_use', 'warning', rel, line, "'%s' is not on this machine — '%s' will render instead (metrics differ across machines)" % (f, nxt),
                             'put the font you actually see first in the stack, or localize it with tools/fonts_localize.py')
                else:
                    self.add('font_family_unresolved', 'error', rel, line, "'%s' has no @font-face and no file on this machine — Chrome falls back to a generic font" % f,
                             "add @font-face { src: url('fonts/X.woff2') } (tools/fonts_localize.py) or src: local('Exact Name')")

    # ---- perf
    def _perf(self, css_all, inline_styles, rel):
        pat = r'filter\s*:\s*[^;}]*blur|backdrop-filter\s*:|radial-gradient\(|clip-path\s*:'
        n = len(re.findall(pat, css_all)) + sum(len(re.findall(pat, st)) for _, st in inline_styles)
        if n >= HEAVY_OVERLAY_LIMIT:
            self.add('heavy_overlay_count', 'warning', rel, 1, '%d blur / backdrop-filter / radial-gradient / clip-path declarations (>= %d)' % (n, HEAVY_OVERLAY_LIMIT),
                     '~40 such layers have been measured capturing solid black for half a render; flatten decorative layers into one image')

    # ---- project pass
    def lint_project(self):
        P = self.project
        if not P:
            return
        cfg = {}
        fj = os.path.join(P, 'film.json')
        if os.path.exists(fj):
            cfg = json.load(open(fj, encoding='utf-8'))
            for key in ('bed', 'sfx'):
                v = cfg.get(key)
                if isinstance(v, str) and v and not os.path.exists(os.path.join(P, v)):
                    self.add('asset_file_not_found', 'error', 'film.json', 1, '%s not found: %s' % (key, v), 'fix the path or set it to null')
                # "sfx": {"auto": true} synthesizes the stem into out/ at build time — nothing to look for on disk
            # v5.3: every worker of the renderer is its own page, so a world built at load is built once per worker
            workers = cfg.get('workers', 3) if isinstance(cfg, dict) else 3      # build_film.py renders with 3 when the key is absent
            if self._worlds and typeof_number(workers) and workers > 1:
                wrel, wline = self._worlds[0]
                self.add('world_one_worker', 'warning', wrel, wline,
                         'a scene that holds a 3D world is rendered with one worker (film.json %s)' % ('"workers" is %g' % workers if 'workers' in cfg else 'has no "workers", so the build uses 3'),
                         'set "workers": 1: every worker page builds its own world and GL context. A film that builds its world on the first frame inside its beat '
                         '(references/real-footage-and-3d.md) may keep its workers: waive this line with a comment, lint-allow: world_one_worker')
        name = cfg.get('name', 'film')
        clips = self._load_clips(os.path.join(P, 'broll', 'clips.js'))
        shots_js = os.path.join(P, 'scenes', 'shots.js')
        if os.path.exists(shots_js) and clips is not None:
            src = strip_js_comments(open(shots_js, encoding='utf-8').read())
            for m in re.finditer(r'\bclip\s*:\s*[\'"](\w+)[\'"]', src):
                if m.group(1) not in clips:
                    self.add('shot_clip_unknown', 'error', 'scenes/shots.js', _line_of(src, m.start()), "shot uses clip '%s' which is not in broll/clips.js" % m.group(1),
                             'add it to clips.json and run extract_clips.py')
        for cname, c in (clips or {}).items():
            d = os.path.join(P, 'broll', cname)
            need = []
            if c.get('kind') == 'still':
                need = ['f_001.jpg']
            elif c.get('kind') == 'seq':
                need = ['f_%03d.jpg' % k for k in range(1, int(c.get('frames', 1)) + 1)]
            elif c.get('kind') == 'page':
                need = ['page.jpg'] + (['chrome_%d.jpg' % k for k in range(len(c.get('offsets', [])))] if c.get('chrome') else [])
            missing = [f for f in need if not os.path.exists(os.path.join(d, f))]
            if missing:
                self.add('asset_file_not_found', 'error', 'broll/%s' % cname, 1, '%d file(s) missing, e.g. %s' % (len(missing), missing[0]),
                         'python extract_clips.py %s' % cname)
            self._image_sizes(d, cname, c.get('kind'))
        tj, pj = os.path.join(P, 'scenes', 'timing_%s.js' % name), os.path.join(P, 'vo', '%s_phases.json' % name)
        if os.path.exists(tj) and os.path.exists(pj):
            m = re.search(r'"total"\s*:\s*([\d.]+)', open(tj, encoding='utf-8').read())
            tot_js = float(m.group(1)) if m else None
            tot_vo = float(json.load(open(pj, encoding='utf-8')).get('total', -1))
            if tot_js is None or abs(tot_js - tot_vo) > 0.001:
                self.add('timing_total_mismatch', 'error', 'scenes/timing_%s.js' % name, 1, 'timing total %s != vo total %.3f' % (tot_js, tot_vo),
                         'python gen_vo_multivoice.py regenerates both from the same narration')
        elif os.path.exists(pj) and not os.path.exists(tj):
            self.add('asset_file_not_found', 'error', 'scenes/timing_%s.js' % name, 1, 'timing file missing', 'python gen_vo_multivoice.py')
        self._pack_project(clips)

    def _load_clips(self, path):
        if not os.path.exists(path):
            return None
        src = open(path, encoding='utf-8').read()
        m = re.search(r'window\.CLIPS\s*=\s*(\{.*\})\s*;?\s*$', src, flags=re.S)
        if not m:
            return None
        try:
            return json.loads(m.group(1))
        except ValueError:
            try:
                r = subprocess.run(['node', '-e', 'global.window=global;require(process.argv[1]);process.stdout.write(JSON.stringify(window.CLIPS))', os.path.abspath(path)],
                                   capture_output=True, text=True, timeout=20)
                return json.loads(r.stdout) if r.returncode == 0 else None
            except (OSError, ValueError, subprocess.TimeoutExpired):
                return None

    def _image_sizes(self, d, cname, kind):
        try:
            from PIL import Image
        except ImportError:
            return
        if not os.path.isdir(d):
            return
        for f in sorted(os.listdir(d))[:400]:
            if not f.lower().endswith(('.jpg', '.jpeg', '.png')):
                continue
            try:
                with Image.open(os.path.join(d, f)) as im:
                    w, h = im.size
            except Exception:
                continue
            if w > LARGE_IMAGE_W or h > LARGE_IMAGE_H:
                self.add('large_image_asset', 'warning', 'broll/%s/%s' % (cname, f), 1, '%dx%d exceeds %dx%d (decoded every frame)' % (w, h, LARGE_IMAGE_W, LARGE_IMAGE_H),
                         'trim the page band in clips.json (extract_clips.py) — larger than 2x delivery adds decode time, not detail')
            elif kind == 'seq' and (w > SEQ_FRAME_W or h > SEQ_FRAME_H):
                self.add('large_image_asset', 'warning', 'broll/%s/%s' % (cname, f), 1, 'seq frame %dx%d > %dx%d' % (w, h, SEQ_FRAME_W, SEQ_FRAME_H), 'extract seq frames at the recording size')
                break

    # ---- result
    def summary(self, strict=False):
        """strict: False | True (also fail on the warnings 5.2.6 knew) | 'all' (also fail on the v5.3 pack)."""
        errs = [f for f in self.findings if f['severity'] == 'error']
        warns = [f for f in self.findings if f['severity'] == 'warning']
        pack = [f for f in warns if f.get('pack')]
        ok = not errs and not (strict and len(warns) > len(pack)) and not (strict == 'all' and pack)
        unread, seen = [], set()
        for path, why in self.unread:
            if path not in seen:
                seen.add(path); unread.append({'file': path, 'why': why})
        return {'ok': ok, 'errorCount': len(errs), 'warningCount': len(warns), 'packWarningCount': len(pack), 'unread': unread,
                'findings': sorted(self.findings, key=lambda f: (SEV_ORDER[f['severity']], f['file'], f['line']))}


ALLOWED_PACKAGES = ('gsap', 'three', 'd3-delaunay')     # the only node_modules scripts a scene may load (see NOTICE.md)


def lint_paths(paths, project=None, profile='v3', strict=False, with_libs=True):
    """Lint scene files (+ the lib/*.js they load, + the project asset pass). Returns the summary dict."""
    L = Linter(profile=profile, project=project)
    for p in paths:
        if os.path.exists(p):
            L.lint_file(p)
        else:
            L.add('asset_file_not_found', 'error', p, 1, 'file not found', '')
    if with_libs:
        seen = set()
        for p in paths:
            html = open(p, encoding='utf-8', errors='replace').read() if os.path.exists(p) else ''
            for m in re.finditer(r'<script\b[^>]*\bsrc\s*=\s*["\']([^"\']+)["\']', html):
                jp = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(p)), m.group(1).split('?')[0]))
                if jp in seen or not os.path.exists(jp) or 'timing_' in os.path.basename(jp) or os.path.basename(jp) == 'clips.js':
                    if os.path.exists(jp) and jp not in seen:
                        L.unread.append((m.group(1), 'generated data'))      # the timing twin and the clip table: written by the tools, not linted
                    continue
                seen.add(jp)
                parts = jp.replace('\\', '/').split('/')
                if 'node_modules' in parts:
                    L.unread.append((m.group(1), 'library'))
                    # the three libraries the picture layer is built on (gsap, three, d3-delaunay) are loaded locally and left
                    # alone: their internal scheduler/random calls are inert because lib/motion.js drives every timeline from
                    # the clock. Any other package is an error: an extra animation runtime brings its own rAF scheduler.
                    pkg = parts[parts.index('node_modules') + 1] if parts.index('node_modules') + 1 < len(parts) else ''
                    if pkg.startswith('@') and parts.index('node_modules') + 2 < len(parts):
                        pkg += '/' + parts[parts.index('node_modules') + 2]
                    file_rel = os.path.relpath(p, L.project) if L.project else os.path.basename(p)
                    if pkg in ALLOWED_PACKAGES:
                        L.add('third_party_library', 'info', file_rel, _line_of(html, m.start()),
                              'library loaded from node_modules: ' + m.group(1), 'keep it local (npm i …); never a CDN; drive it from frame(t)')
                    else:
                        L.add('third_party_runtime', 'error', file_rel, _line_of(html, m.start()),
                              'node_modules script outside the allowed set (%s): %s' % (', '.join(ALLOWED_PACKAGES), pkg or m.group(1)),
                              'an extra animation runtime brings its own scheduler; express the motion with MOTION / GSAP on the clock, or add the library to NOTICE.md and ALLOWED_PACKAGES deliberately')
                    continue
                L.lint_file(jp)
            for m in re.finditer(r'''(?m)^\s*import\b[^;\n]*?\bfrom\s+['"](\.[^'"]+)['"]|\bimport\s*\(\s*['"](\.[^'"]+)['"]\s*\)''', html):
                L.unread.append((m.group(1) or m.group(2), 'module import'))
    L.lint_project()
    return L.summary(strict)


def print_report(rep, verbose=False):
    for f in rep['findings']:
        if f['severity'] == 'info' and not verbose:
            continue
        print('  %-7s %-34s %s:%d  %s' % (f['severity'].upper(), f['code'], f['file'], f['line'], f['message']))
        if f['hint']:
            print('          -> ' + f['hint'])
    if rep.get('unread'):                                    # what a clean result does not cover (v5.3)
        print('lint: linked files not linted: ' + '; '.join('%s (%s)' % (u['file'], u['why']) for u in rep['unread']))
    print('lint: %d error(s), %d warning(s)%s' % (rep['errorCount'], rep['warningCount'], '' if rep['ok'] else '  -> FIX BEFORE RENDERING'))


# ------------------------------------------------------------------------------------------------ QA gates
GATE_NAMES = ['lint', 'text layout', 'contrast']


def audit_text(scene, project, end=None, contrast=True, timeout=300):
    """Run tools/audit_text.js (puppeteer) and return its JSON report; raises on a tool failure."""
    tool = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'tools', 'audit_text.js')
    out = os.path.join(project, 'out', 'audit_text.json')
    if os.path.exists(out):
        os.remove(out)                              # never read the report an earlier run left: a tool that crashes exits 1 too
    cmd = ['node', tool, scene, '--out', out] + (['--contrast'] if contrast else []) + (['--end', '%.3f' % end] if end else [])
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=project)
    if r.returncode not in (0, 1) or not os.path.exists(out):
        raise RuntimeError('audit_text.js failed (%s): %s' % (r.returncode, (r.stderr or r.stdout).strip()[-300:]))
    return json.load(open(out, encoding='utf-8'))


def run(ctx):
    q = ctx.get('qa') or {}
    scene = ctx.get('scene_html'); project = ctx.get('project') or '.'
    strict = q.get('lint_strict', False)
    rep = lint_paths([scene], project=project, profile=q.get('lint_profile', 'v3'), strict='all' if str(strict).lower() == 'all' else bool(strict))
    codes = sorted({f['code'] for f in rep['findings'] if f['severity'] == 'error'})
    wcodes = sorted({f['code'] for f in rep['findings'] if f['severity'] == 'warning' and not f.get('pack')})
    pcodes = sorted({f['code'] for f in rep['findings'] if f['severity'] == 'warning' and f.get('pack')})
    detail = '%d errors, %d warnings' % (rep['errorCount'], rep['warningCount'])
    if codes:
        detail += ' | errors: ' + ', '.join(codes[:5])
    elif wcodes:
        detail += ' | warnings: ' + ', '.join(wcodes[:4])
    if pcodes:                                               # the v5.3 rules: a pass with a warning (a film with none reads as 5.2.6 did)
        detail += ' | warn: %d from the 5.3 rules: %s' % (rep.get('packWarningCount', 0), ', '.join(pcodes[:4]))
    lint_ok = rep['ok']
    if q.get('lint_tweens'):                                 # opt-in: every mounted tween, read in a page
        found, note = tween_probe(scene, project)
        if found is None:
            detail += ' | warn: mounted tweens not read (%s)' % note[:80]
        elif found:
            detail += ' | warn: %d seek-order hazard(s) among the mounted tweens: %s' % (len(found), ', '.join(sorted({c for _, _, c, _, _ in found})[:3]))
            lint_ok = lint_ok and str(strict).lower() != 'all'
    res = [('lint', lint_ok, detail)]
    if q.get('audit_text', True) is False:
        return res + [('text layout', True, 'disabled in qa.json'), ('contrast', True, 'disabled in qa.json')]
    try:
        total = float((ctx.get('timeline') or {}).get('total', 0)) or None
        A = audit_text(scene, project, end=total, contrast=True)
    except Exception as e:                      # a broken gate is a failed gate
        return res + [('text layout', False, 'audit failed: %s' % str(e)[:140]), ('contrast', False, 'audit failed')]
    lay = [f for f in A['findings'] if f['code'] != 'low_contrast']
    con = [f for f in A['findings'] if f['code'] == 'low_contrast']
    lay_err = [f for f in lay if f['severity'] == 'error']
    if A.get('pageErrors'):
        res.append(('text layout', False, 'page error: ' + A['pageErrors'][0][:120]))
    elif lay_err:
        f = lay_err[0]
        res.append(('text layout', False, '%d held issue(s): %s %s t=%.2f — %s' % (len(lay_err), f['code'], f['selector'][:30], f['t'], f['detail'][:70])))
    else:
        res.append(('text layout', True, '%d samples clean%s' % (len(A['times']), ', %d transient' % len(lay) if lay else '')))
    strict_contrast = str(q.get('contrast', 'warning')).lower() == 'error'
    if con:
        f = con[0]
        res.append(('contrast', not strict_contrast, '%d below WCAG AA%s: %s %s:1 < %s:1 (try %s)%s' % (len(con), '' if strict_contrast else ' (warning; qa.json "contrast": "error" to fail)',
                    f['selector'][:28], f.get('ratio'), f.get('required'), f.get('suggested'), ' at t=%.2f' % f['t'])))
    else:
        res.append(('contrast', True, 'every text block >= 4.5:1 (3:1 large) at %d samples' % len(A['times'])))
    return res


# ------------------------------------------------------------------- v5.3: every mounted tween, read at run time
# The static pass reads the numbers a scene writes. A scene also mounts tweens whose times are computed (a word time, a
# stagger) or that a kit builds for it: those are read from the mounted timelines. One function, used twice: in a page
# (python gates/lint_scene.py scene.html --tweens, qa.json "lint_tweens": true) and under Node with gsap on plain objects
# (--seek-proof, no browser), where it is checked against the static pass.
TWEEN_COLLECT_JS = r'''function collectTweens(MOTION) {
  const out = [], ids = new Map(); let n = 0;
  const key = t => { if (t === null || (typeof t !== 'object' && typeof t !== 'function')) return String(t); if (!ids.has(t)) ids.set(t, (t.id ? '#' + t.id : t.tagName ? String(t.tagName).toLowerCase() : typeof t === 'function' ? 'fn' : 'obj') + '@' + (n++)); return ids.get(t); };
  const SPECIAL = {}; 'duration ease delay repeat repeatDelay repeatRefresh yoyo yoyoEase immediateRender stagger overwrite lazy startAt runBackwards parent paused id data onUpdate onStart onComplete onRepeat onReverseComplete onInterrupt callbackScope onUpdateParams onStartParams onCompleteParams onRepeatParams onReverseCompleteParams keyframes inherit defaults force3D transformOrigin'.split(' ').forEach(k => { SPECIAL[k] = 1; });
  const txt = v => (typeof v === 'function' ? 'fn' : v !== null && typeof v === 'object' ? 'object' : String(v));
  const props = (vars, side, into) => { for (const k in vars || {}) { if (SPECIAL[k]) continue;
    if ((k === 'attr' || k === 'css') && vars[k] && typeof vars[k] === 'object') { for (const a in vars[k]) (into[a] = into[a] || {})[side] = txt(vars[k][a]); continue; }
    (into[k] = into[k] || {})[side] = txt(vars[k]); } };
  MOTION.list().forEach(function (b) {
    const root = MOTION.get(b.id).tl;
    root.getChildren(true, true, false).forEach(function (tw) {
      let start = tw.startTime(), p = tw.parent; while (p && p !== root) { start = p.startTime() + start / (p.timeScale() || 1); p = p.parent; }
      const v = tw.vars || {}, cb = {};
      ['onUpdate', 'onStart', 'onComplete', 'onRepeat', 'onReverseComplete'].forEach(k => { if (typeof v[k] === 'function') cb[k] = String(v[k]).slice(0, 600); });
      (tw.targets() || []).forEach(function (t) {
        const call = typeof t === 'function', P = {};
        if (!call) { props(v.startAt, 'from', P); props(v, v.runBackwards ? 'from' : 'to', P); }
        out.push({ tl: b.id, win: [b.start, Number.isFinite(b.end) ? b.end : null], target: key(t), kind: call ? 'call' : v.runBackwards ? 'from' : v.startAt ? 'fromTo' : tw.duration() === 0 ? 'set' : 'to',
          start: +start.toFixed(4), dur: +tw.duration().toFixed(4), repeat: tw.repeat(), repeat_delay: tw.repeatDelay(), refresh: !!v.repeatRefresh, irf: v.immediateRender === false, keyframes: !!v.keyframes,
          props: P, callbacks: call ? { call: String(t).slice(0, 600) } : cb, el: t && t.nodeType === 1 ? t : null });
      });
    });
  });
  out.forEach(function (r) {
    r.anc = r.el ? out.filter(o => o.el && o.el !== r.el && o.el.contains(r.el)).map(o => o.target).filter((x, i, a) => a.indexOf(x) === i) : [];
    if (r.el && typeof getComputedStyle === 'function') { const cs = getComputedStyle(r.el); r.hidden_css = cs.opacity === '0' || cs.display === 'none'; }
    delete r.el;
  });
  return out;
}'''

TWEEN_PROBE_JS = r'''/* lint_tweens_probe.js (generated by gates/lint_scene.py) — open a frame(t) scene once and list every mounted tween.
   node lint_tweens_probe.js <scene.html> <out.json> */
const puppeteer = require('puppeteer'); const path = require('path'); const fs = require('fs');
async function chromePath() {
  if (process.env.PUPPETEER_EXECUTABLE_PATH) return process.env.PUPPETEER_EXECUTABLE_PATH;
  try { const p = await puppeteer.executablePath(); if (fs.existsSync(p)) return p; } catch (e) {}
  return ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
          '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium-browser'].find(fs.existsSync);
}
const [SCENE, OUT] = process.argv.slice(2);
const [sp, sq] = SCENE.split('?');
const URL = 'file://' + path.resolve(sp) + '?' + (sq ? sq + '&' : '') + 'render';
const flags = JSON.parse(process.env.PROBE_FLAGS || '[]');
if (process.env.RENDER_GL !== 'hardware') flags.push('--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--disable-gpu');
__COLLECT__
(async () => {
  const errors = [];
  const b = await puppeteer.launch({ headless: 'new', executablePath: await chromePath(), protocolTimeout: 300000, args: flags.concat(['--window-size=1280,760']) });
  const p = await b.newPage();
  p.on('pageerror', e => errors.push('PAGEERROR ' + e.message));
  await p.setViewport({ width: 1280, height: 720, deviceScaleFactor: 1 });
  await p.goto(URL, { waitUntil: 'load', timeout: 120000 });
  await p.evaluate(() => document.fonts.ready);
  await p.evaluate(() => { document.body.classList.remove('pre'); return window.__seek ? window.__seek(0) : null; });
  const tweens = await p.evaluate('(' + collectTweens.toString() + ')(window.MOTION)').catch(e => { errors.push(String(e && e.message || e)); return null; });
  fs.mkdirSync(path.dirname(path.resolve(OUT)), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify({ tweens: tweens, errors: errors }, null, 1));
  await b.close();
  console.log(JSON.stringify({ out: OUT, tweens: tweens ? tweens.length : null, errors: errors }));
})().catch(e => { console.error(String(e && e.message || e)); process.exit(4); });
'''


def probe_hazards(records):
    """tween_hazards() over the records collectTweens() returns, one timeline (MOTION block) at a time.
    -> [(block id, target, code, message, hint)]"""
    out, by = [], {}
    for r in records or []:
        r['end'] = tween_end(r)
        by.setdefault(r.get('tl'), []).append(r)
    for tl in sorted(by, key=str):
        for r, c, msg, hint in tween_hazards(by[tl]):
            out.append((tl, r.get('target'), c, msg, hint))
    return out


def tween_probe(scene, project, timeout=240):
    """The in-browser pass: (findings | None, note). Needs puppeteer in the project, like the other browser gates. It was
    written in a build that could not start a browser: the collector is proven under Node (--seek-proof), the page launch
    mirrors gates/_receipts.py and is first run when the sample film is verified."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import _receipts
        env = _receipts._node_env(project)
    except Exception as e:
        return None, 'gates/_receipts.py is not usable here (%s)' % type(e).__name__
    out_dir = os.path.join(project, 'out')
    os.makedirs(out_dir, exist_ok=True)
    js, out = os.path.join(out_dir, '.lint_tweens_probe.js'), os.path.join(out_dir, 'lint_tweens.json')
    open(js, 'w', encoding='utf-8').write(TWEEN_PROBE_JS.replace('__COLLECT__', TWEEN_COLLECT_JS))
    try:
        r = subprocess.run(['node', js, scene, out], capture_output=True, text=True, timeout=timeout, cwd=project, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, 'the tween probe did not run (%s)' % type(e).__name__
    if r.returncode != 0 or not os.path.exists(out):
        err = (r.stderr or r.stdout).strip()
        if 'Cannot find module' in err or 'MODULE_NOT_FOUND' in err:
            return None, 'puppeteer is not in reach of the project (npm install --prefix . puppeteer)'
        return None, 'the tween probe failed (%s): %s' % (r.returncode, ' '.join(err.split())[-160:])
    doc = json.load(open(out, encoding='utf-8'))
    if doc.get('tweens') is None:
        return None, 'the scene mounts no MOTION timelines (%s)' % '; '.join(doc.get('errors') or [])[:120]
    return probe_hazards(doc['tweens']), '%d mounted tweens read' % len(doc['tweens'])


# One case per timeline rule: the body of a MOTION.block builder, wrong and right. The static pass must warn on `bad` and
# say nothing on `good`; under Node with gsap (--seek-proof) the same bodies run on plain objects three ways (a cold seek,
# stepping from zero, a jump back from the end) and `see` says what must be observed:
#   parity  the three ways differ somewhere for `bad`, nowhere for `good`      stuck  `bad` leaves el.opacity at 0 for good
#   calls   the callback of `bad` never runs (el.w stays unset)                static  nothing to run (needs a page)
TL_CASES = [
    {'code': 'tl_overlap_same_property', 'see': 'parity',
     'bad': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 1.2, immediateRender: false }, 0); tl.fromTo(el, { x: 50 }, { x: 100, duration: 1, immediateRender: false }, 1);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 1.2, immediateRender: false }, 0); tl.fromTo(el, { x: 50 }, { x: 100, duration: 1, immediateRender: false }, 1.2);"},
    {'code': 'tl_set_inside_tween', 'see': 'parity',
     'bad': "tl.fromTo(el, { x: 0 }, { x: 100, duration: 2, immediateRender: false }, 0); tl.set(el, { x: 500 }, 1);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 100, duration: 2, immediateRender: false }, 0); tl.set(el, { x: 500 }, 2);"},
    {'code': 'tl_relative_overlap', 'see': 'parity',
     'bad': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 1.2, immediateRender: false }, 0); tl.to(el, { x: '+=40', duration: 1 }, 1);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 0.5, immediateRender: false }, 0); tl.to(el, { x: '+=40', duration: 1 }, 1);"},
    {'code': 'tl_repeat_reads_start_again', 'see': 'parity',
     'bad': "tl.to(el, { x: '+=10', duration: 0.5, repeat: 3, repeatRefresh: true }, 0);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 10, duration: 0.5, repeat: 3, yoyo: true, immediateRender: false }, 0);"},
    {'code': 'tl_hidden_end_no_opacity', 'see': 'stuck',
     'bad': "tl.fromTo(el, { opacity: 0, y: 20 }, { y: 0, duration: 0.5, immediateRender: false }, 1);",
     'good': "tl.fromTo(el, { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.5, immediateRender: false }, 1);"},
    {'code': 'tl_zero_time_hide', 'see': 'parity',
     'bad': "tl.set(el, { opacity: 0 }, 0); tl.to(el, { opacity: 1, duration: 0.5 }, 1);",
     'good': "tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.5 }, 1);"},
    {'code': 'tl_zero_time_hide', 'see': 'parity', 'name': 'first call, no position',
     'bad': "tl.set(el, { opacity: 0 }); tl.to(el, { opacity: 1, duration: 0.5 }, 1);",
     'good': "tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.5 }, 1); tl.to(el, { x: 40, duration: 0.5 }, 2);"},
    {'code': 'tl_unstable_baseline', 'see': 'parity', 'name': 'from-values written at build',
     'bad': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 0.5, immediateRender: false }, 0); tl.fromTo(el, { x: 50 }, { x: 100, duration: 1 }, 1);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 0.5, immediateRender: false }, 0); tl.fromTo(el, { x: 50 }, { x: 100, duration: 1, immediateRender: false }, 1);"},
    {'code': 'tl_unstable_baseline', 'see': 'parity', 'name': 'a to() that starts mid-flight',
     'bad': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 2, immediateRender: false }, 0); tl.to(el, { x: 100, duration: 1 }, 1);",
     'good': "tl.fromTo(el, { x: 0 }, { x: 50, duration: 1, immediateRender: false }, 0); tl.to(el, { x: 100, duration: 1 }, 1);"},
    {'code': 'tl_unstable_baseline', 'see': 'parity', 'name': 'a from() after another tween',
     'bad': "tl.to(el, { x: 50, duration: 0.5 }, 0); tl.from(el, { x: 100, duration: 1 }, 1);",
     'good': "tl.to(el, { x: 50, duration: 0.5 }, 0); tl.from(el, { x: 100, duration: 1, immediateRender: false }, 1);"},
    {'code': 'tl_repeat_count', 'see': 'static',
     'bad': "tl.to(el, { x: 50, duration: 2, repeat: 5 }, 0); tl.to(kid, { x: 9, duration: 1, repeat: 1.5 }, 0);",
     'good': "tl.to(el, { x: 50, duration: 2, repeat: 2 }, 0);"},
    {'code': 'tl_child_visibility_order', 'see': 'static',
     'bad': "tl.fromTo('#card', { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.5 }, 1); tl.set('#card .row', { opacity: 0 }, 1.2); tl.to('#card .row', { opacity: 1, duration: 0.4 }, 1.6);",
     'good': "tl.fromTo('#card', { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.5 }, 1); tl.fromTo('#card .row', { opacity: 0 }, { opacity: 1, duration: 0.4 }, 1.6);"},
    {'code': 'tl_layout_read_in_callback', 'see': 'calls',
     'bad': "tl.to(el, { x: 100, duration: 1, onUpdate: () => { el.w = el.getBoundingClientRect().width; } }, 0); tl.call(() => { el.w = kid.offsetHeight; }, null, 1);",
     'good': "const w0 = el.getBoundingClientRect().width; tl.fromTo(el, { x: 0 }, { x: w0, duration: 1, immediateRender: false }, 0);"},
]

SEEK_PROOF_JS = r'''/* seek_proof.js (generated by gates/lint_scene.py --seek-proof): the timeline cases on plain objects, with the real gsap
   and the kit's own lib/motion.js. node seek_proof.js <gsap.js> <motion.js> <cases.json> */
const fs = require('fs');
const g = require(process.argv[2]); global.window = global; global.gsap = g.gsap || g.default || g;
require(process.argv[3]);
const CASES = JSON.parse(fs.readFileSync(process.argv[4], 'utf8')), FPS = 30, END = 6;
__COLLECT__
function mount(body) {
  MOTION.list().forEach(b => MOTION.remove(b.id));
  const mk = () => ({ x: 0, y: 0, opacity: 1, scale: 1, offsetHeight: 40, getBoundingClientRect: () => ({ width: 120 }) });
  const el = mk(), kid = mk(), fn = new Function('tl', 'el', 'kid', body);
  MOTION.block('c', tl => { fn(tl, el, kid); }, { start: 0, end: END });
  return { el, kid };
}
const snap = o => [o.el.x, o.el.y, o.el.opacity, o.kid.x, o.kid.opacity].map(v => +(+v).toFixed(4));
const same = (a, b) => a.every((v, i) => Math.abs(v - b[i]) < 1e-3);
const TIMES = [0, 0.5, 1, 1.1, 1.5, 2, 3, 5.9];
const out = CASES.map(function (c) {
  const r = { code: c.code, name: c.name || '' };
  ['bad', 'good'].forEach(function (v) {
    let differs = null, last = null, w;
    if (c[v].indexOf("'#") >= 0) { r[v] = { differs: null, opacity: 1, w: null, records: [] }; return; }   // selector targets need a page
    for (const t of TIMES) {
      const a = mount(c[v]); MOTION.seek(t); MOTION.seek(t); const cold = snap(a);
      const b = mount(c[v]); for (let i = 0; i <= Math.round(t * FPS); i++) MOTION.seek(i / FPS); const stepped = snap(b);
      const d = mount(c[v]); MOTION.seek(END - 0.01); MOTION.seek(t); const back = snap(d);
      if (differs === null && (!same(cold, stepped) || !same(cold, back))) differs = { t, cold, stepped, back };
      last = stepped; w = b.el.w;
    }
    mount(c[v]);
    r[v] = { differs: differs, opacity: last[2], w: w === undefined ? null : w, records: collectTweens(MOTION) };
  });
  return r;
});
console.log(JSON.stringify({ gsap: global.gsap.version, cases: out }));
'''


def find_gsap(project=None, explicit=None):
    """The gsap build a Node proof can load: --gsap, the project's node_modules, NODE_PATH. None when there is none."""
    cands = [explicit] if explicit else []
    for root in [project, os.getcwd(), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))] + os.environ.get('NODE_PATH', '').split(os.pathsep):
        if root:
            cands += [os.path.join(root, 'node_modules', 'gsap', 'dist', 'gsap.js'), os.path.join(root, 'gsap', 'dist', 'gsap.js')]
    return next((c for c in cands if c and os.path.isfile(c)), None)


def seek_proof(gsap_js, verbose=True):
    """Run TL_CASES under Node with gsap and lib/motion.js. -> (ok, lines). Each case: what `see` asks must be observed, the
    static pass and the mounted-tween pass must both warn on `bad` with the case's code and stay silent on `good`."""
    lib = next((p for p in (os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'lib', 'motion.js'),
                            os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'scenes', 'lib', 'motion.js')) if os.path.isfile(p)), None)
    if not lib:
        return False, ['lib/motion.js not found beside gates/']
    d = tempfile.mkdtemp(prefix='lint_seekproof_')
    try:
        js, cj = os.path.join(d, 'seek_proof.js'), os.path.join(d, 'cases.json')
        open(js, 'w', encoding='utf-8').write(SEEK_PROOF_JS.replace('__COLLECT__', TWEEN_COLLECT_JS))
        json.dump(TL_CASES, open(cj, 'w', encoding='utf-8'))
        r = subprocess.run(['node', js, gsap_js, lib, cj], capture_output=True, text=True, timeout=120)
        if r.returncode != 0:
            return False, ['node failed (%s): %s' % (r.returncode, (r.stderr or r.stdout).strip()[-300:])]
        doc = json.loads(r.stdout.strip().splitlines()[-1])
    finally:
        shutil.rmtree(d, ignore_errors=True)
    ok, lines = True, ['gsap %s, %d cases' % (doc.get('gsap'), len(doc['cases']))]
    for c, case in zip(doc['cases'], TL_CASES):
        see, b, g = case['see'], c['bad'], c['good']
        seen = {'parity': bool(b['differs']) and not g['differs'], 'stuck': b['opacity'] == 0 and g['opacity'] == 1 and not b['differs'] and not g['differs'],
                'calls': b['w'] is None and not g['differs'], 'static': True}[see]
        mounted = {v: sorted({x[2] for x in probe_hazards(c[v]['records'])}) for v in ('bad', 'good')}
        selectors = "'#" in case['bad']                              # selector targets cannot be mounted without a page
        agree = selectors or (case['code'] in mounted['bad'] and case['code'] not in mounted['good'])
        ok = ok and seen and agree
        what = ('t=%s cold %s stepped %s back %s' % (b['differs']['t'], b['differs']['cold'][:3], b['differs']['stepped'][:3], b['differs']['back'][:3])) if b['differs'] else ''
        lines.append('%-4s %-28s %-30s %s%s' % ('ok' if seen and agree else 'FAIL', case['code'], case.get('name', ''), {'parity': 'bad differs, good does not', 'stuck': 'bad stays hidden, good returns', 'calls': 'the callback never ran', 'static': 'static only'}[see],
                                               (' | ' + what) if what and verbose else '') + ('' if agree else ' | mounted pass said %s / %s' % (mounted['bad'], mounted['good'])))
    return ok, lines


# ------------------------------------------------------------------------------ v5.3: scenes for the canary
def seek_edge_scenes(gsap_src='../node_modules/gsap/dist/gsap.min.js', motion_src='lib/motion.js'):
    """One tiny frame(t) scene per seek edge, each written the way the kit asks, for gates/canary.py to render three ways:
    {name: html}. Every one must pass 'determinism' and 'seek parity'. Times worth probing: 0, 1.0 (a tween's start), 2.0."""
    head = ('<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#082A34;width:1280px;height:720px;overflow:hidden}'
            'body.pre #stage{visibility:hidden}#stage{position:absolute;inset:0;overflow:hidden;background:#082A34}'
            '.b{position:absolute;left:200px;top:200px;width:240px;height:120px;background:#E9F3F9}#kid{left:40px;top:30px;width:80px;height:40px;background:#E56B5E}%s</style></head>'
            '<body><div id="stage"><div class="b" id="a"><div class="b" id="kid"></div></div><div class="b" id="c" style="top:400px"></div></div>'
            '<script src="%s"></script><script src="%s"></script><script>\n\'use strict\';\nconst RENDER = /[?&]render/.test(location.search);\nif (RENDER) document.body.classList.add(\'pre\');\n'
            'const $ = s => document.querySelector(s);\n%s\nfunction frame(t) { MOTION.seek(t); }\nlet t0 = null;\nfunction loop(now) { if (t0 === null) t0 = now; frame(((now - t0) / 1000) %% 4); requestAnimationFrame(loop); }\n'
            'window.__seek = t => { document.body.classList.remove(\'pre\'); frame(t); return Promise.resolve(); };\nwindow.__step = t => frame(t);\nwindow.__total = 4;\nif (!RENDER) { requestAnimationFrame(loop); }\n</script></body></html>')
    block = lambda body, css='', opts="start: 0, end: 4": head % (css, gsap_src, motion_src, "MOTION.block('edge', (tl, el) => { %s }, { el: $('#a'), %s });" % (body, opts))
    return {
        'seek_on_tween_start': block("tl.fromTo(el, { x: 0 }, { x: 300, duration: 1, ease: 'none', immediateRender: false }, 1);"),
        'from_only_values': block("tl.fromTo(el, { x: 0 }, { x: 120, duration: 0.5, ease: 'none', immediateRender: false }, 0.2); tl.from(el, { y: 90, duration: 1, ease: 'none', immediateRender: false }, 1);"),
        'same_time_writes_at_zero': block("tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.5, ease: 'none', immediateRender: false }, 0); tl.fromTo($('#kid'), { opacity: 0 }, { opacity: 1, duration: 0.5, ease: 'none', immediateRender: false }, 0);", '#a,#kid{opacity:0}'),
        'call_at_playhead': block("tl.fromTo(el, { x: 0 }, { x: 200, duration: 2, ease: 'none', immediateRender: false }, 0); MOTION.onSeek(t => { $('#c').style.opacity = t >= 1 ? '1' : '0.3'; });"),
        'first_frame_state': block("tl.fromTo(el, { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.5, ease: 'none', immediateRender: false }, 0);", '#a{opacity:0}'),
        'caption_after_backward_seek': block("tl.fromTo(el, { x: 0 }, { x: 100, duration: 1, ease: 'none', immediateRender: false }, 0); const WORDS = [0.4, 1.1, 1.9, 2.6]; MOTION.onSeek(t => { $('#c').style.width = (60 * WORDS.filter(w => w <= t).length) + 'px'; });"),
        'hidden_parent': block("tl.fromTo(el, { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.4, ease: 'none', immediateRender: false }, 0.2); tl.fromTo($('#kid'), { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.4, ease: 'none', immediateRender: false }, 0.8);", '#a,#kid{opacity:0;visibility:hidden}', 'start: 0.5, end: 3'),
    }


# ------------------------------------------------------------- v5.3: is the root-direction rule still true?
def prove_root_dir(project=None, keep=False):
    """html_dir_attribute says a `dir` on <html> renders black. This renders three one-shot scenes through the canary's own
    probe (a browser, so not in a selftest): dir on <html>, dir on an inner element, no dir. -> (verdict, lines); verdict is
    'proven' (the root-dir frame is black or blank where the others are not), 'not reproduced' (retire the rule), or
    'not run' with the reason."""
    try:
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import canary
        from PIL import Image
    except Exception as e:
        return 'not run', ['needs gates/canary.py and Pillow (%s)' % type(e).__name__]
    d = tempfile.mkdtemp(prefix='lint_rootdir_', dir=os.path.join(project, 'out') if project and os.path.isdir(os.path.join(project, 'out')) else None)
    lines, mean = [], {}
    try:
        os.makedirs(os.path.join(d, 'scenes'))
        for name, root, inner in (('root_rtl', ' dir="rtl"', ''), ('inner_rtl', '', ' dir="rtl"'), ('plain', '', '')):
            html = GOOD_SNIPPET.replace('<html>', '<html%s>' % root).replace('<div id="stage">', '<div id="stage"%s><div style="position:absolute;right:80px;top:80px;width:400px;height:200px;background:#E9F3F9"></div>' % inner)
            html = re.sub(r"const card = GL\.textCard.*?\n|GL\.[a-zA-Z]+\(glx.*?\n|const three = import.*?\n", '', html).replace("GL.drive(glx, t); ", '')
            p = os.path.join(d, 'scenes', name + '.html')
            open(p, 'w', encoding='utf-8').write(html)
            files, _ = canary.probe(p, [0.5], 'cold', os.path.join(d, 'out'), prefix=name + '_', project=project or d)
            im = Image.open(list(files.values())[0]).convert('L')
            px = list(im.getdata())
            mean[name] = sum(px) / float(len(px))
            lines.append('%-10s mean luma %.1f, lit pixels %.2f %%' % (name, mean[name], 100.0 * sum(1 for v in px if v > 128) / len(px)))
    except Exception as e:
        return 'not run', lines + ['the probe did not run: %s: %s' % (type(e).__name__, str(e)[:200])]
    finally:
        if not keep:
            shutil.rmtree(d, ignore_errors=True)
    black = mean['root_rtl'] < 0.5 * min(mean['inner_rtl'], mean['plain'])
    lines.append('the frame with dir on <html> is %s' % ('darker than half of the others: the rule holds' if black else 'as bright as the others: the rule is not reproduced on this Chrome'))
    return ('proven' if black else 'not reproduced'), lines


# ------------------------------------------------------------------------------------------------ selftest
BAD_SNIPPET = r'''<!doctype html><html dir="rtl"><head><meta charset="utf-8">
<link href="https://fonts.googleapis.com/css2?family=Inter" rel="stylesheet">
<style>
html,body{margin:0;width:1920px;height:1080px}
#stage{position:absolute;inset:0}
#cover{position:absolute;inset:0;background:#fff}
.draw path{stroke-dasharray:120;stroke-dashoffset:120;vector-effect:non-scaling-stroke}
.fade{transition:opacity .3s}
.spin{animation:spin 2s infinite}
@keyframes spin{to{transform:rotate(360deg)}}
#cam{transform:translate(-50%,-50%);will-change:transform}
.t{font-family:"Nonexistent Family Zq"}
.u{font-family:'Helvetica Neue',Arial;z-index:-1}
</style></head>
<body><div id="stage"><div id="cover"></div><div id="cam"></div><div id="1st" class="t">x</div>
<img src="https://example.com/placeholder.png" loading="lazy">
<video src="clip.mp4" preload="none"/>
<p>/* visible */</p>
<div class="u" <span>swallowed</span>
</div>
<script>
const seed = Math.random();           // live
const t0 = Date.now(), now = performance.now(), d = new Date();
setTimeout(() => {}, 100);
fetch('/x');
document.querySelector('#cam').style.transform = 'scale(2)';
document.querySelector('#cam').style.willChange = 'transform';   /* will-change: auto in this comment is inert */
const v = document.querySelector('video'); v.play(); v.currentTime = 2;
const s = "Math.random() in a string is inert";   /* Date.now() in a comment is inert */
const img = new Image(); img.src = 'a.jpg';
const glc = document.createElement('canvas').getContext('webgl2');
GL.pass(glx, 'grain', $('#clipImg'), { amount: 0.06 });
GL.cutTransition(glx, { at: 1, name: 'lightLeak', from: () => card, to: () => $('#clipImg') });
const lib = import(libName);
function frame(t) { img.style.width = t + 'px'; window.__sync.push({ id: 'x', t: t }); }
</script></body></html>'''

GOOD_SNIPPET = r'''<!doctype html><html><head><meta charset="utf-8">
<style>
html,body{margin:0;background:#082A34;width:1280px;height:720px;font-family:Arial,sans-serif}
body.pre #stage{visibility:hidden}
#stage{position:absolute;inset:0;overflow:hidden;background:linear-gradient(180deg,#082A34,#204A56)}
#camera{position:absolute;inset:0;transform-origin:0 0}
#black{position:absolute;inset:0;background:#05161C;opacity:0}
@font-face{font-family:'Acme Sans';src:local('Arial')}
.card h1{font:400 64px/1.1 'Acme Sans',Georgia,serif}
</style></head>
<body><div id="stage"><div id="camera"><img id="clipImg" alt=""></div><div id="black"></div></div>
<script>
'use strict';
const RENDER = /[?&]render/.test(location.search);
if (RENDER) document.body.classList.add('pre');
const img = document.getElementById('clipImg');
document.getElementById('camera').style.willChange = 'auto';
const READY = document.fonts.load('400 64px Acme Sans').catch(() => null);
let pend = [];
function setSrc(src) { if (img.getAttribute('src') !== src) { img.setAttribute('src', src); pend.push(img.decode().catch(() => {})); } }
const card = GL.textCard(glx, { title: 'Acme' });
GL.cutTransition(glx, { at: 1, dur: 0.35, name: 'chromaSplit', from: () => card, to: () => img });
GL.cutTransition(glx, { at: 4, name: 'lightLeak', from: () => card, to: () => closeCard, passes: t => [['vignette', {}], ['grain', { frame: GL.frameIndex(t) }]] });
GL.chain(glx, card, [['vignette', { amount: 0.12 }]]);
window.__sync = []; window.__sync.push({ id: 'kpi:land', t: 2.4 });
const three = import('../node_modules/three/build/three.module.js');
function frame(t) { pend = []; document.getElementById('camera').style.transform = 'scale(' + (1 + 0.01 * t).toFixed(4) + ')'; GL.drive(glx, t); return pend.length ? Promise.all(pend) : undefined; }
let t0 = null;
function loop(now) { if (t0 === null) t0 = now; frame((now - t0) / 1000); requestAnimationFrame(loop); }
window.__seek = t => { document.body.classList.remove('pre'); return Promise.resolve(frame(t)).then(() => frame(t)); };
window.__step = t => frame(t);
window.__total = 10;
if (!RENDER) { requestAnimationFrame(loop); }
</script></body></html>'''

EXPECT_BAD = ['clock_or_random_in_scene', 'wall_clock_scheduler', 'fetch_mid_render', 'missing_render_contract',
              'transition_declared_in_css', 'css_animation_present', 'whole_frame_cover_at_load',
              'missing_opaque_stage_background', 'transform_set_twice', 'layout_property_motion',
              'video_or_audio_tag_in_scene', 'img_loading_lazy', 'media_load_switched_off', 'example_url_in_scene',
              'media_tag_self_closed', 'html_dir_attribute', 'comment_shows_as_text', 'tag_left_open',
              'z_index_below_zero', 'id_starts_with_digit', 'stage_size_differs_from_capture', 'media_driven_by_script',
              'img_without_decode', 'font_family_unresolved',
              'gl_context_owner', 'finishing_on_footage', 'gl_transition_over_footage', 'sync_push_in_frame', 'dynamic_import',
              'will_change_layer', 'dash_nonscaling_stroke']


# ---- v5.3 fixtures: for every rule of the pack one text that must warn and one that must stay silent
_FS = ("const FS = `precision highp float;\nuniform vec2 uRes; uniform float uT, uAmt, uProgress; varying vec2 vUv; varying vec3 vN;\nvoid main(){\n"
       "  vec3 n = vN, l = vec3(0.3, 0.6, 0.7), v = vec3(0.0, 0.0, 1.0), d = vec3(vUv, 1.0); vec2 p = vUv; float r = vUv.x, x = vUv.y, a = r, b = x, lo = 0.2, hi = 0.8;\n"
       "  %s\n  gl_FragColor = vec4(1.0); }`;\n")
PACK_CASES = [
    {'code': 'shader_pow_signed_base', 'kind': 'glsl', 'n': 2,
     'bad': "float ndv = max(dot(n, v), 0.0); float fres = pow(1.0 - ndv, 3.0);\n  float band = exp(-pow((vUv.x - uT) * 2.4, 2.0));",
     'good': "float ndv = clamp(dot(n, v), 0.0, 1.0); float fres = pow(1.0 - ndv, 3.0); float g = pow(max(1.0 - x, 0.0), 2.0); float h = pow(abs(a - b), 1.5);\n"
             "  float bx = (vUv.x - uT) * 2.4; float band = exp(-bx * bx); float s = pow(1.0 - smoothstep(lo, hi, r), 2.0); float e = pow(x, 2.2);"},
    {'code': 'shader_root_log_domain', 'kind': 'glsl', 'n': 3,
     'bad': "float s = sqrt(1.0 - r * r);\n  float k = log(length(d));\n  float q = inversesqrt(dot(d, d));",
     'good': "float s = sqrt(max(1.0 - r * r, 0.0)); float k = log(max(length(d), 1e-6)); float q = inversesqrt(dot(d, d) + 1e-6); float m = sqrt(dot(d, d)); float c = log(2.0);"},
    {'code': 'shader_trig_unclamped', 'kind': 'glsl', 'n': 2,
     'bad': "float t1 = acos(dot(n, l));\n  float t2 = asin(d.y);",
     'good': "float t1 = acos(clamp(dot(n, l), -1.0, 1.0)); float cy = clamp(d.y, -1.0, 1.0); float t2 = asin(cy);"},
    {'code': 'shader_normalize_zero', 'kind': 'glsl', 'n': 2,
     'bad': "vec2 dir = normalize(vUv - 0.5);\n  vec2 z = normalize(vec2(0.0));",
     'good': "vec3 nn = normalize(vN); vec3 hh = normalize(l + v); vec2 q = vUv - 0.5; vec2 dir = q / max(length(q), 1e-6);"},
    {'code': 'shader_divide_unfloored', 'kind': 'glsl', 'n': 5,       # uProgress is not a size uniform: only a whole word of the name counts
     'bad': "float k = 1.0 / uAmt;\n  vec2 u2 = p / length(p);\n  float e = x / dot(n, l);\n  float w = x / uProgress;\n  float q = 1.0 / sqrt(dot(d, d));",
     'good': "float k = 1.0 / max(uAmt, 1e-4); vec2 st = gl_FragCoord.xy / uRes; float len = length(p); vec2 u2 = len > 1e-4 ? p / len : vec2(0.0); float hx = x / 2.0;\n"
             "  float w = x / max(uProgress, 1e-4); float q = 1.0 / sqrt(max(dot(d, d), 1e-6));"},
    {'code': 'shader_smoothstep_edges', 'kind': 'glsl', 'n': 3,
     'bad': "float e1 = smoothstep(1.0, 0.25, r);\n  float e2 = smoothstep(0.5, 0.5, r);\n  float e3 = smoothstep(lo, lo, r);",
     'good': "float e1 = 1.0 - smoothstep(0.25, 1.0, r); float e2 = smoothstep(lo, hi, r);"},
    {'code': 'shader_mod_zero', 'kind': 'glsl', 'n': 2,
     'bad': "float m1 = mod(x, 0.0);\n  float m2 = mod(x, uAmt);",
     'good': "float m1 = mod(x, 2.0); float m2 = mod(x, max(uAmt, 1e-4));"},
    {'code': 'draw_on_end_cap', 'kind': 'js', 'n': 4,
     'bad': "const path = mk('path', { d, fill: 'none', 'stroke-width': 3, 'stroke-linecap': 'round', 'stroke-dasharray': len + ' ' + len, 'stroke-dashoffset': len }, svg);\n"
            "const mark = '<path class=\"ln\" d=\"M0 0 H90\" stroke-linecap=\"round\"/>';\nline.style.strokeDasharray = total.toFixed(2);\nfunction draw(u) { line.style.strokeDashoffset = (total * (1 - u)).toFixed(2); }\n"
            + "\n" * 14 +                                           # further than the 12 lines a cap in markup reaches
            "arc.setAttribute('stroke-linecap', 'round');\narc.setAttribute('stroke-dasharray', A);\nfunction grow(u) { arc.setAttribute('stroke-dashoffset', A * (1 - u)); }\n"
            + "\n" * 14 +
            "const tick = '<path d=\"M0 0 H40\" stroke-linecap=\"round\" stroke-dasharray=\"' + T + '\" stroke-dashoffset=\"' + T + '\"/>';\n",
     'good': "const pad = 3;\nconst path = mk('path', { d, 'stroke-linecap': 'round', 'stroke-dasharray': len + ' ' + (len + 2 * pad), 'stroke-dashoffset': len + pad }, svg);\n"
             "set(tick, { strokeDasharray: L, strokeDashoffset: L, opacity: 0 });\n"
             "ring.setAttribute('stroke-dasharray', f2(C)); ring.setAttribute('stroke-dashoffset', f2(C * (1 - p))); ring.setAttribute('stroke-linecap', p >= 1 ? 'round' : 'butt');\n"
             "const ref = mk('line', { 'stroke-dasharray': '6 5', x1: 0, x2: 0 }, svg);\nconst plain = mk('path', { 'stroke-dasharray': n + ' ' + n, 'stroke-dashoffset': n }, svg);\n"
             + "\n" * 14 +
             "rule.setAttribute('stroke-dasharray', R);\nfunction rise(u) { rule.setAttribute('stroke-dashoffset', R * (1 - u)); }\n"          # a butt cap: no cap is written
             "const dash = '<path d=\"M0 0 H40\" stroke-dasharray=\"' + T + '\" stroke-dashoffset=\"' + T + '\"/>';\n"},
    {'code': 'draw_on_end_cap', 'kind': 'markup', 'n': 1, 'name': 'a shape written in the page',
     'bad': '<svg viewBox="0 0 100 10"><path d="M0 5 H100" fill="none" stroke="#E56B5E" stroke-width="3" stroke-linecap="round" stroke-dasharray="100" stroke-dashoffset="100"/></svg>',
     'good': '<svg viewBox="0 0 100 30"><path d="M0 5 H100" stroke-linecap="round" stroke-dasharray="100 106" stroke-dashoffset="103"/>'
             '<path d="M0 15 H100" stroke-dasharray="100" stroke-dashoffset="100"/><path d="M0 25 H100" opacity="0" stroke-linecap="round" stroke-dasharray="100" stroke-dashoffset="100"/>'
             '<line x1="0" x2="100" stroke-linecap="round" stroke-dasharray="6 5"/></svg>'},
    {'code': 'draw_on_end_cap', 'kind': 'css', 'n': 1, 'name': 'a CSS rule; the marker highlight draws on by clip-path',
     'bad': ".ring{fill:none;stroke-width:8;stroke-linecap:round;stroke-dasharray:240;stroke-dashoffset:240}",
     'good': ".ring{fill:none;stroke-linecap:round;stroke-dasharray:240 260;stroke-dashoffset:250}\n.tick{stroke-dasharray:120;stroke-dashoffset:120}\n"
             ".hl.mark,.hl.line{position:absolute;pointer-events:none}\n"
             ".hl.mark{background:var(--hl-mark,#FFCD46);mix-blend-mode:multiply;border-radius:3px;clip-path:inset(-2px calc((1 - var(--p,0)) * 100%) -2px -2px round 3px)}\n"
             ".hl.line::after{content:\"\";position:absolute;left:0;bottom:-3px;height:3px;border-radius:2px;background:var(--hl-line,#F2D894);width:calc(var(--p,0) * 100%)}"},
    {'code': 'random_uuid', 'kind': 'js', 'n': 2,
     'bad': "const id = crypto.randomUUID();\nconst k = nanoid();\n",
     'good': "const id = 'card-' + index;\nconst note = \"crypto.randomUUID() in a string is inert\";   // crypto.randomUUID() in a comment too\n"},
    {'code': 'server_root_path', 'kind': 'js', 'n': 2,
     'bad': "img.src = '/broll/nb/page.jpg';\nlink.setAttribute('href', '/assets/skin.css');\n",
     'good': "img.src = '../broll/nb/page.jpg';\nconst half = total / 2, re = /\\/x/;\n"},
    {'code': 'server_root_path', 'kind': 'css', 'n': 1, 'name': 'url() in a style block',
     'bad': ".bg{background:url(/img/bg.png)}", 'good': ".bg{background:url(img/bg.png)}"},
    {'code': 'server_root_path', 'kind': 'markup', 'n': 1, 'name': 'an attribute',
     'bad': '<img src="/assets/logo.png" alt="">', 'good': '<img src="assets/logo.png" alt=""><a href="#top"></a>'},
    {'code': 'selector_matches_style_text', 'kind': 'css', 'n': 1,
     'bad': '[style*="display: none"]{outline:0}', 'good': '[data-state="off"]{outline:0}'},
    {'code': 'selector_matches_style_text', 'kind': 'js', 'n': 1, 'name': 'querySelector',
     'bad': "const off = document.querySelectorAll('[style*=\"opacity: 0\"]');\n", 'good': "const off = document.querySelectorAll('[data-state=\"off\"]');\n"},
    {'code': 'transform_3d_oversize', 'kind': 'css', 'n': 1,
     'bad': "#world{position:absolute;width:4000px;height:2400px;transform:rotateX(55deg)}",
     'good': "#world{position:absolute;width:2400px;height:1200px;transform:rotateX(55deg)}\n#wide{position:absolute;width:4000px;height:2400px;transform:translate(10px,0)}"},
    {'code': 'window_never_visible', 'kind': 'js', 'n': 2,
     'bad': "MOTION.block('late', build, { el: card, start: 12, end: 10 });\nconst SHOTS = [{ t0: 8, t1: 8, clip: 'q' }];\n",
     'good': "MOTION.block('late', build, { el: card, start: 10, end: 12 });\nconst SHOTS = [{ t0: 8, t1: 9.5, clip: 'q' }];\n"},
    {'code': 'tl_library_before_load', 'kind': 'scripts', 'n': 3,
     'bad': '<script>gsap.registerPlugin({ name: "x" });</script><script src="lib/motion.js" defer></script><script src="node_modules/gsap/dist/gsap.min.js"></script>',
     'good': '<script src="node_modules/gsap/dist/gsap.min.js"></script><script src="lib/motion.js"></script><script>gsap.registerPlugin({ name: "x" });</script>'},
]


def _fx_scene(css='', markup='', scripts='', js=''):
    """The good 5.2.6 scene with a fixture put in: CSS in its style block, markup on the stage, script tags, or script text."""
    s = GOOD_SNIPPET.replace('</style>', css + '\n</style>', 1).replace('<div id="stage">', '<div id="stage">' + markup, 1)
    return s.replace('<script>', scripts + '<script>', 1).replace('window.__total = 10;', js + '\nwindow.__total = 10;', 1)


def selftest():
    d = tempfile.mkdtemp(prefix='lint_selftest_')
    fails = []

    def check(cond, what):
        if not cond:
            fails.append(what)
        return bool(cond)
    try:
        ok = _selftest(d, check)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    for f in fails:
        print('selftest  FAIL  ' + f)
    print('selftest  ' + ('PASS' if ok and not fails else 'FAIL'))
    return ok and not fails


def _selftest(d, check):
    bad, good = os.path.join(d, 'bad.html'), os.path.join(d, 'good.html')
    open(bad, 'w', encoding='utf-8').write(BAD_SNIPPET)
    open(good, 'w', encoding='utf-8').write(GOOD_SNIPPET)
    rb = lint_paths([bad], with_libs=False)
    rg = lint_paths([good], with_libs=False)
    got = {f['code'] for f in rb['findings']}
    missing = [c for c in EXPECT_BAD if c not in got]
    good_errs = [f['code'] for f in rg['findings'] if f['severity'] == 'error']
    # string / comment immunity: exactly four live non-deterministic calls in BAD (random, now, perf, new Date)
    nd = [f for f in rb['findings'] if f['code'] == 'clock_or_random_in_scene']
    print('selftest  bad.html : %d findings, %d errors, codes fired %d/%d' % (len(rb['findings']), rb['errorCount'], len(EXPECT_BAD) - len(missing), len(EXPECT_BAD)))
    print('selftest  good.html: %d findings, %d errors %s' % (len(rg['findings']), rg['errorCount'], good_errs or ''))
    print('selftest  clock_or_random_in_scene live hits: %d (expect 4; string + comment ignored)' % len(nd))
    # node_modules allow-list: gsap passes through as info, any other package is third_party_runtime
    for sub in ('node_modules/gsap/dist', 'node_modules/other-anim/build'):
        os.makedirs(os.path.join(d, sub), exist_ok=True)
        open(os.path.join(d, sub, 'lib.min.js'), 'w', encoding='utf-8').write('/* library */\n')
    nm = os.path.join(d, 'nm.html')
    open(nm, 'w', encoding='utf-8').write(GOOD_SNIPPET.replace('<script>', '<script src="node_modules/gsap/dist/lib.min.js"></script>'
                                                               '<script src="node_modules/other-anim/build/lib.min.js"></script><script>', 1))
    rn = lint_paths([nm], with_libs=True)
    runtime = [f for f in rn['findings'] if f['code'] == 'third_party_runtime']
    nm_ok = len(runtime) == 1 and 'other-anim' in runtime[0]['message'] and any(f['code'] == 'third_party_library' for f in rn['findings'])
    print('selftest  nm.html   : third_party_runtime x%d (other-anim), gsap passes as info -> %s' % (len(runtime), 'ok' if nm_ok else 'FAIL'))
    ok = not missing and not good_errs and len(nd) == 4 and not rb['ok'] and rg['ok'] and nm_ok
    if missing:
        print('selftest  MISSING on bad.html: ' + ', '.join(missing))

    # ------------------------------------------------------------------------------------------- v5.3
    pack = lambda rep, code=None: [f for f in rep['findings'] if f.get('pack') and f['severity'] == 'warning' and (code is None or f['code'] == code)]
    # 1. a film from before 5.3: the 5.2.6 scenes carry no pack warning, strict means what it meant, the report has the old keys
    check(not pack(rb) and not pack(rg), 'the 5.2.6 bad and good scenes carry no v5.3 warning: %s' % [f['code'] for f in pack(rb) + pack(rg)])
    check(lint_paths([good], with_libs=False, strict=True)['ok'] == (rg['warningCount'] == 0) and rg['packWarningCount'] == 0, '--strict on the 5.2.6 good scene fails exactly when it has 5.2.6 warnings')
    # the CSS that references/product-camera.md asks a scene to carry (a marker over the product's text: multiply blend, drawn on
    # by clip-path) adds no finding of any kind to the good scene
    hl = os.path.join(d, 'hl.html')
    open(hl, 'w', encoding='utf-8').write(_fx_scene(css=".hl.mark,.hl.line{position:absolute;pointer-events:none}\n.hl.mark{background:var(--hl-mark,#FFCD46);mix-blend-mode:multiply;border-radius:3px;\n"
                                                        "  clip-path:inset(-2px calc((1 - var(--p,0)) * 100%) -2px -2px round 3px)}\n.hl.line::after{content:\"\";position:absolute;left:0;bottom:-3px;height:3px;border-radius:2px;\n"
                                                        "  background:var(--hl-line,#F2D894);width:calc(var(--p,0) * 100%)}\n.hl.mark.tone-accent{background:#F6B8AE}",
                                                    markup='<div class="hl mark" id="hl_flt" style="left:10.7px;top:686.7px;width:266.7px;height:17.3px;"></div>'))
    rh = lint_paths([hl], with_libs=False)
    check(sorted((f['code'], f['severity']) for f in rh['findings']) == sorted((f['code'], f['severity']) for f in rg['findings']), 'the marker highlight CSS and markup add no finding: %s' % sorted({f['code'] for f in rh['findings']} - {f['code'] for f in rg['findings']}))
    print('selftest  5.2.6 scenes: 0 warnings from the v5.3 rules; --strict keeps its meaning')
    # 2. every rule of the pack: a text that must warn, a text that must stay silent
    os.makedirs(os.path.join(d, 'fx', 'lib')); os.makedirs(os.path.join(d, 'fx', 'node_modules', 'gsap', 'dist'))
    for stub in ('lib/motion.js', 'node_modules/gsap/dist/gsap.min.js'):
        open(os.path.join(d, 'fx', stub), 'w', encoding='utf-8').write('/* stand-in */\n')
    seen, n_ok = set(), 0
    for i, c in enumerate(PACK_CASES + [dict(t, kind='tl', n=1) for t in TL_CASES]):
        res = {}
        for v in ('bad', 'good'):
            body = c[v]
            if c['kind'] == 'glsl':
                p, text = os.path.join(d, 'fx', 'c%02d_%s.js' % (i, v)), _FS % body
            elif c['kind'] == 'js':
                p, text = os.path.join(d, 'fx', 'c%02d_%s.js' % (i, v)), body
            elif c['kind'] == 'tl':
                p, text = os.path.join(d, 'fx', 'c%02d_%s.js' % (i, v)), "MOTION.block('x', (tl, el) => {\n  const kid = el.firstChild;\n  %s\n}, { el: $('#a'), start: 0, end: 6 });\n" % body.replace('; tl.', ';\n  tl.')
            else:
                p = os.path.join(d, 'fx', 'c%02d_%s.html' % (i, v))
                text = _fx_scene(**{{'css': 'css', 'markup': 'markup', 'scripts': 'scripts'}[c['kind']]: body})
            open(p, 'w', encoding='utf-8').write(text)
            res[v] = lint_paths([p], with_libs=False)
        hit, quiet = pack(res['bad'], c['code']), pack(res['good'])
        label = '%s%s' % (c['code'], (' (%s)' % c['name']) if c.get('name') else '')
        good_here = check(len(hit) >= c['n'], '%s: the bad text gives %d warning(s), expected %d' % (label, len(hit), c['n'])) and \
            check(not quiet, '%s: the good text is not silent: %s' % (label, ['%s:%d' % (f['code'], f['line']) for f in quiet])) and \
            check(all(f['hint'] for f in hit), '%s: a warning without a hint' % label)
        n_ok += 1 if good_here else 0
        seen.add(c['code'])
    check(seen == set(PACK) - {'stylesheet_url_unresolved', 'footage_slot_exceeds_source', 'world_one_worker'}, 'every rule of the pack has a fixture here (three are project rules, below): missing %s' % sorted(set(PACK) - seen))
    check(all(len(c) <= 34 for c in PACK), 'a rule code is longer than the report column')
    print('selftest  v5.3 pack: %d/%d fixtures (a text that warns, a text that stays silent) over %d rules' % (n_ok, len(PACK_CASES) + len(TL_CASES), len(seen)))
    # an overlap shorter than a millionth of a second is none. 0.1 + 0.2 is 0.30000000000000004 and 0.4 + 0.2 is 0.6000000000000001
    # in floating point, so each first tween below ends a hair after the next write starts although they meet on one instant: the
    # four rules that read an overlap stay silent. The first pair with its second tween 0.05 s earlier still warns.
    bob = "tl.fromTo(el, { y: 0 }, { y: -9, duration: 0.2, immediateRender: false }, 0.1); tl.fromTo(el, { y: -9 }, { y: 0, duration: 0.2, immediateRender: false }, %s);"
    meet = (bob % '0.3' + " tl.fromTo(el, { x: 0 }, { x: 40, duration: 0.2, immediateRender: false }, 0.1); tl.to(el, { x: 80, duration: 0.2 }, 0.3); "
            "tl.fromTo(kid, { x: 0 }, { x: 40, duration: 0.2, immediateRender: false }, 0.4); tl.set(kid, { x: 0 }, 0.6); "
            "tl.fromTo(kid, { y: 0 }, { y: 40, duration: 0.2, immediateRender: false }, 0.1); tl.to(kid, { y: '+=8', duration: 0.2 }, 0.3);")
    tl_rep = {}
    for name, body in (('meet', meet), ('into', bob % '0.25')):
        p = os.path.join(d, 'fx', 'tl_%s.js' % name)
        open(p, 'w', encoding='utf-8').write("MOTION.block('x', (tl, el) => {\n  const kid = el.firstChild;\n  %s\n}, { el: $('#a'), start: 0, end: 6 });\n" % body.replace('; tl.', ';\n  tl.'))
        tl_rep[name] = pack(lint_paths([p], with_libs=False))
    check(0.1 + 0.2 > 0.3 and 0.4 + 0.2 > 0.6 and not tl_rep['meet'], 'tweens that meet on one instant are not an overlap, whatever the floating-point sum says: %s' % [(f['code'], f['line']) for f in tl_rep['meet']])
    check([(f['code'], f['line']) for f in tl_rep['into']] == [('tl_overlap_same_property', 4)] and 'for 0.05 s' in tl_rep['into'][0]['hint'], 'the same two tweens 0.05 s into each other still warn: %s' % [(f['code'], f['line']) for f in tl_rep['into']])
    print('selftest  tweens that meet on one instant: no overlap; 0.05 s into each other: tl_overlap_same_property')
    # 3. what a shader is: a block in the scene is read as one, a one-statement string and plain JavaScript are not
    blk = os.path.join(d, 'fx', 'shader_block.html')
    open(blk, 'w', encoding='utf-8').write(_fx_scene(scripts='<script type="x-shader/x-fragment" id="fs">precision highp float; varying vec3 vN;\nvoid main(){ float ndv = max(dot(vN, vec3(0.0, 0.0, 1.0)), 0.0);\n  gl_FragColor = vec4(pow(1.0 - ndv, 3.0)); }</script>'))
    rs = lint_paths([blk], with_libs=False)
    pow_line = 1 + [i for i, ln in enumerate(open(blk, encoding='utf-8').read().split('\n')) if 'pow(1.0 - ndv' in ln][0]
    check(len(pack(rs, 'shader_pow_signed_base')) == 1 and pack(rs)[0]['line'] == pow_line and not [f for f in rs['findings'] if f['code'] == 'js_syntax_error'], 'a <script type="x-shader/..."> block is linted as a shader, on its own line, and not parsed as JavaScript: %s' % [(f['code'], f['line']) for f in rs['findings'] if f['severity'] != 'info'])
    inert = os.path.join(d, 'fx', 'inert.js')
    open(inert, 'w', encoding='utf-8').write("const fixture = 'float f = pow(1.0 - x, 5.0);';\nconst ease = x => 1 - Math.pow(1 - x, 4);\nconst half = a / length(b);\n")
    check(not pack(lint_paths([inert], with_libs=False)), 'a one-statement string, Math.pow and JS division are not shader text')
    # 4. the GL owners: the 3D world kit is one, any other file is not; a kit's own loader is not a media control
    for name, owner in (('world3d.js', True), ('filmback.js', True), ('reel.js', True), ('other.js', False)):
        p = os.path.join(d, 'fx', 'lib', name)
        open(p, 'w', encoding='utf-8').write("const gl = canvas.getContext('webgl2'); const mod = import(base + 'three.module.js');\nKIT.load();\n")
        codes = {f['code'] for f in lint_paths([p], with_libs=False)['findings']}
        check(('gl_context_owner' in codes) != owner and ('dynamic_import' in codes) != owner and 'media_driven_by_script' not in codes, 'lib/%s as a GL owner: %s' % (name, sorted(codes)))
    check('media_driven_by_script' in got, 'media.load() / play() still fail')
    med = os.path.join(d, 'fx', 'media_caps.js')
    open(med, 'w', encoding='utf-8').write("const VID = document.createElement('video'); VID.src = 'clip.mp4';\nVID.load();\n")
    check('media_driven_by_script' in {f['code'] for f in lint_paths([med], with_libs=False)['findings']}, 'an upper-case name the file uses as a media element is not a library namespace: VID.load() still fails')
    # the same name with nothing but .load() called on it: an element the file made or looked up fails as it did on 5.2.6
    for i, made in enumerate(("new Audio('assets/bed.mp3')", "document.createElement('video')", "document.querySelector('video')", "stage.querySelectorAll('audio')[0]", "document.getElementById('clip')")):
        p = os.path.join(d, 'fx', 'media_bound_%d.js' % i)
        open(p, 'w', encoding='utf-8').write("const CLIP = %s;\nCLIP.load();\n" % made)
        hit = [(f['line'], f['severity']) for f in lint_paths([p], with_libs=False)['findings'] if f['code'] == 'media_driven_by_script']
        check(hit == [(2, 'error')], 'an upper-case name the file binds to an element is not a library namespace: CLIP = %s; CLIP.load() fails: %s' % (made, hit))
    kit = os.path.join(d, 'fx', 'kit_loader.js')
    open(kit, 'w', encoding='utf-8').write("const KIT = (function () { const el = document.createElement('canvas'); return { el: el, load: function () { return el; } }; })();\n"
                                           "const HOST = document.querySelector('#stage'), cards = document.querySelectorAll('.card');\nKIT.load();\n")
    check('media_driven_by_script' not in {f['code'] for f in lint_paths([kit], with_libs=False)['findings']}, 'a library loader stays allowed in a file that makes and looks up elements under other names: KIT.load()')
    # the film back of the 3D kit develops a world or a drawn canvas, never the footage lane (as its host or as its source)
    fbk = os.path.join(d, 'fx', 'filmback_lane.js')
    open(fbk, 'w', encoding='utf-8').write("const a = FILMBACK.create($('#clipWrap'), { source: W.canvas, render: W.render });\nconst b = FILMBACK.create(host, { source: lane.canvas, render: draw });\n"
                                           "const c = FILMBACK.create($('#w3d'), { source: W.canvas, render: W.render });\n")
    ff = [f for f in lint_paths([fbk], with_libs=False)['findings'] if f['code'] == 'finishing_on_footage']
    check([(f['line'], f['severity']) for f in ff] == [(1, 'error'), (2, 'error')] and 'FILMBACK.create(' in ff[0]['message'],
          'FILMBACK.create on the footage lane is finishing on footage, on a layer of its own it is not: %s' % [(f['line'], f['message'][:60]) for f in ff])
    print('selftest  GL owners: %s' % ', '.join(GL_OWNERS))
    # 5. right-to-left: dir on <html> fails as before, dir on an inner element passes (--prove-dir renders both)
    rtl = os.path.join(d, 'fx', 'rtl.html')
    open(rtl, 'w', encoding='utf-8').write(GOOD_SNIPPET.replace('<html>', '<html lang="ar">').replace('<div id="stage">', '<div id="stage" dir="rtl"><p style="direction:rtl">text</p>'))
    check('html_dir_attribute' in got and 'html_dir_attribute' not in {f['code'] for f in lint_paths([rtl], with_libs=False)['findings']}, 'right-to-left on an inner element is not the root-direction fault')
    # 6. one line waived by a comment; strict levels; the gate row
    al = os.path.join(d, 'fx', 'allow.js')
    open(al, 'w', encoding='utf-8').write("const a = crypto.randomUUID();   // lint-allow: random_uuid\n// lint-allow: server_root_path, random_uuid\nconst b = crypto.randomUUID(); link.setAttribute('href', '/x.css');\nconst c = crypto.randomUUID();   // lint-allow: server_root_path\n")
    ra = lint_paths([al], with_libs=False)
    check([(f['line'], f['code']) for f in pack(ra)] == [(4, 'random_uuid')] and len([f for f in ra['findings'] if f['severity'] == 'info' and 'allowed by a lint-allow comment' in f['message']]) == 3,
          'lint-allow waives the named rule on its line and the next: %s' % [(f['line'], f['code'], f['severity']) for f in ra['findings']])
    check(ra['ok'] and lint_paths([al], with_libs=False, strict=True)['ok'] and not lint_paths([al], with_libs=False, strict='all')['ok'], 'a v5.3 warning passes --strict and fails --strict=all')
    al2 = os.path.join(d, 'fx', 'allow_err.js')
    open(al2, 'w', encoding='utf-8').write("const r = Math.random();   // lint-allow: clock_or_random_in_scene\n")
    check(lint_paths([al2], with_libs=False)['errorCount'] == 1, 'a comment cannot waive a 5.2.6 error')
    al3 = os.path.join(d, 'fx', 'allow_reason.js')
    open(al3, 'w', encoding='utf-8').write("const a = crypto.randomUUID();   // lint-allow: random_uuid because the id is never drawn\n\nconst b = crypto.randomUUID();   // lint-allow: all\n")
    check([(f['line'], f['code']) for f in pack(lint_paths([al3], with_libs=False))] == [(3, 'random_uuid')], 'a reason may follow the code, and a waiver names its rule (no wildcard)')
    P = os.path.join(d, 'proj')
    for sub in ('scenes/css', 'scenes/img', 'broll', 'out', 'node_modules/gsap/dist'):
        os.makedirs(os.path.join(P, sub))
    for f in ('scenes/img/bg.png', 'scenes/img/ok.png', 'scenes/img/two words.png', 'node_modules/gsap/dist/gsap.min.js', 'scenes/timing_film.js'):
        open(os.path.join(P, f), 'w', encoding='utf-8').write('/* stand-in */\n')
    open(os.path.join(P, 'scenes', 'css', 'skin.css'), 'w', encoding='utf-8').write(".bg{background:url(img/bg.png)}\n.ok{background:url(../img/ok.png)}\n.x{background:url(img/none.png)} /* lint-allow: stylesheet_url_unresolved */\n"
                                                                                     ".sp{background:url('../img/two words.png')}\n.enc{background:url(../img/two%20words.png)}\n.gone{background:url('img/not here.png')}\n")
    open(os.path.join(P, 'broll', 'clips.js'), 'w', encoding='utf-8').write('window.CLIPS = {"send": {"kind": "seq", "frames": 52, "fps": 30}, "q": {"kind": "still"}};\n')
    scene = os.path.join(P, 'scenes', 'film.html')
    open(scene, 'w', encoding='utf-8').write(_fx_scene(scripts='<link rel="stylesheet" href="css/skin.css"><script src="../node_modules/gsap/dist/gsap.min.js"></script><script src="timing_film.js"></script><script src="../broll/clips.js"></script>'))
    r0 = lint_paths([scene], project=P)
    check(not pack(r0, 'footage_slot_exceeds_source') and not pack(r0, 'window_never_visible'), 'no out/timeline.json: the project rules say nothing')
    shots = [{'clip': 'send', 't0': 10, 't1': 14, 'play': {'at': 10.45}}, {'clip': 'send', 't0': 20, 't1': 22.2, 'play': {'at': 20.45}}, {'clip': 'send', 't0': 30, 't1': 34, 'play': {'at': 30, 'loop': [40, 51]}},
             {'clip': 'send', 't0': 40, 't1': 44, 'hold': 0.5}, {'clip': 'send', 't0': 50, 't1': 54, 'play': {'at': 50, 'rate': 0.4}}, {'clip': 'q', 't0': 60, 't1': 60}, {'clip': 'q', 't0': 61, 't1': 70}]
    json.dump({'total': 70, 'shots': shots}, open(os.path.join(P, 'out', 'timeline.json'), 'w'))
    r1 = lint_paths([scene], project=P)
    slot, win, sheet = pack(r1, 'footage_slot_exceeds_source'), pack(r1, 'window_never_visible'), pack(r1, 'stylesheet_url_unresolved')
    check(len(slot) == 1 and 'shot 1 ' in slot[0]['message'] and 'held 1.82 s' in slot[0]['message'] and '(hold: 0.55)' in slot[0]['hint'],
          'a seq that runs out is reported once, with the hold fraction that starts where its frames end; a rounding overrun, a loop, a declared hold and a slower rate are not: %s' % [(f['message'], f['hint'][:80]) for f in slot])
    check(len(win) == 1 and 'shot 6 ' in win[0]['message'], 'a shot that ends at its start is reported: %s' % [f['message'] for f in win])
    check(len(sheet) == 2 and 'img/bg.png' in sheet[0]['message'] and 'exists beside the scene' in sheet[0]['hint'] and '../img/bg.png' in sheet[0]['hint'] and sheet[0]['file'].replace('\\', '/').endswith('css/skin.css')
          and 'img/not here.png' in sheet[1]['message'],
          'a url() in a linked stylesheet resolves from the stylesheet\'s folder (two faults, one waived; a right one, a name with a space and its %%20 form are found): %s' % [(f['file'], f['message']) for f in sheet])
    un = dict((u['file'], u['why']) for u in r1['unread'])
    check(sorted(un) == ['../broll/clips.js', '../node_modules/gsap/dist/gsap.min.js', '../node_modules/three/build/three.module.js', 'css/skin.css', 'timing_film.js'] and un['timing_film.js'] == 'generated data'
          and un['../node_modules/gsap/dist/gsap.min.js'] == 'library' and un['../node_modules/three/build/three.module.js'] == 'module import' and un['css/skin.css'].startswith('stylesheet'),
          'the report names the linked files it did not lint: %s' % un)
    q = {'audit_text': False}
    row = run({'qa': q, 'scene_html': scene, 'project': P})
    check(len(row) == 3 and row[0][0] == 'lint' and ' | warn: 4 from the 5.3 rules: ' in row[0][2] and row[0][1] == r1['ok'], 'the lint row carries the v5.3 warnings as warn: %s' % (row[0],))
    old_row = run({'qa': q, 'scene_html': good, 'project': d})
    check(old_row[0][2] == '%d errors, %d warnings%s' % (rg['errorCount'], rg['warningCount'], (' | warnings: ' + ', '.join(sorted({f['code'] for f in rg['findings'] if f['severity'] == 'warning'})[:4])) if rg['warningCount'] else ''),
          'the lint row of a 5.2.6 scene reads as it did: %s' % (old_row[0],))
    # with the shots written out in scenes/shots.js a finding points at its shot, and a comment on that line waives it
    sj = os.path.join(P, 'scenes', 'shots.js')
    edit = ['window.SHOTS = [', '  // the edit'] + ["  { t0: %s, t1: %s, clip: '%s' }," % (s['t0'], s['t1'], s['clip']) for s in shots] + ['];', '']
    open(sj, 'w', encoding='utf-8').write('\n'.join(edit))
    r2 = lint_paths([scene], project=P)
    s2, w2 = pack(r2, 'footage_slot_exceeds_source'), pack(r2, 'window_never_visible')
    check(len(s2) == 1 and (s2[0]['file'], s2[0]['line']) == ('scenes/shots.js', 3) and len(w2) == 1 and w2[0]['line'] == 8 and slot[0]['file'] == 'out/timeline.json',
          'a shot finding points at the shot\'s line in scenes/shots.js, and at the timeline when the shots are not written there: %s' % [(f['file'], f['line']) for f in s2 + w2 + slot])
    edit[2] += '   // lint-allow: footage_slot_exceeds_source the result card holds'
    open(sj, 'w', encoding='utf-8').write('\n'.join(edit))
    r3 = lint_paths([scene], project=P)
    check(not pack(r3, 'footage_slot_exceeds_source') and len(pack(r3, 'window_never_visible')) == 1, 'a lint-allow comment on the shot\'s line waives its slot warning and nothing else')
    print('selftest  lint-allow, --strict / --strict=all, linked stylesheets, seq slots, unread files, gate row: checked')
    # 6a. the rows `text layout` and `contrast` read the report of their own run only. tools/audit_text.js exits 1 when it
    # stops before it has written anything (its browser driver is not installed) and also after a clean run that found
    # something, so the report an earlier run left in out/ has to be gone before the tool starts. A stand-in takes the
    # place of the tool's process here, so the audit needs neither node nor a browser.
    A = os.path.join(d, 'audit')
    os.makedirs(os.path.join(A, 'scenes')); os.makedirs(os.path.join(A, 'out'))
    ascene, left = os.path.join(A, 'scenes', 'film.html'), os.path.join(A, 'out', 'audit_text.json')
    open(ascene, 'w', encoding='utf-8').write(GOOD_SNIPPET)
    held = {'times': [0.5, 3.0], 'findings': [{'code': 'clipped_text', 'severity': 'error', 'selector': '#card', 't': 3.0, 'detail': 'clipped by 14 px'}]}
    real, at_start, text_rows = subprocess.run, [], {}

    def tool_exits_1(report):
        """subprocess.run with the text audit replaced: the tool exits 1 after it wrote `report` (None: it wrote nothing)."""
        def go(cmd, *a, **kw):
            if 'audit_text.js' not in [os.path.basename(str(c)) for c in cmd[:2]]:
                return real(cmd, *a, **kw)                           # any other process the lint starts
            at_start.append(os.path.exists(left))
            if report is not None:
                json.dump(report, open(cmd[cmd.index('--out') + 1], 'w', encoding='utf-8'))
            return subprocess.CompletedProcess(cmd, 1, '', '' if report else "Error: Cannot find module 'puppeteer'")
        return go
    try:
        for name, report in (('stopped', None), ('findings', held)):
            json.dump({'times': [0.5, 3.0, 9.5], 'findings': []}, open(left, 'w', encoding='utf-8'))      # what an earlier, clean run left
            subprocess.run = tool_exits_1(report)
            text_rows[name] = dict((n, (o, x)) for n, o, x in run({'qa': {}, 'scene_html': ascene, 'project': A}))
    finally:
        subprocess.run = real
    st, fd = text_rows['stopped'], text_rows['findings']
    check(not st['text layout'][0] and st['text layout'][1].startswith('audit failed: audit_text.js failed (1)') and st['contrast'] == (False, 'audit failed'),
          'a text audit that exits 1 and writes no report fails both rows, whatever report an earlier run left: %s' % (st,))
    check(at_start == [False, False], 'the report an earlier run left is removed before the text audit starts: %s' % at_start)
    check(not fd['text layout'][0] and fd['text layout'][1].startswith('1 held issue(s): clipped_text') and fd['contrast'][0] and fd['contrast'][1].endswith('at 2 samples'),
          'a text audit that exits 1 after it wrote its report is judged from that report: %s' % (fd,))
    print('selftest  text audit: a tool that exits 1 and writes no report fails both rows; the report of an earlier run is not read')
    # 6b. a 3D world and the worker count: a project rule, it reads film.json beside the scene's folder
    W3 = os.path.join(d, 'w3d')
    os.makedirs(os.path.join(W3, 'scenes'))
    wscene, wfilm = os.path.join(W3, 'scenes', 'film.html'), os.path.join(W3, 'film.json')
    world = "let W = null;\nfunction build() { W = WORLD3D.create($('#w3d')); }%s\n// WORLD3D.create( in a comment is not a world\nconst note = 'and neither is WORLD3D.create( in a string';"

    def w3(film, js=world % ''):
        open(wscene, 'w', encoding='utf-8').write(_fx_scene(js=js))
        if film is None:
            if os.path.exists(wfilm):
                os.remove(wfilm)
        else:
            json.dump(film, open(wfilm, 'w', encoding='utf-8'))
        return lint_paths([wscene], project=W3, with_libs=False)
    r3w, rdef = w3({'name': 'film', 'workers': 3}), w3({'name': 'film'})
    at = 1 + [i for i, ln in enumerate(open(wscene, encoding='utf-8').read().split('\n')) if 'W = WORLD3D.create(' in ln][0]
    check(len(pack(r3w, 'world_one_worker')) == 1 and pack(r3w)[0]['line'] == at and '"workers" is 3' in pack(r3w)[0]['message'] and r3w['ok']
          and len(pack(rdef, 'world_one_worker')) == 1 and 'has no "workers"' in pack(rdef)[0]['message'],
          'a scene that holds a 3D world warns, on the line of the call, when film.json renders with more than one worker (3 when the key is absent): %s' % [(f['line'], f['message']) for f in pack(r3w) + pack(rdef)])
    check(not pack(w3({'name': 'film', 'workers': 1})) and not pack(w3(None)) and not pack(w3({'name': 'film', 'workers': 3}, js='const quiet = 1;')),
          'one worker, a folder with no film.json, and a scene with no world do not warn')
    rw = w3({'name': 'film', 'workers': 3}, js=world % '   // lint-allow: world_one_worker the world is built on the first frame of its beat')
    check(not pack(rw) and any(f['code'] == 'world_one_worker' and f['severity'] == 'info' for f in rw['findings']), 'a film that builds its world inside its beat waives the warning on that line')
    print('selftest  3D world and workers: checked')
    # 7. the canary's seek-edge scenes are written the way the kit asks: no error, no v5.3 warning
    os.makedirs(os.path.join(d, 'edges', 'lib'))
    for stub in ('lib/motion.js', 'gsap.min.js'):
        open(os.path.join(d, 'edges', stub), 'w', encoding='utf-8').write('/* stand-in */\n')
    edges = seek_edge_scenes('gsap.min.js', 'lib/motion.js')
    for name, html in sorted(edges.items()):
        p = os.path.join(d, 'edges', name + '.html')
        open(p, 'w', encoding='utf-8').write(html)
        re_ = lint_paths([p], with_libs=False)
        check(re_['errorCount'] == 0 and not pack(re_), 'seek-edge scene %s: %s' % (name, [(f['code'], f['line']) for f in re_['findings'] if f['severity'] != 'info']))
    try:                                                     # the one scene gates/canary.py makes of them for its selftest (no browser here)
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import canary as CAN
        one, order = CAN.seek_edges_scene(edges)
    except (ImportError, AttributeError):
        one = None
    except ValueError as e:
        one = check(False, 'the combined seek-edge scene could not be built: %s' % e) and None
    if one:
        p = os.path.join(d, 'edges', 'all_in_one.html')
        open(p, 'w', encoding='utf-8').write(one)
        re_, ids = lint_paths([p], with_libs=False), re.findall(r'\bid="([^"]+)"', one)
        check(re_['errorCount'] == 0 and not pack(re_) and order == sorted(edges) and len(re.findall(r"(?m)^MOTION\.block\('edge_\d+'", one)) == len(edges) and len(ids) == len(set(ids)) == 3 * len(edges) + 1,
              'the combined seek-edge scene: every case in it under its own ids, lint clean: %s' % [(f['code'], f['line']) for f in re_['findings'] if f['severity'] != 'info'])
    print('selftest  seek-edge scenes for the canary: %d, lint clean%s' % (len(edges), '; combined into one scene by gates/canary.py' if one else ''))
    # 8. with gsap at hand: the timeline cases run under Node, and the mounted-tween pass agrees with the static one
    gs = find_gsap()
    if gs and shutil.which('node'):
        pok, lines = seek_proof(gs, verbose=False)
        check(pok, 'seek proof: ' + ' / '.join(l for l in lines if l.startswith('FAIL') or 'failed' in l))
        print('selftest  seek proof (node, %s): %s' % (lines[0], 'every case observed' if pok else 'FAIL'))
    else:
        print('selftest  seek proof: skipped (no gsap in node_modules here; python gates/lint_scene.py --seek-proof --gsap <gsap.js> runs it)')
    return ok


def main(argv):
    if '--selftest' in argv:
        return 0 if selftest() else 1
    opt = lambda name: argv[argv.index(name) + 1] if name in argv and argv.index(name) + 1 < len(argv) else None
    if '--rules' in argv:                                    # the v5.3 pack, one line a rule
        for code in sorted(PACK):
            print('  %-28s %s' % (code, PACK[code]))
        return 0
    if '--seek-proof' in argv:                               # the timeline cases under Node with gsap, no browser
        gs = find_gsap(opt('--project'), opt('--gsap'))
        if not gs:
            print('seek proof: gsap not found (npm install --prefix . gsap in the project, or --gsap <path to gsap/dist/gsap.js>)'); return 2
        pok, lines = seek_proof(gs)
        print('\n'.join(lines)); print('seek proof ' + ('PASS' if pok else 'FAIL'))
        return 0 if pok else 1
    if '--prove-dir' in argv:                                # renders three frames in a browser
        verdict, lines = prove_root_dir(opt('--project'), keep='--keep' in argv)
        print('\n'.join(lines)); print('root direction rule: ' + verdict)
        return 0 if verdict == 'proven' else 1 if verdict == 'not reproduced' else 2
    valued = [opt(n) for n in ('--project', '--profile', '--gsap')]
    args = [a for a in argv if not a.startswith('--') and a not in valued]
    opts = [a for a in argv if a.startswith('--')]
    project = opt('--project')
    profile = opt('--profile') or 'v3'
    if not args:
        print(__doc__.split('\n\n')[1]); return 2
    strict = 'all' if '--strict=all' in opts else '--strict' in opts
    rep = lint_paths(args, project=project, profile=profile, strict=strict)
    if '--tweens' in opts:                                   # the in-browser pass over every mounted tween
        found, note = tween_probe(args[0], project or os.path.dirname(os.path.dirname(os.path.abspath(args[0]))))
        rep['tweens'] = {'note': note, 'findings': [{'block': t, 'target': tg, 'code': c, 'message': m, 'hint': h} for t, tg, c, m, h in (found or [])]}
        if strict == 'all' and found:
            rep['ok'] = False
    if '--json' in opts:
        print(json.dumps(rep, indent=1))
    else:
        print_report(rep, verbose='--verbose' in opts)
        if 'tweens' in rep:
            for f in rep['tweens']['findings']:
                print('  WARNING %-34s block %s, %s  %s\n          -> %s' % (f['code'], f['block'], f['target'], f['message'], f['hint']))
            print('lint: mounted tweens: %s, %d warning(s)' % (rep['tweens']['note'], len(rep['tweens']['findings'])))
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main(sys.argv[1:]))
