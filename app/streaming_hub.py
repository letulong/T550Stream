#!/usr/bin/env python3
"""LEMINA-4 Unified Streaming Account Aggregator (TIDAL Hi-Res OAuth + YouTube Music + Radio FLAC).
Keeps credentials strictly inside state_dir (0600), resolves direct audio URLs for MPD bit-perfect playback.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

try:
    import tidalapi  # type: ignore
except ImportError:
    tidalapi = None

try:
    import ytmusicapi  # type: ignore
except ImportError:
    ytmusicapi = None


RADIO_STATIONS: list[dict[str, Any]] = [
    {
        "id": "rp-main",
        "provider": "radio",
        "title": "Radio Paradise — Main Mix (FLAC)",
        "artist": "Lossless 16-bit / 44.1 kHz • Eclectic",
        "album": "Radio Paradise",
        "stream_url": "https://stream.radioparadise.com/flac",
        "codec": "FLAC",
        "tier": "LOSSLESS",
        "badge": "FLAC 16/44.1",
        "cover_url": "",
    },
    {
        "id": "rp-mellow",
        "provider": "radio",
        "title": "Radio Paradise — Mellow Mix (FLAC)",
        "artist": "Lossless 16-bit / 44.1 kHz • Chill & Acoustic",
        "album": "Radio Paradise",
        "stream_url": "https://stream.radioparadise.com/mellow-flac",
        "codec": "FLAC",
        "tier": "LOSSLESS",
        "badge": "FLAC 16/44.1",
        "cover_url": "",
    },
    {
        "id": "rp-rock",
        "provider": "radio",
        "title": "Radio Paradise — Rock Mix (FLAC)",
        "artist": "Lossless 16-bit / 44.1 kHz • Classic & Modern Rock",
        "album": "Radio Paradise",
        "stream_url": "https://stream.radioparadise.com/rock-flac",
        "codec": "FLAC",
        "tier": "LOSSLESS",
        "badge": "FLAC 16/44.1",
        "cover_url": "",
    },
    {
        "id": "rp-global",
        "provider": "radio",
        "title": "Radio Paradise — Global Chill (FLAC)",
        "artist": "Lossless 16-bit / 44.1 kHz • World Music",
        "album": "Radio Paradise",
        "stream_url": "https://stream.radioparadise.com/world-etc-flac",
        "codec": "FLAC",
        "tier": "LOSSLESS",
        "badge": "FLAC 16/44.1",
        "cover_url": "",
    },
]

_SPOTIFY_URL_RE = re.compile(r"^https?://open\.spotify\.com/(?:intl-[a-z-]+/)?(track|album|playlist)/([A-Za-z0-9]+)", re.I)
_YTM_LIST_RE = re.compile(r"(?:[?&]list=|/playlist/)([A-Za-z0-9_-]{10,})", re.I)

TIDAL_HTTP_TIMEOUT_SEC = 10.0
TIDAL_PLAYLIST_FETCH_TIMEOUT_SEC = 12.0
TIDAL_PLAYLIST_LIMIT = 25


def configure_tidal_session_timeout(sess: Any, timeout: float = TIDAL_HTTP_TIMEOUT_SEC) -> Any:
    """Attach a default HTTP timeout to tidalapi.Session's underlying requests.Session."""
    req_sess = getattr(sess, "request_session", None)
    if req_sess is None:
        req_sess = getattr(sess, "requests", None)
    if req_sess is None:
        return sess
    orig_request = getattr(req_sess, "request", None)
    if callable(orig_request) and not getattr(req_sess, "_lemina_timeout_patched", False):
        def _timed_request(method: str, url: str, *args: Any, **kwargs: Any) -> Any:
            if kwargs.get("timeout") is None:
                kwargs["timeout"] = timeout
            return orig_request(method, url, *args, **kwargs)

        req_sess.request = _timed_request
        req_sess._lemina_timeout_patched = True
        req_sess._lemina_default_timeout = timeout
    return sess


