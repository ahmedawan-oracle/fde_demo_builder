#!/usr/bin/env python3
"""Every offline check of the repository, through one runner.

    python scripts/run_all_checks.py                 every check, one at a time
    python scripts/run_all_checks.py --fast          without the checks marked slow and the ones that start Chrome
    python scripts/run_all_checks.py --only export   the checks whose name holds the text (the flag may be repeated)
    python scripts/run_all_checks.py --list          the checks, their marks and their measured times; runs nothing
    python scripts/run_all_checks.py --json FILE     also writes the results to FILE
    python scripts/run_all_checks.py --timeout 900   seconds a check may take before it is stopped (default 600)
    python scripts/run_all_checks.py --selftest      this runner on small fixtures in a temporary folder

WHAT IT RUNS. Nothing is listed by hand except the few second forms in EXTRA:
  - four checks of its own: every Python file compiles, every JavaScript file parses (node --check), every JSON
    file of the plugin parses, and no text file holds an invisible or a control character (see below);
  - the repository checks: scripts/validate_*.py, scripts/validate_*.sh and scripts/test_*.py;
  - every Python file under skills/demo-video-builder/scripts/ that answers --selftest (the flag stands in its
    source as a quoted string), as `python <file> --selftest`, from scripts/film/ for a file of the film kit;
  - every JavaScript file there that answers --selftest, as `node <file> --selftest`.
A new module with a selftest is found on the next run. EXTRA holds the selftests that have a second form (the part
that needs no browser, the part that needs one, the short part of a long one), CHROME the checks that start a
browser, NODE_PACKAGE the checks that need a node package, FAST_ALWAYS the checks that --fast never leaves out,
MEASURED the seconds each check took when it was last timed.

INVISIBLE AND CONTROL CHARACTERS. A text file of the repository holds no control character other than tab, line
feed and carriage return, no character of no width, no formatting mark and no space other than the ordinary one:
INVISIBLE lists the code points. A tool that turns a typed escape into the character itself leaves such a character
where no review can find it, and a backspace where a word boundary was meant changes what the code does. The files
read are the ones git tracks and the untracked ones it does not ignore; a file that is not UTF-8 text, or that has
the suffix of a picture, a sound, a film, a font or a colour table, is passed over. A byte order mark may open a
file that had one at the last commit and stands nowhere else. Each hit is printed with its file, line, column and
code point. The character is then written as an escape, or built from its number, so that it can be read; one that
a file held on purpose at the last release is listed in ALLOWED with the reason.
    python scripts/run_all_checks.py --only invisible     this check alone

WHAT IT PRINTS. One line a check: PASS, FAIL or SKIP, the seconds, the name, and in brackets the reason for a skip
or a failure, or what a passing check left out (`partly run`). A failed check is followed by the end of its output.
Then the totals. Exit 0 when nothing failed, 1 when a check failed or ran out of time, 2 for a wrong command line.

WHAT IS SKIPPED, never failed, because this machine does not have it:
  - a JavaScript check without node, a shell check without bash;
  - a check that stops on a Python package or a node package that is not installed (numpy, Pillow, scipy; three,
    gsap, puppeteer), that runs ffmpeg, ffprobe or node when that program is not on the PATH, or that asks ffmpeg
    for a filter this build of it does not have;
  - a check that starts Chrome when puppeteer cannot be found, and the seek proof of the scene lint when gsap
    cannot be found;
  - a test file in which every test skipped itself;
  - the check of the characters where git cannot list the files (git is not on the PATH, the folder is not a git
    work tree, or git refuses to read it).
The reason is read from the end of the output of the failed check, so a failure for any other cause stays a failure.
The Python checks need no node_modules. Node packages are looked for in NODE_PATH and in a node_modules folder
beside the scripts or above them, so the fuller run is, for example:
    NODE_PATH=<a film project>/node_modules python scripts/run_all_checks.py
--fast leaves out every check that took more than 60 s when it was measured and every check that starts Chrome. A
check named in FAST_ALWAYS runs in the short run whatever its time (mark `always` in --list).

WHAT IT LEAVES BEHIND. Nothing: every check gets a temporary folder of its own (TEMP, TMP and TMPDIR point at it)
that is removed when the check ends, and runs with PYTHONDONTWRITEBYTECODE=1.

THE TIMES. MEASURED holds the seconds each check took when it was last timed; --list prints them, --fast reads
them, and a check is allowed three times its measured time (or --timeout, when that is more) before it is stopped.
To refresh the table, run with `--json FILE` and copy the seconds of each check from the file. The times come from
one laptop and say which checks are long, nothing more.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO_CHECKS = ROOT / "scripts"
SCRIPTS = ROOT / "skills" / "demo-video-builder" / "scripts"
FILM = SCRIPTS / "film"
ANSWERS_SELFTEST = re.compile(r"""['"]--selftest['"]""")
SLOW_OVER = 60.0                    # a check measured above this many seconds is slow: --fast leaves it out
TIMEOUT = 600.0                     # seconds a check may take; a check measured above a third of this gets three times its time
OWN_SELFTEST = "scripts/run_all_checks.py --selftest"
NO_INVISIBLE = "repo: no invisible or control character in a text file"

