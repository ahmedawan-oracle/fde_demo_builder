#!/usr/bin/env python3
"""One reading of figures and of absolute words, wherever the wording of a film is checked.

tools/wording_sheet.py is the home of the number reader (digits and number words) and of the absolute word lists.
The claims rows of QA (gates/claims_gate.py) import it. narration_lint.py cannot: it is copied beside the voice
generator and runs before a project has a tools folder, so it holds a copy of the reader and of the lists. This
test holds the copy to its home and the gate to the home reader:

  - the word lists are equal;
  - every line of PHRASES gives the same figures, the same absolute words of the same kind and the same atoms;
  - the qa.json switch for sweeping words is read the same way;
  - on one small project the claims rows and the narration check name the same absolute words at the same level,
    with the same claims, glossary and label texts covering them, and the row `absolutes` fails exactly when the
    narration check fails on an absolute;
  - the gate loads tools/wording_sheet.py, and no other file of the scripts defines a reader or a list of its own.

Every comparison is one side against the other on the same input, never against a result written down in this
file. A change to the reader therefore passes when both files were changed alike and fails when only one was.
A new reading case belongs in PHRASES.

    python scripts/test_wording_readers.py

Standard library only. Fictional lines; the project lives in a temporary folder that is removed.
"""

from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "skills" / "demo-video-builder" / "scripts"
FILM = SCRIPTS / "film"
SHEET = FILM / "tools" / "wording_sheet.py"
LINT = SCRIPTS / "narration_lint.py"
GATE = FILM / "gates" / "claims_gate.py"
sys.dont_write_bytecode = True

# Lines that hold only sweeping words (no claim to stand above everything): the row `absolutes` warns on them.
SWEEPING_ONLY = [
    "Every crane is checked on all nine berths, always, and a truck is never late.",
    "Nobody waits at the gate and nothing is lost, at all, after all, all right.",
    "All week and all night, above all, in all, once and for all, first of all.",
    "Every planner reads every row, and all of them sign the plan.",
]
PHRASES = [
    # figures in words
    "Seven of the thirty cranes ran hot, and one hundred and seven loads left late.",
    "Twenty-three trucks, a hundred and five pallets and three thousand two hundred boxes.",
    "Three point two million rows, zero point seven one seconds, eleven eighty-seven.",
    "The forty-second minute, the three hundred and fifth run and the twenty-first berth.",
    "A dozen crews, thousands of rows, half the time, twice a week and a third of the orders.",
    "No one counted them one by one; one of the planners did, one at a time, and one better one.",
    "Double-click the row, then double check the nine berths.",
    "Eight eighty, six forty-two and twenty twenty-six are read as they are said.",
    # figures in digits
    "It took 1:04 on the first run and 2:51 on the second, for 1,284 orders.",
    "About 3.2M litres and $2k later, 15.2 % of the loads and 70 s on the clock.",
    "B2B, v2, Q3 and MP4 are names; 10x, 34 times and 3 × 4 are figures.",
    "The fund holds $12B, 3.2M rows, 7K users, 4bn events and €9 a load.",
    # the possessive of a spelled number, a capital letter after digits (the letter of a name, or a scale) and a
    # currency word
    "Bay twelve's lights stay on, and the nine's are off.",
    "Bay twelve's lights",
    "The truck waits at Stand 12B, Unit 7M, Gate 4B, Platform 9T and Level 2K.",
    "Stand 12B is closed",
    "Unit 7M reports",
    "It cost $12B",
    "a fund of 3.5B",
    "It costs twelve pounds, 12 dollars, 9 euros and £3 a load.",
    "forty pounds a month",
    # a list of names that a label opens, in the singular or the plural, and what keeps its scale beside it
    "Stands 12B and 14B are closed, and Gates 3A, 4B and 5M are open.",
    "Bays 7K to 9K, Stand 12B or 14B, and Shelves 2K, 3K, and 4T.",
    "Units 7M shipped, Seats 12M sold, and Stand 12B and $14B or 3.5B.",
    "Unit 1,284 and 7K orders, Stand 12B plus 14B, Stands 12B; 14B.",
    "Stand 12B, 4pm and 14B; GATES 3A AND 12AB; Stands\u00a012B and\u00a014B.",
    "Thirty-four times faster, 34 times, three times a week.",
    # a spoken identifier and the word zero
    "Dock zero nine left, pump zero nine, zero copies and zero point five.",
    "Zero late trucks, and berth four zero two is free.",
    # a claim to stand above everything else
    "It is the first platform to do it, the only one, and the fastest.",
    "The world's first, first of its kind, and the first carrier to plan a berth by sailing.",
    "Only Acme does this. It only reads. Only after approval does it write.",
    "The best plan, at best a guess, best practice and the next-best berth.",
    "The most advanced yard, the most recent run and most of the trucks.",
    "It is guaranteed: instantly, in real time, real-time, within seconds, in seconds.",
    "One hundred percent sure, a hundred per cent, 100% sure, and two hundred percent more.",
    "What do I check first? The first alert came at six. An instant payment cleared.",
    # wordings that a claim, a words entry, a glossary name or a label text covers
    "Acme Instant Pay clears the load, and all names are fictional.",
    "The answer came back in forty seconds, within seconds of the question, always.",
] + SWEEPING_ONLY
CLAIMS = {
    "claims": [
        {"phrase": "It is the first platform to do it", "source": "a public register, read in March"},
        {"phrase": "Every crane is checked on all nine berths", "source": ""},
    ],
    "values": {"ready": {"value": 40, "unit": "s", "source": "runs/take2.log line 3"}, "loads": 107},
    "numbers": [{"text": "1,284 orders", "file": "runs/a.txt", "line": 1, "contains": "1284"}],
    "words": [
        {"text": "within seconds of the question", "source": "the recorded run"},
        {"text": "always"},
        {"text": "Nobody waits at the gate", "source": "the yard planner"},
    ],
    "not_claims": ["one by one", "forty-second minute"],
}
GLOSSARY = {"terms": [{"name": "Acme Instant Pay", "short": "Instant Pay"}], "spoken": {"B2B": "B two B"}}
LABELS = {"synthetic_data": "all names are fictional", "rebuilt_interface": False}
SWITCHES = [{}, {"absolutes": {}}, {"absolutes": "fail"}] + [{"absolutes": {"sweeping": v}} for v in ("fail", "Fail", " FAIL ", "warn", "Warn", "error", True, None)]
OWN_READER = re.compile(r"(?m)^(?:def\s+(?:find_numbers|find_absolutes)\b|(?:ABSOLUTES|ABSOLUTE_IDIOMS|SWEEPING)\s*=)")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def project(folder: Path, lines: list[str], qa: dict) -> None:
    """A film project that says `lines`, one phase a line, with the claims, the glossary and the labels above."""
    phases = [{"name": f"p{i + 1:02d}", "voice": "narrator", "text": text} for i, text in enumerate(lines)]
    script = 'VOICES = {"narrator": ("voice-a", "+0%")}\n' + "SCENES = {\"film\": {\"gap\": 0.4, \"phases\": %r}}\nPLACED = {}\n" % (phases,)
    (folder / "vo_script.py").write_text(script, encoding="utf-8")
    (folder / "claims.json").write_text(json.dumps(CLAIMS), encoding="utf-8")
    (folder / "glossary.json").write_text(json.dumps(GLOSSARY), encoding="utf-8")
    (folder / "film.json").write_text(json.dumps({"name": "film", "glossary": "glossary.json", "labels": LABELS}), encoding="utf-8")
    (folder / "qa.json").write_text(json.dumps(qa), encoding="utf-8")


