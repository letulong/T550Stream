#!/usr/bin/env bash
# ==============================================================================
# T550Stream One-Line Bootstrap Installer
# Usage:
#   curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash
#   curl -fsSL https://raw.githubusercontent.com/letulong/T550Stream/main/bootstrap.sh | sudo bash -s -- --non-interactive
# ==============================================================================
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Vui long chay voi quyen root (sudo bash)." >&2
  exit 1
fi

REPO_SLUG="letulong/T550Stream"
RELEASE_URL="https://github.com/${REPO_SLUG}/releases/latest/download/T550Stream.tar.gz"
MAIN_TAR_URL="https://github.com/${REPO_SLUG}/archive/refs/heads/main.tar.gz"

TMP_DIR="$(mktemp -d /tmp/t550stream-install.XXXXXX)"
cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

if ! command -v curl >/dev/null 2>&1 || ! command -v tar >/dev/null 2>&1; then
  echo "[Bootstrap] Dang cai dat curl, tar & ca-certificates..."
  export DEBIAN_FRONTEND=noninteractive
  apt-get update -qq
  apt-get install -y -qq curl tar ca-certificates
fi

ARCHIVE_PATH="${TMP_DIR}/t550stream.tar.gz"
echo "[Bootstrap] Dang tai goi cai dat T550Stream tu GitHub Releases..."
if ! curl -fsSL --retry 3 --connect-timeout 15 "$RELEASE_URL" -o "$ARCHIVE_PATH" 2>/dev/null || [ ! -s "$ARCHIVE_PATH" ]; then
  echo "[Bootstrap] Chua co goi Release tai URL mac dinh, dang tai ma nguon nhanh main..."
  curl -fsSL --retry 3 --connect-timeout 15 "$MAIN_TAR_URL" -o "$ARCHIVE_PATH"
fi

EXTRACT_DIR="${TMP_DIR}/src"
mkdir -p "$EXTRACT_DIR"
tar -xzf "$ARCHIVE_PATH" -C "$EXTRACT_DIR"

SRC_ROOT="$EXTRACT_DIR"
if [ ! -f "${SRC_ROOT}/install.sh" ]; then
  FIRST_SUBDIR="$(find "$EXTRACT_DIR" -mindepth 1 -maxdepth 1 -type d | head -n 1 || true)"
  if [ -n "$FIRST_SUBDIR" ] && [ -f "${FIRST_SUBDIR}/install.sh" ]; then
    SRC_ROOT="$FIRST_SUBDIR"
  fi
fi

if [ ! -f "${SRC_ROOT}/install.sh" ]; then
  echo "[Bootstrap] Loi: Khong tim thay install.sh trong goi tai ve." >&2
  exit 1
fi

cd "$SRC_ROOT"
HAS_NON_INTERACTIVE=0
for arg in "$@"; do
  [ "$arg" = "--non-interactive" ] && HAS_NON_INTERACTIVE=1
done

if [ "$HAS_NON_INTERACTIVE" -eq 0 ] && [ -r /dev/tty ]; then
  exec bash "${SRC_ROOT}/install.sh" "$@" < /dev/tty
else
  exec bash "${SRC_ROOT}/install.sh" "$@"
fi
