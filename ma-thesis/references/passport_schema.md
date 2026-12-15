# «الجواز»: بنيته وقواعده

**الغاية:** اقتصاد التوكن. لا تُعاد قراءة المحادثة ولا الفصول؛ يُحمَّل `index.json` وحده دائماً، وتُقرأ الشظايا **بالمفتاح فقط** عبر `scripts/passport.py`. النصوص الطويلة في `drafts/`.

يُنشأ في **مجلد عمل الباحث** (`passport/`) لا داخل مجلد الـ skill.

```
passport/
  index.json          ← يُحمَّل دائماً (صغير)
  sources.json  lit_cards.json  claims.json  decisions.json  style_profile.json
  learned_rules.json  proposed_rules.json  corrections_log.json  data_registry.json  audit_log.json
  request_log.json  session_state.json
  drafts/<اسم>.v<N>.md
```

## index.json

```json
{"schema":1,"title":"…","study_type":"quantitative|qualitative|mixed|theoretical","discipline":"…",
 "stage":"S0|S1|S2|S3|S4|S5|G-A|S6|S7|S8|G-B|S9",
 "fragments":{"sources":{"sha256":"…","version":3,"bytes":1234,"updated":"…"}, "…":{}},
 "drafts":[{"name":"intro","version":2,"file":"drafts/intro.v2.md","sha256":"…","saved":"…","note":""}],
 "gates":{"G-A":"passed|failed|skipped:سبب","G-B":"…"},"notes":{},"created":"…","updated":"…"}
```

`init` يضيف تلقائياً وزن المصادر التالي ولا يسمح بتغييره في `meta`:

```json
"source_weights":{"institute_guide":40,"complete_thesis":40,"partial_thesis":20}
```

هذه الأوزان معنى إداري لهيمنة المرجعية، وليست احتمالات حسابية أو معدلًا. القيمان 40 لا يجعلان دليل المعهد والرسالة الكاملة مرجعًا واحدًا؛ وتمثل الجزئية 20 نمطًا تكميليًا لا مبررًا لرقم أو نتيجة أو مراجع مفقودة.

## الشظايا (JSON)

| الشظية | النوع | مفتاح الإدخال | الحقول الأساسية |
|---|---|---|---|
| `sources` | كائن | `S01…` | `status` ∈ {verified, partial, needs_user_text, unverifiable, rejected, candidate}؛ `title`, `authors[]`, `year`, `venue`/`publisher`, `doi`, `pdf_url`, `access` (open/restricted), `type` (journal/book/thesis/conference/report/web), `publisher_class` (university/research_center/official/international/other), `evidence_pages{goal,method,sample,instrument,results,conclusion}`, `checks{V1..V6}`, `reason` (لغير verified), `alternatives[]` |
| `lit_cards` | كائن | `L01…` | `source_id`, `relevance` (main/supporting/excluded), وكل حقل من `goal, method, sample, instrument, results` بصيغة `{text, page}` (إعادة صياغة لا نقل)، `title_ar_review` للعناوين الأجنبية («تحتاج مراجعة») |
| `claims` | كائن | `C001…` | `status:"rejected"` + `reason` لادعاء فُحص ولم يطابق مصدره (يُسجَّل ولا يدخل النص ولا يُفحص بـH1)؛ `kind` ∈ {cited, own, data}؛ `cited`: `source_ids[]` و`page` و`section` و`quote` (bool)؛ `data`: `data_ref` ← مفتاح في `data_registry` |
| `decisions` | قائمة | — | `{t, stage, decision, by:"user"}`: موافقات البوابات، استثناءات H7/الكلاسيكي، قرارات الباحث المنهجية |
| `style_profile` | كائن | — | مخرج `style_lint --calibrate` + `notes` + `approved_by_user` |
| `learned_rules` | كائن | `R01…` | `rule`, `scope`, `evidence` (مفاتيح من corrections_log), **`approved_by_user:true`** |
| `proposed_rules` | كائن | `R01…` | قواعد غير مفعّلة، `approved_by_user:false`، و`evidence` لا يشير إلا لتصحيحات مقبولة غير مستبدلة |
| `corrections_log` | قائمة | — | `{t, kind:"language|method|citation", before, after, rule, accepted}`؛ يمكن إضافة حدث `{kind:"supersede", supersedes:[N], reason}` دون حذف التاريخ |
| `data_registry` | كائن | `D01…` | **ما قدمه الباحث فقط (H2):** `{label, value|file, provided_on, source_file, note}`. ملخصات مجمَّعة لا بيانات مستجيبين؛ لا بريد ولا هاتف ولا أسماء |
| `audit_log` | قائمة | — | سجل تلقائي لكل كتابة: `{t, action, detail}`؛ **لا يُحذف منه** |
| `request_log` | قائمة | `id` | `{t,title,details,status}`: عنوان الطلب والتفاصيل والحالة؛ لا تُعد موافقة أو قراراً منهجياً |
| `session_state` | كائن | — | `{plugin_version,policy_sha256,project_title,study_type,discipline,project_stage,checked_at}`: بصمة حداثة الجلسة والإضافة ونوع الدراسة |

## الأوامر (`python3 "${CLAUDE_SKILL_DIR}/scripts/passport.py" --dir passport …` في Claude Code)

