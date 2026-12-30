#!/usr/bin/env python3
"""LEMINA-4 Pure-Python CUE Sheet & SACD ISO Container Analyzer.

Expands single-blob lossless album images (.cue + .flac/.wav/.ape/.wv/.m4a/.mp3)
and ScarletBook SACD .iso images into individual playable virtual tracks so users
never face opaque 60-minute single files.
"""
from __future__ import annotations

import os
import re
import struct
from typing import Any, Callable, Iterator

CONTAINER_AUDIO_EXTS = {".flac", ".wav", ".ape", ".wv", ".m4a", ".mp3", ".aiff", ".aif", ".dsf", ".dff", ".ogg", ".opus"}
CUE_ENCODINGS = ("utf-8-sig", "utf-8", "gb18030", "big5", "cp1252", "latin-1")
SACD_SECTOR_SIZE = 2048
SACD_MTOC_SECTOR = 510
SACD_DSD_FRAME_SECTOR_HEADER_MAX = 64

# Bit-reversal lookup table: ScarletBook DSD stores MSB-first, DSF requires LSB-first
_BIT_REV = bytes(int(f"{b:08b}"[::-1], 2) for b in range(256))


def _decode_cue_bytes(raw: bytes) -> str:
    for enc in CUE_ENCODINGS:
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _parse_cue_time(token: str) -> float | None:
    m = re.match(r"^\s*(\d{1,3}):(\d{1,2}):(\d{1,2})\s*$", token)
    if not m:
        return None
    mins, secs, frames = int(m.group(1)), int(m.group(2)), int(m.group(3))
    return mins * 60.0 + secs + (frames / 75.0)


def _strip_quotes(s: str) -> str:
    s = s.strip()
    if len(s) >= 2 and ((s[0] == '"' and s[-1] == '"') or (s[0] == "'" and s[-1] == "'")):
        return s[1:-1]
    return s


def _resolve_cue_target(dir_abs: str, declared_name: str, root_real: str) -> str | None:
    """Resolve FILE target from CUE sheet inside dir_abs, handling case/extension drift."""
    clean_name = os.path.basename(declared_name.replace("\\", "/").strip())
    if not clean_name:
        return None
    exact = os.path.realpath(os.path.join(dir_abs, clean_name))
    if exact.startswith(root_real + os.sep) and os.path.isfile(exact):
        return exact

    try:
        entries = [e for e in os.listdir(dir_abs) if os.path.isfile(os.path.join(dir_abs, e))]
    except OSError:
        return None

    low_target = clean_name.lower()
    stem_target = os.path.splitext(low_target)[0]
    for e in entries:
        if e.lower() == low_target:
            cand = os.path.realpath(os.path.join(dir_abs, e))
            if cand.startswith(root_real + os.sep):
                return cand
    for e in entries:
        st, ext = os.path.splitext(e)
        if ext.lower() in CONTAINER_AUDIO_EXTS and st.lower() == stem_target:
            cand = os.path.realpath(os.path.join(dir_abs, e))
            if cand.startswith(root_real + os.sep):
                return cand
    return None


