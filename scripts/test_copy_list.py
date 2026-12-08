#!/usr/bin/env python3
"""The copy lists of the three scaffold commands against the files of the plugin.

A new project gets its files from the copy steps of commands/new-film.md, commands/new-broll.md and
commands/new-demo.md. A file that a workstream adds and nobody lists is missing from every new project, and the
first sign is a gate that fails for a reason nobody recognises. This test reads the copy steps and holds them to
the tree:

  - every source a copy step names exists;
  - every file directly under scripts/film/ and scripts/film/templates/ is named in new-film.md, or is listed
    below as a file that stays in the plugin, with the reason;
  - every folder under scripts/film/ is copied, every film template is named, and the list of libs after
    `lib/*.js` is the list of files in lib/;
  - a folder copied by a pattern (`gates/*.py`) holds nothing the pattern leaves behind;
  - every file beside the voice generators is named by at least one of the three commands;
  - a command that copies a script also copies what that script loads from its own folder.

It also holds the files of the kit to the kit's own hygiene patterns. A share pack made with --with-source carries
the authored files of a project and is refused when one of them matches a pattern under "hygiene_patterns" of the
project's qa.json. A new project gets those files and that qa.json from the plugin, so a match among them refuses
the pack on every new project: no file that commands/new-film.md copies into the set the pack carries matches a
pattern of qa.example.json.

    python scripts/test_copy_list.py

Standard library only. Nothing is written.
"""

from __future__ import annotations

import fnmatch
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "demo-video-builder" / "scripts"
FILM = SCRIPTS / "film"
COMMANDS = ROOT / "commands"
EXPORT = FILM / "tools" / "export.py"
QA_EXAMPLE = FILM / "qa.example.json"
sys.dont_write_bytecode = True                                    # the export tool is loaded as a module: nothing is written beside it

# Files that stay in the plugin and are read from there: pattern -> why a project does not get a copy.
PLUGIN_ONLY = {
    "scenes_*_demo.html": "an example scene of one lib, opened from the plugin folder",
    "templates/skin_tokens.example.json": "the shape tools/brand_kit.py writes; a project gets its tokens from that tool",
}
# Named in the copy list so that nobody copies them: the file -> what a project has in its place.
NOT_COPIED = {
    "templates/media.example.jsonl": "tools/ledger.py adopt writes the real ledger",
    "templates/pronunciation.example.json": "a film gets pronunciation.json only with entries somebody tested",
}
# Folders the tree may hold that are never part of a project.
LEFT_OUT = {"__pycache__", "node_modules", "sfx"}                 # sfx: sounds that audio/sfx_synth.py writes
# Files the tree may hold for a moment that are no part of the plugin (.gitignore names them): what an editor or a
# tool leaves beside the file it is writing, and compiled Python.
PASSING = ("*.tmp", "*.tmp.*", "*.pyc")
# What a script loads from its own folder: a command that copies the first copies the others too.
NEEDS = {
    "gen_vo_multivoice.py": ("tts_providers.py", "narration_lint.py"),
    "gen_vo.py": ("tts_providers.py",),
    "credit.py": ("colour.py",),
    "build.py": ("colour.py",),
    "render_scene.js": ("colour.py",),
    "render_bookend.js": ("colour.py",),
}
STEP = re.compile(r"^\s*\d+[a-z]?\.\s")
SOURCE_ROOT = re.compile(r"`\$\{CLAUDE_PLUGIN_ROOT\}/skills/demo-video-builder/scripts(/film)?/`")
ARROW = re.compile(r"`([^`$]+)`\s*→\s*`([^`]+)`")                 # `a file of the plugin` → `its place in the project`
# The file types the hygiene scan of a share pack reads. The scan is a part of share_pack() in tools/export.py and
# cannot be called alone, so the check below searches the same way and holds this list to the tool's own line.
SCANNED = (".md", ".json", ".srt", ".vtt", ".ass", ".py", ".js", ".html", ".txt", ".jsonl")


def copy_steps(name: str) -> list[tuple[Path, str]]:
    """(the folder a step copies from, the text of the step) for every numbered step of a command file that copies
    from the plugin's scripts folder."""
    steps: list[list[str]] = []
    for line in (COMMANDS / name).read_text(encoding="utf-8").splitlines():
        if STEP.match(line):
            steps.append([line])
        elif steps:
            steps[-1].append(line)
    found = []
    for lines in steps:
        root = SOURCE_ROOT.search(lines[0])
        if root and "copy" in lines[0].lower():
            found.append((FILM if root.group(1) else SCRIPTS, "\n".join(lines)))
    return found


def named(text: str) -> set[str]:
    """Every name a step writes between backticks outside a remark in round brackets, without a project prefix.
    A name that stands only in a remark (`x.py` stays beside ...) is said about a file, it is not a copy of it."""
    names, depth = set(), 0
    for index, part in enumerate(text.split("`")):
        if index % 2:                                              # between two backticks: a name
            if depth == 0:
                names.add(part.replace("$0/", ""))
        else:                                                      # the words around the names: follow the round brackets
            for letter in part:
                depth = depth + 1 if letter == "(" else max(0, depth - 1) if letter == ")" else depth
    return names


