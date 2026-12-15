#!/usr/bin/env python3
"""فحص عقود وكلاء ma-thesis بصيغة JSON ثابتة دون تشغيل خدمة خارجية."""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent

def require_keys(obj, keys, where):
    if not isinstance(obj, dict):
        raise ValueError("%s: يجب أن يكون كائناً JSON" % where)
    missing = [key for key in keys if key not in obj]
    if missing:
        raise ValueError("%s: مفاتيح مفقودة: %s" % (where, "، ".join(missing)))


def validate_verifier(obj):
    if not isinstance(obj, dict):
        raise ValueError("verifier: يجب أن يكون كائناً JSON")
    if "sources" in obj:
        require_keys(obj, ["sources", "could_not_verify"], "verifier.batch")
        if not isinstance(obj["sources"], list) or not isinstance(obj["could_not_verify"], list):
            raise ValueError("verifier.batch: sources وcould_not_verify يجب أن تكونا قائمتين")
        if not all(isinstance(item, str) for item in obj["could_not_verify"]):
            raise ValueError("verifier.batch: could_not_verify يجب أن يحتوي نصوصاً")
        citation_ids = []
        for item in obj["sources"]:
            require_keys(item, ["citation_id", "source_id", "result"], "verifier.batch.source")
            if not isinstance(item["citation_id"], str) or not item["citation_id"]:
                raise ValueError("verifier.batch: citation_id غير صالح")
            if not isinstance(item["source_id"], str) or not item["source_id"]:
                raise ValueError("verifier.batch: source_id غير صالح")
            citation_ids.append(item["citation_id"])
            validate_verifier(item["result"])
        if len(citation_ids) != len(set(citation_ids)):
            raise ValueError("verifier.batch: citation_id مكرر")
        return
    require_keys(obj, ["status", "checks", "record", "fields", "reason", "alternatives", "could_not_verify"], "verifier")
    if not isinstance(obj["reason"], str) or not isinstance(obj["alternatives"], list) or not isinstance(obj["could_not_verify"], list):
        raise ValueError("verifier: حقول reason/alternatives/could_not_verify غير صالحة")
    if not all(isinstance(item, str) for item in obj["could_not_verify"]):
        raise ValueError("verifier: could_not_verify يجب أن يحتوي نصوصاً")
    if obj["status"] not in ("verified", "partial", "needs_user_text", "unverifiable", "rejected", "candidate"):
        raise ValueError("verifier: status غير معروف")
    require_keys(obj["checks"], ["V1", "V2", "V3", "V4", "V5", "V6"], "verifier.checks")
    for code in ("V1", "V2", "V3", "V4", "V5", "V6"):
        check = obj["checks"][code]
        if not isinstance(check, dict) or not isinstance(check.get("ok"), bool):
            raise ValueError("verifier.checks.%s: ok يجب أن يكون true أو false" % code)
    if not isinstance(obj["record"], dict) or not isinstance(obj["fields"], dict):
        raise ValueError("verifier: record وfields يجب أن يكونا كائنين")
    for field in ("goal", "method", "sample", "instrument", "results", "conclusion"):
        value = obj["fields"].get(field)
        if not isinstance(value, dict) or not isinstance(value.get("text"), str) or not isinstance(value.get("page"), (str, int)):
            raise ValueError("verifier.fields.%s يجب أن يحتوي text وpage صالحين" % field)
    if obj["status"] == "verified":
        if not all(obj["checks"][code]["ok"] is True for code in ("V1", "V2", "V3", "V4", "V5", "V6")):
            raise ValueError("verifier: حالة verified تتطلب جميع فحوص V1–V6 ناجحة")
        if not isinstance(obj["record"].get("pdf_url"), str) or not obj["record"]["pdf_url"].strip():
            raise ValueError("verifier: حالة verified تتطلب record.pdf_url")
        for field in ("goal", "method", "sample", "instrument", "results", "conclusion"):
            value = obj["fields"][field]
            if not str(value["text"]).strip() or str(value["page"]).strip() == "":
                raise ValueError("verifier: حالة verified تتطلب text/page لكل حقول الأدلة الستة")


