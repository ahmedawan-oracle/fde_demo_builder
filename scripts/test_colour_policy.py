#!/usr/bin/env python3
"""Regression checks for the delivery colour policy (skills/demo-video-builder/scripts/film/tools/colour.py):
what the helper hands out, the renderer's copy of it, and that no video encode in the scripts goes round it.

    python scripts/test_colour_policy.py                 every check
    python scripts/test_colour_policy.py --list          the table of video encodes: wired, fixture, or still to wire (exit 0)
    python scripts/test_colour_policy.py --require-ffmpeg

Two checks fail until every encode site is wired to the helper, and their messages name each site that is left:
WiringTests.test_no_video_encode_goes_round_the_helper and WiringTests.test_renderer_copy_matches_the_policy.

What counts as a video encode: an ffmpeg argument list with `-c:v` / `-vcodec` and a codec that is not a stream copy or
a still-image codec, or with an output `-pix_fmt yuv4..p`, or a GIF palette pass. What counts as wired: the statement
takes its encoder arguments from the helper's enc(), and the function around it takes its filter from vf() or finish()
(for a GIF: its scaler from scale()). One more thing is flagged: an ffmpeg argument list that carries a matrix
conversion written out by hand (`out_color_matrix=`, a `colorspace=` filter, `setparams=` with colour fields) while its
encoder arguments arrive in a variable; it is wired when the function takes that conversion from head() or vf().
What the scan cannot see: an encode whose whole argument list is built in another function.
What is left alone, because it makes test material and never a delivery:
  - an encode inside a function named selftest* or with "fixture" in its name;
  - an encode inside a private helper (a name that starts with "_") that the file calls only from such functions,
    directly or through other private helpers of the same kind;
  - the repo tests;
  - the few encodes listed in FIXTURES, each with its reason.

One more rule, for the name of the helper. A module named `colour` can also be an installed package, or a file of that
name in a folder another script put in front of the module path. So a file takes the helper in one of two ways, and
WiringTests.test_the_helper_is_never_taken_from_another_folder holds every file to it:
  - by its path (importlib.util.spec_from_file_location on .../colour.py), or
  - by `import colour`, with the tools folder put at the front of sys.path directly before it: sys.path.insert(0, <the
    tools folder>) as the last change to sys.path before the import, in the same function as the import (at module
    level for an import at module level), written out or inside a function of the same file that is called there.
    `sys.path.append` and an insert behind the front change nothing at the front and are not counted.
In a file of tools/ the tools folder is the file's own folder; anywhere else the expression joins 'tools' to a folder.
"""
import ast
import functools
import importlib.util
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills/demo-video-builder/scripts'
FILM = SCRIPTS / 'film'
HELPER = FILM / 'tools/colour.py'
RENDERER = FILM / 'render_frames.js'

NOT_VIDEO = {'copy', 'png', 'mjpeg', 'bmp', 'rawvideo', 'ppm', 'pam', 'tiff', 'webp', 'gif', 'apng'}
ALIAS = r'(?<![\w.])(?:COL|col|colour|_COL|_col)\s*\.\s*'
JS_ALIAS = r'\bCOLOUR\s*\.\s*'
SH_HELPER = r'colour\.py\s+'
# encodes that are left alone and that the name and call rules do not cover: (path under the scripts folder, function) -> why
FIXTURES = {
    ('film/gates/shot_edges_gate.py', '_spinner_spans'): 'a cropped window for one measurement, removed after it is read; never delivered',
    ('film/tools/record_events.py', 'make_flash_video'): 'a synthetic flash clip, called from the selftest only',
}
FIXTURE_NAME = re.compile(r'^_?selftest|fixture')          # a function so named makes test material, never a delivery


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


COL = load('film_colour_policy', HELPER)


class Site:
    def __init__(self, rel, line, where, why, state, note=''):
        self.rel, self.line, self.where, self.why, self.state, self.note = rel, line, where, why, state, note

    def __str__(self):
        return '%s:%d (%s) %s%s' % (self.rel, self.line, self.where, self.why, (' - ' + self.note) if self.note else '')


def encode_reason(node):
    """Why an argument list is a video encode, or None. `node` is an ast.List or ast.Tuple."""
    elts = node.elts
    text = [e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else None for e in elts]
    for i, s in enumerate(text):
        if s in ('-c:v', '-vcodec', '-codec:v', '-c:v:0') and i + 1 < len(text) and text[i + 1] not in NOT_VIDEO and not (text[i + 1] or '').startswith('-'):
            return '%s %s' % (s, text[i + 1] or '<variable>')
        if s == '-pix_fmt' and i + 1 < len(text) and re.match(r'yuv4(20|22|44)p', text[i + 1] or '') and 'rawvideo' not in text and 'null' not in text:
            return '-pix_fmt %s' % text[i + 1]                   # the full-range yuvj formats are JPEG stills, not a video encode
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and re.search(r'palette(gen|use)', sub.value):
            return 'gif palette'
    return None


HAND_WRITTEN = re.compile(r'(?:in|out)_color_matrix=|colorspace=[a-z_]*=|setparams=[^,]*(?:colorspace|color_primaries|color_trc|range)=')