# A second form of a selftest that discovery already found: (the file, its arguments[, the name of the check]).
EXTRA = (
    ("film/gates/snapshot.py", ("--selftest", "--pairs")),          # the part of the snapshot selftest that needs no browser
    ("film/gates/canary.py", ("--selftest", "--standin")),          # the rows on a probe that crashes, with stand-in probes: no browser
    ("film/gates/leak_gate.py", ("--selftest", "--no-ocr")),        # the detectors as on a machine with no text engine
    ("film/gates/overflow_gate.py", ("--selftest", "--chrome")),    # the same fixtures measured in a browser
    ("film/tools/studio.py", ("--selftest", "--with-tap")),         # one still through the real renderer
    ("film/tools/export.py", ("--selftest-honesty",)),              # the rows of the export selftest that need no film: DELIVERY.md, what a share pack never carries, its qa.json, --project
    ("film/gates/lint_scene.py", ("lib/title3d.js", "lib/reel.js", "lib/blocks.js", "lib/world3d.js", "lib/filmback.js", "lib/charts.js", "--strict=all"),
     "film/gates/lint_scene.py --strict=all (six libs)"),           # the libs that must lint clean with every warning switched on
    ("film/gates/lint_scene.py", ("--seek-proof",)),                # the timeline rules proven under node with gsap, no browser
)
# The checks that cannot run without a node package: each is skipped where the package is not found. (The lint
# selftest runs the same proof when gsap is in reach and passes without it otherwise; as a check of its own, the
# proof shows in the list as run or as skipped.)
NODE_PACKAGE = {
    "film/gates/lint_scene.py --seek-proof": "gsap",
}
# The checks that start Chrome through puppeteer.
CHROME = {
    "film/gates/_receipts.py --selftest",
    "film/gates/canary.py --selftest",
    "film/gates/snapshot.py --selftest",
    "film/gates/overflow_gate.py --selftest --chrome",
    "film/tools/studio.py --selftest --with-tap",
}
# Seconds a check took when it was last timed (see THE TIMES in the docstring). Most are from one run of --fast on a
# quiet machine. The checks that --fast leaves out were timed apart from it: the export, cut-down and ingest selftests
# while other work ran on the machine, the five that start Chrome on 5.2.6, the seek proof with gsap in NODE_PATH.
# The colour policy test took 17 s at its quickest and 39 to 75 s while other work ran on the machine, which is why
# FAST_ALWAYS names it. A full run on a quiet machine puts all of them on one footing.
MEASURED = {
    "repo: every Python file compiles": 2.0,
    "repo: every JavaScript file parses": 5.0,
    "repo: every JSON file parses": 0.1,
    NO_INVISIBLE: 0.3,
    "scripts/run_all_checks.py --selftest": 8.0,
    "scripts/test_colour_policy.py": 17,
    "scripts/test_copy_list.py": 0.2,
    "scripts/test_film_compatibility.py": 26,
    "scripts/test_narration_lint.py": 3.5,
    "scripts/test_qa_runner.py": 32,
    "scripts/test_tts_providers.py": 0.6,
    "scripts/test_vo_generator.py": 20,
    "scripts/test_wording_readers.py": 0.6,
    "scripts/validate_dual_runtime.sh": 6.5,
    "scripts/validate_film_templates.py": 0.3,
    "film/audio/beat_grid.py --selftest": 2.1,
    "film/audio/carve_bed.py --selftest": 3.6,
    "film/audio/cues_check.py --selftest": 2.1,
    "film/audio/envelope.py --selftest": 3.7,
    "film/audio/fx_chain.py --selftest": 4.0,
    "film/audio/sfx_place.py --selftest": 3.8,
    "film/audio/sfx_synth.py --selftest": 2.9,
    "film/audio/sound_sheet.py --selftest": 14,
    "film/audio/voice_presets.py --selftest": 9.0,
    "film/check_cues.js --selftest": 1.0,
    "film/extract_clips.py --selftest": 0.8,
    "film/gates/_receipts.py --selftest": 38,
    "film/gates/annotate_gate.py --selftest": 1.7,
    "film/gates/audio_gate.py --selftest": 24,
    "film/gates/camera_policy_gate.py --selftest": 3.8,
    "film/gates/canary.py --selftest": 245,
    "film/gates/canary.py --selftest --standin": 1.0,
    "film/gates/chart_gate.py --selftest": 3.5,
    "film/gates/claims_gate.py --selftest": 1.7,
    "film/gates/colour_gate.py --selftest": 10,
    "film/gates/continuity_gate.py --selftest": 5.0,
    "film/gates/cutdown_gate.py --selftest": 1.6,
    "film/gates/edge_gate.py --selftest": 6.3,
    "film/gates/grade_gate.py --selftest": 27,
    "film/gates/highlight_gate.py --selftest": 6.2,
    "film/gates/hold_gate.py --selftest": 1.9,
    "film/gates/identity_gate.py --selftest": 3.7,
    "film/gates/labels_gate.py --selftest": 3.3,
    "film/gates/leak_gate.py --selftest": 13,
    "film/gates/leak_gate.py --selftest --no-ocr": 7.5,
    "film/gates/ledger_gate.py --selftest": 6.1,
    "film/gates/lint_scene.py --selftest": 11,
    "film/gates/lint_scene.py --seek-proof": 0.9,
    "film/gates/lint_scene.py --strict=all (six libs)": 1.9,
    "film/gates/look_gate.py --selftest": 1.4,
    "film/gates/motion_diag.py --selftest": 6.6,
    "film/gates/name_scan_gate.py --selftest": 18,
    "film/gates/narration_gate.py --selftest": 2.0,
    "film/gates/overflow_gate.py --selftest": 0.7,
    "film/gates/overflow_gate.py --selftest --chrome": 3,
    "film/gates/overlay_gate.py --selftest": 4.6,
    "film/gates/pair_gate.py --selftest": 1.6,
    "film/gates/poster_gate.py --selftest": 0.8,
    "film/gates/reveal_gate.py --selftest": 11,
    "film/gates/seam_gate.py --selftest": 4.0,
    "film/gates/sfx_gate.py --selftest": 8.8,
    "film/gates/shot_edges_gate.py --selftest": 15,
    "film/gates/skin_gate.py --selftest": 0.9,
    "film/gates/snapshot.py --selftest": 101,
    "film/gates/snapshot.py --selftest --pairs": 3.0,
    "film/gates/spec_gate.py --selftest": 1.3,
    "film/gates/text_gate.py --selftest": 0.7,
    "film/gates/variant_gate.py --selftest": 6.3,
    "film/gates/voice_gate.py --selftest": 8.3,
    "film/lib/annotate.js --selftest": 0.1,
    "film/lib/blocks.js --selftest": 0.2,
    "film/lib/camera.js --selftest": 0.2,
    "film/lib/captions.js --selftest": 2.4,
    "film/lib/charts.js --selftest": 0.3,
    "film/lib/compare.js --selftest": 0.1,
    "film/lib/depth.js --selftest": 0.2,
    "film/lib/filmback.js --selftest": 2.0,
    "film/lib/footage.js --selftest": 0.3,
    "film/lib/glass.js --selftest": 0.2,
    "film/lib/light.js --selftest": 0.2,
    "film/lib/overlays.js --selftest": 0.3,
    "film/lib/reel.js --selftest": 0.1,
    "film/lib/reveals.js --selftest": 0.2,
    "film/lib/seams.js --selftest": 0.3,
    "film/lib/stage.js --selftest": 0.1,
    "film/lib/vfx.js --selftest": 0.1,
    "film/lib/world3d.js --selftest": 0.2,
    "film/make_sample_recording.py --selftest": 1.3,
    "film/tools/blank_areas.py --selftest": 6.1,
    "film/tools/brand_kit.py --selftest": 1.4,
    "film/tools/brief.py --selftest": 0.4,
    "film/tools/budget.py --selftest": 0.7,
    "film/tools/camera_from_events.py --selftest": 0.7,
    "film/tools/captions_ass.py --selftest": 1.7,
    "film/tools/captions_srt.py --selftest": 0.3,
    "film/tools/chapters.py --selftest": 0.6,
    "film/tools/clean.py --selftest": 3.0,
    "film/tools/colour.py --selftest": 11,
    "film/tools/cursor_track.py --selftest": 17,
    "film/tools/cutdown.py --selftest": 105,
    "film/tools/cutlist.py --selftest": 3.7,
    "film/tools/deliver.py --selftest": 4.4,
    "film/tools/doctor.py --selftest": 0.7,
    "film/tools/export.py --selftest": 630,
    "film/tools/export.py --selftest-honesty": 1.3,
    "film/tools/fonts_localize.py --selftest": 0.5,
    "film/tools/grade.py --selftest": 12,
    "film/tools/idle_detect.py --selftest": 4.6,
    "film/tools/ingest.py --selftest": 89,
    "film/tools/lang_clock.py --selftest": 8.5,
    "film/tools/ledger.py --selftest": 17,
    "film/tools/lessons.py --selftest": 0.2,
    "film/tools/living_still.py --selftest": 11,
    "film/tools/mask_propose.py --selftest": 6.1,
    "film/tools/name_scrub.py --selftest": 18,
    "film/tools/people_check.py --selftest": 4.7,
    "film/tools/pilot.py --selftest": 4.1,
    "film/tools/poster.py --selftest": 11,
    "film/tools/prefs.py --selftest": 2.7,
    "film/tools/record_events.py --selftest": 0.6,
    "film/tools/ref_study.py --selftest": 0.7,
    "film/tools/release_check.py --selftest": 8.5,
    "film/tools/review_notes.py --selftest": 0.4,
    "film/tools/review_pack.py --selftest": 5.7,
    "film/tools/review_sheets.py --selftest": 10,
    "film/tools/revoice.py --selftest": 3.4,
    "film/tools/skin_apply.py --selftest": 0.7,
    "film/tools/span.py --selftest": 12,
    "film/tools/storyboard.py --selftest": 1.4,
    "film/tools/studio.py --selftest": 2.1,
    "film/tools/studio.py --selftest --with-tap": 41,
    "film/tools/takes.py --selftest": 0.6,
    "film/tools/timeline.py --selftest": 0.2,
    "film/tools/wording_sheet.py --selftest": 2.7,
    "narration_lint.py --selftest": 1.9,
}
PROGRAMS = ("ffmpeg", "ffprobe", "node")                            # a failed check that runs one of these where it is absent counts as skipped
# The checks that --fast runs whatever their measured time. Each holds a rule of the whole tree that no selftest
# repeats; the time of the second rises above the limit when other work runs on the machine.
FAST_ALWAYS = {
    NO_INVISIBLE,                                                   # no text file holds an invisible or a control character
    "scripts/test_colour_policy.py",                                # every video encode of the scripts goes through the colour policy
}

