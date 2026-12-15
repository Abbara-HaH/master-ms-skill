#!/usr/bin/env python3
"""تحقق من أن أجزاء الدليل (references/guide/G*.md) تعيد تكوين الأصل بايتاً ببايت.
الاستخدام:  python3 /مسار/المهارة/scripts/guide_verify.py [مجلد_الحزمة]
يقرأ MANIFEST.json (hash الأصل، وترتيب الأجزاء، وhash كل جزء) ويعيد التجميع والمقارنة.
"""
import argparse, hashlib, json, pathlib, sys

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package", nargs="?", type=pathlib.Path,
                    default=pathlib.Path(__file__).resolve().parent.parent,
                    help="مجلد المهارة/الحزمة (الافتراضي: مجلد هذا السكربت الأعلى)")
    root = ap.parse_args().package
    try:
        gdir = root / "references" / "guide"
        man = json.loads((gdir / "MANIFEST.json").read_text(encoding="utf-8"))
        blob = b""
        ok = True
        for part in man["parts"]:
            data = (gdir / part["file"]).read_bytes()
            digest = hashlib.sha256(data).hexdigest()
            if digest != part["sha256"]:
                print(f"FAIL part hash: {part['file']}")
                ok = False
            blob += data
        total = hashlib.sha256(blob).hexdigest()
        if total != man["original_sha256"]:
            print("FAIL assembled hash", total, "!=", man["original_sha256"])
            ok = False
        print("OK: الأجزاء تطابق الأصل" if ok else "MISMATCH")
        return 0 if ok else 1
    except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print("ERROR: تعذر التحقق من حزمة الدليل:", exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
