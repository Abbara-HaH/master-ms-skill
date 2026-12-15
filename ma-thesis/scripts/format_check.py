#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""format_check.py — فحص التنسيق والهيكل بأرقام الدليل (لا بأرقام من خارجه).

الاستخدام:
  format_check.py FILE [--kind thesis|plan|abstract] [--title "العنوان"] [--registry data_registry.json] [--json]

الأرقام (المرجع: references/rules_core.md وملفات الدليل):
  العنوان ≤ 15 كلمة (G05:357) · الملخص ≤ 400 كلمة، فقرة واحدة، كلمات مفتاحية ≤ 8، بلا استشهادات/جداول (G04)
  الفصول ≤ 5 (G04:246) · الإجمالي ≤ 30000 كلمة (G03:160) · الإطار النظري ≤ 25% (G09:754)
  المقدمة ≤ صفحتين (G06:391) · المخطط 14 عنصراً بترتيبه، 7–15 صفحة (G15:1480–1497)
  ترقيم الجداول/الأشكال متسلسل (G13:1282، 1307) · اقتباس حرفي برقم صفحة (G14:1339) · مطابقة المتن مع المراجع
[اجتهاد]: تقدير الصفحات من الكلمات (WORDS_PER_PAGE) تقريبي؛ الصفحات الحقيقية تُقاس في Word.
الخروج: 1 عند أي ERROR، 0 غير ذلك، 2 خطأ في المدخلات.
"""
import argparse, datetime, json, pathlib, re, subprocess, sys

AR = r"\u0621-\u064A"
DIAC = re.compile("[\u064B-\u0652\u0670\u0640]")
WORDS_PER_PAGE = 250  # [اجتهاد] خط 14، تباعد 1.5، هوامش 2.54
LIMITS = {"title_words": 15, "abstract_words": 400, "keywords": 8, "chapters": 5, "total_words": 30000,
          "theory_ratio": 0.25, "intro_pages": 2, "plan_pages": (7, 15), "pages": (40, 80), "quote_words": 15}
MODEL3 = ["الاطار المنهجي", "دراسات سابقة", "الاطار النظري", "الاطار العملي", "عرض النتائج"]
PLAN14 = ["مقدمة", "مشكلة", "اهمية", "اهداف", "اسئلة", "متغيرات", "فرضيات", "حدود", "ادوات", "المجتمع", "مصطلحات",
          "دراسات سابقة", "التعقيب", "المراجع"]
CIT = re.compile(r"\(([^()\n]*?)[،,]\s*((?:19|20)\d{2})(?:[،,]\s*([^()\n]*?))?\)")
NARR = re.compile(r"([\u0621-\u064A]+(?:\s+و[\u0621-\u064A]+)?(?:\s+وآخرين)?)\s*\(\s*((?:19|20)\d{2})\s*\)(?:[^()\n]{0,200}?\(\s*ص\s*[\d\-–]+\s*\))?")
QUOTE = re.compile(r"«([^»]{1,600})»|“([^”]{1,600})”|\"([^\"\n]{1,600})\"")
PLACE = re.compile(r"\[(?:الباحث|ادخل النتيجة|أدخل النتيجة|يحتاج مصدراً|يحتاج مصدرا|مقترح آلي)[^\]]*\]")


def norm(t):
    t = DIAC.sub("", t)
    for a in "أإآٱ":
        t = t.replace(a, "ا")
    return t.replace("ى", "ي").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))


def words(t):
    return re.findall(r"[" + AR + r"0-9A-Za-z]+", t)


def strip_md(t):
    t = re.sub(r"^```.*?^```", "", t, flags=re.S | re.M)
    t = re.sub(r"^\s*\|.*$", "", t, flags=re.M)
    t = re.sub(r"^\s*#{1,6}\s*", "", t, flags=re.M)
    t = PLACE.sub("", t)
    return re.sub(r"[*_>`]", "", t)


def sections(text):
    """قائمة (مستوى، عنوان، نص_القسم_حتى_العنوان_التالي)."""
    parts, cur = [], None
    for line in text.split("\n"):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            if cur:
                parts.append(cur)
            cur = [len(m.group(1)), m.group(2).strip(), []]
        elif cur is not None:
            cur[2].append(line)
    if cur:
        parts.append(cur)
    return [(l, h, "\n".join(b)) for l, h, b in parts]


class Rep:
    def __init__(self):
        self.items = []

    def add(self, level, check, msg, ref=""):
        self.items.append({"level": level, "check": check, "msg": msg, "ref": ref})


def check_title(text, title, rep):
    if not title:
        headings = re.findall(r"^#\s+(.+)$", text, re.M)
        first_heading = headings[0].strip() if headings else None
        title = (first_heading if first_heading
                 and not norm(first_heading).startswith("الفصل ") else None)
    if not title:
        rep.add("WARN", "العنوان", "لم يُعثر على عنوان (سطر # أو --title)", "G05:357"); return
    n = len(words(title))
    rep.add("ERROR" if n > LIMITS["title_words"] else "OK", "العنوان",
            "%d كلمة (الحد %d)" % (n, LIMITS["title_words"]), "G05:357")


def check_abstract(text, rep):
    secs = [s for s in sections(text) if "ملخص" in norm(s[1]) and "الاجنبية" not in norm(s[1]) and "اجنبي" not in norm(s[1])]
    if not secs:
        rep.add("WARN", "الملخص", "لا قسم «ملخص» في الملف", "G04:305"); return
    body = secs[0][2]
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    kw = [p for p in paras if norm(p).startswith("الكلمات المفتاحية")]
    prose = [p for p in paras if p not in kw and not p.startswith("|") and len(words(p)) > 25]
    if len(prose) != 1:
        rep.add("ERROR", "الملخص", "يجب فقرة واحدة؛ وُجد %d فقرات نثرية طويلة" % len(prose), "G04:311")
    if prose:
        n = len(words(strip_md(prose[0])))
        rep.add("ERROR" if n > LIMITS["abstract_words"] else "OK", "الملخص", "%d كلمة (الحد %d)" % (n, LIMITS["abstract_words"]), "G04:311")
        if CIT.search(prose[0]) or NARR.search(prose[0]):
            rep.add("ERROR", "الملخص", "يحتوي استشهاداً؛ الملخص بلا مراجع", "G04:317")
    if "|" in body:
        rep.add("ERROR", "الملخص", "يحتوي جدولاً؛ الملخص بلا جداول/أشكال", "G04:317")
    if not kw:
        rep.add("ERROR", "الملخص", "لا سطر «الكلمات المفتاحية»", "G04:313")
    else:
        k = re.sub(r"^[^:：]*[:：]", "", kw[0])
        ks = [x for x in re.split(r"[،,]", k) if x.strip()]
        rep.add("ERROR" if len(ks) > LIMITS["keywords"] else "OK", "الملخص", "%d كلمة مفتاحية (الحد %d، يفصل بينها فاصلة)" % (len(ks), LIMITS["keywords"]), "G04:319")


def check_chapters(text, rep):
    secs = sections(text)
    chap = [s for s in secs if re.match(r"^\s*الفصل", norm(s[1]))]
    if not chap:
        rep.add("WARN", "الفصول", "لا عناوين «الفصل …»", "G04:246"); return
    rep.add("ERROR" if len(chap) > LIMITS["chapters"] else "OK", "الفصول", "%d فصول (الحد %d)" % (len(chap), LIMITS["chapters"]), "G04:246")
    names = [norm(c[1]) for c in chap]
    pos = []
    for m in MODEL3:
        i = next((j for j, n in enumerate(names) if m in n), None)
        pos.append(i)
    present = [p for p in pos if p is not None]
    if present != sorted(present):
        rep.add("ERROR", "ترتيب الفصول", "ترتيب الفصول لا يطابق النموذج (3): " + " ← ".join(MODEL3), "G04:248")
    miss = [m for m, p in zip(MODEL3, pos) if p is None]
    if miss:
        rep.add("WARN", "الفصول", "فصول النموذج (3) غير موجودة بعد: " + "، ".join(miss), "G04:248")
    # الإجمالي والإطار النظري: الفصل = من عنوانه إلى الفصل التالي (مستوى ≤ مستواه)
    total = len(words(strip_md(text)))
    rep.add("ERROR" if total > LIMITS["total_words"] else "OK", "الحجم", "%d كلمة (الحد %d). الصفحات (40–80) تُقاس في Word؛ تقدير تقريبي ≈ %d صفحة [اجتهاد]" % (total, LIMITS["total_words"], round(total / WORDS_PER_PAGE)), "G03:160")
    lines = text.split("\n")
    th_words = 0
    inside = False
    lvl = 0
    for ln in lines:
        m = re.match(r"^(#{1,6})\s+(.*)$", ln)
        if m:
            if re.match(r"^\s*الفصل", norm(m.group(2))):
                inside = "الاطار النظري" in norm(m.group(2)); lvl = len(m.group(1))
            elif inside and len(m.group(1)) <= lvl:
                inside = False
            continue
        if inside:
            th_words += len(words(strip_md(ln)))
    if total:
        r = th_words / total
        rep.add("ERROR" if r > LIMITS["theory_ratio"] else "OK", "الإطار النظري", "%.0f%% من الكلمات (الحد %.0f%% من الصفحات؛ النسبة بالكلمات تقريب)" % (r * 100, LIMITS["theory_ratio"] * 100), "G09:754")
    for l, h, body in secs:
        if "مقدمه" in norm(h).replace("ة", "ه") and len(norm(h)) < 30:
            n = len(words(strip_md(body)))
            lim = LIMITS["intro_pages"] * WORDS_PER_PAGE
            rep.add("WARN" if n > lim else "OK", "المقدمة", "%d كلمة (≈%.1f صفحة؛ الحد صفحتان [تقدير])" % (n, n / WORDS_PER_PAGE), "G06:391")
            break


def _heading_number_and_title(heading):
    """Return a leading numeric heading label and its normalized title."""
    m = re.match(r"^\s*(\d+(?:\.\d+)*)\s*[.)،:：\-–—]?\s*(.*)$", heading)
    if not m:
        return None, norm(heading).replace("ة", "ه").strip(" :-–—")
    return m.group(1), norm(m.group(2)).replace("ة", "ه").strip(" :-–—")


def _heading_matches(title, aliases):
    return any(
        title == normalized or title.startswith(normalized + " ")
        for alias in aliases
        for normalized in [norm(alias).replace("ة", "ه").strip()]
    )


def check_outline_structure(text, rep):
    """Check the guide's numbered chapter-one items and chapter-two sections."""
    headings = []
    for line_no, line in enumerate(text.splitlines()):
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            headings.append((line_no, len(m.group(1)), m.group(2).strip()))

    chapters = []
    chapter_names = {"الاول": 1, "الثاني": 2, "الثالث": 3, "الرابع": 4, "الخامس": 5}
    for i, (line_no, level, title) in enumerate(headings):
        normalized = norm(title).replace("ة", "ه")
        match = re.match(r"^\s*الفصل\s+([^\s:：]+)", normalized)
        if match and match.group(1) in chapter_names:
            end = len(headings)
            for j in range(i + 1, len(headings)):
                if headings[j][1] <= level:
                    end = j
                    break
            children = [h for h in headings[i + 1:end] if h[1] == level + 1]
            chapters.append((chapter_names[match.group(1)], line_no, children))

    warnings = []
    first = next((children for number, _, children in chapters if number == 1), None)
    if first is not None:
        expected = [
            ("مقدمة البحث", "مقدمة"),
            ("مشكلة البحث", "المشكلة"),
            ("أهمية البحث", "أهمية"),
            ("أهداف البحث", "الأهداف"),
            ("أسئلة البحث", "تساؤلات البحث", "أسئلة"),
            ("متغيرات البحث", "متغيرات"),
            ("فرضيات البحث", "فرضيات"),
            ("حدود البحث", "حدود الدراسة", "حدود"),
            ("مصطلحات البحث", "المصطلحات", "مصطلحات"),
        ]
        observed_numbers = []
        observed_positions = []
        missing = []
        for index, aliases in enumerate(expected, 1):
            found = next(
                ((position, number, title) for position, h in enumerate(first)
                 for number, title in [_heading_number_and_title(h[2])]
                 if _heading_matches(title, aliases)),
                None,
            )
            if found is None:
                missing.append(aliases[0])
                continue
            position, number, _ = found
            observed_positions.append(position)
            observed_numbers.append((index, number))
        if missing:
            warnings.append("الفصل الأول: عناوين دليل المعهد غير الموجودة: " + "، ".join(missing))
        if observed_positions != sorted(observed_positions):
            warnings.append("الفصل الأول: ترتيب العناوين الداخلية لا يطابق ترتيب النموذج (3)")
        wrong = ["%d←%s" % (expected_number, number or "بلا رقم")
                 for expected_number, number in observed_numbers
                 if number != str(expected_number)]
        if wrong:
            warnings.append("الفصل الأول: الترقيم الداخلي المتوقع 1–9؛ الفروق (المتوقع←الموجود): " + "، ".join(wrong))

    second = next((children for number, _, children in chapters if number == 2), None)
    if second is not None:
        required = [
            ("دراسات عربية", "الدراسات العربية"),
            ("دراسات أجنبية", "الدراسات الأجنبية"),
            ("التعقيب على الدراسات السابقة", "التعقيب"),
            ("أوجه الإفادة من الدراسات السابقة", "أوجه الإفادة"),
        ]
        group_sections = []
        observed_positions = []
        missing = []
        for index, aliases in enumerate(required, 1):
            found = next(
                ((position, h, _heading_number_and_title(h[2]))
                 for position, h in enumerate(second)
                 if _heading_matches(_heading_number_and_title(h[2])[1], aliases)),
                None,
            )
            if found is None:
                missing.append(aliases[0])
            else:
                position, heading, (number, title) = found
                observed_positions.append(position)
                if index <= 2:
                    group_sections.append((heading, number, title))
        if missing:
            warnings.append("الفصل الثاني: عناوين النموذج المطلوبة (1–4) غير الموجودة: " + "، ".join(missing))
        if observed_positions != sorted(observed_positions):
            warnings.append("الفصل الثاني: ترتيب العناوين لا يطابق ترتيب النموذج (3)")
        wrong = ["%d←%s" % (expected_number, number or "بلا رقم")
                 for expected_number, aliases in enumerate(required, 1)
                 for heading in second
                 for number, title in [_heading_number_and_title(heading[2])]
                 if _heading_matches(title, aliases) and number != str(expected_number)]
        if wrong:
            warnings.append("الفصل الثاني: الترقيم الداخلي المتوقع 1–4؛ الفروق (المتوقع←الموجود): " + "، ".join(wrong))

        for heading, number, title in group_sections:
            start = heading[0] + 1
            end = len(text.splitlines())
            for line_no, level, _ in headings:
                if line_no > heading[0] and level <= heading[1]:
                    end = line_no
                    break
            body = "\n".join(text.splitlines()[start:end])
            study_paragraphs = [
                p for p in re.split(r"\n\s*\n", body)
                if len(words(strip_md(p))) >= 25
            ]
            if study_paragraphs:
                numbers = []
                for paragraph in study_paragraphs:
                    first_line = re.sub(r"[*_`]", "", paragraph.strip().splitlines()[0]).strip()
                    m = re.match(r"^(\d+)\s*[.)\-–]\s+", first_line)
                    numbers.append(int(m.group(1)) if m else None)
                expected_numbers = list(range(1, len(study_paragraphs) + 1))
                if numbers != expected_numbers:
                    label = "دراسات عربية" if "عربيه" in title else "دراسات أجنبية"
                    warnings.append("%s: رقّم كل دراسة على حدة من الأقدم إلى الأحدث (الموجود: %s)" %
                                    (label, "، ".join(str(n) if n is not None else "بلا رقم" for n in numbers)))

    rep.add("WARN" if warnings else "OK", "ترقيم الأقسام",
            "؛ ".join(warnings) if warnings else "ترقيم الفصلين الأول والثاني وعناوينهما يطابق نموذج الدليل",
            "نموذج (3)، G09")


