#!/usr/bin/env python3
"""Check questionnaire structure against the institute's G12 checklist.

Input is a UTF-8 JSON manifest so dimensions, sources, items, and scoring are explicit.
The checks are structural; item validity and construct meaning always need human review.
"""
import argparse
import hashlib
import json
import pathlib
import re
import sys
import unicodedata
from typing import Optional


FORBIDDEN = (
    "لا", "ليس", "ليست", "لم", "لن", "أليس", "ألا", "فقط", "أكثر", "أقل",
    "قليلا", "قليلًا", "أفضل", "أعظم", "أقوى", "دائما", "دائمًا",
    "only",
)
CONJUNCTION = re.compile(r"\b(?:و|أو)\b")


def norm(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    return re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text).translate(
        str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه"})
    )


def check(manifest: dict, thesis_text: Optional[str] = None,
          verified_sources: Optional[dict] = None) -> dict:
    errors, warnings = [], []

    def error(code, message, evidence=None):
        errors.append({"check": code, "message": message, "evidence": evidence})

    if not isinstance(manifest, dict):
        return {
            "status": "FAIL",
            "errors": [{"check": "manifest_shape", "message": "جذر مواصفات الأداة يجب أن يكون كائن JSON.", "evidence": None}],
            "warnings": [],
            "human_review_required": True,
            "note": "الفحص البنيوي لا يثبت الصدق أو ملاءمة كل بند؛ يلزم حكم بشري.",
        }
    if not isinstance(manifest.get("title"), str) or not manifest["title"].strip():
        error("title", "يجب إدراج عنوان البحث أعلى الاستبانة.")
    if not isinstance(manifest.get("instructions"), str) or not manifest["instructions"].strip():
        error("instructions", "أدرج تعليمات تعبئة واضحة وموجزة للمشارك وفق G12.")
    constructs = manifest.get("constructs")
    axes = manifest.get("axes")
    items = manifest.get("items")
    if not isinstance(constructs, list) or not constructs:
        error("constructs", "أدرج تعريفات المتغيرات/البنى المقيسة.")
        constructs = []
    if not isinstance(axes, list) or not axes:
        error("axes", "أدرج محاور الأداة ومؤشراتها ومصادر اشتقاقها.")
        axes = []
    if not isinstance(items, list) or not items:
        error("items", "أدرج البنود في مجموعات منفصلة بحسب المحور.")
        items = []
    if "response_scale" in manifest and (
        not isinstance(manifest["response_scale"], list)
        or len(manifest["response_scale"]) < 2
        or not all(isinstance(option, str) for option in manifest["response_scale"])
    ):
        error("response_scale", "سلم الاستجابة العام يجب أن يحتوي خيارين نصيين أو أكثر.")
    elif "response_scale" in manifest and len(set(manifest["response_scale"])) != len(manifest["response_scale"]):
        error("response_scale_unique", "بدائل الاستجابة العامة يجب أن تكون مميزة.")
    if verified_sources is not None and not isinstance(verified_sources, dict):
        error("verified_sources", "مصادر الجواز يجب أن تكون كائن JSON keyed by source ID.")
        verified_sources = {}

    construct_names = {item.get("name") for item in constructs
                       if isinstance(item, dict) and isinstance(item.get("name"), str) and item.get("name")}
    axis_by_name = {
        item.get("name"): item for item in axes
        if isinstance(item, dict) and isinstance(item.get("name"), str) and item.get("name")
    }
    item_by_id = {
        item.get("id"): item for item in items
        if isinstance(item, dict) and isinstance(item.get("id"), str) and item.get("id")
    }
    if len(item_by_id) != len(items):
        error("item_ids", "معرّفات البنود مفقودة أو مكررة.")

    for construct in constructs:
        if not isinstance(construct, dict):
            error("construct_shape", "تعريف البناء يجب أن يكون كائناً.", construct)
        elif not isinstance(construct.get("name"), str) or not construct["name"].strip():
            error("construct_name", "اسم البناء مطلوب.", construct)
        elif not isinstance(construct.get("definition"), str) or not construct["definition"].strip():
            error("construct_definition", "كل بناء يحتاج تعريفاً إجرائياً صريحاً.", construct)
        elif thesis_text and norm(str(construct.get("name", ""))) not in norm(thesis_text):
            error("thesis_definition", "اسم البناء لا يظهر في الرسالة؛ راجع اتساق التعريف.", construct.get("name"))

    for axis in axes:
        if not isinstance(axis, dict):
            error("axis_shape", "تعريف المحور يجب أن يكون كائناً.", axis)
            continue
        if not isinstance(axis.get("name"), str) or not axis["name"].strip():
            error("axis_name", "اسم المحور مطلوب.")
        if not isinstance(axis.get("construct"), str) or axis.get("construct") not in construct_names:
            error("axis_construct", "المحور يشير إلى بناء غير معرّف.", axis.get("name"))
        if not isinstance(axis.get("indicators"), list) or not axis["indicators"] or not all(
            isinstance(indicator, str) and indicator.strip() for indicator in axis["indicators"]
        ):
            error("axis_indicators", "أدرج مؤشرات اشتقاق البنود لكل محور.", axis.get("name"))
            continue
        if not axis.get("source_ids") and not axis.get("researcher_derived"):
            error("derivation", "يجب توثيق مصادر اشتقاق المحور أو التصريح بأنه اشتقاق الباحث.", axis.get("name"))
        if axis.get("source_ids") is not None and (
            not isinstance(axis["source_ids"], list)
            or not all(isinstance(source_id, str) for source_id in axis["source_ids"])
        ):
            error("source_ids", "معرّفات مصادر المحور يجب أن تكون قائمة نصية.", axis.get("name"))
            continue
        if verified_sources is not None:
            for source_id in axis.get("source_ids", []):
                source = verified_sources.get(source_id)
                if not isinstance(source, dict) or source.get("status") != "verified":
                    error("unverified_source", "محور الأداة يستند إلى مصدر غير verified.", source_id)

    for item in items:
        if not isinstance(item, dict):
            error("item_shape", "كل بند يجب أن يكون كائناً.", item)
            continue
        item_id = item.get("id")
        if not isinstance(item_id, str) or not item_id.strip():
            error("item_id", "معرّف البند مطلوب كنص غير فارغ.")
            continue
        axis_name = item.get("axis")
        if not isinstance(axis_name, str):
            error("item_axis", "اسم محور البند يجب أن يكون نصاً.", item_id)
            continue
        axis = axis_by_name.get(axis_name)
        if not isinstance(item.get("text"), str) or not item["text"].strip():
            error("item_text", "نص البند فارغ.", item_id)
        if not axis:
            error("item_axis", "البند لا ينتمي إلى محور معروف.", item_id)
        elif item.get("measure") not in axis.get("indicators", []):
            error("item_measure", "حدد المؤشر الذي يقيسه البند، ويجب أن يطابق مؤشراً للمحور.", item_id)
        scale = item.get("response_scale") or manifest.get("response_scale")
        if not isinstance(scale, list) or len(scale) < 2 or not all(isinstance(option, str) for option in scale):
            error("response_scale", "بدائل الاستجابة غير موضحة.", item_id)
        elif len(set(scale)) != len(scale):
            error("response_scale_unique", "بدائل الاستجابة يجب أن تكون مميزة.", item_id)
        elif isinstance(manifest.get("scoring_key"), dict):
            if set(scale) != set(manifest["scoring_key"]):
                error("response_scoring_match", "بدائل الاستجابة لا تطابق مفتاح التصحيح.", item_id)
        if item.get("source_ids") is not None and (
            not isinstance(item["source_ids"], list)
            or not all(isinstance(source_id, str) for source_id in item["source_ids"])
        ):
            error("source_ids", "معرّفات مصادر البند يجب أن تكون قائمة نصية.", item_id)
            continue
        if not (item.get("source_ids") or item.get("researcher_derived") is True and item.get("rationale")):
            error("item_derivation", "اربط البند بمصدر متحقق أو وضّح اشتقاق الباحث ومبرره.", item_id)
        if verified_sources is not None:
            for source_id in item.get("source_ids", []):
                source = verified_sources.get(source_id)
                if not isinstance(source, dict) or source.get("status") != "verified":
                    error("unverified_source", "البند يستند إلى مصدر غير verified.", {"item": item_id, "source": source_id})
        text = item["text"] if isinstance(item.get("text"), str) else ""
        normalized = norm(text)
        for word in FORBIDDEN:
            if re.search(r"(?<!\w)" + re.escape(norm(word)) + r"(?!\w)", normalized):
                warnings.append({
                    "check": "wording", "message": f"راجع النفي/التفضيل أو كلمة «{word}» وفق G12.",
                    "evidence": {"item": item_id, "text": text},
                })
        if CONJUNCTION.search(text):
            warnings.append({
                "check": "single_idea", "message": "تحقق يدوياً من أن البند لا يقيس فكرتين.",
                "evidence": {"item": item_id, "text": text},
            })
        control_pair = item.get("control_pair")
        if control_pair:
            if not isinstance(control_pair, str):
                error("control_pair", "معرّف زوج الضبط يجب أن يكون نصاً.", item_id)
                continue
            partner = item_by_id.get(control_pair)
            if not partner or partner.get("control_pair") != item_id:
                error("control_pair", "زوج الضبط يجب أن يكون متبادلاً ويربط بندين موجودين.", item_id)
            elif item_id < control_pair:
                warnings.append({
                    "check": "control_pair_review",
                    "message": "تحقق يدوياً من أن بندي الضبط متكافئان في المعنى ومختلفان في الصياغة/الاتجاه المقصود.",
                    "evidence": [item_id, control_pair],
                })

    key = manifest.get("scoring_key")
    if not isinstance(key, dict) or not key:
        error("scoring_key", "مفتاح تصحيح الدرجات مطلوب.")
    else:
        values = list(key.values())
        if not all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values):
            error("scoring_key_values", "قيم مفتاح التصحيح يجب أن تكون رقمية.")
        elif len(set(values)) != len(values):
            error("scoring_key_unique", "قيم بدائل الاستجابة يجب أن تكون مميزة.")
        reverse = manifest.get("reverse_scoring_key")
        if any(item.get("reverse_scored") is True for item in items if isinstance(item, dict)):
            if not isinstance(reverse, dict) or set(reverse) != set(key):
                error("reverse_scoring_key", "وفّر مفتاحاً عكسياً يغطي كل بدائل الاستجابة.")
            elif all(isinstance(value, (int, float)) and not isinstance(value, bool) for value in values) and all(
                isinstance(value, (int, float)) and not isinstance(value, bool) for value in reverse.values()
            ):
                minimum, maximum = min(values), max(values)
                expected = {option: minimum + maximum - score for option, score in key.items()}
                if reverse != expected:
                    error("reverse_scoring_values", "مفتاح عكس الدرجات لا يعكس المدى الأصلي.")

    intervals = manifest.get("class_intervals")
    if not isinstance(intervals, list) or not intervals:
        error("class_intervals", "أدرج جدول فئات المتوسطات ومعيار الحكم وفق G12.")
    else:
        parsed = []
        for interval in intervals:
            try:
                low, high = float(interval["min"]), float(interval["max"])
            except (KeyError, TypeError, ValueError):
                error("interval_shape", "كل فئة تحتاج min وmax رقميين.", interval)
                continue
            if low > high:
                error("interval_order", "حدود الفئة معكوسة.", interval)
            parsed.append((low, high, interval.get("label", "")))
        parsed.sort()
        for previous, current in zip(parsed, parsed[1:]):
            if current[0] <= previous[1]:
                error("interval_overlap", "فئات المتوسطات متداخلة.", [previous, current])
            elif abs(current[0] - previous[1]) > 0.011:
                error("interval_gap", "يوجد فراغ بين فئات المتوسطات.", [previous, current])
        if parsed and isinstance(key, dict) and key and all(
            isinstance(value, (int, float)) and not isinstance(value, bool) for value in key.values()
        ):
            if abs(parsed[0][0] - min(key.values())) > 0.011:
                error("interval_coverage", "أدنى فئة لا تبدأ عند أدنى درجة في مفتاح التصحيح.")
            if abs(parsed[-1][1] - max(key.values())) > 0.011:
                error("interval_coverage", "أعلى فئة لا تنتهي عند أعلى درجة في مفتاح التصحيح.")

    polarities = [item.get("polarity") for item in items if isinstance(item, dict)]
    declared_polarities = [value for value in polarities if value in ("positive", "negative")]
    if declared_polarities:
        counts = {polarity: declared_polarities.count(polarity) for polarity in ("positive", "negative")}
        if min(counts.values()) == 0 or abs(counts["positive"] - counts["negative"]) > 1:
            warnings.append({
                "check": "polarity_balance",
                "message": "راجع توازن البنود الإيجابية والسلبية وفق G12؛ لا تُعكس صياغة بند لمجرد تحقيق التوازن.",
                "evidence": counts,
            })
    else:
        warnings.append({
            "check": "polarity_balance",
            "message": "لم تُسجل قطبية البنود؛ راجع توازن الصياغة الإيجابية والسلبية وفق G12.",
            "evidence": None,
        })

    report = {
        "status": "FAIL" if errors else "REVIEW_REQUIRED" if warnings else "STRUCTURE_OK",
        "errors": errors,
        "warnings": warnings,
        "human_review_required": True,
        "note": "الفحص البنيوي لا يثبت الصدق أو ملاءمة كل بند؛ طابق البنود مع تعريفات البناء ومؤشراته ومصادره يدوياً.",
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="UTF-8 JSON instrument specification")
    parser.add_argument("--thesis", help="Thesis Markdown used for construct-name cross-check")
    parser.add_argument("--passport", help="Passport directory; verifies all referenced source IDs")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        manifest = json.loads(pathlib.Path(args.manifest).read_text(encoding="utf-8"))
        thesis = pathlib.Path(args.thesis).read_text(encoding="utf-8") if args.thesis else None
        verified_sources = None
        if args.passport:
            passport_dir = pathlib.Path(args.passport)
            index = json.loads((passport_dir / "index.json").read_text(encoding="utf-8"))
            sources_bytes = (passport_dir / "sources.json").read_bytes()
            expected_hash = index["fragments"]["sources"]["sha256"]
            if hashlib.sha256(sources_bytes).hexdigest() != expected_hash:
                raise ValueError("passport sources.json hash mismatch")
            verified_sources = json.loads(sources_bytes.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print("خطأ في قراءة المدخل:", exc, file=sys.stderr)
        return 2
    report = check(manifest, thesis, verified_sources)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else
          f"{report['status']}: {len(report['errors'])} أخطاء، {len(report['warnings'])} تنبيهات. {report['note']}")
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
