"""Tests proving all 5 app-side mitigations on the Golden Quran Tasmee Engine path.

Mitigations verified:
  1. Internal 1.0 s leading silence fed automatically without user delay.
  2. Extra / repeated word detection from heard phonemes (repeated completed ayah,
     mid-ayah inserted extra word, post-completion extra words) while forgiving
     immediate single-word repetition and self-correction.
  3. Stall watchdog finalize + lookahead resync with a single alert beep so skipped
     or substituted ayat never leave a session stuck.
  4. Similar-verse slip side-by-side notice via Golden's whole-mushaf locator
     bridged into Tasmee3's SimilarVerseIndex.
  5. Near-twin consonant swaps (ض↔ظ, ص↔س, ط↔ت, ض↔د, etc.) flagged amber in strict
     mode only; default normal and light modes forgive them.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import QuranTranscriber
from tasmee3.config import (
    GOLDEN_LEAD_SILENCE_SECONDS,
    GOLDEN_LICENSES_DIR,
    MODEL_SIZE_BYTES,
    get_model_path,
)
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.engine.similar_verse import SimilarVerseIndex
from tasmee3.golden_engine import (
    LEAD_SILENCE_SAMPLES,
    GoldenMitigatedSession,
    find_golden_near_twin_swaps,
    get_golden_native,
)
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage

CORPUS = load_quran_corpus()
SLIP_INDEX = SimilarVerseIndex(CORPUS)
NATIVE = get_golden_native()


def _golden_words(surah: int, ayah: int) -> list[str]:
    sp = NATIVE.span(surah, ayah)
    assert sp is not None
    phonemes, cuts = sp
    edges = [0] + cuts
    return [phonemes[edges[i] : edges[i + 1]] for i in range(len(cuts))]


def _golden_ayah(surah: int, ayah: int) -> str:
    return "".join(_golden_words(surah, ayah))


# ---- Mitigation 1: Internal leading silence ---------------------------------------------------


def test_mitigation1_internal_leading_silence_constant_and_auto_feed():
    assert GOLDEN_LEAD_SILENCE_SECONDS == 1.0
    assert LEAD_SILENCE_SAMPLES == 16_000

    model_path = get_model_path()
    if not model_path.exists() or model_path.stat().st_size != MODEL_SIZE_BYTES:
        pytest.skip("model.tsm not present locally")

    tr = QuranTranscriber(model_path=model_path)
    gsess = tr.create_golden_session(CORPUS.get_ayat(1, 1, 1), mode="normal")
    try:
        assert gsess._lead_fed is False
        # Feed a tiny 0.2s slice — engine must prepend 1.0s silence automatically once
        gsess.feed_audio(np.zeros(3200, dtype=np.float32))
        assert gsess._lead_fed is True
    finally:
        gsess.close()


# ---- Mitigation 2: Extra / repeated word detection + forgiveness ------------------------------


def test_mitigation2_repeated_completed_ayah_detected_as_extra():
    """Repeating an entire completed ayah (like Track B1 case 5: repeated 1:3) flags `extra`."""
    ayat = CORPUS.get_ayat(1, 1, 4)
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        gsess.hear_phonemes(_golden_ayah(1, 1), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 2), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 3), final=True)
        # Repeat completed Ayah 3 (الرَّحْمَٰنِ الرَّحِيمِ) before Ayah 4
        gsess.hear_phonemes(_golden_ayah(1, 3), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 4), final=True)
        rep = gsess.build_report()
        assert rep.counts["extra"] == 2
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
        assert rep.score < 100.0
    finally:
        gsess.close()


def test_mitigation2_mid_ayah_inserted_extra_word_detected():
    """Inserting an unrelated extra word inside an ayah flags `extra`."""
    ayat = CORPUS.get_ayat(1, 2, 2)
    w12 = _golden_words(1, 2)
    extra_tok = _golden_words(108, 1)[2]  # الكوثر
    heard = w12[0] + w12[1] + w12[2] + extra_tok + w12[3]
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        gsess.hear_phonemes(heard, final=True)
        rep = gsess.build_report()
        assert rep.counts["extra"] >= 1
        assert any(w.status == "extra" and w.color == "red" for w in rep.words)
    finally:
        gsess.close()


def test_mitigation2_immediate_single_word_repetition_and_self_correction_forgiven():
    """Immediate repetition of a word or self-correction must remain forgiven (0 extra, 100 score)."""
    ayat = CORPUS.get_ayat(108, 2, 2)
    w108 = _golden_words(108, 2)
    # Immediate repetition of last word
    gsess_rep = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        gsess_rep.hear_phonemes("".join(w108) + w108[2], final=True)
        rep = gsess_rep.build_report()
        assert rep.counts["extra"] == 0
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
        assert rep.score == 100.0
    finally:
        gsess_rep.close()

    # Self-correction: brief wrong word (رَبِّ) then immediate right word (وَانْحَرْ) — matches Phase 1 B2
    gsess_sc = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        wrong_word = _golden_words(1, 2)[2]  # رَبِّ
        gsess_sc.hear_phonemes(w108[0] + w108[1] + wrong_word + w108[2], final=True)
        rep_sc = gsess_sc.build_report()
        assert rep_sc.counts["missing"] == 0
        assert rep_sc.counts["substituted"] == 0
        assert rep_sc.score == 100.0
    finally:
        gsess_sc.close()


# ---- Mitigation 3: Stall watchdog finalize + resync with single beep --------------------------


def test_mitigation3_lookahead_resync_recovers_from_skipped_or_substituted_ayah():
    """Substituting Ayah 2 with Ayah 3 in An-Nas 114:1-3 stalls raw Golden; resync recovers cleanly."""
    ayat = CORPUS.get_ayat(114, 1, 3)
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        gsess.hear_phonemes(_golden_ayah(114, 1), final=True)
        # Raw Golden stalls on 114:2 when 114:3 is recited twice in place of 114:2 + 114:3
        gsess.hear_phonemes(_golden_ayah(114, 3) + _golden_ayah(114, 3), final=True)
        assert gsess._stalled_resync_count >= 1
        rep = gsess.build_report()
        ayah2_errors = [w for w in rep.words if w.ayah == 2 and w.status in ("missing", "substituted")]
        assert len(ayah2_errors) >= 1
    finally:
        gsess.close()


def test_mitigation3_stall_watchdog_emits_single_beep_and_advances():
    """When live pointer stalls beyond stall_timeout_s, watchdog finalizes with ONE beep and advances."""
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(
        session_id="stall-test",
        ayat=ayat,
        surah_name_ar="الإخلاص",
        mode="normal",
    )
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", stall_timeout_s=2.0
    )
    sess.attach_golden_session(gsess)
    try:
        # Recite ayah 1 cleanly
        gsess.hear_phonemes(_golden_ayah(112, 1), final=True)
        gsess._speech_seen = True
        alerts0: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts0)
        assert sess.pointer == 4
        assert alerts0 == []

        # Pure silence past timeout must NOT mark unheard word 4 missing or advance pointer
        future_t = gsess._last_progress_wall + 5.0
        assert sess.check_stall_watchdog(now=future_t) == []
        assert sess.pointer == 4
        assert sess.slots[4].status == "hidden"

        # If an actual unconsumed wrong utterance was heard on ayah 2 and then stalls,
        # finalize it once with a single alert and advance.
        gsess._unconsumed_finals_by_ayah.setdefault(1, []).append("كلمة")
        stall_alerts = sess.check_stall_watchdog(now=future_t + 0.2)
        assert len(stall_alerts) == 1
        assert stall_alerts[0]["word_index"] == 4
        assert sess.pointer == 5
        assert sess.slots[4].status == "error"
        assert sess.slots[4].alert_played is True

        # Calling immediately again must NOT double-beep
        assert sess.check_stall_watchdog(now=future_t + 0.3) == []
    finally:
        sess.clear_audio_buffer()


# ---- Mitigation 4: Similar-verse slip side-by-side via SimilarVerseIndex ----------------------


def test_mitigation4_similar_verse_slip_detected_via_golden_locator_and_index():
    """Expected Al-Falaq 113:1-3, heard An-Nas 114:1-3 -> side-by-side slip notice for An-Nas."""
    expected_ayat = CORPUS.get_ayat(113, 1, 3)
    nas_phonemes = _golden_ayah(114, 1) + _golden_ayah(114, 2) + _golden_ayah(114, 3)
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=expected_ayat, mode="normal")
    try:
        gsess.hear_phonemes(nas_phonemes, final=True)
        rep = gsess.build_report(similar_index=SLIP_INDEX)
        assert rep.counts["missing"] + rep.counts["substituted"] >= 4
        assert rep.similar_verse_slip is not None
        slip = rep.similar_verse_slip
        assert slip["matched"]["surah"] == 114
        assert slip["expected"]["surah"] == 113
        assert len(slip["expected"]["words"]) > 0
        assert len(slip["matched"]["words"]) > 0
        assert any(w["differs"] for w in slip["matched"]["words"])
    finally:
        gsess.close()


# ---- Mitigation 5: Near-twin letters amber in strict mode only --------------------------------


def test_mitigation5_near_twin_dad_za_amber_in_strict_forgiven_in_normal_and_light():
    """الضَّالِّينَ pronounced as الظَّالِّينَ (ض↔ظ): amber in strict mode, forgiven in normal & light."""
    ayat = CORPUS.get_ayat(1, 7, 7)
    w17 = _golden_words(1, 7)
    heard_za = "".join(w17[:8]) + w17[8].replace("ض", "ظ")

    for mode in ("light", "normal", "strict"):
        gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode=mode)
        try:
            gsess.hear_phonemes(heard_za, final=True)
            rep = gsess.build_report()
            last_w = rep.words[-1]
            if mode == "strict":
                assert last_w.status == "diacritic_possible"
                assert last_w.color == "yellow"
                assert last_w.harakat_reason == "near_twin"
                assert "ض" in (last_w.note_ar or "") and "ظ" in (last_w.note_ar or "")
                assert rep.counts["diacritic_possible"] == 1
                assert rep.counts["substituted"] == 0
            else:
                assert last_w.status == "correct"
                assert last_w.color == "green"
                assert rep.counts["diacritic_possible"] == 0
                assert rep.score == 100.0
        finally:
            gsess.close()


def test_mitigation5_near_twin_helper_covers_key_pairs_and_ignores_ta_marbuta_end():
    assert find_golden_near_twin_swaps(NATIVE, "ضالين", "ظالين") == [(0, "ض", "ظ")]
    assert find_golden_near_twin_swaps(NATIVE, "صراط", "سراط") == [(0, "ص", "س")]
    assert find_golden_near_twin_swaps(NATIVE, "طعام", "تعام") == [(0, "ط", "ت")]
    assert find_golden_near_twin_swaps(NATIVE, "ضال", "دال") == [(0, "ض", "د")]
    # Word-final ta marbuta pause (ت <-> ه) must NOT trigger a false near-twin warning
    assert find_golden_near_twin_swaps(NATIVE, "رحمت", "رحمه", is_ta_marbuta_end=True) == []


# ---- Honest harakat reasons & attribution files -----------------------------------------------


def test_golden_harakat_reasons_and_bundled_attribution_licenses(tmp_path: Path):
    """Golden harakat reasons map to honest Arabic labels and license files are served offline."""
    ayat = CORPUS.get_ayat(1, 2, 2)
    w12 = _golden_words(1, 2)
    wrong_vowel = w12[0].replace("\u064e", "\u0650", 1) + "".join(w12[1:])

    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    try:
        gsess.hear_phonemes(wrong_vowel, final=True)
        rep = gsess.build_report()
        assert rep.words[0].status == "diacritic_possible"
        assert rep.words[0].color == "yellow"
        assert rep.words[0].harakat_reason == "vowel"
        assert "احتمال" in (rep.words[0].note_ar or "")
    finally:
        gsess.close()

    # Verify attribution / licence files exist and are served via /api/licenses/*
    for fname in ("TasmeeEngine-NOTICE.txt", "TasmeeEngine-MODEL_LICENSE.md", "CC-BY-SA-4.0.txt"):
        assert (GOLDEN_LICENSES_DIR / fname).exists()

    app = create_app(
        model_manager=ModelManager(model_path=tmp_path / "missing.tsm"),
        storage=LocalStorage(tmp_path / "test.db"),
    )
    client = TestClient(app)
    html = client.get("/").text
    assert "Tasmee model by Golden Quran" in html
    assert "CC BY-SA 4.0" in html
    assert "لا يغني عن الشيخ أو المعلم" in html

    for fname in ("TasmeeEngine-NOTICE.txt", "TasmeeEngine-MODEL_LICENSE.md", "CC-BY-SA-4.0.txt", "ATTRIBUTION.md"):
        r = client.get(f"/api/licenses/{fname}")
        assert r.status_code == 200 and len(r.text) > 200


# ---- Golden live path: 2-chunk confirmation before red + beep --------------------------------


def test_golden_live_mismatch_first_chunk_amber_no_alert_then_second_red_once():
    """Golden path: mismatch is amber (uncertain) on first chunk, red + 1 alert on second."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    words = _golden_words(112, 1)
    wrong_word = _golden_words(1, 2)[1]

    sess = LiveRecitationSession(
        session_id="g2",
        ayat=ayat,
        surah_name_ar="الإخلاص",
        mode="normal",
        alert_sensitivity="normal",
    )
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    sess.attach_golden_session(gsess)
    try:
        # First chunk hears word 0 correctly then a wrong word for slot 1.
        gsess.hear_phonemes(words[0] + wrong_word, final=True)
        alerts: list[dict] = []
        sess._sync_slots_from_golden(alerts)
        slot = sess.slots[1]
        assert alerts == [], "first mismatch observation must not beep"
        assert slot.status == "uncertain"
        assert slot.color == "yellow"
        assert slot.alert_played is False

        # Second chunk still mismatched: commit red + exactly one alert.
        gsess.hear_phonemes(words[2], final=True)
        alerts2: list[dict] = []
        sess._sync_slots_from_golden(alerts2)
        slot = sess.slots[1]
        assert slot.status in ("error", "missing")
        assert slot.color == "red"
        assert slot.alert_played is True
        assert any(a.get("word_index") == 1 for a in alerts2)

        # Third chunk must not repeat the alert for the already-confirmed slot.
        gsess.hear_phonemes(words[3], final=True)
        alerts3: list[dict] = []
        sess._sync_slots_from_golden(alerts3)
        assert not any(a.get("word_index") == 1 for a in alerts3)
    finally:
        gsess.close()


