#!/usr/bin/env python3
"""Offline unit & security tests for LEMINA-3 RELAX v2 backend and static UI."""
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import threading
import time
import types
import unittest
import urllib.error
import urllib.request
from unittest import mock

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(BASE_DIR, "app"))
import server  # noqa: E402
import streaming_hub  # noqa: E402


class TestRelaxV2SecurityAndMedia(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lemina-relax-v2-")
        self.root = os.path.join(self.tmp, "music")
        self.outside = os.path.join(self.tmp, "secret")
        os.makedirs(os.path.join(self.root, "Yao Si Ting - The Collection", "Vol 1", "Disc 1", "Covers"))
        os.makedirs(self.outside)
        self.ok_flac = os.path.join(self.root, "Yao Si Ting - The Collection", "Vol 1", "Disc 1", "01.flac")
        with open(self.ok_flac, "wb") as fh:
            fh.write(b"fLaCmock")
        self.deep_cover = os.path.join(self.root, "Yao Si Ting - The Collection", "Vol 1", "Disc 1", "Covers", "cover.jpg")
        with open(self.deep_cover, "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0MOCKJPG")
        self.secret_file = os.path.join(self.outside, "secret.flac")
        with open(self.secret_file, "wb") as fh:
            fh.write(b"SECRET")
        os.symlink(self.secret_file, os.path.join(self.root, "escape.flac"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_safe_rel_path_blocks_traversal_and_symlink_escape(self):
        self.assertIsNotNone(server.safe_rel_path(self.root, "Yao Si Ting - The Collection/Vol 1/Disc 1/01.flac"))
        self.assertIsNone(server.safe_rel_path(self.root, "../secret/secret.flac"))
        self.assertIsNone(server.safe_rel_path(self.root, "Yao Si Ting - The Collection/../../../../etc/passwd"))
        self.assertIsNone(server.safe_rel_path(self.root, "escape.flac"))
        self.assertIsNone(server.safe_rel_path(self.root, ""))

    def test_deep_cover_lookup_finds_nested_cover(self):
        found = server.find_local_cover(self.root, "Yao Si Ting - The Collection", max_depth=5)
        self.assertEqual(found, os.path.realpath(self.deep_cover))

    def test_sample_audios_found_deeply(self):
        samples = server.find_sample_audios_in_dir(self.root, "Yao Si Ting - The Collection", limit=4, max_depth=6)
        self.assertEqual(len(samples), 1)
        self.assertTrue(samples[0].endswith("01.flac"))

    def test_parse_audio_format_and_badges(self):
        f1 = server.parse_audio_format("44100:16:2")
        self.assertEqual(f1["label"], "44.1 kHz / 16-bit")
        self.assertEqual(f1["badge"], "16/44.1")
        f2 = server.parse_audio_format("96000:24:2")
        self.assertEqual(f2["badge"], "HI-RES")
        f3 = server.parse_audio_format("dsd64:2")
        self.assertEqual(f3["label"], "DSD64 • 2ch")
        self.assertEqual(f3["badge"], "DSD64")

    def test_parse_hw_params_active_and_closed(self):
        proc = os.path.join(self.tmp, "asound")
        os.makedirs(os.path.join(proc, "card2", "pcm0p", "sub0"))
        with open(os.path.join(proc, "cards"), "w", encoding="utf-8") as fh:
            fh.write(" 0 [HID ]: USB-Audio\n 2 [PRO2 ]: USB-Audio - DAWN PRO2\n")
        hw = os.path.join(proc, "card2", "pcm0p", "sub0", "hw_params")
        with open(hw, "w", encoding="utf-8") as fh:
            fh.write("closed\n")
        idle = server.parse_hw_params("PRO2", proc)
        self.assertTrue(idle["detected"])
        self.assertFalse(idle["active"])
        with open(hw, "w", encoding="utf-8") as fh:
            fh.write("access: RW_INTERLEAVED\nformat: S24_3LE\nchannels: 2\nrate: 96000 (96000/1)\n")
        live = server.parse_hw_params("PRO2", proc)
        self.assertTrue(live["active"])
        self.assertEqual(live["format"], "S24_3LE")
        self.assertEqual(live["rate_hz"], 96000)

    def test_session_hmac_tamper_expiry_and_ratelimit(self):
        secret_file = os.path.join(self.tmp, "session.secret")
        store = server.SessionStore(secret_file, ttl_sec=60)
        tok = store.create("admin01", is_admin=True)
        sess = store.verify(tok)
        self.assertEqual(sess, {"username": "admin01", "is_admin": True})
        self.assertIsNone(store.verify(tok + "a"))
        self.assertIsNone(store.verify("garbage"))
        # Persistence check
        store2 = server.SessionStore(secret_file, ttl_sec=60)
        self.assertEqual(store2.verify(tok), {"username": "admin01", "is_admin": True})
        # Expiry check
        expired_store = server.SessionStore(secret_file, ttl_sec=-1)
        old_tok = expired_store.create("admin01", False)
        self.assertIsNone(expired_store.verify(old_tok))
        # Rate limit check
        for _ in range(10):
            self.assertTrue(store.check_rate_limit("1.2.3.4", max_fails=10))
            store.record_failure("1.2.3.4")
        self.assertFalse(store.check_rate_limit("1.2.3.4", max_fails=10))
        store.clear_failures("1.2.3.4")
        self.assertTrue(store.check_rate_limit("1.2.3.4", max_fails=10))

    def test_rejects_disallowed_transport_actions(self):
        app = server.RelaxApp(self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "PRO2")
        for bad in (
            {"action": "setvol", "value": 100},
            {"action": "raw_cmd", "cmd": "clear"},
            {"action": "play_uris", "uris": ["../secret/secret.flac"]},
            {"action": "play_playlist", "name": "../etc/passwd"},
            {"action": "save_playlist", "name": ".hidden"},
        ):
            with self.assertRaises(ValueError):
                app.handle_transport(bad)

    def test_smart_id_tag_inference_and_sorting(self):
        client = server.MPDClient(music_root=self.root)
        t1 = client.norm_track({"file": "Yao Si Ting/Album A (2020)/CD2/02 - Scarborough Fair.flac", "Format": "96000:24:2", "Time": "240"})
        self.assertEqual(t1["title"], "Scarborough Fair")
        self.assertEqual(t1["track_num"], 2)
        self.assertEqual(t1["disc_num"], 2)
        self.assertEqual(t1["album"], "Album A (2020)")
        self.assertEqual(t1["tag_source"], "inferred")
        self.assertEqual(t1["format"]["tier"], "HI-RES")

        t2 = client.norm_track({
            "file": "Yao Si Ting/Album A (2020)/CD1/01.flac",
            "Title": "Speak Softly",
            "Artist": "Yao Si Ting",
            "Album": "Endless Love",
            "Track": "01/12",
            "Disc": "1/2",
            "Date": "2018-05-01",
            "Composer": "Nino Rota",
            "Format": "dsd64:2",
        })
        self.assertEqual(t2["tag_source"], "embedded")
        self.assertEqual(t2["year"], 2018)
        self.assertEqual(t2["track_num"], 1)
        self.assertEqual(t2["track_total"], 12)
        self.assertEqual(t2["disc_num"], 1)
        self.assertEqual(t2["format"]["tier"], "DSD")

        by_track = client.sort_tracks([t1, t2], "track")
        self.assertEqual([t["title"] for t in by_track], ["Speak Softly", "Scarborough Fair"])
        by_qual = client.sort_tracks([t1, t2], "quality")
        self.assertEqual([t["title"] for t in by_qual], ["Speak Softly", "Scarborough Fair"])

    def test_uapp_audio_settings_validation_and_persistence(self):
        secret = os.path.join(self.tmp, "state", "session.secret")
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"),
            "127.0.0.1", 6600, "AUTO", session_secret_file=secret
        )
        saved = app.save_audio_settings({
            "output_mode": "usb_only",
            "bit_perfect": False,
            "mqa_passthrough": True,
            "dsd_mode": "native",
            "max_sample_rate": 96000,
            "audio_buffer_size_kb": 65536,
            "alsa_buffer_time_us": 500000,
            "alsa_period_time_us": 20000,
            "cpu_governor": "performance",
            "crossfade_sec": 4,
            "replaygain": "track",
            "bad_injection": "rm -rf /",
        })
        self.assertEqual(saved["output_mode"], "usb_only")
        self.assertTrue(saved["mqa_passthrough"])
        self.assertTrue(saved["bit_perfect"])  # MQA Passthrough forces Bit-Perfect
        self.assertEqual(saved["max_sample_rate"], 0)
        self.assertEqual(saved["dsd_mode"], "native")
        self.assertEqual(saved["audio_buffer_size_kb"], 65536)
        self.assertEqual(saved["crossfade_sec"], 0)
        self.assertEqual(saved["replaygain"], "off")
        self.assertNotIn("bad_injection", saved)
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "state", "audio-settings.req")))

    def test_flac_mqa_detection_and_hires_badges(self):
        import struct
        mqa_flac = os.path.join(self.root, "Yao Si Ting - The Collection", "Vol 1", "Disc 1", "mqa_test.flac")
        comments = [b"ENCODER=Lavf", b"MQAENCODER=MQA Studio 2.0", b"ORIGINALSAMPLERATE=192000"]
        vc = struct.pack("<I", 4) + b"TEST" + struct.pack("<I", len(comments))
        for c in comments:
            vc += struct.pack("<I", len(c)) + c
        hdr = bytes([0x84]) + len(vc).to_bytes(3, "big")
        with open(mqa_flac, "wb") as fh:
            fh.write(b"fLaC" + hdr + vc)

        mqa_info = server.inspect_flac_mqa(mqa_flac)
        self.assertTrue(mqa_info["is_mqa"])
        self.assertEqual(mqa_info["mqa_type"], "MQA Studio")
        self.assertEqual(mqa_info["mqa_orig_rate"], 192000)

        cd_fmt = server.parse_audio_format("44100:16:2", ".flac")
        cd_badge = server.compute_audio_badge(cd_fmt, {"file": "01.flac"}, ".flac", full_path=self.ok_flac)
        self.assertFalse(cd_badge["is_hires"])
        self.assertFalse(cd_badge["is_mqa"])
        self.assertIsNone(cd_badge["hires_label"])

        mqa_badge = server.compute_audio_badge(server.parse_audio_format("44100:24:2", ".flac"), {"file": "mqa_test.flac"}, ".flac", full_path=mqa_flac)
        self.assertTrue(mqa_badge["is_hires"])
        self.assertTrue(mqa_badge["is_mqa"])
        self.assertEqual(mqa_badge["mqa_type"], "MQA Studio")
        self.assertEqual(mqa_badge["hires_label"], "HI-RES AUDIO")

    def test_validate_stream_url_and_service_action_allowlist(self):
        self.assertEqual(
            server.validate_stream_url("https://music.youtube.com/watch?v=dQw4w9WgXcQ"),
            "https://music.youtube.com/watch?v=dQw4w9WgXcQ",
        )
        for bad in (
            "",
            "file:///etc/passwd",
            "http://127.0.0.1:4535/relax-api/status",
            "http://localhost:6600",
            "http://192.168.1.10/secret.flac",
            "https://example.com/a\nrm -rf",
        ):
            with self.assertRaises(ValueError):
                server.validate_stream_url(bad)

        secret = os.path.join(self.tmp, "state2", "session.secret")
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"),
            "127.0.0.1", 6600, "AUTO", session_secret_file=secret
        )
        ok = app.service_action({"unit": "librespot", "action": "restart"})
        self.assertTrue(ok["ok"])
        ok_naa = app.service_action({"unit": "networkaudiod", "action": "restart"})
        self.assertTrue(ok_naa["ok"])
        self.assertTrue(os.path.isfile(os.path.join(self.tmp, "state2", "service-action.req")))
        ok_dis = app.service_action({"unit": "librespot", "action": "disable"})
        self.assertTrue(ok_dis["ok"])
        ok_eco = app.service_action({"action": "eco_standby"})
        self.assertTrue(ok_eco["ok"])
        with self.assertRaises(ValueError):
            app.service_action({"unit": "mpd", "action": "disable"})
        with self.assertRaises(ValueError):
            app.service_action({"unit": "sshd", "action": "restart"})
        with self.assertRaises(ValueError):
            app.service_action({"unit": "mpd", "action": "stop"})
        ok_scan = app.service_action({"unit": "mpd", "action": "rescan_storage"})
        self.assertTrue(ok_scan["ok"])

    def test_deep_audio_analysis_dsd_float_alac_aac_cue_corrupt(self):
        # 1. Numeric MPD DSD rates + DoP
        f_dsd64 = server.parse_audio_format("2822400:1:2", ".dsf")
        self.assertEqual(f_dsd64["tier"], "DSD")
        self.assertEqual(f_dsd64["badge"], "DSD64")
        self.assertIn("2.8 MHz", f_dsd64["label"])
        f_dsd128 = server.parse_audio_format("5644800:1:2", ".dff")
        self.assertEqual(f_dsd128["badge"], "DSD128")

        # 2. 32-bit Float format from MPD
        f_float = server.parse_audio_format("96000:f:2", ".wav")
        self.assertTrue(f_float["is_float"])
        self.assertEqual(f_float["bit_depth"], 32)
        self.assertEqual(f_float["tier"], "HI-RES")
        self.assertEqual(f_float["label"], "96 kHz / 32-bit Float")

        # 3. ALAC vs AAC .m4a distinction + real DSF header + corrupt 0-byte file + CUE track
        album_dir = os.path.join(self.root, "Artist X - Collection (2021)")
        artwork_dir = os.path.join(album_dir, "Artwork")
        os.makedirs(artwork_dir)
        alac_p = os.path.join(album_dir, "1-01. [Hi-Res] Song One [ALAC].m4a")
        with open(alac_p, "wb") as fh:
            fh.write(b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00M4A isom" + b"stsd" + b"\x00" * 12 + b"alac" + b"\x00" * 32)
        aac_p = os.path.join(album_dir, "02 - Song Two.m4a")
        with open(aac_p, "wb") as fh:
            fh.write(b"\x00\x00\x00\x20ftypM4A " + b"mp4a" + b"\x00" * 32)
        dsf_p = os.path.join(album_dir, "03 - DSD.dsf")
        with open(dsf_p, "wb") as fh:
            dsf_hdr = b"DSD " + (28).to_bytes(8, "little") + (4096).to_bytes(8, "little") + (0).to_bytes(8, "little")
            fmt_chk = (
                b"fmt " + (52).to_bytes(8, "little") + (1).to_bytes(4, "little") + (0).to_bytes(4, "little")
                + (2).to_bytes(4, "little") + (2).to_bytes(4, "little") + (2822400).to_bytes(4, "little")
                + (1).to_bytes(4, "little") + (2822400 * 10).to_bytes(8, "little") + (4096).to_bytes(4, "little") + (0).to_bytes(4, "little")
            )
            fh.write(dsf_hdr + fmt_chk)
        corrupt_p = os.path.join(album_dir, "04 - Broken.flac")
        with open(corrupt_p, "wb") as fh:
            pass
        cue_p = os.path.join(album_dir, "CDImage.cue")
        with open(cue_p, "w", encoding="utf-8") as fh:
            fh.write("FILE \"CDImage.flac\" WAVE\n")
        with open(os.path.join(artwork_dir, "FrontCover.jpg"), "wb") as fh:
            fh.write(b"\xff\xd8\xff\xe0FRONT")

        client = server.MPDClient(music_root=self.root)
        t_alac = client.norm_track({"file": "Artist X - Collection (2021)/1-01. [Hi-Res] Song One [ALAC].m4a", "Format": "96000:24:2"})
        self.assertEqual(t_alac["format"]["codec"], "ALAC")
        self.assertEqual(t_alac["format"]["tier"], "HI-RES")
        self.assertEqual(t_alac["disc_num"], 1)
        self.assertEqual(t_alac["track_num"], 1)
        self.assertEqual(t_alac["year"], 2021)
        self.assertEqual(t_alac["title"], "Song One [ALAC]")

        t_aac = client.norm_track({"file": "Artist X - Collection (2021)/02 - Song Two.m4a", "Format": "44100:16:2"})
        self.assertEqual(t_aac["format"]["codec"], "AAC")
        self.assertEqual(t_aac["format"]["tier"], "LOSSY")

        t_dsf = client.norm_track({"file": "Artist X - Collection (2021)/03 - DSD.dsf"})
        self.assertEqual(t_dsf["format"]["tier"], "DSD")
        self.assertEqual(t_dsf["format"]["badge"], "DSD64")
        self.assertEqual(t_dsf["duration"], 10.0)

        t_corrupt = client.norm_track({"file": "Artist X - Collection (2021)/04 - Broken.flac"})
        self.assertTrue(t_corrupt["corrupt"])

        self.assertIsNotNone(server.safe_mpd_uri(self.root, "Artist X - Collection (2021)/CDImage.cue/track0001"))
        self.assertIsNone(server.safe_mpd_uri(self.root, "../secret/CDImage.cue/track0001"))
        self.assertEqual(
            server.find_local_cover(self.root, "Artist X - Collection (2021)"),
            os.path.realpath(os.path.join(artwork_dir, "FrontCover.jpg")),
        )

        # Multi-tag Artist join
        grouped = client.group_items([("file", "a.flac"), ("Artist", "Diva A"), ("Artist", "Tenor B")], {"file"})
        self.assertEqual(grouped[0]["Artist"], "Diva A, Tenor B")

    def test_streaming_hub_radios_and_ytm_validation(self):
        hub = streaming_hub.StreamingHub(os.path.join(self.tmp, "hub"))
        st = hub.accounts_status()
        self.assertGreaterEqual(st["radio_count"], 4)
        self.assertFalse(st["tidal"]["connected"])
        self.assertFalse(st["ytmusic"]["connected"])

        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"),
            "127.0.0.1", 6600, "AUTO", session_secret_file=os.path.join(self.tmp, "hub", "session.secret")
        )
        res = app._resolve_stream_item({"provider": "radio", "id": "rp-main"})
        self.assertEqual(res["stream_url"], "https://stream.radioparadise.com/flac")
        self.assertEqual(res["ext"], ".flac")

        with self.assertRaises(ValueError):
            app._resolve_stream_item({"provider": "ytmusic", "id": "bad id; rm -rf"})
        if streaming_hub.ytmusicapi is not None:
            with self.assertRaises(ValueError):
                hub.save_ytm_headers("invalid short header")

    def test_hybrid_filesystem_deep_browse_and_switch_folder_playback(self):
        # Create a 5-level deep folder structure that MPD DB hasn't indexed yet
        deep_dir = os.path.join(self.root, "DRIVE_A", "Genre", "Artist", "Album (2022)", "CD2")
        os.makedirs(deep_dir)
        f1 = os.path.join(deep_dir, "01 - Deep Song.flac")
        f2 = os.path.join(deep_dir, "02 - Next Song.flac")
        with open(f1, "wb") as fh:
            fh.write(b"fLaCmock1")
        with open(f2, "wb") as fh:
            fh.write(b"fLaCmock2")

        client = server.MPDClient(music_root=self.root)
        # Simulate MPD raising "No such directory" while DB scan is incomplete
        client.command_kv = lambda _cmd: (_ for _ in ()).throw(RuntimeError("ACK [50@0] {lsinfo} No such directory"))

        root_res = client.list_folder("")
        names = [f["name"] for f in root_res["folders"]]
        self.assertIn("DRIVE_A", names)

        rec_res = client.list_folder("DRIVE_A", recursive=True)
        self.assertEqual(len(rec_res["tracks"]), 2)
        self.assertEqual(rec_res["tracks"][0]["title"], "Deep Song")

        rec_uris = client.list_recursive_uris("DRIVE_A")
        self.assertEqual(len(rec_uris), 2)
        self.assertTrue(rec_uris[0].endswith("01 - Deep Song.flac"))

        # Test file:// and raw /var/lib/mpd/direct normalization (as returned by MPD currentsong)
        norm = client._normalize_uri(f"file://{os.path.realpath(f1)}")
        self.assertEqual(norm, "DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")
        norm_direct = client._normalize_uri("file:///var/lib/mpd/direct/DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")
        self.assertEqual(norm_direct, "DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")
        norm_raw_direct = client._normalize_uri("/var/lib/mpd/direct/DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")
        self.assertEqual(norm_raw_direct, "DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")

        # Simulate play_folder switching playback cleanly with file:// fallback when MPD hasn't indexed relative URI
        app = server.RelaxApp(self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO")
        sent_cmds = []

        def fake_kv(cmd):
            sent_cmds.append(cmd)
            if cmd.startswith('add "DRIVE_A'):
                raise RuntimeError("ACK [50@0] {add} No such song")
            if cmd == "status":
                return [("state", "play"), ("song", "0")]
            if cmd == "currentsong":
                return [("file", f"file://{os.path.realpath(f1)}")]
            if cmd == "stats":
                return []
            if cmd == "outputs":
                return []
            return []

        def fake_list(cmds):
            for c in cmds:
                if c.startswith('add "DRIVE_A'):
                    raise RuntimeError("ACK [50@0] {add} No such song")
            sent_cmds.extend(cmds)

        app.mpd.command_kv = fake_kv
        app.mpd.command_list = fake_list

        res = app.handle_transport({"action": "play_folder", "path": "DRIVE_A"})
        self.assertTrue(res["ok"])
        self.assertIn("clear", sent_cmds)
        self.assertIn("play 0", sent_cmds)
        self.assertTrue(any(c.startswith('add "file://') for c in sent_cmds))
        self.assertEqual(res["status"]["current"]["uri"], "DRIVE_A/Genre/Artist/Album (2022)/CD2/01 - Deep Song.flac")

    def test_v37_cover_isolation_stream_meta_persistence_and_artist_context(self):
        # 1. Track inside a folder must NOT steal an unrelated parent directory cover image
        parent_img = os.path.join(self.root, "Theo Artist", "wrong_parent.jpg")
        sub_track = os.path.join(self.root, "Theo Artist", "Singer A", "01 - Track A.flac")
        os.makedirs(os.path.dirname(sub_track), exist_ok=True)
        with open(parent_img, "wb") as fh:
            fh.write(b"PARENTIMG")
        with open(sub_track, "wb") as fh:
            fh.write(b"fLaC" + b"\x00" * 40)
        self.assertIsNone(server.find_local_cover(self.root, "Theo Artist/Singer A/01 - Track A.flac"))

        # Disc subfolder CD1 IS allowed to check parent album folder cover
        alb_img = os.path.join(self.root, "ArtistAlbum", "front.jpg")
        cd_track = os.path.join(self.root, "ArtistAlbum", "CD1", "01 - Intro.flac")
        os.makedirs(os.path.dirname(cd_track), exist_ok=True)
        with open(alb_img, "wb") as fh:
            fh.write(b"ALBUMIMG")
        with open(cd_track, "wb") as fh:
            fh.write(b"fLaC" + b"\x00" * 40)
        self.assertEqual(
            os.path.realpath(server.find_local_cover(self.root, "ArtistAlbum/CD1/01 - Intro.flac")),
            os.path.realpath(alb_img),
        )

        # 2. Persistent _stream_meta prevents hex URL filenames in Queue & survives restart
        sdir = os.path.join(self.tmp, "state_v37")
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            session_secret_file=os.path.join(sdir, "session.secret"),
        )
        raw_url = "https://amz-pr-fa.audio.tidal.com/c9a70a79e7df0393abcdef123456.mp4?token=abc"
        proxy = app._record_stream_meta({
            "stream_url": raw_url,
            "title": "Bésame Mucho",
            "artist": "Andrea Bocelli",
            "album": "Amore",
            "duration": 241,
            "cover_url": "https://resources.tidal.com/images/test/640x640.jpg",
            "source": "TIDAL (24-bit/96.0kHz)",
            "is_hires": True,
        })
        self.assertTrue(proxy.startswith("/relax-api/stream-proxy?k="))

        app_restarted = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            session_secret_file=os.path.join(sdir, "session.secret"),
        )
        enriched = app_restarted.enrich_track({"uri": raw_url, "title": "c9a70a79e7df0393abcdef123456", "artist": "amz-pr-fa.audio.tidal.com", "album": "amz-pr-fa.audio.tidal.com", "duration": 0})
        self.assertEqual(enriched["title"], "Bésame Mucho")
        self.assertEqual(enriched["artist"], "Andrea Bocelli")
        self.assertEqual(enriched["album"], "Amore")
        self.assertEqual(enriched["cover_url"], "https://resources.tidal.com/images/test/640x640.jpg")
        self.assertEqual(enriched["duration"], 241.0)
        nt_stream = app_restarted.mpd.norm_track({"file": raw_url})
        self.assertEqual(nt_stream["album"], "")

        # 3. Context label & play_artist queue wiring
        sent_cmds = []
        app.mpd.find_artist_details = lambda _name: {"artist": "Bằng Kiều", "albums": [], "tracks": [{"uri": "ArtistAlbum/CD1/01 - Intro.flac"}]}
        app.mpd.command_kv = lambda cmd: (sent_cmds.append(cmd), [("state", "play")] if cmd == "status" else [])[1]
        app.mpd.command_list = lambda cmds: sent_cmds.extend(cmds)
        res = app.handle_transport({"action": "play_artist", "artist": "Bằng Kiều"})
        self.assertTrue(res["ok"])
        self.assertEqual(app._queue_context, "Nghệ sĩ: Bằng Kiều")

    def test_v39_dap_sqlite_indexer_incremental_delta_and_queries(self):
        from library_indexer import LibraryIndexer
        sdir = os.path.join(self.tmp, "idx_state_v39")
        drv_dir = os.path.join(self.root, "DAP_USB", "Artist X", "Album One (2024)")
        os.makedirs(drv_dir, exist_ok=True)
        t1 = os.path.join(drv_dir, "01 - Track One.flac")
        t2 = os.path.join(drv_dir, "02 - Track Two [24-96].flac")
        t_zero = os.path.join(drv_dir, "03 - Broken.flac")
        with open(t1, "wb") as fh:
            fh.write(b"fLaC" + b"\x00" * 64)
        with open(t2, "wb") as fh:
            fh.write(b"fLaC" + b"\x00" * 64)
        with open(t_zero, "wb") as fh:
            fh.write(b"")

        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            session_secret_file=os.path.join(sdir, "session.secret"),
            auto_index=False,
        )
        self.assertIsNotNone(app.indexer)
        p1 = app.indexer.scan_sync("initial")
        self.assertEqual(p1["phase"], "complete")
        self.assertEqual(p1["percent"], 100)
        initial_total = p1["total_files"]
        self.assertGreaterEqual(initial_total, 3)
        self.assertEqual(p1["parsed_now"], initial_total)
        self.assertEqual(p1["cached_hits"], 0)
        self.assertEqual(p1["indexed_total"], initial_total)

        # Simulate unplug + replug with 1 added file and 1 removed file -> unchanged tracks must hit UUID cache
        os.remove(t_zero)
        t3 = os.path.join(drv_dir, "04 - Added Track.wav")
        with open(t3, "wb") as fh:
            fh.write(b"RIFF" + b"\x00" * 40)

        p2 = app.indexer.scan_sync("replug")
        self.assertEqual(p2["phase"], "complete")
        self.assertEqual(p2["total_files"], initial_total)
        self.assertEqual(p2["cached_hits"], initial_total - 1)
        self.assertEqual(p2["parsed_now"], 1)
        self.assertEqual(p2["indexed_total"], initial_total)

        # Verify SQLite queries serve albums, artists, search, and cached track maps directly
        stats = app.indexer.summary_stats()
        self.assertEqual(stats["songs"], initial_total)
        albs = app.indexer.list_albums(query="Album One")
        self.assertEqual(albs["total"], 1)
        self.assertEqual(albs["items"][0]["album"], "Album One (2024)")
        s_res = app.indexer.search("Added Track")
        self.assertEqual(len(s_res), 1)
        self.assertEqual(s_res[0]["title"], "Added Track")

        app.mpd.command_kv = lambda _cmd: (_ for _ in ()).throw(ConnectionError("MPD busy"))
        fb_albums = app.mpd.list_albums(query="Album One")
        self.assertEqual(fb_albums["total"], 1)
        fb_art = app.mpd.find_artist_details("Album One (2024)")
        self.assertIsInstance(fb_art, dict)

    def test_static_js_has_no_innerhtml_and_dom_ids_exist(self):
        import re
        static_dir = os.path.join(BASE_DIR, "app", "static")
        with open(os.path.join(static_dir, "app.js"), "r", encoding="utf-8") as fh:
            js = fh.read()
        with open(os.path.join(static_dir, "index.html"), "r", encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("innerHTML", js)
        self.assertNotIn("outerHTML", js)
        self.assertNotIn("document.write", js)
        html_ids = set(re.findall(r'id="([^"]+)"', html))
        js_ids = set(re.findall(r'\$\("([^"]+)"\)', js))
        self.assertEqual(sorted(js_ids - html_ids), [])
        # Listener-safe defaults: Thiết bị này starts active; DAC button stays admin-only
        self.assertIn('class="zone-btn active" id="zone-local-btn"', html)
        self.assertIn('class="zone-btn admin-only" id="zone-dac-btn"', html)
        self.assertIn('zone: "local"', js)

    def test_validate_stream_url_dns_ssrf_and_offline_gaierror(self):
        for bad_ip in (
            "127.0.0.1",
            "10.0.0.5",
            "172.16.0.12",
            "192.168.1.50",
            "169.254.169.254",
            "224.0.0.1",
            "240.0.0.1",
            "::1",
            "fe80::1",
            "::ffff:127.0.0.1",
        ):
            addr_info = [(socket.AF_INET6 if ":" in bad_ip else socket.AF_INET, socket.SOCK_STREAM, 6, "", (bad_ip, 443))]
            with mock.patch.object(server.socket, "getaddrinfo", return_value=addr_info):
                with self.assertRaises(ValueError, msg=f"Expected rejection for DNS IP {bad_ip}"):
                    server.validate_stream_url("https://rebind.example.com/stream.flac")

        with mock.patch.object(server.socket, "getaddrinfo", side_effect=socket.gaierror("offline")):
            self.assertEqual(
                server.validate_stream_url("https://offline.example.com/stream.flac"),
                "https://offline.example.com/stream.flac",
            )

        public_info = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with mock.patch.object(server.socket, "getaddrinfo", return_value=public_info):
            self.assertEqual(
                server.validate_stream_url("https://cdn.example.com/track.flac"),
                "https://cdn.example.com/track.flac",
            )

    def test_stream_proxy_redirect_validation_and_nosniff(self):
        import http.client
        public_dns = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

        class _FakeResp:
            def __init__(self, status=200, headers=None, body=b"FLACBYTES"):
                self.status = status
                self.code = status
                self.msg = "OK" if status == 200 else "Found"
                msg = http.client.HTTPMessage()
                for k, v in (headers or {"Content-Type": "audio/flac"}).items():
                    msg[k] = v
                self.headers = msg
                self._bio = io.BytesIO(body)

            def info(self):
                return self.headers

            def read(self, n=-1):
                return self._bio.read(n)

            def close(self):
                self._bio.close()

            def __enter__(self):
                return self

            def __exit__(self, *args):
                self.close()

        class _MockHTTPHandler(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
            def __init__(self, responder):
                super().__init__()
                self._responder = responder

            def http_open(self, req):
                return self._responder(req)

            def https_open(self, req):
                return self._responder(req)

        # 1. Up to 3 redirects to valid public URLs succeeds; 4th redirect is rejected
        def _run_chain(total_hops):
            def _respond(req):
                idx = int(req.full_url.rsplit("/", 1)[-1]) if req.full_url.rsplit("/", 1)[-1].isdigit() else 0
                if idx < total_hops:
                    return _FakeResp(302, {"Location": f"https://cdn.example.com/{idx + 1}"}, b"")
                return _FakeResp(200, {"Content-Type": "audio/flac"}, b"AUDIO_OK")

            handler = _MockHTTPHandler(_respond)
            opener = urllib.request.build_opener(handler, server._SafeStreamRedirectHandler())
            with mock.patch.object(server.socket, "getaddrinfo", return_value=public_dns):
                with mock.patch.object(server.urllib.request, "build_opener", return_value=opener):
                    return server.open_validated_stream_url("https://cdn.example.com/0")

        with _run_chain(3) as r3:
            self.assertEqual(r3.read(), b"AUDIO_OK")
        with self.assertRaises(ValueError):
            _run_chain(4)

        # 2. Redirect to private/loopback IP is blocked before fetching target
        def _redirect_private(req):
            return _FakeResp(302, {"Location": "http://127.0.0.1:8080/secret"}, b"")

        with mock.patch.object(server.socket, "getaddrinfo", return_value=public_dns):
            opener_priv = urllib.request.build_opener(
                _MockHTTPHandler(_redirect_private), server._SafeStreamRedirectHandler()
            )
            with mock.patch.object(server.urllib.request, "build_opener", return_value=opener_priv):
                with self.assertRaises(ValueError):
                    server.open_validated_stream_url("https://cdn.example.com/start")

        # 3. End-to-end /relax-api/stream-proxy HTTP header & redirect-block verification
        sdir = os.path.join(self.tmp, "proxy_state")
        app = server.RelaxApp(
            self.root,
            os.path.join(BASE_DIR, "app", "static"),
            "127.0.0.1",
            6600,
            "AUTO",
            session_secret_file=os.path.join(sdir, "session.secret"),
        )
        proxy_path = app._record_stream_meta({
            "stream_url": "https://cdn.example.com/audio.flac",
            "title": "Test",
            "artist": "Artist",
        })
        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with mock.patch.object(server, "open_validated_stream_url", return_value=_FakeResp(200, {"Content-Type": "audio/flac"}, b"STREAM123")):
                with urllib.request.urlopen(base + proxy_path, timeout=5.0) as res:
                    self.assertEqual(res.status, 200)
                    self.assertEqual(res.headers.get("X-Content-Type-Options"), "nosniff")
                    self.assertEqual(res.headers.get("Cache-Control"), "no-store")
                    self.assertEqual(res.read(), b"STREAM123")

            # Private redirect blocked cleanly with HTTP 403
            orig_gai = socket.getaddrinfo

            def _selective_gai(host, port, *args, **kwargs):
                if host == "127.0.0.1":
                    return orig_gai(host, port, *args, **kwargs)
                return public_dns

            with mock.patch.object(server.socket, "getaddrinfo", side_effect=_selective_gai):
                opener_priv2 = urllib.request.build_opener(
                    _MockHTTPHandler(_redirect_private), server._SafeStreamRedirectHandler()
                )
                with mock.patch.object(server.urllib.request, "build_opener", return_value=opener_priv2):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(base + proxy_path, timeout=5.0)
                    self.assertEqual(ctx.exception.code, 403)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_tidal_session_timeout_and_playlist_limit(self):
        recorded_timeouts = []

        class _FakeReqSession:
            def request(self, method, url, *args, **kwargs):
                recorded_timeouts.append((method, url, kwargs.get("timeout")))
                return {"ok": True}

        class _FakeUser:
            def __init__(self, playlists_fn):
                self.id = 42
                self.username = "auditor"
                self._playlists_fn = playlists_fn

            def playlists(self):
                return self._playlists_fn()

        class _FakeSession:
            def __init__(self, config=None):
                self.config = config
                self.request_session = _FakeReqSession()
                self.token_type = "Bearer"
                self.access_token = "tok"
                self.refresh_token = "ref"
                self.expiry_time = None
                self.is_pkce = True
                self.country_code = "VN"
                self.user = _FakeUser(lambda: [types.SimpleNamespace(id=f"p{i}", name=f"PL {i}", num_tracks=i) for i in range(40)])

            def load_oauth_session(self, *args, **kwargs):
                return True

            def check_login(self):
                return True

            def login_oauth(self):
                link = types.SimpleNamespace(verification_uri="https://link.tidal.com/ABC", user_code="ABC", expires_in=300)
                fut = types.SimpleNamespace(result=lambda timeout=None: True)
                return link, fut

        fake_tidalapi = types.SimpleNamespace(
            Config=lambda quality=None: types.SimpleNamespace(quality=quality),
            Quality=types.SimpleNamespace(hi_res_lossless="HI_RES_LOSSLESS"),
            Session=_FakeSession,
        )

        sdir = os.path.join(self.tmp, "tidal_hub")
        os.makedirs(sdir, exist_ok=True)
        with open(os.path.join(sdir, "tidal-session.json"), "w", encoding="utf-8") as fh:
            json.dump({"token_type": "Bearer", "access_token": "tok", "refresh_token": "ref", "is_pkce": True}, fh)

        with mock.patch.object(streaming_hub, "tidalapi", fake_tidalapi):
            hub = streaming_hub.StreamingHub(sdir)
            sess = hub._ensure_tidal()
            self.assertIsNotNone(sess)
            sess.request_session.request("GET", "https://api.tidal.com/v1/test")
            sess.request_session.request("POST", "https://api.tidal.com/v1/explicit", timeout=2.5)
            self.assertEqual(recorded_timeouts[0], ("GET", "https://api.tidal.com/v1/test", streaming_hub.TIDAL_HTTP_TIMEOUT_SEC))
            self.assertEqual(recorded_timeouts[1], ("POST", "https://api.tidal.com/v1/explicit", 2.5))

            # Playlist fetch caps cleanly at 25
            res_pls = hub.tidal_library(section="playlists")
            self.assertEqual(len(res_pls["playlists"]), 25)

            # Slow playlist fetch raises TimeoutError cleanly without hanging
            sess.user._playlists_fn = lambda: time.sleep(1.5) or []
            t0 = time.monotonic()
            with self.assertRaises(TimeoutError):
                hub.tidal_library(section="playlists", timeout_sec=0.12)
            self.assertLess(time.monotonic() - t0, 0.8)

            # start_tidal_oauth also configures timeout on pending session
            oauth_res = hub.start_tidal_oauth()
            self.assertEqual(oauth_res["user_code"], "ABC")
            pending_sess = hub._tidal_pending["session"]
            pending_sess.request_session.request("GET", "https://auth.tidal.com/v1/oauth2/token")
            self.assertEqual(recorded_timeouts[-1][2], streaming_hub.TIDAL_HTTP_TIMEOUT_SEC)

    def test_v316_cue_and_sacd_iso_container_expansion_and_playback(self):
        import struct
        import container_parser

        # 1. Single-image CUE sheet with UTF-8 BOM + multi-track split must hide giant blob
        cue_dir = os.path.join(self.root, "Yao Si Ting Vol 3")
        os.makedirs(cue_dir, exist_ok=True)
        blob_flac = os.path.join(cue_dir, "AlbumImage.flac")
        with open(blob_flac, "wb") as fh:
            # Minimal FLAC STREAMINFO: 44100 Hz, 2ch, 16-bit, 13230000 total samples = 300s (5:00)
            streaminfo = bytearray(34)
            sr, ch_m1, bps_m1, total_samples = 44100, 1, 15, 13230000
            packed = (sr << 44) | (ch_m1 << 41) | (bps_m1 << 36) | total_samples
            streaminfo[10:18] = packed.to_bytes(8, "big")
            fh.write(b"fLaC\x80\x00\x00\x22" + bytes(streaminfo))

        cue_text = (
            '\ufeffREM GENRE C-Pop\n'
            'REM DATE 2008\n'
            'PERFORMER "Yao Si Ting"\n'
            'TITLE "Toward To Sing III"\n'
            'FILE "AlbumImage.flac" WAVE\n'
            '  TRACK 01 AUDIO\n'
            '    TITLE "Song One"\n'
            '    INDEX 01 00:00:00\n'
            '  TRACK 02 AUDIO\n'
            '    TITLE "Song Two"\n'
            '    PERFORMER "Yao Si Ting & A Mu"\n'
            '    INDEX 00 01:38:00\n'
            '    INDEX 01 01:40:00\n'
            '  TRACK 03 AUDIO\n'
            '    TITLE "Song Three"\n'
            '    INDEX 01 03:20:00\n'
        )
        with open(os.path.join(cue_dir, "AlbumImage.cue"), "wb") as fh:
            fh.write(cue_text.encode("utf-8"))

        # Multi-file CUE must NOT duplicate standalone tracks
        multi_dir = os.path.join(self.root, "MultiFileAlbum")
        os.makedirs(multi_dir, exist_ok=True)
        for nm in ("01.flac", "02.flac"):
            with open(os.path.join(multi_dir, nm), "wb") as fh:
                fh.write(b"fLaC" + b"\x00" * 40)
        with open(os.path.join(multi_dir, "Album.cue"), "w", encoding="utf-8") as fh:
            fh.write('FILE "01.flac" WAVE\n  TRACK 01 AUDIO\n    TITLE "One"\n    INDEX 01 00:00:00\nFILE "02.flac" WAVE\n  TRACK 02 AUDIO\n    TITLE "Two"\n    INDEX 01 00:00:00\n')

        client = server.MPDClient(music_root=self.root)
        # Simulate MPD reporting .cue as fake "directory:" entry and failing lsinfo tracks
        def fake_kv(cmd):
            if cmd.startswith("lsinfo"):
                return [("directory", "Yao Si Ting Vol 3/AlbumImage.cue")]
            return []
        client.command_kv = fake_kv

        res = client.list_folder("Yao Si Ting Vol 3")
        self.assertEqual(res["folders"], [])  # Fake .cue tile removed!
        titles = [t["title"] for t in res["tracks"]]
        self.assertEqual(titles, ["Song One", "Song Two", "Song Three"])
        self.assertAlmostEqual(res["tracks"][0]["duration"], 98.0, places=1)
        self.assertAlmostEqual(res["tracks"][1]["duration"], 100.0, places=1)
        self.assertAlmostEqual(res["tracks"][2]["duration"], 100.0, places=1)
        self.assertNotIn("Yao Si Ting Vol 3/AlbumImage.flac", [t["uri"] for t in res["tracks"]])

        # Multi-file CUE preserves the 2 normal FLACs without duplicates
        res_multi = client.list_folder("MultiFileAlbum")
        self.assertEqual(len(res_multi["tracks"]), 2)

        # Playback fallback for .cue/track0002 uses addid + rangeid when MPD rejects direct CUE URI
        sdir = os.path.join(self.tmp, "cue_state")
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            session_secret_file=os.path.join(sdir, "session.secret"), auto_index=False,
        )
        sent = []
        def mock_ok(cmd):
            sent.append(cmd)
            if cmd.startswith('add "Yao Si Ting Vol 3/AlbumImage.cue/track0002"'):
                raise RuntimeError("No such song")
        def mock_kv(cmd):
            sent.append(cmd)
            if cmd.startswith("addid "):
                return [("Id", "77")]
            if cmd == "status":
                return [("state", "play")]
            return []
        app.mpd.command_ok = mock_ok
        app.mpd.command_kv = mock_kv
        app._mpd_add_single("Yao Si Ting Vol 3/AlbumImage.cue/track0002")
        self.assertIn("rangeid 77 100.000:200.000", sent)

        # 2. ScarletBook SACD ISO header parsing + Plain DSD DSF conversion
        iso_dir = os.path.join(self.root, "SACD Test")
        os.makedirs(iso_dir, exist_ok=True)
        iso_path = os.path.join(iso_dir, "BestOfSACD.iso")
        sec = 2048
        buf = bytearray(520 * sec)
        mtoc = bytearray(sec)
        mtoc[0:8] = b"SACDMTOC"
        struct.pack_into(">I", mtoc, 64, 512)   # 2CH area LSN = 512
        struct.pack_into(">H", mtoc, 118, 2005) # Year 2005
        mtoc[122] = 8                           # UTF-8
        buf[510 * sec:511 * sec] = mtoc

        mtext = bytearray(sec)
        mtext[0:8] = b"SACDText"
        struct.pack_into(">HH", mtext, 16, 64, 96)
        mtext[64:64 + 13] = b"SACD Album X\x00"
        mtext[96:96 + 11] = b"Master Duo\x00"
        buf[511 * sec:512 * sec] = mtext

        area = bytearray(sec)
        area[0:8] = b"SACDTwoC"
        area[15] = 2                            # 2 tracks
        struct.pack_into(">I", area, 36, 2822400)
        area[40] = 2                            # Plain DSD uncompressed
        area[41] = 2                            # 2 channels
        struct.pack_into(">HHH", area, 74, 1, 2, 3)  # trl1=+1, trl2=+2, tt=+3
        buf[512 * sec:513 * sec] = area

        trl1 = bytearray(sec)
        trl1[0:8] = b"SACDTRL1"
        struct.pack_into(">II", trl1, 8, 516, 518)
        struct.pack_into(">II", trl1, 8 + 8, 2, 2)
        buf[513 * sec:514 * sec] = trl1

        trl2 = bytearray(sec)
        trl2[0:8] = b"SACDTRL2"
        trl2[8 + 8:8 + 12] = bytes([3, 15, 0, 0])   # 3:15
        trl2[8 + 12:8 + 16] = bytes([4, 20, 0, 0])  # 4:20
        buf[514 * sec:515 * sec] = trl2

        tt = bytearray(sec)
        tt[0:7] = b"SACD_TT"
        struct.pack_into(">HH", tt, 8, 32, 64)
        tt[32 + 4:32 + 16] = b"SACD Track A\x00"
        tt[64 + 4:64 + 16] = b"SACD Track B\x00"
        buf[515 * sec:516 * sec] = tt

        with open(iso_path, "wb") as fh:
            fh.write(buf)

        iso_tracks = container_parser.parse_sacd_iso(self.root, "SACD Test/BestOfSACD.iso")
        self.assertEqual(len(iso_tracks), 2)
        self.assertEqual(iso_tracks[0]["title"], "SACD Track A")
        self.assertEqual(iso_tracks[1]["title"], "SACD Track B")
        self.assertEqual(iso_tracks[0]["album"], "SACD Album X")
        self.assertAlmostEqual(iso_tracks[0]["duration"], 195.0, places=1)
        self.assertFalse(iso_tracks[0]["iso_dst"])

        # DSF stream synthesizer outputs valid DSD + fmt header
        tot_sz, gen = container_parser.iter_sacd_plain_dsf_stream(iso_path, 516, 4, 2, 2822400)
        dsf_bytes = b"".join(gen)
        self.assertEqual(len(dsf_bytes), tot_sz)
        self.assertEqual(dsf_bytes[:4], b"DSD ")
        self.assertIn(b"fmt ", dsf_bytes[:96])

    def test_v321_rbac_admin_vs_listener_enforcement_and_users(self):
        import urllib.request
        import urllib.error
        import threading

        sdir = os.path.join(self.tmp, "rbac_state")
        os.makedirs(sdir, exist_ok=True)
        users_path = os.path.join(sdir, "users.json")
        with open(users_path, "w", encoding="utf-8") as fh:
            json.dump({
                "admin01": {"is_admin": True, "hash": server.hash_local_password("adminpass1")},
                "guest01": {"is_admin": False, "hash": server.hash_local_password("guestpass1")},
            }, fh)

        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            require_auth=True, session_secret_file=os.path.join(sdir, "session.secret"),
            users_file=users_path, auto_index=False,
        )
        # Ensure verify_local_user_login honors roles cleanly
        u_adm = server.verify_local_user_login(users_path, "admin01", "adminpass1")
        self.assertTrue(u_adm["is_admin"])
        u_lst = server.verify_local_user_login(users_path, "guest01", "guestpass1")
        self.assertFalse(u_lst["is_admin"])

        # Start ephemeral local HTTP server to test real HTTP 403 / 200 enforcement
        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _req(path, cookie="", method="GET", body=None):
                hdrs = {"X-Lemina-Client": "relax-ui"}
                if cookie:
                    hdrs["Cookie"] = cookie
                data = None
                if body is not None:
                    data = json.dumps(body).encode("utf-8")
                    hdrs["Content-Type"] = "application/json"
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=hdrs, method=method)
                try:
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers.get("Set-Cookie", "")
                except urllib.error.HTTPError as he:
                    return he.code, json.loads(he.read().decode("utf-8")), ""

            st_l, _, sc_guest = _req("/relax-api/auth/login", method="POST", body={"username": "guest01", "password": "guestpass1"})
            self.assertEqual(st_l, 200)
            guest_cookie = sc_guest.split(";", 1)[0]

            # Listener CAN browse folders & status (sanitized), CANNOT access admin/DAC endpoints
            st_f, _, _ = _req("/relax-api/folders", cookie=guest_cookie)
            self.assertEqual(st_f, 200)
            st_s, s_body, _ = _req("/relax-api/status", cookie=guest_cookie)
            self.assertEqual(st_s, 200)
            self.assertEqual(s_body.get("role"), "listener")
            for forbidden_path, mth, pay in [
                ("/relax-api/audio-settings", "GET", None),
                ("/relax-api/admin/users", "GET", None),
                ("/relax-api/transport", "POST", {"action": "play"}),
                ("/relax-api/audio-settings", "POST", {"bit_perfect": False}),
                ("/relax-api/service-action", "POST", {"action": "eco_standby"}),
                ("/relax-api/admin/users", "POST", {"action": "upsert", "username": "x", "password": "1234"}),
            ]:
                code, _, _ = _req(forbidden_path, cookie=guest_cookie, method=mth, body=pay)
                self.assertEqual(code, 403, f"Expected 403 for listener on {mth} {forbidden_path}")

            # Admin admin01 CAN create and delete a listener user via HTTP API
            _, _, sc_adm = _req("/relax-api/auth/login", method="POST", body={"username": "admin01", "password": "adminpass1"})
            adm_cookie = sc_adm.split(";", 1)[0]
            c_up, d_up, _ = _req("/relax-api/admin/users", cookie=adm_cookie, method="POST", body={"action": "upsert", "username": "ban02", "password": "pass1234", "role": "listener"})
            self.assertEqual(c_up, 200)
            self.assertTrue(any(u["username"] == "ban02" and not u["is_admin"] for u in d_up["users"]))
            c_del_adm, _, _ = _req("/relax-api/admin/users", cookie=adm_cookie, method="POST", body={"action": "delete", "username": "admin01"})
            self.assertEqual(c_del_adm, 400)
            c_del, d_del, _ = _req("/relax-api/admin/users", cookie=adm_cookie, method="POST", body={"action": "delete", "username": "ban02"})
            self.assertEqual(c_del, 200)
            self.assertFalse(any(u["username"] == "ban02" for u in d_del["users"]))
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v322_presence_and_personal_vibe(self) -> None:
        import urllib.request
        import threading

        state_dir = os.path.join(self.tmp, "state-presence")
        os.makedirs(state_dir, exist_ok=True)
        users_path = os.path.join(state_dir, "users.json")
        with open(users_path, "w", encoding="utf-8") as fh:
            json.dump({
                "admin01": {"is_admin": True, "hash": server.hash_local_password("adminpass1")},
                "listener01": {"is_admin": False, "hash": server.hash_local_password("listenerpass1")},
                "listener02": {"is_admin": False, "hash": server.hash_local_password("listenerpass2")},
            }, fh)

        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            require_auth=True, session_secret_file=os.path.join(state_dir, "session.secret"),
            users_file=users_path, auto_index=False,
        )
        app.mpd.get_status = lambda: {"state": "stop", "stats": {"songs": 10}, "queue_length": 0}
        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _req(path, cookie="", method="GET", body=None):
                hdrs = {"X-Lemina-Client": "relax-ui"}
                if cookie:
                    hdrs["Cookie"] = cookie
                data = None
                if body is not None:
                    data = json.dumps(body).encode("utf-8")
                    hdrs["Content-Type"] = "application/json"
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=hdrs, method=method)
                with urllib.request.urlopen(req, timeout=3) as resp:
                    return resp.status, json.loads(resp.read().decode("utf-8")), resp.headers.get("Set-Cookie", "")

            _, _, sc_adm = _req("/relax-api/auth/login", method="POST", body={"username": "admin01", "password": "adminpass1"})
            adm_cookie = sc_adm.split(";", 1)[0]
            _, _, sc_u1 = _req("/relax-api/auth/login", method="POST", body={"username": "listener01", "password": "listenerpass1"})
            u1_cookie = sc_u1.split(";", 1)[0]

            # Listener updates personal Vibe & track presence, attempts dac spoof -> clamped to local
            c_p, d_p, _ = _req("/relax-api/presence", cookie=u1_cookie, method="POST", body={
                "vibe": "Jazz Audiophile",
                "zone": "dac",
                "track_title": "Bésame Mucho",
                "track_artist": "Andrea Bocelli",
                "playing": True,
            })
            self.assertEqual(c_p, 200)
            self.assertEqual(d_p["user_vibe"], "Jazz Audiophile")
            self.assertEqual(d_p["presence"]["zone"], "local")
            self.assertFalse(d_p["presence"]["role"] == "admin")

            # Reloading RelaxApp persists saved Vibe in user-prefs.json
            app2 = server.RelaxApp(
                self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
                require_auth=True, session_secret_file=os.path.join(state_dir, "session.secret"),
                users_file=users_path, auto_index=False,
            )
            self.assertEqual(app2.get_user_vibe("listener01"), "Jazz Audiophile")

            # Admin status poll sees both admin01 and listener01 online with Vibe & track
            c_st, d_st, _ = _req("/relax-api/status", cookie=adm_cookie)
            self.assertEqual(c_st, 200)
            online_map = {u["username"]: u for u in d_st.get("online_users", [])}
            self.assertIn("admin01", online_map)
            self.assertIn("listener01", online_map)
            self.assertEqual(online_map["listener01"]["vibe"], "Jazz Audiophile")
            self.assertEqual(online_map["listener01"]["track_title"], "Bésame Mucho")

            # Logout removes user from active online presence list immediately
            c_out, _, _ = _req("/relax-api/auth/logout", cookie=u1_cookie, method="POST", body={})
            self.assertEqual(c_out, 200)
            _, d_st2, _ = _req("/relax-api/status", cookie=adm_cookie)
            online_names = {u["username"] for u in d_st2.get("online_users", [])}
            self.assertNotIn("listener01", online_names)
            self.assertIn("admin01", online_names)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v324_http_range_suffix_and_pwa_manifest(self) -> None:
        import urllib.request
        import urllib.error
        import threading

        static_dir = os.path.join(BASE_DIR, "app", "static")
        with open(os.path.join(static_dir, "manifest.webmanifest"), "r", encoding="utf-8") as fh:
            manifest = json.load(fh)
        self.assertEqual(manifest["display"], "standalone")
        self.assertGreaterEqual(len(manifest["icons"]), 2)

        sample_file = os.path.join(self.root, "range_test.flac")
        payload = b"0123456789ABCDEF"
        with open(sample_file, "wb") as fh:
            fh.write(payload)

        app = server.RelaxApp(
            self.root, static_dir, "127.0.0.1", 6600, "AUTO",
            require_auth=False, auto_index=False,
        )
        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _fetch(range_hdr=None):
                hdrs = {"Range": range_hdr} if range_hdr else {}
                req = urllib.request.Request(f"http://127.0.0.1:{port}/relax-api/stream?uri=range_test.flac", headers=hdrs)
                try:
                    with urllib.request.urlopen(req, timeout=3) as resp:
                        return resp.status, resp.headers.get("Content-Range", ""), resp.read()
                except urllib.error.HTTPError as he:
                    return he.code, he.headers.get("Content-Range", ""), he.read()

            st1, cr1, b1 = _fetch("bytes=0-3")
            self.assertEqual(st1, 206)
            self.assertEqual(cr1, "bytes 0-3/16")
            self.assertEqual(b1, b"0123")

            st2, cr2, b2 = _fetch("bytes=-5")
            self.assertEqual(st2, 206)
            self.assertEqual(cr2, "bytes 11-15/16")
            self.assertEqual(b2, b"BCDEF")

            st3, cr3, b3 = _fetch("bytes=12-")
            self.assertEqual(st3, 206)
            self.assertEqual(cr3, "bytes 12-15/16")
            self.assertEqual(b3, b"CDEF")

            st4, cr4, _ = _fetch("bytes=999-")
            self.assertEqual(st4, 416)
            self.assertEqual(cr4, "bytes */16")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v325_vietnamese_accent_folded_and_nested_search(self) -> None:
        import urllib.request
        import urllib.parse
        import threading

        sub = os.path.join(self.root, "Nhạc Việt Nam", "Gia Định Audio", "Lối Cũ Ta Về")
        os.makedirs(sub, exist_ok=True)
        for fn in (
            "Bằng Kiều - Bước Chân Lẻ Loi.flac",
            "BẰNG KIỀU - Đêm Đông.flac",
            "Bang Kieu - Trai Tim Ben Le.flac",
        ):
            with open(os.path.join(sub, fn), "wb") as fh:
                fh.write(b"fLaC" + b"\x00" * 64)

        sdir = os.path.join(self.tmp, "search_state")
        os.makedirs(sdir, exist_ok=True)
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            require_auth=False, session_secret_file=os.path.join(sdir, "session.secret"),
            auto_index=False,
        )
        app.indexer.scan_sync("unit")

        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            def _search(q):
                req = urllib.request.Request(f"http://127.0.0.1:{port}/relax-api/search?q={urllib.parse.quote(q)}")
                with urllib.request.urlopen(req, timeout=3) as resp:
                    return json.loads(resp.read().decode("utf-8"))

            # Accented lowercase finds both accented (even uppercase) AND unaccented tracks + nested folder + artist
            r1 = _search("bằng kiều")
            self.assertEqual(len(r1["tracks"]), 3)
            self.assertTrue(any(f["name"] == "Gia Định Audio" for f in _search("gia dinh")["folders"]))
            self.assertTrue(any("Lối Cũ Ta Về" in f["name"] for f in _search("loi cu")["folders"]))

            # Unaccented query finds accented Vietnamese track title + artist
            r2 = _search("buoc chan")
            self.assertGreaterEqual(len(r2["tracks"]), 1)
            self.assertTrue(any("Bước Chân" in tr["title"] for tr in r2["tracks"]))

            # đ -> d normalization works cleanly both ways
            r3 = _search("dem dong")
            self.assertTrue(any("Đêm Đông" in tr["title"] for tr in r3["tracks"]))

            # Multi-token folder + song query
            r4 = _search("gia dinh loi le")
            self.assertGreaterEqual(len(r4["tracks"]), 1)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v326_albums_artists_include_cover_uri_and_artist_cover_lookup(self) -> None:
        import urllib.request
        import urllib.parse
        import threading

        alb_dir = os.path.join(self.root, "Yao Si Ting", "Miao Tan Hua Yu [WAV]")
        os.makedirs(alb_dir, exist_ok=True)
        # Tiny valid JPEG header bytes in Folder.jpg
        jpg_bytes = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"
        with open(os.path.join(alb_dir, "Folder.jpg"), "wb") as fh:
            fh.write(jpg_bytes)
        with open(os.path.join(alb_dir, "Album.wav"), "wb") as fh:
            fh.write(b"RIFF$\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x02\x00D\xac\x00\x00\x10\xb1\x02\x00\x04\x00\x10\x00data\x00\x00\x00\x00")
        with open(os.path.join(alb_dir, "Album.cue"), "w", encoding="utf-8") as fh:
            fh.write('PERFORMER "Yao Siting"\nTITLE "Miao Tan Hua Yu"\nFILE "Album.wav" WAVE\n  TRACK 01 AUDIO\n    TITLE "Track One"\n    INDEX 01 00:00:00\n  TRACK 02 AUDIO\n    TITLE "Track Two"\n    INDEX 01 03:00:00\n')

        sdir = os.path.join(self.tmp, "cov_state")
        os.makedirs(sdir, exist_ok=True)
        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            require_auth=False, session_secret_file=os.path.join(sdir, "session.secret"),
            auto_index=False,
        )
        app.indexer.scan_sync("unit")

        albs = app.indexer.list_albums(0, 10)
        self.assertGreaterEqual(albs["total"], 1)
        yao_alb = next((a for a in albs["items"] if "Miao Tan Hua Yu" in a["album"]), None)
        self.assertIsNotNone(yao_alb)
        self.assertTrue(yao_alb.get("cover_uri"))

        arts = app.indexer.list_artists(0, 10)
        yao_art = next((a for a in arts["items"] if "Yao Siting" in a["name"]), None)
        self.assertIsNotNone(yao_art)
        self.assertTrue(yao_art.get("cover_uri"))

        # Verify cover lookup works by CUE virtual URI, album, and artist name alone
        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            for qs in [
                f"uri={urllib.parse.quote(yao_art['cover_uri'])}",
                f"artist={urllib.parse.quote('Yao Siting')}",
            ]:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/relax-api/cover?{qs}", timeout=3) as resp:
                    self.assertEqual(resp.status, 200)
                    self.assertEqual(resp.read(), jpg_bytes)
        finally:
            srv.shutdown()
            srv.server_close()

    def test_v327_metadata_hub_strict_matching_cache_and_toggle(self) -> None:
        import urllib.request
        import urllib.error
        import threading
        import metadata_hub

        self.assertTrue(metadata_hub._artist_matches("Yao Siting (姚斯婷)", "Yao Siting"))
        self.assertTrue(metadata_hub._artist_matches("Bằng Kiều", "Bang Kieu"))
        self.assertFalse(metadata_hub._artist_matches("Yao Siting", "Bruce Springsteen"))
        self.assertFalse(metadata_hub._album_matches("Miao Tan Hua Yu", "Yao Siting", "Born In the U.S.A.", "Bruce Springsteen"))
        self.assertTrue(metadata_hub._album_matches("Lối Cũ Ta Về (2024)", "Bằng Kiều", "Loi Cu Ta Ve", "Bang Kieu"))

        self.assertTrue(metadata_hub.is_allowed_img_url("https://cdn-images.dzcdn.net/images/artist/abc/500x500.jpg"))
        self.assertFalse(metadata_hub.is_allowed_img_url("http://127.0.0.1/evil.jpg"))
        self.assertFalse(metadata_hub.is_allowed_img_url("https://evil.example.com/a.jpg"))

        sdir = os.path.join(self.tmp, "meta_state")
        os.makedirs(sdir, exist_ok=True)
        users_path = os.path.join(sdir, "users.json")
        with open(users_path, "w", encoding="utf-8") as fh:
            json.dump({
                "admin01": {"is_admin": True, "hash": server.hash_local_password("adminpass1")},
                "listener01": {"is_admin": False, "hash": server.hash_local_password("listener012026")},
            }, fh)

        app = server.RelaxApp(
            self.root, os.path.join(BASE_DIR, "app", "static"), "127.0.0.1", 6600, "AUTO",
            require_auth=True, session_secret_file=os.path.join(sdir, "session.secret"),
            users_file=users_path, auto_index=False,
        )
        fake_jpg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"

        def _fake_json(url, timeout=4.5):
            if "api.deezer.com/search/artist" in url:
                return {"data": [{"name": "Bang Kieu", "picture_xl": "https://cdn-images.dzcdn.net/images/artist/bk/500x500.jpg", "nb_fan": 50000}]}
            if "vi.wikipedia.org" in url:
                return {"type": "standard", "extract": "Bằng Kiều là nam ca sĩ nhạc nhẹ nổi tiếng người Việt Nam.", "thumbnail": {"source": "https://upload.wikimedia.org/bk.png"}, "content_urls": {"desktop": {"page": "https://vi.wikipedia.org/wiki/B%E1%BA%B1ng_Ki%E1%BB%81u"}}}
            if "musicbrainz.org/ws/2/artist" in url:
                return {"artists": [{"name": "Bằng Kiều", "id": "664080a3-58a3-4257-b557-53c6ec0aae88", "country": "VN", "type": "Person", "life-span": {"begin": "1989"}}]}
            return {}

        srv = server.FastThreadingHTTPServer(("127.0.0.1", 0), server.make_handler(app))
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            with mock.patch.object(metadata_hub, "_http_get_json", side_effect=_fake_json), \
                 mock.patch.object(metadata_hub, "_http_get_image", return_value=(fake_jpg, "image/jpeg")):
                info1 = app.meta_hub.get_artist_info("Bằng Kiều")
                self.assertTrue(info1["found"])
                self.assertEqual(info1["country"], "VN")
                self.assertIn("Deezer", info1["source"])
                self.assertTrue(info1["has_image"])

            # Cached offline retrieval works even without network mocks
            info2 = app.meta_hub.get_artist_info("Bằng Kiều")
            self.assertTrue(info2["cached"])
            img_res = app.meta_hub.get_artist_image("Bằng Kiều")
            self.assertEqual(img_res, (fake_jpg, "image/jpeg"))

            # HTTP RBAC + toggle check
            def _req(path, cookie="", method="GET", body=None):
                hdrs = {"X-Lemina-Client": "relax-ui"}
                if cookie:
                    hdrs["Cookie"] = cookie
                data = json.dumps(body).encode() if body is not None else None
                if data is not None:
                    hdrs["Content-Type"] = "application/json"
                req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=data, headers=hdrs, method=method)
                try:
                    with urllib.request.urlopen(req, timeout=3) as r:
                        return r.status, json.loads(r.read().decode()), r.headers.get("Set-Cookie", "")
                except urllib.error.HTTPError as he:
                    return he.code, json.loads(he.read().decode()), ""

            _, _, sc_l = _req("/relax-api/auth/login", method="POST", body={"username": "listener01", "password": "listener012026"})
            l_cookie = sc_l.split(";", 1)[0]
            _, _, sc_a = _req("/relax-api/auth/login", method="POST", body={"username": "admin01", "password": "adminpass1"})
            a_cookie = sc_a.split(";", 1)[0]

            c_forbid, _, _ = _req("/relax-api/metadata/settings", cookie=l_cookie, method="POST", body={"enabled": False})
            self.assertEqual(c_forbid, 403)
            c_ok, d_ok, _ = _req("/relax-api/metadata/settings", cookie=a_cookie, method="POST", body={"enabled": False})
            self.assertEqual(c_ok, 200)
            self.assertFalse(d_ok["enabled"])
            # Artist info endpoint still readable cleanly (returns cached or disabled flag)
            c_art, d_art, _ = _req("/relax-api/metadata/artist?name=Unknown%20Tester", cookie=l_cookie)
            self.assertEqual(c_art, 200)
            self.assertFalse(d_art["enabled"])

            # v3.28 Admin-only Turn Off (system_poweroff) guard
            c_po_l, _, _ = _req("/relax-api/service-action", cookie=l_cookie, method="POST", body={"unit": "mpd", "action": "system_poweroff", "confirm": True})
            self.assertEqual(c_po_l, 403)
            c_po_nc, _, _ = _req("/relax-api/service-action", cookie=a_cookie, method="POST", body={"unit": "mpd", "action": "system_poweroff"})
            self.assertEqual(c_po_nc, 400)
            c_po_ok, d_po_ok, _ = _req("/relax-api/service-action", cookie=a_cookie, method="POST", body={"unit": "mpd", "action": "system_poweroff", "confirm": True})
            self.assertEqual(c_po_ok, 200)
            self.assertEqual(d_po_ok.get("action"), "system_poweroff")
            req_file = os.path.join(sdir, "service-action.req")
            self.assertTrue(os.path.isfile(req_file))
            with open(req_file, "r", encoding="utf-8") as fh:
                self.assertEqual(json.load(fh).get("action"), "system_poweroff")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_cli_host_binding_requires_auth_for_lan(self):
        with mock.patch("sys.argv", ["server.py", "--host", "0.0.0.0"]):
            with self.assertRaises(SystemExit) as ctx:
                server.main()
            self.assertIn("BLOCKED", str(ctx.exception))

        with mock.patch("sys.argv", ["server.py", "--host", "0.0.0.0", "--require-auth"]), \
             mock.patch.object(server, "RelaxApp", return_value=mock.MagicMock()), \
             mock.patch.object(server, "make_handler", return_value=mock.MagicMock()), \
             mock.patch.object(server, "FastThreadingHTTPServer") as mock_srv:
            server.main()
            mock_srv.assert_called_once()
            self.assertEqual(mock_srv.call_args[0][0][0], "0.0.0.0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
