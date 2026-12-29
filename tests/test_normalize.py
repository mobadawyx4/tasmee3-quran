"""Deterministic unit tests for Arabic & Uthmani Quranic normalization."""

from __future__ import annotations

from tasmee3.engine.normalize import (
    extract_letter_clusters,
    normalize_word,
    tokenize_reference_ayat,
    word_norm_forms,
    words_match,
)
from tasmee3.quran_text import load_quran_corpus


def test_strip_diacritics_and_unify_letters():
    assert normalize_word("ٱلْحَمْدُ") == "الحمد"
    assert normalize_word("إِيَّاكَ") == "اياك"
    assert normalize_word("أَحَدٌۢ") == "احد"
    assert normalize_word("هُدًى") == "هدي"
    assert normalize_word("رَحْمَةً") == "رحمه"
    assert normalize_word("مُؤْمِنُونَ") == "مومنون"


def test_uthmani_vs_imlai_equivalences():
    # Rahman / Rahmaan
    assert words_match("ٱلرَّحْمَٰنِ", "الرَّحْمَنِ")
    assert words_match("ٱلرَّحْمَٰنِ", "الرَّحْمَانِ")
    assert words_match("الرحمن", "الرحمان")

    # Classic Uthmani waw+dagger-alef -> alef
    assert words_match("ٱلصَّلَوٰةَ", "الصَّلَاةَ")
    assert words_match("ٱلزَّكَوٰةَ", "الزَّكَاةَ")
    assert words_match("ٱلْحَيَوٰةِ", "الْحَيَاةِ")

    # Dagger alef words
    assert words_match("ٱلْعَٰلَمِينَ", "الْعَالَمِينَ")
    assert words_match("ٱلسَّمَٰوَٰتِ", "السَّمَاوَاتِ")
    assert words_match("أَعْطَيْنَٰكَ", "أَعْطَيْنَاكَ")
    assert words_match("إِبْرَٰهِۦمَ", "إِبْرَاهِيمَ")
    assert words_match("أُو۟لَٰٓئِكَ", "أُولَئِكَ")
    assert words_match("ذَٰلِكَ", "ذَلِكَ")
    assert words_match("ذَٰلِكَ", "ذَالِكَ")
    assert words_match("لَهُۥ", "لَهُ")
    assert words_match("بِهِۦ", "بِهِ")

    # Uthmani medial hamza-on-tatweel (ـٔ = U+0640 + U+0654)
    assert words_match("وَبِٱلْـَٔاخِرَةِ", "وَبِالْآخِرَةِ")
    assert words_match("شَيْـًٔا", "شَيْئًا")
    assert words_match("تَسْـَٔلُوا۟", "تَسْأَلُوا")
    assert words_match("خَٰسِـِٔينَ", "خَاسِئِينَ")
    assert words_match("يَـُٔودُهُۥ", "يَئُودُهُ")
    assert words_match("يَـُٔودُهُۥ", "يَؤُودُهُ")
    assert words_match("وَٱلَّيْلِ", "وَاللَّيْلِ")


def test_malik_vs_maalik_distinction_preserved():
    # Al-Fatiha 1:4 has dagger alef (مَٰلِكِ = Maalik)
    assert words_match("مَٰلِكِ", "مَالِكِ")
    assert not words_match("مَٰلِكِ", "مَلِكِ")

    # An-Nas 114:2 has NO dagger alef (مَلِكِ = Malik)
    assert words_match("مَلِكِ", "مَلِكِ")
    assert not words_match("مَلِكِ", "مَالِكِ")


def test_standalone_waqf_marks_stripped_from_ayat():
    corpus = load_quran_corpus()
    # Ayat al-Kursi (2:255) contains multiple standalone waqf signs (ۚ ۖ)
    ayat = corpus.get_ayat(2, 255, 255)
    words = tokenize_reference_ayat(ayat)
    assert len(words) == 50  # Ayat al-Kursi has exactly 50 words
    assert all(w.norm != "" for w in words)
    assert any(w.followed_by_waqf for w in words)
    assert words[-1].is_ayah_end is True
    assert all(not w.is_ayah_end for w in words[:-1])


def test_letter_cluster_extraction_handles_shadda_order_and_dagger_alef():
    # Unicode order: shadda+fatha vs fatha+shadda should produce identical clusters
    c1 = extract_letter_clusters("رَبِّ")
    c2 = extract_letter_clusters("رَبِ\u0651")
    assert c1 == c2

    # Dagger alef in مَٰلِكِ produces virtual alef matching مَالِكِ
    cm_uthmani = extract_letter_clusters("مَٰلِكِ")
    cm_imlai = extract_letter_clusters("مَالِكِ")
    assert [c.base for c in cm_uthmani] == [c.base for c in cm_imlai]
    assert [c.vowel for c in cm_uthmani] == [c.vowel for c in cm_imlai]
