#!/usr/bin/env python3
"""يبني صفحة وحدة الوكلاء بحقن agents/*.md حرفياً (prompt = محتوى الملف)."""
import argparse
import json
import pathlib

root = pathlib.Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", nargs="?", default="agents_console.html",
                    help="مسار صفحة HTML الناتجة (الافتراضي: agents_console.html)")
    output = pathlib.Path(ap.parse_args().output)
    agents = {
        name: (root / "agents" / (name + ".md")).read_text(encoding="utf-8")
        for name in ("critic", "integrity", "verifier")
    }
    template = (root / "tools" / "agents_console_template.html").read_text(encoding="utf-8")
    marker = "/*AGENTS*/{}"
    if marker not in template:
        ap.error("قالب وحدة الوكلاء لا يحتوي موضع إدراج التعليمات")
    payload = json.dumps(agents, ensure_ascii=False).replace("</", "<\\/")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(template.replace(marker, payload), encoding="utf-8")
    print(output, output.stat().st_size, "bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
