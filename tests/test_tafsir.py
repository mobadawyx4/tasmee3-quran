"""Tests for QuranEnc tafsir & English meaning lookup (1:1, 2:255, 114:6, footnotes, attribution, offline)."""

from __future__ import annotations

import gzip
import shutil
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.storage import LocalStorage
from tasmee3.tafsir import (
    ARABIC_KEY,
    ARABIC_NAME,
    ARABIC_VERSION,
    ENGLISH_KEY,
    ENGLISH_NAME,
    ENGLISH_VERSION,
    SOURCE_ATTRIBUTION,
    TafsirStore,
)


def _create_sample_tafsir_db(path: Path) -> Path:
    conn = sqlite3.connect(str(path))
    conn.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, name TEXT NOT NULL, version TEXT NOT NULL, source TEXT NOT NULL);
        CREATE TABLE tafsir (source_key TEXT NOT NULL, sura INTEGER NOT NULL, aya INTEGER NOT NULL, translation TEXT NOT NULL, footnotes TEXT NOT NULL, PRIMARY KEY (source_key, sura, aya));
        """
    )
    conn.executemany(
        "INSERT INTO meta VALUES (?, ?, ?, ?)",
        [
            (ARABIC_KEY, ARABIC_NAME, ARABIC_VERSION, SOURCE_ATTRIBUTION),
            (ENGLISH_KEY, ENGLISH_NAME, ENGLISH_VERSION, SOURCE_ATTRIBUTION),
        ],
    )
    conn.executemany(
        "INSERT INTO tafsir VALUES (?, ?, ?, ?, ?)",
        [
            (ARABIC_KEY, 1, 1, "أبتدئ قراءتي باسم الله...", "حاشية الفاتحة"),
            (ENGLISH_KEY, 1, 1, "In the name of Allah, the Most Compassionate, the Most Merciful.", "Footnote 1:1"),
            (ARABIC_KEY, 2, 255, "الله لا إله إلا هو الحي القيوم...", "حاشية آية الكرسي"),
            (ENGLISH_KEY, 2, 255, "Allah – there is no deity except Him, the Ever-Living, the Sustainer of all existence.", "Footnote 2:255"),
            (ARABIC_KEY, 114, 6, "من شياطين الجن والإنس.", ""),
            (ENGLISH_KEY, 114, 6, "From among the jinn and mankind.", ""),
        ],
    )
    conn.commit()
    conn.close()
    return path


def test_tafsir_lookup_key_ayat_and_attribution(tmp_path: Path):
    """Lookup 1:1, 2:255, 114:6 with footnotes & QuranEnc attribution (uses real build DB if present)."""
    real_db = Path(__file__).resolve().parent.parent / "build" / "tafsir_quranenc.sqlite"
    db_path = real_db if real_db.exists() else _create_sample_tafsir_db(tmp_path / "tafsir_quranenc.sqlite")
    store = TafsirStore(db_path=db_path, cache_dir=tmp_path)
    assert store.is_available() is True

    for surah, ayah in ((1, 1), (2, 255), (114, 6)):
        res = store.get_ayah_tafsir(surah, ayah)
        assert res["available"] is True
        assert res["source"] == SOURCE_ATTRIBUTION
        assert res["arabic"] is not None
        assert res["english"] is not None
        assert len(res["arabic"]["translation"].strip()) > 0
        assert len(res["english"]["translation"].strip()) > 0
        assert res["arabic"]["name"] == ARABIC_NAME
        assert res["arabic"]["version"] == ARABIC_VERSION
        assert res["arabic"]["source"] == SOURCE_ATTRIBUTION
        assert res["english"]["name"] == ENGLISH_NAME
        assert res["english"]["version"] == ENGLISH_VERSION
        assert res["english"]["source"] == SOURCE_ATTRIBUTION
        assert "footnotes" in res["arabic"]
        assert "footnotes" in res["english"]


def test_tafsir_offline_after_gz_unpack(tmp_path: Path):
    """Bundled .sqlite.gz unpacks once into local cache and serves completely offline."""
    raw_db = _create_sample_tafsir_db(tmp_path / "src.sqlite")
    gz_db = tmp_path / "bundle" / "tafsir_quranenc.sqlite.gz"
    gz_db.parent.mkdir(parents=True, exist_ok=True)
    with open(raw_db, "rb") as f_in, gzip.open(gz_db, "wb") as f_out:
        shutil.copyfileobj(f_in, f_out)
    raw_db.unlink()

    cache_dir = tmp_path / "offline_cache"
    store = TafsirStore(db_path=gz_db.with_suffix(""), cache_dir=cache_dir)
    res = store.get_ayah_tafsir(2, 255)
    assert res["available"] is True
    assert res["arabic"]["footnotes"] == "حاشية آية الكرسي"
    assert (cache_dir / "tafsir_quranenc.sqlite").exists()

    # Remove gz source; cached SQLite continues working 100% offline
    gz_db.unlink()
    store2 = TafsirStore(cache_dir=cache_dir)
    res2 = store2.get_ayah_tafsir(1, 1)
    assert res2["available"] is True
    assert res2["english"]["footnotes"] == "Footnote 1:1"


def test_tafsir_api_endpoints(tmp_path: Path):
    storage = LocalStorage(tmp_path / "app.db")
    app = create_app(storage=storage)
    client = TestClient(app)

    st = client.get("/api/tafsir/status")
    assert st.status_code == 200
    body = st.json()
    assert body["source"] == SOURCE_ATTRIBUTION
    assert body["ui_enabled"] is False
    assert body["available"] is False

    # The library UI is hidden in this release, so the read endpoint is
    # cleanly disabled while the store/data path stays intact for re-enabling.
    r = client.get("/api/tafsir/1/1")
    assert r.status_code == 404
    assert "معطّلة" in r.json()["detail"]
