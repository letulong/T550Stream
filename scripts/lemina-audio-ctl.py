#!/usr/bin/env python3
"""LEMINA-4 T550 Strictly-Allowlisted Audio Engine & Runtime Telemetry Controller.
Runs as root via systemd oneshot/timer/path. Reads allowlisted JSON parameters
from /var/lib/lemina-relax/audio-settings.req, updates /etc/mpd.conf and kernel
audio/jitter sysfs nodes, and exports live telemetry to /var/lib/lemina-relax/live-runtime.json.
"""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import platform
import re
import shutil
import subprocess
from typing import Any

STATE_DIR = "/var/lib/lemina-relax"
SETTINGS_FILE = os.path.join(STATE_DIR, "audio-settings.json")
REQ_FILE = os.path.join(STATE_DIR, "audio-settings.req")
SERVICE_ACTION_REQ = os.path.join(STATE_DIR, "service-action.req")
RUNTIME_FILE = os.path.join(STATE_DIR, "live-runtime.json")
MPD_CONF = "/etc/mpd.conf"
AUDIO_ENV = "/etc/default/lemina-audio"
TOPO_JSON = "/run/lemina-usb-topology.json"

DEFAULT_SETTINGS: dict[str, Any] = {
    "preset": "bit_perfect_pure",
    "output_mode": "auto",
    "bit_perfect": True,
    "mqa_passthrough": True,
    "dsd_mode": "dop",
    "thesycon_dsd_workaround": False,
    "max_sample_rate": 0,
    "audio_buffer_size_kb": 32768,
    "alsa_buffer_time_us": 500000,
    "alsa_period_time_us": 50000,
    "cpu_governor": "performance",
    "usb_autosuspend_off": True,
    "irq_isolation": True,
    "bluetooth_off": True,
    "gapless": True,
    "crossfade_sec": 0,
    "replaygain": "off",
}

ALLOWLIST = {
    "output_mode": {"auto", "usb_only", "optical_spdif"},
    "dsd_mode": {"dop", "native", "pcm"},
    "max_sample_rate": {0, 48000, 96000, 192000, 384000},
    "audio_buffer_size_kb": {4096, 8192, 16384, 32768, 65536},
    "alsa_buffer_time_us": {100000, 250000, 500000, 1000000},
    "alsa_period_time_us": {10000, 20000, 50000, 100000},
    "cpu_governor": {"performance", "schedutil", "ondemand"},
    "crossfade_sec": {0, 2, 4, 6},
    "replaygain": {"off", "track", "album"},
}

SERVICES = [
    ("mpd", "MPD 6600", "Local & Bit-Perfect Queue"),
    ("networkaudiod", "HQPlayer NAA", "Signalyst NAA 6.2.0"),
    ("shairport-sync", "AirPlay", "Shairport-Sync 4.3.7"),
    ("roonbridge", "Roon Bridge", "RAAT Endpoint"),
    ("librespot", "Spotify Connect", "Librespot 320 kbps"),
    ("gmediarender", "DLNA / UPnP", "GMediaRender 0.3"),
    ("squeezelite", "Squeezelite", "LMS Endpoint (-C 2)"),
    ("lemina-wifi-portal", "Wi-Fi Captive Portal", "Hotspot offline (t550.local:80)"),
]

OPTIONAL_UNITS = {u for u, _, _ in SERVICES if u != "mpd"}
OPTIONAL_AUDIO_UNITS = sorted(OPTIONAL_UNITS - {"lemina-wifi-portal"})


def read_text(path: str, default: str = "") -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return default


def atomic_write(path: str, content: str, mode: int = 0o644) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(content)
    os.chmod(tmp, mode)
    os.replace(tmp, path)


