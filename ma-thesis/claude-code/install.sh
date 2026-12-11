#!/usr/bin/env bash
# تثبيت ma-thesis في Claude Code: المهارة ← ~/.claude/skills/ma-thesis ، والوكلاء الفرعيون ← ~/.claude/agents/
# الاستخدام:  bash claude-code/install.sh [--uninstall] [--project]
#   --project  يثبّت في ./.claude بدل ~/.claude (للمشروع الحالي فقط)
#   CLAUDE_HOME=/مسار يغيّر الجذر (للاختبار)
# ينسخ ملفات الوكلاء مع frontmatter المسجل كما هو؛ الأصول تبقى موحدة بين الإضافة والتثبيت المستقل.
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="${CLAUDE_HOME:-$HOME/.claude}"
[[ "${*}" == *--project* ]] && ROOT="$PWD/.claude"
SK="$ROOT/skills/ma-thesis"; AG="$ROOT/agents"
NAMES=(ma-thesis-verifier ma-thesis-critic ma-thesis-integrity)

if [[ "${*}" == *--uninstall* ]]; then
  chmod -R u+w "$SK" 2>/dev/null || true; rm -rf "$SK"
  for n in "${NAMES[@]}"; do rm -f "$AG/$n.md"; done
  echo "أُزيل ma-thesis من $ROOT"; exit 0
fi

command -v python3 >/dev/null || { echo "يلزم python3 (السكربتات)"; exit 1; }
python3 "$SRC/scripts/guide_verify.py" "$SRC" >/dev/null || { echo "فشل: أجزاء الدليل لا تطابق الأصل؛ لن أثبّت"; exit 1; }

mkdir -p "$ROOT/skills" "$AG"
[[ -d "$SK" ]] && { chmod -R u+w "$SK"; rm -rf "$SK"; }
cp -R "$SRC" "$SK"
rm -rf "$SK/.git" "$SK/TESTS.md.bak" 2>/dev/null || true
find "$SK" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
chmod a-w "$SK"/references/guide/G*.md "$SK"/references/humanizer_upstream/{SKILL.upstream.md,LICENSE,README.md}

gen() {  # اسم ملف الوكيل | ملف المصدر
  cp "$SRC/agents/$2.md" "$AG/$1.md"
}
gen ma-thesis-verifier verifier
gen ma-thesis-critic critic
gen ma-thesis-integrity integrity

python3 "$SK/scripts/guide_verify.py" "$SK" >/dev/null && echo "✔ الدليل مطابق للأصل في الموضع الجديد"
echo "✔ المهارة: $SK"
for n in "${NAMES[@]}"; do echo "✔ وكيل فرعي: $AG/$n.md"; done
echo "أعد تشغيل Claude Code ثم اكتب: /ma-thesis"
