#!/usr/bin/env bash
# Build an AppImage for Steam Cheat Engine Launcher.
#
# Stdlib-only Python + Tkinter app, so there are no dependencies to pin:
# PyInstaller (onedir) bundles the interpreter and Tk, then appimagetool
# packs the result. See README.md for build and runtime requirements.
#
# Prereqs (on the build host):
#   - python3 (3.12+) with venv and Tkinter
#   - appimagetool on PATH (or APPIMAGETOOL=/absolute/path/to/AppRun)
#
# Usage:
#   ./build-appimage.sh            # build for the current host
#   ./build-appimage.sh aarch64    # explicit assertion of host architecture
#
# Output: steam-cheat-engine_<version>_<arch>.AppImage in the repo root.

set -euo pipefail

# --- configuration -------------------------------------------------------
APP=steam-cheat-engine            # binary name, .desktop base, AppImage base
SRC=steam-cheat-engine.py         # entry point
ICON_SRC=assets/steam-cheat-engine.png
ICON_NAME=steam-cheat-engine      # AppDir icon file and desktop Icon= value
APP_NAME="Steam Cheat Engine Launcher"
APP_COMMENT="Launch an existing Cheat Engine into a running Steam Proton game"
APP_CATEGORIES="Game;Utility;"
TOOL="${APPIMAGETOOL:-appimagetool}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

usage() { printf 'Usage: %s [x86_64|aarch64]\n' "${0##*/}"; }
if [[ ${1:-} == --help || ${1:-} == -h ]]; then usage; exit 0; fi
if (( $# > 1 )); then usage >&2; exit 2; fi
HOST_ARCH=$(uname -m)
ARCH=${1:-$HOST_ARCH}
if [[ $ARCH == arm64 ]]; then ARCH=aarch64; fi
if [[ $ARCH != "$HOST_ARCH" || ( $ARCH != x86_64 && $ARCH != aarch64 ) ]]; then
  printf 'ERROR: cannot build %s on %s; use a native x86_64 or aarch64 host.\n' "$ARCH" "$HOST_ARCH" >&2
  exit 2
fi
VERSION="${VERSION:-$(git describe --tags --always --dirty 2>/dev/null || printf dev)}"
if [[ ! $VERSION =~ ^[A-Za-z0-9][A-Za-z0-9._+-]*$ ]]; then
  printf 'ERROR: VERSION must be safe to use in a filename.\n' >&2
  exit 2
fi
command -v "$TOOL" >/dev/null || { echo "ERROR: set APPIMAGETOOL or install appimagetool (see README.md)." >&2; exit 1; }
python3 -c 'import sys, tkinter, venv; sys.exit(sys.version_info < (3, 12))' || {
  echo "ERROR: Python 3.12+ with Tkinter and venv is required." >&2; exit 1;
}
[ -f "$SRC" ]      || { echo "ERROR: missing $SRC" >&2; exit 1; }
[ -f "$ICON_SRC" ] || { echo "ERROR: missing $ICON_SRC" >&2; exit 1; }
echo "Building $APP $VERSION for $ARCH"

WORK=$(mktemp -d "$ROOT/.appimage-build.XXXXXXXX")
trap 'rm -rf -- "$WORK"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
OUTPUT="${APP}_${VERSION}_${ARCH}.AppImage"

# --- 1. PyInstaller onedir bundle ---------------------------------------
python3 -m venv "$WORK/venv"
"$WORK/venv/bin/python" -m pip install --quiet 'pyinstaller==6.22.3'

"$WORK/venv/bin/pyinstaller" --noconfirm \
  --specpath "$WORK" --distpath "$WORK/dist" --workpath "$WORK/build" \
  --name "$APP" \
  --windowed \
  --onedir \
  --add-data "$ROOT/$ICON_SRC:assets" \
  "$ROOT/$SRC"

# --- 2. Assemble the AppDir ----------------------------------------------
APPDIR_BUILD="$WORK/AppDir"
mv -- "$WORK/dist/$APP" "$APPDIR_BUILD"
cp "$ICON_SRC" "$APPDIR_BUILD/$ICON_NAME.png"

cat > "$APPDIR_BUILD/AppRun" <<'APPRUN'
#!/bin/sh
if [ "$#" -eq 0 ]; then set -- --gui; fi
exec "$(dirname "$0")/steam-cheat-engine" "$@"
APPRUN
chmod +x "$APPDIR_BUILD/AppRun"

cat > "$APPDIR_BUILD/$APP.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=$APP_COMMENT
Exec=$APP --gui
Icon=$ICON_NAME
Terminal=false
Categories=$APP_CATEGORIES
DESKTOP

# --- 3. Build the AppImage (arch is auto-detected from the AppDir) --------
# Passing DESTINATION sets the output filename so it carries our version tag.
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$TOOL" -n --mksquashfs-opt -no-xattrs \
  "$APPDIR_BUILD" "$WORK/$OUTPUT"
test -x "$WORK/$OUTPUT"
mv -f -- "$WORK/$OUTPUT" "$ROOT/$OUTPUT"

echo "Built: $ROOT/$OUTPUT"
