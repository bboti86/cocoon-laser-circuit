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

PROFILE="$PROJECT_ROOT/device_profile.json"
read_profile() {
  "$PROJECT_ROOT/.venv/bin/python" -c "import json,sys; d=json.load(open('$PROFILE')); print(eval(sys.argv[1]) or '')" "$1"
}

ADB_TARGET="${THOR_ADB_TARGET:-$(read_profile 'd.get("adb_target")')}"
TOP_DISPLAY_ID="${TOP_DISPLAY_ID:-$(read_profile 'd["top_display"].get("id")')}"
BOTTOM_DISPLAY_ID="${BOTTOM_DISPLAY_ID:-$(read_profile 'd["bottom_display"].get("id")')}"
COCOON_PKG="${COCOON_PKG:-$(read_profile 'd.get("cocoon_package")')}"
COCOON_THEMES_DIR="${COCOON_THEMES_DIR:-$(read_profile 'd.get("cocoon_themes_dir")')}"

check_adb() {
  if ! command -v adb >/dev/null 2>&1; then
    echo "ERROR: adb is not installed." >&2
    exit 1
  fi
  if [[ -z "$ADB_TARGET" ]]; then
    echo "ERROR: THOR_ADB_TARGET is not set. Run scripts/discover_device.sh first." >&2
    exit 1
  fi
  local state
  state="$(adb -s "$ADB_TARGET" get-state 2>/dev/null || echo "disconnected")"
  if [[ "$state" != "device" ]]; then
    echo "ERROR: ADB disconnected from $ADB_TARGET (state=$state). Please re-pair/reconnect and retry." >&2
    exit 1
  fi
}

check_adb
if [[ -z "$COCOON_THEMES_DIR" || -z "$COCOON_PKG" ]]; then
  echo "ERROR: Missing COCOON_THEMES_DIR or COCOON_PKG. Run scripts/discover_device.sh first." >&2
  exit 1
fi

ADB=(adb -s "$ADB_TARGET")
TS="$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$PROJECT_ROOT/qa_captures"

# Non-destructive push: only pushes laser-circuit-oled and laser-circuit-light
for variant in laser-circuit-oled laser-circuit-light; do
  check_adb
  echo "[push] $PROJECT_ROOT/build/$variant -> $COCOON_THEMES_DIR/$variant"
  "${ADB[@]}" shell "mkdir -p '$COCOON_THEMES_DIR/$variant'"
  "${ADB[@]}" push "$PROJECT_ROOT/build/$variant/." "$COCOON_THEMES_DIR/$variant/"
done

capture_variant() {
  local variant="$1"
  check_adb
  echo "[relaunch] Force-stopping and relaunching $COCOON_PKG..."
  "${ADB[@]}" shell am force-stop "$COCOON_PKG"
  "${ADB[@]}" shell monkey -p "$COCOON_PKG" -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1
  sleep 4
  check_adb
  if [[ -n "$TOP_DISPLAY_ID" ]]; then
    echo "[screencap] Top display ($TOP_DISPLAY_ID) -> qa_captures/${variant}_${TS}_top.png"
    "${ADB[@]}" exec-out screencap -p -d "$TOP_DISPLAY_ID" > "$PROJECT_ROOT/qa_captures/${variant}_${TS}_top.png"
  else
    echo "[screencap] Default display -> qa_captures/${variant}_${TS}_top.png"
    "${ADB[@]}" exec-out screencap -p > "$PROJECT_ROOT/qa_captures/${variant}_${TS}_top.png"
  fi
  if [[ -n "$BOTTOM_DISPLAY_ID" ]]; then
    echo "[screencap] Bottom display ($BOTTOM_DISPLAY_ID) -> qa_captures/${variant}_${TS}_bottom.png"
    "${ADB[@]}" exec-out screencap -p -d "$BOTTOM_DISPLAY_ID" > "$PROJECT_ROOT/qa_captures/${variant}_${TS}_bottom.png"
  fi
}

echo
echo "=== Capture 1: Select 'Laser Circuit OLED' in Cocoon's theme picker ==="
read -r -p "Press ENTER once Laser Circuit OLED is active on the Thor... "
capture_variant "laser-circuit-oled"

echo
echo "=== Capture 2: Switch to 'Laser Circuit Light' in Cocoon's theme picker ==="
read -r -p "Press ENTER once Laser Circuit Light is active on the Thor... "
capture_variant "laser-circuit-light"

"$PROJECT_ROOT/.venv/bin/python" "$PROJECT_ROOT/scripts/build_qa_sheet.py"
echo "[done] Captured both variants and rebuilt qa_captures/index.html"
