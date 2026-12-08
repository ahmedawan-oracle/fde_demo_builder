#!/usr/bin/env python3
"""Deterministic checks for the narration lint, its QA gate, the glossary template and the writing reference.

Fictional lines only. No speech is synthesized, nothing is sent anywhere, and nothing is left on disk.
"""

from __future__ import annotations

import contextlib
import html
import importlib.util
import io
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "demo-video-builder"
SCRIPTS = SKILL / "scripts"
sys.dont_write_bytecode = True
sys.path.insert(0, str(SCRIPTS))
sys.path.insert(0, str(SCRIPTS / "film" / "gates"))

import narration_lint as NL  # noqa: E402
import narration_gate as NG  # noqa: E402


def rows(*lines: tuple[str, str]) -> list[dict[str, object]]:
    return [
        {"scene": "film", "phase": f"p{i + 1}", "voice": voice, "text": text, "caption": None, "draft": False,
         "silent": None, "kind": "scene"}
        for i, (voice, text) in enumerate(lines)
    ]


def quiet(function) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = function()
    return code, out.getvalue()


def main() -> None:
    # what the voice generator, the QA gate and the release check call
    for name in ("load_rows", "lint", "fingerprint", "approve", "check_approval", "approval_mode", "approval_file", "compare",
                 "gather_cues", "check_cues", "waive_findings", "spoken_form"):
        assert callable(getattr(NL, name)), f"narration_lint.{name} is missing"
    assert NG.GATE_NAMES == ["narration lint", "narration devices", "narration terms", "narration signoff"]
    assert all(len(name) <= 18 for name in NG.GATE_NAMES)

    # the device budgets: boardroom, product, showreel
    assert NL.REGISTERS == ("boardroom", "product", "showreel")
    assert NL.BUDGETS == {
        "fragment_run": (1, 2, 2), "slogan": (0, 0, 1), "contrast_pair": (1, 2, 2), "triad": (0, 1, 1),
        "self_question": (0, 0, 0), "stacked_close": (1, 1, 2), "echo_line": (0, 0, 1), "run_up": (0, 0, 0),
        "hype_word": (0, 0, 0),
    }
    assert set(NL.MEMO) >= {"same_start", "flat_run", "backfill", "comma_chain", "page_syntax", "label_colon",
                            "third_person_pitch", "no_ask", "close_on_stopwatch", "few_joiners"}

    # lines told as the standard asks pass in every register; the statement of who decides is their one contrast
    told = rows(
        ("narrator", "At Acme Freight, a late container is usually found when the truck is already at the gate."),
        ("narrator", "This is the yard map in Acme Console, and berth four is marked amber."),
        ("planner", "Which containers will miss the evening sailing?"),
        ("assistant", "Six containers are at risk, and two of them are on berth four."),
        ("narrator", "Acme Assistant does not decide. The yard planner moves a crane to berth four."),
        ("narrator", "This evening the six containers sailed, and the trucks left the gate on time."),
    )
    for register in NL.REGISTERS:
        result = NL.lint(told, {"register": register, "verbatim_voices": ["planner", "assistant"]})
        assert set(result) >= {"fails", "warns", "counts", "budget"}
        assert not result["fails"], (register, result["fails"])
        assert result["budget"]["contrast_pair"]["count"] == 1 and not result["budget"]["contrast_pair"]["over"]
        # nothing else is said about these lines, in any register: a showreel that is not a pitch is not asked for an invitation
        assert [f["rule"] for f in result["warns"]] == [], (register, result["warns"])

    # advert cadence fails on the line, with the scene, the phase, the rule and the words
    advert = rows(("narrator", "The yard kept moving all night. No guesswork. One yard. One console."))
    result = NL.lint(advert, {})
    assert {f["rule"] for f in result["fails"]} >= {"slogan", "stacked_close"}
    first = next(f for f in result["fails"] if f["rule"] == "slogan")
    assert (first["scene"], first["phase"], first["text"]) == ("film", "p1", "No guesswork.")
    assert result["budget"]["slogan"] == {**result["budget"]["slogan"], "limit": 0, "count": 3, "over": True}

    # a whole sentence is not a beat or a slogan because of the word it opens with, its tense or a verb outside the list
    lead = "The yard runs nine berths at night, and the planner checks each one by hand. "
    for line in ("Every Monday it takes the yard team a day to answer.", "More than half of the trucks leave late.",
                 "All four cranes moved before six.", "The first truck left at six.", "The board discussed the berth plan."):
        assert NL.has_verb(line), line
        result = NL.lint(rows(("narrator", lead + line + " The planner moves on to the next berth.")), {})
        assert not result["fails"] and result["budget"]["slogan"]["count"] == 0, (line, result["fails"])
    for line in ("Faster turns for every berth.", "No more night calls.", "One yard, one console."):
        result = NL.lint(rows(("narrator", lead + line)), {})
        assert result["budget"]["slogan"]["count"] == 1, line
    # a time stamp that opens with "one" is a fact, not a slogan
    stamp = rows(("narrator", "One in the morning, two hours before the first sailing. The yard is quiet, and berth four is empty."))
    assert NL.lint(stamp, {})["budget"]["slogan"]["count"] == 0

    # a terse English script is still read as English; a file of the wrong shape is a finding, never a crash
    terse = rows(("narrator", "Nine berths. Forty cranes. Zero late trucks. Faster turns. Smarter rosters. Happier drivers. Plan. Load. Sail. "
                              "No clipboards. No phone calls. No surprises. Fewer empty miles. Lower fuel bills. Better mornings. Acme Console."))
    result = NL.lint(terse, {})
    assert result["english"] and {f["rule"] for f in result["fails"]} >= {"slogan", "fragment_run"}
    assert NL.lint(terse, {"lang": "nl"})["english"] is False
    broken = NL.lint(told, {"claims": {"not_claims": 5}, "glossary": {"terms": 5}, "banned_phrases": 5})
    assert [f["rule"] for f in broken["fails"]] == ["config", "config", "config"], broken["fails"]

    # memo cadence warns and never fails
    memo = rows(("narrator", "The map shows forty cranes. It also lists the trucks at the gate. "
                             "That happened after the last sailing left the berth."))
    result = NL.lint(memo, {})
    assert not result["fails"] and [f["rule"] for f in result["warns"]] == ["backfill", "backfill"]

    # an answer read aloud gets verbs; a pitch speaks to the person watching and ends on an invitation
    answer = rows(("narrator", "The planner asks which crane is next."), ("assistant", "Next crane: berth four."))
    result = NL.lint(answer, {"verbatim_voices": ["assistant"]})
    assert not result["fails"] and [f["rule"] for f in result["warns"]] == ["label_colon"], result["warns"]
    pitch = rows(
        ("narrator", "Acme planners sit with the customer's yard team for six weeks."),
        ("narrator", "The berth plan they draw up is handed to the customer."),
        ("narrator", "When the planners go, the customer runs the yard alone."),
    )
    # the two pitch warnings run when film.json "genre" is "pitch", in any register, and not on every showreel
    for register in NL.REGISTERS:
        result = NL.lint(pitch, {"register": register, "genre": "pitch"})
        assert not result["fails"] and {f["rule"] for f in result["warns"]} == {"third_person_pitch", "no_ask"}, result["warns"]
        assert not NL.lint(pitch, {"register": register})["warns"], register
    # in a pitch the team speaks in its own voice: a narrator who never says "we", "our" or "us" is warned
    spoken = rows(
        ("narrator", "We sit with your yard team for six weeks."),
        ("narrator", "You run the berth plan we draw up with you, and you keep it when we go."),
        ("narrator", "If you want to see it on your own berths, ask for a trial week."),
    )
    assert not NL.lint(spoken, {"register": "showreel", "genre": "pitch"})["warns"]
    distant = [dict(r, text=str(r["text"]).replace("We sit", "Acme planners sit").replace("we draw up with you", "they draw up")
                    .replace("when we go", "when they go")) for r in spoken]
    result = NL.lint(distant, {"register": "showreel", "genre": "pitch"})
    assert [f["rule"] for f in result["warns"]] == ["third_person_pitch"] and "own voice" in result["warns"][0]["why"], result["warns"]

    # a close on a measured time is warned; a named period is left alone
    def stopwatch(line: str) -> int:
        return sum(1 for f in NL.lint(rows(("narrator", line)), {})["warns"] if f["rule"] == "close_on_stopwatch")
    for line in ("In the recorded run the berth plan was ready in forty seconds.", "The berth plan is ready in two days.",
                 "The trucks leave two days sooner."):
        assert stopwatch(line) == 1, line
    for line in ("At the end of the ninety days the yard team runs the plan alone.", "We start with four weeks on one berth.",
                 "We stay for six weeks, and you keep the plan."):
        assert stopwatch(line) == 0, line

    # a written form that pronunciation.json "say" covers for the voice of the line is sent in its spoken spelling,
    # so it is not a finding; a form that only the glossary lists still fails, and the finding names both ways out
    line = rows(("narrator", "The WMS lists berth four."))
    listed = {"spoken": {"WMS": "W M S"}}
    assert not NL.lint(line, {"pronunciation": {"all": {"say": {"WMS": "W M S"}}}})["fails"]
    assert not NL.lint(line, {"glossary": listed, "pronunciation": {"voices": {"narrator": {"say": {"WMS": "W M S"}}}}})["fails"]
    for lexicon in (None, {"voices": {"assistant": {"say": {"WMS": "W M S"}}}}):
        result = NL.lint(line, {"glossary": listed, "pronunciation": lexicon})
        assert [f["rule"] for f in result["fails"]] == ["unspeakable"], (lexicon, result["fails"])
        assert "write that spelling in the line" in result["fails"][0]["why"] and 'pronunciation.json "say"' in result["fails"][0]["why"]
    assert NL.spoken_form("The WMS lists 3 berths.", {"WMS": "W M S", "3": "three"}) == "The W M S lists three berths."

    # a waiver for a cue finding, through the one public function the generator calls too
    cue = NL.check_cues(rows(("narrator", "The crane moves to berth four.")), {"p1": [["quay", 1]]})
    assert len(cue) == 1 and cue[0]["rule"] == "cue"
    kept, waived = NL.waive_findings(cue, [{"rule": "cue", "phase": "p1", "reason": "the shot is cut again next week"}])
    assert kept == [] and waived[0]["level"] == "warn" and waived[0]["waived"] == "the shot is cut again next week"
    assert NL.waive_findings(cue, [{"rule": "cue", "phase": "p2", "reason": "another phase"}]) == (cue, [])

    # the sign-off is kept per script file: signing a second-language script leaves the source script's sign-off alone
    assert NL.approval_file() == NL.approval_file("vo_script.py") == NL.APPROVAL
    assert NL.approval_file("vo_script_ja.py").replace("\\", "/") == "vo/script_approval.vo_script_ja.json"
    project = tempfile.mkdtemp(prefix="narration_signoff_")
    try:
        second = rows(("narrator", "The crane moves to berth four."))
        NL.approve(project, "sample author", "human", "read aloud", told)
        assert NL.check_approval(project, second, script="vo_script_ja.py")[0] == "missing"
        NL.approve(project, "a fluent reader", "delegated", "", second, script="vo_script_ja.py")
        assert NL.check_approval(project, second, script="vo_script_ja.py")[0] == "signed"
        assert NL.approval_mode(project, script="vo_script_ja.py") == "delegated"
        assert NL.check_approval(project, told) == ("signed", "signed off by sample author") and NL.approval_mode(project) == "human"
        assert sorted(p.name for p in (Path(project) / "vo").iterdir()) == ["script_approval.json", "script_approval.vo_script_ja.json"]
    finally:
        shutil.rmtree(project, ignore_errors=True)

    # one reading of figures and absolute words: tools/wording_sheet.py is their home and the lint holds a copy of it,
    # because it cannot import from tools/. The two lists, the two kinds and the reading of a few lines must be equal.
    sheet = SCRIPTS / "film" / "tools" / "wording_sheet.py"
    assert sheet.exists(), "skills/demo-video-builder/scripts/film/tools/wording_sheet.py is missing: the two readers cannot be compared"
    if sheet.exists():
        spec = importlib.util.spec_from_file_location("_wording_sheet_under_test", sheet)
        WS = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(WS)
        assert WS.ABSOLUTES == NL.ABSOLUTES, "the absolute words of narration_lint.py and tools/wording_sheet.py differ"
        assert WS.ABSOLUTE_IDIOMS == NL.ABSOLUTE_IDIOMS, "the idioms of narration_lint.py and tools/wording_sheet.py differ"
        assert WS.SWEEPING == NL.SWEEPING, "the sweeping words of narration_lint.py and tools/wording_sheet.py differ"
        for phrase in ("Every crane is checked, and nobody waits; it is the fastest yard, the only one, one hundred percent.",
                       "Traffic rose two hundred percent: forty-two trucks, 3.5 hours, berth zero nine, instantly, in real time.",
                       "What do I check first? It only reads. The first yard to do it, at best in seconds, all nine berths."):
            ours = [(x["s"], x["e"], x["word"], x["kind"]) for x in NL.find_absolutes(phrase)]
            theirs = [(x["s"], x["e"], x["word"], x["kind"]) for x in WS.find_absolutes(phrase)]
            assert ours == theirs, (phrase, ours, theirs)
            ours = [(x["s"], x["e"], x["vals"]) for x in NL.find_numbers(phrase)]
            theirs = [(x["s"], x["e"], x["vals"]) for x in WS.find_numbers(phrase)]
            assert ours == theirs, (phrase, ours, theirs)
        # the qa.json switch that makes a sweeping word fail is read the same way by both
        for block in ({}, {"absolutes": {"sweeping": "fail"}}, {"absolutes": {"sweeping": " Fail "}}, {"absolutes": {"sweeping": "warn"}},
                      {"absolutes": {"sweeping": "error"}}, {"absolutes": "fail"}):
            ours = NL.load_config(str(ROOT / "no-such-project"), None, {}, block)["sweeping"]
            assert ours == WS.sweeping_mode(block)[0], (block, ours, WS.sweeping_mode(block))
    # the two kinds, as the claims gate judges them: a claim to stand above everything fails, a sweeping word warns
    result = NL.lint(rows(("narrator", "The plan arrives instantly, and every crane is checked.")), {})
    assert [(f["rule"], f["word"]) for f in result["fails"]] == [("absolute", "instantly")], result["fails"]
    assert [(f["rule"], f["word"]) for f in result["warns"] if f["rule"] == "absolute"] == [("absolute", "every")], result["warns"]
    strict = NL.lint(rows(("narrator", "Every crane is checked before the sailing.")), {"sweeping": "fail"})
    assert [f["rule"] for f in strict["fails"]] == ["absolute"], strict["fails"]

    # a project with none of the new keys is left alone by the gate
    legacy = NG.run({"project": str(ROOT / "no-such-project"), "qa": {}, "cfg": {"name": "film"}})
    assert [name for name, _, _ in legacy] == NG.GATE_NAMES
    assert all(ok and "not configured - skipped" in detail for _, ok, detail in legacy)

    # the fingerprint is stable and ignores white space
    assert NL.fingerprint(told) == NL.fingerprint([dict(r, text="  " + str(r["text"]).replace(" ", "  ")) for r in told])
    assert NL.fingerprint(told) != NL.fingerprint(told[:-1])

    # the glossary template is valid JSON with the keys the lint and the screen gate read
    glossary = json.loads((SCRIPTS / "film" / "templates" / "glossary.example.json").read_text(encoding="utf-8"))
    assert isinstance(glossary["terms"], list) and isinstance(glossary["spoken"], dict) and isinstance(glossary["retired"], list)
    for term in glossary["terms"]:
        assert set(term) == {"name", "short", "after_first", "never", "say", "display"}, term
    assert not NL.lint(rows(("narrator", "Acme Data Cloud lists the berths, and the platform sorts them by sailing.")),
                       {"glossary": glossary})["fails"]
    assert NL.lint(rows(("narrator", "The ADC lists the berths of Acme Data Cloud.")), {"glossary": glossary})["fails"]

    # the reference names every rule the lint reports, and ends on its selftest line
    reference = (SKILL / "references" / "narration-writing.md").read_text(encoding="utf-8")
    for rule in NL.DEVICES + NL.MEMO + ("breath", "number_load", "unspeakable", "glossary", "absolute"):
        assert f"`{rule}`" in reference, f"references/narration-writing.md does not name {rule}"
    assert reference.startswith("# Narration writing - ") and "(v5.3)" in reference.splitlines()[0]
    assert "Selftest:" in reference[-1200:], "references/narration-writing.md does not end on its Selftest line"

    # the examples of the two older flows speak plainly. The b-roll script passes the check in every
    # register, with the guide read as a verbatim voice and as a narrating one, and says every word its scene keys to
    example = NL.load_rows(str(SCRIPTS / "vo_script.example.py"))
    for register in NL.REGISTERS:
        for listed in (None, ["character"]):
            result = NL.lint(example, {"register": register, "verbatim_voices": listed})
            assert not result["fails"] and not result["warns"], (register, listed, result["fails"], result["warns"])
    cues = NL.gather_cues(str(SCRIPTS / "scenes"))
    assert cues == {"cold": [["four", 1], ["number", 1]], "promise": [["platform", 1], ["answers", 1]]}, cues
    assert NL.check_cues(example, cues) == []
    # the three lines of the first flow's config, and the title and sub-line of its title card
    config: dict[str, object] = {}
    exec(compile((SCRIPTS / "demo_config.example.py").read_bytes(), "demo_config.example.py", "exec"), config)
    card = (SCRIPTS / "scenes" / "opener.example.html").read_text(encoding="utf-8")
    shown = [html.unescape(re.sub(r"<[^>]+>", "", text)) for text in re.findall(r'id="(?:title|sub)">(.*?)</div>', card)]
    assert len(config["BEATS"]) == 3 and len(shown) == 2, (len(config["BEATS"]), shown)
    for spoken in ([beat["vo"] for beat in config["BEATS"]], shown):
        for register in NL.REGISTERS:
            result = NL.lint(rows(*[("narrator", line) for line in spoken]), {"register": register})
            assert not result["fails"] and not result["warns"], (register, result["fails"], result["warns"])

    # both selftests: every rule on a line that must trigger it and a line that must not
    for label, function in (("narration_lint.py", NL.selftest), ("narration_gate.py", NG.selftest)):
        code, output = quiet(function)
        failed = [line for line in output.splitlines() if line.startswith("  FAIL")]
        assert code == 0 and not failed, f"{label} selftest failed:\n" + "\n".join(failed)
        if label == "narration_lint.py":
            # the selftest compares its copy of the reader with tools/wording_sheet.py only when that file is in reach:
            # here it is, so the comparison must have run (scripts/test_wording_readers.py holds the longer list of lines)
            compared = [line for line in output.splitlines() if "as tools/wording_sheet.py reads them" in line]
            assert len(compared) == 1 and compared[0].startswith("  ok") and "was not checked here" not in output, \
                "the narration_lint.py selftest did not compare its reader with tools/wording_sheet.py"

    print("Narration lint, gate, glossary template and reference are valid.")


if __name__ == "__main__":
    main()