# The characters a text file may not hold (see INVISIBLE AND CONTROL CHARACTERS in the docstring): the first and the
# last code point of a run, and what it is. They stand here as numbers, never as the characters or as escapes of
# them: this file is read by its own check.
INVISIBLE = (
    (0x0000, 0x0008, "control character"), (0x000B, 0x000B, "vertical tab"), (0x000C, 0x000C, "form feed"),
    (0x000E, 0x001F, "control character"), (0x007F, 0x009F, "control character"), (0x00A0, 0x00A0, "no-break space"),
    (0x00AD, 0x00AD, "soft hyphen"), (0x061C, 0x061C, "direction mark"), (0x180E, 0x180E, "vowel separator"),
    (0x2000, 0x200A, "space of a set width"), (0x200B, 0x200B, "zero width space"), (0x200C, 0x200C, "zero width non-joiner"),
    (0x200D, 0x200D, "zero width joiner"), (0x200E, 0x200F, "direction mark"), (0x2028, 0x2029, "line or paragraph separator"),
    (0x202A, 0x202E, "direction control"), (0x202F, 0x202F, "narrow no-break space"), (0x205F, 0x205F, "mathematical space"),
    (0x2060, 0x2060, "word joiner"), (0x2061, 0x2064, "invisible operator"), (0x2066, 0x206F, "direction control"),
    (0x3000, 0x3000, "ideographic space"), (0xFEFF, 0xFEFF, "byte order mark"), (0xFFF9, 0xFFFB, "annotation mark"),
    (0xE0000, 0xE007F, "tag character"),
)
MARK = 0xFEFF                                                       # the byte order mark: it may open a file that had one at the last commit
NOT_TEXT = {"png", "jpg", "jpeg", "gif", "webp", "ico", "pdf", "mp3", "wav", "mp4", "mov", "webm", "woff", "woff2", "ttf", "otf", "cube"}
SHOWN = 200                                                         # the hits a failed run lists before it only counts them
# What a file may hold all the same: (the file, the code point, how many, why). Each was in the file at the last
# release and is there on purpose. A file that holds more than its number fails with every place listed; one that
# holds fewer passes, and the run says that the entry can be lowered or removed.
ALLOWED = (
    ("skills/demo-video-builder/scripts/film/lib/typo.js", 0x00A0, 4,
     "the space that a split by character keeps as an item of its own, the spaces beside the changing words of a word swap, "
     "and the space class of the scramble"),
    ("skills/demo-video-builder/scripts/film/lib/shaders.js", 0x200A, 1, "the hair space that letter-spaces the caption of a text card"),
)


class Check:
    """One check: a command with the folder it runs in, or a function of this file."""

    def __init__(self, name, kind, argv=(), cwd=ROOT, source=None, function=None, measured=None, chrome=None, always=None):
        self.name, self.kind, self.argv, self.cwd, self.source, self.function = name, kind, list(argv), Path(cwd), source, function
        self.measured = MEASURED.get(name) if measured is None else measured
        self.chrome = (name in CHROME) if chrome is None else chrome
        self.always = (name in FAST_ALWAYS) if always is None else always

    @property
    def slow(self):
        return self.measured is not None and self.measured > SLOW_OVER

    @property
    def left_out_by_fast(self):
        return self.chrome or (self.slow and not self.always)

    @property
    def marks(self):
        return (["slow"] if self.slow else []) + (["chrome"] if self.chrome else []) + (["always"] if self.always else [])

    @property
    def command(self):
        if self.kind == "builtin":
            return "(a function of scripts/run_all_checks.py)"
        return " ".join([self.kind] + self.argv)


# ---------------------------------------------------------------------------------------------- what is on this machine
def other_system(path):
    """True for the bash launchers Windows puts on the PATH (in System32 and in WindowsApps): each starts another
    system, where this folder has another path, or says that no such system is installed."""
    low = path.lower().replace("/", "\\")
    return "\\system32\\" in low or "\\windowsapps\\" in low


def find_bash():
    """bash, or None. On Windows a launcher of another system is passed over, and the bash beside a Git installation
    is taken in its place."""
    found = shutil.which("bash")
    if os.name != "nt":
        return found
    candidates = [found] if found else []
    git = shutil.which("git")
    if git:
        top = Path(git).resolve().parent.parent
        candidates += [str(top / "bin" / "bash.exe"), str(top / "usr" / "bin" / "bash.exe"), str(top.parent / "bin" / "bash.exe")]
    return next((c for c in candidates if os.path.isfile(c) and not other_system(c)), None)


def node_folders():
    """The folders that may hold node packages: NODE_PATH, then node_modules beside the scripts and above them."""
    found = [p for p in os.environ.get("NODE_PATH", "").split(os.pathsep) if p]
    for folder in (FILM, *FILM.parents):
        candidate = str(folder / "node_modules")
        if os.path.isdir(candidate) and candidate not in found:
            found.append(candidate)
    return found


def node_package(name, folders):
    """The folder of `folders` that holds the node package `name`, or None."""
    return next((f for f in folders if os.path.isfile(os.path.join(f, name, "package.json"))), None)


def machine():
    folders = node_folders()
    have = {"bash": find_bash(), "node_folders": folders, "puppeteer": node_package("puppeteer", folders), "three": node_package("three", folders)}
    have.update({program: shutil.which(program) for program in PROGRAMS})
    return have


def local_modules():
    """The module names the repository itself defines: a missing one is a defect, not an absent package."""
    return {p.stem for base in (SCRIPTS, REPO_CHECKS) for p in base.rglob("*.py") if "__pycache__" not in p.parts}


# ---------------------------------------------------------------------------------------------- the checks of this file
def source_files(suffix, *bases):
    for base in bases:
        for path in sorted(base.rglob("*" + suffix)):
            if path.is_file() and not {"__pycache__", "node_modules"} & set(path.parts):
                yield path


def compile_error(path):
    """Why a Python file does not compile under this interpreter, or None. The bytes are compiled, as the interpreter
    reads a file, so a byte order mark or a coding line is no error. Nothing is written."""
    try:
        compile(path.read_bytes(), str(path), "exec", dont_inherit=True)
    except (SyntaxError, ValueError) as error:
        return str(error)
    return None


def python_compiles(have):
    """Every Python file of the scripts compiles under this interpreter."""
    bad, count = [], 0
    for path in source_files(".py", SCRIPTS, REPO_CHECKS):
        count += 1
        error = compile_error(path)
        if error:
            bad.append("%s: %s" % (path.relative_to(ROOT).as_posix(), error))
    return ("FAIL", "%d of %d files do not compile" % (len(bad), count), "\n".join(bad)) if bad else ("pass", "%d files" % count, "")


def node_parses(have):
    """Every JavaScript file of the scripts parses (node --check)."""
    if not have["node"]:
        return "skip", "node is not on the PATH", ""
    bad, count = [], 0
    for path in source_files(".js", SCRIPTS):
        count += 1
        done = subprocess.run([have["node"], "--check", str(path)], stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode != 0:
            bad.append("%s: %s" % (path.relative_to(ROOT).as_posix(), (done.stderr or done.stdout).strip()[:400]))
    return ("FAIL", "%d of %d files do not parse" % (len(bad), count), "\n".join(bad)) if bad else ("pass", "%d files" % count, "")


def json_parses(have):
    """Every JSON file of the plugin parses: the two manifests folders and everything under skills/."""
    bad, count = [], 0
    for path in source_files(".json", ROOT / ".claude-plugin", ROOT / ".codex-plugin", ROOT / "skills"):
        count += 1
        try:
            json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, UnicodeDecodeError) as error:
            bad.append("%s: %s" % (path.relative_to(ROOT).as_posix(), error))
    return ("FAIL", "%d of %d files do not parse" % (len(bad), count), "\n".join(bad)) if bad else ("pass", "%d files" % count, "")


# ---------------------------------------------------------------------------------------------- invisible and control characters
def escape_of(code):
    """A code point as the escape that a string of Python, JavaScript or JSON takes for it. The backslash is built
    from its number, so that this file holds no escape of a character it looks for."""
    return chr(92) + ("u%04X" % code if code <= 0xFFFF else "U%08X" % code)


INVISIBLE_FINDER = re.compile("[%s]" % "".join("%s-%s" % (escape_of(first), escape_of(last)) for first, last, _ in INVISIBLE))
HOW_TO_SHOW = (
    "Each line above is file:line:column and the code point. A line ends at a line feed; both counts start at 1.",
    "Write the character so that it can be read: as the escape shown, inside a string of Python, JavaScript or JSON;",
    "as a character reference in HTML or Markdown (&#x200B; for U+200B); or built from its number (chr(0x200B) in",
    "Python, String.fromCodePoint(0x200B) in JavaScript). Where a tool turned a typed escape into the character, put",
    "the escape back. A byte order mark at the head of a file that had none at the last commit is taken out.",
    "A character that a file has to hold as it is goes into ALLOWED of scripts/run_all_checks.py, with the file,",
    "the code point, the number of places and the reason.",
)
GIT_ELSEWHERE = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_COMMON_DIR",
                 "GIT_NAMESPACE", "GIT_PREFIX", "GIT_IMPLICIT_WORK_TREE", "GIT_QUARANTINE_PATH")


def what_is(code):
    """What a code point of INVISIBLE is, or None for a code point the check does not look for."""
    return next((what for first, last, what in INVISIBLE if first <= code <= last), None)


