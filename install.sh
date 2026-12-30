#!/usr/bin/env bash
# Install the code-review skill into a project, personal Claude dir, or a
# ready-to-move package folder.
#
# Usage:
#   ./install.sh                         # -> ./.claude/skills/code-review (current project)
#   ./install.sh /path/to/project        # -> <project>/.claude/skills/code-review
#   ./install.sh --personal              # -> ~/.claude/skills/code-review
#   ./install.sh --package [dir]         # -> <dir>/code-review (move it yourself)
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE="project"
DEST=""

usage() {
  sed -n '2,10p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
}

case "${1:-}" in
  -h|--help)
    usage
    exit 0
    ;;
  --personal)
    MODE="personal"
    DEST="$HOME/.claude/skills/code-review"
    ;;
  --package)
    MODE="package"
    DEST="${2:-$PWD}/code-review"
    ;;
  "")
    DEST="$PWD/.claude/skills/code-review"
    ;;
  *)
    case "$1" in
      */.claude/skills/code-review|*/skills/code-review) DEST="$1" ;;
      *) DEST="$1/.claude/skills/code-review" ;;
    esac
    ;;
esac

if [ "$MODE" != "package" ]; then
  case "$DEST" in
    "$SRC"/*)
      echo "Refusing to install into the skill repository itself: $DEST" >&2
      echo "Run this from your project directory, or use --personal / --package." >&2
      exit 1
      ;;
  esac
fi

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
if [ "$MODE" = "package" ]; then
  echo "Move it into your project:"
  echo "  mkdir -p /path/to/your-project/.claude/skills"
  echo "  mv \"$DEST\" /path/to/your-project/.claude/skills/code-review"
else
  echo "Validate: python3 \"$DEST/scripts/pipeline.py\" --check"
  echo "Then in Claude Code ask: \"review this PR\" or \"review my staged changes\""
fi
