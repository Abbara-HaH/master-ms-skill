#!/usr/bin/env python3
"""يبني صفحة وحدة الوكلاء بحقن agents/*.md حرفياً (prompt = محتوى الملف). الاستخدام: build_console.py OUT.html"""
import json, pathlib, sys
root = pathlib.Path(__file__).resolve().parent.parent

def prompt_text(path):
    text = path.read_text(encoding="utf-8")
    if text.startswith("---\n"):
        _, _, remainder = text.partition("\n---\n")
        if not remainder:
            raise ValueError(f"agent frontmatter is not closed: {path}")
        return remainder.lstrip("\n")
    return text


agents = {n: prompt_text(root / "agents" / (n + ".md")) for n in ("critic", "integrity", "verifier")}
tpl = (root / "tools" / "agents_console_template.html").read_text(encoding="utf-8")
assert "/*AGENTS*/{}" in tpl
payload = json.dumps(agents, ensure_ascii=False).replace("</", "<\\/")
out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "agents_console.html")
out.write_text(tpl.replace("/*AGENTS*/{}", payload), encoding="utf-8")
print(out, out.stat().st_size, "bytes")
