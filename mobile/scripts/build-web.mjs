#!/usr/bin/env node
/**
 * Builds the offline Capacitor web bundle in mobile/www.
 *
 * Sources:
 *   - tasmee3/static             existing SPA (UI/brand/fonts)
 *   - mobile/src/www             mobile-only CSS/JS shell
 *   - mobile/src/py              in-browser Python runtime/bootstrap
 *   - tasmee3 + python_vendor    FastAPI app packaged into app.zip
 *   - node_modules/pyodide       Pyodide 0.28.3 runtime + minimal required wheels
 *   - Golden Quran model.tsm     unmodified CC BY-SA 4.0 weights + word_spans.json + tokens.txt
 *   - Golden attribution files   NOTICE, MODEL_LICENSE.md, CC-BY-SA-4.0.txt, ATTRIBUTION.md
 *
 * Nothing in www/ is committed; it is generated reproducibly by this script.
 */
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import crypto from "node:crypto";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const mobileDir = path.resolve(__dirname, "..");
const repoRoot = path.resolve(mobileDir, "..");
const wwwDir = path.join(mobileDir, "www");
const cacheDir = path.join(mobileDir, ".cache");
const pyodideSrc = path.join(mobileDir, "node_modules", "pyodide");
const packageJson = JSON.parse(
  fs.readFileSync(path.join(mobileDir, "package.json"), "utf8")
);
const APP_VERSION = String(packageJson.version || "1.1.0");

const PYODIDE_VERSION = "0.28.3";
// Golden Quran Tasmee Engine v0.8.1 (commit 893b2f7b7064dda9589653cbb3ae188a8e8b6853)
const MODEL_FILENAME = "model.tsm";
const MODEL_SIZE = 24594952;
const MODEL_SHA256 = "5ffe9f58cff84f2013611c6b760b67191c968f959b7104565f340abfe138994c";

const PYODIDE_CORE_FILES = [
  // Served as .js (not .mjs): Capacitor's iOS asset handler has no MIME entry
  // for .mjs and WKWebView refuses to import a module served as octet-stream.
  ["pyodide.mjs", "pyodide.js"],
  ["pyodide.asm.js", "pyodide.asm.js"],
  ["pyodide.asm.wasm", "pyodide.asm.wasm"],
  ["python_stdlib.zip", "python_stdlib.zip"],
  ["pyodide-lock.json", "pyodide-lock.json"],
];

// Minimal lock keys needed by the in-browser FastAPI + SQLite + Quran/Adhkar app.
// Network/TLS wheels (ssl, libopenssl, httpx, httpcore, h11, certifi) are omitted
// because /api/listen runs directly in JS and model.tsm is bundled offline.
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

function log(msg) {
  console.log(`[build-web] ${msg}`);
}

function fail(msg) {
  console.error(`[build-web] ERROR: ${msg}`);
  process.exit(1);
}

function sha256File(file) {
  return new Promise((resolve, reject) => {
    const hash = crypto.createHash("sha256");
    const stream = fs.createReadStream(file);
    stream.on("error", reject);
    stream.on("data", (chunk) => hash.update(chunk));
    stream.on("end", () => resolve(hash.digest("hex")));
  });
}

async function downloadToFile(url, dest) {
  const res = await fetch(url, { redirect: "follow" });
  if (!res.ok) throw new Error(`HTTP ${res.status} for ${url}`);
  const buf = Buffer.from(await res.arrayBuffer());
  fs.mkdirSync(path.dirname(dest), { recursive: true });
  const tmp = `${dest}.tmp-${process.pid}`;
  fs.writeFileSync(tmp, buf);
  fs.renameSync(tmp, dest);
}