def test_golden_live_self_correction_before_second_chunk_stays_amber_free():
    """Golden path: a single-chunk mismatch resolved on next sync clears amber with no red/beep."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    words = _golden_words(112, 1)
    wrong_word = _golden_words(1, 2)[1]

    sess = LiveRecitationSession(session_id="g2sc", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    sess.attach_golden_session(gsess)
    try:
        gsess.hear_phonemes(words[0] + wrong_word, final=True)
        alerts: list[dict] = []
        sess._sync_slots_from_golden(alerts)
        assert alerts == []
        assert sess.slots[1].status == "uncertain"
        assert sess._golden_mismatch_seen.get(1) == 1

        # Simulate the next sync reporting the slot recitation correct (self-correction
        # before a second mismatched chunk): pending amber must clear, no alert.
        original_map = gsess.map_to_tanzil_slots
        gsess.map_to_tanzil_slots = lambda: [
            {
                "slot_index": i,
                "golden_status": "correct",
                "reason": None,
                "heard": words[i],
                "forced_kind": None,
                "near_twin_swaps": [],
                "self_corrected": i == 1,
            }
            for i in range(4)
        ]
        try:
            alerts2: list[dict] = []
            sess._sync_slots_from_golden(alerts2)
            assert alerts2 == []
            assert sess.slots[1].status == "correct"
            assert sess.slots[1].color == "green"
            assert sess.slots[1].note_ar == "صححتها بنفسك"
            assert 1 not in sess._golden_mismatch_seen
        finally:
            gsess.map_to_tanzil_slots = original_map
    finally:
        gsess.close()


# ---- Calm sensitivity: isolated single-word ASR slips are amber, real clusters stay red ----


def test_calm_isolated_wrong_word_is_amber_in_report_and_normal_strict_are_red():
    """Calm mode never marks a lone misheard word amid correct recitation as red."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    w = _golden_words(112, 1)
    wrong = _golden_words(1, 2)[1]
    heard = w[0] + wrong + w[2] + w[3]

    for sensitivity, expected_status in (("calm", "uncertain"), ("normal", "substituted"), ("strict", "substituted")):
        gsess = GoldenMitigatedSession(
            native=NATIVE,
            model_handle=None,
            ayat=ayat,
            mode="normal",
            alert_sensitivity=sensitivity,
        )
        try:
            gsess.hear_phonemes(heard, final=True)
            rep = gsess.build_report()
            word = next(x for x in rep.words if x.expected == "هُوَ")
            assert word.status == expected_status
            if sensitivity == "calm":
                assert word.color == "yellow"
                assert rep.counts["substituted"] == 0
                assert rep.counts["uncertain"] == 1
                assert rep.score < 100.0
            else:
                assert word.color == "red"
                assert rep.counts["substituted"] == 1
        finally:
            gsess.close()


