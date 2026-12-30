#!/usr/bin/env bash
# ==============================================================================
# T550Stream Universal Installer
# Supports:
#   1. FPT Play Box T550 (Amlogic S905X2 - Armbian / Debian ARM64)
#   2. iGam3 Intel N100 / x86_64 Mini PC (Ubuntu Server/Desktop / Debian)
# ==============================================================================
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Vui long chay voi quyen root (sudo bash install.sh)." >&2
  exit 1
fi

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="/opt/lemina-relax"
CFG_DIR="/etc/lemina-relax"
STATE_DIR="/var/lib/lemina-relax"
MUSIC_ROOT="/var/lib/mpd/music"
ARCH="$(uname -m)"

ADMIN_USER="admin"
ADMIN_PASS=""
BRAND_NAME=""
HTTP_PORT="4535"
ENABLE_ZRAM="auto"
ENABLE_USB_AUTOMOUNT="yes"
NON_INTERACTIVE=0
KEEP_EXISTING_ADMIN=0

while [ $# -gt 0 ]; do
  case "$1" in
    --admin-user) ADMIN_PASS_ARG=""; ADMIN_USER="$2"; shift 2 ;;
    --admin-pass) ADMIN_PASS="$2"; shift 2 ;;
    --brand-name) BRAND_NAME="$2"; shift 2 ;;
    --port) HTTP_PORT="$2"; shift 2 ;;
    --enable-zram) ENABLE_ZRAM="yes"; shift ;;
    --no-zram) ENABLE_ZRAM="no"; shift ;;
    --no-usb-automount) ENABLE_USB_AUTOMOUNT="no"; shift ;;
    --non-interactive) NON_INTERACTIVE=1; shift ;;
    --keep-existing-admin) KEEP_EXISTING_ADMIN=1; shift ;;
    -h|--help)
      cat << 'USAGE'
Usage: sudo bash install.sh [options]
  --admin-user <name>     Admin username (default: admin)
  --admin-pass <pass>     Admin password (auto-generated if omitted in --non-interactive)
  --brand-name <name>     Display device name (e.g. "T550Stream Box" or "T550Stream N100")
  --port <port>           Web UI HTTP port (default: 4535)
  --enable-zram           Force 1GB ZRAM swap setup
  --no-zram               Skip ZRAM swap setup
  --no-usb-automount      Skip udev read-only USB storage auto-mount rules
  --non-interactive       Use defaults/flags without prompts
  --keep-existing-admin   Preserve existing admin accounts in /etc/lemina-relax/users.json
USAGE
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 1 ;;
  esac
done

HW_PROFILE="Linux x86_64 / Mini PC (N100)"
DEFAULT_BRAND="T550Stream N100"
if [ "$ARCH" = "aarch64" ] || [ "$ARCH" = "arm64" ] || [ -e /proc/asound/MESONG12A ]; then
  HW_PROFILE="ARM64 Box (FPT Play Box T550 / SBC)"
  DEFAULT_BRAND="T550Stream Box"
fi
[ -z "$BRAND_NAME" ] && BRAND_NAME="$DEFAULT_BRAND"

MEM_TOTAL_MB=$(awk '/MemTotal:/ {print int($2/1024)}' /proc/meminfo 2>/dev/null || echo 2048)
if [ "$ENABLE_ZRAM" = "auto" ]; then
  if [ "$MEM_TOTAL_MB" -le 2500 ]; then
    ENABLE_ZRAM="yes"
  else
    ENABLE_ZRAM="no"
  fi
fi

echo "================================================================"
echo "  T550Stream Installer — Pure Digital Audio Portal & Transport"
echo "  Phat hien phan cung : ${HW_PROFILE} (${ARCH}, RAM ${MEM_TOTAL_MB} MiB)"
echo "================================================================"

