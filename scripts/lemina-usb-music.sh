#!/usr/bin/env bash
# LEMINA-4 T550 Smart Read-Only USB / Storage Music Scanner & Mounter
# Supports partitions + superfloppy raw disks + NTFS (ntfs3/ntfs-3g recover) + exFAT + vfat + ext4/btrfs/xfs.
# Applies USB-storage stability tuning (prevents UAS brownouts on S905X2) and writes .mpdignore on root wrapper.
set -u
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

ACTION="${1:-}"
DEVNAME="${2:-}"
MUSIC_ROOT="/var/lib/mpd/music"
LOCK_FILE="/run/lemina-usb-music.lock"
DB_FILE="/var/lib/mpd/tag_cache"
DB_CACHE_DIR="/var/lib/mpd/db-cache"
ACTIVE_UUID_FILE="${DB_CACHE_DIR}/active.uuid"
MIN_DB_BYTES=8192

mkdir -p "$MUSIC_ROOT" /var/lib/mpd "$DB_CACHE_DIR"
ln -sfn "$MUSIC_ROOT" /var/lib/mpd/direct
exec 200>"$LOCK_FILE"
flock -x 200

MPD_UID=$(id -u mpd 2>/dev/null || echo 102)
AUDIO_GID=$(getent group audio 2>/dev/null | cut -d: -f3 || echo 29)
[ -z "$AUDIO_GID" ] && AUDIO_GID=29

ROOT_SRC=$(findmnt -n -o SOURCE / 2>/dev/null || true)
BOOT_SRC=$(findmnt -n -o SOURCE /boot 2>/dev/null || true)
ROOT_PKNAME=$(lsblk -no pkname "$ROOT_SRC" 2>/dev/null || true)

is_internal_or_system_dev() {
  local dev="$1"
  local base pk
  base=$(basename "$dev")
  case "$base" in
    mmcblk1*|zram*|loop*|ram*|dm-*) return 0 ;;
  esac
  if [ "$dev" = "$ROOT_SRC" ] || [ "$dev" = "$BOOT_SRC" ]; then
    return 0
  fi
  if [ -n "$ROOT_PKNAME" ]; then
    pk=$(lsblk -no pkname "$dev" 2>/dev/null || true)
    if [ "$base" = "$ROOT_PKNAME" ] || [ "$pk" = "$ROOT_PKNAME" ]; then
      return 0
    fi
  fi
  return 1
}

