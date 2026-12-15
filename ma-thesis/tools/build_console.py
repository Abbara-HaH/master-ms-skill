#!/usr/bin/env python3
"""يبني صفحة وحدة الوكلاء مع حذف frontmatter وإضافة عنوان الدور لكل وكيل."""
import argparse
import json
import pathlib

root = pathlib.Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", nargs="?", default="agents_console.html",
                    help="مسار صفحة HTML الناتجة (الافتراضي: agents_console.html)")
    output = pathlib.Path(ap.parse_args().output)
    labels = {"critic": "الناقد", "integrity": "النزاهة", "verifier": "المتحقق"}
    agents = {}
    for name, label in labels.items():
        lines = (root / "agents" / (name + ".md")).read_text(encoding="utf-8").splitlines()
        if lines and lines[0].strip() == "---":
            try:
                end = lines.index("---", 1)
            except ValueError as exc:
                raise ValueError("frontmatter غير مغلق في agents/%s.md" % name) from exc
            lines = lines[end + 1:]
        agents[name] = "# الوكيل: %s (%s)\n\n%s" % (label, name, "\n".join(lines).lstrip())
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
