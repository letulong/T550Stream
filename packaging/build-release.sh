#!/usr/bin/env bash
# ==============================================================================
# Build T550Stream release bundles in dist/:
#   - T550Stream-v<version>.tar.gz (+ T550Stream.tar.gz alias)
#   - t550stream_<version>_all.deb (+ t550stream_latest_all.deb, when dpkg-deb exists)
#   - SHA256SUMS.txt
# ==============================================================================
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(tr -d ' \t\r\n' < "${REPO_DIR}/VERSION")"
DIST_DIR="${REPO_DIR}/dist"
WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

BUNDLE_NAME="T550Stream-v${VERSION}"
STAGE="${WORK_DIR}/${BUNDLE_NAME}"
mkdir -p "${STAGE}/app/static" "${STAGE}/scripts" "${STAGE}/docs"

install -m 755 "${REPO_DIR}/install.sh" "${STAGE}/install.sh"
install -m 755 "${REPO_DIR}/bootstrap.sh" "${STAGE}/bootstrap.sh"
install -m 644 "${REPO_DIR}/VERSION" "${STAGE}/VERSION"
install -m 644 "${REPO_DIR}/requirements.txt" "${STAGE}/requirements.txt"
install -m 644 "${REPO_DIR}/README.md" "${STAGE}/README.md"
install -m 644 "${REPO_DIR}/DISCLAIMER.md" "${STAGE}/DISCLAIMER.md"
install -m 644 "${REPO_DIR}/LICENSE" "${STAGE}/LICENSE"
install -m 755 "${REPO_DIR}/app/"*.py "${STAGE}/app/"
install -m 644 "${REPO_DIR}/app/static/"* "${STAGE}/app/static/"
install -m 755 "${REPO_DIR}/scripts/"* "${STAGE}/scripts/"
if ls "${REPO_DIR}/docs/"*.md >/dev/null 2>&1; then
  install -m 644 "${REPO_DIR}/docs/"*.md "${STAGE}/docs/"
fi

TAR_PATH="${DIST_DIR}/${BUNDLE_NAME}.tar.gz"
tar -C "$WORK_DIR" -czf "$TAR_PATH" "$BUNDLE_NAME"
cp -f "$TAR_PATH" "${DIST_DIR}/T550Stream.tar.gz"
echo "Built tarball: ${TAR_PATH}"

if command -v dpkg-deb >/dev/null 2>&1; then
  bash "${REPO_DIR}/packaging/build-deb.sh"
else
  echo "Note: dpkg-deb not installed on host; skipped .deb package build."
fi

cd "$DIST_DIR"
if command -v sha256sum >/dev/null 2>&1; then
  sha256sum ./* > SHA256SUMS.txt
elif command -v shasum >/dev/null 2>&1; then
  shasum -a 256 ./* > SHA256SUMS.txt
fi

echo "Release artifacts in ${DIST_DIR}:"
ls -lh "$DIST_DIR"