cleanup_stale_dirs() {
  local dir
  for dir in "$MUSIC_ROOT"/*; do
    [ -d "$dir" ] || continue
    if ! mountpoint -q "$dir" 2>/dev/null; then
      rmdir "$dir" 2>/dev/null || true
    fi
  done
}

tune_block_queue() {
  local devname="$1"
  local disk_name usb_path cur vid pid cur_quirks
  disk_name=$(lsblk -no PKNAME "/dev/$devname" 2>/dev/null | head -n1 || true)
  [ -z "$disk_name" ] && disk_name="$devname"
  if [ -d "/sys/block/${disk_name}/queue" ]; then
    echo 512 > "/sys/block/${disk_name}/queue/read_ahead_kb" 2>/dev/null || true
    echo 32 > "/sys/block/${disk_name}/queue/nr_requests" 2>/dev/null || true
    echo 128 > "/sys/block/${disk_name}/queue/max_sectors_kb" 2>/dev/null || true
    if grep -qw "mq-deadline" "/sys/block/${disk_name}/queue/scheduler" 2>/dev/null; then
      echo mq-deadline > "/sys/block/${disk_name}/queue/scheduler" 2>/dev/null || true
    fi
  fi

  usb_path=$(readlink -f "/sys/class/block/${devname}/device" 2>/dev/null || true)
  if [ -n "$usb_path" ]; then
    cur="$usb_path"
    while [ "$cur" != "/" ]; do
      [ -w "$cur/power/control" ] && echo on > "$cur/power/control" 2>/dev/null || true
      if [ -f "$cur/idVendor" ] && [ -f "$cur/idProduct" ]; then
        vid=$(cat "$cur/idVendor" 2>/dev/null || true)
        pid=$(cat "$cur/idProduct" 2>/dev/null || true)
        # Register known UAS-sensitive SSD bridges (e.g. Lexar E100 21c4:b080) as BOT fallback
        if [ -n "$vid" ] && [ -n "$pid" ] && [ -w /sys/module/usb_storage/parameters/quirks ]; then
          cur_quirks=$(cat /sys/module/usb_storage/parameters/quirks 2>/dev/null || true)
          if ! echo "$cur_quirks" | grep -qi "${vid}:${pid}"; then
            mkdir -p /etc/modprobe.d 2>/dev/null || true
            if [ "${vid}:${pid}" = "21c4:b080" ]; then
              echo "${vid}:${pid}:u" > /sys/module/usb_storage/parameters/quirks 2>/dev/null || true
              echo "options usb-storage quirks=21c4:b080:u" > /etc/modprobe.d/lemina-usb-uas.conf 2>/dev/null || true
            fi
          fi
        fi
        break
      fi
      cur=$(dirname "$cur")
    done
  fi
}

ensure_mpdignore() {
  local ig="${MUSIC_ROOT}/.mpdignore"
  cat << 'EOF' > "$ig" 2>/dev/null || true
$RECYCLE.BIN
System Volume Information
.fiio
*.ini
*.dat
*.db
*.log
EOF
  chmod 0644 "$ig" 2>/dev/null || true
}

mount_device_ro() {
  local devname="$1"
  local dev="/dev/${devname}"
  local fstype raw_label part_label uuid short_uuid clean_label mnt_name mnt mounted=0

  [ -b "$dev" ] || return 1
  if is_internal_or_system_dev "$dev"; then
    return 0
  fi

  fstype=$(blkid -o value -s TYPE "$dev" 2>/dev/null || true)
  [ -z "$fstype" ] && return 0

  tune_block_queue "$devname"

  raw_label=$(blkid -o value -s LABEL "$dev" 2>/dev/null || true)
  part_label=$(blkid -o value -s PARTLABEL "$dev" 2>/dev/null || true)
  uuid=$(blkid -o value -s UUID "$dev" 2>/dev/null | tr -cd 'A-Za-z0-9_-' || true)
  short_uuid=$(echo "${uuid:-$devname}" | tr -cd 'A-Za-z0-9' | tail -c 5)

  if awk -v d="$dev" -v r="$MUSIC_ROOT" '$1==d && index($2, r "/")==1 {found=1} END{exit !found}' /proc/mounts 2>/dev/null; then
    [ -n "$uuid" ] && printf '%s\n' "$uuid" > "/run/lemina-usb-${devname}.uuid" 2>/dev/null || true
    return 0
  fi

  clean_label=$(echo "${raw_label:-$part_label}" | tr '/\\:\0' '-' | sed 's/^[[:space:].]*//;s/[[:space:].]*$//' | cut -c1-48)
  if [ -z "$clean_label" ] || [ "$clean_label" = "NO NAME" ] || [ "$clean_label" = "Untitled" ]; then
    mnt_name="USB-${devname}-${short_uuid}"
  else
    mnt_name="$clean_label"
  fi
  mnt="${MUSIC_ROOT}/${mnt_name}"
  if mountpoint -q "$mnt" 2>/dev/null; then
    mnt="${MUSIC_ROOT}/${mnt_name}-${devname}"
  fi
  mkdir -p "$mnt"

  case "$fstype" in
    ntfs)
      modprobe ntfs3 2>/dev/null || true
      if mount -t ntfs3 -o "ro,noatime,nodiratime,uid=${MPD_UID},gid=${AUDIO_GID},fmask=0133,dmask=0022,iocharset=utf8" "$dev" "$mnt" 2>/dev/null || \
         mount -t ntfs3 -o "ro,noatime,nodiratime,force,uid=${MPD_UID},gid=${AUDIO_GID},fmask=0133,dmask=0022,iocharset=utf8" "$dev" "$mnt" 2>/dev/null || \
         mount.ntfs-3g -o "ro,noatime,uid=${MPD_UID},gid=${AUDIO_GID},fmask=0133,dmask=0022,recover" "$dev" "$mnt" 2>/dev/null; then
        mounted=1
      fi
      ;;
    exfat)
      if mount -t exfat -o "ro,noatime,nodiratime,uid=${MPD_UID},gid=${AUDIO_GID},fmask=0133,dmask=0022,iocharset=utf8" "$dev" "$mnt" 2>/dev/null || \
         mount -t exfat -o "ro,noatime,uid=${MPD_UID},gid=${AUDIO_GID},umask=0022" "$dev" "$mnt" 2>/dev/null; then
        mounted=1
      fi
      ;;
    vfat|msdos)
      if mount -t vfat -o "ro,noatime,nodiratime,uid=${MPD_UID},gid=${AUDIO_GID},fmask=0133,dmask=0022,utf8=1,shortname=mixed" "$dev" "$mnt" 2>/dev/null || \
         mount -t vfat -o "ro,noatime,uid=${MPD_UID},gid=${AUDIO_GID},umask=0022,iocharset=utf8" "$dev" "$mnt" 2>/dev/null; then
        mounted=1
      fi
      ;;
    *)
      if mount -t "$fstype" -o "ro,noatime,nodiratime" "$dev" "$mnt" 2>/dev/null || \
         mount -o "ro,noatime" "$dev" "$mnt" 2>/dev/null; then
        mounted=1
      fi
      ;;
  esac

  if [ "$mounted" -eq 1 ]; then
    [ -n "$uuid" ] && printf '%s\n' "$uuid" > "/run/lemina-usb-${devname}.uuid" 2>/dev/null || true
    logger -t lemina-usb-music "Mounted read-only ($fstype, uid=$MPD_UID, gid=$AUDIO_GID): $dev -> $mnt"
    return 0
  fi

  logger -t lemina-usb-music "Failed to mount $dev ($fstype) at $mnt"
  rmdir "$mnt" 2>/dev/null || true
  return 1
}

