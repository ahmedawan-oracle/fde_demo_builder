#!/usr/bin/env python3
"""Deterministic checks for the narration generators and the re-voice tool.

gen_vo_multivoice.py: the pass over the script before the first request, the narration check and the read-aloud
sign-off, the take cache, whole takes, word marks with their lengths, draft phases, pronunciation.json, placed
beats, and the outputs of a project with none of the v5.3 keys against the texts the 5.2.6 generator wrote for it.
gen_vo.py: the pass over the beats and the completeness of each take. tools/revoice.py: its own selftest and the
held clock, and one run of both tools with real ffmpeg when it is installed. A take that is asked for again is
named by its scene and phase. A run that stops while it replaces the files of a scene: the record of takes says
"unfinished", the next run finishes it, and build_film.py does not build from such narration. A script named with
--script is read from the project, also when the working folder holds a file of the same name.

The provider is replaced by a stand-in: no speech is made, nothing is sent anywhere, and every file lives in a
temporary folder that is removed. No film is built and no program is started for the build. Fictional lines only.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "demo-video-builder" / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS / "film" / "tools"))
sys.path.insert(0, str(SCRIPTS))

import tts_providers as TP  # noqa: E402
import gen_vo_multivoice as G  # noqa: E402
import narration_lint as NL  # noqa: E402
import revoice as RV  # noqa: E402

LOOP = asyncio.new_event_loop()                 # one loop for every run of the generator in this file
HOOK = "At Acme Freight, a late load is found at the gate."
NB = "The notebook counts the late loads for each depot."
CLOSE = "Today the planner sees a late load an hour before the truck leaves."
VOICES = '''VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%"), "guide": ("en-GB-AcmeTwoNeural", "+0%")}
'''
FILM = '''SCENES = {"film": {"gap": 0.45, "pad": 0.10, "phases": [
    {"name": "hook", "voice": "narrator", "text": "%(hook)s"%(hook_more)s},
    {"name": "nb", "voice": "guide", "pause": 0.7, "text": "%(nb)s"%(nb_more)s},
    {"name": "close", "voice": "narrator", "text": "%(close)s"},
]}%(scenes)s}
'''
WALK = '''PLACED = {"walk": {"length": 30.0, "beats": [
    {"name": "b1", "voice": "guide", "at": 0.5, "budget": 6.0, "text": "This is the depot board, with one row for each depot."},
    {"name": "b2", "voice": "guide", "at": 8.0, "budget": 4.0, "text": "A red row is a depot that fell behind this week."},
    {"name": "b3", "voice": "narrator", "radio": True, "at": 14.0, "budget": 2.5, "text": "Depot nine, your loads are late."},
    {"name": "b4", "voice": "guide", "at": %(b4_at)s, "budget": 2.0, "text": "The planner calls the depot before the truck leaves."},
]}}
'''

# what the 5.2.6 generator wrote and printed for this script with the same stand-in voice (recorded from its code)
OUT_526 = """[film] total=15.10s
   hook         start=   0.10 dur= 4.40
   nb           start=   5.05 dur= 3.60
   close        start=   9.90 dur= 5.20
   b2: 4.40s > budget 4.0s -> speed +7%
   b2: 4.11s > budget 4.0s -> speed +14%
   b3: 2.40s > budget 2.5s -> speed +7%
   b4: 3.60s > budget 2.0s -> speed +7%
   b4: 3.36s > budget 2.0s -> speed +14%
   WARN b4: 3.16s exceeds budget 2.0s (shorten the line, or shift the next beat)
[walk] placed 4 beats over 30.0s
   b1     @   0.50 dur=  4.40
   b2     @   8.00 dur=  3.86
   b3     @  14.00 dur=  2.24
   b4     @  20.00 dur=  3.16""".splitlines()
FILM_PHASES_526 = ('{\n "total": 15.1,\n "phases": [\n  {\n   "name": "hook",\n   "start": 0.1,\n   "dur": 4.4\n  },\n  {\n   "name": "nb",\n'
                   '   "start": 5.05,\n   "dur": 3.6\n  },\n  {\n   "name": "close",\n   "start": 9.9,\n   "dur": 5.2\n  }\n ]\n}')
WALK_PHASES_526 = ('{\n "total": 30.0,\n "phases": [\n  {\n   "name": "b1",\n   "start": 0.5,\n   "dur": 4.4\n  },\n  {\n   "name": "b2",\n'
                   '   "start": 8.0,\n   "dur": 3.86\n  },\n  {\n   "name": "b3",\n   "start": 14.0,\n   "dur": 2.243\n  },\n  {\n   "name": "b4",\n'
                   '   "start": 20.0,\n   "dur": 3.158\n  }\n ]\n}')
TRACKS_526 = {"vo_film.mp3": "TRACK 15.700\nfilm_hook.mp3 @100\nfilm_nb.mp3 @5050\nfilm_close.mp3 @9900\n",
              "vo_walk.mp3": "TRACK 30.000\nwalk_b1.mp3 @500\nwalk_b2.mp3 @8000\nwalk_b3.mp3 @14000\nwalk_b4.mp3 @20000\n"}
PHASES_JS_526 = ('window.PHASES={"total": 15.1, "phases": [{"name": "hook", "start": 0.1, "dur": 4.4}, '
                 '{"name": "nb", "start": 5.05, "dur": 3.6}, {"name": "close", "start": 9.9, "dur": 5.2}]};')
SENT_526 = [(HOOK, "+0%"), (NB, "+0%"), (CLOSE, "+0%"), ("This is the depot board, with one row for each depot.", "+0%"),
            ("A red row is a depot that fell behind this week.", "+0%"), ("A red row is a depot that fell behind this week.", "+7%"),
            ("A red row is a depot that fell behind this week.", "+14%"), ("Depot nine, your loads are late.", "+0%"),
            ("Depot nine, your loads are late.", "+7%"), ("The planner calls the depot before the truck leaves.", "+0%"), ("The planner calls the depot before the truck leaves.", "+7%"),
            ("The planner calls the depot before the truck leaves.", "+14%")]


class Engine:
    """The provider, replaced: 0.4 s a word at +0%, a file that names its own length, one mark a word."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []
        self.fail: dict[str, Exception] = {}
        self.tokens = None

    def step(self, speed: object) -> float:
        return 0.4 / (1 + int(str(speed).strip("%")) / 100.0)

    def marks(self, text: str, speed: object, lengths: bool = True) -> list[dict[str, object]]:
        step = self.step(speed)
        out = []
        for i, word in enumerate((self.tokens or str.split)(text)):
            mark: dict[str, object] = {"t": round(step * i, 3)}
            if lengths:
                mark["d"] = round(step * 0.75, 3)
            mark["w"] = word
            out.append(mark)
        return out

    async def render(self, text, voice, speed, path, tries=4):
        self.sent.append((text, str(speed)))
        if text in self.fail:
            raise self.fail[text]
        with open(path, "wb") as handle:
            handle.write(("TAKE %.3f %s %s|%s" % (self.step(speed) * len(text.split()), voice["voice"], speed, text)).encode("utf-8"))
        return self.marks(text, speed)


def fake_dur(path: str) -> float:
    with open(path, "rb") as handle:
        return float(handle.read(40).split(b" ")[1])


def fake_track(out_path: str, placed, total: float) -> None:
    """A stand-in for the mix: its length, then each take by its bytes (not by its file name) and its offset."""
    lines = ["TRACK %.3f\n" % total]
    for take, offset in placed:
        with open(take, "rb") as handle:
            lines.append("%s @%d\n" % (hashlib.sha256(handle.read()).hexdigest()[:12], int(offset * 1000)))
    with open(out_path, "w", encoding="utf-8") as handle:
        handle.write("".join(lines))


def mix_of(track: str) -> tuple[str, list[str]]:
    """What a stand-in track says about its mix: its length line, and the offset of each take in order."""
    lines = track.splitlines()
    return lines[0], [line.rsplit("@", 1)[1] for line in lines[1:]]


def fake_radio(path: str) -> None:
    with open(path, "ab") as handle:
        handle.write(b" RADIO")


