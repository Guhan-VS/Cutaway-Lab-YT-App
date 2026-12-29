/* Cutaway Lab Shorts Studio — Always-Available Offline-First Mobile App */

(() => {
  const OFFLINE_QUEUE_KEY = "conceptcast_offline_actions_v1";
  const PIN_KEY = "conceptcast_studio_pin_v1";
  const THEME_KEY = "conceptcast_theme_v1";
  const API_BASE_KEY = "cutaway_api_base_v1";
  const CACHE_KEYS = {
    status: "cutaway_cache_status_v1",
    videos: "cutaway_cache_videos_v1",
    topics: "cutaway_cache_topics_v1",
    events: "cutaway_cache_events_v1",
    videoPrefix: "cutaway_cache_video_v1_",
  };

  const DEFAULT_CATALOG = {
    templates: [
      { id: "roblox_explainer", label: "Roblox-Style Concept Explainer" },
      { id: "cutaway_explainer", label: "Curiosity Cutaway (Zoom + Cross-Section)" },
      { id: "anime_breakdown", label: "Anime Explained (Motion + Physics)" },
      { id: "science_of_fails", label: "Science of Stupid (Animated Fail Replay)" },
      { id: "explainer", label: "Classic Visual Explainer" },
    ],
    themes: [
      { id: "slate_amber", label: "Dark Slate & Amber" },
      { id: "teal_night", label: "Deep Teal Lab" },
      { id: "blueprint", label: "Blueprint Ink" },
    ],
    voices: [
      { id: "en-US-AndrewNeural", label: "Andrew Neural (Natural Narrator)" },
      { id: "en-US-BrianNeural", label: "Brian Neural (Deep Explainer)" },
      { id: "en-US-AvaNeural", label: "Ava Neural (Clear Host)" },
      { id: "en-GB-RyanNeural", label: "Ryan Neural (UK Documentary)" },
    ],
  };

  const isBundledShell = window.location.protocol === "file:";

  const state = {
    view: "review",
    filter: "all",
    status: null,
    videos: [],
    topics: [],
    events: [],
    activeVideo: null,
    catalogPopulated: false,
    serverReachable: true,
    lastSyncedAt: null,
    pollTimer: null,
    syncing: false,
  };

  const TITLES = {
    review: "Review Shorts",
    queue: "Short Queue",
    activity: "Pipeline Activity",
    settings: "Studio Settings",
  };

  const STATUS_LABELS = {
    pending_review: "Pending review",
    generating: "Building",
    uploading: "Uploading",
    approved: "Approved",
    published: "Published",
    rejected: "Rejected",
    upload_failed: "Upload failed",
    generation_failed: "Build failed",
    queued: "Queued",
    queued_offline: "Queued on phone",
    completed: "Built",
    failed: "Failed",
  };

  const FIGURE_LABELS = {
    title_card: "Title Card",
    roblox_obby_jump: "Obby Jump & Gravity",
    roblox_speed_ramp: "Speed Ramp & Impact",
    roblox_physics_fail: "Balance Plank Fail",
    roblox_real_world_sim: "Blocky Chain Reaction",
    cutaway_camera_dive: "Macro Zoom Dive",
    cutaway_cross_section: "Cross-Section Cutaway",
    cutaway_heart_pressure: "Pressure & Pulse Sim",
    cutaway_slowmo_fracture: "Slow-Mo Snap Sim",
    animated_swing_fail: "Animated Swing Replay",
    animated_tipping_fail: "Tipping Physics Sim",
    animated_impact_recoil: "Impact & Recoil Sim",
    animated_chain_reaction: "Chain Reaction Sim",
    flowchart: "Flowchart",
    force_diagram: "Force Diagram",
    trajectory_arc: "Trajectory Arc",
    versus_split: "Versus Split",
    comparison_bar: "Comparison Bars",
    chart_line: "Line Chart",
    cycle_diagram: "Cycle Diagram",
    timeline: "Timeline",
    equation_steps: "Equation Steps",
    hierarchy_tree: "Hierarchy Tree",
    key_points: "Key Points",
    outro_card: "Summary Card",
  };

  function el(id) {
    return document.getElementById(id);
  }

  function normalizeBaseUrl(raw) {
    let s = String(raw || "").trim();
    if (!s) return "";
    if (!/^https?:\/\//i.test(s)) {
      s = "http://" + s;
    }
    return s.replace(/\/+$/, "");
  }

  function getApiBase() {
    if (window.CutawayNative && typeof window.CutawayNative.getServerUrl === "function") {
      try {
        const nativeUrl = normalizeBaseUrl(window.CutawayNative.getServerUrl());
        if (nativeUrl) return nativeUrl;
      } catch {
        // Fallback to localStorage
      }
    }
    const saved = normalizeBaseUrl(localStorage.getItem(API_BASE_KEY) || "");
    if (saved) return saved;
    const injected = normalizeBaseUrl(window.CUTAWAY_API_BASE || "");
    if (injected) return injected;
    return "";
  }

  function setApiBase(rawUrl) {
    const clean = normalizeBaseUrl(rawUrl);
    if (clean) {
      localStorage.setItem(API_BASE_KEY, clean);
    } else {
      localStorage.removeItem(API_BASE_KEY);
    }
    if (window.CutawayNative && typeof window.CutawayNative.setServerUrl === "function" && clean) {
      try {
        window.CutawayNative.setServerUrl(clean);
      } catch {
        // Ignore bridge error
      }
    }
    syncStaticServerLinks();
    return clean;
  }

  function apiUrl(path) {
    const base = getApiBase();
    if (/^https?:\/\//i.test(path)) return path;
    const normalizedPath = path.startsWith("/") ? path : `/${path}`;
    return base ? `${base}${normalizedPath}` : normalizedPath;
  }

  function syncStaticServerLinks() {
    const base = getApiBase();
    const apkLink = el("download-apk-link");
    if (apkLink) {
      apkLink.href = apiUrl("/api/apk");
      apkLink.hidden = isBundledShell && !base;
    }
    const qrImg = el("mobile-qr-img");
    if (qrImg) {
      if (!isBundledShell || base) {
        qrImg.src = apiUrl("/api/qr");
        qrImg.hidden = false;
      } else {
        qrImg.hidden = true;
      }
    }
    const srvInput = el("set-server-url");
    if (srvInput && document.activeElement !== srvInput) {
      srvInput.value = base || window.location.origin.replace(/^null$/, "");
    }
  }

  function readCache(key, fallback = null) {
    try {
      const raw = localStorage.getItem(key);
      if (!raw) return fallback;
      return JSON.parse(raw);
    } catch {
      return fallback;
    }
  }

  function writeCache(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      // Storage quota full; ignore gracefully
    }
  }

  function fmtDuration(sec) {
    const s = Math.max(0, Math.round(Number(sec) || 0));
    const m = Math.floor(s / 60);
    const rem = String(s % 60).padStart(2, "0");
    return `${m}:${rem}`;
  }

  function fmtTime(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toLocaleString([], {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return iso;
    }
  }

  let toastTimer = null;
  function showToast(msg) {
    const node = el("toast");
    if (!node) return;
    node.textContent = msg;
    node.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      node.hidden = true;
    }, 3400);
  }

  // Theme handling
  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(THEME_KEY, theme);
    const label = el("theme-toggle-label");
    if (label) label.textContent = theme === "dark" ? "Light mode" : "Dark mode";
    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", theme === "dark" ? "#11161D" : "#F5F1E8");
  }

  function toggleTheme() {
    const cur = document.documentElement.getAttribute("data-theme") || "dark";
    applyTheme(cur === "dark" ? "light" : "dark");
  }

  // Offline action queue (supports approve, reject, create_topic)
  function getOfflineQueue() {
    try {
      const parsed = JSON.parse(localStorage.getItem(OFFLINE_QUEUE_KEY) || "[]");
      return Array.isArray(parsed) ? parsed : [];
    } catch {
      return [];
    }
  }

  function setOfflineQueue(items) {
    localStorage.setItem(OFFLINE_QUEUE_KEY, JSON.stringify(items));
    updateOfflineBanner();
  }

  function enqueueOfflineAction(action) {
    const q = getOfflineQueue();
    const actionId = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    q.push({ ...action, action_id: actionId, queued_at: new Date().toISOString() });
    setOfflineQueue(q);
    return actionId;
  }

  function removeOfflineAction(actionId) {
    const q = getOfflineQueue().filter((item) => item.action_id !== actionId);
    setOfflineQueue(q);
  }

  function pendingActionForVideo(videoId) {
    const q = getOfflineQueue();
    for (let i = q.length - 1; i >= 0; i -= 1) {
      const item = q[i];
      if ((item.type === "approve" || item.type === "reject") && item.video_id === videoId) {
        return item;
      }
    }
    return null;
  }

  async function syncOfflineQueue(silent = false) {
    if (state.syncing) return;
    const q = getOfflineQueue();
    if (!q.length) return;
    if (!navigator.onLine) return;
    state.syncing = true;
    try {
      const res = await apiFetch("/api/sync/actions", {
        method: "POST",
        body: JSON.stringify({ actions: q }),
        timeoutMs: 12000,
      });
      const okIds = new Set(
        (res.results || []).filter((r) => r.ok).map((r) => r.action_id)
      );
      const remaining = q.filter((item) => !okIds.has(item.action_id));
      setOfflineQueue(remaining);
      state.serverReachable = true;
      if (okIds.size > 0) {
        showToast(`Synced ${okIds.size} queued action${okIds.size === 1 ? "" : "s"} to studio.`);
        await refreshAll();
      }
    } catch {
      state.serverReachable = false;
      updateOfflineBanner();
      if (!silent) showToast("Studio PC unreachable. Actions stay safely queued on phone.");
    } finally {
      state.syncing = false;
    }
  }

  function updateOfflineBanner() {
    const banner = el("offline-banner");
    const text = el("offline-banner-text");
    const syncBtn = el("sync-now-btn");
    const checkBtn = el("banner-check-btn");
    const q = getOfflineQueue();
    const browserOffline = !navigator.onLine;
    const pcUnreachable = !state.serverReachable;
    const serverInternetOffline = state.status && !state.status.worker?.connectivity?.online;

    if (el("act-offline-count")) el("act-offline-count").textContent = String(q.length);

    if (browserOffline) {
      banner.hidden = false;
      text.textContent = q.length
        ? `Offline mode. ${q.length} action(s) saved on phone and ready to auto-sync.`
        : "Offline mode. Cached Shorts stay viewable; new topics and approvals save locally.";
      syncBtn.hidden = true;
      checkBtn.hidden = false;
    } else if (pcUnreachable) {
      banner.hidden = false;
      text.textContent = q.length
        ? `Studio PC unreachable. ${q.length} action(s) queued on phone — will sync automatically.`
        : "Studio PC unreachable. Showing cached Shorts — queue topics or approvals anytime.";
      syncBtn.hidden = q.length === 0;
      checkBtn.hidden = false;
    } else if (q.length > 0) {
      banner.hidden = false;
      text.textContent = `${q.length} queued action(s) waiting to sync with the studio.`;
      syncBtn.hidden = false;
      checkBtn.hidden = true;
    } else if (serverInternetOffline) {
      banner.hidden = false;
      text.textContent = "Host PC has no internet. Videos will generate and upload once connected.";
      syncBtn.hidden = true;
      checkBtn.hidden = false;
    } else {
      banner.hidden = true;
    }
  }

  // API helper with PIN handling + timeout so phone doesn't hang off-LAN
  function savedPin() {
    return localStorage.getItem(PIN_KEY) || "";
  }

  async function apiFetch(path, options = {}) {
    const { timeoutMs = 6500, ...fetchOpts } = options;
    const headers = { ...(fetchOpts.headers || {}) };
    const pin = savedPin();
    if (pin) headers["X-Studio-Pin"] = pin;
    if (fetchOpts.body && !(fetchOpts.body instanceof FormData) && !headers["Content-Type"]) {
      headers["Content-Type"] = "application/json";
    }

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      const resp = await fetch(apiUrl(path), {
        ...fetchOpts,
        headers,
        signal: controller.signal,
      });
      if (resp.status === 401) {
        openPinDialog();
        throw new Error("Studio PIN required.");
      }
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        const err = new Error(data.detail || `Request failed (${resp.status})`);
        err.httpStatus = resp.status;
        throw err;
      }
      state.serverReachable = true;
      state.lastSyncedAt = new Date().toISOString();
      return data;
    } finally {
      clearTimeout(timer);
    }
  }

  function openPinDialog() {
    const dlg = el("pin-modal");
    if (dlg && !dlg.open) dlg.showModal();
  }

  // Navigation
  function switchView(view) {
    state.view = view;
    el("page-title").textContent = TITLES[view] || "Cutaway Lab Studio";
    document.querySelectorAll(".view").forEach((s) => {
      const match = s.id === `view-${view}`;
      s.hidden = !match;
      s.classList.toggle("active", match);
    });
    document.querySelectorAll("[data-view]").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.view === view);
    });
    if (view === "queue") {
      renderTopics();
      loadTopics();
    }
    if (view === "activity") {
      renderEvents();
      loadEvents();
    }
  }

  function populateCatalog(catalog) {
    if (state.catalogPopulated) return;
    const cat = catalog || DEFAULT_CATALOG;
    fillSelect("topic-template", cat.templates || DEFAULT_CATALOG.templates, (x) => x.id, (x) => x.label);
    fillSelect("topic-theme", cat.themes || DEFAULT_CATALOG.themes, (x) => x.id, (x) => x.label);
    fillSelect("topic-voice", cat.voices || DEFAULT_CATALOG.voices, (x) => x.id, (x) => x.label);
    state.catalogPopulated = true;
  }

  function applyStatusToUi(data, fromCache = false) {
    if (!data) return;
    state.status = data;
    const online = !fromCache && Boolean(data.worker?.connectivity?.online);
    const lat = data.worker?.connectivity?.latency_ms;

    const railChip = el("rail-conn-chip");
    const mobBtn = el("mobile-conn-btn");
    railChip.classList.toggle("conn-online", online);
    railChip.classList.toggle("conn-offline", !online);
    mobBtn.classList.toggle("conn-online", online);
    mobBtn.classList.toggle("conn-offline", !online);

    if (fromCache) {
      el("rail-conn-text").textContent = "Cached (offline)";
      el("mobile-conn-text").textContent = "Cached";
    } else {
      el("rail-conn-text").textContent = online ? `Online${lat ? ` (${lat}ms)` : ""}` : "Offline";
      el("mobile-conn-text").textContent = online ? "Online" : "Offline";
    }

    const c = data.counts || {};
    const pending = c.pending_review || 0;
    const offlineNewTopics = getOfflineQueue().filter((x) => x.type === "create_topic").length;
    const queued = (c.queued_topics || 0) + offlineNewTopics;
    const rc = el("rail-review-count");
    rc.textContent = String(pending);
    rc.hidden = pending === 0;
    const qc = el("rail-queue-count");
    qc.textContent = String(queued);
    qc.hidden = queued === 0;

    document.querySelectorAll(".chip-n").forEach((sp) => {
      const key = sp.dataset.count;
      if (key === "all") {
        sp.textContent = String(state.videos.length);
      } else {
        sp.textContent = String(c[key] || 0);
      }
    });

    populateCatalog(data.catalog);

    // Activity panel values
    el("act-version").textContent = data.app_version || "2.0.0";
    el("act-internet").textContent = fromCache
      ? "Cached snapshot (PC unreachable)"
      : online
        ? `Connected${lat ? ` (${lat} ms)` : ""}`
        : "Offline (waiting to resume)";
    el("act-worker").textContent = fromCache ? "Waiting for PC connection" : data.worker?.busy_label || "Idle";
    el("act-script").textContent = data.gemini_configured
      ? `Gemini (${data.gemini_model})`
      : "Local template (no key set)";
    el("act-voice").textContent = data.elevenlabs_configured
      ? "ElevenLabs + Edge Neural (mastered)"
      : "Edge Neural -16 LUFS (en-US-AndrewNeural)";
    const yt = data.youtube || {};
    el("act-youtube").textContent = yt.connected
      ? `Connected: ${yt.channel_title || "Authorized"}`
      : yt.client_secret_present
        ? "Secret uploaded (sign-in needed)"
        : "Not connected";
    const railSub = el("rail-yt-sub");
    if (railSub) {
      railSub.textContent = yt.connected
        ? yt.channel_title || "YouTube linked"
        : `Studio v${data.app_version || "2.0.0"}`;
    }

    el("mobile-url-text").textContent = data.mobile_url || getApiBase() || "Not set";
    if (document.activeElement !== el("set-gemini-key")) {
      el("gemini-status-hint").textContent = data.gemini_configured
        ? `Configured (${data.gemini_model}). Leave blank to keep current key.`
        : "Not configured. Using built-in local concept templates until you add a key.";
    }
    if (document.activeElement !== el("set-elevenlabs-key")) {
      el("elevenlabs-status-hint").textContent = data.elevenlabs_configured
        ? "Configured. ElevenLabs voice option is active."
        : "Optional. Leave blank to keep using free realistic Edge Neural voices.";
    }
    el("set-auto-gen").checked = Boolean(data.preferences?.auto_generate_when_online);
    el("set-auto-upload").checked = Boolean(data.preferences?.auto_upload_approved_when_online);
    el("set-default-format").value = "9x16";
    el("set-default-privacy").value = data.preferences?.default_privacy || "unlisted";

    const ytCard = el("yt-channel-card");
    if (yt.connected) {
      ytCard.hidden = false;
      el("yt-channel-name").textContent = yt.channel_title || "Authorized YouTube Channel";
      el("yt-channel-id").textContent = yt.channel_id ? `Channel ID: ${yt.channel_id}` : "";
      el("yt-status-text").textContent = "Approved videos upload automatically whenever internet is connected.";
    } else {
      ytCard.hidden = true;
      el("yt-status-text").textContent = yt.client_secret_present
        ? "OAuth client_secret.json saved. Tap Connect YouTube to sign in on your host PC."
        : "Upload your Google Cloud Desktop OAuth client_secret.json to enable automatic uploads.";
    }
    el("yt-disconnect-btn").hidden = !yt.connected;
  }

  // Instant boot hydration from localStorage
  function hydrateFromCache() {
    populateCatalog(DEFAULT_CATALOG);
    syncStaticServerLinks();

    const cachedVideos = readCache(CACHE_KEYS.videos, []);
    if (Array.isArray(cachedVideos) && cachedVideos.length) {
      state.videos = cachedVideos;
      renderVideos();
    }
    const cachedTopics = readCache(CACHE_KEYS.topics, []);
    if (Array.isArray(cachedTopics)) {
      state.topics = cachedTopics;
      renderTopics();
    }
    const cachedEvents = readCache(CACHE_KEYS.events, []);
    if (Array.isArray(cachedEvents)) {
      state.events = cachedEvents;
    }
    const cachedStatus = readCache(CACHE_KEYS.status, null);
    if (cachedStatus) {
      applyStatusToUi(cachedStatus, true);
    }
    updateOfflineBanner();
  }

  // Status & catalog
  async function loadStatus() {
    try {
      const data = await apiFetch("/api/status");
      writeCache(CACHE_KEYS.status, data);
      applyStatusToUi(data, false);
      syncStaticServerLinks();
      updateOfflineBanner();
      if (getOfflineQueue().length > 0) {
        syncOfflineQueue(true);
      }
    } catch {
      state.serverReachable = false;
      const railChip = el("rail-conn-chip");
      const mobBtn = el("mobile-conn-btn");
      railChip.classList.remove("conn-online");
      railChip.classList.add("conn-offline");
      mobBtn.classList.remove("conn-online");
      mobBtn.classList.add("conn-offline");
      el("rail-conn-text").textContent = state.videos.length ? "Cached (offline)" : "PC unreachable";
      el("mobile-conn-text").textContent = "Offline";
      updateOfflineBanner();
    }
  }

  function fillSelect(id, items, getVal, getLbl) {
    const sel = el(id);
    if (!sel) return;
    const prev = sel.value;
    sel.innerHTML = "";
    items.forEach((item) => {
      const opt = document.createElement("option");
      opt.value = getVal(item);
      opt.textContent = getLbl(item);
      sel.appendChild(opt);
    });
    if (prev && Array.from(sel.options).some((o) => o.value === prev)) {
      sel.value = prev;
    }
  }

  // Videos list
  async function loadVideos() {
    const box = el("videos-state");
    if (!state.videos.length) {
      box.hidden = false;
      box.innerHTML = "<strong>Loading Shorts</strong>Connecting to your studio or loading cached data.";
    }
    try {
      const data = await apiFetch("/api/videos");
      state.videos = data.videos || [];
      writeCache(CACHE_KEYS.videos, state.videos);
      renderVideos();
      const allCount = document.querySelector('.chip-n[data-count="all"]');
      if (allCount) allCount.textContent = String(state.videos.length);
    } catch (err) {
      state.serverReachable = false;
      if (state.videos.length > 0) {
        renderVideos();
      } else {
        box.hidden = false;
        el("videos-list").innerHTML = "";
        box.innerHTML = `<strong>Studio PC offline</strong>You can still add new Short topics in Queue — they save on your phone and auto-sync once connected. (${escapeHtml(err.message)})`;
      }
      updateOfflineBanner();
    }
  }

  function escapeHtml(str) {
    return String(str ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderVideos() {
    const box = el("videos-state");
    const list = el("videos-list");
    const filtered = state.filter === "all"
      ? state.videos
      : state.videos.filter((v) => v.status === state.filter);

    if (!filtered.length) {
      list.innerHTML = "";
      box.hidden = false;
      if (state.videos.length === 0) {
        box.innerHTML = "<strong>No Shorts yet</strong>Open Queue to add your first vertical concept Short.";
      } else {
        box.innerHTML = `<strong>Nothing in ${escapeHtml(STATUS_LABELS[state.filter] || state.filter)}</strong>Pick another filter tab or add a new topic.`;
      }
      return;
    }

    box.hidden = true;
    list.innerHTML = filtered
      .map((v, idx) => {
        const queuedAction = pendingActionForVideo(v.id);
        const stLabel = STATUS_LABELS[v.status] || v.status;
        const showProgress = v.status === "generating" || v.status === "uploading";
        const loadAttr = idx < 3 ? 'fetchpriority="high"' : 'loading="lazy"';
        const thumbUrl = apiUrl(`/api/videos/${encodeURIComponent(v.id)}/thumbnail`);
        const thumb = v.has_thumbnail
          ? `<img src="${escapeHtml(thumbUrl)}" width="640" height="360" alt="${escapeHtml(v.title)}" ${loadAttr}>`
          : `<div class="thumb-placeholder">${escapeHtml(v.stage_label || "Rendering figure frames...")}</div>`;
        const dur = v.duration_seconds > 0 ? `<span class="thumb-duration">${fmtDuration(v.duration_seconds)}</span>` : "";
        const pendingBadge = queuedAction
          ? `<span class="sync-pending-tag">Pending ${escapeHtml(queuedAction.type)}</span>`
          : "";
        const meta = [
          v.scene_count ? `${v.scene_count} figures` : "",
          v.script_source ? (v.script_source.startsWith("gemini") ? "Gemini AI" : "Local template") : "",
          v.privacy || "",
        ]
          .filter(Boolean)
          .join(" · ");

        return `
          <button type="button" class="video-card" data-open-video="${escapeHtml(v.id)}">
            <div class="thumb-wrap">${thumb}${dur}</div>
            <div class="card-body">
              <div class="card-top-row">
                <span class="status-tag status-${escapeHtml(v.status)}">${escapeHtml(stLabel)}</span>
                ${pendingBadge || `<span class="format-label">${escapeHtml(v.format === "9x16" ? "9:16 Short" : "16:9")}</span>`}
              </div>
              <h3 class="card-title">${escapeHtml(v.title)}</h3>
              <div class="card-meta">${escapeHtml(meta || v.stage_label || "")}</div>
              ${
                showProgress
                  ? `<div class="progress-track" aria-label="Progress ${v.progress}%"><div class="progress-fill" style="width:${Number(v.progress || 5)}%"></div></div>`
                  : ""
              }
            </div>
          </button>
        `;
      })
      .join("");

    list.querySelectorAll("[data-open-video]").forEach((card) => {
      card.addEventListener("click", () => openVideoModal(card.dataset.openVideo));
    });
  }

  // Review Modal (uses cached detail automatically when offline)
  async function openVideoModal(videoId) {
    let v = null;
    try {
      const data = await apiFetch(`/api/videos/${encodeURIComponent(videoId)}`);
      v = data.video;
      writeCache(CACHE_KEYS.videoPrefix + videoId, v);
    } catch {
      v = readCache(CACHE_KEYS.videoPrefix + videoId, null)
        || state.videos.find((x) => x.id === videoId)
        || null;
      if (!v) {
        showToast("Video details are not cached on this device yet.");
        return;
      }
      showToast("Showing cached storyboard & details (PC unreachable).");
    }

    state.activeVideo = v;
    const queuedAction = pendingActionForVideo(v.id);
    el("modal-status-label").textContent = queuedAction
      ? `Queued ${queuedAction.type} (waiting to sync)`
      : (STATUS_LABELS[v.status] || v.status);
    el("modal-video-title").textContent = v.title;

    const wrap = el("modal-player-wrap");
    wrap.classList.toggle("vertical", v.format === "9x16");
    const player = el("modal-video-player");
    player.innerHTML = "";
    if (v.has_video_file) {
      const pinQ = savedPin() ? `?pin=${encodeURIComponent(savedPin())}` : "";
      player.src = apiUrl(`/api/videos/${encodeURIComponent(v.id)}/stream${pinQ}`);
      player.poster = v.has_thumbnail ? apiUrl(`/api/videos/${encodeURIComponent(v.id)}/thumbnail`) : "";
      const track = document.createElement("track");
      track.kind = "captions";
      track.label = "English (CC file)";
      track.srclang = "en";
      track.default = false;
      track.src = apiUrl(`/api/videos/${encodeURIComponent(v.id)}/captions`);
      player.appendChild(track);
    } else {
      player.removeAttribute("src");
      player.removeAttribute("poster");
    }

    const parts = [
      v.duration_seconds ? `Duration ${fmtDuration(v.duration_seconds)}` : "Rendering",
      v.format === "9x16" ? "9:16 Short" : "16:9 Landscape",
      v.voice_source ? `Voice: ${v.voice_source}` : "",
      v.script_source ? `Script: ${v.script_source}` : "",
    ].filter(Boolean);
    el("modal-meta-strip").innerHTML = parts
      .map((p) => `<span class="meta-item">${escapeHtml(p)}</span>`)
      .join("");

    const ytLink = el("modal-yt-link");
    if (v.youtube_url) {
      ytLink.href = v.youtube_url;
      ytLink.hidden = false;
    } else {
      ytLink.hidden = true;
    }

    const scenes = v.storyboard?.scenes || [];
    el("modal-scene-count").textContent = `${scenes.length} scene${scenes.length === 1 ? "" : "s"}`;
    el("modal-storyboard").innerHTML = scenes.length
      ? scenes
          .map((s, idx) => {
            const fig = s.figure || {};
            const kindLabel = FIGURE_LABELS[fig.kind] || fig.kind || "Figure";
            const formula = fig.formula
              ? `<div class="scene-formula">${escapeHtml(fig.formula)}</div>`
              : "";
            const chips = (fig.items || [])
              .slice(0, 6)
              .map((it) => {
                const lbl = it.label || it.year || "";
                const val = it.value !== undefined ? ` (${it.value})` : "";
                return lbl ? `<span class="scene-item-chip">${escapeHtml(lbl + val)}</span>` : "";
              })
              .join("");
            return `
              <article class="scene-card">
                <div class="scene-head">
                  <strong>Scene ${idx + 1}: ${escapeHtml(s.title || "")}</strong>
                  <span class="scene-kind">${escapeHtml(kindLabel)}</span>
                </div>
                ${fig.heading ? `<div class="scene-heading">${escapeHtml(fig.heading)}</div>` : ""}
                ${formula}
                ${chips ? `<div class="scene-items">${chips}</div>` : ""}
                <p class="scene-narration">${escapeHtml(s.narration || "")}</p>
              </article>
            `;
          })
          .join("")
      : `<p class="muted-text">Storyboard will appear once generation completes or syncs.</p>`;

    el("rev-title").value = v.title || "";
    el("rev-desc").value = v.description || "";
    el("rev-tags").value = (v.tags || []).join(", ");
    el("rev-privacy").value = v.privacy || "unlisted";
    el("rev-note").value = v.review_note || "";

    const canApprove = Boolean(v.has_video_file) && v.status !== "published";
    el("rev-approve-btn").disabled = !canApprove;
    el("rev-approve-btn").textContent =
      v.status === "published"
        ? "Already Published"
        : queuedAction?.type === "approve"
          ? "Queued Approve on Phone"
          : v.status === "approved"
            ? "Queued for Upload"
            : "Approve & Publish";

    el("review-modal").showModal();
  }

  function closeVideoModal() {
    const dlg = el("review-modal");
    const player = el("modal-video-player");
    player.pause();
    if (dlg.open) dlg.close();
  }

  function readModalMeta() {
    return {
      title: el("rev-title").value.trim(),
      description: el("rev-desc").value.trim(),
      tags: el("rev-tags")
        .value.split(",")
        .map((t) => t.trim())
        .filter(Boolean),
      privacy: el("rev-privacy").value,
      note: el("rev-note").value.trim(),
    };
  }

  async function saveVideoMetadata() {
    if (!state.activeVideo) return;
    const meta = readModalMeta();
    try {
      await apiFetch(`/api/videos/${encodeURIComponent(state.activeVideo.id)}`, {
        method: "PATCH",
        body: JSON.stringify({
          title: meta.title,
          description: meta.description,
          tags: meta.tags,
          privacy: meta.privacy,
        }),
      });
      showToast("Metadata saved.");
      await loadVideos();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function approveActiveVideo() {
    if (!state.activeVideo) return;
    const vid = state.activeVideo.id;
    const meta = readModalMeta();
    if (!navigator.onLine) {
      enqueueOfflineAction({ type: "approve", video_id: vid, ...meta });
      showToast("Saved on phone. Will approve & upload automatically when connected.");
      renderVideos();
      closeVideoModal();
      return;
    }
    try {
      const res = await apiFetch(`/api/videos/${encodeURIComponent(vid)}/approve`, {
        method: "POST",
        body: JSON.stringify(meta),
        timeoutMs: 10000,
      });
      showToast(res.video?.stage_label || "Approved for YouTube upload.");
      closeVideoModal();
      await refreshAll();
    } catch {
      enqueueOfflineAction({ type: "approve", video_id: vid, ...meta });
      showToast("PC unreachable right now. Approval saved on phone to auto-sync.");
      renderVideos();
      closeVideoModal();
    }
  }

  async function rejectActiveVideo() {
    if (!state.activeVideo) return;
    const vid = state.activeVideo.id;
    const note = el("rev-note").value.trim();
    if (!navigator.onLine) {
      enqueueOfflineAction({ type: "reject", video_id: vid, note });
      showToast("Rejection saved on phone.");
      renderVideos();
      closeVideoModal();
      return;
    }
    try {
      await apiFetch(`/api/videos/${encodeURIComponent(vid)}/reject`, {
        method: "POST",
        body: JSON.stringify({ note }),
        timeoutMs: 10000,
      });
      showToast("Video rejected.");
      closeVideoModal();
      await refreshAll();
    } catch {
      enqueueOfflineAction({ type: "reject", video_id: vid, note });
      showToast("PC unreachable. Rejection queued on phone.");
      renderVideos();
      closeVideoModal();
    }
  }

  async function regenerateActiveVideo() {
    if (!state.activeVideo) return;
    try {
      await apiFetch(`/api/videos/${encodeURIComponent(state.activeVideo.id)}/regenerate`, {
        method: "POST",
      });
      showToast("Started regenerating a fresh version.");
      closeVideoModal();
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  }

  async function deleteActiveVideo() {
    if (!state.activeVideo) return;
    if (!window.confirm("Delete this generated video and its files?")) return;
    try {
      await apiFetch(`/api/videos/${encodeURIComponent(state.activeVideo.id)}`, {
        method: "DELETE",
      });
      showToast("Video deleted.");
      closeVideoModal();
      await refreshAll();
    } catch (err) {
      showToast(err.message);
    }
  }

  // Topics Queue (merges server queue + offline phone outbox)
  function renderTopics() {
    const box = el("topics-state");
    const list = el("topics-list");
    const offlineItems = getOfflineQueue()
      .filter((item) => item.type === "create_topic")
      .map((item) => ({
        id: `offline:${item.action_id}`,
        action_id: item.action_id,
        title: item.topic?.title || "Untitled Short",
        category: item.topic?.category || "Curiosity Cutaways",
        format: "9x16",
        target_seconds: item.topic?.target_seconds || 45,
        privacy: item.topic?.privacy || "unlisted",
        status: "queued_offline",
        offline: true,
      }))
      .reverse();

    const combined = [...offlineItems, ...(state.topics || [])];
    el("queue-summary").textContent = `${combined.length} topic${combined.length === 1 ? "" : "s"} tracked${offlineItems.length ? ` (${offlineItems.length} waiting on phone)` : ""}`;

    if (!combined.length) {
      list.innerHTML = "";
      box.hidden = false;
      box.innerHTML = "<strong>No topics queued</strong>Add a Short concept on the left — works even when offline.";
      return;
    }

    box.hidden = true;
    list.innerHTML = combined
      .map(
        (t) => `
        <div class="topic-row">
          <div class="topic-row-head">
            <h3>${escapeHtml(t.title)}</h3>
            <span class="status-tag status-${escapeHtml(t.status)}">${escapeHtml(STATUS_LABELS[t.status] || t.status)}</span>
          </div>
          <div class="topic-row-meta">${escapeHtml(t.category)} · ${escapeHtml(t.format === "9x16" ? "9:16 Short" : "16:9")} · ~${Number(t.target_seconds)}s · ${escapeHtml(t.privacy)}${t.offline ? " · Syncs automatically" : ""}</div>
          ${t.error_message ? `<div class="form-error">${escapeHtml(t.error_message)}</div>` : ""}
          <div class="btn-row">
            ${t.offline
              ? `<button type="button" class="danger-outline-btn small-btn" data-del-offline="${escapeHtml(t.action_id)}">Remove</button>`
              : `
                ${t.status === "queued" || t.status === "failed" ? `<button type="button" class="secondary-btn small-btn" data-gen-topic="${escapeHtml(t.id)}">Generate Now</button>` : ""}
                ${t.video_id ? `<button type="button" class="secondary-btn small-btn" data-open-topic-video="${escapeHtml(t.video_id)}">View Video</button>` : ""}
                <button type="button" class="danger-outline-btn small-btn" data-del-topic="${escapeHtml(t.id)}">Delete</button>
              `
            }
          </div>
        </div>
      `
      )
      .join("");

    list.querySelectorAll("[data-del-offline]").forEach((b) =>
      b.addEventListener("click", () => {
        removeOfflineAction(b.dataset.delOffline);
        showToast("Removed queued offline topic.");
        renderTopics();
      })
    );
    list.querySelectorAll("[data-gen-topic]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/topics/${encodeURIComponent(b.dataset.genTopic)}/generate`, { method: "POST" });
          showToast("Video generation started.");
          await refreshAll();
        } catch (err) {
          showToast(err.message);
        }
      })
    );
    list.querySelectorAll("[data-open-topic-video]").forEach((b) =>
      b.addEventListener("click", () => openVideoModal(b.dataset.openTopicVideo))
    );
    list.querySelectorAll("[data-del-topic]").forEach((b) =>
      b.addEventListener("click", async () => {
        try {
          await apiFetch(`/api/topics/${encodeURIComponent(b.dataset.delTopic)}`, { method: "DELETE" });
          showToast("Topic removed.");
          await loadTopics();
          await loadStatus();
        } catch (err) {
          showToast(err.message);
        }
      })
    );
  }

  async function loadTopics() {
    try {
      const data = await apiFetch("/api/topics");
      state.topics = data.topics || [];
      writeCache(CACHE_KEYS.topics, state.topics);
      renderTopics();
    } catch {
      state.serverReachable = false;
      renderTopics();
      updateOfflineBanner();
    }
  }

  async function submitTopicForm(generateNow) {
    const errBox = el("topic-form-error");
    errBox.hidden = true;
    const title = el("topic-title").value.trim();
    if (title.length < 2) {
      errBox.textContent = "Enter a concept title (at least 2 characters).";
      errBox.hidden = false;
      return;
    }
    const payload = {
      title,
      notes: el("topic-notes").value.trim(),
      category: el("topic-category").value.trim() || "Roblox Real-World Physics",
      template: el("topic-template").value || "roblox_explainer",
      format: "9x16",
      theme: el("topic-theme").value || "slate_amber",
      voice: el("topic-voice").value || "en-US-AndrewNeural",
      target_seconds: Number(el("topic-duration").value || 45),
      privacy: el("topic-privacy").value || "unlisted",
      generate_now: generateNow,
    };

    if (!navigator.onLine) {
      const offlineTopic = { ...payload };
      delete offlineTopic.generate_now;
      enqueueOfflineAction({ type: "create_topic", topic: offlineTopic });
      el("topic-title").value = "";
      el("topic-notes").value = "";
      showToast("Saved on phone. Will send to studio automatically when online.");
      renderTopics();
      return;
    }

    try {
      await apiFetch("/api/topics", { method: "POST", body: JSON.stringify(payload), timeoutMs: 10000 });
      el("topic-title").value = "";
      el("topic-notes").value = "";
      showToast(generateNow ? "Queued and started generating." : "Topic added to queue.");
      await refreshAll();
      if (generateNow) switchView("review");
    } catch (err) {
      if (err.httpStatus && err.httpStatus < 500) {
        errBox.textContent = err.message;
        errBox.hidden = false;
      } else {
        const offlineTopic = { ...payload };
        delete offlineTopic.generate_now;
        enqueueOfflineAction({ type: "create_topic", topic: offlineTopic });
        el("topic-title").value = "";
        el("topic-notes").value = "";
        showToast("Studio PC unreachable. Topic saved on phone to auto-sync.");
        renderTopics();
      }
    }
  }

  // Events
  function renderEvents() {
    const box = el("events-state");
    const list = el("events-list");
    if (!state.events.length) {
      list.innerHTML = "";
      box.hidden = false;
      box.innerHTML = "<strong>No events logged yet</strong>Activity appears here as the worker runs.";
      return;
    }
    box.hidden = true;
    list.innerHTML = state.events
      .map(
        (e) => `
        <li class="event-item level-${escapeHtml(e.level)}">
          <div class="event-meta">
            <span>${escapeHtml(e.source)}</span>
            <span>${escapeHtml(fmtTime(e.created_at))}</span>
          </div>
          <div>${escapeHtml(e.message)}</div>
        </li>
      `
      )
      .join("");
  }

  async function loadEvents() {
    try {
      const data = await apiFetch("/api/events?limit=60");
      state.events = data.events || [];
      writeCache(CACHE_KEYS.events, state.events);
      renderEvents();
    } catch {
      renderEvents();
    }
  }

  async function refreshAll() {
    await Promise.all([loadVideos(), loadStatus()]);
    if (state.view === "queue") await loadTopics();
    if (state.view === "activity") await loadEvents();
  }

  // Event wiring
  function bindEvents() {
    document.querySelectorAll("[data-view]").forEach((btn) => {
      btn.addEventListener("click", () => switchView(btn.dataset.view));
    });

    document.querySelectorAll(".filter-chip").forEach((chip) => {
      chip.addEventListener("click", () => {
        state.filter = chip.dataset.filter;
        document.querySelectorAll(".filter-chip").forEach((c) => {
          const active = c === chip;
          c.classList.toggle("active", active);
          c.setAttribute("aria-selected", String(active));
        });
        renderVideos();
      });
    });

    el("refresh-btn").addEventListener("click", async () => {
      await syncOfflineQueue(true);
      await refreshAll();
      showToast(state.serverReachable ? "Refreshed from studio." : "Showing cached data (PC unreachable).");
    });

    el("sync-now-btn").addEventListener("click", () => syncOfflineQueue(false));

    async function probeInternet() {
      try {
        const res = await apiFetch("/api/connectivity/check", { method: "POST" });
        showToast(res.online ? "Internet connected." : "Still offline.");
        await refreshAll();
      } catch {
        showToast("Studio PC unreachable. Check Wi-Fi or Server URL in Settings.");
      }
    }

    el("mobile-conn-btn").addEventListener("click", probeInternet);
    el("check-net-btn").addEventListener("click", probeInternet);
    el("banner-check-btn").addEventListener("click", probeInternet);

    // Server URL switcher in Settings
    const saveSrvBtn = el("save-server-url-btn");
    if (saveSrvBtn) {
      saveSrvBtn.addEventListener("click", async () => {
        const raw = el("set-server-url").value.trim();
        const clean = setApiBase(raw);
        el("server-url-hint").textContent = clean
          ? `Server set to ${clean}. Testing connection...`
          : "Using same-origin server URL.";
        await refreshAll();
        await syncOfflineQueue(true);
        el("server-url-hint").textContent = state.serverReachable
          ? `Connected to ${clean || window.location.origin}.`
          : `Saved ${clean || "default"}. Currently unreachable — offline queue remains active.`;
        showToast(state.serverReachable ? "Connected to studio server." : "Server saved (offline mode active).");
      });
    }

    const resetSrvBtn = el("reset-server-url-btn");
    if (resetSrvBtn) {
      resetSrvBtn.addEventListener("click", async () => {
        localStorage.removeItem(API_BASE_KEY);
        const fallback = isBundledShell ? getApiBase() : "";
        el("set-server-url").value = fallback;
        syncStaticServerLinks();
        await refreshAll();
        showToast("Reset server URL to default.");
      });
    }

    // Voice preview audition
    el("preview-voice-btn").addEventListener("click", async () => {
      const btn = el("preview-voice-btn");
      const audio = el("voice-preview-audio");
      const hint = el("voice-preview-hint");
      const voice = el("topic-voice").value || "en-US-AndrewNeural";
      btn.disabled = true;
      btn.textContent = "Loading...";
      hint.textContent = `Synthesizing preview for ${voice}...`;
      try {
        audio.src = apiUrl(`/api/voices/preview?voice=${encodeURIComponent(voice)}&t=${Date.now()}`);
        audio.hidden = false;
        await audio.play();
        hint.textContent = `Playing mastered preview: ${voice}`;
      } catch {
        hint.textContent = "Preview requires connection to the studio PC.";
      } finally {
        btn.disabled = false;
        btn.textContent = "Preview Voice";
      }
    });

    el("theme-toggle-desktop").addEventListener("click", toggleTheme);
    el("theme-toggle-mobile").addEventListener("click", toggleTheme);

    el("topic-form").addEventListener("submit", (e) => {
      e.preventDefault();
      submitTopicForm(false);
    });
    el("generate-now-btn").addEventListener("click", () => submitTopicForm(true));

    el("modal-close-btn").addEventListener("click", closeVideoModal);
    el("review-modal").addEventListener("close", () => {
      el("modal-video-player").pause();
    });
    el("rev-save-meta-btn").addEventListener("click", saveVideoMetadata);
    el("rev-approve-btn").addEventListener("click", approveActiveVideo);
    el("rev-reject-btn").addEventListener("click", rejectActiveVideo);
    el("rev-regen-btn").addEventListener("click", regenerateActiveVideo);
    el("rev-delete-btn").addEventListener("click", deleteActiveVideo);

    const presetMeta = {
      roblox_explainer: { category: "Roblox Real-World Physics", placeholder: "e.g. Why Doubling Speed Makes Crashes 4x Harder" },
      cutaway_explainer: { category: "Curiosity Cutaways", placeholder: "e.g. What Actually Happens If You Stop Blinking?" },
      anime_breakdown: { category: "Anime Explained", placeholder: "e.g. The Real Physics Behind Super-Speed Anime Dashes" },
      science_of_fails: { category: "Science of Stupid", placeholder: "e.g. Why Jumping Off a Moving Swing Ends Badly" },
    };
    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const id = btn.dataset.preset;
        document.querySelectorAll(".preset-btn").forEach((b) => b.classList.toggle("active", b === btn));
        const sel = el("topic-template");
        if (sel) sel.value = id;
        const meta = presetMeta[id];
        if (meta) {
          el("topic-category").value = meta.category;
          el("topic-title").placeholder = meta.placeholder;
        }
      });
    });

    el("copy-url-btn").addEventListener("click", async () => {
      const url = el("mobile-url-text").textContent.trim();
      try {
        await navigator.clipboard.writeText(url);
        showToast("Copied phone URL.");
      } catch {
        showToast(url);
      }
    });

    el("settings-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const fb = el("settings-feedback");
      fb.hidden = true;
      const payload = {
        auto_generate_when_online: el("set-auto-gen").checked,
        auto_upload_approved_when_online: el("set-auto-upload").checked,
        default_format: el("set-default-format").value,
        default_privacy: el("set-default-privacy").value,
      };
      const key = el("set-gemini-key").value.trim();
      if (key) payload.gemini_api_key = key;
      const elKey = el("set-elevenlabs-key").value.trim();
      if (elKey) payload.elevenlabs_api_key = elKey;
      const pinVal = el("set-pin").value.trim();
      if (pinVal) {
        payload.studio_pin = pinVal;
        localStorage.setItem(PIN_KEY, pinVal);
      }
      try {
        await apiFetch("/api/settings", { method: "POST", body: JSON.stringify(payload) });
        el("set-gemini-key").value = "";
        el("set-elevenlabs-key").value = "";
        fb.textContent = "Settings saved.";
        fb.hidden = false;
        await loadStatus();
      } catch (err) {
        fb.textContent = err.message;
        fb.hidden = false;
      }
    });

    el("yt-secret-file").addEventListener("change", async (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const fb = el("yt-feedback");
      const form = new FormData();
      form.append("file", file);
      try {
        await apiFetch("/api/youtube/secret", { method: "POST", body: form });
        fb.textContent = "client_secret.json saved. Now tap Connect YouTube.";
        fb.hidden = false;
        await loadStatus();
      } catch (err) {
        fb.textContent = err.message;
        fb.hidden = false;
      }
    });

    el("yt-connect-btn").addEventListener("click", async () => {
      const fb = el("yt-feedback");
      try {
        const res = await apiFetch("/api/youtube/connect", { method: "POST" });
        fb.textContent = res.message || "Browser sign-in opened on host PC.";
        fb.hidden = false;
      } catch (err) {
        fb.textContent = err.message;
        fb.hidden = false;
      }
    });

    el("yt-disconnect-btn").addEventListener("click", async () => {
      try {
        await apiFetch("/api/youtube/disconnect", { method: "POST" });
        showToast("YouTube account disconnected.");
        await loadStatus();
      } catch (err) {
        showToast(err.message);
      }
    });

    el("pin-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const val = el("pin-input").value.trim();
      localStorage.setItem(PIN_KEY, val);
      el("pin-error").hidden = true;
      try {
        await apiFetch("/api/status");
        el("pin-modal").close();
        await refreshAll();
      } catch {
        el("pin-error").textContent = "Invalid PIN. Try again.";
        el("pin-error").hidden = false;
      }
    });

    window.addEventListener("online", () => {
      updateOfflineBanner();
      syncOfflineQueue(true);
      refreshAll();
    });
    window.addEventListener("offline", updateOfflineBanner);
  }

  function registerSW() {
    if (!isBundledShell && "serviceWorker" in navigator) {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    }
  }

  // Expose native Android shell bridge hooks
  window.CutawayApp = {
    setServerUrl(url) {
      setApiBase(url);
      refreshAll().then(() => syncOfflineQueue(true));
    },
    refresh() {
      refreshAll();
    },
    syncNow() {
      syncOfflineQueue(false);
    },
  };

  // Boot: hydrate cached UI immediately so app opens instantaneously offline or online
  applyTheme(localStorage.getItem(THEME_KEY) || "dark");
  bindEvents();
  hydrateFromCache();
  registerSW();
  refreshAll();
  syncOfflineQueue(true);

  state.pollTimer = setInterval(() => {
    if (document.visibilityState === "visible") {
      loadStatus();
      if (state.videos.some((v) => v.status === "generating" || v.status === "uploading")) {
        loadVideos();
      }
    }
  }, 5000);
})();