def conversion_reason(node):
    """Why an ffmpeg argument list carries a colour conversion written out by hand, or None. Such a list prepares frames
    for an encoder even when the encoder arguments themselves arrive in a variable."""
    elts = node.elts
    if not elts or not (isinstance(elts[0], ast.Constant) and elts[0].value == 'ffmpeg'):
        return None
    text = [e.value if isinstance(e, ast.Constant) and isinstance(e.value, str) else None for e in elts]
    last_input = max([i for i, s in enumerate(text) if s == '-i'] or [-1])
    if any(s == '-f' and text[i + 1] in ('rawvideo', 'null', 'image2pipe', 'framemd5', 'md5') for i, s in enumerate(text[:-1]) if i > last_input):
        return None                                              # frames read back for a measurement, not an encode
    for sub in ast.walk(node):
        if isinstance(sub, ast.Constant) and isinstance(sub.value, str) and HAND_WRITTEN.search(sub.value):
            return 'a colour conversion written by hand'
    return None


def _functions_around(node, parents):
    """The names of the functions around a node, innermost first, and the innermost function node."""
    chain, scope = [], None
    while node in parents:
        node = parents[node]
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            chain.append(node.name)
            scope = scope or node
    return chain, scope


def _only_from_fixtures(name, calls, seen=frozenset()):
    """True when every call of the private helper `name` in its file sits inside a selftest or fixture function, directly
    or through other private helpers of which the same is true. A helper nothing calls is not judged to be a fixture."""
    if not name.startswith('_') or name in seen or not calls.get(name):
        return False
    for chain in calls[name]:
        if any(FIXTURE_NAME.search(n) for n in chain):
            continue
        if not chain or not _only_from_fixtures(chain[0], calls, seen | {name}):
            return False
    return True


def python_sites(rel, source):
    """Every video encode in one Python source, as Site objects."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [Site(rel, exc.lineno or 0, '<module>', 'the file does not parse', 'open', str(exc))]
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    calls = {}                                                   # function name -> the function chains its calls sit in
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            called = node.func.id if isinstance(node.func, ast.Name) else (node.func.attr if isinstance(node.func, ast.Attribute) else None)
            if called:
                calls.setdefault(called, []).append(_functions_around(node, parents)[0])
    sites, seen = [], set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.List, ast.Tuple)):
            continue
        why = encode_reason(node) or conversion_reason(node)
        if not why:
            continue
        stmt = node
        while stmt in parents and not isinstance(stmt, ast.stmt):
            stmt = parents[stmt]
        if stmt.lineno in seen:
            continue
        seen.add(stmt.lineno)
        chain, scope = _functions_around(node, parents)
        where = '>'.join(reversed(chain)) or '<module>'
        stmt_src = ast.get_source_segment(source, stmt) or ''
        scope_src = (ast.get_source_segment(source, scope) or '') if scope else source
        if any(FIXTURE_NAME.search(n) for n in chain):
            sites.append(Site(rel, stmt.lineno, where, why, 'fixture', 'inside a selftest or a fixture maker'))
        elif re.match(r'^scripts/test_\w+\.py$', rel):
            sites.append(Site(rel, stmt.lineno, where, why, 'fixture', 'a repo test'))
        elif chain and (rel, chain[0]) in FIXTURES:
            sites.append(Site(rel, stmt.lineno, where, why, 'fixture', FIXTURES[(rel, chain[0])]))
        elif chain and _only_from_fixtures(chain[0], calls):
            sites.append(Site(rel, stmt.lineno, where, why, 'fixture', 'a private helper that only selftests call'))
        elif why == 'gif palette':
            wired = re.search(ALIAS + r'(scale|vf|head)\s*\(', scope_src)
            sites.append(Site(rel, stmt.lineno, where, why, 'wired' if wired else 'open', '' if wired else 'take the scaler call from colour.scale()'))
        elif why == 'a colour conversion written by hand':
            wired = re.search(ALIAS + r'(head|vf)\s*\(', scope_src)
            sites.append(Site(rel, stmt.lineno, where, why, 'wired' if wired else 'open', '' if wired else 'take the conversion from colour.head() or colour.vf()'))
        elif not re.search(ALIAS + r'enc\s*\(', stmt_src):
            sites.append(Site(rel, stmt.lineno, where, why, 'open', 'take the encoder arguments from colour.enc()'))
        elif not re.search(ALIAS + r'(vf|finish)\s*\(', scope_src):
            sites.append(Site(rel, stmt.lineno, where, why, 'open', 'enc() without vf() or finish(): the frames are not tagged'))
        else:
            sites.append(Site(rel, stmt.lineno, where, why, 'wired'))
    return sites


def text_sites(rel, source):
    """Every video encode in a JavaScript or shell source: a line with -c:v and a real codec. JavaScript comment lines
    are skipped; a shell comment that shows a command counts, because people copy it."""
    js = rel.endswith('.js')
    lines = source.splitlines()
    sites = []
    for i, line in enumerate(lines):
        if js and re.match(r'^\s*(//|/?\*)', line):
            continue
        codecs = [m.group(1) for m in re.finditer(r"""-(?:c:v|vcodec|codec:v)['"]?\s*,?\s*['"]?([A-Za-z0-9_]+)""", line) if m.group(1) not in NOT_VIDEO]
        if not codecs:
            continue
        window = '\n'.join(lines[max(0, i - 6):i + 7])
        if js:
            wired = re.search(JS_ALIAS + r'enc\b', window) and re.search(JS_ALIAS + r'(finish|vf)\b', source)
        else:
            wired = re.search(SH_HELPER + r'enc\b', line) and re.search(SH_HELPER + r'(finish|args)\b', source)
        sites.append(Site(rel, i + 1, 'line', '-c:v %s' % codecs[0], 'wired' if wired else 'open',
                          '' if wired else ('spread COLOUR.enc and end the filter with COLOUR.finish' if js else 'use $(python colour.py enc) and $(python colour.py finish)')))
    return sites