if [ "$NON_INTERACTIVE" -eq 0 ] && [ -t 0 ]; then
  read -r -p "Ten hien thi thiet bi [${BRAND_NAME}]: " inp_brand || true
  [ -n "${inp_brand:-}" ] && BRAND_NAME="$inp_brand"

  read -r -p "Cong HTTP Web UI [${HTTP_PORT}]: " inp_port || true
  [ -n "${inp_port:-}" ] && HTTP_PORT="$inp_port"

  read -r -p "Ten tai khoan Admin [${ADMIN_USER}]: " inp_user || true
  [ -n "${inp_user:-}" ] && ADMIN_USER="$inp_user"

  if [ -z "$ADMIN_PASS" ]; then
    read -r -s -p "Mat khau Admin (bo trong de tu tao ngau nhien): " inp_pass || true
    echo ""
    [ -n "${inp_pass:-}" ] && ADMIN_PASS="$inp_pass"
  fi
fi

if ! echo "$ADMIN_USER" | grep -qE '^[a-zA-Z0-9_.-]{2,32}$'; then
  echo "Ten tai khoan khong hop le (2-32 ky tu a-z, 0-9, _, ., -)." >&2
  exit 1
fi

GENERATED_PASS=0
if [ -z "$ADMIN_PASS" ]; then
  ADMIN_PASS=$(python3 -c 'import secrets; print("Stream@" + secrets.token_hex(4))')
  GENERATED_PASS=1
fi

echo "[1/7] Cai dat goi he thong (MPD, Python3, ALSA, exFAT/NTFS)..."
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq mpd mpc python3 python3-venv python3-pip alsa-utils exfatprogs ntfs-3g avahi-daemon

echo "[2/7] Tao user he thong & cap quyen am thanh..."
if ! id -u lemina-relax >/dev/null 2>&1; then
  useradd --system --shell /usr/sbin/nologin --home-dir /nonexistent --no-create-home lemina-relax
fi
usermod -aG audio lemina-relax || true

install -d -m 755 "$MUSIC_ROOT"
install -d -m 700 -o lemina-relax -g lemina-relax "$STATE_DIR"
install -d -m 750 -o root -g lemina-relax "$CFG_DIR"
chown mpd:audio "$MUSIC_ROOT" || true

echo "[3/7] Cai dat ung dung T550Stream vao ${APP_DIR}..."
rm -rf "${APP_DIR}.new"
mkdir -p "${APP_DIR}.new/static"
install -m 755 "${REPO_DIR}/app/"*.py "${APP_DIR}.new/"
install -m 644 "${REPO_DIR}/app/static/"* "${APP_DIR}.new/static/"
[ -f "${REPO_DIR}/requirements.txt" ] && install -m 644 "${REPO_DIR}/requirements.txt" "${APP_DIR}.new/requirements.txt"
[ -f "${REPO_DIR}/VERSION" ] && install -m 644 "${REPO_DIR}/VERSION" "${APP_DIR}.new/VERSION"

python3 -m venv "${APP_DIR}.new/venv"
"${APP_DIR}.new/venv/bin/pip" install --quiet --upgrade pip
if [ -f "${REPO_DIR}/requirements.txt" ]; then
  "${APP_DIR}.new/venv/bin/pip" install --quiet -r "${REPO_DIR}/requirements.txt" || true
else
  "${APP_DIR}.new/venv/bin/pip" install --quiet mutagen ytmusicapi yt-dlp tidalapi || true
fi

chown -R root:root "${APP_DIR}.new"
chmod -R a+rX "${APP_DIR}.new"
rm -rf "${APP_DIR}.old"
[ -d "$APP_DIR" ] && mv "$APP_DIR" "${APP_DIR}.old"
mv "${APP_DIR}.new" "$APP_DIR"
rm -rf "${APP_DIR}.old"

echo "[4/7] Cai dat Audio Controller, USB Read-Only Mounter & CLI..."
install -m 755 "${REPO_DIR}/scripts/lemina-audio-ctl.py" /usr/local/bin/lemina-audio-ctl.py
install -m 755 "${REPO_DIR}/scripts/lemina-usb-music.sh" /usr/local/bin/lemina-usb-music.sh
install -m 755 "${REPO_DIR}/scripts/reset-password.sh" /usr/local/bin/t550stream-passwd
install -m 755 "${REPO_DIR}/scripts/uninstall.sh" /usr/local/bin/t550stream-uninstall
/usr/local/bin/lemina-audio-ctl.py --apply || true

if [ "$ENABLE_USB_AUTOMOUNT" = "yes" ]; then
  cat > /etc/udev/rules.d/99-lemina-usb-music.rules << 'UDEV'
