#!/usr/bin/env node
/**
 * Applies branded native assets and required platform settings to the
 * Capacitor Android and iOS projects. Idempotent: safe to run after every
 * `npx cap sync`.
 *
 *   node scripts/apply-native.mjs
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const mobileDir = path.resolve(__dirname, "..");
const generatedDir = path.join(mobileDir, "assets", "generated");

const androidRes = path.join(mobileDir, "android", "app", "src", "main", "res");
const androidManifest = path.join(
  mobileDir,
  "android",
  "app",
  "src",
  "main",
  "AndroidManifest.xml"
);
const androidStrings = path.join(androidRes, "values", "strings.xml");
const iosAssets = path.join(
  mobileDir,
  "ios",
  "App",
  "App",
  "Assets.xcassets"
);
const iosPlist = path.join(mobileDir, "ios", "App", "App", "Info.plist");

const ANDROID_PERMISSIONS = [
  "android.permission.INTERNET",
  "android.permission.ACCESS_NETWORK_STATE",
  "android.permission.RECORD_AUDIO",
  "android.permission.MODIFY_AUDIO_SETTINGS",
  "android.permission.FOREGROUND_SERVICE",
  "android.permission.FOREGROUND_SERVICE_MEDIA_PLAYBACK",
  "android.permission.WAKE_LOCK",
  "android.permission.POST_NOTIFICATIONS",
  "android.permission.SCHEDULE_EXACT_ALARM",
  "android.permission.RECEIVE_BOOT_COMPLETED",
  "android.permission.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
];

function assertExists(target, label) {
  if (!fs.existsSync(target)) {
    throw new Error(`Missing ${label}: ${target}`);
  }
}

function copyDir(src, dest) {
  fs.mkdirSync(dest, { recursive: true });
  for (const entry of fs.readdirSync(src, { withFileTypes: true })) {
    const from = path.join(src, entry.name);
    const to = path.join(dest, entry.name);
    if (entry.isDirectory()) {
      copyDir(from, to);
    } else {
      fs.copyFileSync(from, to);
    }
  }
}

function applyAndroidAssets() {
  const resDir = path.join(generatedDir, "android", "res");
  assertExists(resDir, "generated Android resources");
  copyDir(resDir, androidRes);

  // Capacitor template leftovers are not referenced once the adaptive icon and
  // branded foreground/background are installed.
  for (const rel of [
    "drawable/ic_launcher_background.xml",
    "drawable-v24/ic_launcher_foreground.xml",
  ]) {
    fs.rmSync(path.join(androidRes, rel), { force: true });
  }
  fs.rmSync(path.join(androidRes, "drawable-v24"), { recursive: true, force: true });

  // Keep the Android 12+ adaptive icon XML pointed at the generated background
  // color and foreground mipmap.
  const adaptiveDir = path.join(androidRes, "mipmap-anydpi-v26");
  fs.mkdirSync(adaptiveDir, { recursive: true });
  const adaptiveIcon = `<?xml version="1.0" encoding="utf-8"?>
<adaptive-icon xmlns:android="http://schemas.android.com/apk/res/android">
    <background android:drawable="@color/ic_launcher_background"/>
    <foreground android:drawable="@mipmap/ic_launcher_foreground"/>
</adaptive-icon>
`;
  fs.writeFileSync(path.join(adaptiveDir, "ic_launcher.xml"), adaptiveIcon);
  fs.writeFileSync(path.join(adaptiveDir, "ic_launcher_round.xml"), adaptiveIcon);
}

function applyAndroidManifest() {
  assertExists(androidManifest, "AndroidManifest.xml");
  let xml = fs.readFileSync(androidManifest, "utf8");

  // Normalize: remove any earlier lines for the permissions we manage, then
  // insert one canonical block so ordering changes never duplicate entries.
  for (const permission of ANDROID_PERMISSIONS) {
    const escaped = permission.replace(/\./g, "\\.");
    xml = xml.replace(
      new RegExp(
        `^[ \\t]*<uses-permission\\s+android:name="${escaped}"\\s*/>[ \\t]*\\r?\\n`,
        "gm"
      ),
      ""
    );
  }
  xml = xml.replace(
    /^[ \t]*<uses-feature\s+android:name="android\.hardware\.microphone"[^>]*\/>[ \t]*\r?\n/gm,
    ""
  );
  xml = xml.replace(
    /^[ \t]*<!-- Audio recording, background playback and offline\/online recitation audio -->[ \t]*\r?\n/gm,
    ""
  );

  // Collapse accumulated blank lines right after <manifest ...> so repeated
  // runs stay byte-identical.
  xml = xml.replace(/(<manifest\b[^>]*>)(?:[ \t]*\r?\n)+/, "$1\n");

  const permissionBlock = ANDROID_PERMISSIONS.map(
    (permission) => `    <uses-permission android:name="${permission}" />`
  ).join("\n");
  const featureBlock =
    '    <uses-feature android:name="android.hardware.microphone" android:required="false" />';
  xml = xml.replace(
    /(<manifest\b[^>]*>\s*\r?\n)/,
    `$1\n    <!-- Audio recording, background playback and offline local audio and cached recitation -->\n${permissionBlock}\n${featureBlock}\n`
  );

  // Application flags: largeHeap helps Pyodide + SQLite in the WebView, and
  // OnBackInvokedCallback keeps Android 13+ predictive back working with
  // Capacitor's App backButton bridge.
  if (!anchorHas(xml, "<application", "android:largeHeap")) {
    xml = xml.replace(
      /<application\b/,
      '<application\n        android:largeHeap="true"'
    );
  }
  if (!anchorHas(xml, "<application", "android:enableOnBackInvokedCallback")) {
    xml = xml.replace(
      /<application\b/,
      '<application\n        android:enableOnBackInvokedCallback="true"'
    );
  }

  fs.writeFileSync(androidManifest, xml);

  // Exact display name requested for the native launcher.
  if (fs.existsSync(androidStrings)) {
    let strings = fs.readFileSync(androidStrings, "utf8");
    strings = strings.replace(
      /(<string name="app_name">)[^<]*(<\/string>)/,
      '$1Same3 (سمع)$2'
    );
    strings = strings.replace(
      /(<string name="title_activity_main">)[^<]*(<\/string>)/,
      '$1Same3 (سمع)$2'
    );
    fs.writeFileSync(androidStrings, strings);
  }
}

/** True when the opening tag starting at `tag` already contains `attr`. */
function anchorHas(xml, tag, attr) {
  const start = xml.indexOf(tag);
  if (start === -1) return false;
  const end = xml.indexOf(">", start);
  return xml.slice(start, end === -1 ? undefined : end).includes(attr);
}

function applyIosAssets() {
  const appIcon = path.join(generatedDir, "ios", "AppIcon-512@2x.png");
  const splashDir = path.join(generatedDir, "ios", "splash");
  assertExists(appIcon, "generated iOS app icon");
  assertExists(splashDir, "generated iOS splash screens");

  const iconSet = path.join(iosAssets, "AppIcon.appiconset");
  fs.mkdirSync(iconSet, { recursive: true });
  fs.copyFileSync(appIcon, path.join(iconSet, "AppIcon-512@2x.png"));

  const splashSet = path.join(iosAssets, "Splash.imageset");
  fs.mkdirSync(splashSet, { recursive: true });
  for (const name of [
    "splash-2732x2732.png",
    "splash-2732x2732-1.png",
    "splash-2732x2732-2.png",
  ]) {
    fs.copyFileSync(path.join(splashDir, name), path.join(splashSet, name));
  }
}

function plistInsert(xml, snippet) {
  // Insert before the closing root dict (last </dict> followed by </plist>).
  const idx = xml.lastIndexOf("</dict>");
  if (idx === -1) throw new Error("Info.plist has no closing </dict>");
  return xml.slice(0, idx) + snippet + xml.slice(idx);
}

function applyIosPlist() {
  assertExists(iosPlist, "Info.plist");
  let xml = fs.readFileSync(iosPlist, "utf8");

  const microphoneDescription = "يحتاج التطبيق إلى الميكروفون لتسجيل تلاوتك وفحصها محلياً على جهازك دون إنترنت.";
  if (!xml.includes("<key>NSMicrophoneUsageDescription</key>")) {
    xml = plistInsert(
      xml,
      `\t<key>NSMicrophoneUsageDescription</key>\n\t<string>${microphoneDescription}</string>\n`
    );
  } else {
    xml = xml.replace(
      /(<key>NSMicrophoneUsageDescription<\/key>\s*<string>)[^<]*(<\/string>)/,
      `$1${microphoneDescription}$2`
    );
  }

  if (!xml.includes("<key>UIBackgroundModes</key>")) {
    xml = plistInsert(
      xml,
      "\t<key>UIBackgroundModes</key>\n\t<array>\n\t\t<string>audio</string>\n\t</array>\n"
    );
  }

  if (!xml.includes("<key>ITSAppUsesNonExemptEncryption</key>")) {
    xml = plistInsert(
      xml,
      "\t<key>ITSAppUsesNonExemptEncryption</key>\n\t<false/>\n"
    );
  }

  if (!xml.includes("<key>CFBundleLocalizations</key>")) {
    xml = plistInsert(
      xml,
      "\t<key>CFBundleLocalizations</key>\n\t<array>\n\t\t<string>ar</string>\n\t\t<string>en</string>\n\t</array>\n"
    );
  }

  // The Capacitor template still requires the obsolete armv7 capability; the
  // whisper.cpp binary and iOS 16 deployment target are arm64-only.
  xml = xml.replace(
    /(<key>UIRequiredDeviceCapabilities<\/key>\s*<array>\s*<string>)armv7(<\/string>)/,
    "$1arm64$2"
  );

  fs.writeFileSync(iosPlist, xml);
}

function applyVersions(pkg) {
  const versionName = String(pkg.version || "1.0.0");
  const versionCode = Number((pkg.tasmee3 && pkg.tasmee3.androidVersionCode) || 1);
  if (!Number.isInteger(versionCode) || versionCode < 1) {
    throw new Error("package.json tasmee3.androidVersionCode must be a positive integer.");
  }

  const gradlePath = path.join(mobileDir, "android", "app", "build.gradle");
  assertExists(gradlePath, "android/app/build.gradle");
  let gradle = fs.readFileSync(gradlePath, "utf8");
  if (!/versionCode\s+\d+/.test(gradle) || !/versionName\s+"[^"]*"/.test(gradle)) {
    throw new Error("Could not find versionCode/versionName in android/app/build.gradle.");
  }
  gradle = gradle.replace(/versionCode\s+\d+/, `versionCode ${versionCode}`);
  gradle = gradle.replace(/versionName\s+"[^"]*"/, `versionName "${versionName}"`);
  fs.writeFileSync(gradlePath, gradle);

  // Keep iOS marketing/build versions in step with package.json as well.
  const pbxPath = path.join(
    mobileDir,
    "ios",
    "App",
    "App.xcodeproj",
    "project.pbxproj"
  );
  if (fs.existsSync(pbxPath)) {
    let pbx = fs.readFileSync(pbxPath, "utf8");
    const iosBuildNumber =
      Number((pkg.tasmee3 && pkg.tasmee3.iosBuildNumber) || versionCode) || versionCode;
    pbx = pbx.replace(
      /CURRENT_PROJECT_VERSION = [^;]+;/g,
      `CURRENT_PROJECT_VERSION = ${iosBuildNumber};`
    );
    pbx = pbx.replace(
      /MARKETING_VERSION = [^;]+;/g,
      `MARKETING_VERSION = ${versionName};`
    );
    fs.writeFileSync(pbxPath, pbx);
  }
}

function main() {
  const pkg = JSON.parse(
    fs.readFileSync(path.join(mobileDir, "package.json"), "utf8")
  );
  applyAndroidAssets();
  applyAndroidManifest();
  applyIosAssets();
  applyIosPlist();
  applyVersions(pkg);
  console.log(
    `[apply-native] Android + iOS assets, permissions, Info.plist and version ${pkg.version} (versionCode ${pkg.tasmee3?.androidVersionCode || 1}) applied.`
  );
}

main();
