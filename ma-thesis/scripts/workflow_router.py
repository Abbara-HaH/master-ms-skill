#!/usr/bin/env python3
"""اختر الوضع والخطوة التالية من طلب الباحث ومرحلة الجواز."""
import argparse
import json
import pathlib
import shlex
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import passport


MODES = {
    "full": "كتابة الرسالة كاملة مرحلياً؛ لا تتجاوز موافقات الباحث.",
    "plan": "إعداد المخطط البحثي ذي العناصر الأربعة عشر.",
    "write": "كتابة أو استكمال قسم محدد من الرسالة.",
    "lit": "البحث عن الدراسات السابقة والتحقق منها واستخراجها.",
    "continue": "استئناف المرحلة التالية وفق حالة الجواز.",
    "fix": "تصحيح نص قائم مع توثيق التغيير وموافقة الباحث عند الحاجة.",
    "adapt": "تكييف نص موجود مع دليل المعهد.",
    "review": "مراجعة النص الكامل عبر critic وintegrity وverifier.",
    "verify": "التحقق من مصدر أو إحالة علمية.",
    "instrument": "إعداد أو تدقيق أداة الدراسة.",
    "humanize": "إعادة صياغة الأسلوب مع حماية المعنى والبيانات.",
    "calibrate": "معايرة أسلوب الباحث من عينة معتمدة.",
    "format": "فحص التنسيق والأسلوب والاكتمال.",
    "status": "عرض حالة الجواز والمرحلة والمعلقات.",
    "save": "حزم الجواز للتسليم والاستئناف.",
    "load": "استعادة حزمة جواز مرفوعة والتحقق منها.",
}

STAGE_MODES = {
    "S0": ("setup", "جمع بيانات المشروع والتحقق من الإضافة والجواز."),
    "S1": ("title", "مراجعة العنوان وموافقة الباحث."),
    "S2": ("plan", "إنشاء المخطط ومراجعته قبل موافقة S2."),
    "S3": ("write-chapter1", "إنشاء بنود الفصل الأول باستثناء المقدمة."),
    "S4": ("lit", "التحقق من قائمة الدراسات ثم كتابة الفصل الثاني."),
    "S5": ("write-chapter3", "إنشاء الإطار النظري والفصل الثالث."),
    "G-A": ("review-gate", "تشغيل الوكلاء الثلاثة على نسخة محفوظة واحدة."),
    "S6": ("write-chapter4", "كتابة الإطار العملي من معلومات الباحث فقط."),
    "S7": ("write-chapter5", "كتابة النتائج من بيانات الباحث المسجلة فقط."),
    "S8": ("write-intro-abstracts", "كتابة المقدمة والملخصين بعد اكتمال الفصول."),
    "G-B": ("review-gate", "مراجعة النسخة الأنسيّة عبر الوكلاء الثلاثة."),
    "S9": ("finalize", "الفحص النهائي والتسليم بعد الموافقات المطلوبة."),
}

GUIDE_BY_STAGE = {
    "S0": [],
    "S1": ["references/guide/G05_اختيار_الموضوع_وصياغة_العنوان.md"],
    "S2": ["references/rules_core.md", "references/guide/G15_إجراءات_التسجيل_والسيمنارات_والحكم.md",
           "templates/plan_template.md"],
    "S3": ["references/guide/G07_الأهداف_والأسئلة_والمتغيرات.md",
           "references/guide/G08_الفرضيات_والحدود_والمصطلحات.md"],
    "S4": ["references/literature_review_protocol.md", "references/guide/G09_الدراسات_السابقة_والإطار_النظري.md"],
    "S5": ["references/chapter_architecture_map.md", "references/guide/G09_الدراسات_السابقة_والإطار_النظري.md"],
    "G-A": ["references/failure_modes_thesis.md", "references/review_profile.json"],
    "S6": ["references/chapter4_5_architecture.md", "references/guide/G10_منهج_البحث.md",
           "references/guide/G11_المجتمع_والعينة.md", "references/guide/G12_أدوات_البحث_والإحصاء.md"],
    "S7": ["references/chapter4_5_architecture.md", "references/guide/G13_عرض_النتائج_والجداول_والأشكال.md",
           "references/quantitative_writing_patterns.md"],
    "S8": ["references/guide/G06_المقدمة_والمشكلة_والأهمية.md", "references/guide/G04_مكونات_الرسالة_والنماذج_والملخص.md"],
    "G-B": ["references/failure_modes_thesis.md", "references/review_profile.json"],
    "S9": ["templates/compliance_report.md"],
}


def command(root, *parts):
    return " ".join([shlex.quote(sys.executable), shlex.quote(str(root / "scripts" / parts[0]))] +
                    [shlex.quote(str(part)) for part in parts[1:]])