def invisible_in(text, mark_allowed=False):
    """The invisible and control characters of `text` -> [(line, column, code point)], both counted from 1; a line
    ends at a line feed. A byte order mark that opens the text is passed over when `mark_allowed`."""
    found, line, counted = [], 1, 0
    for match in INVISIBLE_FINDER.finditer(text):
        at = match.start()
        if at == 0 and mark_allowed and ord(text[0]) == MARK:
            continue
        line, counted = line + text.count("\n", counted, at), at
        found.append((line, at - text.rfind("\n", 0, at), ord(text[at])))
    return found


def text_of(path):
    """The text of a file, or None for a file that is not text: a suffix of NOT_TEXT, or bytes that are not UTF-8."""
    if path.suffix[1:].lower() in NOT_TEXT:
        return None
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def git_environment(**more):
    """The environment of a git command of this file: without the variables that name the repository, the index or
    the object store git works on. git sets them for a hook, and a command of this file must work on the folder
    it is sent to and nowhere else."""
    return dict({key: value for key, value in os.environ.items() if key.upper() not in GIT_ELSEWHERE}, **more)


def git_says(root, *arguments, **environment):
    """What a git command prints for the folder `root`, as bytes, or None: git is not on the PATH, or it refused."""
    program = shutil.which("git")
    if not program:
        return None
    try:
        done = subprocess.run([program, "-C", str(root), *arguments], stdin=subprocess.DEVNULL, capture_output=True, env=git_environment(**environment))
    except OSError:
        return None
    return done.stdout if done.returncode == 0 else None


def tree_files(root):
    """The files under `root` that git tracks and the untracked ones it does not ignore, as paths from `root`, or
    None when git cannot list them."""
    listed = [git_says(root, "ls-files", "-z"), git_says(root, "ls-files", "-z", "--others", "--exclude-standard")]
    if None in listed:
        return None
    return sorted({name for name in b"".join(listed).decode("utf-8", errors="surrogateescape").split(chr(0)) if name})


def marked_at_last_commit(root, name):
    """True when the file opened with a byte order mark at the last commit."""
    blob = git_says(root, "cat-file", "blob", "HEAD:./" + name)
    return blob is not None and blob[:3] == chr(MARK).encode("utf-8")


def invisible_characters(root, allowed=ALLOWED):
    """The invisible and control characters in the text files of the work tree at `root`, without the ones `allowed`
    lets pass -> (the text files read, [(file, line, column, code point)], the entries of `allowed` that ask for
    more than the tree holds), or None when git cannot list the files."""
    names = tree_files(root)
    if names is None:
        return None
    read, found = 0, {}
    for name in names:
        path = Path(root, name)
        text = text_of(path) if path.is_file() else None
        if text is None:
            continue
        read += 1
        opens_with_mark = text[:1] == chr(MARK)                    # git is asked only about a file that opens with the mark
        hits = invisible_in(text, opens_with_mark and marked_at_last_commit(root, name))
        if hits:
            found[name] = hits
    lower = []
    for name, code, most, _ in allowed:
        held = sum(1 for hit in found.get(name, ()) if hit[2] == code)
        if held <= most:
            found[name] = [hit for hit in found.get(name, ()) if hit[2] != code]
            if held < most:
                lower.append("%s holds %d of U+%04X and ALLOWED lets %d pass" % (name, held, code, most))
    return read, [(name, *hit) for name in sorted(found) for hit in found[name]], lower


def no_invisible_characters(have, root=ROOT, allowed=ALLOWED):
    """No text file of the repository holds an invisible or a control character (tab, line feed and carriage return
    apart)."""
    result = invisible_characters(root, allowed)
    if result is None:
        return "skip", "git cannot list the files (git is not on the PATH, this folder is not a git work tree, or git refuses to read it)", ""
    read, hits, lower = result
    if not read:
        return "skip", "git lists no text file in this folder", ""
    if not hits:
        return "pass", "%d text files%s" % (read, "; an entry of ALLOWED can be lowered: " + "; ".join(lower) if lower else ""), ""
    rows = ["%s:%d:%d  U+%04X %s  (as an escape: %s)" % (name, line, column, code, what_is(code), escape_of(code)) for name, line, column, code in hits[:SHOWN]]
    if len(hits) > SHOWN:
        rows.append("... and %d more" % (len(hits) - SHOWN))
    held = {(name, code) for name, _, _, code in hits}
    rows += ["ALLOWED lets %d of U+%04X pass in %s, which holds more: every place is listed" % (most, code, name)
             for name, code, most, _ in allowed if (name, code) in held]
    return "FAIL", "%d invisible or control characters in %d files" % (len(hits), len({hit[0] for hit in hits})), "\n".join(rows + list(HOW_TO_SHOW))


# ---------------------------------------------------------------------------------------------- finding the checks
def discover():
    """Every check of the repository, in the order it runs: the four checks of this file and its own selftest, the
    validators and tests under scripts/, then the selftests by folder and file name."""
    checks = [
        Check("repo: every Python file compiles", "builtin", function=python_compiles),
        Check("repo: every JavaScript file parses", "builtin", function=node_parses),
        Check("repo: every JSON file parses", "builtin", function=json_parses),
        Check(NO_INVISIBLE, "builtin", function=no_invisible_characters),
        Check(OWN_SELFTEST, "python", ["scripts/run_all_checks.py", "--selftest"], ROOT, Path(__file__).resolve()),
    ]
    for path in sorted(REPO_CHECKS.iterdir()):
        rel = "scripts/" + path.name
        if re.fullmatch(r"(?:validate|test)_\w+\.py", path.name):
            checks.append(Check(rel, "python", [rel], ROOT, path))
        elif re.fullmatch(r"validate_\w+\.sh", path.name):
            checks.append(Check(rel, "bash", [rel], ROOT, path))
    extra = {}
    for entry in EXTRA:
        extra.setdefault(entry[0], []).append(entry)
    for path in sorted(list(source_files(".py", SCRIPTS)) + list(source_files(".js", SCRIPTS))):
        if not ANSWERS_SELFTEST.search(path.read_text(encoding="utf-8", errors="replace")):
            continue
        rel = path.relative_to(SCRIPTS).as_posix()
        cwd = FILM if FILM in path.parents else SCRIPTS
        local = path.relative_to(cwd).as_posix()
        kind = "python" if path.suffix == ".py" else "node"
        checks.append(Check(rel + " --selftest", kind, [local, "--selftest"], cwd, path))
        for entry in extra.pop(rel, []):
            checks.append(Check(entry[2] if len(entry) > 2 else rel + " " + " ".join(entry[1]), kind, [local, *entry[1]], cwd, path))
    for rel in extra:                                              # a second form of a file that is gone, or that no longer has a selftest
        checks.append(Check(rel + " (listed in EXTRA)", "builtin",
                            function=lambda have, rel=rel: ("FAIL", "EXTRA names %s, which discovery did not find" % rel, "")))
    return checks


# ---------------------------------------------------------------------------------------------- running one check
def stop(process):
    """End a check and everything it started."""
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            os.killpg(process.pid, signal.SIGKILL)
    except OSError:
        pass
    try:
        process.wait(timeout=30)
    except subprocess.TimeoutExpired:
        process.kill()


def held_back(check, have, fast):
    """Why a check does not run on this machine or in this run, or None."""
    if fast and check.slow and not check.always:
        return "slow: %d s when measured (run without --fast)" % check.measured
    if fast and check.chrome:
        return "starts Chrome (run without --fast, with puppeteer in NODE_PATH)"
    if check.kind == "node" and not have["node"]:
        return "node is not on the PATH"
    if check.kind == "bash" and not have["bash"]:
        return "bash is not on the PATH"
    if check.chrome and not (have["node"] and have["puppeteer"]):
        return "starts Chrome, and puppeteer was not found (NODE_PATH, or a node_modules folder above the scripts)"
    package = NODE_PACKAGE.get(check.name)
    if package and not (have["node"] and node_package(package, have["node_folders"])):
        return "needs the node package %s, which was not found (NODE_PATH, or a node_modules folder above the scripts)" % package
    return None


