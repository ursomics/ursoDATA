#!/usr/bin/env bash
# Make the Linux .deb and .tar.gz from the PyInstaller build that build_appimage.sh leaves in dist/app/ursoDATA:
#   dist/ursoDATA-<version>-linux-<amd64|arm64>.deb   Debian / Ubuntu:  sudo apt install ./ursoDATA-<version>-linux-amd64.deb
#   dist/ursoDATA-<version>-linux-<arch>.tar.gz     any distro:       tar xzf ...; cd ursoDATA-...; ./install.sh
#
#   bash packaging/linux/build_appimage.sh      # first (builds dist/app/ursoDATA)
#   bash packaging/linux/build_deb_tar.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
ROOT="$PWD"; PY="${PYTHON:-python3}"; ARCH=$(uname -m)
VER=$("$PY" -c "import re;print(re.search(r'^version\s*=\s*\"([^\"]+)\"', open('pyproject.toml').read(), re.M).group(1))")
APPSRC="$ROOT/dist/app/ursoDATA"
step(){ printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
[ -x "$APPSRC/ursoDATA" ] || { echo "No $APPSRC/ursoDATA: run packaging/linux/build_appimage.sh first"; exit 1; }
case "$ARCH" in x86_64) DARCH=amd64;; aarch64) DARCH=arm64;; *) DARCH="$ARCH";; esac

desktop_file(){ # $1 = Exec command
cat <<DESK
[Desktop Entry]
Type=Application
Name=ursoDATA
Comment=FASTQ / pipeline output to Seurat v5 .rds and AnnData .h5ad
Exec=$1
Icon=ursodata
Categories=Science;Biology;
Terminal=false
StartupWMClass=ursoDATA
DESK
}

# ------------------------------------------------------------------ .deb
step "Making the .deb"
PKG="$ROOT/build/deb/ursodata"; rm -rf "$ROOT/build/deb"; mkdir -p "$PKG/DEBIAN" "$PKG/opt/ursodata" "$PKG/usr/bin" \
  "$PKG/usr/share/applications" "$PKG/usr/share/icons/hicolor/512x512/apps"
cp -a "$APPSRC/." "$PKG/opt/ursodata/"
ln -s /opt/ursodata/ursoDATA "$PKG/usr/bin/ursodata"
desktop_file /opt/ursodata/ursoDATA > "$PKG/usr/share/applications/ursodata.desktop"
cp "$ROOT/packaging/linux/ursoDATA.png" "$PKG/usr/share/icons/hicolor/512x512/apps/ursodata.png"
SIZE=$(du -sk "$PKG" | cut -f1)
cat > "$PKG/DEBIAN/control" <<CTRL
Package: ursodata
Version: $VER
Section: science
Priority: optional
Architecture: $DARCH
Installed-Size: $SIZE
Depends: libegl1, libgl1, libxkbcommon-x11-0, libxcb-cursor0, libxcb-icccm4, libxcb-keysyms1, libxcb-shape0, libfontconfig1, libdbus-1-3
Maintainer: Ursomics <noreply@github.com>
Homepage: https://github.com/ursomics/ursoDATA
Description: FASTQ or pipeline output to Seurat v5 .rds and AnnData .h5ad
 ursoDATA turns raw FASTQ files or existing pipeline output (Cell Ranger,
 STARsolo, kb, Alevin-fry, Space Ranger, Xenium, CosMx, bulk tables) into
 annotated Seurat v5 and AnnData objects, with a sample sheet editor.
CTRL
cat > "$PKG/DEBIAN/postinst" <<'POST'
#!/bin/sh
set -e
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q /usr/share/applications || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t /usr/share/icons/hicolor || true
POST
cp "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"; chmod 755 "$PKG/DEBIAN/postinst" "$PKG/DEBIAN/postrm"
DEB="$ROOT/dist/ursoDATA-${VER}-linux-${DARCH}.deb"
dpkg-deb --build --root-owner-group -Zxz "$PKG" "$DEB" >/dev/null
echo "$DEB"

# ------------------------------------------------------------------ .tar.gz
step "Making the .tar.gz"
NAME="ursoDATA-$VER-linux-$ARCH"; TD="$ROOT/build/tar/$NAME"; rm -rf "$ROOT/build/tar"; mkdir -p "$TD"
cp -a "$APPSRC/." "$TD/"
cp "$ROOT/packaging/linux/ursoDATA.png" "$TD/ursodata.png"
cat > "$TD/install.sh" <<'INST'
#!/bin/sh
# Installs ursoDATA for this user only (no sudo): ~/.local/opt/ursodata, a menu entry and the `ursodata` command.
#   ./install.sh            install or update
#   ./install.sh --remove   uninstall
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"
DEST="$HOME/.local/opt/ursodata"; BIN="$HOME/.local/bin"; APPS="$HOME/.local/share/applications"; ICONS="$HOME/.local/share/icons/hicolor/512x512/apps"
if [ "${1:-}" = "--remove" ]; then
  rm -rf "$DEST" "$BIN/ursodata" "$APPS/ursodata.desktop" "$ICONS/ursodata.png"; echo "ursoDATA removed."; exit 0
fi
mkdir -p "$DEST" "$BIN" "$APPS" "$ICONS"
rm -rf "$DEST"; mkdir -p "$DEST"
cp -a "$HERE/." "$DEST/"; rm -f "$DEST/install.sh"
ln -sf "$DEST/ursoDATA" "$BIN/ursodata"
cp "$HERE/ursodata.png" "$ICONS/ursodata.png"
cat > "$APPS/ursodata.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=ursoDATA
Comment=FASTQ / pipeline output to Seurat v5 .rds and AnnData .h5ad
Exec=$DEST/ursoDATA
Icon=ursodata
Categories=Science;Biology;
Terminal=false
StartupWMClass=ursoDATA
DESK
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$APPS" || true
echo "ursoDATA installed. Open it from your applications menu, or run: ursodata"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "(Add $BIN to your PATH to use the ursodata command.)";; esac
INST
chmod +x "$TD/install.sh"
TGZ="$ROOT/dist/$NAME.tar.gz"
tar -C "$ROOT/build/tar" -czf "$TGZ" "$NAME"
echo "$TGZ"
step "Done"