def validate_settings(raw: dict[str, Any]) -> dict[str, Any]:
    s = dict(DEFAULT_SETTINGS)
    if not isinstance(raw, dict):
        return s
    for k in ("output_mode", "dsd_mode", "cpu_governor", "replaygain"):
        v = str(raw.get(k, s[k])).strip()
        if v in ALLOWLIST[k]:
            s[k] = v
    for k in ("max_sample_rate", "audio_buffer_size_kb", "alsa_buffer_time_us", "alsa_period_time_us", "crossfade_sec"):
        try:
            v = int(raw.get(k, s[k]))
            if v in ALLOWLIST[k]:
                s[k] = v
        except (TypeError, ValueError):
            pass
    for k in (
        "bit_perfect",
        "mqa_passthrough",
        "thesycon_dsd_workaround",
        "usb_autosuspend_off",
        "irq_isolation",
        "bluetooth_off",
        "gapless",
    ):
        if k in raw:
            s[k] = bool(raw[k])
    preset = str(raw.get("preset", s["preset"])).strip()[:48]
    s["preset"] = re.sub(r"[^a-zA-Z0-9_-]", "", preset) or "custom"
    # Safety contract: MQA Passthrough requires untouched Bit-Perfect bitstream
    if s["mqa_passthrough"]:
        s["bit_perfect"] = True
        s["max_sample_rate"] = 0
    if s["bit_perfect"]:
        s["replaygain"] = "off"
        s["crossfade_sec"] = 0
    if s["alsa_period_time_us"] > s["alsa_buffer_time_us"] // 2:
        s["alsa_period_time_us"] = min(50000, s["alsa_buffer_time_us"] // 4)
    return s


def _first_playback_card() -> tuple[str, str]:
    """Auto-detect onboard/HDMI/Optical card cleanly for both ARM64 SBCs (T550) and x86_64 PCs (N100)."""
    fallback = None
    for card_dir in sorted(glob.glob("/proc/asound/card[0-9]*")):
        cid = read_text(os.path.join(card_dir, "id"))
        if not cid:
            continue
        if not os.path.exists(os.path.join(card_dir, "pcm0p")):
            continue
        if cid == "MESONG12A":
            return ("hw:CARD=MESONG12A,DEV=0", "OPTICAL_SPDIF_HDMI")
        if fallback is None:
            fallback = (f"hw:CARD={cid},DEV=0", "SYSTEM_AUDIO")
    return fallback or ("hw:0,0", "AUTO")


def resolve_hw_device(output_mode: str) -> tuple[str, str]:
    default_hw, default_mode = _first_playback_card()
    env_txt = read_text(AUDIO_ENV)
    m_hw = re.search(r'LEMINA_HW_DEV="([^"]+)"', env_txt)
    m_mode = re.search(r'LEMINA_DAC_MODE="([^"]+)"', env_txt)
    if m_hw:
        default_hw = m_hw.group(1)
    if m_mode:
        default_mode = m_mode.group(1)

    if output_mode == "optical_spdif":
        if os.path.exists("/proc/asound/MESONG12A"):
            return ("hw:CARD=MESONG12A,DEV=0", "OPTICAL_SPDIF_HDMI")
        return (default_hw, "OPTICAL_SPDIF")

    # Check if USB DAC exists
    for card_dir in sorted(glob.glob("/proc/asound/card[0-9]*")):
        cid = read_text(os.path.join(card_dir, "id"))
        if cid and cid != "MESONG12A" and os.path.exists(os.path.join(card_dir, "usbid")):
            return (f"hw:CARD={cid},DEV=0", "USB_DAC")

    if output_mode == "usb_only":
        return (default_hw, default_mode)
    return (default_hw, default_mode)


def render_mpd_conf(s: dict[str, Any]) -> str:
    hw_dev, _ = resolve_hw_device(s["output_mode"])
    mixer_type = "none" if s["bit_perfect"] else "software"
    max_sr = int(s["max_sample_rate"])
    # optical_safe sets bit_perfect=True with max_sample_rate=96000 -> allow soxr downsampling if >96kHz
    auto_flag = "no" if (s["bit_perfect"] and max_sr == 0) else "yes"
    dop_flag = "yes" if s["dsd_mode"] == "dop" else "no"
    thesycon_flag = "yes" if s["thesycon_dsd_workaround"] else "no"
    gapless_flag = "yes" if s["gapless"] else "no"
    vol_norm = "no"
    replaygain = "off" if s["bit_perfect"] else s["replaygain"]

    extra_lines = [
        f'    buffer_time         "{s["alsa_buffer_time_us"]}"',
        f'    period_time         "{s["alsa_period_time_us"]}"',
    ]
    if s["dsd_mode"] in ("dop", "native"):
        extra_lines.append(f'    dop                 "{dop_flag}"')
    if s["thesycon_dsd_workaround"]:
        extra_lines.append(f'    thesycon_dsd_workaround "{thesycon_flag}"')

    if max_sr > 0:
        rates = [44100, 48000, 88200, 96000, 176400, 192000, 352800, 384000]
        allowed = " ".join(f"{r}:*:*" for r in rates if r <= max_sr)
        if allowed:
            extra_lines.append(f'    allowed_formats     "{allowed}"')

    resampler_block = ""
    if (not s["bit_perfect"]) or max_sr > 0:
        resampler_block = '\nresampler {\n    plugin              "soxr"\n    quality             "very high"\n}\n'

    extra_str = "\n".join(extra_lines)
    zname = platform.node() or "LEMINA"
    return f"""# Auto-managed by lemina-audio-ctl.py (UAPP Pure Digital Engine)
music_directory         "/var/lib/mpd/music"
playlist_directory      "/var/lib/mpd/playlists"
db_file                 "/var/lib/mpd/tag_cache"
log_file                "syslog"
pid_file                "/run/mpd/pid"
state_file              "/var/lib/mpd/state"
sticker_file            "/var/lib/mpd/sticker.sql"
filesystem_charset      "UTF-8"
metadata_to_use         "artist,album,albumartist,title,track,name,genre,date,composer,performer,conductor,work,disc,comment,label"

user                    "mpd"
bind_to_address         "0.0.0.0"
bind_to_address         "/run/mpd/socket"
port                    "6600"
restore_paused          "yes"
auto_update             "no"
follow_outside_symlinks "yes"
follow_inside_symlinks  "yes"
replaygain              "{replaygain}"
volume_normalization    "{vol_norm}"
gapless_mp3_playback    "{gapless_flag}"
zeroconf_enabled        "yes"
zeroconf_name           "{zname}"
max_output_buffer_size  "65536"

decoder {{
    plugin              "wildmidi"
    enabled             "no"
}}

audio_output {{
    type                "alsa"
    name                "LEMINA-4 Bit-Perfect Digital Transport"
    device              "{hw_dev}"
    mixer_type          "{mixer_type}"
    auto_resample       "{auto_flag}"
    auto_channels       "{auto_flag}"
    auto_format         "{auto_flag}"
{extra_str}
}}
{resampler_block}
audio_buffer_size       "{s["audio_buffer_size_kb"]}"
max_connections         "30"
"""


def parse_dac_capabilities() -> list[dict[str, Any]]:
    caps: list[dict[str, Any]] = []
    for card_dir in sorted(glob.glob("/proc/asound/card[0-9]*")):
        cid = read_text(os.path.join(card_dir, "id"))
        if not cid:
            continue
        is_usb = os.path.isfile(os.path.join(card_dir, "usbid"))
        stream_txt = read_text(os.path.join(card_dir, "stream0"))
        rates: list[int] = []
        formats: list[str] = []
        if stream_txt:
            for m in re.finditer(r"Rates:\s*([^\n]+)", stream_txt):
                for num in re.findall(r"\d+", m.group(1)):
                    val = int(num)
                    if val not in rates:
                        rates.append(val)
            for m in re.finditer(r"Format:\s*([^\n]+)", stream_txt):
                fmt = m.group(1).strip()
                if fmt and fmt not in formats:
                    formats.append(fmt)
        elif cid == "MESONG12A":
            rates = [44100, 48000, 88200, 96000, 176400, 192000]
            formats = ["S16_LE", "S24_LE"]
        caps.append({
            "card_id": cid,
            "is_usb": is_usb,
            "usbid": read_text(os.path.join(card_dir, "usbid")) if is_usb else "",
            "rates_hz": sorted(rates),
            "formats": formats,
        })
    return caps


def collect_telemetry() -> dict[str, Any]:
    services = []
    for unit, label, desc in SERVICES:
        res = subprocess.run(["systemctl", "is-active", f"{unit}.service"], capture_output=True, text=True)
        st = res.stdout.strip() or "inactive"
        en_res = subprocess.run(["systemctl", "is-enabled", f"{unit}.service"], capture_output=True, text=True)
        en_txt = en_res.stdout.strip()
        enabled = en_txt in {"enabled", "enabled-runtime", "static", "linked"}
        services.append({
            "unit": unit,
            "label": label,
            "desc": desc,
            "status": st,
            "active": st == "active",
            "enabled": enabled,
            "core": unit == "mpd",
            "optional": unit in OPTIONAL_UNITS,
        })

    # Active ALSA holder
    alsa_owner = ""
    pcm_devs = glob.glob("/dev/snd/pcm*p")
    if pcm_devs:
        res = subprocess.run(["fuser", *pcm_devs], capture_output=True, text=True)
        pids = (res.stdout + " " + res.stderr).split()
        for tok in pids:
            if tok.isdigit():
                comm = read_text(f"/proc/{tok}/comm")
                if comm:
                    alsa_owner = comm
                    break

    # CPU & Jitter sysfs
    gov = read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", "unknown")
    avail_gov = read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_available_governors", "").split()
    freq_khz_raw = read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq", "0")
    freq_mhz = round(int(freq_khz_raw) / 1000) if freq_khz_raw.isdigit() and int(freq_khz_raw) > 0 else None
    usb_autosuspend = read_text("/sys/module/usbcore/parameters/autosuspend", "")

    xhci_irq = ""
    net_irq = ""
    for irq_dir in sorted(glob.glob("/proc/irq/[0-9]*")):
        num = os.path.basename(irq_dir)
        line = ""
        try:
            with open("/proc/interrupts", "r", encoding="utf-8", errors="replace") as fh:
                for ln in fh:
                    if ln.lstrip().startswith(f"{num}:"):
                        line = ln
                        break
        except OSError:
            pass
        if not line:
            continue
        if re.search(r"xhci|usb", line, re.I) and not xhci_irq:
            xhci_irq = read_text(os.path.join(irq_dir, "smp_affinity_list"))
        elif re.search(r"eth0|dwmac|ffe03000", line, re.I) and not net_irq:
            net_irq = read_text(os.path.join(irq_dir, "smp_affinity_list"))

    settings = dict(DEFAULT_SETTINGS)
    if os.path.isfile(SETTINGS_FILE):
        try:
            settings = validate_settings(json.loads(read_text(SETTINGS_FILE, "{}")))
        except json.JSONDecodeError:
            pass

    # Refresh USB topology snapshot if script exists
    if os.path.isfile("/usr/local/bin/lemina-usb-topology.sh"):
        subprocess.run(["/usr/local/bin/lemina-usb-topology.sh"], capture_output=True)

    topo = {}
    if os.path.isfile(TOPO_JSON):
        try:
            topo = json.loads(read_text(TOPO_JSON, "{}"))
        except json.JSONDecodeError:
            topo = {}

    payload = {
        "updated_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "services": services,
        "alsa_owner": alsa_owner,
        "alsa_idle": not bool(alsa_owner),
        "dac_capabilities": parse_dac_capabilities(),
        "usb_topology": topo,
        "hardware": {
            "cpu_governor": gov,
            "available_governors": avail_gov,
            "cpu_freq_mhz": freq_mhz,
            "usb_autosuspend": usb_autosuspend,
            "xhci_irq_cpu": xhci_irq,
            "net_irq_cpu": net_irq,
        },
        "audio_settings": settings,
    }
    atomic_write(RUNTIME_FILE, json.dumps(payload, ensure_ascii=False, indent=2), mode=0o644)
    return payload


def apply_request() -> None:
    if not os.path.isfile(REQ_FILE):
        collect_telemetry()
        return
    try:
        raw = json.loads(read_text(REQ_FILE, "{}"))
    except json.JSONDecodeError:
        raw = {}

    s = validate_settings(raw)
    atomic_write(SETTINGS_FILE, json.dumps(s, ensure_ascii=False, indent=2), mode=0o644)

    # 1. CPU Governor
    for g in glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_governor"):
        try:
            with open(g, "w", encoding="utf-8") as fh:
                fh.write(s["cpu_governor"])
        except OSError:
            pass

    # 2. USB Autosuspend
    try:
        with open("/sys/module/usbcore/parameters/autosuspend", "w", encoding="utf-8") as fh:
            fh.write("-1" if s["usb_autosuspend_off"] else "2")
    except OSError:
        pass
    for ctrl in glob.glob("/sys/bus/usb/devices/*/power/control"):
        try:
            with open(ctrl, "w", encoding="utf-8") as fh:
                fh.write("on" if s["usb_autosuspend_off"] else "auto")
        except OSError:
            pass

    # 3. IRQ isolation & Bluetooth
    if s["irq_isolation"] and os.path.isfile("/usr/local/bin/lemina-audio-rt.sh"):
        subprocess.run(["/usr/local/bin/lemina-audio-rt.sh"], capture_output=True)
    if shutil.which("rfkill"):
        cmd = ["rfkill", "block" if s["bluetooth_off"] else "unblock", "bluetooth"]
        subprocess.run(cmd, capture_output=True)

    # 4. Update MPD configuration cleanly if changed
    new_conf = render_mpd_conf(s)
    old_conf = read_text(MPD_CONF)
    if new_conf.strip() != old_conf.strip():
        if os.path.isfile(MPD_CONF) and not os.path.isfile(MPD_CONF + ".lemina-orig"):
            shutil.copy2(MPD_CONF, MPD_CONF + ".lemina-orig")
        atomic_write(MPD_CONF, new_conf, mode=0o644)
        subprocess.run(["systemctl", "restart", "mpd.service"], capture_output=True)
    if os.path.isfile(REQ_FILE):
        try:
            os.remove(REQ_FILE)
        except OSError:
            pass

    # 5. Live crossfade update via mpc
    if shutil.which("mpc"):
        subprocess.run(["mpc", "-h", "127.0.0.1", "crossfade", str(s["crossfade_sec"])], capture_output=True)

    collect_telemetry()


ALLOWED_UNITS = {u for u, _, _ in SERVICES}


def handle_service_action() -> None:
    if not os.path.isfile(SERVICE_ACTION_REQ):
        return
    raw_txt = read_text(SERVICE_ACTION_REQ, "{}")
    try:
        os.remove(SERVICE_ACTION_REQ)
    except OSError:
        pass
    try:
        req = json.loads(raw_txt)
    except json.JSONDecodeError:
        return
    unit = str(req.get("unit", "")).strip()
    action = str(req.get("action", "")).strip()
    if action == "rescan_storage":
        if os.path.isfile("/usr/local/bin/lemina-usb-music.sh"):
            subprocess.run(["/usr/local/bin/lemina-usb-music.sh", "scan"], capture_output=True)
        else:
            subprocess.run(["mpc", "-h", "127.0.0.1", "update"], capture_output=True)
        collect_telemetry()
        return
    if action == "eco_standby":
        for opt in sorted(OPTIONAL_UNITS):
            subprocess.run(["systemctl", "disable", "--now", f"{opt}.service"], capture_output=True)
        collect_telemetry()
        return
    if action == "enable_all_endpoints":
        for opt in OPTIONAL_AUDIO_UNITS:
            subprocess.run(["systemctl", "enable", "--now", f"{opt}.service"], capture_output=True)
        collect_telemetry()
        return
    if action == "system_poweroff":
        subprocess.run(["systemctl", "stop", "mpd.service"], capture_output=True)
        subprocess.run(["sync"], capture_output=True)
        if shutil.which("systemd-run"):
            res = subprocess.run(
                [
                    "systemd-run",
                    "--no-block",
                    "--on-active=1s",
                    "--timer-property=AccuracySec=200ms",
                    "/usr/bin/systemctl",
                    "poweroff",
                    "--no-block",
                ],
                capture_output=True,
            )
            if res.returncode == 0:
                return
        subprocess.run(["systemctl", "poweroff", "--no-block"], capture_output=True)
        return
    if unit not in ALLOWED_UNITS or action not in {"restart", "claim", "enable", "disable"}:
        return
    if action == "enable":
        if unit in OPTIONAL_UNITS:
            subprocess.run(["systemctl", "enable", "--now", f"{unit}.service"], capture_output=True)
        collect_telemetry()
        return
    if action == "disable":
        if unit in OPTIONAL_UNITS:
            subprocess.run(["systemctl", "disable", "--now", f"{unit}.service"], capture_output=True)
        collect_telemetry()
        return
    if action == "claim" and os.path.isfile("/usr/local/bin/lemina-audio-arbiter.sh"):
        subprocess.run(["/usr/local/bin/lemina-audio-arbiter.sh", unit], capture_output=True)
    elif action == "claim":
        for other in sorted(ALLOWED_UNITS - {unit, "mpd", "lemina-wifi-portal"}):
            act_chk = subprocess.run(["systemctl", "is-active", "--quiet", f"{other}.service"], capture_output=True)
            if act_chk.returncode == 0:
                subprocess.run(["systemctl", "restart", f"{other}.service"], capture_output=True)
        subprocess.run(["systemctl", "restart", f"{unit}.service"], capture_output=True)
    else:
        subprocess.run(["systemctl", "restart", f"{unit}.service"], capture_output=True)
    collect_telemetry()


def main() -> None:
    p = argparse.ArgumentParser(description="LEMINA-4 Audio Engine & Telemetry Controller")
    p.add_argument("--telemetry", action="store_true")
    p.add_argument("--apply", action="store_true")
    p.add_argument("--service-action", action="store_true")
    args = p.parse_args()
    if args.apply:
        apply_request()
    elif args.service_action:
        handle_service_action()
    else:
        collect_telemetry()


if __name__ == "__main__":
    main()