def test_calm_isolated_wrong_word_live_stays_amber_without_beep_across_chunks():
    """A lone wrong word surrounded by correct words never beeps red in calm mode."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    w = _golden_words(112, 1)
    wrong = _golden_words(1, 2)[2]  # رَبِّ substituted for هُوَ

    sess = LiveRecitationSession(
        session_id="calm-isolated",
        ayat=ayat,
        surah_name_ar="الإخلاص",
        mode="normal",
    )
    gsess = GoldenMitigatedSession(native=NATIVE, model_handle=None, ayat=ayat, mode="normal")
    sess.attach_golden_session(gsess)
    try:
        gsess.hear_phonemes(w[0] + wrong + w[2], final=True)
        alerts1: list[dict] = []
        sess._sync_slots_from_golden(alerts1)
        assert alerts1 == []
        assert sess.slots[1].status == "uncertain"

        # Remaining word comes correctly; the lone word stays amber (never red/beep).
        gsess.hear_phonemes(w[3], final=True)
        alerts2: list[dict] = []
        sess._sync_slots_from_golden(alerts2)
        assert alerts2 == []
        assert sess.slots[1].status == "uncertain"
        assert sess.slots[1].alert_played is False
    finally:
        gsess.close()


def test_calm_adjacent_wrong_words_cluster_still_red():
    """Two adjacent wrong words form a real cluster and still commit red in calm mode."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    w = _golden_words(112, 1)
    wrong = _golden_words(108, 1)[0]  # إِنَّا
    heard = w[0] + wrong + wrong + w[3]

    gsess = GoldenMitigatedSession(
        native=NATIVE,
        model_handle=None,
        ayat=ayat,
        mode="normal",
        alert_sensitivity="calm",
    )
    try:
        gsess.hear_phonemes(heard, final=True)
        rep = gsess.build_report()
        assert rep.counts["substituted"] == 2
        assert rep.counts["uncertain"] == 0
    finally:
        gsess.close()


