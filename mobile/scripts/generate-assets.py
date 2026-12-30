#!/usr/bin/env python3
"""Generate professional launcher icons and splash screens for Same3 (سمع).

Uses the existing brand emblem (tasmee3/static/brand/app-icon.png) so the
native apps keep the exact web visual identity. Outputs are written under
mobile/assets/generated/ and copied into the Capacitor projects by
scripts/apply-native.mjs.

Requires Pillow built with libraqm (Arabic shaping) — the system python3 in the
build environment has both.
"""
from __future__ import annotations

import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

MOBILE_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = MOBILE_DIR.parent
BRAND_ICON = REPO_ROOT / "tasmee3" / "static" / "brand" / "app-icon.png"
ARABIC_TITLE_FONT = REPO_ROOT / "tasmee3" / "static" / "fonts" / "AmiriQuran-Regular.ttf"
ARABIC_BODY_FONT = Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf")
LATIN_BOLD_FONT = Path("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf")
OUT_DIR = MOBILE_DIR / "assets" / "generated"

CREAM = (251, 248, 243)
CREAM_DARK = (244, 237, 227)
BROWN = (107, 68, 35)
GOLD = (180, 132, 40)
MUTED = (123, 106, 88)

# Matches Capacitor's template splash dimensions so every Android density bucket
# has a crisp, correctly sized bitmap.
ANDROID_SPLASH_SIZES = {
    "drawable/splash.png": (480, 320),
    "drawable-land-mdpi/splash.png": (480, 320),
    "drawable-land-hdpi/splash.png": (800, 480),
    "drawable-land-xhdpi/splash.png": (1280, 720),
    "drawable-land-xxhdpi/splash.png": (1600, 960),
    "drawable-land-xxxhdpi/splash.png": (1920, 1280),
    "drawable-port-mdpi/splash.png": (320, 480),
    "drawable-port-hdpi/splash.png": (480, 800),
    "drawable-port-xhdpi/splash.png": (720, 1280),
    "drawable-port-xxhdpi/splash.png": (960, 1600),
    "drawable-port-xxxhdpi/splash.png": (1280, 1920),
}

ANDROID_ICON_SIZES = {
    "mdpi": 48,
    "hdpi": 72,
    "xhdpi": 96,
    "xxhdpi": 144,
    "xxxhdpi": 192,
}

ANDROID_FOREGROUND_SIZES = {
    "mdpi": 108,
    "hdpi": 162,
    "xhdpi": 216,
    "xxhdpi": 324,
    "xxxhdpi": 432,
}


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    if path.exists():
        return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def find_font(candidates: list[Path], size: int) -> ImageFont.FreeTypeFont:
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def vertical_gradient(size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]) -> Image.Image:
    width, height = size
    img = Image.new("RGB", (1, height))
    px = img.load()
    for y in range(height):
        t = y / max(1, height - 1)
        px[0, y] = tuple(int(round(top[i] * (1 - t) + bottom[i] * t)) for i in range(3))
    return img.resize((width, height), Image.Resampling.BICUBIC)


def rounded_mask(size: tuple[int, int], radius_ratio: float = 0.22) -> Image.Image:
    width, height = size
    scale = 4
    big = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(big)
    radius = int(round(min(width, height) * radius_ratio * scale))
    draw.rounded_rectangle(
        (0, 0, width * scale - 1, height * scale - 1), radius=radius, fill=255
    )
    return big.resize(size, Image.Resampling.LANCZOS)


def circle_mask(size: tuple[int, int]) -> Image.Image:
    width, height = size
    scale = 4
    big = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(big)
    draw.ellipse((0, 0, width * scale - 1, height * scale - 1), fill=255)
    return big.resize(size, Image.Resampling.LANCZOS)


