(() => {
  "use strict";

  const state = {
    authenticated: false,
    requireAuth: false,
    user: null,
    isAdmin: false,
    brandName: "",
    hasNavidrome: false,
    theme: localStorage.getItem("lemina_theme") || "light",
    zone: "local", // Default safely to local device until Admin role resolves ("dac" | "local")
    view: "home",
    libTab: "albums",
    folderPath: "",
    folderMode: localStorage.getItem("lemina_folder_mode") || "grid",
    folderSort: localStorage.getItem("lemina_folder_sort") || "track",
    folderFmt: "all",
    folderRecursive: false,
    folderTracks: [],
    currentSubfolders: [],
    rootFolders: [],
    albumOffset: 0,
    albumTotal: 0,
    artistOffset: 0,
    artistTotal: 0,
    libFilter: "",
    searchScope: "all",
    lastSearchData: null,
    lastStatus: null,
    statusSyncedAt: Date.now(),
    audioSettings: null,
    audioSettingsDirty: false,
    queueItems: [],
    queueContext: "",
    localTrack: null,
    localQueue: [],
    localIndex: -1,
    localContext: "",
    localRandom: false,
    localRepeat: false,
    seeking: false,
    drawerOpen: false,
    inspectorOpen: window.innerWidth > 1100,
    focusQueueOpen: false,
    streamTab: "search",
    streamProvider: "all",
    streamItems: [],
    streamContextLabel: "",
    tidalPollTimer: null,
    vibe: localStorage.getItem("lemina_vibe") || "",
    lastPresenceSig: "",
    metadataEnabled: true,
  };

  const UAPP_PRESETS = {
    bit_perfect_pure: {
      preset: "bit_perfect_pure",
      output_mode: "auto",
      bit_perfect: true,
      mqa_passthrough: true,
      dsd_mode: "dop",
      thesycon_dsd_workaround: false,
      max_sample_rate: 0,
      audio_buffer_size_kb: 32768,
      alsa_buffer_time_us: 500000,
      alsa_period_time_us: 50000,
      cpu_governor: "performance",
      usb_autosuspend_off: true,
      irq_isolation: true,
      bluetooth_off: true,
      gapless: true,
      crossfade_sec: 0,
      replaygain: "off",
    },
    ultra_low_jitter: {
      preset: "ultra_low_jitter",
      output_mode: "usb_only",
      bit_perfect: true,
      mqa_passthrough: true,
      dsd_mode: "native",
      thesycon_dsd_workaround: false,
      max_sample_rate: 0,
      audio_buffer_size_kb: 65536,
      alsa_buffer_time_us: 500000,
      alsa_period_time_us: 20000,
      cpu_governor: "performance",
      usb_autosuspend_off: true,
      irq_isolation: true,
      bluetooth_off: true,
      gapless: true,
      crossfade_sec: 0,
      replaygain: "off",
    },
    optical_safe: {
      preset: "optical_safe",
      output_mode: "optical_spdif",
      bit_perfect: true,
      mqa_passthrough: false,
      dsd_mode: "pcm",
      thesycon_dsd_workaround: false,
      max_sample_rate: 96000,
      audio_buffer_size_kb: 16384,
      alsa_buffer_time_us: 500000,
      alsa_period_time_us: 50000,
      cpu_governor: "performance",
      usb_autosuspend_off: true,
      irq_isolation: true,
      bluetooth_off: true,
      gapless: true,
      crossfade_sec: 0,
      replaygain: "off",
    },
  };

  function getPlatformGuide(unit) {
    const dev = state.brandName || "Transport";
    const guides = {
      networkaudiod: {
        badge: "HQPlayer NAA • DSD / PCM Direct",
        detail: "Signalyst Network Audio Adapter: nhận luồng PCM 768kHz / DSD512 trực tiếp từ HQPlayer Desktop/Embedded qua LAN.",
      },
      roonbridge: {
        badge: "RAAT • TIDAL / Qobuz",
        detail: "Nhận luồng Bit-Perfect & MQA trực tiếp từ Roon Core (hỗ trợ TIDAL Max / Hi-Res FLAC).",
      },
      gmediarender: {
        badge: "DLNA / UPnP • TIDAL Mobile",
        detail: `Mở mconnect Player, BubbleUPnP hoặc UAPP -> chọn Renderer ${dev}.`,
      },
      librespot: {
        badge: "Spotify Connect • Ogg Vorbis 320k",
        detail: `Mở Spotify App -> biểu tượng thiết bị -> chọn ${dev} để phát trực tiếp.`,
      },
      "shairport-sync": {
        badge: "Apple AirPlay • ALAC",
        detail: `Từ iPhone, iPad hoặc Mac -> AirPlay -> chọn ${dev} (Lossless ALAC 16-bit/44.1 kHz).`,
      },
      squeezelite: {
        badge: "LMS Endpoint",
        detail: "Kết nối Lyrion / Logitech Media Server, tự động nhả ALSA sau 2s dừng.",
      },
      "lemina-wifi-portal": {
        badge: "Wi-Fi Captive Portal • Hotspot",
        detail: "Cổng cấu hình Wi-Fi offline (t550.local:80). Nên tắt nếu chạy dây LAN cố định để tiết kiệm điện.",
      },
      mpd: {
        badge: "MPD Transport • Kho nội bộ & Stream",
        detail: "Engine chính phát USB/SSD nội bộ, MQA, Native DSD và Direct Stream URL.",
      },
    };
    return guides[unit] || null;
  }

  const $ = (id) => document.getElementById(id);
  const localAudio = $("local-audio");

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svgEl(paths, size = 18) {
    const ns = "http://www.w3.org/2000/svg";
    const s = document.createElementNS(ns, "svg");
    s.setAttribute("viewBox", "0 0 24 24");
    s.setAttribute("width", String(size));
    s.setAttribute("height", String(size));
    s.setAttribute("aria-hidden", "true");
    paths.forEach(([tag, attrs]) => {
      const p = document.createElementNS(ns, tag);
      Object.entries(attrs).forEach(([k, v]) => p.setAttribute(k, String(v)));
      s.appendChild(p);
    });
    return s;
  }

  const ICONS = {
    folder: () => svgEl([["path", { d: "M3 6.5A2 2 0 0 1 5 4.5h4.5l2 2H19a2 2 0 0 1 2 2v9.5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" }]]),
    music: () => svgEl([["path", { d: "M9 18V5l12-2v13" }], ["circle", { cx: 6, cy: 18, r: 3 }], ["circle", { cx: 18, cy: 16, r: 3 }]]),
    play: () => svgEl([["path", { d: "M8 5v14l11-7z", class: "fill-icon" }]]),
    info: () => svgEl([["circle", { cx: 12, cy: 12, r: 9 }], ["path", { d: "M12 16v-4M12 8h.01" }]], 14),
    up: () => svgEl([["path", { d: "m18 15-6-6-6 6" }]], 13),
    down: () => svgEl([["path", { d: "m6 9 6 6 6-6" }]], 13),
    x: () => svgEl([["path", { d: "M18 6 6 18M6 6l12 12" }]], 13),
  };

  function setPlayPauseSvg(svgNode, playing) {
    if (!svgNode) return;
    svgNode.replaceChildren();
    const ns = "http://www.w3.org/2000/svg";
    if (playing) {
      const r1 = document.createElementNS(ns, "rect");
      r1.setAttribute("x", "6"); r1.setAttribute("y", "5"); r1.setAttribute("width", "4"); r1.setAttribute("height", "14"); r1.setAttribute("rx", "1"); r1.setAttribute("class", "fill-icon");
      const r2 = document.createElementNS(ns, "rect");
      r2.setAttribute("x", "14"); r2.setAttribute("y", "5"); r2.setAttribute("width", "4"); r2.setAttribute("height", "14"); r2.setAttribute("rx", "1"); r2.setAttribute("class", "fill-icon");
      svgNode.append(r1, r2);
    } else {
      const p = document.createElementNS(ns, "path");
      p.setAttribute("d", "M8 5v14l11-7z"); p.setAttribute("class", "fill-icon");
      svgNode.appendChild(p);
    }
  }

  function createHiResBadgeNode() {
    const wrap = el("span", "hires-gold-tag");
    wrap.title = "Hi-Res Audio (>= 24-bit hoặc > 48 kHz / DSD / MQA)";
    wrap.appendChild(el("span", "hr-hi", "HI-RES"));
    wrap.appendChild(el("span", "hr-au", "AUDIO"));
    return wrap;
  }

  function createMqaBadgeNode(badge, compact = false) {
    const isStudio = badge.mqa_type === "MQA Studio";
    const wrap = el("span", `mqa-pill${isStudio ? " is-studio" : ""}`);
    wrap.appendChild(el("span", "mqa-dot"));
    let label = isStudio ? "MQA Studio" : "MQA";
    if (!compact && badge.mqa_orig_rate) {
      const khz = (badge.mqa_orig_rate / 1000).toFixed(1).replace(/\.0$/, "");
      label += ` ${khz}k`;
    }
    wrap.appendChild(el("span", "", label));
    return wrap;
  }

  function renderAudioBadges(slotEl, track, compact = false) {
    if (!slotEl) return;
    slotEl.replaceChildren();
    const b = track?.audio_badge;
    if (!b) return;
    if (b.is_hires) slotEl.appendChild(createHiResBadgeNode());
    if (b.is_mqa) slotEl.appendChild(createMqaBadgeNode(b, compact));
  }

  function fmtTime(sec) {
    const s = Math.max(0, Math.floor(Number(sec) || 0));
    const h = Math.floor(s / 3600);
    const m = Math.floor((s % 3600) / 60);
    const r = s % 60;
    if (h > 0) return `${h}:${m.toString().padStart(2, "0")}:${r.toString().padStart(2, "0")}`;
    return `${m}:${r.toString().padStart(2, "0")}`;
  }

  function fmtBytes(bytes) {
    if (!bytes) return "—";
    if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
    return `${Math.round(bytes / 1024)} KB`;
  }

  function paintRangeFill(slider, val, maxVal) {
    if (!slider) return;
    const pct = maxVal > 0 ? Math.min(100, Math.max(0, (val / maxVal) * 100)) : 0;
    const isFocus = slider.id === "focus-seek";
    const fill = isFocus ? "rgba(255, 255, 255, 0.92)" : "var(--accent)";
    const track = isFocus ? "rgba(255, 255, 255, 0.22)" : "var(--line-strong)";
    slider.style.background = `linear-gradient(to right, ${fill} ${pct.toFixed(2)}%, ${track} ${pct.toFixed(2)}%)`;
  }

  function coverUrl(opts) {
    const p = new URLSearchParams();
    if (opts.uri) p.set("uri", opts.uri);
    if (opts.album) p.set("album", opts.album);
    if (opts.artist) p.set("artist", opts.artist);
    if (opts.prefer) p.set("prefer", opts.prefer);
    return `/relax-api/cover?${p.toString()}`;
  }

  let toastTimer = null;
  function toast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { t.hidden = true; }, 2900);
  }

  const IDLE_COVER = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 128 128'%3E%3Crect width='128' height='128' fill='%23F3F5F8'/%3E%3Ccircle cx='64' cy='64' r='34' fill='none' stroke='%231D4ED8' stroke-width='2.5'/%3E%3Ccircle cx='64' cy='64' r='12' fill='none' stroke='%2398A2B3' stroke-width='2'/%3E%3Ccircle cx='64' cy='64' r='4.5' fill='%231D4ED8'/%3E%3C/svg%3E";

  function applyBranding() {
    const brand = state.brandName || "RELAX";
    document.title = `${brand} • RELAX`;
    ["auth-title", "home-title", "rail-brand-name", "drawer-brand-name"].forEach((id) => {
      const n = $(id);
      if (n) n.textContent = brand;
    });
    const tagTxt = state.hasNavidrome ? "MUSIC SERVER" : "PURE DIGITAL";
    if ($("rail-brand-tag")) $("rail-brand-tag").textContent = tagTxt;
    if ($("drawer-brand-tag")) $("drawer-brand-tag").textContent = tagTxt;
    if (!state.hasNavidrome) {
      document.querySelectorAll('a[href="/app/"]').forEach((a) => { a.hidden = true; });
    }
  }

  function applyTheme(theme) {
    state.theme = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", state.theme);
    localStorage.setItem("lemina_theme", state.theme);
    const meta = $("meta-theme-color");
    if (meta) meta.content = state.theme === "dark" ? "#14161A" : "#FBFBFC";
    const labelText = state.theme === "dark" ? "Giao diện sáng" : "Giao diện dịu tối";
    if ($("theme-label")) $("theme-label").textContent = labelText;
    if ($("drawer-theme-label")) $("drawer-theme-label").textContent = labelText;
    if ($("sys-theme-switch")) $("sys-theme-switch").classList.toggle("is-on", state.theme === "dark");
    updatePlayerUI();
  }

  function setDrawerOpen(open) {
    state.drawerOpen = Boolean(open);
    $("mobile-drawer").hidden = !state.drawerOpen;
    $("drawer-backdrop").hidden = !state.drawerOpen;
    $("hamburger-btn").setAttribute("aria-expanded", state.drawerOpen ? "true" : "false");
  }

  async function apiGet(url, retries = 1) {
    let lastErr;
    for (let attempt = 0; attempt <= retries; attempt++) {
      try {
        const res = await fetch(url, { cache: "no-store", credentials: "same-origin" });
        if (res.status === 401) {
          showAuthGate();
          throw new Error("AUTH_REQUIRED");
        }
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        return await res.json();
      } catch (e) {
        if (e.message === "AUTH_REQUIRED") throw e;
        lastErr = e;
        if (attempt < retries) await new Promise((r) => setTimeout(r, 220 * (attempt + 1)));
      }
    }
    throw lastErr;
  }

  async function apiPost(url, body) {
    const res = await fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Lemina-Client": "relax-ui" },
      body: JSON.stringify(body),
    });
    if (res.status === 401 && url !== "/relax-api/auth/login") {
      showAuthGate();
      throw new Error("AUTH_REQUIRED");
    }
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function transport(body) {
    const data = await apiPost("/relax-api/transport", body);
    if (data.status && state.lastStatus) {
      applyStatus({ ...state.lastStatus, mpd: data.status });
    }
    return data;
  }

  function showAuthGate() {
    state.authenticated = false;
    setDrawerOpen(false);
    $("auth-gate").hidden = false;
    $("app-shell").hidden = true;
    $("transport").hidden = true;
    $("mobile-navbar").hidden = true;
  }

  function applyRoleUI() {
    state.isAdmin = (!state.requireAuth) || Boolean(state.user?.is_admin);
    document.body.classList.toggle("role-listener", !state.isAdmin);
    if (!state.isAdmin) {
      state.zone = "local";
      if (state.view === "system") state.view = "home";
    } else {
      state.zone = localStorage.getItem("lemina_zone") === "local" ? "local" : "dac";
    }
  }

  function showApp() {
    state.authenticated = true;
    applyRoleUI();
    $("auth-gate").hidden = true;
    $("app-shell").hidden = false;
    $("transport").hidden = false;
    $("mobile-navbar").hidden = false;
    $("btn-logout").hidden = !state.requireAuth;
    $("sys-logout-btn").hidden = !state.requireAuth;
    $("drawer-logout-btn").hidden = !state.requireAuth;
    if (state.user?.username) {
      const roleTag = state.isAdmin ? "" : " • Listener";
      const txt = `Đăng xuất (${state.user.username}${roleTag})`;
      $("logout-label").textContent = txt;
      $("drawer-logout-label").textContent = txt;
    }
    syncInspectorClass();
    restoreLocalPlaybackState();
    setZone(state.isAdmin ? state.zone : "local", { skipSave: !state.isAdmin });
    syncVibeChips();
    bootLibrary();
    sendPresence(state.vibe ? { vibe: state.vibe } : {});
  }

  function syncInspectorClass() {
    const shell = $("app-shell");
    const backdrop = $("inspector-backdrop");
    if (window.innerWidth > 1100) {
      shell.classList.toggle("inspector-closed", !state.inspectorOpen);
      shell.classList.remove("inspector-mobile-open");
      if (backdrop) backdrop.hidden = true;
    } else {
      shell.classList.remove("inspector-closed");
      shell.classList.toggle("inspector-mobile-open", state.inspectorOpen);
      if (backdrop) backdrop.hidden = !state.inspectorOpen;
    }
  }

  function switchView(name) {
    if (name === "system" && !state.isAdmin) {
      name = "home";
    }
    state.view = name;
    setDrawerOpen(false);
    document.querySelectorAll(".nav-item, .mobile-nav-item, .drawer-nav-item").forEach((b) => {
      b.classList.toggle("active", b.dataset.view === name);
    });
    if (name === "folders") loadFolder(state.folderPath);
    if (name === "library") switchLibTab(state.libTab);
    if (name === "streaming") {
      if (state.isAdmin) loadStreamingAccounts();
      if (state.isAdmin && state.lastStatus) renderStreamingView(state.lastStatus);
      if (state.streamTab !== "search" || state.streamItems.length === 0) switchStreamTab(state.streamTab);
    }
    if (name === "system" && state.isAdmin) loadAudioSettingsAndRender();
    document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === `view-${name}`));
    $("stage-scroll").scrollTop = 0;
  }

  function switchLibTab(tab) {
    state.libTab = tab;
    document.querySelectorAll("#library-subtabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.libtab === tab));
    document.querySelectorAll(".lib-pane").forEach((p) => {
      const active = p.id === `libpane-${tab}`;
      p.hidden = !active;
      p.classList.toggle("active", active);
    });
    $("lib-filter-box").hidden = tab === "playlists" || tab === "genres";
    if (tab === "albums" && $("album-grid").children.length === 0) loadAlbums(true);
    if (tab === "artists" && $("artist-grid").children.length === 0) loadArtists(true);
    if (tab === "playlists") loadPlaylists();
    if (tab === "genres") loadGenres();
  }

  function switchInspectorTab(tab) {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    $("pane-queue").classList.toggle("active", tab === "queue");
    $("pane-signal").classList.toggle("active", tab === "signal");
    if (tab === "queue") loadQueue();
    if (tab === "signal" && state.lastStatus) renderSignalPath(state.lastStatus);
  }

  function activeDacShortName(data = state.lastStatus) {
    const dac = data?.dac;
    if (!dac || !dac.detected) return "Chưa có DAC";
    if (dac.card_id === "MESONG12A") return "Optical / HDMI";
    return dac.dac_model || dac.card_id || "USB DAC";
  }

  function saveLocalPlaybackState(playingOverride = null) {
    try {
      const compactTrack = (t) => {
        if (!t || typeof t !== "object") return null;
        return {
          uri: t.uri || "",
          title: t.title || "",
          artist: t.artist || "",
          album: t.album || "",
          duration: Number(t.duration || 0),
          ext: t.ext || "",
          audio_badge: t.audio_badge || null,
          format: t.format || null,
          cover_url: t.cover_url || "",
          proxy_url: t.proxy_url || "",
          stream_source: t.stream_source || "",
          original_url: t.original_url || "",
          play_ref: t.play_ref || null,
          is_cue: Boolean(t.is_cue),
          cue_source_uri: t.cue_source_uri || "",
          cue_start: Number(t.cue_start || 0),
          cue_end: Number(t.cue_end || 0),
          is_iso: Boolean(t.is_iso),
          iso_dst: Boolean(t.iso_dst),
        };
      };
      const curCueStart = state.localTrack?.is_cue ? Number(state.localTrack.cue_start || 0) : 0;
      const relTime = Math.max(0, (Number(localAudio.currentTime) || 0) - curCueStart);
      const payload = {
        queue: (state.localQueue || []).slice(0, 80).map(compactTrack).filter(Boolean),
        index: state.localIndex,
        context: state.localContext || "",
        time: Number.isFinite(relTime) ? Math.floor(relTime) : 0,
        playing: playingOverride !== null ? Boolean(playingOverride) : (!localAudio.paused && !localAudio.ended),
        random: Boolean(state.localRandom),
        repeat: Boolean(state.localRepeat),
        savedAt: Date.now(),
      };
      localStorage.setItem("lemina_local_playback", JSON.stringify(payload));
    } catch {}
  }

  function restoreLocalPlaybackState() {
    try {
      const raw = localStorage.getItem("lemina_local_playback");
      if (!raw) return;
      const saved = JSON.parse(raw);
      if (!saved || !Array.isArray(saved.queue) || !saved.queue.length) return;
      state.localQueue = saved.queue;
      state.localIndex = Math.max(0, Math.min(saved.queue.length - 1, Number(saved.index || 0)));
      state.localContext = saved.context || "";
      state.localRandom = Boolean(saved.random);
      state.localRepeat = Boolean(saved.repeat);
      const track = state.localQueue[state.localIndex];
      if (!track) return;
      state.localTrack = track;
      const resumeSec = Math.max(0, Number(saved.time || 0));
      const wasPlaying = Boolean(saved.playing) && state.zone === "local";
      if (state.zone === "local") {
        startLocalTrack(track, { seekTime: resumeSec, autoPlay: wasPlaying, isRestore: true });
      }
    } catch {}
  }

  function setZone(zone, opts = {}) {
    state.zone = (!state.isAdmin || zone === "local") ? "local" : "dac";
    if (!opts.skipSave && state.isAdmin) localStorage.setItem("lemina_zone", state.zone);
    $("zone-dac-btn").classList.toggle("active", state.zone === "dac");
    $("zone-local-btn").classList.toggle("active", state.zone === "local");
    const dacShort = activeDacShortName();
    $("pb-zone-tag").textContent = state.zone === "dac" ? dacShort : "MÁY NÀY";
    updatePlayerUI();
    loadQueue();
    if (state.authenticated) sendPresence();
  }

  function syncVibeChips() {
    const cur = (state.vibe || "").trim();
    let matchedPreset = false;
    document.querySelectorAll("#vibe-chips .vibe-chip").forEach((b) => {
      const hit = b.dataset.vibe === cur && cur !== "";
      if (hit) matchedPreset = true;
      b.classList.toggle("active", hit);
    });
    const inp = $("vibe-custom-input");
    if (inp && document.activeElement !== inp) {
      inp.value = (cur && !matchedPreset) ? cur : "";
    }
  }

  function renderOnlinePresence(users) {
    const listEl = $("home-online-list");
    const countEl = $("online-count-label");
    if (!listEl || !countEl) return;
    const rows = Array.isArray(users) ? users : [];
    countEl.textContent = `${rows.length || 1} đang online`;
    listEl.replaceChildren();
    if (!rows.length) {
      listEl.appendChild(el("div", "pane-meta", "Chưa có thành viên khác trong phòng nghe."));
      return;
    }
    const selfName = state.user?.username || "";
    rows.forEach((u) => {
      const isSelf = Boolean(selfName && u.username === selfName);
      const pill = el("div", `online-pill${isSelf ? " is-self" : ""}`);
      const av = el("span", `online-avatar${u.is_admin ? " is-admin" : ""}`, (u.username || "?").slice(0, 1).toUpperCase());
      const info = el("div", "online-info");
      const top = el("div", "online-top");
      top.appendChild(el("span", "online-name", isSelf ? `${u.username} (bạn)` : u.username));
      if (u.is_admin) top.appendChild(el("span", "online-role-tag", "ADMIN"));
      if (u.vibe) top.appendChild(el("span", "online-vibe-tag", u.vibe));
      const zoneLbl = u.zone === "dac" ? "DAC" : "Máy này";
      const trackTxt = u.track_title
        ? `${u.playing ? "▶" : "⏸"} ${u.track_title}${u.track_artist ? ` • ${u.track_artist}` : ""} (${zoneLbl})`
        : `Đang mở kho nhạc (${zoneLbl})`;
      info.append(top, el("div", "online-track", trackTxt));
      pill.append(av, info);
      listEl.appendChild(pill);
    });
  }

  async function sendPresence(overrides = {}) {
    if (!state.authenticated) return;
    const isLocal = state.zone === "local";
    const cur = isLocal ? state.localTrack : state.lastStatus?.mpd?.current;
    const playing = isLocal ? Boolean(state.localTrack && !localAudio.paused && !localAudio.ended) : (state.lastStatus?.mpd?.state === "play");
    const payload = {
      zone: state.zone,
      track_title: overrides.track_title !== undefined ? overrides.track_title : (cur?.title || ""),
      track_artist: overrides.track_artist !== undefined ? overrides.track_artist : (cur?.artist || ""),
      playing: overrides.playing !== undefined ? overrides.playing : playing,
    };
    if (overrides.vibe !== undefined) payload.vibe = overrides.vibe;
    try {
      const res = await apiPost("/relax-api/presence", payload);
      if (typeof res.user_vibe === "string" && overrides.vibe === undefined && !state.vibe && res.user_vibe) {
        state.vibe = res.user_vibe;
        localStorage.setItem("lemina_vibe", state.vibe);
        syncVibeChips();
      }
      if (Array.isArray(res.online_users)) renderOnlinePresence(res.online_users);
    } catch {}
  }

  function renderProtocolStrip(data) {
    const strip = $("home-protocol-strip");
    if (!strip) return;
    strip.replaceChildren();
    const services = data?.runtime?.services || [];
    const owner = (data?.runtime?.alsa_owner || "").toLowerCase();
    if (!services.length) {
      strip.appendChild(el("div", "pane-meta", "Chưa nhận được dữ liệu trạng thái dịch vụ từ hệ điều hành."));
      return;
    }
    const activeList = services.filter((sv) => sv.active || sv.enabled || sv.core);
    const offCount = services.length - activeList.length;
    activeList.forEach((sv) => {
      const card = el("button", "proto-card");
      card.type = "button";
      card.title = `${sv.label} • ${sv.desc} (${sv.status})`;
      const short = sv.unit === "networkaudiod" ? "NAA" : sv.unit === "shairport-sync" ? "AirPlay" : sv.unit === "roonbridge" ? "RAAT" : sv.unit === "librespot" ? "Spotify" : sv.unit === "gmediarender" ? "DLNA" : sv.unit === "squeezelite" ? "LMS" : sv.unit === "lemina-wifi-portal" ? "Wi-Fi" : "MPD";
      card.appendChild(el("span", "proto-tag", short));
      const cp = el("div", "proto-copy");
      cp.appendChild(el("span", "proto-name", sv.label));
      const st = el("span", "proto-state");
      const isOwner = owner && owner.includes(sv.unit.split("-")[0]);
      st.appendChild(el("span", `status-dot${isOwner ? " is-live" : (sv.active ? " is-dac" : "")}`));
      st.appendChild(el("span", "", isOwner ? "Đang phát DAC" : (sv.active ? "Sẵn sàng" : "Đã tắt")));
      cp.appendChild(st);
      card.appendChild(cp);
      card.onclick = () => switchView("streaming");
      strip.appendChild(card);
    });
    if (offCount > 0) {
      const ecoCard = el("button", "proto-card proto-card-muted");
      ecoCard.type = "button";
      ecoCard.appendChild(el("span", "proto-tag", "ECO"));
      const cp = el("div", "proto-copy");
      cp.appendChild(el("span", "proto-name", `${offCount} dịch vụ đang tắt`));
      cp.appendChild(el("span", "proto-state", "Mở Engine UAPP để bật/tắt"));
      ecoCard.appendChild(cp);
      ecoCard.onclick = () => switchView("system");
      strip.appendChild(ecoCard);
    }
  }

  function renderStreamingView(data) {
    const list = $("streaming-platform-list");
    if (!list) return;
    const services = data?.runtime?.services || [];
    const owner = (data?.runtime?.alsa_owner || "").toLowerCase();
    $("streaming-alsa-owner").textContent = owner ? `ALSA Lock: ${owner}` : "ALSA Idle (Sẵn sàng)";

    list.replaceChildren();
    if (!services.length) {
      list.appendChild(el("div", "empty-state", "Chưa có dữ liệu Network Endpoints từ Audio Controller."));
      return;
    }
    services.forEach((sv) => {
      const row = el("div", "platform-row");
      const main = el("div", "platform-main");
      const isOwner = owner && owner.includes(sv.unit.split("-")[0]);
      const isOn = Boolean(sv.active || sv.enabled);
      main.appendChild(el("span", `status-dot${isOwner ? " is-live" : (isOn ? " is-dac" : "")}`));
      const guide = getPlatformGuide(sv.unit) || { badge: sv.desc, detail: sv.desc };
      const copy = el("div");
      copy.appendChild(el("strong", "", `${sv.label} — ${guide.badge}`));
      copy.appendChild(el("span", "", guide.detail));
      main.appendChild(copy);
      row.appendChild(main);

      const stText = isOwner ? "ACTIVE • ALSA LOCK" : (sv.active ? "ĐANG BẬT" : (sv.enabled ? "STANDBY" : "ĐÃ TẮT • TIẾT KIỆM ĐIỆN"));
      row.appendChild(el("div", "platform-status", stText));

      const acts = el("div", "platform-actions");
      if (sv.optional) {
        const powerBtn = el("button", "service-switch-btn");
        powerBtn.type = "button";
        powerBtn.setAttribute("aria-label", `${isOn ? "Tắt" : "Bật"} ${sv.label}`);
        powerBtn.title = isOn ? `Tắt ${sv.label} để tiết kiệm điện` : `Bật ${sv.label}`;
        const sw = el("span", `beatly-switch${isOn ? " is-on" : ""}`);
        powerBtn.append(sw, el("span", "service-switch-lbl", isOn ? "Đang bật" : "Đã tắt"));
        powerBtn.onclick = () => triggerServiceAction(sv.unit, isOn ? "disable" : "enable", powerBtn);
        acts.appendChild(powerBtn);
      }
      if (isOn && sv.unit !== "lemina-wifi-portal") {
        const claimBtn = el("button", "btn btn-secondary btn-sm", sv.core ? "Restart MPD" : "Chọn DAC");
        claimBtn.type = "button";
        claimBtn.onclick = () => triggerServiceAction(sv.unit, sv.core ? "restart" : "claim", claimBtn);
        acts.appendChild(claimBtn);
      }
      row.appendChild(acts);
      list.appendChild(row);
    });
  }

  async function loadStreamingAccounts() {
    try {
      const st = await apiGet("/relax-api/streaming/accounts");
      const tidal = st.tidal || {};
      const ytm = st.ytmusic || {};

      $("tidal-acct-status").textContent = tidal.connected
        ? `Đã kết nối: ${tidal.user || "TIDAL Member"} • ${tidal.quality || "Lossless"}`
        : (tidal.sdk_ready ? "Chưa đăng nhập • Bấm để xác thực OAuth TIDAL (không cần nhập mật khẩu trên box)" : "SDK TIDAL chưa sẵn sàng");
      $("btn-tidal-connect").textContent = tidal.connected ? "Đổi tài khoản TIDAL" : "Đăng nhập TIDAL";
      $("btn-tidal-logout").hidden = !tidal.connected;

      const pBox = $("tidal-oauth-box");
      if (tidal.pending) {
        pBox.hidden = false;
        $("tidal-oauth-link").href = tidal.pending.verification_uri || "https://link.tidal.com";
        $("tidal-oauth-code").textContent = `Mã: ${tidal.pending.user_code || "—"} (${tidal.pending.expires_in}s)`;
        clearTimeout(state.tidalPollTimer);
        state.tidalPollTimer = setTimeout(loadStreamingAccounts, 3000);
      } else {
        pBox.hidden = true;
        clearTimeout(state.tidalPollTimer);
      }

      $("ytm-acct-status").textContent = ytm.connected
        ? "Đã gắn Cookie tài khoản YouTube Music (Playlist & Liked sẵn sàng)"
        : "Tìm kiếm công khai sẵn sàng • Gắn Cookie để xem Liked & Playlist cá nhân";
      $("btn-ytm-logout").hidden = !ytm.connected;
      if (ytm.connected) $("ytm-auth-box").hidden = true;
    } catch {}
  }

  function switchStreamTab(tab) {
    state.streamTab = tab;
    document.querySelectorAll("#stream-browse-tabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.stab === tab));
    $("stream-search-bar-wrap").hidden = tab !== "search";
    $("spotify-panel").hidden = tab !== "spotify";
    $("ytm-quick-panel").hidden = tab !== "ytmusic";
    if (tab === "radio") { state.streamContextLabel = "Streaming: Radio Lossless FLAC"; loadStreamRadios(); }
    else if (tab === "spotify") { state.streamContextLabel = "Streaming: Spotify → Hi-Res"; loadSpotifyDefaults(); }
    else if (tab === "ytmusic") { state.streamContextLabel = "Streaming: YouTube Music"; loadYtmDiscover(); }
    else if (tab === "tidal-fav") { state.streamContextLabel = "Streaming: TIDAL Yêu thích"; loadStreamLibrary("tidal", "favorites"); }
    else if (tab === "tidal-pl") { state.streamContextLabel = "Streaming: TIDAL Playlist"; loadStreamLibrary("tidal", "playlists"); }
    else if (tab === "ytm-fav") { state.streamContextLabel = "Streaming: YT Music Liked"; loadStreamLibrary("ytmusic", "liked"); }
    else if (tab === "ytm-pl") { state.streamContextLabel = "Streaming: YT Music Playlist"; loadStreamLibrary("ytmusic", "playlists"); }
    else renderStreamItems(state.streamItems);
  }

  function loadSpotifyDefaults() {
    $("stream-playlist-grid").hidden = true;
    if (state.streamItems.some((x) => (x.badge || "").includes("Spotify") || x.spotify_source)) {
      renderStreamItems(state.streamItems);
      return;
    }
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Dán link Playlist / Album / Bài hát Spotify ở trên để tải danh sách bài hát và phát Hi-Res qua DAC hoặc tại máy này.";
  }

  async function loadYtmDiscover() {
    $("stream-playlist-grid").hidden = true;
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Đang tải YouTube Music Thịnh hành (không cần Cookie)...";
    try {
      const res = await apiGet("/relax-api/streaming/discover");
      state.streamContextLabel = res.title || "Streaming: YouTube Music";
      renderStreamItems(res.tracks || []);
      if (!(res.tracks || []).length) {
        $("stream-results-empty").textContent = "Nhập link Playlist (?list=...) hoặc tìm trực tiếp tại tab Tìm chung.";
      }
    } catch (e) {
      $("stream-results-empty").hidden = false;
      $("stream-results-empty").textContent = `Lỗi tải YouTube Music: ${e.message}`;
    }
  }

  async function importSpotifyUrl(url) {
    if (!url) return;
    $("stream-playlist-grid").hidden = true;
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Đang đọc Playlist / Album Spotify & đối chiếu nguồn Hi-Res...";
    try {
      const res = await apiPost("/relax-api/streaming/spotify-import", { url });
      state.streamContextLabel = `Spotify: ${res.title || "Danh sách"}`;
      renderStreamItems(res.tracks || []);
      toast(`Đã nạp ${res.tracks?.length || 0}/${res.total_spotify || 0} bài từ Spotify`);
    } catch (e) {
      $("stream-results-empty").hidden = false;
      $("stream-results-empty").textContent = e.message;
      toast(e.message);
    }
  }

  async function importYtmPlaylistUrl(url) {
    if (!url) return;
    $("stream-playlist-grid").hidden = true;
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Đang tải danh sách bài từ link YouTube Music...";
    try {
      const res = await apiPost("/relax-api/streaming/ytm-playlist", { url });
      state.streamContextLabel = `YouTube Music: ${res.title || "Playlist"}`;
      renderStreamItems(res.tracks || []);
      toast(`Đã tải ${res.tracks?.length || 0} bài từ YouTube Music`);
    } catch (e) {
      $("stream-results-empty").hidden = false;
      $("stream-results-empty").textContent = e.message;
      toast(e.message);
    }
  }

  function _streamToLocalTrack(it) {
    if (it.provider === "local" && it.track) return it.track;
    return {
      uri: it.id || (it.play_ref?.id ? `stream://${it.provider}/${it.play_ref.id}` : ""),
      title: it.title || "Stream Audio",
      artist: it.artist || "—",
      album: it.album || it.badge || "Streaming",
      duration: Number(it.duration || 0),
      cover_url: it.cover_url || "",
      ext: it.provider === "tidal" || it.provider === "radio" ? ".flac" : ".m4a",
      stream_source: (it.provider || "stream").toUpperCase(),
      play_ref: it.play_ref || null,
      format: {
        label: it.badge || "Stream",
        tier: it.is_hires ? "HI-RES" : (it.provider === "tidal" || it.provider === "radio" ? "LOSSLESS" : "LOSSY"),
      },
      audio_badge: {
        is_hires: Boolean(it.is_hires),
        is_mqa: Boolean(it.is_mqa),
        mqa_type: it.mqa_type || null,
        spec_short: it.badge || "STREAM",
      },
    };
  }

  function playStreamItem(item, list) {
    if (item.provider === "local" && item.track) {
      playTrack(item.track, list.filter((x) => x.provider === "local" && x.track).map((x) => x.track), { label: state.streamContextLabel || "Tìm kiếm Kho USB" });
      return;
    }
    const ctxLabel = state.streamContextLabel || `Streaming: ${(item.provider || "Stream").toUpperCase()}`;
    if (state.zone === "local") {
      const localList = list.map(_streamToLocalTrack);
      const idx = Math.max(0, list.findIndex((x) => x.id === item.id && x.provider === item.provider));
      state.localQueue = localList;
      state.localIndex = idx;
      state.localContext = ctxLabel;
      startLocalTrack(localList[idx]);
      loadQueue();
      return;
    }
    const streamItems = list.filter((x) => x.provider !== "local" && x.play_ref);
    const idx = Math.max(0, streamItems.findIndex((x) => x.id === item.id && x.provider === item.provider));
    toast(`Đang nạp ${item.title}...`);
    if (streamItems.length > 1) {
      apiPost("/relax-api/streaming/play-batch", {
        items: streamItems.map((x) => x.play_ref),
        start_index: idx,
        mode: "play",
        context_label: ctxLabel,
      }).then((res) => {
        if (res.status && state.lastStatus) applyStatus({ ...state.lastStatus, mpd: res.status });
        loadQueue();
        toast(`Đang phát qua DAC: ${item.title}`);
      }).catch((e) => toast(`Không phát được: ${e.message}`));
    } else if (item.play_ref) {
      apiPost("/relax-api/stream-url", { ...item.play_ref, mode: "play", context_label: ctxLabel }).then((res) => {
        if (res.status && state.lastStatus) applyStatus({ ...state.lastStatus, mpd: res.status });
        loadQueue();
        toast(`Đang phát qua DAC: ${item.title}`);
      }).catch((e) => toast(`Không phát được: ${e.message}`));
    }
  }

  function enqueueStreamItem(item) {
    if (state.zone === "local") {
      state.localQueue.push(_streamToLocalTrack(item));
      loadQueue();
      toast(`Đã thêm vào hàng đợi máy này: ${item.title}`);
      return;
    }
    if (item.provider === "local" && item.track) {
      transport({ action: "enqueue_uri", uri: item.track.uri }).then(() => { toast(`Đã thêm: ${item.title}`); loadQueue(); }).catch((e) => toast(e.message));
      return;
    }
    if (!item.play_ref) return;
    apiPost("/relax-api/stream-url", { ...item.play_ref, mode: "enqueue" }).then(() => {
      toast(`Đã thêm hàng đợi DAC: ${item.title}`);
      loadQueue();
    }).catch((e) => toast(e.message));
  }

  function renderStreamItems(items) {
    state.streamItems = items || [];
    $("stream-playlist-grid").hidden = true;
    const wrap = $("stream-results-wrap");
    const tbody = $("stream-results-body");
    const empty = $("stream-results-empty");
    const bar = $("stream-batch-bar");
    tbody.replaceChildren();
    if (!state.streamItems.length) {
      wrap.hidden = true;
      bar.hidden = true;
      empty.hidden = false;
      return;
    }
    empty.hidden = true;
    wrap.hidden = false;
    bar.hidden = false;
    $("stream-results-meta").textContent = `${state.streamItems.length} bài hát sẵn sàng phát (DAC & Máy này)`;

    state.streamItems.forEach((it, idx) => {
      const tr = el("tr");
      tr.appendChild(el("td", "col-num mono", idx + 1));

      const tdTitle = el("td");
      const mainWrap = el("div", "stream-track-main");
      if (it.cover_url || (it.provider === "local" && it.track)) {
        const img = document.createElement("img");
        img.className = "stream-thumb"; img.alt = ""; img.loading = "lazy";
        img.src = it.cover_url || coverUrl({ uri: it.track.uri });
        img.onerror = () => img.remove();
        mainWrap.appendChild(img);
      }
      const txtCol = el("div");
      txtCol.style.minWidth = "0";
      txtCol.appendChild(el("div", "track-main", it.title));
      txtCol.appendChild(el("div", "track-artist", it.artist || "—"));
      mainWrap.appendChild(txtCol);
      tdTitle.appendChild(mainWrap);
      tr.appendChild(tdTitle);

      const tdSrc = el("td", "col-album");
      const isSp = (it.badge || "").includes("Spotify") || Boolean(it.spotify_source);
      const srcCls = isSp ? "is-spotify" : (it.provider === "tidal" ? "is-tidal" : (it.provider === "ytmusic" ? "is-ytm" : (it.provider === "radio" ? "is-radio" : "")));
      const srcLabel = isSp ? "Spotify" : (it.provider === "tidal" ? "TIDAL" : (it.provider === "ytmusic" ? "YT Music" : (it.provider === "radio" ? "RADIO FLAC" : "USB")));
      tdSrc.appendChild(el("span", `src-pill ${srcCls}`, srcLabel));
      tdSrc.appendChild(el("span", "", it.album || "—"));
      tr.appendChild(tdSrc);

      const tdFmt = el("td", "col-fmt");
      const stack = el("span", "fmt-stack");
      if (it.is_hires) stack.appendChild(createHiResBadgeNode());
      if (it.is_mqa) stack.appendChild(createMqaBadgeNode({ mqa_type: it.mqa_type || "MQA" }, true));
      stack.appendChild(el("span", `fmt-badge${it.is_hires ? " is-hires" : ""}`, it.badge || "STREAM"));
      tdFmt.appendChild(stack);
      tr.appendChild(tdFmt);

      tr.appendChild(el("td", "col-dur mono", it.duration ? fmtTime(it.duration) : "LIVE"));

      const tdAct = el("td", "col-act");
      const addBtn = el("button", "mini-btn", "+");
      addBtn.type = "button";
      addBtn.title = "Thêm vào hàng đợi";
      addBtn.onclick = (e) => { e.stopPropagation(); enqueueStreamItem(it); };
      tdAct.appendChild(addBtn);
      tr.appendChild(tdAct);

      tr.onclick = () => playStreamItem(it, state.streamItems);
      tbody.appendChild(tr);
    });
  }

  async function loadStreamRadios() {
    $("stream-results-empty").textContent = "Đang tải danh sách Radio Lossless...";
    try {
      const res = await apiGet("/relax-api/streaming/radios");
      const list = (res.items || []).map((r) => ({
        provider: "radio",
        id: r.id,
        title: r.title,
        artist: r.artist,
        album: r.album,
        duration: 0,
        badge: r.badge,
        is_hires: false,
        is_mqa: false,
        play_ref: { provider: "radio", id: r.id },
      }));
      renderStreamItems(list);
    } catch (e) {
      toast(e.message);
    }
  }

  async function loadStreamLibrary(provider, section, playlistId = "") {
    $("stream-playlist-grid").hidden = true;
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    const backBtn = $("btn-stream-pl-back");
    if (backBtn) {
      backBtn.hidden = !playlistId;
      backBtn.onclick = () => loadStreamLibrary(provider, "playlists");
    }
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Đang tải danh sách từ tài khoản...";
    try {
      const qs = new URLSearchParams({ provider, section });
      if (playlistId) qs.set("playlist_id", playlistId);
      const data = await apiGet(`/relax-api/streaming/library?${qs.toString()}`);
      if (section === "playlists" && !playlistId) {
        const grid = $("stream-playlist-grid");
        grid.replaceChildren();
        const pls = data.playlists || [];
        if (!pls.length) {
          $("stream-results-empty").textContent = "Chưa có playlist nào trong tài khoản.";
          return;
        }
        $("stream-results-empty").hidden = true;
        grid.hidden = false;
        pls.forEach((p) => {
          const card = el("button", "playlist-card");
          card.type = "button";
          const left = el("div");
          left.appendChild(el("strong", "", p.name));
          left.appendChild(el("div", "tile-sub", `${p.num_tracks ? `${p.num_tracks} bài • ` : ""}${provider.toUpperCase()}`));
          card.appendChild(left);
          card.appendChild(el("span", "see-all-link", "Mở"));
          card.onclick = () => loadStreamLibrary(provider, "playlist", p.id);
          grid.appendChild(card);
        });
        return;
      }
      renderStreamItems(data.tracks || []);
      if (!(data.tracks || []).length) {
        $("stream-results-empty").textContent = "Không có bài hát nào trong mục này.";
      }
    } catch (e) {
      $("stream-results-empty").hidden = false;
      $("stream-results-empty").textContent = e.message;
    }
  }

  async function runStreamUnifiedSearch() {
    const q = $("stream-search-input").value.trim();
    if (!q) return;
    $("stream-results-wrap").hidden = true;
    $("stream-batch-bar").hidden = true;
    $("stream-playlist-grid").hidden = true;
    $("stream-results-empty").hidden = false;
    $("stream-results-empty").textContent = "Đang tìm trên TIDAL, YouTube Music & Kho USB...";
    try {
      const prov = state.streamProvider;
      const reqs = [];
      if (prov !== "local") {
        reqs.push(apiGet(`/relax-api/streaming/search?q=${encodeURIComponent(q)}&provider=${encodeURIComponent(prov)}`).catch(() => ({ items: [] })));
      } else {
        reqs.push(Promise.resolve({ items: [] }));
      }
      if (prov === "all" || prov === "local") {
        reqs.push(apiGet(`/relax-api/search?q=${encodeURIComponent(q)}`).catch(() => ({ tracks: [] })));
      } else {
        reqs.push(Promise.resolve({ tracks: [] }));
      }
      const [cloudRes, localRes] = await Promise.all(reqs);
      const merged = [...(cloudRes.items || [])];
      (localRes.tracks || []).slice(0, 15).forEach((t) => {
        merged.push({
          provider: "local",
          id: t.uri,
          title: t.title,
          artist: t.artist || "—",
          album: t.album || "Kho USB",
          duration: t.duration || 0,
          is_hires: Boolean(t.audio_badge?.is_hires),
          is_mqa: Boolean(t.audio_badge?.is_mqa),
          mqa_type: t.audio_badge?.mqa_type,
          badge: t.audio_badge?.spec_short || t.ext.replace(".", "").toUpperCase(),
          track: t,
        });
      });
      renderStreamItems(merged);
      if (!merged.length) {
        $("stream-results-empty").textContent = "Không tìm thấy kết quả phù hợp.";
      }
    } catch (e) {
      $("stream-results-empty").hidden = false;
      $("stream-results-empty").textContent = `Lỗi tìm kiếm: ${e.message}`;
    }
  }

  async function triggerServiceAction(unit, action, btn) {
    if (btn) btn.disabled = true;
    try {
      await apiPost("/relax-api/service-action", { unit, action });
      const msgMap = {
        claim: `Đã chuyển quyền DAC cho ${unit}`,
        enable: `Đã bật ${unit} (tự khởi động cùng máy)`,
        disable: `Đã tắt ${unit} để tiết kiệm điện`,
        eco_standby: "Đã bật Eco Mode — tắt hết endpoint phụ, chỉ giữ MPD & Web UI",
        enable_all_endpoints: "Đã bật toàn bộ Audio Network Endpoints",
        restart: `Đã khởi động lại ${unit}`,
      };
      toast(msgMap[action] || `Đã gửi lệnh ${action}`);
      setTimeout(pollStatus, 950);
    } catch (e) {
      toast(`Lỗi điều khiển ${unit || action}: ${e.message}`);
    } finally {
      if (btn) btn.disabled = false;
    }
  }

  function contextLabelFromMeta(contextMeta, list, track) {
    if (contextMeta?.label) return contextMeta.label;
    if (contextMeta?.type === "folder" && contextMeta.path) return `Thư mục: ${contextMeta.path.split("/").pop() || contextMeta.path}`;
    if (contextMeta?.type === "album" && contextMeta.album) return `Album: ${contextMeta.album}`;
    if (contextMeta?.type === "artist" && contextMeta.name) return `Nghệ sĩ: ${contextMeta.name}`;
    if (contextMeta?.type === "playlist" && contextMeta.name) return `Playlist: ${contextMeta.name}`;
    if (contextMeta?.type === "genre" && contextMeta.name) return `Thể loại: ${contextMeta.name}`;
    if (contextMeta?.type === "search") return "Kết quả tìm kiếm";
    return list.length > 1 ? `Danh sách phát (${list.length} bài)` : (track?.album || "Bài hát đơn");
  }

  // Auto-play full context (Folder, Album, Playlist, Artist, Genre, Search)
  function playTrack(track, contextList = null, contextMeta = null) {
    const list = contextList && contextList.length ? contextList : [track];
    const idx = Math.max(0, list.findIndex((t) => t.uri === track.uri));
    const ctxLabel = contextLabelFromMeta(contextMeta, list, track);
    if (state.zone === "local") {
      state.localQueue = [...list];
      state.localIndex = idx;
      state.localContext = ctxLabel;
      startLocalTrack(track);
      loadQueue();
      return;
    }
    let req;
    if (contextMeta?.type === "album") {
      req = transport({ action: "play_album", album: contextMeta.album, album_artist: contextMeta.album_artist || "", start_index: idx, context_label: ctxLabel });
    } else if (contextMeta?.type === "artist") {
      req = transport({ action: "play_artist", artist: contextMeta.name, start_index: idx, context_label: ctxLabel });
    } else if (contextMeta?.type === "playlist") {
      req = transport({ action: "play_playlist", name: contextMeta.name, start_index: idx, context_label: ctxLabel });
    } else if (list.length > 1) {
      req = transport({ action: "play_uris", uris: list.map((t) => t.uri), start_index: idx, context_label: ctxLabel });
    } else {
      req = transport({ action: "play_uri", uri: track.uri, context_label: ctxLabel });
    }
    req.then(() => {
      toast(`Đang phát (${idx + 1}/${list.length}): ${track.title}`);
      loadQueue();
    }).catch((e) => toast(e.message));
  }

  function enqueueLocalTracks(tracks, msg) {
    const list = (tracks || []).filter(Boolean);
    if (!list.length) return toast("Không có bài hát để thêm vào hàng đợi.");
    if (!Array.isArray(state.localQueue)) state.localQueue = [];
    state.localQueue.push(...list);
    if (!state.localContext) state.localContext = "Hàng đợi máy này";
    saveLocalPlaybackState();
    loadQueue();
    toast(msg);
  }

  async function startLocalTrack(track, opts = {}) {
    if (!track) return;
    state.localTrack = track;
    updatePlayerUI();
    if (track.is_iso && track.iso_dst) {
      toast("SACD ISO nén DST: đã tách danh sách & thời lượng; cần giải nén sang DSF hoặc chọn DAC.");
      return;
    }
    let audioSrc = "";
    const u = String(track.uri || "");
    if (track.proxy_url) {
      audioSrc = track.proxy_url;
    } else if (track.play_ref) {
      try {
        if (!opts.isRestore) toast(`Đang tải luồng máy này: ${track.title}...`);
        const res = await apiPost("/relax-api/streaming/resolve", track.play_ref);
        const r = res.resolved || {};
        track.proxy_url = r.proxy_url || "";
        track.duration = track.duration || r.duration || 0;
        track.cover_url = track.cover_url || r.cover_url || "";
        audioSrc = track.proxy_url || r.stream_url || "";
      } catch (e) {
        if (!opts.isRestore) toast(`Không nạp được luồng: ${e.message}`);
        return;
      }
    } else if (u.startsWith("http://") || u.startsWith("https://")) {
      try {
        const res = await apiPost("/relax-api/streaming/resolve", { url: u });
        audioSrc = res.resolved?.proxy_url || u;
      } catch {
        audioSrc = u;
      }
    } else if (track.is_cue && track.cue_source_uri) {
      audioSrc = `/relax-api/stream?uri=${encodeURIComponent(track.cue_source_uri)}`;
    } else {
      audioSrc = `/relax-api/stream?uri=${encodeURIComponent(u)}`;
    }
    if (!audioSrc) return toast("Không tìm thấy luồng âm thanh để phát.");

    const cueStart = track.is_cue ? Math.max(0, Number(track.cue_start || 0)) : 0;
    const targetSeek = cueStart + Math.max(0, Number(opts.seekTime || 0));
    const sameSrc = (() => {
      try {
        const curUrl = localAudio.currentSrc ? new URL(localAudio.currentSrc) : null;
        const nextUrl = new URL(audioSrc, window.location.origin);
        return Boolean(curUrl && curUrl.pathname === nextUrl.pathname && curUrl.search === nextUrl.search);
      } catch {
        return false;
      }
    })();

    if (sameSrc && localAudio.readyState >= 1) {
      localAudio.currentTime = targetSeek;
    } else {
      localAudio.src = audioSrc;
      if (targetSeek > 0) {
        const onMeta = () => {
          if (!Number.isFinite(localAudio.duration) || targetSeek < localAudio.duration) {
            localAudio.currentTime = targetSeek;
          }
          updatePlayerUI();
        };
        localAudio.addEventListener("loadedmetadata", onMeta, { once: true });
      }
    }
    if (track.proxy_url && track.play_ref && !opts._retried) {
      const onErrRetry = () => {
        if (state.localTrack !== track) return;
        track.proxy_url = "";
        startLocalTrack(track, { ...opts, _retried: true });
      };
      localAudio.addEventListener("error", onErrRetry, { once: true });
    }
    if (opts.autoPlay !== false) {
      localAudio.play().catch((e) => {
        if (opts.isRestore) {
          toast(`Đã khôi phục "${track.title}" tại ${fmtTime(seekSec)} — bấm Play để nghe tiếp`);
        } else {
          toast(`Trình duyệt chưa cho phát: ${e.message}`);
        }
      });
    }
    const artSrc = track.cover_url || (u && !u.startsWith("http") && !u.startsWith("stream://") ? coverUrl({ uri: u }) : "");
    if ("mediaSession" in navigator) {
      try {
        navigator.mediaSession.metadata = new MediaMetadata({
          title: track.title || "RELAX Audio",
          artist: track.artist || "—",
          album: track.album || state.brandName || "RELAX",
          artwork: artSrc ? [{ src: artSrc, sizes: "512x512" }] : [],
        });
        navigator.mediaSession.setActionHandler("play", () => handleToggle());
        navigator.mediaSession.setActionHandler("pause", () => handleToggle());
        navigator.mediaSession.setActionHandler("previoustrack", () => handlePrev());
        navigator.mediaSession.setActionHandler("nexttrack", () => handleNext());
      } catch {}
    }
    if (!opts.isRestore) saveLocalPlaybackState(opts.autoPlay !== false);
    updatePlayerUI();
    sendPresence({
      track_title: track.title || "",
      track_artist: track.artist || "",
      playing: opts.autoPlay !== false,
    });
  }

  async function openTrackTagModal(uri) {
    if (uri.startsWith("http://") || uri.startsWith("https://") || uri.startsWith("stream://")) {
      const cur = state.zone === "local" ? state.localTrack : state.lastStatus?.mpd?.current;
      const body = $("tag-modal-body");
      body.replaceChildren();
      const dl = el("dl", "tag-kv-grid");
      [
        ["Tiêu đề luồng", cur?.title || "Stream Audio"],
        ["Kênh / Nghệ sĩ", cur?.artist || "—"],
        ["Nguồn", cur?.stream_source || "Stream URL"],
        ["Thông số", cur?.format?.label || "—"],
        ["Liên kết gốc", cur?.original_url || uri],
      ].forEach(([k, v]) => { dl.append(el("dt", "", k), el("dd", "", v)); });
      body.appendChild(dl);
      $("tag-modal-overlay").hidden = false;
      return;
    }
    try {
      const data = await apiGet(`/relax-api/track-info?uri=${encodeURIComponent(uri)}`);
      const t = data.track;
      const body = $("tag-modal-body");
      body.replaceChildren();
      const dl = el("dl", "tag-kv-grid");
      const mqaTxt = t.audio_badge?.is_mqa
        ? `${t.audio_badge.mqa_type}${t.audio_badge.mqa_orig_rate ? ` (${(t.audio_badge.mqa_orig_rate / 1000).toFixed(1).replace(/\.0$/, "")} kHz gốc)` : ""}`
        : "Không (PCM / DSD nguyên bản)";
      const rows = [
        ["Tên bài hát (Title)", t.title],
        ["Nghệ sĩ (Artist)", t.artist || "—"],
        ["Album Artist", t.album_artist || "—"],
        ["Album", t.album || "—"],
        ["Đĩa / Track", `${t.disc || (t.disc_num || "1")} / ${t.track || (t.track_num || "—")}`],
        ["Năm / Ngày", t.date || (t.year ? String(t.year) : "—")],
        ["Thể loại (Genre)", t.genre || "—"],
        ["Nhạc sĩ / Biểu diễn", [t.composer, t.performer, t.conductor].filter(Boolean).join(" • ") || "—"],
        ["Hãng đĩa (Label)", t.label || "—"],
        ["Codec & Phân tích", `${t.audio_badge?.codec || t.ext.replace(".", "").toUpperCase()} • ${t.format?.label || "—"} (${t.format?.tier || "—"})`],
        ["Chứng thực MQA", mqaTxt],
        ["Toàn vẹn tệp", t.corrupt ? "CẢNH BÁO: Tệp 0-byte hoặc header lỗi" : "OK (Đọc header hợp lệ)"],
        ["Dung lượng / Bitrate", `${fmtBytes(t.size_bytes)} • ${t.bitrate_kbps ? `${t.bitrate_kbps} kbps` : "—"}`],
        ["Nguồn ID-Tag", t.tag_source === "cue" ? `CUE Sheet (${fmtTime(t.cue_start || 0)} – ${fmtTime(t.cue_end || 0)})` : (t.tag_source === "sacd_iso" ? "SACD ISO (ScarletBook TOC)" : (t.tag_source === "embedded" ? "Embedded Tag chuẩn" : "Suy luận thông minh từ tên file/thư mục"))],
        ["ReplayGain", [t.replaygain_track, t.replaygain_album].filter(Boolean).join(" / ") || "Không có (Tắt khi Bit-Perfect)"],
        ["Đường dẫn (URI)", t.uri],
      ];
      rows.forEach(([k, v]) => {
        dl.appendChild(el("dt", "", k));
        dl.appendChild(el("dd", "", v));
      });
      body.appendChild(dl);

      const actRow = el("div", "folder-toolbar");
      const addQ = el("button", "btn btn-secondary btn-sm", "+ Thêm hàng đợi");
      addQ.type = "button";
      addQ.onclick = () => {
        if (state.zone === "local") {
          enqueueLocalTracks([t], "Đã thêm vào hàng đợi");
          return;
        }
        transport({ action: "enqueue_uri", uri: t.uri }).then(() => { toast("Đã thêm vào hàng đợi"); loadQueue(); }).catch((e) => toast(e.message));
      };
      const addPl = el("button", `btn btn-primary btn-sm${state.isAdmin ? "" : " admin-only"}`, "+ Lưu vào Playlist");
      addPl.type = "button";
      addPl.onclick = () => promptAddToPlaylist([t.uri]);
      const metaBtn = el("button", "btn btn-secondary btn-sm", "Tra cứu Online (Free DB)");
      metaBtn.type = "button";
      metaBtn.onclick = async () => {
        metaBtn.disabled = true;
        metaBtn.textContent = "Đang tra cứu...";
        try {
          const qs = new URLSearchParams({
            title: t.title || "",
            artist: t.artist || t.album_artist || "",
            album: t.album || "",
          });
          const m = await apiGet(`/relax-api/metadata/track?${qs.toString()}`);
          if (!m.found) {
            toast("Không tìm thấy thêm thông tin khớp trên MusicBrainz / Deezer / iTunes.");
            return;
          }
          [
            ["Online Album", m.album],
            ["Online Hãng đĩa", m.label],
            ["Online Phát hành", m.release_date],
            ["Online Thể loại", m.genre],
            ["MusicBrainz ID", m.mbid],
            ["Nguồn đối chiếu", m.source],
          ].forEach(([k, v]) => {
            if (v) {
              dl.appendChild(el("dt", "", k));
              dl.appendChild(el("dd", "", v));
            }
          });
          metaBtn.textContent = "Đã tra cứu";
        } catch (err) {
          toast(err.message);
          metaBtn.disabled = false;
          metaBtn.textContent = "Tra cứu Online (Free DB)";
        }
      };
      actRow.append(addQ, addPl, metaBtn);
      body.appendChild(actRow);
      $("tag-modal-overlay").hidden = false;
    } catch (e) {
      toast(`Không đọc được ID-Tag: ${e.message}`);
    }
  }

  async function promptAddToPlaylist(uris) {
    const name = window.prompt("Nhập tên Playlist muốn thêm vào (sẽ tạo mới nếu chưa có):");
    if (!name || !name.trim()) return;
    try {
      await transport({ action: "add_to_playlist", name: name.trim(), uris });
      toast(`Đã thêm ${uris.length} bài vào Playlist "${name.trim()}"`);
      if (state.view === "library" && state.libTab === "playlists") loadPlaylists();
    } catch (e) {
      toast(e.message);
    }
  }

  function attachLazyTileImage(art, placeholder, src) {
    const img = document.createElement("img");
    img.className = "tile-single is-loading"; img.alt = ""; img.loading = "lazy";
    img.onload = () => { img.classList.remove("is-loading"); placeholder.remove(); };
    img.onerror = () => img.remove();
    img.src = src;
    art.appendChild(img);
  }

  function buildFolderTile(f, useMosaic = true) {
    const tile = el("div", "folder-tile");
    tile.setAttribute("role", "button");
    tile.setAttribute("tabindex", "0");

    const art = el("div", "tile-art");
    const placeholder = el("div", "tile-placeholder");
    placeholder.appendChild(ICONS.music());
    art.appendChild(placeholder);

    const fab = el("button", "tile-play-fab");
    fab.type = "button";
    fab.title = `Phát thư mục ${f.name}`;
    fab.setAttribute("aria-label", `Phát thư mục ${f.name}`);
    fab.appendChild(ICONS.play());
    fab.onclick = (ev) => {
      ev.stopPropagation();
      playFolderAction(f.path, false, f.name);
    };
    art.appendChild(fab);

    if (useMosaic) {
      apiGet(`/relax-api/folder-mosaic?path=${encodeURIComponent(f.path)}`)
        .then((res) => {
          const uris = res.uris || [];
          if (!uris.length) return;
          if (uris.length >= 4) {
            const m = el("div", "tile-mosaic");
            uris.slice(0, 4).forEach((u) => {
              const img = document.createElement("img");
              img.alt = ""; img.loading = "lazy";
              img.onerror = () => { img.style.visibility = "hidden"; };
              img.src = coverUrl({ uri: u });
              m.appendChild(img);
            });
            placeholder.replaceWith(m);
          } else {
            attachLazyTileImage(art, placeholder, coverUrl({ uri: uris[0] }));
          }
        })
        .catch(() => {});
    } else {
      attachLazyTileImage(art, placeholder, coverUrl({ uri: f.path }));
    }

    tile.appendChild(art);
    tile.appendChild(el("div", "tile-title", f.name));
    tile.onclick = () => { state.folderPath = f.path; switchView("folders"); };
    tile.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tile.click(); } };
    return tile;
  }

  function renderTrackTable(tbody, tracks, contextList = null, contextMeta = null) {
    tbody.replaceChildren();
    const discSet = new Set(tracks.map((t) => t.disc_num).filter((d) => d !== null && d !== undefined));
    const showDiscHeaders = discSet.size > 1 && state.folderSort === "track";
    let lastDisc = null;

    tracks.forEach((t, i) => {
      if (showDiscHeaders && t.disc_num && t.disc_num !== lastDisc) {
        lastDisc = t.disc_num;
        const dtr = el("tr", "disc-sep-row");
        const dtd = el("td", "", `Đĩa / Disc ${t.disc_num}`);
        dtd.colSpan = 6;
        dtr.appendChild(dtd);
        tbody.appendChild(dtr);
      }

      const tr = el("tr");
      const active = (state.zone === "dac" && state.lastStatus?.mpd?.current?.uri === t.uri)
        || (state.zone === "local" && state.localTrack?.uri === t.uri);
      if (active) tr.classList.add("is-playing");

      tr.appendChild(el("td", "col-num mono", t.track_num || (i + 1)));

      const titleTd = el("td");
      titleTd.appendChild(el("div", "track-main", t.corrupt ? `[Lỗi tệp] ${t.title}` : t.title));
      const subParts = [];
      if (t.artist) subParts.push(t.artist);
      if (t.year) subParts.push(String(t.year));
      if (t.genre) subParts.push(t.genre);
      if (t.album && window.innerWidth <= 1460) subParts.push(t.album);
      if (subParts.length) titleTd.appendChild(el("div", "track-artist", subParts.join(" • ")));
      tr.appendChild(titleTd);

      tr.appendChild(el("td", "col-album", t.album || "—"));

      const fmtTd = el("td", "col-fmt");
      const stack = el("span", "fmt-stack");
      const tier = t.format?.tier || "LOSSLESS";
      const isDsd = tier === "DSD";
      const isHires = tier === "HI-RES";
      const extLabel = (t.ext || "").replace(".", "").toUpperCase();
      const badgeTxt = t.audio_badge?.spec_short || t.format?.badge || extLabel || "—";
      const combinedBadge = (extLabel && badgeTxt && !badgeTxt.toUpperCase().startsWith(extLabel.toUpperCase()))
        ? `${extLabel} ${badgeTxt}`
        : badgeTxt;
      stack.appendChild(el("span", `fmt-badge${isDsd ? " is-dsd" : (isHires ? " is-hires" : "")}`, combinedBadge));
      const bSlot = el("span", "badge-slot");
      renderAudioBadges(bSlot, t, true);
      if (bSlot.children.length) stack.appendChild(bSlot);
      fmtTd.appendChild(stack);
      tr.appendChild(fmtTd);

      tr.appendChild(el("td", "col-dur mono", fmtTime(t.duration)));

      const actTd = el("td", "col-act");
      const infoBtn = el("button", "mini-btn");
      infoBtn.type = "button";
      infoBtn.title = "Xem ID-Tag & Thông số kỹ thuật";
      infoBtn.setAttribute("aria-label", `Thông tin ${t.title}`);
      infoBtn.appendChild(ICONS.info());
      infoBtn.onclick = (ev) => { ev.stopPropagation(); openTrackTagModal(t.uri); };

      const qBtn = el("button", "mini-btn", "+");
      qBtn.type = "button";
      qBtn.title = "Thêm vào hàng đợi";
      qBtn.setAttribute("aria-label", `Thêm ${t.title} vào hàng đợi`);
      qBtn.onclick = (ev) => {
        ev.stopPropagation();
        if (state.zone === "local") {
          enqueueLocalTracks([t], `Đã thêm: ${t.title}`);
          return;
        }
        transport({ action: "enqueue_uri", uri: t.uri })
          .then(() => { toast(`Đã thêm: ${t.title}`); loadQueue(); })
          .catch((e) => toast(e.message));
      };
      actTd.append(infoBtn, qBtn);
      tr.appendChild(actTd);

      tr.onclick = () => playTrack(t, contextList || tracks, contextMeta);
      tbody.appendChild(tr);
    });
  }

  function renderRailAndTree() {
    const rail = $("rail-folders");
    const drawerF = $("drawer-folders");
    rail.replaceChildren();
    if (drawerF) drawerF.replaceChildren();

    const curTop = state.folderPath.split("/")[0] || "";
    state.rootFolders.forEach((f) => {
      const rb = el("button", `rail-folder-btn${state.view === "folders" && curTop === f.path ? " active" : ""}`);
      rb.type = "button";
      rb.appendChild(ICONS.folder());
      rb.appendChild(el("span", "", f.name));
      rb.onclick = () => { state.folderPath = f.path; switchView("folders"); };
      rail.appendChild(rb);

      if (drawerF) {
        const db = el("button", `rail-folder-btn${state.view === "folders" && curTop === f.path ? " active" : ""}`);
        db.type = "button";
        db.appendChild(ICONS.folder());
        db.appendChild(el("span", "", f.name));
        db.onclick = () => { state.folderPath = f.path; switchView("folders"); };
        drawerF.appendChild(db);
      }
    });
  }

  function renderFilteredFolderTracks() {
    const list = state.folderTracks.filter((t) => {
      if (state.folderFmt === "all") return true;
      if (state.folderFmt === "hires") return Boolean(t.audio_badge?.is_hires || ["HI-RES", "DSD"].includes(t.format?.tier));
      if (state.folderFmt === "lossless") return ["LOSSLESS", "HI-RES", "DSD"].includes(t.format?.tier);
      if (state.folderFmt === ".dsf") return [".dsf", ".dff"].includes((t.ext || "").toLowerCase());
      return (t.ext || "").toLowerCase() === state.folderFmt;
    });
    const wrap = $("folder-tracks-wrap");
    wrap.hidden = list.length === 0;
    renderTrackTable($("folder-tracks-body"), list, list, { type: "folder", path: state.folderPath });
  }

  function playFolderAction(path, shuffle = false, label = "") {
    if (!path) return;
    const ctxLabel = `Thư mục: ${label || path.split("/").pop() || path}`;
    if (state.zone === "local") {
      const qs = new URLSearchParams({ path, sort: state.folderSort, recursive: "1" });
      apiGet(`/relax-api/folders?${qs.toString()}`).then((data) => {
        let list = data.tracks || [];
        if (!list.length) return toast("Thư mục này chưa có file nhạc.");
        if (shuffle) list = [...list].sort(() => Math.random() - 0.5);
        playTrack(list[0], list, { type: "folder", path, label: ctxLabel });
      }).catch((e) => toast(e.message));
      return;
    }
    toast(shuffle ? `Đang trộn ngẫu nhiên ${ctxLabel}...` : `Đang chuyển sang ${ctxLabel}`);
    transport({ action: "play_folder", path, shuffle, context_label: ctxLabel })
      .then(() => { loadQueue(); })
      .catch((e) => toast(`Không chuyển được thư mục: ${e.message}`));
  }

  async function loadFolder(path, keepRecursive = false) {
    if (path !== state.folderPath && !keepRecursive) {
      state.folderRecursive = false;
    }
    state.folderPath = path;
    state.folderFmt = "all";
    document.querySelectorAll("#folder-filter-bar .filter-pill").forEach((p) => p.classList.toggle("active", p.dataset.fmt === "all"));

    const bc = $("breadcrumbs");
    bc.replaceChildren();
    const rootBtn = el("button", `crumb${!path ? " current" : ""}`, "Thư mục gốc");
    rootBtn.type = "button";
    rootBtn.onclick = () => loadFolder("");
    bc.appendChild(rootBtn);
    const parts = path ? path.split("/").filter(Boolean) : [];
    let acc = "";
    parts.forEach((p, idx) => {
      acc = acc ? `${acc}/${p}` : p;
      const target = acc;
      bc.appendChild(el("span", "crumb-sep", "/"));
      const btn = el("button", `crumb${idx === parts.length - 1 ? " current" : ""}`, p);
      btn.type = "button";
      btn.onclick = () => loadFolder(target);
      bc.appendChild(btn);
    });

    $("btn-folder-recursive").hidden = !path;
    $("btn-folder-recursive").textContent = state.folderRecursive ? "Hiện theo từng thư mục" : "Xem tất cả bài con";
    $("btn-play-folder").hidden = !path;
    $("btn-shuffle-folder").hidden = !path;
    $("btn-enqueue-folder").hidden = !path;
    renderRailAndTree();

    const sub = $("folder-subdirs");
    sub.classList.toggle("is-list", state.folderMode === "list");
    sub.replaceChildren(el("div", "empty-state", state.folderRecursive ? "Đang quét sâu toàn bộ thư mục con..." : "Đang tải nội dung thư mục..."));
    $("folder-tracks-wrap").hidden = true;
    $("folder-filter-bar").hidden = true;
    $("folder-summary-strip").hidden = true;

    try {
      const qs = new URLSearchParams({ path, sort: state.folderSort, recursive: state.folderRecursive ? "1" : "0" });
      const data = await apiGet(`/relax-api/folders?${qs.toString()}`);
      sub.replaceChildren();
      state.currentSubfolders = data.folders || [];
      if (!path) {
        state.rootFolders = data.folders || [];
        const homeGrid = $("home-folder-grid");
        homeGrid.replaceChildren();
        if (state.rootFolders.length) {
          state.rootFolders.forEach((f) => homeGrid.appendChild(buildFolderTile(f, true)));
        } else {
          homeGrid.appendChild(el("div", "empty-state", "Chưa có ổ nhạc USB/SSD nào được gắn vào kho."));
        }
      }
      renderRailAndTree();

      (data.folders || []).forEach((f) => sub.appendChild(buildFolderTile(f, state.folderMode !== "list")));
      state.folderTracks = data.tracks || [];
      const sum = data.summary || {};
      if (sum.track_count || sum.subfolder_count) {
        const strip = $("folder-summary-strip");
        strip.replaceChildren();
        const fmtTxt = Object.entries(sum.formats || {}).map(([k, v]) => `${k}: ${v}`).join(" • ");
        const partsSummary = [];
        if (sum.subfolder_count) partsSummary.push(`${sum.subfolder_count} thư mục con`);
        if (sum.track_count) partsSummary.push(`${sum.track_count} bài (${fmtTime(sum.total_duration)})`);
        const tiers = [];
        if (sum.hires_count) tiers.push(`Hi-Res: ${sum.hires_count}`);
        if (sum.mqa_count) tiers.push(`MQA: ${sum.mqa_count}`);
        if (sum.dsd_count) tiers.push(`DSD: ${sum.dsd_count}`);
        if (sum.lossless_count) tiers.push(`Lossless: ${sum.lossless_count}`);
        if (sum.lossy_count) tiers.push(`Lossy: ${sum.lossy_count}`);
        if (sum.corrupt_count) tiers.push(`Lỗi tệp: ${sum.corrupt_count}`);
        if (tiers.length) partsSummary.push(tiers.join(" • "));
        if (fmtTxt) partsSummary.push(fmtTxt);
        strip.appendChild(el("span", "", partsSummary.join("  |  ")));
        strip.hidden = false;
      }
      $("folder-filter-bar").hidden = state.folderTracks.length < 2;
      renderFilteredFolderTracks();
      if (!(data.folders || []).length && !state.folderTracks.length) {
        sub.appendChild(el("div", "empty-state", "Thư mục này chưa có thư mục con hoặc tệp nhạc hỗ trợ."));
      }
    } catch (e) {
      sub.replaceChildren();
      if (e.message !== "AUTH_REQUIRED") toast(`Lỗi tải thư mục: ${e.message}`);
    }
  }

  function buildAlbumTile(a) {
    const tile = el("div", "album-tile");
    tile.setAttribute("role", "button");
    tile.setAttribute("tabindex", "0");
    const art = el("div", "tile-art");
    const ph = el("div", "tile-placeholder");
    ph.appendChild(ICONS.music());
    art.appendChild(ph);
    attachLazyTileImage(art, ph, coverUrl({ uri: a.cover_uri || "", album: a.album, artist: a.album_artist }));
    const fab = el("button", "tile-play-fab");
    fab.type = "button";
    fab.title = `Phát album ${a.album}`;
    fab.appendChild(ICONS.play());
    fab.onclick = (ev) => {
      ev.stopPropagation();
      if (state.zone === "local") {
        apiGet(`/relax-api/album?name=${encodeURIComponent(a.album)}&artist=${encodeURIComponent(a.album_artist || "")}`)
          .then((data) => {
            const tracks = data.tracks || [];
            if (!tracks.length) return toast("Album này chưa có bài hát.");
            playTrack(tracks[0], tracks, { type: "album", album: a.album, album_artist: a.album_artist, label: `Album: ${a.album}` });
            toast(`Đang phát album: ${a.album}`);
          })
          .catch((e) => toast(e.message));
        return;
      }
      transport({ action: "play_album", album: a.album, album_artist: a.album_artist })
        .then(() => { toast(`Đang phát album: ${a.album}`); loadQueue(); })
        .catch((e) => toast(e.message));
    };
    art.appendChild(fab);
    tile.appendChild(art);
    tile.appendChild(el("div", "tile-title", a.album));
    tile.appendChild(el("div", "tile-sub", a.album_artist || "Nhiều nghệ sĩ"));
    tile.onclick = () => {
      if (state.view !== "library" || state.libTab !== "albums") {
        state.libTab = "albums";
        switchView("library");
      }
      openAlbumDetail(a.album, a.album_artist);
    };
    tile.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); tile.click(); } };
    return tile;
  }

  let albumReqSeq = 0;
  async function loadAlbums(reset = false) {
    const seq = ++albumReqSeq;
    const reqOffset = reset ? 0 : state.albumOffset;
    if (reset) {
      state.albumOffset = 0;
      $("album-grid").replaceChildren();
      $("album-detail").hidden = true;
      $("album-load-more").hidden = true;
    }
    try {
      const qs = new URLSearchParams({ offset: String(reqOffset), limit: "48", q: state.libFilter });
      const data = await apiGet(`/relax-api/albums?${qs.toString()}`);
      if (seq !== albumReqSeq) return;
      state.albumTotal = data.total || 0;
      const grid = $("album-grid");
      if (reset && !data.items.length) {
        grid.appendChild(el("div", "empty-state", "Không tìm thấy album phù hợp."));
      } else {
        data.items.forEach((a) => grid.appendChild(buildAlbumTile(a)));
      }
      if (reset && !state.libFilter && !$("home-album-grid").querySelector(".album-tile")) {
        $("home-album-grid").replaceChildren();
        if (data.items.length) {
          data.items.slice(0, 10).forEach((a) => $("home-album-grid").appendChild(buildAlbumTile(a)));
        } else {
          $("home-album-grid").appendChild(el("div", "empty-state", "Chưa có album trong thư viện."));
        }
      }
      state.albumOffset = reqOffset + data.items.length;
      $("album-load-more").hidden = state.albumOffset >= state.albumTotal;
    } catch (e) {
      if (seq === albumReqSeq && e.message !== "AUTH_REQUIRED") toast(`Lỗi tải album: ${e.message}`);
    }
  }

  async function openAlbumDetail(album, artist) {
    const det = $("album-detail");
    det.hidden = false;
    det.replaceChildren(el("div", "tile-sub", "Đang tải danh sách bài..."));
    try {
      const data = await apiGet(`/relax-api/album?name=${encodeURIComponent(album)}&artist=${encodeURIComponent(artist || "")}`);
      det.replaceChildren();
      const hero = el("div", "album-detail-hero");
      const thumb = el("div", "album-detail-thumb");
      const img = document.createElement("img");
      img.alt = album; img.src = coverUrl({ album, artist });
      img.onerror = () => img.remove();
      thumb.appendChild(img);

      const meta = el("div", "album-detail-meta");
      meta.appendChild(el("h2", "", album));
      const subEl = el("div", "tile-sub", `${artist || "Nhiều nghệ sĩ"} • ${data.tracks.length} bài hát`);
      const extraMetaEl = el("div", "tile-sub");
      extraMetaEl.hidden = true;
      meta.append(subEl, extraMetaEl);
      apiGet(`/relax-api/metadata/album?name=${encodeURIComponent(album)}&artist=${encodeURIComponent(artist || "")}`)
        .then((am) => {
          if (!am?.found) return;
          const parts = [am.label, am.release_date, am.genre, am.source ? `(${am.source})` : ""].filter(Boolean);
          if (parts.length) {
            extraMetaEl.textContent = parts.join(" • ");
            extraMetaEl.hidden = false;
          }
        })
        .catch(() => {});

      const btns = el("div", "folder-toolbar");
      const pBtn = el("button", "btn btn-primary btn-sm", "Phát album");
      pBtn.type = "button";
      pBtn.onclick = () => {
        if (state.zone === "local") {
          if (!data.tracks.length) return toast("Album này chưa có bài hát.");
          playTrack(data.tracks[0], data.tracks, { type: "album", album, album_artist: artist, label: `Album: ${album}` });
          return;
        }
        transport({ action: "play_album", album, album_artist: artist, context_label: `Album: ${album}` }).then(() => loadQueue()).catch((e) => toast(e.message));
      };
      const qBtn = el("button", "btn btn-secondary btn-sm", "Thêm hàng đợi");
      qBtn.type = "button";
      qBtn.onclick = () => {
        if (state.zone === "local") {
          enqueueLocalTracks(data.tracks, "Đã thêm album vào hàng đợi");
          return;
        }
        transport({ action: "enqueue_album", album, album_artist: artist }).then(() => { toast("Đã thêm album vào hàng đợi"); loadQueue(); }).catch((e) => toast(e.message));
      };
      const cBtn = el("button", "btn btn-secondary btn-sm", "Đóng");
      cBtn.type = "button";
      cBtn.onclick = () => { det.hidden = true; };
      btns.append(pBtn, qBtn, cBtn);

      hero.append(thumb, meta, btns);
      det.appendChild(hero);

      const wrap = el("div", "table-wrap");
      const tbl = el("table", "track-table");
      const tbody = el("tbody");
      renderTrackTable(tbody, data.tracks, data.tracks, { type: "album", album, album_artist: artist });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      det.appendChild(wrap);
      det.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      if (e.message !== "AUTH_REQUIRED") det.replaceChildren(el("div", "tile-sub", e.message));
    }
  }

  let artistReqSeq = 0;
  async function loadArtists(reset = false) {
    const seq = ++artistReqSeq;
    const reqOffset = reset ? 0 : state.artistOffset;
    if (reset) {
      state.artistOffset = 0;
      $("artist-grid").replaceChildren();
      $("artist-detail").hidden = true;
      $("artist-load-more").hidden = true;
    }
    try {
      const qs = new URLSearchParams({ offset: String(reqOffset), limit: "60", q: state.libFilter });
      const data = await apiGet(`/relax-api/artists?${qs.toString()}`);
      if (seq !== artistReqSeq) return;
      state.artistTotal = data.total || 0;
      const grid = $("artist-grid");
      if (reset && !data.items.length) {
        grid.appendChild(el("div", "empty-state", "Chưa có dữ liệu nghệ sĩ trong kho nhạc."));
      }
      data.items.forEach((ar) => {
        const card = el("button", "artist-card");
        card.type = "button";
        const av = el("div", "artist-avatar");
        const fallback = el("span", "", ar.name.slice(0, 1).toUpperCase());
        av.appendChild(fallback);
        const img = document.createElement("img");
        img.alt = ar.name;
        img.loading = "lazy";
        img.onload = () => { img.classList.add("is-ready"); fallback.hidden = true; };
        img.onerror = () => img.remove();
        img.src = coverUrl({ uri: ar.cover_uri || "", artist: ar.name, prefer: "artist" });
        av.appendChild(img);
        card.appendChild(av);
        card.appendChild(el("div", "tile-title", ar.name));
        card.onclick = () => openArtistDetail(ar.name);
        grid.appendChild(card);
      });
      state.artistOffset = reqOffset + data.items.length;
      $("artist-load-more").hidden = state.artistOffset >= state.artistTotal;
    } catch (e) {
      if (seq === artistReqSeq && e.message !== "AUTH_REQUIRED") toast(`Lỗi tải nghệ sĩ: ${e.message}`);
    }
  }

  async function openArtistDetail(name) {
    const det = $("artist-detail");
    det.hidden = false;
    det.replaceChildren(el("div", "tile-sub", "Đang tải nghệ sĩ..."));
    try {
      const data = await apiGet(`/relax-api/artist?name=${encodeURIComponent(name)}`);
      det.replaceChildren();
      const head = el("div", "album-detail-hero");
      const thumb = el("div", "album-detail-thumb");
      const artSrc = coverUrl({ uri: data.cover_uri || (data.tracks?.[0]?.uri || ""), artist: data.artist || name, prefer: "artist" });
      const img = document.createElement("img");
      img.alt = data.artist || name;
      img.src = artSrc;
      img.onerror = () => img.remove();
      thumb.appendChild(img);
      const meta = el("div", "album-detail-meta");
      meta.appendChild(el("h2", "", `${data.artist} (${data.tracks.length} bài)`));
      meta.appendChild(el("div", "tile-sub", `${(data.albums || []).length} album`));
      const btns = el("div", "folder-toolbar");
      const pAll = el("button", "btn btn-primary btn-sm", "Phát tất cả");
      pAll.type = "button";
      pAll.onclick = () => { if ((data.tracks || []).length) playTrack(data.tracks[0], data.tracks, { type: "artist", name }); else toast("Nghệ sĩ chưa có bài hát."); };
      const cl = el("button", "btn btn-secondary btn-sm", "Đóng");
      cl.type = "button";
      cl.onclick = () => { det.hidden = true; };
      btns.append(pAll, cl);
      head.append(thumb, meta, btns);
      det.appendChild(head);

      const bioBox = el("div", "artist-bio-card");
      bioBox.hidden = true;
      det.appendChild(bioBox);
      const renderArtistBio = (am) => {
        if (!am || (!am.bio && !am.country && !am.active_years && !am.mbid)) {
          bioBox.hidden = true;
          return;
        }
        bioBox.hidden = false;
        bioBox.replaceChildren();
        const bHead = el("div", "artist-bio-head");
        const bMeta = el("div", "artist-bio-meta");
        if (am.country) bMeta.appendChild(el("span", "spec-chip", am.country));
        if (am.active_years) bMeta.appendChild(el("span", "spec-chip", am.active_years));
        if (am.artist_type) bMeta.appendChild(el("span", "spec-chip is-muted", am.artist_type));
        const refBtn = el("button", "see-all-link", "↻ Làm mới");
        refBtn.type = "button";
        refBtn.onclick = () => {
          refBtn.textContent = "Đang tải...";
          apiGet(`/relax-api/metadata/artist?name=${encodeURIComponent(data.artist || name)}&refresh=1`)
            .then((fresh) => {
              renderArtistBio(fresh);
              if (fresh?.has_image) {
                img.src = `${coverUrl({ uri: data.cover_uri || "", artist: data.artist || name, prefer: "artist" })}&t=${Date.now()}`;
              }
            })
            .catch(() => { refBtn.textContent = "↻ Làm mới"; });
        };
        bHead.append(bMeta, refBtn);
        bioBox.appendChild(bHead);
        if (am.bio) bioBox.appendChild(el("p", "artist-bio-text", am.bio));
        const foot = el("div", "artist-bio-foot");
        foot.appendChild(el("span", "", am.source ? `Nguồn: ${am.source}${am.cached ? " • Đã cache" : ""}` : ""));
        if (am.wiki_url) {
          const a = el("a", "see-all-link", "Xem Wikipedia →");
          a.href = am.wiki_url;
          a.target = "_blank";
          a.rel = "noopener";
          foot.appendChild(a);
        }
        bioBox.appendChild(foot);
      };
      apiGet(`/relax-api/metadata/artist?name=${encodeURIComponent(data.artist || name)}`)
        .then(renderArtistBio)
        .catch(() => {});

      const wrap = el("div", "table-wrap");
      const tbl = el("table", "track-table");
      const tbody = el("tbody");
      renderTrackTable(tbody, data.tracks, data.tracks, { type: "artist", name });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      det.appendChild(wrap);
      det.scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      det.replaceChildren(el("div", "tile-sub", e.message));
    }
  }

  async function loadPlaylists() {
    const grid = $("playlist-grid");
    grid.replaceChildren();
    try {
      const data = await apiGet("/relax-api/playlists");
      const items = data.items || [];
      if (!items.length) {
        grid.appendChild(el("div", "empty-state", "Chưa có Playlist nào. Thêm bài vào hàng đợi rồi lưu thành Playlist mới."));
        return;
      }
      items.forEach((pl) => {
        const card = el("div", "playlist-card");
        const left = el("div");
        left.appendChild(el("strong", "", pl.name));
        left.appendChild(el("div", "tile-sub", "MPD Playlist"));
        const btns = el("div", "folder-toolbar");
        const pBtn = el("button", "btn btn-primary btn-sm", "Phát");
        pBtn.type = "button";
        pBtn.onclick = (e) => {
          e.stopPropagation();
          if (state.zone === "local") {
            apiGet(`/relax-api/playlist?name=${encodeURIComponent(pl.name)}`)
              .then((data) => {
                const tracks = data.tracks || [];
                if (!tracks.length) return toast("Playlist này chưa có bài hát.");
                playTrack(tracks[0], tracks, { type: "playlist", name: pl.name });
                toast(`Đang phát playlist: ${pl.name}`);
              })
              .catch((err) => toast(err.message));
            return;
          }
          transport({ action: "play_playlist", name: pl.name, start_index: 0 }).then(() => { toast(`Đang phát playlist: ${pl.name}`); loadQueue(); }).catch((err) => toast(err.message));
        };
        const dBtn = el("button", "btn btn-danger-soft btn-sm", "Xóa");
        dBtn.type = "button";
        dBtn.onclick = (e) => {
          e.stopPropagation();
          transport({ action: "delete_playlist", name: pl.name }).then(() => { toast(`Đã xóa playlist: ${pl.name}`); loadPlaylists(); }).catch((err) => toast(err.message));
        };
        btns.append(pBtn, dBtn);
        card.append(left, btns);
        card.onclick = () => openPlaylistDetail(pl.name);
        grid.appendChild(card);
      });
    } catch (e) {
      if (e.message !== "AUTH_REQUIRED") toast(e.message);
    }
  }

  async function openPlaylistDetail(name) {
    const det = $("playlist-detail");
    det.hidden = false;
    det.replaceChildren(el("div", "tile-sub", "Đang tải playlist..."));
    try {
      const data = await apiGet(`/relax-api/playlist?name=${encodeURIComponent(name)}`);
      det.replaceChildren();
      const head = el("div", "folder-head");
      head.appendChild(el("h2", "", `Playlist: ${data.name} (${data.tracks.length} bài)`));
      const btns = el("div", "folder-toolbar");
      const pBtn = el("button", "btn btn-primary btn-sm", "Phát từ đầu");
      pBtn.type = "button";
      pBtn.onclick = () => {
        if (state.zone === "local") {
          if (!data.tracks.length) return toast("Playlist này chưa có bài hát.");
          playTrack(data.tracks[0], data.tracks, { type: "playlist", name: data.name });
          toast(`Đang phát playlist: ${data.name}`);
          return;
        }
        transport({ action: "play_playlist", name: data.name, start_index: 0 }).then(loadQueue).catch((err) => toast(err.message));
      };
      const qBtn = el("button", "btn btn-secondary btn-sm", "Thêm hàng đợi");
      qBtn.type = "button";
      qBtn.onclick = () => {
        if (state.zone === "local") {
          enqueueLocalTracks(data.tracks, "Đã thêm playlist vào hàng đợi");
          return;
        }
        transport({ action: "enqueue_playlist", name: data.name }).then(() => { toast("Đã thêm playlist vào hàng đợi"); loadQueue(); }).catch((err) => toast(err.message));
      };
      const cBtn = el("button", "btn btn-secondary btn-sm", "Đóng");
      cBtn.type = "button";
      cBtn.onclick = () => { det.hidden = true; };
      btns.append(pBtn, qBtn, cBtn);
      head.appendChild(btns);
      det.appendChild(head);

      const wrap = el("div", "table-wrap");
      const tbl = el("table", "track-table");
      const tbody = el("tbody");
      renderTrackTable(tbody, data.tracks, data.tracks, { type: "playlist", name: data.name });
      tbl.appendChild(tbody);
      wrap.appendChild(tbl);
      det.appendChild(wrap);
    } catch (e) {
      det.replaceChildren(el("div", "tile-sub", e.message));
    }
  }

  async function loadGenres() {
    const box = $("genre-chips");
    box.replaceChildren();
    try {
      const data = await apiGet("/relax-api/genres");
      const items = data.items || [];
      if (!items.length) {
        box.appendChild(el("div", "empty-state", "Chưa có thẻ Genre nào trong thư viện."));
        return;
      }
      items.forEach((g) => {
        const chip = el("button", "filter-pill", g.name);
        chip.type = "button";
        chip.onclick = async () => {
          document.querySelectorAll("#genre-chips .filter-pill").forEach((x) => x.classList.toggle("active", x === chip));
          const det = $("genre-detail");
          det.hidden = false;
          det.replaceChildren(el("div", "tile-sub", "Đang tải bài hát..."));
          const res = await apiGet(`/relax-api/genre?name=${encodeURIComponent(g.name)}`);
          det.replaceChildren();
          const head = el("div", "folder-head");
          head.appendChild(el("h2", "", `${g.name} (${res.tracks.length} bài)`));
          const pBtn = el("button", "btn btn-primary btn-sm", "Phát thể loại");
          pBtn.type = "button";
          pBtn.onclick = () => playTrack(res.tracks[0], res.tracks, { type: "genre", name: g.name });
          head.appendChild(pBtn);
          det.appendChild(head);
          const wrap = el("div", "table-wrap");
          const tbl = el("table", "track-table");
          const tbody = el("tbody");
          renderTrackTable(tbody, res.tracks, res.tracks, { type: "genre", name: g.name });
          tbl.appendChild(tbody);
          wrap.appendChild(tbl);
          det.appendChild(wrap);
        };
        box.appendChild(chip);
      });
    } catch {}
  }

  function applySearchScope() {
    const data = state.lastSearchData;
    if (!data) return;
    const hasEntities = Boolean(data.folders?.length || data.artists?.length || data.albums?.length);
    const tracks = data.tracks || [];
    const showFolders = hasEntities && (state.searchScope === "all" || state.searchScope === "folders");
    const showTracks = tracks.length > 0 && (state.searchScope === "all" || state.searchScope === "tracks");
    $("search-folders-block").hidden = !showFolders;
    $("search-tracks-head").hidden = !showTracks;
    $("search-tracks-wrap").hidden = !showTracks;
    $("search-empty").hidden = showFolders || showTracks;
    if (!showFolders && !showTracks) {
      $("search-empty").textContent = "Không tìm thấy kết quả khớp. Thử gõ tên bài hát, nghệ sĩ hoặc từ khóa không dấu (vd: bang kieu).";
    }
  }

  async function runSearch(query) {
    const q = (query ?? $("global-search-input").value).trim();
    if (!q) return;
    $("global-search-input").value = q;
    $("search-empty").hidden = false;
    $("search-empty").textContent = `Đang tìm "${q}"...`;
    try {
      const data = await apiGet(`/relax-api/search?q=${encodeURIComponent(q)}`);
      state.lastSearchData = data;
      const fGrid = $("search-folders");
      fGrid.replaceChildren();
      (data.artists || []).forEach((a) => {
        const card = el("button", "folder-tile");
        card.type = "button";
        const art = el("div", "tile-art");
        art.appendChild(el("span", "cmd-kind-tag", "Nghệ sĩ"));
        const body = el("div", "tile-body");
        body.appendChild(el("div", "tile-title", a.name));
        body.appendChild(el("div", "tile-sub", `${a.track_count || 0} bài hát`));
        card.append(art, body);
        card.onclick = () => { switchView("library"); switchLibTab("artists"); openArtistDetail(a.name); };
        fGrid.appendChild(card);
      });
      (data.albums || []).forEach((alb) => {
        const card = el("button", "folder-tile");
        card.type = "button";
        const art = el("div", "tile-art");
        if (alb.cover_uri) {
          const img = document.createElement("img");
          img.alt = alb.album; img.loading = "lazy";
          img.src = coverUrl({ uri: alb.cover_uri, album: alb.album, artist: alb.album_artist });
          img.onerror = () => img.remove();
          art.appendChild(img);
        }
        const body = el("div", "tile-body");
        body.appendChild(el("div", "tile-title", alb.album));
        body.appendChild(el("div", "tile-sub", `Album • ${alb.album_artist || "Nhiều nghệ sĩ"}`));
        card.append(art, body);
        card.onclick = () => { switchView("library"); switchLibTab("albums"); openAlbumDetail(alb.album, alb.album_artist); };
        fGrid.appendChild(card);
      });
      (data.folders || []).forEach((f) => fGrid.appendChild(buildFolderTile(f, true)));
      const tracks = data.tracks || [];
      $("search-count").textContent = `${tracks.length} bài hát`;
      $("btn-search-play-all").onclick = () => { if (tracks.length) playTrack(tracks[0], tracks, { type: "search", query: q }); };
      renderTrackTable($("search-results-body"), tracks, tracks, { type: "search", query: q });
      $("search-filter-bar").hidden = !(data.folders?.length || data.artists?.length || data.albums?.length || tracks.length);
      applySearchScope();
    } catch (e) {
      if (e.message !== "AUTH_REQUIRED") toast(e.message);
    }
  }

  function renderQueueItemsInto(container, items) {
    if (!container) return;
    container.replaceChildren();
    if (!items.length) {
      container.appendChild(el("div", "pane-meta", "Hàng đợi đang trống. Chọn Thư mục, Artist, Album hoặc Streaming để phát."));
      return;
    }
    const isLocal = state.zone === "local";
    const curPos = isLocal ? state.localIndex : state.lastStatus?.mpd?.song_pos;
    items.forEach((t, idx) => {
      const pos = typeof t.pos === "number" ? t.pos : idx;
      const isPlaying = curPos === pos;
      const row = el("div", `q-item${isPlaying ? " is-playing" : ""}`);
      const art = el("div", "q-art");
      const isRemote = !t.uri || t.uri.startsWith("http") || t.uri.startsWith("stream://");
      const thumbSrc = t.cover_url || (!isRemote ? coverUrl({ uri: t.uri }) : "");
      if (thumbSrc) {
        const img = document.createElement("img");
        img.alt = ""; img.loading = "lazy";
        img.src = thumbSrc;
        img.onerror = () => img.remove();
        art.appendChild(img);
      } else {
        art.appendChild(ICONS.music());
      }
      row.appendChild(art);

      const copy = el("div");
      copy.style.minWidth = "0";
      const prefix = isPlaying ? "▶ " : "";
      copy.appendChild(el("div", "q-title", `${prefix}${t.title || "Bài hát"}`));
      copy.appendChild(el("div", "q-sub", `${t.artist || "—"}${t.duration ? ` • ${fmtTime(t.duration)}` : ""}`));
      row.appendChild(copy);

      const acts = el("div", "q-actions");
      if (idx > 0) {
        const up = el("button", "q-act-btn");
        up.type = "button"; up.title = "Lên"; up.setAttribute("aria-label", "Di chuyển lên");
        up.appendChild(ICONS.up());
        up.onclick = (e) => {
          e.stopPropagation();
          if (isLocal) {
            const arr = state.localQueue;
            [arr[idx - 1], arr[idx]] = [arr[idx], arr[idx - 1]];
            if (state.localIndex === idx) state.localIndex = idx - 1;
            else if (state.localIndex === idx - 1) state.localIndex = idx;
            saveLocalPlaybackState();
            loadQueue();
          } else transport({ action: "move_queue", from: pos, to: pos - 1 }).then(loadQueue);
        };
        acts.appendChild(up);
      }
      if (idx < items.length - 1) {
        const dn = el("button", "q-act-btn");
        dn.type = "button"; dn.title = "Xuống"; dn.setAttribute("aria-label", "Di chuyển xuống");
        dn.appendChild(ICONS.down());
        dn.onclick = (e) => {
          e.stopPropagation();
          if (isLocal) {
            const arr = state.localQueue;
            [arr[idx + 1], arr[idx]] = [arr[idx], arr[idx + 1]];
            if (state.localIndex === idx) state.localIndex = idx + 1;
            else if (state.localIndex === idx + 1) state.localIndex = idx;
            saveLocalPlaybackState();
            loadQueue();
          } else transport({ action: "move_queue", from: pos, to: pos + 1 }).then(loadQueue);
        };
        acts.appendChild(dn);
      }
      const rm = el("button", "q-act-btn");
      rm.type = "button"; rm.title = "Xóa"; rm.setAttribute("aria-label", "Xóa khỏi hàng đợi");
      rm.appendChild(ICONS.x());
      rm.onclick = (e) => {
        e.stopPropagation();
        if (isLocal) {
          state.localQueue.splice(idx, 1);
          if (idx < state.localIndex) state.localIndex -= 1;
          else if (idx === state.localIndex && state.localIndex >= state.localQueue.length) state.localIndex = state.localQueue.length - 1;
          saveLocalPlaybackState();
          loadQueue();
        } else transport({ action: "remove_queue_pos", pos }).then(loadQueue);
      };
      acts.appendChild(rm);
      row.appendChild(acts);

      row.onclick = () => {
        if (isLocal) {
          state.localIndex = idx;
          startLocalTrack(items[idx]);
          loadQueue();
        } else transport({ action: "play_queue_pos", pos }).then(loadQueue).catch((e) => toast(e.message));
      };
      container.appendChild(row);
    });
  }

  function syncQueueCounts(items, ctxLabel) {
    const n = String(items.length);
    $("inspector-queue-count").textContent = n;
    $("focus-mobile-qcount").textContent = n;
    $("focus-top-qcount").textContent = n;
    const prefix = ctxLabel ? `${ctxLabel} • ` : "";
    $("focus-queue-meta").textContent = `${prefix}${items.length} bài trong hàng đợi`;
    const dacShort = activeDacShortName();
    $("queue-zone-note").textContent = state.zone === "local"
      ? (ctxLabel ? `Máy này • ${ctxLabel}` : "Đang phát tại máy này")
      : (ctxLabel ? `${dacShort} • ${ctxLabel}` : `Đang điều khiển dàn • ${dacShort}`);
  }

  async function loadQueue() {
    if (state.zone === "local") {
      const items = state.localQueue || [];
      state.queueItems = items;
      syncQueueCounts(items, state.localContext);
      renderQueueItemsInto($("queue-list"), items);
      renderQueueItemsInto($("focus-queue-list"), items);
      return;
    }
    try {
      const data = await apiGet("/relax-api/queue");
      const items = data.items || [];
      state.queueItems = items;
      state.queueContext = data.context || state.lastStatus?.mpd?.queue_context || "";
      syncQueueCounts(items, state.queueContext);
      renderQueueItemsInto($("queue-list"), items);
      renderQueueItemsInto($("focus-queue-list"), items);
    } catch {}
  }

  function populateSignalChain(container, data) {
    if (!container) return;
    container.replaceChildren();
    const mpd = data.mpd || {};
    const dac = data.dac || {};
    const policy = data.transport_policy || {};
    const sys = data.system || {};
    const cur = mpd.current;
    const liveRate = dac.rate_hz ? `${(dac.rate_hz / 1000).toFixed(1).replace(/\.0$/, "")} kHz` : "—";
    const mountsTxt = (sys.music_mounts || []).map((m) => `${m.label} (${m.fstype}${m.read_only ? ", RO" : ""})`).join(", ") || "Chưa gắn ổ USB nhạc";
    const srcDesc = cur
      ? `${cur.stream_source ? cur.stream_source : (cur.ext.replace(".", "").toUpperCase() || "AUDIO")} • ${cur.format?.label || "—"}`
      : mountsTxt;
    const mqaTxt = cur?.audio_badge?.is_mqa ? ` • ${cur.audio_badge.mqa_type}` : "";
    const steps = [
      ["Nguồn âm thanh", `${srcDesc}${mqaTxt}`, Boolean(cur)],
      ["MPD Transport Engine", `${policy.bit_perfect ? "Bit-Perfect Pure" : "Managed DSP"} • DSD: ${(policy.dsd_mode || "dop").toUpperCase()} • ${policy.mqa_passthrough ? "MQA Bypass" : `Resample: ${policy.resample || "off"}`}`, true],
      ["ALSA Direct Hardware", `hw:CARD=${dac.card_id || "?"},DEV=0 • mixer_type "${policy.mixer_type || "none"}"`, dac.detected],
      [dac.dac_model || "Ngõ ra số", dac.active ? `ĐANG PHÁT • ${dac.format || ""} • ${liveRate}` : `${dac.transport_mode || "AUTO"} • ${dac.state || "IDLE"}`, dac.active],
    ];
    steps.forEach(([title, desc, live], i) => {
      if (i > 0) container.appendChild(el("div", "sig-link", "↓"));
      const box = el("div", "sig-step");
      box.appendChild(el("span", `status-dot${live ? " is-live" : " is-dac"}`));
      const t = el("div");
      t.appendChild(el("strong", "", title));
      t.appendChild(el("span", "mono", desc));
      box.appendChild(t);
      container.appendChild(box);
    });
  }

  function populateSysDl(dlEl, data) {
    if (!dlEl) return;
    dlEl.replaceChildren();
    const sys = data.system || {};
    const dac = data.dac || {};
    const rt = data.runtime || {};
    const hw = rt.hardware || {};
    const ratesTxt = (dac.supported_rates || []).length
      ? dac.supported_rates.map((r) => `${(r / 1000).toFixed(1).replace(/\.0$/, "")}k`).join(", ")
      : "—";
    const mountsDesc = (sys.music_mounts || []).length
      ? sys.music_mounts.map((m) => `${m.label} (${m.total_gb ?? "?"} GB, ${m.read_only ? "RO" : "RW"})`).join(" • ")
      : "Chưa gắn ổ USB";
    [
      ["Thiết bị Host", `${sys.device_model || "—"} (${sys.hostname || "—"})`],
      ["Kernel", sys.kernel || "—"],
      ["Nhiệt độ SoC", sys.cpu_temp_c !== null ? `${sys.cpu_temp_c} °C` : "—"],
      ["CPU Governor / Xung", `${hw.cpu_governor || sys.cpu_governor || "—"}${hw.cpu_freq_mhz ? ` @ ${hw.cpu_freq_mhz} MHz` : ""}`],
      ["USB xHCI IRQ / Net IRQ", hw.xhci_irq_cpu ? `USB CPU ${hw.xhci_irq_cpu} • Net CPU ${hw.net_irq_cpu || "?"}` : "—"],
      ["RAM khả dụng", sys.ram_avail_gb !== null ? `${sys.ram_avail_gb} / ${sys.ram_total_gb} GiB` : "—"],
      ["Bộ nhớ eMMC/SSD trống", sys.ssd_free_gb !== null ? `${sys.ssd_free_gb} / ${sys.ssd_total_gb} GiB` : "—"],
      ["Ổ nhạc gắn ngoài", mountsDesc],
      ["Sample Rate DAC hỗ trợ", ratesTxt],
      ["ALSA Owner", rt.alsa_owner || "IDLE (Nhả hoàn toàn)"],
    ].forEach(([k, v]) => {
      dlEl.appendChild(el("dt", "", k));
      dlEl.appendChild(el("dd", "mono", v));
    });
  }

  function renderSignalPath(data) {
    populateSignalChain($("signal-chain"), data);
    populateSysDl($("sys-dl"), data);
    $("hw-params-raw").textContent = data.dac?.raw || "closed";
    $("safety-mixer-note").textContent = `mixer_type "${data.transport_policy?.mixer_type || "none"}"`;
  }

  function renderUsbTopology(topo) {
    const box = $("usb-topo-card");
    if (!box) return;
    const drives = topo?.storage_drives || [];
    const dacs = topo?.usb_dacs || [];
    const warns = topo?.warnings || [];
    if (!drives.length && !dacs.length && !warns.length) {
      box.hidden = true;
      return;
    }
    box.hidden = false;
    box.replaceChildren();
    box.appendChild(el("strong", "", "USB Port Topology (Storage • DAC)"));
    warns.forEach((w) => box.appendChild(el("div", "topo-warn", `Cảnh báo: ${w}`)));
    drives.forEach((d) => {
      box.appendChild(el("div", "pane-meta mono", `Storage: ${d.label} (${d.fstype}, ${d.read_only ? "RO" : "RW"}) → ${d.port_label} [${d.usb_port}]`));
    });
    dacs.forEach((d) => {
      box.appendChild(el("div", "pane-meta mono", `USB DAC: ${d.product} (${d.speed_mbps} Mbps) → ${d.port_label} [${d.usb_port}]`));
    });
  }

  function syncAudioSettingsForm(s) {
    if (!s) return;
    state.audioSettings = { ...s };
    $("cfg-output-mode").value = s.output_mode || "auto";
    $("sw-bit-perfect").classList.toggle("is-on", Boolean(s.bit_perfect));
    $("sw-mqa-pass").classList.toggle("is-on", s.mqa_passthrough !== false);
    $("cfg-dsd-mode").value = s.dsd_mode || "dop";
    $("sw-thesycon").classList.toggle("is-on", Boolean(s.thesycon_dsd_workaround));
    $("cfg-max-rate").value = String(s.max_sample_rate || 0);
    $("cfg-audio-buffer").value = String(s.audio_buffer_size_kb || 32768);
    $("cfg-alsa-buffer").value = String(s.alsa_buffer_time_us || 500000);
    $("cfg-alsa-period").value = String(s.alsa_period_time_us || 50000);
    $("cfg-cpu-gov").value = s.cpu_governor || "performance";
    $("sw-usb-suspend").classList.toggle("is-on", Boolean(s.usb_autosuspend_off));
    $("sw-irq-iso").classList.toggle("is-on", Boolean(s.irq_isolation));
    $("sw-bt-off").classList.toggle("is-on", Boolean(s.bluetooth_off));
    $("sw-gapless").classList.toggle("is-on", Boolean(s.gapless));
    document.querySelectorAll("#uapp-presets .preset-chip").forEach((c) => c.classList.toggle("active", c.dataset.preset === s.preset));
  }

  function renderUsersList(users) {
    const box = $("sys-users-list");
    if (!box) return;
    box.replaceChildren();
    (users || []).forEach((u) => {
      const row = el("div", "setting-row");
      const left = el("div");
      left.appendChild(el("strong", "", u.username));
      left.appendChild(el("span", "", u.is_admin ? "Admin • Toàn quyền điều khiển DAC, UAPP & Tài khoản" : "Listener • Chỉ truy cập thư mục & nghe tại máy cá nhân"));
      const acts = el("div", "platform-actions");
      if (u.is_admin) {
        acts.appendChild(el("span", "spec-chip mono", "ADMIN"));
      } else {
        acts.appendChild(el("span", "spec-chip is-muted mono", "LISTENER"));
        const pwBtn = el("button", "btn btn-secondary btn-sm", "Đổi MK");
        pwBtn.type = "button";
        pwBtn.onclick = async () => {
          const npw = window.prompt(`Nhập mật khẩu mới (>= 4 ký tự) cho "${u.username}":`);
          if (!npw) return;
          try {
            const res = await apiPost("/relax-api/admin/users", { action: "upsert", username: u.username, password: npw, role: "listener" });
            renderUsersList(res.users);
            toast(`Đã đổi mật khẩu cho ${u.username}`);
          } catch (e) { toast(e.message); }
        };
        const delBtn = el("button", "btn btn-danger-soft btn-sm", "Xóa");
        delBtn.type = "button";
        delBtn.onclick = async () => {
          if (!window.confirm(`Xóa tài khoản "${u.username}"?`)) return;
          try {
            const res = await apiPost("/relax-api/admin/users", { action: "delete", username: u.username });
            renderUsersList(res.users);
            toast(`Đã xóa ${u.username}`);
          } catch (e) { toast(e.message); }
        };
        acts.append(pwBtn, delBtn);
      }
      row.append(left, acts);
      box.appendChild(row);
    });
  }

  async function loadAudioSettingsAndRender() {
    if (!state.isAdmin) return;
    try {
      const [res, ures] = await Promise.all([
        apiGet("/relax-api/audio-settings"),
        apiGet("/relax-api/admin/users").catch(() => ({ users: [] })),
      ]);
      if (!state.audioSettingsDirty) syncAudioSettingsForm(res.settings);
      renderUsbTopology(res.usb_topology);
      renderUsersList(ures.users);
    } catch {}
    if (state.lastStatus) renderSystemView(state.lastStatus);
  }

  function renderSystemServices(data) {
    const box = $("sys-services-list");
    if (!box) return;
    const services = data?.runtime?.services || [];
    const optServices = services.filter((s) => s.optional);
    const onCount = optServices.filter((s) => s.active || s.enabled).length;
    if ($("sys-power-summary")) {
      $("sys-power-summary").textContent = services.length
        ? `Đang bật ${onCount}/${optServices.length} tính năng phụ • Tiết kiệm điện`
        : "Đang đọc trạng thái dịch vụ...";
    }
    box.replaceChildren();
    services.forEach((sv) => {
      const isOn = Boolean(sv.active || sv.enabled);
      const row = el("div", `setting-row${sv.optional ? " setting-row-btn" : ""}`);
      const left = el("div");
      left.appendChild(el("strong", "", sv.label));
      const stateLabel = sv.core ? "Cốt lõi (Luôn bật)" : (isOn ? (sv.active ? "Đang bật" : "Đã bật (Standby)") : "Đã tắt • Tiết kiệm điện");
      left.appendChild(el("span", "", `${sv.desc} • ${stateLabel}`));
      row.appendChild(left);
      if (sv.optional) {
        row.setAttribute("role", "button");
        row.tabIndex = 0;
        row.appendChild(el("span", `beatly-switch${isOn ? " is-on" : ""}`));
        const toggleFn = () => triggerServiceAction(sv.unit, isOn ? "disable" : "enable", row);
        row.onclick = toggleFn;
        row.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleFn(); } };
      } else {
        row.appendChild(el("span", "spec-chip mono", "CORE"));
      }
      box.appendChild(row);
    });
  }

  function renderSystemView(data) {
    const dac = data.dac || {};
    const policy = data.transport_policy || {};
    const liveRate = dac.rate_hz ? `${(dac.rate_hz / 1000).toFixed(1).replace(/\.0$/, "")} kHz` : "";
    $("banner-dac-name").textContent = dac.dac_model || "Chưa phát hiện DAC";
    $("banner-dac-desc").textContent = dac.active
      ? `Đang phát (${dac.transport_mode}) • ${dac.format || "PCM"} • ${liveRate} • mixer "${policy.mixer_type}"`.trim()
      : `Ngõ ra: ${dac.transport_mode || "AUTO"} • DSD: ${(policy.dsd_mode || "dop").toUpperCase()} • Buffer ${state.audioSettings ? Math.round(state.audioSettings.audio_buffer_size_kb / 1024) : 32} MB`;
    $("banner-state-pill").textContent = dac.active ? "STREAMING" : (dac.detected ? "READY" : "OFFLINE");
    $("banner-policy-pill").textContent = `${policy.bit_perfect ? "Bit-Perfect" : "Managed DSP"}${policy.mqa_passthrough ? " • MQA Passthrough" : ""}`;
    renderUsbTopology(data.runtime?.usb_topology);
    renderSystemServices(data);
    populateSignalChain($("sys-signal-chain"), data);
    populateSysDl($("sys-page-dl"), data);
    $("sys-hw-params-raw").textContent = dac.raw || "closed";
    if (typeof data.metadata_enabled === "boolean") {
      state.metadataEnabled = data.metadata_enabled;
      $("sw-meta-online").classList.toggle("is-on", state.metadataEnabled);
    }
  }

  function fmtAlsaSpec(fmtRaw, rateHz) {
    const f = String(fmtRaw || "").toUpperCase();
    let bit = "PCM";
    if (f.includes("DSD")) bit = "Native DSD";
    else if (f.includes("FLOAT")) bit = "32-bit Float";
    else if (f.includes("32")) bit = "32-bit";
    else if (f.includes("24")) bit = "24-bit";
    else if (f.includes("16")) bit = "16-bit";
    else if (f) bit = f;
    const sr = rateHz ? `${(rateHz / 1000).toFixed(1).replace(/\.0$/, "")} kHz` : "";
    return sr ? `${bit} • ${sr}` : bit;
  }

  function applyStatus(data) {
    const prevQueueLen = state.lastStatus?.mpd?.queue_length;
    const prevSongPos = state.lastStatus?.mpd?.song_pos;
    const wasScanning = Boolean(state.lastStatus?.scan?.running);
    state.lastStatus = data;
    state.statusSyncedAt = Date.now();
    if (data.brand_name) {
      state.brandName = data.brand_name;
      applyBranding();
      const spDev = $("spotify-device-name");
      if (spDev) spDev.textContent = data.brand_name;
    }
    if (!state.audioSettingsDirty && data.runtime?.audio_settings) {
      syncAudioSettingsForm(data.runtime.audio_settings);
    }

    const mpd = data.mpd || {};
    const dac = data.dac || {};
    const st = mpd.stats || {};
    const dacShort = activeDacShortName(data);
    $("zone-dac-label").textContent = `DAC • ${dacShort}`;

    const sys = data.system || {};
    const scan = data.scan || {};
    const nowScanning = Boolean(scan.running || mpd.updating_db);
    const driveNames = (sys.music_mounts || []).map((m) => m.label).join(", ");
    const scanBanner = $("dap-scan-banner");
    if (scanBanner) {
      if (scan.running) {
        scanBanner.hidden = false;
        const pct = Math.max(0, Math.min(100, Number(scan.percent || 0)));
        const drvTag = scan.drive_label ? `${scan.drive_label}${scan.drive_uuid ? ` (${scan.drive_uuid})` : ""}` : "Kho nhạc";
        $("dap-scan-title").textContent = scan.phase === "discovering"
          ? `Đang rà tệp trên ${drvTag}...`
          : `Đang lập chỉ mục ${drvTag}`;
        $("dap-scan-pct").textContent = `${pct}%`;
        $("dap-scan-fill").style.width = `${pct}%`;
        const etaTxt = scan.eta_sec > 1 ? ` • Còn ~${scan.eta_sec}s` : "";
        const curFld = scan.current_folder ? ` • ${scan.current_folder}` : "";
        const cacheTxt = scan.cached_hits ? ` • Cache hit: ${scan.cached_hits.toLocaleString("vi-VN")}` : "";
        $("dap-scan-detail").textContent = `${(scan.done_files || 0).toLocaleString("vi-VN")} / ${(scan.total_files || 0).toLocaleString("vi-VN")} bài${cacheTxt}${curFld}${etaTxt} • Phát nhạc không gián đoạn.`;
      } else if (mpd.updating_db) {
        scanBanner.hidden = false;
        $("dap-scan-title").textContent = `Đang cập nhật MPD Library (${driveNames || "USB"})`;
        $("dap-scan-pct").textContent = "SYNC";
        $("dap-scan-fill").style.width = "100%";
        $("dap-scan-detail").textContent = "MPD đang cập nhật Library nền — có thể duyệt Thư mục & phát nhạc ngay.";
      } else {
        scanBanner.hidden = true;
      }
    }
    if (wasScanning && !scan.running && scan.phase === "complete") {
      toast(`Đã lập chỉ mục ${(scan.indexed_total || 0).toLocaleString("vi-VN")} bài hát!`);
      loadAlbums(true);
      loadArtists(true);
      if (state.view === "folders") loadFolder(state.folderPath, true);
    }

    const scanPrefix = nowScanning ? "Đang lập chỉ mục • " : "";
    if (st.songs) {
      const days = Math.round((st.db_playtime || 0) / 86400);
      const drvPrefix = driveNames ? `${driveNames} (RO) • ` : "";
      $("home-summary").textContent = `${scanPrefix}${drvPrefix}${st.songs.toLocaleString("vi-VN")} bài hát • ${(st.albums || 0).toLocaleString("vi-VN")} album • ${(st.artists || 0).toLocaleString("vi-VN")} nghệ sĩ • ${days} ngày nhạc`;
    } else {
      $("home-summary").textContent = driveNames
        ? `${scanPrefix}Đã gắn ${driveNames} • Đang lập chỉ mục Library.`
        : `${scanPrefix}Chưa phát hiện ổ USB/SSD — gắn ổ lưu trữ để mount Read-Only (RO).`;
    }
    if (state.zone === "dac") {
      $("inspector-queue-count").textContent = String(mpd.queue_length || 0);
      $("focus-mobile-qcount").textContent = String(mpd.queue_length || 0);
      $("focus-top-qcount").textContent = String(mpd.queue_length || 0);
    }

    const pillDot = $("signal-pill-dot");
    pillDot.className = `status-dot${dac.active ? " is-live" : (dac.detected ? " is-dac" : "")}`;
    if (dac.active) {
      $("signal-pill-text").textContent = fmtAlsaSpec(dac.format, dac.rate_hz);
    } else if (dac.detected) {
      $("signal-pill-text").textContent = `${dacShort} sẵn sàng`;
    } else {
      $("signal-pill-text").textContent = "DAC offline";
    }

    const isLocal = state.zone === "local";
    const rnd = isLocal ? state.localRandom : Boolean(mpd.random);
    const rep = isLocal ? state.localRepeat : Boolean(mpd.repeat);
    $("btn-random").classList.toggle("active", rnd);
    $("btn-repeat").classList.toggle("active", rep);
    $("focus-random").classList.toggle("active", rnd);
    $("focus-repeat").classList.toggle("active", rep);

    renderProtocolStrip(data);
    if (typeof data.user_vibe === "string" && data.user_vibe !== state.vibe && document.activeElement !== $("vibe-custom-input")) {
      state.vibe = data.user_vibe;
      localStorage.setItem("lemina_vibe", state.vibe);
      syncVibeChips();
    }
    if (Array.isArray(data.online_users)) {
      renderOnlinePresence(data.online_users);
    }
    if (state.isAdmin && state.zone === "dac") {
      const sig = `dac|${mpd.state === "play" ? 1 : 0}|${mpd.current?.title || ""}|${mpd.current?.artist || ""}`;
      if (sig !== state.lastPresenceSig) {
        state.lastPresenceSig = sig;
        sendPresence({
          track_title: mpd.current?.title || "",
          track_artist: mpd.current?.artist || "",
          playing: mpd.state === "play",
        });
      }
    }
    updatePlayerUI();

    if (state.zone === "dac" && (mpd.queue_length !== prevQueueLen || mpd.song_pos !== prevSongPos)) {
      loadQueue();
    }
    if ($("pane-signal").classList.contains("active")) renderSignalPath(data);
    if (state.view === "streaming") renderStreamingView(data);
    if (state.view === "system") renderSystemView(data);
  }

  function updatePlayerUI() {
    const isLocal = state.zone === "local";
    const mpd = state.lastStatus?.mpd;
    const cur = isLocal ? state.localTrack : mpd?.current;
    const playing = isLocal ? !localAudio.paused && !localAudio.ended : mpd?.state === "play";
    const cueStart = (isLocal && cur?.is_cue) ? Math.max(0, Number(cur.cue_start || 0)) : 0;
    const cueEnd = (isLocal && cur?.is_cue) ? Math.max(0, Number(cur.cue_end || 0)) : 0;
    let elapsed = isLocal ? Math.max(0, (localAudio.currentTime || 0) - cueStart) : (mpd?.elapsed || 0);
    const rawLocalDur = localAudio.duration || 0;
    const cueDur = cueEnd > cueStart ? (cueEnd - cueStart) : (rawLocalDur > cueStart ? (rawLocalDur - cueStart) : 0);
    const duration = isLocal ? (cur?.is_cue ? (cueDur || cur?.duration || 0) : (rawLocalDur || cur?.duration || 0)) : (mpd?.duration || cur?.duration || 0);
    if (!isLocal && playing && duration > 0) {
      const delta = Math.max(0, (Date.now() - state.statusSyncedAt) / 1000);
      elapsed = Math.min(duration, elapsed + delta);
    }

    const title = cur?.title || "Chờ phát";
    const artist = cur?.artist || (cur ? "—" : (state.brandName || "Idle"));
    const isRemoteStream = Boolean(cur?.uri && (cur.uri.startsWith("http://") || cur.uri.startsWith("https://") || cur.uri.startsWith("stream://")));
    const cUrl = (cur?.cover_url) || (cur && !isRemoteStream ? coverUrl({ uri: cur.uri }) : "");
    const dacShort = activeDacShortName();
    const dacZoneLabel = `DAC • ${dacShort}`;
    const rnd = isLocal ? state.localRandom : Boolean(mpd?.random);
    const rep = isLocal ? state.localRepeat : Boolean(mpd?.repeat);
    $("btn-random").classList.toggle("active", rnd);
    $("btn-repeat").classList.toggle("active", rep);
    $("focus-random").classList.toggle("active", rnd);
    $("focus-repeat").classList.toggle("active", rep);

    $("pb-title").textContent = title;
    $("pb-artist").textContent = artist;
    $("pb-format").textContent = cur?.format?.label || "—";
    $("pb-zone-tag").textContent = isLocal ? "MÁY NÀY" : dacShort;

    $("home-hero-title").textContent = title;
    $("home-hero-sub").textContent = cur ? `${cur.artist || "—"} • ${cur.album || "—"}` : "Chọn Folder, Album, Playlist hoặc nguồn Streaming";
    const idleFmt = isLocal ? "Thiết bị này • Lossless" : (state.lastStatus?.transport_policy?.bit_perfect ? "Bit-Perfect" : "DSP");
    $("home-hero-fmt").textContent = cur?.format?.label || idleFmt;
    $("home-hero-zone").textContent = isLocal ? "Thiết bị này" : dacShort;
    $("home-hero-play-label").textContent = playing ? "Tạm dừng" : "Phát";
    $("hero-dot").className = `status-dot${playing ? " is-live" : " is-dac"}`;
    $("hero-kicker-text").textContent = playing ? (cur?.stream_source ? `Now Playing • ${cur.stream_source}` : (isLocal ? "Phát tại thiết bị này" : "Bit-Perfect Playback")) : (isLocal ? "Thiết bị này sẵn sàng" : "Bit-Perfect Ready");

    const rawAlb = cur?.album || "—";
    const cleanAlb = /^[a-z0-9.-]+\.[a-z]{2,}$/i.test(rawAlb) ? (cur?.stream_source || "Streaming") : rawAlb;
    $("focus-title").textContent = title;
    $("focus-artist").textContent = cur?.artist || "—";
    $("focus-album").textContent = cleanAlb;
    $("focus-zone").textContent = isLocal ? "Thiết bị này" : dacZoneLabel;
    const sigText = isLocal
      ? `Thiết bị này • ${cur?.format?.label || "Lossless"}`
      : (cur?.stream_source ? `${cur.stream_source} • ${$("signal-pill-text").textContent}` : $("signal-pill-text").textContent);
    $("focus-signal").textContent = sigText;
    $("focus-backdrop").style.backgroundImage = cUrl ? `url("${cUrl}")` : "none";

    renderAudioBadges($("pb-badges"), cur, true);
    renderAudioBadges($("home-hero-badges"), cur, false);
    renderAudioBadges($("focus-badges"), cur, false);

    ["pb-cover", "focus-cover", "home-hero-cover"].forEach((id) => {
      const img = $(id);
      if (!img) return;
      const nextSrc = cUrl || IDLE_COVER;
      if (img.getAttribute("src") !== nextSrc) img.src = nextSrc;
    });

    setPlayPauseSvg($("play-icon"), playing);
    setPlayPauseSvg($("focus-play-icon"), playing);
    setPlayPauseSvg($("home-hero-play-icon"), playing);

    if (!state.seeking) {
      const safeDur = Number.isFinite(duration) && duration > 0 ? duration : 0;
      const safeEl = Number.isFinite(elapsed) && elapsed >= 0 ? elapsed : 0;
      const eStr = fmtTime(safeEl);
      const dStr = safeDur > 0 ? fmtTime(safeDur) : "LIVE";
      const maxVal = safeDur > 0 ? safeDur : 1;
      const curVal = safeDur > 0 ? Math.min(maxVal, safeEl) : 0;
      $("pb-elapsed").textContent = eStr;
      $("pb-duration").textContent = dStr;
      $("pb-seek").max = String(maxVal);
      $("pb-seek").value = String(curVal);
      paintRangeFill($("pb-seek"), curVal, maxVal);
      $("focus-elapsed").textContent = eStr;
      $("focus-duration").textContent = dStr;
      $("focus-seek").max = String(maxVal);
      $("focus-seek").value = String(curVal);
      paintRangeFill($("focus-seek"), curVal, maxVal);
    }
  }

  let pollHandle = null;
  let clockHandle = null;
  async function pollStatus() {
    if (!state.authenticated) return;
    try {
      const data = await apiGet("/relax-api/status");
      applyStatus(data);
    } catch {}
  }

  async function bootLibrary() {
    await Promise.allSettled([
      loadFolder(""),
      pollStatus(),
      loadQueue(),
      loadAlbums(true),
    ]);
    clearInterval(pollHandle);
    clearInterval(clockHandle);
    pollHandle = setInterval(pollStatus, 2500);
    clockHandle = setInterval(() => {
      if (state.authenticated && state.zone === "dac" && state.lastStatus?.mpd?.state === "play" && !state.seeking) {
        updatePlayerUI();
      }
    }, 1000);
  }

  function openCmd() {
    $("cmd-overlay").hidden = false;
    $("cmd-input").focus();
    renderCmdQuick();
  }
  function closeCmd() { $("cmd-overlay").hidden = true; }
  function renderCmdQuick() {
    const box = $("cmd-results");
    box.replaceChildren();
    state.rootFolders.forEach((f) => {
      const b = el("button", "cmd-row");
      b.type = "button";
      const left = el("div");
      left.appendChild(el("strong", "", f.name));
      left.appendChild(el("span", "", "Thư mục gốc"));
      b.appendChild(left);
      b.onclick = () => { closeCmd(); state.folderPath = f.path; switchView("folders"); };
      box.appendChild(b);
    });
  }
  let cmdTimer = null;
  let cmdSeq = 0;
  $("cmd-input").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      const q = $("cmd-input").value.trim();
      if (q) {
        e.preventDefault();
        closeCmd();
        switchView("search");
        runSearch(q);
      }
    }
  });
  $("cmd-input").addEventListener("input", (e) => {
    const q = e.target.value.trim();
    clearTimeout(cmdTimer);
    const reqId = ++cmdSeq;
    const box = $("cmd-results");
    if (!q) { renderCmdQuick(); return; }
    box.replaceChildren(el("div", "cmd-status", `Đang tìm "${q}" (hỗ trợ có dấu & không dấu)...`));
    cmdTimer = setTimeout(async () => {
      try {
        const data = await apiGet(`/relax-api/search?q=${encodeURIComponent(q)}`);
        if (reqId !== cmdSeq) return;
        box.replaceChildren();
        const artists = (data.artists || []).slice(0, 4);
        const albums = (data.albums || []).slice(0, 4);
        const folders = (data.folders || []).slice(0, 5);
        const list = (data.tracks || []).slice(0, 20);

        if (!artists.length && !albums.length && !folders.length && !list.length) {
          box.appendChild(el("div", "cmd-status", `Không tìm thấy kết quả nào cho "${q}". Thử gõ tên không dấu hoặc ngắn gọn hơn.`));
          return;
        }
        artists.forEach((a) => {
          const b = el("button", "cmd-row"); b.type = "button";
          const left = el("div");
          left.appendChild(el("strong", "", a.name));
          left.appendChild(el("span", "", `Nghệ sĩ • ${a.track_count || 0} bài hát`));
          b.append(left, el("span", "fmt-badge", "NGHỆ SĨ"));
          b.onclick = () => { closeCmd(); switchView("library"); switchLibTab("artists"); openArtistDetail(a.name); };
          box.appendChild(b);
        });
        albums.forEach((alb) => {
          const b = el("button", "cmd-row"); b.type = "button";
          const left = el("div");
          left.appendChild(el("strong", "", alb.album));
          left.appendChild(el("span", "", `Album • ${alb.album_artist || "—"} (${alb.track_count || 0} bài)`));
          b.append(left, el("span", "fmt-badge", "ALBUM"));
          b.onclick = () => { closeCmd(); switchView("library"); switchLibTab("albums"); openAlbumDetail(alb.album, alb.album_artist); };
          box.appendChild(b);
        });
        folders.forEach((f) => {
          const b = el("button", "cmd-row"); b.type = "button";
          const left = el("div");
          left.appendChild(el("strong", "", f.name));
          left.appendChild(el("span", "", `Thư mục${f.parent ? ` • ${f.parent}` : ""}`));
          b.append(left, el("span", "fmt-badge", "FOLDER"));
          b.onclick = () => { closeCmd(); state.folderPath = f.path; switchView("folders"); };
          box.appendChild(b);
        });
        list.forEach((t) => {
          const b = el("button", "cmd-row"); b.type = "button";
          const left = el("div");
          left.appendChild(el("strong", "", t.title));
          left.appendChild(el("span", "", `${t.artist || "—"} • ${t.album || "—"}`));
          b.append(left, el("span", "fmt-badge", t.audio_badge?.spec_short || t.format?.badge || t.ext.replace(".", "").toUpperCase()));
          b.onclick = () => { closeCmd(); playTrack(t, data.tracks || list, { type: "search", query: q }); };
          box.appendChild(b);
        });
        if ((data.tracks || []).length > list.length) {
          const more = el("button", "cmd-row cmd-more-row"); more.type = "button";
          more.appendChild(el("strong", "", `Xem tất cả ${data.tracks.length} bài hát cho "${q}" →`));
          more.onclick = () => { closeCmd(); switchView("search"); runSearch(q); };
          box.appendChild(more);
        }
      } catch {
        if (reqId === cmdSeq) box.replaceChildren(el("div", "cmd-status", "Không thể kết nối máy chủ tìm kiếm."));
      }
    }, 120);
  });

  // Wire UI Events
  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = $("login-error");
    err.hidden = true;
    $("login-submit").disabled = true;
    try {
      const data = await apiPost("/relax-api/auth/login", {
        username: $("login-user").value.trim(),
        password: $("login-pass").value,
      });
      state.user = data.user;
      $("login-pass").value = "";
      showApp();
    } catch (ex) {
      err.textContent = ex.message || "Không thể đăng nhập.";
      err.hidden = false;
    } finally {
      $("login-submit").disabled = false;
    }
  });

  async function doLogout() {
    await apiPost("/relax-api/auth/logout", {}).catch(() => {});
    clearInterval(pollHandle);
    clearInterval(clockHandle);
    state.user = null;
    state.isAdmin = false;
    state.zone = "local";
    state.lastStatus = null;
    state.lastPresenceSig = "";
    localAudio.pause();
    showAuthGate();
  }
  $("btn-logout").onclick = doLogout;
  $("sys-logout-btn").onclick = doLogout;
  $("drawer-logout-btn").onclick = doLogout;

  const toggleTheme = () => applyTheme(state.theme === "light" ? "dark" : "light");
  $("theme-toggle").onclick = toggleTheme;
  $("auth-theme-toggle").onclick = toggleTheme;
  $("drawer-theme-btn").onclick = toggleTheme;
  $("sys-theme-row").onclick = toggleTheme;
  $("sys-theme-row").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleTheme(); } };

  $("hamburger-btn").onclick = () => setDrawerOpen(!state.drawerOpen);
  $("drawer-close-btn").onclick = () => setDrawerOpen(false);
  $("drawer-backdrop").onclick = () => setDrawerOpen(false);
  $("drawer-signal-btn").onclick = () => {
    setDrawerOpen(false);
    state.inspectorOpen = true;
    syncInspectorClass();
    switchInspectorTab("signal");
  };
  $("drawer-rescan-btn").onclick = () => {
    setDrawerOpen(false);
    transport({ action: "rescan" }).then(() => {
      toast("Đang quét lại ổ USB & phân tích cơ sở dữ liệu nhạc...");
      setTimeout(() => { pollStatus(); if (state.view === "folders") loadFolder(state.folderPath); }, 1600);
    }).catch((e) => toast(e.message));
  };

  document.querySelectorAll(".nav-item, .mobile-nav-item, .drawer-nav-item").forEach((b) => {
    b.onclick = () => switchView(b.dataset.view);
  });
  document.querySelectorAll("#library-subtabs .seg-btn").forEach((b) => {
    b.onclick = () => switchLibTab(b.dataset.libtab);
  });
  $("home-see-all-folders").onclick = () => switchView("folders");
  $("home-see-streaming").onclick = () => switchView("streaming");
  $("home-all-albums").onclick = () => { state.libTab = "albums"; switchView("library"); };
  $("topbar-search-btn").onclick = () => { switchView("search"); $("global-search-input").focus(); };

  // Streaming URL handler
  async function submitStreamUrl(mode) {
    const input = $("stream-url-input");
    const url = input.value.trim();
    if (!url) { input.focus(); return; }
    if (mode === "play" && /open\.spotify\.com\/(?:intl-[a-z-]+\/)?(album|playlist)\//i.test(url)) {
      switchStreamTab("spotify");
      $("spotify-import-input").value = url;
      return importSpotifyUrl(url);
    }
    if (mode === "play" && /[?&]list=/i.test(url) && !/[?&]v=/i.test(url)) {
      switchStreamTab("ytmusic");
      $("ytm-playlist-input").value = url;
      return importYtmPlaylistUrl(url);
    }
    $("btn-stream-play").disabled = true;
    $("btn-stream-enqueue").disabled = true;
    try {
      if (state.zone === "local") {
        const res = await apiPost("/relax-api/streaming/resolve", { url });
        const info = res.resolved || {};
        const lt = _streamToLocalTrack({
          provider: "stream",
          id: info.stream_url || url,
          title: info.title,
          artist: info.artist,
          album: info.album,
          duration: info.duration,
          cover_url: info.cover_url,
          badge: info.source,
        });
        lt.proxy_url = info.proxy_url || "";
        if (mode === "play") {
          state.localQueue = [lt];
          state.localIndex = 0;
          state.localContext = `Link: ${info.source || "Stream"}`;
          startLocalTrack(lt);
        } else {
          state.localQueue.push(lt);
        }
        loadQueue();
        toast(mode === "play" ? `Đang phát tại máy này: ${info.title}` : `Đã thêm hàng đợi máy này: ${info.title}`);
        return;
      }
      const res = await apiPost("/relax-api/stream-url", { url, mode });
      const card = $("stream-resolved-card");
      const info = res.resolved || {};
      card.replaceChildren();
      const left = el("div");
      left.appendChild(el("strong", "", info.title || "Stream Audio"));
      left.appendChild(el("div", "pane-meta", `${info.artist || "—"} • Nguồn: ${info.source || "URL"}`));
      card.append(left, el("span", "spec-chip mono", mode === "play" ? "ĐANG PHÁT QUA DAC" : "ĐÃ THÊM HÀNG ĐỢI"));
      card.hidden = false;
      if (res.status && state.lastStatus) applyStatus({ ...state.lastStatus, mpd: res.status });
      loadQueue();
      toast(mode === "play" ? `Đang phát: ${info.title}` : `Đã thêm vào hàng đợi: ${info.title}`);
    } catch (e) {
      toast(`Không phát được URL: ${e.message}`);
    } finally {
      $("btn-stream-play").disabled = false;
      $("btn-stream-enqueue").disabled = false;
    }
  }
  $("stream-url-form").addEventListener("submit", (e) => { e.preventDefault(); submitStreamUrl("play"); });
  $("btn-stream-enqueue").onclick = () => submitStreamUrl("enqueue");
  $("btn-refresh-streaming").onclick = () => Promise.all([pollStatus(), loadStreamingAccounts()]).then(() => toast("Đã cập nhật trạng thái dịch vụ & tài khoản"));

  $("btn-tidal-connect").onclick = async () => {
    $("btn-tidal-connect").disabled = true;
    try {
      const res = await apiPost("/relax-api/streaming/tidal/start", {});
      $("tidal-oauth-box").hidden = false;
      $("tidal-oauth-link").href = res.verification_uri || "https://link.tidal.com";
      $("tidal-oauth-code").textContent = `Mã: ${res.user_code || "—"}`;
      window.open(res.verification_uri, "_blank", "noopener");
      loadStreamingAccounts();
      toast("Đã mở trang xác thực TIDAL — xác nhận xong hệ thống tự kết nối.");
    } catch (e) {
      toast(`Lỗi khởi tạo OAuth TIDAL: ${e.message}`);
    } finally {
      $("btn-tidal-connect").disabled = false;
    }
  };
  $("btn-tidal-logout").onclick = () => apiPost("/relax-api/streaming/tidal/logout", {}).then(() => { loadStreamingAccounts(); toast("Đã ngắt tài khoản TIDAL"); });

  $("btn-ytm-toggle").onclick = () => { $("ytm-auth-box").hidden = !$("ytm-auth-box").hidden; };
  $("ytm-auth-box").addEventListener("submit", async (e) => {
    e.preventDefault();
    const headers = $("ytm-headers-input").value.trim();
    if (!headers) return;
    $("btn-ytm-save").disabled = true;
    try {
      await apiPost("/relax-api/streaming/ytm/auth", { headers });
      $("ytm-headers-input").value = "";
      $("ytm-auth-box").hidden = true;
      toast("Đã lưu phiên YouTube Music!");
      loadStreamingAccounts();
    } catch (err) {
      toast(`Lỗi lưu Cookie YTM: ${err.message}`);
    } finally {
      $("btn-ytm-save").disabled = false;
    }
  });
  $("btn-ytm-logout").onclick = () => apiPost("/relax-api/streaming/ytm/logout", {}).then(() => { loadStreamingAccounts(); toast("Đã xóa Cookie YouTube Music"); });

  document.querySelectorAll("#stream-browse-tabs .seg-btn").forEach((b) => {
    b.onclick = () => switchStreamTab(b.dataset.stab);
  });
  document.querySelectorAll("#stream-provider-filter .filter-pill").forEach((p) => {
    p.onclick = () => {
      state.streamProvider = p.dataset.sprov;
      document.querySelectorAll("#stream-provider-filter .filter-pill").forEach((x) => x.classList.toggle("active", x === p));
      if ($("stream-search-input").value.trim()) runStreamUnifiedSearch();
    };
  });
  $("stream-search-form").addEventListener("submit", (e) => { e.preventDefault(); state.streamContextLabel = `Tìm gộp: ${$("stream-search-input").value.trim()}`; runStreamUnifiedSearch(); });
  $("spotify-import-form").addEventListener("submit", (e) => { e.preventDefault(); importSpotifyUrl($("spotify-import-input").value.trim()); });
  $("ytm-playlist-form").addEventListener("submit", (e) => { e.preventDefault(); importYtmPlaylistUrl($("ytm-playlist-input").value.trim()); });
  $("btn-spotify-claim").onclick = () => triggerServiceAction("librespot", "claim", $("btn-spotify-claim"));
  $("btn-stream-play-all").onclick = () => {
    if (!state.streamItems.length) return;
    playStreamItem(state.streamItems[0], state.streamItems);
  };

  $("folder-sort-select").value = state.folderSort;
  $("folder-sort-select").onchange = (e) => {
    state.folderSort = e.target.value;
    localStorage.setItem("lemina_folder_sort", state.folderSort);
    loadFolder(state.folderPath);
  };

  $("mode-grid-btn").onclick = () => {
    state.folderMode = "grid"; localStorage.setItem("lemina_folder_mode", "grid");
    $("mode-grid-btn").classList.add("active"); $("mode-list-btn").classList.remove("active");
    loadFolder(state.folderPath);
  };
  $("mode-list-btn").onclick = () => {
    state.folderMode = "list"; localStorage.setItem("lemina_folder_mode", "list");
    $("mode-list-btn").classList.add("active"); $("mode-grid-btn").classList.remove("active");
    loadFolder(state.folderPath);
  };
  if (state.folderMode === "list") { $("mode-list-btn").classList.add("active"); $("mode-grid-btn").classList.remove("active"); }

  document.querySelectorAll("#folder-filter-bar .filter-pill").forEach((p) => {
    p.onclick = () => {
      state.folderFmt = p.dataset.fmt;
      document.querySelectorAll("#folder-filter-bar .filter-pill").forEach((x) => x.classList.toggle("active", x === p));
      renderFilteredFolderTracks();
    };
  });

  document.querySelectorAll("#search-filter-bar .filter-pill").forEach((p) => {
    p.onclick = () => {
      state.searchScope = p.dataset.scope;
      document.querySelectorAll("#search-filter-bar .filter-pill").forEach((x) => x.classList.toggle("active", x === p));
      applySearchScope();
    };
  });

  $("btn-folder-recursive").onclick = () => {
    if (!state.folderPath) return;
    state.folderRecursive = !state.folderRecursive;
    loadFolder(state.folderPath, true);
  };
  $("btn-play-folder").onclick = () => playFolderAction(state.folderPath, false);
  $("btn-shuffle-folder").onclick = () => playFolderAction(state.folderPath, true);
  $("btn-enqueue-folder").onclick = () => {
    if (!state.folderPath) return;
    if (state.zone === "local") {
      const qs = new URLSearchParams({ path: state.folderPath, sort: state.folderSort, recursive: "1" });
      apiGet(`/relax-api/folders?${qs.toString()}`).then((data) => {
        const list = data.tracks || [];
        if (!list.length) return toast("Thư mục này chưa có file nhạc.");
        enqueueLocalTracks(list, "Đã thêm cả thư mục vào hàng đợi");
      }).catch((e) => toast(e.message));
      return;
    }
    transport({ action: "enqueue_folder", path: state.folderPath }).then(() => { toast("Đã thêm cả thư mục vào hàng đợi"); loadQueue(); }).catch((e) => toast(e.message));
  };

  $("playlist-create-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const name = $("playlist-new-name").value.trim();
    if (!name) return;
    try {
      await transport({ action: "save_playlist", name });
      $("playlist-new-name").value = "";
      toast(`Đã lưu hàng đợi thành Playlist "${name}"`);
      loadPlaylists();
    } catch (err) {
      toast(err.message);
    }
  });

  async function saveQueueAsPlaylist() {
    const name = window.prompt("Đặt tên cho Playlist từ hàng đợi hiện tại:");
    if (!name || !name.trim()) return;
    try {
      await transport({ action: "save_playlist", name: name.trim() });
      toast(`Đã lưu Playlist "${name.trim()}"`);
    } catch (err) {
      toast(err.message);
    }
  }
  $("btn-save-queue-pl").onclick = saveQueueAsPlaylist;
  $("focus-save-pl-btn").onclick = saveQueueAsPlaylist;

  // UAPP Audio Settings wiring
  function wireSwitch(rowId, swId, key) {
    const toggle = () => {
      const s = state.audioSettings || { ...UAPP_PRESETS.bit_perfect_pure };
      s[key] = !s[key];
      s.preset = "custom";
      state.audioSettingsDirty = true;
      syncAudioSettingsForm(s);
    };
    $(rowId).onclick = toggle;
    $(rowId).onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } };
  }
  wireSwitch("row-bit-perfect", "sw-bit-perfect", "bit_perfect");
  wireSwitch("row-mqa-pass", "sw-mqa-pass", "mqa_passthrough");
  wireSwitch("row-thesycon", "sw-thesycon", "thesycon_dsd_workaround");
  wireSwitch("row-usb-suspend", "sw-usb-suspend", "usb_autosuspend_off");
  wireSwitch("row-irq-iso", "sw-irq-iso", "irq_isolation");
  wireSwitch("row-bt-off", "sw-bt-off", "bluetooth_off");
  wireSwitch("row-gapless", "sw-gapless", "gapless");

  [
    ["cfg-output-mode", "output_mode", String],
    ["cfg-dsd-mode", "dsd_mode", String],
    ["cfg-max-rate", "max_sample_rate", Number],
    ["cfg-audio-buffer", "audio_buffer_size_kb", Number],
    ["cfg-alsa-buffer", "alsa_buffer_time_us", Number],
    ["cfg-alsa-period", "alsa_period_time_us", Number],
    ["cfg-cpu-gov", "cpu_governor", String],
  ].forEach(([id, key, cast]) => {
    $(id).onchange = (e) => {
      const s = state.audioSettings || { ...UAPP_PRESETS.bit_perfect_pure };
      s[key] = cast(e.target.value);
      s.preset = "custom";
      state.audioSettingsDirty = true;
      syncAudioSettingsForm(s);
    };
  });

  document.querySelectorAll("#uapp-presets .preset-chip").forEach((btn) => {
    btn.onclick = () => {
      const p = UAPP_PRESETS[btn.dataset.preset];
      if (!p) return;
      state.audioSettingsDirty = true;
      syncAudioSettingsForm(p);
      toast(`Đã chọn cấu hình mẫu: ${btn.querySelector("strong").textContent}. Bấm "Áp dụng cấu hình" để ghi xuống MPD/ALSA.`);
    };
  });

  $("btn-apply-uapp").onclick = async () => {
    const payload = state.audioSettings || { ...UAPP_PRESETS.bit_perfect_pure };
    $("btn-apply-uapp").disabled = true;
    try {
      const res = await apiPost("/relax-api/audio-settings", payload);
      state.audioSettingsDirty = false;
      syncAudioSettingsForm(res.settings);
      toast("Đã áp dụng cấu hình UAPP xuống MPD & ALSA!");
      setTimeout(pollStatus, 900);
    } catch (e) {
      toast(`Lỗi lưu cấu hình: ${e.message}`);
    } finally {
      $("btn-apply-uapp").disabled = false;
    }
  };

  $("zone-dac-btn").onclick = () => setZone("dac");
  $("zone-local-btn").onclick = () => setZone("local");
  const toggleOnlineMeta = async () => {
    const next = !state.metadataEnabled;
    $("sw-meta-online").classList.toggle("is-on", next);
    try {
      const res = await apiPost("/relax-api/metadata/settings", { enabled: next });
      state.metadataEnabled = Boolean(res.enabled);
      $("sw-meta-online").classList.toggle("is-on", state.metadataEnabled);
      toast(state.metadataEnabled ? "Đã bật tra cứu Ảnh Nghệ sĩ & Thông tin Online" : "Đã tắt tra cứu Online (chỉ dùng ảnh & tag cục bộ)");
    } catch (err) {
      $("sw-meta-online").classList.toggle("is-on", state.metadataEnabled);
      toast(err.message);
    }
  };
  $("row-meta-online").onclick = toggleOnlineMeta;
  $("row-meta-online").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggleOnlineMeta(); } };
  $("btn-eco-standby").onclick = () => triggerServiceAction("", "eco_standby", $("btn-eco-standby"));
  $("btn-enable-endpoints").onclick = () => triggerServiceAction("", "enable_all_endpoints", $("btn-enable-endpoints"));

  const triggerSystemPowerOff = async (btn) => {
    if (!state.isAdmin) return toast("Chỉ tài khoản Admin mới được phép tắt hệ thống.");
    const ok = window.confirm(
      `Xác nhận TẮT NGUỒN (Turn Off) thiết bị ${state.brandName || "LEMINA-4 T550"} để nghỉ ngơi?\n\n` +
      `Hệ thống sẽ dừng nhạc, đồng bộ bộ nhớ và tắt nguồn hoàn toàn. Sau khi tắt cần bật lại nguồn vật lý trên máy.`
    );
    if (!ok) return;
    if (btn) btn.disabled = true;
    try {
      await apiPost("/relax-api/service-action", { unit: "mpd", action: "system_poweroff", confirm: true });
      clearInterval(pollHandle);
      clearInterval(clockHandle);
      toast("Thiết bị đang dừng nhạc, lưu dữ liệu và tắt nguồn an toàn (~10s)...");
    } catch (err) {
      if (btn) btn.disabled = false;
      toast(`Không thể tắt nguồn: ${err.message}`);
    }
  };
  $("rail-poweroff-btn").onclick = () => triggerSystemPowerOff($("rail-poweroff-btn"));
  $("btn-sys-poweroff").onclick = () => triggerSystemPowerOff($("btn-sys-poweroff"));

  const applyPersonalVibe = async (nextVibe) => {
    const clean = String(nextVibe || "").trim().slice(0, 32);
    state.vibe = clean;
    localStorage.setItem("lemina_vibe", clean);
    syncVibeChips();
    await sendPresence({ vibe: clean });
    toast(clean ? `Đã lưu gu nghe: ${clean}` : "Đã bỏ chọn gu nghe");
  };
  document.querySelectorAll("#vibe-chips .vibe-chip").forEach((btn) => {
    btn.onclick = () => {
      const chosen = btn.dataset.vibe || "";
      applyPersonalVibe(state.vibe === chosen ? "" : chosen);
    };
  });
  $("vibe-custom-form").addEventListener("submit", (e) => {
    e.preventDefault();
    applyPersonalVibe($("vibe-custom-input").value);
  });
  $("user-create-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const uname = $("user-new-name").value.trim();
    const pwd = $("user-new-pass").value;
    if (!uname || !pwd) return;
    $("btn-user-create").disabled = true;
    try {
      const res = await apiPost("/relax-api/admin/users", { action: "upsert", username: uname, password: pwd, role: "listener" });
      $("user-new-name").value = "";
      $("user-new-pass").value = "";
      renderUsersList(res.users);
      toast(`Đã tạo tài khoản Listener "${uname}" (chỉ duyệt & nghe nhạc cá nhân)`);
    } catch (err) {
      toast(err.message);
    } finally {
      $("btn-user-create").disabled = false;
    }
  });
  $("inspector-toggle-btn").onclick = () => { state.inspectorOpen = !state.inspectorOpen; syncInspectorClass(); };
  $("inspector-close-btn").onclick = () => { state.inspectorOpen = false; syncInspectorClass(); };
  $("inspector-backdrop").onclick = () => { state.inspectorOpen = false; syncInspectorClass(); };
  $("signal-pill-btn").onclick = () => { state.inspectorOpen = true; syncInspectorClass(); switchInspectorTab("signal"); };
  document.querySelectorAll(".tab-btn").forEach((b) => b.onclick = () => switchInspectorTab(b.dataset.tab));
  $("btn-clear-queue").onclick = () => {
    if (state.zone === "local") {
      state.localQueue = []; state.localIndex = -1; state.localContext = "";
      localAudio.pause(); localAudio.currentTime = 0; state.localTrack = null;
      saveLocalPlaybackState(false);
      loadQueue(); updatePlayerUI(); return;
    }
    transport({ action: "clear_queue" }).then(loadQueue).catch((e) => toast(e.message));
  };
  $("focus-clear-queue").onclick = () => $("btn-clear-queue").click();
  $("btn-rescan-mpd").onclick = () => transport({ action: "rescan" }).then(() => {
    toast("Đang quét lại phần cứng USB & lập chỉ mục MPD...");
    setTimeout(() => { pollStatus(); if (state.view === "folders") loadFolder(state.folderPath); }, 1600);
  }).catch((e) => toast(e.message));

  function handleToggle() {
    if (state.zone === "local") {
      if (!state.localTrack) return toast("Chọn bài hát để nghe tại máy này.");
      if (localAudio.paused) localAudio.play(); else localAudio.pause();
      updatePlayerUI();
    } else transport({ action: "toggle" }).catch((e) => toast(e.message));
  }
  function advanceLocal(step = 1) {
    const q = state.localQueue || [];
    if (!q.length) return;
    if (state.localRandom && q.length > 1) {
      let nextIdx = state.localIndex;
      while (nextIdx === state.localIndex) nextIdx = Math.floor(Math.random() * q.length);
      state.localIndex = nextIdx;
      startLocalTrack(q[nextIdx]);
      loadQueue();
      return;
    }
    const target = state.localIndex + step;
    if (target >= 0 && target < q.length) {
      state.localIndex = target;
      startLocalTrack(q[target]);
      loadQueue();
    } else if (state.localRepeat) {
      state.localIndex = step > 0 ? 0 : q.length - 1;
      startLocalTrack(q[state.localIndex]);
      loadQueue();
    }
  }
  function handleNext() {
    if (state.zone === "local") advanceLocal(1);
    else transport({ action: "next" }).catch((e) => toast(e.message));
  }
  function handlePrev() {
    if (state.zone === "local") advanceLocal(-1);
    else transport({ action: "prev" }).catch((e) => toast(e.message));
  }
  function handleStop() {
    if (state.zone === "local") { localAudio.pause(); localAudio.currentTime = 0; updatePlayerUI(); }
    else transport({ action: "stop" }).catch((e) => toast(e.message));
  }
  function handleRandom() {
    if (state.zone === "local") {
      state.localRandom = !state.localRandom;
      updatePlayerUI();
      toast(state.localRandom ? "Đã bật phát ngẫu nhiên (Máy này)" : "Đã tắt phát ngẫu nhiên");
      return;
    }
    transport({ action: "set_random", value: !state.lastStatus?.mpd?.random }).catch((e) => toast(e.message));
  }
  function handleRepeat() {
    if (state.zone === "local") {
      state.localRepeat = !state.localRepeat;
      updatePlayerUI();
      toast(state.localRepeat ? "Đã bật lặp lại danh sách (Máy này)" : "Đã tắt lặp lại");
      return;
    }
    transport({ action: "set_repeat", value: !state.lastStatus?.mpd?.repeat }).catch((e) => toast(e.message));
  }

  $("btn-toggle").onclick = handleToggle;
  $("focus-toggle").onclick = handleToggle;
  $("home-hero-toggle").onclick = handleToggle;
  $("btn-next").onclick = handleNext;
  $("focus-next").onclick = handleNext;
  $("btn-prev").onclick = handlePrev;
  $("focus-prev").onclick = handlePrev;
  $("btn-stop").onclick = handleStop;
  $("focus-stop-btn").onclick = handleStop;
  $("btn-random").onclick = handleRandom;
  $("focus-random").onclick = handleRandom;
  $("btn-repeat").onclick = handleRepeat;
  $("focus-repeat").onclick = handleRepeat;

  [$("pb-seek"), $("focus-seek")].forEach((slider) => {
    slider.addEventListener("input", (e) => {
      state.seeking = true;
      const v = Number(e.target.value);
      const maxV = Number(e.target.max) || 100;
      $("pb-elapsed").textContent = fmtTime(v);
      $("focus-elapsed").textContent = fmtTime(v);
      paintRangeFill($("pb-seek"), v, maxV);
      paintRangeFill($("focus-seek"), v, maxV);
    });
    slider.addEventListener("change", (e) => {
      state.seeking = false;
      const sec = Number(e.target.value);
      if (state.zone === "local") {
        const cStart = state.localTrack?.is_cue ? Math.max(0, Number(state.localTrack.cue_start || 0)) : 0;
        localAudio.currentTime = cStart + sec;
      } else transport({ action: "seek", seconds: sec }).catch((err) => toast(err.message));
    });
    slider.addEventListener("pointercancel", () => { state.seeking = false; });
    slider.addEventListener("blur", () => { state.seeking = false; });
  });

  let lastLocalSaveSec = -1;
  let cueAdvancing = false;
  localAudio.addEventListener("timeupdate", () => {
    if (state.zone === "local") {
      const cur = state.localTrack;
      if (cur?.is_cue && Number(cur.cue_end || 0) > Number(cur.cue_start || 0) && !localAudio.paused) {
        if (localAudio.currentTime >= Number(cur.cue_end) - 0.15 && !cueAdvancing) {
          cueAdvancing = true;
          setTimeout(() => { cueAdvancing = false; }, 350);
          advanceLocal(1);
          return;
        }
      }
      updatePlayerUI();
      const curSec = Math.floor(localAudio.currentTime || 0);
      if (Math.abs(curSec - lastLocalSaveSec) >= 2) {
        lastLocalSaveSec = curSec;
        saveLocalPlaybackState(true);
      }
    }
  });
  localAudio.addEventListener("play", () => { if (state.zone === "local") { saveLocalPlaybackState(true); updatePlayerUI(); sendPresence({ playing: true }); } });
  localAudio.addEventListener("pause", () => { if (state.zone === "local") { saveLocalPlaybackState(false); updatePlayerUI(); sendPresence({ playing: false }); } });
  localAudio.addEventListener("ended", () => {
    if (state.zone === "local") advanceLocal(1);
  });
  window.addEventListener("pagehide", () => {
    if (state.zone === "local" && state.localTrack) saveLocalPlaybackState(!localAudio.paused && !localAudio.ended);
  });
  localAudio.addEventListener("error", () => {
    if (state.zone === "local" && state.localTrack) {
      const hint = state.isAdmin
        ? `Trình duyệt không hỗ trợ codec bài "${state.localTrack.title}" (khuyên phát qua DAC Bit-Perfect).`
        : `Trình duyệt thiết bị này chưa hỗ trợ định dạng "${state.localTrack.title}" (hãy chọn FLAC / WAV / ALAC / MP3).`;
      toast(hint);
    }
  });

  $("search-form").addEventListener("submit", (e) => { e.preventDefault(); runSearch(); });
  let filterT = null;
  $("lib-filter-input").addEventListener("input", (e) => {
    clearTimeout(filterT);
    filterT = setTimeout(() => {
      state.libFilter = e.target.value;
      if (state.libTab === "albums") loadAlbums(true);
      else if (state.libTab === "artists") loadArtists(true);
    }, 250);
  });
  $("album-load-more").onclick = () => loadAlbums(false);
  $("artist-load-more").onclick = () => loadArtists(false);

  function setFocusQueueOpen(open) {
    state.focusQueueOpen = Boolean(open);
    $("focus-sheet").classList.toggle("is-queue-open", state.focusQueueOpen);
    $("focus-queue-toggle-btn").setAttribute("aria-expanded", String(state.focusQueueOpen));
    if (state.focusQueueOpen) loadQueue();
  }

  function setFocusTab(tab) {
    document.querySelectorAll("#focus-mobile-tabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.ftab === tab));
    $("focus-player-pane").classList.toggle("active", tab === "player");
    $("focus-queue-pane").classList.toggle("active", tab === "queue");
    setFocusQueueOpen(tab === "queue");
  }
  document.querySelectorAll("#focus-mobile-tabs .seg-btn").forEach((b) => {
    b.onclick = () => setFocusTab(b.dataset.ftab);
  });

  const openFocus = (showQueue = false) => {
    $("focus-sheet").hidden = false;
    if (window.innerWidth <= 860) {
      setFocusTab(showQueue ? "queue" : "player");
    } else {
      document.querySelectorAll("#focus-mobile-tabs .seg-btn").forEach((b) => b.classList.toggle("active", b.dataset.ftab === "player"));
      $("focus-player-pane").classList.add("active");
      $("focus-queue-pane").classList.remove("active");
      setFocusQueueOpen(showQueue);
    }
    if (!state.focusQueueOpen) loadQueue();
  };
  $("open-focus-btn").onclick = () => openFocus(false);
  $("btn-open-upnext").onclick = () => openFocus(true);
  $("focus-queue-toggle-btn").onclick = () => {
    const next = !state.focusQueueOpen;
    setFocusQueueOpen(next);
    if (window.innerWidth <= 860) setFocusTab(next ? "queue" : "player");
  };
  $("focus-hide-queue").onclick = () => {
    setFocusQueueOpen(false);
    if (window.innerWidth <= 860) setFocusTab("player");
  };
  $("home-hero-cover-btn").onclick = () => openFocus(false);
  $("home-hero-cover-btn").onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openFocus(false); } };
  $("focus-close").onclick = () => { $("focus-sheet").hidden = true; };
  $("focus-signal-btn").onclick = () => {
    $("focus-sheet").hidden = true;
    switchView("system");
  };
  $("focus-tag-btn").onclick = () => {
    const cur = state.zone === "local" ? state.localTrack : state.lastStatus?.mpd?.current;
    if (!cur?.uri) return toast("Chưa có bài hát đang phát.");
    openTrackTagModal(cur.uri);
  };

  $("tag-modal-close").onclick = () => { $("tag-modal-overlay").hidden = true; };
  $("tag-modal-overlay").addEventListener("click", (e) => { if (e.target === $("tag-modal-overlay")) $("tag-modal-overlay").hidden = true; });
  $("cmd-trigger").onclick = openCmd;
  $("cmd-close").onclick = closeCmd;
  $("cmd-overlay").addEventListener("click", (e) => { if (e.target === $("cmd-overlay")) closeCmd(); });

  let lastDesktop = window.innerWidth > 1100;
  window.addEventListener("resize", () => {
    const isDesktop = window.innerWidth > 1100;
    if (isDesktop !== lastDesktop) {
      state.inspectorOpen = isDesktop;
      lastDesktop = isDesktop;
      if (isDesktop) setDrawerOpen(false);
    }
    syncInspectorClass();
  });
  window.addEventListener("keydown", (e) => {
    const inInput = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName);
    if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
      e.preventDefault();
      if (state.authenticated) openCmd();
      return;
    }
    if (e.key === "Escape") {
      setDrawerOpen(false);
      $("cmd-overlay").hidden = true;
      $("tag-modal-overlay").hidden = true;
      $("focus-sheet").hidden = true;
      return;
    }
    if (inInput || !state.authenticated) return;
    if (e.code === "Space") { e.preventDefault(); handleToggle(); }
    else if (e.key === "ArrowRight") handleNext();
    else if (e.key === "ArrowLeft") handlePrev();
  });

  // Init
  applyTheme(state.theme);
  fetch("/relax-api/auth/me", { credentials: "same-origin", cache: "no-store" })
    .then((r) => r.json())
    .then((me) => {
      state.requireAuth = Boolean(me.require_auth);
      state.user = me.user || null;
      if (me.brand_name) state.brandName = me.brand_name;
      if (typeof me.has_navidrome === "boolean") state.hasNavidrome = me.has_navidrome;
      applyBranding();
      if (me.authenticated) showApp();
      else showAuthGate();
    })
    .catch(() => showAuthGate());
})();