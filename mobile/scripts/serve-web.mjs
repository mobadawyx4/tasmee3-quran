#!/usr/bin/env node
/**
 * Static server for the generated mobile web bundle (mobile/www).
 * Used for headless Chrome smoke tests and for quick browser previews.
 */
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const mobileDir = path.resolve(__dirname, "..");
const rootDir = process.env.TASMEE3_WWW_DIR
  ? path.resolve(process.env.TASMEE3_WWW_DIR)
  : path.join(mobileDir, "www");
const port = Number(process.env.PORT || process.argv[2] || 4173);
const host = process.env.HOST || "127.0.0.1";

const MIME = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".webmanifest": "application/manifest+json; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".jpg": "image/jpeg",
  ".jpeg": "image/jpeg",
  ".webp": "image/webp",
  ".ico": "image/x-icon",
  ".wasm": "application/wasm",
  ".bin": "application/octet-stream",
  ".zip": "application/zip",
  ".whl": "application/octet-stream",
  ".py": "text/x-python; charset=utf-8",
  ".woff2": "font/woff2",
  ".woff": "font/woff",
  ".ttf": "font/ttf",
  ".otf": "font/otf",
  ".mp3": "audio/mpeg",
  ".wav": "audio/wav",
  ".txt": "text/plain; charset=utf-8",
};

export function createStaticServer(root = rootDir) {
  return http.createServer((req, res) => {
    try {
      const url = new URL(req.url || "/", "http://localhost");
      let rel = decodeURIComponent(url.pathname);
      if (rel === "/") rel = "/index.html";
      const target = path.resolve(root, "." + rel);
      if (!target.startsWith(root)) {
        res.writeHead(403);
        res.end("Forbidden");
        return;
      }
      if (!fs.existsSync(target) || !fs.statSync(target).isFile()) {
        res.writeHead(404, { "content-type": "text/plain; charset=utf-8" });
        res.end("Not found");
        return;
      }
      const stat = fs.statSync(target);
      const type = MIME[path.extname(target).toLowerCase()] || "application/octet-stream";
      const headers = {
        "content-type": type,
        "cache-control": "no-store",
        "accept-ranges": "bytes",
      };
      const range = req.headers.range;
      if (range) {
        const m = /^bytes=(\d*)-(\d*)$/.exec(range);
        if (m) {
          const start = m[1] ? Number(m[1]) : 0;
          const end = m[2] ? Math.min(stat.size - 1, Number(m[2])) : stat.size - 1;
          if (start <= end && start < stat.size) {
            res.writeHead(206, {
              ...headers,
              "content-range": `bytes ${start}-${end}/${stat.size}`,
              "content-length": end - start + 1,
            });
            fs.createReadStream(target, { start, end }).pipe(res);
            return;
          }
        }
      }
      res.writeHead(200, { ...headers, "content-length": stat.size });
      if (req.method === "HEAD") {
        res.end();
        return;
      }
      fs.createReadStream(target).pipe(res);
    } catch (err) {
      res.writeHead(500);
      res.end(String(err));
    }
  });
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === __filename;
if (isMain) {
  if (!fs.existsSync(path.join(rootDir, "index.html"))) {
    console.error(`No index.html in ${rootDir}. Run \`npm run build:web\` first.`);
    process.exit(1);
  }
  const server = createStaticServer(rootDir);
  server.listen(port, host, () => {
    console.log(`Serving ${rootDir} at http://${host}:${port}/`);
  });
}
