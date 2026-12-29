"""Regression tests for every real bug discovered during the full self code review."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import QuranTranscriber, TranscribedWord
from tasmee3.config import AUDIO_SAMPLE_RATE, MODEL_SIZE_BYTES
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.engine.similar_verse import SimilarVerseIndex
from tasmee3.model_manager import ModelChecksumError, ModelManager
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage

CORPUS = load_quran_corpus()
SLIP_INDEX = SimilarVerseIndex(CORPUS)


def _tw(text: str, conf: float = 0.99) -> list[TranscribedWord]:
    return [
        TranscribedWord(text=tok, confidence=conf, min_token_prob=conf, token_count=2)
        for tok in text.split()
    ]


class _FakeReadyMM(ModelManager):
    def __init__(self, tmp_path: Path):
        p = tmp_path / "m.bin"
        p.write_bytes(b"ok")
        super().__init__(model_path=p)

    def is_ready(self, verify_checksum: bool = False) -> bool:
        return True

    def get_status(self) -> dict:
        return {"status": "ready", "percent": 100.0, "downloaded_bytes": 100, "total_bytes": 100, "sha256_verified": True, "error": None}


def test_2to1_uthmani_split_merge_counts_equal_total_expected_words():
    """BUG-4 regression: 2-to-1 merge (فِي مَا -> فِيمَا) must count both expected words as correct."""
    # Surah 2:240 contains فِي مَا (two words in Tanzil Uthmani) -> ASR may output فِيمَا (one word)
    # Test directly on Surah 2:102 or 2:240 or construct with real ayah 2:234 (فِيمَا) / 6:145 (فِى مَا)
    ayat = CORPUS.get_ayat(6, 145, 145)
    ref_text = ayat[0].text
    assert "فِى مَا" in ref_text or "فِي مَا" in ref_text
    merged_recitation = ref_text.replace("فِى مَا", "فِيمَا").replace("فِي مَا", "فِيمَا")
    rep = compare_recitation(ayat, _tw(merged_recitation))
    assert rep.score == 100.0
    assert rep.counts["missing"] == 0
    assert rep.counts["substituted"] == 0
    assert rep.counts["extra"] == 0
    assert rep.counts["correct"] == rep.total_expected_words


def test_live_reconciliation_heals_errors_even_with_2to1_uthmani_merge():
    """BUG-3 regression: reconcile_with_full_transcription must not abort when full report has 2-to-1 merges."""
    ayat = CORPUS.get_ayat(6, 145, 145)
    sess = LiveRecitationSession(
        session_id="reconcile-2to1",
        ayat=ayat,
        surah_name_ar="الأنعام",
        mode="normal",
    )
    # Simulate a live chunk missing half the ayah
    sess.process_chunk_words(_tw("قُل لَّا أَجِدُ"))
    assert sess.has_suspicious_errors_for_reconciliation() is False  # only hidden so far
    # Trigger an artificial error so reconciliation is needed
    sess.slots[3].status = "missing"
    sess.slots[3].layer1_status = "missing"
    sess.slots[3].color = "red"
    assert sess.has_suspicious_errors_for_reconciliation() is True

    # Full unbroken recording has the entire ayah with 2-to-1 merged فِيمَا
    full_text = ayat[0].text.replace("فِى مَا", "فِيمَا").replace("فِي مَا", "فِيمَا")
    sess.reconcile_with_full_transcription(_tw(full_text))
    assert sess.reconciled_with_full_audio is True
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["missing"] == 0


def test_live_reconciliation_preserves_explicitly_skipped_word():
    """BUG-13 regression: reconciliation must never erase a mistake the user explicitly skipped via «تخطي»."""
    sess = LiveRecitationSession(
        session_id="skip-preserve",
        ayat=CORPUS.get_ayat(112, 1, 1),
        surah_name_ar="الإخلاص",
        mode="strict",
    )
    sess.process_chunk_words(_tw("قُلْ هُوَ الصَّمَدُ"))
    sess.skip_current_word()
    # Even if the next chunk recaps اللَّهُ before أَحَدٌ AND full audio hears it, the skipped error stays!
    sess.process_chunk_words(_tw("اللَّهُ أَحَدٌ"))
    assert sess.slots[2].skipped_by_user is True
    assert sess.slots[2].status == "error"
    sess.reconcile_with_full_transcription(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    rep = sess.finalize_report()
    assert rep.counts["substituted"] == 1
    assert rep.counts["extra"] == 0
    assert rep.words[2].status == "substituted"


def test_live_session_guards_after_finish_and_caps_ram_audio_buffer():
    """BUG-5 regression: no mutation after finish, and RAM audio buffer capped at 5 minutes."""
    sess = LiveRecitationSession(
        session_id="guard-cap",
        ayat=CORPUS.get_ayat(112, 1, 1),
        surah_name_ar="الإخلاص",
    )
    # Feed 6 minutes of audio in 2-minute chunks -> must cap cleanly at 5 minutes!
    two_min = np.zeros(2 * 60 * AUDIO_SAMPLE_RATE, dtype=np.float32)
    for _ in range(3):
        sess.append_audio_samples(two_min)
    full = sess.get_full_audio_and_clear()
    assert full is not None
    assert len(full) == sess.MAX_FULL_AUDIO_SAMPLES

    # Finalize and ensure subsequent mutations are cleanly ignored
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    rep = sess.finalize_report()
    assert rep.score == 100.0
    out_after = sess.process_chunk_words(_tw("كَذَا"))
    assert out_after.counts["extra"] == 0
    _, hint_after = sess.hint_current_word()
    assert hint_after is None


def test_live_natural_ayah_restart_recap_is_unpenalized():
    """BUG-5 regression: repeating up to 5 words from start of ayah stays unpenalized."""
    sess = LiveRecitationSession(
        session_id="recap-5",
        ayat=CORPUS.get_ayat(1, 2, 3),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    # User recaps all 4 words of Ayah 2 before continuing smoothly into Ayah 3!
    o2 = sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ الرَّحْمَنِ الرَّحِيمِ"))
    assert o2.should_alert is False
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["extra"] == 0


def test_similar_verse_slip_works_with_leading_istiadha_and_basmala():
    """BUG-10 regression: leading Isti'adha + Basmala must not hide a real similar-verse slip."""
    exp_ayat = CORPUS.get_ayat(113, 1, 3)
    recited = (
        "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ "
        "بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ "
        "قُلْ أَعُوذُ بِرَبِّ النَّاسِ مَلِكِ النَّاسِ إِلَهِ النَّاسِ"
    )
    rep = compare_recitation(exp_ayat, _tw(recited))
    slip = SLIP_INDEX.detect_slip(
        expected_ayat=exp_ayat,
        transcribed_text=rep.transcribed_text,
        report_score=rep.score,
        word_error_count=rep.counts["missing"] + rep.counts["substituted"] + rep.counts["extra"],
    )
    assert slip is not None
    assert slip["matched"]["surah"] == 114