class Project:
    """A film project in a temporary folder, voiced by the stand-in."""

    def __init__(self) -> None:
        self.root = tempfile.mkdtemp(prefix="vo_generator_")
        self.engine = Engine()
        self.build_track = fake_track

    def path(self, rel: str) -> str:
        return os.path.join(self.root, *rel.split("/"))

    def write(self, rel: str, content: object) -> None:
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content if isinstance(content, str) else json.dumps(content, indent=1, ensure_ascii=False))

    def remove(self, rel: str) -> None:
        if os.path.isdir(self.path(rel)):
            shutil.rmtree(self.path(rel))
        elif os.path.exists(self.path(rel)):
            os.remove(self.path(rel))

    def read(self, rel: str) -> str:
        with open(self.path(rel), encoding="utf-8") as handle:
            return handle.read()

    def json(self, rel: str):
        return json.loads(self.read(rel))

    def script(self, placed: str = "PLACED = {}\n", voices: str = VOICES, **lines: str) -> None:
        fill = dict({"hook": HOOK, "nb": NB, "close": CLOSE, "hook_more": "", "nb_more": "", "scenes": ""}, **lines)
        self.write("vo_script.py", voices + FILM % fill + placed)

    def _call(self, runner) -> tuple[int, str, int]:
        G.render_voice, G.dur, G.build_track, G.radioize = self.engine.render, fake_dur, self.build_track, fake_radio
        G.use_project(self.root, create=False)
        before, out = len(self.engine.sent), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = runner()
            except SystemExit as stop:
                code = 1 if isinstance(stop.code, str) else int(stop.code or 0)
                out.write(stop.code if isinstance(stop.code, str) else "")
        return code, out.getvalue(), len(self.engine.sent) - before

    def run(self, *args: str) -> tuple[int, str, int]:
        """python gen_vo_multivoice.py <args> -> (exit code, what it printed, lines sent to the provider)."""
        return self._call(lambda: LOOP.run_until_complete(G.main(list(args))))

    def revoice(self, *args: str) -> tuple[int, str, int]:
        return self._call(lambda: RV.main(list(args) + ["--project", self.root]))

    def state(self) -> dict[str, tuple[str, int]]:
        """Every file the generator wrote, with its sha256 and the moment it was written (the cache apart)."""
        found = {}
        for folder, dirs, names in os.walk(self.root):
            dirs[:] = [d for d in dirs if d not in (".cache", "__pycache__")]
            for name in names:
                full = os.path.join(folder, name)
                rel = os.path.relpath(full, self.root).replace(os.sep, "/")
                if rel.startswith(("vo/", "scenes/timing_")) or rel.startswith("vo_") and rel.endswith(".mp3"):
                    with open(full, "rb") as handle:
                        found[rel] = (hashlib.sha256(handle.read()).hexdigest(), os.stat(full).st_mtime_ns)
        return found

    def approve(self, by: str = "sample author", mode: str = "human") -> None:
        sys.modules.pop("vo_script", None)                    # the sign-off reads the script as it is on disk now
        NL.approve(self.root, by, mode, "read aloud, in order")

    def close(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


def clone(p: Project) -> Project:
    """A copy of a project as it is now, in a folder of its own, voiced by the same stand-in. Each file keeps its time."""
    q = Project()
    for folder, _, names in os.walk(p.root):
        target = os.path.normpath(os.path.join(q.root, os.path.relpath(folder, p.root)))
        os.makedirs(target, exist_ok=True)
        for name in names:
            shutil.copy2(os.path.join(folder, name), os.path.join(target, name))
    q.engine = p.engine
    return q


def bytes_of(p: Project) -> dict[str, str]:
    """The sha256 of every file the generator wrote, without the moment it was written."""
    return {rel: seen[0] for rel, seen in p.state().items()}


def stopped_by(runner, *args: str) -> str | None:
    """Run a tool that is expected to stop on an error that is not a refusal. -> the name of that error."""
    try:
        runner(*args)
    except (OSError, RuntimeError, KeyboardInterrupt) as stop:
        return type(stop).__name__
    return None


def held_open(name: str):
    """os.replace as it is while another program holds a file open: the swap of that one file is refused."""
    real = os.replace

    def replace(src, dst):
        if os.path.basename(dst) == name:
            raise PermissionError(13, "stand-in: the file is open in another program", dst)
        return real(src, dst)
    return patch.object(os, "replace", side_effect=replace)


def interrupted_after_place():
    """Ctrl-C right after a take is in place."""
    real = G.place

    def place(take_path, path):
        real(take_path, path)
        raise KeyboardInterrupt()
    return patch.object(G, "place", side_effect=place)


def no_clock():
    """A stop after the takes are in place, before the clock is written."""
    return patch.object(G, "write_meta", side_effect=RuntimeError("stand-in: stopped before the clock was written"))


def no_timing_files():
    """write_meta() as it is, with the folder of the timing files gone while it runs: it stops where it opens the first."""
    real = G.write_meta

    def meta(*args, **more):
        scenes = G.SCENE_DIR
        G.SCENE_DIR = os.path.join(scenes, "not_there")
        try:
            return real(*args, **more)
        finally:
            G.SCENE_DIR = scenes
    return patch.object(G, "write_meta", side_effect=meta)


def load_build(path: str, name: str = "fixture_builder"):
    """The build_film.py of a project folder as a module, the way scripts/test_film_compatibility.py imports it. The
    build puts folders of its project on the module path while it is imported: that is undone here."""
    paths = list(sys.path)
    try:
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path[:] = paths


def structure(p: Project) -> None:
    p.script(placed=WALK % {"b4_at": "20.0"})
    code, out, sent = p.run("opener")
    assert code == 2 and sent == 0 and "no scene or placed segment named opener" in out and "it has: film, walk" in out, out
    assert os.listdir(p.root) == ["vo_script.py"], "an unknown scene name writes nothing and makes no folder"
    for extra in ("--no-lint", "--skip-lint", "--force", "-f"):
        code, out, sent = p.run("film", extra)
        assert code == 2 and sent == 0 and "unknown option" in out, (extra, out)
    code, out, sent = p.run("--script")
    assert code == 2 and "--script needs a file name" in out
    code, out, sent = p.run("--script", "vo_script_fr.py")
    assert code == 2 and "no narration script at" in out

    # every problem of the selected scenes is found before the first request, and all are listed together
    p.write("vo_script.py", '''
VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%"), "guide": {"provider": "oci_speech", "voice": "Annabelle", "tempo": 1.0},
          "fast": {"provider": "oci_speech", "voice": "Annabelle", "tempo": 1.4}, "odd": ("a", "b", "c"),
          "plain": ("en-GB-AcmeTwoNeural", "3%"), "nameless": {"rate": "+0%"}}
SCENES = {
    "film": {"gap": "wide", "phases": [
        {"name": "hook", "voice": "narrator", "text": "Acme Freight moves nine hundred loads a day."},
        {"name": "who", "voice": "operator", "text": "A voice that is not in the cast."},
        {"name": "fast", "voice": "fast", "text": "A tempo outside the range."},
        {"name": "odd", "voice": "odd", "text": "A voice that is not a pair."},
        {"name": "plain", "voice": "plain", "text": "A rate without its sign."},
        {"name": "nameless", "voice": "nameless", "text": "A voice with no voice name."},
        {"name": "rated", "voice": "guide", "rate": "+5%", "text": "A rate on a voice that takes a tempo."},
        {"name": "quick", "voice": "guide", "tempo": 1.3, "text": "A phase tempo outside the range."},
        {"name": "empty", "voice": "narrator", "text": ""},
        {"name": "dots", "voice": "narrator", "text": "..."},
        {"name": "hook", "voice": "narrator", "text": "The same name twice."},
        {"name": "a/b", "voice": "narrator", "text": "A name that is not a file name."},
        {"name": "long", "voice": "narrator", "pause": "long", "text": "A pause that is not a number."},
        "a line that is not a phase",
    ]},
    "bare": {"phases": []},
    "both": {"phases": [{"name": "x", "voice": "narrator", "text": "A scene."}]},
    "spare": {"phases": [{"name": "x", "voice": "nobody", "text": "A scene nobody asked for."}]},
}
PLACED = {
    "both": {"length": 10.0, "beats": [{"name": "y", "voice": "narrator", "at": 1.0, "budget": 4.0, "text": "A segment."}]},
    "walk": {"beats": [{"name": "b1", "voice": "narrator", "budget": 4.0, "text": "A beat with no start."}]},
}
''')
    code, out, sent = p.run("film", "bare", "both", "walk")
    assert code == 1 and sent == 0 and out.count("REFUSING") == 1 and "No speech was synthesized" in out, out
    for needle in (
        'film: "gap" must be a number of seconds',
        "film/who: the voice 'operator' is not in VOICES",
        'film/fast: the voice "fast": OCI Speech tempo must be between 0.75 and 1.25',
        'film/odd: the voice "odd": voice must be an Edge (voice, rate) pair or a provider dictionary',
        'film/plain: the voice "plain": the rate \'3%\' is not a signed percentage such as "+3%"',
        'film/nameless: the voice "nameless" has no \'voice\'',
        'film/rated: the voice "guide": OCI Speech phases use tempo, not Edge rate',
        'film/quick: the voice "guide": OCI Speech phase tempo must be between 0.75 and 1.25',
        "film/empty: no text to speak",
        "film/dots: no text to speak",
        "film/hook: two phases carry this name, so the second take would overwrite the first",
        "film phase 12: the name 'a/b' cannot be part of a file name",
        'film/long: "pause" must be a number of seconds',
        "film: phase 14 is not a dictionary",
        "bare: no phases to voice",
        '"both" is a scene and a placed segment: their files would overwrite each other',
        'walk: "length" must be a number of seconds',
        'walk/b1: "at" must be a number of seconds',
    ):
        assert needle in out, (needle, out)
    assert "spare" not in out and "nobody" not in out, "a scene that was not selected is not read"
    assert not os.path.isdir(p.path("vo/.cache")), "nothing was voiced"
    p.write("vo_script.py", 'VOICES = {"narrator": ("en-GB-AcmeOneNeural", "+0%")}\nSCENES = {}\n')
    code, out, sent = p.run()
    assert code == 1 and "vo_script.py must define PLACED as a dictionary" in out, out

    # the scripts the plugin ships pass this pass as they are. Each is a file outside the project of this test, so the
    # generator names it in one line: that line is read here, not printed among the results of the test
    for example in (SCRIPTS / "vo_script.example.py", SCRIPTS / "film" / "vo_script.example.py"):
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            G.load_script(str(example))
        assert said.getvalue() == "narration script: %s (it is not in the project %s)\n" % (os.path.abspath(example), os.path.abspath(p.root)), said.getvalue()
        selection = G.select()
        assert selection and G.structure_problems(selection) == [], (example, G.structure_problems(selection))
    sys.modules.pop("vo_script", None)


def as_before(p: Project) -> None:
    """A project with none of the v5.3 keys or files: the texts the 5.2.6 generator wrote, and its lines."""
    p.script(placed=WALK % {"b4_at": "20.0"})
    code, out, sent = p.run()
    assert code == 0 and [(t, s) for t, s in p.engine.sent] == SENT_526, p.engine.sent
    lines = out.splitlines()
    position = [lines.index(line) for line in OUT_526]
    assert position == sorted(position), "every line 5.2.6 printed is printed, in its order"
    added = [line for line in lines if line not in OUT_526]
    assert added == ["   takes: 3 sent to the provider, 0 reused", "   takes: 9 sent to the provider, 0 reused"], added
    assert p.read("vo/film_phases.json") == FILM_PHASES_526 and p.read("vo/walk_phases.json") == WALK_PHASES_526
    for track, text in TRACKS_526.items():                    # the same length, and the same takes at the same milliseconds
        assert mix_of(p.read(track)) == mix_of(text), (track, p.read(track))
    words = p.json("vo/film_words.json")
    old_shape = {name: [{"t": mark["t"], "w": mark["w"]} for mark in marks] for name, marks in words.items()}
    assert old_shape == {"hook": p.engine.marks(HOOK, "+0%", False), "nb": p.engine.marks(NB, "+0%", False), "close": p.engine.marks(CLOSE, "+0%", False)}
    assert all(list(mark) == ["t", "d", "w"] and mark["d"] == 0.3 for marks in words.values() for mark in marks), "each word has its length"
    assert p.read("vo/film_words.json") == json.dumps(words, indent=1)
    timing = p.read("scenes/timing_film.js").split("\n")
    assert timing == [PHASES_JS_526, "window.WORDS=" + json.dumps(words) + ";", ""]
    assert p.read("scenes/timing_film_data.js") == "module.exports=" + json.dumps(
        {"PHASES": {"total": 15.1, "phases": p.json("vo/film_phases.json")["phases"]}, "WORDS": words}) + ";\n"
    assert not os.path.exists(p.path("scenes/timing_walk.js")), "a placed segment writes no scene timing"
    assert p.read("vo/walk_b3.mp3").endswith(" RADIO") and p.read("vo/walk_b3.mp3").count("RADIO") == 1
    assert sorted(os.listdir(p.path("vo"))) == [
        ".cache", "film_close.mp3", "film_hook.mp3", "film_nb.mp3", "film_phases.json", "film_takes.json", "film_words.json",
        "walk_b1.mp3", "walk_b2.mp3", "walk_b3.mp3", "walk_b4.mp3", "walk_phases.json", "walk_takes.json", "walk_words.json"]
    assert sorted(os.listdir(p.root)) == ["scenes", "vo", "vo_film.mp3", "vo_script.py", "vo_walk.mp3"], "no bytecode folder, no stray file"
    takes = p.json("vo/film_takes.json")
    assert takes["scene"] == "film" and list(takes["takes"]) == ["hook", "nb", "close"] and all(len(s) == 64 for s in takes["takes"].values())

    # a second run sends nothing and leaves every file as it is; only what changed is sent again
    for track in TRACKS_526:                                  # an old file time on each track: one that is written again shows on any clock
        os.utime(p.path(track), (946684800, 946684800))
    before = p.state()
    code, out, sent = p.run()
    after = p.state()
    assert code == 0 and sent == 0 and "takes: 0 sent to the provider, 3 reused" in out and "takes: 0 sent to the provider, 9 reused" in out
    assert {k: v[0] for k, v in after.items()} == {k: v[0] for k, v in before.items()}, "the same bytes in every file"
    assert all(after[k] == before[k] for k in after if k.endswith(".mp3") and k.startswith("vo/")), "no take was written again"
    assert all(after[k] == before[k] for k in TRACKS_526), "a run that sends nothing leaves each track, and its file time, as it was"
    p.script(placed=WALK % {"b4_at": "20.0"}, nb="The notebook counts the late loads.")
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and p.engine.sent[-1][0] == "The notebook counts the late loads."
    now = p.state()
    assert now["vo/film_hook.mp3"] == before["vo/film_hook.mp3"] and now["vo/film_nb.mp3"][0] != before["vo/film_nb.mp3"][0]
    assert all(now[k] == after[k] for k in now if "walk" in k), "a scene that was not named is not touched"
    p.script(placed=WALK % {"b4_at": "20.0"})
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and p.read("vo/film_phases.json") == FILM_PHASES_526, "the earlier wording comes back from the cache"
    code, out, sent = p.run("film", "--refresh")
    assert code == 0 and sent == 3 and "takes: 3 sent to the provider, 0 reused" in out, "--refresh sends every selected line again"
    p.script(placed=WALK % {"b4_at": "20.0"}, voices=VOICES.replace('"en-GB-AcmeTwoNeural", "+0%"', '"en-GB-AcmeTwoNeural", "+5%"'))
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and p.engine.sent[-1] == (NB, "+5%"), "a new rate is a new take for the lines of that voice only"
    p.script(placed=WALK % {"b4_at": "20.0"}, nb_more=', "radio": True')
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and p.read("vo/film_nb.mp3").endswith(" RADIO"), "the radio flag is part of a take"

    # the cache is never trusted blindly: a wording that is in the cache only, with a cut-off file there
    short = "The notebook counts the late loads."
    p.script(placed=WALK % {"b4_at": "20.0"})
    p.run("film")
    audio, marks = TP.cache_files(p.path("vo/.cache"), TP.take_signature(short, TP.normalize_voice(("en-GB-AcmeTwoNeural", "+0%")), "+0%"))
    assert os.path.isfile(audio) and os.path.isfile(marks), "the earlier wording is still in the cache"
    with open(audio, "wb") as handle:
        handle.write(b"TAKE 0.200 cut off")
    p.script(placed=WALK % {"b4_at": "20.0"}, nb=short)
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and p.engine.sent[-1][0] == short and p.json("vo/film_phases.json")["phases"][1]["dur"] == 2.4, \
        "a cached take that is not the whole line is voiced again, never used"
    p.script(placed=WALK % {"b4_at": "20.0"})
    p.run("film")
    os.remove(marks)
    p.script(placed=WALK % {"b4_at": "20.0"}, nb=short)
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1, "a cached MP3 without its word marks is voiced again"

    # the takes a scene holds are kept without the cache; a take cut off in place is not
    p.script(placed=WALK % {"b4_at": "20.0"})
    p.run("film")
    p.remove("vo/.cache")
    before = p.state()
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and "takes: 0 sent to the provider, 3 reused" in out and os.listdir(p.path("vo/.cache")) == [], out
    assert all(p.state()[k] == before[k] for k in before if k.endswith(".mp3") and k.startswith("vo/")) and p.read("vo/film_phases.json") == FILM_PHASES_526, \
        "with vo/.cache deleted nothing is sent and no take is touched"
    code, out, sent = p.run("walk")
    assert code == 0 and sent == 0 and "takes: 0 sent to the provider, 4 reused" in out and "WARN b4: 3.16s exceeds budget 2.0s" in out, out
    assert all(p.state()[k] == before[k] for k in before if k.endswith(".mp3") and k.startswith("vo/")) and p.read("vo/walk_phases.json") == WALK_PHASES_526, \
        "placed beats keep their faster takes too: the slower ones are not sent again to be measured"
    with open(p.path("vo/film_hook.mp3"), "wb") as handle:
        handle.write(b"TAKE 4.400 the same line, trimmed by hand")
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and p.read("vo/film_hook.mp3").endswith("trimmed by hand"), "a take that was edited in place is kept while its line stands"
    with open(p.path("vo/film_hook.mp3"), "wb") as handle:
        handle.write(b"TAKE 0.200 cut off")
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and p.engine.sent[-1][0] == HOOK and p.read("vo/film_phases.json") == FILM_PHASES_526, \
        "a take in place that is not the whole line is voiced again"
    p.remove("vo/.cache")
    p.remove("vo/film_takes.json")
    code, out, sent = p.run("film")
    assert code == 0 and sent == 3, "with no record of the takes and no cache every line is sent, as on 5.2.6"

    # a take that never comes whole: the run stops, and the scene's files are as they were
    p.script(placed=WALK % {"b4_at": "20.0"}, hook="At Acme Freight, a late load is found at the gate today.", close="Today the planner sees it first.")
    p.engine.fail["Today the planner sees it first."] = TP.TakeIncomplete("0.20 s of audio for word marks that run to 2.40 s")
    before = p.state()
    code, out, sent = p.run("film")
    assert code == 1 and sent == 2 and "REFUSING: film/close: the take is still not the whole line" in out and "left as they were" in out, out
    assert p.state() == before, "no take, no clock, no record and no track of the scene was replaced"
    p.engine.fail.clear()
    code, out, sent = p.run("film")
    assert code == 0 and sent == 1 and "takes: 1 sent to the provider, 2 reused" in out, "the whole takes of the stopped run were kept"

    # a --refresh that fails leaves the take in the cache whole
    p.script(placed=WALK % {"b4_at": "20.0"}, nb=short)
    p.run("film")                                             # the default line of nb is in the cache only now
    p.script(placed=WALK % {"b4_at": "20.0"})
    p.engine.fail[NB] = TP.TakeIncomplete("the word marks hold 10 of the line's 40 letters and digits")
    code, out, sent = p.run("film", "--refresh")
    p.engine.fail.clear()
    assert code == 1 and "REFUSING: film/nb" in out, out
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0, "the take that was in the cache before the failed --refresh is still used"

    # a mix that fails changes nothing; a run that stops after it leaves no signature on other audio
    # (the new line is as long as the old one, so only the record can tell the two takes apart)
    p.script(placed=WALK % {"b4_at": "20.0"}, close="Today the planner sees a late load an hour before the truck arrives.")
    before = p.state()

    def stopped(*args, **more):
        raise RuntimeError("stopped")
    p.build_track = stopped
    try:
        p.run("film")
        raise AssertionError("the stand-in mix did not stop the run")
    except RuntimeError:
        pass
    p.build_track = fake_track
    assert p.state() == before and "_track_film.mp3" not in os.listdir(p.path("vo/.cache")), "a mix that fails leaves every file as it was"
    with patch.object(G, "write_meta", side_effect=stopped):
        try:
            p.run("film")
        except RuntimeError:
            pass
    record = p.json("vo/film_takes.json")["takes"]
    assert list(record) == ["hook", "nb"] and p.read("vo/film_close.mp3").endswith("the truck arrives."), \
        "the phase whose file changed is off the record until the clock is written"
    p.script(placed=WALK % {"b4_at": "20.0"})
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and p.read("vo/film_close.mp3").endswith(CLOSE) and p.read("vo/film_phases.json") == FILM_PHASES_526, \
        "the earlier line is put back from the cache, not taken from the file that is in place"

    # placed beats that overlap refuse before anything is replaced, as the 5.2.6 docstring promises
    p.script(placed=WALK % {"b4_at": "15.0"})
    before = p.state()
    code, out, sent = p.run("walk")
    assert code == 1 and "REFUSING: narration timing overlap in walk" in out and "b3 ends at 16.24s; b4 starts at 15.00s" in out, out
    assert p.state() == before

    # draft phases are voiced and listed
    p.script(nb_more=', "draft": True')
    code, out, sent = p.run("film")
    clock = p.json("vo/film_phases.json")
    assert code == 0 and list(clock) == ["total", "phases", "draft"] and clock["draft"] == ["nb"] and "draft, written before the take exists: nb" in out
    assert p.read("scenes/timing_film.js").split("\n")[0] == PHASES_JS_526, "the scene timing is the same with a draft phase"
    p.script()
    p.run("film")
    assert list(p.json("vo/film_phases.json")) == ["total", "phases"]

    # one line in two phases is one take: it is sent once, with --refresh too, so audio and word marks stay a pair
    twice = ', "recap": {"phases": [{"name": "a", "voice": "guide", "text": "%s"}, {"name": "b", "voice": "guide", "text": "%s"}]}' % (NB, NB)
    p.script(scenes=twice)
    code, out, sent = p.run("recap", "--refresh")
    assert code == 0 and sent == 1 and "takes: 1 sent to the provider, 1 reused" in out, out
    code, out, sent = p.run("recap", "--refresh")
    assert code == 0 and sent == 1, "the next run with --refresh sends it again, once"
    assert p.read("vo/recap_a.mp3") == p.read("vo/recap_b.mp3") and p.json("vo/recap_words.json")["a"] == p.json("vo/recap_words.json")["b"]


def narration(p: Project) -> None:
    bad = "The planner sees 30% fewer late loads."
    p.script(close=bad)

    # no qa.json "narration" block: one line with the count, and the run carries on as 5.2.6 did
    code, out, sent = p.run()
    assert code == 0 and sent == 3, out
    notice = [line for line in out.splitlines() if "narration" in line]
    assert len(notice) == 1 and "1 finding would fail" in notice[0] and "not enforced" in notice[0] and "python narration_lint.py lists them" in notice[0], notice
    p.write("qa.json", {"banned_phrases": ["guaranteed"]})
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "not enforced" in out, "a qa.json without the block changes nothing"
    with patch.object(G, "_narration_lint", return_value=(None, "narration_lint.py is not beside gen_vo_multivoice.py")):
        code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and out.count("narration") == 2 and "so the narration check did not run" in out, out
    p.script()
    code, out, sent = p.run()
    assert code == 0 and "narration" not in out, "a script with no failing finding prints nothing about the check"

    # the block switches the check on: a failing finding refuses before anything is sent, and no option skips it
    p.write("qa.json", {"narration": {"require_signoff": "off"}})
    p.script(close=bad)
    before = p.state()
    for args in ((), ("--autonomous",), ("--refresh",), ("film",)):
        code, out, sent = p.run(*args)
        assert code == 1 and sent == 0 and "REFUSING: the narration check found 1 failing finding" in out, (args, out)
        assert "unspeakable" in out and "digits (30%)" in out and bad in out, "the findings are printed"
    assert p.state() == before
    p.write("qa.json", {"narration": {"require_signoff": "off", "waive": [{"rule": "unspeakable", "phase": "close", "reason": "the owner reads it as written"}]}})
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "narration check: no failing finding in 3 phases, 1 warning" in out, out
    p.write("qa.json", {"narration": {"require_signoff": "off"}})
    p.script()
    code, out, sent = p.run()
    assert code == 0 and "narration check: no failing finding in 3 phases" in out and "sign-off" not in out, out

    # a configured check that cannot run is a refusal, never a pass
    with patch.object(G, "_narration_lint", return_value=(None, "narration_lint.py is not beside gen_vo_multivoice.py")):
        code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and 'qa.json carries a "narration" block and narration_lint.py is not beside' in out, out
    with patch.object(NL, "lint", side_effect=RuntimeError("stopped")):
        code, out, sent = p.run("--refresh")
        assert code == 1 and sent == 0 and "the narration check stopped on an error (RuntimeError: stopped)" in out, out
        p.remove("qa.json")
        code, out, sent = p.run("--refresh")
        assert code == 0 and sent == 3 and "It is not enforced here" in out, "the same error in a project without the block is a note"
    p.write("qa.json", '{"narration": {"require_signoff": ')
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and "qa.json cannot be read" in out, out
    p.write("qa.json", {"narration": "on"})
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and '"narration" is not an object' in out, out
    p.write("qa.json", {"narration": {"require_signoff": "sometimes"}})
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and 'require_signoff is "sometimes"' in out, out

    # the read-aloud sign-off
    p.write("qa.json", {"narration": {}})
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "narration sign-off: no vo/script_approval.json" in out and "approve --by" in out, "warn is the default"
    p.write("qa.json", {"narration": {"require_signoff": "require"}})
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and "REFUSING: the narration is not signed off: no vo/script_approval.json" in out and "--autonomous" in out, out
    code, out, sent = p.run("--refresh", "--autonomous")
    assert code == 0 and sent == 3 and "(waived for this run by --autonomous)" in out, out
    p.approve()
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "narration sign-off: signed off by sample author" in out, out
    p.script(nb="The notebook counts the late loads of each depot.")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "the words changed after the sign-off" in out, "a line changed after the sign-off makes it stale"
    p.approve(mode="delegated")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "delegated: nobody read it aloud" in out, "a delegated sign-off does not stand for a person"
    code, out, sent = p.run("--autonomous")
    assert code == 0 and sent == 1 and "(waived for this run by --autonomous)" in out
    p.write("qa.json", {"narration": {"require_signoff": "warn"}})
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "delegated: nobody read it aloud" in out and "waived" not in out
    # the sign-off of a scene holds while another scene of the script changes
    p.write("qa.json", {"narration": {"require_signoff": "require"}})
    more = ', "audition": {"phases": [{"name": "a1", "voice": "guide", "text": "%s"}]}'
    p.script(scenes=more % "The depot board lists nine depots.")
    p.approve()
    p.script(scenes=more % "The depot board lists every depot of the region.")
    code, out, sent = p.run("film")
    assert code == 0 and "signed off by sample author (film)" in out, out
    code, out, sent = p.run("audition")
    assert code == 1 and sent == 0 and "the words changed after the sign-off" in out, out
    p.remove("vo/script_approval.json")

    # locked mode: every cue word of the picture is still in the text of its phase
    p.write("qa.json", {"narration": {"mode": "locked", "require_signoff": "off"}})
    p.write("scenes/film.html", "<script>\nconst cut = wt('nb', 'depot'), next = TX.wt(\"close\", \"truck\");\n</script>\n")
    p.script()
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3, out
    p.script(nb="The notebook counts the late loads for each site.")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and 'the picture is keyed to "depot" and the phase does not say it' in out, out
    p.write("qa.json", {"narration": {"mode": "locked", "require_signoff": "off",
                                      "waive": [{"rule": "cue", "phase": "nb", "reason": "the marker is cut in the next version"}]}})
    code, out, sent = p.run()
    assert code == 0 and sent == 1, out
    p.remove("scenes/film.html")

    # a second language is read in its own language: by the scene name of its variant, or by its script file
    french = "Lundi, la responsable demande : \\u00ab quels d\\u00e9p\\u00f4ts ont pris du retard ? \\u00bb"
    p.write("qa.json", {"narration": {"require_signoff": "off"}})
    p.script(scenes=', "film_fr": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}' % french)
    p.write("film.json", {"name": "film"})
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "symbols" in out, "read as English, the quotation marks of the other language fail"
    p.write("film.json", {"name": "film", "variants": [{"lang": "fr", "output": "out/film_fr.mp4"}]})
    code, out, sent = p.run()
    assert code == 0 and sent == 1, out
    # a variant may name vo_script.py as its script file (its scene sits there): the film's own scene is still read as the film is
    p.script(close=bad, scenes=', "film_fr": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}' % french)
    p.write("film.json", {"name": "film", "variants": [{"lang": "fr", "script": "vo_script.py"}]})
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "found 1 failing finding" in out and "digits (30%)" in out and "does not read as English" in out, \
        "a variant that names vo_script.py does not switch the check of the film's own lines to that language: " + out
    p.write("vo_script_fr.py", VOICES + 'SCENES = {"voix": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}}\nPLACED = {}\n' % french)
    p.script()
    p.write("film.json", {"name": "film", "variants": [{"lang": "fr", "script": "vo_script_fr.py"}]})
    code, out, sent = p.run("--script", "vo_script_fr.py", "--refresh")
    assert code == 0 and sent == 1 and os.path.exists(p.path("vo/voix_phases.json")), out
    p.write("film.json", {"name": "film"})
    code, out, sent = p.run("--script", "vo_script_fr.py", "--refresh")
    assert code == 1 and sent == 0 and "symbols" in out, "the same script with no variant on file is read as English"

    # a second script file: it may leave PLACED out, and a scene name that vo_script.py has too is refused
    p.write("film.json", {"name": "film", "variants": [{"lang": "fr", "script": "vo_script_fr.py"}]})
    p.write("vo_script_fr.py", VOICES + 'SCENES = {"voix": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}}\n' % french)
    code, out, sent = p.run("--script", "vo_script_fr.py", "--refresh")
    assert code == 0 and sent == 1, "a script given with --script need not name PLACED: " + out
    p.write("vo_script_fr.py", VOICES + 'SCENES = {"film": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}}\n' % french)
    before = p.state()
    code, out, sent = p.run("--script", "vo_script_fr.py")
    assert code == 1 and sent == 0 and '"film" is also in vo_script.py' in out and "film_ja" in out and p.state() == before, out
    code, out, sent = p.revoice("film", "--script", "vo_script_fr.py", "--hold")
    assert code == 1 and sent == 0 and '"film" is also in vo_script.py' in out and p.state() == before, "the re-voice tool refuses it too: " + out

    # the sign-off is kept per script file: signing the second-language script leaves the sign-off of vo_script.py in place
    p.write("qa.json", {"narration": {"require_signoff": "require"}})
    p.write("vo_script_fr.py", VOICES + 'SCENES = {"voix": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}}\n' % french)
    p.script()
    p.approve()
    code, out, sent = p.run("film")
    assert code == 0 and "narration sign-off: signed off by sample author" in out, out
    code, out, sent = p.run("--script", "vo_script_fr.py")
    assert code == 1 and sent == 0 and "no vo/script_approval.vo_script_fr.json" in out and "approve vo_script_fr.py --by" in out, \
        "the sign-off of vo_script.py does not sign another script file: " + out
    code, out, sent = p.revoice("voix", "hook", "--script", "vo_script_fr.py", "--hold", "--refresh")
    assert code == 1 and sent == 0 and "no vo/script_approval.vo_script_fr.json" in out, "the re-voice tool asks for the sign-off of the script it was given: " + out
    NL.approve(p.root, "a fluent reader", "human", "read aloud, in order", script=p.path("vo_script_fr.py"))
    code, out, sent = p.run("--script", "vo_script_fr.py")
    assert code == 0 and "narration sign-off: signed off by a fluent reader" in out, out
    code, out, sent = p.revoice("voix", "hook", "--script", "vo_script_fr.py", "--hold", "--refresh")
    assert code == 0 and sent == 1 and "narration sign-off: signed off by a fluent reader" in out, "and it voices the line once that script is signed: " + out
    code, out, sent = p.run("film")
    assert code == 0 and "narration sign-off: signed off by sample author" in out, "and signing it did not replace the sign-off of vo_script.py: " + out
    assert sorted(n for n in os.listdir(p.path("vo")) if n.startswith("script_approval")) == ["script_approval.json", "script_approval.vo_script_fr.json"]
    for rel in ("film.json", "qa.json", "vo_script_fr.py", "vo/script_approval.json", "vo/script_approval.vo_script_fr.json"):
        p.remove(rel)


def pronunciation(p: Project) -> None:
    line = "The SQL view joins Acme DX2 and AcmeQL."
    p.script(nb=line)
    code, out, sent = p.run()
    assert code == 0 and p.engine.sent[-2][0] == line, "without pronunciation.json the line is sent as written"
    plain = p.json("vo/film_words.json")["nb"]

    p.write("pronunciation.json", {"_doc": ["a tested lexicon"], "all": {"say": {"SQL": "S Q L", "Acme DX2": "Acme D X two"}, "bad_initial": ["three"]},
                                   "voices": {"<voice id>": {"say": {"view": "never used"}}}})
    code, out, sent = p.run()
    assert code == 0 and sent == 1 and p.engine.sent[-1][0] == "The S Q L view joins Acme D X two and AcmeQL.", p.engine.sent[-1]
    words = p.json("vo/film_words.json")["nb"]
    assert [w["w"] for w in words] == ["The", "SQL", "view", "joins", "Acme", "DX2", "and", "AcmeQL."], "the marks keep the written form"
    assert words[1] == {"t": 0.4, "d": 1.1, "w": "SQL"} and words[5] == {"t": 2.8, "d": 1.1, "w": "DX2"}, (words[1], words[5])
    assert [w["w"] for w in plain] == [w["w"] for w in words] and words[2]["t"] == 1.6, "the words after a spelled form keep the engine's times"
    assert "S Q L" not in p.read("scenes/timing_film.js") and "S Q L" not in p.read("vo/film_words.json")
    code, out, sent = p.run()
    assert code == 0 and sent == 0, "the spoken spelling is part of the signature: nothing is sent twice"
    # the narration check reads the line as it is sent: a written form that "say" covers for the voice is not a finding
    assert "narration" not in out, "no finding is counted for a written form that pronunciation.json spells for the voice: " + out
    p.write("qa.json", {"narration": {"require_signoff": "off"}})
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and "narration check: no failing finding in 3 phases" in out and p.engine.sent[-2][0] == "The S Q L view joins Acme D X two and AcmeQL.", \
        "where the check is enforced the line keeps its written form and is voiced in its spoken spelling: " + out
    # a form that only the glossary lists is not replaced by the generator, so it still fails, and the finding names both ways out
    p.write("glossary.json", {"spoken": {"AcmeQL": "Acme Q L"}})
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and "REFUSING: the narration check found 1 failing finding" in out and '"AcmeQL" in its display form' in out \
        and "write that spelling in the line" in out and 'pronunciation.json "say"' in out, out
    p.write("pronunciation.json", {"all": {"say": {"SQL": "S Q L", "Acme DX2": "Acme D X two", "AcmeQL": "Acme Q L"}}})
    code, out, sent = p.run("--refresh")
    assert code == 0 and p.engine.sent[-2][0] == "The S Q L view joins Acme D X two and Acme Q L.", "listed under say, the same form is sent as it is spelled: " + out
    p.remove("glossary.json")
    p.remove("qa.json")
    p.write("pronunciation.json", {"_doc": ["a tested lexicon"], "all": {"say": {"SQL": "S Q L", "Acme DX2": "Acme D X two"}, "bad_initial": ["three"]},
                                   "voices": {"<voice id>": {"say": {"view": "never used"}}}})
    code, out, sent = p.run()
    assert code == 0 and sent == 0, "back on the first lexicon nothing is sent: the take of that spelling is in the cache"
    # the generator and the narration check hold one rule for the spoken spelling of a line
    for text, say in (("The SQL view. NoSQL, SQL2 and sql stay.", {"SQL": "S Q L"}), ("Use the API.", {"API": "API", "": "x", "the": " "}),
                      ("Acme DX2 and DX2.", {"Acme DX2": "Acme D X two", "DX2": "D X two"}), ("Acme Data Cloud, and Data Cloud.", {"Data Cloud": "Acme Data Cloud"}),
                      ("3 depots use 30 kWh.", {"3": "three", "30": "thirty", "kWh": "kilowatt hours"})):
        assert NL.spoken_form(text, say) == G.spoken_form(text, say)[0], (text, NL.spoken_form(text, say), G.spoken_form(text, say)[0])

    # a spelling much longer than its written form: the take in place is still known as whole, without the cache
    p.write("pronunciation.json", {"all": {"say": {"kWh": "kilowatt hours"}}})
    p.script(nb="The depot uses kWh, and the yard too.")
    code, out, sent = p.run()
    words = p.json("vo/film_words.json")["nb"]
    assert code == 0 and p.engine.sent[-1][0] == "The depot uses kilowatt hours, and the yard too.", p.engine.sent[-1]
    assert [w["w"] for w in words] == ["The", "depot", "uses", "kWh,", "and", "the", "yard", "too."] and words[3] == {"t": 1.2, "d": 0.7, "w": "kWh,"}, words
    p.remove("vo/.cache")
    code, out, sent = p.run()
    assert code == 0 and sent == 0 and p.json("vo/film_words.json")["nb"] == words, "the take in place is judged by the line as it is written"

    # a voice's own entries, by its role or by the engine's voice name; a form that already stands in its spelling
    p.write("pronunciation.json", {"all": {"say": {"SQL": "S Q L"}},
                                   "voices": {"guide": {"say": {"SQL": "sequel"}}, "en-GB-AcmeOneNeural": {"say": {"Data Cloud": "Acme Data Cloud"}}}})
    p.script(hook="Acme Data Cloud holds the SQL view, and Data Cloud answers.", nb=line)
    code, out, sent = p.run()
    assert code == 0 and sorted(t for t, _ in p.engine.sent[-2:]) == [
        "Acme Data Cloud holds the S Q L view, and Acme Data Cloud answers.", "The sequel view joins Acme DX2 and AcmeQL."], p.engine.sent[-2:]
    hook = [w["w"] for w in p.json("vo/film_words.json")["hook"]]
    assert hook == ["Acme", "Data", "Cloud", "holds", "the", "SQL", "view,", "and", "Data", "Cloud", "answers."], hook

    # marks that cannot be matched to the line are kept as the engine gave them, with a note
    p.engine.tokens = lambda text: text.replace("S Q L", "ess-cue-ell").split()
    code, out, sent = p.run("--refresh")
    assert code == 0 and "film/hook: the word marks could not be matched to the written line" in out, out
    assert "ess-cue-ell" in [w["w"] for w in p.json("vo/film_words.json")["hook"]]
    p.engine.tokens = None

    # bad_initial: a line that opens on a word its voice garbles is refused, with the remedy
    p.write("pronunciation.json", {"all": {"bad_initial": ["Three"]}, "voices": {"guide": {"bad_initial": ["gate"]}}})
    p.script(hook="Three depots fell behind last week.", nb="Gate nine is closed.")
    before = p.state()
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and out.count("REFUSING") == 1 and p.state() == before, out
    assert 'film/hook starts with "Three"' in out and 'film/nb starts with "Gate"' in out and "put another word in front of it" in out, out
    p.script(hook="Last week three depots fell behind.", nb="The gate is closed.", close="Gate nine opens at six.")
    code, out, sent = p.run()
    assert code == 0 and sent == 3, "the same word later in the line, or at the start of another voice's line, passes"
    p.write("pronunciation.json", {"voices": {"en-GB-AcmeOneNeural": {"bad_initial": ["gate"]}}})
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and 'film/close starts with "Gate"' in out, "an entry under the engine's voice name applies to the roles cast with it"
    p.write("pronunciation.json", {"all": {"say": {"3": "three"}, "bad_initial": ["three"]}})
    p.script(hook="3 depots fell behind last week.")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and 'film/hook starts with "three"' in out, "the word the voice would say first is the one that is checked"

    # where the narration check is enforced it has read the same list, and its waiver holds here too
    p.write("pronunciation.json", {"all": {"bad_initial": ["three"]}})
    p.script(hook="Three depots fell behind last week.")
    p.write("qa.json", {"narration": {"require_signoff": "off"}})
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "REFUSING: the narration check found 1 failing finding" in out and "garbles at the start" in out, out
    p.write("qa.json", {"narration": {"require_signoff": "off", "waive": [{"rule": "unspeakable", "phase": "hook", "reason": "the picture is cut to this line"}]}})
    code, out, sent = p.run()
    assert code == 0 and sent == 2 and p.engine.sent[-2][0] == "Three depots fell behind last week.", out
    p.remove("qa.json")

    # a pronunciation.json that is there and cannot be read stops the run
    for content, needle in (('{"all": ', "pronunciation.json cannot be read"), ("[1, 2]", "it is not a JSON object"),
                            ({"all": {"say": ["SQL"]}}, 'all "say" is not a map'), ({"voices": {"guide": {"bad_initial": "three"}}}, 'voices "guide" "bad_initial" is not a list'),
                            ({"voices": ["guide"]}, '"voices" is not an object')):
        p.write("pronunciation.json", content)
        code, out, sent = p.run("--refresh")
        assert code == 1 and sent == 0 and needle in out, (needle, out)
    p.remove("pronunciation.json")
    p.script()
    code, out, sent = p.run("--refresh")
    assert code == 0 and sent == 3 and [t for t, _ in p.engine.sent[-3:]] == [HOOK, NB, CLOSE], "with the file gone nothing is changed"

    # the pieces, on their own
    assert G.spoken_form("The SQL view. NoSQL, SQL2 and sql stay.", {"SQL": "S Q L"}) == ("The S Q L view. NoSQL, SQL2 and sql stay.", [(4, 9, "SQL")])
    assert G.spoken_form("Use the API.", {"API": "API", "": "x", "the": " "}) == ("Use the API.", [])
    sent_text, replaced = G.spoken_form("Acme DX2 and DX2.", {"Acme DX2": "Acme D X two", "DX2": "D X two"})
    assert sent_text == "Acme D X two and D X two." and [w for _, _, w in replaced] == ["DX2", "DX2"], (sent_text, replaced)
    marks = [{"t": 0.0, "d": 0.2, "w": "Acme"}, {"t": 0.3, "w": "D"}, {"t": 0.5, "w": "X"}, {"t": 0.7, "w": "two"}, {"t": 1.0, "d": 0.2, "w": "and"},
             {"t": 1.3, "d": 0.1, "w": "D"}, {"t": 1.5, "d": 0.1, "w": "X"}, {"t": 1.7, "d": 0.3, "w": "two."}]
    back, matched = G.written_marks(marks, sent_text, replaced)
    assert matched and back == [{"t": 0.0, "d": 0.2, "w": "Acme"}, {"t": 0.3, "w": "DX2"}, {"t": 1.0, "d": 0.2, "w": "and"}, {"t": 1.3, "d": 0.7, "w": "DX2."}], back
    assert G.written_marks(marks[:3], sent_text, replaced) == (marks[:3], False), "marks that stop inside a spelled form are left alone"
    assert G.written_marks(marks, sent_text, []) == (marks, True)


def held_clock(p: Project) -> None:
    """A clock that tools/revoice.py --hold wrote is not worked out again by a plain run of the generator."""
    short = "The notebook counts the late loads."
    starts = lambda: [phase["start"] for phase in p.json("vo/film_phases.json")["phases"]]
    p.script()
    p.run()
    assert "held" not in p.json("vo/film_takes.json") and starts() == [0.1, 5.05, 9.9]
    p.script(nb=short)
    code, out, sent = p.revoice("film", "--hold")
    assert code == 0 and sent == 1 and p.json("vo/film_takes.json")["held"] is True and "The clock is held" in out, out
    assert starts() == [0.1, 5.05, 9.9] and p.json("vo/film_phases.json")["phases"][1]["dur"] == 2.4, "the shorter line left the later starts alone"
    held = p.state()
    code, out, sent = p.run()
    assert code == 0 and sent == 0 and "[film] its clock is held" in out and p.state() == held, out

    # a changed line, a changed list of phases and --refresh would each move it: refused before anything is sent
    p.script(nb="The notebook counts the late loads of the week.")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and out.count("REFUSING") == 1 and "film: nb changed" in out and "--reflow" in out and p.state() == held, out
    p.script(nb=short)
    p.write("vo_script.py", p.read("vo_script.py").replace('    {"name": "close"', '    {"name": "extra", "voice": "guide", "text": "One more line."},\n    {"name": "close"'))
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "film: its list of phases changed" in out and p.state() == held, out
    p.script(nb=short)
    code, out, sent = p.run("--refresh")
    assert code == 1 and sent == 0 and "film: --refresh would voice every line again" in out and p.state() == held, out

    # another scene of the script is voiced as usual, and the held one is left alone
    p.script(nb=short, scenes=', "outro": {"phases": [{"name": "o1", "voice": "narrator", "text": "The depot board is clear again."}]}')
    code, out, sent = p.run()
    assert code == 0 and sent == 1 and "[film] its clock is held" in out and "[outro] total=" in out, out
    assert all(p.state()[k] == held[k] for k in held), "no file of the held scene was touched"

    # --reflow, or the re-voice tool without --hold, gives the clock back to the script
    p.script(nb="The notebook counts the late loads of the week.")
    code, out, sent = p.run("film", "--reflow")
    assert code == 0 and sent == 1 and "held" not in p.json("vo/film_takes.json") and p.read("vo/film_phases.json") == FILM_PHASES_526, out
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and "held" not in out, "after --reflow the scene is a plain scene again"
    p.script(nb=short)
    code, out, sent = p.revoice("film", "--hold")
    assert code == 0 and p.json("vo/film_takes.json").get("held") is True
    p.script()
    held = p.state()
    code, out, sent = p.revoice("film")
    assert code == 2 and sent == 0 and "add --hold to keep it, or --reflow" in out and p.state() == held, "leaving --hold out by mistake moves nothing"
    code, out, sent = p.revoice("film", "--reflow")
    assert code == 0 and "held" not in p.json("vo/film_takes.json") and "no longer held" in out and p.read("vo/film_phases.json") == FILM_PHASES_526, out

    # narration made before v5.3, one line re-voiced on a held clock: the takes without a record are left alone and named
    p.remove("vo/film_takes.json")
    p.remove("vo/.cache")
    p.script(nb=short)
    code, out, sent = p.revoice("film", "nb", "--hold")
    assert code == 0 and sent == 1 and p.json("vo/film_takes.json") == {"scene": "film", "takes": {"nb": p.json("vo/film_takes.json")["takes"]["nb"]}, "held": True}
    held = p.state()
    code, out, sent = p.run()
    assert code == 0 and sent == 0 and "[film] its clock is held" in out and "no record of the take of hook, close" in out and p.state() == held, out
    p.script(nb="The notebook counts the late loads of the week.")
    code, out, sent = p.run()
    assert code == 1 and sent == 0 and "film: nb changed" in out and p.state() == held, out


def half_way(p: Project) -> None:
    """A run that stops while it replaces the files of a scene leaves "unfinished" in the record of takes, and the next
    run finishes it: the generator on a clock that is not held, tools/revoice.py on a held one."""
    short, first_line = "The notebook counts the late loads.", "Today the planner sees it first."
    made: list[Project] = []

    def project(**lines: str) -> Project:
        made.append(Project())
        made[-1].script(**lines)
        return made[-1]

    def copy(q: Project) -> Project:
        made.append(clone(q))
        return made[-1]

    def record(q: Project):
        return q.json("vo/film_takes.json")

    def stray(q: Project) -> list[str]:
        """Work files a stopped run left behind: there must be none."""
        return sorted(n for n in os.listdir(q.path("vo")) + os.listdir(q.path("vo/.cache")) if n.endswith(".tmp") or n.startswith("_track_"))

    def rest(files: dict[str, str]) -> dict[str, str]:
        return {rel: sha for rel, sha in files.items() if rel != "vo/film_takes.json"}

    def no_cache(q: Project) -> None:
        """vo/.cache deleted, as it may be at any time. The takes in it are gone; the rows count what is sent after it."""
        shutil.rmtree(q.path("vo/.cache"), ignore_errors=True)

    def old_narration() -> Project:
        """Narration made before v5.3: no record of its takes and no cache. One line of it has changed."""
        q = project()
        q.run()
        q.remove("vo/film_takes.json")
        no_cache(q)
        q.script(nb=short)
        return q

    def other_phase_only(q: Project, phase: str) -> None:
        """One run on the held clock that re-voices one phase and keeps every other take as it is, with the signature
        the record holds for it or with none. That is what a caller of install() and write_meta() does that reads the
        takes on record and not the list of unfinished phases."""
        def run() -> int:
            G.load_script()
            G.LEXICON = G.load_lexicon(q.root)
            spec, clock, marks, known = G.SCENES["film"], q.json("vo/film_phases.json"), q.json("vo/film_words.json"), record(q)["takes"]
            items = []
            for ph in spec["phases"]:
                if ph["name"] == phase:
                    voice = G.normalize_voice(G.VOICES[ph["voice"]])
                    items.append(LOOP.run_until_complete(G.take("film", phase, ph["voice"], ph["text"], voice, G.phase_speed(ph, voice))))
                else:
                    items.append({"audio": q.path("vo/film_%s.mp3" % ph["name"]), "words": marks[ph["name"]], "signature": known.get(ph["name"]), "kept": True})
            phases = [dict(old, dur=round(item["length"], 3)) if "length" in item else old for old, item in zip(clock["phases"], items)]
            words, takes = G.install("film", spec["phases"], items, [ph["start"] for ph in phases], clock["total"] + 0.6, held=True)
            G.write_meta("film", clock["total"], phases, words, emit_timing_js=True, takes=takes, held=True)
            return 0
        code, out, _ = q._call(run)
        assert code == 0, out

    stops = (("the swap of the take is refused (another program holds it open)", lambda: held_open("film_nb.mp3"), "PermissionError"),
             ("Ctrl-C after the take is in place", interrupted_after_place, "KeyboardInterrupt"),
             ("a stop before the clock is written", no_clock, "RuntimeError"),
             ("a stop after the clock and the word times, before the timing files", no_timing_files, "FileNotFoundError"))
    try:
        # the run that never stopped: what every finished run must equal
        p.script()
        p.run()
        first = bytes_of(p)
        p.script(nb=short)
        code, out, sent = p.revoice("film", "--hold")
        assert code == 0 and sent == 1, out
        want = bytes_of(p)
        assert list(record(p)) == ["scene", "takes", "held"] and record(p)["held"] is True, "a run that finishes leaves a record with no \"unfinished\" key"

        # a re-voice on a held clock that stops half way, at four places
        for label, how, error in stops:
            q = project()
            q.run()
            q.script(nb=short)
            with how():
                got = stopped_by(q.revoice, "film", "--hold")
            rec = record(q)
            assert got == error and rec.get("unfinished") == ["nb"] and list(rec["takes"]) == ["hook", "close"] and rec.get("held") is True and stray(q) == [], \
                (label, "the record says \"unfinished\": [nb], nb is off it, no work file is left", got, rec, stray(q))
            before = q.state()
            code, out, sent = q.run()
            assert code == 1 and sent == 0 and out.count("REFUSING") == 1 and "film: the last run stopped half way" in out \
                and "python tools/revoice.py film nb --hold finishes it" in out and q.state() == before, \
                (label, "the generator refuses, sends nothing, writes nothing and names the command", out)
            for args in (("film", "nb", "--hold"), ("film", "--hold")):           # the command the generator names, and the same with no phase named
                r = copy(q)
                code, out, sent = r.revoice(*args)
                assert code == 0 and sent == 0 and "nothing to re-voice" not in out and "unfinished" not in record(r) and bytes_of(r) == want, \
                    (label, args, "finishes the run from vo/.cache: every file is the one of a run that never stopped", out)
                code, out, sent = r.run()
                assert code == 0 and sent == 0 and "[film] its clock is held" in out and bytes_of(r) == want, (label, "the generator leaves the scene alone again", out)
            r = copy(q)
            no_cache(r)
            code, out, sent = r.revoice("film", "--hold")
            assert code == 0 and sent == 1 and r.engine.sent[-1][0] == short and "unfinished" not in record(r) and bytes_of(r) == want, \
                (label, "with vo/.cache deleted after the stop the line is sent once, and the files are the same", out)
            r = copy(q)
            code, out, sent = r.run("film", "--reflow")
            assert code == 0 and sent == 0 and "unfinished" not in record(r) and "held" not in record(r), \
                (label, "--reflow finishes it as well: the clock follows the script and is no longer held", out)

        # a run that replaces no take (--airs alone) and stops before the clock
        control = project()
        control.run()
        code, out, sent = control.revoice("film", "--hold", "--airs", "hook:0.2")
        assert code == 0 and sent == 0, out
        aired = bytes_of(control)
        q = project()
        q.run()
        with no_clock():
            got = stopped_by(q.revoice, "film", "--hold", "--airs", "hook:0.2")
        rec = record(q)
        assert got == "RuntimeError" and rec.get("unfinished") == [] and list(rec["takes"]) == ["hook", "nb", "close"] and rec.get("held") is True, \
            ("an --airs run that stops before the clock: the record says \"unfinished\": [] and keeps every take", got, rec)
        code, out, sent = q.run()
        assert code == 1 and sent == 0 and "film: the last run stopped half way" in out and "may not agree" in out \
            and "python tools/revoice.py film --hold finishes it, with the --airs of that run" in out, "the generator names the command and its --airs: " + out
        r = copy(q)
        code, out, sent = r.revoice("film", "--hold", "--airs", "hook:0.2")
        assert code == 0 and sent == 0 and "unfinished" not in record(r) and bytes_of(r) == aired, "that command finishes it: the files of a run that never stopped: " + out
        r = copy(q)
        code, out, sent = r.revoice("film", "--hold")
        assert code == 0 and sent == 0 and "nothing to re-voice" not in out and "as a run with --airs alone does" in out and "unfinished" not in record(r), \
            "with no --airs the tool names the run that stopped and finishes it: " + out
        assert mix_of(r.read("vo_film.mp3"))[1] == ["100", "5050", "9900"] and rest(bytes_of(r)) == rest(first) and record(r)["held"] is True, \
            "the track is mixed again at the starts the clock holds: every file but the record is as it was before the --airs run"

        # narration made before v5.3: a named re-voice that stops
        control = old_narration()
        code, out, sent = control.revoice("film", "nb", "--hold")
        assert code == 0 and sent == 1, out
        q = old_narration()
        with held_open("film_nb.mp3"):
            got = stopped_by(q.revoice, "film", "nb", "--hold")
        assert got == "PermissionError" and record(q) == {"scene": "film", "takes": {}, "held": True, "unfinished": ["nb"]}, \
            ("narration with no record: the record holds no take and says \"unfinished\": [nb]", got, record(q))
        code, out, sent = q.run()
        assert code == 1 and sent == 0 and "python tools/revoice.py film nb --hold finishes it" in out, out
        for args in (("film", "nb", "--hold"), ("film", "--hold")):
            r = copy(q)
            code, out, sent = r.revoice(*args)
            assert code == 0 and sent == 0 and record(r) == record(control) and list(record(r)) == ["scene", "takes", "held"] and bytes_of(r) == bytes_of(control), \
                (args, "finishes it: the files of a run that never stopped", out)

        # a phase that a stopped run left unfinished stays listed until a run puts its take on the record
        control = project()
        control.run()
        control.script(nb=short, close=first_line)
        code, out, sent = control.revoice("film", "--hold")
        assert code == 0 and sent == 2, out
        two = bytes_of(control)
        q = project()
        q.run()
        q.script(nb=short)
        with interrupted_after_place():
            stopped_by(q.revoice, "film", "--hold")
        q.script(nb=short, close=first_line)
        other_phase_only(q, "close")
        rec = record(q)
        assert rec.get("unfinished") == ["nb"] and list(rec["takes"]) == ["hook", "close"] and rec.get("held") is True, \
            ("a run that leaves the unfinished phase as it is keeps it listed", rec)
        code, out, sent = q.run()
        assert code == 1 and sent == 0 and "python tools/revoice.py film nb --hold finishes it" in out, "and the generator still refuses: " + out
        code, out, sent = q.revoice("film", "--hold")
        assert code == 0 and sent == 0 and "unfinished" not in record(q) and bytes_of(q) == two, "until a run puts its take on the record: " + out
        for more in (("close",), ("--airs", "hook:0.55")):                        # tools/revoice.py itself: the phase it is asked for, and the unfinished one
            q = project()
            q.run()
            q.script(nb=short)
            with interrupted_after_place():
                stopped_by(q.revoice, "film", "--hold")
            q.script(nb=short, close=first_line)
            code, out, sent = q.revoice("film", "--hold", *more)
            assert code == 0 and "unfinished" not in record(q) and bytes_of(q) == two, (more, "the unfinished phase is put in place too", out)

        # a clock that is not held: the generator finishes its own stopped run, and a stopped re-voice without --hold
        control = project()
        control.run()
        control.script(nb=short)
        control.run("film")
        plain = bytes_of(control)
        for label, how, error in stops:
            q = project()
            q.run()
            q.script(nb=short)
            with how():
                got = stopped_by(q.run, "film")
            rec = record(q)
            assert got == error and rec.get("unfinished") == ["nb"] and "held" not in rec and stray(q) == [], (label, "the generator's own run", got, rec, stray(q))
            code, out, sent = q.run("film")
            assert code == 0 and sent == 0 and "unfinished" not in record(q) and bytes_of(q) == plain, \
                (label, "the next run of the generator finishes it: nothing is sent, the files of a run that never stopped", out)
        q = project()
        q.run()
        q.script(nb=short)
        with held_open("film_nb.mp3"):
            got = stopped_by(q.revoice, "film")
        r = copy(q)
        code, out, sent = q.run("film")
        assert got == "PermissionError" and code == 0 and sent == 0 and bytes_of(q) == plain, ("a re-voice without --hold that stops is finished by the generator", got, out)
        code, out, sent = r.revoice("film")
        assert code == 0 and sent == 0 and "unfinished" not in record(r) and bytes_of(r) == plain, "and by the same command, run again: " + out

        # the track is open in another program (a player): no file of the scene changes, the record neither
        q = project()
        q.run()
        q.script(nb=short)
        q.revoice("film", "--hold")
        q.script(nb=short, close=first_line)
        before = bytes_of(q)
        with held_open("vo_film.mp3"):
            got = stopped_by(q.revoice, "film", "--hold")
        assert got == "PermissionError" and bytes_of(q) == before and "unfinished" not in record(q) and stray(q) == [], \
            ("a re-voice --hold whose track cannot be replaced: every file is as it was, the record too", got, record(q), stray(q))
        code, out, sent = q.run()
        assert code == 1 and sent == 0 and "film: close changed" in out and "stopped half way" not in out, "the generator refuses as for any changed line: " + out
        code, out, sent = q.revoice("film", "--hold")
        assert code == 0 and sent == 0 and bytes_of(q) == two, "the same command, run again, finishes: nothing is sent: " + out
        q = project()
        q.run()
        before = bytes_of(q)
        q.script(nb=short)
        with held_open("vo_film.mp3"):
            got = stopped_by(q.run, "film")
        same = bytes_of(q) == before
        code, out, sent = q.run("film")
        assert got == "PermissionError" and same and code == 0 and sent == 0 and bytes_of(q) == plain, \
            ("the generator's own run whose track cannot be replaced: nothing changed, and the next run finishes it", got, same, out)
        q = project()
        q.run()
        before = bytes_of(q)
        with held_open("vo_film.mp3"):
            got = stopped_by(q.revoice, "film", "--hold", "--airs", "hook:0.2")
        same = bytes_of(q) == before
        code, out, sent = q.revoice("film", "--hold", "--airs", "hook:0.2")
        assert got == "PermissionError" and same and code == 0 and bytes_of(q) == aired, \
            ("an --airs run whose track cannot be replaced: nothing changed, and the same command finishes", got, same, out)
        q = old_narration()
        before = bytes_of(q)
        with held_open("vo_film.mp3"):
            got = stopped_by(q.revoice, "film", "nb", "--hold")
        assert got == "PermissionError" and bytes_of(q) == before and not os.path.exists(q.path("vo/film_takes.json")), \
            ("narration with no record, the track cannot be replaced: no record is left behind", got, sorted(os.listdir(q.path("vo"))))

        # a placed segment
        control = project(placed=WALK % {"b4_at": "20.0"})
        control.run("walk")
        walk = bytes_of(control)
        q = project(placed=WALK % {"b4_at": "20.0"})
        with held_open("walk_b3.mp3"):
            got = stopped_by(q.run, "walk")
        rec = q.json("vo/walk_takes.json")
        assert got == "PermissionError" and rec.get("unfinished") == ["b1", "b2", "b3", "b4"] and rec["takes"] == {} and stray(q) == [], \
            ("a placed segment whose first run stops: every beat is listed as unfinished", got, rec)
        code, out, sent = q.run("walk")
        assert code == 0 and sent == 0 and "unfinished" not in q.json("vo/walk_takes.json") and bytes_of(q) == walk, "the next run finishes it from vo/.cache: " + out

        # a work file that cannot be written (a full disk) is not left behind either
        q = project()
        q.run()
        q.script(nb=short)
        with patch.object(G.shutil, "copyfile", side_effect=OSError(28, "stand-in: the disk is full")):
            got = stopped_by(q.run, "film")
        assert got == "OSError" and stray(q) == [] and record(q).get("unfinished") == ["nb"], ("a copy that fails leaves no work file", got, stray(q))

        # a run that changes nothing writes the bytes it wrote before, the record included
        q = project()
        q.run()
        before = bytes_of(q)
        code, out, sent = q.run()
        assert code == 0 and sent == 0 and bytes_of(q) == before == first, "a second run with no change leaves the same bytes in every file"
    finally:
        for q in made:
            q.close()


def script_file(p: Project) -> None:
    """--script: a name that is not a full path is a file of the project, wherever the generator is run from."""
    mine, other = "This is the line of the Acme project itself.", "This line belongs to another Acme project."
    scene = 'SCENES = {"extra": {"phases": [{"name": "hook", "voice": "narrator", "text": "%s"}]}}\n'
    p.script()
    p.write("vo_script_b.py", VOICES + scene % mine)
    elsewhere = os.path.realpath(tempfile.mkdtemp(prefix="vo_elsewhere_"))        # as the working folder is reported once it is entered
    decoy = os.path.join(elsewhere, "vo_script_b.py")
    with open(decoy, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(VOICES + scene % other)
    home = os.getcwd()
    try:
        os.chdir(elsewhere)
        code, out, sent = p.run("--script", "vo_script_b.py", "extra")
        assert code == 0 and sent == 1 and p.engine.sent[-1][0] == mine and G._same_file(G.SCRIPT, p.path("vo_script_b.py")), \
            "run from a folder that holds a script of the same name, the project's file is read and sent: " + out
        assert out.count("narration script:") == 1 and "the project's file" in out and "in the working folder is not read" in out and decoy in out, \
            "and one line names the file that was passed over: " + out
        os.rename(p.path("vo_script_b.py"), p.path("vo_script_b.bak"))
        code, out, sent = p.run("--script", "vo_script_b.py", "extra")
        assert code == 0 and sent == 1 and p.engine.sent[-1][0] == other and out.count("narration script:") == 1 and "(it is not in the project" in out and decoy in out, \
            "a name the project does not have is still read from the working folder, and its full path is printed: " + out
        code, out, sent = p.run("--script", "vo_script_c.py")
        assert code == 2 and sent == 0 and "no narration script at " + p.path("vo_script_c.py") in out, "a name in neither folder is reported at its place in the project: " + out
        os.rename(p.path("vo_script_b.bak"), p.path("vo_script_b.py"))
        code, out, sent = p.run("--script", decoy, "extra")
        assert code == 0 and out.count("narration script:") == 1 and "(it is not in the project" in out and G._same_file(G.SCRIPT, decoy), \
            "a full path outside the project is read as given, and named: " + out
        os.chdir(p.root)
        code, out, sent = p.run("--script", "vo_script_b.py", "extra")
        read = G.SCRIPT
        code2, out2, _ = p.run("film")
        assert code == 0 and "narration script:" not in out and G._same_file(read, p.path("vo_script_b.py")) \
            and code2 == 0 and "narration script:" not in out2 and G._same_file(G.SCRIPT, p.path("vo_script.py")), \
            "from the project folder, and with no --script, no such line is printed: " + out + out2
        p.write("drafts/vo_script_d.py", VOICES + scene % other)
        os.chdir(p.path("drafts"))
        code, out, sent = p.run("--script", "vo_script_d.py", "extra")
        assert code == 0 and "narration script:" not in out and G._same_file(G.SCRIPT, p.path("drafts/vo_script_d.py")), \
            "a draft in a folder under the project is still read from there when the project has no file of that name: " + out
        p.write("drafts/vo_script_b.py", VOICES + scene % other)
        code, out, sent = p.run("--script", "vo_script_b.py", "extra")
        assert code == 0 and G._same_file(G.SCRIPT, p.path("vo_script_b.py")) and out.count("narration script:") == 1 and "is not read" in out, \
            "and when both have one the project's is read and the draft that was passed over is named: " + out
        os.chdir(elsewhere)
        code, out, sent = p.revoice("extra", "hook", "--script", "vo_script_b.py", "--hold", "--refresh")
        assert code == 0 and sent == 1 and p.engine.sent[-1][0] == mine and "in the working folder is not read" in out, \
            "tools/revoice.py --script --project, run from the other folder, reads the project's file too: " + out
    finally:
        os.chdir(home)
        shutil.rmtree(elsewhere, ignore_errors=True)


def build_refusal(p: Project) -> None:
    """build_film.py does not build a film from narration that a run left unfinished. narration_unfinished() is its
    question: the sentence that stops the build, or None. The file is imported from a project folder the way
    scripts/test_film_compatibility.py imports it. No film is built here."""
    short = "The notebook counts the late loads."
    p.script()
    p.run()
    p.write("film.json", {"name": "film"})
    shutil.copy2(SCRIPTS / "film" / "build_film.py", p.path("build_film.py"))
    builder = load_build(p.path("build_film.py"))

    def ask(*names: str, **more):
        return builder.narration_unfinished(p.root, list(names or ("film",)), **more)

    # a run that finished leaves no such key; a project made before v5.3 has no such file
    assert list(p.json("vo/film_takes.json")) == ["scene", "takes"] and ask() is None, "the record of a run that finished: the build goes on"
    p.remove("vo/film_takes.json")
    assert ask() is None and ask("film", "film_ja") is None, "no record of takes, as in a project made on 5.2.6: the build goes on"

    # a record that cannot be read is no record, as the generator reads it
    for content in ('{"scene": "film", "takes": {"hook": ', '["unfinished"]', '"unfinished"', ""):
        p.write("vo/film_takes.json", content)
        assert ask() is None, "a record that cannot be read does not stop the build: %r" % content
    with open(p.path("vo/film_takes.json"), "wb") as handle:
        handle.write(b'{"scene": "film", "unfinished": ["nb\xff"]}')                     # not the encoding of the record
    assert ask() is None
    p.remove("vo/film_takes.json")
    os.makedirs(p.path("vo/film_takes.json"))                                             # a folder of that name
    assert ask() is None
    p.remove("vo/film_takes.json")
    p.write("vo/film_takes.json", '{"scene": "film", "takes": {"hook": ')
    code, out, sent = p.run()
    assert code == 0 and sent == 0 and list(p.json("vo/film_takes.json")) == ["scene", "takes"], "the generator reads that record as no record too: " + out

    # a run of the generator that stops half way, on a clock that is not held
    p.script(nb=short)
    with held_open("film_nb.mp3"):
        stopped_by(p.run, "film")
    said = ask()
    assert said == ("REFUSING: a narration run of film stopped half way and left nb unfinished (vo/film_takes.json), so its track, its word "
                    "times and its timing files may be of different lines. python gen_vo_multivoice.py film finishes it (on a held clock, "
                    "python tools/revoice.py film --hold does)."), said
    assert ask("film_ja", "film") == said and ask("film_ja") is None, "a scene is asked for by its name"
    code, out, sent = p.run("film")
    assert code == 0 and sent == 0 and ask() is None, "the command the sentence names finishes the run, and the build goes on: " + out

    # a re-voice on a held clock that stops half way
    p.script(nb="The notebook counts every late load.")
    with held_open("film_nb.mp3"):
        stopped_by(p.revoice, "film", "--hold")
    said = ask()
    assert said == ("REFUSING: a narration run of film stopped half way and left nb unfinished (vo/film_takes.json), so its track, its word "
                    "times and its timing files may be of different lines. Its clock is held: python tools/revoice.py film --hold finishes it "
                    "(on a clock that is not held, python gen_vo_multivoice.py film does)."), said
    code, out, sent = p.run("film")
    assert code == 1 and sent == 0 and "python tools/revoice.py film nb --hold finishes it" in out, "the generator names the same tool for that record: " + out

    # the build itself asks once, before it reads the clock, and stops with that one line. The copy is loaded under the
    # name a script has when it is run. It cannot get further than its first lines: the clock is made unreadable for
    # this row, so a build that did not stop here would end on that file, and no program can be started from it
    clock = p.read("vo/film_phases.json")
    p.write("vo/film_phases.json", '{"total": ')
    started = AssertionError("the build went on and started a program")
    with patch.object(sys, "argv", ["build_film.py"]), patch.object(subprocess, "run", side_effect=started), patch.object(subprocess, "Popen", side_effect=started):
        try:
            load_build(p.path("build_film.py"), "__main__")
            raise AssertionError("the build did not stop on narration that a run left unfinished")
        except SystemExit as stop:
            assert stop.code == said and "\n" not in stop.code, stop.code
    p.write("vo/film_phases.json", clock)
    assert load_build(p.path("build_film.py")).NAME == "film", "an import is not a build: qa_film.py and tools/span.py import the file as before"
    code, out, sent = p.revoice("film", "--hold")
    assert code == 0 and sent == 0 and ask() is None, "the command the sentence names finishes the run, and the build goes on: " + out

    # a run with --airs alone replaces no take: no phase is listed, and the sentence says to give the --airs again
    with no_clock():
        stopped_by(p.revoice, "film", "--hold", "--airs", "hook:0.2")
    said = ask()
    assert said == ("REFUSING: a narration run of film that replaced no take stopped half way (vo/film_takes.json says \"unfinished\" and "
                    "lists no phase), so its track, its clock and its timing files may not agree. Its clock is held: python tools/revoice.py film "
                    "--hold finishes it, with the --airs of that run (on a clock that is not held, python gen_vo_multivoice.py film does)."), said
    code, out, sent = p.revoice("film", "--hold", "--airs", "hook:0.2")
    assert code == 0 and ask() is None, out

    # the record is read as the generator reads it: a listed name that is not text, or that the record also holds a take
    # for, is not a phase the run left unfinished; a list that is not a list names none
    p.write("vo/film_takes.json", {"scene": "film", "takes": {"hook": "a"}, "unfinished": ["hook", 7, "nb"]})
    assert "left nb unfinished" in ask() and "python gen_vo_multivoice.py film finishes it" in ask()
    p.write("vo/film_takes.json", {"scene": "film", "takes": {}, "held": True, "unfinished": True})
    assert "that replaced no take" in ask() and "with the --airs of that run" in ask()

    # a second-language build reads two scenes, and its own lines may be in another script file: the commands name it
    p.write("vo/film_ja_takes.json", {"scene": "film_ja", "takes": {}, "unfinished": ["hook", "nb"]})
    said = ask("film_ja", scripts={"film_ja": "vo_script_ja.py"})
    assert said == ("REFUSING: a narration run of film_ja stopped half way and left hook, nb unfinished (vo/film_ja_takes.json), so its track, "
                    "its word times and its timing files may be of different lines. python gen_vo_multivoice.py --script vo_script_ja.py film_ja "
                    "finishes it (on a held clock, python tools/revoice.py film_ja --script vo_script_ja.py --hold does)."), said
    assert "--script" not in ask("film_ja") and ask("film_ja", scripts={"film_ja": "vo_script.py"}) == ask("film_ja", scripts={"film_ja": None}) == ask("film_ja"), \
        "a scene of vo_script.py gets no --script"
    said = ask("film", "film_ja")
    assert said.count("REFUSING: ") == 1 and "\n" not in said and "a narration run of film that replaced no take" in said \
        and "does). Also, a narration run of film_ja stopped half way and left hook, nb unfinished" in said, "two scenes are named in the one line: " + said

    # the second-language build (--variant) reads the narration of the film and of its own scene, and asks for both. The
    # project gets a second scene in a script of its own, voiced by the stand-in, and tools/lang_clock.py, which that
    # build needs. As above the copy is loaded under the name of a script that is run, and no program can be started
    for rel in ("vo/film_takes.json", "vo/film_ja_takes.json"):
        p.remove(rel)
    p.script()
    p.run()
    second = '''SCENES = {"film_ja": {"gap": 0.45, "pad": 0.10, "phases": [
    {"name": "hook", "voice": "narrator", "text": "In the second language the line about the gate comes first."},
    {"name": "nb", "voice": "guide", "text": "%s"},
    {"name": "close", "voice": "narrator", "text": "The line about the planner closes the second language."},
]}}
'''
    p.write("vo_script_ja.py", VOICES + second % "The line about the notebook follows it.")
    code, out, sent = p.run("--script", "vo_script_ja.py", "film_ja")
    assert code == 0 and sent == 3, out
    p.write("vo_script_ja.py", VOICES + second % "The notebook line is shorter here.")
    with held_open("film_ja_nb.mp3"):
        stopped_by(p.run, "--script", "vo_script_ja.py", "film_ja")
    said = ask("film", "film_ja", scripts={"film_ja": "vo_script_ja.py"})
    assert said == ("REFUSING: a narration run of film_ja stopped half way and left nb unfinished (vo/film_ja_takes.json), so its track, its word "
                    "times and its timing files may be of different lines. python gen_vo_multivoice.py --script vo_script_ja.py film_ja finishes it "
                    "(on a held clock, python tools/revoice.py film_ja --script vo_script_ja.py --hold does)."), said
    p.write("film.json", {"name": "film", "variants": [{"lang": "ja", "script": "vo_script_ja.py"}]})
    p.write("scenes/film.html", '<script src="timing_film.js"></script>\n')
    os.makedirs(p.path("tools"))
    shutil.copy2(SCRIPTS / "film" / "tools" / "lang_clock.py", p.path("tools/lang_clock.py"))

    def variant_build() -> str:
        """The line that stops build_film.py --variant ja in this project."""
        loaded = sys.modules.get("lang_clock")
        with patch.object(sys, "argv", ["build_film.py", "--variant", "ja"]), patch.object(subprocess, "run", side_effect=started), \
                patch.object(subprocess, "Popen", side_effect=started):
            try:
                load_build(p.path("build_film.py"), "__main__")
            except SystemExit as stop:
                return stop.code
            finally:
                sys.modules.pop("lang_clock", None)                               # the copy of the project, imported by the build
                if loaded is not None:
                    sys.modules["lang_clock"] = loaded
        raise AssertionError("the second-language build did not stop on narration that a run left unfinished")

    assert variant_build() == said, "its own scene, with the script file of that scene in both commands"
    code, out, sent = p.run("--script", "vo_script_ja.py", "film_ja")
    assert code == 0 and sent == 0 and ask("film", "film_ja") is None, "the command the sentence names finishes that run too: " + out
    p.write("vo/film_takes.json", dict(p.json("vo/film_takes.json"), unfinished=[]))
    said = variant_build()
    assert said == ask("film", "film_ja") and said.startswith("REFUSING: a narration run of film that replaced no take stopped half way"), \
        "the narration of the source film stops that build as well: " + said

    # the generator's own refusal names the script file of such a scene, so that the command it prints can be run as it is
    p.write("vo_script_ja.py", VOICES + second % "The notebook line is short.")
    with held_open("film_ja_nb.mp3"):
        stopped_by(p.revoice, "film_ja", "--script", "vo_script_ja.py", "--hold")
    code, out, sent = p.run("--script", "vo_script_ja.py", "film_ja")
    assert code == 1 and sent == 0 and "python tools/revoice.py film_ja nb --script vo_script_ja.py --hold finishes it" in out, \
        "the command the generator names for a scene of another script file carries --script: " + out
    code, out, sent = p.revoice("film_ja", "nb", "--script", "vo_script_ja.py", "--hold")
    assert code == 0 and sent == 0 and "unfinished" not in p.json("vo/film_ja_takes.json"), "and that command, as printed, finishes the run: " + out


def single_voice(p: Project) -> None:
    """gen_vo.py, the older flow: the pass over the beats, and whole takes when tts_providers.py is beside it."""
    config = types.ModuleType("demo_config")
    config.BEATS, config.VOICE, config.RATE = [], "en-GB-AcmeOneNeural", "+2%"
    with patch.dict(sys.modules, {"demo_config": config}):
        sys.modules.pop("gen_vo", None)
        import gen_vo
    sys.modules.pop("gen_vo", None)
    line = "Acme Freight moves nine hundred loads a day."
    whole = (3.6, [(0.4 * i, 0.3, word.strip(".")) for i, word in enumerate(line.split())])
    cut = (3.6, whole[1][:3])

    class Communicate:
        takes: list[tuple[float, list[tuple[float, float, str]]]] = []
        asked: list[tuple[str, str, str]] = []

        def __init__(self, text, voice, rate="+0%", boundary="SentenceBoundary"):
            Communicate.asked.append((text, voice, rate))

        async def stream(self):
            seconds, marks = Communicate.takes.pop(0)
            for offset, length, word in marks:
                yield {"type": "WordBoundary", "offset": int(offset * 1e7), "duration": int(length * 1e7), "text": word}
            yield {"type": "audio", "data": b"%.3f" % seconds}

        async def save(self, path):
            with open(path, "wb") as handle:
                handle.write(b"saved as before")

    def run(beats, takes=(), rate="+2%", providers=TP):
        gen_vo.BEATS, gen_vo.RATE, gen_vo.HERE, gen_vo.VO_DIR = beats, rate, p.root, p.path("v1")
        Communicate.takes, Communicate.asked = list(takes), []
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch.object(gen_vo, "_providers", return_value=providers), \
                patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=Communicate)}), \
                patch.object(TP, "audio_duration", side_effect=lambda path: float(Path(path).read_bytes())), \
                patch.object(TP, "RETRY_BACKOFF_S", 0):
            try:
                asyncio.run(gen_vo.main())
                code = 0
            except SystemExit as stop:
                code = 1
                out.write(str(stop.code))
        return code, out.getvalue(), len(Communicate.asked)

    beats = [{"id": "setup", "vo": line}, {"id": "silent"}, {"id": "question-1", "vo": "  " + line + "  "}]
    code, out, asked = run(beats, [whole, whole])
    assert code == 0 and asked == 2 and Communicate.asked[0] == (line, "en-GB-AcmeOneNeural", "+2%"), out
    assert out.splitlines() == ["wrote " + os.path.join("v1", "setup.mp3"), "skip silent (no vo text)", "wrote " + os.path.join("v1", "question-1.mp3")], out
    assert sorted(os.listdir(p.path("v1"))) == ["question-1.mp3", "setup.mp3"]
    code, out, asked = run(beats[:1], [cut, whole])
    assert code == 0 and asked == 2 and "retry 1 for setup.mp3" in out, "a cut-off take is asked for again"
    with open(p.path("v1/setup.mp3"), "wb") as handle:
        handle.write(b"the take in place")
    code, out, asked = run(beats[:1], [cut, cut, cut, cut])
    assert code == 1 and asked == 4 and "REFUSING: setup: the take is still not the whole line" in out, out
    assert Path(p.path("v1/setup.mp3")).read_bytes() == b"the take in place" and sorted(os.listdir(p.path("v1"))) == ["question-1.mp3", "setup.mp3"]
    # the pass over the beats, before the first request
    code, out, asked = run([{"id": "a", "vo": line}, {"id": "a", "vo": line}, {"id": "b/c", "vo": line}, {"vo": line}, {"id": "d", "vo": 7}, "beat"], rate="2%")
    assert code == 1 and asked == 0 and out.count("REFUSING") == 1, out
    for needle in ("RATE '2%' must be a signed percentage", 'the id "a" is used twice', "the id 'b/c' cannot be a file name",
                   "beat 4: the id None cannot be a file name", 'beat "d": vo must be text', "beat 6 is not a dictionary"):
        assert needle in out, (needle, out)
    assert gen_vo.structure_problems([{"id": "setup", "vo": line}, {"id": "outro", "vo": None}], "en-GB-AcmeOneNeural", "-5%") == []
    assert gen_vo.structure_problems({}, "", "+2%") == ['VOICE must name a voice, for example "en-US-AndrewNeural"', "BEATS must be a list of beats"]
    # without tts_providers.py beside it: the take is written as before v5.3, and one line says it was not checked
    code, out, asked = run(beats[:1], providers=None)
    assert code == 0 and Path(p.path("v1/setup.mp3")).read_bytes() == b"saved as before" and out.count("not checked for completeness") == 1, out


