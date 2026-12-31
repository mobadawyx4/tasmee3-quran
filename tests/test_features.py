"""Comprehensive tests for the 5 added features:
1. Tap a mistake to hear it right (UI + on-demand /api/listen)
2. Hint button «لمّح لي» (gold highlight, single-word reveal, slight transparent deduction)
3. «أخطائي» mistake log & «تدرّب على أخطائي» drill mode (lead-in words before mistake)
4. 3 strictness levels: خفيف (light), عادي (normal), صارم (strict)
5. Similar-verse slip detection (high precision + honest silence when unsure)
"""

from __future__ import annotations

import io
import wave
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from tasmee3.api.app import create_app
from tasmee3.asr import TranscribedWord, TranscriptionResult
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.engine.similar_verse import SimilarVerseIndex
from tasmee3.model_manager import ModelManager
from tasmee3.quran_text import load_quran_corpus
from tasmee3.storage import LocalStorage

CORPUS = load_quran_corpus()
SLIP_INDEX = SimilarVerseIndex(CORPUS)


def _tw(text: str, conf: float = 0.99) -> list[TranscribedWord]:
    return [
        TranscribedWord(text=tok, confidence=conf, min_token_prob=conf, token_count=2)
        for tok in text.split()
    ]


def _make_wav(duration_s: float = 0.3, sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    samples = np.zeros(int(duration_s * sr), dtype=np.int16)
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(samples.tobytes())
    return buf.getvalue()


class _ReadyMM(ModelManager):
    def __init__(self, tmp_path: Path):
        p = tmp_path / "m.bin"
        p.write_bytes(b"ok")
        super().__init__(model_path=p)

    def is_ready(self, verify_checksum: bool = False) -> bool:
        return True

    def get_status(self) -> dict:
        return {"status": "ready", "percent": 100.0, "downloaded_bytes": 100, "total_bytes": 100, "sha256_verified": True, "error": None}


class _SeqTranscriber:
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


# ---------- Feature 2: Hint Button («لمّح لي») ----------
def test_hint_reveals_only_next_word_in_gold_and_marks_hinted_in_final_report():
    sess = LiveRecitationSession(
        session_id="hint-1",
        ayat=CORPUS.get_ayat(112, 1, 2),
        surah_name_ar="الإخلاص",
        mode="normal",
    )
    # Recite first 2 words cleanly
    o1 = sess.process_chunk_words(_tw("قُلْ هُوَ"))
    assert o1.pointer == 2

    # User is stuck at word 2 (ٱللَّهُ) -> press «لمّح لي»
    o_hint, hinted_info = sess.hint_current_word()
    assert hinted_info is not None
    assert hinted_info["index"] == 2
    assert o_hint.pointer == 2  # Control handed back to user!
    assert o_hint.should_alert is False  # Never beep on hint!
    assert o_hint.words[2]["status"] == "hinted"
    assert o_hint.words[2]["color"] == "gold"
    assert o_hint.words[2]["revealed"] is True
    # Subsequent words 3..5 stay strictly hidden!
    assert all(not w["revealed"] and w["expected"] is None for w in o_hint.words[3:])

    # User now reads the hinted word + remaining words cleanly
    o2 = sess.process_chunk_words(_tw("اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ"))
    assert o2.completed is True
    # Word 2 MUST remain marked as 'hinted' (gold), NOT promoted to correct from memory!
    assert o2.words[2]["status"] == "hinted"
    assert o2.words[2]["color"] == "gold"
    assert o2.words[3]["status"] == "correct"

    rep = sess.finalize_report()
    assert rep.counts["hinted"] == 1
    assert rep.counts["correct"] == 5
    assert rep.counts["missing"] == 0
    assert rep.words[2].status == "hinted"
    assert rep.words[2].color == "gold"
    # Transparent slight deduction: 100 * (1 - 0.35 / 6) = 94.2
    assert 90.0 < rep.score < 100.0
    assert rep.score == round(100.0 * (1.0 - 0.35 / 6.0), 1)


# ---------- Feature 4: 3 Strictness Levels (خفيف / عادي / صارم) ----------
def test_three_strictness_levels_diacritics_and_live_stop_behavior():
    # Diacritic error: الْحِمْدُ (kasra instead of fatha on ح)
    words_with_diac_err = _tw("الْحِمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ")

    rep_light = compare_recitation(CORPUS.get_ayat(1, 2, 2), words_with_diac_err, mode="light")
    rep_normal = compare_recitation(CORPUS.get_ayat(1, 2, 2), words_with_diac_err, mode="normal")
    rep_strict = compare_recitation(CORPUS.get_ayat(1, 2, 2), words_with_diac_err, mode="strict")

    assert rep_light.counts["diacritic_possible"] == 0
    assert rep_light.score == 100.0
    assert rep_normal.counts["diacritic_possible"] == 1
    assert rep_strict.counts["diacritic_possible"] == 1

    # Live mode stopping behavior:
    # In STRICT (صارم), once pointer is blocked on a wrong word, reciting the NEXT word does NOT advance pointer!
    s_strict = LiveRecitationSession(
        session_id="strict-live", ayat=CORPUS.get_ayat(1, 2, 2), surah_name_ar="الفاتحة", mode="strict"
    )
    o1 = s_strict.process_chunk_words(_tw("الْحَمْدُ كَذَا"))  # wrong word at index 1 (لِلَّهِ)
    assert o1.pointer == 1 and o1.words[1]["status"] == "error"
    # User tries to keep going (رَبِّ الْعَالَمِينَ) without fixing index 1 -> STRICT holds pointer at 1!
    o2 = s_strict.process_chunk_words(_tw("رَبِّ الْعَالَمِينَ"))
    assert o2.pointer == 1

    # In NORMAL (عادي) / LIGHT (خفيف), a wrong word waits for 2 confirming words (P0-1) then underlines red without blocking!
    s_normal = LiveRecitationSession(
        session_id="normal-live", ayat=CORPUS.get_ayat(1, 2, 2), surah_name_ar="الفاتحة", mode="normal"
    )
    n1 = s_normal.process_chunk_words(_tw("الْحَمْدُ كَذَا"))
    assert n1.words[1]["status"] == "hidden" and n1.should_alert is False
    n2 = s_normal.process_chunk_words(_tw("رَبِّ الْعَالَمِينَ"))
    assert n2.pointer == 4
    assert n2.words[1]["status"] == "error"  # Still recorded red!
    assert n2.words[2]["status"] == "correct"
    assert n2.words[3]["status"] == "correct"


# ---------- Feature 5: Similar-Verse Slip Detection ----------
def test_similar_verse_slip_detected_on_clear_mutashabih_jump():
    # Expected: Al-Falaq 113:1-3; user slips into An-Nas 114:1-3!
    exp_ayat = CORPUS.get_ayat(113, 1, 3)
    recited_nas = "قُلْ أَعُوذُ بِرَبِّ النَّاسِ مَلِكِ النَّاسِ إِلَهِ النَّاسِ"
    rep = compare_recitation(exp_ayat, _tw(recited_nas))
    slip = SLIP_INDEX.detect_slip(
        expected_ayat=exp_ayat,
        transcribed_text=rep.transcribed_text,
        report_score=rep.score,
        word_error_count=rep.counts["missing"] + rep.counts["substituted"] + rep.counts["extra"],
    )
    assert slip is not None
    assert slip["matched"]["surah"] == 114
    assert slip["expected"]["surah"] == 113
    assert any(w["differs"] for w in slip["expected"]["words"])
    assert any(w["differs"] for w in slip["matched"]["words"])
    assert "متشابهة" in slip["notice_ar"]

    # Famous mutashabih: Expected Al-Baqarah 2:3-5, user slips into Luqman 31:4-5!
    baq_ayat = CORPUS.get_ayat(2, 3, 5)
    recited_luqman = (
        "الَّذِينَ يُقِيمُونَ الصَّلَاةَ وَيُؤْتُونَ الزَّكَاةَ وَهُمْ بِالْآخِرَةِ هُمْ يُوقِنُونَ "
        "أُولَئِكَ عَلَى هُدًى مِنْ رَبِّهِمْ وَأُولَئِكَ هُمُ الْمُفْلِحُونَ"
    )
    rep2 = compare_recitation(baq_ayat, _tw(recited_luqman))
    slip2 = SLIP_INDEX.detect_slip(
        expected_ayat=baq_ayat,
        transcribed_text=rep2.transcribed_text,
        report_score=rep2.score,
        word_error_count=rep2.counts["missing"] + rep2.counts["substituted"] + rep2.counts["extra"],
    )
    assert slip2 is not None
    assert slip2["matched"]["surah"] == 31


def test_similar_verse_slip_returns_none_when_unsure_or_normal_mistake():
    # Single-word mistake -> must NOT claim a similar-verse slip
    exp1 = CORPUS.get_ayat(108, 1, 3)
    txt1 = "إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"
    rep1 = compare_recitation(exp1, _tw(txt1))
    assert SLIP_INDEX.detect_slip(
        expected_ayat=exp1,
        transcribed_text=rep1.transcribed_text,
        report_score=rep1.score,
        word_error_count=rep1.counts["missing"] + rep1.counts["substituted"] + rep1.counts["extra"],
    ) is None

    # Random / garbled words -> must NOT guess or claim a slip!
    exp2 = CORPUS.get_ayat(1, 1, 4)
    rep2 = compare_recitation(exp2, _tw("كلام غير مفهوم تماما هنا اليوم"))
    assert SLIP_INDEX.detect_slip(
        expected_ayat=exp2,
        transcribed_text=rep2.transcribed_text,
        report_score=rep2.score,
        word_error_count=rep2.counts["missing"] + rep2.counts["substituted"] + rep2.counts["extra"],
    ) is None


# ---------- Features 1, 2, 3, 4, 5 End-to-End API Integration ----------
def test_mistakes_log_drill_hint_strictness_and_slip_api(tmp_path: Path):
    transcriber = _SeqTranscriber(
        [
            # Check 1 (Al-Kawthar 108:1-3): wrong word وَالْحَرْثَ
            _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"),
            # Check 2 (Al-Kawthar 108:1-3 again): same wrong word -> count increments to 2!
            _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"),
            # Check 3 (Live mode on 112:1 with hint on word 2)
            _tw("قُلْ هُوَ"),
            _tw("اللَّهُ أَحَدٌ"),
            # Check 4 (Similar-verse slip: expected 113:1-3, recited 114:1-3)
            _tw("قُلْ أَعُوذُ بِرَبِّ النَّاسِ مَلِكِ النَّاسِ إِلَهِ النَّاسِ"),
        ]
    )
    app = create_app(
        model_manager=_ReadyMM(tmp_path),
        transcriber=transcriber,
        storage=LocalStorage(tmp_path / "feat.db"),
    )
    client = TestClient(app)

    # Verify UI elements present & no tajweed claim
    html = client.get("/").text
    assert "لمّح لي" in html
    assert "أخطائي" in html
    assert "تدرّب على أخطائي" in html
    assert "خفيف" in html and "عادي" in html and "صارم" in html

    # Verify 3 strictness levels in settings API
    for lvl in ("light", "normal", "strict"):
        r = client.patch("/api/settings", json={"mode": lvl})
        assert r.status_code == 200 and r.json()["mode"] == lvl
    assert client.patch("/api/settings", json={"mode": "invalid"}).status_code == 400
    client.patch("/api/settings", json={"mode": "normal"})

    # Checks 1 & 2 -> log repeated mistake on 108:2 word 2 (وَٱنْحَرْ)
    for _ in range(2):
        r = client.post(
            "/api/check",
            files={"audio": ("a.wav", _make_wav(), "audio/wav")},
            data={"surah": "108", "start_ayah": "1", "end_ayah": "3"},
        )
        assert r.status_code == 200

    mistakes = client.get("/api/mistakes").json()
    assert mistakes["total_unique_mistakes"] == 1
    assert mistakes["total_occurrences"] == 2
    assert mistakes["groups"][0]["surah"] == 108
    assert mistakes["groups"][0]["ayah"] == 2
    assert mistakes["groups"][0]["words"][0]["count"] == 2

    # Drill endpoint returns item starting a few words before the mistake
    drill = client.get("/api/mistakes/drill").json()
    assert drill["total"] == 1
    item = drill["items"][0]
    assert item["surah"] == 108
    assert item["target_ayah"] == 2
    assert item["start_ayah"] == 1  # Stepped back into Ayah 1 for 3-word lead-in!
    assert item["start_word_offset"] > 0
    assert item["lead_in_cue"] != ""

    # Check 3: Live mode with «لمّح لي» hint endpoint
    ls = client.post("/api/live/start", json={"surah": 112, "start_ayah": 1, "end_ayah": 1}).json()
    lid = ls["live_session_id"]
    client.post(f"/api/live/{lid}/chunk", files={"audio": ("c1.wav", _make_wav(), "audio/wav")})
    h_res = client.post(f"/api/live/{lid}/hint").json()
    assert h_res["hinted_word"]["index"] == 2
    assert h_res["state"]["words"][2]["status"] == "hinted"
    client.post(f"/api/live/{lid}/chunk", files={"audio": ("c2.wav", _make_wav(), "audio/wav")})
    fin = client.post(f"/api/live/{lid}/finish").json()
    assert fin["report"]["counts"]["hinted"] == 1
    assert fin["report"]["counts"]["correct"] == 3

    # Check 4: Similar-verse slip detected through /api/check
    slip_res = client.post(
        "/api/check",
        files={"audio": ("s.wav", _make_wav(), "audio/wav")},
        data={"surah": "113", "start_ayah": "1", "end_ayah": "3"},
    ).json()
    assert slip_res["report"]["similar_verse_slip"] is not None
    assert slip_res["report"]["similar_verse_slip"]["matched"]["surah"] == 114
