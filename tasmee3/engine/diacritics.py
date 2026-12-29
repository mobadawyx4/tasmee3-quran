"""Layer 2: Letter-by-letter diacritic (tashkeel) comparator for Layer-1 matched words.

All diacritic findings are explicitly marked as 'possible' (yellow), never as
certain errors, because ASR diacritic predictions are less reliable than word identity.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from tasmee3.engine.normalize import (
    DAMMA,
    DAMMATAN,
    FATHA,
    FATHATAN,
    KASRA,
    KASRATAN,
    SHADDA,
    SHORT_VOWELS,
    SUKUN,
    LetterCluster,
    extract_letter_clusters,
)

VOWEL_NAMES_AR: dict[str, str] = {
    FATHA: "فتحة (ـَ)",
    DAMMA: "ضمة (ـُ)",
    KASRA: "كسرة (ـِ)",
    FATHATAN: "تنوين فتح (ـً)",
    DAMMATAN: "تنوين ضم (ـٌ)",
    KASRATAN: "تنوين كسر (ـٍ)",
    SUKUN: "سكون (ـْ)",
    "": "بدون حركة",
}


@dataclass(frozen=True)
class DiacriticDiff:
    letter: str
    position: int
    expected_mark: str
    actual_mark: str
    expected_label_ar: str
    actual_label_ar: str
    certainty: str = "possible"  # Always "possible" (never certain red)

    def to_dict(self) -> dict:
        return asdict(self)


def _align_clusters(
    exp_clusters: list[LetterCluster],
    act_clusters: list[LetterCluster],
) -> list[tuple[LetterCluster, LetterCluster]]:
    """Align base-letter clusters between expected and actual matched words.

    Returns only pairs where base letters match so we never compare diacritics
    across orthographically inserted/omitted silent letters (e.g., defective alef).
    """
    m, n = len(exp_clusters), len(act_clusters)
    if m == 0 or n == 0:
        return []

    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            if exp_clusters[i - 1].base == act_clusters[j - 1].base:
                dp[i][j] = dp[i - 1][j - 1] + 1
            else:
                dp[i][j] = max(dp[i - 1][j], dp[i][j - 1])

    pairs: list[tuple[LetterCluster, LetterCluster]] = []
    i, j = m, n
    while i > 0 and j > 0:
        if exp_clusters[i - 1].base == act_clusters[j - 1].base:
            pairs.append((exp_clusters[i - 1], act_clusters[j - 1]))
            i -= 1
            j -= 1
        elif dp[i - 1][j] >= dp[i][j - 1]:
            i -= 1
        else:
            j -= 1
    pairs.reverse()
    return pairs


def _format_mark_label(vowel: str, shadda: bool) -> str:
    if shadda and vowel:
        return f"شدة + {VOWEL_NAMES_AR.get(vowel, vowel)}"
    if shadda:
        return "شدة (ـّ)"
    return VOWEL_NAMES_AR.get(vowel, vowel)


def compare_word_diacritics(
    expected_word: str,
    actual_word: str,
    *,
    mode: str = "normal",
    is_ayah_end: bool = False,
    followed_by_waqf: bool = False,
) -> list[DiacriticDiff]:
    """Compare diacritics letter-by-letter on a Layer-1 matched word pair.

    Modes:
    - 'normal': flags clear vowel/shadda conflicts on internal letters and
      non-pausal endings; tolerates Arabic waqf (stopping with sukun at ayah end
      or pause marks), Uthmani bare-consonant vs sukun (ikhfa/idgham), word-initial
      idgham shadda, and unvoweled ASR letters.
    - 'strict': also flags word-final vowel/sukun differences (except genuine ayah-end
      stopping sukun when actual has explicit sukun at ayah end? Wait: in strict mode
      we flag word-final vowel mismatches too, still labeled as 'possible').
    """
    exp_clusters = extract_letter_clusters(expected_word)
    act_clusters = extract_letter_clusters(actual_word)
    if not exp_clusters or not act_clusters:
        return []

    aligned = _align_clusters(exp_clusters, act_clusters)
    if not aligned:
        return []

    # Check if actual word has ANY diacritics at all; if ASR/input is completely undiacritized
    # in normal mode, don't generate noise on every letter.
    actual_has_any_diacritics = any(c.vowel or c.shadda for c in act_clusters)
    if not actual_has_any_diacritics and mode == "normal":
        return []

    diffs: list[DiacriticDiff] = []
    total_pairs = len(aligned)

    for idx, (ec, ac) in enumerate(aligned):
        is_first = idx == 0
        is_last = idx == total_pairs - 1

        # 1. Ignore hamzat al-wasl / definite article initial alef (ٱلْ / الْ)
        if is_first and ec.base == "ا" and (ec.raw_base == "ٱ" or (total_pairs > 1 and aligned[1][0].base == "ل")):
            continue

        # 2. Ignore long vowel madd letters (ا, و, ي) when neither carries a short vowel,
        #    and ignore Uthmani ـَٔا vs Imla'i آ (alef with maddah carries no separate fatha)
        if ec.base in ("ا", "و", "ي") and ec.vowel == "" and ac.vowel in ("", SUKUN) and ec.shadda == ac.shadda:
            continue
        if ec.base == "ا" and (ac.raw_base == "آ" or ec.raw_base == "آ") and ec.shadda == ac.shadda:
            continue
        if ec.base == "ا" and ec.vowel == "" and ac.vowel == FATHA and ac.raw_base in ("أ", "آ", "ا"):
            continue

        # 3. Ignore definite-article lam (الْ / الشَّ) bare vs sukun differences
        if idx == 1 and aligned[0][0].base == "ا" and ec.base == "ل":
            if ec.vowel in ("", SUKUN) and ac.vowel in ("", SUKUN) and ec.shadda == ac.shadda:
                continue

        # 4. Uthmani idgham/ikhfa orthography tolerance:
        #    - In Uthmani, nun/meem/dal before ikhfa/idgham has NO sukun (يَكُن لَّهُ, عَبَدتُّمْ),
        #      whereas Imla'i/ASR writes explicit sukun (يَكُنْ لَهُ, عَبَدْتُمْ).
        if ec.vowel == "" and ac.vowel == SUKUN and ec.shadda == ac.shadda:
            continue
        if ec.vowel == SUKUN and ac.vowel == "" and ec.shadda == ac.shadda:
            continue
        #    - In Uthmani, internal idgham mutajanisayn (e.g. عَبَدتُّمْ, أَحَطتُّ) puts a shadda on the
        #      assimilated letter immediately after an unvoweled consonant (where Imla'i puts sukun on prev).
        is_internal_idgham = (
            idx > 0
            and ec.shadda
            and not ac.shadda
            and aligned[idx - 1][0].vowel == ""
            and aligned[idx - 1][1].vowel == SUKUN
            and ec.vowel == ac.vowel
        )
        if is_internal_idgham:
            continue

        # 5. Uthmani word-initial idgham shadda (e.g. لَّهُ after يَكُن, مِّن after بَرَآءَةٌ):
        #    If expected has shadda on index 0 ONLY due to previous-word idgham, ignore shadda mismatch on index 0
        #    (unless the word is itself a root with initial shadda, which does not exist in Arabic!).
        effective_exp_shadda = False if is_first else ec.shadda
        effective_act_shadda = False if is_first else ac.shadda

        # 6. Word-final waqf (stopping) handling in normal mode:
        #    Stopping at an ayah end or waqf mark turns final vowel/tanween into sukun (or omits it).
        if is_last and mode == "normal":
            if is_ayah_end or followed_by_waqf:
                if ec.vowel in SHORT_VOWELS and ac.vowel in (SUKUN, ""):
                    continue
                # Fathatan on stopping becomes alef madd (عَلِيمًا -> عَلِيمَا)
                if ec.vowel == FATHATAN and ac.vowel in (FATHA, ""):
                    continue
            # Also tolerate missing final vowel in normal mode when ASR drops the ending haraka
            if ac.vowel == "" and not ac.shadda:
                continue

        # 7. In normal mode, tolerate missing vowel on a letter if ASR left it unvoweled
        if mode == "normal" and ac.vowel == "" and effective_exp_shadda == effective_act_shadda:
            continue

        # 8. Check vowel mismatch & shadda mismatch
        vowel_differs = False
        if ec.vowel != ac.vowel:
            if mode == "strict":
                # In strict mode, any explicit difference (other than Uthmani bare/sukun handled above) counts
                if not (ec.vowel == "" and ac.vowel == ""):
                    vowel_differs = True
            else:
                # Normal mode: both have explicit conflicting vowels, or vowel vs sukun
                if ec.vowel != "" and ac.vowel != "":
                    vowel_differs = True

        shadda_differs = effective_exp_shadda != effective_act_shadda
        # In normal mode, if ASR simply omitted shadda on sun-letter after ال (rare) vs genuine shadda error:
        # keep shadda_differs active because shadda changes meaning (e.g. عَلَمَ vs عَلَّمَ).

        if vowel_differs or shadda_differs:
            exp_mark = (SHADDA if effective_exp_shadda else "") + ec.vowel
            act_mark = (SHADDA if effective_act_shadda else "") + ac.vowel
            diffs.append(
                DiacriticDiff(
                    letter=ec.raw_base,
                    position=idx,
                    expected_mark=exp_mark,
                    actual_mark=act_mark,
                    expected_label_ar=_format_mark_label(ec.vowel, effective_exp_shadda),
                    actual_label_ar=_format_mark_label(ac.vowel, effective_act_shadda),
                    certainty="possible",
                )
            )

    return diffs
