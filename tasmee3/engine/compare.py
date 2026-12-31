"""Orchestrator combining Layer 1 (words), Layer 2 (possible diacritics),
Basmala/Isti'adha handling, per-word confidence honesty, and 0-100 scoring."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Optional

from tasmee3.asr import TranscribedWord
from tasmee3.config import DEFAULT_UNCERTAIN_THRESHOLD
from tasmee3.engine.align import ActualWord, align_words
from tasmee3.engine.diacritics import DiacriticDiff, compare_word_diacritics
from tasmee3.engine.normalize import (
    ReferenceWord,
    normalize_word,
    tokenize_plain_text,
    tokenize_reference_ayat,
    words_match,
)
from tasmee3.engine.variants import (
    DEFAULT_SENSITIVITY,
    effective_red_threshold,
    get_sensitivity_config,
    is_accepted_variant,
)
from tasmee3.quran_text import Ayah

ISTIADHA_WORDS = ("أعوذ", "بالله", "من", "الشيطان", "الرجيم")
ISTIADHA_LONG_WORDS = ("أعوذ", "بالله", "السميع", "العليم", "من", "الشيطان", "الرجيم")
ISTIADHA_VARIANTS: tuple[tuple[str, ...], ...] = (
    ISTIADHA_LONG_WORDS,
    ISTIADHA_WORDS,
)
BASMALA_WORDS = ("بسم", "الله", "الرحمن", "الرحيم")

# Near-twin letter pairs matching Golden Quran's `near_twin` table (tsm_align.c).
# In strict mode, swapping a near-twin consonant flags as an amber possible
# pronunciation note; in normal and light modes Golden's forgiveness applies.
NEAR_TWIN_PAIRS: tuple[tuple[str, str], ...] = (
    ("ض", "ظ"),
    ("ض", "د"),
    ("ص", "س"),
    ("ط", "ت"),
    ("ذ", "ظ"),
    ("ذ", "ز"),
    ("ز", "ظ"),
    ("ث", "س"),
    ("ث", "ت"),
    ("ك", "ق"),
    ("ه", "ح"),
    ("ح", "خ"),
    ("غ", "خ"),
    ("ا", "ع"),
    ("ه", "ت"),
)

_NEAR_TWIN_SET: frozenset[tuple[str, str]] = frozenset(
    pair for a, b in NEAR_TWIN_PAIRS for pair in ((a, b), (b, a))
)


def find_near_twin_swap_pair(
    expected: str,
    heard: str,
) -> Optional[tuple[int, str, str]]:
    """Return ``(pos, expected_char, heard_char)`` if normalized base skeletons
    differ by exactly one near-twin consonant pair, else ``None``.
    """
    exp_norm = normalize_word(expected)
    heard_norm = normalize_word(heard)
    if not exp_norm or not heard_norm or exp_norm == heard_norm:
        return None
    if len(exp_norm) != len(heard_norm):
        return None
    diffs = [
        (i, e, h)
        for i, (e, h) in enumerate(zip(exp_norm, heard_norm))
        if e != h
    ]
    if len(diffs) != 1:
        return None
    pos, e_ch, h_ch = diffs[0]
    if (e_ch, h_ch) in _NEAR_TWIN_SET:
        # Ignore word-final ه <-> ت (ta marbuta pausal form)
        if pos == len(exp_norm) - 1 and {e_ch, h_ch} == {"ه", "ت"}:
            return None
        return (pos, e_ch, h_ch)
    return None


def _is_near_twin_swap(expected: str, heard: str) -> bool:
    """Return True if ``heard`` differs from ``expected`` by exactly one near-twin letter."""
    return find_near_twin_swap_pair(expected, heard) is not None


@dataclass(frozen=True)
class WordDiff:
    """Single word entry in the comparison report."""

    status: str  # "correct" | "missing" | "extra" | "substituted" | "uncertain" | "diacritic_possible" | "hinted"
    layer1_status: str  # "correct" | "missing" | "extra" | "substituted" | "hinted"
    color: str  # "green" | "red" | "yellow" | "gold"
    expected: Optional[str]
    actual: Optional[str]
    surah: Optional[int]
    ayah: Optional[int]
    confidence: Optional[float]
    low_confidence: bool
    diacritic_diffs: tuple[DiacriticDiff, ...]
    note_ar: Optional[str] = None
    word_index_in_ayah: Optional[int] = None
    self_corrected: bool = False
    harakat_reason: Optional[str] = None

    def to_dict(self) -> dict:
        data = asdict(self)
        data["diacritic_diffs"] = [d.to_dict() for d in self.diacritic_diffs]
        return data


@dataclass(frozen=True)
class ComparisonReport:
    surah: int
    start_ayah: int
    end_ayah: int
    mode: str
    confidence_threshold: float
    score: float
    total_expected_words: int
    counts: dict[str, int]
    words: tuple[WordDiff, ...]
    expected_text: str
    transcribed_text: str
    stripped_istiadha: bool = False
    leading_basmala: str = "not_applicable"  # "not_applicable" | "recited" | "omitted" | "required"
    similar_verse_slip: Optional[dict] = None
    hint_penalty_per_word: float = 0.35

    def to_dict(self) -> dict:
        return {
            "surah": self.surah,
            "start_ayah": self.start_ayah,
            "end_ayah": self.end_ayah,
            "mode": self.mode,
            "confidence_threshold": self.confidence_threshold,
            "score": self.score,
            "total_expected_words": self.total_expected_words,
            "counts": dict(self.counts),
            "words": [w.to_dict() for w in self.words],
            "expected_text": self.expected_text,
            "transcribed_text": self.transcribed_text,
            "stripped_istiadha": self.stripped_istiadha,
            "leading_basmala": self.leading_basmala,
            "similar_verse_slip": self.similar_verse_slip,
            "hint_penalty_per_word": self.hint_penalty_per_word,
        }


def _starts_with_phrase(actual_words: list[ActualWord], phrase: tuple[str, ...]) -> bool:
    if len(actual_words) < len(phrase):
        return False
    return all(
        words_match(expected_tok, actual_words[idx].text)
        or is_accepted_variant(expected_tok, actual_words[idx].text, is_basmala=True)
        for idx, expected_tok in enumerate(phrase)
    )


def strip_istiadha_basmala_prefixes(
    actual_words: list[ActualWord],
    *,
    allow_basmala: bool = True,
) -> tuple[list[ActualWord], bool, bool]:
    """Strip leading Isti'adha (short/long variants) and optional Basmala prefixes.

    Returns ``(remaining_words, stripped_istiadha, stripped_basmala)``.
    """
    words = list(actual_words)
    stripped_istiadha = False
    stripped_basmala = False
    changed = True
    while changed and words:
        changed = False
        for variant in ISTIADHA_VARIANTS:
            if _starts_with_phrase(words, variant):
                words = words[len(variant) :]
                stripped_istiadha = True
                changed = True
                break
        if allow_basmala and _starts_with_phrase(words, BASMALA_WORDS):
            words = words[len(BASMALA_WORDS) :]
            stripped_basmala = True
            changed = True
    return words, stripped_istiadha, stripped_basmala


def _collapse_repetitions_and_restarts(
    ref_words: list[ReferenceWord],
    actual_words: list[ActualWord],
) -> tuple[list[ActualWord], set[int]]:
    """Allow memorization repetitions and ayah restarts without penalty.

    - Consecutive duplicate words (unless expected consecutively in ref_words)
      are collapsed to the latest reading.
    - Consecutive repeated phrases / full ayat (length >= 2, unless expected
      consecutively in ref_words) keep the latest complete attempt.
    - Partial ayah attempt with a slip followed by restarting from the same
      2+ word prefix keeps the restarted attempt and records the corrected
      word index so it can be flagged as self-corrected («صححتها بنفسك»).
    """
    if len(actual_words) < 2:
        return actual_words, set()

    ref_norms = [normalize_word(w.text) for w in ref_words]
    ref_ngrams: set[tuple[str, ...]] = set()
    for n in range(1, min(16, len(ref_norms) // 2 + 1)):
        for i in range(len(ref_norms) - 2 * n + 1):
            if ref_norms[i : i + n] == ref_norms[i + n : i + 2 * n]:
                ref_ngrams.add(tuple(ref_norms[i : i + n]))

    ref_prefix_counts: dict[tuple[str, str], int] = {}
    for i in range(len(ref_norms) - 1):
        p2 = (ref_norms[i], ref_norms[i + 1])
        ref_prefix_counts[p2] = ref_prefix_counts.get(p2, 0) + 1

    words = list(actual_words)
    self_corrected_actual_indices: set[int] = set()

    # Pass 1: Collapse ayah/phrase restarts with a slip between identical 2+ word prefixes
    # Only when the recitation has extra words beyond ref_words and the prefix is unique.
    changed = True
    while changed and len(words) > len(ref_words):
        changed = False
        norms = [normalize_word(w.text) for w in words]
        n_words = len(words)
        for i in range(n_words - 4):
            prefix = (norms[i], norms[i + 1])
            if ref_prefix_counts.get(prefix, 0) > 1 or prefix in ref_ngrams:
                continue
            for j in range(i + 3, min(n_words - 1, i + 25)):
                if (norms[j], norms[j + 1]) == prefix:
                    words = words[:i] + words[j:]
                    if i + 2 < len(words):
                        self_corrected_actual_indices.add(i + 2)
                    changed = True
                    break
            if changed:
                break

    # Pass 2: Collapse consecutive repeated phrases (longest first) and repeated single words
    changed = True
    while changed and len(words) > len(ref_words):
        changed = False
        norms = [normalize_word(w.text) for w in words]
        n_words = len(words)
        max_len = min(40, n_words // 2)
        for span in range(max_len, 0, -1):
            for i in range(n_words - 2 * span + 1):
                chunk = tuple(norms[i : i + span])
                if chunk == tuple(norms[i + span : i + 2 * span]) and chunk not in ref_ngrams:
                    words = words[:i] + words[i + span :]
                    changed = True
                    break
            if changed:
                break

    return words, self_corrected_actual_indices


def _compute_score(
    total_expected: int,
    *,
    missing: int,
    substituted: int,
    extra: int,
    uncertain_mismatch: int,
    diacritic_possible: int,
    mode: str,
    hinted: int = 0,
) -> float:
    if total_expected <= 0:
        return 100.0 if extra == 0 else 0.0

    # Layer 1 deterministic penalty + transparent slight penalty for hinted words (0.35 each)
    penalty = (
        (missing * 1.0)
        + (substituted * 1.0)
        + (extra * 0.5)
        + (uncertain_mismatch * 0.35)
        + (hinted * 0.35)
    )
    # Layer 2: in light/normal mode, diacritics do not deduct from score;
    # in strict mode, small capped advisory weight (max 15 points total)
    if mode == "strict" and diacritic_possible > 0:
        diac_penalty = min(diacritic_possible * 0.15, total_expected * 0.15)
        penalty += diac_penalty

    raw = 100.0 * (1.0 - (penalty / float(total_expected)))
    return round(max(0.0, min(100.0, raw)), 1)


def compare_recitation(
    ayat: list[Ayah],
    transcribed_words: Optional[list[TranscribedWord]] = None,
    *,
    transcribed_text: Optional[str] = None,
    mode: str = "normal",
    confidence_threshold: float = DEFAULT_UNCERTAIN_THRESHOLD,
    alert_sensitivity: str = DEFAULT_SENSITIVITY,
    start_word_offset: int = 0,
) -> ComparisonReport:
    """Compare expected Tanzil ayat against blind ASR output (or plain text for testing).

    Strictness levels:
    - 'light' (خفيف): Layer 1 word errors only (no diacritic flags).
    - 'normal' (عادي): Layer 1 words + Layer 2 pause-tolerant possible diacritic flags.
    - 'strict' (صارم): Layer 1 words + Layer 2 strict possible diacritic & near-twin flags.
    """
    if mode not in ("light", "normal", "strict"):
        raise ValueError("mode must be 'light', 'normal', or 'strict'.")
    if not ayat:
        raise ValueError("At least one expected Ayah is required.")

    surah_num = ayat[0].surah
    start_ayah = ayat[0].ayah
    end_ayah = ayat[-1].ayah

    ref_words: list[ReferenceWord] = tokenize_reference_ayat(ayat)
    if start_word_offset > 0 and start_word_offset < len(ref_words):
        ref_words = ref_words[start_word_offset:]
    expected_text = " ".join(w.text for w in ref_words)

    actual_words: list[ActualWord] = []
    if transcribed_words is not None:
        for tw in transcribed_words:
            parts = tokenize_plain_text(tw.text)
            for part in parts:
                actual_words.append(
                    ActualWord(
                        text=part,
                        confidence=tw.confidence,
                        min_token_prob=tw.min_token_prob,
                    )
                )
        raw_transcribed = " ".join(w.text for w in actual_words)
    elif transcribed_text is not None:
        for tok in tokenize_plain_text(transcribed_text):
            actual_words.append(ActualWord(text=tok, confidence=None, min_token_prob=None))
        raw_transcribed = transcribed_text.strip()
    else:
        raw_transcribed = ""

    # 1. Gracefully strip optional leading Isti'adha (short/long variants) & Basmala
    allow_strip_basmala = (
        surah_num != 9
        and not (surah_num == 1 and start_ayah == 1 and start_word_offset == 0)
    )
    actual_words, stripped_istiadha, stripped_basmala = strip_istiadha_basmala_prefixes(
        actual_words,
        allow_basmala=allow_strip_basmala,
    )

    # 2. Basmala metadata at surah starts
    leading_basmala = "not_applicable"
    if surah_num == 1 and start_ayah == 1:
        leading_basmala = "required"
    elif start_ayah == 1 and surah_num != 9 and ayat[0].bismillah:
        leading_basmala = "recited" if stripped_basmala else "omitted"

    # 2b. Collapse memorization repetitions (word/phrase/ayah repeats & restarts)
    actual_words, self_corrected_actual_indices = _collapse_repetitions_and_restarts(
        ref_words, actual_words
    )

    # 3. Layer 1: Global word alignment
    ops = align_words(ref_words, actual_words)

    word_diffs: list[WordDiff] = []
    counts = {
        "correct": 0,
        "missing": 0,
        "extra": 0,
        "substituted": 0,
        "uncertain": 0,
        "diacritic_possible": 0,
        "hinted": 0,
    }
    uncertain_mismatch_count = 0

    for op in ops:
        exp_slice = [ref_words[idx] for idx in op.expected_indices]
        act_slice = [actual_words[idx] for idx in op.actual_indices]

        exp_str = " ".join(w.text for w in exp_slice) if exp_slice else None
        act_str = " ".join(w.text for w in act_slice) if act_slice else None

        surah_ref = exp_slice[0].surah if exp_slice else surah_num
        ayah_ref = exp_slice[0].ayah if exp_slice else None
        w_in_ayah = exp_slice[0].word_index_in_ayah if exp_slice else None

        confs = [w.confidence for w in act_slice if w.confidence is not None]
        word_conf = round(min(confs), 4) if confs else None
        low_conf = (word_conf is not None) and (word_conf < confidence_threshold)

        if op.op == "match":
            is_end = exp_slice[-1].is_ayah_end
            after_waqf = exp_slice[-1].followed_by_waqf
            if mode == "light":
                diac_diffs: tuple[DiacriticDiff, ...] = ()
            else:
                diac_diffs = tuple(
                    compare_word_diacritics(
                        exp_str or "",
                        act_str or "",
                        mode=mode,
                        is_ayah_end=is_end,
                        followed_by_waqf=after_waqf,
                    )
                )

            exp_count = max(1, len(exp_slice))
            if low_conf:
                counts["uncertain"] += exp_count
                word_diffs.append(
                    WordDiff(
                        status="uncertain",
                        layer1_status="correct",
                        color="yellow",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=True,
                        diacritic_diffs=diac_diffs,
                        note_ar="غير متأكد — استمع مجدداً",
                        word_index_in_ayah=w_in_ayah,
                    )
                )
            elif diac_diffs:
                counts["correct"] += exp_count
                counts["diacritic_possible"] += 1
                word_diffs.append(
                    WordDiff(
                        status="diacritic_possible",
                        layer1_status="correct",
                        color="yellow",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=False,
                        diacritic_diffs=diac_diffs,
                        note_ar="احتمال خطأ في التشكيل — راجع النطق",
                        word_index_in_ayah=w_in_ayah,
                        harakat_reason="vowel",
                    )
                )
            else:
                counts["correct"] += exp_count
                is_sc = any(idx in self_corrected_actual_indices for idx in op.actual_indices)
                word_diffs.append(
                    WordDiff(
                        status="correct",
                        layer1_status="correct",
                        color="green",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="صححتها بنفسك" if is_sc else None,
                        word_index_in_ayah=w_in_ayah,
                        self_corrected=is_sc,
                    )
                )

        elif op.op == "missing":
            counts["missing"] += 1
            word_diffs.append(
                WordDiff(
                    status="missing",
                    layer1_status="missing",
                    color="red",
                    expected=exp_str,
                    actual=None,
                    surah=surah_ref,
                    ayah=ayah_ref,
                    confidence=None,
                    low_confidence=False,
                    diacritic_diffs=(),
                    note_ar="كلمة ناقصة",
                    word_index_in_ayah=w_in_ayah,
                )
            )

        elif op.op == "extra":
            if low_conf:
                counts["uncertain"] += 1
                uncertain_mismatch_count += 1
                word_diffs.append(
                    WordDiff(
                        status="uncertain",
                        layer1_status="extra",
                        color="yellow",
                        expected=None,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=True,
                        diacritic_diffs=(),
                        note_ar="غير متأكد (كلمة زائدة محتملة) — استمع مجدداً",
                        word_index_in_ayah=None,
                    )
                )
            else:
                counts["extra"] += 1
                word_diffs.append(
                    WordDiff(
                        status="extra",
                        layer1_status="extra",
                        color="red",
                        expected=None,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة زائدة",
                        word_index_in_ayah=None,
                    )
                )

        elif op.op == "substitute":
            is_ayah_end = bool(
                op.expected_indices
                and (
                    op.expected_indices[-1] == len(ref_words) - 1
                    or ref_words[op.expected_indices[-1]].ayah != ref_words[op.expected_indices[-1] + 1].ayah
                )
            )
            is_basmala = (surah_ref == 1 and ayah_ref == 1)
            if is_accepted_variant(
                exp_str,
                act_str,
                is_ayah_end=is_ayah_end,
                is_basmala=is_basmala,
            ):
                counts["correct"] += 1
                word_diffs.append(
                    WordDiff(
                        status="correct",
                        layer1_status="correct",
                        color="green",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="صحيح",
                        word_index_in_ayah=w_in_ayah,
                    )
                )
                continue

            sens_cfg = get_sensitivity_config(alert_sensitivity)
            red_thr = effective_red_threshold(
                exp_str or "",
                act_str or "",
                sens_cfg["red_min_confidence"],
            )
            calm_amber = (
                word_conf is not None
                and word_conf < red_thr
            )
            if low_conf or calm_amber:
                counts["uncertain"] += 1
                uncertain_mismatch_count += 1
                word_diffs.append(
                    WordDiff(
                        status="uncertain",
                        layer1_status="substituted",
                        color="yellow",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=True,
                        diacritic_diffs=(),
                        note_ar="غير متأكد — استمع مجدداً",
                        word_index_in_ayah=w_in_ayah,
                    )
                )
            else:
                counts["substituted"] += 1
                word_diffs.append(
                    WordDiff(
                        status="substituted",
                        layer1_status="substituted",
                        color="red",
                        expected=exp_str,
                        actual=act_str,
                        surah=surah_ref,
                        ayah=ayah_ref,
                        confidence=word_conf,
                        low_confidence=False,
                        diacritic_diffs=(),
                        note_ar="كلمة مُبدَلة",
                        word_index_in_ayah=w_in_ayah,
                    )
                )

    score = _compute_score(
        len(ref_words),
        missing=counts["missing"],
        substituted=counts["substituted"],
        extra=counts["extra"],
        uncertain_mismatch=uncertain_mismatch_count,
        diacritic_possible=counts["diacritic_possible"],
        mode=mode,
    )

    return ComparisonReport(
        surah=surah_num,
        start_ayah=start_ayah,
        end_ayah=end_ayah,
        mode=mode,
        confidence_threshold=confidence_threshold,
        score=score,
        total_expected_words=len(ref_words),
        counts=counts,
        words=tuple(word_diffs),
        expected_text=expected_text,
        transcribed_text=raw_transcribed,
        stripped_istiadha=stripped_istiadha,
        leading_basmala=leading_basmala,
    )
