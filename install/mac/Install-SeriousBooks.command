#!/bin/bash
# SeriousBooks Toolkit: double-click installer for macOS.
# It runs the regular installer (install.sh), which sets up the toolkit in ~/seriousbooks
# and adds "SeriousBooks Toolkit" to the Applications folder in your home folder (~/Applications).
# Safe to run again later: that is also how you update.

INSTALL_URL="https://raw.githubusercontent.com/SeriousYes/seriousbooks-toolkit/master/install/mac-linux/install.sh"
HERE="$(cd -- "$(dirname -- "$0")" && pwd)"

finish() {
  printf '\n'
  read -r -n 1 -s -p "  Press any key to close this window." || true
  printf '\n'
  exit "$1"
}

clear 2>/dev/null || true
if [ -f "$HERE/install.sh" ]; then
  SCRIPT="$HERE/install.sh"
elif [ -f "$HERE/../mac-linux/install.sh" ]; then
  SCRIPT="$HERE/../mac-linux/install.sh"
else
  TMP="$(mktemp -d)"
  printf '\n  Downloading the SeriousBooks installer...\n'
  if ! curl -fsSL "$INSTALL_URL" -o "$TMP/install.sh"; then
    printf '\n  Could not download the installer. Check your internet connection and try again.\n'
    finish 1
  fi
  SCRIPT="$TMP/install.sh"
fi

if bash "$SCRIPT"; then
  APP="$HOME/Applications/SeriousBooks Toolkit.app"
  if [ -d "$APP" ]; then
    printf '  Opening SeriousBooks Toolkit...\n'
    open "$APP" || true
  fi
  finish 0
fi
finish 1
