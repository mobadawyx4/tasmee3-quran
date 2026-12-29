#!/usr/bin/env python3
"""Generate all Tasmee3 raster brand deliverables locally from the master SVGs.

Uses headless Firefox (with bundled Amiri Quran font) + system Pillow (Lanczos)
to build crisp PNGs, multi-size favicon.ico, app-icon.png, README header, and
1200x630 Open Graph social preview — 100% offline, zero external assets.
"""
from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = ROOT / "tasmee3" / "static" / "brand"
DOCS_BRAND_DIR = ROOT / "docs" / "brand"
FONT_PATH = ROOT / "tasmee3" / "static" / "fonts" / "AmiriQuran-Regular.ttf"


def _render_html(html: str, width: int, height: int, out_png: Path, prof_dir: Path, tmp_dir: Path) -> None:
    html_path = tmp_dir / f"{out_png.stem}.html"
    html_path.write_text(html, encoding="utf-8")
    env = dict(os.environ)
    env["MOZ_HEADLESS"] = "1"
    cmd = [
        "firefox", "--headless", "--no-remote",
        "-profile", str(prof_dir),
        f"--window-size={width},{height}",
        "--screenshot", str(out_png),
        html_path.as_uri(),
    ]
    last_err = ""
    for _ in range(2):
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30, check=False)
            if proc.returncode == 0 and out_png.exists() and out_png.stat().st_size > 200:
                return
            last_err = f"rc={proc.returncode}, stderr={proc.stderr[:250]}"
        except subprocess.TimeoutExpired:
            last_err = "timeout after 30s"
    raise RuntimeError(f"Firefox render failed for {out_png.name}: {last_err}")


def main() -> int:
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    DOCS_BRAND_DIR.mkdir(parents=True, exist_ok=True)

    icon_svg = (BRAND_DIR / "icon.svg").read_text(encoding="utf-8")
    font_uri = FONT_PATH.resolve().as_uri()

    tmp_base = ROOT / "tmp_eval"
    tmp_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ff_brand_", dir=str(tmp_base)) as td:
        td_path = Path(td)
        prof_dir = td_path / "prof"
        prof_dir.mkdir()
        (prof_dir / "user.js").write_text(
            'user_pref("datareporting.policy.dataSubmissionEnabled", false);\n'
            'user_pref("toolkit.telemetry.enabled", false);\n'
            'user_pref("services.settings.server", "");\n',
            encoding="utf-8",
        )

        # 1. Master 512x512 App Icon (warm white-cream #fbf8f3 background + safe ~14% padding)
        app_icon_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:512px; height:512px; background:#fbf8f3; display:grid; place-items:center; overflow:hidden; }}
.wrap {{ width:376px; height:376px; }}
.wrap svg {{ width:100%; height:100%; display:block; }}
</style></head><body><div class="wrap">{icon_svg}</div></body></html>"""
        app_icon_path = BRAND_DIR / "app-icon.png"
        _render_html(app_icon_html, 512, 512, app_icon_path, prof_dir, td_path)

        # Tight-padded 512x512 favicon master
        fav_master_html = f"""<!DOCTYPE html>