def checks_for(mode, root):
    p = lambda *args: command(root, *args)
    if mode == "plan":
        return [
            p("format_check.py", "drafts/plan.md", "--kind", "plan"),
            p("style_lint.py", "drafts/plan.md"),
        ]
    if mode in ("write-chapter1", "write-chapter3", "write-chapter4", "write-intro-abstracts"):
        return [
            p("format_check.py", "drafts/المسودة.md", "--kind", "thesis"),
            p("style_lint.py", "drafts/المسودة.md"),
        ]
    if mode == "write-chapter5":
        return [
            p("format_check.py", "drafts/ch5.md", "--kind", "thesis", "--registry", "passport/data_registry.json"),
            p("style_lint.py", "drafts/ch5.md"),
        ]
    if mode == "review-gate":
        return [p("passport.py", "--dir", "passport", "validate")]
    if mode == "finalize":
        return [
            p("passport.py", "--dir", "passport", "validate"),
            p("format_check.py", "drafts/final.md", "--kind", "thesis", "--final",
              "--passport", "passport", "--registry", "passport/data_registry.json"),
            p("style_lint.py", "drafts/final.md"),
        ]
    if mode in ("lit", "verify", "review"):
        return [p("passport.py", "--dir", "passport", "validate")]
    if mode == "status":
        return [
            p("passport.py", "--dir", "passport", "show"),
            p("passport.py", "--dir", "passport", "validate"),
        ]
    if mode in ("write", "fix", "adapt", "humanize"):
        return [
            p("format_check.py", "drafts/المسودة.md", "--kind", "thesis"),
            p("style_lint.py", "drafts/المسودة.md"),
        ]
    if mode == "format":
        return [
            p("format_check.py", "drafts/المسودة.md", "--kind", "thesis"),
            p("style_lint.py", "drafts/المسودة.md"),
        ]
    if mode == "instrument":
        return [
            p("instrument_check.py", "instrument.json", "--thesis", "drafts/thesis.md",
              "--passport", "passport", "--json"),
            p("style_lint.py", "drafts/instrument.md", "--kind", "instrument"),
        ]
    if mode == "save":
        return [p("passport.py", "--dir", "passport", "pack", "outputs/passport_manual.zip")]
    if mode == "load":
        return [p("passport.py", "restore", "ARCHIVE.zip", "--dir", "passport")]
    if mode == "setup":
        return [p("session_guard.py", "--dir", "passport", "status", "--plugin-root", root)]
    return []


def route(args):
    project = passport.Passport(pathlib.Path(args.passport))
    try:
        index = project.index()
        errors, _ = passport.validate(project)
    except passport.PassportError as exc:
        if not project.ipath.exists():
            index = None
            errors = []
        else:
            raise ValueError(str(exc)) from exc
    if errors:
        raise ValueError("الجواز غير صالح؛ أصلحه أو استعد نسخة صحيحة قبل اختيار المرحلة: " + "؛ ".join(errors[:5]))
    stage = index["stage"] if index else "S0"
    if args.intent in ("auto", "continue"):
        mode, reason = STAGE_MODES[stage]
    elif args.intent in MODES:
        mode = args.intent
        reason = "اختير الوضع من معنى طلب الباحث؛ لا يغيّر هذا اختيار المرحلة أو تجاوز بوابة."
    else:
        raise ValueError("وضع غير معروف: " + args.intent)
    root = pathlib.Path(args.plugin_root).resolve()
    read_first = GUIDE_BY_STAGE[stage] if args.intent in ("auto", "continue") else []
    missing_references = [relative for relative in read_first if not (root / relative).is_file()]
    if missing_references:
        raise ValueError("خريطة المرحلة تشير إلى ملفات غير موجودة: " + "، ".join(missing_references))
    result = {
        "stage": stage,
        "mode": mode,
        "reason": reason,
        "read_first": read_first,
        "checks": checks_for(mode, root) if index is not None else [],
        "passport_exists": index is not None,
        "must_stop_for_user": stage in ("S0", "S1", "S2", "S3", "S4", "S5", "G-A", "S6", "S7", "S8", "G-B", "S9"),
        "next_stage_requires_confirmation": stage in ("S0", "S1", "S2", "S3", "S4", "S5", "G-A", "S6", "S7", "S8", "G-B"),
        "router_is_read_only": True,
    }
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"المرحلة: {stage}\nالوضع التالي: {mode}\nالسبب: {reason}")
        if result["read_first"]:
            print("اقرأ أولاً:\n" + "\n".join(f"- {item}" for item in result["read_first"]))
        if result["checks"]:
            print("فحوص CLI (عدّل المسارات النائبة قبل التشغيل):\n" + "\n".join(result["checks"]))
        print("الموجّه لا يكتب الملفات ولا يغيّر المرحلة؛ اتبع شرط موافقة الباحث.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--passport", default="passport")
    parser.add_argument("--plugin-root", default=str(pathlib.Path(__file__).resolve().parent.parent))
    parser.add_argument("--intent", choices=("auto", *MODES), default="auto")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        return route(args)
    except (OSError, KeyError, ValueError) as exc:
        print("تعذر اختيار المسار:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
