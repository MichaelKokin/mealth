#!/bin/bash
# Builds heart_rate_receiver.swift into a small background app and keeps it running with launchd.
#
#   scripts/pulse/install_pulse_receiver.sh /path/to/project [name-filter]
#   scripts/pulse/install_pulse_receiver.sh --uninstall
#
# name-filter: part of the sensor's Bluetooth name ("WHOOP", "Polar H10"); empty takes the first broadcast found.
# On the first start macOS asks once whether "MEALTH Pulse" may use Bluetooth; only the person can answer.
# Every rebuild changes the ad-hoc signature, so macOS asks again.
set -euo pipefail
LABEL="local.mealth.pulse"
BUNDLE="$HOME/Library/Application Support/MEALTH/MEALTH Pulse.app"
AGENT="$HOME/Library/LaunchAgents/$LABEL.plist"

if [ "${1:-}" = "--uninstall" ]; then
  launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
  rm -f "$AGENT"
  rm -rf "$BUNDLE"
  echo "Removed $LABEL"
  exit 0
fi

PROJECT="$(cd "${1:?usage: install_pulse_receiver.sh /path/to/project [name-filter]}" && pwd)"
FILTER="${2:-}"
SOURCE_DIR="$(cd "$(dirname "$0")" && pwd)"
mkdir -p "$PROJECT/data/logs"
chmod 700 "$PROJECT/data"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT

xcrun swiftc -O -framework CoreBluetooth -lsqlite3 "$SOURCE_DIR/heart_rate_receiver.swift" -o "$BUILD/mealth-pulse"
"$BUILD/mealth-pulse" --selftest
mkdir -p "$BUILD/MEALTH Pulse.app/Contents/MacOS"
mv "$BUILD/mealth-pulse" "$BUILD/MEALTH Pulse.app/Contents/MacOS/"
cat > "$BUILD/MEALTH Pulse.app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>CFBundleIdentifier</key><string>local.mealth.pulse</string>
	<key>CFBundleName</key><string>MEALTH Pulse</string>
	<key>CFBundleDisplayName</key><string>MEALTH Pulse</string>
	<key>CFBundleExecutable</key><string>mealth-pulse</string>
	<key>CFBundlePackageType</key><string>APPL</string>
	<key>CFBundleVersion</key><string>1</string>
	<key>CFBundleShortVersionString</key><string>1.0</string>
	<key>LSBackgroundOnly</key><true/>
	<key>LSMinimumSystemVersion</key><string>13.0</string>
	<key>NSBluetoothAlwaysUsageDescription</key>
	<string>MEALTH receives the heart rate your sensor broadcasts and keeps it only on this Mac.</string>
</dict>
</plist>
PLIST
codesign --force --sign - --identifier "$LABEL" "$BUILD/MEALTH Pulse.app" >/dev/null

launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
mkdir -p "$(dirname "$BUNDLE")"
rm -rf "$BUNDLE"
mv "$BUILD/MEALTH Pulse.app" "$BUNDLE"

mkdir -p "$(dirname "$AGENT")"
# plistlib escapes the paths, so a folder name with & or < cannot break the plist.
/usr/bin/python3 - "$AGENT" "$LABEL" "$BUNDLE/Contents/MacOS/mealth-pulse" "$PROJECT" "$FILTER" <<'PY'
import plistlib, sys
agent, label, binary, project, name_filter = sys.argv[1:]
arguments = [binary, project + "/data/pulse.sqlite3"] + ([name_filter] if name_filter else [])
with open(agent, "wb") as out:
    plistlib.dump({"Label": label, "ProgramArguments": arguments, "RunAtLoad": True, "KeepAlive": True,
                   "ThrottleInterval": 10, "ProcessType": "Interactive",
                   "StandardErrorPath": project + "/data/logs/pulse.log", "Umask": 63}, out)
PY
plutil -lint "$AGENT" >/dev/null
launchctl bootstrap "gui/$(id -u)" "$AGENT"
echo "Installed $LABEL; log: $PROJECT/data/logs/pulse.log"