def _atomic_secret_write(path: str, data: dict[str, Any] | str) -> None:
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    content = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(content)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def _format_tidal_track(tr: Any) -> dict[str, Any]:
    artists = []
    try:
        artists = [a.name for a in (getattr(tr, "artists", None) or []) if getattr(a, "name", None)]
    except Exception:
        pass
    if not artists and getattr(tr, "artist", None):
        artists = [tr.artist.name]
    alb = getattr(tr, "album", None)
    alb_name = getattr(alb, "name", "") if alb else ""
    cover_url = ""
    try:
        if alb and callable(getattr(alb, "image", None)):
            cover_url = alb.image(640) or ""
    except Exception:
        pass

    tags = [str(x).upper() for x in (getattr(tr, "media_metadata_tags", None) or [])]
    q_raw = str(getattr(tr, "audio_quality", "") or "").upper()
    is_mqa = "MQA" in tags or q_raw == "HI_RES"
    is_hires = is_mqa or "HIRES_LOSSLESS" in tags or q_raw in ("HI_RES_LOSSLESS", "HI_RES")
    if is_mqa:
        badge = "MQA Studio" if "MQA_STUDIO" in tags else "MQA"
        tier = "HI-RES"
    elif is_hires:
        badge = "HI-RES FLAC"
        tier = "HI-RES"
    else:
        badge = "FLAC 16/44.1"
        tier = "LOSSLESS"

    return {
        "provider": "tidal",
        "id": str(getattr(tr, "id", "")),
        "title": str(getattr(tr, "full_name", None) or getattr(tr, "name", "Track")),
        "artist": ", ".join(artists) or "—",
        "album": alb_name,
        "duration": int(getattr(tr, "duration", 0) or 0),
        "cover_url": cover_url,
        "tier": tier,
        "is_hires": is_hires,
        "is_mqa": is_mqa,
        "mqa_type": ("MQA Studio" if "MQA_STUDIO" in tags else "MQA") if is_mqa else None,
        "badge": badge,
        "play_ref": {"provider": "tidal", "id": str(getattr(tr, "id", ""))},
    }


def _format_ytm_item(it: dict[str, Any]) -> dict[str, Any] | None:
    vid = str(it.get("videoId") or "").strip()
    if not vid:
        return None
    artists = [a.get("name", "") for a in (it.get("artists") or []) if isinstance(a, dict) and a.get("name")]
    alb = it.get("album") or {}
    alb_name = alb.get("name", "") if isinstance(alb, dict) else ""
    thumbs = it.get("thumbnails") or []
    cover_url = thumbs[-1].get("url", "") if thumbs and isinstance(thumbs[-1], dict) else ""
    dur = int(it.get("duration_seconds") or 0)
    return {
        "provider": "ytmusic",
        "id": vid,
        "title": str(it.get("title") or "YouTube Music"),
        "artist": ", ".join(artists) or "YouTube Music",
        "album": alb_name,
        "duration": dur,
        "cover_url": cover_url,
        "tier": "STREAM",
        "is_hires": False,
        "is_mqa": False,
        "mqa_type": None,
        "badge": "YT Music Audio",
        "play_ref": {"provider": "ytmusic", "id": vid, "title": str(it.get("title") or ""), "artist": ", ".join(artists), "album": alb_name, "cover_url": cover_url},
    }