def retry_line(p: Project) -> None:
    """A take that is asked for again is named by its scene and phase, as before v5.3, not by its place in the cache."""
    line = "Acme Freight moves nine hundred loads a day."
    marks = [(0.4 * i, 0.3, word.strip(".")) for i, word in enumerate(line.split())]

    class Communicate:
        takes = [(3.6, marks[:3]), (3.6, marks)]

        def __init__(self, text, voice, rate="+0%", boundary="SentenceBoundary"):
            pass

        async def stream(self):
            seconds, words = Communicate.takes.pop(0)
            for offset, length, word in words:
                yield {"type": "WordBoundary", "offset": int(offset * 1e7), "duration": int(length * 1e7), "text": word}
            yield {"type": "audio", "data": b"TAKE %.3f" % seconds}

    G.use_project(p.root)
    G.render_voice, G.dur, G.LEXICON = TP.render_voice, fake_dur, None
    out = io.StringIO()
    with contextlib.redirect_stdout(out), patch.dict(sys.modules, {"edge_tts": SimpleNamespace(Communicate=Communicate)}), \
            patch.object(TP, "audio_duration", side_effect=fake_dur), patch.object(TP, "RETRY_BACKOFF_S", 0):
        item = LOOP.run_until_complete(G.take("film", "hook", "narrator", line, TP.normalize_voice(("en-GB-AcmeOneNeural", "+0%")), "+0%"))
    assert item["sent"] and item["length"] == 3.6 and len(item["words"]) == 8, item
    assert "retry 1 for film_hook.mp3: the word marks hold 16" in out.getvalue(), out.getvalue()
    assert sorted(os.listdir(p.path("vo/.cache"))) == [item["signature"] + ".json", item["signature"] + ".mp3"], "the work file is gone"


