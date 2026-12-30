#!/usr/bin/env node
/**
 * End-to-end smoke test for the generated mobile web bundle in headless Chrome.
 *
 * Covers:
 *   - offline Pyodide + FastAPI boot and UI readiness
 *   - /api/check with the bundled native token stream (mocked TasmeeWhisper)
 *   - MP3 -> WAV conversion path in /api/check
 *   - SQLite persistence into IndexedDB across reload
 *   - /api/listen network fetch, IndexedDB cache, and offline 503 message
 *   - live mode start / chunk / hint / skip / mode / finish
 *   - mocked native bridge: status bar, network toast, Android back button,
 *     NativeAudio background playback + complete/pause cleanup
 *
 * Usage: node scripts/smoke-test.mjs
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
const fixtureWav = path.join(__dirname, "fixtures", "fatiha_proper.wav");
const fixtureTokens = path.join(__dirname, "fixtures", "fatiha_tokens.json");

const AUDIO_ERROR_DETAIL =
  "تعذر تشغيل التلاوة الصحيحة: يتطلب الاستماع للآية اتصالاً بالإنترنت في المرة الأولى فقط (الملفات الصوتية غير مضمّنة في البرنامج).";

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

  async evaluate(expression, { awaitPromise = true, returnByValue = true } = {}) {
    const r = await this.send("Runtime.evaluate", {
      expression,
      awaitPromise,
      returnByValue,
      userGesture: true,
    });
    if (r.exceptionDetails) {
      throw new Error(
        r.exceptionDetails.exception?.description || r.exceptionDetails.text
      );
    }
    return r.result?.value;
  }

  async waitFor(expression, timeoutMs = 120000, interval = 250) {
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
          ev.params.args
            .map((a) => a.value ?? a.description ?? a.type)
            .join(" ")
        );
      }
    }
    return out;
  }
}

async function openPage({ cdpBase, port, url, initScript } = {}) {
  const res = await fetch(`${cdpBase}/json/new?about:blank`, { method: "PUT" });
  if (!res.ok) throw new Error(`new target failed: ${res.status} ${await res.text()}`);
  const target = await res.json();
  const page = new CdpPage(target.webSocketDebuggerUrl);
  page.cdpBase = cdpBase;
  page.port = port;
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
      "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36 Tasmee3SmokeTest",
  });
  if (initScript) await page.addInitScript(initScript);
  await page.navigate(url);
  return page;
}

function assert(condition, message) {
  if (!condition) throw new Error(`ASSERTION FAILED: ${message}`);
  console.log(`  ok - ${message}`);
}

const nativeMockScript = `
(() => {
  const mock = {
    calls: [],
    listeners: {},
    lastFile: null,
    lastAssetId: null,
    assetSeq: 0,
    online: true,
    releaseTag: "v1.1.0",
    releaseAssetSize: 38000000,
  };
  window.__mock = mock;
  const log = (plugin, method, args) => {
    mock.calls.push({ plugin, method, args });
  };
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (url === "https://api.github.com/repos/mobadawyx4/tasmee3-quran/releases/latest") {
      const tag = mock.releaseTag;
      const payload = {
        tag_name: tag,
        html_url: "https://github.com/mobadawyx4/tasmee3-quran/releases/tag/" + tag,
        body: "release notes",
        assets: [
          {
            name: "Tasmee3-Android.apk",
            size: mock.releaseAssetSize,
            browser_download_url:
              "https://github.com/mobadawyx4/tasmee3-quran/releases/download/" + tag + "/Tasmee3-Android.apk",
          },
        ],
      };
      return Promise.resolve(
        new Response(JSON.stringify(payload), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    }
    return realFetch(input, init);
  };
  window.Capacitor = {
    getPlatform: () => "android",
    isNativePlatform: () => true,
    Plugins: {
      Browser: {
        open: async (opts) => {
          log("Browser", "open", opts);
          return {};
        },
      },
      SplashScreen: {
        hide: async () => log("SplashScreen", "hide", []),
        show: async () => log("SplashScreen", "show", []),
      },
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
        getInfo: async () => ({ version: "1.0.1", build: "2", name: "Same3 (سمع)", id: "com.tasmee3.app" }),
        addListener: (event, cb) => {
          mock.listeners["app:" + event] = cb;
          return Promise.resolve({ remove: async () => {} });
        },
        exitApp: async () => log("App", "exitApp", []),
      },
      TasmeeGolden: {
        isReady: async () => ({ ready: true }),
        load: async () => {
          log("TasmeeGolden", "load", {});
          return { ready: true, version: "0.8.1", kernels: "mock" };
        },
        checkPassage: async (opts) => {
          log("TasmeeGolden", "checkPassage", { surah: opts && opts.surah, startAyah: opts && opts.startAyah, endAyah: opts && opts.endAyah });
          return { json: JSON.stringify(window.__mockGoldenCheck || { done: true, finals: [], readable_finals: [], ayahs: [], locator: null }) };
        },
        liveStart: async (opts) => {
          log("TasmeeGolden", "liveStart", opts);
          return { json: JSON.stringify(window.__mockGoldenLiveInit || { done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) };
        },
        liveFeed: async (opts) => {
          log("TasmeeGolden", "liveFeed", { sessionId: opts && opts.sessionId });
          return { json: JSON.stringify(window.__mockGoldenLiveFeed || { done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) };
        },
        liveSkip: async (opts) => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveResync: async (opts) => ({ json: JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: [] }) }),
        liveEnd: async (opts) => {
          log("TasmeeGolden", "liveEnd", opts);
          return { json: JSON.stringify(window.__mockGoldenLiveEnd || { done: true, finals: [], readable_finals: [], ayahs: [], locator: null }) };
        },
        liveCancel: async (opts) => {
          log("TasmeeGolden", "liveCancel", opts);
          return { cancelled: true };
        },
        matcherGrade: async () => ({ json: "null" }),
        locate: async () => ({ json: "null" }),
      },
      Filesystem: {
        writeFile: async (opts) => {
          log("Filesystem", "writeFile", {
            path: opts.path,
            directory: opts.directory,
            dataLen: opts.data ? opts.data.length : 0,
          });
          mock.lastFile = opts.path;
          return { uri: "file:///mock-cache/" + opts.path };
        },
        deleteFile: async (opts) => {
          log("Filesystem", "deleteFile", opts);
        },
      },
      NativeAudio: {
        configure: async (opts) => {
          log("NativeAudio", "configure", opts);
          return {};
        },
        playOnce: async (opts) => {
          mock.assetSeq += 1;
          mock.lastAssetId = "mock-asset-" + mock.assetSeq;
          mock.lastPlayOnce = opts;
          log("NativeAudio", "playOnce", {
            assetPath: opts.assetPath,
            isUrl: opts.isUrl,
            deleteAfterPlay: opts.deleteAfterPlay,
            title: opts.notificationMetadata && opts.notificationMetadata.title,
          });
          return { assetId: mock.lastAssetId };
        },
        pause: async (opts) => log("NativeAudio", "pause", opts),
        resume: async (opts) => log("NativeAudio", "resume", opts),
        stop: async (opts) => log("NativeAudio", "stop", opts),
        unload: async (opts) => log("NativeAudio", "unload", opts),
        getCurrentTime: async (opts) => {
          const playing = mock.calls.filter((c) => c.plugin === "NativeAudio" && c.method === "pause").length;
          return { currentTime: playing ? 0 : 2.5 };
        },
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

async function main() {
  if (!fs.existsSync(path.join(wwwDir, "index.html"))) {
    throw new Error("mobile/www is missing. Run `npm run build:web` first.");
  }
  if (!fs.existsSync(fixtureWav) || !fs.existsSync(fixtureTokens)) {
    throw new Error("Smoke fixtures are missing under scripts/fixtures.");
  }

  const wavB64 = fs.readFileSync(fixtureWav).toString("base64");
  const tokenBlobs = JSON.parse(fs.readFileSync(fixtureTokens, "utf8"));

  const server = createStaticServer(wwwDir);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const webPort = server.address().port;
  const baseUrl = `http://127.0.0.1:${webPort}`;

  const cdpPort = await getFreePort();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "tasmee3-smoke-"));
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
      "--ozone-override-screen-size=800,600",
      "about:blank",
    ],
    { stdio: "ignore" }
  );
  const cdpBase = `http://127.0.0.1:${cdpPort}`;
  let page = null;

  try {
    await waitForHttp(`${cdpBase}/json/version`);
    console.log("[smoke] booting offline bundle in headless Chrome…");
    page = await openPage({ cdpBase, port: cdpPort, url: baseUrl + "/" });
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);

    let state = await page.evaluate(`(() => ({
      ready: Boolean(window.tasmee3Mobile && window.tasmee3Mobile.ready),
      version: window.tasmee3Mobile && window.tasmee3Mobile.version,
      bootError: document.getElementById("tasmee3-boot-error-text")?.textContent || "",
      surahs: document.getElementById("surah-select")?.options.length || 0,
      startAyahs: document.getElementById("start-ayah")?.options.length || 0,
      visibleViews: [...document.querySelectorAll('[id^="view-"]')].filter((e) => !e.classList.contains("hidden")).map((e) => e.id),
      dir: document.documentElement.getAttribute("dir"),
    }))()`);
    console.log("[smoke] boot state:", JSON.stringify(state));
    assert(state.ready, "app boots and reports ready");
    assert(!state.bootError, "no boot error is shown");
    assert(state.surahs === 114, "114 surahs are populated");
    assert(state.startAyahs > 0, "ayah selector is populated");
    assert(state.visibleViews.includes("view-home"), "home view is visible");
    assert(state.dir === "rtl", "document direction is RTL");

    console.log("[smoke] /api/check with mocked native Golden Quran engine…");
    const check = await page.evaluate(`(async () => {
      const wavB64 = ${JSON.stringify(wavB64)};
      const checkCalls = [];
      const fatiha14 = {
        done: true,
        finals: ["بِسمِلَّاهِرَّحمَانِرَّحِيم", "الحَمدُلِلَّاهِرَبِّلعَالَمِين", "الرَّحمَانِرَّحِيم", "مَالِكِيَومِدِّين"],
        readable_finals: ["بسم الله الرحمن الرحيم", "الحمد لله رب العالمين", "الرحمن الرحيم", "مالك يوم الدين"],
        ayahs: [
          { number: 1, complete: true, words: [0,1,2,3].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
          { number: 2, complete: true, words: [0,1,2,3].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
          { number: 3, complete: true, words: [0,1].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
          { number: 4, complete: true, words: [0,1,2].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
        ],
        locator: null,
      };
      window.tasmee3Native.checkPassage = async (pcm, surah, startAyah, endAyah) => {
        checkCalls.push({ pcmLen: pcm.length, surah, startAyah, endAyah });
        return JSON.stringify(fatiha14);
      };
      window.tasmee3Native.matcherGrade = async () => "null";
      window.tasmee3Native.locate = async () => "null";
      const bin = atob(wavB64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
      const form = new FormData();
      form.append("audio", new Blob([bytes], { type: "audio/wav" }), "fatiha.wav");
      form.append("surah", "1");
      form.append("start_ayah", "1");
      form.append("end_ayah", "4");
      form.append("mode", "normal");
      const res = await fetch("/api/check", { method: "POST", body: form });
      const data = await res.json();
      const history = await (await fetch("/api/history")).json();
      return {
        status: res.status,
        checkCalls,
        counts: data.report && data.report.counts,
        score: data.report && data.report.score,
        sessionId: data.session_id,
        rawText: data.transcription && data.transcription.raw_text,
        historyIds: (history.sessions || []).map((s) => s.id),
      };
    })()`);
    console.log("[smoke] check result:", JSON.stringify(check));
    assert(check.status === 200, "/api/check returns 200");
    assert(check.checkCalls.length === 1, "passage was graded natively by Golden plugin");
    assert(check.counts.correct === 13, "all 13 words of Al-Fatiha 1-4 are correct");
    assert(check.score === 100, "score is 100");
    assert(check.historyIds.includes(check.sessionId), "check result is saved to history");

    const listen = await page.evaluate(`(async () => {
      const res = await fetch("/api/listen?surah=1&ayah=1");
      const buf = await res.arrayBuffer();
      const db = await new Promise((resolve) => {
        const req = indexedDB.open("tasmee3_mobile", 1);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      });
      const audioCache = await new Promise((resolve) => {
        if (!db) return resolve(null);
        const tx = db.transaction("audio", "readonly");
        const req = tx.objectStore("audio").get("1:1");
        req.onsuccess = () => {
          const v = req.result;
          resolve(v ? { size: v.size, savedAt: v.savedAt, bytes: v.data ? v.data.byteLength : 0 } : null);
        };
        req.onerror = () => resolve(null);
      });
      const bad = await fetch("/api/listen?surah=999&ayah=1");
      return {
        status: res.status,
        type: res.headers.get("content-type"),
        size: buf.byteLength,
        audioCache,
        badStatus: bad.status,
      };
    })()`);
    console.log("[smoke] listen result:", JSON.stringify(listen));
    assert(listen.status === 200, "/api/listen returns 200 online");
    assert(listen.type === "audio/mpeg", "/api/listen returns audio/mpeg");
    assert(listen.size > 10000, "ayah 1 MP3 was downloaded");
    assert(listen.audioCache && listen.audioCache.size === listen.size, "MP3 cached in IndexedDB");
    assert(listen.badStatus === 400, "invalid surah returns 400");

    console.log("[smoke] offline /api/listen cache hit + exact offline error…");
    await page.send("Network.emulateNetworkConditions", {
      offline: true,
      latency: 0,
      downloadThroughput: 0,
      uploadThroughput: 0,
    });
    const offline = await page.evaluate(`(async () => {
      const cached = await fetch("/api/listen?surah=1&ayah=1");
      const cachedBuf = await cached.arrayBuffer();
      const miss = await fetch("/api/listen?surah=1&ayah=2");
      const missJson = await miss.json();
      return {
        cachedStatus: cached.status,
        cachedSize: cachedBuf.byteLength,
        missStatus: miss.status,
        detail: missJson.detail,
      };
    })()`);
    await page.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 0,
      downloadThroughput: -1,
      uploadThroughput: -1,
    });
    console.log("[smoke] offline result:", JSON.stringify(offline));
    assert(offline.cachedStatus === 200 && offline.cachedSize === listen.size, "cached ayah plays offline");
    assert(offline.missStatus === 503, "uncached ayah returns 503 offline");
    assert(offline.detail === AUDIO_ERROR_DETAIL, "offline audio error message matches exactly");
    await page.send("Network.emulateNetworkConditions", {
      offline: false,
      latency: 0,
      downloadThroughput: -1,
      uploadThroughput: -1,
    });

    console.log("[smoke] /api/check with MP3 upload (client-side decode to 16k WAV)…");
    const mp3Check = await page.evaluate(`(async () => {
      const checkCalls = [];
      window.tasmee3Native.checkPassage = async (pcm) => {
        checkCalls.push(pcm.length);
        return JSON.stringify({
          done: true,
          finals: ["بِسمِلَّاهِرَّحمَانِرَّحِيم"],
          readable_finals: ["بسم الله الرحمن الرحيم"],
          ayahs: [
            { number: 1, complete: true, words: [0,1,2,3].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
          ],
          locator: null,
        });
      };
      const audioRes = await fetch("/api/listen?surah=1&ayah=1");
      const mp3 = await audioRes.blob();
      const form = new FormData();
      form.append("audio", mp3, "001001.mp3");
      form.append("surah", "1");
      form.append("start_ayah", "1");
      form.append("end_ayah", "1");
      const res = await fetch("/api/check", { method: "POST", body: form });
      const data = await res.json();
      return {
        status: res.status,
        detail: data.detail,
        checkCalls,
        counts: data.report && data.report.counts,
        score: data.report && data.report.score,
      };
    })()`);
    console.log("[smoke] mp3 check result:", JSON.stringify(mp3Check));
    assert(mp3Check.status === 200, "MP3 upload is converted and accepted");
    assert(mp3Check.checkCalls.length === 1, "single-ayah MP3 was graded natively by Golden");
    assert(mp3Check.counts.correct === 4 && mp3Check.score === 100, "Ayah 1 recitation scores 100");

    console.log("[smoke] live session endpoints…");
    const live = await page.evaluate(`(async () => {
      const wavB64 = ${JSON.stringify(wavB64)};
      const bin = atob(wavB64);
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
      const wavBlob = new Blob([bytes], { type: "audio/wav" });

      const ayah12Done = [
        { number: 1, complete: true, words: [0,1,2,3].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
        { number: 2, complete: false, words: [
          { index: 0, status: "correct", reason: null, heard: "", excluded: false },
          { index: 1, status: "current", reason: null, heard: "", excluded: false },
          { index: 2, status: "pending", reason: null, heard: "", excluded: false },
          { index: 3, status: "pending", reason: null, heard: "", excluded: false },
        ]},
        { number: 3, complete: false, words: [0,1].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
        { number: 4, complete: false, words: [0,1,2].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
      ];
      window.tasmee3Native.liveStart = async () => JSON.stringify({ done: false, new_finals: [], new_readable_finals: [], ayahs: ayah12Done });
      window.tasmee3Native.liveFeed = async () => JSON.stringify({ done: false, new_finals: ["بِسمِلَّاهِرَّحمَانِرَّحِيم"], new_readable_finals: ["بسم الله الرحمن الرحيم"], ayahs: ayah12Done });
      window.tasmee3Native.liveEnd = async () => JSON.stringify({ done: true, finals: ["بِسمِلَّاهِرَّحمَانِرَّحِيم"], readable_finals: ["بسم الله الرحمن الرحيم"], ayahs: ayah12Done, locator: null });
      window.tasmee3Native.liveCancel = async () => {};

      const startRes = await fetch("/api/live/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ surah: 1, start_ayah: 1, end_ayah: 4, mode: "normal" }),
      });
      const started = await startRes.json();
      const sid = started.live_session_id;

      const modeRes = await fetch("/api/live/" + encodeURIComponent(sid) + "/mode", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "strict" }),
      });
      const modeData = await modeRes.json();

      const form = new FormData();
      form.append("audio", wavBlob, "chunk.wav");
      form.append("overlap_seconds", "0");
      form.append("ends_mid_speech", "false");
      const chunkRes = await fetch("/api/live/" + encodeURIComponent(sid) + "/chunk", {
        method: "POST",
        body: form,
      });
      const chunk = await chunkRes.json();

      const hintRes = await fetch("/api/live/" + encodeURIComponent(sid) + "/hint", { method: "POST" });
      const hint = await hintRes.json();
      const skipRes = await fetch("/api/live/" + encodeURIComponent(sid) + "/skip", { method: "POST" });
      const skip = await skipRes.json();

      const finishRes = await fetch("/api/live/" + encodeURIComponent(sid) + "/finish", { method: "POST" });
      const finished = await finishRes.json();

      const sid2 = (await (await fetch("/api/live/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ surah: 1, start_ayah: 1, end_ayah: 1 }),
      })).json()).live_session_id;
      const cancelRes = await fetch("/api/live/" + encodeURIComponent(sid2), { method: "DELETE" });
      const cancel = await cancelRes.json();

      return {
        startStatus: startRes.status,
        sid,
        modeStatus: modeRes.status,
        mode: modeData.state && modeData.state.mode,
        chunkStatus: chunkRes.status,
        stateKeys: chunk.state ? Object.keys(chunk.state) : null,
        progress: chunk.state && (chunk.state.progress || chunk.state.words_progress || chunk.state.words || null),
        hintStatus: hintRes.status,
        hasHintedWord: Boolean(hint.hinted_word),
        skipStatus: skipRes.status,
        finishStatus: finishRes.status,
        finishScore: finished.report && finished.report.score,
        finishSessionId: finished.session_id,
        cancelStatus: cancelRes.status,
        cancelled: cancel.cancelled,
      };
    })()`);
    console.log("[smoke] live result:", JSON.stringify(live).slice(0, 1200));
    assert(live.startStatus === 200 && Boolean(live.sid), "live session starts");
    assert(live.modeStatus === 200 && live.mode === "strict", "live mode can be changed");
    assert(live.chunkStatus === 200 && live.stateKeys, "live chunk returns state");
    assert(live.hintStatus === 200, "live hint works");
    assert(live.skipStatus === 200, "live skip works");
    assert(live.finishStatus === 200 && typeof live.finishScore === "number", "live finish returns report");
    assert(live.finishSessionId != null, "live finish saves a session");
    assert(live.cancelStatus === 200 && live.cancelled === true, "live cancel works");

    console.log("[smoke] settings persistence across reload (IndexedDB SQLite restore)…");
    const patched = await page.evaluate(`(async () => {
      const res = await fetch("/api/settings", {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "strict", quran_daily_goal_pages: 4 }),
      });
      return { status: res.status, data: await res.json() };
    })()`);
    assert(patched.status === 200 && patched.data.mode === "strict", "settings PATCH succeeds");
    await page.reload();
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);
    const restored = await page.evaluate(`(async () => {
      const settings = await (await fetch("/api/settings")).json();
      const history = await (await fetch("/api/history")).json();
      const ids = (history.sessions || []).map((s) => s.id);
      const db = await new Promise((resolve) => {
        const req = indexedDB.open("tasmee3_mobile", 1);
        req.onsuccess = () => resolve(req.result);
        req.onerror = () => resolve(null);
      });
      const saved = await new Promise((resolve) => {
        if (!db) return resolve(null);
        const tx = db.transaction("kv", "readonly");
        const req = tx.objectStore("kv").get("tasmee3_history_db_v1");
        req.onsuccess = () => resolve(req.result ? req.result.byteLength : 0);
        req.onerror = () => resolve(0);
      });
      return { mode: settings.mode, goal: settings.quran_daily_goal_pages, ids, dbBytes: saved };
    })()`);
    console.log("[smoke] restored:", JSON.stringify(restored));
    assert(restored.mode === "strict", "settings survive reload via SQLite restore");
    assert(restored.goal === 4, "quran daily goal survives reload");
    assert(restored.ids.includes(check.sessionId), "history session survives reload");
    assert(restored.dbBytes > 0, "SQLite database is persisted in IndexedDB");

    console.log("[smoke] native shell mocks (status bar, network, back, NativeAudio)…");
    await page.addInitScript(nativeMockScript);
    await page.reload();
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);
    await sleep(1600);

    const native = await page.evaluate(`(async () => {
      const calls = window.__mock.calls;
      const by = (plugin, method) => calls.filter((c) => c.plugin === plugin && c.method === method);
      const initial = {
        splashHide: by("SplashScreen", "hide").length,
        statusStyle: by("StatusBar", "setStyle").map((c) => c.args && c.args.style),
        audioConfigure: by("NativeAudio", "configure").length,
        goldenLoad: by("TasmeeGolden", "load").length,
      };

      const el = document.getElementById("ayah-audio-player");
      const endedEvents = [];
      el.addEventListener("ended", () => endedEvents.push(Date.now()));
      const blob = new Blob([new Uint8Array(2048).fill(7)], { type: "audio/mpeg" });
      const url = URL.createObjectURL(blob);
      el.dataset.objUrl = url;
      el.src = url;
      await el.play();
      await new Promise((r) => setTimeout(r, 250));

      const afterPlay = {
        playOnce: by("NativeAudio", "playOnce").slice(-1)[0] || null,
        writeFile: by("Filesystem", "writeFile").slice(-1)[0] || null,
        bodyMode: document.body.classList.contains("m-native-audio-mode"),
        barExists: Boolean(document.getElementById("tasmee3-native-player")),
        barDisplayed: Boolean(document.getElementById("tasmee3-native-player") && getComputedStyle(document.getElementById("tasmee3-native-player")).display !== "none"),
        durationText: document.querySelector("#tasmee3-native-player .m-np-dur")?.textContent || "",
        isPlayingClass: document.querySelector("#tasmee3-native-player")?.classList.contains("is-playing"),
      };

      const assetId = window.__mock.lastAssetId;
      const completeListeners = (window.__mock.listeners["audio:complete"] || []);
      completeListeners.forEach((cb) => cb({ assetId }));
      await new Promise((r) => setTimeout(r, 150));
      const afterComplete = {
        endedCount: endedEvents.length,
        bodyMode: document.body.classList.contains("m-native-audio-mode"),
        deleteFile: by("Filesystem", "deleteFile").slice(-1)[0] || null,
        unload: by("NativeAudio", "unload").slice(-1)[0] || null,
        isPlayingClass: document.querySelector("#tasmee3-native-player")?.classList.contains("is-playing"),
      };

      // Play again and pause (should stop + unload + delete file).
      const blob2 = new Blob([new Uint8Array(2048).fill(9)], { type: "audio/mpeg" });
      const url2 = URL.createObjectURL(blob2);
      el.dataset.objUrl = url2;
      el.src = url2;
      await el.play();
      await new Promise((r) => setTimeout(r, 200));
      const secondAssetId = window.__mock.lastAssetId;
      el.pause();
      await new Promise((r) => setTimeout(r, 200));
      const afterPause = {
        stop: by("NativeAudio", "stop").slice(-1)[0] || null,
        stopAsset: (by("NativeAudio", "stop").slice(-1)[0] || {}).args?.assetId,
        secondAssetId,
        bodyMode: document.body.classList.contains("m-native-audio-mode"),
        deleteCount: by("Filesystem", "deleteFile").length,
      };

      // In-app update check: launch banner, download button, manual checks, offline.
      const updateBanner = document.getElementById("tasmee3-update-banner");
      const launchBanner = {
        exists: Boolean(updateBanner),
        visible: Boolean(updateBanner && !updateBanner.classList.contains("hidden")),
        title: document.querySelector("#tasmee3-update-banner .m-update-banner-title")?.textContent || "",
        meta: document.querySelector("#tasmee3-update-banner .m-update-banner-meta")?.textContent || "",
      };
      const downloadBtn = document.querySelector("#tasmee3-update-banner .m-update-download");
      if (downloadBtn) downloadBtn.click();
      await new Promise((r) => setTimeout(r, 80));
      const browserOpen = by("Browser", "open").slice(-1)[0]?.args?.url || "";
      const dismissBtn = document.querySelector("#tasmee3-update-banner .m-update-dismiss");
      if (dismissBtn) dismissBtn.click();
      const bannerHiddenAfterDismiss = Boolean(
        updateBanner && updateBanner.classList.contains("hidden")
      );

      // Open settings and verify the manual "check for updates" block.
      document.getElementById("btn-home-settings").click();
      await new Promise((r) => setTimeout(r, 150));
      const settingsBlock = document.getElementById("tasmee3-update-settings");
      const settingsCurrent = document.getElementById("tasmee3-update-current")?.textContent || "";
      const manualBtn = document.getElementById("tasmee3-check-update");
      if (manualBtn) manualBtn.click();
      await new Promise((r) => setTimeout(r, 250));
      const manualUpdateStatus = document.getElementById("tasmee3-update-status")?.textContent || "";
      const bannerShownAfterManual = Boolean(
        updateBanner && !updateBanner.classList.contains("hidden")
      );

      // Up-to-date release: no banner, clear status.
      if (dismissBtn) dismissBtn.click();
      window.__mock.releaseTag = "v1.0.1";
      if (manualBtn) manualBtn.click();
      await new Promise((r) => setTimeout(r, 250));
      const upToDateStatus = document.getElementById("tasmee3-update-status")?.textContent || "";
      const bannerStaysHiddenWhenCurrent = Boolean(
        updateBanner && updateBanner.classList.contains("hidden")
      );

      // Offline: manual check explains, no crash; launch check stays silent.
      window.__mock.online = false;
      if (manualBtn) manualBtn.click();
      await new Promise((r) => setTimeout(r, 250));
      const offlineUpdateStatus = document.getElementById("tasmee3-update-status")?.textContent || "";
      window.__mock.online = true;
      window.__mock.releaseTag = "v1.1.0";

      const update = {
        launchBanner,
        browserOpen,
        bannerHiddenAfterDismiss,
        settingsBlockExists: Boolean(settingsBlock),
        settingsCurrent,
        manualUpdateStatus,
        bannerShownAfterManual,
        upToDateStatus,
        bannerStaysHiddenWhenCurrent,
        offlineUpdateStatus,
      };

      // Theme observer -> StatusBar sync.
      document.documentElement.setAttribute("data-theme", "dark");
      await new Promise((r) => setTimeout(r, 100));
      const darkStyle = by("StatusBar", "setStyle").slice(-1)[0]?.args?.style;

      // Network toast.
      const netListeners = window.__mock.listeners["network:networkStatusChange"] || [];
      netListeners.forEach((cb) => cb({ connected: false }));
      await new Promise((r) => setTimeout(r, 80));
      const toast = document.getElementById("tasmee3-mobile-toast");
      const offlineToast = {
        text: toast?.textContent || "",
        visible: Boolean(toast && toast.classList.contains("is-visible")),
      };
      netListeners.forEach((cb) => cb({ connected: true }));

      // Android back button: subpage -> home, then home -> exitApp.
      document.getElementById("btn-home-settings").click();
      await new Promise((r) => setTimeout(r, 120));
      const settingsVisible = !document.getElementById("view-settings").classList.contains("hidden");
      const backCb = window.__mock.listeners["app:backButton"];
      if (backCb) backCb();
      await new Promise((r) => setTimeout(r, 120));
      const homeVisible = !document.getElementById("view-home").classList.contains("hidden");
      const exitBefore = by("App", "exitApp").length;
      if (backCb) backCb();
      await new Promise((r) => setTimeout(r, 120));
      const exitAfter = by("App", "exitApp").length;

      return {
        initial,
        afterPlay,
        afterComplete,
        afterPause,
        update,
        darkStyle,
        offlineToast,
        back: { settingsVisible, homeVisible, exitBefore, exitAfter },
      };
    })()`);
    console.log("[smoke] native result:", JSON.stringify(native, null, 2));
    assert(native.initial.splashHide >= 1, "native SplashScreen.hide is called after ready");
    assert(native.initial.statusStyle.includes("LIGHT"), "status bar starts in light style");
    assert(native.initial.audioConfigure >= 1, "NativeAudio.configure is called at boot");
    assert(
      native.initial.goldenLoad >= 1,
      "native Golden Quran Tasmee model is preloaded"
    );
    assert(native.afterPlay.playOnce && native.afterPlay.playOnce.args.isUrl === true, "play() triggers NativeAudio.playOnce");
    assert(
      String(native.afterPlay.playOnce.args.assetPath).startsWith("file://"),
      "temporary audio file URI is passed to NativeAudio"
    );
    assert(native.afterPlay.playOnce.args.deleteAfterPlay === true, "native playback is one-shot with cleanup");
    assert(native.afterPlay.bodyMode && native.afterPlay.barDisplayed, "custom native player bar is shown");
    assert(native.afterPlay.durationText === "٠:١٢" || native.afterPlay.durationText === "٠:٠٠", "player duration is rendered");
    assert(native.afterPlay.isPlayingClass === true, "play state is reflected in controls");
    assert(native.afterComplete.endedCount >= 1, "native complete dispatches HTML ended event");
    assert(native.afterComplete.bodyMode === false, "native mode class removed after completion");
    assert(native.afterComplete.deleteFile && native.afterComplete.deleteFile.args.path.includes("tasmee3-audio/"), "temporary audio file deletion is requested at completion");
    assert(native.afterComplete.unload && native.afterComplete.unload.args.assetId, "asset is unloaded at completion");
    assert(
      native.afterPause.stop && native.afterPause.stop.args.assetId === native.afterPause.secondAssetId,
      "pause() stops active native asset"
    );
    assert(native.afterPause.bodyMode === false, "native mode removed after pause");
    assert(native.darkStyle === "DARK", "theme mutation updates native status bar style");
    assert(native.offlineToast.visible && native.offlineToast.text.includes("لا يوجد اتصال"), "offline network toast is shown");
    assert(native.back.settingsVisible && native.back.homeVisible, "back button closes subpage to home");
    assert(native.back.exitAfter === native.back.exitBefore + 1, "back button on home exits the app");
    assert(
      native.update.launchBanner.exists &&
        native.update.launchBanner.visible &&
        native.update.launchBanner.title === "يوجد تحديث جديد",
      "launch update check shows Arabic update banner"
    );
    assert(
      native.update.launchBanner.meta.includes("1.1.0") &&
        native.update.launchBanner.meta.includes("1.0.1") &&
        native.update.launchBanner.meta.includes("ثبّته فوق النسخة الحالية"),
      "update banner shows new/current versions (1.0.1 -> 1.1.0) and in-place install note"
    );
    assert(
      native.update.browserOpen ===
        "https://github.com/mobadawyx4/tasmee3-quran/releases/download/v1.1.0/Tasmee3-Android.apk",
      "download button opens Tasmee3-Android.apk release URL"
    );
    assert(native.update.bannerHiddenAfterDismiss, "update banner can be dismissed (no forced update)");
    assert(
      native.update.settingsBlockExists && native.update.settingsCurrent.includes("1.0.1"),
      "settings shows current app version (1.0.1) and update check"
    );
    assert(
      native.update.manualUpdateStatus.includes("يوجد تحديث جديد") &&
        native.update.bannerShownAfterManual,
      "manual update check reports and shows available update"
    );
    assert(
      native.update.upToDateStatus.includes("أحدث إصدار") &&
        native.update.bannerStaysHiddenWhenCurrent,
      "up-to-date release does not show update banner"
    );
    assert(
      native.update.offlineUpdateStatus.includes("لا يوجد اتصال") &&
        native.update.offlineUpdateStatus.includes("حاول مجدداً"),
      "offline manual update check shows friendly message"
    );

    const errors = page.pageErrors().filter(
      (e) =>
        !e.includes("favicon") &&
        !e.includes("ERR_INTERNET_DISCONNECTED") &&
        !e.includes("Failed to load resource")
    );
    if (errors.length) {
      console.log("[smoke] page errors:", JSON.stringify(errors, null, 2));
    }
    assert(errors.length === 0, "no uncaught page errors");

    console.log("\n[smoke] ALL CHECKS PASSED");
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
  console.error("[smoke] FAILED:", err.stack || err.message || err);
  process.exit(1);
});
