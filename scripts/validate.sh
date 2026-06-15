#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

fail() {
  echo "validate: $*" >&2
  exit 1
}

echo "checking skill structure..."
for skill_dir in skills/*; do
  [ -d "$skill_dir" ] || continue
  [ -f "$skill_dir/SKILL.md" ] || fail "missing $skill_dir/SKILL.md"
done

echo "checking forbidden local artifacts..."
forbidden_paths="$(
  find . \
    \( -path './.git' -o -path './.git/*' \) -prune -o \
    \( -path '*/vendor' \
      -o -path '*/node_modules' \
      -o -path '*/__pycache__' \
      -o -name '*.pyc' \
      -o -name '.env' \
      -o -name '*.env' \
      -o -path '*/created_drafts/*' \
      -o -name '*.jpg' \
      -o -name '*.jpeg' \
      -o -name '*.JPG' \
      -o -name '*.JPEG' \
      -o -name '*.heic' \
      -o -name '*.HEIC' \
      -o -name '*.pdf' \
      -o -name '*.docx' \
      -o -name '*.xlsx' \) \
    -print
)"
[ -z "$forbidden_paths" ] || fail "forbidden files found:
$forbidden_paths"

echo "checking sensitive strings..."
if command -v rg >/dev/null 2>&1; then
  if rg -n \
    'qicaichao|七彩巢|SynologyDrive-7Color|小小的我|宁波市|江北|/Users/ymzhang|学员个人介绍|WECHAT_APP_SECRET\s*=|access_token[=: ][A-Za-z0-9._-]{20,}|media_id[=: ][A-Za-z0-9._-]{20,}' \
    . --glob '!scripts/validate.sh'; then
    fail "sensitive or local-only string matched"
  fi
else
  echo "rg not found; skipping sensitive string scan" >&2
fi

echo "checking shell scripts..."
while IFS= read -r script; do
  bash -n "$script"
done < <(find . -type f -name '*.sh' | sort)

echo "checking Python scripts..."
python_files="$(find . -type f -name '*.py' | sort)"
if [ -n "$python_files" ]; then
  python3 -m py_compile $python_files
  find . -type d -name __pycache__ -prune -exec rm -rf {} +
fi

echo "validate: ok"