def files_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_file() and not any(fnmatch.fnmatch(p.name, pattern) for pattern in PASSING))


def folders_in(folder: Path) -> list[Path]:
    return sorted(p for p in folder.iterdir() if p.is_dir() and p.name not in LEFT_OUT)


def stays(rel: str) -> bool:
    return any(fnmatch.fnmatch(rel, pattern) for pattern in PLUGIN_ONLY)


def files_below(folder: Path) -> list[Path]:
    """Every file of a folder that is copied whole, the files of its subfolders included."""
    return files_in(folder) + [path for sub in folders_in(folder) for path in files_below(sub)]


def film_project() -> dict[str, list[Path]]:
    """The files of a new film project: the path in the project -> the files of the plugin that the copy steps of
    commands/new-film.md put there. A file that is copied alone can have several: the default, and the file of the
    same name in each film template, which is copied over the default."""
    project: dict[str, list[Path]] = {}
    alone: dict[str, str] = {}                                     # the name of a file copied alone -> its path in the project
    for base, text in copy_steps("new-film.md"):
        arrows = ARROW.findall(text)
        for source, target in arrows:
            origin, place = base / source, target.replace("$0/", "").rstrip("/")
            if "*" in source and origin.parent.is_dir():           # `lib/*.js` → `scenes/lib/`: the files of the folder that the pattern names
                for path in files_in(origin.parent):
                    if fnmatch.fnmatch(path.name, origin.name):
                        project.setdefault(f"{place}/{path.name}", []).append(path)
            elif origin.is_dir():                                  # `looks/` → `looks/`: the folder with everything below it
                for path in files_below(origin):
                    project.setdefault(f"{place}/{path.relative_to(origin).as_posix()}", []).append(path)
            elif origin.is_file():
                project.setdefault(place, []).append(origin)
                alone[Path(place).name] = place
        for name in sorted(named(text) - {name.replace("$0/", "") for arrow in arrows for name in arrow}):
            if name and (base / name).is_file():                   # named without an arrow: copied under its own name
                project.setdefault(name, []).append(base / name)
    for folder in folders_in(FILM / "templates" / "films"):        # a film template: its files are copied over the defaults of the same names
        for path in files_in(folder):
            if path.name in alone:
                project[alone[path.name]].append(path)
    return project


def share_pack_hygiene() -> tuple[list[str], str]:
    """(what fails, what was read). Every file of a new film project that a share pack made with --with-source
    carries is searched with every hygiene pattern of qa.example.json, the way the scan of the pack searches.
    tools/export.py says what the pack carries (SOURCE_SET, without what SHARE_NEVER names) and how qa.json goes
    into it (packed_qa: without the patterns that match their own text)."""
    spec = importlib.util.spec_from_file_location("kit_export", EXPORT)
    export = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(export)
    failures: list[str] = []
    if f"endswith({SCANNED!r})" not in EXPORT.read_text(encoding="utf-8"):
        failures.append(f"{EXPORT.relative_to(ROOT).as_posix()}: the hygiene scan of share_pack() does not read the file types that this "
                        f"test lists as SCANNED; bring the list in line with the tool")
    patterns = json.loads(QA_EXAMPLE.read_text(encoding="utf-8")).get("hygiene_patterns", {})
    carried = [entry.rstrip("/") for entry in export.SOURCE_SET]   # a file by its name, a folder with everything below it
    read = 0
    for rel, sources in sorted(film_project().items()):
        if not any(rel == entry or rel.startswith(entry + "/") for entry in carried) or export.SHARE_NEVER.match(rel) or not rel.endswith(SCANNED):
            continue
        for path in sources:
            read += 1
            body = path.read_text(encoding="utf-8", errors="replace")
            if rel == "qa.json":                                   # the copy the pack carries and its scan reads
                body = export.packed_qa(json.loads(body))[0] or body
            for name, pattern in patterns.items():
                hits = [match.group(0) for match in re.finditer(pattern, body, re.I)]
                if hits:
                    more = f" and {len(hits) - 1} more" if len(hits) > 1 else ""
                    failures.append(f"{path.relative_to(ROOT).as_posix()}: the hygiene pattern \"{name}\" of qa.example.json matches {hits[0][:40]!r}{more}. "
                                    f"A new project carries the file as {rel}, where it refuses a share pack made with --with-source")
    return failures, f"{read} files read with {len(patterns)} patterns"


