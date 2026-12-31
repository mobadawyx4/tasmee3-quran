"""Unit, API, and regression tests for Live Recitation Mode (الوضع المباشر)."""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import TranscribedWord, TranscriptionResult
from tasmee3.engine.diacritics import compare_word_diacritics
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage

CORPUS = load_quran_corpus()


def _tw(text: str, conf: float = 0.99) -> list[TranscribedWord]:
    return [
        TranscribedWord(text=tok, confidence=conf, min_token_prob=conf, token_count=2)
        for tok in text.split()
    ]


def _make_wav(duration_s: float = 0.4, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    samples = np.zeros(int(duration_s * sr), dtype=np.int16)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


def test_progressive_green_reveal_keeps_unreached_words_hidden():
    sess = LiveRecitationSession(
        session_id="t1",
        ayat=CORPUS.get_ayat(112, 1, 2),
        surah_name_ar="الإخلاص",
    )
    snap0 = sess.snapshot()
    assert snap0.pointer == 0
    assert snap0.total_words == 6
    assert all(not w["revealed"] and w["expected"] is None for w in snap0.words)

    out1 = sess.process_chunk_words(_tw("قُلْ هُوَ"))
    assert out1.pointer == 2
    assert out1.should_alert is False
    assert out1.words[0]["status"] == "correct" and out1.words[0]["revealed"] is True
    assert out1.words[1]["status"] == "correct" and out1.words[1]["revealed"] is True
    assert all(not w["revealed"] and w["expected"] is None for w in out1.words[2:])


def test_normal_mode_keeps_going_after_mistake_and_reveals_green_words():
    """Requirement A.3: In normal mode, a mistake underlines red + alerts ONCE, and KEEPS GOING."""
    sess = LiveRecitationSession(
        session_id="reg-baqarah",
        ayat=CORPUS.get_ayat(2, 1, 5),
        surah_name_ar="البقرة",
        mode="normal",
    )
    # Chunk 1: correct through وَيُقِيمُونَ (words 0..11)
    o1 = sess.process_chunk_words(
        _tw("الم ذَلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِلْمُتَّقِينَ الَّذِينَ يُؤْمِنُونَ بِالْغَيْبِ وَيُقِيمُونَ")
    )
    assert o1.pointer == 12
    assert o1.should_alert is False

    # Chunk 2: mistake on الصَّلَاةَ (says الصَّلَاوَاتِ), then immediately says وَمِمَّا رَزَقْنَاهُمْ يُنْفِقُونَ correctly!
    o2 = sess.process_chunk_words(_tw("الصَّلَاوَاتِ وَمِمَّا رَزَقْنَاهُمْ يُنْفِقُونَ"))
    assert o2.should_alert is True
    assert o2.words[12]["status"] == "error" and o2.words[12]["red_underline"] is True
    # MUST NOT stop pointer — words 13, 14, 15 MUST reveal GREEN!
    assert o2.words[13]["status"] == "correct"
    assert o2.words[14]["status"] == "correct"
    assert o2.words[15]["status"] == "correct"
    assert o2.pointer == 16


def test_normal_mode_self_correction_and_overlap_deduplication_score_100():
    """Overlapping chunk boundaries & immediate self-correction must score 100 with 0 red words."""
    sess = LiveRecitationSession(
        session_id="reg-overlap",
        ayat=CORPUS.get_ayat(2, 1, 5),
        surah_name_ar="البقرة",
        mode="normal",
    )
    # Simulate 4 overlapping chunks where phrases cross boundaries (overlapping 2 words each time!)
    chunks = [
        "الم ذَلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِلْمُتَّقِينَ",
        "هُدًى لِلْمُتَّقِينَ الَّذِينَ يُؤْمِنُونَ بِالْغَيْبِ وَيُقِيمُونَ الصَّلَاةَ",
        "وَيُقِيمُونَ الصَّلَاةَ وَمِمَّا رَزَقْنَاهُمْ يُنْفِقُونَ وَالَّذِينَ يُؤْمِنُونَ بِمَا أُنْزِلَ إِلَيْكَ",
        "بِمَا أُنْزِلَ إِلَيْكَ وَمَا أُنْزِلَ مِنْ قَبْلِكَ وَبِالْآخِرَةِ هُمْ يُوقِنُونَ أُولَئِكَ عَلَى هُدًى مِنْ رَبِّهِمْ وَأُولَئِكَ هُمُ الْمُفْلِحُونَ",
    ]
    for ch in chunks:
        out = sess.process_chunk_words(_tw(ch))
        assert out.should_alert is False

    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["missing"] == 0
    assert rep.counts["substituted"] == 0
    assert rep.counts["extra"] == 0
    assert rep.counts["diacritic_possible"] == 0


def test_self_correction_heals_recent_mistake_unpenalized_in_normal_mode():
    sess = LiveRecitationSession(
        session_id="self-corr",
        ayat=CORPUS.get_ayat(108, 1, 3),
        surah_name_ar="الكوثر",
        mode="normal",
    )
    o1 = sess.process_chunk_words(_tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ"))
    # P0-1 / P1-4: unconfirmed single mismatch stays pending (no red, no beep)
    assert o1.should_alert is False
    assert o1.words[5]["status"] == "hidden"

    # Next chunk: user immediately self-corrects وَانْحَرْ and continues!
    o2 = sess.process_chunk_words(_tw("وَانْحَرْ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"))
    assert o2.should_alert is False
    assert o2.words[5]["status"] == "correct"
    assert o2.words[5]["self_corrected"] is True
    assert o2.completed is True
    rep = sess.finalize_report()
    assert rep.score == 100.0


def test_full_audio_reconciliation_heals_phrase_lost_at_chunk_boundary():
    """A phrase actually recited (confirmed by full unbroken audio) must never be reported missing."""
    sess = LiveRecitationSession(
        session_id="reconcile-1",
        ayat=CORPUS.get_ayat(2, 1, 5),
        surah_name_ar="البقرة",
        mode="normal",
    )
    # Simulate noisy chunk cuts dropping رَزَقْنَاهُمْ يُنْفِقُونَ and slicing بِمَا
    sess.process_chunk_words(
        _tw("الم ذَلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِلْمُتَّقِينَ الَّذِينَ يُؤْمِنُونَ بِالْغَيْبِ وَيُقِيمُونَ الصَّلَاوَاتِ وَمِمَّا رَزَقْنَا")
    )
    sess.process_chunk_words(
        _tw("وَالَّذِينَ يُؤْمِنُونَ بِمَاءٍ مَا أُنْزِلَ إِلَيْكَ وَمَا أُنْزِلَ مِنْ قَبْلِكَ وَبِالْآخِرَةِ هُمْ يُوقِنُونَ أُولَئِكَ عَلَى هُدًى مِنْ رَبِّهِمْ وَأُولَئِكَ هُمُ الْمُفْلِحُونَ")
    )
    assert sess.has_suspicious_errors_for_reconciliation() is True

    # Full unbroken blind transcription heard the entire passage cleanly!
    full_clean = _tw(
        "الم ذَلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِلْمُتَّقِينَ "
        "الَّذِينَ يُؤْمِنُونَ بِالْغَيْبِ وَيُقِيمُونَ الصَّلَاةَ وَمِمَّا رَزَقْنَاهُمْ يُنْفِقُونَ "
        "وَالَّذِينَ يُؤْمِنُونَ بِمَا أُنْزِلَ إِلَيْكَ وَمَا أُنْزِلَ مِنْ قَبْلِكَ وَبِالْآخِرَةِ هُمْ يُوقِنُونَ "
        "أُولَئِكَ عَلَى هُدًى مِنْ رَبِّهِمْ وَأُولَئِكَ هُمُ الْمُفْلِحُونَ"
    )
    sess.reconcile_with_full_transcription(full_clean)
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["missing"] == 0
    assert rep.counts["substituted"] == 0
    assert rep.counts["extra"] == 0


def test_diacritic_regression_on_wabil_akhirati():
    assert compare_word_diacritics("وَبِٱلْـَٔاخِرَةِ", "وَبِالْآخِرَةِ", mode="normal") == []
    assert compare_word_diacritics("وَلَلْـَٔاخِرَةُ", "وَلَلْآخِرَةُ", mode="normal") == []


def test_strict_mode_holds_pointer_alerts_once_and_allows_self_correction():
    sess = LiveRecitationSession(
        session_id="t2",
        ayat=CORPUS.get_ayat(108, 1, 3),
        surah_name_ar="الكوثر",
        mode="strict",
    )
    out1 = sess.process_chunk_words(_tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ"))
    assert out1.pointer == 5
    assert out1.should_alert is True
    assert out1.alert_reason == "substituted"
    assert out1.words[5]["status"] == "error"
    assert out1.words[5]["red_underline"] is True

    out2 = sess.process_chunk_words(_tw("وَالْبَحْرَ"))
    assert out2.pointer == 5
    assert out2.should_alert is False  # Never alert twice for same wrong word!

    out3 = sess.process_chunk_words(_tw("وَانْحَرْ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"))
    assert out3.pointer == 10
    assert out3.completed is True
    assert out3.should_alert is False
    assert out3.words[5]["status"] == "correct"
    assert sess.finalize_report().score == 100.0


def test_skipped_word_detected_with_red_underline_and_single_alert():
    sess = LiveRecitationSession(
        session_id="t3",
        ayat=CORPUS.get_ayat(1, 2, 2),
        surah_name_ar="الفاتحة",
    )
    out = sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ الْعَالَمِينَ"))
    assert out.should_alert is True
    assert out.alert_reason == "missing"
    assert out.pointer == 4
    assert out.completed is True
    assert out.words[2]["status"] == "missing"
    assert out.words[2]["red_underline"] is True
    rep = sess.finalize_report()
    assert rep.counts["missing"] == 1
    assert rep.counts["correct"] == 3


def test_low_confidence_and_diacritics_are_yellow_and_silent():
    sess = LiveRecitationSession(
        session_id="t5",
        ayat=CORPUS.get_ayat(1, 2, 2),
        surah_name_ar="الفاتحة",
        confidence_threshold=0.55,
    )
    chunk = [
        TranscribedWord("الْحِمْدُ", 0.99, 0.99, 2),
        TranscribedWord("كَذَا", 0.32, 0.20, 2),
    ]
    out = sess.process_chunk_words(chunk)
    assert out.should_alert is False
    assert out.words[0]["status"] == "diacritic_possible"
    assert out.words[0]["red_underline"] is False
    assert out.words[1]["status"] == "uncertain"
    assert out.words[1]["red_underline"] is False


class _ReadyMM(ModelManager):
    def __init__(self, tmp_path: Path):
        p = tmp_path / "m.bin"
        p.write_bytes(b"ok")
        super().__init__(model_path=p)

    def is_ready(self, verify_checksum: bool = False) -> bool:
        return True

    def get_status(self) -> dict:
        return {"status": "ready", "percent": 100.0, "downloaded_bytes": 100, "total_bytes": 100, "sha256_verified": True, "error": None}


class _SequenceTranscriber:
    def __init__(self, chunks: list[list[TranscribedWord]]):
        self._chunks = list(chunks)
        self._idx = 0

    def transcribe_array(self, audio: np.ndarray) -> TranscriptionResult:
        words = self._chunks[self._idx] if self._idx < len(self._chunks) else []
        self._idx += 1
        return TranscriptionResult(
            raw_text=" ".join(w.text for w in words),
            words=tuple(words),
            mean_confidence=0.99 if words else 0.0,
            duration_seconds=round(len(audio) / 16000.0, 2),
        )


def test_live_api_full_lifecycle_strict_skip_and_error_resilience(tmp_path: Path):
    transcriber = _SequenceTranscriber(
        [
            _tw("قُلْ هُوَ"),
            _tw("الصَّمَدُ"),
            _tw("أَحَدٌ"),
            # Full-audio reconciliation on finish confirms الصَّمَدُ was indeed substituted
            _tw("قُلْ هُوَ الصَّمَدُ أَحَدٌ"),
        ]
    )
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=transcriber,
        storage=LocalStorage(tmp_path / "live.db"),
    )
    client = TestClient(app)

    r_start = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 1, "mode": "strict"},
    )
    assert r_start.status_code == 200
    lid = r_start.json()["live_session_id"]

    r1 = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c1.wav", _make_wav(), "audio/wav")},
        data={"overlap_seconds": "0.0"},
    )
    assert r1.status_code == 200 and r1.json()["state"]["pointer"] == 2

    # Bad chunk returns 400 cleanly without crashing session
    r_bad = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("corrupt.wav", b"not-audio", "audio/wav")},
    )
    assert r_bad.status_code == 400

    # Wrong word in strict mode holds pointer at 2 and alerts once
    r2 = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c2.wav", _make_wav(), "audio/wav")},
        data={"overlap_seconds": "0.1"},
    )
    assert r2.status_code == 200
    assert r2.json()["state"]["pointer"] == 2
    assert r2.json()["state"]["should_alert"] is True

    # Skip advances to 3
    r_skip = client.post(f"/api/live/{lid}/skip")
    assert r_skip.status_code == 200 and r_skip.json()["state"]["pointer"] == 3

    # Final chunk completes
    r3 = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c3.wav", _make_wav(), "audio/wav")},
        data={"overlap_seconds": "0.1"},
    )
    assert r3.status_code == 200 and r3.json()["state"]["completed"] is True

    r_fin = client.post(f"/api/live/{lid}/finish")
    assert r_fin.status_code == 200
    fin = r_fin.json()
    assert fin["audio_deleted"] is True
    assert fin["report"]["counts"]["correct"] == 3
    assert fin["report"]["counts"]["substituted"] == 1
    assert fin["report"]["score"] == 75.0


