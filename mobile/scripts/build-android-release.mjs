#!/usr/bin/env node
/**
 * Build a signed, shareable Android release APK + AAB for GitHub Releases / Play.
 *
 * Requirements:
 *   - mobile/android/keystore.properties (gitignored) with the same release key
 *     used for all published versions, OR TASMEE3_KEYSTORE_FILE +
 *     TASMEE3_KEYSTORE_PASSWORD + TASMEE3_KEY_ALIAS + TASMEE3_KEY_PASSWORD.
 *   - ANDROID_HOME / ANDROID_SDK_ROOT and JAVA_HOME (21) available to Gradle.
 *
 * Steps:
 *   1. Rebuild the web bundle and sync Capacitor Android so version + assets match.
 *   2. Apply native assets/permissions/Info.plist/version numbers.
 *   3. Gradle assembleRelease + bundleRelease.
 *   4. Copy signed outputs into mobile/builds/ with stable names.
 */
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const mobileDir = path.resolve(__dirname, "..");
const androidDir = path.join(mobileDir, "android");
const buildsDir = path.join(mobileDir, "builds");

function run(command, args, options = {}) {
  const result = spawnSync(command, args, {
    stdio: "inherit",
    cwd: mobileDir,
    env: process.env,
    ...options,
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    throw new Error(`${command} ${args.join(" ")} failed with exit code ${result.status}`);
  }
}

function runNode(scriptRelative, extraArgs = []) {
  run(process.execPath, [path.join(mobileDir, scriptRelative), ...extraArgs]);
}

function sha256(filePath) {
  const hash = crypto.createHash("sha256");
  hash.update(fs.readFileSync(filePath));
  return hash.digest("hex");
}

function main() {
  const pkgPath = path.join(mobileDir, "package.json");
  const pkg = JSON.parse(fs.readFileSync(pkgPath, "utf8"));
  const versionName = String(pkg.version || "");
  let versionCode = Number((pkg.tasmee3 && pkg.tasmee3.androidVersionCode) || 1);
  if (!versionName || !Number.isInteger(versionCode) || versionCode < 1) {
    throw new Error("package.json must contain a valid version and tasmee3.androidVersionCode.");
  }
  const skipCodeBump = process.argv.includes("--no-bump-code");
  if (!skipCodeBump) {
    versionCode += 1;
    pkg.tasmee3 = pkg.tasmee3 || {};
    pkg.tasmee3.androidVersionCode = versionCode;
    pkg.tasmee3.iosBuildNumber = Math.max(Number(pkg.tasmee3.iosBuildNumber || 0), versionCode);
    fs.writeFileSync(pkgPath, JSON.stringify(pkg, null, 2) + "\n", "utf8");
    console.log(`[release] Auto-incremented versionCode -> ${versionCode} (use --no-bump-code to skip)`);
  }

  const keystoreProps = path.join(androidDir, "keystore.properties");
  const hasFileConfig = fs.existsSync(keystoreProps);
  const envKeystore = process.env.TASMEE3_KEYSTORE_FILE;
  if (!hasFileConfig && !(envKeystore && envKeystore.trim())) {
    throw new Error(
      "Release signing is not configured. Create mobile/android/keystore.properties " +
        "(see mobile/README.md — Keystore handling) or set TASMEE3_KEYSTORE_FILE / " +
        "TASMEE3_KEYSTORE_PASSWORD / TASMEE3_KEY_ALIAS / TASMEE3_KEY_PASSWORD."
    );
  }

  console.log(`[release] Building Tasmee3 ${versionName} (versionCode ${versionCode})`);
  runNode("scripts/build-web.mjs");
  if (fs.existsSync(path.join(mobileDir, "scripts", "generate-assets.py"))) {
    const python = process.env.PYTHON || "python3";
    run(python, [path.join(mobileDir, "scripts", "generate-assets.py")]);
  }
  run(process.execPath, [
    path.join(mobileDir, "node_modules", "@capacitor", "cli", "bin", "capacitor"),
    "sync",
    "android",
  ]);
  runNode("scripts/apply-native.mjs");

  const gradlew = path.join(androidDir, process.platform === "win32" ? "gradlew.bat" : "gradlew");
  run(gradlew, [":app:assembleRelease", ":app:bundleRelease"], {
    cwd: androidDir,
  });

  const apkSrc = path.join(androidDir, "app", "build", "outputs", "apk", "release", "app-release.apk");
  const aabSrc = path.join(
    androidDir,
    "app",
    "build",
    "outputs",
    "bundle",
    "release",
    "app-release.aab"
  );
  for (const artifact of [apkSrc, aabSrc]) {
    if (!fs.existsSync(artifact)) {
      throw new Error(`Expected build output is missing: ${artifact}`);
    }
  }

  fs.mkdirSync(buildsDir, { recursive: true });
  const apkDest = path.join(buildsDir, "Tasmee3-Android.apk");
  const aabDest = path.join(buildsDir, "Tasmee3-Android.aab");
  fs.copyFileSync(apkSrc, apkDest);
  fs.copyFileSync(aabSrc, aabDest);

  const apkSize = fs.statSync(apkDest).size;
  console.log("");
  console.log(`[release] APK: ${apkDest}`);
  console.log(`[release]   versionName=${versionName} versionCode=${versionCode}`);
  console.log(`[release]   size=${apkSize} bytes (${(apkSize / (1024 * 1024)).toFixed(1)} MiB)`);
  console.log(`[release]   sha256=${sha256(apkDest)}`);
  console.log(`[release] AAB: ${aabDest}`);
  console.log(
    `[release] Next: git tag v${versionName}; gh release create v${versionName} ` +
      `"${apkDest}"#Tasmee3-Android.apk --title "Tasmee3 v${versionName}" --notes-file <notes>`
  );
}

main();
