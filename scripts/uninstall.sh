#!/usr/bin/env bash
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Vui long chay voi quyen root (sudo bash scripts/uninstall.sh)." >&2
  exit 1
fi

for unit in lemina-relax lemina-audio-settings.path lemina-audio-settings lemina-service-action.path lemina-service-action lemina-audio-telemetry.timer lemina-audio-telemetry lemina-usb-music-boot lemina-zram; do
  systemctl disable --now "$unit" 2>/dev/null || true
  rm -f "/etc/systemd/system/${unit}.service" "/etc/systemd/system/${unit}.path" "/etc/systemd/system/${unit}.timer"
done

rm -f /etc/udev/rules.d/99-lemina-usb-music.rules /etc/sysctl.d/99-lemina-zram.conf
rm -f /usr/local/bin/lemina-audio-ctl.py /usr/local/bin/lemina-usb-music.sh /usr/local/bin/t550stream-passwd /usr/local/bin/t550stream-uninstall /usr/local/sbin/lemina-zram-ctl
udevadm control --reload-rules 2>/dev/null || true
systemctl daemon-reload

echo "Da go bo dich vu T550Stream. Thu muc cau hinh /etc/lemina-relax va du lieu /var/lib/lemina-relax van duoc giu lai neu can."