async function ensurePyodideWheel(fileName) {
  const fromNodeModules = path.join(pyodideSrc, fileName);
  if (fs.existsSync(fromNodeModules)) return fromNodeModules;
  const cached = path.join(cacheDir, "pyodide-wheels", fileName);
  if (fs.existsSync(cached)) return cached;
  const url = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/${fileName}`;
  log(`fetching missing Pyodide wheel: ${fileName}`);
  await downloadToFile(url, cached);
  return cached;
}

function copyDirSync(src, dest, filter = () => true) {
  fs.cpSync(src, dest, { recursive: true, filter: (source) => filter(source) });
}

function buildAppZip(wwwPyodideDir) {
  const stage = path.join(cacheDir, "appzip");
  fs.rmSync(stage, { recursive: true, force: true });
  fs.mkdirSync(path.join(stage, "tasmee3"), { recursive: true });

  const pkgSrc = path.join(repoRoot, "tasmee3");
  copyDirSync(pkgSrc, path.join(stage, "tasmee3"), (source) => {
    const rel = path.relative(pkgSrc, source);
    if (!rel) return true;
    const parts = rel.split(path.sep);
    if (parts.includes("__pycache__")) return false;
    if (parts[0] === "static") return false;
    // Exclude native C sources & compiled desktop .so from Pyodide app.zip
    if (parts[0] === "golden") return false;
    // word_spans.json is bundled once under www/models/ for the native plugin
    if (parts[0] === "data" && parts[1] === "word_spans.json") return false;
    if (source.endsWith(".pyc") || source.endsWith(".so")) return false;
    return true;
  });

  const vendorSrc = path.join(mobileDir, "python_vendor");
  copyDirSync(vendorSrc, path.join(stage, "tasmee3", "vendor"), (source) => {
    if (source.endsWith("__pycache__")) return false;
    if (source.endsWith(".pyc")) return false;
    return true;
  });

  // Bundle build-time QuranEnc tafsir SQLite (gz, ~1.38 MB) if built locally; never committed to git.
  const tafsirGz = path.join(repoRoot, "build", "tafsir_quranenc.sqlite.gz");
  if (fs.existsSync(tafsirGz)) {
    const destDir = path.join(stage, "tasmee3", "data");
    fs.mkdirSync(destDir, { recursive: true });
    fs.copyFileSync(tafsirGz, path.join(destDir, "tafsir_quranenc.sqlite.gz"));
    log("bundled build-time QuranEnc tafsir_quranenc.sqlite.gz into app.zip");
  }

  const zipPath = path.join(wwwPyodideDir, "app.zip");
  try {
    execFileSync("zip", ["-q", "-r", "-X", zipPath, "."], { cwd: stage, stdio: "inherit" });
  } catch (err) {
    fail(`zip failed (is the 'zip' command installed?): ${err.message}`);
  }
  return zipPath;
}

function findModelSource() {
  const envPath = process.env.TASMEE3_MODEL_SOURCE;
  const candidates = [];
  if (envPath) candidates.push(envPath);
  const cacheBase = process.env.XDG_CACHE_HOME
    ? path.join(process.env.XDG_CACHE_HOME, "tasmee3", "models")
    : path.join(os.homedir(), ".cache", "tasmee3", "models");
  candidates.push(path.join(cacheBase, MODEL_FILENAME));
  candidates.push(path.join(repoRoot, "build", "models", MODEL_FILENAME));
  candidates.push(path.join(repoRoot, "mobile", ".cache", "models", MODEL_FILENAME));
  candidates.push("/tmp/opencode/golden-tasmee/Sources/TasmeeEngine/Model/tasmee/model.tsm");
  // Also check installed tasmee Python wheel in .venv
  const venvSp = path.join(repoRoot, ".venv", "lib");
  if (fs.existsSync(venvSp)) {
    for (const pyDir of fs.readdirSync(venvSp)) {
      candidates.push(path.join(venvSp, pyDir, "site-packages", "tasmee", "data", MODEL_FILENAME));
    }
  }
  for (const c of candidates) {
    if (fs.existsSync(c) && fs.statSync(c).size === MODEL_SIZE) return c;
  }
  return null;
}

function rewriteIndexHtml() {
  const srcPath = path.join(repoRoot, "tasmee3", "static", "index.html");
  let html = fs.readFileSync(srcPath, "utf8");

  const viewportRe = /<meta\s+name="viewport"\s+content="[^"]*"\s*\/?>/;
  if (!viewportRe.test(html)) fail("viewport meta not found in index.html");
  html = html.replace(
    viewportRe,
    '<meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />'
  );

  const headInject = `
  <meta name="theme-color" content="#fbf8f3" media="(prefers-color-scheme: light)" />
  <meta name="theme-color" content="#16120f" media="(prefers-color-scheme: dark)" />
  <meta name="color-scheme" content="light dark" />
  <meta name="mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-capable" content="yes" />
  <meta name="apple-mobile-web-app-status-bar-style" content="default" />
  <meta name="apple-mobile-web-app-title" content="Same3 (سمع)" />
  <meta name="format-detection" content="telephone=no" />
  <link rel="stylesheet" href="/static/mobile/mobile.css" />
`;
  html = html.replace("</head>", `${headInject}</head>`);

  const overlay = `
  <!-- Mobile native bootstrap overlay (removed from layout once offline engine is ready) -->
  <div id="tasmee3-boot-overlay" class="m-boot-overlay" role="status" aria-live="polite">
    <div class="m-boot-card">
      <div class="m-boot-glow" aria-hidden="true"></div>
      <img class="m-boot-icon" src="/static/brand/app-icon.png" alt="" width="112" height="112" />
      <h1 class="m-boot-title">سمّع</h1>
      <p class="m-boot-subtitle">مصحف التسميع الشخصي</p>
      <div class="m-boot-progress" aria-hidden="true"><span id="tasmee3-boot-bar"></span></div>
      <p id="tasmee3-boot-status" class="m-boot-status">جارٍ تشغيل المحرك الصوتي...</p>
      <div id="tasmee3-boot-error" class="m-boot-error hidden">
        <p id="tasmee3-boot-error-text"></p>
        <button id="tasmee3-boot-retry" class="m-boot-retry" type="button">إعادة المحاولة</button>
      </div>
    </div>
  </div>
`;
  html = html.replace(/<html([^>]*)>/i, (m, attrs) => {
    if (/\bclass=/.test(attrs))
      return `<html${attrs.replace(/class=(["'])(.*?)\1/, (cm, q, val) => `class=${q}${val} m-booting${q}`)}>`;
    return `<html${attrs} class="m-booting">`;
  });

  const bodyOpenRe = /<body[^>]*>/i;
  if (!bodyOpenRe.test(html)) fail("body tag not found in index.html");
  html = html.replace(bodyOpenRe, (m) => `${m}${overlay}`);

  const appScript = '<script src="/static/app.js"></script>';
  if (!html.includes(appScript)) fail("app.js script tag not found in index.html");
  html = html.replace(
    appScript,
    `<script>window.__TASMEE3_MOBILE__ = true; window.__TASMEE3_MOBILE_VERSION__ = "${APP_VERSION}";</script>
  <script src="/static/mobile/bootstrap.js"></script>`
  );

  fs.writeFileSync(path.join(wwwDir, "index.html"), html, "utf8");
}

async function main() {
  if (!fs.existsSync(pyodideSrc)) {
    fail("node_modules/pyodide is missing. Run `npm install` inside mobile/ first.");
  }
  const installedPyodideVersion = JSON.parse(
    fs.readFileSync(path.join(pyodideSrc, "package.json"), "utf8")
  ).version;
  if (installedPyodideVersion !== PYODIDE_VERSION) {
    log(`warning: pyodide package is ${installedPyodideVersion}, expected ${PYODIDE_VERSION}`);
  }

  log("cleaning www/");
  fs.rmSync(wwwDir, { recursive: true, force: true });
  fs.mkdirSync(path.join(wwwDir, "pyodide"), { recursive: true });
  fs.mkdirSync(path.join(wwwDir, "models"), { recursive: true });
  fs.mkdirSync(path.join(wwwDir, "licenses"), { recursive: true });
  fs.mkdirSync(path.join(wwwDir, "static", "mobile"), { recursive: true });

  log("copying static SPA assets");
  copyDirSync(path.join(repoRoot, "tasmee3", "static"), path.join(wwwDir, "static"));

  log("copying mobile shell assets");
  copyDirSync(path.join(mobileDir, "src", "www"), path.join(wwwDir, "static", "mobile"));
  fs.copyFileSync(
    path.join(mobileDir, "src", "py", "mobile_runtime.py"),
    path.join(wwwDir, "mobile_runtime.py")
  );

  log("rewriting index.html");
  rewriteIndexHtml();

  log("copying Pyodide runtime files");
  for (const entry of PYODIDE_CORE_FILES) {
    const [sourceName, targetName] = Array.isArray(entry) ? entry : [entry, entry];
    const src = path.join(pyodideSrc, sourceName);
    if (!fs.existsSync(src)) fail(`Pyodide core file missing: ${sourceName}`);
    fs.copyFileSync(src, path.join(wwwDir, "pyodide", targetName));
  }

  log("copying Pyodide wheels (offline)");
  const lock = JSON.parse(
    fs.readFileSync(path.join(pyodideSrc, "pyodide-lock.json"), "utf8")
  );
  for (const pkg of PYODIDE_PACKAGES) {
    const entry = lock.packages[pkg];
    if (!entry) fail(`Pyodide lock is missing package: ${pkg}`);
    const wheelPath = await ensurePyodideWheel(entry.file_name);
    fs.copyFileSync(wheelPath, path.join(wwwDir, "pyodide", entry.file_name));
  }

  log("packaging Python app into pyodide/app.zip");
  buildAppZip(path.join(wwwDir, "pyodide"));

  log("bundling unmodified Golden Quran model.tsm + word_spans.json + tokens.txt");
  const modelSource = findModelSource();
  if (!modelSource) {
    fail(
      `Model ${MODEL_FILENAME} not found. Run \`python -m tasmee3 --download-model\`, ` +
        `or set TASMEE3_MODEL_SOURCE=/path/to/${MODEL_FILENAME}.`
    );
  }
  const modelHash = await sha256File(modelSource);
  if (modelHash !== MODEL_SHA256) {
    fail(`Model checksum mismatch for ${modelSource}: ${modelHash}`);
  }
  fs.copyFileSync(modelSource, path.join(wwwDir, "models", MODEL_FILENAME));

  const spansSrc = path.join(repoRoot, "tasmee3", "data", "word_spans.json");
  const tokensSrc = path.join(repoRoot, "tasmee3", "data", "tokens.txt");
  if (!fs.existsSync(spansSrc)) fail(`Missing ${spansSrc}`);
  if (!fs.existsSync(tokensSrc)) fail(`Missing ${tokensSrc}`);
  fs.copyFileSync(spansSrc, path.join(wwwDir, "models", "word_spans.json"));
  fs.copyFileSync(tokensSrc, path.join(wwwDir, "models", "tokens.txt"));

  log("bundling Golden Quran CC BY-SA 4.0 attribution & licence files");
  const licensesSrc = path.join(repoRoot, "tasmee3", "data", "licenses");
  for (const fname of [
    "TasmeeEngine-NOTICE.txt",
    "TasmeeEngine-MODEL_LICENSE.md",
    "CC-BY-SA-4.0.txt",
  ]) {
    const src = path.join(licensesSrc, fname);
    if (!fs.existsSync(src)) fail(`Missing required attribution file: ${src}`);
    fs.copyFileSync(src, path.join(wwwDir, "licenses", fname));
  }
  fs.copyFileSync(
    path.join(repoRoot, "tasmee3", "data", "ATTRIBUTION.md"),
    path.join(wwwDir, "licenses", "ATTRIBUTION.md")
  );
  fs.writeFileSync(
    path.join(wwwDir, "models", "model.tsm.sha256"),
    `${MODEL_SHA256}  model.tsm\n`,
    "utf8"
  );

  const total = execFileSync("du", ["-sh", wwwDir], { encoding: "utf8" }).split(/\s+/)[0];
  log(`done — www/ is ${total}`);
  log("next: npx cap sync android (or npm run sync:android)");
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
