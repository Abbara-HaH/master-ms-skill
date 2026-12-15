import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from scripts.format_check import (
    Rep,
    check_citation_section_rules,
    check_outline_structure,
    check_quotes,
    check_title,
)


class CitationSectionRulesTests(unittest.TestCase):
    def check_h13(self, text):
        report = Rep()
        check_citation_section_rules(text, report)
        return next(item for item in report.items if item["check"].startswith("الأقسام بلا مراجع"))

    def test_introduction_may_cite_a_source(self):
        item = self.check_h13("# الفصل الأول\n## 1 مقدمة البحث\nخلفية موثقة (باحث، 2020، 5).")
        self.assertEqual(item["level"], "OK")

    def test_chapter_one_citations_are_flagged_for_necessity_review(self):
        report = Rep()
        check_citation_section_rules(
            "# الفصل الأول: الإطار المنهجي\n"
            "## 1 مقدمة البحث\nخلفية عامة بلا توثيق.\n"
            "## 2 مشكلة البحث\nصياغة الباحث للمشكلة.\n"
            "# الفصل الثاني: دراسات سابقة\n"
            "## دراسات عربية\nعرض دراسة (باحث، 2020، 5).\n",
            report,
        )
        item = next(result for result in report.items if result["check"] == "استشهادات الفصل الأول (H23)")
        self.assertEqual(item["level"], "OK")
        report = Rep()
        check_citation_section_rules(
            "# الفصل الأول: الإطار المنهجي\n"
            "## 1 مقدمة البحث\nخلفية موثقة (باحث، 2020، 5).\n"
            "# الفصل الثاني: دراسات سابقة\n"
            "## دراسات عربية\nعرض دراسة (كاتب، 2021، 8).\n",
            report,
        )
        item = next(result for result in report.items if result["check"] == "استشهادات الفصل الأول (H23)")
        self.assertEqual(item["level"], "WARN")
        self.assertIn("1 استشهاداً", item["msg"])

    def test_reference_list_is_not_counted_as_chapter_one_citations(self):
        report = Rep()
        check_citation_section_rules(
            "# الفصل الأول: الإطار المنهجي\n"
            "## 1 مقدمة البحث\nمقدمة قصيرة.\n"
            "## 9 المراجع\nباحث (2020، ص 5). عنوان المصدر.\n"
            "# الفصل الثاني: دراسات سابقة\n",
            report,
        )
        item = next(result for result in report.items if result["check"] == "استشهادات الفصل الأول (H23)")
        self.assertEqual(item["level"], "OK")

    def test_problem_section_cannot_cite_a_source(self):
        item = self.check_h13("# الفصل الأول\n## 2 مشكلة البحث\nتستند المشكلة إلى (باحث، 2020، 5).")
        self.assertEqual(item["level"], "ERROR")
        self.assertIn("مشكلة البحث", item["msg"])

    def test_summary_and_conclusion_headings_are_protected(self):
        for heading in ("ملخص", "خاتمة البحث"):
            with self.subTest(heading=heading):
                item = self.check_h13(
                    "# الفصل الخامس\n## " + heading + "\n"
                    "استناداً إلى (باحث، 2020، 5) تُعرض الخلاصة."
                )
                self.assertEqual(item["level"], "ERROR")

    def test_limits_of_inference_is_not_research_boundaries(self):
        item = self.check_h13(
            "# الفصل الثالث\n### 3.3.3 حدود الاستدلال من المسوح السابقة\n"
            "توضح الدراسة السابقة (باحث، 2020، 5) حدود الاستدلال."
        )
        self.assertEqual(item["level"], "OK")

    def test_separate_list_items_are_not_one_repeated_citation_paragraph(self):
        report = Rep()
        check_citation_section_rules(
            "- التوفر (باحث، 2020، 5)\n- الجودة (باحث، 2020، 6)",
            report,
        )
        item = next(result for result in report.items if result["check"].startswith("تكرار المرجع"))
        self.assertEqual(item["level"], "OK")