def absent(check, text, have, local):
    """Why a failed check counts as skipped: what it needs is not on this machine. None when it simply failed.
    Only the end of the output is read, where the error that stopped the check stands."""
    text = end_of(text)
    for name in re.findall(r"(?:ModuleNotFoundError|ImportError): No module named '([\w.]+)'", text):
        top = name.split(".")[0]
        if top in getattr(sys, "stdlib_module_names", ()) or top in local:
            continue
        try:
            installed = importlib.util.find_spec(top) is not None
        except (ImportError, ValueError):
            installed = False
        if not installed:
            return "the Python package %s is not installed" % top
    for name in re.findall(r"Cannot find (?:module|package) '([^']+)'", text):
        if not re.match(r"[./\\]|[A-Za-z]:|node:", name):
            package = "/".join(name.split("/")[:2 if name.startswith("@") else 1])
            return "the node package %s is not installed (NODE_PATH, or a node_modules folder above the scripts)" % package
    source = check.source.read_text(encoding="utf-8", errors="replace") if check.source and check.source.is_file() else ""
    for program in PROGRAMS:
        if not have[program] and re.search(r"""['"]%s['"]""" % program, source):
            return "it runs %s, which is not on the PATH" % program
    filters = re.findall(r"No such filter: '([^']+)'", text)       # an ffmpeg built without a library (subtitles need libass)
    if filters:
        return "the ffmpeg on this machine has no %s filter" % filters[0]
    return None


def partly_run(text):
    """What a passing check says it left out, or ''. Two shapes are read: a selftest that prints one JSON document
    with a list named "skipped", and a unittest run that reports skipped tests."""
    stripped = text.strip()
    for candidate in (stripped, stripped.splitlines()[-1] if stripped else ""):
        if candidate.startswith("{") and candidate.endswith("}"):
            try:
                doc = json.loads(candidate)
            except ValueError:
                continue
            if isinstance(doc, dict) and isinstance(doc.get("skipped"), list) and doc["skipped"]:
                return "partly run: %s" % " ".join(str(doc["skipped"][0]).split())[:160]
            break
    tests = re.search(r"(?m)^Ran (\d+) tests? in [^\n]*\n\s*\nOK \(skipped=(\d+)\)", text)
    if tests:
        return "partly run: %s of %s tests skipped themselves" % (tests.group(2), tests.group(1))
    return ""


def end_of(text, lines=40, width=300):
    return "\n".join(line[:width] for line in text.rstrip().splitlines()[-lines:])


def run_check(check, have, local, timeout, scratch, fast=False):
    """Run one check. -> {name, command, cwd, marks, status ('pass' | 'FAIL' | 'skip'), seconds, reason, note, tail}."""
    result = {"name": check.name, "command": check.command, "cwd": check.cwd.relative_to(ROOT).as_posix() if ROOT in (check.cwd, *check.cwd.parents) else str(check.cwd),
              "marks": check.marks, "status": "skip", "seconds": 0.0, "reason": held_back(check, have, fast) or "", "note": "", "tail": ""}
    if result["reason"]:
        return result
    start = time.monotonic()
    if check.kind == "builtin":
        status, detail, tail = check.function(have)
        result.update(status=status, seconds=round(time.monotonic() - start, 1), tail=tail)
        result["reason" if status != "pass" else "note"] = detail
        return result
    os.makedirs(scratch, exist_ok=True)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", TEMP=scratch, TMP=scratch, TMPDIR=scratch)
    if have["node_folders"]:
        env["NODE_PATH"] = os.pathsep.join(have["node_folders"])
    argv = [sys.executable if check.kind == "python" else have[check.kind]] + check.argv
    if check.kind == "bash":                                       # the script takes its interpreter from PYTHON and leaves the repository tests to this runner
        env.update(PYTHON=sys.executable, SKIP_REPO_TESTS="1", PATH=os.path.dirname(have["bash"]) + os.pathsep + env.get("PATH", ""))
    three = os.path.join(have["three"], "three", "build", "three.module.js") if have["three"] else ""
    if check.name == "film/lib/world3d.js --selftest" and os.path.isfile(three):
        argv += ["--three", three]                                 # with the flag, a three that does not load is a failure, not a part left out
    allowance = max(timeout, 3 * check.measured) if check.measured else timeout
    log = os.path.join(scratch, "check_output.log")
    timed_out, code = False, None
    try:
        with open(log, "wb") as out:
            process = subprocess.Popen(argv, cwd=str(check.cwd), env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                       **({} if os.name == "nt" else {"start_new_session": True}))
            try:
                code = process.wait(timeout=allowance)
            except subprocess.TimeoutExpired:
                timed_out = True
                stop(process)
            except KeyboardInterrupt:
                stop(process)
                raise
        text = Path(log).read_bytes().decode("utf-8", errors="replace")
    except OSError as error:
        text, code = "could not start: %s" % error, -1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    result["seconds"] = round(time.monotonic() - start, 1)
    if timed_out:
        result.update(status="FAIL", reason="no result after %d s: stopped" % allowance, tail=end_of(text))
    elif code == 0:
        note = partly_run(text)
        every = re.fullmatch(r"partly run: (\d+) of (\d+) tests skipped themselves", note)
        if every and every.group(1) == every.group(2):
            result.update(status="skip", reason="every test skipped itself: what it needs is not on this machine")
        else:
            result.update(status="pass", note=note)
    else:
        why = absent(check, text, have, local)
        if why:
            result.update(status="skip", reason=why)
        else:
            result.update(status="FAIL", reason="exit %s" % code, tail=end_of(text))
    return result


def line(result):
    said = result["reason"] or result["note"]
    seconds = "%7.1f s" % result["seconds"] if result["status"] != "skip" else " " * 9
    return "%-4s %s  %s%s" % (result["status"].upper(), seconds, result["name"], "  [%s]" % said if said else "")


# ---------------------------------------------------------------------------------------------- the command line
def listing(checks, fast):
    print("seconds  marks         check")
    for check in checks:
        left_out = fast and check.left_out_by_fast
        measured = "-" if check.measured is None else "%.1f" % check.measured if check.measured < 10 else "%d" % check.measured
        print("%7s  %-12s  %s%s" % (measured, " ".join(check.marks), check.name, "   (left out by --fast)" if left_out else ""))
    slow, chrome, always = sum(c.slow for c in checks), sum(c.chrome for c in checks), sum(c.always for c in checks)
    print("\n%d checks; %d are slow (over %d s when measured) and %d start Chrome: --fast leaves out %d.%s A dash: not measured."
          % (len(checks), slow, SLOW_OVER, chrome, sum(c.left_out_by_fast for c in checks),
             " --fast runs the %d marked always whatever the time." % always if always else ""))


def totals(results):
    status = [r["status"] for r in results]
    return {"checks": len(results), "passed": status.count("pass"), "partly_run": sum(r["status"] == "pass" and r["note"].startswith("partly run") for r in results),
            "failed": status.count("FAIL"), "skipped": status.count("skip"), "failed_names": [r["name"] for r in results if r["status"] == "FAIL"]}


def write_report(path, results, fast, only, seconds):
    doc = {"python": "%d.%d.%d" % sys.version_info[:3], "platform": sys.platform, "fast": bool(fast), "only": list(only), "seconds": round(seconds, 1),
           "summary": totals(results), "checks": results}
    Path(path).write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Every offline check of the repository, one at a time.",
                                     epilog="The top of scripts/run_all_checks.py says what is run, what is skipped and why.")
    parser.add_argument("--only", action="append", default=[], metavar="TEXT", help="run the checks whose name holds TEXT (may be repeated)")
    parser.add_argument("--list", action="store_true", help="print the checks, their marks and measured times; run nothing")
    parser.add_argument("--fast", action="store_true", help="leave out the slow checks and the ones that start Chrome")
    parser.add_argument("--json", metavar="FILE", help="also write the results to FILE")
    parser.add_argument("--timeout", type=float, default=TIMEOUT, metavar="SECONDS",
                        help="seconds a check may take (default %d; a slow check gets three times its measured time)" % TIMEOUT)
    parser.add_argument("--selftest", action="store_true", help="this runner on small fixtures in a temporary folder")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.timeout <= 0:
        parser.error("--timeout takes a number of seconds above 0")
    if args.json and not os.path.isdir(os.path.dirname(os.path.abspath(args.json))):
        parser.error("--json %s: the folder of that file does not exist" % args.json)   # said now, not after every check has run
    if args.selftest:
        return selftest()
    checks = discover()
    if args.only:
        checks = [c for c in checks if any(text.lower() in c.name.lower() for text in args.only)]
        if not checks:
            print("no check has %s in its name (--list shows the names)" % " or ".join(repr(t) for t in args.only))
            return 2
    if args.list:
        listing(checks, args.fast)
        return 0
    have, local = machine(), local_modules()
    scratch = tempfile.mkdtemp(prefix="checks_")
    results, started = [], time.monotonic()
    try:
        for number, check in enumerate(checks):
            result = run_check(check, have, local, args.timeout, os.path.join(scratch, "c%03d" % number), args.fast)
            results.append(result)
            print(line(result), flush=True)
            if result["status"] == "FAIL" and result["tail"]:
                print("\n".join("        | " + row for row in result["tail"].splitlines()), flush=True)
    except KeyboardInterrupt:
        print("\nstopped at the keyboard: %d of %d checks were run" % (len(results), len(checks)))
        return 1
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
        if args.json and results:
            try:
                write_report(args.json, results, args.fast, args.only, time.monotonic() - started)
            except OSError as error:                               # the results above still stand
                print("the report was not written to %s: %s" % (args.json, error))
    done = totals(results)
    print("\n%d checks in %d s: %d passed%s, %d failed, %d skipped" % (done["checks"], time.monotonic() - started, done["passed"],
                                                                      " (%d partly run)" % done["partly_run"] if done["partly_run"] else "", done["failed"], done["skipped"]))
    for name in done["failed_names"]:
        print("  FAILED  " + name)
    return 1 if done["failed"] else 0


