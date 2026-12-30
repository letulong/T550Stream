#!/usr/bin/env python3
"""LEMINA RELAX v3 — Authenticated, Read-Only Audiophile Control Center.
Pure Python 3 standard library. Zero external deps, zero writes to music_root,
zero shell exec, strict MPD allowlist, strict realpath jail.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import glob
import hashlib
import hmac
import http.cookies
import ipaddress
import json
import mimetypes
import os
import platform
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

try:
    from streaming_hub import RADIO_STATIONS, StreamingHub, resolve_spotify_oembed  # type: ignore
except ImportError:
    RADIO_STATIONS = []
    StreamingHub = None  # type: ignore
    resolve_spotify_oembed = lambda _u: None  # noqa: E731

try:
    from library_indexer import LibraryIndexer  # type: ignore
except ImportError:
    LibraryIndexer = None  # type: ignore

try:
    from container_parser import iter_sacd_plain_dsf_stream, parse_cue_sheet, parse_sacd_iso  # type: ignore
except ImportError:
    iter_sacd_plain_dsf_stream = None  # type: ignore
    parse_cue_sheet = None  # type: ignore
    parse_sacd_iso = None  # type: ignore

try:
    from metadata_hub import MetadataHub  # type: ignore
except ImportError:
    MetadataHub = None  # type: ignore

try:
    import mutagen  # type: ignore
except ImportError:
    mutagen = None

AUDIO_EXTS = {
    ".flac": "audio/flac",
    ".wav": "audio/wav",
    ".aiff": "audio/aiff",
    ".aif": "audio/aiff",
    ".m4a": "audio/mp4",
    ".m4b": "audio/mp4",
    ".mp4": "audio/mp4",
    ".mp3": "audio/mpeg",
    ".ogg": "audio/ogg",
    ".opus": "audio/opus",
    ".aac": "audio/aac",
    ".ape": "audio/x-ape",
    ".wv": "audio/x-wavpack",
    ".dsf": "audio/x-dsf",
    ".dff": "audio/x-dff",
    ".wma": "audio/x-ms-wma",
    ".tta": "audio/x-tta",
    ".tak": "audio/x-tak",
    ".mpc": "audio/x-musepack",
    ".dts": "audio/vnd.dts",
    ".ac3": "audio/ac3",
    ".mka": "audio/x-matroska",
}

COVER_NAMES = (
    "cover.jpg", "cover.jpeg", "cover.png", "cover.webp",
    "folder.jpg", "folder.jpeg", "folder.png", "folder.webp",
    "front.jpg", "front.jpeg", "front.png", "front.webp",
    "album.jpg", "albumart.jpg", "booklet.jpg",
)
COVER_SUBDIRS = ("artwork", "scans", "cover", "covers", "art", "booklet")

MIME_BY_EXT = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".json": "application/json; charset=utf-8",
    ".webmanifest": "application/manifest+json; charset=utf-8",
    ".ico": "image/x-icon",
}

SKIP_DIRS = {"$RECYCLE.BIN", "System Volume Information", ".fiio"}
SESSION_COOKIE = "lemina_session"
SESSION_TTL_SEC = 30 * 24 * 3600

DEFAULT_AUDIO_SETTINGS: dict[str, Any] = {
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

ALLOWED_SERVICE_UNITS = {
    "mpd",
    "networkaudiod",
    "shairport-sync",
    "roonbridge",
    "librespot",
    "gmediarender",
    "squeezelite",
    "lemina-wifi-portal",
}

AUDIO_ALLOWLIST = {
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


def mpd_escape(val: str) -> str:
    return val.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")


def safe_playlist_name(name: str) -> str | None:
    clean = name.strip()
    if not clean or len(clean) > 80 or "/" in clean or "\\" in clean or ".." in clean or "\x00" in clean:
        return None
    if clean.startswith("."):
        return None
    return clean


def safe_rel_path(music_root: str, rel: str) -> str | None:
    """Resolve `rel` strictly inside `music_root`, rejecting traversal/symlinks escaping."""
    if not rel or "\x00" in rel:
        return None
    rel_clean = rel.lstrip("/").replace("\\", "/")
    if any(part == ".." for part in rel_clean.split("/")):
        return None
    root_real = os.path.realpath(music_root)
    candidate = os.path.realpath(os.path.join(root_real, rel_clean))
    if candidate == root_real or not candidate.startswith(root_real + os.sep):
        return None
    return candidate


def safe_mpd_uri(music_root: str, uri: str) -> str | None:
    """Validate regular track/folder paths AND MPD CUE virtual tracks (`album/disc.cue/track0001`)."""
    if not uri or "\x00" in uri:
        return None
    rel_clean = uri.lstrip("/").replace("\\", "/")
    if re.search(r"/track\d{1,4}$", rel_clean):
        parent_rel = rel_clean.rsplit("/", 1)[0]
        parent_full = safe_rel_path(music_root, parent_rel)
        if parent_full and os.path.isfile(parent_full):
            return parent_full
    return safe_rel_path(music_root, rel_clean)


def _read_text(path: str, default: str = "") -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().strip().replace("\x00", "")
    except OSError:
        return default


def validate_audio_settings(raw: dict[str, Any]) -> dict[str, Any]:
    s = dict(DEFAULT_AUDIO_SETTINGS)
    if not isinstance(raw, dict):
        return s
    for k in ("output_mode", "dsd_mode", "cpu_governor", "replaygain"):
        v = str(raw.get(k, s[k])).strip()
        if v in AUDIO_ALLOWLIST[k]:
            s[k] = v
    for k in ("max_sample_rate", "audio_buffer_size_kb", "alsa_buffer_time_us", "alsa_period_time_us", "crossfade_sec"):
        try:
            v = int(raw.get(k, s[k]))
            if v in AUDIO_ALLOWLIST[k]:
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
    preset = re.sub(r"[^a-zA-Z0-9_-]", "", str(raw.get("preset", s["preset"])).strip()[:48])
    s["preset"] = preset or "custom"
    if s["mqa_passthrough"]:
        s["bit_perfect"] = True
        s["max_sample_rate"] = 0
    if s["bit_perfect"]:
        s["replaygain"] = "off"
        s["crossfade_sec"] = 0
    if s["alsa_period_time_us"] > s["alsa_buffer_time_us"] // 2:
        s["alsa_period_time_us"] = min(50000, s["alsa_buffer_time_us"] // 4)
    return s


DSD_RATE_MAP = {
    2822400: "DSD64",
    5644800: "DSD128",
    11289600: "DSD256",
    22579200: "DSD512",
    45158400: "DSD1024",
}

LOSSY_EXTS = {".mp3", ".ogg", ".opus", ".aac", ".wma", ".mpc"}

_FILE_ANALYSIS_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}
_ANALYSIS_CACHE_LOCK = threading.Lock()


def _detect_mp4_codec_fast(full_path: str) -> str | None:
    """Scan initial MP4 header boxes to distinguish Apple Lossless (`alac`) vs AAC (`mp4a`)."""
    try:
        with open(full_path, "rb") as fh:
            head = fh.read(16384)
        if b"alac" in head:
            return "ALAC"
        if b"mp4a" in head:
            return "AAC"
    except OSError:
        pass
    return None


def _inspect_dsf_dff_header(full_path: str, ext_l: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        with open(full_path, "rb") as fh:
            head = fh.read(96)
        if ext_l == ".dsf" and len(head) >= 80 and head[:4] == b"DSD ":
            # DSF 'fmt ' chunk starts around offset 28: 'fmt '(4) + size(8) + ver(4) + fmt_id(4) + ch_type(4) + ch_num(4) + freq(4) + bps(4) + sample_cnt(8)
            fmt_pos = head.find(b"fmt ", 12)
            if fmt_pos != -1 and fmt_pos + 44 <= len(head):
                ch = int.from_bytes(head[fmt_pos + 24:fmt_pos + 28], "little")
                sr = int.from_bytes(head[fmt_pos + 28:fmt_pos + 32], "little")
                bps = int.from_bytes(head[fmt_pos + 32:fmt_pos + 36], "little")
                samples = int.from_bytes(head[fmt_pos + 36:fmt_pos + 44], "little")
                if sr > 0:
                    out["sample_rate"] = sr
                    out["bits_per_sample"] = bps or 1
                    out["channels"] = ch or 2
                    out["codec"] = DSD_RATE_MAP.get(sr, "DSD")
                    if samples > 0:
                        out["duration"] = round(samples / sr, 2)
        elif ext_l == ".dff" and head[:4] == b"FRM8":
            fs_pos = head.find(b"FS  ", 12)
            if fs_pos != -1 and fs_pos + 16 <= len(head):
                sr = int.from_bytes(head[fs_pos + 12:fs_pos + 16], "big")
                if sr > 0:
                    out["sample_rate"] = sr
                    out["bits_per_sample"] = 1
                    out["codec"] = DSD_RATE_MAP.get(sr, "DSD")
    except OSError:
        pass
    return out


def _inspect_wav_header(full_path: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    try:
        with open(full_path, "rb") as fh:
            head = fh.read(128)
        if len(head) >= 44 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
            fmt_pos = head.find(b"fmt ", 12)
            if fmt_pos != -1 and fmt_pos + 24 <= len(head):
                audio_fmt = int.from_bytes(head[fmt_pos + 8:fmt_pos + 10], "little")
                ch = int.from_bytes(head[fmt_pos + 10:fmt_pos + 12], "little")
                sr = int.from_bytes(head[fmt_pos + 12:fmt_pos + 16], "little")
                bps = int.from_bytes(head[fmt_pos + 22:fmt_pos + 24], "little")
                out["channels"] = ch or 2
                out["sample_rate"] = sr or None
                out["bits_per_sample"] = bps or None
                out["is_float"] = audio_fmt == 3
                out["codec"] = "PCM WAV Float" if audio_fmt == 3 else "PCM WAV"
    except OSError:
        pass
    return out


def inspect_flac_mqa(full_path: str) -> dict[str, Any]:
    """Read FLAC VORBIS_COMMENT metadata block without loading audio frames."""
    empty = {"is_mqa": False, "mqa_type": None, "mqa_orig_rate": None, "tags": {}, "stream_info": {}}
    if not full_path or not full_path.lower().endswith(".flac") or not os.path.isfile(full_path):
        return empty
    result = dict(empty)
    tags: dict[str, str] = {}
    stream_info: dict[str, Any] = {}
    try:
        with open(full_path, "rb") as fh:
            if fh.read(4) != b"fLaC":
                return empty
            total_read = 4
            while total_read < 262144:
                hdr = fh.read(4)
                if len(hdr) < 4:
                    break
                total_read += 4
                is_last = bool(hdr[0] & 0x80)
                btype = hdr[0] & 0x7F
                blen = int.from_bytes(hdr[1:4], "big")
                if blen <= 0 or total_read + blen > 262144:
                    break
                if btype == 0 and blen >= 34:  # STREAMINFO
                    si = fh.read(blen)
                    total_read += len(si)
                    if len(si) >= 18:
                        val = int.from_bytes(si[10:18], "big")
                        sr = (val >> 44) & 0xFFFFF
                        ch = ((val >> 41) & 0x7) + 1
                        bps = ((val >> 36) & 0x1F) + 1
                        samples = val & 0xFFFFFFFFF
                        if sr > 0:
                            stream_info = {
                                "sample_rate": sr,
                                "channels": ch,
                                "bits_per_sample": bps,
                                "duration": round(samples / sr, 2) if samples > 0 else None,
                                "codec": "FLAC",
                            }
                elif btype == 4:  # VORBIS_COMMENT
                    data = fh.read(blen)
                    total_read += len(data)
                    pos = 0
                    if pos + 4 <= len(data):
                        vlen = int.from_bytes(data[pos:pos + 4], "little")
                        pos += 4 + vlen
                    if pos + 4 <= len(data):
                        cnt = min(512, int.from_bytes(data[pos:pos + 4], "little"))
                        pos += 4
                        for _ in range(cnt):
                            if pos + 4 > len(data):
                                break
                            clen = int.from_bytes(data[pos:pos + 4], "little")
                            pos += 4
                            if clen < 0 or pos + clen > len(data):
                                break
                            item = data[pos:pos + clen].decode("utf-8", errors="replace")
                            pos += clen
                            if "=" in item:
                                k, v = item.split("=", 1)
                                uk = k.strip().upper()
                                val = v.strip()
                                if uk in tags and val and val not in tags[uk]:
                                    tags[uk] = f"{tags[uk]}, {val}"
                                else:
                                    tags[uk] = val
                        enc = tags.get("MQAENCODER", "")
                        orig = tags.get("ORIGINALSAMPLERATE", "") or tags.get("ORIG_SAMPLERATE", "")
                        studio_tag = tags.get("MQASTUDIO", "")
                        combined = " ".join(
                            tags.get(k, "") for k in ("MQAENCODER", "ENCODER", "COMMENT", "DESCRIPTION")
                        )
                        if enc or studio_tag or re.search(r"\bMQA\b", combined, re.I):
                            result["is_mqa"] = True
                            is_studio = bool(re.search(r"studio|auth|2\.0", enc + " " + studio_tag, re.I)) or tags.get("MQASTUDIO") == "1"
                            result["mqa_type"] = "MQA Studio" if is_studio else "MQA"
                            m_sr = re.search(r"(\d{5,6})", orig)
                            if m_sr:
                                result["mqa_orig_rate"] = int(m_sr.group(1))
                else:
                    fh.seek(blen, os.SEEK_CUR)
                    total_read += blen
                if is_last or (tags and stream_info):
                    break
    except OSError:
        return empty
    result["tags"] = tags
    result["stream_info"] = stream_info
    return result


def inspect_audio_file(full_path: str, fast: bool = False) -> dict[str, Any]:
    """Deep-inspect an audio file using mutagen (when present) + fast binary header parsers."""
    empty: dict[str, Any] = {
        "corrupt": False,
        "codec": None,
        "is_lossy": None,
        "is_float": False,
        "sample_rate": None,
        "bits_per_sample": None,
        "channels": None,
        "bitrate_kbps": None,
        "duration": None,
        "is_mqa": False,
        "mqa_type": None,
        "mqa_orig_rate": None,
        "tags": {},
    }
    if not full_path or not os.path.isfile(full_path):
        return empty
    try:
        st = os.stat(full_path)
    except OSError:
        return empty
    if st.st_size == 0:
        return {**empty, "corrupt": True}

    cache_key = (full_path, int(st.st_mtime_ns), int(st.st_size))
    with _ANALYSIS_CACHE_LOCK:
        cached = _FILE_ANALYSIS_CACHE.get(cache_key)
        if cached is not None:
            return dict(cached)

    info = dict(empty)
    ext_l = os.path.splitext(full_path)[1].lower()
    if fast:
        if ext_l in LOSSY_EXTS:
            info["is_lossy"] = True
        elif ext_l in (".flac", ".wav", ".aiff", ".aif", ".ape", ".wv", ".dsf", ".dff", ".tta", ".tak"):
            info["is_lossy"] = False
        return info
    tags: dict[str, str] = {}

    if ext_l == ".flac":
        fl = inspect_flac_mqa(full_path)
        info["is_mqa"] = fl["is_mqa"]
        info["mqa_type"] = fl["mqa_type"]
        info["mqa_orig_rate"] = fl["mqa_orig_rate"]
        tags.update(fl.get("tags") or {})
        si = fl.get("stream_info") or {}
        for k in ("sample_rate", "bits_per_sample", "channels", "duration", "codec"):
            if si.get(k):
                info[k] = si[k]
        info["is_lossy"] = False
    elif ext_l in (".dsf", ".dff"):
        dh = _inspect_dsf_dff_header(full_path, ext_l)
        info.update({k: v for k, v in dh.items() if v is not None})
        info["is_lossy"] = False
    elif ext_l == ".wav":
        wh = _inspect_wav_header(full_path)
        info.update({k: v for k, v in wh.items() if v is not None})
        info["is_lossy"] = False
    elif ext_l in (".m4a", ".mp4", ".m4b"):
        c = _detect_mp4_codec_fast(full_path)
        if c:
            info["codec"] = c
            info["is_lossy"] = (c == "AAC")

    if mutagen is not None and not fast:
        try:
            mf = mutagen.File(full_path, easy=False)
            if mf is not None and getattr(mf, "info", None) is not None:
                mi = mf.info
                if getattr(mi, "sample_rate", None) and not info["sample_rate"]:
                    info["sample_rate"] = int(mi.sample_rate)
                if getattr(mi, "bits_per_sample", None) and not info["bits_per_sample"]:
                    info["bits_per_sample"] = int(mi.bits_per_sample)
                if getattr(mi, "channels", None) and not info["channels"]:
                    info["channels"] = int(mi.channels)
                if getattr(mi, "length", None) and mi.length > 0 and not info["duration"]:
                    info["duration"] = round(float(mi.length), 2)
                if getattr(mi, "bitrate", None) and mi.bitrate > 0:
                    info["bitrate_kbps"] = round(int(mi.bitrate) / 1000)
                codec_str = str(getattr(mi, "codec", "") or getattr(mi, "codec_name", "") or type(mi).__name__).upper()
                if "ALAC" in codec_str:
                    info["codec"] = "ALAC"
                    info["is_lossy"] = False
                elif "AAC" in codec_str or "MP4AUDIO" in codec_str and ext_l in (".m4a", ".mp4", ".aac"):
                    if info["codec"] != "ALAC":
                        info["codec"] = info["codec"] or "AAC"
                        info["is_lossy"] = True if info["codec"] == "AAC" else info["is_lossy"]
                elif "DSF" in codec_str or "DSDIFF" in codec_str:
                    sr_val = info.get("sample_rate") or 0
                    info["codec"] = DSD_RATE_MAP.get(sr_val, "DSD")
                    info["is_lossy"] = False
                elif not info["codec"] and codec_str:
                    info["codec"] = codec_str.replace("INFO", "").strip() or None

                if getattr(mf, "tags", None):
                    for tk, tv in mf.tags.items():
                        key_s = str(tk)
                        val_s = ""
                        if isinstance(tv, list):
                            val_s = ", ".join(str(x).strip() for x in tv if str(x).strip())
                        elif hasattr(tv, "text"):
                            val_s = ", ".join(str(x).strip() for x in tv.text if str(x).strip())
                        else:
                            val_s = str(tv).strip()
                        if not val_s:
                            continue
                        norm_k = key_s.upper()
                        if norm_k.startswith("TXXX:"):
                            norm_k = norm_k.split(":", 1)[1].strip()
                        elif norm_k.startswith("----:COM.APPLE.ITUNES:"):
                            norm_k = norm_k.split(":", 2)[2].strip()
                        tags.setdefault(norm_k, val_s)
                    enc = tags.get("MQAENCODER", "")
                    orig = tags.get("ORIGINALSAMPLERATE", "") or tags.get("ORIG_SAMPLERATE", "")
                    if enc or tags.get("MQASTUDIO"):
                        info["is_mqa"] = True
                        info["mqa_type"] = "MQA Studio" if (re.search(r"studio|auth|2\.0", enc, re.I) or tags.get("MQASTUDIO") == "1") else "MQA"
                        m_sr = re.search(r"(\d{5,6})", orig)
                        if m_sr:
                            info["mqa_orig_rate"] = int(m_sr.group(1))
        except Exception:
            if st.st_size < 128:
                info["corrupt"] = True

    if info["is_lossy"] is None and ext_l in LOSSY_EXTS:
        info["is_lossy"] = True
    elif info["is_lossy"] is None and ext_l in (".flac", ".wav", ".aiff", ".aif", ".ape", ".wv", ".dsf", ".dff", ".tta", ".tak"):
        info["is_lossy"] = False

    if not info["bitrate_kbps"] and info["duration"] and info["duration"] > 0:
        info["bitrate_kbps"] = round((st.st_size * 8) / (info["duration"] * 1000))
    info["tags"] = tags

    if not fast:
        with _ANALYSIS_CACHE_LOCK:
            if len(_FILE_ANALYSIS_CACHE) > 4096:
                _FILE_ANALYSIS_CACHE.clear()
            _FILE_ANALYSIS_CACHE[cache_key] = dict(info)
    return info


def parse_audio_format(fmt: str, ext: str = "", deep_meta: dict[str, Any] | None = None) -> dict[str, Any]:
    ext_l = ext.lower()
    dm = deep_meta or {}
    codec = dm.get("codec") or ""
    is_lossy_flag = dm.get("is_lossy")
    if is_lossy_flag is None:
        is_lossy_flag = ext_l in LOSSY_EXTS and codec != "ALAC"

    parts = fmt.split(":") if fmt else []
    if fmt and fmt.lower().startswith("dsd"):
        ch = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else (dm.get("channels") or 2)
        tag = parts[0].upper()
        return {
            "raw": fmt, "sample_rate": dm.get("sample_rate"), "bit_depth": 1, "channels": ch,
            "is_float": False, "codec": tag, "badge": tag, "label": f"{tag} • {ch}ch", "tier": "DSD",
        }

    sr = None
    bd = None
    ch = None
    is_float = bool(dm.get("is_float", False))
    if len(parts) >= 1 and parts[0].isdigit():
        sr = int(parts[0])
    if len(parts) >= 2:
        if parts[1].isdigit():
            bd = int(parts[1])
        elif parts[1].lower() in ("f", "float", "f32"):
            bd = 32
            is_float = True
    if len(parts) >= 3 and parts[2].isdigit():
        ch = int(parts[2])

    sr = sr or dm.get("sample_rate")
    bd = bd or dm.get("bits_per_sample")
    ch = ch or dm.get("channels") or 2

    if sr and (sr in DSD_RATE_MAP or (ext_l in (".dsf", ".dff") and sr >= 176400 and (bd == 1 or dm.get("sample_rate") in DSD_RATE_MAP))):
        dsd_sr = dm.get("sample_rate") if dm.get("sample_rate") in DSD_RATE_MAP else sr
        tag = DSD_RATE_MAP.get(dsd_sr, "DSD")
        mhz_txt = f"{dsd_sr / 1_000_000:.1f} MHz" if dsd_sr >= 1_000_000 else f"{dsd_sr / 1000:.1f} kHz (DoP)"
        return {
            "raw": fmt, "sample_rate": dsd_sr, "bit_depth": 1, "channels": ch,
            "is_float": False, "codec": tag, "badge": tag, "label": f"{tag} • {mhz_txt}", "tier": "DSD",
        }

    if sr:
        sr_khz = f"{sr / 1000:.1f}".rstrip("0").rstrip(".")
        bd_txt = f"{bd}-bit Float" if is_float else (f"{bd}-bit" if bd else "PCM")
        is_hires = sr > 48000 or (bd is not None and bd > 16) or is_float
        tier = "LOSSY" if is_lossy_flag else ("HI-RES" if is_hires else "LOSSLESS")
        badge = "HI-RES" if (is_hires and not is_lossy_flag) else (f"{bd or 16}f/{sr_khz}" if is_float else f"{bd or 16}/{sr_khz}")
        return {
            "raw": fmt,
            "sample_rate": sr,
            "bit_depth": bd,
            "channels": ch,
            "is_float": is_float,
            "codec": codec or ext_l.replace(".", "").upper(),
            "badge": badge,
            "label": f"{sr_khz} kHz / {bd_txt}",
            "tier": tier,
        }

    return {
        "raw": fmt, "sample_rate": None, "bit_depth": bd, "channels": ch,
        "is_float": is_float, "codec": codec or ext_l.replace(".", "").upper(),
        "badge": "", "label": codec or "—", "tier": "LOSSY" if is_lossy_flag else "LOSSLESS",
    }


def compute_audio_badge(
    fmt_info: dict[str, Any],
    raw: dict[str, str],
    ext: str,
    full_path: str = "",
    deep_meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build UAPP-style Hi-Res Audio & MQA badge telemetry."""
    dm = deep_meta if deep_meta is not None else (inspect_audio_file(full_path) if full_path else {})
    is_mqa = bool(dm.get("is_mqa"))
    mqa_type = dm.get("mqa_type")
    mqa_orig_rate = dm.get("mqa_orig_rate")

    if not is_mqa:
        haystack = " ".join(
            str(raw.get(k, "")) for k in ("file", "Title", "Album", "Comment", "Label", "Organization")
        )
        if re.search(r"\bMQA(?:\s*Studio)?\b", haystack, re.I):
            is_mqa = True
            mqa_type = "MQA Studio" if re.search(r"MQA\s*Studio", haystack, re.I) else "MQA"

    tier = fmt_info.get("tier", "LOSSLESS")
    is_dsd = tier == "DSD"
    sr = fmt_info.get("sample_rate")
    bd = fmt_info.get("bit_depth")
    is_lossy = tier == "LOSSY" and not is_mqa
    is_hires = bool(is_dsd or is_mqa or (not is_lossy and (tier == "HI-RES" or (sr and sr > 48000) or (bd and bd > 16))))

    codec_tag = fmt_info.get("codec") or ext.replace(".", "").upper() or "AUDIO"
    if is_dsd:
        spec_short = fmt_info.get("badge") or "DSD"
    elif sr and bd:
        sr_khz = f"{sr / 1000:.1f}".rstrip("0").rstrip(".")
        prefix = "ALAC " if codec_tag == "ALAC" and ext.lower() in (".m4a", ".mp4") else ""
        spec_short = f"{prefix}{bd}{'f' if fmt_info.get('is_float') else ''}/{sr_khz}"
    else:
        spec_short = codec_tag

    if is_mqa and mqa_orig_rate:
        orig_khz = f"{mqa_orig_rate / 1000:.1f}".rstrip("0").rstrip(".")
        spec_short = f"MQA {orig_khz}k"

    return {
        "is_mqa": is_mqa,
        "mqa_type": mqa_type,
        "mqa_orig_rate": mqa_orig_rate,
        "is_hires": is_hires,
        "is_dsd": is_dsd,
        "codec": codec_tag,
        "corrupt": bool(dm.get("corrupt")),
        "hires_label": "HI-RES AUDIO" if is_hires else None,
        "spec_short": spec_short,
    }