<html><head><meta charset="utf-8"><style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{ width:512px; height:512px; background:#fbf8f3; display:grid; place-items:center; overflow:hidden; }}
.wrap {{ width:440px; height:440px; }}
.wrap svg {{ width:100%; height:100%; display:block; }}
</style></head><body><div class="wrap">{icon_svg}</div></body></html>"""
        fav_512 = BRAND_DIR / "favicon-512.png"
        _render_html(fav_master_html, 512, 512, fav_512, prof_dir, td_path)

        # Downsample cleanly with Pillow Lanczos to 192, 48, 32, 16 + multi-size favicon.ico
        with Image.open(fav_512) as base_img:
            rgba = base_img.convert("RGBA")
            for sz in (192, 32, 16):
                resized = rgba.resize((sz, sz), Image.Resampling.LANCZOS)
                resized.save(BRAND_DIR / f"favicon-{sz}.png", format="PNG", optimize=True)
            rgba.save(
                BRAND_DIR / "favicon.ico",
                format="ICO",
                sizes=[(16, 16), (32, 32), (48, 48)],
            )

        # 2. README Header Banner (960x260, clean cream with subtle double hairline + lockup)
        readme_html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
@font-face {{ font-family:"Amiri Quran Local"; src:url("{font_uri}") format("truetype"); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{
  width:960px; height:260px; background:#fbf8f3; color:#221a14;
  font-family:"Noto Sans Arabic", sans-serif; overflow:hidden;
  display:grid; place-items:center;
}}
.frame {{
  width:920px; height:220px; border:1px solid rgba(180,132,40,0.34); border-radius:20px;
  background:#ffffff; display:flex; align-items:center; justify-content:center; gap:30px;
  padding:0 40px; position:relative;
}}
.emblem {{ width:116px; height:116px; flex-shrink:0; }}
.emblem svg {{ width:100%; height:100%; display:block; }}
.copy {{ text-align:right; }}
.title-row {{ display:flex; align-items:center; gap:18px; }}
.ar-name {{ font-family:"Amiri Quran Local", serif; font-size:60px; line-height:1.1; color:#6b4423; font-weight:400; padding-bottom:14px; }}
.en-name {{ font-size:21px; font-weight:700; letter-spacing:2.6px; color:#b48428; direction:ltr; border-right:1.5px solid rgba(180,132,40,0.35); padding-right:18px; }}
.tagline {{ margin-top:16px; font-size:18.5px; color:#635449; font-weight:500; }}
</style></head><body>
  <div class="frame">
    <div class="emblem">{icon_svg}</div>
    <div class="copy">
      <div class="title-row">
        <span class="ar-name">سمّع</span>
        <span class="en-name">TASMEE3</span>
      </div>
      <div class="tagline">مصحف التسميع الشخصي — مدقق تلاوة القرآن الكريم دون إنترنت</div>
    </div>
  </div>
</body></html>"""
        _render_html(readme_html, 960, 260, DOCS_BRAND_DIR / "readme-header.png", prof_dir, td_path)

        # 3. Open Graph / Social Preview Image (1200x630)
        og_html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
@font-face {{ font-family:"Amiri Quran Local"; src:url("{font_uri}") format("truetype"); }}
* {{ margin:0; padding:0; box-sizing:border-box; }}
html, body {{
  width:1200px; height:630px; background:#fbf8f3; color:#221a14;
  font-family:"Noto Sans Arabic", sans-serif; overflow:hidden;
  display:grid; place-items:center;
}}
.card {{
  width:1116px; height:546px; background:#ffffff;
  border:1.5px solid rgba(180,132,40,0.36); border-radius:28px;
  display:flex; flex-direction:column; align-items:center; justify-content:center;
  padding:48px; text-align:center; position:relative;
}}
.corner {{ position:absolute; width:44px; height:44px; color:#b48428; opacity:0.68; }}
.c-tr {{ top:18px; right:18px; }}
.c-tl {{ top:18px; left:18px; transform:scaleX(-1); }}
.c-br {{ bottom:18px; right:18px; transform:scaleY(-1); }}
.c-bl {{ bottom:18px; left:18px; transform:scale(-1,-1); }}
.lockup {{ display:flex; align-items:center; justify-content:center; gap:26px; margin-bottom:26px; }}
.emblem {{ width:144px; height:144px; }}
.emblem svg {{ width:100%; height:100%; display:block; }}
.wordmark {{ display:flex; align-items:center; gap:22px; }}
.ar {{ font-family:"Amiri Quran Local", serif; font-size:90px; line-height:1.1; padding-bottom:18px; color:#6b4423; }}
.en {{ font-size:25px; font-weight:700; letter-spacing:3.5px; color:#b48428; direction:ltr; border-right:2px solid rgba(180,132,40,0.35); padding-right:22px; }}
.rule {{ width:260px; height:1.5px; background:linear-gradient(90deg, transparent, #c49b42, transparent); margin:10px auto 26px; }}
.tagline {{ font-size:28px; font-weight:600; color:#221a14; }}
.sub {{ margin-top:12px; font-size:19px; color:#6f6156; }}
</style></head><body>
  <div class="card">
    <svg class="corner c-tr" viewBox="0 0 40 40"><path d="M38 2 H14 C8 2 2 8 2 14 V38 M34 6 H17 C11 6 6 11 6 17 V34" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
    <svg class="corner c-tl" viewBox="0 0 40 40"><path d="M38 2 H14 C8 2 2 8 2 14 V38 M34 6 H17 C11 6 6 11 6 17 V34" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
    <svg class="corner c-br" viewBox="0 0 40 40"><path d="M38 2 H14 C8 2 2 8 2 14 V38 M34 6 H17 C11 6 6 11 6 17 V34" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
    <svg class="corner c-bl" viewBox="0 0 40 40"><path d="M38 2 H14 C8 2 2 8 2 14 V38 M34 6 H17 C11 6 6 11 6 17 V34" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>
    <div class="lockup">
      <div class="emblem">{icon_svg}</div>
      <div class="wordmark">
        <div class="ar">سمّع</div>
        <div class="en">TASMEE3</div>
      </div>
    </div>
    <div class="rule"></div>
    <div class="tagline">مصحف التسميع الشخصي — مدقق تلاوة القرآن الكريم دون إنترنت</div>
    <div class="sub">Offline, Privacy-First Quran Recitation Checker • 100% Local</div>
  </div>
</body></html>"""
        _render_html(og_html, 1200, 630, DOCS_BRAND_DIR / "og-preview.png", prof_dir, td_path)

        # 4. 1:1 Browser Tab Favicon Verification Sheet (Light & Dark Browser Chrome with Real 16px Favicon)
        fav16_uri = (BRAND_DIR / "favicon-16.png").resolve().as_uri()
        fav32_uri = (BRAND_DIR / "favicon-32.png").resolve().as_uri()
        tab_html = f"""<!DOCTYPE html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><style>
* {{ margin:0; padding:0; box-sizing:border-box; }}
body {{ width:860px; height:290px; background:#e8e2d5; font-family:"Noto Sans Arabic", sans-serif; padding:24px; display:flex; flex-direction:column; gap:18px; }}
.bar {{ border-radius:14px; overflow:hidden; box-shadow:0 6px 20px rgba(0,0,0,0.12); }}
.chrome-light {{ background:#ece6dc; padding:10px 14px 0; display:flex; align-items:flex-end; gap:8px; }}
.chrome-dark {{ background:#1f1915; padding:10px 14px 0; display:flex; align-items:flex-end; gap:8px; }}
.tab {{ display:inline-flex; align-items:center; gap:9px; padding:9px 16px; border-radius:10px 10px 0 0; font-size:13px; font-weight:600; min-width:220px; }}
.tab-light {{ background:#fbf8f3; color:#221a14; }}
.tab-dark {{ background:#16120f; color:#f3ede4; }}
.tab-inactive-l {{ background:transparent; color:#6f6156; min-width:130px; }}
.tab-inactive-d {{ background:transparent; color:#a6988b; min-width:130px; }}
.addr-l {{ background:#fbf8f3; padding:8px 16px; font-size:12px; color:#6f6156; direction:ltr; text-align:left; border-top:1px solid rgba(107,68,35,0.08); }}
.addr-d {{ background:#16120f; padding:8px 16px; font-size:12px; color:#a6988b; direction:ltr; text-align:left; border-top:1px solid rgba(255,255,255,0.07); }}
.fav16 {{ width:16px; height:16px; image-rendering:auto; border-radius:3px; }}
.fav32 {{ width:32px; height:32px; border-radius:6px; }}
.meta {{ margin-right:auto; display:inline-flex; align-items:center; gap:10px; font-size:12px; padding-bottom:8px; opacity:0.75; }}
.chrome-dark .meta {{ color:#edeae1; }}
</style></head><body>
  <div class="bar">
    <div class="chrome-light">
      <div class="tab tab-light"><img class="fav16" src="{fav16_uri}" alt=""><span>سمّع — مصحف التسميع</span></div>
      <div class="tab tab-inactive-l"><span>تبويب آخر</span></div>
      <div class="meta"><span>Light Tab (16px + 32px)</span><img class="fav32" src="{fav32_uri}" alt=""></div>
    </div>
    <div class="addr-l">http://127.0.0.1:8765/</div>
  </div>
  <div class="bar">
    <div class="chrome-dark">
      <div class="tab tab-dark"><img class="fav16" src="{fav16_uri}" alt=""><span>سمّع — مصحف التسميع</span></div>
      <div class="tab tab-inactive-d"><span>تبويب آخر</span></div>
      <div class="meta"><span>Dark Tab (16px + 32px)</span><img class="fav32" src="{fav32_uri}" alt=""></div>
    </div>
    <div class="addr-d">http://127.0.0.1:8765/</div>
  </div>
</body></html>"""
        _render_html(tab_html, 860, 290, ROOT / "docs" / "screenshots" / "browser-tab-favicon.png", prof_dir, td_path)

    for p in sorted(BRAND_DIR.iterdir()) + sorted(DOCS_BRAND_DIR.iterdir()):
        print(f"  Generated {p.relative_to(ROOT)} ({p.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