def check_plan(text, rep):
    secs = [norm(h) for l, h, b in sections(text)]
    pos = []
    for k in PLAN14:
        i = next((j for j, h in enumerate(secs) if k in h and not (k == "مقدمة" and "ملخص" in h)), None)
        pos.append(i)
    miss = [k for k, p in zip(PLAN14, pos) if p is None]
    if miss:
        rep.add("ERROR", "مخطط البحث", "عناصر مفقودة من الـ14: " + "، ".join(miss), "G15:1480")
    present = [p for p in pos if p is not None]
    if present != sorted(present):
        rep.add("ERROR", "مخطط البحث", "ترتيب العناصر لا يطابق قائمة المخطط (G15:1482–1495)", "G15:1480")
    if not miss and present == sorted(present):
        rep.add("OK", "مخطط البحث", "14 عنصراً بالترتيب", "G15:1480")
    n = len(words(strip_md(text)))
    pg = n / WORDS_PER_PAGE
    lo, hi = LIMITS["plan_pages"]
    rep.add("WARN" if (pg < lo or pg > hi) else "OK", "حجم المخطط", "≈ %.1f صفحة (المسموح %d–%d؛ تقدير من %d كلمة [اجتهاد]، يُقاس في Word)" % (pg, lo, hi, n), "G15:1497")


