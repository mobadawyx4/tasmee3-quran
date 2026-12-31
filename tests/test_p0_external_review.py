"""P0 & P1 external review regression suite (T1-T15).

Covers:
- P0-1 No cascade (pending hypotheses, commit on 2-3 confirming words, resync within 2-3 words)
- P0-2 False alarms (unified normalization, accepted variants, long madd, per-pair near-letter thresholds)
- P0-3 Repetition (recent 5-8 word history, ayah restart, mid-ayah repeat, natural text repeat)
- P1-4 Self-correction (1-2 words / ~1.5s window -> «صححتها بنفسك», no final red/penalty/beep)
"""

from __future__ import annotations

from tasmee3.asr import TranscribedWord
from tasmee3.engine.compare import compare_recitation
from tasmee3.engine.live import LiveRecitationSession
from tasmee3.engine.normalize import normalize_word
from tasmee3.engine.variants import is_accepted_variant, normalize_variant_key
from tasmee3.quran_text import Ayah, load_quran_corpus

CORPUS = load_quran_corpus()


def _tw(text: str, conf: float = 0.94) -> list[TranscribedWord]:
    return [TranscribedWord(tok, conf, conf, 1) for tok in text.split()]


def test_t1_substituted_word_then_correct_is_1_red_and_resyncs():
    """T1: substituted word then correct = 1 red; pending until 2-3 words confirm."""
    ayat = CORPUS.get_ayat(1, 2, 2)  # الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ
    sess = LiveRecitationSession(session_id="t1", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")

    # Word 0 correct, word 1 substituted -> held pending (no red, no beep yet)
    o1 = sess.process_chunk_words(_tw("الْحَمْدُ بِلَّهِ"))
    assert o1.alerts == []
    assert o1.words[1]["status"] == "hidden"

    # Next 2 words confirm substitution -> 1 red, 1 beep, resynced cleanly
    o2 = sess.process_chunk_words(_tw("رَبِّ الْعَالَمِينَ"))
    assert len(o2.alerts) == 1
    assert o2.words[1]["color"] == "red"
    assert o2.words[2]["color"] == "green"
    assert o2.words[3]["color"] == "green"
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) == 1
    assert rep.counts["substituted"] == 1


def test_t2_skip_1_word_is_1_missing():
    """T2: skip 1 word = 1 missing, no cascade."""
    ayat = CORPUS.get_ayat(1, 1, 2)
    sess = LiveRecitationSession(session_id="t2", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    # Skip الرَّحِيمِ (word 3) and continue cleanly into ayah 2
    sess.process_chunk_words(_tw("بِسْمِ اللَّهِ الرَّحْمَٰنِ"))
    o2 = sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    assert len(o2.alerts) == 1
    assert o2.alerts[0]["reason"] == "missing"
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) == 1
    assert rep.counts["missing"] == 1
    assert rep.counts["substituted"] == 0


