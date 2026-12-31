"""Regression tests for the mobile update checker in mobile/src/www/bootstrap.js."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

BOOTSTRAP_JS = Path(__file__).resolve().parent.parent / "mobile" / "src" / "www" / "bootstrap.js"


def test_update_checker_asset_matching_fallback_and_dismiss_logic():
    """Verify bootstrap.js handles any .apk asset, rate-limit redirect fallback, and dismissed version."""
    src = BOOTSTRAP_JS.read_text(encoding="utf-8")
    assert "fetchLatestReleaseFallback" in src
    assert 'releases/latest' in src
    assert '.toLowerCase().endsWith(".apk")' in src
    assert "tasmee3_dismissed_update_version" in src

    # Execute the exact version comparison & asset matching logic via Node
    script = r"""
const fs = require("fs");
const src = fs.readFileSync(process.argv[1], "utf8");
function extract(name) {
  const idx = src.indexOf("function " + name + "(");
  if (idx < 0) throw new Error("Missing " + name);
  let depth = 0, start = src.indexOf("{", idx), i = start;
  for (; i < src.length; i++) {
    if (src[i] === "{") depth++;
    else if (src[i] === "}") { depth--; if (depth === 0) break; }
  }
  return src.slice(idx, i + 1);
}
const UPDATE_ASSET_NAME = "Tasmee3-Android.apk";
const UPDATE_LATEST_PAGE_URL = "https://github.com/mobadawyx4/tasmee3-quran/releases/latest";
const MOBILE_VERSION = "1.5.6";
eval(extract("parseVersionParts"));
eval(extract("compareVersions"));
eval(extract("buildUpdateInfo"));

const rel1 = {
  tag_name: "v1.5.9",
  html_url: "https://github.com/mobadawyx4/tasmee3-quran/releases/tag/v1.5.9",
  assets: [{ name: "tasmee3-v1.5.9.apk", browser_download_url: "https://example.com/tasmee3-v1.5.9.apk", size: 39000000 }],
};
const u156 = buildUpdateInfo(rel1, "1.5.6");
const u157 = buildUpdateInfo(rel1, "1.5.7");
const u159 = buildUpdateInfo(rel1, "1.5.9");
const dismissOld = compareVersions("1.5.8", "1.5.9") >= 0;
const dismissSame = compareVersions("1.5.9", "1.5.9") >= 0;
console.log(JSON.stringify({ u156, u157, u159, dismissOld, dismissSame }));
"""
    res = subprocess.run(["node", "-e", script, str(BOOTSTRAP_JS)], capture_output=True, text=True, check=True)
    out = json.loads(res.stdout)
    assert out["u156"] is not None and out["u156"]["latestVersion"] == "1.5.9"
    assert out["u157"] is not None and out["u157"]["latestVersion"] == "1.5.9"
    assert out["u159"] is None
    assert out["dismissOld"] is False  # dismissing 1.5.8 must NOT hide 1.5.9
    assert out["dismissSame"] is True