def check_tables_figures(text, rep):
    for kind, pat in (("الجداول", r"جدول\s*\(\s*(\d+)\s*\)"), ("الأشكال", r"الشكل\s*\(\s*(\d+)\s*\)")):
        caps = []
        for ln in text.split("\n"):
            s = ln.strip().lstrip("*").strip()
            m = re.match(pat, s)
            if m:
                caps.append(int(m.group(1)))
        if caps:
            exp = list(range(1, len(caps) + 1))
            rep.add("OK" if caps == exp else "ERROR", "ترقيم " + kind, ("متسلسل 1..%d" % len(caps)) if caps == exp else "غير متسلسل: %s (المتوقع %s)" % (caps, exp), "G13:1282، 1307")
    # الجدول: عنوانه أعلى (سطر الرقم يتبعه جدول)
    ls = text.split("\n")
    for i, ln in enumerate(ls):
        if re.match(r"^\s*\**\s*جدول\s*\(\s*\d+\s*\)", ln):
            nxt = [x for x in ls[i + 1:i + 4] if x.strip()]
            if not (nxt and nxt[0].lstrip().startswith("|")):
                rep.add("WARN", "الجداول", "سطر %d: بعد عنوان الجدول لا يأتي الجدول مباشرة (العنوان أعلى الجدول)" % (i + 1), "G13:1283")


