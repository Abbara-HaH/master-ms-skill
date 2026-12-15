#!/usr/bin/env python3
"""Flag likely cross-document inconsistencies in thesis Markdown for human review."""
import argparse
import json
import pathlib
import re
import sys
import unicodedata
from typing import Dict, List, Optional, Tuple


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).casefold()
    text = re.sub(r"[\u064B-\u065F\u0670\u0640]", "", text)
    return text.translate(str.maketrans({
        "أ": "ا", "إ": "ا", "آ": "ا", "ى": "ي", "ة": "ه",
        "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4",
        "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
    }))


def sections(text: str) -> List[Tuple[int, str, str]]:
    result = []
    current = None
    body = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.+)$", line)
        if match:
            if current:
                result.append((current[0], current[1], "\n".join(body)))
            current = (len(match.group(1)), match.group(2).strip())
            body = []
        elif current:
            body.append(line)
    if current:
        result.append((current[0], current[1], "\n".join(body)))
    return result


def find_section(all_sections, *terms):
    normalized_terms = tuple(normalize(term) for term in terms)
    return next(
        ((level, title, body) for level, title, body in all_sections
         if any(term in normalize(title) for term in normalized_terms)),
        None,
    )


def numbered_entries(body: str) -> Dict[str, str]:
    entries = {}
    current_id = None
    current_lines = []
    for line in body.splitlines() + [""]:
        match = re.match(r"^\s*(?:[-*]\s*)?(?:\(?([0-9٠-٩]+|[A-Za-z])\)?[.)\-:]\s+)(.+)$", line)
        if match:
            if current_id:
                entries[current_id] = " ".join(current_lines).strip()
            current_id = match.group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
            current_lines = [match.group(2).strip()]
        elif current_id and line.strip():
            current_lines.append(line.strip())
        elif current_id:
            entries[current_id] = " ".join(current_lines).strip()
            current_id, current_lines = None, []
    if current_id:
        entries[current_id] = " ".join(current_lines).strip()
    return entries


