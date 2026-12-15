#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""passport.py — «الجواز»: حالة المشروع في شظايا JSON تُقرأ بالمفتاح (اقتصاد التوكن).

الاستخدام:  passport.py [--dir passport] COMMAND ...
  init  --title T (--type|--study-type) quantitative|qualitative|mixed|theoretical [--discipline D]
  show                                  ملخص الفهرس فقط
  meta  [--set key=value ...]           قراءة/تعديل بيانات الفهرس (stage, title, ...)
  read  FRAG [--key K]                  قراءة شظية أو مفتاح منها
  write FRAG --key K --value JSON [--expect-version N]
  del   FRAG --key K [--expect-version N]
  append FRAG --value JSON [--expect-version N]     للقوائم (decisions, corrections_log, audit_log)
  draft save NAME --file F [--note N] | list | get NAME [--version N]
  validate                              يفحص الهاش والمخطط والادعاءات (رمز خروج 1 عند الفشل)
  rehash --confirm                      يقبل تعديلاً يدوياً (يُسجَّل في audit_log)
  pack OUT.zip [--force]   |   restore ZIP --dir DIR
  learn (--propose ID --rule TEXT --scope SCOPE --evidence N... | --approve ID | --supersede N... --reason TEXT)

رموز الخروج: 0 نجاح، 1 فشل تحقق، 2 خطأ استخدام، 3 تعارض إصدار.
الجواز لا يحوي كلمات مرور ولا بيانات شخصية للمستجيبين؛ المعطيات الطويلة تُلخَّص ويبقى الأصل ملفاً مستقلاً.
"""
import argparse, contextlib, datetime, hashlib, json, os, pathlib, re, shutil, sys, tempfile, time, zipfile

SCHEMA = 1
FRAGMENTS = {  # اسم → نوع الحاوية
    "sources": dict, "lit_cards": dict, "claims": dict, "decisions": list, "style_profile": dict,
    "learned_rules": dict, "proposed_rules": dict, "corrections_log": list, "data_registry": dict, "audit_log": list,
    "request_log": list, "session_state": dict,
}
SOURCE_STATUS = {"verified", "partial", "needs_user_text", "unverifiable", "rejected", "candidate"}
STAGES = ["S0", "S1", "S2", "S3", "S4", "S5", "G-A", "S6", "S7", "S8", "G-B", "S9"]
EVIDENCE_FIELDS = ("goal", "method", "sample", "instrument", "results", "conclusion")
FORBIDDEN_KEY = re.compile(r"(password|passwd|secret|api[_-]?key|token|كلمة[\s_]?(?:ال)?مرور)", re.I)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<!\d)\+?\d[\d\s\-]{8,}\d(?!\d)")
NAME_OK = re.compile(r"^[\w\u0600-\u06FF.\-]{1,80}$")


# سياسة المصدر (H7). المصدر: GUIDE_INDEX R01–R04؛ التشديد من الأداة [اجتهاد].
BLOCKED_HOSTS = re.compile(r"wikipedia|wikiwand|wikimedia|wikihow|blogspot\.|wordpress\.com|medium\.com|quora\.com|scribd\.com|"
                           r"facebook\.com|twitter\.com|(?:/|\.)x\.com(?:/|$)|youtube\.com|youtu\.be|pinterest\.|tumblr\.com|mawdoo3|marefa\.org", re.I)
ALLOWED_CLASS = {"university", "research_center", "official", "international", "journal", "publisher", "conference"}
ACADEMIC_TYPES = {"journal", "book", "thesis", "conference", "report"}


def policy_problems(s):
    """يعيد قائمة أسباب حجب H7 لمصدر (فارغة = لا مانع). المرجع: G14:1402–1407."""
    out = []
    url = " ".join(str(s.get(k, "")) for k in ("url", "pdf_url", "landing_url"))
    if BLOCKED_HOSTS.search(url) or "ويكيبيديا" in str(s.get("title", "")) + str(s.get("venue", "")):
        out.append("موسوعة إلكترونية/موقع غير مؤسسي (H7)")
    if s.get("type") == "thesis" and str(s.get("thesis_level", "")).lower() in ("diploma", "دبلوم"):
        out.append("رسالة دبلوم في مستوى الماجستير (H7)")
    if s.get("type") in ("school_textbook", "textbook_school") and not s.get("is_case_studied"):
        out.append("كتاب تعليم مدرسي وليس الحالة المدروسة (H7)")
    if s.get("type") == "web" and s.get("publisher_class") not in ALLOWED_CLASS - {"journal", "publisher", "conference"}:
        out.append("موقع ويب ناشره ليس جامعة/مركز أبحاث/جهة رسمية/دولية (H7: publisher_class=%s)" % s.get("publisher_class"))
    return out


class PassportError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def gate_passed_by_user(decisions, gate):
    required = "gate:%s:passed" % gate
    for d in decisions:
        if not isinstance(d, dict):
            continue
        stamp = d.get("t")
        if isinstance(stamp, str) and stamp:
            try:
                datetime.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            except ValueError:
                continue
        else:
            continue
        if (d.get("stage") == gate
                and d.get("decision") == required
                and d.get("by") == "user"):
            return True
    return False


def passport_inputs_sha(p, idx):
    identity = {
        key: idx.get(key)
        for key in ("schema", "title", "study_type", "discipline", "stage", "gates", "source_weights", "drafts")
    }
    input_hashes = {}
    input_hashes["project_identity"] = sha(
        json.dumps(identity, sort_keys=True, ensure_ascii=False).encode("utf-8")
    )
    for name in ("sources.json", "claims.json", "data_registry.json", "decisions.json",
                 "request_log.json", "session_state.json"):
        path = p.root / name
        input_hashes[name] = sha(path.read_bytes()) if path.is_file() else "missing"
    return sha(json.dumps(input_hashes, sort_keys=True).encode("utf-8"))


def sha(b):
    return hashlib.sha256(b).hexdigest()


def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=True) + "\n").encode("utf-8")


def atomic_write(path, data):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, path)
    except Exception:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(tmp)
        raise


@contextlib.contextmanager
def lock(root):
    if not pathlib.Path(root).is_dir():
        raise PassportError("المجلد غير موجود: %s" % root)
    lp = pathlib.Path(root) / ".lock"
    for _ in range(100):
        try:
            fd = os.open(str(lp), os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.close(fd); break
        except FileExistsError:
            if time.time() - lp.stat().st_mtime > 30:  # قفل قديم
                with contextlib.suppress(FileNotFoundError):
                    lp.unlink()
            time.sleep(0.05)
    else:
        raise PassportError("تعذّر الحصول على القفل", 3)
    try:
        yield
    finally:
        with contextlib.suppress(FileNotFoundError):
            lp.unlink()


class Passport:
    def __init__(self, root):
        self.root = pathlib.Path(root)

    @property
    def ipath(self):
        return self.root / "index.json"

    def index(self):
        if not self.ipath.exists():
            raise PassportError("لا جواز في %s (نفّذ init)" % self.root)
        try:
            return json.loads(self.ipath.read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise PassportError("index.json تالف: %s" % e, 1)

    def save_index(self, idx):
        idx["updated"] = now()
        atomic_write(self.ipath, dump(idx))

    def frag_path(self, name):
        if name not in FRAGMENTS:
            raise PassportError("شظية غير معروفة: %s (المتاح: %s)" % (name, "، ".join(FRAGMENTS)))
        return self.root / (name + ".json")

    def load(self, name):
        p = self.frag_path(name)
        if not p.exists():
            return FRAGMENTS[name]()
        return json.loads(p.read_text(encoding="utf-8"))

    def store(self, idx, name, obj, expect_version=None):
        cur = idx["fragments"].get(name, {"version": 0})
        if expect_version is not None and cur["version"] != expect_version:
            raise PassportError("تعارض إصدار في %s: المتوقع %s والحالي %s" % (name, expect_version, cur["version"]), 3)
        self.check_clean(name, obj)
        data = dump(obj)
        atomic_write(self.frag_path(name), data)
        idx["fragments"][name] = {"sha256": sha(data), "version": cur["version"] + 1, "bytes": len(data), "updated": now()}

    def log(self, idx, action, detail):
        if "audit_log" not in idx["fragments"] and not (self.root / "audit_log.json").exists():
            lst = []
        else:
            lst = self.load("audit_log")
        lst.append({"t": now(), "action": action, "detail": detail})
        self.store(idx, "audit_log", lst)

    @staticmethod
    def check_clean(name, obj):
        """لا كلمات مرور ولا بيانات شخصية: يُرفض عند الكتابة لا عند التحقق فقط."""
        def walk(x, path=""):
            if isinstance(x, dict):
                for k, v in x.items():
                    if FORBIDDEN_KEY.search(str(k)):
                        raise PassportError("مفتاح محظور (%s%s): الجواز لا يحوي أسراراً" % (path, k), 1)
                    walk(v, path + str(k) + ".")
            elif isinstance(x, list):
                for i, v in enumerate(x):
                    walk(v, path + "%d." % i)
            elif isinstance(x, str) and name in ("data_registry", "decisions", "claims"):
                if EMAIL.search(x):
                    raise PassportError("بريد إلكتروني في %s: ممنوع حفظ بيانات المستجيبين" % name, 1)
        walk(obj)


# ----------------------------------------------------------------- الأوامر
def cmd_init(p, a):
    p.root.mkdir(parents=True, exist_ok=True)
    with lock(p.root):
        if p.ipath.exists():
            raise PassportError("الجواز موجود؛ لن يُستبدل")
        idx = {"schema": SCHEMA, "title": a.title, "study_type": a.type, "discipline": a.discipline or "", "stage": "S0",
               "created": now(), "updated": now(), "fragments": {}, "drafts": [], "gates": {}, "notes": {},
               "source_weights": {"institute_guide": 40, "complete_thesis": 40, "partial_thesis": 20}}
        for n, t in FRAGMENTS.items():
            p.store(idx, n, t())
        p.log(idx, "init", {"title": a.title, "type": a.type})
        p.save_index(idx)
    (p.root / "drafts").mkdir(exist_ok=True)
    print("تم إنشاء الجواز:", p.root)


def cmd_show(p, a):
    idx = p.index()
    print(json.dumps({k: idx[k] for k in ("schema", "title", "study_type", "discipline", "stage", "updated", "gates", "notes", "source_weights")}, ensure_ascii=False, indent=1))
    print("الشظايا:", {n: "v%d" % f["version"] for n, f in idx["fragments"].items()})
    print("المسودات:", [(d["name"], "v%d" % d["version"]) for d in idx["drafts"]])


def require_completed_review(p, idx, gate):
    events = p.load("audit_log")
    completed = [
        event["detail"] for event in events
        if isinstance(event, dict)
        and event.get("action") == "review_run_completed"
        and isinstance(event.get("detail"), dict)
        and event["detail"].get("gate") == gate
    ]
    if not completed:
        raise PassportError("لا يمكن اجتياز %s دون تشغيل مكتمل للوكلاء الثلاثة على نسخة محفوظة" % gate, 1)
    review = completed[-1]
    required_agents = {"critic", "integrity", "verifier"}
    if review.get("status") != "all_agents_completed" or set(review.get("agents", {})) != required_agents:
        raise PassportError("سجل مراجعة %s لا يثبت اكتمال الوكلاء الثلاثة" % gate, 1)
    drafts = [
        draft for draft in idx.get("drafts", [])
        if draft.get("name") == review.get("draft_name")
        and draft.get("version") == review.get("draft_version")
        and draft.get("sha256") == review.get("draft_sha256")
    ]
    if not drafts:
        raise PassportError("نسخة المراجعة المحفوظة تغيرت؛ أعد تشغيل لجنة %s" % gate, 1)
    current_inputs_sha = passport_inputs_sha(p, idx)
    if current_inputs_sha != review.get("passport_inputs_sha256"):
        raise PassportError("مدخلات الجواز تغيرت بعد تشغيل مراجعة %s؛ أعد تشغيل اللجنة" % gate, 1)
    reports = review.get("reports", {})
    if set(reports) != required_agents:
        raise PassportError("تقارير الوكلاء غير مكتملة في مراجعة %s" % gate, 1)
    for agent, report in reports.items():
        member = report.get("path", "")
        if not safe_member(member) or not member.startswith("reviews/"):
            raise PassportError("مسار تقرير %s غير صالح" % agent, 1)
        path = p.root / member
        if not path.is_file() or sha(path.read_bytes()) != report.get("sha256"):
            raise PassportError("تقرير %s مفقود أو تغير؛ لا يمكن اجتياز %s" % (agent, gate), 1)
    critic_path = p.root / reports["critic"]["path"]
    integrity_path = p.root / reports["integrity"]["path"]
    try:
        critic_report = json.loads(critic_path.read_text(encoding="utf-8"))
        integrity_report = json.loads(integrity_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PassportError("تقرير لجنة %s غير صالح JSON: %s" % (gate, exc), 1)
    unresolved = [
        item.get("id") for item in critic_report.get("objections", [])
        if isinstance(item, dict) and item.get("severity") in ("critical", "major")
    ]
    unassessed = [
        item.get("criterion") for item in critic_report.get("coverage", [])
        if isinstance(item, dict) and item.get("status") == "not_assessable"
    ]
    if unresolved:
        raise PassportError("لا تجتاز بوابة %s لاعتراضات ناقد حرجية/رئيسية: %s" %
                            (gate, "، ".join(str(i) for i in unresolved)), 1)
    if unassessed:
        raise PassportError("لا تجتاز بوابة %s مع معايير ناقد غير قابلة للتقييم: %s" %
                            (gate, "، ".join(str(i) for i in unassessed)), 1)
    if integrity_report.get("verdict") == "BLOCKED":
        raise PassportError("لا تجتاز بوابة %s وحكم النزاهة BLOCKED" % gate, 1)


def cmd_meta(p, a):
    with lock(p.root):
        idx = p.index()
        passed_gates = []
        for kv in a.set or []:
            k, _, v = kv.partition("=")
            if k == "stage" and v not in STAGES:
                raise PassportError("مرحلة غير معروفة: %s (%s)" % (v, "، ".join(STAGES)))
            if k == "stage":
                target = STAGES.index(v)
                ga = STAGES.index("G-A")
                gb = STAGES.index("G-B")
                if target > ga and idx["gates"].get("G-A") != "passed":
                    raise PassportError("لا يمكن الانتقال إلى G-A وما بعدها قبل اجتياز بوابة G-A", 1)
                if target > gb and idx["gates"].get("G-B") != "passed":
                    raise PassportError("لا يمكن الانتقال إلى G-B وما بعدها قبل اجتياز بوابة G-B", 1)
                decisions = p.load("decisions")
                if target > ga and not gate_passed_by_user(decisions, "G-A"):
                    raise PassportError("لا يمكن الانتقال بعد G-A بلا قرار الباحث المسجّل لبوابة G-A", 1)
                if target > gb and not gate_passed_by_user(decisions, "G-B"):
                    raise PassportError("لا يمكن الانتقال بعد G-B بلا قرار الباحث المسجّل لبوابة G-B", 1)
            if k.startswith("gate.") and k[5:] in ("G-A", "G-B"):
                gate = k[5:]
                if v not in ("passed", "failed"):
                    raise PassportError("قيمة بوابة غير مسموح بها: %s (المسموح passed أو failed)" % gate, 1)
                if v == "passed":
                    if idx.get("stage") != gate:
                        raise PassportError("لا يمكن اجتياز %s إلا والمرحلة الحالية هي %s" % (gate, gate), 1)
                    decisions = p.load("decisions")
                    if not gate_passed_by_user(decisions, gate):
                        raise PassportError("بوابة %s تحتاج قرار الباحث المسجّل gate:%s:passed" % (gate, gate), 1)
                    require_completed_review(p, idx, gate)
                    if idx["gates"].get(gate) != "passed":
                        passed_gates.append(gate)
            if k in ("title", "study_type", "discipline", "stage"):
                idx[k] = v
            elif k.startswith("gate."):
                idx["gates"][k[5:]] = v
            elif k.startswith("note."):
                idx["notes"][k[5:]] = v
            else:
                raise PassportError("مفتاح غير مسموح: " + k)
        if a.set:
            p.log(idx, "meta", a.set)
            p.save_index(idx)
        for gate in passed_gates:
            archive_dir = pathlib.Path(a.archive_dir)
            archive_name = "passport_%s_%s.zip" % (
                gate.replace("-", ""),
                datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ"),
            )
            archive = archive_dir / archive_name
            archive.parent.mkdir(parents=True, exist_ok=True)
            cmd_pack(p, argparse.Namespace(out=str(archive), force=False))
    print(json.dumps({k: idx[k] for k in ("title", "study_type", "discipline", "stage", "gates", "notes", "source_weights")}, ensure_ascii=False, indent=1))


def cmd_read(p, a):
    idx = p.index()
    obj = p.load(a.frag)
    if a.key is not None:
        if isinstance(obj, dict):
            if a.key not in obj:
                raise PassportError("المفتاح غير موجود: " + a.key, 1)
            obj = obj[a.key]
        else:
            raise PassportError("الشظية قائمة؛ اقرأها كاملة")
    print(json.dumps(obj, ensure_ascii=False, indent=1))
    print("# version=%s sha256=%s" % (idx["fragments"].get(a.frag, {}).get("version"), idx["fragments"].get(a.frag, {}).get("sha256", "")[:12]), file=sys.stderr)


def parse_value(s):
    try:
        return json.loads(s)
    except json.JSONDecodeError:
        raise PassportError("القيمة ليست JSON صالحاً")


def cmd_write(p, a):
    if FRAGMENTS.get(a.frag) is not dict:
        raise PassportError("write للشظايا المفتاحية فقط؛ استعمل append للقوائم")
    with lock(p.root):
        idx = p.index()
        obj = p.load(a.frag)
        val = parse_value(a.value)
        if a.frag in ("sources", "claims", "lit_cards", "learned_rules") and not isinstance(val, dict):
            raise PassportError("قيمة %s يجب أن تكون كائن JSON" % a.frag)
        if a.frag == "sources":
            st = val.get("status") if isinstance(val, dict) else None
            if st not in SOURCE_STATUS:
                raise PassportError("حالة المصدر يجب أن تكون إحدى: " + "، ".join(sorted(SOURCE_STATUS)))
            if st == "verified":
                miss = [k for k in ("title", "authors", "year", "pdf_url", "evidence_pages") if not val.get(k)]
                if miss:
                    raise PassportError("verified يتطلب (H1): " + "، ".join(miss), 1)
                ep = val.get("evidence_pages")
                if not isinstance(ep, dict):
                    raise PassportError("verified يحتاج evidence_pages ككائن حقول الستة", 1)
                missing_fields = [field for field in EVIDENCE_FIELDS if field not in ep]
                if missing_fields:
                    raise PassportError("verified ينقص حقول الأدلة: " + "، ".join(missing_fields), 1)
                for field, evidence in ep.items():
                    if isinstance(evidence, dict):
                        text = evidence.get("text")
                        page = evidence.get("page")
                        if not isinstance(text, str) or not text.strip():
                            raise PassportError("evidence_pages[%s].text يجب أن يكون نصاً غير فارغ" % field, 1)
                        if not isinstance(page, (str, int)) or str(page).strip() == "":
                            raise PassportError("evidence_pages[%s].page يجب أن يكون صفحة نصية أو رقمية" % field, 1)
                    else:
                        raise PassportError("evidence_pages[%s] يجب أن يكون كائناً {text,page}" % field, 1)
                checks = val.get("checks")
                missing_checks = [] if isinstance(checks, dict) else ("V1", "V2", "V3", "V4", "V5", "V6")
                if isinstance(checks, dict):
                    missing_checks = [key for key in ("V1", "V2", "V3", "V4", "V5", "V6")
                                      if not isinstance(checks.get(key), dict) or checks[key].get("ok") is not True]
                if missing_checks:
                    raise PassportError("verified يحتاج checks ناجحة لكل من: " + "، ".join(missing_checks), 1)
                pp = policy_problems(val)
                if pp:
                    raise PassportError("لا يُقبل verified: " + "؛ ".join(pp) + " — استعمل rejected مع السبب", 1)
        obj[a.key] = val
        p.store(idx, a.frag, obj, a.expect_version)
        p.log(idx, "write", {"frag": a.frag, "key": a.key})
        p.save_index(idx)
    print("كُتب %s[%s]" % (a.frag, a.key))


def cmd_del(p, a):
    if FRAGMENTS.get(a.frag) is not dict:
        raise PassportError("del للشظايا المفتاحية فقط")
    with lock(p.root):
        idx = p.index()
        obj = p.load(a.frag)
        if a.key not in obj:
            raise PassportError("المفتاح غير موجود: " + a.key, 1)
        del obj[a.key]
        p.store(idx, a.frag, obj, a.expect_version)
        p.log(idx, "del", {"frag": a.frag, "key": a.key})
        p.save_index(idx)
    print("حُذف %s[%s]" % (a.frag, a.key))


def cmd_append(p, a):
    if FRAGMENTS.get(a.frag) is not list:
        raise PassportError("append للقوائم فقط (decisions, corrections_log, audit_log)")
    with lock(p.root):
        idx = p.index()
        obj = p.load(a.frag)
        obj.append(parse_value(a.value))
        p.store(idx, a.frag, obj, a.expect_version)
        if a.frag != "audit_log":
            p.log(idx, "append", {"frag": a.frag})
        p.save_index(idx)
    print("أُضيف إلى", a.frag)


def cmd_request(p, a):
    with lock(p.root):
        idx = p.index()
        requests = p.load("request_log")
        if a.sub == "list":
            print(json.dumps(requests, ensure_ascii=False, indent=1))
            return
        entry = {
            "id": max((r.get("id", 0) for r in requests if isinstance(r, dict)), default=0) + 1,
            "t": now(),
            "title": a.title.strip(),
            "details": a.details.strip(),
            "status": a.status,
        }
        if not entry["title"] or not entry["details"]:
            raise PassportError("عنوان الطلب وتفاصيله مطلوبان ولا يجوز أن يكونا فارغين", 2)
        requests.append(entry)
        p.store(idx, "request_log", requests)
        p.log(idx, "request_saved", {"id": entry["id"], "title": entry["title"], "status": entry["status"]})
        p.save_index(idx)
    print(json.dumps(entry, ensure_ascii=False, indent=1))


def active_correction_indices(corrections):
    superseded = set()
    for entry in corrections:
        if isinstance(entry, dict):
            targets = entry.get("supersedes", [])
            if isinstance(targets, list):
                superseded.update(i for i in targets if isinstance(i, int))
    return {
        i for i, entry in enumerate(corrections, 1)
        if i not in superseded and isinstance(entry, dict) and entry.get("accepted") is True
    }


def cmd_learn(p, a):
    with lock(p.root):
        idx = p.index()
        proposals = p.load("proposed_rules")
        learned = p.load("learned_rules")
        corrections = p.load("corrections_log")
        decisions = p.load("decisions")
        if a.propose:
            if not a.rule or not a.scope or not a.evidence:
                raise PassportError("--propose يتطلب --rule و--scope ودليلاً مقبولاً واحداً على الأقل")
            if a.propose in proposals or a.propose in learned:
                raise PassportError("المعرف موجود مسبقاً: " + a.propose, 1)
            active = active_correction_indices(corrections)
            try:
                evidence = sorted(set(int(value) for value in a.evidence))
            except ValueError:
                raise PassportError("أرقام evidence يجب أن تكون أعداداً صحيحة")
            if not evidence or any(number not in active for number in evidence):
                raise PassportError("الأدلة يجب أن تشير إلى تصحيحات مقبولة وغير مستبدلة فقط", 1)
            proposals[a.propose] = {
                "rule": a.rule,
                "scope": a.scope,
                "evidence": evidence,
                "proposed_at": now(),
                "approved_by_user": False,
            }
            p.store(idx, "proposed_rules", proposals)
            p.log(idx, "learn_propose", {"id": a.propose, "evidence": evidence})
        elif a.approve:
            proposal = proposals.get(a.approve)
            if not proposal:
                raise PassportError("القاعدة المقترحة غير موجودة: " + a.approve, 1)
            if a.approve in learned:
                raise PassportError("القاعدة معتمدة مسبقاً: " + a.approve, 1)
            active = active_correction_indices(corrections)
            evidence = proposal.get("evidence", [])
            if not evidence or any(number not in active for number in evidence):
                raise PassportError("لا يمكن اعتماد القاعدة: بعض أدلتها مرفوضة أو مستبدلة", 1)
            learned[a.approve] = {
                "rule": proposal["rule"],
                "scope": proposal["scope"],
                "evidence": evidence,
                "approved_by_user": True,
                "approved_at": now(),
            }
            del proposals[a.approve]
            decisions.append({
                "t": now(), "stage": idx.get("stage", "S0"),
                "decision": "learn:approve:%s" % a.approve, "by": "user",
            })
            p.store(idx, "learned_rules", learned)
            p.store(idx, "proposed_rules", proposals)
            p.store(idx, "decisions", decisions)
            p.log(idx, "learn_approve", {"id": a.approve})
        else:
            if not a.reason:
                raise PassportError("--supersede يتطلب --reason")
            supersedes = sorted(set(a.supersede or []))
            if not supersedes or any(i < 1 or i > len(corrections) for i in supersedes):
                raise PassportError("--supersede يتطلب أرقام تصحيحات موجودة")
            if any(i not in active_correction_indices(corrections) for i in supersedes):
                raise PassportError("لا يمكن استبدال تصحيح مرفوض أو مستبدل سابقاً", 1)
            corrections.append({
                "t": now(), "kind": "supersede", "supersedes": supersedes,
                "reason": a.reason, "accepted": True,
            })
            p.store(idx, "corrections_log", corrections)
            p.log(idx, "learn_supersede", {"entries": supersedes})
        p.save_index(idx)
    print("تم تحديث سجل التعلم.")


def cmd_review_log(p, a):
    with lock(p.root):
        idx = p.index()
        entry = {
            "t": now(), "action": "review",
            "detail": {"isolated": a.isolated == "true", "disclaimer": (
                "هذه المراجعة أُجريت في المحادثة نفسها وليست مراجعة معزولة."
                if a.isolated == "false" else "استُخدم وكيل مراجعة معزول."
            )},
        }
        log = p.load("audit_log")
        log.append(entry)
        p.store(idx, "audit_log", log)
        p.save_index(idx)
    print("سُجّلت المراجعة (isolated=%s)." % str(a.isolated).lower())


def cmd_draft(p, a):
    if a.sub == "list":
        print(json.dumps(p.index()["drafts"], ensure_ascii=False, indent=1)); return
    if not NAME_OK.match(a.name or ""):
        raise PassportError("اسم مسودة غير صالح")
    if a.sub == "save" and not a.file:
        raise PassportError("draft save يتطلب --file")
    with lock(p.root):
        idx = p.index()
        if a.sub == "save":
            data = pathlib.Path(a.file).read_bytes()
            ver = 1 + max([d["version"] for d in idx["drafts"] if d["name"] == a.name] or [0])
            fn = "drafts/%s.v%d.md" % (a.name, ver)
            atomic_write(p.root / fn, data)
            idx["drafts"].append({"name": a.name, "version": ver, "file": fn, "sha256": sha(data), "saved": now(), "note": a.note or ""})
            p.log(idx, "draft_save", {"name": a.name, "version": ver})
            p.save_index(idx)
            print("حُفظت", fn)
        elif a.sub == "get":
            c = [d for d in idx["drafts"] if d["name"] == a.name and (a.version is None or d["version"] == a.version)]
            if not c:
                raise PassportError("مسودة غير موجودة", 1)
            d = max(c, key=lambda d: d["version"])
            sys.stdout.write((p.root / d["file"]).read_text(encoding="utf-8"))


def validate(p):
    errs, warns = [], []
    try:
        idx = p.index()
    except PassportError as e:
        return [str(e)], []
    if idx.get("schema") != SCHEMA:
        errs.append("إصدار مخطط غير مدعوم: %s (المدعوم %s)؛ لا تُصلح الشظايا يدوياً دون تأكيد" % (idx.get("schema"), SCHEMA))
    expected_weights = {"institute_guide": 40, "complete_thesis": 40, "partial_thesis": 20}
    weights = idx.get("source_weights")
    if weights is None:
        warns.append("الجواز القديم بلا source_weights؛ يُضاف افتراض الدليل 40/الرسالة الكاملة 40/الجزء الناقص 20 عند الإصدار التالي")
    elif weights != expected_weights:
        errs.append("أوزان المصادر غير مطابقة للإطار المعتمد: دليل المعهد 40/الرسالة الكاملة 40/الجزء الناقص 20")
    gates = idx.get("gates", {})
    try:
        decisions_for_gates = p.load("decisions")
    except Exception:
        decisions_for_gates = []
    for gate in ("G-A", "G-B"):
        value = gates.get(gate)
        if value not in (None, "passed", "failed"):
            errs.append("بوابة %s بقيمة غير مسموح بها: %s" % (gate, value))
    try:
        current_stage = STAGES.index(idx.get("stage", "S0"))
    except ValueError:
        errs.append("مرحلة غير معروفة في الجواز")
        current_stage = STAGES.index("S0")
    if current_stage > STAGES.index("G-A") and gates.get("G-A") != "passed":
        errs.append("تجاوز غير مسموح لبوابة G-A قبل S6 وما بعدها")
    if gates.get("G-A") == "passed" and not gate_passed_by_user(decisions_for_gates, "G-A"):
        errs.append("بوابة G-A passed بلا قرار الباحث المسجّل gate:G-A:passed")
    if current_stage > STAGES.index("G-B") and gates.get("G-B") != "passed":
        errs.append("تجاوز غير مسموح لبوابة G-B قبل S9")
    if gates.get("G-B") == "passed" and not gate_passed_by_user(decisions_for_gates, "G-B"):
        errs.append("بوابة G-B passed بلا قرار الباحث المسجّل gate:G-B:passed")
    loaded = {}
    for n in FRAGMENTS:
        meta = idx.get("fragments", {}).get(n)
        path = p.root / (n + ".json")
        if not meta:
            if n in ("proposed_rules", "session_state"):
                loaded[n] = {} if FRAGMENTS[n] is dict else []
                continue
            if n == "request_log":
                loaded[n] = []
                continue
            errs.append("شظية غائبة من الفهرس: " + n); continue
        if not path.exists():
            errs.append("ملف الشظية مفقود: %s.json" % n); continue
        b = path.read_bytes()
        if sha(b) != meta["sha256"]:
            errs.append("هاش غير مطابق (تعديل خارج الأداة؟): %s.json" % n)
        try:
            loaded[n] = json.loads(b.decode("utf-8"))
        except Exception as e:
            errs.append("JSON تالف في %s.json: %s" % (n, e)); continue
        if not isinstance(loaded[n], FRAGMENTS[n]):
            errs.append("نوع غير متوقع في " + n)
        else:
            try:
                Passport.check_clean(n, loaded[n])
            except PassportError as e:
                errs.append("%s: %s" % (n, e))
    for d in idx.get("drafts", []):
        f = p.root / d["file"]
        if not f.exists():
            errs.append("مسودة مفقودة: " + d["file"])
        elif sha(f.read_bytes()) != d["sha256"]:
            errs.append("هاش مسودة غير مطابق: " + d["file"])
    src = loaded.get("sources", {})
    src = {k: v for k, v in src.items() if isinstance(v, dict)}
    for sid, s in src.items():
        if s.get("status") not in SOURCE_STATUS:
            errs.append("مصدر %s بحالة غير معروفة: %s" % (sid, s.get("status")))
        if s.get("status") == "verified":
            miss = [k for k in ("title", "authors", "year", "pdf_url", "evidence_pages") if not s.get(k)]
            if miss:
                errs.append("مصدر %s verified لكن ينقصه (H1): %s" % (sid, "، ".join(miss)))
            ep = s.get("evidence_pages")
            if not isinstance(ep, dict):
                errs.append("مصدر %s verified يحتاج evidence_pages ككائن من حقول الستة" % sid)
            else:
                missing_fields = [field for field in EVIDENCE_FIELDS if field not in ep]
                if missing_fields:
                    errs.append("مصدر %s verified ينقص حقول الأدلة: %s" % (sid, "، ".join(missing_fields)))
                for field, evidence in ep.items():
                    if isinstance(evidence, dict):
                        text = evidence.get("text")
                        page = evidence.get("page")
                        if not isinstance(text, str) or not text.strip():
                            errs.append("مصدر %s evidence_pages[%s].text يجب أن يكون نصاً غير فارغ" % (sid, field))
                        if not isinstance(page, (str, int)) or str(page).strip() == "":
                            errs.append("مصدر %s evidence_pages[%s].page يجب أن يكون صفحة نصية أو رقمية" % (sid, field))
                    else:
                        errs.append("مصدر %s evidence_pages[%s] يجب أن يكون كائناً text/page" % (sid, field))
            checks = s.get("checks")
            if not isinstance(checks, dict):
                errs.append("مصدر %s verified ينقص checks V1–V6" % sid)
            else:
                missing_checks = [key for key in ("V1", "V2", "V3", "V4", "V5", "V6")
                                  if not isinstance(checks.get(key), dict) or checks[key].get("ok") is not True]
                if missing_checks:
                    errs.append("مصدر %s verified لم يجتز فحوصاً ناجحة: %s" % (sid, "، ".join(missing_checks)))
            for why in policy_problems(s):
                errs.append("مصدر %s verified يخالف سياسة المصادر: %s" % (sid, why))
    for frag in ("sources", "claims", "lit_cards", "learned_rules", "proposed_rules"):
        for k, v in list(loaded.get(frag, {}).items()):
            if not isinstance(v, dict):
                errs.append("%s[%s] ليس كائناً" % (frag, k))
                loaded[frag].pop(k)
    for cid, c in loaded.get("claims", {}).items():
        if c.get("status") == "rejected":      # ادعاء مرفوض: مُسجَّل للتتبع ولا يدخل النص؛ يُشترط السبب
            if not c.get("reason"):
                errs.append("ادعاء مرفوض %s بلا سبب" % cid)
            continue
        kind = c.get("kind", "cited")
        ids = c.get("source_ids", [])
        if kind == "cited":
            if not ids:
                errs.append("ادعاء %s منسوب بلا مصدر" % cid)
            for sid in ids:
                if sid not in src:
                    errs.append("ادعاء %s يشير إلى مصدر غير موجود: %s" % (cid, sid))
                elif src[sid].get("status") != "verified":
                    errs.append("ادعاء %s يشير إلى مصدر غير verified (%s: %s) — H1" % (cid, sid, src[sid].get("status")))
            if not c.get("page"):
                errs.append("ادعاء %s بلا رقم صفحة (H1-ج)" % cid)
        elif kind == "data":
            if c.get("data_ref") not in loaded.get("data_registry", {}):
                errs.append("ادعاء رقمي %s بلا بيانات مسجَّلة في data_registry — H2" % cid)
        elif kind != "own":
            warns.append("ادعاء %s بنوع غير معروف: %s" % (cid, kind))
    for lid, r in loaded.get("learned_rules", {}).items():
        if not r.get("approved_by_user"):
            errs.append("قاعدة متعلَّمة %s بلا موافقة الباحث (approved_by_user)" % lid)
    active_corrections = active_correction_indices(loaded.get("corrections_log", []))
    for rid, rule in loaded.get("proposed_rules", {}).items():
        if not isinstance(rule, dict):
            errs.append("قاعدة مقترحة %s ليست كائناً" % rid)
            continue
        if rule.get("approved_by_user") is not False:
            errs.append("قاعدة مقترحة %s يجب أن تبقى غير مفعّلة" % rid)
        evidence = rule.get("evidence", [])
        if any(not isinstance(number, int) or number not in active_corrections for number in evidence):
            errs.append("قاعدة مقترحة %s تعتمد تصحيحات مرفوضة أو مستبدلة" % rid)
    for cid, c in loaded.get("lit_cards", {}).items():
        if c.get("source_id") not in src:
            errs.append("بطاقة دراسة %s بمصدر غير موجود" % cid)
    return errs, warns


def cmd_validate(p, a):
    errs, warns = validate(p)
    for w in warns:
        print("تحذير:", w)
    for e in errs:
        print("فشل:", e)
    print("VALID" if not errs else "INVALID (%d)" % len(errs))
    return 1 if errs else 0


def cmd_rehash(p, a):
    if not a.confirm:
        raise PassportError("أضف --confirm: إعادة الهاش تقبل التعديل اليدوي وتُسجَّل")
    with lock(p.root):
        idx = p.index()
        changed = []
        for n in FRAGMENTS:
            f = p.root / (n + ".json")
            if f.exists():
                b = f.read_bytes()
                try:
                    obj = json.loads(b.decode("utf-8"))
                except Exception as e:
                    raise PassportError("لا يمكن إعادة هاش %s: JSON تالف (%s)" % (n, e), 1)
                if idx["fragments"].get(n, {}).get("sha256") != sha(b):
                    m = idx["fragments"].setdefault(n, {"version": 0})
                    m.update({"sha256": sha(b), "version": m["version"] + 1, "bytes": len(b), "updated": now()})
                    changed.append(n)
        for d in idx["drafts"]:
            f = p.root / d["file"]
            if f.exists() and sha(f.read_bytes()) != d["sha256"]:
                d["sha256"] = sha(f.read_bytes()); changed.append(d["file"])
        p.log(idx, "rehash", changed)
        p.save_index(idx)
    print("أُعيد هاش:", changed or "لا تغيير")


def cmd_pack(p, a):
    errs, _ = validate(p)
    if errs and not a.force:
        for e in errs:
            print("فشل:", e)
        raise PassportError("الجواز غير صالح؛ أصلحه أو استعمل --force", 1)
    idx = p.index()
    out = pathlib.Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(p.ipath, "index.json")
        for n in FRAGMENTS:
            f = p.root / (n + ".json")
            if f.exists():
                z.write(f, n + ".json")
        for d in idx["drafts"]:
            f = p.root / d["file"]
            if f.exists():
                z.write(f, d["file"])
        review_root = p.root / "reviews"
        if review_root.is_dir():
            for f in sorted(review_root.rglob("*.json")):
                if f.is_file() and not f.is_symlink():
                    member = f.relative_to(p.root).as_posix()
                    if safe_member(member):
                        z.write(f, member)
    print("حُزم:", out, "(%d بايت)" % out.stat().st_size)


def cmd_restore(p, a):
    target = pathlib.Path(a.dir).resolve()
    if target.exists() and any(target.iterdir()):
        raise PassportError("مجلد الاستعادة غير فارغ؛ اختر مجلداً جديداً", 1)
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = pathlib.Path(tempfile.mkdtemp(prefix=".passport-restore-", dir=str(target.parent)))
    try:
        with zipfile.ZipFile(a.zip) as archive:
            names = archive.namelist()
            bad = [name for name in names if not safe_member(name)]
            if bad or len(names) != len(set(names)):
                raise PassportError("الأرشيف يحتوي أسماء غير مسموحة أو مكررة: %s" % bad[:5], 1)
            for name in names:
                info = archive.getinfo(name)
                if info.external_attr >> 16 & 0o170000 == 0o120000:
                    raise PassportError("روابط رمزية غير مسموحة في الأرشيف: " + name, 1)
                if name.endswith("/"):
                    continue
                dest = (staging / name).resolve()
                if staging.resolve() not in dest.parents:
                    raise PassportError("مسار خارج مجلد الاستعادة: " + name, 1)
            for name in names:
                if name.endswith("/"):
                    continue
                atomic_write(staging / name, archive.read(name))
        restored = Passport(staging)
        errs, _ = validate(restored)
        if errs:
            raise PassportError("الأرشيف لا يجتاز التحقق: " + "؛ ".join(errs[:5]), 1)
        if target.exists():
            target.rmdir()
        os.replace(staging, target)
    except zipfile.BadZipFile as exc:
        raise PassportError("ملف الأرشيف تالف أو ليس ZIP صالحاً: %s" % exc, 1)
    finally:
        if staging.exists():
            shutil.rmtree(staging)
    print("استُعيد الجواز إلى", target, "ثم اجتاز validate.")


def safe_member(name):
    if name.startswith(("/", "\\")) or ".." in pathlib.PurePosixPath(name).parts or ":" in name or "\\" in name:
        return False
    if name == "index.json":
        return True
    if re.fullmatch(r"[a-z_]+\.json", name) and name[:-5] in FRAGMENTS:
        return True
    parts = pathlib.PurePosixPath(name).parts
    if (len(parts) == 3 and parts[0] == "reviews"
            and re.fullmatch(r"[0-9a-f]{32}", parts[1])
            and parts[2] in ("critic.json", "integrity.json", "verifier.json")):
        return True
    return bool(re.fullmatch(r"drafts/[\w\u0600-\u06FF.\-]{1,100}\.md", name))


def cmd_unpack(p, a):
    target = pathlib.Path(a.dir).resolve()
    if target.exists() and any(target.iterdir()) and not a.force:
        raise PassportError("المجلد الهدف غير فارغ (استعمل --force)")
    with zipfile.ZipFile(a.zip) as z:
        names = z.namelist()
        bad = [n for n in names if not safe_member(n)]
        if bad:
            raise PassportError("ملفات مرفوضة في الأرشيف (zip-slip أو اسم غير مسموح): %s" % bad[:5], 1)
        for n in names:
            dest = (target / n).resolve()
            if target not in dest.parents and dest != target:
                raise PassportError("مسار خارج الهدف: " + n, 1)
        target.mkdir(parents=True, exist_ok=True)
        for n in names:
            if n.endswith("/"):
                continue
            atomic_write(target / n, z.read(n))
    q = Passport(target)
    errs, warns = validate(q)
    for e in errs:
        print("فشل:", e)
    print("فُتح في", target, "VALID" if not errs else "INVALID (%d)" % len(errs))
    return 1 if errs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="passport")
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("init")
    s.add_argument("--title", required=True)
    study_type = s.add_mutually_exclusive_group(required=True)
    study_type.add_argument("--type", dest="type", choices=["quantitative", "qualitative", "mixed", "theoretical"])
    study_type.add_argument("--study-type", dest="type", choices=["quantitative", "qualitative", "mixed", "theoretical"])
    s.add_argument("--discipline")
    sp.add_parser("show")
    s = sp.add_parser("meta"); s.add_argument("--set", action="append"); s.add_argument("--archive-dir", default="outputs")
    s = sp.add_parser("read"); s.add_argument("frag"); s.add_argument("--key")
    s = sp.add_parser("write"); s.add_argument("frag"); s.add_argument("--key", required=True); s.add_argument("--value", required=True); s.add_argument("--expect-version", type=int)
    s = sp.add_parser("del"); s.add_argument("frag"); s.add_argument("--key", required=True); s.add_argument("--expect-version", type=int)
    s = sp.add_parser("append"); s.add_argument("frag"); s.add_argument("--value", required=True); s.add_argument("--expect-version", type=int)
    s = sp.add_parser("request"); s.add_argument("sub", choices=["add", "list"])
    s.add_argument("--title"); s.add_argument("--details"); s.add_argument("--status", default="open")
    s = sp.add_parser("draft"); s.add_argument("sub", choices=["save", "list", "get"]); s.add_argument("name", nargs="?"); s.add_argument("--file", required=False); s.add_argument("--note"); s.add_argument("--version", type=int)
    sp.add_parser("validate")
    s = sp.add_parser("rehash"); s.add_argument("--confirm", action="store_true")
    s = sp.add_parser("pack"); s.add_argument("out"); s.add_argument("--force", action="store_true")
    s = sp.add_parser("unpack"); s.add_argument("zip"); s.add_argument("--force", action="store_true")
    s.add_argument("--dir", dest="dir", required=True)
    s = sp.add_parser("restore"); s.add_argument("zip"); s.add_argument("--dir", required=True)
    s = sp.add_parser("learn")
    group = s.add_mutually_exclusive_group(required=True)
    group.add_argument("--propose")
    group.add_argument("--approve")
    group.add_argument("--supersede", type=int, nargs="+")
    s.add_argument("--rule")
    s.add_argument("--scope")
    s.add_argument("--evidence", action="append", default=[])
    s.add_argument("--reason")
    s = sp.add_parser("review-log"); s.add_argument("--isolated", choices=["true", "false"], required=True)
    a = ap.parse_args()
    # unpack يستعمل --dir كمجلد هدف لا كمجلد الجواز
    p = Passport(a.dir if a.cmd not in ("unpack", "restore") else ".")
    fn = {"init": cmd_init, "show": cmd_show, "meta": cmd_meta, "read": cmd_read, "write": cmd_write, "del": cmd_del, "append": cmd_append, "request": cmd_request,
          "draft": cmd_draft, "learn": cmd_learn, "review-log": cmd_review_log,
          "validate": cmd_validate, "rehash": cmd_rehash, "pack": cmd_pack,
          "unpack": cmd_unpack, "restore": cmd_restore}[a.cmd]
    try:
        return fn(p, a) or 0
    except PassportError as e:
        print("خطأ:", e, file=sys.stderr); return e.code
    except FileNotFoundError as e:
        print("خطأ: ملف غير موجود:", e.filename, file=sys.stderr); return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:  # مثل `| head`
        sys.exit(0)
