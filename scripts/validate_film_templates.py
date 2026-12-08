#!/usr/bin/env python3
"""Check that each production-film template is internally scaffoldable.

Two things are held for every template in templates/films/: every `- clip:` of its STORYBOARD.md names a clip of its
clips.json, and every `- vo:` bullet is a quoted example line followed by one <...> note, with the example lines passing
the narration check (narration_lint.py) in the register and genre the template's film.json names.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = (
    ROOT
    / "skills"
    / "demo-video-builder"
    / "scripts"
    / "film"
    / "templates"
    / "films"
)
SCRIPTS = ROOT / "skills" / "demo-video-builder" / "scripts"


def narration_lint():
    """narration_lint.py, loaded by path: it sits beside the voice generator, outside any package."""
    path = SCRIPTS / "narration_lint.py"
    if not path.exists():
        return None
    spec = importlib.util.spec_from_file_location("narration_lint_for_templates", path)
    module = importlib.util.module_from_spec(spec)
    keep = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = keep
    return module


def narration_failures(template: Path, lint) -> list[str]:
    """Every vo: bullet is a quoted example line followed by one <...> note, and the lines pass the narration check in
    the register and genre the template's film.json names, with the example glossary and no waiver."""
    failures: list[str] = []
    film = json.loads((template / "film.json").read_text(encoding="utf-8"))
    glossary = json.loads((TEMPLATES.parent / "glossary.example.json").read_text(encoding="utf-8"))
    beats: list[dict] = []
    beat = None
    for line in (template / "STORYBOARD.md").read_text(encoding="utf-8").splitlines():
        if re.match(r"## Beat \d+", line):
            beat = {}
            beats.append(beat)
        elif line.startswith("## "):
            beat = None
        elif beat is not None:
            found = re.match(r"- (phase|voice|vo):\s*(.*)$", line)
            if found and found.group(1) not in beat:
                beat[found.group(1)] = found.group(2).strip()
    spoken = []
    for index, beat in enumerate(beats, 1):
        found = re.fullmatch(r'"([^"<>]+)"\s+<[^<>]+>', beat.get("vo", ""))
        if not found:
            failures.append(f"{template.name}: beat {index:02d}: vo: is not a quoted example line followed by one <...> note")
            continue
        spoken.append({"scene": "film", "phase": beat.get("phase", f"b{index:02d}"), "voice": beat.get("voice", ""), "text": found.group(1)})
    if lint is not None and spoken:
        result = lint.lint(spoken, {"register": film.get("register"), "genre": film.get("genre"), "glossary": glossary, "labels": film.get("labels")})
        for finding in result["fails"]:
            failures.append(f"{template.name}: narration {finding['rule']} in {finding.get('phase') or 'the film'}: {finding['why']}")
    return failures


def main() -> None:
    failures: list[str] = []
    overrides = TEMPLATES.parent / "captions_overrides.example.json"
    if json.loads(overrides.read_text(encoding="utf-8")) != {}:
        failures.append("captions_overrides.example.json must be an empty JSON object")
    lint = narration_lint()
    if lint is None:
        failures.append("skills/demo-video-builder/scripts/narration_lint.py not found: the example narration cannot be checked")
    for template in sorted(path for path in TEMPLATES.iterdir() if path.is_dir()):
        clips_path = template / "clips.json"
        storyboard_path = template / "STORYBOARD.md"
        clips = json.loads(clips_path.read_text(encoding="utf-8"))
        invalid = [index for index, clip in enumerate(clips) if not isinstance(clip, dict) or not clip.get("name")]
        if invalid:
            failures.append(f"{template.name}: clips without names at indexes {invalid}")
        names = {clip.get("name") for clip in clips if isinstance(clip, dict) and clip.get("name")}
        referenced = set(
            re.findall(
                r"(?mi)^[ \t]*[-*][ \t]*clip[ \t]*:[ \t]*([^ \t\r\n#]+)",
                storyboard_path.read_text(encoding="utf-8"),
            )
        )
        if not referenced:
            failures.append(f"{template.name}: STORYBOARD.md has no '- clip:' references")
        missing = sorted(referenced - names)
        if missing:
            failures.append(f"{template.name}: undefined clips: {', '.join(missing)}")
        failures.extend(narration_failures(template, lint))

    if failures:
        raise SystemExit("\n".join(failures))
    print("Film template clip references are valid, and the example narration of each template passes the narration check.")


if __name__ == "__main__":
    main()