def test_t3_two_consecutive_errors_max_2_red():
    """T3: 2 consecutive errors = max 2 red, then resyncs green."""
    ayat = CORPUS.get_ayat(1, 1, 2)
    sess = LiveRecitationSession(session_id="t3", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    sess.process_chunk_words(_tw("بِسْمِ كَذَا وَكَذَا الرَّحِيمِ الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) <= 2
    assert rep.counts["correct"] >= 6


def test_t4_error_at_ayah_end_does_not_leak():
    """T4: error at ayah end does not leak into next ayah."""
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="t4", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ كَبِيرٌ"))
    sess.process_chunk_words(_tw("اللَّهُ الصَّمَدُ"))
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) == 1
    assert reds[0].ayah == 1
    ayah2_words = [w for w in rep.words if w.ayah == 2]
    assert all(w.color == "green" for w in ayah2_words)


def test_t5_correct_plus_noise_is_0_red():
    """T5: correct + low-confidence noise = 0 red (amber only, no beep)."""
    ayat = CORPUS.get_ayat(1, 2, 2)
    sess = LiveRecitationSession(session_id="t5", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    chunk = [
        TranscribedWord("الْحَمْدُ", 0.95, 0.95, 1),
        TranscribedWord("لِلَّهِ", 0.94, 0.94, 1),
        TranscribedWord("ضوضاء", 0.40, 0.40, 1),
        TranscribedWord("الْعَالَمِينَ", 0.93, 0.93, 1),
    ]
    out = sess.process_chunk_words(chunk)
    assert out.alerts == []
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) == 0


def test_t6_long_madd_accepted():
    """T6: long madd elongation accepted as green (0 red)."""
    assert is_accepted_variant("الضَّالِّينَ", "الضااالين")
    assert is_accepted_variant("السَّمَاءِ", "السماااء")
    ayat = [Ayah(1, 7, "صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالِّينَ")]
    rep = compare_recitation(
        ayat,
        _tw("صراط الذين أنعمت عليهم غير المغضوب عليهم ولا الضااالين", 0.90),
    )
    assert rep.counts["substituted"] == 0
    assert rep.score == 100.0


def test_t7_dad_pronounced_za_is_red():
    """T7: ض pronounced ظ = red when high confidence; amber when below per-pair threshold."""
    ayat = [Ayah(1, 7, "وَلَا الضَّالِّينَ")]
    # High confidence >= 0.78 -> RED
    rep_high = compare_recitation(
        ayat,
        [TranscribedWord("ولا", 0.95, 0.95, 1), TranscribedWord("الظالين", 0.88, 0.88, 1)],
        alert_sensitivity="calm",
    )
    assert rep_high.counts["substituted"] == 1
    assert rep_high.words[1].color == "red"

    # Borderline confidence < 0.78 (per-pair threshold for ض/ظ) -> AMBER, never red
    rep_mid = compare_recitation(
        ayat,
        [TranscribedWord("ولا", 0.95, 0.95, 1), TranscribedWord("الظالين", 0.74, 0.74, 1)],
        alert_sensitivity="calm",
    )
    assert rep_mid.counts["substituted"] == 0
    assert rep_mid.words[1].color == "yellow"


def test_t8_normalization_rahman_variants_match():
    """T8: unified normalization matches all الرحمن variants."""
    variants = ("الرحمن", "الرحمان", "الرَّحْمَٰنِ", "الرحمٰن")
    for v in variants:
        assert normalize_variant_key(v) == normalize_word(v)
        assert is_accepted_variant("الرَّحْمَٰنِ", v)


def test_t9_repeat_word_no_penalty():
    """T9: repeating a recent word moves pointer back with no penalty."""
    ayat = CORPUS.get_ayat(1, 2, 2)
    sess = LiveRecitationSession(session_id="t9", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ"))
    o2 = sess.process_chunk_words(_tw("لِلَّهِ"))
    assert o2.alerts == []
    o3 = sess.process_chunk_words(_tw("رَبِّ الْعَالَمِينَ"))
    assert o3.alerts == []
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["extra"] == 0


def test_t10_repeat_ayah_no_penalty():
    """T10: restarting an ayah (2-3 words from ayah start) = ayah repeat, no penalty."""
    ayat = CORPUS.get_ayat(1, 1, 2)
    sess = LiveRecitationSession(session_id="t10", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    sess.process_chunk_words(_tw("بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"))
    o2 = sess.process_chunk_words(_tw("بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"))
    assert o2.alerts == []
    o3 = sess.process_chunk_words(_tw("الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    assert o3.alerts == []
    rep = sess.finalize_report()
    assert rep.score == 100.0


def test_t11_repeat_mid_ayah_no_penalty():
    """T11: repeating from mid-ayah moves pointer back with no penalty."""
    ayat = CORPUS.get_ayat(1, 7, 7)
    sess = LiveRecitationSession(session_id="t11", ayat=ayat, surah_name_ar="الفاتحة", mode="normal")
    sess.process_chunk_words(_tw("صِرَاطَ الَّذِينَ أَنْعَمْتَ عَلَيْهِمْ"))
    o2 = sess.process_chunk_words(_tw("أَنْعَمْتَ عَلَيْهِمْ غَيْرِ الْمَغْضُوبِ عَلَيْهِمْ وَلَا الضَّالِّينَ"))
    assert o2.alerts == []
    rep = sess.finalize_report()
    assert rep.score == 100.0


def test_t12_natural_repeat_in_text_not_misread_as_repetition():
    """T12: natural repeated words in Quranic text (e.g. كَلَّا سَيَعْلَمُونَ ثُمَّ كَلَّا سَيَعْلَمُونَ) advance normally."""
    ayat = CORPUS.get_ayat(78, 4, 5)
    sess = LiveRecitationSession(session_id="t12", ayat=ayat, surah_name_ar="النبأ", mode="normal")
    o1 = sess.process_chunk_words(_tw("كَلَّا سَيَعْلَمُونَ"))
    o2 = sess.process_chunk_words(_tw("ثُمَّ كَلَّا سَيَعْلَمُونَ"))
    assert o1.alerts == []
    assert o2.alerts == []
    assert o2.completed is True
    rep = sess.finalize_report()
    assert rep.score == 100.0


def test_t13_self_correction_within_1_2_words():
    """T13: self-correction within 1-2 words -> «صححتها بنفسك», no final red/penalty/beep."""
    ayat = CORPUS.get_ayat(108, 1, 2)
    sess = LiveRecitationSession(session_id="t13", ayat=ayat, surah_name_ar="الكوثر", mode="normal")
    o1 = sess.process_chunk_words(_tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ"))
    assert o1.alerts == []
    o2 = sess.process_chunk_words(_tw("فَصَلِّ لِرَبِّكَ وَانْحَرْ"))
    assert o2.alerts == []
    assert o2.words[3]["self_corrected"] is True
    assert o2.words[3]["note_ar"] == "صححتها بنفسك"
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert rep.counts["substituted"] == 0


def test_t14_self_correction_within_time_window():
    """T14: self-correction within ~1.5s window -> «صححتها بنفسك», no red/beep."""
    ayat = CORPUS.get_ayat(112, 1, 1)
    sess = LiveRecitationSession(session_id="t14", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    o1 = sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ وَاحِدٌ"))
    assert o1.alerts == []
    # Immediately within 1.5s window, user corrects to أَحَدٌ
    o2 = sess.process_chunk_words(_tw("أَحَدٌ"))
    assert o2.alerts == []
    assert o2.words[3]["self_corrected"] is True
    assert o2.words[3]["note_ar"] == "صححتها بنفسك"
    rep = sess.finalize_report()
    assert rep.score == 100.0


def test_t15_uncorrected_mistake_commits_after_confirming_words():
    """T15: un-corrected mistake commits once next 2 words confirm it (1 red, 1 beep)."""
    ayat = CORPUS.get_ayat(108, 1, 2)
    sess = LiveRecitationSession(session_id="t15", ayat=ayat, surah_name_ar="الكوثر", mode="normal")
    o1 = sess.process_chunk_words(_tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَالَ"))
    assert o1.alerts == []
    o2 = sess.process_chunk_words(_tw("لِرَبِّكَ وَانْحَرْ"))
    assert len(o2.alerts) == 1
    assert o2.words[3]["color"] == "red"
    assert o2.words[4]["color"] == "green"
    assert o2.words[5]["color"] == "green"
    rep = sess.finalize_report()
    assert rep.counts["substituted"] == 1
    assert rep.counts["correct"] == 5


def test_istiadha_plus_correct_ayah_is_0_red():
    """Isti'adha (short & long variants) + correct ayah = 0 red, no beep, score 100."""
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="ist-1", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    # Isti'adha alone: pointer waits at 0, no beep, no extra
    o1 = sess.process_chunk_words(_tw("أعوذ بالله السميع العليم من الشيطان الرجيم"))
    assert o1.alerts == []
    assert o1.pointer == 0
    assert o1.extra_words == []
    o2 = sess.process_chunk_words(_tw("قُلْ هُوَ اللَّهُ أَحَدٌ"))
    # Mid-session isti'adha before restarting/continuing
    o3 = sess.process_chunk_words(_tw("أعوذ بالله من الشيطان الرجيم اللَّهُ الصَّمَدُ"))
    assert o2.alerts == []
    assert o3.alerts == []
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert sum(1 for w in rep.words if w.color == "red") == 0


def test_basmala_plus_correct_is_0_red():
    """Basmala prefix before starting/restarting an ayah = 0 red, no beep, score 100."""
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="basm-1", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    o1 = sess.process_chunk_words(_tw("بسم الله الرحمن الرحيم قُلْ هُوَ اللَّهُ أَحَدٌ"))
    o2 = sess.process_chunk_words(_tw("بسم الله الرحمن الرحيم اللَّهُ الصَّمَدُ"))
    assert o1.alerts == []
    assert o2.alerts == []
    rep = sess.finalize_report()
    assert rep.score == 100.0
    assert sum(1 for w in rep.words if w.color == "red") == 0


def test_istiadha_then_mistake_only_mistake_word_red():
    """Isti'adha then mistake = only the mistake word is red."""
    ayat = CORPUS.get_ayat(112, 1, 2)
    sess = LiveRecitationSession(session_id="ist-err", ayat=ayat, surah_name_ar="الإخلاص", mode="normal")
    sess.process_chunk_words(_tw("أعوذ بالله من الشيطان الرجيم قُلْ هُوَ اللَّهُ كَبِيرٌ"))
    sess.process_chunk_words(_tw("اللَّهُ الصَّمَدُ"))
    rep = sess.finalize_report()
    reds = [w for w in rep.words if w.color == "red"]
    assert len(reds) == 1
    assert reds[0].expected == "أَحَدٌ"