class QuotationTests(unittest.TestCase):
    def test_long_reference_title_is_not_treated_as_direct_quotation(self):
        report = Rep()
        check_quotes(
            '# الفصل\nنص بحثي موجز.\n# المراجع\n- مؤلف. (2020). '
            '«عنوان أكاديمي طويل يتجاوز حد الاقتباس اللفظي في متن البحث».\n',
            report,
        )
        self.assertTrue(all(item["level"] == "OK" for item in report.items))

    def test_arabic_page_citation_after_quote_is_recognized(self):
        report = Rep()
        check_quotes(
            "# الفصل\n«عبارة منقولة قصيرة» (باحث، 2020، ص 4).\n",
            report,
        )
        item = next(result for result in report.items if result["check"] == "الاقتباسات")
        self.assertEqual(item["level"], "OK")

    def test_quote_without_page_is_still_reported(self):
        report = Rep()
        check_quotes("# الفصل\n«عبارة منقولة قصيرة» (باحث، 2020).\n", report)
        item = next(result for result in report.items if result["check"] == "الاقتباسات")
        self.assertEqual(item["level"], "ERROR")


class OutlineStructureTests(unittest.TestCase):
    def build_valid_outline(self):
        chapter_one = [
            "مقدمة البحث", "مشكلة البحث", "أهمية البحث", "أهداف البحث", "أسئلة البحث",
            "متغيرات البحث", "فرضيات البحث", "حدود البحث", "مصطلحات البحث",
        ]
        lines = ["# الفصل الأول: الإطار المنهجي للبحث"]
        lines.extend("## %d. %s" % (number, title) for number, title in enumerate(chapter_one, 1))
        lines.extend([
            "# الفصل الثاني: الدراسات السابقة",
            "## 1. دراسات عربية",
            "1. الدراسة الأولى. " + "تفصيل للدراسة وهدفها ومنهجها وعينتها وأداتها ونتائجها وحدودها، مع تحليل الباحث لصلتها بموضوع البحث الحالي. " * 2,
            "2. الدراسة الثانية. " + "تفصيل للدراسة وهدفها ومنهجها وعينتها وأداتها ونتائجها وحدودها، مع تحليل الباحث لصلتها بموضوع البحث الحالي. " * 2,
            "## 2. دراسات أجنبية",
            "1. دراسة أجنبية. " + "تفصيل للدراسة وهدفها ومنهجها وعينتها وأداتها ونتائجها وحدودها، مع تحليل الباحث لصلتها بموضوع البحث الحالي. " * 2,
            "## 3. التعقيب على الدراسات السابقة",
            "## 4. أوجه الإفادة من الدراسات السابقة",
        ])
        return "\n\n".join(lines)

    def test_guide_numbering_and_section_order_pass(self):
        report = Rep()
        check_outline_structure(self.build_valid_outline(), report)
        item = next(result for result in report.items if result["check"] == "ترقيم الأقسام")
        self.assertEqual(item["level"], "OK", item["msg"])

    def test_missing_benefits_and_unlisted_study_numbers_warn(self):
        text = (
            "# الفصل الأول: الإطار المنهجي للبحث\n"
            "## 1.1 مقدمة البحث\nنص.\n"
            "# الفصل الثاني: الدراسات السابقة\n"
            "## 2.1 دراسات عربية\n"
            "عرض دراسة سابقة هدفها وصف الظاهرة باستخدام المنهج الوصفي وعينة من السكان، "
            "وذكرت الأداة والنتائج وحدودها وصلتها بالبحث الحالي من دون إعطائها رقماً مستقلاً. "
            "ويحتاج هذا العرض إلى استكمال بيانات الدراسة والتحقق من نصها الكامل قبل اعتمادها.\n"
            "## 2.2 دراسات أجنبية\n"
            "## 2.3 التعقيب على الدراسات السابقة\n"
        )
        report = Rep()
        check_outline_structure(text, report)
        item = next(result for result in report.items if result["check"] == "ترقيم الأقسام")
        self.assertEqual(item["level"], "WARN")
        self.assertIn("أوجه الإفادة", item["msg"])
        self.assertIn("بلا رقم", item["msg"])

    def test_chapter_heading_is_not_mistaken_for_the_thesis_title(self):
        report = Rep()
        check_title(
            "# الفصل الأول: الإطار المنهجي للبحث\n## مقدمة البحث\nنص.\n# المراجع\nقائمة.",
            None,
            report,
        )
        item = next(result for result in report.items if result["check"] == "العنوان")
        self.assertEqual(item["level"], "WARN")
        self.assertIn("لم يُعثر على عنوان", item["msg"])


if __name__ == "__main__":
    unittest.main()
