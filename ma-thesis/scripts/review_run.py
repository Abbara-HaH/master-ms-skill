#!/usr/bin/env python3
"""Track complete, current, three-agent thesis reviews in the project passport."""
import argparse
import datetime
import hashlib
import json
import pathlib
import sys
import uuid


ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import passport
import validate_agents


AGENTS = ("critic", "integrity", "verifier")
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
    "references/failure_modes_thesis.md",
    "references/GUIDE_INDEX.md",
    "references/rules_core.md",
    "references/literature_review_protocol.md",
    "references/guide/G15_إجراءات_التسجيل_والسيمنارات_والحكم.md",
    "scripts/style_rules.json",
    "scripts/style_lint.py",
    "scripts/format_check.py",
    "scripts/passport.py",
    "scripts/session_guard.py",
    "scripts/workflow_router.py",
    "scripts/session_guard.py",
    "scripts/audit_numbers.py",
    "scripts/chain_check.py",
    "scripts/instrument_check.py",
    "scripts/validate_agents.py",
    "scripts/review_run.py",
)
PASSPORT_INPUTS = (
    "sources.json",
    "claims.json",
    "data_registry.json",
    "decisions.json",
    "request_log.json",
    "session_state.json",
)


def digest_bytes(data):
    return hashlib.sha256(data).hexdigest()


def read_citation_inventory(path):
    inventory_path = pathlib.Path(path)
    if not inventory_path.is_file():
        raise ValueError(f"جرد الاستشهادات غير موجود: {inventory_path.name}")
    raw = inventory_path.read_bytes()
    inventory = json.loads(raw.decode("utf-8"))
    if not isinstance(inventory, dict) or not isinstance(inventory.get("citations"), list):
        raise ValueError("جرد الاستشهادات يجب أن يحتوي citations كقائمة.")
    citations = inventory["citations"]
    citation_ids = []
    for citation in citations:
        if not isinstance(citation, dict) or not all(
            isinstance(citation.get(key), str) and citation[key].strip()
            for key in ("citation_id", "source_id")
        ):
            raise ValueError("كل إحالة تحتاج citation_id وsource_id نصيين.")
        if not all(isinstance(citation.get(key), str) and citation[key].strip()
                   for key in ("where", "citation_text")):
            raise ValueError("كل إحالة تحتاج where وcitation_text نصيين يثبتان موضعها في النص.")
        if "claim" not in citation or "page" not in citation:
            raise ValueError("كل إحالة تحتاج claim وpage، ويقبل null للقيمة غير المنطبقة.")
        if citation["claim"] is not None and not isinstance(citation["claim"], str):
            raise ValueError("claim يجب أن يكون نصاً أو null.")
        if citation["page"] is not None and not isinstance(citation["page"], (str, int)):
            raise ValueError("page يجب أن يكون نصاً أو رقماً أو null.")
        citation_ids.append(citation["citation_id"])
    if len(citation_ids) != len(set(citation_ids)):
        raise ValueError("citation_id مكرر في جرد الاستشهادات.")
    return citations, digest_bytes(raw)


def fingerprint(document, passport_dir, citation_inventory, runtime_configs=()):
    document = pathlib.Path(document)
    if not document.is_file():
        raise ValueError(f"ملف المراجعة غير موجود: {document}")
    document_hash = digest_bytes(document.read_bytes())
    citations, citation_inventory_hash = read_citation_inventory(citation_inventory)
    document_text = document.read_text(encoding="utf-8")
    missing_markers = [
        citation["citation_id"] for citation in citations
        if citation["citation_text"] not in document_text
    ]
    if missing_markers:
        raise ValueError("جرد الاستشهادات لا يطابق النص؛ citation_text ناقص لـ: " + ", ".join(missing_markers))

    policy_hashes = {}
    for relative in POLICY_FILES:
        path = ROOT / relative
        if not path.is_file():
            raise ValueError(f"ملف سياسة مطلوب غير موجود: {relative}")
        policy_hashes[relative] = digest_bytes(path.read_bytes())
    policy_hash = digest_bytes(json.dumps(policy_hashes, sort_keys=True).encode("utf-8"))
    plugin = json.loads((ROOT / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))

    passport_path = pathlib.Path(passport_dir)
    errors, _ = passport.validate(passport.Passport(passport_path))
    if errors:
        raise ValueError("الجواز غير صالح: " + "؛ ".join(errors[:5]))
    index = json.loads((passport_path / "index.json").read_text(encoding="utf-8"))
    identity = {
        key: index.get(key)
        for key in ("schema", "title", "study_type", "discipline", "stage", "gates", "source_weights", "drafts")
    }
    input_hashes = {}
    input_hashes["project_identity"] = digest_bytes(
        json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
    )
    for name in PASSPORT_INPUTS:
        path = passport_path / name
        input_hashes[name] = digest_bytes(path.read_bytes()) if path.is_file() else "missing"
    input_hash = digest_bytes(json.dumps(input_hashes, sort_keys=True).encode("utf-8"))
    runtime_config_hashes = {}
    for config in runtime_configs:
        path = pathlib.Path(config)
        if not path.is_file():
            raise ValueError(f"ملف إعدادات التشغيل غير موجود: {path.name}")
        if path.name in runtime_config_hashes:
            raise ValueError("أسماء ملفات إعدادات التشغيل يجب أن تكون فريدة.")
        runtime_config_hashes[path.name] = digest_bytes(path.read_bytes())
    runtime_config_hash = digest_bytes(
        json.dumps(runtime_config_hashes, sort_keys=True).encode("utf-8")
    )
    return {
        "document_sha256": document_hash,
        "policy_sha256": policy_hash,
        "policy_files": policy_hashes,
        "passport_inputs_sha256": input_hash,
        "citation_inventory_sha256": citation_inventory_hash,
        "citation_ids": [citation["citation_id"] for citation in citations],
        "runtime_config_sha256": runtime_config_hash,
        "runtime_config_names": sorted(runtime_config_hashes),
        "plugin_version": plugin["version"],
    }


