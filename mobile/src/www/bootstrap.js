/* Tasmee3 / Same3 (سمع) — mobile native bootstrap.
 *
 * Runs inside the Capacitor WebView before the existing SPA (app.js).
 * Responsibilities:
 *   1. Boot Pyodide + selected wheels offline, unpack the packaged FastAPI app,
 *      restore the SQLite database from IndexedDB, and initialize the app.
 *   2. Route window.fetch("/api/*") into the in-page FastAPI app (serialized),
 *      handling /api/check and live chunks with client-side audio conversion and
 *      serving /api/listen from IndexedDB + everyayah.com.
 *   3. Connect the Python transcriber to the native whisper.cpp plugin.
 *   4. Persist the SQLite database back to IndexedDB after mutating requests.
 *   5. Wire native shell features: SplashScreen, StatusBar, Network, Android
 *      back button, and background/lock-screen audio playback via NativeAudio.
 */
(() => {
  "use strict";

  const MOBILE_VERSION = window.__TASMEE3_MOBILE_VERSION__ || "0.1.0";
  const PYODIDE_PACKAGES = [
    "sqlite3",
    "numpy",
    "pydantic",
    "pydantic-core",
    "annotated-types",
    "typing-extensions",
    "anyio",
    "sniffio",
    "idna",
  ];

  const DB_KEY = "tasmee3_history_db_v1";
  const AUDIO_CACHE_LIMIT_BYTES = 160 * 1024 * 1024;
  const AUDIO_ERROR_DETAIL =
    "تعذر تشغيل التلاوة الصحيحة: يتطلب الاستماع للآية اتصالاً بالإنترنت في المرة الأولى فقط (الملفات الصوتية غير مضمّنة في البرنامج).";
  const DEFAULT_RECITER_ID = "alafasy";
  const RECITER_FOLDERS = {
    alafasy: "Alafasy_128kbps",
    husary: "Husary_128kbps",
    minshawy: "Minshawy_Murattal_128kbps",
    abdulbasit: "Abdul_Basit_Murattal_192kbps",
    ghamdi: "Ghamadi_40kbps",
    shuraim: "Saood_ash-Shuraym_128kbps",
    muaiqly: "MaherAlMuaiqly128kbps",
    juhani: "Abdullaah_3awwaad_Al-Juhaynee_128kbps",
    sudais: "Abdurrahmaan_As-Sudais_192kbps",
    dussary: "Yasser_Ad-Dussary_128kbps",
    qatami: "Nasser_Alqatami_128kbps",
    ayyoub: "Muhammad_Ayyoub_128kbps",
    shatri: "Abu_Bakr_Ash-Shaatree_128kbps",
    rifai: "Hani_Rifai_192kbps",
    hudhaify: "Hudhaify_128kbps",
    ajamy: "ahmed_ibn_ali_al_ajamy_128kbps",
  };
  function resolveReciterInfo(rawId) {
    const id = String(rawId || DEFAULT_RECITER_ID).trim().toLowerCase();
    if (Object.prototype.hasOwnProperty.call(RECITER_FOLDERS, id)) {
      return { id, folder: RECITER_FOLDERS[id] };
    }
    return { id: DEFAULT_RECITER_ID, folder: RECITER_FOLDERS[DEFAULT_RECITER_ID] };
  }
  const UPDATE_API_URL =
    "https://api.github.com/repos/mobadawyx4/tasmee3-quran/releases/latest";
  const UPDATE_LATEST_PAGE_URL =
    "https://github.com/mobadawyx4/tasmee3-quran/releases/latest";
  const UPDATE_ASSET_NAME = "Tasmee3-Android.apk";
  const UPDATE_DOWNLOAD_BASE =
    "https://github.com/mobadawyx4/tasmee3-quran/releases/download";
  const UPDATE_RAW_PACKAGE_URL =
    "https://raw.githubusercontent.com/mobadawyx4/tasmee3-quran/main/mobile/package.json";
  const UPDATE_DISMISSED_KEY = "tasmee3_dismissed_update_version";
  const UPDATE_AUTO_CHECK_INTERVAL_MS = 15 * 60 * 1000;
  const UPDATE_RETRY_AFTER_ERROR_MS = 60 * 1000;
  const ARABIC_DIGITS = ["٠", "١", "٢", "٣", "٤", "٥", "٦", "٧", "٨", "٩"];

  const originalFetch = window.fetch.bind(window);

  let pyodide = null;
  let mobileHandleRequest = null;
  let apiQueue = Promise.resolve();
  let bootFinished = false;

  // -------------------------------------------------------------------------
  // Small utilities
  // -------------------------------------------------------------------------

  function getPlugin(name) {
    try {
      const cap = window.Capacitor;
      if (!cap || !cap.Plugins) return null;
      return cap.Plugins[name] || null;
    } catch (_) {
      return null;
    }
  }

  function getEl(id) {
    return document.getElementById(id);
  }

  function base64ToUint8Array(b64) {
    const bin = atob(b64 || "");
    const len = bin.length;
    const out = new Uint8Array(len);
    for (let i = 0; i < len; i += 1) out[i] = bin.charCodeAt(i);
    return out;
  }

  function uint8ArrayToBase64(bytes) {
    let binary = "";
    const chunk = 0x8000;
    for (let i = 0; i < bytes.length; i += chunk) {
      binary += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk));
    }
    return btoa(binary);
  }

  function toArabicDigits(value) {
    return String(value).replace(/\d/g, (d) => ARABIC_DIGITS[Number(d)]);
  }

  function formatTime(seconds) {
    const total = Math.max(0, Math.floor(Number(seconds) || 0));
    const m = Math.floor(total / 60);
    const s = total % 60;
    return toArabicDigits(`${m}:${String(s).padStart(2, "0")}`);
  }

  function jsonResponse(status, payload) {
    return new Response(JSON.stringify(payload), {
      status,
      headers: { "content-type": "application/json; charset=utf-8" },
    });
  }

  // -------------------------------------------------------------------------
  // Boot overlay UI
  // -------------------------------------------------------------------------

  function setBootProgress(percent, text) {
    const bar = getEl("tasmee3-boot-bar");
    const status = getEl("tasmee3-boot-status");
    const pct = Math.max(0, Math.min(100, Number(percent) || 0));
    if (bar) bar.style.width = `${pct}%`;
    if (status && text) status.textContent = text;
  }

  function showBootError(error) {
    const message =
      (error && (error.userMessage || error.message)) ||
      "تعذر تشغيل التطبيق. حاول مجدداً.";
    const box = getEl("tasmee3-boot-error");
    const text = getEl("tasmee3-boot-error-text");
    if (text) text.textContent = message;
    if (box) box.classList.remove("hidden");
    setBootProgress(100, "تعذر التشغيل");
    try {
      console.error("[tasmee3-mobile] boot error:", error);
    } catch (_) {}
    hideNativeSplash();
  }

  let toastTimer = null;
  function showToast(message, duration = 3200) {
    if (!document.body) return;
    let el = document.getElementById("tasmee3-mobile-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "tasmee3-mobile-toast";
      el.className = "m-status-toast";
      el.setAttribute("role", "status");
      el.setAttribute("aria-live", "polite");
      document.body.appendChild(el);
    }
    el.textContent = message;
    el.classList.add("is-visible");
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      el.classList.remove("is-visible");
    }, duration);
  }

  // -------------------------------------------------------------------------
  // IndexedDB persistence (SQLite database + reference audio cache)
  // -------------------------------------------------------------------------

  let idbPromise = null;

  function openIdb() {
    if (typeof indexedDB === "undefined") return Promise.resolve(null);
    if (idbPromise) return idbPromise;
    idbPromise = new Promise((resolve) => {
      let req;
      try {
        req = indexedDB.open("tasmee3_mobile", 1);
      } catch (_) {
        resolve(null);
        return;
      }
      req.onupgradeneeded = () => {
        try {
          const db = req.result;
          if (!db.objectStoreNames.contains("kv")) db.createObjectStore("kv");
          if (!db.objectStoreNames.contains("audio")) db.createObjectStore("audio");
        } catch (_) {}
      };
      req.onsuccess = () => resolve(req.result || null);
      req.onerror = () => resolve(null);
      req.onblocked = () => resolve(null);
      req.onversionchange = () => {
        try {
          req.result.close();
        } catch (_) {}
      };
    });
    return idbPromise;
  }

  function idbGet(store, key) {
    return openIdb().then(
      (db) =>
        new Promise((resolve) => {
          if (!db) {
            resolve(null);
            return;
          }
          try {
            const tx = db.transaction(store, "readonly");
            const req = tx.objectStore(store).get(key);
            req.onsuccess = () => resolve(req.result === undefined ? null : req.result);
            req.onerror = () => resolve(null);
            tx.onabort = () => resolve(null);
          } catch (_) {
            resolve(null);
          }
        })
    );
  }

  function idbPut(store, key, value) {
    return openIdb().then(
      (db) =>
        new Promise((resolve) => {
          if (!db) {
            resolve(false);
            return;
          }
          try {
            const tx = db.transaction(store, "readwrite");
            tx.objectStore(store).put(value, key);
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => resolve(false);
            tx.onabort = () => resolve(false);
          } catch (_) {
            resolve(false);
          }
        })
    );
  }

  function idbDelete(store, key) {
    return openIdb().then(
      (db) =>
        new Promise((resolve) => {
          if (!db) {
            resolve(false);
            return;
          }
          try {
            const tx = db.transaction(store, "readwrite");
            tx.objectStore(store).delete(key);
            tx.oncomplete = () => resolve(true);
            tx.onerror = () => resolve(false);
            tx.onabort = () => resolve(false);
          } catch (_) {
            resolve(false);
          }
        })
    );
  }

  async function loadPersistedDb() {
    try {
      const value = await idbGet("kv", DB_KEY);
      if (!value) return null;
      if (value instanceof Uint8Array) return value;
      if (value instanceof ArrayBuffer) return new Uint8Array(value);
      if (ArrayBuffer.isView(value)) {
        return new Uint8Array(value.buffer, value.byteOffset, value.byteLength);
      }
      return null;
    } catch (err) {
      console.warn("[tasmee3-mobile] could not read saved database", err);
      return null;
    }
  }

  async function persistDbFromFs() {
    if (!pyodide) return;
    try {
      const stat = pyodide.FS.analyzePath("/data/history.db");
      if (!stat || !stat.exists) return;
      const bytes = pyodide.FS.readFile("/data/history.db");
      if (!bytes || !bytes.length) return;
      const copy = bytes.slice ? bytes.slice() : new Uint8Array(bytes);
      await idbPut("kv", DB_KEY, copy);
    } catch (err) {
      console.warn("[tasmee3-mobile] database persist failed", err);
    }
  }

  async function pruneAudioCache() {
    const db = await openIdb();
    if (!db) return;
    try {
      const tx = db.transaction("audio", "readwrite");
      const store = tx.objectStore("audio");
      const entries = [];
      const req = store.openCursor();
      req.onsuccess = () => {
        const cursor = req.result;
        if (cursor) {
          const k = String(cursor.key || "");
          // Evict legacy reciter-less cache keys ("surah:ayah") so stale Husary audio
          // can never be served for another reciter.
          if (/^\d+:\d+$/.test(k)) {
            try {
              cursor.delete();
            } catch (_) {}
            cursor.continue();
            return;
          }
          const val = cursor.value || {};
          entries.push({
            key: cursor.key,
            savedAt: Number(val.savedAt) || 0,
            size: Number(val.size) || 0,
          });
          cursor.continue();
          return;
        }
        let total = entries.reduce((sum, e) => sum + e.size, 0);
        if (total <= AUDIO_CACHE_LIMIT_BYTES) return;
        entries.sort((a, b) => a.savedAt - b.savedAt);
        for (const entry of entries) {
          if (total <= AUDIO_CACHE_LIMIT_BYTES) break;
          try {
            store.delete(entry.key);
          } catch (_) {}
          total -= entry.size;
        }
      };
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // Native splash / status bar / network / back button
  // -------------------------------------------------------------------------

  let splashHidden = false;
  function hideNativeSplash() {
    if (splashHidden) return;
    splashHidden = true;
    const SplashScreen = getPlugin("SplashScreen");
    if (SplashScreen && typeof SplashScreen.hide === "function") {
      try {
        Promise.resolve(SplashScreen.hide()).catch(() => {});
      } catch (_) {}
    }
  }

  function currentTheme() {
    return document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
  }

  async function applyStatusBarTheme() {
    const StatusBar = getPlugin("StatusBar");
    if (!StatusBar) return;
    const dark = currentTheme() === "dark";
    try {
      if (StatusBar.setStyle) {
        await StatusBar.setStyle({ style: dark ? "DARK" : "LIGHT" });
      }
    } catch (_) {}
    try {
      if (StatusBar.setBackgroundColor) {
        await StatusBar.setBackgroundColor({ color: dark ? "#16120f" : "#fbf8f3" });
      }
    } catch (_) {}
  }

  function setupStatusBarTheme() {
    applyStatusBarTheme();
    try {
      const observer = new MutationObserver(() => {
        applyStatusBarTheme();
      });
      observer.observe(document.documentElement, {
        attributes: true,
        attributeFilter: ["data-theme"],
      });
    } catch (_) {}
  }

  function installNativeNotificationsBridge() {
    const NotifPlugin = getPlugin("TasmeeNotifications");
    if (!NotifPlugin) return;
    window.TasmeeNativeNotifications = {
      checkPermissions: () => NotifPlugin.checkPermissions(),
      requestPermissions: () => NotifPlugin.requestPermissions(),
      openExactAlarmSettings: () => NotifPlugin.openExactAlarmSettings(),
      openBatterySettings: () => NotifPlugin.openBatterySettings(),
      requestBatteryExemption: () =>
        typeof NotifPlugin.requestBatteryExemption === "function"
          ? NotifPlugin.requestBatteryExemption()
          : NotifPlugin.openBatterySettings(),
      openOemSettings: () =>
        typeof NotifPlugin.openOemSettings === "function"
          ? NotifPlugin.openOemSettings()
          : NotifPlugin.openBatterySettings(),
      openNotificationSettings: () =>
        typeof NotifPlugin.openNotificationSettings === "function"
          ? NotifPlugin.openNotificationSettings()
          : Promise.resolve(),
      getDiagnostics: () =>
        typeof NotifPlugin.getDiagnostics === "function"
          ? NotifPlugin.getDiagnostics()
          : NotifPlugin.checkPermissions(),
      syncSchedule: (reminders) => NotifPlugin.syncSchedule({ reminders }),
      sendTestNotification: (opts) => NotifPlugin.sendTestNotification(opts || {}),
      scheduleTestReminder: (opts) =>
        typeof NotifPlugin.scheduleTestReminder === "function"
          ? NotifPlugin.scheduleTestReminder(opts || {})
          : Promise.resolve({ scheduled: false, triggerAtMs: 0, delaySeconds: 0 }),
      getPendingAction: () => NotifPlugin.getPendingAction(),
      onAction: (cb) => {
        if (typeof NotifPlugin.addListener === "function") {
          return NotifPlugin.addListener("notificationAction", (data) => {
            if (data && data.action) cb(data.action);
          });
        }
        return null;
      },
    };
  }

  function setupResumeEvents() {
    const App = getPlugin("App");
    if (!App || typeof App.addListener !== "function") return;
    try {
      App.addListener("appStateChange", (state) => {
        if (state && state.isActive) {
          window.dispatchEvent(new Event("tasmee3:resume"));
        }
      });
    } catch (_) {}
  }

  function setupNetworkEvents() {
    const Network = getPlugin("Network");
    if (!Network || typeof Network.addListener !== "function") return;
    try {
      Network.addListener("networkStatusChange", (status) => {
        if (status && status.connected) {
          showToast("تم استعادة الاتصال بالإنترنت");
        } else {
          showToast("لا يوجد اتصال بالإنترنت — التسميع يعمل محلياً", 3800);
        }
      });
    } catch (_) {}
  }

  function clickIfPresent(selector) {
    const el = document.querySelector(selector);
    if (el && !el.disabled) {
      el.click();
      return true;
    }
    return false;
  }

  function exitAppSafely() {
    const App = getPlugin("App");
    if (App && typeof App.exitApp === "function") {
      try {
        Promise.resolve(App.exitApp()).catch(() => {});
      } catch (_) {}
    }
  }

  function handleBackButton() {
    try {
      const openSheet = document.querySelector(".quran-sheet-backdrop:not(.hidden)");
      if (openSheet) {
        const close = openSheet.querySelector(
          "[data-quran-sheet-close], .quran-sheet-close, #btn-close-reciter-sheet"
        );
        if (close) {
          close.click();
          return;
        }
      }

      const menuPopover = getEl("quran-menu-popover");
      if (menuPopover && !menuPopover.classList.contains("hidden") && clickIfPresent("#btn-quran-menu")) {
        return;
      }
      const rangePopover = getEl("range-popover");
      if (rangePopover && !rangePopover.classList.contains("hidden") && clickIfPresent("#btn-close-popover")) {
        return;
      }
      const ayahTapBar = getEl("quran-ayah-tap-bar");
      if (ayahTapBar && !ayahTapBar.classList.contains("hidden") && clickIfPresent("#btn-ayah-tap-close")) {
        return;
      }

      const views = ["home", "reader", "adhkar", "quran", "log", "mistakes", "history", "settings"];
      let visibleView = null;
      for (const name of views) {
        const el = getEl(`view-${name}`);
        if (el && !el.classList.contains("hidden")) {
          visibleView = name;
          break;
        }
      }

      if (!visibleView || visibleView === "home") {
        exitAppSafely();
        return;
      }

      if (visibleView === "reader") {
        const results = getEl("results-section");
        if (results && !results.classList.contains("hidden") && clickIfPresent("#btn-retry")) {
          return;
        }
        const dock = getEl("reader-bottom-dock");
        const liveActive =
          (dock && dock.classList.contains("is-live")) ||
          (() => {
            const liveRow = getEl("dock-live-row");
            return liveRow && !liveRow.classList.contains("hidden");
          })();
        if (liveActive && clickIfPresent("#btn-live-close")) return;
        if (clickIfPresent("#btn-reader-home")) return;
      } else if (visibleView === "adhkar") {
        if (clickIfPresent("#btn-adhkar-back")) return;
      } else if (visibleView === "quran") {
        if (clickIfPresent("#btn-quran-back")) return;
      } else {
        const backBtn = document.querySelector(`#view-${visibleView} .btn-back-prev`);
        if (backBtn) {
          backBtn.click();
          return;
        }
      }

      exitAppSafely();
    } catch (err) {
      console.warn("[tasmee3-mobile] back button handling failed", err);
      exitAppSafely();
    }
  }

  function setupAppBackButton() {
    const App = getPlugin("App");
    if (!App || typeof App.addListener !== "function") return;
    try {
      App.addListener("backButton", handleBackButton);
    } catch (_) {}
  }

  // -------------------------------------------------------------------------
  // In-app update check (Android: latest GitHub Release with Tasmee3-Android.apk)
  // -------------------------------------------------------------------------

  const updateState = {
    appInfo: null,
    latest: null,
    inFlight: null,
    lastCheckedAt: 0,
    lastCheckSucceeded: false,
    statusEl: null,
    buttonEl: null,
    banner: null,
  };

  function isAndroidNative() {
    try {
      const cap = window.Capacitor;
      return Boolean(
        cap && typeof cap.getPlatform === "function" && cap.getPlatform() === "android"
      );
    } catch (_) {
      return false;
    }
  }

  function parseVersionParts(value) {
    const cleaned = String(value || "")
      .trim()
      .replace(/^v/i, "")
      .split(/[+\-]/)[0];
    const parts = cleaned
      .split(".")
      .map((part) => Number.parseInt(part, 10))
      .map((num) => (Number.isFinite(num) && num >= 0 ? num : 0));
    while (parts.length < 3) parts.push(0);
    return parts;
  }

  function compareVersions(a, b) {
    const left = parseVersionParts(a);
    const right = parseVersionParts(b);
    const length = Math.max(left.length, right.length);
    for (let i = 0; i < length; i += 1) {
      const l = left[i] || 0;
      const r = right[i] || 0;
      if (l !== r) return l > r ? 1 : -1;
    }
    return 0;
  }

  async function getInstalledAppInfo() {
    if (updateState.appInfo) return updateState.appInfo;
    const App = getPlugin("App");
    if (App && typeof App.getInfo === "function") {
      try {
        const info = await App.getInfo();
        if (info && (info.version || info.build)) {
          const normalized = {
            version: String(info.version || "").trim() || MOBILE_VERSION,
            build: String(info.build || "").trim(),
          };
          updateState.appInfo = normalized;
          return normalized;
        }
      } catch (_) {}
    }
    const fallback = { version: MOBILE_VERSION, build: "" };
    updateState.appInfo = fallback;
    return fallback;
  }

  async function isDeviceOnline() {
    const Network = getPlugin("Network");
    if (Network && typeof Network.getStatus === "function") {
      try {
        const status = await Network.getStatus();
        if (status && typeof status.connected === "boolean") return status.connected;
      } catch (_) {}
    }
    try {
      if (typeof navigator !== "undefined" && typeof navigator.onLine === "boolean") {
        return navigator.onLine;
      }
    } catch (_) {}
    return true;
  }

  function buildFallbackReleaseFromTag(rawTag, htmlUrl) {
    const cleaned = String(rawTag || "").trim().replace(/^v/i, "");
    if (!cleaned || !/^\d+(?:\.\d+)+$/.test(cleaned)) {
      throw new Error("Invalid fallback release tag");
    }
    const tag = `v${cleaned}`;
    return {
      tag_name: tag,
      html_url: htmlUrl || `https://github.com/mobadawyx4/tasmee3-quran/releases/tag/${encodeURIComponent(tag)}`,
      body: "",
      assets: [
        {
          name: UPDATE_ASSET_NAME,
          browser_download_url: `${UPDATE_DOWNLOAD_BASE}/${encodeURIComponent(tag)}/${UPDATE_ASSET_NAME}`,
          size: 0,
        },
      ],
    };
  }

  async function fetchLatestReleaseViaNativeRedirect() {
    const CapacitorHttp = getPlugin("CapacitorHttp");
    if (!CapacitorHttp || typeof CapacitorHttp.get !== "function") {
      throw new Error("CapacitorHttp unavailable");
    }
    const response = await CapacitorHttp.get({
      url: UPDATE_LATEST_PAGE_URL,
      readTimeout: 10000,
      connectTimeout: 10000,
    });
    const finalUrl = String((response && response.url) || "");
    const m = finalUrl.match(/\/releases\/tag\/(v?[\d.]+)\b/i);
    if (!m) throw new Error("Could not parse latest release tag from native redirect");
    return buildFallbackReleaseFromTag(m[1], finalUrl);
  }

  async function fetchLatestReleaseViaRawPackage() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await originalFetch(UPDATE_RAW_PACKAGE_URL, {
        method: "GET",
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`Raw package.json HTTP ${response.status}`);
      const pkg = await response.json();
      const version = String((pkg && pkg.version) || "").trim();
      return buildFallbackReleaseFromTag(version, "");
    } finally {
      clearTimeout(timer);
    }
  }

  async function fetchLatestRelease() {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await originalFetch(UPDATE_API_URL, {
        method: "GET",
        headers: {
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
        },
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) throw new Error(`GitHub release HTTP ${response.status}`);
      return await response.json();
    } catch (apiErr) {
      console.warn("[tasmee3-mobile] GitHub API failed, trying fallbacks", apiErr);
      try {
        return await fetchLatestReleaseViaNativeRedirect();
      } catch (nativeErr) {
        console.warn("[tasmee3-mobile] Native redirect fallback failed, trying raw package.json", nativeErr);
        return await fetchLatestReleaseViaRawPackage();
      }
    } finally {
      clearTimeout(timer);
    }
  }

  function buildUpdateInfo(release, installedVersion) {
    if (!release || typeof release !== "object") return null;
    if (release.draft || release.prerelease) return null;
    const tag = String(release.tag_name || "").trim();
    const latestVersion = tag.replace(/^v/i, "");
    if (!latestVersion) return null;
    if (compareVersions(latestVersion, installedVersion) <= 0) return null;
    const assets = Array.isArray(release.assets) ? release.assets : [];
    const expectedName = UPDATE_ASSET_NAME.toLowerCase();
    const asset =
      assets.find(
        (item) =>
          item &&
          typeof item.name === "string" &&
          item.name.toLowerCase() === expectedName &&
          item.browser_download_url
      ) ||
      assets.find(
        (item) =>
          item &&
          typeof item.name === "string" &&
          item.name.toLowerCase().endsWith(".apk") &&
          item.browser_download_url
      );
    const downloadUrl = asset
      ? String(asset.browser_download_url)
      : `${UPDATE_DOWNLOAD_BASE}/${encodeURIComponent(tag)}/${UPDATE_ASSET_NAME}`;
    return {
      tag,
      latestVersion,
      currentVersion: String(installedVersion || MOBILE_VERSION),
      downloadUrl,
      size: asset ? Number(asset.size) || 0 : 0,
      releaseUrl: String(release.html_url || UPDATE_LATEST_PAGE_URL),
      notes: String(release.body || ""),
    };
  }

  function clearDismissedUpdateVersion() {
    try {
      localStorage.removeItem(UPDATE_DISMISSED_KEY);
    } catch (_) {}
  }

  function getDismissedUpdateVersion() {
    try {
      return String(localStorage.getItem(UPDATE_DISMISSED_KEY) || "").trim();
    } catch (_) {
      return "";
    }
  }

  function setDismissedUpdateVersion(version) {
    try {
      if (version) localStorage.setItem(UPDATE_DISMISSED_KEY, String(version));
    } catch (_) {}
  }

  function formatSizeBytes(size) {
    const bytes = Number(size) || 0;
    if (bytes <= 0) return "";
    const mb = bytes / (1024 * 1024);
    return `${toArabicDigits(mb.toFixed(mb >= 100 ? 0 : 1))} م.ب`;
  }

  function setUpdateStatus(message) {
    if (updateState.statusEl) updateState.statusEl.textContent = message || "";
  }

  async function openUpdateDownload(url) {
    if (!url) return;
    const Browser = getPlugin("Browser");
    if (Browser && typeof Browser.open === "function") {
      try {
        await Browser.open({ url, presentationStyle: "fullscreen" });
        return;
      } catch (err) {
        console.warn("[tasmee3-mobile] Browser.open failed; navigating instead", err);
      }
    }
    try {
      window.location.href = url;
    } catch (_) {}
  }

  function ensureUpdateBanner() {
    if (updateState.banner && updateState.banner.isConnected) {
      return updateState.banner;
    }
    const banner = document.createElement("div");
    banner.id = "tasmee3-update-banner";
    banner.className = "m-update-banner hidden";
    banner.setAttribute("role", "region");
    banner.setAttribute("aria-label", "تحديث جديد");
    banner.innerHTML = [
      '<div class="m-update-banner-icon" aria-hidden="true">',
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></svg>',
      "</div>",
      '<div class="m-update-banner-copy">',
      '<strong class="m-update-banner-title">يوجد تحديث جديد</strong>',
      '<span class="m-update-banner-meta"></span>',
      "</div>",
      '<div class="m-update-banner-actions">',
      '<button type="button" class="m-update-download">تحميل التحديث</button>',
      '<button type="button" class="m-update-dismiss" aria-label="إغلاق التنبيه">لاحقاً</button>',
      "</div>",
    ].join("");
    document.body.appendChild(banner);

    const downloadBtn = banner.querySelector(".m-update-download");
    if (downloadBtn) {
      downloadBtn.addEventListener("click", () => {
        const url = updateState.latest && updateState.latest.downloadUrl;
        if (url) openUpdateDownload(url);
      });
    }
    const dismissBtn = banner.querySelector(".m-update-dismiss");
    if (dismissBtn) {
      dismissBtn.addEventListener("click", () => {
        if (updateState.latest && updateState.latest.latestVersion) {
          setDismissedUpdateVersion(updateState.latest.latestVersion);
        }
        banner.classList.add("hidden");
      });
    }
    updateState.banner = banner;
    return banner;
  }

  function showUpdateBanner(update) {
    if (!update || !document.body) return;
    updateState.latest = update;
    const banner = ensureUpdateBanner();
    const meta = banner.querySelector(".m-update-banner-meta");
    const sizeText = formatSizeBytes(update.size);
    if (meta) {
      meta.textContent =
        `الإصدار ${update.latestVersion} متاح الآن (لديك ${update.currentVersion})` +
        (sizeText ? ` — الحجم ${sizeText}` : "") +
        ". ثبّته فوق النسخة الحالية دون فقدان بياناتك.";
    }
    const downloadBtn = banner.querySelector(".m-update-download");
    if (downloadBtn) downloadBtn.dataset.url = update.downloadUrl;
    banner.classList.remove("hidden");
  }

  async function checkForUpdates({ manual = false, force = false } = {}) {
    if (!isAndroidNative()) {
      if (manual) setUpdateStatus("تحديثات التطبيق متاحة على أندرويد فقط.");
      return null;
    }
    if (!manual && !force && updateState.lastCheckedAt > 0) {
      const elapsed = Date.now() - updateState.lastCheckedAt;
      const minInterval = updateState.lastCheckSucceeded
        ? UPDATE_AUTO_CHECK_INTERVAL_MS
        : UPDATE_RETRY_AFTER_ERROR_MS;
      if (elapsed < minInterval) {
        return updateState.latest;
      }
    }
    if (updateState.inFlight) {
      if (!manual) return updateState.inFlight;
      try {
        await updateState.inFlight;
      } catch (_) {}
    }
    if (updateState.buttonEl) updateState.buttonEl.disabled = true;
    if (manual) setUpdateStatus("جارٍ التحقق من وجود تحديث...");

    const run = (async () => {
      const online = await isDeviceOnline();
      if (!online) {
        if (manual) setUpdateStatus("لا يوجد اتصال بالإنترنت. حاول مجدداً عند الاتصال.");
        return null;
      }
      const info = await getInstalledAppInfo();
      const installedVersion = (info && info.version) || MOBILE_VERSION;
      if (manual) setUpdateStatus("جارٍ التحقق من وجود تحديث...");
      const release = await fetchLatestRelease();
      updateState.lastCheckedAt = Date.now();
      updateState.lastCheckSucceeded = true;
      const update = buildUpdateInfo(release, installedVersion);
      if (update) {
        if (manual) {
          clearDismissedUpdateVersion();
        }
        const dismissed = getDismissedUpdateVersion();
        const isDismissedSameOrNewer =
          !manual && dismissed && compareVersions(dismissed, update.latestVersion) >= 0;
        if (!isDismissedSameOrNewer) {
          showUpdateBanner(update);
        }
        if (manual) {
          const sizeText = formatSizeBytes(update.size);
          setUpdateStatus(
            `يوجد تحديث جديد: الإصدار ${update.latestVersion} (لديك ${update.currentVersion})` +
              (sizeText ? ` — الحجم ${sizeText}` : "") +
              "."
          );
        }
        return update;
      }
      updateState.latest = null;
      if (manual) {
        setUpdateStatus(`أنت تستخدم أحدث إصدار (${installedVersion}).`);
      }
      return null;
    })();

    updateState.inFlight = run;
    try {
      return await run;
    } catch (err) {
      updateState.lastCheckedAt = Date.now();
      updateState.lastCheckSucceeded = false;
      console.warn("[tasmee3-mobile] update check failed", err);
      if (manual) setUpdateStatus("تعذر التحقق من التحديثات حالياً. تأكد من الاتصال بالإنترنت وحاول لاحقاً.");
      return null;
    } finally {
      if (updateState.inFlight === run) updateState.inFlight = null;
      if (updateState.buttonEl) updateState.buttonEl.disabled = false;
    }
  }

  function injectUpdateSettingsBlock() {
    const panel = document.querySelector("#view-settings .settings-panel");
    if (!panel || getEl("tasmee3-update-settings")) return;
    const block = document.createElement("div");
    block.id = "tasmee3-update-settings";
    block.className = "setting-block m-update-settings";
    block.innerHTML = [
      '<div class="setting-block-head">',
      '<span class="home-card-eyebrow eyebrow-gold">تحديثات التطبيق</span>',
      '<p class="setting-note">الإصدار الحالي: <span id="tasmee3-update-current">…</span></p>',
      "</div>",
      '<div class="m-update-settings-row">',
      '<button id="tasmee3-check-update" class="btn btn-ghost btn-sm" type="button">التحقق من وجود تحديث</button>',
      '<span id="tasmee3-update-status" class="setting-note m-update-status" role="status" aria-live="polite"></span>',
      "</div>",
      '<p class="setting-note">يتم التحقق من أحدث إصدار منشور على GitHub. التحديث اختياري ولا يوقف التطبيق، وتثبيته فوق النسخة الحالية يحافظ على بياناتك.</p>',
    ].join("");
    const footer = panel.querySelector(".settings-footer");
    if (footer) panel.insertBefore(block, footer);
    else panel.appendChild(block);

    updateState.statusEl = getEl("tasmee3-update-status");
    updateState.buttonEl = getEl("tasmee3-check-update");
    if (updateState.buttonEl) {
      updateState.buttonEl.addEventListener("click", async () => {
        if (updateState.buttonEl && updateState.buttonEl.disabled) return;
        await checkForUpdates({ manual: true });
      });
    }
  }

  function setupUpdateUi() {
    if (!isAndroidNative()) return;
    injectUpdateSettingsBlock();
    getInstalledAppInfo()
      .then((info) => {
        const current = getEl("tasmee3-update-current");
        if (current) {
          const build = info && info.build ? ` (رقم البناء ${toArabicDigits(info.build)})` : "";
          current.textContent = `${(info && info.version) || MOBILE_VERSION}${build}`;
        }
      })
      .catch(() => {});
    // Launch check runs after the UI is usable and fails silently offline.
    setTimeout(() => {
      checkForUpdates({ manual: false, force: true }).catch(() => {});
    }, 1200);
    // Also re-check when returning to the app from background (throttled).
    const onResumeCheck = () => {
      checkForUpdates({ manual: false }).catch(() => {});
    };
    window.addEventListener("tasmee3:resume", onResumeCheck);
    document.addEventListener("visibilitychange", () => {
      if (document.visibilityState === "visible") onResumeCheck();
    });
  }

  // -------------------------------------------------------------------------
  // Native Golden Quran Tasmee Engine bridge (window.tasmee3Native)
  // -------------------------------------------------------------------------

  const goldenState = {
    ready: false,
    loadingPromise: null,
  };

  async function loadNativeGoldenModel() {
    const plugin = getPlugin("TasmeeGolden");
    if (!plugin) return false;
    if (goldenState.ready) return true;
    if (goldenState.loadingPromise) return goldenState.loadingPromise;

    goldenState.loadingPromise = (async () => {
      try {
        const result = await plugin.load();
        goldenState.ready = Boolean(result && result.ready);
        if (!goldenState.ready) goldenState.loadingPromise = null;
        return goldenState.ready;
      } catch (err) {
        goldenState.loadingPromise = null;
        console.warn("[tasmee3-mobile] native Golden model load failed", err);
        throw err;
      }
    })();
    return goldenState.loadingPromise;
  }

  function setupNativeGoldenBridge() {
    if (window.tasmee3Native && typeof window.tasmee3Native.checkPassage === "function") {
      return;
    }
    const ensurePlugin = async () => {
      const plugin = getPlugin("TasmeeGolden");
      if (!plugin) {
        throw new Error("Native Golden speech recognition bridge is not available.");
      }
      if (!goldenState.ready) {
        try {
          await loadNativeGoldenModel();
        } catch (_) {}
      }
      return plugin;
    };

    window.tasmee3Native = {
      async loadModel() {
        return loadNativeGoldenModel();
      },
      async checkPassage(pcmB64, surah, startAyah, endAyah, startWordOffset = 0) {
        const plugin = await ensurePlugin();
        const res = await plugin.checkPassage({
          pcm: String(pcmB64 || ""),
          surah: Number(surah),
          startAyah: Number(startAyah),
          endAyah: Number(endAyah),
          startWordOffset: Number(startWordOffset || 0),
        });
        return (res && res.json) || "{}";
      },
      async liveStart(sessionId, surah, startAyah, endAyah, startWordOffset = 0) {
        const plugin = await ensurePlugin();
        const res = await plugin.liveStart({
          sessionId: String(sessionId),
          surah: Number(surah),
          startAyah: Number(startAyah),
          endAyah: Number(endAyah),
          startWordOffset: Number(startWordOffset || 0),
        });
        return (res && res.json) || "{}";
      },
      async liveFeed(sessionId, pcmB64) {
        const plugin = await ensurePlugin();
        const res = await plugin.liveFeed({
          sessionId: String(sessionId),
          pcm: String(pcmB64 || ""),
        });
        return (res && res.json) || "{}";
      },
      async liveSkip(sessionId, ayahIndex, wordIndex) {
        const plugin = await ensurePlugin();
        const res = await plugin.liveSkip({
          sessionId: String(sessionId),
          ayahIndex: Number(ayahIndex),
          wordIndex: Number(wordIndex),
        });
        return (res && res.json) || "{}";
      },
      async liveResync(sessionId, fromAyahIndex, toAyahIndex, phonemes) {
        const plugin = await ensurePlugin();
        const res = await plugin.liveResync({
          sessionId: String(sessionId),
          fromAyahIndex: Number(fromAyahIndex),
          toAyahIndex: Number(toAyahIndex),
          phonemes: String(phonemes || ""),
        });
        return (res && res.json) || "{}";
      },
      async liveEnd(sessionId) {
        const plugin = await ensurePlugin();
        const res = await plugin.liveEnd({ sessionId: String(sessionId) });
        return (res && res.json) || "{}";
      },
      async liveCancel(sessionId) {
        const plugin = getPlugin("TasmeeGolden");
        if (!plugin) return;
        await plugin.liveCancel({ sessionId: String(sessionId) });
      },
      async matcherGrade(surah, ayah, phonemes) {
        const plugin = await ensurePlugin();
        const res = await plugin.matcherGrade({
          surah: Number(surah),
          ayah: Number(ayah),
          phonemes: String(phonemes || ""),
        });
        return (res && res.json) || "null";
      },
      async locate(phonemes) {
        const plugin = await ensurePlugin();
        const res = await plugin.locate({ phonemes: String(phonemes || "") });
        return (res && res.json) || "null";
      },
    };
  }

  // -------------------------------------------------------------------------
  // Native background / lock-screen audio playback (shadowing #ayah-audio-player)
  // -------------------------------------------------------------------------

  const nativeAudioState = {
    configured: false,
    configurePromise: null,
    assetId: null,
    filePath: null,
    el: null,
    isPlaying: false,
    duration: 0,
    position: 0,
    token: 0,
    pendingEl: null,
    pollTimer: null,
    listenersAttached: false,
  };

  const blobUrlMap = new Map();
  let blobUrlsPatched = false;
  let mediaPatched = false;
  let originalPlay = null;
  let originalPause = null;

  function nativeAudioPlugins() {
    return {
      NativeAudio: getPlugin("NativeAudio"),
      Filesystem: getPlugin("Filesystem"),
    };
  }

  function nativeAudioAvailable() {
    const { NativeAudio, Filesystem } = nativeAudioPlugins();
    return Boolean(NativeAudio && Filesystem);
  }

  function ensureNativeAudioConfigured() {
    const { NativeAudio } = nativeAudioPlugins();
    if (!NativeAudio) return Promise.resolve(false);
    if (nativeAudioState.configured) return Promise.resolve(true);
    if (nativeAudioState.configurePromise) return nativeAudioState.configurePromise;

    nativeAudioState.configurePromise = (async () => {
      try {
        await NativeAudio.configure({
          background: true,
          focus: true,
          ignoreSilent: false,
          backgroundPlayback: true,
          showNotification: true,
          progressInterval: 0.5,
          seekBackwardSeconds: 10,
          seekForwardSeconds: 10,
        });
        nativeAudioState.configured = true;
        return true;
      } catch (err) {
        console.warn("[tasmee3-mobile] NativeAudio.configure failed", err);
        try {
          await NativeAudio.configure({
            background: true,
            focus: true,
            ignoreSilent: false,
          });
          nativeAudioState.configured = true;
          return true;
        } catch (_) {
          nativeAudioState.configurePromise = null;
          return false;
        }
      }
    })();
    return nativeAudioState.configurePromise;
  }

  function ensureNativeControlBar() {
    const listenBox = getEl("listen-box");
    const audioEl = getEl("ayah-audio-player");
    if (!listenBox || !audioEl) return null;
    let bar = getEl("tasmee3-native-player");
    if (bar) return bar;

    bar = document.createElement("div");
    bar.id = "tasmee3-native-player";
    bar.className = "m-native-player";
    bar.innerHTML = [
      '<button type="button" class="m-np-toggle" aria-label="تشغيل أو إيقاف التلاوة">',
      '<svg class="m-np-icon m-np-icon-play" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>',
      '<svg class="m-np-icon m-np-icon-pause" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M6 5h4v14H6zM14 5h4v14h-4z"/></svg>',
      "</button>",
      '<div class="m-np-track">',
      '<input type="range" class="m-np-seek" min="0" max="1000" step="1" value="0" aria-label="موضع التلاوة" />',
      '<div class="m-np-times"><span class="m-np-cur">٠:٠٠</span><span class="m-np-dur">٠:٠٠</span></div>',
      "</div>",
    ].join("");
    audioEl.insertAdjacentElement("afterend", bar);

    const toggle = bar.querySelector(".m-np-toggle");
    const seek = bar.querySelector(".m-np-seek");
    if (toggle) {
      toggle.addEventListener("click", () => {
        toggleNativePlayback();
      });
    }
    if (seek) {
      seek.addEventListener("input", () => {
        const max = nativeAudioState.duration > 0 ? nativeAudioState.duration : 0;
        if (max > 0) {
          nativeAudioState.position = (Number(seek.value) / 1000) * max;
          updateNativeControls();
        }
      });
      seek.addEventListener("change", () => {
        seekNativePlayback((Number(seek.value) / 1000) * (nativeAudioState.duration || 0));
      });
    }
    return bar;
  }

  function updateNativeControls() {
    const bar = getEl("tasmee3-native-player");
    if (!bar) return;
    const toggle = bar.querySelector(".m-np-toggle");
    const seek = bar.querySelector(".m-np-seek");
    const cur = bar.querySelector(".m-np-cur");
    const dur = bar.querySelector(".m-np-dur");
    const playing = Boolean(nativeAudioState.isPlaying);
    bar.classList.toggle("is-playing", playing);
    if (toggle) toggle.setAttribute("aria-label", playing ? "إيقاف مؤقت" : "تشغيل");
    if (cur) cur.textContent = formatTime(nativeAudioState.position);
    if (dur) dur.textContent = formatTime(nativeAudioState.duration);
    if (seek && document.activeElement !== seek) {
      const max = nativeAudioState.duration > 0 ? nativeAudioState.duration : 0;
      const progress = max > 0 ? Math.min(1, Math.max(0, nativeAudioState.position / max)) : 0;
      seek.value = String(Math.round(progress * 1000));
    }
  }

  function stopNativePoll() {
    if (nativeAudioState.pollTimer) {
      clearInterval(nativeAudioState.pollTimer);
      nativeAudioState.pollTimer = null;
    }
  }

  function startNativePoll() {
    stopNativePoll();
    nativeAudioState.pollTimer = setInterval(async () => {
      const { NativeAudio } = nativeAudioPlugins();
      const assetId = nativeAudioState.assetId;
      if (!NativeAudio || !assetId) return;
      try {
        const [cur, dur] = await Promise.all([
          NativeAudio.getCurrentTime({ assetId }),
          NativeAudio.getDuration({ assetId }),
        ]);
        if (nativeAudioState.assetId !== assetId) return;
        if (cur && Number.isFinite(Number(cur.currentTime))) {
          nativeAudioState.position = Number(cur.currentTime);
        }
        if (dur && Number.isFinite(Number(dur.duration)) && Number(dur.duration) > 0) {
          nativeAudioState.duration = Number(dur.duration);
        }
        updateNativeControls();
      } catch (_) {}
    }, 500);
  }

  async function deleteNativeAudioFile(filePath) {
    const { Filesystem } = nativeAudioPlugins();
    if (!Filesystem || !filePath) return;
    try {
      await Filesystem.deleteFile({ path: filePath, directory: "CACHE" });
    } catch (_) {}
  }

  async function stopNativeAsset(assetId, filePath) {
    const { NativeAudio } = nativeAudioPlugins();
    if (NativeAudio && assetId) {
      try {
        await NativeAudio.stop({ assetId });
      } catch (_) {}
      try {
        await NativeAudio.unload({ assetId });
      } catch (_) {}
    }
    if (filePath) await deleteNativeAudioFile(filePath);
  }

  function resetNativeUiState() {
    stopNativePoll();
    nativeAudioState.assetId = null;
    nativeAudioState.filePath = null;
    nativeAudioState.el = null;
    nativeAudioState.pendingEl = null;
    nativeAudioState.isPlaying = false;
    nativeAudioState.position = 0;
    nativeAudioState.duration = 0;
    document.body.classList.remove("m-native-audio-mode");
    const el = getEl("ayah-audio-player");
    if (el) delete el.dataset.tasmeeNativeActive;
    updateNativeControls();
  }

  function handleNativeComplete(assetId) {
    if (!assetId || assetId !== nativeAudioState.assetId) return;
    const el = nativeAudioState.el || getEl("ayah-audio-player");
    const filePath = nativeAudioState.filePath;
    stopNativePoll();
    nativeAudioState.assetId = null;
    nativeAudioState.filePath = null;
    nativeAudioState.el = null;
    nativeAudioState.pendingEl = null;
    nativeAudioState.isPlaying = false;
    if (nativeAudioState.duration > 0) {
      nativeAudioState.position = nativeAudioState.duration;
    }
    document.body.classList.remove("m-native-audio-mode");
    if (el) delete el.dataset.tasmeeNativeActive;
    updateNativeControls();
    if (filePath) deleteNativeAudioFile(filePath);
    const { NativeAudio } = nativeAudioPlugins();
    if (NativeAudio) {
      try {
        Promise.resolve(NativeAudio.unload({ assetId })).catch(() => {});
      } catch (_) {}
    }
    if (el) {
      try {
        el.dispatchEvent(new Event("ended"));
      } catch (_) {}
    }
  }

  function attachNativeAudioListeners() {
    const { NativeAudio } = nativeAudioPlugins();
    if (!NativeAudio || nativeAudioState.listenersAttached) return;
    nativeAudioState.listenersAttached = true;
    try {
      NativeAudio.addListener("complete", (event) => {
        handleNativeComplete(event && event.assetId);
      });
    } catch (_) {}
    try {
      NativeAudio.addListener("progress", (event) => {
        if (!event || event.assetId !== nativeAudioState.assetId) return;
        nativeAudioState.position = Number(event.position) || 0;
        if (Number(event.duration) > 0) nativeAudioState.duration = Number(event.duration);
        updateNativeControls();
      });
    } catch (_) {}
    try {
      NativeAudio.addListener("currentTime", (event) => {
        if (!event || event.assetId !== nativeAudioState.assetId) return;
        if (Number.isFinite(Number(event.currentTime))) {
          nativeAudioState.position = Number(event.currentTime);
          updateNativeControls();
        }
      });
    } catch (_) {}
    try {
      NativeAudio.addListener("playbackState", (event) => {
        if (!event || event.assetId !== nativeAudioState.assetId) return;
        nativeAudioState.isPlaying = Boolean(event.isPlaying);
        if (Number.isFinite(Number(event.currentTime))) {
          nativeAudioState.position = Number(event.currentTime);
        }
        if (Number(event.duration) > 0) nativeAudioState.duration = Number(event.duration);
        updateNativeControls();
      });
    } catch (_) {}
  }

  async function stopNativePlaybackAndReset() {
    nativeAudioState.token += 1;
    const assetId = nativeAudioState.assetId;
    const filePath = nativeAudioState.filePath;
    resetNativeUiState();
    if (assetId || filePath) await stopNativeAsset(assetId, filePath);
  }

  async function startNativePlayback(audioEl, blob) {
    const { NativeAudio, Filesystem } = nativeAudioPlugins();
    if (!NativeAudio || !Filesystem) throw new Error("native audio unavailable");

    const token = ++nativeAudioState.token;
    // Cancel whatever was playing before this track.
    const prevAssetId = nativeAudioState.assetId;
    const prevFilePath = nativeAudioState.filePath;
    stopNativePoll();
    nativeAudioState.assetId = null;
    nativeAudioState.filePath = null;
    nativeAudioState.el = null;
    nativeAudioState.isPlaying = false;
    nativeAudioState.position = 0;
    nativeAudioState.duration = 0;
    if (prevAssetId || prevFilePath) {
      stopNativeAsset(prevAssetId, prevFilePath).catch(() => {});
    }

    audioEl.dataset.tasmeeNativeActive = "1";
    nativeAudioState.pendingEl = audioEl;

    await ensureNativeAudioConfigured();
    if (token !== nativeAudioState.token) return;

    const bytes = new Uint8Array(await blob.arrayBuffer());
    if (token !== nativeAudioState.token) return;
    const b64 = uint8ArrayToBase64(bytes);
    const filePath = `tasmee3-audio/ayah-${Date.now()}-${token}.mp3`;

    let uri = null;
    try {
      const written = await Filesystem.writeFile({
        path: filePath,
        data: b64,
        directory: "CACHE",
        recursive: true,
      });
      uri = written && written.uri;
    } catch (err) {
      try {
        const written = await Filesystem.writeFile({
          path: filePath,
          data: b64,
          directory: "DATA",
          recursive: true,
        });
        uri = written && written.uri;
      } catch (_) {
        uri = null;
      }
    }
    if (!uri) {
      if (token === nativeAudioState.token) {
        delete audioEl.dataset.tasmeeNativeActive;
        nativeAudioState.pendingEl = null;
      }
      throw new Error("could not write temporary audio file");
    }
    if (token !== nativeAudioState.token) {
      deleteNativeAudioFile(filePath);
      return;
    }
    // Rejections here are handled by the caller (falls back to HTML audio).
    let result;
    try {
      result = await NativeAudio.playOnce({
        assetPath: uri,
        isUrl: true,
        volume: 1.0,
        autoPlay: true,
        deleteAfterPlay: true,
        notificationMetadata: {
          title: "سمّع — تلاوة القرآن الكريم",
          artist: "الشيخ محمود خليل الحصري",
          album: "سمّع",
        },
      });
    } catch (err) {
      await deleteNativeAudioFile(filePath);
      if (token === nativeAudioState.token) {
        delete audioEl.dataset.tasmeeNativeActive;
        nativeAudioState.pendingEl = null;
      }
      throw err;
    }

    const assetId = result && result.assetId;
    if (token !== nativeAudioState.token || !assetId) {
      if (assetId) await stopNativeAsset(assetId, filePath);
      else await deleteNativeAudioFile(filePath);
      return;
    }

    nativeAudioState.assetId = assetId;
    nativeAudioState.filePath = filePath;
    nativeAudioState.el = audioEl;
    nativeAudioState.pendingEl = null;
    nativeAudioState.isPlaying = true;
    nativeAudioState.position = 0;
    nativeAudioState.duration = 0;

    ensureNativeControlBar();
    document.body.classList.add("m-native-audio-mode");
    updateNativeControls();
    startNativePoll();

    // Duration may already be known right after playOnce resolves.
    try {
      const dur = await NativeAudio.getDuration({ assetId });
      if (nativeAudioState.assetId === assetId && dur && Number(dur.duration) > 0) {
        nativeAudioState.duration = Number(dur.duration);
        updateNativeControls();
      }
    } catch (_) {}
  }

  async function toggleNativePlayback() {
    const { NativeAudio } = nativeAudioPlugins();
    const assetId = nativeAudioState.assetId;
    if (!NativeAudio || !assetId) return;
    try {
      if (nativeAudioState.isPlaying) {
        await NativeAudio.pause({ assetId });
        if (nativeAudioState.assetId !== assetId) return;
        nativeAudioState.isPlaying = false;
      } else {
        await NativeAudio.resume({ assetId });
        if (nativeAudioState.assetId !== assetId) return;
        nativeAudioState.isPlaying = true;
      }
      updateNativeControls();
    } catch (err) {
      console.warn("[tasmee3-mobile] native audio toggle failed", err);
    }
  }

  async function seekNativePlayback(time) {
    const { NativeAudio } = nativeAudioPlugins();
    const assetId = nativeAudioState.assetId;
    if (!NativeAudio || !assetId || !Number.isFinite(time)) return;
    const max = nativeAudioState.duration || 0;
    const clamped = Math.max(0, max > 0 ? Math.min(max, time) : time);
    try {
      await NativeAudio.setCurrentTime({ assetId, time: clamped });
      if (nativeAudioState.assetId === assetId) {
        nativeAudioState.position = clamped;
        updateNativeControls();
      }
    } catch (_) {}
  }

  function initNativeAudio() {
    if (!nativeAudioAvailable()) return;

    if (!blobUrlsPatched && typeof URL.createObjectURL === "function") {
      blobUrlsPatched = true;
      const origCreate = URL.createObjectURL.bind(URL);
      const origRevoke = URL.revokeObjectURL.bind(URL);
      URL.createObjectURL = function patchedCreateObjectURL(obj) {
        const url = origCreate(obj);
        try {
          if (obj && typeof obj === "object" && typeof obj.size === "number") {
            blobUrlMap.set(url, obj);
          }
        } catch (_) {}
        return url;
      };
      URL.revokeObjectURL = function patchedRevokeObjectURL(url) {
        try {
          blobUrlMap.delete(url);
        } catch (_) {}
        return origRevoke(url);
      };
    }

    if (!mediaPatched && typeof HTMLMediaElement !== "undefined") {
      mediaPatched = true;
      originalPlay = HTMLMediaElement.prototype.play;
      originalPause = HTMLMediaElement.prototype.pause;

      HTMLMediaElement.prototype.play = function patchedPlay() {
        if (this && this.id === "ayah-audio-player" && nativeAudioAvailable()) {
          const blob =
            blobUrlMap.get(this.dataset.objUrl || "") ||
            blobUrlMap.get(this.currentSrc || "") ||
            blobUrlMap.get(this.src || "");
          if (blob) {
            return startNativePlayback(this, blob).catch((err) => {
              console.warn("[tasmee3-mobile] native playback failed; using HTML audio", err);
              try {
                if (nativeAudioState.pendingEl === this) nativeAudioState.pendingEl = null;
                delete this.dataset.tasmeeNativeActive;
                if (nativeAudioState.el === this) {
                  stopNativePlaybackAndReset().catch(() => {});
                } else {
                  document.body.classList.remove("m-native-audio-mode");
                }
              } catch (_) {}
              return originalPlay.call(this);
            });
          }
        }
        return originalPlay.call(this);
      };

      HTMLMediaElement.prototype.pause = function patchedPause() {
        if (
          this &&
          this.id === "ayah-audio-player" &&
          (nativeAudioState.el === this || nativeAudioState.pendingEl === this)
        ) {
          stopNativePlaybackAndReset().catch(() => {});
          return;
        }
        return originalPause.call(this);
      };
    }

    attachNativeAudioListeners();
    ensureNativeControlBar();
    // Configure the audio session early so background/lock-screen playback is ready.
    ensureNativeAudioConfigured().catch(() => {});
  }

  // -------------------------------------------------------------------------
  // Audio conversion for /api/check and live chunks (no ffmpeg in Pyodide)
  // -------------------------------------------------------------------------

  function isPcm16WavAt16kMono(bytes) {
    if (!bytes || bytes.length < 44) return false;
    const dv = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const tag = (offset) =>
      String.fromCharCode(
        bytes[offset],
        bytes[offset + 1],
        bytes[offset + 2],
        bytes[offset + 3]
      );
    if (tag(0) !== "RIFF" || tag(8) !== "WAVE") return false;
    let pos = 12;
    let fmtOk = false;
    let hasData = false;
    while (pos + 8 <= bytes.length) {
      const id = tag(pos);
      const size = dv.getUint32(pos + 4, true);
      if (id === "fmt ") {
        if (pos + 24 > bytes.length) return false;
        const format = dv.getUint16(pos + 8, true);
        const channels = dv.getUint16(pos + 10, true);
        const rate = dv.getUint32(pos + 12, true);
        const bits = dv.getUint16(pos + 22, true);
        fmtOk = format === 1 && channels === 1 && rate === 16000 && bits === 16;
      } else if (id === "data") {
        hasData = true;
        break;
      }
      pos += 8 + size + (size % 2);
    }
    return fmtOk && hasData;
  }

  function resampleLinearTo16k(input, sourceRate) {
    if (!input || !input.length) return new Float32Array(0);
    if (!sourceRate || sourceRate === 16000) return input;
    const ratio = sourceRate / 16000;
    const outLen = Math.max(1, Math.floor(input.length / ratio));
    const out = new Float32Array(outLen);
    for (let i = 0; i < outLen; i += 1) {
      const pos = i * ratio;
      const i0 = Math.floor(pos);
      const i1 = Math.min(input.length - 1, i0 + 1);
      const frac = pos - i0;
      out[i] = input[i0] * (1 - frac) + input[i1] * frac;
    }
    return out;
  }

  function encodeWav16kMono(samples) {
    const bytesPerSample = 2;
    const dataSize = samples.length * bytesPerSample;
    const buffer = new ArrayBuffer(44 + dataSize);
    const view = new DataView(buffer);
    const writeStr = (offset, str) => {
      for (let i = 0; i < str.length; i += 1) view.setUint8(offset + i, str.charCodeAt(i));
    };
    writeStr(0, "RIFF");
    view.setUint32(4, 36 + dataSize, true);
    writeStr(8, "WAVE");
    writeStr(12, "fmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, 16000, true);
    view.setUint32(28, 32000, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    writeStr(36, "data");
    view.setUint32(40, dataSize, true);
    let idx = 44;
    for (let i = 0; i < samples.length; i += 1) {
      const s = Math.max(-1, Math.min(1, samples[i]));
      view.setInt16(idx, s < 0 ? s * 0x8000 : s * 0x7fff, true);
      idx += 2;
    }
    return new Blob([buffer], { type: "audio/wav" });
  }

  async function convertAudioBlobToWav16kMono(blob) {
    try {
      if (!blob || !blob.size) return null;
      const headLen = Math.min(blob.size, 4096);
      const head = new Uint8Array(await blob.slice(0, headLen).arrayBuffer());
      if (isPcm16WavAt16kMono(head)) return null;

      const whole = await blob.arrayBuffer();
      const OfflineCtx = window.OfflineAudioContext || window.webkitOfflineAudioContext;
      if (!OfflineCtx) return null;
      const ctx = new OfflineCtx(1, 1, 16000);
      let decoded;
      try {
        decoded = await ctx.decodeAudioData(whole.slice(0));
      } catch (_) {
        return null;
      }
      if (!decoded || !decoded.length) return null;
      const frames = decoded.length;
      const channels = decoded.numberOfChannels || 1;
      const mono = new Float32Array(frames);
      for (let c = 0; c < channels; c += 1) {
        const data = decoded.getChannelData(c);
        for (let i = 0; i < frames; i += 1) mono[i] += data[i];
      }
      if (channels > 1) {
        for (let i = 0; i < frames; i += 1) mono[i] /= channels;
      }
      const resampled = resampleLinearTo16k(mono, decoded.sampleRate);
      return encodeWav16kMono(resampled);
    } catch (err) {
      console.warn("[tasmee3-mobile] audio conversion failed", err);
      return null;
    }
  }

  async function prepareRequestForBridge(req, url) {
    if (req.method === "GET" || req.method === "HEAD") return req;
    const ctype = (req.headers.get("content-type") || "").toLowerCase();
    const isMultipart = ctype.includes("multipart/form-data");
    const isAudioPath =
      url.pathname === "/api/check" || /^\/api\/live\/[^/]+\/chunk$/.test(url.pathname);
    if (!isMultipart || !isAudioPath) return req;

    try {
      const form = await req.clone().formData();
      const audio = form.get("audio");
      if (
        audio &&
        typeof audio !== "string" &&
        typeof audio.arrayBuffer === "function" &&
        typeof audio.size === "number"
      ) {
        const converted = await convertAudioBlobToWav16kMono(audio);
        if (converted) {
          const baseName =
            audio.name && typeof audio.name === "string"
              ? audio.name.replace(/\.[^.]+$/, "")
              : "audio";
          form.set("audio", converted, `${baseName || "audio"}.wav`);
          const headers = new Headers(req.headers);
          headers.delete("content-type");
          headers.delete("content-length");
          return new Request(req.url, {
            method: req.method,
            headers,
            body: form,
          });
        }
      }
    } catch (err) {
      console.warn("[tasmee3-mobile] multipart preparation failed", err);
    }
    return req;
  }

  // -------------------------------------------------------------------------
  // /api/listen — IndexedDB cache + direct everyayah.com fetch (CORS enabled)
  // -------------------------------------------------------------------------

  async function handleListenRequest(url) {
    const surah = Number.parseInt(url.searchParams.get("surah") || "", 10);
    const ayah = Number.parseInt(url.searchParams.get("ayah") || "", 10);
    if (
      !Number.isFinite(surah) ||
      !Number.isFinite(ayah) ||
      surah < 1 ||
      surah > 114 ||
      ayah < 1
    ) {
      return jsonResponse(400, { detail: "رقم السورة أو الآية غير صالح." });
    }

    const rec = resolveReciterInfo(url.searchParams.get("reciter"));
    const key = `${rec.id}:${surah}:${ayah}`;
    try {
      const cached = await idbGet("audio", key);
      if (cached && cached.data && cached.data.byteLength >= 512) {
        return new Response(cached.data, {
          status: 200,
          headers: {
            "content-type": "audio/mpeg",
            "cache-control": "no-store",
            "x-tasmee3-reciter": rec.id,
          },
        });
      }
    } catch (_) {}

    try {
      const controller = new AbortController();
      const timer = setTimeout(() => controller.abort(), 15000);
      const fileName = `${String(surah).padStart(3, "0")}${String(ayah).padStart(3, "0")}.mp3`;
      const upstreamUrl = `https://everyayah.com/data/${rec.folder}/${fileName}`;
      let response;
      try {
        response = await originalFetch(upstreamUrl, {
          signal: controller.signal,
          cache: "no-store",
        });
      } finally {
        clearTimeout(timer);
      }
      if (!response || !response.ok) throw new Error(`HTTP ${response ? response.status : "error"}`);
      const buffer = await response.arrayBuffer();
      if (!buffer || buffer.byteLength < 512) throw new Error("empty audio response");
      const stored = buffer.slice(0);
      try {
        await idbPut("audio", key, {
          data: stored,
          reciter: rec.id,
          savedAt: Date.now(),
          size: stored.byteLength,
        });
        pruneAudioCache().catch(() => {});
      } catch (_) {}
      return new Response(buffer.slice(0), {
        status: 200,
        headers: {
          "content-type": "audio/mpeg",
          "cache-control": "no-store",
          "x-tasmee3-reciter": rec.id,
        },
      });
    } catch (_) {
      return jsonResponse(503, { detail: AUDIO_ERROR_DETAIL });
    }
  }

  // -------------------------------------------------------------------------
  // Pyodide initialization
  // -------------------------------------------------------------------------

  async function initEngine(savedDbBytes) {
    setBootProgress(12, "جارٍ تحميل المحرك المحلي...");
    const pyodideModuleUrl = new URL("/pyodide/pyodide.js", window.location.href).href;
    const pyodideIndexUrl = new URL("/pyodide/", window.location.href).href;

    const appZipPromise = originalFetch("/pyodide/app.zip").then((res) => {
      if (!res.ok) throw new Error(`app.zip HTTP ${res.status}`);
      return res.arrayBuffer();
    });
    const runtimePromise = originalFetch("/mobile_runtime.py").then((res) => {
      if (!res.ok) throw new Error(`mobile_runtime.py HTTP ${res.status}`);
      return res.text();
    });

    let mod;
    try {
      mod = await import(/* webpackIgnore: true */ pyodideModuleUrl);
    } catch (err) {
      const e = new Error(
        "تعذر تحميل المحرك المحلي المضمّن. أعد تثبيت التطبيق ثم حاول مجدداً."
      );
      e.userMessage = e.message;
      throw e;
    }
    if (!mod || typeof mod.loadPyodide !== "function") {
      throw new Error("تعذر تهيئة المحرك المحلي.");
    }

    setBootProgress(24, "جارٍ تشغيل المحرك الصوتي...");
    pyodide = await mod.loadPyodide({
      indexURL: pyodideIndexUrl,
      stdout: (text) => {
        try {
          console.debug("[py]", text);
        } catch (_) {}
      },
      stderr: (text) => {
        try {
          console.debug("[py:err]", text);
        } catch (_) {}
      },
    });

    setBootProgress(42, "جارٍ تحميل مكتبات التطبيق...");
    await pyodide.loadPackage(PYODIDE_PACKAGES, {
      messageCallback: (msg) => {
        if (typeof msg === "string" && msg.length < 120) {
          console.debug("[pyodide]", msg);
        }
      },
      errorCallback: (msg) => {
        console.warn("[pyodide:error]", msg);
      },
    });

    const [appZipBuffer, runtimeSource] = await Promise.all([appZipPromise, runtimePromise]);

    setBootProgress(64, "جارٍ تجهيز بيانات التطبيق...");
    pyodide.FS.mkdirTree("/tmp");
    pyodide.FS.mkdirTree("/data");
    pyodide.FS.mkdirTree("/models");
    pyodide.FS.writeFile("/app.zip", new Uint8Array(appZipBuffer));
    if (savedDbBytes && savedDbBytes.length) {
      pyodide.FS.writeFile("/data/history.db", savedDbBytes);
    }

    pyodide.runPython(runtimeSource);
    pyodide.globals.set("RESTORE_DB_B64", "");

    setBootProgress(80, "جارٍ تشغيل محرك فحص التلاوة...");
    await pyodide.runPythonAsync("await mobile_init()");
    mobileHandleRequest = pyodide.globals.get("mobile_handle_request");
    if (typeof mobileHandleRequest !== "function") {
      throw new Error("تعذر تهيئة محرك فحص التلاوة.");
    }
  }

  // -------------------------------------------------------------------------
  // Fetch bridge to FastAPI
  // -------------------------------------------------------------------------

  function shouldPersistDb(method, path) {
    if (method === "GET" || method === "HEAD") return false;
    if (path.startsWith("/api/model/")) return false;
    if (path === "/api/live/start") return false;
    if (/^\/api\/live\/[^/]+\/(chunk|hint|skip|mode)$/.test(path)) return false;
    if (method === "DELETE" && /^\/api\/live\/[^/]+$/.test(path)) return false;
    return true;
  }

  async function bridgeApiRequest(inputReq, parsedUrl) {
    if (!pyodide || !mobileHandleRequest) {
      return jsonResponse(500, {
        detail: "المحرك المحلي غير جاهز بعد. حاول مجدداً.",
      });
    }

    let req = inputReq;
    try {
      req = await prepareRequestForBridge(req, parsedUrl);
    } catch (err) {
      console.warn("[tasmee3-mobile] request preparation failed", err);
    }

    const method = (req.method || "GET").toUpperCase();
    const path = parsedUrl.pathname;
    const query = parsedUrl.search ? parsedUrl.search.slice(1) : "";
    const headers = [];
    try {
      req.headers.forEach((value, name) => {
        const lower = String(name).toLowerCase();
        if (
          lower === "accept-encoding" ||
          lower === "connection" ||
          lower === "transfer-encoding" ||
          lower === "content-length" ||
          lower === "host"
        ) {
          return;
        }
        headers.push([lower, String(value)]);
      });
    } catch (_) {}

    let bodyBytes = new Uint8Array(0);
    if (method !== "GET" && method !== "HEAD") {
      try {
        bodyBytes = new Uint8Array(await req.arrayBuffer());
      } catch (_) {
        bodyBytes = new Uint8Array(0);
      }
    }

    try {
      pyodide.FS.writeFile("/tmp/tasmee3_req_body", bodyBytes);
      pyodide.globals.set(
        "_MOBILE_REQ_META",
        JSON.stringify({
          method,
          path,
          query,
          headers,
          body_path: "/tmp/tasmee3_req_body",
        })
      );
    } catch (err) {
      console.error("[tasmee3-mobile] could not stage request", err);
      return jsonResponse(500, {
        detail: "حدث خطأ داخلي أثناء تجهيز الطلب. حاول مجدداً.",
      });
    }

    let envelope;
    try {
      const envelopeJson = await mobileHandleRequest();
      envelope = JSON.parse(String(envelopeJson));
    } catch (err) {
      console.error("[tasmee3-mobile] API bridge failure", err);
      return jsonResponse(500, {
        detail: "حدث خطأ داخلي أثناء معالجة الطلب. حاول مجدداً.",
      });
    }

    const status = Number(envelope && envelope.status) || 200;
    const outHeaders = new Headers();
    const rawHeaders = (envelope && envelope.headers) || [];
    for (const pair of rawHeaders) {
      if (!pair || pair.length < 2) continue;
      const name = String(pair[0]);
      const lower = name.toLowerCase();
      if (
        lower === "content-encoding" ||
        lower === "content-length" ||
        lower === "transfer-encoding" ||
        lower === "connection"
      ) {
        continue;
      }
      try {
        outHeaders.append(name, String(pair[1]));
      } catch (_) {}
    }

    let responseBody = null;
    if (status !== 204 && status !== 205 && status !== 304) {
      try {
        responseBody = base64ToUint8Array((envelope && envelope.body) || "");
      } catch (_) {
        responseBody = new Uint8Array(0);
      }
    }

    if (shouldPersistDb(method, path)) {
      await persistDbFromFs();
    }

    try {
      return new Response(responseBody, { status, headers: outHeaders });
    } catch (err) {
      console.error("[tasmee3-mobile] could not build response", err);
      return jsonResponse(500, {
        detail: "حدث خطأ داخلي أثناء إرجاع النتيجة. حاول مجدداً.",
      });
    }
  }

  function enqueueApi(task) {
    const run = apiQueue.then(task, task);
    apiQueue = run.then(
      () => undefined,
      () => undefined
    );
    return run;
  }

  function installFetchBridge() {
    window.fetch = function mobileFetch(input, init) {
      let req;
      let url;
      try {
        req = new Request(input, init);
        url = new URL(req.url, window.location.href);
      } catch (_) {
        return originalFetch(input, init);
      }
      const sameOrigin = url.origin === window.location.origin;
      if (!sameOrigin || !url.pathname.startsWith("/api/")) {
        return originalFetch(req);
      }
      if (url.pathname === "/api/listen" && (req.method === "GET" || req.method === "HEAD")) {
        return handleListenRequest(url);
      }
      const parsedUrl = url;
      const preparedReq = req;
      return enqueueApi(() => bridgeApiRequest(preparedReq, parsedUrl));
    };
  }

  // -------------------------------------------------------------------------
  // Load the existing SPA after everything is ready
  // -------------------------------------------------------------------------

  function loadAppScript() {
    return new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = "/static/app.js";
      script.async = false;
      script.onload = () => resolve();
      script.onerror = () => reject(new Error("تعذر تحميل واجهة التطبيق."));
      document.body.appendChild(script);
    });
  }

  function waitForUiReady(timeoutMs = 25000) {
    return new Promise((resolve, reject) => {
      const startedAt = Date.now();
      const check = () => {
        const surahSelect = getEl("surah-select");
        const startAyah = getEl("start-ayah");
        const ready =
          surahSelect &&
          surahSelect.options &&
          surahSelect.options.length > 1 &&
          startAyah &&
          startAyah.options &&
          startAyah.options.length > 0;
        if (ready) {
          resolve();
          return;
        }
        if (Date.now() - startedAt >= timeoutMs) {
          reject(new Error("تأخر تجهيز واجهة التطبيق. اضغط إعادة المحاولة."));
          return;
        }
        setTimeout(check, 60);
      };
      check();
    });
  }

  function finishBoot() {
    bootFinished = true;
    document.documentElement.classList.remove("m-booting");
    setBootProgress(100, "جاهز");
    const overlay = getEl("tasmee3-boot-overlay");
    if (overlay) {
      overlay.classList.add("is-hidden");
      setTimeout(() => {
        try {
          overlay.remove();
        } catch (_) {}
      }, 420);
    }
    hideNativeSplash();
    applyStatusBarTheme();
    updateNativeControls();
    console.log(`[tasmee3-mobile] ready v${MOBILE_VERSION}`);
    let uiActionChain = Promise.resolve();
    const uiActionQueue = {
      enqueue(task) {
        const run = uiActionChain.then(task, task);
        uiActionChain = run.then(() => undefined, () => undefined);
        return run;
      },
      get pending() {
        return false;
      },
    };
    window.tasmee3UiQueue = uiActionQueue;
    window.tasmee3Mobile = {
      version: MOBILE_VERSION,
      ready: true,
      showToast,
      checkForUpdates: () => checkForUpdates({ manual: true }),
      showUpdateBanner,
      enqueueUiAction: (task) => uiActionQueue.enqueue(task),
    };

    setupUpdateUi();
    window.dispatchEvent(new Event("tasmee3:native-ready"));

    // Configure audio + warm up the bundled Golden model in the background.
    ensureNativeAudioConfigured().catch(() => {});
    if (getPlugin("TasmeeGolden")) {
      loadNativeGoldenModel().catch(() => {});
    }
    const Network = getPlugin("Network");
    if (Network && typeof Network.getStatus === "function") {
      Promise.resolve(Network.getStatus())
        .then((status) => {
          if (status && status.connected === false) {
            showToast("لا يوجد اتصال بالإنترنت — التسميع يعمل محلياً", 3600);
          }
        })
        .catch(() => {});
    }
  }

  async function start() {
    const retry = getEl("tasmee3-boot-retry");
    if (retry) {
      retry.addEventListener("click", () => {
        try {
          window.location.reload();
        } catch (_) {}
      });
    }

    // Hide the native splash quickly so the branded progress overlay is visible.
    requestAnimationFrame(() => {
      requestAnimationFrame(() => hideNativeSplash());
    });

    try {
      setupStatusBarTheme();
      setupNetworkEvents();
      setupAppBackButton();
      installNativeNotificationsBridge();
      setupResumeEvents();

      setBootProgress(5, "جارٍ قراءة بياناتك المحفوظة...");
      const savedDb = await loadPersistedDb();

      await initEngine(savedDb);

      // Install bridges before app.js starts making requests.
      installFetchBridge();
      setupNativeGoldenBridge();
      initNativeAudio();

      setBootProgress(90, "جارٍ فتح واجهة سمّع...");
      await loadAppScript();
      await waitForUiReady();
      finishBoot();
    } catch (err) {
      showBootError(err);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start, { once: true });
  } else {
    start();
  }
})();
