"""Integrity tests for the bundled Tanzil Uthmani Quran dataset."""

from __future__ import annotations

from pathlib import Path

import pytest

from tasmee3.quran_text import (
    EXPECTED_AYAH_COUNT,
    EXPECTED_SURAH_COUNT,
    QuranDataIntegrityError,
    load_quran_corpus,
)


def test_bundled_quran_has_exact_114_surahs_and_6236_ayat():
    corpus = load_quran_corpus()
    assert corpus.surah_count == EXPECTED_SURAH_COUNT == 114
    assert corpus.total_ayah_count == EXPECTED_AYAH_COUNT == 6236

    # Spot check well-known surahs
    fatiha = corpus.get_surah(1)
    assert fatiha.ayah_count == 7
    assert "بِسْمِ" in fatiha.ayat[0].text
    assert fatiha.ayat[0].bismillah is None

    baqarah = corpus.get_surah(2)
    assert baqarah.ayah_count == 286
    assert baqarah.ayat[0].bismillah is not None

    tawbah = corpus.get_surah(9)
    assert tawbah.ayah_count == 129
    assert tawbah.ayat[0].bismillah is None

    nas = corpus.get_surah(114)
    assert nas.ayah_count == 6

    # Verify authentic Tanzil Juz & Madinah Mushaf page metadata
    assert corpus.get_juz_and_page(1, 1) == (1, 1)
    assert corpus.get_juz_and_page(2, 1) == (1, 2)
    assert corpus.get_juz_and_page(2, 255) == (3, 42)
    assert corpus.get_juz_and_page(112, 1) == (30, 604)
    assert corpus.get_juz_and_page(114, 6) == (30, 604)


def test_invalid_range_raises():
    corpus = load_quran_corpus()
    with pytest.raises(ValueError):
        corpus.get_surah(0)
    with pytest.raises(ValueError):
        corpus.get_surah(115)
    with pytest.raises(ValueError):
        corpus.get_ayat(1, 5, 3)
    with pytest.raises(ValueError):
        corpus.get_ayat(1, 1, 8)


def test_corrupted_xml_fails_loudly(tmp_path: Path):
    bad_uthmani = tmp_path / "bad-uthmani.xml"
    bad_uthmani.write_text(
        '<quran><sura index="1" name="الفاتحة"><aya index="1" text="بسم الله"/></sura></quran>',
        encoding="utf-8",
    )
    meta = Path(__file__).resolve().parent.parent / "tasmee3" / "data" / "quran-data.xml"
    with pytest.raises(QuranDataIntegrityError):
        load_quran_corpus(bad_uthmani, meta)
