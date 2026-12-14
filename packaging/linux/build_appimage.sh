#!/usr/bin/env bash
# Build the ursoDATA desktop app for Linux as a single AppImage: dist/ursoDATA-<version>-<arch>.AppImage
#
#   conda activate ursodata
#   bash packaging/linux/build_appimage.sh
#
# Needs internet once to download appimagetool. Build on the oldest Linux you want to support (glibc is not bundled).
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"; PY="${PYTHON:-python}"; ARCH=$(uname -m)
VER=$("$PY" -c "import re;print(re.search(r'^version\s*=\s*\"([^\"]+)\"', open('pyproject.toml').read(), re.M).group(1))")
step(){ printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
if [ -z "${SKIP_PIP:-}" ]; then
  step "Installing build tools"
  "$PY" -m pip install -q --upgrade "pyinstaller>=6" "PySide6>=6.6" scanpy leidenalg igraph
  "$PY" -m pip install -q -e "$ROOT"
fi
step "Building ursoDATA (PyInstaller)"
rm -rf "$ROOT/build/app" "$ROOT/dist/app"
"$PY" "$ROOT/packaging/pyinstaller_build.py"
step "Making the AppImage"
APPDIR="$ROOT/build/ursoDATA.AppDir"; rm -rf "$APPDIR"; mkdir -p "$APPDIR/usr/bin"
cp -a "$ROOT/dist/app/ursoDATA/." "$APPDIR/usr/bin/"
cp "$ROOT/packaging/linux/ursoDATA.png" "$APPDIR/ursodata.png"
cat > "$APPDIR/ursodata.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=ursoDATA
Comment=FASTQ / pipeline output to Seurat v5 .rds and AnnData .h5ad
Exec=ursoDATA
Icon=ursodata
Categories=Science;Biology;
Terminal=false
DESK
cat > "$APPDIR/AppRun" <<'RUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/ursoDATA" "$@"
RUN
chmod +x "$APPDIR/AppRun"
TOOL="$ROOT/build/appimagetool-$ARCH.AppImage"
if [ ! -x "$TOOL" ]; then
  curl -fsSL -o "$TOOL" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-$ARCH.AppImage"; chmod +x "$TOOL"
fi
OUT="$ROOT/dist/ursoDATA-$VER-$ARCH.AppImage"
ARCH=$ARCH "$TOOL" --appimage-extract-and-run "$APPDIR" "$OUT"
step "Done: $OUT"