KERNEL=="sd[a-z][0-9]*|nvme[0-9]*n[0-9]*p[0-9]*|mmcblk0p[0-9]*", SUBSYSTEM=="block", ACTION=="add", RUN+="/usr/bin/systemd-run --no-block /usr/local/bin/lemina-usb-music.sh add %k"
KERNEL=="sd[a-z]|mmcblk0", SUBSYSTEM=="block", ENV{DEVTYPE}=="disk", ENV{ID_FS_USAGE}=="filesystem", ACTION=="add", RUN+="/usr/bin/systemd-run --no-block /usr/local/bin/lemina-usb-music.sh add %k"
KERNEL=="sd[a-z]*|nvme[0-9]*n[0-9]*p[0-9]*|mmcblk0*", SUBSYSTEM=="block", ACTION=="remove", RUN+="/usr/bin/systemd-run --no-block /usr/local/bin/lemina-usb-music.sh remove %k"
UDEV
  udevadm control --reload-rules || true
fi

echo "[5/7] Thiet lap tai khoan Admin (${ADMIN_USER})..."
SKIP_ADMIN_CREATE=0
if [ "$KEEP_EXISTING_ADMIN" -eq 1 ] && [ -f "${CFG_DIR}/users.json" ]; then
  if python3 -c 'import json; d=json.load(open("/etc/lemina-relax/users.json")); exit(0 if isinstance(d, dict) and any(isinstance(v, dict) and v.get("is_admin") for v in d.values()) else 1)' 2>/dev/null; then
    SKIP_ADMIN_CREATE=1
    GENERATED_PASS=2
    echo "  Giu nguyen danh sach tai khoan Admin hien co trong ${CFG_DIR}/users.json."
  fi
fi

if [ "$SKIP_ADMIN_CREATE" -eq 0 ]; then
  T550_ADMIN_USER="$ADMIN_USER" T550_ADMIN_PASS="$ADMIN_PASS" python3 - << 'PY'
import json, os, sys
sys.path.insert(0, "/opt/lemina-relax")
import server

uf = "/etc/lemina-relax/users.json"
db = {}
if os.path.isfile(uf):
    try:
        db = json.load(open(uf, "r", encoding="utf-8"))
        if not isinstance(db, dict):
            db = {}
    except Exception:
        db = {}

uname = os.environ["T550_ADMIN_USER"]
pwd = os.environ["T550_ADMIN_PASS"]
db[uname] = {"is_admin": True, "hash": server.hash_local_password(pwd)}
tmp = f"{uf}.tmp.{os.getpid()}"
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(db, fh, ensure_ascii=False, indent=2)
os.chmod(tmp, 0o640)
os.replace(tmp, uf)
PY
fi
chown root:lemina-relax "${CFG_DIR}/users.json"
chmod 640 "${CFG_DIR}/users.json"

echo "[6/7] Cai dat Systemd Services..."
cat > /etc/systemd/system/lemina-relax.service << UNIT
[Unit]
Description=T550Stream Pure Digital Transport & Music Portal
After=network-online.target mpd.service
Wants=mpd.service

[Service]
Type=simple
User=lemina-relax
Group=lemina-relax
SupplementaryGroups=audio
ExecStart=/opt/lemina-relax/venv/bin/python3 /opt/lemina-relax/server.py --host 0.0.0.0 --port ${HTTP_PORT} --music-root /var/lib/mpd/music --static-dir /opt/lemina-relax/static --mpd-host 127.0.0.1 --mpd-port 6600 --dac-card AUTO --require-auth --session-secret-file /var/lib/lemina-relax/session.secret --users-file /etc/lemina-relax/users.json --brand-name "${BRAND_NAME}"
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/lemina-audio-settings.path << 'UNIT'
[Unit]
Description=Watch T550Stream Audio Settings Request

[Path]
PathChanged=/var/lib/lemina-relax/audio-settings.req
Unit=lemina-audio-settings.service

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/lemina-audio-settings.service << 'UNIT'
[Unit]
Description=T550Stream Apply Audio Engine & MPD Settings
After=mpd.service

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/bin/lemina-audio-ctl.py --apply
UNIT

cat > /etc/systemd/system/lemina-service-action.path << 'UNIT'
[Unit]
Description=Watch T550Stream Service Action Requests

