#!/usr/bin/env bash
# ==============================================================================
# Build architecture-independent .deb package (t550stream_<ver>_all.deb)
# Supports both FPT Play Box T550 (ARM64) and Intel N100 (x86_64) Debian/Ubuntu.
# Requires: dpkg-deb
# ==============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(tr -d ' \t\r\n' < "${REPO_DIR}/VERSION")"
PKG_NAME="t550stream"
ARCH="all"
DIST_DIR="${REPO_DIR}/dist"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "dpkg-deb not found. Run this script on Debian/Ubuntu or GitHub Actions." >&2
  exit 1
fi

mkdir -p "$DIST_DIR"
PKG_ROOT="${WORK_DIR}/${PKG_NAME}_${VERSION}_${ARCH}"
APP_SRC="${PKG_ROOT}/opt/t550stream-src"

mkdir -p "${PKG_ROOT}/DEBIAN" "${APP_SRC}/app/static" "${APP_SRC}/scripts" "${PKG_ROOT}/usr/local/bin"

install -m 755 "${REPO_DIR}/install.sh" "${APP_SRC}/install.sh"
install -m 644 "${REPO_DIR}/VERSION" "${APP_SRC}/VERSION"
install -m 644 "${REPO_DIR}/requirements.txt" "${APP_SRC}/requirements.txt"
install -m 644 "${REPO_DIR}/README.md" "${APP_SRC}/README.md"
install -m 644 "${REPO_DIR}/DISCLAIMER.md" "${APP_SRC}/DISCLAIMER.md"
install -m 644 "${REPO_DIR}/LICENSE" "${APP_SRC}/LICENSE"
install -m 755 "${REPO_DIR}/app/"*.py "${APP_SRC}/app/"
install -m 644 "${REPO_DIR}/app/static/"* "${APP_SRC}/app/static/"
install -m 755 "${REPO_DIR}/scripts/"* "${APP_SRC}/scripts/"

cat > "${PKG_ROOT}/DEBIAN/control" << CONTROL
Package: ${PKG_NAME}
Version: ${VERSION}
Section: sound
Priority: optional
Architecture: ${ARCH}
Maintainer: T550Stream Contributors <noreply@github.com>
Homepage: https://github.com/letulong/T550Stream
Depends: mpd, mpc, python3, python3-venv, python3-pip, alsa-utils, exfatprogs | exfat-fuse, ntfs-3g, avahi-daemon
Description: T550Stream Web Audio Portal & Transport for FPT T550 & Intel N100
 Self-hosted web audio portal and MPD/ALSA/USB-DAC manager with read-only USB
 music auto-mount, Vietnamese diacritic-insensitive search, .cue/.iso parsing,
 multi-user playback, and optional streaming links. Software audio labels such
 as Bit-Perfect or Hi-Res reflect configuration names only (not lab-certified).
CONTROL

cat > "${PKG_ROOT}/DEBIAN/postinst" << 'POSTINST'
#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  configure)
    echo "[t550stream] Dang thiet lap dich vu he thong va Python venv..."
    bash /opt/t550stream-src/install.sh --non-interactive --keep-existing-admin
    echo ""
    echo "[t550stream] Goi y: Doi mat khau Admin bat ky luc nao bang lenh:"
    echo "  sudo t550stream-passwd admin MatKhauMoiCuaBan"
    ;;
esac
exit 0
POSTINST
chmod 0755 "${PKG_ROOT}/DEBIAN/postinst"

cat > "${PKG_ROOT}/DEBIAN/prerm" << 'PRERM'
#!/usr/bin/env bash
set -euo pipefail

case "${1:-}" in
  remove|purge)
    if [ -x /opt/t550stream-src/scripts/uninstall.sh ]; then
      bash /opt/t550stream-src/scripts/uninstall.sh || true
    fi
    ;;
esac
exit 0
PRERM
chmod 0755 "${PKG_ROOT}/DEBIAN/prerm"

OUT_DEB="${DIST_DIR}/${PKG_NAME}_${VERSION}_${ARCH}.deb"
dpkg-deb --root-owner-group --build "$PKG_ROOT" "$OUT_DEB"
cp -f "$OUT_DEB" "${DIST_DIR}/${PKG_NAME}_latest_${ARCH}.deb"
echo "Built DEB package: ${OUT_DEB}"