# ---------------------------------------------------------------------------------------------- selftest
FIXTURES = {
    "fine.py": "print('fine')\n",
    "broken.py": "import sys\nprint('the reason is on this line')\nsys.exit(3)\n",
    "no_package.py": "import acme_package_that_is_not_installed\n",
    "no_local_module.py": "raise ModuleNotFoundError(\"No module named 'narration_lint'\")\n",
    "left_out.py": "import json\nprint(json.dumps({'ok': True, 'checks': 3, 'skipped': ['the part that needs a package was not run']}, indent=2))\n",
    "some_skipped.py": ("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
                        "    @unittest.skip('not here')\n    def test_b(self):\n        pass\nunittest.main()\n"),
    "all_skipped.py": "import unittest\n@unittest.skip('not here')\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\nunittest.main()\n",
    "never_ends.py": "import time\ntime.sleep(120)\n",
    "leaves_files.py": ("import os, sys, tempfile, helper\nopen(os.path.join(tempfile.gettempdir(), 'left_behind.txt'), 'w').write('x')\n"
                        "sys.exit(0 if os.path.samefile(tempfile.gettempdir(), os.environ['TMPDIR']) and os.environ['TEMP'] == os.environ['TMPDIR'] else 5)\n"),
    "helper.py": "VALUE = 1\n",
    "needs_program.py": "import sys\nprogram = ['ffmpeg', '-version']\nprint('the program was not found')\nsys.exit(1)\n",
    "fine.js": "console.log('fine');\n",
    "no_package.js": "require('acme-package-that-is-not-installed');\n",
    "mentioned.py": "# run it with: python mentioned.py --selftest\nprint('no selftest here')\n",
}


def remove_tree(path):
    """Remove a folder with everything in it, also the files that git writes read-only."""
    def writable(function, name, _):
        os.chmod(name, 0o700)
        function(name)

    try:
        shutil.rmtree(path, **({"onexc": writable} if sys.version_info >= (3, 12) else {"onerror": writable}))
    except OSError:
        pass


def fixture_tree(tree):
    """A small git work tree for the selftest: one commit, then the changes the check of the characters has to tell
    apart. -> True when git made it. Nothing is added or committed unless git says that its work tree is this
    folder. The commit is written with write-tree, commit-tree and update-ref, which ask for nothing but a name;
    every character the check looks for is built from its number."""
    lf, mark = "\n", chr(MARK)
    who = {"GIT_AUTHOR_NAME": "selftest", "GIT_AUTHOR_EMAIL": "selftest@example.invalid",
           "GIT_COMMITTER_NAME": "selftest", "GIT_COMMITTER_EMAIL": "selftest@example.invalid"}

    def put(name, content):
        (tree / name).parent.mkdir(parents=True, exist_ok=True)
        (tree / name).write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))

    def git(*arguments):
        said = git_says(tree, *arguments, **who)
        return None if said is None else said.decode("utf-8", errors="replace").strip()

    for name, content in ((".gitignore", "ignored/" + lf), ("kept_mark.txt", mark + "text" + lf), ("plain.txt", "plain" + lf),
                          ("gone.txt", "gone" + lf), ("picture.png", bytes(8))):
        put(name, content)
    top, store = (git("rev-parse", "--show-toplevel"), git("rev-parse", "--git-dir")) if git("init", "-q") is not None else (None, None)
    here = lambda path, folder: bool(path) and os.path.exists(os.path.join(tree, path)) and os.path.samefile(os.path.join(tree, path), folder)
    if not (here(top, tree) and here(store, tree / ".git")):       # git is at work in this folder, and in no repository around it
        return False
    if git("add", "-A") is None:
        return False
    written = git("write-tree")
    commit = git("commit-tree", written, "-m", "fixture") if written else None
    if not commit or git("update-ref", "HEAD", commit) is None:
        return False
    put("plain.txt", mark + "plain" + lf)                          # opens with a mark that it did not have at the commit
    put("kept_mark.txt", mark + "text" + lf + "more" + mark + lf)  # the mark it had at the commit, and a second one
    (tree / "gone.txt").unlink()                                   # tracked, and no longer there
    put("new.txt", "a" + lf + "b" + chr(0x200B) + lf)              # not tracked and not ignored: a zero width space
    put("two.txt", chr(0xA0) + "a" + chr(0xA0))                    # two no-break spaces
    put("latin.txt", bytes((0xE9, 0x0A)))                          # not UTF-8
    put("ignored/secret.txt", "x" + chr(0x0C))                     # ignored: never read
    return True