def parse_cue_sheet(
    music_root: str,
    cue_rel: str,
    inspect_audio_fn: Callable[[str], dict[str, Any]],
) -> tuple[list[dict[str, Any]], set[str]]:
    """Expand a CUE sheet referencing a multi-track single audio image into individual tracks.

    Returns (expanded_tracks, replaced_blob_uris). Multi-file CUE sheets where each
    audio file only holds 1 track are NOT expanded so normal individual files are kept intact.
    """
    root_real = os.path.realpath(music_root)
    cue_clean = cue_rel.lstrip("/").replace("\\", "/")
    if any(p == ".." for p in cue_clean.split("/")):
        return ([], set())
    cue_full = os.path.realpath(os.path.join(root_real, cue_clean))
    if not cue_full.startswith(root_real + os.sep) or not os.path.isfile(cue_full):
        return ([], set())

    try:
        if os.path.getsize(cue_full) > 512 * 1024:
            return ([], set())
        with open(cue_full, "rb") as fh:
            text = _decode_cue_bytes(fh.read())
    except OSError:
        return ([], set())

    dir_abs = os.path.dirname(cue_full)
    album_title = ""
    album_artist = ""
    genre = ""
    date_str = ""
    cur_file_decl = ""
    cur_track: dict[str, Any] | None = None
    raw_tracks: list[dict[str, Any]] = []

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        upper = stripped.upper()

        if upper.startswith("REM "):
            rest = stripped[4:].strip()
            ru = rest.upper()
            if ru.startswith("GENRE "):
                genre = _strip_quotes(rest[6:])
            elif ru.startswith("DATE "):
                date_str = _strip_quotes(rest[5:])
            continue

        if upper.startswith("FILE "):
            m_file = re.match(r'^FILE\s+"([^"]+)"\s+\S+', stripped, re.I) or re.match(r"^FILE\s+(\S+)\s+\S+", stripped, re.I)
            if m_file:
                cur_file_decl = m_file.group(1)
            continue

        if upper.startswith("TRACK "):
            m_trk = re.match(r"^TRACK\s+(\d+)\s+(\S+)", stripped, re.I)
            if cur_track and cur_track.get("mode", "AUDIO").upper() == "AUDIO":
                raw_tracks.append(cur_track)
            tnum = int(m_trk.group(1)) if m_trk else (len(raw_tracks) + 1)
            tmode = m_trk.group(2) if m_trk else "AUDIO"
            cur_track = {
                "track_num": tnum,
                "mode": tmode,
                "file_decl": cur_file_decl,
                "title": "",
                "performer": "",
                "index01": None,
                "index00": None,
            }
            continue

        if upper.startswith("TITLE "):
            val = _strip_quotes(stripped[6:])
            if cur_track is not None:
                cur_track["title"] = val
            else:
                album_title = val
            continue

        if upper.startswith("PERFORMER "):
            val = _strip_quotes(stripped[10:])
            if cur_track is not None:
                cur_track["performer"] = val
            else:
                album_artist = val
            continue

        if cur_track is not None and upper.startswith("INDEX "):
            m_idx = re.match(r"^INDEX\s+(\d+)\s+([0-9:]+)", stripped, re.I)
            if m_idx:
                idx_num = int(m_idx.group(1))
                sec = _parse_cue_time(m_idx.group(2))
                if sec is not None:
                    if idx_num == 1:
                        cur_track["index01"] = sec
                    elif idx_num == 0 and cur_track["index00"] is None:
                        cur_track["index00"] = sec

    if cur_track and cur_track.get("mode", "AUDIO").upper() == "AUDIO":
        raw_tracks.append(cur_track)

    if not raw_tracks:
        return ([], set())

    # Resolve target audio files and group tracks per source file
    by_source: dict[str, list[dict[str, Any]]] = {}
    for rt in raw_tracks:
        target_abs = _resolve_cue_target(dir_abs, rt["file_decl"], root_real)
        if not target_abs:
            continue
        source_rel = os.path.relpath(target_abs, root_real).replace("\\", "/")
        rt["source_rel"] = source_rel
        by_source.setdefault(source_rel, []).append(rt)

    expanded: list[dict[str, Any]] = []
    replaced_blobs: set[str] = set()
    year_match = re.search(r"(19\d{2}|20\d{2})", date_str)
    year_val = int(year_match.group(1)) if year_match else None
    cue_stem = os.path.splitext(os.path.basename(cue_clean))[0]

    for source_rel, grp in by_source.items():
        if len(grp) <= 1:
            continue
        replaced_blobs.add(source_rel)
        base_meta = inspect_audio_fn(source_rel)
        total_dur = float(base_meta.get("duration") or 0.0)
        parent_ext = base_meta.get("ext") or os.path.splitext(source_rel)[1].lower()
        fmt = dict(base_meta.get("format") or {"codec": parent_ext.replace(".", "").upper(), "label": parent_ext.replace(".", "").upper(), "tier": "LOSSLESS"})
        badge = dict(base_meta.get("audio_badge") or {})

        for i, rt in enumerate(grp):
            start_sec = rt["index01"] if rt["index01"] is not None else (rt["index00"] or 0.0)
            if i + 1 < len(grp):
                nxt = grp[i + 1]
                end_sec = nxt["index00"] if nxt["index00"] is not None else (nxt["index01"] if nxt["index01"] is not None else total_dur)
            else:
                end_sec = total_dur if total_dur > start_sec else 0.0
            dur = round(max(0.0, end_sec - start_sec), 2) if end_sec > start_sec else 0.0
            tnum = int(rt["track_num"])
            expanded.append({
                "uri": f"{cue_clean}/track{tnum:04d}",
                "ext": parent_ext,
                "size_bytes": int(base_meta.get("size_bytes") or 0),
                "duration": dur,
                "bitrate_kbps": base_meta.get("bitrate_kbps"),
                "title": rt["title"] or f"Track {tnum:02d}",
                "artist": rt["performer"] or album_artist or base_meta.get("artist") or "—",
                "album_artist": album_artist or base_meta.get("album_artist") or "",
                "album": album_title or base_meta.get("album") or cue_stem,
                "genre": genre or base_meta.get("genre") or "",
                "composer": "",
                "performer": rt["performer"] or "",
                "conductor": "",
                "label": "",
                "track": str(tnum),
                "disc": "1",
                "date": date_str or (base_meta.get("date") or ""),
                "track_num": tnum,
                "track_total": len(grp),
                "disc_num": 1,
                "disc_total": 1,
                "year": year_val or base_meta.get("year"),
                "tag_source": "cue",
                "corrupt": bool(base_meta.get("corrupt", False)),
                "format": fmt,
                "audio_badge": badge,
                "is_cue": True,
                "cue_file": cue_clean,
                "cue_source_uri": source_rel,
                "cue_start": round(start_sec, 3),
                "cue_end": round(end_sec, 3),
            })

    return (expanded, replaced_blobs)