file_size_bytes() {
  local f="${1:-}"
  local sz=""
  [ -f "$f" ] || { echo 0; return 0; }
  sz=$(stat -c %s "$f" 2>/dev/null || true)
  if [ -z "$sz" ]; then
    sz=$(wc -c < "$f" 2>/dev/null | tr -d '[:space:]' || true)
  fi
  echo "${sz:-0}"
}

get_dev_uuid() {
  local dev="${1:-}"
  local devname="${2:-$(basename "$dev")}"
  local uuid=""
  uuid=$(blkid -o value -s UUID "$dev" 2>/dev/null | tr -cd 'A-Za-z0-9_-' || true)
  if [ -z "$uuid" ] && [ -f "/run/lemina-usb-${devname}.uuid" ]; then
    uuid=$(tr -cd 'A-Za-z0-9_-' < "/run/lemina-usb-${devname}.uuid" 2>/dev/null || true)
  fi
  printf '%s' "$uuid"
}

read_active_uuid() {
  if [ -f "$ACTIVE_UUID_FILE" ]; then
    tr -cd 'A-Za-z0-9_-' < "$ACTIVE_UUID_FILE" 2>/dev/null || true
  fi
}

write_active_uuid() {
  local uuid="${1:-}"
  local tmp="${ACTIVE_UUID_FILE}.tmp.$$"
  [ -n "$uuid" ] || return 0
  mkdir -p "$DB_CACHE_DIR"
  if printf '%s\n' "$uuid" > "$tmp" 2>/dev/null; then
    mv -f "$tmp" "$ACTIVE_UUID_FILE"
  else
    rm -f "$tmp" 2>/dev/null || true
  fi
}

