#!/usr/bin/env bash
# Install the TrenoCast collector as a macOS LaunchAgent that polls every 5 minutes.
# Usage: ./scripts/install_macos.sh          (run from anywhere inside the repo)
set -euo pipefail

REPO="$(cd "$(dirname "$0")/.." && pwd)"
LABEL="com.trenocast.collector"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
INTERVAL="${TRENOCAST_INTERVAL:-300}"

cd "$REPO"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
.venv/bin/pip install --quiet --upgrade pip
.venv/bin/pip install --quiet -e .
mkdir -p data logs

cat > "$PLIST" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$REPO/.venv/bin/python</string>
    <string>-m</string><string>trenocast</string>
    <string>collect</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>StartInterval</key><integer>$INTERVAL</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$REPO/logs/collector.log</string>
  <key>StandardErrorPath</key><string>$REPO/logs/collector.log</string>
</dict>
</plist>
PLIST

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Installed. The collector runs every $INTERVAL seconds."
echo "Logs:  tail -f $REPO/logs/collector.log"
echo "Stats: $REPO/.venv/bin/python -m trenocast stats"