def _is_disallowed_ip(ip_obj: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    mapped = getattr(ip_obj, "ipv4_mapped", None)
    if mapped is not None and _is_disallowed_ip(mapped):
        return True
    return bool(
        ip_obj.is_private
        or ip_obj.is_loopback
        or ip_obj.is_link_local
        or ip_obj.is_reserved
        or ip_obj.is_multicast
        or ip_obj.is_unspecified
    )


def validate_stream_url(url: str) -> str:
    """Validate an external audio/media URL before resolving or sending to MPD."""
    clean = str(url or "").strip()
    if not clean or len(clean) > 1024 or any(c.isspace() or ord(c) < 32 for c in clean):
        raise ValueError("URL không hợp lệ hoặc chứa ký tự điều khiển")
    parsed = urllib.parse.urlparse(clean)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError("Chỉ hỗ trợ liên kết http:// hoặc https://")
    host = parsed.hostname.lower().strip("[]")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".local"):
        raise ValueError("Từ chối địa chỉ nội bộ")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if _is_disallowed_ip(ip):
            raise ValueError("Từ chối địa chỉ IP nội bộ/loopback")
        return clean

    port = parsed.port or (443 if parsed.scheme.lower() == "https" else 80)
    try:
        infos = socket.getaddrinfo(host, port)
    except socket.gaierror:
        infos = []
    for info in infos:
        sockaddr = info[4]
        if not sockaddr:
            continue
        addr_str = str(sockaddr[0]).split("%", 1)[0]
        try:
            resolved_ip = ipaddress.ip_address(addr_str)
        except ValueError:
            continue
        if _is_disallowed_ip(resolved_ip):
            raise ValueError("Từ chối địa chỉ IP nội bộ/loopback")
    return clean


