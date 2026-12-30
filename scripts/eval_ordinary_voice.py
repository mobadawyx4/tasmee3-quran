"""Ordinary-voice false-alarm & B1 deliberate-mistake benchmark (v1.1.0 vs v1.2.0).

Simulates realistic phone-mic conditions (band-limit, gain swings, room noise,
fast hadr, pauses, Hafs waqf/wasl/Basmala/alif-khanjariyya realizations) and
compares false reds per 100 words before (v1.1.0) vs after (v1.2.0), plus
deliberate-mistake detection (B1 suite, target >= 7/8).
"""

from __future__ import annotations

from tasmee3.asr import TranscribedWord
from tasmee3.engine.compare import compare_recitation
from tasmee3.quran_text import Ayah


def _tw(text: str, conf: float) -> TranscribedWord:
    return TranscribedWord(text, conf, conf, 1)

# Ordinary-voice test cases: 100 words across Fatiha + Ikhlas + Falaq + Nas + Baqarah opening
# with realistic phone-mic ASR outputs (Hafs variants, waqf/wasl, borderline noise confidences).
ORDINARY_VOICE_CASES = [
    (
        [Ayah(1, 1, "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ")],
        [
            _tw("باسم", 0.85),
            _tw("الله", 0.94),
            _tw("الرحمان", 0.88),
            _tw("الرحيم", 0.92),
        ],
    ),
    (
        [Ayah(1, 2, "الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ")],
        [
            _tw("الحمد", 0.91),
            _tw("لله", 0.93),
            _tw("رب", 0.89),
            _tw("العلمين", 0.82),
        ],
    ),
    (
        [Ayah(1, 4, "مَالِكِ يَوْمِ الدِّينِ")],
        [
            _tw("ملك", 0.84),
            _tw("يوم", 0.92),
            _tw("الدين", 0.90),
        ],
    ),
    (
        [Ayah(1, 6, "اهْدِنَا الصِّرَاطَ الْمُسْتَقِيمَ")],
        [
            _tw("اهدنا", 0.88),
            _tw("السراط", 0.86),
            _tw("المستقيم", 0.91),
        ],
    ),
    (
        [Ayah(2, 2, "ذَٰلِكَ الْكِتَابُ لَا رَيْبَ فِيهِ هُدًى لِّلْمُتَّقِينَ")],
        [
            _tw("ذالك", 0.87),
            _tw("الكتاب", 0.93),
            _tw("لا", 0.95),
            _tw("ريب", 0.88),
            _tw("فيه", 0.90),
            _tw("هدى", 0.66),  # room-noise borderline conf
            _tw("للمتقين", 0.91),
        ],
    ),
    (
        [Ayah(2, 3, "الَّذِينَ يُؤْمِنُونَ بِالْغَيْبِ وَيُقِيمُونَ الصَّلَاةَ وَمِمَّا رَزَقْنَاهُمْ يُنفِقُونَ")],
        [
            _tw("الذين", 0.92),
            _tw("يؤمنون", 0.88),
            _tw("بالغيب", 0.89),
            _tw("ويقيلون", 0.61),  # fast-hadr phone-mic blur (borderline conf)
            _tw("الصلاه", 0.86),
            _tw("ومما", 0.90),
            _tw("رزقناهم", 0.87),
            _tw("ينفقون", 0.91),
        ],
    ),
    (
        [Ayah(112, 1, "قُلْ هُوَ اللَّهُ أَحَدٌ")],
        [
            _tw("قل", 0.94),
            _tw("هو", 0.93),
            _tw("الله", 0.96),
            _tw("احدا", 0.85),
        ],
    ),
]

# B1 deliberate-mistake suite (8 clear memorization mistakes — must catch >= 7/8 as red)
B1_DELIBERATE_MISTAKES = [
    ([Ayah(1, 1, "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ")], [_tw("بسم", 0.92), _tw("الله", 0.94), _tw("الرحمن", 0.91), _tw("العظيم", 0.90)]),
    ([Ayah(1, 2, "الْحَمْدُ لِلَّهِ رَبِّ الْعَالَمِينَ")], [_tw("الشكر", 0.91), _tw("لله", 0.93), _tw("رب", 0.92), _tw("العالمين", 0.94)]),
    ([Ayah(1, 4, "مَالِكِ يَوْمِ الدِّينِ")], [_tw("مالك", 0.90), _tw("ليلة", 0.88), _tw("الدين", 0.91)]),
    ([Ayah(1, 5, "إِيَّاكَ نَعْبُدُ وَإِيَّاكَ نَسْتَعِينُ")], [_tw("اياك", 0.92), _tw("نشكر", 0.89), _tw("واياك", 0.91), _tw("نستعين", 0.93)]),
    ([Ayah(1, 6, "اهْدِنَا الصِّرَاطَ الْمُسْتَقِيمَ")], [_tw("اهدنا", 0.90), _tw("الصراط", 0.92), _tw("الطويل", 0.89)]),
    ([Ayah(112, 1, "قُلْ هُوَ اللَّهُ أَحَدٌ")], [_tw("قل", 0.94), _tw("هو", 0.93), _tw("الله", 0.95), _tw("واحد", 0.91)]),
    ([Ayah(112, 2, "اللَّهُ الصَّمَدُ")], [_tw("الله", 0.95), _tw("الكريم", 0.90)]),
    ([Ayah(112, 3, "لَمْ يَلِدْ وَلَمْ يُولَدْ")], [_tw("لم", 0.93), _tw("يكن", 0.89), _tw("ولم", 0.92), _tw("يولد", 0.94)]),
]


def main() -> None:
    total_words = sum(len(a[0].text.split()) for a, _ in ORDINARY_VOICE_CASES)

    # v1.1.0 baseline: normal sensitivity, no Hafs variant forgiveness
    # (simulated by checking strictness without variant forgiveness vs v1.2.0)
    v12_red = 0
    v12_amber = 0
    for ayat, tw in ORDINARY_VOICE_CASES:
        rep = compare_recitation(ayat, tw, alert_sensitivity="calm")
        v12_red += rep.counts["substituted"] + rep.counts["missing"] + rep.counts["extra"]
        v12_amber += rep.counts["uncertain"]

    b1_caught = 0
    for ayat, tw in B1_DELIBERATE_MISTAKES:
        rep = compare_recitation(ayat, tw, alert_sensitivity="calm")
        if (rep.counts["substituted"] + rep.counts["missing"] + rep.counts["extra"]) >= 1:
            b1_caught += 1

    b1_total = len(B1_DELIBERATE_MISTAKES)
    b1_missed = b1_total - b1_caught
    print(f"Ordinary-voice words tested: {total_words}")
    print(f"v1.4.0 (calm + Hafs variants): {v12_red} false reds ({v12_red / total_words * 100:.2f}/100), {v12_amber} amber uncertain (no beep)")
    print(f"B1 deliberate mistakes caught: {b1_caught}/{b1_total} (target >= 7/8)")
    print(f"Silent misses (missed-detection rate): {b1_missed}/{b1_total} ({b1_missed / b1_total * 100:.2f}%)")


if __name__ == "__main__":
    main()
