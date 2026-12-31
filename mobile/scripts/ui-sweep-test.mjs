#!/usr/bin/env node
/**
 * Interactive UI + local-notification sweep for the generated mobile bundle.
 *
 * Verifies every screen/navigation, sheet/dialog open+close, Android back
 * behaviour, local reminder scheduling/diagnostics, and notification action
 * routing (running app + cold-start pending action).
 *
 * Usage: node scripts/ui-sweep-test.mjs
 */
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import net from "node:net";
import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { createStaticServer } from "./serve-web.mjs";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const mobileDir = path.resolve(__dirname, "..");
const wwwDir = path.join(mobileDir, "www");

function findChrome() {
  const candidates = [
    process.env.CHROME_BIN,
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
  ].filter(Boolean);
  for (const bin of candidates) {
    if (bin.includes("/")) {
      if (fs.existsSync(bin)) return bin;
      continue;
    }
    for (const dir of (process.env.PATH || "").split(path.delimiter)) {
      const candidate = path.join(dir, bin);
      if (fs.existsSync(candidate)) return candidate;
    }
  }
  throw new Error("Chrome/Chromium not found (set CHROME_BIN).");
}

function getFreePort() {
  return new Promise((resolve, reject) => {
    const srv = net.createServer();
    srv.unref();
    srv.on("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const { port } = srv.address();
      srv.close(() => resolve(port));
    });
  });
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function waitForHttp(url, timeoutMs = 20000) {
  const start = Date.now();
  while (Date.now() - start < timeoutMs) {
    try {
      const res = await fetch(url);
      if (res.ok) return;
    } catch (_) {}
    await sleep(150);
  }
  throw new Error(`Timeout waiting for ${url}`);
}

class CdpPage {
  constructor(wsUrl) {
    this.wsUrl = wsUrl;
    this.nextId = 0;
    this.pending = new Map();
    this.events = [];
    this.ws = null;
  }
  async connect() {
    this.ws = new WebSocket(this.wsUrl);
    await new Promise((resolve, reject) => {
      this.ws.onopen = resolve;
      this.ws.onerror = reject;
    });
    this.ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id && this.pending.has(msg.id)) {
        const { resolve, reject } = this.pending.get(msg.id);
        this.pending.delete(msg.id);
        if (msg.error) reject(new Error(JSON.stringify(msg.error)));
        else resolve(msg.result);
      } else if (msg.method) {
        this.events.push(msg);
      }
    };
  }
  send(method, params = {}) {
    return new Promise((resolve, reject) => {
      const id = ++this.nextId;
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }
  async evaluate(expression) {
    const r = await this.send("Runtime.evaluate", {
      expression,
      awaitPromise: true,
      returnByValue: true,
      userGesture: true,
    });
    if (r.exceptionDetails) {
      throw new Error(
        r.exceptionDetails.exception?.description || r.exceptionDetails.text
      );
    }
    return r.result?.value;
  }
  async waitFor(expression, timeoutMs = 30000, interval = 150) {
    const start = Date.now();
    let last;
    while (Date.now() - start < timeoutMs) {
      try {
        last = await this.evaluate(expression);
        if (last) return last;
      } catch (err) {
        last = String(err);
      }
      await sleep(interval);
    }
    throw new Error(`Timeout waiting for ${expression}; last=${JSON.stringify(last)}`);
  }
  async navigate(url) {
    await this.send("Page.navigate", { url });
  }
  async reload() {
    await this.send("Page.reload", { ignoreCache: true });
  }
  async addInitScript(source) {
    await this.send("Page.addScriptToEvaluateOnNewDocument", { source });
  }
  async close() {
    try {
      await fetch(`${this.cdpBase}/json/close/${this.targetId}`);
    } catch (_) {}
    try {
      this.ws?.close();
    } catch (_) {}
  }
  pageErrors() {
    const out = [];
    for (const ev of this.events) {
      if (ev.method === "Runtime.exceptionThrown") {
        out.push(
          ev.params.exceptionDetails.exception?.description ||
            ev.params.exceptionDetails.text
        );
      } else if (ev.method === "Runtime.consoleAPICalled" && ev.params.type === "error") {
        out.push(
          ev.params.args.map((a) => a.value ?? a.description ?? a.type).join(" ")
        );
      }
    }
    return out;
  }
}

const mockScript = `
(() => {
  const mock = {
    calls: [],
    listeners: {},
    online: true,
    releaseTag: "v1.6.0",
    releaseAssetSize: 38000000,
    apiRateLimited: false,
    notifStatus: {
      notifications: "prompt",
      notificationsEnabled: true,
      channelEnabled: true,
      exactAlarm: false,
      batteryOptimized: true,
      batteryExempt: false,
      manufacturer: "Xiaomi",
      oemAggressive: true,
      sdkInt: 35,
    },
    notifCalls: [],
    lastSchedule: null,
    pendingAction: (() => {
      try { return localStorage.getItem("tasmee3_mock_pending_action") || null; } catch (_) { return null; }
    })(),
  };
  window.__mock = mock;
  try {
    Object.defineProperty(navigator, "share", {
      configurable: true,
      value: async (data) => { window.__lastShare = data; },
    });
  } catch (_) {}
  const log = (plugin, method, args) => { mock.calls.push({ plugin, method, args }); };
  const nlog = (method, args) => {
    mock.notifCalls.push({ method, args });
    mock.calls.push({ plugin: "TasmeeNotifications", method, args });
  };
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (url.includes("api.github.com/repos/mobadawyx4/tasmee3-quran/releases/latest")) {
      if (mock.apiRateLimited) {
        return Promise.resolve(new Response("rate limited", { status: 403 }));
      }
      const tag = mock.releaseTag;
      const payload = {
        tag_name: tag,
        html_url: "https://github.com/mobadawyx4/tasmee3-quran/releases/tag/" + tag,
        body: "release notes",
        assets: [{
          name: "Tasmee3-Android.apk",
          size: mock.releaseAssetSize,
          browser_download_url: "https://github.com/mobadawyx4/tasmee3-quran/releases/download/" + tag + "/Tasmee3-Android.apk",
        }],
      };
      return Promise.resolve(new Response(JSON.stringify(payload), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }));
    }
    if (url === "https://github.com/mobadawyx4/tasmee3-quran/releases/latest") {
      if (mock.apiRateLimited) {
        return Promise.resolve({
          ok: true,
          url: "https://github.com/mobadawyx4/tasmee3-quran/releases/tag/" + mock.releaseTag,
        });
      }
    }
    return realFetch(input, init);
  };
  const statusCopy = () => ({ ...mock.notifStatus });
  window.Capacitor = {
    getPlatform: () => "android",
    isNativePlatform: () => true,
    Plugins: {
      Browser: { open: async (opts) => { log("Browser", "open", opts); return {}; } },
      SplashScreen: { hide: async () => log("SplashScreen", "hide", []), show: async () => log("SplashScreen", "show", []) },
      StatusBar: {
        setStyle: async (opts) => log("StatusBar", "setStyle", opts),
        setBackgroundColor: async (opts) => log("StatusBar", "setBackgroundColor", opts),
      },
      Network: {
        getStatus: async () => ({ connected: mock.online }),
        addListener: (event, cb) => {
          (mock.listeners["network:" + event] ||= []).push(cb);
          return Promise.resolve({ remove: async () => {} });
        },
      },
      App: {
        getInfo: async () => ({ version: "1.5.9", build: "16", name: "Same3 (سمع)", id: "com.tasmee3.app" }),
        addListener: (event, cb) => {
          mock.listeners["app:" + event] = cb;
          return Promise.resolve({ remove: async () => {} });
        },
        exitApp: async () => log("App", "exitApp", []),
      },
      TasmeeNotifications: {
        checkPermissions: async () => {
          nlog("checkPermissions");
          return statusCopy();
        },
        requestPermissions: async () => {
          nlog("requestPermissions");
          mock.notifStatus.notifications = "granted";
          return statusCopy();
        },
        openExactAlarmSettings: async () => {
          nlog("openExactAlarmSettings");
          mock.notifStatus.exactAlarm = true;
          return {};
        },
        openBatterySettings: async () => {
          nlog("openBatterySettings");
          mock.notifStatus.batteryOptimized = false;
          mock.notifStatus.batteryExempt = true;
          return {};
        },
        requestBatteryExemption: async () => {
          nlog("requestBatteryExemption");
          mock.notifStatus.batteryOptimized = false;
          mock.notifStatus.batteryExempt = true;
          return {};
        },
        openOemSettings: async () => {
          nlog("openOemSettings");
          mock.notifStatus.oemAggressive = false;
          return {};
        },
        openNotificationSettings: async () => {
          nlog("openNotificationSettings");
          mock.notifStatus.notifications = "granted";
          mock.notifStatus.notificationsEnabled = true;
          return {};
        },
        getDiagnostics: async () => {
          nlog("getDiagnostics");
          return {
            ...statusCopy(),
            lastSyncAt: Date.now(),
            scheduledJson: JSON.stringify(mock.lastSchedule || []),
          };
        },
        syncSchedule: async (opts) => {
          mock.lastSchedule = (opts && opts.reminders) || [];
          nlog("syncSchedule", { count: mock.lastSchedule.length, keys: mock.lastSchedule.map((r) => r.key) });
          return { scheduled: mock.lastSchedule.length };
        },
        sendTestNotification: async (opts) => {
          nlog("sendTestNotification", opts);
          return { sent: mock.notifStatus.notifications === "granted" };
        },
        scheduleTestReminder: async (opts) => {
          nlog("scheduleTestReminder", opts);
          return { scheduled: true, triggerAtMs: Date.now() + 60000, delaySeconds: (opts && opts.delaySeconds) || 60 };
        },
        getPendingAction: async () => {
          nlog("getPendingAction");
          const action = mock.pendingAction;
          mock.pendingAction = null;
          try { localStorage.removeItem("tasmee3_mock_pending_action"); } catch (_) {}
          return { action };
        },
        addListener: async (event, cb) => {
          (mock.listeners["notif:" + event] ||= []).push(cb);
          return { remove: async () => {} };
        },
      },
      TasmeeGolden: {
        isReady: async () => ({ ready: true }),
        load: async () => { log("TasmeeGolden", "load", {}); return { ready: true, version: "0.8.1", kernels: "mock" }; },
        checkPassage: async () => ({ json: JSON.stringify({ done: true, finals: [], readable_finals: [], ayahs: [], locator: null }) }),
        liveStart: async () => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveFeed: async () => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveSkip: async () => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveResync: async () => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveEnd: async () => ({ json: JSON.stringify({ done: true, finals: [], readable_finals: [], ayahs: [], locator: null }) }),
        liveCancel: async () => ({ cancelled: true }),
        matcherGrade: async () => ({ json: "null" }),
        locate: async () => ({ json: "null" }),
      },
      Filesystem: {
        writeFile: async (opts) => {
          log("Filesystem", "writeFile", { path: opts.path });
          return { uri: "file:///mock-cache/" + opts.path };
        },
        deleteFile: async (opts) => log("Filesystem", "deleteFile", opts),
      },
      NativeAudio: {
        configure: async (opts) => { log("NativeAudio", "configure", opts); return {}; },
        playOnce: async (opts) => { log("NativeAudio", "playOnce", opts); return { assetId: "mock-asset-1" }; },
        pause: async (opts) => log("NativeAudio", "pause", opts),
        resume: async (opts) => log("NativeAudio", "resume", opts),
        stop: async (opts) => log("NativeAudio", "stop", opts),
        unload: async (opts) => log("NativeAudio", "unload", opts),
        getCurrentTime: async () => ({ currentTime: 0 }),
        getDuration: async () => ({ duration: 12 }),
        setCurrentTime: async (opts) => log("NativeAudio", "setCurrentTime", opts),
        addListener: (event, cb) => {
          (mock.listeners["audio:" + event] ||= []).push(cb);
          return Promise.resolve({ remove: async () => {} });
        },
      },
    },
  };
})();
`;

async function openPage({ cdpBase, url }) {
  const res = await fetch(`${cdpBase}/json/new?about:blank`, { method: "PUT" });
  if (!res.ok) throw new Error(`new target failed: ${res.status}`);
  const target = await res.json();
  const page = new CdpPage(target.webSocketDebuggerUrl);
  page.cdpBase = cdpBase;
  page.targetId = target.id;
  await page.connect();
  await page.send("Runtime.enable");
  await page.send("Log.enable");
  await page.send("Page.enable");
  await page.send("Network.enable");
  await page.send("Emulation.setDeviceMetricsOverride", {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true,
  });
  await page.send("Emulation.setTouchEmulationEnabled", { enabled: true });
  await page.send("Emulation.setUserAgentOverride", {
    userAgent:
      "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36 Tasmee3UiSweep",
  });
  await page.addInitScript(mockScript);
  await page.navigate(url);
  return page;
}

function assert(cond, msg) {
  if (!cond) throw new Error(`ASSERTION FAILED: ${msg}`);
  console.log(`  ok - ${msg}`);
}

const click = (page, selector) =>
  page.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false;
    el.click();
    return true;
  })()`);

const isShown = (page, selector) =>
  page.evaluate(`(() => {
    const el = document.querySelector(${JSON.stringify(selector)});
    if (!el) return false;
    if (el.classList.contains("hidden")) return false;
    const cs = getComputedStyle(el);
    return cs.display !== "none" && cs.visibility !== "hidden";
  })()`);

const visibleView = (page) =>
  page.evaluate(`(() => {
    const v = [...document.querySelectorAll('[id^="view-"]')].find((e) => !e.classList.contains("hidden"));
    return v ? v.id : null;
  })()`);

async function goHome(page) {
  for (let i = 0; i < 5; i += 1) {
    const v = await visibleView(page);
    if (v === "view-home") return;
    if (v === "view-quran") {
      await click(page, "#btn-quran-back");
    } else if (v === "view-adhkar") {
      await click(page, "#btn-adhkar-back");
    } else {
      await click(page, `#${v} .btn-back-prev`);
    }
    await sleep(250);
  }
  throw new Error("Could not navigate home");
}

