#!/usr/bin/env bash
set -euo pipefail
# Manifests and SKILL.md are UTF-8; do not let a cp1252 console locale decide how Python reads them.
export PYTHONUTF8=1
# No test writes bytecode into the tree.
export PYTHONDONTWRITEBYTECODE=1
# The interpreter: python3, or the one that PYTHON names (scripts/run_all_checks.py passes its own).
py="${PYTHON:-python3}"

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

claude_version="$("$py" -c 'import json; print(json.load(open(".claude-plugin/plugin.json"))["version"])')"
codex_version="$("$py" -c 'import json; print(json.load(open(".codex-plugin/plugin.json"))["version"])')"
market_version="$("$py" -c 'import json; print(json.load(open(".claude-plugin/marketplace.json"))["plugins"][0]["version"])')"
market_metadata_version="$("$py" -c 'import json; print(json.load(open(".claude-plugin/marketplace.json"))["metadata"]["version"])')"
test "$claude_version" = "$codex_version"
test "$claude_version" = "$market_version"
test "$claude_version" = "$market_metadata_version"

claude_name="$("$py" -c 'import json; print(json.load(open(".claude-plugin/plugin.json"))["name"])')"
codex_name="$("$py" -c 'import json; print(json.load(open(".codex-plugin/plugin.json"))["name"])')"
market_name="$("$py" -c 'import json; print(json.load(open(".claude-plugin/marketplace.json"))["plugins"][0]["name"])')"
test "$claude_name" = "$codex_name"
test "$claude_name" = "$market_name"

grep -q '../../commands/new-demo\.md' skills/demo-video-builder/SKILL.md
grep -q '../../commands/new-broll\.md' skills/demo-video-builder/SKILL.md
grep -q '../../commands/new-film\.md' skills/demo-video-builder/SKILL.md
grep -q '../../agents/demo-qa-reviewer\.md' skills/demo-video-builder/SKILL.md
grep -q 'inside `\$0/`' commands/new-film.md

test -f commands/new-demo.md
test -f commands/new-broll.md
test -f commands/new-film.md
test -f agents/demo-qa-reviewer.md
test -d skills

"$py" -c 'import pathlib; line=next(x for x in pathlib.Path("skills/demo-video-builder/SKILL.md").read_text().splitlines() if x.startswith("description: ")); assert len(line.removeprefix("description: ")) <= 1024'

"$py" -m json.tool .claude-plugin/plugin.json >/dev/null
"$py" -m json.tool .codex-plugin/plugin.json >/dev/null
"$py" -m json.tool .claude-plugin/marketplace.json >/dev/null

# Every Python file of the scripts compiles (from its bytes and in memory, so a byte order mark is no error and
# nothing is written beside it), and every JavaScript file parses where node is installed.
"$py" -c 'import pathlib; [compile(p.read_bytes(), str(p), "exec") for d in ("skills/demo-video-builder/scripts", "scripts") for p in sorted(pathlib.Path(d).rglob("*.py")) if not {"__pycache__", "node_modules"} & set(p.parts)]'
if command -v node >/dev/null 2>&1; then
  find skills/demo-video-builder/scripts -name '*.js' -not -path '*/node_modules/*' -print0 | xargs -0 -n 1 node --check
fi

# The repository tests. Each needs the standard library only, or skips its own tests where a program or a package is
# absent (test_qa_runner.py needs ffmpeg, ffprobe and Pillow). scripts/run_all_checks.py runs each of them as a check
# of its own, with the selftest of every module, and sets SKIP_REPO_TESTS=1 when it runs this script.
if [ "${SKIP_REPO_TESTS:-0}" != "1" ]; then
  "$py" scripts/test_tts_providers.py
  "$py" scripts/test_narration_lint.py
  "$py" scripts/test_vo_generator.py
  "$py" scripts/test_wording_readers.py
  "$py" scripts/test_copy_list.py
  "$py" scripts/test_colour_policy.py
  "$py" scripts/test_qa_runner.py
  "$py" scripts/validate_film_templates.py
fi

echo "Claude/Codex manifests and shared Markdown routes are aligned at $claude_version."
echo "The selftest of every module runs through: python scripts/run_all_checks.py (--fast leaves out the slow ones)."