def selftest():
    """The runner on small fixtures: every result it can give, what it leaves behind, the check of the characters on
    strings and on a small git work tree, the tables against what discovery finds, the listing and the report. No
    check of the repository is run."""
    state = {"ok": True, "count": 0}

    def t(condition, label, detail=""):
        state["count"] += 1
        state["ok"] = state["ok"] and bool(condition)
        print("  %s  %s%s" % ("ok  " if condition else "FAIL", label, "" if condition else "  -> %s" % (detail,)))

    have, local = machine(), local_modules()
    work = tempfile.mkdtemp(prefix="checks_selftest_")
    try:
        fixtures = Path(work) / "fixtures"
        fixtures.mkdir()
        for name, text in FIXTURES.items():
            (fixtures / name).write_text(text, encoding="utf-8")
        used = []                                                  # the temporary folder of each fixture run, in order

        def run(name, fast=False, timeout=60.0, machine_has=None, **marks):
            kind = "node" if name.endswith(".js") else "python"
            check = Check(name, kind, [name], fixtures, fixtures / name, measured=marks.get("measured", 0), chrome=marks.get("chrome", False),
                          always=marks.get("always", False))
            used.append(os.path.join(work, "c%03d" % len(used)))
            return run_check(check, machine_has or have, local, timeout, used[-1], fast)

        r = run("fine.py")
        t(r["status"] == "pass" and not r["reason"] and not r["note"] and line(r).startswith("PASS"), "a check that exits 0 passes", r)
        r = run("broken.py")
        t(r["status"] == "FAIL" and r["reason"] == "exit 3" and "the reason is on this line" in r["tail"], "a check that exits 3 fails, and the end of its output is kept", r)
        r = run("no_package.py")
        t(r["status"] == "skip" and "acme_package_that_is_not_installed" in r["reason"], "a check that stops on a Python package that is not installed is skipped, by name", r)
        r = run("no_local_module.py")
        t(r["status"] == "FAIL", "a check that cannot find a module of the repository itself fails", r)
        r = run("left_out.py")
        t(r["status"] == "pass" and r["note"] == "partly run: the part that needs a package was not run", "a selftest that lists what it skipped passes as partly run", r)
        r = run("some_skipped.py")
        t(r["status"] == "pass" and r["note"] == "partly run: 1 of 2 tests skipped themselves", "a test file with one skipped test passes as partly run", r)
        r = run("all_skipped.py")
        t(r["status"] == "skip" and "every test skipped itself" in r["reason"], "a test file whose tests all skip themselves is skipped", r)
        started = time.monotonic()
        r = run("never_ends.py", timeout=2.0)
        t(r["status"] == "FAIL" and r["reason"].startswith("no result after 2 s") and time.monotonic() - started < 45, "a check that does not end is stopped and fails", r)
        r = run("never_ends.py", fast=True, measured=SLOW_OVER + 1)
        t(r["status"] == "skip" and r["reason"].startswith("slow: 61 s when measured") and r["marks"] == ["slow"], "--fast leaves out a check measured over %d s" % SLOW_OVER, r)
        r = run("fine.py", fast=True, measured=SLOW_OVER)
        t(r["status"] == "pass", "--fast runs a check measured at %d s" % SLOW_OVER, r)
        r = run("fine.py", fast=True, measured=SLOW_OVER + 1, always=True)
        t(r["status"] == "pass" and r["marks"] == ["slow", "always"], "--fast runs a check marked always, whatever its measured time", r)
        slow_one = {"measured": SLOW_OVER + 1}
        t(Check("x", "python", **slow_one).left_out_by_fast and not Check("x", "python", always=True, **slow_one).left_out_by_fast
          and Check("x", "python", chrome=True, always=True).left_out_by_fast and not Check("x", "python", measured=SLOW_OVER).left_out_by_fast,
          "the listing counts a slow check as left out by --fast unless it is marked always, and a check that starts Chrome either way")
        r = run("fine.py", fast=True, chrome=True)
        t(r["status"] == "skip" and r["reason"].startswith("starts Chrome") and r["marks"] == ["chrome"], "--fast leaves out a check that starts Chrome", r)
        r = run("fine.py", chrome=True, machine_has=dict(have, puppeteer=None))
        t(r["status"] == "skip" and "puppeteer was not found" in r["reason"], "without puppeteer a check that starts Chrome is skipped in a full run too", r)
        NODE_PACKAGE["fine.py"] = "acme-package-that-is-not-installed"
        try:
            r = run("fine.py")
        finally:
            del NODE_PACKAGE["fine.py"]
        t(r["status"] == "skip" and "acme-package-that-is-not-installed" in r["reason"], "a check that needs a node package is skipped where the package is not found", r)
        r = run("leaves_files.py")
        t(r["status"] == "pass" and not os.path.exists(used[-1]) and not (fixtures / "__pycache__").exists(),
          "a check gets a temporary folder of its own, which is removed with what the check left in it; no bytecode is written beside the check", r)
        r = run("needs_program.py", machine_has=dict(have, ffmpeg=None))
        t(r["status"] == "skip" and r["reason"] == "it runs ffmpeg, which is not on the PATH", "a failed check that runs ffmpeg where there is none is skipped", r)
        r = run("needs_program.py", machine_has=dict(have, ffmpeg="ffmpeg"))
        t(r["status"] == "FAIL" and r["reason"] == "exit 1", "the same check fails where ffmpeg is installed", r)
        r = run("broken.py", machine_has=dict(have, ffmpeg=None))
        t(r["status"] == "FAIL", "without ffmpeg, a failed check that never runs it still fails", r)
        r = run("fine.js", machine_has=dict(have, node=None))
        t(r["status"] == "skip" and r["reason"] == "node is not on the PATH", "a JavaScript check without node is skipped", r)
        if have["node"]:
            r = run("fine.js")
            t(r["status"] == "pass", "a JavaScript check that exits 0 passes", r)
            r = run("no_package.js")
            t(r["status"] == "skip" and "acme-package-that-is-not-installed" in r["reason"], "a JavaScript check that needs a node package that is not installed is skipped, by name", r)
        else:
            print("  note  node is not on the PATH: the two JavaScript runs were left out")
        t(absent(Check("x", "node"), "Error: Cannot find module './lib/missing.js'", have, local) is None
          and "@acme/kit" in absent(Check("x", "node"), "Error: Cannot find package '@acme/kit/sub.js' imported from x", have, local),
          "a missing file of the repository is a failure; a missing package is named with its scope")
        t(absent(Check("x", "python"), "[AVFilterGraph] No such filter: 'ass'\nError", have, local) == "the ffmpeg on this machine has no ass filter"
          and absent(Check("x", "python"), "ModuleNotFoundError: No module named 'acme_absent'\n" + "later line\n" * 60, have, local) is None,
          "an ffmpeg without a filter the check needs is a skip; an error that stands far above the end of the output excuses nothing")
        r = run_check(Check("a function", "builtin", function=lambda have: ("pass", "3 files", "")), have, local, 60, os.path.join(work, "unused"))
        t(r["status"] == "pass" and r["note"] == "3 files" and not os.path.exists(os.path.join(work, "unused")), "a check that is a function of this file passes with its count", r)
        (Path(work) / "marked.py").write_bytes(b"\xef\xbb\xbfVALUE = 1\r\n")
        (Path(work) / "unfinished.py").write_text("def unfinished(:\n", encoding="utf-8")
        t(compile_error(Path(work) / "marked.py") is None and compile_error(Path(work) / "unfinished.py"),
          "a Python file that starts with a byte order mark compiles; one with a syntax error does not", compile_error(Path(work) / "marked.py"))
        t(other_system(r"C:\Windows\System32\bash.exe") and other_system(r"C:\Users\someone\AppData\Local\Microsoft\WindowsApps\bash.exe")
          and not other_system(r"C:\Program Files\Git\bin\bash.exe") and not other_system("/usr/bin/bash"),
          "a bash launcher that Windows puts on the PATH is not taken for bash; the bash of a Git installation is")

        # invisible and control characters: each one is built from its number, so that this file holds none
        c, lf = chr, "\n"
        seen = "a tab" + c(9) + ", line ends" + c(13) + lf + "and letters of every kind: " + "".join(map(c, (0xE9, 0xD7, 0xB7, 0x20AC, 0x30AF, 0x1F600)))
        t(invisible_in(seen) == [], "tab, line feed, carriage return and letters outside ASCII are no finding", invisible_in(seen))
        ruled = (0x00, 0x08, 0x0B, 0x0C, 0x0E, 0x1B, 0x1F, 0x7F, MARK, 0x200B, 0x200C, 0x200D, 0x2060)
        wider = (0x80, 0x85, 0x9F, 0xA0, 0xAD, 0x2000, 0x200A, 0x200E, 0x2028, 0x2029, 0x202E, 0x202F, 0x2064, 0x2066, 0x3000, 0xE0041)
        missed = [code for code in ruled + wider if invisible_in("ab" + lf + "c" + c(code) + "d") != [(2, 2, code)]]
        t(not missed, "a control character, a character of no width, a formatting mark and a space that is not the ordinary one "
          "are each found, with line, column and code point (%d tried)" % len(ruled + wider), ["U+%04X" % code for code in missed])
        twice = invisible_in("a" + c(13) + lf + c(0x200B) + "b" + c(0x200B) + lf + lf + c(0x0C))
        t(twice == [(2, 1, 0x200B), (2, 3, 0x200B), (4, 1, 0x0C)], "lines are counted by their line feeds and columns from 1, also after a carriage return", twice)
        opened = c(MARK) + "text" + lf + c(MARK)
        t(invisible_in(opened, True) == [(2, 1, MARK)] and invisible_in(opened) == [(1, 1, MARK), (2, 1, MARK)] and invisible_in("x" + c(MARK), True) == [(1, 2, MARK)],
          "a byte order mark is passed over only as the first character, and only when the caller allows it", (invisible_in(opened, True), invisible_in(opened)))
        t(escape_of(0x200B) == c(92) + "u200B" and escape_of(0x0C) == c(92) + "u000C" and escape_of(0xE0041) == c(92) + "U000E0041"
          and what_is(0x0C) == "form feed" and what_is(0xA0) == "no-break space" and what_is(0x41) is None,
          "a code point is shown as its escape and by what it is", (escape_of(0x200B), what_is(0x0C)))
        t(invisible_in(Path(__file__).read_text(encoding="utf-8")) == [], "this file holds none of the characters it looks for",
          invisible_in(Path(__file__).read_text(encoding="utf-8"))[:5])
        for name, content in (("sound.MP3", b"plain"), ("latin.txt", bytes((0xE9, 0x0A))), ("words.txt", "caf".encode("ascii") + c(0xE9).encode("utf-8"))):
            (Path(work) / name).write_bytes(content)
        t(text_of(Path(work) / "sound.MP3") is None and text_of(Path(work) / "latin.txt") is None and text_of(Path(work) / "words.txt") == "caf" + c(0xE9)
          and text_of(Path(work) / "no_such_file.txt") is None, "a file with the suffix of a sound and a file that is not UTF-8 are not read as text")
        tree, elsewhere = Path(work) / "tree", Path(work) / "elsewhere"
        tree.mkdir()
        elsewhere.mkdir()
        hook = {"GIT_DIR": str(elsewhere / ".git"), "GIT_INDEX_FILE": str(elsewhere / "index")}
        outside = {key: os.environ.get(key) for key in hook}
        os.environ.update(hook)                                    # what git sets for a hook: no git command of this file may follow it
        try:
            made = fixture_tree(tree)
            found = invisible_characters(tree, ()) if made else None
        finally:
            for key, value in outside.items():
                os.environ.pop(key, None)
                if value is not None:
                    os.environ[key] = value
        t(not any(elsewhere.iterdir()), "git works in the folder it is sent to: the variables that git sets for a hook do not lead it to another repository",
          sorted(path.name for path in elsewhere.iterdir()))
        if made:
            t(found == (5, [("kept_mark.txt", 2, 5, MARK), ("new.txt", 2, 2, 0x200B), ("plain.txt", 1, 1, MARK), ("two.txt", 1, 1, 0xA0), ("two.txt", 1, 3, 0xA0)], []),
              "the files that git tracks and the untracked ones it does not ignore are read; an ignored file, a file that is gone, a picture and a file "
              "that is not UTF-8 are not. A byte order mark passes only where it opens a file that had it at the last commit", found)
            exact = invisible_characters(tree, (("two.txt", 0xA0, 2, "fixture"),))
            fewer = invisible_characters(tree, (("two.txt", 0xA0, 3, "fixture"), ("absent.txt", 0x0C, 1, "fixture")))
            more = invisible_characters(tree, (("two.txt", 0xA0, 1, "fixture"),))
            t([hit[0] for hit in exact[1]] == ["kept_mark.txt", "new.txt", "plain.txt"] and exact[2] == [] and exact[1] == fewer[1]
              and fewer[2] == ["two.txt holds 2 of U+00A0 and ALLOWED lets 3 pass", "absent.txt holds 0 of U+000C and ALLOWED lets 1 pass"] and more[1] == found[1],
              "ALLOWED lets a file hold its number of one character: with more, every place is a hit; with fewer the run passes and names the entry", (exact, fewer, more))
            status, reason, tail = no_invisible_characters(have, tree, (("two.txt", 0xA0, 1, "fixture"),))
            t(status == "FAIL" and reason == "5 invisible or control characters in 4 files" and "new.txt:2:2  U+200B zero width space  (as an escape: %su200B)" % c(92) in tail
              and "ALLOWED lets 1 of U+00A0 pass in two.txt, which holds more" in tail and tail.endswith(HOW_TO_SHOW[-1]),
              "a hit is printed with its file, line, column, code point and escape, and the run says how the character is written so that it can be read", (status, reason, tail))
            status, reason, tail = no_invisible_characters(have, tree, (("kept_mark.txt", MARK, 1, "fixture"), ("new.txt", 0x200B, 1, "fixture"), ("plain.txt", MARK, 1, "fixture"),
                                                                       ("two.txt", 0xA0, 5, "fixture")))
            t((status, reason, tail) == ("pass", "5 text files; an entry of ALLOWED can be lowered: two.txt holds 2 of U+00A0 and ALLOWED lets 5 pass", ""),
              "a tree that holds nothing but what ALLOWED lets pass passes, and the run names an entry that asks for more than the tree holds", (status, reason, tail))
        else:
            print("  note  git is not on the PATH, or made no work tree here: the rows on the files that git lists were left out")
        real = globals()["git_says"]
        try:
            globals()["git_says"] = lambda root, *arguments: None
            no_git = no_invisible_characters(have, fixtures)
            globals()["git_says"] = lambda root, *arguments: b""
            no_file = no_invisible_characters(have, fixtures)
        finally:
            globals()["git_says"] = real
        t(no_git[0] == "skip" and "git cannot list the files" in no_git[1] and no_file[0] == "skip" and "no text file" in no_file[1],
          "where git cannot list the files, or lists none, the check of the characters is skipped and not failed", (no_git, no_file))

        # the report
        results = [run("fine.py"), run("broken.py"), run("no_package.py"), run("left_out.py")]
        report = Path(work) / "report.json"
        write_report(str(report), results, True, ["fine"], 1.23)
        doc = json.loads(report.read_text(encoding="utf-8"))
        t(doc["summary"] == {"checks": 4, "passed": 2, "partly_run": 1, "failed": 1, "skipped": 1, "failed_names": ["broken.py"]} and doc["fast"] is True
          and [c["status"] for c in doc["checks"]] == ["pass", "FAIL", "skip", "pass"] and set(doc["checks"][0]) >= {"name", "command", "cwd", "status", "seconds", "reason", "note", "tail"},
          "the JSON report holds the totals and one entry a check", doc["summary"])
    finally:
        remove_tree(work)
    t(not os.path.exists(work), "the temporary folder of this selftest is removed")

    # the checks of the repository: found, named once, and the tables name only checks that exist
    checks = discover()
    names = [c.name for c in checks]
    t(len(names) == len(set(names)), "every check has a name of its own", sorted(n for n in set(names) if names.count(n) > 1))
    t(not [n for n in names if n.endswith("(listed in EXTRA)")], "every file named in EXTRA is a file with a selftest", [n for n in names if n.endswith("(listed in EXTRA)")])
    stale = sorted(n for n in set(MEASURED) | CHROME | set(NODE_PACKAGE) | FAST_ALWAYS if n not in names)
    t(not stale, "MEASURED, CHROME, NODE_PACKAGE and FAST_ALWAYS name only checks that discovery finds", stale)
    by_name = {c.name: c for c in checks}
    t({NO_INVISIBLE, "scripts/test_colour_policy.py"} <= FAST_ALWAYS and not any(by_name[n].left_out_by_fast for n in FAST_ALWAYS if n in by_name),
      "--fast runs the check of the characters and the colour policy test, whatever the table of times says")
    t(len(ALLOWED) == len({entry[:2] for entry in ALLOWED}) and all(len(entry) == 4 and entry[2] > 0 and len(entry[3]) > 20 and what_is(entry[1]) for entry in ALLOWED),
      "every entry of ALLOWED names a file, a code point the check looks for, a number above 0 and the reason, and no pair twice")
    t(OWN_SELFTEST in names and "scripts/validate_dual_runtime.sh" in names and "scripts/validate_film_templates.py" in names
      and all(c.kind == "python" for c in checks if c.name.startswith("scripts/test_")), "the validators and the tests under scripts/ are found")
    t(sum(n.endswith(" --selftest") for n in names) >= 100 and "narration_lint.py --selftest" in names and "film/lib/seams.js --selftest" in names,
      "the selftests of the scripts are found (%d)" % sum(n.endswith(" --selftest") for n in names))
    t("film/lib/timeline.js --selftest" not in names and not ANSWERS_SELFTEST.search(FIXTURES["mentioned.py"]),
      "a file that only mentions the flag in a comment is not taken for a selftest")
    film = [c for c in checks if c.name.startswith("film/")]
    t(film and all(c.cwd == FILM and not c.argv[0].startswith("film/") for c in film) and all(c.cwd == ROOT for c in checks if c.name.startswith("scripts/")),
      "a selftest of the film kit runs from scripts/film/, a repository check from the repository root")

    # the command line
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        listed, none = main(["--list", "--fast"]), main(["--only", "no such check anywhere"])
    text = out.getvalue()
    t(listed == 0 and none == 2 and all(n in text for n in names) and "(left out by --fast)" in text and "630  slow" in text and "no check has" in text,
      "--list prints every check with its marks and its measured time and runs nothing; an --only that matches nothing is exit 2")
    colour = [row for row in text.splitlines() if "scripts/test_colour_policy.py" in row]
    t(len(colour) == 1 and "always" in colour[0].split() and "(left out by --fast)" not in colour[0], "--list --fast shows the colour policy test as marked always and not left out", colour)

    def refused(arguments):
        with contextlib.redirect_stderr(io.StringIO()):
            try:
                main(arguments)
            except SystemExit as error:
                return error.code == 2
        return False

    t(refused(["--list", "--timeout", "0"]) and refused(["--list", "--json", os.path.join(work, "gone", "report.json")]),
      "a --timeout of 0 and a --json file in a folder that does not exist are refused before anything runs (exit 2)")
    print("\nrun_all_checks.py selftest: %s  (%d checks)" % ("PASS" if state["ok"] else "FAIL", state["count"]))
    return 0 if state["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
