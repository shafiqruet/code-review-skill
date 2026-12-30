#!/usr/bin/env bash
# Install the code-review skill into a project (or personal) .claude/skills dir.
#
# Usage:
#   ./install.sh                                  # -> ./.claude/skills/code-review
#   ./install.sh /path/to/project                 # -> <project>/.claude/skills/code-review
#   ./install.sh ~/.claude/skills/code-review     # personal skill
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TARGET="${1:-$PWD}"

case "$TARGET" in
  */.claude/skills/code-review|*/skills/code-review)
    DEST="$TARGET"
    ;;
  *)
    DEST="$TARGET/.claude/skills/code-review"
    ;;
esac

mkdir -p "$DEST"

# Never copy VCS metadata, local Claude discovery links, scratch repos, run
# artifacts, or Python caches into the installed skill.
EXCLUDES=(
  ".git"
  ".claude"
  ".scratch"
  ".code-review"
  ".pytest_cache"
  "__pycache__"
  "*.pyc"
)

if command -v rsync >/dev/null 2>&1 && rsync --version >/dev/null 2>&1; then
  RSYNC_ARGS=(-a)
  for pattern in "${EXCLUDES[@]}"; do
    RSYNC_ARGS+=(--exclude "$pattern")
  done
  rsync "${RSYNC_ARGS[@]}" "$SRC/" "$DEST/"
else
  TAR_ARGS=()
  for pattern in "${EXCLUDES[@]}"; do
    TAR_ARGS+=(--exclude "./$pattern")
  done
  (cd "$SRC" && tar -cf - "${TAR_ARGS[@]}" .) | (cd "$DEST" && tar -xf -)
fi

echo "Installed code-review skill to $DEST"
echo "Validate with: python3 \"$DEST/scripts/pipeline.py\" --check"
