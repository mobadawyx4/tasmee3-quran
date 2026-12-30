"""Deterministic unit tests for the two-layer Quran comparison engine."""

from __future__ import annotations

import pytest

from tasmee3.asr import TranscribedWord
from tasmee3.engine.compare import compare_recitation
from tasmee3.quran_text import load_quran_corpus

CORPUS = load_quran_corpus()


def _tw(text: str, conf: float = 0.99) -> list[TranscribedWord]:
    return [
        TranscribedWord(text=tok, confidence=conf, min_token_prob=conf, token_count=2)
        for tok in text.split()
    ]


def test_exact_gate1_asr_outputs_score_100_without_false_alarms():
    # Al-Fatiha 1:1-4 (real Gate 1 blind ASR output)
    r1 = compare_recitation(
        CORPUS.get_ayat(1, 1, 4),
        _tw("بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ الرَّحْمَنِ الرَّحِيمِ مَالِكِ يَوْمِ الدِّينِ"),
    )
    assert r1.score == 100.0
    assert r1.counts == {
        "correct": 13,
        "missing": 0,
        "extra": 0,
        "substituted": 0,
        "uncertain": 0,
        "diacritic_possible": 0,
        "hinted": 0,
    }

    # Al-Ikhlas 112:1-4 (includes Uthmani idgham يَكُن لَّهُۥ vs ASR يَكُنْ لَهُ)
    r2 = compare_recitation(
        CORPUS.get_ayat(112, 1, 4),
        _tw("قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ لَمْ يَلِدْ وَلَمْ يُولَدْ وَلَمْ يَكُنْ لَهُ كُفُوًا أَحَدٌ"),
    )
    assert r2.score == 100.0
    assert r2.counts["missing"] == 0
    assert r2.counts["extra"] == 0
    assert r2.counts["substituted"] == 0
    assert r2.counts["diacritic_possible"] == 0

    # Al-Kawthar 108:1-3
    r3 = compare_recitation(
        CORPUS.get_ayat(108, 1, 3),
        _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَانْحَرْ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"),
    )
    assert r3.score == 100.0
    assert r3.counts["diacritic_possible"] == 0


def test_missing_word_detection():
    # Omit الصَّمَدُ in Al-Ikhlas 112:1-2
    report = compare_recitation(
        CORPUS.get_ayat(112, 1, 2),
        _tw("قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ"),
    )
    assert report.counts["missing"] == 1
    assert report.counts["substituted"] == 0
    assert report.counts["extra"] == 0
    missing = [w for w in report.words if w.status == "missing"]
    assert len(missing) == 1
    assert missing[0].color == "red"
    assert "صَّمَدُ" in (missing[0].expected or "")
    assert report.score < 100.0


def test_extra_word_detection():
    # Insert extra word الْكَرِيمِ in Al-Fatiha 1:2
    report = compare_recitation(
        CORPUS.get_ayat(1, 2, 2),
        _tw("الْحَمْدُ لِلَّهِ رَبِّ الْكَرِيمِ الْعَالَمِينَ"),
    )
    assert report.counts["extra"] == 1
    assert report.counts["missing"] == 0
    assert report.counts["substituted"] == 0
    extra = [w for w in report.words if w.status == "extra"]
    assert len(extra) == 1
    assert extra[0].color == "red"
    assert extra[0].actual == "الْكَرِيمِ"


def test_substituted_word_detection():
    # Substitute وَانْحَرْ -> وَالْحَرْثَ in Al-Kawthar 108:2
    report = compare_recitation(
        CORPUS.get_ayat(108, 1, 3),
        _tw("إِنَّا أَعْطَيْنَاكَ الْكَوْثَرَ فَصَلِّ لِرَبِّكَ وَالْحَرْثَ إِنَّ شَانِئَكَ هُوَ الْأَبْتَرُ"),
    )
    assert report.counts["substituted"] == 1
    assert report.counts["missing"] == 0
    assert report.counts["extra"] == 0
    subs = [w for w in report.words if w.status == "substituted"]
    assert len(subs) == 1
    assert subs[0].color == "red"
    assert subs[0].actual == "وَالْحَرْثَ"
    assert "وَٱنْحَرْ" == subs[0].expected


