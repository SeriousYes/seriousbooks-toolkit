#!/usr/bin/env bash
# SeriousBooks Toolkit installer for macOS and Linux.
# Safe to run more than once. You do not need Git.
set -euo pipefail

ZIP_URL="https://github.com/SeriousYes/seriousbooks-toolkit/archive/refs/heads/master.zip"
HOME_DIR="${SERIOUSBOOKS_HOME:-$HOME/seriousbooks}"

say()  { printf '  %s\n' "$*"; }
step() { printf '\n  > %s\n' "$*"; }
die()  { printf '\n  Something went wrong: %s\n' "$*" >&2; printf '  You can run this installer again at any time.\n' >&2; exit 1; }

printf '\n  SeriousBooks Toolkit installer\n'
printf '  -------------------------------\n'
printf '  This sets up the toolkit on this computer.\n'

find_python() {
  local c
  for c in python3 python3.13 python3.12 python3.11 python3.10 python; do
    if command -v "$c" >/dev/null 2>&1; then
      if "$c" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
        command -v "$c"
        return 0
      fi
    fi
  done
  return 1
}

step "Checking for Python..."
if ! PY="$(find_python)"; then
  say "Python 3.10 or newer was not found."
  say "Please install it, then run this installer again:"
  if [ "$(uname -s)" = "Darwin" ]; then
    say "  - Mac: https://www.python.org/downloads/  or  brew install python"
  else
    say "  - Linux: use your package manager, e.g.  sudo apt install python3 python3-venv python3-pip"
  fi
  exit 1
fi
PYVER="$("$PY" -c 'import sys; print("%d.%d.%d" % sys.version_info[:3])')"
say "Found Python $PYVER  ($PY)"

mkdir -p "$HOME_DIR"
VENV="$HOME_DIR/.venv"
VENV_PY="$VENV/bin/python"

# pip cannot replace binaries in .venv while the GUI is running.
CLOSED_GUI=0
stop_toolkit_processes() {
  local venv="$1"
  local venv_abs
  [ -d "$venv" ] || return 0
  venv_abs="$(cd -- "$venv" && pwd)"
  if pgrep -f "$venv_abs" >/dev/null 2>&1; then
    step "Closing SeriousBooks Toolkit so it can update..."
    CLOSED_GUI=1
    pkill -f "$venv_abs" 2>/dev/null || true
    sleep 2
    # A second pass in case a process was slow to exit.
    pkill -f "$venv_abs" 2>/dev/null || true
    sleep 1
  fi
}
stop_toolkit_processes "$VENV"

if [ -x "$VENV_PY" ]; then
  if ! "$VENV_PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    say "The existing toolkit program folder looks broken. Recreating it..."
    rm -rf "$VENV"
  fi
fi

if [ ! -x "$VENV_PY" ]; then
  step "Setting up the toolkit in $HOME_DIR"
  "$PY" -m venv "$VENV" || die "Could not set up the toolkit folder."
fi

step "Installing the toolkit (this may take a minute)..."
"$VENV_PY" -m pip install --upgrade pip >/dev/null
"$VENV_PY" -m pip install --upgrade "$ZIP_URL" || die "Could not download and install the toolkit. If SeriousBooks Toolkit is open, close it and run the installer again. Otherwise check your internet connection and try again."
say "The toolkit is installed."

SB="$VENV/bin/seriousbooks"
step "Creating your shared master folder (author info, copyright, and so on)..."
MASTER="$HOME_DIR/_master"
if ! "$SB" master init >/dev/null 2>&1; then
  # Older toolkit: master init needs a path.
  "$SB" master init "$MASTER" >/dev/null 2>&1 || mkdir -p "$MASTER"
fi
if [ -d "$MASTER" ]; then
  say "Ready: $MASTER"
else
  say "The shared master folder is ready."
fi

ICON_PNG="$HOME_DIR/seriousbooks.png"
SCRIPT_DIR="$(cd -- "$(dirname -- "$0")" && pwd)"
if [ -f "$SCRIPT_DIR/seriousbooks.png" ]; then
  cp "$SCRIPT_DIR/seriousbooks.png" "$ICON_PNG"
else
  "$VENV_PY" -c 'from seriousbooks_toolkit.app_icon import write_png; import sys; write_png(sys.argv[1])' "$ICON_PNG" 2>/dev/null || true
fi

# Keep a copy so the user can re-run update later.
cp "$0" "$HOME_DIR/install.sh" 2>/dev/null || true
chmod +x "$HOME_DIR/install.sh" 2>/dev/null || true

GUI="$VENV/bin/seriousbooks-gui"
if [ ! -x "$GUI" ]; then
  GUI="$SB"
  GUI_ARGS="gui"
