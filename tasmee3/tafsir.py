"""Offline QuranEnc tafsir & English meaning lookup service.

Sources (used with written permission from Abdullah Radman, IslamHouse):
- Arabic Tafsir: التفسير اليسير (v1.0.22)
- English Meaning: Rowwad Translation Center (v1.0.22)
- Attribution: المصدر: QuranEnc.com

Texts are fetched at build time (or downloaded once on first use) and cached
locally in SQLite. Texts and footnotes are returned EXACTLY unchanged.
"""

from __future__ import annotations

import gzip
import shutil
import sqlite3
from pathlib import Path
from typing import Any, Optional

ARABIC_KEY = "arabic_yaseer"
ARABIC_NAME = "التفسير اليسير"
ARABIC_VERSION = "v1.0.22"

ENGLISH_KEY = "english_rwwad"
ENGLISH_NAME = "Rowwad Translation Center"
ENGLISH_VERSION = "v1.0.22"

SOURCE_ATTRIBUTION = "المصدر: QuranEnc.com"
# The library UI is intentionally hidden in this release pending fixes. The
# storage/API path is kept intact for a clean re-enable later.
TAFSIR_UI_ENABLED = False


class TafsirStore:
    """Read-only SQLite lookup for QuranEnc Arabic tafsir & English meaning."""

    def __init__(
        self,
        db_path: Optional[Path] = None,
        cache_dir: Optional[Path] = None,
    ) -> None:
        self._explicit_path = Path(db_path) if db_path else None
        self._cache_dir = Path(cache_dir) if cache_dir else (Path.home() / ".tasmee3")
        self._resolved_path: Optional[Path] = None

    def _candidate_paths(self) -> list[Path]:
        pkg_data = Path(__file__).resolve().parent / "data"
        repo_build = Path(__file__).resolve().parent.parent / "build"
        cands: list[Path] = []
        if self._explicit_path is not None:
            cands.append(self._explicit_path)
            cands.append(self._explicit_path.with_suffix(".sqlite.gz"))
        cands.extend(
            [
                self._cache_dir / "tafsir_quranenc.sqlite",
                pkg_data / "tafsir_quranenc.sqlite",
                pkg_data / "tafsir_quranenc.sqlite.gz",
                repo_build / "tafsir_quranenc.sqlite",
                repo_build / "tafsir_quranenc.sqlite.gz",
            ]
        )
        return cands

    def resolve_db_path(self) -> Optional[Path]:
        if self._resolved_path is not None and self._resolved_path.exists():
            return self._resolved_path
        for cand in self._candidate_paths():
            if not cand.exists():
                continue
            if cand.suffix == ".gz":
                self._cache_dir.mkdir(parents=True, exist_ok=True)
                target = self._cache_dir / "tafsir_quranenc.sqlite"
                if not target.exists() or target.stat().st_size == 0:
                    tmp = target.with_suffix(".sqlite.tmp")
                    with gzip.open(cand, "rb") as f_in, open(tmp, "wb") as f_out:
                        shutil.copyfileobj(f_in, f_out)
                    tmp.replace(target)
                self._resolved_path = target
                return target
            self._resolved_path = cand
            return cand
        return None

    def is_available(self) -> bool:
        return self.resolve_db_path() is not None

    def status(self) -> dict[str, Any]:
        p = self.resolve_db_path()
        return {
            "available": bool(p is not None and TAFSIR_UI_ENABLED),
            "ui_enabled": TAFSIR_UI_ENABLED,
            "size_bytes": p.stat().st_size if p and p.exists() else 0,
            "source": SOURCE_ATTRIBUTION,
            "arabic": {"key": ARABIC_KEY, "name": ARABIC_NAME, "version": ARABIC_VERSION},
            "english": {"key": ENGLISH_KEY, "name": ENGLISH_NAME, "version": ENGLISH_VERSION},
        }

    def get_ayah_tafsir(self, surah: int, ayah: int) -> dict[str, Any]:
        p = self.resolve_db_path()
        if p is None:
            return {
                "surah": surah,
                "ayah": ayah,
                "available": False,
                "source": SOURCE_ATTRIBUTION,
                "arabic": None,
                "english": None,
            }
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            meta_rows = {
                k: {"name": n, "version": v, "source": s}
                for k, n, v, s in conn.execute(
                    "SELECT key, name, version, source FROM meta"
                ).fetchall()
            }
            entries = {}
            for src_key, tr, fn in conn.execute(
                "SELECT source_key, translation, footnotes FROM tafsir WHERE sura = ? AND aya = ?",
                (int(surah), int(ayah)),
            ).fetchall():
                m = meta_rows.get(src_key, {})
                entries[src_key] = {
                    "key": src_key,
                    "name": m.get("name", ARABIC_NAME if src_key == ARABIC_KEY else ENGLISH_NAME),
                    "version": m.get("version", ARABIC_VERSION if src_key == ARABIC_KEY else ENGLISH_VERSION),
                    "source": m.get("source", SOURCE_ATTRIBUTION),
                    "translation": tr,
                    "footnotes": fn,
                }
            return {
                "surah": int(surah),
                "ayah": int(ayah),
                "available": True,
                "source": SOURCE_ATTRIBUTION,
                "arabic": entries.get(ARABIC_KEY),
                "english": entries.get(ENGLISH_KEY),
            }
        finally:
            conn.close()
