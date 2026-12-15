#!/usr/bin/env bash
# Install the ma-thesis Claude Code skill and its three named subagents.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ROOT="${CLAUDE_HOME:-$HOME/.claude}"
PROJECT=0
UNINSTALL=0
HOME_OPTION=0

usage() {
  cat <<'EOF'
Usage: bash ma-thesis/claude-code/install.sh [OPTIONS]

Install the skill into ~/.claude/skills/ma-thesis and its agents into
~/.claude/agents. Existing managed files are preserved as timestamped backups.

Options:
  --project       Install under ./.claude in the current project directory
  --home PATH     Use PATH instead of ~/.claude (also settable via CLAUDE_HOME)
  --uninstall     Remove the skill and the three managed agents
  -h, --help      Show this help without changing any files

Examples:
  bash ma-thesis/claude-code/install.sh
  bash ma-thesis/claude-code/install.sh --project
  CLAUDE_HOME=/tmp/claude-test bash ma-thesis/claude-code/install.sh
  bash ma-thesis/claude-code/install.sh --uninstall
EOF
}

fail() {
  echo "خطأ: $*" >&2
  exit 2
}

while (($#)); do
  case "$1" in
    --project)
      PROJECT=1
      shift
      ;;
    --home)
      (($# >= 2)) || fail "--home يحتاج مساراً"
      [[ -n "$2" && "$2" != -* ]] || fail "--home يحتاج مساراً صالحاً"
      ROOT="$2"
      HOME_OPTION=1
      shift 2
      ;;
    --uninstall)
      UNINSTALL=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      fail "خيار غير معروف: $1 (استعمل --help)"
      ;;
  esac
done

if ((PROJECT && HOME_OPTION)); then
  fail "لا تجمع --project مع --home"
fi
if ((PROJECT)); then
  ROOT="$PWD/.claude"
fi

SK="$ROOT/skills/ma-thesis"
AG="$ROOT/agents"
NAMES=(ma-thesis-verifier ma-thesis-critic ma-thesis-integrity)

if ((UNINSTALL)); then
  if [[ -L "$SK" ]]; then
    rm "$SK"
  elif [[ -d "$SK" ]]; then
    chmod -R u+w "$SK" 2>/dev/null || true
    rm -rf "$SK"
  fi
  for name in "${NAMES[@]}"; do
    rm -f "$AG/$name.md"
  done
  echo "أُزيلت ملفات ma-thesis المدارة من: $ROOT"
  echo "لم تُحذف النسخ الاحتياطية."
  exit 0
fi

command -v python3 >/dev/null || fail "يلزم python3 لتشغيل سكربتات المهارة"
[[ -f "$SRC/SKILL.md" ]] || fail "ملف SKILL.md غير موجود في $SRC"
[[ -d "$SRC/agents" && -d "$SRC/scripts" ]] || fail "مجلد agents أو scripts غير موجود"
python3 "$SRC/scripts/guide_verify.py" "$SRC" >/dev/null \
  || fail "أجزاء الدليل لا تطابق الأصل؛ لن أثبّت"

mkdir -p "$ROOT/skills" "$AG"
STAMP="$(date -u +%Y%m%dT%H%M%SZ).$$"
STAGE="$ROOT/skills/.ma-thesis-stage.$STAMP"
AG_STAGE="$AG/.ma-thesis-stage.$STAMP"
BACKUP="$ROOT/skills/ma-thesis.backup.$STAMP"
mkdir "$STAGE" "$AG_STAGE"

cleanup() {
  if [[ -d "$STAGE" ]]; then rm -rf "$STAGE"; fi
  if [[ -d "$AG_STAGE" ]]; then rm -rf "$AG_STAGE"; fi
}
trap cleanup EXIT

cp -R "$SRC/." "$STAGE/"
rm -rf "$STAGE/.git" "$STAGE/TESTS.md.bak"
find "$STAGE" -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
chmod a-w "$STAGE"/references/guide/G*.md \
  "$STAGE"/references/humanizer_upstream/SKILL.upstream.md \
  "$STAGE"/references/humanizer_upstream/LICENSE \
  "$STAGE"/references/humanizer_upstream/README.md
python3 "$STAGE/scripts/guide_verify.py" "$STAGE" >/dev/null \
  || fail "فشل التحقق من نسخة التثبيت"

gen() {
  local name="$1" description="$2" tools="$3" source="$4"
  {
    printf -- '%s\n' '---'
    printf 'name: %s\n' "$name"
    printf 'description: "%s"\n' "$description"
    printf 'tools: %s\n' "$tools"
    printf -- '%s\n' '---'
    cat "$SRC/agents/$source.md"
  } > "$AG_STAGE/$name.md"
}

gen ma-thesis-verifier \
  "يتحقق من مرجع بحثي وادعاء منسوب إليه (V1–V6) ويعيد JSON بحالة المصدر. استدعِه من ma-thesis فقط، بمرجع وادعاء دون المسودة." \
  "WebSearch, WebFetch, Read" verifier
gen ma-thesis-critic \
  "لجنة مناقشة صارمة: ينقد نص أطروحة علمياً ومنهجياً ويعيد اعتراضات JSON مرتبة بالخطورة. استدعِه من ma-thesis review دون المحادثة." \
  "Read" critic
gen ma-thesis-integrity \
  "يفحص نزاهة نص أطروحة (M1–M7 وسلسلة T1) ويعيد حكم CLEAR/SUSPECTED/BLOCKED بـJSON. استدعِه عند بوابتي G-A وG-B." \
  "Read" integrity

if [[ -e "$SK" || -L "$SK" ]]; then
  mv "$SK" "$BACKUP"
  echo "حُفظت النسخة السابقة في: $BACKUP"
fi
if ! mv "$STAGE" "$SK"; then
  if [[ -e "$BACKUP" ]]; then mv "$BACKUP" "$SK"; fi
  fail "تعذر تفعيل ملفات المهارة"
fi

for name in "${NAMES[@]}"; do
  if [[ -e "$AG/$name.md" || -L "$AG/$name.md" ]]; then
    mv "$AG/$name.md" "$AG/$name.md.backup.$STAMP"
  fi
  mv "$AG_STAGE/$name.md" "$AG/$name.md"
done

python3 "$SK/scripts/guide_verify.py" "$SK" >/dev/null \
  || fail "فشل التحقق بعد التثبيت"
echo "✔ المهارة: $SK"
for name in "${NAMES[@]}"; do
  echo "✔ وكيل فرعي: $AG/$name.md"
done
echo "أعد تشغيل Claude Code ثم اكتب: /ma-thesis"