def test_corrupted_cached_model_raises_checksum_error_and_deletes_file(tmp_path: Path):
    """BUG-1 regression: same-size corrupted model file must fail SHA-256 check on load."""
    bad_model = tmp_path / "corrupt.bin"
    # Sparse-write exact MODEL_SIZE_BYTES of zeros (instant on Linux, zero disk bloat)
    with bad_model.open("wb") as f:
        f.seek(MODEL_SIZE_BYTES - 1)
        f.write(b"\x00")
    assert bad_model.stat().st_size == MODEL_SIZE_BYTES

    tr = QuranTranscriber(model_path=bad_model)
    with pytest.raises(ModelChecksumError):
        tr._ensure_loaded()
    assert not bad_model.exists()


def test_hint_payload_has_expected_key_and_arabic_errors_and_brand_assets(tmp_path: Path):
    """BUG-7, BUG-12 & Brand assets integration regression."""
    app = create_app(
        model_manager=_FakeReadyMM(tmp_path),
        storage=LocalStorage(tmp_path / "rev.db"),
    )
    client = TestClient(app)

    # Hint payload contains both 'text' and 'expected'
    lid = client.post("/api/live/start", json={"surah": 112, "start_ayah": 1, "end_ayah": 1}).json()["live_session_id"]
    hint = client.post(f"/api/live/{lid}/hint").json()["hinted_word"]
    assert hint["text"] == hint["expected"]
    assert hint["text"]

    # Friendly Arabic error messages (no raw English ValueError leak)
    bad_ayat = client.get("/api/ayat?surah=112&start=10&end=12")
    assert bad_ayat.status_code == 400
    assert "Invalid" not in bad_ayat.json()["detail"]

    bad_set = client.patch("/api/settings", json={"mode": "bogus"})
    assert bad_set.status_code == 400
    assert "must be" not in bad_set.json()["detail"]

    # Brand SVGs and favicon served locally
    assert client.get("/favicon.ico").status_code == 200
    assert client.get("/static/brand/icon.svg").status_code == 200
    assert client.get("/static/brand/icon-dark.svg").status_code == 200
    assert client.get("/static/brand/logo.svg").status_code == 200
    assert client.get("/static/brand/logo-dark.svg").status_code == 200
    assert client.get("/static/brand/app-icon.png").status_code == 200