backup_tag_cache() {
  local uuid="${1:-}"
  local sz tmp dst
  [ -n "$uuid" ] || return 0
  [ -f "$DB_FILE" ] || return 0
  sz=$(file_size_bytes "$DB_FILE")
  if [ "$sz" -gt "$MIN_DB_BYTES" ] 2>/dev/null; then
    mkdir -p "$DB_CACHE_DIR"
    dst="${DB_CACHE_DIR}/${uuid}.tag_cache"
    tmp="${dst}.tmp.$$"
    if cp -p "$DB_FILE" "$tmp" 2>/dev/null; then
      mv -f "$tmp" "$dst"
      logger -t lemina-usb-music "Backed up tag_cache (${sz} bytes) -> ${dst}"
    else
      rm -f "$tmp" 2>/dev/null || true
    fi
  fi
}

restore_tag_cache() {
  local uuid="${1:-}"
  local src="${DB_CACHE_DIR}/${uuid}.tag_cache"
  local sz tmp
  [ -n "$uuid" ] || return 1
  [ -f "$src" ] || return 1
  sz=$(file_size_bytes "$src")
  if [ "$sz" -gt "$MIN_DB_BYTES" ] 2>/dev/null; then
    tmp="${DB_FILE}.tmp.$$"
    if cp -p "$src" "$tmp" 2>/dev/null; then
      chown "${MPD_UID}:${AUDIO_GID}" "$tmp" 2>/dev/null || true
      chmod 0644 "$tmp" 2>/dev/null || true
      mv -f "$tmp" "$DB_FILE"
      logger -t lemina-usb-music "Restored tag_cache (${sz} bytes) <- ${src}"
      return 0
    else
      rm -f "$tmp" 2>/dev/null || true
    fi
  fi
  return 1
}

stop_mpd_cleanly() {
  if command -v systemctl >/dev/null 2>&1; then
    systemctl stop mpd.service 2>/dev/null || systemctl stop mpd 2>/dev/null || true
  fi
}

start_mpd_and_wait() {
  local i
  if command -v systemctl >/dev/null 2>&1; then
    systemctl start mpd.service 2>/dev/null || systemctl start mpd 2>/dev/null || true
  fi
  for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do
    if mpc -h 127.0.0.1 status >/dev/null 2>&1; then
      return 0
    fi
    sleep 0.2
  done
  return 0
}

switch_db_for_uuid() {
  local new_uuid="${1:-}"
  local prev_uuid="" cache_file="" cache_sz=0 cur_sz=0
  [ -n "$new_uuid" ] || return 0

  prev_uuid=$(read_active_uuid)
  cache_file="${DB_CACHE_DIR}/${new_uuid}.tag_cache"
  cache_sz=$(file_size_bytes "$cache_file")

  if [ -n "$prev_uuid" ] && [ "$new_uuid" = "$prev_uuid" ]; then
    cur_sz=$(file_size_bytes "$DB_FILE")
    if [ "$cur_sz" -le "$MIN_DB_BYTES" ] 2>/dev/null && [ "$cache_sz" -gt "$MIN_DB_BYTES" ] 2>/dev/null; then
      stop_mpd_cleanly
      restore_tag_cache "$new_uuid" || true
      start_mpd_and_wait
    fi
    return 0
  fi

  if [ -n "$prev_uuid" ]; then
    backup_tag_cache "$prev_uuid"
  fi

  if [ "$cache_sz" -gt "$MIN_DB_BYTES" ] 2>/dev/null; then
    stop_mpd_cleanly
    restore_tag_cache "$new_uuid" || true
    start_mpd_and_wait
  fi

  write_active_uuid "$new_uuid"
}

get_mounted_music_devices() {
  awk -v r="$MUSIC_ROOT" 'index($2, r "/")==1 {print $1}' /proc/mounts 2>/dev/null || true
}

refresh_telemetry_only() {
  if [ -x /usr/local/bin/lemina-usb-topology.sh ]; then
    /usr/local/bin/lemina-usb-topology.sh >/dev/null 2>&1 || true
  fi
  if [ -x /usr/local/bin/lemina-audio-ctl.py ]; then
    /usr/bin/python3 /usr/local/bin/lemina-audio-ctl.py --telemetry >/dev/null 2>&1 || true
  fi
}