class _SafeStreamRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Validate every redirect hop via validate_stream_url and cap redirects at 3 hops."""

    max_repeats = 2
    max_redirections = 3
    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302

    def redirect_request(self, req: urllib.request.Request, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> urllib.request.Request | None:
        hops = getattr(req, "_lemina_hops", 0) + 1
        if hops > 3:
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass
            raise ValueError("Quá số lần chuyển hướng cho phép")
        try:
            clean_next = validate_stream_url(newurl)
        except Exception:
            if fp is not None:
                try:
                    fp.close()
                except Exception:
                    pass
            raise
        eff_code = 307 if code == 308 else code
        new_req = super().redirect_request(req, fp, eff_code, msg, headers, clean_next)
        if new_req is not None:
            new_req._lemina_hops = hops  # type: ignore[attr-defined]
        return new_req


def open_validated_stream_url(url: str, headers: dict[str, str] | None = None, timeout: float = 20.0) -> Any:
    """Open an external stream URL while validating the initial target and up to 3 redirect hops."""
    clean = validate_stream_url(url)
    req = urllib.request.Request(clean, headers=headers or {"User-Agent": "LEMINA-RELAX/3.7"})
    opener = urllib.request.build_opener(_SafeStreamRedirectHandler())
    return opener.open(req, timeout=timeout)


DIRECT_STREAM_EXTS = (".mp3", ".flac", ".aac", ".ogg", ".opus", ".wav", ".m4a", ".m3u8", ".pls")


def resolve_stream_audio(url: str) -> dict[str, Any]:
    """Resolve YouTube / YouTube Music / SoundCloud or direct audio stream URL cleanly."""
    clean = validate_stream_url(url)
    parsed = urllib.parse.urlparse(clean)
    path_low = parsed.path.lower()
    if any(path_low.endswith(ext) for ext in DIRECT_STREAM_EXTS):
        name = urllib.parse.unquote(os.path.basename(parsed.path)) or parsed.hostname or "Radio Stream"
        return {
            "stream_url": clean,
            "original_url": clean,
            "title": name,
            "artist": parsed.hostname or "Direct Stream",
            "album": "Internet Radio / Direct URL",
            "source": "Direct URL",
            "ext": os.path.splitext(path_low)[1] or ".stream",
            "duration": 0.0,
        }

    ytdlp_bin = shutil.which("yt-dlp") or ("/usr/bin/yt-dlp" if os.path.isfile("/usr/bin/yt-dlp") else "")
    if not ytdlp_bin:
        raise RuntimeError("yt-dlp chưa được cài trên máy chủ để giải mã YouTube/Music URL")

    cmd = [ytdlp_bin, "--no-cache-dir", "--no-playlist", "--no-warnings", "-f", "bestaudio[ext=m4a]/bestaudio/best", "-j", "--", clean]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=25)
    if proc.returncode != 0 or not proc.stdout.strip():
        err_line = (proc.stderr or "").strip().splitlines()[-1:] or ["Không trích xuất được luồng âm thanh"]
        raise RuntimeError(err_line[0][:220])
    try:
        first_line = proc.stdout.strip().splitlines()[0]
        info = json.loads(first_line)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Dữ liệu trả về từ yt-dlp không hợp lệ") from exc

    stream_url = str(info.get("url") or "").strip()
    if not stream_url.startswith(("http://", "https://")):
        raise RuntimeError("Không tìm thấy luồng audio hợp lệ trong liên kết này")
    extractor = str(info.get("extractor_key") or info.get("extractor") or "Stream")
    title = str(info.get("track") or info.get("title") or "Stream Audio").strip()
    artist = str(info.get("artist") or info.get("uploader") or info.get("channel") or extractor).strip()
    album = str(info.get("album") or f"{extractor} Stream").strip()
    ext = "." + str(info.get("ext") or "stream").lstrip(".").lower()
    dur = float(info.get("duration") or 0.0) if info.get("duration") else 0.0
    return {
        "stream_url": stream_url,
        "original_url": clean,
        "title": title,
        "artist": artist,
        "album": album,
        "source": extractor,
        "ext": ext,
        "duration": dur,
    }


def _parse_int_pair(val: str) -> tuple[int | None, int | None]:
    if not val:
        return (None, None)
    m = re.match(r"^\s*(\d+)(?:\s*/\s*(\d+))?", str(val))
    if not m:
        return (None, None)
    return (int(m.group(1)), int(m.group(2)) if m.group(2) else None)


def parse_hw_params(card_id: str = "PRO2", proc_root: str = "/proc/asound") -> dict[str, Any]:
    info: dict[str, Any] = {
        "card_id": card_id,
        "dac_model": card_id if card_id.upper() != "AUTO" else "Chưa phát hiện DAC",
        "transport_mode": "USB_DAC" if card_id == "PRO2" else "AUTO",
        "detected": False,
        "active": False,
        "state": "DAC_OFFLINE",
        "format": None,
        "rate_hz": None,
        "channels": None,
        "period_size": None,
        "buffer_size": None,
        "supported_rates": [],
        "supported_formats": [],
        "available_cards": [],
        "raw": "",
    }
    cards_file = os.path.join(proc_root, "cards")
    card_num = None
    cards: list[tuple[str, str, str]] = []
    if os.path.isfile(cards_file):
        try:
            with open(cards_file, "r", encoding="utf-8", errors="replace") as fh:
                lines = fh.read().splitlines()
            for idx_line, line in enumerate(lines):
                m = re.match(r"^\s*(\d+)\s+\[([^\]]+)\]:\s*(.*)$", line)
                if m:
                    cnum, cid, short_desc = m.group(1), m.group(2).strip(), m.group(3).strip()
                    long_desc = lines[idx_line + 1].strip() if idx_line + 1 < len(lines) and lines[idx_line + 1].startswith(" ") else short_desc
                    cards.append((cnum, cid, long_desc or short_desc))
                    info["available_cards"].append({
                        "index": cnum,
                        "id": cid,
                        "desc": long_desc or short_desc,
                        "is_usb": os.path.isfile(os.path.join(proc_root, f"card{cnum}", "usbid")),
                    })
        except OSError:
            pass

    if card_id.upper() == "AUTO":
        picked = None
        for cnum, cid, desc in cards:
            if os.path.isfile(os.path.join(proc_root, f"card{cnum}", "usbid")) or cid != "MESONG12A":
                if os.path.exists(os.path.join(proc_root, f"card{cnum}", "pcm0p")):
                    picked = (cnum, cid, desc, "USB_DAC")
                    break
        if picked is None:
            for cnum, cid, desc in cards:
                if os.path.exists(os.path.join(proc_root, f"card{cnum}", "pcm0p")):
                    picked = (cnum, cid, "Optical S/PDIF • HDMI (MESON-G12A)" if cid == "MESONG12A" else desc, "OPTICAL_SPDIF")
                    break
        if picked:
            card_num, resolved_id, desc, tmode = picked
            info["card_id"] = resolved_id
            info["dac_model"] = desc or resolved_id
            info["transport_mode"] = tmode
            info["detected"] = True
    else:
        for cnum, cid, desc in cards:
            if cid == card_id:
                card_num = cnum
                info["detected"] = True
                info["dac_model"] = desc or cid
                break

    if card_num is None:
        return info

    stream_path = os.path.join(proc_root, f"card{card_num}", "stream0")
    if os.path.isfile(stream_path):
        stxt = _read_text(stream_path)
        rates: list[int] = []
        fmts: list[str] = []
        for m in re.finditer(r"Rates:\s*([^\n]+)", stxt):
            for n in re.findall(r"\d+", m.group(1)):
                v = int(n)
                if v not in rates:
                    rates.append(v)
        for m in re.finditer(r"Format:\s*([^\n]+)", stxt):
            f = m.group(1).strip()
            if f and f not in fmts:
                fmts.append(f)
        info["supported_rates"] = sorted(rates)
        info["supported_formats"] = fmts
    elif info["card_id"] == "MESONG12A":
        info["supported_rates"] = [44100, 48000, 88200, 96000, 176400, 192000]
        info["supported_formats"] = ["S16_LE", "S24_LE"]

    hw_path = os.path.join(proc_root, f"card{card_num}", "pcm0p", "sub0", "hw_params")
    if not os.path.isfile(hw_path):
        info["state"] = "IDLE"
        return info
    raw = _read_text(hw_path)
    info["raw"] = raw
    if not raw or raw.lower() == "closed":
        info["state"] = "CLOSED"
        return info
    info["active"] = True
    info["state"] = "STREAMING"
    for line in raw.splitlines():
        if line.startswith("format:"):
            info["format"] = line.split(":", 1)[1].strip()
        elif line.startswith("channels:"):
            v = line.split(":", 1)[1].strip()
            info["channels"] = int(v) if v.isdigit() else v
        elif line.startswith("rate:"):
            m = re.search(r"(\d+)", line)
            if m:
                info["rate_hz"] = int(m.group(1))
        elif line.startswith("period_size:"):
            v = line.split(":", 1)[1].strip()
            info["period_size"] = int(v) if v.isdigit() else v
        elif line.startswith("buffer_size:"):
            v = line.split(":", 1)[1].strip()
            info["buffer_size"] = int(v) if v.isdigit() else v
    return info


def read_system_metrics(music_root: str) -> dict[str, Any]:
    temp_c = None
    z = "/sys/class/thermal/thermal_zone0/temp"
    if os.path.isfile(z):
        try:
            temp_c = round(int(_read_text(z, "0")) / 1000.0, 1)
        except ValueError:
            pass
    ram_total_gb = ram_avail_gb = None
    if os.path.isfile("/proc/meminfo"):
        vals: dict[str, int] = {}
        try:
            with open("/proc/meminfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if ":" in line:
                        k, rest = line.split(":", 1)
                        num = rest.strip().split()[0]
                        if num.isdigit():
                            vals[k] = int(num)
            if "MemTotal" in vals:
                ram_total_gb = round(vals["MemTotal"] / (1024 * 1024), 1)
            if "MemAvailable" in vals:
                ram_avail_gb = round(vals["MemAvailable"] / (1024 * 1024), 1)
        except OSError:
            pass
    ssd_free_gb = ssd_total_gb = None
    try:
        st = os.statvfs("/var/lib" if os.path.isdir("/var/lib") else "/")
        ssd_total_gb = round((st.f_blocks * st.f_frsize) / (1024 ** 3), 1)
        ssd_free_gb = round((st.f_bavail * st.f_frsize) / (1024 ** 3), 1)
    except OSError:
        pass

    music_ro = False
    music_mounts: list[dict[str, Any]] = []
    if os.path.isfile("/proc/self/mountinfo"):
        try:
            norm = os.path.normpath(music_root)
            with open("/proc/self/mountinfo", "r", encoding="utf-8") as fh:
                for line in fh:
                    if " - " not in line:
                        continue
                    left, right = line.split(" - ", 1)
                    lf = left.split()
                    rf = right.split()
                    if len(lf) < 6:
                        continue
                    mp = os.path.normpath(lf[4].replace("\\040", " "))
                    opts = lf[5].split(",")
                    fstype = rf[0] if rf else ""
                    src = rf[1] if len(rf) > 1 else ""
                    if mp == norm:
                        music_ro = "ro" in opts
                    elif mp.startswith(norm + os.sep):
                        drv_total = drv_used = None
                        try:
                            vst = os.statvfs(mp)
                            drv_total = round((vst.f_blocks * vst.f_frsize) / (1024 ** 3), 1)
                            drv_used = round(((vst.f_blocks - vst.f_bfree) * vst.f_frsize) / (1024 ** 3), 1)
                        except OSError:
                            pass
                        music_mounts.append({
                            "label": os.path.basename(mp),
                            "mount": mp,
                            "device": src,
                            "fstype": fstype,
                            "read_only": "ro" in opts,
                            "total_gb": drv_total,
                            "used_gb": drv_used,
                        })
                        if "ro" in opts:
                            music_ro = True
        except OSError:
            pass

    uptime_sec = None
    up_raw = _read_text("/proc/uptime")
    if up_raw:
        try:
            uptime_sec = int(float(up_raw.split()[0]))
        except ValueError:
            pass

    gov = _read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor")
    freq_raw = _read_text("/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq")
    freq_mhz = round(int(freq_raw) / 1000) if freq_raw.isdigit() and int(freq_raw) > 0 else None
    usb_suspend = _read_text("/sys/module/usbcore/parameters/autosuspend")

    return {
        "hostname": socket.gethostname(),
        "device_model": _read_text("/proc/device-tree/model") or platform.machine(),
        "kernel": platform.release(),
        "arch": platform.machine(),
        "uptime_sec": uptime_sec,
        "cpu_temp_c": temp_c,
        "cpu_governor": gov or None,
        "cpu_freq_mhz": freq_mhz,
        "usb_autosuspend": usb_suspend or None,
        "ram_total_gb": ram_total_gb,
        "ram_avail_gb": ram_avail_gb,
        "ssd_total_gb": ssd_total_gb,
        "ssd_free_gb": ssd_free_gb,
        "music_ro": music_ro,
        "music_mounts": music_mounts,
        "checked_at_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


class SessionStore:
    """Thread-safe opaque session manager backed by a secret key on disk (0600)."""

    def __init__(self, secret_file: str = "", ttl_sec: int = SESSION_TTL_SEC):
        self.ttl_sec = ttl_sec
        self._lock = threading.Lock()
        self._failures: dict[str, list[float]] = {}
        self._secret = self._load_secret(secret_file)

    @staticmethod
    def _load_secret(path: str) -> bytes:
        if path:
            try:
                if os.path.isfile(path):
                    with open(path, "rb") as fh:
                        raw = fh.read().strip()
                        if len(raw) >= 32:
                            return raw
                os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
                key = secrets.token_hex(32).encode("ascii")
                with open(path, "wb") as fh:
                    fh.write(key)
                os.chmod(path, 0o600)
                return key
            except OSError:
                pass
        return secrets.token_bytes(32)

    def create(self, username: str, is_admin: bool = False) -> str:
        exp = int(time.time()) + self.ttl_sec
        payload = json.dumps({"u": username, "a": bool(is_admin), "e": exp}, separators=(",", ":")).encode("utf-8")
        b64 = payload.hex()
        sig = hmac.new(self._secret, b64.encode("ascii"), hashlib.sha256).hexdigest()
        return f"{b64}.{sig}"

    def verify(self, token: str | None) -> dict[str, Any] | None:
        if not token or "." not in token:
            return None
        b64, sig = token.split(".", 1)
        expected = hmac.new(self._secret, b64.encode("ascii"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            return None
        try:
            data = json.loads(bytes.fromhex(b64).decode("utf-8"))
        except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict) or int(data.get("e", 0)) < int(time.time()):
            return None
        return {"username": str(data.get("u", "")), "is_admin": bool(data.get("a", False))}

    def check_rate_limit(self, ip: str, max_fails: int = 10, window_sec: int = 300) -> bool:
        now = time.time()
        with self._lock:
            arr = [t for t in self._failures.get(ip, []) if now - t < window_sec]
            self._failures[ip] = arr
            return len(arr) < max_fails

    def record_failure(self, ip: str) -> None:
        now = time.time()
        with self._lock:
            arr = self._failures.setdefault(ip, [])
            arr.append(now)
            if len(arr) > 30:
                self._failures[ip] = arr[-30:]

    def clear_failures(self, ip: str) -> None:
        with self._lock:
            self._failures.pop(ip, None)


def hash_local_password(password: str, iters: int = 260000) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return f"pbkdf2_sha256${iters}${salt.hex()}${dk.hex()}"


def verify_local_user_login(users_file: str, username: str, password: str) -> dict[str, Any] | None:
    if not users_file or not username or not password or not os.path.isfile(users_file):
        return None
    try:
        with open(users_file, "r", encoding="utf-8") as fh:
            db = json.load(fh)
        rec = db.get(username)
        if not isinstance(rec, dict):
            return None
        stored = str(rec.get("hash", ""))
        parts = stored.split("$")
        if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
            return None
        iters = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected = bytes.fromhex(parts[3])
        calc = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
        if hmac.compare_digest(calc, expected):
            is_adm = bool(rec.get("is_admin", False))
            return {"username": username, "is_admin": is_adm, "role": "admin" if is_adm else "listener"}
    except (OSError, ValueError, json.JSONDecodeError):
        return None
    return None


def verify_navidrome_login(navidrome_url: str, username: str, password: str, timeout: float = 5.0) -> dict[str, Any] | None:
    if not username or not password:
        return None
    endpoint = navidrome_url.rstrip("/") + "/auth/login"
    body = json.dumps({"username": username, "password": password}).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("token") or data.get("username"):
                return {
                    "username": str(data.get("username") or username),
                    "is_admin": bool(data.get("isAdmin", False)),
                }
            return None
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


class MPDClient:
    """Thread-safe MPD protocol client (prefers UNIX socket when available, strict allowlist)."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 6600,
        timeout: float = 15.0,
        music_root: str = "",
        unix_socket: str = "/run/mpd/socket",
    ):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.music_root = music_root
        self.unix_socket = unix_socket
        self._lock = threading.Lock()
        self.indexer: Any = None

    def _connect_io(self) -> tuple[socket.socket, Any]:
        if self.unix_socket and self.host in ("127.0.0.1", "localhost", "::1") and os.path.exists(self.unix_socket):
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            sock.settimeout(self.timeout)
            sock.connect(self.unix_socket)
        else:
            sock = socket.create_connection((self.host, self.port), timeout=self.timeout)
            sock.settimeout(self.timeout)
        rfile = sock.makefile("rb", buffering=65536)
        banner = rfile.readline().decode("utf-8", errors="replace").rstrip("\r\n")
        if not banner.startswith("OK MPD"):
            rfile.close()
            sock.close()
            raise ConnectionError(f"Unexpected MPD banner: {banner!r}")
        return sock, rfile

    @staticmethod
    def _readline_io(rfile: Any) -> str:
        raw = rfile.readline()
        if not raw:
            return ""
        return raw.decode("utf-8", errors="replace").rstrip("\r\n")

    @staticmethod
    def _read_exact_io(rfile: Any, n: int) -> bytes:
        if n <= 0:
            return b""
        buf = rfile.read(n)
        return buf if buf else b""

    def command_kv(self, cmd: str) -> list[tuple[str, str]]:
        sock, rfile = self._connect_io()
        try:
            sock.sendall((cmd + "\n").encode("utf-8"))
            out: list[tuple[str, str]] = []
            while True:
                line = self._readline_io(rfile)
                if not line or line == "OK":
                    return out
                if line.startswith("ACK "):
                    raise RuntimeError(line)
                if ": " in line:
                    k, v = line.split(": ", 1)
                    out.append((k, v))
        finally:
            try:
                sock.sendall(b"close\n")
            except OSError:
                pass
            try:
                rfile.close()
            except OSError:
                pass
            sock.close()

    def command_ok(self, cmd: str) -> None:
        self.command_kv(cmd)

    def command_list(self, cmds: list[str]) -> None:
        if not cmds:
            return
        payload = "command_list_begin\n" + "\n".join(cmds) + "\ncommand_list_end\n"
        sock, rfile = self._connect_io()
        try:
            sock.sendall(payload.encode("utf-8"))
            while True:
                line = self._readline_io(rfile)
                if not line or line == "OK":
                    return
                if line.startswith("ACK "):
                    raise RuntimeError(line)
        finally:
            try:
                rfile.close()
            except OSError:
                pass
            sock.close()

    def fetch_binary(self, cmd_name: str, uri: str, max_bytes: int = 4 * 1024 * 1024) -> tuple[bytes, str] | None:
        esc = mpd_escape(uri)
        offset = 0
        total = None
        mime = "image/jpeg"
        buf = bytearray()
        sock, rfile = self._connect_io()
        try:
            while True:
                sock.sendall(f'{cmd_name} "{esc}" {offset}\n'.encode("utf-8"))
                size = None
                binary_len = 0
                while True:
                    line = self._readline_io(rfile)
                    if not line or line == "OK":
                        return (bytes(buf), mime) if buf else None
                    if line.startswith("ACK "):
                        return None
                    if line.startswith("size: "):
                        size = int(line[6:])
                        total = size
                    elif line.startswith("type: "):
                        mime = line[6:].strip() or mime
                    elif line.startswith("binary: "):
                        binary_len = int(line[8:])
                        break
                if size == 0 or binary_len <= 0:
                    return None
                if len(buf) + binary_len > max_bytes:
                    return None
                data = self._read_exact_io(rfile, binary_len)
                _ = self._readline_io(rfile)
                ok_line = self._readline_io(rfile)
                if ok_line.startswith("ACK "):
                    return None
                buf.extend(data)
                offset += len(data)
                if total is not None and offset >= total:
                    return (bytes(buf), mime)
        finally:
            try:
                rfile.close()
            except OSError:
                pass
            sock.close()

    @staticmethod
    def group_items(pairs: list[tuple[str, str]], split_keys: set[str]) -> list[dict[str, str]]:
        multi_keys = {"Artist", "AlbumArtist", "Genre", "Composer", "Performer", "Conductor"}
        items: list[dict[str, str]] = []
        cur: dict[str, str] | None = None
        for k, v in pairs:
            if k in split_keys:
                if cur is not None:
                    items.append(cur)
                cur = {k: v}
            elif cur is not None:
                if k in multi_keys and k in cur and v and v not in cur[k]:
                    cur[k] = f"{cur[k]}, {v}"
                else:
                    cur.setdefault(k, v)
        if cur is not None:
            items.append(cur)
        return items

    def _normalize_uri(self, uri: str) -> str:
        if not uri or uri.startswith(("http://", "https://")):
            return uri
        if uri.startswith("file://") or uri.startswith("/"):
            raw_p = urllib.parse.unquote(uri[7:]) if uri.startswith("file://") else uri
            bases = ["/var/lib/mpd/direct"]
            if self.music_root:
                bases.extend([self.music_root.rstrip("/"), os.path.realpath(self.music_root).rstrip("/")])
            for base in bases:
                if base and raw_p.startswith(base + "/"):
                    return raw_p[len(base) + 1:]
        return uri

    def norm_track(self, raw: dict[str, str], include_size: bool = False, fast: bool = False) -> dict[str, Any]:
        uri = self._normalize_uri(raw.get("file", ""))
        is_stream = uri.startswith(("http://", "https://"))
        clean_path = urllib.parse.urlparse(uri).path if is_stream else uri
        is_virtual_cue = bool(re.search(r"/track\d{1,4}$", clean_path))
        base_file = clean_path.rsplit("/", 1)[0] if is_virtual_cue else clean_path
        ext = os.path.splitext(base_file)[1].lower()
        dur = 0.0
        try:
            dur = float(raw.get("duration") or raw.get("Time") or 0.0)
        except ValueError:
            pass

        stem = os.path.splitext(os.path.basename(uri))[0]
        clean_stem = stem
        inferred_tnum = None
        inferred_disc = None
        m_num = re.match(r"^\s*(?:(?:CD|Disc|Disk)\s*0*(\d+)|(\d))[-.](\d{1,3})\s*[.\-_)\s]+(.+)$", stem, re.I)
        if m_num:
            inferred_disc = int(m_num.group(1) or m_num.group(2))
            inferred_tnum = int(m_num.group(3))
            clean_stem = m_num.group(4).strip()
        else:
            m_simple = re.match(r"^\s*(\d{1,3})\s*[.\-_)]\s*(.+)$", stem)
            if m_simple:
                inferred_tnum = int(m_simple.group(1))
                clean_stem = m_simple.group(2).strip()
        clean_stem = re.sub(r"\s*\[(?:FLAC|WAV|DSD\d*|MQA(?:\s*Studio)?|Hi-Res|24-?\d+k?(?:Hz)?|16-?44\.1k?)\]\s*", " ", clean_stem, flags=re.I).strip()

        size_bytes = None
        bitrate_kbps = None
        full_local = ""
        deep_meta: dict[str, Any] = {}
        if self.music_root and not is_stream:
            full = safe_mpd_uri(self.music_root, uri)
            if full and os.path.isfile(full):
                full_local = full
                deep_meta = inspect_audio_file(full, fast=fast)
                if include_size or (not fast and not dur):
                    try:
                        size_bytes = os.path.getsize(full)
                    except OSError:
                        pass
                if not dur and deep_meta.get("duration"):
                    dur = float(deep_meta["duration"])
                bitrate_kbps = deep_meta.get("bitrate_kbps")
                if not bitrate_kbps and size_bytes and dur > 0:
                    bitrate_kbps = round((size_bytes * 8) / (dur * 1000))

        file_tags = deep_meta.get("tags") or {}
        raw_title = (raw.get("Title") or file_tags.get("TITLE") or file_tags.get("TIT2") or "").strip()
        raw_artist = (raw.get("Artist") or file_tags.get("ARTIST") or file_tags.get("TPE1") or "").strip()
        raw_album_artist = (raw.get("AlbumArtist") or file_tags.get("ALBUMARTIST") or file_tags.get("TPE2") or "").strip()
        raw_album = (raw.get("Album") or file_tags.get("ALBUM") or file_tags.get("TALB") or "").strip()

        parent_dir = "" if is_stream else os.path.basename(os.path.dirname(base_file if is_virtual_cue else uri))
        grandparent_dir = "" if is_stream else os.path.basename(os.path.dirname(os.path.dirname(base_file if is_virtual_cue else uri)))
        disc_num, disc_total = _parse_int_pair(raw.get("Disc", "") or file_tags.get("DISCNUMBER", "") or file_tags.get("TPOS", ""))
        if not raw_album and re.match(r"^(?:cd|disc|disk)\s*0*(\d+)$", parent_dir, re.I):
            if disc_num is None:
                disc_num = int(re.match(r"^(?:cd|disc|disk)\s*0*(\d+)$", parent_dir, re.I).group(1))
            inferred_album = grandparent_dir or parent_dir
        else:
            inferred_album = parent_dir
        if disc_num is None:
            disc_num = inferred_disc

        inferred_artist = ""
        if " - " in inferred_album and not raw_artist:
            parts = inferred_album.split(" - ", 1)
            inferred_artist = parts[0].strip()

        title = raw_title or clean_stem or stem
        artist = raw_artist or raw_album_artist or inferred_artist
        album_artist = raw_album_artist or raw_artist or inferred_artist
        album = raw_album or inferred_album

        track_num, track_total = _parse_int_pair(raw.get("Track", "") or file_tags.get("TRACKNUMBER", "") or file_tags.get("TRCK", ""))
        if track_num is None:
            track_num = inferred_tnum

        date_str = raw.get("Date") or raw.get("OriginalDate") or file_tags.get("DATE") or file_tags.get("TDRC") or file_tags.get("YEAR") or ""
        m_yr = re.search(r"\b(19\d{2}|20\d{2})\b", date_str) or re.search(r"[\[(](19\d{2}|20\d{2})[\])]", inferred_album)
        year = int(m_yr.group(1)) if m_yr else None

        fmt_info = parse_audio_format(raw.get("Format", ""), ext, deep_meta=deep_meta)
        audio_badge = compute_audio_badge(fmt_info, raw, ext, full_path=full_local, deep_meta=deep_meta)
        if audio_badge["is_mqa"] and fmt_info.get("tier") == "LOSSLESS":
            fmt_info["tier"] = "HI-RES"

        return {
            "uri": uri,
            "filename": os.path.basename(uri),
            "title": title,
            "artist": artist,
            "album_artist": album_artist,
            "album": album,
            "composer": raw.get("Composer") or file_tags.get("COMPOSER") or "",
            "performer": raw.get("Performer") or file_tags.get("PERFORMER") or "",
            "conductor": raw.get("Conductor") or file_tags.get("CONDUCTOR") or "",
            "label": raw.get("Label") or raw.get("Organization") or file_tags.get("LABEL") or file_tags.get("ORGANIZATION") or file_tags.get("TPUB") or "",
            "comment": raw.get("Comment") or file_tags.get("COMMENT") or "",
            "track": raw.get("Track") or file_tags.get("TRACKNUMBER") or "",
            "track_num": track_num,
            "track_total": track_total,
            "disc": raw.get("Disc") or file_tags.get("DISCNUMBER") or "",
            "disc_num": disc_num,
            "disc_total": disc_total,
            "date": date_str,
            "year": year,
            "genre": raw.get("Genre") or file_tags.get("GENRE") or file_tags.get("TCON") or "",
            "replaygain_track": raw.get("REPLAYGAIN_TRACK_GAIN") or file_tags.get("REPLAYGAIN_TRACK_GAIN") or "",
            "replaygain_album": raw.get("REPLAYGAIN_ALBUM_GAIN") or file_tags.get("REPLAYGAIN_ALBUM_GAIN") or "",
            "mb_album_id": raw.get("MUSICBRAINZ_ALBUMID") or file_tags.get("MUSICBRAINZ_ALBUMID") or "",
            "mb_track_id": raw.get("MUSICBRAINZ_TRACKID") or file_tags.get("MUSICBRAINZ_TRACKID") or "",
            "tag_source": "embedded" if (raw_title and raw_artist) else "inferred",
            "duration": round(dur, 2),
            "format": fmt_info,
            "audio_badge": audio_badge,
            "corrupt": bool(deep_meta.get("corrupt")),
            "pos": int(raw["Pos"]) if "Pos" in raw and raw["Pos"].isdigit() else None,
            "id": int(raw["Id"]) if "Id" in raw and raw["Id"].isdigit() else None,
            "ext": ext,
            "size_bytes": size_bytes,
            "bitrate_kbps": bitrate_kbps,
        }

    @staticmethod
    def sort_tracks(tracks: list[dict[str, Any]], sort_by: str = "track") -> list[dict[str, Any]]:
        if sort_by == "title":
            return sorted(tracks, key=lambda t: (t["title"].lower(), t["uri"].lower()))
        if sort_by == "artist":
            return sorted(tracks, key=lambda t: ((t["artist"] or "zzz").lower(), t["title"].lower()))
        if sort_by == "quality":
            tier_rank = {"DSD": 0, "HI-RES": 1, "LOSSLESS": 2, "LOSSY": 3}
            return sorted(
                tracks,
                key=lambda t: (
                    tier_rank.get(t["format"].get("tier", "LOSSLESS"), 4),
                    -(t["format"].get("sample_rate") or 0),
                    -(t["format"].get("bit_depth") or 0),
                    t["title"].lower(),
                ),
            )
        if sort_by == "duration":
            return sorted(tracks, key=lambda t: (-t["duration"], t["title"].lower()))
        return sorted(
            tracks,
            key=lambda t: (
                t["disc_num"] if t["disc_num"] is not None else 1,
                t["track_num"] if t["track_num"] is not None else 99999,
                t["uri"].lower(),
            ),
        )

    def get_status(self) -> dict[str, Any]:
        st = dict(self.command_kv("status"))
        cur = dict(self.command_kv("currentsong")) if st.get("state") in ("play", "pause") or "song" in st else {}
        stats = dict(self.command_kv("stats"))
        outputs_raw = self.group_items(self.command_kv("outputs"), {"outputid"})
        elapsed = float(st.get("elapsed", 0.0) or 0.0) if re.match(r"^\d+(\.\d+)?$", st.get("elapsed", "")) else 0.0
        duration = float(st.get("duration", 0.0) or 0.0) if re.match(r"^\d+(\.\d+)?$", st.get("duration", "")) else 0.0
        return {
            "state": st.get("state", "stop"),
            "repeat": st.get("repeat") == "1",
            "random": st.get("random") == "1",
            "single": st.get("single") == "1",
            "consume": st.get("consume") == "1",
            "xfade": int(st.get("xfade", 0) or 0) if str(st.get("xfade", "")).isdigit() else 0,
            "elapsed": round(elapsed, 2),
            "duration": round(duration, 2),
            "queue_length": int(st.get("playlistlength", 0) or 0),
            "song_pos": int(st["song"]) if st.get("song", "").isdigit() else None,
            "audio": parse_audio_format(st.get("audio", "")),
            "bitrate": int(st["bitrate"]) if st.get("bitrate", "").isdigit() else None,
            "updating_db": "updating_db" in st,
            "error": st.get("error", ""),
            "current": self.norm_track(cur, include_size=True) if cur.get("file") else None,
            "stats": {
                "artists": int(stats.get("artists", 0) or 0),
                "albums": int(stats.get("albums", 0) or 0),
                "songs": int(stats.get("songs", 0) or 0),
                "db_playtime": int(stats.get("db_playtime", 0) or 0),
                "db_update": int(stats.get("db_update", 0) or 0),
            },
            "outputs": [
                {"id": o.get("outputid"), "name": o.get("outputname"), "enabled": o.get("outputenabled") == "1"}
                for o in outputs_raw
            ],
        }

    @staticmethod
    def _natural_rel_key(rel: str) -> tuple[Any, ...]:
        parts = re.split(r"(\d+)", rel.lower())
        return tuple((0, int(p)) if p.isdigit() else (1, p) for p in parts)

    def _fs_walk_tracks(self, clean: str, recursive: bool, limit: int = 3000) -> tuple[list[dict[str, Any]], list[str]]:
        if not self.music_root or not os.path.isdir(self.music_root):
            return ([], [])
        root_real = os.path.realpath(self.music_root)
        target_dir = root_real if not clean else safe_rel_path(self.music_root, clean)
        if not target_dir or not os.path.isdir(target_dir):
            return ([], [])

        folders: list[dict[str, Any]] = []
        rel_files: list[str] = []
        if not recursive:
            try:
                with os.scandir(target_dir) as it:
                    for entry in it:
                        name = entry.name
                        if name.startswith(".") or name in SKIP_DIRS:
                            continue
                        try:
                            if entry.is_dir(follow_symlinks=True):
                                real_sub = os.path.realpath(entry.path)
                                if not real_sub.startswith(root_real + os.sep):
                                    continue
                                rel = os.path.relpath(entry.path, root_real).replace("\\", "/")
                                folders.append({"path": rel, "name": name, "last_modified": ""})
                            elif entry.is_file(follow_symlinks=False):
                                ext = os.path.splitext(name)[1].lower()
                                if ext in AUDIO_EXTS:
                                    rel = os.path.relpath(entry.path, root_real).replace("\\", "/")
                                    rel_files.append(rel)
                        except OSError:
                            continue
            except OSError:
                pass
        else:
            for dp, dns, fns in os.walk(target_dir):
                dns[:] = sorted(
                    (d for d in dns if not d.startswith(".") and d not in SKIP_DIRS and not os.path.islink(os.path.join(dp, d))),
                    key=self._natural_rel_key,
                )
                for fn in sorted(fns, key=self._natural_rel_key):
                    if fn.startswith("."):
                        continue
                    ext = os.path.splitext(fn)[1].lower()
                    if ext in AUDIO_EXTS:
                        fp = os.path.join(dp, fn)
                        if not os.path.islink(fp):
                            rel_files.append(os.path.relpath(fp, root_real).replace("\\", "/"))
                            if len(rel_files) >= limit:
                                return (folders, rel_files)
        return (folders, rel_files)

    def _fs_list_containers(self, clean: str, recursive: bool = False, limit: int = 250) -> tuple[list[str], list[str]]:
        if not self.music_root:
            return ([], [])
        root_real = os.path.realpath(self.music_root)
        target_dir = root_real if not clean else safe_rel_path(self.music_root, clean)
        if not target_dir or not os.path.isdir(target_dir):
            return ([], [])
        cue_rels: list[str] = []
        iso_rels: list[str] = []
        if not recursive:
            try:
                with os.scandir(target_dir) as it:
                    for entry in it:
                        if entry.name.startswith("."):
                            continue
                        try:
                            if entry.is_file(follow_symlinks=False):
                                low = entry.name.lower()
                                rel = os.path.relpath(entry.path, root_real).replace("\\", "/")
                                if low.endswith(".cue"):
                                    cue_rels.append(rel)
                                elif low.endswith(".iso"):
                                    iso_rels.append(rel)
                        except OSError:
                            continue
            except OSError:
                pass
        else:
            for dp, dns, fns in os.walk(target_dir):
                dns[:] = sorted(
                    (d for d in dns if not d.startswith(".") and d not in SKIP_DIRS and not os.path.islink(os.path.join(dp, d))),
                    key=self._natural_rel_key,
                )
                for fn in sorted(fns, key=self._natural_rel_key):
                    if fn.startswith("."):
                        continue
                    low = fn.lower()
                    if not (low.endswith(".cue") or low.endswith(".iso")):
                        continue
                    fp = os.path.join(dp, fn)
                    if os.path.islink(fp):
                        continue
                    rel = os.path.relpath(fp, root_real).replace("\\", "/")
                    if low.endswith(".cue"):
                        cue_rels.append(rel)
                    else:
                        iso_rels.append(rel)
                    if len(cue_rels) + len(iso_rels) >= limit:
                        return (sorted(cue_rels, key=self._natural_rel_key), sorted(iso_rels, key=self._natural_rel_key))
        return (sorted(cue_rels, key=self._natural_rel_key), sorted(iso_rels, key=self._natural_rel_key))

    def _expand_containers(self, cue_rels: list[str], iso_rels: list[str]) -> tuple[list[dict[str, Any]], set[str]]:
        expanded: list[dict[str, Any]] = []
        replaced_blobs: set[str] = set()
        if parse_cue_sheet and self.music_root:
            for cue_rel in cue_rels:
                try:
                    tks, rep = parse_cue_sheet(
                        self.music_root,
                        cue_rel,
                        lambda srel: self.norm_track({"file": srel}, include_size=True, fast=False),
                    )
                    expanded.extend(tks)
                    replaced_blobs.update(rep)
                except Exception:
                    pass
        if parse_sacd_iso and self.music_root:
            for iso_rel in iso_rels:
                try:
                    expanded.extend(parse_sacd_iso(self.music_root, iso_rel))
                except Exception:
                    pass
        return (expanded, replaced_blobs)

    def _virtual_track_lookup(self, uri: str) -> dict[str, Any] | None:
        m = re.match(r"^(.+\.(?:cue|iso))/track(\d{1,4})$", str(uri or "").lstrip("/").replace("\\", "/"), re.I)
        if not m or not self.music_root:
            return None
        container_rel, trk_str = m.group(1), int(m.group(2))
        low = container_rel.lower()
        tks: list[dict[str, Any]] = []
        if low.endswith(".cue") and parse_cue_sheet:
            tks, _ = parse_cue_sheet(
                self.music_root,
                container_rel,
                lambda srel: self.norm_track({"file": srel}, include_size=True, fast=False),
            )
        elif low.endswith(".iso") and parse_sacd_iso:
            tks = parse_sacd_iso(self.music_root, container_rel)
        for t in tks:
            if int(t.get("track_num") or 0) == trk_str or t.get("uri") == f"{container_rel}/track{trk_str:04d}":
                return t
        return None

    def list_folder(self, path: str = "", sort_by: str = "track", recursive: bool = False) -> dict[str, Any]:
        clean = path.strip("/")
        if any(part == ".." for part in clean.split("/") if part):
            raise ValueError("Invalid folder path")

        # Always read real filesystem first so 100% of folders/tracks at any depth appear even during MPD scan
        fs_folders, fs_files = self._fs_walk_tracks(clean, recursive=recursive, limit=2500)
        cue_rels, iso_rels = self._fs_list_containers(clean, recursive=recursive, limit=400)
        container_tracks, replaced_blobs = self._expand_containers(cue_rels, iso_rels)

        mpd_by_uri: dict[str, dict[str, str]] = {}
        mpd_dirs: list[dict[str, Any]] = []
        mpd_cue_tracks: list[dict[str, Any]] = []
        if not recursive:
            cmd = f'lsinfo "{mpd_escape(clean)}"' if clean else "lsinfo"
            try:
                pairs = self.command_kv(cmd)
                for it in self.group_items(pairs, {"directory", "file", "playlist"}):
                    if "directory" in it:
                        d = it["directory"]
                        base = os.path.basename(d)
                        # MPD returns .cue sheets as fake "directory:" entries; skip so they expand as tracks below
                        if base.lower().endswith(".cue"):
                            continue
                        if base not in SKIP_DIRS and not base.startswith("."):
                            mpd_dirs.append({"path": d, "name": base, "last_modified": it.get("Last-Modified", "")})
                    elif "file" in it:
                        u = self._normalize_uri(it["file"])
                        mpd_by_uri[u] = it
                        if re.search(r"/track\d{1,4}$", u):
                            mpd_cue_tracks.append(self.norm_track(it))
            except (RuntimeError, ConnectionError, OSError):
                pass
        elif not fs_files:
            try:
                all_pairs = self.command_kv(f'listallinfo "{mpd_escape(clean)}"')
                for it in self.group_items(all_pairs, {"file", "directory"}):
                    if "file" in it:
                        u = self._normalize_uri(it["file"])
                        mpd_by_uri[u] = it
                        fs_files.append(u)
                        if len(fs_files) >= 2500:
                            break
            except (RuntimeError, ConnectionError, OSError):
                pass

        # Merge filesystem directories + MPD directories cleanly
        folders_map: dict[str, dict[str, Any]] = {f["path"]: f for f in fs_folders}
        for md in mpd_dirs:
            folders_map.setdefault(md["path"], md)
        folders = sorted(folders_map.values(), key=lambda x: self._natural_rel_key(x["name"]))

        tracks: list[dict[str, Any]] = []
        seen_uris: set[str] = set()
        # Prefer pure-Python CUE/ISO expanded tracks and hide giant unsplit image blobs
        for vt in container_tracks:
            if vt["uri"] not in seen_uris:
                tracks.append(vt)
                seen_uris.add(vt["uri"])

        visible_files = [rel for rel in fs_files if rel not in replaced_blobs]
        idx_map = self.indexer.get_cached_tracks_map(visible_files) if self.indexer else {}
        use_fast = (recursive and len(visible_files) > 150) or len(visible_files) > 250
        for rel in visible_files:
            seen_uris.add(rel)
            if rel in idx_map:
                tracks.append(idx_map[rel])
                continue
            raw = mpd_by_uri.get(rel) or {"file": rel}
            t = self.norm_track(raw, fast=use_fast)
            if t["ext"] in AUDIO_EXTS or not t["ext"]:
                tracks.append(t)
        for ct in mpd_cue_tracks:
            if ct["uri"] not in seen_uris and ct["uri"] not in replaced_blobs:
                tracks.append(ct)
                seen_uris.add(ct["uri"])
        if not fs_files and not container_tracks and mpd_by_uri and not recursive:
            for u, raw in mpd_by_uri.items():
                if u not in seen_uris and u not in replaced_blobs:
                    t = self.norm_track(raw)
                    if t["ext"] in AUDIO_EXTS or not t["ext"]:
                        tracks.append(t)

        tracks = self.sort_tracks(tracks, sort_by)

        fmt_counts: dict[str, int] = {}
        total_dur = 0.0
        albums_seen: set[str] = set()
        discs_seen: set[int] = set()
        has_hires = False
        has_dsd = False
        has_mqa = False
        hires_count = dsd_count = mqa_count = lossless_count = lossy_count = corrupt_count = 0
        for t in tracks:
            total_dur += t["duration"]
            tier = t["format"].get("tier", "LOSSLESS")
            b = t.get("audio_badge") or {}
            if b.get("corrupt"):
                corrupt_count += 1
            if b.get("is_mqa"):
                has_mqa = True
                mqa_count += 1
            if tier == "DSD":
                has_dsd = True
                dsd_count += 1
            elif tier == "HI-RES":
                has_hires = True
                hires_count += 1
            elif tier == "LOSSY":
                lossy_count += 1
            else:
                lossless_count += 1
            ext_u = (t["format"].get("codec") or t["ext"].replace(".", "").upper() or "AUDIO")
            if ext_u.startswith("DSD"):
                ext_u = "DSD"
            fmt_counts[ext_u] = fmt_counts.get(ext_u, 0) + 1
            if t["album"]:
                albums_seen.add(t["album"])
            if t["disc_num"]:
                discs_seen.add(t["disc_num"])

        return {
            "path": clean,
            "folders": folders,
            "tracks": tracks,
            "summary": {
                "subfolder_count": len(folders),
                "track_count": len(tracks),
                "total_duration": round(total_dur, 1),
                "formats": fmt_counts,
                "has_hires": has_hires,
                "has_dsd": has_dsd,
                "has_mqa": has_mqa,
                "hires_count": hires_count,
                "dsd_count": dsd_count,
                "mqa_count": mqa_count,
                "lossless_count": lossless_count,
                "lossy_count": lossy_count,
                "corrupt_count": corrupt_count,
                "albums_count": len(albums_seen),
                "discs": sorted(discs_seen),
            },
        }

    def list_recursive_uris(self, path: str, limit: int = 5000) -> list[str]:
        clean = path.strip("/")
        if any(part == ".." for part in clean.split("/") if part):
            raise ValueError("Invalid folder path")
        # Fast real-filesystem walk + container expansion in natural disc/track order
        _, fs_files = self._fs_walk_tracks(clean, recursive=True, limit=limit)
        cue_rels, iso_rels = self._fs_list_containers(clean, recursive=True, limit=400)
        container_tracks, replaced_blobs = self._expand_containers(cue_rels, iso_rels)
        if fs_files or container_tracks:
            merged: list[str] = [t["uri"] for t in container_tracks]
            seen = set(merged)
            for f in fs_files:
                if f not in replaced_blobs and f not in seen:
                    merged.append(f)
                    seen.add(f)
            return sorted(merged, key=self._natural_rel_key)[:limit]
        all_pairs = self.command_kv(f'listallinfo "{mpd_escape(clean)}"')
        tracks = []
        for it in self.group_items(all_pairs, {"file", "directory"}):
            if "file" in it:
                t = self.norm_track(it)
                if t["ext"] in AUDIO_EXTS or not t["ext"]:
                    tracks.append(t)
                    if len(tracks) >= limit:
                        break
        tracks = self.sort_tracks(tracks, "track")
        return [t["uri"] for t in tracks]

    def get_queue(self) -> list[dict[str, Any]]:
        pairs = self.command_kv("playlistinfo")
        items = self.group_items(pairs, {"file"})
        fast = len(items) > 80
        return [self.norm_track(it, fast=fast) for it in items]

    def search(self, query: str, limit: int = 150) -> list[dict[str, Any]]:
        q = query.strip()
        if not q:
            return []
        if self.indexer and self.indexer.active_db_paths():
            tracks = self.indexer.search(q, limit=limit)
            if tracks:
                return tracks
        esc = mpd_escape(q[:120])
        tracks: list[dict[str, Any]] = []
        try:
            pairs = self.command_kv(f'search any "{esc}" window 0:{limit}')
            tracks = [self.norm_track(it, fast=True) for it in self.group_items(pairs, {"file"})]
        except (RuntimeError, ConnectionError, OSError):
            tracks = []
        if not tracks and self.indexer:
            return self.indexer.search(q, limit=limit)
        return tracks

    def track_info(self, uri: str) -> dict[str, Any] | None:
        vt = self._virtual_track_lookup(uri)
        if vt:
            return vt
        if self.indexer:
            cached = self.indexer.get_cached_tracks_map([uri]).get(uri)
            if cached:
                return cached
        try:
            pairs = self.command_kv(f'lsinfo "{mpd_escape(uri)}"')
            items = self.group_items(pairs, {"file"})
            if items:
                return self.norm_track(items[0], include_size=True)
        except (RuntimeError, ConnectionError, OSError):
            pass
        if self.music_root:
            full = safe_mpd_uri(self.music_root, uri)
            if full and os.path.isfile(full):
                return self.norm_track({"file": uri}, include_size=True)
        return None

    def list_albums(self, offset: int = 0, limit: int = 48, query: str = "") -> dict[str, Any]:
        if self.indexer and self.indexer.active_db_paths():
            idx_res = self.indexer.list_albums(offset, limit, query)
            if idx_res.get("total", 0) > 0 or query.strip():
                return idx_res
        pairs: list[tuple[str, str]] = []
        try:
            pairs = self.command_kv("list album group albumartist")
        except (RuntimeError, ConnectionError, OSError):
            pairs = []
        albums: list[dict[str, str]] = []
        cur_artist = ""
        for k, v in pairs:
            if k == "AlbumArtist":
                cur_artist = v
            elif k == "Album" and v:
                albums.append({"album": v, "album_artist": cur_artist})
        if not albums and self.indexer:
            return self.indexer.list_albums(offset, limit, query)
        q = query.strip().lower()
        if q:
            albums = [a for a in albums if q in a["album"].lower() or q in a["album_artist"].lower()]
        total = len(albums)
        return {"total": total, "offset": offset, "limit": limit, "items": albums[offset: offset + limit]}

    def find_album_cover_uri(self, album: str, album_artist: str = "") -> str:
        """Fast lookup of first track URI for an album without parsing audio headers."""
        if self.indexer:
            rows = self.indexer.find_album_tracks(album, album_artist)
            if rows:
                return rows[0]["uri"]
        esc_alb = mpd_escape(album)
        cmds = (
            [f'find album "{esc_alb}" albumartist "{mpd_escape(album_artist)}" window 0:1', f'find album "{esc_alb}" window 0:1']
            if album_artist
            else [f'find album "{esc_alb}" window 0:1']
        )
        for cmd in cmds:
            try:
                for k, v in self.command_kv(cmd):
                    if k == "file" and v:
                        return self._normalize_uri(v)
            except (RuntimeError, ConnectionError, OSError):
                pass
        return ""

    def find_album_tracks(self, album: str, album_artist: str = "") -> list[dict[str, Any]]:
        if self.indexer and self.indexer.active_db_paths():
            idx_tracks = self.indexer.find_album_tracks(album, album_artist)
            if idx_tracks:
                return self.sort_tracks(idx_tracks, "track")
        esc_alb = mpd_escape(album)
        cmd = f'find album "{esc_alb}" albumartist "{mpd_escape(album_artist)}"' if album_artist else f'find album "{esc_alb}"'
        tracks: list[dict[str, Any]] = []
        try:
            pairs = self.command_kv(cmd)
            tracks = [self.norm_track(it, fast=True) for it in self.group_items(pairs, {"file"})]
        except (RuntimeError, ConnectionError, OSError):
            tracks = []
        if not tracks and self.indexer:
            tracks = self.indexer.find_album_tracks(album, album_artist)
        return self.sort_tracks(tracks, "track")

    def list_artists(self, offset: int = 0, limit: int = 60, query: str = "") -> dict[str, Any]:
        if self.indexer and self.indexer.active_db_paths():
            idx_res = self.indexer.list_artists(offset, limit, query)
            if idx_res.get("total", 0) > 0 or query.strip():
                return idx_res
        seen: set[str] = set()
        artists: list[str] = []
        try:
            for k, v in self.command_kv("list albumartist"):
                if k == "AlbumArtist" and v and v not in seen:
                    seen.add(v)
                    artists.append(v)
            if not artists:
                for k, v in self.command_kv("list artist"):
                    if k == "Artist" and v and v not in seen:
                        seen.add(v)
                        artists.append(v)
        except (RuntimeError, ConnectionError, OSError):
            artists = []
        if not artists and self.indexer:
            return self.indexer.list_artists(offset, limit, query)
        artists.sort(key=str.lower)
        q = query.strip().lower()
        if q:
            artists = [a for a in artists if q in a.lower()]
        total = len(artists)
        return {"total": total, "offset": offset, "limit": limit, "items": [{"name": a} for a in artists[offset: offset + limit]]}

    def find_artist_details(self, artist: str) -> dict[str, Any]:
        if self.indexer and self.indexer.active_db_paths():
            idx_det = self.indexer.find_artist_details(artist)
            if idx_det.get("tracks"):
                return idx_det
        esc = mpd_escape(artist)
        by_uri: dict[str, dict[str, Any]] = {}
        for q_cmd in (f'find albumartist "{esc}"', f'find artist "{esc}"'):
            try:
                pairs = self.command_kv(q_cmd)
                for it in self.group_items(pairs, {"file"}):
                    nt = self.norm_track(it, fast=True)
                    if nt["uri"] and nt["uri"] not in by_uri:
                        by_uri[nt["uri"]] = nt
            except Exception:
                pass
        if not by_uri and self.indexer:
            return self.indexer.find_artist_details(artist)
        tracks = sorted(
            by_uri.values(),
            key=lambda t: (
                (t.get("album") or "").lower(),
                t["disc_num"] if t["disc_num"] is not None else 1,
                t["track_num"] if t["track_num"] is not None else 99999,
                t["uri"].lower(),
            ),
        )
        albums_map: dict[str, dict[str, Any]] = {}
        for t in tracks:
            alb = t["album"] or "Single"
            if alb not in albums_map:
                albums_map[alb] = {"album": alb, "album_artist": t["album_artist"] or artist, "year": t["year"], "track_count": 0}
            albums_map[alb]["track_count"] += 1
        return {"artist": artist, "albums": list(albums_map.values()), "tracks": tracks}

    def list_genres(self) -> list[dict[str, str]]:
        genres: list[str] = []
        try:
            pairs = self.command_kv("list genre")
            genres = sorted({v for k, v in pairs if k == "Genre" and v}, key=str.lower)
        except (RuntimeError, ConnectionError, OSError):
            genres = []
        if not genres and self.indexer:
            return self.indexer.list_genres()
        return [{"name": g} for g in genres]

    def find_genre_tracks(self, genre: str, limit: int = 200) -> list[dict[str, Any]]:
        tracks: list[dict[str, Any]] = []
        try:
            pairs = self.command_kv(f'find genre "{mpd_escape(genre)}" window 0:{limit}')
            tracks = [self.norm_track(it) for it in self.group_items(pairs, {"file"})]
        except (RuntimeError, ConnectionError, OSError):
            tracks = []
        if not tracks and self.indexer:
            tracks = self.indexer.find_genre_tracks(genre, limit=limit)
        return self.sort_tracks(tracks, "track")

    def list_playlists(self) -> list[dict[str, Any]]:
        pairs = self.command_kv("listplaylists")
        items = self.group_items(pairs, {"playlist"})
        out = []
        for it in items:
            name = it.get("playlist", "")
            if not name:
                continue
            out.append({"name": name, "last_modified": it.get("Last-Modified", "")})
        out.sort(key=lambda x: x["name"].lower())
        return out

    def get_playlist_tracks(self, name: str) -> list[dict[str, Any]]:
        safe = safe_playlist_name(name)
        if not safe:
            raise ValueError("Invalid playlist name")
        pairs = self.command_kv(f'listplaylistinfo "{mpd_escape(safe)}"')
        return [self.norm_track(it) for it in self.group_items(pairs, {"file"})]


