#!/usr/bin/env bash
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Vui long chay voi quyen root: sudo bash scripts/reset-password.sh <ten_admin> <mat_khau_moi>" >&2
  exit 1
fi

UNAME="${1:-}"
PASS="${2:-}"
if [ -z "$UNAME" ] && [ -t 0 ]; then
  read -r -p "Nhap ten tai khoan muon dat lai / tao Admin: " UNAME
fi
if [ -z "$PASS" ] && [ -t 0 ]; then
  read -r -s -p "Nhap mat khau moi (>= 4 ky tu): " PASS
  echo ""
fi

if ! echo "$UNAME" | grep -qE '^[a-zA-Z0-9_.-]{2,32}$' || [ "${#PASS}" -lt 4 ]; then
  echo "Ten tai khoan (2-32 ky tu) hoac mat khau (>= 4 ky tu) khong hop le." >&2
  exit 1
fi

T550_U="$UNAME" T550_P="$PASS" python3 - << 'PY'
import json, os, sys
sys.path.insert(0, "/opt/lemina-relax")
import server

uf = "/etc/lemina-relax/users.json"
db = json.load(open(uf, "r", encoding="utf-8")) if os.path.isfile(uf) else {}
if not isinstance(db, dict):
    db = {}
u = os.environ["T550_U"]
p = os.environ["T550_P"]
db[u] = {"is_admin": True, "hash": server.hash_local_password(p)}
tmp = f"{uf}.tmp.{os.getpid()}"
with open(tmp, "w", encoding="utf-8") as fh:
    json.dump(db, fh, ensure_ascii=False, indent=2)
os.chmod(tmp, 0o640)
os.replace(tmp, uf)
PY
chown root:lemina-relax /etc/lemina-relax/users.json
chmod 640 /etc/lemina-relax/users.json
systemctl restart lemina-relax
echo "Da cap nhat mat khau & quyen Admin cho tai khoan '${UNAME}'."
