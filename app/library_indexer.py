#!/usr/bin/env python3
"""LEMINA-4 DAP-style Multi-Threaded Per-UUID SQLite Library Indexer.

- Stores one WAL SQLite database per storage drive UUID inside state_dir
  (never writes inside read-only USB mounts).
- Supports crash-safe incremental batch commits every 100 tracks so interrupted
  scans resume rather than starting from zero.
- Uses (mtime_ns, size_bytes) delta checks so unplugging and re-plugging a known
  drive skips unchanged files in ~1-2 seconds and only parses newly added songs.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
import re
import sqlite3
import subprocess
import threading
import time
import unicodedata
from typing import Any, Callable

try:
    from container_parser import parse_cue_sheet, parse_sacd_iso  # type: ignore
except ImportError:
    parse_cue_sheet = None  # type: ignore
    parse_sacd_iso = None  # type: ignore


_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def fold_vi(text: Any) -> str:
    """Accent-insensitive Vietnamese + delimiter-folded lowercase text for smart search."""
    s = str(text or "")
    if not s:
        return ""
    if s.isascii():
        return _NON_ALNUM_RE.sub(" ", s.lower()).strip()
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    stripped = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return _NON_ALNUM_RE.sub(" ", stripped).strip()


def lower_vi(text: Any) -> str:
    """NFC-normalized lowercase string keeping Vietnamese diacritics for exact-match ranking."""
    s = str(text or "").strip()
    if not s:
        return ""
    return s.lower() if s.isascii() else unicodedata.normalize("NFC", s).lower()


class LibraryIndexer:
    """Thread-safe incremental SQLite indexer keyed by drive UUID."""

    def __init__(
        self,
        music_root: str,
        state_dir: str,
        audio_exts: set[str] | frozenset[str],
        skip_dirs: set[str] | frozenset[str],
        norm_track_fn: Callable[[str], dict[str, Any]],
        max_workers: int = 4,
    ) -> None:
        self.music_root = os.path.realpath(music_root) if music_root else ""
        self.state_dir = state_dir or ""
        self.audio_exts = {e.lower() for e in audio_exts}
        self.skip_dirs = set(skip_dirs)
        self.norm_track_fn = norm_track_fn
        self.max_workers = max(1, min(6, int(max_workers)))

        self._lock = threading.Lock()
        self._scan_run_lock = threading.Lock()
        self._rescan_queued = False
        self._last_drive_sig: tuple[tuple[str, str], ...] | None = None
        self._last_drive_probe_ts = 0.0
        self._search_cache_lock = threading.Lock()
        self._search_cache: dict[str, dict[str, Any]] = {}
        if self.state_dir and self.music_root:
            threading.Timer(1.2, self.warm_search_cache).start()

        self._progress: dict[str, Any] = {
            "running": False,
            "phase": "idle",
            "reason": "",
            "drive_label": "",
            "drive_uuid": "",
            "total_files": 0,
            "done_files": 0,
            "cached_hits": 0,
            "parsed_now": 0,
            "percent": 0,
            "current_folder": "",
            "elapsed_sec": 0.0,
            "eta_sec": None,
            "last_completed_ts": 0,
            "indexed_total": 0,
            "error": "",
        }

    @staticmethod
    def _safe_uuid(raw: str) -> str:
        clean = re.sub(r"[^A-Za-z0-9._-]+", "_", str(raw or "").strip())
        return (clean or "DEFAULT")[:64]

    def db_path_for_uuid(self, uuid_val: str) -> str:
        if not self.state_dir:
            return ""
        os.makedirs(self.state_dir, mode=0o700, exist_ok=True)
        return os.path.join(self.state_dir, f"library-index-{self._safe_uuid(uuid_val)}.sqlite")

    @staticmethod
    def _ensure_schema(conn: sqlite3.Connection) -> None:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tracks (
                uri TEXT PRIMARY KEY,
                drive_uuid TEXT NOT NULL,
                dir_path TEXT NOT NULL,
                filename TEXT NOT NULL,
                ext TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,
                duration REAL NOT NULL DEFAULT 0,
                bitrate_kbps INTEGER,
                title TEXT NOT NULL,
                artist TEXT NOT NULL,
                album_artist TEXT NOT NULL,
                album TEXT NOT NULL,
                genre TEXT NOT NULL,
                composer TEXT NOT NULL,
                performer TEXT NOT NULL,
                conductor TEXT NOT NULL,
                label TEXT NOT NULL,
                track_num INTEGER,
                track_total INTEGER,
                disc_num INTEGER,
                disc_total INTEGER,
                year INTEGER,
                date_str TEXT NOT NULL,
                track_str TEXT NOT NULL,
                disc_str TEXT NOT NULL,
                codec TEXT NOT NULL,
                sample_rate INTEGER,
                bit_depth INTEGER,
                channels INTEGER,
                is_float INTEGER NOT NULL DEFAULT 0,
                is_lossy INTEGER NOT NULL DEFAULT 0,
                is_mqa INTEGER NOT NULL DEFAULT 0,
                mqa_type TEXT,
                mqa_orig_rate INTEGER,
                is_hires INTEGER NOT NULL DEFAULT 0,
                is_dsd INTEGER NOT NULL DEFAULT 0,
                corrupt INTEGER NOT NULL DEFAULT 0,
                tag_source TEXT NOT NULL,
                tier TEXT NOT NULL,
                fmt_badge TEXT NOT NULL,
                fmt_label TEXT NOT NULL,
                extra_json TEXT NOT NULL DEFAULT ''
            )
            """
        )
        cols = {row[1] for row in conn.execute("PRAGMA table_info(tracks)")}
        if "extra_json" not in cols:
            conn.execute("ALTER TABLE tracks ADD COLUMN extra_json TEXT NOT NULL DEFAULT ''")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_album ON tracks(album, album_artist)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_artist ON tracks(album_artist, artist)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_genre ON tracks(genre)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_tracks_dir ON tracks(dir_path)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS scan_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.commit()

    def _open_db(self, db_path: str) -> sqlite3.Connection:
        conn = sqlite3.connect(db_path, timeout=10.0)
        self._ensure_schema(conn)
        try:
            os.chmod(db_path, 0o600)
        except OSError:
            pass
        return conn

    def _read_uuid_for_dev(self, dev_path: str) -> str:
        base = os.path.basename(dev_path)
        run_f = f"/run/lemina-usb-{base}.uuid"
        if os.path.isfile(run_f):
            try:
                val = open(run_f, "r", encoding="utf-8").read().strip()
                if val:
                    return val
            except OSError:
                pass
        try:
            proc = subprocess.run(["blkid", "-o", "value", "-s", "UUID", dev_path], capture_output=True, text=True, timeout=2)
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except Exception:
            pass
        return ""

    def detect_mounted_drives(self) -> list[dict[str, str]]:
        """Return attached music storage roots with stable per-drive UUID keys."""
        if not self.music_root or not os.path.isdir(self.music_root):
            return []
        drives: list[dict[str, str]] = []
        seen_paths: set[str] = set()
        if os.path.isfile("/proc/mounts"):
            try:
                with open("/proc/mounts", "r", encoding="utf-8", errors="ignore") as fh:
                    for line in fh:
                        parts = line.split()
                        if len(parts) < 2:
                            continue
                        src, mnt = parts[0], parts[1].replace("\\040", " ")
                        mnt_real = os.path.realpath(mnt)
                        if mnt_real.startswith(self.music_root + os.sep) and os.path.isdir(mnt_real):
                            if mnt_real in seen_paths:
                                continue
                            seen_paths.add(mnt_real)
                            label = os.path.basename(mnt_real)
                            uuid_val = self._read_uuid_for_dev(src) or f"LABEL-{label}"
                            drives.append({"label": label, "uuid": uuid_val, "path": mnt_real})
            except OSError:
                pass
        if drives:
            return drives

        # Fallback for local/test directories without separate block mountpoints
        try:
            has_entries = any(
                e not in self.skip_dirs and not e.startswith(".")
                for e in os.listdir(self.music_root)
            )
            if has_entries:
                drives.append({"label": os.path.basename(self.music_root) or "Library", "uuid": "LOCAL-ROOT", "path": self.music_root})
        except OSError:
            pass
        return drives

    def active_db_paths(self) -> list[str]:
        if not self.state_dir:
            return []
        paths: list[str] = []
        for drv in self.detect_mounted_drives():
            p = self.db_path_for_uuid(drv["uuid"])
            if p and os.path.isfile(p):
                paths.append(p)
        return paths

    def get_progress(self) -> dict[str, Any]:
        with self._lock:
            out = dict(self._progress)
        if not out["running"] and out["indexed_total"] == 0:
            stats = self.summary_stats()
            out["indexed_total"] = stats["songs"]
        return out

    def check_drive_hotplug(self) -> None:
        """Lazily detect drive connect/swap (at most once every 5s) and queue incremental scan."""
        now = time.monotonic()
        with self._lock:
            if now - self._last_drive_probe_ts < 5.0:
                return
            self._last_drive_probe_ts = now
        sig = tuple(sorted((d["label"], d["uuid"]) for d in self.detect_mounted_drives()))
        with self._lock:
            prev = self._last_drive_sig
            self._last_drive_sig = sig
        if prev is not None and sig != prev and sig:
            self.trigger_scan(reason="hotplug")

    def trigger_scan(self, reason: str = "auto") -> bool:
        """Launch incremental multi-threaded scan in background; safe if already running."""
        if not self.state_dir or not self.music_root:
            return False
        if not self._scan_run_lock.acquire(blocking=False):
            with self._lock:
                self._rescan_queued = True
            return False
        t = threading.Thread(target=self._run_scan_loop, args=(reason,), daemon=True)
        t.start()
        return True

    def scan_sync(self, reason: str = "sync") -> dict[str, Any]:
        """Run a full incremental scan synchronously (ideal for deterministic tests & CLI)."""
        with self._scan_run_lock:
            self._scan_once(reason=reason)
        return self.get_progress()

    def _run_scan_loop(self, reason: str) -> None:
        cur_reason = reason
        try:
            while True:
                self._scan_once(reason=cur_reason)
                with self._lock:
                    if not self._rescan_queued:
                        break
                    self._rescan_queued = False
                    cur_reason = "rescan"
        finally:
            self._scan_run_lock.release()

    def _scan_once(self, reason: str = "auto") -> None:
        t_start = time.monotonic()
        drives = self.detect_mounted_drives()
        with self._lock:
            self._last_drive_sig = tuple(sorted((d["label"], d["uuid"]) for d in drives))
            self._progress.update({
                "running": True,
                "phase": "discovering",
                "reason": reason,
                "drive_label": ", ".join(d["label"] for d in drives) or "USB Music",
                "drive_uuid": ", ".join(d["uuid"] for d in drives),
                "total_files": 0,
                "done_files": 0,
                "cached_hits": 0,
                "parsed_now": 0,
                "percent": 0,
                "current_folder": "",
                "elapsed_sec": 0.0,
                "eta_sec": None,
                "error": "",
            })

        if not drives:
            with self._lock:
                self._progress.update({"running": False, "phase": "idle", "percent": 0, "indexed_total": 0})
            return

        total_indexed = 0
        cumulative_files = 0
        cumulative_done = 0
        cumulative_cached = 0
        cumulative_parsed = 0
        try:
            drive_scans: list[tuple[dict[str, str], str, list[tuple[str, str, int, int, dict[str, Any] | None]]]] = []
            for drv in drives:
                db_path = self.db_path_for_uuid(drv["uuid"])
                if not db_path:
                    continue
                raw_entries: list[tuple[str, str, int, int]] = []
                cue_files: list[tuple[str, str, int, int]] = []
                iso_files: list[tuple[str, str, int, int]] = []
                for dp, dns, fns in os.walk(drv["path"]):
                    dns[:] = sorted(d for d in dns if d not in self.skip_dirs and not d.startswith("."))
                    for fn in sorted(fns):
                        if fn.startswith("."):
                            continue
                        ext = os.path.splitext(fn)[1].lower()
                        full = os.path.join(dp, fn)
                        if os.path.islink(full):
                            continue
                        is_cue = ext == ".cue"
                        is_iso = ext == ".iso"
                        if not is_cue and not is_iso and ext not in self.audio_exts:
                            continue
                        try:
                            st = os.stat(full)
                        except OSError:
                            continue
                        rel = os.path.relpath(full, self.music_root).replace("\\", "/")
                        drel = os.path.dirname(rel).replace("\\", "/")
                        if is_cue:
                            cue_files.append((rel, drel, int(st.st_size), int(st.st_mtime_ns)))
                        elif is_iso:
                            iso_files.append((rel, drel, int(st.st_size), int(st.st_mtime_ns)))
                        else:
                            raw_entries.append((rel, drel, int(st.st_size), int(st.st_mtime_ns)))

                entries: list[tuple[str, str, int, int, dict[str, Any] | None]] = []
                replaced_blobs: set[str] = set()
                virtual_tracks: list[tuple[str, str, int, int, dict[str, Any] | None]] = []
                if parse_cue_sheet:
                    for cue_rel, drel, csz, cmt in cue_files:
                        try:
                            ctks, rep = parse_cue_sheet(self.music_root, cue_rel, self.norm_track_fn)
                            replaced_blobs.update(rep)
                            for ct in ctks:
                                src_rel = ct.get("cue_source_uri", "")
                                src_mt = 0
                                if src_rel:
                                    try:
                                        src_mt = int(os.stat(os.path.join(self.music_root, src_rel)).st_mtime_ns)
                                    except OSError:
                                        pass
                                sig_mt = cmt ^ src_mt
                                sig_sz = csz + int(ct.get("track_num") or 0)
                                virtual_tracks.append((ct["uri"], drel, sig_sz, sig_mt, ct))
                        except Exception:
                            pass
                if parse_sacd_iso:
                    for iso_rel, drel, isz, imt in iso_files:
                        try:
                            itks = parse_sacd_iso(self.music_root, iso_rel)
                            for it in itks:
                                virtual_tracks.append((it["uri"], drel, isz + int(it.get("track_num") or 0), imt, it))
                        except Exception:
                            pass

                for rel, drel, sz, mt in raw_entries:
                    if rel not in replaced_blobs:
                        entries.append((rel, drel, sz, mt, None))
                entries.extend(virtual_tracks)
                cumulative_files += len(entries)
                drive_scans.append((drv, db_path, entries))

            for drv, db_path, entries in drive_scans:
                conn = self._open_db(db_path)
                try:
                    existing: dict[str, tuple[int, int]] = {
                        row[0]: (int(row[1]), int(row[2]))
                        for row in conn.execute("SELECT uri, mtime_ns, size_bytes FROM tracks")
                    }
                    disk_uris = {e[0] for e in entries}
                    removed = [u for u in existing.keys() if u not in disk_uris]
                    if removed:
                        conn.executemany("DELETE FROM tracks WHERE uri = ?", [(u,) for u in removed])
                        conn.commit()

                    to_parse: list[tuple[str, str, int, int, dict[str, Any] | None]] = []
                    cached_hits = 0
                    for rel, dpath, sz, mt, pre_nt in entries:
                        prev = existing.get(rel)
                        if prev is not None and prev[0] == mt and prev[1] == sz:
                            cached_hits += 1
                        else:
                            to_parse.append((rel, dpath, sz, mt, pre_nt))

                    total_n = len(entries)
                    cumulative_cached += cached_hits
                    cumulative_done = cumulative_cached + cumulative_parsed
                    with self._lock:
                        self._progress.update({
                            "phase": "indexing" if to_parse else "syncing",
                            "drive_label": drv["label"],
                            "drive_uuid": drv["uuid"],
                            "total_files": cumulative_files,
                            "done_files": cumulative_done,
                            "cached_hits": cumulative_cached,
                            "parsed_now": cumulative_parsed,
                            "percent": int((cumulative_done * 100) / cumulative_files) if cumulative_files else 100,
                            "elapsed_sec": round(time.monotonic() - t_start, 2),
                        })

                    if to_parse:
                        parsed_count = 0
                        batch_rows: list[tuple[Any, ...]] = []

                        def _inspect_one(item: tuple[str, str, int, int, dict[str, Any] | None]) -> tuple[Any, ...]:
                            rel, dpath, sz, mt, pre_nt = item
                            try:
                                nt = pre_nt if pre_nt is not None else self.norm_track_fn(rel)
                            except Exception:
                                nt = {"filename": os.path.basename(rel), "title": os.path.splitext(os.path.basename(rel))[0], "ext": os.path.splitext(rel)[1].lower(), "corrupt": True, "tag_source": "error"}
                            fmt = nt.get("format") or {}
                            ab = nt.get("audio_badge") or {}
                            extra: dict[str, Any] = {}
                            for ek in ("is_cue", "cue_file", "cue_source_uri", "cue_start", "cue_end", "is_iso", "iso_source_uri", "iso_start_lsn", "iso_length_lsn", "iso_dst", "iso_channels", "iso_sample_rate"):
                                if ek in nt:
                                    extra[ek] = nt[ek]
                            extra_str = json.dumps(extra, ensure_ascii=False) if extra else ""
                            return (
                                rel,
                                drv["uuid"],
                                dpath,
                                nt.get("filename") or os.path.basename(rel),
                                nt.get("ext") or os.path.splitext(rel)[1].lower(),
                                sz,
                                mt,
                                float(nt.get("duration") or 0.0),
                                nt.get("bitrate_kbps"),
                                nt.get("title") or os.path.basename(rel),
                                nt.get("artist") or "",
                                nt.get("album_artist") or "",
                                nt.get("album") or "",
                                nt.get("genre") or "",
                                nt.get("composer") or "",
                                nt.get("performer") or "",
                                nt.get("conductor") or "",
                                nt.get("label") or "",
                                nt.get("track_num"),
                                nt.get("track_total"),
                                nt.get("disc_num"),
                                nt.get("disc_total"),
                                nt.get("year"),
                                str(nt.get("date") or ""),
                                str(nt.get("track") or ""),
                                str(nt.get("disc") or ""),
                                str(ab.get("codec") or fmt.get("codec") or ""),
                                fmt.get("sample_rate"),
                                fmt.get("bit_depth"),
                                fmt.get("channels"),
                                1 if fmt.get("is_float") else 0,
                                1 if fmt.get("tier") == "LOSSY" else 0,
                                1 if ab.get("is_mqa") else 0,
                                ab.get("mqa_type"),
                                ab.get("mqa_orig_rate"),
                                1 if ab.get("is_hires") else 0,
                                1 if ab.get("is_dsd") else 0,
                                1 if nt.get("corrupt") else 0,
                                str(nt.get("tag_source") or "filename"),
                                str(fmt.get("tier") or "LOSSLESS"),
                                str(fmt.get("badge") or ""),
                                str(fmt.get("label") or "—"),
                                extra_str,
                            )

                        parse_started = time.monotonic()
                        with ThreadPoolExecutor(max_workers=self.max_workers, thread_name_prefix="lemina-idx") as pool:
                            futs = {pool.submit(_inspect_one, it): it[1] for it in to_parse}
                            for fut in as_completed(futs):
                                folder = futs[fut]
                                try:
                                    row = fut.result()
                                    batch_rows.append(row)
                                except Exception:
                                    pass
                                parsed_count += 1
                                if len(batch_rows) >= 100 or (cached_hits + parsed_count) >= total_n:
                                    if batch_rows:
                                        conn.executemany(
                                            """
                                            INSERT OR REPLACE INTO tracks (
                                                uri, drive_uuid, dir_path, filename, ext, size_bytes, mtime_ns,
                                                duration, bitrate_kbps, title, artist, album_artist, album, genre,
                                                composer, performer, conductor, label, track_num, track_total,
                                                disc_num, disc_total, year, date_str, track_str, disc_str,
                                                codec, sample_rate, bit_depth, channels, is_float, is_lossy,
                                                is_mqa, mqa_type, mqa_orig_rate, is_hires, is_dsd, corrupt,
                                                tag_source, tier, fmt_badge, fmt_label, extra_json
                                            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                                            """,
                                            batch_rows,
                                        )
                                        conn.commit()
                                        batch_rows.clear()
                                        time.sleep(0)
                                    done_now = cumulative_cached + cumulative_parsed + parsed_count
                                    dt = max(0.05, time.monotonic() - parse_started)
                                    rate = parsed_count / dt
                                    rem = max(0, len(to_parse) - parsed_count)
                                    eta = round(rem / rate) if rate > 0.2 else None
                                    with self._lock:
                                        self._progress.update({
                                            "done_files": done_now,
                                            "parsed_now": cumulative_parsed + parsed_count,
                                            "percent": min(99, int((done_now * 100) / cumulative_files)) if cumulative_files else 100,
                                            "current_folder": os.path.basename(folder) or folder,
                                            "elapsed_sec": round(time.monotonic() - t_start, 2),
                                            "eta_sec": eta,
                                        })
                        cumulative_parsed += parsed_count

                    cnt = int(conn.execute("SELECT COUNT(*) FROM tracks").fetchone()[0])
                    total_indexed += cnt
                    conn.executemany(
                        "INSERT OR REPLACE INTO scan_meta (key, value) VALUES (?, ?)",
                        [
                            ("last_full_scan_ts", str(int(time.time()))),
                            ("total_files", str(total_n)),
                            ("indexed_files", str(cnt)),
                        ],
                    )
                    conn.commit()
                finally:
                    conn.close()

            with self._lock:
                total_f = max(total_indexed, int(self._progress.get("total_files") or 0))
                self._progress.update({
                    "running": False,
                    "phase": "complete",
                    "done_files": total_f,
                    "percent": 100 if total_f else 0,
                    "current_folder": "",
                    "elapsed_sec": round(time.monotonic() - t_start, 2),
                    "eta_sec": 0,
                    "last_completed_ts": int(time.time()),
                    "indexed_total": total_indexed,
                })
        except Exception as exc:
            with self._lock:
                self._progress.update({
                    "running": False,
                    "phase": "error",
                    "error": str(exc)[:180],
                    "elapsed_sec": round(time.monotonic() - t_start, 2),
                })

    @staticmethod
    def _row_to_track(r: sqlite3.Row) -> dict[str, Any]:
        spec_short = r["fmt_badge"] or r["codec"]
        hires_lbl = "HI-RES AUDIO" if r["is_hires"] else None
        item = {
            "uri": r["uri"],
            "filename": r["filename"],
            "title": r["title"],
            "artist": r["artist"],
            "album_artist": r["album_artist"],
            "album": r["album"],
            "composer": r["composer"],
            "performer": r["performer"],
            "conductor": r["conductor"],
            "label": r["label"],
            "comment": "",
            "track": r["track_str"],
            "track_num": r["track_num"],
            "track_total": r["track_total"],
            "disc": r["disc_str"],
            "disc_num": r["disc_num"],
            "disc_total": r["disc_total"],
            "date": r["date_str"],
            "year": r["year"],
            "genre": r["genre"],
            "replaygain_track": "",
            "replaygain_album": "",
            "mb_album_id": "",
            "mb_track_id": "",
            "tag_source": r["tag_source"],
            "duration": round(float(r["duration"] or 0.0), 2),
            "format": {
                "raw": "",
                "sample_rate": r["sample_rate"],
                "bit_depth": r["bit_depth"],
                "channels": r["channels"] or 2,
                "is_float": bool(r["is_float"]),
                "codec": r["codec"],
                "badge": r["fmt_badge"],
                "label": r["fmt_label"],
                "tier": r["tier"],
            },
            "audio_badge": {
                "is_mqa": bool(r["is_mqa"]),
                "mqa_type": r["mqa_type"],
                "mqa_orig_rate": r["mqa_orig_rate"],
                "is_hires": bool(r["is_hires"]),
                "is_dsd": bool(r["is_dsd"]),
                "codec": r["codec"],
                "corrupt": bool(r["corrupt"]),
                "hires_label": hires_lbl,
                "spec_short": spec_short,
            },
            "corrupt": bool(r["corrupt"]),
            "pos": None,
            "id": None,
            "ext": r["ext"],
            "size_bytes": r["size_bytes"],
            "bitrate_kbps": r["bitrate_kbps"],
        }
        try:
            ex_raw = r["extra_json"] if "extra_json" in r.keys() else ""
            if ex_raw:
                ex = json.loads(ex_raw)
                if isinstance(ex, dict):
                    item.update(ex)
        except Exception:
            pass
        return item

    def get_cached_tracks_map(self, uris: list[str]) -> dict[str, dict[str, Any]]:
        if not uris:
            return {}
        out: dict[str, dict[str, Any]] = {}
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                conn.row_factory = sqlite3.Row
                try:
                    for i in range(0, len(uris), 400):
                        chunk = uris[i:i + 400]
                        ph = ",".join("?" for _ in chunk)
                        for r in conn.execute(f"SELECT * FROM tracks WHERE uri IN ({ph})", chunk):
                            out[r["uri"]] = self._row_to_track(r)
                finally:
                    conn.close()
            except Exception:
                pass
        return out

    def summary_stats(self) -> dict[str, int]:
        songs = 0
        playtime = 0.0
        albums: set[str] = set()
        artists: set[str] = set()
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                try:
                    row = conn.execute("SELECT COUNT(*), COALESCE(SUM(duration), 0) FROM tracks").fetchone()
                    if row:
                        songs += int(row[0] or 0)
                        playtime += float(row[1] or 0.0)
                    for r in conn.execute("SELECT DISTINCT album FROM tracks WHERE album != ''"):
                        albums.add(r[0])
                    for r in conn.execute("SELECT DISTINCT COALESCE(NULLIF(album_artist,''), artist) FROM tracks WHERE artist != '' OR album_artist != ''"):
                        if r[0]:
                            artists.add(r[0])
                finally:
                    conn.close()
            except Exception:
                pass
        return {"songs": songs, "albums": len(albums), "artists": len(artists), "db_playtime": int(playtime)}

    def list_albums(self, offset: int = 0, limit: int = 48, query: str = "") -> dict[str, Any]:
        fq = fold_vi(query)
        tokens = [t for t in fq.split() if t]
        pairs: dict[tuple[str, str], str] = {}
        used_cache = False
        for dbp in self.active_db_paths():
            idx = self._get_search_index(dbp) if dbp in self._search_cache else None
            if idx:
                used_cache = True
                for alb in idx["albums"]:
                    if tokens:
                        combo = f"{alb['fold_alb']} {alb['fold_art']}"
                        if not all(tok in combo for tok in tokens):
                            continue
                    pairs.setdefault((alb["album"], alb["album_artist"]), alb["cover_uri"])
                continue
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                try:
                    sql = "SELECT album, COALESCE(NULLIF(album_artist,''), artist) AS aa, MIN(uri) FROM tracks WHERE album != '' GROUP BY album, aa"
                    for alb, aa, uri in conn.execute(sql):
                        alb_s = str(alb or "")
                        aa_s = str(aa or "")
                        if tokens:
                            combo = fold_vi(f"{alb_s} {aa_s}")
                            if not all(tok in combo for tok in tokens):
                                continue
                        pairs.setdefault((alb_s, aa_s), str(uri or ""))
                finally:
                    conn.close()
            except Exception:
                pass
        items = sorted(
            ({"album": a, "album_artist": aa, "cover_uri": cu} for (a, aa), cu in pairs.items()),
            key=lambda x: x["album"].lower(),
        )
        return {"total": len(items), "offset": offset, "limit": limit, "items": items[offset:offset + limit]}

    def find_album_tracks(self, album: str, album_artist: str = "") -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                conn.row_factory = sqlite3.Row
                try:
                    if album_artist:
                        rows = conn.execute(
                            "SELECT * FROM tracks WHERE album = ? AND (album_artist = ? OR artist = ?)",
                            (album, album_artist, album_artist),
                        )
                    else:
                        rows = conn.execute("SELECT * FROM tracks WHERE album = ?", (album,))
                    for r in rows:
                        out.append(self._row_to_track(r))
                finally:
                    conn.close()
            except Exception:
                pass
        return out

    def list_artists(self, offset: int = 0, limit: int = 60, query: str = "") -> dict[str, Any]:
        fq = fold_vi(query)
        tokens = [t for t in fq.split() if t]
        artists_map: dict[str, dict[str, Any]] = {}
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                try:
                    sql = "SELECT COALESCE(NULLIF(album_artist,''), artist) AS ar, MIN(uri), COUNT(*) FROM tracks GROUP BY ar"
                    for ar, uri, cnt in conn.execute(sql):
                        s = str(ar or "").strip()
                        if not s:
                            continue
                        if tokens:
                            fs = fold_vi(s)
                            if not all(tok in fs for tok in tokens):
                                continue
                        prev = artists_map.get(s)
                        if not prev:
                            artists_map[s] = {"name": s, "cover_uri": str(uri or ""), "track_count": int(cnt or 0)}
                        else:
                            prev["track_count"] += int(cnt or 0)
                finally:
                    conn.close()
            except Exception:
                pass
        items = sorted(artists_map.values(), key=lambda x: x["name"].lower())
        return {"total": len(items), "offset": offset, "limit": limit, "items": items[offset:offset + limit]}

    def find_artist_details(self, artist: str) -> dict[str, Any]:
        tracks: list[dict[str, Any]] = []
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                conn.row_factory = sqlite3.Row
                try:
                    rows = conn.execute("SELECT * FROM tracks WHERE album_artist = ? OR artist = ?", (artist, artist))
                    for r in rows:
                        tracks.append(self._row_to_track(r))
                finally:
                    conn.close()
            except Exception:
                pass
        tracks.sort(key=lambda t: ((t.get("album") or "").lower(), t["disc_num"] or 1, t["track_num"] or 99999, t["uri"].lower()))
        albums_map: dict[str, dict[str, Any]] = {}
        for t in tracks:
            alb = t["album"] or "Single"
            if alb not in albums_map:
                albums_map[alb] = {"album": alb, "album_artist": t["album_artist"] or artist, "year": t["year"], "track_count": 0, "cover_uri": t["uri"]}
            albums_map[alb]["track_count"] += 1
        return {
            "artist": artist,
            "cover_uri": tracks[0]["uri"] if tracks else "",
            "albums": list(albums_map.values()),
            "tracks": tracks,
        }

    def list_genres(self) -> list[dict[str, str]]:
        genres: set[str] = set()
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                try:
                    for (g,) in conn.execute("SELECT DISTINCT genre FROM tracks WHERE genre != ''"):
                        genres.add(str(g))
                finally:
                    conn.close()
            except Exception:
                pass
        return [{"name": g} for g in sorted(genres, key=str.lower)]

    def find_genre_tracks(self, genre: str, limit: int = 200) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for dbp in self.active_db_paths():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                conn.row_factory = sqlite3.Row
                try:
                    for r in conn.execute("SELECT * FROM tracks WHERE genre = ? ORDER BY album, disc_num, track_num, uri LIMIT ?", (genre, limit)):
                        out.append(self._row_to_track(r))
                finally:
                    conn.close()
            except Exception:
                pass
        return out[:limit]

    def warm_search_cache(self) -> None:
        """Pre-warm in-memory accent-folded search cache on startup/after scan."""
        for dbp in self.active_db_paths():
            self._get_search_index(dbp)

    def _db_version_sig(self, dbp: str) -> tuple[int, int]:
        try:
            st = os.stat(dbp)
            wal_st = os.stat(dbp + "-wal") if os.path.exists(dbp + "-wal") else None
            return (st.st_mtime_ns, (wal_st.st_mtime_ns if wal_st else 0) ^ st.st_size)
        except OSError:
            return (0, 0)

    def _get_search_index(self, dbp: str) -> dict[str, Any] | None:
        sig = self._db_version_sig(dbp)
        with self._search_cache_lock:
            cached = self._search_cache.get(dbp)
            if cached and cached.get("sig") == sig:
                return cached
        try:
            conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
            try:
                rows = conn.execute(
                    "SELECT uri, dir_path, filename, title, artist, album_artist, album FROM tracks"
                ).fetchall()
            finally:
                conn.close()
        except Exception:
            return None

        fold_memo: dict[str, str] = {}

        def mfold(val: str) -> str:
            res = fold_memo.get(val)
            if res is None:
                res = fold_vi(val)
                fold_memo[val] = res
            return res

        track_entries: list[tuple[str, str, str, str, str, str, str, str]] = []
        dir_counts: dict[str, int] = {}
        artist_counts: dict[str, int] = {}
        album_map: dict[tuple[str, str], dict[str, Any]] = {}

        for uri, dir_path, filename, title, artist, aa, album in rows:
            u_s = str(uri or "")
            d_s = str(dir_path or "")
            fn_s = str(filename or "")
            t_s = str(title or "")
            a_s = str(artist or "")
            aa_s = str(aa or "")
            alb_s = str(album or "")

            ft = fold_vi(t_s)
            fa_part = mfold(a_s)
            faa_part = mfold(aa_s) if aa_s and aa_s != a_s else fa_part
            fa = fa_part if faa_part == fa_part else f"{fa_part} {faa_part}"
            falb = mfold(alb_s)
            fdir = mfold(d_s)
            ffn = fold_vi(fn_s)
            fblob = f"{ft} {fa} {falb} {fdir} {ffn}"
            track_entries.append((u_s, fblob, ft, fa, falb, fdir, t_s, f"{t_s} {a_s} {aa_s} {alb_s} {d_s}"))

            if d_s:
                parts = [p for p in d_s.strip("/").split("/") if p]
                for i in range(1, len(parts) + 1):
                    sub_dp = "/".join(parts[:i])
                    dir_counts[sub_dp] = dir_counts.get(sub_dp, 0) + 1
            for art_cand in (a_s, aa_s):
                art_clean = art_cand.strip()
                if art_clean and art_clean.lower() not in {"various artists", "unknown", "unknown artist"}:
                    artist_counts[art_clean] = artist_counts.get(art_clean, 0) + 1
            if alb_s.strip():
                key = (alb_s.strip(), (aa_s or a_s).strip())
                rec = album_map.get(key)
                if not rec:
                    album_map[key] = {
                        "album": key[0],
                        "album_artist": key[1],
                        "cover_uri": u_s,
                        "track_count": 1,
                        "fold_alb": falb,
                        "fold_art": mfold(key[1]),
                        "low": lower_vi(f"{key[0]} {key[1]}"),
                    }
                else:
                    rec["track_count"] += 1

        dir_entries = []
        for dp, cnt in dir_counts.items():
            name = os.path.basename(dp.rstrip("/")) or dp
            parent = os.path.dirname(dp.rstrip("/"))
            dir_entries.append((dp, name, parent, cnt, mfold(name), mfold(dp), lower_vi(dp)))

        artist_entries = [
            (name, cnt, mfold(name), lower_vi(name))
            for name, cnt in artist_counts.items()
        ]
        album_entries = list(album_map.values())

        entry = {
            "sig": sig,
            "tracks": track_entries,
            "dirs": dir_entries,
            "artists": artist_entries,
            "albums": album_entries,
        }
        with self._search_cache_lock:
            self._search_cache[dbp] = entry
        return entry

    def search_rich(self, query: str, limit: int = 150) -> dict[str, Any]:
        fq = fold_vi(query)
        lq = lower_vi(query)
        tokens = [t for t in fq.split() if t]
        if not tokens:
            return {"folders": [], "artists": [], "albums": [], "tracks": []}

        scored_uris: list[tuple[int, str, str]] = []
        folder_hits: dict[str, tuple[int, dict[str, Any]]] = {}
        artist_hits: dict[str, tuple[int, dict[str, Any]]] = {}
        album_hits: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}

        for dbp in self.active_db_paths():
            idx = self._get_search_index(dbp)
            if not idx:
                continue

            for dp, name, parent, cnt, fname, fdir, low_dp in idx["dirs"]:
                if all(tok in fdir for tok in tokens):
                    sc = 20
                    if fq in fname:
                        sc += 90 if fname == fq else (70 if fname.startswith(fq) else 50)
                    elif all(tok in fname for tok in tokens):
                        sc += 35
                    if lq and lq in low_dp:
                        sc += 15
                    sc -= dp.count("/") * 2
                    prev = folder_hits.get(dp)
                    if not prev or sc > prev[0]:
                        folder_hits[dp] = (sc, {"name": name, "path": dp, "parent": parent, "track_count": cnt})

            for art_name, cnt, fart, low_art in idx["artists"]:
                if all(tok in fart for tok in tokens):
                    sc = 40
                    if fart == fq:
                        sc += 100
                    elif fart.startswith(fq):
                        sc += 70
                    elif fq in fart:
                        sc += 45
                    if lq and lq in low_art:
                        sc += 20
                    sc += min(30, cnt)
                    prev = artist_hits.get(art_name)
                    if not prev or sc > prev[0]:
                        artist_hits[art_name] = (sc, {"name": art_name, "track_count": cnt})

            for alb in idx["albums"]:
                combo = f"{alb['fold_alb']} {alb['fold_art']}"
                if all(tok in combo for tok in tokens):
                    sc = 35
                    if fq in alb["fold_alb"]:
                        sc += 80
                    if fq in alb["fold_art"]:
                        sc += 55
                    if lq and lq in alb["low"]:
                        sc += 20
                    sc += min(20, alb["track_count"])
                    key = (alb["album"], alb["album_artist"])
                    prev = album_hits.get(key)
                    if not prev or sc > prev[0]:
                        album_hits[key] = (sc, {
                            "album": alb["album"],
                            "album_artist": alb["album_artist"],
                            "cover_uri": alb["cover_uri"],
                            "track_count": alb["track_count"],
                        })

            t0_tok = tokens[0]
            rest_toks = tokens[1:]
            for uri, fblob, ft, fa, falb, fdir, _raw_title, raw_meta in idx["tracks"]:
                if t0_tok not in fblob:
                    continue
                if rest_toks and not all(tok in fblob for tok in rest_toks):
                    continue
                sc = 10
                if fq in ft:
                    sc += 120 + (30 if ft.startswith(fq) else 0)
                if fq in fa:
                    sc += 100 + (20 if fa == fq else 0)
                if fq in falb:
                    sc += 65
                if fq in fdir:
                    sc += 40
                meta_blob = f"{ft} {fa} {falb}"
                if all(tok in meta_blob for tok in tokens):
                    sc += 30
                if lq and lq in lower_vi(raw_meta):
                    sc += 25
                scored_uris.append((sc, dbp, uri))

        scored_uris.sort(key=lambda x: (-x[0], x[2]))
        picked = scored_uris[:limit]

        tracks_by_uri: dict[str, dict[str, Any]] = {}
        by_db: dict[str, list[str]] = {}
        for _, dbp, uri in picked:
            by_db.setdefault(dbp, []).append(uri)

        for dbp, uris in by_db.items():
            try:
                conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
                conn.row_factory = sqlite3.Row
                try:
                    for i in range(0, len(uris), 400):
                        chunk = uris[i : i + 400]
                        ph = ",".join("?" for _ in chunk)
                        for r in conn.execute(f"SELECT * FROM tracks WHERE uri IN ({ph})", chunk):
                            t = self._row_to_track(r)
                            tracks_by_uri[t["uri"]] = t
                finally:
                    conn.close()
            except Exception:
                pass

        tracks = [tracks_by_uri[u] for _, _, u in picked if u in tracks_by_uri]
        folders = [item for _, item in sorted(folder_hits.values(), key=lambda x: (-x[0], x[1]["name"].lower()))[:16]]
        artists = [item for _, item in sorted(artist_hits.values(), key=lambda x: (-x[0], x[1]["name"].lower()))[:10]]
        albums = [item for _, item in sorted(album_hits.values(), key=lambda x: (-x[0], x[1]["album"].lower()))[:12]]
        return {"folders": folders, "artists": artists, "albums": albums, "tracks": tracks}

    def search(self, query: str, limit: int = 150) -> list[dict[str, Any]]:
        return self.search_rich(query, limit=limit)["tracks"]