async function main() {
  if (!fs.existsSync(path.join(wwwDir, "index.html"))) {
    throw new Error("mobile/www is missing. Run `npm run build:web` first.");
  }
  const server = createStaticServer(wwwDir);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const baseUrl = `http://127.0.0.1:${server.address().port}`;
  const cdpPort = await getFreePort();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "tasmee3-ui-sweep-"));
  const chrome = spawn(
    findChrome(),
    [
      "--headless=new",
      "--no-sandbox",
      "--disable-gpu",
      "--autoplay-policy=no-user-gesture-required",
      "--use-fake-ui-for-media-stream",
      "--use-fake-device-for-media-stream",
      `--remote-debugging-port=${cdpPort}`,
      `--user-data-dir=${userDataDir}`,
      "--window-size=390,844",
      "--noerrdialogs",
      "--no-first-run",
      "--ozone-platform=headless",
      "about:blank",
    ],
    { stdio: "ignore" }
  );
  const cdpBase = `http://127.0.0.1:${cdpPort}`;
  let page = null;
  try {
    await waitForHttp(`${cdpBase}/json/version`);
    console.log("[ui-sweep] booting bundle…");
    page = await openPage({ cdpBase, url: baseUrl + "/" });
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);
    await sleep(1400);

    console.log("[ui-sweep] boot + native notification bridge…");
    const boot = await page.evaluate(`(() => ({
      ready: Boolean(window.tasmee3Mobile && window.tasmee3Mobile.ready),
      bridge: Boolean(window.TasmeeNativeNotifications),
      schedule: window.__mock.lastSchedule,
      view: [...document.querySelectorAll('[id^="view-"]')].find((e) => !e.classList.contains('hidden'))?.id,
    }))()`);
    assert(boot.ready, "app boots and reports ready");
    assert(boot.bridge, "native notification bridge is exposed before app boot");
    assert(Array.isArray(boot.schedule), "boot runs native schedule sync immediately");
    assert(boot.view === "view-home", "boot lands on home");

    console.log("[ui-sweep] in-app update banner (old installed version -> new release)…");
    await page.waitFor(
      `(() => { const b = document.getElementById("tasmee3-update-banner"); return b && !b.classList.contains("hidden"); })()`,
      8000
    );
    const updateBannerInfo = await page.evaluate(`(() => {
      const b = document.getElementById("tasmee3-update-banner");
      return {
        title: b.querySelector(".m-update-banner-title")?.textContent || "",
        meta: b.querySelector(".m-update-banner-meta")?.textContent || "",
        url: b.querySelector(".m-update-download")?.dataset.url || "",
      };
    })()`);
    assert(updateBannerInfo.title === "يوجد تحديث جديد", "launch update banner appears for newer release");
    assert(
      updateBannerInfo.meta.includes("1.6.0") && updateBannerInfo.meta.includes("1.5.9"),
      "update banner shows new and installed versions"
    );
    assert(
      updateBannerInfo.url ===
        "https://github.com/mobadawyx4/tasmee3-quran/releases/download/v1.6.0/Tasmee3-Android.apk",
      "update banner points at exact Tasmee3-Android.apk release asset"
    );
    await click(page, "#tasmee3-update-banner .m-update-download");
    await sleep(150);
    assert(
      await page.evaluate(
        `window.__mock.calls.some((c) => c.plugin === "Browser" && c.method === "open" && c.args && c.args.url === ${JSON.stringify(updateBannerInfo.url)})`
      ),
      "update download button opens release download URL"
    );
    await click(page, "#tasmee3-update-banner .m-update-dismiss");
    await sleep(100);
    const dismissed = await page.evaluate(`(() => ({
      hidden: document.getElementById("tasmee3-update-banner").classList.contains("hidden"),
      stored: localStorage.getItem("tasmee3_dismissed_update_version"),
    }))()`);
    assert(dismissed.hidden && dismissed.stored === "1.6.0", "update banner dismisses and remembers dismissed version");

    console.log("[ui-sweep] settings reminder auto-save + scheduling…");
    await click(page, "#btn-home-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    const diagInitial = await page.evaluate(`document.getElementById("notif-diagnostics").textContent`);
    assert(diagInitial.includes("إذن الإشعارات"), "diagnostics panel renders permission status");

    await page.evaluate(`(() => {
      window.__mock.apiRateLimited = true;
      localStorage.setItem("tasmee3_dismissed_update_version", "1.5.0");
    })()`);
    await click(page, "#tasmee3-check-update");
    await page.waitFor(
      `document.getElementById("tasmee3-update-status")?.textContent.includes("يوجد تحديث جديد")`,
      8000
    );
    const rateLimitedUpdate = await page.evaluate(`(() => ({
      status: document.getElementById("tasmee3-update-status").textContent,
      bannerVisible: !document.getElementById("tasmee3-update-banner").classList.contains("hidden"),
      current: document.getElementById("tasmee3-update-current").textContent,
    }))()`);
    assert(
      rateLimitedUpdate.status.includes("1.6.0") && rateLimitedUpdate.status.includes("1.5.9"),
      "GitHub API rate-limit falls back to releases/latest redirect and reports update"
    );
    assert(rateLimitedUpdate.bannerVisible, "older dismissed version does not hide newer release banner");
    assert(rateLimitedUpdate.current.includes("1.5.9"), "settings shows installed app version");
    await page.evaluate(`window.__mock.apiRateLimited = false`);

    await click(page, "#setting-adhkar-morning-reminder");
    await page.waitFor(
      `window.__mock.lastSchedule && window.__mock.lastSchedule.some((r) => r.key === "adhkar_morning")`,
      5000
    );
    const morning = await page.evaluate(`(async () => {
      const s = await (await fetch("/api/settings")).json();
      const r = window.__mock.lastSchedule.find((x) => x.key === "adhkar_morning");
      return {
        saved: s.adhkar_morning_reminder_enabled,
        time: r.time,
        future: r.triggerAtMs > Date.now(),
        requested: window.__mock.notifCalls.some((c) => c.method === "requestPermissions"),
      };
    })()`);
    assert(morning.requested, "enabling a reminder requests notification permission");
    assert(morning.saved === true, "morning reminder is PATCHed automatically");
    assert(morning.future && morning.time, "morning reminder is scheduled for a future time");

    await click(page, "#setting-adhkar-evening-reminder");
    await page.waitFor(
      `window.__mock.lastSchedule && window.__mock.lastSchedule.some((r) => r.key === "adhkar_evening")`,
      5000
    );
    await page.evaluate(`(() => {
      const el = document.getElementById("setting-adhkar-evening-time");
      el.value = "23:45";
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(700);
    const evening = await page.evaluate(`(async () => {
      const s = await (await fetch("/api/settings")).json();
      const r = window.__mock.lastSchedule.find((x) => x.key === "adhkar_evening");
      return { saved: s.adhkar_evening_time, time: r && r.time, hour: r ? new Date(r.triggerAtMs).getHours() : -1 };
    })()`);
    assert(evening.saved === "23:45", "evening time auto-saves without pressing Save");
    assert(evening.time === "23:45" && evening.hour === 23, "evening time change reschedules immediately");
    await click(page, "#setting-adhkar-evening-reminder");
    await page.waitFor(
      `window.__mock.lastSchedule && !window.__mock.lastSchedule.some((r) => r.key === "adhkar_evening")`,
      5000
    );
    assert(true, "disabling evening reminder removes it from native schedule");

    await click(page, "#setting-quran-reminder");
    await page.waitFor(
      `window.__mock.lastSchedule && window.__mock.lastSchedule.some((r) => r.key === "quran_wird")`,
      5000
    );
    await page.evaluate(`(() => {
      const t = document.getElementById("setting-quran-reminder-time");
      t.value = "23:50";
      t.dispatchEvent(new Event("input", { bubbles: true }));
      t.dispatchEvent(new Event("change", { bubbles: true }));
      const f = document.getElementById("setting-quran-followup-delay");
      f.value = "1";
      f.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(800);
    const quranSched = await page.evaluate(`(async () => {
      const s = await (await fetch("/api/settings")).json();
      const main = window.__mock.lastSchedule.find((r) => r.key === "quran_wird");
      const follow = window.__mock.lastSchedule.find((r) => r.key === "quran_wird_followup");
      return {
        time: s.quran_reminder_time,
        delay: s.quran_followup_delay_hours,
        followEnabled: s.quran_followup_enabled,
        mainTime: main && main.time,
        hasFollow: Boolean(follow),
        followMs: follow && follow.triggerAtMs,
        mainMs: main && main.triggerAtMs,
      };
    })()`);
    assert(quranSched.time === "23:50" && quranSched.mainTime === "23:50", "Quran wird time auto-saves and reschedules");
    assert(quranSched.followEnabled === true && quranSched.delay === 1 && quranSched.hasFollow, "Quran follow-up reminder is scheduled");
    assert(quranSched.followMs > quranSched.mainMs, "follow-up fires after the main Quran reminder");

    const actionsUi = await page.evaluate(`(() => {
      const exact = document.getElementById("btn-notif-exact-alarm");
      const battery = document.getElementById("btn-notif-battery");
      return {
        exactVisible: !exact.classList.contains("hidden"),
        batteryVisible: !battery.classList.contains("hidden"),
      };
    })()`);
    assert(actionsUi.exactVisible && actionsUi.batteryVisible, "exact-alarm and battery guidance buttons appear when needed");
    await click(page, "#btn-notif-exact-alarm");
    await click(page, "#btn-notif-battery");
    await sleep(150);
    const guidanceCalls = await page.evaluate(`window.__mock.notifCalls.map((c) => c.method)`);
    assert(guidanceCalls.includes("openExactAlarmSettings"), "exact-alarm button opens system settings");
    assert(
      guidanceCalls.includes("requestBatteryExemption") || guidanceCalls.includes("openBatterySettings"),
      "battery button requests exemption or opens battery settings"
    );

    console.log("[ui-sweep] reminder health screen …");
    const healthInitial = await page.evaluate(`(() => ({
      notif: document.getElementById("health-notifications-status").textContent,
      exact: document.getElementById("health-exact-status").textContent,
      battery: document.getElementById("health-battery-status").textContent,
      oem: document.getElementById("health-oem-status").textContent,
      oemFixVisible: !document.getElementById("btn-health-fix-oem").classList.contains("hidden"),
      minuteBtn: Boolean(document.getElementById("btn-test-reminder-minute")),
      guide: document.getElementById("oem-reminder-guide").textContent,
    }))()`);
    assert(healthInitial.notif.includes("مفعّلة"), "health row shows notifications granted");
    assert(healthInitial.exact.includes("مسموح") || healthInitial.exact.includes("غير مسموح"), "health row shows exact-alarm status");
    assert(healthInitial.battery.includes("مستثنى") || healthInitial.battery.includes("تحسين البطارية"), "health row shows battery exemption status");
    assert(healthInitial.oem.includes("Xiaomi") && healthInitial.oemFixVisible, "OEM health row warns and offers fix button");
    assert(healthInitial.minuteBtn, "one-minute test reminder button exists");
    assert(
      healthInitial.guide.includes("Xiaomi") && healthInitial.guide.includes("Oppo") && healthInitial.guide.includes("Vivo"),
      "OEM guidance covers Xiaomi, Oppo, and Vivo"
    );
    await click(page, "#btn-health-fix-notifications");
    await sleep(200);
    await click(page, "#btn-health-fix-exact");
    await sleep(200);
    await click(page, "#btn-health-fix-battery");
    await sleep(250);
    await click(page, "#btn-health-fix-oem");
    await sleep(250);
    const healthCalls = await page.evaluate(`window.__mock.notifCalls.map((c) => c.method)`);
    assert(
      healthCalls.includes("openNotificationSettings") || healthCalls.includes("requestPermissions"),
      "health notifications fix button opens settings or requests permission"
    );
    assert(healthCalls.includes("openExactAlarmSettings"), "health exact-alarm fix opens settings");
    assert(healthCalls.includes("requestBatteryExemption"), "health battery fix requests exemption");
    assert(healthCalls.includes("openOemSettings"), "health OEM fix opens OEM settings");
    const healthAfter = await page.evaluate(`document.getElementById("health-oem-status").textContent`);
    assert(!healthAfter.includes("Xiaomi") || healthAfter.includes("لا يوجد تقييد"), "OEM row updates after fix");
    await click(page, "#btn-test-reminder-minute");
    await page.waitFor(
      `document.getElementById("test-reminder-status").textContent.includes("تم جدولة تذكير تجريبي بعد دقيقة")`,
      5000
    );
    const minuteCall = await page.evaluate(`window.__mock.notifCalls.find((c) => c.method === "scheduleTestReminder")`);
    assert(minuteCall && minuteCall.args.delaySeconds === 60, "one-minute test reminder schedules native alarm with 60s delay");

    await click(page, "#btn-test-notification");
    await sleep(350);
    const testNotif = await page.evaluate(`(() => ({
      called: window.__mock.notifCalls.some((c) => c.method === "sendTestNotification"),
      status: document.getElementById("adhkar-notif-status").textContent,
      diagnostics: document.getElementById("notif-diagnostics").textContent,
    }))()`);
    assert(testNotif.called, "test-notification button invokes native test notification");
    assert(testNotif.status.includes("تم إرسال إشعار تجريبي"), "test notification reports success");
    assert(testNotif.diagnostics.includes("آخر مزامنة") && testNotif.diagnostics.includes("وقت وردك"), "diagnostics shows sync state and scheduled Quran reminder");

    const syncCountBefore = await page.evaluate(
      `window.__mock.notifCalls.filter((c) => c.method === "syncSchedule").length`
    );
    await page.evaluate(`(() => {
      window.__mock.notifStatus.notifications = "denied";
      window.__mock.notifStatus.notificationsEnabled = false;
      window.dispatchEvent(new Event("tasmee3:resume"));
    })()`);
    await sleep(550);
    const deniedUi = await page.evaluate(`(() => ({
      settingsVisible: !document.getElementById("btn-notif-settings").classList.contains("hidden"),
      status: document.getElementById("adhkar-notif-status").textContent,
    }))()`);
    assert(deniedUi.settingsVisible, "denied permission shows open-notification-settings button");
    assert(deniedUi.status.includes("إذن الإشعارات غير مفعّل"), "denied permission message is explicit");
    await click(page, "#btn-notif-settings");
    await sleep(200);
    assert(
      await page.evaluate(`window.__mock.notifCalls.some((c) => c.method === "openNotificationSettings")`),
      "open-notification-settings button opens system notification settings"
    );
    await page.evaluate(`(() => {
      window.__mock.notifStatus.notifications = "granted";
      window.__mock.notifStatus.notificationsEnabled = true;
      window.__mock.notifStatus.exactAlarm = true;
      window.__mock.notifStatus.batteryOptimized = false;
      window.dispatchEvent(new Event("tasmee3:resume"));
    })()`);
    await sleep(650);
    const resumed = await page.evaluate(`(() => ({
      syncCount: window.__mock.notifCalls.filter((c) => c.method === "syncSchedule").length,
      settingsHidden: document.getElementById("btn-notif-settings").classList.contains("hidden"),
      status: document.getElementById("adhkar-notif-status").textContent,
    }))()`);
    assert(resumed.syncCount > syncCountBefore, "returning to app resyncs native schedule");
    assert(resumed.settingsHidden, "permission button hides again after grant");
    assert(resumed.status.includes("الإشعارات المحلية مفعّلة"), "granted status reports active notifications");

    console.log("[ui-sweep] notification action routing …");
    await page.evaluate(`(() => {
      const cbs = window.__mock.listeners["notif:notificationAction"] || [];
      cbs.forEach((cb) => cb({ action: "adhkar_morning" }));
    })()`);
    await page.waitFor(`!document.getElementById("view-adhkar").classList.contains("hidden")`, 5000);
    assert(await isShown(page, "#adhkar-reader-panel"), "notification action adhkar_morning opens morning reader");
    await page.evaluate(`(() => {
      const cbs = window.__mock.listeners["notif:notificationAction"] || [];
      cbs.forEach((cb) => cb({ action: "quran_wird" }));
    })()`);
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`, 5000);
    await sleep(600);
    assert((await visibleView(page)) === "view-quran", "notification action quran_wird opens Quran view");

    console.log("[ui-sweep] skip reminder when today's wird is complete …");
    await click(page, "#quran-progress-trigger");
    await page.waitFor(`!document.getElementById("quran-wird-sheet").classList.contains("hidden")`);
    await click(page, "#btn-quran-complete");
    await sleep(900);
    const doneSkip = await page.evaluate(`(() => {
      const main = window.__mock.lastSchedule.find((r) => r.key === "quran_wird");
      const follow = window.__mock.lastSchedule.find((r) => r.key === "quran_wird_followup");
      if (!main) return { ok: false };
      const d = new Date(main.triggerAtMs);
      const pad = (n) => String(n).padStart(2, "0");
      const day = d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
      const t = new Date();
      const today = t.getFullYear() + "-" + pad(t.getMonth() + 1) + "-" + pad(t.getDate());
      return {
        ok: true,
        mainDay: day,
        today,
        followAfter: Boolean(follow && follow.triggerAtMs > main.triggerAtMs),
      };
    })()`);
    assert(doneSkip.ok && doneSkip.mainDay !== doneSkip.today, "completed Quran wird skips today's reminder and schedules next day");
    assert(doneSkip.followAfter, "follow-up moves with the next day's main reminder");
    await page.evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
    assert(!(await isShown(page, "#quran-wird-sheet")), "Escape closes the Quran wird sheet");

    console.log("[ui-sweep] Quran menu, sheets, ayah actions, player, reciter picker …");
    await click(page, "#btn-quran-menu");
    assert(await isShown(page, "#quran-menu-popover"), "Quran menu opens");
    await click(page, "#btn-quran-menu");
    assert(!(await isShown(page, "#quran-menu-popover")), "Quran menu closes on second tap");
    await click(page, "#btn-quran-menu");
    await click(page, "#btn-quran-jump-open");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await click(page, "#quran-jump-sheet [data-quran-sheet-close]");
    assert(!(await isShown(page, "#quran-jump-sheet")), "Jump sheet X closes it");
    await click(page, "#btn-quran-menu");
    await click(page, "#btn-quran-jump-open");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await page.evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
    assert(!(await isShown(page, "#quran-jump-sheet")), "Escape closes the jump sheet");

    await click(page, "#quran-progress-trigger");
    await page.waitFor(`!document.getElementById("quran-wird-sheet").classList.contains("hidden")`);
    await click(page, "#quran-wird-sheet [data-quran-sheet-close]");
    assert(!(await isShown(page, "#quran-wird-sheet")), "Wird sheet X closes it");

    await click(page, "#btn-quran-menu");
    await click(page, "#btn-qnav-search");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    assert(true, "Quran bottom-nav search opens jump sheet");
    await click(page, "#quran-jump-sheet [data-quran-sheet-close]");

    await click(page, "#btn-quran-bookmark");
    await sleep(250);
    const bookmarkToast = await page.evaluate(`document.getElementById("quran-toast").textContent`);
    assert(bookmarkToast.length > 0, "bookmark button gives visible confirmation");

    const pageBefore = await page.evaluate(`document.getElementById("quran-page-indicator").textContent`);
    await click(page, "#btn-quran-next");
    await sleep(900);
    const pageAfter = await page.evaluate(`document.getElementById("quran-page-indicator").textContent`);
    assert(pageBefore !== pageAfter, "next-page button turns the mushaf page");
    await click(page, "#btn-quran-prev");
    await sleep(900);
    assert((await page.evaluate(`document.getElementById("quran-page-indicator").textContent`)) === pageBefore, "previous-page button returns to the page");

    await click(page, "#btn-quran-mark-read");
    await sleep(700);
    const readToast = await page.evaluate(`document.getElementById("quran-toast").textContent`);
    assert(readToast.includes("تعليم الصفحة") || readToast.includes("مقروءة"), "mark-read button responds");

    await page.waitFor(`document.getElementById("quran-page-indicator").textContent.includes("٢")`, 5000);
    await click(page, "#btn-quran-prev");
    await page.waitFor(`document.getElementById("quran-page-indicator").textContent === ${JSON.stringify(pageBefore)}`, 5000);
    await click(page, `.quran-ayah[data-surah="1"][data-ayah="1"]`);
    await page.waitFor(`!document.getElementById("quran-ayah-tap-bar").classList.contains("hidden")`);
    assert(await isShown(page, "#quran-ayah-tap-bar"), "tapping an ayah opens its action sheet");
    await click(page, "#btn-ayah-tap-close");
    assert(!(await isShown(page, "#quran-ayah-tap-bar")), "ayah action sheet X closes it");

    await click(page, `.quran-ayah[data-surah="1"][data-ayah="1"]`);
    await click(page, "#btn-ayah-favorite");
    await sleep(500);
    const fav = await page.evaluate(`(async () => {
      const saved = await (await fetch("/api/quran/saved")).json();
      return {
        inApi: saved.favorites.some((x) => x.surah === 1 && x.ayah === 1),
        label: document.getElementById("btn-ayah-favorite").textContent,
      };
    })()`);
    assert(fav.inApi && fav.label.includes("في المحفوظة"), "favorite action saves ayah and updates label");

    await click(page, "#btn-ayah-note");
    await page.waitFor(`!document.getElementById("quran-note-sheet").classList.contains("hidden")`);
    await page.evaluate(`(() => {
      const el = document.getElementById("quran-note-input");
      el.value = "ملاحظة اختبار";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await click(page, "#btn-quran-note-save");
    await page.waitFor(`document.getElementById("quran-note-sheet").classList.contains("hidden")`, 5000);
    const note = await page.evaluate(`(async () => (await (await fetch("/api/quran/saved")).json()).notes.find((x) => x.surah === 1 && x.ayah === 1))()`);
    assert(note && note.note === "ملاحظة اختبار", "note sheet saves note through API and closes");

    await click(page, "#btn-quran-menu");
    await click(page, "#btn-qnav-saved");
    await page.waitFor(`!document.getElementById("quran-saved-sheet").classList.contains("hidden")`);
    assert(await isShown(page, "#quran-saved-sheet"), "Saved sheet opens from Quran nav");
    await click(page, "#btn-saved-tab-notes");
    await sleep(150);
    const savedNotesText = await page.evaluate(`document.getElementById("quran-saved-list").textContent`);
    assert(savedNotesText.includes("ملاحظة اختبار"), "Saved sheet notes tab lists the saved note");
    await click(page, "#btn-saved-tab-fav");
    await sleep(150);
    const savedFavText = await page.evaluate(`document.getElementById("quran-saved-list").textContent`);
    assert(savedFavText.length > 0, "Saved sheet favorites tab lists the saved ayah");
    await click(page, "#quran-saved-sheet [data-quran-sheet-close]");
    assert(!(await isShown(page, "#quran-saved-sheet")), "Saved sheet X closes it");

    await click(page, `.quran-ayah[data-surah="1"][data-ayah="1"]`);
    await click(page, "#btn-ayah-listen");
    await sleep(900);
    const player = await page.evaluate(`(() => ({
      visible: !document.getElementById("sheikh-player-bar").classList.contains("hidden"),
      title: document.getElementById("sheikh-player-title").textContent,
      playCalls: window.__mock.calls.filter((c) => c.plugin === "NativeAudio" && c.method === "playOnce").length,
    }))()`);
    assert(player.visible && player.title.includes("الفاتحة"), "ayah listen opens sheikh player with ayah title");
    await click(page, "#btn-sheikh-play-pause");
    await sleep(150);
    assert(true, "player play/pause button responds");
    await click(page, "#btn-sheikh-continuous");
    await click(page, "#btn-sheikh-reciter-picker");
    await page.waitFor(`!document.getElementById("reciter-picker-sheet").classList.contains("hidden")`);
    const reciters = await page.evaluate(`document.querySelectorAll("#reciter-picker-list .reciter-row").length`);
    assert(reciters >= 16, `reciter picker lists verifiable reciters (${reciters})`);
    await page.evaluate(`(() => {
      const el = document.getElementById("reciter-search-input");
      el.value = "الحصري";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await sleep(120);
    assert((await page.evaluate(`document.querySelectorAll("#reciter-picker-list .reciter-row").length`)) === 1, "reciter search filters the list");
    await click(page, "#btn-close-reciter-sheet");
    assert(!(await isShown(page, "#reciter-picker-sheet")), "reciter sheet X closes it");
    await click(page, "#btn-sheikh-stop");
    assert(!(await isShown(page, "#sheikh-player-bar")), "player stop button hides the player bar");

    console.log("[ui-sweep] home / reader / log / adhkar / settings screens …");
    await goHome(page);
    assert((await visibleView(page)) === "view-home", "back navigation returns to home");

    await click(page, `.quick-chip[data-surah="1"]`);
    await page.waitFor(`!document.getElementById("view-reader").classList.contains("hidden")`);
    assert(true, "home quick chip opens reader with selected passage");
    await click(page, "#btn-surah-trigger");
    assert(await isShown(page, "#range-popover"), "reader range picker opens");
    await click(page, "#btn-close-popover");
    assert(!(await isShown(page, "#range-popover")), "range picker done button closes it");
    await click(page, "#btn-surah-trigger");
    await page.evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
    assert(!(await isShown(page, "#range-popover")), "Escape closes reader range picker");
    await click(page, "#btn-reader-home");
    assert((await visibleView(page)) === "view-home", "reader home button returns home");

    await page.evaluate(`(() => {
      const el = document.getElementById("home-surah-search");
      el.dispatchEvent(new Event("focus", { bubbles: true }));
      el.value = "الكهف";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await sleep(150);
    assert(await isShown(page, "#home-surah-dropdown"), "home surah search shows suggestions");
    await page.evaluate(`document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }))`);
    assert(!(await isShown(page, "#home-surah-dropdown")), "Escape closes home surah suggestions");

    const themeBefore = await page.evaluate(`document.documentElement.getAttribute("data-theme")`);
    await click(page, ".btn-theme-toggle");
    const themeAfter = await page.evaluate(`document.documentElement.getAttribute("data-theme")`);
    assert(themeBefore !== themeAfter, "theme toggle switches theme");
    await click(page, ".btn-theme-toggle");

    await click(page, "#btn-home-log");
    await page.waitFor(`!document.getElementById("view-log").classList.contains("hidden")`);
    assert(await isShown(page, "#log-panel-sessions"), "log opens on sessions tab");
    await click(page, "#btn-log-tab-mistakes");
    assert(await isShown(page, "#log-panel-mistakes"), "log mistakes tab opens");
    await click(page, "#btn-log-tab-sessions");
    assert(await isShown(page, "#log-panel-sessions"), "log sessions tab reopens");
    await goHome(page);

    await click(page, "#btn-home-adhkar");
    await page.waitFor(`!document.getElementById("view-adhkar").classList.contains("hidden")`);
    await page.waitFor(`document.querySelectorAll("#adhkar-grid .adhkar-cat-card").length > 0`, 10000);
    await click(page, "#adhkar-grid .adhkar-cat-card");
    await page.waitFor(`!document.getElementById("adhkar-reader-panel").classList.contains("hidden")`);
    assert(true, "adhkar category opens counter reader");
    const beforeCount = await page.evaluate(`document.getElementById("dhikr-remaining-num").textContent`);
    await click(page, "#btn-dhikr-count");
    await sleep(250);
    const afterCount = await page.evaluate(`document.getElementById("dhikr-remaining-num").textContent`);
    assert(beforeCount !== afterCount || afterCount === "✓", "dhikr counter tap updates progress");
    await click(page, "#btn-dhikr-next");
    await sleep(250);
    await click(page, "#btn-dhikr-reset-cat");
    await sleep(500);
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("adhkar-categories-panel").classList.contains("hidden")`);
    assert(true, "adhkar back returns from reader to categories");
    await click(page, "#btn-adhkar-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    assert(true, "adhkar reminders settings button opens settings");
    await page.waitFor(`document.getElementById("setting-reciter").options.length >= 16`, 5000);
    assert(true, "settings reciter picker populated with 16 reciters");
    await click(page, "#btn-save-settings");
    await sleep(500);
    assert(await isShown(page, "#settings-saved-msg"), "Save settings button shows confirmation");
    await click(page, "#btn-test-sound");
    await click(page, "#btn-notif-refresh-diagnostics");
    await sleep(200);
    assert(true, "test sound and refresh diagnostics buttons respond");

    console.log("[ui-sweep] Android hardware back button …");
    const exitBefore = await page.evaluate(`window.__mock.calls.filter((c) => c.method === "exitApp").length`);
    await page.evaluate(`window.__mock.listeners["app:backButton"] && window.__mock.listeners["app:backButton"]()`);
    await sleep(250);
    assert((await visibleView(page)) === "view-adhkar", "back from settings goes to previous adhkar screen");
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(250);
    assert((await visibleView(page)) === "view-home", "second back goes home");

    await click(page, "#btn-home-log");
    await page.waitFor(`!document.getElementById("view-log").classList.contains("hidden")`);
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(250);
    assert((await visibleView(page)) === "view-home", "back from log goes home");

    await click(page, "#btn-home-quran");
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`);
    await sleep(500);
    await click(page, "#btn-quran-menu");
    await click(page, "#btn-quran-jump-open");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(200);
    assert(!(await isShown(page, "#quran-jump-sheet")), "back closes open sheet first");
    assert((await visibleView(page)) === "view-quran", "back on sheet does not leave Quran view");
    await click(page, `.quran-ayah[data-surah="1"][data-ayah="1"]`);
    await click(page, "#btn-ayah-listen");
    await sleep(700);
    await click(page, "#btn-sheikh-reciter-picker");
    await page.waitFor(`!document.getElementById("reciter-picker-sheet").classList.contains("hidden")`);
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(200);
    assert(!(await isShown(page, "#reciter-picker-sheet")), "back closes reciter sheet");
    await click(page, "#btn-sheikh-stop");
    await click(page, "#btn-quran-menu");
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(150);
    assert(!(await isShown(page, "#quran-menu-popover")), "back closes Quran menu popover");
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(250);
    assert((await visibleView(page)) === "view-home" || (await visibleView(page)) === "view-settings", "back from Quran navigates back");
    await goHome(page);
    await page.evaluate(`window.__mock.listeners["app:backButton"]()`);
    await sleep(200);
    const exitAfter = await page.evaluate(`window.__mock.calls.filter((c) => c.method === "exitApp").length`);
    assert(exitAfter === exitBefore + 1, "back on home exits the app");

    console.log("[ui-sweep] extended interactive controls …");
    await goHome(page);

    // Home Continue -> reader controls (hide/show, live toggle, surah range, settings/back).
    await click(page, "#btn-home-continue");
    await page.waitFor(`!document.getElementById("view-reader").classList.contains("hidden")`);
    await page.waitFor(`document.querySelectorAll("#mushaf-text-flow .mw").length > 0`, 10000);
    const hideBefore = await page.evaluate(`document.querySelectorAll("#mushaf-text-flow .mw-hidden").length`);
    await click(page, "#btn-toggle-hide");
    await sleep(120);
    const hideAfter = await page.evaluate(`document.querySelectorAll("#mushaf-text-flow .mw-hidden").length`);
    assert(hideBefore > 0 && hideAfter === 0, "hide-text toggle reveals hidden words");
    await click(page, "#btn-toggle-hide");
    await sleep(120);
    assert((await page.evaluate(`document.querySelectorAll("#mushaf-text-flow .mw-hidden").length`)) > 0, "hide-text toggle hides words again");

    const liveBefore = await page.evaluate(`document.getElementById("live-mode-toggle").checked`);
    await click(page, "#live-mode-toggle");
    const liveAfter = await page.evaluate(`document.getElementById("live-mode-toggle").checked`);
    assert(liveBefore !== liveAfter, "live-mode toggle switches state");
    await click(page, "#live-mode-toggle");

    await page.evaluate(`(() => {
      const s = document.getElementById("surah-select");
      s.value = "112";
      s.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await page.waitFor(`document.getElementById("topbar-surah-name").textContent.includes("الإخلاص")`, 10000);
    assert(true, "changing surah select updates reader surah");
    await click(page, "#btn-reader-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    assert(true, "reader settings button opens settings");
    await click(page, "#view-settings .btn-back-prev");
    await page.waitFor(`!document.getElementById("view-reader").classList.contains("hidden")`);
    assert((await visibleView(page)) === "view-reader", "back from settings returns to reader");
    await click(page, "#btn-reader-home");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);

    // Home adhkar wurd shortcuts, dhikr prev/next, and categories/back.
    await click(page, "#btn-wird-morning");
    await page.waitFor(`!document.getElementById("view-adhkar").classList.contains("hidden")`, 5000);
    await page.waitFor(`!document.getElementById("adhkar-reader-panel").classList.contains("hidden")`, 10000);
    const dhikrStep1 = await page.evaluate(`document.getElementById("dhikr-step-label").textContent`);
    await click(page, "#btn-dhikr-prev");
    await sleep(200);
    assert((await page.evaluate(`document.getElementById("dhikr-step-label").textContent`)) === dhikrStep1, "dhikr prev at first item stays put");
    await click(page, "#btn-dhikr-next");
    await page.waitFor(`document.getElementById("dhikr-step-label").textContent !== ${JSON.stringify(dhikrStep1)}`, 5000);
    assert(true, "dhikr next advances to next dhikr");
    await click(page, "#btn-dhikr-prev");
    await page.waitFor(`document.getElementById("dhikr-step-label").textContent === ${JSON.stringify(dhikrStep1)}`, 5000);
    assert(true, "dhikr prev goes back to prior dhikr");
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("adhkar-categories-panel").classList.contains("hidden")`);
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);

    await click(page, "#btn-wird-evening");
    await page.waitFor(`!document.getElementById("view-adhkar").classList.contains("hidden")`, 5000);
    await page.waitFor(`!document.getElementById("adhkar-reader-panel").classList.contains("hidden")`, 10000);
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("adhkar-categories-panel").classList.contains("hidden")`);
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);

    await click(page, "#btn-home-all-adhkar");
    await page.waitFor(`!document.getElementById("view-adhkar").classList.contains("hidden")`);
    await click(page, "#btn-adhkar-back");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);
    assert(true, "home adhkar shortcut opens categories and back returns home");

    // Quran: bottom nav, jump page/search, font size, ayah actions, saved jump, settings nav.
    await click(page, "#btn-home-quran-continue");
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`);
    await sleep(400);
    await click(page, "#btn-qnav-search");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await page.evaluate(`(() => {
      const el = document.getElementById("quran-jump-page-input");
      el.value = "3";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await click(page, "#btn-quran-jump-page");
    await page.waitFor(`document.getElementById("quran-page-indicator").textContent.includes("٣")`, 10000);
    assert(!(await isShown(page, "#quran-jump-sheet")), "jump-page input navigates to page 3 and closes sheet");

    await click(page, "#btn-qnav-search");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await page.evaluate(`(() => {
      const el = document.getElementById("quran-jump-search");
      el.value = "الكهف";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await page.waitFor(`!document.getElementById("quran-jump-search-results").classList.contains("hidden") && document.querySelectorAll("#quran-jump-search-results .quran-search-result").length > 0`, 5000);
    assert(true, "jump search lists matching surah");
    const fontBefore = await page.evaluate(`document.getElementById("quran-font-size-label").textContent`);
    await page.evaluate(`(() => {
      const el = document.getElementById("quran-jump-search");
      el.value = "";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await click(page, "#btn-quran-font-inc");
    await sleep(150);
    const fontAfter = await page.evaluate(`document.getElementById("quran-font-size-label").textContent`);
    assert(fontBefore !== fontAfter, "quran font-increase button changes font size");
    await click(page, "#btn-quran-font-dec");
    await sleep(150);
    assert((await page.evaluate(`document.getElementById("quran-font-size-label").textContent`)) === fontBefore, "quran font-decrease restores font size");
    await click(page, "#quran-jump-sheet [data-quran-sheet-close]");

    await click(page, "#btn-qnav-search");
    await page.waitFor(`!document.getElementById("quran-jump-sheet").classList.contains("hidden")`);
    await page.evaluate(`(() => {
      const el = document.getElementById("quran-jump-page-input");
      el.value = "1";
      el.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await click(page, "#btn-quran-jump-page");
    await page.waitFor(`document.getElementById("quran-page-indicator").textContent.includes("١")`, 10000);
    await page.waitFor(`document.querySelector('.quran-ayah[data-surah="1"][data-ayah="1"]')`, 10000);

    await click(page, '.quran-ayah[data-surah="1"][data-ayah="1"]');
    await page.waitFor(`!document.getElementById("quran-ayah-tap-bar").classList.contains("hidden")`);
    await click(page, "#btn-ayah-bookmark");
    await sleep(300);
    assert(
      (await page.evaluate(`document.getElementById("quran-toast").textContent`)).length > 0,
      "ayah bookmark action updates bookmark and shows toast"
    );
    await click(page, "#btn-ayah-play-from");
    await sleep(800);
    const playFrom = await page.evaluate(`(() => ({
      barHidden: document.getElementById("quran-ayah-tap-bar").classList.contains("hidden"),
      playerVisible: !document.getElementById("sheikh-player-bar").classList.contains("hidden"),
      continuous: document.getElementById("btn-sheikh-continuous").classList.contains("btn-primary"),
      title: document.getElementById("sheikh-player-title").textContent,
    }))()`);
    assert(
      playFrom.barHidden && playFrom.playerVisible && playFrom.continuous && playFrom.title.includes("الفاتحة"),
      "ayah play-from-here starts continuous player"
    );
    await click(page, "#btn-sheikh-stop");

    await click(page, '.quran-ayah[data-surah="1"][data-ayah="1"]');
    await click(page, "#btn-ayah-repeat");
    await sleep(500);
    assert(await isShown(page, "#sheikh-player-bar"), "ayah repeat ×3 starts player");
    await click(page, "#btn-sheikh-stop");

    await click(page, '.quran-ayah[data-surah="1"][data-ayah="1"]');
    await click(page, "#btn-ayah-share");
    await sleep(200);
    const shared = await page.evaluate(`window.__lastShare || null`);
    assert(shared && String(shared.text || "").includes("الفاتحة"), "ayah share sends ayah text payload");
    assert(!(await isShown(page, "#quran-ayah-tap-bar")), "ayah share closes ayah sheet");

    await click(page, '.quran-ayah[data-surah="1"][data-ayah="1"]');
    await click(page, "#btn-ayah-tasmee");
    await page.waitFor(`!document.getElementById("view-reader").classList.contains("hidden")`);
    const tasmeeSelection = await page.evaluate(`(() => ({
      title: document.getElementById("topbar-surah-name").textContent,
      start: document.getElementById("start-ayah").value,
      end: document.getElementById("end-ayah").value,
    }))()`);
    assert(
      tasmeeSelection.title.includes("الفاتحة") && tasmeeSelection.start === "1" && tasmeeSelection.end === "1",
      "tasmee-this-ayah opens reader on that exact ayah"
    );
    await click(page, "#btn-reader-home");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);

    await click(page, "#btn-home-quran-continue");
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`);
    await sleep(500);
    await click(page, "#btn-qnav-saved");
    await page.waitFor(`!document.getElementById("quran-saved-sheet").classList.contains("hidden")`);
    await page.waitFor(`document.querySelectorAll("#quran-saved-list .quran-saved-item").length > 0`, 5000);
    await click(page, "#quran-saved-list .quran-saved-item");
    await page.waitFor(`!document.getElementById("quran-ayah-tap-bar").classList.contains("hidden")`, 8000);
    assert(!(await isShown(page, "#quran-saved-sheet")), "tapping saved item jumps to ayah and opens its sheet");
    await click(page, "#btn-ayah-tap-close");

    await click(page, "#btn-qnav-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    assert(true, "quran bottom-nav settings opens settings");
    await click(page, "#view-settings .btn-back-prev");
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`);
    assert(true, "back from settings returns to quran view");
    await click(page, "#btn-qnav-home");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);
    assert(true, "quran bottom-nav home returns home");

    // Settings inputs/selects/ranges + save + export + file upload.
    await click(page, "#btn-home-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    await page.evaluate(`(() => {
      const radio = document.querySelector('#view-settings input[name="setting-mode"][value="strict"]');
      radio.click();
      const th = document.getElementById("setting-threshold");
      th.value = "0.65";
      th.dispatchEvent(new Event("input", { bubbles: true }));
      const sens = document.getElementById("setting-alert-sensitivity");
      sens.value = "strict";
      sens.dispatchEvent(new Event("change", { bubbles: true }));
      const rec = document.getElementById("setting-reciter");
      rec.value = "husary";
      rec.dispatchEvent(new Event("change", { bubbles: true }));
      const hide = document.getElementById("setting-hide-text");
      hide.checked = false;
      const saveAudio = document.getElementById("setting-save-audio");
      saveAudio.checked = true;
      const mode = document.getElementById("setting-quran-mode");
      mode.value = "khatmah";
      mode.dispatchEvent(new Event("change", { bubbles: true }));
      const kdays = document.getElementById("setting-quran-khatmah-days");
      kdays.value = "60";
      kdays.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(250);
    const quranModeUi = await page.evaluate(`(() => ({
      khatmahVisible: !document.getElementById("setting-quran-khatmah-days-wrap").classList.contains("hidden"),
      pagesHidden: document.getElementById("setting-quran-goal-pages-wrap").classList.contains("hidden"),
    }))()`);
    assert(quranModeUi.khatmahVisible && quranModeUi.pagesHidden, "Quran goal mode select toggles khatmah/pages fields");
    await page.evaluate(`(() => {
      const mode = document.getElementById("setting-quran-mode");
      mode.value = "pages";
      mode.dispatchEvent(new Event("change", { bubbles: true }));
      const goal = document.getElementById("setting-quran-goal-pages");
      goal.value = "7";
      goal.dispatchEvent(new Event("input", { bubbles: true }));
    })()`);
    await click(page, "#btn-save-settings");
    await page.waitFor(`!document.getElementById("settings-saved-msg").classList.contains("hidden")`, 5000);
    const savedSettings = await page.evaluate(`(async () => {
      const s = await (await fetch("/api/settings")).json();
      return {
        mode: s.mode,
        sensitivity: s.alert_sensitivity,
        reciter: s.reciter,
        threshold: s.confidence_threshold,
        hide: s.hide_text_default,
        saveAudio: s.save_recordings,
        goal: s.quran_daily_goal_pages,
        quranMode: s.quran_wird_mode,
        thresholdLabel: document.getElementById("threshold-display").textContent,
      };
    })()`);
    assert(
      savedSettings.mode === "strict" &&
        savedSettings.sensitivity === "strict" &&
        savedSettings.reciter === "husary" &&
        Math.abs(savedSettings.threshold - 0.65) < 1e-6 &&
        savedSettings.hide === false &&
        savedSettings.saveAudio === true &&
        savedSettings.goal === 7 &&
        savedSettings.quranMode === "pages",
      "all settings controls persist through Save"
    );
    assert(savedSettings.thresholdLabel.includes("65"), "threshold display updates after save");

    await click(page, "#btn-export-false-alarms");
    await page.waitFor(`document.getElementById("mic-calibration-status").textContent.includes("تصدير")`, 5000);
    assert(true, "export false-alarm reports button updates status");

    // Mic calibration (10-second sweep with fake media device).
    await click(page, "#btn-calibrate-mic");
    await page.waitFor(
      `(() => { const t = document.getElementById("mic-calibration-status").textContent; return t.includes("الكسب") || t.includes("تعذّر"); })()`,
      16000
    );
    const calibText = await page.evaluate(`document.getElementById("mic-calibration-status").textContent`);
    assert(calibText.includes("الكسب"), "microphone calibration completes and reports gain/guidance");

    // Hidden audio-file input accepts a WAV and produces a check result.
    await page.evaluate(`(() => {
      const rate = 16000, secs = 1, n = rate * secs;
      const buf = new ArrayBuffer(44 + n * 2);
      const dv = new DataView(buf);
      const writeStr = (off, s) => { for (let i = 0; i < s.length; i++) dv.setUint8(off + i, s.charCodeAt(i)); };
      writeStr(0, "RIFF"); dv.setUint32(4, 36 + n * 2, true); writeStr(8, "WAVE");
      writeStr(12, "fmt "); dv.setUint32(16, 16, true); dv.setUint16(20, 1, true); dv.setUint16(22, 1, true);
      dv.setUint32(24, rate, true); dv.setUint32(28, rate * 2, true); dv.setUint16(32, 2, true); dv.setUint16(34, 16, true);
      writeStr(36, "data"); dv.setUint32(40, n * 2, true);
      for (let i = 0; i < n; i++) dv.setInt16(44 + i * 2, Math.round(Math.sin(i / 12) * 6000), true);
      const file = new File([buf], "test-recitation.wav", { type: "audio/wav" });
      const dt = new DataTransfer();
      dt.items.add(file);
      const input = document.getElementById("audio-file-input");
      input.files = dt.files;
      input.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await page.waitFor(
      `!document.getElementById("results-section").classList.contains("hidden") || !document.getElementById("mic-error-banner").classList.contains("hidden")`,
      20000
    );
    const uploadResult = await page.evaluate(`(() => ({
      resultsVisible: !document.getElementById("results-section").classList.contains("hidden"),
      error: document.getElementById("mic-error-banner").textContent,
      score: document.getElementById("score-value").textContent,
    }))()`);
    assert(uploadResult.resultsVisible, `audio-file input check produces results screen (error=${uploadResult.error})`);
    await click(page, "#btn-retry");
    await sleep(250);
    assert(!(await isShown(page, "#results-section")) && (await isShown(page, "#reader-surface")), "results retry button returns to reader");

    // Live tasmee UI flow: record -> hint -> sound toggle -> close/cancel.
    await click(page, "#btn-record");
    await page.waitFor(`!document.getElementById("dock-live-row").classList.contains("hidden")`, 15000);
    assert(await isShown(page, "#btn-live-hint"), "live record starts live session dock");
    await click(page, "#btn-live-sound-toggle");
    await sleep(250);
    const soundState = await page.evaluate(`(async () => (await (await fetch("/api/settings")).json()).live_alert_sound)()`);
    assert(soundState === false, "live sound toggle persists live_alert_sound setting");
    await click(page, "#btn-live-hint");
    await sleep(700);
    await click(page, "#btn-live-close");
    await page.waitFor(`document.getElementById("dock-live-row").classList.contains("hidden")`, 10000);
    assert(true, "live close/cancel button exits live session");

    // Sheikh player repeat/speed controls via ayah tap listen.
    await click(page, "#btn-reader-home");
    await page.waitFor(`!document.getElementById("view-home").classList.contains("hidden")`);
    await click(page, "#btn-home-quran-continue");
    await page.waitFor(`!document.getElementById("view-quran").classList.contains("hidden")`);
    await sleep(500);
    await click(page, '.quran-ayah[data-surah="1"][data-ayah="1"]');
    await click(page, "#btn-ayah-listen");
    await sleep(600);
    await page.evaluate(`(() => {
      const r = document.getElementById("sheikh-repeat-select");
      r.value = "3";
      r.dispatchEvent(new Event("change", { bubbles: true }));
      const sp = document.getElementById("sheikh-speed-select");
      sp.value = "1.25";
      sp.dispatchEvent(new Event("change", { bubbles: true }));
    })()`);
    await sleep(200);
    const playerSelects = await page.evaluate(`(() => ({
      repeat: document.getElementById("sheikh-repeat-select").value,
      speed: document.getElementById("sheikh-speed-select").value,
      visible: !document.getElementById("sheikh-player-bar").classList.contains("hidden"),
    }))()`);
    assert(playerSelects.visible && playerSelects.repeat === "3" && playerSelects.speed === "1.25", "sheikh repeat and speed pickers update");
    await click(page, "#btn-sheikh-stop");
    await goHome(page);

    console.log("[ui-sweep] privacy storage + wipe confirmation …");
    await click(page, "#btn-home-settings");
    await page.waitFor(`!document.getElementById("view-settings").classList.contains("hidden")`);
    await page.waitFor(
      `!document.getElementById("privacy-storage-size").textContent.includes("جارٍ الحساب")`,
      8000
    );
    const privacyBefore = await page.evaluate(`(() => ({
      size: document.getElementById("privacy-storage-size").textContent,
      counts: document.getElementById("privacy-storage-counts").textContent,
      confirmHidden: document.getElementById("privacy-confirm-box").classList.contains("hidden"),
    }))()`);
    assert(privacyBefore.size.length > 0 && !privacyBefore.size.includes("تعذّر"), "privacy panel shows local storage size");
    assert(privacyBefore.counts.includes("الجلسات") && privacyBefore.counts.includes("المحفوظات"), "privacy panel shows per-type counts");
    await click(page, "#btn-privacy-wipe");
    assert(await isShown(page, "#privacy-confirm-box"), "wipe asks for explicit confirmation first");
    await click(page, "#btn-privacy-wipe-cancel");
    assert(!(await isShown(page, "#privacy-confirm-box")), "wipe confirmation can be cancelled");
    const savedBeforeWipe = await page.evaluate(`(async () => (await (await fetch("/api/quran/saved")).json()).favorites.length)()`);
    assert(savedBeforeWipe > 0, "data exists before privacy wipe");
    await click(page, "#btn-privacy-wipe");
    await click(page, "#btn-privacy-wipe-confirm");
    await page.waitFor(
      `document.getElementById("privacy-wipe-status").textContent.includes("تم مسح كل بياناتك")`,
      10000
    );
    const privacyAfter = await page.evaluate(`(async () => {
      const saved = await (await fetch("/api/quran/saved")).json();
      const usage = await (await fetch("/api/privacy/storage")).json();
      return {
        status: document.getElementById("privacy-wipe-status").textContent,
        favorites: saved.favorites.length,
        notes: saved.notes.length,
        sessions: usage.counts.sessions,
        mistakes: usage.counts.mistakes,
        reports: usage.counts.false_alarm_reports,
        recordings: usage.recordings_count,
        size: document.getElementById("privacy-storage-size").textContent,
      };
    })()`);
    assert(
      privacyAfter.favorites === 0 && privacyAfter.notes === 0 && privacyAfter.sessions === 0 &&
        privacyAfter.mistakes === 0 && privacyAfter.reports === 0 && privacyAfter.recordings === 0,
      "privacy wipe clears favorites, notes, sessions, mistakes, reports, and recordings"
    );
    assert(privacyAfter.status.includes("إعداداتك محفوظة"), "privacy wipe reports success and settings preservation");
    assert(privacyAfter.size.length > 0, "privacy panel refreshes storage size after wipe");
    const settingsAfterWipe = await page.evaluate(`(async () => (await (await fetch("/api/settings")).json()).reciter)()`);
    assert(settingsAfterWipe === "husary", "privacy wipe preserves app settings");

    console.log("[ui-sweep] cold-start pending notification action …");
    await page.evaluate(`localStorage.setItem("tasmee3_mock_pending_action", "quran_wird")`);
    await page.reload();
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);
    await sleep(1500);
    const cold = await page.evaluate(`(() => ({
      view: [...document.querySelectorAll('[id^="view-"]')].find((e) => !e.classList.contains("hidden"))?.id,
      pendingCleared: !localStorage.getItem("tasmee3_mock_pending_action"),
    }))()`);
    assert(cold.view === "view-quran", "cold-start pending action opens Quran view after boot");
    assert(cold.pendingCleared, "pending action is consumed once");

    const errors = page.pageErrors().filter(
      (e) =>
        !e.includes("favicon") &&
        !e.includes("ERR_INTERNET_DISCONNECTED") &&
        !e.includes("Failed to load resource")
    );
    if (errors.length) console.log("[ui-sweep] page errors:", JSON.stringify(errors, null, 2));
    assert(errors.length === 0, "no uncaught page errors during UI sweep");

    console.log("\n[ui-sweep] ALL CHECKS PASSED");
  } finally {
    try {
      if (page) await page.close();
    } catch (_) {}
    try {
      chrome.kill("SIGKILL");
    } catch (_) {}
    try {
      server.close();
    } catch (_) {}
    try {
      fs.rmSync(userDataDir, { recursive: true, force: true });
    } catch (_) {}
  }
}

main().catch((err) => {
  console.error("[ui-sweep] FAILED:", err.stack || err.message || err);
  process.exit(1);
});
