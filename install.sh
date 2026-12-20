#!/bin/bash
# Installs iPad Side Screen as a background service on this Mac.
# Usage: ./install.sh [--extras]   (--extras adds Homebrew tools for iPhone/iPad battery, monitor brightness and sound output)
set -euo pipefail
cd "$(dirname "$0")"
APP_DIR="$(pwd)"
LABEL="io.github.ipad-side-screen"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
PY=/usr/bin/python3

[ "$(uname)" = "Darwin" ] || { echo "This installer is for macOS."; exit 1; }
if ! "$PY" -c 'import sys; sys.exit(sys.version_info < (3, 9))' 2>/dev/null; then
  echo "Python 3 is missing. Run: xcode-select --install   then run this again."
  exit 1
fi

mkdir -p data/feeds
chmod 700 data
if [ ! -f config.json ]; then
  cp config.example.json config.json
  echo "Created config.json. Edit it to add your vault, HomeKit and deck keys."
fi

if [ "${1:-}" = "--extras" ]; then
  BREW="$(command -v brew || true)"
  [ -z "$BREW" ] && [ -x /opt/homebrew/bin/brew ] && BREW=/opt/homebrew/bin/brew
  [ -z "$BREW" ] && [ -x /usr/local/bin/brew ] && BREW=/usr/local/bin/brew
  if [ -n "$BREW" ]; then
    "$BREW" install libimobiledevice m1ddc switchaudio-osx || echo "Some extras didn't install. The screen works without them."
  else
    echo "Homebrew isn't installed, so the extras were skipped. Get it from https://brew.sh, then run ./install.sh --extras"
  fi
fi

mkdir -p "$HOME/Library/LaunchAgents"
cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array><string>$PY</string><string>-m</string><string>sidescreen</string><string>serve</string></array>
  <key>WorkingDirectory</key><string>$APP_DIR</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin</string>
    <key>PYTHONUNBUFFERED</key><string>1</string>
  </dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>5</integer>
  <key>StandardOutPath</key><string>$APP_DIR/data/server.log</string>
  <key>StandardErrorPath</key><string>$APP_DIR/data/server.log</string>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 2

echo
"$PY" -m sidescreen pair
echo
echo "macOS may now ask whether python3 can control System Events, Spotify or Reminders, or read some folders. Click Allow."
echo "Logs: $APP_DIR/data/server.log"
