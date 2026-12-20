#!/bin/bash
# Stops the side screen and removes its background service. Your config and data stay in this folder.
LABEL="io.github.ipad-side-screen"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/$LABEL.plist"
echo "Stopped and removed the background service. Delete this folder to remove everything."