def read_events(passport_dir):
    path = pathlib.Path(passport_dir) / "audit_log.json"
    if not path.is_file():
        raise ValueError("لا يوجد audit_log.json في الجواز.")
    events = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(events, list):
        raise ValueError("audit_log.json ليس قائمة صالحة.")
    return events


def verify_draft(passport_dir, draft_name, document):
    p = passport.Passport(pathlib.Path(passport_dir))
    index = p.index()
    matches = [draft for draft in index.get("drafts", []) if draft.get("name") == draft_name]
    if not matches:
        raise ValueError(f"لا توجد مسودة محفوظة باسم {draft_name}.")
    latest = max(matches, key=lambda item: item["version"])
    data = pathlib.Path(document).read_bytes()
    actual_hash = digest_bytes(data)
    if actual_hash != latest.get("sha256"):
        raise ValueError("ملف المراجعة لا يطابق أحدث نسخة محفوظة في الجواز.")
    return {"draft_name": draft_name, "draft_version": latest["version"], "draft_sha256": actual_hash}


def append_event(passport_dir, action, detail):
    root = pathlib.Path(passport_dir)
    p = passport.Passport(root)
    with passport.lock(root):
        index = p.index()
        events = p.load("audit_log")
        events.append({
            "t": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "action": action,
            "detail": detail,
        })
        p.store(index, "audit_log", events)
        p.save_index(index)


def latest_run(events, run_id):
    starts = [
        event for event in events
        if isinstance(event, dict)
        and event.get("action") == "review_run_started"
        and isinstance(event.get("detail"), dict)
        and event["detail"].get("run_id") == run_id
    ]
    if len(starts) != 1:
        raise ValueError("لم يُعثر على تشغيل مراجعة وحيد بهذا المعرّف.")
    start = starts[0]["detail"]
    agent_events = {}
    finished = False
    for event in events:
        if not isinstance(event, dict):
            continue
        detail = event.get("detail", {})
        if not isinstance(detail, dict):
            continue
        if detail.get("run_id") != run_id:
            continue
        if event.get("action") == "review_agent_recorded":
            agent_events[detail["agent"]] = detail
        elif event.get("action") == "review_run_completed":
            finished = True
    return start, agent_events, finished


def check_current(start, document, passport_dir, citation_inventory, runtime_configs=()):
    current = fingerprint(document, passport_dir, citation_inventory, runtime_configs)
    same = all(
        current[key] == start[key]
        for key in (
            "document_sha256", "policy_sha256", "passport_inputs_sha256",
            "citation_inventory_sha256", "runtime_config_sha256", "plugin_version",
        )
    )
    if not same:
        raise ValueError("المراجعة قديمة: تغيّر النص أو إعدادات الوكلاء/السياسة أو مدخلات الجواز؛ ابدأ مراجعة جديدة.")
    verify_draft(passport_dir, start["draft_name"], document)
    return current


def summary_for(agent, report):
    if agent == "critic":
        return {
            "objections": len(report["objections"]),
            "unassessed_criteria": sum(item["status"] == "not_assessable" for item in report["coverage"]),
        }
    if agent == "integrity":
        return {"verdict": report["verdict"], "findings": len(report["findings"])}
    if "sources" in report:
        return {"sources": len(report["sources"]), "could_not_verify": len(report["could_not_verify"])}
    return {"status": report["status"], "could_not_verify": len(report["could_not_verify"])}