def held(p: Project) -> None:
    old = {"a": {"name": "a", "start": 0.1, "dur": 2.0}, "b": {"name": "b", "start": 2.5, "dur": 3.0}, "c": {"name": "c", "start": 6, "dur": 1.5}}
    same = {"a": 2.0, "b": 3.0, "c": 1.5}
    phases, over = RV.held_clock(["a", "b", "c"], old, same, 7.5, {})
    assert phases == list(old.values()) and over == [] and phases[2]["start"] == 6 and isinstance(phases[2]["start"], int), "values are written back as they were read"
    phases, over = RV.held_clock(["a", "b", "c"], old, dict(same, a=2.44), 7.5, {})
    assert over == [], "0.05 s into the next phase is within the generator's own tolerance"
    phases, over = RV.held_clock(["a", "b", "c"], old, dict(same, a=2.46, c=1.6), 7.5, {})
    assert [(a, b, round(s, 2)) for a, b, s in over] == [("a", "b", 0.06), ("c", None, 0.1)], over
    phases, over = RV.held_clock(["a", "b", "c"], old, dict(same, a=2.9), 7.5, {"a": 0.25})
    assert [p_["start"] for p_ in phases] == [0.1, 3.25, 6] and [(a, b, round(s, 2)) for a, b, s in over] == [("b", "c", 0.25)], (phases, over)

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = RV.selftest()
    assert code == 0 and "revoice.py selftest: PASS" in out.getvalue(), out.getvalue()[-1500:]
    sys.modules.pop("vo_script", None)