def main() -> None:
    failures: list[str] = []
    checked = 0
    steps = {name: copy_steps(name) for name in ("new-film.md", "new-broll.md", "new-demo.md")}
    for name, found in steps.items():
        if not found:
            failures.append(f"commands/{name}: no numbered step copies from the plugin's scripts folder")

    # every source that a step names in front of an arrow exists
    for name, found in steps.items():
        for base, text in found:
            for source in re.findall(r"`([^`$]+)`\s*→", text):
                if "*" in source:
                    continue
                checked += 1
                if not (base / source).exists():
                    failures.append(f"commands/{name}: `{source}` is not in {base.relative_to(ROOT).as_posix()}/")

    film_steps = [text for base, text in steps["new-film.md"] if base == FILM]
    beside_steps = [text for base, text in steps["new-film.md"] if base == SCRIPTS]
    film_text = "\n".join(film_steps)
    film_names = named(film_text)

    # the files directly under scripts/film/ and under templates/
    for path in files_in(FILM) + files_in(FILM / "templates"):
        rel = path.relative_to(FILM).as_posix()
        checked += 1
        if stays(rel):
            if rel in film_names:
                failures.append(f"commands/new-film.md copies `{rel}`, which this test lists as a file that stays in the plugin")
        elif rel in NOT_COPIED:
            continue                                               # held by the two checks below
        elif rel not in film_names:
            failures.append(f"scripts/film/{rel} is not in the copy list of commands/new-film.md: add it to step 2 (outside a remark "
                            f"in round brackets), or to PLUGIN_ONLY in this test with the reason")
    for rel in NOT_COPIED:
        if not re.search(r"NOT copy `%s`" % re.escape(rel), film_text):
            failures.append(f"commands/new-film.md does not say `do NOT copy` for `{rel}` ({NOT_COPIED[rel]})")
        if re.search(r"`%s`\s*→" % re.escape(rel), film_text):
            failures.append(f"commands/new-film.md copies `{rel}`: {NOT_COPIED[rel]}")

    # the folders: each one is copied, and a pattern leaves nothing of the folder behind
    patterns = {}
    for source in re.findall(r"`([^`$]+)`\s*→", film_text):       # what stands in front of an arrow: `gates/*.py`, `tools/*`, `skins/`
        match = re.fullmatch(r"(\w+)/(\*(?:\.\w+)?)?", source)
        if match:
            patterns[match.group(1)] = match.group(2) or ""
    for folder in folders_in(FILM):
        checked += 1
        if folder.name == "templates":
            continue
        if folder.name not in patterns:
            failures.append(f"scripts/film/{folder.name}/ is not in the copy list of commands/new-film.md")
            continue
        pattern = patterns[folder.name]
        if pattern:                                                # `gates/*.py`, `tools/*`: the files of the folder, not its subfolders
            behind = [p.name for p in files_in(folder) if not fnmatch.fnmatch(p.name, pattern)] + [p.name + "/" for p in folders_in(folder)]
            if behind:
                failures.append(f"commands/new-film.md copies `{folder.name}/{pattern}`, which leaves behind: {', '.join(behind)}")

    # the film templates and the libs, by name
    for folder in folders_in(FILM / "templates" / "films"):
        checked += 1
        if not re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(folder.name), film_text):
            failures.append(f"the film template {folder.name} is not named in the copy list of commands/new-film.md")
    libs = re.search(r"`lib/\*\.js`[^()]*\(all of them:([^)]*)\)", film_text)
    on_disk = {p.stem for p in files_in(FILM / "lib") if p.suffix == ".js"}
    if not libs:
        failures.append("commands/new-film.md: the list of libs after `lib/*.js` (all of them: ...) was not found")
    else:
        listed = set(re.findall(r"[\w-]+", libs.group(1)))
        checked += len(on_disk)
        if listed != on_disk:
            failures.append(f"commands/new-film.md: the list of libs differs from scripts/film/lib/: not listed {sorted(on_disk - listed)}, "
                            f"listed and not there {sorted(listed - on_disk)}")

    # the files beside the voice generators: the film flow names its five, and every file is named by some command
    beside_names = named("\n".join(beside_steps))
    for needed in ("gen_vo_multivoice.py", "tts_providers.py", "narration_lint.py", "credit.py", "requirements.txt"):
        checked += 1
        if needed not in beside_names:
            failures.append(f"commands/new-film.md does not copy `{needed}` from the scripts folder")
    everywhere = set().union(*(named(text) for found in steps.values() for base, text in found if base == SCRIPTS))
    for path in files_in(SCRIPTS) + files_in(SCRIPTS / "scenes"):
        rel = path.relative_to(SCRIPTS).as_posix()
        checked += 1
        if rel not in everywhere:
            failures.append(f"scripts/{rel} is not copied by any of the three scaffold commands")

    # a command that copies a script copies what the script loads from its own folder
    for name, found in steps.items():
        names = set().union(*(named(text) for _, text in found)) if found else set()
        whole_tools = "tools/*" in names
        for script, others in NEEDS.items():
            if script not in names:
                continue
            for other in others:
                checked += 1
                has = other in names or f"film/tools/{other}" in names or (whole_tools and (FILM / "tools" / other).exists())
                if not has:
                    failures.append(f"commands/{name} copies `{script}` and not `{other}`, which that script looks for in its own folder")

    # the files of a new film project that a share pack carries, against the hygiene patterns of the kit
    hits, read = share_pack_hygiene()
    failures += hits

    if failures:
        raise SystemExit("\n".join(failures))
    print(f"The copy lists of the three scaffold commands name every file a new project needs ({checked} names checked).")
    print(f"No file that a share pack carries from a new film project matches a hygiene pattern of qa.example.json ({read}).")


if __name__ == "__main__":
    main()
