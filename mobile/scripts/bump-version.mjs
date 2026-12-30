#!/usr/bin/env node
/**
 * Bump the app version for a new release.
 *
 * Usage:
 *   node scripts/bump-version.mjs patch|minor|major
 *   node scripts/bump-version.mjs 1.2.0
 *
 * Updates mobile/package.json:
 *   - version (semver)
 *   - tasmee3.androidVersionCode (always +1 so Android accepts an in-place update)
 *   - tasmee3.iosBuildNumber (matches the new Android versionCode unless set)
 *
 * Then run `npm run sync` (or `npm run release:android`) so the generated web
 * bundle, Android Gradle config, and iOS project all pick up the new version.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const mobileDir = path.resolve(__dirname, "..");
const pkgPath = path.join(mobileDir, "package.json");

function parseSemver(value) {
  const match = /^(\d+)\.(\d+)\.(\d+)$/.exec(String(value || "").trim());
  if (!match) return null;
  return match.slice(1, 4).map((part) => Number.parseInt(part, 10));
}

function bumpSemver(current, kind) {
  if (kind === "major") return `${current[0] + 1}.0.0`;
  if (kind === "minor") return `${current[0]}.${current[1] + 1}.0`;
  if (kind === "patch") return `${current[0]}.${current[1]}.${current[2] + 1}`;
  return null;
}

const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
const currentVersion = parseSemver(pkg.version);
if (!currentVersion) {
  throw new Error(`Invalid current version in package.json: ${pkg.version}`);
}

const arg = (process.argv[2] || "").trim().toLowerCase();
if (!arg) {
  throw new Error("Usage: node scripts/bump-version.mjs patch|minor|major|<semver>");
}

let nextVersion;
if (["patch", "minor", "major"].includes(arg)) {
  nextVersion = bumpSemver(currentVersion, arg);
} else {
  const explicit = parseSemver(arg);
  if (!explicit) {
    throw new Error(`Invalid version argument: ${arg}`);
  }
  const cmp =
    explicit[0] - currentVersion[0] ||
    explicit[1] - currentVersion[1] ||
    explicit[2] - currentVersion[2];
  if (cmp <= 0) {
    throw new Error(`New version ${arg} must be greater than current ${pkg.version}.`);
  }
  nextVersion = arg;
}

const tasmee3 = pkg.tasmee3 && typeof pkg.tasmee3 === "object" ? pkg.tasmee3 : {};
const currentCode = Number(tasmee3.androidVersionCode || 1);
const nextCode = currentCode + 1;
pkg.version = nextVersion;
pkg.tasmee3 = {
  ...tasmee3,
  androidVersionCode: nextCode,
  iosBuildNumber: nextCode,
};
fs.writeFileSync(pkgPath, `${JSON.stringify(pkg, null, 2)}\n`);

console.log(
  `[bump-version] ${pkg.version} (versionCode ${nextCode}). ` +
    "Run `npm run sync` or `npm run release:android` next, and use tag `v" +
    pkg.version +
    "` for the GitHub Release."
);
