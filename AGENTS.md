# Agent guidance

This repository is a dual-runtime plugin. Keep behavior in shared Markdown and assets:

- `skills/demo-video-builder/SKILL.md` is the Codex and Claude skill entry point.
- `commands/*.md` are Claude slash commands and shared scaffolding specifications that Codex reads
  through the skill.
- `agents/demo-qa-reviewer.md` is the Claude agent and shared adversarial QA specification that Codex
  reads through the skill.
- `.claude-plugin/plugin.json` and `.codex-plugin/plugin.json` package the same `skills/` directory.

Do not replace a Markdown workflow with a runtime-specific script. Scripts are deterministic build or
QA helpers only; both clients follow the same Markdown requirements and invoke the same helpers.

## Checks

`python scripts/run_all_checks.py` is the one runner for the repository's checks. It compiles every Python
file, parses every JavaScript and JSON file, fails when a text file holds an invisible or a control character,
and runs the repository tests and the selftest of every module, one at a time. `--fast` leaves out the slow
checks and the ones that start Chrome, `--only TEXT` runs the checks whose name holds the text, and `--list`
prints them and runs nothing. A check whose program or package is not installed is skipped, never failed.
`scripts/validate_dual_runtime.sh` checks that the two manifests agree and that `SKILL.md` routes to the command
and agent files listed above.

Three repository tests hold rules that a change to the scripts or to the commands has to keep:

- `scripts/test_copy_list.py`: every file a new project needs is named in a copy step of
  `commands/new-film.md`, `commands/new-broll.md` or `commands/new-demo.md`. `tools/` and `gates/` are copied
  whole; a new file directly under `scripts/film/` or `templates/`, a new library under `lib/`, a new film
  template and a new file beside the voice generators are each named in their copy step. The same test holds
  the kit to its own hygiene patterns: no file that `commands/new-film.md` copies to a place a `--with-source`
  share pack carries (`film.json`, `qa.json`, `clips.json`, `claims.json`, `vo_script.py`, `scenes/`, `looks/`)
  matches a pattern under `hygiene_patterns` of `qa.example.json`, because a match there refuses that pack on
  every new project.
- `scripts/test_colour_policy.py`: every video encode takes its filters and its encoder arguments from
  `skills/demo-video-builder/scripts/film/tools/colour.py`.
- `scripts/test_wording_readers.py`: the reader of figures and absolute words in `tools/wording_sheet.py` and
  its copy in `narration_lint.py` change together.

The runner's character check holds one more rule: no text file that git tracks or would add holds an invisible
or a control character (tab, line feed and carriage return apart; a byte order mark only at the head of a file
that had one at the last commit). An edit tool can write the character itself where an escape was typed. The
failed check prints the file, line, column and code point; put the escape back, or build the character from its
number. A character that a file has to hold as it is goes into `ALLOWED` in `scripts/run_all_checks.py` with the
reason. `python scripts/run_all_checks.py --only invisible` runs the check alone, and `--fast` never leaves it
out.