def start(args):
    draft = verify_draft(args.passport, args.draft_name, args.document)
    current = fingerprint(args.document, args.passport, args.citation_inventory, args.runtime_config)
    run_id = uuid.uuid4().hex
    detail = {
        "run_id": run_id,
        "document_name": pathlib.Path(args.document).name,
        "citation_inventory_name": pathlib.Path(args.citation_inventory).name,
        **draft,
        "gate": args.gate,
        **current,
        "model_label": args.model_label or "not-recorded",
        "required_agents": list(AGENTS),
    }
    append_event(args.passport, "review_run_started", detail)
    print(json.dumps({"run_id": run_id, "status": "in_progress", **detail}, ensure_ascii=False, indent=2))
    return 0


def record(args):
    events = read_events(args.passport)
    start_detail, _, finished = latest_run(events, args.run_id)
    if finished:
        raise ValueError("هذا التشغيل أُغلق؛ ابدأ مراجعة جديدة لأي تعديل أو إعادة تشغيل.")
    check_current(start_detail, args.document, args.passport, args.citation_inventory, args.runtime_config)
    report_path = pathlib.Path(args.report)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    validators = {
        "critic": validate_agents.validate_critic,
        "integrity": validate_agents.validate_integrity,
        "verifier": validate_agents.validate_verifier,
    }
    validators[args.agent](report)
    if args.agent == "verifier":
        if "sources" not in report:
            raise ValueError("يجب تقديم نتيجة verifier بصيغة دفعة المصادر.")
        expected = set(start_detail["citation_ids"])
        actual = {item["citation_id"] for item in report["sources"]}
        if actual != expected:
            missing = sorted(expected - actual)
            extra = sorted(actual - expected)
            raise ValueError(f"تغطية المتحقق لا تطابق الجرد؛ ناقص={missing} زائد={extra}")
        source_by_citation = {
            citation["citation_id"]: citation["source_id"]
            for citation in read_citation_inventory(args.citation_inventory)[0]
        }
        mismatched = [
            item["citation_id"] for item in report["sources"]
            if item["source_id"] != source_by_citation[item["citation_id"]]
        ]
        if mismatched:
            raise ValueError("معرّفات المصادر لا تطابق جرد الاستشهادات: " + ", ".join(mismatched))
    stored_report = pathlib.Path(args.passport) / "reviews" / args.run_id / f"{args.agent}.json"
    stored_report.parent.mkdir(parents=True, exist_ok=True)
    serialized = (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    passport.atomic_write(stored_report, serialized)
    detail = {
        "run_id": args.run_id,
        "agent": args.agent,
        "status": "completed",
        "report_sha256": digest_bytes(serialized),
        "report_path": stored_report.relative_to(pathlib.Path(args.passport)).as_posix(),
        "summary": summary_for(args.agent, report),
    }
    append_event(args.passport, "review_agent_recorded", detail)
    print(json.dumps(detail, ensure_ascii=False, indent=2))
    return 0


def finish(args):
    events = read_events(args.passport)
    start_detail, agent_events, finished = latest_run(events, args.run_id)
    if finished:
        raise ValueError("هذا التشغيل مغلق مسبقاً.")
    check_current(start_detail, args.document, args.passport, args.citation_inventory, args.runtime_config)
    missing = [agent for agent in AGENTS if agent not in agent_events or agent_events[agent]["status"] != "completed"]
    if missing:
        raise ValueError("لا يمكن إكمال المراجعة؛ لم تُسجّل نتائج وكلاء: " + ", ".join(missing))
    for agent in AGENTS:
        detail = agent_events[agent]
        report_path = pathlib.Path(args.passport) / detail["report_path"]
        if (not report_path.is_file()
                or digest_bytes(report_path.read_bytes()) != detail["report_sha256"]):
            raise ValueError(f"تقرير {agent} مفقود أو تغير؛ لا يمكن اعتماد المراجعة.")
    if start_detail["gate"] in ("G-A", "G-B"):
        critic_detail = agent_events["critic"]
        critic_report = json.loads((pathlib.Path(args.passport) / critic_detail["report_path"]).read_text(encoding="utf-8"))
        unresolved = [
            objection["id"] for objection in critic_report["objections"]
            if objection["severity"] in ("critical", "major")
        ]
        unassessed = [
            item["criterion"] for item in critic_report["coverage"]
            if item["status"] == "not_assessable"
        ]
        if unresolved:
            raise ValueError("لا تجتاز بوابة %s لاعتراضات الناقد الحرجة/الرئيسية المفتوحة: %s" %
                             (start_detail["gate"], ", ".join(unresolved)))
        if unassessed:
            raise ValueError("لا تجتاز بوابة %s مع معايير ناقد غير قابلة للتقييم: %s" %
                             (start_detail["gate"], ", ".join(str(i) for i in unassessed)))
        integrity_detail = agent_events["integrity"]
        integrity_report = json.loads((pathlib.Path(args.passport) / integrity_detail["report_path"]).read_text(encoding="utf-8"))
        if integrity_report["verdict"] == "BLOCKED":
            raise ValueError("لا تجتاز بوابة %s وحكم النزاهة BLOCKED مفتوح" % start_detail["gate"])
    detail = {
        "run_id": args.run_id,
        "status": "all_agents_completed",
        "gate": start_detail["gate"],
        "draft_name": start_detail["draft_name"],
        "draft_version": start_detail["draft_version"],
        "draft_sha256": start_detail["draft_sha256"],
        "agents": {agent: agent_events[agent]["summary"] for agent in AGENTS},
        "reports": {
            agent: {
                "path": agent_events[agent]["report_path"],
                "sha256": agent_events[agent]["report_sha256"],
            }
            for agent in AGENTS
        },
        "document_sha256": start_detail["document_sha256"],
        "policy_sha256": start_detail["policy_sha256"],
        "passport_inputs_sha256": start_detail["passport_inputs_sha256"],
        "plugin_version": start_detail["plugin_version"],
    }
    append_event(args.passport, "review_run_completed", detail)
    print(json.dumps(detail, ensure_ascii=False, indent=2))
    return 0


def status(args):
    events = read_events(args.passport)
    start_detail, agent_events, finished = latest_run(events, args.run_id)
    try:
        check_current(start_detail, args.document, args.passport, args.citation_inventory, args.runtime_config)
        freshness = "current"
    except ValueError as exc:
        freshness = "stale"
        reason = str(exc)
    missing = [agent for agent in AGENTS if agent not in agent_events]
    result = {
        "run_id": args.run_id,
        "freshness": freshness,
        "review_completed": finished,
        "agents": {agent: agent_events.get(agent, {}).get("status", "pending") for agent in AGENTS},
        "missing_agents": missing,
    }
    if freshness == "stale":
        result["reason"] = reason
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if freshness == "stale" or missing else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    start_parser = subparsers.add_parser("start", help="Snapshot the document, policy and passport inputs")
    start_parser.add_argument("--document", required=True)
    start_parser.add_argument("--passport", required=True)
    start_parser.add_argument("--draft-name", required=True,
                              help="Latest passport draft whose exact bytes are being reviewed")
    start_parser.add_argument("--gate", choices=("G-A", "G-B"),
                              help="Bind this run to a gate that will reject approval without it")
    start_parser.add_argument("--citation-inventory", required=True,
                              help="JSON file: {citations:[{citation_id,source_id,claim,page}]}; use an empty list if no citations")
    start_parser.add_argument("--model-label", help="Claude model label, if visible in the session")
    start_parser.add_argument("--runtime-config", action="append", default=[],
                              help="Runtime settings file to fingerprint; may be repeated")
    start_parser.set_defaults(func=start)
    record_parser = subparsers.add_parser("record", help="Record a validated JSON result from one subagent")
    record_parser.add_argument("--run-id", required=True)
    record_parser.add_argument("--agent", choices=AGENTS, required=True)
    record_parser.add_argument("--document", required=True)
    record_parser.add_argument("--passport", required=True)
    record_parser.add_argument("--citation-inventory", required=True)
    record_parser.add_argument("--report", required=True)
    record_parser.add_argument("--runtime-config", action="append", default=[])
    record_parser.set_defaults(func=record)
    finish_parser = subparsers.add_parser("finish", help="Require all agents and an unchanged review snapshot")
    finish_parser.add_argument("--run-id", required=True)
    finish_parser.add_argument("--document", required=True)
    finish_parser.add_argument("--passport", required=True)
    finish_parser.add_argument("--citation-inventory", required=True)
    finish_parser.add_argument("--runtime-config", action="append", default=[])
    finish_parser.set_defaults(func=finish)
    status_parser = subparsers.add_parser("status", help="Check review completion and freshness")
    status_parser.add_argument("--run-id", required=True)
    status_parser.add_argument("--document", required=True)
    status_parser.add_argument("--passport", required=True)
    status_parser.add_argument("--citation-inventory", required=True)
    status_parser.add_argument("--runtime-config", action="append", default=[])
    status_parser.set_defaults(func=status)
    args = parser.parse_args()
    try:
        return args.func(args)
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, ValueError, passport.PassportError) as exc:
        print("خطأ في تشغيل المراجعة:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