def check_quotes(text, rep):
    ref = next((s for s in sections(text)
                if norm(s[1]).strip(" .0123456789") in ("المراجع", "قائمة المراجع")), None)
    t = text if not ref else text.replace(ref[2], "")
    t = re.sub(r"^\s*\|.*$", "", t, flags=re.M)
    bad_page, too_long = [], []
    for m in QUOTE.finditer(t):
        q = next(g for g in m.groups() if g)
        if len(words(q)) < 3:
            continue
        tail = t[m.end(): m.end() + 60]
        if len(words(q)) >= LIMITS["quote_words"]:
            too_long.append(q[:40])
        if not re.search(
            r"\(\s*ص\s*\d|(?:19|20)\d{2}\s*[،,]\s*(?:ص\s*)?\d+",
            tail,
        ):
            bad_page.append(q[:40])
    rep.add("ERROR" if bad_page else "OK", "الاقتباسات", "%d اقتباس بلا رقم صفحة" % len(bad_page) + ((": " + "؛ ".join(bad_page[:3])) if bad_page else ""), "G14:1339")
    rep.add("ERROR" if too_long else "OK", "الاقتباسات", "%d اقتباس ≥ %d كلمة (H5)" % (len(too_long), LIMITS["quote_words"]), "H5 [قاعدة الأداة]")


