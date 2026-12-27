#!/usr/bin/env bash
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="$PROJECT_ROOT/.env"
if [[ -f "$ENV_FILE" ]]; then
  set -a
  # shellcheck disable=SC1090
  source "$ENV_FILE"
  set +a
fi

BASELINE_THEME_HINT="${BASELINE_THEME_HINT:-cocoonix-theme-full-screen-04d9c0}"
ADB_TARGET="${THOR_ADB_TARGET:-}"

if ! command -v adb >/dev/null 2>&1; then
  echo "ERROR: adb is not installed. Run: sudo apt-get update && sudo apt-get install -y adb" >&2
  exit 1
fi

if [[ -n "$ADB_TARGET" ]]; then
  echo "[adb] Connecting to $ADB_TARGET..."
  adb connect "$ADB_TARGET" || true
  DEVICE_STATE="$(adb -s "$ADB_TARGET" get-state 2>/dev/null || echo "disconnected")"
  if [[ "$DEVICE_STATE" != "device" ]]; then
    echo "ERROR: AYN Thor ($ADB_TARGET) is not reachable (state=$DEVICE_STATE)." >&2
    echo "Re-enable Wireless debugging on your Thor, run 'adb pair <IP>:<PAIR_PORT>', then retry." >&2
    exit 1
  fi
  ADB=(adb -s "$ADB_TARGET")
else
  mapfile -t DEVICES < <(adb devices | awk 'NR>1 && $2=="device" {print $1}')
  if [[ "${#DEVICES[@]}" -eq 0 ]]; then
    echo "ERROR: No connected ADB device found. Set THOR_ADB_TARGET=<IP>:<PORT> or run adb connect." >&2
    exit 1
  elif [[ "${#DEVICES[@]}" -gt 1 ]]; then
    echo "ERROR: Multiple ADB devices found (${DEVICES[*]}). Set THOR_ADB_TARGET explicitly." >&2
    exit 1
  fi
  ADB_TARGET="${DEVICES[0]}"
  ADB=(adb -s "$ADB_TARGET")
fi

echo "[adb] Connected to $ADB_TARGET"

echo "[1/4] Capturing SurfaceFlinger display IDs..."
SF_IDS="$("${ADB[@]}" shell dumpsys SurfaceFlinger --display-id 2>/dev/null | tr -d '\r')"
echo "$SF_IDS"

echo "[2/4] Capturing display resolutions..."
DISPLAY_DUMP="$("${ADB[@]}" shell dumpsys display 2>/dev/null | tr -d '\r')"
WM_SIZE="$("${ADB[@]}" shell wm size 2>/dev/null | tr -d '\r' || true)"
echo "$WM_SIZE"

echo "[3/4] Finding Cocoon package and themes directory..."
COCOON_PKG="$("${ADB[@]}" shell pm list packages 2>/dev/null | tr -d '\r' | grep -i cocoon | head -n1 | sed 's/^package://')"
if [[ -z "$COCOON_PKG" ]]; then
  echo "WARNING: No package matching '*cocoon*' found." >&2
fi
echo "Cocoon package: ${COCOON_PKG:-<not found>}"

COCOON_THEMES_DIR=""
for candidate in \
  "/sdcard/Cocoon/themes" \
  "/sdcard/cocoon/themes" \
  "/sdcard/Android/data/${COCOON_PKG}/files/themes"; do
  if [[ -n "$candidate" ]] && "${ADB[@]}" shell "[ -d '$candidate' ]" 2>/dev/null; then
    COCOON_THEMES_DIR="$candidate"
    break
  fi
done
if [[ -z "$COCOON_THEMES_DIR" ]]; then
  COCOON_THEMES_DIR="$("${ADB[@]}" shell "find /sdcard -maxdepth 4 -type d -name themes 2>/dev/null | grep -i cocoon | head -n1" | tr -d '\r' || true)"
fi
echo "Cocoon themes dir: ${COCOON_THEMES_DIR:-<not found>}"

echo "[4/4] Pulling baseline theme (read-only) if present..."
if [[ -n "$COCOON_THEMES_DIR" ]]; then
  THEMES_LIST="$("${ADB[@]}" shell "ls -1 '$COCOON_THEMES_DIR'" 2>/dev/null | tr -d '\r' || true)"
  echo "Installed themes:"
  echo "$THEMES_LIST"
  BASELINE_DIR="$("${ADB[@]}" shell "ls -1d '$COCOON_THEMES_DIR'/*cocoonix* 2>/dev/null | head -n1" | tr -d '\r' || true)"
  if [[ -n "$BASELINE_DIR" ]]; then
    mkdir -p "$PROJECT_ROOT/baseline_theme"
    echo "[pull] Copying $BASELINE_DIR -> $PROJECT_ROOT/baseline_theme/ (read-only on device)"
    "${ADB[@]}" pull "$BASELINE_DIR/." "$PROJECT_ROOT/baseline_theme/"
  else
    echo "WARNING: Baseline matching '$BASELINE_THEME_HINT' not found in $COCOON_THEMES_DIR" >&2
  fi
fi

# Update device_profile.json via Python (keeps defaults if a field cannot be parsed)
"$PROJECT_ROOT/.venv/bin/python" - "$PROJECT_ROOT/device_profile.json" "$ADB_TARGET" "$COCOON_PKG" "$COCOON_THEMES_DIR" "$SF_IDS" "$DISPLAY_DUMP" "$PROJECT_ROOT/baseline_theme" <<'PY'
import json
import re
import sys
from pathlib import Path

profile_path = Path(sys.argv[1])
adb_target, pkg, themes_dir, sf_ids, disp_dump, baseline_dir = sys.argv[2:8]
profile = json.loads(profile_path.read_text(encoding="utf-8"))
profile["source"] = "adb_discovered"
profile["adb_target"] = adb_target or profile.get("adb_target")
profile["cocoon_package"] = pkg or profile.get("cocoon_package")
profile["cocoon_themes_dir"] = themes_dir or profile.get("cocoon_themes_dir")

ids = re.findall(r"Display\s+(\d+)", sf_ids)
if len(ids) >= 1:
    profile["top_display"]["id"] = ids[0]
if len(ids) >= 2:
    profile["bottom_display"]["id"] = ids[1]

# Best-effort parse unique WxH modes
sizes = [(int(w), int(h)) for w, h in re.findall(r"(\d{3,4})\s*x\s*(\d{3,4})", disp_dump)]
uniq = []
for s in sizes:
    if s not in uniq and 700 <= max(s) <= 4000 and 700 <= min(s) <= 2600:
        uniq.append(s)
for w, h in uniq:
    if max(w, h) == 1920 and min(w, h) == 1080:
        profile["top_display"]["width"], profile["top_display"]["height"] = 1920, 1080
    elif (w, h) in ((1240, 1080), (1080, 1240)):
        profile["bottom_display"]["width"], profile["bottom_display"]["height"] = 1240, 1080

bp_dir = Path(baseline_dir) / "smart_folders" / "by_platform"
if bp_dir.is_dir():
    found = sorted(p.name for p in bp_dir.iterdir() if p.is_dir())
    merged = list(profile.get("target_platforms", []))
    for name in found:
        if name not in merged:
            merged.append(name)
    profile["target_platforms"] = merged

profile_path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
print("[ok] Updated", profile_path)
print(json.dumps(profile, indent=2))
PY