class LRUByteCache:
    def __init__(self, max_bytes: int = 96 * 1024 * 1024):
        self.max_bytes = max_bytes
        self._cur = 0
        self._data: collections.OrderedDict[str, tuple[bytes, str]] = collections.OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: str) -> tuple[bytes, str] | None:
        with self._lock:
            val = self._data.get(key)
            if val is not None:
                self._data.move_to_end(key)
            return val

    def put(self, key: str, data: bytes, mime: str) -> None:
        if len(data) > 4 * 1024 * 1024:
            return
        with self._lock:
            if key in self._data:
                old = self._data.pop(key)
                self._cur -= len(old[0])
            self._data[key] = (data, mime)
            self._cur += len(data)
            while self._cur > self.max_bytes and self._data:
                _, old = self._data.popitem(last=False)
                self._cur -= len(old[0])

    def clear(self) -> None:
        with self._lock:
            self._data.clear()
            self._cur = 0


def _pick_best_image_in_dir(d: str) -> str | None:
    try:
        entries = sorted(os.listdir(d))
    except OSError:
        return None
    lower_map = {e.lower(): e for e in entries}
    for name in COVER_NAMES:
        if name in lower_map:
            fp = os.path.join(d, lower_map[name])
            if os.path.isfile(fp) and not os.path.islink(fp):
                return fp
    imgs = [e for e in entries if e.lower().endswith((".jpg", ".jpeg", ".png", ".webp"))]
    for kw in ("front", "cover", "folder", "album"):
        for e in imgs:
            if kw in e.lower():
                fp = os.path.join(d, e)
                if os.path.isfile(fp) and not os.path.islink(fp):
                    return fp
    for e in imgs:
        fp = os.path.join(d, e)
        if os.path.isfile(fp) and not os.path.islink(fp):
            return fp
    return None