def check_refs(text, rep):
    secs = sections(text)
    ref = next((s for s in secs if norm(s[1]).strip(" .0123456789") in ("المراجع", "قائمة المراجع")), None)
    t = text if not ref else text.replace(ref[2], "")
    cites = set()
    for m in CIT.finditer(t):
        cites.add((norm(m.group(1)).split()[0] if m.group(1).split() else "", m.group(2)))
    for m in NARR.finditer(t):
        cites.add((norm(m.group(1)).split()[0], m.group(2)))
    if not ref:
        if cites:
            rep.add("ERROR", "المراجع", "استشهادات في المتن (%d) ولا قائمة مراجع" % len(cites), "G14:1361")
        return
    entries = []
    for ln in ref[2].split("\n"):
        ln = re.sub(r"^\s*[-*\d.]+\s*", "", ln).strip()
        if not ln or ln.startswith("[") or PLACE.search(ln):
            continue
        ym = re.search(r"\(\s*((?:19|20)\d{2}|د\.ت\.?)[a-z]?\s*\)", ln)
        sur = norm(re.split(r"[،,]", ln)[0]).strip()
        entries.append((sur.split()[0] if sur.split() else "", ym.group(1) if ym else ""))
    refset = set(entries)
    no_ref = sorted(c for c in cites if c not in refset)
    unused = sorted(e for e in refset if e not in cites)
    rep.add("ERROR" if no_ref else "OK", "المراجع", "استشهادات بلا مرجع في القائمة (%d)%s" % (len(no_ref), (": " + "؛ ".join("%s %s" % c for c in no_ref[:5])) if no_ref else ""), "G14:1361")
    rep.add("WARN" if unused else "OK", "المراجع", "مراجع غير مستشهد بها في المتن (%d)%s [مطابقة تقريبية]" % (len(unused), (": " + "؛ ".join("%s %s" % c for c in unused[:5])) if unused else ""), "G15:1600")


def check_citation_section_rules(text, rep):
    """H13/H14/H15: يمنع الاستشهادات في الأقسام المحميّة وتكرار المصدر نفسه داخل فقرة قصيرة."""
    protected = (
        ("مشكلة البحث", "مشكلة الدراسة", "المشكلة"),
        ("أهمية البحث", "أهمية الدراسة", "الأهمية"),
        ("أهداف البحث", "أهداف الدراسة", "الأهداف"),
        ("أسئلة البحث", "أسئلة الدراسة", "تساؤلات البحث", "الأسئلة"),
        ("فرضيات البحث", "فرضيات الدراسة", "الفرضيات"),
        ("حدود البحث", "حدود الدراسة", "الحدود"),
        ("الخاتمة", "الخاتمة العامة", "خاتمة البحث", "خاتمة الدراسة"),
        ("التوصيات", "مقترحات البحث", "مقترحات الدراسة"),
        ("الملخص", "ملخص", "ملخص البحث", "ملخص الدراسة"),
        ("الإعداد الباحثي",),
    )
    found = []
    repeated = []
    chapter_one_citations = 0
    in_chapter_one = False
    references_level = None

    for line in text.splitlines():
        heading_match = re.match(r"^#{1,6}\s+(.*)$", line)
        if heading_match:
            heading_level = len(heading_match.group(0)) - len(heading_match.group(1)) - 1
            title = norm(heading_match.group(1)).replace("ة", "ه").strip()
            chapter_match = re.match(r"^الفصل\s+(الاول|1)(?:\s|[:：.]|$)", title)
            if re.match(r"^الفصل\s+", title):
                in_chapter_one = bool(chapter_match)
                references_level = None
            elif in_chapter_one:
                if references_level is not None and heading_level <= references_level:
                    references_level = None
                if title.strip(" .0123456789") in ("المراجع", "قائمه المراجع"):
                    references_level = heading_level
        if in_chapter_one and references_level is None:
            chapter_one_citations += len(CIT.findall(line)) + len(NARR.findall(line))

    for level, heading, body in sections(text):
        _, hn = _heading_number_and_title(heading)
        if any(_heading_matches(hn, aliases) for aliases in protected):
            citation_count = len(CIT.findall(body)) + len(NARR.findall(body))
            if citation_count:
                found.append("%s: %d" % (heading, citation_count))

    body = re.sub(r"^#{1,6}\s.*$", "", text, flags=re.M)
    paragraphs = re.split(r"\n\s*\n|\n(?=\s*[-*+]\s|\s*\d+[.)]\s)", body)
    for para in paragraphs:
        if not para.strip():
            continue
        if len(words(para)) > 150:
            continue
        keys = []
        for m in CIT.finditer(para):
            surname = norm(m.group(1).strip().split()[0]) if m.group(1).strip() else ""
            if surname:
                keys.append((surname, m.group(2)))
        for m in NARR.finditer(para):
            surname = norm(m.group(1).strip().split()[0]) if m.group(1).strip() else ""
            if surname:
                keys.append((surname, m.group(2)))
        if len(keys) != len(set(keys)):
            repeated.append(" ".join(para.split())[:90])

    rep.add("ERROR" if found else "OK", "الأقسام بلا مراجع (H13)",
            ("استشهادات في أقسام محمية: " + "؛ ".join(found)) if found else "لا استشهادات في أقسام الباحث المحمية",
            "G06/G07/G08/G13؛ H13")
    rep.add("WARN" if chapter_one_citations else "OK", "استشهادات الفصل الأول (H23)",
            ("%d استشهاداً في الفصل الأول؛ راجع كل واحد، وأبقِه فقط إذا كان ضرورياً لتوثيق حقيقة أو رقم أو تعريف أو متطلب صريح من الدليل"
             % chapter_one_citations)
            if chapter_one_citations else "لا استشهادات في الفصل الأول",
            "H23")
    rep.add("ERROR" if repeated else "OK", "تكرار المرجع في الفقرة (H14)",
            ("%d فقرة كررت مرجعاً بعينه" % len(repeated))
            + (("؛ أمثلة: " + " | ".join(repeated[:3])) if repeated else ""),
            "H14")