def with_ffmpeg() -> str:
    """One run of the generator and of the re-voice tool on real audio files, made and measured by ffmpeg."""
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        return "skipped: ffmpeg and ffprobe are not installed"
    saved = {key: getattr(G, key) for key in ("render_voice", "dur", "build_track", "radioize")}
    root = tempfile.mkdtemp(prefix="vo_generator_ffmpeg_")
    sent = []

    async def tone(text, voice, speed, path, tries=4):
        """A stand-in voice that makes real audio: 0.25 s a word plus a short tail, one mark a word."""
        tokens = text.split()
        sent.append(text)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=330:duration=%.3f" % (0.25 * len(tokens) + 0.2),
                        "-c:a", "libmp3lame", "-q:a", "6", path], check=True)
        words = [{"t": round(0.25 * i, 3), "d": 0.2, "w": word} for i, word in enumerate(tokens)]
        TP.check_take(text, words, TP.audio_duration(path))
        return words

    def call(runner):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            try:
                code = runner()
            except SystemExit as stop:
                code = 1
                out.write(str(stop.code))
        return code, out.getvalue()

    def script(nb):
        with open(os.path.join(root, "vo_script.py"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write(VOICES + '''SCENES = {"film": {"gap": 0.4, "pad": 0.1, "phases": [
    {"name": "hook", "voice": "narrator", "text": "%s"},
    {"name": "nb", "voice": "guide", "radio": True, "pause": 0.5, "text": "%s"},
    {"name": "close", "voice": "narrator", "text": "%s"},
]}}
PLACED = {}
''' % (HOOK, nb, CLOSE))

    def digest(rel):
        with open(os.path.join(root, *rel.split("/")), "rb") as handle:
            return hashlib.sha256(handle.read()).hexdigest()

    try:
        G.render_voice = tone
        G.use_project(root)
        script(NB)
        code, out = call(lambda: asyncio.run(G.main([])))
        assert code == 0 and len(sent) == 3, out
        clock = json.load(open(os.path.join(root, "vo", "film_phases.json")))
        measured = [round(TP.audio_duration(os.path.join(root, "vo", "film_%s.mp3" % ph["name"])), 3) for ph in clock["phases"]]
        assert [ph["dur"] for ph in clock["phases"]] == measured and all(2.0 < d < 4.0 for d in measured), (clock, measured)
        track = TP.audio_duration(os.path.join(root, "vo_film.mp3"))
        assert abs(track - (clock["total"] + 0.6)) < 0.15, (track, clock["total"])
        first = {rel: digest(rel) for rel in ("vo/film_hook.mp3", "vo/film_nb.mp3", "vo/film_close.mp3", "vo/film_phases.json", "vo/film_words.json", "vo_film.mp3")}
        code, out = call(lambda: asyncio.run(G.main([])))
        assert code == 0 and len(sent) == 3 and {rel: digest(rel) for rel in first} == first, "a second run sends nothing and writes the same bytes"
        script("The notebook counts the late loads.")
        code, out = call(lambda: RV.main(["film", "--hold", "--project", root]))
        after = json.load(open(os.path.join(root, "vo", "film_phases.json")))
        assert code == 0 and len(sent) == 4 and "every start is held" in out, out
        assert [ph["start"] for ph in after["phases"]] == [ph["start"] for ph in clock["phases"]] and after["total"] == clock["total"]
        assert after["phases"][1]["dur"] < clock["phases"][1]["dur"] and after["phases"][0] == clock["phases"][0] and after["phases"][2] == clock["phases"][2]
        assert digest("vo/film_hook.mp3") == first["vo/film_hook.mp3"] and digest("vo/film_close.mp3") == first["vo/film_close.mp3"]
        assert digest("vo/film_nb.mp3") != first["vo/film_nb.mp3"]
        assert abs(TP.audio_duration(os.path.join(root, "vo_film.mp3")) - track) < 0.05, "the track keeps its length on a held clock"
        return "ran with ffmpeg"
    finally:
        for key, value in saved.items():
            setattr(G, key, value)
        sys.modules.pop("vo_script", None)
        shutil.rmtree(root, ignore_errors=True)


def main() -> None:
    saved = {key: getattr(G, key) for key in ("render_voice", "dur", "build_track", "radioize", "PROJECT", "VO_DIR", "SCENE_DIR", "CACHE_DIR",
                                              "VOICES", "SCENES", "PLACED", "SCRIPT", "LEXICON")}
    for name in ("load_rows", "load_config", "lint", "report", "check_approval", "approval_mode", "check_cues", "gather_cues", "approve"):
        assert callable(getattr(NL, name)), f"narration_lint.{name} is what the generator calls"
    assert G.TAKES_API == 1 and callable(RV.load_generator)
    beside = sorted(os.listdir(SCRIPTS))
    try:
        for check in (structure, as_before, narration, pronunciation, held_clock, half_way, script_file, build_refusal, single_voice, retry_line, held):
            project = Project()
            try:
                check(project)
            finally:
                project.close()
        for key, value in saved.items():
            setattr(G, key, value)
        note = with_ffmpeg()
    finally:
        for key, value in saved.items():
            setattr(G, key, value)
        sys.modules.pop("vo_script", None)
        LOOP.close()
    assert sorted(os.listdir(SCRIPTS)) == beside, "the generators left nothing beside themselves"
    print(f"The narration generators and the re-voice tool are valid ({note}).")


if __name__ == "__main__":
    main()