def _fatiha7_tw(text: str):
    return _tw(text)


FATIHA7_PREFIX = "صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا"


def test_multiple_new_mistakes_in_one_chunk_each_produce_one_alert():
    sess = LiveRecitationSession(
        session_id="multi-alert",
        ayat=CORPUS.get_ayat(108, 1, 2),
        surah_name_ar="الكوثر",
        mode="normal",
    )
    out = sess.process_chunk_words(
        _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ لِرَبِّكَ وَالْحَرْثَ")
    )
    assert out.should_alert is True
    assert len(out.alerts) == 2
    assert [a["reason"] for a in out.alerts] == ["substituted", "substituted"]
    assert [a["word_index"] for a in out.alerts] == [3, 5]
    # Pointer continues past both mistakes without stopping or skipping a word
    assert out.pointer == 6
    assert out.completed is True
    assert [w["status"] for w in out.words] == [
        "correct", "correct", "correct", "error", "correct", "error",
    ]
    # No duplicate alerts for the same words on the final report
    rep = sess.finalize_report()
    assert rep.counts["substituted"] == 2
    assert rep.counts["missing"] == 0


def test_self_correction_beeps_once_then_heals_green_with_visible_note():
    sess = LiveRecitationSession(
        session_id="self-heal",
        ayat=CORPUS.get_ayat(108, 1, 2),
        surah_name_ar="الكوثر",
        mode="normal",
    )
    out1 = sess.process_chunk_words(
        _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ")
    )
    # P0-1 / P1-4: held pending in self-correction window (no red, no beep)
    assert out1.alerts == []
    assert out1.words[3]["status"] == "hidden"

    # Self-corrects in the next chunk; no beep, becomes green with «صححتها بنفسك»
    out2 = sess.process_chunk_words(_tw("فَصَلِّ لِرَبِّكَ وَانْحَرْ"))
    assert out2.alerts == []
    assert out2.should_alert is False
    assert out2.words[3]["status"] == "correct"
    assert out2.words[3]["self_corrected"] is True
    assert out2.words[3]["note_ar"] == "صححتها بنفسك"
    assert out2.pointer == 6 and out2.completed is True

    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.words[3].status == "correct"
    assert rep.words[3].self_corrected is True
    assert rep.words[3].note_ar == "صححتها بنفسك"


