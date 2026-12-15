# استخدام ma-thesis في Claude Code

## التثبيت والتحديث والإزالة

نفّذ الأوامر من جذر المستودع:

## المهارة المستقلة

```bash
bash ma-thesis/claude-code/install.sh --help
bash ma-thesis/claude-code/install.sh
```

للتثبيت داخل المشروع الحالي فقط، شغّل الأمر من مجلد مشروع الرسالة:

```bash
bash /path/to/master-ms-skill/ma-thesis/claude-code/install.sh --project
```

أو حدّد مجلد إعداد Claude Code صراحةً:

```bash
bash /path/to/master-ms-skill/ma-thesis/claude-code/install.sh --home "$HOME/.claude"
```

إعادة تشغيل المثبّت تحدّث المهارة والوكلاء؛ تحفظ النسخ السابقة في مسارات `*.backup.<timestamp>` ولا تحذفها. بعد التثبيت أعد تشغيل Claude Code، ثم اختبر `/ma-thesis`. لإزالة الملفات التي يديرها المثبّت:

```bash
bash ma-thesis/claude-code/install.sh --uninstall
```

لا تحذف الإزالة النسخ الاحتياطية. يتطلب التثبيت `bash` و`python3`، ويتحقق من بصمة دليل المعهد قبل النسخ وبعده.

## أوامر المهارة داخل Claude Code

اكتب الأمر في مربع المحادثة. استبدل القيم بين `< >` بمدخلاتك؛ لا تكتب الأقواس نفسها. الأوامر أدوات محادثة وليست أوامر Bash.

| الأمر | المدخل | ما ينفذه |
|---|---|---|
| `/ma-thesis` | بلا مدخل | يعرض خيارات البدء ويحدد المرحلة معك. |
| `/ma-thesis plan <عنوان البحث>` | عنوانك أو موضوعك | يبني مخطط العناصر الأربعة عشر، ويكشف البيانات والقرارات الناقصة قبل الصياغة. |
| `/ma-thesis write <القسم>` | مثل `مشكلة البحث` أو `الأهداف` | يكتب أو يراجع قسماً واحداً بعد فحص مدخلاته ودليله. |
| `/ma-thesis lit <الموضوع>` | موضوع الدراسات أو سؤال البحث | يبحث عن الدراسات، يتحقق منها، يعرضها للاعتماد، ثم يبني فصل الدراسات السابقة. |
| `/ma-thesis continue` | بلا مدخل | يقرأ الجواز والمسودة ويستأنف من المرحلة المسجلة؛ لا يعيد كتابة المعتمد تلقائياً. |
| `/ma-thesis fix <مسار الملف أو النص>` | النص ونوع التصحيح إن رغبت | يدقق اللغة والمنهج والتوثيق، ويعرض جدول «قبل/بعد/السبب»؛ لا يطبق التغيير المنهجي دون موافقتك. |
| `/ma-thesis adapt <مسار الملف أو النص>` | نص قائم | يعيد ترتيب النص وفق الدليل مع سجل لما نُقل أو يحتاج قراراً. |
| `/ma-thesis humanize <مسار الملف أو النص>` | نص أو مسودة | يحسن طبيعية الإيقاع والأسلوب مع حماية الأرقام والاقتباسات والاستشهادات والمعنى. |
| `/ma-thesis calibrate <مسار عينة الباحث>` | عينة أصلية، ويفضل نحو 500 كلمة | يقيس خصائص الصوت ويعرضها عليك؛ لا يعتمد ملف الصوت إلا بموافقتك. |
| `/ma-thesis review <مسار الفصل أو النص>` | نص مكتمل للمراجعة | يستدعي الناقد ويعرض اعتراضات مرتبة بالدليل والخطورة. |
| `/ma-thesis verify <مرجع وادعاء>` | بيانات مرجع والادعاء المنسوب إليه | يتحقق من المصدر والصفحات ودعم الادعاء؛ لا يختلق بيانات ناقصة. |
| `/ma-thesis format <مسار الملف>` | ملف Markdown | يشغل فحص الهيكل والترقيم والاستشهادات والفراغات وفحص الأسلوب حيث تسمح البيئة. |
| `/ma-thesis status` | بلا مدخل | يعرض المرحلة والبوابة الأخيرة والقرارات والحقول المفتوحة من جواز المشروع. |
| `/ma-thesis save` | بلا مدخل | يحزم الجواز والمسودات المسجلة في ZIP لتسليمها أو نقلها لجلسة أخرى. |
| `/ma-thesis load` | أرفق ZIP أولاً | يفك الحزمة في جواز المشروع، ويتحقق من سلامتها قبل الاستئناف. |

للبدء المعتاد: `/ma-thesis plan <عنوانك>`، ثم `/ma-thesis write <القسم>` أو `/ma-thesis lit <الموضوع>`، وبعد ذلك `/ma-thesis status`. استخدم `/ma-thesis save` قبل الانتقال إلى جلسة جديدة، وأرفق الناتج مع `/ma-thesis load` فيها.

