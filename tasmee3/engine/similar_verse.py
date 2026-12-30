"""Offline Similar-Verse Slip Detector (كشف الانتقال لآية متشابهة).

Detects when a reciter clearly jumped into a similar Quranic ayah (mutashabih)
elsewhere in the Quran, and returns a side-by-side comparison highlighting the
differing words. Follows a strict honesty rule: if unsure, returns None.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any, Optional

from tasmee3.engine.align import ActualWord, align_words
from tasmee3.engine.compare import BASMALA_WORDS, ISTIADHA_WORDS, _starts_with_phrase
from tasmee3.engine.normalize import (
    normalize_word,
    tokenize_plain_text,
    tokenize_reference_ayat,
)
from tasmee3.quran_text import Ayah, QuranCorpus


@dataclass(frozen=True)
class _IndexedAyah:
    surah: int
    ayah: int
    surah_name_ar: str
    text: str
    norm_words: tuple[str, ...]


class SimilarVerseIndex:
    """In-memory inverted n-gram index over all 6,236 Quran ayat (offline, ~0.1s build)."""

    def __init__(self, corpus: QuranCorpus) -> None:
        self._corpus = corpus
        self._by_key: dict[tuple[int, int], _IndexedAyah] = {}
        self._trigrams: dict[tuple[str, str, str], list[tuple[int, int]]] = {}
        self._bigrams: dict[tuple[str, str], list[tuple[int, int]]] = {}
        self._build()

    def _build(self) -> None:
        for s_num in range(1, self._corpus.surah_count + 1):
            surah = self._corpus.get_surah(s_num)
            for ayah in surah.ayat:
                ref_words = tokenize_reference_ayat([ayah])
                norms = tuple(rw.norm for rw in ref_words if rw.norm)
                key = (s_num, ayah.ayah)
                self._by_key[key] = _IndexedAyah(
                    surah=s_num,
                    ayah=ayah.ayah,
                    surah_name_ar=surah.name_ar,
                    text=ayah.text,
                    norm_words=norms,
                )
                n = len(norms)
                for i in range(n - 2):
                    tg = (norms[i], norms[i + 1], norms[i + 2])
                    self._trigrams.setdefault(tg, []).append(key)
                if n <= 6:
                    for i in range(n - 1):
                        bg = (norms[i], norms[i + 1])
                        self._bigrams.setdefault(bg, []).append(key)

    def _alignment_match_stats(
        self,
        expected_ayat: list[Ayah],
        actual_words: list[ActualWord],
    ) -> tuple[int, float]:
        """Return (matched_expected_words, match_ratio_over_actual) via DP alignment."""
        ref = tokenize_reference_ayat(expected_ayat)
        if not ref or not actual_words:
            return 0, 0.0
        ops = align_words(ref, actual_words)
        matched_ref = sum(len(op.expected_indices) for op in ops if op.op == "match")
        matched_act = sum(len(op.actual_indices) for op in ops if op.op == "match")
        # Precision+recall F1-style ratio so neither very short nor very long candidates game the score
        prec = matched_act / len(actual_words)
        rec = matched_ref / len(ref)
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        return matched_act, f1

    def _side_by_side_diff(
        self,
        expected_ayat: list[Ayah],
        matched_ayat: list[Ayah],
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Align expected ayah vs. slipped-to ayah to highlight exact differing words."""
        exp_ref = tokenize_reference_ayat(expected_ayat)
        cand_ref = tokenize_reference_ayat(matched_ayat)
        cand_as_actual = [ActualWord(text=rw.text) for rw in cand_ref]
        ops = align_words(exp_ref, cand_as_actual)

        exp_out: list[dict[str, Any]] = []
        cand_out: list[dict[str, Any]] = []
        for op in ops:
            is_diff = op.op != "match"
            for ei in op.expected_indices:
                exp_out.append({"text": exp_ref[ei].text, "differs": is_diff})
            for ci in op.actual_indices:
                cand_out.append({"text": cand_ref[ci].text, "differs": is_diff})
        return exp_out, cand_out

    def detect_slip(
        self,
        *,
        expected_ayat: list[Ayah],
        transcribed_text: str,
        report_score: float,
        word_error_count: int,
    ) -> Optional[dict[str, Any]]:
        """Detect if recitation clearly jumped to a similar ayah elsewhere.

        Returns a structured side-by-side comparison dict ONLY when confidence is high;
        returns None whenever uncertain.
        """
        # Never trigger on mostly correct recitations or tiny 1-word mistakes
        if word_error_count < 2 or report_score >= 88.0:
            return None

        raw_tokens = tokenize_plain_text(transcribed_text)
        if len(raw_tokens) < 4:
            return None

        actual_words = [ActualWord(text=t) for t in raw_tokens]
        exp_surah = expected_ayat[0].surah
        exp_start = expected_ayat[0].ayah
        exp_end = expected_ayat[-1].ayah

        # Strip optional leading Isti'adha and (outside Surah 1 Ayah 1) leading Basmala
        # so they never drag down similar-verse precision when a user recites them first.
        if _starts_with_phrase(actual_words, ISTIADHA_WORDS):
            actual_words = actual_words[len(ISTIADHA_WORDS) :]
        if not (exp_surah == 1 and exp_start == 1) and _starts_with_phrase(actual_words, BASMALA_WORDS):
            actual_words = actual_words[len(BASMALA_WORDS) :]

        if len(actual_words) < 4:
            return None

        actual_norms = [normalize_word(w.text) for w in actual_words]
        exp_keys = {(exp_surah, a) for a in range(exp_start, exp_end + 1)}

        # Collect candidate ayat from shared trigrams (and bigrams for short texts)
        votes: Counter[tuple[int, int]] = Counter()
        for i in range(len(actual_norms) - 2):
            tg = (actual_norms[i], actual_norms[i + 1], actual_norms[i + 2])
            for key in self._trigrams.get(tg, ()):
                if key not in exp_keys:
                    votes[key] += 3

        if len(actual_norms) <= 8 or not votes:
            for i in range(len(actual_norms) - 1):
                bg = (actual_norms[i], actual_norms[i + 1])
                for key in self._bigrams.get(bg, ()):
                    if key not in exp_keys:
                        votes[key] += 1

        if not votes:
            return None

        exp_matched, exp_f1 = self._alignment_match_stats(expected_ayat, actual_words)
        exp_norm_set = {rw.norm for rw in tokenize_reference_ayat(expected_ayat) if rw.norm}

        # Evaluate top candidate spans (single ayah and multi-ayah span matching expected length)
        exp_span_len = max(1, min(3, len(expected_ayat)))
        evaluated_spans: set[tuple[int, int, int]] = set()
        best: Optional[tuple[float, int, list[Ayah]]] = None

        for (cand_s, cand_a), _ in votes.most_common(15):
            surah_obj = self._corpus.get_surah(cand_s)
            for span_len in {1, exp_span_len}:
                # Try starting at cand_a (and cand_a - 1 if span_len > 1)
                starts = [cand_a]
                if span_len > 1 and cand_a > 1:
                    starts.append(cand_a - 1)
                for st in starts:
                    en = min(surah_obj.ayah_count, st + span_len - 1)
                    if cand_s == exp_surah and not (en < exp_start or st > exp_end):
                        continue
                    span_key = (cand_s, st, en)
                    if span_key in evaluated_spans:
                        continue
                    evaluated_spans.add(span_key)

                    cand_ayat = self._corpus.get_ayat(cand_s, st, en)
                    cand_matched, cand_f1 = self._alignment_match_stats(cand_ayat, actual_words)

                    # Strict honesty gate:
                    # 1. Must strongly match the candidate ayah(s)
                    min_words = 3 if len(actual_words) <= 4 else 4
                    min_f1 = 0.78 if len(actual_words) <= 4 else 0.70
                    if cand_matched < min_words or cand_f1 < min_f1:
                        continue

                    # 2. Must beat expected ayah(s) decisively (no borderline guesses!)
                    if cand_f1 < exp_f1 + 0.15 or cand_matched < exp_matched + 2:
                        continue

                    # 3. Must genuinely relate to expected (shared Quranic words = mutashabih)
                    cand_norm_set = {rw.norm for rw in tokenize_reference_ayat(cand_ayat) if rw.norm}
                    shared_vocab = len(exp_norm_set & cand_norm_set)
                    if shared_vocab < 2:
                        continue

                    if best is None or (cand_f1, cand_matched) > (best[0], best[1]):
                        best = (cand_f1, cand_matched, cand_ayat)

        if best is None:
            return None

        best_f1, best_matched, matched_ayat = best
        exp_surah_obj = self._corpus.get_surah(exp_surah)
        cand_surah_obj = self._corpus.get_surah(matched_ayat[0].surah)
        cand_start = matched_ayat[0].ayah
        cand_end = matched_ayat[-1].ayah

        exp_diff_words, cand_diff_words = self._side_by_side_diff(expected_ayat, matched_ayat)

        exp_range_ar = (
            f"سورة {exp_surah_obj.name_ar} (الآية {exp_start})"
            if exp_start == exp_end
            else f"سورة {exp_surah_obj.name_ar} (الآيات {exp_start}–{exp_end})"
        )
        cand_range_ar = (
            f"سورة {cand_surah_obj.name_ar} (الآية {cand_start})"
            if cand_start == cand_end
            else f"سورة {cand_surah_obj.name_ar} (الآيات {cand_start}–{cand_end})"
        )

        return {
            "confidence": round(best_f1, 3),
            "matched_words": best_matched,
            "notice_ar": (
                f"يبدو أنك انتقلت إلى آية متشابهة: {cand_range_ar} بدلاً من {exp_range_ar}. "
                "قارن الكلمات المختلفة بين الآيتين أدناه:"
            ),
            "expected": {
                "surah": exp_surah,
                "surah_name_ar": exp_surah_obj.name_ar,
                "start_ayah": exp_start,
                "end_ayah": exp_end,
                "label_ar": exp_range_ar,
                "text": " ".join(a.text for a in expected_ayat),
                "words": exp_diff_words,
            },
            "matched": {
                "surah": matched_ayat[0].surah,
                "surah_name_ar": cand_surah_obj.name_ar,
                "start_ayah": cand_start,
                "end_ayah": cand_end,
                "label_ar": cand_range_ar,
                "text": " ".join(a.text for a in matched_ayat),
                "words": cand_diff_words,
            },
        }


    def build_slip_for_candidate(
        self,
        *,
        expected_ayat: list[Ayah],
        candidate_surah: int,
        candidate_start_ayah: int,
        candidate_end_ayah: Optional[int] = None,
        confidence: float = 0.9,
        matched_words: int = 4,
        require_shared_vocab: bool = True,
    ) -> Optional[dict[str, Any]]:
        """Build a verified side-by-side slip payload for a located candidate span.

        Used by the Golden Quran path when the whole-mushaf phoneme locator identifies
        that the reciter jumped into a different ayah/surah. Enforces the same honesty
        gates: candidate must be outside the expected range and genuinely share Quranic
        vocabulary (mutashabih) with the expected passage.
        """
        if not expected_ayat:
            return None
        exp_surah = expected_ayat[0].surah
        exp_start = expected_ayat[0].ayah
        exp_end = expected_ayat[-1].ayah
        try:
            cand_surah_obj = self._corpus.get_surah(candidate_surah)
        except ValueError:
            return None
        cand_start = max(1, min(candidate_start_ayah, cand_surah_obj.ayah_count))
        span_len = max(1, min(3, len(expected_ayat)))
        cand_end = (
            min(cand_surah_obj.ayah_count, candidate_end_ayah)
            if candidate_end_ayah is not None
            else min(cand_surah_obj.ayah_count, cand_start + span_len - 1)
        )
        if cand_end < cand_start:
            cand_end = cand_start
        # Must be outside the expected passage
        if candidate_surah == exp_surah and not (cand_end < exp_start or cand_start > exp_end):
            return None

        matched_ayat = self._corpus.get_ayat(candidate_surah, cand_start, cand_end)
        if require_shared_vocab:
            exp_norm_set = {rw.norm for rw in tokenize_reference_ayat(expected_ayat) if rw.norm}
            cand_norm_set = {rw.norm for rw in tokenize_reference_ayat(matched_ayat) if rw.norm}
            if len(exp_norm_set & cand_norm_set) < 2:
                return None

        exp_surah_obj = self._corpus.get_surah(exp_surah)
        exp_diff_words, cand_diff_words = self._side_by_side_diff(expected_ayat, matched_ayat)

        exp_range_ar = (
            f"سورة {exp_surah_obj.name_ar} (الآية {exp_start})"
            if exp_start == exp_end
            else f"سورة {exp_surah_obj.name_ar} (الآيات {exp_start}–{exp_end})"
        )
        cand_range_ar = (
            f"سورة {cand_surah_obj.name_ar} (الآية {cand_start})"
            if cand_start == cand_end
            else f"سورة {cand_surah_obj.name_ar} (الآيات {cand_start}–{cand_end})"
        )

        return {
            "confidence": round(float(confidence), 3),
            "matched_words": int(matched_words),
            "notice_ar": (
                f"يبدو أنك انتقلت إلى آية متشابهة: {cand_range_ar} بدلاً من {exp_range_ar}. "
                "قارن الكلمات المختلفة بين الآيتين أدناه:"
            ),
            "expected": {
                "surah": exp_surah,
                "surah_name_ar": exp_surah_obj.name_ar,
                "start_ayah": exp_start,
                "end_ayah": exp_end,
                "label_ar": exp_range_ar,
                "text": " ".join(a.text for a in expected_ayat),
                "words": exp_diff_words,
            },
            "matched": {
                "surah": candidate_surah,
                "surah_name_ar": cand_surah_obj.name_ar,
                "start_ayah": cand_start,
                "end_ayah": cand_end,
                "label_ar": cand_range_ar,
                "text": " ".join(a.text for a in matched_ayat),
                "words": cand_diff_words,
            },
        }


_cached_indexes: dict[int, SimilarVerseIndex] = {}


def get_similar_verse_index(corpus: QuranCorpus) -> SimilarVerseIndex:
    """Return a cached SimilarVerseIndex for the given QuranCorpus instance."""
    key = id(corpus)
    idx = _cached_indexes.get(key)
    if idx is None:
        idx = SimilarVerseIndex(corpus)
        _cached_indexes[key] = idx
    return idx