def extract_embedded_cover(full_path: str) -> tuple[bytes, str] | None:
    """Fast extraction of track's own embedded cover artwork via mutagen without walking unrelated folders."""
    if mutagen is None or not full_path or not os.path.isfile(full_path):
        return None
    try:
        mf = mutagen.File(full_path, easy=False)
        if mf is None:
            return None
        pics = getattr(mf, "pictures", None)
        if pics:
            p = pics[0]
            data = getattr(p, "data", b"")
            if data:
                return (bytes(data), str(getattr(p, "mime", "") or "image/jpeg"))
        tags = getattr(mf, "tags", None)
        if tags:
            # ID3 (MP3 / WAV / AIFF / DSF)
            if hasattr(tags, "getall"):
                apics = tags.getall("APIC")
                if apics:
                    pic = next((a for a in apics if getattr(a, "type", 0) == 3), apics[0])
                    if getattr(pic, "data", b""):
                        return (bytes(pic.data), str(getattr(pic, "mime", "") or "image/jpeg"))
            # MP4 / M4A / ALAC
            covr = tags.get("covr") if hasattr(tags, "get") else None
            if covr:
                raw = bytes(covr[0])
                mime = "image/png" if raw.startswith(b"\x89PNG") else "image/jpeg"
                return (raw, mime)
            # Ogg / Opus metadata_block_picture
            mbp = tags.get("metadata_block_picture") if hasattr(tags, "get") else None
            if mbp and isinstance(mbp, list):
                import base64 as _b64
                raw_b = _b64.b64decode(mbp[0])
                if len(raw_b) > 32:
                    off = 4
                    m_len = int.from_bytes(raw_b[off:off + 4], "big"); off += 4
                    mime = raw_b[off:off + m_len].decode("ascii", errors="ignore") or "image/jpeg"; off += m_len
                    d_len = int.from_bytes(raw_b[off:off + 4], "big"); off += 4 + d_len + 16
                    pic_len = int.from_bytes(raw_b[off:off + 4], "big"); off += 4
                    if pic_len > 0 and off + pic_len <= len(raw_b):
                        return (raw_b[off:off + pic_len], mime)
    except Exception:
        return None
    return None


def find_local_cover(music_root: str, rel_path: str, max_depth: int = 5, allow_parent: bool | None = None) -> str | None:
    full = safe_mpd_uri(music_root, rel_path)
    if not full:
        return None
    is_dir = os.path.isdir(full)
    start_dir = full if is_dir else os.path.dirname(full)
    root_real = os.path.realpath(music_root)
    if allow_parent is None:
        allow_parent = (not is_dir) and bool(re.match(r"^(?:cd|disc|disk)\s*0*\d+$", os.path.basename(start_dir), re.I))

    search_dirs = [start_dir]
    if allow_parent:
        search_dirs.append(os.path.dirname(start_dir))
    for d in list(search_dirs):
        if os.path.isdir(d):
            try:
                for sub in sorted(os.listdir(d)):
                    if sub.lower() in COVER_SUBDIRS and os.path.isdir(os.path.join(d, sub)):
                        search_dirs.append(os.path.join(d, sub))
            except OSError:
                pass
    for d in search_dirs:
        if d != root_real and not d.startswith(root_real + os.sep):
            continue
        if not os.path.isdir(d):
            continue
        found = _pick_best_image_in_dir(d)
        if found:
            return found

    if not is_dir:
        return None

    base_depth = full.count(os.sep)
    for dp, dns, _fns in os.walk(full):
        depth = dp.count(os.sep) - base_depth
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith(".")) if depth < max_depth else []
        found = _pick_best_image_in_dir(dp)
        if found:
            return found
    return None


def find_sample_audios_in_dir(music_root: str, rel_dir: str, limit: int = 4, max_depth: int = 6) -> list[str]:
    full = safe_rel_path(music_root, rel_dir)
    if not full or not os.path.isdir(full):
        return []
    root_real = os.path.realpath(music_root)
    base_depth = full.count(os.sep)
    results: list[str] = []
    seen_dirs: set[str] = set()
    for dp, dns, fns in os.walk(full):
        depth = dp.count(os.sep) - base_depth
        dns[:] = sorted(d for d in dns if d not in SKIP_DIRS and not d.startswith(".")) if depth < max_depth else []
        if dp in seen_dirs:
            continue
        for fn in sorted(fns):
            ext = os.path.splitext(fn)[1].lower()
            if ext in AUDIO_EXTS:
                candidate = os.path.join(dp, fn)
                if not os.path.islink(candidate):
                    results.append(os.path.relpath(candidate, root_real).replace("\\", "/"))
                    seen_dirs.add(dp)
                    break
        if len(results) >= limit:
            break
    return results


