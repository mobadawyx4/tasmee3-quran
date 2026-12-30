"""Sheikh recitation catalog and LRU disk cache for on-demand EveryAyah streaming.

Audio is NEVER bundled in the APK. Ayat are streamed on demand and cached
locally per reciter with an LRU byte cap so repeated listening works offline.
"""

from __future__ import annotations

import os
from pathlib import Path

RECITERS: dict[str, dict[str, str]] = {
    "alafasy": {
        "id": "alafasy",
        "name_ar": "مشاري راشد العفاسي",
        "folder": "Alafasy_128kbps",
    },
    "husary": {
        "id": "husary",
        "name_ar": "محمود خليل الحصري",
        "folder": "Husary_128kbps",
    },
}

DEFAULT_RECITER = "alafasy"
DEFAULT_CACHE_MAX_BYTES = 150 * 1024 * 1024  # 150 MB LRU cap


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
    """Evict least-recently-used cached .mp3 files until total size <= max_bytes.

    Returns the number of evicted files.
    """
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

    files.sort(key=lambda item: item[0])  # oldest mtime first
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