_ISTIADHA_PHONEMES = "ءَعُوذُبِللَّاهِمِنَششَّيطَانِررَّجِيم"


def test_istiadha_before_fatiha_ignored_zero_red():
    """Isti'adha before Al-Fatiha 1:1-7 must be ignored with 0 red and no preamble in heard text."""
    ayat = CORPUS.get_ayat(1, 1, 7)
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    try:
        gsess.hear_phonemes(_ISTIADHA_PHONEMES, final=True)
        # No words should have been judged or marked during preamble
        assert gsess._count_judged(gsess._committed) == 0
        for a in range(1, 8):
            gsess.hear_phonemes(_golden_ayah(1, a), final=True)
        rep = gsess.build_report()
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
        assert rep.counts["extra"] == 0
        assert "شيطان" not in (rep.transcribed_text or "")
    finally:
        gsess.close()


def test_basmala_and_istiadha_before_non_fatiha_ignored_zero_red():
    """Isti'adha + optional basmala before Al-Ikhlas 112:1-4 must be ignored with 0 red."""
    ayat = CORPUS.get_ayat(112, 1, 4)
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    try:
        gsess.hear_phonemes(_ISTIADHA_PHONEMES, final=True)
        gsess.hear_phonemes(_golden_ayah(1, 1), final=True)  # optional basmala
        assert gsess._count_judged(gsess._committed) == 0
        for a in range(1, 5):
            gsess.hear_phonemes(_golden_ayah(112, a), final=True)
        rep = gsess.build_report()
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
        assert rep.counts["extra"] == 0
    finally:
        gsess.close()


