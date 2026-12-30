"""Verified Sheikh recitation catalog and LRU disk cache for on-demand EveryAyah streaming.

Audio is NEVER bundled in the APK. Ayat are streamed on demand and cached
locally per reciter with an LRU byte cap so repeated listening works offline.
Every reciter folder below was live-verified (HTTP 200 on EveryAyah per-ayah MP3).
"""

from __future__ import annotations

import os
from pathlib import Path

RECITERS: dict[str, dict[str, str]] = {
    "alafasy": {
        "id": "alafasy",
        "name_ar": "مشاري راشد العفاسي",
        "style_ar": "مرتل",
        "folder": "Alafasy_128kbps",
    },
    "husary": {
        "id": "husary",
        "name_ar": "محمود خليل الحصري",
        "style_ar": "مرتل",
        "folder": "Husary_128kbps",
    },
    "minshawy": {
        "id": "minshawy",
        "name_ar": "محمد صديق المنشاوي",
        "style_ar": "مرتل",
        "folder": "Minshawy_Murattal_128kbps",
    },
    "abdulbasit": {
        "id": "abdulbasit",
        "name_ar": "عبد الباسط عبد الصمد",
        "style_ar": "مرتل",
        "folder": "Abdul_Basit_Murattal_192kbps",
    },
    "ghamdi": {
        "id": "ghamdi",
        "name_ar": "سعد الغامدي",
        "style_ar": "مرتل",
        "folder": "Ghamadi_40kbps",
    },
    "shuraim": {
        "id": "shuraim",
        "name_ar": "سعود الشريم",
        "style_ar": "مرتل",
        "folder": "Saood_ash-Shuraym_128kbps",
    },
    "muaiqly": {
        "id": "muaiqly",
        "name_ar": "ماهر المعيقلي",
        "style_ar": "مرتل",
        "folder": "MaherAlMuaiqly128kbps",
    },
    "juhani": {
        "id": "juhani",
        "name_ar": "عبد الله عواد الجهني",
        "style_ar": "مرتل",
        "folder": "Abdullaah_3awwaad_Al-Juhaynee_128kbps",
    },
    "sudais": {
        "id": "sudais",
        "name_ar": "عبد الرحمن السديس",
        "style_ar": "مرتل",
        "folder": "Abdurrahmaan_As-Sudais_192kbps",
    },
    "dussary": {
        "id": "dussary",
        "name_ar": "ياسر الدوسري",
        "style_ar": "مرتل",
        "folder": "Yasser_Ad-Dussary_128kbps",
    },
    "qatami": {
        "id": "qatami",
        "name_ar": "ناصر القطامي",
        "style_ar": "مرتل",
        "folder": "Nasser_Alqatami_128kbps",
    },
    "ayyoub": {
        "id": "ayyoub",
        "name_ar": "محمد أيوب",
        "style_ar": "مرتل",
        "folder": "Muhammad_Ayyoub_128kbps",
    },
    "shatri": {
        "id": "shatri",
        "name_ar": "أبو بكر الشاطري",
        "style_ar": "مرتل",
        "folder": "Abu_Bakr_Ash-Shaatree_128kbps",
    },
    "rifai": {
        "id": "rifai",
        "name_ar": "هاني الرفاعي",
        "style_ar": "مرتل",
        "folder": "Hani_Rifai_192kbps",
    },
    "hudhaify": {
        "id": "hudhaify",
        "name_ar": "علي الحذيفي",
        "style_ar": "مرتل",
        "folder": "Hudhaify_128kbps",
    },
    "ajamy": {
        "id": "ajamy",
        "name_ar": "أحمد بن علي العجمي",
        "style_ar": "مرتل",
        "folder": "ahmed_ibn_ali_al_ajamy_128kbps",
    },
}

DEFAULT_RECITER = "alafasy"
DEFAULT_CACHE_MAX_BYTES = 150 * 1024 * 1024  # 150 MB LRU cap


def list_reciters() -> list[dict[str, str]]:
    return [
        {"id": r["id"], "name_ar": r["name_ar"], "style_ar": r["style_ar"]}
        for r in RECITERS.values()
    ]


def resolve_reciter(reciter_id: str | None) -> dict[str, str]:
    key = str(reciter_id or DEFAULT_RECITER).strip().lower()
    return RECITERS.get(key, RECITERS[DEFAULT_RECITER])


def everyayah_url(reciter_id: str | None, surah: int, ayah: int) -> str:
    rec = resolve_reciter(reciter_id)
    return f"https://everyayah.com/data/{rec['folder']}/{surah:03d}{ayah:03d}.mp3"


def touch_cache_file(path: Path) -> None:
    """Update mtime so LRU eviction keeps recently played ayat."""
    try:
        os.utime(path, None)
    except OSError:
        pass


def enforce_recitation_cache_lru(
    cache_root: Path,
    *,
    max_bytes: int = DEFAULT_CACHE_MAX_BYTES,
) -> int:
    """Evict least-recently-used cached .mp3 files until total size <= max_bytes."""
    if not cache_root.exists():
        return 0
    files: list[tuple[float, int, Path]] = []
    total = 0
    for p in cache_root.rglob("*.mp3"):
        try:
            st = p.stat()
            files.append((st.st_mtime, st.st_size, p))
            total += st.st_size
        except OSError:
            continue

    if total <= max_bytes:
        return 0

    files.sort(key=lambda item: item[0])
    evicted = 0
    for _mtime, size, path in files:
        if total <= max_bytes:
            break
        try:
            path.unlink(missing_ok=True)
            total -= size
            evicted += 1
        except OSError:
            continue
    return evicted