def test_repeated_words_and_similar_ayat_alignment():
    # Surah Al-Kafirun 109:1-6 has repeated phrases & يَٰٓأَيُّهَا (1 word Uthmani -> 2 words ASR)
    # Full correct recitation with 2-word يَا أَيُّهَا
    full_correct = (
        "قُلْ يَا أَيُّهَا الْكَافِرُونَ "
        "لَا أَعْبُدُ مَا تَعْبُدُونَ "
        "وَلَا أَنْتُمْ عَابِدُونَ مَا أَعْبُدُ "
        "وَلَا أَنَا عَابِدٌ مَا عَبَدْتُمْ "
        "وَلَا أَنْتُمْ عَابِدُونَ مَا أَعْبُدُ "
        "لَكُمْ دِينُكُمْ وَلِيَ دِينِ"
    )
    ok_report = compare_recitation(CORPUS.get_ayat(109, 1, 6), _tw(full_correct))
    assert ok_report.counts["missing"] == 0
    assert ok_report.counts["extra"] == 0
    assert ok_report.counts["substituted"] == 0
    assert ok_report.score == 100.0

    # Now skip Ayah 3 (وَلَا أَنْتُمْ عَابِدُونَ مَا أَعْبُدُ = 5 words) while keeping Ayah 4 & 5 intact
    skipped_ayah3 = (
        "قُلْ يَا أَيُّهَا الْكَافِرُونَ "
        "لَا أَعْبُدُ مَا تَعْبُدُونَ "
        "وَلَا أَنَا عَابِدٌ مَا عَبَدْتُمْ "
        "وَلَا أَنْتُمْ عَابِدُونَ مَا أَعْبُدُ "
        "لَكُمْ دِينُكُمْ وَلِيَ دِينِ"
    )
    skip_report = compare_recitation(CORPUS.get_ayat(109, 1, 6), _tw(skipped_ayah3))
    assert skip_report.counts["missing"] == 5
    assert skip_report.counts["extra"] == 0
    assert skip_report.counts["substituted"] == 0


def test_repeated_refrain_ar_rahman():
    # Surah Ar-Rahman 55:13-16 repeats فَبِأَىِّ ءَالَآءِ رَبِّكُمَا تُكَذِّبَانِ
    # Skip the word رَبِّكُمَا in the SECOND refrain only
    text = (
        "فَبِأَيِّ آلَاءِ رَبِّكُمَا تُكَذِّبَانِ "
        "خَلَقَ الْإِنْسَانَ مِنْ صَلْصَالٍ كَالْفَخَّارِ "
        "وَخَلَقَ الْجَانَّ مِنْ مَارِجٍ مِنْ نَارٍ "
        "فَبِأَيِّ آلَاءِ تُكَذِّبَانِ"
    )
    report = compare_recitation(CORPUS.get_ayat(55, 13, 16), _tw(text))
    assert report.counts["missing"] == 1
    assert report.counts["extra"] == 0
    assert report.counts["substituted"] == 0
    missing = [w for w in report.words if w.status == "missing"]
    assert missing[0].ayah == 16
    assert "رَبِّكُمَا" == missing[0].expected


def test_ayat_al_kursi_with_waqf_marks():
    text = (
        "اللَّهُ لَا إِلَهَ إِلَّا هُوَ الْحَيُّ الْقَيُّومُ "
        "لَا تَأْخُذُهُ سِنَةٌ وَلَا نَوْمٌ "
        "لَهُ مَا فِي السَّمَاوَاتِ وَمَا فِي الْأَرْضِ "
        "مَنْ ذَا الَّذِي يَشْفَعُ عِنْدَهُ إِلَّا بِإِذْنِهِ "
        "يَعْلَمُ مَا بَيْنَ أَيْدِيهِمْ وَمَا خَلْفَهُمْ "
        "وَلَا يُحِيطُونَ بِشَيْءٍ مِنْ عِلْمِهِ إِلَّا بِمَا شَاءَ "
        "وَسِعَ كُرْسِيُّهُ السَّمَاوَاتِ وَالْأَرْضَ "
        "وَلَا يَئُودُهُ حِفْظُهُمَا وَهُوَ الْعَلِيُّ الْعَظِيمُ"
    )
    report = compare_recitation(CORPUS.get_ayat(2, 255, 255), _tw(text))
    assert report.total_expected_words == 50
    assert report.counts["missing"] == 0
    assert report.counts["extra"] == 0
    assert report.counts["substituted"] == 0
    assert report.score == 100.0


