#!/usr/bin/env python3
"""LEMINA-4 Free Online Music Metadata Hub (Zero API Key, SQLite-Cached).

Queries free public music databases in strict priority order:
  1. Deezer Public API (artist portraits, album covers, track release info)
  2. Wikipedia REST API (vi.wikipedia.org -> en.wikipedia.org artist bios & portraits)
  3. MusicBrainz + Cover Art Archive (audiophile labels, years, MBIDs, high-res covers)
  4. iTunes Search API (strictly matched album artwork & genre fallback)

Security & Quality guarantees:
  - Read-only towards music storage: NEVER modifies files on USB/HDD mounts.
  - Strict name/artist/album similarity matching rejects unrelated results.
  - Fetched images are stored locally inside SQLite after allowlist host validation.
  - Respects MusicBrainz 1 req/sec rate limit and bounded concurrent fetches.
"""
from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = "T550StreamAudio/1.0 (https://github.com/letulong/T550Stream)"
POSITIVE_TTL_SEC = 30 * 24 * 3600
NEGATIVE_TTL_SEC = 12 * 3600
MAX_IMG_BYTES = 2 * 1024 * 1024

ALLOWED_IMG_HOST_SUFFIXES = (
    ".dzcdn.net",
    "upload.wikimedia.org",
    "thumb.wikimedia.org",
    ".mzstatic.com",
    "coverartarchive.org",
    ".coverartarchive.org",
    ".archive.org",
)

MUSIC_BIO_HINTS = (
    "ca si", "nhac si", "nghe si", "nhom nhac", "ban nhac", "singer", "musician",
    "songwriter", "composer", "pianist", "guitarist", "violinist", "vocalist",
    "band", "rapper", "producer", "conductor", "dj", "album", "bolero", "am nhac",
    "music", "pop", "rock", "jazz", "classical", "opera", "acoustic", "recording",
)


def fold_meta(text: Any) -> str:
    """Fold Vietnamese/Unicode string into space-normalized ASCII tokens for matching."""
    s = str(text or "").strip()
    if not s:
        return ""
    s = s.replace("đ", "d").replace("Đ", "D")
    s = unicodedata.normalize("NFKD", s)
    stripped = "".join(ch for ch in s if not unicodedata.combining(ch)).lower()
    return re.sub(r"[^a-z0-9]+", " ", stripped).strip()


def clean_artist_query(artist: str) -> str:
    """Normalize display artist string (strip '(中文)', 'feat.', etc.) cleanly."""
    raw = str(artist or "").strip()
    if not raw:
        return ""
    no_paren = re.sub(r"\s*\([^)]*\)\s*", " ", raw).strip()
    primary = re.split(r"\s*(?:,|&|/|;|\bfeat\.?\b|\bft\.?\b)\s*", no_paren or raw, maxsplit=1, flags=re.I)[0].strip()
    return primary or no_paren or raw


def is_allowed_img_url(url: str) -> bool:
    try:
        parsed = urllib.parse.urlparse(str(url or "").strip())
    except ValueError:
        return False
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    host = parsed.hostname.lower().rstrip(".")
    return any(host == suf.lstrip(".") or host.endswith(suf) for suf in ALLOWED_IMG_HOST_SUFFIXES)


def _artist_matches(query_artist: str, cand_artist: str) -> bool:
    q = fold_meta(clean_artist_query(query_artist)) or fold_meta(query_artist)
    c = fold_meta(clean_artist_query(cand_artist)) or fold_meta(cand_artist)
    if not q or not c:
        return False
    if q == c:
        return True
    q_toks = [t for t in q.split() if len(t) > 1 or q == t]
    c_toks = [t for t in c.split() if len(t) > 1 or c == t]
    if not q_toks or not c_toks:
        return False
    if len(q_toks) == 1:
        return q_toks[0] in c_toks and len(c_toks) <= 2
    return set(q_toks) == set(c_toks)


