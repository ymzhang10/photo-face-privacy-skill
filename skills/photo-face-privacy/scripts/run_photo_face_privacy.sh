#!/usr/bin/env bash
set -euo pipefail

SKILL_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV="${FACE_PRIVACY_VENV:-$HOME/.local/share/photo-face-privacy/.venv}"
PYTHON="$VENV/bin/python"

if [[ ! -x "$PYTHON" ]]; then
  cat >&2 <<EOF
photo-face-privacy dependency environment is missing:
  $PYTHON

Restore it with:
  "$SKILL_DIR/scripts/install_deps.sh"
EOF
  exit 127
fi

exec "$PYTHON" "$SKILL_DIR/scripts/photo_face_privacy.py" "$@"