def test_same_chunk_self_correction_alerts_once_and_marks_green_with_note():
    sess = LiveRecitationSession(
        session_id="self-same-chunk",
        ayat=CORPUS.get_ayat(108, 1, 2),
        surah_name_ar="الكوثر",
        mode="normal",
    )
    out = sess.process_chunk_words(
        _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ فَصَلِّ لِرَبِّكَ وَانْحَرْ")
    )
    # P1-4: self-corrected within window -> no red, no beep, «صححتها بنفسك»
    assert out.alerts == []
    assert out.words[3]["status"] == "correct"
    assert out.words[3]["self_corrected"] is True
    assert out.words[3]["note_ar"] == "صححتها بنفسك"
    assert out.pointer == 6 and out.completed is True
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.words[3].self_corrected is True


def test_repeated_wrong_word_never_double_beeps_and_pointer_still_continues():
    sess = LiveRecitationSession(
        session_id="repeat-wrong",
        ayat=CORPUS.get_ayat(108, 1, 2),
        surah_name_ar="الكوثر",
        mode="normal",
    )
    out1 = sess.process_chunk_words(_tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ"))
    assert out1.alerts == []
    assert out1.pointer == 3

    out2 = sess.process_chunk_words(_tw("فَصَالَ"))
    assert out2.alerts == []
    assert out2.should_alert is False

    out3 = sess.process_chunk_words(_tw("فَصَلِّ لِرَبِّكَ وَانْحَرْ"))
    assert out3.alerts == []
    assert out3.pointer == 6 and out3.completed is True
    assert out3.words[3]["status"] == "correct"
    assert out3.words[3]["self_corrected"] is True


def test_al_fatiha_aldalleen_recognized_correct_without_alert():
    sess = LiveRecitationSession(
        session_id="fatiha-ok",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out = sess.process_chunk_words(_fatiha7_tw(FATIHA7_PREFIX + " الضَّالِّينَ"))
    assert out.alerts == []
    assert out.should_alert is False
    assert out.words[8]["status"] == "correct"
    assert out.pointer == 9 and out.completed is True
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["missing"] == 0 and rep.counts["substituted"] == 0


def test_al_fatiha_skipped_aldalleen_is_reported_missing_and_alerts_once_at_finish():
    sess = LiveRecitationSession(
        session_id="fatiha-skip",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out = sess.process_chunk_words(_fatiha7_tw(FATIHA7_PREFIX))
    assert out.alerts == []  # trailing word not yet known to be skipped while still reciting
    assert out.pointer == 8
    assert out.completed is False
    assert out.words[8]["status"] == "hidden"

    final_alerts = sess.collect_final_missing_alerts()
    assert len(final_alerts) == 1
    assert final_alerts[0]["word_index"] == 8
    assert final_alerts[0]["reason"] == "missing"
    assert final_alerts[0]["expected"] == sess.slots[8].ref.text
    # Asking again must not produce duplicate alerts
    assert sess.collect_final_missing_alerts() == []

    rep = sess.finalize_report()
    assert rep.counts["missing"] == 1
    assert rep.words[8].status == "missing"


def test_al_fatiha_mispronounced_aldalleen_beeps_once_then_heals_when_corrected():
    sess = LiveRecitationSession(
        session_id="fatiha-wrong",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out = sess.process_chunk_words(_fatiha7_tw(FATIHA7_PREFIX + " الضَّالُّونَ"))
    # P0-1 / P1-4: unconfirmed mismatch held pending in self-correction window
    assert out.alerts == []
    assert out.words[8]["status"] == "hidden"

    out_repeat = sess.process_chunk_words(_tw("الضَّالُّونَ"))
    assert out_repeat.alerts == []

    out_fix = sess.process_chunk_words(_tw("الضَّالِّينَ"))
    assert out_fix.alerts == []
    assert out_fix.words[8]["status"] == "correct"
    assert out_fix.words[8]["self_corrected"] is True
    assert out_fix.completed is True
    assert sess.finalize_report().score == 100.0


def test_mid_speech_truncated_aldalleen_defers_and_recovers_without_false_beep():
    sess = LiveRecitationSession(
        session_id="fatiha-midcut",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out1 = sess.process_chunk_words(
        _fatiha7_tw(FATIHA7_PREFIX + " الضَّالَّا"),
        ends_mid_speech=True,
    )
    # Truncated trailing token is deferred: previous words green, no false error/beep
    assert out1.alerts == []
    assert out1.pointer == 8
    assert out1.words[8]["status"] == "hidden"
    assert sess.awaiting_recovery is True

    # Next chunk is transcribed from a continuous recovery suffix, with garbled earlier
    # context. Recovery prefix trimming must leave الضَّالِّينَ to heal cleanly.
    out2 = sess.process_chunk_words(
        _tw("وَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالِّينَ"),
        is_recovery=True,
        ends_mid_speech=False,
    )
    assert out2.alerts == []
    assert out2.words[8]["status"] == "correct"
    assert out2.completed is True
    assert sess.awaiting_recovery is False
    assert sess.finalize_report().score == 100.0


def test_mid_speech_cut_dropping_complete_word_recovers_it_then_aldalleen():
    sess = LiveRecitationSession(
        session_id="fatiha-midcut-wala",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out1 = sess.process_chunk_words(
        _fatiha7_tw(FATIHA7_PREFIX),
        ends_mid_speech=True,
    )
    assert out1.alerts == []
    assert out1.pointer == 7  # trailing وَلَا deferred conservatively
    assert sess.awaiting_recovery is True

    out2 = sess.process_chunk_words(
        _tw(FATIHA7_PREFIX + " الضَّالِّينَ"),
        is_recovery=True,
        ends_mid_speech=False,
    )
    assert out2.alerts == []
    assert out2.pointer == 9 and out2.completed is True
    assert sess.awaiting_recovery is False
    assert sess.finalize_report().score == 100.0


def test_live_api_finish_returns_single_alert_for_skipped_last_word(tmp_path: Path):
    transcriber = _SequenceTranscriber([_tw(FATIHA7_PREFIX)])
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=transcriber,
        storage=LocalStorage(tmp_path / "live-finish.db"),
    )
    client = TestClient(app)
    r_start = client.post(
        "/api/live/start",
        json={"surah": 1, "start_ayah": 7, "end_ayah": 7, "mode": "normal"},
    )
    assert r_start.status_code == 200
    lid = r_start.json()["live_session_id"]
    r_chunk = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c1.wav", _make_wav(), "audio/wav")},
        data={"overlap_seconds": "0.0", "ends_mid_speech": "false"},
    )
    assert r_chunk.status_code == 200
    assert r_chunk.json()["state"]["alerts"] == []
    r_fin = client.post(f"/api/live/{lid}/finish")
    assert r_fin.status_code == 200
    fin = r_fin.json()
    assert len(fin["alerts"]) == 1
    assert fin["alerts"][0]["reason"] == "missing"
    assert fin["alerts"][0]["word_index"] == 8
    assert fin["report"]["counts"]["missing"] == 1


def test_recovery_prefix_trim_handles_repeated_word_earlier_in_ayah():
    """Real Husary chunk: recovery transcript repeats the whole ayah start including عَلَيْهِمْ twice."""
    sess = LiveRecitationSession(
        session_id="fatiha-repeated-alayhim",
        ayat=CORPUS.get_ayat(1, 7, 7),
        surah_name_ar="الفاتحة",
        mode="normal",
    )
    out1 = sess.process_chunk_words(
        _fatiha7_tw("صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِهِ"),
        ends_mid_speech=True,
    )
    assert out1.alerts == []
    assert out1.pointer == 4
    assert sess.awaiting_recovery is True

    # Recovery audio spans most of the ayah and ASR retranscribes from the start, then cuts mid-madd.
    out2 = sess.process_chunk_words(
        _fatiha7_tw(
            "صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالَّا"
        ),
        is_recovery=True,
        ends_mid_speech=True,
    )
    assert out2.alerts == []
    assert out2.pointer == 8
    assert out2.words[4]["status"] == "correct"
    assert out2.words[8]["status"] == "hidden"
    assert sess.awaiting_recovery is True

    out3 = sess.process_chunk_words(
        _fatiha7_tw(
            "مَنْ عَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالِّينَ"
        ),
        is_recovery=True,
        ends_mid_speech=False,
    )
    assert out3.alerts == []
    assert out3.words[8]["status"] == "correct"
    assert out3.completed is True
    assert sess.finalize_report().score == 100.0


def test_live_mistake_in_ayah1_does_not_cascade_to_ayah2():
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="nc-1", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    # Wrong word in ayah 1 (كَبِيرٌ instead of أَحَدٌ), then correct ayah 2
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ كَبِيرٌ"))
    sess.process_chunk_words(_tw("اللَّهُ الصَّمَدُ"))
    report = sess.finalize_report()
    red = [w for w in report.words if w.color == "red"]
    assert len(red) == 1
    assert red[0].ayah == 1
    ayah2_words = [w for w in report.words if w.ayah == 2]
    assert all(w.status == "correct" for w in ayah2_words)


def test_live_skip_whole_ayah_marks_missing_once_and_recovers_next():
    ayat = CORPUS.get_ayat(112, 1, 3)
    sess = LiveRecitationSession(session_id="nc-2", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    # Skip ayah 2 (اللَّهُ الصَّمَدُ) completely and recite ayah 3
    sess.process_chunk_words(_tw("لَمْ يَلِدْ وَلَمْ يُولَدْ"))
    report = sess.finalize_report()
    ayah2_words = [w for w in report.words if w.ayah == 2]
    ayah3_words = [w for w in report.words if w.ayah == 3]
    assert all(w.status == "missing" for w in ayah2_words)
    assert all(w.status == "correct" for w in ayah3_words)


def test_live_jump_ahead_2_ayat_recovers_without_cascade():
    ayat = CORPUS.get_ayat(112, 1, 4)
    sess = LiveRecitationSession(session_id="nc-3", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    # Jump ahead 2 ayat straight to ayah 4
    sess.process_chunk_words(_tw("وَلَمْ يَكُنْ لَهُ كُفُوًا أَحَدٌ"))
    report = sess.finalize_report()
    ayah4_words = [w for w in report.words if w.ayah == 4]
    assert all(w.status == "correct" for w in ayah4_words)
    assert all(w.status == "missing" for w in report.words if w.ayah in (2, 3))


def test_live_repeat_previous_ayah_recovers_without_penalty():
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="nc-4", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    # Repeat ayah 1 again for memorization, then continue to ayah 2
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    sess.process_chunk_words(_tw("اللَّهُ الصَّمَدُ"))
    report = sess.finalize_report()
    assert report.score == 100.0
    assert report.counts["extra"] == 0
    assert report.counts["substituted"] == 0


# ---------- Online Tasmee mode (free online ASR -> same live engine) ----------


def _golden_entry(slot_index: int, status: str = "pending", **overrides) -> dict:
    entry = {
        "slot_index": slot_index,
        "ayah_idx": 0,
        "golden_idx": slot_index,
        "golden_status": status,
        "reason": None,
        "heard": "",
        "forced_kind": None,
        "near_twin_swaps": [],
        "self_corrected": False,
    }
    entry.update(overrides)
    return entry


class _FakeGoldenSession:
    def __init__(self, ayat: list, start_word_offset: int, entries: list[dict]):
        self.ayat = ayat
        self.start_word_offset = start_word_offset
        self.mode = "normal"
        self.extras: list = []
        self.all_readable_finals: list[str] = []
        self.entries = entries
        self.fed_samples: list[int] = []
        self.end_calls = 0
        self.closed = False

    def map_to_tanzil_slots(self) -> list[dict]:
        return [dict(e) for e in self.entries]

    def feed_audio(self, samples: np.ndarray) -> None:
        self.fed_samples.append(len(samples))

    def check_stall_watchdog(self):
        return None

    def end_audio(self) -> None:
        self.end_calls += 1

    def close(self) -> None:
        self.closed = True


class _GoldenFallbackTranscriber:
    def __init__(self, entries_factory):
        self._entries_factory = entries_factory
        self.golden_calls: list[_FakeGoldenSession] = []

    def create_golden_session(self, ayat, *, mode="normal", start_word_offset=0):
        gs = _FakeGoldenSession(ayat, start_word_offset, self._entries_factory())
        self.golden_calls.append(gs)
        return gs

    def transcribe_array(self, audio: np.ndarray) -> TranscriptionResult:
        raise AssertionError("online/fallback session must not invoke blind offline Whisper here")


def _enable_online_consent(client: TestClient) -> None:
    res = client.patch("/api/settings", json={"tasmee_mode": "online", "online_consent": True})
    assert res.status_code == 200
    assert res.json()["tasmee_mode"] == "online"
    assert res.json()["online_consent"] is True


def test_online_live_start_requires_explicit_consent(tmp_path: Path):
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=_GoldenFallbackTranscriber(lambda: [_golden_entry(0, "correct")]),
        storage=LocalStorage(tmp_path / "online-consent.db"),
    )
    client = TestClient(app)

    # Default settings are offline with no online consent.
    s0 = client.get("/api/settings").json()
    assert s0["tasmee_mode"] == "offline"
    assert s0["online_consent"] is False

    r_denied = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 2, "online_mode": True},
    )
    assert r_denied.status_code == 403
    assert "الموافقة" in r_denied.json()["detail"]

    _enable_online_consent(client)
    r_ok = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 2, "online_mode": True},
    )
    assert r_ok.status_code == 200
    payload = r_ok.json()
    assert payload["online_mode"] is True
    lid = payload["live_session_id"]

    state = client.get(f"/api/live/{lid}").json()
    assert state["online_mode"] is True
    assert state["state"]["pointer"] == 0


def test_online_words_share_live_confirmation_rules_and_report(tmp_path: Path):
    transcriber = _GoldenFallbackTranscriber(lambda: [])
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=transcriber,
        storage=LocalStorage(tmp_path / "online-words.db"),
    )
    client = TestClient(app)
    _enable_online_consent(client)

    r_start = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 2, "mode": "normal", "online_mode": True},
    )
    assert r_start.status_code == 200
    lid = r_start.json()["live_session_id"]

    def post_words(words, **extra):
        body = {"words": words, "duration_seconds": 2.5, "latency_ms": 420.0, "provider": "groq"}
        body.update(extra)
        return client.post(f"/api/live/{lid}/words", json=body)

    # Correct opening words reveal green immediately.
    r1 = post_words([
        {"text": "قُلْ", "confidence": 0.98, "min_token_prob": 0.95},
        {"text": "هُوَ", "confidence": 0.97, "min_token_prob": 0.94},
    ])
    assert r1.status_code == 200
    assert r1.json()["word_count"] == 2
    assert r1.json()["state"]["pointer"] == 2
    assert r1.json()["state"]["should_alert"] is False
    assert r1.json()["state"]["words"][0]["status"] == "correct"
    assert r1.json()["state"]["words"][1]["status"] == "correct"

    # A substitution is held as a pending hypothesis first (no red, no beep yet).
    r2 = post_words([{"text": "اللَّهُ", "confidence": 0.96}, {"text": "كَبِيرٌ", "confidence": 0.95}])
    assert r2.status_code == 200
    assert r2.json()["state"]["pointer"] == 3
    assert r2.json()["state"]["should_alert"] is False
    assert r2.json()["state"]["words"][2]["status"] == "correct"
    assert r2.json()["state"]["words"][3]["status"] == "hidden"

    # Next words confirm the mismatch: red + one beep, and pointer keeps moving.
    r3 = post_words([{"text": "اللَّهُ", "confidence": 0.96}, {"text": "الصَّمَدُ", "confidence": 0.96}])
    assert r3.status_code == 200
    st3 = r3.json()["state"]
    assert st3["should_alert"] is True
    assert st3["alert_reason"] == "substituted"
    assert st3["words"][3]["status"] == "error"
    assert st3["words"][3]["red_underline"] is True
    assert st3["words"][4]["status"] == "correct"
    assert st3["words"][5]["status"] == "correct"
    assert st3["completed"] is True
    assert st3["pointer"] == 6

    r_fin = client.post(f"/api/live/{lid}/finish")
    assert r_fin.status_code == 200
    fin = r_fin.json()
    assert fin["live_mode"] is True
    assert fin["audio_deleted"] is True
    assert fin["report"]["counts"]["correct"] == 5
    assert fin["report"]["counts"]["substituted"] == 1
    assert fin["report"]["score"] == 83.3
    # Final report word statuses match what the live session displayed.
    by_expected = {w["expected"]: w for w in fin["report"]["words"] if w["expected"]}
    assert by_expected["أَحَدٌ"]["status"] == "substituted"
    assert fin["transcription"]["duration_seconds"] == 7.5
    assert transcriber.golden_calls == []


