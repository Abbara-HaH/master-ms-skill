#!/usr/bin/env python3
"""يفحص حداثة الإضافة والجلسة ويثبت طلبات الباحث في الجواز."""
import argparse
import datetime
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import passport


POLICY_FILES = (
    "SKILL.md",
    "commands/ma-thesis.md",
    "commands/full.md",
    ".claude-plugin/plugin.json",
    "agents/critic.md",
    "agents/integrity.md",
    "agents/verifier.md",
    "references/workflows.md",
    "references/full_research_workflow.md",
    "references/review_profile.json",
    "references/rules_core.md",
    "scripts/passport.py",
    "scripts/review_run.py",
    "scripts/session_guard.py",
    "scripts/workflow_router.py",
    "references/passport_schema.md",
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def policy_hash(plugin_root):
    root = pathlib.Path(plugin_root)
    values = {}
    missing = []
    for relative in POLICY_FILES:
        path = root / relative
        if not path.is_file():
            missing.append(relative)
        else:
            values[relative] = sha(path.read_bytes())
    if missing:
        raise passport.PassportError("ملفات سياسة مفقودة: " + "، ".join(missing), 1)
    return sha(json.dumps(values, ensure_ascii=False, sort_keys=True).encode("utf-8"))


def cmd_start(p, a):
    plugin_root = pathlib.Path(a.plugin_root).resolve()
    manifest = plugin_root / ".claude-plugin/plugin.json"
    if not manifest.is_file():
        raise passport.PassportError("لا يمكن إيجاد manifest الإضافة", 1)
    plugin = json.loads(manifest.read_text(encoding="utf-8"))
    current = {
        "plugin_version": plugin["version"],
        "policy_sha256": policy_hash(plugin_root),
        "project_title": p.index()["title"],
        "study_type": p.index()["study_type"],
        "discipline": p.index().get("discipline", ""),
        "project_stage": p.index()["stage"],
        "checked_at": now(),
    }
    with passport.lock(p.root):
        idx = p.index()
        state = p.load("session_state")
        differences = []
        prior_work = bool(idx.get("drafts")) or idx.get("stage") != "S0" or any(
            idx.get("gates", {}).get(gate) in ("passed", "failed")
            for gate in ("G-A", "G-B")
        ) or (p.root / "reviews").is_dir()
        if not state and prior_work:
            differences.append("session_state_missing")
        for key in ("plugin_version", "policy_sha256", "project_title", "study_type", "discipline"):
            if state and state.get(key) not in (None, current[key]):
                differences.append(key)

        if differences and not a.acknowledge_stale:
            report = {
                "freshness": "stale",
                "reason": "تغيرت الإضافة أو سياستها أو هوية المشروع؛ لا يجوز اعتماد مخرجات الجلسة القديمة.",
                "differences": differences,
                "previous": {key: state.get(key) for key in differences},
                "current": {key: current.get(key, "unknown prior session fingerprint") for key in differences},
            }
            print(json.dumps(report, ensure_ascii=False, indent=1))
            raise passport.PassportError("أوقف التنفيذ وأعد تطبيق المهمة بعد acknowledge-stale", 3)

        p.store(idx, "session_state", current)
        p.log(idx, "session_guard", {
            "plugin_version": current["plugin_version"],
            "policy_sha256": current["policy_sha256"],
            "project_title": current["project_title"],
            "study_type": current["study_type"],
            "discipline": current["discipline"],
            "acknowledged_stale": bool(differences and a.acknowledge_stale),
        })
        p.save_index(idx)
    print(json.dumps({"freshness": "fresh", "state": current}, ensure_ascii=False, indent=1))


def cmd_status(p, a):
    plugin_root = pathlib.Path(a.plugin_root).resolve()
    manifest = plugin_root / ".claude-plugin/plugin.json"
    plugin = json.loads(manifest.read_text(encoding="utf-8"))
    idx = p.index()
    state = p.load("session_state")
    current_hash = policy_hash(plugin_root)
    if not state:
        has_work = bool(idx.get("drafts")) or idx.get("stage") != "S0" or any(
            idx.get("gates", {}).get(gate) in ("passed", "failed")
            for gate in ("G-A", "G-B")
        ) or (pathlib.Path(a.dir) / "reviews").is_dir()
        report = {
            "freshness": "stale" if has_work else "uninitialized",
            "differences": ["session_state_missing"],
            "current_plugin_version": plugin["version"],
            "current_policy_sha256": current_hash,
        }
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return 3
    differences = [
        key for key, old in (
            ("plugin_version", state.get("plugin_version")),
            ("policy_sha256", state.get("policy_sha256")),
            ("project_title", state.get("project_title")),
            ("study_type", state.get("study_type")),
            ("discipline", state.get("discipline", "")),
        )
        if old not in (None, {
            "plugin_version": plugin["version"],
            "policy_sha256": current_hash,
            "project_title": idx["title"],
            "study_type": idx["study_type"],
            "discipline": idx.get("discipline", ""),
        }[key])
    ]
    report = {
        "freshness": "fresh" if not differences else "stale",
        "differences": differences,
        "current_plugin_version": plugin["version"],
        "current_policy_sha256": current_hash,
    }
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return 3 if differences else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", default="passport")
    sub = ap.add_subparsers(dest="cmd", required=True)
    start = sub.add_parser("start")
    start.add_argument("--plugin-root", required=True)
    start.add_argument("--acknowledge-stale", action="store_true")
    status = sub.add_parser("status")
    status.add_argument("--plugin-root", required=True)
    a = ap.parse_args()
    p = passport.Passport(pathlib.Path(a.dir))
    try:
        return cmd_start(p, a) if a.cmd == "start" else cmd_status(p, a)
    except passport.PassportError as exc:
        print("فشل:", exc, file=sys.stderr)
        return exc.code
    except (OSError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print("فشل:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