class RelaxApp:
    def __init__(
        self,
        music_root: str,
        static_dir: str,
        mpd_host: str,
        mpd_port: int,
        dac_card: str,
        navidrome_url: str = "http://127.0.0.1:4533",
        require_auth: bool = False,
        session_secret_file: str = "",
        users_file: str = "",
        brand_name: str = "",
        auto_index: bool = False,
        http_port: int = 4535,
    ):
        self.music_root = music_root
        self.static_dir = static_dir
        self.http_port = int(http_port)
        self.mpd = MPDClient(mpd_host, mpd_port, music_root=music_root)
        self.dac_card = dac_card
        self.navidrome_url = navidrome_url
        self.require_auth = require_auth
        self.users_file = users_file
        self.brand_name = brand_name or socket.gethostname()
        self.state_dir = os.path.dirname(session_secret_file) if session_secret_file else ""
        self.sessions = SessionStore(session_secret_file)
        self.cover_cache = LRUByteCache(96 * 1024 * 1024)
        self._mosaic_cache: dict[str, list[str]] = {}
        self._album_cover_uri: dict[str, str] = {}
        self._cover_miss_cache: dict[str, float] = {}
        self._stream_meta: dict[str, dict[str, Any]] = {}
        self._proxy_urls: dict[str, str] = {}
        self._meta_lock = threading.Lock()
        self._queue_lock = threading.Lock()
        self._users_lock = threading.Lock()
        self._presence_lock = threading.Lock()
        self._presence: dict[str, dict[str, Any]] = {}
        self._user_prefs: dict[str, dict[str, Any]] = {}
        self._play_gen = 0
        self._queue_context = ""
        self.stream_hub = StreamingHub(self.state_dir) if StreamingHub else None
        self.meta_hub = MetadataHub(self.state_dir) if MetadataHub else None
        self._load_stream_meta()
        self._load_user_prefs()
        self.indexer = (
            LibraryIndexer(
                music_root=music_root,
                state_dir=self.state_dir,
                audio_exts=set(AUDIO_EXTS.keys()),
                skip_dirs=SKIP_DIRS,
                norm_track_fn=lambda rel: self.mpd.norm_track({"file": rel}, include_size=False, fast=False),
                max_workers=4,
            )
            if (LibraryIndexer and self.state_dir and music_root)
            else None
        )
        self.mpd.indexer = self.indexer
        if auto_index and self.indexer:
            threading.Timer(2.0, self.indexer.trigger_scan, args=("boot",)).start()

    def _read_users_db(self) -> dict[str, Any]:
        if not self.users_file or not os.path.isfile(self.users_file):
            return {}
        try:
            with open(self.users_file, "r", encoding="utf-8") as fh:
                db = json.load(fh)
            return db if isinstance(db, dict) else {}
        except (OSError, json.JSONDecodeError):
            return {}

    def _write_users_db(self, db: dict[str, Any]) -> None:
        if not self.users_file:
            raise RuntimeError("Local users_file is not configured")
        os.makedirs(os.path.dirname(self.users_file), mode=0o755, exist_ok=True)
        tmp = f"{self.users_file}.tmp.{os.getpid()}"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(db, fh, ensure_ascii=False, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, self.users_file)

    def list_local_users(self) -> list[dict[str, Any]]:
        with self._users_lock:
            db = self._read_users_db()
        users = []
        admin_count = sum(1 for r in db.values() if isinstance(r, dict) and r.get("is_admin"))
        for uname, rec in db.items():
            if not isinstance(rec, dict):
                continue
            is_adm = bool(rec.get("is_admin", False))
            users.append({
                "username": uname,
                "is_admin": is_adm,
                "role": "admin" if is_adm else "listener",
                "locked": bool(is_adm and admin_count <= 1),
            })
        users.sort(key=lambda u: (0 if u["is_admin"] else 1, u["username"].lower()))
        return users

    def upsert_local_user(self, username: str, password: str, role: str = "listener") -> dict[str, Any]:
        uname = str(username or "").strip()
        if not re.match(r"^[a-zA-Z0-9_.-]{2,32}$", uname):
            raise ValueError("Tên tài khoản 2–32 ký tự (a-z, 0-9, _, ., -)")
        pwd = str(password or "")
        if len(pwd) < 4 or len(pwd) > 128:
            raise ValueError("Mật khẩu phải từ 4 đến 128 ký tự")
        is_adm = str(role).strip().lower() == "admin"
        with self._users_lock:
            db = self._read_users_db()
            db[uname] = {"is_admin": is_adm, "hash": hash_local_password(pwd)}
            self._write_users_db(db)
        return {"username": uname, "is_admin": is_adm, "role": "admin" if is_adm else "listener"}

    def delete_local_user(self, username: str) -> None:
        uname = str(username or "").strip()
        if not uname:
            raise ValueError("Thiếu tên tài khoản")
        with self._users_lock:
            db = self._read_users_db()
            if uname not in db:
                raise ValueError("Không tìm thấy tài khoản")
            admin_count = sum(1 for r in db.values() if isinstance(r, dict) and r.get("is_admin"))
            if isinstance(db[uname], dict) and db[uname].get("is_admin") and admin_count <= 1:
                raise ValueError("Không thể xóa tài khoản Admin duy nhất")
            db.pop(uname, None)
            self._write_users_db(db)

    def _user_prefs_path(self) -> str:
        return os.path.join(self.state_dir, "user-prefs.json") if self.state_dir else ""

    def _load_user_prefs(self) -> None:
        p = self._user_prefs_path()
        if not p or not os.path.isfile(p):
            return
        try:
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict):
                self._user_prefs = data
        except (OSError, json.JSONDecodeError):
            self._user_prefs = {}

    def _save_user_prefs(self) -> None:
        p = self._user_prefs_path()
        if not p:
            return
        try:
            os.makedirs(os.path.dirname(p), mode=0o755, exist_ok=True)
            tmp = f"{p}.tmp.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump(self._user_prefs, fh, ensure_ascii=False, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, p)
        except OSError:
            pass

    @staticmethod
    def _clean_text(val: Any, limit: int) -> str:
        s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(val or "")).strip()
        return s[:limit]

    def get_user_vibe(self, username: str) -> str:
        uname = str(username or "").strip()
        if not uname:
            return ""
        with self._presence_lock:
            return str((self._user_prefs.get(uname) or {}).get("vibe", ""))

    def touch_presence(self, username: str, role: str = "listener") -> None:
        uname = str(username or "").strip()
        if not uname:
            return
        now = time.time()
        with self._presence_lock:
            cur = self._presence.get(uname) or {}
            saved_vibe = str((self._user_prefs.get(uname) or {}).get("vibe", ""))
            self._presence[uname] = {
                "username": uname,
                "role": "admin" if role == "admin" else "listener",
                "vibe": cur.get("vibe") or saved_vibe,
                "zone": cur.get("zone") or ("dac" if role == "admin" else "local"),
                "track_title": cur.get("track_title", ""),
                "track_artist": cur.get("track_artist", ""),
                "playing": bool(cur.get("playing", False)),
                "last_seen": now,
            }

    def update_presence(self, username: str, role: str, body: dict[str, Any]) -> dict[str, Any]:
        uname = str(username or "").strip()
        if not uname:
            raise ValueError("Missing username")
        now = time.time()
        safe_role = "admin" if role == "admin" else "listener"
        zone_req = str(body.get("zone", "")).strip().lower()
        safe_zone = "dac" if (safe_role == "admin" and zone_req == "dac") else "local"
        with self._presence_lock:
            cur = self._presence.get(uname) or {}
            saved_vibe = str((self._user_prefs.get(uname) or {}).get("vibe", ""))
            if "vibe" in body:
                vibe = self._clean_text(body.get("vibe"), 32)
                pref = dict(self._user_prefs.get(uname) or {})
                pref["vibe"] = vibe
                pref["updated_at"] = int(now)
                self._user_prefs[uname] = pref
                self._save_user_prefs()
            else:
                vibe = str(cur.get("vibe") or saved_vibe)
            title = self._clean_text(body["track_title"], 120) if "track_title" in body else str(cur.get("track_title", ""))
            artist = self._clean_text(body["track_artist"], 80) if "track_artist" in body else str(cur.get("track_artist", ""))
            playing = bool(body["playing"]) if "playing" in body else bool(cur.get("playing", False))
            self._presence[uname] = {
                "username": uname,
                "role": safe_role,
                "vibe": vibe,
                "zone": safe_zone,
                "track_title": title,
                "track_artist": artist,
                "playing": playing,
                "last_seen": now,
            }
            return dict(self._presence[uname])

    def remove_presence(self, username: str) -> None:
        uname = str(username or "").strip()
        if not uname:
            return
        with self._presence_lock:
            self._presence.pop(uname, None)

    def get_online_presence(self, ttl_sec: float = 45.0) -> list[dict[str, Any]]:
        now = time.time()
        with self._presence_lock:
            expired = [k for k, v in self._presence.items() if (now - float(v.get("last_seen", 0.0))) > ttl_sec]
            for k in expired:
                self._presence.pop(k, None)
            items = []
            for uname, v in self._presence.items():
                items.append({
                    "username": uname,
                    "role": v.get("role", "listener"),
                    "is_admin": v.get("role") == "admin",
                    "vibe": v.get("vibe", ""),
                    "zone": v.get("zone", "local"),
                    "track_title": v.get("track_title", ""),
                    "track_artist": v.get("track_artist", ""),
                    "playing": bool(v.get("playing", False)),
                    "idle_sec": max(0, int(now - float(v.get("last_seen", now)))),
                })
        items.sort(key=lambda u: (0 if u["is_admin"] else (1 if u["playing"] else 2), u["username"].lower()))
        return items

    def _stream_meta_file(self) -> str:
        return os.path.join(self.state_dir, "stream-meta.json") if self.state_dir else ""

    @staticmethod
    def _base_stream_url(u: str) -> str:
        return u.split("?", 1)[0] if u else ""

    def _load_stream_meta(self) -> None:
        sf = self._stream_meta_file()
        if not sf or not os.path.isfile(sf):
            return
        try:
            data = json.loads(_read_text(sf, "{}"))
            if isinstance(data, dict):
                with self._meta_lock:
                    for k, v in list(data.items())[-400:]:
                        if isinstance(v, dict):
                            self._stream_meta[k] = v
                            surl = str(v.get("stream_url") or k)
                            if surl.startswith(("http://", "https://")):
                                pkey = hashlib.sha256(surl.encode("utf-8")).hexdigest()[:24]
                                self._proxy_urls[pkey] = surl
        except Exception:
            pass

    def _record_stream_meta(self, meta: dict[str, Any]) -> str:
        stream_uri = str(meta.get("stream_url") or "").strip()
        if not stream_uri:
            return ""
        pkey = hashlib.sha256(stream_uri.encode("utf-8")).hexdigest()[:24]
        enriched = dict(meta)
        enriched["proxy_url"] = f"/relax-api/stream-proxy?k={pkey}"
        with self._meta_lock:
            if len(self._stream_meta) > 500:
                for old_k in list(self._stream_meta.keys())[:150]:
                    self._stream_meta.pop(old_k, None)
            if len(self._proxy_urls) > 400:
                for old_k in list(self._proxy_urls.keys())[:150]:
                    self._proxy_urls.pop(old_k, None)
            self._stream_meta[stream_uri] = enriched
            self._stream_meta[self._base_stream_url(stream_uri)] = enriched
            self._proxy_urls[pkey] = stream_uri
            sf = self._stream_meta_file()
            if sf:
                try:
                    os.makedirs(os.path.dirname(sf), mode=0o700, exist_ok=True)
                    snap = {k: v for k, v in self._stream_meta.items() if k.startswith(("http://", "https://")) and "?" not in k}
                    if len(snap) < len(self._stream_meta):
                        snap = {v["stream_url"]: v for v in self._stream_meta.values() if v.get("stream_url")}
                    tmp = f"{sf}.tmp.{os.getpid()}"
                    with open(tmp, "w", encoding="utf-8") as fh:
                        json.dump(dict(list(snap.items())[-250:]), fh, ensure_ascii=False)
                    os.chmod(tmp, 0o600)
                    os.replace(tmp, sf)
                except Exception:
                    pass
        return enriched["proxy_url"]

    def enrich_track(self, track: dict[str, Any] | None) -> dict[str, Any] | None:
        if not track:
            return track
        uri = track.get("uri", "")
        if not uri.startswith(("http://", "https://")):
            return track
        with self._meta_lock:
            meta = self._stream_meta.get(uri) or self._stream_meta.get(self._base_stream_url(uri))
        if not meta:
            return track
        out = dict(track)
        if not out.get("title") or out["title"].startswith(("videoplayback", "manifest", "index")) or len(out["title"]) > 55 or re.match(r"^[0-9a-f_-]{12,}", out["title"], re.I) or "http" in out["title"]:
            out["title"] = meta.get("title") or out.get("title")
        if not out.get("artist") or re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", str(out.get("artist", "")), re.I):
            out["artist"] = meta.get("artist") or out.get("artist")
        if not out.get("album") or re.match(r"^[a-z0-9.-]+\.[a-z]{2,}$", str(out.get("album", "")), re.I):
            out["album"] = meta.get("album") or meta.get("source") or ""
        if not out.get("duration") and meta.get("duration"):
            out["duration"] = float(meta["duration"])
        out["stream_source"] = meta.get("source")
        out["original_url"] = meta.get("original_url")
        if meta.get("ext") == ".flac":
            fmt = dict(out.get("format") or {})
            fmt["codec"] = "FLAC"
            if meta.get("is_hires"):
                fmt["tier"] = "HI-RES"
            out["format"] = fmt
            ab = dict(out.get("audio_badge") or {})
            ab["codec"] = "FLAC"
            out["audio_badge"] = ab
        if meta.get("cover_url"):
            out["cover_url"] = meta["cover_url"]
        if meta.get("proxy_url"):
            out["proxy_url"] = meta["proxy_url"]
        if meta.get("is_mqa") or meta.get("is_hires"):
            badge = dict(out.get("audio_badge") or {})
            if meta.get("is_hires"):
                badge["is_hires"] = True
                badge["hires_label"] = "HI-RES AUDIO"
            if meta.get("is_mqa"):
                badge["is_mqa"] = True
                badge["mqa_type"] = meta.get("mqa_type") or "MQA"
            out["audio_badge"] = badge
        return out

    def service_action(self, body: dict[str, Any]) -> dict[str, Any]:
        unit = str(body.get("unit", "")).strip()
        action = str(body.get("action", "")).strip()
        if action not in {"restart", "claim", "rescan_storage", "enable", "disable", "eco_standby", "enable_all_endpoints", "system_poweroff"}:
            raise ValueError(f"Hành động dịch vụ không hợp lệ: {action}")
        if action == "system_poweroff":
            if body.get("confirm") is not True:
                raise ValueError("Yêu cầu xác nhận confirm=true trước khi tắt hệ thống")
            try:
                self.mpd.command_ok("stop")
            except Exception:
                pass
            unit = "system"
        elif action in {"restart", "claim", "enable", "disable"} and unit not in ALLOWED_SERVICE_UNITS:
            raise ValueError(f"Dịch vụ không nằm trong danh sách cho phép: {unit}")
        if action == "disable" and unit == "mpd":
            raise ValueError("Không thể tắt dịch vụ phát cốt lõi MPD")
        if not self.state_dir:
            raise RuntimeError("State directory not configured for service actions")
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        req_path = os.path.join(self.state_dir, "service-action.req")
        tmp_path = f"{req_path}.tmp.{threading.get_ident()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"unit": unit or "mpd", "action": action, "ts": int(time.time())}))
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, req_path)
        return {"ok": True, "unit": unit or "mpd", "action": action}

    def _resolve_stream_item(self, body: dict[str, Any]) -> dict[str, Any]:
        provider = str(body.get("provider", "")).strip().lower()
        mode_id = str(body.get("id", "")).strip()
        if provider == "tidal":
            if not self.stream_hub:
                raise RuntimeError("StreamingHub chưa khởi tạo")
            if not mode_id:
                raise ValueError("Thiếu TIDAL track ID")
            return self.stream_hub.resolve_tidal_stream(mode_id)
        if provider == "ytmusic":
            if not re.match(r"^[A-Za-z0-9_-]{6,20}$", mode_id):
                raise ValueError("YouTube Music videoId không hợp lệ")
            res = resolve_stream_audio(f"https://music.youtube.com/watch?v={mode_id}")
            if body.get("title"):
                res["title"] = str(body["title"])[:160]
            if body.get("artist"):
                res["artist"] = str(body["artist"])[:160]
            if body.get("album"):
                res["album"] = str(body["album"])[:160]
            if str(body.get("cover_url", "")).startswith("https://"):
                res["cover_url"] = str(body["cover_url"])
            res["source"] = "YouTube Music"
            return res
        if provider == "radio":
            st_match = next((r for r in RADIO_STATIONS if r["id"] == mode_id), None)
            if not st_match:
                raise ValueError("Không tìm thấy đài Radio")
            return {
                "stream_url": st_match["stream_url"],
                "original_url": st_match["stream_url"],
                "title": st_match["title"],
                "artist": st_match["artist"],
                "album": st_match["album"],
                "source": "Lossless Radio",
                "ext": ".flac",
                "duration": 0.0,
            }

        raw_url = str(body.get("url", "")).strip()
        sp = resolve_spotify_oembed(raw_url)
        if sp and self.stream_hub:
            q = sp["title"]
            sres = self.stream_hub.search_all(q, provider="all", limit=3)
            picked = next((it for it in sres.get("items", []) if it.get("provider") == "tidal"), None) or (sres.get("items") or [None])[0]
            if not picked:
                raise RuntimeError(f"Không tìm thấy '{q}' trên TIDAL / YouTube Music")
            resolved = self._resolve_stream_item(picked["play_ref"])
            resolved["original_url"] = raw_url
            if sp.get("cover_url") and not resolved.get("cover_url"):
                resolved["cover_url"] = sp["cover_url"]
            resolved["source"] = f"Spotify → {resolved.get('source', 'Stream')}"
            return resolved
        return resolve_stream_audio(raw_url)

    def handle_stream_resolve(self, body: dict[str, Any]) -> dict[str, Any]:
        resolved = self._resolve_stream_item(body)
        proxy_url = self._record_stream_meta(resolved)
        if proxy_url:
            resolved["proxy_url"] = proxy_url
        return {"ok": True, "resolved": resolved}

    def handle_stream_url(self, body: dict[str, Any]) -> dict[str, Any]:
        mode = str(body.get("mode", "play")).strip()
        if mode not in {"play", "enqueue"}:
            mode = "play"
        resolved = self._resolve_stream_item(body)
        stream_uri = resolved["stream_url"]
        proxy_url = self._record_stream_meta(resolved)
        if proxy_url:
            resolved["proxy_url"] = proxy_url
        esc_uri = mpd_escape(stream_uri)
        with self._meta_lock:
            self._play_gen += 1
            if mode == "play":
                self._queue_context = str(body.get("context_label") or resolved.get("source") or "Stream").strip()
        with self._queue_lock:
            if mode == "play":
                self.mpd.command_list(["clear", f'add "{esc_uri}"', "play 0"])
            else:
                self.mpd.command_ok(f'add "{esc_uri}"')
        st = self.mpd.get_status()
        if st.get("current"):
            st["current"] = self.enrich_track(st["current"])
        return {"ok": True, "mode": mode, "resolved": resolved, "status": st}

    def handle_stream_batch(self, body: dict[str, Any]) -> dict[str, Any]:
        items = body.get("items")
        if not isinstance(items, list) or not items:
            raise ValueError("Thiếu danh sách bài phát")
        mode = str(body.get("mode", "play")).strip()
        start_idx = max(0, min(len(items) - 1, int(body.get("start_index", 0))))
        ordered = items[start_idx:] + items[:start_idx] if mode == "play" else items
        picked = ordered[:20]
        first = self._resolve_stream_item(picked[0])
        proxy_url = self._record_stream_meta(first)
        if proxy_url:
            first["proxy_url"] = proxy_url
        esc_first = mpd_escape(first["stream_url"])

        with self._meta_lock:
            self._play_gen += 1
            gen = self._play_gen
            if mode == "play":
                self._queue_context = str(body.get("context_label") or first.get("source") or "Streaming").strip()

        with self._queue_lock:
            if mode == "play":
                self.mpd.command_list(["clear", f'add "{esc_first}"', "play 0"])
            else:
                self.mpd.command_ok(f'add "{esc_first}"')

        rest = picked[1:]
        if rest:
            def _bg_enqueue() -> None:
                for it in rest:
                    with self._meta_lock:
                        if self._play_gen != gen:
                            return
                    try:
                        res = self._resolve_stream_item(it)
                        self._record_stream_meta(res)
                        with self._queue_lock:
                            with self._meta_lock:
                                if self._play_gen != gen:
                                    return
                            self.mpd.command_ok(f'add "{mpd_escape(res["stream_url"])}"')
                    except Exception:
                        pass
            threading.Thread(target=_bg_enqueue, daemon=True).start()

        st = self.mpd.get_status()
        if st.get("current"):
            st["current"] = self.enrich_track(st["current"])
        return {"ok": True, "resolved": first, "queued_total": len(picked), "status": st}

    def read_runtime_telemetry(self) -> dict[str, Any]:
        runtime: dict[str, Any] = {}
        if self.state_dir:
            rf = os.path.join(self.state_dir, "live-runtime.json")
            if os.path.isfile(rf):
                try:
                    runtime = json.loads(_read_text(rf, "{}"))
                except json.JSONDecodeError:
                    runtime = {}
        topo: dict[str, Any] = runtime.get("usb_topology") or {}
        if not topo and os.path.isfile("/run/lemina-usb-topology.json"):
            try:
                topo = json.loads(_read_text("/run/lemina-usb-topology.json", "{}"))
            except json.JSONDecodeError:
                topo = {}
        return {
            "services": runtime.get("services") or [],
            "alsa_owner": runtime.get("alsa_owner", ""),
            "alsa_idle": runtime.get("alsa_idle", True),
            "dac_capabilities": runtime.get("dac_capabilities") or [],
            "hardware": runtime.get("hardware") or {},
            "usb_topology": topo,
            "audio_settings": self.get_audio_settings(runtime.get("audio_settings")),
            "updated_utc": runtime.get("updated_utc"),
        }

    def get_audio_settings(self, runtime_override: dict[str, Any] | None = None) -> dict[str, Any]:
        if self.state_dir:
            sf = os.path.join(self.state_dir, "audio-settings.json")
            if os.path.isfile(sf):
                try:
                    return validate_audio_settings(json.loads(_read_text(sf, "{}")))
                except json.JSONDecodeError:
                    pass
        if isinstance(runtime_override, dict) and runtime_override:
            return validate_audio_settings(runtime_override)
        return dict(DEFAULT_AUDIO_SETTINGS)

    def save_audio_settings(self, body: dict[str, Any]) -> dict[str, Any]:
        validated = validate_audio_settings(body)
        if not self.state_dir:
            raise RuntimeError("State directory not configured for persistent audio settings")
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        payload = json.dumps(validated, ensure_ascii=False, indent=2)
        req_path = os.path.join(self.state_dir, "audio-settings.req")
        tmp_path = f"{req_path}.tmp.{threading.get_ident()}"
        with open(tmp_path, "w", encoding="utf-8") as fh:
            fh.write(payload)
        os.chmod(tmp_path, 0o644)
        os.replace(tmp_path, req_path)
        return validated

    def get_folder_mosaic(self, rel_dir: str) -> list[str]:
        with self._meta_lock:
            cached = self._mosaic_cache.get(rel_dir)
        if cached is not None:
            return cached
        samples = find_sample_audios_in_dir(self.music_root, rel_dir, limit=8, max_depth=6)
        picked: list[str] = []
        for s in samples:
            if len(picked) >= 4:
                break
            if self.get_cover(uri=s):
                picked.append(s)
        with self._meta_lock:
            self._mosaic_cache[rel_dir] = picked
        return picked

    def get_cover(self, uri: str = "", album: str = "", album_artist: str = "", prefer: str = "") -> tuple[bytes, str] | None:
        key = f"u:{uri}|a:{album}|aa:{album_artist}|p:{prefer}"
        cached = self.cover_cache.get(key)
        if cached:
            return cached
        with self._meta_lock:
            missed_at = self._cover_miss_cache.get(key)
        if missed_at and (time.monotonic() - missed_at) < 45.0:
            return None

        if prefer == "artist" and album_artist and self.meta_hub and self.meta_hub.is_enabled():
            try:
                art_res = self.meta_hub.get_artist_image(album_artist)
                if art_res:
                    self.cover_cache.put(key, art_res[0], art_res[1])
                    return art_res
            except Exception:
                pass

        target_uri = uri
        if not target_uri and album:
            with self._meta_lock:
                target_uri = self._album_cover_uri.get(f"{album}|{album_artist}", "")
            if not target_uri:
                try:
                    target_uri = self.mpd.find_album_cover_uri(album, album_artist)
                    if target_uri:
                        with self._meta_lock:
                            if len(self._album_cover_uri) > 1000:
                                self._album_cover_uri.clear()
                            self._album_cover_uri[f"{album}|{album_artist}"] = target_uri
                except Exception:
                    pass
        if not target_uri and album_artist and self.mpd.indexer:
            try:
                det = self.mpd.indexer.find_artist_details(album_artist)
                target_uri = det.get("cover_uri") or ""
            except Exception:
                pass
        if not target_uri:
            return None

        full = safe_mpd_uri(self.music_root, target_uri)
        if full:
            if os.path.isfile(full):
                emb = extract_embedded_cover(full)
                if emb:
                    self.cover_cache.put(key, emb[0], emb[1])
                    return emb
                local_img = find_local_cover(self.music_root, target_uri, max_depth=3)
                if local_img:
                    ext = os.path.splitext(local_img)[1].lower()
                    mime = MIME_BY_EXT.get(ext, "image/jpeg")
                    try:
                        with open(local_img, "rb") as fh:
                            raw = fh.read(4 * 1024 * 1024)
                        self.cover_cache.put(key, raw, mime)
                        return (raw, mime)
                    except OSError:
                        pass
                for cmd in ("readpicture", "albumart"):
                    try:
                        res = self.mpd.fetch_binary(cmd, target_uri)
                        if res:
                            self.cover_cache.put(key, res[0], res[1])
                            return res
                    except Exception:
                        pass
            elif os.path.isdir(full):
                local_img = find_local_cover(self.music_root, target_uri, max_depth=4)
                if local_img:
                    ext = os.path.splitext(local_img)[1].lower()
                    mime = MIME_BY_EXT.get(ext, "image/jpeg")
                    try:
                        with open(local_img, "rb") as fh:
                            raw = fh.read(4 * 1024 * 1024)
                        self.cover_cache.put(key, raw, mime)
                        return (raw, mime)
                    except OSError:
                        pass
                samples = find_sample_audios_in_dir(self.music_root, target_uri, limit=4, max_depth=6)
                for s in samples:
                    s_full = safe_mpd_uri(self.music_root, s)
                    if s_full:
                        emb = extract_embedded_cover(s_full)
                        if emb:
                            self.cover_cache.put(key, emb[0], emb[1])
                            return emb
                    for cmd in ("readpicture", "albumart"):
                        try:
                            res = self.mpd.fetch_binary(cmd, s)
                            if res:
                                self.cover_cache.put(key, res[0], res[1])
                                return res
                        except Exception:
                            pass

        if album and self.meta_hub and self.meta_hub.is_enabled():
            try:
                alb_res = self.meta_hub.get_album_image(album, album_artist)
                if alb_res:
                    self.cover_cache.put(key, alb_res[0], alb_res[1])
                    return alb_res
            except Exception:
                pass

        with self._meta_lock:
            if len(self._cover_miss_cache) > 1000:
                self._cover_miss_cache.clear()
            self._cover_miss_cache[key] = time.monotonic()
        return None

    def _mpd_add_target(self, uri: str) -> str:
        if uri.startswith(("http://", "https://", "file://")):
            return uri
        return uri

    def _mpd_abs_file_uri(self, uri: str) -> str | None:
        full = safe_mpd_uri(self.music_root, uri) if self.music_root else None
        if full and os.path.isfile(full):
            root_real = os.path.realpath(self.music_root)
            if os.path.isdir("/var/lib/mpd/direct") and full.startswith(root_real + os.sep):
                rel = os.path.relpath(full, root_real).replace("\\", "/")
                return f"file:///var/lib/mpd/direct/{rel}"
            return f"file://{full}"
        return None

    def _internal_stream_token(self, uri: str) -> str:
        msg = f"internal:{uri}".encode("utf-8")
        return hmac.new(self.sessions._secret, msg, hashlib.sha256).hexdigest()

    def verify_internal_stream_token(self, uri: str, token: str) -> bool:
        if not uri or not token:
            return False
        return hmac.compare_digest(self._internal_stream_token(uri), token)

    def _mpd_add_single(self, u: str, prefer_abs: bool = False) -> bool:
        low = u.lower()
        if re.search(r"\.iso/track\d{1,4}$", low):
            vt = self.mpd._virtual_track_lookup(u)
            if not vt:
                raise RuntimeError(f"Không đọc được track SACD ISO: {u}")
            if vt.get("iso_dst"):
                raise ValueError("File SACD ISO nén DST: đã tách danh sách & thời lượng từng bài; để phát trực tiếp qua DAC cần giải nén bằng sacd_extract sang .dsf/.dff.")
            tok = urllib.parse.quote(self._internal_stream_token(u))
            q_u = urllib.parse.quote(u)
            loop_url = f"http://127.0.0.1:{self.http_port}/relax-api/stream?uri={q_u}&itok={tok}"
            self.mpd.command_ok(f'add "{mpd_escape(loop_url)}"')
            return prefer_abs

        if re.search(r"\.cue/track\d{1,4}$", low):
            try:
                self.mpd.command_ok(f'add "{mpd_escape(u)}"')
                return prefer_abs
            except RuntimeError:
                vt = self.mpd._virtual_track_lookup(u)
                if not vt or not vt.get("cue_source_uri"):
                    raise
                abs_src = self._mpd_abs_file_uri(vt["cue_source_uri"])
                if not abs_src:
                    raise
                pairs = self.mpd.command_kv(f'addid "{mpd_escape(abs_src)}"')
                sid = next((v for k, v in pairs if k == "Id" and v.isdigit()), "")
                if sid:
                    st_s = float(vt.get("cue_start") or 0.0)
                    en_s = float(vt.get("cue_end") or 0.0)
                    rng_spec = f"{st_s:.3f}:{en_s:.3f}" if en_s > st_s else f"{st_s:.3f}:"
                    self.mpd.command_ok(f"rangeid {sid} {rng_spec}")
                return True

        if prefer_abs:
            abs_u = self._mpd_abs_file_uri(u) or u
            self.mpd.command_ok(f'add "{mpd_escape(abs_u)}"')
            return True
        try:
            self.mpd.command_ok(f'add "{mpd_escape(u)}"')
            return False
        except RuntimeError:
            abs_u = self._mpd_abs_file_uri(u)
            if not abs_u:
                raise
            self.mpd.command_ok(f'add "{mpd_escape(abs_u)}"')
            return True

    def _mpd_add_chunk(self, chunk: list[str], prefer_abs: bool = False) -> bool:
        if not chunk:
            return prefer_abs
        has_virtual = any(re.search(r"\.(?:cue|iso)/track\d{1,4}$", u, re.I) for u in chunk)
        if not has_virtual:
            if prefer_abs:
                abs_targets = [self._mpd_abs_file_uri(u) or u for u in chunk]
                try:
                    self.mpd.command_list([f'add "{mpd_escape(a)}"' for a in abs_targets])
                    return True
                except RuntimeError:
                    pass
            else:
                try:
                    self.mpd.command_list([f'add "{mpd_escape(u)}"' for u in chunk])
                    return False
                except RuntimeError:
                    pass
        used_abs = prefer_abs
        for u in chunk:
            used_abs = self._mpd_add_single(u, prefer_abs=used_abs) or used_abs
        return used_abs

    def _queue_and_play_uris(self, uris: list[str], start_idx: int = 0, clear_first: bool = True, shuffle_mode: bool = False) -> None:
        if not uris:
            return
        if shuffle_mode:
            import random as _rand
            uris = list(uris)
            _rand.shuffle(uris)
            start_idx = 0
        else:
            start_idx = max(0, min(len(uris) - 1, start_idx))

        if not clear_first:
            with self._queue_lock:
                for i in range(0, len(uris), 40):
                    self._mpd_add_chunk(uris[i:i + 40])
            return

        with self._meta_lock:
            self._play_gen += 1
            gen = self._play_gen

        # Rotate around start_idx if > 4 so the target track starts in < 0.3s
        if start_idx > 4 and len(uris) > 5:
            ordered = uris[start_idx:] + uris[:start_idx]
            first_play_pos = 0
        else:
            ordered = uris
            first_play_pos = start_idx

        head_end = max(1, first_play_pos + 1)
        immediate = ordered[:head_end]
        rest = ordered[head_end:]

        used_abs = False
        with self._queue_lock:
            with self._meta_lock:
                if self._play_gen != gen:
                    return
            self.mpd.command_ok("clear")
            used_abs = self._mpd_add_chunk(immediate)
            self.mpd.command_ok(f"play {first_play_pos}")

        if rest:
            def _bg_append() -> None:
                pref_abs = used_abs
                for i in range(0, len(rest), 5):
                    with self._meta_lock:
                        if self._play_gen != gen:
                            return
                    with self._queue_lock:
                        with self._meta_lock:
                            if self._play_gen != gen:
                                return
                        try:
                            pref_abs = self._mpd_add_chunk(rest[i:i + 5], prefer_abs=pref_abs)
                        except Exception:
                            return
            threading.Thread(target=_bg_append, daemon=True).start()

    def _validate_uri_list(self, raw_uris: Any, limit: int = 5000) -> list[str]:
        if not isinstance(raw_uris, list) or not raw_uris:
            raise ValueError("Missing track URI list")
        valid: list[str] = []
        for item in raw_uris[:limit]:
            u = str(item or "").strip()
            if not safe_mpd_uri(self.music_root, u):
                raise ValueError("Invalid track URI in list")
            valid.append(u)
        return valid

    def handle_transport(self, body: dict[str, Any]) -> dict[str, Any]:
        action = str(body.get("action", "")).strip()
        if action == "play":
            self.mpd.command_ok("play")
        elif action == "pause":
            self.mpd.command_ok("pause 1")
        elif action == "toggle":
            st = self.mpd.get_status()
            if st["state"] == "play":
                self.mpd.command_ok("pause 1")
            elif st["state"] == "pause":
                self.mpd.command_ok("pause 0")
            else:
                self.mpd.command_ok("play")
        elif action == "stop":
            self.mpd.command_ok("stop")
        elif action == "next":
            self.mpd.command_ok("next")
        elif action == "prev":
            self.mpd.command_ok("previous")
        elif action == "seek":
            sec = max(0.0, float(body.get("seconds", 0.0)))
            self.mpd.command_ok(f"seekcur {sec:.2f}")
        elif action == "set_repeat":
            self.mpd.command_ok(f"repeat {1 if body.get('value') else 0}")
        elif action == "set_random":
            self.mpd.command_ok(f"random {1 if body.get('value') else 0}")
        elif action == "set_single":
            self.mpd.command_ok(f"single {1 if body.get('value') else 0}")
        elif action == "clear_queue":
            with self._meta_lock:
                self._play_gen += 1
                self._queue_context = ""
            with self._queue_lock:
                self.mpd.command_ok("clear")
        elif action == "play_queue_pos":
            pos = int(body.get("pos", 0))
            if pos < 0:
                raise ValueError("Invalid queue position")
            with self._queue_lock:
                self.mpd.command_ok(f"play {pos}")
        elif action == "remove_queue_pos":
            pos = int(body.get("pos", 0))
            if pos < 0:
                raise ValueError("Invalid queue position")
            with self._queue_lock:
                self.mpd.command_ok(f"delete {pos}")
        elif action == "move_queue":
            src = int(body.get("from", 0))
            dst = int(body.get("to", 0))
            if src < 0 or dst < 0:
                raise ValueError("Invalid queue positions")
            with self._queue_lock:
                self.mpd.command_ok(f"move {src} {dst}")
        elif action == "play_uri":
            uri = str(body.get("uri", "")).strip()
            if not safe_mpd_uri(self.music_root, uri):
                raise ValueError("Invalid track URI")
            with self._meta_lock:
                self._queue_context = str(body.get("context_label") or os.path.basename(os.path.dirname(uri)) or "Track đơn").strip()
            self._queue_and_play_uris([uri], start_idx=0, clear_first=True)
        elif action == "enqueue_uri":
            uri = str(body.get("uri", "")).strip()
            if not safe_mpd_uri(self.music_root, uri):
                raise ValueError("Invalid track URI")
            with self._queue_lock:
                self._mpd_add_chunk([uri])
        elif action == "play_uris":
            uris = self._validate_uri_list(body.get("uris"))
            start_idx = max(0, min(len(uris) - 1, int(body.get("start_index", 0))))
            with self._meta_lock:
                self._queue_context = str(body.get("context_label") or f"Danh sách ({len(uris)} bài)").strip()
            self._queue_and_play_uris(uris, start_idx=start_idx, clear_first=True)
        elif action == "enqueue_uris":
            uris = self._validate_uri_list(body.get("uris"))
            self._queue_and_play_uris(uris, clear_first=False)
        elif action == "play_folder":
            path = str(body.get("path", "")).strip("/")
            if not path or not safe_rel_path(self.music_root, path):
                raise ValueError("Invalid folder path")
            start_idx = max(0, int(body.get("start_index", 0)))
            shuffle_mode = bool(body.get("shuffle", False))
            uris = self.mpd.list_recursive_uris(path, limit=5000)
            if not uris:
                raise ValueError("Thư mục này chưa có file nhạc hợp lệ")
            with self._meta_lock:
                self._queue_context = str(body.get("context_label") or f"Thư mục: {os.path.basename(path) or path}").strip()
            self._queue_and_play_uris(uris, start_idx=start_idx, clear_first=True, shuffle_mode=shuffle_mode)
        elif action == "enqueue_folder":
            path = str(body.get("path", "")).strip("/")
            if not path or not safe_rel_path(self.music_root, path):
                raise ValueError("Invalid folder path")
            uris = self.mpd.list_recursive_uris(path, limit=5000)
            if not uris:
                raise ValueError("Thư mục này chưa có file nhạc hợp lệ")
            self._queue_and_play_uris(uris, clear_first=False)
        elif action == "play_album":
            album = str(body.get("album", "")).strip()
            aa = str(body.get("album_artist", "")).strip()
            if not album:
                raise ValueError("Missing album name")
            tracks = self.mpd.find_album_tracks(album, aa)
            if not tracks:
                raise ValueError("Album not found")
            start_idx = max(0, min(len(tracks) - 1, int(body.get("start_index", 0))))
            with self._meta_lock:
                self._queue_context = f"Album: {album}"
            self._queue_and_play_uris([t["uri"] for t in tracks], start_idx=start_idx, clear_first=True)
        elif action == "enqueue_album":
            album = str(body.get("album", "")).strip()
            aa = str(body.get("album_artist", "")).strip()
            if not album:
                raise ValueError("Missing album name")
            tracks = self.mpd.find_album_tracks(album, aa)
            if not tracks:
                raise ValueError("Album not found")
            self._queue_and_play_uris([t["uri"] for t in tracks], clear_first=False)
        elif action == "play_artist":
            artist = str(body.get("artist", "")).strip()
            if not artist:
                raise ValueError("Missing artist name")
            tracks = self.mpd.find_artist_details(artist).get("tracks") or []
            if not tracks:
                raise ValueError("Artist has no tracks")
            start_idx = max(0, min(len(tracks) - 1, int(body.get("start_index", 0))))
            with self._meta_lock:
                self._queue_context = f"Nghệ sĩ: {artist}"
            self._queue_and_play_uris([t["uri"] for t in tracks], start_idx=start_idx, clear_first=True)
        elif action == "enqueue_artist":
            artist = str(body.get("artist", "")).strip()
            if not artist:
                raise ValueError("Missing artist name")
            tracks = self.mpd.find_artist_details(artist).get("tracks") or []
            if not tracks:
                raise ValueError("Artist has no tracks")
            self._queue_and_play_uris([t["uri"] for t in tracks], clear_first=False)
        elif action == "play_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            start_idx = max(0, int(body.get("start_index", 0)))
            with self._meta_lock:
                self._play_gen += 1
                self._queue_context = f"Playlist: {name}"
            with self._queue_lock:
                self.mpd.command_list(["clear", f'load "{mpd_escape(name)}"', f"play {start_idx}"])
        elif action == "enqueue_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            with self._queue_lock:
                self.mpd.command_ok(f'load "{mpd_escape(name)}"')
        elif action == "save_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            esc = mpd_escape(name)
            try:
                self.mpd.command_ok(f'rm "{esc}"')
            except RuntimeError:
                pass
            self.mpd.command_ok(f'save "{esc}"')
        elif action == "add_to_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            uris = self._validate_uri_list(body.get("uris"))
            esc = mpd_escape(name)
            self.mpd.command_list([f'playlistadd "{esc}" "{mpd_escape(u)}"' for u in uris])
        elif action == "remove_from_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            pos = int(body.get("pos", 0))
            if pos < 0:
                raise ValueError("Invalid playlist position")
            self.mpd.command_ok(f'playlistdelete "{mpd_escape(name)}" {pos}')
        elif action == "delete_playlist":
            name = safe_playlist_name(str(body.get("name", "")))
            if not name:
                raise ValueError("Invalid playlist name")
            self.mpd.command_ok(f'rm "{mpd_escape(name)}"')
        elif action == "rescan":
            with self._meta_lock:
                self._mosaic_cache.clear()
                self._album_cover_uri.clear()
            with _ANALYSIS_CACHE_LOCK:
                _FILE_ANALYSIS_CACHE.clear()
            if self.state_dir:
                try:
                    self.service_action({"unit": "mpd", "action": "rescan_storage"})
                except Exception:
                    pass
            if self.indexer:
                self.indexer.trigger_scan(reason="manual")
            self.mpd.command_ok("update")
        else:
            raise ValueError(f"Unsupported action: {action}")
        return {"ok": True, "action": action, "status": self.mpd.get_status()}


