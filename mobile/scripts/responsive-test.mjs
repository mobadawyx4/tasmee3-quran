#!/usr/bin/env node
/**
 * Responsive layout audit + screenshot suite for the mobile bundle.
 *
 * Boots the offline bundle once in headless Chrome, then exercises every view
 * across the requested phone/tablet widths, landscape orientations and 130%
 * font scale:
 *   - boot overlay centering / progress visibility
 *   - no horizontal overflow or clipped text
 *   - home top-nav pills single-line, equal height, scrollable & reachable
 *   - interactive controls at least 44x44 CSS px
 *   - all views reachable and screenshots captured
 *   - Mushaf/wird page fits every phone width in light & dark without inner
 *     scrolling/clipping, with readable auto-scaled font, safe padding,
 *     controls that reserve space instead of covering text, and edge tap
 *     zones outside the text column
 *
 * Usage:
 *   node scripts/responsive-test.mjs [--out docs/screenshots/mobile-responsive] [--quick] [--no-shots] [--quran-only]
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
const repoRoot = path.resolve(mobileDir, "..");
const wwwDir = path.join(mobileDir, "www");
const fixtureWav = path.join(__dirname, "fixtures", "fatiha_proper.wav");
const fixtureTokens = path.join(__dirname, "fixtures", "fatiha_tokens.json");
const packageJson = JSON.parse(fs.readFileSync(path.join(mobileDir, "package.json"), "utf8"));
const APP_VERSION = String(packageJson.version || "1.0.0");

const argv = process.argv.slice(2);
const quick = argv.includes("--quick");
const quranOnly = argv.includes("--quran-only");
const noShots = argv.includes("--no-shots");
const outIdx = argv.indexOf("--out");
const shotsDir = noShots
  ? null
  : outIdx !== -1
    ? path.resolve(argv[outIdx + 1])
    : path.join(repoRoot, "docs", "screenshots", "mobile-responsive");

const PORTRAITS = [
  { name: "320", width: 320, height: 568 },
  { name: "360", width: 360, height: 640 },
  { name: "390", width: 390, height: 844 },
  { name: "412", width: 412, height: 915 },
  { name: "430", width: 430, height: 932 },
  { name: "768", width: 768, height: 1024 },
];

const LANDSCAPES = [
  { name: "568x320", width: 568, height: 320 },
  { name: "844x390", width: 844, height: 390 },
  { name: "1024x768", width: 1024, height: 768 },
];

const VIEWS = [
  { id: "view-home", key: "home" },
  { id: "view-reader", key: "reader" },
  { id: "view-adhkar", key: "adhkar" },
  { id: "view-quran", key: "quran" },
  { id: "view-log", key: "log" },
  { id: "view-settings", key: "settings" },
];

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

  async setViewport(width, height, dpr = 2, mobile = width < 768) {
    await this.send("Emulation.setDeviceMetricsOverride", {
      width,
      height,
      deviceScaleFactor: dpr,
      mobile,
      screenWidth: width,
      screenHeight: height,
    });
  }

  async screenshot(filePath, { fullPage = false } = {}) {
    if (!shotsDir) return;
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    const params = { format: "jpeg", quality: 86, fromSurface: true };
    if (fullPage) {
      const metrics = await this.send("Page.getLayoutMetrics");
      const size = metrics.cssContentSize || metrics.contentSize;
      const scale = this.width && this.width <= 430 ? 1.5 : 1;
      params.captureBeyondViewport = true;
      params.clip = {
        x: 0,
        y: 0,
        width: Math.ceil(size.width),
        height: Math.ceil(Math.min(size.height, 4200)),
        scale,
      };
    }
    const res = await this.send("Page.captureScreenshot", params);
    fs.writeFileSync(filePath, Buffer.from(res.data, "base64"));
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
      }
    }
    return out;
  }
}

function buildNativeMock() {
  return `
(() => {
  const mock = {
    calls: [],
    listeners: {},
    online: true,
    releaseTag: "v${APP_VERSION}",
    releaseAssetSize: 150000000,
  };
  window.__mock = mock;
  const log = (plugin, method, args) => { mock.calls.push({ plugin, method, args }); };
  const realFetch = window.fetch.bind(window);
  window.fetch = (input, init) => {
    const url = typeof input === "string" ? input : (input && input.url) || "";
    if (url === "https://api.github.com/repos/mobadawyx4/tasmee3-quran/releases/latest") {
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
    return realFetch(input, init);
  };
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
      SystemBars: {
        setStyle: async (opts) => log("SystemBars", "setStyle", opts),
      },
      Network: {
        getStatus: async () => ({ connected: mock.online }),
        addListener: (event, cb) => {
          (mock.listeners["network:" + event] ||= []).push(cb);
          return Promise.resolve({ remove: async () => {} });
        },
      },
      App: {
        getInfo: async () => ({ version: "${APP_VERSION}", build: "${(packageJson.tasmee3 && packageJson.tasmee3.androidVersionCode) || 1}", name: "Same3 (سمع)", id: "com.tasmee3.app" }),
        addListener: (event, cb) => {
          mock.listeners["app:" + event] = cb;
          return Promise.resolve({ remove: async () => {} });
        },
        exitApp: async () => log("App", "exitApp", []),
      },
      TasmeeGolden: {
        isReady: async () => ({ ready: true }),
        load: async () => { log("TasmeeGolden", "load", {}); return { ready: true, version: "0.8.1", kernels: "mock" }; },
        checkPassage: async (opts) => {
          log("TasmeeGolden", "checkPassage", opts);
          return {
            json: JSON.stringify({
              done: false,
              finals: ["بِسمِلَّاهِرَّحمَانِرَّحِيم"],
              readable_finals: ["بسم الله الرحمن الرحيم"],
              ayahs: [
                { number: 1, complete: true, words: [0,1,2,3].map((i) => ({ index: i, status: "correct", reason: null, heard: "", excluded: false })) },
                { number: 2, complete: false, words: [0,1,2,3].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
                { number: 3, complete: false, words: [0,1].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
                { number: 4, complete: false, words: [0,1,2].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
                { number: 5, complete: false, words: [0,1,2,3].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
                { number: 6, complete: false, words: [0,1,2].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
                { number: 7, complete: false, words: [0,1,2,3,4,5,6,7,8].map((i) => ({ index: i, status: "pending", reason: null, heard: "", excluded: false })) },
              ],
              locator: null,
            }),
          };
        },
        liveStart: async () => ({ json: "{}" }),
        liveFeed: async () => ({ json: "{}" }),
        liveSkip: async () => ({ json: "{}" }),
        liveResync: async () => ({ json: "{}" }),
        liveEnd: async () => ({ json: "{}" }),
        liveCancel: async () => ({ cancelled: true }),
        matcherGrade: async () => ({ json: "null" }),
        locate: async () => ({ json: "null" }),
      },
      Filesystem: {
        writeFile: async (opts) => {
          log("Filesystem", "writeFile", { path: opts.path, directory: opts.directory, dataLen: opts.data ? opts.data.length : 0 });
          return { uri: "file:///mock-cache/" + opts.path };
        },
        deleteFile: async (opts) => { log("Filesystem", "deleteFile", opts); },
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
}

async function openPage({ cdpBase, url, width, height, dpr, initScript, blockUrls }) {
  const res = await fetch(`${cdpBase}/json/new?about:blank`, { method: "PUT" });
  if (!res.ok) throw new Error(`new target failed: ${res.status} ${await res.text()}`);
  const target = await res.json();
  const page = new CdpPage(target.webSocketDebuggerUrl);
  page.cdpBase = cdpBase;
  page.targetId = target.id;
  await page.connect();
  await page.send("Runtime.enable");
  await page.send("Log.enable");
  await page.send("Page.enable");
  await page.send("Network.enable");
  await page.setViewport(width, height, dpr, width < 768);
  await page.send("Emulation.setTouchEmulationEnabled", { enabled: true });
  await page.send("Emulation.setUserAgentOverride", {
    userAgent:
      "Mozilla/5.0 (Linux; Android 15; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/140.0.0.0 Mobile Safari/537.36 Tasmee3ResponsiveTest",
  });
  if (initScript) await page.send("Page.addScriptToEvaluateOnNewDocument", { source: initScript });
  if (blockUrls && blockUrls.length) await page.send("Network.setBlockedURLs", { urls: blockUrls });
  await page.navigate(url);
  page.width = width;
  page.height = height;
  return page;
}

const failures = [];
function recordFailure(scope, message) {
  failures.push({ scope, message });
  console.log(`  FAIL [${scope}] ${message}`);
}
function pass(scope, message) {
  console.log(`  ok   [${scope}] ${message}`);
}

const layoutAuditSource = (viewId, { isHome = false } = {}) => `(() => {
  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const view = document.getElementById(${JSON.stringify(viewId)});
  const doc = document.documentElement;
  const result = {
    width: vw,
    height: vh,
    docScrollWidth: doc.scrollWidth,
    docClientWidth: doc.clientWidth,
    bodyScrollWidth: document.body.scrollWidth,
    rootOverflowX: Math.max(0, doc.scrollWidth - doc.clientWidth, document.body.scrollWidth - doc.clientWidth),
    outside: [],
    clipped: [],
    smallTargets: [],
    nav: null,
  };

  const visible = (el) => {
    if (!el || !el.isConnected) return false;
    const cs = getComputedStyle(el);
    if (cs.display === 'none' || cs.visibility === 'hidden' || Number(cs.opacity) === 0) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0.5 && r.height > 0.5;
  };
  const describe = (el) => {
    const id = el.id ? '#' + el.id : '';
    const cls = typeof el.className === 'string' && el.className.trim()
      ? '.' + el.className.trim().split(/\\s+/).slice(0, 2).join('.')
      : '';
    const txt = (el.innerText || el.textContent || '').trim().replace(/\\s+/g, ' ').slice(0, 34);
    return el.tagName.toLowerCase() + id + cls + (txt ? ' "' + txt + '"' : '');
  };
  const inScroller = (el, selector) => {
    try { return Boolean(el.closest(selector)); } catch (_) { return false; }
  };

  // Elements in the active view (plus fixed bars / visible overlays)
  const scopeRoot = view || document.body;
  const all = [...scopeRoot.querySelectorAll('*')];
  // include fixed bottom dock / toast / update banner when active
  for (const extra of document.querySelectorAll('#reader-bottom-dock, #tasmee3-native-player, #tasmee3-update-banner, #tasmee3-mobile-toast')) {
    if (visible(extra) && !scopeRoot.contains(extra)) all.push(extra);
  }

  for (const el of all) {
    if (!visible(el)) continue;
    if (el.closest('.sr-only') || el.classList.contains('sr-only')) continue;
    const r = el.getBoundingClientRect();
    if (inScroller(el, '.home-topbar-nav')) continue; // verified separately
    if (r.right > vw + 1.5 || r.left < -1.5) {
      if (result.outside.length < 12) result.outside.push({ el: describe(el), left: Math.round(r.left), right: Math.round(r.right), w: Math.round(r.width) });
    }
    const cs = getComputedStyle(el);
    const hasOwnText = [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 0);
    if (hasOwnText && (cs.overflowX === 'hidden' || cs.overflowX === 'clip' || cs.overflowY === 'hidden' || cs.overflowY === 'clip')) {
      const sw = el.scrollWidth, cw = el.clientWidth, sh = el.scrollHeight, ch = el.clientHeight;
      if (sw > cw + 1.5 || sh > ch + 1.5) {
        if (result.clipped.length < 12) result.clipped.push({ el: describe(el), sw, cw, sh, ch });
      }
    }
  }

  // Tap targets: buttons, selects, inputs (with labels), role=button, links styled as buttons
  const targets = [];
  for (const el of scopeRoot.querySelectorAll('button, select, textarea, input:not([type="hidden"]), [role="button"], a.btn, label.btn, label.slim-action-btn, label.quran-search-box')) {
    if (!visible(el)) continue;
    if (el.disabled) continue;
    if (el.closest('.sr-only')) continue;
    // Individual words in the flowing Mushaf/result text are inline targets
    // (inline-link exception); their row height is already large.
    if (el.closest('.mw')) continue;
    let target = el;
    if (el.matches('input[type="checkbox"], input[type="radio"]')) {
      const lbl = el.closest('label');
      if (lbl) target = lbl;
    }
    const r = target.getBoundingClientRect();
    if (r.width < 43.5 || r.height < 43.5) {
      if (result.smallTargets.length < 40) {
        result.smallTargets.push({ el: describe(el), w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10 });
      }
    }
  }

  if (${isHome ? "true" : "false"}) {
    const nav = document.querySelector('.home-topbar-nav');
    const tools = document.querySelector('.home-topbar-tools');
    const pills = [...document.querySelectorAll('.home-topbar-nav .nav-pill-btn')];
    if (nav && tools) {
      const nr = nav.getBoundingClientRect();
      const tr = tools.getBoundingClientRect();
      const ncs = getComputedStyle(nav);
      const pillInfo = pills.map((p) => {
        const pr = p.getBoundingClientRect();
        const btnCs = getComputedStyle(p);
        const label = p.querySelector('span:not(.nav-badge)');
        const labelRects = label ? [...label.getClientRects()].map((x) => ({ w: Math.round(x.width), h: Math.round(x.height) })) : [];
        return {
          id: p.id,
          text: (label ? label.textContent : p.textContent).trim(),
          height: Math.round(pr.height * 10) / 10,
          width: Math.round(pr.width * 10) / 10,
          right: Math.round(pr.right),
          left: Math.round(pr.left),
          whiteSpace: btnCs.whiteSpace,
          textWhiteSpace: label ? getComputedStyle(label).whiteSpace : '',
          scrollH: p.scrollHeight,
          clientH: p.clientHeight,
          scrollW: p.scrollWidth,
          clientW: p.clientWidth,
          labelLines: labelRects.length,
          visibleInNav: pr.left >= nr.left - 1 && pr.right <= nr.right + 1,
        };
      });
      // verify each pill can be brought fully into the nav's visible box
      const scrollLeftStart = nav.scrollLeft;
      const reachable = [];
      if (ncs.display !== 'grid') {
        for (const p of pills) {
          nav.scrollLeft = 0;
          p.scrollIntoView({ block: 'nearest', inline: 'center' });
          const pr = p.getBoundingClientRect();
          const nr2 = nav.getBoundingClientRect();
          reachable.push({ id: p.id, ok: pr.left >= nr2.left - 1.5 && pr.right <= nr2.right + 1.5 });
        }
        nav.scrollLeft = scrollLeftStart;
      }
      result.nav = {
        navLeft: Math.round(nr.left),
        navRight: Math.round(nr.right),
        navWidth: Math.round(nr.width),
        navClientWidth: nav.clientWidth,
        navScrollWidth: nav.scrollWidth,
        display: ncs.display,
        overflowX: ncs.overflowX,
        scrollbarWidth: ncs.scrollbarWidth,
        navScrollbarGap: nav.offsetHeight - nav.clientHeight,
        navTop: Math.round(nr.top),
        navBottom: Math.round(nr.bottom),
        toolsTop: Math.round(tr.top),
        toolsBottom: Math.round(tr.bottom),
        toolsLeft: Math.round(tr.left),
        toolsRight: Math.round(tr.right),
        toolsWidth: Math.round(tr.width),
        overlap: !(nr.right <= tr.left + 0.5 || tr.right <= nr.left + 0.5 || nr.bottom <= tr.top + 0.5 || tr.bottom <= nr.top + 0.5),
        pills: pillInfo,
        reachable,
      };
    }
  }
  return result;
})()`;

async function setRootFontScale(page, scale) {
  await page.evaluate(`(() => {
    if (${scale} === 1) document.documentElement.style.removeProperty('font-size');
    else document.documentElement.style.fontSize = '${Math.round(scale * 100)}%';
  })()`);
}

async function setSafeArea(page, { top, bottom, left, right }) {
  await page.evaluate(`(() => {
    const s = document.documentElement.style;
    s.setProperty('--safe-area-inset-top', '${top}px');
    s.setProperty('--safe-area-inset-bottom', '${bottom}px');
    s.setProperty('--safe-area-inset-left', '${left}px');
    s.setProperty('--safe-area-inset-right', '${right}px');
  })()`);
}

async function gotoView(page, viewKey) {
  // Always return to home first via real UI back buttons.
  for (let i = 0; i < 8; i += 1) {
    const current = await page.evaluate(`(() => {
      const visible = (id) => { const el = document.getElementById(id); return el && !el.classList.contains('hidden'); };
      if (visible('view-home')) return 'home';
      if (visible('view-reader')) return 'reader';
      if (visible('view-adhkar')) return 'adhkar';
      if (visible('view-quran')) return 'quran';
      if (visible('view-log')) return 'log';
      if (visible('view-settings')) return 'settings';
      return 'none';
    })()`);
    if (current === "home") break;
    await page.evaluate(`(() => {
      const q = (s) => document.querySelector(s);
      const vis = (id) => { const el = document.getElementById(id); return el && !el.classList.contains('hidden'); };
      document.querySelectorAll('.quran-sheet-backdrop').forEach((e) => e.classList.add('hidden'));
      if (vis('view-reader')) { q('#btn-reader-home').click(); return; }
      if (vis('view-quran')) { q('#btn-quran-back').click(); return; }
      if (vis('view-adhkar')) {
        const readerHidden = document.getElementById('adhkar-reader-panel').classList.contains('hidden');
        if (!readerHidden || !document.getElementById('adhkar-complete-panel').classList.contains('hidden')) {
          q('#btn-adhkar-back').click();
        } else {
          q('#btn-adhkar-back').click();
        }
        return;
      }
      if (vis('view-log')) { q('#view-log .btn-back-prev').click(); return; }
      if (vis('view-settings')) { q('#view-settings .btn-back-prev').click(); return; }
    })()`);
    await sleep(120);
  }
  let logSubTab = null;
  if (viewKey === "history") {
    viewKey = "log";
    logSubTab = "sessions";
  } else if (viewKey === "mistakes") {
    viewKey = "log";
    logSubTab = "mistakes";
  }
  if (viewKey === "home") return;

  if (viewKey === "reader") {
    await page.evaluate(`document.getElementById('btn-home-continue').click()`);
    await page.waitFor(`document.getElementById('view-reader') && !document.getElementById('view-reader').classList.contains('hidden')`, 30000, 120);
    await sleep(350);
    return;
  }
  const btnMap = {
    adhkar: "btn-home-adhkar",
    quran: "btn-home-quran",
    log: "btn-home-log",
    settings: "btn-home-settings",
  };
  await page.evaluate(`document.getElementById(${JSON.stringify(btnMap[viewKey])}).click()`);
  await page.waitFor(`(() => { const el = document.getElementById(${JSON.stringify("view-" + viewKey)}); return el && !el.classList.contains('hidden'); })()`, 30000, 120);
  if (logSubTab) {
    const tabId = logSubTab === "mistakes" ? "btn-log-tab-mistakes" : "btn-log-tab-sessions";
    await page.evaluate(`document.getElementById(${JSON.stringify(tabId)}).click()`);
    const panelId = logSubTab === "mistakes" ? "log-panel-mistakes" : "log-panel-sessions";
    await page.waitFor(`(() => { const el = document.getElementById(${JSON.stringify(panelId)}); return el && !el.classList.contains('hidden'); })()`, 5000, 120);
  }
  await sleep(500);
}

async function captureView(page, name, key, cfg, viewKey, scale, { fullPage }) {
  if (!shotsDir) return;
  const file = path.join(shotsDir, `${name}-${viewKey}.jpg`);
  const prevWidth = page.width;
  page.width = cfg.width;
  await page.screenshot(file, { fullPage });
  page.width = prevWidth;
}

async function auditState(page, cfg, name, viewId, { requireVisible = null, screenshot = true, fullPage = false, isHome = false } = {}) {
  const scope = `${cfg.name} state:${name}`;
  if (requireVisible) {
    const visible = await page.evaluate(`(() => { try { return Boolean(${requireVisible}); } catch (_) { return false; } })()`);
    if (!visible) {
      recordFailure(scope, "expected state/overlay is not visible");
      return null;
    }
  }
  const audit = await page.evaluate(layoutAuditSource(viewId, { isHome }));
  const problems = [];
  if (audit.rootOverflowX > 1) problems.push(`horizontal page overflow ${audit.rootOverflowX}px`);
  if (audit.outside.length) problems.push(`outside viewport: ${JSON.stringify(audit.outside.slice(0, 5))}`);
  if (audit.clipped.length) problems.push(`clipped text: ${JSON.stringify(audit.clipped.slice(0, 5))}`);
  if (audit.smallTargets.length) problems.push(`tap targets < 44px (${audit.smallTargets.length}): ${JSON.stringify(audit.smallTargets.slice(0, 6))}`);
  if (problems.length) recordFailure(scope, problems.join(" | "));
  else pass(scope, `w=${cfg.width} h=${cfg.height} scale=${cfg.scale} overflow=0`);
  if (shotsDir && screenshot) {
    await page.screenshot(path.join(shotsDir, `state-${name}-${cfg.name}.jpg`), { fullPage });
  }
  return audit;
}


function toArabicDigits(value) {
  return String(value).replace(/\d/g, (d) => "٠١٢٣٤٥٦٧٨٩"[Number(d)]);
}

function intersects(a, b, tol = 0.5) {
  if (!a || !b) return false;
  return !(
    a.right <= b.left + tol ||
    b.right <= a.left + tol ||
    a.bottom <= b.top + tol ||
    b.bottom <= a.top + tol
  );
}

async function setTheme(page, theme) {
  await page.evaluate(`(() => {
    document.documentElement.setAttribute('data-theme', ${JSON.stringify(theme)});
    try { localStorage.setItem('tasmee3_theme', ${JSON.stringify(theme)}); } catch (_) {}
  })()`);
}

async function openQuranPageForFit(page, pageNumber) {
  await gotoView(page, "quran");
  await page.waitFor(`document.querySelectorAll('#quran-page-surahs .quran-ayah').length > 0`, 25000, 150);
  await page.evaluate(`document.getElementById('btn-qnav-search').click()`);
  await page.waitFor(`!document.getElementById('quran-jump-sheet').classList.contains('hidden')`, 5000, 100);
  await page.evaluate(`(() => {
    const input = document.getElementById('quran-jump-page-input');
    input.value = ${JSON.stringify(String(pageNumber))};
    document.getElementById('btn-quran-jump-page').click();
  })()`);
  const expected = toArabicDigits(pageNumber);
  await page.waitFor(`(() => {
    const n = document.getElementById('quran-page-cartouche-num');
    return n && n.textContent.trim() === ${JSON.stringify(expected)}
      && document.querySelectorAll('#quran-page-surahs .quran-ayah').length > 0
      && document.getElementById('quran-jump-sheet').classList.contains('hidden');
  })()`, 25000, 120);
  // Deterministic clean state: if controls were auto-shown by the jump, tap
  // the page once to hide them, then wait for both rAF and delayed fit.
  await page.evaluate(`(() => {
    const view = document.getElementById('view-quran');
    if (view && view.classList.contains('is-controls-visible')) {
      document.getElementById('quran-page-sheet').dispatchEvent(new MouseEvent('click', { bubbles: true }));
    }
  })()`);
  await page.waitFor(`!document.getElementById('view-quran').classList.contains('is-controls-visible')`, 5000, 80);
  await sleep(300);
}

async function quranFitAudit(page, expectedPage = 552) {
  return page.evaluate(`(() => {
    const vw = window.innerWidth;
    const vh = window.innerHeight;
    const view = document.getElementById('view-quran');
    const stage = document.getElementById('quran-reader-stage');
    const sheet = document.getElementById('quran-page-sheet');
    const host = document.getElementById('quran-page-surahs');
    const flow = host ? host.querySelector('.quran-ayat-flow') : null;
    const running = host ? host.querySelector('.quran-page-running-head') : null;
    const ayahs = host ? [...host.querySelectorAll('.quran-ayah')] : [];
    const lastAyah = ayahs.length ? ayahs[ayahs.length - 1] : null;
    const footer = sheet ? sheet.querySelector('.quran-page-footer') : null;
    const cartouche = sheet ? sheet.querySelector('.quran-page-cartouche') : null;
    const prev = document.getElementById('btn-quran-prev');
    const next = document.getElementById('btn-quran-next');
    const topbar = view.querySelector('.quran-topbar');
    const bar = view.querySelector('.quran-bottom-bar');
    const nav = view.querySelector('.quran-bottom-nav');
    const rect = (el) => {
      if (!el) return null;
      const r = el.getBoundingClientRect();
      return {
        left: +r.left.toFixed(1), right: +r.right.toFixed(1),
        top: +r.top.toFixed(1), bottom: +r.bottom.toFixed(1),
        width: +r.width.toFixed(1), height: +r.height.toFixed(1),
      };
    };
    const num = document.getElementById('quran-page-cartouche-num');
    const cs = flow ? getComputedStyle(flow) : null;
    const sheetCs = sheet ? getComputedStyle(sheet) : null;
    return {
      vw, vh,
      sheet: rect(sheet), stage: rect(stage), host: rect(host), flow: rect(flow),
      running: rect(running), lastAyah: rect(lastAyah), footer: rect(footer), cartouche: rect(cartouche),
      prev: rect(prev), next: rect(next),
      topbar: rect(topbar), bar: rect(bar), nav: rect(nav),
      hostScroll: host ? { sw: host.scrollWidth, cw: host.clientWidth, sh: host.scrollHeight, ch: host.clientHeight } : null,
      sheetScroll: sheet ? { sw: sheet.scrollWidth, cw: sheet.clientWidth, sh: sheet.scrollHeight, ch: sheet.clientHeight } : null,
      fontPx: cs ? +parseFloat(cs.fontSize).toFixed(2) : 0,
      lineHeight: cs ? cs.lineHeight : '',
      fitOk: host ? host.dataset.fitOk : null,
      fitFontRem: host ? host.dataset.fitFontRem : null,
      fitMode: host ? host.dataset.fitMode : null,
      hostOverflowY: host ? getComputedStyle(host).overflowY : '',
      hostOverflowX: host ? getComputedStyle(host).overflowX : '',
      controlsVisible: view.classList.contains('is-controls-visible'),
      topbarOpacity: +parseFloat(getComputedStyle(topbar).opacity).toFixed(2),
      barOpacity: +parseFloat(getComputedStyle(bar).opacity).toFixed(2),
      navOpacity: +parseFloat(getComputedStyle(nav).opacity).toFixed(2),
      cartoucheText: num ? num.textContent.trim() : '',
      expectedPage: ${expectedPage},
      sheetOverflowY: sheetCs ? sheetCs.overflowY : '',
      ayahCount: ayahs.length,
      flowOverflow: flow && host
        ? (() => {
            const fr = flow.getBoundingClientRect();
            const hr = host.getBoundingClientRect();
            return fr.top + flow.scrollHeight > hr.bottom + 1.5 || fr.left + flow.scrollWidth > hr.right + 1.5;
          })()
        : true,
    };
  })()`);
}

function auditQuranFitGeometry(a, cfg, { stage, minFontPx }) {
  const problems = [];
  if (!a.sheet || !a.host || !a.flow || !a.footer || !a.cartouche) {
    problems.push("missing Mushaf page elements");
    return problems;
  }
  const scrollMode = stage === "controls" && a.fitMode === "scroll";
  const inside = (r, outer, pad = 0) =>
    r &&
    r.left >= outer.left + pad - 1.5 &&
    r.right <= outer.right - pad + 1.5 &&
    r.top >= outer.top + pad - 1.5 &&
    r.bottom <= outer.bottom - pad + 1.5;
  const sheetInSafe =
    a.sheet.top >= cfg.safe.top - 2 &&
    a.sheet.bottom <= a.vh - cfg.safe.bottom + 2 &&
    a.sheet.left >= -2 &&
    a.sheet.right <= a.vw + 2;
  if (!sheetInSafe) problems.push(`sheet outside safe viewport ${JSON.stringify(a.sheet)}`);
  if (a.sheet.left < 0 || a.sheet.right > a.vw + 1 || a.sheet.top < -1 || a.sheet.bottom > a.vh + 1) {
    problems.push(`sheet outside viewport ${JSON.stringify(a.sheet)}`);
  }
  if (a.sheetOverflowY === "auto" || a.sheetOverflowY === "scroll") {
    problems.push(`sheet still scrollable overflow-y=${a.sheetOverflowY}`);
  }
  if (a.sheetScroll && (a.sheetScroll.sw > a.sheetScroll.cw + 1.5 || a.sheetScroll.sh > a.sheetScroll.ch + 1.5)) {
    problems.push(`sheet overflow ${JSON.stringify(a.sheetScroll)}`);
  }
  if (scrollMode) {
    // Short landscape with chrome open: the text column may scroll rather than
    // shrink below a readable floor, but chrome must never cover it.
    if (!["auto", "scroll"].includes(a.hostOverflowY)) {
      problems.push(`scroll fallback host overflow-y=${a.hostOverflowY}`);
    }
    if (a.hostScroll && a.hostScroll.sh <= a.hostScroll.ch + 1) {
      problems.push(`scroll fallback declared but host does not overflow ${JSON.stringify(a.hostScroll)}`);
    }
  } else {
    if (a.hostOverflowY === "auto" || a.hostOverflowY === "scroll") {
      problems.push(`host unexpectedly scrollable overflow-y=${a.hostOverflowY}`);
    }
    if (a.hostScroll && (a.hostScroll.sw > a.hostScroll.cw + 1.5 || a.hostScroll.sh > a.hostScroll.ch + 1.5)) {
      problems.push(`page content clipped/overflowing ${JSON.stringify(a.hostScroll)}`);
    }
    if (a.fitOk !== "1") problems.push(`fitOk=${a.fitOk}`);
    if (a.flowOverflow) problems.push("ayah flow itself overflows");
    if (!inside(a.running, a.sheet, 4)) problems.push(`running head not inside frame ${JSON.stringify(a.running)}`);
    if (!inside(a.flow, a.sheet, 4)) problems.push(`ayah text outside frame ${JSON.stringify(a.flow)}`);
    if (!inside(a.lastAyah, a.host, 0)) problems.push(`last ayah outside text area ${JSON.stringify(a.lastAyah)}`);
    if (!inside(a.footer, a.sheet, 2)) problems.push(`footer outside frame ${JSON.stringify(a.footer)}`);
  }
  if (!inside(a.cartouche, a.sheet, 2) || a.cartouche.height <= 0 || a.cartouche.width <= 0) {
    problems.push(`page number cartouche not visible inside frame ${JSON.stringify(a.cartouche)}`);
  }
  const expectedCartouche = toArabicDigits(a.expectedPage || 552);
  if (a.cartoucheText !== expectedCartouche) problems.push(`page number text ${a.cartoucheText} != ${expectedCartouche}`);
  if (a.fontPx < minFontPx) problems.push(`effective font too small ${a.fontPx}px < ${minFontPx}px`);
  const prevTapOk = a.prev && a.prev.width >= 43.5 && a.prev.height >= 43.5;
  const nextTapOk = a.next && a.next.width >= 43.5 && a.next.height >= 43.5;
  if (!prevTapOk || !nextTapOk) problems.push(`edge tap targets < 44px prev=${JSON.stringify(a.prev)} next=${JSON.stringify(a.next)}`);
  for (const [name, zone] of [["prev", a.prev], ["next", a.next]]) {
    if (!zone) continue;
    if (zone.left < -1 || zone.right > a.vw + 1 || zone.top < cfg.safe.top - 1 || zone.bottom > a.vh - cfg.safe.bottom + 1) {
      problems.push(`${name} tap zone outside safe viewport ${JSON.stringify(zone)}`);
    }
    if (intersects(zone, a.host) || intersects(zone, a.running) || intersects(zone, a.cartouche)) {
      problems.push(`${name} tap zone overlaps text area or page number ${JSON.stringify(zone)}`);
    }
  }
  // Current page number must still be within the text area/frame band on clean screens.
  // (The cartouche itself is in the footer band, below the text host.)
  if (a.footer.top < a.host.bottom - 1.5) {
    problems.push(`footer overlaps text host ${a.footer.top} < ${a.host.bottom}`);
  }
  if (stage === "clean") {
    if (a.controlsVisible) problems.push("controls unexpectedly visible in clean state");
    if (a.topbarOpacity > 0.02 || a.barOpacity > 0.02 || a.navOpacity > 0.02) {
      problems.push(`hidden controls not fully hidden top=${a.topbarOpacity} bar=${a.barOpacity} nav=${a.navOpacity}`);
    }
  } else if (stage === "controls") {
    if (!a.controlsVisible) problems.push("controls did not become visible");
    if (a.topbarOpacity < 0.85 || a.barOpacity < 0.85 || a.navOpacity < 0.85) {
      problems.push(`visible controls still transparent top=${a.topbarOpacity} bar=${a.barOpacity} nav=${a.navOpacity}`);
    }
    for (const [name, barRect] of [["topbar", a.topbar], ["bottom-bar", a.bar], ["bottom-nav", a.nav]]) {
      if (intersects(barRect, a.sheet) || intersects(barRect, a.host) || intersects(barRect, a.footer) || intersects(barRect, a.cartouche)) {
        problems.push(`${name} covers Mushaf page text ${JSON.stringify(barRect)}`);
      }
    }
    if (a.sheet.top < a.topbar.bottom - 1.5) {
      problems.push(`sheet starts under topbar ${a.sheet.top} < ${a.topbar.bottom}`);
    }
    const lowestChromeTop = Math.min(a.bar.top, a.nav.top);
    if (a.sheet.bottom > lowestChromeTop + 1.5) {
      problems.push(`sheet extends under bottom chrome ${a.sheet.bottom} > ${lowestChromeTop}`);
    }
  }
  return problems;
}

async function runQuranFitSuite(page, { baseSafePortrait, baseSafeLandscape, shotsDir }) {
  const configs = [
    ...PORTRAITS.filter((p) => [320, 360, 390, 412].includes(p.width)).map((p) => ({
      ...p, scale: 1, safe: baseSafePortrait, dpr: 2, kind: "portrait",
    })),
    ...LANDSCAPES.filter((l) => ["568x320", "844x390"].includes(l.name)).map((l) => ({
      ...l, scale: 1, safe: baseSafeLandscape, dpr: l.width < 768 ? 2 : 1, kind: "landscape",
    })),
  ];
  const TEST_PAGE = 552; // densest 604-page Madinah page (168 words)

  for (const cfg of configs) {
    page.width = cfg.width;
    await page.setViewport(cfg.width, cfg.height, cfg.dpr, cfg.width < 768);
    await setRootFontScale(page, cfg.scale);
    await setSafeArea(page, cfg.safe);
    await sleep(140);

    for (const theme of ["light", "dark"]) {
      const scope = `quran-fit ${cfg.name} ${theme}`;
      await setTheme(page, theme);
      await openQuranPageForFit(page, TEST_PAGE);
      const clean = await quranFitAudit(page);
      const minFontPx = cfg.kind === "landscape" ? 7.0 : 8.6;
      const cleanProblems = auditQuranFitGeometry(clean, cfg, { stage: "clean", minFontPx });
      if (cleanProblems.length) recordFailure(scope, cleanProblems.join(" | ") + ` | audit=${JSON.stringify(clean)}`);
      else pass(scope, `page ${TEST_PAGE} fits: font=${clean.fontPx}px rem=${clean.fitFontRem} sheet=${Math.round(clean.sheet.width)}x${Math.round(clean.sheet.height)} no-scroll controls-hidden`);
      if (shotsDir) {
        await page.screenshot(path.join(shotsDir, `quran-fit-${cfg.name}-${theme}.jpg`));
      }

      // Show immersive chrome and verify it reserves layout space instead of covering text.
      await page.evaluate(`(() => {
        const sheet = document.getElementById('quran-page-sheet');
        sheet.dispatchEvent(new MouseEvent('click', { bubbles: true }));
      })()`);
      await page.waitFor(`(() => {
        const view = document.getElementById('view-quran');
        if (!view || !view.classList.contains('is-controls-visible')) return false;
        const top = view.querySelector('.quran-topbar');
        const bar = view.querySelector('.quran-bottom-bar');
        const nav = view.querySelector('.quran-bottom-nav');
        const op = (el) => (el ? parseFloat(getComputedStyle(el).opacity) : 0);
        return op(top) >= 0.95 && op(bar) >= 0.95 && op(nav) >= 0.95;
      })()`, 2500, 60);
      await sleep(120);
      const controls = await quranFitAudit(page);
      const controlsMinFontPx = cfg.kind === "landscape" ? 6.2 : 7.0;
      const ctrlProblems = auditQuranFitGeometry(controls, cfg, { stage: "controls", minFontPx: controlsMinFontPx });
      if (ctrlProblems.length) recordFailure(`${scope} controls`, ctrlProblems.join(" | ") + ` | audit=${JSON.stringify(controls)}`);
      else pass(`${scope} controls`, `controls visible without overlap: font=${controls.fontPx}px mode=${controls.fitMode} host=${Math.round(controls.host.height)} content=${controls.hostScroll ? Math.round(controls.hostScroll.sh) : "?"} topbar=${Math.round(controls.topbar.height)} bottomChrome=${Math.round(controls.bar.height + controls.nav.height)}`);
      if (shotsDir && cfg.name === "390" && theme === "light") {
        await page.screenshot(path.join(shotsDir, `quran-fit-${cfg.name}-${theme}-controls.jpg`));
      }

      if (cfg.name === "320" && theme === "light") {
        // Auto-hide after the inactivity timeout and re-expand/refit the page.
        await sleep(4700);
        const hidden = await quranFitAudit(page);
        const hiddenProblems = [];
        if (hidden.controlsVisible) hiddenProblems.push("controls did not auto-hide");
        if (hidden.topbarOpacity > 0.02 || hidden.barOpacity > 0.02 || hidden.navOpacity > 0.02) {
          hiddenProblems.push(`controls still visible after auto-hide top=${hidden.topbarOpacity} bar=${hidden.barOpacity} nav=${hidden.navOpacity}`);
        }
        hiddenProblems.push(...auditQuranFitGeometry(hidden, cfg, { stage: "clean", minFontPx }));
        if (hiddenProblems.length) recordFailure(`${scope} auto-hide`, hiddenProblems.join(" | ") + ` | audit=${JSON.stringify(hidden)}`);
        else pass(`${scope} auto-hide`, `controls auto-hid and page re-fitted: font=${hidden.fontPx}px`);
      }
    }
  }

  // Sample opening/closing pages (surah header + bismillah) at phone widths.
  for (const raw of PORTRAITS.filter((p) => [320, 360, 390, 412].includes(p.width))) {
    const cfg = { ...raw, safe: baseSafePortrait };
    page.width = cfg.width;
    await page.setViewport(cfg.width, cfg.height, 2, true);
    await setRootFontScale(page, 1);
    await setSafeArea(page, baseSafePortrait);
    await setTheme(page, "light");
    for (const pageNo of [1, 604]) {
      await openQuranPageForFit(page, pageNo);
      const a = await quranFitAudit(page, pageNo);
      const problems = auditQuranFitGeometry(a, cfg, { stage: "clean", minFontPx: 8.6 });
      const scope = `quran-fit ${cfg.name} page-${pageNo}`;
      if (problems.length) recordFailure(scope, problems.join(" | ") + ` | audit=${JSON.stringify(a)}`);
      else pass(scope, `page ${pageNo} fits: font=${a.fontPx}px rem=${a.fitFontRem} no-scroll`);
    }
  }

  // Restore the standard light theme and first page for the remaining suites.
  await page.evaluate(`(() => {
    document.documentElement.setAttribute('data-theme', 'light');
    try { localStorage.setItem('tasmee3_theme', 'light'); } catch (_) {}
    document.getElementById('view-quran').classList.remove('is-controls-visible');
  })()`);
  await page.setViewport(390, 844, 2, true);
  page.width = 390;
  await setRootFontScale(page, 1);
  await setSafeArea(page, baseSafePortrait);
  await openQuranPageForFit(page, 1);
}

async function main() {
  if (!fs.existsSync(path.join(wwwDir, "index.html"))) {
    throw new Error("mobile/www is missing. Run `npm run build:web` first.");
  }
  const wavB64 = fs.readFileSync(fixtureWav).toString("base64");
  const tokenBlobs = JSON.parse(fs.readFileSync(fixtureTokens, "utf8"));

  const server = createStaticServer(wwwDir);
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const baseUrl = `http://127.0.0.1:${server.address().port}`;
  const cdpPort = await getFreePort();
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), "tasmee3-responsive-"));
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
    if (shotsDir) fs.mkdirSync(shotsDir, { recursive: true });

    console.log("[responsive] opening bundle to inspect boot overlay…");
    // Boot overlay is tested on a static page where bootstrap.js is blocked so
    // the overlay stays mounted (the real app removes it once ready).
    page = await openPage({
      cdpBase,
      url: baseUrl + "/",
      width: 390,
      height: 844,
      dpr: 2,
      blockUrls: ["*bootstrap.js*"],
    });
    await page.waitFor(`Boolean(document.getElementById('tasmee3-boot-overlay'))`, 30000, 100);

    // ---------- Boot overlay across device sizes / scales ----------
    const bootConfigs = [
      ...PORTRAITS.map((c) => ({ ...c, scale: 1, safe: { top: 32, bottom: 24, left: 0, right: 0 } })),
      { name: "390-font130", width: 390, height: 844, scale: 1.3, safe: { top: 32, bottom: 24, left: 0, right: 0 } },
      { name: "320-font130", width: 320, height: 568, scale: 1.3, safe: { top: 32, bottom: 24, left: 0, right: 0 } },
      { name: "844x390", width: 844, height: 390, scale: 1, safe: { top: 20, bottom: 16, left: 32, right: 32 } },
      { name: "568x320", width: 568, height: 320, scale: 1, safe: { top: 20, bottom: 16, left: 24, right: 24 } },
    ];
    for (const cfg of bootConfigs) {
      page.width = cfg.width;
      await page.setViewport(cfg.width, cfg.height, 2, cfg.width < 768);
      await setRootFontScale(page, cfg.scale);
      await setSafeArea(page, cfg.safe);
      await sleep(120);
      const boot = await page.evaluate(`(() => {
        const ov = document.getElementById('tasmee3-boot-overlay');
        const card = ov && ov.querySelector('.m-boot-card');
        const prog = ov && ov.querySelector('.m-boot-progress');
        const icon = ov && ov.querySelector('.m-boot-icon');
        const status = ov && ov.querySelector('.m-boot-status');
        const r = (el) => {
          if (!el) return null;
          const b = el.getBoundingClientRect();
          return { top: Math.round(b.top * 10) / 10, bottom: Math.round(b.bottom * 10) / 10, left: Math.round(b.left * 10) / 10, right: Math.round(b.right * 10) / 10, width: Math.round(b.width * 10) / 10, height: Math.round(b.height * 10) / 10 };
        };
        return {
          overlay: r(ov), card: r(card), progress: r(prog), icon: r(icon), status: r(status),
          vw: window.innerWidth, vh: window.innerHeight,
          scrollH: document.documentElement.scrollHeight,
          visible: ov ? getComputedStyle(ov).visibility !== 'hidden' && Number(getComputedStyle(ov).opacity) > 0.9 : false,
        };
      })()`);
      if (boot.card) {
        const cy = (boot.card.top + boot.card.bottom) / 2;
        const delta = Math.round((cy - boot.vh / 2) * 10) / 10;
        const progressVisible = boot.progress && boot.progress.width > 80 && boot.progress.height > 0 &&
          boot.progress.top >= 0 && boot.progress.bottom <= boot.vh;
        const fits = boot.card.top >= -1 && boot.card.bottom <= boot.vh + 1;
        const message = `boot ${cfg.name}: centerDelta=${delta}px cardH=${Math.round(boot.card.height)} fits=${fits} progress=${progressVisible} visible=${boot.visible}`;
        if (Math.abs(delta) > 18 || !fits || !progressVisible || !boot.visible) {
          recordFailure(`boot ${cfg.name}`, message + ` card=${JSON.stringify(boot.card)}`);
        } else {
          pass(`boot ${cfg.name}`, message);
        }
        if (shotsDir) {
          await page.screenshot(path.join(shotsDir, `boot-${cfg.name}.jpg`));
        }
      } else {
        recordFailure(`boot ${cfg.name}`, "boot overlay/card missing");
      }
    }
    try { await page.close(); } catch (_) {}

    // Open the real app (bootstrap enabled) for view / viewport matrix tests.
    page = await openPage({
      cdpBase,
      url: baseUrl + "/",
      width: 390,
      height: 844,
      dpr: 2,
      initScript: buildNativeMock(),
    });

    await page.setViewport(390, 844, 2, true);
    page.width = 390;
    await page.waitFor("window.tasmee3Mobile && window.tasmee3Mobile.ready", 180000, 500);
    console.log("[responsive] app ready; seeding one history + mistake session…");

    // Seed a session with missing ayat to populate history & mistakes screens.
    await page.evaluate(`(async () => {
      const bin = atob(${JSON.stringify(wavB64)});
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i += 1) bytes[i] = bin.charCodeAt(i);
      const form = new FormData();
      form.append("audio", new Blob([bytes], { type: "audio/wav" }), "fatiha.wav");
      form.append("surah", "1");
      form.append("start_ayah", "1");
      form.append("end_ayah", "7");
      form.append("mode", "normal");
      await fetch("/api/check", { method: "POST", body: form });
    })()`);
    await sleep(300);
    const baseSafePortrait = { top: 32, bottom: 24, left: 0, right: 0 };
    const baseSafeLandscape = { top: 20, bottom: 16, left: 32, right: 32 };

    // ---------- Mushaf/wird exact-fit checks across phone widths + light/dark ----------
    console.log("[responsive] Mushaf/wird exact-fit + light/dark checks…");
    await runQuranFitSuite(page, { baseSafePortrait, baseSafeLandscape, shotsDir });
    if (quranOnly) return;

    // ---------- View / viewport matrix ----------
    const matrix = [];
    for (const p of PORTRAITS) matrix.push({ ...p, scale: 1, safe: baseSafePortrait, kind: "portrait", dpr: p.width < 768 ? 2 : 1 });
    for (const l of LANDSCAPES) matrix.push({ ...l, scale: 1, safe: baseSafeLandscape, kind: "landscape", dpr: l.width < 768 ? 2 : 1 });
    for (const p of PORTRAITS) matrix.push({ ...p, name: `${p.name}-font130`, scale: 1.3, safe: baseSafePortrait, kind: "font130", dpr: p.width < 768 ? 2 : 1 });

    const selectedMatrix = quick
      ? matrix.filter((c) => c.kind === "portrait" && c.scale === 1)
      : matrix;

    for (const cfg of selectedMatrix) {
      page.width = cfg.width;
      await page.setViewport(cfg.width, cfg.height, cfg.dpr, cfg.width < 768);
      await setRootFontScale(page, cfg.scale);
      await setSafeArea(page, cfg.safe);
      await sleep(180);

      for (const v of VIEWS) {
        await gotoView(page, v.key);
        await page.evaluate(`window.scrollTo(0, 0)`);
        await sleep(220);
        const audit = await page.evaluate(layoutAuditSource(v.id, { isHome: v.key === "home" }));
        const scope = `${cfg.name} ${v.key}`;

        if (audit.rootOverflowX > 1) {
          recordFailure(scope, `horizontal page overflow ${audit.rootOverflowX}px (doc ${audit.docScrollWidth}/${audit.docClientWidth}, body ${audit.bodyScrollWidth})`);
        }
        if (audit.outside.length) {
          recordFailure(scope, `elements outside viewport: ${JSON.stringify(audit.outside.slice(0, 6))}`);
        }
        if (audit.clipped.length) {
          recordFailure(scope, `clipped text: ${JSON.stringify(audit.clipped.slice(0, 6))}`);
        }
        if (audit.smallTargets.length) {
          recordFailure(scope, `tap targets < 44px (${audit.smallTargets.length}): ${JSON.stringify(audit.smallTargets.slice(0, 8))}`);
        }
        if (v.key === "home" && audit.nav) {
          const nav = audit.nav;
          const pillHeights = nav.pills.map((p) => p.height);
          const maxH = Math.max(...pillHeights);
          const minH = Math.min(...pillHeights);
          const navProblems = [];
          const isGrid = nav.display === "grid";
          if (nav.overlap) navProblems.push("nav overlaps tools");
          if (nav.navLeft < -1 || nav.navRight > cfg.width + 1) navProblems.push("nav row outside viewport");
          if (nav.toolsRight > cfg.width + 1 || nav.toolsLeft < -1) navProblems.push("tools outside viewport");
          if (isGrid) {
            if (nav.pills.length !== 3) navProblems.push(`grid should hold 3 pills, found ${nav.pills.length}`);
            if (nav.navScrollWidth > nav.navClientWidth + 1.5) navProblems.push(`grid overflows x: ${nav.navScrollWidth}/${nav.navClientWidth}`);
            for (const p of nav.pills) {
              if (!p.visibleInNav || p.left < -1 || p.right > cfg.width + 1) navProblems.push(`grid pill outside viewport: ${p.text}`);
              if (p.scrollW > p.clientW + 1.5) navProblems.push(`grid pill content clipped: ${p.text} ${p.scrollW}/${p.clientW}`);
            }
          } else {
            if (!["auto", "scroll"].includes(nav.overflowX)) navProblems.push(`overflowX=${nav.overflowX}`);
            if (nav.scrollbarWidth !== "none" && nav.navScrollbarGap > 0.5) navProblems.push(`visible scrollbar gap=${nav.navScrollbarGap}`);
            for (const r of nav.reachable) {
              if (!r.ok) navProblems.push(`pill not reachable: ${r.id}`);
            }
          }
          if (minH < 43.5) navProblems.push(`pill height ${minH} < 44`);
          if (maxH - minH > 1.2) navProblems.push(`pill heights differ ${minH}..${maxH}`);
          for (const p of nav.pills) {
            if (p.labelLines > 1 || p.scrollH > p.clientH + 1.5 || !/nowrap/.test(p.textWhiteSpace || p.whiteSpace)) {
              navProblems.push(`pill wraps/clips: ${p.text} lines=${p.labelLines} white=${p.textWhiteSpace} scrollH=${p.scrollH}/${p.clientH}`);
            }
          }
          const visibleCount = nav.pills.filter((p) => p.visibleInNav).length;
          if (navProblems.length) recordFailure(`${scope} nav`, navProblems.join("; ") + ` | ${JSON.stringify(nav)}`);
          else pass(`${scope} nav`, isGrid ? `grid 3/3 pills visible, equal row, height=${minH}` : `${visibleCount}/${nav.pills.length} pills visible, scrollable ${nav.navScrollWidth}/${nav.navClientWidth}, height=${minH}, reachable`);
        }
        if (!audit.rootOverflowX && !audit.outside.length && !audit.clipped.length && !audit.smallTargets.length && !(v.key === "home" && audit.nav && failures.some((f) => f.scope.startsWith(scope)))) {
          pass(scope, `w=${cfg.width} h=${cfg.height} scale=${cfg.scale} overflow=0`);
        }

        // screenshot policy
        const fullPage = ["home", "adhkar", "log", "settings"].includes(v.key);
        if (cfg.kind === "portrait" && cfg.scale === 1) {
          await captureView(page, cfg.name, v.key, cfg, v.key, 1, { fullPage });
        } else if (cfg.kind === "font130") {
          // capture all views at 1.3x for the narrowest & typical widths, home/settings elsewhere
          if (["320", "360", "390", "430", "768"].includes(cfg.name.replace("-font130", ""))) {
            if (["home", "reader", "quran", "settings"].includes(v.key) || cfg.name.startsWith("320-")) {
              await captureView(page, cfg.name, v.key, cfg, v.key, 1.3, { fullPage });
            }
          }
        } else if (cfg.kind === "landscape") {
          if (["568x320", "844x390", "1024x768"].includes(cfg.name)) {
            if (["home", "reader", "quran", "settings"].includes(v.key)) {
              await captureView(page, cfg.name, v.key, cfg, v.key, 1, { fullPage: false });
            }
          }
        }
      }
    }

    // ---------- Interactive states / overlays across key viewports ----------
    const stateConfigs = [
      ...PORTRAITS.filter((p) => [320, 390, 430].includes(p.width)).map((p) => ({ ...p, scale: 1, safe: baseSafePortrait, kind: "portrait", dpr: 2 })),
      ...PORTRAITS.filter((p) => [320, 390].includes(p.width)).map((p) => ({ ...p, name: `${p.name}-font130`, scale: 1.3, safe: baseSafePortrait, kind: "font130", dpr: 2 })),
      ...LANDSCAPES.filter((l) => ["568x320", "844x390"].includes(l.name)).map((l) => ({ ...l, scale: 1, safe: baseSafeLandscape, kind: "landscape", dpr: l.width < 768 ? 2 : 1 })),
    ];
    for (const cfg of stateConfigs) {
      page.width = cfg.width;
      await page.setViewport(cfg.width, cfg.height, cfg.dpr, cfg.width < 768);
      await setRootFontScale(page, cfg.scale);
      await setSafeArea(page, cfg.safe);
      await sleep(180);

      // Home search dropdown
      await gotoView(page, "home");
      await page.evaluate(`(() => {
        const input = document.getElementById('home-surah-search');
        input.value = 'البقرة';
        input.dispatchEvent(new Event('input', { bubbles: true }));
      })()`);
      await sleep(260);
      await auditState(page, cfg, "home-search", "view-home", {
        requireVisible: "!document.getElementById('home-surah-dropdown').classList.contains('hidden') && document.querySelectorAll('#home-surah-dropdown .surah-dd-item').length > 0",
      });
      await page.evaluate(`(() => {
        const input = document.getElementById('home-surah-search');
        input.value = '';
        input.dispatchEvent(new Event('input', { bubbles: true }));
      })()`);
      await sleep(120);

      // Reader surah / ayah range popover
      await gotoView(page, "reader");
      await page.evaluate(`document.getElementById('btn-surah-trigger').click()`);
      await sleep(260);
      await auditState(page, cfg, "reader-range", "view-reader", {
        requireVisible: "!document.getElementById('range-popover').classList.contains('hidden')",
      });
      await page.evaluate(`document.getElementById('btn-close-popover').click()`);
      await sleep(140);

      // Reader results state from a saved history session
      await gotoView(page, "history");
      await page.evaluate(`(() => {
        const btn = document.querySelector('#history-list .btn-view-session');
        if (btn) btn.click();
      })()`);
      await page.waitFor(`!document.getElementById('view-reader').classList.contains('hidden') && !document.getElementById('results-section').classList.contains('hidden')`, 8000, 150);
      await sleep(320);
      await auditState(page, cfg, "reader-results", "view-reader");
      await gotoView(page, "home");

      // Adhkar category reader (long morning dhikr + counter)
      await gotoView(page, "adhkar");
      await page.evaluate(`(() => {
        const card = document.querySelector('#adhkar-grid .adhkar-cat-card[data-cat-id="morning"]');
        if (card) card.click();
      })()`);
      await page.waitFor(`!document.getElementById('adhkar-reader-panel').classList.contains('hidden')`, 8000, 150);
      await sleep(320);
      await auditState(page, cfg, "adhkar-reader", "view-adhkar");
      // Completion state (actual panel markup with a long streak string)
      await page.evaluate(`(() => {
        document.getElementById('adhkar-categories-panel').classList.add('hidden');
        document.getElementById('adhkar-reader-panel').classList.add('hidden');
        const done = document.getElementById('adhkar-complete-panel');
        done.classList.remove('hidden');
        document.getElementById('adhkar-complete-title').textContent = 'أكملت أذكار الصباح ✓';
        document.getElementById('adhkar-complete-streak').textContent = 'سلسلة الالتزام الحالية: ١٢٣ يومًا';
        document.getElementById('adhkar-complete-streak').classList.remove('hidden');
      })()`);
      await sleep(160);
      await auditState(page, cfg, "adhkar-complete", "view-adhkar");
      // Restore categories subview for the next gotoView cycle
      await page.evaluate(`(() => {
        document.getElementById('adhkar-categories-panel').classList.remove('hidden');
        document.getElementById('adhkar-complete-panel').classList.add('hidden');
        document.getElementById('btn-adhkar-back').click();
      })()`);
      await sleep(160);

      // Quran jump sheet + search results
      await gotoView(page, "quran");
      await page.evaluate(`document.getElementById('btn-quran-jump-open').click()`);
      await page.waitFor(`!document.getElementById('quran-jump-sheet').classList.contains('hidden')`, 5000, 120);
      await sleep(260);
      await auditState(page, cfg, "quran-jump", "view-quran");
      await page.evaluate(`(() => {
        const input = document.getElementById('quran-jump-search');
        input.value = 'البقرة';
        input.dispatchEvent(new Event('input', { bubbles: true }));
      })()`);
      await sleep(220);
      await auditState(page, cfg, "quran-jump-search", "view-quran", {
        requireVisible: "!document.getElementById('quran-jump-search-results').classList.contains('hidden') && document.querySelectorAll('#quran-jump-search-results .quran-search-result').length > 0",
        screenshot: false,
      });
      await page.evaluate(`document.querySelectorAll('#quran-jump-sheet [data-quran-sheet-close]').forEach((b) => b.click())`);
      await sleep(160);

      // Quran daily wird summary sheet
      await page.evaluate(`document.getElementById('quran-progress-trigger').click()`);
      await page.waitFor(`!document.getElementById('quran-wird-sheet').classList.contains('hidden')`, 5000, 120);
      await sleep(260);
      await auditState(page, cfg, "quran-wird", "view-quran");
      await page.evaluate(`document.querySelectorAll('#quran-wird-sheet [data-quran-sheet-close]').forEach((b) => b.click())`);
      await sleep(160);

      // Ayah tap actions sheet (8 actions, no tafsir button)
      await page.evaluate(`(() => {
        const ayah = document.querySelector('#quran-page-surahs .quran-ayah');
        if (ayah) ayah.click();
      })()`);
      await page.waitFor(`!document.getElementById('quran-ayah-tap-bar').classList.contains('hidden')`, 5000, 120);
      await sleep(220);
      await auditState(page, cfg, "quran-ayah-actions", "view-quran", {
        requireVisible: "document.querySelectorAll('#quran-ayah-tap-bar .quran-ayah-tap-actions .btn').length === 8",
      });
      // Ayah note sheet
      await page.evaluate(`document.getElementById('btn-ayah-note').click()`);
      await page.waitFor(`!document.getElementById('quran-note-sheet').classList.contains('hidden')`, 8000, 120);
      await sleep(220);
      await auditState(page, cfg, "quran-ayah-note", "view-quran");
      await page.evaluate(`document.querySelectorAll('#quran-note-sheet [data-quran-sheet-close]').forEach((b) => b.click())`);
      await sleep(140);
      await page.evaluate(`document.getElementById('btn-ayah-tap-close').click()`);
      await sleep(140);

      // Saved favorites/notes sheet (bottom nav)
      await page.evaluate(`document.getElementById('btn-qnav-saved').click()`);
      await page.waitFor(`!document.getElementById('quran-saved-sheet').classList.contains('hidden')`, 8000, 120);
      await sleep(220);
      await auditState(page, cfg, "quran-saved", "view-quran");
      await page.evaluate(`document.querySelectorAll('#quran-saved-sheet [data-quran-sheet-close]').forEach((b) => b.click())`);
      await sleep(140);

      // Reader drill mode from mistakes
      await gotoView(page, "mistakes");
      await page.evaluate(`document.getElementById('btn-drill-mistakes').click()`);
      await page.waitFor(`!document.getElementById('view-reader').classList.contains('hidden') && !document.getElementById('drill-banner').classList.contains('hidden')`, 8000, 150);
      await sleep(320);
      await auditState(page, cfg, "reader-drill", "view-reader");
      await gotoView(page, "home");
    }

    // Update banner responsive check at key widths (simulate newer GitHub release).
    if (!quick) {
      await page.evaluate(`(() => {
        window.__mock.releaseTag = "v99.0.0";
        return window.tasmee3Mobile.checkForUpdates();
      })()`);
      await sleep(350);
      for (const p of PORTRAITS) {
        page.width = p.width;
        await page.setViewport(p.width, p.height, 2, true);
        await setRootFontScale(page, 1);
        await setSafeArea(page, baseSafePortrait);
        await sleep(180);
        await gotoView(page, "home");
        const banner = await page.evaluate(`(() => {
          const b = document.getElementById('tasmee3-update-banner');
          if (!b || b.classList.contains('hidden')) return null;
          const r = b.getBoundingClientRect();
          const btns = [...b.querySelectorAll('button')].map((x) => {
            const xr = x.getBoundingClientRect();
            return { text: x.textContent.trim(), w: Math.round(xr.width), h: Math.round(xr.height), right: Math.round(xr.right), left: Math.round(xr.left) };
          });
          return { left: Math.round(r.left), right: Math.round(r.right), top: Math.round(r.top), bottom: Math.round(r.bottom), vw: window.innerWidth, vh: window.innerHeight, btns };
        })()`);
        if (!banner) {
          recordFailure(`banner ${p.name}`, "update banner not shown");
        } else {
          const problems = [];
          if (banner.left < -1 || banner.right > p.width + 1) problems.push("banner outside viewport");
          if (banner.bottom > p.height + 1 || banner.top < 0) problems.push("banner vertically outside viewport");
          if (banner.btns.some((b) => b.w < 43.5 || b.h < 43.5 || b.right > p.width + 1 || b.left < -1)) problems.push("banner buttons too small/outside: " + JSON.stringify(banner.btns));
          if (problems.length) recordFailure(`banner ${p.name}`, problems.join("; ") + " " + JSON.stringify(banner));
          else pass(`banner ${p.name}`, `fits within viewport, buttons>=44px`);
          if (shotsDir) await page.screenshot(path.join(shotsDir, `banner-${p.name}.jpg`));
        }
      }
      // reset banner
      await page.evaluate(`(() => {
        window.__mock.releaseTag = "v${APP_VERSION}";
        const b = document.getElementById('tasmee3-update-banner');
        if (b) b.classList.add('hidden');
      })()`);
    }

    const errors = page.pageErrors().filter(
      (e) => !e.includes("favicon") && !e.includes("Failed to load resource")
    );
    if (errors.length) {
      console.log("[responsive] page errors:", JSON.stringify(errors.slice(0, 5), null, 2));
      recordFailure("pageerrors", errors.slice(0, 3).join(" | "));
    }

    console.log(`\n[responsive] ${failures.length} failure(s)`);
    if (failures.length) {
      const grouped = new Map();
      for (const f of failures) {
        const key = f.scope.replace(/-(font130)/g, "").replace(/^(\d+) (\w+).*/, "$1 $2");
        if (!grouped.has(f.message.slice(0, 160))) grouped.set(f.message.slice(0, 160), []);
        grouped.get(f.message.slice(0, 160)).push(f.scope);
      }
      for (const [msg, scopes] of grouped) {
        console.log(`  - ${msg}\n      @ ${scopes.slice(0, 8).join(", ")}${scopes.length > 8 ? ` (+${scopes.length - 8})` : ""}`);
      }
      process.exitCode = 1;
    }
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
  console.error("[responsive] FAILED:", err.stack || err.message || err);
  process.exit(1);
});