def check(thesis: str, instrument: Optional[str] = None) -> dict:
    findings = []
    thesis_sections = sections(thesis)
    questions = find_section(thesis_sections, "اسئلة البحث", "تساؤلات البحث", "تساؤل البحث")
    objectives = find_section(thesis_sections, "اهداف البحث", "اهداف الدراسة")
    hypotheses = find_section(thesis_sections, "فرضيات البحث", "فرضيات الدراسة", "الفرضيات")
    toc = find_section(thesis_sections, "فهرس المحتويات", "جدول المحتويات", "المحتويات")
    extracted = {
        "questions": numbered_entries(questions[2]) if questions else {},
        "objectives": numbered_entries(objectives[2]) if objectives else {},
        "hypotheses": numbered_entries(hypotheses[2]) if hypotheses else {},
    }

    for label, section in (("questions", questions), ("objectives", objectives), ("hypotheses", hypotheses), ("toc", toc)):
        if section is None:
            findings.append({
                "kind": "missing_section", "severity": "review",
                "location": label, "evidence": None,
                "detail": f"لم يُعثر على قسم {label}؛ تعذّر فحص روابطه آلياً.",
            })

    if questions and hypotheses:
        q_ids = set(extracted["questions"])
        if q_ids:
            for hypothesis_id, statement in extracted["hypotheses"].items():
                refs = re.findall(r"(?:السؤال|سؤال)\s*([0-9٠-٩]+)", normalize(statement))
                for ref in refs:
                    if ref not in q_ids:
                        findings.append({
                            "kind": "stale_question_reference", "severity": "review",
                            "location": f"hypothesis {hypothesis_id}",
                            "evidence": statement, "detail": f"الفرضية تشير إلى السؤال {ref} غير الموجود.",
                        })
        else:
            findings.append({
                "kind": "question_hypothesis_alignment", "severity": "human_review",
                "location": "questions ↔ hypotheses",
                "evidence": {"questions": questions[2], "hypotheses": extracted["hypotheses"]},
                "detail": "تعذّر استخراج أرقام الأسئلة آلياً؛ راجع ارتباط السؤال الرئيس بالفرضيات يدوياً.",
            })
    if questions and objectives:
        findings.append({
            "kind": "question_objective_alignment", "severity": "human_review",
            "location": "questions ↔ objectives",
            "evidence": {"questions": extracted["questions"], "objectives": extracted["objectives"]},
            "detail": "قارن كل سؤال بهدف واحد أو أكثر؛ المطابقة الدلالية لا تُحسم آلياً.",
        })
    if hypotheses and objectives:
        findings.append({
            "kind": "hypothesis_objective_alignment", "severity": "human_review",
            "location": "hypotheses ↔ objectives",
            "evidence": {"hypotheses": extracted["hypotheses"], "objectives": extracted["objectives"]},
            "detail": "تحقق يدوياً من أن الفرضيات قابلة للاختبار وتغطي الأهداف المقابلة.",
        })

    if toc:
        toc_text = normalize(toc[2])
        chapter_titles = [title for _, title, _ in thesis_sections if re.search(r"الفصل\s+[0-9٠-٩]+", title)]
        actual_ordinals = {
            re.search(r"الفصل\s+([0-9٠-٩]+)", normalize(title)).group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
            for title in chapter_titles
        }
        for title in chapter_titles:
            if normalize(title) not in toc_text:
                findings.append({
                    "kind": "missing_toc_chapter", "severity": "review",
                    "location": title, "evidence": title,
                    "detail": "عنوان فصل ظاهر في النص ولا يظهر مطابقاً في فهرس المحتويات.",
                })
        intro = find_section(thesis_sections, "مقدمة")
        if intro:
            intro_text = normalize(intro[2])
            mentioned_ordinals = {
                match.group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
                for match in re.finditer(r"الفصل\s+([0-9٠-٩]+)", intro_text)
            }
            for ordinal in sorted(mentioned_ordinals - actual_ordinals):
                findings.append({
                    "kind": "stale_intro_chapter_reference", "severity": "review",
                    "location": "مقدمة الرسالة", "evidence": f"الفصل {ordinal}",
                    "detail": "المقدمة تشير إلى رقم فصل غير موجود في بنية الرسالة الحالية.",
                })
            for title in chapter_titles:
                ordinal_match = re.search(r"الفصل\s+([0-9٠-٩]+)", normalize(title))
                ordinal = ordinal_match.group(1).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")) if ordinal_match else ""
                if ordinal and ordinal not in mentioned_ordinals:
                    findings.append({
                        "kind": "intro_chapter_description", "severity": "human_review",
                        "location": "مقدمة الرسالة", "evidence": title,
                        "detail": "راجع وصف الفصل في المقدمة يدوياً؛ قد تكون اللمحة العامة موجزة أو القائمة قديمة.",
                    })

    axis_names = []
    if instrument:
        inst_sections = sections(instrument)
        axis_names = [title.split(":", 1)[-1].strip() for _, title, _ in inst_sections
                      if any(marker in normalize(title) for marker in ("محور", "بعد", "axis"))]
        theory_titles = [title for _, title, _ in thesis_sections
                         if any(marker in normalize(title) for marker in ("محور", "بعد", "مفهوم", "اطار"))]
        theory_normalized = normalize(" ".join(theory_titles + [body for _, _, body in thesis_sections]))
        for axis in axis_names:
            if normalize(axis) not in theory_normalized:
                findings.append({
                    "kind": "instrument_axis_missing_from_theory", "severity": "review",
                    "location": axis, "evidence": axis,
                    "detail": "محور الأداة لا يظهر لفظياً في النص النظري؛ تحقق من التغطية والتعريف لا من الاسم فقط.",
                })
        findings.append({
            "kind": "instrument_construct_alignment", "severity": "human_review",
            "location": "instrument ↔ theoretical chapter",
            "evidence": axis_names,
            "detail": "التحقق الآلي لفظي فقط؛ طابق كل بند مع تعريف البناء والمؤشر النظري.",
        })

    return {
        "status": "REVIEW_REQUIRED" if findings else "NO_STATIC_FLAGS",
        "automated_semantic_validation": False,
        "sections_found": {
            "questions": bool(questions), "objectives": bool(objectives),
            "hypotheses": bool(hypotheses), "toc": bool(toc),
        },
        "extracted": extracted,
        "findings": findings,
        "disclaimer": "غياب التنبيه لا يثبت الاتساق؛ يلزم فحص الباحث/المشرف للمعنى.",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("thesis")
    parser.add_argument("--instrument")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        thesis = pathlib.Path(args.thesis).read_text(encoding="utf-8")
        instrument = pathlib.Path(args.instrument).read_text(encoding="utf-8") if args.instrument else None
    except (OSError, UnicodeError) as exc:
        print("خطأ في قراءة الملف:", exc, file=sys.stderr)
        return 2
    report = check(thesis, instrument)
    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json else
          "\n".join(f"{item['severity']}: {item['kind']} — {item['detail']}" for item in report["findings"])
          or "لم تظهر مؤشرات آلية؛ لا يعني ذلك ثبوت الاتساق.")
    return 1 if any(item["severity"] == "review" for item in report["findings"]) else 0


if __name__ == "__main__":
    raise SystemExit(main())