def check_project_writing_rules(text, kind, rep):
    """H20/H21: المقدمة غير مرقمة الفقرات، وقسم الأسئلة لا يتجاوز السؤال الرئيس."""
    secs = sections(text)

    def full_section_body(section):
        level, heading, _ = section
        lines = text.splitlines()
        start = None
        for i, line in enumerate(lines):
            match = re.match(r"^(#{1,6})\s+(.*)$", line)
            if match and len(match.group(1)) == level and match.group(2).strip() == heading:
                start = i
                break
        if start is None:
            return section[2]
        end = len(lines)
        for i in range(start + 1, len(lines)):
            match = re.match(r"^(#{1,6})\s+", lines[i])
            if match and len(match.group(1)) <= level:
                end = i
                break
        return "\n".join(lines[start + 1:end])

    intro = next(
        (s for s in secs if "مقدمه" in norm(s[1]).replace("ة", "ه")
         and "ملخص" not in norm(s[1]) and len(norm(s[1])) < 40),
        None,
    )
    if intro:
        numbered = []
        listed = []
        for line_no, line in enumerate(full_section_body(intro).splitlines(), 1):
            line = re.sub(r"^\s*#{1,6}\s*", "", line)
            if re.match(r"^\s*(?:\d+|[٠-٩]+)\s*[.)\-–:]\s+\S|^\s*\(\s*(?:\d+|[٠-٩]+)\s*\)\s+\S", line):
                numbered.append(line_no)
            elif re.match(r"^\s*[-*+]\s+\S", line):
                listed.append(line_no)
        bad = numbered + listed
        rep.add(
            "ERROR" if bad else "OK",
            "المقدمة غير المرقمة (H20)",
            ("قائمة/فقرات مرقمة في متن المقدمة عند أسطرها الداخلية: "
             + ", ".join(map(str, bad[:8]))) if bad
            else "متن المقدمة لا يبدأ بفقرات مرقمة أو تعداد",
            "H20; G06:385–395",
        )

    question_section = next(
        (s for s in secs if any(term in norm(s[1]).replace("ة", "ه")
                                for term in ("اسئله البحث", "تساؤلات البحث", "تساؤل البحث"))),
        None,
    )
    if question_section:
        body = full_section_body(question_section)
        question_marks = len(re.findall(r"[؟?]", body))
        subquestion_labels = re.search(
            r"(?:ال)?اسئله?\s+(?:ال)?فرعيه|(?:ال)?تساؤلات\s+(?:ال)?فرعيه",
            norm(body).replace("ة", "ه"),
        )
        list_lines = [
            i for i, line in enumerate(body.splitlines(), 1)
            if re.match(
                r"^\s*(?:\d+|[٠-٩]+)\s*[.)\-–:]\s+\S|^\s*\(\s*(?:\d+|[٠-٩]+)\s*\)\s+\S|^\s*[-*+]\s+\S",
                re.sub(r"^\s*#{1,6}\s*", "", line),
            )
        ]
        placeholders = PLACE.search(body)
        violations = []
        if question_marks != 1:
            violations.append("عدد علامات الاستفهام %d (المطلوب واحدة)" % question_marks)
        if subquestion_labels:
            violations.append("ورد تصريح بأسئلة فرعية")
        if list_lines:
            violations.append("قائمة/أسئلة مرقمة في أسطر: %s" % ", ".join(map(str, list_lines[:8])))
        rep.add(
            "WARN" if violations and placeholders else "ERROR" if violations else "OK",
            "السؤال الرئيس وحده (H21)",
            "; ".join(violations) if violations
            else "يتضمن قسم الأسئلة سؤالاً واحداً ولا يسرد أسئلة فرعية",
            "H21; G07:507–536",
        )
    elif kind in ("plan", "thesis"):
        rep.add("WARN", "السؤال الرئيس وحده (H21)", "لم يُعثر على قسم أسئلة البحث في هذا الملف", "H21")