def test_repeated_istiadha_mid_session_ignored_no_penalty():
    """Repeated isti'adha mid-session after a pause must be ignored with 0 penalty."""
    ayat = CORPUS.get_ayat(1, 1, 4)
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    try:
        gsess.hear_phonemes(_golden_ayah(1, 1), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 2), final=True)
        gsess.hear_phonemes(_ISTIADHA_PHONEMES, final=True)  # mid-session pause + isti'adha
        gsess.hear_phonemes(_golden_ayah(1, 3), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 4), final=True)
        rep = gsess.build_report()
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
        assert rep.counts["extra"] == 0
    finally:
        gsess.close()


def test_deliberate_mistake_after_istiadha_preamble_still_caught():
    """A deliberate mistake after isti'adha preamble must still be caught."""
    ayat = CORPUS.get_ayat(1, 1, 4)
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    try:
        gsess.hear_phonemes(_ISTIADHA_PHONEMES, final=True)
        gsess.hear_phonemes(_golden_ayah(1, 1), final=True)
        gsess.hear_phonemes(_golden_ayah(1, 2), final=True)
        # Deliberately skip Ayah 3 and recite Ayah 4
        gsess.hear_phonemes(_golden_ayah(1, 4), final=True)
        rep = gsess.build_report()
        assert rep.counts["missing"] >= 2
    finally:
        gsess.close()