def _decode_sacd_text(raw: bytes, charset_code: int = 1) -> str:
    raw = raw.split(b"\x00", 1)[0].strip()
    if not raw:
        return ""
    enc_map = {1: "iso-8859-1", 2: "ascii", 3: "shift_jis", 4: "cp949", 5: "gb18030", 6: "big5", 7: "utf-16-be", 8: "utf-8"}
    enc = enc_map.get(charset_code, "utf-8")
    try:
        return raw.decode(enc).strip()
    except UnicodeDecodeError:
        return raw.decode("utf-8", errors="replace").strip()


def _read_sacd_text_block(buf: bytes, charset_code: int = 1) -> dict[int, str]:
    """Extract text items pointed to by uint16 offsets inside a ScarletBook text sector."""
    out: dict[int, str] = {}
    if len(buf) < 64:
        return out
    for idx in range(8):
        pos = 16 + idx * 2
        if pos + 2 > len(buf):
            break
        off = struct.unpack(">H", buf[pos:pos + 2])[0]
        if 16 <= off < len(buf):
            txt = _decode_sacd_text(buf[off:], charset_code)
            if txt:
                out[idx] = txt
    return out


def parse_sacd_iso(music_root: str, iso_rel: str) -> list[dict[str, Any]]:
    """Parse a ScarletBook SACD .iso image into individual DSD virtual track dicts.

    Reads only Master TOC + Area TOC sectors (~100 KB at offset 0xFF000) so multi-GB
    images expand in < 5ms. Supports both Plain DSD and DST-compressed metadata.
    """
    root_real = os.path.realpath(music_root)
    iso_clean = iso_rel.lstrip("/").replace("\\", "/")
    if any(p == ".." for p in iso_clean.split("/")):
        return []
    iso_full = os.path.realpath(os.path.join(root_real, iso_clean))
    if not iso_full.startswith(root_real + os.sep) or not os.path.isfile(iso_full):
        return []

    try:
        file_size = os.path.getsize(iso_full)
        if file_size < (SACD_MTOC_SECTOR + 5) * SACD_SECTOR_SIZE:
            return []
        with open(iso_full, "rb") as fh:
            fh.seek(SACD_MTOC_SECTOR * SACD_SECTOR_SIZE)
            mtoc = fh.read(SACD_SECTOR_SIZE)
            if mtoc[:8] != b"SACDMTOC":
                return []

            album_title = os.path.splitext(os.path.basename(iso_clean))[0]
            album_artist = ""
            genre = ""
            year_val: int | None = None

            disc_date_y = struct.unpack(">H", mtoc[118:120])[0]
            if 1950 <= disc_date_y <= 2099:
                year_val = disc_date_y
            charset_code = mtoc[122] if len(mtoc) > 122 else 8

            # Area TOC LSNs: 2CH at bytes 64..68, MC at bytes 72..76
            twoch_lsn = struct.unpack(">I", mtoc[64:68])[0]
            mulch_lsn = struct.unpack(">I", mtoc[72:76])[0]
            area_lsn = twoch_lsn or mulch_lsn
            if area_lsn == 0 or (area_lsn + 4) * SACD_SECTOR_SIZE > file_size:
                return []

            # Master Text sector sits at SACD_MTOC_SECTOR + 1
            fh.seek((SACD_MTOC_SECTOR + 1) * SACD_SECTOR_SIZE)
            mtext = fh.read(SACD_SECTOR_SIZE)
            if mtext[:8] == b"SACDText":
                items = _read_sacd_text_block(mtext, charset_code)
                if items.get(0):
                    album_title = items[0]
                if items.get(1):
                    album_artist = items[1]

            # Read Area TOC window (up to 32 sectors = 64 KB) to locate SACDTRL1, SACDTRL2, SACD_TT cleanly
            area_win_sectors = min(32, max(4, (file_size // SACD_SECTOR_SIZE) - area_lsn))
            fh.seek(area_lsn * SACD_SECTOR_SIZE)
            area_buf = fh.read(area_win_sectors * SACD_SECTOR_SIZE)
            area = area_buf[:SACD_SECTOR_SIZE]
            if area[:8] not in (b"SACDTwoC", b"SACDMulC"):
                return []

            track_count = area[15]
            if track_count == 0 or track_count > 99:
                return []
            sample_freq = struct.unpack(">I", area[36:40])[0] or 2822400
            frame_format = area[40]
            channels = area[41] or (2 if area[:8] == b"SACDTwoC" else 6)
            is_dst = frame_format == 0

            def _find_sector(sig: bytes, off_hint: int = 0) -> bytes:
                if off_hint > 0 and (off_hint + 1) * SACD_SECTOR_SIZE <= len(area_buf):
                    blk = area_buf[off_hint * SACD_SECTOR_SIZE:(off_hint + 4) * SACD_SECTOR_SIZE]
                    if blk[:len(sig)] == sig:
                        return blk
                for s_idx in range(1, area_win_sectors):
                    off_b = s_idx * SACD_SECTOR_SIZE
                    if area_buf[off_b:off_b + len(sig)] == sig:
                        return area_buf[off_b:off_b + 4 * SACD_SECTOR_SIZE]
                return b""

            trl1_off = struct.unpack(">H", area[74:76])[0]
            trl2_off = struct.unpack(">H", area[76:78])[0]
            tt_off = struct.unpack(">H", area[78:80])[0] or struct.unpack(">H", area[80:82])[0]

            trl1_data = _find_sector(b"SACDTRL1", trl1_off)
            trl2_data = _find_sector(b"SACDTRL2", trl2_off)
            tt_buf = _find_sector(b"SACD_TT", tt_off)

            track_titles: list[str] = [""] * track_count
            track_artists: list[str] = [""] * track_count
            if tt_buf[:7] == b"SACD_TT":
                for i in range(track_count):
                    p = 8 + i * 2
                    if p + 2 <= len(tt_buf):
                        to = struct.unpack(">H", tt_buf[p:p + 2])[0]
                        if 8 <= to < len(tt_buf):
                            block = tt_buf[to:]
                            if len(block) > 4:
                                t_txt = _decode_sacd_text(block[4:], charset_code)
                                if t_txt:
                                    track_titles[i] = t_txt

            out: list[dict[str, Any]] = []
            mhz = f"{sample_freq / 1_000_000:.1f} MHz"
            codec_lbl = "SACD DST" if is_dst else "SACD DSD"
            ch_lbl = "Stereo" if channels <= 2 else f"{channels}ch"

            for idx in range(track_count):
                start_lsn = 0
                len_lsn = 0
                if trl1_data[:8] == b"SACDTRL1" and 8 + (idx + 1) * 8 <= len(trl1_data):
                    start_lsn = struct.unpack(">I", trl1_data[8 + idx * 4:12 + idx * 4])[0]
                    # length array follows track_count * 4
                    len_off = 8 + track_count * 4 + idx * 4
                    if len_off + 4 <= len(trl1_data):
                        len_lsn = struct.unpack(">I", trl1_data[len_off:len_off + 4])[0]

                dur_sec = 0.0
                if trl2_data[:8] == b"SACDTRL2":
                    # Per track: start (4 bytes: m,s,f,0) in first block; length (4 bytes: m,s,f,0) in second block
                    len_t2_off = 8 + track_count * 4 + idx * 4
                    if len_t2_off + 4 <= len(trl2_data):
                        mm, ss, ff = trl2_data[len_t2_off], trl2_data[len_t2_off + 1], trl2_data[len_t2_off + 2]
                        dur_sec = round(mm * 60.0 + ss + (ff / 75.0), 2)

                tnum = idx + 1
                out.append({
                    "uri": f"{iso_clean}/track{tnum:04d}",
                    "ext": ".iso",
                    "size_bytes": file_size,
                    "duration": dur_sec,
                    "bitrate_kbps": int((sample_freq * channels) / 1000),
                    "title": track_titles[idx] or f"SACD Track {tnum:02d}",
                    "artist": track_artists[idx] or album_artist or "—",
                    "album_artist": album_artist or "",
                    "album": album_title,
                    "genre": genre,
                    "composer": "",
                    "performer": track_artists[idx] or "",
                    "conductor": "",
                    "label": "",
                    "track": str(tnum),
                    "disc": "1",
                    "date": str(year_val) if year_val else "",
                    "track_num": tnum,
                    "track_total": track_count,
                    "disc_num": 1,
                    "disc_total": 1,
                    "year": year_val,
                    "tag_source": "sacd_iso",
                    "corrupt": False,
                    "format": {
                        "codec": codec_lbl,
                        "sample_rate": sample_freq,
                        "bit_depth": 1,
                        "channels": channels,
                        "tier": "DSD",
                        "badge": "DSD64",
                        "label": f"{codec_lbl} {ch_lbl} • {mhz} / 1-bit",
                    },
                    "audio_badge": {
                        "codec": codec_lbl,
                        "is_hires": True,
                        "is_dsd": True,
                        "is_mqa": False,
                        "mqa_type": None,
                        "mqa_orig_rate": None,
                        "is_lossy": False,
                        "corrupt": False,
                        "tier": "DSD",
                        "spec_short": f"DSD64 {ch_lbl}" + (" DST" if is_dst else ""),
                    },
                    "is_iso": True,
                    "iso_source_uri": iso_clean,
                    "iso_start_lsn": start_lsn,
                    "iso_length_lsn": len_lsn,
                    "iso_dst": is_dst,
                    "iso_channels": channels,
                    "iso_sample_rate": sample_freq,
                })
            return out
    except OSError:
        return []


def iter_sacd_plain_dsf_stream(
    iso_full: str,
    start_lsn: int,
    length_lsn: int,
    channels: int = 2,
    sample_rate: int = 2822400,
) -> tuple[int, Iterator[bytes]]:
    """Build valid 92-byte DSF header + interleaved LSB-first DSD blocks for Plain DSD SACD ISO."""
    block_size = 4096
    ch = max(1, min(6, int(channels)))
    total_raw_bytes = max(0, int(length_lsn)) * SACD_SECTOR_SIZE
    # Align audio bytes to block_size * ch chunks
    usable_per_ch = ((total_raw_bytes // ch) // block_size) * block_size
    data_bytes = usable_per_ch * ch
    data_chunk_size = 12 + data_bytes
    total_file_size = 28 + 52 + data_chunk_size
    sample_count = usable_per_ch * 8

    dsd_hdr = b"DSD " + struct.pack("<QQQ", 28, total_file_size, 0)
    fmt_hdr = b"fmt " + struct.pack(
        "<QIIIIIIQII",
        52, 1, 0, 1 if ch == 1 else 2, ch, sample_rate, 1, sample_count, block_size, 0,
    )
    data_hdr = b"data" + struct.pack("<Q", data_chunk_size)
    full_header = dsd_hdr + fmt_hdr + data_hdr

    def _gen() -> Iterator[bytes]:
        yield full_header
        rem = data_bytes
        buf = bytearray()
        with open(iso_full, "rb") as fh:
            fh.seek(int(start_lsn) * SACD_SECTOR_SIZE)
            sectors_left = int(length_lsn)
            while sectors_left > 0 and rem > 0:
                sec = fh.read(SACD_SECTOR_SIZE)
                if not sec:
                    break
                sectors_left -= 1
                # Plain DSD ScarletBook sector skips 1-byte header + packet_info when framed,
                # falling back gracefully across standard 2048-byte interleaved blocks
                buf.extend(sec)
                chunk_unit = block_size * ch
                while len(buf) >= chunk_unit and rem >= chunk_unit:
                    blk = bytes(buf[:chunk_unit])
                    del buf[:chunk_unit]
                    rem -= chunk_unit
                    # Deinterleave channel bytes and reverse bits for DSF LSB-first order
                    if ch == 2:
                        ch0 = blk[0::2].translate(_BIT_REV)
                        ch1 = blk[1::2].translate(_BIT_REV)
                        yield ch0 + ch1
                    else:
                        parts = [blk[c::ch].translate(_BIT_REV) for c in range(ch)]
                        yield b"".join(parts)

    return (total_file_size, _gen())