else
  GUI_ARGS=""
fi

step "Adding a launcher..."
UNAME="$(uname -s)"
if [ "$UNAME" = "Darwin" ]; then
  APP_DIR="$HOME/Applications/SeriousBooks Toolkit.app/Contents"
  mkdir -p "$APP_DIR/MacOS" "$APP_DIR/Resources"
  if [ -f "$ICON_PNG" ]; then
    cp "$ICON_PNG" "$APP_DIR/Resources/AppIcon.png"
  fi
  cat > "$APP_DIR/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>SeriousBooks Toolkit</string>
  <key>CFBundleDisplayName</key><string>SeriousBooks Toolkit</string>
  <key>CFBundleIdentifier</key><string>com.seriousyes.seriousbooks-toolkit</string>
  <key>CFBundleVersion</key><string>1</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleExecutable</key><string>SeriousBooks</string>
  <key>CFBundleIconFile</key><string>AppIcon</string>
</dict>
</plist>
PLIST
  cat > "$APP_DIR/MacOS/SeriousBooks" <<APP
#!/bin/bash
cd "$HOME_DIR"
if [ -x "$VENV/bin/seriousbooks-gui" ]; then
  exec "$VENV/bin/seriousbooks-gui"
fi
exec "$SB" gui
APP
  chmod +x "$APP_DIR/MacOS/SeriousBooks"
  DESK="$HOME/Desktop/SeriousBooks Toolkit.command"
  cat > "$DESK" <<CMD
#!/bin/bash
open "$HOME/Applications/SeriousBooks Toolkit.app"
CMD
  chmod +x "$DESK"
  UPD="$HOME/Applications/Update SeriousBooks Toolkit.command"
  cat > "$UPD" <<CMD
#!/bin/bash
bash "$HOME_DIR/install.sh"
read -r -n 1 -s -p "  Press any key to close this window."
CMD
  chmod +x "$UPD"
  say "Added: $HOME/Applications/SeriousBooks Toolkit.app"
  say "Added: $UPD"
  say "Added: $DESK"
else
  APPS="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
  mkdir -p "$APPS"
  DESKTOP_FILE="$APPS/seriousbooks-toolkit.desktop"
  EXEC_LINE="$GUI"
  if [ -n "$GUI_ARGS" ]; then
    EXEC_LINE="$GUI $GUI_ARGS"
  fi
  cat > "$DESKTOP_FILE" <<DESK
[Desktop Entry]
Name=SeriousBooks Toolkit
Comment=Write and build KDP-ready books
Exec=$EXEC_LINE
Path=$HOME_DIR
Icon=$ICON_PNG
Terminal=false
Type=Application
Categories=Office;Publishing;
StartupNotify=true
DESK
  chmod +x "$DESKTOP_FILE"
  if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APPS" >/dev/null 2>&1 || true
  fi
  if [ -d "$HOME/Desktop" ]; then
    cp "$DESKTOP_FILE" "$HOME/Desktop/seriousbooks-toolkit.desktop" 2>/dev/null || true
    chmod +x "$HOME/Desktop/seriousbooks-toolkit.desktop" 2>/dev/null || true
  fi
  say "Added: $DESKTOP_FILE"
fi

# Optional Java note; never fail the install.
step "Checking for Java (optional; used to double-check EPUBs)..."
if command -v java >/dev/null 2>&1; then
  say "Java is installed. You can use the optional EPUB checker."
else
  say "Java was not found. That is fine. If you later want the toolkit to"
  say "double-check EPUBs with epubcheck, install Java 11 or newer and you are done."
fi

printf '\n  All set!\n\n'
say "The toolkit is ready in:"
say "  $HOME_DIR"
say ""
say "Open the SeriousBooks Toolkit launcher to start it in your browser."
if [ -d "$MASTER" ]; then
  say ""
  say "Your shared master folder (author info, copyright, and so on) is:"
  say "  $MASTER"
fi
say ""
say "To update later, run this installer again."

if [ "${CLOSED_GUI:-0}" -eq 1 ]; then
  step "Opening SeriousBooks Toolkit..."
  if [ "${UNAME:-}" = "Darwin" ] && [ -d "$HOME/Applications/SeriousBooks Toolkit.app" ]; then
    open "$HOME/Applications/SeriousBooks Toolkit.app" || true
  elif [ -x "$VENV/bin/seriousbooks-gui" ]; then
    nohup "$VENV/bin/seriousbooks-gui" >/dev/null 2>&1 &
    disown 2>/dev/null || true
  elif [ -x "$SB" ]; then
    nohup "$SB" gui >/dev/null 2>&1 &
    disown 2>/dev/null || true
  fi
fi
printf '\n'