def source_files(suffixes):
    """(path under the scripts folder, text) of every source file the scans read; the helper itself is left out."""
    for base, prefix in ((SCRIPTS, ''), (ROOT / 'scripts', 'scripts/')):
        for path in sorted(base.rglob('*')):
            if not path.is_file() or path.suffix not in suffixes or '__pycache__' in path.parts or 'node_modules' in path.parts:
                continue
            if path == HELPER:
                continue                                         # the helper is where the arguments live
            yield prefix + path.relative_to(base).as_posix(), path.read_text(encoding='utf-8', errors='replace')


@functools.lru_cache(maxsize=None)
def all_sites():
    """Every video encode of the tree, read once for all the tests that ask (a tuple)."""
    out = []
    for rel, source in source_files(('.py', '.js', '.sh')):
        out += python_sites(rel, source) if rel.endswith('.py') else text_sites(rel, source)
    return tuple(out)


# ---------------------------------------------------------------- where the helper is taken from
def _is_sys_path(node):
    return isinstance(node, ast.Attribute) and node.attr == 'path' and isinstance(node.value, ast.Name) and node.value.id == 'sys'


def _own_nodes(scope):
    """Every node of a module or a function, without the bodies of the functions defined inside it: what runs when
    the module loads, or when the function is called."""
    stack = list(ast.iter_child_nodes(scope))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            stack.extend(ast.iter_child_nodes(node))


def _front_changes(scope, functions, seen=()):
    """What one scope does to the front of sys.path, in source order: (line, column, 'front' | 'other', the folder
    expression, the scope that expression is read in). 'front' is sys.path.insert(0, <folder>). A call of a function
    defined in the same file counts as the last thing that function does. An append, and an insert behind the front,
    leave the front as it is and are not listed."""
    out = []
    for node in _own_nodes(scope):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and _is_sys_path(node.func.value):
            index = node.args[0].value if node.func.attr == 'insert' and node.args and isinstance(node.args[0], ast.Constant) else None
            if node.func.attr == 'insert' and index == 0 and len(node.args) == 2:
                out.append((node.lineno, node.col_offset, 'front', node.args[1], scope))
            elif not (node.func.attr in ('append', 'extend') or (isinstance(index, int) and index > 0)):
                out.append((node.lineno, node.col_offset, 'other', None, scope))
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
            targets = node.targets if isinstance(node, (ast.Assign, ast.Delete)) else [node.target]
            if any(_is_sys_path(t) or (isinstance(t, ast.Subscript) and _is_sys_path(t.value)) for t in targets):
                out.append((node.lineno, node.col_offset, 'other', None, scope))
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in functions and node.func.id not in seen:
            inner = _front_changes(functions[node.func.id], functions, seen + (node.func.id,))
            if inner:
                out.append((node.lineno, node.col_offset) + inner[-1][2:])
    return sorted(out, key=lambda change: change[:2])


def _set_to(name, scope, module, line):
    """The value a plain name was last given before `line` in its own function, or the one it is given at module level."""
    for where in ([scope, module] if scope is not module else [module]):
        found = [n for n in _own_nodes(where) if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets)]
        if where is scope:
            found = [n for n in found if n.lineno <= line]
        if found:
            return max(found, key=lambda n: n.lineno).value
    return None