[Path]
PathChanged=/var/lib/lemina-relax/service-action.req

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/lemina-service-action.service << 'UNIT'
[Unit]
Description=Apply T550Stream Allowlisted Service Action

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/bin/lemina-audio-ctl.py --service-action
UNIT

cat > /etc/systemd/system/lemina-audio-telemetry.timer << 'UNIT'
[Unit]
Description=Refresh T550Stream Audio Telemetry every 15s

[Timer]
OnBootSec=5s
OnUnitActiveSec=15s
AccuracySec=2s

[Install]
WantedBy=timers.target
UNIT

cat > /etc/systemd/system/lemina-audio-telemetry.service << 'UNIT'
[Unit]
Description=T550Stream Live Audio Telemetry Collector
After=multi-user.target

[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /usr/local/bin/lemina-audio-ctl.py --telemetry
UNIT

cat > /etc/systemd/system/lemina-usb-music-boot.service << 'UNIT'
[Unit]
Description=T550Stream Scan & Read-Only Mount USB Music Drives on Boot
After=local-fs.target mpd.service
Wants=mpd.service

[Service]
Type=oneshot
ExecStart=/usr/local/bin/lemina-usb-music.sh scan

[Install]
WantedBy=multi-user.target
UNIT

if [ "$ENABLE_ZRAM" = "yes" ] && modprobe zram 2>/dev/null; then
  cat > /usr/local/sbin/lemina-zram-ctl << 'ZRAMCTL'
#!/bin/sh
set -eu
case "${1:-start}" in
  start)
    modprobe zram || true
    if swapon --show=NAME --noheadings | grep -q "^/dev/zram"; then exit 0; fi
    DEV=$(zramctl --find --size 1024M)
    mkswap "$DEV" >/dev/null
    swapon -p 100 "$DEV"
    ;;
  stop)
    for d in $(swapon --show=NAME --noheadings | grep "^/dev/zram" || true); do
      swapoff "$d" 2>/dev/null || true
      zramctl --reset "$d" 2>/dev/null || true
    done
    ;;
esac
ZRAMCTL
  chmod 0755 /usr/local/sbin/lemina-zram-ctl
  cat > /etc/systemd/system/lemina-zram.service << 'UNIT'
[Unit]
Description=T550Stream ZRAM Compressed Swap (1GB)
After=local-fs.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/local/sbin/lemina-zram-ctl start
ExecStop=/usr/local/sbin/lemina-zram-ctl stop

[Install]
WantedBy=multi-user.target
UNIT
  printf "vm.swappiness=10\nvm.page-cluster=0\n" > /etc/sysctl.d/99-lemina-zram.conf
  sysctl -p /etc/sysctl.d/99-lemina-zram.conf >/dev/null || true
fi

echo "[7/7] Khoi dong dich vu..."
systemctl daemon-reload
systemctl enable --now mpd lemina-relax lemina-audio-settings.path lemina-service-action.path lemina-audio-telemetry.timer lemina-usb-music-boot.service
[ "$ENABLE_ZRAM" = "yes" ] && systemctl enable --now lemina-zram.service 2>/dev/null || true
/usr/local/bin/lemina-usb-music.sh scan || true
/usr/local/bin/lemina-audio-ctl.py --telemetry || true

LAN_IP=$(hostname -I | awk '{print $1}')
echo ""
echo "================================================================"
echo "  CAI DAT THANH CONG T550Stream!"
echo "  Truy cap Web UI : http://${LAN_IP:-127.0.0.1}:${HTTP_PORT}/"
echo "  Tai khoan Admin : ${ADMIN_USER}"
if [ "$GENERATED_PASS" -eq 1 ]; then
  echo "  Mat khau Admin  : ${ADMIN_PASS}"
elif [ "$GENERATED_PASS" -eq 2 ]; then
  echo "  Mat khau Admin  : (giu nguyen mat khau cu — doi bang: sudo t550stream-passwd admin MatKhauMoi)"
else
  echo "  Mat khau Admin  : (theo mat khau ban da nhap)"
fi
echo "  Thu muc nhac    : ${MUSIC_ROOT} (cam USB tu dong mount RO)"
echo "================================================================"