def draw_centered_text(
    canvas: Image.Image,
    text: str,
    font_paths: list[Path],
    size_px: int,
    fill: tuple[int, int, int],
    cx: int,
    cy: int,
    rtl: bool = True,
    tracking: int = 0,
) -> None:
    """Render shaped Arabic/Latin text tightly cropped and centered by visual bounds."""
    font = find_font(font_paths, size_px)
    tmp = Image.new("RGBA", (max(1200, size_px * len(text) * 2), max(400, size_px * 4 + 240)), (0, 0, 0, 0))
    tdraw = ImageDraw.Draw(tmp)
    kwargs = {"font": font, "fill": (*fill, 255)}
    if rtl:
        kwargs.update(direction="rtl", language="ar")
    if tracking:
        # Render character by character for Latin tracking.
        x = 200
        for ch in text:
            tdraw.text((x, 100), ch, **kwargs)
            adv = tdraw.textlength(ch, font=font)
            x += int(round(adv + tracking))
    else:
        try:
            tdraw.text((200, 100), text, **kwargs)
        except Exception:
            kwargs.pop("direction", None)
            kwargs.pop("language", None)
            tdraw.text((200, 100), text, **kwargs)
    bbox = tmp.getbbox()
    if not bbox:
        return
    crop = tmp.crop(bbox)
    canvas.alpha_composite(crop, (cx - crop.width // 2, cy - crop.height // 2))


def build_splash(icon: Image.Image, width: int, height: int) -> Image.Image:
    """Render the branded splash at an exact aspect ratio so nothing is cropped.

    All vertical layout is proportional to the canvas height; this keeps the
    emblem, Arabic wordmark and Latin tagline fully visible in both portrait
    and landscape on every Android density bucket.
    """
    canvas = vertical_gradient((width, height), CREAM, CREAM_DARK).convert("RGBA")
    scale = height / 2732.0

    # Soft gold glow behind the emblem.
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    cx, cy = width // 2, int(height * 0.342)
    for radius, alpha in ((520, 26), (380, 34), (250, 44)):
        r = max(1, int(round(radius * scale)))
        gdraw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=(196, 148, 72, alpha))
    glow = glow.filter(ImageFilter.GaussianBlur(max(1, round(70 * scale))))
    canvas = Image.alpha_composite(canvas, glow)

    # Soft drop shadow under the emblem.
    emblem_size = max(48, int(round(600 * scale)))
    emblem = icon.resize((emblem_size, emblem_size), Image.Resampling.LANCZOS).convert("RGBA")
    # Feather the cream square edges so the emblem sits seamlessly on the background.
    feather = Image.new("L", (emblem_size, emblem_size), 0)
    fdraw = ImageDraw.Draw(feather)
    inset = max(1, int(round(16 * scale)))
    fdraw.rounded_rectangle(
        (inset, inset, emblem_size - inset - 1, emblem_size - inset - 1),
        radius=max(1, int(emblem_size * 0.2)),
        fill=255,
    )
    feather = feather.filter(ImageFilter.GaussianBlur(max(1, round(10 * scale))))
    emblem.putalpha(feather)

    shadow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    sdraw = ImageDraw.Draw(shadow)
    dx = int(round(10 * scale))
    dy = int(round(26 * scale))
    sdraw.rounded_rectangle(
        (cx - emblem_size // 2 + dx, cy - emblem_size // 2 + dy,
         cx + emblem_size // 2 + dx, cy + emblem_size // 2 + dy),
        radius=max(1, int(emblem_size * 0.22)),
        fill=(58, 38, 18, 48),
    )
    shadow = shadow.filter(ImageFilter.GaussianBlur(max(1, round(36 * scale))))
    canvas = Image.alpha_composite(canvas, shadow)
    canvas.alpha_composite(emblem, (cx - emblem_size // 2, cy - emblem_size // 2))

    draw_centered_text(
        canvas,
        "سمّع",
        [ARABIC_BODY_FONT, ARABIC_TITLE_FONT],
        max(12, int(round(height * 0.115))),
        BROWN,
        cx,
        int(height * 0.597),
        rtl=True,
    )
    draw_centered_text(
        canvas,
        "مصحف التسميع الشخصي",
        [ARABIC_BODY_FONT],
        max(8, int(round(height * 0.026))),
        MUTED,
        cx,
        int(height * 0.687),
        rtl=True,
    )

    # Thin gold rule and latin wordmark.
    draw = ImageDraw.Draw(canvas)
    line_y = int(height * 0.727)
    half = max(8, int(round(170 * scale)))
    draw.line(
        (cx - half, line_y, cx + half, line_y),
        fill=(217, 174, 85, 210),
        width=max(1, round(4 * scale)),
    )
    draw_centered_text(
        canvas,
        "TASMEE3",
        [LATIN_BOLD_FONT, ARABIC_BODY_FONT],
        max(7, int(round(height * 0.018))),
        GOLD,
        cx,
        int(height * 0.757),
        rtl=False,
        tracking=max(1, round(12 * scale)),
    )
    return canvas


def center_crop_resize(img: Image.Image, target: tuple[int, int]) -> Image.Image:
    tw, th = target
    sw, sh = img.size
    target_ratio = tw / th
    source_ratio = sw / sh
    if source_ratio > target_ratio:
        new_w = int(round(sh * target_ratio))
        left = (sw - new_w) // 2
        img = img.crop((left, 0, left + new_w, sh))
    else:
        new_h = int(round(sw / target_ratio))
        top = (sh - new_h) // 2
        img = img.crop((0, top, sw, top + new_h))
    return img.resize((tw, th), Image.Resampling.LANCZOS)


def make_icon_variants(icon: Image.Image, out_root: Path) -> None:
    icon_resized = icon.resize((1024, 1024), Image.Resampling.LANCZOS).convert("RGB")
    out_root.joinpath("ios").mkdir(parents=True, exist_ok=True)
    icon_resized.save(out_root / "ios" / "AppIcon-512@2x.png", "PNG", optimize=True)
    icon_resized.resize((512, 512), Image.Resampling.LANCZOS).save(
        out_root / "play-icon-512.png", "PNG", optimize=True
    )

    res_root = out_root / "android" / "res"
    for density, size in ANDROID_ICON_SIZES.items():
        directory = res_root / f"mipmap-{density}"
        directory.mkdir(parents=True, exist_ok=True)
        square = icon.resize((size, size), Image.Resampling.LANCZOS).convert("RGBA")
        legacy = square.copy()
        legacy.putalpha(rounded_mask((size, size), 0.22))
        legacy.save(directory / "ic_launcher.png", "PNG", optimize=True)

        round_icon = square.copy()
        round_icon.putalpha(circle_mask((size, size)))
        round_icon.save(directory / "ic_launcher_round.png", "PNG", optimize=True)

    for density, size in ANDROID_FOREGROUND_SIZES.items():
        directory = res_root / f"mipmap-{density}"
        directory.mkdir(parents=True, exist_ok=True)
        # Full-bleed cream foreground keeps the emblem cleanly inside the
        # adaptive-icon safe zone (66/108 dp) when the launcher masks it.
        # Foreground emblem is sized so its visible content stays inside the
        # adaptive-icon safe zone (66/108 dp) on circle, squircle and rounded masks.
        canvas = Image.new("RGBA", (size, size), (*CREAM, 255))
        inner = int(round(size * 0.90))
        emblem = icon.resize((inner, inner), Image.Resampling.LANCZOS).convert("RGBA")
        offset = (size - inner) // 2
        canvas.alpha_composite(emblem, (offset, offset))
        canvas.save(directory / "ic_launcher_foreground.png", "PNG", optimize=True)

    values_dir = res_root / "values"
    values_dir.mkdir(parents=True, exist_ok=True)
    (values_dir / "ic_launcher_background.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        "<resources>\n"
        '    <color name="ic_launcher_background">#FBF8F3</color>\n'
        "</resources>\n",
        encoding="utf-8",
    )


def make_splashes(icon: Image.Image, master: Image.Image, out_root: Path) -> None:
    res_root = out_root / "android" / "res"
    for rel, dims in ANDROID_SPLASH_SIZES.items():
        target = res_root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        # Render at the exact target ratio so landscape/portrait never crop text.
        build_splash(icon, dims[0], dims[1]).convert("RGB").save(
            target, "PNG", optimize=True
        )

    ios_splash = out_root / "ios" / "splash"
    ios_splash.mkdir(parents=True, exist_ok=True)
    for name in (
        "splash-2732x2732.png",
        "splash-2732x2732-1.png",
        "splash-2732x2732-2.png",
    ):
        master.convert("RGB").save(ios_splash / name, "PNG", optimize=True)


def main() -> None:
    if not BRAND_ICON.exists():
        raise SystemExit(f"Missing brand icon: {BRAND_ICON}")
    icon = Image.open(BRAND_ICON).convert("RGBA")
    if icon.size != (512, 512):
        icon = icon.resize((512, 512), Image.Resampling.LANCZOS)

    if OUT_DIR.exists():
        import shutil

        shutil.rmtree(OUT_DIR)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    make_icon_variants(icon, OUT_DIR)
    master = build_splash(icon, 2732, 2732)
    master.convert("RGB").save(OUT_DIR / "splash-master-2732.png", "PNG", optimize=True)
    make_splashes(icon, master, OUT_DIR)
    print(f"Generated native assets in {OUT_DIR}")


if __name__ == "__main__":
    main()