**مهم:** يتطلب التحقق البحثي أدوات البحث والويب المتاحة في حساب Claude. قد تختلف صيغة اسم المهارة الظاهرة إن ثُبتت عبر مدير الإضافات بدلاً من مسار `skills/`؛ الصيغة التي ينشئها هذا المثبّت هي `/ma-thesis`.

## أوامر السكربتات

هذه أوامر طرفية منفصلة عن أوامر `/ma-thesis`. عيّن مجلد المهارة بحسب طريقة التثبيت:

```bash
# تثبيت المستخدم
SKILL="$HOME/.claude/skills/ma-thesis"

# أو تثبيت المشروع الحالي، عند التشغيل من جذر المشروع
# SKILL="$PWD/.claude/skills/ma-thesis"
```

### الجواز

```bash
python3 "$SKILL/scripts/passport.py" --help
python3 "$SKILL/scripts/passport.py" --dir passport init --title "عنوان البحث" --type quantitative --discipline "التخصص"
python3 "$SKILL/scripts/passport.py" --dir passport show
python3 "$SKILL/scripts/passport.py" --dir passport validate
python3 "$SKILL/scripts/passport.py" --dir passport meta --set stage=S1
python3 "$SKILL/scripts/passport.py" --dir passport read decisions
python3 "$SKILL/scripts/passport.py" --dir passport read sources --key S01
python3 "$SKILL/scripts/passport.py" --dir passport write sources --key S01 --value '{"status":"candidate","title":"عنوان المصدر"}'
python3 "$SKILL/scripts/passport.py" --dir passport append decisions --value '{"decision":"قرار الباحث"}'
python3 "$SKILL/scripts/passport.py" --dir passport del sources --key S01
python3 "$SKILL/scripts/passport.py" --dir passport draft save plan --file drafts/plan.md --note "مراجعة أولى"
python3 "$SKILL/scripts/passport.py" --dir passport draft list
python3 "$SKILL/scripts/passport.py" --dir passport draft get plan --version 1
python3 "$SKILL/scripts/passport.py" --dir passport pack passport.zip
python3 "$SKILL/scripts/passport.py" unpack passport.zip --dir passport-restored
python3 "$SKILL/scripts/passport.py" --dir passport rehash --confirm
```

`write` و`append` يستقبلان JSON صالحاً في `--value`. لا تستخدم `rehash --confirm` إلا لقبول تعديل يدوي مقصود على ملفات الجواز. لا تستخدم `pack --force` لتجاوز أخطاء التحقق إلا إذا كنت تقصد حفظ حزمة غير صالحة.

### فحص النصوص والأداة

```bash
python3 "$SKILL/scripts/format_check.py" --help
python3 "$SKILL/scripts/format_check.py" drafts/ch1.md
python3 "$SKILL/scripts/format_check.py" drafts/plan.md --kind plan
python3 "$SKILL/scripts/format_check.py" drafts/abstract.md --kind abstract
python3 "$SKILL/scripts/format_check.py" drafts/ch5.md --registry passport/data_registry.json
python3 "$SKILL/scripts/format_check.py" drafts/final.md --final --passport passport --registry passport/data_registry.json

python3 "$SKILL/scripts/style_lint.py" --help
python3 "$SKILL/scripts/style_lint.py" drafts/ch1.md
python3 "$SKILL/scripts/style_lint.py" drafts/ch1.md --json
python3 "$SKILL/scripts/style_lint.py" --calibrate samples/researcher.md --out passport/style_profile.json
python3 "$SKILL/scripts/style_lint.py" drafts/ch1.md --profile passport/style_profile.json
python3 "$SKILL/scripts/style_lint.py" --compare drafts/before.md drafts/after.md

python3 "$SKILL/scripts/guide_verify.py" "$SKILL"
python3 "$SKILL/scripts/validate_agents.py"
python3 "$SKILL/tools/build_console.py" agents_console.html
```

`--final` يتطلب جوازاً صالحاً ومرحلة S9 واجتياز G-A وG-B بقراري الباحث، كما يتطلب سجل الأرقام. نتيجة `style_lint` صفر تعني عدم رصد قواعده الآلية الحمراء، ولا تثبت جودة البحث ولا تضمن اجتياز كاشفات الذكاء الاصطناعي. آخر أمر يبني صفحة الوكلاء لـClaude.ai؛ لا يغني عن تثبيت المهارة في Claude Code.

## حدود التحقق

يمكن التحقق محلياً من السكربتات، وبصمة الدليل، وصحة التثبيت وملفات الوكلاء. ظهور أمر `/ma-thesis` وتشغيله فعلياً يتطلب Claude Code مثبتاً وجلسة تفاعلية؛ كذلك لا يمكن إثبات جودة ردود النموذج أو إتاحة بحث الويب من فحص الملفات وحده.