refresh_mpd_and_telemetry() {
  ensure_mpdignore
  mpc -h 127.0.0.1 update >/dev/null 2>&1 || true
  refresh_telemetry_only
}

case "$ACTION" in
  scan)
    cleanup_stale_dirs
    while read -r dname dtype dfstype; do
      [ -n "$dname" ] || continue
      [ -z "$dfstype" ] && continue
      if [ "$dtype" = "disk" ]; then
        child_cnt=$(lsblk -rno NAME "/dev/${dname}" 2>/dev/null | wc -l)
        [ "$child_cnt" -gt 1 ] && continue
      fi
      mount_device_ro "$dname" || true
    done < <(lsblk -rno NAME,TYPE,FSTYPE 2>/dev/null | awk '$2=="part" || $2=="disk" {print $1, $2, $3}')

    prev_uuid=$(read_active_uuid)
    target_uuid=""
    while read -r mdev; do
      [ -n "$mdev" ] || continue
      muuid=$(get_dev_uuid "$mdev" "$(basename "$mdev")")
      [ -n "$muuid" ] || continue
      if [ -z "$target_uuid" ]; then
        target_uuid="$muuid"
      fi
      if [ -n "$prev_uuid" ] && [ "$muuid" = "$prev_uuid" ]; then
        target_uuid="$muuid"
        break
      fi
    done < <(get_mounted_music_devices)

    if [ -n "$target_uuid" ]; then
      switch_db_for_uuid "$target_uuid"
      refresh_mpd_and_telemetry
    else
      [ -n "$prev_uuid" ] && backup_tag_cache "$prev_uuid"
      ensure_mpdignore
      refresh_telemetry_only
    fi
    ;;
  add)
    [ -z "$DEVNAME" ] && exit 0
    cleanup_stale_dirs
    mount_device_ro "$DEVNAME" || true
    DEV="/dev/${DEVNAME}"
    if awk -v d="$DEV" -v r="$MUSIC_ROOT" '$1==d && index($2, r "/")==1 {found=1} END{exit !found}' /proc/mounts 2>/dev/null; then
      uuid=$(get_dev_uuid "$DEV" "$DEVNAME")
      [ -n "$uuid" ] && switch_db_for_uuid "$uuid"
      refresh_mpd_and_telemetry
    else
      refresh_telemetry_only
    fi
    ;;
  remove)
    [ -z "$DEVNAME" ] && exit 0
    DEV="/dev/${DEVNAME}"
    uuid=$(get_dev_uuid "$DEV" "$DEVNAME")
    if [ -n "$uuid" ]; then
      backup_tag_cache "$uuid"
    elif awk -v d="$DEV" -v r="$MUSIC_ROOT" '$1==d && index($2, r "/")==1 {found=1} END{exit !found}' /proc/mounts 2>/dev/null; then
      active_uuid=$(read_active_uuid)
      [ -n "$active_uuid" ] && backup_tag_cache "$active_uuid"
    fi
    rm -f "/run/lemina-usb-${DEVNAME}.uuid" 2>/dev/null || true
    while IFS= read -r m; do
      [ -n "$m" ] || continue
      umount -l "$m" 2>/dev/null || true
      rmdir "$m" 2>/dev/null || true
    done < <(awk -v d="$DEV" -v r="$MUSIC_ROOT" '$1==d && index($2, r "/")==1 {gsub(/\\040/, " ", $2); print $2}' /proc/mounts 2>/dev/null)
    cleanup_stale_dirs
    if [ -z "$(get_mounted_music_devices)" ]; then
      rm -f "$ACTIVE_UUID_FILE" 2>/dev/null || true
    fi
    refresh_telemetry_only
    ;;
  *)
    echo "Usage: $0 {scan|add <devname>|remove <devname>}" >&2
    exit 1
    ;;
esac
exit 0