def make_handler(app: RelaxApp):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt: str, *args: Any) -> None:
            return

        def _client_ip(self) -> str:
            return (self.headers.get("CF-Connecting-IP") or self.headers.get("X-Real-IP") or self.client_address[0]).strip()

        def _is_https(self) -> bool:
            return self.headers.get("X-Forwarded-Proto", "").lower() == "https"

        def _session(self) -> dict[str, Any] | None:
            raw_cookie = self.headers.get("Cookie", "")
            if not raw_cookie:
                return None
            c = http.cookies.SimpleCookie()
            try:
                c.load(raw_cookie)
            except http.cookies.CookieError:
                return None
            m = c.get(SESSION_COOKIE)
            return app.sessions.verify(m.value if m else None)

        def _require_auth_if_enabled(self) -> bool:
            if not app.require_auth:
                return True
            if self._session() is not None:
                return True
            self._send_json({"error": "Authentication required", "code": "AUTH_REQUIRED"}, 401)
            return False

        def _is_admin_session(self) -> bool:
            if not app.require_auth:
                return True
            sess = self._session()
            if not sess:
                return False
            return bool(sess.get("is_admin"))

        def _require_admin(self) -> bool:
            if not self._require_auth_if_enabled():
                return False
            if self._is_admin_session():
                return True
            self._send_json({"error": "Tài khoản của bạn chỉ có quyền truy cập thư mục và nghe nhạc.", "code": "FORBIDDEN"}, 403)
            return False

        def _send_json(self, obj: Any, status: int = 200, extra_headers: list[tuple[str, str]] | None = None) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            if extra_headers:
                for k, v in extra_headers:
                    self.send_header(k, v)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _send_file(self, full_path: str, mime: str, cache_ctl: str = "no-cache") -> None:
            try:
                size = os.path.getsize(full_path)
            except OSError:
                self._send_json({"error": "Not found"}, 404)
                return
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                spec = rng[6:].split(",", 1)[0].strip()
                m = re.fullmatch(r"(\d*)-(\d*)", spec)
                if not m or (not m.group(1) and not m.group(2)) or size <= 0:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                s_str, e_str = m.groups()
                if not s_str:
                    suffix_len = int(e_str)
                    if suffix_len <= 0:
                        self.send_response(416)
                        self.send_header("Content-Range", f"bytes */{size}")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    start = max(0, size - suffix_len)
                    end = size - 1
                else:
                    start = int(s_str)
                    end = min(int(e_str) if e_str else size - 1, size - 1)
                if start > end or start >= size:
                    self.send_response(416)
                    self.send_header("Content-Range", f"bytes */{size}")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                length = end - start + 1
                self.send_response(206)
                self.send_header("Content-Type", mime)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                self.send_header("Content-Length", str(length))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                with open(full_path, "rb") as fh:
                    fh.seek(start)
                    rem = length
                    while rem > 0:
                        chunk = fh.read(min(65536, rem))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        rem -= len(chunk)
                return

            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Cache-Control", cache_ctl)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with open(full_path, "rb") as fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            try:
                if path == "/relax-api/health":
                    self._send_json({"ok": True, "service": "lemina-relax-v3"})
                    return
                if path == "/relax-api/auth/me":
                    sess = self._session()
                    self._send_json({
                        "require_auth": app.require_auth,
                        "authenticated": (sess is not None) or (not app.require_auth),
                        "user": sess,
                        "brand_name": app.brand_name,
                        "has_navidrome": bool(app.navidrome_url and not app.users_file),
                    })
                    return

                is_loopback_stream = (
                    path == "/relax-api/stream"
                    and self.client_address[0] in ("127.0.0.1", "::1")
                    and app.verify_internal_stream_token((qs.get("uri") or [""])[0], (qs.get("itok") or [""])[0])
                )
                if path.startswith("/relax-api/") and not is_loopback_stream:
                    if not self._require_auth_if_enabled():
                        return

                if path == "/relax-api/status":
                    sess = self._session()
                    is_admin = self._is_admin_session()
                    sess_uname = (sess or {}).get("username") or ("admin" if not app.require_auth else "")
                    if sess_uname:
                        app.touch_presence(sess_uname, "admin" if is_admin else "listener")
                    online_users = app.get_online_presence()
                    user_vibe = app.get_user_vibe(sess_uname)
                    if app.indexer:
                        app.indexer.check_drive_hotplug()
                    if is_admin:
                        mpd_st = app.mpd.get_status()
                        with app._meta_lock:
                            mpd_st["queue_context"] = app._queue_context
                        if mpd_st.get("current"):
                            mpd_st["current"] = app.enrich_track(mpd_st["current"])
                    else:
                        try:
                            mpd_st = {"state": "stop", "stats": app.mpd.get_status().get("stats", {}), "queue_length": 0}
                        except (RuntimeError, ConnectionError, OSError):
                            mpd_st = {"state": "stop", "stats": {}, "queue_length": 0}
                    scan_prog = app.indexer.get_progress() if app.indexer else {"running": False, "phase": "idle", "percent": 0, "total_files": 0, "done_files": 0, "indexed_total": 0}
                    if app.indexer and (mpd_st.get("stats", {}).get("songs", 0) or 0) < scan_prog.get("indexed_total", 0):
                        idx_stats = app.indexer.summary_stats()
                        if idx_stats.get("songs", 0) > (mpd_st.get("stats", {}).get("songs", 0) or 0):
                            mpd_st["stats"] = idx_stats
                    if not is_admin:
                        self._send_json({
                            "brand_name": app.brand_name,
                            "role": "listener",
                            "mpd": {"stats": mpd_st.get("stats", {}), "updating_db": bool(mpd_st.get("updating_db"))},
                            "scan": scan_prog,
                            "dac": {"detected": False, "active": False},
                            "system": {},
                            "runtime": {"services": []},
                            "online_users": online_users,
                            "user_vibe": user_vibe,
                        })
                        return
                    dac_info = parse_hw_params(app.dac_card)
                    rt = app.read_runtime_telemetry()
                    audio_cfg = rt["audio_settings"]
                    self._send_json({
                        "brand_name": app.brand_name,
                        "role": "admin",
                        "mpd": mpd_st,
                        "scan": scan_prog,
                        "dac": dac_info,
                        "system": read_system_metrics(app.music_root),
                        "runtime": rt,
                        "online_users": online_users,
                        "user_vibe": user_vibe,
                        "metadata_enabled": app.meta_hub.is_enabled() if app.meta_hub else False,
                        "transport_policy": {
                            "bit_perfect": audio_cfg["bit_perfect"],
                            "mqa_passthrough": audio_cfg.get("mqa_passthrough", True),
                            "mixer_type": "none" if audio_cfg["bit_perfect"] else "software",
                            "dsp": "off" if audio_cfg["bit_perfect"] else "soxr",
                            "resample": "off" if (audio_cfg["bit_perfect"] and not audio_cfg["max_sample_rate"]) else f"max {audio_cfg['max_sample_rate']} Hz",
                            "dsd_mode": audio_cfg["dsd_mode"],
                            "bit_perfect_status": "BIT_PERFECT_HW" if audio_cfg["bit_perfect"] else "MANAGED_DSP",
                            "dac_model": dac_info.get("dac_model") or "Chưa phát hiện DAC",
                            "transport_mode": dac_info.get("transport_mode") or "AUTO",
                        },
                    })
                elif path == "/relax-api/audio-settings":
                    if not self._require_admin():
                        return
                    rt = app.read_runtime_telemetry()
                    self._send_json({
                        "settings": rt["audio_settings"],
                        "hardware": rt["hardware"],
                        "dac_capabilities": rt["dac_capabilities"],
                        "usb_topology": rt["usb_topology"],
                    })
                elif path == "/relax-api/admin/users":
                    if not self._require_admin():
                        return
                    self._send_json({"users": app.list_local_users()})
                elif path == "/relax-api/presence":
                    sess = self._session()
                    sess_uname = (sess or {}).get("username") or ("admin" if not app.require_auth else "")
                    self._send_json({
                        "online_users": app.get_online_presence(),
                        "user_vibe": app.get_user_vibe(sess_uname),
                    })
                elif path == "/relax-api/folders":
                    rel = (qs.get("path") or [""])[0]
                    sort_by = (qs.get("sort") or ["track"])[0]
                    rec = (qs.get("recursive") or ["0"])[0] == "1"
                    self._send_json(app.mpd.list_folder(rel, sort_by=sort_by, recursive=rec))
                elif path == "/relax-api/folder-mosaic":
                    rel = (qs.get("path") or [""])[0]
                    if not safe_rel_path(app.music_root, rel):
                        self._send_json({"uris": []})
                        return
                    self._send_json({"path": rel, "uris": app.get_folder_mosaic(rel)})
                elif path == "/relax-api/albums":
                    offset = max(0, int((qs.get("offset") or ["0"])[0]))
                    limit = max(1, min(120, int((qs.get("limit") or ["48"])[0])))
                    q = (qs.get("q") or [""])[0]
                    self._send_json(app.mpd.list_albums(offset, limit, q))
                elif path == "/relax-api/album":
                    album = (qs.get("name") or [""])[0]
                    aa = (qs.get("artist") or [""])[0]
                    if not album:
                        self._send_json({"error": "Missing album name"}, 400)
                        return
                    self._send_json({"album": album, "album_artist": aa, "tracks": app.mpd.find_album_tracks(album, aa)})
                elif path == "/relax-api/artists":
                    offset = max(0, int((qs.get("offset") or ["0"])[0]))
                    limit = max(1, min(120, int((qs.get("limit") or ["60"])[0])))
                    q = (qs.get("q") or [""])[0]
                    self._send_json(app.mpd.list_artists(offset, limit, q))
                elif path == "/relax-api/artist":
                    name = (qs.get("name") or [""])[0]
                    if not name:
                        self._send_json({"error": "Missing artist name"}, 400)
                        return
                    self._send_json(app.mpd.find_artist_details(name))
                elif path == "/relax-api/genres":
                    self._send_json({"items": app.mpd.list_genres()})
                elif path == "/relax-api/genre":
                    name = (qs.get("name") or [""])[0]
                    if not name:
                        self._send_json({"error": "Missing genre name"}, 400)
                        return
                    self._send_json({"genre": name, "tracks": app.mpd.find_genre_tracks(name)})
                elif path == "/relax-api/playlists":
                    self._send_json({"items": app.mpd.list_playlists()})
                elif path == "/relax-api/playlist":
                    name = (qs.get("name") or [""])[0]
                    if not name:
                        self._send_json({"error": "Missing playlist name"}, 400)
                        return
                    self._send_json({"name": name, "tracks": app.mpd.get_playlist_tracks(name)})
                elif path == "/relax-api/track-info":
                    uri = (qs.get("uri") or [""])[0]
                    if not safe_mpd_uri(app.music_root, uri):
                        self._send_json({"error": "Invalid track URI"}, 400)
                        return
                    info = app.mpd.track_info(uri)
                    if not info:
                        self._send_json({"error": "Track not found"}, 404)
                        return
                    self._send_json({"track": info})
                elif path == "/relax-api/search":
                    q = (qs.get("q") or [""])[0]
                    if app.indexer and app.indexer.active_db_paths():
                        rich = app.indexer.search_rich(q, limit=150)
                        self._send_json({
                            "query": q,
                            "folders": rich["folders"],
                            "artists": rich["artists"],
                            "albums": rich["albums"],
                            "tracks": rich["tracks"],
                        })
                    else:
                        tracks = app.mpd.search(q, 150)
                        ql = q.strip().lower()
                        root_folders = app.mpd.list_folder("").get("folders", [])
                        folders = [f for f in root_folders if ql and ql in f["name"].lower()]
                        self._send_json({"query": q, "folders": folders, "artists": [], "albums": [], "tracks": tracks})
                elif path == "/relax-api/queue":
                    if not self._require_admin():
                        return
                    q_items = [app.enrich_track(t) for t in app.mpd.get_queue()]
                    with app._meta_lock:
                        q_ctx = app._queue_context
                    self._send_json({"items": q_items, "context": q_ctx})
                elif path == "/relax-api/streaming/accounts":
                    if not self._require_admin():
                        return
                    if not app.stream_hub:
                        raise RuntimeError("StreamingHub chưa khởi tạo")
                    self._send_json(app.stream_hub.accounts_status())
                elif path == "/relax-api/streaming/radios":
                    self._send_json({"items": RADIO_STATIONS})
                elif path == "/relax-api/streaming/discover":
                    if not app.stream_hub:
                        raise RuntimeError("StreamingHub chưa khởi tạo")
                    self._send_json(app.stream_hub.ytm_discover(limit=24))
                elif path == "/relax-api/stream-proxy":
                    pkey = (qs.get("k") or [""])[0]
                    with app._meta_lock:
                        target_url = app._proxy_urls.get(pkey, "")
                    if not target_url:
                        self._send_json({"error": "Stream proxy token expired or unknown"}, 404)
                        return
                    hdrs = {"User-Agent": "LEMINA-RELAX/3.14"}
                    rng = self.headers.get("Range")
                    if rng:
                        hdrs["Range"] = rng
                    try:
                        with open_validated_stream_url(target_url, headers=hdrs, timeout=20.0) as resp:
                            self.send_response(resp.status)
                            for h in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
                                hv = resp.headers.get(h)
                                if hv:
                                    self.send_header(h, hv)
                            if not resp.headers.get("Content-Length"):
                                self.send_header("Connection", "close")
                                self.close_connection = True
                            self.send_header("X-Content-Type-Options", "nosniff")
                            self.send_header("Cache-Control", "no-store")
                            self.end_headers()
                            while True:
                                chunk = resp.read(65536)
                                if not chunk:
                                    break
                                self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        return
                    except ValueError as exc:
                        self._send_json({"error": str(exc)}, 403)
                    except urllib.error.HTTPError as exc:
                        self._send_json({"error": f"Upstream stream HTTP {exc.code}"}, 502)
                elif path == "/relax-api/streaming/search":
                    if not app.stream_hub:
                        raise RuntimeError("StreamingHub chưa khởi tạo")
                    q = (qs.get("q") or [""])[0]
                    prov = (qs.get("provider") or ["all"])[0]
                    self._send_json(app.stream_hub.search_all(q, provider=prov, limit=18))
                elif path == "/relax-api/streaming/library":
                    if not self._require_admin():
                        return
                    if not app.stream_hub:
                        raise RuntimeError("StreamingHub chưa khởi tạo")
                    prov = (qs.get("provider") or ["tidal"])[0]
                    sec = (qs.get("section") or ["favorites"])[0]
                    pl_id = (qs.get("playlist_id") or [""])[0]
                    if prov == "tidal":
                        self._send_json(app.stream_hub.tidal_library(section=sec, playlist_id=pl_id))
                    elif prov == "ytmusic":
                        self._send_json(app.stream_hub.ytm_library(section=sec, playlist_id=pl_id))
                    else:
                        self._send_json({"error": "Unsupported provider"}, 400)
                elif path == "/relax-api/metadata/artist":
                    if not app.meta_hub:
                        self._send_json({"found": False, "enabled": False})
                        return
                    name = (qs.get("name") or [""])[0]
                    force = (qs.get("refresh") or ["0"])[0] == "1"
                    self._send_json(app.meta_hub.get_artist_info(name, force=force, include_bio=True))
                elif path == "/relax-api/metadata/album":
                    if not app.meta_hub:
                        self._send_json({"found": False, "enabled": False})
                        return
                    name = (qs.get("name") or [""])[0]
                    artist = (qs.get("artist") or [""])[0]
                    force = (qs.get("refresh") or ["0"])[0] == "1"
                    self._send_json(app.meta_hub.get_album_info(name, artist, force=force))
                elif path == "/relax-api/metadata/track":
                    if not app.meta_hub:
                        self._send_json({"found": False, "enabled": False})
                        return
                    title = (qs.get("title") or [""])[0]
                    artist = (qs.get("artist") or [""])[0]
                    album = (qs.get("album") or [""])[0]
                    force = (qs.get("refresh") or ["0"])[0] == "1"
                    self._send_json(app.meta_hub.get_track_credits(title, artist, album, force=force))
                elif path == "/relax-api/metadata/settings":
                    if not self._require_admin():
                        return
                    self._send_json({"enabled": app.meta_hub.is_enabled() if app.meta_hub else False})
                elif path == "/relax-api/cover":
                    uri = (qs.get("uri") or [""])[0]
                    album = (qs.get("album") or [""])[0]
                    aa = (qs.get("artist") or [""])[0]
                    prefer = (qs.get("prefer") or [""])[0]
                    res = app.get_cover(uri=uri, album=album, album_artist=aa, prefer=prefer)
                    if not res:
                        self.send_response(404)
                        self.send_header("Cache-Control", "public, max-age=300")
                        self.send_header("Content-Length", "0")
                        self.end_headers()
                        return
                    data, mime = res
                    etag = '"' + hashlib.sha256(data[:4096] + struct.pack(">I", len(data))).hexdigest()[:16] + '"'
                    if self.headers.get("If-None-Match") == etag:
                        self.send_response(304)
                        self.send_header("ETag", etag)
                        self.end_headers()
                        return
                    self.send_response(200)
                    self.send_header("Content-Type", mime)
                    self.send_header("ETag", etag)
                    self.send_header("Cache-Control", "private, max-age=86400")
                    self.send_header("X-Content-Type-Options", "nosniff")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                elif path == "/relax-api/stream":
                    rel = (qs.get("uri") or [""])[0]
                    if re.search(r"\.iso/track\d{1,4}$", rel, re.I):
                        vt = app.mpd._virtual_track_lookup(rel)
                        if not vt:
                            self._send_json({"error": "SACD track not found"}, 404)
                            return
                        if vt.get("iso_dst") or not iter_sacd_plain_dsf_stream:
                            self._send_json({"error": "SACD ISO nén DST chưa hỗ trợ phát trực tiếp trên trình duyệt/MPD; cần giải nén sang DSF."}, 415)
                            return
                        iso_full = safe_rel_path(app.music_root, vt.get("iso_source_uri", ""))
                        if not iso_full or not os.path.isfile(iso_full):
                            self._send_json({"error": "ISO file not found"}, 404)
                            return
                        total_sz, gen = iter_sacd_plain_dsf_stream(
                            iso_full,
                            int(vt.get("iso_start_lsn") or 0),
                            int(vt.get("iso_length_lsn") or 0),
                            int(vt.get("iso_channels") or 2),
                            int(vt.get("iso_sample_rate") or 2822400),
                        )
                        self.send_response(200)
                        self.send_header("Content-Type", "audio/x-dsf")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("X-Content-Type-Options", "nosniff")
                        self.send_header("Content-Length", str(total_sz))
                        self.end_headers()
                        for chunk in gen:
                            self.wfile.write(chunk)
                        return

                    if re.search(r"\.cue/track\d{1,4}$", rel, re.I):
                        vt = app.mpd._virtual_track_lookup(rel)
                        if vt and vt.get("cue_source_uri"):
                            rel = str(vt["cue_source_uri"])
                    full = safe_rel_path(app.music_root, rel)
                    if not full or not os.path.isfile(full):
                        self._send_json({"error": "File not found"}, 404)
                        return
                    ext = os.path.splitext(full)[1].lower()
                    if ext not in AUDIO_EXTS:
                        self._send_json({"error": "Unsupported media type"}, 403)
                        return
                    self._send_file(full, AUDIO_EXTS[ext], cache_ctl="no-store")
                else:
                    if path in ("/", "/index.html"):
                        target = os.path.join(app.static_dir, "index.html")
                    else:
                        rel_s = path.lstrip("/")
                        target = os.path.realpath(os.path.join(app.static_dir, rel_s))
                        root_s = os.path.realpath(app.static_dir)
                        if not target.startswith(root_s + os.sep) or not os.path.isfile(target):
                            target = os.path.join(app.static_dir, "index.html")
                    ext = os.path.splitext(target)[1].lower()
                    mime = MIME_BY_EXT.get(ext) or mimetypes.guess_type(target)[0] or "application/octet-stream"
                    self._send_file(target, mime, cache_ctl="no-cache" if ext in (".html", ".js", ".css") else "public, max-age=3600")
            except (BrokenPipeError, ConnectionResetError):
                return
            except (ConnectionError, OSError) as exc:
                self._send_json({"error": f"Backend unavailable: {exc}"}, 502)
            except (ValueError, RuntimeError) as exc:
                self._send_json({"error": str(exc)}, 400)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if self.headers.get("X-Lemina-Client") != "relax-ui":
                self._send_json({"error": "Missing X-Lemina-Client header"}, 403)
                return

            if parsed.path == "/relax-api/auth/login":
                ip = self._client_ip()
                if not app.sessions.check_rate_limit(ip):
                    self._send_json({"error": "Thử sai quá nhiều lần. Vui lòng chờ 5 phút."}, 429)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 4096:
                        self._send_json({"error": "Dữ liệu đăng nhập không hợp lệ."}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    username = str(body.get("username", "")).strip()
                    password = str(body.get("password", ""))
                except (ValueError, json.JSONDecodeError):
                    self._send_json({"error": "JSON không hợp lệ."}, 400)
                    return

                user = (
                    verify_local_user_login(app.users_file, username, password)
                    if app.users_file
                    else verify_navidrome_login(app.navidrome_url, username, password)
                )
                if not user:
                    app.sessions.record_failure(ip)
                    self._send_json({"error": "Sai tài khoản hoặc mật khẩu."}, 401)
                    return
                app.sessions.clear_failures(ip)
                app.touch_presence(user["username"], "admin" if user.get("is_admin") else "listener")
                tok = app.sessions.create(user["username"], user["is_admin"])
                cookie_attrs = f"{SESSION_COOKIE}={tok}; Path=/; Max-Age={SESSION_TTL_SEC}; HttpOnly; SameSite=Lax"
                if self._is_https():
                    cookie_attrs += "; Secure"
                self._send_json({"ok": True, "user": user}, 200, [("Set-Cookie", cookie_attrs)])
                return

            if parsed.path == "/relax-api/auth/logout":
                sess = self._session()
                if sess and sess.get("username"):
                    app.remove_presence(sess["username"])
                cookie_attrs = f"{SESSION_COOKIE}=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"
                if self._is_https():
                    cookie_attrs += "; Secure"
                self._send_json({"ok": True}, 200, [("Set-Cookie", cookie_attrs)])
                return

            if parsed.path == "/relax-api/presence":
                if not self._require_auth_if_enabled():
                    return
                sess = self._session()
                is_admin = self._is_admin_session()
                sess_uname = (sess or {}).get("username") or ("admin" if not app.require_auth else "")
                if not sess_uname:
                    self._send_json({"error": "Authentication required"}, 401)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 2048:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        self._send_json({"error": "Expected JSON object"}, 400)
                        return
                    updated = app.update_presence(sess_uname, "admin" if is_admin else "listener", body)
                    self._send_json({
                        "ok": True,
                        "presence": updated,
                        "user_vibe": app.get_user_vibe(sess_uname),
                        "online_users": app.get_online_presence(),
                    })
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/audio-settings":
                if not self._require_admin():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 16384:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        self._send_json({"error": "Expected JSON object"}, 400)
                        return
                    saved = app.save_audio_settings(body)
                    self._send_json({"ok": True, "settings": saved})
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/metadata/settings":
                if not self._require_admin():
                    return
                if not app.meta_hub:
                    self._send_json({"error": "MetadataHub unavailable"}, 503)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 1024:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    enabled = app.meta_hub.set_enabled(bool(body.get("enabled", True)))
                    app.cover_cache.clear()
                    with app._meta_lock:
                        app._cover_miss_cache.clear()
                    self._send_json({"ok": True, "enabled": enabled})
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/admin/users":
                if not self._require_admin():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 4096:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    act = str(body.get("action", "upsert")).strip()
                    if act == "delete":
                        app.delete_local_user(body.get("username", ""))
                    else:
                        app.upsert_local_user(body.get("username", ""), body.get("password", ""), body.get("role", "listener"))
                    self._send_json({"ok": True, "users": app.list_local_users()})
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/service-action":
                if not self._require_admin():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 4096:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        self._send_json({"error": "Expected JSON object"}, 400)
                        return
                    res = app.service_action(body)
                    self._send_json(res)
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/stream-url":
                if not self._require_admin():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 8192:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        self._send_json({"error": "Expected JSON object"}, 400)
                        return
                    res = app.handle_stream_url(body)
                    self._send_json(res)
                except (ConnectionError, OSError, subprocess.TimeoutExpired) as exc:
                    self._send_json({"error": f"Stream timeout or MPD error: {exc}"}, 502)
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/resolve":
                if not self._require_auth_if_enabled():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 8192:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    self._send_json(app.handle_stream_resolve(body))
                except (ConnectionError, OSError, subprocess.TimeoutExpired) as exc:
                    self._send_json({"error": f"Stream timeout: {exc}"}, 502)
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/spotify-import":
                if not self._require_auth_if_enabled():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 4096:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    self._send_json(app.stream_hub.spotify_import(body.get("url", "")))
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/ytm-playlist":
                if not self._require_auth_if_enabled():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 4096:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    self._send_json(app.stream_hub.ytm_playlist_by_url(body.get("url", "")))
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/play-batch":
                if not self._require_admin():
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 131072:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    if not isinstance(body, dict):
                        self._send_json({"error": "Expected JSON object"}, 400)
                        return
                    self._send_json(app.handle_stream_batch(body))
                except (ConnectionError, OSError, subprocess.TimeoutExpired) as exc:
                    self._send_json({"error": f"Stream timeout or MPD error: {exc}"}, 502)
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/tidal/start":
                if not self._require_admin():
                    return
                if not app.stream_hub:
                    self._send_json({"error": "StreamingHub unavailable"}, 503)
                    return
                try:
                    self._send_json(app.stream_hub.start_tidal_oauth())
                except (ValueError, RuntimeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/tidal/logout":
                if not self._require_admin():
                    return
                if not app.stream_hub:
                    self._send_json({"error": "StreamingHub unavailable"}, 503)
                    return
                app.stream_hub.logout_tidal()
                self._send_json({"ok": True})
                return

            if parsed.path == "/relax-api/streaming/ytm/auth":
                if not self._require_admin():
                    return
                if not app.stream_hub:
                    self._send_json({"error": "StreamingHub unavailable"}, 503)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    if length <= 0 or length > 65536:
                        self._send_json({"error": "Invalid body size"}, 400)
                        return
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    self._send_json(app.stream_hub.save_ytm_headers(body.get("headers", "")))
                except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                    self._send_json({"error": str(exc)}, 400)
                return

            if parsed.path == "/relax-api/streaming/ytm/logout":
                if not self._require_admin():
                    return
                if not app.stream_hub:
                    self._send_json({"error": "StreamingHub unavailable"}, 503)
                    return
                app.stream_hub.logout_ytm()
                self._send_json({"ok": True})
                return

            if parsed.path != "/relax-api/transport":
                self._send_json({"error": "Not found"}, 404)
                return

            if not self._require_admin():
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length <= 0 or length > 262144:
                    self._send_json({"error": "Invalid body size"}, 400)
                    return
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(body, dict):
                    self._send_json({"error": "Expected JSON object"}, 400)
                    return
                res = app.handle_transport(body)
                self._send_json(res)
            except (ConnectionError, OSError) as exc:
                self._send_json({"error": f"MPD unavailable: {exc}"}, 502)
            except (ValueError, RuntimeError, json.JSONDecodeError) as exc:
                self._send_json({"error": str(exc)}, 400)

    return Handler


class FastThreadingHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    p = argparse.ArgumentParser(description="LEMINA RELAX v3 authenticated audiophile control server")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=4535)
    p.add_argument("--music-root", default="/srv/music")
    p.add_argument("--static-dir", default=os.path.join(os.path.dirname(__file__), "static"))
    p.add_argument("--mpd-host", default="127.0.0.1")
    p.add_argument("--mpd-port", type=int, default=6600)
    p.add_argument("--dac-card", default="PRO2")
    p.add_argument("--navidrome-url", default="http://127.0.0.1:4533")
    p.add_argument("--require-auth", action="store_true")
    p.add_argument("--session-secret-file", default="")
    p.add_argument("--users-file", default="")
    p.add_argument("--brand-name", default="")
    args = p.parse_args()

    if args.host not in ("127.0.0.1", "::1", "localhost") and not args.require_auth:
        raise SystemExit("BLOCKED: Refusing to bind outside loopback without --require-auth!")

    app = RelaxApp(
        music_root=args.music_root,
        static_dir=args.static_dir,
        mpd_host=args.mpd_host,
        mpd_port=args.mpd_port,
        dac_card=args.dac_card,
        navidrome_url=args.navidrome_url,
        require_auth=args.require_auth,
        session_secret_file=args.session_secret_file,
        users_file=args.users_file,
        brand_name=args.brand_name,
        auto_index=True,
        http_port=args.port,
    )
    srv = FastThreadingHTTPServer((args.host, args.port), make_handler(app))
    print(f"LEMINA RELAX v3 listening on http://{args.host}:{args.port} (auth={args.require_auth})", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