def check_gap_protocol(text, kind, final, rep):
    """H16: في ناتج نهائي لا يُترك فراغ مفتوح دون سؤال وحزمة مكتملة في المحادثة."""
    ph = PLACE.findall(text)
    if not ph:
        rep.add("OK", "الفراغات (H16)", "لا فراغات موسومة مفتوحة", "H16")
        return
    if kind == "thesis" and final:
        rep.add("ERROR", "الفراغات (H16)",
                "%d فراغاً مفتوحاً في مخرج نهائي؛ يسأل الباحث عنها أو يسجّلها كقيد معلن قبل التسليم" % len(ph),
                "H16")
    else:
        rep.add("WARN", "الفراغات (H16)",
                "%d فراغاً موسوماً في مسودة غير نهائية؛ الإجابة تُجمع قبل المرحلة التالية" % len(ph),
                "H16")


def registry_numbers(path):
    """كل الأرقام الواردة في data_registry.json (أي عمق) كنصوص موحّدة."""
    data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    out = set()
    def walk(x):
        if isinstance(x, dict):
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
        else:
            for m in re.finditer(r"\d+(?:[.,٫]\d+)?", str(x).translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))):
                out.add(m.group(0).replace(",", ".").replace("٫", "."))
    walk(data)
    return out


def check_numbers(text, registry_path, rep):
    """H2/M3: أرقام النص غير المسجَّلة في data_registry. تقريبي: الأعداد الصحيحة < 10 والسنوات 1900–2099
    وترقيم العناوين والبنود والجداول والاستشهادات وقيم الدلالة المعيارية تُستثنى."""
    try:
        reg = registry_numbers(registry_path)
    except (OSError, json.JSONDecodeError) as e:
        rep.add("ERROR", "الأرقام (H2)", "تعذّر قراءة data_registry: %s" % e, "H2"); return
    t = re.sub(r"^```.*?^```", "", text, flags=re.S | re.M)
    t = PLACE.sub(" ", t)
    t = re.sub(r"^\s*#{1,6}.*$", "", t, flags=re.M)                       # العناوين
    t = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", t, flags=re.M)             # ترقيم البنود
    t = re.sub(r"(?:جدول|الشكل|شكل)\s*\(\s*\d+\s*\)", " ", t)           # ترقيم الجداول/الأشكال
    t = CIT.sub(" ", t); t = NARR.sub(" ", t)
    t = re.sub(r"\(\s*ص\s*[\d\-–]+\s*\)", " ", t)
    t = t.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    std = {"0.05", "0.01", "0.001", "0.10", "0.1"}
    unknown = []
    for m in re.finditer(r"(?<![\w.])\d+(?:[.,٫]\d+)?%?", t):
        raw = m.group(0).rstrip("%")
        n = raw.replace(",", ".")
        if n in reg or n in std:
            continue
        if re.fullmatch(r"(?:19|20)\d{2}", n):
            continue
        if re.fullmatch(r"\d", n):
            continue
        unknown.append(m.group(0))
    unknown_u = sorted(set(unknown))
    rep.add("ERROR" if unknown_u else "OK", "الأرقام (H2/M3)",
            "%d رقماً في النص بلا إدخال في data_registry%s [فحص تقريبي]" % (len(unknown_u), (": " + "، ".join(unknown_u[:8])) if unknown_u else ""), "H2")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--kind", choices=["thesis", "plan", "abstract"], default="thesis")
    ap.add_argument("--title")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--final", action="store_true", help="معاملة المسودة كمخرج نهائي؛ أي فراغ مفتوح خطأ تسليم")
    ap.add_argument("--registry", help="passport/data_registry.json لفحص H2: أرقام النص مقابل ما قدمه الباحث")
    ap.add_argument("--passport", default="passport", help="مسار جواز المشروع لفحص البوابات عند التسليم النهائي")
    a = ap.parse_args()
    if a.final:
        passport_dir = pathlib.Path(a.passport)
        passport_index = passport_dir / "index.json"
        if not passport_index.exists():
            print("خطأ:", "تسليم نهائي يتطلب جوازاً موجوداً في %s" % passport_dir, file=sys.stderr)
            return 2
        try:
            idx = json.loads(passport_index.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print("خطأ:", "تعذر قراءة جواز التسليم: %s" % e, file=sys.stderr)
            return 2
        gates = idx.get("gates", {})
        if gates.get("G-A") != "passed" or gates.get("G-B") != "passed":
            print("خطأ:", "تسليم نهائي يتطلب اجتياز G-A وG-B المسجلين في الجواز", file=sys.stderr)
            return 2
        if idx.get("stage") != "S9":
            print("خطأ:", "تسليم نهائي يتطلب stage=S9 في الجواز", file=sys.stderr)
            return 2
        decisions_path = passport_dir / "decisions.json"
        if not decisions_path.exists():
            print("خطأ:", "تسليم نهائي يتطلب decisions.json بأقرارَي المستخدم", file=sys.stderr)
            return 2
        try:
            decisions = json.loads(decisions_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print("خطأ:", "تعذر قراءة قرارات البوابات: %s" % e, file=sys.stderr)
            return 2
        for gate in ("G-A", "G-B"):
            valid = False
            for decision in decisions if isinstance(decisions, list) else []:
                stamp = decision.get("t") if isinstance(decision, dict) else None
                if not isinstance(stamp, str):
                    continue
                try:
                    datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                except ValueError:
                    continue
                if (decision.get("stage") == gate
                        and decision.get("decision") == ("gate:%s:passed" % gate)
                        and decision.get("by") == "user"):
                    valid = True
                    break
            if not valid:
                print("خطأ:", "تسليم نهائي يتطلب قرار الباحث الموثق لبوابة %s" % gate, file=sys.stderr)
                return 2
        passport_script = pathlib.Path(__file__).resolve().with_name("passport.py")
        try:
            validation = subprocess.run(
                [sys.executable, str(passport_script), "--dir", str(passport_dir), "validate"],
                capture_output=True,
                text=True,
                check=False,
            )
        except OSError as e:
            print("خطأ:", "تعذر تشغيل passport validate: %s" % e, file=sys.stderr)
            return 2
        if validation.returncode != 0:
            detail = (validation.stdout + validation.stderr).strip()
            print("خطأ:", "الجواز يفشل passport validate ولا يجوز التسليم النهائي", file=sys.stderr)
            if detail:
                print(detail, file=sys.stderr)
            return 2
        if not a.registry:
            a.registry = str(passport_dir / "data_registry.json")
        passport_registry = (passport_dir / "data_registry.json").resolve()
        registry_path = pathlib.Path(a.registry).resolve()
        if registry_path != passport_registry:
            print("خطأ:", "تسليم نهائي يتطلب سجل الأرقام الداخلي للجواز: %s" % passport_registry, file=sys.stderr)
            return 2
        if not registry_path.exists():
            print("خطأ:", "تسليم نهائي يتطلب registry رقمي موجوداً: %s" % a.registry, file=sys.stderr)
            return 2
    try:
        text = pathlib.Path(a.file).read_text(encoding="utf-8")
    except FileNotFoundError:
        print("خطأ: ملف غير موجود", a.file, file=sys.stderr); return 2
    rep = Rep()
    check_title(text, a.title, rep)
    if a.kind == "plan":
        check_plan(text, rep)
        check_project_writing_rules(text, a.kind, rep)
        check_quotes(text, rep); check_refs(text, rep)
    elif a.kind == "abstract":
        check_abstract(text, rep)
    else:
        check_chapters(text, rep); check_abstract(text, rep); check_tables_figures(text, rep)
        check_project_writing_rules(text, a.kind, rep)
        check_quotes(text, rep); check_refs(text, rep)
        check_citation_section_rules(text, rep)
    if a.registry:
        check_numbers(text, a.registry, rep)
    ph = len(PLACE.findall(text))
    check_gap_protocol(text, a.kind, a.final, rep)
    err = sum(1 for i in rep.items if i["level"] == "ERROR")
    out = {"status": "FAIL" if err else "PASS", "errors": err, "items": rep.items,
           "note": "فحص تقريبي للنص المكتوب؛ الخطوط والهوامش والتباعد وترقيم الصفحات تُراجع يدوياً في Word (G03:158–165)."}
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        print("الحالة:", out["status"], "(أخطاء: %d)" % err)
        for i in rep.items:
            print({"OK": "✔", "ERROR": "✘", "WARN": "!", "INFO": "·"}[i["level"]], i["check"], "—", i["msg"], ("[%s]" % i["ref"]) if i["ref"] else "")
        print(out["note"])
    return 1 if err else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:  # مثل `| head`
        sys.exit(0)