def test_istiadha_alone_keeps_timer_zero_and_waiting_then_fatiha_starts_clean():
    """Isti'adha alone keeps recitation_started=False, timer=0, 0 marks; then Fatiha starts cleanly."""
    ayat = CORPUS.get_ayat(1, 1, 7)
    sess = LiveRecitationSession(
        session_id="wait-fatiha", ayat=ayat, surah_name_ar="الفاتحة", mode="normal", alert_sensitivity="calm"
    )
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    sess.attach_golden_session(gsess)
    try:
        # Isti'adha alone for 10s of silence/preamble -> timer stays 0, waiting_for_start=True, 0 marks
        gsess.hear_phonemes(_ISTIADHA_PHONEMES, final=True)
        alerts0: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts0)
        snap0 = sess.snapshot()
        assert snap0.recitation_started is False
        assert snap0.to_dict()["waiting_for_start"] is True
        assert sess.total_duration_seconds == 0.0
        assert alerts0 == []
        assert all(s.status == "hidden" for s in sess.slots)

        # Now recite Al-Fatiha 1:1-7 cleanly -> starts on basmala (ayah 1), 0 red
        for a in range(1, 8):
            gsess.hear_phonemes(_golden_ayah(1, a), final=True)
        alerts1: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts1)
        assert sess.recitation_started is True
        assert alerts1 == []
        rep = gsess.build_report()
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
    finally:
        sess.clear_audio_buffer()


def test_basmala_before_baqarah_keeps_timer_zero_until_alif_lam_mim():
    """Basmala before Al-Baqarah 2:1-2 does not start tasmee; starts at الم with 0 false marks."""
    ayat = CORPUS.get_ayat(2, 1, 2)
    sess = LiveRecitationSession(
        session_id="wait-baqarah", ayat=ayat, surah_name_ar="البقرة", mode="normal", alert_sensitivity="calm"
    )
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    sess.attach_golden_session(gsess)
    try:
        # Optional basmala before Al-Baqarah -> ignored, timer stays 0, waiting_for_start=True
        gsess.hear_phonemes(_golden_ayah(1, 1), final=True)
        alerts0: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts0)
        assert sess.recitation_started is False
        assert sess.total_duration_seconds == 0.0
        assert alerts0 == []
        assert all(s.status == "hidden" for s in sess.slots)

        # Recite الم (2:1) -> tasmee starts now with 0 false marks
        gsess.hear_phonemes(_golden_ayah(2, 1), final=True)
        alerts1: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts1)
        assert sess.recitation_started is True
        assert alerts1 == []
        assert sess.slots[0].status == "correct"
    finally:
        sess.clear_audio_buffer()


def test_split_istiadha_chunks_ignored_and_fatiha_starts_clean():
    """Real-session replay: split isti'adha chunks ('لله من الشيطان الرج' + 'يم') ignored, Fatiha 0 red."""
    ayat = CORPUS.get_ayat(1, 1, 7)
    sess = LiveRecitationSession(
        session_id="split-istiadha", ayat=ayat, surah_name_ar="الفاتحة", mode="normal", alert_sensitivity="calm"
    )
    gsess = GoldenMitigatedSession(
        native=NATIVE, model_handle=None, ayat=ayat, mode="normal", alert_sensitivity="calm"
    )
    sess.attach_golden_session(gsess)
    try:
        gsess.hear_phonemes("لَّاهِمِنَشَّيطَانِرَّج", final=True)
        gsess.hear_phonemes("ِيم", final=True)
        alerts0: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts0)
        assert sess.recitation_started is False
        assert alerts0 == []
        for a in range(1, 8):
            gsess.hear_phonemes(_golden_ayah(1, a), final=True)
        alerts1: list[dict] = []
        with sess.lock:
            sess._sync_slots_from_golden(alerts1)
        assert sess.recitation_started is True
        rep = gsess.build_report()
        assert rep.counts["missing"] == 0
        assert rep.counts["substituted"] == 0
    finally:
        sess.clear_audio_buffer()
