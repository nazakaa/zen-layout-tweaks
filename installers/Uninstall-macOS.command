#!/bin/sh
set -u
SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
/usr/bin/osascript -l JavaScript "$SCRIPT_DIR/scripts/install-macos.js" --source "$SCRIPT_DIR" --uninstall "$@"
STATUS=$?
if [ -t 0 ] && [ -z "${ZEN_LAYOUT_NO_PAUSE:-}" ]; then
  printf "\nPress Return to close..."
  read -r _
fi
exit "$STATUS"