def test_basmala_and_istiadha_handling():
    # 1. Surah 1 (Al-Fatiha) Ayah 1: Basmala is REQUIRED — omitting it causes 4 missing words
    fatiha_no_basmala = compare_recitation(
        CORPUS.get_ayat(1, 1, 2),
        _tw("الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"),
    )
    assert fatiha_no_basmala.leading_basmala == "required"
    assert fatiha_no_basmala.counts["missing"] == 4

    # 2. Surah 112 starting at Ayah 1 WITH Isti'adha + Basmala -> gracefully accepted!
    ikhlas_with_both = compare_recitation(
        CORPUS.get_ayat(112, 1, 2),
        _tw(
            "أَعُوذُ بِاللَّهِ مِنَ الشَّيْطَانِ الرَّجِيمِ "
            "بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ "
            "قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ"
        ),
    )
    assert ikhlas_with_both.stripped_istiadha is True
    assert ikhlas_with_both.leading_basmala == "recited"
    assert ikhlas_with_both.counts["extra"] == 0
    assert ikhlas_with_both.score == 100.0

    # 3. Surah 112 starting at Ayah 1 WITHOUT Basmala -> also 100.0
    ikhlas_no_basmala = compare_recitation(
        CORPUS.get_ayat(112, 1, 2),
        _tw("قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ"),
    )
    assert ikhlas_no_basmala.leading_basmala == "omitted"
    assert ikhlas_no_basmala.score == 100.0

    # 4. Surah 9 (At-Tawbah): No Basmala -> reciting Basmala before 9:1 is NOT stripped
    tawbah_with_basmala = compare_recitation(
        CORPUS.get_ayat(9, 1, 1),
        _tw(
            "بِسْمِ اللَّهِ الرَّحْمَنِ الرَّحِيمِ "
            "بَرَاءَةٌ مِنَ اللَّهِ وَرَسُولِهِ إِلَى الَّذِينَ عَاهَدْتُمْ مِنَ الْمُشْرِكِينَ"
        ),
    )
    assert tawbah_with_basmala.leading_basmala == "not_applicable"
    assert tawbah_with_basmala.counts["extra"] == 4


def test_layer2_diacritic_checking_possible_yellow_never_red():
    # Wrong internal vowel on الْحَمْدُ -> الْحِمْدُ and wrong final vowel رَبَّ vs رَبِّ
    report = compare_recitation(
        CORPUS.get_ayat(1, 2, 2),
        _tw("الْحِمْدُ لِلَّهِ رَبَّ الْعَالَمِينَ"),
        mode="normal",
    )
    assert report.counts["missing"] == 0
    assert report.counts["substituted"] == 0
    assert report.counts["diacritic_possible"] == 2
    diac_words = [w for w in report.words if w.status == "diacritic_possible"]
    assert len(diac_words) == 2
    for dw in diac_words:
        assert dw.color == "yellow"
        assert dw.layer1_status == "correct"
        assert len(dw.diacritic_diffs) >= 1
        assert all(d.certainty == "possible" for d in dw.diacritic_diffs)


def test_layer2_normal_vs_strict_mode_at_ayah_end():
    # Reciter stops with sukun at ayah end: الدِّينْ instead of الدِّينِ
    words = _tw("مَالِكِ يَوْمِ الدِّينْ")
    normal_rep = compare_recitation(CORPUS.get_ayat(1, 4, 4), words, mode="normal")
    strict_rep = compare_recitation(CORPUS.get_ayat(1, 4, 4), words, mode="strict")

    assert normal_rep.counts["diacritic_possible"] == 0
    assert normal_rep.score == 100.0

    assert strict_rep.counts["diacritic_possible"] == 1
    assert strict_rep.words[-1].color == "yellow"
    assert strict_rep.words[-1].status == "diacritic_possible"


