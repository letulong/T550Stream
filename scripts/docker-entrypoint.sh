#!/usr/bin/env bash
set -euo pipefail

MUSIC_ROOT="${T550_MUSIC_ROOT:-/var/lib/mpd/music}"
HTTP_PORT="${T550_HTTP_PORT:-4535}"
BRAND_NAME="${T550_BRAND_NAME:-T550Stream Docker}"
ADMIN_USER="${T550_ADMIN_USER:-admin}"
ADMIN_PASS="${T550_ADMIN_PASS:-}"
USERS_FILE="/etc/lemina-relax/users.json"
SECRET_FILE="/var/lib/lemina-relax/session.secret"

mkdir -p "$MUSIC_ROOT" /var/lib/mpd/playlists /var/lib/lemina-relax /etc/lemina-relax

if [ ! -f "$USERS_FILE" ]; then
  if [ -z "$ADMIN_PASS" ]; then
    ADMIN_PASS=$(python3 -c 'import secrets; print("Stream@" + secrets.token_hex(4))')
    echo "[T550Stream] Auto-generated Admin account: ${ADMIN_USER} / ${ADMIN_PASS}"
  fi
  T550_ADMIN_USER="$ADMIN_USER" T550_ADMIN_PASS="$ADMIN_PASS" python3 - << 'PY'
import json, os, sys
sys.path.insert(0, "/opt/lemina-relax")
import server
uf = "/etc/lemina-relax/users.json"
db = {os.environ["T550_ADMIN_USER"]: {"is_admin": True, "hash": server.hash_local_password(os.environ["T550_ADMIN_PASS"])}}
with open(uf, "w", encoding="utf-8") as fh:
    json.dump(db, fh, ensure_ascii=False, indent=2)
os.chmod(uf, 0o640)
PY
fi

cat > /etc/mpd.conf << MPDCONF
music_directory "${MUSIC_ROOT}"
playlist_directory "/var/lib/mpd/playlists"
db_file "/var/lib/mpd/tag_cache"
state_file "/var/lib/mpd/state"
bind_to_address "127.0.0.1"
port "6600"
auto_update "yes"
audio_output {
    type "alsa"
    name "ALSA Direct Output"
    device "default"
    mixer_type "none"
}
MPDCONF

mpd /etc/mpd.conf || true

exec /opt/lemina-relax/venv/bin/python3 /opt/lemina-relax/server.py \
  --host 0.0.0.0 \
  --port "${HTTP_PORT}" \
  --music-root "${MUSIC_ROOT}" \
  --static-dir /opt/lemina-relax/static \
  --mpd-host 127.0.0.1 \
  --mpd-port 6600 \
  --dac-card AUTO \
  --require-auth \
  --session-secret-file "${SECRET_FILE}" \
  --users-file "${USERS_FILE}" \
  --brand-name "${BRAND_NAME}"