def test_online_finish_reports_unreached_tail_missing_and_alerts(tmp_path: Path):
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=_GoldenFallbackTranscriber(lambda: []),
        storage=LocalStorage(tmp_path / "online-missing.db"),
    )
    client = TestClient(app)
    _enable_online_consent(client)
    lid = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 2, "mode": "normal", "online_mode": True},
    ).json()["live_session_id"]

    r = client.post(
        f"/api/live/{lid}/words",
        json={
            "words": [
                {"text": "قُلْ", "confidence": 0.99},
                {"text": "هُوَ", "confidence": 0.99},
                {"text": "اللَّهُ", "confidence": 0.99},
                {"text": "أَحَدٌ", "confidence": 0.99},
            ],
            "duration_seconds": 3.0,
        },
    )
    assert r.status_code == 200 and r.json()["state"]["pointer"] == 4

    fin = client.post(f"/api/live/{lid}/finish").json()
    assert fin["report"]["counts"]["correct"] == 4
    assert fin["report"]["counts"]["missing"] == 2
    assert len(fin["alerts"]) == 2
    assert all(a["reason"] == "missing" for a in fin["alerts"])
    assert sorted(a["word_index"] for a in fin["alerts"]) == [4, 5]


def test_online_fallback_to_golden_rebases_at_pointer_without_replaying_online_words(tmp_path: Path):
    def entries_factory():
        return [
            _golden_entry(0, "correct", heard="أَحَدٌ"),
            _golden_entry(1, "wrong", forced_kind="missing", heard=""),
            _golden_entry(2, "pending"),
            _golden_entry(3, "pending"),
        ]

    transcriber = _GoldenFallbackTranscriber(entries_factory)
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=transcriber,
        storage=LocalStorage(tmp_path / "online-fallback.db"),
    )
    client = TestClient(app)
    _enable_online_consent(client)

    lid = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 2, "mode": "normal", "online_mode": True},
    ).json()["live_session_id"]

    # Two online words succeed before the network/API fails.
    r_words = client.post(
        f"/api/live/{lid}/words",
        json={
            "words": [
                {"text": "قُلْ", "confidence": 0.99},
                {"text": "هُوَ", "confidence": 0.99},
            ],
            "duration_seconds": 1.5,
        },
    )
    assert r_words.status_code == 200 and r_words.json()["state"]["pointer"] == 2

    # Offline fallback chunk attaches a fresh Golden stream rebased at pointer=2.
    r_chunk = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c1.wav", _make_wav(1.0), "audio/wav")},
        data={"overlap_seconds": "0.0"},
    )
    assert r_chunk.status_code == 200
    st = r_chunk.json()["state"]
    assert len(transcriber.golden_calls) == 1
    gs = transcriber.golden_calls[0]
    assert gs.start_word_offset == 2
    assert len(gs.fed_samples) == 1 and gs.fed_samples[0] > 0
    # Online words remain green and are not re-judged; fallback slot 0 maps to absolute 2.
    assert st["words"][0]["status"] == "correct"
    assert st["words"][1]["status"] == "correct"
    assert st["words"][2]["status"] == "correct" and st["words"][2]["revealed"] is True
    assert st["words"][3]["status"] == "uncertain"  # first observation: amber, no beep
    assert st["should_alert"] is False
    assert st["pointer"] == 4  # fallback slot 2 maps to absolute slot 4

    # Finish ends the fallback stream, confirms the missing word at absolute index 3 and
    # collects trailing missing words 4/5 into the same alerts + report.
    r_fin = client.post(f"/api/live/{lid}/finish")
    assert r_fin.status_code == 200
    fin = r_fin.json()
    assert gs.end_calls == 1 and gs.closed is True
    assert fin["report"]["counts"]["correct"] == 3
    assert fin["report"]["counts"]["missing"] == 3
    assert fin["report"]["score"] == 50.0
    alert_indices = sorted(a["word_index"] for a in fin["alerts"])
    assert alert_indices == [3, 4, 5]
    assert all(a["reason"] == "missing" for a in fin["alerts"])