def test_low_confidence_words_shown_as_uncertain_yellow_not_red():
    # Low-confidence substitution (0.35) MUST be yellow 'uncertain', not red 'substituted'
    words = [
        TranscribedWord("إِنَّا", 0.99, 0.99, 2),
        TranscribedWord("أَعْطَيْنَاكَ", 0.99, 0.99, 3),
        TranscribedWord("الْكَوْثَرَ", 0.99, 0.99, 3),
        TranscribedWord("فَصَلِّ", 0.99, 0.99, 2),
        TranscribedWord("لِرَبِّكَ", 0.99, 0.99, 3),
        TranscribedWord("وَالْحَرْثَ", 0.35, 0.20, 3),  # Low confidence mismatch!
        TranscribedWord("إِنَّ", 0.99, 0.99, 2),
        TranscribedWord("شَانِئَكَ", 0.42, 0.30, 3),  # Low confidence match!
        TranscribedWord("هُوَ", 0.99, 0.99, 2),
        TranscribedWord("الْأَبْتَرُ", 0.99, 0.99, 3),
    ]
    report = compare_recitation(
        CORPUS.get_ayat(108, 1, 3), words, confidence_threshold=0.55
    )
    assert report.counts["substituted"] == 0
    assert report.counts["uncertain"] == 2
    uncertain_items = [w for w in report.words if w.status == "uncertain"]
    assert len(uncertain_items) == 2
    assert all(w.color == "yellow" for w in uncertain_items)
    assert all(w.low_confidence for w in uncertain_items)
    assert "غير متأكد" in (uncertain_items[0].note_ar or "")


def test_word_level_only_one_wrong_word_in_long_ayah():
    # Ayat Al-Kursi (2:255, 50 words): substitute ONLY one word (سِنَةٌ -> نَوْمٌ)
    ayat = CORPUS.get_ayat(2, 255, 255)
    words = ayat[0].text.split()
    words[8] = "كِتَابٌ"  # deliberate wrong word at index 8
    report = compare_recitation(ayat, _tw(" ".join(words)))
    assert report.counts["substituted"] == 1
    assert report.counts["missing"] == 0
    assert report.counts["extra"] == 0
    assert report.counts["correct"] == report.total_expected_words - 1
    red_words = [w for w in report.words if w.color == "red"]
    assert len(red_words) == 1


def test_ayah_repeated_twice_scores_same_as_once():
    ayat = CORPUS.get_ayat(112, 1, 2)
    once = "قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ"
    twice = "قُلْ هُوَ اللَّهُ أَحَدٌ قُلْ هُوَ اللَّهُ أَحَدٌ اللَّهُ الصَّمَدُ"
    r_once = compare_recitation(ayat, _tw(once))
    r_twice = compare_recitation(ayat, _tw(twice))
    assert r_once.score == 100.0
    assert r_twice.score == r_once.score
    assert r_twice.counts["extra"] == 0
    assert r_twice.counts["substituted"] == 0


def test_word_repeated_twice_and_reconnection_no_penalty():
    ayat = CORPUS.get_ayat(1, 2, 2)
    # Single word repeated twice
    r1 = compare_recitation(ayat, _tw("الْحَمْدُ الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    assert r1.score == 100.0
    assert r1.counts["extra"] == 0
    # Last 2 words repeated to reconnect after pause
    r2 = compare_recitation(ayat, _tw("الْحَمْدُ لِلَّهِ رَبِّ لِلَّهِ رَبِّ الْعَالَمِينَ"))
    assert r2.score == 100.0
    assert r2.counts["extra"] == 0


def test_wrong_word_then_restarted_self_correction_no_penalty():
    ayat = CORPUS.get_ayat(1, 1, 1)
    # Slip on word 3 (الْكَرِيمِ instead of الرَّحْمَٰنِ), then restart from بِسْمِ اللَّهِ
    report = compare_recitation(
        ayat,
        _tw("بِسْمِ اللَّهِ الْكَرِيمِ بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ"),
    )
    assert report.score == 100.0
    assert report.counts["extra"] == 0
    assert report.counts["substituted"] == 0
    sc = [w for w in report.words if w.self_corrected]
    assert len(sc) == 1
    assert sc[0].note_ar == "صححتها بنفسك"