def validate_critic(obj):
    if not isinstance(obj, dict):
        raise ValueError("critic: يجب أن يكون كائناً JSON")
    require_keys(obj, ["coverage", "objections", "reply_assessments", "chain_gaps", "could_not_assess"], "critic")
    for key in ("coverage", "objections", "reply_assessments", "chain_gaps", "could_not_assess"):
        if not isinstance(obj[key], list):
            raise ValueError("critic.%s يجب أن تكون قائمة" % key)
    criteria = []
    for item in obj["coverage"]:
        require_keys(item, ["criterion", "status", "evidence"], "critic.coverage.item")
        if (not isinstance(item["criterion"], int) or isinstance(item["criterion"], bool)
                or item["criterion"] not in range(1, 12)
                or item["status"] not in ("checked", "not_assessable")):
            raise ValueError("critic.coverage يحتوي معياراً أو حالة غير صالحة")
        if not isinstance(item["evidence"], str) or not item["evidence"].strip():
            raise ValueError("critic.coverage يحتاج دليلاً أو سبب تعذر لكل معيار")
        criteria.append(item["criterion"])
    if set(criteria) != set(range(1, 12)) or len(criteria) != 11:
        raise ValueError("critic.coverage يجب أن يغطي المعايير 1–11 مرة واحدة")
    if not all(isinstance(item, str) for item in obj["chain_gaps"] + obj["could_not_assess"]):
        raise ValueError("critic: chain_gaps وcould_not_assess يجب أن يحتويان نصوصاً")
    for item in obj["objections"]:
        if not isinstance(item, dict):
            raise ValueError("critic.objection يجب أن يكون كائناً")
        require_keys(item, ["id", "severity", "criterion", "failure_mode", "where", "evidence", "problem", "what_would_resolve"], "critic.objection")
        if item["severity"] not in ("critical", "major", "minor"):
            raise ValueError("critic: severity غير معروف")
        if not isinstance(item["criterion"], int) or item["criterion"] not in range(1, 12):
            raise ValueError("critic: criterion الاعتراض غير صالح")
        if item["failure_mode"] is not None and item["failure_mode"] not in ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "T1"):
            raise ValueError("critic: failure_mode غير معروف")
    for item in obj["reply_assessments"]:
        if not isinstance(item, dict):
            raise ValueError("critic.reply_assessment يجب أن يكون كائناً")
        require_keys(item, ["objection_id", "score", "justification", "decision"], "critic.reply_assessment")
        if not isinstance(item["objection_id"], str) or not isinstance(item["score"], int) or isinstance(item["score"], bool) or item["score"] not in range(1, 6):
            raise ValueError("critic.reply_assessment: objection_id أو score غير صالح")
        if item["decision"] not in ("withdrawn", "narrowed", "stands"):
            raise ValueError("critic.reply_assessment: decision غير معروف")


def validate_integrity(obj):
    if not isinstance(obj, dict):
        raise ValueError("integrity: يجب أن يكون كائناً JSON")
    require_keys(obj, ["verdict", "findings", "chain", "counts", "could_not_check"], "integrity")
    if not all(isinstance(obj[key], list) for key in ("findings", "chain", "could_not_check")):
        raise ValueError("integrity: findings وchain وcould_not_check يجب أن تكون قوائم")
    if not isinstance(obj["counts"], dict):
        raise ValueError("integrity.counts يجب أن يكون كائناً")
    for key in ("citations_checked", "numbers_checked", "claims_checked"):
        value = obj["counts"].get(key)
        if not isinstance(value, int) or isinstance(value, bool) or value < 0:
            raise ValueError("integrity.counts.%s يجب أن يكون عدداً صحيحاً غير سالب" % key)
    if not all(isinstance(item, str) for item in obj["could_not_check"]):
        raise ValueError("integrity: could_not_check يجب أن يحتوي نصوصاً")
    if obj["verdict"] not in ("CLEAR", "SUSPECTED", "BLOCKED"):
        raise ValueError("integrity: verdict غير معروف")
    for item in obj["findings"]:
        if not isinstance(item, dict):
            raise ValueError("integrity.finding يجب أن يكون كائناً")
        require_keys(item, ["mode", "severity", "where", "evidence", "reason", "needs"], "integrity.finding")
        if item["mode"] not in ("M1", "M2", "M3", "M4", "M5", "M6", "M7", "T1"):
            raise ValueError("integrity: mode غير معروف")
        if item["severity"] not in ("blocking", "suspect"):
            raise ValueError("integrity: severity غير معروف")
    for item in obj["chain"]:
        if not isinstance(item, dict):
            raise ValueError("integrity.chain item يجب أن يكون كائناً")
        require_keys(item, ["link", "ok", "gap"], "integrity.chain")
        if not isinstance(item["link"], str) or not isinstance(item["ok"], bool) or not isinstance(item["gap"], str):
            raise ValueError("integrity.chain: حقول غير صالحة")