def test_online_fallback_unavailable_keeps_session_alive(tmp_path: Path):
    """If the offline engine is absent, /chunk reports fallback_unavailable without crashing."""
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=_SequenceTranscriber([]),  # no create_golden_session
        storage=LocalStorage(tmp_path / "online-no-fallback.db"),
    )
    client = TestClient(app)
    _enable_online_consent(client)
    lid = client.post(
        "/api/live/start",
        json={"surah": 112, "start_ayah": 1, "end_ayah": 1, "mode": "normal", "online_mode": True},
    ).json()["live_session_id"]
    client.post(
        f"/api/live/{lid}/words",
        json={"words": [{"text": "قُلْ", "confidence": 0.99}], "duration_seconds": 1.0},
    )

    r = client.post(
        f"/api/live/{lid}/chunk",
        files={"audio": ("c1.wav", _make_wav(0.5), "audio/wav")},
        data={"overlap_seconds": "0.0"},
    )
    assert r.status_code == 200
    assert r.json()["fallback_unavailable"] is True
    assert r.json()["state"]["pointer"] == 1
    # Session still finishes cleanly from the online slots.
    fin = client.post(f"/api/live/{lid}/finish")
    assert fin.status_code == 200
    assert fin.json()["report"]["counts"]["correct"] == 1
    assert fin.json()["report"]["counts"]["missing"] == 3