def resolve_spotify_oembed(url: str) -> dict[str, str] | None:
    """Resolve track/album title from official public Spotify oEmbed endpoint without API keys."""
    if not _SPOTIFY_URL_RE.match(url.strip()):
        return None
    ep = "https://open.spotify.com/oembed?url=" + urllib.parse.quote(url.strip(), safe="")
    req = urllib.request.Request(ep, headers={"User-Agent": "LEMINA-RELAX/3.7", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=6.0) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
            title = str(data.get("title") or "").strip()
            thumb = str(data.get("thumbnail_url") or "").strip()
            if not title:
                return None
            return {"title": title, "cover_url": thumb}
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None


def resolve_spotify_collection(url: str) -> dict[str, Any] | None:
    """Extract tracklist & cover art from a public Spotify track/album/playlist URL via Spotify embed JSON."""
    m = _SPOTIFY_URL_RE.match(url.strip())
    if not m:
        return None
    kind, sp_id = m.group(1).lower(), m.group(2)
    embed_url = f"https://open.spotify.com/embed/{kind}/{sp_id}"
    req = urllib.request.Request(
        embed_url,
        headers={
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    tracks: list[dict[str, Any]] = []
    col_title = ""
    cover_url = ""
    try:
        with urllib.request.urlopen(req, timeout=8.0) as resp:
            html_txt = resp.read(2 * 1024 * 1024).decode("utf-8", errors="ignore")
        nd = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', html_txt, re.S)
        if nd:
            data = json.loads(nd.group(1))
            entity = (((data.get("props") or {}).get("pageProps") or {}).get("state") or {}).get("data", {}).get("entity") or {}
            col_title = str(entity.get("name") or entity.get("title") or "").strip()
            cover_imgs = ((entity.get("coverArt") or {}).get("sources") or [])
            if not cover_imgs:
                cover_imgs = ((entity.get("visualIdentity") or {}).get("image") or [])
            if cover_imgs and isinstance(cover_imgs[0], dict):
                cover_url = str(cover_imgs[0].get("url") or "").strip()
            raw_list = entity.get("trackList") or []
            if not raw_list and kind == "track" and col_title:
                sub = str(entity.get("subtitle") or "").strip()
                if not sub and isinstance(entity.get("artists"), list):
                    sub = ", ".join(str(a.get("name") or "") for a in entity["artists"] if isinstance(a, dict) and a.get("name"))
                raw_list = [{"title": col_title, "subtitle": sub, "duration": entity.get("duration") or 0}]
            for t in raw_list[:40]:
                if not isinstance(t, dict):
                    continue
                t_name = str(t.get("title") or "").strip()
                if not t_name:
                    continue
                t_artist = str(t.get("subtitle") or "").replace("\xa0", " ").strip()
                dur_ms = int(t.get("duration") or 0)
                tracks.append({
                    "title": t_name,
                    "artist": t_artist,
                    "album": col_title if kind == "album" else "",
                    "duration": round(dur_ms / 1000) if dur_ms > 1000 else dur_ms,
                    "cover_url": cover_url,
                })
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError, ValueError):
        pass

    if not tracks:
        oem = resolve_spotify_oembed(url)
        if not oem:
            return None
        col_title = oem["title"]
        cover_url = oem.get("cover_url", "")
        tracks = [{"title": col_title, "artist": "", "album": "", "duration": 0, "cover_url": cover_url}]

    return {"kind": kind, "id": sp_id, "title": col_title or "Spotify", "cover_url": cover_url, "tracks": tracks}


class StreamingHub:
    """Unified account & search manager for TIDAL, YouTube Music, and curated Lossless Radio."""

    def __init__(self, state_dir: str = ""):
        self.state_dir = state_dir
        self._lock = threading.Lock()
        self._tidal_session: Any = None
        self._tidal_pending: dict[str, Any] = {}
        self._ytm_client: Any = None

    def _tidal_path(self) -> str:
        return os.path.join(self.state_dir, "tidal-session.json") if self.state_dir else ""

    def _ytm_path(self) -> str:
        return os.path.join(self.state_dir, "ytmusic-auth.json") if self.state_dir else ""

    def _ensure_tidal(self) -> Any:
        if tidalapi is None:
            return None
        with self._lock:
            if self._tidal_session is not None:
                configure_tidal_session_timeout(self._tidal_session)
                if self._tidal_session.check_login():
                    return self._tidal_session
            tfile = self._tidal_path()
            if tfile and os.path.isfile(tfile):
                try:
                    with open(tfile, "r", encoding="utf-8") as fh:
                        raw = json.loads(fh.read())
                    cfg = tidalapi.Config(quality=tidalapi.Quality.hi_res_lossless)
                    sess = configure_tidal_session_timeout(tidalapi.Session(cfg))
                    exp = raw.get("expiry_time")
                    ok = sess.load_oauth_session(
                        raw.get("token_type", "Bearer"),
                        raw.get("access_token", ""),
                        raw.get("refresh_token"),
                        exp,
                        is_pkce=bool(raw.get("is_pkce", False)),
                    )
                    if ok and sess.check_login():
                        self._tidal_session = sess
                        return sess
                except Exception:
                    pass
            return None

    def _save_tidal_session(self, sess: Any) -> None:
        tfile = self._tidal_path()
        if not tfile:
            return
        exp = getattr(sess, "expiry_time", None)
        exp_str = exp.isoformat() if isinstance(exp, datetime.datetime) else (str(exp) if exp else None)
        payload = {
            "token_type": getattr(sess, "token_type", "Bearer") or "Bearer",
            "access_token": getattr(sess, "access_token", "") or "",
            "refresh_token": getattr(sess, "refresh_token", None),
            "expiry_time": exp_str,
            "is_pkce": bool(getattr(sess, "is_pkce", False)),
            "country_code": getattr(sess, "country_code", "") or "",
            "user_id": str(getattr(getattr(sess, "user", None), "id", "") or ""),
            "username": str(getattr(getattr(sess, "user", None), "username", "") or getattr(getattr(sess, "user", None), "email", "") or ""),
        }
        _atomic_secret_write(tfile, payload)

    def _ensure_ytm(self) -> tuple[Any, bool]:
        if ytmusicapi is None:
            return (None, False)
        with self._lock:
            if self._ytm_client is not None:
                has_auth = bool(self._ytm_path() and os.path.isfile(self._ytm_path()))
                return (self._ytm_client, has_auth)
            yfile = self._ytm_path()
            if yfile and os.path.isfile(yfile):
                try:
                    self._ytm_client = ytmusicapi.YTMusic(yfile)
                    return (self._ytm_client, True)
                except Exception:
                    pass
            try:
                self._ytm_client = ytmusicapi.YTMusic()
                return (self._ytm_client, False)
            except Exception:
                return (None, False)

    def accounts_status(self) -> dict[str, Any]:
        tsess = self._ensure_tidal()
        tidal_user = None
        if tsess and getattr(tsess, "user", None):
            u = tsess.user
            tidal_user = getattr(u, "username", None) or getattr(u, "email", None) or f"UID {getattr(u, 'id', '')}"
        pending_info = None
        with self._lock:
            if self._tidal_pending:
                if time.time() < float(self._tidal_pending.get("expires_at", 0)):
                    pending_info = {
                        "verification_uri": self._tidal_pending["verification_uri"],
                        "user_code": self._tidal_pending["user_code"],
                        "expires_in": max(1, int(self._tidal_pending["expires_at"] - time.time())),
                    }
                else:
                    self._tidal_pending.clear()

        _, ytm_auth = self._ensure_ytm()
        return {
            "tidal": {
                "sdk_ready": tidalapi is not None,
                "connected": bool(tsess),
                "user": tidal_user,
                "quality": "HI_RES_LOSSLESS (24-bit/192kHz & MQA)" if tsess else None,
                "pending": pending_info,
            },
            "ytmusic": {
                "sdk_ready": ytmusicapi is not None,
                "connected": ytm_auth,
                "search_ready": ytmusicapi is not None,
            },
            "radio_count": len(RADIO_STATIONS),
        }

    def start_tidal_oauth(self) -> dict[str, Any]:
        if tidalapi is None:
            raise RuntimeError("Thư viện tidalapi chưa được cài trên hệ thống")
        cfg = tidalapi.Config(quality=tidalapi.Quality.hi_res_lossless)
        sess = configure_tidal_session_timeout(tidalapi.Session(cfg))
        link, fut = sess.login_oauth()
        uri = str(getattr(link, "verification_uri_complete", None) or getattr(link, "verification_uri", ""))
        if uri and not uri.startswith("http"):
            uri = "https://" + uri.lstrip("/")
        code = str(getattr(link, "user_code", "") or "")
        expires_in = int(getattr(link, "expires_in", 300) or 300)

        with self._lock:
            self._tidal_pending = {
                "session": sess,
                "future": fut,
                "verification_uri": uri,
                "user_code": code,
                "expires_at": time.time() + expires_in,
            }

        def _wait_bg() -> None:
            try:
                fut.result(timeout=min(300, expires_in))
                if sess.check_login():
                    self._save_tidal_session(sess)
                    with self._lock:
                        self._tidal_session = sess
                        self._tidal_pending.clear()
            except Exception:
                with self._lock:
                    self._tidal_pending.clear()

        threading.Thread(target=_wait_bg, daemon=True).start()
        return {"verification_uri": uri, "user_code": code, "expires_in": expires_in}

    def logout_tidal(self) -> None:
        with self._lock:
            self._tidal_session = None
            self._tidal_pending.clear()
        tfile = self._tidal_path()
        if tfile and os.path.isfile(tfile):
            try:
                os.remove(tfile)
            except OSError:
                pass

    def save_ytm_headers(self, headers_raw: str) -> dict[str, Any]:
        if ytmusicapi is None:
            raise RuntimeError("Thư viện ytmusicapi chưa được cài trên hệ thống")
        raw = str(headers_raw or "").strip()
        if len(raw) < 20 or len(raw) > 32768 or "cookie:" not in raw.lower():
            raise ValueError("Cần dán Request Headers có chứa dòng Cookie từ music.youtube.com")
        yfile = self._ytm_path()
        if not yfile:
            raise RuntimeError("State directory not configured")
        os.makedirs(os.path.dirname(yfile), mode=0o700, exist_ok=True)
        tmp_yfile = f"{yfile}.tmp.{os.getpid()}"
        try:
            ytmusicapi.setup(filepath=tmp_yfile, headers_raw=raw)
            os.chmod(tmp_yfile, 0o600)
            client = ytmusicapi.YTMusic(tmp_yfile)
            _ = client.get_library_playlists(limit=5)
            os.replace(tmp_yfile, yfile)
        except Exception:
            if os.path.isfile(tmp_yfile):
                try:
                    os.remove(tmp_yfile)
                except OSError:
                    pass
            raise
        with self._lock:
            self._ytm_client = client
        return {"ok": True, "connected": True}

    def logout_ytm(self) -> None:
        with self._lock:
            self._ytm_client = None
        yfile = self._ytm_path()
        if yfile and os.path.isfile(yfile):
            try:
                os.remove(yfile)
            except OSError:
                pass

    def search_all(self, query: str, provider: str = "all", limit: int = 18) -> dict[str, Any]:
        q = str(query or "").strip()
        if not q:
            return {"query": "", "items": [], "errors": {}}
        items: list[dict[str, Any]] = []
        errors: dict[str, str] = {}

        if provider in ("all", "tidal"):
            tsess = self._ensure_tidal()
            if tsess:
                try:
                    res = tsess.search(q, models=[tidalapi.Track], limit=limit)
                    for tr in (res.get("tracks") or []):
                        items.append(_format_tidal_track(tr))
                except Exception as exc:
                    errors["tidal"] = str(exc)[:140]
            elif provider == "tidal":
                errors["tidal"] = "Chưa đăng nhập tài khoản TIDAL"

        if provider in ("all", "ytmusic"):
            yt, _ = self._ensure_ytm()
            if yt:
                try:
                    res = yt.search(q, filter="songs", limit=limit)
                    for it in res:
                        fmt = _format_ytm_item(it)
                        if fmt:
                            items.append(fmt)
                except Exception as exc:
                    errors["ytmusic"] = str(exc)[:140]
            elif provider == "ytmusic":
                errors["ytmusic"] = "ytmusicapi chưa sẵn sàng"

        return {"query": q, "items": items, "errors": errors}

    def tidal_library(
        self,
        section: str = "favorites",
        playlist_id: str = "",
        timeout_sec: float = TIDAL_PLAYLIST_FETCH_TIMEOUT_SEC,
    ) -> dict[str, Any]:
        tsess = self._ensure_tidal()
        if not tsess:
            raise ValueError("Chưa đăng nhập tài khoản TIDAL")
        u = tsess.user
        if playlist_id:
            pl = tsess.playlist(playlist_id)
            tracks = [_format_tidal_track(tr) for tr in (pl.tracks(limit=100) or [])]
            return {"title": getattr(pl, "name", "TIDAL Playlist"), "playlists": [], "tracks": tracks}
        if section == "playlists":
            done_ev = threading.Event()
            box: dict[str, Any] = {}

            def _fetch() -> None:
                try:
                    use_bounded = (
                        getattr(type(u), "__module__", "").startswith("tidalapi")
                        and callable(getattr(u, "playlist_and_favorite_playlists", None))
                    )
                    if use_bounded:
                        raw_pls = u.playlist_and_favorite_playlists(offset=0, limit=TIDAL_PLAYLIST_LIMIT) or []
                    else:
                        raw_pls = u.playlists() or []
                    box["playlists"] = [
                        {
                            "id": str(getattr(p, "id", "")),
                            "name": str(getattr(p, "name", "Playlist")),
                            "num_tracks": int(getattr(p, "num_tracks", 0) or 0),
                        }
                        for p in raw_pls[:TIDAL_PLAYLIST_LIMIT]
                    ]
                except Exception as exc:
                    box["error"] = exc
                finally:
                    done_ev.set()

            threading.Thread(target=_fetch, daemon=True).start()
            if not done_ev.wait(timeout=max(0.05, float(timeout_sec))):
                raise TimeoutError("Tải danh sách playlist TIDAL quá thời gian chờ")
            if "error" in box:
                err = box["error"]
                if isinstance(err, TimeoutError) or "timeout" in type(err).__name__.lower():
                    raise TimeoutError("Tải danh sách playlist TIDAL quá thời gian chờ") from err
                raise err
            return {"playlists": box.get("playlists", []), "tracks": []}
        tracks = [_format_tidal_track(tr) for tr in (u.favorites.tracks(limit=60) or [])]
        return {"playlists": [], "tracks": tracks}

    def ytm_library(self, section: str = "liked", playlist_id: str = "") -> dict[str, Any]:
        yt, has_auth = self._ensure_ytm()
        if not yt or not has_auth:
            raise ValueError("Chưa gắn Cookie tài khoản YouTube Music")
        if playlist_id:
            pl = yt.get_playlist(playlist_id, limit=100)
            tracks = [x for x in (_format_ytm_item(it) for it in (pl.get("tracks") or [])) if x]
            return {"title": str(pl.get("title") or "YouTube Music Playlist"), "playlists": [], "tracks": tracks}
        if section == "playlists":
            pls = []
            for p in (yt.get_library_playlists(limit=40) or []):
                pls.append({
                    "id": str(p.get("playlistId") or ""),
                    "name": str(p.get("title") or "Playlist"),
                    "num_tracks": p.get("count") or "",
                })
            return {"playlists": pls, "tracks": []}
        liked = yt.get_liked_songs(limit=60)
        tracks = [x for x in (_format_ytm_item(it) for it in (liked.get("tracks") or [])) if x]
        return {"playlists": [], "tracks": tracks}

    def ytm_discover(self, limit: int = 24) -> dict[str, Any]:
        """Public cookie-free YouTube Music discovery (VN charts + popular audiophile fallback)."""
        yt, _ = self._ensure_ytm()
        if not yt:
            raise ValueError("ytmusicapi chưa sẵn sàng")
        tracks: list[dict[str, Any]] = []
        try:
            charts = yt.get_charts(country="VN") or {}
            songs = (charts.get("songs") or {}).get("items") or []
            if not songs:
                songs = (charts.get("videos") or {}).get("items") or []
            tracks = [x for x in (_format_ytm_item(it) for it in songs[:limit]) if x]
        except Exception:
            pass
        if not tracks:
            try:
                res = yt.search("Nhạc Việt Bolero Acoustic Hi-Res", filter="songs", limit=limit)
                tracks = [x for x in (_format_ytm_item(it) for it in (res or [])) if x]
            except Exception:
                pass
        return {"title": "YouTube Music Thịnh hành (Không cần đăng nhập)", "tracks": tracks}

    def ytm_playlist_by_url(self, url_or_id: str, limit: int = 100) -> dict[str, Any]:
        """Load any public or unlisted YouTube / YouTube Music playlist without requiring cookies."""
        yt, _ = self._ensure_ytm()
        if not yt:
            raise ValueError("ytmusicapi chưa sẵn sàng")
        raw = str(url_or_id or "").strip()
        m = _YTM_LIST_RE.search(raw)
        pl_id = m.group(1) if m else (raw if re.match(r"^[A-Za-z0-9_-]{10,80}$", raw) else "")
        if not pl_id:
            raise ValueError("Link Playlist YouTube / YouTube Music không hợp lệ (phải có ?list=...)")
        pl = yt.get_playlist(pl_id, limit=limit)
        tracks = [x for x in (_format_ytm_item(it) for it in (pl.get("tracks") or [])) if x]
        return {"title": str(pl.get("title") or "YouTube Music Playlist"), "id": pl_id, "tracks": tracks}

    def spotify_import(self, url: str, limit: int = 25) -> dict[str, Any]:
        """Import Spotify Track/Album/Playlist URL and match playable Hi-Res TIDAL / YTM sources."""
        col = resolve_spotify_collection(url)
        if not col or not col.get("tracks"):
            raise ValueError("Không đọc được bài hát từ link Spotify này (hãy dùng link open.spotify.com/track|album|playlist/...)")
        tsess = self._ensure_tidal()
        yt, _ = self._ensure_ytm()
        out_tracks: list[dict[str, Any]] = []
        for idx, sp_tr in enumerate(col["tracks"][:limit], start=1):
            q = f"{sp_tr['title']} {sp_tr['artist']}".strip()
            matched: dict[str, Any] | None = None
            if tsess:
                try:
                    res = tsess.search(q, models=[tidalapi.Track], limit=2)
                    cand = (res.get("tracks") or [None])[0]
                    if cand:
                        matched = _format_tidal_track(cand)
                        matched["badge"] = f"Spotify → {matched['badge']}"
                except Exception:
                    pass
            if not matched and yt:
                try:
                    res = yt.search(q, filter="songs", limit=1)
                    if res:
                        matched = _format_ytm_item(res[0])
                        if matched:
                            matched["badge"] = "Spotify → YT Music"
                except Exception:
                    pass
            if matched:
                if sp_tr.get("cover_url") and not matched.get("cover_url"):
                    matched["cover_url"] = sp_tr["cover_url"]
                matched["spotify_source"] = col["title"]
                out_tracks.append(matched)
        return {
            "kind": col["kind"],
            "title": col["title"],
            "cover_url": col.get("cover_url", ""),
            "total_spotify": len(col["tracks"]),
            "tracks": out_tracks,
        }

    def resolve_tidal_stream(self, track_id: str) -> dict[str, Any]:
        tsess = self._ensure_tidal()
        if not tsess:
            raise ValueError("Chưa đăng nhập tài khoản TIDAL")
        tr = tsess.track(int(track_id) if str(track_id).isdigit() else track_id)
        meta = _format_tidal_track(tr)
        stream_url = ""
        bit_depth = None
        sample_rate = None

        # Prefer direct BTS FLAC URL (Hi-Res or Lossless) for native MPD compatibility; protect quality under lock
        with self._lock:
            try:
                for qual in (tidalapi.Quality.hi_res_lossless, tidalapi.Quality.high_lossless, tidalapi.Quality.low_320k):
                    tsess.config.quality = qual
                    try:
                        st = tr.get_stream()
                        bit_depth = getattr(st, "bit_depth", None) or bit_depth
                        sample_rate = getattr(st, "sample_rate", None) or sample_rate
                        mime = str(getattr(st, "manifest_mime_type", "") or "").lower()
                        if "dash" not in mime:
                            manifest = st.get_stream_manifest()
                            urls = manifest.get_urls()
                            if urls:
                                stream_url = str(urls[0])
                                break
                    except Exception:
                        pass
                    if not stream_url and not getattr(tsess, "is_pkce", False):
                        try:
                            u = tr.get_url()
                            if u:
                                stream_url = str(u)
                                break
                        except Exception:
                            pass
            finally:
                tsess.config.quality = tidalapi.Quality.hi_res_lossless

        if not stream_url:
            raise RuntimeError("Không lấy được luồng FLAC trực tiếp từ TIDAL cho bài này")

        return {
            "stream_url": stream_url,
            "original_url": f"https://tidal.com/browse/track/{meta['id']}",
            "title": meta["title"],
            "artist": meta["artist"],
            "album": meta["album"] or "TIDAL Hi-Res",
            "source": f"TIDAL ({bit_depth or 16}-bit/{round((sample_rate or 44100)/1000, 1)}kHz)" if sample_rate else "TIDAL Lossless",
            "ext": ".flac",
            "duration": float(meta["duration"]),
            "cover_url": meta["cover_url"],
            "is_mqa": meta["is_mqa"],
            "mqa_type": meta["mqa_type"],
            "is_hires": bool(meta["is_hires"] or (sample_rate and sample_rate > 48000) or (bit_depth and bit_depth > 16)),
        }