CASES = [
    ("verifier", {
        "status": "unverifiable", "checks": {key: {"ok": False, "note": ""} for key in ("V1", "V2", "V3", "V4", "V5", "V6")},
        "record": {"title": "", "authors": [], "year": 0, "venue": "", "doi": "", "pdf_url": "", "access": "open", "type": "journal"},
        "fields": {key: {"text": "", "page": ""} for key in ("goal", "method", "sample", "instrument", "results", "conclusion")},
        "reason": "لم يتحقق من وجود المصدر", "alternatives": [], "could_not_verify": ["نص المصدر"]
    }, validate_verifier),
    ("critic", {
        "coverage": [{"criterion": criterion, "status": "checked", "evidence": "فُحص"}
                     for criterion in range(1, 12)],
        "objections": [{"id": "O1", "severity": "major", "criterion": 6, "failure_mode": None,
                        "where": "الفصل الرابع", "evidence": "بيان تجريبي غير موثق",
                        "problem": "الإجراء غير مثبت", "what_would_resolve": "إقرار الباحث بالإجراء"}],
        "reply_assessments": [], "chain_gaps": [], "could_not_assess": []
    }, validate_critic),
    ("integrity", {
        "verdict": "SUSPECTED",
        "findings": [{"mode": "M3", "severity": "suspect", "where": "الفصل الخامس",
                      "evidence": "نسبة غير مسجلة", "reason": "لا يوجد إدخال رقمي موثق", "needs": "data_registry"}],
        "chain": [{"link": "الأهداف→الأسئلة", "ok": True, "gap": ""}],
        "counts": {"citations_checked": 0, "numbers_checked": 1, "claims_checked": 0},
        "could_not_check": ["المصادر غير متوفرة"]
    }, validate_integrity),
]


def validate_agent_files():
    expected = {
        "critic": ("ma-thesis-critic", {"Read"}),
        "integrity": ("ma-thesis-integrity", {"Read"}),
        "verifier": ("ma-thesis-verifier", {"WebSearch", "WebFetch", "Read"}),
    }
    names = set()
    for role, (expected_name, expected_tools) in expected.items():
        path = ROOT / "agents" / f"{role}.md"
        lines = path.read_text(encoding="utf-8").splitlines()
        if not lines or lines[0] != "---" or "---" not in lines[1:]:
            raise ValueError(f"{role}: frontmatter Claude Code مفقود أو غير مغلق")
        end = lines.index("---", 1)
        metadata = {}
        for line in lines[1:end]:
            key, separator, value = line.partition(":")
            if separator:
                metadata[key.strip()] = value.strip().strip('"')
        name = metadata.get("name")
        if name != expected_name or name in names:
            raise ValueError(f"{role}: اسم الوكيل مفقود أو مكرر")
        names.add(name)
        if not metadata.get("description"):
            raise ValueError(f"{role}: description مطلوبة")
        tools = {tool.strip() for tool in metadata.get("tools", "").split(",") if tool.strip()}
        if tools != expected_tools:
            raise ValueError(f"{role}: tools غير مطابقة للعقد")


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    failures = []
    for name, obj, checker in CASES:
        try:
            checker(obj)
            json.dumps(obj, ensure_ascii=False)
        except (ValueError, TypeError) as e:
            failures.append("%s: %s" % (name, e))
    try:
        validate_agent_files()
    except (OSError, UnicodeError, ValueError) as exc:
        failures.append("agent frontmatter: %s" % exc)
    if failures:
        print("\n".join("FAIL " + item for item in failures), file=sys.stderr)
        return 1
    print("VALID: verifier, critic, integrity contracts")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
