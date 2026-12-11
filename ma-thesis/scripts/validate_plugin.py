#!/usr/bin/env python3
"""Check that the Claude Code plugin command stays wired to the full workflow."""

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT.parent / ".claude-plugin" / "marketplace.json"
COMMAND = ROOT / "commands" / "ma-thesis.md"
FULL_COMMAND = ROOT / "commands" / "full.md"
REQUIRED_WORKFLOW_REFERENCES = (
    "references/full_research_workflow.md",
    "references/chapter_architecture_map.md",
    "references/chapter4_5_architecture.md",
    "references/paragraph_sentence_blueprint.md",
    "references/thesis_writing_patterns.md",
)
REQUIRED_GATES = ("S0", "S9", "G-A", "G-B", "H11", "H17")
PROJECT_RULES = {
    "H19": ("مسودات متعددة", "محادثات Claude أخرى", "افحص النسخة الناتجة كاملةً"),
    "H20": ("المقدمة", "غير مرقم"),
    "H21": ("السؤال الرئيس", "أسئلة فرعية"),
    "H22": ("سياق الأرقام", "audit_numbers.py", "تأكيد بشري صريح"),
}
REQUIRED_QUALITY_TOOLS = (
    "scripts/review_run.py",
    "references/review_profile.json",
    "scripts/instrument_check.py",
    "scripts/page_map.py",
    "scripts/audit_numbers.py",
    "scripts/chain_check.py",
    "scripts/user_edits_diff.py",
    "scripts/workflow_router.py",
    "templates/instrument_spec.schema.json",
)
REQUIRED_REVIEW_MARKERS = ("critic", "integrity", "verifier", "بالتوازي", "review_run.py")
REQUIRED_ROUTER_MARKERS = ("workflow_router.py", "--intent auto", "read_first", "checks")


def main() -> int:
    errors = []
    try:
        manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Invalid plugin manifest: {exc}", file=sys.stderr)
        return 1

    if manifest.get("name") != "ma-thesis":
        errors.append("plugin.json name must remain ma-thesis")

    try:
        marketplace = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Invalid marketplace manifest: {exc}", file=sys.stderr)
        return 1
    entries = [
        plugin
        for plugin in marketplace.get("plugins", [])
        if plugin.get("name") == manifest.get("name")
    ]
    if len(entries) != 1:
        errors.append("marketplace must list ma-thesis exactly once")
    elif entries[0].get("version") != manifest.get("version"):
        errors.append("plugin and marketplace versions must match")

    try:
        command = COMMAND.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Missing plugin command: {exc}", file=sys.stderr)
        return 1

    if "@${CLAUDE_PLUGIN_ROOT}/SKILL.md" not in command:
        errors.append("plugin command must include the canonical SKILL.md")
    for marker in REQUIRED_ROUTER_MARKERS:
        if marker not in command:
            errors.append(f"plugin command must route work through workflow_router.py ({marker})")
    for rule in PROJECT_RULES:
        if rule not in command:
            errors.append(f"general plugin command must require {rule}")

    try:
        full_command = FULL_COMMAND.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"Missing full-workflow plugin command: {exc}", file=sys.stderr)
        return 1

    if "@${CLAUDE_PLUGIN_ROOT}/SKILL.md" not in full_command:
        errors.append("full command must include the canonical SKILL.md")
    for marker in ("workflow_router.py", "--intent auto", "read_first", "checks"):
        if marker not in full_command:
            errors.append(f"full command must route each stage through workflow_router.py ({marker})")
    for rule in PROJECT_RULES:
        if rule not in full_command:
            errors.append(f"full command must require {rule}")
    for reference in REQUIRED_WORKFLOW_REFERENCES:
        if not (ROOT / reference).is_file():
            errors.append(f"required workflow file is missing: {reference}")
        if f"@${{CLAUDE_PLUGIN_ROOT}}/{reference}" not in full_command:
            errors.append(f"full command must directly include {reference}")
    for gate in REQUIRED_GATES:
        if gate not in full_command:
            errors.append(f"full command must preserve {gate}")

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    for rule, markers in PROJECT_RULES.items():
        if rule not in skill or any(marker not in skill for marker in markers):
            errors.append(f"SKILL.md is missing the complete {rule} instruction")
    for marker in REQUIRED_REVIEW_MARKERS:
        if marker not in skill:
            errors.append(f"SKILL.md is missing mandatory multi-agent review instruction: {marker}")
    workflow = (ROOT / "references" / "workflows.md").read_text(encoding="utf-8")
    for marker in REQUIRED_REVIEW_MARKERS:
        if marker not in workflow:
            errors.append(f"workflows.md is missing mandatory multi-agent review instruction: {marker}")
    if "workflow_router.py" not in skill or "workflow_router.py" not in workflow:
        errors.append("SKILL.md and workflows.md must document the stage router")
    for path in REQUIRED_QUALITY_TOOLS:
        if not (ROOT / path).is_file():
            errors.append(f"required quality tool is missing: {path}")

    if errors:
        print("\n".join(f"FAIL: {error}" for error in errors), file=sys.stderr)
        return 1

    print("Plugin command is wired to the canonical skill and full workflow.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