def _is_tools_folder(expr, rel, scope, module, depth=0):
    """Does the expression name the folder that holds colour.py? Anywhere, an expression that joins 'tools' to a folder.
    In a file of tools/, also the file's own folder: built from __file__ with no other folder name in it. A plain name is
    followed to the value it was set to."""
    texts = [n.value for n in ast.walk(expr) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    names = [n.id for n in ast.walk(expr) if isinstance(n, ast.Name)]
    if 'tools' in texts:
        return True
    if rel.startswith('film/tools/') and '__file__' in names and not texts:
        return True
    if isinstance(expr, ast.Name) and depth < 3:
        value = _set_to(expr.id, scope, module, expr.lineno)
        return value is not None and _is_tools_folder(value, rel, scope, module, depth + 1)
    return False


def _takes_colour(node):
    """True for a statement or a call that takes the module named colour off the module path."""
    if isinstance(node, ast.Import):
        return any(a.name == 'colour' or a.name.startswith('colour.') for a in node.names)
    if isinstance(node, ast.ImportFrom):
        return node.level == 0 and (node.module == 'colour' or (node.module or '').startswith('colour.'))
    if isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and node.args[0].value == 'colour':
        called = node.func.id if isinstance(node.func, ast.Name) else (node.func.attr if isinstance(node.func, ast.Attribute) else None)
        return called in ('import_module', '__import__')
    return False


def import_sites(rel, source):
    """Every place in one Python source that takes the colour helper, as Site objects: 'wired' for `import colour` with
    the tools folder put at the front of sys.path directly before it, 'path' for a file that loads colour.py by its
    path, 'open' for an import that another folder or an installed package could answer."""
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [Site(rel, exc.lineno or 0, '<module>', 'the file does not parse', 'open', str(exc))]
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    functions = {n.name: n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    sites = []
    for node in ast.walk(tree):
        if not _takes_colour(node):
            continue
        chain, scope = _functions_around(node, parents)
        scope = scope or tree
        where = '>'.join(reversed(chain)) or '<module>'
        before = [c for c in _front_changes(scope, functions) if c[:2] < (node.lineno, node.col_offset)]
        place = 'in this function' if scope is not tree else 'at module level'
        if not before:
            sites.append(Site(rel, node.lineno, where, 'import colour', 'open',
                              'nothing puts the tools folder at the front of sys.path before it %s' % place))
        elif before[-1][2] != 'front':
            sites.append(Site(rel, node.lineno, where, 'import colour', 'open',
                              'line %d changes sys.path after the tools folder was put in front' % before[-1][0]))
        elif not _is_tools_folder(before[-1][3], rel, before[-1][4], tree):
            sites.append(Site(rel, node.lineno, where, 'import colour', 'open',
                              'the folder put in front on line %d is not the tools folder' % before[-1][0]))
        else:
            sites.append(Site(rel, node.lineno, where, 'import colour', 'wired'))
    for scope in [tree] + list(functions.values()):              # a function (or the module level) that names colour.py and loads a file by its path
        own = list(_own_nodes(scope))
        loads = [n for n in own if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == 'spec_from_file_location']
        if loads and any(isinstance(n, ast.Constant) and isinstance(n.value, str) and re.search(r'(^|[\\/])colour\.py$', n.value) for n in own):
            chain = [scope.name] + _functions_around(scope, parents)[0] if scope is not tree else []
            sites.append(Site(rel, loads[0].lineno, '>'.join(reversed(chain)) or '<module>', 'colour.py by its path', 'path'))
    return sites


@functools.lru_cache(maxsize=None)
def all_import_sites():
    """Every place of the tree that takes the helper (a tuple). A file that never writes the word is not parsed."""
    out = []
    for rel, source in source_files(('.py',)):
        if 'colour' in source:
            out += import_sites(rel, source)
    return tuple(out)


class HelperTests(unittest.TestCase):
    def test_policy(self):
        self.assertEqual({k: COL.POLICY[k] for k in COL.FIELDS}, {'matrix': 'bt709', 'primaries': 'bt709', 'transfer': 'bt709', 'range': 'tv'})
        self.assertEqual(COL.POLICY['pix_fmt'], 'yuv420p')
        self.assertRegex(COL.POLICY_ID, r'^bt709-tv/\d+$')

    def test_encoder_arguments(self):
        args = COL.enc(4)
        self.assertEqual(args, ['-pix_fmt', 'yuv420p', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
                                '-color_range', 'tv', '-threads', '4'])
        self.assertTrue(1 <= COL.threads() <= 64)

    def test_every_chain_ends_in_format_and_tags(self):
        on = {'matrix': 'bt709', 'primaries': 'bt709', 'transfer': 'bt709', 'range': 'tv', 'pix_fmt': 'yuv420p'}
        sd = {'matrix': 'bt470bg', 'range': 'tv', 'pix_fmt': 'yuv420p'}
        for chain in (COL.vf('jpeg'), COL.vf('jpeg', 1920, 1080), COL.vf('rgb'), COL.vf('rgb', 1280, 720), COL.vf('video', tags=on),
                      COL.vf('video', 1280, 720, tags=on), COL.vf('video', tags=sd), COL.vf('video', tags={'pix_fmt': 'gbrp'})):
            with self.subTest(chain=chain):
                self.assertTrue(chain.endswith('format=yuv420p,' + COL.TAGS), chain)
                for part in chain.split(','):
                    if part.startswith('scale='):
                        self.assertIn('accurate_rnd', part)
                        self.assertIn('out_color_matrix=bt709', part)
                        self.assertIn('out_range=tv', part)

    def test_each_input_is_named(self):
        self.assertIn('ispace=bt470bg:irange=pc', COL.head('jpeg'))
        self.assertIn('in_range=pc', COL.head('rgb'))
        self.assertEqual(COL.head('video', tags={'matrix': 'bt709', 'range': 'tv', 'pix_fmt': 'yuv420p'}), 'format=yuv420p')
        self.assertIn('ispace=bt470bg:irange=tv', COL.head('video', tags={'pix_fmt': 'yuv420p'}))
        for bad in ({'matrix': 'bt2020nc', 'pix_fmt': 'yuv420p10le'}, {'transfer': 'smpte2084', 'pix_fmt': 'yuv420p10le'}):
            with self.subTest(tags=bad), self.assertRaises(ValueError):
                COL.head('video', tags=bad)
        with self.assertRaises(ValueError):
            COL.head('film')

    def test_check_names_what_differs(self):
        on = {'matrix': 'bt709', 'primaries': 'bt709', 'transfer': 'bt709', 'range': 'tv', 'height': 1080}
        self.assertEqual(COL.check(on), [])
        old = {'matrix': 'bt470bg', 'primaries': None, 'transfer': None, 'range': 'tv', 'height': 1080}
        self.assertEqual(COL.check(old), ['SD matrix (bt470bg) on a 1080-line picture', 'primaries not tagged', 'transfer not tagged'])
        self.assertEqual(COL.check(dict(on, range='pc')), ['range pc'])

    def test_copy_for_the_renderer_is_the_same_strings(self):
        twin = json.loads(COL.twin_js()[len('const COLOUR = '):-1])
        self.assertEqual(twin, COL.twin())
        chain = ','.join([twin['jpeg'], twin['scale'].replace('%W', '1920').replace('%H', '1080'), twin['finish']])
        self.assertEqual(chain, COL.vf('jpeg', 1920, 1080))
        self.assertEqual(twin['enc'] + ['-threads', str(twin['threads'])], COL.enc(COL.THREADS))


class ScannerTests(unittest.TestCase):
    """The scan itself, on small sources: what it must flag and what it must leave alone."""

    def states(self, source, rel='film/tools/sample.py'):
        return [(s.state, s.why) for s in python_sites(rel, source)]

    def test_a_bare_encode_is_flagged(self):
        src = "import subprocess\ndef render(a, out):\n    subprocess.run(['ffmpeg', '-i', a, '-c:v', 'libx264', '-crf', '17', '-pix_fmt', 'yuv420p', out])\n"
        self.assertEqual(self.states(src), [('open', '-c:v libx264')])

    def test_an_encode_with_no_codec_named_is_flagged(self):
        src = "def render(png, mp4):\n    run(['ffmpeg', '-loop', '1', '-i', png, '-t', '1', '-pix_fmt', 'yuv420p', mp4])\n"
        self.assertEqual(self.states(src), [('open', '-pix_fmt yuv420p')])

    def test_a_wired_encode_passes(self):
        src = ("def render(a, out):\n    vf = COL.vf('video', src=a)\n"
               "    run(['ffmpeg', '-i', a, '-vf', vf, '-c:v', 'libx264', '-crf', '17'] + COL.enc() + [out])\n")
        self.assertEqual(self.states(src), [('wired', '-c:v libx264')])

    def test_a_guarded_helper_call_passes(self):
        src = ("def stamp(src, dst):\n    col = _colour()\n    tail = col.finish() if col else 'format=yuv420p'\n"
               "    cmd = ['ffmpeg', '-i', src, '-vf', tail, '-c:v', 'libx264'] + (col.enc() if col else ['-pix_fmt', 'yuv420p']) + [dst]\n")
        self.assertEqual(self.states(src), [('wired', '-c:v libx264')])

    def test_encoder_arguments_without_the_tag_filter_are_flagged(self):
        src = "def render(a, out):\n    run(['ffmpeg', '-i', a, '-c:v', 'libx264'] + COL.enc() + [out])\n"
        self.assertEqual(self.states(src), [('open', '-c:v libx264')])

    def test_decodes_copies_and_stills_are_not_encodes(self):
        src = ("def read(f):\n    run(['ffmpeg', '-i', f, '-frames:v', '1', '-f', 'rawvideo', '-pix_fmt', 'yuv420p', '-'])\n"
               "    run(['ffmpeg', '-i', f, '-c:v', 'copy', '-c:a', 'aac', 'out.mp4'])\n"
               "    run(['ffmpeg', '-i', f, '-f', 'image2pipe', '-vcodec', 'png', '-'])\n"
               "    run(['ffmpeg', '-i', f, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'])\n"
               "    run(['ffmpeg', '-i', f, '-frames:v', '1', '-pix_fmt', 'yuvj444p', '-q:v', '2', 'poster.jpg'])\n"
               "    have = {e for e in ('libx264', 'aac')}\n")
        self.assertEqual(self.states(src), [])

    def test_fixtures_are_left_alone(self):
        src = "def selftest():\n    run(['ffmpeg', '-f', 'lavfi', '-i', 'color=c=black', '-c:v', 'libx264', 'f.mp4'])\n"
        self.assertEqual(self.states(src), [('fixture', '-c:v libx264')])
        src = "def make_fixture_video(path):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', path])\n"
        self.assertEqual(self.states(src), [('fixture', '-c:v libx264')])
        src = "def _spinner_spans(path):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', path])\n"
        self.assertEqual(self.states(src, 'film/gates/shot_edges_gate.py'), [('fixture', '-c:v libx264')])
        self.assertEqual(self.states(src, 'film/tools/sample.py'), [('open', '-c:v libx264')])
        self.assertEqual(self.states(src, 'scripts/test_sample.py'), [('fixture', '-c:v libx264')])

    def test_a_private_helper_that_only_selftests_call_is_a_fixture(self):
        helper = "def _film(path):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', path])\n"
        self.assertEqual(self.states(helper + "def selftest():\n    _film('a.mp4')\n"), [('fixture', '-c:v libx264')])
        chained = "def _encode(path):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', path])\ndef _film(path):\n    return _encode(path)\ndef selftest():\n    _film('a.mp4')\n"
        self.assertEqual(self.states(chained), [('fixture', '-c:v libx264')])
        self.assertEqual(self.states(helper), [('open', '-c:v libx264')], 'a helper nothing calls is not a fixture')
        self.assertEqual(self.states(helper + "def selftest():\n    _film('a.mp4')\ndef build(out):\n    _film(out)\n"), [('open', '-c:v libx264')],
                         'a helper that delivery code calls too is not a fixture')
        self.assertEqual(self.states(helper + "_film('a.mp4')\n"), [('open', '-c:v libx264')], 'a call at module level is not a selftest')
        public = "def film(path):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', path])\ndef selftest():\n    film('a.mp4')\n"
        self.assertEqual(self.states(public), [('open', '-c:v libx264')], 'a public function is judged by its name or the table, not by its callers')
        loop = "def _a(p):\n    run(['ffmpeg', '-i', '-', '-c:v', 'libx264', p]); _b(p)\ndef _b(p):\n    _a(p)\n"
        self.assertEqual(self.states(loop), [('open', '-c:v libx264')], 'two helpers that only call each other are not fixtures')

    def test_a_gif_needs_the_helper_scaler(self):
        bare = "def gif(f, pal):\n    chain = 'fps=15,scale=960:-2:flags=lanczos'\n    run(['ffmpeg', '-i', f, '-filter_complex', chain + ',palettegen', pal])\n"
        wired = "def gif(f, pal):\n    chain = 'fps=15,' + COL.scale(960, -2)\n    run(['ffmpeg', '-i', f, '-filter_complex', chain + ',palettegen', pal])\n"
        self.assertEqual(self.states(bare), [('open', 'gif palette')])
        self.assertEqual(self.states(wired), [('wired', 'gif palette')])

    def test_a_conversion_written_by_hand_is_flagged(self):
        chain = "'scale=in_range=pc:out_color_matrix=bt709:out_range=tv,format=yuv420p'"
        bare = "def encoder(out, args):\n    cmd = ['ffmpeg', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-i', '-', '-vf', %s] + args + [out]\n" % chain
        self.assertEqual(self.states(bare), [('open', 'a colour conversion written by hand')])
        wired = ("def encoder(out, args):\n    cmd = ['ffmpeg', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-i', '-', '-vf', COL.head('rgb') if COL else %s] + args + [out]\n" % chain)
        self.assertEqual(self.states(wired), [('wired', 'a colour conversion written by hand')])
        tagged = "def encoder(out, args):\n    cmd = ['ffmpeg', '-i', '-', '-vf', 'fps=30,setparams=colorspace=bt709:range=tv'] + args + [out]\n"
        self.assertEqual(self.states(tagged), [('open', 'a colour conversion written by hand')])
        decode = "def read(f):\n    run(['ffmpeg', '-i', f, '-vf', 'scale=in_color_matrix=bt709:in_range=tv,format=rgb24', '-f', 'rawvideo', '-'])\n"
        self.assertEqual(self.states(decode), [], 'frames read back for a measurement are not an encode')
        pieces = "def chain():\n    return ['scale=in_range=pc:out_color_matrix=bt709', 'format=yuv420p']\n"
        self.assertEqual(self.states(pieces), [], 'a list of filter pieces is not an ffmpeg call')
        fixture = "def selftest():\n    run(['ffmpeg', '-i', '-', '-vf', 'setparams=colorspace=bt470bg', 'f.mkv'])\n"
        self.assertEqual(self.states(fixture), [('fixture', 'a colour conversion written by hand')])

    def test_javascript_and_shell(self):
        js = "const a = spawn('ffmpeg', ['-i', '-', '-c:v', 'libx264', '-pix_fmt', 'yuv420p', out]);\n// a comment about -c:v libx264\n"
        self.assertEqual([(s.state, s.line) for s in text_sites('film/x.js', js)], [('open', 1)])
        js = ("const a = spawn('ffmpeg', ['-i', '-', '-vf', [COLOUR.jpeg, COLOUR.finish].join(','),\n"
              "  '-c:v', 'libx264', ...COLOUR.enc, '-threads', T, out]);\nconst b = ['-c:v', 'copy'];\n")
        self.assertEqual([(s.state, s.line) for s in text_sites('film/x.js', js)], [('wired', 2)])
        sh = 'ffmpeg -i a.mp4 -c:v libx264 -crf 20 -pix_fmt yuv420p out.mp4\n#   ffmpeg -i b.mp4 -c:v libx264 out2.mp4\nffmpeg -i a -c:v copy b\n'
        self.assertEqual([(s.state, s.line) for s in text_sites('x.sh', sh)], [('open', 1), ('open', 2)])
        sh = 'ffmpeg -i a.mp4 -vf "$(python colour.py finish)" -c:v libx264 -crf 20 $(python colour.py enc) out.mp4\n'
        self.assertEqual([(s.state, s.line) for s in text_sites('x.sh', sh)], [('wired', 1)])


class ImportScannerTests(unittest.TestCase):
    """The scan of where the helper is taken from, on small sources."""

    HERE = "import os, sys\nHERE = os.path.dirname(os.path.abspath(__file__))\n"

    def states(self, source, rel='film/tools/sample.py'):
        return [(s.state, s.line) for s in import_sites(rel, source)]

    def test_a_bare_import_is_flagged(self):
        self.assertEqual(self.states("import colour as COL\n"), [('open', 1)])
        self.assertEqual(self.states("def f():\n    from colour import enc\n    return enc()\n"), [('open', 2)])
        self.assertEqual(self.states("import importlib\ndef f():\n    return importlib.import_module('colour')\n"), [('open', 3)])
        self.assertEqual(self.states("COL = __import__('colour')\n"), [('open', 1)])
        self.assertEqual(self.states("import colours\nfrom . import colour\nimport colour_gate\ncolour = 1\n"), [])

    def test_the_tools_folder_in_front_passes(self):
        guarded = self.HERE + "if sys.path[:1] != [HERE]:\n    sys.path.insert(0, HERE)\nimport colour as COL\n"
        self.assertEqual(self.states(guarded), [('wired', 5)])
        plain = "import os, sys\nsys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\nimport colour as COL\n"
        self.assertEqual(self.states(plain), [('wired', 3)])
        between = self.HERE + "sys.path.insert(0, HERE)\nimport review_sheets as RS\ntry:\n    import colour as COL\nexcept ImportError:\n    COL = None\n"
        self.assertEqual(self.states(between), [('wired', 6)])
        inside = self.HERE + ("def _colour():\n    try:\n        if sys.path[:1] != [HERE]:\n            sys.path.insert(0, HERE)\n"
                              "        return importlib.import_module('colour')\n    except ImportError:\n        return None\n")
        self.assertEqual(self.states(inside), [('wired', 7)])

    def test_the_own_folder_is_the_tools_folder_only_in_tools(self):
        own = self.HERE + "sys.path.insert(0, HERE)\nimport colour as COL\n"
        self.assertEqual(self.states(own, 'film/tools/sample.py'), [('wired', 4)])
        self.assertEqual(self.states(own, 'film/gates/sample_gate.py'), [('open', 4)])
        joined = self.HERE + "sys.path.insert(0, os.path.join(os.path.dirname(HERE), 'tools'))\nimport colour as COL\n"
        self.assertEqual(self.states(joined, 'film/gates/sample_gate.py'), [('wired', 4)])
        named = self.HERE + "def read(path):\n    _tools = os.path.join(os.path.dirname(HERE), 'tools')\n    if sys.path[:1] != [_tools]: sys.path.insert(0, _tools)\n    import colour as COL\n    return COL\n"
        self.assertEqual(self.states(named, 'film/gates/sample_gate.py'), [('wired', 6)])
        other = self.HERE + "sys.path.insert(0, os.path.join(HERE, 'audio'))\nimport colour as COL\n"
        self.assertEqual(self.states(other, 'film/sample.py'), [('open', 4)])

    def test_an_import_inside_a_function_needs_the_folder_put_in_front_there(self):
        late = self.HERE + "sys.path.insert(0, HERE)\ndef render():\n    import colour as COL\n    return COL\n"
        self.assertEqual(self.states(late), [('open', 5)], 'another script may have put a folder in front since the module loaded')
        helper = self.HERE + "def _tools_first():\n    if sys.path[:1] != [HERE]:\n        sys.path.insert(0, HERE)\ndef render():\n    _tools_first()\n    import colour as COL\n    return COL\n"
        self.assertEqual(self.states(helper), [('wired', 8)], 'a function of the same file that puts the folder in front counts where it is called')

    def test_a_later_change_to_the_front_is_flagged(self):
        moved = self.HERE + "sys.path.insert(0, HERE)\nsys.path.insert(0, os.path.dirname(HERE))\nimport colour as COL\n"
        self.assertEqual(self.states(moved), [('open', 5)])
        removed = self.HERE + "sys.path.insert(0, HERE)\nsys.path.remove(HERE)\nimport colour as COL\n"
        self.assertEqual(self.states(removed), [('open', 5)])
        behind = self.HERE + "sys.path.insert(0, HERE)\nsys.path.append(os.path.dirname(HERE))\nsys.path.insert(1, 'gates')\nimport colour as COL\n"
        self.assertEqual(self.states(behind), [('wired', 6)], 'an append and an insert behind the front leave the front alone')

    def test_a_file_that_loads_the_helper_by_its_path_is_listed(self):
        src = ("import importlib.util, os\ndef colour_tool(here):\n    path = os.path.join(here, 'tools', 'colour.py')\n"
               "    spec = importlib.util.spec_from_file_location('film_colour_policy', path)\n    return spec\n")
        self.assertEqual([(s.state, s.where) for s in import_sites('film/gates/sample_gate.py', src)], [('path', 'colour_tool')])


class WiringTests(unittest.TestCase):
    def test_the_helper_is_never_taken_from_another_folder(self):
        sites = all_import_sites()
        left = [s for s in sites if s.state == 'open']
        message = ('%d of %d places take the module named colour without the tools folder at the front of sys.path directly before them '
                   '(%d do it right, %d files load colour.py by its path):\n  %s'
                   % (len(left), sum(s.state != 'path' for s in sites), sum(s.state == 'wired' for s in sites), sum(s.state == 'path' for s in sites),
                      '\n  '.join(str(s) for s in left)))
        self.assertEqual(len(left), 0, message)
        self.assertGreaterEqual(sum(s.state == 'wired' for s in sites), 1, 'the scan found no import of the helper at all: it no longer reads the tree')

    def test_fixture_table_is_current(self):
        found = {(s.rel, s.where.split('>')[-1]) for s in all_sites() if s.state == 'fixture'}
        stale = sorted(k for k in FIXTURES if k not in found)
        self.assertEqual(stale, [], 'FIXTURES lists encodes that are no longer there; remove the entries')

    def test_no_video_encode_goes_round_the_helper(self):
        sites = all_sites()
        left = [s for s in sites if s.state == 'open']
        message = ('%d of %d video encodes do not take their arguments from tools/colour.py yet (%d wired, %d fixtures left alone):\n  %s'
                   % (len(left), len(sites), sum(s.state == 'wired' for s in sites), sum(s.state == 'fixture' for s in sites), '\n  '.join(str(s) for s in left)))
        self.assertEqual(len(left), 0, message)

    def test_renderer_copy_matches_the_policy(self):
        source = RENDERER.read_text(encoding='utf-8', errors='replace')
        m = re.search(r'const COLOUR = (\{.*?\});', source)
        self.assertIsNotNone(m, 'render_frames.js carries no copy of the colour policy yet: paste the line `python tools/colour.py twin` prints '
                                'and build the first encode from it')
        self.assertEqual(json.loads(m.group(1)), COL.twin(), 'render_frames.js and tools/colour.py disagree: paste the line `python tools/colour.py twin` prints')
        for piece in ('COLOUR.jpeg', 'COLOUR.scale', 'COLOUR.finish', 'COLOUR.enc', "'-threads'", 'FILM_ENCODE_THREADS', 'COLOUR.policy'):
            self.assertIn(piece, source, 'render_frames.js does not use %s' % piece)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'FFmpeg tools not installed')
class LiveTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_helper_encode_reads_as_the_policy(self):
        jpg, png = COL.chart_frames(str(self.root / 'chart'), 1280, 720, 6)
        film = COL.encode_frames(jpg, 'mjpeg', COL.vf('jpeg', 1280, 720), str(self.root / 'film.mp4'), preset='veryfast')
        tags = COL.probe(film)
        self.assertEqual(COL.check(tags), [], COL.describe(tags))
        measured = COL.measure_chart(film, 0.1)
        self.assertTrue(COL.judge_chart(measured)[0], COL.judge_chart(measured)[1])
        rgb = COL.encode_frames(png, 'png', COL.vf('rgb'), str(self.root / 'rgb.mp4'), preset='veryfast')
        self.assertEqual(COL.check(COL.probe(rgb)), [])

    def test_the_old_arguments_are_caught(self):
        jpg, _ = COL.chart_frames(str(self.root / 'chart'), 1280, 720, 6)
        chain, args = COL.legacy_526(1280, 720)
        film = COL.encode_frames(jpg, 'mjpeg', chain, str(self.root / 'old.mp4'), extra=args, preset='veryfast')
        findings = COL.check(COL.probe(film))
        self.assertTrue(findings and findings[0].startswith('SD matrix'), findings)
        measured = COL.measure_chart(film, 0.1)
        self.assertFalse(COL.judge_chart(measured)[0])
        self.assertGreater(measured['de_hd'], 10)


def list_sites():
    sites = all_sites()
    for state in ('open', 'wired', 'fixture'):
        rows = [s for s in sites if s.state == state]
        print('%s (%d)' % ({'open': 'still to wire', 'wired': 'wired to the helper', 'fixture': 'fixtures left alone'}[state], len(rows)))
        for s in rows:
            print('  ' + str(s))
    imports = all_import_sites()
    for state in ('open', 'wired', 'path'):
        rows = [s for s in imports if s.state == state]
        print('%s (%d)' % ({'open': 'the helper taken without the tools folder in front', 'wired': 'the helper imported with the tools folder in front',
                            'path': 'the helper loaded by its path'}[state], len(rows)))
        for s in rows:
            print('  ' + str(s))
    return 0


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--list' in sys.argv:
        raise SystemExit(list_sites())
    if '--require-ffmpeg' in sys.argv:
        sys.argv.remove('--require-ffmpeg')
        if not shutil.which('ffmpeg') or not shutil.which('ffprobe'):
            raise SystemExit('FFmpeg and ffprobe are required; refusing to skip the live encode tests.')
    unittest.main()