`init · show · meta · read · write · del · append · request add|list · draft save|list|get · validate · rehash --confirm · pack · restore · learn · review-log`

- **كتابة ذرّية** (ملف مؤقت + `os.replace`) وقفل بملف؛ **sha256 لكل شظية ومسودة** في الفهرس.
- `--expect-version N` يرفض الكتابة بخروج 3 إن تغيّر الإصدار (تعارض).
- `validate` يفشل (خروج 1) في: هاش لا يطابق (تعديل يدوي)، JSON تالف، مخطط غير مدعوم، مفتاح محظور (`password/secret/token/api_key`)، بريد إلكتروني في data_registry/decisions/claims، **ادعاء `cited` إلى مصدر غير `verified`** (H1)، ادعاء بلا صفحة، **ادعاء `data` بلا إدخال في data_registry** (H2)، قاعدة متعلَّمة بلا موافقة، بطاقة بمصدر غير موجود، `verified` بلا (title, authors, year, pdf_url, evidence_pages).
- **مرشّح سياسة المصدر (H7) آلي:** `write sources` و`validate` يرفضان `verified` لمصدر نطاقه ويكيبيديا/مدونات/منصات تواصل/مواقع تعليمية عامة، أو رسالة `thesis_level=diploma`، أو `type=web` بناشر `publisher_class` ليس جامعة/مركز أبحاث/جهة رسمية/دولية. القائمة في `scripts/passport.py` (BLOCKED_HOSTS) **[اجتهاد]** وهي مرشّح أولي فقط؛ الحكم النهائي للمتحقق (V6).
- `pack` يتحقق أولاً ثم يضغط (index + شظايا + مسودات فقط). عند اجتياز G-A أو G-B ينشئ `meta` أرشيفاً تلقائياً في `outputs/`؛ افتراض أن مجلد العمل دائم غير آمن. `restore ARCHIVE.zip --dir passport` يستعيد إلى مجلد جديد/فارغ، يرفض المسارات والروابط الرمزية والأسماء المكررة، ويتحقق من الجواز في مجلد مؤقت قبل تثبيته. أبقِ الأرشيف المسلّم خارج مجلد العمل وارفعه في الجلسة التالية.
- عند جواز تالف أو بإصدار آخر: `validate` يفشل، تُعرض الأجزاء السليمة، **ولا تُصلَح الشظايا يدوياً دون تأكيد الباحث**؛ `rehash --confirm` لقبول تعديل يدوي واعٍ ويُسجَّل.

## التعلم المستمر

لا يتغير النموذج؛ **يتعلم الجواز**. بعد تصحيحات متكررة من النوع نفسه (مثلاً: حذف «علاوة على ذلك» ثلاث مرات) تُسجّل القاعدة أولاً في `proposed_rules.json` ولا تُطبّقها أي مرحلة. لا يقبل الاقتراح دليلاً من تصحيح `accepted:false` أو تصحيح مستبدل. مثال CLI:

```
python3 scripts/passport.py --dir passport learn --propose R03 \
  --rule 'حذف عبارة علاوة على ذلك في بداية الجملة' --scope 'كل الأقسام' \
  --evidence 12 --evidence 15 --evidence 19
python3 scripts/passport.py --dir passport learn --approve R03
```

الاعتماد يتطلب قراراً صريحاً من الباحث؛ ينقل القاعدة إلى `learned_rules` ويسجل القرار في `decisions` و`audit_log`. التعديلات المرفوضة لا تُستعمل كدليل، ويمكن استبدال إدخال دون محوه: `learn --supersede 12 --reason 'اختار الباحث الإبقاء على الصياغة'`. وتُقرأ القواعد المعتمدة وحدها عند الكتابة اللاحقة، **ولا تتقدم على H1–H23 أو الدليل**.

قد تبقى سجلات المراجعة اليدوية غير المعزولة القديمة في `audit_log` للتاريخ (`review-log --isolated false`)، لكنها **لا تثبت تشغيل الوكلاء ولا تجتاز بوابة المراجعة**. المراجعات الحالية تتطلب `review_run.py` وتقارير الوكلاء الثلاثة.

تُخزَّن تقارير المراجعة JSON في `reviews/<run-id>/<agent>.json`، وتُدرج في أرشيف `pack` وتعود عند `restore`. يحفظ `audit_log` بصمة كل تقرير وملخصاً للحالة، بينما يبقى نص التقرير الكامل في ملفات المراجعة.

لا يقبل `passport.py meta --set gate.G-A=passed` أو `gate.G-B=passed` دون تشغيل `review_run.py` مكتمل مربوط بالبوابة وبنسخة مسودة محفوظة، مع تقارير الوكلاء الثلاثة التي تطابق بصماتها. أي نسخة جديدة لا تطابق المسودة التي راجعتها اللجنة تتطلب تشغيل مراجعة جديد.

## التخزين والتسليم

لا وصول مباشر إلى ذاكرة هاتف الباحث. `pack` يُخرج zip يسلّمه الباحث عبر أداة تسليم الملفات (`present_files`/`SendUserFile`) ويرفعه في الجلسة التالية (`load` ← `unpack` ← `validate`). لا اعتماد على Google Drive أو غيره؛ يُذكر خياراً فقط إن طلبه الباحث.