def sheet_verdicts(sheet, folder: Path) -> list[tuple[str, str, str]]:
    """(phase, word, level) of every absolute word the claims rows find outside a sourced wording. A word said twice
    in a phase is listed once: the claims rows report each place, the narration check each word of a sentence, and
    the places themselves are compared line by line in main()."""
    result = sheet.review(str(folder))
    phase = {row["id"]: row.get("phase") for row in result["rows"]}
    return sorted({(phase[f["row"]], f["raw"].lower(), "fail" if f["sev"] == "fail" else "warn")
                   for f in result["findings"] if f["kind"] == "absolute" and f["row"]})


def lint_verdicts(lint, folder: Path) -> list[tuple[str, str, str]]:
    """The same list from the narration check."""
    result = lint.lint(lint.load_rows(str(folder / "vo_script.py")), lint.load_config(str(folder)))
    return sorted({(f["phase"], f["word"].lower(), "fail") for f in result["fails"] if f["rule"] == "absolute"}
                  | {(f["phase"], f["word"].lower(), "warn") for f in result["warns"] if f["rule"] == "absolute"})


def main() -> None:
    for path in (SHEET, LINT, GATE):
        assert path.exists(), f"{path.relative_to(ROOT).as_posix()} is missing: the readers cannot be compared"
    sheet = load("_wording_sheet_under_test", SHEET)
    lint = load("_narration_lint_under_test", LINT)
    gate = load("_claims_gate_under_test", GATE)

    # the lists
    for name in ("ABSOLUTES", "ABSOLUTE_IDIOMS", "SWEEPING"):
        assert getattr(sheet, name) == getattr(lint, name), f"{name} differs between tools/wording_sheet.py and narration_lint.py"
    assert sheet.ABSOLUTES and sheet.SWEEPING, "the absolute word lists are empty"

    # the readers, line by line
    differences = []
    figures = absolutes = 0
    for line in PHRASES:
        ours = [(t["s"], t["e"], t["raw"], tuple(t["vals"]), t["kind"], t["step"]) for t in lint.find_numbers(line)]
        theirs = [(t["s"], t["e"], t["raw"], tuple(t["vals"]), t["kind"], t["step"]) for t in sheet.find_numbers(line)]
        if ours != theirs:
            differences.append(f"figures in {line!r}\n    narration_lint.py:       {ours}\n    tools/wording_sheet.py:  {theirs}")
        figures += len(theirs)
        ours = [(a["s"], a["e"], a["word"], a["raw"], a["kind"]) for a in lint.find_absolutes(line)]
        theirs = [(a["s"], a["e"], a["word"], a["raw"], a["kind"]) for a in sheet.find_absolutes(line)]
        if ours != theirs:
            differences.append(f"absolute words in {line!r}\n    narration_lint.py:       {ours}\n    tools/wording_sheet.py:  {theirs}")
        absolutes += len(theirs)
        if lint.atomize(line) != sheet.atomize(line):
            differences.append(f"atoms of {line!r}\n    narration_lint.py:       {lint.atomize(line)}\n    tools/wording_sheet.py:  {sheet.atomize(line)}")
    assert not differences, "narration_lint.py and tools/wording_sheet.py read these lines differently:\n  " + "\n  ".join(differences)
    assert figures >= 40 and absolutes >= 20, f"the lines hold too little to compare ({figures} figures, {absolutes} absolute words)"

    # the switch
    for block in SWITCHES:
        ours = lint.load_config(str(ROOT / "no-such-project"), None, {}, block)["sweeping"]
        assert ours == sheet.sweeping_mode(block)[0], f"qa.json {block!r}: narration_lint.py reads {ours!r}, tools/wording_sheet.py {sheet.sweeping_mode(block)[0]!r}"

    # the verdicts, on a project: which absolute words are outside a sourced wording, and whether each fails or warns
    work = Path(tempfile.mkdtemp(prefix="wording_readers_"))
    try:
        for label, lines, qa in (("every line", PHRASES, {}), ("every line, strict", PHRASES, {"absolutes": {"sweeping": "fail"}}),
                                 ("sweeping words only", SWEEPING_ONLY, {}), ("sweeping words only, strict", SWEEPING_ONLY, {"absolutes": {"sweeping": "fail"}})):
            folder = work / re.sub(r"\W+", "_", label)
            folder.mkdir()
            project(folder, lines, qa)
            theirs, ours = sheet_verdicts(sheet, folder), lint_verdicts(lint, folder)
            assert theirs, f"{label}: the claims rows found no absolute word, so nothing was compared"
            only_sheet = [v for v in theirs if v not in ours]
            only_lint = [v for v in ours if v not in theirs]
            assert ours == theirs, (f"{label}: the claims rows and the narration check disagree on the absolute words outside a sourced wording\n"
                                    f"  only tools/wording_sheet.py: {only_sheet}\n  only narration_lint.py:      {only_lint}")
            # the gate reads with the home reader, and its row fails exactly when the narration check fails on an absolute
            tool = gate._tool(str(folder))
            assert Path(tool.__file__).resolve() == SHEET.resolve(), f"gates/claims_gate.py loaded {tool.__file__}, not tools/wording_sheet.py"
            rows = {name: (ok, detail) for name, ok, detail in gate.run({"project": str(folder)})}
            assert set(rows) == set(gate.GATE_NAMES) and "not configured" not in rows["absolutes"][1], (label, rows)
            fails = any(level == "fail" for _, _, level in ours)
            assert rows["absolutes"][0] == (not fails), (f"{label}: the row `absolutes` {'passes' if rows['absolutes'][0] else 'fails'} "
                                                         f"and the narration check {'fails' if fails else 'does not fail'} on an absolute: {rows['absolutes'][1]}")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    assert not work.exists(), "the temporary projects were not removed"

    # one reader and one copy: no other script defines a number reader or a list of absolute words
    second = sorted(path.relative_to(SCRIPTS).as_posix() for path in SCRIPTS.rglob("*.py")
                    if "__pycache__" not in path.parts and path not in (SHEET, LINT)
                    and OWN_READER.search(path.read_text(encoding="utf-8", errors="replace")))
    assert not second, f"these files define a number reader or a list of absolute words of their own: {second}"

    print(f"Figures and absolute words are read alike by tools/wording_sheet.py, narration_lint.py and the claims gate "
          f"({len(PHRASES)} lines, {figures} figures, {absolutes} absolute words, 4 projects).")


if __name__ == "__main__":
    main()
