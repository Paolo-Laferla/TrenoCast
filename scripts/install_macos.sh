#!/usr/bin/env bash
# Install (or update) the TrenoCast collector as a macOS LaunchAgent that polls every 5 minutes.
# Usage: ./scripts/install_macos.sh          (run from anywhere inside the repo)
#
# The code can live anywhere, including ~/Documents. The *running copy* lives in
# ~/Library/Application Support/TrenoCast, because macOS privacy protection blocks
# background jobs from reading ~/Documents, ~/Desktop and ~/Downloads:
#   venv/  a Python environment with a copy of the code installed
#   data/  the SQLite database
#   logs/  collector.log
# After changing the code, run this script again to update the running copy.
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
RUNTIME="$HOME/Library/Application Support/TrenoCast"
LABEL="com.trenocast.collector"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
INTERVAL="${TRENOCAST_INTERVAL:-300}"
PYTHON="${PYTHON:-python3}"

mkdir -p "$RUNTIME/data" "$RUNTIME/logs"
if [ ! -x "$RUNTIME/venv/bin/python" ]; then
  "$PYTHON" -m venv "$RUNTIME/venv"
fi
"$RUNTIME/venv/bin/pip" install --quiet --upgrade pip
# A regular (not editable) install copies the code into the venv, so the background
# job never needs to read the repo folder.
"$RUNTIME/venv/bin/pip" install --quiet --force-reinstall --no-deps "$REPO"

# One-time move of data collected by older versions, which kept it inside the repo.
if [ -f "$REPO/data/trenocast.sqlite" ] && [ ! -f "$RUNTIME/data/trenocast.sqlite" ]; then
  cp -p "$REPO/data/trenocast.sqlite" "$RUNTIME/data/trenocast.sqlite"
  echo "Copied existing database to $RUNTIME/data (the original in the repo is kept)."
fi

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$RUNTIME/venv/bin/python</string>
    <string>-m</string><string>trenocast</string>
    <string>--db</string><string>$RUNTIME/data/trenocast.sqlite</string>
    <string>collect</string>
  </array>
  <key>WorkingDirectory</key><string>$RUNTIME</string>
  <key>StartInterval</key><integer>$INTERVAL</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$RUNTIME/logs/collector.log</string>
  <key>StandardErrorPath</key><string>$RUNTIME/logs/collector.log</string>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. The collector runs every $INTERVAL seconds from: $RUNTIME"
echo "Logs:  tail -f \"$RUNTIME/logs/collector.log\""
echo "Stats: \"$RUNTIME/venv/bin/python\" -m trenocast stats"
