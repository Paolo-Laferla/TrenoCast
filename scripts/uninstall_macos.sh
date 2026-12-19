#!/usr/bin/env bash
# Stop and remove the TrenoCast LaunchAgent. Collected data in ~/Library/Application Support/TrenoCast is kept.
set -euo pipefail
LABEL="com.trenocast.collector"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "Collector stopped and removed. Data in ~/Library/Application Support/TrenoCast was kept."