def _album_matches(query_album: str, query_artist: str, cand_album: str, cand_artist: str) -> bool:
    qa = fold_meta(re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", str(query_album or "")))
    ca = fold_meta(re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", str(cand_album or "")))
    if not qa or not ca:
        return False
    alb_ok = (qa == ca) or (len(qa) >= 5 and (qa in ca or ca in qa))
    if not alb_ok:
        q_toks = set(qa.split())
        c_toks = set(ca.split())
        if len(q_toks) >= 2 and q_toks.issubset(c_toks):
            alb_ok = True
    if not alb_ok:
        return False
    if query_artist and query_artist.strip().lower() not in {"various artists", "unknown", "nhiều nghệ sĩ"}:
        return _artist_matches(query_artist, cand_artist)
    return True


def _http_get_json(url: str, timeout: float = 4.5) -> Any:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status}")
        raw = resp.read(2 * 1024 * 1024)
        return json.loads(raw.decode("utf-8", errors="replace"))


def _http_get_image(url: str, timeout: float = 5.0) -> tuple[bytes, str] | None:
    if not is_allowed_img_url(url):
        return None
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            return None
        ctype = (resp.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if not ctype.startswith("image/"):
            return None
        data = resp.read(MAX_IMG_BYTES + 1)
        if not data or len(data) > MAX_IMG_BYTES:
            return None
        return (data, ctype)


class MetadataHub:
    """Thread-safe SQLite-cached online metadata retriever with strict validation."""

    def __init__(self, state_dir: str = "") -> None:
        self.state_dir = state_dir or ""
        self._lock = threading.Lock()
        self._inflight_lock = threading.Lock()
        self._inflight: dict[str, threading.Event] = {}
        self._fetch_sem = threading.Semaphore(4)
        self._mb_lock = threading.Lock()
        self._mb_last_ts = 0.0
        self._enabled = self._load_enabled()
        self._init_db()

    def _settings_path(self) -> str:
        return os.path.join(self.state_dir, "metadata-settings.json") if self.state_dir else ""

    def _db_path(self) -> str:
        return os.path.join(self.state_dir, "metadata-cache.sqlite") if self.state_dir else ""

    def _load_enabled(self) -> bool:
        p = self._settings_path()
        if not p or not os.path.isfile(p):
            return True
        try:
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            if isinstance(data, dict) and "enabled" in data:
                return bool(data["enabled"])
        except (OSError, json.JSONDecodeError):
            pass
        return True

    def is_enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_enabled(self, enabled: bool) -> bool:
        val = bool(enabled)
        with self._lock:
            self._enabled = val
        p = self._settings_path()
        if p:
            os.makedirs(os.path.dirname(p), mode=0o700, exist_ok=True)
            tmp = f"{p}.tmp.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as fh:
                json.dump({"enabled": val}, fh, indent=2)
            os.chmod(tmp, 0o600)
            os.replace(tmp, p)
        return val

    def _init_db(self) -> None:
        dbp = self._db_path()
        if not dbp:
            return
        os.makedirs(os.path.dirname(dbp), mode=0o700, exist_ok=True)
        conn = sqlite3.connect(dbp, timeout=10.0)
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS metadata_cache (
                    cache_key TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    query_name TEXT NOT NULL,
                    data_json TEXT NOT NULL,
                    img_bytes BLOB,
                    img_mime TEXT NOT NULL DEFAULT '',
                    source TEXT NOT NULL DEFAULT '',
                    updated_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()
            try:
                os.chmod(dbp, 0o600)
            except OSError:
                pass
        finally:
            conn.close()

    def _cache_get(self, cache_key: str) -> tuple[dict[str, Any] | None, bytes | None, str]:
        dbp = self._db_path()
        if not dbp or not os.path.isfile(dbp):
            return (None, None, "")
        try:
            conn = sqlite3.connect(f"file:{dbp}?mode=ro", uri=True, timeout=3.0)
            try:
                row = conn.execute(
                    "SELECT data_json, img_bytes, img_mime, source, updated_at FROM metadata_cache WHERE cache_key = ?",
                    (cache_key,),
                ).fetchone()
                if not row:
                    return (None, None, "")
                data = json.loads(row[0])
                ttl = POSITIVE_TTL_SEC if row[3] else NEGATIVE_TTL_SEC
                if (time.time() - int(row[4] or 0)) > ttl:
                    return (None, None, "")
                img_b = bytes(row[1]) if row[1] else None
                return (data, img_b, str(row[2] or ""))
            finally:
                conn.close()
        except Exception:
            return (None, None, "")

    def _cache_put(
        self,
        cache_key: str,
        kind: str,
        query_name: str,
        data: dict[str, Any],
        img_bytes: bytes | None = None,
        img_mime: str = "",
        source: str = "",
    ) -> None:
        dbp = self._db_path()
        if not dbp:
            return
        try:
            conn = sqlite3.connect(dbp, timeout=8.0)
            try:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO metadata_cache
                    (cache_key, kind, query_name, data_json, img_bytes, img_mime, source, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cache_key,
                        kind,
                        query_name,
                        json.dumps(data, ensure_ascii=False),
                        sqlite3.Binary(img_bytes) if img_bytes else None,
                        img_mime or "",
                        source or "",
                        int(time.time()),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        except Exception:
            pass

    def _mb_get(self, url: str) -> Any:
        with self._mb_lock:
            wait = 1.05 - (time.monotonic() - self._mb_last_ts)
            if wait > 0:
                time.sleep(wait)
            try:
                return _http_get_json(url, timeout=5.0)
            finally:
                self._mb_last_ts = time.monotonic()

    def _acquire_singleflight(self, key: str) -> tuple[bool, threading.Event]:
        with self._inflight_lock:
            ev = self._inflight.get(key)
            if ev is not None:
                return (False, ev)
            ev = threading.Event()
            self._inflight[key] = ev
            return (True, ev)

    def _release_singleflight(self, key: str, ev: threading.Event) -> None:
        with self._inflight_lock:
            self._inflight.pop(key, None)
            ev.set()

    def _fetch_deezer_artist(self, artist_q: str) -> dict[str, Any] | None:
        try:
            url = f"https://api.deezer.com/search/artist?q={urllib.parse.quote(artist_q)}&limit=5"
            res = _http_get_json(url)
            for item in (res.get("data") or []):
                name = str(item.get("name") or "")
                if _artist_matches(artist_q, name):
                    pic = item.get("picture_xl") or item.get("picture_big") or item.get("picture_medium") or ""
                    return {
                        "name": name,
                        "image_url": pic if is_allowed_img_url(pic) else "",
                        "fans": int(item.get("nb_fan") or 0),
                        "deezer_url": str(item.get("link") or ""),
                    }
        except Exception:
            pass
        return None

    def _fetch_wikipedia_artist(self, artist_q: str) -> dict[str, Any] | None:
        for lang in ("vi", "en"):
            try:
                slug = urllib.parse.quote(artist_q.replace(" ", "_"))
                url = f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}"
                res = _http_get_json(url)
                if not isinstance(res, dict) or res.get("type") == "disambiguation":
                    continue
                extract = str(res.get("extract") or "").strip()
                desc = str(res.get("description") or "").strip()
                folded = fold_meta(f"{desc} {extract[:240]}")
                if not any(hint in folded for hint in MUSIC_BIO_HINTS):
                    continue
                thumb = str(((res.get("thumbnail") or {}).get("source")) or "")
                wiki_url = str((((res.get("content_urls") or {}).get("desktop")) or {}).get("page") or "")
                return {
                    "bio": extract[:700],
                    "bio_lang": lang,
                    "wiki_url": wiki_url,
                    "image_url": thumb if is_allowed_img_url(thumb) else "",
                }
            except Exception:
                continue
        return None

    def _fetch_mb_artist(self, artist_q: str) -> dict[str, Any] | None:
        try:
            url = f"https://musicbrainz.org/ws/2/artist/?query={urllib.parse.quote(artist_q)}&fmt=json&limit=3"
            res = self._mb_get(url)
            for item in (res.get("artists") or []):
                name = str(item.get("name") or "")
                if _artist_matches(artist_q, name):
                    ls = item.get("life-span") or {}
                    begin = str(ls.get("begin") or "")[:4]
                    end = str(ls.get("end") or "")[:4]
                    years = f"{begin} – {end or ('nay' if begin else '')}".strip(" –") if begin else ""
                    return {
                        "mbid": str(item.get("id") or ""),
                        "country": str(item.get("country") or (item.get("area") or {}).get("name") or ""),
                        "artist_type": str(item.get("type") or ""),
                        "active_years": years,
                    }
        except Exception:
            pass
        return None

    def _fetch_artist_live(self, artist: str, include_bio: bool = True) -> tuple[dict[str, Any], bytes | None, str, str]:
        q = clean_artist_query(artist)
        if not q or q.lower() in {"various artists", "unknown", "unknown artist", "nhiều nghệ sĩ"}:
            return ({"name": artist, "found": False}, None, "", "")

        dz = self._fetch_deezer_artist(q)
        wiki = self._fetch_wikipedia_artist(q) if include_bio else None
        mb = self._fetch_mb_artist(q) if include_bio else None

        img_url = (dz or {}).get("image_url") or (wiki or {}).get("image_url") or ""
        img_bytes = None
        img_mime = ""
        if img_url:
            try:
                got = _http_get_image(img_url)
                if got:
                    img_bytes, img_mime = got
            except Exception:
                pass

        sources = []
        if dz:
            sources.append("Deezer")
        if wiki:
            sources.append(f"Wikipedia ({wiki['bio_lang'].upper()})")
        if mb:
            sources.append("MusicBrainz")
        src_str = " • ".join(sources)

        payload = {
            "name": artist,
            "query_used": q,
            "found": bool(sources),
            "bio": (wiki or {}).get("bio", ""),
            "bio_lang": (wiki or {}).get("bio_lang", ""),
            "wiki_url": (wiki or {}).get("wiki_url", ""),
            "country": (mb or {}).get("country", ""),
            "active_years": (mb or {}).get("active_years", ""),
            "artist_type": (mb or {}).get("artist_type", ""),
            "mbid": (mb or {}).get("mbid", ""),
            "fans": (dz or {}).get("fans", 0),
            "source": src_str,
            "has_image": bool(img_bytes),
        }
        return (payload, img_bytes, img_mime, src_str)

    def get_artist_info(self, artist: str, force: bool = False, include_bio: bool = True) -> dict[str, Any]:
        clean = str(artist or "").strip()
        if not clean:
            return {"name": "", "found": False, "enabled": self.is_enabled()}
        ckey = f"artist:{fold_meta(clean) or clean.lower()}"
        if not force:
            cached, img_b, _ = self._cache_get(ckey)
            if cached is not None:
                has_bio_already = bool(cached.get("bio") or cached.get("mbid") or not cached.get("found"))
                if (not include_bio) or has_bio_already:
                    out = dict(cached)
                    out["cached"] = True
                    out["enabled"] = self.is_enabled()
                    out["has_image"] = bool(img_b or out.get("has_image"))
                    return out
        if not self.is_enabled():
            return {"name": clean, "found": False, "enabled": False}

        is_owner, ev = self._acquire_singleflight(ckey)
        if not is_owner:
            ev.wait(timeout=6.0)
            cached, img_b, _ = self._cache_get(ckey)
            if cached is not None:
                out = dict(cached)
                out["cached"] = True
                out["enabled"] = True
                out["has_image"] = bool(img_b or out.get("has_image"))
                return out
            return {"name": clean, "found": False, "enabled": True}

        try:
            with self._fetch_sem:
                payload, img_b, img_m, src_str = self._fetch_artist_live(clean, include_bio=include_bio)
            self._cache_put(ckey, "artist", clean, payload, img_b, img_m, src_str)
            payload["cached"] = False
            payload["enabled"] = True
            return payload
        finally:
            self._release_singleflight(ckey, ev)

    def get_artist_image(self, artist: str) -> tuple[bytes, str] | None:
        clean = str(artist or "").strip()
        if not clean:
            return None
        ckey = f"artist:{fold_meta(clean) or clean.lower()}"
        cached, img_b, img_m = self._cache_get(ckey)
        if cached is not None:
            return (img_b, img_m or "image/jpeg") if img_b else None
        if not self.is_enabled():
            return None
        self.get_artist_info(clean, force=False, include_bio=False)
        _, img_b2, img_m2 = self._cache_get(ckey)
        return (img_b2, img_m2 or "image/jpeg") if img_b2 else None

    def _fetch_album_live(self, album: str, artist: str = "") -> tuple[dict[str, Any], bytes | None, str, str]:
        qa = re.sub(r"\s*[\(\[].*?[\)\]]\s*", " ", str(album or "")).strip() or str(album or "").strip()
        qart = clean_artist_query(artist)
        term = f"{qart} {qa}".strip() if qart else qa
        if not term:
            return ({"album": album, "artist": artist, "found": False}, None, "", "")

        cover_url = ""
        release_date = ""
        genre = ""
        label = ""
        country = ""
        mbid = ""
        sources: list[str] = []

        # 1. Deezer album search
        try:
            res = _http_get_json(f"https://api.deezer.com/search/album?q={urllib.parse.quote(term)}&limit=5")
            for item in (res.get("data") or []):
                cand_alb = str(item.get("title") or "")
                cand_art = str(((item.get("artist") or {}).get("name")) or "")
                if _album_matches(qa, qart, cand_alb, cand_art):
                    pic = item.get("cover_xl") or item.get("cover_big") or item.get("cover_medium") or ""
                    if is_allowed_img_url(pic):
                        cover_url = pic
                    sources.append("Deezer")
                    break
        except Exception:
            pass

        # 2. MusicBrainz release lookup (label, year, MBID + Cover Art Archive fallback)
        try:
            mb_q = f'release:"{qa}"' + (f' AND artist:"{qart}"' if qart else "")
            res = self._mb_get(f"https://musicbrainz.org/ws/2/release/?query={urllib.parse.quote(mb_q)}&fmt=json&limit=3")
            for rel in (res.get("releases") or []):
                cand_alb = str(rel.get("title") or "")
                ac = rel.get("artist-credit") or []
                cand_art = str(((ac[0] or {}).get("name")) or "") if ac else ""
                if _album_matches(qa, qart, cand_alb, cand_art):
                    mbid = str(rel.get("id") or "")
                    release_date = str(rel.get("date") or "")[:10]
                    country = str(rel.get("country") or "")
                    li = rel.get("label-info") or []
                    if li and isinstance(li[0], dict):
                        label = str(((li[0].get("label") or {}).get("name")) or "")
                    sources.append("MusicBrainz")
                    if not cover_url and mbid:
                        caa_url = f"https://coverartarchive.org/release/{mbid}/front-500"
                        try:
                            got = _http_get_image(caa_url)
                            if got:
                                payload = {
                                    "album": album,
                                    "artist": artist,
                                    "found": True,
                                    "label": label,
                                    "release_date": release_date,
                                    "genre": genre,
                                    "country": country,
                                    "mbid": mbid,
                                    "source": " • ".join(sources + ["CoverArtArchive"]),
                                    "has_image": True,
                                }
                                return (payload, got[0], got[1], payload["source"])
                        except Exception:
                            pass
                    break
        except Exception:
            pass

        # 3. iTunes fallback (strict artist+album checked!)
        if not cover_url or not genre or not release_date:
            try:
                res = _http_get_json(f"https://itunes.apple.com/search?term={urllib.parse.quote(term)}&entity=album&limit=5")
                for item in (res.get("results") or []):
                    cand_alb = str(item.get("collectionName") or "")
                    cand_art = str(item.get("artistName") or "")
                    if _album_matches(qa, qart, cand_alb, cand_art):
                        if not release_date:
                            release_date = str(item.get("releaseDate") or "")[:10]
                        if not genre:
                            genre = str(item.get("primaryGenreName") or "")
                        if not cover_url:
                            art100 = str(item.get("artworkUrl100") or "")
                            if art100:
                                cover_url = art100.replace("100x100bb", "600x600bb")
                        sources.append("iTunes")
                        break
            except Exception:
                pass

        img_bytes = None
        img_mime = ""
        if cover_url:
            try:
                got = _http_get_image(cover_url)
                if got:
                    img_bytes, img_mime = got
            except Exception:
                pass

        src_str = " • ".join(sources)
        payload = {
            "album": album,
            "artist": artist,
            "found": bool(sources),
            "label": label,
            "release_date": release_date,
            "genre": genre,
            "country": country,
            "mbid": mbid,
            "source": src_str,
            "has_image": bool(img_bytes),
        }
        return (payload, img_bytes, img_mime, src_str)

    def get_album_info(self, album: str, artist: str = "", force: bool = False) -> dict[str, Any]:
        alb_clean = str(album or "").strip()
        art_clean = str(artist or "").strip()
        if not alb_clean:
            return {"album": "", "artist": art_clean, "found": False, "enabled": self.is_enabled()}
        ckey = f"album:{fold_meta(alb_clean)}|{fold_meta(clean_artist_query(art_clean))}"
        if not force:
            cached, img_b, _ = self._cache_get(ckey)
            if cached is not None:
                out = dict(cached)
                out["cached"] = True
                out["enabled"] = self.is_enabled()
                out["has_image"] = bool(img_b or out.get("has_image"))
                return out
        if not self.is_enabled():
            return {"album": alb_clean, "artist": art_clean, "found": False, "enabled": False}

        is_owner, ev = self._acquire_singleflight(ckey)
        if not is_owner:
            ev.wait(timeout=6.0)
            cached, _, _ = self._cache_get(ckey)
            if cached is not None:
                out = dict(cached)
                out["cached"] = True
                out["enabled"] = True
                return out
            return {"album": alb_clean, "artist": art_clean, "found": False, "enabled": True}

        try:
            with self._fetch_sem:
                payload, img_b, img_m, src_str = self._fetch_album_live(alb_clean, art_clean)
            self._cache_put(ckey, "album", f"{alb_clean} - {art_clean}", payload, img_b, img_m, src_str)
            payload["cached"] = False
            payload["enabled"] = True
            return payload
        finally:
            self._release_singleflight(ckey, ev)

    def get_album_image(self, album: str, artist: str = "") -> tuple[bytes, str] | None:
        alb_clean = str(album or "").strip()
        if not alb_clean:
            return None
        ckey = f"album:{fold_meta(alb_clean)}|{fold_meta(clean_artist_query(artist))}"
        cached, img_b, img_m = self._cache_get(ckey)
        if cached is not None:
            return (img_b, img_m or "image/jpeg") if img_b else None
        if not self.is_enabled():
            return None
        self.get_album_info(alb_clean, artist, force=False)
        _, img_b2, img_m2 = self._cache_get(ckey)
        return (img_b2, img_m2 or "image/jpeg") if img_b2 else None

    def get_track_credits(self, title: str, artist: str = "", album: str = "", force: bool = False) -> dict[str, Any]:
        t_clean = str(title or "").strip()
        a_clean = str(artist or "").strip()
        alb_clean = str(album or "").strip()
        if not t_clean:
            return {"title": "", "found": False, "enabled": self.is_enabled()}
        ckey = f"track:{fold_meta(t_clean)}|{fold_meta(clean_artist_query(a_clean))}|{fold_meta(alb_clean)}"
        if not force:
            cached, _, _ = self._cache_get(ckey)
            if cached is not None:
                out = dict(cached)
                out["cached"] = True
                out["enabled"] = self.is_enabled()
                return out
        if not self.is_enabled():
            return {"title": t_clean, "found": False, "enabled": False}

        qart = clean_artist_query(a_clean)
        found_alb = alb_clean
        label = ""
        release_date = ""
        genre = ""
        mbid = ""
        sources: list[str] = []

        # Query MusicBrainz recording
        try:
            mb_q = f'recording:"{t_clean}"' + (f' AND artist:"{qart}"' if qart else "")
            res = self._mb_get(f"https://musicbrainz.org/ws/2/recording/?query={urllib.parse.quote(mb_q)}&fmt=json&limit=3")
            for rec in (res.get("recordings") or []):
                cand_title = str(rec.get("title") or "")
                ac = rec.get("artist-credit") or []
                cand_art = str(((ac[0] or {}).get("name")) or "") if ac else ""
                t_ok = fold_meta(t_clean) == fold_meta(cand_title) or (len(fold_meta(t_clean)) >= 4 and fold_meta(t_clean) in fold_meta(cand_title))
                a_ok = (not qart) or _artist_matches(qart, cand_art)
                if t_ok and a_ok:
                    mbid = str(rec.get("id") or "")
                    rels = rec.get("releases") or []
                    if rels:
                        found_alb = found_alb or str(rels[0].get("title") or "")
                        release_date = str(rels[0].get("date") or "")[:10]
                    sources.append("MusicBrainz")
                    break
        except Exception:
            pass

        # Enrich label / genre from album info if album available
        if found_alb:
            alb_meta = self.get_album_info(found_alb, a_clean, force=force)
            if alb_meta.get("found"):
                label = alb_meta.get("label") or label
                release_date = release_date or alb_meta.get("release_date", "")
                genre = alb_meta.get("genre") or genre
                if alb_meta.get("source"):
                    for part in str(alb_meta["source"]).split(" • "):
                        if part and part not in sources:
                            sources.append(part)

        payload = {
            "title": t_clean,
            "artist": a_clean,
            "album": found_alb,
            "label": label,
            "release_date": release_date,
            "genre": genre,
            "mbid": mbid,
            "found": bool(sources),
            "source": " • ".join(sources),
            "cached": False,
            "enabled": True,
        }
        self._cache_put(ckey, "track", f"{t_clean} - {a_clean}", payload, None, "", payload["source"])
        return payload
